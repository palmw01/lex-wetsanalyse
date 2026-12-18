"""Lex vult het juridisch scenario aan uit de analyse (plan methode-gaten fase 5, deel 5c, G10e met Lex).

De route is code: het stapvoorstel van 5b naast het gesprek, zonder model. Alleen een stap met een gat krijgt één
modelstap die een vraag stelt met hoogstens twee kandidaten; de code toetst dat elke kandidaat een bestaande markering van
de klasse Rechtsbetrekking is. Een antwoord wordt een concept in een revisie van het scenario, nooit een relatie in de
annotatielaag. Zonder gat: geen modelstap en 0 tokens.
"""
from __future__ import annotations

import asyncio
import copy

import pytest

from agent import jas_relaties
from agent import scenario_aanvullen as sa
from agent.models import SCENARIO_ACTIES, ChatRequest, IntakeActie
from fakes import FakeGraph, FakeLLM, make_settings, response, tool_block

WID, SID = "wg1", "sc-0001"
BRON1, BRON2 = "urn:bwb:BWBR0004770:artikel:9:lid:1", "urn:bwb:BWBR0004770:artikel:11:lid:1"

SCENARIO = {"id": SID, "sid": "S01", "naam": "Aanslag tot aanmaning", "happy": True, "revisie": 3, "status": "concept",
            "inhoud": {"naam": "Aanslag tot aanmaning", "happy": True, "praktijkvoorbeeld_id": "", "variant_van": "",
                       "afwijking": "", "rechtssubject": {"rol": "belastingschuldige", "naam": "Jansen (voorbeeld)"},
                       "toelichting": "",
                       "stappen": [
                           {"id": "st-1", "nr": "S01.1", "gebeurtenis": "De aanslag wordt opgelegd", "moment": "",
                            "soort": "handeling", "rechtsfeit": None, "toestand_voor": [], "toestand_na": [],
                            "rechtsgevolgen": [{"effect": "ontstaat", "grondslag": None, "rechtsbetrekking": {
                                "tekst": "Jansen moet de aanslag betalen", "verwijzing": None, "bronnen": [],
                                "stand": "nog_niet_geanalyseerd"}}],
                            "bronnen": [{"soort": "bronselectie", "id": "bs1", "bestaat": True, "label": "art. 9"}],
                            "buiten_werkgebied": None, "toelichting": "", "deelvragen": []},
                           {"id": "st-2", "nr": "S01.2", "gebeurtenis": "De betalingstermijn verstrijkt", "moment": "",
                            "soort": "tijdsverloop", "rechtsfeit": None, "toestand_voor": [], "toestand_na": [],
                            "rechtsgevolgen": [], "bronnen": [], "buiten_werkgebied": None, "toelichting": "",
                            "deelvragen": ["dv2"]},
                           {"id": "st-3", "nr": "S01.3", "gebeurtenis": "De ontvanger stuurt een aanmaning", "moment": "",
                            "soort": "handeling", "rechtsfeit": None, "toestand_voor": [], "toestand_na": [],
                            "rechtsgevolgen": [], "bronnen": [], "buiten_werkgebied": None, "toelichting": "",
                            "deelvragen": []}]}}

WERKGEBIED = {"id": WID, "naam": "Invordering", "analysevraag": "Wanneer volgt een aanmaning?",
              "bronnen": [{"id": "bs1", "bron_iri": BRON1, "label": "Artikel 9, lid 1"},
                          {"id": "bs2", "bron_iri": BRON2, "label": "Artikel 11, lid 1"}],
              "deelvragen": [{"id": "dv2", "vraag": "Wanneer is de aanslag invorderbaar?", "bronnen": ["bs2"],
                              "stappen": ["st-2"]}]}

WEERGAVE = {BRON1: {"elementen": [{"id": "e1", "klasse": "Rechtssubject", "tekst": "de belastingschuldige",
                                   "lifecycle": "accepted"}]},
            BRON2: {"elementen": [
                {"id": "e7", "klasse": "Rechtsbetrekking", "tekst": "is de belastingschuldige de aanslag verschuldigd",
                 "lifecycle": "accepted"},
                {"id": "e8", "klasse": "Rechtsbetrekking", "tekst": "oud", "lifecycle": "accepted", "verouderd": True},
                {"id": "e9", "klasse": "Rechtsbetrekking", "tekst": "afgewezen", "lifecycle": "rejected"},
                {"id": "e11", "klasse": "Rechtsbetrekking", "tekst": "vervangen", "lifecycle": "vervangen"},
                {"id": "e12", "klasse": "Rechtsbetrekking", "tekst": "is de ontvanger bevoegd tot aanmanen",
                 "lifecycle": "voorgesteld"},
                {"id": "e10", "klasse": "Rechtsgevolg", "tekst": "vervalt de termijn", "lifecycle": "accepted"}]}}


def _voorstel(scenario):
    """Het voorstel van 5b in zijn vorm: een stap zonder rechtsgevolgen heeft hier het gat `geen_relatie`."""
    stappen = []
    for s in scenario["inhoud"]["stappen"]:
        gaten = [] if s["rechtsgevolgen"] else [{"code": "geen_relatie", "reden": "Geen relatie draagt deze stap."}]
        stappen.append({"stap_id": s["id"], "nr": s["nr"], "gebeurtenis": s["gebeurtenis"],
                        "toen": {"toestand_voor": [], "toestand_na": s["toestand_na"],
                                 "rechtsgevolgen": s["rechtsgevolgen"]},
                        "voorstel": {}, "overnemen": [], "verschillen": [], "gaten": gaten, "over_te_nemen": 0})
    met_gat = sum(1 for s in stappen if s["gaten"])
    return {"scenario_id": scenario["id"], "sid": "S01", "revisie": scenario["revisie"], "status": "concept",
            "telling": {"stappen": len(stappen), "met_voorstel": len(stappen) - met_gat, "met_gat": met_gat,
                        "over_te_nemen": 0}, "stappen": stappen}


