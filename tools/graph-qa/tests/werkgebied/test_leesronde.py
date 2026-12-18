"""De leesronde (plan methode-gaten fase 5e, G12): het plan uit code, de begrenzing, het filter op gelezen én geciteerd,
de toewijzing aan een lezing en het vastleggen langs de route van 5d. Lex kiest geen lezing en vinkt niets af."""
from __future__ import annotations

import asyncio
import json

import pytest

from agent import leesronde as lr
from agent import subagent as sub
from agent.models import LEESRONDE_ACTIES, Onderwerp

ECLI = "ECLI:NL:HR:2023:563"
KST = "kst-35496-3"
GELEZEN_PASSAGE = "De ontvanger kan uitstel van betaling verlenen wanneer de belastingschuldige daarom vraagt."


def _punt(toetsen: list[dict], lezingen: list[dict] | None = None) -> dict:
    return {"id": "p1", "status": "open", "inhoud": {
        "vraag": "Telt een betalingsregeling als uitstel?",
        "lezingen": lezingen if lezingen is not None else [
            {"label": "A", "omschrijving": "Ja, een regeling is uitstel.",
             "grondslag": [{"soort": "bron", "id": "urn:bwb:BWBR0004770:artikel:25:lid:1", "label": "Iw 1990"}]},
            {"label": "B", "omschrijving": "Nee, alleen een besluit is uitstel.", "grondslag": []}],
        "te_toetsen": toetsen}}


def _toets(bronsoort: str, getoetst: bool = False) -> dict:
    return {"bronsoort": bronsoort, "omschrijving": f"lees {bronsoort}", "getoetst": getoetst, "uitkomst": ""}


# -- het plan --------------------------------------------------------------------------------------------------------

def test_per_open_toets_aan_wetsgeschiedenis_of_rechtspraak_een_subagent_met_de_grondslag_als_vertrekpunt():
    plan = lr.plan_open_punt(_punt([_toets("wetsgeschiedenis"), _toets("jurisprudentie"), _toets("beleid")]), "w1")
    assert [(t.profiel, t.bronsoort, t.toets) for t in plan.taken] == [
        ("wetsgeschiedenis_lezen", "wetsgeschiedenis", 0), ("rechtspraak_lezen", "jurisprudentie", 1)]
    assert plan.buiten == ["het beleid"] and plan.reden == ""
    o = plan.taken[0].opdracht
    assert "BWBR0004770, artikel 25, lid 1" in o.bronnen
    assert "Lezing A" in o.onderwerp and "Lezing B" in o.onderwerp
    assert "lezing <label>" in o.oplevering and "Kies zelf geen lezing" in o.oplevering
    assert plan.meta == {"soort": "open_punt", "werkgebied_id": "w1", "punt_id": "p1", "lezingen": ["A", "B"],
                         "vraag": "Telt een betalingsregeling als uitstel?",
                         "lezing_regels": ["Lezing A: Ja, een regeling is uitstel.",
                                           "Lezing B: Nee, alleen een besluit is uitstel."]}


def test_hoogstens_drie_per_open_punt_en_het_plan_zegt_wat_erbuiten_valt():
    plan = lr.plan_open_punt(_punt([_toets("jurisprudentie")] * 4 + [_toets("wetsgeschiedenis", getoetst=True)]), "w1")
    assert len(plan.taken) == lr.MAX_PER_PUNT == 3
    assert any("boven de grens van 3" in b for b in plan.buiten)
    regels = lr.toelichting(plan)
    assert lr.begroting(plan, {"rechtspraak_lezen": 300_000}) == 900_000
    assert not any("tokens" in r for r in regels), "het ene getal zet de startkaart (meting 18 dec 2026)"
    assert any(r.startswith("Buiten dit plan:") for r in regels)
    assert "ik kies geen lezing en vink niets af" in regels[-1]


@pytest.mark.parametrize("toetsen,woord", [
    ([], "niets te toetsen"),
    ([_toets("wetsgeschiedenis", getoetst=True)], "al getoetst"),
    ([_toets("beleid"), _toets("literatuur")], "de literatuur of het beleid"),
])
def test_zonder_passende_open_toets_geen_plan_maar_de_reden(toetsen, woord):
    plan = lr.plan_open_punt(_punt(toetsen), "w1")
    assert not plan.taken and woord in plan.reden


