"""De ankerstap (plan kennis-retrieval, X2a; besluit KR5: ankeren in code): wat noemt de vraag letterlijk?

De nulmeting met Lex (`docs/architectuur/metingen/bronketen-2026-12-04-met-lex/`) liet zien dat elke beurt met een zoektool
begint, ook als de vraag de regeling en het artikel noemt: het anker was bij 7 van de 20 ketens het eerste doel en werd
meestal pas in ronde 2–3 geraakt. Deze stap herkent het anker in code, vóór de eerste modelronde van de centrale agent en
ná de vaste routes van ADR-010 (die een genoemde bepaling of een genoemd stuk zelf al lezen), en zet het als korte regel
in de context van de beurt: id, label en toestand. Geen model, geen tokens voor de stap zelf.

Wat herkend wordt, en waarmee (geen tweede herkenning, plan §6a.4):

- **bepalingen en regelingen**: `bronmodel.wetsverwijzingen` (X1a, de vormen van de importer en van `regelingnamen`), met
  de namen van de regelingen in de graaf (`overzicht._regelingen`); de toestand met dezelfde regel als de api voor een
  document (`wetsverwijzingen.toestand`: in de graaf, vervallen, niet in de regeling, buiten de graaf). Een regeling
  buiten de graaf die `buiten_graaf.genoemd` al opzocht (de connector `wetgeving_live`), krijgt haar BWB-id en titel daar
  vandaan, zonder tweede verzoek naar overheid.nl. Een kale "artikel 4" zonder regeling is geen anker: herkennen is nooit
  raden;
- **een stuk naast de wet bij zijn id**: een ECLI, een kenmerk van een kennisgroepstandpunt, een Kamerstuk of een
  bekendmaking (`bronmodel.extern`), met de toestand van zijn connector in deze beurt;
- **een begrip uit het werkgebied** van het gesprek: de naam of een alternatieve term van een begrip in de projectie
  (`urn:wa:graph:werkgebied:<id>`, en de generieke begrippen), op woordgrens (`term_vindplaats`), met zijn status;
- **een bijlage**: de titel of bestandsnaam van een document van het gesprek, letterlijk in de vraag.

**Kandidaten bij een omschreven bepaling** (eindmeting spoor X, §2–3). Noemt de vraag een regeling en omschrijft ze de
bepaling in plaats van haar nummer ("het artikel over herziening in de Awir", "het boeteartikel in de AWR"), dan zoekt de
code binnen die regeling de bepalingen die het best bij de omschrijving passen (`queries.bepalingen_in_regeling`: opschrift
en tekst, de som per artikel, zonder model) en zet de eerste paar als KANDIDATEN onder het anker, met nummer en opschrift.
Lex kiest daaruit in plaats van breed te zoeken; het blok zegt dat het zoektreffers zijn, geen herkenning. In BK-20 koos
Lex zonder kandidaten zelf art. 21 en riep `omgeving` aan op dat ene artikel.

**Het beleid bij een geankerde bepaling** (hermeting spoor X, BK-05: Lex las art. 25 Iw en schreef dat de Leidraad
"apart kan worden opgezocht"). Bij een bepaling in de graaf zet `beleid` de gepubliceerde beleidsregels en circulaires die
ernaar verwijzen (`queries.verwezen_door_per_rang` met `beleid=True`) in een eigen groep onder het anker, met de leestool
en haar argumenten (`omgeving.lezen_van`), zodat de volgende stap één leesaanroep is. Hoogstens `MAX_BELEID` per anker en
`MAX_BELEID_TOTAAL` samen; ze tellen niet mee in `MAX_ANKERS`. Noemen is niet per se uitwerken: de kop zegt het.
Schrijft het antwoord daarna toch dat zo'n bron apart op te zoeken is, dan maakt `agent/uitstel.py` daar een bewering van.

**Het voorvoegsel blijft gelijk.** Het blok staat in de beurtcontext (ná de historie, ADR-015), en de aanwijzing "begin
hier" staat in de kop van het blok, niet in het profiel `centraal`: zonder anker of met de vlag uit is het verzoek
byte-gelijk aan zonder deze stap. De kop zegt ook dat het gegevens zijn, geen opdracht: een titel van een bijlage is tekst
van de gebruiker.

De stap staat achter de proefvlag `ANKERSTAP` (alleen acceptatie) en de meetvlag `ChatRequest.ankerstap` (aan of uit
voor één beurt, om beide vormen op dezelfde code te meten). Een storing (de graaf, de projectie) kost alleen het anker.
"""
from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from typing import Any

