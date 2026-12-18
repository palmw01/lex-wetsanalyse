"""De regie langs het scenario (plan methode-gaten fase 4d, G11; `agent/regie/werkvolgorde.py`).

Eerst de basisformuleringen, dan de stappen van het happy scenario met hun deelvragen, dan de varianten; zonder scenario
of zonder koppeling per deelvraag. Per eenheid de fasen 1 bronnen, 2 annoteren, 3a begrippen, 3b regels; naspelen en
de open punten wijst de regie aan, ze start ze niet. De stand staat bij de api (`werkvoortgang`, soort `regie`), niet in
het gesprek. Hier: de volgorde, dat elke deelvraag één keer aan de beurt is, dat een voorstel niets schrijft, en dat een
bevestigde fase haar stand zet.
"""
from __future__ import annotations

import asyncio
from typing import Any

from agent.models import ChatRequest
from agent.regie import regisseur as rg
from agent.regie import werkvolgorde as wv
from centrale_agent.test_regisseur import Instellingen, Kinderen

WG = "wg-1"


def _dv(i: int, bronnen=()) -> dict[str, Any]:
    return {"id": f"d{i}", "vraag": f"Vraag {i}?", "status": "actief", "volgorde": i, "bronnen": list(bronnen)}


def _stap(nr: str, *deelvragen: str, buiten=False) -> dict[str, Any]:
    return {"id": f"st-{nr.replace('.', '')}", "nr": nr, "gebeurtenis": f"gebeurtenis {nr}", "deelvragen": list(deelvragen),
            "buiten_werkgebied": buiten}


WERKGEBIED = {"id": WG, "naam": "Termijnen", "analysevraag": "Wanneer?",
              "deelvragen": [_dv(1, ["s1"]), _dv(2, ["s2"]), _dv(3, ["s3"]), _dv(4)]}
HAPPY = {"id": "sc1", "happy": True, "naspeling": None,
         "inhoud": {"stappen": [_stap("S1.1", "d2"), _stap("S1.2", "d1", "d2"), _stap("S1.3")]}}
VARIANT = {"id": "sc2", "happy": False, "naspeling": None, "inhoud": {"stappen": [_stap("S2.1", "d3", "d1")]}}


def test_de_volgorde_volgt_het_happy_scenario_en_dan_de_varianten():
    v = wv.bepaal(WERKGEBIED, [VARIANT, HAPPY])
    assert v.ordening == "scenario"
    assert [(e.id, [d.id for d in e.deelvragen]) for e in v.eenheden] == [
        (wv.BASIS, []), ("st-S11", ["d2"]), ("st-S12", ["d1"]), ("st-S21", ["d3"]), (wv.LOS, ["d4"])]
    # Elke deelvraag is één keer aan de beurt, bij de eerste stap waar ze aan hangt.
    alle = [d.id for e in v.eenheden for d in e.deelvragen]
    assert sorted(alle) == ["d1", "d2", "d3", "d4"] and len(alle) == len(set(alle))
    assert v.eenheden[3].variant and not v.eenheden[1].variant
    assert any("S1.3" in m and "geen eigen deelvraag" in m for m in v.meldingen)
    assert any("aan geen stap" in m for m in v.meldingen)
    # De basis doet alleen de begrippen; een stap alle vier de fasen van de regie.
    assert v.eenheden[0].fasen == ("3a",) and v.eenheden[1].fasen == ("1", "2", "3a", "3b")


def test_zonder_scenario_of_koppeling_per_deelvraag():
    zonder = wv.bepaal(WERKGEBIED, [])
    assert zonder.ordening == "deelvraag" and [e.id for e in zonder.eenheden] == [wv.BASIS, wv.WERKGEBIED]
    assert "geen happy scenario" in zonder.meldingen[0]
    los = {**HAPPY, "inhoud": {"stappen": [_stap("S1.1")]}}
    ongekoppeld = wv.bepaal(WERKGEBIED, [los])
    assert ongekoppeld.ordening == "deelvraag" and "Geen deelvraag hangt aan een stap" in ongekoppeld.meldingen[0]


