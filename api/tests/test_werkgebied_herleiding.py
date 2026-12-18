"""Het traceerbaarheidsoverzicht (G4, `docs/architectuur/plan-methode-gaten-fase3.md` §4): elk begrip, elke regel, elk
open punt en elke scenariostap tot de bronnode herleid, per soort en per scenario, met `zonder_bron` bovenaan,
`rust_op_contextbron`, een vast aantal queries en een csv met één regel per schakel."""
from __future__ import annotations

import csv
import io
import typing

from sqlalchemy import event, update

from app import db, werkgebied_herleiding as herleiding
from app.open_punt_contracts import Aanhaking
from gedeelde_bron import ONE, TWO, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _annoteer, _begrip, _inhoud
from test_scenarios import _happy, _url as _scenario_url, _wg_met_voorbeelden

WG = "/v1/werkgebieden"


async def _opzet(client, *, context: bool = False):
    """Lid 1 om te analyseren; met `context` lid 2 als contextbron, anders lid 2 ook om te analyseren."""
    ids = await _annoteer()
    wg = await _wg_met_voorbeelden(client)
    wg = (await _bron(client, wg, bron_iri=ONE, bereik="node"))["werkgebied"]
    wg = (await _bron(client, wg, bron_iri=TWO, bereik="node", rol="context" if context else "analyseren"))["werkgebied"]
    return wg, ids


async def _lees(client, wg, ingang="soort") -> dict:
    r = await client.get(f"{WG}/{wg['id']}/herleiding", params={"ingang": ingang})
    assert r.status_code == 200, r.text
    return r.json()


async def _zonder_passage(client, wg, naam, eid) -> dict:
    """Een begrip waarvan de passage weg is (de koppeling verwijderd): via de api bestaat een begrip nooit zonder."""
    b = await _begrip(client, wg, naam, eid, rol="definitie")
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrip_koppelingen).where(db.begrip_koppelingen.c.begrip_id == b["id"])
                           .values(verwijderd=db.utcnow()))
    return b


def _groep(doc, soort) -> list[dict]:
    return next(g for g in doc["groepen"] if g["soort"] == soort)["rijen"]


async def _regel(client, wg, ids, geval: str = "") -> dict:
    begrippen = {"regel": await _begrip(client, wg, "bepalen termijnbedrag", ids["ar"]),
                 "uit": await _begrip(client, wg, "termijnbedrag", ids["var"]),
                 "in": await _begrip(client, wg, "aantal termijnen", ids["rs"])}
    inhoud = _inhoud(begrippen)
    if geval:
        inhoud["gevallen"][0]["label"] = geval
    r = await client.post(f"{WG}/{wg['id']}/regels", json={"inhoud": inhoud,
                                                           "element_ids": [ids["ar"]]})
    assert r.status_code == 201, r.text
    return r.json()


async def test_per_soort_elk_resultaat_tot_zijn_bronnode(client):
    wg, ids = await _opzet(client)
    regel = await _regel(client, wg, ids)
    los = await _zonder_passage(client, wg, "afwijkende termijn", ids["ar"])
    punt = (await client.post(f"{WG}/{wg['id']}/open-punten", json={"inhoud": {
        "soort": "onderzoekspunt", "vraag": "Telt een deeltermijn mee?",
        "hangt_aan": [{"soort": "regel", "id": regel["id"]}, {"soort": "markering", "id": ids["rs"]}]}})).json()
    stap = {"gebeurtenis": "indienen van een verzoek", "rechtsfeit": {"markering_id": ids["rs"]}}
    s = (await client.post(_scenario_url(wg), json={"inhoud": _happy(wg, stappen=[stap, {"gebeurtenis": "wachten"}])})).json()

    doc = await _lees(client, wg)
    assert doc["schema"] == "herleiding-v1" and doc["ingang"] == "soort"
    assert [g["soort"] for g in doc["groepen"]] == ["begrip", "regel", "open_punt", "stap"]

    begrippen = _groep(doc, "begrip")
    assert begrippen[0]["id"] == los["id"] and begrippen[0]["zonder_bron"] and begrippen[0]["ketens"] == []
    termijnbedrag = next(r for r in begrippen if r["label"] == "termijnbedrag")
    (pad,) = termijnbedrag["ketens"]
    assert [x["soort"] for x in pad] == ["markering", "bronnode"]
    assert pad[0]["id"] == ids["var"] and pad[0]["rol"] == "duiding"
    assert pad[1]["id"] == ONE and pad[1]["rol_bronselectie"] == "analyseren"
    assert pad[1]["artikel"] == "9" and pad[1]["lid"] == "1" and pad[1]["label"] == "Lid 1"
    assert not termijnbedrag["zonder_bron"] and termijnbedrag["rust_op_contextbron"] == []

    (r,) = _groep(doc, "regel")
    assert r["id"] == regel["id"] and r["label"] == "bepalen termijnbedrag" and r["stand"] == "concept"
    assert [(p[0]["soort"], p[0]["rol"], p[-1]["id"]) for p in r["ketens"]] == [("markering", "grondslag", ONE)]

    (p,) = _groep(doc, "open_punt")
    assert p["id"] == punt["id"] and p["stand"] == "open"
    assert [[x["soort"] for x in k] for k in p["ketens"]] == [["regel", "markering", "bronnode"], ["markering", "bronnode"]]
    assert {b["id"] for b in p["bronnen"]} == {ONE, TWO}

    stappen = _groep(doc, "stap")
    assert [x["label"] for x in stappen] == ["S01.2 wachten", "S01.1 indienen van een verzoek"]   # zonder bron eerst
    assert stappen[0]["zonder_bron"] and stappen[0]["scenario_id"] == s["id"]
    assert [(x["soort"], x.get("rol")) for x in stappen[1]["ketens"][0]] == [("markering", "rechtsfeit"), ("bronnode", None)]
    assert doc["telling"] == {"rijen": 8, "zonder_bron": 2, "rust_op_contextbron": 0}


