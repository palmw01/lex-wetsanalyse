"""Het juridisch scenario in de intake (G10c, plan methode-gaten fase 2d): de opzet uit het praktijkvoorbeeld met de
feitentoets, de stap `scenario` in de stapmachine, de deelvragen bij de stappen, het aanmaken door de driver
(werkgebied, dan het happy scenario, dan de koppelingen; idempotent) en het aanvullen (happy, variant, revisie)."""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from agent import scenario_opzet as so
from agent import werkgebied_intake as wi
from agent.wetsanalyse_api import WetsanalyseApiFout
from fakes import make_settings

VOORBEELD = ("Jansen krijgt op 15 maart 2026 een aanslag inkomstenbelasting van € 4.200. Hij kan niet in één keer "
             "betalen en vraagt binnen twee weken uitstel van betaling aan.")


def _stap(gebeurtenis, moment="", soort="gebeurtenis"):
    return {"gebeurtenis": gebeurtenis, "moment": moment, "soort": soort}


# --- De feitentoets ------------------------------------------------------------------------------------------------

def test_feiten_uit_het_voorbeeld_blijven_staan():
    uit = so.toets({"stappen": [_stap("Aanslag van € 4.200 opgelegd", "15 maart 2026"),
                                _stap("Verzoek om uitstel van betaling", "binnen twee weken", "handeling")],
                    "rechtssubject": {"rol": "belastingschuldige", "naam": "Jansen"}, "vragen": []}, VOORBEELD)
    assert uit["geweigerd"] == "" and uit["geschrapt"] == 0 and uit["vragen"] == []
    assert [s["moment"] for s in uit["stappen"]] == ["15 maart 2026", "binnen twee weken"]
    # Het rechtssubject is hypothetisch: de naam zegt dat.
    assert uit["rechtssubject"] == {"rol": "belastingschuldige", "naam": "Jansen (voorbeeld)"}


def test_een_verzonnen_feit_gaat_weg_en_wordt_een_vraag():
    uit = so.toets({"stappen": [_stap("Aanslag van € 4.200 opgelegd", "1 april 2026"),
                                _stap("Uitstel verleend voor zes maanden", "", "gebeurtenis"),
                                _stap("Betaling van € 350 per maand", "", "handeling")],
                    "rechtssubject": {"rol": "belastingschuldige", "naam": ""}}, VOORBEELD)
    assert uit["geweigerd"] == "" and uit["geschrapt"] == 3
    # Een moment met een verzonnen datum is helemaal onzeker; uit een gebeurtenis gaat alleen het feit.
    assert [(s["gebeurtenis"], s["moment"]) for s in uit["stappen"]] == [
        ("Aanslag van € 4.200 opgelegd", ""), ("Uitstel verleend", ""), ("Betaling per maand", "")]
    assert len(uit["vragen"]) == 3 and all(v.endswith("praktijkvoorbeeld.") for v in uit["vragen"])
    assert "1 april 2026" in uit["vragen"][0]


@pytest.mark.parametrize(("item", "reden"), [
    (None, "geen stappen"), ({"stappen": []}, "geen stappen"),
    ({"stappen": [_stap("Aanslag"), _stap("  ")]}, "een stap zonder gebeurtenis"),
    ({"stappen": [_stap(f"Stap {chr(97 + n)}") for n in range(so.MAX_STAPPEN + 1)]}, f"meer dan {so.MAX_STAPPEN} stappen"),
])
def test_een_onbruikbare_opzet_is_geweigerd(item, reden):
    uit = so.toets(item, VOORBEELD)
    assert uit["geweigerd"] == reden and uit["stappen"] == []


def test_alleen_een_verzonnen_feit_laat_geen_stap_over_maar_wel_de_vraag():
    uit = so.toets({"stappen": [_stap("€ 900")]}, VOORBEELD)
    assert uit["geweigerd"] == "geen stap over" and len(uit["vragen"]) == 1


def test_na_het_schrappen_blijft_geen_leeg_haakjespaar_staan():
    """Meting 8 dec 2026, SO04: ‘de teruggaaf ( ) aan de belastingschuldige’."""
    uit = so.toets({"stappen": [_stap("Uitbetaling van het restant (€ 580) aan de belastingschuldige", soort="handeling")],
                    "rechtssubject": {"rol": "", "naam": ""}, "vragen": []}, VOORBEELD)
    assert uit["stappen"][0]["gebeurtenis"] == "Uitbetaling van het restant aan de belastingschuldige"
    assert uit["geschrapt"] == 1 and "( )" not in uit["vragen"][0]


