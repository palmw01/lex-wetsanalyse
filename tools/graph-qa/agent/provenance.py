"""
Bron-provenance uit de tool-executietrace.

Kern van de juridische betrouwbaarheid: bronnen komen uit wat de graaf
daadwerkelijk terugstuurde, NIET uit de prozatekst van het model. Zo passeert een
gehallucineerde citatie niet als "bron", en gaat een echte vindplaats niet verloren
als het model de IRI parafraseert zonder hem uit te typen.

De citatie-herkenning (`iter_refs`) wordt gedeeld met `agent/grounding.py`, dat
dezelfde patronen op de antwoordtekst toepast om niet-onderbouwde verwijzingen te
markeren. We herkennen:
  - document-IRI's in de eigen graafruimte  (zie `agent/namespace.py`)
  - jci-vindplaatsstrings                    (jci1.3:c:BWBR....)
  - kale BWB-id's                            (BWBR\\d+), alleen als losse bron
  - externe identifiers (ADR-013)            kst-/stb-/stcrt-…, ECLI, CELEX, ELI (`bronmodel.extern`)
De vocabulaire-namespace (`ONTOLOGIE`) valt er bewust buiten:
dat zijn predicaten, geen vindplaatsen.
"""
from __future__ import annotations

import json
import re
from typing import Any
from collections.abc import Iterable, Iterator

from bronmodel.connectors import CONNECTORS
from bronmodel.extern import ExterneVindplaats, externe_verwijzingen, externe_vindplaats
from bronmodel.vindplaats import bepaling_label, vindplaats

from .models import Source
from .resultaat import is_contract, is_fout, is_foutresultaat, voorproef_iris, waarden
from .namespace import BASIS, vindplaats_patroon
from .tools.begrip_tools import AFGELEIDE_TOOL_NAMEN
from .tools.document_tools import DOCUMENT_TOOL_NAMEN

# Backslash uitgesloten uit de char-class zodat een naijlende escape (bv. "...g=2026-07-01\\")
# niet mee in de IRI/jci wordt gezogen; een backtick of sterretje ook niet: het model zet een IRI in
# Markdown (`` `urn:bwb:…` ``, **…**), en dan stond er "urn:bwb:BWBR0004770:artikel:9`" als vindplaats.
_IRI_RE = re.compile(vindplaats_patroon())
_JCI_RE = re.compile(r"jci[\d.]+:c:BWBR\d+[^\s\"'<>)\]}\\`*]*")
_BWB_RE = re.compile(r"\bBWBR\d+\b")
# De JAS-annotatielagen (`urn:jas:…`, door de api in de graaf gezet) dragen het BWB-id in hun IRI:
# `urn:jas:annotatie:BWBR0004770:artikel:9:e1`. Een annotatie is afgeleide duiding, geen vindplaats –
# telde dat id als losse bron, dan leek een annotatie de wettekst te onderbouwen terwijl er geen
# wettekst was opgehaald. Die IRI's worden daarom weggelaten vóór het zoeken.
_AFGELEID_RE = re.compile(r"urn:jas[:\-][^\s\"'<>)\]}\\`*]*")


#: De tools van een connector die wettekst buiten de kennisgraaf leest (`wettekst_live`). Hun rijen dragen BWB-id's en
#: jci's van een toestand die niet in de graaf staat; telde `iter_refs` die, dan stond er een graafbron in de lijst die de
#: werkplek uit de graaf opent (en daar niet vindt). Van zo'n tool telt alleen het gelezen stuk, onder zijn eigen id.
LIVE_WETTEKST_TOOLS: frozenset[str] = frozenset(
    t for c in CONNECTORS.values() if c.brontype == "wettekst_live" for t in c.tools)


def _gelezen_live(text: str) -> ExterneVindplaats | None:
    stuk = (is_contract(text) or {}).get("stuk")
    vp = externe_vindplaats(str(stuk.get("id") or "")) if isinstance(stuk, dict) else None
    return vp if vp is not None and vp.brontype == "wettekst_live" else None


