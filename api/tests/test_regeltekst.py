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


# --- De regelzin in delen (ADR-021 bijlage A) ----------------------------------------------------------------------

from app.regeltekst import tekst_van  # noqa: E402


def _zonder_teken(regel: str, niveau: int, md: bool = False) -> str:
    teken = "  " * (niveau - 1) + ("- " if md else "• ") if niveau else ""
    assert regel.startswith(teken)
    return regel[len(teken):]


def _invariant(r, namen=NAMEN, begrippen=None):
    """Elke zin van elk geval geeft achter elkaar precies zijn regel van `tekst` en `markdown`, zonder lijstteken en
    inspringing; de zinnen samen zijn alle regels van het geval."""
    uit = regeltekst(r, namen, begrippen)
    for geval in uit["gevallen"]:
        regels = geval["tekst"].split("\n")
        assert len(regels) == len(geval["zinnen"])
        for regel, zin in zip(regels, geval["zinnen"], strict=True):
            assert zin["niveau"] in (0, 1, 2)
            assert tekst_van(zin["delen"]) == _zonder_teken(regel, zin["niveau"])
            assert all(d["soort"] in ("tekst", "begrip", "woord", "waarde") for d in zin["delen"])
            assert not any(d["soort"] == "tekst" and "•" in d["tekst"] for d in zin["delen"])
    md = [r for r in uit["markdown"].split("\n") if r and not r.startswith("**")]
    zinnen = [z for g in uit["gevallen"] for z in g["zinnen"]]
    assert [tekst_van(z["delen"], md=True) for z in zinnen] == [_zonder_teken(r, z["niveau"], True)
                                                                for r, z in zip(md, zinnen, strict=True)]
    return uit


def _begrippen(zin):
    return [(d["begrip_id"], d["naam"], d["rol"]) for d in zin["delen"] if d["soort"] == "begrip"]


def test_de_delen_geven_de_tekst_voor_alle_drie_de_soorten():
    reken = _invariant(_regel(gevallen=[{"uitkomst": [b("bedrag"), w("gedeeld_door"), b("n")]}],
                              onderwerp_begrip_id="p", tijd_begrip_id="j"))
    zin = reken["gevallen"][0]["zinnen"][0]
    assert zin["niveau"] == 0
    assert _begrippen(zin) == [("u", "termijnbedrag", "uitvoer"), ("p", "persoon", "onderwerp"), ("j", "jaar", "tijd"),
                               ("bedrag", "bedrag van de aanslag", "invoer"), ("n", "aantal termijnen", "invoer")]
    assert {"soort": "woord", "code": "gedeeld_door", "label": "gedeeld door"} in zin["delen"]
    assert zin["delen"][0] == {"soort": "tekst", "tekst": "Het "}
    spec = _invariant(_regel("specialisatie", onderwerp_begrip_id="p", tijd_begrip_id="j"))
    assert _begrippen(spec["gevallen"][0]["zinnen"][0]) == [("p", "persoon", "onderwerp"), ("u", "termijnbedrag", "uitvoer"),
                                                           ("j", "jaar", "tijd")]
    zonder = _invariant(_regel("specialisatie"))
    assert zonder["gevallen"][0]["zinnen"][0]["delen"][0] == {"soort": "tekst", "tekst": "Een (onderwerp) is "}
    _invariant(_regel("beslisregel", [{"uitkomst": [v("in één keer")]}], lidwoord=""))


def test_beslisregel_met_en_zonder_onderwerp():
    met = _invariant(_regel("beslisregel", [{"voorwaarden": {"delen": [vw(b("l"), w("ten_minste"), v("18"))]}}],
                            onderwerp_begrip_id="p", uitvoer_begrip_id="rb"))
    zin = met["gevallen"][0]["zinnen"][0]
    assert _begrippen(zin) == [("p", "persoon", "onderwerp"), ("rb", "recht op bijstand", "uitvoer"),
                               ("l", "leeftijd", "invoer")]
    assert {"soort": "waarde", "waarde": "18"} in zin["delen"] and zin["delen"][-1] == {"soort": "tekst", "tekst": "."}
    _invariant(_regel("beslisregel", [{"uitkomst": [v("onwaar")]}], onderwerp_begrip_id="p", uitvoer_begrip_id="rb"))
    _invariant(_regel("beslisregel", [{"uitkomst": [v("in één keer")]}], onderwerp_begrip_id="p", tijd_begrip_id="j"))
    zonder = _invariant(_regel("beslisregel", [{}], uitvoer_begrip_id="rb", lidwoord=""))
    assert zonder["gevallen"][0]["tekst"] == "Recht op bijstand is waar."
    # De hoofdletter staat in het begrip, want daar begint de zin.
    assert zonder["gevallen"][0]["zinnen"][0]["delen"] == [
        {"soort": "begrip", "begrip_id": "rb", "naam": "Recht op bijstand", "rol": "uitvoer"},
        {"soort": "tekst", "tekst": " is waar."}]


