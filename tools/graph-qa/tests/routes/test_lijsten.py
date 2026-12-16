"""De lijstcommando's (`/regelingen`, `/klassen`, `/werkgebieden`, `/connectors`, `/graaf`): één register, één route.

Een lijst is een beurt zonder model: de actie kiest de lijst, de code bouwt haar en de tekst erbij. Dezelfde vraag geeft
dezelfde lijst, en elke lijst heeft hetzelfde contract (`bronmodel.lijsten.Lijst`), zodat de werkplek er één weergave voor
heeft.
"""
from __future__ import annotations

import asyncio
import json
from datetime import date

import pytest
from bronmodel import lijsten as bm
from bronmodel.lijsten import Lijst

from agent import lijsten
from agent.jas_klassen import JAS_KLASSEN
from agent.models import LIJST_ACTIES, ChatRequest
from fakes import FakeGraph, FakeLLM, make_settings

IW, AWB = "urn:bwb:BWBR0004770", "urn:bwb:BWBR0005537"
VANDAAG = date(2026, 11, 28)


def _tsv(kop: list[str], rijen: list[list[str]]) -> str:
    def cel(v: str) -> str:
        return f"<{v}>" if v.startswith("urn:") else (json.dumps(v, ensure_ascii=False) if v else "")
    return "\t".join(f"?{k}" for k in kop) + "\n" + "".join("\t".join(cel(v) for v in r) + "\n" for r in rijen)


REGELINGEN = _tsv(["regeling", "citeertitel", "opschrift", "soort", "vanaf", "tot", "toestand", "afkortingen"], [
    [AWB, "Algemene wet bestuursrecht", "Wet van 4 juni 1992", "wet", "2025-07-01", "", "", "Awb"],
    [IW, "Invorderingswet 1990", "Wet van 30 mei 1990", "wet", "2025-01-01", "9999-12-31", "", "IW 1990 | Iw"],
])
ARTIKELEN = _tsv(["regeling", "artikelen"], [[AWB, "1800"], [IW, "120"]])
BOX3 = "urn:bwb:BWBR0053081"
STAND = _tsv(["regelingen", "artikelen", "vervallen", "lagen", "kaders"], [["22", "4321", "654", "17", "3"]])


class Graaf(FakeGraph):
    def __init__(self) -> None:
        super().__init__(results=self._antwoord)

    def _antwoord(self, q: str) -> str:
        if "?afkortingen" in q:
            return REGELINGEN
        if "?kaders" in q:
            return STAND
        if "COUNT(DISTINCT ?artikel)" in q:
            return ARTIKELEN
        if "?paragrafen" in q:
            return _tsv(["regeling", "paragrafen"], [[IW, "3"]])
        return ""


class GraafMetCirculaire(Graaf):
    """Een beleidsregel als het Box 3-besluit: genummerde paragrafen (`bwb:Divisie`), geen artikelen."""

    def _antwoord(self, q: str) -> str:
        if "?afkortingen" in q:
            return REGELINGEN + "\t".join(["<" + BOX3 + ">", '"Box 3-besluit"', "", '"beleidsregel"', '"2026-09-05"',
                                           "", "", ""]) + "\n"
        if "?paragrafen" in q:
            return _tsv(["regeling", "paragrafen"], [[BOX3, "14"], [IW, "40"], [AWB, "2000"]])
        return super()._antwoord(q)


class Bouw:
    """Wat een bouwer van `Bouw` leest: de graaf, en voor de werkgebieden de api."""

    def __init__(self, graph=None, api=None) -> None:
        self.graph = graph or Graaf()
        self.agent_api = (lambda s, u: api) if api else None
        self.settings = make_settings()
        self.loop = None


