"""Voorstellen van Lex (spoor D, levering 3): het manifest, runs, de uitkomst van graph-qa en de
besluiten over betekenisgroepen."""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import update

from app import annotatie_v2_store as store, begrip_manifest, begrip_onderzoek, db
from gedeelde_bron import ART, ONE, TWO, element, request, snapshot
from gedeelde_bron import ART2, _bron, _nieuw, client, database, graaf, snapshot2  # noqa: F401

SETS = Path(__file__).resolve().parents[2] / "docs" / "wetsanalyse" / "referentieset-begrippen"
VECTOREN = json.loads((SETS / "manifest-id.vectoren.json").read_text())


# --- het manifest -------------------------------------------------------------------------------

@pytest.mark.parametrize("vector", VECTOREN["vectoren"], ids=lambda v: v["set"])
def test_het_manifest_id_rekent_zoals_de_keten(vector):
    d = SETS / vector["set"]
    bronnen = json.loads((d / "bronnen.json").read_text())["bronnen"]
    formuleringen = json.loads((d / "cases.json").read_text())["formuleringen"]
    assert begrip_manifest.manifest_id(bronnen, formuleringen) == vector["manifest_id"]


async def _annoteer() -> dict[str, str]:
    """Twee keer "Alfa" in lid 1, "Beta" in lid 2, "Deze" in de AWR, en één element over twee leden."""
    snap = snapshot()
    a1, a2, b = element(snap, ONE, 2, 6), element(snap, ONE, 7, 11), element(snap, TWO, 0, 4)
    multi = dict(klasse="Voorwaarde", tekst=a1["tekst"] + " " + b["tekst"], ankers=[*a1["ankers"], *b["ankers"]])
    uit = await store.batch(request(snap, [a1, a2, b, multi]), snap, "lex")
    snap2 = snapshot2()
    uit2 = await store.batch(request(snap2, [element(snap2, ART2, 0, 4)], batch_id="awr"), snap2, "lex")
    ids: dict[str, str] = {}
    for e in uit["elementen"] + uit2["elementen"]:
        sleutel = "multi" if len(e["ankers"]) > 1 else {(ONE, 2): "alfa1", (ONE, 7): "alfa2", (TWO, 0): "beta",
                                                         (ART2, 0): "awr"}[(e["ankers"][0]["bron_iri"], e["ankers"][0]["start"])]
        ids[sleutel] = e["id"]
    return ids


async def _werkgebied(client) -> dict:
    wg = await _nieuw(client)
    wg = (await _bron(client, wg, bron_iri=ART))["werkgebied"]
    return (await _bron(client, wg, bron_iri=ART2, rol="context"))["werkgebied"]


async def _start(client, wg, status=None) -> dict:
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen-runs")
    if status:
        assert r.status_code == status, r.text
    return r.json()


def _groep(gid: str, leden: list[str], naam="alfa", **extra) -> dict:
    return {"id": gid, "leden": leden, "aandacht": "groen", "uitleg": ["Zelfde term"], "conflicten": [],
            "voorstel": {"naam": naam, **extra}}


async def _uitkomst(client, wg, run, groepen, **extra):
    return await client.put(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}/uitkomst",
                            json={"manifest_id": run["manifest_id"], "groepen": groepen, **extra})


async def test_het_manifest_draagt_wat_de_keten_nodig_heeft(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg, 201)
    run = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}", params={"manifest": True})).json()
    m = run["manifest"]
    assert {f["element_id"] for f in m["formuleringen"]} == {ids["alfa1"], ids["alfa2"], ids["beta"], ids["awr"]}
    # Het element over twee leden past niet in een Formulering: overgeslagen, met reden.
    assert [x["element_id"] for x in run["overgeslagen"]] == [ids["multi"]]
    assert all(sorted(f) == VECTOREN["velden"]["formulering"] for f in m["formuleringen"])
    assert all(sorted(b) == VECTOREN["velden"]["bron"] for b in m["bronnen"])
    per_bron = {b["bron_iri"]: b for b in m["bronnen"]}
    assert per_bron[ONE]["regeling"] == "BWBR0004770" and per_bron[ART2]["regeling"] == "BWBR0002320"
    assert per_bron[ONE]["label"] == "Artikel 9 · Lid 1 – Wet"
    for f in m["formuleringen"]:                                    # letterlijk op het anker
        assert per_bron[f["bron_iri"]]["tekst"][f["start"]:f["eind"]] == f["tekst"]
    assert run["manifest_id"] == begrip_manifest.manifest_id(m["bronnen"], m["formuleringen"])