class NepApi:
    """Lezen, en alleen `wijzig_scenario` schrijft: een relatie in de laag of een andere schrijfaanroep laat de test falen."""

    def __init__(self, scenarios=None, conflict=False) -> None:
        self.scenarios = copy.deepcopy([SCENARIO] if scenarios is None else scenarios)
        self.conflict = conflict
        self.wijzigingen: list[dict] = []

    async def lijst_scenarios(self, werkgebied_id):
        assert werkgebied_id == WID
        return copy.deepcopy(self.scenarios)

    async def haal_werkgebied(self, werkgebied_id):
        return WERKGEBIED

    async def scenario_voorstel(self, werkgebied_id, scenario_id):
        return _voorstel(next(s for s in self.scenarios if s["id"] == scenario_id))

    async def haal_weergave(self, bron_iri, vorm):
        assert vorm == "lijst"
        return WEERGAVE[bron_iri]

    async def wijzig_scenario(self, werkgebied_id, scenario_id, verwachte_revisie, inhoud):
        from agent.wetsanalyse_api import WetsanalyseApiFout
        if self.conflict:
            raise WetsanalyseApiFout("conflict", status=412)
        self.wijzigingen.append({"revisie": verwachte_revisie, "inhoud": inhoud})
        s = next(s for s in self.scenarios if s["id"] == scenario_id)
        s["inhoud"] = copy.deepcopy(inhoud)
        for i, stap in enumerate(s["inhoud"]["stappen"], 1):  # de leesvelden zet de api er weer bij
            stap.update(nr=f"S01.{i}", deelvragen=[])
        s["revisie"] += 1
        return copy.deepcopy(s)

    async def aclose(self):
        return None

    def __getattr__(self, naam):
        raise AssertionError(f"de route roept {naam} aan")


def _beurt(vraag, *, api, llm=None, actie=None, intake_actie=None, werkgebied=WID, onderwerp=None):
    from agent.agent import answer_stream

    llm = llm or FakeLLM([])
    settings = make_settings(wetsanalyse_api_url="http://api", wetsanalyse_api_token="t")

    async def run():
        return [e async for e in answer_stream(vraag, "g1", settings=settings, llm=llm, graph=FakeGraph(results=""),
                                               actie=actie, intake_actie=intake_actie, user_id="u1",
                                               werkgebied_id=werkgebied, onderwerp=onderwerp,
                                               agent_api=lambda s, u: api)]
    return asyncio.run(run()), llm


def _tekst(events):
    return "".join(e["content"] for e in events if e["type"] == "token")


def _kaart(events):
    kaarten = [e["vraagkaart"] for e in events if e["type"] == "vraagkaart"]
    assert len(kaarten) <= 1
    if kaarten:
        IntakeActie.model_validate({"intake_id": kaarten[0]["intake_id"], "stap": kaarten[0]["stap"],
                                    "deelvraag_id": kaarten[0]["deelvraag_id"]})
    return kaarten[0] if kaarten else None


def _model_kiest(*ids, vraag="Ontstaat hier de plicht om de aanslag te betalen?"):
    return FakeLLM([response([tool_block("t1", sa.TOOL, {"vraag": vraag, "kandidaten": list(ids)})], "tool_use")])


# --- herkennen ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("vraag", [
    "Vul het scenario aan uit de analyse",
    "Kun je het juridisch scenario aanvullen met de annotaties?",
    "vul scenario S01 aan uit de relaties",
])
def test_de_vaste_vormen_worden_herkend(vraag):
    assert sa.is_aanvulvraag(vraag)


@pytest.mark.parametrize("vraag", [
    "Stel het juridisch scenario op",          # de stap `scenario` van de intake: uit het praktijkvoorbeeld
    "Vul het praktijkvoorbeeld aan",
    "Wat zegt de analyse over artikel 9?",
    "Vul het scenario aan",                    # zonder de analyse als bron blijft het de intake
])
def test_andere_vragen_niet(vraag):
    assert not sa.is_aanvulvraag(vraag)


def test_de_actie_vraagt_een_werkgebied():
    assert SCENARIO_ACTIES == (sa.ACTIE,)
    assert ChatRequest(question="Vul het scenario aan", actie="scenario_aanvullen", werkgebied_id=WID).actie
    with pytest.raises(ValueError):
        ChatRequest(question="Vul het scenario aan", actie="scenario_aanvullen")


# --- de kandidaten en de toets ----------------------------------------------------------------------------------------

def test_alleen_actuele_markeringen_van_de_klasse_rechtsbetrekking():
    aanbod = sa.kandidaten([{**WEERGAVE[BRON2], "label": "Artikel 11, lid 1"}, {**WEERGAVE[BRON1], "label": "Artikel 9"}])
    assert [k["id"] for k in aanbod] == ["e7", "e12"], "afgewezen (rejected), vervangen en verouderd vallen weg"
    assert aanbod[0]["bepaling"] == "Artikel 11, lid 1"
    assert [k["voorstel"] for k in aanbod] == [False, True]


def test_de_toets_laat_een_verzonnen_id_weg_en_begrenst():
    aanbod = [{"id": i, "tekst": i, "bepaling": "b"} for i in ("a", "b", "c")]
    assert [k["id"] for k in sa.toets(["x", "c", "c", "a", "b"], aanbod)] == ["c", "a"]
    assert sa.toets([], aanbod) == []


# --- de route ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("vraag,actie", [("Vul het scenario aan uit de analyse", None),
                                         ("Vul het scenario aan", "scenario_aanvullen")])
