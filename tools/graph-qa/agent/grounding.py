"""
Grounding-/verificatie: controleert of het ANTWOORD herleidbaar is tot de tool-executietrace.

Deterministisch, geen extra LLM-call in het live pad. Twee controles naast elkaar:

1. **Vindplaatsen** – elke verwijzing (IRI/jci/BWB-id) in het antwoord moet in de trace voorkomen.
   Bewust op BWB-id-granulariteit: zo vangen we het echte falen (een verzonnen regeling die de graaf
   nooit teruggaf) zónder vals alarm op afwijkende jci-formattering of geparafraseerde IRI's.
2. **Citaten** – tekst die het antwoord tússen aanhalingstekens zet, moet letterlijk in de
   opgehaalde tekst staan. De agent belooft letterlijk te citeren en de annotatieketen dwingt dat af
   (`annotatie.komt_letterlijk_voor`); in het antwoordpad ontbrak diezelfde controle, terwijl een
   citaat met één woord verschil precies is waar een jurist op afgaat.

En een derde uitkomst naast gegrond/ongegrond: **onbepaald**. Een antwoord dat géén vindplaats en
géén citaat noemt, is niet "gegrond" – er valt niets te controleren. Dat als groen tellen is
schijnzekerheid, en juist die wil dit platform bestrijden.
"""
from __future__ import annotations

import logging
import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote

from .annotatie import _normaliseer, komt_letterlijk_voor
from .beweringen import beweringen as feiten_buiten, tellingen_uit
from .gelezen import (buiten_periode, gelezen_en_gevonden, gelezen_tekst, ongelezen_samengevat, steun_meldingen, zinnen_zonder_steun,
                      volledig_geclaimd, vraag_niet_in_stuk, zonder_citaten,
                      verwijzing_als_duiding, vreemd_schrift, zonder_steun)
from .hoeveelheden import uit_tabellen
from .models import Source
from bronmodel.connectors import CONNECTORS, leestools, van_id
from bronmodel.extern import doc_delen, externe_verwijzingen, externe_vindplaats

from .documenten import citaat_buiten_pagina, gelezen_documentpaginas, gelezen_pagina_ids, zonder_documenten

from .provenance import _BWB_RE, citations_in, first_bwb, noemt_regeling
from .resultaat import is_contract, waarden, waarden_lijst
from .tools.begrip_tools import AFGELEIDE_TOOL_NAMEN

#: Deze controle in de catalogus (ADR-014 §7, concept hook): deterministisch, op een vast moment, niet door het model
#: uit te zetten.
CONTROLE = {"naam": "brongetrouwheid", "label": "Controle op brongetrouwheid", "doel": ("Toetst na het antwoord of elke vindplaats uit de graaf kwam en elk citaat letterlijk in de opgehaalde tekst staat; bij een afwijking één correctieronde, daarna gaat het oordeel mee."),
            "moment": "na het antwoord, vóór uitgifte (verify_node; Stop-hook)", "tests": ('tools/graph-qa/tests/grounding/test_grounding.py',)}


logger = logging.getLogger(__name__)

# Citaten in de vormen die een model gebruikt: rechte, typografische en Nederlandse dubbele aanhalingstekens, ook
# gemengd. De ene tabel voor de herkenning én het herstel: een vorm die er maar op één plek bijkomt, wordt wel
# afgekeurd maar nooit meer hersteld. Enkele quotes blijven erbuiten – die staan in Nederlandse lopende tekst te vaak
# om iets anders (een aanhaling binnen een aanhaling, een apostrof) en zouden vals alarm geven.
_PAREN = (('"', '"'), ("“", "”"), ("„", "”"), ("„", '"'), ("„", "“"))


def _citaat_patroon() -> re.Pattern[str]:
    """Per openingsteken tot het eerste sluitteken, binnen één alinea en zonder lengtegrens: een lang citaat is juist
    het citaat waar een jurist op afgaat, en een lege regel betekent dat een los aanhalingsteken geen paar heeft."""
    delen = []
    for open_ in dict.fromkeys(o for o, _ in _PAREN):
        sluit = "".join(re.escape(d) for o, d in _PAREN if o == open_)
        delen.append(rf"{re.escape(open_)}((?:(?!\n[ \t]*\n)[^{sluit}]){{2,}})[{sluit}]")
    return re.compile("|".join(delen))


_CITAAT_RE = _citaat_patroon()

# Onder deze lengte controleren we niet. Een korte quote is meestal een begrip of een label
# ("belastingschuldige", "de ontvanger") en geen citaat van een passage; daar is de kans op een
# terechte afwijking (verbuiging, hoofdletter) groter dan de opbrengst van de controle.
_MIN_WOORDEN = 5


@dataclass
class GroundingReport:
    grounded: bool
    cited: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    # Tekst die het antwoord als citaat presenteert maar die niet letterlijk in de trace staat.
    niet_letterlijk: list[str] = field(default_factory=list)
    # Hoeveel passages er als citaat zijn nagelopen – geslaagd én mislukt. Zonder dit getal is niet te
    # melden wát er is gecontroleerd: een antwoord dat artikelen in gewone taal noemt ("artikel 2 lid
    # 1 onderdeel m") heeft nul vindplaatsen, en dan las de tijdlijn "0 verwijzingen onderbouwd" —
    # terwijl er twee citaten wél waren getoetst en klopten.
    citaten: int = 0
    # Wat niet is teruggevonden maar ook niet is afgekeurd (`_onbevestigd`). Telt niet in `grounded`: geen correctieronde.
    onbevestigd: list[str] = field(default_factory=list)
    # Feiten in de tekst (een datum, een nummer, een telling, een instantie) die het opgehaalde en de vraag niet noemen
    # (`beweringen`). Hier een signaal zoals `onbevestigd`; `verify_node` vraagt er eerst een correctieronde voor.
    beweringen: list[str] = field(default_factory=list)
    # De artikelen die het antwoord in gewone taal noemt ("artikel 475 Rv") en die in het opgehaalde terug te vinden zijn.
    # Geen vindplaats die hard te toetsen is, maar wel nagelopen: de controle zei "geen vindplaats of citaat genoemd –
    # niets te controleren" bij een antwoord dat artikel 475 Rv noemde (acceptatie 19 nov 2026).
    vermeld: list[str] = field(default_factory=list)
    # De zinnen van de toelichting die niet rusten op wat het antwoord toont (`gelezen.zinnen_zonder_steun`), zoals Lex ze
    # schreef: de werkplek wijst ze in de tekst aan als interpretatie van Lex.
    interpretatie: list[str] = field(default_factory=list)
    # "gegrond" | "onbepaald" | "ongegrond" – fijner dan de bool, die voor het bestaande
    # event-contract blijft bestaan.
    niveau: str = "gegrond"


