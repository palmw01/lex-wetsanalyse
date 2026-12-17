"""
Getypeerde domein-toollaag over de kennisgraaf.

Het model kiest voortaan uit deze bewerkingen i.p.v. vrije SPARQL te schrijven:
onze code bouwt de query deterministisch (agent/graph/queries.py) en voert die uit
via de GraphPort. Elke tool draagt in zijn beschrijving het "hoe"; de correctheid
zit in geteste code, niet in prompt-proza. raw_sparql blijft als gated escape.

De registry levert twee dingen aan de loop:
  - anthropic_schemas(): de model-facing tool-schema's
  - dispatch(name, graph, args): voert de tool uit en geeft resultaattekst terug
"""
from __future__ import annotations

import logging
import json
import re
from collections.abc import Callable
from typing import Any

import httpx
from bronmodel import NOG_NIET
from bronmodel.connectors import CONNECTORS as _BESCHRIJVINGEN
from bronmodel.extern import koop_id_uit_bron

from ..graph import queries, schema
from ..graph.results import parse_select
from ..graph.structuur import inhoudsopgave_resultaat
from ..mcp_client import MCPError, sparql_kern
from ..ports import GraphPort
from .jas_tools import JAS_TOOL_NAMEN, JAS_TOOLS  # noqa: F401 – re-exporteerd voor orchestrator
from .annotatie_tools import ANNOTATIE_TOOLS, ANNOTATIE_TOOL_NAMEN, dispatch_annotatie
from .begrip_tools import BEGRIP_TOOLS, BEGRIP_TOOL_NAMEN, dispatch_begrip
from .regel_tools import REGEL_TOOLS, REGEL_TOOL_NAMEN, dispatch_regel
from .scenario_tools import SCENARIO_TOOLS, SCENARIO_TOOL_NAMEN, dispatch_scenario
from .document_tools import DOCUMENT_TOOLS, DOCUMENT_TOOL_NAMEN, dispatch_document
from .connectortools import MODULES as CONNECTORMODULES, module_van
from . import omgeving
from ..resultaat import BUDGET, TeGroot, compact, fout, resultaat, geheel, pagina, per_eenheid, voorproef
from ..graph.structuur import natuurlijke_sleutel
from .. import overzicht
from ..regelingnamen import regelingnamen
from bronmodel.vindplaats import bepaling_label, vindplaats

logger = logging.getLogger("graph_qa.tools")

Handler = Callable[[GraphPort, dict[str, Any]], str]