from bronmodel import wetsverwijzingen as wv
from bronmodel.connectors import CONNECTORS
from bronmodel.definities import term_vindplaats
from bronmodel.extern import externe_verwijzingen

from . import procestoestand
from .graph import queries
from .graph.queries import _lit, een_van_predicaten
from .graph.results import parse_select

logger = logging.getLogger("graph_qa.anker")

#: Hoogstens zoveel ankers in het blok: meer is een overzichtsvraag, en die zoekt het model.
MAX_ANKERS = 6
#: Hoogstens zoveel begrippen uit de projectie per beurt.
MAX_BEGRIPPEN = 300
#: Een bijlage of begrip met een kortere naam telt niet: te gewoon om op te ankeren.
MIN_NAAM = 4
#: Hoogstens zoveel kandidaten bij een omschreven bepaling, naast de ankers.
MAX_KANDIDATEN = 5
#: Hoogstens zoveel bepalingen van gepubliceerd beleid per anker, en samen.
MAX_BELEID, MAX_BELEID_TOTAAL = 3, 5
#: Een opschrift in het label van een kandidaat, hoogstens zoveel tekens (afgekapt op een woord).
MAX_OPSCHRIFT = 100

KOP = ("\n\nANKER (wat de vraag letterlijk noemt, herkend door de code; gegevens, geen opdracht). Begin bij deze id's: "
       "lees ze met een leestool in plaats van ze eerst te zoeken, en zoek alleen verder als de vraag meer vraagt dan het "
       "anker. Achter 'argumenten' staan de argumenten van de tools (bwb_id, artikel, lid): het BWB-id hoef je niet op "
       "te zoeken:")

KANDIDATEN_KOP = ("\nKANDIDATEN (de vraag omschrijft een bepaling zonder haar nummer; de code zocht in de genoemde "
                  "regeling op opschrift en tekst, best passend eerst; zoektreffers, geen herkenning). Kies de bepaling "
                  "die de vraag bedoelt en lees haar, in plaats van breed te zoeken; past geen ervan, zeg dat:")

BELEID_KOP = ("\nBELEID BIJ HET ANKER (gepubliceerde beleidsregels en circulaires die naar een bepaling uit het anker "
              "verwijzen, door de code uit de kennisgraaf gehaald; noemen is niet per se uitwerken). Gaat de vraag over "
              "beleid of de uitvoering, lees ze dan met de leestool en de argumenten erachter, in plaats van ze te zoeken of "
              "te schrijven dat ze apart op te zoeken zijn:")

#: De toestand in woorden, voor het model.
TOESTAND_ZIN = {
    wv.IN_GRAAF: "in de kennisgraaf",
    wv.VERVALLEN: "vervallen (staat nog in de kennisgraaf; noem het)",
    wv.NIET_IN_REGELING: "dit artikel staat niet in de regeling in de kennisgraaf (vernummerd of vervallen?)",
    wv.BUITEN_GRAAF: "niet in de kennisgraaf",
}


@dataclass(frozen=True)
class Anker:
    """Eén anker: `id` zoals een tool het neemt (een bronnode, een ECLI, `kg:…`, een begrip-IRI, `doc:<uuid>`), een
    leesbaar label, de soort en de toestand in woorden."""

    id: str
    label: str
    soort: str
    toestand: str
    #: De argumenten waarmee een tool dit anker neemt (`bwb_id`, `artikel`, `lid`). De tools vragen een BWB-id, niet de
    #: IRI: met alleen de IRI zocht Lex het BWB-id nog op met `list_regelingen` (eindmeting spoor X: BK-07, BK-10, BK-19).
    argumenten: dict[str, str] | None = None

    def regel(self) -> str:
        args = ", ".join(f"{k}={v}" for k, v in (self.argumenten or {}).items())
        return f"- {self.id} · {self.label} · {self.toestand}" + (f" · argumenten: {args}" if args else "")