def test_een_begrip_zonder_dragende_passage_geeft_geen_plan_en_met_passage_twee_subagents():
    begrip = {"id": "b1", "inhoud": {"naam": "uitstel van betaling"}, "koppelingen": [
        {"beoordeling": "afgewezen", "bron_iri": "urn:bwb:BWBR0004770:artikel:25", "bewijs": {"tekst": "x"}}]}
    assert "geen dragende passage" in lr.plan_begrip(begrip, "w1").reden
    begrip["koppelingen"].append({"beoordeling": "bevestigd", "bron_iri": "urn:bwb:BWBR0004770:artikel:25:lid:1",
                                  "bewijs": {"tekst": "uitstel van betaling", "vindplaats": "art. 25 lid 1"}})
    plan = lr.plan_begrip(begrip, "w1")
    assert [t.profiel for t in plan.taken] == ["wetsgeschiedenis_lezen", "rechtspraak_lezen"]
    assert plan.meta["soort"] == "begrip" and "artikel 25, lid 1" in plan.taken[0].opdracht.bronnen


# -- de ingang -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("vraag,soort,verwacht", [
    ("Onderbouw de lezingen", "", True),
    ("Zoek de wetsgeschiedenis bij dit open punt", "", True),
    ("zoek de rechtspraak", "open_punt", True),
    ("zoek de rechtspraak", "", False),
    ("Zoek de interpretatie van dit begrip", "begrip", True),
    ("Zoek de interpretatie van dit begrip", "", False),
    ("Wat zegt de wetsgeschiedenis over artikel 25 van de Invorderingswet 1990?", "open_punt", False),
])
def test_de_ingang_in_tekst_alleen_in_de_vaste_vormen(vraag, soort, verwacht):
    assert lr.is_leesrondevraag(vraag, soort) is verwacht


def test_de_acties_en_het_onderwerp_open_punt():
    assert LEESRONDE_ACTIES == ("lezingen_onderbouwen", "interpretatie_zoeken")
    assert Onderwerp(soort="open_punt", werkgebied_id="w1", id="p1").soort == "open_punt"
    with pytest.raises(ValueError):
        Onderwerp(soort="open_punt", werkgebied_id="w1")


# -- van rapport naar onderbouwing ------------------------------------------------------------------------------------

def _leestool(ident: str, **stuk) -> tuple[str, str]:
    tool = "get_uitspraak" if ident.startswith("ECLI") else "get_kamerstuk"
    return tool, json.dumps({"status": "ok", "volledig": True, "aantal": 1, "stuk": {"id": ident, "label": ident, **stuk},
                             "resultaten": [{"nr": 1, "tekst": GELEZEN_PASSAGE}]})


def _kind(blokken: list[dict], bevindingen: str, trace: list[tuple[str, str]]) -> dict:
    return {"rapport": {"status": "klaar", "bevindingen": bevindingen}, "source_trace": trace,
            "antwoord": {"blokken": blokken}}


def _extern(ident: str, tekst: str = GELEZEN_PASSAGE) -> dict:
    return {"soort": "extern", "id": ident, "label": ident, "passages": [{"nr": 1, "tekst": tekst}]}


def test_alleen_gelezen_en_geciteerd_wordt_een_interpretatiebron_met_passage_en_instantie_uit_de_metadata():
    kind = _kind([_extern(ECLI), _extern(KST), _extern("ECLI:NL:HR:2020:1")],
                 f"{ECLI} lezing A: de Hoge Raad ziet een regeling als uitstel.\n"
                 f"{KST} geen lezing: de memorie noemt het punt.\nECLI:NL:HR:2020:1 lezing B: anders.",
                 [_leestool(ECLI, orgaan="Hoge Raad"), _leestool(KST)])
    bronnen, niet = lr.vondsten(kind, ["A", "B"])
    assert [(b["lezing"], b["bron"]["soort"], b["bron"]["vindplaats"]) for b in bronnen] == [
        ("A", "jurisprudentie", ECLI), ("", "wetsgeschiedenis", KST)]
    hr = bronnen[0]["bron"]
    assert hr["passage"] == GELEZEN_PASSAGE and hr["instantie"] == "Hoge Raad" and "onherroepelijk" not in hr
    assert "de Hoge Raad ziet een regeling als uitstel" in hr["duiding"]
    assert "instantie" not in bronnen[1]["bron"]
    assert niet == ["ECLI:NL:HR:2020:1: niet gelezen, alleen aangewezen"]


def test_een_passage_met_alleen_een_kopregel_telt_niet():
    kind = _kind([_extern(ECLI, "HOGE RAAD DER NEDERLANDEN")], f"{ECLI} lezing A: x", [_leestool(ECLI)])
    bronnen, niet = lr.vondsten(kind, ["A"])
    assert not bronnen and "geen passage met inhoud" in niet[0]


