"""Het rapport van een werkgebied: één gestructureerd document waaruit PDF en Markdown komen (ADR-009).

`werkgebied_export.bouw_rapport` vult het uit de stand; `rapport_regels` maakt er (stijl, tekst)-regels van. Het document
draagt codes en ISO-datums, zodat het als JSON bruikbaar is. Alle woorden, labels en de volgorde staan hier, dus de
uitvoervormen kunnen inhoudelijk niet uit elkaar lopen.

`door` zegt van wie de inhoud komt: `bron` (letterlijk uit de wettekst), `lex` (een voorstel) of `analist`.
"""
from __future__ import annotations

import re
from datetime import datetime
import hashlib
import json
from pathlib import Path
from typing import Final, Literal, get_args
from zoneinfo import ZoneInfo

from bronmodel.antwoord import Vindplaats
from pydantic import BaseModel, ConfigDict

from .bepaling_graaf_contract import RegelingInfo, Structuurdeel, Verwijzing
from .jas_begripverwachting import verwacht
from .jas_klassen import JAS_KLASSEN_VOLGORDE
from .diagram import Diagram
from .pdf_opmaak import BEGRIP, BLOK_BEGIN, BLOK_EIND, DIAGRAM, DIAGRAM_BEGRIPPEN, INHOUD, MARKERING, PAGINA, PLAATS, SPANS, TITELBLAD, TOELICHTING

VERSIE = 3
SCHEMA: Final = "werkgebied-rapport-v5"

Regel = tuple[str, str]
Door = Literal["bron", "lex", "analist"]


class _Deel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Stand(_Deel):
    op: str
    door: str


class Document(_Deel):
    """Wat het rapport als document identificeert: titelblad en colofon."""

    titel: str
    kenmerk: str                                     # "WG-<eerste 8 tekens van het id>-r<revisie>": welk werkgebied, welke revisie
    werkgebied_id: str
    concept: bool                                    # zolang het werkgebied niet afgerond is
    #: Wat de analyse per bepaling toont (WA TRM H1, 8 nov 2026): `beoordeeld` alleen markeringen waarover een jurist
    #: besliste (en wat hij zelf markeerde), `alles` ook de voorstellen van Lex. De kerncijfers tellen altijd alles.
    inhoud: Literal["beoordeeld", "alles"] = "alles"
    inhoud_hash: str = ""                            # "sha256:<hex>" over de inhoud (`inhoud_hash`): welke analyseversie precies


class Telling(_Deel):
    code: str
    aantal: int


class Kerncijfers(_Deel):
    """De samenvatting: codes en getallen, de zinnen maakt de tekstlaag."""

    deelvragen: list[Telling] = []                   # voortgang → aantal
    bronnen: list[Telling] = []                      # rol → aantal
    markeringen: list[Telling] = []                  # beoordeeld | voorstel | afgewezen → aantal
    begrippen: list[Telling] = []                    # status → aantal


class Bronstand(_Deel):
    """Welke toestand van een regeling in het dossier staat."""

    bwb_id: str
    citeertitel: str
    geldig_vanaf: str | None = None
    geldig_tot: str | None = None


class Signaal(_Deel):
    """Wat een lezer moet weten voor hij het rapport gebruikt. Dezelfde punten staan ook op hun plek."""

    soort: Literal["niet_in_dossier", "bron_veranderd", "toestand_onvolledig", "na_peildatum", "markeringen_veranderd",
                   "passages_veranderd", "opnieuw_bekijken", "zoeken_onvolledig", "graaf_onvolledig"]
    label: str = ""
    reden: str = ""
    datum: str | None = None
    aantal: int = 0
    nrs: list[int] = []


class Voorblad(_Deel):
    naam: str
    analysevraag: str = ""
    status: str
    revisie: int
    thema: str = ""
    peildatum: str | None = None
    peildatum_standaard: bool = False
    regelingen: list[RegelingInfo] = []
    signalen: list[Signaal] = []


DossierveldNaam = Literal["aanleiding", "context", "doel", "analysevraag", "praktijkvoorbeeld", "afbakening",
                          "gebeurtenis"]


class DossierVeld(_Deel):
    veld: DossierveldNaam
    tekst: str = ""
    door: Door = "analist"


class Zoekregeling(_Deel):
    bwb_id: str
    label: str = ""


class Dossier(_Deel):
    velden: list[DossierVeld]
    zoekbereik: list[Zoekregeling] = []
    #: G7: alle praktijkvoorbeelden, van gangbaar naar zeldzaam; het eerste is ook het veld `praktijkvoorbeeld`.
    praktijkvoorbeelden: list[str] = []


class DeelvraagBron(_Deel):
    vindplaats: Vindplaats
    rol: str
    reden: str = ""
    #: Wie de bron bij deze deelvraag opnam.
    besloten_door: str = ""
    #: Wie haar voorstelde: `lex` (de zoeker), `analist` (zelf genoemd of toegevoegd), leeg = onbekend.
    voorgesteld_door: Literal["lex", "analist", ""] = ""


class Deelvraag(_Deel):
    nr: int
    vraag: str
    status: str
    opnieuw_bekijken: bool = False
    open_punten: list[str] = []
    bronnen: list[DeelvraagBron] = []
    niet_gekozen: int = 0
    door: Door = "analist"
    #: G17: `direct` of `begrippenkader`, en het onderwerp waarop het hoofdstuk groepeert.
    soort: Literal["direct", "begrippenkader"] = "direct"
    onderwerp: str = ""
    #: G10d: de stappen waaraan de deelvraag hangt ("S01.2 verzoek om uitstel"), of waarom ze geen gebeurtenis nodig heeft.
    stappen: list[str] = []
    buiten_scenario: str = ""


class UitgeslotenBron(_Deel):
    vindplaats: Vindplaats
    overal: bool = False
    nrs: list[int] = []
    besloten_door: str = ""
    reden: str = ""
    door: Door = "analist"


class Bronvoorstel(_Deel):
    vindplaats: Vindplaats
    rol: str
    nrs: list[int] = []
    door: Door = "lex"


class Zoekdekking(_Deel):
    onvolledig: list[str] = []
    verouderd: bool = False
    reden: str = ""


class Deelvragen(_Deel):
    modus: str
    deelvragen: list[Deelvraag] = []
    uitgesloten: list[UitgeslotenBron] = []
    open_vragen: list[str] = []
    open_bronnen: list[Bronvoorstel] = []
    zoekdekking: Zoekdekking | None = None


class KlasseTelling(_Deel):
    klasse: str = ""                                 # leeg: een markering die nog geen klasse heeft
    aantal: int


class Herkomst(_Deel):
    """Wie stelde voor en wat deed de jurist. Het volledige spoor staat in de annotatie-export."""

    herkomst: str = ""
    besloten_door: str = ""
    terugval: bool = False
    twijfel: list[str] = []
    gedegradeerd: bool = False
    jurist: str = ""


class Afwijking(_Deel):
    """Een ankerfragment dat niet meer op zijn offsets staat."""

    plek: str
    toen: str
    nu: str


class Span(_Deel):
    """Een markering in de wettekst van haar bepaling: offsets in Unicode-codepoints, uit het opgeslagen anker."""

    start: int
    eind: int
    nr: int                                          # het nummer van de markering in de lijst onder de bepaling
    klasse: str = ""


class RelatieEind(_Deel):
    """Eén kant van een relatie tussen markeringen (ADR-011), zoals het eindpunt nu is."""

    soort: Literal["element", "impliciet", "bron"] = "element"
    nr: int = 0                                      # het nummer van de markering in dezelfde bepaling; 0 als ze elders staat
    klasse: str = ""
    tekst: str = ""                                  # de tekst van de markering, of het label van een impliciete partij
    elders: str = ""                                 # de vindplaats als het eindpunt in een andere bepaling staat
    bestaat: bool = True
    lifecycle: str = ""                              # van de markering zelf: een relatie keurt haar eindpunten niet goed


class Markeringsrelatie(_Deel):
    """Een vastgelegde relatie tussen twee markeringen, bij de bepaling van de drager. Een afgewezen relatie staat niet bij
    de bepaling maar in de bijlage (`Wettekst.afgewezen_relaties`), met haar reden."""

    id: str
    code: str                                        # het type uit de catalogus (`jas_relaties.RELATIETYPEN`)
    leesvorm: str
    van: RelatieEind
    naar: RelatieEind
    volgorde: int | None = None
    lifecycle: str
    veranderd: bool = False                          # een eindpunt veranderde na het vastleggen: opnieuw beoordelen
    toelichting: str = ""
    door: Door = "analist"
    reden_afwijzing: str = ""


class Skeletdeel(_Deel):
    """Eén onderdeel van een regelskelet: het eindpunt aan de andere kant van de relatie."""

    eind: RelatieEind
    volgorde: int | None = None
    inkomend: bool = False                           # bij uitzondering en toepassing: de andere kant wijst naar deze regel
    lifecycle: str
    veranderd: bool = False


class SkeletOperator(_Deel):
    operator: Skeletdeel
    operanden: list[Skeletdeel] = []                 # op volgorde


class SkeletParameter(_Deel):
    parameter: Skeletdeel
    waarden: list[Skeletdeel] = []


class Regelskelet(_Deel):
    """De opbouw van een afleidingsregel uit haar relaties (ADR-011, de grondstof voor activiteit 3b). Alleen wat als relatie
    is vastgelegd en niet afgewezen; wat ontbreekt, zegt de tekstlaag."""

    uitvoer: list[Skeletdeel] = []
    invoer: list[Skeletdeel] = []                    # op volgorde, zonder volgorde achteraan
    operatoren: list[SkeletOperator] = []
    voorwaarden: list[Skeletdeel] = []
    parameters: list[SkeletParameter] = []           # de parameters onder de invoer en de operanden, met hun waarde
    tijd: list[Skeletdeel] = []
    uitzonderingen: list[Skeletdeel] = []
    toepassing: list[Skeletdeel] = []


class Markering(_Deel):
    id: str
    nr: int = 0                                      # het nummer binnen de bepaling; 0 buiten de wettekst
    klasse: str = ""
    alternatieven: list[str] = []
    subtype: str = ""
    lifecycle: str
    tekst: str
    vindplaatsen: list[Vindplaats] = []
    toelichting: str = ""
    herkomst: Herkomst
    afwijkingen: list[Afwijking] = []
    reden_afwijzing: str = ""
    verouderd: bool = False
    deels_buiten: bool = False
    regelskelet: Regelskelet | None = None           # alleen bij een afleidingsregel
    door: Door = "lex"


class Bepaling(_Deel):
    vindplaats: Vindplaats
    rol: str
    bron_gewijzigd: bool = False
    tekst: str = ""
    markeringen: list[Markering] = []
    spans: list[Span] = []                           # alleen ankers die nog op hun offsets staan; een afwijking staat bij de markering
    verwijzingen: list[Verwijzing] = []
    relaties: list[Markeringsrelatie] = []           # de relaties waarvan de drager hier staat (ADR-011)
    diagrammen: list[Diagram] = []                   # per centrale markering hier het 2c-diagram (Handleiding §3.4c)
    door: Door = "bron"


class Artikel(_Deel):
    kop: str
    bepalingen: list[Bepaling]
    plaats: list[Structuurdeel] = []                 # van buiten naar binnen, zonder de regeling
    inwerking: str | None = None
    gewijzigd_bij: str = ""                          # bwb:bron: de publicatie van de laatste wijziging, zoals "Stb.2023-499"


class Regeling(_Deel):
    bwb_id: str
    titel: str
    artikelen: list[Artikel] = []
    context: list[Artikel] = []                      # bepalingen met rol context en zonder markering: naslag, in een bijlage


class Onbereikbaar(_Deel):
    label: str
    reden: str


class Wettekst(_Deel):
    markeringen: int
    beoordeeld: int
    per_klasse: list[KlasseTelling] = []
    regelingen: list[Regeling] = []
    onbereikbaar: list[Onbereikbaar] = []
    buiten_tekst: list[Markering] = []
    afgewezen: list[Markering] = []
    afgewezen_relaties: list[Markeringsrelatie] = []
    #: Voorstellen van Lex die bij `inhoud: beoordeeld` niet in de analyse staan (wel in `markeringen` geteld).
    weggelaten_voorstellen: int = 0
    verwijzingen: list[Verwijzing] = []              # alle verwijzingen uit het dossier, in de volgorde van de bronboom
    #: Onwaar als de graaf meer verwijzingen gaf dan de grens (`bepaling_graaf.MAX_VERWIJZINGSRIJEN`): dan is de lijst niet alles.
    verwijzingen_volledig: bool = True


class Voorbeeld(_Deel):
    oordeel: str
    tekst: str
    toelichting: str = ""


class Fragment(_Deel):
    tekst: str
    vindplaats: Vindplaats
    door: Door = "bron"


class Passage(_Deel):
    tekst: str
    vindplaats: Vindplaats
    klasse: str = ""
    rol: str
    beoordeling: str
    annotatie_beoordeeld: bool = False
    motivatie: str = ""
    beoordeeld_door: str = ""
    beoordeeld_op: str | None = None
    actualiteit: str = "actueel"
    nu: str | None = None
    door: Door = "bron"


class Relatie(_Deel):
    van: str
    type: str
    naar: str
    toelichting: str = ""


class Interpretatiebron(_Deel):
    """Een bron naast de wettekst die de betekenis mee bepaalt (G6, v4)."""
    soort: str
    vindplaats: str
    duiding: str = ""
    instantie: str = ""
    onherroepelijk: str = ""


