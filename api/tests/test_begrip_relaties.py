"""Begripsrelaties en opvolging (spoor D, fase F2)."""
from __future__ import annotations

from test_begrip_onderhoud import _geaccordeerd, _herbeoordelingen
from test_begrippen import DEFINITIE, _annoteer, _begrip, _beslis, _url, _werkgebied
from test_begrippen_runs import _start, _uitkomst
from gedeelde_bron import snapshot
from gedeelde_bron import client, database, graaf, snapshot2  # noqa: F401


def _rel(wg, *rest) -> str:
    return "/".join([f"/v1/werkgebieden/{wg['id']}/relaties", *rest])


async def _twee(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    a = await _begrip(client, wg, [ids["lid1"]], naam="belastingaanslag")
    b = await _begrip(client, wg, [ids["awr"]], naam="navorderingsaanslag")
    return ids, wg, a, b


# --- voorstellen uit de keten ---------------------------------------------------------------------

async def test_een_relatie_tussen_passages_wordt_een_voorstel_tussen_begrippen(client):
    ids, wg, a, b = await _twee(client)
    run = await _start(client, wg, 201)
    r = await _uitkomst(client, wg, run, [], relaties=[
        {"kandidaat_id": "P1", "hypothese": "inclusie", "van": ids["lid1"], "naar": ids["awr"], "aandacht": "geel",
         "uitleg": ["onder X wordt mede verstaan Y"]},
        # Binnen één begrip is het geen begripsrelatie.
        {"kandidaat_id": "P2", "hypothese": "kwalificatie", "van": ids["lid1"], "naar": ids["lid1"], "aandacht": "geel"},
    ])
    assert r.status_code == 200, r.text
    d = (await client.get(_rel(wg))).json()
    [v] = d["voorstellen"]
    assert (v["van_naam"], v["type"], v["naar_naam"], v["beoordeling"]) == (
        "belastingaanslag", "inclusie", "navorderingsaanslag", "voorgesteld")
    assert v["bewijs"]["van"]["tekst"] == "Alfa" and v["bewijs"]["uitleg"] == ["onder X wordt mede verstaan Y"]
    assert d["relaties"] == []

    # Akkoord: een rij met herkomst Lex; het voorstel is weg.
    r = await client.post(_rel(wg), json={"voorstel_id": v["id"]})
    assert r.status_code == 201, r.text
    [x] = r.json()["relaties"]
    assert (x["herkomst"], x["beoordeling"], x["type"]) == ("lex", "akkoord", "inclusie")
    assert r.json()["voorstellen"] == []
    # Per begrip te filteren.
    assert len((await client.get(_rel(wg), params={"begrip_id": b["id"]})).json()["relaties"]) == 1
    # Twee keer: 409.
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "inclusie"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "al_vastgelegd"


async def test_een_afgewezen_voorstel_komt_niet_terug(client):
    ids, wg, a, b = await _twee(client)
    run = await _start(client, wg, 201)
    await _uitkomst(client, wg, run, [], relaties=[
        {"kandidaat_id": "P1", "hypothese": "kwalificatie", "van": ids["lid1"], "naar": ids["awr"], "aandacht": "geel"}])
    [v] = (await client.get(_rel(wg))).json()["voorstellen"]
    r = await client.post(_rel(wg, "voorstellen", v["id"], "afwijzen"), json={"reden": "Geen fictie."})
    assert r.status_code == 200 and r.json()["voorstellen"] == []
    [x] = r.json()["relaties"]
    assert (x["beoordeling"], x["toelichting"]) == ("afgewezen", "Geen fictie.")
    assert (await client.post(_rel(wg), json={"voorstel_id": v["id"]})).status_code == 409


# --- zelf vastleggen ------------------------------------------------------------------------------

async def test_zelf_vastleggen_met_regels(client):
    ids, wg, a, b = await _twee(client)
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "verwant"})
    assert r.status_code == 422                                     # verwant vraagt een toelichting
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": a["id"], "type": "hierarchie"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "zelfde_begrip"
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "opvolging"})
    assert r.status_code == 422                                     # opvolging maakt alleen de api
    r = await client.post(_rel(wg), json={"van_begrip": b["id"], "naar_begrip": a["id"], "type": "hierarchie",
                                          "toelichting": "Een navorderingsaanslag is een soort aanslag."})
    assert r.status_code == 201
    [x] = r.json()["relaties"]
    assert x["herkomst"] == "analist"
    assert (await client.delete(_rel(wg, x["id"]))).json()["relaties"] == []
    # `vorm=kort`: alleen de tellingen, niet de hele lijst met bewijs (bevinding Termijnen).
    kort = await client.post(_rel(wg) + "?vorm=kort", json={"van_begrip": b["id"], "naar_begrip": a["id"],
                                                             "type": "hierarchie", "toelichting": "Soort aanslag."})
    assert kort.status_code == 201 and kort.json() == {"relaties": 1, "afgewezen": 0, "voorstellen": 0}
    acties = [a_["actie"] for a_ in (await client.get(f"/v1/werkgebieden/{wg['id']}/audit")).json()["audit"]]
    assert "relatie-vastgelegd" in acties and "relatie-verwijderd" in acties


