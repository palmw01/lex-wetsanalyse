"""Wirecontract voor bronnode-lagen; offsets zijn Unicode-codepoints."""
import re
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Lifecycle(str, Enum):
    voorgesteld = "voorgesteld"
    human_approved = "human_approved"
    edited = "edited"
    rejected = "rejected"
    published = "published"
    reused = "reused"
    vervangen = "vervangen"


#: Eén definitie, voor de hele api: een jurist bevestigde dit element (ook `edited`: een aanpassing ís een oordeel).
#: `frontend/lib/annotatie.ts` draagt dezelfde waarden; `tests/test_lifecycle_drift.py` bewaakt dat.
BEOORDEELD = frozenset({Lifecycle.human_approved.value, Lifecycle.edited.value, Lifecycle.published.value})
#: Geen open werk meer aan dit element: bevestigd, of verworpen.
AFGEHANDELD = BEOORDEELD | {Lifecycle.rejected.value}
#: Wat alleen na een heropening nog wijzigt. Bewust zonder `edited`: een klasse wijzigen en er een toelichting bij
#: typen is één doorlopende handeling (`slotVan` in de werkplek).
VERGRENDELD = AFGEHANDELD - {Lifecycle.edited.value}
#: Niet meer actueel, wel bewaard: een nieuwe ronde van Lex (`run.modus == "opnieuw"`) maakte dit voorstel niet meer
#: (`annotatie_v2_store.batch`). Het telt nergens mee als actueel – weergave, inventaris, zoeken, werkvoorraad,
#: projectie – maar de rij, de herkomst en de audit blijven, en de weergave en de inventaris noemen het apart.
NIET_ACTUEEL = frozenset({Lifecycle.vervangen.value})


def is_vervangen(element: dict) -> bool:
    """Is dit element door een nieuwe ronde van Lex vervangen (`NIET_ACTUEEL`)?"""
    return element.get("lifecycle") in NIET_ACTUEEL


class LaagStatus(str, Enum):
    in_review = "in_review"
    geaccordeerd = "geaccordeerd"
    gepromoveerd = "gepromoveerd"


class Doel(BaseModel):
    bron_iri: str = ""
    bwb_id: str = ""
    artikel: str = ""
    lid: str = ""


class Anker(BaseModel):
    bron_iri: str
    start: int = Field(ge=0)
    eind: int = Field(gt=0)
    tekst: str
    bron_hash: str


#: De klasse die zegt wat zij afleidt (`Element.afleidt`); dezelfde naam als `jas_klassen.AFLEIDINGSREGEL`.
AFLEIDINGSREGEL = "Afleidingsregel"


class Element(BaseModel):
    # Extra velden (aandacht, review_uitleg, geproduceerd_door, …) reizen mee; eigenaar en lifecycle zet de
    # server zelf.
    model_config = ConfigDict(extra="allow")
    id: str = Field(default="", max_length=64)
    klasse: str
    tekst: str
    toelichting: str = ""
    ankers: list[Anker] = Field(min_length=1, max_length=100)
    # Herkomstspoor per element (ADR-001). Expliciet in plaats van via `extra`, zodat het
    # contract zegt dat het meereist en tot in de opslag en de export bewaard blijft.
    trace: dict = Field(default_factory=dict)
    # JAS-subtype binnen een samengevoegde klasse; leeg = onbepaald. Expliciet, net als `trace`.
    jas_subtype: str = Field(default="", pattern=r"^(|variabele|variabelewaarde|parameter|parameterwaarde|delegatiebevoegdheid|delegatie-invulling|verbijzondert parameter|verbijzondert variabele)$")
    # Wat een Afleidingsregel afleidt (de uitvoer, "aantal termijnen"); leeg = nog niet benoemd. Alleen bij die klasse
    # (`jas_klassen.afleidt_past`). Een afleidingsregel binnen een andere met dezelfde uitvoer is een dubbeling; met een
    # andere uitvoer mag zij (skill afleidingsregels.md, *Eén regel per uitvoer*; besluit gebruiker 18 dec 2026).
    afleidt: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _afleidt_bij_de_klasse(self):
        # Een voorstel dat een uitvoer meegeeft bij een andere klasse, verliest haar stil: de klasse beslist. Een
        # jurist die het expliciet probeert, krijgt bij de beslissing een 422 (`_herzien_afleidt`).
        # Het contract laadt ook los (graph-qa `tests/runs/test_contract_drift.py`), dus geen import van `jas_klassen`;
        # `test_afleidt_kent_een_klasse` houdt deze naam gelijk aan `jas_klassen.AFLEIDINGSREGEL`.
        self.afleidt = self.afleidt.strip() if self.klasse == AFLEIDINGSREGEL else ""
        return self


