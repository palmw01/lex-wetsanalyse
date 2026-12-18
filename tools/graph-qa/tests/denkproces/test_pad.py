"""Het afgelegde pad uit de tool-trace (plan kennis-retrieval X3a, `agent/pad.py`): uit code, niet uit modeltekst."""
from __future__ import annotations

import json

from agent import pad
from agent.pad import Aanroep

IW25 = "urn:bwb:BWBR0004770:artikel:25"
LEIDRAAD25 = "urn:bwb:BWBR0024096:artikel:25"
BESLUIT6 = "urn:bwb:BWBR0004772:artikel:6"


def _omgeving(soorten: list[dict]) -> str:
    return json.dumps({"status": "ok", "volledig": True, "aantal": len(soorten),
                       "bepaling": {"id": IW25, "label": "Artikel 25"}, "resultaten": soorten})


def _lees(iri: str) -> Aanroep:
    bwb, _, art = iri.removeprefix("urn:bwb:").partition(":artikel:")
    return Aanroep("get_artikel", {"bwb_id": bwb, "artikel": art},
                   json.dumps({"status": "ok", "volledig": True, "aantal": 1, "resultaten": [{"iri": iri + ":lid:1"}]}), 2)


OVERZICHT = Aanroep("omgeving", {"bwb_id": "BWBR0004770", "artikel": "25"}, _omgeving([
    {"soort": "verwezen_door", "telling": 2, "eerste": [
        {"id": BESLUIT6, "label": "Artikel 6", "regeling": "Uitvoeringsbesluit Invorderingswet 1990", "rang": "Norm"},
        {"id": "urn:bwb:BWBR0002226:artikel:35b", "label": "Artikel 35b", "regeling": "Successiewet 1956"}]},
    {"soort": "beleidsregels", "telling": 1, "eerste": [
        {"id": LEIDRAAD25, "label": "Artikel 25", "regeling": "Leidraad Invordering 2008", "rang": "Gepubliceerd beleid"}]},
    {"soort": "standpunten", "rang": "Intern beleid", "telling": 0},
    {"soort": "uitspraken", "uit": "rechtspraak staat uit"},
]), 1)


def test_een_stap_telt_alleen_als_de_bron_gebruikt_is():
    p = pad.bouw([OVERZICHT, _lees(LEIDRAAD25)], bronnen=[IW25], labels={IW25: "Invorderingswet 1990, artikel 25"})
    assert [(s["verbinding"], s["naar"]) for s in p["stappen"]] == [("beleidsregels", LEIDRAAD25)]
    stap = p["stappen"][0]
    assert stap["van"] == IW25 and stap["rang"] == "Gepubliceerd beleid" and stap["ronde"] == 1
    assert p["knopen"] == [IW25, LEIDRAAD25]
    # Wat de omgeving alleen noemde (de Successiewet) en de bron die uit stond, staan er niet op; de lege soort wel,
    # als leemte.
    assert p["leemtes"] == [{"van": IW25, "van_label": "Invorderingswet 1990, artikel 25", "verbinding": "standpunten"}]
    assert p["route"] == ("Invorderingswet 1990, artikel 25 → Leidraad Invordering 2008, artikel 25 (gepubliceerd "
                          "beleid); niets gevonden: standpunt")


def test_een_bron_in_het_antwoord_telt_als_gebruikt_ook_ongelezen():
    p = pad.bouw([OVERZICHT], bronnen=[BESLUIT6])
    assert [s["naar"] for s in p["stappen"]] == [BESLUIT6]
    assert p["route"].startswith("Artikel 25 → Uitvoeringsbesluit Invorderingswet 1990, artikel 6;")


def test_een_lid_van_een_gelezen_artikel_raakt_het_artikel():
    lees_lid = Aanroep("get_lid", {"bwb_id": "BWBR0004772", "artikel": "6", "lid": "1"}, '{"status":"ok","resultaten":[]}')
    assert [s["naar"] for s in pad.bouw([OVERZICHT, lees_lid])["stappen"]] == [BESLUIT6]