def _citaten(text: str) -> list[str]:
    """De passages die het antwoord als letterlijk citaat presenteert."""
    uit: list[str] = []
    for m in _CITAAT_RE.finditer(text or ""):
        passage = next((g for g in m.groups() if g), "").strip()
        if len(passage.split()) >= _MIN_WOORDEN:
            uit.append(passage)
    return uit


_BLOCKQUOTE_RE = re.compile(r"(?:^[ \t]*>.*(?:\n|$))+", re.MULTILINE)
_AANHALINGSTEKENS = frozenset(t for paar in _PAREN for t in paar)
_ARTIKEL_VINDPLAATS = re.compile(r""":(?:artikel|bepaling):([^\s:"'<>,\\`*]+)|[&?]artikel=([^\s&"'<>,\\`*]+)""", re.IGNORECASE)
# Een artikel in een boek (BW): de jci noemt het boek apart (`boek=6&…&artikel=162`), en de tekst noemt het "artikel
# 6:162" (meting wetgeving_live ronde 2, I24/I28: "6:162" en "2:9" bleven onbevestigd). Ook in een IRI met `:boek:`.
_BOEK_ARTIKEL = re.compile(r"""[&?]boek=([^\s&"'<>,\\`*]+)(?:&(?!artikel=)[^\s&"'<>,\\`*]*)*&artikel=([^\s&"'<>,\\`*]+)"""
                           r"""|:boek:([^\s:"'<>,\\`*]+)(?::[^\s"'<>,\\`*]*?)?:artikel:([^\s:"'<>,\\`*]+)""", re.IGNORECASE)
# Een opbouwtreffer noemt zijn bepalingen als kale lijst (`bepalingen: "4, 5"`), zonder IRI per bepaling.
_ARTIKEL_VELD = re.compile(r'''"(?:artikel|nummer|bepalingen)"\s*:\s*"([^"]+)"''')


def _blockquotes(text: str) -> list[str]:
    """Blokcitaten van voldoende lengte. Staan er aanhalingstekens in, dan toetst `_citaten` ze al."""
    uit: list[str] = []
    for blok in _BLOCKQUOTE_RE.findall(text or ""):
        passage = " ".join(re.sub(r"^[ \t]*>[ \t]?", "", regel) for regel in blok.splitlines()).strip()
        if len(passage.split()) >= _MIN_WOORDEN and not _AANHALINGSTEKENS & set(passage):
            uit.append(passage)
    return uit


def _bekende_artikelen(source_trace: list[tuple[str, str]]) -> set[str]:
    """Elk artikel dat in de opgehaalde resultaten voorkomt: als vindplaats (IRI of jci), of omdat de tekst het noemt
    ("bedoeld in artikel 8"). Dat laatste is een terechte vermelding die in geen enkele IRI staat. Ook de afgeleide
    tools tellen mee: een annotatie is geen bron voor een citaat, maar wijst wel naar een bestaande bepaling."""
    from .overzicht import vermeldingen

    bekend: set[str] = set()
    for _naam, tekst in source_trace:
        for m in _ARTIKEL_VINDPLAATS.finditer(tekst or ""):
            bekend.add(unquote(m.group(1) or m.group(2)).casefold())
        for m in _BOEK_ARTIKEL.finditer(tekst or ""):
            boek, artikel = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            bekend.add(unquote(f"{boek}:{artikel}").casefold())
        for m in _ARTIKEL_VELD.finditer(tekst or ""):
            bekend |= {nummer.strip().casefold() for nummer in m.group(1).split(",")}
        bekend |= {v.removeprefix("artikel ").casefold() for v in vermeldingen(waarden(tekst or ""))
                   if v.startswith("artikel ")}
    return bekend


def _teruggevonden(answer_text: str, source_trace: list[tuple[str, str]]) -> list[str]:
    """De artikelen in gewone taal die het antwoord noemt en die in het opgehaalde voorkomen: de tegenhanger van de
    artikelen in `_onbevestigd`."""
    from .overzicht import vermeldingen

    bekend = _bekende_artikelen(source_trace)
    return [v for v in vermeldingen(answer_text)
            if v.startswith("artikel ") and v.removeprefix("artikel ").casefold() in bekend]


def citaat_corpus(source_trace: Any, *, afgeleid: bool = False) -> str:
    """De tekst waarin een citaat letterlijk moet staan: de waarden van de toolresultaten, elk apart, gescheiden door een
    teken dat de normalisatie niet tot een spatie maakt (`\\x00`). Een citaat dat het einde van de ene bepaling aan het
    begin van een andere plakt, staat er zo niet letterlijk in (review 28 nov 2026). Eén corpus voor elke toets op
    letterlijkheid: `check_grounding`, de blokcitaten in `_onbevestigd`, `herstel_citaten` en
    `antwoord.kanttekening_als_tekst`. Zonder de afgeleide tools (een annotatie is geen bron), tenzij `afgeleid`."""
    return "\x00".join(w for name, t in source_trace or [] if t and (afgeleid or name not in AFGELEIDE_TOOL_NAMEN)
                        for w in waarden_lijst(t))


def _onbevestigd(answer_text: str, source_trace: list[tuple[str, str]], trace_text: str) -> list[str]:
    """Wat het antwoord noemt maar niet in het opgehaalde terug te vinden is: artikelen in gewone taal, en blokcitaten
    die niet letterlijk kloppen. Een signaal en geen afkeuring: een blokcitaat over twee leden en een artikel uit een
    samenvatting zijn vaak terecht, dus eerst meten hoe vaak dit vals alarm is."""
    from .overzicht import vermeldingen

    bekend = _bekende_artikelen(source_trace)
    uit = [v for v in vermeldingen(answer_text)
           if v.startswith("artikel ") and v.removeprefix("artikel ").casefold() not in bekend]
    for passage in _blockquotes(answer_text):
        if "\\" not in passage and not komt_letterlijk_voor(trace_text, passage):
            uit.append(passage if len(passage) <= 80 else passage[:80].rstrip() + "…")
    # Een termijn, bedrag of datum die het antwoord noemt en het opgehaalde niet (R4a) is een bewering: `beweringen`.
    return uit


_EIND_LEESTEKENS = " .,;:"


