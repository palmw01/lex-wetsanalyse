"""De feiten in een voorbeeld van Lex naast de bron leggen – deterministisch, zonder model.

Een concreet voorbeeld noemt feiten: een termijn ("één maand na dagtekening"), een artikel en lid. Die zijn soms fout
(Termijnen, 16 dec 2026: een betalingstermijn van één maand bij een gewone aanslag, en "artikel 9, derde lid" bij een
termijn uit een ander lid). Het model wijst daarom per voorbeeld de fragmenten aan waarop de feiten rusten; deze toets
legt elke genoemde termijn en elke artikelverwijzing naast de letterlijke tekst van die bepalingen.

Wat de toets zegt is een gele vlag met de reden erbij, geen oordeel: een termijn kan ook een feit van het geval zijn
("betaalt drie maanden later"). Wat hij niet kan zien: een termijn die wel in de bepaling staat maar bij een ander
geval hoort. Daarvoor dient het anker – de jurist ziet op welke bepaling het voorbeeld rust.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from bronmodel.taal import rangnummers
from bronmodel.wetsverwijzingen import Namen

from .model import Bron

#: Telt mee in de promptversie van de voorbeelden: de toets bepaalt de uitkomst mee. 2: artikel en lid uit de IRI.
VERSIE = "2"

_TELWOORD = {"een": 1, "één": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6, "zeven": 7, "acht": 8,
             "negen": 9, "tien": 10, "elf": 11, "twaalf": 12, "dertien": 13, "veertien": 14, "vijftien": 15,
             "zestien": 16, "achttien": 18, "twintig": 20, "dertig": 30, "veertig": 40, "vijftig": 50, "zestig": 60,
             "negentig": 90, "honderd": 100}
_EENHEID = {"werkdag": "werkdag", "werkdagen": "werkdag", "dag": "dag", "dagen": "dag", "week": "week",
            "weken": "week", "maand": "maand", "maanden": "maand", "kalendermaand": "maand",
            "kalendermaanden": "maand", "jaar": "jaar", "jaren": "jaar", "kalenderjaar": "jaar",
            "kalenderjaren": "jaar"}
_TERMIJN = re.compile(
    rf"(?<![\w.,])(?P<n>\d+|{'|'.join(sorted(_TELWOORD, key=len, reverse=True))})\s+"
    rf"(?P<e>{'|'.join(sorted(_EENHEID, key=len, reverse=True))})(?!\w)", re.IGNORECASE)
_EENHEID_TEKST = {"werkdag": ("werkdag", "werkdagen"), "dag": ("dag", "dagen"), "week": ("week", "weken"),
                  "maand": ("maand", "maanden"), "jaar": ("jaar", "jaar")}
_GETAL_TEKST = {v: k for k, v in _TELWOORD.items() if k != "een"}

_RANG = rangnummers(20)
_RANG_ALT = "|".join(_RANG)
_WET = r"[A-Z][A-Za-z]{1,6}\b(?:\s+\d{4})?|[A-Z]\w*wet\b(?:\s+\d{4})?"
# "artikel 9, derde lid, Invorderingswet 1990", "art. 9 lid 1 IW 1990", "het eerste lid van artikel 9".
_VERWIJZING = re.compile(
    rf"(?:(?i:(?P<rang1>{_RANG_ALT}))\s+(?i:lid)\s+(?i:van)\s+)?(?<![\w])(?i:artikel|art\.?)\s*(?P<art>\d+[a-z]{{0,3}})"
    rf"(?:\s*,?\s*(?:(?i:lid)\s+(?P<lid>\d+[a-z]?)|(?i:(?P<rang2>{_RANG_ALT}))\s+(?i:lid)))?"
    rf"(?:\s*,?\s*(?:(?i:onderdeel)\s+\w+\s*,?\s*)?(?P<wet>{_WET}))?")


@dataclass(frozen=True)
class Termijn:
    getal: int
    eenheid: str

    def __str__(self) -> str:
        enk, mv = _EENHEID_TEKST[self.eenheid]
        return f"{_GETAL_TEKST.get(self.getal, str(self.getal))} {enk if self.getal == 1 else mv}"


@dataclass(frozen=True)
class Verwijzing:
    artikel: str
    lid: str = ""
    wet: str = ""

    def __str__(self) -> str:
        return f"art. {self.artikel}" + (f" lid {self.lid}" if self.lid else "") + (f" {self.wet}" if self.wet else "")


@dataclass
class Bevinding:
    """De codes (hun tekst staat in `kaartacties.TEKST`) en één zin met de bijzonderheden voor de motivatie."""

    codes: list[str] = field(default_factory=list)
    uitleg: list[str] = field(default_factory=list)


def termijnen(tekst: str) -> list[Termijn]:
    uit = []
    for m in _TERMIJN.finditer(tekst):
        n = m.group("n").lower()
        uit.append(Termijn(int(n) if n.isdigit() else _TELWOORD[n], _EENHEID[m.group("e").lower()]))
    return list(dict.fromkeys(uit))


def verwijzingen(tekst: str) -> list[Verwijzing]:
    uit = []
    for m in _VERWIJZING.finditer(tekst):
        rang = (m.group("rang1") or m.group("rang2") or "").lower()
        lid = m.group("lid") or (str(_RANG[rang]) if rang else "")
        uit.append(Verwijzing(m.group("art").lower(), lid.lower(), (m.group("wet") or "").strip()))
    return list(dict.fromkeys(uit))




def plek(b: Bron) -> tuple[str, str, str] | None:
    """(regeling, artikel, lid) van een bepaling: uit de bron-IRI (`urn:bwb:BWBR…:artikel:9:lid:5`), anders uit het
    label. Het label heeft op acceptatie de vorm "Artikel 9 · Lid 5 – Invorderingswet 1990" (meting 16 dec 2026:
    een labelparser alleen zag art. 9 lid 5 als ongelezen)."""
    delen = b.bron_iri.split(":")
    if delen[:2] == ["urn", "bwb"] and len(delen) > 2 and re.fullmatch(r"BWB[RV]\d+", delen[2]):
        paren = dict(zip(delen[3::2], delen[4::2], strict=False))
        if paren.get("artikel"):
            return delen[2], paren["artikel"].lower(), paren.get("lid", "").lower()
    label = re.sub(r"\s*[·–-]\s*", " ", b.label)
    if v := verwijzingen(label):
        return b.regeling, v[0].artikel, v[0].lid
    return None


def _zelfde_wet(v: Verwijzing, regeling: str, namen: Namen) -> bool:
    """Alleen als de naam een regeling aanwijst die anders is dan die van de bron, is het een andere wet."""
    if not v.wet or not regeling:
        return True
    bwb = namen.bwb(v.wet) or namen.bwb(re.sub(r"\s+\d{4}$", "", v.wet))
    return bwb is None or bwb == regeling


def _past(v: Verwijzing, b: Bron, namen: Namen) -> bool:
    p = plek(b)
    return p is not None and p[1] == v.artikel and (not v.lid or p[2] == v.lid) and _zelfde_wet(v, p[0], namen)


def _staat_in(t: Termijn, tekst: str) -> bool:
    return t in termijnen(tekst)


def _label(b: Bron) -> str:
    return b.label or b.bron_iri


def toets(tekst: str, ankers: Iterable[Bron], gelezen: Iterable[Bron], namen: Namen | None = None) -> Bevinding:
    """`ankers`: de bepalingen waarop het voorbeeld rust (de gekozen fragmenten); `gelezen`: alle bepalingen die Lex
    las. Een artikel dat het voorbeeld noemt en dat Lex las, telt als anker."""
    namen = namen or Namen()
    ankers, gelezen = list(dict.fromkeys(ankers)), list(dict.fromkeys(gelezen))
    uit = Bevinding()
    for v in verwijzingen(tekst):
        passend = [b for b in gelezen if _past(v, b, namen)]
        if passend:
            ankers += [b for b in passend if b not in ankers]
        else:
            uit.codes.append("VERWIJZING_NIET_GELEZEN")
            uit.uitleg.append(f"{v} lag niet voor Lex.")
    for t in termijnen(tekst):
        if any(_staat_in(t, b.tekst) for b in ankers):
            continue
        elders = [b for b in gelezen if _staat_in(t, b.tekst)]
        if ankers and elders:
            uit.codes.append("TERMIJN_ANDERE_BEPALING")
            uit.uitleg.append(f"\"{t}\" staat niet in {', '.join(_label(b) for b in ankers[:2])}, wel in "
                              f"{', '.join(_label(b) for b in elders[:2])}.")
        elif ankers:
            uit.codes.append("TERMIJN_NIET_IN_BRON")
            uit.uitleg.append(f"\"{t}\" staat niet in {', '.join(_label(b) for b in ankers[:2])} en ook niet in de "
                              "andere gelezen bepalingen.")
        elif elders:
            uit.codes.append("TERMIJN_ZONDER_BRON")
            uit.uitleg.append(f"\"{t}\" staat in {', '.join(_label(b) for b in elders[:2])}; het voorbeeld zegt niet "
                              "of die bepaling het geval regelt.")
        else:
            uit.codes.append("TERMIJN_NIET_IN_BRON")
            uit.uitleg.append(f"\"{t}\" staat in geen van de gelezen bepalingen.")
    uit.codes = list(dict.fromkeys(uit.codes))
    return uit