async def test_een_tweede_start_op_hetzelfde_manifest_rekent_niet_opnieuw(client):
    await _annoteer()
    wg = await _werkgebied(client)
    a = await _start(client, wg, 201)
    b = await _start(client, wg, 200)
    assert (a["id"], b["nieuw"]) == (b["id"], False)
    # Een vastgelopen run mag opnieuw.
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrippen_runs).values(gewijzigd=db.utcnow() - timedelta(minutes=10)))
    c = await _start(client, wg, 201)
    assert c["id"] != a["id"]


KETEN = {"pijplijn": "begrippen_v1", "versies": {"groeperen": "3", "landing": "1"}}


async def test_een_klare_run_van_een_andere_keten_rekent_opnieuw(client):
    """Acceptatie 10 dec 2026: na bundel 2 kwam de run van de vorige keten terug, en de nieuwe keten rekende nooit."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    pad = f"/v1/werkgebieden/{wg['id']}/begrippen-runs"
    oud = (await client.post(pad, json={"keten": {**KETEN, "versies": {"groeperen": "2"}}})).json()
    # Een lopende run van een andere keten nemen we over: anders rekenen twee ketens tegelijk.
    r = await client.post(pad, json={"keten": KETEN})
    assert (r.status_code, r.json()["id"]) == (200, oud["id"])
    meting = {"pijplijn": "begrippen_v1", "versies": {"groeperen": "2"}}
    assert (await _uitkomst(client, wg, oud, [_groep("Gabc123", [ids["alfa1"], ids["alfa2"]])],
                            meting=meting)).status_code == 200
    # Dezelfde keten: de klare run komt terug; zonder keten (een oudere graph-qa) ook.
    for body in ({"keten": {**KETEN, "versies": {"groeperen": "2"}}}, {}, None):
        r = await client.post(pad, json=body) if body is not None else await client.post(pad)
        assert (r.status_code, r.json()["id"]) == (200, oud["id"]), body
    # Een andere keten: een nieuwe run op hetzelfde manifest, en die is de laatste.
    nieuw = await client.post(pad, json={"keten": KETEN})
    assert nieuw.status_code == 201 and nieuw.json()["id"] != oud["id"]
    assert nieuw.json()["manifest_id"] == oud["manifest_id"]
    laatste = (await client.get(f"{pad}/laatste")).json()["run"]
    assert laatste["id"] == nieuw.json()["id"]
    r = await client.post(pad, json={"keten": {"pijplijn": "", "versies": {}}})
    assert r.status_code == 422


async def test_te_weinig_passages_is_geen_run(client):
    wg = await _werkgebied(client)
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen-runs")
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "te_weinig_passages"


# --- de uitkomst ----------------------------------------------------------------------------------

async def test_de_uitkomst_wordt_getoetst_en_is_idempotent(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    goed = [_groep("Gabc123", [ids["alfa1"], ids["alfa2"]])]
    r = await _uitkomst(client, wg, run, [_groep("Gabc123", [ids["alfa1"], "verzonnen"])])
    assert r.status_code == 422 and r.json()["detail"]["element_ids"] == ["verzonnen"]
    r = await client.put(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}/uitkomst",
                         json={"manifest_id": "Manders", "groepen": goed})
    assert r.status_code == 422
    assert (await _uitkomst(client, wg, run, goed)).json()["status"] == "klaar"
    assert (await _uitkomst(client, wg, run, goed)).status_code == 200          # nog eens: hetzelfde
    assert (await _uitkomst(client, wg, run, [_groep("Gdef456", [ids["alfa1"], ids["beta"]])])).status_code == 409

    # De telling voor het overzicht: één groep wacht op een besluit.
    telling = (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen/telling")).json()
    assert telling == {"open": 1, "geparkeerd": 0}
    g = (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()
    [groep] = g["groepen"]
    assert groep["besluit"] == "open"
    assert [(x["tekst"], x["vindplaats"]) for x in groep["leden"]] == [("Alfa", "Artikel 9 · Lid 1 – Wet")] * 2
    # De dekking van de begrippen leest dezelfde leden zonder de groepen op te bouwen (`open_leden`).
    from app import begrippen_run_store
    async with db.get_engine().connect() as conn:
        klaar = await begrippen_run_store._laatste_klare(conn, wg["id"])
        assert await begrippen_run_store.open_leden(conn, wg["id"], klaar) == {x["element_id"] for x in groep["leden"]}
    dekking = (await client.get(f"/v1/werkgebieden/{wg['id']}/dekking")).json()
    assert {e["element_id"]: e["stand"] for e in dekking["elementen"]}[ids["alfa1"]] == "voorstel"


async def test_mislukt_en_loopt(client):
    await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    base = f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}"
    assert (await client.post(f"{base}/loopt")).json()["status"] == "loopt"
    r = await client.post(f"{base}/mislukt", json={"reden": "spaCy ontbreekt"})
    assert (r.json()["status"], r.json()["reden"]) == ("mislukt", "spaCy ontbreekt")
    # Na een mislukte run mag een nieuwe start.
    assert (await _start(client, wg, 201))["id"] != run["id"]


# --- besluiten over groepen --------------------------------------------------------------------------

async def test_akkoord_zonder_reden_maakt_een_concept_met_de_letterlijke_definitie(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gabc123", [ids["alfa1"], ids["alfa2"]], definitie="de eerste letter",
                                              definitie_vindplaats="Artikel 9 · Lid 1 – Wet")])
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/akkoord",
                          json={"groep_ids": ["Gabc123"], "naam": "Alfa"})
    assert r.status_code == 201, r.text
    b = r.json()["begrip"]
    assert (b["status"], b["inhoud"]["definitie"], b["inhoud"]["definitie_herkomst"]) == ("concept", "de eerste letter", "letterlijk")
    assert {(k["element_id"], k["rol"]) for k in b["koppelingen"]} == {(ids["alfa1"], "duiding"), (ids["alfa2"], "duiding")}
    groep = (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()["groepen"][0]
    assert (groep["besluit"], groep["begrip_id"]) == ("overgenomen", b["id"])
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen/telling")).json() == {"open": 0, "geparkeerd": 0}
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/akkoord", json={"groep_ids": ["Gabc123"], "naam": "Alfa"})
    assert r.status_code == 409


async def test_combineren_en_splitsen(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]]),
                                      _groep("Gbbb222", [ids["beta"], ids["awr"]], naam="beta")])
    base = f"/v1/werkgebieden/{wg['id']}/groepen"
    # Splitsen: alleen een deel van de leden; een lid van buiten de groepen mag niet.
    r = await client.post(f"{base}/akkoord", json={"groep_ids": ["Gbbb222"], "naam": "Beta", "element_ids": [ids["alfa1"]]})
    assert r.status_code == 422
    r = await client.post(f"{base}/akkoord", json={"groep_ids": ["Gbbb222"], "naam": "Beta", "element_ids": [ids["beta"]]})
    assert [k["element_id"] for k in r.json()["begrip"]["koppelingen"]] == [ids["beta"]]
    # Splitsen laat de rest staan (fase D): Gbbb222 blijft open met alleen de AWR-passage.
    g = {x["id"]: x for x in (await client.get(base)).json()["groepen"]}
    assert (g["Gbbb222"]["besluit"], [x["element_id"] for x in g["Gbbb222"]["leden"]]) == ("open", [ids["awr"]])
    assert g["Gbbb222"]["afgehandeld"] == 1
    # Een passage die al een begrip werd, kan dat niet nog eens.
    r = await client.post(f"{base}/akkoord", json={"groep_ids": ["Gbbb222"], "naam": "Beta", "element_ids": [ids["beta"]]})
    assert r.status_code == 409 and r.json()["detail"]["element_ids"] == [ids["beta"]]
    # Combineren neemt de rest: daarna zijn beide groepen overgenomen.
    r = await client.post(f"{base}/akkoord", json={"groep_ids": ["Gaaa111", "Gbbb222"], "naam": "Samen"})
    assert r.status_code == 201
    assert {k["element_id"] for k in r.json()["begrip"]["koppelingen"]} == {ids["alfa1"], ids["alfa2"], ids["awr"]}
    assert {x["besluit"] for x in (await client.get(base)).json()["groepen"]} == {"overgenomen"}


async def test_combineren_van_twee_open_groepen(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]]),
                                      _groep("Gbbb222", [ids["beta"], ids["awr"]], naam="beta")])
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/akkoord",
                          json={"groep_ids": ["Gaaa111", "Gbbb222"], "naam": "Samen"})
    assert r.status_code == 201
    assert len(r.json()["begrip"]["koppelingen"]) == 4
    assert {g["besluit"] for g in (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()["groepen"]} == {"overgenomen"}


async def test_koppelen_aan_een_bestaand_begrip_dat_erop_lijkt(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    bestaand = (await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen", json={
        "inhoud": {"naam": "De Alfa"}, "element_ids": [ids["awr"]], "rol": "context"})).json()
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]])])
    groep = (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()["groepen"][0]
    assert [x["begrip_id"] for x in groep["lijkt_op"]] == [bestaand["id"]]      # naam = term, zonder lidwoord
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/Gaaa111/koppelen", json={"begrip_id": bestaand["id"]})
    assert r.status_code == 200 and len(r.json()["koppelingen"]) == 3       # de twee van de groep en de context


async def test_lijkt_op_noemt_een_generiek_begrip_en_koppelen_is_het_gaan_gebruiken(client):
    """ADR-006: het werkgebied gebruikt het begrip nog niet; Lex noemt het, en koppelen voegt het gebruik toe."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = (await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen", json={
        "inhoud": {"naam": "De Alfa"}, "element_ids": [ids["awr"]], "rol": "context"})).json()
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrippen).where(db.begrippen.c.id == b["id"]).values(
            werkgebied_id=None, status="geaccordeerd"))
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]])])
    groep = (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()["groepen"][0]
    assert [(x["begrip_id"], x["generiek"]) for x in groep["lijkt_op"]] == [(b["id"], True)]
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}")).status_code == 404
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/Gaaa111/koppelen", json={"begrip_id": b["id"], "akkoord": True})
    assert r.status_code == 200, r.text
    assert len(r.json()["koppelingen"]) == 3 and r.json()["status"] == "geaccordeerd"   # plus de context van het begin