ZES_TERMIJNEN = "Mevrouw De Groot krijgt op 10 januari 2026 een aanslag. Zij wil in zes maandelijkse termijnen betalen."
RANG = ("eerste", "tweede", "derde", "vierde", "vijfde", "zesde", "zevende")


def _termijnen(n, tussen=True):
    stappen = [_stap("Oplegging van de aanslag", "10 januari 2026"), _stap("Verzoek om een betalingsregeling", soort="handeling")]
    for i in range(n):
        stappen.append(_stap(f"Betaling van de {RANG[i]} maandelijkse termijn", soort="handeling"))
        if tussen and i < n - 1:
            stappen.append(_stap("Tijdsverloop van één maand", soort="tijdsverloop"))
    return {"stappen": stappen, "rechtssubject": {"rol": "", "naam": ""}, "vragen": []}


@pytest.mark.parametrize("tussen", [True, False])
def test_een_reeks_gelijke_stappen_wordt_een_stap_met_het_aantal(tussen):
    """Meting 8 dec 2026, SO07: zes termijnen met een maand ertussen zijn elf stappen, met de rest dertien; boven de grens niet weigeren of
    afkappen maar samenvatten, met het aantal uit het voorbeeld."""
    item = _termijnen(6, tussen)
    assert len(item["stappen"]) > so.MAX_STAPPEN or not tussen
    uit = so.toets(item, ZES_TERMIJNEN)
    assert uit["geweigerd"] == "" and uit["geschrapt"] == 0
    assert [s["gebeurtenis"] for s in uit["stappen"]] == ["Oplegging van de aanslag", "Verzoek om een betalingsregeling",
                                                          "Betaling van de maandelijkse termijn (6 keer)"]


def test_een_afgekapte_reeks_valt_op_haar_aantal_in_de_feitentoets():
    uit = so.toets(_termijnen(5), ZES_TERMIJNEN)
    assert uit["stappen"][-1]["gebeurtenis"] == "Betaling van de maandelijkse termijn"
    assert uit["geschrapt"] == 1 and uit["vragen"][0].startswith("Hoe vaak gebeurt ‘betaling van de maandelijkse termijn’?")


def test_twee_gelijke_stappen_of_verschillende_stappen_zijn_geen_reeks():
    twee = [_stap("Betaling van de eerste termijn"), _stap("Betaling van de tweede termijn")]
    assert so.vat_reeksen_samen(twee) == twee
    los = [_stap("Aanmaning"), _stap("Dwangbevel"), _stap("Beslag"), _stap("Betaling")]
    assert so.vat_reeksen_samen(los) == los
    # Een reeks eindigt op haar hoofdstap: de tussenstap erna blijft een eigen stap.
    met_staart = [_stap(f"Betaling van de {r} termijn") for r in RANG[:3]] + [_stap("Verstrijken van een maand", soort="tijdsverloop")]
    assert [s["gebeurtenis"] for s in so.vat_reeksen_samen(met_staart)] == ["Betaling van de termijn (3 keer)",
                                                                            "Verstrijken van een maand"]


def test_de_instructie_zegt_dat_een_reeks_een_stap_is():
    assert "reeks gelijke stappen" in so.systeem() and "knip een reeks nooit af" in so.systeem()


def test_de_deelvragen_bij_de_stappen_zijn_begrensd_op_het_scenario():
    uit = so.valideer_stappen({"deelvragen": [{"vraag": "Wie mag uitstel vragen?", "stappen": [2, 2, 7, 0, True]},
                                              {"vraag": "wie mag uitstel vragen?", "stappen": [1]},
                                              {"vraag": "Wat is een aanslag?", "stappen": []}]}, 3)
    assert uit == [{"vraag": "Wie mag uitstel vragen?", "stappen": [1]}, {"vraag": "Wat is een aanslag?", "stappen": []}]


# --- De stap in de stapmachine -------------------------------------------------------------------------------------

def _tot_scenario():
    i = wi.nieuwe_intake("x")
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "naam", "tekst": "Uitstel"})
    for stap in ("aanleiding", "context", "doel", "typologie", "activiteiten"):
        i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": stap, "actie": "overslaan"})
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "analysevraag", "tekst": "Wanneer krijgt iemand uitstel?"})
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "praktijkvoorbeeld", "tekst": VOORBEELD})
    assert i["stap"] == "scenario"
    return i


def test_een_scenario_zonder_stap_is_geen_antwoord_en_overslaan_kan():
    i = _tot_scenario()
    zelfde, uit = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario",
                                 "scenario": {"stappen": [_stap("   ")], "rechtssubject": {}}})
    assert uit == "scenario_leeg" and zelfde["stap"] == "scenario"
    verder, uit = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario", "actie": "overslaan"})
    assert (uit, verder["stap"]) == ("verder", "deelvragen")
    verzoek = wi.aanmaakverzoek(verder)
    assert verzoek["scenario"] is None and verzoek["koppelingen"] == []


