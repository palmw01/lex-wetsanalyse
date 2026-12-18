"""
Pydantic-modellen voor request/response van de graph-qa API.
"""
from __future__ import annotations

import threading
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal

from bronmodel.connectors import NAMEN as CONNECTOR_NAMEN
from bronmodel.plugins import NAMEN as PLUGIN_NAMEN
from pydantic import BaseModel, Field, model_validator


class BestaandElement(BaseModel):
    """Een element dat al in het annotatie-document staat, meegestuurd door de werkplek.

    De werkplek stuurt deze context mee bij adviesvragen. De annotatieketen haalt actuele
    menselijke markeringen zelfstandig uit de API op.
    """

    id: str = ""
    klasse: str = ""
    tekst: str = ""
    lid: str = ""
    herkomst: str = "agent"        # agent | mens


class ChatContext(BaseModel):
    """Waar de vraag over gaat. Alleen ingevuld als de werkplek een specifieke bepaling of markering
    in beeld heeft; bij een gewone vraag blijft dit leeg."""

    slug: str = ""
    bron_iri: str = ""
    snapshot_id: str = ""
    bwbId: str = ""
    artikel: str = ""
    lid: str = ""
    element_id: str = ""
    klasse: str = ""
    fragment: str = ""             # de selectie of de tekst van het element
    corpus: str = ""               # de getoonde artikeltekst
    bestaande_elementen: list[BestaandElement] = []


class AgentDoel(BaseModel):
    """De bepaling die geannoteerd moet worden, als de aanroeper die al weet.

    De werkplek kent hem vaak: een open document, een item uit de werkvoorraad, of een kandidaat die
    de jurist zojuist aanklikte. Meesturen scheelt de supervisor-call én de hele ophaal-agent, maar
    het echte winstpunt is dat de agent dan niet meer kán uitkomen bij een ándere bepaling dan de
    jurist aanwees. Zonder doel gaat de beurt de gewone weg: supervisor → ophaal-agent.
    """

    bron_iri: str = ""
    bwbId: str = ""
    artikel: str = ""
    lid: str = ""
    nummer: str = ""          # decimale bepaling (beleidsregel/circulaire), bv. "9.1"
    citeertitel: str = ""
    # Een artikel met leden (of een divisie met subbepalingen) levert standaard een keuzekaart op in
    # plaats van één analyse over het geheel. `geheel` slaat die keuze bewust over – voor metingen
    # die hele artikelen vergelijken, niet voor de werkplek.
    geheel: bool = False


class ScenarioStapInvoer(BaseModel):
    """Eén stap van het scenario op het kaartje: de gebeurtenis, het moment en de soort (de grenzen van de api)."""

    gebeurtenis: str = Field(default="", max_length=300)
    moment: str = Field(default="", max_length=300)
    soort: Literal["handeling", "gebeurtenis", "tijdsverloop"] = "gebeurtenis"


class ScenarioRechtssubject(BaseModel):
    rol: str = Field(default="", max_length=200)
    naam: str = Field(default="", max_length=200)


class ScenarioInvoer(BaseModel):
    """Het antwoord op de stap `scenario` (G10c): de stappen in volgorde en het rechtssubject."""

    stappen: list[ScenarioStapInvoer] = Field(default_factory=list, max_length=30)
    rechtssubject: ScenarioRechtssubject = Field(default_factory=ScenarioRechtssubject)


class IntakeActie(BaseModel):
    """Een klik op een vraagkaartje bij het samenstellen van een werkgebied (activiteit 1,
    `agent/werkgebied_intake.py`). `stap` is de stap waarop geklikt werd: hoort die niet meer bij de
    intake, dan toont Lex het huidige kaartje opnieuw in plaats van stil iets anders te doen."""

    intake_id: str = Field(pattern=r"^[A-Za-z0-9-]{1,64}$")
    stap: Literal["naam", "aanleiding", "context", "doel", "typologie", "activiteiten", "analysevraag", "praktijkvoorbeeld", "scenario", "thema",
                  "deelvragen",
                  "buiten", "regelingen", "gebeurtenis", "samenvatting",
                  # Een oud kaartje (vóór 4 nov 2026, `werkgebied_intake.OUDE_STAPPEN`): een klik erop is verouderd.
                  "bepalingen",
                  "bs_gebeurtenis", "bs_kies", "bs_bepalingen", "bs_afhankelijkheden", "bs_afronden", "bs_verder",
                  "bs_toevoegen",
                  # De keuzekaart van de begrippen-agent (`intake_id` `bk-…`): welk begrip bedoel je?
                  "begrip_kiezen",
                  # Een subagent (`intake_id` `sa-<delegatie>`, ADR-016 §A4, §A5): zijn vraag, en de bevestiging.
                  "sa_vraag", "sa_start",
                  # Een gat in het juridisch scenario (`intake_id` `sc-<scenario>-t<totaal>`, fase 5c).
                  "sc_gat"]
    # `aanmaken` sluit het samenstellen af, `opslaan` het aanvullen van een bestaand werkgebied.
    actie: Literal["antwoord", "overslaan", "wijzig", "aanmaken", "opslaan", "afbreken", "klaar"] = "antwoord"
    keuzes: list[str] = Field(default_factory=list, max_length=20)
    tekst: str = Field(default="", max_length=4000)
    # Meer dan één eigen antwoord (de deelvragen, `meer_tekst` op het kaartje).
    teksten: list[str] = Field(default_factory=list, max_length=20)
    # Bij `wijzig`: naar welke stap.
    naar: str = ""
    # De bronselectie (spoor J, `intake_id` `bs-…`): de deelvraag van het kaartje.
    deelvraag_id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")
    # Bij de stap `scenario` (G10c): de stappen zoals de analist ze overneemt of aanpaste.
    scenario: ScenarioInvoer | None = None

    @property
    def is_bronselectie(self) -> bool:
        return self.intake_id.startswith("bs-")


# Routes op een werkgebied die in werkgebied en gesprek schrijven; alleen via `POST /v1/runs`.
WERKGEBIED_MODI = ("werkgebied_annoteren", "begrippen_verdiepen")

