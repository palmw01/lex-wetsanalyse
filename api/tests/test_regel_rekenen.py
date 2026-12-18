"""De beperkte evaluator (`app/regel_rekenen.py`, G16 stap 2; ADR-021 §5): termen als uitdrukking, woorden en
operatorbegrippen, driewaardig rekenen met *onbekend*, en wat hij niet rekent. Puur: geen database."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.regel_rekenen import (ONB, NietTeRekenen, Waarde, bewerk, geldt, lees, toon, uitdrukking, voorspel,
                               voorspellingen, wijkt_af)


def b(bid: str) -> dict:
    return {"soort": "begrip", "begrip_id": bid}


def w(code: str) -> dict:
    return {"soort": "woord", "woord": code}


def v(waarde: str) -> dict:
    return {"soort": "waarde", "waarde": waarde}


def vb(**waarden: str) -> dict:
    return {"waarden": [{"begrip_id": k, "waarde": x} for k, x in waarden.items()]}


BEGRIPPEN = {
    "bedrag": {"naam": "bedrag", "waardebereik": {"soort": "bedrag"}},
    "aantal": {"naam": "aantal termijnen", "waardebereik": {"soort": "aantal"}},
    "dag": {"naam": "dagtekening", "waardebereik": {"soort": "datum"}},
    "termijn": {"naam": "betalingstermijn", "waardebereik": {"soort": "duur"}},
    "leeftijd": {"naam": "leeftijd"},
    "vermeerderd": {"naam": "vermeerderd met"},
}


@pytest.mark.parametrize("tekst,soort,verwacht", [
    ("onbekend", None, "onbekend"), ("Ja", None, "WAAR"), ("onwaar", "waar_onwaar", "ONWAAR"), ("2026-05-10T09:30", None, "2026-05-10T09:30"), ("10-5-2026", None, "2026-05-10"),
    ("2026-05-10", "datum", "2026-05-10"), ("6 weken", None, "6 weken"), ("€ 1.200,50", "bedrag", "€ 1.200,50"),
    ("12", None, "12"), ("21%", None, "21%"), ("iets anders", None, "iets anders"), ("3,5", "getal", "3,5"),
])
def test_een_waarde_lezen_en_tonen(tekst, soort, verwacht):
    assert toon(lees(tekst, soort)) == verwacht


@pytest.mark.parametrize("tekst,soort", [("3 werkdagen", None), ("4 eeuwen", None), ("geen datum", "datum"), ("2026-02-30T10:00", "tijdstip"), ("misschien", "waar_onwaar")])
def test_wat_niet_te_lezen_is_zegt_waarom(tekst, soort):
    with pytest.raises(NietTeRekenen):
        lees(tekst, soort)


def test_de_bewerkingen():
    assert bewerk("termijn_na", lees("6 weken"), lees("1-1-2026")) == Waarde("datum", date(2026, 2, 12))
    assert toon(bewerk("verschil", lees("10-1-2026"), lees("1-1-2026"))) == "9 dagen"
    assert toon(bewerk("product", Waarde("bedrag", Decimal(200)), lees("21%"))) == "€ 42"
    assert toon(bewerk("quotient", Waarde("bedrag", Decimal(1200)), lees("12"))) == "€ 100"
    assert bewerk("ten_minste", lees("18"), lees("18")) == Waarde("waar_onwaar", True)
    assert bewerk("gelijk", lees("ja"), lees("nee")) == Waarde("waar_onwaar", False)
    assert bewerk("som", ONB, lees("1")) is ONB
    with pytest.raises(NietTeRekenen):
        bewerk("quotient", lees("1"), lees("0"))
    with pytest.raises(NietTeRekenen):
        bewerk("termijn_na", lees("1"), lees("2"))
    with pytest.raises(NietTeRekenen, match="bestaat"):
        bewerk("som", lees("31-1-2026"), lees("1 maand"))


def test_maal_en_gedeeld_door_gaan_voor():
    termen = [v("2"), w("plus"), v("3"), w("maal"), v("4")]
    assert toon(uitdrukking(termen, {}, {})) == "14"


def test_een_operatorbegrip_rekent_als_zijn_operator():
    termen = [b("bedrag"), b("vermeerderd"), v("12")]
    assert toon(uitdrukking(termen, vb(bedrag="1200"), BEGRIPPEN)) == "€ 1.212"


@pytest.mark.parametrize("termen,melding", [
    ([], "leeg"), ([v("1"), v("2")], "zonder woord"), ([w("plus"), v("1")], "niet tussen"),
    ([v("1"), w("plus")], "eindigt"), ([v("1"), w("groter_dan"), v("2"), w("kleiner_dan"), v("3")], "hooguit"),
])
def test_een_onaf_uitdrukking_rekent_niet(termen, melding):
    with pytest.raises(NietTeRekenen, match=melding):
        uitdrukking(termen, {}, {})


def test_een_ontbrekende_waarde_rekent_niet():
    with pytest.raises(NietTeRekenen, match="geen waarde voor leeftijd"):
        uitdrukking([b("leeftijd")], vb(), BEGRIPPEN)


def _vw(*termen, niet=False):
    return {"termen": list(termen), "niet": niet}


def test_voorwaarden_zijn_driewaardig():
    volwassen = _vw(b("leeftijd"), w("ten_minste"), v("18"))
    assert geldt({"verband": "alle", "delen": [volwassen]}, vb(leeftijd="20"), BEGRIPPEN) is True
    assert geldt({"verband": "alle", "delen": [{**volwassen, "niet": True}]}, vb(leeftijd="20"), BEGRIPPEN) is False
    assert geldt({"verband": "alle", "delen": [volwassen]}, vb(leeftijd="onbekend"), BEGRIPPEN) is None
    # een_van: waar zodra één deel waar is, ook als een ander onbekend is.
    groep = {"verband": "een_van", "voorwaarden": [volwassen, _vw(b("bedrag"), w("groter_dan"), v("0"))]}
    assert geldt({"verband": "alle", "delen": [groep]}, vb(leeftijd="onbekend", bedrag="5"), BEGRIPPEN) is True
    # alle: onwaar zodra één deel onwaar is.
    assert geldt({"verband": "alle", "delen": [volwassen, _vw(b("bedrag"), w("groter_dan"), v("0"))]},
                 vb(leeftijd="onbekend", bedrag="0"), BEGRIPPEN) is False
    assert geldt(None, {}, {}) is True
    with pytest.raises(NietTeRekenen, match="geen waar of onwaar"):
        geldt({"delen": [_vw(v("3"))]}, {}, {})


def _regel(soort="rekenregel", gevallen=None, voorbeelden=None):
    return {"soort": soort, "gevallen": gevallen or [], "voorbeelden": voorbeelden or []}


def test_een_rekenregel_voorspelt_het_eerste_geval_dat_geldt():
    r = _regel(gevallen=[
        {"label": "laag", "uitkomst": [v("0")], "voorwaarden": {"delen": [_vw(b("bedrag"), w("kleiner_dan"), v("10"))]}},
        {"label": "anders", "uitkomst": [b("bedrag"), w("gedeeld_door"), b("aantal")]},
    ])
    assert voorspel(r, vb(bedrag="5", aantal="2"), BEGRIPPEN)["uitvoer"] == "0"
    uit = voorspel(r, vb(bedrag="100", aantal="4"), BEGRIPPEN)
    assert (uit["uitvoer"], uit["geval"], uit["kan"]) == ("€ 25", "anders", True)
    # Onbekend of het eerste geval geldt: de uitvoer is onbekend, niet een gok.
    assert voorspel(r, vb(bedrag="onbekend", aantal="4"), BEGRIPPEN)["uitvoer"] == "onbekend"


def test_een_beslisregel_zonder_uitkomst_is_waar_of_onwaar():
    r = _regel("beslisregel", [{"voorwaarden": {"delen": [_vw(b("leeftijd"), w("ten_minste"), v("18"))]}}])
    assert voorspel(r, vb(leeftijd="18"), BEGRIPPEN)["uitvoer"] == "WAAR"
    assert voorspel(r, vb(leeftijd="17"), BEGRIPPEN)["uitvoer"] == "ONWAAR"


def test_geen_geval_is_onwaar_bij_een_waar_onwaar_uitvoer_en_anders_geen_waarde():
    """ADR-021 bijlage A: een beslisregel met uitvoer waar/onwaar is ONWAAR als geen geval van toepassing is; bij een
    andere uitvoer geeft code dan geen waarde."""
    begrippen = {**BEGRIPPEN, "recht": {"naam": "recht", "waardebereik": {"soort": "waar_onwaar"}},
                 "tarief": {"naam": "tarief", "waardebereik": {"soort": "opsomming", "waarden": ["hoog", "laag"]}}}
    geval = {"uitkomst": [v("waar")], "voorwaarden": {"delen": [_vw(b("leeftijd"), w("ten_minste"), v("18"))]}}
    r = {**_regel("beslisregel", [geval]), "uitvoer_begrip_id": "recht"}
    assert voorspel(r, vb(leeftijd="20"), begrippen)["uitvoer"] == "WAAR"
    assert voorspel(r, vb(leeftijd="17"), begrippen)["uitvoer"] == "ONWAAR"
    t = {**_regel("beslisregel", [{**geval, "uitkomst": [v("hoog")]}]), "uitvoer_begrip_id": "tarief"}
    uit = voorspel(t, vb(leeftijd="17"), begrippen)
    assert (uit["kan"], uit["uitvoer"], uit["reden"]) == (False, "", "Geen geval van toepassing.")


def test_wat_niet_te_rekenen_is_heeft_een_reden():
    zonder = _regel(gevallen=[{"label": "a"}])
    uit = voorspel(zonder, {}, {})
    assert (uit["kan"], uit["reden"]) == (False, "Geval a: Het geval heeft nog geen uitkomst.")
    geen = _regel(gevallen=[{"uitkomst": [v("1")], "voorwaarden": {"delen": [_vw(v("1"), w("gelijk_aan"), v("2"))]}}])
    assert voorspel(geen, {}, {})["reden"] == "Geen geval van toepassing."
    groot = _regel(gevallen=[{"uitkomst": [v("1-1-9999"), w("plus"), v("1 jaar")]}])
    assert voorspel(groot, {}, {})["kan"] is False


def test_een_afwijkende_voorspelling():
    assert wijkt_af({"kan": True, "uitvoer": "2026-05-10"}, {"uitvoer": "10-5-2026"}) is None
    assert wijkt_af({"kan": True, "uitvoer": "€ 100"}, {"uitvoer": "€ 90"}) == "Lex rekent € 100; het voorbeeld voorspelt € 90."
    assert wijkt_af({"kan": True, "uitvoer": "in één keer"}, {"uitvoer": "In één keer"}) is None
    assert wijkt_af({"kan": False, "uitvoer": ""}, {"uitvoer": "1"}) is None
    assert wijkt_af({"kan": True, "uitvoer": "WAAR"}, {"uitvoer": "ja"}) is None
    assert wijkt_af({"kan": False, "uitvoer": ""}, {"uitvoer": "Geen geval van toepassing"}) is None
    assert wijkt_af({"kan": True, "uitvoer": "€ 5"}, {"uitvoer": "geen geval van toepassing."}) == (
        "Lex rekent € 5; het voorbeeld voorspelt dat geen geval van toepassing is.")
    r = _regel(gevallen=[{"uitkomst": [b("bedrag")]}],
               voorbeelden=[{**vb(bedrag="5"), "uitvoer": "6"}, {**vb(bedrag="5"), "uitvoer": ""}])
    assert voorspellingen(r, BEGRIPPEN) == [
        {"nr": 1, "uitvoer": "€ 5", "kan": True, "reden": "", "wijkt_af": "Lex rekent € 5; het voorbeeld voorspelt 6."},
        {"nr": 2, "uitvoer": "€ 5", "kan": True, "reden": "", "wijkt_af": None}]


def test_waar_onwaar_en_geen_geval_staan_in_een_vaste_vorm():
    """Besluit 18 dec 2026: ja/nee en true/false worden aangenomen, bewaard wordt "waar"/"onwaar" in een term en
    WAAR/ONWAAR in een voorbeeld; "Geen geval van toepassing" als uitvoer in één schrijfwijze."""
    from app.regel_contracts import RegelVoorbeeld, Term
    assert Term(soort="waarde", waarde="Ja").waarde == "waar"
    assert Term(soort="waarde", waarde="FALSE").waarde == "onwaar"
    assert Term(soort="waarde", waarde="hoog").waarde == "hoog"
    vb_ = RegelVoorbeeld(waarden=[{"begrip_id": "x", "waarde": "nee"}], uitvoer="geen geval van toepassing.")
    assert (vb_.waarden[0].waarde, vb_.uitvoer) == ("ONWAAR", "Geen geval van toepassing")
    assert RegelVoorbeeld(uitvoer="true").uitvoer == "WAAR"


SOORTEN = {
    "bedrag": {"naam": "bedrag", "waardebereik": {"soort": "bedrag"}},
    "dag": {"naam": "dagtekening", "waardebereik": {"soort": "datum"}},
    "termijn": {"naam": "betalingstermijn", "waardebereik": {"soort": "duur"}},
    "recht": {"naam": "recht", "waardebereik": {"soort": "waar_onwaar"}},
    "tarief": {"naam": "tarief", "waardebereik": {"soort": "opsomming", "waarden": ["hoog", "laag"]}},
    "vrij": {"naam": "vrij begrip"},
}


def _fouten(uitvoer, *gevallen):
    from app.regel_store import past_in
    from app.regel_rekenen import soortfouten
    return soortfouten({"soort": "rekenregel", "uitvoer_begrip_id": uitvoer, "gevallen": list(gevallen)}, SOORTEN,
                       past_in)


def test_een_soortfout_in_een_bewerking_een_voorwaarde_of_de_uitkomst():
    # Een datum min een bedrag gaat niet samen; een datum plus een duur wel.
    f = _fouten("dag", {"uitkomst": [b("dag"), w("min"), b("bedrag")]})
    assert f["soort_past_niet"] == ["Dagtekening (een datum) − bedrag (een bedrag) gaat niet samen."]
    assert _fouten("dag", {"uitkomst": [b("dag"), w("plus"), b("termijn")]}) == {
        "soort_past_niet": [], "waarde_buiten_bereik": []}
    # Een uitkomst van een andere soort dan de uitvoer.
    f = _fouten("bedrag", {"label": "a", "uitkomst": [b("dag")]}, {"label": "b", "uitkomst": [v("12")]})
    assert f["soort_past_niet"] == ["Geval a: De uitkomst is een datum, de uitvoer bedrag een bedrag."]
    # Een vergelijking tussen soorten die niet passen, en een voorwaarde die geen waar of onwaar geeft.
    vw = {"delen": [_vw(b("dag"), w("groter_dan"), b("bedrag")), _vw(b("bedrag"))]}
    f = _fouten("bedrag", {"uitkomst": [b("bedrag")], "voorwaarden": vw})
    assert f["soort_past_niet"] == ["Dagtekening (een datum) > bedrag (een bedrag) gaat niet samen.",
                                    "De voorwaarde bedrag geeft een bedrag, geen waar of onwaar."]
    # Een begrip zonder waardebereik zegt niets (dat is waardebereik_ontbreekt).
    assert _fouten("bedrag", {"uitkomst": [b("vrij"), w("plus"), b("dag")]})["soort_past_niet"] == []


def test_een_vaste_waarde_buiten_het_bereik():
    vw = {"delen": [_vw(b("tarief"), w("gelijk_aan"), v("middel")), _vw(v("WAAR"), w("gelijk_aan"), b("recht"))]}
    f = _fouten("tarief", {"uitkomst": [v("extra")], "voorwaarden": vw})
    assert f["waarde_buiten_bereik"] == ["De waarde \"middel\" past niet in het waardebereik van tarief.",
                                         "De uitkomst \"extra\" past niet in het waardebereik van tarief."]
    assert f["soort_past_niet"] == []
