"""De interpretatiebron: een bron buiten de wettekst die de betekenis van een begrip of een afleidingsregel mede
bepaalt (G6, M02 §3.5.4). Eén type voor beide (ADR-021 §4: een regel heeft dezelfde blokken als een begrip)."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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