def _clean(uri: str) -> str:
    return uri.rstrip(".,;\\")


def first_bwb(text: str) -> str | None:
    """Eerste BWB-id in een tekst/citatie, of None."""
    m = _BWB_RE.search(text)
    return m.group(0) if m else None


def iter_refs(text: str) -> Iterator[tuple[str, str | None, str | None]]:
    """Yield (uri, iri, jci) voor elke vindplaats-verwijzing in de tekst (ontdubbeld).

    Een kale BWB-id levert alleen een verwijzing op als hij niet al binnen een
    gevonden IRI/jci valt.
    """
    seen: set[str] = set()
    text = _AFGELEID_RE.sub(" ", text)

    def emit(uri: str, *, iri: str | None = None, jci: str | None = None):
        uri = _clean(uri)
        if uri and uri not in seen:
            seen.add(uri)
            return (uri, iri, jci)
        return None

    for m in _IRI_RE.finditer(text):
        # De kale naamruimte ("de wet staat alleen onder urn:bwb:.") wijst niets aan.
        if _clean(m.group(0)) == BASIS:
            continue
        r = emit(m.group(0), iri=_clean(m.group(0)))
        if r:
            yield r
    for m in _JCI_RE.finditer(text):
        r = emit(m.group(0), jci=_clean(m.group(0)))
        if r:
            yield r
    for m in _BWB_RE.finditer(text):
        bwb = m.group(0)
        if any(bwb in u for u in seen):
            continue
        r = emit(bwb)
        if r:
            yield r
    # Een externe bron (een Kamerstuk, een uitspraak, EU-recht) staat onder zijn canonieke id.
    for ext in externe_verwijzingen(text):
        r = emit(ext.id)
        if r:
            yield r


def citations_in(text: str) -> list[str]:
    """Platte lijst van vindplaats-verwijzingen in de tekst (voor grounding)."""
    return [uri for uri, _, _ in iter_refs(text)]


def _labels(text: str) -> dict[str, str]:
    """IRI → label uit de rijen van een contractresultaat. Een wet-lokale `id:`-node (een divisie van de
    Leidraad) heeft geen label in zijn IRI, maar de tool die hem vond wél: zonder dit stond hij in de
    bronnenlijst als `urn:bwb:BWBR0024096:id:…divisie26.5`."""
    # Ook een fout kan een stuk dragen (`alleen_pdf`, een buitenlandse ECLI): dat label hoort mee, anders stond het stuk
    # met zijn kale id in de bronnenlijst ("kst-1278484", meting Kamerstukken ronde 3, K12).
    data = is_contract(text) or is_foutresultaat(text)
    uit: dict[str, str] = {}
    # Het gelezen stuk van een leestool draagt het label van de bron zelf ("Stb. 2010, 185 (herdruk)"); het label uit het
    # id kent alleen "versie n1" (meting bekendmakingen B12).
    stuk = (data or {}).get("stuk")
    if isinstance(stuk, dict) and isinstance(stuk.get("id"), str) and isinstance(stuk.get("label"), str) and stuk["label"]:
        uit[stuk["id"]] = stuk["label"]
    # De rijen, en de bepaling zelf bovenaan een leesresultaat (`get_bepaling`: `bepaling`, `get_artikel`: `artikel`).
    # Zonder label telt het nummer, zoals het denkproces de bepaling noemt ("artikel 14.4.5"): een subdivisie van de
    # Leidraad stond anders met haar kale IRI in de bronnenlijst (acceptatie 19 nov 2026, derdenbeslag).
    kop = [v for k, v in (data or {}).items() if k in ("bepaling", "artikel", "lid") and isinstance(v, dict)]
    for rij in [*kop, *((data or {}).get("resultaten") or [])]:
        if not isinstance(rij, dict):
            continue
        label = rij.get("label") if isinstance(rij.get("label"), str) and rij["label"] else ""
        nummer = n.strip() if isinstance(n := rij.get("nummer"), str) else ""
        if nummer and (not label or label.strip() == nummer):  # een divisie heet in de graaf vaak alleen "14.4.1"
            label = f"artikel {nummer}"
        if label:
            for veld in ("node", "iri", "id", "sub"):
                if isinstance(rij.get(veld), str):
                    uit.setdefault(rij[veld], label)
    return uit


