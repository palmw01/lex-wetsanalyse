"""Lex naast de kaart (spoor D, fase E): de vier acties, tegen een nep-graaf, een nep-model en een nep-api.

Bewaakt: de brondefinitie komt letterlijk uit de graaf en zonder model, de sterkste plaats eerst; het
model kiest fragmenten op id en wat niet klopt wordt geen voorstel; een cirkel wordt verworpen; budget
op start niets; het verbruik wordt geboekt; en elk voorstel heeft de vorm van het api-contract.
"""
from __future__ import annotations

import pytest

import ast
import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace


from agent import begrip_kaart as bk
from agent.begrippen_pipeline import kaartacties as ka, toetsen
from agent.begrippen_pipeline.model import Bron, Formulering, Manifest
from agent.models import Verbruiksmeter
from fakes import FakeGraph, make_settings, response, tool_block

API_CONTRACT = Path(__file__).resolve().parents[4] / "api" / "app" / "begrip_voorstel_contracts.py"

IW, AWR = "urn:bwb:BWBR0004770", "urn:bwb:BWBR0002320"
ART9, DEF_IW, DEF_AWR, ELDERS = (f"{IW}:artikel:9:lid:1", f"{IW}:artikel:2:lid:1:o:m", f"{AWR}:artikel:2:lid:3:o:d",
                                 "urn:bwb:BWBR0099999:artikel:1:o:a")
A = "De ontvanger verzendt de belastingaanslag binnen zes weken. Daarna volgt de betaling."
D = "belastingaanslag: de voorlopige aanslag en de aanslag;"
AANHEF = "Deze wet verstaat onder:"


