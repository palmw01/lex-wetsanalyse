"""Een uitzondering in pip-audit (`--ignore-vuln`) verloopt niet vanzelf: deze test laat haar wel verlopen.

Elke workflow die een kwetsbaarheid negeert, zet erbij tot wanneer ("opnieuw bekijken uiterlijk 10 jan 2027"). Is die
datum voorbij, dan wordt de poort rood: kijk of er een versie met een fix is en werk de afhankelijkheid bij, of
verleng de datum met een nieuwe reden (codereview I6, dec 2026). Alleen stdlib, zoals de rest van `tests/poort/`.
"""
from __future__ import annotations

import datetime as dt
import re

import pytest
from routeboek import WORTEL

WORKFLOWS = sorted((WORTEL / ".github" / "workflows").glob("*.yml"))
MAANDEN = {"jan": 1, "feb": 2, "mrt": 3, "maart": 3, "apr": 4, "mei": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
           "okt": 10, "nov": 11, "dec": 12}
_UITERLIJK = re.compile(r"uiterlijk (\d{1,2}) ([a-z]+)\.? (\d{4})", re.IGNORECASE)


def _met_uitzondering():
    return [p for p in WORKFLOWS if "--ignore-vuln" in p.read_text(encoding="utf-8")]


def uiterlijk(tekst: str) -> list[dt.date]:
    """De data achter `uiterlijk <dag> <maand> <jaar>` in een tekst."""
    data = []
    for dag, maand, jaar in _UITERLIJK.findall(tekst):
        nummer = MAANDEN.get(maand.lower()) or MAANDEN.get(maand.lower()[:3])
        assert nummer, f"onbekende maand {maand!r}"
        data.append(dt.date(int(jaar), nummer, int(dag)))
    return data


def test_de_datum_wordt_gelezen():
    assert uiterlijk("Tijdelijke uitzondering (opnieuw bekijken uiterlijk 10 jan 2027)") == [dt.date(2027, 1, 10)]
    assert uiterlijk("uiterlijk 3 maart 2027") == [dt.date(2027, 3, 3)]
    assert uiterlijk("geen datum") == []


@pytest.mark.parametrize("workflow", _met_uitzondering(), ids=lambda p: p.name)
def test_elke_uitzondering_in_pip_audit_heeft_een_einddatum_die_nog_niet_voorbij_is(workflow):
    data = uiterlijk(workflow.read_text(encoding="utf-8"))
    assert data, (f"{workflow.name}: een --ignore-vuln zonder 'opnieuw bekijken uiterlijk <dag> <maand> <jaar>' "
                  "verloopt nooit")
    vandaag = dt.date.today()
    verlopen = [d for d in data if d < vandaag]
    assert not verlopen, (f"{workflow.name}: de uitzondering in pip-audit moest uiterlijk {verlopen[0]:%d-%m-%Y} "
                          "opnieuw bekeken worden: werk de afhankelijkheid bij en haal de --ignore-vuln weg, of verleng "
                          "de datum met een nieuwe reden")
