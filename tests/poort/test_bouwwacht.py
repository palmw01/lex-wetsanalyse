"""De bouwwacht moet echt vaak draaien: voor een merge uit `GITHUB_TOKEN` is hij het enige deploypad.

Met `*/15 * * * *` kwamen er in nov 2026 3 à 5 geplande runs per dag door in plaats van 96, en in dec 2026 één.
GitHub laat geplande runs op drukke minuten het eerst vallen, en is ook daarbuiten onbetrouwbaar. Daarom een cron op
ongewone minuten én een start na elke poort-run. Deze tests houden die vorm vast.
"""
from __future__ import annotations

import re

from routeboek import WORTEL

WACHT = WORTEL / ".github" / "workflows" / "bouwwacht.yml"


def _tekst() -> str:
    return WACHT.read_text(encoding="utf-8")


def _trigger() -> str:
    return re.sub(r"#.*", "", _tekst().partition("\non:\n")[2].partition("\nconcurrency:")[0])


def _job() -> str:
    return _tekst().partition("\n  wacht:\n")[2]


def test_de_cron_mijdt_de_drukke_minuten():
    crons = re.findall(r'cron:\s*"([^"]+)"', _trigger())
    assert crons, "de bouwwacht hoort op een schema te draaien"
    for cron in crons:
        minuten = cron.split()[0]
        assert "*" not in minuten, f"{cron!r}: `*` of `*/n` valt op de drukke minuten (:00, :15, …)"
        getallen = [int(m) for m in re.split(r"[,-]", minuten)]
        assert not {0, 15, 30, 45} & set(getallen), f"{cron!r}: kies ongewone minuten, niet :00/:15/:30/:45"
        assert len(getallen) >= 4, f"{cron!r}: minstens vier keer per uur"


def test_de_wacht_draait_ook_na_elke_poort_run():
    trigger = _trigger()
    assert re.search(r"workflow_run:\s+workflows: \[poort\]\s+types: \[completed\]", trigger)
    assert "workflow_dispatch:" in trigger


def test_de_wacht_leest_alleen_master_en_nooit_de_code_van_de_pr():
    # Een workflow_run draait met schrijfrechten, ook na een PR uit een fork: de checkout mag dus niets van de
    # aanleidende run overnemen. Zonder `ref` haalt checkout de default branch.
    checkout = _job().partition("actions/checkout@")[2].partition("\n      - ")[0]
    assert checkout, "geen checkout-stap gevonden"
    assert "ref:" not in checkout, "de bouwwacht checkt alleen master uit"
    for veld in ("head_sha", "head_branch", "head_commit"):
        assert f"workflow_run.{veld}" not in _tekst(), f"de bouwwacht neemt `{veld}` van de PR niet over"


def _if_van_de_job() -> str:
    return "\n".join(r for r in _job().partition("steps:")[0].splitlines() if r.strip().startswith("if:"))


def test_een_poort_run_van_een_fork_start_de_wacht_niet():
    # Codereview I4 (dec 2026): de herkomst van de run, niet de actor (Sonar githubactions:S8232).
    voorwaarde = _if_van_de_job()
    assert "github.event_name != 'workflow_run'" in voorwaarde, "het schema en de dispatch blijven altijd draaien"
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in voorwaarde
    assert "actor" not in voorwaarde


def test_alleen_na_een_poort_run_van_dependabot_is_een_geweigerde_dispatch_geen_fout():
    # Na een poort-run van Dependabot is het token alleen-lezen. Geen `if` op de actor (een vervalsbare waarde,
    # Sonar githubactions:S8232): de wacht draait, en een geweigerde dispatch is dan een waarschuwing. Na elke
    # andere poort-run blijft het een fout, anders loopt acceptatie stil achter (codereview I1, dec 2026).
    tekst = _tekst()
    assert "EVENT: ${{ github.event_name }}" in tekst
    assert "POORT_ACTOR: ${{ github.event.workflow_run.actor.login }}" in tekst
    assert "POORT_STARTER: ${{ github.event.workflow_run.triggering_actor.login }}" in tekst
    assert '"dependabot[bot]" in {' in tekst
    assert 'FOUT = "warning" if NA_DEPENDABOT else "error"' in tekst
    assert "NA_POORT" not in tekst, "elke poort-run afzwakken liet een mislukte dispatch stil"