def test_de_losse_verbindingstools_leggen_dezelfde_verbindingen():
    grondslag = Aanroep("grondslagen", {"bwb_id": "BWBR0004770", "artikel": "25"}, json.dumps(
        {"status": "ok", "volledig": True, "aantal": 1,
         "resultaten": [{"relatie": "berust-op-mij", "doel": "urn:bwb:BWBR0004772", "citeertitel": "Uitvoeringsbesluit"}]}))
    uitspraken = Aanroep("zoek_uitspraken", {"bwb_id": "BWBR0004770", "artikel": "25"}, json.dumps(
        {"status": "ok", "volledig": True, "aantal": 1, "resultaten": [{"id": "ECLI:NL:HR:2005:AR7930", "label": "HR"}]}))
    standpunt = Aanroep("zoek_standpunten", {"bwb_id": "BWBR0004770", "artikel": "25"},
                        json.dumps({"status": "ok", "volledig": True, "aantal": 0, "resultaten": []}))
    geldigheid = Aanroep("geldigheid", {"bwb_id": "BWBR0004770", "artikel": "27a"}, json.dumps(
        {"status": "ok", "resultaten": [{"bekendmakingen": ["stb-2023-499"], "dossiersBepaling": "36418"}]}))
    p = pad.bouw([grondslag, uitspraken, standpunt, geldigheid],
                 bronnen=["urn:bwb:BWBR0004772", "ECLI:NL:HR:2005:AR7930", "stb-2023-499", "kst-36418"])
    assert [(s["verbinding"], s["naar"], s.get("rang")) for s in p["stappen"]] == [
        ("grondslag", "urn:bwb:BWBR0004772", "Norm"), ("uitspraken", "ECLI:NL:HR:2005:AR7930", "Uitleg"),
        ("wijzigingen", "stb-2023-499", "Uitleg"), ("kamerstukken", "kst-36418", "Uitleg")]
    assert p["leemtes"][0]["verbinding"] == "standpunten"


def test_zonder_verbinding_geen_pad_en_een_fout_telt_niet():
    zoek = Aanroep("search_wetgeving", {"query": "uitstel"}, '{"status":"ok","resultaten":[{"iri":"urn:bwb:X"}]}')
    fout = Aanroep("verwijst_naar_deze", {"bwb_id": "BWBR0004770", "artikel": "25"}, '{"status":"error","reden":"x"}')
    assert pad.bouw([zoek, fout, _lees(IW25)]) == {}


def test_aanroepen_uit_de_berichten_met_ronde_en_zonder_fouten():
    messages = [
        {"role": "user", "content": "vraag"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "a", "name": "omgeving",
                                           "input": {"bwb_id": "BWBR0004770", "artikel": "25"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": "{}"}]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "b", "name": "get_artikel", "input": {}},
                                          {"type": "tool_use", "id": "c", "name": "get_lid", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "b", "content": "{}"},
                                     {"type": "tool_result", "tool_use_id": "c", "content": "x", "is_error": True}]},
    ]
    uit = pad.aanroepen_uit(messages)
    assert [(a.tool, a.ronde) for a in uit] == [("omgeving", 1), ("get_artikel", 2)]


def test_de_route_is_begrensd():
    stappen = [{"van": "a", "van_label": "A", "verbinding": "verwijst_naar", "naar": f"n{i}", "naar_label": f"N{i}"}
               for i in range(pad.MAX_ROUTE + 3)]
    tekst = pad.route(stappen, [])
    assert tekst.count("→") == pad.MAX_ROUTE + 1 and tekst.endswith("(+3)")


