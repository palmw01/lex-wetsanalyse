"""
FastAPI-backend voor de graph-qa agent.

De werkplek gebruikt POST /v1/runs (+ /events en /cancel): de beurt draait hier en de browser kijkt
mee. Een beurt aan de verbinding gekoppeld (`/v1/chat`) bestaat niet meer: die kende geen eigenaarscontrole.

De events van een run. De kern (de volledige lijst staat in `BeurtSchrijver.verwerk`):
    {"type": "status", "message": "..."}     # stap-labels (specialist/tools/deelvraag)
    {"type": "reason", "content": "..."}     # denkproces-narratie (live), gescheiden van het antwoord
    {"type": "token", "content": "..."}      # het eindantwoord
    {"type": "sources", "sources": [...]}
    {"type": "grounding", "grounded": bool, "unsupported": [...]}
    {"type": "done"}
    {"type": "error", "message": "..."}
    (annotatie-route emit daarnaast {"type":"doel",...}, één {"type":"run","run":{...}} met de
     herkomst van de beurt (model/provider/agent_versie/stop_reden) vóór de elementen,
     één {"type":"dekking",...} en per voorstel {"type":"element",...} – het element draagt
     eventueel een `aandacht` (groen|geel) en de `review_uitleg` van de gerichte review)

Authenticatie: optionele Bearer-token via env QA_API_TOKEN (timing-safe vergeleken).
Als QA_API_TOKEN niet gezet is, is het endpoint open (voor lokale dev).

Beveiliging: CORS staat credentials alleen toe bij een expliciete origin-lijst
(nooit samen met "*"); een lichte rate-limit per gebruiker (per proces) als dependency
(bewust géén BaseHTTPMiddleware, zodat de SSE-stream niet gebufferd wordt).

Observability: gestructureerde JSON-logs + gated OpenTelemetry (agent/observability.py),
zodat graph-qa in de frontend→API→MCP-trace valt.

httpx2.alias_httpx(): de anthropic-SDK draait sinds 1.x op httpx2 (de onderhouden fork van httpx),
maar onze OpenTelemetry-instrumentatie patcht `httpx`. Zonder deze alias blijft die instrumentatie
gewoon werken en verdwijnen de LLM-calls STIL uit de traces – geen fout, alleen een gat. De alias
laat `import httpx` in het hele proces naar httpx2 wijzen en moet dus draaien vóórdat iets anders
httpx of httpcore importeert; vandaar de plek bovenaan en de E402-uitzonderingen daaronder.
"""
from __future__ import annotations

# MOET vóór elke andere import staan – zie de noot onderaan de docstring hierboven.
import os
import httpx2

httpx2.alias_httpx()

import asyncio  # noqa: E402
import functools  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import secrets  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from collections import deque  # noqa: E402
from collections.abc import AsyncIterator  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402

from dotenv import load_dotenv  # noqa: E402
from fastapi import Depends, FastAPI, HTTPException, Request, status  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer  # noqa: E402
from sse_starlette.sse import EventSourceResponse  # noqa: E402

load_dotenv()  # laad .env als die naast de server staat

from agent import observability  # noqa: E402
from agent.agent import answer_stream, delete_conversation, delete_conversations  # noqa: E402
from agent.beurt import leg_afbraak_vast, voer_beurt_uit  # noqa: E402
from agent.beurtmeting import gemeten  # noqa: E402
from agent.reeks import reeks_run  # noqa: E402
from agent.werkgebied_annotatie import werkgebied_annotatie_beurt, zonder_api  # noqa: E402
from agent.config import Settings  # noqa: E402
from agent.models import (  # noqa: E402
    ChatRequest, GesprekkenWissen, RunStand, RunStart,
    Verbruiksmeter,
)
from agent.runstore import Run, RunBestaatAl, RunStore  # noqa: E402
from agent.regie.regisseur import opdracht_in, regie_stroom  # noqa: E402
from agent.subagent import Kinderen  # noqa: E402
from agent.runstore.geheugen import GeheugenStore  # noqa: E402
from agent.wetsanalyse_api import WetsanalyseApi  # noqa: E402
from agent import imagemelding  # noqa: E402
from agent import modelkeuze  # noqa: E402

logger = logging.getLogger("graph_qa.chat")

settings = Settings.from_env()
observability.setup(settings)  # logging + gated OTel, vóór de app draait


def _maak_runstore(s: Settings) -> RunStore:
    """Gedeeld als er een database is, anders in dit proces.

    Dezelfde voorrangsregel als de checkpointer (`agent/agent.py:_checkpointer_ctx`), en om dezelfde
    reden: graph-qa mag op Azure naar twee replica's schalen. Zonder gedeelde store landt een
    aanhaker dan op het verkeerde proces en lijkt zijn beurt verdwenen.
    """
    if s.checkpoint_db_url:
        from agent.runstore.postgres import PostgresStore

        return PostgresStore(s.checkpoint_db_url, bij_afbraak=functools.partial(leg_afbraak_vast, s))
    return GeheugenStore(bij_afbraak=functools.partial(leg_afbraak_vast, s))