def test_de_route_zet_het_scenario_naast_het_gesprek_en_vraagt_bij_het_gat(vraag, actie):
    api = NepApi()
    events, llm = _beurt(vraag, api=api, actie=actie, llm=_model_kiest("e7", "verzonnen-id"))
    [artefact] = [e["artefact"] for e in events if e["type"] == "artefact"]
    assert artefact == {"soort": "scenario", "titel": "Aanslag tot aanmaning",
                        "ref": {"werkgebied_id": WID, "scenario_id": SID}}
    assert _tekst(events).startswith("Van de 3 stappen vult de analyse er 1")
    # Eén modelstap, bij het eerste gat (stap 2): zijn bronnen komen van de deelvraag die eraan hangt.
    assert len(llm.calls) == 1 and llm.calls[0]["tool_choice"] == {"type": "tool", "name": sa.TOOL}
    assert "e7" in str(llm.calls[0]["messages"]) and "e10" not in str(llm.calls[0]["messages"])
    kaart = _kaart(events)
    assert (kaart["intake_id"], kaart["modus"], kaart["stap"], kaart["deelvraag_id"]) == (f"sc-{SID}-t2", "scenario",
                                                                                         "sc_gat", "st-2")
    assert [o["waarde"] for o in kaart["opties"]] == ["e7"], "een verzonnen kandidaat valt weg"
    assert (kaart["nr"], kaart["totaal"]) == (1, 2)
    assert api.wijzigingen == [], "de route zelf schrijft niets"
    assert not [e for e in events if e["type"] == "error"]


def test_zonder_markeringen_bij_de_stap_stelt_de_code_de_vraag():
    leeg = {**WERKGEBIED, "deelvragen": []}
    api = NepApi()
    api.haal_werkgebied = lambda _w: _klaar(leeg)  # type: ignore[method-assign]
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api)
    assert llm.calls == []
    kaart = _kaart(events)
    assert kaart["vraag"] == sa.vaste_vraag({"nr": "S01.2", "gebeurtenis": "De betalingstermijn verstrijkt"})
    assert kaart["opties"] == []


async def _klaar(waarde):
    return waarde


def test_zonder_gat_geen_modelstap_en_geen_tokens():
    vol = copy.deepcopy(SCENARIO)
    for s in vol["inhoud"]["stappen"]:
        s["rechtsgevolgen"] = SCENARIO["inhoud"]["stappen"][0]["rechtsgevolgen"]
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=NepApi([vol]))
    assert llm.calls == [], "zonder gat: 0 tokens"
    assert _kaart(events) is None
    assert [e["artefact"]["soort"] for e in events if e["type"] == "artefact"] == ["scenario"]


def test_vraag_lex_op_een_scenario_vult_dat_scenario_aan():
    """*Vul dit scenario aan uit de analyse* bij een variant: het onderwerp wijst het scenario aan (acc 9 dec 2026: de
    code koos altijd het happy scenario)."""
    variant = copy.deepcopy(SCENARIO)
    variant.update(id="sc-0002", sid="S02", naam="Uitstel", happy=False)
    for st in variant["inhoud"]["stappen"]:
        st["rechtsgevolgen"] = SCENARIO["inhoud"]["stappen"][0]["rechtsgevolgen"]

    class MetScenario(NepApi):
        async def haal_scenario(self, werkgebied_id, scenario_id):
            return next(x for x in self.scenarios if x["id"] == scenario_id)

    events, llm = _beurt("Vul dit scenario aan uit de analyse", api=MetScenario([SCENARIO, variant]),
                         actie="scenario_aanvullen",
                         onderwerp={"soort": "scenario", "werkgebied_id": WID, "id": "sc-0002", "label": "S02 Uitstel"})
    assert llm.calls == [], "de variant heeft geen gat: geen modelstap"
    [art] = [e["artefact"] for e in events if e["type"] == "artefact"]
    assert art["soort"] == "scenario" and art["ref"]["scenario_id"] == "sc-0002"


def test_zonder_scenario_een_vaste_zin():
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=NepApi([]))
    assert llm.calls == [] and _tekst(events) == sa.GEEN_SCENARIO
    assert not [e for e in events if e["type"] == "artefact"]


def test_buiten_een_werkgebied_een_vaste_zin():
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=NepApi(), werkgebied=None)
    assert llm.calls == [] and sa.GEEN_WERKGEBIED in _tekst(events)


# --- het antwoord -----------------------------------------------------------------------------------------------------

def _klik(**kw):
    return {"intake_id": f"sc-{SID}-t2", "stap": "sc_gat", "deelvraag_id": "st-2", "actie": "antwoord", **kw}


def test_een_gekozen_kandidaat_wordt_een_concept_in_het_scenario():
    api = NepApi()
    events, llm = _beurt("is de belastingschuldige de aanslag verschuldigd", api=api,
                         intake_actie=_klik(keuzes=["e7"]))
    assert llm.calls == [], "stap 3 heeft geen bronnen: de volgende vraag stelt de code"
    [w] = api.wijzigingen
    assert w["revisie"] == 3
    stap = w["inhoud"]["stappen"][1]
    assert stap["rechtsgevolgen"] == [{"effect": "ontstaat", "grondslag": None, "rechtsbetrekking": {
        "tekst": "is de belastingschuldige de aanslag verschuldigd", "verwijzing": {"soort": "markering", "id": "e7"},
        "bronnen": []}}]
    assert stap["toestand_na"] == [stap["rechtsgevolgen"][0]["rechtsbetrekking"]]
    # De leesvelden zijn weg: het contract weigert ze.
    assert "nr" not in stap and "deelvragen" not in stap and "'stand'" not in str(w["inhoud"])
    assert _tekst(events).startswith(sa.OPGESLAGEN)
    kaart = _kaart(events)
    assert kaart["deelvraag_id"] == "st-3"
    assert (kaart["nr"], kaart["totaal"]) == (2, 2), "de teller blijft absoluut: 2 van de 2 gaten bij de start"


def test_een_kandidaat_die_geen_rechtsbetrekking_is_wordt_niet_opgenomen():
    api = NepApi()
    events, _ = _beurt("vervalt de termijn", api=api, intake_actie=_klik(keuzes=["e10"]),
                       llm=_model_kiest("e7"))
    assert api.wijzigingen == []
    assert _tekst(events).startswith(sa.NIET_TOEGEPAST)
    assert _kaart(events)["deelvraag_id"] == "st-2", "dezelfde stap opnieuw"


