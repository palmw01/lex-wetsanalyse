"""X4c (plan kennis-retrieval, ADR-020 §6): de peildatum van het werkgebied of uit de vraag geldt voor elke tool die tijd
kent. De code geeft hem mee, niet het model; een graaftool filtert niet maar labelt, en het antwoord zegt het."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from agent import peildatum as pd
from agent.tool_execution import document_port, execute_tool
from tests.documenten.test_kennisbank import FakeKennisbank
from tests.fakes import FakeGraph, make_settings

IW = "BWBR0004770"
STAND = {IW: {"soort": "wet", "geldigVanaf": "2026-01-01", "geldigTot": ""}}


@pytest.fixture
def graafstand(monkeypatch):
    """De toestand van de Invorderingswet in de graaf: vanaf 1 januari 2026."""
    monkeypatch.setattr(pd, "stand", lambda _graph, bwbs: {b: s for b, s in STAND.items() if b in bwbs})


# --- de peildatum van de beurt -----------------------------------------------------------------------------------------

@pytest.mark.parametrize(("vraag", "datum"), [
    ("Wat gold op 1 januari 2020 voor artikel 9 Iw?", "2020-01-01"),
    ("Welke tekst had artikel 9 per 1-7-2023?", "2023-07-01"),
    ("Peildatum: 2024-03-15. Wat zegt artikel 25?", "2024-03-15"),
    ("Welke tekst was geldend op 31 december 2019?", "2019-12-31"),
    ("Wat zegt de uitspraak van 3 maart 2021?", ""),       # een kale datum is geen peildatum
    ("Wat gold op 1 januari 2020 en op 1 januari 2021?", ""),  # twee: niet te zeggen welke
    ("Wat gold op 31 februari 2020?", ""),                 # geen datum
    ("", ""),
])
def test_de_vraag_noemt_een_peildatum(vraag, datum):
    assert pd.uit_vraag(vraag) == datum


def test_de_vraag_gaat_voor_het_werkgebied():
    assert pd.van_beurt({"question": "Wat gold op 1 januari 2020?", "werkgebied_peildatum": "2025-06-01"}) == \
        ("2020-01-01", "vraag")
    assert pd.van_beurt({"question": "Wat zegt artikel 9?", "werkgebied_peildatum": "2025-06-01"}) == \
        ("2025-06-01", "werkgebied")
    assert pd.van_beurt({"question": "Wat zegt artikel 9?"}) == ("", "")
    # Een vervolgvraag die een overdracht zelfstandig formuleerde, telt als de gebruiker de datum eerder typte.
    eerder = [{"role": "user", "content": "Wat zei artikel 9 op 1 mei 2019?"}, {"role": "assistant", "content": "…"}]
    assert pd.van_beurt({"question": "en toen?", "zelfstandige_vraag": "Wat gold op 1 mei 2019?",
                         "messages": eerder})[0] == "2019-05-01"


def test_een_datum_die_alleen_het_model_schreef_is_geen_peildatum():
    """Review dec 2026, GT5: de zelfstandige vraag is door een model herschreven; een datum die alleen daar staat, telt
    niet, ook niet tegen het werkgebied in."""
    assert pd.van_beurt({"question": "en toen?", "zelfstandige_vraag": "Wat gold op 1 mei 2019?"}) == ("", "")
    assert pd.van_beurt({"question": "en toen?", "zelfstandige_vraag": "Wat gold op 1 mei 2019?",
                         "werkgebied_peildatum": "2025-06-01"}) == ("2025-06-01", "werkgebied")
    # Een datum die de gebruiker typte als blok in een bericht, telt wel.
    blok = [{"role": "user", "content": [{"type": "text", "text": "Peildatum 2019-05-01 graag."}]}]
    assert pd.van_beurt({"question": "en toen?", "zelfstandige_vraag": "Wat gold op 1 mei 2019?",
                         "messages": blok})[0] == "2019-05-01"


@pytest.mark.parametrize("vraag", [
    "In die zaak oordeelde de Hoge Raad op 12 mei 2021 dat artikel 25 ruim moet worden uitgelegd. Wat zegt het?",
    "Op 12 mei 2021 oordeelde de Hoge Raad over artikel 25. Wat betekent dat?",
    "Het bezwaar dat op 3 maart 2021 is ingediend, valt dat onder artikel 9?",
])
def test_de_datum_van_een_gebeurtenis_is_geen_peildatum(vraag):
    """Review dec 2026, GT4: "op <datum>" bij een uitspraak of besluit is de datum daarvan, geen peildatum."""
    assert pd.uit_vraag(vraag) == ""


def test_een_tijdswoord_gaat_voor_de_gebeurtenis():
    assert pd.uit_vraag("Welke tekst gold op 12 mei 2021, toen de Hoge Raad oordeelde?") == "2021-05-12"
    assert pd.uit_vraag("Hoe luidde artikel 25 op 1 januari 2015?") == "2015-01-01"


def test_een_ander_moment_in_de_vraag_houdt_de_peildatum_van_het_werkgebied_weg():
    """Review dec 2026, GT3: "in 2015" met een werkgebied op 2026-01-01; de tool kreeg 2026-01-01."""
    state = {"question": "Hoe luidde artikel 25 van de Invorderingswet 1990 in 2015?",
             "werkgebied_peildatum": "2026-01-01"}
    assert pd.van_beurt(state) == ("", "")
    # De peildatum die het model meegaf, blijft staan.
    assert pd.met_peildatum("get_wettekst", {"bwb_id": IW, "peildatum": "2015-01-01"}, state)["peildatum"] == "2015-01-01"
    # Hetzelfde jaar als het werkgebied, of een jaartal in de naam van een wet, houdt hem.
    assert pd.van_beurt({**state, "question": "Hoe luidt artikel 25 in 2026?"}) == ("2026-01-01", "werkgebied")
    assert pd.van_beurt({**state, "question": "Wat zegt artikel 25 van de Invorderingswet 1990?"}) == \
        ("2026-01-01", "werkgebied")
    # De datum van een uitspraak is geen ander moment.
    assert pd.van_beurt({**state, "question": "Wat oordeelde de Hoge Raad in 2015 over artikel 25?"}) == \
        ("2026-01-01", "werkgebied")


# --- een tool die tijd kent --------------------------------------------------------------------------------------------

def test_de_tools_met_een_peildatum_komen_uit_de_schemas():
    assert {"get_wettekst", "zoek_uitspraken"} <= pd.tools_met_peildatum()
    assert "get_artikel" not in pd.tools_met_peildatum() and "get_artikel" in pd.graaftools()
    assert not pd.graaftools() & {"get_wettekst", "zoek_uitspraken", "lees_document", "search_annotaties"}


def test_de_code_zet_de_peildatum_op_een_tool_die_tijd_kent():
    werkgebied = {"question": "Wat zegt artikel 9?", "werkgebied_peildatum": "2020-01-01"}
    assert pd.met_peildatum("get_wettekst", {"bwb_id": IW}, werkgebied) == {"bwb_id": IW, "peildatum": "2020-01-01"}
    # Het model gaf een andere: die van de beurt wint.
    assert pd.met_peildatum("get_wettekst", {"bwb_id": IW, "peildatum": "2024-01-01"}, werkgebied)["peildatum"] == \
        "2020-01-01"
    # Code die een tool zelf aanroept met een peildatum, houdt de hare.
    assert pd.met_peildatum("get_wettekst", {"bwb_id": IW, "peildatum": "2024-01-01"}, werkgebied,
                            van_model=False)["peildatum"] == "2024-01-01"
    assert pd.met_peildatum("get_wettekst", {"bwb_id": IW}, werkgebied, van_model=False)["peildatum"] == "2020-01-01"
    # Zonder peildatum van de beurt blijft die van het model staan; een tool zonder peildatum krijgt er geen.
    assert pd.met_peildatum("get_wettekst", {"peildatum": "2024-01-01"}, {"question": "x"}) == {"peildatum": "2024-01-01"}
    assert pd.met_peildatum("get_artikel", {"bwb_id": IW}, werkgebied) == {"bwb_id": IW}
    # De rechtspraak kent de peildatum alleen bij een artikel.
    assert pd.met_peildatum("zoek_uitspraken", {"bwb_id": IW}, werkgebied) == {"bwb_id": IW}
    assert pd.met_peildatum("zoek_uitspraken", {"bwb_id": IW, "artikel": "9"}, werkgebied)["peildatum"] == "2020-01-01"


# --- een graaftool labelt ----------------------------------------------------------------------------------------------

def _artikel() -> str:
    return json.dumps({"status": "ok", "volledig": True, "aantal": 1, "toelichting": "Lid 1.",
                       "resultaten": [{"iri": f"urn:bwb:{IW}:artikel:9:lid:1", "tekst": "De ontvanger …"}]})


def test_een_graaftool_labelt_tekst_die_op_de_peildatum_niet_gold(graafstand):
    state = {"question": "Wat gold op 1 januari 2020 voor artikel 9?"}
    uit = json.loads(pd.label("get_artikel", _artikel(), state, object()))
    assert uit["peildatum"] == {"datum": "2020-01-01", "herkomst": "vraag", "op_peildatum": "nee",
                                "regelingen": [{"bwb_id": IW, "van": "2026-01-01"}],
                                "lees_toen": [{"tool": "get_wettekst",
                                               "args": {"bwb_id": IW, "artikel": "9", "peildatum": "2020-01-01"}}]}
    assert uit["resultaten"][0]["tekst"] == "De ontvanger …"  # niets weggefilterd
    assert uit["toelichting"].startswith("Lid 1. Peildatum 2020-01-01 (uit de vraag)") and "get_wettekst" in \
        uit["toelichting"]


def test_zonder_afwijking_is_het_resultaat_byte_gelijk(graafstand):
    raw = _artikel()
    assert pd.label("get_artikel", raw, {"werkgebied_peildatum": "2026-06-01"}, object()) == raw  # gold toen
    assert pd.label("get_artikel", raw, {}, object()) == raw  # geen peildatum
    assert pd.label("get_wettekst", raw, {"werkgebied_peildatum": "2020-01-01"}, object()) == raw  # geen graaftool
    assert pd.label("get_artikel", "Fout bij tool", {"werkgebied_peildatum": "2020-01-01"}, object()) == "Fout bij tool"
    fout = json.dumps({"status": "error", "reden": "x", "melding": f"urn:bwb:{IW}"})
    assert pd.label("get_artikel", fout, {"werkgebied_peildatum": "2020-01-01"}, object()) == fout
    assert pd.niet_op_peildatum(None, [IW], "2020-01-01") == []


# --- het antwoord zegt het ---------------------------------------------------------------------------------------------

def _antwoord() -> dict:
    vp = {"iri": f"urn:bwb:{IW}:artikel:9:lid:1", "label": "Artikel 9, lid 1", "jci": "", "regeling": "Iw 1990"}
    return {"sjabloon": "duiding", "doelen": [vp], "blokken": [
        {"soort": "toelichting", "kop": "Kort antwoord", "tekst": "x"},
        {"soort": "citaten", "door": "bron", "items": [{"tekst": "De ontvanger …", "vindplaats": vp, "waarom": ""}]},
        {"soort": "twijfel", "punten": ["y"]}]}


def test_het_antwoord_zegt_dat_de_tekst_op_de_peildatum_niet_gold(graafstand):
    uit = pd.met_leemte(_antwoord(), {"werkgebied_peildatum": "2020-01-01"}, object())
    assert [b["soort"] for b in uit["blokken"]] == ["toelichting", "citaten", "leemte", "twijfel"]
    assert "Op de peildatum 2020-01-01 (van het werkgebied)" in uit["blokken"][2]["tekst"]
    # Gold de tekst toen, of is er geen peildatum of graaf, dan blijft het antwoord zoals het was.
    assert pd.met_leemte(_antwoord(), {"werkgebied_peildatum": "2026-06-01"}, object()) == _antwoord()
    assert pd.met_leemte(_antwoord(), {}, object()) == _antwoord()
    assert pd.met_leemte(_antwoord(), {"werkgebied_peildatum": "2020-01-01"}, None) == _antwoord()
    assert pd.met_leemte({}, {"werkgebied_peildatum": "2020-01-01"}, object()) == {}


def test_finalize_zet_de_leemte_onder_het_antwoord(graafstand):
    from agent.nodes.antwoord import finalize_node

    state = {"answer": "x", "antwoord": _antwoord(), "question": "Wat gold op 1 januari 2020?", "source_trace": []}
    events: list[dict] = []
    b = SimpleNamespace(graph=FakeGraph(result=""), settings=make_settings())
    with patch("agent.nodes.antwoord.get_stream_writer", return_value=events.append):
        finalize_node(b, state)
    antwoord = next(e["antwoord"] for e in events if e.get("type") == "antwoord")
    assert any(bl["soort"] == "leemte" and "2020-01-01" in bl["tekst"] for bl in antwoord["blokken"])
    # De tekst (wat de werkplek kopieert en bewaart) zegt het ook, als ze de Markdown van de blokken was.
    from bronmodel.antwoord import Antwoord, antwoord_tekst

    state = {**state, "answer": antwoord_tekst(Antwoord.model_validate(_antwoord()))}
    events.clear()
    with patch("agent.nodes.antwoord.get_stream_writer", return_value=events.append):
        finalize_node(b, state)
    token = next(e["content"] for e in events if e.get("type") == "token")
    assert "Op de peildatum 2020-01-01" in token


# --- door de uitvoeringsgrens ------------------------------------------------------------------------------------------

def test_execute_tool_zet_de_peildatum_en_labelt(graafstand, monkeypatch):
    gevraagd: list[tuple[str, dict]] = []

    def dispatch(name, _graph, args, *_a, **_k):
        gevraagd.append((name, args))
        return _artikel() if name == "get_artikel" else json.dumps({"status": "ok", "volledig": True, "aantal": 0,
                                                                     "resultaten": []})

    monkeypatch.setattr("agent.tool_execution.dispatch", dispatch)
    b = SimpleNamespace(graph=FakeGraph(result=""), settings=make_settings(), annotaties=object())
    state = {"question": "Wat zegt artikel 9?", "werkgebied_peildatum": "2020-01-01", "run_id": "r"}
    raw = execute_tool(b, state, lambda _e: None, {"name": "get_artikel", "input": {"bwb_id": IW, "artikel": "9"}})
    assert json.loads(raw)["peildatum"]["herkomst"] == "werkgebied"
    execute_tool(b, state, lambda _e: None, {"name": "get_wettekst", "input": {"bwb_id": IW, "peildatum": "2024-01-01"}},
                 van_model=True)
    assert gevraagd[-1] == ("get_wettekst", {"bwb_id": IW, "peildatum": "2020-01-01"})


def test_de_kennisbank_krijgt_de_peildatum_uit_de_vraag():
    class B:
        documenten = FakeKennisbank()
        settings = make_settings()

    state = {"question": "Welk beleid gold op 1 maart 2026?", "werkgebied_peildatum": "2025-01-01"}
    assert document_port(B, state).peildatum == "2026-03-01"


# --- de volgende stap: de tekst van toen lezen (eindmeting spoor X §4) ------------------------------------------------

def test_het_label_draagt_de_aanroep_voor_de_tekst_van_toen(graafstand):
    state = {"question": "Wat gold op 1 januari 2020 voor artikel 9?"}
    uit = json.loads(pd.label("get_artikel", _artikel(), state, object(), make_settings(connector_wetgeving_live=True)))
    assert uit["peildatum"]["lees_toen"] == [
        {"tool": "get_wettekst", "args": {"bwb_id": IW, "artikel": "9", "peildatum": "2020-01-01"}}]
    assert 'eerst get_wettekst {"bwb_id": "BWBR0004770", "artikel": "9", "peildatum": "2020-01-01"}' in \
        uit["toelichting"]


def test_zonder_wetgeving_live_geen_aanroep_maar_de_huidige_tekst(graafstand):
    state = {"question": "Wat gold op 1 januari 2020 voor artikel 9?"}
    uit = json.loads(pd.label("get_artikel", _artikel(), state, object(), make_settings()))
    assert "lees_toen" not in uit["peildatum"] and "alleen de huidige tekst" in uit["toelichting"]
    # Ook als de beurt de bron uitzette (de bronkeuze of de jurist).
    uit = json.loads(pd.label("get_artikel", _artikel(), {**state, "bronnen": []}, object(),
                              make_settings(connector_wetgeving_live=True)))
    assert "lees_toen" not in uit["peildatum"]


def test_lees_toen_per_artikel_in_volgorde_en_begrensd():
    awb = "BWBR0005537"
    raw = json.dumps({"resultaten": [
        {"iri": f"urn:bwb:{IW}:artikel:36:lid:1"}, {"iri": f"urn:bwb:{IW}:artikel:36:lid:2"},
        {"iri": f"urn:bwb:{IW}:artikel:36a"}, {"iri": f"urn:bwb:{awb}:artikel:3%3A40"}, {"iri": f"urn:bwb:{IW}:artikel:37"}]})
    regelingen = [{"bwb_id": IW, "van": "2026-01-01"}, {"bwb_id": awb, "van": "2026-01-01"}]
    assert pd.lees_toen(raw, regelingen, "2020-01-01") == [
        {"tool": "get_wettekst", "args": {"bwb_id": IW, "artikel": a, "peildatum": "2020-01-01"}} for a in ("36", "36a", "37")]
    assert pd.lees_toen(raw, regelingen[1:], "2020-01-01") == [
        {"tool": "get_wettekst", "args": {"bwb_id": awb, "artikel": "3:40", "peildatum": "2020-01-01"}}]
    # Noemt het resultaat geen artikel van de regeling (een inhoudsopgave), dan zoeken op de peildatum.
    assert pd.lees_toen(json.dumps({"r": f"urn:bwb:{IW}"}), regelingen[:1], "2020-01-01") == [
        {"tool": "zoek_artikelen", "args": {"bwb_id": IW, "peildatum": "2020-01-01"}}]


def test_de_aanroepen_passen_op_het_schema_van_de_leestool():
    from agent.tools import TOOLS

    schemas = {t["name"]: t["input_schema"]["properties"] for t in TOOLS}
    for aanroep in (pd.lees_toen(json.dumps({"r": f"urn:bwb:{IW}:artikel:9"}), [{"bwb_id": IW, "van": "x"}], "2020-01-01")
                    + pd.lees_toen("{}", [{"bwb_id": IW, "van": "x"}], "2020-01-01")):
        assert set(aanroep["args"]) <= set(schemas[aanroep["tool"]]), aanroep
    assert pd.LEES_LIVE in {t for c in __import__("bronmodel.connectors", fromlist=["CONNECTORS"]).CONNECTORS.values()
                            if c.naam == pd.LIVE for t in c.tools}
