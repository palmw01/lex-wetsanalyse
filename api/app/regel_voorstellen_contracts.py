"""Wirecontract voor de voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6).

Lex stelt per uitvoer zonder regel een regel voor: de uitvoer, de soort, de markeringen en een concept in contract v2
(bijlage A, `RegelInhoud`). Het voorstel is geen regel. *Regel maken* door de jurist (`…/overnemen`) maakt hem, langs
dezelfde weg als `POST …/regels`, en vult het concept als inhoud; *Niet nu* (`…/afwijzen`) legt het kaartje weg tot een
volgende ronde iets anders voorstelt.

Het kaartje zegt iets (hoofdsessie 18 dec 2026): `bron` (welke bepaling, letterlijk citaat), `uitvoer_vraag` (de naam die
Lex voorstelt voor het begrip dat de regel bepaalt, zolang dat begrip er niet is) en `grondslag` (waarom dit een regel is,
in gewone taal). Code toetst wat het model formuleert: de uitvoer en elk ontbrekend begrip is een korte naam, nooit een
wetszin (`korte_naam`), en een operator ("na", "vermeerderd met") ontbreekt nooit als begrip.
"""
from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .jas_operatoren import WOORD_VAN_LABEL, herken as herken_operator
from .waardebereik import WaardeSoort

Soort = Literal["rekenregel", "beslisregel", "specialisatie"]
#: `vervallen`: een nieuwe inventaris verving het kaartje (een oud kaartje zonder `bron`); niemand besliste erover.
Status = Literal["open", "niet_nu", "overgenomen", "vervallen"]

#: Zo lang mag een naam op het kaartje zijn: een begripsnaam, geen zin (contract kaartjes, 18 dec 2026).
MAX_WOORDEN = 8
#: Een naam die hierop eindigt, is een zin of een stuk wettekst.
_LEESTEKENS = ".,;:!?…"
#: Zo lang is het citaat op het kaartje; langer wordt afgekapt op een woordgrens, met "…".
MAX_CITAAT = 600


def korte_naam_fout(naam: str) -> str | None:
    """Waarom dit geen korte naam is (meer dan acht woorden, of eindigt op een leesteken), of None."""
    t = " ".join((naam or "").split())
    if not t:
        return "een naam is verplicht"
    if len(t.split()) > MAX_WOORDEN:
        return f"“{t[:80]}” is meer dan {MAX_WOORDEN} woorden: geef de naam van een begrip, geen zin uit de wet"
    if t[-1] in _LEESTEKENS:
        return f"“{t[:80]}” eindigt op een leesteken: geef de naam van een begrip, geen zin uit de wet"
    return None


def korte_naam(naam: str) -> str:
    """De naam, getrimd; een ValueError (dus een 422) als het geen korte naam is."""
    if (fout := korte_naam_fout(naam)):
        raise ValueError(fout)
    return " ".join(naam.split())


_LIDWOORD = re.compile(r"^(de|het|een|één)\s+")
_AANHALING = str.maketrans("", "", "“”\"'‘’")


def vergelijkvorm(naam: str) -> str:
    """Een naam zoals het kaartje hem ontdubbelt: kleine letters, zonder aanhalingstekens, één/een gelijk, zonder
    lidwoord vooraan en zonder rol tussen haakjes achteraan ("termijn (invoer)")."""
    t = " ".join((naam or "").translate(_AANHALING).casefold().split())
    t = re.sub(r"\s*\([^)]*\)$", "", t).replace("één", "een")
    return _LIDWOORD.sub("", t).strip()


def is_operatornaam(naam: str) -> bool:
    """Of de naam een operator is ("na", "termijn na", "vermeerderd met", "waardebereik van termijn na"): die rekent de
    regel zelf, het is geen begrip dat ontbreekt."""
    t = re.sub(r"^waardebereik van\s+", "", vergelijkvorm(naam))
    return bool(herken_operator(t)) or t in WOORD_VAN_LABEL


def citaat(tekst: str) -> str:
    """Het citaat op het kaartje: letterlijk, hoogstens `MAX_CITAAT` tekens, afgekapt op een woordgrens met "…"."""
    t = " ".join((tekst or "").split())
    if len(t) <= MAX_CITAAT:
        return t
    kort = t[:MAX_CITAAT - 1]
    if " " in kort:
        kort = kort[:kort.rindex(" ")]
    return kort.rstrip(" ,;:") + "…"

_ID = r"^[A-Za-z0-9_.:-]{1,64}$"
#: Zo groot mag het concept als JSON zijn: ruim boven twintig gevallen met veertig termen.
MAX_CONCEPT_TEKENS = 64_000


class InvoerBegrip(BaseModel):
    """Een invoerbegrip uit het regelskelet: het kaartje noemt het, ook als de gevallen het nog niet gebruiken."""
    begrip_id: str = Field(pattern=_ID)
    naam: str = Field(default="", max_length=200)


class Bron(BaseModel):
    """De bepaling waar het kaartje op rust: het element, het label ("Invorderingswet 1990, art. 9 lid 5") en de
    letterlijke dragertekst. Code vult het, het model niet."""
    element_id: str = Field(pattern=_ID)
    label: str = Field(default="", max_length=300)
    citaat: str = Field(default="", max_length=20_000)

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("citaat")
    @classmethod
    def _citaat(cls, v: str) -> str:
        return citaat(v)