class NepApi:
    async def lijst_werkgebieden(self):
        return [{"id": "wg1", "naam": "Uitstel van betaling", "analysevraag": "Wanneer krijgt iemand uitstel?",
                 "status": "concept", "aantal_bronnen": 4, "peildatum": "2026-11-01", "gewijzigd": "2026-11-20T10:00:00+00:00"}]

    async def overzicht_regels(self, werkgebied_id: str = ""):
        return [{"id": "r1", "werkgebied_id": "wg1", "werkgebied_naam": "Uitstel van betaling", "naam": "bepalen termijnbedrag",
                 "uitvoer": "termijnbedrag", "status": "concept", "gevallen": 2, "gewijzigd": "2026-11-21T10:00:00+00:00"}]

    async def aclose(self):
        return None


# --- het register ---------------------------------------------------------------------------------------------------

def test_een_register_drie_spiegels():
    """De commando's staan één keer in `bronmodel.lijsten`; de actie, de bouwer en het spoor volgen eruit."""
    from agent.spoorbronnen import LIJSTEN as SPOOR
    assert LIJST_ACTIES == bm.NAMEN
    assert set(lijsten.LIJSTEN) == set(bm.NAMEN)
    assert SPOOR.tools == {bm.soort(n).toolnaam for n in bm.NAMEN}


def test_een_lijst_vraagt_geen_werkgebied():
    assert ChatRequest(question="/regelingen", actie="regelingen").actie == "regelingen"
    with pytest.raises(ValueError):
        ChatRequest(question="/regelingen", actie="regelingen", bevestigd=1)
    with pytest.raises(ValueError):
        ChatRequest(question="/klassen", actie="klassen", modus="advies")


# --- de bouwers -----------------------------------------------------------------------------------------------------

def test_regelingen_uit_de_graaf():
    lijst = lijsten.bouw(Bouw(), {}, "regelingen", vandaag=VANDAAG)
    assert [r.id for r in lijst.rijen] == ["BWBR0005537", "BWBR0004770"]
    iw = lijst.rijen[1]
    assert iw.titel == "Invorderingswet 1990" and iw.sub == "IW 1990, Iw"
    # Een einddatum 9999 is geen einde: alleen het begin van de geldende versie.
    assert iw.waarden == {"bwb_id": "BWBR0004770", "soort": "wet", "artikelen": 120, "geldig": "2025-01-01"}
    assert iw.doel and iw.doel.soort == "bron" and iw.doel.id == IW
    assert [k.sleutel for k in lijst.kenmerken] == ["bwb_id", "soort", "artikelen", "geldig"]


def test_een_regeling_zonder_artikelen_telt_haar_paragrafen():
    """Acceptatie, 30 nov 2026: het Box 3-besluit stond op 0 artikelen, alsof het leeg was. Een regeling met artikelen
    houdt alleen haar artikelen; de kolom Paragrafen verschijnt pas als er een regeling zonder artikelen is."""
    lijst = lijsten.bouw(Bouw(graph=GraafMetCirculaire()), {}, "regelingen", vandaag=VANDAAG)
    per = {r.id: r.waarden for r in lijst.rijen}
    assert per["BWBR0053081"]["artikelen"] == 0 and per["BWBR0053081"]["paragrafen"] == 14
    # Meer paragrafen dan artikelen (de Leidraad: 11 tegen 800; hier de Awb, 1800 tegen 2000) telt ook; minder (de Iw: 120 tegen 40) niet.
    assert per["BWBR0005537"]["paragrafen"] == 2000
    assert "paragrafen" not in per["BWBR0004770"]
    assert [k.sleutel for k in lijst.kenmerken] == ["bwb_id", "soort", "artikelen", "paragrafen", "geldig"]
    assert "Paragrafen" in lijst.toelichting


def test_de_klassen_komen_uit_de_methode():
    lijst = lijsten.bouw(Bouw(), {}, "klassen", vandaag=VANDAAG)
    assert [r.titel for r in lijst.rijen] == [k.naam for k in JAS_KLASSEN]
    assert all(r.label and r.label.klasse == r.titel and r.waarden["vraag"] for r in lijst.rijen)


