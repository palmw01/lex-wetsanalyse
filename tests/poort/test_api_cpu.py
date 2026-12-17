"""De CPU van de api per straat (17 dec 2026): standaard 0.5 met één worker, acceptatie zet `API_CPU`.

Dezelfde keten als `MIN_REPLICAS_API`: de bicep-parameter met geheugen en workers erbij (`apiMaat`), de env van de api,
`gen-deploy.py` en de environment-var in `azure-infra.yml`. Productie heeft de var niet en houdt de default. Het image
leest het aantal workers uit `WEB_CONCURRENCY`: een vaste `--workers` in de CMD zou de bicep overrulen.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys

import pytest

from routeboek import WORTEL

BICEP = (WORTEL / "deploy/azure/main.bicep").read_text("utf-8")
INFRA = (WORTEL / ".github/workflows/azure-infra.yml").read_text("utf-8")
DOCKERFILE = (WORTEL / "api/Dockerfile").read_text("utf-8")

_spec = importlib.util.spec_from_file_location("gen_deploy_cpu", WORTEL / "deploy" / "azure" / "gen-deploy.py")
gen_deploy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen_deploy)


def test_de_bicep_houdt_standaard_een_halve_cpu_met_een_worker():
    assert re.search(r"^param apiCpu string = '0\.5'$", BICEP, re.M)
    assert "'0.5': { memory: '1Gi', workers: '1' }" in BICEP
    assert "cpu: json(apiCpu)" in BICEP and "memory: apiMaat[apiCpu].memory" in BICEP
    assert "{ name: 'WEB_CONCURRENCY', value: apiMaat[apiCpu].workers }" in BICEP


def test_elke_toegestane_cpu_heeft_een_maat():
    toegestaan = re.search(r"@allowed\(\[ ([^\]]+) \]\)\nparam apiCpu", BICEP).group(1)
    for waarde in re.findall(r"'([\d.]+)'", toegestaan):
        assert f"'{waarde}': {{ memory:" in BICEP


def test_het_image_leest_de_workers_uit_de_omgeving():
    assert "ENV WEB_CONCURRENCY=1" in DOCKERFILE
    assert "--workers" not in DOCKERFILE.rsplit("\nCMD ", 1)[1]


def test_de_workflow_geeft_de_var_door_in_wat_if_en_uitrollen():
    assert "API_CPU: ${{ vars.API_CPU || '' }}" in INFRA
    assert INFRA.count('[ -n "${API_CPU:-}" ] && args+=(--api-cpu "$API_CPU")') == 2


@pytest.mark.parametrize(("extra", "verwacht"), [(["--api-cpu", "1.0"], "1.0"), ([], None)])
def test_gen_deploy_stuurt_de_cpu_alleen_mee_als_hij_is_opgegeven(tmp_path, monkeypatch, extra, verwacht):
    params = tmp_path / "params.json"
    monkeypatch.setattr(sys, "argv", ["gen-deploy.py", "sleutel", "--llm-api-base", "https://voorbeeld.test",
                                      "--params-file", str(params), *extra])
    gen_deploy.main()
    p = json.loads(params.read_text("utf-8"))["parameters"]
    assert p.get("apiCpu", {}).get("value") == verwacht


def test_gen_deploy_weigert_een_onbekende_cpu(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["gen-deploy.py", "sleutel", "--llm-api-base", "https://voorbeeld.test",
                                      "--params-file", str(tmp_path / "p.json"), "--api-cpu", "0.75"])
    with pytest.raises(SystemExit):
        gen_deploy.main()