_ID = r"^[A-Za-z0-9-]{1,64}$"
# De artefacten van een werkgebied (`frontend/lib/werkgebiedPaden.ts`, `ARTEFACT_SOORTEN`): bij soort `artefact` is `id` de
# naam van het artefact. Een verzameling, geen object: voor Lex is het het werkgebied, met dit artefact in beeld.
ARTEFACT_SOORTEN = ("dossier", "scenarios", "bronselectie", "annotaties", "begrippen", "regels", "open-punten")


class Onderwerp(BaseModel):
    """Het object waarop de analist *Vraag Lex* koos (spoor F, F3b): een deelvraag, een bronselectie, een
    kandidaat van Lex, een begrip, een open punt, een juridisch scenario, een afleidingsregel, een artefact van het
    werkgebied (`id` = de naam uit `ARTEFACT_SOORTEN`) of het werkgebied zelf. De browser stuurt alleen soort en id's; wat
    het object is, haalt `agent/onderwerp.py` bij de api. Context, geen filter – net als de focus.

    Een markering is hier geen soort: die vraag blijft de adviesvraag (`modus: "advies"` met
    `context`), byte-gelijk aan wat de werkplek al stuurde."""

    soort: Literal["deelvraag", "bron", "kandidaat", "begrip", "werkgebied", "bepaling", "stuk", "open_punt", "scenario", "regel", "artefact"]
    # Het werkgebied van het object; een bepaling of een stuk kan ook zonder (ontdubbelen PR 5: *Vraag Lex* in het
    # bronvenster, op de bronpagina en de annotatiepagina).
    werkgebied_id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")
    # Het id van het object binnen het werkgebied; bij soort `werkgebied`, `bepaling` en `stuk` leeg.
    id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")
    # Hoe de werkplek het object noemt; alleen voor wanneer de api het niet (meer) kent.
    label: str = Field(default="", max_length=300)
    # Een bepaling: haar bronnode in de graaf.
    bron_iri: str = Field(default="", max_length=300, pattern=r"^(urn:bwb:[A-Za-z0-9:._-]+)?$")
    # Een stuk uit een bronconnector (ADR-013): de connector en het id van het stuk daarin.
    connector: str = Field(default="", pattern=r"^[a-z_]{0,40}$")
    stuk_id: str = Field(default="", max_length=120, pattern=r"^[A-Za-z0-9:._-]{0,120}$")

    @model_validator(mode="after")
    def _id_hoort_bij_de_soort(self) -> "Onderwerp":
        if self.soort == "bepaling":
            if not self.bron_iri:
                raise ValueError("een onderwerp van soort 'bepaling' vraagt een bron_iri")
            return self
        if self.soort == "stuk":
            if not (self.connector and self.stuk_id):
                raise ValueError("een onderwerp van soort 'stuk' vraagt een connector en een stuk_id")
            return self
        if not self.werkgebied_id:
            raise ValueError(f"een onderwerp van soort '{self.soort}' vraagt een werkgebied_id")
        if self.soort != "werkgebied" and not self.id:
            raise ValueError(f"een onderwerp van soort '{self.soort}' vraagt een id")
        if self.soort == "artefact" and self.id not in ARTEFACT_SOORTEN:
            raise ValueError(f"onbekend artefact '{self.id}'")
        return self


# Een klik op een suggestie bij *Vraag Lex* (F3b, F3c): een vaste handeling die zonder model naar haar agent en
# taak gaat (`agents/register.py`). `werkgebied_annoteren` (en `deelvragen_annoteren`: alleen de bronnen onder
# de deelvragen, of onder de aangewezen deelvraag) is de reeks over het werkgebied: die loopt als eigen stroom
# (`werkgebied_annotatie_beurt`), met en zonder `bevestigd`.
ACTIE_TAAK: dict[str, tuple[str, str]] = {
    "werkgebied_annoteren": ("annotatie", "werkgebied"),
    "deelvragen_annoteren": ("annotatie", "deelvragen"),
    "deelvragen_voorstellen": ("deelvragen", "voorstellen"),
    "deelvraag_herformuleren": ("deelvragen", "verbeteren"),
    "deelvraag_splitsen": ("deelvragen", "verbeteren"),
    "dekking": ("deelvragen", "dekking"),
    "begrippen_voorstellen": ("begrippen", "voorstellen"),
    "begrippen_meedenken": ("begrippen", "meedenken"),
    "brondefinitie": ("begrippen", "brondefinitie"),
    "scherper": ("begrippen", "scherper"),
    "uitleg": ("begrippen", "uitleg"),
    "voorbeelden": ("begrippen", "voorbeelden"),
    "betekenisverschil": ("begrippen", "betekenisverschil"),
    "begrip_uitwerken": ("begrippen", "uitwerken"),
    "relaties": ("begrippen", "relaties"),
    # De regels-agent (R5, ADR-018 bijlage A §3): alles in code, zonder model.
    "regels_inventariseren": ("regels", "inventariseren"),
    "regels_voorstellen": ("regels", "voorstellen"),
    "regels_toetsen": ("regels", "volledigheidstoets"),
    "regels_uitsluiting": ("regels", "uitsluiting_toetsen"),
    "regels_voorbeelden": ("regels", "voorbeelden"),
    # *Bespreek met Lex* op een regel (ADR-021 bijlage B): één blok als voorstel, of alles. Het blok staat in
    # `agents/regels.ACTIE_BLOK`; *Zoek de interpretatie* is `interpretatie_zoeken` (de leesronde).
    "regel_uitwerken": ("regels", "uitwerken"),
    "regel_gevallen": ("regels", "uitwerken"),
    "regel_uitleg": ("regels", "uitwerken"),
    "regel_toelichting": ("regels", "uitwerken"),
    "regel_interpretatie": ("regels", "uitwerken"),
    "regel_voorbeelden": ("regels", "uitwerken"),
}
# Een actie die geen taak van een agent is: het dossier van het werkgebied aanvullen loopt via de
# werkgebied-worker (de vraagkaarten van de intake). Welk veld, leest de worker uit de vraag.
INTAKE_ACTIES = ("dossier_aanvullen",)
# De bronselectie per deelvraag (spoor J) beginnen of hervatten: de bronselectie-worker, op de stand die de
# api bewaart. Ook geen taak van een agent.
# Ook zelf een bepaling toevoegen hoort daar: zoeken in de graaf gaat via het gesprek, niet via het artefact.
BRONSELECTIE_ACTIES = ("bronselectie", "bronnen_zoeken", "bepaling_toevoegen")   # zoeken is een stap van de bronselectie
#: De bronconnectors die een beurt kan aan- of uitzetten (ADR-013): de namen uit `bronmodel.connectors`, waar ook
#: `tools.CONNECTORS` uit komt. Wetgeving is geen connector: die staat altijd aan.
Connector = Literal[CONNECTOR_NAMEN]  # type: ignore[valid-type]
PluginNaam = Literal[PLUGIN_NAMEN]  # type: ignore[valid-type]