class Validatie(_Deel):
    """De stempel *gevalideerd* op een geaccordeerd begrip (G6, v4): wanneer, door wie en waarmee."""
    door: str = ""
    op: str | None = None
    waarmee: str = ""
    toelichting: str = ""


class Begrip(_Deel):
    id: str
    naam: str
    status: Literal["geaccordeerd", "concept", "vervangen"]
    generiek: bool = False
    alternatieve_termen: list[str] = []
    definitie: str = ""
    definitie_herkomst: str = ""
    definitie_door: str = ""
    definitie_vindplaats: Vindplaats | None = None
    uitleg: str = ""
    toelichting: str = ""
    voorbeelden: list[Voorbeeld] = []
    onderbouwing_aangepast: bool = False
    fragmenten: list[Fragment] = []
    passages: list[Passage] = []
    relaties: list[Relatie] = []
    open_punten: list[str] = []
    geaccordeerd_door: str = ""
    geaccordeerd_op: str | None = None
    reden: str = ""
    vervangen: bool = False
    # v4 (G6): kenmerk van een ander begrip, de interpretatiebronnen en de validatie.
    kenmerk_van: str = ""
    interpretatiebronnen: list[Interpretatiebron] = []
    validatie: Validatie | None = None
    door: Door = "analist"


class OpenGroep(_Deel):
    naam: str
    definitie: str = ""
    leden: list[Fragment] = []
    door: Door = "lex"


class OpenRelatie(_Deel):
    van: str
    type: str
    naar: str
    door: Door = "lex"


class Begrippen(_Deel):
    begrippen: list[Begrip] = []
    open_groepen: list[OpenGroep] = []
    open_relaties: list[OpenRelatie] = []


class Handeling(_Deel):
    actie: str
    aantal: int


class Besluit(_Deel):
    """Een beslissende handeling uit de audit: wie besloot wat, en wanneer."""

    op: str
    door: str
    actie: str
    onderwerp: str = ""
    reden: str = ""


class Selectie(_Deel):
    rol: str
    vindplaats: Vindplaats
    toegevoegd_door: str = ""
    toegevoegd: str | None = None


class ToetsAspect(_Deel):
    """Eén aspect van de werkgebiedtoets (G5): het oordeel en hoeveel items eronder staan."""

    aspect: str
    oordeel: str
    zin: str = ""
    items: int = 0


class Toets(_Deel):
    """De werkgebiedtoets (G5) langs de kwaliteitsrubriek: per aspect het oordeel en het aantal items. De toets zelf staat
    in de werkplek (`GET …/toets`); hier alleen wat het dossier ervan moet verantwoorden."""

    samenvatting: str
    toelichting: str = ""
    zonder_bron: int = 0
    aspecten: list[ToetsAspect] = []


class SetAfwijking(_Deel):
    activiteit: str
    reden: str = ""


class Startactiviteiten(_Deel):
    """Startactiviteiten a–c (G8): aanleiding, doelen, typologie, het advies bij de aanleiding en de set die de jurist
    koos, met de reden per afwijking. Labels, geen codes: het dossier is voor wie niet in Lex werkt."""

    aanleiding: str = ""
    doelen: list[str] = []
    typologie: str = ""
    #: None: geen advies (geen of een onbekende aanleiding).
    advies: list[str] | None = None
    #: None: de jurist koos nog geen set.
    gekozen: list[str] | None = None
    afwijkingen: list[SetAfwijking] = []
    open_punt: str = ""
    #: Welke set er geldt, en dus welke fasen de regie van Lex doet (G8): de keuze van de jurist, het advies bij de
    #: aanleiding (niet gekozen), of alles (geen aanleiding en geen keuze).
    geldt: Literal["gekozen", "advies", "alles"] = "alles"


class Verantwoording(_Deel):
    aangemaakt_door: str
    aangemaakt: str
    gewijzigd: str
    juristen: list[str] = []
    accordeurs: list[str] = []
    handelingen: list[Handeling] = []
    besluiten: list[Besluit] = []
    bronnen: list[Selectie] = []
    #: None: de toets kon niet worden uitgevoerd (de bijlage zegt dat).
    toets: Toets | None = None
    startactiviteiten: Startactiviteiten = Startactiviteiten()


class OpenPuntOnderbouwing(Interpretatiebron):
    """Een bron bij een lezing van een open punt (G12, v5): de interpretatiebron met de letterlijke passage en wie het vond
    (`lex` of `jurist`)."""
    passage: str = ""
    door: str = ""


class OpenPuntLezing(_Deel):
    label: str
    omschrijving: str
    grondslag: list[str] = []
    #: v5 (G12): wat de lezing onderbouwt.
    onderbouwing: list[OpenPuntOnderbouwing] = []


class OpenPuntToets(_Deel):
    bronsoort: str
    omschrijving: str = ""
    getoetst: bool = False
    uitkomst: str = ""


class OpenPunt(_Deel):
    """Een open punt (L-X-1): wat de analyse niet stil beslist, met de lezingen, de keuze en wat nog te toetsen is.
    De soort staat er met haar naam uit de skill ("interpretatiekeuze"); de code staat in de api."""
    soort_naam: str
    status: str
    vraag: str
    hangt_aan: list[str] = []
    lezingen: list[OpenPuntLezing] = []
    gekozen: str = ""
    motivering: str = ""
    methode: str = ""
    door: str = ""
    te_toetsen: list[OpenPuntToets] = []
    toelichting: str = ""
    geadresseerde: str = ""            # bij een gesignaleerd punt: beleid of wetgever (B9)
    vorm: str = ""                     # bij ontbrekend beleid: de vorm die het beleid krijgt (G2)
    #: v5 (G12): bronnen die over het punt gaan en niet over één lezing.
    onderbouwing: list[OpenPuntOnderbouwing] = []


class RegelDrager(_Deel):
    """Een markering waarop een afleidingsregel rust, met haar rol en het oordeel van de jurist."""
    rol: str
    geval: str = ""
    tekst: str
    klasse: str = ""
    vindplaats: str = ""
    beoordeling: str = "open"


class RegelVoorbeeld(_Deel):
    """Een voorbeeld bij een regel: invoer, verwachte uitkomst en het oordeel (methode stap 8)."""
    nr: int
    geval: str = ""
    invoer: str
    uitkomst: str
    oordeel: str = "open"
    reden: str = ""


class Afleidingsregel(_Deel):
    """Een afleidingsregel (ADR-018, activiteit 3b) met de afgeleide regeltekst, waar ze op rust en de voorbeelden.
    Alle regels staan erin met hun status, zoals de begrippen."""
    naam: str
    uitvoer: str = ""
    status: str
    regeltekst: str
    dragers: list[RegelDrager] = []
    voorbeelden: list[RegelVoorbeeld] = []
    gaten: list[str] = []
    open_punten: int = 0
    open_punten_totaal: int = 0
    geaccordeerd_door: str = ""


class ScenarioBetrekking(_Deel):
    """Een rechtsbetrekking in een toestand of rechtsgevolg: het begrip of de markering, of vrije tekst."""
    tekst: str
    stand: Literal["geanalyseerd", "nog_niet_geanalyseerd"]
    bronnen: list[str] = []


class ScenarioGevolg(_Deel):
    effect: Literal["ontstaat", "wijzigt", "eindigt"]
    betrekking: ScenarioBetrekking
    grondslag: str = ""


class ScenarioStap(_Deel):
    nr: str                                          # S01.2
    gebeurtenis: str
    moment: str = ""
    soort: str
    rechtsfeit: str = ""
    voor: list[ScenarioBetrekking] = []
    gevolgen: list[ScenarioGevolg] = []
    na: list[ScenarioBetrekking] = []
    bronnen: list[str] = []
    buiten: str = ""                                 # de reden, als de stap buiten het werkgebied valt
    toelichting: str = ""
    deelvragen: list[str] = []                       # G10d: "Deelvraag 2: …", de deelvragen waaraan de stap hangt


class Scenario(_Deel):
    """Een juridisch scenario (G10b; skill `references/juridisch-scenario.md`)."""
    sid: str
    naam: str
    happy: bool = False
    variant_van: str = ""
    afwijking: str = ""
    status: str
    rechtssubject: str = ""
    praktijkvoorbeeld: str = ""
    stappen: list[ScenarioStap] = []
    toelichting: str = ""
    door: Door = "analist"
    #: G10e: de laatste naspeling in één zin ("Nagespeeld op revisie 3 …"), leeg als het scenario nooit nagespeeld is.
    naspeling: str = ""
    #: G10e: de open signalen van 3c en *opnieuw naspelen*, als meldingen.
    signalen: list[str] = []


class Afbakening(_Deel):
    """De controle van 1e (G10d, `scenario_controle.controle`): wat geen tegenhanger heeft tussen deelvragen en
    gebeurtenissen. Leeg en `in_orde` als alles verbonden is of gemotiveerd buiten het werkgebied staat."""
    in_orde: bool = True
    deelvragen_zonder_stap: list[str] = []
    stappen_zonder_deelvraag: list[str] = []
    scenarios_zonder_happy: list[str] = []
    deelvragen_buiten_scenario: list[str] = []       # "Deelvraag 3: … — reden": gemotiveerd zonder gebeurtenis
    stappen_buiten_werkgebied: list[str] = []        # "S01.4 … — reden"
    # G10e: de onderbouwing van de stappen (`scenario_controle.onderbouwing`): elk rechtsfeit en elke rechtsbetrekking in
    # een toestand heeft een bron, elk rechtsfeit een rechtsgevolg. "S01.2 …", bij een rechtsbetrekking met de toestand.
    rechtsfeiten_zonder_bron: list[str] = []
    rechtsbetrekkingen_zonder_bron: list[str] = []
    rechtsfeiten_zonder_gevolg: list[str] = []


class DocumentCitaat(_Deel):
    """Een citaat uit een gedeeld eigen document, letterlijk van de pagina of het blok (`documenten_store.citaten_in`)."""
    vindplaats: str                                  # doc:<id>:p<n> of doc:<id>:b<n>
    plek: str                                        # "p. 3" of "blok 4"
    tekst: str


class GedeeldDocument(_Deel):
    """Een eigen document dat in het werkgebied gedeeld is (ADR-019, plan fase 5, besluit F3): nooit wettekst, daarom
    een eigen bijlage. Na verwijderen de grafsteen: `verwijderd_op` en geen citaten."""
    id: str
    titel: str
    bestandsnaam: str
    sha256: str
    geupload_op: str
    gedeeld_door: str
    verwijderd_op: str = ""
    citaten: list[DocumentCitaat] = []


class Rapport(_Deel):
    schema_naam: Literal["werkgebied-rapport-v5"] = SCHEMA
    versie: int = VERSIE
    stand: Stand
    document: Document
    voorblad: Voorblad
    samenvatting: Kerncijfers
    dossier: Dossier
    deelvragen: Deelvragen
    scenarios: list[Scenario] = []
    afbakening: Afbakening = Afbakening()
    wettekst: Wettekst
    begrippen: Begrippen
    afleidingsregels: list[Afleidingsregel] = []
    open_punten: list[OpenPunt] = []
    verantwoording: Verantwoording
    #: De bijlage *Eigen documenten* (ADR-019, 5e); None als eigen documenten op deze omgeving niet aanstaan: dan staat
    #: de bijlage er niet.
    eigen_documenten: list[GedeeldDocument] | None = None


def inhoud_hash(r: "Rapport") -> str:
    """De identiteit van de inhoud: SHA-256 over het document zonder `stand` (wanneer en door wie geëxporteerd) en zonder de hash
    zelf, als JSON met gesorteerde sleutels. Gelijke inhoud geeft dezelfde hash, op elk moment en voor elke exporteur; een
    andere annotatie, beoordeling, begrip of graafgegeven geeft een andere. De werkgebiedrevisie (`kenmerk`) ziet dat niet.
    Narekenen: zet `document.inhoud_hash` op "" en laat `stand` weg."""
    inhoud = r.model_dump(mode="json", exclude={"stand": True, "document": {"inhoud_hash"}})
    tekst = json.dumps(inhoud, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(tekst.encode()).hexdigest()


def kort(h: str) -> str:
    """De eerste twaalf tekens van de hash: genoeg om twee rapporten naast elkaar te herkennen."""
    return h.removeprefix("sha256:")[:12]


SCHEMA_PAD = Path(__file__).parent / "schemas" / f"{SCHEMA}.schema.json"


def json_schema() -> dict:
    """Het JSON-schema van het document; het bestand in `schemas/` is hieruit gemaakt en een test bewaakt dat."""
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": f"urn:wetsanalyse:schema:{SCHEMA}",
            **Rapport.model_json_schema()}


def schrijf_schema() -> None:
    SCHEMA_PAD.write_text(json.dumps(json_schema(), ensure_ascii=False, indent=2) + "\n")


_DOSSIER = {"aanleiding": "Aanleiding", "context": "Context", "doel": "Doel", "analysevraag": "Analysevraag",
            "praktijkvoorbeeld": "Praktijkvoorbeeld", "afbakening": "Afbakening", "gebeurtenis": "Gebeurtenis"}
DOSSIERVELDEN: tuple[DossierveldNaam, ...] = get_args(DossierveldNaam)
_WERKGEBIED_STATUS = {"in_voorbereiding": "In voorbereiding", "actief": "Actief", "afgerond": "Afgerond"}
_VOORTGANG = {"niet_gestart": "Nog niet gestart", "in_behandeling": "In behandeling",
              "voorlopig_afgerond": "Voorlopig afgerond", "beoordeeld": "Beoordeeld"}