def _obj(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


_STR = {"type": "string"}


# ------------------------------------------------------------------
# Handlers
# ------------------------------------------------------------------

#: Een fout van `dispatch` als tekst draagt haar code tussen haken: "Fout bij tool 'get_artikel' [ongeldige_invoer]: …".
#: `tool_execution` leest hem als foutcode (`tekstfoutcode`); zonder code was een fout in het event niet te diagnosticeren
#: (rooktest acceptatie 29 nov 2026: `get_artikel` op de Wet IB 2001, status error, foutcode leeg).
_TEKSTFOUT_RE = re.compile(r"^Fout bij tool '[^']*' \[(?P<code>[a-z_]+)\]")


def _tekstfout(name: str, code: str) -> str:
    return f"Fout bij tool '{name}' [{code}]"


def tekstfoutcode(raw: str) -> str:
    """De code van een tekstfout van `dispatch`, of "tool_fout" voor een tekstfout zonder code (van elders)."""
    if not raw.startswith("Fout bij tool"):
        return ""
    m = _TEKSTFOUT_RE.match(raw)
    return m.group("code") if m else "tool_fout"


def _aanduiding(a: dict[str, Any]) -> str:
    """Het artikelnummer óf het decimale bepaling-nummer – wat de aanroeper ook meegaf.

    De verwijzings- en contexttools accepteren allebei, want een divisie van een beleidsregel heeft
    geen artikelnummer. Zonder deze samenvoeging zou elk van die tools twee vrijwel identieke
    parameters dragen en zou het model moeten raden welke bij welke regeling hoort.
    """
    waarde = a.get("artikel") or a.get("nummer") or ""
    if not str(waarde).strip():
        raise ValueError("Geef 'artikel' (bv. '9') of 'nummer' (bv. '9.1') mee.")
    return str(waarde).strip()


def _geheel(waarde: Any, standaard: int, laag: int, hoog: int) -> int:
    """Een geheel getal uit de toolargumenten, begrensd; onzin wordt de standaard."""
    try:
        return max(laag, min(hoog, int(waarde)))
    except (TypeError, ValueError):
        return standaard


# Een zoek- of definitietreffer draagt het begin van zijn tekst: genoeg om te kiezen en vaak om te
# citeren, en de rij zegt zelf of het de hele tekst is (`tekst_volledig`). Zo blijft een pagina van
# tien treffers binnen de begroting zonder dat één lange bepaling de rest verdringt.
_VOORPROEF = 600
_VOORPROEF_DEFINITIE = 1500


def _met_voorproef(rij: dict[str, str], maximum: int) -> dict[str, Any]:
    tekst = rij.get("tekst", "")
    if not tekst:
        return compact(rij)
    begin, heel = voorproef(tekst, maximum)
    return compact({**rij, "tekst": begin, "tekst_volledig": None if heel else False})


def _h_search(g: GraphPort, a: dict[str, Any]) -> str:
    limit, offset = _geheel(a.get("limit"), 10, 1, 50), _geheel(a.get("offset"), 0, 0, 10_000)
    rijen = parse_select(g.sparql(queries.fts(
        a["query"], limit, veld=a.get("veld") or None, bwb_id=a.get("bwb_id") or None,
        soort=a.get("soort") or None, offset=offset, meer=True)))
    for r in rijen:
        try:
            r["score"] = f"{float(r['score']):.3g}" if r.get("score") else ""
        except ValueError:
            pass  # geen getal: laat de waarde zoals de index hem gaf
    return pagina([_met_voorproef(r, _VOORPROEF) for r in rijen], tool="search_wetgeving",
                  args={**a, "limit": limit}, limit=limit, offset=offset)


# Tot zoveel bepalingen noemt een opbouwtreffer ze bij nummer; daarboven de telling en een `openen`
# naar de inhoudsopgave van dat deel – een titeldeel van 60 artikelen is een verdieping, geen rij.
_OPBOUW_NUMMERS = 30


def _h_zoek_opbouw(g: GraphPort, a: dict[str, Any]) -> str:
    limit, offset = _geheel(a.get("limit"), 25, 1, 50), _geheel(a.get("offset"), 0, 0, 10_000)
    rijen = parse_select(g.sparql(queries.zoek_opbouw(
        a["onderwerp"], a.get("bwb_id") or None, limit, offset=offset, meer=True)))
    uit = []
    for r in rijen:
        nummers = sorted({n for n in (r.pop("nummers", "") or "").split("|") if n}, key=natuurlijke_sleutel)
        rij: dict[str, Any] = dict(r)
        try:
            rij["score"] = f"{float(r['score']):.3g}" if r.get("score") else ""
        except ValueError:
            pass  # geen getal: laat de waarde zoals de index hem gaf
        if len(nummers) <= _OPBOUW_NUMMERS:
            rij["bepalingen"] = ", ".join(nummers)
        elif r.get("bwbId") and r.get("node"):
            rij["openen"] = {"tool": "inhoudsopgave", "args": {"bwb_id": r["bwbId"], "vanaf": r["node"]}}
        uit.append(rij)
    return pagina(uit, tool="zoek_opbouw", args={**a, "limit": limit}, limit=limit, offset=offset,
                  toelichting="Delen van de opbouw met het onderwerp in hun opschrift, met de bepalingen "
                              "die erin staan. Bepalingen die het woord alleen in hun tekst noemen: "
                              "search_wetgeving.")


def _h_overzicht(g: GraphPort, a: dict[str, Any]) -> str:
    bwb = a.get("bwb_id") or None
    ov = overzicht.bouw_overzicht(g, a["onderwerp"], onderwerp=a["onderwerp"], scope=[bwb] if bwb else [])
    return overzicht.voor_model(ov, offset=_geheel(a.get("offset"), 0, 0, 10_000),
                                args={k: v for k, v in a.items() if k != "offset"})


def _zonder_datum(jci: str) -> str:
    """Een jci zonder `&z=…&g=…`: die staart is per onderdeel herhaling van de toestand van het lid."""
    return jci.split("&z=", 1)[0] if jci else jci


def _onderdeelsleutel(iri: str) -> tuple:
    """Documentvolgorde van (geneste) onderdelen uit hun IRI: a … z vóór aa, 2° vóór 10°, en een
    genest onderdeel direct na zijn ouder. `ORDER BY ?o` is lexicaal (a, aa, ab, b)."""
    delen = iri.split(":")
    return tuple((len(delen[i + 1]), delen[i + 1]) for i in range(len(delen) - 1) if delen[i] == "o")


def _in_documentvolgorde(onderdelen: dict[str, Any], rijen: list[dict[str, Any]]) -> list[str]:
    """De onderdelen in de volgorde van het document. `bwb:volgnummer` (de importer) is de plek; de IRI is alleen de
    terugval voor een graaf zonder volgnummer. Op de IRI kwam een slottekst ("…, indien …", een `:id:`-IRI zonder `:o:`)
    vóór onderdeel a: de jurist las Iw 22 lid 3 met de slotzin direct na de aanhef (acceptatie 7 nov 2026)."""
    volg: dict[str, int] = {}
    for r in rijen:
        if r.get("o") and str(r.get("ovolg") or "").lstrip("-").isdigit():
            volg[r["o"]] = int(r["ovolg"])
    if len(volg) == len(onderdelen):
        return sorted(onderdelen, key=lambda iri: (volg[iri], _onderdeelsleutel(iri)))
    return sorted(onderdelen, key=_onderdeelsleutel)


def _offset(a: dict[str, Any]) -> int:
    return _geheel(a.get("offset"), 0, 0, 100_000)


def _werking(kop: dict[str, Any]) -> dict[str, bool]:
    """Staat de bepaling al in de regeling maar geldt ze nog niet? Dan hoort dat bij de tekst die het model leest."""
    return {"nog_niet_in_werking": True} if kop.get("status") == NOG_NIET else {}


def _q_regeling_bestaat(bwb_id: str) -> str:
    """Staat deze regeling in de kennisgraaf? Eén rij of geen."""
    return queries.PREFIXES + (f"SELECT ?r WHERE {{ BIND(<{queries.regeling_iri(bwb_id)}> AS ?r) "
                               "?r a bwb:Regeling . } LIMIT 1")


def _niet_in_graaf(g: GraphPort, bwb_id: str, lezen: dict[str, Any]) -> str | None:
    """Een foutresultaat als de regeling niet in de kennisgraaf staat, anders None. Alleen na een lege lezing: één lichte
    vraag. Zonder dit gaf `get_artikel` bij een onbekend BWB-id `status: ok` met een opgebouwde iri, die in de trace als
    vindplaats telde, en gooiden `get_bepaling` en `inhoudsopgave` een kale fouttekst. Het model kon dan doen alsof de
    wet niet bestaat, of de iri als bron noemen. Een storing bij deze vraag is geen bewijs: dan None."""
    try:
        ruw = g.sparql(_q_regeling_bestaat(bwb_id))
    except Exception:  # noqa: BLE001 – onbekend is geen "staat er niet in"
        return None
    # Alleen een geldig leeg antwoord (de kop `?r` zonder rij) bewijst dat de regeling er niet in staat; een antwoord
    # zonder kop is onleesbaar, en dus geen bewijs.
    if parse_select(ruw) or "?r" not in str(ruw or ""):
        return None
    return fout("niet_in_graaf", (
        f"{bwb_id} staat niet in de kennisgraaf. Staat de bron Wetgeving buiten de kennisgraaf in deze beurt aan (zie "
        "BRONNEN IN DEZE BEURT), lees de tekst dan live met get_wettekst en zeg dat hij niet uit de kennisgraaf komt; "
        "anders: zeg dat deze regeling niet in de kennisgraaf staat, en antwoord niet uit eigen kennis. Voor een werkgebied "
        "of een annotatie moet de regeling eerst in de graaf geïmporteerd worden."),
        bwb_id=bwb_id, alternatief={"tool": "get_wettekst" if lezen else "zoek_artikelen",
                                    "args": {"bwb_id": bwb_id, **lezen}})


def _bestaat_niet(rijen: list[dict[str, Any]]) -> bool:
    """Zegt de graaf dat de bepaling er niet is? Alleen een expliciete `false`: een antwoord zonder de vlag (een oudere
    vorm, een nep-graaf) is geen bewijs."""
    return bool(rijen) and all(str(r.get("bestaat", "")).lower() == "false" for r in rijen)


def _niet_gevonden(a: dict[str, Any], wat: str) -> str:
    """Een artikel of lid dat de graaf niet kent: een fout met de weg die wel kan, nooit een leeg resultaat dat lijkt
    alsof de bepaling geen tekst heeft. Een decimaal nummer kan een divisie van een beleidsregel zijn (Leidraad 25.1)."""
    return fout("niet_gevonden", (
        f"{wat} staat niet in de kennisgraaf onder {a['bwb_id']}. Is het een bepaling met een decimaal nummer van een "
        "beleidsregel, lees haar dan met get_bepaling; zoek anders het nummer met inhoudsopgave of search_wetgeving."),
        alternatief={"tool": "get_bepaling", "args": {"bwb_id": a["bwb_id"], "nummer": a["artikel"]}})


def _h_get_artikel(g: GraphPort, a: dict[str, Any]) -> str:
    rijen = parse_select(g.sparql(queries.get_artikel(a["bwb_id"], a["artikel"])))
    if not rijen and (weg := _niet_in_graaf(g, a["bwb_id"], {"artikel": a["artikel"]})):
        return weg
    if _bestaat_niet(rijen):
        return _niet_in_graaf(g, a["bwb_id"], {"artikel": a["artikel"]}) or _niet_gevonden(a, f"Artikel {a['artikel']}")
    kop = rijen[0] if rijen else {}
    artikel = {"iri": queries.artikel_iri(a["bwb_id"], a["artikel"]), "tekst": kop.get("tekst", ""), "jci": kop.get("jci", ""),
               **_werking(kop)}
    # De leden (of de onderdelen direct onder een artikel zonder leden) als hele eenheden, in de
    # volgorde van de query (numeriek op lidnummer). Een lid wordt nooit doorgeknipt.
    eenheden, gezien = [], set()
    for r in rijen:
        for iri, rij in ((r.get("lid"), {"lid": r.get("lid"), "nummer": r.get("lidnummer"), "tekst": r.get("lidtekst"),
                                         "jci": _zonder_datum(r.get("lidjci", "")),
                                         "heeft_onderdelen": True if r.get("lidonderdelen") == "true" else None}),
                         (r.get("o"), {"onderdeel": r.get("o"), "nummer": r.get("onderdeel"), "tekst": r.get("onderdeeltekst")})):
            if iri and iri not in gezien:
                gezien.add(iri)
                eenheden.append(compact(rij))
    return per_eenheid(eenheden, tool="get_artikel", args={k: v for k, v in a.items() if k != "offset"},
                       offset=_offset(a), extra={"artikel": compact({**artikel, "delen": len(eenheden)})},
                       toelichting="Een lid met heeft_onderdelen is hier niet compleet: de onderdelen haal je op met get_lid.")


def _h_get_lid(g: GraphPort, a: dict[str, Any]) -> str:
    rijen = parse_select(g.sparql(queries.get_lid(a["bwb_id"], a["artikel"], a["lid"])))
    if not rijen and (weg := _niet_in_graaf(g, a["bwb_id"], {"artikel": a["artikel"], "lid": a["lid"]})):
        return weg
    if _bestaat_niet(rijen):
        return (_niet_in_graaf(g, a["bwb_id"], {"artikel": a["artikel"], "lid": a["lid"]})
                or _niet_gevonden(a, f"Artikel {a['artikel']}, lid {a['lid']}"))
    kop = rijen[0] if rijen else {}
    lid = {"iri": queries.lid_iri(a["bwb_id"], a["artikel"], a["lid"]), "nummer": kop.get("nummer", ""),
           "tekst": kop.get("tekst", ""), "jci": kop.get("jci", ""), **_werking(kop)}
    onderdelen = {r["o"]: compact({"onderdeel": r["o"], "nummer": r.get("onummer"), "tekst": r.get("otekst"),
                                   "jci": _zonder_datum(r.get("ojci", ""))}) for r in rijen if r.get("o")}
    eenheden = [onderdelen[iri] for iri in _in_documentvolgorde(onderdelen, rijen)]
    return per_eenheid(eenheden, tool="get_lid", args={k: v for k, v in a.items() if k != "offset"},
                       offset=_offset(a), extra={"lid": compact({**lid, "onderdelen": len(eenheden)})},
                       toelichting="Citeer de jci van het ONDERDEEL, niet die van het hele lid.")


#: Tot zoveel tekens staat de tekst van een subdivisie heel in de rij; daarboven alleen het begin, met `openen`. De
#: langste divisie van de Leidraad Invordering 2008 heeft 2.847 tekens (4 dec 2026), dus daar staat alles heel; de grens
#: houdt een ondeelbare rij binnen `resultaat.BUDGET` bij een beleidsregel met langere divisies.
MAX_SUBTEKST = 3500
#: Het begin van een subdivisie die te lang is om heel te tonen.
SUBBEGIN = 200
SUBDIVISIES_TOELICHTING = (
    "Subdivisies met hun tekst (rijen met 'sub'): citeer uit een subdivisie met haar eigen iri. Een rij met 'begin' "
    "draagt alleen het begin, en een rij met 'openen' heeft nog subdivisies of onderdelen: lees die met "
    "get_bepaling(nummer=<nummer>).")


def _subdivisie(r: dict[str, str], bwb_id: str) -> dict[str, Any]:
    """Eén subdivisie van een bepaling, met haar tekst. Alleen het begin (200 tekens) liet Lex een hele divisie lezen
    zonder één citeerbare passage: in BK-05 van de eindmeting van spoor X las Lex de Leidraad 25, 25.1, 25.4, 25.5 en
    25.6 en vielen alle negen passages weg. Een tekst boven `MAX_SUBTEKST` blijft een voorproef (`resultaat.VOORPROEF`);
    een subdivisie met eigen subdivisies of onderdelen krijgt `openen`, want haar tekst hier is alleen de aanhef."""
    tekst, nummer = r.get("subtekst") or "", r.get("subnummer") or ""
    rij: dict[str, Any] = {"sub": r["sub"], "nummer": nummer, "label": r.get("sublabel")}
    if len(tekst) > MAX_SUBTEKST:
        rij["begin"] = tekst[:SUBBEGIN]
    elif tekst:
        rij["tekst"] = tekst
    if nummer and (len(tekst) > MAX_SUBTEKST or r.get("subdieper") == "true"):
        rij["openen"] = {"tool": "get_bepaling", "args": {"bwb_id": bwb_id, "nummer": nummer}}
    return compact(rij)


def _h_get_bepaling(g: GraphPort, a: dict[str, Any]) -> str:
    rijen = parse_select(g.sparql(queries.get_bepaling(a["bwb_id"], a["nummer"])))
    if not rijen and (weg := _niet_in_graaf(g, a["bwb_id"], {"artikel": a["nummer"]})):
        return weg
    if not rijen:
        return _bepaling_niet_gevonden(a["bwb_id"], str(a["nummer"]))
    kop = rijen[0]
    bepaling: dict[str, Any] = {"iri": kop.get("node", ""), **{k: kop.get(k, "") for k in ("nummer", "soort", "label", "tekst", "jci")}, **_werking(kop)}
    subs = {r["sub"]: _subdivisie(r, a["bwb_id"]) for r in rijen if r.get("sub")}
    # De onderdelen van de bepaling zelf (de opsomming na de aanhef) horen bij haar tekst: hele rijen, in documentvolgorde,
    # vóór de subdivisies. Zonder dit las Lex bij Leidraad 25.3a.1 alleen de aanhef (meting C5).
    orijen = parse_select(g.sparql(queries.bepaling_onderdelen(bepaling["iri"]))) if bepaling["iri"] else []
    onderdelen = {r["o"]: compact({"onderdeel": r["o"], "nummer": r.get("onummer"), "tekst": r.get("otekst"),
                                   "jci": _zonder_datum(r.get("ojci", ""))}) for r in orijen if r.get("o")}
    eenheden = [onderdelen[iri] for iri in _in_documentvolgorde(onderdelen, orijen)]
    eenheden += sorted(subs.values(), key=lambda r: (natuurlijke_sleutel(r.get("nummer", "")), r["sub"]))
    toelichting = (SUBDIVISIES_TOELICHTING if subs else "")
    if onderdelen:
        toelichting = ("De onderdelen (rijen met 'onderdeel') horen bij de tekst van de bepaling: lees ze mee. "
                       + toelichting).strip()
    return per_eenheid(eenheden, tool="get_bepaling", args={k: v for k, v in a.items() if k != "offset"},
                       offset=_offset(a), extra={"bepaling": compact({**bepaling, "subdivisies": len(subs),
                                                                       **({"onderdelen": len(onderdelen)} if onderdelen else {})})},
                       toelichting=toelichting or SUBDIVISIES_TOELICHTING)


def _bepaling_niet_gevonden(bwb_id: str, nummer: str) -> str:
    """Een nummer dat de regeling niet kent: een fout met de weg die wel kan (toolreview X5 V4). Een heel getal kan een
    artikel zijn dat de graaf onder `get_artikel` kent; anders wijst de inhoudsopgave de nummers aan."""
    if re.fullmatch(r"\d+[a-z]*", nummer.strip()):
        alternatief = {"tool": "get_artikel", "args": {"bwb_id": bwb_id, "artikel": nummer.strip()}}
        stap = "Probeer het als artikel met get_artikel, of zoek het nummer met inhoudsopgave of search_wetgeving."
    else:
        alternatief = {"tool": "inhoudsopgave", "args": {"bwb_id": bwb_id}}
        stap = ("Zoek het juiste nummer met inhoudsopgave (met vanaf voor één deel) of met search_wetgeving en "
                "bwb_id; raad geen nummer.")
    return fout("niet_gevonden", f"Bepaling {nummer!r} staat niet in de kennisgraaf onder {bwb_id}. {stap}",
                bwb_id=bwb_id, nummer=nummer, alternatief=alternatief)


def _lijst(g: GraphPort, a: dict[str, Any], tool: str, bouw: Callable[..., str], standaard: int, hoogste: int,
           toelichting: str = "") -> str:
    """Een gerangschikte lijst via SPARQL: limit + 1 rijen vanaf offset, en het contract erom."""
    limit = _geheel(a.get("limit"), standaard, 1, hoogste)
    offset = _offset(a)
    rijen = parse_select(g.sparql(bouw(limit=limit, offset=offset, meer=True)))
    return pagina(rijen, tool=tool, args={**a, "limit": limit}, limit=limit, offset=offset, toelichting=toelichting)


def _h_list_regelingen(g: GraphPort, a: dict[str, Any]) -> str:
    naam = str(a.get("naam") or "").strip() or None
    rijen_tekst = _lijst(g, a, "list_regelingen", lambda **p: queries.list_regelingen(naam=naam, **p), 25, 200)
    if naam and json.loads(rijen_tekst).get("aantal") == 0:
        return fout("niet_gevonden", (
            f"Geen regeling in de kennisgraaf met '{naam}' in haar naam of afkorting. Zoek met een ander woord of een "
            "deel van de naam, of zonder naam voor de hele lijst. Staat de bron Wetgeving buiten de kennisgraaf aan, "
            "zoek dan met zoek_regelingen."), naam=naam, alternatief={"tool": "list_regelingen", "args": {}})
    return rijen_tekst


def _h_regeling_info(g: GraphPort, a: dict[str, Any]) -> str:
    # Een aggregatie over één regeling: precies één rij.
    return geheel(parse_select(g.sparql(queries.get_regeling_info(a["bwb_id"])))[:1], tool="get_regeling_info",
                  extra={"regeling": queries.regeling_iri(a["bwb_id"])})


def _h_verwijzingen(g: GraphPort, a: dict[str, Any]) -> str:
    return _lijst(g, a, "follow_verwijzingen",
                  lambda **p: queries.follow_verwijzingen(a["bwb_id"], _aanduiding(a), a.get("lid"), **p), 50, 200)


def _h_verwijst_naar_deze(g: GraphPort, a: dict[str, Any]) -> str:
    limit, offset = _geheel(a.get("limit"), 50, 1, 200), _geheel(a.get("offset"), 0, 0, 100_000)
    rijen = parse_select(g.sparql(queries.verwijst_naar_deze(
        a["bwb_id"], _aanduiding(a), a.get("lid"), limit, offset=offset, meer=True)))
    return pagina(rijen, tool="verwijst_naar_deze", args={**a, "limit": limit}, limit=limit, offset=offset)


# De querydiepte van de inhoudsopgave. Hoe diep het RESULTAAT gaat, kiest `structuur` binnen de
# begroting; wat dieper ligt staat ingeklapt met een ingang (`vanaf` = de IRI van dat deel).
_INHOUD_DIEPTE = 4


# Hoe je de tekst leest van een bepaling waaronder de opbouw stopt.
_LEES_BEPALING = {"Artikel": ("get_artikel", "artikel"), "Divisie": ("get_bepaling", "nummer")}


def _deel_niet_gevonden(bwb_id: str, vanaf: str) -> str:
    return fout("deel_niet_gevonden", (
        f"{vanaf!r} is geen deel van {bwb_id}. Zoek het deel met zoek_opbouw of search_wetgeving, of begin bij de "
        "hele regeling (inhoudsopgave zonder vanaf)."), bwb_id=bwb_id, vanaf=vanaf,
        alternatief={"tool": "inhoudsopgave", "args": {"bwb_id": bwb_id}})


def _inhoud_zonder_delen(g: GraphPort, bwb_id: str, vanaf: str) -> str:
    """`inhoudsopgave(vanaf=…)` op een deel zonder onderliggende hoofdstukken, artikelen of divisies.

    De inhoudsopgave volgt alleen containerniveaus. Onder een bepaling (een artikel; een divisie als 1.1.2 van de
    Leidraad Invordering 2008, met geneste nummering Artikel 1 → 1.1 → 1.1.2) hangen alleen leden en onderdelen, en die
    horen bij de tekst. Nul rijen was daar een `ValueError` en in het denkproces "gaf een fout", terwijl de bepaling er
    gewoon stond en Lex daarna verder zocht (acceptatie 23 nov 2026). Nu: staat het deel er, dan is dit een gewoon
    resultaat met het deel, zijn ouder en de aanroep die de tekst leest; staat het er niet, een fout met een reden."""
    try:
        rij = next(iter(parse_select(g.sparql(queries.structuurdeel(bwb_id, vanaf)))), None)
    except ValueError as exc:
        # Een IRI die geen deel van deze regeling is (`queries._structuur_iri`).
        return fout("deel_niet_gevonden", str(exc), bwb_id=bwb_id, vanaf=vanaf)
    if rij is None:
        return _deel_niet_gevonden(bwb_id, vanaf)
    soort, nummer = rij.get("soort", ""), rij.get("nummer", "")
    deel = compact({"niveau": 1, "soort": soort, "nummer": nummer, "titel": rij.get("titel"), "iri": rij.get("node"),
                    "onderdelen": 0})
    lezen = _LEES_BEPALING.get(soort)
    if lezen and nummer:
        deel["lezen"] = {"tool": lezen[0], "args": {"bwb_id": bwb_id, lezen[1]: nummer}}
    ouder = compact({"soort": rij.get("oudersoort"), "nummer": rij.get("oudernummer"), "iri": rij.get("ouder")})
    if ouder.get("iri") and ouder["iri"] != queries.regeling_iri(bwb_id):
        deel["ouder"] = {**ouder, "openen": {"tool": "inhoudsopgave", "args": {"bwb_id": bwb_id, "vanaf": ouder["iri"]}}}
    naam = " ".join(x for x in (soort.lower(), nummer) if x) or "dit deel"
    return resultaat([deel], volledig=True, toelichting=(
        f"De opbouw stopt bij {naam}: daaronder hangen geen hoofdstukken, artikelen of divisies, alleen de tekst "
        "(leden, onderdelen). Dat is geen fout. Lees de tekst met 'lezen'; de omliggende delen met 'openen' bij de ouder."),
        extra={"bwb_id": bwb_id, "wortel": rij.get("node", ""), "telling": {soort or "Onbekend": 1},
               "zonder_delen": naam})


_STRUCTUURWOORD_RE = re.compile(r"^\s*(" + "|".join(map(re.escape, queries.STRUCTUURWOORDEN)) + r")\s*", re.IGNORECASE)


def _structuurdeel(g: GraphPort, bwb_id: str, vanaf: str) -> tuple[str | None, str | None]:
    """`vanaf` als structuurdeel op nummer ("VIIIA", "hoofdstuk VIIIA", "afdeling 2"): (IRI, None) bij precies één deel,
    (None, fout) als het nummer dubbelzinnig is, (None, None) als er geen deel met dat nummer is."""
    m = _STRUCTUURWOORD_RE.match(vanaf)
    soort = queries.STRUCTUURWOORDEN[m.group(1).lower()] if m else None
    nummer = vanaf[m.end():].strip() if m else vanaf.strip()
    try:
        rijen = parse_select(g.sparql(queries.structuurdelen_op_nummer(bwb_id, nummer, soort)))
    except ValueError:
        return None, None
    if len(rijen) == 1:
        return rijen[0]["node"], None
    if not rijen:
        return None, None
    kandidaten = [compact({"soort": r.get("soort"), "titel": r.get("titel"), "iri": r["node"],
                           "openen": {"tool": "inhoudsopgave", "args": {"bwb_id": bwb_id, "vanaf": r["node"]}}})
                  for r in rijen]
    return None, fout("deel_dubbelzinnig", (
        f"{vanaf!r} past op meer dan één deel van {bwb_id}. Kies er een uit 'kandidaten' en geef de IRI als vanaf, "
        "of begin bij de hele regeling (inhoudsopgave zonder vanaf)."), bwb_id=bwb_id, vanaf=vanaf,
        kandidaten=kandidaten, alternatief=kandidaten[0]["openen"])


def _h_inhoudsopgave(g: GraphPort, a: dict[str, Any]) -> str:
    bwb_id, vanaf = a["bwb_id"], a.get("vanaf") or None
    if vanaf and not vanaf.startswith(queries.NS) and _STRUCTUURWOORD_RE.match(vanaf):
        # Een deel met zijn soort ("hoofdstuk VIIIA"): alleen als structuurdeel, nooit als artikel.
        iri, dubbel = _structuurdeel(g, bwb_id, vanaf)
        if dubbel:
            return dubbel
        if iri is None:
            return _deel_niet_gevonden(bwb_id, vanaf)
        vanaf = iri
    try:
        query = queries.inhoudsopgave(bwb_id, vanaf, _INHOUD_DIEPTE)
    except ValueError as exc:
        if vanaf and not vanaf.startswith(queries.NS) and queries._BWB_RE.match(str(bwb_id).strip()):
            # Geen bepalingsnummer ("VIIIA"): misschien het nummer van een hoofdstuk of afdeling.
            iri, dubbel = _structuurdeel(g, bwb_id, vanaf)
            if dubbel:
                return dubbel
            if iri is None:
                return _deel_niet_gevonden(bwb_id, vanaf)
            return _h_inhoudsopgave(g, {**a, "vanaf": iri})
        if not (vanaf and vanaf.startswith(queries.NS) and queries._BWB_RE.match(str(bwb_id).strip())):
            raise
        # Een IRI die geen deel van deze regeling is (`queries._structuur_iri`).
        return fout("deel_niet_gevonden", str(exc), bwb_id=bwb_id, vanaf=vanaf)
    rijen = parse_select(g.sparql(query))
    if not rijen and not vanaf and (weg := _niet_in_graaf(g, bwb_id, {})):
        return weg
    if not rijen and vanaf:
        uit = _inhoud_zonder_delen(g, bwb_id, vanaf)
        if not vanaf.startswith(queries.NS) and (json.loads(uit).get("reden") == "deel_niet_gevonden"):
            # Geen bepaling met dit nummer ("4" in de Awb is hoofdstuk 4, geen artikel): dan als structuurdeel. Pas
            # nu, zodat een artikel zonder onderliggende delen ("9") niet ineens een afdeling 9 opent.
            iri, dubbel = _structuurdeel(g, bwb_id, vanaf)
            if dubbel:
                return dubbel
            if iri is not None:
                return _h_inhoudsopgave(g, {**a, "vanaf": iri})
        return uit
    if not rijen:
        return fout("geen_opbouw", f"{bwb_id} staat in de kennisgraaf, maar zonder hoofdstukken, artikelen of divisies. "
                    "Lees de regeling met get_regeling_info of zoek erin met search_wetgeving.", bwb_id=bwb_id)
    args = {k: v for k, v in a.items() if k != "offset"}
    return inhoudsopgave_resultaat(rijen, bwb_id=bwb_id, wortel=rijen[0]["ouder"], args=args,
                                   query_diepte=_INHOUD_DIEPTE, offset=_geheel(a.get("offset"), 0, 0, 100_000))


def _h_zoek_definitie(g: GraphPort, a: dict[str, Any]) -> str:
    limit, offset = _geheel(a.get("limit"), 25, 1, 100), _geheel(a.get("offset"), 0, 0, 100_000)
    rijen = parse_select(g.sparql(queries.zoek_definitie(
        a["term"], a.get("bwb_id") or None, limit, offset=offset, meer=True, binnen=a.get("binnen") or None)))
    # `term` en `bwb_id` terug in het resultaat: het sjabloon zegt alleen "geen wettelijke definitie" over wat er
    # echt is gezocht, ook als een eerdere beurt op een andere term zocht (`sjablonen/begrip.py`).
    return pagina([_met_voorproef(r, _VOORPROEF_DEFINITIE) for r in rijen], tool="zoek_definitie",
                  args={**a, "limit": limit}, limit=limit, offset=offset,
                  extra={"term": a["term"], **({"bwb_id": a["bwb_id"]} if a.get("bwb_id") else {}),
                         **({"binnen": a["binnen"]} if a.get("binnen") else {})})


def _h_grondslagen(g: GraphPort, a: dict[str, Any]) -> str:
    # `_aanduiding` niet gebruiken: die EIST een aanduiding, en hier is 'geen' een geldige vraag
    # (de grondslag van de regeling als geheel).
    aanduiding = a.get("artikel") or a.get("nummer") or None
    if aanduiding:
        return _lijst(g, a, "grondslagen", lambda **p: queries.grondslagen(a["bwb_id"], aanduiding, **p), 50, 200)
    # De regeling als geheel: ook de artikelen waar een regeling aan hangt, in één keer (`_grondslagen_regeling`).
    limit, offset = _geheel(a.get("limit"), 50, 1, 200), _offset(a)
    rijen = parse_select(g.sparql(queries.grondslagen(a["bwb_id"], None, limit=limit, offset=offset, meer=True)))
    # Hoeveel regelingen buiten de graaf aan de artikelen hangen, staat als kolom op elke rij; het wordt de toelichting.
    buiten = max((_geheel(r.pop("buitenGraaf", None), 0, 0, 10**6) for r in rijen), default=0)
    return pagina([_met_vanuit(r) for r in rijen], tool="grondslagen", args={**a, "limit": limit}, limit=limit, offset=offset,
                  toelichting=_buiten_graaf(buiten) if offset == 0 else "")


def _natuurlijk(tekst: str) -> list[Any]:
    return [int(d) if d.isdigit() else d for d in re.split(r"(\d+)", tekst)]


def _met_vanuit(rij: dict[str, Any]) -> dict[str, Any]:
    """De artikelen waar een regeling aan hangt: leesbaar en op nummer in `vanuit`, en als IRI's in `vanuit_iri`, zodat
    het sjabloon een artikel dat het antwoord noemt zelf kan ophalen (`vullen.artikel_in_trace`)."""
    iris = sorted((i for i in (rij.pop("vanuitIri", "") or "").split(" | ") if i), key=_natuurlijk)
    labels = sorted((x for x in (rij.get("vanuit", "") or "").split(" | ") if x), key=_natuurlijk)
    rij["vanuit"] = ", ".join(labels)
    if iris:
        rij["vanuit_iri"] = iris
    return rij


def _buiten_graaf(aantal: int) -> str:
    """De zin over regelingen die de graaf niet bevat."""
    if not aantal:
        return ""
    return (f"Dit zijn de regelingen in de kennisgraaf, met in 'vanuit' de artikelen waaraan ze hangen. Aan de artikelen van "
            f"deze regeling hangen daarnaast {aantal} regelingen die niet in de kennisgraaf staan; daarvan is alleen het "
            "BWB-id bekend. Vraag ze per artikel op als de vraag daarom gaat; zoek ze niet zelf met SPARQL.")


#: De velden van `geldigheid` met een publicatie in de vorm van de BWB ("Stb.2009-610").
_BWB_BRONVELDEN = ("bron", "wijzigingsbron", "inwerkingtredingsbron")


def _h_geldigheid(g: GraphPort, a: dict[str, Any]) -> str:
    aanduiding = a.get("artikel") or a.get("nummer") or None
    limit, offset = _geheel(a.get("limit"), 50, 1, 200), _offset(a)
    rijen: list[dict[str, Any]] = parse_select(g.sparql(queries.geldigheid(a["bwb_id"], aanduiding, a.get("lid") or None, limit=limit,
                                                     offset=offset, meer=True)))
    # Naast "Stb.2009-610" het id van de bekendmaking (stb-2009-610): daarmee leest Lex haar met de connector
    # Staatsblad en Staatscourant, als die aanstaat (ADR-013).
    for r in rijen:
        ids = list(dict.fromkeys(i for v in _BWB_BRONVELDEN if (i := koop_id_uit_bron(r.get(v, "")))))
        if ids:
            r["bekendmakingen"] = ids
    return pagina(rijen, tool="geldigheid", args={**a, "limit": limit}, limit=limit, offset=offset)


def _h_bijlagen(g: GraphPort, a: dict[str, Any]) -> str:
    # `nummer` blijft de naam in het schema (dat is wat een jurist zegt), maar de query accepteert
    # ook een stuk van het label — niet elke bijlage draagt een nummer.
    sleutel = a.get("nummer") or None
    if sleutel is None:
        return _lijst(g, a, "bijlagen", lambda **p: queries.bijlagen(a["bwb_id"], None, **p), 50, 200)
    limit, offset = _geheel(a.get("limit"), 50, 1, 200), _offset(a)
    rijen = parse_select(g.sparql(queries.bijlagen(a["bwb_id"], sleutel, limit=limit, offset=offset, meer=True)))
    if not rijen:
        # Toolreview X5 V4: de weg naar de bijlagen die er wel zijn, niet een kale zin.
        return fout("niet_gevonden", (
            f"Geen bijlage {sleutel!r} in {a['bwb_id']}. Vraag de lijst van bijlagen op (bijlagen zonder nummer) en "
            "kies daaruit het nummer of een stuk van de titel."), bwb_id=a["bwb_id"], nummer=sleutel,
            alternatief={"tool": "bijlagen", "args": {"bwb_id": a["bwb_id"]}})
    kop = rijen[0]
    bijlage = compact({k: kop.get(k, "") for k in ("nummer", "titel", "label", "tekst", "jci")})
    delen = [compact({"deel": r.get("deel"), "nummer": r.get("deelnummer"), "tekst": r.get("deeltekst")})
             for r in rijen]
    delen = [d for d in delen if d]
    return pagina(delen, tool="bijlagen", args={**a, "limit": limit}, limit=limit, offset=offset,
                  extra={"bijlage": bijlage})


def _h_context(g: GraphPort, a: dict[str, Any]) -> str:
    return _lijst(g, a, "get_context",
                  lambda **p: queries.context(a["bwb_id"], _aanduiding(a), a.get("lid"), **p), 100, 200)


def _h_referenced_by(g: GraphPort, a: dict[str, Any]) -> str:
    return _lijst(g, a, "referenced_by", lambda **p: queries.referenced_by(a["bwb_id"], _aanduiding(a), **p), 50, 200)


def _h_resolve_begrip(g: GraphPort, a: dict[str, Any]) -> str:
    return _lijst(g, a, "resolve_begrip", lambda **p: queries.resolve_begrip(a["term"], **p), 25, 100)


def _h_schema(g: GraphPort, a: dict[str, Any]) -> str:
    deel = schema.graph_schema(g)
    # Omvang en vocabulaire als één reeks rijen, gepagineerd; de regelingen zelf staan in
    # list_regelingen (hier alleen hun aantal), zodat dit resultaat niet meegroeit met de graaf.
    rijen = ([compact({"deel": "aantal", **r}) for r in deel["aantallen"]]
             + [compact({"deel": "vocabulaire", **r}) for r in deel["vocabulaire"]])
    return per_eenheid(rijen, tool="graph_schema", args={}, offset=_offset(a),
                       extra={"iri_patronen": deel["iri_patronen"], "regelingen": len(deel["regelingen"])},
                       toelichting=deel["toelichting"] + " De regelingen zelf: list_regelingen.")


# raw_sparql is de afgeschermde ontsnapping. Het contract geldt ook hier, maar vrije SPARQL
# herschrijven is foutgevoelig (subqueries met hun eigen LIMIT, modifiers na een geneste groep). Dus
# streng: alleen SELECT, met een eigen LIMIT op het hoogste niveau, en het hele antwoord binnen de
# begroting – of een foutresultaat dat zegt hoe de query aan te passen. Nooit een half antwoord.
_RAW_MAX = 200
_STAART_RE = re.compile(r"\}\s*+((?:GROUP\s++BY|HAVING|ORDER\s++BY)[^{}]*?)?\s*+LIMIT\s++(\d++)(\s++OFFSET\s++\d++)?\s*+$",
                        re.IGNORECASE)


# Een rij van raw_sparql telt als bron bij de citaatcontrole, dus hij moet uit de graaf komen: de query mag geen eigen
# waarden bedenken. Daarom geen `AS` (BIND, een expressie in SELECT of GROUP BY), behalve een aggregaat over een
# variabele, en geen tekst in VALUES. Zo blijft een citaat uit een terechte query gewoon gegrond.
_AGGREGAAT_RE = re.compile(r"\(\s*(?:count|sum|min|max|avg|sample)\s*\(\s*(?:distinct\s+)?(?:[?$]\w+|\*)\s*\)\s*as\s+[?$]\w+\s*\)",
                           re.IGNORECASE)
_EIGEN_WAARDE_RE = re.compile(r"\bas\s+[?$]\w+", re.IGNORECASE)
_VALUES_TEKST_RE = re.compile(r"\bvalues\b[^{]*\{[^}]*\"", re.IGNORECASE)


def _bedenkt_waarden(query: str) -> bool:
    kern = _AGGREGAAT_RE.sub(" ", sparql_kern(query))
    return bool(_EIGEN_WAARDE_RE.search(kern) or _VALUES_TEKST_RE.search(kern))


def _h_raw_sparql(g: GraphPort, a: dict[str, Any]) -> str:
    query = str(a["query"]).strip()
    zonder_prefix = re.sub(r"^\s*(PREFIX\s+\S*\s*<[^>]*>\s*)*", "", query, flags=re.IGNORECASE)
    if not re.match(r"SELECT\b", zonder_prefix, re.IGNORECASE):
        return fout("alleen_select", "raw_sparql neemt alleen SELECT-queries aan; het resultaat moet uit rijen bestaan.")
    staart = _STAART_RE.search(query)
    if staart is None:
        return fout("limit_ontbreekt",
                    f"Zet een LIMIT (≤ {_RAW_MAX}) aan het eind van de query, na de laatste }} – en voor "
                    "meer rijen ORDER BY + OFFSET, zodat elke pagina een vaste volgorde heeft.")
    if int(staart.group(2)) > _RAW_MAX:
        return fout("limit_te_hoog", f"LIMIT is hoogstens {_RAW_MAX}; pagineer met ORDER BY + OFFSET.")
    if _bedenkt_waarden(query):
        return fout("eigen_waarden", "raw_sparql leest rijen uit de graaf en bedenkt geen waarden: geen BIND, geen expressie "
                    "in de kolommen of in GROUP BY (tellen mag wel, met COUNT over een variabele) en geen tekst in VALUES.")
    rijen = [compact(r) for r in parse_select(g.sparql(query))]
    try:
        return geheel(rijen, tool="raw_sparql",
                      toelichting="Het resultaat van de query zoals geschreven; meer rijen via ORDER BY + OFFSET.")
    except TeGroot as exc:
        return fout("resultaat_te_groot", f"{len(rijen)} rijen passen niet binnen de begroting; verklein de LIMIT "
                    "of selecteer minder kolommen.", omvang=exc.omvang, budget=BUDGET)


# Twee verschillende oorzaken, voor het model dezelfde uitweg. Het onderscheid is er voor de mens
# die de logs leest: niets ingesteld is een configuratiekwestie, een ontbrekende index is de normale
# toestand na een herstart van de niet-persistente graaf.
_NIET_GECONFIGUREERD = (
    "Semantisch zoeken is nog niet geconfigureerd (geen similarity-index). "
    "Gebruik search_wetgeving voor tekstueel zoeken."
)
_INDEX_ONBRUIKBAAR = (
    "Semantisch zoeken is nu niet beschikbaar (de similarity-index bestaat niet). "
    "Gebruik search_wetgeving voor tekstueel zoeken."
)


# De similarity-index levert Turtle (via de MCP als JSON-string): per treffer een blok met het subject
# op een eigen regel, zijn typen (soms over meerdere regels), en label, tekst en jci; daartussen
# blokken zonder type met alleen structuurrelaties. `limit` telt TRIPLES, niet treffers. Een
# RDF-parser zou de rangorde van de index verliezen (een graaf is ongeordend), dus lezen we de blokken
# in volgorde, met de literals volgens de Turtle-escapes.
_BLOK_RE = re.compile(r"^<(urn:bwb:[^>\s]+)>", re.MULTILINE)
_TYPEN_RE = re.compile(r"\A\s*+a\s++([^;\"]+?)\s*+[;.][^\S\n]*+(?:\n|\Z)")
_LITERAL = r'("""[\s\S]*?"""|"(?:[^"\\]|\\.)*")'
_VELD_RE = {veld: re.compile(rf"{pred}\s+{_LITERAL}") for veld, pred in
            (("label", "rdfs:label"), ("tekst", "bwb:tekst"), ("jci", "bwb:jci"))}
_TRIPLES_PER_TREFFER = 12


def _literal(ruw: str) -> str:
    if ruw.startswith('"""'):
        return ruw[3:-3]
    # Turtle-escapes zijn die van JSON, plus \UXXXXXXXX.
    tekst = re.sub(r"\\U([0-9A-Fa-f]{8})", lambda m: chr(int(m.group(1), 16)), ruw)
    try:
        return json.loads(tekst)
    except ValueError:
        return ruw[1:-1]


def _semantische_treffers(turtle: str) -> list[dict[str, str]]:
    tekst = turtle or ""
    if tekst.startswith('"'):
        try:
            tekst = json.loads(tekst)
        except ValueError:
            pass
    starts = list(_BLOK_RE.finditer(tekst))
    uit, gezien = [], set()
    for n, m in enumerate(starts):
        iri = m.group(1)
        blok = tekst[m.end():starts[n + 1].start() if n + 1 < len(starts) else len(tekst)]
        typen = _TYPEN_RE.search(blok)
        soorten = [t.strip().removeprefix("bwb:") for t in typen.group(1).split(",")] if typen else []
        velden = {veld: _literal(v.group(1)) for veld, r in _VELD_RE.items() if (v := r.search(blok))}
        if iri in gezien or not (soorten or velden.get("tekst")):
            continue  # een blok met alleen structuurrelaties is context, geen treffer
        gezien.add(iri)
        rij = {"node": iri, "soort": next((t for t in soorten if t in queries.FTS_TYPES), ""), **velden}
        # Het label uit de index is de staart van het pad ("Lid 1", "Onderdeel a."): zonder artikel zegt het niet waar
        # de treffer staat (toolreview X5 V7). De plek komt uit de IRI, zoals overal in Lex.
        if label := bepaling_label(iri, rij.get("label", "")):
            rij["label"] = label
        if (vp := vindplaats(iri)) is not None:
            rij["bwb_id"] = vp.bwb_id
        uit.append(_met_voorproef(rij, _VOORPROEF))
    return uit


def _met_citeertitels(g: GraphPort, treffers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """De citeertitel bij elke treffer (één query per pagina, gecachet); mislukt dat, dan alleen het BWB-id."""
    namen = regelingnamen(g, (t.get("bwb_id", "") for t in treffers))
    return [{**t, "citeertitel": namen[t["bwb_id"]]} if t.get("bwb_id") in namen else t for t in treffers]


def _h_semantic_search(g: GraphPort, a: dict[str, Any], settings: Any) -> str:
    if settings is None or not getattr(settings, "similarity_index", ""):
        return _NIET_GECONFIGUREERD
    limit, offset = _geheel(a.get("limit"), 10, 1, 50), _geheel(a.get("offset"), 0, 0, 450)
    try:
        treffers = _semantische_treffers(
            g.semantic_search(a["query"], (offset + limit + 1) * _TRIPLES_PER_TREFFER))
        return pagina(_met_citeertitels(g, treffers[offset:offset + limit + 1]), tool="semantic_search",
                      args={**a, "limit": limit}, limit=limit, offset=offset,
                      toelichting="Gerangschikt op betekenis, met het begin van de tekst om te kiezen. Citeer pas als "
                                  "je de bepaling met get_artikel/get_lid/get_bepaling hebt gelezen.")
    except MCPError as exc:
        # De index staat geconfigureerd maar bestaat niet in de graaf. Dat is de toestand vlak ná
        # een herstart: de GraphDB-opslag is niet-persistent. De importer bouwt hem zelf opnieuw
        # (`ensure_similarity_index`), dus dit hoort tijdelijk te zijn — blijft het staan, dan is
        # die herbouw stukgelopen en zegt de importlog waarom.
        # Het model kan hier prima omheen (tekstueel zoeken werkt),
        # maar een beheerder moet het wél weten — vandaar de waarschuwing in de log naast de
        # terugvalmelding. Zonder dit zie je alleen een cryptische toolfout in de trace.
        logger.warning(
            "similarity-index niet bruikbaar; semantic_search valt terug op tekstueel zoeken",
            extra={"index": getattr(settings, "similarity_index", ""), "fout": str(exc)[:200]},
        )
        return _INDEX_ONBRUIKBAAR


# ------------------------------------------------------------------
# Tool-definities
# ------------------------------------------------------------------

_BWB = {"type": "string", "description": "BWB-id van de regeling, bijv. 'BWBR0004770'."}
# De uitleg van `artikel` en `nummer` (de dubbele punt van de Awb, een punt = `nummer`) staat één keer in het voorvoegsel
# (`prompts.ARGUMENTEN`, toolreview X5 V2); hier alleen een voorbeeld van elke vorm, zodat het schema op zichzelf leesbaar blijft.
_ART = {"type": "string", "description": "Artikelnummer, bijv. '9', '22a' of '3:40'."}
# Beleidsregels en circulaires hebben divisies met decimale nummers ('25.1.1') in plaats van
# artikelen met leden. De verwijzings- en contexttools accepteren daarom beide vormen; wie alleen
# `artikel` aanbood liet de ~800 bepalingen van de Leidraad Invordering buiten bereik.
_NUM = {"type": "string", "description": "Nummer met een punt (beleidsregel, circulaire), bijv. '25.1.1'."}
_LID = {"type": "string", "description": "Optioneel lidnummer, bijv. '1'."}
_OFFSET = {"type": "integer", "description": "Sla de eerste N over: neem dit over uit 'vervolg'."}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_wetgeving",
        "description": (
            "Full-text zoeken in alle wetteksten (Lucene, Nederlandse analyzer). Gebruik dit om "
            "bepalingen te vinden als je de vindplaats nog niet kent.\n"
            "GEEFT TERUG per treffer: score, knooptype, label, tekst, jci-vindplaats, BWB-id en "
            "citeertitel – genoeg om direct te kunnen citeren, dus een tweede call is niet nodig.\n"
            "Lucene-syntax: AND/OR/NOT, \"exacte frase\", wildcard*.\n"
            "AFBAKENEN loont: met 'veld' zoek je in één geïndexeerd veld (" + ", ".join(queries.FTS_VELDEN) + "), "
            "met 'bwb_id' binnen één regeling, met 'soort' op één knooptype. "
            "veld='definieertBegrip' vindt wáár de wet een begrip definieert i.p.v. elke bepaling "
            "die het woord gebruikt; veld='citeertitel' vindt een regeling op naam.\n"
            "Een lange tekst komt als begin mee met tekst_volledig=false: haal de bepaling dan op."
        ),
        "input_schema": _obj(
            {
                "query": {"type": "string", "description": "Zoekterm(en) in Lucene-syntax."},
                "veld": {
                    "type": "string",
                    "enum": list(queries.FTS_VELDEN),
                    "description": "Beperk tot één geïndexeerd veld. Weglaten = alle velden.",
                },
                "bwb_id": {"type": "string", "description": "Beperk tot één regeling, bijv. 'BWBR0004770'."},
                "soort": {
                    "type": "string",
                    "enum": list(queries.FTS_TYPES),
                    "description": "Beperk tot één knooptype, bijv. 'Artikel' of 'Onderdeel'.",
                },
                "limit": {"type": "integer", "description": "Max. aantal treffers (1-50, default 10)."},
                "offset": _OFFSET,
            },
            ["query"],
        ),
        "handler": _h_search,
    },
    {
        "name": "overzicht_onderwerp",
        "description": (
            "HET OVERZICHT van een onderwerp: welke bepalingen gaan erover, in één aanroep en altijd "
            "hetzelfde. Bouwt het uit de graaf: de delen (hoofdstuk, afdeling, paragraaf, divisie) met het "
            "onderwerp in hun opschrift, de bepalingen die het onderwerp verder noemen met hun plek in de "
            "opbouw (een bepaling binnen een gevonden deel staat er niet nog eens los), waar de wet het "
            "begrip definieert en welke regelingen het als trefwoord dragen.\n"
            "GEEFT TERUG per regeling: de delen met het aantal bepalingen, het aantal 'ook genoemd' en de "
            "delen waarin die staan; plus definities en trefwoorden. De nummers van een deel: inhoudsopgave."
        ),
        "input_schema": _obj(
            {
                "onderwerp": {"type": "string", "description": "Het onderwerp in één of enkele woorden, "
                              "bijv. 'invordering' of 'uitstel van betaling'."},
                "bwb_id": {"type": "string", "description": "Optioneel: beperk tot één regeling."},
                "offset": _OFFSET,
            },
            ["onderwerp"],
        ),
        "handler": _h_overzicht,
    },
    {
        "name": "zoek_opbouw",
        "description": (
            "OVERZICHTSVRAGEN: welke delen van de wetgeving gaan over een onderwerp ('welke artikelen "
            "gaan over invordering', 'waar staat de aansprakelijkstelling geregeld')? Zoekt het onderwerp "
            "in de OPSCHRIFTEN van hoofdstukken, titeldelen, afdelingen, paragrafen en divisies – daar "
            "heeft de wetgever het onderwerp zelf gegroepeerd. Gebruik dit vóór search_wetgeving bij elke "
            "vraag naar een overzicht; geef de onderwerpwoorden, zonder Lucene-syntax (de stam en "
            "samenstellingen als 'dwanginvordering' regelt de tool zelf).\n"
            "GEEFT TERUG per deel: soort, label met titel, BWB-id, citeertitel, jci, score en de "
            "'bepalingen' die erin staan (artikel- of divisienummers); bij een groot deel in plaats "
            "daarvan 'openen' naar de inhoudsopgave van dat deel."
        ),
        "input_schema": _obj(
            {
                "onderwerp": {"type": "string", "description": "Het onderwerp in één of enkele woorden, "
                              "bijv. 'invordering' of 'uitstel van betaling'."},
                "bwb_id": {"type": "string", "description": "Optioneel: beperk tot één regeling."},
                "limit": {"type": "integer", "description": "Max. aantal delen (1-50, default 25)."},
                "offset": _OFFSET,
            },
            ["onderwerp"],
        ),
        "handler": _h_zoek_opbouw,
    },
    {
        "name": "semantic_search",
        "description": (
            "Semantisch (op betekenis) zoeken met vector-embeddings. Gebruik dit als de gebruiker "
            "een situatie omschrijft of andere woorden gebruikt dan de wettekst; search_wetgeving "
            "is voor exacte termen. Combineer beide bij twijfel (hybride).\n"
            "GEEFT TERUG per treffer, gerangschikt op betekenis: de vindplaats (graaf-IRI, jci), het knooptype, het "
            "label met de plek ('Artikel 9, lid 1'), BWB-id, citeertitel en het begin van de tekst. Lees de bepaling "
            "met get_artikel/get_lid/get_bepaling voor je citeert."
        ),
        "input_schema": _obj(
            {
                "query": {"type": "string", "description": "Natuurlijke omschrijving van wat je zoekt."},
                "limit": {"type": "integer", "description": "Max. aantal treffers (1-50, default 10)."},
                "offset": _OFFSET,
            },
            ["query"],
        ),
        "handler": _h_semantic_search,
        "needs_settings": True,
    },
    {
        "name": "get_artikel",
        "description": (
            "De tekst van één ARTIKEL met al zijn leden.\n"
            "GEEFT TERUG: artikeltekst, jci-vindplaats, en per lid het nummer en de tekst; "
            "plus de onderdelen die rechtstreeks onder het artikel hangen (een opsomming bij "
            "een artikel zónder leden).\n"
            "LET OP: onderdelen die onder een LID hangen komen hier niet mee – bij een "
            "definitieartikel zijn dat er tientallen. Gebruik daarvoor get_lid, die ze wél levert."
        ),
        "input_schema": _obj({"bwb_id": _BWB, "artikel": _ART, "offset": _OFFSET}, ["bwb_id", "artikel"]),
        "handler": _h_get_artikel,
    },
    {
        "name": "get_lid",
        "description": (
            "De tekst van één LID, mét zijn onderdelen (ook geneste).\n"
            "GEEFT TERUG: lidnummer, lidtekst, jci-vindplaats en de onderdelen in volgorde, "
            "elk mét zijn eigen jci.\n"
            "Dit is de juiste tool voor een definitielid: de eigen tekst is dan vaak alleen de "
            "aanhef ('Deze wet verstaat onder:') en de definities zitten in de onderdelen. "
            "Citeer de vindplaats van het ONDERDEEL, niet die van het hele lid."
        ),
        "input_schema": _obj(
            {"bwb_id": _BWB, "artikel": _ART, "lid": {"type": "string", "description": "Lidnummer, bijv. '1'."},
             "offset": _OFFSET},
            ["bwb_id", "artikel", "lid"],
        ),
        "handler": _h_get_lid,
    },
    {
        "name": "get_bepaling",
        "description": (
            "Haal een bepaling op via haar NUMMER binnen een regeling – werkt voor artikelen ('9', "
            "'25', '22a') én voor beleidsregels/circulaires met decimale nummers zoals '9.1' (bv. de "
            "Leidraad Invordering 2008), waar get_artikel/get_lid niet passen.\n"
            "GEEFT TERUG: de bepaling (nummer, soort, label, tekst, jci) en, bij een container, haar "
            "subdivisies met hun tekst (een te lange alleen met het begin)."
        ),
        "input_schema": _obj(
            {"bwb_id": _BWB, "nummer": {"type": "string", "description": "Bepaling-nummer, bijv. '9.1' of '22a'."},
             "offset": _OFFSET},
            ["bwb_id", "nummer"],
        ),
        "handler": _h_get_bepaling,
    },
    {
        "name": "list_regelingen",
        "description": (
            "De regelingen die in de kennisgraaf zitten, op citeertitel; met 'naam' alleen die met dat woord in hun "
            "naam of afkorting.\n"
            "GEEFT TERUG: IRI, citeertitel, soort (wet/beleidsregel/ministeriele-regeling/…) en de "
            "officiële afkortingen per regeling.\n"
            "Gebruik dit om te zien wat er beschikbaar is voordat je zoekt, of om een BWB-id bij een "
            "naam of afkorting te vinden ('Awb', 'Leidr. Inv.') — raad een BWB-id nooit."
        ),
        "input_schema": _obj({"naam": {"type": "string", "description": "Woord uit de citeertitel of afkorting, bijv. "
                                                                         "'Awb' of 'Invorderingswet'."},
                              "limit": {"type": "integer", "description": "Max. aantal (1-200, default 25)."},
                              "offset": _OFFSET}, []),
        "handler": _h_list_regelingen,
    },
    {
        "name": "get_regeling_info",
        "description": (
            "Metadata van één regeling: citeertitel, opschrift, soort (wet/regeling/"
            "beleidsregel), geldigheid, uitgevende organisatie en ondertekenaar."
        ),
        "input_schema": _obj({"bwb_id": _BWB}, ["bwb_id"]),
        "handler": _h_regeling_info,
    },
    {
        "name": "follow_verwijzingen",
        "description": (
            "UITGAANDE verwijzingen vanuit een bepaling: waar verwijst dit artikel/lid naar?\n"
            "GEEFT TERUG per verwijzing: ankertekst (de woorden waarmee ze in de bron staat), "
            "soort (intref/extref/tekstueel) en het doel mét label, jci, BWB-id en citeertitel – "
            "je hoeft het doel dus niet apart op te zoeken.\n"
            "Werkt op artikelen ('artikel') én op divisies van beleidsregels ('nummer', bijv. '25.1')."
        ),
        "input_schema": _obj(
            {"bwb_id": _BWB, "artikel": _ART, "nummer": _NUM, "lid": _LID, "limit": {"type": "integer", "description": "Max. aantal (1-200, default 50)."}, "offset": _OFFSET},
            ["bwb_id"],
        ),
        "handler": _h_verwijzingen,
    },
    {
        "name": "verwijst_naar_deze",
        "description": (
            "INKOMENDE verwijzingen op BEPALINGniveau: welke artikelen/leden citeren deze bepaling?\n"
            "GEEFT TERUG per citerende bepaling: haar IRI, label, jci en de ankertekst waarmee ze "
            "verwijst.\n"
            "VERSCHIL met referenced_by: die noemt alleen de REGELINGEN die ergens hierheen "
            "verwijzen (grofmazig, uit de WTI); deze noemt de bepaling zelf. Wil je weten wie een "
            "artikel toepast of eraan refereert, gebruik dan deze."
        ),
        "input_schema": _obj(
            {"bwb_id": _BWB, "artikel": _ART, "nummer": _NUM, "lid": _LID,
             "limit": {"type": "integer", "description": "Max. aantal (1-200, default 50)."},
             "offset": _OFFSET},
            ["bwb_id"],
        ),
        "handler": _h_verwijst_naar_deze,
    },
    {
        "name": "referenced_by",
        "description": (
            "Welke REGELINGEN naar dit artikel verwijzen (WTI-relatie verwijzingDoor). Grofmazig "
            "overzicht; voor de citerende bepaling zelf is verwijst_naar_deze de juiste tool.\n"
            "GEEFT TERUG: regeling-IRI en citeertitel."
        ),
        "input_schema": _obj({"bwb_id": _BWB, "artikel": _ART, "nummer": _NUM, "limit": {"type": "integer", "description": "Max. aantal (1-200, default 50)."},
                              "offset": _OFFSET}, ["bwb_id"]),
        "handler": _h_referenced_by,
    },
    {
        "name": "inhoudsopgave",
        "description": (
            "De STRUCTUUR van een regeling: welke hoofdstukken, afdelingen, paragrafen, artikelen "
            "of divisies zitten erin (en waarin zitten ze)? Gebruik dit om een regeling te "
            "verkennen of een werkgebied af te bakenen, vóór je gaat zoeken.\n"
            "GEEFT TERUG de boom in DOCUMENTVOLGORDE: per deel niveau, soort, nummer en titel; "
            "opeenvolgende artikelen zonder titel als 'nummers' (bijv. '32–48a') met 'bepalingen' "
            "(bijv. 32). Zo diep als past; een deel dat ingeklapt is draagt tellingen en 'openen': "
            "de aanroep die dat deel levert. Ook de totale 'telling' per soort."
        ),
        "input_schema": _obj(
            {
                "bwb_id": _BWB,
                "vanaf": {"type": "string", "description": "Begin bij dit deel: de waarde uit 'openen' van een "
                          "ingeklapt deel, of een nummer ('6', '25.1', 'hoofdstuk VIIIA'). Leeg = hele regeling."},
                "offset": _OFFSET,
            },
            ["bwb_id"],
        ),
        "handler": _h_inhoudsopgave,
    },
    {
        "name": "zoek_definitie",
        "description": (
            "Waar DEFINIEERT de wet dit begrip? Zoekt op de begrippen die de wettekst zelf "
            "definieert (bwb:definieertBegrip), meestal in de onderdelen van een definitielid.\n"
            "GEEFT TERUG: het definiërende tekstdeel met zijn tekst, nummer, jci-vindplaats, BWB-id "
            "en citeertitel – dus een citeerbare wettelijke definitie.\n"
            "VERSCHIL met resolve_begrip: die zoekt in de SKOS-thesaurus (redactionele trefwoorden "
            "bij een regeling) en levert geen wettelijke definitie. Begin bij deze tool."
        ),
        "input_schema": _obj(
            {
                "term": {"type": "string", "description": "Het begrip, bijv. 'bestuurder'."},
                "bwb_id": {"type": "string", "description": "Optioneel: beperk tot één regeling."},
                "binnen": {"type": "string", "description": "Optioneel: alleen de definities in deze bepaling (de "
                           "node-IRI van een definitielid uit een eerdere rij), met een lege term alle begrippen ervan."},
                "limit": {"type": "integer", "description": "Max. aantal treffers (1-100, default 25)."},
                "offset": _OFFSET,
            },
            ["term"],
        ),
        "handler": _h_zoek_definitie,
    },
    {
        "name": "grondslagen",
        "description": (
            "De delegatieketen: waarop berust deze regeling/bepaling, en wat berust erop?\n"
            "GEEFT TERUG per relatie: 'berust-op' (grondslag van deze regeling), 'grondslag-voor' "
            "en 'bevoegdheid-voor' (regelingen die op DIT tekstdeel berusten), 'in-familie' "
            "(verwante regelingen) en 'berust-op-mij'.\n"
            "Gebruik dit bij vragen over delegatie, uitvoeringsregelingen en bevoegdheid. Laat "
            "'artikel' weg voor de regeling als geheel: dat geeft in één aanroep ook de regelingen in de "
            "kennisgraaf die op haar artikelen berusten, met die artikelen in 'vanuit'. Vraag het dan niet "
            "nog eens per artikel."
        ),
        "input_schema": _obj({"bwb_id": _BWB, "artikel": _ART, "nummer": _NUM, "limit": {"type": "integer", "description": "Max. aantal (1-200, default 50)."},
                              "offset": _OFFSET}, ["bwb_id"]),
        "handler": _h_grondslagen,
    },
    {
        "name": "geldigheid",
        "description": (
            "Welke TOESTAND is dit, en sinds wanneer geldt deze tekst?\n"
            "GEEFT TERUG voor de bepaling: inwerkingtredingsdatum, terugwerkende kracht, "
            "wijzigingsbron(nen), effect en status, en uit de brondata van het artikel het "
            "Kamerdossier van de wet die de tekst zijn huidige inhoud gaf (dossiersBepaling), de "
            "Stb van het inwerkingtredingsbesluit en een redactionele opmerking (vaak over "
            "overgangsrecht); voor de regeling: geldig vanaf/tot, toestand-URL, ondertekenings- en "
            "uitgiftedatum en het dossier van de oorspronkelijke wet.\n"
            "Zoek je de toelichting van de wetgever bij déze bepaling, gebruik dan dossiersBepaling "
            "met de Kamerstukken-connector als die aanstaat; 'bekendmakingen' noemt de ids van die publicaties "
            "(stb-…, stcrt-…), te lezen met de connector Staatsblad en Staatscourant als die aanstaat.\n"
            "Gebruik dit bij vragen over peildatum, versies of terugwerkende kracht, en om te "
            "melden op welke toestand een analyse berust."
        ),
        "input_schema": _obj({"bwb_id": _BWB, "artikel": _ART, "nummer": _NUM, "lid": _LID,
                              "limit": {"type": "integer", "description": "Max. aantal (1-200, default 50)."},
                              "offset": _OFFSET}, ["bwb_id"]),
        "handler": _h_geldigheid,
    },
    {
        "name": "bijlagen",
        "description": (
            "De bijlagen van een regeling, of de inhoud van één bijlage (tarieftabellen, modellen, "
            "lijsten). Zonder 'nummer' krijg je de lijst; mét 'nummer' de tekst en de onderdelen.\n"
            "GEEFT TERUG: nummer, titel, jci en – bij één bijlage – haar artikelen/onderdelen."
        ),
        "input_schema": _obj(
            {"bwb_id": _BWB, "nummer": {
                "type": "string",
                "description": "Bijlagenummer ('1') of een stuk van de titel ('artikel 1cb') – niet "
                               "elke bijlage heeft een nummer. Leeg = de lijst.",
            }, "limit": {"type": "integer", "description": "Max. aantal (1-200, default 50)."}, "offset": _OFFSET},
            ["bwb_id"],
        ),
        "handler": _h_bijlagen,
    },
    {
        "name": "get_context",
        "description": (
            "GraphRAG: een bepaling mét haar hele structurele buurt in ÉÉN call – label, tekst en "
            "jci; het hoofdstuk/de afdeling waar ze in zit (twee niveaus omhoog); haar leden; de "
            "uitgaande verwijzingen; wie ernaar verwijst (regeling én bepaling); en de vorige/"
            "volgende bepaling in het document.\n"
            "GEEFT TERUG: rijen met ?relatie als sleutel (1-zelf-label … 9-gevolgd-door).\n"
            "Gebruik dit voor context- en samenhangvragen i.p.v. losse tools te combineren. Werkt "
            "op artikelen ('artikel') én divisies ('nummer')."
        ),
        "input_schema": _obj(
            {"bwb_id": _BWB, "artikel": _ART, "nummer": _NUM, "lid": _LID, "limit": {"type": "integer", "description": "Max. aantal (1-200, default 100)."}, "offset": _OFFSET},
            ["bwb_id"],
        ),
        "handler": _h_context,
    },
    {
        # Plan kennis-retrieval X2b: wat er aan een bepaling hangt, per soort verbinding, in één aanroep. De uitvoering
        # staat in `omgeving.uitvoeren` en draait langs `_voer_uit`, want ze roept de tools van de connectors en de
        # documenten aan met de stand van de beurt.
        "name": omgeving.NAAM,
        "description": omgeving.BESCHRIJVING,
        "input_schema": omgeving.schema(_BWB, _ART, _NUM, _LID, _OFFSET),
        "handler": None,
    },
    {
        "name": "resolve_begrip",
        "description": (
            "Zoek een juridisch begrip in de SKOS-thesaurus op label en geef het "
            "concept-IRI plus gerelateerde begrippen.\n"
            "GEEFT TERUG per concept: IRI, label en gerelateerde begrippen."
        ),
        "input_schema": _obj({"term": {"type": "string", "description": "Begrip of deel ervan."},
                              "limit": {"type": "integer", "description": "Max. aantal (1-100, default 25)."}, "offset": _OFFSET}, ["term"]),
        "handler": _h_resolve_begrip,
    },
    {
        "name": "graph_schema",
        "description": (
            "Geef de live omvang van de graaf (aantallen per type) en de lijst regelingen. "
            "Gebruik dit bij twijfel over wat er in de graaf zit.\n"
            "GEEFT TERUG: aantallen per type, IRI-patronen en de regelingen, met de vocabulaire "
            "(klassen, relaties, eigenschappen) als resultaten – de namen voor raw_sparql."
        ),
        "input_schema": _obj({"offset": _OFFSET}, []),
        "handler": _h_schema,
    },
    {
        "name": "raw_sparql",
        "description": (
            "LAATSTE REDMIDDEL: voer een eigen read-only SPARQL SELECT-query uit als geen enkele andere "
            "tool volstaat. Eisen: alleen SELECT, met LIMIT (≤ 200) aan het eind na de laatste }; voor "
            "meer rijen ORDER BY + OFFSET. Het hele resultaat moet binnen de begroting passen, anders "
            "volgt een fout met de reden. Updates worden geweigerd, en de query bedenkt geen waarden: geen BIND, "
            "geen expressies behalve COUNT/SUM/MIN/MAX/AVG/SAMPLE over een variabele, geen tekst in VALUES.\n"
            "GEEFT TERUG: de rijen van de query."
        ),
        "input_schema": _obj({"query": {"type": "string", "description": "SPARQL SELECT met LIMIT."}}, ["query"]),
        "handler": _h_raw_sparql,
    },
]