def _met_titel(label: str, uit_tool: str) -> str:
    """"Hoofdstuk II" + "Hoofdstuk II – Invordering in eerste aanleg" → het label mét titel.

    Een structuurdeel heet in de vindplaats alleen naar zijn nummer; het antwoord noemt het juist naar
    zijn titel. Met de titel erbij is de bronnenlijst leesbaar en herkent de werkplek het deel in de
    tekst (de 3D-knop opent zo de hoofdstukken die het antwoord noemt). Alleen als het toollabel
    hetzelfde deel aanduidt als het laatste segment van de vindplaats."""
    kop, streep, titel = uit_tool.partition(" – ")
    laatste = label.rsplit(", ", 1)[-1]
    if streep and titel and " – " not in label and kop.strip().lower() == laatste.strip().lower():
        return f"{label} – {titel.strip()}"
    return label


#: De tools die regelingen opsommen in plaats van bepalingen te zoeken.
REGELINGTOOLS = frozenset({"list_regelingen", "zoek_regelingen"})


def alleen_genoemde_regelingen(sources: list[Any], tekst: str) -> list[Any]:
    """Een regeling uit een overzicht of een zoekresultaat is alleen een bron als het antwoord haar noemt, bij naam,
    afkorting of BWB-id. Twee gevallen, één regel:

    - een regeling uit een tool die regelingen opsomt (`REGELINGTOOLS`; wetgeving_live ronde 5, I20: de zeven regelingen
      van `list_regelingen` bij een antwoord over een andere wet). "Welke regelingen zitten erin?" noemt ze, en daar
      blijven ze staan;
    - een regeling die alleen bij een treffer van een zoektool stond (het BWB-id naast een gevonden bepaling): dezelfde
      regel. Zonder genoemd te zijn is ze geen bron (wetgeving_live ronde 2, I03/I20); genoemd wel (ADR-016 ronde 3, K10:
      een juist antwoord over de Leidraad met een lege bronnenlijst);
    - een bepaling die alleen een zoektool vond (`_zoektools`), uit een regeling die de beurt verder niet las (Staatsblad
      ronde 5, I04: acht Awb-bepalingen uit één `semantic_search` bij een arrest uit 1959). Noemt het antwoord het
      artikel zelf ("artikel 9"), dan blijft ze ook staan.

    Na `met_regelingnamen`: dan draagt de bron haar naam en afkortingen."""
    laag = (tekst or "").lower()
    zoek = _zoektools()
    gelezen = {getattr(s, "bwb_id", "") for s in sources if getattr(s, "origin_tool", "") not in zoek | REGELINGTOOLS}

    def genoemd(naam: str) -> bool:
        return _noemt(laag, naam)

    def regeling_genoemd(s: Any) -> bool:
        return noemt_regeling(laag, s)

    def weg(s: Any) -> bool:
        tool, soort = getattr(s, "origin_tool", ""), getattr(s, "soort", "")
        if (tool in REGELINGTOOLS or tool in zoek) and soort == "regeling":
            return not (regeling_genoemd(s) or genoemd(s.label or ""))
        if tool in zoek and soort and soort != "regeling" and s.bwb_id and s.bwb_id not in gelezen:
            artikel = re.match(r"(?:Artikel|Bepaling|Divisie)\s+([\w:.]+)", s.label or "")
            return not (regeling_genoemd(s) or (artikel and genoemd(f"artikel {artikel.group(1)}")))
        return False

    return [s for s in sources if not weg(s)]