_BRONROL = {"analyseren": "analyseren", "context": "context"}
_KANDIDAATROL = {"kern": "kernbepaling", "afhankelijkheid": "afhankelijkheid", "aanverwant": "aanverwant"}
_LIFECYCLE = {"voorgesteld": "voorstel, nog niet beoordeeld", "human_approved": "beoordeeld: akkoord",
              "edited": "beoordeeld: aangepast", "published": "beoordeeld: gepubliceerd",
              "rejected": "afgewezen", "reused": "hergebruikt, nog niet beoordeeld",
              "vervangen": "vervangen door een nieuwe ronde van Lex"}
_BEGRIPSTATUS = {"geaccordeerd": "Geaccordeerd", "concept": "Concept, nog niet geaccordeerd", "vervangen": "Vervangen"}
_KOPPELROL = {"duiding": "duidt dit begrip aan", "definitie": "ondersteunt de definitie", "context": "context"}
_BEOORDELING = {"open": "nog niet beoordeeld", "akkoord": "akkoord", "afgewezen": "afgewezen"}
_ACTUALITEIT = {"gewijzigd": "de passage veranderde", "verworpen": "de annotatie is verworpen",
                "verdwenen": "de annotatie bestaat niet meer"}
_OORDEEL = {"wel": "valt eronder", "niet": "valt er niet onder", "onzeker": "twijfel"}
_RELATIE = {"kwalificatie": "kwalificeert", "inclusie": "omvat", "uitsluiting": "omvat niet", "hierarchie": "heeft als soort",
            "verwant": "is verwant met", "opvolging": "wordt opgevolgd door"}
_DEFINITIE = {"letterlijk": "brondefinitie, letterlijk uit de wettekst", "samengesteld": "analysebegrip, samengesteld uit de wettekst",
              "geformuleerd": "analysebegrip, geformuleerd"}
_DEFINITIE_DOOR = {"lex": "voorgesteld door Lex", "analist": "door de analist"}
_MARKERINGSTAND = {"beoordeeld": "beoordeeld door een jurist", "voorstel": "voorstel, nog niet beoordeeld", "afgewezen": "afgewezen"}
_BESLUIT = {"status-gewijzigd": "status van het werkgebied gewijzigd",
            "bron-toegevoegd": "bron opgenomen in het werkgebied", "bron-verwijderd": "bron verwijderd uit het werkgebied",
            "bronselectie-opgenomen": "bron opgenomen bij een deelvraag", "bronselectie-uitgesloten": "bron uitgesloten bij een deelvraag",
            "bronselectie-losgekoppeld": "bron losgemaakt van een deelvraag",
            "kandidaat-opgenomen": "voorgestelde bron opgenomen", "kandidaat-uitgesloten": "voorgestelde bron uitgesloten",
            "bronselectie-afronden": "bronselectie afgerond", "bronselectie-heropenen": "bronselectie heropend",
            "bronselectie-heropend": "bronselectie heropend",
            "begrip-geaccordeerd": "begrip geaccordeerd", "begrip-heropend": "accordering van een begrip ingetrokken",
            "begrip-generiek": "begrip generiek gemaakt", "begrip-vervangen": "begrip vervangen", "begrip-opgevolgd": "begrip opgevolgd",
            "begrip-gecombineerd": "begrippen gecombineerd", "begrip-verwijderd": "begrip verwijderd",
            "relatie-vastgelegd": "relatie vastgelegd", "relatie-bevestigd": "relatie bevestigd", "relatie-afgewezen": "relatie afgewezen",
            "koppeling-bevestigd": "passage bij een begrip bevestigd",
            "voorstel-overgenomen": "voorstel van Lex overgenomen", "voorstel-afgewezen": "voorstel van Lex afgewezen",
            "regel-voorstel-overgenomen": "voorstel van Lex bij een regel overgenomen",
            "regel-voorstel-afgewezen": "voorstel van Lex bij een regel afgewezen",
            "groep-overgenomen": "betekenisgroep overgenomen", "groep-akkoord": "betekenisgroep akkoord bevonden",
            "open-punt-besloten": "keuze bij een open punt gemaakt", "open-punt-heropend": "keuze bij een open punt ingetrokken",
            "scenario-geaccordeerd": "scenario geaccordeerd", "scenario-nagespeeld": "scenario nagespeeld",
            "scenario-signaal-besloten": "signaal bij een scenario: hoort er niet in",
            "scenario-signaal-heropend": "besluit over een signaal bij een scenario ingetrokken"}
BESLUITEN = frozenset(_BESLUIT)
"""De audit-acties die een besluit zijn: die staan met datum en naam in het besluitenlog, de rest alleen geteld."""
_LEEG = "Niet ingevuld."
_ZONE = ZoneInfo("Europe/Amsterdam")
_MAANDEN = ("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober",
            "november", "december")

BLOK: tuple[Regel, ...] = ((BLOK_BEGIN, ""),)
BLOK_UIT: tuple[Regel, ...] = ((BLOK_EIND, ""),)


def datum_tijd(iso: str | None) -> str:
    """"7 november 2026, 14:03", in Nederlandse tijd."""
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    d = d.astimezone(_ZONE) if d.tzinfo else d
    return f"{datum(iso)}, {d:%H:%M}"


def datum(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    d = d.astimezone(_ZONE) if d.tzinfo else d
    return f"{d.day} {_MAANDEN[d.month - 1]} {d.year}"


def meervoud(n: int, een: str, meer: str) -> str:
    return f"{n} {een if n == 1 else meer}"


def alinea(tekst: str, stijl: str = "BodyText") -> list[Regel]:
    return [(stijl, a.strip()) for a in re.split(r"\n\s*\n", tekst) if a.strip()]


def _signaal(s: Signaal) -> str:
    if s.soort == "niet_in_dossier":
        return f"Niet in dit dossier: {s.label}. {s.reden}"
    if s.soort == "bron_veranderd":
        return f"De bron veranderde sinds de selectie: {s.label}."
    if s.soort == "toestand_onvolledig":
        return "De toestand per regeling kon niet worden gelezen: de vergelijking met de peildatum ontbreekt."
    if s.soort == "na_peildatum":
        return f"{s.label}: de tekst in dit dossier geldt pas sinds {datum(s.datum)}, na de peildatum. Hij kan afwijken van wat op de peildatum gold."
    if s.soort == "markeringen_veranderd":
        return meervoud(s.aantal, "markering staat op tekst die veranderde.", "markeringen staan op tekst die veranderde.")
    if s.soort == "passages_veranderd":
        return meervoud(s.aantal, "passage bij een begrip veranderde; toen en nu staan bij het begrip.",
                        "passages bij begrippen veranderden; toen en nu staan bij het begrip.")
    if s.soort == "opnieuw_bekijken":
        return "Opnieuw te bekijken na een wijziging van de scope: deelvraag " + ", ".join(map(str, s.nrs)) + "."
    if s.soort == "graaf_onvolledig":
        return ("De kennisgraaf gaf niet alle gegevens over de regelingen, hun opbouw of de verwijzingen; wat ontbreekt, staat niet in "
                "dit rapport. Een onvolledige lijst zegt dat bij de lijst zelf.")
    return "Het zoeken naar bronnen is onvolledig of verouderd; zie de bijlage Niet meegenomen."


def titelblad_regels(doc: Document, v: Voorblad, stand: Stand) -> list[Regel]:
    """Pagina 1: wat dit is, waarover, en in welke stand. De PDF tekent het als titelblad, Markdown als kop met een lijst."""
    status = _WERKGEBIED_STATUS.get(v.status, v.status) + (" · concept" if doc.concept else "")
    uit: list[Regel] = [(TITELBLAD + "titel", v.naam), (TITELBLAD + "soort", "Wetsanalyse · rapport van het werkgebied")]
    if v.analysevraag:
        uit.append((TITELBLAD + "vraag", v.analysevraag))
    uit += [(TITELBLAD + "rij", "Status: " + status), (TITELBLAD + "rij", f"Revisie: {v.revisie}"),
            (TITELBLAD + "rij", "Peildatum: " + (datum(v.peildatum) or "niet vastgelegd") + (" (de aanmaakdag)" if v.peildatum_standaard else "")),
            (TITELBLAD + "rij", "Stand van: " + datum_tijd(stand.op)), (TITELBLAD + "rij", "Kenmerk: " + doc.kenmerk)]
    if doc.inhoud_hash:
        uit.append((TITELBLAD + "rij", "Inhoudscode: " + kort(doc.inhoud_hash)))
    if v.thema:
        uit.append((TITELBLAD + "rij", "Thema: " + v.thema))
    if v.regelingen:
        uit.append((TITELBLAD + "regelingen", "Regelingen: " + " · ".join(r.citeertitel for r in v.regelingen)))
    uit.append((TITELBLAD + "voetnoot", "Een analyse-uitkomst volgens de methode Wetsanalyse, geen wettelijke definitie en geen "
                                        "juridisch oordeel. Lex stelt voor, de jurist beslist."))
    return uit


def bronstand_regels(v: Voorblad) -> list[Regel]:
    uit: list[Regel] = []
    if v.regelingen:
        uit.append(("Heading4", "Bronstand per regeling"))
        for r in v.regelingen:
            # De graaf zet een regeling zonder einde op 9999-12-31.
            tot = f" tot {datum(r.geldig_tot)}" if r.geldig_tot and r.geldig_tot < "9999" else ""
            vanaf = f"geldt vanaf {datum(r.geldig_vanaf)}{tot}" if r.geldig_vanaf else "geldigheid onbekend"
            wie = " · ".join(filter(None, [r.soort, r.verantwoordelijke and "verantwoordelijk: " + r.verantwoordelijke]))
            uit.append(("Meta", f"{r.citeertitel} ({r.bwb_id}{', ' + r.afkorting if r.afkorting else ''}): {vanaf}" + (f" · {wie}" if wie else "")))
    return uit


def signalen_regels(v: Voorblad) -> list[Regel]:
    if not v.signalen:
        return []
    return [("Heading4", "Let op"), *[("Waarschuwing", _signaal(s)) for s in v.signalen]]


def leeswijzer_regels() -> list[Regel]:
    """Hoe je het rapport leest: één keer de statussen, de herkomst en de klassen, zodat ze niet bij elk stuk terugkomen."""
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "2. Leeswijzer"),
                        ("BodyText", "Dit is een analyse-uitkomst volgens de methode Wetsanalyse, geen wettelijke definitie en geen "
                                     "juridisch oordeel. De wettekst is letterlijk overgenomen uit de kennisgraaf, die gevuld is uit "
                                     "de officiële publicatie. Bij elke bepaling staan de vindplaats en de bronreferentie (jci)."),
                        ("Heading4", "Wie stelde voor, wie besliste"),
                        ("BodyText", "Lex stelt voor, de jurist beslist. Beoordeeld of geaccordeerd betekent dat een jurist het "
                                     "bevestigde. Voorstel en concept zijn nog niet bevestigd. Afgewezen en uitgesloten zijn bewust "
                                     "niet meegenomen; ze staan in een bijlage, zodat niets stil verdwijnt."),
                        ("Heading4", "Opbouw"),
                        ("BodyText", "Hoofdstuk 3 tot en met 9 dragen de analyse: het werkgebied, de deelvragen met hun bronnen, de "
                                     "juridische scenario's, de analyse per bepaling, de begrippen, de afleidingsregels en de open punten. De bijlagen zijn naslag: de volledige begripskaarten, de "
                                     "diagrammen met begrippen, het bronnenregister, de contextbepalingen, de samenhang (verwijzingen), wat niet is meegenomen "
                                     "en de verantwoording."),
                        ("Heading4", "Diagrammen"),
                        ("BodyText", "Onder een bepaling met een rechtsbetrekking, rechtsfeit, afleidingsregel of voorwaarde staat "
                                     "het diagram van de methode (deelactiviteit 2c): die formulering in het midden, de partijen "
                                     "links, het voorwerp rechts, de voorwaarden erboven en de rest eronder, met op elke lijn de "
                                     "relatie. Een gestippelde lijn is een voorstel. Het diagram vat de lijst Relaties erboven samen; "
                                     "die lijst blijft leidend. Wat de methode verwacht en niet als relatie is vastgelegd, staat "
                                     "eronder."),
                        ("Heading4", "De klassen van het Juridisch Analyseschema"),
                        ("Meta", "Een markering draagt de kleur van haar klasse, en altijd ook de naam: de kleur is nooit de enige drager."),
                        ("Meta", "In de wettekst heeft een markering die geen andere omvat een vlak in haar kleur. Een markering die "
                                 "andere omvat, zoals een rechtsbetrekking over een hele zin, staat als streep onder de tekst. Het "
                                 "nummer staat waar een markering eindigt. In Markdown is het vlak vet en staat de omvattende "
                                 "markering tussen ⸢ en ⸣.")]
    uit += [(MARKERING + k, k) for k in JAS_KLASSEN_VOLGORDE]
    return uit


