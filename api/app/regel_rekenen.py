"""De beperkte evaluator (G16 stap 2, besluit V5; ADR-021 §5): rekent de uitvoer van een voorbeeld mee waar dat kan, en
zegt waar het niet kan.

Puur: geen database, geen graaf, geen model. De invoer is de inhoud van een regel (termen: begrip, woord, waarde), het
voorbeeld (een waarde per invoerbegrip) en de begrippen die de regel noemt (naam, waardebereik, alternatieve termen).

**De evaluator voorspelt, de jurist oordeelt.** Niets wordt opgeslagen of verandert een oordeel. Wat niet te rekenen
is, krijgt `kan: false` met een reden, nooit een gok.

- **Termen als uitdrukking.** Een reeks termen is een uitdrukking: operanden (een begrip met zijn waarde uit het
  voorbeeld, of een waarde) met daartussen woorden uit het register (`jas_operatoren.WOORDEN`). Een operatorbegrip (een
  begrip waarvan de naam of een alternatieve term een taalpatroon van `jas_operatoren.OPERATOREN` is) rekent als zijn
  operator. Maal en gedeeld door gaan voor plus, min en na; een vergelijking staat hooguit één keer, tussen twee kanten.
- **Onbekend.** De waarde `onbekend` is geldig. Een bewerking met onbekend is onbekend; een voorwaarde is driewaardig:
  `alle` is onwaar zodra één deel onwaar is, `een_van` waar zodra één deel waar is, en anders onbekend. Een geval dat
  onbekend geldt, maakt de uitvoer onbekend.
- **De gevallen** in de volgorde van de regel (zonder voorrang): het eerste geval waarvan de voorwaarden gelden. Bij een
  beslisregel of specialisatie zonder uitkomst is de uitvoer ja als een geval geldt en nee als geen geval geldt. Een
  geval zonder voorwaarden geldt altijd: staat het niet als laatste, of zijn er meer, dan rekent de evaluator met het
  eerste en komen de gevallen erna nooit aan de beurt. Gevallen sluiten elkaar uit; de poort houdt dat tegen
  (`regel_store`, `gevallen_zonder_voorwaarden` en `anders_niet_laatst`).
- **De vorm van de termen** (`termfouten`): een voorwaarde noemt een begrip, tussen twee waarden staat precies één
  woord, en een uitdrukking begint en eindigt met een waarde. Een poortreden bij een concept, een weigering bij een
  voorstel van Lex.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import cast

from . import jas_operatoren, waardebereik
from .regel_contracts import ONBEKEND
from .regeltekst import is_operator

#: eenheid van een duur → (dagen, maanden) per stuk; `None`: vraagt een kalender, rekent de evaluator niet. Een duur
#: hoort bij een **familie**: dagen en weken (vaste dagen) of maanden en jaren (de kalender). Binnen een familie rekent
#: de evaluator om; tussen families niet, want een maand heeft geen vast aantal dagen.
EENHEDEN = {"dag": (1, 0), "dagen": (1, 0), "werkdag": None, "werkdagen": None, "week": (7, 0), "weken": (7, 0),
            "maand": (0, 1), "maanden": (0, 1), "jaar": (0, 12), "jaren": (0, 12)}
#: Enkelvoud → meervoud van de eenheden die de evaluator rekent; een uitkomst noemt de eenheid zoals bij het aantal hoort.
_MEERVOUD = {"dag": "dagen", "week": "weken", "maand": "maanden", "jaar": "jaren"}
_ENKELVOUD = {m: e for e, m in _MEERVOUD.items()}
#: De precisie van een voorspelde uitvoer als het waardebereik van de uitvoer geen decimalen noemt (ADR-021 §5): vier
#: decimalen, half naar boven. Met decimalen in het waardebereik rondt de evaluator daarop af.
PRECISIE = 4
NUMERIEK = ("bedrag", "aantal", "percentage", "getal")
VERGELIJKING = ("groter_dan", "ten_minste", "kleiner_dan", "ten_hoogste", "gelijk", "ongelijk")
#: De bewerkingen die het eerst gaan (binnen één kant van een vergelijking).
VOOR = ("product", "quotient")
WAAR, ONWAAR = "WAAR", "ONWAAR"
#: Wat een voorbeeld als uitvoer noemt als geen geval van de regel van toepassing is.
GEEN_GEVAL = "geen geval van toepassing"
#: De soorten waarin de evaluator een waarde leest; een opsomming en tekst lezen als tekst.
GELEZEN = ("waar_onwaar", "datum", "tijdstip", "duur", "bedrag", "aantal", "percentage", "getal")
ALS_TEKST = ("opsomming", "tekst")
_TEKEN = {"som": "+", "verschil": "−", "product": "×", "quotient": "÷", "groter_dan": ">", "ten_minste": "≥",
          "kleiner_dan": "<", "ten_hoogste": "≤", "gelijk": "=", "ongelijk": "≠", "termijn_na": "na"}


class NietTeRekenen(Exception):
    pass


@dataclass(frozen=True)
class Waarde:
    soort: str            # getal | bedrag | aantal | percentage | datum | tijdstip | duur | waar_onwaar | tekst | onbekend
    waarde: object = None

    @property
    def onbekend(self) -> bool:
        return self.soort == "onbekend"


ONB = Waarde("onbekend")


def _normaal(tekst: str) -> str:
    return " ".join((tekst or "").casefold().split())


def _naam(begrippen: dict, bid: str) -> str:
    return (begrippen.get(bid) or {}).get("naam") or bid[:8]


# ---------------------------------------------------------------------------------------------------------------------
# Waarden lezen en tonen


def _duur(tekst: str, naam: str, eenheid: str = "") -> Waarde | None:
    """Een duur ("6 weken"); zonder eenheid krijgt ze `eenheid` (die van het waardebereik), anders is het geen duur."""
    d = waardebereik.duur(tekst)
    if d is None or not (e := (d[1] or eenheid).strip().casefold()):
        return None
    if e not in EENHEDEN:
        raise NietTeRekenen(f"de eenheid ‘{e}’ van {naam} rekent Lex niet")
    if EENHEDEN[e] is None:
        raise NietTeRekenen(f"een duur in {e} rekent Lex niet (dat vraagt een kalender)")
    if d[0] != d[0].to_integral():
        raise NietTeRekenen(f"een duur met een deel van een {_ENKELVOUD.get(e, e)} ({tekst.strip()}) rekent Lex niet")
    return Waarde("duur", (int(d[0]), e))


def _getal(w: str, soort: str | None) -> Waarde | None:
    g = waardebereik.getal(w)
    if g is None:
        return None
    return Waarde(soort if soort in NUMERIEK else ("percentage" if w.endswith("%") else "getal"), g[0])


def lees(tekst: str, soort: str | None = None, naam: str = "de waarde", eenheid: str = "") -> Waarde:
    """Een waarde uit tekst, volgens de soort van het waardebereik als die er is, anders naar haar vorm. De vormen zijn
    die van `waardebereik` (één lezer voor de poort, de voorbeeldtabel en de evaluator): een onbekende waarde
    (`onbekend`, `n.v.t.`), waar of onwaar (ook ja/nee), DD-MM-JJJJ of JJJJ-MM-DD, een tijdstip met of zonder `T`, een
    duur (zonder eenheid de `eenheid` van het waardebereik) en een getal. Een opsomming en tekst lezen als tekst."""
    w = (tekst or "").strip()
    if waardebereik.is_onbekend(w):
        return ONB
    if soort in ALS_TEKST:
        return Waarde("tekst", _normaal(w))
    if soort in (None, "waar_onwaar") and (j := waardebereik.waar_onwaar(w)) is not None:
        return Waarde("waar_onwaar", j)
    if soort in (None, "datum") and (d := waardebereik.datum(w)) is not None:
        return Waarde("datum", d)
    if soort in (None, "tijdstip") and (ts := waardebereik.tijdstip(w)) is not None:
        return Waarde("tijdstip", ts)
    if soort in (None, "duur") and (du := _duur(w, naam, eenheid if soort == "duur" else "")) is not None:
        return du
    if soort in (None, *NUMERIEK) and (g := _getal(w, soort)) is not None:
        return g
    if soort in GELEZEN:
        raise NietTeRekenen(f"‘{w}’ van {naam} past niet in zijn waardebereik ({soort})")
    return Waarde("tekst", _normaal(w))


def afgerond(w: Waarde, decimalen: int | None = None) -> Waarde:
    """Een getal afgerond op `decimalen` (die van het waardebereik), anders op `PRECISIE`; half naar boven."""
    if w.soort not in NUMERIEK or not isinstance(w.waarde, Decimal):
        return w
    stap = Decimal(1).scaleb(-(PRECISIE if decimalen is None else decimalen))
    return Waarde(w.soort, w.waarde.quantize(stap, rounding=ROUND_HALF_UP))


def toon(w: Waarde) -> str:
    if w.onbekend:
        return ONBEKEND
    if w.soort == "waar_onwaar":
        return WAAR if w.waarde else ONWAAR
    if w.soort == "datum":
        return w.waarde.isoformat()  # type: ignore[union-attr]
    if w.soort == "tijdstip":
        return w.waarde.isoformat(timespec="minutes")  # type: ignore[union-attr]
    if w.soort == "duur":
        n, eenheid = w.waarde  # type: ignore[misc]
        return f"{n} {eenheid}"
    if w.soort in NUMERIEK:
        d: Decimal = w.waarde  # type: ignore[assignment]
        d = d.quantize(Decimal(1)) if d == d.to_integral() else (
            d.quantize(Decimal("0.01")) if w.soort == "bedrag" and -d.as_tuple().exponent <= 2 else d.normalize())
        tekst = f"{d:,f}".replace(",", "_").replace(".", ",").replace("_", ".")
        return ("€ " if w.soort == "bedrag" else "") + tekst + ("%" if w.soort == "percentage" else "")
    return str(w.waarde)


# ---------------------------------------------------------------------------------------------------------------------
# Bewerkingen


def _getallen(a: Waarde, b: Waarde) -> str:
    if a.soort not in NUMERIEK or b.soort not in NUMERIEK:
        raise NietTeRekenen(f"{toon(a)} en {toon(b)} zijn geen getallen")
    if a.soort == b.soort or b.soort == "getal":
        return a.soort
    if a.soort == "getal":
        return b.soort
    raise NietTeRekenen(f"{toon(a)} en {toon(b)} zijn getallen van een andere soort")


def _termijn(dag: date, duur: tuple[int, str], teken: int = 1) -> date:
    n, eenheid = duur
    dagen, maanden = EENHEDEN[eenheid]  # type: ignore[misc]
    try:
        if maanden:
            totaal = dag.month - 1 + teken * n * maanden
            jaar, maand = dag.year + totaal // 12, totaal % 12 + 1
            if not date.min.year <= jaar <= date.max.year:
                raise OverflowError
            if dag.day > calendar.monthrange(jaar, maand)[1]:
                raise NietTeRekenen(f"{n} {eenheid} vanaf {dag.isoformat()} valt op een dag die in die maand niet "
                                    "bestaat; Lex kort de termijn niet zelf in")
            return date(jaar, maand, dag.day)
        return dag + teken * timedelta(days=n * dagen)
    except (OverflowError, ValueError):
        raise NietTeRekenen("de datum valt buiten wat Lex kan rekenen") from None


def _familie(w: Waarde) -> tuple[str, int]:
    """(familie, aantal in de kleinste eenheid van die familie) van een duur: ("dagen", n) of ("maanden", n)."""
    n, eenheid = cast(tuple[int, str], w.waarde)
    dagen, maanden = cast(tuple[int, int], EENHEDEN[eenheid])
    return ("maanden", n * maanden) if maanden else ("dagen", n * dagen)


def _twee_duren(a: Waarde, b: Waarde, wat: str) -> tuple[str, int, int]:
    """Twee duren in dezelfde familie, omgerekend naar haar kleinste eenheid (weken naar dagen, jaren naar maanden):
    (familie, x, y). Een duur in dagen en een in maanden gaan niet samen: een maand heeft geen vast aantal dagen."""
    (fa, x), (fb, y) = _familie(a), _familie(b)
    if fa != fb:
        raise NietTeRekenen(f"{toon(a)} en {toon(b)} zijn niet te {wat}: een maand of jaar heeft geen vast aantal "
                            "dagen")
    return fa, x, y


def _eenheid(n: int, enkel: str) -> str:
    return enkel if abs(n) == 1 else _MEERVOUD[enkel]


def _duur_som(a: Waarde, b: Waarde, teken: int) -> Waarde:
    """Duur plus of min duur: in dezelfde eenheid blijft de eenheid, anders in dagen of in maanden."""
    na, ea = cast(tuple[int, str], a.waarde)
    nb, eb = cast(tuple[int, str], b.waarde)
    familie, x, y = _twee_duren(a, b, "optellen" if teken > 0 else "aftrekken")
    enkel: str = _ENKELVOUD.get(ea, ea)
    if enkel == _ENKELVOUD.get(eb, eb):
        n = na + teken * nb
    else:
        n, enkel = x + teken * y, "dag" if familie == "dagen" else "maand"
    return Waarde("duur", (n, _eenheid(n, enkel)))


def _verhouding(bewerking: str, a: Waarde, b: Waarde) -> Waarde:
    """Maal en gedeeld door (ADR-021 bijlage A). Een percentage rekent als deel van honderd.

    - Een bedrag maal of gedeeld door een aantal, percentage of getal is een bedrag; een bedrag maal een bedrag en iets
      gedeeld door een bedrag (behalve een bedrag) zijn dat niet.
    - Gedeeld door iets van dezelfde soort is een **getal**, een verhouding: € 50 ÷ € 200 = 0,25; 3 ÷ 4 aantallen =
      0,75; 10% ÷ 50% = 0,2.
    - Een percentage maal een percentage is een percentage van een percentage: 10% × 50% = 5%.
    - Verder: dezelfde soort blijft, een mix is een getal (21% × 12 = 2,52)."""
    _getallen(Waarde("getal") if a.soort in ("aantal", "percentage") else a,
              Waarde("getal") if b.soort in ("aantal", "percentage") else b)
    x = a.waarde / 100 if a.soort == "percentage" else a.waarde  # type: ignore[operator]
    y = b.waarde / 100 if b.soort == "percentage" else b.waarde  # type: ignore[operator]
    if bewerking == "quotient":
        if not y:
            raise NietTeRekenen("delen door nul")
        if b.soort == "bedrag" and a.soort != "bedrag":
            raise NietTeRekenen(f"{toon(a)} gedeeld door een bedrag ({toon(b)}) is geen waarde die Lex kent")
        if a.soort == b.soort:
            return Waarde("getal", x / y)  # type: ignore[operator]
    elif a.soort == b.soort == "bedrag":
        raise NietTeRekenen(f"een bedrag maal een bedrag ({toon(a)} × {toon(b)}) is geen bedrag")
    uit = x * y if bewerking == "product" else x / y  # type: ignore[operator]
    if "bedrag" in (a.soort, b.soort):
        return Waarde("bedrag", uit)
    soort = a.soort if a.soort == b.soort else "getal"
    return Waarde(soort, uit * 100 if soort == "percentage" else uit)


def bewerk(bewerking: str, a: Waarde, b: Waarde) -> Waarde:
    """Eén bewerking op twee waarden. Onbekend maakt de uitkomst onbekend."""
    if a.onbekend or b.onbekend:
        return ONB
    if bewerking == "termijn_na":
        if {a.soort, b.soort} != {"datum", "duur"}:
            raise NietTeRekenen(f"‘na’ telt een duur bij een datum; {toon(a)} en {toon(b)} zijn dat niet")
        dag, duur = (a, b) if a.soort == "datum" else (b, a)
        return Waarde("datum", _termijn(dag.waarde, duur.waarde))  # type: ignore[arg-type]
    if bewerking in ("som", "verschil"):
        teken = 1 if bewerking == "som" else -1
        if a.soort == "datum" and b.soort == "duur":
            return Waarde("datum", _termijn(a.waarde, b.waarde, teken))  # type: ignore[arg-type]
        if bewerking == "som" and a.soort == "duur" and b.soort == "datum":
            return Waarde("datum", _termijn(b.waarde, a.waarde))  # type: ignore[arg-type]
        if bewerking == "verschil" and a.soort == b.soort == "datum":
            return Waarde("duur", ((a.waarde - b.waarde).days, "dagen"))  # type: ignore[operator]
        if a.soort == b.soort == "duur":
            return _duur_som(a, b, teken)
        soort = _getallen(a, b)
        return Waarde(soort, a.waarde + teken * b.waarde)  # type: ignore[operator]
    if bewerking in ("product", "quotient"):
        return _verhouding(bewerking, a, b)
    return Waarde("waar_onwaar", _vergelijk(bewerking, a, b))


def _vergelijk(bewerking: str, a: Waarde, b: Waarde) -> bool:
    if bewerking in ("gelijk", "ongelijk") and a.soort == b.soort and a.soort in ("tekst", "waar_onwaar"):
        return (a.waarde == b.waarde) == (bewerking == "gelijk")
    if a.soort == b.soort and a.soort in ("datum", "tijdstip"):
        x, y = a.waarde, b.waarde
    elif a.soort == b.soort == "duur":
        _, x, y = _twee_duren(a, b, "vergelijken")
    else:
        _getallen(a, b)
        x, y = a.waarde, b.waarde
    return {"groter_dan": x > y, "ten_minste": x >= y, "kleiner_dan": x < y, "ten_hoogste": x <= y,  # type: ignore[operator]
            "gelijk": x == y, "ongelijk": x != y}[bewerking]


# ---------------------------------------------------------------------------------------------------------------------
# Termen


def _bewerking_van(t: dict, begrippen: dict) -> str | None:
    """De bewerking van een woord, of van een operatorbegrip; None voor een operand."""
    if t.get("soort") == "woord":
        return (jas_operatoren.WOORDEN.get(t.get("woord") or "") or {}).get("bewerking")
    if t.get("soort") == "begrip":
        b = begrippen.get(t.get("begrip_id", "")) or {}
        code = jas_operatoren.herken(b.get("naam", ""), *(b.get("alternatieve_termen") or []))
        return jas_operatoren.OPERATOREN[code]["bewerking"] if code else None
    return None


#: (soort, eenheid) van een waardebereik, om een waarde in te lezen; None: lees naar de vorm.
Lezing = tuple[str, str] | None


def lezing(wb: dict | None) -> Lezing:
    """Hoe een waarde van dit waardebereik gelezen wordt: (soort, eenheid), of None zonder bruikbare soort."""
    soort = (wb or {}).get("soort")
    return (soort, (wb or {}).get("eenheid") or "") if soort in GELEZEN or soort in ALS_TEKST else None


def _lees_met(tekst: str, met: Lezing, naam: str = "de waarde") -> Waarde:
    return lees(tekst, met[0], naam, met[1]) if met else lees(tekst, naam=naam)


def _lezing_van(termen: list[dict], begrippen: dict) -> Lezing:
    """De lezing van een kant die één begrip is: daarmee leest een vaste waarde aan de andere kant (*tarief* gelijk aan
    "ja" is bij een opsomming tekst, bij waar/onwaar WAAR)."""
    if len(termen) == 1 and termen[0].get("soort") == "begrip" and _bewerking_van(termen[0], begrippen) is None:
        return lezing((begrippen.get(termen[0].get("begrip_id", "")) or {}).get("waardebereik"))
    return None


def _operand(t: dict, voorbeeld: dict, begrippen: dict, met: Lezing = None) -> Waarde:
    if t.get("soort") == "waarde":
        return _lees_met(t.get("waarde", ""), met)
    bid = t.get("begrip_id", "")
    tekst = next((w["waarde"] for w in voorbeeld.get("waarden") or [] if w.get("begrip_id") == bid), None)
    if tekst is None:
        raise NietTeRekenen(f"het voorbeeld noemt geen waarde voor {_naam(begrippen, bid)}")
    return _lees_met(tekst, lezing((begrippen.get(bid) or {}).get("waardebereik")), _naam(begrippen, bid))


def _kant(termen: list[dict], voorbeeld: dict, begrippen: dict, stappen: list[str], met: Lezing = None) -> Waarde:
    """Eén kant: operand (bewerking operand)*, met maal en gedeeld door eerst. `met`: de lezing van een kant die één
    vaste waarde is."""
    if len(termen) != 1:
        met = None
    reeks: list[object] = []
    for t in termen:
        bewerking = _bewerking_van(t, begrippen)
        verwacht_operand = not reeks or isinstance(reeks[-1], str)
        if bewerking is None:
            if not verwacht_operand:
                raise NietTeRekenen("twee waarden staan zonder woord ertussen")
            reeks.append(_operand(t, voorbeeld, begrippen, met))
        else:
            if verwacht_operand:
                raise NietTeRekenen("een woord staat niet tussen twee waarden")
            reeks.append(bewerking)
    if not reeks or isinstance(reeks[-1], str):
        raise NietTeRekenen("de uitdrukking eindigt niet op een waarde")
    for groep in (VOOR, None):
        i = 1
        while i < len(reeks):
            op = reeks[i]
            if groep is None or op in groep:
                a, b = reeks[i - 1], reeks[i + 1]
                c = bewerk(op, a, b)  # type: ignore[arg-type]
                stappen.append(f"{toon(a)} {_TEKEN.get(op, op)} {toon(b)} = {toon(c)}")  # type: ignore[arg-type]
                reeks[i - 1:i + 2] = [c]
            else:
                i += 2
    return reeks[0]  # type: ignore[return-value]


def uitdrukking(termen: list[dict], voorbeeld: dict, begrippen: dict, stappen: list[str] | None = None,
                met: Lezing = None) -> Waarde:
    """De waarde van een reeks termen: één kant, of twee kanten met één vergelijking ertussen. `met`: de lezing van
    een uitkomst die één vaste waarde is (die van de uitvoer)."""
    stappen = [] if stappen is None else stappen
    if not termen:
        raise NietTeRekenen("de uitdrukking is leeg")
    plekken = [i for i, t in enumerate(termen) if _bewerking_van(t, begrippen) in VERGELIJKING]
    if len(plekken) > 1:
        raise NietTeRekenen("een voorwaarde vergelijkt hooguit één keer")
    if not plekken:
        return _kant(termen, voorbeeld, begrippen, stappen, met)
    i = plekken[0]
    a = _kant(termen[:i], voorbeeld, begrippen, stappen, _lezing_van(termen[i + 1:], begrippen))
    b = _kant(termen[i + 1:], voorbeeld, begrippen, stappen, _lezing_van(termen[:i], begrippen))
    op = _bewerking_van(termen[i], begrippen)
    c = bewerk(op, a, b)  # type: ignore[arg-type]
    stappen.append(f"{toon(a)} {_TEKEN[op]} {toon(b)}: {toon(c)}")  # type: ignore[index]
    return c


def _voorwaarde(v: dict, voorbeeld: dict, begrippen: dict, stappen: list[str]) -> bool | None:
    w = uitdrukking(v.get("termen") or [], voorbeeld, begrippen, stappen)
    if w.onbekend:
        return None
    if w.soort != "waar_onwaar":
        raise NietTeRekenen(f"de voorwaarde geeft {toon(w)}, geen waar of onwaar")
    return (not w.waarde) if v.get("niet") else bool(w.waarde)


def _samen(verband: str, uit: list[bool | None]) -> bool | None:
    beslist = verband == "een_van"          # een_van: waar zodra één deel waar is; alle: onwaar zodra één onwaar
    if beslist in uit:
        return beslist
    return None if None in uit else not beslist


def geldt(voorwaarden: dict | None, voorbeeld: dict, begrippen: dict, stappen: list[str] | None = None) -> bool | None:
    """Gelden de voorwaarden van een geval (driewaardig)? Zonder voorwaarden: ja."""
    stappen = [] if stappen is None else stappen
    if not voorwaarden or not voorwaarden.get("delen"):
        return True
    uit: list[bool | None] = []
    for deel in voorwaarden["delen"]:
        if "termen" in deel:
            uit.append(_voorwaarde(deel, voorbeeld, begrippen, stappen))
        else:
            uit.append(_samen(deel.get("verband", "alle"),
                              [_voorwaarde(v, voorbeeld, begrippen, stappen) for v in deel.get("voorwaarden") or []]))
    return _samen(voorwaarden.get("verband", "alle"), uit)


# ---------------------------------------------------------------------------------------------------------------------
# Een voorbeeld


def _zin(f: Exception, label: str = "") -> str:
    tekst = str(f)
    return (f"Geval {label}: " if label else "") + tekst[:1].upper() + tekst[1:] + "."


def uitvoer_bereik(inhoud: dict, begrippen: dict) -> dict:
    """Het waardebereik van de uitvoer van de regel (leeg als er geen is)."""
    return (begrippen.get(inhoud.get("uitvoer_begrip_id") or "") or {}).get("waardebereik") or {}


def _decimalen(wb: dict) -> int | None:
    d = wb.get("decimalen")
    return d if isinstance(d, int) and wb.get("soort") in waardebereik.MET_DECIMALEN else None


def waar_onwaar_uitvoer(inhoud: dict, begrippen: dict) -> bool:
    """Leidt de regel waar/onwaar af? Ja als het waardebereik van de uitvoer `waar_onwaar` is, en bij een beslisregel
    of specialisatie zonder één uitkomst (de gevallen zeggen alleen wanneer het zo is)."""
    wb = uitvoer_bereik(inhoud, begrippen)
    if wb.get("soort"):
        return wb["soort"] == "waar_onwaar"
    return inhoud.get("soort") in ("beslisregel", "specialisatie") and not any(
        g.get("uitkomst") for g in inhoud.get("gevallen") or [])


def voorspel(inhoud: dict, voorbeeld: dict, begrippen: dict) -> dict:
    """De uitvoer van één voorbeeld: `{uitvoer, kan, reden, geval, stappen}`. `uitvoer` staat in vaste vorm (WAAR/ONWAAR,
    JJJJ-MM-DD, ook `onbekend`); bij `kan: false` is hij leeg en zegt `reden` waarom. Geldt geen geval, dan is een
    waar/onwaar-uitvoer ONWAAR (ADR-021 bijlage A); een andere uitvoer heeft dan geen waarde."""
    stappen: list[str] = []
    label = ""
    waaronwaar = waar_onwaar_uitvoer(inhoud, begrippen)
    wb = uitvoer_bereik(inhoud, begrippen)
    try:
        for g in inhoud.get("gevallen") or []:
            label = g.get("label", "")
            wel = geldt(g.get("voorwaarden"), voorbeeld, begrippen, stappen)
            naam = f"Geval {label}" if label else "Het geval"
            if wel is False:
                stappen.append(f"{naam} geldt niet.")
                continue
            if wel is None:
                stappen.append(f"{naam}: onbekend of het geldt.")
                return {"uitvoer": ONBEKEND, "kan": True, "reden": "", "geval": label, "stappen": stappen}
            stappen.append(f"{naam} geldt.")
            if not g.get("uitkomst"):
                if waaronwaar:
                    return {"uitvoer": WAAR, "kan": True, "reden": "", "geval": label, "stappen": stappen}
                raise NietTeRekenen("het geval heeft nog geen uitkomst")
            w = afgerond(uitdrukking(g["uitkomst"], voorbeeld, begrippen, stappen, lezing(wb)), _decimalen(wb))
            return {"uitvoer": toon(w), "kan": True, "reden": "", "geval": label, "stappen": stappen}
        label = ""
        stappen.append("Geen geval geldt.")
        if waaronwaar:
            return {"uitvoer": ONWAAR, "kan": True, "reden": "", "geval": None, "stappen": stappen}
        return {"uitvoer": "", "kan": False, "reden": GEEN_GEVAL[:1].upper() + GEEN_GEVAL[1:] + ".", "geval": None,
                "stappen": stappen}
    except NietTeRekenen as f:
        return {"uitvoer": "", "kan": False, "reden": _zin(f, label), "geval": label or None, "stappen": stappen}
    except (ArithmeticError, ValueError):
        # Vangnet: een waarde die buiten wat Python kan rekenen valt, maakt van één voorbeeld een reden, nooit een 500.
        return {"uitvoer": "", "kan": False, "reden": _zin(NietTeRekenen("een waarde valt buiten wat Lex kan rekenen"),
                                                            label), "geval": label or None, "stappen": stappen}


def geen_geval(tekst: str) -> bool:
    """Zegt deze tekst dat geen geval van toepassing is ("Geen geval van toepassing.", hoofdletters en punt vrij)?"""
    return _normaal(tekst).rstrip(".") == GEEN_GEVAL


def wijkt_af(berekend: dict, voorbeeld: dict, wb: dict | None = None) -> str | None:
    """Een zin als de berekende uitvoer afwijkt van wat het voorbeeld voorspelt; anders None. Alleen als beide er zijn
    en vergelijkbaar zijn: dezelfde waarde in een andere schrijfwijze (10-5-2026, 2026-05-10) wijkt niet af. "Geen
    geval van toepassing" in het voorbeeld klopt als code ook geen geval vond. `wb` is het waardebereik van de uitvoer:
    beide kanten lezen erin en worden op dezelfde precisie afgerond (`afgerond`) voor ze vergeleken worden."""
    verwacht = (voorbeeld.get("uitvoer") or "").strip()
    if not verwacht:
        return None
    if not berekend.get("kan"):
        return None
    if geen_geval(verwacht):
        return f"Lex rekent {berekend['uitvoer']}; het voorbeeld voorspelt dat geen geval van toepassing is."
    try:
        met, dec = lezing(wb), _decimalen(wb or {})
        gelijk = toon(afgerond(_lees_met(verwacht, met), dec)) == toon(afgerond(_lees_met(berekend["uitvoer"], met), dec))
    except NietTeRekenen:
        gelijk = _normaal(verwacht) == _normaal(berekend["uitvoer"])
    return None if gelijk else f"Lex rekent {berekend['uitvoer']}; het voorbeeld voorspelt {verwacht}."


def voorspellingen(inhoud: dict, begrippen: dict) -> list[dict]:
    """Per voorbeeld `{nr, uitvoer, kan, reden, wijkt_af}` (ADR-021 bijlage A). Niets wordt bewaard."""
    uit, wb = [], uitvoer_bereik(inhoud, begrippen)
    for nr, v in enumerate(inhoud.get("voorbeelden") or [], start=1):
        b = voorspel(inhoud, v, begrippen)
        uit.append({"nr": nr, "uitvoer": b["uitvoer"], "kan": b["kan"], "reden": b["reden"],
                    "wijkt_af": wijkt_af(b, v, wb)})
    return uit


# ---------------------------------------------------------------------------------------------------------------------
# Soorten toetsen (ADR-021 bijlage A, besluit 18 dec 2026: een soortfout is een poortreden)

#: Een waarde per soort, om met de evaluator zelf te toetsen of een bewerking twee soorten verbindt: zo zijn de
#: rekenregels van de poort dezelfde als die van de voorspelling. Een opsomming vergelijkt als tekst.
_PROEF = {"getal": Waarde("getal", Decimal(1)), "bedrag": Waarde("bedrag", Decimal(1)),
          "aantal": Waarde("aantal", Decimal(1)), "percentage": Waarde("percentage", Decimal(1)),
          "datum": Waarde("datum", date(2000, 1, 1)), "tijdstip": Waarde("tijdstip", datetime(2000, 1, 1)),
          "duur": Waarde("duur", (1, "dagen")), "waar_onwaar": Waarde("waar_onwaar", True),
          "tekst": Waarde("tekst", "x"), "opsomming": Waarde("tekst", "x")}
_SOORTWOORD = {"getal": "een getal", "bedrag": "een bedrag", "aantal": "een aantal", "percentage": "een percentage",
               "datum": "een datum", "tijdstip": "een tijdstip", "duur": "een duur", "waar_onwaar": "waar of onwaar",
               "tekst": "tekst", "opsomming": "een keuze uit een lijst"}


def soort_van_begrip(b: dict) -> str | None:
    """De soort van het waardebereik van een begrip, of None als het er geen heeft."""
    soort = (b.get("waardebereik") or {}).get("soort")
    return soort if soort in _PROEF else None


def _soort_van_term(t: dict, begrippen: dict, met: Lezing = None) -> str | None:
    if t.get("soort") == "waarde":
        try:
            w = _lees_met(t.get("waarde", ""), met)
        except NietTeRekenen:
            return None
        return None if w.onbekend else w.soort
    return soort_van_begrip(begrippen.get(t.get("begrip_id", "")) or {})


def _naam_van_term(t: dict, begrippen: dict) -> str:
    if t.get("soort") == "waarde":
        return f"\"{t.get('waarde', '')}\""
    return _naam(begrippen, t.get("begrip_id", ""))


def _soort_kant(termen: list[dict], begrippen: dict, fouten: list[str], met: Lezing = None) -> str | None:
    """De soort van één kant, of None als ze niet te zeggen is (een operand zonder waardebereik, een vorm die niet
    klopt: dat zegt de voorspelling). Een bewerking die de evaluator weigert, is een fout. `met` zoals bij `_kant`."""
    if len(termen) != 1:
        met = None
    reeks: list[object] = []
    for t in termen:
        op = _bewerking_van(t, begrippen)
        if (op is None) == (not reeks or isinstance(reeks[-1], str)):
            reeks.append(op if op is not None else (_soort_van_term(t, begrippen, met), _naam_van_term(t, begrippen)))
        else:
            return None
    if not reeks or isinstance(reeks[-1], str):
        return None
    for groep in (VOOR, None):
        i = 1
        while i < len(reeks):
            op = reeks[i]
            if groep is None or op in groep:
                (sa, na), (sb, nb) = reeks[i - 1], reeks[i + 1]  # type: ignore[misc]
                reeks[i - 1:i + 2] = [(_soort_bewerking(op, sa, sb, na, nb, fouten), f"{na} {_TEKEN.get(op, op)} {nb}")]  # type: ignore[arg-type]
            else:
                i += 2
    return reeks[0][0]  # type: ignore[index]


def _soort_bewerking(op: str, a: str | None, b: str | None, na: str, nb: str, fouten: list[str]) -> str | None:
    if a is None or b is None:
        return None
    try:
        return bewerk(op, _PROEF[a], _PROEF[b]).soort
    except NietTeRekenen:
        fouten.append(f"{na} ({_SOORTWOORD[a]}) {_TEKEN.get(op, op)} {nb} ({_SOORTWOORD[b]}) gaat niet samen")
        return None


def soort_uitdrukking(termen: list[dict], begrippen: dict, fouten: list[str], met: Lezing = None) -> str | None:
    """De soort van een reeks termen (één kant, of twee kanten met een vergelijking: waar of onwaar). Een vaste waarde
    leest zoals de evaluator haar leest (`met`, of het begrip aan de andere kant)."""
    plekken = [i for i, t in enumerate(termen) if _bewerking_van(t, begrippen) in VERGELIJKING]
    if len(plekken) != 1:
        return _soort_kant(termen, begrippen, fouten, met) if not plekken else None
    i = plekken[0]
    a = _soort_kant(termen[:i], begrippen, fouten, _lezing_van(termen[i + 1:], begrippen))
    b = _soort_kant(termen[i + 1:], begrippen, fouten, _lezing_van(termen[:i], begrippen))
    op = _bewerking_van(termen[i], begrippen)
    return _soort_bewerking(op, a, b, " ".join(_naam_van_term(t, begrippen) for t in termen[:i]),  # type: ignore[arg-type]
                            " ".join(_naam_van_term(t, begrippen) for t in termen[i + 1:]), fouten)


def past_bij(uitkomst: str, uitvoer: str) -> bool:
    """Past een uitkomst van deze soort bij een uitvoer van die soort? Een getal past bij elk getal, tekst bij een
    opsomming."""
    return (uitkomst == uitvoer or (uitkomst in NUMERIEK and uitvoer in NUMERIEK and "getal" in (uitkomst, uitvoer))
            or (uitkomst == "tekst" and uitvoer in ("opsomming", "tekst")))


def _voorwaarden(voorwaarden: dict | None) -> list[dict]:
    uit = []
    for deel in (voorwaarden or {}).get("delen") or []:
        uit += [deel] if "termen" in deel else list(deel.get("voorwaarden") or [])
    return uit


def _vaste_waarden(termen: list[dict], begrippen: dict) -> list[tuple[dict, dict]]:
    """(waardeterm, begrip) voor een vergelijking van één begrip met één vaste waarde."""
    plekken = [i for i, t in enumerate(termen) if _bewerking_van(t, begrippen) in VERGELIJKING]
    if len(plekken) != 1 or len(termen) != 3:
        return []
    a, b = termen[0], termen[2]
    if a.get("soort") == "waarde":
        a, b = b, a
    if a.get("soort") == "begrip" and b.get("soort") == "waarde":
        return [(b, begrippen.get(a.get("begrip_id", "")) or {})]
    return []


def _waar_onwaar_vorm(tekst: str, waar: str, onwaar: str) -> str:
    j = waardebereik.waar_onwaar(tekst)
    return tekst if j is None else waar if j else onwaar


def in_vaste_vorm(inhoud: dict, begrippen: dict) -> dict:
    """Waar of onwaar in één vorm (besluit 18 dec 2026), alleen waar het waardebereik waar/onwaar is: een vaste waarde
    in een vergelijking met zo'n begrip en een uitkomst die één vaste waarde is bij zo'n uitvoer worden "waar"/"onwaar",
    een voorbeeldwaarde van zo'n begrip en de uitvoer van een voorbeeld bij een waar/onwaar-uitvoer WAAR/ONWAAR. Bij een
    opsomming blijven "ja" en "nee" gewone waarden. Wijzigt `inhoud` en geeft haar terug."""
    def wo(b: dict | None) -> bool:
        return soort_van_begrip(b or {}) == "waar_onwaar"
    uitvoer = begrippen.get(inhoud.get("uitvoer_begrip_id") or "")
    for g in inhoud.get("gevallen") or []:
        u = g.get("uitkomst") or []
        if len(u) == 1 and u[0].get("soort") == "waarde" and wo(uitvoer):
            u[0]["waarde"] = _waar_onwaar_vorm(u[0]["waarde"], "waar", "onwaar")
        for v in _voorwaarden(g.get("voorwaarden")):
            for t, b in _vaste_waarden(v.get("termen") or [], begrippen):
                if wo(b):
                    t["waarde"] = _waar_onwaar_vorm(t["waarde"], "waar", "onwaar")
    waaronwaar = waar_onwaar_uitvoer(inhoud, begrippen)
    for vb in inhoud.get("voorbeelden") or []:
        for x in vb.get("waarden") or []:
            if wo(begrippen.get(x.get("begrip_id", ""))):
                x["waarde"] = _waar_onwaar_vorm(x["waarde"], WAAR, ONWAAR)
        if waaronwaar and vb.get("uitvoer"):
            vb["uitvoer"] = _waar_onwaar_vorm(vb["uitvoer"], WAAR, ONWAAR)
    return inhoud


def soortfouten(inhoud: dict, begrippen: dict, past_in) -> dict[str, list[str]]:
    """Wat aan de soorten van de regel niet klopt (poortredenen): `soort_past_niet` (een bewerking of vergelijking
    tussen soorten die niet samengaan, een voorwaarde die geen waar of onwaar geeft, een uitkomst van een andere soort
    dan de uitvoer) en `waarde_buiten_bereik` (een vaste waarde in de regel die niet in het bereik van haar begrip past).
    `past_in(waarde, waardebereik)` komt van de aanroeper."""
    fout: list[str] = []
    buiten: list[str] = []
    uitvoer = begrippen.get(inhoud.get("uitvoer_begrip_id") or "") or {}
    uit_soort = soort_van_begrip(uitvoer)
    for n, g in enumerate(inhoud.get("gevallen") or [], start=1):
        pre = f"Geval {g['label']}: " if g.get("label") else (f"Geval {n}: " if len(inhoud["gevallen"]) > 1 else "")
        eigen: list[str] = []
        for v in _voorwaarden(g.get("voorwaarden")):
            s = soort_uitdrukking(v.get("termen") or [], begrippen, eigen)
            if s is not None and s != "waar_onwaar":
                eigen.append(f"de voorwaarde {' '.join(_naam_van_term(t, begrippen) for t in v['termen'])} geeft "
                             f"{_SOORTWOORD[s]}, geen waar of onwaar")
            for t, b in _vaste_waarden(v.get("termen") or [], begrippen):
                if b.get("waardebereik") and past_in(t["waarde"], b["waardebereik"]) is False:
                    buiten.append(f"{pre}de waarde \"{t['waarde']}\" past niet in het waardebereik van {b.get('naam')}.")
        if g.get("uitkomst"):
            s = soort_uitdrukking(g["uitkomst"], begrippen, eigen, lezing(uitvoer.get("waardebereik")))
            if s is not None and uit_soort is not None and not past_bij(s, uit_soort):
                eigen.append(f"de uitkomst is {_SOORTWOORD[s]}, de uitvoer {uitvoer.get('naam')} {_SOORTWOORD[uit_soort]}")
            if (len(g["uitkomst"]) == 1 and g["uitkomst"][0].get("soort") == "waarde" and uitvoer.get("waardebereik")
                    and past_in(g["uitkomst"][0]["waarde"], uitvoer["waardebereik"]) is False):
                buiten.append(f"{pre}de uitkomst \"{g['uitkomst'][0]['waarde']}\" past niet in het waardebereik van "
                              f"{uitvoer.get('naam')}.")
        fout += [pre + f[:1].upper() + f[1:] + "." if pre else f[:1].upper() + f[1:] + "." for f in eigen]
    return {"soort_past_niet": fout, "waarde_buiten_bereik": [b[:1].upper() + b[1:] for b in buiten]}


def uitkomstsoorten(inhoud: dict, begrippen: dict) -> list[str]:
    """De soorten die de uitkomsten van de gevallen hebben, in volgorde en één keer; een uitkomst waarvan de soort niet te
    zeggen is (leeg, een begrip zonder waardebereik, een soortfout) telt niet. Leest los van de uitvoer, zodat de poort
    ook bij een uitvoer zonder waardebereik weet wat de regel oplevert."""
    lez = lezing(uitvoer_bereik(inhoud, begrippen) or None)
    uit: list[str] = []
    for g in inhoud.get("gevallen") or []:
        if g.get("uitkomst"):
            s = soort_uitdrukking(g["uitkomst"], begrippen, [], lez)
            if s is not None and s not in uit:
                uit.append(s)
    return uit


def soortwoord(soort: str) -> str:
    """De soort in een zin: "een datum", "waar of onwaar"."""
    return _SOORTWOORD.get(soort, soort)


# ---------------------------------------------------------------------------------------------------------------------
# De vorm van de termen (bevinding 3 van de beoordeling, 18 dec 2026)


def _is_bewerking(t: dict, begrippen: dict) -> bool:
    """Een woord, of een operatorbegrip (ook een met klasse Operator waarvan de evaluator de bewerking niet kent)."""
    if t.get("soort") == "woord" or _bewerking_van(t, begrippen) is not None:
        return True
    return t.get("soort") == "begrip" and is_operator(begrippen.get(t.get("begrip_id", "")) or {})


def _toon_term(t: dict, begrippen: dict) -> str:
    if t.get("soort") == "woord":
        return (jas_operatoren.WOORDEN.get(t.get("woord") or "") or {}).get("label") or t.get("woord", "")
    if t.get("soort") == "waarde":
        return t.get("waarde", "")
    return _naam(begrippen, t.get("begrip_id", ""))


def _vormfouten(termen: list[dict], begrippen: dict, wat: str) -> list[str]:
    """Wat aan de volgorde van één reeks termen niet klopt: begint of eindigt met een bewerking, of twee waarden of twee
    bewerkingen naast elkaar."""
    if not termen:
        return []
    zin = " ".join(_toon_term(t, begrippen) for t in termen)
    bew = [_is_bewerking(t, begrippen) for t in termen]
    uit = []
    if bew[0]:
        uit.append(f"{wat} «{zin}» begint met «{_toon_term(termen[0], begrippen)}»: een uitdrukking begint met een "
                   "waarde")
    for i in range(1, len(termen)):
        if bew[i] == bew[i - 1]:
            uit.append(f"in {wat} «{zin}» staan «{_toon_term(termen[i - 1], begrippen)}» en "
                       f"«{_toon_term(termen[i], begrippen)}» naast elkaar: tussen twee waarden staat precies één woord")
    if bew[-1] and len(termen) > 1:
        uit.append(f"{wat} «{zin}» eindigt met «{_toon_term(termen[-1], begrippen)}»: een uitdrukking eindigt met een "
                   "waarde")
    return uit


def geval_naam(g: dict, n: int) -> str:
    """Een geval in een zin: het label tussen aanhalingstekens (labels hebben zelf komma's), anders het nummer."""
    return f"“{g['label']}”" if g.get("label") else str(n)


def termfouten(inhoud: dict, begrippen: dict) -> list[str]:
    """De vormfouten in de termen van alle gevallen, als zinnen. Een voorwaarde zonder begrip ("indien waar") zegt
    niets; twee woorden of twee waarden naast elkaar en een uitdrukking die met een bewerking begint of eindigt, zijn
    niet te lezen. Een lege uitkomst is geen vormfout (dat is `uitkomst_ontbreekt`)."""
    gevallen = inhoud.get("gevallen") or []
    uit: list[str] = []
    for n, g in enumerate(gevallen, start=1):
        pre = f"Geval {geval_naam(g, n)}: " if g.get("label") or len(gevallen) > 1 else ""
        eigen: list[str] = []
        for v in _voorwaarden(g.get("voorwaarden")):
            termen = v.get("termen") or []
            if termen and not any(t.get("soort") == "begrip" and not _is_bewerking(t, begrippen) for t in termen):
                eigen.append(f"de voorwaarde «{' '.join(_toon_term(t, begrippen) for t in termen)}» noemt geen begrip; "
                             "een voorwaarde zegt iets over een begrip")
            eigen += _vormfouten(termen, begrippen, "de voorwaarde")
        eigen += _vormfouten(g.get("uitkomst") or [], begrippen, "de uitkomst")
        uit += [(pre + f if pre else f[:1].upper() + f[1:]) + "." for f in eigen]
    return uit
