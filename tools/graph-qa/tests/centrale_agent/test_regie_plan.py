"""Het plan van een regie (ADR-012): zuiver, deterministisch, zonder overlap, en het krimpt tot het budget."""
from __future__ import annotations

import asyncio
import math

from agent.models import ChatRequest
from agent.regie.plan import AANDEEL, MARGE, kind_verzoek, plan_annoteren, plan_bronnen
from agent.werkgebied_annotatie import binnen_aandeel, deel_van

WG = "wg-1"


def _werkgebied(*deelvragen) -> dict:
    return {"id": WG, "analysevraag": "Wanneer?", "deelvragen": [
        {"id": did, "vraag": f"Vraag {did}?", "status": status, "volgorde": i, "bronnen": list(bronnen)}
        for i, (did, bronnen, status) in enumerate(deelvragen)]}


def _wv(eenheden: dict[str, list[str]], *, per_bepaling=None, resterend=None) -> dict:
    return {"te_annoteren": list(eenheden),
            "eenheden": [{"bron_iri": i, "label": i.rsplit(":", 1)[-1], "regeling": "Iw", "selecties": s}
                         for i, s in eenheden.items()],
            "schatting": {"per_bepaling": per_bepaling, "basis": 5} if per_bepaling else None,
            "budget": {"resterend": resterend, "actief": resterend is not None}}


def test_bronnen_per_deelvraag_die_niet_klaar_is():
    ov = {"deelvragen": [{"id": "d1", "nr": 1, "vraag": "Wie?", "klaar": True},
                         {"id": "d2", "nr": 2, "vraag": "Wat?", "klaar": False},
                         {"id": "d3", "nr": 3, "vraag": "Wanneer?", "klaar": False}]}
    plan = plan_bronnen(WG, ov)
    assert [(t.deelvraag_id, t.nr, t.titel) for t in plan.taken] == [
        ("d2", 2, "Bronnen · deelvraag 2"), ("d3", 3, "Bronnen · deelvraag 3")]
    assert plan.buiten == ("Deelvraag 1 is al klaar.",) and plan.schatting == 0
    assert plan_bronnen(WG, ov).plan_id == plan.plan_id and len(plan.plan_id) == 16
    verzoek = ChatRequest(**kind_verzoek(plan.taken[0], werkgebied_id=WG, gesprek_id="kind"))
    assert (verzoek.actie, verzoek.onderwerp.id, verzoek.werkgebied_id) == ("bronselectie", "d2", WG)


def test_bronnen_zonder_deelvragen_is_de_analysevraag():
    plan = plan_bronnen(WG, {"deelvragen": [{"id": "analysevraag", "nr": 0, "vraag": "Wanneer?", "klaar": False}]})
    assert [t.titel for t in plan.taken] == ["Bronnen · analysevraag"]
    verzoek = ChatRequest(**kind_verzoek(plan.taken[0], werkgebied_id=WG, gesprek_id="kind"))
    assert verzoek.actie == "bronselectie" and verzoek.onderwerp is None


def test_annoteren_zonder_overlap_naar_de_eerste_deelvraag():
    wg = _werkgebied(("d1", ["s1"], "actief"), ("d2", ["s1", "s2"], "actief"), ("d3", ["s3"], "voorgesteld"))
    wv = _wv({"a:1": ["s1"], "a:2": ["s1", "s2"], "b:1": ["s2"], "c:1": ["s3"]}, per_bepaling=1000)
    plan = plan_annoteren(wg, wv)
    assert [(t.deelvraag_id, t.eenheden) for t in plan.taken] == [("d1", ("a:1", "a:2")), ("d2", ("b:1",))]
    alle = [i for t in plan.taken for i in t.eenheden]
    assert len(alle) == len(set(alle))
    assert any("onder geen deelvraag" in z for z in plan.buiten)       # c:1 hangt onder een voorgestelde deelvraag
    assert plan.taken[0].schatting == 2000 and plan.taken[0].aandeel == round(2000 * AANDEEL)
    assert plan.taken[0].titel == "Annoteren · deelvraag 1 (2 bepalingen)"
    assert plan_annoteren(wg, wv).plan_id == plan.plan_id
    # Het id gaat over het werk, niet over de schatting.
    assert plan_annoteren(wg, _wv({"a:1": ["s1"], "a:2": ["s1", "s2"], "b:1": ["s2"], "c:1": ["s3"]},
                                  per_bepaling=9999)).plan_id == plan.plan_id
    assert plan_annoteren(wg, _wv({"a:1": ["s1"], "b:1": ["s2"]})).plan_id != plan.plan_id


def test_annoteren_zonder_deelvragen_is_een_taak():
    plan = plan_annoteren({"id": WG, "deelvragen": []}, _wv({"a:1": ["s1"], "a:2": ["s1"]}))
    assert [(t.deelvraag_id, len(t.eenheden)) for t in plan.taken] == [("", 2)]
    verzoek = ChatRequest(**kind_verzoek(plan.taken[0], werkgebied_id=WG, gesprek_id="kind"))
    assert (verzoek.actie, verzoek.modus, verzoek.bevestigd, verzoek.eenheden) == (
        "werkgebied_annoteren", "werkgebied_annoteren", 2, ["a:1", "a:2"])


