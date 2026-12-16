"""De woorden van Lex zijn die van de api (`api/app/weergavestatus.py`): een kruistest."""
import ast
from pathlib import Path

from agent import stand

WORTEL = Path(__file__).resolve().parents[4]


def _api() -> dict:
    boom = ast.parse((WORTEL / "api" / "app" / "weergavestatus.py").read_text(encoding="utf-8"))
    uit = {}
    for n in boom.body:
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            doel = n.targets[0] if isinstance(n, ast.Assign) else n.target
            if isinstance(doel, ast.Name) and doel.id in ("STATUSSEN", "PER_SOORT", "TOON", "LABEL"):
                uit[doel.id] = ast.literal_eval(n.value)
    return uit


def test_dezelfde_statussen_als_de_api():
    api = _api()
    assert tuple(api["STATUSSEN"]) == stand.STATUSSEN
    assert api["TOON"] == stand.TOON
    assert {k: v.lower() for k, v in api["LABEL"].items()} == stand.LABEL
    for soort, keuzes in stand.PER_SOORT.items():
        assert tuple(api["PER_SOORT"][soort]) == keuzes, soort


def test_een_rij_zonder_stand_krijgt_de_woorden_van_de_api():
    assert stand.velden({"status": "concept"}) == {"status": "te_doen"}
    assert stand.velden({"status": "geaccordeerd_als_beleidsregel"}) == {"status": "geaccordeerd"}
    assert stand.velden({"status": "geaccordeerd", "stand": {"status": "te_doen", "reden": "Herbeoordelen."}}) == \
        {"status": "te_doen", "te_doen": "Herbeoordelen."}
    assert stand.past({"stand": {"status": "gevalideerd"}}, ["gevalideerd"])
    assert not stand.past({"status": "concept"}, ["geaccordeerd"])


def test_een_zoekterm_die_alleen_een_status_noemt_is_een_filter():
    assert stand.zoekterm_als_status("te doen", ["te_doen"], "begrip") == ("", ["te_doen"])
    assert stand.zoekterm_als_status("Nog te doen?", [], "regel") == ("", ["te_doen"])
    assert stand.zoekterm_als_status("afgewezen", [], "begrip") == ("afgewezen", [])   # een begrip kent geen afgewezen
    assert stand.zoekterm_als_status("termijn", ["geaccordeerd"], "begrip") == ("termijn", ["geaccordeerd"])
