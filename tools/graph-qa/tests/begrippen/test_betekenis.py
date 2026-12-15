"""Het betekenisdossier en de toetsen erop (spoor M, M2), op casus A en B uit de graaf."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent.begrippen_pipeline import betekenis, kaartacties as ka, signalen, toetsen
from agent.begrippen_pipeline.besluit import beslis_alle
from agent.begrippen_pipeline.keten import _kandidaten
from agent.begrippen_pipeline.model import (
    Besluit, Bron, Contextbron, Formulering, Fragment, Herkomst, Kaart, Manifest, Onderzoek, Reden, Rol, Taalanalyse,
    fragment_id,
)
from fakes import FakeLLM, response, tool_block

CASUS = json.loads((Path(__file__).resolve().parents[2] / "eval" / "betekenisonderzoek_casus.json").read_text())
NODES = {n["bron_iri"]: n for n in CASUS["nodes"]}
A = "urn:bwb:BWBR0002320:artikel:30fb"
B = "urn:bwb:BWBR0002320:artikel:30fc"


def _bron(iri: str, cls=Bron, **extra):
    n = NODES[iri]
    return cls(bron_iri=iri, tekst=n["tekst"], bron_hash=n["bron_hash"], label=f"art. {iri.split(':artikel:')[1]}",
               regeling="BWBR0002320", **extra)


def casus(c: str, met_onderzoek: bool = True) -> tuple[Manifest, Onderzoek | None]:
    fs = CASUS["casus"][c]["formuleringen"]
    m = Manifest(bronnen=tuple(_bron(i) for i in sorted({f["bron_iri"] for f in fs})),
                 formuleringen=tuple(Formulering(element_id=f"e{i}", **f) for i, f in enumerate(fs)))
    if not met_onderzoek:
        return m, None
    art = fs[0]["bron_iri"].rsplit(":lid:", 1)[0]
    eigen = {b.bron_iri for b in m.bronnen}
    ctx = tuple(_bron(i, Contextbron, rol=Rol.ONDERZOEK, reden=Reden.ZELFDE_ARTIKEL, voor=("e0",))
                for i in NODES if i.startswith(art + ":") and NODES[i]["tekst"] and i not in eigen)
    return m, Onderzoek(manifest_id=m.id, bronnen=ctx)


# --- de regels -------------------------------------------------------------------------------------

def _gevallen(soort: str):
    return [pytest.param(r, g, id=f"{r['id']}-{soort}-{i}")
            for r in betekenis.berekeningsregels() for i, g in enumerate(r["tests"][soort])]


@pytest.mark.parametrize("regel, geval", _gevallen("positief") + _gevallen("rand") + _gevallen("overlap"))
def test_een_berekeningsregel_vangt_haar_gevallen(regel, geval):
    assert betekenis._compileer(regel["patroon"], geval["term"]).search(geval["tekst"]), regel["id"]


@pytest.mark.parametrize("regel, geval", _gevallen("negatief"))
def test_een_berekeningsregel_matcht_niet_op_negatief(regel, geval):
    assert not betekenis._compileer(regel["patroon"], geval["term"]).search(geval["tekst"]), regel["id"]


# --- het dossier -----------------------------------------------------------------------------------

def test_casus_a_parallelle_leden_met_de_varianten():
    m, o = casus("A")
    d = betekenis.dossier(m, o, ("e0",), ["herziening"])
    [p] = d.met(betekenis.PARALLEL)
    assert p.bron_iris == tuple(f"{A}:lid:{n}" for n in (4, 1, 2, 3, 5, 6))
    assert set(p.specifiek) == {"positief", "negatief", "hoger", "lager", "kleiner", "groter"}
    assert any("specifiek geval" in v for v in d.vragen)
    assert d.met("GEEN_DEFINITIE_GEVONDEN")
    assert d.onderzoek_id == o.id and d.onderzocht == 7


def test_zonder_onderzoek_ziet_het_dossier_alleen_het_manifest():
    m, _ = casus("A", met_onderzoek=False)
    d = betekenis.dossier(m, None, ("e0",), ["herziening"])
    assert not d.met(betekenis.PARALLEL) and d.onderzoek_id == ""
    assert "alleen de bepalingen met de passages" in d.met("GEEN_DEFINITIE_GEVONDEN")[0].detail


def test_casus_b_de_kwalificatie_in_lid_7_is_een_samenstelling():
    m, o = casus("B")
    d = betekenis.dossier(m, o, ("e0", "e1"), ["belasting"])
    [s] = d.met(betekenis.SAMENGESTELD)
    assert s.bron_iris == (f"{B}:lid:7",) and "te betalen bedrag aan belasting" in s.detail
    # Voor de samenstelling zelf is lid 7 een kwalificatie binnen het bereik "dit artikel".
    [k] = d.met(betekenis.DEFINITIE)
    assert k.term == "te betalen bedrag aan belasting" and "alle passages binnen" in k.detail


def test_het_dossier_is_deterministisch_en_nooit_een_interpretatie():
    m, o = casus("A")
    een, twee = betekenis.dossier(m, o, ("e0",), ["herziening"]), betekenis.dossier(m, o, ("e0",), ["herziening"])
    assert een == twee and een.id == twee.id
    assert all(b.soort is not betekenis.Soort.INTERPRETATIE for b in een.bevindingen)
    # Elk genoemd fragment bestaat in de fragmentruimte van manifest + onderzoek.
    from agent.begrippen_pipeline import fragmenten
    ruimte = fragmenten.alle(m, o)
    assert all(f in ruimte for b in een.bevindingen for f in b.fragmenten)


def test_het_blok_noemt_context_bevindingen_en_vragen():
    m, o = casus("A")
    regels = betekenis.blok(betekenis.dossier(m, o, ("e0",), ["herziening"]))
    assert regels[0].startswith("ONDERZOCHTE CONTEXT: 7 bepalingen")
    assert any("PARALLELLE_BEPALINGEN" in r for r in regels) and any("OPEN VRAGEN" in r for r in regels)
    assert betekenis.blok(None)[0].startswith("ONDERZOCHTE CONTEXT: geen")


# --- de toetsen ------------------------------------------------------------------------------------

def _fr(iri: str, tekst: str) -> Fragment:
    s = NODES[iri]["tekst"].index(tekst)
    return Fragment(id=fragment_id(iri, s, s + len(tekst)), bron_iri=iri, start=s, eind=s + len(tekst), tekst=tekst)


def test_casus_a_een_toepassingsgeval_als_definitie_wordt_gemarkeerd():
    m, o = casus("A")
    d = betekenis.dossier(m, o, ("e0",), ["herziening"])
    fr = _fr(f"{A}:lid:4", "Bij herziening van een voorlopige aanslag inkomstenbelasting of vennootschapsbelasting "
                           "met een negatief bedrag tot een voorlopige aanslag met positief bedrag")
    slecht = Kaart(groep_id="G1", naam="herziening", herkomst=Herkomst.GEFORMULEERD, fragmenten=(fr,),
                   definitie="De wijziging van een voorlopige aanslag met een negatief bedrag tot een voorlopige "
                             "aanslag met een positief bedrag.")
    codes = toetsen.signalen(slecht, ["Rechtsfeit"], d)
    assert "ALGEMENE_NAAM_SPECIFIEKE_DEFINITIE" in codes and "ONDERBOUWING_EEN_VOORKOMEN" in codes
    goed = slecht.model_copy(update={"definitie": "De wijziging van een voorlopige aanslag inkomstenbelasting of "
                                                  "vennootschapsbelasting in een andere voorlopige aanslag."})
    assert "ALGEMENE_NAAM_SPECIFIEKE_DEFINITIE" not in toetsen.signalen(goed, ["Rechtsfeit"], d)


def test_casus_b_een_rechtsgevolg_in_de_definitie_en_tegenbewijs():
    m, o = casus("B")
    d = betekenis.dossier(m, o, ("e0", "e1"), ["belasting"])
    fr = _fr(f"{B}:lid:2", "De belastingrente wordt enkelvoudig berekend over het tijdvak dat aanvangt 6 maanden te "
                           "rekenen vanaf het einde van het tijdvak waarover de belasting wordt geheven en eindigt op de "
                           "dag voorafgaand aan de dag waarop de aanslag")
    kaart = Kaart(groep_id="G1", naam="belasting", herkomst=Herkomst.GEFORMULEERD, fragmenten=(fr,),
                  definitie="De inkomstenbelasting of vennootschapsbelasting die als grondslag voor de berekening van "
                            "belastingrente dient.")
    codes = toetsen.signalen(kaart, ["Rechtsobject"], d)
    assert {"RECHTSGEVOLG_IN_DEFINITIE", "TEGENBEWIJS_IN_ONDERZOEK"} <= set(codes)
    verrekening = kaart.model_copy(update={"definitie": "Het bedrag na de verrekening van de voorheffingen."})
    assert "AFLEIDING_IN_DEFINITIE" in toetsen.signalen(verrekening, ["Rechtsobject"], d)


def test_een_letterlijke_definitie_krijgt_geen_dossiersignalen_en_zonder_dossier_niets_nieuws():
    m, o = casus("B")
    d = betekenis.dossier(m, o, ("e0",), ["belasting"])
    letterlijk = Kaart(groep_id="G1", naam="te betalen bedrag aan belasting", herkomst=Herkomst.LETTERLIJK,
                       definitie="het bedrag na de verrekening ingevolge", definitie_bron_iri=f"{B}:lid:7")
    assert toetsen.signalen(letterlijk, ["Rechtsobject"], d) == []
    kaart = Kaart(groep_id="G1", naam="x", herkomst=Herkomst.GEFORMULEERD, definitie="grondslag voor iets",
                  fragmenten=(_fr(f"{B}:lid:7", "het bedrag na de verrekening ingevolge"),))
    assert toetsen.signalen(kaart, []) == ["DOOR_LEX_GEFORMULEERD"]


def test_de_garanties_gelden_over_manifest_en_onderzoek():
    m, o = casus("B")
    from agent.begrippen_pipeline import fragmenten
    fr = next(f for f in fragmenten.knip(o.bron(f"{B}:lid:7")) if f.tekst.startswith("het bedrag"))
    kaart = Kaart(groep_id="G1", naam="x", herkomst=Herkomst.SAMENGESTELD, definitie=fr.tekst, fragmenten=(fr,))
    assert toetsen.garanties(m, kaart) == ["FRAGMENT_ONBEKEND"]
    assert toetsen.garanties(m, kaart, o) == []
    vals = fr.model_copy(update={"tekst": "het bedrag na verrekening"})
    assert toetsen.garanties(m, kaart.model_copy(update={"fragmenten": (vals,), "definitie": vals.tekst}), o) == [
        "FRAGMENT_NIET_LETTERLIJK"]


# --- scherper met het dossier ----------------------------------------------------------------------

def _kant(m: Manifest) -> ka.Kant:
    return ka.Kant(id="b1", inhoud={"naam": "herziening"}, leden=("e0",))


def test_scherper_krijgt_het_dossier_en_de_context_en_bewaart_de_duiding():
    m, o = casus("A")
    frs = ka.fragmenten_voor(m, [_kant(m)], onderzoek=o)
    algemeen = next(f for f in frs if f.bron_iri == f"{A}:lid:1")
    llm = FakeLLM([response([tool_block("t", ka.TOOL_SCHERPER, {
        "herkomst": "geformuleerd", "fragmenten": [algemeen.id],
        "definitie": "De wijziging van een voorlopige aanslag inkomstenbelasting of vennootschapsbelasting in een "
                     "andere voorlopige aanslag.",
        "motivatie": "Alle leden delen de opening.", "soort": "begrip", "bereik": "algemeen", "voorkeursterm": "",
        "ontbreekt": ""})], "tool_use")])
    uit = ka.scherper(llm, "m", m, _kant(m), {}, o)
    [v] = uit.voorstellen
    assert v["duiding"] == {"soort": "begrip", "bereik": "algemeen", "voorkeursterm": "", "ontbreekt": ""}
    assert "ALGEMENE_NAAM_SPECIFIEKE_DEFINITIE" not in v["aandachtspunten"]
    prompt = llm.calls[0]["messages"][0]["content"]
    assert "PARALLELLE_BEPALINGEN" in prompt and "OPEN VRAGEN" in prompt
    schema = llm.calls[0]["tools"][0]["input_schema"]
    assert {"soort", "bereik", "voorkeursterm", "ontbreekt"} <= set(schema["required"])


def test_scherper_ziet_af_met_een_reden():
    m, o = casus("A")
    frs = ka.fragmenten_voor(m, [_kant(m)], onderzoek=o)
    uit = ka.valideer_scherper(m, _kant(m), frs, {"herkomst": "geen", "fragmenten": [], "definitie": "",
                                                  "motivatie": "", "soort": "begrip", "bereik": "algemeen",
                                                  "voorkeursterm": "", "ontbreekt": "geen definitie in de wet"})
    assert uit.voorstellen == [] and uit.melding == "Onvoldoende bewijs: geen definitie in de wet"


def test_een_ongeldige_duiding_wordt_niet_geraden():
    assert betekenis.duiding_uit({"soort": "verzonnen"}) is None
    assert betekenis.duiding_uit({}).soort == "begrip"


# --- signalen in de keten --------------------------------------------------------------------------

def _taal(m: Manifest, term: str) -> dict[str, Taalanalyse]:
    return {f.element_id: Taalanalyse(element_id=f.element_id, kern=term, term=term) for f in m.formuleringen}


def test_een_berekening_op_de_term_maakt_zelfde_bepaling_een_vraag():
    tekst = "Het bijdrage-inkomen wordt verminderd met de aftrek. Over het bijdrage-inkomen is premie verschuldigd."
    b = Bron(bron_iri="urn:bwb:BWBR0018450:artikel:43:lid:3", tekst=tekst, bron_hash="h")
    s1, s2 = tekst.index("bijdrage-inkomen"), tekst.rindex("bijdrage-inkomen")
    m = Manifest(bronnen=(b,), formuleringen=(
        Formulering(element_id="a", bron_iri=b.bron_iri, start=s1, eind=s1 + 16, tekst="bijdrage-inkomen", jas_klasse="x"),
        Formulering(element_id="b", bron_iri=b.bron_iri, start=s2, eind=s2 + 16, tekst="bijdrage-inkomen", jas_klasse="x")))
    sig = signalen.zelfde_term(m, _taal(m, "bijdrage-inkomen"))
    assert [s.bewijs.code for s in sig] == ["ZELFDE_TERM", "ZELFDE_BEPALING", "BEREKENING_IN_BEPALING"]
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.POSSIBLE_LINK and besluit.regel == "Z-STERK-MET-TWIJFEL"


def test_een_contextdefinitie_verbindt_passages_binnen_haar_bereik():
    regeling = "urn:bwb:BWBR0000001"
    b1 = Bron(bron_iri=f"{regeling}:artikel:5:lid:1", tekst="De termijn loopt af.", bron_hash="1")
    b2 = Bron(bron_iri=f"{regeling}:artikel:6", tekst="Na de termijn volgt niets.", bron_hash="2")
    m = Manifest(bronnen=(b1, b2), formuleringen=(
        Formulering(element_id="a", bron_iri=b1.bron_iri, start=3, eind=10, tekst="termijn", jas_klasse="x"),
        Formulering(element_id="b", bron_iri=b2.bron_iri, start=6, eind=13, tekst="termijn", jas_klasse="x")))
    defbron = Contextbron(bron_iri=f"{regeling}:artikel:1", tekst="In deze wet wordt verstaan onder termijn: een "
                          "periode van zes weken.", bron_hash="d", rol=Rol.ONDERZOEK, reden=Reden.DEFINITIE_IN_REGELING)
    o = Onderzoek(manifest_id=m.id, bronnen=(defbron,))
    [s] = signalen.uit_contextdefinities(m, _taal(m, "termijn"), o)
    assert (s.bewijs.code, s.bewijs.bron_iri) == ("WETTELIJKE_TERM", defbron.bron_iri)
    assert signalen.uit_contextdefinities(m, _taal(m, "termijn"), None) == []
    smal = defbron.model_copy(update={"tekst": "Voor de toepassing van artikel 5 wordt verstaan onder termijn: zes weken."})
    [t] = signalen.uit_contextdefinities(m, _taal(m, "termijn"), Onderzoek(manifest_id=m.id, bronnen=(smal,)))
    assert t.bewijs.code == "BUITEN_BEREIK"


# --- voorbeelden (M3) ------------------------------------------------------------------------------

DEF_A = "De wijziging van een voorlopige aanslag inkomstenbelasting of vennootschapsbelasting in een andere voorlopige aanslag"


def test_kenmerken_volgen_deterministisch_uit_de_definitie():
    km = ka.kenmerken(DEF_A)
    assert km == ka.kenmerken(DEF_A) and len(km) >= 2
    assert ka.kenmerken("Een tijdvak.") == ["Een tijdvak."]
    assert ka.kenmerken("") == []


def test_ontdubbelen_op_kenmerk_en_oordeel_niet_op_getallen_en_namen():
    grens = {"6"}
    a = ka.ontdubbelsleutel("wel", "K1", "Jan krijgt in 2024 een aanslag van € 1.200 na 6 maanden.", grens)
    b = ka.ontdubbelsleutel("wel", "K1", "Piet krijgt in 2025 een aanslag van € 3.400 na 6 maanden.", grens)
    c = ka.ontdubbelsleutel("wel", "K1", "Piet krijgt in 2025 een aanslag van € 3.400 na 7 maanden.", grens)
    assert a == b and a != c                     # de grenswaarde 6 blijft letterlijk
    neg = ka.ontdubbelsleutel("wel", "K1", "Een aanslag met een negatief bedrag van € 100.", grens)
    pos = ka.ontdubbelsleutel("wel", "K1", "Een aanslag met een positief bedrag van € 100.", grens)
    assert neg != pos                            # het teken maakt het verschil
    assert a != ka.ontdubbelsleutel("niet", "K1", "Jan krijgt in 2024 een aanslag van € 1.200 na 6 maanden.", grens)


def test_voorbeelden_met_soort_toets_en_kenmerk_en_een_dubbel_valt_weg():
    m, o = casus("A")
    k = ka.Kant(id="b1", inhoud={"naam": "herziening", "definitie": DEF_A}, leden=("e0",))
    km = ka.kenmerken(DEF_A)
    llm = FakeLLM([response([tool_block("t", ka.TOOL_VOORBEELDEN, {"voorbeelden": [
        {"tekst": "Jan krijgt een voorlopige aanslag van € 1.000 die wordt verhoogd naar € 2.000.", "oordeel": "wel",
         "soort": "positief", "toetst": "begrip", "kenmerk": "K1", "waarom": "a"},
        {"tekst": "Piet krijgt een voorlopige aanslag van € 3.000 die wordt verhoogd naar € 4.000.", "oordeel": "wel",
         "soort": "positief", "toetst": "begrip", "kenmerk": "K1", "waarom": "b"},
        {"tekst": "Een definitieve aanslag wordt verminderd.", "oordeel": "niet", "soort": "tegenvoorbeeld",
         "toetst": "begrip", "kenmerk": "K2", "waarom": "c"},
        {"tekst": "Over het verschil wordt belastingrente in rekening gebracht.", "oordeel": "wel",
         "soort": "afwijkend", "toetst": "rechtsgevolg", "kenmerk": "K1", "waarom": "d"},
    ]})], "tool_use")])
    uit = ka.voorbeelden(llm, "m", m, k, {}, o)
    assert [v["tekst"][:4] for v in uit.voorstellen] == ["Jan ", "Een ", "Over"]
    assert uit.voorstellen[0]["kenmerk"] == km[0] and uit.voorstellen[1]["soort_voorbeeld"] == "tegenvoorbeeld"
    assert "SEMANTISCH_DUBBEL" in uit.voorstellen[0]["aandachtspunten"] and uit.melding.startswith("1 voorbeeld viel weg")
    assert "TOETST_ANDERE_VRAAG" in uit.voorstellen[2]["aandachtspunten"]
    prompt = llm.calls[0]["messages"][0]["content"]
    assert "KENMERKEN" in prompt and "[K1]" in prompt and "FRAGMENTEN" in prompt and "PARALLELLE_BEPALINGEN" in prompt
    items = llm.calls[0]["tools"][0]["input_schema"]["properties"]["voorbeelden"]["items"]
    assert items["properties"]["kenmerk"]["enum"] == [f"K{i}" for i in range(1, len(km) + 1)]


def test_er_is_geen_vast_minimum_aan_voorbeelden():
    k = ka.Kant(id="b1", inhoud={"naam": "x", "definitie": "Een tijdvak van zes weken."}, leden=())
    uit = ka.valideer_voorbeelden(k, {"voorbeelden": [{"tekst": "Een periode van drie dagen.", "oordeel": "niet",
                                                       "soort": "tegenvoorbeeld", "toetst": "begrip", "kenmerk": "K1",
                                                       "waarom": ""}]})
    assert len(uit.voorstellen) == 1 and "GEEN_TEGENVOORBEELD" not in uit.voorstellen[0]["aandachtspunten"]
    assert "drie tot vijf" not in ka.SYSTEEM_VOORBEELDEN


# --- runs en cache (M3) ----------------------------------------------------------------------------

def test_de_promptversie_van_uitleg_is_eigen():
    assert ka.promptversie("uitleg") != ka.promptversie("brondefinitie")
    assert len({ka.promptversie(a) for a in ("brondefinitie", "scherper", "uitleg", "voorbeelden",
                                             "betekenisverschil", "toelichting")}) == 6


def test_het_batch_id_neemt_het_onderzoek_op_en_blijft_zonder_gelijk():
    from agent.begrippen_pipeline import verdieping as vd
    zonder = vd.batch_id("kaart", ["G1"], "p", "m")
    assert vd.batch_id("kaart", ["G1"], "p", "m", "") == zonder
    assert vd.batch_id("kaart", ["G1"], "p", "m", "O1") != zonder


# --- het gesprek (M4) ------------------------------------------------------------------------------

def test_de_zinnen_over_het_onderzoek_komen_uit_code():
    from agent.begrippen_beurt import onderzoekszin
    assert onderzoekszin(None) == ""
    assert onderzoekszin({"bronnen": 7, "ontbrekend": {"budget": 3, "onbereikbaar": 1}}) == (
        " Ik las 7 bepalingen eromheen mee als context; niet onderzocht: 3 buiten het budget, 1 onbereikbaar.")
    m, o = casus("A")
    s = betekenis.samenvatting(betekenis.dossier(m, o, ("e0",), ["herziening"]))
    assert betekenis.zin(s) == "Ik las 7 bepalingen eromheen mee; 1 open betekenisvraag staat in de motivatie."
    assert betekenis.zin({}) == ""


def _twee_in_een_lid(tekst: str, woord: str, klassen: tuple[str, str], **taal) -> tuple[Manifest, dict]:
    b = Bron(bron_iri="urn:bwb:BWBR0004770:artikel:9:lid:7", tekst=tekst, bron_hash="h")
    s1, s2 = tekst.index(woord), tekst.rindex(woord)
    m = Manifest(bronnen=(b,), formuleringen=(
        Formulering(element_id="a", bron_iri=b.bron_iri, start=s1, eind=s1 + len(woord), tekst=woord, jas_klasse=klassen[0]),
        Formulering(element_id="b", bron_iri=b.bron_iri, start=s2, eind=s2 + len(woord), tekst=woord, jas_klasse=klassen[1])))
    t = {f.element_id: Taalanalyse(element_id=f.element_id, kern=woord, term=woord, **taal) for f in m.formuleringen}
    return m, t


def test_dezelfde_term_in_een_andere_klasse_wordt_een_vraag_geen_groep():
    # Termijnen, 15 dec 2026: "termijn" werd één groep van passages uit vijf klassen.
    m, t = _twee_in_een_lid("De termijn vervalt. Over de termijn is rente verschuldigd.", "termijn",
                            ("Rechtsobject", "Tijdsaanduiding"))
    sig = signalen.zelfde_term(m, t)
    assert [s.bewijs.code for s in sig] == ["ZELFDE_TERM", "ZELFDE_BEPALING", "ANDERE_KLASSE"]
    assert sig[-1].bewijs.detail == "begrip.term.zelfde_bepaling"
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.POSSIBLE_LINK and besluit.regel == "Z-STERK-MET-TWIJFEL"


def test_dezelfde_term_in_dezelfde_klasse_blijft_een_groep():
    m, t = _twee_in_een_lid("De termijn vervalt. Over de termijn is rente verschuldigd.", "termijn",
                            ("Rechtsobject", "Rechtsobject"))
    sig = signalen.zelfde_term(m, t)
    assert "ANDERE_KLASSE" not in [s.bewijs.code for s in sig]
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.LINK


def _verwijzing(klasse_doel: str, zin_bron: bool = False, zin_doel: bool = False):
    regeling = "urn:bwb:BWBR0004770"
    doel = Bron(bron_iri=f"{regeling}:artikel:9:lid:1", tekst="De termijn is zes weken.", bron_hash="1")
    tekst = "De termijn, bedoeld in artikel 9, eerste lid, wordt verlengd."
    bron = Bron(bron_iri=f"{regeling}:artikel:24:lid:2", tekst=tekst, bron_hash="2")
    eind = tekst.index(",")
    m = Manifest(bronnen=(doel, bron), formuleringen=(
        Formulering(element_id="doel", bron_iri=doel.bron_iri, start=3, eind=10, tekst="termijn", jas_klasse=klasse_doel),
        Formulering(element_id="bron", bron_iri=bron.bron_iri, start=3, eind=eind, tekst="termijn",
                    jas_klasse="Tijdsaanduiding")))
    t = {"doel": Taalanalyse(element_id="doel", kern="termijn", term="termijn", zin=zin_doel),
         "bron": Taalanalyse(element_id="bron", kern="termijn", term="termijn", zin=zin_bron)}
    return m, t


def test_bedoeld_in_naar_een_andere_klasse_wordt_een_vraag():
    m, t = _verwijzing("Rechtsobject")
    sig = signalen.uit_verwijzingen(m, t)
    codes = [s.bewijs.code for s in sig]
    assert codes[:2] == ["BEDOELD_IN", "ANDERE_KLASSE"], codes
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.POSSIBLE_LINK


def test_bedoeld_in_naar_dezelfde_klasse_blijft_sterk():
    m, t = _verwijzing("Tijdsaanduiding")
    sig = signalen.uit_verwijzingen(m, t)
    assert [s.bewijs.code for s in sig] == ["BEDOELD_IN"]
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.LINK


@pytest.mark.parametrize("kern, term_bron, term_doel, wijst_aan", [
    ("termijn", "termijn", "maandelijkse termijn", True),                       # kaal: elke termijn in het doel
    ("aanslag", "voorlopige aanslag", "voorlopige aanslag", True),              # dezelfde term
    ("aanslag", "voorlopige aanslag", "voorlopige conserverende aanslag", False),  # andere samenstelling (Termijnen)
])
def test_bedoeld_in_met_een_eigen_bepaling_wijst_alleen_dezelfde_term_aan(kern, term_bron, term_doel, wijst_aan):
    m, _ = _verwijzing("Tijdsaanduiding")
    t = {"doel": Taalanalyse(element_id="doel", kern=kern, term=term_doel),
         "bron": Taalanalyse(element_id="bron", kern=kern, term=term_bron)}
    codes = [s.bewijs.code for s in signalen.uit_verwijzingen(m, t)]
    assert ("BEDOELD_IN" in codes) is wijst_aan, codes


@pytest.mark.parametrize("zin_bron, zin_doel", [(True, False), (False, True)])
def test_een_zinsvorm_doet_niet_mee_bij_bedoeld_in(zin_bron, zin_doel):
    # Termijnen, 15 dec 2026: drie hele zinnen werden via een "bedoeld in" erin het begrip "afwijking".
    m, t = _verwijzing("Tijdsaanduiding", zin_bron=zin_bron, zin_doel=zin_doel)
    assert signalen.uit_verwijzingen(m, t) == []


def test_alleen_een_gelijk_woord_in_een_andere_klasse_blijft_twee_begrippen():
    # Termijnen, 15 dec 2026: na het splitsen van de gemengde groepen kwamen er 37 vragen bij met alleen het
    # gelijke woord in twee klassen ("zoveel gelijke termijnen" tegen elke andere "termijn").
    b1 = Bron(bron_iri="urn:bwb:BWBR0004770:artikel:9:lid:7", tekst="De termijn vervalt.", bron_hash="1")
    b2 = Bron(bron_iri="urn:bwb:BWBR0004770:artikel:24:lid:1", tekst="De termijn loopt.", bron_hash="2")
    m = Manifest(bronnen=(b1, b2), formuleringen=(
        Formulering(element_id="a", bron_iri=b1.bron_iri, start=3, eind=10, tekst="termijn", jas_klasse="Rechtsobject"),
        Formulering(element_id="b", bron_iri=b2.bron_iri, start=3, eind=10, tekst="termijn",
                    jas_klasse="Tijdsaanduiding")))
    sig = signalen.zelfde_term(m, _taal(m, "termijn"))
    assert [s.bewijs.code for s in sig] == ["ZELFDE_TERM", "ANDERE_KLASSE"]
    assert sig[-1].bewijs.detail == "begrip.term.gelijk"
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.NON_LINK and besluit.regel == "Z-KLASSE-ANDERS"


def test_een_terugverwijzing_naar_een_andere_klasse_wordt_een_vraag():
    tekst = "Een termijn loopt. Het tijdstip waarop de desbetreffende termijn vervalt."
    b = Bron(bron_iri="urn:bwb:BWBR0004770:artikel:24:lid:1", tekst=tekst, bron_hash="h")
    s1, s2 = tekst.index("Een termijn"), tekst.index("de desbetreffende termijn")
    m = Manifest(bronnen=(b,), formuleringen=(
        Formulering(element_id="a", bron_iri=b.bron_iri, start=s1, eind=s1 + 11, tekst="Een termijn",
                    jas_klasse="Rechtsobject"),
        Formulering(element_id="b", bron_iri=b.bron_iri, start=s2, eind=s2 + 25, tekst="de desbetreffende termijn",
                    jas_klasse="Tijdsaanduiding")))
    t = {"a": Taalanalyse(element_id="a", kern="termijn", term="termijn"),
         "b": Taalanalyse(element_id="b", kern="termijn", term="termijn", aanwijzend=True,
                          antecedent_start=s1, antecedent_eind=s1 + 11)}
    sig = signalen.uit_verwijzingen(m, t)
    assert [s.bewijs.code for s in sig] == ["AANWIJZEND", "ANDERE_KLASSE"]
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.POSSIBLE_LINK


# --- Termijnen, 15 dec 2026: dezelfde term en klasse in twee bepalingen is in beginsel één begrip -------------------

def _twee_bepalingen(klasse_b: str = "Rechtsobject", tekst_b: str = "Een voorlopige aanslag wordt opgelegd.",
                     **taal_b) -> tuple[Manifest, dict[str, Taalanalyse]]:
    t1, t2 = "Een voorlopige aanslag vervalt.", tekst_b
    b1 = Bron(bron_iri="urn:bwb:BWBR0002320:artikel:13:lid:1", tekst=t1, bron_hash="1")
    b2 = Bron(bron_iri="urn:bwb:BWBR0004770:artikel:24:lid:8", tekst=t2, bron_hash="2")
    m = Manifest(bronnen=(b1, b2), formuleringen=(
        Formulering(element_id="a", bron_iri=b1.bron_iri, start=0, eind=21, tekst=t1[:21], jas_klasse="Rechtsobject"),
        Formulering(element_id="b", bron_iri=b2.bron_iri, start=0, eind=21, tekst=t2[:21], jas_klasse=klasse_b)))
    term = "voorlopige aanslag"
    return m, {"a": Taalanalyse(element_id="a", kern="aanslag", term=term),
               "b": Taalanalyse(element_id="b", kern="aanslag", term=term, **taal_b)}


def test_zelfde_term_en_klasse_in_twee_bepalingen_wordt_een_gele_link():
    m, t = _twee_bepalingen()
    sig = signalen.zelfde_term(m, t)
    assert [s.bewijs.code for s in sig] == ["ZELFDE_TERM", "ZELFDE_KLASSE"]
    [besluit] = beslis_alle(_kandidaten(sig)).values()
    assert besluit.besluit is Besluit.LINK


@pytest.mark.parametrize("kwargs", [
    {"klasse_b": "Tijdsaanduiding"},                                                   # andere klasse
    {"zinsbeperkt": True},                                                             # "de … gestelde termijnen"
    {"gedegradeerd": True},                                                            # zonder parse geen aanname
    {"tekst_b": "Een voorlopige aanslag wordt verminderd met de aftrek."},             # berekening: homoniem
])
def test_zonder_grond_voor_de_aanname_blijft_het_een_vraag_of_apart(kwargs):
    m, t = _twee_bepalingen(**kwargs)
    assert "ZELFDE_KLASSE" not in [s.bewijs.code for s in signalen.zelfde_term(m, t)]


def test_een_bovengrens_houdt_de_aanname_niet_tegen():
    # Awr 13 lid 1: "een voorlopige aanslag opleggen tot ten hoogste het bedrag …" begrenst het bedrag, maar maakt
    # geen ander begrip (besluit jurist, Termijnen 15 dec 2026).
    m, t = _twee_bepalingen(tekst_b="Een voorlopige aanslag wordt opgelegd tot ten hoogste het bedrag van de schuld.")
    assert "ZELFDE_KLASSE" in [s.bewijs.code for s in signalen.zelfde_term(m, t)]


def test_een_andere_aanvulling_is_een_vraag():
    m, t = _twee_bepalingen()
    t = {k: v.model_copy(update={"aanvulling": a}) for (k, v), a in zip(t.items(), ("maand", "eerste maand"), strict=True)}
    codes = [s.bewijs.code for s in signalen.zelfde_term(m, t)]
    assert "ANDERE_AANVULLING" in codes and "ZELFDE_KLASSE" not in codes
    [besluit] = beslis_alle(_kandidaten(signalen.zelfde_term(m, t))).values()
    assert besluit.besluit is Besluit.POSSIBLE_LINK