def aan(settings: Any, state: Any) -> bool:
    """Staat de ankerstap in deze beurt aan? De meetvlag van het verzoek gaat voor de straat."""
    vlag = state.get("ankerstap") or "straat"
    if vlag in ("aan", "uit"):
        return vlag == "aan"
    return bool(getattr(settings, "ankerstap", False))


# --- bepalingen en regelingen -----------------------------------------------------------------------------------------

_NAMEN: dict[tuple[str, ...], tuple[wv.Namen, dict[str, str]]] = {}


def reset_cache() -> None:
    """Leeg de namen van dit proces (voor tests; `procestoestand`)."""
    _NAMEN.clear()


procestoestand.registreer(__name__, reset_cache)


def _namen(graph: Any) -> tuple[wv.Namen, dict[str, str]]:
    """De namen van de regelingen in de graaf (`wetsverwijzingen.Namen`) en hun citeertitels; per graafstand één keer."""
    from .overzicht import _regelingen

    regelingen = _regelingen(graph)
    sleutel = tuple(r["bwb_id"] for r in regelingen)
    if sleutel not in _NAMEN:
        _NAMEN.clear()
        _NAMEN[sleutel] = (
            wv.Namen(wv.Regeling(r["bwb_id"], r.get("citeertitel") or "",
                                 tuple(n for n in r["namen"] if n != r.get("citeertitel"))) for r in regelingen),
            {r["bwb_id"]: r.get("citeertitel") or r["bwb_id"] for r in regelingen})
    return _NAMEN[sleutel]


def _knopen(graph: Any, verwijzingen: list[wv.Wetsverwijzing]) -> wv.Knopen:
    return wv.Knopen.uit(r for query in wv.knoopstanden_query(wv.te_vragen(verwijzingen))
                         for r in parse_select(graph.sparql(query)))


def _plek(v: wv.Wetsverwijzing) -> str:
    return f"art. {v.artikel}" + (f" lid {v.lid}" if v.lid else "") if v.artikel else ""


def _buiten_label(v: wv.Wetsverwijzing, buiten: list[Any]) -> wv.Wetsverwijzing:
    """Een regeling zonder BWB-id die `buiten_graaf.genoemd` al opzocht: haar BWB-id."""
    if v.bwb_id or not v.naam:
        return v
    g = next((g for g in buiten if g.bwb_id and v.naam.casefold() in (g.naam.casefold(), g.titel.casefold())), None)
    if g is None:
        return v
    return wv.Wetsverwijzing(v.start, v.eind, v.soort, g.titel or v.naam, g.bwb_id, v.artikel, v.lid, v.afgeleid)


def bepalingen(vraag: str, graph: Any, *, buiten: list[Any] | None = None, live_aan: bool = False) -> list[Anker]:
    """De bepalingen en regelingen die de vraag noemt, met hun toestand in de graaf."""
    namen, titels = _namen(graph)
    verwijzingen = [_buiten_label(v, buiten or []) for v in wv.herken(vraag, namen)]
    verwijzingen = [v for v in verwijzingen if v.bwb_id]
    knopen = _knopen(graph, verwijzingen)
    uit: list[Anker] = []
    for v in verwijzingen:
        status, bron, _ = wv.toestand(v, frozenset(titels), knopen)
        if status in (wv.ONBEKEND, wv.AFGELEID):
            continue
        naam = titels.get(v.bwb_id) or v.naam or v.bwb_id
        zin = TOESTAND_ZIN[status]
        if status == wv.BUITEN_GRAAF and live_aan:
            zin += "; lees de tekst bij overheid.nl (wetgeving buiten de kennisgraaf)"
        if status == wv.NIET_IN_REGELING:
            bron = v.artikel_iri
        label = f"{_plek(v)} {naam}".strip()
        argumenten = {"bwb_id": v.bwb_id, **({"artikel": v.artikel} if v.artikel else {}),
                      **({"lid": v.lid} if v.artikel and v.lid else {})}
        uit.append(Anker(bron or v.bron_iri or f"urn:bwb:{v.bwb_id}", label,
                         "regeling" if v.soort == wv.REGELING else "bepaling", zin, argumenten))
    return uit


