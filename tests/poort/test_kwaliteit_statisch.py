"""De metingen van het kwaliteitsrapport naast ruff, mypy en dekking: shellcheck, hadolint, knip en axe.

Een rapport, geen poort: wat hier telt is dat de uitvoer van elke tool goed gelezen wordt (anders meldt het rapport stil
nul), dat een tool die er niet is een melding geeft in plaats van een fout, en dat nieuw alleen is wat de wijziging
toevoegt. De tools zelf draaien hier niet. Alleen de standaardbibliotheek.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from routeboek import WORTEL

sys.path.insert(0, str(WORTEL / "scripts"))
import kwaliteit  # noqa: E402

POORT = (WORTEL / ".github" / "workflows" / "poort.yml").read_text(encoding="utf-8")

SHELLCHECK = json.dumps({"comments": [
    {"file": "scripts/a.sh", "line": 4, "code": 2086, "level": "info", "message": "Double quote to prevent globbing"},
    {"file": ".githooks/pre-push", "line": 9, "code": 2034, "level": "warning", "message": "x appears unused"}]})
HADOLINT = json.dumps([{"file": "/w/api/Dockerfile", "line": 12, "code": "DL3008", "level": "warning",
                        "message": "Pin versions in apt get install"}])
KNIP = json.dumps({"issues": [
    {"file": "lib/a.ts", "exports": [{"name": "ongebruikt", "line": 3}], "types": [{"name": "T", "line": 9}],
     "files": [], "dependencies": [], "unlisted": []},
    {"file": "package.json", "dependencies": [{"name": "lodash", "line": 20}], "exports": []}]})


def test_lees_shellcheck_hadolint_en_knip():
    assert kwaliteit.lees_shellcheck(SHELLCHECK) == [
        {"bestand": ".githooks/pre-push", "regel": 9, "code": "SC2034", "niveau": "warning", "melding": "x appears unused"},
        {"bestand": "scripts/a.sh", "regel": 4, "code": "SC2086", "niveau": "info",
         "melding": "Double quote to prevent globbing"}]
    assert kwaliteit.lees_hadolint(HADOLINT)[0] == {"bestand": "api/Dockerfile", "regel": 12, "code": "DL3008",
                                                     "niveau": "warning", "melding": "Pin versions in apt get install"}
    assert [(b["bestand"], b["code"], b["melding"]) for b in kwaliteit.lees_knip(KNIP)] == [
        ("frontend/lib/a.ts", "exports", "ongebruikt"), ("frontend/lib/a.ts", "types", "T"),
        ("frontend/package.json", "dependencies", "lodash")]
    assert kwaliteit.lees_shellcheck("") == [] and kwaliteit.lees_hadolint("") == [] and kwaliteit.lees_knip("") == []


def test_statisch_vergelijkt_met_de_basis_en_meldt_een_ontbrekende_tool(monkeypatch):
    nu = kwaliteit.lees_shellcheck(SHELLCHECK)
    monkeypatch.setattr(kwaliteit, "shellcheck_bevindingen", lambda map_: nu if map_ == kwaliteit.WORTEL else nu[:1])
    monkeypatch.setattr(kwaliteit, "hadolint_bevindingen", lambda map_: None)
    monkeypatch.setattr(kwaliteit, "in_basis", lambda basis, meet: meet(Path("/basis")))
    uit, meldingen = kwaliteit.statisch("abc", {"scripts/a.sh": {4}})
    assert meldingen == ["hadolint niet beschikbaar of de meting mislukte: niet gemeten"]
    assert uit["shellcheck"]["totaal"] == 2 and uit["shellcheck"]["totaal_basis"] == 1
    assert [b["code"] for b in uit["shellcheck"]["nieuw"]] == ["SC2086"]


def test_knip_en_axe_uit_de_artefacten(tmp_path):
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "knip.json").write_text(KNIP, encoding="utf-8")
    k = kwaliteit.knip(tmp_path, {"frontend/lib/a.ts": {3}})
    assert k["per_soort"] == {"exports": 1, "types": 1, "dependencies": 1} and len(k["in_gewijzigde_bestanden"]) == 2
    axe = tmp_path / "frontend-browser" / "axe"
    axe.mkdir(parents=True)
    rij = {"regel": "color-contrast", "impact": "serious", "plekken": 2, "uitleg": "Contrast"}
    (axe / "test-a-1.json").write_text(json.dumps({"script": "test-a.mjs", "paginas": [
        {"pad": "/workbench", "overtredingen": [rij]}, {"pad": "/werkgebieden", "overtredingen": []}]}), encoding="utf-8")
    (axe / "test-b-2.json").write_text(json.dumps({"script": "test-b.mjs", "paginas": [
        {"pad": "/workbench", "overtredingen": [rij]}]}), encoding="utf-8")
    tg = kwaliteit.toegankelijkheid(tmp_path)
    assert tg["schermen"] == 2 and tg["schermen_met_overtreding"] == 1
    assert tg["regels"] == [{"regel": "color-contrast", "impact": "serious", "uitleg": "Contrast",
                             "schermen": ["/workbench"], "plekken": 4}]
    assert kwaliteit.knip(tmp_path / "leeg", {}) is None and kwaliteit.toegankelijkheid(tmp_path / "leeg") is None


def test_een_kapotte_meting_is_niet_gemeten_en_geen_nul(monkeypatch):
    """Codereview I8 (dec 2026): een crash zonder JSON telde als nul bevindingen."""
    def proces(code, stdout):
        return kwaliteit.subprocess.CompletedProcess([], code, stdout, "")

    assert kwaliteit._gelezen(proces(3, ""), kwaliteit.lees_shellcheck) is None, "shellcheck zelf faalde"
    assert kwaliteit._gelezen(proces(1, '{"comments": [{"file": "a.sh"'), kwaliteit.lees_shellcheck) is None
    assert kwaliteit._gelezen(proces(0, "[{}]"), kwaliteit.lees_hadolint) is None, "JSON zonder de velden"
    assert kwaliteit._gelezen(proces(0, ""), kwaliteit.lees_shellcheck) == [], "geen uitvoer zonder fout is nul"
    assert len(kwaliteit._gelezen(proces(1, SHELLCHECK), kwaliteit.lees_shellcheck)) == 2

    monkeypatch.setattr(kwaliteit, "shellcheck_bevindingen", lambda map_: None)
    monkeypatch.setattr(kwaliteit, "hadolint_bevindingen", lambda map_: [])
    monkeypatch.setattr(kwaliteit, "in_basis", lambda basis, meet: {"hadolint": []})
    uit, meldingen = kwaliteit.statisch("origin/master", {})
    assert "shellcheck" not in uit and any("shellcheck" in m and "niet gemeten" in m for m in meldingen)


def test_een_half_geschreven_artefact_geeft_een_melding_en_geen_crash(tmp_path):
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "knip.json").write_text('{"issues": [{"file": "lib/a', encoding="utf-8")
    axe = tmp_path / "frontend-browser" / "axe"
    axe.mkdir(parents=True)
    (axe / "test-a-1.json").write_text('{"paginas": [', encoding="utf-8")
    (axe / "test-b-1.json").write_text(json.dumps({"paginas": [{"pad": "/workbench", "overtredingen": []}]}),
                                       encoding="utf-8")
    meldingen: list[str] = []
    assert kwaliteit.knip(tmp_path, {}, meldingen) is None
    tg = kwaliteit.toegankelijkheid(tmp_path, meldingen)
    assert tg["schermen"] == 1, "het kapotte bestand valt weg, de andere blijven"
    assert [m.split("`")[1] for m in meldingen] == ["knip.json", "test-a-1.json"]


def test_hadolint_draait_op_een_vaste_digest():
    assert re.fullmatch(r"hadolint/hadolint:v[\d.]+@sha256:[0-9a-f]{64}", kwaliteit.HADOLINT_IMAGE)


def test_het_rapport_toont_de_nieuwe_metingen():
    rapport = {
        "basis": "abc", "gewijzigde_bestanden": [], "meldingen": [],
        "ruff": {"totaal": 0, "totaal_basis": 0, "per_code": {}, "per_onderdeel": {}, "nieuw": [], "in_gewijzigde_bestanden": []},
        "complexiteit": {"grens": 15, "aantal": 0, "aantal_basis": 0, "hoogste": [], "in_gewijzigde_bestanden": []},
        "dekking": {},
        "statisch": {"shellcheck": {"totaal": 3, "totaal_basis": 2, "per_code": {}, "nieuw": [
            {"bestand": "scripts/a.sh", "regel": 4, "code": "SC2086", "melding": "Double quote"}]}},
        "knip": {"totaal": 1, "per_soort": {"exports": 1}, "in_gewijzigde_bestanden": [
            {"bestand": "frontend/lib/a.ts", "regel": 3, "code": "exports", "melding": "ongebruikt"}]},
        "toegankelijkheid": {"schermen": 5, "schermen_met_overtreding": 1, "regels": [
            {"regel": "color-contrast", "impact": "serious", "uitleg": "Contrast", "schermen": ["/workbench"], "plekken": 4}]},
    }
    tekst = kwaliteit.markdown(rapport)
    assert "| shellcheck-bevindingen | 3 | 2 | +1 |" in tekst and "`scripts/a.sh:4` **SC2086**" in tekst
    assert "| ongebruikte exports (knip) | 1 | | |" in tekst and "`frontend/lib/a.ts:3` ongebruikte exports: `ongebruikt`" in tekst
    assert "| schermen met een WCAG-overtreding (axe) | 1 van 5 | | |" in tekst
    assert "| `color-contrast` Contrast | serious | 1 | 4 |" in tekst


def test_de_poort_levert_de_artefacten_waar_het_script_zoekt():
    assert 'knip --reporter json > "$GITHUB_WORKSPACE/dekking/frontend/knip.json"' in POORT
    assert 'AXE_RAPPORT="$GITHUB_WORKSPACE/dekking/frontend-browser/axe"' in POORT
    assert "--import $GITHUB_WORKSPACE/scripts/browsertoegankelijkheid.mjs" in POORT
    kwaliteit_job = POORT.partition("\n  kwaliteit:\n")[2].partition("\n  sonar:\n")[0]
    assert re.search(r"needs: \[[^\]]*frontend-browser", kwaliteit_job), "het rapport wacht op de axe-metingen"
    stap = POORT.partition("- name: frontend – knip (rapport)")[2].partition("- name:")[0]
    assert "continue-on-error: true" in stap and "|| true" in stap, "knip is een rapport, geen poort"