async def test_een_afwijzing_blijft_staan_als_de_groep_terugkomt(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]])])
    await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/Gaaa111/afwijzen", json={"reden": "Verschillende betekenis"})
    # Een nieuwe annotatie: ander manifest, dus de laatste run is verouderd en er komt een nieuwe.
    snap2 = snapshot2()
    await store.batch(request(snap2, [element(snap2, ART2, 5, 8)], batch_id="awr2", revisions={ART2: 1}), snap2, "lex")
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/laatste")).json()["run"]["verouderd"] is True
    run2 = await _start(client, wg, 201)
    await _uitkomst(client, wg, run2, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]])])
    groep = (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()["groepen"][0]
    assert (groep["besluit"], groep["reden"]) == ("afgewezen", "Verschillende betekenis")
    # En heropenen draait het terug.
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/Gaaa111/heropenen")
    assert r.json()["groepen"][0]["besluit"] == "open"


async def test_afwijzen_met_buiten_behandeling_laat_de_passages_niet_terugvallen(client):
    """P21: "geen begrip" is een besluit over de passages. Zonder dat besluit vallen ze terug op te verwerken."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]])])
    url = f"/v1/werkgebieden/{wg['id']}/groepen/Gaaa111/afwijzen"
    r = await client.post(url, json={"reden": "Een verwijzingsformule, geen begrip.", "passages": "buiten_behandeling"})
    assert r.status_code == 200, r.text
    assert r.json()["groepen"][0]["besluit"] == "afgewezen"
    d = (await client.get(f"/v1/werkgebieden/{wg['id']}/dekking")).json()
    per = {e["element_id"]: e for e in d["elementen"]}
    for eid in (ids["alfa1"], ids["alfa2"]):
        assert per[eid]["stand"] == "buiten_behandeling"
        assert per[eid]["buiten_behandeling"]["reden"] == "Een verwijzingsformule, geen begrip."
    # Een tweede keer: de groep blijft afgewezen en de passages staan al buiten behandeling.
    r = await client.post(url, json={"reden": "Nog eens", "passages": "buiten_behandeling"})
    assert r.status_code == 200


async def test_afwijzen_zonder_keuze_laat_de_passages_open(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]])])
    await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/Gaaa111/afwijzen", json={"reden": "Later bekijken"})
    d = (await client.get(f"/v1/werkgebieden/{wg['id']}/dekking")).json()
    assert {e["stand"] for e in d["elementen"] if e["element_id"] in (ids["alfa1"], ids["alfa2"])} == {"te_verwerken"}


async def test_een_twijfelvraag_beantwoorden(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [], vragen=[{"kandidaat_id": "P1", "van": ids["alfa1"], "naar": ids["beta"]}])
    base = f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}/vragen"
    assert (await client.post(f"{base}/P9", json={"antwoord": "samen"})).status_code == 404
    r = await client.post(f"{base}/P1", json={"antwoord": "apart"})
    assert r.json()["vragen_besluiten"]["P1"]["antwoord"] == "apart"
    # De werkplek toont de vraag letterlijk: ook passages buiten een groep komen mee.
    g = (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()
    assert set(g["passages"]) == {ids["alfa1"], ids["beta"]}
    assert (g["passages"][ids["beta"]]["tekst"], g["passages"][ids["beta"]]["vindplaats"]) == ("Beta", "Artikel 9 · Lid 2 – Wet")


async def test_samen_bij_een_twijfelvraag_maakt_een_begrip_ook_met_een_losse_passage(client):
    """Een twijfelvraag gaat meestal over passages die de keten níét groepeerde. "Samen" moet dan
    toch een begrip kunnen worden: de groep van de ene passage plus de andere, losse passage."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]])],
                    vragen=[{"kandidaat_id": "P1", "van": ids["alfa1"], "naar": ids["beta"]}])
    base = f"/v1/werkgebieden/{wg['id']}/groepen/akkoord"
    r = await client.post(base, json={"groep_ids": ["Gaaa111"], "naam": "Alfa",
                                      "element_ids": [ids["alfa1"], ids["alfa2"], ids["beta"]]})
    assert r.status_code == 201, r.text
    assert {k["element_id"] for k in r.json()["begrip"]["koppelingen"]} == {ids["alfa1"], ids["alfa2"], ids["beta"]}
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()["groepen"][0]["besluit"] == "overgenomen"
    # Zonder groep: twee losse passages uit de voorstellen.
    r = await client.post(base, json={"groep_ids": [], "naam": "Deze", "element_ids": [ids["awr"]]})
    assert r.status_code == 201, r.text
    # Een passage buiten het manifest van de voorstellen, of helemaal niets: geweigerd.
    assert (await client.post(base, json={"groep_ids": [], "naam": "X", "element_ids": ["verzonnen"]})).status_code == 422
    assert (await client.post(base, json={"groep_ids": [], "naam": "X"})).status_code == 422