def test_de_regels_komen_van_de_api():
    """`/regels` (R5): de afleidingsregels over alle werkgebieden, uit `GET /v1/regels`; een rij opent haar werkgebied."""
    lijst = lijsten.bouw(Bouw(api=NepApi()), {"user_id": "u1"}, "regels", vandaag=VANDAAG)
    [r] = lijst.rijen
    assert (r.id, r.titel, r.sub) == ("r1", "bepalen termijnbedrag", "termijnbedrag")
    assert r.waarden["status"] == "te doen" and r.label.tekst == "Te doen" and r.label.toon == "geel" and r.waarden["gevallen"] == 2
    assert r.doel and (r.doel.soort, r.doel.id) == ("werkgebied", "wg1")


def test_de_werkgebieden_komen_van_de_api():
    lijst = lijsten.bouw(Bouw(api=NepApi()), {"user_id": "u1"}, "werkgebieden", vandaag=VANDAAG)
    [w] = lijst.rijen
    assert (w.titel, w.sub) == ("Uitstel van betaling", "Wanneer krijgt iemand uitstel?")
    assert w.waarden == {"status": "concept", "bronnen": 4, "peildatum": "2026-11-01", "gewijzigd": "2026-11-20"}
    assert w.doel and w.doel.soort == "werkgebied" and w.doel.id == "wg1"


def test_de_connectors_volgen_de_bronstand_van_de_beurt():
    stand = {"kamerstukken": {"naam": "kamerstukken", "reden": "aan"}, "rechtspraak": {"naam": "rechtspraak", "reden": "gesprek"}}
    lijst = lijsten.bouw(Bouw(), {"bronstand": stand}, "connectors", vandaag=VANDAAG)
    per = {r.id: r.label for r in lijst.rijen}
    assert per["kamerstukken"].tekst == "staat aan" and per["kamerstukken"].toon == "groen"
    assert per["rechtspraak"].tekst == "uit in dit gesprek"
    # Zonder stand: de straat biedt hem niet aan.
    assert per["bekendmakingen"].tekst == "niet op deze omgeving"


def test_de_stand_van_de_graaf():
    lijst = lijsten.bouw(Bouw(), {}, "graaf", vandaag=VANDAAG)
    assert [(r.titel, r.waarden["aantal"]) for r in lijst.rijen] == [
        ("Regelingen", 22), ("Artikelen", 4321), ("Vervallen artikelen", 654), ("Annotatielagen", 17),
        ("Begrippenkaders", 3)]
    assert "importer" in lijst.toelichting
    # De tweede weergave in het paneel: de hele kennisgraaf (bronmodel.lijsten). De andere lijsten hebben er geen.
    assert lijst.graaf == "kennisgraaf"
    assert all(not lijsten.bouw(Bouw(api=NepApi()), {"user_id": "u1"}, n, vandaag=VANDAAG).graaf
               for n in bm.NAMEN if n != "graaf")


def test_een_vervallen_artikel_telt_niet_als_artikel():
    """Een vervallen artikel staat nog in de toestand, maar geldt niet: 1.778 van de 10.435 op acceptatie (29 nov 2026).
    `/graaf` en `/regelingen` tellen het allebei niet als artikel; `/graaf` noemt de vervallen apart."""
    from agent.graph import queries as q

    stand, per_regeling = q.graafstand(), q.artikelen_per_regeling()
    assert q.VERVALLEN_UIT in per_regeling
    assert stand.count(q.VERVALLEN_UIT) == 1
    assert 'bwb:status "vervallen"' in stand.split("?vervallen) WHERE")[1]