async def test_een_vastgelegde_relatie_afwijzen_houdt_haar_historie(client):
    """Termijnen e2e (20 nov 2026): een verkeerde relatie kon alleen weg; in een gedeeld werkgebied hoort te blijven
    staan dat ze er was, wie haar afwees en waarom."""
    _, wg, a, b = await _twee(client)
    [x] = (await client.post(_rel(wg), json={"van_begrip": b["id"], "naar_begrip": a["id"], "type": "hierarchie",
                                             "toelichting": "Soort."})).json()["relaties"]
    r = await client.post(_rel(wg, x["id"], "afwijzen"), json={"reden": "De richting is omgekeerd."})
    assert r.status_code == 200, r.text
    [y] = r.json()["relaties"]
    assert (y["id"], y["beoordeling"], y["toelichting"]) == (x["id"], "afgewezen", "Soort.")
    assert y["bewijs"]["afwijzing"]["reden"] == "De richting is omgekeerd."
    assert (await client.post(_rel(wg, x["id"], "afwijzen"), json={"reden": "nog eens"})).status_code == 409
    acties = [a_["actie"] for a_ in (await client.get(f"/v1/werkgebieden/{wg['id']}/audit")).json()["audit"]]
    assert "relatie-afgewezen" in acties
    # De goede richting vastleggen vervangt de afgewezen relatie tussen hetzelfde paar niet stil: ze is een ander type
    # of een andere richting, en de afgewezen blijft staan.
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "hierarchie",
                                          "toelichting": "Navorderingsaanslag is een soort aanslag."})
    assert r.status_code == 201
    assert {z["beoordeling"] for z in r.json()["relaties"]} == {"akkoord", "afgewezen"}


async def test_verwant_naast_een_hierarchie_weigert_de_api_in_beide_richtingen(client):
    """NL-SBB: verwant óf hiërarchie, niet allebei (Termijnen e2e, 20 nov 2026: jaar ↔ tijdvak)."""
    _, wg, a, b = await _twee(client)
    r = await client.post(_rel(wg), json={"van_begrip": b["id"], "naar_begrip": a["id"], "type": "hierarchie",
                                          "toelichting": "Soort aanslag."})
    assert r.status_code == 201
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "verwant",
                                          "toelichting": "Hangen samen."})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "verwant_en_hierarchie"
    [x] = (await client.get(_rel(wg))).json()["relaties"]
    await client.delete(_rel(wg, x["id"]))
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "verwant",
                                          "toelichting": "Hangen samen."})
    assert r.status_code == 201
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "hierarchie",
                                          "toelichting": "Soort."})
    assert r.status_code == 409


async def test_een_hierarchie_die_een_kring_sluit_weigert_de_api(client):
    """De richting stond nergens en een omgekeerde hiërarchie gaf geen waarschuwing (Termijnen e2e, 20 nov 2026)."""
    _, wg, a, b = await _twee(client)
    r = await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "hierarchie",
                                          "toelichting": "Soort."})
    assert r.status_code == 201
    r = await client.post(_rel(wg), json={"van_begrip": b["id"], "naar_begrip": a["id"], "type": "hierarchie",
                                          "toelichting": "Omgekeerd."})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "hierarchie_kring"