Actie = Literal["werkgebied_annoteren", "deelvragen_annoteren", "deelvragen_voorstellen", "deelvraag_herformuleren", "deelvraag_splitsen",
                "bronnen_zoeken", "dekking", "begrippen_voorstellen", "begrippen_meedenken", "brondefinitie",
                "scherper", "uitleg", "voorbeelden", "betekenisverschil", "begrip_uitwerken", "relaties", "dossier_aanvullen",
                "bronselectie", "bepaling_toevoegen", "regie_bronnen", "regie_annoteren", "regie_uitwerken", "regie_begrippen", "contenttoets",
                "regels_inventariseren", "regels_voorstellen", "regels_toetsen", "regels_uitsluiting",
                "regels_voorbeelden", "regel_uitwerken", "regel_gevallen", "regel_uitleg", "regel_toelichting", "regel_interpretatie",
                "regel_voorbeelden",
                "regelingen", "klassen", "werkgebieden", "connectors", "graaf", "documenten", "regels", "kies_lezing",
                "diagram_uitwerken", "lezingen_onderbouwen", "interpretatie_zoeken", "scenario_aanvullen"]
# Een regie binnen het werkgebied (ADR-012): de regisseur verdeelt het werk over deelgesprekken. Geen taak van een agent
# maar een eigen stroom (`agent/regie/regisseur.py`); met `plan_id` start hij het bevestigde plan. `regie_uitwerken` (G11):
# de volgende fase langs de werkvolgorde van het werkgebied (`regie/werkvolgorde.py`).
REGIE_ACTIES = ("regie_bronnen", "regie_annoteren", "regie_uitwerken", "regie_begrippen")
# De actie van een plugin (`bronmodel.plugins`): een eigen route naast de wetsanalyse (plan contenttoets, C2).
PLUGIN_ACTIES = ("contenttoets",)
# Een lijstcommando van de werkplek (`bronmodel.lijsten`, de enige bron): een lijst in code, zonder model en zonder
# werkgebied (`agent/lijsten.py`). `tests/routes/test_lijsten.py` houdt dit gelijk aan `bronmodel.lijsten.NAMEN`.
LIJST_ACTIES = ("regelingen", "klassen", "werkgebieden", "regels", "connectors", "graaf", "documenten")
# De keuzekaart voor open punten (fase 4a, `agent/keuzekaart.py`): *Kies een lezing*, binnen een werkgebied, zonder model.
KEUZE_ACTIES = ("kies_lezing",)
# *Werk dit diagram uit* (G11, K4, `agent/diagram_uitwerken.py`): een vaste workflow bij één bepaling, zonder model.
DIAGRAM_ACTIES = ("diagram_uitwerken",)
# De leesronde (G12, fase 5e, `agent/leesronde.py`): *Onderbouw de lezingen* bij een open punt en *Zoek de interpretatie*
# bij een begrip of een regel (ADR-021 bijlage B). Het plan komt uit code, de subagents starten pas na de bevestiging; Lex kiest geen lezing.
LEESRONDE_ACTIES = ("lezingen_onderbouwen", "interpretatie_zoeken")
# Lex vult het juridisch scenario aan uit de analyse (fase 5c, `agent/scenario_aanvullen.py`): het stapvoorstel in code,
# een model alleen bij een gat.
SCENARIO_ACTIES = ("scenario_aanvullen",)
# Acties die eerst om een bevestiging vragen; alleen daar hoort `bevestigd` bij.
BEVESTIG_ACTIES = ("werkgebied_annoteren", "deelvragen_annoteren", "begrippen_meedenken")


class GesprekkenWissen(BaseModel):
    """`POST /v1/conversations/verwijderen`: de gesprekken die de werkplek in één keer opruimt. De grens volgt
    `MAX_BULK` van de api (`gesprek_contracts.py`)."""

    ids: list[str] = Field(default_factory=list, max_length=2000)


#: De grens van `SubagentOpdracht.doel`, ook in het strict schema van de tool `subagent`. Een route in code die een opdracht
#: uit de vraag van de gebruiker maakt, toetst eerst of die erin past (`nodes/subagent_route.py`).
MAX_DOEL = 2000


class SubagentOpdracht(BaseModel):
    """De opdracht van de centrale agent aan een subagent (ADR-016 §A3): vaste velden, zodat een vage opdracht geen dubbel
    werk geeft. Dezelfde velden zijn het strict schema van de tool `subagent` (`agent/subagent.py`)."""
    doel: str = Field(min_length=1, max_length=MAX_DOEL)
    onderwerp: str = Field(default="", max_length=1000)
    oplevering: str = Field(default="", max_length=1000)
    bronnen: str = Field(default="", max_length=1000)
    buiten: str = Field(default="", max_length=1000)