class Dekking(BaseModel):
    voltooid: bool = False
    bereik: list[str] = Field(default_factory=list)
    parent_context: bool = False
    # Wat de keten per bronnode wel en niet kon bekijken (ADR-001): de twaalf
    # detectiedimensies en de ongedekte zinsdelen met offsets – `{bron_iri: {dimensies, ongedekt}}`.
    # Geen recall; een meting van de detectoren. Expliciet in het model, anders valt hij stil weg.
    structureel: dict = Field(default_factory=dict)
    # Procesdekking (A): per kandidaatstatus het aantal; UNHANDLED is altijd 0.
    proces: dict = Field(default_factory=dict)


class KandidaatBeslissing(BaseModel):
    """Eén regel uit het beslisregister van de agent (validatieplan V4): per kandidaat de uitkomst,
    óók als die "niets" was. Een meting; het verandert niets aan de lagen of de elementen."""

    kandidaat_id: str = Field(max_length=64)
    label: str = Field(default="", max_length=16)
    bron_iri: str
    start: int = Field(ge=0)
    eind: int = Field(gt=0)
    mogelijke_klassen: list[str] = Field(default_factory=list, max_length=20)
    vervallen: list[str] = Field(default_factory=list, max_length=20)
    bewijs: list[str] = Field(default_factory=list, max_length=50)
    detectoren: list[str] = Field(default_factory=list, max_length=20)
    opties: list[list[int]] = Field(default_factory=list, max_length=20)   # spanopties als [start, eind]
    bewijs_fingerprint: str = Field(default="", max_length=64)
    # Additieve diagnostiek vóór fusie; oude batches missen dit veld. Geen RDF-projectie
    # of beslisinput. De batch-audit bewaart ook bijdragen van afgewezen kandidaten.
    detectiebijdragen: list[dict] = Field(default_factory=list, max_length=100)
    status: Literal["ACCEPTED", "REJECTED", "UNCERTAIN", "HUMAN_REVIEW", "UNHANDLED"]
    door: str = Field(default="", max_length=20)
    klasse: str = ""
    reden: str = Field(default="", max_length=200)
    classifier_reden: str = Field(default="", max_length=200)


class RelatieVoorstel(BaseModel):
    """Een relatie die de keten voorstelt (ADR-011, proefvlag `RELATIE_VOORSTELLEN` in graph-qa). Een eindpunt wijst de
    agent aan met de ankers van zijn voorstel, nooit met een element-id: de api zet die na het opslaan van de elementen
    om naar het element in de batch met precies die ankers (`annotatie_v2_store.batch`). Aan de kant naar mag in plaats
    daarvan een hele bepaling staan (`naar_bron`, M-1-1): de verwijzing die de keten in de tekst vond."""
    van_ankers: list[Anker] = Field(min_length=1, max_length=100)
    naar_ankers: list[Anker] = Field(default_factory=list, max_length=100)
    naar_bron: str | None = Field(default=None, max_length=512)
    type: str = Field(min_length=1, max_length=32)
    volgorde: int | None = Field(default=None, ge=1, le=99)
    # Herkomst per relatie: regel, versie, de voorstel-id's van de keten en wat de regel zag (UD-pad e.d.).
    spoor: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _een_naar(self) -> "RelatieVoorstel":
        if bool(self.naar_ankers) == bool(self.naar_bron):
            raise ValueError("aan de kant naar precies één: ankers of een bron")
        if self.naar_bron and not re.fullmatch(r"urn:bwb:BWBR\d+(?::\S+)?", self.naar_bron):
            raise ValueError("naar_bron is een bron-IRI uit de graaf (urn:bwb:BWBR…)")
        return self


