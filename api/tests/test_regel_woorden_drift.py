"""Drift-guard: de woorden van een afleidingsregel (ADR-021 §3) staan in `operatoren.json` en zijn gegenereerd naar
`api/app/jas_operatoren.py` en `frontend/lib/regelWoorden.ts`. De generator bewaakt zijn eigen uitvoer (`--check`); deze
test bewaakt dat de api en de webapp dezelfde codes, labels en bewerkingen dragen, ook als iemand één kant met de hand
bewerkt."""
from __future__ import annotations

import re

import pytest

from app.config import PROJECT_ROOT
from app.jas_operatoren import WOORDEN

TS = PROJECT_ROOT / "frontend" / "lib" / "regelWoorden.ts"
RIJ = re.compile(r'\{ code: "([a-z_]+)", label: "([^"]+)", bewerking: "([a-z_]+)" \}')


@pytest.mark.skipif(not TS.exists(), reason="de frontend staat niet in dit image")
def test_de_webapp_draagt_dezelfde_woorden():
    tekst = TS.read_text(encoding="utf-8")
    assert RIJ.findall(tekst) == [(c, w["label"], w["bewerking"]) for c, w in WOORDEN.items()]
    union = re.search(r"export type WoordCode =([^;]+);", tekst).group(1)
    assert re.findall(r'"([a-z_]+)"', union) == list(WOORDEN)


def test_elk_woord_rekent_met_een_bewerking_van_de_evaluator():
    from app.regel_rekenen import VERGELIJKING, bewerk  # noqa: F401
    bekend = {"som", "verschil", "product", "quotient", "termijn_na", *VERGELIJKING}
    assert {w["bewerking"] for w in WOORDEN.values()} <= bekend