def test_getypt_antwoord_zonder_markering():
    api = NepApi()
    _beurt("de plicht om te betalen", api=api, intake_actie=_klik(tekst="De plicht om te betalen wordt opeisbaar"))
    rb = api.wijzigingen[0]["inhoud"]["stappen"][1]["rechtsgevolgen"][0]["rechtsbetrekking"]
    assert rb == {"tekst": "De plicht om te betalen wordt opeisbaar", "verwijzing": None, "bronnen": []}


def test_overslaan_en_stoppen_schrijven_niets():
    api = NepApi()
    events, _ = _beurt("overslaan", api=api, intake_actie=_klik(actie="overslaan"))
    assert api.wijzigingen == [] and _tekst(events).startswith(sa.OVERGESLAGEN)
    kaart = _kaart(events)
    assert (kaart["deelvraag_id"], kaart["nr"], kaart["totaal"]) == ("st-3", 2, 2)
    events, _ = _beurt("stop", api=api, intake_actie=_klik(actie="afbreken"))
    assert api.wijzigingen == [] and _tekst(events) == sa.GESTOPT and _kaart(events) is None


def test_een_conflict_slaat_niets_op():
    events, _ = _beurt("x", api=NepApi(conflict=True), intake_actie=_klik(tekst="iets"))
    assert _tekst(events) == sa.CONFLICT and _kaart(events) is None


# --- fixronde 5c: de bevindingen uit de meting van 8 dec 2026 -------------------------------------------------------

def test_de_instructie_vraagt_een_passende_kandidaat_en_een_vraag():
    """Bevinding 1 en 4: generiek, zonder een bepaling als voorbeeld."""
    tekst = sa.systeem()
    assert "Een verkeerde optie is erger dan geen optie" in tekst
    assert "een taak of opdracht van een orgaan in het algemeen" in tekst
    assert "dezelfde bepaling of hetzelfde onderwerp maakt haar niet passend" in tekst
    assert "één vraag met één vraagteken" in tekst
    assert "artikel 3" not in sa.SYSTEEM.lower() and "ontvanger" not in sa.SYSTEEM.lower()


@pytest.mark.parametrize("ruw,verwacht", [
    ("Ontstaat hier de plicht om de aanslag te betalen?", "Ontstaat hier de plicht om de aanslag te betalen?"),
    ("Ontstaat er door de aanmaning een bevoegdheid tot een dwangbevel, of vindt die bevoegdheid haar grondslag al "
     "eerder?", "Ontstaat er door de aanmaning een bevoegdheid tot een dwangbevel?"),
    ("Welke rechtsbetrekking ontstaat hier, en welke bepaling draagt dat?", "Welke rechtsbetrekking ontstaat hier?"),
    ("Ontstaat de betalingsplicht? En is dat wat u wilt vastleggen?", "Ontstaat de betalingsplicht?"),
    ("Is dit een betalingsplicht of een bevoegdheid?", "Is dit een betalingsplicht of een bevoegdheid?"),
    ("Welke rechtsbetrekking ontstaat hier", "Welke rechtsbetrekking ontstaat hier?"),
    ("Wat?", ""), ("", ""),
])
def test_een_vraag_per_kaart(ruw, verwacht):
    assert sa.een_vraag(ruw) == verwacht


def test_de_vaste_vraag_is_een_vraag():
    vraag = sa.vaste_vraag({"nr": "S01.2", "gebeurtenis": "De betalingstermijn verstrijkt"})
    assert vraag.count("?") == 1 and sa.een_vraag(vraag) == vraag


def test_een_dubbele_vraag_van_het_model_wordt_ingekort():
    api = NepApi()
    events, _ = _beurt("Vul het scenario aan uit de analyse", api=api,
                       llm=_model_kiest("e7", vraag="Ontstaat de betalingsplicht, en welke bepaling draagt dat?"))
    assert _kaart(events)["vraag"] == "Ontstaat de betalingsplicht?"


def test_een_kandidaat_die_nog_een_voorstel_is_draagt_dat_voorbehoud():
    """Bevinding 5: op de kaart en in de lijst voor het model."""
    api = NepApi()
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api, llm=_model_kiest("e12"))
    [optie] = _kaart(events)["opties"]
    assert optie["waarde"] == "e12" and optie["label"].endswith("nog een voorstel, niet beoordeeld")
    assert "e12 (Artikel 11, lid 1, nog een voorstel)" in str(llm.calls[0]["messages"])


def test_de_instructie_biedt_een_passende_kandidaat_weer_aan():
    """Nameting 9 dec, bevinding A: na de fixronde bood het model ook een passende markering niet meer aan (het
    dwangbevel bij de aanmaning). De instructie vraagt geen zekerheid meer, maar een betrekking met het rechtssubject
    die door de stap ontstaat, ook na een termijn of onder een voorwaarde uit de bepaling."""
    tekst = sa.SYSTEEM
    assert "Bied een passende markering aan" in tekst
    assert "ook als dat volgens de bepaling pas na een termijn of onder een voorwaarde gebeurt" in tekst
    assert "tussen het rechtssubject van het scenario en een andere partij" in tekst
    assert "Twijfel je" not in tekst and "dezelfde inhoud" not in tekst, "de eis die het aanbod onderdrukte is weg"
    assert "artikel 12" not in tekst.lower() and "dwangbevel" not in tekst.lower(), "generiek, geen maatwerk"


def test_het_model_kent_het_rechtssubject_van_het_scenario():
    """Zonder het rechtssubject kan het model een betrekking met de burger niet onderscheiden van een algemene taak."""
    _, llm = _beurt("Vul het scenario aan uit de analyse", api=NepApi(), llm=_model_kiest("e7"))
    bericht = str(llm.calls[0]["messages"])
    assert "<rechtssubject>\\nbelastingschuldige (Jansen (voorbeeld))\\n</rechtssubject>" in bericht
    assert sa.prompt({"nr": "S01.1", "gebeurtenis": "x"}, "d", []).count("rechtssubject") == 0, "zonder: geen kop"