def herstel_citaten(answer_text: str, source_trace: list[tuple[str, str]]) -> tuple[str, list[tuple[str, str]]]:
    """Maak een bijna-letterlijk citaat letterlijk, met de tekst zoals die in de bron staat.

    Het model citeert soms net niet letterlijk: een hoofdletter aan het begin ("Zes weken" waar de
    bron "zes weken" heeft) of een punt binnen de aanhalingstekens waar de bron doorloopt. De
    controle keurde dat terecht af, maar dan volgde een volledige correctieronde – en de jurist had
    het afgekeurde antwoord al gezien. Zo'n afwijking is mechanisch te herstellen: zoek de passage
    hoofdletter- en witruimte-ongevoelig, zonder leestekens aan het eind, en zet de BRONTEKST terug.
    Een leesteken dat in het citaat stond maar niet in de bron, komt achter het aanhalingsteken.

    Alleen bij één eenduidige vindplaats. Al het andere – weglatingen, eigen woorden, een andere
    verbuiging – blijft een afwijking voor `check_grounding`. Het citaat wordt hier dus alleen
    letterlijker, nooit losser. Geeft het herstelde antwoord en de paren (oud, nieuw)."""
    trace_text = _normaliseer(citaat_corpus(source_trace))
    hersteld: list[tuple[str, str]] = []
    for citaat in _citaten(answer_text):
        if "\\" in citaat or komt_letterlijk_voor(trace_text, citaat):
            continue
        kern = citaat.rstrip(_EIND_LEESTEKENS)
        woorden = kern.split()
        if len(woorden) < _MIN_WOORDEN:
            continue
        patroon = r"(?<!\w)" + r"\s+".join(re.escape(w) for w in woorden) + r"(?!\w)"
        vindplaatsen = {m.group(0) for m in re.finditer(patroon, trace_text, re.IGNORECASE)}
        if len(vindplaatsen) != 1:
            continue
        bron = vindplaatsen.pop()
        staart = citaat[len(kern):].strip()
        for open_, dicht in _PAREN:
            answer_text = answer_text.replace(f"{open_}{citaat}{dicht}", f"{open_}{bron}{dicht}{staart}")
        hersteld.append((citaat, bron))
    return answer_text, hersteld


def _feitenbron(source_trace: list[tuple[str, str]], trace_text: str) -> str:
    """Waartegen een bewering getoetst wordt: de waarden, de ruwe resultaten (een telling is een getal in de JSON) en de
    getallen uit tabellen met hun eenheid. Zonder de afgeleide tools: een annotatie is geen bron."""
    ruw = "\n".join(t for name, t in source_trace if t and name not in AFGELEIDE_TOOL_NAMEN)
    return f"{trace_text}\n{ruw}\n{uit_tabellen(source_trace)}"


def _feiten(tekst: str, trace: list[tuple[str, str]], *, bekend: str, regelingen: set[str] | None) -> list[str]:
    """De feiten (datums, termijnen, bedragen, tellingen) in `tekst` die `trace` niet draagt."""
    if not tekst.strip():
        return []
    trace_alles = "\n".join(waarden(t) for name, t in trace if t and name not in AFGELEIDE_TOOL_NAMEN)
    uit_bron = [t for name, t in trace if t and name not in AFGELEIDE_TOOL_NAMEN]
    return feiten_buiten(tekst, _feitenbron(trace, trace_alles), bekend=bekend,
                         tellingen=tellingen_uit(uit_bron) if uit_bron else None,
                         bronnen=[f"{waarden(t)}\n{t}" for t in uit_bron], regelingen=regelingen,
                         gelezen=len(gelezen_en_gevonden(trace)[0]))


def _feiten_met_documenten(answer_text: str, source_trace: list[tuple[str, str]], *, bekend: str,
                           regelingen: set[str] | None) -> list[str]:
    """Een feit uit een eigen document draagt alleen een alinea die dat document als vindplaats noemt (besluit gebruiker
    1 dec 2026, na de review van ADR-019). Elders, in een zin over de wet, toetst de controle tegen de trace zonder
    documenten: "artikel 9 geeft zes weken" rust niet op een notitie die dat zegt."""
    if source_trace == (zonder := zonder_documenten(source_trace)):
        return _feiten(answer_text, source_trace, bekend=bekend, regelingen=regelingen)
    from .documenten import alineas_met_document

    met_doc: list[str] = []
    zonder_doc: list[str] = []
    for alinea, docs in alineas_met_document(answer_text or ""):
        (met_doc if docs else zonder_doc).append(alinea)
    uit = _feiten("\n\n".join(met_doc), source_trace, bekend=bekend, regelingen=regelingen)
    return uit + [f for f in _feiten("\n\n".join(zonder_doc), zonder, bekend=bekend, regelingen=regelingen)
                  if f not in uit]


#: Hoe een feit heet dat Lex van een paginabeeld afleest (ADR-019 fase 6): niet te toetsen tegen tekst, dus geen
#: bewering zonder bron maar een signaal.
AFGELEZEN = "afgelezen van het beeld van p. {pagina}: {feit}"


def afgelezen_van_beeld(answer_text: str, source_trace: list[tuple[str, str]], *, bekend: str,
                        regelingen: set[str] | None) -> tuple[str, list[str]]:
    """(de tekst zonder de alinea's over een bekeken beeldpagina, de feiten daarin als signaal). Een alinea gaat over een
    bekeken pagina als ze haar vindplaats (of het hele document) noemt of erft (`alineas_met_document`). Zonder bekeken
    beeld blijft de tekst gelijk en is er geen signaal."""
    from .documenten import alineas_met_document, bekeken_paginas

    bekeken = bekeken_paginas(source_trace)
    if not bekeken:
        return answer_text, []
    rest, signalen = [], []
    for alinea, docs in alineas_met_document(answer_text or ""):
        geraakt = sorted(p for p in bekeken if p in docs or p.rsplit(":p", 1)[0] in docs)
        if not geraakt:
            rest.append(alinea)
            continue
        signalen += [AFGELEZEN.format(pagina=geraakt[0].rsplit(":p", 1)[1], feit=f)
                     for f in _feiten(alinea, source_trace, bekend=bekend, regelingen=regelingen)]
    return "\n\n".join(rest), list(dict.fromkeys(signalen))



#: De tools waarvan een naam (`naam`, `uitvoer`) een feit uit de api is: een regel of een vastgelegd begrip.
_NAAMTOOLS = frozenset({"search_regels", "get_regel", "search_begrippen", "get_begrip"})


def _normaal(tekst: str) -> str:
    return " ".join(str(tekst or "").casefold().split()).strip(" .,;:")


def afgeleide_namen(source_trace: list[tuple[str, str]]) -> set[str]:
    """De namen van de regels en vastgelegde begrippen uit de api-resultaten van deze beurt (`naam`, `uitvoer`,
    genormaliseerd). Een naam tussen aanhalingstekens is geen citaat uit de wet maar een feit uit de api (laatste meting
    na #1797, run 27e2865d: twee regelnamen maakten het antwoord *ongegrond*). Een citaat uit de wet blijft letterlijk
    getoetst: alleen een citaat dat precies zo'n naam is, valt erbuiten."""
    uit: set[str] = set()

    def loop(x: Any) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("naam", "uitvoer") and isinstance(v, str) and v.strip():
                    uit.add(_normaal(v))
                else:
                    loop(v)
        elif isinstance(x, list):
            for v in x:
                loop(v)
    for name, t in source_trace:
        if name in _NAAMTOOLS and t:
            try:
                loop(json.loads(t))
            except (TypeError, ValueError):
                continue
    return uit