TOOLS += ANNOTATIE_TOOLS
TOOLS += BEGRIP_TOOLS
TOOLS += REGEL_TOOLS
TOOLS += SCENARIO_TOOLS
TOOLS += DOCUMENT_TOOLS
for _module in CONNECTORMODULES.values():  # de tools van elke connector, uit het register
    TOOLS += _module.tools
_BY_NAME: dict[str, dict[str, Any]] = {t["name"]: t for t in TOOLS + JAS_TOOLS}

#: De bronconnectors (ADR-013): per connector zijn tools, uit de gedeelde beschrijving (`bronmodel.connectors`).
#: Wetgeving (de graaf) is geen connector en staat altijd aan.
CONNECTORS: dict[str, frozenset[str]] = {n: c.tools for n, c in _BESCHRIJVINGEN.items()}
CONNECTOR_TOOLS: frozenset[str] = frozenset().union(*CONNECTORS.values())


def connectors_aan(settings: Any) -> frozenset[str]:
    """De connectors die deze straat aanbiedt (`CONNECTOR_<NAAM>`); zonder settings geen."""
    return frozenset(c for c in CONNECTORS if getattr(settings, f"connector_{c}", False))


def actieve_connectors(settings: Any, bronnen: Any = None) -> frozenset[str]:
    """De connectors die in deze beurt aanstaan: wat de straat aanbiedt, beperkt tot `bronnen` als de beurt die
    meegeeft (`ChatRequest.bronnen`; None = alles wat de straat aanbiedt, een lege lijst = alleen wetgeving)."""
    aan = connectors_aan(settings)
    return aan if bronnen is None else aan & frozenset(bronnen)


