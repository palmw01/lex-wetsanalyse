"""Lex leest begrippen (spoor D, fase F4): herkenning, `search_begrippen`/`get_begrip`, de leesroute en de
kaartacties vanuit het gesprek."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest
from rdflib import Dataset

from agent import tools
from agent.agent import answer_stream
from agent.kaart_beurt import begrip_artefact, kaartactie_uit, kies, termen_uit
from agent.nodes.begrippen_lezen import zoekfilters, zoekterm_uit
from agent.provenance import collect_sources
from agent.tools.begrip_tools import (
    MAX_KANDIDATEN, Q_REGISTER, STATUSSEN, _woorden, alleen_begrippen_gezocht, begrens_begrippen_antwoord, dispatch_begrip,
    is_begrip_leesvraag,
    q_begrippen,
)
from agent.wetsanalyse_api import WetsanalyseApiFout
from fakes import FakeGraph, FakeLLM, agent_ctx, make_settings, response, text_block

API = Path(__file__).resolve().parents[4] / "api" / "app"
WG, WG2 = "wg-termijnen", "wg-invordering"


def run(gen):
    async def collect():
        return [e async for e in gen]
    return asyncio.run(collect())


def rij(id_, naam, wg=WG, status="concept", **extra):
    return {"id": id_, "naam": naam, "status": status, "werkgebied_id": wg,
            "werkgebied_naam": {WG: "Termijnen", WG2: "Invordering"}[wg], "alternatieve_termen": [],
            "definitie": "", "aantal_dragend": 1, "vervangen_door": None, **extra}


class Port:
    """Nep-api voor `BegripReadApi`: de stand in Postgres en de hashes die de api nu zou projecteren."""

    def __init__(self, rijen, hashes=None, werkgebied_id="", status="ok"):
        self.rijen, self.hashes, self.werkgebied_id, self.status = {r["id"]: r for r in rijen}, hashes or {}, werkgebied_id, status
        self.calls = []

    def verifieer(self, ids, werkgebieden):
        self.calls.append(("verifieer", ids, werkgebieden))
        if self.status != "ok":
            return {"status": self.status, "volledig": False, "reden": "begrippen_api_onbereikbaar"}
        return {"status": "ok", "begrippen": {i: self.rijen.get(i) for i in ids},
                "werkgebieden": {w: {"projectie_hash": self.hashes.get(w)} for w in werkgebieden}}

    def begrip(self, begrip_id):
        self.calls.append(("begrip", begrip_id))
        return {"status": "ok", "werkgebied": {"id": WG, "naam": "Termijnen"},
                "begrip": {"id": begrip_id, "status": "geaccordeerd", "revisie": 4,
                           "inhoud": {"naam": "Termijn", "definitie": "Een tijdvak.", "definitie_herkomst": "geformuleerd",
                                      "voorbeelden": [{"tekst": "zes weken", "oordeel": "wel"}]},
                           "koppelingen": [{"rol": "duiding", "beoordeling": "akkoord", "actualiteit": "actueel",
                                            "bewijs": {"tekst": "zes weken", "klasse": "Tijdsaanduiding",
                                                       "eigenaar_iri": "urn:bwb:BWBR0004770:artikel:9:lid:1",
                                                       "vindplaats": "Artikel 9 · Lid 1"}}]},
                "relaties": [{"type": "hierarchie", "van_naam": "Termijn", "naar_naam": "Betalingstermijn"}]}


def graaf(kandidaten, register):
    """FakeGraph die de kandidaatquery en het register beantwoordt, in TSV zoals de MCP."""
    def antwoord(q):
        if "projectieHash" in q and "Concept" not in q:
            return "?wid\t?hash\n" + "".join(f'"{w}"\t"{h}"\n' for w, h in register.items())
        return "?c\t?wid\n" + "".join(f'<urn:wa:begrip:{i}>\t"{w}"\n' for i, w in kandidaten)
    return FakeGraph(results=antwoord)


# --- herkenning ---------------------------------------------------------------------------------

@pytest.mark.parametrize("vraag", ["welke begrippen hebben we al geaccordeerd?", "toon de begrippen met status concept",
                                   "staat termijn als begrip in het werkgebied?", "welke begrippen kennen we?"])
def test_leesvraag_over_vastgelegde_begrippen(vraag):
    assert is_begrip_leesvraag(vraag)


@pytest.mark.parametrize("vraag", ["welke begrippen zitten in dit werkgebied?", "Stel begrippen voor",
                                   "wat betekent het begrip termijn?", "geef voorbeelden bij het begrip termijn",
                                   "wat zegt artikel 9 lid 1?"])
def test_geen_leesvraag(vraag):
    assert not is_begrip_leesvraag(vraag)


@pytest.mark.parametrize("vraag, verwacht", [
    ("zoek de brondefinitie van termijn", ("brondefinitie", ["termijn"])),
    ("Zoek de brondefinitie van het begrip “belastingschuldige”", ("brondefinitie", ["belastingschuldige"])),
    ("maak de definitie van termijn scherper", ("scherper", ["termijn"])),
    ("geef voorbeelden bij het begrip termijn?", ("voorbeelden", ["termijn"])),
    ("wat is het betekenisverschil tussen termijn en betalingstermijn?", ("betekenisverschil", ["termijn", "betalingstermijn"])),
    ("wat zegt artikel 9?", None),
    ("geef voorbeelden", None),
])
def test_kaartactie_uit(vraag, verwacht):
    assert kaartactie_uit(vraag) == verwacht


def test_de_term_bij_een_gegeven_taak():
    """De supervisor kiest de taak; code leest de term uit de vraag."""
    assert termen_uit("wat is het betekenisverschil met betalingstermijn?", "betekenisverschil") == ["betalingstermijn"]
    assert termen_uit("werk het begrip termijn volledig uit", "brondefinitie") == ["termijn"]
    assert termen_uit("werk het begrip volledig uit", "brondefinitie") == []
    assert termen_uit("zoek de brondefinitie van 'termijn'", "brondefinitie") == ["termijn"]


def test_zoekterm_en_status_uit_de_vraag():
    assert zoekterm_uit("staat het begrip termijn al in het werkgebied?") == "termijn"
    assert zoekterm_uit("staat termijn als begrip vastgelegd?") == "termijn"
    assert zoekterm_uit("welke begrippen zijn er over 'uitstel van betaling'?") == "uitstel van betaling"
    assert zoekterm_uit("welke begrippen hebben we?") == ""
    # Gevalideerd is de trede boven geaccordeerd: wie naar de geaccordeerde vraagt, krijgt die ook (plan-statussen).
    assert zoekfilters({"question": "welke begrippen zijn al geaccordeerd?"}) == \
        {"limit": 50, "status": ["geaccordeerd", "gevalideerd"]}
    assert zoekfilters({"question": "welke begrippen zijn nog te doen?"}) == {"limit": 50, "status": ["te_doen"]}
    assert zoekfilters({"question": "welke begrippen zijn nog niet geaccordeerd?"})["status"] == ["te_doen"]


# --- de query tegen de projectie -----------------------------------------------------------------

PROJECTIE = """
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix wa: <urn:wa-ns:> .
<urn:wa:graph:werkgebied:wg-termijnen> {
  <urn:wa:kader:wg-termijnen> a skos:ConceptScheme ; dct:title "Termijnen"@nl ; wa:werkgebiedId "wg-termijnen" ;
      wa:projectieHash "h1" .
  <urn:wa:begrip:b1> a skos:Concept ; skos:inScheme <urn:wa:kader:wg-termijnen> ; skos:prefLabel "Termijn"@nl ;
      skos:altLabel "Tijdvak"@nl ; skos:definition "Een periode waarbinnen betaald moet worden."@nl ; wa:status "geaccordeerd" .
  <urn:wa:begrip:b2> a skos:Concept ; skos:inScheme <urn:wa:kader:wg-termijnen> ; skos:prefLabel "Uitstel van betaling"@nl ;
      wa:status "concept" .
}
<urn:wa:graph:register:begrippen> {
  <urn:wa:kader:wg-termijnen> wa:werkgebiedId "wg-termijnen" ; wa:projectieHash "h1" ; wa:inGraaf <urn:wa:graph:werkgebied:wg-termijnen> .
}
<urn:jas:graph:v2:laag1> { <urn:wa:begrip:vals> a <http://www.w3.org/2004/02/skos/core#Concept> }
"""


def _ids(query: str) -> set[str]:
    ds = Dataset()
    ds.parse(data=PROJECTIE, format="trig")
    return {str(r[0]).removeprefix("urn:wa:begrip:") for r in ds.query(query)}


def test_kandidaatquery_vindt_naam_term_en_definitie_in_de_projectie():
    assert _ids(q_begrippen("termijn", [], "", 50)) == {"b1"}
    assert _ids(q_begrippen("TIJDVAK", [], "", 50)) == {"b1"}
    assert _ids(q_begrippen("betaald", [], "", 50)) == {"b1"}
    assert _ids(q_begrippen("betaling uitstel", [], "", 50)) == {"b2"}
    assert _ids(q_begrippen("", ["concept"], "", 50)) == {"b2"}
    assert _ids(q_begrippen("", [], "wg-anders", 50)) == set()
    assert _ids(q_begrippen("betaling verzuim", [], "", 50)) == set()
    # Elk woord ergens, niet alles in één veld, en de naam van het werkgebied telt als werkgebied.
    assert _ids(q_begrippen("tijdvak periode", [], "", 50)) == {"b1"}
    assert _ids(q_begrippen("", [], "termijnen", 50)) == {"b1", "b2"}
    # Alleen de begrippengraphs: niets uit een annotatielaag of het register.
    assert _ids(q_begrippen("", [], "", 50)) == {"b1", "b2"}
    ds = Dataset()
    ds.parse(data=PROJECTIE, format="trig")
    assert [(str(a), str(b)) for a, b in ds.query(Q_REGISTER)] == [("wg-termijnen", "h1")]


def _iris_in(query: str) -> set[str]:
    """De IRI's die een query noemt, zoals de GraphDB-MCP ze toetst (uit de algebra, dus met de prefixen uitgeschreven)."""
    from rdflib import URIRef
    from rdflib.plugins.sparql import prepareQuery

    gevonden: set[str] = set()

    def loop(x):
        if isinstance(x, URIRef):
            gevonden.add(str(x))
        elif isinstance(x, dict):
            for v in x.values():
                loop(v)
        elif isinstance(x, (list, tuple, set)):
            for v in x:
                loop(v)
    loop(prepareQuery(query).algebra)
    return gevonden


def _zoals_graphdb(query: str, ds: Dataset) -> set[str]:
    """Wat de GraphDB-MCP met de query doet: hij weigert (als tekst, dus nul rijen) een query met een IRI die nergens in de
    data staat."""
    in_data = {str(t) for quad in ds.quads() for t in quad}
    if _iris_in(query) - in_data:
        return set()
    return {str(r[0]).removeprefix("urn:wa:begrip:") for r in ds.query(query)}


def test_een_begrip_wordt_gevonden_als_geen_enkel_begrip_een_alternatieve_term_heeft():
    """Acceptatie, 10 dec 2026: een geaccordeerd begrip zonder alternatieve term, en geen ander begrip met een. De
    GraphDB-MCP weigerde de kandidaatquery om skos:altLabel ("not used in the data") en Lex vond geen enkel begrip."""
    from agent import anker
    ds = Dataset()
    ds.parse(data=PROJECTIE.replace('skos:altLabel "Tijdvak"@nl ; ', ""), format="trig")
    assert _zoals_graphdb(q_begrippen("termijn", [], "", 50), ds) == {"b1"}
    assert _zoals_graphdb(q_begrippen("uitstel", ["geaccordeerd", "concept"], WG, 50), ds) == {"b2"}
    assert _zoals_graphdb(anker._q_begrippen(WG, "Welke termijn geldt bij uitstel van betaling?"), ds) == {"b1", "b2"}
    # De graaf filtert al op de vraag (review dec 2026, GT11): een begrip dat de vraag niet noemt, komt niet terug.
    assert _zoals_graphdb(anker._q_begrippen(WG, "Welke termijn geldt?"), ds) == {"b1"}


def test_een_zoekterm_wordt_geen_sparql():
    q = q_begrippen('x") } DROP ALL #', [], "", 50)
    assert '"x\\")"' in q and "DROP ALL" not in q


# --- search_begrippen ----------------------------------------------------------------------------

def test_zoeken_bevestigt_bij_de_api_en_ordent():
    port = Port([rij("b1", "Termijn", status="geaccordeerd"), rij("b3", "Termijn", WG2, status="geaccordeerd"),
                 rij("b2", "Betalingstermijn")], hashes={WG: "h1", WG2: "h2"}, werkgebied_id=WG2)
    g = graaf([("b1", WG), ("b2", WG), ("b3", WG2), ("weg", WG)], {WG: "h1", WG2: "h2"})
    out = json.loads(dispatch_begrip("search_begrippen", {"zoekterm": "termijn"}, g, port))
    assert out["bewijssoort"] == "begrip" and out["status"] == "ok" and out["volledig"] is True
    # Exacte naam vóór "in de naam"; bij gelijke treffer het werkgebied van het gesprek eerst; "weg" bestaat niet meer.
    assert [r["id"] for r in out["resultaten"]] == ["b3", "b1", "b2"]
    assert out["resultaten"][0]["werkgebied"] == "Invordering"
    assert port.calls[0] == ("verifieer", ["b1", "b2", "b3", "weg"], sorted([WG, WG2]))
    assert "geen wettelijke definities" in out["toelichting"]


def test_status_telt_zoals_de_api_hem_nu_kent():
    port = Port([rij("b1", "Termijn", status="vervangen", vervangen_door={"begrip_id": "b9", "naam": "Termijn"})])
    out = json.loads(dispatch_begrip("search_begrippen", {"status": ["geaccordeerd"]}, graaf([("b1", WG)], {}), port))
    assert out["resultaten"] == []          # de graaf zei nog geaccordeerd, de api zegt vervangen
    out = json.loads(dispatch_begrip("search_begrippen", {}, graaf([("b1", WG)], {}), port))
    assert out["resultaten"][0]["vervangen_door"] == {"begrip_id": "b9", "naam": "Termijn"}


def test_een_te_herbeoordelen_begrip_is_te_doen_met_de_reden():
    """Eén status per object (plan-statussen): herbeoordelen zit in de stand van de api, met de reden in `te_doen`."""
    her = {"status": "te_doen", "reden": "Herbeoordelen: 2 dragende passages gewijzigd."}
    port = Port([rij("b1", "Termijn", status="geaccordeerd", herbeoordelen=2, stand=her), rij("b2", "Uitstel")])
    out = json.loads(dispatch_begrip("search_begrippen", {}, graaf([("b1", WG), ("b2", WG)], {}), port))
    per = {r["id"]: r for r in out["resultaten"]}
    assert per["b1"]["status"] == "te_doen" and per["b1"]["te_doen"].startswith("Herbeoordelen")
    assert "herbeoordelen" not in per["b1"]
    from agent.prompts import SYSTEM_PROMPT
    assert "`te_doen`" in SYSTEM_PROMPT, "de prompt zegt Lex wat hij ermee doet"
    # Het filter op te doen vindt het geaccordeerde begrip dat herbeoordeeld moet worden.
    out = json.loads(dispatch_begrip("search_begrippen", {"status": ["te_doen"]}, graaf([("b1", WG), ("b2", WG)], {}), port))
    assert {r["id"] for r in out["resultaten"]} == {"b1", "b2"}


def test_een_gevalideerd_begrip_heeft_die_ene_status():
    """Gevalideerd is de hoogste trede (plan-statussen): de rij zegt het met de status, niet met een vlag ernaast."""
    port = Port([rij("b1", "Termijn", status="geaccordeerd", gevalideerd=True, stand={"status": "gevalideerd", "reden": ""}),
                 rij("b2", "Uitstel", status="geaccordeerd")])
    out = json.loads(dispatch_begrip("search_begrippen", {}, graaf([("b1", WG), ("b2", WG)], {}), port))
    per = {r["id"]: r for r in out["resultaten"]}
    assert per["b1"]["status"] == "gevalideerd" and per["b2"]["status"] == "geaccordeerd"
    assert "gevalideerd" not in per["b1"]
    out = json.loads(dispatch_begrip("search_begrippen", {"status": ["gevalideerd"]}, graaf([("b1", WG), ("b2", WG)], {}), port))
    assert [r["id"] for r in out["resultaten"]] == ["b1"]


def test_meer_kandidaten_dan_een_portie_is_niet_onvolledig():
    """*Te doen* selecteert in de graaf ook geaccordeerde begrippen voor: 56 kandidaten in één werkgebied mogen geen
    "onvolledig" geven (acceptatie, 16 dec 2026). De api bevestigt ze in porties van `MAX_KANDIDATEN`."""
    rijen = [rij(f"b{i:02}", f"Begrip {i:02}", status="geaccordeerd" if i % 5 else "concept") for i in range(56)]
    port = Port(rijen, hashes={WG: "h"})
    out = json.loads(dispatch_begrip("search_begrippen", {"status": ["te_doen"]},
                                     graaf([(r["id"], WG) for r in rijen], {WG: "h"}), port))
    assert out["volledig"] is True and out["aantal"] == 12
    assert [len(c[1]) for c in port.calls] == [MAX_KANDIDATEN, 6]
    # Een fout in een latere portie is een storing, geen half resultaat.
    class Halverwege(Port):
        def verifieer(self, ids, werkgebieden):
            return super().verifieer(ids, werkgebieden) if not self.calls else {"status": "unavailable", "reden": "x"}
    out = json.loads(dispatch_begrip("search_begrippen", {}, graaf([(r["id"], WG) for r in rijen], {WG: "h"}),
                                     Halverwege(rijen, hashes={WG: "h"})))
    assert out["status"] == "unavailable"


def test_een_afgekapte_zoekslag_die_later_heel_kwam_is_niet_onvolledig():
    """Acceptatie 17 dec 2026: *geaccordeerd* gaf eerst 25 van 45 (terecht onvolledig); het model zocht daarna met
    limit 50 en kreeg alles, maar het antwoord droeg toch *onvolledig*. Een latere volledige zoekslag met dezelfde vraag
    haalt de afgekapte in; een met een andere vraag niet."""
    rijen = [rij(f"b{i:02}", f"Begrip {i:02}", status="geaccordeerd") for i in range(30)]
    g = graaf([(r["id"], WG) for r in rijen], {WG: "h"})
    port = Port(rijen, hashes={WG: "h"})
    kort = dispatch_begrip("search_begrippen", {"status": ["geaccordeerd"], "limit": 25}, g, port)
    heel = dispatch_begrip("search_begrippen", {"status": ["geaccordeerd"], "limit": 50}, g, port)
    assert json.loads(kort)["volledig"] is False and json.loads(heel)["volledig"] is True
    antwoord = begrens_begrippen_antwoord("x", [("search_begrippen", kort), ("search_begrippen", heel)])
    assert antwoord == "x"
    ander = dispatch_begrip("search_begrippen", {"status": ["te_doen"], "limit": 50}, g, port)
    assert "onvolledig" in begrens_begrippen_antwoord("x", [("search_begrippen", kort), ("search_begrippen", ander)])


def test_een_achterlopende_projectie_is_onvolledig():
    port = Port([rij("b1", "Termijn")], hashes={WG: "nieuw"})
    out = json.loads(dispatch_begrip("search_begrippen", {}, graaf([("b1", WG)], {WG: "oud"}), port))
    assert out["status"] == "partial" and out["volledig"] is False and "achterstand" in out
    # Een werkgebied zonder graph (nog nooit geprojecteerd) dat de vrager opende telt ook.
    port = Port([], hashes={WG: "h"}, werkgebied_id=WG)
    out = json.loads(dispatch_begrip("search_begrippen", {}, graaf([], {}), port))
    assert out["volledig"] is False and port.calls[0][2] == [WG]


def test_storingen_zijn_nooit_een_lege_lijst():
    def kapot(q):
        raise RuntimeError("graaf weg")
    out = json.loads(dispatch_begrip("search_begrippen", {}, FakeGraph(results=kapot), Port([])))
    assert out["status"] == "unavailable" and out["volledig"] is False
    out = json.loads(dispatch_begrip("search_begrippen", {}, graaf([("b1", WG)], {}), Port([], status="unavailable")))
    assert out["status"] == "unavailable"
    assert "niet betrouwbaar" in begrens_begrippen_antwoord("Er zijn geen begrippen.", [("search_begrippen", json.dumps(out))])
    assert "niet in de vastgelegde begrippen gezocht" in begrens_begrippen_antwoord("x", [])


def test_ongeldige_argumenten():
    for args in ({"status": ["onbekend"]}, {"limit": 0}, {"limit": MAX_KANDIDATEN + 1}, {"user_id": "x"}):
        out = json.loads(tools.dispatch("search_begrippen", FakeGraph(), args, begrippen=Port([])))
        assert out["status"] == "invalid_request", args


def test_get_begrip_compact_en_geen_bron():
    raw = tools.dispatch("get_begrip", FakeGraph(), {"begrip_id": "b1"}, begrippen=Port([]))
    out = json.loads(raw)
    assert out["begrip_status"] == "geaccordeerd" and out["werkgebied"] == "Termijnen"
    assert out["passages"][0]["vindplaats"] == "Artikel 9 · Lid 1"
    assert out["relaties"] == [{"type": "hierarchie", "van": "Termijn", "naar": "Betalingstermijn"}]
    # Een begrip is geen vindplaats: de passage-IRI's tellen niet als bron.
    assert collect_sources([("get_begrip", raw)]) == []


# --- contract met de api -------------------------------------------------------------------------

def test_contract_met_de_api():
    bron = (API / "begrip_contracts.py").read_text(encoding="utf-8")
    status = re.search(r"class BegripStatus\(str, Enum\):(.*?)\n\n", bron, re.S).group(1)
    # De graaf kent de opgeslagen status: het filter van de tool (de ene status) zet zich daarop om.
    from agent.tools.begrip_tools import _OPGESLAGEN
    assert set(re.findall(r'= "(\w+)"', status)) == {o for s in STATUSSEN for o in _OPGESLAGEN[s]}
    verificatie = re.search(r"class BegripVerificatie\(BaseModel\):(.*?)(\n\n\n|\Z)", bron, re.S).group(1)
    assert f"max_length={MAX_KANDIDATEN}" in verificatie
    gesprek = (API / "gesprek_contracts.py").read_text(encoding="utf-8")
    assert '"begrip_id"' in gesprek          # het artefact van een kaartactie
    assert set(begrip_artefact(WG, "b1", "Termijn", "k", "voorbeelden")["ref"]) == {
        "werkgebied_id", "begrip_id", "kaart_run_id", "actie"}


# --- de leesroute ----------------------------------------------------------------------------------

def test_leesroute_zoekt_eerst_en_noemt_het_werkgebied_van_het_gesprek():
    llm = FakeLLM([response([text_block("Termijn (geaccordeerd, werkgebied Termijnen).")], "end_turn")])
    port = Port([rij("b1", "Termijn", status="geaccordeerd")], hashes={WG: "h1"}, werkgebied_id=WG)
    events = run(answer_stream("welke begrippen hebben we al geaccordeerd?", llm=llm,
                               graph=graaf([("b1", WG)], {WG: "h1"}), begrippen=port, werkgebied_id=WG,
                               settings=make_settings(), run_id="r1"))
    assert not [e for e in events if e["type"] == "error"], events
    trace = [e for e in events if e["type"] == "tool_execution"]
    assert trace[0]["tool"] == "search_begrippen" and trace[0]["actie"] == "begrippen_lezen"
    assert trace[-1]["aantal"] == 1
    assert port.calls[0][0] == "verifieer" and WG in port.calls[0][2]
    antwoord = " ".join(e.get("content", "") for e in events if e["type"] == "token")
    assert "Termijn" in antwoord and "niet in de vastgelegde begrippen gezocht" not in antwoord
    # Het model kreeg alleen de leestools, niet de annotatieschrijvers.
    namen = {t["name"] for t in llm.calls[0]["tools"]}
    assert {"search_begrippen", "get_begrip"} <= namen and "search_annotaties" not in namen


def test_leesroute_meldt_een_storing_eerlijk():
    llm = FakeLLM([response([text_block("Er zijn geen begrippen.")], "end_turn")])
    events = run(answer_stream("welke begrippen kennen we?", llm=llm, graph=graaf([("b1", WG)], {}),
                               begrippen=Port([], status="unavailable"), settings=make_settings()))
    antwoord = " ".join(e.get("content", "") for e in events if e["type"] == "token")
    assert "betekent niet" in antwoord and "Er zijn geen begrippen." not in antwoord


# --- kaartacties vanuit het gesprek -----------------------------------------------------------------

def test_kies_exact_eigen_werkgebied_vervangen():
    rijen = [rij("b1", "Termijn"), rij("b3", "Termijn", WG2)]
    assert kies("termijn", rijen, WG)[0]["id"] == "b1"
    gekozen, zin = kies("termijn", rijen, "")
    assert gekozen is None and "Termijnen" in zin and "Invordering" in zin
    gekozen, zin = kies("termijn", [rij("b1", "Termijn", status="vervangen",
                                        vervangen_door={"begrip_id": "b2", "naam": "Termijn (nieuw)"})], WG)
    assert gekozen is None and "Termijn (nieuw)" in zin
    assert kies("tijdvak", [rij("b1", "Termijn", alternatieve_termen=["Tijdvak"])], "")[0]["id"] == "b1"
    assert kies("term", [rij("b1", "Termijn")], "") == (None, "")      # alleen exact


class KaartApi:
    def __init__(self, rijen, start=None, standen=(), begrip=None, kaartvoorstellen=()):
        self.rijen, self.start, self.standen, self.begrip = rijen, start, list(standen), begrip
        self.kaartvoorstellen = list(kaartvoorstellen)
        self.calls = []

    async def haal_kaartvoorstellen(self, wid, bid):
        return {"voorstellen": self.kaartvoorstellen}

    async def zoek_begrippen(self, q, eerst=""):
        self.calls.append(("zoek", q, eerst))
        return {"resultaten": [r for r in self.rijen if q.casefold() in r["naam"].casefold()]}

    async def haal_begrip(self, wid, bid):
        if self.begrip is None:
            raise WetsanalyseApiFout("404", 404, "")
        return self.begrip

    async def haal_werkgebied(self, wid):
        return {"id": wid, "naam": "Invordering"}

    async def start_kaart_run(self, wid, bid, actie, ander=None, op_voorstel_id=None):
        self.calls.append(("start", wid, bid, actie, ander, *((op_voorstel_id,) if op_voorstel_id else ())))
        if isinstance(self.start, Exception):
            raise self.start
        return self.start or {"id": "k1", "status": "wacht", "nieuw": True}

    async def haal_kaartrun_stand(self, wid, bid, rid):
        return self.standen.pop(0)

    async def haal_relaties(self, wid, bid=""):
        return {"relaties": [{"id": "x1", "van_naam": "Termijn", "naar_naam": "Betalingstermijn", "type": "hierarchie",
                              "beoordeling": "akkoord"}],
                "voorstellen": [{"id": "R1", "van_naam": "Termijn", "naar_naam": "Aanslag", "type": "kwalificatie"}]}

    async def aclose(self):
        pass


async def _stroom(wid, bid, rid, run, **_):
    yield {"type": "status", "message": "Lex · Voorbeelden voor “Termijn”"}
    yield {"type": "opgeslagen", "kaart_run": rid, "voorstellen": 2, "melding": ""}
    yield {"type": "done"}


@pytest.fixture(autouse=True)
def _nep_kaartrun(monkeypatch):
    from agent import kaart_beurt as kb
    monkeypatch.setattr(kb, "kaart_stroom", _stroom)
    monkeypatch.setattr(kb, "PEIL_S", 0)


def _taak(api, taak, vraag="", wg=WG, **invoer):
    from agent.agents import begrippen as ba, register
    params = {**register.parameters("begrippen", taak, vraag=vraag, werkgebied_id=wg or ""), **invoer}
    return asyncio.run(ba.voer_uit(register.invoer("begrippen", taak, params), agent_ctx(api)))


def test_kaartactie_start_de_kaartrun_en_wijst_naar_het_begrip():
    api = KaartApi([rij("b1", "Termijn")])
    uit = _taak(api, "voorbeelden", "geef voorbeelden van termijn")
    assert ("start", WG, "b1", "voorbeelden", None) in api.calls
    assert uit.artefact == {"soort": "begrip", "titel": "Termijn", "ref": {
        "werkgebied_id": WG, "begrip_id": "b1", "kaart_run_id": "k1", "actie": "voorbeelden"}}
    assert "2 voorstellen staan bij de voorbeelden" in uit.tekst and uit.status == "ok"
    # Spoor I7: Lex noemt het volgende logische stuk.
    assert uit.tekst.endswith("Daarna kan ik relaties met andere begrippen voorstellen.")


def test_het_aangewezen_begrip_gaat_voor_de_term():
    api = KaartApi([rij("b2", "Betalingstermijn")],
                   begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": ""}})
    _taak(api, "betekenisverschil", "wat is het betekenisverschil met betalingstermijn?", begrip_id="b1")
    assert ("start", WG, "b1", "betekenisverschil", "b2") in api.calls


def test_betekenisverschil_vergelijkt_binnen_een_werkgebied():
    api = KaartApi([rij("b1", "Termijn"), rij("b2", "Betalingstermijn")])
    _taak(api, "betekenisverschil", "wat is het betekenisverschil tussen termijn en betalingstermijn?")
    assert ("start", WG, "b1", "betekenisverschil", "b2") in api.calls
    api = KaartApi([rij("b1", "Termijn"), rij("b2", "Betalingstermijn", WG2)])
    uit = _taak(api, "betekenisverschil", "wat is het betekenisverschil tussen termijn en betalingstermijn?", wg="")
    assert uit.status == "geweigerd" and "verschillende werkgebieden" in uit.reden


def test_twee_kandidaten_een_vraag_en_geen_start():
    api = KaartApi([rij("b1", "Termijn"), rij("b3", "Termijn", WG2)])
    uit = _taak(api, "brondefinitie", "zoek de brondefinitie van het begrip termijn", wg=None)
    assert not [c for c in api.calls if c[0] == "start"]
    assert uit.status == "geweigerd" and uit.artefact is None and "welk werkgebied" in uit.reden


def test_geen_begrip_is_een_vraag_van_lex():
    uit = _taak(KaartApi([]), "brondefinitie", "zoek de brondefinitie van het begrip invorderingsrente")
    assert uit.status == "geweigerd" and "geen vastgelegd begrip" in uit.reden
    uit = _taak(KaartApi([]), "brondefinitie", "zoek de brondefinitie")
    assert uit.status == "geweigerd" and "Over welk begrip" in uit.reden


def test_een_weigering_van_de_api_is_een_antwoord():
    api = KaartApi([rij("b1", "Termijn")], start=WetsanalyseApiFout("409", 409, "geen_definitie"))
    uit = _taak(api, "voorbeelden", "geef voorbeelden van termijn")
    assert uit.status == "geweigerd" and "geef het begrip eerst een definitie" in uit.reden


def test_loopt_de_actie_al_dan_wacht_lex():
    api = KaartApi([rij("b1", "Termijn")], start={"id": "k0", "status": "loopt", "nieuw": False},
                   standen=[{"status": "loopt"}, {"status": "klaar", "melding": ""}])
    uit = _taak(api, "voorbeelden", "geef voorbeelden van termijn")
    assert uit.artefact["ref"]["kaart_run_id"] == "k0" and "al gedaan" in uit.tekst


def _definitievoorstel(vid="v1", run="k1", volgorde=0, **extra):
    return {"id": vid, "run_id": run, "veld": "definitie", "status": "open", "volgorde": volgorde, "verouderd": False,
            "waarde": {"definitie": "Een tijdvak om te betalen.", "herkomst": "letterlijk"}, **extra}


def test_uitwerken_volgt_de_methode():
    # Zonder definitie, zonder definitievoorstel: alleen de brondefinitie, en Lex zegt wat er ontbreekt.
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": ""}})
    uit = _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie"]
    assert "er is geen definitievoorstel" in uit.tekst and "Ik stel 1 relatie voor" in uit.tekst
    # Staat er al een brondefinitie-run met open voorstellen klaar (de api geeft die terug), dan is er een
    # brondefinitie om over te nemen en start Lex het model niet voor scherper (spoor M, M3).
    api = KaartApi([], start={"id": "k1", "status": "klaar", "nieuw": False},
                   begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": ""}})
    uit = _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie"]
    assert uit.voorstellen == ["k1"]
    # Met een definitie op de kaart: de brondefinitie, de uitleg in B1, de toelichting en de voorbeelden, op die
    # definitie (geen `op_voorstel_id`).
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": "Een tijdvak."}})
    uit = _taak(api, "uitwerken", begrip_id="b1")
    starts = [c for c in api.calls if c[0] == "start"]
    assert [c[3] for c in starts] == ["brondefinitie", "uitleg", "toelichting", "voorbeelden"]
    assert all(len(c) == 5 for c in starts)
    assert "Nog open: neem de uitleg, de toelichting en de voorbeelden over" in uit.tekst
    # Tot slot de relaties, zonder model: in de tekst en de meting, niet tussen de kaartvoorstellen.
    assert "Relaties van *Termijn*" in uit.tekst and "R1" not in uit.voorstellen
    assert uit.meting["stappen"][-1]["taak"] == "relaties"
    # Staan er al een uitleg en een toelichting, dan schrijft Lex er geen nieuwe.
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": "Een tijdvak.",
                                                                "uitleg": "Zo lang heb je.", "context": "Niet de dag."}})
    _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie", "voorbeelden"]
    # Met alleen een voorbeeld dat eronder valt, vult Lex aan: de grens is nog niet getoetst (vraag gebruiker 17 dec 2026).
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": "Een tijdvak.",
                                                                "uitleg": "Zo lang heb je.", "context": "Niet de dag.",
                                                                "voorbeelden": [{"tekst": "x", "oordeel": "wel"}]}})
    _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie", "voorbeelden"]
    # Met een voorbeeld dat eronder valt én een dat er niet onder valt, niet opnieuw.
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": "Een tijdvak.",
                                                                "uitleg": "Zo lang heb je.", "context": "Niet de dag.",
                                                                "voorbeelden": [{"tekst": "x", "oordeel": "wel"},
                                                                                {"tekst": "y", "oordeel": "niet"}]}})
    _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie"]