def _niet_in_trace(cited: list[str], trace_text: str, trace_bwbs: set[str], trace_extern: set[str]) -> list[str]:
    """De verwijzingen die de trace niet draagt: een externe bron op zijn canonieke id, een BWB-verwijzing op haar
    exacte id, anders de verwijzing letterlijk."""
    unsupported: list[str] = []
    for c in cited:
        bwb = first_bwb(c)
        if (ext := externe_vindplaats(c)) is not None:
            if ext.id not in trace_extern:
                unsupported.append(c)
        elif bwb is not None:
            if bwb not in trace_bwbs:
                unsupported.append(c)
        elif c not in trace_text:
            unsupported.append(c)
    return unsupported


def check_grounding(answer_text: str, source_trace: list[tuple[str, str]],
                    overzicht: dict | None = None, *, bekend: str = "",
                    regelingen: set[str] | None = None, steun: dict[str, str] | None = None,
                    vraag: str | None = None, periode: tuple[int, int] | None = None,
                    duiding_tekst: str | None = None, toelichting: str | None = None,
                    toelichting_steun: str | None = None) -> GroundingReport:
    """Markeer wat in het antwoord niet uit de trace te herleiden is: verwijzingen én citaten.

    Met een `overzicht` (de overzichtsroute) telt ook elk genoemd artikel dat niet in het overzicht
    staat als onderbouwd-noch-opgehaald (`overzicht.vermeldingen_buiten`).

    `toelichting_steun` is de tekst die het sjabloon zelf toont (`gelezen.getoonde_tekst`): daarop rust de `toelichting`.
    Zonder die tekst het hele bronspoor (`gelezen.gelezen_tekst`)."""
    # De waarden van een contractresultaat, niet zijn JSON-tekst: anders staat een newline in de
    # brontekst er als `\n` en valt een letterlijk citaat over die grens af (`resultaat.waarden`).
    # Een eigen document (ADR-019 D4) onderbouwt nooit wat de wet zegt: een BWB-id of Kamerstuk dat alleen in een document
    # staat, is voor de vindplaatsen niet opgehaald. De vindplaatsen van het document zelf (`doc:<id>:p<n>`) wel.
    trace_text = "\n".join(waarden(t) for name, t in zonder_documenten(source_trace)
                           if t and name not in AFGELEIDE_TOOL_NAMEN)
    # Exacte BWB-id's uit de trace (woordgrens via _BWB_RE), zodat een gehallucineerde prefix-id
    # (bv. BWBR0001 t.o.v. het opgehaalde BWBR00012345) niet vals als gegrond geldt.
    trace_bwbs = set(_BWB_RE.findall(trace_text))
    # Een externe bron (ADR-013) op zijn canonieke id: `celex:` en `CELEX:`, een ELI over http of https. Een document-id
    # alleen als een documenttool die pagina opleverde: een id dat Lex verzint of dat bij een ander hoort, is ongegrond.
    trace_extern = ({e.id for e in externe_verwijzingen(trace_text) if e.brontype != "document"}
                    | gelezen_pagina_ids(source_trace))
    cited = citations_in(answer_text)
    unsupported = _niet_in_trace(cited, trace_text, trace_bwbs, trace_extern)

    # Dezelfde eis en dezelfde normalisatie als bij een JAS-markering: witruimte-ongevoelig, verder
    # letterlijk. Een citaat dat een aanhalingsteken bevat slaan we over – de trace draagt de
    # tool-resultaten rauw (JSON-string-wrapped TSV), dus daar zijn quotes ge-escaped en zou een
    # terecht citaat als afwijking uit de bus komen.
    citaten = _citaten(answer_text)
    namen = afgeleide_namen(source_trace)
    citaatcorpus = citaat_corpus(source_trace)
    niet_letterlijk = [
        c for c in citaten
        if "\\" not in c and not komt_letterlijk_voor(citaatcorpus, c) and _normaal(c) not in namen
    ]
    # Een citaat uit een eigen document staat letterlijk op de pagina die de alinea noemt (ADR-019 D4); een citaat dat
    # alleen in een document staat en geen vindplaats van die pagina draagt, lijkt wettekst en is ongegrond.
    niet_letterlijk += [c for c in citaat_buiten_pagina(answer_text, citaten, source_trace,
                                                        citaat_corpus(zonder_documenten(source_trace)),
                                                        komt_letterlijk_voor)
                        if c not in niet_letterlijk and "\\" not in c and _normaal(c) not in namen]

    if overzicht:
        # Elke genoemde bepaling is getoetst tegen het overzicht: wat erin staat is gecontroleerd en
        # goed, wat er niet in staat is ongegrond.
        from .overzicht import vermeldingen, vermeldingen_buiten
        buiten = vermeldingen_buiten(answer_text, overzicht)
        unsupported += [v for v in buiten if v not in unsupported]
        cited = [*cited, *(v for v in vermeldingen(answer_text) if v not in cited)]

    # De overzichtsroute heeft hierboven elke genoemde bepaling al hard getoetst.
    onbevestigd = [] if overzicht else _onbevestigd(answer_text, source_trace, citaatcorpus)
    # `bekend`: wat de jurist zelf schreef (de vraag, het dossier). Een feit dat hij noemt, is geen bewering van Lex.
    # De aantallen uit wat een bron teruggaf. Rust de beurt alleen op afgeleide tools (de annotaties), dan is er geen bron
    # om een aantal tegen te toetsen, en geldt de toets zonder aantallen (een overzicht van annotaties telt per groep).
    # Een feit dat Lex van een paginabeeld afleest (ADR-019 fase 6), staat niet in tekst om tegen te toetsen: een signaal.
    getoetst, afgelezen = afgelezen_van_beeld(answer_text, source_trace, bekend=bekend, regelingen=regelingen)
    onbevestigd += [a for a in afgelezen if a not in onbevestigd]
    feiten = [] if overzicht else [f for f in _feiten_met_documenten(getoetst, source_trace, bekend=bekend,
                                                                       regelingen=regelingen)
                                   if f not in unsupported]
    # Wat het antwoord over een stuk naast de wet zegt, rust op zijn gelezen tekst: een inhoudelijke samenvatting van een
    # stuk dat alleen in een zoekresultaat stond, is een bewering (meting bundel 116, D01). Een vermelding niet: zie hieronder.
    # De toetsen op wat Lex over een stuk zegt, lezen alleen zijn eigen tekst: een citaat is tekst van de bron, en een
    # verwijzing daarin naar een ander stuk is geen samenvatting van dat stuk (hermeting na #1614, 16 nov 2026).
    eigen = zonder_citaten(answer_text)
    duidt = zonder_citaten(answer_text if duiding_tekst is None else duiding_tekst)
    if not overzicht:
        feiten += [f for f in ongelezen_samengevat(eigen, source_trace) if f not in feiten]
        # "Zie de toelichting bij …" bij een ander stuk is geen duiding van dit stuk (meting bundel 118, D01).
        feiten += [f for f in verwijzing_als_duiding(eigen, source_trace) if f not in feiten]
        # Het onderwerp van de vraag aan een stuk toeschrijven dat het woord niet bevat (meting bundel 119, D01).
        # Op de tekst die duidt (`duiding_tekst`: wat Lex schreef, zonder 'Gedaan' van een rapport; meting bundel 122).
        feiten += [f for f in vraag_niet_in_stuk(duidt, source_trace, bekend if vraag is None else vraag)
                   if f not in feiten]
        # De periode die de jurist koos: een stuk van daarbuiten noemen mag, samenvatten niet (meting bundel 120, D01).
        feiten += [f for f in buiten_periode(duidt, source_trace, periode) if f not in feiten]
        # Een letter uit een ander schrift midden in een woord (bundel 120: "niet-melدende"): een tokenfout van het model.
        feiten += [f for f in vreemd_schrift(answer_text) if f not in feiten]
        # "Las ze volledig door" terwijl een gelezen stuk maar deels gelezen is (E2E Rekeningafspraken 16 nov 2026, D-4).
        # Op de hele tekst van Lex: zo'n zin staat juist in 'Gedaan' van een rapport.
        feiten += [f for f in volledig_geclaimd(eigen, source_trace) if f not in feiten]
    # De toelichting van een sjabloon van de graaf rust op wat gelezen is, met de vraag en het dossier als bekend
    # (`gelezen.zinnen_zonder_steun`; acceptatie 19 nov 2026, "derdenbeslag"), en dan op wat het antwoord toont.
    interpretatie: list[str] = []
    if toelichting and not overzicht:
        steuntekst = toelichting_steun if toelichting_steun is not None else gelezen_tekst(source_trace)
        interpretatie = zinnen_zonder_steun(toelichting, steuntekst, f"{bekend}\n{vraag or ''}")
        feiten += [f for f in steun_meldingen(interpretatie) if f not in feiten]
    # Na een rapport van een subagent (`steun`: per stuk de passages die het rapport en het antwoord eruit tonen): een
    # duiding van een stuk rust op die passages, niet op "het stond in de trace" (meting bundel 117, D01).
    if steun is not None and not overzicht:
        feiten += [f for f in zonder_steun(duidt, steun, source_trace) if f not in feiten]
    # Een stuk van een bronconnector (ADR-013) dat het antwoord noemt en dat alleen in een zoekresultaat stond, is
    # gevonden, niet gelezen. Dat is geen signaal: het id bestaat en het zoekresultaat draagt zijn label, soort, datum
    # en titel uit de bron. Tot 10 nov 2026 telde zo'n stuk als onbevestigd; op acceptatie gaf een lijst opvolgende
    # stukken zo 13 waarschuwingen die er niet hoorden. Een citaat uit zo'n stuk blijft getoetst (`niet_letterlijk`),
    # en in de bronnenlijst komt het pas als het gelezen is (`alleen_gelezen_extern`). Gelogd, zodat het te meten is.
    lees = leestools()
    gelezen = {e.id for name, t in source_trace if t and name in lees for e in externe_verwijzingen(waarden(t))}
    gevonden = {ext.id for c in cited if (ext := externe_vindplaats(c)) is not None and van_id(ext.id) is not None
                and ext.id in trace_extern and ext.id not in gelezen}
    if gevonden:
        logger.info("alleen gevonden genoemd", extra={"categorie": "functioneel", "aantal": len(gevonden)})

    if unsupported:
        niveau = "ongegrond"
    elif not cited and not citaten:
        # Niets te controleren. Dat is geen bewijs van juistheid – zeg dat dan ook.
        niveau = "onbepaald"
    elif niet_letterlijk:
        niveau = "ongegrond"
    elif onbevestigd or feiten:
        # Niet afgekeurd, maar ook niet goedgekeurd.
        niveau = "onbepaald"
    else:
        niveau = "gegrond"

    return GroundingReport(
        citaten=len(citaten),
        # `grounded` blijft de vraag "is er iets aangetroffen dat níét klopt": het bestaande
        # event-contract en de eval hangen eraan. `onbevestigd` telt hier bewust niet mee. Het onderscheid tussen "gecontroleerd en goed" en
        # "er viel niets te controleren" zit in `niveau`.
        grounded=not unsupported and not niet_letterlijk,
        cited=cited,
        unsupported=unsupported,
        niet_letterlijk=niet_letterlijk,
        onbevestigd=onbevestigd,
        beweringen=feiten,
        vermeld=[] if overzicht else _teruggevonden(answer_text, source_trace),
        interpretatie=interpretatie,
        niveau=niveau,
    )