# Een beurt leeft hier, niet in de HTTP-request van één tabblad.
runs: RunStore = _maak_runstore(settings)

def _warm_taalmodel_op() -> None:
    from agent.jas_pipeline.keten import warm_taalmodel_op

    try:
        begin = time.monotonic()
        warm_taalmodel_op(settings.taal_provider)
        logger.info("taalmodel geladen", extra={"categorie": "technisch", "provider": settings.taal_provider,
                                                "duur_ms": round((time.monotonic() - begin) * 1000)})
    except Exception:  # opwarmen is een optimalisatie; de eerste beurt laadt anders zelf
        logger.warning("taalmodel opwarmen mislukt", exc_info=True, extra={"categorie": "technisch"})


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    # Fail-fast bij boot: GRAPHDB_TOKEN is niet-optioneel. Zonder token zou graph-qa anders
    # 'gezond' opstarten en pas per chatvraag falen – én tegen de open+writable graaf mag er
    # nooit tokenloos verkeer lopen. Ontbreekt de token, dan weigert de service te starten
    # (uvicorn stopt → container ongezond/herstart-loop, i.p.v. stil kapot). De per-request
    # require_graph() blijft als tweede net bestaan.
    settings.require_graph()
    # Mag graph-qa naar de api schrijven, dan mag zijn eigen endpoint niet open staan: het verzoek
    # draagt zelf de user_id waarnamens er geschreven wordt.
    settings.require_api()
    settings.controleer_historie_grens()
    # Het taalmodel (spaCy) op een achtergrondthread laden: de dienst is meteen gezond, en het
    # laden overlapt met de supervisor- en ophaalstappen van de eerste beurt in plaats van erna
    # vier à vijf seconden te kosten. `_laad` houdt een lock, dus een beurt die eerder is wacht
    # gewoon op dezelfde lading.
    threading.Thread(target=_warm_taalmodel_op, name="taalmodel-opwarmen", daemon=True).start()
    # De gedeelde store maakt zijn tabellen zelf aan (idempotent, zoals de checkpointer). De
    # geheugenvariant heeft geen setup en slaat dit over.
    voorbereiden = getattr(runs, "setup", None)
    if voorbereiden is not None:
        await voorbereiden()
        logger.info("run-store gereed", extra={"categorie": "technisch",
                                               "soort": type(runs).__name__})
    # Zeg de api wat er in dit image zit (ADR-016 §B1). Op de achtergrond: de dienst wacht er niet op.
    melding = asyncio.create_task(imagemelding.meld_met_herhaling(settings), name="imagemelding")
    # Na het verwijderen van een eigen document de gesprekken opschonen (ADR-019 D8.2): de api zet de opdrachten klaar,
    # graph-qa haalt ze op. Doet niets zonder de proefvlag `DOCUMENTEN`.
    from agent import document_opschoning
    from agent.agent import _checkpointer_ctx

    opschonen = asyncio.create_task(document_opschoning.lus(settings, runs, _checkpointer_ctx), name="documenten-opschonen")
    try:
        yield
    finally:
        melding.cancel()
        opschonen.cancel()
        afsluiten = getattr(runs, "sluit", None)
        if afsluiten is not None:
            await afsluiten()
        # App-shutdown: OTel-buffers flushen zodat de laatste spans/metrics niet verloren gaan.
        observability.shutdown()


app = FastAPI(title="Graph QA Agent", version="0.2.0", lifespan=_lifespan)
app.add_middleware(observability.RequestContextMiddleware)
observability.instrument_fastapi(app)

# CORS met credentials mag niet samen met "*" (browsers weigeren die combinatie én
# het is te ruim). Alleen credentials toestaan bij een expliciete origin-lijst.
def _has_wildcard_origin(origins: list[str]) -> bool:
    """True zodra "*" ergens in de origin-lijst staat – óók naast expliciete origins. Starlette
    reflecteert dan élke origin, dus credentials mogen dan niet aan (anders is de guard te omzeilen)."""
    return any(o == "*" for o in origins)


_wildcard = _has_wildcard_origin(settings.cors_origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=not _wildcard,
    allow_methods=["*"],
    allow_headers=["*"],
)

_bearer = HTTPBearer(auto_error=False)

# Per-IP sliding-window rate-limit (per proces).
_hits: dict[str, deque[float]] = {}
_MAX_TRACKED_IPS = 10_000  # bovengrens per sleutel (gebruiker of IP); daarboven vervallen buckets opruimen