@pytest.mark.parametrize("naam", bm.NAMEN)
def test_elke_lijst_heeft_het_contract_en_is_deterministisch(naam):
    b = Bouw(api=NepApi())
    een = lijsten.bouw(b, {"user_id": "u1"}, naam, vandaag=VANDAAG)
    twee = lijsten.bouw(b, {"user_id": "u1"}, naam, vandaag=VANDAAG)
    assert een == twee
    assert Lijst.model_validate(een.model_dump()) == een
    s = bm.soort(naam)
    assert (een.titel, een.eenheid, een.bron, een.peildatum) == (s.titel, s.eenheid, s.bron, "2026-11-28")
    # Elk kenmerk waar een rij een waarde voor heeft, staat in de kop: de werkplek toont alleen wat ze kent.
    sleutels = {k.sleutel for k in een.kenmerken}
    assert all(set(r.waarden) <= sleutels for r in een.rijen)
    assert lijsten.samenvatting(een) == lijsten.samenvatting(twee)
    # Het totaal klopt; een lange lijst (de klassen met omschrijving en vraag) gaat deels mee, binnen de begroting.
    data = json.loads(lijsten.voor_model(een))
    assert data.get("totaal", data["aantal"]) == len(een.rijen) and data["volledig"] == (data["aantal"] == len(een.rijen))


def test_de_lijst_voor_het_model_past_binnen_de_begroting():
    """Acceptatie, 30 nov 2026: 63 regelingen gaven 12.002 tekens, en de vervolgvraag kreeg een fout in plaats van de
    lijst. Zonder herhaling (het BWB-id als waarde, het graafadres van het id) past ze; is ze dan nog te lang, dan de
    eerste rijen met `volledig: false` en het totaal."""
    from bronmodel.lijsten import LijstRij, RijDoel
    from agent.resultaat import BUDGET

    lijst = lijsten.bouw(Bouw(), {}, "regelingen", vandaag=VANDAAG)
    rij = json.loads(lijsten.voor_model(lijst))["resultaten"][1]
    assert rij["id"] == "BWBR0004770" and "bwb_id" not in rij and "node" not in rij and rij["artikelen"] == 120
    veel = lijst.model_copy(update={"rijen": [
        LijstRij(id=f"BWBR{i:07d}", titel=f"Regeling met een lange naam nummer {i}", sub="Afk, Afk 2",
                 waarden={"bwb_id": f"BWBR{i:07d}", "soort": "ministeriele-regeling", "artikelen": i,
                          "geldig": "2026-01-01"}, doel=RijDoel(soort="bron", id=f"urn:bwb:BWBR{i:07d}"))
        for i in range(200)]})
    tekst = lijsten.voor_model(veel)
    data = json.loads(tekst)
    assert len(tekst) <= BUDGET and data["volledig"] is False and data["totaal"] == 200 and 0 < data["aantal"] < 200


def test_de_tekst_is_een_vaste_zin():
    lijst = lijsten.bouw(Bouw(), {}, "regelingen", vandaag=VANDAAG)
    assert lijsten.samenvatting(lijst) == "Regelingen in de kennisgraaf: 2 regelingen. De lijst staat naast het gesprek."


# --- in de keten ----------------------------------------------------------------------------------------------------

def _beurt(actie: str, graph=None, api=None):
    from agent.agent import answer_stream

    llm = FakeLLM([])

    async def run():
        return [e async for e in answer_stream(f"/{actie}", settings=make_settings(), llm=llm, graph=graph or Graaf(),
                                               actie=actie, user_id="u1",
                                               agent_api=(lambda s, u: api) if api else None)]
    return asyncio.run(run()), llm


@pytest.mark.parametrize("naam", bm.NAMEN)
def test_de_route_bouwt_de_lijst_zonder_model(naam):
    events, llm = _beurt(naam, api=NepApi())
    assert llm.calls == [], "geen model: de actie kiest de lijst, de code bouwt haar"
    [ev] = [e for e in events if e["type"] == "lijst"]
    lijst = Lijst.model_validate(ev["lijst"])
    assert lijst.soort == naam
    tekst = "".join(e["content"] for e in events if e["type"] == "token")
    assert tekst == lijsten.samenvatting(lijst)
    uitvoering = [e for e in events if e["type"] == "tool_execution" and e["tool"] == bm.soort(naam).toolnaam]
    assert {e["phase"] for e in uitvoering} == {"start", "end"}
    assert not [e for e in events if e["type"] == "error"]