TAAK = {"id": "e20", "klasse": "Rechtsbetrekking", "lifecycle": "accepted",
        "tekst": "De ontvanger is belast met de invordering van de rijksbelastingen"}
BEVOEGDHEID = {"id": "e21", "klasse": "Rechtsbetrekking", "lifecycle": "accepted",
               "tekst": "kan de invordering geschieden bij een door de ontvanger uit te vaardigen dwangbevel"}


@pytest.mark.parametrize("model_kiest,verwacht", [
    (("e21",), ["e21"]),  # passend: de bevoegdheid tegenover de belastingschuldige wordt een optie
    ((), []),             # niet passend: alleen een algemene taak, het model laat haar weg en vraagt open
], ids=["passend", "niet-passend"])
def test_een_passende_kandidaat_komt_op_de_kaart_een_niet_passende_niet(monkeypatch, model_kiest, verwacht):
    weergave = {**WEERGAVE, BRON2: {"elementen": [TAAK, BEVOEGDHEID]}}
    monkeypatch.setitem(globals(), "WEERGAVE", weergave)
    vraag = "Welke bevoegdheid krijgt de ontvanger tegenover Jansen na de aanmaning?"
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=NepApi(), llm=_model_kiest(*model_kiest, vraag=vraag))
    bericht = str(llm.calls[0]["messages"])
    assert "e20" in bericht and "e21" in bericht, "de code biedt beide markeringen aan; het model kiest"
    kaart = _kaart(events)
    assert [o["waarde"] for o in kaart["opties"]] == verwacht
    assert kaart["vraag"] == vraag and kaart["vrije_tekst"], "zonder optie blijft de vraag open en typt de jurist"


def _voorstel_met(*stappen):
    return {"telling": {"stappen": len(stappen), "met_voorstel": 0, "met_gat": len(stappen), "over_te_nemen": 0},
            "stappen": [{"stap_id": f"st-{i}", "toen": {"rechtsgevolgen": gevolgen},
                         "gaten": [{"code": c} for c in codes]} for i, (codes, gevolgen) in enumerate(stappen, 1)]}


def test_de_samenvatting_telt_een_stap_met_rechtsgevolgen_van_de_jurist_niet_als_open():
    """Bevinding 2: na het aanvullen staan de rechtsgevolgen er, het rechtsfeit nog niet."""
    gegeven = [{"effect": "ontstaat"}]
    na = _voorstel_met((["geen_rechtsfeit"], gegeven), (["geen_rechtsfeit"], gegeven), (["geen_rechtsfeit"], gegeven))
    tekst = sa.samenvatting(na)
    assert "zegt de analyse (nog) niets" not in tekst
    assert "Bij 3 stappen staan de rechtsgevolgen er, door jou gegeven; daar mist de analyse nog het rechtsfeit" in tekst
    gemengd = _voorstel_met((["geen_rechtsfeit"], gegeven), (["geen_relatie"], []), (["toestand_te_lang"], []))
    assert sa.gaten_telling(gemengd) == {"open": 1, "zelf": 1, "signaal": 1}
    tekst = sa.samenvatting(gemengd)
    assert "Bij 1 stap zegt de analyse (nog) niets over wat er juridisch ontstaat." in tekst
    assert "Bij 1 stap staan de rechtsgevolgen er" in tekst and "Bij 1 stap geeft de analyse een signaal" in tekst


def test_een_nieuw_gesprek_na_het_aanvullen_telt_geen_open_gaten():
    vol = copy.deepcopy(SCENARIO)
    for s in vol["inhoud"]["stappen"]:
        s["rechtsgevolgen"] = SCENARIO["inhoud"]["stappen"][0]["rechtsgevolgen"]
    api = NepApi([vol])
    # het voorstel van 5b houdt het gat (geen rechtsfeit), ook nu de rechtsgevolgen er staan
    api.scenario_voorstel = lambda _w, _s: _klaar(_voorstel_met(*[(["geen_rechtsfeit"], [{"effect": "ontstaat"}])] * 3))  # type: ignore[method-assign]
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api)
    assert llm.calls == [] and _kaart(events) is None
    assert "zegt de analyse (nog) niets" not in _tekst(events)


def test_de_teller_is_absoluut_over_de_ronde():
    """Bevinding 3: n van het aantal gaten bij de start, ook als er onderweg gaten dichtgaan of overgeslagen worden."""
    v = _voorstel_met((["geen_rechtsfeit"], [{"effect": "ontstaat"}]), (["geen_rechtsfeit"], []),
                      (["geen_rechtsfeit"], []))
    assert sa.teller(v, {"stap_id": "st-2"}, 3) == (2, 3)
    assert sa.teller(v, {"stap_id": "st-3"}, 3) == (3, 3)
    assert sa.teller(v, {"stap_id": "st-2"}) == (1, 2), "zonder totaal uit de klik: de start van een ronde"


@pytest.mark.parametrize("waarde,verwacht", [
    (f"sc-{SID}-t3", (SID, 3)), ("sc-66ff039c-0e84-406f-8b3b-982fc71d9184-t12",
                                 ("66ff039c-0e84-406f-8b3b-982fc71d9184", 12)),
    ("sc-66ff039c-0e84-406f-8b3b-982fc71d9184", ("66ff039c-0e84-406f-8b3b-982fc71d9184", 0)), ("bk-1", ("", 0)),
])
def test_de_intake_draagt_scenario_en_totaal(waarde, verwacht):
    assert sa.lees_intake(waarde) == verwacht
    if verwacht[0]:
        assert sa.lees_intake(sa.intake_id(verwacht[0], 7)) == (verwacht[0], 7)


