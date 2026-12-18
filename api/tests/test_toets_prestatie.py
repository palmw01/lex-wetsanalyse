"""De toets en de herleiding op een werkgebied van de omvang van Termijnen (plan methode-gaten fase 3 §7, *De toets wordt
traag*). Termijnen staat niet meer op acceptatie, dus de meting staat hier: een seed van ×1 (25 bepalingen, 300
markeringen, 40 begrippen met koppelingen, 8 regels met dragers en voorbeelden, 20 open punten, 2 scenario's van 6
stappen met een naspeling) en een van ×2.

Wat telt: het aantal queries groeit niet mee met het aantal objecten (alles in batch), en de tijd blijft ruim onder een
grens. De grenzen zijn bewust ruim: een trage CI-runner mag niet rood geven, een query per object wel."""
from __future__ import annotations

import hashlib
import time

import pytest
from sqlalchemy import event

from app import annotatie_v2_store as store, db, werkgebieden
from gedeelde_bron import _bron, _nieuw, client, database, request  # noqa: F401
from test_regels import DEF, _url as _regel_url
from test_scenarios import _url as _scenario_url

WET = "urn:bwb:BWBR0099999"
LEDEN_PER_ARTIKEL = 5
MARKERINGEN_PER_LID = 12
# Per lid: de klasse van het n-de woord. De eerste drie dragen de regels (regelbegrip, uitvoer, invoer).
KLASSEN = ["Afleidingsregel", "Variabele en variabelewaarde", "Rechtssubject", "Rechtsobject", "Rechtsbetrekking",
           "Rechtsfeit", "Voorwaarde", "Parameter en parameterwaarde", "Operator", "Tijdsaanduiding",
           "Plaatsaanduiding", "Brondefinitie"]

# De grenzen. Gemeten (8 dec 2026, laptop, sqlite in het geheugen, het tweede verzoek): de toets 89 queries bij ×1 én
# ×2, 0,16 en 0,24 s; de herleiding 10 queries, 0,03 en 0,04 s. Vóór de batch in `scenario_naspelen.laatste_in` las de
# toets per scenario de genaspeelde revisie (91 → 95 queries). De tijd is ruim begrensd (een trage CI-runner mag niet rood
# geven); de queries niet: een query per object geeft bij ×2 tientallen extra.
MAX_SECONDEN = 5.0
MAX_EXTRA_QUERIES_BIJ_X2 = 2
MAX_QUERIES = 150


def _woord(a: int, l: int, w: int) -> str:
    return f"w{a:02d}{l}{w:02d}"


def _lid_tekst(a: int, l: int) -> str:
    return " ".join(_woord(a, l, w) for w in range(MARKERINGEN_PER_LID))


def _snapshot(artikelen: int, doel_iri: str) -> dict:
    nodes = [dict(bron_iri=WET, parent_iri="", type="Wet", label="Termijnwet", tekst="")]
    for a in range(1, artikelen + 1):
        art = f"{WET}:artikel:{a}"
        nodes.append(dict(bron_iri=art, parent_iri=WET, type="Artikel", label=f"Artikel {a}", tekst=""))
        for l in range(1, LEDEN_PER_ARTIKEL + 1):
            nodes.append(dict(bron_iri=f"{art}:lid:{l}", parent_iri=art, type="Lid", label=f"Lid {l}",
                              tekst=_lid_tekst(a, l)))
    for i, n in enumerate(nodes):
        n.update(bron_hash=hashlib.sha256(n["tekst"].encode()).hexdigest(), volgorde=i, bwb_id="BWBR0099999")
    return dict(snapshot_id=store.digest(nodes), doel=next(n for n in nodes if n["bron_iri"] == doel_iri), nodes=nodes)


class Graaf:
    """Nep-resolver voor de seed; telt hoe vaak de graaf gelezen wordt."""

    def __init__(self):
        self.artikelen = 0
        self.gelezen = 0

    async def resolve(self, doel):
        self.gelezen += 1
        return _snapshot(self.artikelen, doel.get("bron_iri") or WET)


@pytest.fixture
def graaf(monkeypatch):
    g = Graaf()
    monkeypatch.setattr(werkgebieden, "_resolve_bron", g.resolve)
    monkeypatch.setattr(werkgebieden, "_lees_bron", g.resolve)
    return g


async def _annoteer(artikelen: int) -> list[dict[str, str]]:
    """Per lid twaalf markeringen, één per woord; terug per lid: klasse → element-id."""
    per_lid = []
    for a in range(1, artikelen + 1):
        for l in range(1, LEDEN_PER_ARTIKEL + 1):
            iri = f"{WET}:artikel:{a}:lid:{l}"
            snap = _snapshot(artikelen, iri)
            node = store.nodes_van(snap)[iri]
            elementen, start = [], 0
            for w, klasse in enumerate(KLASSEN):
                woord = _woord(a, l, w)
                eind = start + len(woord)
                elementen.append(dict(klasse=klasse, tekst=woord, ankers=[dict(
                    bron_iri=iri, start=start, eind=eind, tekst=woord, bron_hash=node["bron_hash"])]))
                start = eind + 1
            uit = await store.batch(request(snap, elementen, batch_id=f"seed-{artikelen}-{a}-{l}"), snap, "lex")
            per_lid.append({e["klasse"]: e["id"] for e in uit["elementen"]})
    return per_lid