def colofon_regels(doc: Document, v: Voorblad, stand: Stand, verantwoording: Verantwoording) -> list[Regel]:
    """Pagina 2: wat het document is, wie het opstelde en waar de tekst vandaan komt."""
    status = _WERKGEBIED_STATUS.get(v.status, v.status) + (" · concept" if doc.concept else "")
    uit: list[Regel] = [(PAGINA, ""), ("Heading4", "Colofon"),
                        ("Meta", "Titel: " + doc.titel),
                        ("Meta", "Kenmerk: " + doc.kenmerk),
                        ("Meta", "Inhoudscode: " + (doc.inhoud_hash or "niet berekend")
                         + " (SHA-256 over de inhoud, zonder het exportmoment: gelijke inhoud, gelijke code)"),
                        ("Meta", "Werkgebied: " + doc.werkgebied_id),
                        ("Meta", f"Status: {status} · revisie {v.revisie}"),
                        ("Meta", "Peildatum: " + (datum(v.peildatum) or "niet vastgelegd") + (" (de aanmaakdag)" if v.peildatum_standaard else "")),
                        *([("Meta", "Thema: " + v.thema)] if v.thema else []),
                        ("Meta", f"Stand van {datum_tijd(stand.op)}, geëxporteerd door {stand.door}."),
                        ("Meta", "Opgesteld door: " + verantwoording.aangemaakt_door)]
    if verantwoording.juristen:
        uit.append(("Meta", "Markeringen beoordeeld door: " + ", ".join(verantwoording.juristen)))
    if verantwoording.accordeurs:
        uit.append(("Meta", "Begrippen geaccordeerd door: " + ", ".join(verantwoording.accordeurs)))
    uit += [("Meta", "Opgesteld met Lex, het wetsanalyseplatform. Lex stelt voor, de jurist beslist."),
            ("Meta", "Wettekst: de BWB-kennisgraaf, gevuld uit de officiële publicatie op wetten.overheid.nl. "
                     "De toestand per regeling staat in het rapport."),
            ("Meta", "Dit rapport is een analyse-uitkomst volgens de methode Wetsanalyse, geen wettelijke definitie en geen "
                     "juridisch oordeel.")]
    return [*uit, *bronstand_regels(v)]


def _tellingen(t: list[Telling], labels: dict[str, str]) -> str:
    return ", ".join(f"{labels.get(x.code, x.code)}: {x.aantal}" for x in t) or "geen"


def samenvatting_regels(k: Kerncijfers, v: Voorblad, d: Deelvragen) -> list[Regel]:
    """De kern op één pagina: de vraag, de cijfers en wat een lezer eerst moet weten."""
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "1. Samenvatting")]
    if v.analysevraag:
        uit += [("Heading4", "Analysevraag"), *alinea(v.analysevraag)]
    uit += signalen_regels(v)
    uit += [("Heading4", "Kerncijfers"),
            ("BodyText", "Deelvragen – " + _tellingen(k.deelvragen, _VOORTGANG)),
            ("BodyText", "Bronnen – " + _tellingen(k.bronnen, {"analyseren": "te analyseren", "context": "context"})),
            ("BodyText", "Markeringen – " + _tellingen(k.markeringen, _MARKERINGSTAND)),
            ("BodyText", "Begrippen – " + _tellingen(k.begrippen, {s: t.split(",")[0].lower() for s, t in _BEGRIPSTATUS.items()}))]
    if d.deelvragen and d.modus != "analysevraag":
        uit.append(("Heading4", "Stand per deelvraag"))
        uit += [("BodyText", f"{x.nr}. {'Opnieuw bekijken' if x.opnieuw_bekijken else _VOORTGANG.get(x.status, x.status)} – {x.vraag}")
                for x in d.deelvragen]
    return uit


def _voorbeelden_regels(d: Dossier, veldtekst: str) -> list[Regel]:
    """G7: het praktijkvoorbeeld, of bij meer de lijst van gangbaar naar zeldzaam (het eerste is het meest gangbare)."""
    lijst = d.praktijkvoorbeelden or ([veldtekst] if veldtekst else [])
    if len(lijst) <= 1:
        return [("Heading4", _DOSSIER["praktijkvoorbeeld"]), *(alinea(lijst[0]) if lijst else [("Meta", "Niet ingevuld.")])]
    uit: list[Regel] = [("Heading4", "Praktijkvoorbeelden"),
                        ("Meta", "Van gangbaar naar zeldzaam; het eerste is het meest gangbare.")]
    for n, tekst in enumerate(lijst, start=1):
        uit += alinea(f"{n}. {tekst}")
    return uit


def dossier_regels(d: Dossier) -> list[Regel]:
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "3. Werkgebied")]
    for v in d.velden:
        if v.veld == "praktijkvoorbeeld":
            uit += _voorbeelden_regels(d, v.tekst)
            continue
        uit.append(("Heading4", _DOSSIER[v.veld]))
        uit += alinea(v.tekst) or [("Meta", "Niet ingevuld.")]
    if d.praktijkvoorbeelden and all(v.veld != "praktijkvoorbeeld" for v in d.velden):
        uit += _voorbeelden_regels(d, "")
    if d.zoekbereik:
        uit.append(("Heading4", "Zoekbereik"))
        uit += [("BodyText", f"{r.label or r.bwb_id} ({r.bwb_id})") for r in d.zoekbereik]
    return uit


ZONDER_ONDERWERP = "Zonder onderwerp"
_DEELVRAAGSOORT = {"direct": "draagt direct bij aan de analysevraag", "begrippenkader": "over het begrippenkader"}


def _per_onderwerp(vragen: list[Deelvraag]) -> list[tuple[str, list[Deelvraag]]]:
    """G17: de deelvragen gegroepeerd op onderwerp, in de volgorde van hun eerste deelvraag; zonder onderwerp achteraan.
    Zonder enig onderwerp één groep zonder kop."""
    if not any(v.onderwerp for v in vragen):
        return [("", vragen)]
    groepen: dict[str, list[Deelvraag]] = {}
    for v in vragen:
        groepen.setdefault(v.onderwerp, []).append(v)
    zonder = groepen.pop("", [])
    return [*groepen.items(), *([(ZONDER_ONDERWERP, zonder)] if zonder else [])]


def deelvragen_regels(d: Deelvragen) -> list[Regel]:
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "4. Deelvragen en bronnen")]
    for onderwerp, vragen in _per_onderwerp(d.deelvragen):
        if onderwerp:
            uit.append(("Heading2", onderwerp))
        uit += [r for v in vragen for r in _deelvraag_regels(d, v, "Heading3" if onderwerp else "Heading2")]
    return uit


def _deelvraag_regels(d: Deelvragen, v: Deelvraag, kop: str) -> list[Regel]:
    uit: list[Regel] = [*BLOK, (kop, "Analysevraag" if d.modus == "analysevraag" else f"Deelvraag {v.nr}"),
                        ("BodyText", v.vraag)]
    if d.modus != "analysevraag":
        if v.soort != "direct":  # de standaard noemen we niet: één regel per deelvraag die niets zegt
            uit.append(("Meta", "Soort: " + _DEELVRAAGSOORT.get(v.soort, v.soort)))
        if v.stappen:
            uit.append(("Meta", "Gebeurtenissen: " + "; ".join(v.stappen)))
        if v.buiten_scenario:
            uit.append(("Meta", f"Zonder gebeurtenis: {v.buiten_scenario}"))
    stand = "Opnieuw bekijken" if v.opnieuw_bekijken else _VOORTGANG.get(v.status, v.status)
    uit.append(("Meta", f"Stand: {stand} · {meervoud(len(v.bronnen), 'bron', 'bronnen')}"))
    if v.opnieuw_bekijken:
        uit.append(("Waarschuwing", "De scope veranderde na het afronden; deze deelvraag moet opnieuw bekeken worden."))
    uit += [("Waarschuwing", "Open punt: " + p) for p in v.open_punten]
    for b in v.bronnen:
        uit += [("BodyText", f"{b.vindplaats.label} · {_BRONROL.get(b.rol, b.rol)}" + (f": {b.reden}" if b.reden else "")),
                ("Meta", _verwijzing(b.vindplaats))]
        if herkomst := _bronherkomst(b):
            uit.append(("Meta", herkomst))
    if v.niet_gekozen:
        uit.append(("Meta", meervoud(v.niet_gekozen, "voorstel van Lex is niet gekozen.", "voorstellen van Lex zijn niet gekozen.")))
    uit += BLOK_UIT
    return uit


_VOORGESTELD = {"lex": "voorgesteld door Lex", "analist": "zelf genoemd"}


def _bronherkomst(b: DeelvraagBron) -> str:
    """'Opgenomen door X, voorgesteld door Lex.' – wie besloot en wie voorstelde, nooit als reden vermomd."""
    delen = [f"Opgenomen door {b.besloten_door}" if b.besloten_door else "", _VOORGESTELD.get(b.voorgesteld_door, "")]
    tekst = ", ".join(d for d in delen if d)
    return (tekst[0].upper() + tekst[1:] + ".") if tekst else ""


def niet_meegenomen_regels(d: Deelvragen, w: Wettekst, b: Begrippen) -> list[Regel]:
    """Bijlage: wat bewust niet meedoet, en wat nog open staat. Het staat apart, zodat het de analyse niet vertroebelt."""
    uit: list[Regel] = []
    uit.append(("Heading2", "Uitgesloten bronnen"))
    if not d.uitgesloten:
        uit.append(("Meta", "Er zijn geen bronnen uitgesloten."))
    for u in d.uitgesloten:
        waar = "alle deelvragen" if u.overal else "deelvraag " + ", ".join(map(str, u.nrs))
        uit.append(("BodyText", f"{u.vindplaats.label} · uitgesloten voor {waar}" + (f" door {u.besloten_door}" if u.besloten_door else "")
                    + f". Reden: {u.reden or 'niet vastgelegd'}"))
        uit.append(("Meta", _verwijzing(u.vindplaats)))

    uit.append(("Heading2", "Open voorstellen van Lex voor deelvragen en bronnen"))
    if not d.open_vragen and not d.open_bronnen:
        uit.append(("Meta", "Er staan geen voorstellen open."))
    else:
        uit.append(("Meta", "Hierover is nog geen besluit genomen; ze horen niet tot de analyse."))
    uit += [("Voorstel", "Voorstel voor een deelvraag: " + v) for v in d.open_vragen]
    for k in d.open_bronnen:
        waar = f" · deelvraag {', '.join(map(str, k.nrs))}" if k.nrs else " · bij geen deelvraag"
        uit.append(("Voorstel", f"Voorstel voor een bron: {k.vindplaats.label} · {_KANDIDAATROL.get(k.rol, k.rol)}{waar}"))
        uit.append(("Meta", _verwijzing(k.vindplaats)))

    if d.zoekdekking:
        uit.append(("Heading2", "Zoekdekking"))
        uit.append(("BodyText", "Lex heeft gezocht"
                    + (", maar niet alles kon worden doorzocht: " + ", ".join(d.zoekdekking.onvolledig) + "." if d.zoekdekking.onvolledig else ".")))
        if d.zoekdekking.verouderd:
            uit.append(("Waarschuwing", "Het werkgebied veranderde na het zoeken."))
        if d.zoekdekking.reden:
            uit.append(("Meta", d.zoekdekking.reden))


    uit += [(PAGINA, ""), ("Heading2", "Afgewezen markeringen"),
            ("Meta", "Deze markeringen verwierp een jurist; ze horen niet tot de analyse." if w.afgewezen else "Er zijn geen markeringen afgewezen.")]
    for m in w.afgewezen:
        uit += _markering(m)
    uit += [("Heading2", "Afgewezen relaties"),
            ("Meta", "Deze relaties wees een jurist af; ze tellen niet mee in de analyse en het regelskelet."
             if w.afgewezen_relaties else "Er zijn geen relaties afgewezen.")]
    for r in w.afgewezen_relaties:
        plek = f" · plek {r.volgorde}" if r.volgorde is not None else ""
        uit.append(("BodyText", f"{_eind(r.van)} {r.leesvorm} {_eind(r.naar)}{plek}"))
        uit.append(("Meta", _stand(r.lifecycle, r.veranderd) + (f" · {r.toelichting}" if r.toelichting else "")
                    + " · Reden van afwijzing: " + (r.reden_afwijzing or "niet vastgelegd")))
    uit += [(PAGINA, ""), *open_begrippen_regels(b)]
    return uit


def _verwijzing(v: Vindplaats) -> str:
    """De bronreferentie: de jci, met de bron-IRI als terugval."""
    return v.jci or v.iri


def _herkomst(h: Herkomst) -> str:
    if not h.besloten_door:
        delen = ["door een jurist zelf gemarkeerd" if h.herkomst == "mens" else "geen spoor bewaard"]
    elif h.terugval:
        delen = [f"{h.besloten_door} – de jurist kiest uit de mogelijke klassen"]
    else:
        delen = [f"voorgesteld door Lex ({h.besloten_door})"]
    if h.twijfel:
        delen.append("twijfel: " + ", ".join(h.twijfel))
    if h.gedegradeerd:
        delen.append("zonder zinsontleding beoordeeld")
    if h.jurist:
        delen.append(re.sub(r"\d{4}-\d{2}-\d{2}T\S+", lambda m: datum(m[0]), h.jurist))
    return "Herkomst: " + "; ".join(delen) + "."