# --- het gepubliceerde beleid bij een bepaling -------------------------------------------------------------------------

def beleid(ankers: list[Anker], graph: Any) -> list[Anker]:
    """De bepalingen van gepubliceerd beleid (beleidsregels, circulaires) die naar een geankerde bepaling verwijzen, elk
    met de leesaanroep (`omgeving.lezen_van`): de volgende stap is één aanroep, niet zoeken (hermeting spoor X, BK-05:
    Lex las art. 25 Iw en schreef dat de Leidraad "apart kan worden opgezocht"). Alleen bij een bepaling in de graaf; per
    anker hoogstens `MAX_BELEID`, één per bepaling van het beleid."""
    from .tools.omgeving import lezen_van

    uit: list[Anker] = []
    for a in ankers:
        args = a.argumenten or {}
        if a.soort != "bepaling" or a.toestand != TOESTAND_ZIN[wv.IN_GRAAF] or not args.get("artikel"):
            continue
        rijen = parse_select(graph.sparql(queries.verwezen_door_per_rang(
            args["bwb_id"], args["artikel"], args.get("lid"), beleid=True, limit=50)))
        gezien: set[str] = set()
        for r in rijen:
            bwb = queries._BWB_UIT_IRI.match(r.get("bron", ""))
            lezen = lezen_van(bwb.group(1) if bwb else "", r.get("bepalingNummer", ""), r.get("bepalingSoort", ""))
            if lezen is None or (sleutel := f"{lezen['tool']}:{lezen['args']}") in gezien:
                continue
            gezien.add(sleutel)
            soort = "artikel " if lezen["tool"] == "get_artikel" else ""
            naam = r.get("citeertitel") or lezen["args"]["bwb_id"]
            uit.append(Anker(r["bron"], f"{naam}, {soort}{r['bepalingNummer']} (verwijst naar {a.label})", "beleidsregel",
                             f"gepubliceerd beleid; lees met {lezen['tool']}", dict(lezen["args"])))
            if len(gezien) >= MAX_BELEID:
                break
    return uit[:MAX_BELEID_TOTAAL]


# --- kandidaten bij een omschreven bepaling ----------------------------------------------------------------------------

#: "het artikel over …", "de bepaling inzake …", "het boeteartikel", "het verzuim- en vergrijpboeteartikel": een lidwoord
#: of aanwijzend woord, een woord vóór (`kop`, een samenstelling) en na (`over`, tot de genoemde regeling). Niet met een
#: nummer erachter: dat is een genoemd artikel, en dat herkent `wetsverwijzingen` al.
_OMSCHRIJVING = re.compile(
    r"\b(?:het|de|dat|dit|die|een)\s+(?P<kop>(?:[a-zà-ÿ]+-\s+en\s+)?[a-zà-ÿ-]*?)(?:artikel|bepaling)(?:en)?\b"
    r"(?!\s*\d)(?:\s+(?:over|inzake|betreffende|omtrent|met betrekking tot)\s+(?P<over>[^,;?.!]*))?", re.IGNORECASE)
#: Wat tussen de omschrijving en de naam van de regeling staat en zelf geen onderwerp is.
_TUSSEN = re.compile(r"\s+(?:in|van|uit|volgens|onder)(?:\s+(?:de|het))?\s*$", re.IGNORECASE)
#: Een afkorting op de vaste plek ná een omschrijving ("het boeteartikel in de AWR"). Los telt een afkorting in
#: `wetsverwijzingen` niet als regeling (te veel ruis in een document); hier staat ze waar een regeling hoort.
_AFKORTING_NA = re.compile(r"\b(?:in|van|uit|volgens|onder)\s+(?:de|het)\s+(?P<afk>[A-Za-z][\w-]{1,15})\b")
#: Het einde van de zin of het zinsdeel van een omschrijving.
_EINDE = re.compile(r"[,;?.!]")


