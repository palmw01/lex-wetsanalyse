"""Een stap die al klaarstond, niet uitstellen (hermeting spoor X, BK-05; `agent/uitstel.py`)."""
from __future__ import annotations

import asyncio
import json

from agent import uitstel
from agent.agent import answer_stream
from tests.fakes import FakeGraph, FakeLLM, make_settings, response, text_block, tool_block

LEIDRAAD_ONDERDEEL = "urn:bwb:BWBR0024096:id:x25.1:o:a"
LEZEN = {"tool": "get_bepaling", "args": {"bwb_id": "BWBR0024096", "nummer": "25.1"}}
OMGEVING = ("omgeving", json.dumps({"status": "ok", "volledig": True, "aantal": 1, "resultaten": [
    {"soort": "beleidsregels", "telling": 1, "eerste": [{"id": LEIDRAAD_ONDERDEEL, "label": "Onderdeel a.",
                                                         "regeling": "Leidraad Invordering 2008", "lezen": LEZEN}]}]}))
ANKER_BELEID = {"id": LEIDRAAD_ONDERDEEL, "label": "Leidraad Invordering 2008, 25.1 (verwijst naar art. 25 Iw)",
                "soort": "beleidsregel", "toestand": "gepubliceerd beleid; lees met get_bepaling",
                "argumenten": {"bwb_id": "BWBR0024096", "nummer": "25.1"}}
UITSTEL = "Hoe de Belastingdienst dit toepast, staat in de Leidraad, die als beleidsregel apart kan worden opgezocht."


def test_een_uitgestelde_stap_met_een_klaarstaande_leesaanroep_is_een_bewering():
    [b] = uitstel.uitgesteld(UITSTEL, None, [OMGEVING])
    assert b == f"{uitstel.UITGESTELD}Leidraad Invordering 2008, Onderdeel a. met get_bepaling(bwb_id=BWBR0024096, nummer=25.1)"
    # Uit het ANKER-blok net zo, en één keer als beide hem dragen.
    assert len(uitstel.uitgesteld(UITSTEL, [ANKER_BELEID], [OMGEVING])) == 1
    assert uitstel.uitgesteld(UITSTEL, [ANKER_BELEID], [])[0].endswith("get_bepaling(bwb_id=BWBR0024096, nummer=25.1)")


def test_geen_bewering_als_het_gelezen_is_niets_klaarstond_of_niets_wordt_uitgesteld():
    gelezen = ("get_bepaling", json.dumps({"status": "ok", "bepaling": {"nummer": "25.1", "bwb_id": "BWBR0024096"}}))
    assert uitstel.uitgesteld(UITSTEL, None, [OMGEVING, gelezen]) == []
    assert uitstel.uitgesteld(UITSTEL, None, []) == [], "zonder leesaanroep is er niets om te lezen"
    assert uitstel.uitgesteld("De Leidraad 25.1 werkt het uitstel uit.", None, [OMGEVING]) == []
    # Een uitstellende zin over iets anders dan de klaarstaande bron.
    assert uitstel.uitgesteld("De Kamerstukken kun je zelf opzoeken.", None, [OMGEVING]) == []


def test_de_opdracht_noemt_de_aanroep():
    tekst = uitstel.opdracht(uitstel.uitgesteld(UITSTEL, None, [OMGEVING]))
    assert "get_bepaling(bwb_id=BWBR0024096, nummer=25.1)" in tekst and "Schrijf niet dat het apart" in tekst


def _graaf(query: str) -> str:
    if "SELECT ?node ?label ?jci ?status" in query:
        return '?node\t?label\n<urn:bwb:BWBR0004770:artikel:25>\t"Artikel 25"\n'
    if "FILTER(BOUND(?rs) &&" in query:
        return ('?bron\t?bronLabel\t?citeertitel\t?bepalingNummer\t?bepalingSoort\n'
                f'<{LEIDRAAD_ONDERDEEL}>\t"Onderdeel a."\t"Leidraad Invordering 2008"\t"25.1"\t"Divisie"\n')
    return "?x\n"


def test_een_beurt_die_uitstelt_krijgt_een_correctieronde_met_de_aanroep():
    """Door de echte graaf van Lex: de omgeving geeft de Leidraad met haar leesaanroep, het antwoord stelt haar uit, de
    correctieronde noemt de aanroep."""
    llm = FakeLLM([
        response([tool_block("t1", "omgeving", {"bwb_id": "BWBR0004770", "artikel": "25", "soorten": ["beleidsregels"]})],
                 "tool_use"),
        response([text_block(UITSTEL)], "end_turn"),
        response([text_block("Artikel 25 regelt uitstel; de Leidraad werkt dat uit.")], "end_turn"),
    ])
    settings = make_settings(enable_planning=True, grounding_correct=True)

    async def alles():
        return [e async for e in answer_stream("Hoe past de Belastingdienst artikel 25 van de Invorderingswet 1990 toe?",
                                               settings=settings, llm=llm, graph=FakeGraph(results=_graaf))]

    asyncio.run(alles())
    assert len(llm.calls) == 3, "één correctieronde"
    laatste = json.dumps(llm.calls[2]["messages"][-1], ensure_ascii=False)
    assert "de leesaanroep stond al klaar" in laatste and "get_bepaling(bwb_id=BWBR0024096, nummer=25.1)" in laatste


# -- Review dec 2026, GK5 en GK6 ------------------------------------------------------------------------------------------

KAMERSTUK = ("omgeving", json.dumps({"status": "ok", "resultaten": [
    {"soort": "kamerstukken", "telling": 1, "eerste": [{"id": "kst-35496-3", "label": "Memorie van toelichting",
                                                       "regeling": "", "lezen": {"tool": "lees_kamerstuk",
                                                                                 "args": {"id": "kst-35496-3"}}}]}]}))


def test_een_zin_over_beleid_raakt_alleen_een_bron_uit_het_beleid():
    zin = "Het beleid hierover kun je apart opzoeken."
    assert uitstel.uitgesteld(zin, None, [KAMERSTUK]) == [], "een Kamerstuk is geen beleid"
    [b] = uitstel.uitgesteld(zin, [ANKER_BELEID], [KAMERSTUK])
    assert "get_bepaling(bwb_id=BWBR0024096, nummer=25.1)" in b


def test_een_bron_zonder_regeling_of_nummer_is_niet_vanzelf_gelezen():
    zonder = uitstel.Klaar("", "Memorie van toelichting", "lees_kamerstuk", (("id", "kst-35496-3"),))
    iets_gelezen = ("get_artikel", json.dumps({"status": "ok", "tekst": "", "lid": ""}))
    assert not uitstel._gelezen(zonder, [iets_gelezen])