# Sleutels die een plek in de structuur aanduiden maar niet de bepaling zelf: een jci draagt vaak
# `hoofdstuk=I` terwijl de graaf-IRI van hetzelfde lid dat niet doet. Datumsleutels (`g`, `z`)
# zeggen iets over de versie, niet over de plek.
_OMHULSEL = frozenset({"hoofdstuk", "afdeling", "paragraaf", "subparagraaf", "titeldeel", "titel",
                       "boek", "deel", "g", "z"})
_JCI_DELEN = re.compile(r"jci[\d.]++:c:(BWB[RV]\d++)(.*)$", re.I)


def _locatie(uri: str) -> tuple[str, tuple[tuple[str, str], ...]] | None:
    """(BWB-id, pad) van een vindplaats: het pad is de reeks sleutel/waarde-paren zonder omhulsel
    (`artikel`, `lid`, `o` …). Graaf-IRI en jci leveren voor dezelfde bepaling hetzelfde pad: de waarden staan in één
    normaalvorm (`unquote(...).casefold()`), zodat `3%3A40` uit de IRI gelijk is aan `3:40` uit de jci of de tekst en
    "II" aan "ii" (review dec 2026, GT1: de casefold aan één kant liet de hele Awb uit de bronnenlijst vallen)."""
    u = uri.strip()
    if u.startswith("urn:bwb:"):
        bwb, *rest = u[len("urn:bwb:"):].split(":")
        if len(rest) % 2:
            return None
        paren = list(zip(rest[::2], rest[1::2], strict=True))
    elif m := _JCI_DELEN.search(u):
        bwb = m.group(1).upper()
        paren = [tuple(d.split("=", 1)) for d in m.group(2).split("&") if "=" in d]
    else:
        return None
    return bwb, tuple((k.lower(), unquote(v).casefold()) for k, v in paren if k.lower() not in _OMHULSEL)


def _op_pad(a: tuple[tuple[str, str], ...], b: tuple[tuple[str, str], ...]) -> bool:
    """Ligt de ene vindplaats boven of onder de andere (of zijn ze gelijk)?"""
    kort, lang = (a, b) if len(a) <= len(b) else (b, a)
    return lang[: len(kort)] == kort