def test_een_id_in_de_antwoordtekst_telt_als_gebruikt_maar_een_bwb_iri_niet():
    uitspraken = Aanroep("zoek_uitspraken", {"bwb_id": "BWBR0004770", "artikel": "25"}, json.dumps(
        {"status": "ok", "volledig": True, "aantal": 2, "resultaten": [{"id": "ECLI:NL:HR:2005:AR7930"}, {"id": "ECLI:NL:HR:2001:AB1429"}]}))
    p = pad.bouw([uitspraken, OVERZICHT], tekst=f"Zie ECLI:NL:HR:2005:AR7930 en {BESLUIT6}.")
    assert [s["naar"] for s in p["stappen"]] == ["ECLI:NL:HR:2005:AR7930"]


def test_een_passage_die_de_bepaling_noemt_is_een_stap_naar_de_kennisbank():
    noemt = Aanroep("zoek_in_document", {"bepaling": IW25, "scope": "kennisbank"}, json.dumps(
        {"status": "ok", "volledig": True, "aantal": 1, "resultaten": [{"vindplaats": "doc:kb1:p2", "tekst": "art. 25"}]}))
    leeg = Aanroep("zoek_in_document", {"bepaling": IW25}, json.dumps({"status": "ok", "volledig": True, "resultaten": []}))
    p = pad.bouw([noemt, leeg], bronnen=["doc:kb1:p2"])
    assert [(s["verbinding"], s["naar"], s["rang"]) for s in p["stappen"]] == [("kennisbank", "doc:kb1:p2", "Intern beleid")]
    assert p["leemtes"][0]["verbinding"] == "documenten"


# ── review dec 2026, GT8: graaf-id's zoals bronmodel.vindplaats ze bouwt, vergeleken op hele segmenten ─────────────────

AWB = "BWBR0005537"
AWB_3_40 = f"urn:bwb:{AWB}:artikel:3%3A40"


def test_het_anker_codeert_het_artikelnummer_zoals_de_graaf():
    assert pad._anker_id({"bwb_id": AWB, "artikel": "3:40", "lid": "1"}) == f"{AWB_3_40}:lid:1"
    assert pad._anker_id({"bwb_id": AWB, "artikel": "3:40"}) == AWB_3_40


def test_artikel_3_is_geen_deel_van_artikel_3_40():
    """Een gelezen artikel 3 maakte artikel 3:40 (en 3:4) 'gebruikt' door een vergelijking op tekens."""
    stap = Aanroep("verwijst_naar_deze", {"bwb_id": AWB, "artikel": "3:2"}, json.dumps(
        {"status": "ok", "volledig": True, "aantal": 1, "resultaten": [{"id": AWB_3_40, "label": "Artikel 3:40"}]}))
    lees_3 = Aanroep("get_artikel", {"bwb_id": AWB, "artikel": "3"}, '{"status":"ok","resultaten":[]}')
    assert pad.bouw([stap, lees_3]).get("stappen") in (None, [])
    assert not pad._raakt(f"urn:bwb:{AWB}:artikel:3", {AWB_3_40})
    assert not pad._raakt(f"urn:bwb:{AWB}:artikel:3", {f"urn:bwb:{AWB}:artikel:3:40"})
    # Wie artikel 3:40 leest, gebruikt het wel, en een lid ervan raakt het.
    lees_340 = Aanroep("get_artikel", {"bwb_id": AWB, "artikel": "3:40"}, '{"status":"ok","resultaten":[]}')
    assert [s["naar"] for s in pad.bouw([stap, lees_340])["stappen"]] == [AWB_3_40]
    assert pad._raakt(AWB_3_40, {f"{AWB_3_40}:lid:2"}) and pad._raakt(f"{AWB_3_40}:lid:2", {AWB_3_40})


def test_een_nummer_zonder_graafadres_is_geen_knoop():
    leidraad = Aanroep("verwijst_naar_deze", {"bwb_id": "BWBR0024096", "nummer": "25.1"}, json.dumps(
        {"status": "ok", "volledig": True, "aantal": 1, "resultaten": [{"id": IW25, "label": "Artikel 25"}]}))
    p = pad.bouw([leidraad], bronnen=[IW25])
    assert [s["naar"] for s in p["stappen"]] == [IW25]
    assert p["knopen"] == [IW25]
