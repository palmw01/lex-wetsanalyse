"""De operatoren van de evaluator in de skill tegen de methode, het register en de gegenereerde kopie in de api.

Het bestand is een build-input (plan methode-gaten fase 5, deel 5a, besluit B2): de api krijgt het gegenereerd
(`genereer_operatoren.py`). Een operator die de skill noemt en de api niet kent, of omgekeerd, laat de evaluator stil
anders rekenen dan de methode zegt.
"""
from __future__ import annotations

import json
import re
import runpy

from routeboek import WORTEL

SKILL = WORTEL / ".claude" / "skills" / "wetsanalyse"
DATA = json.loads((SKILL / "operatoren.json").read_text(encoding="utf-8"))
REGISTER = (SKILL / "references" / "bronnen.md").read_text(encoding="utf-8")
UITLEG = (SKILL / "references" / "afleidingsregels.md").read_text(encoding="utf-8")


def test_de_skill_noemt_dezelfde_operatoren_in_dezelfde_volgorde():
    deel = UITLEG[UITLEG.index("## Narekenen met de operatoren"):]
    deel = deel[:deel.index("\n## ", 5)]
    assert re.findall(r"^- `([a-z_]+)`:", deel, re.M) == list(DATA["operatoren"])


def test_de_skill_noemt_dezelfde_woorden_met_label_in_dezelfde_volgorde():
    """De woorden van contract v2 (ADR-021 bijlage A) staan in de skill met hun label, zoals in het register."""
    deel = UITLEG[UITLEG.index("### Woorden"):]
    deel = deel[:deel.index("\n## ", 5)]
    genoemd = re.findall(r"^- `([a-z_]+)` \(([^)]+)\):", deel, re.M)
    assert genoemd == [(code, w["label"]) for code, w in DATA["woorden"].items()]


def test_elke_operator_rust_op_een_bron_uit_het_register():
    for code, o in DATA["operatoren"].items():
        for b in o["bron"]:
            m = re.match(r"(M\d\d)\b", b)
            assert m and f"| {m.group(1)} |" in REGISTER, f"{code}: {b} staat niet in bronnen.md"


def test_een_patroon_hoort_bij_een_operator_en_een_bewerking_bestaat():
    gezien = [p for o in DATA["operatoren"].values() for p in o["patronen"]]
    assert len(gezien) == len(set(gezien))
    assert {o["bewerking"] for o in DATA["operatoren"].values()} <= set(DATA["bewerkingen"])


def test_de_kopie_in_de_api_is_gegenereerd():
    gen = runpy.run_path(str(WORTEL / "tools" / "graph-qa" / "scripts" / "genereer_operatoren.py"))
    for doel, inhoud in gen["genereer"]().items():
        assert doel.read_text(encoding="utf-8") == inhoud, f"{doel} loopt uit de pas: draai genereer_operatoren.py"