async def test_een_contextbron_is_een_gat_met_de_regel_van_de_afleidingsregels(client):
    wg, ids = await _opzet(client, context=True)
    await _begrip(client, wg, "aantal termijnen", ids["rs"])          # lid 2: de contextbron
    await _begrip(client, wg, "termijnbedrag", ids["var"])            # lid 1: om te analyseren
    doc = await _lees(client, wg)
    rijen = {r["label"]: r for r in _groep(doc, "begrip")}
    assert rijen["aantal termijnen"]["rust_op_contextbron"] == [wg["bronnen"][1]["label"] or TWO]
    assert rijen["aantal termijnen"]["bronnen"][0]["rol_bronselectie"] == "context"
    assert rijen["termijnbedrag"]["rust_op_contextbron"] == []
    assert doc["telling"]["rust_op_contextbron"] == 1


async def test_de_ingang_scenario_neemt_de_selectie_van_het_naspelen(client):
    wg, ids = await _opzet(client)
    b = await _begrip(client, wg, "verzoek", ids["rs"], rol="definitie")
    # De stap noemt alleen de markering als bron: het begrip op die markering hoort er via de stapselectie bij.
    stap = {"gebeurtenis": "indienen van een verzoek", "bronnen": [{"soort": "markering", "id": ids["rs"]}]}
    s = (await client.post(_scenario_url(wg), json={"inhoud": _happy(wg, stappen=[stap])})).json()
    doc = await _lees(client, wg, "scenario")
    (groep,) = doc["groepen"]
    assert groep["soort"] == "scenario" and groep["id"] == s["id"] and groep["label"] == "S01 Uitstel verleend"
    (rij,) = groep["rijen"]
    soorten = [[x["soort"] for x in k] for k in rij["ketens"]]
    assert ["markering", "bronnode"] in soorten and ["begrip", "markering", "bronnode"] in soorten
    assert next(k for k in rij["ketens"] if k[0]["soort"] == "begrip")[0]["id"] == b["id"]
    # Dezelfde selectie als de naspeelmodus.
    ctx = (await client.get(_scenario_url(wg, s["id"], "naspelen"))).json()
    assert [x["id"] for x in ctx["stappen"][0]["begrippen"]] == [b["id"]]