def _client_ip(request: Request) -> str:
    # Achter een reverse proxy is request.client.host het proxy-IP → één globale bucket. Met
    # trust_proxy nemen we de eerste X-Forwarded-For-hop (de echte client). Standaard uit, zodat een
    # gespooft header de limiet niet omzeilt.
    if settings.trust_proxy:
        xff = request.headers.get("x-forwarded-for", "")
        first = xff.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "onbekend"


def _limiet_sleutel(request: Request) -> str:
    """Waarop de rate-limit telt: bij voorkeur de gebruiker, anders het IP.

    graph-qa is intern-only en al zijn verkeer komt van één container – de frontend-BFF. Op het IP
    tellen betekende daarom één gedeelde emmer van `rate_limit` verzoeken per minuut voor álle
    juristen samen, zodat de één een 429 kreeg door de activiteit van de ander. `X-User-Id` komt uit
    de sessie (de BFF zet hem, nooit de browser), dus hij is hier net zo betrouwbaar als het peer-IP
    en veel bruikbaarder. Zonder header valt het terug op het oude gedrag.
    """
    gebruiker = request.headers.get("x-user-id", "").strip()
    return f"user:{gebruiker}" if gebruiker else f"ip:{_client_ip(request)}"


def _prune_hits(now: float, window: float) -> None:
    # Voorkom onbegrensde groei van _hits: gooi buckets weg waarvan de laatste hit buiten het venster
    # ligt (volledig verlopen). Alleen als de dict te groot wordt, zodat het pad normaal goedkoop blijft.
    if len(_hits) <= _MAX_TRACKED_IPS:
        return
    verlopen = [k for k, b in _hits.items() if not b or b[-1] <= now - window]
    for k in verlopen:
        _hits.pop(k, None)


async def _rate_limit(request: Request) -> None:
    # Async, zodat hij op de event loop draait en niet in de threadpool: `_hits` heeft dan één schrijver tegelijk.
    ip = _limiet_sleutel(request)
    now = time.monotonic()
    window = settings.rate_window_seconds
    _prune_hits(now, window)
    bucket = _hits.setdefault(ip, deque())
    while bucket and bucket[0] <= now - window:
        bucket.popleft()
    if len(bucket) >= settings.rate_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Te veel verzoeken, probeer het zo weer.",
        )
    bucket.append(now)


def _aanroeper(request: Request) -> str:
    """Namens wie dit verzoek komt (`X-User-Id`, gezet door de BFF uit de sessie).

    Twee lagen, net als bij de api: het bearer-token zegt WELKE dienst er belt, deze header namens
    WIE. Zonder dit onderscheid is een run een capability – wie het id kent leest mee en kan hem
    stoppen – terwijl de rest van het platform alles per gebruiker scopet."""
    return request.headers.get("x-user-id", "")


