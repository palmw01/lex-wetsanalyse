#!/usr/bin/env bash
#
# De tests die over de grens van een onderdeel lezen, los van de suites.
#
# Een suite draait alleen als zijn eigen pad wijzigt. Een test die de bicep, de frontend of de api leest,
# draait dan niet als alleen die andere kant verandert: de drift gaat stil de poort door en wordt pas rood
# bij een onschuldige PR. Daarom draait dit script bij elke wijziging aan code, in `poort` en in de hook.
#
# De tests worden hier gevonden op wat ze lezen, niet uit een lijst: een nieuwe kruistest kan zo niet vergeten
# worden. Hele bestanden, want de suites zijn traag en deze bestanden niet. Geen database nodig.
#
#   ZONDER_FRONTEND=1  slaat het frontenddeel over (de hook doet dat zonder node_modules).
set -uo pipefail

cd "$(git rev-parse --show-toplevel)" || exit 1

# De contracttests draaien buiten een project (`--no-project`), dus zonder lock: pytest staat vast op de versie die de
# onderdelen in hun lock hebben (api/uv.lock), zodat hier en in de poort dezelfde pytest draait.
pytest_versie=$(sed -n '/^name = "pytest"$/{n;s/^version = "\(.*\)"$/\1/p;}' api/uv.lock)
PYTEST="pytest${pytest_versie:+==$pytest_versie}"

LEEST='(parents\[[0-9]\]|WORTEL|PROJECT_ROOT|ROOT)[^#]*/ *"(frontend|api|deploy|tools|docs|packages|tests)"'
mislukt=""

draai() {  # $1 = label, $2 = map, rest = commando
  local label="$1" map="$2"; shift 2
  echo "─── kruistests · $label ───"
  ( cd "$map" && "$@" ) || mislukt="$mislukt $label"
}

gevonden() {  # $1 = testmap: de pytest-bestanden die buiten hun onderdeel lezen
  ( cd "$1" && find tests -name "test_*.py" -not -path "*/node_modules/*" -print0 | sort -z | xargs -0 grep -lE "$LEEST" )
}

# Met `KRUIS_DEKKING=<map>` (de poort): de dekking van `scripts/` en de testresultaten voor SonarQube, in dezelfde indeling
# als de testjobs (`<map>/scripts/`, zie scripts/sonar_dekking.py). De bron en de relatieve paden staan in
# scripts/dekking.coveragerc.
dekking=()
if [[ -n "${KRUIS_DEKKING:-}" ]]; then
  mkdir -p "$KRUIS_DEKKING/scripts"
  export COVERAGE_FILE="$KRUIS_DEKKING/scripts/scripts-1.coverage"
  dekking=(--with pytest-cov==7.1.0 pytest -q --cov --cov-config=scripts/dekking.coveragerc --cov-report=
           --junitxml="$KRUIS_DEKKING/scripts/junit-scripts-1.xml" -o junit_family=xunit1)
else
  dekking=(pytest -q)
fi
draai "contract" . uv run --no-project --with "$PYTEST" "${dekking[@]}" tests/poort --rootdir tests/poort -p no:cacheprovider
unset COVERAGE_FILE

# shellcheck disable=SC2046
draai "graph-qa" tools/graph-qa uv run --frozen --extra dev --extra mcp pytest -q $(gevonden tools/graph-qa)
# shellcheck disable=SC2046
draai "api" api uv run --frozen --extra dev pytest -q $(gevonden api)
# shellcheck disable=SC2046
draai "bwb-import" tools/bwb-import uv run --frozen --extra dev \
  python -m pytest -q $(gevonden tools/bwb-import)

if [[ -n "${ZONDER_FRONTEND:-}" ]]; then
  echo "─── kruistests · frontend overgeslagen ───"
else
  # shellcheck disable=SC2046
  draai "frontend" frontend npx vitest run \
    $(cd frontend && grep -rlE '\.\./\.\./(tools|api)/' --include='*.test.ts' lib app components)
fi

if [[ -n "$mislukt" ]]; then
  echo "kruistests mislukt:$mislukt"
  exit 1
fi
echo "kruistests groen."
