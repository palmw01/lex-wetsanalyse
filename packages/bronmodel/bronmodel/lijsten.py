"""De lijstcommando's van de werkplek (`/regelingen`, `/klassen`, …): het register en het contract van een lijst.

Een lijstcommando is een beurt zonder model: graph-qa bouwt de lijst in code (`agent/lijsten.py`), uit de graaf, de
methode of de api, en dezelfde vraag geeft dezelfde lijst. De werkplek toont elke lijst op dezelfde manier: een kaartje
in het gesprek en de rijen in het paneel ernaast (`frontend/lib/lijst.ts`, `LijstPaneel`). Er is dus geen weergave per
commando: een nieuw commando is een regel in `LIJSTEN` en een bouwer in graph-qa.

Deze lijst is de enige bron. `agent.models.LIJST_ACTIES` (de actie op de beurt) en `frontend/lib/lijst.ts` (het menu en
`/help`) zijn de spiegels, bewaakt door `tests/poort/test_lijsten.py`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field


@dataclass(frozen=True)
class LijstSoort:
    #: Het commando (`/regelingen`) en de actie op de beurt (`ChatRequest.actie`).
    naam: str
    #: De kop boven de lijst, in het kaartje en het paneel.
    titel: str
    #: Wat het commando in het menu en in `/help` zegt.
    hulp: str
    #: Enkelvoud en meervoud van een rij ("regeling", "regelingen"): "Bekijk de 22 regelingen".
    eenheid: tuple[str, str]
    #: Waar de lijst vandaan komt, in woorden onder de lijst.
    bron: str
    #: Een tweede weergave in het paneel, naast de rijen (`Lijst.graaf`): "kennisgraaf" is de hele kennisgraaf in de
    #: bestaande graafweergave van de werkplek. Leeg: alleen de rijen.
    graaf: str = ""
    #: De proefvlag waarachter het commando staat (`documenten`, ADR-019); leeg: altijd. Zonder de vlag biedt de werkplek
    #: het niet aan.
    vlag: str = ""
    #: De naam van de aanroep in het spoor, als `lijst_<naam>` al een tool is (`lijst_documenten` is de documenttool).
    tool: str = ""

    @property
    def toolnaam(self) -> str:
        return self.tool or f"lijst_{self.naam}"


LIJSTEN: tuple[LijstSoort, ...] = (
    LijstSoort("regelingen", "Regelingen in de kennisgraaf",
               "Alle regelingen in de kennisgraaf: naam, BWB-id, afkorting, artikelen en geldende versie",
               ("regeling", "regelingen"), "de kennisgraaf"),
    LijstSoort("klassen", "De JAS-klassen",
               "De dertien JAS-klassen met hun kleur, omschrijving en herkenningsvraag",
               ("klasse", "klassen"), "de methode Wetsanalyse (JAS)"),
    LijstSoort("werkgebieden", "Werkgebieden",
               "Alle werkgebieden met hun analysevraag, status en aantal bronnen",
               ("werkgebied", "werkgebieden"), "de werkgebieden van het platform"),
    LijstSoort("regels", "Afleidingsregels",
               "De afleidingsregels over alle werkgebieden: naam, status, uitvoer en werkgebied",
               ("regel", "regels"), "de afleidingsregels van de werkgebieden"),
    LijstSoort("connectors", "Bronnen naast de wet",
               "De bronconnectors: wat ze dekken en of ze in dit gesprek aanstaan",
               ("connector", "connectors"), "het register van de bronconnectors"),
    LijstSoort("graaf", "Stand van de kennisgraaf",
               "Hoeveel regelingen, artikelen, annotatielagen en begrippenkaders de kennisgraaf heeft",
               ("telling", "tellingen"), "de kennisgraaf", graaf="kennisgraaf"),
    LijstSoort("documenten", "Documenten bij dit gesprek",
               "De eigen documenten bij dit gesprek: soort, omvang, status en afbeeldingen",
               ("document", "documenten"), "je eigen documenten bij dit gesprek (geen wettekst)",
               vlag="documenten", tool="lijst_bijlagen"),
)
NAMEN: tuple[str, ...] = tuple(s.naam for s in LIJSTEN)


def soort(naam: str) -> LijstSoort | None:
    return next((s for s in LIJSTEN if s.naam == naam), None)


# --- het contract ----------------------------------------------------------------------------------------------------

class Kenmerk(BaseModel):
    """Een kolom van de lijst: de sleutel in `LijstRij.waarden` en het label dat de werkplek toont."""

    sleutel: str
    label: str


class RijLabel(BaseModel):
    """Een label bij een rij: een JAS-klasse (de kleur komt uit `frontend/lib/jas.ts`) of een status."""

    klasse: str = ""
    toon: Literal["groen", "geel", "rood", "neutraal", "lint", "gevalideerd"] = "neutraal"
    tekst: str = ""


class RijDoel(BaseModel):
    """Wat een klik op de rij opent: een bepaling of regeling als bron, een werkgebied, of een eigen document."""

    soort: Literal["bron", "werkgebied", "document"]
    id: str
    jci: str = ""


class LijstRij(BaseModel):
    id: str
    titel: str
    sub: str = ""
    #: Per kenmerk de waarde; een kenmerk zonder waarde ontbreekt.
    waarden: dict[str, str | int] = Field(default_factory=dict)
    label: RijLabel | None = None
    doel: RijDoel | None = None


class Lijst(BaseModel):
    soort: str
    titel: str
    eenheid: tuple[str, str]
    bron: str
    #: Wanneer de lijst gebouwd is (ISO-datum): dezelfde vraag op dezelfde dag geeft dezelfde lijst.
    peildatum: str
    kenmerken: list[Kenmerk] = Field(default_factory=list)
    rijen: list[LijstRij] = Field(default_factory=list)
    toelichting: str = ""
    #: De tweede weergave in het paneel (`LijstSoort.graaf`): "kennisgraaf", of leeg.
    graaf: Literal["", "kennisgraaf"] = ""


def eenheid_bij(lijst: Lijst | dict, aantal: int) -> str:
    enkel, meer = lijst.eenheid if isinstance(lijst, Lijst) else lijst["eenheid"]
    return enkel if aantal == 1 else meer