def _check_auth(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    expected = settings.qa_api_token
    if not expected:
        return  # geen token geconfigureerd → open
    provided = creds.credentials if creds else ""
    if not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Ongeldig of ontbrekend token",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
async def health(keten: bool = False):
    """Liveness, zonder graaf: de probes vragen dit elke paar seconden. Met `?keten=1` (alleen de rooktest na een uitrol,
    via de frontend) ook of de graaf regelingen heeft (`agent.graafpeiling`); niet `ok` is een 503."""
    if not keten:
        return {"status": "ok", "annotatie_contract_versie": "2"}
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import JSONResponse

    from agent.adapters.graphdb_graph import make_graph
    from agent.graafpeiling import graafpeiling

    graaf = None
    try:
        graaf = make_graph(settings)
        stand = await asyncio.wait_for(run_in_threadpool(graafpeiling, graaf), timeout=8)
    except Exception:  # noqa: BLE001 - geen graaf te maken of te traag: niet `ok`
        stand = "onbereikbaar"
    finally:
        if graaf is not None:
            graaf.close()
    return JSONResponse({"status": "ok" if stand == "ok" else "onvolledig", "annotatie_contract_versie": "2",
                         "graaf": stand}, status_code=200 if stand == "ok" else 503)


@app.delete("/v1/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def verwijder_conversation(
    conversation_id: str,
    gebruiker: str = Depends(_aanroeper),
    _auth: None = Depends(_check_auth),
    _rl: None = Depends(_rate_limit),
) -> None:
    """Wis het agent-geheugen (checkpointer-thread) van één gesprek. Idempotent (onbekende id → 204).
    De werkplek roept dit aan náást de API-berichten-delete, zodat een verwijderd gesprek niet in de
    checkpointer-DB achterblijft (privacy).

    Loopt er nog een beurt voor dit gesprek, dan stopt die hier ook. Zonder dat draait de agent
    minutenlang door voor een gesprek dat niet meer bestaat – en probeert hij aan het eind te
    schrijven in iets wat is weggegooid. Wat er al geannoteerd was blijft wél bestaan: een
    annotatiedocument staat los van zijn gesprek (zie /annotaties)."""
    # Tweede net op de eigenaar. graph-qa kán niet weten van wie een gesprek is – die administratie
    # zit in de wetsanalyse-api, en de BFF vraagt het daar ook op voordat hij hier belt. Wat hij wél
    # weet is van wie de run op dit gesprek is; dat is genoeg om te weigeren dat iemand met een
    # vreemd gespreks-id andermans lopende beurt afkapt. Zonder deze regel was de eigenaarscontrole
    # op `/v1/runs/{id}/cancel` langs deze route te omzeilen.
    lopend = await runs.actief_voor(conversation_id)
    if lopend is not None and lopend.user_id != gebruiker:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onbekend gesprek")
    if lopend is not None and lopend.loopt:
        await stop_met_kinderen(lopend)
        logger.info(
            "run gestopt: gesprek verwijderd",
            extra={"categorie": "functioneel", "run_id": lopend.run_id,
                   "chat_session_id": conversation_id},
        )
    await delete_conversation(conversation_id, settings=settings)
    # De runs dragen de vraag en het antwoord ook. Een lopende run ruimt zichzelf op als hij afrondt.
    await runs.wis_gesprek(conversation_id)


@app.post("/v1/conversations/verwijderen", status_code=status.HTTP_204_NO_CONTENT)
async def verwijder_conversations(
    req: GesprekkenWissen,
    gebruiker: str = Depends(_aanroeper),
    _auth: None = Depends(_check_auth),
    _rl: None = Depends(_rate_limit),
) -> None:
    """Hetzelfde als `verwijder_conversation`, voor een reeks gesprekken in één verzoek (opruimen in de instellingen).

    Eén verzoek telt één keer voor de rate-limit, en het geheugen gaat in één checkpointer-context weg. Een lopende
    beurt van jezelf stopt; een gesprek waarop de run van een ander loopt, slaat deze route over in plaats van het
    hele verzoek te weigeren: de api wist dat id dan ook niet, want hij wist alleen eigen gesprekken."""
    gevraagd = list(dict.fromkeys(req.ids))
    te_wissen: list[str] = []
    for conversation_id in gevraagd:
        lopend = await runs.actief_voor(conversation_id)
        if lopend is not None and lopend.user_id != gebruiker:
            continue
        if lopend is not None and lopend.loopt:
            await stop_met_kinderen(lopend)
            logger.info(
                "run gestopt: gesprek verwijderd",
                extra={"categorie": "functioneel", "run_id": lopend.run_id,
                       "chat_session_id": conversation_id},
            )
        te_wissen.append(conversation_id)
    await delete_conversations(te_wissen, settings=settings)
    for conversation_id in te_wissen:
        await runs.wis_gesprek(conversation_id)
    logger.info("gesprekken verwijderd", extra={"categorie": "functioneel", "aantal": len(te_wissen),
                                                "overgeslagen": len(gevraagd) - len(te_wissen)})


# --- Runs: de beurt is van de server ---------------------------------------------------------
#
# De beurt is niet aan een verbinding gekoppeld: starten, meekijken en stoppen zijn losse handelingen,
# zodat wegklikken, van gesprek wisselen of herladen een lopend antwoord niet doodt.


def _stroom_voor(request: ChatRequest, gebruiker: str = ""):
    """De eventstroom van één run, met de beurt-driver eromheen.

    Die driver verzamelt wat er binnenkomt en legt de uitkomst vast (document, elementen,
    chatbericht). Daarmee hangt een beurt niet af van een browser die blijft kijken. Is er geen api
    geconfigureerd, dan is hij een doorgeefluik."""
    def maak(run: Run) -> AsyncIterator[dict]:
        def gewone_beurt() -> AsyncIterator[dict]:
            # Eén meter per beurt, hier gemaakt zodat beide kanten hem kennen: de agent telt erin, de
            # beurt-driver boekt hem daarna bij de api. Dat werkt ook als de beurt op een fout of een
            # stopverzoek eindigt – die tokens zijn dan wél verbruikt.
            meter = Verbruiksmeter()
            beurt = voer_beurt_uit(
                answer_stream(
                    request.question, request.conversation_id,
                    modus=request.modus, context=request.context, doel=request.doel,
                    hergebruik=request.hergebruik,
                    user_id=gebruiker, run_id=run.run_id,
                    # Stoppen loopt via deze vlag: de graaf betreedt dan geen nieuwe node meer. Bewust
                    # geen taak-annulering – de nodes zijn synchroon en de MCP-verbinding wordt in een
                    # `finally` gesloten.
                    stop_check=lambda: run.stop_gevraagd,
                    meter=meter,
                    # Het werkgebied van het gesprek: zijn begrippen staan vooraan (fase F4).
                    werkgebied_id=request.werkgebied_id or "",
                    intake_actie=request.intake_actie,
                    onderwerp=request.onderwerp,
                    # Een klik op een suggestie: de supervisor kiest er zonder model agent en taak bij (F3c).
                    actie=request.actie or "",
                    bevestigd=request.bevestigd,
                    werkvoorraad_id=request.werkvoorraad_id,
                    bronnen=request.bronnen,
                    bronnen_herkomst=request.bronnen_herkomst,
                    plugins=request.plugins,
                    beurtcontext_plek=request.beurtcontext_plek,
                    tools_laden=request.tools_laden,
                    ankerstap=request.ankerstap,
                    # Een subagent (ADR-016 §A3): zijn profiel en opdracht, en wat hij oplevert voor de ouder.
                    profiel=request.profiel,
                    opdracht=request.opdracht,
                    delegatie_id=request.delegatie_id,
                    budget=request.budget,
                    resultaat=run.resultaat,
                    # De centrale agent zet een subagent langs dezelfde ingang aan het werk.
                    kinderen=_KINDEREN,
                ),
                settings=settings,
                run=run,
                gesprek_id=request.conversation_id or "",
                user_id=gebruiker,
                meter=meter,
            )
            # De vorm en of het een subagent is: sinds ADR-016 §A7 is de centrale agent de enige vorm; het veld blijft in
            # de meting, zodat metingen van voor en na vergelijkbaar blijven.
            return gemeten(beurt, meter=meter, run=run, gesprek_id=request.conversation_id or "",
                           model=settings.llm_model, agentvorm="centraal", subagent=bool(request.profiel))

        if request.intake_actie is not None:
            # Een klik op een vraagkaartje (activiteit 1): altijd de werkgebied-worker.
            return gewone_beurt()
        if request.is_regie or (request.werkgebied_id and request.actie is None and request.modus == "auto"
                                and not request.doel and not request.doelen and opdracht_in(request.question or "")):
            # Een regie (ADR-012): het werk over deelgesprekken verdelen. Een klik, of een getypte opdracht
            # "zoek per deelvraag de bronnen"; zonder bevestigd plan alleen het voorstel.
            if not settings.legt_zelf_vast:
                return zonder_api()
            return regie_stroom(request, run, settings=settings, user_id=gebruiker,
                                start_kind=lambda verzoek, wie, ouder: start_beurt(verzoek, wie, ouder_run_id=ouder,
                                                                                    budget=True),
                                stop_kind=runs.vraag_stop)
        if request.is_werkgebied_annotatie:
            # Het werkgebied annoteren, als modus of actie: zonder `bevestigd` het voorstel, met de reeks
            # over de nieuwe bepalingen – per bepaling een gewone beurt, dus een eigen stroom en geen taak
            # in een node. Getypt gaat het langs de supervisor (de annotatie-agent, taak `werkgebied`).
            if not settings.legt_zelf_vast:
                return zonder_api()
            return werkgebied_annotatie_beurt(request, run, settings=settings, user_id=gebruiker)
        if request.doelen:
            # Meerdere onderdelen van één artikel: per onderdeel deze zelfde beurt, na elkaar.
            return reeks_run(request, run, settings=settings, user_id=gebruiker)
        return gewone_beurt()
    return maak


async def _kind_starten(verzoek: ChatRequest, wie: str, ouder: str) -> Run:
    return await start_beurt(verzoek, wie, ouder_run_id=ouder, budget=True)


async def _kind_stoppen(run: Run) -> None:
    await runs.vraag_stop(run)


#: Hoe de centrale agent een subagent start en stopt (ADR-016 §A3): de ene ingang, met de budgetpoort.
_KINDEREN = Kinderen(start=_kind_starten, stop=_kind_stoppen)


async def _budget_check(gebruiker: str = Depends(_aanroeper)) -> None:
    """De poort als dependency, voor `POST /v1/runs` (zie `controleer_budget`)."""
    await controleer_budget(gebruiker)


async def controleer_budget(gebruiker: str) -> None:
    """Weiger een nieuwe beurt als het tokenbudget van deze gebruiker op is.

    Een dependency en geen middleware, om dezelfde reden als `_rate_limit`: middleware buffert de
    SSE. De api is hier de autoriteit – deze dienst draait met meerdere replica's en houdt zijn
    eigen remmen in het procesgeheugen, dus een budget dat hier zou leven telt per replica.

    Fail-open: is de api niet bereikbaar, dan gaat de beurt door (zie `budget_toegestaan`). Een
    haperende boekhouding hoort het werk niet stil te leggen.

    Een lopende beurt wordt nooit afgekapt: dit is een poort vooraf. Raakt het budget halverwege op,
    dan maakt die beurt af – een halve annotatie is erger dan een kleine overschrijding.
    """
    if not settings.legt_zelf_vast:
        return
    if not gebruiker:
        # Zonder `X-User-Id` sloeg de poort zich over (fail-open), terwijl de beurt pas aan het eind vastliep op het
        # wegschrijven: de tokens waren dan op, buiten elk budget. De BFF zet de header altijd; ontbreekt hij, dan is
        # dat een fout van de aanroeper, en de beurt kan niet vastgelegd worden (review ronde 2).
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"reden": "gebruiker_ontbreekt", "melding": "Een beurt hoort bij een gebruiker (X-User-Id)."},
        )
    api = WetsanalyseApi(settings, gebruiker)
    try:
        toegestaan, stand = await api.budget_toegestaan()
    finally:
        await api.aclose()
    if toegestaan:
        return
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail={
            "reden": "budget_op",
            "melding": "Je tokenbudget voor deze periode is op.",
            "reset_op": stand.get("reset_op", ""),
        },
    )