def test_het_kaartje_draagt_de_opzet_en_daarna_het_antwoord():
    i = {**_tot_scenario(), "scenario_opzet": {"stappen": [_stap("Aanslag opgelegd")], "vragen": ["Wanneer?"],
                                                "rechtssubject": {"rol": "belastingschuldige", "naam": "Jansen (voorbeeld)"}}}
    k = wi.kaart(i)
    assert (k["stap"], k["nr"], k["totaal"], k["vrije_tekst"], k["overslaanbaar"]) == ("scenario", 9, 14, False, True)
    assert k["scenario"] == {"stappen": [_stap("Aanslag opgelegd")], "vragen": ["Wanneer?"], "variant": False, "happy": [],
                             "rechtssubject": {"rol": "belastingschuldige", "naam": "Jansen (voorbeeld)"}}
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario",
                          "scenario": {"stappen": [_stap("Aanslag opgelegd", "15 maart 2026"), _stap("Verzoek om uitstel")],
                                       "rechtssubject": {"rol": "belastingschuldige", "naam": "Jansen (voorbeeld)"}}})
    # Terug op het kaartje: het antwoord van de analist, zonder de vragen van de opzet.
    terug = wi.kaart({**i, "stap": "scenario"})
    assert [st["gebeurtenis"] for st in terug["scenario"]["stappen"]] == ["Aanslag opgelegd", "Verzoek om uitstel"]
    assert terug["scenario"]["vragen"] == [] and terug["beantwoord"]


def test_de_deelvragen_dragen_de_stappen_en_eigen_deelvragen_niet():
    i = _tot_scenario()
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario",
                          "scenario": {"stappen": [_stap("Aanslag"), _stap("Verzoek om uitstel")], "rechtssubject": {}}})
    i = {**i, "voorstellen": {"deelvragen": wi.tekst_opties(["Wie mag uitstel vragen?"], "voorstel van Lex")},
         "deelvraag_stappen": {wi.normaliseer("Wie mag uitstel vragen?"): [1]}}
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "deelvragen", "keuzes": ["Wie mag uitstel vragen?"],
                          "teksten": ["Wat is een aanslag?"]})
    assert wi.koppelingen(i["antwoorden"]) == [{"stap": 1, "deelvragen": ["Wie mag uitstel vragen?"]}]
    # Het werkgebied krijgt de deelvragen zonder stappen: de koppeling komt na het scenario.
    assert wi.aanmaakverzoek(i)["werkgebied"]["deelvragen"] == [{"vraag": "Wie mag uitstel vragen?", "herkomst": "lex"},
                                                                {"vraag": "Wat is een aanslag?", "herkomst": "analist"}]


# --- De route --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("vraag", [
    "Stel het juridisch scenario op voor uitstel van betaling", "Maak een scenario uit het praktijkvoorbeeld",
    "Kun je het happy scenario opstellen?", "werk het juridisch scenario uit",
    "Stel het juridisch scenario opnieuw op", "Vraag me het scenario op te stellen", "Vul het scenario aan",
])
def test_een_opdracht_voor_het_scenario(vraag):
    assert wi.is_scenariovraag(vraag) and wi.dossiervelden_in(vraag) == ["scenario"]


@pytest.mark.parametrize("vraag", ["Wat staat er in scenario S01?", "Welke stappen heeft het happy scenario?",
                                   "Stel deelvragen voor",
                                   # Review graph-qa punt 3: een werkwoord ergens in de zin maakte dit de intake-stap.
                                   "Bepaal de bronnen bij de stappen van het scenario",
                                   "Werk dit werkgebied uit langs het scenario",
                                   "Welke rechtsbetrekking ontstaat bij stap 2 van het scenario, en welke bepaling stelt dat?",
                                   "Welke deelvragen horen bij de nieuwe stap in het scenario?"])
def test_een_vraag_over_een_scenario_is_geen_opdracht(vraag):
    assert not wi.is_scenariovraag(vraag)


# --- Aanvullen: happy, variant, revisie ---------------------------------------------------------------------------

WG = {"id": "wg1", "revisie": 3, "naam": "Uitstel", "analysevraag": "Wanneer uitstel?", "praktijkvoorbeeld": VOORBEELD,
      "praktijkvoorbeelden": [{"id": "pv1", "tekst": VOORBEELD}, {"id": "pv2", "tekst": "Een ondernemer met een betalingsregeling."}],
      "deelvragen": [{"id": "d1", "vraag": "Wie mag uitstel vragen?", "status": "actief"}]}
