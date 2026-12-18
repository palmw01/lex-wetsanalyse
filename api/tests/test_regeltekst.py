"""De regeltekst uit de termen (ADR-021 §2): een zin per soort, onderwerp en tijd bij elke soort, voorwaarden in twee
lagen, woorden vet en begrippen cursief in de Markdown. Puur."""
from __future__ import annotations

from app.regeltekst import genoemde_begrippen, regeltekst

NAMEN = {"r": "bepalen termijnbedrag", "u": "termijnbedrag", "bedrag": "bedrag van de aanslag", "n": "aantal termijnen",
         "p": "persoon", "j": "jaar", "l": "leeftijd", "rb": "recht op bijstand", "s": "schuld"}


def b(i):
    return {"soort": "begrip", "begrip_id": i}


def w(code):
    return {"soort": "woord", "woord": code}


def v(x):
    return {"soort": "waarde", "waarde": x}


def vw(*termen, niet=False):
    return {"termen": list(termen), "niet": niet}


def _regel(soort="rekenregel", gevallen=None, **extra):
    return {"soort": soort, "regelbegrip_id": "r", "uitvoer_begrip_id": "u", "lidwoord": "het",
            "gevallen": gevallen or [{}], **extra}


def test_een_rekenregel_met_onderwerp_en_tijd():
    r = _regel(gevallen=[{"uitkomst": [b("bedrag"), w("gedeeld_door"), b("n")]}], onderwerp_begrip_id="p",
               tijd_begrip_id="j")
    uit = regeltekst(r, NAMEN)
    assert uit["tekst"] == ("Het termijnbedrag van een persoon in een jaar moet berekend worden als bedrag van de "
                            "aanslag gedeeld door aantal termijnen.")
    assert uit["markdown"] == ("Het _termijnbedrag_ van een _persoon_ in een _jaar_ moet berekend worden als "
                               "_bedrag van de aanslag_ **gedeeld door** _aantal termijnen_.")


def test_een_lege_uitkomst_staat_er_als_puntjes():
    assert regeltekst(_regel(), NAMEN)["tekst"] == "Het termijnbedrag moet berekend worden als …."


def test_een_voorwaarde_in_de_zin_en_meer_als_lijst():
    een = _regel(gevallen=[{"uitkomst": [v("0")], "voorwaarden": {"verband": "alle", "delen": [
        vw(b("l"), w("kleiner_dan"), v("18"))]}}])
    assert regeltekst(een, NAMEN)["tekst"] == "Het termijnbedrag moet berekend worden als 0 indien leeftijd kleiner dan 18."
    meer = _regel(gevallen=[{"uitkomst": [v("0")], "voorwaarden": {"verband": "een_van", "delen": [
        vw(b("l"), w("kleiner_dan"), v("18")),
        {"verband": "alle", "voorwaarden": [vw(b("s"), w("groter_dan"), v("0")), vw(b("p"), niet=True)]}]}}])
    assert regeltekst(meer, NAMEN)["tekst"].split("\n") == [
        "Het termijnbedrag moet berekend worden als 0 indien aan één van de volgende voorwaarden is voldaan:",
        "• leeftijd kleiner dan 18",
        "• aan alle volgende voorwaarden is voldaan:",
        "  • schuld groter dan 0",
        "  • niet: persoon"]
    assert "\n- _leeftijd_ **kleiner dan** 18" in regeltekst(meer, NAMEN)["markdown"]


def test_beslisregel_en_specialisatie():
    heeft = _regel("beslisregel", [{"voorwaarden": {"delen": [vw(b("l"), w("ten_minste"), v("18"))]}}],
                   onderwerp_begrip_id="p", uitvoer_begrip_id="rb", lidwoord="het")
    assert regeltekst(heeft, NAMEN)["tekst"] == ("Een persoon heeft recht op bijstand indien leeftijd groter of gelijk "
                                                 "aan 18.")
    geen = _regel("beslisregel", [{"uitkomst": [v("onwaar")]}], onderwerp_begrip_id="p", uitvoer_begrip_id="rb")
    assert regeltekst(geen, NAMEN)["tekst"] == "Een persoon heeft geen recht op bijstand."
    waarde = _regel("beslisregel", [{"uitkomst": [v("in één keer")]}], onderwerp_begrip_id="p", lidwoord="de")
    assert regeltekst(waarde, NAMEN)["tekst"] == "De termijnbedrag van een persoon is in één keer."
    kaal = _regel("beslisregel", [{"uitkomst": [v("in één keer")]}], lidwoord="")
    assert regeltekst(kaal, NAMEN)["tekst"] == "Termijnbedrag is in één keer."
    spec = _regel("specialisatie", tijd_begrip_id="j")
    assert regeltekst(spec, NAMEN)["tekst"] == "Een (onderwerp) is termijnbedrag in een jaar."


def test_meer_gevallen_staan_als_blokken_onder_elkaar():
    r = _regel(gevallen=[{"label": "lid 5", "uitkomst": [b("bedrag")]}, {"label": "lid 6", "uitkomst": [v("0")]}])
    uit = regeltekst(r, NAMEN)
    assert uit["tekst"] == ("lid 5:\nHet termijnbedrag moet berekend worden als bedrag van de aanslag.\n\n"
                            "lid 6:\nHet termijnbedrag moet berekend worden als 0.")
    assert uit["markdown"].startswith("**lid 5**\n")
    assert [g["label"] for g in uit["gevallen"]] == ["lid 5", "lid 6"]


def test_een_onbekend_begrip_en_de_genoemde_begrippen():
    r = _regel(gevallen=[{"uitkomst": [b("weg")]}], voorbeelden=[{"waarden": [{"begrip_id": "l", "waarde": "1"}]}])
    assert "(onbekend begrip)" in regeltekst(r, NAMEN)["tekst"]
    assert genoemde_begrippen(r) == ["r", "u", "weg", "l"]