class ChatRequest(BaseModel):
    question: str
    conversation_id: str | None = None  # stuur mee voor gespreksgeheugen
    doel: AgentDoel | None = None
    # "advies" = een vraag bij een bestaande annotatie. De supervisor kiest dan niet zelf, maar
    # routeert hard naar de antwoord-worker: zo kan een adviesvraag structureel geen annotatie
    # wijzigen (die route emit simpelweg geen doel/element-events).
    # "werkgebied_annoteren" = de nieuwe bepalingen van het werkgebied annoteren (fase B,
    # `agent/werkgebied_annotatie.py`); zonder `bevestigd` alleen het voorstel.
    # "begrippen_verdiepen" = het model op twijfelparen en kaarten (fase C); de werkplek stuurt het nog
    # bij de bevestigingsknop. Het wordt de actie `begrippen_meedenken` (de begrippen-agent).
    modus: Literal["auto", "advies", "annotaties_lezen", "werkgebied_annoteren", "begrippen_verdiepen"] = "auto"
    context: ChatContext | None = None
    # Een al geannoteerd artikel wordt hergebruikt (`auto`), tenzij de jurist expliciet om een nieuwe
    # ronde vraagt (`opnieuw`). Die voegt toe aan de gedeelde laag; wat beoordeeld is blijft staan.
    hergebruik: Literal["auto", "opnieuw"] = "auto"
    # Meerdere onderdelen van één artikel, gekozen op de keuzekaart: één run die ze na elkaar
    # annoteert, elk met een eigen laag, batch en review (`agent/reeks.py`). Sluit `doel` uit.
    doelen: list[AgentDoel] | None = Field(default=None, min_length=2, max_length=60)
    # De werkplek is geopend vanuit een werkgebied (spoor D, fase AF2): de context van de beurt, het
    # werkgebied van de agents, en in de antwoordroute staan zijn begrippen vooraan (`search_begrippen`).
    werkgebied_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{1,64}$")
    # Het aantal bepalingen dat de analist bevestigde (fase B). Wijkt de actuele werkvoorraad af,
    # dan begint de run niet; zonder dit veld noemt Lex alleen wat er te doen is.
    bevestigd: int | None = Field(default=None, ge=0, le=100_000)
    # Bij het meedenken (spoor M): de inhoud van de werkvoorraad die de analist bevestigde. Wijkt die af
    # (andere vragen of kaarten, ander onderzoek, model of prompt), dan begint Lex niet.
    werkvoorraad_id: str = Field(default="", pattern=r"^(W[0-9a-f]{16})?$")
    # Wat er bij `werkgebied_annoteren` meegaat: het hele werkgebied, of alleen de bronnen onder de
    # actieve deelvragen (met `deelvraag_id`: onder die ene). De bevestigingsknop stuurt het terug.
    bereik: Literal["werkgebied", "deelvragen"] = "werkgebied"
    deelvraag_id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")
    # Een deel van de werkvoorraad (ADR-012): de regisseur verdeelt het werkgebied over kind-runs zonder overlap. Alleen
    # een doorsnede met wat de api als werkvoorraad geeft, dus nooit méér dan zonder; `bevestigd` telt die doorsnede.
    eenheden: list[str] | None = Field(default=None, min_length=1, max_length=40)
    # Hoeveel tokens deze run hoogstens mag gebruiken (ADR-012, het aandeel van een kind). Tussen twee bepalingen stopt hij
    # als de volgende er niet meer in past; een lopende maakt af.
    budget_aandeel: int | None = Field(default=None, ge=1, le=100_000_000)
    # Een klik op een vraagkaartje (activiteit 1): de supervisor stuurt de beurt dan zonder modelaanroep
    # naar de werkgebied-worker, en geen van de harde werkgebiedroutes neemt hem over.
    intake_actie: IntakeActie | None = None
    # Waar de analist *Vraag Lex* op koos (F3b); de beurt krijgt het object als contextblok mee.
    onderwerp: Onderwerp | None = None
    # Een klik op een suggestie (F3b): een vaste handeling, zonder model gerouteerd (`ACTIE_TAAK`).
    actie: Actie | None = None
    # Het plan van een regie dat de jurist bevestigde (ADR-012). Wijkt het plan van nu af, dan begint de regie niet.
    plan_id: str = Field(default="", pattern=r"^([0-9a-f]{16})?$")
    # De bronnen die aanstaan in dit gesprek (ADR-013, *Bronnen en tools*). Leeg = alleen wetgeving; weggelaten =
    # wat de straat aanbiedt. Een connector die de straat niet aanbiedt, gaat nooit aan.
    bronnen: list[Connector] | None = Field(default=None, max_length=8)
    # Waar die stand vandaan komt (`frontend/lib/connectorsMenu.herkomstVan`): zo zegt Lex wie een uitgezette bron
    # weer aanzet (`agent/bronstand.py`).
    bronnen_herkomst: Literal["gesprek", "werkgebied", "standaard"] | None = None
    # De plugins die in dit gesprek aanstaan (plan contenttoets, C4; `bronmodel.plugins`). None = niet meegegeven: dan
    # beslist alleen de straat (de proefvlag). De werkplek stuurt alleen wat de beheerder aanbiedt.
    plugins: list[PluginNaam] | None = Field(default=None, max_length=8)
    # Een meetvlag (ADR-015): waar de context van de beurt staat. `vraag` (standaard) zet hem als eerste blok in de vraag,
    # ná de historie; `systeem` zet hem als variabel deel van de systeemprompt, zoals vóór ADR-015. Alleen om beide
    # vormen op dezelfde code te vergelijken (metingen/context-2026-11-12); de werkplek stuurt hem niet.
    beurtcontext_plek: Literal["vraag", "systeem"] = "vraag"
    # Een meetvlag (X5d, docs/architectuur/toolreview-centraal.md V1): hoe de centrale agent de tools achter `meer_tools`
    # krijgt. `profiel` (standaard) stapt over naar `centraal_breed`, met een eigen voorvoegsel; `verwijzing` stuurt ze
    # uitgesteld mee (`defer_loading`) en laadt ze met `tool_reference`-blokken. Alleen om beide vormen op dezelfde code
    # te vergelijken; de werkplek stuurt hem niet.
    tools_laden: Literal["profiel", "verwijzing"] = "profiel"
    # Een meetvlag (plan kennis-retrieval, X2a): de ankerstap voor deze beurt aan of uit, ongeacht de straat (`straat` =
    # de proefvlag `ANKERSTAP`). Alleen om beide vormen op dezelfde code te vergelijken; de werkplek stuurt hem niet.
    ankerstap: Literal["straat", "aan", "uit"] = "straat"
    # Een subagent (ADR-016 §A3): het profiel en de opdracht van de centrale agent. Alleen de centrale agent zet ze, via
    # de ene ingang (`api.main.start_beurt`); `POST /v1/runs` neemt ze niet aan. Samen of geen van beide.
    profiel: str = Field(default="", pattern=r"^([a-z][a-z0-9_]{0,63})?$")
    opdracht: SubagentOpdracht | None = None
    # De delegatie van de subagent (ADR-016 §A4): het deelgesprek onthoudt haar, zodat doorvragen er later bij de
    # delegatie als `later_gewijzigd` staat. Met een opdracht (een subagent) of een actie (een kind van de regie: A6 eind,
    # F03: zonder deze onthield een regiekind zijn delegatie niet, en doorvragen markeerde niets). Nooit via HTTP.
    delegatie_id: str = Field(default="", pattern=r"^[A-Za-z0-9]{0,64}$")
    # Het tokenplafond van deze subagent als het plafond van zijn opdracht lager is dan dat van zijn profiel: wat er van
    # het plafond van de delegatie over was toen hij startte (`subagent.voer_plan_uit`; meting 18 dec 2026). Nooit via HTTP.
    budget: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _subagent_heeft_profiel_en_opdracht(self) -> "ChatRequest":
        if bool(self.profiel) != (self.opdracht is not None):
            raise ValueError("een subagent heeft een profiel en een opdracht")
        if self.delegatie_id and self.opdracht is None and not self.actie:
            raise ValueError("een delegatie hoort bij de opdracht van een subagent of de actie van een regiekind")
        if self.budget is not None and self.opdracht is None:
            raise ValueError("een eigen tokenplafond hoort bij de opdracht van een subagent")
        return self

    @model_validator(mode="after")
    def _actie_kiest_de_route(self) -> "ChatRequest":
        """Een actie is een vaste handeling: de supervisor kiest er zonder model agent en taak bij. Alleen
        `werkgebied_annoteren` zet de modus: met `bevestigd` is dat de reeks (`_stroom_voor`). De modus
        `begrippen_verdiepen` van de bevestigingsknop wordt de actie `begrippen_meedenken`. Staat vóór de
        andere validators, zodat die de modus toetsen die de actie koos."""
        if self.modus == "begrippen_verdiepen" and self.actie is None:
            self.actie, self.modus = "begrippen_meedenken", "auto"
            if not self.werkgebied_id:
                raise ValueError("modus 'begrippen_verdiepen' vraagt een werkgebied_id")
        if self.plan_id and self.actie not in REGIE_ACTIES:
            raise ValueError("'plan_id' hoort bij een regie")
        if self.actie is None:
            return self
        if self.modus != "auto":
            raise ValueError("geef 'actie' of 'modus', niet allebei")
        if self.doel is not None or self.doelen is not None or self.intake_actie is not None:
            raise ValueError("een actie kiest zelf wat ze doet; geef geen 'doel', 'doelen' of 'intake_actie'")
        if self.actie in LIJST_ACTIES:
            # Een lijst hoort bij geen werkgebied: dezelfde lijst, waar je hem ook vraagt.
            if self.bevestigd is not None:
                raise ValueError("'bevestigd' hoort bij een actie die om bevestiging vraagt")
            return self
        if not self.werkgebied_id and self.onderwerp is not None:
            self.werkgebied_id = self.onderwerp.werkgebied_id
        if not self.werkgebied_id:
            raise ValueError(f"de actie '{self.actie}' vraagt een werkgebied_id of een onderwerp")
        return self._actie_in_werkgebied()

    def _actie_in_werkgebied(self) -> "ChatRequest":
        """Het deel van `_actie_kiest_de_route` voor een actie binnen een werkgebied: de bevestiging toetsen en de modus
        zetten die de actie kiest. Geen eigen validator: het draait alleen vanuit `_actie_kiest_de_route`."""
        if self.werkvoorraad_id and self.bevestigd is None:
            raise ValueError("'werkvoorraad_id' hoort bij 'bevestigd'")
        if self.bevestigd is not None and self.actie not in BEVESTIG_ACTIES:
            raise ValueError("'bevestigd' hoort bij een actie die om bevestiging vraagt")
        if self.actie == "werkgebied_annoteren":
            self.modus = "werkgebied_annoteren"
        if self.actie == "deelvragen_annoteren":
            self.modus, self.bereik = "werkgebied_annoteren", "deelvragen"
            if not self.deelvraag_id and self.onderwerp is not None and self.onderwerp.soort == "deelvraag":
                self.deelvraag_id = self.onderwerp.id
        return self

    @property
    def is_regie(self) -> bool:
        """Een regie binnen het werkgebied (ADR-012): een klik op `regie_bronnen`/`regie_annoteren`/`regie_uitwerken`. Een getypte opdracht
        herkent `regie.regisseur.opdracht_in` in `_stroom_voor`."""
        return bool(self.werkgebied_id) and self.actie in REGIE_ACTIES

    @property
    def is_werkgebied_annotatie(self) -> bool:
        """De reeks over het werkgebied (fase B): de modus of de actie, nooit een tekstpatroon. Zonder
        `bevestigd` levert hij het voorstel, met `bevestigd` de annotaties."""
        return bool(self.werkgebied_id) and self.modus == "werkgebied_annoteren"

    @model_validator(mode="after")
    def _begrippen_horen_bij_een_werkgebied(self) -> "ChatRequest":
        if self.modus in WERKGEBIED_MODI and not self.werkgebied_id:
            raise ValueError(f"modus '{self.modus}' vraagt een werkgebied_id")
        if self.modus in WERKGEBIED_MODI and (self.doel is not None or self.doelen is not None):
            raise ValueError(f"de route '{self.modus}' kiest zelf wat ze doet; geef geen 'doel' of 'doelen'")
        if self.bevestigd is not None and self.modus != "werkgebied_annoteren" and self.actie not in BEVESTIG_ACTIES:
            raise ValueError("'bevestigd' hoort bij modus 'werkgebied_annoteren' of een actie die om bevestiging vraagt")
        if (self.bereik != "werkgebied" or self.deelvraag_id) and self.modus != "werkgebied_annoteren":
            raise ValueError("'bereik' en 'deelvraag_id' horen bij het annoteren van het werkgebied")
        if self.deelvraag_id and self.bereik != "deelvragen":
            raise ValueError("'deelvraag_id' hoort bij bereik 'deelvragen'")
        if (self.eenheden is not None or self.budget_aandeel is not None) and self.modus != "werkgebied_annoteren":
            raise ValueError("'eenheden' en 'budget_aandeel' horen bij het annoteren van het werkgebied")
        return self

    @model_validator(mode="after")
    def _advies_heeft_een_onderwerp(self) -> "ChatRequest":
        """Een adviesvraag zonder context is geen adviesvraag.

        Elk veld van ChatContext heeft een lege default, dus een leeg of half gevuld blok kwam er
        stilzwijgend doorheen: `_advies_context` bouwde er een kop-zonder-inhoud van en het model
        antwoordde over "de markering" zonder te weten welke. Dat is precies het soort fout dat
        niemand ziet — er komt gewoon een vaag antwoord uit.

        De eis is bewust laag: een fragment óf een bepaling. De werkplek stuurt beide (zie
        `vraagContextVan` in frontend/lib/annotatie.ts), dus dit vangt een programmeerfout of een
        andere client, niet normaal gebruik.
        """
        if self.modus != "advies":
            return self
        c = self.context
        if c is None or not (c.fragment.strip() or c.bwbId.strip() or c.bron_iri.strip()):
            raise ValueError(
                "modus 'advies' vraagt een context met minimaal een fragment, bwbId of bron_iri; "
                "zonder onderwerp is er niets om over te adviseren"
            )
        return self

    @model_validator(mode="after")
    def _reeks_is_een_keuze(self) -> "ChatRequest":
        """Een reeks bestaat uit opties van de keuzekaart: elk met een `bron_iri`, gewoon annoteren.

        Of ze onder één artikel hangen weet dit model niet – dat toetst de reeks tegen de brongraaf
        (`bronmodel.gedeelde_bepaling`) voordat er iets draait."""
        if self.doelen is None:
            return self
        if self.doel is not None:
            raise ValueError("geef 'doel' of 'doelen', niet allebei")
        if self.modus != "auto":
            raise ValueError("een reeks is een annotatieopdracht; 'modus' moet 'auto' zijn")
        if any(not d.bron_iri.strip() for d in self.doelen):
            raise ValueError("elk onderdeel van een reeks heeft een bron_iri")
        return self


