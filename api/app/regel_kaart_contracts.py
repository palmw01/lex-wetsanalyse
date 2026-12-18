"""Wirecontract voor *Lex werkt een regel uit* (ADR-021 bijlage B, PR 7): kaartruns en kaartvoorstellen bij een regel.

Een kaartrun is één actie van Lex op één regel; wat hij oplevert zijn voorstellen per blok. Een voorstel wijzigt niets:
pas `VoorstelOvername` door de jurist raakt de regel, langs het schrijfpad van `regel_store`. Het patroon is dat van de
voorstellen bij een begrip (`begrip_voorstel_contracts`), zonder wat alleen bij een begrip hoort (definities,
fragmenten, betekenisverschil).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .begrip_contracts import GeciteerdeBron
from .regel_contracts import Geval, VoorbeeldWaarde, voorbeeldwaarde

Actie = Literal["regel", "uitleg", "toelichting", "interpretatie", "voorbeelden"]
Blok = Literal["gevallen", "uitleg", "toelichting", "interpretatie", "voorbeelden"]

#: Het blok dat een actie voorstelt (bijlage B, *Acties en blokken*).
BLOK: dict[str, str] = {"regel": "gevallen", "uitleg": "uitleg", "toelichting": "toelichting",
                        "interpretatie": "interpretatie", "voorbeelden": "voorbeelden"}
#: De blokken die bij overnemen het veld vervangen; ze rusten op hun `basis`. De andere voegen toe.
VERVANGT = {"gevallen", "uitleg", "toelichting"}
#: De acties die op gevallen rusten: zonder een term in een uitkomst of voorwaarde 409 `geen_regel`, tenzij ze op een
#: open voorstel `gevallen` rusten (`op_voorstel_id`).
OP_REGEL = {"uitleg", "toelichting", "voorbeelden"}
#: Alle acties gebruiken het model (budgetpoort; verbruik op `regelkaart-<run>`).
MODEL_ACTIES = set(BLOK)


class KaartRunStart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actie: Actie
    # Rust op een open voorstel `gevallen` van deze regel in plaats van op de bewaarde gevallen (*Werk de regel uit* in
    # één beurt). Het voorstel wacht tot dat voorstel is overgenomen, en veroudert als de jurist het afwijst of anders
    # overneemt.
    op_voorstel_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _op_voorstel(self) -> "KaartRunStart":
        if self.op_voorstel_id and self.actie not in OP_REGEL:
            raise ValueError("op_voorstel_id hoort bij uitleg, toelichting en voorbeelden")
        return self


class VoorbeeldVoorstel(BaseModel):
    """Eén rij van de voorbeeldtabel zoals Lex haar voorstelt: de waarden, de verwachte uitvoer en een toelichting.
    Het oordeel zet de jurist; overnemen voegt de rij toe met oordeel `open`."""
    model_config = ConfigDict(extra="forbid")

    waarden: list[VoorbeeldWaarde] = Field(min_length=1, max_length=40)
    uitvoer: str = Field(min_length=1, max_length=200)
    toelichting: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _vorm(self) -> "VoorbeeldVoorstel":
        self.uitvoer = voorbeeldwaarde(self.uitvoer)
        if not self.uitvoer:
            raise ValueError("een voorbeeld noemt de verwachte uitvoer")
        if len({w.begrip_id for w in self.waarden}) != len(self.waarden):
            raise ValueError("een voorbeeld geeft per invoerbegrip één waarde")
        self.toelichting = " ".join(self.toelichting.split())
        return self


#: Welk veld van `VoorstelInvoer` bij welk blok hoort.
_VELD = {"gevallen": "gevallen", "uitleg": "tekst", "toelichting": "tekst", "interpretatie": "interpretatiebron",
         "voorbeelden": "voorbeeld"}


class VoorstelInvoer(BaseModel):
    """Eén voorstel van graph-qa: precies het veld dat bij het blok hoort (`gevallen`, `tekst` bij uitleg en
    toelichting, `interpretatiebron`, `voorbeeld`)."""
    model_config = ConfigDict(extra="forbid")

    blok: Blok
    gevallen: list[Geval] | None = Field(default=None, min_length=1, max_length=20)
    tekst: str = Field(default="", max_length=4000)
    interpretatiebron: GeciteerdeBron | None = None
    voorbeeld: VoorbeeldVoorstel | None = None
    motivatie: str = Field(default="", max_length=2000)
    aandacht: Literal["groen", "geel"] = "geel"
    aandachtspunten: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _vorm(self) -> "VoorstelInvoer":
        self.tekst = self.tekst.strip()
        gevuld = {"gevallen": self.gevallen is not None, "tekst": bool(self.tekst),
                  "interpretatiebron": self.interpretatiebron is not None, "voorbeeld": self.voorbeeld is not None}
        hoort = _VELD[self.blok]
        if not gevuld[hoort]:
            raise ValueError(f"een voorstel voor {self.blok} draagt {hoort}")
        vreemd = sorted(k for k, v in gevuld.items() if v and k != hoort)
        if vreemd:
            raise ValueError(f"een voorstel voor {self.blok} draagt alleen {hoort}, niet {', '.join(vreemd)}")
        return self


class KaartUitkomst(BaseModel):
    invoer_id: str = Field(min_length=1, max_length=32)
    voorstellen: list[VoorstelInvoer] = Field(default_factory=list, max_length=20)
    # Waarom er niets (of minder) is, in de woorden van Lex; de api zet erachter wat zijn eigen toets liet wegvallen.
    melding: str = Field(default="", max_length=2000)
    model: str = Field(default="", max_length=128)
    promptversie: str = Field(default="", max_length=32)
    tokens: int = Field(default=0, ge=0)
    meting: dict = Field(default_factory=dict)


class KaartMislukt(BaseModel):
    reden: str = Field(default="", max_length=2000)


class VoorstelOvername(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verwachte_revisie: int = Field(ge=1)
    # Alleen bij uitleg en toelichting: de tekst in de woorden van de jurist. Dan is het voorstel `aangepast`.
    aanpassing: str | None = Field(default=None, max_length=8000)
    # Bij een verouderd voorstel: de jurist zag de stand van nu naast het voorstel en kiest bewust. Zonder: 409
    # `voorstel_verouderd` – nooit stil overschrijven.
    nu_gezien: bool = False


class VoorstelAfwijzing(BaseModel):
    reden: str = Field(default="", max_length=2000)