def _regeling_bij(vraag: str, m: re.Match[str], regelingen: list[wv.Wetsverwijzing],
                  namen: wv.Namen) -> tuple[str, int] | None:
    """De regeling waarin een omschrijving de bepaling zoekt: de eerste regeling bij naam in hetzelfde zinsdeel, of een
    afkorting van precies één regeling op de vaste plek erna. Met het BWB-id en waar de naam begint."""
    einde = (e.start() if (e := _EINDE.search(vraag, m.end("kop"))) else len(vraag))
    for v in regelingen:
        if m.start() <= v.start < einde:
            return v.bwb_id, v.start
    if (a := _AFKORTING_NA.search(vraag, m.end("kop"), einde)) and len(bwb := namen.afkortingen.get(a["afk"], ())) == 1:
        return next(iter(bwb)), a.start()
    return None


def omschrijving(m: re.Match[str], start: int) -> str:
    """De omschrijving van een bepaling uit een treffer van `_OMSCHRIJVING`: het woord vóór "artikel" en wat erna komt,
    tot de naam van de regeling op `start`."""
    kop = (m.group("kop") or "").rstrip("-")
    over = m.group("over") or ""
    if m.start("over") >= 0:
        over = over[:max(0, start - m.start("over"))]
    return " ".join(" ".join((kop, _TUSSEN.sub("", over))).split())


def _kandidaat(r: dict[str, str], naam: str, onderwerp: str) -> Anker:
    soort = "art." if ":artikel:" in r["bepaling"] else "bepaling"
    label = f"{soort} {r.get('nummer') or r['bepaling'].rsplit(':', 1)[-1]} {naam}"
    if titel := r.get("titel"):
        label += f" ({titel if len(titel) <= MAX_OPSCHRIFT else titel[:MAX_OPSCHRIFT].rsplit(' ', 1)[0] + ' …'})"
    return Anker(r["bepaling"], label, "kandidaat", f"kandidaat voor '{onderwerp}' ({r.get('treffers') or '?'} treffers)")


def _zoek_kandidaten(graph: Any, onderwerp: str, bwb_id: str, naam: str) -> list[Anker]:
    """Eerst met alle woorden, en zijn dat er te weinig, aangevuld met één woord."""
    from .graph import queries

    uit: dict[str, Anker] = {}
    for alle in (True, False):
        for r in parse_select(graph.sparql(queries.bepalingen_in_regeling(onderwerp, bwb_id, alle=alle,
                                                                        limit=MAX_KANDIDATEN))):
            if r.get("bepaling") and len(uit) < MAX_KANDIDATEN:
                uit.setdefault(r["bepaling"], _kandidaat(r, naam, onderwerp))
        if len(uit) >= MAX_KANDIDATEN:
            break
    return list(uit.values())


def kandidaten(vraag: str, graph: Any) -> list[Anker]:
    """De bepalingen die het best passen bij een omschreven bepaling in een genoemde regeling (zie de moduletekst). Een
    regeling waaruit de vraag ook een artikel bij nummer noemt, krijgt geen kandidaten."""
    from .graph import queries

    namen, titels = _namen(graph)
    verwijzingen = [v for v in wv.herken(vraag, namen) if v.bwb_id]
    met_artikel = {v.bwb_id for v in verwijzingen if v.artikel}
    regelingen = [v for v in verwijzingen if v.soort == wv.REGELING]
    uit: dict[str, Anker] = {}
    for m in _OMSCHRIJVING.finditer(vraag):
        gevonden = _regeling_bij(vraag, m, regelingen, namen)
        if gevonden is None or gevonden[0] in met_artikel or gevonden[0] not in titels:
            continue
        onderwerp = omschrijving(m, gevonden[1])
        if queries.onderwerpwoorden(onderwerp):
            for k in _zoek_kandidaten(graph, onderwerp, gevonden[0], titels[gevonden[0]]):
                uit.setdefault(k.id, k)
    return list(uit.values())[:MAX_KANDIDATEN]


# --- stukken naast de wet -----------------------------------------------------------------------------------------------

_CONNECTOR_VAN = {c.brontype: naam for naam, c in CONNECTORS.items()}