class RunStart(BaseModel):
    """Wat een client van een run weet zónder mee te kijken.

    `vraag` zit erbij omdat een tabblad dat halverwege aanhaakt anders tokens uit het niets krijgt:
    de vraag hoort bij de run, niet bij het tabblad dat hem startte. `volgende_seq` en `weggevallen`
    zeggen waar de eventlog staat, zodat aanhaken vanaf het juiste punt kan.
    """

    run_id: str
    conversation_id: str = ""
    vraag: str = ""
    status: str = "loopt"          # loopt | klaar | gestopt | mislukt
    volgende_seq: int = 0
    weggevallen: int = 0


class RunStand(BaseModel):
    """Eén run in de lijst van de sidebar (`GET /v1/runs?actief=true`): loopt hij, of is hij net klaar.

    Bewust zonder vraag en events. `afgerond_op` (ISO, UTC) is leeg zolang hij loopt."""

    run_id: str
    conversation_id: str = ""
    status: str = "loopt"          # loopt | klaar | gestopt | mislukt
    afgerond_op: str | None = None
    # De regierun die deze run startte (ADR-012): de sidebar zet hem onder zijn regiegesprek.
    ouder_run_id: str = ""


class Source(BaseModel):
    label: str
    uri: str
    # Herkomst-velden (additief; de frontend-BFF leest alleen label + uri).
    iri: str | None = None
    jci: str | None = None
    origin_tool: str | None = None
    # De bronnode volgens `bronmodel.vindplaats` (additief): één bepaling is één bron, of hij nu als
    # graaf-IRI of als jci in de trace stond. `regeling` is de citeertitel, ingevuld in finalize.
    bron_iri: str | None = None
    bwb_id: str | None = None
    soort: str | None = None
    regeling: str | None = None
    afkortingen: list[str] | None = None
    # ADR-013: `wettekst` (de BWB, ook als het veld ontbreekt), `kamerstuk`, `bekendmaking`, `uitspraak`
    # of `eu`. Een externe bron heeft `uri` = zijn canonieke id (`bronmodel.extern`) en `link` = de publieke
    # vindplaats.
    brontype: str | None = None
    link: str | None = None
    # Alleen het begin van de tekst kwam mee (een subdivisie in het overzicht van `get_bepaling`): gevonden, niet
    # gelezen (`resultaat.VOORPROEF`). Additief; leeg als de bron gelezen is.
    voorproef: bool | None = None
    # Een pagina van een stuk uit de kennisbank (ADR-019 plan fase 5, 5f): beleid of een handleiding, door de beheerder
    # geplaatst. De werkplek zet het in een eigen groep. Additief; leeg bij een eigen document en elke andere bron.
    kennisbank: bool | None = None


