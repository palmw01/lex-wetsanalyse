"""De regisseur (ADR-012): het werk in een werkgebied verdelen over kindgesprekken, volgen en bundelen.

Een vaste workflow (ADR-010, laag 2), geen node en geen model. Hij draait als eigen stroom in `_stroom_voor`, net als
de reeks, omdat hij zelf runs start:

1. **Het plan** komt uit de stand bij de api (`plan.py`). Zonder `plan_id` gelijk aan dat van nu: alleen het voorstel
   met een bevestiging (`soort: "regie"`). De jurist start, nooit Lex.
2. **De regie** wordt een delegatie bij de api (soort `regie`; één per werkgebied en één per gebruiker, 409 anders),
   met een hartslag.
3. **Per taak een kindgesprek** (`ouder_id`, `delegatie_id`) en een gewone run met de actie van de taak, langs de ene
   ingang (`start_kind` = `api.main.start_beurt`, met `ouder_run_id`). Hoogstens `REGIE_PARALLEL` tegelijk.
4. **Volgen** met `await` op de taak van het kind, op deze replica; stoppen van de regie stopt de kinderen.
5. **De bundel** leest de stand bij de api na afloop (nooit modeltekst): opgeleverd, wacht op jou, mislukt of niet
   aan bod.

**Langs het scenario** (G11, `werkvolgorde.py`): met de actie `regie_uitwerken` ("werk dit werkgebied uit") kiest de
regisseur zelf de volgende fase van de werkvolgorde (de basisformuleringen, dan per stap van het happy scenario bronnen,
annoteren, begrippen en regels, dan de varianten) en maakt het plan van die ene fase. De stand staat bij de api
(`werkvoortgang`, soort `regie`): bij de start *in behandeling*, na een geslaagde fase *voorlopig afgerond*. Naspelen en
de open punten wijst hij aan; die doet de jurist. Een fase die niet in de set activiteiten van het werkgebied staat
(G8: de keuze van de jurist, anders het advies bij de aanleiding), slaat hij over, met een melding.

De regisseur doet zelf geen besluit: opnemen, uitsluiten, beoordelen, afronden en accorderen zijn van de jurist.
`API_AANROEPEN` legt vast welke api-methoden hij gebruikt; `tests/test_regisseur.py` bewaakt dat.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Any

from ..observability import get_tracer
from ..wetsanalyse_api import GesprekVerdwenen, WetsanalyseApi, WetsanalyseApiFout
from . import werkvolgorde as wv
from .plan import (OPDRACHT_KOP, TAAKAGENT_ACTIE, Opdracht, Plan, Taak, kind_verzoek, met_id, plan_annoteren,
                   plan_begrippen_uitwerken, plan_bronnen, plan_taakagent)

logger = logging.getLogger("graph_qa.regie")

#: Hoeveel kinderen er standaard tegelijk lopen, en hoeveel ten hoogste (ADR-012, *Hoeveel tegelijk*).
REGIE_PARALLEL = 2
MAX_PARALLEL = 3
#: Hoe vaak de regie bij de api laat weten dat hij leeft (de api verklaart hem na 3 minuten verweesd).
HARTSLAG_S = 30.0
#: Hoe vaak de regisseur kijkt of er om stoppen is gevraagd.
STOP_PEIL_S = 0.5

OPDRACHT_VAN_ACTIE: dict[str, Opdracht] = {"regie_bronnen": "bronnen", "regie_annoteren": "annoteren",
                                           "regie_begrippen": "begrippen_uitwerken"}
#: De actie van een plan langs de werkvolgorde (G11): de regisseur kiest de fase zelf, uit de stand bij de api.
UITWERKEN = "regie_uitwerken"

#: Het profiel van een regiekind (ADR-016 §A2: `retrieval`, de ophaalstap, `kiesbaar: false`): het kind zoekt de bronnen
#: van één deelvraag of haalt op wat het annoteert, langs een route in code. Alleen op het event en in de meting: het
#: deelgesprek krijgt het niet, want doorvragen daar loopt met het profiel van het gesprek, en `retrieval` geeft JSON.
PROFIEL_KIND = "retrieval"

#: Het `plan_id` van de knop voor de volgende fase (ADR-016 §A5, *Fasen*): geen bevestigd plan, maar "maak het plan op
#: de stand van dat moment". De bundel van een fase kan het plan van de volgende niet vooraf vastleggen, want dat hangt af
#: van de besluiten van de jurist ertussen. Een klik geeft daarom eerst het plan van nu, met de gewone bevestiging.
VOLGENDE_FASE = "0" * 16

#: De fasen van "werk dit werkgebied uit" (agentset M04, G11): de fasen van de methode, elk eindigt waar de jurist beslist.
FASEN_TEKST = wv.FASEN_TEKST

#: De api-methoden die de regisseur gebruikt. Geen besluit: geen opnemen, uitsluiten, beoordelen, afronden of accorderen.
API_AANROEPEN = frozenset({
    "haal_werkgebied", "haal_bronselectie", "haal_annotatie_werkvoorraad", "start_bronnen_run", "haal_bronnen_run",
    "lijst_begrippen", "haal_kaartvoorstellen",
    "lijst_scenarios", "haal_werkvoortgang", "zet_werkvoortgang",
    "meld_bronnen_loopt", "zet_bronnen_uitkomst", "meld_bronnen_mislukt",
    "start_delegatie", "wijzig_delegatie", "maak_gesprek", "voeg_bericht_toe", "aclose"})

# "zoek per deelvraag de bronnen", "annoteer per deelvraag de kern", "laat Lex per deelvraag de bronnen bepalen", en
# (meting ADR-016 A5, M03) "kun je voor al mijn deelvragen tegelijk uitzoeken welke bepalingen erbij horen?".
_PER_DEELVRAAG = re.compile(r"\bper\s+deelvraag\b|\b(?:voor\s+)?(?:elke|iedere)\s+deelvraag\b|\bper\s+deelvragen\b"
                            r"|\b(?:al|alle)\s+(?:mijn\s+|de\s+|onze\s+)?deelvragen\b", re.I)
_VRAAGWOORD = re.compile(r"^\s*(?:hoe|wat|waarom|welke|wanneer|wie|waar|is|zijn|kan\s+ik|moet)\b", re.I)
# De bronnen of bepalingen zijn wat er gezocht wordt, niet waar iets over gaat ("zoek uit wat de memorie van toelichting
# zegt over de bepalingen", V03): geen "over" ertussen.
_BRONNEN = re.compile(r"\b(?:uit)?(?:zoek|bepaal|verzamel|vind)\w*\b(?:(?!\bover\b).)*\b(?:bron|bepaling)", re.I)
_ANNOTEER = re.compile(r"\bannote(?:er|ren)\b", re.I)
# "werk alle begrippen uit", "werk de begrippen volledig uit", "alle begrippen uitwerken": een verzoek over de begrippen
# van het werkgebied als geheel. "Werk het begrip termijn uit" is één begrip en gaat naar de begrippen-agent.
_BEGRIPPEN_UITWERKEN = re.compile(r"\b(?:alle|de|mijn|onze)\s+begrippen\s+(?:volledig\s+|verder\s+)?uit(?:werken)?\b",
                                  re.I)


def opdracht_in(tekst: str) -> Opdracht | None:
    """Een getypte opdracht aan de regisseur: "per deelvraag" met bronnen zoeken of annoteren, in de vorm van een
    verzoek. Een vraag ("hoe annoteer ik per deelvraag?") is het niet. Met beide gaat eerst de bronnenronde: annoteren
    kan pas als de jurist de bronnen opnam. "Werk alle begrippen uit" is de regie over de begrippen."""
    if not tekst or _VRAAGWOORD.match(tekst):
        return None
    if _BEGRIPPEN_UITWERKEN.search(tekst):
        return "begrippen_uitwerken"
    if not _PER_DEELVRAAG.search(tekst):
        return None
    if _BRONNEN.search(tekst):
        return "bronnen"
    if _ANNOTEER.search(tekst):
        return "annoteren"
    return None


StartKind = Callable[[Any, str, str], Awaitable[Any]]      # (ChatRequest, gebruiker, ouder_run_id) → Run
StopKind = Callable[[Any], Awaitable[None]]


@dataclass
class Afloop:
    """Hoe één kind afliep, voor de bundel."""
    taak: Taak
    gesprek_id: str = ""
    run_id: str = ""
    uitkomst: str = "niet_gestart"      # klaar | leeg | gestopt | mislukt | niet_gestart | budget_op
    reden: str = ""


def agent_afloop(resultaat: dict[str, Any] | None) -> tuple[str, str]:
    """Hoe een kind van een taakagent (begrippen, regels) afliep, uit de uitkomst van de agent en niet uit de run: die
    eindigt ook als *klaar* als de agent weigerde, haperde of niets voorstelde (review dec 2026, GK1). `klaar` alleen
    met minstens één voorstel; `leeg` is gedaan zonder voorstel (de fase is dan niet af); `mislukt` met een reden."""
    u = (resultaat or {}).get("agent_uitkomst") or {}
    status = u.get("status")
    if not status:
        return "mislukt", "de agent gaf geen uitkomst"
    if status == "fout":
        return "mislukt", "de agent haperde"
    if status == "geweigerd":
        reden = " ".join(str(u.get("reden") or "").split())
        return "mislukt", (reden[:157] + "…" if len(reden) > 160 else reden) or "de agent startte niet"
    if status == "bevestiging":
        return "leeg", "wacht op je bevestiging in het deelgesprek"
    if not u.get("voorstellen"):
        return "leeg", "geen voorstel; wat ontbreekt, staat in het deelgesprek"
    return "klaar", ""


def _getal(n: int | None) -> str:
    return f"{n or 0:,}".replace(",", ".")


def _gesprekken(n: int) -> str:
    return "deelgesprek" if n == 1 else "deelgesprekken"


def voorstel_tekst(plan: Plan, parallel: int) -> str:
    """Wat Lex zegt vóór de bevestiging: het plan, de kosten en wat er niet meegaat."""
    n = len(plan.taken)
    if plan.opdracht in TAAKAGENT_ACTIE:
        wie = "de begrippen-agent stelt de begrippen voor" if plan.opdracht == "begrippen" else \
            "de regels-agent stelt de afleidingsregels op"
        kop = f"In een eigen deelgesprek: {wie}, uit wat er nu geannoteerd is."
    elif plan.opdracht == "begrippen_uitwerken":
        kop = (f"Ik werk **{n}** {'begrip' if n == 1 else 'begrippen'} uit, elk in een eigen deelgesprek: de "
               "brondefinitie, zo nodig een definitievoorstel, de uitleg in B1, de toelichting, voorbeelden en de "
               "relaties. Wat er al staat, laat ik staan.")
    elif plan.opdracht == "bronnen":
        kop = f"Ik zoek de bronnen per deelvraag, elk in een eigen deelgesprek: **{n}** {_gesprekken(n)}."
    else:
        b = sum(len(t.eenheden) for t in plan.taken)
        kop = (f"Ik annoteer **{b}** {'bepaling' if b == 1 else 'bepalingen'} onder de deelvragen, elk deel in een "
               f"eigen deelgesprek: **{n}** {_gesprekken(n)}.")
    regels = [kop, ""]
    if plan.volgorde:
        fase = next(t for f, _, t in wv.FASEN if f == plan.fase)
        regels = [f"**{plan.stap[0].upper()}{plan.stap[1:]} · fase {plan.fase}: {fase}**", "", *regels]
    for t in plan.taken:
        regel = f"- {t.titel}" + (f": {t.vraag}" if t.vraag and t.onder_deelvraag else "")
        if t.soort == "begrippen_uitwerken" and t.labels:
            regel += f" (mist: {', '.join(t.labels)})"
        if t.soort in ("annoteren", "begrippen_uitwerken") and t.schatting:
            regel += f" (~{_getal(t.schatting)} tokens)"
        regels.append(regel)
    regels.append("")
    if plan.opdracht in TAAKAGENT_ACTIE:
        regels.append("Dat kost geen tokens: de agent werkt in code, zonder model. Wat hij voorstelt, is een concept; "
                      "accorderen doe jij.")
    elif plan.opdracht == "bronnen":
        regels.append("Het zoeken in de graaf gebeurt in code; daarna kiest een modelstap per deelvraag de kernbepalingen "
                      "uit wat er gevonden is. Dat kost tokens; ligt er nog een zoekronde van eerder op dezelfde stand, dan "
                      "niet. Wat Lex vindt, is een voorstel; je neemt per deelvraag zelf op wat je houdt.")
    elif plan.opdracht == "begrippen_uitwerken" and not plan.schatting:
        regels.append("Een schatting kan ik nog niet geven: er zijn nog geen kaartvoorstellen van jou om op te baseren.")
    elif plan.schatting:
        regels.append(f"Naar schatting ~{_getal(plan.schatting)} tokens, hoogstens ~{_getal(plan.hoog)}"
                      + (f"; je hebt nog ~{_getal(plan.resterend)}." if plan.resterend is not None else "."))
    else:
        regels.append("Een schatting kan ik nog niet geven: er zijn nog geen annotatiebeurten van jou om op te baseren.")
    regels.append(f"Er lopen er hoogstens {parallel} tegelijk. Laat dit venster open tot het klaar is; wat af is, "
                  "blijft staan als het onderweg stopt.")
    if plan.opdracht == "begrippen_uitwerken":
        regels.append("Alles komt als voorstel op de begripskaart; overnemen, afwijzen en accorderen doe jij.")
    if plan.buiten:
        regels += ["", "Niet in dit plan:"] + [f"- {z}" for z in plan.buiten]
    regels += _volgorde_regels(plan)
    return "\n".join(regels)


def _volgorde_regels(plan: Plan) -> list[str]:
    """Wat de werkvolgorde meldt en wat aan de jurist is (fase 4 en 5): de regie start het niet."""
    regels = []
    if plan.meldingen:
        regels += ["", "Over de volgorde:"] + [f"- {z}" for z in plan.meldingen]
    if plan.aan_jou:
        regels += ["", "Aan jou (dat start ik niet):"] + [f"- {z}" for z in plan.aan_jou]
    return regels


def _wacht(plan: Plan, a: Afloop, stand: dict[str, Any]) -> list[str]:
    """Wat er na één kind op de jurist wacht, uit de stand bij de api."""
    t = a.taak
    if plan.opdracht in TAAKAGENT_ACTIE:
        wat = "de voorgestelde begrippen" if plan.opdracht == "begrippen" else "de conceptregels"
        return [f"- {t.titel}: {wat} beoordelen en accorderen"] if a.uitkomst == "klaar" else []
    if plan.opdracht == "begrippen_uitwerken":
        open_ = (stand.get("voorstellen") or {}).get(t.begrip_id)
        if not open_:
            return []
        return [f"- {t.titel}: {open_} {'voorstel' if open_ == 1 else 'voorstellen'} op de begripskaart"]
    if plan.opdracht == "bronnen":
        telling = (stand.get("bronselectie") or {}).get(t.deelvraag_id) or {}
        if not telling.get("voorgesteld"):
            return []
        return [f"- {t.titel}: {telling['voorgesteld']} voorgestelde "
                f"{'bron' if telling['voorgesteld'] == 1 else 'bronnen'} in het paneel"]
    uit = []
    standen = [(stand.get("eenheden") or {}).get(i, "") for i in t.eenheden]
    if te_beoordelen := sum(1 for s in standen if s == "te_beoordelen"):
        uit.append(f"- {t.titel}: {te_beoordelen} "
                   f"{'bepaling' if te_beoordelen == 1 else 'bepalingen'} met markeringen te beoordelen")
    if a.uitkomst == "klaar" and (nieuw := sum(1 for s in standen if s == "nieuw")):
        uit.append(f"- {t.titel}: {nieuw} {'bepaling' if nieuw == 1 else 'bepalingen'} nog niet "
                   "geannoteerd (stopte op het budgetaandeel, of de annotatie botste met een collega)")
    return uit


def _bundel(plan: Plan, aflopen: list[Afloop], stand: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """De uitkomst in drie lijsten, uit de stand bij de api na afloop, en de tellingen voor de regie."""
    opgeleverd, wacht, mislukt = [], [], []
    for a in aflopen:
        t = a.taak
        if a.uitkomst == "klaar":
            opgeleverd.append(f"- {t.titel}")
        elif a.uitkomst == "leeg":
            mislukt.append(f"- {t.titel}: niets opgeleverd{f' ({a.reden})' if a.reden else ''}")
        elif a.uitkomst == "niet_gestart":
            mislukt.append(f"- {t.titel}: niet aan bod gekomen{f' ({a.reden})' if a.reden else ''}")
        elif a.uitkomst == "budget_op":
            mislukt.append(f"- {t.titel}: niet gestart, je tokenbudget is op")
        elif a.uitkomst == "gestopt":
            mislukt.append(f"- {t.titel}: gestopt")
        else:
            mislukt.append(f"- {t.titel}: mislukt{f' ({a.reden})' if a.reden else ''}")
        wacht += _wacht(plan, a, stand)
    delen = []
    if opgeleverd:
        delen += ["**Opgeleverd**", *opgeleverd, ""]
    if wacht:
        delen += ["**Wacht op jou**", *wacht, ""]
    if mislukt:
        delen += ["**Mislukt of niet aan bod**", *mislukt, ""]
    if plan.volgorde and mislukt:
        # Review graph-qa punt 7: een fase met een mislukt kind is niet af. Ze blijft *in behandeling*, dus de knop
        # hieronder komt bij deze fase terug in plaats van verder te gaan.
        opnieuw = ("de knop hieronder maakt het plan voor deze fase opnieuw, op de stand van dat moment."
                   if any(a.uitkomst in ("klaar", "leeg") for a in aflopen) else
                   "vraag *Werk dit werkgebied uit* opnieuw, dan maak ik het plan voor deze fase op de stand van dat moment.")
        delen.append("Deze fase is niet af: wat mislukte, niets opleverde of niet aan bod kwam, staat hierboven. Ze blijft "
                     "in behandeling; " + opnieuw)
    elif plan.volgorde:
        delen.append("Beoordeel wat er ligt; ik neem zelf niets op. De knop hieronder maakt het plan voor de volgende fase "
                     "van de werkvolgorde, op de stand van dat moment.")
    elif plan.opdracht == "begrippen_uitwerken":
        delen.append("Beoordeel per begrip de voorstellen op de begripskaart: neem over wat klopt, wijs af met een reden. "
                     "Een begrip accordeer je pas met een definitie en een voorbeeld.")
    elif plan.opdracht == "bronnen":
        delen.append("Neem per deelvraag in het paneel op wat je wilt houden. Daarna is de volgende fase annoteren wat je "
                     "opnam: de knop hieronder maakt dat plan op de stand van dat moment.")
    else:
        delen.append("Beoordeel de markeringen per bepaling; wat Lex voorstelt is geel tot jij beslist. Daarna is de "
                     "volgende fase de begrippen: *Stel begrippen voor*.")
    tellingen = {"opgeleverd": len(opgeleverd), "wacht": len(wacht), "mislukt": len(mislukt),
                 "kinderen": [{"titel": a.taak.titel, "gesprek_id": a.gesprek_id, "run_id": a.run_id,
                               "uitkomst": a.uitkomst} for a in aflopen]}
    return "\n".join(delen).strip(), tellingen


async def _stand_na(api: Any, plan: Plan) -> dict[str, Any]:
    """Wat er na afloop ligt: per deelvraag de telling van de bronselectie, of per bepaling haar stand."""
    if plan.opdracht in TAAKAGENT_ACTIE:
        return {}
    if plan.opdracht == "begrippen_uitwerken":
        return {"voorstellen": await _open_voorstellen(api, plan)}
    try:
        if plan.opdracht == "bronnen":
            ov = await api.haal_bronselectie(plan.werkgebied_id)
            return {"bronselectie": {v["id"]: v.get("telling") or {} for v in ov.get("deelvragen") or []}}
        voorraad = await api.haal_annotatie_werkvoorraad(plan.werkgebied_id)
        return {"eenheden": {e["bron_iri"]: (e.get("stand") or {}).get("status", "")
                             for e in voorraad.get("eenheden") or []}}
    except WetsanalyseApiFout:
        logger.warning("regie: de stand na afloop is niet te lezen", extra={"categorie": "technisch"})
        return {}


async def _open_voorstellen(api: Any, plan: Plan) -> dict[str, int]:
    """Per begrip het aantal kaartvoorstellen dat op de jurist wacht."""
    uit: dict[str, int] = {}
    for t in plan.taken:
        try:
            data = await api.haal_kaartvoorstellen(plan.werkgebied_id, t.begrip_id)
        except WetsanalyseApiFout:
            continue
        uit[t.begrip_id] = sum(1 for v in data.get("voorstellen") or [] if v.get("status") == "open")
    return uit


async def _plan_begrippen(api: Any, werkgebied_id: str) -> Plan:
    """Het plan voor de begrippen: de lijst, en de mediaan per kaartactie uit de kaartvoorstellen van het eerste begrip
    (de schatting is per gebruiker, niet per begrip)."""
    lijst = await api.lijst_begrippen(werkgebied_id)
    schatting: dict[str, Any] = {}
    budget: dict[str, Any] = {}
    if eerste := next((str(b["id"]) for b in lijst.get("begrippen") or [] if b.get("id")), ""):
        with contextlib.suppress(WetsanalyseApiFout):
            data = await api.haal_kaartvoorstellen(werkgebied_id, eerste)
            schatting, budget = data.get("schatting") or {}, data.get("budget") or {}
    return plan_begrippen_uitwerken(werkgebied_id, lijst, schatting, budget)


async def plan_van(api: Any, werkgebied_id: str, opdracht: Opdracht) -> Plan:
    """Het plan uit de stand bij de api: dezelfde stand geeft hetzelfde plan, zonder tokens."""
    if opdracht == "begrippen_uitwerken":
        return await _plan_begrippen(api, werkgebied_id)
    if opdracht == "bronnen":
        return plan_bronnen(werkgebied_id, await api.haal_bronselectie(werkgebied_id))
    return plan_annoteren(await api.haal_werkgebied(werkgebied_id), await api.haal_annotatie_werkvoorraad(werkgebied_id))


def _geannoteerd(werkgebied: dict[str, Any], werkvoorraad: dict[str, Any], deelvragen: set[str] | None) -> bool:
    """Heeft een bepaling onder deze deelvragen (None: het hele werkgebied) al een annotatie?"""
    al = [e for e in werkvoorraad.get("eenheden") or [] if (e.get("stand") or {}).get("status", "nieuw") != "nieuw"]
    if deelvragen is None:
        return bool(al)
    bronnen = {b for d in werkgebied.get("deelvragen") or [] if str(d.get("id")) in deelvragen for b in d.get("bronnen") or []}
    return any(bronnen & set(e.get("selecties") or []) for e in al)


async def plan_volgorde(api: Any, werkgebied_id: str) -> Plan:
    """Het plan van de volgende fase langs de werkvolgorde (G11), uit de stand bij de api, zonder tokens en zonder iets
    te schrijven. Een fase zonder werk slaat het over; wat het oversloeg, staat in de meldingen."""
    wg = await api.haal_werkgebied(werkgebied_id)
    scenarios = await api.lijst_scenarios(werkgebied_id)
    volgorde = wv.bepaal(wg, scenarios)
    voortgang = await api.haal_werkvoortgang(werkgebied_id, wv.SOORT)
    stand = wv.standen(voortgang)
    revisies = wv.revisies(voortgang)
    meldingen = list(volgorde.meldingen)
    aan_jou = tuple(wv.aan_jou(volgorde, stand, scenarios))
    cache: dict[str, Any] = {}

    async def werkvoorraad() -> dict[str, Any]:
        if "wv" not in cache:
            cache["wv"] = await api.haal_annotatie_werkvoorraad(werkgebied_id)
        return cache["wv"]

    for eenheid, fase in wv.kandidaten(volgorde, stand):
        opdracht = wv.OPDRACHT_VAN_FASE[fase]
        filter_ = {d.id for d in eenheid.deelvragen} if eenheid.id not in (wv.WERKGEBIED, wv.BASIS) else None
        if opdracht in TAAKAGENT_ACTIE and not _geannoteerd(wg, await werkvoorraad(), filter_):
            # Begrippen en regels rusten op annotaties: zonder geannoteerde bepaling bij deze eenheid start de taakagent
            # niet, en de regie springt niet stil vooruit (de jurist blijft de poort tussen annoteren en 3a/3b).
            meldingen.append("De basisformuleringen komen zodra er iets geannoteerd is; ik begin bij de eerste stap."
                             if eenheid.soort == "basis" else
                             f"{eenheid.label[0].upper()}{eenheid.label[1:]}, fase {fase}: wacht tot er een bepaling "
                             "van deze stap geannoteerd is.")
            continue
        if opdracht == "bronnen":
            if "bs" not in cache:
                cache["bs"] = await api.haal_bronselectie(werkgebied_id)
            plan = plan_bronnen(werkgebied_id, cache["bs"], deelvragen=filter_)
        elif opdracht == "annoteren":
            plan = plan_annoteren(wg, await werkvoorraad(), deelvragen=filter_)
        else:
            plan = plan_taakagent(werkgebied_id, opdracht, eenheid.label)
        if not plan.taken:
            meldingen.append(f"{eenheid.label[0].upper()}{eenheid.label[1:]}, fase {fase}: niets te doen"
                             + (f" ({'; '.join(plan.buiten)})" if plan.buiten else "") + ".")
            continue
        return met_id(replace(plan, fase=fase, eenheid=eenheid.id, stap=eenheid.label, aan_jou=aan_jou,
                               meldingen=tuple(meldingen), revisie=revisies.get(wv.onderwerp(fase, eenheid.id))))
    if not any(e.fasen for e in volgorde.eenheden):
        klaar = "Geen fase die ik doe (bronnen, annoteren, begrippen, regels) staat in de set van dit werkgebied."
    elif volgorde.buiten_set:
        klaar = "De fasen die ik doe en die in de set van dit werkgebied staan, zijn bij elke stap gedaan."
    else:
        klaar = "Alle fasen die ik doe (bronnen, annoteren, begrippen, regels) zijn bij elke stap gedaan."
    return Plan(opdracht="bronnen", werkgebied_id=werkgebied_id, taken=(), aan_jou=aan_jou, meldingen=tuple(meldingen),
                buiten=(klaar,))


def voorstel(plan: Plan, parallel: int, *, bevestigd: str = "") -> tuple[str, dict[str, Any] | None]:
    """Wat Lex vóór een regie zegt, en de bevestiging die de jurist start (geen als er niets te verdelen is). Dezelfde
    tekst en knop voor de regie zelf en voor de tool `regie_plan` van de centrale agent (ADR-016 §A5)."""
    if not plan.taken:
        return (("Er is nu niets te verdelen." if not plan.buiten
                 else "Er is nu niets te verdelen:\n" + "\n".join(f"- {z}" for z in plan.buiten))
                + "\n".join(["", *_volgorde_regels(plan)]).rstrip()), None
    tekst = voorstel_tekst(plan, parallel)
    if bevestigd:
        tekst = "Het plan veranderde sinds je het bevestigde; ik ben niet begonnen. Dit is het plan van nu.\n\n" + tekst
    return tekst, {"soort": "regie", "werkgebied_id": plan.werkgebied_id, "aantal": len(plan.taken),
                   "schatting": plan.schatting, "plan_id": plan.plan_id, "opdracht": plan.opdracht,
                   **({"volgorde": True} if plan.volgorde else {})}


def volgende_fase(plan: Plan) -> dict[str, Any] | None:
    """De knop voor de volgende fase onder de bundel van de bronnen (ADR-016 §A5): annoteren wat de jurist opnam, met
    het plan op de stand van het moment van de klik. Na annoteren volgt geen regie maar een taak (de begrippen). Langs de
    werkvolgorde (G11) volgt na elke fase de knop voor de volgende fase, welke dat ook is."""
    if plan.volgorde:
        return {"soort": "regie", "werkgebied_id": plan.werkgebied_id, "aantal": 1, "schatting": None,
                "plan_id": VOLGENDE_FASE, "opdracht": plan.opdracht, "volgorde": True}
    if plan.opdracht != "bronnen" or not plan.taken:
        return None
    return {"soort": "regie", "werkgebied_id": plan.werkgebied_id, "aantal": len(plan.taken), "schatting": None,
            "plan_id": VOLGENDE_FASE, "opdracht": "annoteren"}


async def regie_stroom(
    request: Any,
    run: Any,
    *,
    settings: Any,
    user_id: str,
    start_kind: StartKind,
    stop_kind: StopKind,
    api: Any | None = None,
    graph: Any | None = None,
    parallel: int | None = None,
    hartslag_s: float = HARTSLAG_S,
) -> AsyncIterator[dict[str, Any]]:
    """De regie in het regiegesprek; legt zelf vast, zoals `werkgebied_annotatie_beurt`.

    `api` en `graph` zijn er voor tests; `start_kind` en `stop_kind` geeft `api/main.py` mee (de ene ingang)."""
    werkgebied_id: str = request.werkgebied_id
    gesprek_id: str = request.conversation_id or ""
    run_id: str = getattr(run, "run_id", "") or ""
    uitwerken = request.actie == UITWERKEN
    opdracht: Opdracht = OPDRACHT_VAN_ACTIE.get(request.actie or "") or opdracht_in(request.question) or "bronnen"
    parallel = max(1, min(MAX_PARALLEL, parallel or getattr(settings, "regie_parallel", REGIE_PARALLEL)))
    eigen_api = api is None
    api = api or WetsanalyseApi(settings, user_id)

    async def leg_vast(tekst: str, **velden: Any) -> AsyncIterator[dict[str, Any]]:
        yield {"type": "token", "content": tekst}
        try:
            await api.voeg_bericht_toe(gesprek_id, {"rol": "assistant", "tekst": tekst, "run_id": run_id, **velden})
        except GesprekVerdwenen:
            return
        yield {"type": "opgeslagen", "run_id": run_id, **velden}

    try:
        yield {"type": "status", "message": "Lex · Regie: het plan maken uit de stand van het werkgebied"}
        plan = await plan_volgorde(api, werkgebied_id) if uitwerken else await plan_van(api, werkgebied_id, opdracht)
        bevestigd = getattr(request, "plan_id", "") or ""
        if not plan.taken or bevestigd != plan.plan_id:
            # De knop voor de volgende fase bevestigt geen plan: hij vraagt het plan van nu (`VOLGENDE_FASE`).
            tekst, bevestiging = voorstel(plan, parallel, bevestigd="" if bevestigd == VOLGENDE_FASE else bevestigd)
            async for ev in leg_vast(tekst, **({"bevestiging": bevestiging} if bevestiging else {})):
                yield ev
            return

        try:
            regie = await api.start_delegatie({
                "soort": "regie", "werkgebied_id": werkgebied_id, "gesprek_id": gesprek_id, "opdracht": plan.opdracht, "plan_id": plan.plan_id, "plan": plan.als_dict(),
                "budget_aandeel": sum(t.aandeel or 0 for t in plan.taken)})
        except WetsanalyseApiFout as fout:
            if fout.status != 409:
                raise
            tekst = ("Er loopt al een regie in dit werkgebied, of een andere regie van jou. Wacht tot die klaar is, "
                     "of stop hem in zijn regiegesprek.")
            async for ev in leg_vast(tekst):
                yield ev
            return
        regie_id = str(regie["id"])
        artefact = {"soort": "regie", "ref": {"werkgebied_id": werkgebied_id, "regie_id": regie_id},
                    "titel": f"Regie · {OPDRACHT_KOP[plan.opdracht].lower()}"}
        # Staat de fase al in behandeling (een eerdere ronde met een mislukt kind), dan weigert de api `starten`; de
        # revisie die het plan las, geldt dan nog voor het afronden.
        voortgang = await _zet_stand(api, plan, "starten", plan.revisie) or plan.revisie
        yield {"type": "regie", "fase": "start", "regie_id": regie_id, "plan": plan.als_dict()}

        wachtrij: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        uitvoering = asyncio.create_task(_voer_uit(
            plan, regie_id, wachtrij, request=request, run=run, settings=settings, user_id=user_id, api=api,
            graph=graph, parallel=parallel, hartslag_s=hartslag_s, start_kind=start_kind, stop_kind=stop_kind))
        while (taakevent := await wachtrij.get()) is not None:
            yield taakevent
        aflopen: list[Afloop] = await uitvoering

        stand = await _stand_na(api, plan)
        tekst, tellingen = _bundel(plan, aflopen, stand)
        gestopt = bool(getattr(run, "stop_gevraagd", False))
        # Een kind zonder voorstel (`leeg`) is geen storing van de regie: zij eindigt klaar, maar de fase is niet af.
        alles_mis = all(a.uitkomst not in ("klaar", "leeg") for a in aflopen)
        eind = "gestopt" if gestopt else "mislukt" if alles_mis else "klaar"
        with contextlib.suppress(WetsanalyseApiFout):
            await api.wijzig_delegatie(regie_id, {"status": eind, "uitkomst": tellingen})
        if eind == "klaar" and all(a.uitkomst == "klaar" for a in aflopen):
            # Pas voorlopig afgerond als elk kind klaar is: anders slaat de werkvolgorde deze fase voortaan over en komt
            # de regie nooit terug bij de deelvraag die mislukte (review graph-qa punt 7).
            await _zet_stand(api, plan, "afronden", voortgang)
        logger.info("regie_afloop", extra={"categorie": "functioneel", "regie_id": regie_id, "run_id": run_id,
                                           "opdracht": plan.opdracht, "eind": eind, "taken": len(plan.taken),
                                           "opgeleverd": tellingen["opgeleverd"], "mislukt": tellingen["mislukt"]})
        yield {"type": "regie", "fase": "eind", "regie_id": regie_id, "uitkomst": eind, **tellingen}
        volgende = volgende_fase(plan) if eind == "klaar" else None
        async for ev in leg_vast(tekst, artefact=artefact, **({"bevestiging": volgende} if volgende else {})):
            yield ev
    except WetsanalyseApiFout as fout:
        logger.error("regie: api-fout", extra={"categorie": "technisch", "http_status": fout.status})
        yield {"type": "error", "message": "De regie kon de stand van het werkgebied niet lezen of bewaren; probeer "
               "het opnieuw.", "soort": "api", "status": fout.status}
    finally:
        if eigen_api:
            await api.aclose()


async def _zet_stand(api: Any, plan: Plan, actie: str, revisie: int | None = None) -> int | None:
    """De stand van de fase bij de api (G11): *in behandeling* bij de start, *voorlopig afgerond* na een geslaagde fase.
    Alleen langs de werkvolgorde; een storing kost alleen de stand (de volgende klik maakt dan het plan van deze fase
    opnieuw), nooit de regie."""
    if not plan.volgorde:
        return None
    try:
        uit = await api.zet_werkvoortgang(plan.werkgebied_id, wv.SOORT, wv.onderwerp(plan.fase, plan.eenheid), actie,
                                          verwachte_revisie=revisie, label=f"{plan.stap} · fase {plan.fase}")
        return int(uit.get("revisie") or 0) or None
    except WetsanalyseApiFout as fout:
        logger.warning("regie: de stand van de fase is niet bewaard", extra={
            "categorie": "technisch", "http_status": fout.status, "fase": plan.fase, "actie": actie})
        return None


async def _voer_uit(plan: Plan, regie_id: str, wachtrij: asyncio.Queue, *, request: Any, run: Any, settings: Any,
                    user_id: str, api: Any, graph: Any, parallel: int, hartslag_s: float,
                    start_kind: StartKind, stop_kind: StopKind) -> list[Afloop]:
    """De kinderen draaien, in een eigen taak: zo vallen ze onder de span van de regie (een kind-run erft de context van
    `create_task`), en hoeft geen span over een `yield` heen te lopen."""
    from ..models import ChatRequest

    tracer = get_tracer(__name__)
    werkgebied_id, run_id = plan.werkgebied_id, getattr(run, "run_id", "") or ""
    lopend: dict[int, Any] = {}
    stop = lambda: bool(getattr(run, "stop_gevraagd", False))  # noqa: E731
    try:
        with tracer.start_as_current_span("graph_qa.regie", attributes={
                "regie_id": regie_id, "run_id": run_id, "opdracht": plan.opdracht, "taken": len(plan.taken)}):
            hart = asyncio.create_task(_hartslag(api, werkgebied_id, regie_id, hartslag_s))
            waker = asyncio.create_task(_stopwacht(stop, lopend, stop_kind))
            try:
                if plan.opdracht == "bronnen":
                    await wachtrij.put({"type": "status", "message": "Lex · Regie: bepalingen zoeken voor het werkgebied"})
                    if reden := await _zoek_eenmaal(werkgebied_id, run, settings=settings, user_id=user_id, api=api,
                                                    graph=graph):
                        return [Afloop(taak=t, uitkomst="niet_gestart", reden=reden) for t in plan.taken]
                sem = asyncio.Semaphore(parallel)

                async def kind(index: int, taak: Taak) -> Afloop:
                    afloop = Afloop(taak=taak)
                    async with sem:
                        if stop():
                            afloop.reden = "de regie is gestopt"
                            return afloop
                        with tracer.start_as_current_span("graph_qa.regie.taak", attributes={
                                "regie_id": regie_id, "ouder_run_id": run_id, "index": index}) as span:
                            return await _draai_kind(index, taak, afloop, span, regie_id=regie_id, run_id=run_id,
                                                     werkgebied_id=werkgebied_id, request=request, user_id=user_id,
                                                     api=api, wachtrij=wachtrij, lopend=lopend, start_kind=start_kind,
                                                     maak_verzoek=ChatRequest)
                return list(await asyncio.gather(*(kind(i, t) for i, t in enumerate(plan.taken))))
            finally:
                for taak in (hart, waker):
                    taak.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await taak
    finally:
        await wachtrij.put(None)


async def _draai_kind(index: int, taak: Taak, afloop: Afloop, span: Any, *, regie_id: str, run_id: str,
                      werkgebied_id: str, request: Any, user_id: str, api: Any, wachtrij: asyncio.Queue,
                      lopend: dict[int, Any], start_kind: StartKind, maak_verzoek: Any) -> Afloop:
    begin = time.perf_counter()
    try:
        gesprek = await api.maak_gesprek({"titel": taak.titel, "werkgebied_id": werkgebied_id,
                                          "ouder_id": request.conversation_id or "", "delegatie_id": regie_id})
        afloop.gesprek_id = str(gesprek["id"])
        await wachtrij.put({"type": "regie_taak", "fase": "start", "regie_id": regie_id, "index": index,
                            "titel": taak.titel, "gesprek_id": afloop.gesprek_id, "profiel": PROFIEL_KIND})
        # De delegatie gaat mee (F03), maar alleen in de vorm die het verzoek aanneemt: een id van een andere vorm mag
        # het kind niet laten vallen (dan kost het alleen de markering bij doorvragen).
        verzoek = maak_verzoek(**kind_verzoek(taak, werkgebied_id=werkgebied_id, gesprek_id=afloop.gesprek_id),
                               **({"delegatie_id": regie_id} if re.fullmatch(r"[A-Za-z0-9]{1,64}", regie_id) else {}))
        kind_run = await start_kind(verzoek, user_id, run_id)
        afloop.run_id = kind_run.run_id
        if hasattr(span, "set_attribute"):
            span.set_attribute("run_id", kind_run.run_id)
        lopend[index] = kind_run
        await kind_run.taak
        afloop.uitkomst = kind_run.uitkomst or kind_run.status or "klaar"
        if afloop.uitkomst == "klaar" and taak.soort in TAAKAGENT_ACTIE:
            afloop.uitkomst, afloop.reden = agent_afloop(getattr(kind_run, "resultaat", None))
    except Exception as fout:  # noqa: BLE001 – één kind mag de regie niet breken
        detail = getattr(fout, "detail", None)
        if isinstance(detail, dict) and detail.get("reden") == "budget_op":
            afloop.uitkomst = "budget_op"
        else:
            afloop.uitkomst, afloop.reden = "mislukt", type(fout).__name__
            logger.warning("regie: een kind mislukte", exc_info=True,
                           extra={"categorie": "technisch", "regie_id": regie_id, "index": index})
    finally:
        lopend.pop(index, None)
    logger.info("regie_taak", extra={"categorie": "functioneel", "regie_id": regie_id, "ouder_run_id": run_id,
                                     "run_id": afloop.run_id, "index": index, "uitkomst": afloop.uitkomst,
                                     "duur_ms": round((time.perf_counter() - begin) * 1000)})
    await wachtrij.put({"type": "regie_taak", "fase": "eind", "regie_id": regie_id, "index": index,
                        "titel": taak.titel, "gesprek_id": afloop.gesprek_id, "uitkomst": afloop.uitkomst})
    return afloop


async def _zoek_eenmaal(werkgebied_id: str, run: Any, *, settings: Any, user_id: str, api: Any, graph: Any) -> str:
    """De zoekrun één keer vooraf, zodat de kinderen niet op elkaar wachten. Leeg als het lukte."""
    from ..agents import Context
    from ..bronnen_run import zoek_run
    eigen = graph is None
    if eigen:
        from ..adapters.graphdb_graph import make_graph
        graph = make_graph(settings)
    try:
        ctx = Context(api=api, settings=settings, user_id=user_id, run_id=getattr(run, "run_id", ""), graph=graph,
                      gestopt=lambda: bool(getattr(run, "stop_gevraagd", False)))
        return await zoek_run(ctx, werkgebied_id)
    finally:
        if eigen:
            with contextlib.suppress(Exception):
                graph.close()


async def _hartslag(api: Any, werkgebied_id: str, regie_id: str, elke_s: float) -> None:
    while True:
        await asyncio.sleep(elke_s)
        with contextlib.suppress(Exception):
            await api.wijzig_delegatie(regie_id, {"status": "loopt", "hartslag": True})


async def _stopwacht(stop: Callable[[], bool], lopend: dict[int, Any], stop_kind: StopKind) -> None:
    """Is de regie gestopt, dan stoppen de kinderen die lopen; wie nog wacht, start niet (`kind`). Hij blijft kijken
    tot de regie klaar is: een kind dat net startte toen de stop kwam, stopt dan alsnog."""
    gestopt: set[str] = set()
    while True:
        if stop():
            for kind_run in list(lopend.values()):
                if kind_run.run_id not in gestopt:
                    gestopt.add(kind_run.run_id)
                    with contextlib.suppress(Exception):
                        await stop_kind(kind_run)
        await asyncio.sleep(STOP_PEIL_S)