def test_de_vindplaats_noemt_de_regeling_bij_naam():
    """De wortel van de bronboom heet in de graaf kaal "Regeling"; de vindplaats in de voorstellen en
    de werkvoorraad gebruikt de citeertitel (acceptatie 15 okt 2026: "Artikel 9 · Lid 5 – Regeling")."""
    from app.werkgebied_inventaris import nodes_met_titel
    snap = {"doel": {"citeertitel": "Invorderingswet 1990"}, "nodes": [
        {"bron_iri": "urn:bwb:B", "parent_iri": "", "type": "Regeling", "label": "Regeling"},
        {"bron_iri": "urn:bwb:B:artikel:9", "parent_iri": "urn:bwb:B", "type": "Artikel", "label": "Artikel 9"},
        {"bron_iri": "urn:bwb:B:artikel:9:lid:5", "parent_iri": "urn:bwb:B:artikel:9", "type": "Lid", "label": "Lid 5"}]}
    nodes = nodes_met_titel(snap)
    assert begrip_manifest._vindplaats(nodes, "urn:bwb:B:artikel:9:lid:5") == "Artikel 9 · Lid 5 – Invorderingswet 1990"
    assert snap["nodes"][0]["label"] == "Regeling"                 # de snapshot zelf blijft ongemoeid
    from app.werkgebied_werkvoorraad import _regeling
    assert _regeling(nodes, "urn:bwb:B:artikel:9:lid:5") == "Invorderingswet 1990"