def test_een_stap_buiten_het_werkgebied_slaat_de_regie_over():
    sc = {**HAPPY, "inhoud": {"stappen": [_stap("S1.1", "d1", buiten=True), _stap("S1.2", "d2")]}}
    v = wv.bepaal(WERKGEBIED, [sc])
    assert [e.id for e in v.eenheden][:2] == [wv.BASIS, "st-S12"] and "buiten het werkgebied" in v.meldingen[0]


def test_de_stand_kiest_de_volgende_fase_en_het_naspelen_is_aan_de_jurist():
    v = wv.bepaal(WERKGEBIED, [HAPPY])
    stand = wv.standen([{"soort": "regie", "onderwerp": wv.onderwerp(f, "st-S11"), "stand": "voorlopig_afgerond"}
                        for f in ("1", "2", "3a", "3b")])
    eerste = wv.kandidaten(v, stand)[:2]
    assert [(e.id, f) for e, f in eerste] == [(wv.BASIS, "3a"), ("st-S12", "1")]
    regels = wv.aan_jou(v, stand, [HAPPY])
    assert regels[0].startswith("Fase 4: speel het scenario na tot en met stap S1.1") and regels[1].startswith("Fase 5")
    # Is het scenario al nagespeeld, dan noemt de regie fase 4 niet meer.
    nagespeeld = [{**HAPPY, "naspeling": {"afgerond": True, "opnieuw_naspelen": False}}]
    assert [r[:7] for r in wv.aan_jou(v, stand, nagespeeld)] == ["Fase 5:"]


def test_een_onderwerp_past_altijd_in_de_werkvoortgang():
    assert wv.onderwerp("2", "st-0a1b2c3d4e") == "2:st-0a1b2c3d4e"
    lang = wv.onderwerp("3a", "x" * 80)
    assert len(lang) <= 64 and lang.startswith("3a:h-") and lang == wv.onderwerp("3a", "x" * 80)


def test_de_fasen_tekst_noemt_alle_fasen_en_wie_wat_doet():
    for code, _opdracht, tekst in wv.FASEN:
        assert f"{code}. {tekst}" in wv.FASEN_TEKST
    assert "(dat doe jij)" in wv.FASEN_TEKST and "ik neem zelf niets op" in wv.FASEN_TEKST
    assert set(wv.REGIE_FASEN) | set(wv.JURIST_FASEN) == {c for c, _, _ in wv.FASEN}


class NepApi:
    """Wat de regisseur langs het scenario leest en schrijft; een schrijfaanroep vóór de bevestiging is een fout."""

    def __init__(self, *, voortgang=(), geannoteerd=()):
        self.voortgang = list(voortgang)
        self.geannoteerd = set(geannoteerd)
        self.gezet: list[tuple[str, str, str]] = []
        self.gesprekken: list[dict[str, Any]] = []
        self.berichten: list[dict[str, Any]] = []
        self.wijzigingen: list[dict[str, Any]] = []

    async def haal_werkgebied(self, wid):
        return WERKGEBIED

    async def lijst_scenarios(self, wid):
        return [HAPPY]

    async def haal_werkvoortgang(self, wid, soort):
        assert soort == "regie"
        return self.voortgang

    async def zet_werkvoortgang(self, wid, soort, onderwerp, actie, *, verwachte_revisie=None, label=""):
        self.gezet.append((soort, onderwerp, actie))
        return {"revisie": len(self.gezet)}

    async def haal_bronselectie(self, wid, na=""):
        return {"deelvragen": [{"id": f"d{i}", "nr": i, "vraag": f"Vraag {i}?", "klaar": False,
                                "telling": {"voorgesteld": 1, "opgenomen": 0}} for i in (1, 2, 3, 4)]}

    async def haal_annotatie_werkvoorraad(self, wid):
        eenheden = [{"bron_iri": f"urn:bwb:B:artikel:{s}", "label": s, "selecties": [s],
                     "stand": {"status": "te_beoordelen" if s in self.geannoteerd else "nieuw"}} for s in ("s1", "s2", "s3")]
        return {"te_annoteren": [e["bron_iri"] for e in eenheden if e["stand"]["status"] == "nieuw"], "eenheden": eenheden}

    async def start_bronnen_run(self, wid, zoekversie=""):
        return {"id": "b1", "status": "klaar"}

    async def start_delegatie(self, invoer):
        return {"id": "regie-1"}

    async def wijzig_delegatie(self, rid, wijziging):
        self.wijzigingen.append(wijziging)
        return {}

    async def maak_gesprek(self, invoer):
        self.gesprekken.append(invoer)
        return {"id": f"kind-{len(self.gesprekken)}"}

    async def voeg_bericht_toe(self, gid, bericht):
        self.berichten.append(bericht)
        return {}

    async def aclose(self):
        pass


