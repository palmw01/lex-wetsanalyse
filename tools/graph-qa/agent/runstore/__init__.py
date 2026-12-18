"""
Het run-register: een beurt is een object van de server, geen HTTP-request.

Waarom dit bestaat. De werkplek hing een lopende beurt aan de SSE-verbinding van één tabblad: van
gesprek wisselen, naar een andere pagina navigeren of herladen sloot die verbinding en daarmee de
beurt. Het werk stopte daar niet eens van – de LangGraph-nodes zijn synchroon, dus een lopende
LLM-call draait door in de executor – het resultaat werd alleen weggegooid. We betaalden de rekening
en gooiden het antwoord weg.

Hier wordt dat omgedraaid, naar het model van Claude: de **run** draait als achtergrondtaak en houdt
zijn eigen event-log bij; een client *kijkt* mee en kan opnieuw aanhaken. Losraken is dus geen
annuleren – stoppen is een aparte, expliciete handeling (`vraag_stop`).

Aannames die je moet kennen voordat je dit uitbreidt:

- **Eén proces, één replica.** graph-qa draait als één uvicorn-proces zonder `--workers`; het
  register leeft in het geheugen. Komt er ooit een tweede replica, dan moet dit naar een gedeelde
  store – een aanhaker die op de verkeerde instantie landt vindt de run anders niet.
- **Een herstart wist het register.** Dat is bewust: hervatten-vanaf-checkpoint vraagt async nodes en
  een resume-pad dat de agent vandaag niet heeft. Een client die met een onbekend run_id terugkomt
  hoort te horen dát de run weg is, niet eeuwig te blijven wachten.
- **Alleen de run-taak schrijft.** Een abonnee die aanhaakt mag nooit een schrijfactie uitlokken;
  daarmee is aanhaken per definitie veilig en idempotent.

Het contract staat hier, de implementaties ernaast. `GeheugenStore` is het oorspronkelijke gedrag en
de default; `PostgresStore` deelt de runs tussen replica's. Die splitsing is er omdat graph-qa op
Azure op `maxReplicas: 2` staat: landt een aanhaker op de andere replica, dan bestaat de run daar
niet en lijkt de beurt verdwenen.

De interface is **async**, ook waar de geheugenvariant niets hoeft af te wachten. Zonder dat kan een
store die met een database praat er niet achter, en dan is het protocol een fictie.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

logger = logging.getLogger("graph_qa.runs")

# Hoeveel events er hoogstens in de log blijven staan. Ruim: een lange annotatiebeurt met veel
# narratie moet er integraal in passen.
MAX_EVENTS = 4000

# Hoe lang een afgeronde run nog opvraagbaar blijft. Lang genoeg dat je koffie kunt halen en de
# uitkomst alsnog ziet; kort genoeg dat het geheugen niet volloopt.
BEWAAR_NA_AFLOOP_S = 600.0

# Hoe lang een afgeronde run nog in `voor_gebruiker` staat: lang genoeg dat de sidebar een antwoord dat klaarkwam
# terwijl je elders werkte nog als nieuw toont, en gelijk aan wat de geheugenstore bewaart.
RECENT_S = BEWAAR_NA_AFLOOP_S

# Welke events bij het cappen mogen sneuvelen. Narratie is volume; betekenis is `doel`, `element`,
# `run`, `ontbrekend`, `sources`, `grounding`, `kandidaten`, `done` en `error` – die blijven staan,
# anders levert opnieuw aanhaken een verminkt resultaat op zonder dat iemand het merkt.
VLUCHTIGE_TYPES = frozenset({"token", "reason", "status"})


class RunBestaatAl(Exception):
    """Er loopt al een run voor dit gesprek. Draagt het actieve run_id, zodat de aanroeper kan
    aanhaken in plaats van een tweede run te starten.

    Dit is geen UI-nettigheid maar een gegevensbeschermer: `thread_id == conversation_id`, dus twee
    gelijktijdige lussen zouden door elkaar heen in dezelfde checkpointer-thread schrijven.
    """

    def __init__(self, run_id: str) -> None:
        super().__init__(f"Er loopt al een run voor dit gesprek: {run_id}")
        self.run_id = run_id


@dataclass
class Run:
    """Eén beurt, met alles wat een late kijker nodig heeft om hem te begrijpen."""

    run_id: str
    conversation_id: str
    # Namens wie deze beurt draait. Zonder dit is een run een capability: wie het id kent, leest mee
    # en kan hem stoppen. De rest van het platform scopet alles per gebruiker (404 op andermans
    # document); dat hoort hier niet anders te zijn.
    user_id: str = ""
    # De vraag hoort bij de run, niet bij het tabblad: wie halverwege aanhaakt moet de user-bubbel
    # erboven kunnen tonen in plaats van tokens uit het niets.
    vraag: str = ""
    status: str = "loopt"          # loopt | klaar | gestopt | mislukt
    # Elk event draagt zijn EIGEN `seq`, toegekend bij het toevoegen – niet afgeleid uit de positie
    # in deze lijst (`index = cursor - weggevallen`), want dat klopt alleen als precies de eerste N
    # events verdwijnen. `_cap` snoeit selectief – het gooit narratie weg waar die ook staat – dus
    # dan schuift na het snoeien alles op: een `doel`-event met seq 0 komt terug als seq 1, en een
    # client die opnieuw aanhaakt krijgt juist de betekenisvolle events dubbel. Een seq is een
    # identiteit, geen positie.
    events: list[dict[str, Any]] = field(default_factory=list)
    # Hoeveel vluchtige events er in totaal zijn weggegooid. Puur informatief (metriek/logging); het
    # gat dat een kijker moet tonen wordt berekend uit de seq-sprong, niet hieruit.
    weggevallen: int = 0
    # Hoeveel events deze run ooit produceerde = het seq-nummer dat het volgende krijgt.
    geproduceerd: int = 0
    gestart: float = field(default_factory=time.monotonic)
    eind_op: float | None = None
    # Wanneer hij eindigde, op de wandklok (`eind_op` is monotoon en alleen in dit proces te lezen).
    afgerond_op: datetime | None = None
    stop_gevraagd: bool = False
    # Hoe de stroom eindigde (`sluit_af`): klaar, mislukt of gestopt. Leeg zolang hij loopt.
    uitkomst: str = ""
    taak: asyncio.Task[None] | None = None
    # Het gesprek is gewist terwijl deze run liep (`beurt._leg_vast` merkt dat). De store gooit hem dan bij het
    # afronden weg in plaats van hem als afgerond te bewaren: de vraag hoort na wissen nergens meer te staan.
    gewist: bool = False
    # De regierun die deze run startte (ADR-012; leeg = een gewone run). Stoppen van de ouder stopt de kinderen.
    ouder_run_id: str = ""
    # Wat een subagent opleverde (ADR-016 §A3): het rapport en zijn toolresultaten, voor de ouder op deze replica
    # (`agent/subagent.py`). Alleen in het proces; niet bewaard en niet naar de werkplek.
    resultaat: dict[str, Any] = field(default_factory=dict)
    # Wat deze beurt kostte (`beurtmeting.gemeten`): de meter terwijl ze loopt, het totaal als ze klaar is. Alleen in het
    # proces; het plafond van een delegatie leest het (`subagent.verbruik_van`), want op de Postgres-store blijft
    # `events` leeg (meting 18 dec 2026).
    meter: Any = None
    verbruik: int = 0
    _wakker: asyncio.Condition = field(default_factory=asyncio.Condition)

    @property
    def loopt(self) -> bool:
        return self.status == "loopt"

    @property
    def volgende_seq(self) -> int:
        """Het seq-nummer dat het eerstvolgende event krijgt (= aantal ooit geproduceerd)."""
        return self.geproduceerd

    def samenvatting(self) -> dict[str, Any]:
        """Wat een client krijgt als hij vraagt of er nog iets loopt."""
        return {
            "run_id": self.run_id,
            "conversation_id": self.conversation_id,
            "vraag": self.vraag,
            "status": self.status,
            "volgende_seq": self.volgende_seq,
            "weggevallen": self.weggevallen,
        }

    def stand(self) -> dict[str, Any]:
        """Wat de sidebar van een run moet weten: van welk gesprek, of hij loopt, en wanneer hij eindigde. Geen vraag
        en geen events: wie meer wil, haakt aan."""
        return {
            "run_id": self.run_id,
            "conversation_id": self.conversation_id,
            "status": self.status,
            "afgerond_op": self.afgerond_op.isoformat() if self.afgerond_op else None,
            "ouder_run_id": self.ouder_run_id,
        }


#: Wat de jurist leest als een run eindigt zonder dat de driver het zelf kon afronden.
AFGEBROKEN = "Deze beurt is afgebroken doordat Lex opnieuw is opgestart. Stel de vraag gerust nog eens."

#: Hoe lang het vastleggen van een afbraak mag duren: dit loopt ook tijdens het afsluiten van het proces.
AFBRAAK_TIMEOUT_S = 5.0

# Legt een afgebroken run vast als bericht (`beurt.leg_afbraak_vast`). De store kent de api niet.
BijAfbraak = Callable[[Run, str], Awaitable[None]]


def afgebroken_events() -> list[dict[str, Any]]:
    """Het einde van een run die zelf geen `done` meer kon schrijven: een andere replica ging weg of het proces
    sloot af. Een client hoort dit, in plaats van een stroom die zomaar ophoudt."""
    return [{"type": "error", "foutcode": "beurt_afgebroken", "message": AFGEBROKEN},
            {"type": "done", "uitkomst": "mislukt"}]


async def meld_afbraak(bij_afbraak: BijAfbraak | None, run: Run, melding: str) -> None:
    """Best-effort: dit loopt naast het echte werk, en de run staat al op zijn eindstatus."""
    if bij_afbraak is None:
        return
    try:
        await asyncio.wait_for(bij_afbraak(run, melding), AFBRAAK_TIMEOUT_S)
    except Exception:  # noqa: BLE001 – de banner in de werkplek blijft het vangnet
        logger.warning("afgebroken run niet vastgelegd", exc_info=True,
                       extra={"categorie": "technisch", "run_id": run.run_id})


async def sluit_af(
    stroom: AsyncIterator[dict[str, Any]], run: Run, bij_afbraak: BijAfbraak | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Elke run eindigt met precies één `done`, en die zegt hoe het afliep.

    Een plek voor alle routes (beurt, reeks, het annoteren van een werkgebied), zodat de client alleen op `done` hoeft
    te letten: een stroom die sluit zonder `done` is een verbroken verbinding, geen afgeronde beurt.

    Een fout zonder `opgeslagen` komt uit een pad dat niet langs `voer_beurt_uit` gaat (de bron weigert, de brongraaf
    is weg). Die krijgt alsnog een bericht, want de server is de enige schrijver. Dubbel kan niet: de api ontdubbelt
    op `run_id`. Fouten van een onderdeel horen bij dat onderdeel; de reeks loopt door.
    """
    fout, vastgelegd = "", False
    async for event in stroom:
        soort = event.get("type")
        if soort == "done":
            continue
        if not event.get("onderdeel"):
            if soort == "error":
                fout = str(event.get("message") or "") or fout or "Er ging iets mis."
            elif soort == "opgeslagen":
                vastgelegd = True
        yield event
    if fout and not vastgelegd:
        await meld_afbraak(bij_afbraak, run, fout)
    run.uitkomst = "mislukt" if fout else "gestopt" if run.stop_gevraagd else "klaar"
    yield {"type": "done", "uitkomst": run.uitkomst}