HAPPY = {"id": "sc1", "sid": "S01", "happy": True, "revisie": 2,
         "inhoud": {"naam": "Happy scenario Uitstel", "praktijkvoorbeeld_id": "pv1", "happy": True, "toelichting": "t",
                    "stappen": [{"id": "st1", "gebeurtenis": "Aanslag", "moment": "", "rechtsfeit": "r1"}]}}
# Een stap zoals de api hem leest (`scenario_store._stap`): met de leesvelden die het contract (`extra="forbid"`) weigert.
_RB_GELEZEN = {"tekst": "Belastingschuld", "verwijzing": {"soort": "markering", "id": "m2", "bestaat": True,
                                                          "label": "belastingschuld"},
               "stand": "geanalyseerd", "bronnen": [{"soort": "bronselectie", "id": "b1", "bestaat": True, "label": "Art. 9"}]}
STAP_GELEZEN = {"id": "st1", "nr": "S01.1", "gebeurtenis": "Aanslag", "moment": "", "soort": "gebeurtenis",
                "deelvragen": [{"id": "d1", "vraag": "Wie mag uitstel vragen?"}],
                "rechtsfeit": {"markering_id": "m1", "begrip_id": "", "markering_bestaat": True,
                               "markering_label": "aanslag"},
                "toestand_voor": [], "toestand_na": [_RB_GELEZEN],
                "rechtsgevolgen": [{"effect": "ontstaat", "rechtsbetrekking": _RB_GELEZEN,
                                    "grondslag": {"relatie_id": "R0123456789abcdef", "bestaat": True, "label": "x"}}],
                "bronnen": [{"soort": "bronselectie", "id": "b1", "bestaat": False, "label": ""}],
                "buiten_werkgebied": None, "toelichting": ""}
HAPPY_GELEZEN = {**HAPPY, "inhoud": {**HAPPY["inhoud"], "stappen": [STAP_GELEZEN]}}
# De velden van `scenario_contracts` (api): wat de PATCH accepteert.
_STAP_VELDEN = {"id", "gebeurtenis", "moment", "soort", "rechtsfeit", "toestand_voor", "toestand_na", "rechtsgevolgen",
                "bronnen", "buiten_werkgebied", "toelichting"}


def test_zonder_happy_scenario_stelt_lex_het_op_en_het_is_een_leeg_veld():
    assert "scenario" in wi.lege_velden(WG, []) and "scenario" not in wi.lege_velden(WG, None)
    assert "scenario" not in wi.lege_velden(WG, [HAPPY])
    i = wi.aanvul_intake(WG, ["scenario"], "Stel het juridisch scenario op", [])
    assert i["scenario_doel"] == {"soort": "happy", "voorbeeld": {"id": "pv1", "tekst": VOORBEELD}}
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario",
                          "scenario": {"stappen": [_stap("Aanslag")], "rechtssubject": {"rol": "", "naam": ""}}})
    verzoek = wi.wijzigverzoek(i)
    assert verzoek["wijziging"] == {} and verzoek["scenario"]["soort"] == "maak"
    assert verzoek["scenario"]["inhoud"]["praktijkvoorbeeld_id"] == "pv1"
    assert verzoek["wijzigingen"] == [{"veld": "scenario", "label": "Juridisch scenario", "toen": "", "nu": "1. Aanslag"}]


def test_een_tweede_voorbeeld_wordt_een_variant_en_lex_vraagt_wat_anders_is():
    i = wi.aanvul_intake(WG, ["scenario"], "Stel het juridisch scenario op", [HAPPY])
    assert i["scenario_doel"]["soort"] == "variant" and i["scenario_doel"]["voorbeeld"]["id"] == "pv2"
    k = wi.kaart({**i, "scenario_opzet": {"stappen": [_stap("Verzoek om een betalingsregeling")], "vragen": []}})
    assert k["scenario"]["variant"] and k["scenario"]["happy"] == ["Aanslag"] and k["vrije_tekst"]
    # De afwijking komt als tekst mee (`tekst` op de klik).
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario", "tekst": "Geen uitstel maar een regeling.",
                          "scenario": {"stappen": [_stap("Verzoek om een betalingsregeling")], "rechtssubject": {}}})
    verzoek = wi.wijzigverzoek(i)["scenario"]
    assert verzoek["soort"] == "maak" and verzoek["inhoud"]["happy"] is False
    assert (verzoek["inhoud"]["variant_van"], verzoek["inhoud"]["praktijkvoorbeeld_id"]) == ("sc1", "pv2")
    assert verzoek["inhoud"]["afwijking"] == "Geen uitstel maar een regeling."
    [w] = wi.wijzigingen(i)
    assert w["label"] == "Variant" and w["nu"].startswith("Variant op S01: Geen uitstel")