def test_dezelfde_vraag_geeft_dezelfde_lijst_en_tekst():
    a, _ = _beurt("regelingen")
    b, _ = _beurt("regelingen")
    lijst = [[e for e in x if e["type"] == "lijst"][0] for x in (a, b)]
    assert lijst[0] == lijst[1]
    assert [e for e in a if e["type"] == "token"] == [e for e in b if e["type"] == "token"]


def test_zonder_graaf_een_vaste_zin_en_geen_model():
    class Kapot(FakeGraph):
        def sparql(self, query: str) -> str:
            raise RuntimeError("graaf weg")

    events, llm = _beurt("regelingen", graph=Kapot())
    assert llm.calls == []
    assert not [e for e in events if e["type"] == "lijst"], "geen halve lijst"
    tekst = "".join(e["content"] for e in events if e["type"] == "token")
    assert "kon ik nu niet ophalen" in tekst


class _GraafZonderKaders(Graaf):
    """Zonder werkgebied bestaat het begrippenregister niet, en de GraphDB-MCP weigert elke query die het noemt
    (acceptatie, 30 nov 2026: `/graaf` toonde toen overal 0)."""

    def __init__(self, kapot: str = "") -> None:
        super().__init__()
        self.kapot = kapot

    def _antwoord(self, q: str) -> str:
        if "urn:wa:graph:register:begrippen" in q:
            return "The following IRIs are not used in the data stored in GraphDB: urn:wa:graph:register:begrippen"
        if self.kapot and f"?{self.kapot}" in q:
            return "Error: timeout"
        for naam, waarde in (("regelingen", "22"), ("artikelen", "4321"), ("vervallen", "654"), ("lagen", "17")):
            if f"SELECT ?{naam} WHERE" in q:
                return _tsv([naam], [[waarde]])
        return ""


def test_zonder_begrippenregister_telt_de_graaf_per_telling():
    lijst = lijsten.bouw(Bouw(graph=_GraafZonderKaders()), {}, "graaf", vandaag=VANDAAG)
    assert [(r.id, r.waarden["aantal"]) for r in lijst.rijen] == [
        ("regelingen", 22), ("artikelen", 4321), ("vervallen", 654), ("lagen", 17), ("kaders", 0)]


def test_een_andere_fout_is_onbekend_en_geen_stille_nul():
    lijst = lijsten.bouw(Bouw(graph=_GraafZonderKaders(kapot="lagen")), {}, "graaf", vandaag=VANDAAG)
    per = {r.id: r.waarden["aantal"] for r in lijst.rijen}
    assert per["lagen"] == lijsten.ONBEKEND and per["regelingen"] == 22 and per["kaders"] == 0


def test_de_documenten_zijn_de_bijlagen_van_het_gesprek():
    """`/documenten` (ADR-019): wat Lex in dit gesprek kan lezen, uit de bijlagen van de beurt; een rij opent het
    document naast het gesprek. Zonder bijlage zegt de toelichting hoe je er een toevoegt."""
    bijlagen = [{"id": "d1", "titel": "Werkinstructie", "bestandsnaam": "werkinstructie.pdf", "paginas": 3,
                 "status": "klaar", "beelden": {"met_beeld": [2], "alleen_beeld": [2]}},
                {"id": "d2", "titel": "memo", "bestandsnaam": "memo.docx", "paginas": 1, "status": "klaar",
                 "eenheid": "blok"}]
    lijst = lijsten.bouw(Bouw(), {"bijlagen": bijlagen}, "documenten", vandaag=VANDAAG)
    een, twee = lijst.rijen
    assert (een.titel, een.waarden) == ("Werkinstructie", {"soort": "PDF", "omvang": "3 pagina's",
                                                           "afbeeldingen": "afbeeldingen op p. 2, p. 2 is alleen beeld"})
    assert twee.waarden == {"soort": "Word", "omvang": "1 blok"}
    # Een document dat in het werkgebied van het gesprek gedeeld is (ADR-019 fase 5, 5e), zegt dat.
    gedeeld = lijsten.bouw(Bouw(), {"bijlagen": [{**bijlagen[1], "gedeeld": True}]}, "documenten", vandaag=VANDAAG)
    assert gedeeld.rijen[0].waarden["gedeeld"] == "gedeeld in het werkgebied"
    assert een.doel and (een.doel.soort, een.doel.id) == ("document", "d1") and een.label.tekst == "klaar"
    assert "geen wettekst" in lijst.toelichting
    leeg = lijsten.bouw(Bouw(), {}, "documenten", vandaag=VANDAAG)
    assert not leeg.rijen and "paperclip" in leeg.toelichting


