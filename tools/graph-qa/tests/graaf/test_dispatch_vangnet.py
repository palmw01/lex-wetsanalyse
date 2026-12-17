"""Karakterisering van `tools.dispatch` (Sonar G4): de takken die geen andere test raakt. Een te grote eenheid (ook
uit een connector), een onverwachte fout, een tool die de settings krijgt, en een leestool bij de api die zijn eigen
client maakt en ongeldige argumenten als `invalid_request` teruggeeft."""
from __future__ import annotations

import json

import pytest

from agent import tools
from agent.resultaat import TeGroot
from fakes import FakeGraph, make_settings


def _vervang_handler(monkeypatch, naam: str, handler, *, needs_settings: bool = False) -> None:
    tool = tools._BY_NAME[naam]
    monkeypatch.setitem(tool, "handler", handler)
    monkeypatch.setitem(tool, "needs_settings", needs_settings)


def test_een_te_grote_eenheid_wordt_een_foutresultaat(monkeypatch):
    def te_groot(_graph, _args):
        raise TeGroot("één lid past niet", omvang=123)

    _vervang_handler(monkeypatch, "get_artikel", te_groot)
    uit = json.loads(tools.dispatch("get_artikel", FakeGraph(), {}))
    assert uit["reden"] == "ondeelbare_eenheid_te_groot" and uit["omvang"] == 123 and uit["budget"] == tools.BUDGET


def test_een_onverwachte_fout_breekt_de_beurt_niet(monkeypatch):
    def stuk(_graph, _args):
        raise RuntimeError("kapot")

    _vervang_handler(monkeypatch, "get_artikel", stuk)
    uit = tools.dispatch("get_artikel", FakeGraph(), None)
    assert "tool_mislukt" in uit and uit.endswith(": kapot")


def test_een_tool_met_settings_krijgt_ze_mee(monkeypatch):
    gezien = []
    _vervang_handler(monkeypatch, "get_artikel", lambda g, a, s: gezien.append((a, s)) or "ok", needs_settings=True)
    settings = make_settings()
    assert tools.dispatch("get_artikel", FakeGraph(), None, settings) == "ok"
    assert gezien == [({}, settings)]


class _TeGrooteBron:
    """Een connectorbron waarvan elke aanroep een te grote eenheid oplevert."""

    def __getattr__(self, _naam):
        def roep(*_a, **_k):
            raise TeGroot("de uitspraak past niet", omvang=9)
        return roep


def test_een_te_grote_eenheid_uit_een_connector_gaat_door_naar_het_vangnet():
    uit = json.loads(tools.dispatch("get_uitspraak", None, {"id": "ECLI:NL:HR:2022:50"},
                                    make_settings(connector_rechtspraak=True), rechtspraak=_TeGrooteBron()))
    assert uit["reden"] == "ondeelbare_eenheid_te_groot" and uit["omvang"] == 9


@pytest.mark.parametrize(("naam", "args"), [
    ("search_annotaties", {"onbekend": 1}),
    ("search_begrippen", {"onbekend": 1}),
    ("search_regels", {"onbekend": 1}),
])
def test_een_leestool_bij_de_api_maakt_zijn_client_en_weigert_ongeldige_argumenten(naam, args):
    uit = json.loads(tools.dispatch(naam, FakeGraph(), args, make_settings()))
    assert uit["status"] == "invalid_request" and uit["reden"] == "ongeldige_argumenten" and uit["volledig"] is False
    assert uit["melding"].startswith("Ongeldige argumenten voor ")


def test_een_onbekend_argument_faalt_zichtbaar(monkeypatch):
    """Acceptatie 16 dec 2026: `search_wetgeving` met `status: te_doen` gaf stil nul treffers. Een argument dat het
    schema niet kent, wordt een fout die zegt waar een statusfilter wel hoort; de handler draait dan niet."""
    gedraaid = []
    _vervang_handler(monkeypatch, "search_wetgeving", lambda _g, a: gedraaid.append(a) or "{}")
    uit = json.loads(tools.dispatch("search_wetgeving", FakeGraph(), {"query": "te doen", "status": "te_doen"}))
    assert uit["status"] == "error" and uit["reden"] == "onbekend_argument" and uit["onbekend"] == ["status"]
    assert "search_begrippen" in uit["melding"] and not gedraaid
    uit = json.loads(tools.dispatch("search_wetgeving", FakeGraph(), {"query": "x", "kleur": "rood"}))
    assert uit["onbekend"] == ["kleur"] and "search_begrippen" not in uit["melding"]
    assert tools.dispatch("search_wetgeving", FakeGraph(), {"query": "x"}) == "{}"