@pytest.mark.parametrize("bevindingen,verwacht", [
    (f"{ECLI} lezing A: steunt A.", "A"),
    (f"{ECLI} lezing 'B': steunt B.", "B"),
    (f"{ECLI} geen lezing: over het punt.", ""),
    (f"{ECLI} lezing A en lezing B: beide.", ""),
    (f"{ECLI} lezing C: onbekend.", ""),
    (f"{KST} lezing A: ander stuk.\n{ECLI}: zonder lezing.", ""),
])
def test_de_toewijzing_alleen_bij_precies_een_bekende_lezing(bevindingen, verwacht):
    assert lr.toewijzing(bevindingen, ECLI, [ECLI, KST], ["A", "B"])[0] == verwacht


def test_staat_het_id_midden_in_een_zin_dan_de_hele_zin_nooit_een_staart():
    # Meting leesronde 8 dec 2026: een subagent die `niet_gelukt` was, volgde de vorm niet, en de duiding begon met
    # ", dossier 26219, datum 1998-09-29) bevat …".
    bev = (f"Ik las twee stukken. De memorie van toelichting (Kamerstukken II 1998/99, {KST}, dossier 26219, datum "
           "1998-09-29) bevat de algemene toelichting op de wet. Over het artikel zelf vond ik niets.\nVerder niets.")
    lezing, duiding = lr.toewijzing(bev, KST, [KST, ECLI], ["A", "B"])
    assert lezing == ""
    assert duiding.startswith("De memorie van toelichting (Kamerstukken II 1998/99,") and duiding.endswith("op de wet.")
    assert "Over het artikel" not in duiding
    # De vaste vorm, ook met een opsommingsteken ervoor, blijft de rest van de regel na het id.
    assert lr.toewijzing(f"- **{KST}** lezing A: steunt A.", KST, [KST], ["A", "B"]) == ("A", "lezing A: steunt A.")


def test_een_lezing_in_de_zin_rond_het_id_telt_ook_buiten_de_vaste_vorm():
    bev = f"Samengevat: {KST} steunt lezing B, want de wetgever noemt het uitstel. Nog iets over lezing A."
    assert lr.toewijzing(bev, KST, [KST], ["A", "B"]) == (
        "B", f"Samengevat: {KST} steunt lezing B, want de wetgever noemt het uitstel.")


def test_alineas_die_niet_op_elkaar_volgen_krijgen_een_sprong_in_de_passage():
    # In de geest van toets_passage.py (meting leesronde 8 dec 2026): de passage legt de alinea's naast het stuk, en
    # elk stuk tussen twee sprongen moet aaneengesloten in de bron staan.
    stuk = {n: f"Alinea {n} van het stuk met eigen inhoud over uitstel." for n in range(1, 600)}
    passages = [{"nr": n, "tekst": stuk[n]} for n in (189, 190, 191, 192, 193, 476, 562)]
    passage = lr.passage_met_sprongen(passages)
    reeksen = passage.split(lr.SPRONG)
    assert len(reeksen) == 3
    for reeks, nrs in zip(reeksen, [range(189, 194), [476], [562]], strict=True):
        assert reeks == " ".join(stuk[n] for n in nrs)
    # Een weggevallen kopregel tussen twee alinea's is ook een sprong; één alinea heeft er geen.
    met_kop = [{"nr": 1, "tekst": stuk[1]}, {"nr": 2, "tekst": "HOOFDSTUK 2"}, {"nr": 3, "tekst": stuk[3]}]
    assert lr.passage_met_sprongen(met_kop) == stuk[1] + lr.SPRONG + stuk[3]
    assert lr.passage_met_sprongen([{"nr": 7, "tekst": stuk[7]}]) == stuk[7]


def test_de_onderbouwing_draagt_de_passage_met_sprongen():
    blok = {"soort": "extern", "id": KST, "label": KST, "passages": [
        {"nr": 1, "tekst": GELEZEN_PASSAGE}, {"nr": 2, "tekst": "En de ontvanger beslist daar binnen een maand op."},
        {"nr": 9, "tekst": "Elders in de memorie staat iets anders over de termijn."}]}
    bronnen, _ = lr.vondsten(_kind([blok], f"{KST} geen lezing: het punt.", [_leestool(KST)]), ["A"])
    assert bronnen[0]["bron"]["passage"] == (GELEZEN_PASSAGE + " En de ontvanger beslist daar binnen een maand op."
                                             + lr.SPRONG + "Elders in de memorie staat iets anders over de termijn.")


def test_de_opdracht_vraagt_de_vorm_van_de_toewijzing_ook_bij_niet_gelukt():
    assert "niet_gelukt" in lr.TOEWIJZING_AANWIJZING
    o = lr.plan_open_punt(_punt([_toets("wetsgeschiedenis")]), "w1").taken[0].opdracht
    assert o.oplevering == lr.TOEWIJZING_AANWIJZING


def test_de_startkaart_maakt_alleen_van_het_getal_punten():
    kaart = sub.startkaart("d1", [{"titel": "x", "profiel": "rechtspraak_lezen"}], 1_234_567, 2)
    assert "~1.234.567 tokens samen, een kwart van wat je" in kaart["toelichting"]
    assert sub.getal(600000) == "600.000"