# --- de onderzoeksstand (spoor M) ---------------------------------------------------------------

async def test_een_run_draagt_haar_onderzoek(client):
    await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg, 201)
    assert run["onderzoek_id"].startswith("O")
    vol = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}", params={"manifest": True})).json()
    o = vol["onderzoek"]
    assert o["manifest_id"] == run["manifest_id"]
    # Zonder graaf geen verwijzingen: dat staat erbij, het is geen fout.
    assert {"wat": "verwijzingen vanaf de passages", "reden": "onbereikbaar"} in o["ontbrekend"]
    assert not {b["bron_iri"] for b in o["bronnen"]} & {b["bron_iri"] for b in vol["manifest"]["bronnen"]}
    assert vol["onderzoek_samenvatting"]["ontbrekend"] == {"onbereikbaar": 1}


async def test_na_een_storing_is_de_run_verouderd_ook_als_er_niets_bijkomt(client, monkeypatch):
    """Komt de graaf terug zonder dat de verwijzingen een bron opleveren, dan zijn de contextbronnen
    gelijk, maar is `onbereikbaar` weg: een andere onderzoeksstand, dus een nieuwe run."""
    await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg, 201)

    async def geen(iris):
        return []

    monkeypatch.setattr(begrip_onderzoek, "_graaf_verwijzingen", geen)
    laatste = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/laatste")).json()["run"]
    assert laatste["verouderd"] is True
    nieuw = await _start(client, wg, 201)
    assert nieuw["manifest_id"] == run["manifest_id"] and nieuw["onderzoek_id"] != run["onderzoek_id"]