def _markering(m: Markering, eigen_iri: str = "", in_tekst: bool = False) -> list[Regel]:
    """Eén markering. Staat ze gemarkeerd in de wettekst erboven (`in_tekst`), dan draagt ze haar nummer en komt het citaat niet nog
    eens: de tekst staat er al, met dezelfde kleur en hetzelfde nummer."""
    # Een terugval draagt geen klasse: zeg dat, en noem de keuze.
    kop = m.klasse or "Nog geen klasse (" + ", ".join(m.alternatieven) + ")"
    if m.subtype.strip():
        kop += f", {m.subtype.strip()}"
    nummer = f"{m.nr} · " if m.nr else ""
    uit: list[Regel] = [*BLOK, (MARKERING + m.klasse, f"{nummer}{kop} · {_LIFECYCLE.get(m.lifecycle, m.lifecycle)}")]
    if not in_tekst:
        uit.append(("Citaat", f"“{m.tekst}”"))
    uit += [("Meta", f"Vindplaats: {v.label} · {_verwijzing(v)}") for v in m.vindplaatsen if v.iri != eigen_iri]
    if m.toelichting:
        uit.append((TOELICHTING, m.toelichting))
    uit.append(("Meta", _herkomst(m.herkomst)))
    if m.reden_afwijzing:
        uit.append(("Meta", "Reden van afwijzing: " + m.reden_afwijzing))
    uit += [("Waarschuwing", f"Brontekst gewijzigd bij {a.plek}. Toen: “{a.toen}” Nu: “{a.nu}”") for a in m.afwijkingen]
    if m.verouderd and not m.afwijkingen:
        uit.append(("Waarschuwing", "Verouderd: de bepaling veranderde na het annoteren."))
    if m.deels_buiten:
        uit.append(("Meta", "Deze markering valt deels buiten de bronselectie."))
    uit += BLOK_UIT
    if m.regelskelet is not None:
        uit += regelskelet_regels(m)
    return uit


def _eind(e: RelatieEind) -> str:
    """Een kant van een relatie: het nummer in deze bepaling, de tekst letterlijk, de klasse en waar ze staat als dat elders is."""
    if not e.bestaat:
        return "een markering die niet meer bestaat"
    if e.soort == "bron":
        return f"{e.tekst} (een hele bepaling" + (f", {e.elders}" if e.elders else "") + ")"
    nummer = f"{e.nr} · " if e.nr else ""
    soort = ", impliciete partij" if e.soort == "impliciet" else ""
    waar = f", in {e.elders}" if e.elders else ""
    voorstel = ", nog een voorstel van Lex" if e.soort == "element" and e.lifecycle in _ONBEOORDEELD else ""
    return f"{nummer}“{e.tekst}” ({e.klasse}{soort}{waar}{voorstel})"


#: Een markering waarover nog geen jurist besliste.
_ONBEOORDEELD = frozenset({"voorgesteld", "reused"})


def _stand(lifecycle: str, veranderd: bool, *einden: RelatieEind) -> str:
    """De stand van een relatie. Akkoord op een relatie keurt haar eindpunten niet goed (ADR-011, WA TRM H1): staat een
    eindpunt nog als voorstel, dan heet ze vastgelegd en niet "beoordeeld: akkoord"."""
    open_eind = any(e.soort == "element" and e.lifecycle in _ONBEOORDEELD for e in einden)
    tekst = "vastgelegd; een eindpunt is nog een voorstel van Lex" if lifecycle == "human_approved" and open_eind \
        else _LIFECYCLE.get(lifecycle, lifecycle)
    return tekst + (" · veranderd na het vastleggen, opnieuw beoordelen" if veranderd else "")


def _deel(label: str, d: Skeletdeel, regel: RelatieEind | None = None) -> Regel:
    einden = (d.eind, regel) if regel is not None else (d.eind,)
    return ("BodyText", f"{label}: {_eind(d.eind)} · {_stand(d.lifecycle, d.veranderd, *einden)}")


def _op_volgorde(label: str, d: Skeletdeel, regel: RelatieEind | None = None) -> Regel:
    return _deel(f"{label} {d.volgorde}" if d.volgorde is not None else f"{label} (zonder volgorde)", d, regel)


def regelskelet_regels(m: Markering) -> list[Regel]:
    """Het regelskelet van een afleidingsregel, als lijst: wat ontbreekt staat er met zoveel woorden bij."""
    k = m.regelskelet
    if k is None:  # geen assert: die valt weg onder `python -O`
        raise ValueError("regelskelet_regels vraagt een markering met een regelskelet")
    nummer = f"{m.nr} · " if m.nr else ""
    zelf = RelatieEind(nr=m.nr, klasse=m.klasse, tekst=m.tekst, lifecycle=m.lifecycle)
    uit: list[Regel] = [*BLOK, ("Heading4", f"Regelskelet bij {nummer}“{m.tekst}”"),
                        ("Meta", "Uit de vastgelegde relaties; een afgewezen relatie telt niet mee (zie de bijlage Afgewezen relaties).")]
    uit += [_deel("Uitvoer", d, zelf) for d in k.uitvoer] or [("Meta", "Geen uitvoer vastgelegd.")]
    if len(k.uitvoer) > 1:
        uit.append(("Waarschuwing", f"Een afleidingsregel heeft precies één uitvoer; hier zijn er {len(k.uitvoer)} vastgelegd."))
    uit += [_op_volgorde("Invoer", d, zelf) for d in k.invoer] or [("Meta", "Geen invoer vastgelegd.")]
    for o in k.operatoren:
        uit.append(_deel("Operator", o.operator, zelf))
        uit += [_op_volgorde("Operand", d, o.operator.eind) for d in o.operanden] or [("Meta", "Geen operanden vastgelegd.")]
    if not k.operatoren:
        uit.append(("Meta", "Geen operatoren vastgelegd."))
    uit += [_deel("Voorwaarde", d, zelf) for d in k.voorwaarden] or [("Meta", "Geen voorwaarden vastgelegd.")]
    for p in k.parameters:
        uit.append(_deel("Parameter", p.parameter, zelf))
        uit += [_deel("Waarde", d, p.parameter.eind) for d in p.waarden] or [("Meta", "Geen waarde vastgelegd.")]
    if not k.parameters:
        uit.append(("Meta", "Geen parameters vastgelegd."))
    uit += [_deel("Tijd", d, zelf) for d in k.tijd] or [("Meta", "Geen tijdsaanduiding vastgelegd.")]
    uit += [_deel("Uitzondering op deze regel" if d.inkomend else "Maakt een uitzondering op", d, zelf) for d in k.uitzonderingen] \
        or [("Meta", "Geen uitzonderingen vastgelegd.")]
    uit += [_deel("Vindt toepassing op deze regel" if d.inkomend else "Vindt toepassing op", d, zelf) for d in k.toepassing] \
        or [("Meta", "Geen toepassing vastgelegd.")]
    return [*uit, *BLOK_UIT]


def relaties_regels(relaties: list[Markeringsrelatie]) -> list[Regel]:
    """De relaties bij een bepaling, als lijst en nooit als tabel."""
    if not relaties:
        return []
    uit: list[Regel] = [("Heading4", "Relaties")]
    for r in relaties:
        plek = f" · plek {r.volgorde}" if r.volgorde is not None else ""
        uit.append(("BodyText", f"{_eind(r.van)} {r.leesvorm} {_eind(r.naar)}{plek}"))
        uit.append(("Meta", _stand(r.lifecycle, r.veranderd, r.van, r.naar) + (f" · {r.toelichting}" if r.toelichting else "")
                    + (f" · Reden van afwijzing: {r.reden_afwijzing}" if r.reden_afwijzing else "")))
    return uit


def diagram_regels(d: Diagram) -> list[Regel]:
    """Het diagram rond een centrale markering (deelactiviteit 2c), met wat de methode verwacht en niet is vastgelegd.
    Het model gaat als JSON mee: de PDF tekent het, Markdown maakt er een Mermaid-blok van. De relatielijst erboven blijft
    leidend."""
    nr = f" {d.nr}" if d.nr else ""
    uit: list[Regel] = [*BLOK, ("Heading4", f"Diagram rond {d.klasse.lower()}{nr}"),
                        (DIAGRAM, d.model_dump_json())]
    if d.ontbreekt:
        uit.append(("Meta", "Niet als relatie vastgelegd: " + ", ".join(d.ontbreekt) + "."))
    return [*uit, *BLOK_UIT]


def wettekst_regels(w: Wettekst) -> list[Regel]:
    """Per regeling, in de volgorde van de bronboom, elke bronnode één keer met haar markeringen eronder."""
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "6. Analyse per bepaling"),
                        ("BodyText", f"{meervoud(w.markeringen, 'markering', 'markeringen')}, waarvan {w.beoordeeld} "
                                     f"beoordeeld door een jurist; {len(w.afgewezen)} afgewezen.")]
    if w.weggelaten_voorstellen:
        uit.append(("Meta", meervoud(w.weggelaten_voorstellen, "voorstel van Lex staat", "voorstellen van Lex staan")
                    + " niet in dit rapport: het toont alleen wat een jurist beoordeelde. Exporteer met voorstellen om ze te zien."))
    uit += [("Meta", f"{k.klasse or 'Nog geen klasse'}: {k.aantal}") for k in w.per_klasse]
    for r in w.regelingen:
        uit += [(PAGINA, ""), ("Heading2", r.titel)]
        plaats = None
        for a in r.artikelen:
            if a.plaats and a.plaats != plaats:
                uit.append((PLAATS, _plaats(a.plaats)))
            plaats = a.plaats
            uit.append(("Heading3", a.kop))
            uit += _artikelmeta(a)
            for b in a.bepalingen:
                uit += _bepaling(b)
    for o in w.onbereikbaar:
        uit += [("Heading3", o.label), ("Waarschuwing", f"De tekst ontbreekt: {o.reden}")]
    if w.buiten_tekst:
        uit += [(PAGINA, ""), ("Heading2", "Markeringen buiten de getoonde tekst")]
        for m in w.buiten_tekst:
            uit += _markering(m)
    if any(r.context for r in w.regelingen):
        uit.append(("Meta", "De contextbepalingen zonder markering staan in de bijlage Contextbepalingen."))
    return uit


_SOORT = {"Hoofdstuk": "Hoofdstuk", "Titeldeel": "Titel", "Afdeling": "Afdeling", "Paragraaf": "§", "Divisie": "", "Bijlage": "Bijlage",
          "Artikel": "Artikel"}


def _plaats(plaats: list[Structuurdeel]) -> str:
    """"Hoofdstuk 2 – Uitbetaling › § 3 – Rekening": de opbouw boven een artikel, uit de bronboom met de titels uit de graaf."""
    delen = []
    for d in plaats:
        naam = " ".join(filter(None, [_SOORT.get(d.soort, d.soort), d.nummer])) or d.soort
        delen.append(f"{naam} – {d.titel}" if d.titel else naam)
    return " › ".join(delen)


def _publicatie(bron: str) -> str:
    m = re.fullmatch(r"(Stb|Stcrt|Trb)\.\s*(\d{4})-(\d+)", bron)
    return f"{m[1]}. {m[2]}, {m[3]}" if m else bron


def _artikelmeta(a: Artikel) -> list[Regel]:
    delen = []
    if a.inwerking:
        delen.append(f"in werking sinds {datum(a.inwerking)}")
    if a.gewijzigd_bij:
        delen.append(f"laatst gewijzigd bij {_publicatie(a.gewijzigd_bij)}")
    tekst = " · ".join(delen)
    return [("Meta", tekst[:1].upper() + tekst[1:] + ".")] if delen else []


def _bepaling(b: Bepaling) -> list[Regel]:
    uit: list[Regel] = [("Meta", f"{b.vindplaats.label} · rol {_BRONROL.get(b.rol, b.rol)} · {_verwijzing(b.vindplaats)}")]
    if b.bron_gewijzigd:
        uit.append(("Waarschuwing", "Deze bron veranderde sinds de selectie."))
    if b.tekst:
        if b.spans:
            # De markeringen gaan als eigen regel vlak vóór het citaat mee; zo blijft elke regel (stijl, tekst).
            uit.append((SPANS, json.dumps([[x.start, x.eind, x.nr, x.klasse] for x in b.spans], ensure_ascii=False)))
        uit.append(("Citaat", b.tekst))
    in_tekst = {x.nr for x in b.spans}
    for m in b.markeringen:
        uit += _markering(m, b.vindplaats.iri, m.nr in in_tekst)
    uit += relaties_regels(b.relaties)
    for d in b.diagrammen:
        uit += diagram_regels(d)
    uit += [("Meta", _verwijst(v)) for v in b.verwijzingen]
    return uit


def _verwijst(v: Verwijzing) -> str:
    return (f"Verwijst naar {v.naar.label}" + (f" (“{v.anker}”)" if v.anker else "")
            + (" · in dit dossier" if v.in_dossier else "") + ("" if v.in_graaf else " · niet in de kennisgraaf"))


def samenhang_regels(w: Wettekst) -> list[Regel]:
    """Bijlage: de verwijzingen uit het dossier, eerst die binnen het dossier blijven, dan die naar buiten wijzen."""
    uit: list[Regel] = [("Meta", "Uit de kennisgraaf: de verwijzingen die vertrekken uit een bepaling in dit dossier, met de verwijzende "
                                 "tekst letterlijk. Verwijzingen naar deze bepalingen vanuit andere regelingen staan er niet in.")]
    if not w.verwijzingen_volledig:
        uit.append(("Waarschuwing", "Deze lijst is onvolledig: de kennisgraaf gaf meer verwijzingen dan het rapport opneemt. "
                                    "De aantallen hieronder zijn dus een ondergrens."))
    for binnen, kop in ((True, "Binnen het dossier"), (False, "Naar buiten het dossier")):
        groep = [v for v in w.verwijzingen if v.in_dossier == binnen]
        uit.append(("Heading2", f"{kop} ({'' if w.verwijzingen_volledig else 'minstens '}{len(groep)})"))
        if not groep:
            uit.append(("Meta", "Geen."))
        for v in groep:
            uit += [*BLOK, ("BodyText", f"{v.van.label} → {v.naar.label}")]
            if v.anker:
                uit.append(("Citaat", f"“{v.anker}”"))
            uit += [("Meta", _verwijzing(v.naar)), *BLOK_UIT]
    return uit


