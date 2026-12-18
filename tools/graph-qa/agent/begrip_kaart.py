"""Lex naast de kaart: één actie op één begrip, als voorstel per veld (spoor D, fase E).

`kaart_stroom` (via `kaart_beurt.kaart_kern`, een taak van de begrippen-agent): haal de run met invoer
bij de api (`GET …/begrippen/{id}/kaart-runs/{run}?invoer=true`), meld `…/loopt`, reken, en zet de
voorstellen terug (`PUT …/uitkomst`); de api toetst de garanties opnieuw. Het patroon van
`bronnen_run.py`. Het eigen endpoint `/v1/kaart-runs` is met F3e vervallen.

- **Zoek de brondefinitie** kost geen model: een graafquery op `bwb:definieertBegrip` voor de naam en de
  alternatieve termen, en per treffer zijn plaats (`plaats`): in het werkgebied, in een regeling van
  het werkgebied, in een regeling waar een begripsbepaling van het werkgebied naar verwijst
  (`q_verwezen`), of elders. Geen budgetpoort.
- **Scherper, uitleg, toelichting, betekenisverschil, voorbeelden en waardebereik** gebruiken het model (`begrippen_pipeline/kaartacties.py`),
  op `LLM_MODEL`: een oordeel over wetgeving. Vooraf de budgetpoort; het verbruik wordt geboekt op
  `kaart-<run>`, ook als de actie faalt.
- **Elk faalpad is zichtbaar**: run niet op te halen, graaf of model faalt, de api weigert de
  voorstellen, budget op, gestopt → `error` (of stil `done` bij stoppen) en `…/mislukt` bij de api.
- **Lege uitkomst is een antwoord**: geen brondefinitie, geen scherpere definitie – de api bewaart de
  `melding` bij de run, en de werkplek toont die.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
import logging
import re
from typing import Any, AsyncIterator, Awaitable, Callable

from bronmodel.taal import rangnummers

from . import modelkeuze
from .begrippen_pipeline import definities, kaartacties as ka
from .begrippen_run import manifest_uit, onderzoek_uit
from .bepaling_namen import bwb_van as _bwb, rijen as _rijen
from .bronnen_vinden import in_selectie
from .config import Settings
from .graph.queries import BEVAT, NS, PREFIXES, _lit
from .llm_stap import Rol
from .ports import GraphPort
from .wetsanalyse_api import WetsanalyseApi, WetsanalyseApiFout

logger = logging.getLogger("graph_qa.begrip_kaart")

MODEL_ACTIES = {"scherper", "uitleg", "toelichting", "betekenisverschil", "voorbeelden", "waardebereik"}
NAAM = {"brondefinitie": "Brondefinitie zoeken", "scherper": "Scherpere definitie", "uitleg": "Uitleg in B1",
        "toelichting": "Toelichting", "waardebereik": "Waardebereik",
        "betekenisverschil": "Betekenisverschil", "voorbeelden": "Voorbeelden"}
MAX_TREFFERS = 40
#: Rijen uit de graaf vóór de exacte toets (`_draagt`): een kort woord staat in veel langere termen.
MAX_RIJEN = 200


# --- de graaf (brondefinitie) ------------------------------------------------------------------

def q_brondefinities(termen: list[str], limit: int = MAX_RIJEN) -> str:
    """Op CONTAINS: de graaf kent ook één begrip voor meer termen ("directeur, inspecteur of ontvanger"). Of de term
    er echt bij hoort, zegt `_draagt`; daarom hier ruim."""
    bevat = " || ".join(f"CONTAINS(LCASE(STR(?begrip)), {_lit(t)})" for t in termen)
    return PREFIXES + f"""SELECT DISTINCT ?node ?begrip ?tekst ?aanhef WHERE {{
  ?node bwb:definieertBegrip ?begrip .
  FILTER(STRSTARTS(STR(?node), {_lit(NS)}))
  FILTER({bevat})
  ?node bwb:tekst ?tekst .
  OPTIONAL {{ ?ouder ({BEVAT}) ?node . ?ouder bwb:tekst ?aanhef }}
}} ORDER BY ?node LIMIT {limit + 1}"""


def q_onder(termen: list[str], limit: int = MAX_TREFFERS) -> str:
    """ "Onder X wordt verstaan: …" (Awb 1:2): de importer legt daar alleen aan het begin van de tekst `bwb:definieertBegrip` op, dus ook de tekst zelf.
    `definities.definiens` beslist of het een definitie is."""
    bevat = " || ".join(f"CONTAINS(LCASE(STR(?tekst)), {_lit(f'onder {t} w')}) || "
                        f"CONTAINS(LCASE(STR(?tekst)), {_lit(f'onder {t} verstaan')})" for t in termen)
    return PREFIXES + f"""SELECT DISTINCT ?node ?tekst WHERE {{
  ?node bwb:tekst ?tekst .
  FILTER(STRSTARTS(STR(?node), {_lit(NS)}))
  FILTER({bevat})
  FILTER(CONTAINS(LCASE(STR(?tekst)), "verstaan"))
}} ORDER BY ?node LIMIT {limit + 1}"""


def q_verwijzingen(iri: str) -> str:
    return PREFIXES + f"""SELECT DISTINCT ?naar ?anker WHERE {{
  <{iri}> bwb:heeftVerwijzing ?v . ?v bwb:naar ?naar .
  OPTIONAL {{ ?v bwb:ankerTekst ?anker }}
  FILTER(STRSTARTS(STR(?naar), {_lit(NS)}))
}} LIMIT 20"""


def q_teksten(iris: list[str]) -> str:
    waarden = " ".join(f"<{i}>" for i in iris)
    return PREFIXES + f"""SELECT ?node ?tekst ?aanhef WHERE {{
  VALUES ?node {{ {waarden} }}
  ?node bwb:tekst ?tekst .
  OPTIONAL {{ ?ouder ({BEVAT}) ?node . ?ouder bwb:tekst ?aanhef }}
}} LIMIT 20"""


_RANG = rangnummers(12)
_ANKER_LID = re.compile(r"\b(\w+)\s+lid\b", re.IGNORECASE)
_ANKER_ONDERDEEL = re.compile(r"\bonderdeel\s+([a-z]+)\b", re.IGNORECASE)


def doelen(naar: str, anker: str) -> list[str]:
    """Waar de verwijzing heen wijst, de meest precieze plek eerst: de graaf wijst soms naar het artikel, terwijl de
    ankertekst het lid en onderdeel noemt."""
    uit = [naar]
    lid = _RANG.get((m.group(1).lower() if (m := _ANKER_LID.search(anker or "")) else ""))
    if lid and ":lid:" not in naar:
        uit.insert(0, f"{naar}:lid:{lid}")
    if m := _ANKER_ONDERDEEL.search(anker or ""):
        uit.insert(0, f"{uit[0]}:o:{m.group(1).lower()}")
    return uit


def _draagt(begrip: str, tekst: str, aanhef: str, termen: set[str]) -> bool:
    """Definieert deze bepaling een van de termen? Exact, niet als deel van een langer woord."""
    gedefinieerd = definities.termen_van(begrip) if begrip else definities.gedefinieerde_termen(
        ka.Bron(bron_iri="urn:x", tekst=tekst, bron_hash="", aanhef=aanhef))
    return bool(set(gedefinieerd) & termen)


def volg(graph: GraphPort, t: ka.Treffer, termen: set[str], diepte: int = 2) -> ka.Treffer | None:
    """De definitie waarnaar een doorverwijzing wijst (S4), hoogstens `diepte` stappen, of None."""
    for r in _rijen(graph, q_verwijzingen(t.bron_iri)):
        rijen = {x["node"]: x for x in _rijen(graph, q_teksten(doelen(r["naar"], r.get("anker", ""))))}
        for iri in doelen(r["naar"], r.get("anker", "")):
            x = rijen.get(iri)
            if x is None or not _draagt("", x.get("tekst", ""), x.get("aanhef", ""), termen):
                continue
            doel = ka.Treffer(bron_iri=iri, tekst=x["tekst"], aanhef=x.get("aanhef", ""), term=t.term,
                              vindplaats=definitie_vindplaats_van(graph, iri), plaats="definitieverwijzing",
                              via=t.vindplaats)
            d = definities.definiens(ka.Bron(bron_iri=iri, tekst=doel.tekst, bron_hash="", aanhef=doel.aanhef))
            if d and not definities.verwijst_door(d, termen):
                return doel
            if diepte > 1 and d and (verder := volg(graph, doel, termen, diepte - 1)):
                return verder
    return None


def definitie_vindplaats_van(graph: GraphPort, iri: str) -> str:
    from .overzicht import definitie_vindplaats
    from .regelingnamen import regelingnamen

    plek = definitie_vindplaats(iri) or iri
    naam = regelingnamen(graph, {_bwb(iri)}).get(_bwb(iri))
    return f"{plek} – {naam}" if naam else plek


def q_verwezen(bwb_ids: list[str], limit: int = 200) -> str:
    """De regelingen waar een begripsbepaling uit deze regelingen naar verwijst (IW art. 2 → AWR)."""
    filters = " || ".join(f"STRSTARTS(STR(?vanuit), {_lit(NS + b + ':')})" for b in sorted(set(bwb_ids)))
    return PREFIXES + f"""SELECT DISTINCT ?naar WHERE {{
  ?vanuit bwb:definieertBegrip ?d ; bwb:heeftVerwijzing ?v .
  ?v bwb:naar ?naar .
  FILTER({filters})
  FILTER(STRSTARTS(STR(?naar), {_lit(NS)}))
}} LIMIT {limit}"""


def plaats(bron_iri: str, selecties: list[str], regelingen: set[str], verwezen: set[str]) -> str:
    if in_selectie(bron_iri, selecties):
        return "werkgebied"
    if _bwb(bron_iri) in regelingen:
        return "regeling"
    if _bwb(bron_iri) in verwezen:
        return "definitieverwijzing"
    return "elders"


def _gevolgd(graph: GraphPort, t: ka.Treffer, termen: set[str]) -> ka.Treffer:
    """Een definitie die alleen doorverwijst, wordt de definitie waarnaar ze wijst; lukt dat niet, dan blijft ze geel
    staan (`doorverwijzing`), nooit groen."""
    d = definities.definiens(ka.Bron(bron_iri=t.bron_iri, tekst=t.tekst, bron_hash="", aanhef=t.aanhef))
    if not d or not definities.verwijst_door(d, termen):
        return t
    return volg(graph, t, termen) or replace(t, doorverwijzing=True)


def zoek_brondefinities(graph: GraphPort, invoer: dict[str, Any]) -> ka.Uitkomst:
    from .overzicht import definitie_vindplaats
    from .regelingnamen import regelingnamen

    inhoud = invoer["begrip"]["inhoud"]
    termen = ka.termen(inhoud)
    if not termen:
        return ka.Uitkomst(melding="Het begrip heeft geen naam om op te zoeken.")
    selecties = [s["bron_iri"] for s in invoer.get("selecties") or []]
    regelingen = {_bwb(s) for s in selecties if _bwb(s)}
    gezocht = set(termen)
    rijen = [r for r in _rijen(graph, q_brondefinities(termen))
             if _draagt(r.get("begrip", ""), r.get("tekst", ""), r.get("aanhef", ""), gezocht)]
    gedekt = {r["node"] for r in rijen}
    rijen += [r for r in _rijen(graph, q_onder(termen))
              if r["node"] not in gedekt and _draagt("", r.get("tekst", ""), "", gezocht)]
    verwezen = {_bwb(r["naar"]) for r in _rijen(graph, q_verwezen(sorted(regelingen)))} - regelingen \
        if regelingen else set()
    namen = regelingnamen(graph, {_bwb(r["node"]) for r in rijen})
    per_node: dict[str, ka.Treffer] = {}
    for r in rijen[:MAX_TREFFERS]:
        iri = r["node"]
        if iri in per_node and not r.get("aanhef"):
            continue
        plek = definitie_vindplaats(iri) or iri
        naam = namen.get(_bwb(iri))
        per_node[iri] = ka.Treffer(bron_iri=iri, tekst=r.get("tekst", ""), aanhef=r.get("aanhef", ""),
                                   vindplaats=f"{plek} – {naam}" if naam else plek,
                                   term=r.get("begrip", "").strip() or termen[0],
                                   plaats=plaats(iri, selecties, regelingen, verwezen))
    treffers = [_gevolgd(graph, t, gezocht) for t in per_node.values()]
    voorstellen = ka.brondefinities(treffers, huidig=inhoud.get("definitie", ""))
    if voorstellen:
        return ka.Uitkomst(voorstellen=voorstellen)
    return ka.Uitkomst(melding=ka.geen_definitie_melding(treffers, termen))


# --- het model ------------------------------------------------------------------------------------

def reken_met_model(llm: Any, model: str, invoer: dict[str, Any], meting: dict[str, int]) -> ka.Uitkomst:
    manifest = manifest_uit(invoer["manifest"])
    onderzoek = onderzoek_uit(invoer.get("onderzoek"), manifest)
    # B-6: rust de actie op een voorgestelde definitie, dan draagt de invoer die definitie en `op_voorstel`.
    kant = ka.kant_van({**invoer["begrip"], "leden": invoer.get("leden") or [],
                        "op_voorstel": invoer.get("op_voorstel")}, manifest)
    actie = invoer["actie"]
    if actie == "scherper":
        return ka.scherper(llm, model, manifest, kant, meting, onderzoek)
    if actie == "voorbeelden":
        return ka.voorbeelden(llm, model, manifest, kant, meting, onderzoek)
    if actie == "uitleg":
        return ka.uitleg(llm, model, manifest, kant, meting)
    if actie == "toelichting":
        return ka.toelichting(llm, model, manifest, kant, meting)
    if actie == "waardebereik":
        return ka.waardebereik(llm, model, manifest, kant, meting)
    ander = ka.kant_uit(invoer.get("ander"), manifest)
    if ander is None:
        return ka.Uitkomst(melding="Er is geen begrip om mee te vergelijken.")
    return ka.verschil(llm, model, manifest, kant, ander, meting, onderzoek)


# --- de stroom ------------------------------------------------------------------------------------

def _status(bericht: str) -> dict[str, Any]:
    return {"type": "status", "message": f"Lex · {bericht}"}


def _graaf(settings: Settings) -> GraphPort:
    from .adapters.graphdb_graph import make_graph
    return make_graph(settings)


def _anthropic(settings: Settings) -> Any:
    from .adapters.anthropic_llm import AnthropicLLM
    return AnthropicLLM(settings)


async def _budget_op(settings: Settings, user_id: str,
                     budget_toegestaan: Callable[[], Awaitable[bool]] | None) -> bool:
    """Is het tokenbudget op? Zonder eigen poort die van de api, als graph-qa zelf vastlegt."""
    from .verbruik import budget_poort

    if budget_toegestaan is None and settings.legt_zelf_vast and user_id:
        budget_toegestaan = budget_poort(settings, user_id)
    return budget_toegestaan is not None and not await budget_toegestaan()


def _reken(actie: str, invoer: dict[str, Any], graph: GraphPort | None, settings: Settings, llm: Any, model: str,
           meting: dict[str, Any]) -> ka.Uitkomst:
    """Het eigenlijke werk, in een thread: brondefinities zoeken in de graaf, of het model laten voorstellen."""
    if actie not in MODEL_ACTIES:
        g = graph or _graaf(settings)
        try:
            return zoek_brondefinities(g, invoer)
        finally:
            if graph is None:
                g.close()
    return reken_met_model(llm, model, invoer, meting)


def _slot(uitkomst: ka.Uitkomst, api_run_id: str) -> list[dict[str, Any]]:
    """De events na het opslaan: wat er bij de kaart ligt, `opgeslagen` en `done`."""
    if uitkomst.voorstellen:
        n = len(uitkomst.voorstellen)
        regel = _status(f"{n} {'voorstel' if n == 1 else 'voorstellen'} bij de kaart")
    else:
        regel = _status(uitkomst.melding or "Geen voorstel")
    return [regel,
            {"type": "opgeslagen", "kaart_run": api_run_id, "voorstellen": len(uitkomst.voorstellen),
             "melding": uitkomst.melding, **({"onderzoek": uitkomst.onderzoek} if uitkomst.onderzoek else {})},
            {"type": "done"}]


async def kaart_stroom(werkgebied_id: str, begrip_id: str, api_run_id: str, run: Any, *, settings: Settings,
                       user_id: str, graph: GraphPort | None = None, maak_llm: Callable[[Any], Any] | None = None,
                       budget_toegestaan: Callable[[], Awaitable[bool]] | None = None,
                       api: WetsanalyseApi | None = None) -> AsyncIterator[dict[str, Any]]:
    """`graph`, `maak_llm`, `budget_toegestaan` en `api` zijn er voor tests."""
    from .verbruik import boek

    eigen_api = api is None
    api = api or WetsanalyseApi(settings, user_id)

    async def mislukt(reden: str) -> None:
        try:
            await api.meld_kaart_mislukt(werkgebied_id, begrip_id, api_run_id, reden)
        except Exception:  # noqa: BLE001 – de api ziet de run anders na vijf minuten als vastgelopen
            logger.warning("mislukte kaartrun niet gemeld", exc_info=True)

    def gestopt() -> bool:
        return run is not None and bool(run.stop_gevraagd)

    try:
        try:
            data = await api.haal_kaartrun(werkgebied_id, begrip_id, api_run_id)
            await api.meld_kaart_loopt(werkgebied_id, begrip_id, api_run_id)
        except WetsanalyseApiFout as fout:
            yield {"type": "error", "message": "Lex kon niet beginnen: de opdracht is niet op te halen.",
                   "soort": "api", "status": fout.status}
            return
        invoer = data["invoer"]
        actie = invoer["actie"]
        naam = invoer["begrip"]["inhoud"].get("naam", "")
        yield _status(f"{NAAM.get(actie, actie)} voor “{naam}”")
        if gestopt():
            await mislukt("Gestopt op verzoek.")
            yield {"type": "done"}
            return

        model, llm, meting = "", None, {"llm_calls": 0}
        if actie in MODEL_ACTIES:
            if await _budget_op(settings, user_id, budget_toegestaan):
                await mislukt("Het tokenbudget is op.")
                yield {"type": "error", "message": "Je tokenbudget voor deze periode is op.", "soort": "budget"}
                return
            model = settings.llm_model
            llm = (maak_llm or _anthropic)(settings)
        # Het verzoek vraagt het env-model; `llm_stap` zet daar de keuze van de beheerder voor (`stap:kaartactie`). De
        # herkomst en de boeking noemen het model dat echt draait (review dec 2026, L3).
        gedraaid = modelkeuze.model_voor([f"stap:{Rol.KAARTACTIE.naam}"], model) if model else ""

        try:
            uitkomst = await asyncio.to_thread(_reken, actie, invoer, graph, settings, llm, model, meting)
        except Exception as fout:  # noqa: BLE001 – een storing is een mislukte run, geen crash
            logger.exception("kaartrun mislukt", extra={"categorie": "technisch", "actie": actie})
            if llm is not None:
                await boek(api, llm, gedraaid, "", f"kaart-{api_run_id}")
            await mislukt(f"{NAAM.get(actie, actie)} faalde: {type(fout).__name__}")
            yield {"type": "error", "message": ("De graaf is mogelijk niet bereikbaar." if llm is None else
                                                "Het model gaf geen antwoord; probeer het opnieuw."),
                   "soort": "graaf" if llm is None else "model"}
            return
        tokens = await boek(api, llm, gedraaid, "", f"kaart-{api_run_id}") if llm is not None else 0
        if gestopt():
            await mislukt("Gestopt op verzoek.")
            yield {"type": "done"}
            return
        try:
            await api.zet_kaart_uitkomst(werkgebied_id, begrip_id, api_run_id, {
                "invoer_id": data["invoer_id"], "voorstellen": uitkomst.voorstellen, "melding": uitkomst.melding,
                "model": gedraaid, "promptversie": ka.promptversie(actie), "tokens": tokens,
                "meting": {**meting, **({"onderzoek": uitkomst.onderzoek} if uitkomst.onderzoek else {})}})
        except WetsanalyseApiFout as fout:
            await mislukt(f"Opslaan geweigerd ({fout.status}): {fout.reden}")
            yield {"type": "error", "message": "Lex had een voorstel, maar de api weigerde het op te slaan.",
                   "soort": "api", "status": fout.status}
            return
        for ev in _slot(uitkomst, api_run_id):
            yield ev
    finally:
        if eigen_api:
            await api.aclose()