def _noemt(laag: str, naam: str) -> bool:
    return bool(naam) and re.search(rf"(?<!\w){re.escape(naam.lower())}(?!\w)", laag) is not None


def noemt_regeling(tekst: str, s: Any) -> bool:
    """Noemt de tekst de regeling van deze bron, bij naam, afkorting of BWB-id? Na `met_regelingnamen`: dan draagt de bron
    haar naam en afkortingen. Eén regel voor het cureren (`grounding.curate_sources`) en `alleen_genoemde_regelingen`."""
    laag = (tekst or "").lower()
    return any(_noemt(laag, n) for n in (getattr(s, "regeling", "") or "", getattr(s, "bwb_id", "") or "",
                                          *(getattr(s, "afkortingen", None) or [])))


def _zoektools() -> frozenset[str]:
    """De tools die zoeken in plaats van lezen, uit het register van wat Lex raadpleegt (`spoorbronnen`)."""
    from .spoorbronnen import bronnen

    # Een tool die regelingen opsomt, levert juist regelingen als antwoord ("welke regelingen zitten er in de
    # kennisgraaf?"): die regelingen zijn de bron.
    return frozenset(t for b in bronnen() for t in b.zoektools) - REGELINGTOOLS


#: De tool die per drager van een afleidingsregel de bronnode noemt (`regel_tools.compact_regel`).
REGEL_LEESTOOL = "get_regel"


def _regelpassages(text: str) -> list[dict[str, Any]]:
    """De passages van een gelezen regel (ADR-021 bijlage A) met een bronnode: wat de regel draagt, staat letterlijk in die bepaling (de ankers
    van de markering zijn getoetst). Ze komen in de bronnenlijst met hun vindplaats, ook een Leidraad-divisie zonder jci
    (herhaalmeting na #1796: LI 9.1 en 9.5 geciteerd, niet in de bronnen). Het resultaat van de regel zelf blijft afgeleide
    duiding: het is nooit grounding."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    return [d for d in (data.get("passages") or []) if isinstance(d, dict) and d.get("bron_iri")] \
        if isinstance(data, dict) else []


#: Het brontype van een afleidingsregel als bron: een analyse-uitkomst uit de api, geen wettekst.
REGEL_BRONTYPE = "regel"


def regel_bronnen(entries: Iterable[tuple[str, str]], answer_text: str, getoond: Iterable[str] = ()) -> list[Source]:
    """De afleidingsregels waarop een antwoord rust, als bron (laatste meting na #1797: V2 had geen bronnen). Een regel
    staat erin als het antwoord haar toont (het blok `regels`, `getoond`) of haar bij naam of id noemt. De bron is de
    regelkaart (`link`, een pad in de werkplek); de wettekst waarop ze rust, staat er via haar dragers al bij
    (`_regelpassages`)."""
    from .sjablonen.regels import regels_in_trace
    regels = regels_in_trace(list(entries))
    laag, getoond = (answer_text or "").casefold(), set(getoond)
    uit = []
    for rid, r in regels.items():
        if rid in getoond or rid in (answer_text or "") or (r.naam and r.naam.casefold() in laag):
            pad = f"/werkgebieden/{r.werkgebied_id}/regels/{rid}" if r.werkgebied_id else None
            uit.append(Source(label=f"{r.naam or r.uitvoer or rid} ({r.status})" if r.status else (r.naam or rid),
                              uri=f"urn:wa:regel:{rid}", origin_tool="get_regel" if r.gelezen else "search_regels",
                              brontype=REGEL_BRONTYPE, link=pad))
    return uit


#: Het brontype van een eigen document (`bronmodel.extern`): data van de gebruiker, nooit wettekst.
DOCUMENT_BRONTYPE = "document"


def document_bronnen(tool: str, text: str) -> list[Source]:
    """De pagina's of blokken die een documenttool opleverde, elk als bron: label "<titel>, p. <n>" of "<titel>, blok
    <n>", `uri` de vindplaats `doc:<id>:p<n>` of `doc:<id>:b<n>`, zonder publieke link (de werkplek opent het document in haar eigen paneel)."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, dict) or data.get("status") != "ok":
        return []
    document = data.get("document") or {}
    titel = str(document.get("label") or "")
    uit = []
    for r in data.get("resultaten") or []:
        if not isinstance(r, dict) or not (ext := externe_vindplaats(str(r.get("vindplaats") or ""))) \
                or ext.brontype != DOCUMENT_BRONTYPE or not (r.get("pagina") or r.get("blok")):
            continue
        naam = str(r.get("titel") or titel or ext.label)
        plek = f"blok {r['blok']}" if r.get("blok") else f"p. {r['pagina']}"
        # Een stuk uit de kennisbank (5f): versie in het label ("versie en datum staan altijd in beeld", spoor E).
        kennis = r if r.get("kennisbank") else document.get("kennisbank")
        versie = kennis.get("versie") if isinstance(kennis, dict) else None
        uit.append(Source(label=f"{naam}{f' (versie {versie})' if versie else ''}, {plek}", uri=ext.id, origin_tool=tool,
                          brontype=DOCUMENT_BRONTYPE, kennisbank=True if kennis else None))
    return uit