async def test_de_schrijfroutes_van_relaties_kennen_vorm_stand(client):
    """Termijnen e2e (20 nov 2026): vastleggen en afwijzen gaven elk ~85k tekens terug, en `vorm=stand` gaf 422."""
    _, wg, a, b = await _twee(client)
    r = await client.post(_rel(wg) + "?vorm=stand", json={"van_begrip": b["id"], "naar_begrip": a["id"],
                                                           "type": "hierarchie", "toelichting": "Soort."})
    assert r.status_code == 201, r.text
    uit = r.json()
    assert uit["vorm"] == "stand" and uit["relatie"]["id"] == uit["relatie_id"] and uit["relaties"] == 1
    rid = uit["relatie_id"]
    uit = (await client.post(_rel(wg, rid, "afwijzen") + "?vorm=stand", json={"reden": "Omgekeerd."})).json()
    assert uit["relatie"]["beoordeling"] == "afgewezen" and uit["afgewezen"] == 1
    uit = (await client.delete(_rel(wg, rid) + "?vorm=stand")).json()
    assert uit["relatie"] is None and uit["relatie_id"] == rid


async def test_een_veranderde_kant_staat_bij_het_andere_begrip_in_de_herbeoordeling(client):
    ids, wg, a, b = await _twee(client)
    await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "inclusie"})
    assert (await _herbeoordelingen(client, wg))["begrippen"] == []
    a = (await client.patch(_url(wg, a), json={"verwachte_revisie": a["revisie"],
                                               "inhoud": {"naam": "belastingaanslag", **DEFINITIE}})).json()
    [h] = (await _herbeoordelingen(client, wg))["begrippen"]
    assert h["begrip_id"] == b["id"] and h["koppelingen"] == []
    [d] = h["relaties"]
    assert d["ander"]["naam"] == "belastingaanslag" and "veranderde" in d["reden"]
    [x] = (await client.get(_rel(wg))).json()["relaties"]
    assert x["veranderd"] is True
    await client.post(_rel(wg, x["id"], "bevestigen"))
    assert (await _herbeoordelingen(client, wg))["begrippen"] == []


# --- opvolging ------------------------------------------------------------------------------------

async def test_nieuwe_betekenis_vervangt_en_geeft_de_duiding_vrij(client):
    ids = await _annoteer()
    await _beslis(ids["lid1"], "approve", snapshot())
    wg = await _werkgebied(client)
    oud = await _geaccordeerd(client, wg, [ids["lid1"]])
    r = await client.post(_url(wg, oud, "nieuwe-betekenis"), json={"verwachte_revisie": oud["revisie"],
                                                                   "reden": "Na de wetswijziging ruimer."})
    assert r.status_code == 201, r.text
    nieuw = r.json()
    assert nieuw["id"] != oud["id"] and nieuw["status"] == "concept"
    assert nieuw["inhoud"]["definitie"] == DEFINITIE["definitie"].rstrip(".")  # zonder slotpunt
    [k] = nieuw["koppelingen"]
    assert (k["element_id"], k["rol"], k["beoordeling"]) == (ids["lid1"], "duiding", "open")
    assert nieuw["vervangt"] == [{"begrip_id": oud["id"], "naam": "Belastingschuldige", "reden": "Na de wetswijziging ruimer."}]
    o = (await client.get(_url(wg, oud))).json()
    assert o["status"] == "vervangen" and o["vervangen_door"]["begrip_id"] == nieuw["id"]
    # De primaire duiding is bij de opvolger; het oude begrip is alleen-lezen.
    lijst = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()
    assert lijst["primair"][ids["lid1"]]["begrip_id"] == nieuw["id"]
    r = await client.patch(_url(wg, oud), json={"verwachte_revisie": o["revisie"], "inhoud": {"naam": "x"}})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "vervangen"
    # Opvolging weghalen gaat niet los, wel via de opvolger: dan komt het oude terug.
    [rel] = (await client.get(_rel(wg))).json()["relaties"]
    assert rel["type"] == "opvolging" and (await client.delete(_rel(wg, rel["id"]))).status_code == 409
    r = await client.delete(_url(wg, nieuw), params={"verwachte_revisie": nieuw["revisie"]})
    assert r.json()["hersteld"] == [oud["id"]]
    o = (await client.get(_url(wg, oud))).json()
    assert (o["status"], o["vervangen_door"]) == ("geaccordeerd", None)
    assert (await client.get(_url(wg, oud, "revisies"))).json()["revisies"][0]["actie"] == "begrip-hersteld"