class UitvoerVraag(BaseModel):
    """Er is nog geen begrip voor de uitvoer: de naam die Lex ervoor voorstelt, met de soort van het waardebereik als
    die vaststaat, en waarom. De jurist neemt hem over of past hem aan (`…/uitvoerbegrip`)."""
    naam: str = Field(min_length=1, max_length=200)
    soort: WaardeSoort | None = None
    waarom: str = Field(default="", max_length=500)

    @field_validator("naam")
    @classmethod
    def _naam(cls, v: str) -> str:
        return korte_naam(v)


class VoorstelInvoer(BaseModel):
    """Wat Lex vastlegt (`POST …/regels/voorstellen`), alleen met het agent-token. Code bepaalt alles, zonder model
    (`tools/graph-qa/agent/regels_kern.py`, `voorstel`)."""
    sleutel: str = Field(min_length=1, max_length=200)
    uitvoer: str = Field(min_length=1, max_length=200)
    uitvoer_begrip_id: str = Field(default="", pattern=r"^[A-Za-z0-9_.:-]{0,64}$")
    soort: Soort
    waarom: str = Field(default="", max_length=500)
    element_ids: list[str] = Field(default_factory=list, max_length=100)
    concept: dict[str, Any] = Field(default_factory=dict)
    invoer: list[InvoerBegrip] = Field(default_factory=list, max_length=40)
    ontbreekt: list[str] = Field(default_factory=list, max_length=40)
    signalen: list[str] = Field(default_factory=list, max_length=40)
    run_id: str = Field(default="", max_length=64)
    # Het kaartje dat iets zegt (18 dec 2026). Optioneel: een voorstel van vóór die dag heeft ze niet.
    bron: Bron | None = None
    uitvoer_vraag: UitvoerVraag | None = None
    #: Waarom dit een regel is, in gewone taal ("lid 5 noemt een termijn na de dagtekening: een datum berekenen").
    #: `waarom` blijft, voor de audit.
    grondslag: str = Field(default="", max_length=500)

    @field_validator("grondslag")
    @classmethod
    def _grondslag(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("element_ids")
    @classmethod
    def _ids(cls, v: list[str]) -> list[str]:
        import re
        if any(not re.match(_ID, i) for i in v):
            raise ValueError("een element-id heeft een ongeldige vorm")
        return list(dict.fromkeys(v))

    @field_validator("signalen")
    @classmethod
    def _regels(cls, v: list[str]) -> list[str]:
        return [x[:300] for x in v if x.strip()]

    @field_validator("ontbreekt")
    @classmethod
    def _ontbreekt(cls, v: list[str]) -> list[str]:
        """De namen van de begrippen die nog ontbreken: elk een korte naam (anders 422), één keer per vergelijkvorm,
        zonder operatoren."""
        uit: dict[str, str] = {}
        for x in v:
            if not x.strip():
                continue
            naam = korte_naam(x)
            if not is_operatornaam(naam):
                uit.setdefault(vergelijkvorm(naam), naam)
        return list(uit.values())

    @model_validator(mode="after")
    def _concept(self) -> "VoorstelInvoer":
        if len(json.dumps(self.concept, ensure_ascii=False)) > MAX_CONCEPT_TEKENS:
            raise ValueError("het concept is te groot")
        if self.concept.get("soort", self.soort) != self.soort:
            raise ValueError("de soort van het concept wijkt af van de soort van het voorstel")
        if self.concept.get("uitvoer_begrip_id", self.uitvoer_begrip_id) != self.uitvoer_begrip_id:
            raise ValueError("de uitvoer van het concept wijkt af van de uitvoer van het voorstel")
        # De uitvoer is een begripsnaam, nooit de wetszin; zonder naam het label van de bepaling (dat mag lang zijn).
        self.uitvoer = " ".join(self.uitvoer.split())
        if not (self.bron and self.uitvoer == self.bron.label):
            self.uitvoer = korte_naam(self.uitvoer)
        if self.uitvoer_vraag is not None and self.uitvoer_begrip_id:
            raise ValueError("een uitvoervraag alleen als er nog geen uitvoerbegrip is")
        return self


class Overname(BaseModel):
    """*Regel maken* op een kaartje: wat de jurist anders wil dan het voorstel. Alleen wat hij meestuurt telt."""
    naam: str | None = Field(default=None, max_length=200)
    soort: Soort | None = None
    element_ids: list[str] | None = Field(default=None, max_length=100)


class Afwijzing(BaseModel):
    """*Niet nu*: het kaartje gaat weg; een reden mag, hoeft niet."""
    reden: str = Field(default="", max_length=1000)


class UitvoerBegripInvoer(BaseModel):
    """*Begrip maken* op een kaartje: de naam voor het begrip van de uitvoer (die van Lex, of aangepast) en de soort van
    het waardebereik als de jurist die weet. De api maakt het begrip op de passage van `bron`."""
    naam: str = Field(min_length=1, max_length=200)
    soort: WaardeSoort | None = None

    @field_validator("naam")
    @classmethod
    def _naam(cls, v: str) -> str:
        return korte_naam(v)
