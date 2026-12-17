"""Begrippen lezen (spoor D, fase F4): wat juristen in een werkgebied als begrip vastlegden.

Een begrip is een **analyse-uitkomst**, geen wettelijke definitie en geen vindplaats. Daarom staan deze
tools naast de annotatie-leestools in `AFGELEIDE_TOOL_NAMEN`: hun resultaten tellen niet als bron en
niet als grounding (`provenance`, `grounding`, `bronregister`).

`search_begrippen` zoekt zoals `search_annotaties`: kandidaten uit de graaf (de NL-SBB-projectie van
fase F3, per werkgebied een named graph `urn:wa:graph:werkgebied:<id>`), daarna bevestigd door de api
(`POST /v1/begrippen/verifieer`), want Postgres is de waarheid. Wat er intussen veranderde, telt zoals
de api het zegt; loopt de projectie van een werkgebied achter (de hash in het register wijkt af van
wat de api nu zou projecteren), dan is het resultaat `volledig: false`. `get_begrip` leest altijd bij
de api: koppelingen, actualiteit en relaties staan niet allemaal in de graaf.
"""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from bronmodel.definities import term_vindplaats

from .. import stand
from ..graph.queries import _lit, een_van_predicaten
from ..graph.results import parse_select
from .annotatie_tools import ANNOTATIE_TOOL_NAMEN, _d, schema, uitkomsten, vindplaats_label

BEGRIP_TOOL_NAMEN = frozenset({"search_begrippen", "get_begrip"})
#: Tools waarvan het resultaat afgeleide duiding is: nooit een bron, nooit grounding.
from .regel_tools import REGEL_TOOL_NAMEN  # noqa: E402  (afgeleide duiding, net als begrippen)
from .scenario_tools import SCENARIO_TOOL_NAMEN  # noqa: E402  (een scenario is een analyse-uitkomst)
AFGELEIDE_TOOL_NAMEN = ANNOTATIE_TOOL_NAMEN | BEGRIP_TOOL_NAMEN | REGEL_TOOL_NAMEN | SCENARIO_TOOL_NAMEN

STATUSSEN = stand.PER_SOORT["begrip"]
STATUS_VOLGORDE = {"gevalideerd": 0, "geaccordeerd": 0, "te_doen": 1, "vervangen": 2}
#: Welke opgeslagen statussen een status kan hebben: de voorselectie in de graaf (de api beslist daarna).
_OPGESLAGEN = {"te_doen": ("concept", "geaccordeerd"), "geaccordeerd": ("geaccordeerd",),
               "gevalideerd": ("geaccordeerd",), "vervangen": ("vervangen",)}
#: Zoveel kandidaten laat de api hoogstens per keer bevestigen (`BegripVerificatie.ids`).
MAX_KANDIDATEN = 50
#: Zoveel kandidaten haalt de zoektool hoogstens uit de graaf; de api bevestigt ze per `MAX_KANDIDATEN`. Een statusfilter
#: selecteert ruim voor (*te doen* omvat ook geaccordeerde begrippen die opnieuw moeten), dus 50 was te krap: in een
#: werkgebied met 56 begrippen meldde Lex "onvolledig" terwijl alles er was (acceptatie, 16 dec 2026).
MAX_GRAAF = 500

WA = "urn:wa-ns:"
GRAPH_PREFIX = "urn:wa:graph:werkgebied:"
REGISTER = "urn:wa:graph:register:begrippen"
_PREFIX = "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"
SKOS = "http://www.w3.org/2004/02/skos/core#"
#: Waarin een zoekterm mag staan: naam, alternatieve term of definitie. Alleen de naam draagt elk begrip.
ZOEKVELDEN = (f"{SKOS}prefLabel", f"{SKOS}altLabel", f"{SKOS}definition")

TOELICHTING = ("Begrippen zijn analyse-uitkomsten van juristen binnen een werkgebied, geen wettelijke "
               "definities. Noem bij elk begrip de status (te doen, geaccordeerd, gevalideerd, vervangen) en het werkgebied; bij "
               "te doen zegt `te_doen` wat er nog moet. Citeer wettekst alleen nadat "
               "je de bepaling met een brontool hebt opgehaald.")

S = {"type": "string"}