def _gedaan(eenheid: str, *fasen: str) -> list[dict[str, Any]]:
    return [{"soort": "regie", "onderwerp": wv.onderwerp(f, eenheid), "stand": "beoordeeld"} for f in fasen]


def test_het_eerste_plan_is_de_bronnen_van_de_eerste_stap_zonder_iets_te_schrijven():
    api = NepApi()
    plan = asyncio.run(rg.plan_volgorde(api, WG))
    assert (plan.fase, plan.eenheid, plan.opdracht) == ("1", "st-S11", "bronnen")
    assert [t.deelvraag_id for t in plan.taken] == ["d2"], "alleen de deelvraag van de stap"
    assert any("basisformuleringen komen zodra" in m for m in plan.meldingen)
    assert api.gezet == [], "een voorstel schrijft niets"
    tekst, bevestiging = rg.voorstel(plan, 2)
    assert "**Stap S1.1 (gebeurtenis S1.1) · fase 1" in tekst
    assert bevestiging["volgorde"] is True and bevestiging["opdracht"] == "bronnen"


def test_begrippen_wachten_op_een_annotatie_bij_de_stap():
    # Bronnen en annoteren van S1.1 gedaan, maar niets van d2 (s2) geannoteerd: geen begrippen, door naar S1.2.
    api = NepApi(voortgang=_gedaan("st-S11", "1", "2"))
    plan = asyncio.run(rg.plan_volgorde(api, WG))
    assert (plan.eenheid, plan.fase) == ("st-S12", "1")
    assert any("S1.1" in m and "fase 3a" in m and "wacht tot" in m for m in plan.meldingen)
    # Met een annotatie bij s2 komt eerst de basis (3a over het hele werkgebied), dan de begrippen van S1.1.
    api = NepApi(voortgang=_gedaan("st-S11", "1", "2"), geannoteerd={"s2"})
    plan = asyncio.run(rg.plan_volgorde(api, WG))
    assert (plan.eenheid, plan.fase, plan.opdracht) == (wv.BASIS, "3a", "begrippen")
    api = NepApi(voortgang=_gedaan("st-S11", "1", "2") + _gedaan(wv.BASIS, "3a"), geannoteerd={"s2"})
    plan = asyncio.run(rg.plan_volgorde(api, WG))
    assert (plan.eenheid, plan.fase, plan.opdracht) == ("st-S11", "3a", "begrippen")
    assert len(plan.taken) == 1 and plan.taken[0].stap == "stap S1.1 (gebeurtenis S1.1)"


def test_alles_gedaan_wijst_naar_de_jurist():
    voortgang = _gedaan(wv.BASIS, "3a") + [x for s in ("st-S11", "st-S12", wv.LOS)
                                            for x in _gedaan(s, "1", "2", "3a", "3b")]
    plan = asyncio.run(rg.plan_volgorde(NepApi(voortgang=voortgang, geannoteerd={"s1", "s2", "s3"}), WG))
    assert not plan.taken and "bij elke stap gedaan" in plan.buiten[0]
    assert plan.aan_jou and plan.aan_jou[0].startswith("Fase 4")