# --- Annotatie (JAS) ---------------------------------------------------------

class AnnotatieAlternatief(BaseModel):
    """Een kandidaat-klasse bij twijfel, met korte motivatie (disambiguatie)."""

    klasse: str
    motivatie: str = ""


class Anker(BaseModel):
    """Exacte positie van een fragment in de samengevoegde brontekst.

    De offsets slaan op de samengevoegde brontekst die het documentpaneel toont – bij een
    per-lid-annotatie is dat alleen die lid-tekst. `bron_hash` is een FNV-1a 32-bit vingerafdruk;
    de UI gebruikt hem om te detecteren of de brontekst verschoven is na een herimport.
    De context-velden (`voor`/`na`) maken het mogelijk het juiste voorkomen van een herhaald
    fragment te kiezen als de offsets verouderd zijn.
    """

    lid: str = ""
    start: int = 0
    eind: int = 0
    voor: str = ""        # tot 48 tekens originele tekst vóór het fragment
    na: str = ""          # tot 48 tekens originele tekst erna
    bron_hash: str = ""   # FNV-1a 32-bit hash van de brontekst, als hex-string
    # Dezelfde hash over alleen het lidsegment ("2. tekst…"). Zie `annotatie.lid_hashes`: daaraan ziet
    # de gedeelde laag per lid of de wettekst sinds de annotatie veranderde.
    lid_hash: str = ""


class AgentRun(BaseModel):
    """De herkomst van één annotatiebeurt: wélk model de voorstellen maakte.

    Reist als `run`-event mee naar de werkplek, die het bij de api vastlegt. Zonder deze gegevens
    is achteraf niet te zeggen waar een markering vandaan komt – precies wat een export moet dragen
    en wat de latere promotie naar de graaf als provenance nodig heeft.
    """

    model: str = ""
    provider: str = ""
    agent_versie: str = ""
    stop_reden: str = ""
    # Wat deze beurt deed en onder welke omstandigheden – voor herleidbaarheid, niet als sleutel voor
    # hergebruik: de gedeelde laag is "de laatste stand", niet "de uitkomst van deze promptversie".
    modus: str = ""              # nieuw | opnieuw | hergebruik
    leden: list[str] = []        # de leden die deze beurt (her)annoteerde of hergebruikte
    prompt_hash: str = ""
    methode_versie: str = ""     # hash over de JAS-klassen en de prioriteitsregels
    instellingen: dict = {}
    tijd: datetime | None = None


