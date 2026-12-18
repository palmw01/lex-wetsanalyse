"""Wirecontract voor afleidingsregels, v2 (activiteit 3b; ADR-021 bijlage A, op de blauwdruk van ADR-018).

Een regel leidt precies één begrip af (de uitvoer) en heeft een begrip voor zichzelf ("bepalen ‹uitvoer›"). Regel en
regelbegrip zijn één object: de naam van de regel is de naam van het regelbegrip. Een regel heeft één of meer gevallen;
een geval heeft een uitkomst en optioneel voorwaarden, allebei als reeks **termen**: een bestaand begrip, een woord uit
het register (`jas_operatoren.WOORDEN`) of een waarde. Geen vrije tekst: de zin leidt de api af (`regeltekst.py`), en de
invoer, de parameters en de keten leidt code af uit de termen. Voorwaarden zijn hooguit twee lagen.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator, model_validator

from .begrip_contracts import datum_of_leeg
from .interpretatiebron import Interpretatiebron
from .jas_operatoren import WOORDEN

_ID = r"^[A-Za-z0-9._:-]{1,64}$"

#: De klassen die zelf een grondslag van een regel zijn (ADR-018 §2). `begrip_store.toets_afgeleid` leest ze: een
#: tussenresultaat rust met de rol `afgeleid` op een markering van deze klassen.
GRONDSLAG_KLASSEN = ("Afleidingsregel", "Rechtsbetrekking", "Tijdsaanduiding")

#: De codes van de woorden (ADR-021 bijlage A), in de volgorde van het register.
WoordCode = Literal[tuple(WOORDEN)]  # type: ignore[valid-type]
#: Een waarde die niet bekend is: geldig in een voorbeeld en in een regel (ADR-021 §5).
ONBEKEND = "onbekend"
#: Waar/onwaar (besluit 18 dec 2026): ja/nee en true/false worden aangenomen, bewaard wordt één vorm. In een term
#: "waar"/"onwaar", in een voorbeeld WAAR/ONWAAR; "Geen geval van toepassing" als uitvoer van een voorbeeld.
WAAR_WOORDEN, ONWAAR_WOORDEN = frozenset({"waar", "ja", "true"}), frozenset({"onwaar", "nee", "false"})
GEEN_GEVAL = "Geen geval van toepassing"


def _waar_onwaar(v: str, waar: str, onwaar: str) -> str:
    k = v.casefold()
    return waar if k in WAAR_WOORDEN else onwaar if k in ONWAAR_WOORDEN else v


def voorbeeldwaarde(v: str) -> str:
    """Een waarde of uitvoer van een voorbeeld in vaste vorm."""
    v = _waar_onwaar(" ".join(v.split()), "WAAR", "ONWAAR")
    return GEEN_GEVAL if v.casefold().rstrip(".") == GEEN_GEVAL.casefold() else v


class RegelSoort(str, Enum):
    rekenregel = "rekenregel"          # een hoogte, aantal, duur of datum
    beslisregel = "beslisregel"        # ja of nee, ook: bestaat een recht of bevoegdheid
    specialisatie = "specialisatie"    # hoort een rechtssubject of rechtsobject tot een groep


class Beoordeling(str, Enum):
    open = "open"
    akkoord = "akkoord"
    afgewezen = "afgewezen"


class VoorbeeldOordeel(str, Enum):
    """Eén oordeel per voorbeeld: is de uitvoer juridisch juist (ADR-021 §5)?"""
    open = "open"
    ja = "ja"
    nee = "nee"


class Term(BaseModel):
    """Eén stuk van een uitkomst of voorwaarde."""
    model_config = ConfigDict(extra="forbid")

    soort: Literal["begrip", "woord", "waarde"]
    begrip_id: str = Field(default="", max_length=64)
    woord: WoordCode | None = None  # type: ignore[valid-type]
    waarde: str = Field(default="", max_length=200)

    @field_validator("waarde")
    @classmethod
    def _waarde(cls, v: str) -> str:
        return _waar_onwaar(" ".join(v.split()), "waar", "onwaar")

    @model_validator(mode="after")
    def _vorm(self) -> "Term":
        if self.soort == "begrip" and not self.begrip_id:
            raise ValueError("een begrip verwijst naar een begrip (begrip_id)")
        if self.soort == "woord" and self.woord is None:
            raise ValueError("een woord is een van de woorden van het register: " + ", ".join(WOORDEN))
        if self.soort == "waarde" and not self.waarde:
            raise ValueError("een waarde is niet leeg; een onbekende waarde heet \"onbekend\"")
        vreemd = [k for k, v in (("begrip_id", self.begrip_id), ("woord", self.woord), ("waarde", self.waarde))
                  if v and k != {"begrip": "begrip_id", "woord": "woord", "waarde": "waarde"}[self.soort]]
        if vreemd:
            raise ValueError(f"een term van soort {self.soort} heeft geen {', '.join(vreemd)}")
        return self


class Voorwaarde(BaseModel):
    """Een voorwaarde: een reeks termen ("*leeftijd* **groter of gelijk aan** 18"), met `niet` als ontkenning."""
    model_config = ConfigDict(extra="forbid")

    termen: list[Term] = Field(min_length=1, max_length=20)
    niet: bool = False


class Groep(BaseModel):
    """De tweede laag: een groep voorwaarden binnen de lijst (handleiding p. 50). Dieper gaat het niet."""
    model_config = ConfigDict(extra="forbid")

    verband: Literal["alle", "een_van"] = "alle"
    voorwaarden: list[Voorwaarde] = Field(min_length=1, max_length=20)


class Voorwaarden(BaseModel):
    """De eerste laag: de voorwaarden van een geval, alle of één van."""
    model_config = ConfigDict(extra="forbid")

    verband: Literal["alle", "een_van"] = "alle"
    delen: list[Union[Voorwaarde, Groep]] = Field(min_length=1, max_length=40)


class Geval(BaseModel):
    """Eén blok van de regel: een uitkomst onder voorwaarden. Een lege uitkomst mag in een concept; de poort vraagt
    hem. Meer gevallen met dezelfde uitvoer staan onder elkaar, zonder voorrang."""
    model_config = ConfigDict(extra="forbid")

    label: str = Field(default="", max_length=80)
    uitkomst: list[Term] = Field(default_factory=list, max_length=40)
    voorwaarden: Voorwaarden | None = None

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        return " ".join(v.split())


class VoorbeeldWaarde(BaseModel):
    """De waarde van één invoerbegrip in een voorbeeld; `onbekend` is een geldige waarde."""
    model_config = ConfigDict(extra="forbid")

    begrip_id: str = Field(pattern=_ID)
    waarde: str = Field(min_length=1, max_length=200)

    @field_validator("waarde")
    @classmethod
    def _waarde(cls, v: str) -> str:
        v = voorbeeldwaarde(v)
        if not v:
            raise ValueError("een waarde is niet leeg; een onbekende waarde heet \"onbekend\"")
        return v


class RegelVoorbeeld(BaseModel):
    """Een kolom van de voorbeeldtabel: per invoerbegrip een waarde, de uitvoer als voorspelling en één oordeel. Het
    oordeel, wie het voorbeeld maakte en wie het beoordeelde, zet de server: een nieuw of gewijzigd voorbeeld is `open`,
    en een oordeel komt alleen via `…/voorbeelden/{nr}/oordeel`."""
    model_config = ConfigDict(extra="ignore")

    waarden: list[VoorbeeldWaarde] = Field(default_factory=list, max_length=40)
    uitvoer: str = Field(default="", max_length=200)
    oordeel: VoorbeeldOordeel = VoorbeeldOordeel.open
    toelichting: str = Field(default="", max_length=2000)
    geval: str = Field(default="", max_length=80)        # het label van het geval; leeg: de regel rekent het uit
    door: str = Field(default="", max_length=64)
    beoordeeld_door: str = Field(default="", max_length=64)
    beoordeeld_op: str = Field(default="", max_length=40)

    @field_validator("uitvoer")
    @classmethod
    def _uitvoer(cls, v: str) -> str:
        return voorbeeldwaarde(v)

    @field_validator("waarden")
    @classmethod
    def _uniek(cls, v: list[VoorbeeldWaarde]) -> list[VoorbeeldWaarde]:
        if len({w.begrip_id for w in v}) != len(v):
            raise ValueError("een voorbeeld geeft per invoerbegrip één waarde")
        return v


def termen_van(geval: dict) -> list[dict]:
    """Alle termen van een geval: de uitkomst en elke voorwaarde, in de volgorde van de regel."""
    uit = list(geval.get("uitkomst") or [])
    for deel in ((geval.get("voorwaarden") or {}).get("delen") or []):
        for v in deel.get("voorwaarden") or [deel]:
            uit += v.get("termen") or []
    return uit


def begrippen_in_termen(inhoud: dict) -> list[str]:
    """De begrippen die de gevallen noemen, in volgorde, één keer."""
    return list(dict.fromkeys(t["begrip_id"] for g in inhoud.get("gevallen") or [] for t in termen_van(g)
                              if t.get("soort") == "begrip" and t.get("begrip_id")))


class RegelInhoud(BaseModel):
    model_config = ConfigDict(extra="ignore")

    soort: RegelSoort
    regelbegrip_id: str = Field(pattern=_ID)
    uitvoer_begrip_id: str = Field(pattern=_ID)
    # Optioneel bij elke soort (ADR-021 §2): over wie of wat de regel gaat, en in welk tijdvak.
    onderwerp_begrip_id: str = Field(default="", max_length=64)
    tijd_begrip_id: str = Field(default="", max_length=64)
    # Het lidwoord van de uitvoer in de zin ("Het termijnbedrag moet …"): het begrip draagt het niet.
    lidwoord: Literal["de", "het", ""] = "de"
    gevallen: list[Geval] = Field(min_length=1, max_length=20)
    voorbeelden: list[RegelVoorbeeld] = Field(default_factory=list, max_length=100)
    # Dezelfde velden als een begrip (ADR-021 §4).
    uitleg: str = Field(default="", max_length=8000)
    toelichting: str = Field(default="", max_length=8000)
    eigenaar: str = Field(default="", max_length=200)
    geldig_vanaf: str = ""
    geldig_tot: str = ""
    interpretatiebronnen: list[Interpretatiebron] = Field(default_factory=list, max_length=50)

    @field_validator("geldig_vanaf", "geldig_tot")
    @classmethod
    def _datum(cls, v: str) -> str:
        return datum_of_leeg(v)

    @field_validator("gevallen")
    @classmethod
    def _labels(cls, v: list[Geval]) -> list[Geval]:
        labels = [g.label for g in v if g.label]
        if len(set(labels)) != len(labels):
            raise ValueError("de labels van de gevallen zijn uniek")
        return v

    @model_validator(mode="after")
    def _samenhang(self) -> "RegelInhoud":
        if self.geldig_vanaf and self.geldig_tot and self.geldig_tot < self.geldig_vanaf:
            raise ValueError("geldig tot ligt vóór geldig vanaf")
        rollen = {"het regelbegrip": self.regelbegrip_id, "het onderwerp": self.onderwerp_begrip_id,
                  "het tijdsbegrip": self.tijd_begrip_id}
        dubbel = [k for k, v in rollen.items() if v and v == self.uitvoer_begrip_id]
        if dubbel:
            raise ValueError(f"de uitvoer is niet ook {dubbel[0]} van dezelfde regel")
        termen = begrippen_in_termen(self.model_dump(mode="json"))
        if self.uitvoer_begrip_id in termen:
            raise ValueError("de uitvoer is geen invoer van dezelfde regel: noem haar niet in een uitkomst of voorwaarde")
        if self.regelbegrip_id in termen:
            raise ValueError("het regelbegrip is geen invoer van zijn eigen regel")
        labels = {g.label for g in self.gevallen}
        vreemd = sorted({v.geval for v in self.voorbeelden if v.geval and v.geval not in labels})
        if vreemd:
            raise ValueError("een voorbeeld noemt een geval dat de regel niet heeft: " + ", ".join(vreemd))
        return self


#: Wie een regel of open punt maakte: Lex, de import, of de discipline van de mens die het vastlegde (methode 10). De
#: kolom is 16 tekens.
Herkomst = Literal["lex", "import", "jurist", "regelspecialist"]


class RegelMaken(BaseModel):
    """*Regel maken* (ADR-021 §7): de uitvoer, de soort en de markeringen. De api maakt (of hergebruikt) het regelbegrip
    "bepalen ‹uitvoer›" en een regel met één leeg geval; de elementen worden passages. `naam` geeft het regelbegrip een
    andere naam."""
    model_config = ConfigDict(extra="forbid")

    uitvoer_begrip_id: str = Field(pattern=_ID)
    # Zonder soort stelt code haar voor uit het waardebereik van de uitvoer (`regel_store.voorgestelde_soort`).
    soort: RegelSoort | None = None
    element_ids: list[str] = Field(min_length=1, max_length=60)
    naam: str = Field(default="", max_length=200)
    herkomst: Herkomst = "jurist"


class RegelAanmaak(BaseModel):
    """Een regel met zijn hele inhoud en de markeringen waarop hij rust: de weg van de import, die de regel in één
    keer vastlegt (idempotent op de sleutel in de toelichting). De werkplek en Lex gebruiken `RegelMaken`."""
    model_config = ConfigDict(extra="forbid")

    inhoud: RegelInhoud
    element_ids: list[str] = Field(min_length=1, max_length=60)
    herkomst: Herkomst = "jurist"


class Revisie(BaseModel):
    """De basis van elke schrijfroute op een regel. Een onbekend veld is een 422: een besluit dat stil niets doet,
    bestaat niet."""
    model_config = ConfigDict(extra="forbid")

    verwachte_revisie: int = Field(ge=1)


def _deelmodel() -> type[BaseModel]:
    """`RegelInhoudDeel`: elk veld van `RegelInhoud`, optioneel. Afgeleid, zodat het deel nooit van de inhoud afwijkt;
    de samenhang toetst de store op de inhoud ná de wijziging."""
    velden: dict[str, Any] = {n: (f.annotation | None, None) for n, f in RegelInhoud.model_fields.items()}
    return create_model("RegelInhoudDeel", __config__=ConfigDict(extra="forbid"), **velden)


RegelInhoudDeel = _deelmodel()


class RegelWijziging(Revisie):
    """Wijzigt alleen de meegestuurde velden (ADR-021 bijlage A). `naam` hernoemt het regelbegrip; `akkoord` houdt een
    geaccordeerde regel geaccordeerd als de poort het na de wijziging toelaat."""
    naam: str | None = Field(default=None, min_length=1, max_length=200)
    inhoud: RegelInhoudDeel = Field(default_factory=RegelInhoudDeel)  # type: ignore[valid-type]
    akkoord: bool = False

    def deel(self) -> dict:
        """De meegestuurde velden van de inhoud, zoals de store ze over de bewaarde inhoud legt."""
        return {k: v for k, v in self.inhoud.model_dump(mode="json", exclude_unset=True).items() if v is not None}


class PassagesKoppelen(Revisie):
    """Passages koppelen (ADR-021 §6, zoals `…/koppelingen` bij een begrip). `akkoord`: de jurist zag ze en is akkoord;
    ze zijn meteen beoordeeld, en een geaccordeerde regel wordt in dezelfde transactie opnieuw geaccordeerd als de poort
    het toelaat."""
    element_ids: list[str] = Field(min_length=1, max_length=60)
    akkoord: bool = False


class PassagesBeoordelen(Revisie):
    """Dezelfde beoordeling op meer passages, in één revisie: alles of niets."""
    koppeling_ids: list[str] = Field(min_length=1, max_length=500)
    beoordeling: Beoordeling

    @field_validator("koppeling_ids")
    @classmethod
    def _uniek(cls, v: list[str]) -> list[str]:
        if len(v) != len(set(v)):
            raise ValueError("elke passage hoogstens één keer")
        return v


class VoorbeeldBeoordeling(Revisie):
    """Het oordeel over één voorbeeld. `open` zet het oordeel terug."""
    oordeel: VoorbeeldOordeel
    toelichting: str | None = Field(default=None, max_length=2000)


def _reden() -> str:
    return Field(default="", max_length=2000)  # type: ignore[return-value]


class Afwijzing(Revisie):
    reden: str = _reden()
    # De regel die deze vervangt: de status wordt dan `vervangen`, met `vervangen_door`, en de opvolger draagt
    # `opvolger_van`.
    opvolger_id: str = Field(default="", max_length=64)


class NieuweVersie(Revisie):
    """*Nieuwe versie* (ADR-021 bijlage A): een opvolger met een kopie van de inhoud en de passages; deze regel wordt
    vervangen. `reden` komt in de audit."""
    reden: str = _reden()


class Accordering(Revisie):
    reden: str = _reden()


class ParameterWaardeInvoer(BaseModel):
    parameter_begrip_id: str = Field(pattern=_ID)
    waarde_begrip_id: str = Field(default="", max_length=64)
    waarde: str = Field(min_length=1, max_length=200)
    eenheid: str = Field(default="", max_length=40)
    geldig_vanaf: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    geldig_tot: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    element_id: str = Field(default="", max_length=64)
    getoetst: str = Field(default="", max_length=500)
