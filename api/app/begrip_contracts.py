"""Wirecontract voor begrippen (spoor D, levering 2; slank volgens NL-SBB sinds spoor I1).

Een begrip is een analyse-uitkomst binnen één werkgebied, nooit een wettelijke definitie. De inhoud
volgt NL-SBB: term (naam, alternatieve termen), definitie, uitleg, context (toelichting) en
voorbeelden. Wat een oude rij nog meer draagt (JAS-duiding, begripstype, onderbouwing …) valt bij het
lezen weg (`extra="ignore"`).
"""
from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Herkomst(str, Enum):
    letterlijk = "letterlijk"          # de definitie staat zo in de bron
    samengesteld = "samengesteld"      # uit meerdere bronpassages samengesteld
    geformuleerd = "geformuleerd"      # door de analist geformuleerd


class Oordeel(str, Enum):
    wel = "wel"
    niet = "niet"
    onzeker = "onzeker"


class KoppelRol(str, Enum):
    duiding = "duiding"                # het element duidt dit begrip aan (primair: één per element)
    definitie = "definitie"            # het element ondersteunt de definitie (bv. een brondefinitie)
    afgeleid = "afgeleid"              # het element is de afleidingsregel die dit begrip afleidt: een tussenresultaat
    #                                    zonder eigen formulering (M01 §2.2.2 en h.6; M02 §1.2)
    context = "context"                # het element geeft context, draagt het begrip niet
    waarde = "waarde"                  # het element is een waarde of duur van dit begrip (een variabelewaarde, een
    #                                    parameterwaarde als getal, "zes weken"); het landt, maar draagt het begrip niet
    #                                    (besluit V1, plan-begrippen-uit-markeringen; P28)


class Beoordeling(str, Enum):
    open = "open"
    akkoord = "akkoord"
    afgewezen = "afgewezen"