class RelatieVoorstel(BaseModel):
    """Een relatievoorstel van de keten (ADR-011, `jas_pipeline/relaties.py`), in de vorm van `RelatieVoorstel` bij de
    api. Eindpunten zijn de ankers van een voorstel, nooit een element-id; de api zet ze na het opslaan om. Aan de kant
    naar mag een hele bepaling staan (`naar_bron`, M-1-1) in plaats van ankers."""

    van_ankers: list[dict[str, Any]]
    naar_ankers: list[dict[str, Any]] = Field(default_factory=list)
    naar_bron: str | None = None
    type: str
    volgorde: int | None = None
    spoor: dict[str, Any] = Field(default_factory=dict)


class AnnotatieVoorstel(BaseModel):
    """Eén door de agent voorgesteld JAS-annotatie-element voor een artikel.

    `tekst` is een letterlijk fragment uit de artikeltekst; `grounded`/`vindplaats` worden
    server-side ingevuld door de brongetrouwheid-check (nooit door het model).
    """

    # Stabiel id, hier toegekend (niet door het model): dezelfde span met dezelfde klasse krijgt in
    # elke run hetzelfde id, zodat de api het element bij een volgende ronde herkent.
    id: str = ""
    klasse: str
    tekst: str
    lid: str = ""
    toelichting: str = ""
    alternatieven: list[AnnotatieAlternatief] = []
    grounded: bool = False
    vindplaats: str = ""               # bwbId/artikel/lid/jci-notatie
    anker: Anker | None = None         # exacte positie in het corpus; de keten zet hem naast `ankers`
    ankers: list[dict[str, Any]] = []   # gevalideerde lokale bronankers, ook bij overspannende elementen
    aandacht: str = ""                 # "" | groen | geel | rood – gezet door de resolver (geel = keuze voor de jurist)
    review_uitleg: str = ""            # uitleg van de gerichte review bij het aandacht-niveau
    # JAS-subtype binnen een samengevoegde klasse (variabele/variabelewaarde, parameter/parameterwaarde,
    # delegatiebevoegdheid/delegatie-invulling). Alleen gezet waar het deterministisch vaststaat
    # (`jas_pipeline/subtype.py`); leeg = onbepaald, nooit geraden.
    jas_subtype: str = ""
    # Wat een Afleidingsregel afleidt (de uitvoer, "aantal gelijke termijnen"); alleen uit het bewijs van de
    # functiedetector (`jas_pipeline/afleiding.py`), leeg = nog niet benoemd.
    afleidt: str = ""
    # Herkomstspoor uit de hybride keten (ADR-001); kan leeg zijn. Zie
    # `jas_pipeline/keten.py` voor de inhoud en `tests/test_provenance_element.py` voor de vragen
    # (opdracht §40) die het moet kunnen beantwoorden.
    trace: dict[str, Any] = {}


#: Zoveel modelaanroepen per beurt staan los in de meting; de tellers lopen daarna gewoon door.
MAX_AANROEPEN = 60


def _uurdeel(usage: Any) -> int | None:
    """`usage.cache_creation.ephemeral_1h_input_tokens`, of `None` als de provider het object niet meldt. Een object
    of een dict: de SDK geeft een model terug, een opname een dict."""
    cc = getattr(usage, "cache_creation", None)
    if cc is None:
        return None
    waarde = cc.get("ephemeral_1h_input_tokens") if isinstance(cc, dict) else getattr(cc, "ephemeral_1h_input_tokens", None)
    return int(waarde) if isinstance(waarde, int) and not isinstance(waarde, bool) else None


#: De velden waarmee de agentvorm zijn profiel aan een aanroep meegeeft (`agentvorm.Agent.ronde`).
PROFIELVELDEN = ("profiel_id", "profiel_versie")