@app.post("/v1/runs", status_code=status.HTTP_201_CREATED)
async def start_run(
    request: ChatRequest,
    gebruiker: str = Depends(_aanroeper),
    _auth: None = Depends(_check_auth),
    _rl: None = Depends(_rate_limit),
    _budget: None = Depends(_budget_check),
) -> RunStart:
    """Start een beurt als achtergrondtaak en geef het run_id terug.

    409 als er al een run voor dit gesprek loopt – dat is geen nettigheid maar bescherming:
    `thread_id == conversation_id`, dus twee gelijktijdige lussen schrijven door elkaar heen in
    dezelfde checkpointer-thread. De aanroeper hoort dan aan te haken bij het meegegeven run_id.

    Een subagent (`profiel`, `opdracht`, ADR-016 §A3) start alleen de centrale agent; hier is dat 422.
    """
    if request.profiel or request.opdracht is not None or request.delegatie_id or request.budget is not None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail={"reden": "subagent_intern", "melding": "Een subagent start alleen Lex zelf."})
    try:
        run = await start_beurt(request, gebruiker)
    except RunBestaatAl as al:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"reden": "run_loopt_al", "run_id": al.run_id},
        ) from al
    return RunStart(**run.samenvatting())


async def start_beurt(request: ChatRequest, gebruiker: str, *, ouder_run_id: str = "",
                      budget: bool = False) -> Run:
    """De enige weg naar een run: de route hierboven en de regisseur (ADR-012) gebruiken hem allebei.

    Een kind-run is dus een gewone run: hetzelfde gesprek-slot (`RunBestaatAl`), dezelfde eigenaar en dezelfde
    stroom met vastleggen en boeken. `budget` doet de poort vooraf hier; de route doet hem als dependency (429 vóór
    de body), de regisseur hier. `ouder_run_id` maakt de run een kind van een regierun."""
    if budget:
        await controleer_budget(gebruiker)
    # Het modelprofiel per rol uit het beheer (`agent/modelkeuze.py`): hoogstens elke minuut gelezen, gooit nooit.
    await modelkeuze.ververs(settings)
    run = await runs.start(
        conversation_id=request.conversation_id or "",
        vraag=request.question or "",
        maak_stroom=_stroom_voor(request, gebruiker),
        user_id=gebruiker,
        ouder_run_id=ouder_run_id,
    )
    logger.info(
        "run gestart",
        extra={
            "categorie": "functioneel",
            "run_id": run.run_id,
            "chat_session_id": run.conversation_id,
            "chat_vraag_lengte": len(request.question or ""),
            **({"ouder_run_id": ouder_run_id} if ouder_run_id else {}),
        },
    )
    return run