@runtime_checkable
class RunStore(Protocol):
    """Waar lopende en recent afgeronde beurten leven."""

    async def get(self, run_id: str, *, user_id: str | None = None) -> Run | None:
        """De run, of niets als hij niet bestaat of niet van deze gebruiker is."""
        ...

    async def actief_voor(self, conversation_id: str, *, user_id: str | None = None) -> Run | None:
        """De lopende run van dit gesprek, als die er is."""
        ...

    async def voor_gebruiker(self, user_id: str, *, recent_s: float = RECENT_S) -> list[Run]:
        """De runs van deze gebruiker die lopen of de laatste `recent_s` seconden eindigden, nieuwste eerst.

        Voor de sidebar: zie je een beurt elders lopen of klaarkomen. Alleen runs met precies deze `user_id`; een
        lege gebruiker krijgt niets."""
        ...

    async def start(
        self,
        *,
        conversation_id: str,
        vraag: str,
        maak_stroom: Callable[[Run], AsyncIterator[dict[str, Any]]],
        user_id: str = "",
        ouder_run_id: str = "",
    ) -> Run:
        """Registreer een run en zet hem als achtergrondtaak weg. `RunBestaatAl` als er al één loopt.

        `ouder_run_id` maakt hem een kind van een regierun (ADR-012)."""
        ...

    async def kinderen(self, run_id: str) -> list[Run]:
        """De lopende kind-runs van deze run (ADR-012), op elke replica."""
        ...

    async def vraag_stop(self, run: Run) -> None:
        """Vraag om te stoppen. Een verzoek, geen annulering: de run stopt op een nodegrens."""
        ...

    async def stop_gevraagd(self, run: Run) -> bool:
        """Is er om een stop gevraagd? Dit is wat de graaf per node leest.

        Apart van `vraag_stop` omdat het verzoek op een ándere replica kan binnenkomen dan waar de
        run draait; een gedeelde store leest dat hier op.
        """
        ...

    def volg(self, run: Run, vanaf: int = 0) -> AsyncIterator[dict[str, Any]]:
        """Lever de events vanaf `vanaf` en volg daarna live mee. Losraken laat de run ongemoeid."""
        ...

    async def wis_gesprek(self, conversation_id: str) -> None:
        """Gooi de afgeronde runs van dit gesprek weg, met hun events. Een lopende run blijft staan tot hij afrondt:
        die merkt dan dat het gesprek weg is en gaat zelf (`Run.gewist`)."""
        ...
