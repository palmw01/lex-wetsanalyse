"""De dekking op nieuwe code vóór de push (`scripts/sonar_lokaal.py`): dezelfde bestanden en dezelfde grens als de gate.

Wat stil mis kan gaan: een uitsluiting in `sonar-project.properties` die het script anders leest dan Sonar (dan meet het
bestanden die Sonar niet telt, of mist het ze), een grens die afwijkt van de gate, of een hook die de meting niet meer
aanroept of hem laat blokkeren. Alleen de standaardbibliotheek; pytest, vitest en coverage starten hier niet.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tomllib

import pytest

from routeboek import WORTEL

sys.path.insert(0, str(WORTEL / "scripts"))
import sonar_lokaal as s  # noqa: E402

PROPERTIES = (WORTEL / "sonar-project.properties").read_text(encoding="utf-8")
HOOK = (WORTEL / ".githooks" / "pre-push").read_text(encoding="utf-8")


# ── dezelfde bestanden als Sonar ────────────────────────────────────────────────────────────────────────────────────


def test_de_properties_met_regelvoortzetting():
    props = s.lees_properties("# x\na=1\nb=een,\\\n  twee,\\\n  drie\n\nc = 3\n")
    assert props == {"a": "1", "b": "een,twee,drie", "c": "3"}


@pytest.mark.parametrize(("glob", "ja", "nee"), [
    ("**/tests/**", ["api/tests/test_x.py", "tests/poort/a.py"], ["api/app/tests.py", "api/testsx/a.py"]),
    ("**/*.test.ts", ["frontend/lib/a.test.ts", "a.test.ts"], ["frontend/lib/a.ts"]),
    ("frontend/scripts/test-*.mjs", ["frontend/scripts/test-graaf.mjs"], ["frontend/scripts/sub/test-a.mjs"]),
    ("docs/**", ["docs/a/b.py"], ["api/docs.py"]),
    ("api/app/jas_relaties.py", ["api/app/jas_relaties.py"], ["api/app/jas_relaties.pyc", "xapi/app/jas_relaties.py"]),
])
def test_een_sonarpatroon(glob, ja, nee):
    p = s.patroon(glob)
    assert all(p.match(x) for x in ja), glob
    assert not any(p.match(x) for x in nee), glob


def test_de_uitsluitingen_komen_uit_beide_sleutels():
    uit = s.uitsluitingen(PROPERTIES)
    assert s.telt_mee("api/app/documenten.py", uit)
    assert s.telt_mee("frontend/components/werkplek/DocumentVenster.tsx", uit)
    assert not s.telt_mee("api/tests/test_documenten.py", uit), "sonar.exclusions"
    assert not s.telt_mee("frontend/lib/a.test.ts", uit)
    assert not s.telt_mee("tools/graph-qa/agent/methodepakket.py", uit), "gegenereerd"
    assert not s.telt_mee("tools/graph-qa/eval/invordering_proef.py", uit), "sonar.coverage.exclusions"
    assert not s.telt_mee("api/CLAUDE.md", uit), "geen broncode"


def test_de_onderdelen_met_een_meting():
    paden = ["api/app/a.py", "packages/bronmodel/bronmodel/b.py", "tools/graph-qa/agent/c.py",
             "tools/bwb-import/app/d.py", "frontend/lib/e.ts", "scripts/f.py", "tools/wetsanalyse-admin-mcp/g.ts",
             "api/scripts/h.sh"]
    assert s.per_onderdeel(paden) == {
        "api": ["api/app/a.py", "packages/bronmodel/bronmodel/b.py"],
        "graph-qa": ["tools/graph-qa/agent/c.py"],
        "bwb-import": ["tools/bwb-import/app/d.py"],
        "scripts": ["scripts/f.py"],
        "frontend": ["frontend/lib/e.ts"],
    }


# ── welke tests erbij horen ─────────────────────────────────────────────────────────────────────────────────────────


def test_modulenaam():
    assert s.modulenaam("api/app/documenten_extractie.py") == "documenten_extractie"
    assert s.modulenaam("tools/graph-qa/agent/tools/__init__.py") == "tools"


def test_de_tests_bij_een_wijziging(tmp_path, monkeypatch):
    monkeypatch.setattr(s, "WORTEL", tmp_path)
    monkeypatch.setattr(s, "MAX_NOEMERS", 2)
    tests = tmp_path / "api" / "tests"
    tests.mkdir(parents=True)
    bestanden = {
        "test_documenten.py": "", "test_documenten_tekst.py": "", "test_los.py": "",
        "test_a.py": "from app import config, uniek", "test_b.py": "import app.config", "test_c.py": "app.config",
    }
    for naam, inhoud in bestanden.items():
        (tests / naam).write_text(inhoud, encoding="utf-8")
    gewijzigd = {"api/tests/test_los.py": {1}, "api/app/documenten.py": {1}}
    # Op naam; de gewijzigde test altijd.
    assert s.python_tests("api", ["api/app/documenten.py"], gewijzigd) == [
        "tests/test_documenten.py", "tests/test_documenten_tekst.py", "tests/test_los.py"]
    # Geen test op naam: wie de module noemt, als dat er weinig zijn.
    assert s.python_tests("api", ["api/app/uniek.py"], {}) == ["tests/test_a.py"]
    # `config` noemen drie tests, meer dan de grens: dan geen enkele (anders draait de hele suite).
    assert s.python_tests("api", ["api/app/config.py"], {}) == []


# ── meten (pytest, vitest en coverage vervangen door een nep) ────────────────────────────────────────────────────


class Nep:
    """`subprocess.run` die de opdracht onthoudt en, als `maak` gezet is, het datafile van coverage aanmaakt."""

    def __init__(self, maak=True, stdout="3 passed in 1.0s\n"):
        self.maak, self.stdout, self.opdrachten = maak, stdout, []

    def __call__(self, opdracht, cwd=None, env=None, **kw):
        self.opdrachten.append((opdracht, cwd, env))
        if self.maak and env and "COVERAGE_FILE" in env:
            open(env["COVERAGE_FILE"], "w").close()
        if self.maak and "--coverage.enabled=true" in opdracht:
            rapport = next(a.split("=", 1)[1] for a in opdracht if a.startswith("--coverage.reportsDirectory="))
            (s.Path(rapport)).mkdir(parents=True, exist_ok=True)
            (s.Path(rapport) / "coverage-final.json").write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(opdracht, 0, self.stdout, "kapot")


@pytest.fixture
def nep(monkeypatch):
    n = Nep()
    monkeypatch.setattr(s.subprocess, "run", n)
    monkeypatch.setattr(s, "python_dekking", lambda naam, map_, bestanden: {"per_bestand": {}, "bron": (naam, map_)})
    monkeypatch.setattr(s, "frontend_dekking", lambda map_: {"per_bestand": {}, "bron": "frontend"})
    return n


def test_python_meet_de_gekozen_tests_met_de_extras_van_de_poort(nep, tmp_path):
    meting, uitleg = s.meet_python("graph-qa", "tools/graph-qa", ["tests/test_a.py"], tmp_path)
    opdracht, cwd, env = nep.opdrachten[0]
    assert opdracht[:7] == ["uv", "run", "--frozen", "--extra", "dev", "--extra", "mcp"]
    assert s.PYTEST_COV in opdracht and opdracht[-1] == "tests/test_a.py" and "--cov" in opdracht
    assert cwd == s.WORTEL / "tools/graph-qa" and env["COVERAGE_FILE"] == str(tmp_path / "graph-qa.coverage")
    assert meting["bron"] == ("graph-qa", "tools/graph-qa")
    assert uitleg == "1 testbestand(en): 3 passed in 1.0s"


def test_zonder_test_meet_python_de_bron_als_nul_procent(nep, tmp_path):
    meting, uitleg = s.meet_python("api", "api", [], tmp_path)
    opdracht = nep.opdrachten[0][0]
    assert opdracht[-3:] == ["coverage", "run", str(tmp_path / "leeg.py")] and (tmp_path / "leeg.py").is_file()
    assert meting is not None and uitleg.startswith("geen test noemt")


def test_een_meting_zonder_datafile_is_mislukt(nep, tmp_path):
    nep.maak, nep.stdout = False, ""
    meting, uitleg = s.meet_python("api", "api", ["tests/test_a.py"], tmp_path)
    assert meting is None and uitleg == "geen meting (kapot)"


def test_de_scripts_meten_in_de_kruistests(nep, tmp_path):
    meting, _ = s.meet_scripts(tmp_path)
    opdracht, cwd, _ = nep.opdrachten[0]
    assert "--cov-config=scripts/dekking.coveragerc" in opdracht and "tests/poort" in opdracht
    assert cwd == s.WORTEL / "." and meting["bron"] == ("scripts", ".")


def test_de_frontend_meet_met_vitest_related(nep, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "WORTEL", tmp_path)
    assert s.meet_frontend(["frontend/lib/a.ts"], tmp_path) == (None, "geen node_modules (npm ci --ignore-scripts)")
    (tmp_path / "frontend" / "node_modules").mkdir(parents=True)
    nep.stdout = " Test Files  1 passed (1)\n      Tests  4 passed (4)\n"
    meting, uitleg = s.meet_frontend(["frontend/lib/a.ts"], tmp_path)
    opdracht = nep.opdrachten[0][0]
    assert opdracht[:4] == ["npx", "vitest", "related", "--run"] and opdracht[-1] == "lib/a.ts"
    assert "--coverage.include=lib/a.ts" in opdracht and "--coverage.reportOnFailure=true" in opdracht
    assert meting["bron"] == "frontend" and uitleg == "Test Files  1 passed (1) · Tests  4 passed (4)"
    nep.maak = False
    assert s.meet_frontend(["frontend/lib/a.ts"], tmp_path / "leeg")[0] is None


def test_per_onderdeel_de_juiste_meting(nep, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "python_tests", lambda map_, paden, gewijzigd: ["tests/test_x.py"])
    for naam, paden in (("api", ["api/app/a.py"]), ("scripts", ["scripts/a.py"])):
        uit = s.meet_onderdeel(naam, paden, {}, tmp_path)
        assert uit["bestanden"] == [] and not uit["mislukt"] and uit["uitleg"].endswith(" s)")


def test_main_meet_en_geeft_de_uitkomst(monkeypatch, capsys):
    monkeypatch.setattr(s, "standaardbasis", lambda: "abc")
    monkeypatch.setattr(s, "gewijzigde_regels", lambda basis: {"api/app/a.py": {1, 2}, "docs/x.md": {1}})
    meting = {"uitleg": "x", "mislukt": False, "bestanden": [{"bestand": "api/app/a.py", "regels": 2, "ongedekt": [2]}]}
    gemeten = []
    monkeypatch.setattr(s, "meet_onderdeel", lambda naam, paden, g, tmp: gemeten.append((naam, paden)) or meting)
    assert s.main([]) == 1
    assert gemeten == [("api", ["api/app/a.py"])]
    assert "50.0%" in capsys.readouterr().out
    assert s.main(["--waarschuw"]) == 0


# ── rekenen ─────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_de_dekking_telt_alleen_uitvoerbare_gewijzigde_regels():
    meting = {"per_bestand": {
        "api/app/a.py": {"regels": {1, 2, 3, 10}, "ongedekt": {3, 10}},
        "api/app/b.py": {"regels": {5}, "ongedekt": set()},
    }}
    gewijzigd = {"api/app/a.py": {2, 3, 4}, "api/app/b.py": {9}, "api/app/c.py": {1}}
    uit = s.nieuwe_dekking(meting, gewijzigd, ["api/app/a.py", "api/app/b.py", "api/app/c.py"])
    # b.py: geen uitvoerbare gewijzigde regel; c.py: geen meetdata, daar zeggen we niets over.
    assert uit == [{"bestand": "api/app/a.py", "regels": 2, "ongedekt": [3]}]
    assert s.nieuwe_dekking(None, gewijzigd, ["api/app/a.py"]) == []
    assert s.totaal(uit) == (2, 1, 50.0)
    assert s.totaal([]) == (0, 0, None)


def test_het_rapport_en_de_grens():
    onder = {"api": {"uitleg": "1 testbestand", "bestanden": [
        {"bestand": "api/app/a.py", "regels": 10, "ongedekt": [3, 4, 5]}]}}
    tekst, gehaald = s.tekst(onder)
    assert not gehaald
    assert "70.0%" in tekst and "≥ 80%" in tekst and "api/app/a.py: 3 van 10 zonder test – regels 3-5" in tekst
    tekst, gehaald = s.tekst({"api": {"uitleg": "", "bestanden": [
        {"bestand": "api/app/a.py", "regels": 5, "ongedekt": [1]}]}})
    assert gehaald and "✓" in tekst
    assert s.tekst({})[1], "zonder meetbare regels houdt het script niets tegen"


def test_een_mislukte_meting_is_geen_groen_licht():
    tekst, gehaald = s.tekst({"api": {"uitleg": "geen meting (kapot)", "bestanden": [], "mislukt": True}})
    assert gehaald, "een kapotte meting blokkeert niet"
    assert "niet gemeten" in tekst


# ── dezelfde grens als de gate, en de hook ──────────────────────────────────────────────────────────────────────────


def test_de_grens_is_die_van_de_gate():
    plan = (WORTEL / "docs" / "architectuur" / "plan-sonarqube.md").read_text(encoding="utf-8")
    assert "≥ 80% dekking op nieuwe code" in plan
    assert s.GRENS == 80.0


def test_de_lock_van_het_script_volgt_zijn_kop():
    kop = re.search(r"^# dependencies = \[(.*)\]$", (WORTEL / "scripts/sonar_lokaal.py").read_text(encoding="utf-8"), re.M)
    gevraagd = sorted(d.strip().strip('"') for d in kop.group(1).split(","))
    lock = tomllib.loads((WORTEL / "scripts/sonar_lokaal.py.lock").read_text(encoding="utf-8"))
    vastgelegd = sorted(f"{r['name']}{r['specifier']}" for r in lock["manifest"]["requirements"])
    assert gevraagd == vastgelegd, f"draai `uv lock --script scripts/sonar_lokaal.py`: kop {gevraagd}, lock {vastgelegd}"


def test_de_hook_meet_na_de_snelle_poort_en_blokkeert_niet():
    snel = HOOK.index("| scripts/snelle_poort.sh")
    meting = HOOK.index("scripts/sonar_lokaal.py --waarschuw")
    overslaan = HOOK.index('if [ -n "${SKIP_HOOK:-}" ]')
    assert snel < meting < overslaan, "de meting draait na de snelle poort, ook met SKIP_HOOK=1"
    assert "SKIP_SONAR" in HOOK, "uitzetten kan los van de rest"


def test_pytest_staat_overal_vast_op_de_versie_van_de_lock(tmp_path):
    """Codereview I9 (dec 2026): `--with pytest` buiten een project nam de nieuwste pytest, niet die van de poort."""
    versie = re.search(r'^name = "pytest"\nversion = "([^"]+)"$',
                       (WORTEL / "api" / "uv.lock").read_text(encoding="utf-8"), re.MULTILINE).group(1)
    assert s.pytest_versie() == f"pytest=={versie}"
    assert s.pytest_versie(tmp_path / "geen.lock") == "pytest"
    # Iets anders dan cijfers gaat nooit de opdracht in.
    vals = tmp_path / "vals.lock"
    vals.write_text('[[package]]\nname = "pytest"\nversion = "1.0; rm -rf /"\n', encoding="utf-8")
    assert s.pytest_versie(vals) == "pytest"
    for naam in ("snelle_poort.sh", "kruistests.sh"):
        script = (WORTEL / "scripts" / naam).read_text(encoding="utf-8")
        assert "--with pytest " not in script, f"{naam}: pytest zonder versie"
        assert '--with "$PYTEST"' in script, naam
        regels = [r for r in script.splitlines() if r.startswith(("pytest_versie=", "PYTEST="))]
        uit = subprocess.run(["bash", "-c", "\n".join([*regels, 'printf %s "$PYTEST"'])], cwd=WORTEL,
                             capture_output=True, text=True, check=True).stdout
        assert uit == f"pytest=={versie}", naam