def test_het_plafond_in_de_volgorde_van_de_deelvragen():
    wg = _werkgebied(("d1", ["s1"], "actief"), ("d2", ["s2"], "actief"))
    wv = _wv({**{f"a:{i}": ["s1"] for i in range(3)}, **{f"b:{i}": ["s2"] for i in range(3)}})
    plan = plan_annoteren(wg, wv, plafond=4)
    assert [len(t.eenheden) for t in plan.taken] == [3, 1]
    assert any("plafond van 4" in z for z in plan.buiten)


def test_het_plan_krimpt_tot_het_budget():
    wg = _werkgebied(("d1", ["s1"], "actief"), ("d2", ["s2"], "actief"))
    wv = _wv({"a:1": ["s1"], "a:2": ["s1"], "b:1": ["s2"]}, per_bepaling=1000, resterend=int(2 * 1000 * MARGE))
    plan = plan_annoteren(wg, wv)
    assert [t.eenheden for t in plan.taken] == [("a:1", "a:2")]
    assert plan.hoog <= plan.resterend and any("passen niet in je budget" in z for z in plan.buiten)
    leeg = plan_annoteren(wg, _wv({"a:1": ["s1"]}, per_bepaling=1000, resterend=10))
    assert leeg.taken == () and leeg.buiten


def test_zonder_schatting_wordt_het_budget_verdeeld():
    wg = _werkgebied(("d1", ["s1"], "actief"), ("d2", ["s2"], "actief"))
    plan = plan_annoteren(wg, _wv({"a:1": ["s1"], "b:1": ["s2"]}, resterend=10_000))
    assert [t.aandeel for t in plan.taken] == [5000, 5000] and plan.schatting is None


def test_een_annotatiekind_is_een_geldig_verzoek():
    wg = _werkgebied(("d1", ["s1"], "actief"))
    plan = plan_annoteren(wg, _wv({"a:1": ["s1"]}, per_bepaling=1000))
    verzoek = ChatRequest(**kind_verzoek(plan.taken[0], werkgebied_id=WG, gesprek_id="kind"))
    assert (verzoek.modus, verzoek.bereik, verzoek.deelvraag_id, verzoek.bevestigd) == (
        "werkgebied_annoteren", "deelvragen", "d1", 1)
    assert verzoek.budget_aandeel == plan.taken[0].aandeel and verzoek.is_werkgebied_annotatie


def test_eenheden_alleen_bij_het_annoteren_van_een_werkgebied():
    import pytest
    with pytest.raises(ValueError):
        ChatRequest(question="q", eenheden=["a:1"])
    with pytest.raises(ValueError):
        ChatRequest(question="q", budget_aandeel=10)


def test_deel_van_is_een_doorsnede():
    wv = {"te_annoteren": ["a", "b", "c"], "naam": "X"}
    assert deel_van(wv, ["c", "a", "z"])["te_annoteren"] == ["a", "c"]
    assert deel_van(wv, None) is wv


def test_binnen_aandeel_stopt_voor_de_volgende_die_niet_past():
    verbruikt = [0]

    async def api():
        return True
    poort = binnen_aandeel(2500, verbruikt, 1000, api)
    verbruikt[0] = 1000
    assert asyncio.run(poort())          # 1000 + 1000 ≤ 2500
    verbruikt[0] = 2000
    assert not asyncio.run(poort())      # 2000 + 1000 > 2500
    # Zonder schatting: het gemiddelde tot nu toe.
    zonder = binnen_aandeel(2500, verbruikt := [1200], None, None)
    assert asyncio.run(zonder())         # 1200 + 1200 ≤ 2500
    verbruikt[0] = 2600
    assert not asyncio.run(zonder())     # na 2: 2600 + 1300 > 2500


def test_binnen_aandeel_houdt_de_poort_van_de_api():
    async def op():
        return False
    assert not asyncio.run(binnen_aandeel(10**9, [0], 1, op)())


def test_al_geannoteerde_bepalingen_staan_erbij_als_overgeslagen():
    """Meting 8 nov 2026: art. 9 lid 1, 5 en 6 waren al geannoteerd en vielen stil uit het plan."""
    wg = _werkgebied(("d1", ["s1"], "actief"))
    wv = _wv({"a:1": ["s1"]}, per_bepaling=1000)
    wv["eenheden"] += [
        {"bron_iri": "a:9", "label": "Hoofdstuk, Artikel 9, Lid 1", "selecties": ["s1"],
         "stand": {"status": "te_beoordelen"}},
        {"bron_iri": "a:8", "label": "Artikel 8", "selecties": ["s1"], "stand": {"status": "afgerond"}}]
    for e in wv["eenheden"][:1]:
        e["stand"] = {"status": "nieuw"}
    plan = plan_annoteren(wg, wv)
    assert [t.eenheden for t in plan.taken] == [("a:1",)]
    assert plan.buiten[0] == ("2 bepalingen hebben al een annotatie en zijn overgeslagen: Artikel 9, Lid 1 (wacht op "
                              "beoordeling), Artikel 8 (afgerond). Opnieuw annoteren vraag je per bepaling in het gesprek.")