def _bijzondere_bronnen(tool: str, text: str) -> list[Source] | None:
    """De bronnen van een resultaat dat niet via `iter_refs` gaat, elk onder zijn `uri`: de dragers van een gelezen regel,
    de pagina's van een eigen document en het gelezen stuk van wettekst buiten de graaf. Een lege lijst: dit resultaat
    levert geen bron. None: het gewone pad."""
    # Een foutresultaat zonder stuk is geen bron: zijn voorbeeld ({"bwb_id": "BWBR0004770", …}) zette de Invorderingswet in de
    # bronnenlijst bij een ECLI die niet bestaat (meting Rechtspraak R14, 11 nov 2026).
    if tool == REGEL_LEESTOOL and text and not is_fout(text):
        uit = []
        for d in _regelpassages(text):
            vp = vindplaats(d["bron_iri"])
            sleutel = vp.bron_iri if vp else d["bron_iri"]
            uit.append(Source(label=bepaling_label(sleutel, d.get("vindplaats") or "") or sleutel, uri=sleutel,
                              jci=d.get("jci") or None, origin_tool=tool, bron_iri=vp.bron_iri if vp else None,
                              bwb_id=vp.bwb_id if vp else None, soort=vp.soort if vp else None))
        return uit
    if not text or tool in AFGELEIDE_TOOL_NAMEN or (is_fout(text) and '"stuk"' not in text):
        return []
    if tool in DOCUMENT_TOOL_NAMEN:
        # Een eigen document (ADR-019 D4): per pagina één bron, onder `doc:<id>:p<n>`. Nooit via `iter_refs`: een BWB-id
        # of jci dat het document noemt, is niet opgehaald en geen bron.
        return document_bronnen(tool, text)
    if tool in LIVE_WETTEKST_TOOLS:
        if (ext := _gelezen_live(text)) is None:
            return []
        return [Source(label=_labels(text).get(ext.id) or ext.label, uri=ext.id, origin_tool=tool,
                       brontype=ext.brontype, link=ext.uri or None)]
    return None