def test_een_bestaand_scenario_krijgt_een_revisie_met_toen_en_nu():
    s2 = {"id": "sc2", "sid": "S02", "happy": False, "inhoud": {"praktijkvoorbeeld_id": "pv2"}}
    i = wi.aanvul_intake(WG, ["scenario"], "Stel het juridisch scenario opnieuw op", [HAPPY, s2])
    assert i["scenario_doel"]["soort"] == "revisie" and i["scenario_doel"]["revisie"] == 2
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario",
                          "scenario": {"stappen": [_stap("Aanslag"), _stap("Verzoek om uitstel")], "rechtssubject": {}}})
    verzoek = wi.wijzigverzoek(i)
    assert verzoek["wijzigingen"] == [{"veld": "scenario", "label": "Juridisch scenario", "toen": "1. Aanslag",
                                       "nu": "1. Aanslag\n2. Verzoek om uitstel"}]
    sc = verzoek["scenario"]
    assert (sc["soort"], sc["scenario_id"], sc["verwachte_revisie"]) == ("wijzig", "sc1", 2)
    # Wat Lex niet opstelt, blijft: de stap met dezelfde gebeurtenis houdt id en rechtsfeit, en de toelichting blijft.
    st = sc["inhoud"]["stappen"][0]
    assert (st["id"], st["gebeurtenis"], st["soort"]) == ("st1", "Aanslag", "gebeurtenis")
    assert sc["inhoud"]["toelichting"] == "t" and sc["inhoud"]["naam"] == "Happy scenario Uitstel"
    # Hetzelfde scenario nog eens: niets te wijzigen.
    gelijk, _ = wi.verwerk(wi.aanvul_intake(WG, ["scenario"], "x", [HAPPY, s2]),
                           {"intake_id": "", "stap": "scenario", "scenario": {"stappen": [_stap("Aanslag")]}})
    assert wi.wijzigingen({**gelijk, "antwoorden": {**gelijk["antwoorden"], "scenario": {"stappen": [_stap("Aanslag")]}}}) == []


def _leesvelden(x, pad=""):
    """Elk veld van de leesvorm van de api dat in de uitvoer is blijven staan."""
    if isinstance(x, list):
        return [v for i, e in enumerate(x) for v in _leesvelden(e, f"{pad}[{i}]")]
    if not isinstance(x, dict):
        return []
    eigen = [f"{pad}.{k}" for k in x if k in {"nr", "deelvragen", "bestaat", "label", "stand", "markering_bestaat",
                                              "markering_label", "begrip_bestaat", "begrip_label"}]
    return eigen + [v for k, e in x.items() for v in _leesvelden(e, f"{pad}.{k}")]


def test_een_revisie_stuurt_de_stappen_in_de_vorm_van_het_contract_terug():
    """Review graph-qa punt 1: de api leest een stap met `nr`, `bestaat`, `label`, `stand` en `markering_*`, en het
    contract weigert die (422). Wat Lex niet opstelt, blijft wel staan: rechtsfeit, toestand, gevolgen en bronnen."""
    s2 = {"id": "sc2", "sid": "S02", "happy": False, "inhoud": {"praktijkvoorbeeld_id": "pv2"}}
    i = wi.aanvul_intake(WG, ["scenario"], "Stel het juridisch scenario opnieuw op", [HAPPY_GELEZEN, s2])
    assert i["scenario_doel"]["soort"] == "revisie"
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario",
                          "scenario": {"stappen": [_stap("Aanslag"), _stap("Verzoek om uitstel")], "rechtssubject": {}}})
    inhoud = wi.wijzigverzoek(i)["scenario"]["inhoud"]
    assert _leesvelden(inhoud) == []
    oud, nieuw = inhoud["stappen"]
    assert set(oud) <= _STAP_VELDEN and set(nieuw) <= _STAP_VELDEN
    assert oud["id"] == "st1" and oud["rechtsfeit"] == {"markering_id": "m1", "begrip_id": ""}
    assert oud["toestand_na"] == [{"tekst": "Belastingschuld", "verwijzing": {"soort": "markering", "id": "m2"},
                                   "bronnen": [{"soort": "bronselectie", "id": "b1"}]}]
    assert oud["rechtsgevolgen"][0]["grondslag"] == {"relatie_id": "R0123456789abcdef"}
    assert oud["bronnen"] == [{"soort": "bronselectie", "id": "b1"}]
    assert "id" not in nieuw