def context_regels(w: Wettekst) -> list[Regel]:
    """Bijlage: de tekst van de bepalingen die alleen context geven. Ze dragen geen markering, dus ze horen niet in de analyse."""
    uit: list[Regel] = [("Meta", "Bepalingen die als context zijn opgenomen en geen markering dragen, letterlijk uit de bron.")]
    regelingen = [r for r in w.regelingen if r.context]
    if not regelingen:
        uit.append(("Meta", "Er zijn geen contextbepalingen zonder markering."))
    for r in regelingen:
        uit.append(("Heading2", r.titel))
        for a in r.context:
            if a.plaats:
                uit.append((PLAATS, _plaats(a.plaats)))
            uit.append(("Heading3", a.kop))
            uit += _artikelmeta(a)
            for b in a.bepalingen:
                uit += _bepaling(b)
    return uit


def _passage(p: Passage) -> list[Regel]:
    uit: list[Regel] = [("Citaat", f"“{p.tekst}”"),
                        ("Meta", " · ".join(filter(None, [p.vindplaats.label, _verwijzing(p.vindplaats), p.klasse, _KOPPELROL.get(p.rol, p.rol),
                                                          "passage " + _BEOORDELING.get(p.beoordeling, p.beoordeling),
                                                          None if p.annotatie_beoordeeld else "annotatie nog niet beoordeeld"])))]
    if p.motivatie:
        uit.append(("Meta", "Motivatie: " + p.motivatie))
    if p.beoordeeld_door:
        uit.append(("Meta", f"Beoordeeld door {p.beoordeeld_door} op {datum(p.beoordeeld_op)}."))
    if p.actualiteit != "actueel":
        uit.append(("Waarschuwing", f"Na bevestiging: {_ACTUALITEIT.get(p.actualiteit, p.actualiteit)}. Toen: “{p.tekst}”"
                    + (f" Nu: “{p.nu}”" if p.nu is not None else "")))
    return uit


def _validatie_regels(v: Validatie) -> list[Regel]:
    """De stempel: wie en wanneer, waarmee (alleen bij een validatie van vóór 17 dec 2026) en de toelichting."""
    met = f", met {v.waarmee}" if v.waarmee else ""
    uit: list[Regel] = [("Meta", f"Gevalideerd door {v.door} op {datum(v.op)}{met}.")]
    if v.toelichting:
        uit.append(("BodyText", f"Toelichting bij de validatie: {v.toelichting}"))
    return uit


def _begrip(b: Begrip) -> list[Regel]:
    """Eén begrip op een eigen pagina: elke pagina heeft dezelfde kopjes in dezelfde volgorde, ook als er niets staat."""
    meta = [_BEGRIPSTATUS.get(b.status, b.status)]
    if b.validatie:
        meta.append("gevalideerd")
    if b.generiek:
        meta.append("generiek begrip, gebruikt in dit werkgebied")
    uit: list[Regel] = [(BEGRIP, b.naam), ("Meta", " · ".join(meta))]
    if b.alternatieve_termen:
        uit.append(("BodyText", "Ook genoemd: " + ", ".join(b.alternatieve_termen)))
    if b.kenmerk_van:
        uit.append(("BodyText", f"Kenmerk van: {b.kenmerk_van}"))

    uit.append(("Heading4", "Definitie"))
    if b.definitie.strip():
        aard = [_DEFINITIE.get(b.definitie_herkomst, "definitie"), _DEFINITIE_DOOR.get(b.definitie_door, "")]
        uit += [("Citaat" if b.definitie_herkomst == "letterlijk" else "BodyText", b.definitie), ("Meta", ", ".join(filter(None, aard)) + ".")]
        if b.definitie_vindplaats:
            uit.append(("Meta", f"Vindplaats: {b.definitie_vindplaats.label} · {_verwijzing(b.definitie_vindplaats)}"))
    else:
        uit.append(("Meta", _LEEG))
    uit += [("Heading4", "Uitleg"), *(alinea(b.uitleg) or [("Meta", _LEEG)])]
    uit += [("Heading4", "Toelichting"), *(alinea(b.toelichting) or [("Meta", _LEEG)])]
    uit.append(("Heading4", "Voorbeelden"))
    uit += [("BodyText", f"{_OORDEEL.get(v.oordeel, v.oordeel).capitalize()}: {v.tekst}"
                         + (f" – {v.toelichting}" if v.toelichting else "")) for v in b.voorbeelden] or [("Meta", _LEEG)]

    uit.append(("Heading4", "Interpretatiebronnen"))
    uit += [("BodyText", _interpretatiebron(x)) for x in b.interpretatiebronnen] or [("Meta", "Geen interpretatiebronnen vastgelegd.")]

    uit.append(("Heading4", "Waarop de definitie rust"))
    if b.fragmenten:
        if b.onderbouwing_aangepast:
            uit.append(("Meta", "De analist paste de definitie aan; deze fragmenten waren het vertrekpunt."))
        for f in b.fragmenten:
            uit += [("Citaat", f"“{f.tekst}”"), ("Meta", f"{f.vindplaats.label} · {_verwijzing(f.vindplaats)}")]
    else:
        uit.append(("Meta", "Geen fragmenten vastgelegd."))

    uit.append(("Heading4", "Passages"))
    if b.passages:
        uit.append(("Meta", meervoud(len(b.passages), "passage", "passages")))
        for p in b.passages:
            uit += _passage(p)
    else:
        uit.append(("Meta", "Geen passages gekoppeld."))

    uit.append(("Heading4", "Relaties"))
    uit += [("BodyText", f"{r.van} {_RELATIE.get(r.type, r.type)} {r.naar}" + (f": {r.toelichting}" if r.toelichting else ""))
            for r in b.relaties] or [("Meta", "Geen relaties vastgelegd.")]

    uit.append(("Heading4", "Nog open"))
    uit += [("Waarschuwing", p) for p in b.open_punten] or [("Meta", "Geen open punten.")]

    uit.append(("Heading4", "Beoordeling"))
    if b.status == "geaccordeerd":
        uit.append(("Meta", f"Geaccordeerd door {b.geaccordeerd_door} op {datum(b.geaccordeerd_op)}" + (f". Reden: {b.reden}" if b.reden else ".")))
        if b.validatie:
            uit += _validatie_regels(b.validatie)
    elif b.vervangen:
        uit.append(("Meta", "Vervangen door een opvolger; dit begrip is alleen nog te lezen."))
    else:
        uit.append(("Meta", "Nog niet geaccordeerd."))
    return uit


_INTERPRETATIEBRON = {"wetsgeschiedenis": "Wetsgeschiedenis", "jurisprudentie": "Jurisprudentie", "beleid": "Beleid",
                      "literatuur": "Literatuur"}


def _interpretatiebron(x: Interpretatiebron) -> str:
    kop = f"{_INTERPRETATIEBRON.get(x.soort, x.soort)}: {x.vindplaats}"
    extra = [x.instantie] if x.instantie else []
    if x.onherroepelijk:
        extra.append(f"onherroepelijk: {x.onherroepelijk}")
    if extra:
        kop += f" ({', '.join(extra)})"
    return kop + (f". {x.duiding}" if x.duiding else "")


def begrippenlijst_regels(d: Begrippen) -> list[Regel]:
    """Hoofdstuk 7: de geaccordeerde begrippen met hun definitie. De volledige kaarten staan in de bijlage."""
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "7. Begrippen"),
                        ("Meta", "Begrippen zijn analyse-uitkomsten van dit werkgebied, geen wettelijke definities.")]
    akkoord = [b for b in d.begrippen if b.status == "geaccordeerd"]
    if not akkoord:
        uit.append(("Meta", "Er zijn nog geen geaccordeerde begrippen."))
    for b in akkoord:
        uit += [*BLOK, ("Heading4", b.naam)]
        if b.definitie.strip():
            uit.append(("Citaat" if b.definitie_herkomst == "letterlijk" else "BodyText", b.definitie))
            if b.definitie_vindplaats:
                uit.append(("Meta", f"Vindplaats: {b.definitie_vindplaats.label} · {_verwijzing(b.definitie_vindplaats)}"))
        else:
            uit.append(("Meta", "Nog geen definitie."))
        uit += BLOK_UIT
    rest = len(d.begrippen) - len(akkoord)
    if rest:
        uit.append(("Meta", meervoud(rest, "begrip is", "begrippen zijn") + " nog niet geaccordeerd of vervangen; "
                    "ze staan met de volledige kaarten in de bijlage Begripskaarten."))
    elif akkoord:
        uit.append(("Meta", "De volledige kaarten staan in de bijlage Begripskaarten."))
    return uit


def begrippen_regels(d: Begrippen) -> list[Regel]:
    """Bijlage: elk begrip op een eigen pagina, op status."""
    uit: list[Regel] = [("Meta", "Begrippen zijn analyse-uitkomsten van dit werkgebied, geen wettelijke definities.")]
    if not d.begrippen:
        uit.append(("Meta", "Dit werkgebied heeft nog geen begrippen."))
    # Een groepskop staat boven zijn eerste begrip, dus de breuk komt vóór de kop en niet erna: een kop blijft nooit alleen.
    eerste_groep = True
    for status, kop in (("geaccordeerd", "Geaccordeerde begrippen"), ("concept", "Conceptbegrippen"), ("vervangen", "Vervangen begrippen")):
        groep = [b for b in d.begrippen if b.status == status]
        if not groep:
            continue
        if not eerste_groep:
            uit.append((PAGINA, ""))
        eerste_groep = False
        uit.append(("Heading2", f"{kop} ({len(groep)})"))
        if status == "concept":
            uit.append(("Meta", "Nog niet geaccordeerd: de inhoud kan veranderen."))
        for n, b in enumerate(groep):
            if n:
                uit.append((PAGINA, ""))
            uit += _begrip(b)
    return uit


def open_begrippen_regels(d: Begrippen) -> list[Regel]:
    uit: list[Regel] = [("Heading2", "Open voorstellen van Lex voor begrippen")]
    if not d.open_groepen and not d.open_relaties:
        uit.append(("Meta", "Er staan geen voorstellen open."))
    else:
        uit.append(("Meta", "Hierover is nog geen besluit genomen; ze horen niet tot de analyse."))
    for g in d.open_groepen:
        uit.append(("Voorstel", f"Voorstel voor een begrip: {g.naam}" + (f". Definitie: {g.definitie}" if g.definitie else "")))
        uit += [("Meta", f"“{f.tekst}” · {f.vindplaats.label} · {_verwijzing(f.vindplaats)}") for f in g.leden]
    uit += [("Voorstel", f"Voorstel voor een relatie: {r.van} {_RELATIE.get(r.type, r.type)} {r.naar}") for r in d.open_relaties]
    return uit


_OPEN_PUNT_STATUS = {"open": "open, nog geen keuze", "gekozen": "gekozen", "getoetst": "gekozen en getoetst",
                     "gesignaleerd": "gesignaleerd: het beleid ontbreekt"}
_BRONSOORT = {"wettekst": "de wettekst", "wetsgeschiedenis": "de wetsgeschiedenis (memorie van toelichting)",
              "jurisprudentie": "de jurisprudentie", "beleid": "het beleid", "kennisgroepstandpunt": "een kennisgroepstandpunt",
              "uitvoeringspraktijk": "de uitvoeringspraktijk", "literatuur": "de literatuur"}


def _stand_open_punt(p: OpenPunt) -> str:
    """De stand in woorden. Een gesignaleerde interpretatiekeuze is gekozen én voorgelegd (B9)."""
    aan = {"wetgever": "de wetgever", "beleid": "het beleid"}.get(p.geadresseerde, p.geadresseerde)
    if p.status == "gesignaleerd" and p.soort_naam == "interpretatiekeuze":
        return f"gekozen en gesignaleerd aan {aan or 'het beleid'}"
    # Ontbrekend beleid gaat naar het beleid; dat hoeft er niet bij.
    return _OPEN_PUNT_STATUS.get(p.status, p.status) + (f", aan {aan}" if aan and p.geadresseerde != "beleid" else "")


_VORM = {"beleidsregel": "een beleidsregel", "intern_document": "een intern document"}


