"""Het voorstelkaartje dat iets zegt (tab Regels, 18 dec 2026): de bepaling met citaat (`bron`), de naam die Lex voor het
uitvoerbegrip voorstelt (`uitvoer_vraag`), waarom het een regel is (`grondslag`), en *Begrip maken* vanaf het kaartje.
Code toetst wat het model formuleert: geen wetszin als uitvoer, geen ruis of operator in `ontbreekt`."""
from __future__ import annotations

from sqlalchemy import insert, select

from app import db
from app.regel_voorstellen_contracts import citaat, is_operatornaam, korte_naam_fout, vergelijkvorm
from test_begrippen_runs import _annoteer, _werkgebied
from test_regel_voorstellen import _invoer, _pad
from gedeelde_bron import _bron, _nieuw, client, database, graaf  # noqa: F401

LABEL = "Invorderingswet 1990, art. 9 lid 5"
ZIN = "De eerste termijn vervalt één maand na de dagtekening van het aanslagbiljet"


def _kaartje(element_id: str, **extra) -> dict:
    return _invoer(**{"element_ids": [element_id], "ontbreekt": [],
                      "bron": {"element_id": element_id, "label": LABEL, "citaat": ZIN},
                      "uitvoer_vraag": {"naam": "vervaldag van de eerste termijn", "soort": "datum",
                                        "waarom": "lid 5 noemt een termijn na de dagtekening"},
                      "grondslag": "lid 5 noemt een termijn na de dagtekening: een berekening van een datum",
                      "uitvoer": "vervaldag van de eerste termijn", **extra})


async def _leg(client, wg, status=201, **body) -> dict:
    r = await client.post(_pad(wg), json=body)
    assert r.status_code == status, r.text
    return r.json()


async def _audit(werkgebied_id: str, actie: str) -> list[dict]:
    t = db.werkgebied_audit
    async with db.get_engine().connect() as conn:
        return [r.detail for r in (await conn.execute(select(t).where(t.c.werkgebied_id == werkgebied_id,
                                                                      t.c.actie == actie))).all()]


# --- de toetsen in code --------------------------------------------------------------------------------------------

def test_korte_naam_en_vergelijkvorm():
    assert korte_naam_fout("vervaldag van de eerste termijn") is None
    assert "meer dan 8 woorden" in korte_naam_fout(ZIN)
    assert "leesteken" in korte_naam_fout("termijn.")
    assert korte_naam_fout("  ") == "een naam is verplicht"
    assert vergelijkvorm("Één maand") == vergelijkvorm("een maand") == vergelijkvorm("“maand” (invoer)") == "maand"
    assert is_operatornaam("termijn na") and is_operatornaam("waardebereik van termijn na")
    assert is_operatornaam("vermeerderd met") and is_operatornaam("gedeeld door") and not is_operatornaam("maand")


def test_citaat_kapt_af_op_een_woordgrens():
    assert citaat("  een   korte  tekst ") == "een korte tekst"
    lang = citaat("woord " * 200)
    assert len(lang) <= 600 and lang.endswith("woord…")
    assert citaat("x" * 700) == "x" * 599 + "…"


# --- het kaartje -----------------------------------------------------------------------------------------------------

async def test_het_kaartje_draagt_bron_uitvoervraag_en_grondslag(client):
    wg = await _werkgebied(client)
    ids = await _annoteer()
    v = await _leg(client, wg, **_kaartje(ids["alfa1"], bron={"element_id": ids["alfa1"], "label": f" {LABEL} ",
                                                                "citaat": "woord " * 200}))
    assert v["bron"]["label"] == LABEL and len(v["bron"]["citaat"]) <= 600 and v["bron"]["citaat"].endswith("…")
    assert v["uitvoer_vraag"] == {"naam": "vervaldag van de eerste termijn", "soort": "datum",
                                  "waarom": "lid 5 noemt een termijn na de dagtekening"}
    assert v["grondslag"].startswith("lid 5") and v["uitvoer"] == "vervaldag van de eerste termijn"
    assert not v["kan_maken"]
    # Een kaartje van vóór die dag heeft de velden niet, en blijft leesbaar.
    oud = await _leg(client, wg, **_invoer(sleutel="b:oud"))
    assert (oud["bron"], oud["uitvoer_vraag"], oud["grondslag"]) == (None, None, "")