# --- fixronde 3: de code sorteert de kandidaten voor (nameting 9 dec 2026, bevinding A) --------------------------------

BRON3 = "urn:bwb:BWBR0004770:artikel:12:lid:1"
DWANGBEVEL = {"id": "880006c438e4", "klasse": "Rechtsbetrekking", "lifecycle": "accepted", "eigenaar_iri": BRON3,
              "tekst": "De invordering van de belastingaanslag kan geschieden bij een door de ontvanger uit te vaardigen "
                       "dwangbevel."}


def _aanmaning_open(bronnen):
    """Het scenario met alleen de aanmaning (stap 3) open, met de gegeven bronselecties als eigen bronnen."""
    sc = copy.deepcopy(SCENARIO)
    stappen = sc["inhoud"]["stappen"]
    stappen[1]["rechtsgevolgen"] = stappen[0]["rechtsgevolgen"]
    stappen[2]["bronnen"] = [{"soort": "bronselectie", "id": b, "bestaat": True, "label": b} for b in bronnen]
    return sc


def _api_met(weergave, bronnen=("bs3",)):
    api = NepApi([_aanmaning_open(bronnen)])
    werkgebied = {**WERKGEBIED, "bronnen": [*WERKGEBIED["bronnen"],
                                            {"id": "bs3", "bron_iri": BRON3, "label": "Artikel 12, lid 1"}]}
    api.haal_werkgebied = lambda _w: _klaar(werkgebied)  # type: ignore[method-assign]

    async def haal_weergave(iri, vorm):
        assert vorm == "lijst"
        return weergave.get(iri, {"elementen": []})
    api.haal_weergave = haal_weergave  # type: ignore[method-assign]
    return api


def test_het_dwangbevel_bij_de_aanmaning_zet_de_code_zelf_op_de_kaart():
    """Regressie: art. 12 lid 1 is de eigen bron van de stap en draagt één beoordeelde rechtsbetrekking. Die komt als
    voorstel op de kaart, met de reden, zonder modelstap."""
    api = _api_met({BRON3: {"elementen": [DWANGBEVEL, {"id": "r2", "klasse": "Rechtssubject", "tekst": "de ontvanger",
                                                       "lifecycle": "accepted", "eigenaar_iri": BRON3}]}})
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api)
    assert llm.calls == [], "één sterke kandidaat: geen modelstap"
    kaart = _kaart(events)
    assert kaart["deelvraag_id"] == "st-3"
    [optie] = kaart["opties"]
    assert optie["waarde"] == "880006c438e4"
    assert optie["omschrijving"] == ("Rechtsbetrekking in Artikel 12, lid 1, een eigen bron van deze stap; beoordeeld")
    assert kaart["vraag"] == sa.vaste_vraag({"nr": "S01.3", "gebeurtenis": "De ontvanger stuurt een aanmaning"})


def test_als_niets_past_geen_kandidaat_en_geen_modelstap():
    """De bron van de stap draagt geen rechtsbetrekking (of alleen een afgewezen): geen lijst, de code vraagt open."""
    api = _api_met({BRON3: {"elementen": [{**DWANGBEVEL, "lifecycle": "rejected"},
                                          {"id": "r2", "klasse": "Rechtsgevolg", "tekst": "x", "lifecycle": "accepted"}]}})
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api)
    assert llm.calls == []
    kaart = _kaart(events)
    assert kaart["deelvraag_id"] == "st-3" and kaart["opties"] == [] and kaart["vrije_tekst"]


def test_het_model_kiest_alleen_uit_de_lijst():
    """Twee kandidaten (geen enkele sterk): het model kiest, het schema laat alleen de lijst toe, en een id buiten de
    lijst weigert de code toch."""
    api = _api_met({BRON3: {"elementen": [{**DWANGBEVEL, "lifecycle": "voorgesteld"},
                                          {**DWANGBEVEL, "id": "rb-2", "lifecycle": "voorgesteld", "tekst": "andere"}]}})
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api,
                         llm=_model_kiest("e7", "verzonnen", "rb-2"))
    [aanroep] = llm.calls
    items = aanroep["tools"][0]["input_schema"]["properties"]["kandidaten"]["items"]
    assert items == {"type": "string", "enum": ["880006c438e4", "rb-2"]}
    assert "e7" not in str(aanroep["messages"]), "een markering van een andere stap staat niet op de lijst"
    assert [o["waarde"] for o in _kaart(events)["opties"]] == ["rb-2"], "e7 en een verzonnen id vallen weg"


def test_de_rangschikking_is_generiek():
    """Eigen bron vóór deelvraag, de bepaling zelf vóór deels, beoordeeld vóór voorstel; begrensd op de lijst."""
    b = "urn:bwb:X:artikel:1:lid:1"

    def rb(i, **kw):
        return {"id": i, "klasse": "Rechtsbetrekking", "tekst": i, "lifecycle": "accepted", **kw}
    weergaven = [
        {"bron_iri": "urn:bwb:Y:artikel:2", "label": "Y 2", "herkomst": sa.DEELVRAAG_BRON,
         "elementen": [rb("via-deelvraag")]},
        {"bron_iri": b, "label": "X 1.1", "herkomst": sa.STAP_BRON,
         "elementen": [rb("deels", eigenaar_iri="urn:bwb:X:artikel:3"), rb("voorstel", lifecycle="voorgesteld"),
                       rb("onder", eigenaar_iri=b + ":onderdeel:a"), rb("zelf", eigenaar_iri=b)]},
    ]
    aanbod = sa.kandidaten(weergaven)
    assert [k["id"] for k in aanbod] == ["onder", "zelf", "voorstel", "deels", "via-deelvraag"]
    assert [k["sterk"] for k in aanbod] == [True, True, False, False, False]
    assert sa.enige_sterke(aanbod) is None, "twee sterke: het model kiest"
    assert sa.enige_sterke(aanbod[1:]) == aanbod[1]
    assert aanbod[0]["reden"].startswith("Rechtsbetrekking in een onderdeel van X 1.1")
    veel = [{"bron_iri": b, "label": "X", "elementen": [rb(f"r{i}") for i in range(9)]}]
    assert len(sa.kandidaten(veel)) == sa.MAX_LIJST