def genoemd_extern(tekst: str) -> set[str]:
    """De ids van de stukken naast de wet die een tekst noemt: bij id ("stb-2013-568", een ECLI) én in een citeervorm van
    een connector ("Stb. 2013, 568", "Staatscourant 2026, nr. 37344", "Kamerstuk 32140, nr. 342", "ecli nl hr 2022 50").
    Zonder de citeervorm viel een gelezen stuk dat het antwoord zo noemt uit de bronnenlijst (meting Kamerstukken ronde 2,
    K18)."""
    from bronmodel.connectors import genoemde_stukken

    return {e.id for e in externe_verwijzingen(tekst or "")} | {i for _, i in genoemde_stukken(tekst or "")}


#: Zoveel tekens heeft de titel van een document hoogstens nodig om als genoemd te tellen, en minstens twee woorden: een
#: titel als "Memo" staat in te veel antwoorden.
MIN_TITEL_TEKENS = 8


def documenttitel(s: Source) -> str:
    """De titel van een documentbron uit haar label (`provenance.document_bronnen`): "Werkinstructie uitstel (versie
    2026-2), blok 4" wordt "Werkinstructie uitstel"."""
    label = re.sub(r",\s*(?:p\.|blok)\s*\d+\s*$", "", s.label or "")
    return re.sub(r"\s*\(versie [^)]*\)\s*$", "", label).strip()


def titel_genoemd(titel: str, answer_text: str) -> bool:
    """Noemt het antwoord deze titel letterlijk (zonder hoofdletters en witruimte te tellen)? Alleen een titel van minstens
    `MIN_TITEL_TEKENS` tekens en twee woorden."""
    t = " ".join(titel.split()).casefold()
    return len(t) >= MIN_TITEL_TEKENS and len(t.split()) >= 2 and t in " ".join(answer_text.split()).casefold()


def _genoemd(s: Source, genoemd: set[str], answer_text: str = "") -> bool:
    """Noemt het antwoord deze bron? Een pagina of blok van een document (eigen document of kennisbank, ADR-019) ook als
    het het document als geheel noemt (`doc:<id>`), en met `answer_text` ook als het alleen zijn titel noemt: een gemengd
    antwoord met het duidingssjabloon noemt "de Werkinstructie uitstel van betaling (versie 2026-2)" zonder vindplaats
    (meting kennisbank 3 dec 2026, K2). Of die pagina ook gelezen is, toetst `alleen_gelezen_extern`."""
    if s.uri in genoemd:
        return True
    if s.brontype != "document":
        return False
    delen = doc_delen(s.uri)
    return bool(delen and f"doc:{delen[0]}" in genoemd) or bool(answer_text and titel_genoemd(documenttitel(s), answer_text))


#: De leden in de woorden van een antwoord: "lid 4" of "het vierde lid".
_RANG = ("eerste", "tweede", "derde", "vierde", "vijfde", "zesde", "zevende", "achtste", "negende", "tiende", "elfde",
         "twaalfde", "dertiende", "veertiende", "vijftiende", "zestiende", "zeventiende", "achttiende", "negentiende",
         "twintigste", "eenentwintigste", "tweeëntwintigste", "drieëntwintigste", "vierentwintigste", "vijfentwintigste")
_RANGNUMMER = {w: str(i) for i, w in enumerate(_RANG, 1)}
_LID = rf"(?:lid\s+(?P<{{g}}n>\d+[a-z]?)|(?P<{{g}}r>{'|'.join(_RANG)})\s+lid)"
_ART_NUMMER = r"\d+[a-z]*(?:[.:]\d+[a-z]*)*"
#: "artikel 25, lid 1", "artikel 25, eerste lid" en "lid 1 van artikel 25".
_ARTIKEL_LID = re.compile(rf"\bart(?:ikel|\.)\s*(?P<a>{_ART_NUMMER})\s*,?\s*{_LID.format(g='x')}\b"
                          rf"|\b{_LID.format(g='y')}\s+van\s+(?:dit\s+|het\s+)?art(?:ikel|\.)\s*(?P<b>{_ART_NUMMER})\b",
                          re.IGNORECASE)
_LOS_LID = re.compile(rf"\b{_LID.format(g='z')}\b", re.IGNORECASE)


def _lidnummer(m: re.Match[str], g: str) -> str:
    return (m.group(f"{g}n") or _RANGNUMMER.get((m.group(f"{g}r") or "").casefold(), "")).casefold()


def _leden_in_tekst(answer_text: str, sources: list[Source]) -> dict[str, list[tuple[tuple[str, str], ...]]]:
    """De vindplaatsen die een antwoord in gewone taal noemt, per regeling: een lid van een gelezen artikel ("artikel 25,
    lid 1", "het vierde lid van artikel 25"), en een los lid ("lid 4") als alle gelezen leden onder één artikel hangen.
    Zonder dit bleven alle 21 leden van artikel 25 in de bronnenlijst van een antwoord dat er twee noemde (eval D01,
    acceptatie 3 dec 2026): `curate_sources` las alleen een jci of IRI in de tekst.

    Alleen tekst buiten de citaten telt (een geciteerd "derde lid" is van de bron, niet van het antwoord). Per artikel
    zonder genoemd lid blijft het hele artikel staan; een regeling zonder genoemd lid staat er niet in, dan snoeit dit
    niets. Een artikelnummer dat bij meer gelezen regelingen hoort, telt niet: dan is niet te zeggen welke bedoeld is.
    Een lid dat niet als bron bestaat ("lid 4" terwijl alleen de leden 1 en 2 gelezen zijn), telt niet: anders viel de
    hele regeling uit de lijst (review dec 2026, GT1)."""
    artikelen: dict[str, list[str]] = {}
    bestaat: set[tuple[str, tuple[tuple[str, str], ...]]] = set()
    for s in sources:
        if s.brontype not in (None, "wettekst") or not (loc := _locatie(s.uri)) or not loc[1] or loc[1][0][0] != "artikel":
            continue
        bestaat.add((loc[0], loc[1][:2]))
        artikelen.setdefault(loc[0], [])
        if loc[1][0][1] not in artikelen[loc[0]]:
            artikelen[loc[0]].append(loc[1][0][1])
    tekst = _BLOCKQUOTE_RE.sub(" ", _CITAAT_RE.sub(" ", answer_text or ""))
    per_artikel: dict[str, list[str]] = {}
    for m in _ARTIKEL_LID.finditer(tekst):
        per_artikel.setdefault((m.group("a") or m.group("b")).casefold(), []).append(
            _lidnummer(m, "x") or _lidnummer(m, "y"))
    paren = [(bwb, a) for bwb, nrs in artikelen.items() for a in nrs]
    if len(paren) == 1:
        # Eén gelezen artikel: een los lid kan alleen van dat artikel zijn.
        los = _LOS_LID.finditer(_ARTIKEL_LID.sub(" ", tekst))
        per_artikel.setdefault(paren[0][1], []).extend(_lidnummer(m, "z") for m in los)
    uit: dict[str, list[tuple[tuple[str, str], ...]]] = {}
    for bwb, nrs in artikelen.items():
        eenduidig = [a for a in nrs if sum(a in n for n in artikelen.values()) == 1]
        # Alleen een lid dat ook als bron bestaat: "lid 4" bij gelezen leden 1 en 2 snoeit niets (GT1).
        leden = {a: [lid for lid in dict.fromkeys(per_artikel.get(a) or [])
                     if lid and (bwb, (("artikel", a), ("lid", lid))) in bestaat] for a in eenduidig}
        if not any(leden.values()):
            continue
        uit[bwb] = [(("artikel", a), ("lid", lid)) for a in eenduidig for lid in leden[a]] + [
            (("artikel", a),) for a in nrs if not leden.get(a)]
    return uit