async def test_de_uitvoer_is_nooit_een_wetszin(client):
    wg = await _werkgebied(client)
    for uitvoer in (ZIN, "termijn."):
        r = await client.post(_pad(wg), json=_invoer(uitvoer=uitvoer))
        assert r.status_code == 422 and "geen zin uit de wet" in r.text, r.text
    # Zonder naam is de uitvoer het label van de bepaling; dat mag lang zijn.
    lang = "Uitvoeringsregeling Invorderingswet 1990, art. 2 lid 3 onderdeel a en b"
    v = await _leg(client, wg, **_kaartje("e1", uitvoer=lang, uitvoer_vraag=None,
                                          bron={"element_id": "e1", "label": lang, "citaat": ZIN}))
    assert v["uitvoer"] == lang
    # Een uitvoervraag alleen zonder uitvoerbegrip; een naam in de vraag is ook kort.
    r = await client.post(_pad(wg), json=_kaartje("e1", uitvoer_begrip_id="b-1",
                                                  concept={**_invoer()["concept"], "uitvoer_begrip_id": "b-1"}))
    assert r.status_code == 422 and "uitvoervraag" in r.text
    r = await client.post(_pad(wg), json=_kaartje("e1", uitvoer_vraag={"naam": ZIN}))
    assert r.status_code == 422


async def test_ontbreekt_noemt_elk_begrip_een_keer_en_geen_operator(client):
    wg = await _werkgebied(client)
    v = await _leg(client, wg, **_invoer(ontbreekt=["één maand", "een maand", "de maand (invoer)", "termijn na",
                                                    "waardebereik van termijn na", "dagtekening", " "]))
    assert v["ontbreekt"] == ["één maand", "dagtekening"]
    r = await client.post(_pad(wg), json=_invoer(ontbreekt=[f"een begrip voor {ZIN}"]))
    assert r.status_code == 422 and "geen zin uit de wet" in r.text


async def test_een_nieuwe_inventaris_laat_oude_kaartjes_zonder_bron_vervallen(client):
    wg = await _werkgebied(client)
    oud = await _leg(client, wg, **_invoer(sleutel="b:wetszin"))
    zelfde = await _leg(client, wg, **_invoer(sleutel="b:vervaldag"))
    nieuw = await _leg(client, wg, 200, **_kaartje("e1", sleutel="b:vervaldag"))
    assert nieuw["id"] == zelfde["id"] and nieuw["bron"]["element_id"] == "e1"   # vervangen, niet gestapeld
    ander = await _leg(client, wg, **_kaartje("e2", sleutel="b:ander"))
    open_ = (await client.get(_pad(wg))).json()["voorstellen"]
    assert [x["id"] for x in open_] == [zelfde["id"], ander["id"]]
    alle = {x["id"]: x for x in (await client.get(_pad(wg), params={"alle": True})).json()["voorstellen"]}
    assert (alle[oud["id"]]["status"], alle[oud["id"]]["besloten_door"]) == ("vervallen", None)
    assert [d["voorstel_ids"] for d in await _audit(wg["id"], "regelvoorstel-vervallen")] == [[oud["id"]]]
    # Een vervallen kaartje is niet meer te besluiten.
    r = await client.post(f"{_pad(wg)}/{oud['id']}/afwijzen", json={})
    assert r.status_code == 409 and r.json()["detail"]["status"] == "vervallen"


# --- *Begrip maken* --------------------------------------------------------------------------------------------------