async def _seed(client, graaf, factor: int) -> dict:
    artikelen = 5 * factor
    graaf.artikelen = artikelen
    leden = await _annoteer(artikelen)
    assert len(leden) == 25 * factor

    wg = await _nieuw(client, naam=f"Termijnen ×{factor}")
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}", json={
        "verwachte_revisie": wg["revisie"],
        "praktijkvoorbeelden": [{"tekst": "Een ondernemer betaalt in termijnen."}, {"tekst": "Een termijn wordt gemist."}]})
    wg = r.json()
    for a in range(1, artikelen + 1):
        wg = (await _bron(client, wg, bron_iri=f"{WET}:artikel:{a}"))["werkgebied"]
    url = f"/v1/werkgebieden/{wg['id']}"

    async def begrip(naam: str, eid: str) -> dict:
        r = await client.post(f"{url}/begrippen", json={"inhoud": {"naam": naam, **DEF}, "element_ids": [eid],
                                                         "rol": "duiding"})
        assert r.status_code == 201, r.text
        return r.json()

    # 8 regels per ×1, elk met drie begrippen (regelbegrip, uitvoer, invoer) op de markeringen van één lid; daarna
    # losse begrippen tot 40 per ×1.
    begrippen, regels = [], []
    for i in range(8 * factor):
        ids = leden[i]
        b = {"regel": await begrip(f"bepalen bedrag {i}", ids["Afleidingsregel"]),
             "uit": await begrip(f"bedrag {i}", ids["Variabele en variabelewaarde"]),
             "in": await begrip(f"aantal {i}", ids["Rechtssubject"])}
        begrippen += b.values()
        inhoud = {"soort": "rekenregel", "regelbegrip_id": b["regel"]["id"], "uitvoer_begrip_id": b["uit"]["id"],
                  "lidwoord": "het",
                  "gevallen": [{"uitkomst": [{"soort": "waarde", "waarde": "1200"},
                                             {"soort": "woord", "woord": "gedeeld_door"},
                                             {"soort": "begrip", "begrip_id": b["in"]["id"]}]}],
                  "voorbeelden": [{"uitvoer": "100", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "12"}]}]}
        r = await client.post(_regel_url(wg), json={"inhoud": inhoud, "element_ids": [
            ids["Afleidingsregel"], ids["Rechtssubject"]]})
        assert r.status_code == 201, r.text
        regels.append(r.json())
    i = 0
    while len(begrippen) < 40 * factor:
        ids = leden[8 * factor + i % (17 * factor)]
        begrippen.append(await begrip(f"los begrip {i}", ids["Rechtsobject" if i % 2 else "Rechtsfeit"]))
        i += 1

    for i in range(20 * factor):
        ids = leden[i]
        r = await client.post(f"{url}/open-punten", json={"inhoud": {
            "soort": "interpretatiekeuze", "vraag": f"Lezing {i}?", "hangt_aan": [{"soort": "markering",
                                                                                   "id": ids["Voorwaarde"]}],
            "lezingen": [{"label": "A", "omschrijving": "Per termijn.",
                          "grondslag": [{"soort": "bron", "id": f"{WET}:artikel:1"}]},
                         {"label": "B", "omschrijving": "Over het jaar."}]}})
        assert r.status_code == 201, r.text

    for s in range(2 * factor):
        stappen = [{"gebeurtenis": f"gebeurtenis {s}.{n}", "soort": "handeling",
                    "toestand_voor": [{"tekst": "schuld"}], "toestand_na": [{"tekst": f"stand {n}"}]}
                   for n in range(6)]
        r = await client.post(_scenario_url(wg), json={"inhoud": {
            "naam": f"Scenario {s}", "happy": s == 0, "praktijkvoorbeeld_id": wg["praktijkvoorbeelden"][s % 2]["id"],
            "rechtssubject": {"rol": "de belastingschuldige"}, "stappen": stappen}})
        assert r.status_code == 201, r.text
        r = await client.post(_scenario_url(wg, r.json()["id"], "naspelingen"))
        assert r.status_code == 201, r.text
    return wg


async def _meet(client, graaf, pad: str) -> tuple[int, float, int]:
    """Een GET op `pad`: het aantal queries, de tijd en hoe vaak de graaf gelezen werd."""
    queries = 0

    def tel(*_):
        nonlocal queries
        queries += 1

    engine = db.get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", tel)
    gelezen = graaf.gelezen
    try:
        t = time.perf_counter()
        r = await client.get(pad)
        duur = time.perf_counter() - t
    finally:
        event.remove(engine, "before_cursor_execute", tel)
    assert r.status_code == 200, r.text
    return queries, duur, graaf.gelezen - gelezen


async def _meting(client, graaf, factor: int) -> dict:
    wg = await _seed(client, graaf, factor)
    uit = {}
    for naam, pad in (("toets", "toets"), ("herleiding", "herleiding")):
        await _meet(client, graaf, f"/v1/werkgebieden/{wg['id']}/{pad}")  # de eerste keer warmt de cache op
        uit[naam] = await _meet(client, graaf, f"/v1/werkgebieden/{wg['id']}/{pad}")
    print(f"×{factor}: " + ", ".join(f"{n} {q} queries, {d * 1000:.0f} ms, graaf {g}×" for n, (q, d, g) in uit.items()))
    return uit


async def test_de_toets_en_de_herleiding_schalen_niet_mee(client, graaf):
    """De getallen staan bij de grenzen hierboven en in `docs/architectuur/plan-methode-gaten-fase3.md` §7."""
    een = await _meting(client, graaf, 1)
    twee = await _meting(client, graaf, 2)
    for naam in ("toets", "herleiding"):
        (q1, d1, _), (q2, d2, _) = een[naam], twee[naam]
        assert q2 - q1 <= MAX_EXTRA_QUERIES_BIJ_X2 and q2 <= MAX_QUERIES, f"{naam}: {q1} queries bij ×1, {q2} bij ×2"
        assert d1 < MAX_SECONDEN and d2 < MAX_SECONDEN, f"{naam}: {d1:.2f} s bij ×1, {d2:.2f} s bij ×2"