# --- Een revisie behoudt het werk van de jurist (review dec 2026, GK3) --------------------------------------------------

def _revisie(stappen, happy=HAPPY_GELEZEN, rechtssubject=None):
    s2 = {"id": "sc2", "sid": "S02", "happy": False, "inhoud": {"praktijkvoorbeeld_id": "pv2"}}
    i = wi.aanvul_intake(WG, ["scenario"], "Stel het juridisch scenario opnieuw op", [happy, s2])
    i, _ = wi.verwerk(i, {"intake_id": i["id"], "stap": "scenario",
                          "scenario": {"stappen": stappen, "rechtssubject": rechtssubject or {}}})
    return wi.wijzigverzoek(i)


def test_een_anders_geformuleerde_gebeurtenis_houdt_de_stap_met_alles_erop():
    verzoek = _revisie([_stap("De aanslag wordt opgelegd"), _stap("Verzoek om uitstel")])
    oud, nieuw = verzoek["scenario"]["inhoud"]["stappen"]
    # Het id blijft, en daarmee de koppeling met d1 (die hangt bij de api aan het id van de stap).
    assert oud["id"] == "st1" and oud["gebeurtenis"] == "De aanslag wordt opgelegd"
    assert oud["rechtsfeit"]["markering_id"] == "m1" and oud["rechtsgevolgen"] and oud["bronnen"]
    assert "id" not in nieuw
    assert "Vervalt" not in verzoek["wijzigingen"][0]["nu"]


def test_een_een_op_een_herschreven_stap_volgt_de_positie():
    verzoek = _revisie([_stap("Opleggen van de belastingschuld")])
    [st] = verzoek["scenario"]["inhoud"]["stappen"]
    assert st["id"] == "st1" and st["rechtsfeit"]["markering_id"] == "m1"


def test_wat_verloren_gaat_staat_per_stap_in_de_samenvatting():
    tweede = {**STAP_GELEZEN, "id": "st2", "gebeurtenis": "Verzoek om uitstel", "deelvragen": [], "bronnen": []}
    happy = {**HAPPY_GELEZEN, "inhoud": {**HAPPY_GELEZEN["inhoud"], "stappen": [STAP_GELEZEN, tweede]}}
    verzoek = _revisie([_stap("Verzoek om uitstel van betaling")], happy=happy)
    [st] = verzoek["scenario"]["inhoud"]["stappen"]
    assert st["id"] == "st2"
    nu = verzoek["wijzigingen"][0]["nu"]
    assert ("Vervalt: stap 1 “Aanslag”, met rechtsfeit, 1 toestand, 1 rechtsgevolg, 1 bron en de koppeling met "
            "1 deelvraag.") in nu


def test_het_rechtssubject_en_het_moment_van_de_jurist_blijven_staan():
    happy = {**HAPPY_GELEZEN, "inhoud": {**HAPPY_GELEZEN["inhoud"], "rechtssubject": {"rol": "de belastingschuldige",
                                                                                     "naam": "Jansen"},
                                         "stappen": [{**STAP_GELEZEN, "moment": "15 maart"}]}}
    inhoud = _revisie([_stap("Aanslag")], happy=happy,
                      rechtssubject={"rol": "De belastingschuldige", "naam": "Piet (voorbeeld)"})["scenario"]["inhoud"]
    assert inhoud["rechtssubject"] == {"rol": "de belastingschuldige", "naam": "Jansen"}
    assert inhoud["stappen"][0]["moment"] == "15 maart"
    # Een andere rol is iets nieuws: die neemt Lex over.
    inhoud = _revisie([_stap("Aanslag")], happy=happy,
                      rechtssubject={"rol": "de inspecteur", "naam": "Piet (voorbeeld)"})["scenario"]["inhoud"]
    assert inhoud["rechtssubject"] == {"rol": "de inspecteur", "naam": "Piet (voorbeeld)"}


def test_koppel_stappen_gaat_eerst_op_gelijkenis_dan_op_positie():
    oud = [{"gebeurtenis": "Aanslag"}, {"gebeurtenis": "Verzoek om uitstel"}, {"gebeurtenis": "Beschikking"}]
    nieuw = [{"gebeurtenis": "verzoek om uitstel van betaling"}, {"gebeurtenis": "aanslag."}]
    assert so.koppel_stappen(nieuw, oud) == {1: (0, "gelijk"), 0: (1, "lijkt")}
    # Ongelijk aantal over: geen gok op positie.
    assert so.koppel_stappen([{"gebeurtenis": "Iets heel anders"}, {"gebeurtenis": "En nog iets"}], oud) == {}