def test_een_groep_met_niet_staat_op_twee_niveaus():
    r = _regel(gevallen=[{"uitkomst": [v("0")], "voorwaarden": {"verband": "een_van", "delen": [
        vw(b("l"), w("kleiner_dan"), v("18")),
        {"verband": "alle", "voorwaarden": [vw(b("s"), w("groter_dan"), v("0")), vw(b("p"), niet=True), vw()]}]}}])
    zinnen = _invariant(r)["gevallen"][0]["zinnen"]
    assert [z["niveau"] for z in zinnen] == [0, 1, 1, 2, 2, 2]
    assert zinnen[2]["delen"] == [{"soort": "tekst", "tekst": "aan alle volgende voorwaarden is voldaan:"}]
    assert zinnen[4]["delen"] == [{"soort": "tekst", "tekst": "niet: "},
                                  {"soort": "begrip", "begrip_id": "p", "naam": "persoon", "rol": "invoer"}]
    assert zinnen[5]["delen"] == [{"soort": "tekst", "tekst": "…"}]
    assert zinnen[0]["delen"][-1] == {"soort": "tekst",
                                      "tekst": " indien aan één van de volgende voorwaarden is voldaan:"}


def test_meer_gevallen_hebben_elk_hun_zinnen():
    uit = _invariant(_regel(gevallen=[{"label": "lid 5", "uitkomst": [b("bedrag")]},
                                      {"label": "lid 6", "uitkomst": [v("0")], "voorwaarden": {"delen": [
                                          vw(b("l"), w("kleiner_dan"), v("18")), vw(b("s"))]}}]))
    assert [len(g["zinnen"]) for g in uit["gevallen"]] == [1, 3]
    assert "lid 5" not in tekst_van(uit["gevallen"][0]["zinnen"][0]["delen"])


def test_een_operatorbegrip_heeft_de_rol_operator():
    namen = {**NAMEN, "op": "vermeerderd met", "kl": "keer"}
    r = _regel(gevallen=[{"uitkomst": [b("bedrag"), b("op"), b("n"), b("kl"), b("n")]}])
    # Zonder begrippen: alleen aan de naam herkend.
    delen = _invariant(r, namen)["gevallen"][0]["zinnen"][0]["delen"]
    rollen = {d["begrip_id"]: d["rol"] for d in delen if d["soort"] == "begrip"}
    assert rollen == {"u": "uitvoer", "bedrag": "invoer", "op": "operator", "n": "invoer", "kl": "invoer"}
    # Met begrippen: ook aan de alternatieve term en de klasse.
    begrippen = {"kl": {"naam": "keer", "alternatieve_termen": ["vermeerderd met"]},
                 "n": {"naam": "aantal termijnen", "klasse": "Operator"}}
    delen = _invariant(r, namen, begrippen)["gevallen"][0]["zinnen"][0]["delen"]
    rollen = {d["begrip_id"]: d["rol"] for d in delen if d["soort"] == "begrip"}
    assert rollen == {"u": "uitvoer", "bedrag": "invoer", "op": "operator", "n": "operator", "kl": "operator"}


def test_een_leeg_concept_heeft_puntjes():
    uit = _invariant(_regel())
    assert uit["gevallen"][0]["zinnen"] == [{"niveau": 0, "delen": [
        {"soort": "tekst", "tekst": "Het "},
        {"soort": "begrip", "begrip_id": "u", "naam": "termijnbedrag", "rol": "uitvoer"},
        {"soort": "tekst", "tekst": " moet berekend worden als …."}]}]
    # Een lege waarde valt weg, zoals in de tekst.
    _invariant(_regel(gevallen=[{"uitkomst": [v("  "), b("weg")]}]))