def _draai(verzoek, api, kinderen) -> list[dict[str, Any]]:
    from agent.runstore import Run

    run = Run(run_id="regie-run", conversation_id="regie", user_id="jurist")

    async def verzamel():
        return [ev async for ev in rg.regie_stroom(verzoek, run, settings=Instellingen(), user_id="jurist",
                                                   start_kind=kinderen.start, stop_kind=kinderen.stop, api=api,
                                                   graph=object(), parallel=2, hartslag_s=0.01)]
    return asyncio.run(verzamel())


def test_een_bevestigde_fase_zet_haar_stand_en_de_knop_vraagt_de_volgende():
    api, kinderen = NepApi(), Kinderen()
    plan = asyncio.run(rg.plan_volgorde(NepApi(), WG))
    verzoek = ChatRequest(question="Werk dit werkgebied uit", conversation_id="regie", werkgebied_id=WG,
                          actie="regie_uitwerken", plan_id=plan.plan_id)
    events = _draai(verzoek, api, kinderen)
    assert not [e for e in events if e["type"] == "error"], events
    assert [v.onderwerp.id for v in kinderen.verzoeken] == ["d2"]
    assert api.gezet == [("regie", "1:st-S11", "starten"), ("regie", "1:st-S11", "afronden")]
    slot = api.berichten[-1]
    assert slot["bevestiging"]["plan_id"] == rg.VOLGENDE_FASE and slot["bevestiging"]["volgorde"] is True


def test_een_fase_met_een_mislukt_kind_blijft_in_behandeling():
    """Review graph-qa punt 7: deelvraag A klaar, B mislukt. De fase gaat niet op voorlopig afgerond, anders slaat de
    werkvolgorde haar over en komt de regie nooit meer bij B; de bundel noemt B en zegt dat de fase niet af is."""
    class TweeDeelvragen(NepApi):
        async def lijst_scenarios(self, wid):
            return [{**HAPPY, "inhoud": {"stappen": [_stap("S1.1", "d1", "d2")]}}]

    plan = asyncio.run(rg.plan_volgorde(TweeDeelvragen(), WG))
    assert [t.deelvraag_id for t in plan.taken] == ["d1", "d2"]
    api, kinderen = TweeDeelvragen(), Kinderen(faalt={"kind-2"})
    verzoek = ChatRequest(question="Werk dit werkgebied uit", conversation_id="regie", werkgebied_id=WG,
                          actie="regie_uitwerken", plan_id=plan.plan_id)
    _draai(verzoek, api, kinderen)
    assert api.gezet == [("regie", "1:st-S11", "starten")], "geen afronden met een mislukt kind"
    slot = api.berichten[-1]
    assert "**Mislukt of niet aan bod**" in slot["tekst"] and "Deze fase is niet af" in slot["tekst"]
    assert api.wijzigingen[-1]["uitkomst"]["mislukt"] == 1
    # Met de stand van nu (in behandeling) kiest de volgende klik dezelfde fase opnieuw.
    opnieuw = asyncio.run(rg.plan_volgorde(TweeDeelvragen(voortgang=[{"soort": "regie", "onderwerp": "1:st-S11",
                                                                         "stand": "in_behandeling"}]), WG))
    assert (opnieuw.fase, opnieuw.eenheid) == ("1", "st-S11")


def test_de_volgende_fase_knop_neemt_het_plan_van_nu():
    api, kinderen = NepApi(voortgang=_gedaan("st-S11", "1")), Kinderen()
    verzoek = ChatRequest(question="Werk dit werkgebied uit", conversation_id="regie", werkgebied_id=WG,
                          actie="regie_uitwerken", plan_id=rg.VOLGENDE_FASE)
    _draai(verzoek, api, kinderen)
    assert not kinderen.verzoeken and api.gezet == []
    assert "fase 2" in api.berichten[-1]["tekst"]


# -- De regie volgt de set (G8, bouwplan fase 4 §8) ---------------------------------------------------------------------

