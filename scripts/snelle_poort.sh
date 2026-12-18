#!/usr/bin/env bash
#
# De snelle poort: de registertests van wat je raakt, in ongeveer een minuut. De pre-push-hook draait hem altijd, ook met
# `SKIP_HOOK=1` (dat slaat alleen de volle suites over); `SKIP_HOOK=alles` of `git push --no-verify` slaat ook dit over.
#
# Waarom: van de rode poortruns tussen 23 nov en 2 dec 2026 was bijna de helft een register of contract dat niet was
# meegewijzigd (de rechtentabel, het laagcontract van `lib/api.ts`, de toolregisters, `procestoestand`, de modelverzoeken
# byte voor byte). Die tests zijn snel, maar de volle suites zijn dat niet, en daarom werd de hook overgeslagen.
#
# Gebruik:
#     git diff --name-only origin/master | scripts/snelle_poort.sh     (wat de hook doet: de gewijzigde paden op stdin)
#     scripts/snelle_poort.sh --alles                                   (alle onderdelen)
#
# Een test hier is een registertest: snel, zonder database, en hij faalt als een wijziging een register vergeet. Voeg je
# er een toe, zet hem dan in de lijst van zijn onderdeel; `tests/poort/test_snelle_poort.py` eist dat elk pad bestaat.
set -uo pipefail

cd "$(git rev-parse --show-toplevel)" || exit 1

# De contracttests draaien buiten een project (`--no-project`), dus zonder lock: pytest staat vast op de versie die de
# onderdelen in hun lock hebben (api/uv.lock), zodat hier en in de poort dezelfde pytest draait.
pytest_versie=$(sed -n '/^name = "pytest"$/{n;s/^version = "\(.*\)"$/\1/p;}' api/uv.lock)
PYTEST="pytest${pytest_versie:+==$pytest_versie}"

# --- de lijsten per onderdeel --------------------------------------------------------------------------------------
GRAPH_QA_TESTS=(
  tests/evals/test_procestoestand.py
  tests/evals/test_bronketen.py
  tests/evals/test_bronketen_kruis.py
  tests/mcp_server/test_mcp_server.py
  tests/context/test_modelverzoeken.py
  tests/context/test_strict_grenzen.py
  tests/denkproces/test_spoorbronnen.py
  tests/centrale_agent/test_toolverdeling.py
  tests/graaf/test_tools.py
  tests/graaf/test_sparql_syntax.py
  tests/centrale_agent/test_profielregister.py
  tests/connectors/test_connectorbeschrijving.py
  tests/methode
)
# Te traag voor deze laag (±25 s); de volle suite en de poort draaien hem wel.
GRAPH_QA_NIET=(
  "tests/mcp_server/test_mcp_server.py::test_structured_content_voldoet_aan_het_schema_voor_elke_contracttool"
)
API_TESTS=(
  tests/test_rechtentabel.py
  tests/test_werkgebied_verwijderen.py
)
FRONTEND_TESTS=(
  lib/api.laagcontract.test.ts
  lib/verwijderen.test.ts
  app/
)

if [[ "${1:-}" == "--alles" ]]; then
  paden=$'frontend/\napi/\ntools/graph-qa/\n'
else
  paden="$(cat)"
fi
raakt() { grep -q "^$1" <<<"$paden"; }

mislukt=""
draai() {  # $1 = label, $2 = map, rest = commando
  local label="$1" map="$2"; shift 2
  echo "─── snel · $label ───"
  if ( cd "$map" && "$@" ); then echo "✓ snel · $label"; else echo "✗ snel · $label"; mislukt="$mislukt $label"; fi
}

# De contracttests tussen de onderdelen (alleen de standaardbibliotheek, ±6 s): altijd bij code.
if grep -v '\.md$' <<<"$paden" | grep -q .; then
  draai "contract" . uv run --no-project --with "$PYTEST" pytest -q -p no:cacheprovider tests/poort --rootdir tests/poort
fi

# De importer telt mee: de kruistest van de ketenset (`test_bronketen_kruis.py`) leest de graaf die hij schrijft.
if raakt "tools/graph-qa/" || raakt "packages/bronmodel/" || raakt "tools/bwb-import/" || raakt ".claude/skills/" \
   || raakt ".claude/lex-agents/"; then
  niet=()
  for t in "${GRAPH_QA_NIET[@]}"; do niet+=(--deselect "$t"); done
  draai "graph-qa" tools/graph-qa uv run --frozen --extra dev --extra mcp pytest -q -p no:cacheprovider \
    "${GRAPH_QA_TESTS[@]}" "${niet[@]}"
fi

if raakt "api/" || raakt "packages/bronmodel/"; then
  draai "api" api uv run --frozen --extra dev pytest -q -p no:cacheprovider "${API_TESTS[@]}"
fi

if raakt "frontend/"; then
  if [[ -d frontend/node_modules ]]; then
    draai "frontend · typecheck" frontend npm run typecheck --silent
    draai "frontend · vormtests" frontend npx vitest run --maxWorkers=2 "${FRONTEND_TESTS[@]}"
  else
    echo "─── snel · frontend overgeslagen (geen node_modules) ───"
  fi
fi

if [[ -n "$mislukt" ]]; then
  echo "snelle poort ROOD –$mislukt"
  exit 1
fi
echo "snelle poort: groen."