# --- De driver -------------------------------------------------------------------------------------------------------

class ScenarioApi:
    def __init__(self, faal_scenario: int = 0):
        self.werkgebieden: dict[str, dict[str, Any]] = {}
        self.scenarios: list[dict[str, Any]] = []
        self.koppelingen: list[tuple[str, str, list[str]]] = []
        self.berichten: list[dict[str, Any]] = []
        self.gewijzigd: list[tuple[str, int, dict[str, Any]]] = []
        self.faal_scenario = faal_scenario

    async def maak_werkgebied(self, invoer):
        return dict(self.werkgebieden.setdefault(invoer["intake_id"], {
            "id": "wg-1", "revisie": 1, **invoer, "praktijkvoorbeelden": [{"id": "pv1", "tekst": "x"}],
            "deelvragen": [{"id": f"d{n}", "vraag": d["vraag"], "status": "actief"}
                           for n, d in enumerate(invoer.get("deelvragen") or [])]}))

    async def lijst_scenarios(self, wid):
        return [dict(s) for s in self.scenarios]

    async def maak_scenario(self, wid, inhoud):
        if self.faal_scenario:
            raise WetsanalyseApiFout("POST → x", self.faal_scenario)
        s = {"id": f"sc{len(self.scenarios) + 1}", "sid": f"S0{len(self.scenarios) + 1}", "happy": inhoud.get("happy", True),
             "revisie": 1, "inhoud": {**inhoud, "stappen": [{**st, "id": f"st{n}"} for n, st in enumerate(inhoud["stappen"])]}}
        self.scenarios.append(s)
        return dict(s)

    async def wijzig_scenario(self, wid, sid, revisie, inhoud):
        if self.faal_scenario:
            raise WetsanalyseApiFout("PATCH → x", self.faal_scenario)
        self.gewijzigd.append((sid, revisie, inhoud))
        return {"id": sid, "sid": "S01", "revisie": revisie + 1}

    async def koppel_stap(self, wid, scenario_id, stap_id, deelvragen):
        self.koppelingen.append((scenario_id, stap_id, deelvragen))
        return {}

    async def haal_werkgebied(self, wid):
        return {"id": wid, "naam": "Uitstel", "revisie": 3}

    async def voeg_bericht_toe(self, gid, bericht):
        self.berichten.append(bericht)
        return {}

    async def aclose(self):
        pass


def _driver(monkeypatch, nep, events):
    from agent import beurt
    from agent.runs import Run

    monkeypatch.setattr(beurt, "WetsanalyseApi", lambda settings, user: nep)
    settings = make_settings(wetsanalyse_api_url="http://api", wetsanalyse_api_token="t")

    async def stroom():
        for e in events:
            yield e

    async def run():
        return [e async for e in beurt.voer_beurt_uit(stroom(), settings=settings,
                                                      run=Run(run_id="r1", conversation_id="g1", user_id="u"),
                                                      gesprek_id="g1", user_id="u")]
    return asyncio.run(run())


AANMAKEN = {"type": "werkgebied_aanmaken", "intake_id": "ik1",
            "werkgebied": {"naam": "Uitstel", "analysevraag": "Wanneer?", "afbakening": "", "intake_id": "ik1",
                           "deelvragen": [{"vraag": "Wie mag uitstel vragen?", "herkomst": "lex"}]},
            "bronnen": [],
            "scenario": {"soort": "maak", "herkomst": "lex",
                         "inhoud": so.inhoud({"stappen": [_stap("Aanslag"), _stap("Verzoek om uitstel", "", "handeling")],
                                              "rechtssubject": {"rol": "belastingschuldige", "naam": "Jansen (voorbeeld)"}},
                                             naam="Happy scenario Uitstel")},
            "koppelingen": [{"stap": 1, "deelvragen": ["Wie mag uitstel vragen?", "Een deelvraag die er niet is?"]},
                            {"stap": 5, "deelvragen": ["Wie mag uitstel vragen?"]}]}


