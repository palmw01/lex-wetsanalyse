"""Het waardebereik van een begrip: de soorten waarde, hoe een waarde in tekst gelezen wordt en of ze in een waardebereik
past.

Eén plek voor de begrippen (het contract, de kaart, de migratie) en de afleidingsregels (de voorbeeldtabel, de poort,
het rekenen). De soorten volgen het boek *Wetsanalyse* (h.4, klasse 7 tot en met 10: een getal of datum, tekst, een
enumeratiewaarde en een booleaanse waarde) en de handleiding (§3.5 a: de soort van een begrip, zoals percentage, bedrag,
getal of datum; §3.6.2 b: een voorbeeldreeks met getal, datum of waar/niet waar). Een booleaanse waarde is **waar of
onwaar** (besluit gebruiker 18 dec 2026), niet ja of nee.

Deze module leest alleen; ze rekent niet. Ze importeert niets uit de rest van de api, zodat zowel `begrip_contracts` als
`regel_*` haar kunnen gebruiken.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

#: De soorten waarde. `waar_onwaar` is de booleaanse waarde (boek klasse 7/8); `getal` een getal met decimalen zonder
#: geldeenheid (handleiding §3.5 a; een factor 0,75); `aantal` een geheel getal; `tijdstip` een datum met een tijd (boek
#: h.7: het tijdstip waarop een bericht toegankelijk is); `opsomming` een enumeratiewaarde.
WaardeSoort = Literal["waar_onwaar", "datum", "tijdstip", "bedrag", "getal", "aantal", "percentage", "duur", "tekst",
                      "opsomming"]
SOORTEN: tuple[str, ...] = ("waar_onwaar", "datum", "tijdstip", "bedrag", "getal", "aantal", "percentage", "duur",
                            "tekst", "opsomming")

#: Soorten die een getal zijn.
NUMERIEK: frozenset[str] = frozenset({"bedrag", "getal", "aantal", "percentage"})
#: Soorten met een ordening: daar horen een minimum en een maximum bij. Bij een duur is een grens een getal in de eenheid
#: van het waardebereik ("ten minste zes en ten hoogste twaalf weken": eenheid weken, van 6 tot en met 12).
GEORDEND: frozenset[str] = NUMERIEK | {"datum", "tijdstip", "duur"}
#: Soorten met decimalen (een aantal is geheel).
MET_DECIMALEN: frozenset[str] = frozenset({"bedrag", "getal", "percentage"})
#: Soorten met een eenheid (euro, dagen, maanden, kilometer).
MET_EENHEID: frozenset[str] = NUMERIEK | {"duur"}

#: Hoe een soort in een zin heet ("… is een bedrag").
SOORTNAAM: dict[str, str] = {
    "waar_onwaar": "waarde waar of onwaar", "datum": "datum", "tijdstip": "tijdstip", "bedrag": "bedrag",
    "getal": "getal", "aantal": "geheel aantal", "percentage": "percentage van 0 tot en met 100", "duur": "duur",
    "tekst": "tekst", "opsomming": "keuze uit een lijst",
}

#: De twee waarden van een waar/onwaar-begrip, zoals ze bewaard en getoond worden.
WAAR, ONWAAR = "waar", "onwaar"
_WAAR = {"waar", "ja", "true"}
_ONWAAR = {"onwaar", "nee", "false", "niet waar"}

#: Een waarde die ontbreekt. Ze past in elk bereik: een voorbeeldreeks toetst er met opzet mee of de regels compleet
#: zijn (boek stap 4a, tabel 3.4).
ONBEKEND = frozenset({"onbekend", "leeg", "n.v.t.", "nvt", "niet van toepassing", "-"})

_DATUM = re.compile(r"^(?:(\d{1,2})-(\d{1,2})-(\d{4})|(\d{4})-(\d{1,2})-(\d{1,2}))$")
_TIJD = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")
# 1.234.567,89 of 1234567,89 (een punt met precies drie cijfers erachter is een duizendtal), of 1234.5 (een decimale punt).
_GETAL = re.compile(r"^(-?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?$|^(-?)(\d+)\.(\d+)$")
_DUUR = re.compile(r"^(.+?)\s*([a-z]+)?$", re.I)
_PROCENT = re.compile(r"^\s*(\d{1,3}(?:[.,]\d+)?)\s*%?\s*$")


def is_onbekend(tekst: str) -> bool:
    return (tekst or "").strip().casefold() in ONBEKEND


def waar_onwaar(tekst: str) -> bool | None:
    """True bij waar (ook "ja"), False bij onwaar (ook "nee"), None als het geen van beide is."""
    t = " ".join((tekst or "").split()).casefold()
    return True if t in _WAAR else False if t in _ONWAAR else None


def toon_waar_onwaar(waarde: bool) -> str:
    return WAAR if waarde else ONWAAR


def procent(tekst: str) -> float | None:
    """Een percentage als getal ("12,5%", "12.5", "100"), of None als het geen percentage is."""
    m = _PROCENT.match(tekst or "")
    return float(m.group(1).replace(",", ".")) if m else None


def getal(tekst: str) -> tuple[Decimal, int] | None:
    """(waarde, aantal decimalen) van een getal in tekst ("€ 1.234,50", "-12", "0,75", "12,5%"), of None."""
    w = re.sub(r"^\s*(?:€|eur(?:o)?\b)\s*", "", (tekst or "").strip(), flags=re.I).strip()
    w = w.removesuffix("%").strip()
    if w.casefold() == "nihil":
        return Decimal(0), 0     # "ten minste op nihil gesteld" (boek h.6, art. 43 Zvw): de vaste waarde 0
    if not (m := _GETAL.match(w)):
        return None
    if m.group(2) is not None:
        teken, heel, frac = m.group(1), m.group(2).replace(".", ""), m.group(3) or ""
    else:
        teken, heel, frac = m.group(4), m.group(5), m.group(6)
    return Decimal(f"{teken}{heel}.{frac or '0'}"), len(frac)


def datum(tekst: str) -> date | None:
    """Een datum als DD-MM-JJJJ of JJJJ-MM-DD, of None."""
    if not (m := _DATUM.match((tekst or "").strip())):
        return None
    d, mnd, j = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(6), m.group(5), m.group(4))
    try:
        return date(int(j), int(mnd), int(d))
    except ValueError:
        return None


def tijdstip(tekst: str) -> datetime | None:
    """Een datum met een tijd: "JJJJ-MM-DDTHH:MM", "JJJJ-MM-DD HH:MM" of "DD-MM-JJJJ HH:MM", seconden optioneel."""
    delen = re.split(r"[T\s]+", (tekst or "").strip(), maxsplit=1)
    if len(delen) != 2 or not (d := datum(delen[0])) or not (m := _TIJD.match(delen[1])):
        return None
    try:
        return datetime(d.year, d.month, d.day, int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
    except ValueError:
        return None


#: Enkelvoud en meervoud van een tijdseenheid, voor het vergelijken van een duur met de eenheid van zijn bereik.
_MEERVOUD = {"dagen": "dag", "werkdagen": "werkdag", "kalenderdagen": "kalenderdag", "weken": "week",
             "maanden": "maand", "jaren": "jaar", "uren": "uur", "minuten": "minuut", "kalenderjaren": "kalenderjaar"}


def _eenheid_gelijk(a: str, b: str) -> bool:
    """Dezelfde eenheid, in enkelvoud of meervoud ("week"/"weken", "dag"/"dagen", "jaar"/"jaren")."""
    def enkel(x: str) -> str:
        x = x.strip().casefold()
        return _MEERVOUD.get(x, x)
    return enkel(a) == enkel(b)


def duur(tekst: str) -> tuple[Decimal, str] | None:
    """(aantal, eenheid) van een duur ("6 weken", "6", "1,5 jaar"); de eenheid is leeg als ze er niet staat."""
    if not (m := _DUUR.match((tekst or "").strip())) or (g := getal(m.group(1))) is None:
        return None
    return g[0], (m.group(2) or "")


def lees(tekst: str, soort: str) -> Any:
    """De waarde van `tekst` als `soort`: een Decimal, date, datetime of bool. None als ze niet in de soort past of de
    soort niet zo te lezen is (tekst, opsomming). Een duur leest als het aantal, zonder de eenheid."""
    if soort in NUMERIEK:
        g = getal(tekst)
        if g is None or (soort == "aantal" and g[1]) or (soort == "percentage" and not 0 <= g[0] <= 100):
            return None
        return g[0]
    if soort == "datum":
        return datum(tekst)
    if soort == "tijdstip":
        return tijdstip(tekst)
    if soort == "waar_onwaar":
        return waar_onwaar(tekst)
    if soort == "duur":
        d = duur(tekst)
        return None if d is None or d[0] < 0 else d[0]
    return None


def _alleen_waar_onwaar(waarden: list[str]) -> bool:
    return bool(waarden) and {w.strip().casefold() for w in waarden} <= {WAAR, ONWAAR, "ja", "nee"}


def grens_fout(wb: dict) -> str | None:
    """Wat er niet klopt aan een waardebereik, of None. Het contract (`begrip_contracts.Waardebereik`) en de migratie
    (`omgezet`) gebruiken dit allebei: de soort bestaat, een opsomming noemt haar waarden (en is niet alleen waar en
    onwaar), decimalen, eenheid en grenzen horen bij de soort, een grens is een waarde van de soort, en het minimum ligt
    niet boven het maximum."""
    soort = wb.get("soort")
    if soort not in SOORTEN:
        return f"onbekende soort waarde: {soort!r}"
    waarden = wb.get("waarden") or []
    if soort == "opsomming" and not waarden:
        return "een opsomming noemt haar toegestane waarden"
    if soort != "opsomming" and waarden:
        return "toegestane waarden horen alleen bij een opsomming"
    if soort == "opsomming" and _alleen_waar_onwaar(waarden):
        return "een opsomming van alleen waar en onwaar is de soort ‘waar of onwaar’"
    if wb.get("decimalen") is not None and soort not in MET_DECIMALEN:
        return "decimalen horen alleen bij een bedrag, een getal of een percentage"
    if (wb.get("eenheid") or "").strip() and soort not in MET_EENHEID:
        return "een eenheid hoort alleen bij een bedrag, een getal, een aantal, een percentage of een duur"
    grenzen: dict[str, Any] = {}
    for naam in ("minimum", "maximum"):
        v = (wb.get(naam) or "").strip()
        if not v:
            continue
        if soort not in GEORDEND:
            return f"een {naam} hoort alleen bij een getal, een bedrag, een aantal, een percentage, een datum, een tijdstip of een duur"
        if (x := lees(v, soort)) is None:
            return f"het {naam} ‘{v}’ is geen {SOORTNAAM[soort]}"
        grenzen[naam] = x
    if len(grenzen) == 2 and grenzen["minimum"] > grenzen["maximum"]:
        return "het minimum ligt boven het maximum"
    return None


def past_in(waarde: str, wb: dict) -> bool | None:
    """Past een waarde in een waardebereik? `None` als het niet te zeggen is: een lege of onbekende waarde, tekst, of een
    duur in een andere eenheid dan die van het waardebereik. Toetst de vorm, de decimalen, de grenzen en de toegestane
    waarden."""
    w = (waarde or "").strip()
    soort = wb.get("soort")
    if not w or is_onbekend(w) or soort == "tekst" or soort not in SOORTEN:
        return None
    if soort == "duur" and (d := duur(w)) and d[1] and (wb.get("eenheid") or "") \
            and not _eenheid_gelijk(d[1], wb["eenheid"]):
        return None     # "2 maanden" tegen een bereik in weken: dat rekent `regel_rekenen`, de vorm zegt het niet
    if soort == "opsomming":
        return w.casefold() in {x.casefold() for x in wb.get("waarden") or []}
    x = lees(w, soort)
    if x is None:
        return False
    if soort in MET_DECIMALEN and wb.get("decimalen") is not None:
        g = getal(w)
        if g is not None and g[1] > wb["decimalen"]:
            return False
    if soort not in GEORDEND:
        return True
    lo = lees(wb.get("minimum") or "", soort)
    hi = lees(wb.get("maximum") or "", soort)
    return not ((lo is not None and x < lo) or (hi is not None and x > hi))


def omgezet(wb: Any) -> Any:
    """Een bewaard waardebereik in de vorm van nu, voor de migratie bij de start (`db._waardebereik_omzetten`).

    - `ja_nee` heet `waar_onwaar` (besluit gebruiker 18 dec 2026);
    - een opsomming van alleen ja/nee of waar/onwaar wordt `waar_onwaar`;
    - wat niet bij de soort past (een eenheid bij waar/onwaar, decimalen bij een aantal, een grens die geen waarde van
      de soort is, een minimum boven het maximum) valt weg, zodat het contract het begrip weer leest;
    - een waardebereik dat zo niet te redden is (een onbekende soort, een opsomming zonder waarden) wordt None.

    Geeft precies hetzelfde object terug als er niets verandert (de aanroeper schrijft dan niet)."""
    if not isinstance(wb, dict) or not wb.get("soort"):
        return wb
    nieuw = dict(wb)
    if nieuw["soort"] == "ja_nee":
        nieuw["soort"] = "waar_onwaar"
    soort = nieuw["soort"]
    if soort not in SOORTEN:
        return None
    if soort == "opsomming" and _alleen_waar_onwaar(nieuw.get("waarden") or []):
        nieuw["soort"] = soort = "waar_onwaar"
    if soort != "opsomming" and nieuw.get("waarden"):
        nieuw["waarden"] = []
    if nieuw.get("decimalen") is not None and soort not in MET_DECIMALEN:
        nieuw["decimalen"] = None
    if (nieuw.get("eenheid") or "").strip() and soort not in MET_EENHEID:
        nieuw["eenheid"] = ""
    for naam in ("minimum", "maximum"):
        v = (nieuw.get(naam) or "").strip()
        if v and (soort not in GEORDEND or lees(v, soort) is None):
            nieuw[naam] = ""
    if grens_fout(nieuw) == "het minimum ligt boven het maximum":
        nieuw["minimum"] = nieuw["maximum"] = ""
    if grens_fout(nieuw):
        return None
    return wb if nieuw == wb else nieuw