class Verbruiksmeter:
    """Telt het tokenverbruik van één beurt op, over alle LLM-calls heen.

    De Anthropic-SDK geeft bij elk antwoord een `usage`-blok terug.
    Deze meter vangt het op, zodat de api kan boeken hoeveel een gebruiker verbruikte.

    Er is één instantie per beurt (de adapter wordt per beurt gebouwd), en hij telt op met een
    lock: de graph-nodes zijn synchroon en LangGraph kan takken parallel draaien, dus twee calls
    kunnen tegelijk terugkomen.

    Wat waar staat: `invoer` is bij Anthropic de NIET-gecachte rest; het volle promptvolume is
    invoer + cache_lees + cache_schrijf. Alle vier gaan apart naar de api, die beslist hoe ze wegen.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # De beurtsoort (`beurtmeting.route_van`), voor de logregel aan het eind van de beurt.
        self.route = ""
        self.invoer = 0
        self.uitvoer = 0
        self.cache_lees = 0
        self.cache_schrijf = 0
        self.calls = 0
        # Per modelaanroep wat hij kostte en duurde, in volgorde van terugkomst (`beurtmeting`). Begrensd: een
        # beurt met meer aanroepen is zelf het signaal, en de som staat hierboven toch compleet.
        # Met de opbouw van het verzoek erbij (`verzoekopbouw.opbouw`): tekens en vingerafdrukken, geen inhoud.
        self.aanroepen: list[dict[str, Any]] = []
        # Wat er met de sjablonen gebeurde (`beurtmeting.tel_sjabloon`), uit de state; zoals `route`.
        self.sjabloon: dict[str, Any] = {}
        # Voor de contextopbouw (`agent/contextopbouw.py`), over ALLE aanroepen, ook voorbij `MAX_AANROEPEN`:
        # - per rol het verbruik: aantal aanroepen, de vier tellers en de duur;
        # - per rol met een toollus het eerste en het laatste verzoek, de ankers (de exacte omvang van tools + systeem,
        #   per vingerafdruk van het voorvoegsel) en wat de aanroeper over het venster meldde.
        # De meter kent geen rolnamen: of een rol een lus is, zegt de aanroep (`llm_stap.Rol.lus`).
        self._per_rol: dict[str, dict[str, Any]] = {}
        self._lussen: dict[str, dict[str, Any]] = {}
        # Wat deze beurt elders liet draaien en daar zelf boekte (de kaartruns van een regel, `regel_beurt`): het telt in
        # de meting van de beurt, niet in wat de beurt boekt (`als_dict`), anders telt het budget het dubbel.
        self.elders: dict[str, int] = {v: 0 for v in ("invoer", "uitvoer", "cache_lees", "cache_schrijf", "calls")}

    def tel_response(self, resp: Any, ms: int | None = None, opbouw: dict[str, Any] | None = None, *,
                     rol: str = "", lus: bool = False, model: str = "", kader: dict[str, Any] | None = None) -> None:
        """Neem het `usage`-blok van één antwoord op. Zonder usage (of bij een fake) telt het niets.

        `ms` is hoe lang de aanroep duurde, als de adapter het weet; `opbouw` waaruit het verzoek bestond. `rol`, `lus`
        en `kader` komen uit de gedeelde modelstap (`verzoekopbouw.voor_meter`): wie de aanroep deed, of dat een agent
        met een toollus is, en wat de aanroeper over het venster meldde."""
        u = getattr(resp, "usage", None)
        if u is None:
            return
        aanroep: dict[str, Any] = {
            "invoer": int(getattr(u, "input_tokens", 0) or 0),
            "uitvoer": int(getattr(u, "output_tokens", 0) or 0),
            "cache_lees": int(getattr(u, "cache_read_input_tokens", 0) or 0),
            "cache_schrijf": int(getattr(u, "cache_creation_input_tokens", 0) or 0),
        }
        # Het deel van het geschreven dat een uur blijft: het cachepunt op de systeemprompt, dus tools + systeem
        # (ADR-015). Alleen als de provider het object `cache_creation` meldt; zonder is er geen anker.
        uur = _uurdeel(u)
        if uur is not None:
            aanroep["cache_schrijf_1u"] = uur
        if ms is not None:
            aanroep["ms"] = int(ms)
        if rol:
            aanroep["rol"] = rol
        if model:
            aanroep["model"] = model
        if opbouw:
            aanroep.update(opbouw)
        # Het profiel van de agent die aanriep (ADR-016 §A3), als de agentvorm het in het kader zette. Per aanroep, omdat
        # één beurt meer agents kan draaien (de ophaal-agent en daarna een ander profiel).
        for veld in PROFIELVELDEN:
            if kader and kader.get(veld):
                aanroep[veld] = str(kader[veld])
        with self._lock:
            self.calls += 1
            self.invoer += aanroep["invoer"]
            self.uitvoer += aanroep["uitvoer"]
            self.cache_lees += aanroep["cache_lees"]
            self.cache_schrijf += aanroep["cache_schrijf"]
            if len(self.aanroepen) < MAX_AANROEPEN:
                self.aanroepen.append(aanroep)
            som = self._per_rol.setdefault(rol or "onbekend", {
                "model": "", "aanroepen": 0, "invoer": 0, "cache_lees": 0, "cache_schrijf": 0, "uitvoer": 0, "duur": 0})
            som["model"] = model or som["model"]
            som["aanroepen"] += 1
            for veld in ("invoer", "cache_lees", "cache_schrijf", "uitvoer"):
                som[veld] += aanroep[veld]
            som["duur"] += aanroep.get("ms", 0)
            if lus and rol:
                stand = self._lussen.setdefault(rol, {"begin": aanroep, "ankers": {}, "kader": {}})
                stand["laatste"] = aanroep
                if uur:
                    stand["ankers"][(aanroep.get("tools_hash", ""), aanroep.get("system_hash", ""))] = uur
                if kader:
                    stand["kader"] = {**stand["kader"], **kader}

    def tel_mislukt(self, *, rol: str, model: str, reden: str, http_status: int | None = None) -> None:
        """Een aanroep die geen antwoord gaf en daarom niets kostte, maar wel in de lijst `aanroepen` hoort: de lichte
        modelklasse die de omgeving niet heeft (ADR-016 §A2, `agentvorm.Subagent.ronde`). Telt niet in de sommen."""
        aanroep: dict[str, Any] = {"invoer": 0, "uitvoer": 0, "cache_lees": 0, "cache_schrijf": 0, "rol": rol,
                                   "model": model, "mislukt": reden}
        if http_status is not None:
            aanroep["http_status"] = int(http_status)
        with self._lock:
            if len(self.aanroepen) < MAX_AANROEPEN:
                self.aanroepen.append(aanroep)

    def gedraaid(self) -> list[str]:
        """De modellen waarop deze beurt echt draaide, in volgorde: zonder de aanroepen die mislukten."""
        with self._lock:
            return list(dict.fromkeys(a["model"] for a in self.aanroepen if a.get("model") and not a.get("mislukt")))

    def stand(self) -> dict[str, Any]:
        """Een momentopname voor de contextopbouw: de sommen, het verbruik per rol, de lussen en de (begrensde) lijst
        aanroepen. Kopieën, onder het slot genomen."""
        with self._lock:
            return {
                "calls": self.calls, "invoer": self.invoer, "uitvoer": self.uitvoer,
                "cache_lees": self.cache_lees, "cache_schrijf": self.cache_schrijf,
                "per_rol": {rol: dict(som) for rol, som in self._per_rol.items()},
                "lussen": {rol: {**lus, "ankers": dict(lus["ankers"]), "kader": dict(lus["kader"])}
                           for rol, lus in self._lussen.items()},
                "aanroepen": list(self.aanroepen),
            }

    @property
    def totaal(self) -> int:
        return self.invoer + self.uitvoer + self.cache_lees + self.cache_schrijf

    def tel_elders(self, verbruik: Mapping[str, Any] | None) -> None:
        """Tel het verbruik van iets dat deze beurt elders liet draaien (een kaartrun) bij `elders`."""
        with self._lock:
            for veld in self.elders:
                self.elders[veld] += int((verbruik or {}).get(veld) or 0)

    @property
    def elders_totaal(self) -> int:
        return sum(self.elders[v] for v in ("invoer", "uitvoer", "cache_lees", "cache_schrijf"))

    def als_dict(self) -> dict[str, int]:
        return {
            "invoer": self.invoer,
            "uitvoer": self.uitvoer,
            "cache_lees": self.cache_lees,
            "cache_schrijf": self.cache_schrijf,
            "calls": self.calls,
        }
