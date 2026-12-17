"""SonarQube Cloud in de poort (job `sonar`, `scripts/sonar_dekking.py`, `sonar-project.properties`).

De quality gate is sinds fase F7 (1 dec 2026) een poort. Wat stil mis kan gaan: `poort` die niet op Sonar wacht (dan is
de gate een rapport zonder dat iemand dat besloot), een scan die niet op de gate wacht (dan is de job groen terwijl de
gate rood is), een rapport dat de scanner niet vindt, of paden die Sonar niet op een bestand kan leggen (dan staat
alles op 0% terwijl er gemeten is: Sonar meldt dat alleen als waarschuwing). Alleen de standaardbibliotheek.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from routeboek import WORTEL

sys.path.insert(0, str(WORTEL / "scripts"))
import sonar_dekking  # noqa: E402
from test_poort_parallel import JOBS, RAPPORT, TEKST  # noqa: E402

JOB = JOBS["sonar"]
PROPERTIES = (WORTEL / "sonar-project.properties").read_text(encoding="utf-8")
#: De job die de meting van een Python-onderdeel maakt, als die niet naar het onderdeel heet.
JOB_VAN = {"scripts": "kruistests"}


def _stappen(job: str) -> list[str]:
    return re.split(r"^      - ", job.partition("\n    steps:\n")[2], flags=re.M)[1:]


def test_de_quality_gate_is_een_poort():
    assert "sonar" not in RAPPORT
    assert "sonar" in re.search(r"^    needs: \[(.*)\]\s*$", JOBS["poort"], re.M).group(1)
    scan = next(s for s in _stappen(JOB) if "sonarqube-scan-action@" in s)
    # Op een PR wachten (anders is de job groen bij een rode gate); op master is de gate een meting.
    assert "-Dsonar.qualitygate.wait=${{ github.event_name == 'pull_request' }}" in scan
    assert "continue-on-error" not in scan
    assert "if: env.SONAR_TOKEN != ''" in scan, "zonder token (fork, Dependabot) slaat de scan zich over"


def test_alleen_de_voorbereiding_mag_falen():
    for stap in _stappen(JOB)[1:]:
        if "sonarqube-scan-action@" not in stap:
            assert "continue-on-error: true" in stap, f"deze stap mag niet falen: {stap.splitlines()[0]}"


def test_de_trivy_scan_is_een_rapport_en_komt_voor_de_omzetting():
    stappen = _stappen(JOB)
    trivy = next(i for i, s in enumerate(stappen) if "trivy-action@" in s)
    omzetting = next(i for i, s in enumerate(stappen) if "scripts/sonar_dekking.py" in s)
    assert trivy < omzetting, "het script neemt het SARIF-rapport mee in de scannerargumenten"
    assert "exit-code" not in stappen[trivy]
    assert "output: dekking/trivy.sarif" in stappen[trivy] and "format: sarif" in stappen[trivy]
    assert "limit-severities-for-sarif: true" in stappen[trivy], "anders staan ook MEDIUM en LOW in de SARIF"
    overgeslagen = re.search(r"skip-dirs: (.*)", stappen[trivy]).group(1).split(",")
    for map_ in overgeslagen:
        assert f"  {map_}/**," in PROPERTIES, f"Trivy slaat {map_} over, maar Sonar analyseert hem wel"
    assert "docs" in overgeslagen


def test_sonar_draait_na_alle_testjobs_ook_op_master():
    nodig = {n.strip() for n in re.search(r"^    needs: \[(.*)\]\s*$", JOB, re.M).group(1).split(",")}
    assert nodig == {"raakt", "kruistests", "mcp-tools", "frontend", "frontend-browser", "graph-qa", "api", "bwb-import"}
    kop = TEKST.partition("\njobs:\n")[0]
    assert re.search(r"^  push:\n    branches: \[master\]", kop, re.M), "master krijgt anders geen volledige meting"
    assert 'github.event_name }}" = push' in JOBS["raakt"], "op een push draaien alle suites"


def test_elk_onderdeel_bewaart_zijn_meting_waar_het_script_zoekt():
    for naam in sonar_dekking.PYTHON:
        job = JOBS[JOB_VAN.get(naam, naam)]
        upload = next(s for s in _stappen(job) if "name: dekking-" in s)
        assert re.search(r"^          path: dekking$", upload, re.M), naam
        if naam in JOB_VAN:
            continue
        assert f'"$GITHUB_WORKSPACE/dekking/{naam}/' in job and "--cov --cov-report=" in job, naam
        assert f'--junitxml="$GITHUB_WORKSPACE/dekking/{naam}/junit-{naam}-' in job, naam
        assert "-o junit_family=xunit1" in job, naam
    assert "KRUIS_DEKKING: ${{ github.workspace }}/dekking" in JOBS["kruistests"]
    kruis = (WORTEL / "scripts" / "kruistests.sh").read_text(encoding="utf-8")
    assert '"$KRUIS_DEKKING/scripts/scripts-1.coverage"' in kruis and '"$KRUIS_DEKKING/scripts/junit-scripts-1.xml"' in kruis
    bron = (WORTEL / "scripts" / "dekking.coveragerc").read_text(encoding="utf-8").split("source =", 1)[1]
    assert {"scripts", "deploy/azure"} <= {r.strip() for r in bron.split("relative_files", 1)[0].splitlines()}
    assert 'cp coverage/coverage-final.json coverage/lcov.info "$GITHUB_WORKSPACE/dekking/frontend/"' in JOBS["frontend"]
    assert '-f json -o "$GITHUB_WORKSPACE/dekking/frontend/eslint.json"' in JOBS["frontend"]
    assert 'naam="${map#tools/wetsanalyse-}"' in JOBS["mcp-tools"]
    for naam, map_ in sonar_dekking.LCOV.items():
        if naam != "frontend":
            assert (WORTEL / map_).name == f"wetsanalyse-{naam}", naam
            assert "--test-reporter-destination=lcov.info" in (WORTEL / map_ / "package.json").read_text(encoding="utf-8")
    assert '"lcovonly"' in (WORTEL / "frontend" / "vitest.config.ts").read_text(encoding="utf-8")


def test_de_browserregressie_meet_zijn_dekking_per_shard():
    """Plan SonarQube G2: de preload meet in elke shard, de LCOV gaat als eigen artefact mee, en het script voegt hem bij
    de frontend. Een stap die de dekking maakt of bewaart mag nooit de shard laten falen."""
    job = JOBS["frontend-browser"]
    stappen = _stappen(job)
    test = next(s for s in stappen if "browsertests.mjs" in s)
    assert "BROWSERDEKKING=/tmp/browserdekking" in test
    assert 'NODE_OPTIONS="--import $GITHUB_WORKSPACE/scripts/browserdekking.mjs' in test
    assert "npm run dev" in test.split("BROWSERDEKKING=")[0], "next dev zelf draait zonder de preload"
    lcov = next(s for s in stappen if "browserdekking.mjs lcov" in s)
    assert '/tmp/browserdekking "$GITHUB_WORKSPACE/dekking/frontend-browser/lcov-${{ matrix.shard }}.info"' in lcov
    upload = next(s for s in stappen if "name: dekking-frontend-browser-${{ matrix.shard }}" in s)
    assert re.search(r"^          path: dekking$", upload, re.M)
    for stap in (lcov, upload):
        assert "if: always()" in stap and "continue-on-error: true" in stap
    assert stappen.index(test) < stappen.index(lcov) < stappen.index(upload)
    assert sonar_dekking.LCOV_ERBIJ == {"frontend": ("frontend-browser",)}
    # De preload zelf telt mee in Sonar (scripts/ staat niet in de uitsluitingen): zijn test draait in vitest.
    vitest = (WORTEL / "frontend" / "vitest.config.ts").read_text(encoding="utf-8")
    assert '"../scripts/browserdekking.mjs"' in vitest and "allowExternal: true" in vitest
    assert (WORTEL / "frontend" / "lib" / "browserdekking.test.ts").is_file()
    pakket = (WORTEL / "frontend" / "package.json").read_text(encoding="utf-8")
    assert re.search(r'"monocart-coverage-reports": "\d+\.\d+\.\d+"', pakket), "gepind, zonder ^ of ~"


def test_de_rapporten_gaan_absoluut_mee_als_scannerargumenten():
    """De scanner deelt de repo op in modules en leest een relatief pad per module; in de properties staan ze dus niet."""
    assert "uv run --locked --no-build scripts/sonar_dekking.py --dekking dekking --uit sonar-dekking" in JOB
    assert "cat sonar-dekking/scanner.args" in JOB
    scan = next(s for s in _stappen(JOB) if "sonarqube-scan-action@" in s)
    assert "${{ steps.args.outputs.rapporten }}" in scan
    for eigenschap in (*sonar_dekking.EIGENSCHAPPEN, "sonar.sources", "sonar.tests", "sonar.test.inclusions"):
        assert not re.search(rf"^{re.escape(eigenschap)}=", PROPERTIES, re.M), f"{eigenschap} hoort niet in de properties"


def test_de_reikwijdte_staat_in_de_uitsluitingen():
    uitgesloten = re.search(r"^sonar\.exclusions=\\\n((?:  .*\n)+)", PROPERTIES, re.M).group(1)
    for patroon in ("docs/**", ".claude/**", "dekking/**", "sonar-dekking/**", "**/tests/**"):
        assert f"  {patroon}," in uitgesloten or uitgesloten.rstrip().endswith(f"  {patroon}"), patroon


def test_bronmodel_meet_mee_waar_hij_getest_wordt():
    for naam, map_ in sonar_dekking.PYTHON.items():
        if naam in JOB_VAN:
            continue
        config = tomllib.loads((WORTEL / map_ / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["coverage"]
        assert config["run"]["relative_files"] is True, naam
        assert config["run"]["source_pkgs"] == ["bronmodel"], naam
        repo, geinstalleerd = config["paths"]["bronmodel"]
        assert (WORTEL / map_ / repo).resolve() == WORTEL / "packages" / "bronmodel" / "bronmodel", naam
        assert geinstalleerd == "*/site-packages/bronmodel", naam


def test_de_lock_van_het_script_volgt_zijn_kop():
    kop = re.search(r"^# dependencies = \[(.*)\]$", (WORTEL / "scripts/sonar_dekking.py").read_text(encoding="utf-8"), re.M)
    gevraagd = sorted(d.strip().strip('"') for d in kop.group(1).split(","))
    lock = tomllib.loads((WORTEL / "scripts/sonar_dekking.py.lock").read_text(encoding="utf-8"))
    vastgelegd = sorted(f"{r['name']}{r['specifier']}" for r in lock["manifest"]["requirements"])
    assert gevraagd == vastgelegd, f"draai `uv lock --script scripts/sonar_dekking.py`: kop {gevraagd}, lock {vastgelegd}"


# ── de herschrijfregels ─────────────────────────────────────────────────────────────────────────────────────────────

WORTEL_CI = Path("/repo")

COBERTURA = """<?xml version="1.0" ?>
<coverage version="7.17.4"><sources><source>/ergens/api</source></sources>
<packages><package name="app"><classes>
<class name="main.py" filename="app/main.py"><lines><line number="1" hits="1"/></lines></class>
<class name="b.py" filename="../packages/bronmodel/bronmodel/b.py"><lines/></class>
<class name="x.py" filename="/repo/api/app/x.py"><lines/></class>
<class name="y.py" filename="/elders/y.py"><lines/></class>
</classes></package></packages></coverage>"""


def test_cobertura_paden_vanaf_de_projectroot():
    uit = sonar_dekking.herschrijf_cobertura(COBERTURA, "api", WORTEL_CI)
    assert re.findall(r'filename="([^"]*)"', uit) == [
        "api/app/main.py", "packages/bronmodel/bronmodel/b.py", "api/app/x.py", "/elders/y.py"]
    assert re.findall(r"<source>(.*?)</source>", uit) == ["/repo"]


def test_cobertura_zonder_bronnen_krijgt_de_projectroot():
    uit = sonar_dekking.herschrijf_cobertura("<coverage><packages></packages></coverage>", ".", WORTEL_CI)
    assert "<sources><source>/repo</source></sources><packages>" in uit


def test_junit_paden_absoluut():
    xml = '<testsuite><testcase classname="tests.test_a" file="tests/test_a.py" name="t"/></testsuite>'
    uit = sonar_dekking.herschrijf_junit(xml, "tools/bwb-import", WORTEL_CI)
    assert 'file="/repo/tools/bwb-import/tests/test_a.py"' in uit


def test_lcov_paden_absoluut():
    lcov = "TN:\nSF:/repo/frontend/lib/a.ts\nDA:1,1\nend_of_record\nSF:lib/b.ts\nend_of_record\nSF:src\\c.ts\nSF:/elders/d.ts\n"
    uit = sonar_dekking.herschrijf_lcov(lcov, "frontend", WORTEL_CI)
    assert re.findall(r"^SF:(.*)$", uit, re.M) == [
        "/repo/frontend/lib/a.ts", "/repo/frontend/lib/b.ts", "/repo/frontend/src/c.ts", "/elders/d.ts"]
    assert "DA:1,1" in uit


def test_lcov_samenvoegen_telt_per_bestand_en_regel_op():
    a = "TN:\nSF:/r/a.ts\nFN:1,f\nFNDA:0,f\nBRDA:2,0,0,-\nBRDA:2,0,1,1\nDA:1,0\nDA:2,3\nend_of_record\n"
    b = ("TN:\nSF:/r/a.ts\nFN:1,f\nFNDA:2,f\nBRDA:2,0,0,4\nBRDA:2,0,1,-\nDA:1,1\nDA:3,0\nend_of_record\n"
         "SF:/r/b.ts\nDA:1,1\nend_of_record\nDA:9,9\n")
    uit = sonar_dekking.voeg_lcov_samen([a, b])
    a_rec, b_rec = uit.split("end_of_record\n")[:2]
    assert re.findall(r"^DA:.*$", a_rec, re.M) == ["DA:1,1", "DA:2,3", "DA:3,0"]
    assert "LF:3" in a_rec and "LH:2" in a_rec
    assert re.findall(r"^BRDA:.*$", a_rec, re.M) == ["BRDA:2,0,0,4", "BRDA:2,0,1,1"]
    assert "BRF:2" in a_rec and "BRH:2" in a_rec
    assert "FNDA:2,f" in a_rec and "FNF:1" in a_rec and "FNH:1" in a_rec
    assert "SF:/r/b.ts" in b_rec and "DA:9" not in uit, "een regel buiten een record telt niet"
    assert "BRDA:1,0,0,2" in sonar_dekking.voeg_lcov_samen(["SF:x\nBRDA:1,0,0,1\n", "SF:x\nBRDA:1,0,0,1\n"])


def test_een_nooit_geladen_bestand_trekt_een_gemeten_bestand_niet_omlaag():
    """vitest meldt een component dat het nooit laadde met al zijn regels op 0 (ook regels die de browser geen code
    vindt); de browserregressie raakte het wel. Dan telt alleen de meting die het bestand raakte."""
    vitest = "SF:/r/K.tsx\nDA:1,0\nDA:2,0\nDA:3,0\nend_of_record\nSF:/r/L.tsx\nDA:1,0\nend_of_record\n"
    browser = "SF:/r/K.tsx\nDA:2,1\nDA:3,0\nend_of_record\n"
    k, l_ = sonar_dekking.voeg_lcov_samen([vitest, browser]).split("end_of_record\n")[:2]
    assert re.findall(r"^DA:.*$", k, re.M) == ["DA:2,1", "DA:3,0"]
    assert re.findall(r"^DA:.*$", l_, re.M) == ["DA:1,0"], "nergens geraakt: dan blijft het record staan"


def test_de_frontend_neemt_de_shards_van_de_browserregressie_mee(tmp_path, monkeypatch):
    monkeypatch.setattr(sonar_dekking, "WORTEL", WORTEL_CI)
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "lcov.info").write_text("SF:/repo/frontend/lib/a.ts\nDA:1,0\nend_of_record\n", encoding="utf-8")
    (tmp_path / "frontend-browser").mkdir()
    for n, hits in ((1, 0), (2, 5)):
        (tmp_path / "frontend-browser" / f"lcov-{n}.info").write_text(
            f"SF:lib/a.ts\nDA:1,{hits}\nend_of_record\nSF:components/K.tsx\nDA:4,1\nend_of_record\n", encoding="utf-8")
    tekst = sonar_dekking.lcov_rapport("frontend", "frontend", tmp_path, tmp_path).read_text(encoding="utf-8")
    assert re.findall(r"^SF:(.*)$", tekst, re.M) == ["/repo/frontend/lib/a.ts", "/repo/frontend/components/K.tsx"]
    assert "DA:1,5" in tekst and "DA:4,2" in tekst
    # Alleen de browserregressie (de PR raakte vitest niet, of die job faalde): ook dan een rapport.
    (tmp_path / "frontend" / "lcov.info").unlink()
    alleen = sonar_dekking.lcov_rapport("frontend", "frontend", tmp_path, tmp_path).read_text(encoding="utf-8")
    assert "SF:/repo/frontend/components/K.tsx" in alleen


# ── de omzetting, met een nagebootste coverage en ruff ──────────────────────────────────────────────────────────────

def _klaar(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


@pytest.fixture
def meting(tmp_path, monkeypatch):
    """Een `dekking/` zoals de poort hem samenvoegt, en een nagebootste `python -m coverage|ruff`."""
    dekking, uit = tmp_path / "dekking", tmp_path / "uit"
    (dekking / "api").mkdir(parents=True)
    (dekking / "api" / "api-1.coverage").write_text("data", encoding="utf-8")
    (dekking / "api" / "junit-api-1.xml").write_text(
        '<?xml version="1.0"?><testsuites><testsuite name="pytest"><testcase file="tests/test_a.py"/></testsuite>'
        "</testsuites>", encoding="utf-8")
    (dekking / "frontend").mkdir()
    (dekking / "frontend" / "lcov.info").write_text("SF:lib/a.ts\nend_of_record\n", encoding="utf-8")
    (dekking / "frontend" / "eslint.json").write_text("[]", encoding="utf-8")
    (dekking / "trivy.sarif").write_text("{}", encoding="utf-8")
    (dekking / "api" / "mypy.txt").write_text(  # de typecheck staat in hetzelfde artefact, maar gaat niet naar Sonar
        'app/a.py:3:5: error: Incompatible return value type (got "str", expected "int")  [return-value]\n',
        encoding="utf-8")
    aanroepen = []

    def python(*args, cwd):
        aanroepen.append((args, cwd))
        if args[:2] == ("coverage", "xml"):
            Path(args[args.index("-o") + 1]).write_text(COBERTURA, encoding="utf-8")
        if args[0] == "ruff":
            Path(args[args.index("-o") + 1]).write_text("[]", encoding="utf-8")
        return _klaar()

    monkeypatch.setattr(sonar_dekking, "_python", python)
    monkeypatch.setattr(sonar_dekking, "WORTEL", WORTEL_CI)
    return dekking, uit, aanroepen


def test_de_omzetting_levert_elk_rapport_en_de_scannerargumenten(meting, capsys):
    dekking, uit, aanroepen = meting
    assert sonar_dekking.main(["--dekking", str(dekking), "--uit", str(uit)]) == 0
    assert {p.name for p in uit.iterdir()} == {
        "api.xml", "junit", "junit.xml", "frontend.lcov", "eslint.json", "trivy.sarif", "ruff.json", "scanner.args"}
    assert 'filename="api/app/main.py"' in (uit / "api.xml").read_text(encoding="utf-8")
    assert 'file="/repo/api/tests/test_a.py"' in (uit / "junit" / "junit-api-1.xml").read_text(encoding="utf-8")
    combine = next(a for a in aanroepen if a[0][:2] == ("coverage", "combine"))
    assert combine[1] == WORTEL_CI / "api", "coverage draait vanuit de map van het onderdeel"
    args = (uit / "scanner.args").read_text(encoding="utf-8").split()
    eigenschappen = {a.split("=", 1)[0].removeprefix("-D") for a in args}
    assert eigenschappen == set(sonar_dekking.EIGENSCHAPPEN)
    assert all(Path(a.split("=", 1)[1].split(",")[0]).is_absolute() for a in args)
    assert f"-Dsonar.python.xunit.reportPath={(uit / 'junit.xml').as_posix()}" in args
    samen = (uit / "junit.xml").read_text(encoding="utf-8")
    assert samen.count("<testsuite ") == 1 and samen.rstrip().endswith("</testsuites>")
    assert "graph-qa: niet gemeten" in capsys.readouterr().out


def test_relatieve_paden_worden_absoluut(meting, monkeypatch):
    """De poort geeft `--dekking dekking --uit sonar-dekking` relatief aan de projectroot, en coverage draait vanuit de
    map van het onderdeel. Het script maakt de paden absoluut, anders vindt `coverage combine` niets."""
    dekking, _, aanroepen = meting
    monkeypatch.chdir(dekking.parent)
    assert sonar_dekking.main(["--dekking", "dekking", "--uit", "sonar-dekking"]) == 0
    combine = next(a for a in aanroepen if a[0][:2] == ("coverage", "combine"))
    bestanden = [a for a in combine[0] if a.endswith(".coverage") and not a.startswith("--")]
    assert bestanden and all(Path(p).is_absolute() for p in bestanden)


def test_een_fout_van_coverage_of_ruff_wordt_gemeld_en_de_rest_gaat_door(meting, monkeypatch, capsys):
    dekking, uit, _ = meting
    monkeypatch.setattr(sonar_dekking, "_python", lambda *a, cwd: _klaar(1, stdout="No data to combine"))
    assert sonar_dekking.main(["--dekking", str(dekking), "--uit", str(uit)]) == 1
    fout = capsys.readouterr().err
    assert "coverage combine: No data to combine" in fout and "ruff: No data to combine" in fout
    assert (uit / "frontend.lcov").is_file() and (uit / "scanner.args").is_file()


def test_zonder_meting_geen_rapport_en_geen_argument(tmp_path):
    assert sonar_dekking.python_rapport("api", "api", tmp_path, tmp_path) is None
    assert sonar_dekking.lcov_rapport("frontend", "frontend", tmp_path, tmp_path) is None
    assert sonar_dekking.kopie(tmp_path / "eslint.json", tmp_path) is None
    assert sonar_dekking.junit_rapporten("api", "api", tmp_path, tmp_path) == []
    assert sonar_dekking.junit_samenvoegen(tmp_path) is None
    assert sonar_dekking.scannerargumenten(tmp_path) == []


def test_mypy_is_alleen_een_rapport_en_telt_niet_in_de_gate():
    """Besluit gebruiker 2 dec 2026 (review van PR #2026): de typefouten staan in het kwaliteitsrapport, niet in Sonar.
    Anders maakt een bestaande typefout op een gewijzigde regel de verplichte quality gate rood."""
    assert not any("mypy" in e for e in sonar_dekking.EIGENSCHAPPEN)
    assert "mypy" not in JOB and "typecheck" not in JOB
    assert "mypy" not in PROPERTIES