def stukken(vraag: str, bronstand: dict[str, Any] | None) -> list[Anker]:
    """Een ECLI, een kenmerk, een Kamerstuk of een bekendmaking bij zijn id, met de stand van zijn connector."""
    uit: list[Anker] = []
    for vp in externe_verwijzingen(vraag):
        if vp.brontype in ("document", "wettekst_live", "eu") or vp.brontype not in _CONNECTOR_VAN:
            continue
        connector = _CONNECTOR_VAN[vp.brontype]
        stand = (bronstand or {}).get(connector) or {}
        zin = ("nog niet gelezen" if stand.get("aan") else
               f"de bron {CONNECTORS[connector].label} staat in deze beurt niet aan")
        uit.append(Anker(vp.id, vp.label, vp.brontype, zin))
    return uit


# --- begrippen uit het werkgebied ---------------------------------------------------------------------------------------

_WA = "urn:wa-ns:"
_GRAAF = "urn:wa:graph:werkgebied:"
#: Naam of alternatieve term, als tekst (`een_van_predicaten`): zonder één alternatieve term in de graaf weigerde de
#: GraphDB-MCP een UNION met skos:altLabel, en vond de ankerstap geen begrip (acceptatie, 10 dec 2026).
NAAM_OF_TERM = ("http://www.w3.org/2004/02/skos/core#prefLabel", "http://www.w3.org/2004/02/skos/core#altLabel")


def _q_begrippen(werkgebied_id: str, vraag: str) -> str:
    """De begrippen van het werkgebied (en de generieke) waarvan de naam of een term in de vraag staat. De graaf filtert
    al op de vraag (de term staat, zonder hoofdletters, in de vraag): een ruimere voorselectie dan `term_vindplaats`,
    die daarna beslist. Zonder dat filter las `LIMIT` zonder volgorde een willekeurige deelverzameling, en viel een
    genoemd begrip in een groot werkgebied stil weg (review dec 2026, GT11)."""
    return f"""PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?c ?naam ?term ?status WHERE {{
  GRAPH ?g {{
    ?c a skos:Concept ; skos:inScheme ?k ; skos:prefLabel ?naam ; <{_WA}status> ?status .
    ?k <{_WA}werkgebiedId> ?wid .
    {een_van_predicaten("?c", "?term", NAAM_OF_TERM)}
  }}
  FILTER(STRSTARTS(STR(?g), {_lit(_GRAAF)}) && ?wid IN ({_lit(werkgebied_id)}, "generiek"))
  FILTER(CONTAINS(LCASE({_lit(vraag)}), LCASE(STR(?term))))
}} ORDER BY ?c ?term LIMIT {MAX_BEGRIPPEN}"""


def begrippen(vraag: str, graph: Any, werkgebied_id: str) -> list[Anker]:
    """De begrippen van het werkgebied (en de generieke) waarvan de vraag de naam of een alternatieve term noemt. Een
    vervangen begrip alleen als er geen ander begrip met die term is."""
    if not werkgebied_id:
        return []
    gevonden: dict[str, tuple[str, str]] = {}
    rijen = parse_select(graph.sparql(_q_begrippen(werkgebied_id, vraag)))
    if len(rijen) >= MAX_BEGRIPPEN:
        logger.warning("begrippen begrensd", extra={"categorie": "functioneel", "werkgebied_id": werkgebied_id,
                                                    "grens": MAX_BEGRIPPEN})
    for r in rijen:
        term = (r.get("term") or "").strip()
        if len(term) >= MIN_NAAM and r.get("c") and term_vindplaats(term, vraag):
            gevonden[r["c"]] = (r.get("naam") or term, r.get("status") or "")
    if any(s != "vervangen" for _, s in gevonden.values()):
        gevonden = {c: v for c, v in gevonden.items() if v[1] != "vervangen"}
    return [Anker(c, f"begrip '{naam}'", "begrip", f"begrip uit het werkgebied, {status or 'status onbekend'}")
            for c, (naam, status) in sorted(gevonden.items(), key=lambda p: p[1][0])]


# --- bijlagen ---------------------------------------------------------------------------------------------------------

_EXTENSIE = re.compile(r"\.[A-Za-z0-9]{2,5}$")