# -- vastleggen --------------------------------------------------------------------------------------------------------

class _Api:
    def __init__(self, weiger: int = 0):
        self.onderbouwd: list[tuple[str, str, dict]] = []
        self.kaart: list[tuple[str, object]] = []
        self.weiger = weiger

    async def onderbouw_open_punt(self, wid, pid, invoer):
        from agent.wetsanalyse_api import WetsanalyseApiFout
        if self.weiger:
            raise WetsanalyseApiFout("nee", status=self.weiger)
        self.onderbouwd.append((wid, pid, invoer))
        return {}

    async def start_kaart_run(self, wid, bid, actie):
        self.kaart.append(("start", actie))
        return {"id": "r1", "invoer_id": "i1", "status": "wacht", "nieuw": True}

    async def haal_kaartrun(self, wid, bid, rid):
        return {"invoer_id": "i1"}

    async def meld_kaart_loopt(self, wid, bid, rid):
        self.kaart.append(("loopt", rid))

    async def zet_kaart_uitkomst(self, wid, bid, rid, uitkomst):
        self.kaart.append(("uitkomst", uitkomst))


META = {"soort": "open_punt", "werkgebied_id": "w1", "punt_id": "p1", "lezingen": ["A", "B"]}


def test_vastleggen_per_lezing_langs_de_route_van_5d_en_de_tekst_kiest_niets():
    kind = _kind([_extern(ECLI), _extern(KST)], f"{ECLI} lezing A: steunt A.\n{KST} geen lezing: het punt.",
                 [_leestool(ECLI, orgaan="Hoge Raad"), _leestool(KST)])
    api = _Api()
    tekst = asyncio.run(lr.leg_vast(api, META, [kind]))
    assert [(w, p, i["lezing"], [b["vindplaats"] for b in i["bronnen"]]) for w, p, i in api.onderbouwd] == [
        ("w1", "p1", "A", [ECLI]), ("w1", "p1", "", [KST])]
    assert "bij lezing A" in tekst and "bij het punt" in tekst and "beslis jij" in tekst


def test_zonder_iets_gelezen_en_geciteerd_wordt_er_niets_vastgelegd():
    api = _Api()
    tekst = asyncio.run(lr.leg_vast(api, META, [_kind([_extern(ECLI)], "", [])]))
    assert not api.onderbouwd and "niets toegevoegd" in tekst


def test_een_weigering_van_de_api_staat_in_de_tekst():
    kind = _kind([_extern(ECLI)], f"{ECLI} lezing A: x", [_leestool(ECLI)])
    tekst = asyncio.run(lr.leg_vast(_Api(weiger=422), META, [kind]))
    assert "Vastleggen lukte niet" in tekst and "422" in tekst


def test_bij_een_begrip_een_voorstel_interpretatie_per_bron():
    kind = _kind([_extern(KST)], f"{KST}: de memorie legt het begrip uit.", [_leestool(KST)])
    api = _Api()
    meta = {"soort": "begrip", "werkgebied_id": "w1", "begrip_id": "b1", "naam": "uitstel"}
    tekst = asyncio.run(lr.leg_vast(api, meta, [kind]))
    assert api.kaart[0] == ("start", "interpretatie") and api.kaart[1] == ("loopt", "r1")
    [voorstel] = api.kaart[2][1]["voorstellen"]
    assert voorstel["veld"] == "interpretatie" and voorstel["aandacht"] == "geel"
    assert voorstel["interpretatiebron"]["vindplaats"] == KST and "lezing" not in voorstel["interpretatiebron"]
    assert "begripskaart" in tekst


# -- de bevestiging ----------------------------------------------------------------------------------------------------

class _PlanApi:
    def __init__(self):
        self.delegatie: dict = {}
        self.wijzigingen: list[dict] = []

    async def budget_toegestaan(self):
        return True, {"resterend": 1_000_000, "actief": True}

    async def start_delegatie(self, invoer):
        self.delegatie = {"id": "d1", "soort": "subagent", "status": "wacht", "plan": invoer["plan"], "uitkomst": {}}
        return self.delegatie

    async def haal_delegatie(self, did):
        return self.delegatie

    async def wijzig_delegatie(self, did, wijziging):
        self.wijzigingen.append(wijziging)
        raise RuntimeError("stop hier")