class Batch(BaseModel):
    batch_id: str = Field(min_length=1, max_length=128)
    doel: Doel
    snapshot_id: str
    verwachte_revisies: dict[str, int] = Field(default_factory=dict)
    elementen: list[Element] = Field(default_factory=list, max_length=5000)
    dekking: Dekking = Field(default_factory=Dekking)
    run: dict = Field(default_factory=dict)
    beslissingen: list[KandidaatBeslissing] = Field(default_factory=list, max_length=5000)
    relaties: list[RelatieVoorstel] = Field(default_factory=list, max_length=5000)


class Beslissing(BaseModel):
    # `grens`: kies een van de grensopties die de keten voorstelde (`wijziging: {"optie": i}`); de
    # server rekent het anker zelf uit de bron. Een onbekend veld is een fout, geen stille 200 (Termijnen e2e, 20 nov
    # 2026: `klasse` naast `wijziging` wijzigde niets).
    model_config = ConfigDict(extra="forbid")

    type: Literal["approve", "reject", "heropen", "comment", "edit", "grens"]
    verwachte_revisies: dict[str, int]
    snapshot_id: str
    wijziging: dict = Field(default_factory=dict)
    comment: str = ""
    review_reason: str | None = None


class Laagbesluit(BaseModel):
    """Eén besluit in een bulk. Een bewerking blijft hier binnen de laag: ankers en tekst wijzigen kan de eigenaar
    verplaatsen, en dat hoort bij de losse route met de revisies van beide lagen."""

    model_config = ConfigDict(extra="forbid")

    element_id: str = Field(min_length=1, max_length=64)
    type: Literal["approve", "reject", "heropen", "comment", "edit"]
    wijziging: dict = Field(default_factory=dict)
    comment: str = ""
    review_reason: str | None = None

    @model_validator(mode="after")
    def _binnen_de_laag(self):
        if set(self.wijziging) - {"klasse", "toelichting", "jas_subtype"}:
            raise ValueError("In een bulk wijzig je alleen klasse, subtype en toelichting.")
        return self


class Laagbesluiten(BaseModel):
    """Besluiten op één laag, in één transactie en één revisie: alles of niets."""

    verwachte_revisie: int = Field(ge=0)
    snapshot_id: str
    besluiten: list[Laagbesluit] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _uniek(self):
        ids = [b.element_id for b in self.besluiten]
        if len(ids) != len(set(ids)):
            raise ValueError("Elk element hoogstens één keer per bulk.")
        return self


class Zoekvraag(BaseModel):
    bron_iri: str = ""
    bwb_id: str = ""
    klasse: str = ""
    jas_klassen: list[str] = Field(default_factory=list)
    tekst: str = ""
    lifecycle: list[str] = Field(default_factory=list)
    laagstatus: list[str] = Field(default_factory=list)
    tekstveld: Literal["citaat", "toelichting", "beide"] = "beide"
    match: Literal["exact", "bevat"] = "bevat"
    scope: Literal["node", "subtree"] = "subtree"
    inclusief_verouderd: bool = False
    # Herkomst en review (spoor B PR 9). Alle optioneel; een lege lijst filtert niet.
    herkomst: list[Literal["agent", "mens"]] = Field(default_factory=list)
    aandacht: list[Literal["groen", "geel"]] = Field(default_factory=list)
    subtype: list[Literal["variabele", "variabelewaarde", "parameter", "parameterwaarde",
                          "delegatiebevoegdheid", "delegatie-invulling",
                          "verbijzondert parameter", "verbijzondert variabele"]] = Field(default_factory=list)
    beslist_door: list[Literal["regel", "model", "specificiteit", "terugval"]] = Field(default_factory=list)
    # None = geen filter; True = alleen met twijfel in het spoor; False = alleen zonder.
    met_twijfel: bool | None = None
    bronversie: str = ""
    limit: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    cursor: str = Field(default="", max_length=2048)

    @field_validator("lifecycle", mode="before")
    @classmethod
    def _legacy_lifecycle(cls, value):
        return [value] if isinstance(value, str) and value else ([] if value == "" else value)

    @model_validator(mode="after")
    def _filters(self):
        from .validation import GELDIGE_JAS_KLASSEN
        if self.klasse:
            self.jas_klassen = list(dict.fromkeys([*self.jas_klassen, self.klasse]))
        if set(self.jas_klassen) - GELDIGE_JAS_KLASSEN:
            raise ValueError("Onbekende JAS-klasse.")
        if set(self.lifecycle) - {x.value for x in Lifecycle}:
            raise ValueError("Onbekende lifecycle.")
        if set(self.laagstatus) - {x.value for x in LaagStatus}:
            raise ValueError("Onbekende laagstatus.")
        return self