def test_alles_al_geannoteerd_geeft_geen_taak_maar_wel_de_reden():
    wv = _wv({})
    wv["eenheden"] = [{"bron_iri": f"a:{i}", "label": f"Artikel {i}", "selecties": ["s1"],
                       "stand": {"status": "beoordeeld"}} for i in range(7)]
    plan = plan_annoteren({"id": WG, "deelvragen": []}, wv)
    assert plan.taken == () and plan.buiten[0].startswith("7 bepalingen hebben al een annotatie")
    assert plan.buiten[0].count("(beoordeeld)") == 5 and "en 2 meer" in plan.buiten[0]


# --- De begrippen uitwerken: per begrip dat nog niet af is een kind -------------------------------------------------

def _begrip(bid, naam, *, status="concept", definitie="", uitleg="", context="", voorbeelden=(), vervangen=None):
    return {"id": bid, "status": status, "vervangen_door": vervangen,
            "inhoud": {"naam": naam, "definitie": definitie, "uitleg": uitleg, "context": context,
                       "voorbeelden": list(voorbeelden)}}


AF = {"definitie": "Een tijdvak.", "uitleg": "Zo lang heb je.", "context": "Niet de dag zelf.",
      "voorbeelden": [{"tekst": "x"}]}


def test_begrippen_uitwerken_alleen_wat_niet_af_is():
    from agent.regie.plan import ontbreekt, plan_begrippen_uitwerken
    lijst = {"begrippen": [
        _begrip("b1", "termijn", **AF),
        _begrip("b2", "aanslag", context="Komt voor in Artikel 9 · Lid 1 – Invorderingswet 1990."),
        _begrip("b3", "ontvanger", status="geaccordeerd", definitie="De ambtenaar.", context="Int de belasting."),
        _begrip("b4", "oud", vervangen={"id": "b1"}),
        _begrip("b5", "weg", status="afgewezen")]}
    # De vindplaatsregel is geen toelichting (`bronmodel.begrip`).
    assert ontbreekt(lijst["begrippen"][1]) == ["definitie", "uitleg", "toelichting", "voorbeeld"]
    plan = plan_begrippen_uitwerken(WG, lijst, {"uitleg": {"tokens": 7000}, "voorbeelden": {"tokens": 9000},
                                                "scherper": {"tokens": 8000}, "toelichting": {"tokens": 5000}})
    assert [(t.begrip_id, t.titel, t.labels) for t in plan.taken] == [
        ("b2", "Uitwerken · aanslag", ("definitie", "uitleg", "toelichting", "voorbeeld")),
        ("b3", "Uitwerken · ontvanger", ("uitleg", "voorbeeld"))]
    assert [t.schatting for t in plan.taken] == [29000, 16000] and plan.schatting == 45000
    assert plan.taken[1].aandeel == math.ceil(16000 * AANDEEL) and plan.hoog == math.ceil(45000 * MARGE)
    # Hetzelfde werk is hetzelfde plan; een ander begrip een ander.
    assert plan_begrippen_uitwerken(WG, lijst).plan_id == plan.plan_id
    lijst["begrippen"][0]["inhoud"]["voorbeelden"] = []
    assert plan_begrippen_uitwerken(WG, lijst).plan_id != plan.plan_id
    # Het kind krijgt dezelfde klik als *Werk het begrip volledig uit* op de begripskaart.
    verzoek = ChatRequest(**kind_verzoek(plan.taken[0], werkgebied_id=WG, gesprek_id="kind"))
    assert (verzoek.actie, verzoek.onderwerp.soort, verzoek.onderwerp.id) == ("begrip_uitwerken", "begrip", "b2")


def test_begrippen_uitwerken_krimpt_tot_plafond_en_budget():
    from agent.regie.plan import plan_begrippen_uitwerken
    lijst = {"begrippen": [_begrip(f"b{i}", f"begrip {i}") for i in range(5)]}
    plan = plan_begrippen_uitwerken(WG, lijst, plafond=3)
    assert len(plan.taken) == 3 and "2 begrippen vallen buiten het plafond van 3" in plan.buiten[0]
    assert plan.schatting is None and plan.taken[0].aandeel is None
    schatting = {"scherper": {"tokens": 1000}, "uitleg": {"tokens": 1000}}
    plan = plan_begrippen_uitwerken(WG, lijst, schatting, {"actief": True, "resterend": 6500})
    # 2000 per begrip, met marge 3000: er passen er twee in 6500.
    assert len(plan.taken) == 2 and "3 begrippen passen niet in je budget" in plan.buiten[0]
    assert plan.resterend == 6500