def _open_punt_regels(p: OpenPunt) -> list[Regel]:
    """Eén open punt: de lezingen met hun grondslag, de keuze met wie die maakte en de methode, en wat nog getoetst moet
    worden. Gedeeld door het rapport en de oplevering per geadresseerde."""
    uit: list[Regel] = [*BLOK, ("Heading4", p.vraag),
                        ("Meta", f"Soort: {p.soort_naam} · stand: {_stand_open_punt(p)}"
                                 + (f" · hangt aan: {'; '.join(p.hangt_aan)}" if p.hangt_aan else ""))]
    for x in p.lezingen:
        gekozen = " (gekozen)" if x.label == p.gekozen else ""
        uit.append(("BodyText", f"Lezing {x.label}{gekozen}: {x.omschrijving}"))
        uit += [("Meta", f"Grondslag: {g}") for g in x.grondslag]
        uit += _onderbouwing_regels(x.onderbouwing, f"Onderbouwing van lezing {x.label}")
    uit += _onderbouwing_regels(p.onderbouwing, "Onderbouwing bij het punt")
    if p.gekozen or p.motivering:
        uit.append(("BodyText", "Keuze" + (f": lezing {p.gekozen}" if p.gekozen else "")
                    + (f", {p.methode} uitgelegd" if p.methode else "") + (f", door {p.door}" if p.door else "") + "."))
        if p.motivering:
            uit.append(("BodyText", f"Motivering: {p.motivering}"))
    if p.vorm:
        uit.append(("BodyText", f"Vorm van het beleid: {_VORM.get(p.vorm, p.vorm)}."))
    for t in p.te_toetsen:
        wat = _BRONSOORT.get(t.bronsoort, t.bronsoort) + (f" ({t.omschrijving})" if t.omschrijving else "")
        uit.append(("Meta", f"Getoetst aan {wat}: {t.uitkomst}" if t.getoetst else f"Nog niet getoetst aan {wat}."))
    if p.toelichting:
        uit.append(("Meta", p.toelichting))
    return [*uit, *BLOK_UIT]


_DOOR_VONDST = {"lex": "gevonden door Lex", "jurist": "gevonden door de jurist"}


def _onderbouwing_regels(bronnen: list[OpenPuntOnderbouwing], kop: str) -> list[Regel]:
    """De onderbouwing van een lezing (G12): per bron de vindplaats met instantie en stand, de duiding, wie het vond, en
    de passage letterlijk. Een onderbouwing is geen keuze; die staat er apart."""
    if not bronnen:
        return []
    uit: list[Regel] = [("Meta", f"{kop}:")]
    for b in bronnen:
        uit.append(("BodyText", f"– {_interpretatiebron(b)}" + (f" ({_DOOR_VONDST[b.door]})" if b.door in _DOOR_VONDST else "")))
        if b.passage:
            uit.append(("Meta", f"“{b.passage}”"))
    return uit


def open_punten_regels(punten: list[OpenPunt]) -> list[Regel]:
    """Hoofdstuk 9: wat de analyse niet stil beslist (L-X-1). Lijsten, geen tabellen."""
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "9. Open punten"),
                        ("Meta", "Interpretatiekeuzes, ontbrekend uitvoeringsbeleid, onderzoekspunten en gaten in de "
                                 "annotatie. Lex signaleert en legt lezingen voor; de jurist kiest.")]
    if not punten:
        uit.append(("Meta", "Er zijn geen open punten vastgelegd."))
    for p in punten:
        uit += _open_punt_regels(p)
    return uit


_REGELSTATUS = {"concept": "concept, nog niet geaccordeerd", "geaccordeerd": "geaccordeerd",
                "geaccordeerd_als_beleidsregel": "geaccordeerd als beleidsregel", "afgewezen": "afgewezen",
                "vervangen": "vervangen"}
_DRAGERROL = {"grondslag": "grondslag", "voorwaarde": "voorwaarde", "invoer": "invoer", "uitvoer": "uitvoer",
              "tijd": "tijd", "context": "context"}
_VOORBEELDOORDEEL = {"juist": "juist", "onjuist": "onjuist", "kan_niet": "doet zich niet voor", "open": "nog niet beoordeeld"}


def afleidingsregels_regels(regels: list[Afleidingsregel]) -> list[Regel]:
    """Hoofdstuk 8: de afleidingsregels (activiteit 3b, ADR-018). Per regel de regeltekst zoals de api haar afleidt, de
    markeringen waarop ze rust, de voorbeelden met hun oordeel, wat nog ontbreekt en hoeveel open punten eraan hangen."""
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "8. Afleidingsregels"),
                        ("Meta", "Afleidingsregels zijn analyse-uitkomsten van dit werkgebied in natuurlijke taal, geen "
                                 "wettekst. Elke regel rust op gemarkeerde formuleringen in de wet.")]
    if not regels:
        uit.append(("Meta", "Er zijn geen afleidingsregels vastgelegd."))
    for r in regels:
        stand = _REGELSTATUS.get(r.status, r.status) + (f", door {r.geaccordeerd_door}" if r.geaccordeerd_door else "")
        uit += [*BLOK, ("Heading2", r.naam), ("Meta", (f"Uitvoer: {r.uitvoer} · " if r.uitvoer else "") + f"stand: {stand}")]
        uit += [("BodyText", regel) for regel in r.regeltekst.splitlines() if regel.strip()]
        if r.dragers:
            uit.append(("Heading4", "Waar de regel op rust"))
        for d in r.dragers:
            waar = ", ".join(x for x in (d.klasse, d.vindplaats) if x)
            uit.append(("BodyText", f"Rol {_DRAGERROL.get(d.rol, d.rol)}" + (f" (geval {d.geval})" if d.geval else "")
                        + f": “{d.tekst}”" + (f" ({waar})" if waar else "") + f" · {_BEOORDELING.get(d.beoordeling, d.beoordeling)}"))
        if r.voorbeelden:
            uit.append(("Heading4", "Voorbeelden"))
        for v in r.voorbeelden:
            uit.append(("BodyText", f"Voorbeeld {v.nr}" + (f" (geval {v.geval})" if v.geval else "")
                        + f": {v.invoer} → {v.uitkomst} · {_VOORBEELDOORDEEL.get(v.oordeel, v.oordeel)}"))
            if v.reden:
                uit.append(("Meta", f"Reden: {v.reden}"))
        uit += [("Meta", f"Nog niet compleet: {g}") for g in r.gaten]
        if r.open_punten_totaal:
            uit.append(("Meta", f"Open punten: {r.open_punten} open van {r.open_punten_totaal}; ze staan in hoofdstuk 9."))
        uit += BLOK_UIT
    return uit


_SCENARIO_STATUS = {"concept": "concept, nog niet geaccordeerd", "geaccordeerd": "geaccordeerd"}
_STAPSOORT = {"handeling": "handeling", "gebeurtenis": "gebeurtenis", "tijdsverloop": "tijdsverloop"}
_EFFECT = {"ontstaat": "ontstaat", "wijzigt": "wijzigt", "eindigt": "eindigt"}


def _betrekkingen(kop: str, lijst: list[ScenarioBetrekking]) -> list[Regel]:
    if not lijst:
        return [("Meta", f"{kop}: geen vastgelegd.")]
    uit: list[Regel] = [("Meta", f"{kop}:")]
    for b in lijst:
        uit.append(("BodyText", f"– {b.tekst}" + ("" if b.stand == "geanalyseerd" else " (nog niet geanalyseerd)")
                    + (f" — {'; '.join(b.bronnen)}" if b.bronnen else "")))
    return uit


def _scenariostap(st: ScenarioStap) -> list[Regel]:
    uit: list[Regel] = [*BLOK, ("Heading4", f"{st.nr} {st.gebeurtenis}"),
                        ("Meta", " · ".join(filter(None, [_STAPSOORT.get(st.soort, st.soort), st.moment])))]
    if st.buiten:
        uit.append(("Meta", f"Buiten het werkgebied: {st.buiten}"))
    uit += _betrekkingen("Toestand ervoor", st.voor)
    uit.append(("BodyText", f"Rechtsfeit: {st.rechtsfeit}") if st.rechtsfeit else ("Meta", "Rechtsfeit: nog niet geanalyseerd."))
    for g in st.gevolgen:
        uit.append(("BodyText", f"Rechtsgevolg: {g.betrekking.tekst} {_EFFECT[g.effect]}"
                    + ("" if g.betrekking.stand == "geanalyseerd" else " (nog niet geanalyseerd)")
                    + (f" — grondslag: {g.grondslag}" if g.grondslag else "")
                    + (f" — {'; '.join(g.betrekking.bronnen)}" if g.betrekking.bronnen else "")))
    uit += _betrekkingen("Toestand erna", st.na)
    if st.bronnen:
        uit.append(("Meta", "Bronnen: " + "; ".join(st.bronnen)))
    if st.deelvragen:
        uit.append(("Meta", "Deelvragen: " + "; ".join(st.deelvragen)))
    elif not st.buiten:
        uit.append(("Meta", "Deelvragen: nog geen."))
    if st.toelichting:
        uit.append(("Meta", st.toelichting))
    return uit + list(BLOK_UIT)


def afbakening_regels(a: Afbakening) -> list[Regel]:
    """De controle van 1e (G10d): elke deelvraag hoort bij een gebeurtenis en elke gebeurtenis bij een deelvraag, of
    staat gemotiveerd buiten het werkgebied. Lijsten, geen tabellen."""
    uit: list[Regel] = [("Heading2", "Afbakening"),
                        ("Meta", "Deelvragen en gebeurtenissen naast elkaar: wat geen tegenhanger heeft, hoort een reden "
                                 "te hebben om buiten het werkgebied te staan.")]
    if a.in_orde:
        uit.append(("BodyText", "Elke deelvraag hangt aan een gebeurtenis en elke gebeurtenis aan een deelvraag, of staat er "
                                "met een reden buiten."))
    for kop, lijst in (("Deelvragen zonder gebeurtenis", a.deelvragen_zonder_stap),
                       ("Gebeurtenissen zonder deelvraag", a.stappen_zonder_deelvraag),
                       ("Geen happy scenario; alleen varianten", a.scenarios_zonder_happy),
                       ("Deelvragen zonder gebeurtenis, met een reden", a.deelvragen_buiten_scenario),
                       ("Gebeurtenissen buiten het werkgebied", a.stappen_buiten_werkgebied)):
        if lijst:
            uit.append(("Meta" if "reden" in kop or "buiten" in kop else "Waarschuwing", f"{kop}:"))
            uit += [("BodyText", f"– {x}") for x in lijst]
    onderbouwing = (("Rechtsfeiten zonder bron", a.rechtsfeiten_zonder_bron),
                    ("Rechtsbetrekkingen in een toestand zonder bron", a.rechtsbetrekkingen_zonder_bron),
                    ("Rechtsfeiten zonder rechtsgevolg", a.rechtsfeiten_zonder_gevolg))
    if any(lijst for _, lijst in onderbouwing):
        uit += [("Heading2", "Onderbouwing van de stappen"),
                ("Meta", "Elk rechtsfeit en elke rechtsbetrekking in een toestand heeft een bron, en elk rechtsfeit een "
                         "rechtsgevolg. Een stap buiten het werkgebied telt niet mee.")]
        for kop, lijst in onderbouwing:
            if lijst:
                uit.append(("Waarschuwing", f"{kop}:"))
                uit += [("BodyText", f"– {x}") for x in lijst]
    return uit


def scenarios_regels(scenarios: list[Scenario], afbakening: Afbakening | None = None) -> list[Regel]:
    """Hoofdstuk 5: de juridische scenario's (G10b), het happy scenario eerst en dan de varianten van gangbaar naar
    zeldzaam. Per stap de toestand ervoor, het rechtsfeit, de rechtsgevolgen en de toestand erna. Lijsten, geen tabellen."""
    uit: list[Regel] = [(PAGINA, ""), ("Heading1", "5. Juridische scenario's"),
                        ("Meta", "Hoe de wetgeving uitpakt voor één burger of bedrijf: de juridische gebeurtenissen op volgorde, "
                                 "met per stap wat er juridisch verandert. Een rechtsgevolg is de relatie creëert, wijzigt of "
                                 "beëindigt tussen het rechtsfeit en de rechtsbetrekking. Het scenario toetst de lezing; het "
                                 "bewijst haar niet.")]
    if not scenarios:
        uit.append(("Meta", "Er zijn geen juridische scenario's vastgelegd."))
    for sc in scenarios:
        soort = "happy scenario" if sc.happy else (f"variant van {sc.variant_van}" if sc.variant_van else "variant")
        uit += [("Heading2", f"{sc.sid} {sc.naam}"),
                ("Meta", f"{soort.capitalize()} · {_SCENARIO_STATUS.get(sc.status, sc.status)}"
                         + (f" · {_DEFINITIE_DOOR['lex']}" if sc.door == "lex" else ""))]
        if sc.afwijking:
            uit.append(("BodyText", f"Wat er anders is: {sc.afwijking}"))
        if sc.rechtssubject:
            uit.append(("BodyText", f"Persoon: {sc.rechtssubject}"))
        if sc.praktijkvoorbeeld:
            uit.append(("Meta", f"Praktijkvoorbeeld: {sc.praktijkvoorbeeld}"))
        if sc.toelichting:
            uit += alinea(sc.toelichting)
        uit.append(("Meta", sc.naspeling or "Nog niet nagespeeld."))
        if sc.signalen:
            uit.append(("Waarschuwing", "Signalen:"))
            uit += [("BodyText", f"– {x}") for x in sc.signalen]
        if not sc.stappen:
            uit.append(("Meta", "Nog geen stappen."))
        for st in sc.stappen:
            uit += _scenariostap(st)
    if afbakening is not None:
        uit += afbakening_regels(afbakening)
    return uit