def test_uitwerken_met_een_letterlijke_definitie_zoekt_geen_brondefinitie():
    """Acceptatie 16 dec 2026 (ontvanger): met een letterlijk overgenomen definitie vond de brondefinitie alleen nog
    definities van dezelfde term in andere wetten. De slotzin noemt alleen wat Lex voorstelde."""
    api = KaartApi([], begrip={"status": "geaccordeerd", "inhoud": {
        "naam": "Termijn", "definitie": "Een tijdvak.", "definitie_herkomst": "letterlijk", "context": "Niet de dag."}})
    uit = _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["uitleg", "voorbeelden"]
    assert "Nog open: neem de uitleg en de voorbeelden over die je goed vindt." in uit.tekst
    assert "de toelichting" not in uit.tekst.split("Nog open")[-1]


def test_nog_open_noemt_alleen_wat_er_voorgesteld_is():
    from agent.agents.begrippen import _nog_open
    assert _nog_open(True, None, [], 0) == "Er is niets nieuws voorgesteld bij de uitleg, de toelichting of de voorbeelden."
    assert _nog_open(True, None, ["voorbeelden"], 2).endswith(
        "neem de voorbeelden over die je goed vindt. Leg de 2 voorgestelde relaties vast op de tab Samenhang of de kaart.")