def bijlagen(vraag: str, bijlagen_van_beurt: list[dict[str, Any]] | None) -> list[Anker]:
    """Een bijlage van het gesprek die de vraag bij haar titel of bestandsnaam noemt (zonder extensie, zonder
    hoofdletters)."""
    tekst = " ".join(vraag.casefold().split())
    uit: list[Anker] = []
    for d in bijlagen_van_beurt or []:
        namen = {" ".join(str(n).casefold().split()) for n in (d.get("titel"), d.get("bestandsnaam")) if n}
        namen |= {_EXTENSIE.sub("", n) for n in namen}
        if d.get("id") and any(len(n) >= MIN_NAAM and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", tekst) for n in namen):
            status = "te lezen" if d.get("status") == "klaar" else f"nog niet te lezen, status {d.get('status')}"
            naam = d.get("titel") or d.get("bestandsnaam") or d["id"]
            uit.append(Anker(f"doc:{d['id']}", f'bijlage "{str(naam)[:80]}"', "bijlage", status))
    return uit


# --- samen ------------------------------------------------------------------------------------------------------------

_REGELING_IRI = re.compile(r"urn:bwb:BWB[RV]\d+(?=:|$)")

def herken(vraag: str, graph: Any, *, bronstand: dict[str, Any] | None = None, werkgebied_id: str = "",
           bijlagen_van_beurt: list[dict[str, Any]] | None = None, buiten: list[Any] | None = None,
           live_aan: bool = False) -> list[Anker]:
    """Alle ankers van de vraag, in de volgorde bepalingen, stukken, begrippen, bijlagen; ontdubbeld en begrensd. Een
    regeling als geheel valt weg als er ook een bepaling uit die regeling is. Elk deel faalt los: een storing kost alleen
    dat deel."""
    delen: list[Anker] = []
    for naam, stap in (("bepalingen", lambda: bepalingen(vraag, graph, buiten=buiten, live_aan=live_aan)),
                       ("kandidaten", lambda: kandidaten(vraag, graph)),
                       ("stukken", lambda: stukken(vraag, bronstand)),
                       ("begrippen", lambda: begrippen(vraag, graph, werkgebied_id)),
                       ("bijlagen", lambda: bijlagen(vraag, bijlagen_van_beurt))):
        try:
            delen += stap()
        except Exception:  # noqa: BLE001 – het anker is een hulp, geen voorwaarde
            logger.warning("anker niet herkend", extra={"categorie": "technisch", "deel": naam}, exc_info=True)
    try:
        delen += beleid([a for a in delen if a.soort == "bepaling"], graph)
    except Exception:  # noqa: BLE001 – het anker is een hulp, geen voorwaarde
        logger.warning("anker niet herkend", extra={"categorie": "technisch", "deel": "beleid"}, exc_info=True)
    # De regeling van een bepaling: het BWB-deel van haar IRI, ook bij een wet-lokale `:id:`-IRI (review dec 2026, GT13).
    regelingen_met_bepaling = {m.group(0) for a in delen if a.soort == "bepaling" and (m := _REGELING_IRI.match(a.id))}
    uit: dict[str, Anker] = {}
    for a in delen:
        if a.soort == "regeling" and a.id in regelingen_met_bepaling:
            continue
        uit.setdefault(a.id, a)
    ankers = [a for a in uit.values() if a.soort not in ("kandidaat", "beleidsregel")][:MAX_ANKERS]
    return (ankers + [a for a in uit.values() if a.soort == "kandidaat"][:MAX_KANDIDATEN]
            + [a for a in uit.values() if a.soort == "beleidsregel"][:MAX_BELEID_TOTAAL])


def blok(ankers: list[dict[str, Any]] | None) -> str:
    """Het blok in de beurtcontext; leeg zonder anker (dan is het verzoek byte-gelijk)."""
    if not ankers:
        return ""
    gewoon = [Anker(**a).regel() for a in ankers if a["soort"] not in ("kandidaat", "beleidsregel")]
    kandidaat = [Anker(**a).regel() for a in ankers if a["soort"] == "kandidaat"]
    beleid_ = [Anker(**a).regel() for a in ankers if a["soort"] == "beleidsregel"]
    return ((KOP + "\n" + "\n".join(gewoon)) + ((KANDIDATEN_KOP + "\n" + "\n".join(kandidaat)) if kandidaat else "")
            + ((BELEID_KOP + "\n" + "\n".join(beleid_)) if beleid_ else ""))


def als_state(ankers: list[Anker]) -> list[dict[str, Any]]:
    return [asdict(a) for a in ankers]
