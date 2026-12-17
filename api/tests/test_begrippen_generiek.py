"""Generieke begrippen (ADR-006): één begrip boven de werkgebieden, gebruikt zonder kopie, met passages per werkgebied."""
from __future__ import annotations

from rdflib import DCTERMS as DCT, SKOS, URIRef

from app import begrip_projectie, begrip_store, db, werkgebied_store
from gedeelde_bron import ART
from test_begrippen import DEFINITIE, _annoteer, _begrip, _keur_alles_goed, _url, _werkgebied
from test_begrippen import client, database, graaf, snapshot2  # noqa: F401
from gedeelde_bron import _bron, _nieuw


async def geaccordeerd(client, wg, ids, naam="Belastingschuldige") -> dict:
    """Een begrip door de poort: één passage, beoordeeld, met definitie en toelichting."""
    b = await _begrip(client, wg, [ids["lid1"]], naam=naam)
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {"naam": naam, **DEFINITIE}})
    assert r.status_code == 200, r.text
    b = r.json()
    r = await client.patch(_url(wg, b, "koppelingen", b["koppelingen"][0]["id"]),
                           json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})
    assert r.status_code == 200, r.text
    b = r.json()
    r = await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    return r.json()


async def generiek(client) -> tuple[dict, dict, dict]:
    ids = await _annoteer()
    await _keur_alles_goed(ids)
    wg = await _werkgebied(client)
    b = await geaccordeerd(client, wg, ids)
    r = await client.post(_url(wg, b, "generiek-maken"), json={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    return ids, wg, r.json()


async def tweede(client, g) -> tuple[dict, dict]:
    """Een tweede werkgebied dat het generieke begrip gebruikt."""
    ander = await _nieuw(client, "Ander")
    ander = (await _bron(client, ander, bron_iri=ART))["werkgebied"]
    r = await client.post(f"/v1/werkgebieden/{ander['id']}/begrippen/gebruik", json={"begrip_id": g["id"]})
    assert r.status_code == 200, r.text
    return ander, r.json()


async def test_generiek_maken_houdt_identiteit_en_passages_en_dit_werkgebied_gebruikt_het(client):
    _, wg, g = await generiek(client)
    assert g["kader"] == "generiek" and g["werkgebied_id"] is None and g["ontstaan_in"] == wg["id"]
    assert g["kader_iri"] == "urn:wa:kader:generiek" and g["iri"].startswith("urn:wa:begrip:")
    assert g["status"] == "geaccordeerd" and len(g["koppelingen"]) == 1
    assert [(x["werkgebied_id"], x["passages"]) for x in g["gebruik"]] == [(wg["id"], 1)]
    lijst = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["begrippen"]
    assert [(x["id"], x["kader"]) for x in lijst] == [(g["id"], "generiek")]


async def test_de_lijst_zegt_hoeveel_generieke_begrippen_er_te_gebruiken_zijn(client):
    """Bij nul toont de werkplek *Generiek begrip gebruiken* niet (vraag gebruiker 17 dec 2026)."""
    _, wg, g = await generiek(client)
    # Het eigen werkgebied gebruikt het al: niets meer aan te bieden.
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["generiek_te_gebruiken"] == 0
    ander = (await _bron(client, await _nieuw(client, "Ander"), bron_iri=ART))["werkgebied"]
    assert (await client.get(f"/v1/werkgebieden/{ander['id']}/begrippen")).json()["generiek_te_gebruiken"] == 1
    r = await client.post(f"/v1/werkgebieden/{ander['id']}/begrippen/gebruik", json={"begrip_id": g["id"]})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/v1/werkgebieden/{ander['id']}/begrippen")).json()["generiek_te_gebruiken"] == 0


async def test_alleen_een_geaccordeerd_begrip_wordt_generiek(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    r = await client.post(_url(wg, b, "generiek-maken"), json={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "niet_geaccordeerd"


async def test_dezelfde_term_staat_een_keer_generiek(client):
    ids, _, g = await generiek(client)
    ander = await _nieuw(client, "Ander")
    ander = (await _bron(client, ander, bron_iri=ART))["werkgebied"]
    b = await geaccordeerd(client, ander, {"lid1": ids["lid2"]}, naam="belastingschuldige ")
    r = await client.post(_url(ander, b, "generiek-maken"), json={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 409
    assert r.json()["detail"]["fout"] == "al_generiek" and r.json()["detail"]["begrip_id"] == g["id"]


async def test_een_nieuwe_naam_mag_geen_bestaande_generieke_term_zijn(client):
    ids, _, g = await generiek(client)
    ander = await _nieuw(client, "Ander")
    ander = (await _bron(client, ander, bron_iri=ART))["werkgebied"]
    b = await geaccordeerd(client, ander, {"lid1": ids["lid2"]}, naam="Ontvanger")
    r = await client.post(_url(ander, b, "generiek-maken"), json={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    tweede_begrip = r.json()
    inhoud = {**DEFINITIE, "naam": " belastingschuldige"}
    r = await client.patch(f"/v1/begrippen/{tweede_begrip['id']}",
                           json={"verwachte_revisie": tweede_begrip["revisie"], "inhoud": inhoud})
    assert r.status_code == 409 and r.json()["detail"]["begrip_id"] == g["id"]
    r = await client.patch(f"/v1/begrippen/{tweede_begrip['id']}",
                           json={"verwachte_revisie": tweede_begrip["revisie"], "inhoud": {**DEFINITIE, "naam": "De ontvanger"}})
    assert r.status_code == 200, r.text


async def test_een_koppeling_is_alleen_vanuit_haar_eigen_werkgebied_te_wijzigen(client):
    _, wg, g = await generiek(client)
    ander, _ = await tweede(client, g)
    koppeling = g["koppelingen"][0]["id"]
    r = await client.patch(_url(ander, g, "koppelingen", koppeling),
                           json={"verwachte_revisie": g["revisie"], "beoordeling": "open"})
    assert r.status_code == 404
    r = await client.post(_url(ander, g, "koppelingen", "beoordelen"), json={
        "verwachte_revisie": g["revisie"], "koppeling_ids": [koppeling], "beoordeling": "open"})
    assert r.status_code == 404
    r = await client.delete(_url(ander, g, "koppelingen", koppeling), params={"verwachte_revisie": g["revisie"]})
    assert r.status_code == 404
    assert (await begrip_store.haal(wg["id"], g["id"]))["koppelingen"][0]["id"] == koppeling


async def test_een_tweede_werkgebied_gebruikt_het_met_eigen_passages(client):
    ids, _, g = await generiek(client)
    ander = await _nieuw(client, "Ander")
    ander = (await _bron(client, ander, bron_iri=ART))["werkgebied"]
    assert (await client.get(_url(ander, g))).status_code == 404, "zonder gebruik is het er niet"
    r = await client.post(f"/v1/werkgebieden/{ander['id']}/begrippen/gebruik", json={"begrip_id": g["id"]})
    assert r.status_code == 200 and r.json()["koppelingen"] == []
    r = await client.post(f"/v1/werkgebieden/{ander['id']}/begrippen/gebruik", json={"begrip_id": g["id"]})
    assert r.status_code == 200, "idempotent"
    b = r.json()
    r = await client.post(_url(ander, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                               "element_ids": [ids["lid2"]], "rol": "duiding"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "geaccordeerd", "een passage heropent het generieke begrip niet"
    assert [k["element_id"] for k in r.json()["koppelingen"]] == [ids["lid2"]], "hier alleen de eigen passages"
    alles = (await client.get(f"/v1/begrippen/{g['id']}")).json()
    assert alles["werkgebied"] is None
    assert {k["element_id"] for k in alles["begrip"]["koppelingen"]} == {ids["lid1"], ids["lid2"]}
    assert len(alles["begrip"]["gebruik"]) == 2


async def test_de_inhoud_wijzig_je_niet_vanuit_een_werkgebied(client):
    _, wg, g = await generiek(client)
    inhoud = {"naam": g["inhoud"]["naam"], **DEFINITIE, "uitleg": "Wie betaalt."}
    r = await client.patch(_url(wg, g), json={"verwachte_revisie": g["revisie"], "inhoud": inhoud})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "generiek"
    r = await client.post(_url(wg, g, "heropenen"), json={"verwachte_revisie": g["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "generiek"
    r = await client.patch(f"/v1/begrippen/{g['id']}", json={"verwachte_revisie": g["revisie"], "inhoud": inhoud})
    assert r.status_code == 200, r.text
    assert r.json()["inhoud"]["uitleg"] == "Wie betaalt." and r.json()["status"] == "concept"
    r2 = await client.post(f"/v1/begrippen/{g['id']}/accorderen", json={"reden": "Getoetst", "verwachte_revisie": r.json()["revisie"]})
    assert r2.status_code == 200 and r2.json()["status"] == "geaccordeerd"
    # De audit van het werkgebied dat het gebruikt noemt de wijziging.
    audit = (await client.get(f"/v1/werkgebieden/{wg['id']}/audit")).json()["audit"]
    assert any(a["actie"] == "begrip-gewijzigd" and a["detail"]["begrip_id"] == g["id"] for a in audit)
    revs = (await client.get(f"/v1/begrippen/{g['id']}/revisies")).json()["revisies"]
    assert revs[0]["actie"] == "begrip-geaccordeerd"


async def test_verwijderen_kan_niet_zolang_twee_werkgebieden_het_gebruiken(client):
    ids, wg, g = await generiek(client)
    ander, b = await tweede(client, g)
    r = await client.delete(f"/v1/begrippen/{g['id']}", params={"verwachte_revisie": g["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "in_gebruik"
    # Het tweede werkgebied heeft geen passages: loslaten mag, want het eerste draagt ze.
    assert (await client.delete(f"/v1/werkgebieden/{ander['id']}/begrippen/gebruik/{g['id']}")).status_code == 200
    # Het laatste werkgebied met passages kan niet los: een begrip rust altijd op een annotatie.
    r = await client.delete(f"/v1/werkgebieden/{wg['id']}/begrippen/gebruik/{g['id']}")
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "laatste_passage"
    assert (await client.get(f"/v1/begrippen/{g['id']}")).json()["begrip"]["koppelingen"] != []
    # Gebruikt één werkgebied het nog, dan mag het weg; het gebruik gaat mee en de audit noemt het.
    g = (await client.get(f"/v1/begrippen/{g['id']}")).json()["begrip"]
    r = await client.delete(f"/v1/begrippen/{g['id']}", params={"verwachte_revisie": g["revisie"]})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/v1/begrippen/{g['id']}")).status_code == 404
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["begrippen"] == []


async def test_het_overzicht_toont_het_een_keer_en_filtert_op_kader(client):
    _, wg, g = await generiek(client)
    await _begrip(client, wg, naam="Lokaal")
    alles = (await client.get("/v1/begrippen")).json()["resultaten"]
    assert sorted((x["naam"], x["kader"]) for x in alles) == [("Belastingschuldige", "generiek"), ("Lokaal", "werkgebied")]
    rij = next(x for x in alles if x["kader"] == "generiek")
    assert rij["gebruikt_in"] == 1 and rij["werkgebied_naam"] == "" and rij["id"] == g["id"]
    gevraagd = (await client.get("/v1/begrippen", params={"kader": "generiek"})).json()["resultaten"]
    assert [x["naam"] for x in gevraagd] == ["Belastingschuldige"]
    per_wg = (await client.get("/v1/begrippen", params={"werkgebied_id": wg["id"]})).json()["resultaten"]
    assert {x["naam"] for x in per_wg} == {"Belastingschuldige", "Lokaal"}


async def test_een_gewist_werkgebied_laat_het_generieke_begrip_staan_als_er_elders_passages_zijn(client):
    ids, wg, g = await generiek(client)
    ander, b = await tweede(client, g)
    r = await client.post(_url(ander, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                               "element_ids": [ids["lid2"]], "rol": "duiding"})
    assert r.status_code == 200, r.text
    wg = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    r = await client.delete(f"/v1/werkgebieden/{wg['id']}", params={"verwachte_revisie": wg["revisie"]})
    assert r.status_code == 200, r.text
    uit = (await client.get(f"/v1/begrippen/{g['id']}")).json()["begrip"]
    assert [x["werkgebied_id"] for x in uit["gebruik"]] == [ander["id"]] and len(uit["koppelingen"]) == 1


async def test_een_gewist_werkgebied_met_de_laatste_passages_neemt_het_generieke_begrip_mee(client):
    """Een begrip rust altijd op een annotatie: zonder passages ergens bestaat het niet meer."""
    _, wg, g = await generiek(client)
    wg = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    r = await client.delete(f"/v1/werkgebieden/{wg['id']}", params={"verwachte_revisie": wg["revisie"]})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/v1/begrippen/{g['id']}")).status_code == 404


# --- doorwerking en combineren (G2) ----------------------------------------------------------------------------

async def test_een_wijziging_staat_bij_herbeoordelen_en_een_passage_elders_niet(client):
    ids, wg, g = await generiek(client)
    ander, b = await tweede(client, g)
    h = (await client.get(f"/v1/werkgebieden/{wg['id']}/herbeoordelingen")).json()
    assert h["generiek"] == []
    # Een passage in het tweede werkgebied verandert de inhoud niet.
    r = await client.post(_url(ander, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                               "element_ids": [ids["lid2"]], "rol": "duiding"})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/herbeoordelingen")).json()["generiek"] == []
    nu = (await client.get(f"/v1/begrippen/{g['id']}")).json()["begrip"]
    inhoud = {**nu["inhoud"], "definitie": "Een andere definitie."}
    r = await client.patch(f"/v1/begrippen/{g['id']}", json={"verwachte_revisie": nu["revisie"], "inhoud": inhoud})
    assert r.status_code == 200, r.text
    h = (await client.get(f"/v1/werkgebieden/{wg['id']}/herbeoordelingen")).json()["generiek"]
    assert [x["begrip_id"] for x in h] == [g["id"]] and h[0]["velden"] == ["definitie"]
    assert h[0]["toen"]["definitie"] == DEFINITIE["definitie"].rstrip(".") and h[0]["nu"]["definitie"] == "Een andere definitie"
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen/gebruik/{g['id']}/bevestigen")
    assert r.status_code == 200, r.text
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/herbeoordelingen")).json()["generiek"] == []
    h = (await client.get(f"/v1/werkgebieden/{ander['id']}/herbeoordelingen")).json()["generiek"]
    assert len(h) == 1, "het andere werkgebied moet het zelf nog zien"


async def test_een_nieuwe_betekenis_neemt_elk_werkgebied_zelf_over(client):
    """De opvolger ontstaat in een werkgebied met passages en neemt die mee; elk ander werkgebied neemt hem zelf over."""
    _, wg, g = await generiek(client)
    ander, _b = await tweede(client, g)
    pad = f"/v1/begrippen/{g['id']}/nieuwe-betekenis"
    r = await client.post(pad, json={"verwachte_revisie": g["revisie"], "reden": "Ruimer na de wetswijziging."})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "werkgebied_nodig"
    # Het tweede werkgebied heeft geen passages: daar kan de nieuwe betekenis niet ontstaan.
    r = await client.post(pad, json={"verwachte_revisie": g["revisie"], "reden": "Ruimer.", "werkgebied_id": ander["id"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "laatste_passage"
    assert (await client.get(f"/v1/begrippen/{g['id']}")).json()["begrip"]["status"] == "geaccordeerd"
    r = await client.post(pad, json={"verwachte_revisie": g["revisie"], "reden": "Ruimer na de wetswijziging.",
                                     "werkgebied_id": wg["id"]})
    assert r.status_code == 201, r.text
    opv = r.json()
    assert opv["kader"] == "generiek" and opv["status"] == "concept" and opv["ontstaan_in"] == wg["id"]
    assert [k["beoordeling"] for k in opv["koppelingen"]] == ["open"]
    # Het werkgebied van de nieuwe betekenis staat er al op; het andere ziet hem bij herbeoordelen.
    assert (await client.get(_url(wg, g))).status_code == 404
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/herbeoordelingen")).json()["generiek"] == []
    h = (await client.get(f"/v1/werkgebieden/{ander['id']}/herbeoordelingen")).json()["generiek"]
    assert h[0]["opvolger"]["begrip_id"] == opv["id"]
    r = await client.post(f"/v1/werkgebieden/{ander['id']}/begrippen/gebruik/{g['id']}/opvolger")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == opv["id"]
    # Verwijder je de opvolger, dan krijgt het oude begrip zijn status terug.
    assert (await client.delete(f"/v1/werkgebieden/{ander['id']}/begrippen/gebruik/{opv['id']}")).status_code == 200
    opv = (await client.get(f"/v1/begrippen/{opv['id']}")).json()["begrip"]
    r = await client.delete(f"/v1/begrippen/{opv['id']}", params={"verwachte_revisie": opv["revisie"]})
    assert r.status_code == 200 and r.json()["hersteld"] == [g["id"]]
    assert (await client.get(f"/v1/begrippen/{g['id']}")).json()["begrip"]["status"] == "geaccordeerd"


async def test_combineren_vervangt_het_lokale_begrip_en_laat_het_generieke_staan(client):
    ids, _, g = await generiek(client)
    ander = await _nieuw(client, "Ander")
    ander = (await _bron(client, ander, bron_iri=ART))["werkgebied"]
    lokaal = await _begrip(client, ander, [ids["lid2"]], naam="Schuldenaar")
    r = await client.post(_url(ander, lokaal, "combineren-generiek"), json={
        "verwachte_revisie": lokaal["revisie"], "generiek_id": g["id"], "reden": "Zelfde begrip."})
    assert r.status_code == 200, r.text
    uit = r.json()
    assert uit["id"] == g["id"] and uit["inhoud"] == g["inhoud"] and uit["status"] == "geaccordeerd"
    assert [k["element_id"] for k in uit["koppelingen"]] == [ids["lid2"]]
    assert uit["koppelingen"][0]["beoordeling"] == "open"
    oud = (await client.get(_url(ander, lokaal))).json()
    assert oud["status"] == "vervangen" and oud["vervangen_door"]["begrip_id"] == g["id"]


async def test_een_lokaal_begrip_krijgt_een_relatie_met_het_generieke(client):
    ids, _, g = await generiek(client)
    ander, _ = await tweede(client, g)
    lokaal = await _begrip(client, ander, [ids["lid2"]], naam="Belastingschuldige bij aanslag")
    r = await client.post(f"/v1/werkgebieden/{ander['id']}/relaties", json={
        "van_begrip": lokaal["id"], "naar_begrip": g["id"], "type": "hierarchie"})
    assert r.status_code == 201, r.text
    rel = (await client.get(f"/v1/begrippen/{g['id']}")).json()["relaties"]
    assert [(x["van_naam"], x["naar_naam"]) for x in rel] == [("Belastingschuldige bij aanslag", "Belastingschuldige")]


# --- de graaf (G3) --------------------------------------------------------------------------------------------

async def test_het_generieke_kader_is_een_eigen_graph_en_een_werkgebied_noemt_het_gebruik(client):
    ids, wg, g = await generiek(client)
    ander, b = await tweede(client, g)
    await client.post(_url(ander, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                           "element_ids": [ids["lid2"]], "rol": "duiding"})
    async with db.get_engine().connect() as conn:
        inv = await begrip_projectie.invoer(conn, "generiek")
        van_wg = await begrip_projectie.invoer(conn, ander["id"])
    assert inv is not None and [x["id"] for x in inv["begrippen"]] == [g["id"]]
    assert len(inv["begrippen"][0]["koppelingen"]) == 2, "de passages uit alle werkgebieden"
    assert van_wg["begrippen"] == [] and van_wg["gebruikt"] == [g["id"]]
    graaf_g = begrip_projectie.bouw_graaf(inv)
    concept = begrip_projectie.begrip_iri(g["id"])
    assert (concept, SKOS.inScheme, URIRef("urn:wa:kader:generiek")) in graaf_g
    assert len(list(graaf_g.objects(concept, DCT.source))) >= 1
    graaf_w = begrip_projectie.bouw_graaf(van_wg)
    assert (begrip_projectie.kader_iri(ander["id"]), begrip_projectie.WA.gebruiktBegrip, concept) in graaf_w
    assert (concept, SKOS.inScheme, None) not in graaf_w, "een begrip staat in precies één kader"
    assert sorted(await _stand()) == sorted(["generiek", wg["id"], ander["id"]])


async def _stand() -> list[str]:
    return list(await begrip_projectie.postgres_stand())


async def test_een_relatie_met_het_generieke_begrip_staat_in_de_graph_van_het_werkgebied(client):
    ids, _, g = await generiek(client)
    ander, _ = await tweede(client, g)
    lokaal = await _begrip(client, ander, [ids["lid2"]], naam="Bij aanslag")
    r = await client.post(f"/v1/werkgebieden/{ander['id']}/relaties", json={
        "van_begrip": lokaal["id"], "naar_begrip": g["id"], "type": "hierarchie"})
    assert r.status_code == 201, r.text
    async with db.get_engine().connect() as conn:
        graaf_w = begrip_projectie.bouw_graaf(await begrip_projectie.invoer(conn, ander["id"]))
    assert (begrip_projectie.begrip_iri(g["id"]), begrip_projectie.ISOTHES.broaderGeneric,
            begrip_projectie.begrip_iri(lokaal["id"])) in graaf_w


async def test_het_generieke_kader_exporteert_als_turtle_met_conformiteit(client):
    _, _, g = await generiek(client)
    r = await client.get("/v1/begrippen/export")
    assert r.status_code == 200 and "urn:wa:kader:generiek" in r.text and g["id"] in r.text
    c = await client.get("/v1/begrippen/conformiteit")
    assert c.status_code == 200 and g["id"] in c.json()["begrippen"]


# --- Lex (G5) ---------------------------------------------------------------------------------------------------

async def test_generieke_begrippen_buiten_dit_werkgebied(client):
    _, _, g = await generiek(client)
    ander = await _nieuw(client, "Ander")
    ander = (await _bron(client, ander, bron_iri=ART))["werkgebied"]
    assert [x["id"] for x in await begrip_store.generieke_buiten(ander["id"])] == [g["id"]]
    assert (await client.get(_url(ander, g))).status_code == 404
    async with db.get_engine().begin() as conn:
        await werkgebied_store.werkgebied_rij(conn, ander["id"], slot=True)
        await begrip_store.gebruik_in(conn, ander["id"], g["id"], "lex-test")
    assert await begrip_store.generieke_buiten(ander["id"]) == []
    assert (await client.get(_url(ander, g))).status_code == 200


async def test_lex_werkt_een_generiek_begrip_uit_en_het_besluit_valt_op_zijn_eigen_route(client):
    """Acceptatie 16 nov 2026: *Werk het begrip volledig uit* op een generiek begrip gaf 'de api weigerde het op te slaan'.
    Een kaartrun loopt in het werkgebied dat het begrip gebruikt (daar zijn de passages); de voorstellen zie je en
    beslis je op de eigen route, want de inhoud wijzig je niet vanuit een werkgebied."""
    _, wg, g = await generiek(client)
    pad = f"/v1/werkgebieden/{wg['id']}/begrippen/{g['id']}"
    run = (await client.post(f"{pad}/kaart-runs", json={"actie": "voorbeelden"})).json()
    r = await client.put(f"{pad}/kaart-runs/{run['id']}/uitkomst", json={
        "invoer_id": run["invoer_id"], "model": "m", "promptversie": "p1", "tokens": 10,
        "voorstellen": [{"veld": "voorbeelden", "tekst": "A is schuldig", "oordeel": "wel"},
                        {"veld": "voorbeelden", "tekst": "B niet", "oordeel": "niet"}]})
    assert r.status_code == 200, r.text
    v1, v2 = r.json()["voorstellen"]
    eigen = f"/v1/begrippen/{g['id']}"
    assert {x["id"] for x in (await client.get(f"{eigen}/voorstellen")).json()["voorstellen"]} == {v1["id"], v2["id"]}
    # Vanuit het werkgebied wijzig je de inhoud niet.
    r = await client.post(f"{pad}/voorstellen/{v1['id']}/overnemen", json={"verwachte_revisie": g["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "generiek"
    r = await client.post(f"{eigen}/voorstellen/{v1['id']}/overnemen?vorm=stand", json={"verwachte_revisie": g["revisie"]})
    assert r.status_code == 200, r.text
    assert [x["tekst"] for x in r.json()["inhoud"]["voorbeelden"]][-1] == "A is schuldig"   # toegevoegd, niet vervangen
    r = await client.post(f"{eigen}/voorstellen/{v2['id']}/afwijzen", json={"reden": "Te mager."})
    assert r.status_code == 200, r.text
    statussen = {x["id"]: x["status"] for x in r.json()["voorstellen"]}
    assert statussen == {v1["id"]: "overgenomen", v2["id"]: "afgewezen"}


async def test_een_passage_aan_een_generiek_begrip_landt_in_de_dekking(client):
    """Review 11 dec 2026: de dekking las alleen de eigen begrippen, dus koppelen aan een generiek begrip leek niets te
    doen (de term bleef onder *Nog zonder begrip*)."""
    ids, _, g = await generiek(client)
    ander, b = await tweede(client, g)
    r = await client.post(_url(ander, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                               "element_ids": [ids["lid2"]], "rol": "duiding"})
    assert r.status_code == 200, r.text
    d = (await client.get(f"/v1/werkgebieden/{ander['id']}/dekking")).json()
    lid2 = next(e for e in d["elementen"] if e["element_id"] == ids["lid2"])
    assert lid2["stand"] == "gekoppeld", lid2
    assert [x["begrip_id"] for x in lid2["begrippen"]] == [g["id"]]


async def test_een_slotpunt_in_een_oude_revisie_is_geen_wijziging_van_een_generiek_begrip(client):
    """De startmigratie haalde de slotpunt uit de inhoud, niet uit de revisies; dat mag geen herbeoordeling geven."""
    from sqlalchemy import select, update

    _, wg, g = await generiek(client)
    r = db.begrip_revisies
    async with db.get_engine().begin() as conn:
        gezien = (await conn.execute(select(db.werkgebied_begrippen.c.gezien_revisie).where(
            db.werkgebied_begrippen.c.werkgebied_id == wg["id"],
            db.werkgebied_begrippen.c.begrip_id == g["id"]))).scalar()
        inhoud = (await conn.execute(select(r.c.inhoud).where(r.c.begrip_id == g["id"], r.c.revisie == gezien))).scalar()
        await conn.execute(update(r).where(r.c.begrip_id == g["id"], r.c.revisie == gezien).values(
            inhoud={**inhoud, "definitie": inhoud["definitie"].rstrip(".") + "."}))
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/herbeoordelingen")).json()["generiek"] == []
