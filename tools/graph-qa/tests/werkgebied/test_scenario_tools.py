"""Lex leest de juridische scenario's (G10b, plan methode-gaten fase 2b): lezen bij de api langs de regelpoort, alleen
lezen, afgeleide duiding (nooit grounding), en de scenario's en praktijkvoorbeelden in het dossier van het gesprek.
Zonder scenario's en met één praktijkvoorbeeld is het dossier byte-gelijk."""
from __future__ import annotations

import json

import httpx

from agent import tools
from agent.profielen import TOOLS_VAN_WETSANALYSE
from agent.regel_read import RegelReadApi
from agent.spoorbronnen import bron_van
from agent.tools.begrip_tools import AFGELEIDE_TOOL_NAMEN
from agent.tools.scenario_tools import MAX_STAPPEN, SCENARIO_TOOL_NAMEN, compact_scenario, dispatch_scenario
from agent.werkgebied_context import context_tekst
from fakes import make_settings

WG = {"naam": "Termijnen", "analysevraag": "Wanneer is een aanslag invorderbaar?",
      "praktijkvoorbeeld": "Een burger krijgt een aanslag."}

STAP = {
    "nr": "S01.1", "gebeurtenis": "De ontvanger legt de aanslag op.", "soort": "handeling", "moment": "dag 0",
    "rechtsfeit": {"markering_id": "m1", "markering_bestaat": True, "markering_label": "aanslag opleggen",
                   "begrip_id": "b1", "begrip_bestaat": False, "begrip_label": "aanslag"},
    "toestand_voor": [{"tekst": "geen schuld", "stand": "geanalyseerd", "verwijzing": None}],
    "toestand_na": [{"tekst": "belastingschuld", "stand": "geanalyseerd",
                     "verwijzing": {"soort": "begrip", "id": "b2", "bestaat": True, "label": "belastingschuld"}}],
    "rechtsgevolgen": [{"effect": "ontstaat",
                        "rechtsbetrekking": {"tekst": "betalingsverplichting", "stand": "nog niet geanalyseerd"},
                        "grondslag": {"relatie_id": "rel1", "bestaat": True, "label": "art. 9 lid 1"}}],
    "bronnen": [{"soort": "markering", "id": "m1", "bestaat": True, "label": "art. 9 lid 1"}],
    "buiten_werkgebied": None, "toelichting": "",
}
SCENARIO = {"id": "sc1", "werkgebied_id": "w1", "sid": "S01", "nr": 1, "status": "concept", "revisie": 2,
            "naam": "Aanslag op tijd betaald", "happy": True, "variant_van_sid": "",
            "inhoud": {"rechtssubject": {"rol": "belastingschuldige", "omschrijving": ""}, "stappen": [STAP],
                       "praktijkvoorbeeld_id": "pv1"}}


def test_de_scenariotool_is_afgeleide_duiding_van_wetsanalyse():
    assert SCENARIO_TOOL_NAMEN <= AFGELEIDE_TOOL_NAMEN
    assert SCENARIO_TOOL_NAMEN <= {t["name"] for t in tools.TOOLS}
    assert SCENARIO_TOOL_NAMEN <= TOOLS_VAN_WETSANALYSE
    assert bron_van("get_scenario").label == "Juridische scenario's"


def test_get_scenario_toont_elke_stap_met_wat_er_juridisch_verandert():
    uit = compact_scenario(SCENARIO)
    assert uit["sid"] == "S01" and uit["scenario_status"] == "te_doen" and uit["happy"] is True
    assert uit["rechtssubject"] == {"rol": "belastingschuldige"} and uit["praktijkvoorbeeld_id"] == "pv1"
    [stap] = uit["stappen"]
    assert stap["rechtsfeit"] == ["markering aanslag opleggen", "begrip aanslag (bestaat niet meer)"]
    assert stap["toestand_na"] == [{"tekst": "belastingschuld", "stand": "geanalyseerd",
                                    "verwijzing": "begrip belastingschuld"}]
    assert stap["rechtsgevolgen"] == [{"effect": "ontstaat", "tekst": "betalingsverplichting",
                                       "stand": "nog niet geanalyseerd", "grondslag": "relatie art. 9 lid 1"}]
    assert "buiten_werkgebied" not in stap and "toelichting" not in stap


def test_een_lang_scenario_zegt_dat_het_niet_volledig_is():
    lang = {**SCENARIO, "inhoud": {**SCENARIO["inhoud"], "stappen": [STAP] * (MAX_STAPPEN + 1)}}
    uit = compact_scenario(lang)
    assert uit["volledig"] is False and len(uit["stappen"]) == MAX_STAPPEN


class _Port:
    werkgebied_id = "w1"

    def __init__(self):
        self.gevraagd = []

    def scenarios(self, wg):
        self.gevraagd.append(("lijst", wg))
        return {"status": "ok", "scenarios": [SCENARIO]}

    def scenario(self, wg, sid):
        self.gevraagd.append(("een", wg, sid))
        return {"status": "ok", "scenario": SCENARIO}


def test_een_korte_naam_zoekt_het_scenario_in_de_lijst():
    port = _Port()
    uit = json.loads(dispatch_scenario("get_scenario", {"scenario_id": "S1"}, port))
    assert uit["bewijssoort"] == "scenario" and uit["id"] == "sc1" and port.gevraagd == [("lijst", "w1")]
    weg = json.loads(dispatch_scenario("get_scenario", {"scenario_id": "S07"}, port))
    assert weg["status"] == "invalid_request" and weg["reden"] == "scenario_bestaat_niet"