async def stop_met_kinderen(run: Run) -> None:
    """Stop een run en, als hij een regie is, zijn kinderen (ADR-012). De regisseur stopt ze zelf ook, maar die kan
    op een replica draaien die net wegviel; de vlag in de store bereikt elk kind."""
    await runs.vraag_stop(run)
    for kind in await runs.kinderen(run.run_id):
        await runs.vraag_stop(kind)


@app.get("/v1/runs/{run_id}/events")
async def run_events(
    run_id: str,
    vanaf: int = 0,
    gebruiker: str = Depends(_aanroeper),
    _auth: None = Depends(_check_auth),
) -> EventSourceResponse:
    """Kijk mee met een run: eerst wat je miste (vanaf `vanaf`), dan live.

    Bewust **geen** rate-limit: al het verkeer komt van één container-IP, en opnieuw aanhaken na een
    remount mag nooit op de limiet stuklopen. Losraken van deze stream laat de run ongemoeid – dat
    is het hele punt.
    """
    run = await runs.get(run_id, user_id=gebruiker)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onbekende run")

    async def event_generator() -> AsyncIterator[dict]:
        async for event in runs.volg(run, vanaf):
            yield {"data": json.dumps(event, ensure_ascii=False)}

    return EventSourceResponse(event_generator())