class Voorbeeld(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tekst: str = Field(min_length=1, max_length=2000)
    oordeel: Oordeel
    # Waarom de stelling wel of niet waar is (M02 §3.5.5b, M03 ad 3a). Optioneel. Spoor I1 schrapte haar; besluit
    # eigenaar 25 nov 2026 haalt haar terug (plan lessen Termijnen §10, B5).
    toelichting: str = Field(default="", max_length=2000)


#: De soorten waarde die een begrip kan hebben (plan lessen Termijnen-bibliotheek, V2; D5 van het plan afleidingsregels).
#: `percentage` (G6, plan methode-gaten fase 3a): een getal van 0 tot en met 100, met optionele decimalen.
WaardeSoort = Literal["ja_nee", "datum", "bedrag", "aantal", "duur", "tekst", "opsomming", "percentage"]

_PROCENT = re.compile(r"^\s*(\d{1,3}(?:[.,]\d+)?)\s*%?\s*$")


def procent(tekst: str) -> float | None:
    """Een percentage als getal ("12,5%", "12.5", "100"), of None als het geen percentage is."""
    m = _PROCENT.match(tekst or "")
    return float(m.group(1).replace(",", ".")) if m else None


class Waardebereik(BaseModel):
    """Wat voor waarde een variabele of parameter heeft: zonder waardebereik is een voorbeeld niet te toetsen en een regel
    niet te bouwen. Alles behalve de soort is optioneel; `waarden` alleen bij een opsomming."""
    model_config = ConfigDict(extra="forbid")

    soort: WaardeSoort
    eenheid: str = Field(default="", max_length=80)          # "euro", "dagen", "maanden"
    decimalen: int | None = Field(default=None, ge=0, le=10)
    minimum: str = Field(default="", max_length=40)          # als tekst: een datum, een bedrag of een aantal
    maximum: str = Field(default="", max_length=40)
    waarden: list[str] = Field(default_factory=list, max_length=100)
    toelichting: str = Field(default="", max_length=1000)     # "naar boven afgerond op hele euro's"

    @field_validator("waarden")
    @classmethod
    def _waarden(cls, v: list[str]) -> list[str]:
        uit = [w.strip() for w in v if w.strip()]
        if len({w.casefold() for w in uit}) != len(uit):
            raise ValueError("elke toegestane waarde één keer")
        return uit

    @model_validator(mode="after")
    def _opsomming(self) -> "Waardebereik":
        if self.soort == "opsomming" and not self.waarden:
            raise ValueError("een opsomming noemt haar toegestane waarden")
        if self.soort != "opsomming" and self.waarden:
            raise ValueError("toegestane waarden horen alleen bij een opsomming")
        if self.soort == "percentage":
            grenzen = []
            for naam, v in (("minimum", self.minimum), ("maximum", self.maximum)):
                if v.strip():
                    p = procent(v)
                    if p is None or p > 100:
                        raise ValueError(f"het {naam} van een percentage ligt tussen 0 en 100")
                    grenzen.append(p)
            if len(grenzen) == 2 and grenzen[0] > grenzen[1]:
                raise ValueError("het minimum ligt boven het maximum")
        return self


class KlasseKeuze(BaseModel):
    """De klasse van het begrip als de analist afwijkt van wat de markeringen zeggen: wat de tekst als rechtsobject noemt,
    kan in de regels een ja/nee-kenmerk zijn. De reden is optioneel (besluit gebruiker 10 dec 2026)."""
    model_config = ConfigDict(extra="forbid")

    klasse: str = Field(min_length=1, max_length=80)
    reden: str = Field(default="", max_length=2000)

    @field_validator("klasse")
    @classmethod
    def _klasse(cls, v: str) -> str:
        from .jas_klassen import GELDIGE_JAS_KLASSEN
        if v not in GELDIGE_JAS_KLASSEN:
            raise ValueError("een van de dertien JAS-klassen")
        return v

    @field_validator("reden")
    @classmethod
    def _reden(cls, v: str) -> str:
        return v.strip()


_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


#: De soorten interpretatiebron (M02 §3.5.4): waar een begrip buiten de wettekst om wordt uitgelegd.
InterpretatieSoort = Literal["wetsgeschiedenis", "jurisprudentie", "beleid", "literatuur"]

#: Een ECLI uit Nederland: `ECLI:NL:<instantie>:<jaar>:<nummer>`.
ECLI = re.compile(r"^ECLI:NL:[A-Z0-9]{1,7}:\d{4}:[A-Z0-9.]{1,25}$")
#: Een Kamerstuk: de vorm van officielebekendmakingen.nl (`kst-35302-3`, ook met een letter of een romeinse rang), of
#: een dossiernummer met een stuknummer ("Kamerstukken II 2019/20, 35 302, nr. 3").
KAMERSTUK = re.compile(r"^kst-\d{4,6}(?:-[A-Z0-9]{1,6})?-\d{1,4}$|\b\d{2}\s?\d{3}(?:[-\s][A-Z0-9]{1,6})?,\s*nr\.?\s*\d{1,4}\b",
                       re.I)
#: Een eigen document of stuk uit de kennisbank (`/v1/documenten`): `doc:<uuid>`, eventueel met pagina of blok.
DOCUMENT = re.compile(r"^doc:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?::[pb]\d{1,5})?$")
#: De grens van een duiding: kort, in eigen woorden. Citeren gebeurt bij de markering, niet hier (brongetrouwheid).
MAX_DUIDING = 500


class Interpretatiebron(BaseModel):
    """Een bron die de betekenis van het begrip mede bepaalt (G6). De api toetst de vorm van de vindplaats, niet of ze
    bestaat: een ECLI bij jurisprudentie, een Kamerstuk bij wetsgeschiedenis, een document-id of vrije tekst bij beleid,
    vrije tekst bij literatuur."""
    model_config = ConfigDict(extra="forbid")

    soort: InterpretatieSoort
    vindplaats: str = Field(min_length=1, max_length=300)
    duiding: str = Field(default="", max_length=MAX_DUIDING)
    # Alleen bij jurisprudentie (M02 §3.5.4): welke rechter, en of de uitspraak onherroepelijk is.
    instantie: str = Field(default="", max_length=200)
    onherroepelijk: Literal["ja", "nee", "onbekend"] | None = None

    @field_validator("vindplaats", "duiding", "instantie")
    @classmethod
    def _schoon(cls, v: str) -> str:
        return " ".join(v.split())

    @model_validator(mode="after")
    def _vorm(self) -> "Interpretatiebron":
        v = self.vindplaats
        if not v:
            raise ValueError("de vindplaats is verplicht")
        if self.soort == "jurisprudentie":
            if not ECLI.match(v.upper()):
                raise ValueError("een uitspraak heeft een ECLI als vindplaats, zoals ECLI:NL:HR:2020:1234")
            self.vindplaats = v.upper()
            if self.onherroepelijk is None:
                self.onherroepelijk = "onbekend"
        elif self.instantie or self.onherroepelijk is not None:
            raise ValueError("instantie en onherroepelijk horen alleen bij jurisprudentie")
        if self.soort == "wetsgeschiedenis" and not KAMERSTUK.search(v):
            raise ValueError("wetsgeschiedenis heeft een Kamerstuk als vindplaats, zoals kst-35302-3 of "
                             "\"Kamerstukken II 2019/20, 35 302, nr. 3\"")
        if self.soort == "beleid" and v.lower().startswith("doc:") and not DOCUMENT.match(v.lower()):
            raise ValueError("een document heeft de vorm doc:<id> uit Mijn documenten of de kennisbank")
        return self

    def ecli(self) -> str:
        return self.vindplaats if self.soort == "jurisprudentie" else ""

    def kamerstuk(self) -> str:
        """De vindplaats als officielebekendmakingen-id (`kst-…`), als ze die vorm heeft."""
        return self.vindplaats.lower() if self.soort == "wetsgeschiedenis" and self.vindplaats.lower().startswith("kst-") \
            else ""


#: De grens van een letterlijke passage uit een gelezen stuk (G12): genoeg voor een alinea uit een MvT of een rechtsoverweging.
MAX_PASSAGE = 4000


class GeciteerdeBron(Interpretatiebron):
    """Een interpretatiebron met de letterlijke passage waarop de vondst rust (G12, plan methode-gaten fase 5, 5d): de
    onderbouwing van een lezing van een open punt, en een voorstel `interpretatie` bij een begrip. De passage is een
    citaat uit het gelezen stuk, niet in eigen woorden; de duiding blijft kort en eigen. De api kan de passage niet
    tegen het stuk toetsen (het staat in een connector, niet in de graaf); wie haar aanlevert, staat in `door`."""
    passage: str = Field(min_length=1, max_length=MAX_PASSAGE)

    @field_validator("passage")
    @classmethod
    def _passage(cls, v: str) -> str:
        # Letterlijk: alleen de rand. Binnen de passage blijft de tekst zoals het stuk haar geeft.
        v = v.strip()
        if not v:
            raise ValueError("een vondst noemt de letterlijke passage uit het stuk")
        return v

    def sleutel(self) -> tuple[str, str, str]:
        """Twee keer dezelfde vondst (dezelfde bron, dezelfde passage) telt één keer."""
        return (self.soort, self.vindplaats, " ".join(self.passage.split()))


def datum_of_leeg(v: str | None) -> str:
    """Een datum als JJJJ-MM-DD, of leeg (B8)."""
    v = (v or "").strip()
    if not v:
        return ""
    try:
        if not _DATUM.match(v):
            raise ValueError
        date.fromisoformat(v)
    except ValueError:
        raise ValueError("een datum als JJJJ-MM-DD") from None
    return v


class BegripInhoud(BaseModel):
    """Alles optioneel behalve de naam: een begrip groeit. De accorderingspoort vraagt de rest."""

    model_config = ConfigDict(extra="ignore")

    naam: str = Field(min_length=1, max_length=200)
    alternatieve_termen: list[str] = Field(default_factory=list, max_length=50)
    # NL-SBB `skos:scopeNote`: de grenzen of het gebruik van het begrip (in beeld: *Toelichting*).
    context: str = Field(default="", max_length=4000)
    definitie: str = Field(default="", max_length=8000)
    # De api rekent herkomst en `definitie_door` bij elke schrijfactie (`begrip_store.met_afgeleid`); wat
    # een client meestuurt telt niet. Letterlijk is alleen een overgenomen brondefinitie.
    definitie_herkomst: Herkomst | None = None
    # Wie de definitie voorstelde (fase E): `lex` als ze van een voorstel van Lex komt en ongewijzigd
    # is overgenomen, `analist` zodra een mens de tekst schreef of aanpaste; leeg = onbekend of geen
    # definitie.
    definitie_door: Literal["", "analist", "lex"] = ""
    # NL-SBB `rdfs:comment`: in eenvoudige taal (B1), gericht op begrijpen.
    uitleg: str = Field(default="", max_length=8000)
    voorbeelden: list[Voorbeeld] = Field(default_factory=list, max_length=100)
    # V2 en V4 (plan lessen Termijnen-bibliotheek, besluit gebruiker 24 nov 2026: P15 bijgesteld). Optioneel: een begrip
    # groeit, en de poort vraagt ze niet. De afgeleide klasse rekent de api bij het lezen (`begrip_store.klasse_van`).
    waardebereik: Waardebereik | None = None
    klasse_keuze: KlasseKeuze | None = None
    eigenaar: str = Field(default="", max_length=200)        # wie het begrip beheert (een organisatieonderdeel)
    # B8 (plan lessen Termijnen §10; M01 h.3 stap 3a, M02 §3.5.2a; besluit eigenaar 25 nov 2026): de juridische
    # geldigheid, als JJJJ-MM-DD. Niet de datum van registratie: per wanneer geldt deze betekenis. Optioneel; een
    # opvolger zet ze bij een nieuwe betekenis (`begrip_relatie_store.nieuwe_betekenis`).
    geldig_vanaf: str = ""
    geldig_tot: str = ""
    # G6 (plan methode-gaten fase 3a, K3): van welk begrip dit een kenmerk is – een ander begrip in hetzelfde werkgebied,
    # of een generiek begrip. Een veld, geen begriprelatie; de markeringrelatie *is kenmerk van* levert alleen het
    # voorstel. De store toetst bestaan, zelfverwijzing en kring.
    kenmerk_van: str = Field(default="", max_length=64)
    # Voorstellen voor `kenmerk_van` die de analist afwees: die stelt de kaart niet opnieuw voor.
    kenmerk_van_afgewezen: list[str] = Field(default_factory=list, max_length=50)
    # G6: bronnen buiten de wettekst die de betekenis mede bepalen (M02 §3.5.4).
    interpretatiebronnen: list[Interpretatiebron] = Field(default_factory=list, max_length=50)

    @field_validator("kenmerk_van")
    @classmethod
    def _kenmerk_van(cls, v: str) -> str:
        return v.strip()

    @field_validator("geldig_vanaf", "geldig_tot")
    @classmethod
    def _datum(cls, v: str) -> str:
        return datum_of_leeg(v)

    @model_validator(mode="after")
    def _volgorde(self):
        if self.geldig_vanaf and self.geldig_tot and self.geldig_tot < self.geldig_vanaf:
            raise ValueError("geldig tot ligt vóór geldig vanaf")
        return self

    @field_validator("naam")
    @classmethod
    def _naam(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("naam is verplicht")
        return v.strip()

    @field_validator("alternatieve_termen")
    @classmethod
    def _lijst(cls, v: list[str]) -> list[str]:
        return [t.strip() for t in v if t.strip()]


class BegripInvoer(BaseModel):
    """Een nieuw begrip, met de elementen waaruit het ontstaat. Zonder elementen weigert de store (422 `geen_passage`):
    een begrip rust altijd op minstens één annotatie. Geen `min_length` hier, zodat de fout een melding draagt."""

    inhoud: BegripInhoud
    element_ids: list[str] = Field(default_factory=list, max_length=200)
    rol: KoppelRol = KoppelRol.duiding


class BegripInhoudDeel(BegripInhoud):
    """De velden die een wijziging raakt: wat ontbreekt, blijft zoals het was (Termijnen e2e, 20 nov 2026: een PATCH
    vroeg de hele inhoud, en wat een client wegliet viel weg). De werkplek stuurt alles en merkt geen verschil."""

    # Een bewuste verruiming van het veld van `BegripInhoud`: hier mag de naam ontbreken.
    naam: str | None = Field(default=None, min_length=1, max_length=200)  # type: ignore[assignment]

    @field_validator("naam")
    @classmethod
    def _naam(cls, v: str | None) -> str | None:  # type: ignore[override]
        if v is not None and not v.strip():
            raise ValueError("naam is verplicht")
        return None if v is None else v.strip()


class BegripWijziging(BaseModel):
    verwachte_revisie: int = Field(ge=1)
    inhoud: BegripInhoudDeel

    @field_validator("inhoud", mode="before")
    @classmethod
    def _deel(cls, v):
        """Een volledige `BegripInhoud` (code die de hele inhoud meegeeft) telt als de velden die erin gezet zijn."""
        return v.model_dump(exclude_unset=True) if isinstance(v, BaseModel) else v
    #: De jurist is akkoord met de nieuwe inhoud: een geaccordeerd begrip wordt in dezelfde transactie opnieuw
    #: geaccordeerd als de poort het toelaat (zoals `KoppelInvoer.akkoord`). Eén aanroep in plaats van twee.
    akkoord: bool = False
    reden: str = Field(default="", max_length=2000)


class KoppelInvoer(BaseModel):
    verwachte_revisie: int = Field(ge=1)
    element_ids: list[str] = Field(min_length=1, max_length=200)
    rol: KoppelRol = KoppelRol.duiding
    motivatie: str = Field(default="", max_length=4000)
    #: De jurist zag de passages en is akkoord: de koppelingen zijn meteen beoordeeld, en een geaccordeerd begrip wordt
    #: opnieuw geaccordeerd als de poort het toelaat (zoals koppelen vanuit een groep). Eén aanroep in plaats van drie.
    akkoord: bool = False
    reden: str = Field(default="", max_length=2000)


class KoppelWijziging(BaseModel):
    verwachte_revisie: int = Field(ge=1)
    rol: KoppelRol | None = None
    motivatie: str | None = Field(default=None, max_length=4000)
    #: Zet de motivatie achter de bestaande (met wie), in plaats van haar te vervangen. Vervangen blijft de standaard
    #: (de werkplek bewerkt de tekst zelf); de vorige tekst staat dan in de audit (`motivatie_voor`).
    motivatie_aanvullen: bool = False
    beoordeling: Beoordeling | None = None


class Revisie(BaseModel):
    verwachte_revisie: int = Field(ge=1)


class Accordering(Revisie):
    """Accorderen, met een optionele reden (besluit gebruiker 10 dec 2026): wie accordeerde staat altijd in de revisie
    en de audit, de reden als die er is."""

    reden: str = Field(default="", max_length=2000)

    @field_validator("reden")
    @classmethod
    def _reden(cls, v: str) -> str:
        return v.strip()


class ValidatieNaspeling(BaseModel):
    model_config = ConfigDict(extra="forbid")
    soort: Literal["naspeling"]
    naspeling_id: str = Field(min_length=1, max_length=64)


class ValidatieReview(BaseModel):
    """Een review door iemand van een andere discipline (een uitvoerder, een gegevensspecialist): wie keek, en wat."""
    model_config = ConfigDict(extra="forbid")
    soort: Literal["review"]
    discipline: str = Field(min_length=1, max_length=120)
    toelichting: str = Field(min_length=1, max_length=2000)

    @field_validator("discipline", "toelichting")
    @classmethod
    def _gevuld(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("is verplicht")
        return v.strip()


class Validatie(Revisie):
    """Valideren (V3, G6; K1): een stempel op een geaccordeerd begrip, geen nieuwe status. Met de hand (K2): na een
    naspeling waarin elke stap klopte en die het begrip noemt, of na een review."""
    model_config = ConfigDict(extra="forbid")
    waarmee: ValidatieNaspeling | ValidatieReview = Field(discriminator="soort")


class KoppelSelectie(BaseModel):
    """Meer koppelingen van één begrip in één transactie en één revisie: alles of niets."""

    verwachte_revisie: int = Field(ge=1)
    koppeling_ids: list[str] = Field(min_length=1, max_length=500)

    @field_validator("koppeling_ids")
    @classmethod
    def _uniek(cls, v: list[str]) -> list[str]:
        if len(v) != len(set(v)):
            raise ValueError("elke koppeling hoogstens één keer")
        return v


class KoppelBeoordelingen(KoppelSelectie):
    beoordeling: Beoordeling


class GebruikInvoer(BaseModel):
    """Een generiek begrip gebruiken in dit werkgebied (ADR-006)."""

    begrip_id: str = Field(min_length=1, max_length=64)


# --- Lezen over werkgebieden heen (fase F4) -----------------------------------------------------

class BegripStatus(str, Enum):
    concept = "concept"
    geaccordeerd = "geaccordeerd"
    vervangen = "vervangen"


class BegripZoekvraag(BaseModel):
    """Zoeken in de begrippen van alle actieve werkgebieden (`GET /v1/begrippen`). graph-qa
    (`search_begrippen`) vraagt niets wat hier niet staat – `tests/test_contract_drift.py` daar."""

    q: str = Field(default="", max_length=200)
    status: list[BegripStatus] = Field(default_factory=list, max_length=3)
    werkgebied_id: str | None = Field(default=None, max_length=64)
    # Het werkgebied van de vrager: zijn begrippen staan bij een gelijke treffer vooraan.
    eerst: str | None = Field(default=None, max_length=64)
    # Alleen de generieke begrippen (ADR-006), of alleen die van een werkgebied.
    kader: Literal["generiek", "werkgebied"] | None = None
    # Te doen (de chip *Te doen*): een geaccordeerd begrip om te herbeoordelen. `True` alleen die, `False` juist niet
    # (een statuschip: te doen telt niet ook bij zijn status), `None` allebei.
    te_doen: bool | None = None


class BegripVerificatie(BaseModel):
    """Kandidaten uit de graaf laten bevestigen (`POST /v1/begrippen/verifieer`). `werkgebieden`: ook van
    deze werkgebieden de projectiehash van nu, als er geen begrip van gevonden is."""

    ids: list[str] = Field(default_factory=list, max_length=50)
    werkgebieden: list[str] = Field(default_factory=list, max_length=50)