BEGRIP_TOOLS = [
    schema("search_begrippen", "Zoek begrippen die juristen in werkgebieden vastlegden (activiteit 3): "
           "op naam, alternatieve term of definitie, over alle werkgebieden, het werkgebied van het gesprek "
           "eerst. Een begrip is een analyse-uitkomst met één status (te doen, geaccordeerd, gevalideerd, vervangen), "
           "geen wettelijke definitie – daarvoor is zoek_definitie. Zonder zoekterm: alle begrippen "
           "(eventueel per status of werkgebied). Onvolledig is geen bewijs dat een begrip ontbreekt, en nul treffers ook niet: zeg dan 'ik vond er "
           "geen', niet dat ze er niet zijn. "
           "GEEFT TERUG: status en volledig, dan per begrip id, naam, status (bij te doen met te_doen: wat er nog moet), werkgebied, definitie (ingekort), "
           "alternatieve termen, aantal dragende passages en bij een vervangen begrip de opvolger. Gebruik "
           "get_begrip voor de passages en relaties van één begrip.",
           {"zoekterm": _d(S, "Woord of woorden uit naam, alternatieve term of definitie; leeg = alles."),
            "status": stand.filter_schema("begrip"),
            "werkgebied_id": _d(S, "Alleen begrippen uit dit werkgebied (id of naam), plus de generieke begrippen. "
                                   "Laat leeg voor alle werkgebieden: het werkgebied van het gesprek staat dan vooraan."),
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_KANDIDATEN,
                      "description": f"Max. aantal begrippen (1-{MAX_KANDIDATEN}, standaard 25)."}}),
    schema("get_begrip", "Lees één begrip: inhoud (definitie met herkomst, context, uitleg, voorbeelden), status, "
           "werkgebied, de passages waarop het rust (rol, beoordeling, of de passage nog actueel is, vindplaats) "
           "en de vastgelegde relaties met andere begrippen. Analyse-uitkomst; haal de wettekst apart op.",
           {"begrip_id": _d(S, "Het id van een begrip, uit search_begrippen.")}, ("begrip_id",)),
]


# Een leesvraag over begrippen noemt wat er al ligt: "welke begrippen hebben we al geaccordeerd?",
# "staat termijn als begrip in het werkgebied?". Zonder zo'n aanwijzing is "welke begrippen zitten
# hierin?" een vraag om voorstellen (`begrippen_beurt.is_begrippenvraag`), en "wat betekent het begrip
# X?" een definitievraag over de wet (de definitie-specialist, die deze tools ook heeft).
_BEGRIP = re.compile(r"\b(begrip|begrippen|begripskaart|begripskaarten)\b")
_AL_VASTGELEGD = re.compile(r"\b(al|reeds|vastgelegd\w*|geaccordeerd\w*|bestaande?|opgeslagen|status|concept\w*"
                            r"|vervangen|hebben we|kennen we|staan er|staat er|zijn er|ons|onze|overzicht|lijst"
                            r"|als begrip|begripskaart\w*|gaan over|gaat over)\b")
_BEGRIP_SCHRIJVEN = re.compile(r"\b(stel|voorstel\w*|maak|maken|formuleer\w*|herken|bepaal|accordeer\w*|koppel\w*"
                               r"|wijzig\w*|verwijder\w*|denk|annoteer\w*|scherper|aanscherp\w*|voorbeeld\w*"
                               r"|brondefinitie)\b")


def is_begrip_leesvraag(vraag: str) -> bool:
    q = (vraag or "").casefold()
    return bool(_BEGRIP.search(q) and _AL_VASTGELEGD.search(q) and not _BEGRIP_SCHRIJVEN.search(q))


def normaal(tekst: str) -> str:
    t = unicodedata.normalize("NFKD", tekst or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).casefold().split())


#: Woorden die een zoekopdracht vult zonder iets te zoeken ("begrippen over een bankrekening").
_GEEN_ZOEKWOORD = {"begrip", "begrippen", "over", "de", "het", "een", "van", "in", "op", "bij", "voor", "met", "en", "of",
                   "werkgebied"}


def _stam(woord: str) -> str:
    """Meervoud en verbuiging eraf, zodat "bankrekeningen" "bankrekening" vindt (de zoekvraag is CONTAINS)."""
    for eind in ("en", "s"):
        if len(woord) - len(eind) >= 5 and woord.endswith(eind):
            return woord[:-len(eind)]
    return woord


def _woorden(zoekterm: str) -> list[str]:
    woorden = [w.strip(".,;:?!“”‘’") for w in (zoekterm or "").casefold().split()]
    return list(dict.fromkeys(_stam(w) for w in woorden if w and w not in _GEEN_ZOEKWOORD))[:8]