async def test_een_ander_lid_ernaast_maakt_de_run_verouderd_zonder_ander_manifest(client, graaf):
    snap = snapshot()
    await store.batch(request(snap, [element(snap, ONE, 2, 6), element(snap, ONE, 7, 11)]), snap, "lex")
    wg = await _nieuw(client)
    wg = (await _bron(client, wg, bron_iri=ART, bereik="onderliggend"))["werkgebied"]
    run = await _start(client, wg, 201)
    vol = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}", params={"manifest": True})).json()
    # Lid 2 draagt geen annotatie: het is context, geen manifestbron.
    assert [b["bron_iri"] for b in vol["onderzoek"]["bronnen"]] == [TWO]
    assert vol["onderzoek"]["bronnen"][0]["reden"] == "zelfde_artikel"
    assert vol["onderzoek"]["bronnen"][0]["rol"] == "analyseren"

    graaf.tweede_lid = "Gamma"
    laatste = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/laatste")).json()["run"]
    assert laatste["verouderd"] is True
    nieuw = await _start(client, wg, 201)
    assert nieuw["manifest_id"] == run["manifest_id"] and nieuw["onderzoek_id"] != run["onderzoek_id"]


async def test_de_laatste_ronde_rekent_de_stand_niet_opnieuw_zolang_niets_veranderde(client, monkeypatch):
    """Het begrippenscherm vraagt de laatste ronde bij elk laden: manifest en onderzoek komen dan uit het geheugen,
    tot het werkgebied, de annotaties of de begrippen veranderen (`begrippen_run_store._huidige_stand`)."""
    from app import begrippen_run_store

    async def geen(iris):
        return []

    monkeypatch.setattr(begrip_onderzoek, "_graaf_verwijzingen", geen)
    await _annoteer()
    wg = await _werkgebied(client)
    await _start(client, wg, 201)
    gebouwd = []
    echt = begrip_onderzoek.manifest_en_onderzoek
    monkeypatch.setattr(begrip_onderzoek, "manifest_en_onderzoek",
                        lambda w, r: gebouwd.append(1) or echt(w, r))
    pad = f"/v1/werkgebieden/{wg['id']}/begrippen-runs/laatste"
    for _ in range(3):
        assert (await client.get(pad)).json()["run"]["verouderd"] is False
    assert len(gebouwd) == 1, "drie keer laden, één keer rekenen"

    # Een beslissing op een annotatie verhoogt het tijdperk: opnieuw rekenen.
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.annotatie_v2_state).values(revisie=db.annotatie_v2_state.c.revisie + 1))
    await client.get(pad)
    assert len(gebouwd) == 2

    # Na de vervaltijd ook.
    monkeypatch.setattr(begrippen_run_store, "STAND_TTL_S", 0)
    await client.get(pad)
    assert len(gebouwd) == 3