def test_elke_fase_hangt_aan_activiteiten_uit_de_skill():
    from agent import jas_startactiviteiten as sa

    assert set(wv.ACTIVITEITEN_VAN_FASE) == {c for c, _, _ in wv.FASEN}
    alle = [a for codes in wv.ACTIVITEITEN_VAN_FASE.values() for a in codes]
    assert set(alle) <= set(sa.ACTIVITEIT_CODES) and len(alle) == len(set(alle))
    assert wv.ACTIVITEITEN_VAN_FASE == {"1": ("1f", "1g"), "2": ("2a", "2b", "2c"), "3a": ("3a",), "3b": ("3b",),
                                        "4": ("4a",), "5": ("5",)}


def test_zonder_aanleiding_en_zonder_keuze_verandert_er_niets():
    for wg in (WERKGEBIED, {**WERKGEBIED, "aanleiding_code": "", "activiteiten": None},
               {**WERKGEBIED, "aanleiding_code": "onbekend"}):
        v = wv.bepaal(wg, [HAPPY])
        assert v.herkomst == "alles" and v.buiten_set == ()
        assert [(e.id, e.fasen) for e in v.eenheden] == [(e.id, e.fasen) for e in wv.bepaal(WERKGEBIED, [HAPPY]).eenheden]
        assert not any("niet in de set" in m for m in v.meldingen)


def test_een_gekozen_set_gaat_voor_het_advies():
    from agent import jas_startactiviteiten as sa

    aanleiding = next(c for c, a in sa.ADVIES.items() if "3b" in a["activiteiten"])
    gekozen = [c for c in sa.ACTIVITEIT_CODES if c not in ("3b", "4a")]
    v = wv.bepaal({**WERKGEBIED, "aanleiding_code": aanleiding,
                   "activiteiten": {"gekozen": gekozen, "redenen": {"3b": "geen regels nodig"}}}, [HAPPY])
    assert v.herkomst == "gekozen" and v.buiten_set == ("3b", "4")
    assert all("3b" not in e.fasen for e in v.eenheden) and v.eenheden[1].fasen == ("1", "2", "3a")
    melding = v.meldingen[0]
    assert melding.startswith("Activiteit 3b en activiteit 4a staan niet in de set van dit werkgebied")
    assert "fase 3b, fase 4 sla ik over" in melding and wv.SET_AANPASSEN in melding


def test_zonder_keuze_geldt_het_advies():
    from agent import jas_startactiviteiten as sa

    # Bij "bestaande IT herleiden naar de wet" laat het advies het naspelen (4a) weg.
    v = wv.bepaal({**WERKGEBIED, "aanleiding_code": "herleiden", "activiteiten": None}, [HAPPY])
    assert v.herkomst == "advies" and v.buiten_set == ("4",)
    assert wv.fasen_buiten(frozenset(sa.advies("herleiden")["activiteiten"])) == v.buiten_set
    assert v.eenheden[1].fasen == wv.REGIE_FASEN
    assert "het advies bij de aanleiding" in v.meldingen[0]


def test_de_basis_valt_weg_als_3a_niet_in_de_set_staat():
    v = wv.bepaal({**WERKGEBIED, "activiteiten": {"gekozen": ["1f", "1g", "2a", "2b", "2c"], "redenen": {}}}, [HAPPY])
    assert wv.BASIS not in [e.id for e in v.eenheden]
    assert v.meldingen[0].startswith("Activiteit 3a, activiteit 3b, activiteit 4a en activiteit 5 staan niet")


class SetApi(NepApi):
    def __init__(self, set_, **kw):
        super().__init__(**kw)
        self.set_ = set_

    async def haal_werkgebied(self, wid):
        return {**WERKGEBIED, "activiteiten": {"gekozen": self.set_, "redenen": {}}}


def test_de_regie_slaat_een_fase_buiten_de_set_over():
    # Bronnen en annoteren van S1.1 gedaan en s2 geannoteerd; zonder 3a in de set geen basis en geen begrippen, maar
    # meteen de regels (3b) van S1.1.
    zonder_3a = [c for c in ("1f", "1g", "2a", "2b", "2c", "3b", "4a", "5")]
    api = SetApi(zonder_3a, voortgang=_gedaan("st-S11", "1", "2"), geannoteerd={"s2"})
    plan = asyncio.run(rg.plan_volgorde(api, WG))
    assert (plan.eenheid, plan.fase, plan.opdracht) == ("st-S11", "3b", "regels")
    assert plan.meldingen[0].startswith("Activiteit 3a staat niet in de set van dit werkgebied; fase 3a sla ik over.")
    assert api.gezet == [], "overslaan schrijft niets"
    tekst, _ = rg.voorstel(plan, 2)
    assert "Activiteit 3a staat niet in de set" in tekst