GENERIEK = "generiek"


def q_begrippen(zoekterm: str, statussen: list[str], werkgebied_id: str, limit: int) -> str:
    """Kandidaten uit de projectie. Alleen id's en werkgebied: wat telt, zegt de api daarna."""
    tekst = ""
    # Elk woord moet ergens staan, niet alle woorden in hetzelfde veld: dezelfde regel als de api ("alle woorden
    # ergens", `begrippen_overzicht.treffer`). Anders vindt "bestemming bankrekening" niets als de naam het ene
    # woord draagt en de definitie het andere.
    # De predicaten als tekst (`een_van_predicaten`): zonder één alternatieve term in de graaf weigert de GraphDB-MCP
    # anders de hele query, en vond Lex geen enkel begrip (acceptatie, 10 dec 2026).
    tekst = "\n    ".join(
        f"{{ {een_van_predicaten('?c', f'?t{i}', ZOEKVELDEN)}\n"
        f"      FILTER(CONTAINS(LCASE(STR(?t{i})), {_lit(w)})) }}" for i, w in enumerate(_woorden(zoekterm)))
    filters = [f"STRSTARTS(STR(?g), {_lit(GRAPH_PREFIX)})"]
    if statussen:
        filters.append(f"?status IN ({', '.join(_lit(s) for s in statussen)})")
    if werkgebied_id:
        # Generieke begrippen staan boven de werkgebieden (ADR-006) en horen er altijd bij.
        # Het model kent de naam van het werkgebied, niet zijn id: de naam telt ook, in plaats van stil nul treffers.
        filters.append(f"(?wid IN ({_lit(werkgebied_id)}, {_lit(GENERIEK)}) "
                       f"|| LCASE(STR(?titel)) = {_lit(werkgebied_id.casefold())})")
    return _PREFIX + f"""SELECT DISTINCT ?c ?wid WHERE {{
  GRAPH ?g {{
    ?c a skos:Concept ; skos:inScheme ?k ; <{WA}status> ?status .
    ?k <{WA}werkgebiedId> ?wid .
    OPTIONAL {{ ?k <http://purl.org/dc/terms/title> ?titel }}
    {tekst}
  }}
  FILTER({' && '.join(filters)})
}} LIMIT {limit + 1}"""


Q_REGISTER = f"""SELECT ?wid ?hash WHERE {{ GRAPH <{REGISTER}> {{
  ?k <{WA}werkgebiedId> ?wid ; <{WA}projectieHash> ?hash }} }} LIMIT 500"""


def treffer(zoekterm: str, rij: dict[str, Any]) -> int:
    """Dezelfde rangorde als de api (`begrippen_overzicht.treffer`), lager is beter."""
    q = normaal(zoekterm)
    if not q:
        return 0
    naam, termen = normaal(rij.get("naam", "")), [normaal(t) for t in rij.get("alternatieve_termen") or []]
    if naam == q:
        return 0
    if q in termen:
        return 1
    if q in naam:
        return 2
    if any(q in t for t in termen):
        return 3
    return 4


def zelfde_term(a: str, b: str) -> bool:
    """Dezelfde term, ook in het meervoud. Op woordgrens: "aanslag" is niet "belastingaanslag"."""
    a, b = a.strip(), b.strip()
    return any(g.casefold() == y.casefold() for x, y in ((a, b), (b, a)) if (g := term_vindplaats(x, y)))


def met_deze_naam(zoekterm: str, rij: dict[str, Any]) -> bool:
    """Draagt het begrip de gezochte term als naam of alternatieve term? Een begrip dat hem alleen in zijn definitie
    of als deel van een langere naam noemt ("bedrag van de belastingaanslag"), niet."""
    return any(zelfde_term(zoekterm, t) for t in [rij.get("naam", ""), *(rij.get("alternatieve_termen") or [])] if t)


def _kort(tekst: str, n: int = 400) -> str:
    tekst = " ".join((tekst or "").split())
    return tekst if len(tekst) <= n else tekst[:n] + "…"