async def test_elke_soort_aanhaking_heeft_een_keten(client):
    soorten = typing.get_args(Aanhaking.model_fields["soort"].annotation)
    assert set(herleiding.AANHAKINGEN) == set(soorten)
    wg, ids = await _opzet(client)
    regel = await _regel(client, wg, ids, geval="A")
    b = await _begrip(client, wg, "verzoek", ids["rs"], rol="definitie")
    s = (await client.post(_scenario_url(wg), json={"inhoud": _happy(wg, stappen=[
        {"gebeurtenis": "verzoek", "rechtsfeit": {"markering_id": ids["rs"]}}])})).json()
    stap_id = s["inhoud"]["stappen"][0]["id"]
    aan = [{"soort": "regel", "id": regel["id"]}, {"soort": "geval", "id": regel["id"], "geval": "A"},
           {"soort": "markering", "id": ids["var"]}, {"soort": "begrip", "id": b["id"]},
           {"soort": "werkgebied", "id": wg["id"]}, {"soort": "stap", "id": stap_id, "scenario": s["id"]}]
    r = await client.post(f"{WG}/{wg['id']}/open-punten", json={"inhoud": {
        "soort": "interpretatiekeuze", "vraag": "Welke lezing?", "hangt_aan": aan,
        "lezingen": [{"label": "A", "omschrijving": "Ruim.", "grondslag": [{"soort": "bron", "id": TWO}]},
                     {"label": "B", "omschrijving": "Smal."}]}})
    assert r.status_code == 201, r.text
    punt = r.json()
    r = await client.post(f"{WG}/{wg['id']}/open-punten/{punt['id']}/besluit",
                          json={"verwachte_revisie": punt["revisie"], "gekozen": "A", "motivering": "Ruim.",
                                "methode": "grammaticaal"})
    assert r.status_code == 200, r.text
    (rij,) = _groep(await _lees(client, wg), "open_punt")
    eerste = {k[0]["soort"] for k in rij["ketens"]}
    assert eerste == {"regel", "markering", "begrip", "werkgebied", "stap", "lezing"}
    assert all(k[-1]["soort"] == "bronnode" for k in rij["ketens"])
    lezing = next(k for k in rij["ketens"] if k[0]["soort"] == "lezing")
    assert lezing[1]["id"] == TWO and lezing[0]["label"] == "Lezing A"
    # Een deelvraag als aanhaking: haar bronnen.
    g = herleiding._Gegevens()
    g.deelvragen = {"dv1": {"id": "dv1", "vraag": "Wanneer?", "bronnen": []}}
    assert herleiding.AANHAKINGEN["deelvraag"](g, {"soort": "deelvraag", "id": "dv1"}) == [
        [{"soort": "deelvraag", "id": "dv1", "label": "Wanneer?"}]]


async def test_geen_query_per_koppeling(client):
    wg, ids = await _opzet(client)
    await _begrip(client, wg, "een", ids["ar"], rol="definitie")
    tel: list[str] = []

    def noteer(_conn, _cursor, statement, *_rest):
        tel.append(statement)

    motor = db.get_engine().sync_engine
    event.listen(motor, "before_cursor_execute", noteer)
    try:
        await _lees(client, wg)
        weinig = len(tel)
        for naam, eid in (("twee", ids["var"]), ("drie", ids["rs"]), ("vier", ids["ar"]), ("vijf", ids["var"])):
            await _begrip(client, wg, naam, eid, rol="definitie")
        await _regel(client, wg, ids)
        tel.clear()
        await _lees(client, wg)
    finally:
        event.remove(motor, "before_cursor_execute", noteer)
    assert len(tel) == weinig


async def test_de_csv_heeft_een_regel_per_schakel(client):
    wg, ids = await _opzet(client)
    await _begrip(client, wg, "termijnbedrag", ids["var"])
    await _zonder_passage(client, wg, "=SOM(1)", ids["ar"])           # zonder bron, en de formuleverdediging
    r = await client.get(f"{WG}/{wg['id']}/herleiding", params={"formaat": "csv"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert 'filename="herleiding-soort-' in r.headers["content-disposition"]
    rijen = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert list(rijen[0]) == list(herleiding.KOLOMMEN)
    assert rijen[0]["resultaat"] == "'=SOM(1)" and rijen[0]["zonder_bron"] == "ja" and rijen[0]["schakel"] == ""
    schakels = [(x["schakel"], x["element_id"], x["artikel"], x["lid"], x["rol_bronselectie"]) for x in rijen[1:]]
    assert schakels == [("markering", ids["var"], "", "", ""), ("bronnode", ONE, "9", "1", "analyseren")]
    r = await client.get(f"{WG}/{wg['id']}/herleiding", params={"ingang": "scenario", "download": "true"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")


async def test_een_onbekend_werkgebied_of_ingang(client):
    assert (await client.get(f"{WG}/bestaat-niet/herleiding")).status_code == 404
    wg = await _nieuw(client)
    assert (await client.get(f"{WG}/{wg['id']}/herleiding", params={"ingang": "boom"})).status_code == 422
    doc = await _lees(client, wg, "scenario")
    assert doc["groepen"] == [] and doc["telling"]["rijen"] == 0