def test_alles_gedaan_binnen_de_set_noemt_de_set_en_niet_de_fasen_erbuiten():
    alleen_bronnen = ["1f", "1g", "2a", "2b", "2c"]
    voortgang = [x for s in ("st-S11", "st-S12", wv.LOS) for x in _gedaan(s, "1", "2")]
    plan = asyncio.run(rg.plan_volgorde(SetApi(alleen_bronnen, voortgang=voortgang), WG))
    assert not plan.taken and "in de set van dit werkgebied staan, zijn bij elke stap gedaan" in plan.buiten[0]
    assert plan.aan_jou == (), "naspelen (4a) en de open punten (5) staan niet in de set"
    niets = asyncio.run(rg.plan_volgorde(SetApi(["1a", "1b"]), WG))
    assert not niets.taken and niets.buiten[0].startswith("Geen fase die ik doe")


# -- Een taakagent die niets oplevert, is niet klaar (review dec 2026, GK1) ---------------------------------------------

_REGELS_KLAAR = _gedaan("st-S11", "1", "2", "3a") + _gedaan(wv.BASIS, "3a")


class AgentKinderen(Kinderen):
    """Een kind dat als run klaar eindigt, met de uitkomst van de taakagent zoals `answer_stream` haar op de run zet."""

    def __init__(self, uitkomst: dict[str, Any], **kw):
        super().__init__(**kw)
        self.uitkomst = uitkomst

    async def start(self, verzoek, wie, ouder):
        run = await super().start(verzoek, wie, ouder)
        run.resultaat["agent_uitkomst"] = self.uitkomst
        return run


def _regels_fase(uitkomst: dict[str, Any]):
    api = NepApi(voortgang=_REGELS_KLAAR, geannoteerd={"s2"})
    plan = asyncio.run(rg.plan_volgorde(api, WG))
    assert (plan.eenheid, plan.fase, plan.opdracht) == ("st-S11", "3b", "regels")
    verzoek = ChatRequest(question="Werk dit werkgebied uit", conversation_id="regie", werkgebied_id=WG,
                          actie="regie_uitwerken", plan_id=plan.plan_id)
    _draai(verzoek, api, AgentKinderen(uitkomst))
    return api


def test_een_taakagent_zonder_voorstel_rondt_de_fase_niet_af():
    api = _regels_fase({"status": "ok", "voorstellen": [], "taak": "opstellen"})
    assert api.gezet == [("regie", "3b:st-S11", "starten")], "geen afronden zonder voorstel"
    tekst = api.berichten[-1]["tekst"]
    assert "niets opgeleverd" in tekst and "Deze fase is niet af" in tekst
    assert "conceptregels beoordelen" not in tekst
    assert api.wijzigingen[-1]["status"] == "klaar", "geen voorstel is geen storing van de regie"
    assert api.berichten[-1]["bevestiging"]["plan_id"] == rg.VOLGENDE_FASE


def test_een_taakagent_die_faalt_of_weigert_is_mislukt():
    for uitkomst, reden in (({"status": "fout", "reden": "storing"}, "de agent haperde"),
                            ({"status": "geweigerd", "reden": "Annoteer eerst de bepalingen."},
                             "Annoteer eerst de bepalingen.")):
        api = _regels_fase(uitkomst)
        assert api.gezet == [("regie", "3b:st-S11", "starten")]
        tekst = api.berichten[-1]["tekst"]
        assert f"mislukt ({reden})" in tekst and "conceptregels beoordelen" not in tekst
        assert "Werk dit werkgebied uit* opnieuw" in tekst, "geen knop, dus geen verwijzing naar de knop"
        assert api.wijzigingen[-1]["status"] == "mislukt"