def _rij(r: dict[str, Any]) -> dict[str, Any]:
    uit = {"id": r["id"], "naam": r.get("naam", ""), **stand.velden(r),
           "werkgebied": r.get("werkgebied_naam", ""), "werkgebied_id": r.get("werkgebied_id") or ""}
    if r.get("kader") == GENERIEK:
        uit["generiek"] = True
        uit["gebruikt_in"] = r.get("gebruikt_in", 0)
    if r.get("definitie"):
        uit["definitie"] = _kort(r["definitie"])
        uit["definitie_herkomst"] = r.get("definitie_herkomst") or ""
    if r.get("alternatieve_termen"):
        uit["alternatieve_termen"] = r["alternatieve_termen"]
    # Hoeveel passages het begrip dragen, zoals de api telt; geen getal verzinnen als de rij het niet draagt (een
    # sjabloon laat een begrip met 0 weg: `sjablonen/begrip._vastgelegd`).
    if isinstance(r.get("aantal_dragend"), int):
        uit["aantal_dragend"] = r["aantal_dragend"]
    # Herbeoordelen en gevalideerd zitten in de ene status van de api (plan-statussen): een geaccordeerd begrip waarvan
    # een dragende passage veranderde is *te doen*, met de reden in `te_doen`.
    if r.get("vervangen_door"):
        uit["vervangen_door"] = r["vervangen_door"]
    return uit


def _geen_treffers(zoekterm: str, statussen: list[str], graph, eerst: str) -> str:
    """De zin die het antwoord draagt bij nul treffers: wat er gezocht is, en wat er wél ligt (uit de graaf)."""
    gezocht = " · ".join(x for x in (f"“{zoekterm}”" if zoekterm else "", ", ".join(stand.LABEL.get(s, s) for s in statussen)) if x)
    zin = f"Ik vond er geen met deze zoekopdracht ({gezocht or 'zonder filter'}). Dat zegt niet dat ze er niet zijn."
    try:
        aantal = len({r["c"] for r in parse_select(graph.sparql(q_begrippen("", [], eerst, MAX_KANDIDATEN)))})
    except Exception:  # noqa: BLE001 – de telling is een gemak; zonder telling blijft de zin waar
        return zin
    plek = "dit werkgebied" if eerst else "de werkgebieden"
    return zin + (f" In {plek} {'staat 1 begrip' if aantal == 1 else f'staan {aantal} begrippen'}." if aantal else "")


def _verifieer(port, ids: list[str], werkgebieden: list[str]) -> dict[str, Any]:
    """De api bevestigt hoogstens `MAX_KANDIDATEN` id's per aanroep: in porties, samengevoegd. De eerste fout telt."""
    uit: dict[str, Any] = {"status": "ok", "begrippen": {}, "werkgebieden": {}}
    for i in range(0, max(len(ids), 1), MAX_KANDIDATEN):
        deel = port.verifieer(ids[i:i + MAX_KANDIDATEN], werkgebieden)
        if deel.get("status") != "ok":
            return deel
        uit["begrippen"].update(deel.get("begrippen") or {})
        uit["werkgebieden"].update(deel.get("werkgebieden") or {})
    return uit