def test_aanmaken_maakt_werkgebied_dan_scenario_dan_koppelingen_en_is_idempotent(monkeypatch):
    nep = ScenarioApi()
    _driver(monkeypatch, nep, [dict(AANMAKEN), {"type": "done"}])
    [sc] = nep.scenarios
    # Het praktijkvoorbeeld-id kent pas de api; de driver vult het in.
    assert sc["inhoud"]["praktijkvoorbeeld_id"] == "pv1" and sc["happy"]
    assert nep.koppelingen == [("sc1", "st1", ["d0"])]
    tekst = nep.berichten[0]["tekst"]
    assert "Het happy scenario (S01, 2 stappen) staat als concept bij het werkgebied." in tekst
    assert tekst.index("happy scenario") < tekst.index("We gaan meteen verder")
    # Nog eens (een herhaling na een storing): geen tweede scenario; de koppeling vervangt, dus gelijk.
    _driver(monkeypatch, nep, [dict(AANMAKEN), {"type": "done"}])
    assert len(nep.scenarios) == 1 and nep.koppelingen[-1] == ("sc1", "st1", ["d0"])


def test_mislukt_het_scenario_dan_staat_het_werkgebied_er_en_zegt_lex_het(monkeypatch):
    from agent.beurt import SCENARIO_MISLUKT

    nep = ScenarioApi(faal_scenario=503)
    uit = _driver(monkeypatch, nep, [dict(AANMAKEN), {"type": "done"}])
    assert nep.werkgebieden and nep.scenarios == []
    assert SCENARIO_MISLUKT in nep.berichten[0]["tekst"] and nep.berichten[0]["artefact"]["soort"] == "werkgebied"
    assert not [e for e in uit if e["type"] == "error"]



def test_een_weggevallen_verbinding_bij_het_scenario_is_dezelfde_melding(monkeypatch):
    """Review dec 2026, GK8: een `httpx.TransportError` is geen kale storing van de beurt; het werkgebied staat er."""
    import httpx

    from agent.beurt import SCENARIO_MISLUKT

    class Weg(ScenarioApi):
        async def lijst_scenarios(self, wid):
            raise httpx.ConnectError("weg")

    nep = Weg()
    uit = _driver(monkeypatch, nep, [dict(AANMAKEN), {"type": "done"}])
    assert nep.werkgebieden and SCENARIO_MISLUKT in nep.berichten[0]["tekst"]
    assert not [e for e in uit if e["type"] == "error"]


@pytest.mark.parametrize("fout", [WetsanalyseApiFout("POST → 503", 503), None])
def test_mislukt_alleen_het_koppelen_dan_staat_het_scenario_er_wel(monkeypatch, fout):
    import httpx

    from agent.beurt import KOPPELING_MISLUKT, SCENARIO_MISLUKT

    class KoppelenFaalt(ScenarioApi):
        async def koppel_stap(self, wid, scenario_id, stap_id, deelvragen):
            raise fout or httpx.ReadTimeout("traag")

    nep = KoppelenFaalt()
    uit = _driver(monkeypatch, nep, [dict(AANMAKEN), {"type": "done"}])
    tekst = nep.berichten[0]["tekst"]
    assert nep.scenarios and "Het happy scenario (S01, 2 stappen) staat als concept" in tekst
    assert KOPPELING_MISLUKT in tekst and SCENARIO_MISLUKT not in tekst
    assert not [e for e in uit if e["type"] == "error"]

def test_zonder_scenario_verandert_het_aanmaken_niet(monkeypatch):
    nep = ScenarioApi()
    _driver(monkeypatch, nep, [{**AANMAKEN, "scenario": None, "koppelingen": []}, {"type": "done"}])
    assert nep.scenarios == [] and "scenario" not in nep.berichten[0]["tekst"]


WIJZIG = {"type": "werkgebied_wijzigen", "werkgebied_id": "wg1", "verwachte_revisie": 3, "wijziging": {},
          "wijzigingen": [{"veld": "scenario", "label": "Juridisch scenario", "toen": "1. Aanslag", "nu": "1. Aanslag\n2. x"}],
          "scenario": {"soort": "wijzig", "scenario_id": "sc1", "verwachte_revisie": 2, "inhoud": {"stappen": []}},
          "kaart": {"intake_id": "ik1", "stap": "samenvatting", "soort": "samenvatting", "modus": "aanvullen"}}


def test_aanvullen_met_alleen_het_scenario_schrijft_een_revisie(monkeypatch):
    nep = ScenarioApi()
    _driver(monkeypatch, nep, [dict(WIJZIG), {"type": "done"}])
    assert nep.gewijzigd == [("sc1", 2, {"stappen": []})]
    assert nep.berichten[0]["tekst"] == "S01 heeft een nieuwe revisie (3), als concept."


def test_een_412_op_het_scenario_zegt_dat_iemand_anders_het_wijzigde(monkeypatch):
    nep = ScenarioApi(faal_scenario=412)
    _driver(monkeypatch, nep, [dict(WIJZIG), {"type": "done"}])
    assert "iemand anders wijzigde het intussen" in nep.berichten[0]["tekst"]