def test_een_id_leest_het_scenario_in_het_gegeven_werkgebied():
    port = _Port()
    uit = json.loads(dispatch_scenario("get_scenario", {"scenario_id": "sc1", "werkgebied_id": "w2"}, port))
    assert uit["status"] == "ok" and port.gevraagd == [("een", "w2", "sc1")]


def test_zonder_werkgebied_of_poort_een_fout_geen_leeg_resultaat():
    class Los(_Port):
        werkgebied_id = ""
    uit = json.loads(dispatch_scenario("get_scenario", {"scenario_id": "sc1"}, Los()))
    assert uit["reden"] == "werkgebied_onbekend"
    uit = json.loads(dispatch_scenario("get_scenario", {"scenario_id": "sc1"}, None))
    assert uit["status"] == "unavailable"


def test_de_poort_leest_alleen_bij_de_api():
    gezien = []

    def antwoord(request: httpx.Request) -> httpx.Response:
        gezien.append((request.method, request.url.path, request.headers["X-User-Id"]))
        if request.url.path.endswith("/scenarios"):
            return httpx.Response(200, json={"scenarios": [SCENARIO]})
        return httpx.Response(200, json=SCENARIO)

    settings = make_settings(wetsanalyse_api_url="http://api", wetsanalyse_api_token="t")
    port = RegelReadApi(settings, "u1", "w1", transport=httpx.MockTransport(antwoord))
    assert port.scenarios("w1")["scenarios"][0]["id"] == "sc1"
    assert port.scenario("w1", "sc1")["scenario"]["sid"] == "S01"
    assert gezien == [("GET", "/v1/werkgebieden/w1/scenarios", "u1"), ("GET", "/v1/werkgebieden/w1/scenarios/sc1", "u1")]


def test_via_dispatch_met_de_regelpoort():
    uit = json.loads(tools.dispatch("get_scenario", None, {"scenario_id": "sc1"}, None, regels=_Port()))
    assert uit["status"] == "ok" and uit["naam"] == "Aanslag op tijd betaald"


def test_zonder_scenarios_en_met_een_voorbeeld_is_het_dossier_byte_gelijk():
    voor = context_tekst(WG)
    assert voor == ("Werkgebied: Termijnen\nAnalysevraag: Wanneer is een aanslag invorderbaar?\n"
                    "Praktijkvoorbeeld: Een burger krijgt een aanslag.")
    een = {**WG, "praktijkvoorbeelden": [{"id": "pv1", "tekst": "Een burger krijgt een aanslag.",
                                          "meest_gangbaar": True}],
           "scenarios": {"telling": 0, "afgekapt": 0, "scenarios": []}}
    assert context_tekst(een) == voor


def test_meer_praktijkvoorbeelden_en_de_scenarios_staan_in_het_dossier():
    wg = {**WG, "praktijkvoorbeelden": [{"id": "pv1", "tekst": "Een burger betaalt op tijd.", "meest_gangbaar": True},
                                        {"id": "pv2", "tekst": "Een burger betaalt niet."}],
          "scenarios": {"telling": 2, "afgekapt": 1, "scenarios": [
              {"id": "sc1", "sid": "S01", "naam": "Op tijd betaald", "happy": True, "status": "concept",
               "variant_van": "", "stappen": 3, "buiten_werkgebied": 0},
              {"id": "sc2", "sid": "S02", "naam": "Niet betaald", "happy": False, "status": "beoordeeld",
               "variant_van": "S01", "stappen": 1, "buiten_werkgebied": 1}]}}
    tekst = context_tekst(wg)
    assert ("Praktijkvoorbeelden (van gangbaar naar zeldzaam):\n1. Een burger betaalt op tijd. (meest gangbaar)\n"
            "2. Een burger betaalt niet.") in tekst
    assert "Praktijkvoorbeeld:" not in tekst
    assert tekst.endswith("Juridische scenario's (analyse-uitkomsten; lees een scenario met get_scenario):\n"
                          "- S01 Op tijd betaald (concept, happy, 3 stappen) [sc1]\n"
                          "- S02 Niet betaald (beoordeeld, variant van S01, 1 stap, 1 buiten het werkgebied) [sc2]\n"
                          "(en 1 meer)")
    assert "Juridische scenario's" not in context_tekst(wg, scenarios=False)


def test_een_stap_buiten_het_werkgebied_zonder_reden_valt_er_toch_buiten():
    """De reden is optioneel (10 dec 2026): een lege reden mag niet lezen als "binnen het werkgebied"."""
    stap = compact_scenario(SCENARIO | {"inhoud": SCENARIO["inhoud"] | {
        "stappen": [STAP | {"buiten_werkgebied": {"reden": ""}}]}})["stappen"][0]
    assert stap["buiten_werkgebied"] == "valt buiten het werkgebied"
    stap = compact_scenario(SCENARIO | {"inhoud": SCENARIO["inhoud"] | {
        "stappen": [STAP | {"buiten_werkgebied": {"reden": "Hoort bij de AWR."}}]}})["stappen"][0]
    assert stap["buiten_werkgebied"] == "Hoort bij de AWR."