async def test_combineren_houdt_een_identiteit(client):
    ids, wg, a, b = await _twee(client)
    r = await client.post(_url(wg, a, "combineren"), json={
        "verwachte_revisie": a["revisie"], "ander_begrip_id": b["id"], "ander_revisie": b["revisie"],
        "reden": "Zelfde begrip."})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["id"] == a["id"] and "navorderingsaanslag" in c["inhoud"]["alternatieve_termen"]
    assert {k["element_id"] for k in c["koppelingen"]} == {ids["lid1"], ids["awr"]}
    assert c["vervangt"][0]["begrip_id"] == b["id"]
    assert (await client.get(_url(wg, b))).json()["status"] == "vervangen"
    # Met een verouderde revisie van de ander: 412 en niets veranderd.
    _, wg2, a2, b2 = await _twee(client)
    r = await client.post(_url(wg2, a2, "combineren"), json={
        "verwachte_revisie": a2["revisie"], "ander_begrip_id": b2["id"], "ander_revisie": b2["revisie"] + 3,
        "reden": "x"})
    assert r.status_code == 412
    assert (await client.get(_url(wg2, b2))).json()["status"] == "concept"
    r = await client.post(_url(wg2, a2, "combineren"), json={
        "verwachte_revisie": a2["revisie"], "ander_begrip_id": a2["id"], "ander_revisie": a2["revisie"], "reden": "x"})
    assert r.status_code == 422


async def test_combineren_neemt_geen_inhoud_mee_en_zegt_dat(client):
    """Termijnen e2e (20 nov 2026): een nieuwe inhoud in het verzoek werd stil genegeerd."""
    _, wg, a, b = await _twee(client)
    r = await client.post(_url(wg, a, "combineren") + "?vorm=kort", json={
        "verwachte_revisie": a["revisie"], "ander_begrip_id": b["id"], "ander_revisie": b["revisie"], "reden": "x",
        "inhoud": {"naam": "aanslag"}})
    assert r.status_code == 422
    r = await client.post(_url(wg, a, "combineren") + "?vorm=kort", json={
        "verwachte_revisie": a["revisie"], "ander_begrip_id": b["id"], "ander_revisie": b["revisie"], "reden": "x"})
    assert r.status_code == 200 and set(r.json()) <= {"id", "status", "revisie", "geaccordeerd_revisie", "accorderen", "stand"}


async def test_combineren_zonder_de_naam_als_alternatieve_term(client):
    """Gaat een smaller begrip op in een ruimer, dan is zijn naam geen synoniem: de jurist zet dat uit."""
    _, wg, a, b = await _twee(client)
    r = await client.post(_url(wg, a, "combineren"), json={
        "verwachte_revisie": a["revisie"], "ander_begrip_id": b["id"], "ander_revisie": b["revisie"],
        "reden": "Smallere regel gaat op in de ruimere.", "naam_als_alternatieve_term": False})
    assert r.status_code == 200, r.text
    assert r.json()["inhoud"]["alternatieve_termen"] == a["inhoud"].get("alternatieve_termen", [])


# --- B8: de geldigheid (plan lessen Termijnen §10; besluit eigenaar 25 nov 2026) ---------------------------------------

def test_de_geldigheid_is_een_datum_en_eindigt_niet_voor_ze_begint():
    import pytest
    from pydantic import ValidationError
    from app.begrip_contracts import BegripInhoud
    assert BegripInhoud(naam="x", geldig_vanaf="2026-01-01").geldig_tot == ""
    for fout in ({"geldig_vanaf": "1-1-2026"}, {"geldig_vanaf": "2026-02-30"},
                 {"geldig_vanaf": "2026-03-01", "geldig_tot": "2026-02-28"}):
        with pytest.raises(ValidationError):
            BegripInhoud(naam="x", **fout)


