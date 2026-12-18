"""*Werk dit diagram uit* (plan methode-gaten fase 4d, G11, K4): herkennen, bouwen, en de route zonder model.

Per formulering in het diagram van één bepaling: de stand van begrip, regel, voorbeeld en open punt, uit de herleiding
van het werkgebied (G4); daarna de volgende stap als suggestie. Lex beslist niets en schrijft niets weg. Hier ook de
routeringsset van de meting: welke vragen de workflow oproepen en welke niet.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from agent import diagram_uitwerken as du
from agent.models import ACTIE_TAAK, DIAGRAM_ACTIES, KEUZE_ACTIES, ChatRequest
from fakes import FakeGraph, FakeLLM, make_settings

BRON = "urn:bwb:BWBR0004770:artikel:9:lid:1"

WEERGAVE = {"elementen": [
    {"id": "e1", "klasse": "Rechtssubject", "tekst": "de belastingschuldige", "lifecycle": "accepted"},
    {"id": "e2", "klasse": "Afleidingsregel", "tekst": "binnen twee maanden na dagtekening", "lifecycle": "proposed"},
    {"id": "e3", "klasse": "Voorwaarde", "tekst": "indien de aanslag is opgelegd", "lifecycle": "accepted"},
    {"id": "e4", "klasse": "Rechtsobject", "tekst": "de aanslag", "lifecycle": "accepted"},
    {"id": "e5", "klasse": "Rechtsobject", "tekst": "afgewezen", "lifecycle": "rejected"},
]}


def _rij(soort, id_, label, stand, markeringen):
    return {"soort": soort, "id": id_, "label": label, "stand": stand,
            "ketens": [[{"soort": soort, "id": id_}, {"soort": "markering", "id": m}, {"soort": "bronnode", "id": BRON}]
                       for m in markeringen]}


HERLEIDING = {"werkgebied_id": "wg1", "groepen": [
    {"soort": "begrip", "rijen": [_rij("begrip", "b1", "belastingschuldige", "vastgesteld", ["e1"])]},
    {"soort": "regel", "rijen": [_rij("regel", "r1", "Vervaldag", "concept", ["e2", "e4"])]},
    {"soort": "open_punt", "rijen": [_rij("open_punt", "op1", "Telt de dag mee?", "open", ["e2"])]},
    {"soort": "stap", "rijen": [_rij("stap", "st-1", "S1.1 Aanslag", "concept", ["e4"])]},
]}
REGELS = [{"id": "r1", "inhoud": {"voorbeelden": [{"oordeel": "juist"}, {"oordeel": "open"}]}}]


@pytest.mark.parametrize("vraag", [
    "Werk dit diagram uit",
    "werk het diagram verder uit",
    "Kun je dit relatiediagram uitwerken?",
    "werk deze diagrammen uit",
])
def test_de_vaste_vormen_worden_herkend(vraag):
    assert du.is_diagramvraag(vraag)


@pytest.mark.parametrize("vraag", [
    "Wat laat het diagram zien?",
    "Werk dit werkgebied uit",           # de regie langs het scenario, niet deze workflow
    "Werk het begrip termijn uit",
    "Maak een diagram van artikel 9",
    "Welke keuzes staan open?",
])
def test_andere_vragen_niet(vraag):
    assert not du.is_diagramvraag(vraag)


def test_per_formulering_de_stand_en_de_volgende_stap():
    kaart = du.bouw(WEERGAVE, HERLEIDING, REGELS, bron_iri=BRON, label="art. 9 lid 1")
    per = {f["id"]: f for f in kaart["formuleringen"]}
    assert list(per) == ["e1", "e2", "e3", "e4"], "een afgewezen markering telt niet"
    assert per["e1"]["begrippen"][0]["id"] == "b1" and per["e1"]["nodig"] == []
    assert per["e2"]["regels"][0]["id"] == "r1" and per["e2"]["open_punten"][0]["id"] == "op1"
    assert per["e2"]["voorbeelden"]["r1"] == {"aantal": 2, "open": 1, "onjuist": 0}
    assert per["e2"]["nodig"] == ["begrip", "voorbeeld", "open_punt"]
    assert per["e3"]["verwacht_begrip"] is False and per["e3"]["nodig"] == [], "een voorwaarde krijgt een omschrijving"
    # De volgende stap volgt de methode: eerst de begrippen (3a), en die start de begrippen-agent.
    assert kaart["volgende"] == {"stap": "begrip", "actie": "begrippen_voorstellen", "tekst": "Stel begrippen voor",
                                 "aantal": 2}
    tekst = du.samenvatting(kaart)
    assert "*art. 9 lid 1*" in tekst and "begrip *belastingschuldige* (vastgesteld)" in tekst
    assert "nog geen begrip" in tekst and "1 open punt" in tekst and "Volgende stap: *Stel begrippen voor*" in tekst
    assert "Ik start niets zonder jou" in tekst


def test_na_de_begrippen_de_regels():
    herleiding = {"werkgebied_id": "wg1", "groepen": [
        {"soort": "begrip", "rijen": [_rij("begrip", "b2", "x", "concept", ["e1", "e2", "e4"])]}]}
    kaart = du.bouw(WEERGAVE, herleiding, [], bron_iri=BRON)
    assert kaart["volgende"]["actie"] == "regels_voorstellen" and kaart["volgende"]["aantal"] == 1


def _el(i, klasse, tekst, start):
    return {"id": i, "klasse": klasse, "tekst": tekst, "lifecycle": "accepted", "eigenaar_iri": BRON,
            "ankers": [{"start": start, "eind": start + len(tekst), "bron_iri": BRON}]}


def _rel(i, soort, van, naar, volgorde=None):
    return {"id": i, "type": soort, "van": {"soort": "element", "id": van}, "naar": {"soort": "element", "id": naar},
            "volgorde": volgorde, "lifecycle": "voorgesteld"}


def test_een_regel_alleen_waar_de_regels_agent_een_drager_ziet():
    """Review 8 dec 2026, bevinding 9: dezelfde telling als `regels_kern.inventaris`. Een termijn die alleen kwalificeert
    en een Rechtsbetrekking zonder voorwaarde dragen geen regel; een termijn met een Operator erin en een Rechtsbetrekking
    met een voorwaarde wel. Anders bleef *Stel regels voor* de volgende stap terwijl de agent niets vond."""
    tekst = "zes weken na de dagtekening"
    w = {"elementen": [
        _el("t1", "Tijdsaanduiding", "jaarlijks", 0),
        _el("rb1", "Rechtsbetrekking", "de ontvanger verleent uitstel", 20),
        _el("t2", "Tijdsaanduiding", tekst, 100), _el("op", "Operator", "na", 110),
        _el("p", "Parameter en parameterwaarde", "zes weken", 100), _el("v", "Variabele en variabelewaarde",
                                                                         "de dagtekening", 113),
    ], "relaties": [_rel("R1", "operand", "p", "op", 1), _rel("R2", "operand", "v", "op", 2)]}
    kaart = du.bouw(w, {"groepen": []}, [], bron_iri=BRON)
    per = {f["id"]: f for f in kaart["formuleringen"]}
    assert "regel" not in per["t1"]["nodig"] and "regel" not in per["rb1"]["nodig"]
    assert "regel" in per["t2"]["nodig"]
    tekst_ = du.samenvatting(kaart)
    assert tekst_.count("nog geen regel") == 1
    # Met een voorwaarde draagt de Rechtsbetrekking wel een regel.
    w["elementen"].append(_el("vw", "Voorwaarde", "als de schuld klein is", 60))
    w["relaties"].append(_rel("R3", "voorwaarde", "rb1", "vw"))
    per = {f["id"]: f for f in du.bouw(w, {"groepen": []}, [], bron_iri=BRON)["formuleringen"]}
    assert "regel" in per["rb1"]["nodig"]


def test_de_begrippen_van_het_werkgebied_bepalen_de_drager():
    """Een Afleidingsregel die een Rechtsbetrekking met hetzelfde begrip omvat: de drager is de Rechtsbetrekking (de
    skill), dus de Afleidingsregel eromheen krijgt geen "nog geen regel"; dat weet het diagram alleen met `primair`."""
    w = {"elementen": [_el("ar", "Afleidingsregel", "De verrekening is ook mogelijk ingeval", 0),
                       _el("rb", "Rechtsbetrekking", "De verrekening is ook mogelijk", 0)], "relaties": []}
    begrippen = {"begrippen": [{"id": "bv", "inhoud": {"naam": "bevoegdheid tot verrekening"}, "status": "concept"},
                               {"id": "bbv", "inhoud": {"naam": "bepalen van de bevoegdheid tot verrekening"},
                                "status": "concept"}],
                 "primair": {"rb": {"begrip_id": "bv", "naam": "bevoegdheid tot verrekening"},
                             "ar": {"begrip_id": "bbv", "naam": "bepalen van de bevoegdheid tot verrekening"}}}
    per = {f["id"]: f for f in du.bouw(w, {"groepen": []}, [], bron_iri=BRON, begrippen=begrippen)["formuleringen"]}
    assert "regel" not in per["ar"]["nodig"] and "regel" in per["rb"]["nodig"]


def test_alles_rond_noemt_het_naspelen():
    w = {"elementen": [WEERGAVE["elementen"][0]]}
    kaart = du.bouw(w, HERLEIDING, REGELS, bron_iri=BRON)
    assert kaart["volgende"] is None and "Naspelen" in du.samenvatting(kaart)


def test_zonder_markeringen_eerst_annoteren():
    kaart = du.bouw({"elementen": []}, HERLEIDING, REGELS, bron_iri=BRON)
    assert "Annoteer eerst" in du.samenvatting(kaart)


def test_de_suggesties_starten_een_bestaande_agent_of_de_keuzekaart():
    for _stap, actie, _tekst in du.STAPPEN:
        assert not actie or actie in ACTIE_TAAK or actie in KEUZE_ACTIES, actie
    assert ACTIE_TAAK["begrippen_voorstellen"][0] == "begrippen" and ACTIE_TAAK["regels_voorstellen"][0] == "regels"


def test_de_klassen_zonder_eigen_begrip_volgen_de_skill():
    bron = Path(__file__).resolve().parents[4] / ".claude" / "skills" / "wetsanalyse" / "begripverwachting.json"
    klassen = json.loads(bron.read_text(encoding="utf-8"))["klassen"]
    assert du.GEEN_EIGEN_BEGRIP == {k for k, v in klassen.items() if v["verwacht"] != "begrip"}


def test_de_actie_vraagt_een_werkgebied():
    assert DIAGRAM_ACTIES == (du.ACTIE,)
    assert ChatRequest(question="Werk dit diagram uit", actie="diagram_uitwerken", werkgebied_id="wg1").actie
    with pytest.raises(ValueError):
        ChatRequest(question="Werk dit diagram uit", actie="diagram_uitwerken")


class NepApi:
    """Alleen lezen: een schrijfaanroep laat de test falen (Lex beslist niets en schrijft niets weg)."""

    def __init__(self, kapot=False) -> None:
        self.kapot = kapot

    async def haal_weergave(self, bron_iri, vorm):
        assert bron_iri == BRON and vorm in ("lijst", "skelet")
        if self.kapot:
            raise RuntimeError("api weg")
        return WEERGAVE if vorm == "lijst" else {"regels": []}

    async def lijst_begrippen(self, werkgebied_id):
        assert werkgebied_id == "wg1"
        return {"begrippen": [], "primair": {}}

    async def haal_herleiding(self, werkgebied_id, ingang="soort"):
        assert werkgebied_id == "wg1"
        return HERLEIDING

    async def lijst_regels(self, werkgebied_id):
        return REGELS

    async def aclose(self):
        return None

    def __getattr__(self, naam):
        raise AssertionError(f"de workflow roept {naam} aan")


def _beurt(vraag: str, *, actie=None, api=None, onderwerp=True, werkgebied="wg1"):
    from agent.agent import answer_stream

    llm = FakeLLM([])
    o = {"soort": "bepaling", "bron_iri": BRON, "label": "art. 9 lid 1", "werkgebied_id": "wg1"} if onderwerp else None

    async def run():
        return [e async for e in answer_stream(vraag, settings=make_settings(), llm=llm, graph=FakeGraph(results=""),
                                               actie=actie, user_id="u1", werkgebied_id=werkgebied, onderwerp=o,
                                               agent_api=lambda s, u: api or NepApi())]
    return asyncio.run(run()), llm


@pytest.mark.parametrize("vraag,actie", [("Werk dit diagram uit", None), ("Werk dit diagram uit", "diagram_uitwerken")])
def test_de_route_zonder_model(vraag, actie):
    events, llm = _beurt(vraag, actie=actie)
    assert llm.calls == [], "geen model: de code zet de stand op een rij"
    tekst = "".join(e["content"] for e in events if e["type"] == "token")
    assert tekst == du.samenvatting(du.bouw(WEERGAVE, HERLEIDING, REGELS, bron_iri=BRON, label="art. 9 lid 1"))
    assert not [e for e in events if e["type"] == "error"]


def test_zonder_bepaling_een_vaste_zin():
    events, llm = _beurt("Werk dit diagram uit", onderwerp=False)
    assert llm.calls == []
    assert "bij één bepaling binnen een werkgebied" in "".join(e["content"] for e in events if e["type"] == "token")


def test_een_storing_is_een_vaste_zin():
    events, llm = _beurt("Werk dit diagram uit", actie="diagram_uitwerken", api=NepApi(kapot=True))
    assert llm.calls == []
    assert "niet ophalen" in "".join(e["content"] for e in events if e["type"] == "token")