def register_regels(v: Voorblad, ver: Verantwoording) -> list[Regel]:
    """Bijlage: elke regeling met haar toestand, en elke bronselectie met haar volledige bronreferentie."""
    uit: list[Regel] = [("Heading2", "Regelingen")]
    if not v.regelingen:
        uit.append(("Meta", "Er zijn geen regelingen in dit werkgebied."))
    for r, regel in zip(v.regelingen, bronstand_regels(v)[1:], strict=True):
        uit += [*BLOK, ("BodyText", regel[1])]
        if r.url:
            uit.append(("Meta", "Op wetten.overheid.nl: " + r.url))
        if r.toestand_url:
            uit.append(("Meta", "Toestand in de graaf: " + r.toestand_url))
        if r.organisatie:
            uit.append(("Meta", "Organisatie (TOOI): " + r.organisatie))
        uit += BLOK_UIT
    uit.append(("Heading2", "Bronselecties"))
    if not ver.bronnen:
        uit.append(("Meta", "Er zijn geen bronnen geselecteerd."))
    for s in ver.bronnen:
        uit += [*BLOK, ("BodyText", s.vindplaats.label), ("Meta", f"Rol {_BRONROL.get(s.rol, s.rol)} · {_verwijzing(s.vindplaats)}")]
        if s.toegevoegd_door:
            uit.append(("Meta", f"Opgenomen door {s.toegevoegd_door} op {datum(s.toegevoegd)}."))
        uit += BLOK_UIT
    return uit


def startactiviteiten_regels(s: Startactiviteiten) -> list[Regel]:
    """De paragraaf *Startactiviteiten* (G8): aanleiding, doel, typologie en de gekozen set met haar afwijkingen. Lijsten,
    geen tabel."""
    uit: list[Regel] = [("Heading2", "Startactiviteiten")]
    uit.append(("BodyText", "Aanleiding: " + (s.aanleiding or "niet gekozen") + "."))
    uit.append(("BodyText", "Doel: " + ("; ".join(s.doelen) if s.doelen else "niet gekozen") + "."))
    uit.append(("BodyText", "Typologie: " + (s.typologie or "niet gekozen") + "."))
    if s.advies is None:
        uit.append(("Meta", "Zonder aanleiding uit de vaste lijst is er geen advies voor de minimale set activiteiten."))
    else:
        uit.append(("BodyText", "Advies bij deze aanleiding: " + "; ".join(s.advies) + "."))
        if s.open_punt:
            uit.append(("Meta", s.open_punt))
    if s.geldt == "gekozen" and s.gekozen is not None:
        uit.append(("BodyText", "Activiteiten in deze analyse: " + ("; ".join(s.gekozen) if s.gekozen else "geen activiteiten") + "."))
        for a in s.afwijkingen:
            uit.append(("BodyText", f"Afwijking – {a.activiteit}: " + (a.reden or "nog geen reden gegeven") + "."))
    elif s.geldt == "advies":
        uit.append(("BodyText", "Geldende set: advies, niet gekozen."))
    else:
        uit.append(("Meta", "De jurist koos nog geen set activiteiten."))
    uit.append(("Meta", "De regie van Lex volgt deze set: een fase waarvan geen activiteit in de set staat, slaat ze over."
                if s.geldt != "alles" else "Zonder set doet de regie van Lex alle fasen."))
    return uit


def verantwoording_regels(v: Verantwoording) -> list[Regel]:
    uit: list[Regel] = [*startactiviteiten_regels(v.startactiviteiten), ("Heading2", "Wie deed wat"),
                        ("BodyText", f"Aangemaakt door {v.aangemaakt_door} op {datum(v.aangemaakt)}, laatst gewijzigd op {datum(v.gewijzigd)}.")]
    if v.juristen:
        uit.append(("BodyText", "Markeringen beoordeeld door: " + ", ".join(v.juristen) + "."))
    if v.accordeurs:
        uit.append(("BodyText", "Begrippen geaccordeerd door: " + ", ".join(v.accordeurs) + "."))
    uit += [("Heading2", "Handelingen in dit werkgebied"),
            ("Meta", meervoud(sum(h.aantal for h in v.handelingen), "handeling", "handelingen") + " in de audit, per soort:")]
    uit += [("Meta", f"{h.actie.replace('-', ' ')}: {h.aantal}") for h in v.handelingen]
    uit.append(("Heading2", "Besluitenlog"))
    if v.besluiten:
        uit.append(("Meta", "De beslissende handelingen, oudste eerst. Het werk van Lex zelf (zoeken, voorstellen) staat hierboven geteld."))
    else:
        uit.append(("Meta", "Er zijn nog geen besluiten vastgelegd."))
    for b in v.besluiten:
        uit.append(("BodyText", f"{datum_tijd(b.op)} · {b.door} · {_BESLUIT.get(b.actie, b.actie.replace('-', ' '))}"
                    + (f": {b.onderwerp}" if b.onderwerp else "")))
        if b.reden:
            uit.append(("Meta", "Reden: " + b.reden))
    return uit + toets_regels(v.toets)


_OORDEEL = {"voldoende": "voldoende", "tekort": "tekort", "niet_beoordeelbaar": "door de jurist",
            "niet_van_toepassing": "niet van toepassing"}


def toets_regels(t: Toets | None) -> list[Regel]:
    """De paragraaf *Toets* (G5): per aspect van de kwaliteitsrubriek het oordeel en het aantal items. Een lijst, geen tabel."""
    uit: list[Regel] = [("Heading2", "Toets")]
    if t is None:
        return uit + [("Meta", "De toets kon bij deze export niet worden uitgevoerd; open hem in de werkplek.")]
    uit += [("BodyText", t.samenvatting + "."), ("Meta", t.toelichting)] if t.toelichting else [("BodyText", t.samenvatting + ".")]
    uit.append(("Meta", meervoud(t.zonder_bron, "resultaat", "resultaten") + " zonder bron in de herleiding."))
    for a in t.aspecten:
        uit.append(("BodyText", f"{a.aspect}: {_OORDEEL.get(a.oordeel, a.oordeel)}"
                    + (f" ({meervoud(a.items, 'item', 'items')})" if a.items else "") + (f". {a.zin}" if a.zin else "")))
    return uit


def begrippendiagram_regels(w: Wettekst) -> list[Regel]:
    """Bijlage: de 2c-diagrammen met de begrippen in de knopen (Handleiding §3.4c: zodra elke formulering van een diagram
    haar begrip heeft, mag hetzelfde diagram met begrippen). Alleen een diagram waarin elke formulering die volgens de
    methode een begrip krijgt, een geaccordeerd begrip heeft; een voorwaarde houdt haar tekst. De andere staan eronder
    met wat ontbreekt."""
    uit: list[Regel] = [("Meta", "Dezelfde samenhang als de diagrammen in hoofdstuk 6, met de begrippen in plaats van de "
                                 "formuleringen. Het nummer verwijst naar de markering, zodat elk begrip herleidbaar blijft.")]
    open_: list[str] = []
    for r in w.regelingen:
        kop = False
        for a in r.artikelen:
            for b in a.bepalingen:
                for d in b.diagrammen:
                    naam = f"{b.vindplaats.label} – rond {d.klasse.lower()}" + (f" {d.nr}" if d.nr else "")
                    zonder = [k for k in d.knopen if k.soort == "element" and verwacht(k.klasse) != "omschrijving" and not k.begrip]
                    if zonder:
                        open_.append(f"{naam}: nog geen begrip bij " + ", ".join(
                            f"{k.nr} · {k.klasse}" if k.nr else k.klasse for k in zonder) + ".")
                        continue
                    # Per regeling een kop van niveau 2, zoals in hoofdstuk 6: zo staat de bijlage in de inhoudsopgave.
                    if not kop:
                        uit.append(("Heading2", r.titel))
                        kop = True
                    uit += [*BLOK, ("Heading3", naam), (DIAGRAM_BEGRIPPEN, d.model_dump_json()), *BLOK_UIT]
    if len(uit) == 1:
        uit.append(("BodyText", "Nog geen diagram heeft bij elke formulering een geaccordeerd begrip."))
    if open_:
        uit += [("Heading2", "Nog niet met begrippen"), *[("Meta", t) for t in open_]]
    return uit


def eigen_documenten_regels(docs: list[GedeeldDocument]) -> list[Regel]:
    """Bijlage: de eigen documenten die in het werkgebied gedeeld zijn, met per citaat de vindplaats (besluit F3). Een
    document is nooit wettekst, dus het staat hier en nergens tussen de wettekst; na verwijderen de grafsteen."""
    uit: list[Regel] = [("Meta", "Documenten van gebruikers die in dit werkgebied gedeeld zijn, met de passages die Lex er in "
                                 "een gesprek in dit werkgebied letterlijk uit citeerde. Een eigen document is geen wettekst en "
                                 "gaat niet boven de wet. De sha256 identificeert het bestand dat is geüpload.")]
    if not docs:
        uit.append(("Meta", "Er zijn geen eigen documenten in dit werkgebied gedeeld."))
    for d in docs:
        uit.append(("Heading2", d.titel or d.bestandsnaam))
        uit.append(("Meta", " · ".join(filter(None, [f"Bestand: {d.bestandsnaam}", f"sha256: {d.sha256}",
                                                     f"geüpload op {datum(d.geupload_op)}" if d.geupload_op else "",
                                                     f"gedeeld door {d.gedeeld_door}"]))))
        if d.verwijderd_op:
            uit.append(("BodyText", f"Bron verwijderd op {datum(d.verwijderd_op)}. De tekst en de citaten zijn niet meer beschikbaar."))
        elif not d.citaten:
            uit.append(("Meta", "Lex citeerde in dit werkgebied (nog) niet uit dit document."))
        for c in d.citaten:
            uit += [("Citaat", f"“{c.tekst}”"), ("Meta", f"{d.bestandsnaam}, {c.plek} · {c.vindplaats}")]
    return uit


BIJLAGEN = ("Begripskaarten", "Begrippendiagrammen", "Bronnenregister", "Contextbepalingen", "Samenhang", "Niet meegenomen", "Verantwoording")
#: Achter de vaste bijlagen, alleen als eigen documenten aanstaan (`Rapport.eigen_documenten` niet None): de letters
#: van de andere bijlagen blijven zo gelijk.
EIGEN_DOCUMENTEN = "Eigen documenten"


def rapport_regels(r: Rapport) -> list[Regel]:
    """Het hele rapport als (stijl, tekst), de vorm die elke uitvoer leest. Vooraan de analyse, achteraan de naslag."""
    bijlagen = {"Begripskaarten": begrippen_regels(r.begrippen),
                "Begrippendiagrammen": begrippendiagram_regels(r.wettekst),
                "Bronnenregister": register_regels(r.voorblad, r.verantwoording),
                "Contextbepalingen": context_regels(r.wettekst),
                "Samenhang": samenhang_regels(r.wettekst),
                "Niet meegenomen": niet_meegenomen_regels(r.deelvragen, r.wettekst, r.begrippen),
                "Verantwoording": verantwoording_regels(r.verantwoording)}
    uit = [*titelblad_regels(r.document, r.voorblad, r.stand), *colofon_regels(r.document, r.voorblad, r.stand, r.verantwoording),
           (PAGINA, ""), ("Heading4", "Inhoud"), (INHOUD, ""), *samenvatting_regels(r.samenvatting, r.voorblad, r.deelvragen),
           *leeswijzer_regels(), *dossier_regels(r.dossier), *deelvragen_regels(r.deelvragen), *scenarios_regels(r.scenarios, r.afbakening),
           *wettekst_regels(r.wettekst),
           *begrippenlijst_regels(r.begrippen), *afleidingsregels_regels(r.afleidingsregels),
           *open_punten_regels(r.open_punten)]
    namen = list(BIJLAGEN)
    if r.eigen_documenten is not None:
        bijlagen[EIGEN_DOCUMENTEN] = eigen_documenten_regels(r.eigen_documenten)
        namen.append(EIGEN_DOCUMENTEN)
    for i, naam in enumerate(namen):
        letter = chr(ord("A") + i)
        uit += [(PAGINA, ""), ("Heading1", f"Bijlage {letter}. {naam}"), *bijlagen[naam]]
    return uit


# --- De oplevering per geadresseerde (G2) ---------------------------------------------------------------------------

OPLEVERING_SCHEMA: Final = "open-punten-oplevering-v1"
_AAN = {"beleid": ("Voor het beleid", "Wat de analyse aan de beleidsverantwoordelijken voorlegt: ontbrekend "
                                      "uitvoeringsbeleid en de interpretatiekeuzes die het beleid moet dragen."),
        "wetgever": ("Voor de wetgever", "Wat de analyse aan de wetgever signaleert: keuzes en onduidelijkheden die in de "
                                         "wettekst zelf zitten.")}


class Oplevering(_Deel):
    """De open punten voor één geadresseerde (het beleid of de wetgever), als eigen document naast het rapport. Alleen
    besloten punten; wat voor deze geadresseerde nog open staat, wordt geteld."""
    schema_naam: Literal["open-punten-oplevering-v1"] = OPLEVERING_SCHEMA
    werkgebied_id: str
    werkgebied: str
    geadresseerde: Literal["beleid", "wetgever"]
    stand: Stand
    punten: list[OpenPunt] = []
    nog_open: int = 0


def oplevering_regels(o: Oplevering) -> list[Regel]:
    titel, uitleg = _AAN[o.geadresseerde]
    uit: list[Regel] = [("Title", f"{titel}: {o.werkgebied}"), ("Meta", uitleg),
                        ("Meta", f"Stand van {datum_tijd(o.stand.op)}, door {o.stand.door}.")]
    if o.nog_open:
        uit.append(("Waarschuwing", meervoud(o.nog_open, "punt staat", "punten staan") + " nog open en komt hier pas in na een "
                    "besluit van de jurist."))
    if not o.punten:
        uit.append(("Meta", "Er zijn nog geen besloten punten voor deze geadresseerde."))
    for p in o.punten:
        uit += _open_punt_regels(p)
    return uit