def curate_sources(sources: list[Source], answer_text: str) -> list[Source]:
    """Beperk de bronnenlijst tot wat het antwoord aanhaalt.

    Eerst op regeling: opgehaalde-maar-onbesproken regelingen (BWB-id's die het antwoord niet
    noemt) vallen weg. Dan, binnen een regeling waarvan het antwoord een precieze vindplaats
    citeert (een jci of graaf-IRI met artikel/lid/onderdeel), op pad: alleen bronnen die boven of
    onder een geciteerde vindplaats liggen blijven staan. Een definitievraag haalt art. 2 lid 1 op
    met al zijn onderdelen a–z; zonder padfilter toont de lijst dan 28 bronnen voor een antwoord over
    onderdeel k.

    Noemt het antwoord een regeling alleen met haar BWB-id, dan blijven al haar bronnen staan. Valt
    terug op de volledige lijst als het antwoord geen BWB-id noemt (dan geen regeling weggooien), en per regeling op al
    haar bronnen als de padfilter van die regeling niets overlaat (`_snoei_op_pad`). Een lid dat het antwoord in gewone taal noemt ("artikel 25, lid 1",
    "het vierde lid") telt als geciteerde vindplaats als de regeling geen jci of IRI in de tekst heeft
    (`_leden_in_tekst`), ook zonder BWB-id.

    Een regeling die het antwoord bij naam of afkorting noemt, telt als aangehaald, net als een BWB-id (ADR-016 ronde 4,
    K13: het antwoord noemde de Leidraad met haar BWB-id en de Invorderingswet 1990 bij naam, en de bepalingen uit de
    Invorderingswet vielen uit de lijst). Daarvoor draagt de bron haar naam al (`met_regelingnamen` vóór het cureren).
    """
    bwbs = set(_BWB_RE.findall(answer_text))
    if not bwbs:
        # Geen regelingenfilter, maar wel de leden die het antwoord in gewone taal noemt: een artikel dat het antwoord
        # "artikel 25" en "lid 1" noemt, houdt die leden (eval D01: een antwoord zonder BWB-id hield er 21).
        return _snoei_op_pad(sources, _leden_in_tekst(answer_text, sources))
    bwbs |= {s.bwb_id for s in sources if s.bwb_id and noemt_regeling(answer_text, s)}
    # Een externe bron (ADR-013) blijft staan als het antwoord haar id noemt; zonder id volgt ze de regel
    # van de regelingen: onbesproken, dus weg zodra het antwoord wél regelingen noemt.
    genoemd = genoemd_extern(answer_text)
    extern = [s for s in sources if s.brontype not in (None, "wettekst") and _genoemd(s, genoemd, answer_text)]
    # Exacte BWB-id-match (woordgrens) i.p.v. substring, zodat een genoemde prefix-id geen bron van
    # een langere regeling meesleept.
    kept = [s for s in sources if (m := _BWB_RE.search(s.uri)) and m.group(0) in bwbs]
    if not kept:
        return sources
    geciteerd: dict[str, list[tuple[tuple[str, str], ...]]] = {}
    for c in citations_in(answer_text):
        loc = _locatie(c)
        if loc and loc[1]:
            geciteerd.setdefault(loc[0], []).append(loc[1])
    # Een regeling zonder vindplaats in de tekst: de leden die het antwoord in gewone taal noemt (eval D01).
    for bwb, paden in _leden_in_tekst(answer_text, kept).items():
        geciteerd.setdefault(bwb, paden)
    if not geciteerd:
        return [*kept, *extern]
    return [*_snoei_op_pad(kept, geciteerd), *extern]


def _op_een_pad(s: Source, geciteerd: dict[str, list[tuple[tuple[str, str], ...]]]) -> bool:
    """Ligt de bron boven of onder een geciteerde vindplaats van haar regeling? Een regeling zonder geciteerde vindplaats
    houdt al haar bronnen."""
    loc = _locatie(s.uri)
    if loc is None or loc[0] not in geciteerd:
        return True
    return any(_op_pad(loc[1], pad) for pad in geciteerd[loc[0]])


def _snoei_op_pad(bronnen: list[Source], geciteerd: dict[str, list[tuple[tuple[str, str], ...]]]) -> list[Source]:
    """De bronnen op een geciteerd pad (`_op_een_pad`), per regeling: een regeling waarvan geen enkele bron op een
    geciteerd pad ligt, blijft heel. Een antwoord staat nooit zonder herleidbare bron omdat de vindplaats die het noemt
    niet gelezen is of in een andere vorm staat (review dec 2026, GT1)."""
    geraakt = {loc[0] for s in bronnen if (loc := _locatie(s.uri)) and loc[0] in geciteerd
               and any(_op_pad(loc[1], pad) for pad in geciteerd[loc[0]])}
    return [s for s in bronnen if _op_een_pad(s, {b: p for b, p in geciteerd.items() if b in geraakt})]