def _h(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def _f(eid, iri, tekst, deel, klasse="Rechtsobject"):
    s = tekst.index(deel)
    return Formulering(element_id=eid, bron_iri=iri, start=s, eind=s + len(deel), tekst=deel, jas_klasse=klasse)


MANIFEST = Manifest(
    bronnen=(Bron(bron_iri=ART9, tekst=A, bron_hash=_h(A), label="Artikel 9 · Lid 1 – IW", regeling="BWBR0004770"),
             Bron(bron_iri=DEF_IW, tekst=D, bron_hash=_h(D), label="Artikel 2 · Lid 1 · m – IW", aanhef=AANHEF,
                  regeling="BWBR0004770")),
    formuleringen=(_f("e1", ART9, A, "belastingaanslag"), _f("e2", ART9, A, "De ontvanger", "Rechtssubject")))


def _invoer(actie="scherper", **begrip) -> dict:
    inhoud = {"naam": "belastingaanslag", **begrip}
    return {"actie": actie, "begrip": {"id": "b1", "revisie": 1, "inhoud": inhoud}, "leden": ["e1"],
            "ander": None, "selecties": [{"bron_iri": f"{IW}:artikel:9", "rol": "analyseren"}],
            "manifest": MANIFEST.model_dump(mode="json"), "manifest_id": MANIFEST.id}


def _kant(**begrip) -> ka.Kant:
    return ka.kant_uit({"id": "b1", "inhoud": {"naam": "belastingaanslag", **begrip}, "leden": ["e1"]}, MANIFEST)


# --- brondefinitie (geen model) ------------------------------------------------------------------

def _tsv(kop, rijen) -> str:
    def cel(v: str) -> str:
        return f"<{v}>" if v.startswith("urn:") else json.dumps(v, ensure_ascii=False)
    return "\t".join(f"?{k}" for k in kop) + "\n" + "".join("\t".join(cel(v) for v in r) + "\n" for r in rijen)


AWR_TEKST = "belastingaanslag: de voorlopige aanslag, de aanslag en de navorderingsaanslag;"
DEFS = _tsv(["node", "begrip", "tekst", "aanhef"], [
    [DEF_AWR, "belastingaanslag", AWR_TEKST, "De belastingwet verstaat onder:"],
    [DEF_IW, "belastingaanslag", D, AANHEF],
    [ELDERS, "belastingaanslag", "belastingaanslag: iets heel anders;", "In dit besluit wordt verstaan onder:"],
])


def _graaf() -> FakeGraph:
    def antwoord(q: str) -> str:
        if "LCASE(STR(?begrip))" in q:
            return DEFS
        if "?naar WHERE" in q:
            return _tsv(["naar"], [[f"{AWR}:artikel:1"]])
        return ""
    return FakeGraph(results=antwoord)


def test_brondefinities_letterlijk_en_de_sterkste_plaats_eerst():
    uit = bk.zoek_brondefinities(_graaf(), _invoer("brondefinitie"))
    assert [v["definitie"]["vindplaats_soort"] for v in uit.voorstellen] == ["regeling", "definitieverwijzing", "elders"]
    iw, awr, elders = uit.voorstellen
    assert (iw["definitie"]["definitie"], iw["definitie"]["herkomst"], iw["aandacht"]) == (
        "de voorlopige aanslag en de aanslag", "letterlijk", "groen")
    assert iw["definitie"]["definitie"] in D and awr["definitie"]["definitie"] in AWR_TEKST
    assert (awr["aandacht"], awr["aandachtspunten"]) == ("geel", ["DEFINITIE_VIA_VERWIJZING"])
    assert elders["aandachtspunten"] == ["DEFINITIE_ELDERS"]


def test_een_definitie_die_er_al_staat_wordt_niet_nog_eens_voorgesteld():
    uit = bk.zoek_brondefinities(_graaf(), _invoer("brondefinitie", definitie="de voorlopige aanslag en de aanslag"))
    assert "regeling" not in [v["definitie"]["vindplaats_soort"] for v in uit.voorstellen]


def test_geen_treffer_is_een_melding():
    uit = bk.zoek_brondefinities(FakeGraph(results=lambda q: ""), _invoer("brondefinitie"))
    assert uit.voorstellen == [] and uit.melding == "Geen wettelijke definitie gevonden voor “belastingaanslag”."


def test_alleen_een_uitbreiding_is_geen_definitie_en_dat_zegt_lex():
    mede = _tsv(["node", "begrip", "tekst", "aanhef"], [
        [f"{IW}:artikel:2:lid:2:o:d", "aanslagbiljet", "aanslagbiljet: de kennisgeving van de belastingaanslag;",
         "Deze wet verstaat mede onder:"]])
    uit = bk.zoek_brondefinities(FakeGraph(results=lambda q: mede if "LCASE" in q else ""),
                                 _invoer("brondefinitie", naam="aanslagbiljet"))
    assert uit.voorstellen == []
    assert uit.melding.startswith("De wet breidt “aanslagbiljet” alleen uit of sluit iets uit")


def test_de_zoekterm_volgt_naam_en_alternatieve_termen():
    q = bk.q_brondefinities(ka.termen({"naam": "Belasting Aanslag", "alternatieve_termen": ["aanslag", "aanslag"]}))
    assert 'CONTAINS(LCASE(STR(?begrip)), "belasting aanslag")' in q and 'CONTAINS(LCASE(STR(?begrip)), "aanslag")' in q


# --- scherper -------------------------------------------------------------------------------------

def _frs():
    return ka.fragmenten_voor(MANIFEST, [_kant()])


def test_fragmenten_komen_uit_de_passages_en_de_begripsbepaling_zonder_de_kale_term():
    teksten = [f.tekst for f in _frs()]
    assert "de voorlopige aanslag en de aanslag" in teksten
    assert "belastingaanslag" not in teksten


def test_scherper_samengesteld_uit_fragmenten():
    frs = _frs()
    fr = next(f for f in frs if f.tekst == "de voorlopige aanslag en de aanslag")
    uit = ka.valideer_scherper(MANIFEST, _kant(), frs, {"herkomst": "samengesteld", "fragmenten": [fr.id],
                                                        "definitie": "", "motivatie": "Uit de wet."})
    [v] = uit.voorstellen
    assert (v["definitie"]["definitie"], v["definitie"]["herkomst"], v["aandacht"]) == (
        "de voorlopige aanslag en de aanslag", "samengesteld", "geel")
    assert v["definitie"]["fragmenten"][0]["id"] == fr.id


def test_scherper_weigert_een_onbekend_fragment_een_cirkel_en_hetzelfde():
    frs = _frs()
    assert ka.valideer_scherper(MANIFEST, _kant(), frs, {"herkomst": "samengesteld", "fragmenten": ["Fnep0000000"],
                                                         "definitie": "", "motivatie": ""}).voorstellen == []
    cirkel = ka.valideer_scherper(MANIFEST, _kant(), frs, {"herkomst": "geformuleerd", "fragmenten": [frs[0].id],
                                                           "definitie": "een belastingaanslag van de ontvanger",
                                                           "motivatie": ""})
    assert cirkel.voorstellen == [] and cirkel.melding == toetsen.TEKST["CIRCULAIR_VERWORPEN"]
    zelfde = ka.valideer_scherper(MANIFEST, _kant(definitie="een aanslag van de fiscus"), frs, {
        "herkomst": "geformuleerd", "fragmenten": [frs[0].id], "definitie": "een  aanslag van de fiscus", "motivatie": ""})
    assert zelfde.voorstellen == [] and zelfde.melding.startswith(ka.TEKST["GEEN_VERBETERING"])
    assert ka.valideer_scherper(MANIFEST, _kant(), frs, None).melding == ka.TEKST["MODEL_ONBRUIKBAAR"]


def test_een_geformuleerde_definitie_is_geel_met_haar_signalen():
    frs = _frs()
    [v] = ka.valideer_scherper(MANIFEST, _kant(), frs, {"herkomst": "geformuleerd", "fragmenten": [frs[0].id],
                                                        "definitie": "een beschikking die een te betalen bedrag vaststelt",
                                                        "motivatie": "Scherper."}).voorstellen
    assert v["aandacht"] == "geel" and "DOOR_LEX_GEFORMULEERD" in v["aandachtspunten"]


# --- betekenisverschil en voorbeelden -------------------------------------------------------------

def test_verschil_geeft_uitleg_en_de_grens_als_toelichting():
    a = _kant()
    b = ka.kant_uit({"id": "b2", "inhoud": {"naam": "ontvanger"}, "leden": ["e2"]}, MANIFEST)
    frs = ka.fragmenten_voor(MANIFEST, [a, b])
    uit = ka.valideer_verschil(a, b, frs, {"vergelijking": "verschil", "uitleg": "Het ene is een besluit.",
                                           "fragmenten": [frs[0].id], "toelichting": "Een persoon valt er niet onder."})
    uitleg, grens = uit.voorstellen
    assert uitleg["tekst"] == "Ten opzichte van “ontvanger”: Het ene is een besluit."
    assert uitleg["vergelijking"] == "verschil"
    assert (grens["veld"], grens["tekst"]) == ("context", "Een persoon valt er niet onder.")
    # Zonder grens geen toelichting, ook niet bij onbeslist (spoor I1: geen open vragen meer).
    [alleen] = ka.valideer_verschil(a, b, frs, {"vergelijking": "onbeslist", "uitleg": "De tekst zegt het niet.",
                                                "fragmenten": [frs[0].id], "waarom": ""}).voorstellen
    assert alleen["veld"] == "uitleg"
    assert ka.valideer_verschil(a, b, frs, {"vergelijking": "verschil", "uitleg": "x", "fragmenten": ["Fnep"],
                                            "waarom": ""}).voorstellen == []


def test_voorbeelden_zonder_dubbelen_en_met_signalen():
    k = _kant(definitie="de voorlopige aanslag en de aanslag", voorbeelden=[{"tekst": "Een aanslag IB 2025", "oordeel": "wel"}])
    uit = ka.valideer_voorbeelden(k, {"voorbeelden": [
        {"tekst": "Een aanslag IB 2025", "oordeel": "wel", "waarom": ""},          # staat er al
        {"tekst": "Een voorlopige aanslag IB", "oordeel": "wel", "waarom": "voorlopig"},
        {"tekst": "Het is de voorlopige aanslag en de aanslag", "oordeel": "onzeker", "waarom": ""},
        {"tekst": "", "oordeel": "wel", "waarom": ""}]})
    assert [v["tekst"] for v in uit.voorstellen] == ["Een voorlopige aanslag IB", "Het is de voorlopige aanslag en de aanslag"]
    assert uit.voorstellen[0]["motivatie"] == "voorlopig" and "toelichting" not in uit.voorstellen[0]
    assert "GEEN_TEGENVOORBEELD" in uit.voorstellen[0]["aandachtspunten"]
    assert "HERHAALT_DEFINITIE" in uit.voorstellen[1]["aandachtspunten"]


@pytest.mark.parametrize(("tekst", "verwacht"), [
    ("Fragment Fb3947575ed verwijst naar de dagtekening.", "De bepaling verwijst naar de dagtekening."),
    ("Een aanslag (vgl. art. 15 AWR en F-ede1750bce) is geen beschikking.", "Een aanslag (vgl. art. 15 AWR) is geen beschikking."),
    ("Dit staat er (Fa1b2c3d4e5).", "Dit staat er."),
    ("Zie [Fa1b2c3d4e5], dus wel.", "Zie de bepaling, dus wel."),
    ("Fabriek B.V. vraagt uitstel aan.", "Fabriek B.V. vraagt uitstel aan."),
])
def test_een_fragment_id_komt_niet_in_de_tekst(tekst, verwacht):
    """Termijnen, 16 dec 2026: fragment-id's stonden in voorbeelden en motivaties."""
    assert ka.zonder_fragment_ids(tekst) == verwacht


def test_voorbeelden_en_uitleg_zonder_fragment_ids():
    k = _kant(definitie="een vastgesteld bedrag")
    uit = ka.valideer_voorbeelden(k, {"voorbeelden": [
        {"tekst": "Fragment Fb3947575ed: Jan krijgt op 1 maart 2026 een aanslag van € 100.", "oordeel": "wel",
         "waarom": "Volgt uit Fb3947575ed."}]})
    assert "Fb3947575ed" not in uit.voorstellen[0]["tekst"] + uit.voorstellen[0]["motivatie"]
    frs = _frs()
    u = ka.valideer_uitleg(k, frs, {"uitleg": f"Een aanslag zegt hoeveel je betaalt ({frs[0].id}).",
                                    "fragmenten": [frs[0].id], "motivatie": ""})
    assert frs[0].id not in u.voorstellen[0]["tekst"]


def test_de_voorbeeldprompt_vraagt_een_concreet_geval_en_geen_verplicht_grensgeval():
    """V1 uit de toetsmaat: begrip vooraan, een verzonnen rechtssubject, een datum of bedrag; onzeker alleen
    als de wet het geval open laat (Termijnen, 16 dec 2026: ±20 keer onzeker waar de wet beslist)."""
    for stuk in ("begrip vooraan", "verzonnen", "naam", "onzeker alleen", "grensgeval is niet verplicht",
                 "nooit naar een fragment-id"):
        assert stuk in ka.SYSTEEM_VOORBEELDEN.lower(), stuk
    assert "bevoegdheden" in ka.SYSTEEM_UITLEG


def test_elke_code_heeft_een_tekst():
    bron = (Path(ka.__file__)).read_text()
    gebruikt = {n.value for n in ast.walk(ast.parse(bron)) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and n.value.isupper() and "_" in n.value and len(n.value) > 6}
    assert gebruikt <= set(ka.TEKST) | set(toetsen.TEKST)
    assert not set(ka.TEKST) & set(toetsen.TEKST)


# --- het api-contract -----------------------------------------------------------------------------

def _velden(klasse: str) -> set[str]:
    boom = ast.parse(API_CONTRACT.read_text())
    k = next(n for n in boom.body if isinstance(n, ast.ClassDef) and n.name == klasse)
    return {s.target.id for s in k.body if isinstance(s, ast.AnnAssign)}


def test_elk_voorstel_heeft_de_vorm_van_het_api_contract():
    frs = _frs()
    voorstellen = [*bk.zoek_brondefinities(_graaf(), _invoer("brondefinitie")).voorstellen,
                   *ka.valideer_scherper(MANIFEST, _kant(), frs, {"herkomst": "geformuleerd", "fragmenten": [frs[0].id],
                                                                  "definitie": "een vastgesteld bedrag", "motivatie": ""}).voorstellen,
                   *ka.valideer_voorbeelden(_kant(definitie="x"), {"voorbeelden": [
                       {"tekst": "y", "oordeel": "niet", "waarom": ""}]}).voorstellen]
    for v in voorstellen:
        assert set(v) <= _velden("VoorstelInvoer"), set(v) - _velden("VoorstelInvoer")
        if "definitie" in v:
            assert set(v["definitie"]) <= _velden("DefinitieWaarde")


# --- de stroom ------------------------------------------------------------------------------------

class NepApi:
    def __init__(self, invoer):
        self.invoer = invoer
        self.uitkomst: dict | None = None
        self.mislukt: list[str] = []
        self.geboekt: list[str] = []

    async def haal_kaartrun(self, wg, b, rid):
        return {"id": rid, "invoer_id": "I1", "invoer": self.invoer}

    async def meld_kaart_loopt(self, wg, b, rid):
        return {}

    async def zet_kaart_uitkomst(self, wg, b, rid, u):
        self.uitkomst = u
        return {}

    async def meld_kaart_mislukt(self, wg, b, rid, reden):
        self.mislukt.append(reden)
        return {}

    async def boek_verbruik(self, verbruik, *, model, gesprek_id, run_id):
        self.geboekt.append(run_id)
        return {}

    async def aclose(self):
        pass


class NepModel:
    def __init__(self):
        self.meter = Verbruiksmeter()
        self.aanroepen = 0

    def create(self, **kw):
        self.aanroepen += 1
        tool = kw["tools"][0]
        frs = tool["input_schema"]["properties"]["fragmenten"]["items"]["enum"]
        resp = response([tool_block("t", tool["name"], {"herkomst": "geformuleerd", "fragmenten": [frs[0]],
                                                         "definitie": "een vastgesteld te betalen bedrag",
                                                         "motivatie": "Scherper."})], "tool_use")
        resp.usage = SimpleNamespace(input_tokens=300, output_tokens=40)
        self.meter.tel_response(resp)
        return resp


async def _verloop(invoer, **kw):
    api = NepApi(invoer)
    events = [ev async for ev in bk.kaart_stroom("w1", "b1", "k1", None, settings=make_settings(), user_id="jurist",
                                                 api=api, **kw)]
    return api, events


def test_scherper_boekt_het_verbruik_en_zet_de_voorstellen_terug():
    model = NepModel()
    api, events = asyncio.run(_verloop(_invoer(), maak_llm=lambda s: model, budget_toegestaan=_ja))
    assert model.aanroepen == 1 and api.geboekt == ["kaart-k1"]
    [v] = api.uitkomst["voorstellen"]
    assert v["definitie"]["herkomst"] == "geformuleerd"
    assert (api.uitkomst["tokens"], api.uitkomst["invoer_id"]) == (340, "I1")
    assert api.uitkomst["promptversie"] == ka.promptversie("scherper")
    assert [e["type"] for e in events][-2:] == ["opgeslagen", "done"]


def test_de_herkomst_noemt_het_gekozen_model(monkeypatch):
    """Review dec 2026, L3: de beheerder koos een model voor `stap:kaartactie`; de herkomst noemt dat, niet de env."""
    from agent import modelkeuze
    monkeypatch.setattr(modelkeuze, "model_voor",
                        lambda sleutels, gevraagd: "gekozen-model" if "stap:kaartactie" in sleutels else gevraagd)
    api, _ = asyncio.run(_verloop(_invoer(), maak_llm=lambda s: NepModel(), budget_toegestaan=_ja))
    assert api.uitkomst["model"] == "gekozen-model"


async def _ja():
    return True


async def _nee():
    return False


@pytest.mark.risico("R05")
def test_budget_op_start_geen_model():
    model = NepModel()
    api, events = asyncio.run(_verloop(_invoer(), maak_llm=lambda s: model, budget_toegestaan=_nee))
    assert model.aanroepen == 0 and api.uitkomst is None
    assert api.mislukt == ["Het tokenbudget is op."] and events[-1]["soort"] == "budget"


def test_brondefinitie_gebruikt_geen_model_en_geen_budget():
    def geen_model(s):
        raise AssertionError("de brondefinitie mag geen model gebruiken")
    api, _ = asyncio.run(_verloop(_invoer("brondefinitie"), graph=_graaf(), maak_llm=geen_model, budget_toegestaan=_nee))
    assert len(api.uitkomst["voorstellen"]) == 3 and api.uitkomst["model"] == ""


def test_een_falend_model_is_een_mislukte_run_met_boeking():
    class Faalt(NepModel):
        def create(self, **kw):
            raise RuntimeError("provider weg")
    api, events = asyncio.run(_verloop(_invoer("voorbeelden", definitie="x"), maak_llm=lambda s: Faalt(),
                                       budget_toegestaan=_ja))
    assert api.uitkomst is None and api.mislukt and events[-1]["soort"] == "model"