# --- relaties tussen markeringen (ADR-011) ------------------------------------------------------------------------

class Eindpunt(BaseModel):
    """Een kant van een relatie: een markering (element), een impliciete partij, of een hele bepaling (bron, M-1-1). Een
    element mag in een andere laag liggen dan de relatie. Een bron is een bron-IRI uit de graaf (`urn:bwb:BWBR…`), ook
    als niemand haar annoteerde; welke typen dat mogen, zegt de catalogus (`eindpunt_bron`)."""
    soort: Literal["element", "impliciet", "bron"]
    id: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def _vorm(self) -> "Eindpunt":
        if self.soort == "bron":
            if not re.fullmatch(r"urn:bwb:BWBR\d+(?::\S+)?", self.id):
                raise ValueError("een bron is een bron-IRI uit de graaf (urn:bwb:BWBR…)")
        elif len(self.id) > 64:
            raise ValueError("een element- of partij-id is hoogstens 64 tekens")
        return self


class RelatieInvoer(BaseModel):
    """Een relatie die de jurist legt. `verwachte_revisies` gaat over de laag van de drager (per bron-IRI of laag-id, zoals bij
    elementen); het type en de klassen toetst de api tegen de catalogus (`jas_relaties`)."""
    van: Eindpunt
    naar: Eindpunt
    type: str = Field(min_length=1, max_length=32)
    volgorde: int | None = Field(default=None, ge=1, le=99)
    toelichting: str = Field(default="", max_length=2000)
    verwachte_revisies: dict[str, int] = Field(default_factory=dict)


class Relatiebesluit(BaseModel):
    relatie_id: str = Field(min_length=1, max_length=64)
    type: Literal["approve", "reject", "heropen", "comment"]
    comment: str = Field(default="", max_length=2000)


class Relatiebesluiten(BaseModel):
    """Besluiten over de relaties van één laag (de laag van de drager), in één transactie en één revisie: alles of niets."""

    verwachte_revisie: int = Field(ge=0)
    besluiten: list[Relatiebesluit] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _uniek(self):
        ids = [b.relatie_id for b in self.besluiten]
        if len(ids) != len(set(ids)):
            raise ValueError("Elke relatie hoogstens één keer per bulk.")
        return self


class RelatieBeslissing(BaseModel):
    """Een oordeel over een relatie. `approve` legt ook de stand van beide eindpunten opnieuw vast: wie een veranderde
    relatie goedkeurt, zag hoe ze nu is."""
    type: Literal["approve", "reject", "heropen", "comment"]
    comment: str = Field(default="", max_length=2000)
    verwachte_revisies: dict[str, int] = Field(default_factory=dict)


class ImplicietInvoer(BaseModel):
    """Een partij die de tekst niet noemt (ADR-011). Alleen een rechtssubject, alleen door de jurist, met een
    toelichting waaruit ze volgt. Geen markering: geen ankers, geen tekst, geen dekking."""
    doel: Doel
    snapshot_id: str
    klasse: Literal["Rechtssubject"] = "Rechtssubject"
    label: str = Field(min_length=1, max_length=200)
    toelichting: str = Field(min_length=1, max_length=2000)
    vindplaats: str = Field(default="", max_length=500)
    zelfde_als: str = Field(default="", max_length=64)
    verwachte_revisies: dict[str, int] = Field(default_factory=dict)