def test_een_taakagent_met_een_voorstel_rondt_de_fase_af():
    api = _regels_fase({"status": "ok", "voorstellen": ["r1"], "taak": "opstellen"})
    assert api.gezet == [("regie", "3b:st-S11", "starten"), ("regie", "3b:st-S11", "afronden")]
    assert "conceptregels beoordelen" in api.berichten[-1]["tekst"]


def test_agent_afloop_zonder_uitkomst_is_niet_klaar():
    assert rg.agent_afloop({})[0] == "mislukt"
    assert rg.agent_afloop({"agent_uitkomst": {"status": "bevestiging", "voorstellen": []}})[0] == "leeg"


# -- De revisie van de stand gaat mee (review dec 2026, GK2) ------------------------------------------------------------

class RevisieApi(NepApi):
    """Zoals de api: een stap op een bestaande rij zonder revisie is 422, `starten` vanuit *in behandeling* 409."""

    def __init__(self, rij: dict[str, Any], **kw):
        super().__init__(voortgang=[rij], **kw)
        self.rij = dict(rij)
        self.revisies: list[int | None] = []

    async def zet_werkvoortgang(self, wid, soort, onderwerp, actie, *, verwachte_revisie=None, label=""):
        from agent.wetsanalyse_api import WetsanalyseApiFout
        self.revisies.append(verwachte_revisie)
        if onderwerp == self.rij["onderwerp"]:
            if verwachte_revisie is None:
                raise WetsanalyseApiFout("422", 422, "verwachte_revisie")
            if actie == "starten" and self.rij["stand"] == "in_behandeling":
                raise WetsanalyseApiFout("409", 409, "stand")
            assert verwachte_revisie == self.rij["revisie"]
            self.rij = {**self.rij, "stand": "in_behandeling" if actie == "starten" else "voorlopig_afgerond",
                        "revisie": self.rij["revisie"] + 1}
        self.gezet.append((soort, onderwerp, actie))
        return {"revisie": self.rij["revisie"]}


def _uitwerken(api) -> None:
    plan = asyncio.run(rg.plan_volgorde(api, WG))
    assert (plan.fase, plan.eenheid) == ("1", "st-S11")
    verzoek = ChatRequest(question="Werk dit werkgebied uit", conversation_id="regie", werkgebied_id=WG,
                          actie="regie_uitwerken", plan_id=plan.plan_id)
    _draai(verzoek, api, Kinderen())


def test_na_heropenen_gaat_de_revisie_mee_en_rondt_de_fase_af():
    api = RevisieApi({"soort": "regie", "onderwerp": "1:st-S11", "stand": "opnieuw_bekijken", "revisie": 3})
    _uitwerken(api)
    assert api.revisies == [3, 4]
    assert api.rij["stand"] == "voorlopig_afgerond"


def test_een_fase_die_in_behandeling_bleef_rondt_af_met_haar_revisie():
    api = RevisieApi({"soort": "regie", "onderwerp": "1:st-S11", "stand": "in_behandeling", "revisie": 2})
    _uitwerken(api)
    assert api.revisies == [2, 2]
    assert api.rij["stand"] == "voorlopig_afgerond"


def test_de_run_draagt_de_uitkomst_van_de_taakagent():
    """De regisseur leest `agent_uitkomst` op de run (`answer_stream` zet hem in `resultaat`); zonder api weigert de
    regels-agent met een fout, en dat moet de regisseur daar kunnen zien."""
    from agent.agent import answer_stream
    from fakes import FakeGraph, FakeLLM, make_settings

    resultaat: dict = {}

    async def alles():
        return [e async for e in answer_stream("Stel regels voor", "kind-1", settings=make_settings(enable_planning=True),
                                               llm=FakeLLM([]), graph=FakeGraph(), werkgebied_id=WG,
                                               actie="regels_voorstellen", resultaat=resultaat)]

    asyncio.run(alles())
    assert resultaat["agent_uitkomst"]["status"] == "fout"
    assert rg.agent_afloop(resultaat)[0] == "mislukt"