def toegestane_tools(tools: frozenset[str] | set[str] | None, settings: Any,
                     bronnen: Any = None) -> frozenset[str]:
    """De tools van een specialist zonder die van een connector die uit staat. Eén filter: de schema's voor het
    model, de MCP-server en `dispatch` gebruiken dezelfde regel."""
    uit = CONNECTOR_TOOLS - frozenset().union(*(CONNECTORS[c] for c in actieve_connectors(settings, bronnen)))
    if not getattr(settings, "documenten", False):
        # Eigen documenten (ADR-019 D10): zonder de proefvlag biedt de toollaag de drie tools niet aan.
        uit |= DOCUMENT_TOOL_NAMEN
    if tools is None:
        # "Elke tool" (een profiel zonder lijst, zoals `algemeen`) omvat de eigen documenten niet: die krijgt alleen een
        # profiel dat ze bij naam noemt (ADR-019: de centrale agent), zodat een subagent of de MCP-server ze niet heeft.
        return frozenset(t["name"] for t in TOOLS) - uit - DOCUMENT_TOOL_NAMEN
    return frozenset(tools) - uit


def anthropic_schemas(only: set[str] | frozenset[str] | None = None) -> list[dict[str, Any]]:
    """Model-facing tool-schema's; filter op een toegestane set (None = alle).

    De JAS-kennistools zijn **opt-in**: ze doen alleen mee als `only` ze bij naam noemt. Ze stonden
    alleen in `_BY_NAME` – uitvoerbaar via `dispatch`, maar nooit aangeboden aan het model, zodat
    `anthropic_schemas(only=JAS_TOOL_NAMEN)` een lege lijst gaf. Ze bij `only=None` meeleveren zou
    het andere uiterste zijn: dan krijgt de QA-agent er twee tools bij die hij niet nodig heeft,
    terwijl ze voor de klasseer-agent bedoeld zijn.
    """
    beschikbaar = TOOLS if only is None else TOOLS + JAS_TOOLS
    return [
        {"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]}
        for t in beschikbaar
        if only is None or t["name"] in only
    ]


# GraphDB's eigen bewoording wanneer de repository niet bestaat: `Repository inning doesn't exist`.
# Op de naam matchen kan niet — die staat in de config, niet hier — dus op de vaste vorm eromheen.
_GRAAF_WEG_RE = re.compile(r"repository\b.{0,80}?\bdoes\s*n['o]?t\s+exist", re.IGNORECASE | re.DOTALL)


def _graaf_is_weg(exc: Exception) -> bool:
    """Zegt deze fout dat de repository zelf ontbreekt (en niet dat de query fout was)?"""
    return bool(_GRAAF_WEG_RE.search(str(exc)))


def dispatch(name: str, graph: GraphPort | None, args: dict[str, Any] | None, settings: Any = None,
             *, annotaties=None, begrippen=None, bronnen=None, **connectorbronnen: Any) -> str:
    """Voer een tool uit. Een bron van een connector mag als argument met de naam van de connector meekomen
    (`kamerstukken=`, `rechtspraak=`: tests, de harnas); anders de ene bron per proces uit het register."""
    tool = _BY_NAME.get(name)
    if tool is None:
        return f"Onbekende tool: {name}"
    if name in CONNECTOR_TOOLS and name not in toegestane_tools(None, settings, bronnen):
        # Ook een workflow die een tool in code aanroept, komt hier langs: dezelfde regel als de schema's.
        return fout("connector_uit", "Deze bron staat uit in dit gesprek. Zeg dat, en antwoord niet uit eigen kennis.")
    if name in DOCUMENT_TOOL_NAMEN and not getattr(settings, "documenten", False):
        return fout("documenten_uit", "Eigen documenten staan op deze omgeving niet aan.")
    try:
        return _voer_uit(name, tool, graph, args, settings, annotaties, begrippen,
                         {**connectorbronnen, "bronnen": bronnen} if name == omgeving.NAAM else connectorbronnen)
    except TeGroot as exc:
        # Eén ondeelbare eenheid past niet: zichtbaar geen resultaat, nooit een ingekort.
        logger.error("ondeelbare_eenheid_te_groot", extra={"tool": name, "omvang": exc.omvang, "budget": BUDGET})
        return fout("ondeelbare_eenheid_te_groot", str(exc), omvang=exc.omvang, budget=BUDGET)
    except (ValueError, MCPError, KeyError) as exc:
        return _verwachte_fout(name, exc)
    except httpx.HTTPError as exc:
        # Transport-/statusfout naar de graaf (timeout, connection-reset): NIET de hele beurt breken —
        # geef 'm als tool-resultaat terug zodat de agent kan herstellen/rapporteren.
        logger.warning("tool '%s' netwerkfout naar de graaf", name, exc_info=True)
        return f"{_tekstfout(name, 'graaf_onbereikbaar')}: de kennisgraaf was tijdelijk onbereikbaar ({type(exc).__name__})."
    except Exception as exc:  # noqa: BLE001 – vangnet: nooit de agent-beurt laten crashen op een tool
        logger.error("tool '%s' onverwachte fout", name, exc_info=True)
        return f"{_tekstfout(name, 'tool_mislukt')}: {exc}"


def _voer_uit(name: str, tool: dict[str, Any], graph: GraphPort | None, args: dict[str, Any] | None, settings: Any,
              annotaties: Any, begrippen: Any, connectorbronnen: dict[str, Any]) -> str:
    """De tool zelf: een connector, een leestool bij de api (annotaties, begrippen, regels) of een graaftool. De
    fouten die hier niet worden opgevangen, vertaalt `dispatch`."""
    if (module := module_van(name)) is not None:
        return _voer_connector_uit(module, name, graph, args, settings, connectorbronnen)
    if name in ANNOTATIE_TOOL_NAMEN:
        if annotaties is None and settings is not None:
            from ..annotatie_read import AnnotatieReadApi
            annotaties = AnnotatieReadApi(settings, getattr(settings, "annotatie_read_user_id", ""))
        try:
            return dispatch_annotatie(name, args or {}, annotaties)
        except (ValueError, TypeError, KeyError) as exc:
            return _ongeldig_verzoek(exc)
    if name in BEGRIP_TOOL_NAMEN:
        if begrippen is None and settings is not None:
            from ..begrip_read import BegripReadApi
            begrippen = BegripReadApi(settings, getattr(settings, "annotatie_read_user_id", ""))
        try:
            return dispatch_begrip(name, args or {}, graph, begrippen)
        except (ValueError, TypeError, KeyError) as exc:
            return _ongeldig_verzoek(exc)
    if name in REGEL_TOOL_NAMEN or name in SCENARIO_TOOL_NAMEN:
        return _voer_regeltool_uit(name, args, settings, begrippen, connectorbronnen)
    if name == omgeving.NAAM:
        return _voer_omgeving_uit(graph, args, settings, annotaties, begrippen, connectorbronnen)
    if name in DOCUMENT_TOOL_NAMEN:
        # De poort draagt de gebruiker en het gesprek van de beurt (`tool_execution.document_port`); zonder poort leest
        # de tool niets (de MCP-server heeft geen gesprek).
        try:
            return dispatch_document(name, args or {}, connectorbronnen.get("documenten"))
        except (ValueError, TypeError, KeyError) as exc:
            return _ongeldig_verzoek(exc)
    if (onbekend := _onbekende_argumenten(tool, args)) is not None:
        return onbekend
    if tool.get("needs_settings"):
        return tool["handler"](graph, args or {}, settings)
    return tool["handler"](graph, args or {})


def _onbekende_argumenten(tool: dict[str, Any], args: dict[str, Any] | None) -> str | None:
    """Een graaftool met een argument dat zijn schema niet kent, faalt zichtbaar in plaats van het stil te negeren.
    Op acceptatie (16 dec 2026) vroeg Lex `search_wetgeving` met `status: te_doen` en kreeg nul treffers zonder te
    zien waarom. Een statusfilter hoort bij de vastgelegde analyse: begrippen, regels of annotaties."""
    schema = tool.get("input_schema") or {}
    if schema.get("additionalProperties", True) is not False:
        return None
    onbekend = sorted(set(args or {}) - set(schema.get("properties") or {}))
    if not onbekend:
        return None
    hint = (" Een statusfilter hoort bij de vastgelegde analyse: gebruik search_begrippen, search_regels of "
            "search_annotaties." if "status" in onbekend else "")
    return fout("onbekend_argument", f"{tool['name']} kent {', '.join(onbekend)} niet.{hint}", onbekend=onbekend)


def _voer_omgeving_uit(graph: GraphPort | None, args: dict[str, Any] | None, settings: Any, annotaties: Any,
                       begrippen: Any, connectorbronnen: dict[str, Any]) -> str:
    """De omgevingstool (X2b): de soorten van een connector of de documenten alleen als die bron in deze beurt aanstaat,
    met dezelfde regel als de schema's (`toegestane_tools`), en elke aanroep langs `dispatch` met de stand van de beurt.
    De eigen documenten van een gesprek alleen met een gesprek; de kennisbank met elke documentpoort (ook die van de
    MCP-server, X10)."""
    if graph is None:
        raise ValueError("De omgeving vraagt de kennisgraaf.")
    bronnen = connectorbronnen.pop("bronnen", None)
    aan = toegestane_tools(None, settings, bronnen)
    poort = connectorbronnen.get("documenten")
    docs = bool(getattr(settings, "documenten", False)) and poort is not None

    def beschikbaar(soort: str) -> bool:
        bron = omgeving.SOORTEN[soort][0]
        if bron == "graaf":
            return True
        if bron == "documenten":
            return docs and (soort == "kennisbank" or bool(getattr(poort, "gesprek_id", "")))
        return omgeving.CONNECTORTOOL[soort] in aan

    def roep(tool: str, a: dict[str, Any]) -> str:
        return dispatch(tool, graph, a, settings, annotaties=annotaties, begrippen=begrippen, bronnen=bronnen,
                        **connectorbronnen)

    return omgeving.uitvoeren(graph, args or {}, beschikbaar=beschikbaar, roep=roep)


def _voer_connector_uit(module: Any, name: str, graph: GraphPort | None, args: dict[str, Any] | None, settings: Any,
                        connectorbronnen: dict[str, Any]) -> str:
    """Een tool van een bronconnector: de bron uit de argumenten, anders uit het register als de straat hem aanbiedt.
    Een fout van de connector zelf geeft hij terug in zijn eigen vorm; `TeGroot` gaat door naar `dispatch`."""
    bron = connectorbronnen.get(module.naam)
    if bron is None and module.naam in connectors_aan(settings):
        bron = module.bron(settings)
    try:
        return module.dispatch(name, args or {}, bron, graph)
    except TeGroot:
        raise
    except module.fout as exc:
        return module.fout_van(exc)
    except (ValueError, TypeError) as exc:
        return fout("ongeldige_argumenten", str(exc))


def _voer_regeltool_uit(name: str, args: dict[str, Any] | None, settings: Any, begrippen: Any,
                        connectorbronnen: dict[str, Any]) -> str:
    """Een regeltool of scenariotool. Lex leest ze bij de api, met dezelfde actor en hetzelfde werkgebied als de
    begrippen."""
    from ..regel_read import RegelReadApi
    regels = connectorbronnen.get("regels")
    if regels is None and settings is not None:
        regels = RegelReadApi(settings, getattr(begrippen, "user_id", "") or getattr(settings, "annotatie_read_user_id", ""),
                              getattr(begrippen, "werkgebied_id", "") or "")
    try:
        if name in SCENARIO_TOOL_NAMEN:
            return dispatch_scenario(name, args or {}, regels)
        return dispatch_regel(name, args or {}, regels)
    except (ValueError, TypeError, KeyError) as exc:
        return _ongeldig_verzoek(exc)


def _ongeldig_verzoek(exc: Exception) -> str:
    """Het resultaat van een leestool bij de api (annotaties, begrippen, regels) met ongeldige argumenten."""
    return json.dumps({"status": "invalid_request", "volledig": False,
                       "reden": "ongeldige_argumenten", "melding": str(exc)}, ensure_ascii=False)


def _verwachte_fout(name: str, exc: Exception) -> str:
    """Een verwachte fout (ongeldig argument, MCP-fout, ontbrekende sleutel) als tekst met een code; een ontbrekende
    repository krijgt een eigen melding."""
    if _graaf_is_weg(exc):
        # De repository bestaat niet. Niet "tijdelijk onbereikbaar" en geen tikfout in de query:
        # GraphDB is leeg opgekomen na een herstart (de opslag is niet-persistent) en de graaf
        # wordt opnieuw geïmporteerd. Zonder deze tak krijgt de jurist de kale GraphDB-tekst
        # `Repository inning doesn't exist` te zien — een correcte weigering om uit eigen
        # geheugen te citeren, maar zonder enige aanwijzing wat er aan de hand is of hoe lang
        # het duurt. De graafwacht-job herstelt dit binnen een kwartier.
        logger.error(
            "de kennisgraaf is leeg: repository ontbreekt",
            extra={"graaf_weg": True, "tool": name, "fout": str(exc)[:200]},
        )
        return (
            f"{_tekstfout(name, 'graaf_weg')}: de kennisgraaf is op dit moment niet beschikbaar — de "
            "repository ontbreekt. Dat gebeurt na een herstart van de graafdatabase; hij wordt "
            "automatisch opnieuw gevuld en is doorgaans binnen een kwartier terug. Beantwoord "
            "de vraag NIET uit eigen kennis; meld dit en stel voor het straks opnieuw te "
            "proberen."
        )
    # Verwachte fouten (ongeldig argument, MCP-fout, ontbrekende sleutel): als tekst teruggeven, met een code.
    code = "graaf_fout" if isinstance(exc, MCPError) else "ontbrekend_argument" if isinstance(exc, KeyError) \
        else "ongeldige_invoer"
    if code == "graaf_fout" and name in _ZOEKTERM_TOOLS and _ZOEKSYNTAX_RE.search(str(exc)):
        # Toolreview X5 V4: een zoekterm die de index niet leest, is een fout van de aanroep, niet van de graaf. De ruwe
        # melding van Lucene zegt het model niet wat het nu moet doen.
        return (f"{_tekstfout(name, 'zoekterm_ongeldig')}: de zoekindex kon deze zoekterm niet lezen. Zoek opnieuw "
                "met gewone woorden, zonder Lucene-operatoren of tekens als : / ( ) [ ] { } ^ ~ ? en zonder een "
                "los aanhalingsteken.")
    return f"{_tekstfout(name, code)}: {exc}"


#: De tools waarvan de zoekterm in de Lucene-index gaat (`queries.fts`, `zoek_definitie`, `zoek_opbouw`).
_ZOEKTERM_TOOLS = frozenset({"search_wetgeving", "zoek_definitie", "zoek_opbouw", "overzicht_onderwerp"})
#: Hoe een parsefout van de index eruitziet (GraphDB geeft de melding van Lucene door).
_ZOEKSYNTAX_RE = re.compile(r"ParseException|Cannot parse|Lexical error|TokenMgrError|Encountered\s", re.IGNORECASE)