def test_een_storing_bij_de_relaties_kost_het_uitwerken_niet():
    class Api(KaartApi):
        async def haal_relaties(self, wid, bid=""):
            raise WetsanalyseApiFout("stuk", 502, "")

    api = Api([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": "Een tijdvak."}})
    uit = _taak(api, "uitwerken", begrip_id="b1")
    assert uit.status == "ok" and "Relaties van" not in uit.tekst


def test_de_vindplaatsregel_is_geen_toelichting_bij_het_uitwerken():
    """Bij het aanmaken krijgt een begrip "Komt voor in …" als toelichting. De poort telt die niet, dus Lex stelt er
    een toelichting voor in de plaats van (acceptatie 16 nov 2026: belanghebbende bleef zonder toelichting)."""
    api = KaartApi([], begrip={"status": "concept", "inhoud": {
        "naam": "Belanghebbende", "definitie": "degene wiens belang rechtstreeks bij een besluit is betrokken.",
        "context": "Komt voor in Artikel 25 · Lid 1 – Algemene wet inkomensafhankelijke regelingen."}})
    _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie", "uitleg", "toelichting", "voorbeelden"]


def test_uitwerken_zonder_definitie_levert_alles_in_een_beurt_op_de_voorgestelde():
    """B-6: zonder overgenomen definitie komen de uitleg, de toelichting en de voorbeelden in dezelfde beurt, en ze
    rusten op het definitievoorstel van deze beurt (het eerste, de sterkste plaats)."""
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": ""}},
                   kaartvoorstellen=[_definitievoorstel("oud", run="k0"), _definitievoorstel("v2", volgorde=1),
                                     _definitievoorstel("v1"), _definitievoorstel("weg", verouderd=True, volgorde=-1)])
    uit = _taak(api, "uitwerken", begrip_id="b1")
    starts = [c for c in api.calls if c[0] == "start"]
    assert [c[3] for c in starts] == ["brondefinitie", "uitleg", "toelichting", "voorbeelden"]
    assert [c[5] for c in starts[1:]] == ["v1", "v1", "v1"]
    assert "neem eerst de definitie over (“Een tijdvak om te betalen.”)" in uit.tekst
    assert "vervallen ze" in uit.tekst and "Leg de voorgestelde relatie vast" in uit.tekst
    assert uit.meting["op_voorgestelde_definitie"] is True


def test_uitwerken_zonder_brondefinitie_rust_op_de_scherpere(monkeypatch):
    async def stroom(wid, bid, rid, run, **_):
        yield {"type": "opgeslagen", "kaart_run": rid, "voorstellen": 0 if rid == "kb" else 1, "melding": ""}
    import agent.kaart_beurt as kb
    monkeypatch.setattr(kb, "kaart_stroom", stroom)

    class Api(KaartApi):
        async def start_kaart_run(self, wid, bid, actie, ander=None, op_voorstel_id=None):
            await super().start_kaart_run(wid, bid, actie, ander, op_voorstel_id)
            return {"id": {"brondefinitie": "kb", "scherper": "ks"}.get(actie, "kx"), "status": "wacht", "nieuw": True}

    api = Api([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": ""}},
              kaartvoorstellen=[_definitievoorstel("vs", run="ks")])
    _taak(api, "uitwerken", begrip_id="b1")
    starts = [c for c in api.calls if c[0] == "start"]
    assert [c[3] for c in starts] == ["brondefinitie", "scherper", "uitleg", "toelichting", "voorbeelden"]
    assert {c[5] for c in starts[2:]} == {"vs"}


def test_een_definitievoorstel_komt_met_voorbeelden_erop():
    """Besluit gebruiker 15 dec 2026: zonder voorbeeld is een begrip niet af. Na *scherper* stelt Lex in dezelfde beurt
    voorbeelden voor, op het nieuwe definitievoorstel (B-6); toetsen de voorbeelden de grens al, dan niet."""
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": ""}},
                   kaartvoorstellen=[_definitievoorstel("v1")])
    uit = _taak(api, "scherper", begrip_id="b1")
    starts = [c for c in api.calls if c[0] == "start"]
    assert [c[3] for c in starts] == ["scherper", "voorbeelden"]
    assert starts[1][5] == "v1"
    assert "Zonder voorbeeld kun je het begrip niet accorderen" in uit.tekst
    assert uit.meting["op_voorgestelde_definitie"] is True
    api = KaartApi([], begrip={"status": "concept", "inhoud": {
        "naam": "Termijn", "definitie": "", "voorbeelden": [{"tekst": "x", "oordeel": "wel"},
                                                            {"tekst": "y", "oordeel": "niet"}]}},
        kaartvoorstellen=[_definitievoorstel("v1")])
    _taak(api, "scherper", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["scherper"]


def test_uitwerken_stelt_een_waardebereik_voor_bij_een_variabele():
    """Vraag gebruiker 17 dec 2026: bij een variabele of parameter zonder waardebereik stelt Lex er een voor, ook zonder
    definitie; met een waardebereik, of bij een andere klasse, niet."""
    api = KaartApi([], begrip={"status": "concept", "klasse": {"klasse": "Variabele en variabelewaarde"}, "inhoud": {
        "naam": "Termijn", "definitie": "Een tijdvak.", "uitleg": "Zo lang heb je.", "context": "Niet de dag.",
        "voorbeelden": [{"tekst": "x", "oordeel": "wel"}, {"tekst": "y", "oordeel": "niet"}]}})
    uit = _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie", "waardebereik"]
    assert "neem het waardebereik over" in uit.tekst
    api = KaartApi([], begrip={"status": "concept", "klasse": {"klasse": "Parameter en parameterwaarde"},
                               "inhoud": {"naam": "Termijn", "definitie": ""}})
    uit = _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie", "waardebereik"]
    assert "Het voorgestelde waardebereik staat bij de kenmerken." in uit.tekst
    api = KaartApi([], begrip={"status": "concept", "klasse": {"klasse": "Parameter en parameterwaarde"},
                               "inhoud": {"naam": "Termijn", "definitie": "", "waardebereik": {"soort": "duur"}}})
    _taak(api, "uitwerken", begrip_id="b1")
    assert "waardebereik" not in [c[3] for c in api.calls if c[0] == "start"]
    api = KaartApi([], begrip={"status": "concept", "klasse": {"klasse": "Rechtsobject"},
                               "inhoud": {"naam": "Termijn", "definitie": ""}})
    _taak(api, "uitwerken", begrip_id="b1")
    assert "waardebereik" not in [c[3] for c in api.calls if c[0] == "start"]


def test_voorbeelden_compleet_vraagt_beide_oordelen():
    from agent.agents.begrippen import voorbeelden_compleet
    assert not voorbeelden_compleet(None) and not voorbeelden_compleet([])
    assert not voorbeelden_compleet([{"oordeel": "wel"}, {"oordeel": "wel"}])
    assert not voorbeelden_compleet([{"oordeel": "niet"}, {"oordeel": "onzeker"}])
    assert voorbeelden_compleet([{"oordeel": "wel"}, {"oordeel": "onzeker"}, {"oordeel": "niet"}])


def test_uitwerken_zonder_brondefinitie(monkeypatch):
    """Geen brondefinitie gevonden (0 voorstellen): dan een definitievoorstel met het model."""
    async def leeg(wid, bid, rid, run, **_):
        yield {"type": "opgeslagen", "kaart_run": rid, "voorstellen": 0, "melding": "Geen brondefinitie gevonden."}
    import agent.kaart_beurt as kb
    monkeypatch.setattr(kb, "kaart_stroom", leeg)
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn", "definitie": ""}})
    _taak(api, "uitwerken", begrip_id="b1")
    assert [c[3] for c in api.calls if c[0] == "start"] == ["brondefinitie", "scherper"]


def test_relaties_zonder_model():
    api = KaartApi([], begrip={"status": "concept", "inhoud": {"naam": "Termijn"}})
    uit = _taak(api, "relaties", begrip_id="b1")
    assert "*Termijn* heeft als soort *Betalingstermijn*" in uit.tekst and "Ik stel 1 relatie voor" in uit.tekst
    assert uit.voorstellen == ["R1"] and uit.meting["model"] is False


# --- S3: nul treffers en de zoekterm (e2e 5 nov 2026) -------------------------------------------

def test_nul_treffers_zegt_ik_vond_er_geen_en_noemt_wat_er_wel_ligt():
    def antwoord(q):
        if "projectieHash" in q and "Concept" not in q:
            return f'?wid\t?hash\n"{WG}"\t"h1"\n'
        return ('?c\t?wid\n<urn:wa:begrip:b1>\t"' + WG + '"\n<urn:wa:begrip:b2>\t"' + WG + '"\n') if "CONTAINS" not in q else "?c\t?wid\n"
    port = Port([], hashes={WG: "h1"}, werkgebied_id=WG)
    uit = json.loads(dispatch_begrip("search_begrippen", {"zoekterm": "kaas"}, FakeGraph(results=antwoord), port))
    assert uit["status"] == "ok" and uit["resultaten"] == []
    assert "Ik vond er geen" in uit["geen_treffers"] and "niet dat ze er niet zijn" in uit["geen_treffers"]
    assert "“kaas”" in uit["geen_treffers"] and "staan 2 begrippen" in uit["geen_treffers"]


def test_het_model_kan_niet_meer_zeggen_dat_er_geen_begrippen_zijn():
    zoek = json.dumps({"bewijssoort": "begrip", "status": "ok", "volledig": True, "resultaten": [],
                       "geen_treffers": "Ik vond er geen met deze zoekopdracht (“kaas”)."})
    uit = begrens_begrippen_antwoord("Er zijn nog geen begrippen opgeslagen.", [("search_begrippen", zoek)])
    assert uit.startswith("Ik vond er geen") and "nog geen begrippen" not in uit


def test_alleen_begrippen_gezocht_geldt_ook_buiten_de_leesroute():
    assert alleen_begrippen_gezocht([("search_begrippen", "{}")])
    assert not alleen_begrippen_gezocht([("search_begrippen", "{}"), ("get_artikel", "{}")])
    assert not alleen_begrippen_gezocht([])


@pytest.mark.parametrize("vraag", ["Welke begrippen gaan over een bankrekening?",
                                   "Welke begrippen in dit werkgebied gaan over de bankrekening?"])
def test_begrippen_over_iets_is_een_leesvraag_met_een_zoekterm(vraag):
    assert is_begrip_leesvraag(vraag) and zoekterm_uit(vraag) == "bankrekening"


def test_de_zoekwoorden_zoeken_niet_op_vulling_en_meervoud():
    assert _woorden("begrippen over een bankrekeningen") == ["bankrekening"]
    assert _woorden("de rente") == ["rente"]


def test_de_telling_splitst_met_deze_naam_en_waarin_de_term_voorkomt():
    """Acceptatie 19 nov 2026: "Begrippen 9 gevonden", en het antwoord toonde er 2. De zoekvraag vindt de term ook in
    definities; het denkproces zegt nu wat er telt."""
    from agent.spoorbronnen import uitkomstregel

    rijen = [rij("b1", "belastingschuldige"), rij("b2", "Belastingschuldigen", wg=WG2),
             rij("b3", "aanslagbiljet", definitie="Het geschrift waarmee een aanslag aan de belastingschuldige wordt bekendgemaakt."),
             rij("b4", "verrekening", alternatieve_termen=["belastingschuldige verrekening"])]
    port = Port(rijen, hashes={WG: "h", WG2: "h"})
    data = json.loads(dispatch_begrip("search_begrippen", {"zoekterm": "belastingschuldige"},
                                      graaf([(r["id"], r["werkgebied_id"]) for r in rijen], {WG: "h", WG2: "h"}), port))
    assert data["uitsplitsing"] == [[2, "met deze naam"], [2, "waarin de term voorkomt"]]
    regel = uitkomstregel("search_begrippen", {"zoekterm": "belastingschuldige"}, {"status": "ok", "aantal": 4}, data)
    assert regel == "2 met deze naam, 2 waarin de term voorkomt"
    alleen = json.loads(dispatch_begrip("search_begrippen", {"zoekterm": "belastingschuldige"},
                                        graaf([("b1", WG)], {WG: "h", WG2: "h"}), Port(rijen[:1], hashes={WG: "h", WG2: "h"})))
    assert "uitsplitsing" not in alleen, "alle treffers dragen de naam: dan is het totaal de telling"


def test_een_rij_zonder_telling_van_de_api_krijgt_geen_verzonnen_nul():
    port = Port([{**rij("b1", "termijn"), "aantal_dragend": None}], hashes={WG: "h"})
    data = json.loads(dispatch_begrip("search_begrippen", {"zoekterm": "termijn"}, graaf([("b1", WG)], {WG: "h"}), port))
    assert "aantal_dragend" not in data["resultaten"][0]