# --- fixronde 4: een voorstel met een relatie vanuit het rechtsfeit van de stap is sterk (nameting 9 dec 2026) -------

AANMANING = {"id": "rf-aanmaning", "klasse": "Rechtsfeit", "lifecycle": "voorgesteld", "eigenaar_iri": BRON3,
             "tekst": "na het verstrijken van de termijn van de aanmaning"}
TAAKBEPALING = {"id": "bc95b3a2cdd2", "klasse": "Rechtsbetrekking", "lifecycle": "voorgesteld", "eigenaar_iri": BRON3,
                "tekst": "De ontvanger is belast met de invordering van de rijksbelastingen"}


def _relatie(van, naar, type_="creeert", lifecycle="voorgesteld"):
    return {"id": f"R{van}{naar}"[:17], "type": type_, "leesvorm": "creëert", "lifecycle": lifecycle,
            "van": {"soort": "element", "id": van["id"], "klasse": van["klasse"], "tekst": van["tekst"]},
            "naar": {"soort": "element", "id": naar["id"], "klasse": naar["klasse"], "tekst": naar["tekst"]}}


def test_de_gevolgrelaties_komen_uit_de_catalogus():
    assert sa.GEVOLGRELATIES == {c for c, t in jas_relaties.RELATIETYPEN.items()
                                 if t["van"] == ["Rechtsfeit"] and t["naar"] == ["Rechtsbetrekking"]}
    assert sa.GEVOLGRELATIES >= {"creeert", "wijzigt", "beeindigt"}


def test_het_voorgestelde_dwangbevel_met_een_relatie_uit_de_stap_komt_zonder_model_op_de_kaart():
    """Regressie (nameting 3): het dwangbevel is nog een voorstel, maar het rechtsfeit van de stap creëert het (een
    relatie die zelf ook een voorstel is). De code zet het op de kaart, met het voorbehoud en de relatie in de reden."""
    dwangbevel = {**DWANGBEVEL, "lifecycle": "voorgesteld"}
    api = _api_met({BRON3: {"elementen": [dwangbevel, AANMANING], "relaties": [_relatie(AANMANING, dwangbevel)]}})
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api)
    assert llm.calls == [], "een gedragen voorstel is sterk: geen modelstap"
    [optie] = _kaart(events)["opties"]
    assert optie["waarde"] == "880006c438e4"
    assert optie["label"].endswith("– nog een voorstel, niet beoordeeld")
    assert optie["omschrijving"] == (
        "Rechtsbetrekking in Artikel 12, lid 1, een eigen bron van deze stap; nog een voorstel; het rechtsfeit “na het "
        "verstrijken van de termijn van de aanmaning” creëert haar (de relatie is nog een voorstel)")


def test_de_taakbepaling_zonder_relatie_gaat_naar_het_model():
    """S01.1 (nameting 3): één voorstel in een eigen bron, zonder relatie vanuit een rechtsfeit. Niet sterk: het model
    kiest, en mag het weglaten."""
    api = _api_met({BRON3: {"elementen": [TAAKBEPALING, AANMANING], "relaties": []}})
    events, llm = _beurt("Vul het scenario aan uit de analyse", api=api, llm=_model_kiest())
    assert len(llm.calls) == 1
    assert _kaart(events)["opties"] == []


def test_een_relatie_vanuit_een_rechtsfeit_van_een_andere_stap_maakt_niet_sterk():
    """De relatie staat in de weergave, maar haar rechtsfeit hoort niet bij deze stap (niet in zijn bronnen, niet het
    rechtsfeit van de stap): het voorstel blijft bij het model."""
    elders = {**AANMANING, "id": "rf-elders", "eigenaar_iri": "urn:bwb:BWBR0004770:artikel:9:lid:1"}
    dwangbevel = {**DWANGBEVEL, "lifecycle": "voorgesteld"}
    api = _api_met({BRON3: {"elementen": [dwangbevel], "relaties": [_relatie(elders, dwangbevel)]}})
    _events, llm = _beurt("Vul het scenario aan uit de analyse", api=api, llm=_model_kiest())
    assert len(llm.calls) == 1


def test_de_relatiedrempel_in_de_rangschikking():
    """Een beoordeelde markering is sterk zoals nu; een voorstel alleen met een geldende gevolgrelatie vanuit een
    rechtsfeit van de stap (ook het rechtsfeit dat de stap zelf noemt). Een afgewezen relatie of een ander type telt niet."""
    b = BRON3
    rb = {**DWANGBEVEL, "lifecycle": "voorgesteld"}
    los = {"id": "rf-los", "klasse": "Rechtsfeit", "tekst": "x"}

    def w(*relaties, elementen=(rb, AANMANING)):
        return [{"bron_iri": b, "label": "X", "herkomst": sa.STAP_BRON, "elementen": list(elementen),
                 "relaties": list(relaties)}]
    assert sa.kandidaten(w(elementen=(DWANGBEVEL,)))[0]["sterk"], "beoordeeld: sterk zoals nu"
    assert not sa.kandidaten(w())[0]["sterk"]
    assert sa.kandidaten(w(_relatie(AANMANING, rb, "wijzigt")))[0]["sterk"]
    assert not sa.kandidaten(w(_relatie(AANMANING, rb, lifecycle="rejected")))[0]["sterk"]
    assert not sa.kandidaten(w(_relatie(AANMANING, rb, "voorwaarde")))[0]["sterk"]
    assert not sa.kandidaten(w(_relatie(los, rb)))[0]["sterk"], "rechtsfeit niet in de stap"
    assert sa.kandidaten(w(_relatie(los, rb)), ("rf-los",))[0]["sterk"], "het rechtsfeit dat de stap zelf noemt"
    deels = {**rb, "eigenaar_iri": "urn:bwb:BWBR0004770:artikel:3"}
    assert not sa.kandidaten(w(_relatie(AANMANING, deels), elementen=(deels, AANMANING)))[0]["sterk"], "deels: niet sterk"
    twee = sa.kandidaten(w(_relatie(AANMANING, rb), elementen=(TAAKBEPALING, rb, AANMANING)))
    assert [k["id"] for k in twee] == ["880006c438e4", "bc95b3a2cdd2"], "gedragen vóór een los voorstel"
    assert sa.enige_sterke(twee) == twee[0]