def test_de_documentenlijst_heeft_een_eigen_toolnaam():
    """`lijst_documenten` is al de documenttool van Lex: het spoor van de lijst heet anders."""
    from agent.nodes.lijst import tool_van
    assert tool_van("documenten") == "lijst_bijlagen" and tool_van("regelingen") == "lijst_regelingen"


# --- de controle zwijgt bij een lijst uit code -----------------------------------------------------------------------

def test_een_lijst_uit_code_draagt_door_code_op_het_grounding_event():
    """Een lijst beweert niets: het grounding-event zegt dat de tekst uit de code komt, zodat de werkplek er geen melding
    "noemt geen vindplaats" onder zet (acceptatie 3 dec 2026: onder `/regelingen`, `/graaf` en `/documenten`)."""
    events, _ = _beurt("regelingen")
    grounding, = [e for e in events if e["type"] == "grounding"]
    assert grounding["door"] == "code"
    assert grounding["niveau"] == "onbepaald", "zonder controle is er niets getoetst; geen goedkeuring"


def test_ook_de_vaste_zin_bij_een_storing_komt_uit_code():
    class Kapot(FakeGraph):
        def sparql(self, query: str) -> str:
            raise RuntimeError("graaf weg")

    events, _ = _beurt("regelingen", graph=Kapot())
    grounding, = [e for e in events if e["type"] == "grounding"]
    assert grounding["door"] == "code"


def test_een_lijst_erft_het_oordeel_van_de_vorige_beurt_niet(tmp_path):
    """De lijstroute slaat `verify` over: het oordeel van een eerdere vraag in hetzelfde gesprek bleef anders staan."""
    from agent.agent import answer_stream
    from fakes import response, text_block

    settings = make_settings(checkpoint_db_path=str(tmp_path / "cp.db"))
    vreemd = "Zie urn:bwb:BWBR0009999:artikel:1."
    llm = FakeLLM([response([text_block(vreemd)], "end_turn")] * 2)

    async def run(vraag: str, model, **kw):
        return [e async for e in answer_stream(vraag, "gesprek-lijst", settings=settings, llm=model, graph=Graaf(),
                                               user_id="u1", **kw)]

    eerst = asyncio.run(run("Wat zegt artikel 1?", llm))
    vorig, = [e for e in eerst if e["type"] == "grounding"]
    assert vorig["unsupported"], "de eerste beurt noemt een vindplaats die niet is opgehaald"
    lijst = asyncio.run(run("/regelingen", FakeLLM([]), actie="regelingen"))
    grounding, = [e for e in lijst if e["type"] == "grounding"]
    assert grounding["unsupported"] == [] and grounding["grounded"] is True
    assert grounding["niveau"] == "onbepaald" and grounding["door"] == "code"


def test_antwoord_uit_code_is_een_regel_op_de_vorm():
    from agent.nodes.antwoord import antwoord_uit_code

    assert antwoord_uit_code({"lijst_route": "graaf"})
    assert antwoord_uit_code({"antwoord": {"blokken": [{"soort": "stukken"}]}})
    assert antwoord_uit_code({"antwoord": {"blokken": [{"soort": "leemte"}]}})
    assert not antwoord_uit_code({"antwoord": {"blokken": [{"soort": "stukken"}, {"soort": "toelichting"}]}}), \
        "een zin van het model telt"
    assert not antwoord_uit_code({"answer": "Vrije tekst van het model."})
    assert not antwoord_uit_code({"antwoord": {"blokken": []}})
