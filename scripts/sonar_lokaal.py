# /// script
# requires-python = ">=3.11"
# dependencies = ["coverage==7.17.4"]
# ///
"""De dekking op nieuwe code, vóór de push: de conditie van de quality gate die een PR het vaakst rood maakt.

Waarom: de job `sonar` van de poort wacht op de quality gate van SonarQube Cloud (*Sonar way*), en die eist ≥ 80% dekking
op nieuwe code. Van de rode sonar-jobs op 1 en 2 dec 2026 (acht runs, vijf PR's) faalde elke keer die conditie (53–79%),
twee keer samen met de security rating; de andere condities (issues, duplicatie, hotspots) geen enkele keer. Dat zie je
pas na alle testjobs, ±15 minuten na de push. Dit script meet het in seconden tot twee minuten (de api-tests
zijn het traagst: een app per test).

Wat het doet:

1. de gewijzigde regels ten opzichte van de merge-base met origin/master, ook niet-gecommit werk (zoals
   `scripts/kwaliteit.py`);
2. alleen de bestanden die Sonar in de dekking telt: de uitsluitingen uit `sonar-project.properties`
   (`sonar.exclusions` en `sonar.coverage.exclusions`), en alleen de onderdelen met een lokale meting (api, graph-qa,
   bwb-import, frontend, en `scripts/` via de kruistests);
3. per onderdeel de tests die bij de wijziging horen, met dekking: in de frontend `vitest related` (vitest volgt de
   imports), in Python de gewijzigde testbestanden plus de tests die een gewijzigde module bij naam noemen;
4. het percentage gedekte uitvoerbare regels onder de gewijzigde regels, met per bestand de regels zonder test.

Een benadering, en bewust aan de strenge kant: alleen de tests die bij de wijziging horen draaien (de poort draait alles),
zonder database (tests die Postgres vragen slaan zich over), en de browserregressie telt niet mee (in de poort wel, voor
de frontend). Sonar telt bij TypeScript ook de takken van een conditie; hier alleen regels. Haalt dit script 80%, dan haalt
de gate het vrijwel altijd; zakt het eronder, kijk dan naar de regels in de lijst.

Gebruik, vanuit de projectroot (uv leest de versies uit de kop):

    uv run scripts/sonar_lokaal.py              meet en rapporteer; exit 1 onder de grens
    uv run scripts/sonar_lokaal.py --waarschuw  idem, maar altijd exit 0 (de pre-push-hook)
    --basis REF     waartegen vergeleken wordt (standaard: de merge-base met origin/master)

De andere condities van de gate dekt de poort al eerder af: ruff (met bandit) en ESLint draaien in de hook en in het
kwaliteitsrapport. Een security hotspot (zoals `Math.random`) en duplicatie meet alleen Sonar zelf.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kwaliteit import (  # noqa: E402
    WORTEL,
    bereiken,
    frontend_dekking,
    gewijzigde_regels,
    python_dekking,
    standaardbasis,
)

#: De grens van de quality gate *Sonar way* op nieuwe code (besluit gebruiker 1 dec 2026, plan-sonarqube.md F7).
GRENS = 80.0
#: De onderdelen met een lokale meting: naam → map. Python meet met pytest-cov, de frontend met vitest.
PYTHON = {"api": "api", "graph-qa": "tools/graph-qa", "bwb-import": "tools/bwb-import"}
#: De extra's waarmee de poort de suite draait; `nlp` (spaCy) laten we weg, de tests die hem vragen slaan zich over.
EXTRAS = {"api": ("dev",), "graph-qa": ("dev", "mcp"), "bwb-import": ("dev",)}
FRONTEND = "frontend"
#: De bronbestanden die Sonar in de dekking telt.
BRON = re.compile(r"\.(py|ts|tsx|mjs)$")
#: Dezelfde versie als de poort.
PYTEST_COV = "pytest-cov==7.1.0"


def pytest_versie(lock: Path = WORTEL / "api" / "uv.lock") -> str:
    """pytest op de versie uit de lock van de api, zoals `scripts/kruistests.sh` en `scripts/snelle_poort.sh` hem
    pinnen; zonder lock of zonder pytest erin onvast."""
    try:
        m = re.search(r'^name = "pytest"\nversion = "(\d+(?:\.\d+){0,3})"$', lock.read_text(encoding="utf-8"), re.MULTILINE)
    except OSError:
        m = None
    # Alleen cijfers: de versie gaat een opdracht in, dus opnieuw opgebouwd uit getallen en niet als tekst uit het bestand.
    return "pytest==" + ".".join(str(int(d)) for d in m.group(1).split(".")) if m else "pytest"

#: Zoveel testbestanden mogen een module bij naam noemen voordat we ze niet meer allemaal draaien.
MAX_NOEMERS = 8


# ── welke bestanden Sonar telt ──────────────────────────────────────────────────────────────────────────────────────


def lees_properties(tekst: str) -> dict[str, str]:
    """`sonar-project.properties`: sleutel=waarde, met `\\` als regelvoortzetting en `#` als commentaar."""
    uit: dict[str, str] = {}
    regels = iter(tekst.splitlines())
    for regel in regels:
        regel = regel.strip()
        if not regel or regel.startswith("#") or "=" not in regel:
            continue
        while regel.endswith("\\"):
            regel = regel[:-1] + next(regels, "").strip()
        sleutel, _, waarde = regel.partition("=")
        uit[sleutel.strip()] = waarde.strip()
    return uit


def patroon(glob: str) -> re.Pattern[str]:
    """Een Sonar-patroon (`**/tests/**`, `frontend/lib/x.ts`) als reguliere expressie op een pad vanaf de projectroot."""
    uit, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            uit, i = uit + "(?:.*/)?", i + 3
        elif glob.startswith("**", i):
            uit, i = uit + ".*", i + 2
        elif glob[i] == "*":
            uit, i = uit + "[^/]*", i + 1
        elif glob[i] == "?":
            uit, i = uit + "[^/]", i + 1
        else:
            uit, i = uit + re.escape(glob[i]), i + 1
    return re.compile(uit + r"\Z")


def uitsluitingen(tekst: str) -> list[re.Pattern[str]]:
    props = lees_properties(tekst)
    globs = [g.strip() for sleutel in ("sonar.exclusions", "sonar.coverage.exclusions")
             for g in props.get(sleutel, "").split(",") if g.strip()]
    return [patroon(g) for g in globs]


def telt_mee(pad: str, uit: list[re.Pattern[str]]) -> bool:
    return bool(BRON.search(pad)) and not any(p.match(pad) for p in uit)


def per_onderdeel(paden: list[str]) -> dict[str, list[str]]:
    """De meetbare paden per onderdeel; de rest (de MCP-tools, deploy/) meet dit script niet. `bronmodel` meet mee in de
    api, zoals in de poort (`source_pkgs` in `[tool.coverage.run]`); `scripts/` in de kruistests."""
    uit: dict[str, list[str]] = {}
    for pad in paden:
        for naam, map_ in (*PYTHON.items(), ("api", "packages/bronmodel"), ("scripts", "scripts"), ("frontend", FRONTEND)):
            if pad.startswith(map_ + "/"):
                if naam == "frontend" or pad.endswith(".py"):
                    uit.setdefault(naam, []).append(pad)
                break
    return uit


# ── welke tests erbij horen ─────────────────────────────────────────────────────────────────────────────────────────


def modulenaam(pad: str) -> str:
    """De naam waarmee een test de module noemt: de bestandsnaam, of de map bij een `__init__.py`."""
    p = Path(pad)
    return p.parent.name if p.stem == "__init__" else p.stem


def python_tests(map_: str, gewijzigd: list[str], alle: dict[str, set[int]]) -> list[str]:
    """De tests bij een wijziging, paden relatief aan de map van het onderdeel: de gewijzigde testbestanden, en per
    gewijzigde module de testbestanden met de modulenaam in hun naam (`test_documenten_tekst.py` bij `documenten`).
    Levert dat niets op of te veel, dan de testbestanden die hem bij naam noemen, maar alleen als dat er weinig zijn
    (`MAX_NOEMERS`): een module als `config` of `db` noemt bijna elke test, en dan draaide hier de hele suite. Zo'n
    module krijgt zijn regels uit de tests die toch al draaien."""
    wortel = WORTEL / map_
    alle_tests = sorted(b.relative_to(WORTEL).as_posix() for b in (wortel / "tests").rglob("test_*.py"))
    tests = {p for p in alle if p in alle_tests}
    for naam in sorted({modulenaam(p) for p in gewijzigd if "/tests/" not in p}):
        bij_naam = [t for t in alle_tests if naam in Path(t).stem]
        if not bij_naam or len(bij_naam) > MAX_NOEMERS:
            woord = re.compile(rf"\b{re.escape(naam)}\b")
            noemers = [t for t in alle_tests if woord.search((WORTEL / t).read_text(encoding="utf-8", errors="replace"))]
            bij_naam = noemers if len(noemers) <= MAX_NOEMERS else []
        tests.update(bij_naam)
    return sorted(p.removeprefix(map_ + "/") for p in tests)


# ── meten ───────────────────────────────────────────────────────────────────────────────────────────────────────────


def meet_python(naam: str, map_: str, tests: list[str], tmp: Path) -> tuple[dict | None, str]:
    """pytest met dekking op de gekozen tests (de bron uit `[tool.coverage.run]` van het onderdeel, dus ook een module
    die geen test importeert telt mee, als 0%). Een rode test stopt de meting niet: de hook en de poort melden die."""
    if tests:
        opdracht = ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--cov", "--cov-report=", *tests]
    else:
        # Geen test raakt de wijziging: coverage op een leeg script, zodat de bron toch gemeten wordt (alles 0%).
        leeg = tmp / "leeg.py"
        leeg.write_text("", encoding="utf-8")
        opdracht = ["python", "-m", "coverage", "run", str(leeg)]
    extras = [a for e in EXTRAS[naam] for a in ("--extra", e)]
    uitleg = f"{len(tests)} testbestand(en)" if tests else "geen test noemt de gewijzigde modules"
    return _meet(naam, map_, ["uv", "run", "--frozen", *extras, "--with", PYTEST_COV, *opdracht], tmp, uitleg)


def meet_scripts(tmp: Path) -> tuple[dict | None, str]:
    """De scripts in de projectroot: de kruistests (`tests/poort`, ±15 s), zoals `scripts/kruistests.sh` met
    `KRUIS_DEKKING` in de poort."""
    opdracht = ["uv", "run", "--no-project", "--with", pytest_versie(), "--with", PYTEST_COV, "pytest", "-q",
                "-p", "no:cacheprovider", "--cov", "--cov-config=scripts/dekking.coveragerc", "--cov-report=",
                "tests/poort", "--rootdir", "tests/poort"]
    return _meet("scripts", ".", opdracht, tmp, "tests/poort")


def _meet(naam: str, map_: str, opdracht: list[str], tmp: Path, uitleg: str) -> tuple[dict | None, str]:
    data = tmp / f"{naam}.coverage"
    stap = subprocess.run(opdracht, cwd=WORTEL / map_, env={**os.environ, "COVERAGE_FILE": str(data)},
                          capture_output=True, text=True, check=False)
    staart = (stap.stdout.strip().splitlines() or [""])[-1]
    if not data.is_file():
        return None, f"geen meting ({staart or stap.stderr.strip()[-200:]})"
    return python_dekking(naam, map_, [data]), f"{uitleg}: {staart}" if staart else uitleg


def meet_frontend(gewijzigd: list[str], tmp: Path) -> tuple[dict | None, str]:
    """`vitest related`: de tests die (via imports) een gewijzigd bestand raken, met dekking alleen op die bestanden."""
    if not (WORTEL / FRONTEND / "node_modules").is_dir():
        return None, "geen node_modules (npm ci --ignore-scripts)"
    rapport = tmp / "frontend"
    relatief = [p.removeprefix(FRONTEND + "/") for p in gewijzigd]
    stap = subprocess.run(
        ["npx", "vitest", "related", "--run", "--passWithNoTests", "--maxWorkers=2", "--coverage.enabled=true",
         "--coverage.reporter=json", "--coverage.reportOnFailure=true", f"--coverage.reportsDirectory={rapport}",
         *[f"--coverage.include={p}" for p in relatief], *relatief],
        cwd=WORTEL / FRONTEND, capture_output=True, text=True, check=False)
    regels = [r for r in stap.stdout.splitlines() if r.strip().startswith(("Test Files", "Tests"))]
    if not (rapport / "coverage-final.json").is_file():
        return None, f"geen meting ({stap.stderr.strip()[-200:]})"
    # `frontend_dekking` van het kwaliteitsrapport leest `<map>/frontend/coverage-final.json`.
    return frontend_dekking(tmp), " · ".join(r.strip() for r in regels) or "vitest"


# ── rekenen en rapporteren ──────────────────────────────────────────────────────────────────────────────────────────


def nieuwe_dekking(meting: dict | None, gewijzigd: dict[str, set[int]], paden: list[str]) -> list[dict]:
    """Per meetbaar gewijzigd bestand: de uitvoerbare gewijzigde regels en welke daarvan geen test raakt. Een bestand
    zonder meetdata (de meting faalde) laten we weg: daarover zeggen we niets."""
    per_bestand = (meting or {}).get("per_bestand", {})
    uit = []
    for pad in paden:
        if pad not in per_bestand:
            continue
        regels = per_bestand[pad]["regels"] & gewijzigd.get(pad, set())
        if regels:
            ongedekt = sorted(per_bestand[pad]["ongedekt"] & regels)
            uit.append({"bestand": pad, "regels": len(regels), "ongedekt": ongedekt})
    return uit


def totaal(bestanden: list[dict]) -> tuple[int, int, float | None]:
    regels = sum(b["regels"] for b in bestanden)
    gedekt = regels - sum(len(b["ongedekt"]) for b in bestanden)
    return regels, gedekt, (round(100 * gedekt / regels, 1) if regels else None)


def tekst(onderdelen: dict[str, dict], grens: float = GRENS) -> tuple[str, bool]:
    """Het rapport voor de terminal, en of de grens gehaald is. Geen meetbare regels, of een meting die mislukte, houdt
    niets tegen: daarover zegt het script niets, en de poort meet het toch."""
    alle = [b for o in onderdelen.values() for b in o["bestanden"]]
    regels, gedekt, procent = totaal(alle)
    gehaald = procent is None or procent >= grens
    r = []
    if procent is None:
        r.append("Dekking op nieuwe code: geen meetbare gewijzigde regels.")
    else:
        teken = "✓" if gehaald else "✗"
        r.append(f"{teken} Dekking op nieuwe code: {procent}% ({gedekt} van {regels} regels; de gate eist ≥ {grens:g}%).")
    for naam, o in onderdelen.items():
        sub = totaal(o["bestanden"])[2]
        stand = "niet gemeten" if o.get("mislukt") else ("–" if sub is None else f"{sub}%")
        r.append(f"  {naam}: {stand} · {o['uitleg']}")
        for b in o["bestanden"]:
            if b["ongedekt"]:
                r.append(f"    {b['bestand']}: {len(b['ongedekt'])} van {b['regels']} zonder test – "
                         f"regels {bereiken(b['ongedekt'])}")
    if not gehaald:
        r.append("Schrijf een test voor de regels hierboven, of de job `sonar` in de poort wordt rood.")
    return "\n".join(r), gehaald


def meet_onderdeel(naam: str, paden: list[str], gewijzigd: dict[str, set[int]], tmp: Path) -> dict:
    start = time.monotonic()
    if naam == "frontend":
        meting, uitleg = meet_frontend(paden, tmp)
    elif naam == "scripts":
        meting, uitleg = meet_scripts(tmp)
    else:
        map_ = PYTHON[naam]
        meting, uitleg = meet_python(naam, map_, python_tests(map_, paden, gewijzigd), tmp)
    return {"uitleg": f"{uitleg} ({time.monotonic() - start:.0f} s)",
            "bestanden": nieuwe_dekking(meting, gewijzigd, paden), "mislukt": meting is None}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--basis", help="ref om mee te vergelijken (standaard: merge-base met origin/master)")
    p.add_argument("--waarschuw", action="store_true", help="altijd exit 0: alleen melden (de pre-push-hook)")
    args = p.parse_args(argv)

    basis = args.basis or standaardbasis()
    gewijzigd = gewijzigde_regels(basis)
    uit = uitsluitingen((WORTEL / "sonar-project.properties").read_text(encoding="utf-8"))
    meetbaar = per_onderdeel(sorted(p for p in gewijzigd if telt_mee(p, uit)))

    # De onderdelen tegelijk: de api-tests zijn het traagst (een app per test), de rest past ernaast.
    with tempfile.TemporaryDirectory(prefix="sonar-lokaal-") as tmp, ThreadPoolExecutor(max_workers=3) as pool:
        taken = {naam: pool.submit(meet_onderdeel, naam, paden, gewijzigd, Path(tmp)) for naam, paden in meetbaar.items()}
        onderdelen = {naam: taak.result() for naam, taak in taken.items()}

    rapport, gehaald = tekst(onderdelen)
    print(rapport)
    return 0 if gehaald or args.waarschuw else 1


if __name__ == "__main__":
    sys.exit(main())