def test_een_leesplan_met_een_taak_draagt_waar_het_landt_en_mag_starten():
    plan = lr.plan_open_punt(_punt([_toets("jurisprudentie")]), "w1")
    api = _PlanApi()
    tekst, kaart = asyncio.run(sub.plan_klaar({"user_id": "u"}, [(t.profiel, t.opdracht) for t in plan.taken],
                                              settings=None, api=api, leesronde=plan.meta,
                                              schatting=lr.toelichting(plan),
                                              begroting=lr.begroting(plan, {"rechtspraak_lezen": 300_000})))
    assert api.delegatie["plan"]["leesronde"] == plan.meta
    assert kaart["vraag"] == "Zal ik deze subagent aan het werk zetten?"
    assert kaart["toelichting"].count("tokens") == 1, "de kaart noemt één getal (meting 18 dec 2026)"
    assert "schatting" not in kaart["toelichting"] and "**1** subagent" in tekst
    # Eén taak start alleen met een leesronde: zonder valt het plan af (zoals altijd bij meer subagents).
    with pytest.raises(RuntimeError, match="stop hier"):
        asyncio.run(sub.voer_plan_uit({}, "d1", lambda _e: None, settings=None, kinderen=None, gestopt=lambda: False,
                                      api=api))
    api.delegatie["plan"] = {k: v for k, v in api.delegatie["plan"].items() if k != "leesronde"}
    assert asyncio.run(sub.voer_plan_uit({}, "d1", lambda _e: None, settings=None, kinderen=None,
                                         gestopt=lambda: False, api=api)) == ([], sub.AL_BEANTWOORD)


# -- de nodes ----------------------------------------------------------------------------------------------------------

class _NodeApi(_PlanApi, _Api):
    def __init__(self, punt: dict | None = None, status: int = 0):
        _PlanApi.__init__(self)
        _Api.__init__(self)
        self.punt = punt or _punt([_toets("wetsgeschiedenis"), _toets("jurisprudentie")])
        self.status = status

    async def haal_open_punt(self, wid, pid):
        if self.status:
            from agent.wetsanalyse_api import WetsanalyseApiFout
            raise WetsanalyseApiFout("weg", status=self.status)
        return self.punt

    async def haal_begrip(self, wid, bid):
        return {"id": bid, "inhoud": {"naam": "uitstel"}, "koppelingen": []}

    async def aclose(self):
        pass


def _node(monkeypatch, api, onderwerp: dict | None) -> tuple[dict, list[dict]]:
    from types import SimpleNamespace

    from agent.nodes import delegatie_plan

    events: list[dict] = []
    monkeypatch.setattr(delegatie_plan, "get_stream_writer", lambda: events.append)
    b = SimpleNamespace(settings=None, loop=None, agent_api=lambda *_a: api)
    state = {"user_id": "u", "werkgebied_id": "w1", **({"onderwerp": onderwerp} if onderwerp else {})}
    return delegatie_plan.leesronde_plan_node(b, state), events


def test_de_node_legt_het_leesplan_voor_met_de_bevestiging(monkeypatch):
    api = _NodeApi()
    upd, events = _node(monkeypatch, api, {"soort": "open_punt", "werkgebied_id": "w1", "id": "p1"})
    [kaart] = [e["vraagkaart"] for e in events if e["type"] == "vraagkaart"]
    assert kaart["stap"] == "sa_start" and "2 subagents" in kaart["vraag"] and "Buiten dit plan" not in kaart["toelichting"]
    assert api.delegatie["plan"]["leesronde"]["punt_id"] == "p1" and "bevestigt" in upd["answer"]


@pytest.mark.parametrize("onderwerp,status,woord", [
    (None, 0, "*Onderbouw de lezingen*"),
    ({"soort": "open_punt", "werkgebied_id": "w1", "id": "p1"}, 404, "vind ik niet"),
    ({"soort": "open_punt", "werkgebied_id": "w1", "id": "p1"}, 503, "haperde"),
    ({"soort": "begrip", "werkgebied_id": "w1", "id": "b1"}, 0, "geen dragende passage"),
])
def test_de_node_zonder_plan_zegt_waarom_en_start_niets(monkeypatch, onderwerp, status, woord):
    api = _NodeApi(status=status)
    upd, events = _node(monkeypatch, api, onderwerp)
    assert woord in upd["answer"] and not api.delegatie and not any(e["type"] == "vraagkaart" for e in events)



def test_een_weggevallen_verbinding_is_een_storing_en_geen_afgebroken_beurt(monkeypatch):
    """Review dec 2026, GK8: ook een `httpx.TransportError` wordt de vaste storingszin."""
    import httpx

    from agent.nodes.delegatie_plan import STORING

    class Weg(_NodeApi):
        async def haal_open_punt(self, wid, pid):
            raise httpx.ConnectError("weg")

    api = Weg()
    upd, events = _node(monkeypatch, api, {"soort": "open_punt", "werkgebied_id": "w1", "id": "p1"})
    assert upd["answer"] == STORING and not api.delegatie