async def test_begrip_maken_op_de_passage_van_de_bron(client):
    wg = await _werkgebied(client)
    ids = await _annoteer()
    v = await _leg(client, wg, **_kaartje(ids["alfa1"], ontbreekt=["vervaldag van de eerste termijn", "dagtekening"]))
    r = await client.post(f"{_pad(wg)}/{v['id']}/uitvoerbegrip",
                          json={"naam": "Vervaldag eerste termijn", "soort": "datum"})
    assert r.status_code == 200, r.text
    uit = r.json()
    assert uit["begrip_nieuw"] and uit["begrip"]["status"] == "concept"
    vo = uit["voorstel"]
    assert (vo["uitvoer"], vo["uitvoer_begrip_id"], vo["kan_maken"], vo["uitvoer_vraag"]) == (
        "Vervaldag eerste termijn", uit["begrip"]["id"], True, None)
    assert vo["concept"]["uitvoer_begrip_id"] == uit["begrip"]["id"]
    assert vo["ontbreekt"] == ["vervaldag van de eerste termijn", "dagtekening"]
    begrip = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{uit['begrip']['id']}")).json()
    assert begrip["inhoud"]["naam"] == "Vervaldag eerste termijn"
    assert begrip["inhoud"]["waardebereik"]["soort"] == "datum"
    assert [k["element_id"] for k in begrip["koppelingen"]] == [ids["alfa1"]]
    audit = await _audit(wg["id"], "regelvoorstel-uitvoerbegrip")
    assert audit and audit[0]["voorgesteld"] == "vervaldag van de eerste termijn" and audit[0]["begrip_nieuw"]
    # Nog eens: het kaartje heeft al een uitvoerbegrip.
    r = await client.post(f"{_pad(wg)}/{v['id']}/uitvoerbegrip", json={"naam": "iets anders"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "uitvoerbegrip_bestaat"


async def test_begrip_maken_ontbreekt_haalt_de_naam_weg_en_toetst_de_naam(client):
    wg = await _werkgebied(client)
    ids = await _annoteer()
    v = await _leg(client, wg, **_kaartje(ids["alfa1"], ontbreekt=["De vervaldag", "dagtekening"]))
    r = await client.post(f"{_pad(wg)}/{v['id']}/uitvoerbegrip", json={"naam": ZIN})
    assert r.status_code == 422
    r = await client.post(f"{_pad(wg)}/{v['id']}/uitvoerbegrip", json={"naam": "vervaldag"})
    assert r.status_code == 200, r.text
    assert r.json()["voorstel"]["ontbreekt"] == ["dagtekening"]
    begrip = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{r.json()['begrip']['id']}")).json()
    assert begrip["inhoud"].get("waardebereik") is None


async def test_een_bestaand_begrip_met_die_naam_wordt_gekoppeld(client):
    wg = await _werkgebied(client)
    ids = await _annoteer()
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen",
                          json={"inhoud": {"naam": "vervaldag"}, "element_ids": [ids["alfa2"]]})
    assert r.status_code == 201, r.text
    bestaand = r.json()["id"]
    v = await _leg(client, wg, **_kaartje(ids["alfa1"]))
    r = await client.post(f"{_pad(wg)}/{v['id']}/uitvoerbegrip", json={"naam": "De vervaldag"})
    assert r.status_code == 200, r.text
    assert (r.json()["begrip_nieuw"], r.json()["voorstel"]["uitvoer_begrip_id"]) == (False, bestaand)
    # Heeft het bestaande begrip al een regel, dan niet: 409.
    nu = db.utcnow()
    async with db.get_engine().begin() as conn:
        await conn.execute(insert(db.regels).values(
            id="r-hand", werkgebied_id=wg["id"], status="concept", revisie=1, inhoud={"uitvoer_begrip_id": bestaand},
            herkomst="jurist", aangemaakt_door="jurist-a", aangemaakt=nu, gewijzigd=nu))
    w = await _leg(client, wg, **_kaartje(ids["alfa1"], sleutel="b:tweede"))
    r = await client.post(f"{_pad(wg)}/{w['id']}/uitvoerbegrip", json={"naam": "vervaldag"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "uitvoer_heeft_regel"


async def test_begrip_maken_zonder_passage_of_op_een_besloten_kaartje(client):
    wg = await _werkgebied(client)
    ids = await _annoteer()
    # Een oud kaartje zonder bron: de eerste markering; zonder markering geen begrip.
    v = await _leg(client, wg, **_invoer(sleutel="b:leeg", element_ids=[]))
    r = await client.post(f"{_pad(wg)}/{v['id']}/uitvoerbegrip", json={"naam": "termijn"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "geen_passage"
    w = await _leg(client, wg, **_invoer(sleutel="b:oud", element_ids=[ids["beta"]]))
    r = await client.post(f"{_pad(wg)}/{w['id']}/uitvoerbegrip", json={"naam": "termijn"})
    assert r.status_code == 200, r.text
    begrip = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{r.json()['begrip']['id']}")).json()
    assert [k["element_id"] for k in begrip["koppelingen"]] == [ids["beta"]]
    # Een element buiten het werkgebied: de begrip-store weigert het.
    x = await _leg(client, wg, **_kaartje("e-buiten", sleutel="b:buiten"))
    r = await client.post(f"{_pad(wg)}/{x['id']}/uitvoerbegrip", json={"naam": "termijn buiten"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "element_buiten_werkgebied"
    # Besloten: 409; onbekend: 404.
    await client.post(f"{_pad(wg)}/{x['id']}/afwijzen", json={})
    r = await client.post(f"{_pad(wg)}/{x['id']}/uitvoerbegrip", json={"naam": "termijn buiten"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "voorstel_besloten"
    assert (await client.post(f"{_pad(wg)}/onbekend/uitvoerbegrip", json={"naam": "x"})).status_code == 404
