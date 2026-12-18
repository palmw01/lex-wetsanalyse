"""Het meetscript van de regels-agent (bijlage A §7.1 en §7.4) op de eigen kleine set: alles goed, en een fout in de
verwachting zakt precies het veld dat ze raakt."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from eval import regels_meting as m

SET = Path(__file__).resolve().parents[2] / "eval" / "regelsets" / "klein.json"


def test_de_kleine_set_haalt_alle_grenzen(tmp_path):
    uitslag = m.meet(m.laad(SET))
    assert all(uitslag["goed_genoeg"].values())
    assert all(v["recall"] == 1.0 for v in uitslag["opstellen"]["velden"].values())
    assert uitslag["uitsluiting"]["kringen"]["recall"] == 1.0 and uitslag["model"] is False
    assert m.main([str(SET), "--naar", str(tmp_path)]) == 0
    assert "## Opstellen (per veld)" in (tmp_path / "meting.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(("pad", "waarde", "veld"), [
    (("regels", 0, "invoer"), ["percentage", "belastingschuld"], "invoer"),     # de volgorde telt
    (("regels", 1, "soort"), "rekenregel", "soort"),
    (("regels", 0, "gevallen"), 2, "gevallen"),
])
def test_een_afwijking_raakt_alleen_haar_veld(pad, waarde, veld):
    data = copy.deepcopy(m.laad(SET))
    data["verwacht"][pad[0]][pad[1]][pad[2]] = waarde
    velden = m.meet(data)["opstellen"]["velden"]
    assert velden[veld]["recall"] == 0.75
    assert all(v["recall"] == 1.0 for k, v in velden.items() if k != veld)


def test_een_gemist_gat_en_een_gemiste_drager():
    data = copy.deepcopy(m.laad(SET))
    data["verwacht"]["gaten"].append({"code": "geen_invoer", "waar": "e1"})
    data["verwacht"]["dragers"]["tijdsaanduiding"].append("e99")
    uitslag = m.meet(data)
    assert uitslag["gaten"]["recall"] == 0.75 and uitslag["gaten"]["gemist"] == [["geen_invoer", "e1"]]
    assert uitslag["dragers"]["tijdsaanduiding"]["recall"] == 0.5
    assert uitslag["goed_genoeg"] == {"inventaris": False, "opstellen": True, "volledigheidstoets": False}


def test_een_set_zonder_schema_weigert_het(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"dossier": {}}', encoding="utf-8")
    with pytest.raises(ValueError):
        m.laad(p)


def test_verwachte_regels_met_dezelfde_uitvoer_tellen_als_een():
    """ADR-018: één regel per uitvoer. Drie verwachte regels "vervaldag" (Termijnen R2–R4) zijn één meting, niet drie
    waarvan er hoogstens één goed kan zijn."""
    rs = [{"id": "R2", "uitvoer": "vervaldag", "soort": "rekenregel", "invoer": ["a", "b"], "gevallen": 1, "grondslag": ["x"]},
          {"id": "R3", "uitvoer": "Vervaldag", "soort": "rekenregel", "invoer": ["b", "c"], "gevallen": 2, "grondslag": ["y"]}]
    [r], samen = m.samengevoegd(rs)
    assert r == {"uitvoer": "vervaldag", "soort": "rekenregel", "invoer": ["a", "b", "c"], "gevallen": 3,
                 "grondslag": ["x", "y"]}
    assert samen == [["R2", "R3"]]
    rs[1]["soort"] = "beslisregel"
    assert m.samengevoegd(rs)[0][0]["soort"] == "(verschillend)"


def test_een_concept_met_een_andere_uitvoer_koppelt_op_de_grondslag():
    data = copy.deepcopy(m.laad(SET))
    data["verwacht"]["regels"][0]["uitvoer"] = "bedrag per termijn"
    o = m.meet(data)["opstellen"]
    assert o["velden"]["uitvoer"]["recall"] == 0.75 and o["velden"]["invoer"]["recall"] == 1.0
    assert o["gemist"] == [] and o["te_veel"] == []


def test_een_paar_met_hetzelfde_label_in_twee_regels():
    """Een kant is een geval, of {regel_id, geval} als hetzelfde label in twee regels staat; zonder regel telt alleen een
    paar dat eenduidig is."""
    gegeven = {("u", frozenset({("r1", "lid 5"), ("r1", "lid 6")})): "sluiten_uit",
               ("u", frozenset({("r2", "lid 5"), ("r2", "lid 6")})): "sluiten_niet_uit"}
    assert m._zoek(("u", frozenset({("r2", "lid 5"), ("r2", "lid 6")})), gegeven) == "sluiten_niet_uit"
    assert m._zoek(("u", frozenset({("", "lid 5"), ("", "lid 6")})), gegeven) is None
    del gegeven[("u", frozenset({("r2", "lid 5"), ("r2", "lid 6")}))]
    assert m._zoek(("u", frozenset({("", "lid 5"), ("", "lid 6")})), gegeven) == "sluiten_uit"


TERMIJNEN = Path(__file__).resolve().parents[2] / "eval" / "regelsets" / "termijnen.json"


def test_termijnen_haalt_wat_de_proeflijst_zegt():
    """§7.4: een taak die de drempel op de ontwikkelset niet haalt, is een proef (`regels.PROEF`). De lijst volgt de
    meting: haalt opstellen de drempel, of zakt de inventaris of de volledigheidstoets, dan wordt dit rood en hoort de
    proeflijst mee te veranderen. De bevroren set zelf verandert niet."""
    from agent.agents import regels

    goed = m.meet(m.laad(TERMIJNEN))["goed_genoeg"]
    # Het concept (`opstellen`) is sinds ADR-021 §7 een voorstelkaartje dat de jurist overneemt of weglegt: geen proef
    # meer, wel gemeten (`docs/architectuur/metingen/regels-voorstellen-2026-12-18/`).
    taak = {"inventaris": regels.Taak.INVENTARISEREN, "volledigheidstoets": regels.Taak.VOLLEDIGHEIDSTOETS}
    assert {taak[s] for s, ja in goed.items() if not ja and s in taak} == set(regels.PROEF) - {
        regels.Taak.UITSLUITING_TOETSEN}


def test_termijnen_zonder_terugval_op_tekst():
    """De invoer van een concept is een begrip, nooit de letterlijke tekst van een formulering; dubbel staat er niets in.
    De rechtsbetrekking van art. 24 lid 2 is de drager, en de keuze bij de wijze van uitbetaling een beslisregel met een
    geval per waarde."""
    u = m.meet(m.laad(TERMIJNEN))
    namen = {b["naam"] for b in m.laad(TERMIJNEN)["dossier"]["begrippen"]}
    for c in u["opstellen"]["concepten"]:
        assert set(c["invoer"]) <= namen and len(c["invoer"]) == len(set(c["invoer"])), c["uitvoer"]
    assert u["dragers"]["rechtsbetrekking"]["recall"] == 1.0
    [w] = [c for c in u["opstellen"]["concepten"] if c["uitvoer"] == "wijze van uitbetaling"]
    assert (w["soort"], w["gevallen"], w["invoer"]) == ("beslisregel", 2, ["termijnbedrag",
                                                                           "drempel voor uitbetaling in één keer"])


def test_de_voorstellen_op_termijnen():
    """ADR-021 §7: elk verwacht uitvoer krijgt een kaartje; het kaartje noemt de invoer van het skelet, het concept
    alleen wat de tekst letterlijk noemt (precisie 1)."""
    uitslag = m.meet(m.laad(TERMIJNEN))
    u = uitslag["voorstellen"]
    assert u["uitvoer"]["recall"] == 1.0 and u["soort"]["recall"] == 1.0
    concept, kaartje = u["invoerbegrippen"]["concept"], u["invoerbegrippen"]["kaartje"]
    assert concept["precisie"] == 1.0 and kaartje["recall"] >= concept["recall"] > 0
    assert "## Voorstellen (ADR-021 §7)" in m.rapport(uitslag)