@app.post("/v1/runs/{run_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
async def stop_run(
    run_id: str,
    gebruiker: str = Depends(_aanroeper),
    _auth: None = Depends(_check_auth),
) -> RunStart:
    """Vraag een run te stoppen. 202, niet 204: stoppen is een verzoek, geen feit.

    De nodes zijn synchroon, dus een lopende LLM-call maakt zichzelf af; de run eindigt op de
    eerstvolgende grens. Wie hier 'gestopt' uit leest, leest een intentie."""
    run = await runs.get(run_id, user_id=gebruiker)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onbekende run")
    await stop_met_kinderen(run)
    return RunStart(**run.samenvatting())


@app.get("/v1/bronnen")
async def bronnen(_auth: None = Depends(_check_auth)) -> dict:
    """De bronconnectors (ADR-013) en of deze straat ze aanbiedt (`CONNECTOR_<NAAM>`). De werkplek toont in het menu
    *Bronnen en tools* alleen wat de straat aanbiedt én de beheerder aanzette (het register bij de api): een schakelaar
    die niets doet, is erger dan geen schakelaar. Uit de beschrijving, zonder connector met naam."""
    from bronmodel.connectors import CONNECTORS

    from agent.tools import connectors_aan

    aan = connectors_aan(settings)
    return {"bronnen": [{"naam": c.naam, "label": c.label, "brontype": c.brontype, "groep": c.groep,
                         "straat": c.naam in aan} for c in CONNECTORS.values()]}


def _met_straat(o) -> dict:
    """Een onderdeel als dict, met of deze straat het aanbiedt (`straat` is de naam van de vlag; de waarde staat in
    `Settings` onder dezelfde naam in kleine letters, zoals `connector_kamerstukken`)."""
    d = o.als_dict()
    if o.straat is None:
        d["aan"] = True
    elif hasattr(settings, o.straat.lower()):
        # Een vlag met standen (CENTRALE_AGENT: uit, meten, aan) is aan zodra ze niet `uit` is.
        waarde = getattr(settings, o.straat.lower())
        d["aan"] = waarde != "uit" if isinstance(waarde, str) else bool(waarde)
    else:   # een vlag die één module leest, zoals SKILL_REGELS (`agent/skill_regels.py`)
        d["aan"] = os.environ.get(o.straat, "").strip().lower() in ("1", "true", "ja", "yes")
    return d


@app.get("/v1/catalogus")
async def catalogus_lijst(_auth: None = Depends(_check_auth)) -> dict:
    """De catalogus van Lex (ADR-014): elk onderdeel met doel, model, herkomst en waar het in de repo staat, zonder
    de inhoud. Introspectie van wat draait, geen gegenereerd bestand."""
    from bronmodel.catalogus import SOORTEN

    from agent.catalogus import catalogus

    return {"soorten": list(SOORTEN), "onderdelen": [_met_straat(o) for o in catalogus()]}


@app.get("/v1/catalogus/{soort}/{naam}")
async def catalogus_onderdeel(soort: str, naam: str, _auth: None = Depends(_check_auth)) -> dict:
    """Eén onderdeel met zijn inhoud (methodetekst, regels met voorbeeldzinnen, de beschrijving van een connector) en
    de onderdelen die erop leunen."""
    from agent.catalogus import catalogus, onderdeel

    o = onderdeel(f"{soort}/{naam}")
    if o is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onbekend onderdeel")
    d = _met_straat(o) | {"inhoud": o.inhoud}
    d["gebruikt_door"] = [x.id for x in catalogus() if o.id in x.hangt_af_van]
    return d


def _verwijzingen_voluit(resultaat: object) -> None:
    """Zet in een leesresultaat elke verwijzing van een rij (`verwijst_naar`, bij de leestool een lijst id's) om naar
    `{id, label, link}`, met label en link uit de code: dezelfde vorm als het antwoordblok `extern`. Het venster tekent
    een verwijzing als knop naar dat stuk; met alleen het id viel het om (24 nov 2026). Een id dat geen externe
    vindplaats is, valt weg. Lex zelf krijgt het leesresultaat onveranderd: dit raakt alleen het venster."""
    from bronmodel.extern import externe_vindplaats

    if not isinstance(resultaat, dict):
        return
    for rij in resultaat.get("resultaten") or []:
        if not isinstance(rij, dict) or "verwijst_naar" not in rij:
            continue
        naar = rij["verwijst_naar"] if isinstance(rij["verwijst_naar"], list) else []
        rij["verwijst_naar"] = [{"id": vp.id, "label": vp.label, "link": vp.uri} for i in naar
                                if isinstance(i, str) and (vp := externe_vindplaats(i)) is not None]


@app.get("/v1/bronnen/{connector}/stukken/{stuk_id}")
async def bron_stuk(connector: str, stuk_id: str, offset: int = 0, tabel: int | None = None,
                    _auth: None = Depends(_check_auth)) -> dict:
    """Eén stuk uit een bronconnector, voor het bronvenster van de werkplek (het bronvenster-plan, PR 6). Generiek: de
    leestool en haar argument komen uit de beschrijving (`ConnectorBeschrijving.leestool`/`lees_argument`), dus geen code
    per connector, en de cache van de adapter wordt gedeeld met Lex. `offset` volgt het `vervolg` van het leesresultaat
    (een lang stuk komt per deel), `tabel` opent een tabel. 404 als de straat de connector niet aanbiedt: lezen van een
    stuk uit het gesprek mag zolang de straat het aanbiedt; de schakelaar per gesprek gaat over wat Lex gebruikt."""
    from bronmodel.connectors import CONNECTORS
    from starlette.concurrency import run_in_threadpool

    from agent.tools import connectors_aan, dispatch

    # De naam van de connector, of zijn brontype: een blok of bron in een antwoord kent alleen dat laatste.
    c = CONNECTORS.get(connector) or next((x for x in CONNECTORS.values() if x.brontype == connector), None)
    if c is None or c.naam not in connectors_aan(settings):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"reden": "connector_onbekend" if c is None else "connector_uit"})
    if len(stuk_id) > 200 or not any(stuk_id.lower().startswith(p.lower()) for p in c.id_prefixen):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"reden": "ongeldig_id"})
    args: dict = {c.lees_argument: stuk_id, "offset": max(offset, 0)}
    if tabel is not None:
        args["tabel"] = tabel
    # Een wettekst buiten de kennisgraaf vraagt de graaf eerst of de regeling erin staat (dan komt de tekst daarvandaan,
    # niet live): zonder graaf weigert de leestool, dus het venster krijgt er hier een (één verbinding per verzoek).
    graaf = None
    if c.brontype == "wettekst_live":
        from agent.adapters.graphdb_graph import make_graph
        graaf = make_graph(settings)
    try:
        ruw = await run_in_threadpool(dispatch, c.leestool, graaf, args, settings, bronnen=[c.naam])
    finally:
        if graaf is not None:
            graaf.close()
    try:
        resultaat = json.loads(ruw)
    except ValueError:
        resultaat = {"status": "fout", "reden": "onleesbaar", "melding": str(ruw)[:500]}
    _verwijzingen_voluit(resultaat)
    return {"connector": {"naam": c.naam, "label": c.label, "groep": c.groep, "brontype": c.brontype,
                          "id_prefixen": list(c.id_prefixen),
                          "metadata": [{"sleutel": m.sleutel, "label": m.label} for m in c.metadata]},
            "resultaat": resultaat}