async def test_een_onvolledige_stand_wordt_niet_onthouden(client, monkeypatch):
    async def geen(iris):
        return []

    async def weg(iris):
        return None

    monkeypatch.setattr(begrip_onderzoek, "_graaf_verwijzingen", geen)
    await _annoteer()
    wg = await _werkgebied(client)
    await _start(client, wg, 201)
    monkeypatch.setattr(begrip_onderzoek, "_graaf_verwijzingen", weg)
    pad = f"/v1/werkgebieden/{wg['id']}/begrippen-runs/laatste"
    assert (await client.get(pad)).json()["run"]["verouderd"] is True
    monkeypatch.setattr(begrip_onderzoek, "_graaf_verwijzingen", geen)
    assert (await client.get(pad)).json()["run"]["verouderd"] is False, "de graaf is terug: meteen de echte stand"


async def test_een_vaste_reden_in_ontbrekend_houdt_de_cache_niet_tegen(client, monkeypatch):
    """Het budget of een regeling buiten de graaf is geen storing: de stand blijft onthouden (acceptatie, 17 dec 2026:
    Termijnen heeft altijd `budget` in `ontbrekend`, en rekende daardoor bij elk laden 4 s)."""
    async def geen(iris):
        return []

    monkeypatch.setattr(begrip_onderzoek, "_graaf_verwijzingen", geen)
    echt_bouw = begrip_onderzoek.bouw

    async def met_budget(*a, **k):
        uit = await echt_bouw(*a, **k)
        uit["onderzoek"]["ontbrekend"].append({"wat": "urn:bwb:BWBR0000001:artikel:1", "reden": "budget"})
        return uit

    monkeypatch.setattr(begrip_onderzoek, "bouw", met_budget)
    await _annoteer()
    wg = await _werkgebied(client)
    await _start(client, wg, 201)
    gebouwd = []
    echt = begrip_onderzoek.manifest_en_onderzoek
    monkeypatch.setattr(begrip_onderzoek, "manifest_en_onderzoek", lambda w, r: gebouwd.append(1) or echt(w, r))
    pad = f"/v1/werkgebieden/{wg['id']}/begrippen-runs/laatste"
    await client.get(pad)
    await client.get(pad)
    assert len(gebouwd) == 1