def test_na_de_ronde_legt_de_code_vast_en_schrijft_de_centrale_agent_geen_bundel(monkeypatch):
    from types import SimpleNamespace

    from agent.nodes import subagent_vervolg as vervolg

    kind = _kind([_extern(ECLI)], f"{ECLI} lezing B: steunt B.", [_leestool(ECLI, orgaan="Hoge Raad")])
    api = _NodeApi()

    async def verwerk(_b, _state, _stuur):
        return {"paren": [(sub.Afloop(profiel="rechtspraak_lezen", delegatie_id="d1"), kind)], "leesronde": META}

    monkeypatch.setattr(vervolg, "_verwerk", verwerk)
    monkeypatch.setattr(vervolg, "get_stream_writer", lambda: (lambda _e: None))
    b = SimpleNamespace(kinderen=object(), settings=SimpleNamespace(legt_zelf_vast=True), loop=None, stop_check=None,
                        agent_api=lambda *_a: api)
    upd = vervolg.subagent_vervolg_node(b, {"user_id": "u", "intake_actie": {"intake_id": "sa-d1", "stap": "sa_start"}})
    assert [(i["lezing"], i["bronnen"][0]["instantie"]) for _w, _p, i in api.onderbouwd] == [("B", "Hoge Raad")]
    assert "bij lezing B" in upd["answer"] and vervolg.route_na_vervolg(None, upd) == "einde"
    assert "rapporten" not in upd and upd["subagenten"][0]["profiel"] == "rechtspraak_lezen"

    # Stopte een kind op zijn grens met iets open, dan staat het aanbod "Zal ik verder lezen?" onder de tekst.
    events: list[dict] = []
    monkeypatch.setattr(vervolg, "get_stream_writer", lambda: events.append)
    begrensd = sub.Afloop(profiel="rechtspraak_lezen", delegatie_id="d1", uitkomst="niet_gelukt", aanbod=True,
                          vragen=[{"tekst": "Zal ik verder lezen?", "opties": ["Ja", "Nee"]}])

    async def verwerk_begrensd(_b, _state, _stuur):
        return {"paren": [(begrensd, kind)], "leesronde": META}

    monkeypatch.setattr(vervolg, "_verwerk", verwerk_begrensd)
    upd = vervolg.subagent_vervolg_node(b, {"user_id": "u", "intake_actie": {"intake_id": "sa-d1", "stap": "sa_start"}})
    kaarten = [e["vraagkaart"] for e in events if e["type"] == "vraagkaart"]
    assert [(k["vraag"], k["toelichting"]) for k in kaarten] == [("Zal ik verder lezen?", sub.AANBOD_TOELICHTING)]
    assert upd["subagenten"][0]["aanbod"] is True
    monkeypatch.setattr(vervolg, "_verwerk", verwerk)
    monkeypatch.setattr(vervolg, "get_stream_writer", lambda: (lambda _e: None))

    # Haperde de api, dan zegt de tekst waar de rapporten staan.
    async def weg(*_a, **_k):
        from agent.wetsanalyse_api import WetsanalyseApiFout
        raise WetsanalyseApiFout("weg", status=503)

    monkeypatch.setattr(lr, "leg_vast", weg)
    upd = vervolg.subagent_vervolg_node(b, {"user_id": "u", "intake_actie": {"intake_id": "sa-d1", "stap": "sa_start"}})
    assert upd["answer"] == vervolg.LEESRONDE_STORING


def test_een_open_punt_als_onderwerp_van_vraag_lex_toont_lezingen_en_wat_open_staat():
    from agent import onderwerp

    api = _NodeApi(punt=_punt([_toets("jurisprudentie"), _toets("beleid", getoetst=True)]))
    blok = asyncio.run(onderwerp.haal(api, {"soort": "open_punt", "werkgebied_id": "w1", "id": "p1"}))
    assert "Open punt: \"Telt een betalingsregeling als uitstel?\"" in blok and "- A: Ja, een regeling is uitstel." in blok
    assert "- jurisprudentie: lees jurisprudentie" in blok and "beleid" not in blok
    assert "Lex kiest geen lezing" in blok


def test_een_id_is_geen_voorvoegsel_van_een_ander_id():
    """Review graph-qa punt 10: `kst-35925-3` mag niet in `kst-35925-30` gevonden worden, anders krijgt het stuk de
    lezing van het andere stuk, en het andere stuk breekt de tekst over dit stuk niet af."""
    bevindingen = ("kst-35925-30: steunt lezing A.\n"
                   "kst-35925-3: steunt lezing B; zie ook kst-35925-30 voor de achtergrond.")
    assert lr.toewijzing(bevindingen, "kst-35925-3", ["kst-35925-30"], ["A", "B"])[0] == "B"
    assert lr.toewijzing(bevindingen, "kst-35925-30", ["kst-35925-3"], ["A", "B"])[0] == "A"
    # Een id dat alleen als deel van een ander id voorkomt, staat er niet.
    assert lr.toewijzing("kst-35925-30: lezing A.", "kst-35925-3", [], ["A"]) == ("", "")