def collect_sources(entries: Iterable[tuple[str, str]]) -> list[Source]:
    """Bouw een ontdubbelde bronnenlijst uit (tool_naam, resultaat_tekst)-paren.

    Ontdubbeld op de bronnode (`bronmodel.vindplaats`), niet op de string: een zoektool levert per
    treffer de graaf-IRI én de jci, en die waren twee bronnen met elk hun eigen label. Nu één, met
    `uri` = de graaf-IRI, beide vormen in `iri`/`jci` en een leesbaar label. Een verwijzing zonder
    vindplaats blijft zoals hij was, als vangnet.
    """
    sources: list[Source] = []
    per_node: dict[str, Source] = {}

    for tool, text in entries:
        if (bijzonder := _bijzondere_bronnen(tool, text)) is not None:
            for bron in bijzonder:
                if bron.uri not in per_node:
                    per_node[bron.uri] = bron
                    sources.append(bron)
            continue
        labels = _labels(text)
        # De rijen met alleen het begin van hun tekst: gevonden, niet gelezen (`resultaat.VOORPROEF`).
        voorproef = voorproef_iris(text)
        # De waarden van een contractresultaat (`resultaat.waarden`), niet zijn JSON-tekst.
        for uri, iri, jci in iter_refs(waarden(text)):
            if (ext := externe_vindplaats(uri)) is not None:
                if ext.id not in per_node:
                    bron = Source(label=labels.get(ext.id) or ext.label, uri=ext.id, origin_tool=tool,
                                  brontype=ext.brontype, link=ext.uri or None)
                    per_node[ext.id] = bron
                    sources.append(bron)
                continue
            vp = vindplaats(uri)
            # Een regeling die alleen in een zoekresultaat staat (het BWB-id bij een treffer), is niet gelezen. Ze gaat
            # mee met de zoektool als herkomst, en `alleen_genoemde_regelingen` houdt haar alleen als het antwoord haar
            # noemt: zo stonden de Awb, AWR en Awir niet meer in de lijst na alleen een zoekvraag (wetgeving_live ronde 2,
            # I03/I20), en ontbreekt de Leidraad niet bij "welke soort regeling is de Leidraad Invordering 2008?", waar
            # de soort uit een eigen query kwam die de regeling alleen in de vraag noemt (ADR-016 ronde 3, K10).
            sleutel = vp.bron_iri if vp else uri
            if (bestaand := per_node.get(sleutel)) is not None:
                bestaand.iri = bestaand.iri or iri
                bestaand.jci = bestaand.jci or jci
                # Later ook gelezen of opgesomd: dan is dat de herkomst, niet meer het zoekresultaat.
                if bestaand.origin_tool in _zoektools() and tool not in _zoektools():
                    bestaand.origin_tool = tool
                # Eerst alleen het begin, nu de bepaling zelf: dan is ze gelezen.
                if bestaand.voorproef and uri not in voorproef and sleutel not in voorproef:
                    bestaand.voorproef = None
                    bestaand.origin_tool = tool
                continue
            if vp is None:
                bron = Source(label=uri, uri=uri, iri=iri, jci=jci, origin_tool=tool)
            else:
                # Een regeling heeft geen label in de verwijzing (de naam komt in finalize); een
                # wet-lokale `id:`-node ook niet: die krijgt het label uit het toolresultaat, tenzij dat kaal is
                # ("Onderdeel –", "Onderdeel c."): dan de plek uit zijn knoop-id (`bepaling_label`), en alleen
                # zonder beide zijn IRI.
                label = vp.label or (vp.bwb_id if vp.soort == "regeling"
                                     else bepaling_label(vp.bron_iri, labels.get(vp.bron_iri) or labels.get(uri) or "")
                                     or vp.bron_iri)
                label = _met_titel(label, labels.get(vp.bron_iri) or labels.get(uri) or "")
                bron = Source(label=label, uri=vp.bron_iri, iri=iri, jci=jci,
                              origin_tool=tool, bron_iri=vp.bron_iri, bwb_id=vp.bwb_id, soort=vp.soort,
                              voorproef=True if (uri in voorproef or vp.bron_iri in voorproef) else None)
            per_node[sleutel] = bron
            sources.append(bron)

    return sources