def zoek(args: dict[str, Any], graph, port) -> dict[str, Any]:
    zoekterm, statussen = stand.zoekterm_als_status(str(args.get("zoekterm") or ""), list(args.get("status") or []), "begrip")
    wg, limit = str(args.get("werkgebied_id") or ""), int(args.get("limit") or 25)
    eerst = getattr(port, "werkgebied_id", "") or ""
    try:
        # De graaf kent de opgeslagen status: hij selecteert voor, de api beslist over de ene status.
        opgeslagen = list(dict.fromkeys(o for s in statussen for o in _OPGESLAGEN.get(s, ())))
        kandidaten = parse_select(graph.sparql(q_begrippen(zoekterm, opgeslagen, wg, MAX_GRAAF)))
        register = {r["wid"]: r["hash"] for r in parse_select(graph.sparql(Q_REGISTER))}
    except Exception:  # noqa: BLE001 – een haperende graaf is een onvolledig antwoord, geen leeg
        return {"status": "unavailable", "volledig": False, "reden": "graaf_onbereikbaar"}
    te_veel = len(kandidaten) > MAX_GRAAF
    ids = list(dict.fromkeys(str(r["c"]).removeprefix("urn:wa:begrip:") for r in kandidaten))[:MAX_GRAAF]
    werkgebieden = sorted(set(register) | ({eerst} if eerst else set()))[:MAX_KANDIDATEN]
    bevestigd = _verifieer(port, ids, werkgebieden)
    if bevestigd.get("status") != "ok":
        return {k: bevestigd[k] for k in ("status", "volledig", "reden", "detail") if k in bevestigd}
    # De api is de waarheid: wat er niet meer is valt af, en status en werkgebied gelden zoals ze nu zijn.
    gewenst = normaal(wg)
    rijen = [r for r in (bevestigd.get("begrippen") or {}).values() if isinstance(r, dict)
             and stand.past(r, statussen)
             and (not wg or r.get("werkgebied_id") in (wg, None) or normaal(r.get("werkgebied_naam", "")) == gewenst)]
    rijen.sort(key=lambda r: (treffer(zoekterm, r), bool(eerst) and r.get("werkgebied_id") != eerst,
                              STATUS_VOLGORDE.get(stand.van(r)["status"], 9), normaal(r.get("naam", "")), r["id"]))
    achter = sorted(wid for wid, v in (bevestigd.get("werkgebieden") or {}).items()
                    if (v or {}).get("projectie_hash") and v["projectie_hash"] != register.get(wid))
    volledig = not te_veel and not achter and len(rijen) <= limit
    uit: dict[str, Any] = {"status": "ok" if not achter else "partial", "volledig": volledig,
                           "aantal": min(len(rijen), limit), "resultaten": [_rij(r) for r in rijen[:limit]],
                           "toelichting": TOELICHTING,
                           # Wat er gezocht is, zonder de grens: een latere volledige zoekslag met dezelfde vraag haalt
                           # een afgekapte in (`begrippen_stand`).
                           "gezocht": {"zoekterm": zoekterm, "status": sorted(statussen), "werkgebied": wg}}
    if achter:
        uit["achterstand"] = ("De graaf liep voor een of meer werkgebieden achter op de laatste wijzigingen; "
                              "recente begrippen kunnen ontbreken.")
    if zoekterm:
        # De gezochte term, zodat een sjabloon ziet waarop gezocht is (`sjablonen/begrip.vooraf`).
        uit["zoekterm"] = zoekterm
        # De zoekvraag vindt de term ook in definities, dus het aantal is niet het aantal begrippen met deze naam
        # (acceptatie 19 nov 2026: "Begrippen 9 gevonden", en het antwoord toonde er 2). Het denkproces zegt beide
        # (`spoorbronnen.uitkomstregel`); het begripsantwoord toont alleen die met deze naam.
        op_naam = sum(met_deze_naam(zoekterm, r) for r in rijen[:limit])
        if op_naam != uit["aantal"]:
            uit["uitsplitsing"] = [[op_naam, "met deze naam"], [uit["aantal"] - op_naam, "waarin de term voorkomt"]]
    if eerst:
        uit["werkgebied_gesprek"] = eerst
    if not rijen and not achter:
        uit["geen_treffers"] = _geen_treffers(zoekterm, statussen, graph, wg or eerst)
    return uit


def _koppeling(k: dict[str, Any]) -> dict[str, Any]:
    b = k.get("bewijs") or {}
    uit = {"rol": k.get("rol", ""), "beoordeling": k.get("beoordeling", ""), "actualiteit": k.get("actualiteit", ""),
           "tekst": _kort(b.get("tekst", ""), 300), "klasse": b.get("klasse", "")}
    iri = b.get("eigenaar_iri") or ""
    if iri:
        uit["bron_iri"] = iri
        uit["vindplaats"] = b.get("vindplaats") or vindplaats_label(iri)
    return uit


def compact_begrip(result: dict[str, Any]) -> dict[str, Any]:
    b, wg = result.get("begrip") or {}, result.get("werkgebied") or {}
    i = b.get("inhoud") or {}
    velden = ("naam", "alternatieve_termen", "definitie", "definitie_herkomst", "definitie_door", "context", "uitleg")
    uit: dict[str, Any] = {"status": "ok", "volledig": True, "id": b.get("id", ""), **{("begrip_status" if k == "status" else k): v for k, v in stand.velden(b).items()},
                           "revisie": b.get("revisie"), "werkgebied": wg.get("naam", ""), "werkgebied_id": wg.get("id", ""),
                           **({"generiek": True, "gebruikt_in": [g.get("naam", "") for g in b.get("gebruik") or []]}
                              if b.get("kader") == GENERIEK else {}),
                           **{k: i[k] for k in velden if i.get(k)}}
    if i.get("voorbeelden"):
        uit["voorbeelden"] = [{"tekst": _kort(v.get("tekst", ""), 300), "oordeel": v.get("oordeel", "")}
                              for v in i["voorbeelden"][:10]]
    if b.get("geaccordeerd_op"):
        uit["geaccordeerd_op"] = b["geaccordeerd_op"]
    if b.get("aandachtspunten"):
        uit["aandachtspunten"] = b["aandachtspunten"]
    for k in ("vervangen_door", "vervangt"):
        if b.get(k):
            uit[k] = b[k]
    uit["passages"] = [_koppeling(k) for k in (b.get("koppelingen") or [])[:30]]
    uit["relaties"] = [{"type": r.get("type", ""), "van": r.get("van_naam", ""), "naar": r.get("naar_naam", ""),
                        **({"toelichting": r["toelichting"]} if r.get("toelichting") else {})}
                       for r in (result.get("relaties") or [])[:30]]
    uit["toelichting"] = TOELICHTING
    return uit