# -- de fixronde na de nameting van 9 dec 2026 --------------------------------------------------------------------------

#: Hoe het kind `niet_gelukt` schreef in de nameting: het id midden in vrije tekst, geen lezing en geen 'geen lezing'.
VRIJ = (f"Ik las paragraaf 7.8 van de memorie van toelichting ({KST}), die het punt behandelt. De toelichting bij het "
        "artikel vond ik niet.")


@pytest.mark.parametrize("bevindingen,verwacht", [
    (f"{KST} lezing A: steunt A.", True),
    (f"- {KST} geen lezing: over het punt.", True),
    (VRIJ, False),
    (f"{KST}: de memorie noemt het punt.", False),
    (f"{KST} lezing A en lezing B: beide.", False),
    (f"{KST} lezing Z: onbekend label.", False),
])
def test_in_vorm_alleen_met_het_id_vooraan_en_een_lezing_of_geen(bevindingen, verwacht):
    assert lr.in_vorm(bevindingen, KST, ["A", "B"]) is verwacht


def _niet_gelukt(bevindingen: str) -> dict:
    kind = _kind([_extern(KST)], bevindingen, [_leestool(KST)])
    kind["rapport"]["status"] = "niet_gelukt"
    return kind


def test_buiten_de_vorm_kiest_de_toewijzingsstap_de_lezing_en_de_duiding_blijft_van_het_kind():
    gevraagd: list[list[str]] = []

    def wijs(stukken):
        gevraagd.append([v["id"] for v in stukken])
        return {KST: "A"}

    api = _Api()
    tekst = asyncio.run(lr.leg_vast(api, META, [_niet_gelukt(VRIJ)], wijs=wijs))
    assert gevraagd == [[KST]]
    [(_w, _p, invoer)] = api.onderbouwd
    assert invoer["lezing"] == "A" and invoer["bronnen"][0]["duiding"].startswith("Ik las paragraaf 7.8")
    assert "bij lezing A" in tekst


def test_in_de_vorm_geen_toewijzingsstap():
    def wijs(_stukken):
        raise AssertionError("geen modelstap als de subagent de vorm volgde")

    api = _Api()
    asyncio.run(lr.leg_vast(api, META, [_niet_gelukt(f"{KST} geen lezing: over het punt.")], wijs=wijs))
    assert [i["lezing"] for _w, _p, i in api.onderbouwd] == [""]


def test_dezelfde_bron_bij_twee_lezingen_staat_er_een_keer():
    bron = {"soort": "wetsgeschiedenis", "vindplaats": KST, "duiding": "", "passage": "x"}
    groepen = lr.per_lezing([{"lezing": "A", "bron": bron}, {"lezing": "B", "bron": {**bron, "passage": "y"}},
                             {"lezing": "", "bron": {**bron, "vindplaats": KST.upper()}}])
    assert groepen == {"A": [bron]}


class _Model:
    def __init__(self, invoer=None, fout: bool = False):
        self.invoer, self.fout, self.calls = invoer, fout, []

    def create(self, **kw):
        from fakes import response, tool_block
        self.calls.append(kw)
        if self.fout:
            raise RuntimeError("storing")
        return response([tool_block("t1", lr.TOOL, self.invoer)], "tool_use")


def _vondst(ident: str) -> dict:
    return {"id": ident, "label": ident, "over": "wat het kind schreef",
            "bron": {"soort": "wetsgeschiedenis", "vindplaats": ident, "passage": GELEZEN_PASSAGE}}


def test_de_toewijzingsstap_is_een_enum_en_neemt_alleen_bekende_waarden_over():
    meta = {**META, "vraag": "Telt een regeling als uitstel?", "lezing_regels": ["Lezing A: ja", "Lezing B: nee"]}
    llm = _Model({"stukken": [{"id": KST, "lezing": "B"}, {"id": "kst-1-1", "lezing": "geen"},
                              {"id": "kst-9-9", "lezing": "A"}, {"id": KST, "lezing": "A"}]})
    uit = lr.wijs_toe(llm, "m", meta, [_vondst(KST), _vondst("kst-1-1")])
    assert uit == {KST: "B", "kst-1-1": ""}
    [kw] = llm.calls
    stukken = kw["tools"][0]["input_schema"]["properties"]["stukken"]["items"]["properties"]
    assert stukken["lezing"]["enum"] == ["A", "B", "geen"] and stukken["id"]["enum"] == [KST, "kst-1-1"]
    assert kw["tool_choice"] == {"type": "tool", "name": lr.TOOL} and kw["tools"][0]["strict"] is True
    assert "Lezing A: ja" in kw["messages"][0]["content"] and GELEZEN_PASSAGE in kw["messages"][0]["content"]