async def test_een_nieuwe_betekenis_per_datum_sluit_het_oude_begrip_af(client):
    ids = await _annoteer()
    await _beslis(ids["lid1"], "approve", snapshot())
    wg = await _werkgebied(client)
    oud = await _geaccordeerd(client, wg, [ids["lid1"]])
    r = await client.post(_url(wg, oud, "nieuwe-betekenis"), json={
        "verwachte_revisie": oud["revisie"], "reden": "Wetswijziging.", "geldig_vanaf": "2027-01-01"})
    assert r.status_code == 201, r.text
    nieuw = r.json()
    assert (nieuw["inhoud"]["geldig_vanaf"], nieuw["inhoud"]["geldig_tot"]) == ("2027-01-01", "")
    o = (await client.get(_url(wg, oud))).json()
    assert o["inhoud"]["geldig_tot"] == "2026-12-31" and o["status"] == "vervangen"
    # Een ingangsdatum vóór die van het oude begrip kan niet.
    r = await client.post(_url(wg, nieuw, "nieuwe-betekenis"), json={
        "verwachte_revisie": nieuw["revisie"], "reden": "x", "geldig_vanaf": "2026-06-01"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "geldig_vanaf"


async def test_een_veranderde_relatie_maakt_een_geaccordeerd_begrip_te_doen_in_lijst_en_kaart(client):
    """Eén status (review 17 dec 2026): kop, chips, kaartje en begrippagina lezen de stand van de api, dus die telt een
    relatie waarvan de andere kant veranderde."""
    ids = await _annoteer()
    await _beslis(ids["lid1"], "approve", snapshot())
    wg = await _werkgebied(client)
    b = await _geaccordeerd(client, wg, [ids["lid1"]], naam="navorderingsaanslag")
    a = await _begrip(client, wg, [ids["awr"]], naam="belastingaanslag")
    await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "inclusie"})
    lijst = lambda: client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")  # noqa: E731
    stand = {x["id"]: x["stand"] for x in (await lijst()).json()["begrippen"]}
    assert stand[b["id"]]["status"] == "geaccordeerd"
    await client.patch(_url(wg, a), json={"verwachte_revisie": a["revisie"], "inhoud": {"naam": "belastingaanslag", **DEFINITIE}})
    stand = {x["id"]: x["stand"] for x in (await lijst()).json()["begrippen"]}
    assert stand[b["id"]] == {"status": "te_doen", "reden": "Herbeoordelen: 1 relatie vraagt aandacht."}
    kaart = (await client.get(_url(wg, b))).json()
    assert kaart["stand"] == stand[b["id"]]
    [x] = (await client.get(_rel(wg))).json()["relaties"]
    await client.post(_rel(wg, x["id"], "bevestigen"))
    assert {x["id"]: x["stand"] for x in (await lijst()).json()["begrippen"]}[b["id"]]["status"] == "geaccordeerd"


async def test_een_signaal_van_eenduidigheid_is_geen_reden_om_te_herbeoordelen(client):
    """De reden van herbeoordelen komt uit de poort, de passages en wat daarnaast veranderde (`stand_van`), nooit uit een
    naamregel die al tussen de aandachtspunten staat; het overzicht zegt hetzelfde als lijst en kaart."""
    ids = await _annoteer()
    await _beslis(ids["lid1"], "approve", snapshot())
    wg = await _werkgebied(client)
    b = await _geaccordeerd(client, wg, [ids["lid1"]], naam="Navorderingsaanslag")
    a = await _begrip(client, wg, [ids["awr"]], naam="belastingaanslag")
    await client.post(_rel(wg), json={"van_begrip": a["id"], "naar_begrip": b["id"], "type": "inclusie"})
    await client.patch(_url(wg, a), json={"verwachte_revisie": a["revisie"], "inhoud": {"naam": "belastingaanslag", **DEFINITIE}})
    kaart = (await client.get(_url(wg, b))).json()
    assert any("hoofdletter" in p for p in kaart["aandachtspunten"])
    assert kaart["stand"] == {"status": "te_doen", "reden": "Herbeoordelen: 1 relatie vraagt aandacht."}
    lijst = {x["id"]: x["stand"] for x in (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["begrippen"]}
    overzicht = {x["id"]: x["stand"] for x in (await client.get("/v1/begrippen")).json()["resultaten"]}
    assert lijst[b["id"]] == overzicht[b["id"]] == kaart["stand"]
