"""De ankerstap (plan kennis-retrieval, X2a; `agent/anker.py`).

Vóór de eerste modelronde van de centrale agent herkent de code wat de vraag letterlijk noemt en zet het als korte regel
in de beurtcontext, met id, label en toestand. Zonder vlag of zonder anker is het verzoek byte-gelijk; het voorvoegsel
(systeem en tools) is dat altijd.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from agent import anker, overzicht
from agent.agent import answer_stream
from agent.models import ChatRequest
from tests.fakes import FakeGraph, FakeLLM, make_settings, response, text_block

IW, AWR, PW = "BWBR0004770", "BWBR0002320", "BWBR0015703"
REGELINGEN = [
    {"bwb_id": IW, "soort": "wet", "citeertitel": "Invorderingswet 1990",
     "namen": ["Invorderingswet 1990", "Invorderingswet", "IW 1990", "Iw 1990", "IW", "Iw"]},
    {"bwb_id": AWR, "soort": "wet", "citeertitel": "Algemene wet inzake rijksbelastingen",
     "namen": ["Algemene wet inzake rijksbelastingen", "AWR"]},
]
#: De knopen die de nepgraaf kent, met hun status.
KNOPEN = {f"urn:bwb:{IW}:artikel:25": "", f"urn:bwb:{IW}:artikel:25:lid:3": "", f"urn:bwb:{AWR}:artikel:67a": "",
          f"urn:bwb:{IW}:artikel:12": "vervallen"}
BEGRIPPEN = [("urn:wa:begrip:1", "uitstel van betaling", "uitstel van betaling", "geaccordeerd"),
             ("urn:wa:begrip:1", "uitstel van betaling", "uitstel", "geaccordeerd"),
             ("urn:wa:begrip:2", "belastingschuldige", "belastingschuldige", "vervangen")]


def _tsv(kop: list[str], rijen: list[list[str]]) -> str:
    return "\n".join(["\t".join(f"?{k}" for k in kop)] + ["\t".join(r) for r in rijen])


#: De bepalingen van een regeling bij een omschrijving (`queries.bepalingen_in_regeling`): per BWB-id de rijen, en welke
#: woorden de query moet dragen; met alle woorden (AND) één rij, met één woord (OR) de rest.
KANDIDATEN = {IW: [("25", "", "20"), ("26", "", "7")], AWR: [("67r", "Bestuurlijke boete", "8"), ("67f", "", "4")]}


def _kandidaten(query: str) -> str:
    bwb = IW if f":{IW}:" in query else AWR
    rijen = KANDIDATEN[bwb] if " OR (" in query or " AND " not in query else KANDIDATEN[bwb][:1]
    return _tsv(["bepaling", "gewicht", "treffers", "nummer", "titel"],
                [[f"<urn:bwb:{bwb}:artikel:{n}>", "1.0", f'"{t}"', f'"{n}"', f'"{ti}"' if ti else ""] for n, ti, t in rijen])


def _graaf(query: str) -> str:
    if "SUM(?score)" in query:
        return _kandidaten(query)
    if "VALUES ?n" in query:
        return _tsv(["n", "status"], [[f"<{n}>", f'"{s}"' if s else ""] for n, s in KNOPEN.items() if f"<{n}>" in query])
    if "skos:Concept" in query:
        return _tsv(["c", "naam", "term", "status"], [[f"<{c}>", f'"{n}"', f'"{t}"', f'"{s}"'] for c, n, t, s in BEGRIPPEN])
    return ""


@pytest.fixture(autouse=True)
def regelingen(monkeypatch):
    monkeypatch.setattr(overzicht, "_REGELINGEN_CACHE", [dict(r) for r in REGELINGEN])
    anker.reset_cache()


def test_een_genoemd_artikel_met_lid_is_het_anker_met_label_en_toestand():
    [a] = anker.herken("Wat regelt artikel 25, derde lid, van de Invorderingswet 1990?", FakeGraph(results=_graaf))
    assert a == anker.Anker(f"urn:bwb:{IW}:artikel:25:lid:3", "art. 25 lid 3 Invorderingswet 1990", "bepaling",
                            "in de kennisgraaf", {"bwb_id": IW, "artikel": "25", "lid": "3"})


def test_een_afkorting_en_meer_artikelen():
    ankers = anker.herken("Hoe verhoudt art. 25 IW zich tot artikel 67a AWR?", FakeGraph(results=_graaf))
    assert [a.id for a in ankers] == [f"urn:bwb:{IW}:artikel:25", f"urn:bwb:{AWR}:artikel:67a"]


def test_vervallen_en_niet_in_de_regeling_worden_gemeld_niet_weggelaten():
    vervallen, weg = anker.herken("Wat zeggen artikel 12 en artikel 99 van de Invorderingswet 1990?",
                                  FakeGraph(results=_graaf))
    assert vervallen.toestand.startswith("vervallen")
    assert weg.id == f"urn:bwb:{IW}:artikel:99" and "niet in de regeling" in weg.toestand


def test_een_regeling_als_geheel_alleen_zonder_bepaling_eruit():
    [a] = anker.herken("Wat is de opbouw van de Invorderingswet 1990?", FakeGraph(results=_graaf))
    assert (a.id, a.soort, a.label) == (f"urn:bwb:{IW}", "regeling", "Invorderingswet 1990")
    ankers = anker.herken("Wat zegt artikel 25 van de Invorderingswet 1990 over de Invorderingswet 1990?",
                          FakeGraph(results=_graaf))
    assert [a.soort for a in ankers] == ["bepaling"]


def test_een_kaal_artikel_is_geen_anker():
    assert anker.herken("Wat zegt artikel 25 over uitstel?", FakeGraph(results=_graaf)) == []


def test_een_regeling_buiten_de_graaf_neemt_wat_buiten_graaf_al_opzocht():
    buiten = [SimpleNamespace(naam="Participatiewet", titel="Participatiewet", bwb_id=PW)]
    [a] = anker.herken("Wat zegt artikel 31 van de Participatiewet?", FakeGraph(results=_graaf), buiten=buiten,
                       live_aan=True)
    assert a.id == f"urn:bwb:{PW}:artikel:31" and a.label == "art. 31 Participatiewet"
    assert a.toestand.startswith("niet in de kennisgraaf") and "overheid.nl" in a.toestand
    [zonder] = anker.herken("Wat zegt artikel 31 van de Participatiewet?", FakeGraph(results=_graaf), buiten=buiten)
    assert zonder.toestand == "niet in de kennisgraaf"


def test_stukken_bij_hun_id_met_de_stand_van_hun_bron():
    ankers = anker.herken("Wat zegt ECLI:NL:HR:2020:1234 over KG:013:2026:4?", FakeGraph(results=_graaf),
                          bronstand={"rechtspraak": {"aan": True}})
    assert [(a.id, a.soort) for a in ankers] == [("ECLI:NL:HR:2020:1234", "uitspraak"), ("kg:013:2026:4", "standpunt")]
    assert ankers[0].toestand == "nog niet gelezen" and "staat in deze beurt niet aan" in ankers[1].toestand


def test_een_begrip_uit_het_werkgebied_en_een_vervangen_begrip_alleen_zonder_ander():
    graaf = FakeGraph(results=_graaf)
    [a] = anker.herken("Wanneer krijgt de belastingschuldige uitstel van betaling?", graaf, werkgebied_id="wg-1")
    assert (a.id, a.label, a.soort) == ("urn:wa:begrip:1", "begrip 'uitstel van betaling'", "begrip")
    assert "geaccordeerd" in a.toestand
    assert '"wg-1"' in graaf.queries[-1]
    [b] = anker.herken("Wie is de belastingschuldige?", FakeGraph(results=_graaf), werkgebied_id="wg-1")
    assert b.id == "urn:wa:begrip:2" and "vervangen" in b.toestand
    assert anker.herken("Wanneer krijgt men uitstel?", FakeGraph(results=_graaf)) == [], "zonder werkgebied geen begrip"


def test_een_bijlage_bij_titel_of_bestandsnaam():
    doc = "11111111-1111-4111-8111-111111111111"
    bijlagen = [{"id": doc, "titel": "Werkinstructie uitstel", "bestandsnaam": "wi-uitstel.pdf", "status": "klaar"},
                {"id": "x", "titel": "nota", "status": "klaar"}]
    [a] = anker.herken("Klopt de werkinstructie uitstel met de wet?", FakeGraph(results=_graaf),
                       bijlagen_van_beurt=bijlagen)
    assert (a.id, a.soort, a.toestand) == (f"doc:{doc}", "bijlage", "te lezen")
    [b] = anker.bijlagen("Lees wi-uitstel eens", [{**bijlagen[0], "status": "verwerken"}])
    assert "nog niet te lezen" in b.toestand


def test_een_storing_kost_alleen_dat_deel(monkeypatch):
    def kapot(query: str) -> str:
        raise ConnectionError("graaf weg")

    ankers = anker.herken("Wat zegt artikel 25 Iw over ECLI:NL:HR:2020:1234?", FakeGraph(results=kapot),
                          bronstand={"rechtspraak": {"aan": True}}, werkgebied_id="wg-1")
    assert [a.soort for a in ankers] == ["uitspraak"]


def test_hoogstens_max_ankers():
    vraag = " en ".join(f"artikel {n} van de Invorderingswet 1990" for n in range(1, 12))
    assert len(anker.herken(vraag, FakeGraph(results=_graaf))) == anker.MAX_ANKERS


def test_het_blok_en_leeg_zonder_anker():
    assert anker.blok([]) == anker.blok(None) == ""
    tekst = anker.blok(anker.als_state([anker.Anker("urn:bwb:X", "art. 1 X", "bepaling", "in de kennisgraaf")]))
    assert tekst.startswith(anker.KOP) and tekst.endswith("- urn:bwb:X · art. 1 X · in de kennisgraaf")


def test_de_vlag_van_het_verzoek_gaat_voor_de_straat():
    assert ChatRequest(question="x").ankerstap == "straat"
    with pytest.raises(ValueError):
        ChatRequest(question="x", ankerstap="soms")
    aan, uit = make_settings(ankerstap=True), make_settings()
    assert anker.aan(aan, {}) and not anker.aan(uit, {})
    assert anker.aan(uit, {"ankerstap": "aan"}) and not anker.aan(aan, {"ankerstap": "uit"})
    assert make_settings().ankerstap is False


# --- door de hele graaf ------------------------------------------------------------------------------------------------

VRAAG = "Welke beleidsregels werken artikel 25 van de Invorderingswet 1990 uit?"


def _beurt(**kw):
    llm = FakeLLM([response([text_block("Antwoord.")], "end_turn")])

    async def _collect():
        return [e async for e in answer_stream(VRAAG, settings=kw.pop("settings", make_settings()), llm=llm,
                                               graph=FakeGraph(results=_graaf), **kw)]
    asyncio.run(_collect())
    return llm


def test_met_de_vlag_staat_het_anker_in_de_beurtcontext_en_blijft_het_voorvoegsel_gelijk():
    zonder, met = _beurt(), _beurt(ankerstap="aan")
    assert anker.KOP.strip() not in zonder.prompts[0]
    assert anker.KOP.strip() in met.prompts[0]
    assert (f"- urn:bwb:{IW}:artikel:25 · art. 25 Invorderingswet 1990 · in de kennisgraaf · argumenten: bwb_id={IW}, "
            "artikel=25") in met.prompts[0]
    # Het voorvoegsel (systeem en tools) is byte-gelijk; alleen de vraag van de beurt draagt het anker.
    assert met.calls[0]["system"] == zonder.calls[0]["system"]
    assert met.calls[0]["tools"] == zonder.calls[0]["tools"]
    assert met.calls[0]["messages"] != zonder.calls[0]["messages"]


def test_de_straatvlag_zet_hem_aan_en_de_meetvlag_weer_uit():
    straat = make_settings(ankerstap=True)
    assert anker.KOP.strip() in _beurt(settings=straat).prompts[0]
    uit = _beurt(settings=make_settings(ankerstap=True), ankerstap="uit")
    assert uit.calls[0]["messages"] == _beurt().calls[0]["messages"], "uit is byte-gelijk aan zonder deze code"


# --- kandidaten bij een omschreven bepaling ---------------------------------------------------------------------------

def test_een_omschreven_artikel_in_een_genoemde_regeling_geeft_kandidaten_naast_het_anker():
    graaf = FakeGraph(results=_graaf)
    ankers = anker.herken("Welk besluit berust op het artikel over uitstel van betaling in de Invorderingswet 1990?", graaf)
    assert [(a.id, a.soort) for a in ankers] == [(f"urn:bwb:{IW}", "regeling"), (f"urn:bwb:{IW}:artikel:25", "kandidaat"),
                                                 (f"urn:bwb:{IW}:artikel:26", "kandidaat")]
    assert ankers[1].label == "art. 25 Invorderingswet 1990"
    assert "kandidaat voor 'uitstel van betaling'" in ankers[1].toestand
    zoek = [q for q in graaf.queries if "SUM(?score)" in q]
    assert "uitstel" in zoek[0] and "betal" in zoek[0] and f"urn:bwb:{IW}:" in zoek[0]
    assert len(zoek) == 2, "met alle woorden één rij: aangevuld met één woord"
    tekst = anker.blok(anker.als_state(ankers))
    assert tekst.startswith(anker.KOP) and anker.KANDIDATEN_KOP in tekst
    assert tekst.index(f"- urn:bwb:{IW} ·") < tekst.index(anker.KANDIDATEN_KOP) < tekst.index(":artikel:25 ·")


def test_een_afkorting_op_de_vaste_plek_na_de_omschrijving_en_het_opschrift_in_het_label():
    ankers = anker.herken("Welk boetebesluit hoort bij het boeteartikel in de AWR?", FakeGraph(results=_graaf))
    assert [a.id for a in ankers] == [f"urn:bwb:{AWR}:artikel:67r", f"urn:bwb:{AWR}:artikel:67f"]
    assert ankers[0].label == "art. 67r Algemene wet inzake rijksbelastingen (Bestuurlijke boete)"
    assert "kandidaat voor 'boete'" in ankers[0].toestand
    lang = anker._kandidaat({"bepaling": "urn:bwb:X:artikel:20", "nummer": "20", "titel": "woord " * 30}, "Wet", "x")
    assert lang.label.endswith("woord …)") and len(lang.label) < 120


@pytest.mark.parametrize("vraag", [
    "Wat zegt artikel 25 van de Invorderingswet 1990 over het artikel over uitstel?",  # een genoemd artikel gaat voor
    "Wat regelt de AWR over boetes?",  # een kale afkorting is geen regeling
    "Welke standpunten noemen het artikel over uitstel van betaling?",  # geen regeling
    "Wat is de opbouw van de Invorderingswet 1990?",  # geen omschreven bepaling
])
def test_geen_kandidaten_zonder_omschrijving_in_een_regeling(vraag):
    graaf = FakeGraph(results=_graaf)
    assert all(a.soort != "kandidaat" for a in anker.herken(vraag, graaf))
    assert not any("SUM(?score)" in q for q in graaf.queries)


def test_de_omschrijving_loopt_tot_de_regeling():
    for vraag, verwacht in (("Welke wetten verwijzen naar het artikel over herziening in de Awir?", "herziening"),
                            ("Welk beleid hoort bij het verzuim- en vergrijpboeteartikel in de AWR?",
                             "verzuim- en vergrijpboete"),
                            ("Hoe past men de bepaling inzake uitstel van betaling uit de Invorderingswet 1990 toe?",
                             "uitstel van betaling")):
        m = list(anker._OMSCHRIJVING.finditer(vraag))[-1]
        naam = max(vraag.find(n) for n in ("Awir", "AWR", "Invorderingswet"))
        assert anker.omschrijving(m, naam) == verwacht


def test_een_storing_bij_de_kandidaten_kost_alleen_de_kandidaten():
    def half(query: str) -> str:
        if "SUM(?score)" in query:
            raise ConnectionError("graaf weg")
        return _graaf(query)

    ankers = anker.herken("Wat zegt het artikel over uitstel van betaling in de Invorderingswet 1990?",
                          FakeGraph(results=half))
    assert [a.soort for a in ankers] == ["regeling"]


def test_een_anker_draagt_de_argumenten_van_de_tools():
    """Eindmeting spoor X (BK-07, BK-10, BK-19): met alleen de IRI zocht Lex het BWB-id op met list_regelingen."""
    a = anker.Anker("urn:bwb:BWBR0002320:artikel:67f:lid:2", "art. 67f lid 2 AWR", "bepaling", "in de kennisgraaf",
                    {"bwb_id": "BWBR0002320", "artikel": "67f", "lid": "2"})
    assert a.regel().endswith(" · argumenten: bwb_id=BWBR0002320, artikel=67f, lid=2")
    # Een anker uit een oudere beurt (zonder argumenten) blijft leesbaar.
    oud = {k: v for k, v in anker.als_state([a])[0].items() if k != "argumenten"}
    assert anker.blok([oud]).endswith("- urn:bwb:BWBR0002320:artikel:67f:lid:2 · art. 67f lid 2 AWR · in de kennisgraaf")
    assert "het BWB-id hoef je niet op te zoeken" in anker.KOP


def test_de_argumenten_bij_een_regeling_en_een_lid():
    [regeling] = anker.herken("Wat regelt de Invorderingswet 1990?", FakeGraph(results=_graaf))
    assert regeling.soort == "regeling" and regeling.argumenten == {"bwb_id": IW}
    [artikel] = anker.herken("Wat zegt artikel 25 van de Invorderingswet 1990?", FakeGraph(results=_graaf))
    assert artikel.argumenten == {"bwb_id": IW, "artikel": "25"}


# --- het gepubliceerde beleid bij een geankerde bepaling (hermeting spoor X, BK-05) ------------------------------------

LEIDRAAD = "BWBR0024096"


def _graaf_met_beleid(query: str) -> str:
    if "FILTER(BOUND(?rs) &&" in query and f":{IW}:artikel:25" in query:
        kop = ["bron", "bronLabel", "citeertitel", "bepalingNummer", "bepalingSoort"]
        rij = lambda bron, nr: [f"<urn:bwb:{LEIDRAAD}:{bron}>", '"Onderdeel"', '"Leidraad Invordering 2008"', f'"{nr}"',  # noqa: E731
                                '"Divisie"']
        # Twee onderdelen van divisie 25.1 en één van 25.2: twee bepalingen van beleid.
        return _tsv(kop, [rij("id:x25.1:o:a", "25.1"), rij("id:x25.1:o:b", "25.1"), rij("id:x25.2:o:a", "25.2")])
    return _graaf(query)


def test_bij_een_geankerde_bepaling_staat_het_beleid_met_de_leesaanroep():
    ankers = anker.herken("Hoe past de Belastingdienst artikel 25 van de Invorderingswet 1990 toe?",
                          FakeGraph(results=_graaf_met_beleid))
    beleid = [a for a in ankers if a.soort == "beleidsregel"]
    assert [a.argumenten for a in beleid] == [{"bwb_id": LEIDRAAD, "nummer": "25.1"}, {"bwb_id": LEIDRAAD, "nummer": "25.2"}]
    assert beleid[0].label == "Leidraad Invordering 2008, 25.1 (verwijst naar art. 25 Invorderingswet 1990)"
    assert beleid[0].toestand == "gepubliceerd beleid; lees met get_bepaling"
    blok = anker.blok(anker.als_state(ankers))
    assert anker.BELEID_KOP in blok and "argumenten: bwb_id=BWBR0024096, nummer=25.1" in blok
    assert blok.index(anker.KOP) < blok.index(anker.BELEID_KOP)


def test_geen_beleid_zonder_bepaling_of_buiten_de_graaf_en_een_storing_kost_alleen_het_beleid():
    assert not [a for a in anker.herken("Wat is de opbouw van de Invorderingswet 1990?", FakeGraph(results=_graaf_met_beleid))
                if a.soort == "beleidsregel"]
    assert not [a for a in anker.herken("Wat zegt artikel 12 van de Invorderingswet 1990?",
                                        FakeGraph(results=_graaf_met_beleid)) if a.soort == "beleidsregel"]

    def kapot(query: str) -> str:
        if "FILTER(BOUND(?rs) &&" in query:
            raise RuntimeError("graaf weg")
        return _graaf(query)
    [a] = anker.herken("Wat regelt artikel 25 van de Invorderingswet 1990?", FakeGraph(results=kapot))
    assert a.soort == "bepaling"


# ── review dec 2026 ────────────────────────────────────────────────────────────────────────────────────────────────────

def test_de_begrippenquery_filtert_op_de_vraag_en_heeft_een_volgorde():
    """GT11: `LIMIT` zonder volgorde en zonder filter las een willekeurige deelverzameling van een groot werkgebied."""
    graaf = FakeGraph(results=_graaf)
    anker.herken('Wat is "uitstel" van betaling?', graaf, werkgebied_id="wg-1")
    [q] = [q for q in graaf.queries if "skos:Concept" in q]
    assert 'CONTAINS(LCASE("Wat is \\"uitstel\\" van betaling?"), LCASE(STR(?term)))' in q
    assert "ORDER BY ?c ?term LIMIT" in q


def test_een_bepaling_met_een_id_iri_haalt_de_regeling_weg(monkeypatch):
    """GT13: de regeling bleef naast een bepaling met een wet-lokale `:id:`-IRI staan (split op ':artikel:')."""
    bijlage = anker.Anker(f"urn:bwb:{IW}:id:bijlage-1", "Bijlage 1", "bepaling", "")
    regeling = anker.Anker(f"urn:bwb:{IW}", "Invorderingswet 1990", "regeling", "")
    monkeypatch.setattr(anker, "bepalingen", lambda *a, **k: [bijlage, regeling])
    monkeypatch.setattr(anker, "kandidaten", lambda *a, **k: [])
    monkeypatch.setattr(anker, "beleid", lambda *a, **k: [])
    assert [a.id for a in anker.herken("Wat zegt bijlage 1 Iw?", FakeGraph(results=_graaf))] == [bijlage.id]