def test_een_storing_van_de_toewijzingsstap_laat_de_bron_bij_het_punt():
    assert lr.wijs_toe(_Model(fout=True), "m", META, [_vondst(KST)]) == {}
    assert lr.wijs_toe(_Model({}), "m", {**META, "lezingen": []}, [_vondst(KST)]) == {}


def test_nee_rond_af_bij_een_leesronde_hervat_niets_en_zegt_dat_de_ronde_af_is(monkeypatch):
    from types import SimpleNamespace

    from agent.nodes import subagent_vervolg as vervolg

    kind = {"profiel": "wetsgeschiedenis_lezen", "uitkomst": "niet_gelukt", "aanbod": True, "gesprek_id": "g1",
            "vragen": [{"tekst": "Zal ik verder lezen?", "opties": [sub.LEES_ZE, sub.NIET_LEZEN]}]}

    class Api:
        gewijzigd: list[dict] = []

        async def haal_delegatie(self, _d):
            return {"soort": "subagent", "status": "klaar", "plan": {"leesronde": META},
                    "uitkomst": {"kinderen": [dict(kind)]}}

        async def wijzig_delegatie(self, _d, wijziging):
            self.gewijzigd.append(wijziging)

        async def aclose(self):
            pass

    async def hervat(*_a, **_k):
        raise AssertionError("Nee hervat niets")

    monkeypatch.setattr(sub, "hervat", hervat)
    api = Api()
    b = SimpleNamespace(kinderen=object(), settings=SimpleNamespace(legt_zelf_vast=True), loop=None, stop_check=None,
                        agent_api=lambda *_a: api)
    state = {"user_id": "u", "intake_actie": {"intake_id": "sa-d1", "keuzes": [sub.NIET_LEZEN]}}
    uit = asyncio.run(vervolg._verwerk(b, state, lambda _e: None))
    assert uit == {"tekst": lr.AFGEROND}
    assert "aanbod" not in api.gewijzigd[0]["uitkomst"]["kinderen"][0]


# -- review dec 2026 ----------------------------------------------------------------------------------------------------

def test_in_vorm_leest_een_heel_id():
    """GT9: `kst-35496-3` is niet het begin van `kst-35496-30`, zoals in `toewijzing`."""
    assert lr.in_vorm(f"{KST}0 lezing A: een ander stuk.", KST, ["A", "B"]) is False
    assert lr.in_vorm(f"{KST}0 lezing A: een ander stuk.\n{KST} lezing B: dit stuk.", KST, ["A", "B"]) is True


def test_een_lange_passage_blijft_letterlijk_en_kapt_op_een_hele_alinea():
    """GT10: `_kort` voegde witruimte samen en kapte midden in een zin; nu hele alinea's en een zichtbare afkapping."""
    alinea = "Een zin  met dubbele spatie.\nEn een tweede regel. " * 20
    passages = [{"nr": n, "tekst": alinea} for n in range(1, 10)]
    passage = lr.passage_met_sprongen(passages, lr.MAX_PASSAGE)
    assert len(passage) <= lr.MAX_PASSAGE and passage.endswith(lr.AFGEKAPT)
    assert passage.removesuffix(lr.AFGEKAPT).startswith(alinea.strip() + " " + alinea.strip())
    assert "  met dubbele spatie.\n" in passage
    # Past alles, dan geen afkapping.
    assert not lr.passage_met_sprongen(passages[:2], lr.MAX_PASSAGE).endswith(lr.AFGEKAPT)


def test_een_eerste_alinea_die_alleen_al_te_lang_is_kapt_op_een_zinsgrens():
    alinea = "Dit is een zin over uitstel. " * 200
    passage = lr.passage_met_sprongen([{"nr": 1, "tekst": alinea}], 1000)
    assert len(passage) <= 1000 and passage.endswith("uitstel." + lr.AFGEKAPT)
    assert alinea.startswith(passage.removesuffix(lr.AFGEKAPT))


def test_de_onderbouwing_draagt_een_lange_passage_letterlijk():
    lang = "De memorie zegt  hierover veel.\n" * 100
    blok = {"soort": "extern", "id": KST, "label": KST, "passages": [{"nr": n, "tekst": lang} for n in (1, 2)]}
    bronnen, _ = lr.vondsten(_kind([blok], f"{KST} geen lezing: het punt.", [_leestool(KST)]), ["A"])
    passage = bronnen[0]["bron"]["passage"]
    assert len(passage) <= lr.MAX_PASSAGE and passage == lang.strip() + lr.AFGEKAPT