# --- fixronde 5: de toelichting volgt de reden, en opgeslagen is alleen wat geschreven is (nameting 4) -------------

def test_de_toelichting_noemt_de_relatie_die_de_kandidaat_draagt():
    """Bijvangst nameting 4: de reden zei dat het rechtsfeit de rechtsbetrekking creëert, de toelichting dat de relaties
    er niets over zeggen. Beide komen nu uit dezelfde relatie."""
    dwangbevel = {**DWANGBEVEL, "lifecycle": "voorgesteld"}
    api = _api_met({BRON3: {"elementen": [dwangbevel, AANMANING],
                            "relaties": [_relatie(AANMANING, dwangbevel, lifecycle="human_approved")]}})
    events, _ = _beurt("Vul het scenario aan uit de analyse", api=api)
    kaart = _kaart(events)
    [optie] = kaart["opties"]
    relatie = "het rechtsfeit “na het verstrijken van de termijn van de aanmaning” creëert"
    assert relatie in optie["omschrijving"] and relatie in kaart["toelichting"]
    assert "Geen relatie draagt deze stap" not in kaart["toelichting"], "de gaten van de stap spreken de reden tegen"
    assert kaart["toelichting"].startswith("Stap S01.3: De ontvanger stuurt een aanmaning.")


def test_zonder_relatie_blijft_de_toelichting_de_gaten_van_de_stap():
    gat = {"nr": "S01.2", "gebeurtenis": "x", "gaten": [{"code": "geen_relatie", "reden": "Geen relatie draagt deze stap."},
                                                         {"code": "buiten_werkgebied", "reden": "niet gevraagd"}]}
    assert sa.toelichting(gat, [{"id": "a", "relatie": None}]) == "Stap S01.2: x. Geen relatie draagt deze stap."


def test_een_antwoord_zonder_stap_bij_meer_open_stappen_slaat_niets_op():
    """Bijvangst nameting 4: een klik zonder deelvraag_id meldde "opgeslagen" maar schreef niets. Staan er meer stappen
    open, dan raadt de code niet: niets geschreven, en dat zegt ze."""
    api = NepApi()
    events, _ = _beurt("x", api=api, intake_actie=_klik(deelvraag_id="", tekst="De plicht om te betalen"), llm=_model_kiest())
    assert api.wijzigingen == []
    tekst = _tekst(events)
    assert tekst.startswith(sa.STAP_ONBEKEND) and sa.OPGESLAGEN not in tekst
    assert _kaart(events)["deelvraag_id"] == "st-2", "de eerste open stap opnieuw"


def test_een_antwoord_zonder_stap_bij_één_open_stap_gaat_naar_die_stap():
    sc = copy.deepcopy(SCENARIO)
    sc["inhoud"]["stappen"][2]["rechtsgevolgen"] = sc["inhoud"]["stappen"][0]["rechtsgevolgen"]
    api = NepApi([sc])
    events, _ = _beurt("x", api=api, intake_actie=_klik(deelvraag_id="", tekst="De plicht om te betalen"))
    [w] = api.wijzigingen
    assert w["inhoud"]["stappen"][1]["rechtsgevolgen"][0]["rechtsbetrekking"]["tekst"] == "De plicht om te betalen"
    assert _tekst(events).startswith(sa.OPGESLAGEN)


def test_een_onbekende_stap_of_een_opslag_zonder_nieuwe_revisie_heet_niet_opgeslagen():
    api = NepApi()
    events, _ = _beurt("x", api=api, intake_actie=_klik(deelvraag_id="st-9", tekst="iets"), llm=_model_kiest())
    assert api.wijzigingen == [] and _tekst(events).startswith(sa.NIET_OPGESLAGEN)

    class Stil(NepApi):
        async def wijzig_scenario(self, werkgebied_id, scenario_id, verwachte_revisie, inhoud):
            return copy.deepcopy(next(s for s in self.scenarios if s["id"] == scenario_id))
    events, _ = _beurt("x", api=Stil(), intake_actie=_klik(tekst="iets"), llm=_model_kiest())
    tekst = _tekst(events)
    assert tekst.startswith(sa.NIET_OPGESLAGEN) and sa.OPGESLAGEN not in tekst
    assert _kaart(events)["deelvraag_id"] == "st-2", "dezelfde stap opnieuw"


def test_een_modelstoring_bij_de_vraag_wordt_de_vaste_vraag():
    """Review dec 2026, GK4: de modelstap ligt eruit (overbelast, time-out). De beurt breekt niet af: de kaart komt met
    de vaste vraag en de kandidaten uit code, zoals `stel_vraag` belooft."""
    class Kapot(FakeLLM):
        def create(self, **kw):
            raise RuntimeError("overbelast")

    api = _api_met({BRON3: {"elementen": [{**DWANGBEVEL, "lifecycle": "voorgesteld"},
                                          {**DWANGBEVEL, "id": "rb-2", "lifecycle": "voorgesteld", "tekst": "andere"}]}})
    events, _ = _beurt("Vul het scenario aan uit de analyse", api=api, llm=Kapot([]))
    assert not [e for e in events if e["type"] == "error"], events
    kaart = _kaart(events)
    assert kaart["vraag"].startswith("Welke rechtsbetrekking ontstaat bij stap") and kaart["opties"] == []