def dispatch_begrip(name: str, args: dict[str, Any], graph, port) -> str:
    definition = next(t for t in BEGRIP_TOOLS if t["name"] == name)["input_schema"]
    if set(args) - set(definition["properties"]) or any(k not in args for k in definition["required"]):
        raise ValueError("Ongeldige argumenten voor begrippentool")
    for key, value in args.items():
        if key == "limit":
            if type(value) is not int or not 1 <= value <= MAX_KANDIDATEN:
                raise ValueError("Ongeldige limit")
        elif key == "status":
            if not stand.geldig(value, "begrip"):
                raise ValueError("Onbekende status")
        elif not isinstance(value, str) or len(value) > 200:
            raise ValueError(f"Ongeldige waarde voor {key}")
    if port is None:
        result: dict[str, Any] = {"status": "unavailable", "volledig": False, "reden": "begrippen_api_niet_ingesteld"}
    elif name == "search_begrippen":
        result = zoek(args, graph, port)
    else:
        antwoord = port.begrip(args["begrip_id"])
        result = compact_begrip(antwoord) if antwoord.get("status") == "ok" else antwoord
    return json.dumps({"bewijssoort": "begrip", **result}, ensure_ascii=False)


def alleen_begrippen_gezocht(trace) -> bool:
    """Las deze beurt alleen in de begrippen? Dan gaat het antwoord over begrippen, ook buiten de leesroute."""
    return bool(trace) and all(name in BEGRIP_TOOL_NAMEN for name, _ in trace)


BEGRIPPEN_NIET_GEZOCHT = ("Er is bij deze beurt niet in de vastgelegde begrippen gezocht, dus dit is geen uitspraak over "
                          "welke begrippen er zijn. Stel de vraag opnieuw.")
BEGRIPPEN_ONVOLLEDIG = "Deze zoekuitkomst is onvolledig; ontbrekende begrippen zijn niet uitgesloten."


def begrippen_stand(trace) -> tuple[str, bool]:
    """(melding, onvolledig). De melding vervangt alles wat het model erover zegt: een storing of nul treffers zegt
    de code, want "er zijn geen begrippen" is niet bewezen. Gedeeld door een vrij antwoord en het sjabloon."""
    antwoorden = uitkomsten(trace, BEGRIP_TOOL_NAMEN)
    if not antwoorden:
        return BEGRIPPEN_NIET_GEZOCHT, False
    if not any(r.get("status") in {"ok", "partial"} for r in antwoorden):
        return "De vastgelegde begrippen zijn nu niet betrouwbaar te raadplegen. Dit betekent niet dat er geen begrippen zijn.", False
    leeg = [r["geen_treffers"] for r in antwoorden if r.get("geen_treffers")]
    if leeg and not any(r.get("resultaten") or r.get("id") for r in antwoorden):
        return leeg[-1], False
    volledig_gezocht = [r["gezocht"] for r in antwoorden if r.get("status") == "ok" and r.get("volledig") is True
                        and r.get("gezocht") is not None]
    return "", any((r.get("status") != "ok" or r.get("volledig") is False)
                   and not (r.get("gezocht") is not None and r["gezocht"] in volledig_gezocht) for r in antwoorden)


def begrens_begrippen_antwoord(answer: str, trace) -> str:
    """Een zoekstoring mag nooit "er zijn geen begrippen" worden (de tweeling van `begrens_antwoord`), en nul
    treffers evenmin: dan zegt de code het, niet het model."""
    melding, onvolledig = begrippen_stand(trace)
    if melding:
        return melding
    return f"{answer}\n\n{BEGRIPPEN_ONVOLLEDIG}" if onvolledig else answer
