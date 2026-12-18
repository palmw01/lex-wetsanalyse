"""Wirecontract voor de voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6).

Lex stelt per uitvoer zonder regel een regel voor: de uitvoer, de soort, de markeringen en een concept in contract v2
(bijlage A, `RegelInhoud`). Het voorstel is geen regel. *Regel maken* door de jurist (`…/overnemen`) maakt hem, langs
dezelfde weg als `POST …/regels`, en vult het concept als inhoud; *Niet nu* (`…/afwijzen`) legt het kaartje weg tot een
volgende ronde iets anders voorstelt.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Soort = Literal["rekenregel", "beslisregel", "specialisatie"]
Status = Literal["open", "niet_nu", "overgenomen"]

_ID = r"^[A-Za-z0-9_.:-]{1,64}$"
#: Zo groot mag het concept als JSON zijn: ruim boven twintig gevallen met veertig termen.
MAX_CONCEPT_TEKENS = 64_000


class InvoerBegrip(BaseModel):
    """Een invoerbegrip uit het regelskelet: het kaartje noemt het, ook als de gevallen het nog niet gebruiken."""
    begrip_id: str = Field(pattern=_ID)
    naam: str = Field(default="", max_length=200)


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

    @field_validator("element_ids")
    @classmethod
    def _ids(cls, v: list[str]) -> list[str]:
        import re
        if any(not re.match(_ID, i) for i in v):
            raise ValueError("een element-id heeft een ongeldige vorm")
        return list(dict.fromkeys(v))

    @field_validator("ontbreekt", "signalen")
    @classmethod
    def _regels(cls, v: list[str]) -> list[str]:
        return [x[:300] for x in v if x.strip()]

    @model_validator(mode="after")
    def _concept(self) -> "VoorstelInvoer":
        if len(json.dumps(self.concept, ensure_ascii=False)) > MAX_CONCEPT_TEKENS:
            raise ValueError("het concept is te groot")
        if self.concept.get("soort", self.soort) != self.soort:
            raise ValueError("de soort van het concept wijkt af van de soort van het voorstel")
        if self.concept.get("uitvoer_begrip_id", self.uitvoer_begrip_id) != self.uitvoer_begrip_id:
            raise ValueError("de uitvoer van het concept wijkt af van de uitvoer van het voorstel")
        return self


class Overname(BaseModel):
    """*Regel maken* op een kaartje: wat de jurist anders wil dan het voorstel. Alleen wat hij meestuurt telt."""
    naam: str | None = Field(default=None, max_length=200)
    soort: Soort | None = None
    element_ids: list[str] | None = Field(default=None, max_length=100)


class Afwijzing(BaseModel):
    """*Niet nu*: het kaartje gaat weg; een reden mag, hoeft niet."""
    reden: str = Field(default="", max_length=1000)