@app.get("/v1/runs")
async def runs_van_gebruiker(
    actief: bool = False,
    gebruiker: str = Depends(_aanroeper),
    _auth: None = Depends(_check_auth),
) -> list[RunStand]:
    """De runs van de aanroeper die lopen of net eindigden (`RECENT_S`), nieuwste eerst.

    Voor de sidebar en de tab: zie je dat een beurt in een ander gesprek loopt of klaar is. Alleen je eigen runs,
    zoals bij `/events`. Geen rate-limit: de werkplek peilt dit zolang er iets loopt, en het is één lichte query.
    Alleen `?actief=true` bestaat; een volledige runhistorie hoort hier niet (die staat in het gesprek)."""
    if not actief:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Alleen ?actief=true wordt ondersteund")
    return [RunStand(**run.stand()) for run in await runs.voor_gebruiker(gebruiker)]


@app.get("/v1/conversations/{conversation_id}/run")
async def actieve_run(
    conversation_id: str,
    gebruiker: str = Depends(_aanroeper),
    _auth: None = Depends(_check_auth),
) -> RunStart | None:
    """De run van dit gesprek waar je op kunt aanhaken, of niets.

    Dit is wat de werkplek bij binnenkomst vraagt. Ook een net afgeronde run telt mee: kom je terug
    binnen de bewaartermijn, dan hoor je de uitkomst alsnog te zien."""
    run = await runs.actief_voor(conversation_id, user_id=gebruiker)
    return RunStart(**run.samenvatting()) if run else None


def run() -> None:
    """`uv run graph-qa`: lokaal starten. Standaard alleen op deze machine (SonarQube S8392); wie hem van buiten wil
    bereiken zet `HOST` zelf. De container start niet hier maar met de CMD van de Dockerfile, achter de ingress."""
    import os

    import uvicorn
    uvicorn.run(
        "api.main:app",
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8080")),
        reload=False,
    )


if __name__ == "__main__":
    run()