def alleen_gelezen_extern(sources: list[Source], trace: list[tuple[str, str]], answer_text: str,
                          vraag: str = "", geciteerd: frozenset[str] = frozenset()) -> list[Source]:
    """Een bron naast de wet (ADR-013) staat alleen in de bronnenlijst als ze gelezen is (in een resultaat van de
    leestool van haar connector) én het antwoord haar noemt. Wat alleen gevonden is, is geen bron: dat staat al als
    "alleen gevonden, niet gelezen" in `onbevestigd` (acceptatie 8 nov 2026: "Klaar · 32 bronnen" voor één gelezen
    Kamerstuk, omdat `curate_sources` zonder BWB-id in het antwoord niets snoeit). Een extern id zonder connector (een
    EHRM-uitspraak waar een gelezen uitspraak naar verwijst, `ECLI:CE:…`) staat er alleen als het antwoord het noemt
    (nameting 10 nov 2026). Wettekst blijft staan, behalve een bepaling die alleen een connector noemt.

    Het gelezen stuk zelf (het `stuk` van de leestool) staat er ook als de vraag het noemt: een antwoord óver
    ECLI:NL:HR:2022:50 noemt die ECLI vaak niet meer, en dan miste de bronnenlijst precies het stuk dat gelezen is
    (derde meting 10 nov 2026). Net zo een gelezen stuk waaruit het sjabloon citeert (`geciteerd`: de blokken `extern`):
    de tekst noemt het dan in een citeervorm ("Stb. 2010, 176"), en die herkent `externe_verwijzingen` niet (meting
    bekendmakingen B04). Een gelezen wettekst van overheid.nl (`wettekst_live`) blijft altijd staan: dat is wettekst."""
    lees = leestools()
    in_tekst: set[str] = set()
    stukken: set[str] = set()
    for name, t in trace:
        if not t or name not in lees:
            continue
        in_tekst |= {e.id for e in externe_verwijzingen(waarden(t))}
        # Het gelezen stuk, uit elk resultaat van de leestool: ook een fout met een stuk (`alleen_pdf`).
        try:
            data = json.loads(t)
        except (TypeError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        if isinstance(data.get("stuk"), dict) and (vp := externe_vindplaats(str(data["stuk"].get("id") or ""))):
            stukken.add(vp.id)
    genoemd = genoemd_extern(answer_text)
    gevraagd = genoemd_extern(vraag)
    # Een bepaling die alleen in het resultaat van een connector staat (een standpunt of uitspraak noemt haar), is niet
    # gelezen: zelfde regel als B12 hieronder, nu voor wettekst (meting kennisgroepen 14 nov 2026: "8 bronnen" voor één
    # gelezen standpunt, waarvan zeven artikelen die het alleen noemt). Wettekst van overheid.nl heeft een eigen brontype.
    van_connector = {t for c in CONNECTORS.values() if c.brontype != "wettekst_live" for t in c.tools}
    gelezen_docs = gelezen_documentpaginas(trace)
    return [s for s in sources
            if (s.brontype in (None, "wettekst") and s.origin_tool not in van_connector)
            # Een stuk van een connector telt alleen als het gelezen is; dat een gelezen stuk het noemt (een voetnoot,
            # `verwijst_naar`), maakt het geen bron (meting Staatsblad ronde 4, B12: Stcrt. 2021, 12238 en Stb. 2023, 381
            # en 408). Een id zonder connector (EHRM) staat er als het gelezen stuk het noemt en het antwoord ook.
            or (s.uri in genoemd and (s.uri in stukken or (van_id(s.uri) is None and s.uri in in_tekst)))
            or (s.uri in gevraagd | geciteerd and s.uri in stukken)
            # Wettekst van overheid.nl (`wettekst_live`) is wettekst, geen stuk naast de wet: gelezen is genoeg. Haar id
            # (`bwbt:…`) staat nooit in lopende tekst, dus de jurist zag "Klaar · 0 bronnen" (meting 11 nov 2026, W07/W12/W15).
            or (s.brontype == "wettekst_live" and s.uri in stukken)
            # Een pagina van een document (ADR-019, ook de kennisbank): als het antwoord haar of het document noemt. Ze komt
            # alleen uit een documenttool (`provenance.document_bronnen`), dus genoemd bij vindplaats is genoeg; genoemd
            # alleen bij titel telt voor een pagina die gelezen is, niet voor een zoektreffer (meting kennisbank, K2).
            or (s.brontype == "document" and (_genoemd(s, genoemd)
                                              or (s.uri in gelezen_docs and _genoemd(s, set(), answer_text))))]


#: Een zoektool waarvan het resultaat de tekst zelf is, met vindplaats: een wettelijke definitie.
_ZOEKEN_IS_LEZEN = frozenset({"zoek_definitie"})


def alleen_gelezen_wettekst(sources: list[Source], answer_text: str, aangehaald: frozenset[str] = frozenset()) -> list[Source]:
    """Wettekst die alleen een zoektool vond, is gevonden en niet gelezen. Zo'n treffer is geen bron naast wat er wél
    gelezen is (acceptatie 19 nov 2026, "derdenbeslag": "Klaar · 10 bronnen", met één gelezen bepaling en negen treffers
    die het antwoord niet gebruikte). Dezelfde regel als voor een stuk naast de wet (`alleen_gelezen_extern`), met één
    verschil: is er niets gelezen, dan blijven de treffers staan. Een antwoord dat alleen op zoekresultaten rust, steunt
    op hun tekst, en zonder die bronnen is het niet na te lopen.

    Altijd blijft wat het antwoord aanhaalt: een vindplaats in de tekst (IRI of jci) of een doel van het sjabloon
    (`aangehaald`). Een regeling is geen treffer: die volgt `alleen_genoemde_regelingen`."""
    from .provenance import _zoektools

    zoek = _zoektools() - _ZOEKEN_IS_LEZEN

    def wet(s: Source) -> bool:
        return s.brontype in (None, "wettekst") and s.soort != "regeling" and bool(s.bwb_id)

    def gevonden(s: Source) -> bool:
        return wet(s) and (s.origin_tool in zoek or bool(s.voorproef))

    if not any(wet(s) and not gevonden(s) for s in sources):
        return sources
    genoemd = set(citations_in(answer_text)) | set(aangehaald)
    plekken = {loc for c in genoemd if (loc := _locatie(c))}

    def aangehaald_(s: Source) -> bool:
        if {s.uri, s.iri, s.jci, s.bron_iri} & genoemd:
            return True
        return any((loc := _locatie(x)) is not None and loc in plekken for x in (s.uri, s.iri, s.jci) if x)

    return [s for s in sources if not gevonden(s) or aangehaald_(s)]


def live_niet_letterlijk(antwoord: dict[str, Any] | None, trace: list[tuple[str, str]]) -> tuple[bool, list[str]]:
    """De letterlijkheid van wettekst van overheid.nl in een sjabloon (het blok `extern` met brontype `wettekst_live`).

    Geeft (heeft zulke blokken, passages die niet letterlijk in een gelezen rij van dat stuk staan). Wettekst uit een
    sjabloon staat zonder aanhalingstekens, dus `check_grounding` ziet er "niets te controleren" in; deze toets legt elke
    passage naast de rijen die `get_wettekst` voor dat id teruggaf (meting 11 nov 2026: grounding `onbepaald` bij W07)."""
    blokken = [b for b in (antwoord or {}).get("blokken") or []
               if b.get("soort") == "extern" and b.get("brontype") == "wettekst_live"]
    if not blokken:
        return False, []
    gelezen: dict[str, set[str]] = {}
    for naam, tekst in trace:
        if naam != "get_wettekst" or not (data := is_contract(tekst)) or not isinstance(data.get("stuk"), dict):
            continue
        ident = str(data["stuk"].get("id") or "")
        gelezen.setdefault(ident, set()).update(
            str(r.get("tekst")) for r in data.get("resultaten") or [] if isinstance(r, dict) and r.get("tekst"))
    fout = [str(p.get("tekst") or "")[:200] for b in blokken for p in b.get("passages") or []
            if str(p.get("tekst") or "") not in gelezen.get(str(b.get("id") or ""), set())]
    return True, fout
