"""De voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6): Lex legt een voorstel neer, de jurist maakt de regel
(*Regel maken*) of zegt *Niet nu*. Lex schrijft geen regel."""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import func, insert, select, update

from app import db, regel_store, regel_voorstellen_store as store
from app.auth import huidige_client
from test_begrip_voorstellen import _begrip
from test_begrippen_runs import _werkgebied
from gedeelde_bron import _bron, _nieuw, client, database, graaf  # noqa: F401


def _pad(wg) -> str:
    return f"/v1/werkgebieden/{wg['id']}/regels/voorstellen"


def _invoer(begrip_id="", sleutel="b:termijn", **extra) -> dict:
    concept = {"soort": "rekenregel", "uitvoer_begrip_id": begrip_id, "lidwoord": "de",
               "gevallen": [{"label": "", "uitkomst": [{"soort": "waarde", "waarde": "3"}], "voorwaarden": None}]}
    return {"sleutel": sleutel, "uitvoer": "termijn", "uitvoer_begrip_id": begrip_id, "soort": "rekenregel",
            "waarom": "het skelet heeft operatoren", "element_ids": ["e1", "e2", "e1"], "concept": concept,
            "ontbreekt": [] if begrip_id else ["een begrip voor de uitvoer “termijn”"], "signalen": ["let op"],
            "run_id": "run-1", **extra}


async def _leg(client, wg, status=201, **kw) -> dict:
    r = await client.post(_pad(wg), json=_invoer(**kw))
    assert r.status_code == status, r.text
    return r.json()


@pytest.fixture
def maakfuncties(monkeypatch):
    """De maak- en wijzigfunctie van PR 3, nagebootst: wat overnemen ermee doet."""
    aanroepen: list[tuple] = []

    async def maak_leeg(wg, uitvoer, soort, element_ids, actor, resolve, *, naam=None, herkomst="jurist",
                        in_transactie=None):
        aanroepen.append(("maak", uitvoer, soort, element_ids, actor, naam, herkomst))
        if in_transactie is not None:
            async with db.get_engine().begin() as conn:
                await in_transactie(conn, "r1")
        return {"id": "r1", "revisie": 1, "inhoud": {"soort": soort, "uitvoer_begrip_id": uitvoer}}

    async def wijzig(wg, regel_id, revisie, deel, actor, *, naam=None):
        aanroepen.append(("wijzig", regel_id, revisie, deel, actor))
        return {"id": regel_id, "revisie": revisie + 1, "inhoud": deel}

    monkeypatch.setattr(regel_store, "maak_leeg", maak_leeg, raising=False)
    monkeypatch.setattr(regel_store, "wijzig", wijzig, raising=False)
    return aanroepen


async def test_lex_legt_een_kaartje_neer_en_werkt_het_bij(client):
    wg = await _werkgebied(client)
    v = await _leg(client, wg, invoer=[{"begrip_id": "b-jaar", "naam": "jaar"}])
    assert (v["status"], v["nieuw"], v["kan_maken"], v["element_ids"]) == ("open", True, False, ["e1", "e2"])
    assert v["invoer"] == [{"begrip_id": "b-jaar", "naam": "jaar"}]
    assert v["door"] == {"bron": "code", "run_id": "run-1"}
    # Een nieuwe ronde werkt hetzelfde kaartje bij, geen tweede.
    v2 = await _leg(client, wg, 200, waarom="anders")
    assert (v2["id"], v2["waarom"], v2["nieuw"], v2["invoer"]) == (v["id"], "anders", False, [])
    lijst = (await client.get(_pad(wg))).json()["voorstellen"]
    assert [x["id"] for x in lijst] == [v["id"]]


async def test_niet_nu_houdt_het_kaartje_weg_tot_het_voorstel_verandert(client):
    wg = await _werkgebied(client)
    v = await _leg(client, wg)
    r = await client.post(f"{_pad(wg)}/{v['id']}/afwijzen", json={"reden": "later"})
    assert r.status_code == 200 and (r.json()["status"], r.json()["reden"]) == ("niet_nu", "later")
    assert (await client.get(_pad(wg))).json()["voorstellen"] == []
    assert [x["status"] for x in (await client.get(_pad(wg), params={"alle": True})).json()["voorstellen"]] == ["niet_nu"]
    # Hetzelfde voorstel blijft weg; een ander komt terug.
    assert (await _leg(client, wg, 200))["status"] == "niet_nu"
    terug = await _leg(client, wg, 201, signalen=["nieuw"], element_ids=["e3"])
    assert (terug["status"], terug["id"]) == ("open", v["id"])
    # Een tweede besluit op een besloten kaartje: 409.
    await client.post(f"{_pad(wg)}/{v['id']}/afwijzen", json={})
    r = await client.post(f"{_pad(wg)}/{v['id']}/afwijzen", json={})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "voorstel_besloten"


async def test_regel_maken_neemt_uitvoer_soort_markeringen_en_concept_over(client, maakfuncties):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, naam="termijn")
    v = await _leg(client, wg, begrip_id=b["id"])
    r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen", json={"naam": "bepalen termijn"})
    assert r.status_code == 200, r.text
    uit = r.json()
    assert (uit["concept_overgenomen"], uit["melding"], uit["voorstel"]["status"], uit["voorstel"]["regel_id"]) == (
        True, "", "overgenomen", "r1")
    maak, wijzig = maakfuncties
    assert maak == ("maak", b["id"], "rekenregel", ["e1", "e2"], "jurist-a", "bepalen termijn", "lex")
    assert wijzig[3] == {"gevallen": _invoer()["concept"]["gevallen"], "lidwoord": "de"}
    assert (await client.get(_pad(wg))).json()["voorstellen"] == []


async def test_een_andere_soort_neemt_de_gevallen_niet_over(client, maakfuncties):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, naam="termijn")
    v = await _leg(client, wg, begrip_id=b["id"])
    r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen", json={"soort": "beslisregel", "element_ids": ["e9"]})
    assert r.status_code == 200, r.text
    assert maakfuncties[0][2:4] == ("beslisregel", ["e9"])
    assert maakfuncties[1][3] == {"lidwoord": "de"}


async def test_zonder_uitvoerbegrip_is_regel_maken_een_409(client, maakfuncties):
    wg = await _werkgebied(client)
    v = await _leg(client, wg)
    r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen", json={})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "begrip_ontbreekt"
    assert r.json()["detail"]["ontbreekt"] and maakfuncties == []


async def test_een_concept_dat_niet_past_laat_de_regel_staan_en_zegt_het(client, maakfuncties, monkeypatch):
    async def weigert(*a, **k):
        raise HTTPException(422, "past niet")
    monkeypatch.setattr(regel_store, "wijzig", weigert, raising=False)
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, naam="termijn")
    v = await _leg(client, wg, begrip_id=b["id"])
    uit = (await client.post(f"{_pad(wg)}/{v['id']}/overnemen")).json()
    assert (uit["concept_overgenomen"], uit["regel"]["id"], uit["voorstel"]["status"]) == (False, "r1", "overgenomen")
    assert "vul de regel zelf in" in uit["melding"]


async def test_een_uitvoer_met_een_regel_krijgt_geen_kaartje(client, maakfuncties):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, naam="termijn")
    v = await _leg(client, wg, begrip_id=b["id"])
    nu = db.utcnow()
    async with db.get_engine().begin() as conn:
        await conn.execute(insert(db.regels).values(
            id="r-hand", werkgebied_id=wg["id"], status="concept", revisie=1, inhoud={"uitvoer_begrip_id": b["id"]},
            herkomst="jurist", aangemaakt_door="jurist-a", aangemaakt=nu, gewijzigd=nu))
    # Met de hand gemaakt: het open kaartje telt niet meer, een nieuw voorstel is een 409, overnemen ook.
    assert (await client.get(_pad(wg))).json()["voorstellen"] == []
    r = await client.post(_pad(wg), json=_invoer(begrip_id=b["id"]))
    assert r.status_code == 409 and r.json()["detail"]["regel_id"] == "r-hand"
    r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen")
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "uitvoer_heeft_regel"


async def test_alleen_lex_legt_een_voorstel_neer(client):
    wg = await _werkgebied(client)
    token = huidige_client.set("frontend")
    try:
        with pytest.raises(HTTPException) as f:
            from app.regel_voorstellen import post_voorstel
            from app.regel_voorstellen_contracts import VoorstelInvoer
            from fastapi import Response
            await post_voorstel(wg["id"], VoorstelInvoer(**_invoer()), Response(), "jurist-a")
        assert f.value.status_code == 403
    finally:
        huidige_client.reset(token)


async def test_het_concept_moet_bij_het_voorstel_passen(client):
    wg = await _werkgebied(client)
    r = await client.post(_pad(wg), json=_invoer(soort="beslisregel"))
    assert r.status_code == 422
    r = await client.post(_pad(wg), json={**_invoer(), "element_ids": ["kwaad id"]})
    assert r.status_code == 422
    assert (await client.post(f"{_pad(wg)}/onbekend/afwijzen")).status_code == 404


async def test_regel_maken_doorloopt_de_echte_maakfuncties(client):
    """Zonder nabootsing: *Regel maken* maakt via `regel_store.maak_leeg` het regelbegrip en de regel, en zet via
    `regel_store.wijzig` het concept erin (ADR-021 §7, PR 3)."""
    from test_regels import _inhoud, _opzet
    wg, ids, b = await _opzet(client)
    concept = {"soort": "rekenregel", "uitvoer_begrip_id": b["uit"]["id"], "lidwoord": "het",
               "gevallen": _inhoud(b)["gevallen"]}
    v = await _leg(client, wg, begrip_id=b["uit"]["id"], sleutel="b:termijnbedrag", element_ids=[ids["ar"]],
                   concept=concept, ontbreekt=[])
    r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen")
    assert r.status_code == 200, r.text
    uit = r.json()
    assert uit["concept_overgenomen"] and uit["melding"] == ""
    regel = uit["regel"]
    assert (regel["herkomst"], regel["naam"]) == ("lex", "bepalen termijnbedrag")
    assert regel["regeltekst"]["tekst"] == "Het termijnbedrag moet berekend worden als 1200 gedeeld door aantal termijnen."
    assert (uit["voorstel"]["status"], uit["voorstel"]["regel_id"]) == ("overgenomen", regel["id"])
    # Hetzelfde kaartje nog eens maken kan niet: de uitvoer heeft nu een regel.
    assert (await client.post(f"{_pad(wg)}/{v['id']}/overnemen")).status_code in (404, 409)


async def test_een_concept_met_een_onbekend_begrip_laat_de_echte_regel_leeg(client):
    from test_regels import _opzet
    wg, ids, b = await _opzet(client)
    concept = {"soort": "rekenregel", "uitvoer_begrip_id": b["uit"]["id"], "lidwoord": "het",
               "gevallen": [{"label": "", "voorwaarden": None,
                             "uitkomst": [{"soort": "begrip", "begrip_id": "b-bestaat-niet"}]}]}
    v = await _leg(client, wg, begrip_id=b["uit"]["id"], sleutel="b:termijnbedrag", element_ids=[ids["ar"]],
                   concept=concept, ontbreekt=[])
    r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen")
    assert r.status_code == 200, r.text
    assert not r.json()["concept_overgenomen"] and "paste niet" in r.json()["melding"]
    assert r.json()["regel"]["herkomst"] == "lex"


def test_concept_deel():
    c = {"soort": "rekenregel", "gevallen": [1], "lidwoord": "het", "uitvoer_begrip_id": "b"}
    assert store.concept_deel(c, "rekenregel") == {"gevallen": [1], "lidwoord": "het"}
    assert store.concept_deel(c, "beslisregel") == {"lidwoord": "het"}
    assert store.concept_deel({}, "rekenregel") == {}


async def _tel(tabel, werkgebied_id) -> int:
    async with db.get_engine().connect() as conn:
        return (await conn.execute(select(func.count()).select_from(tabel).where(
            tabel.c.werkgebied_id == werkgebied_id))).scalar()


async def test_a2_regel_maken_zonder_markeringen_is_een_422_zonder_regel_of_begrip(client):
    """Review A2: een kaartje zonder markeringen (of `element_ids: []` bij *Regel maken*) gaf een 500 of een regel
    zonder passage. `maak_leeg` weigert het zelf, met een eigen code; het kaartje blijft open."""
    from test_regels import _opzet
    wg, ids, b = await _opzet(client)
    begrippen = await _tel(db.begrippen, wg["id"])
    v = await _leg(client, wg, begrip_id=b["uit"]["id"], sleutel="b:termijnbedrag", element_ids=[], ontbreekt=[])
    assert v["element_ids"] == []
    for body in ({}, {"element_ids": [], "naam": "bepalen iets nieuws"}):
        r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen", json=body)
        assert r.status_code == 422 and r.json()["detail"]["fout"] == "geen_markering", r.text
    assert (await _tel(db.regels, wg["id"]), await _tel(db.begrippen, wg["id"])) == (0, begrippen)
    assert [x["status"] for x in (await client.get(_pad(wg))).json()["voorstellen"]] == ["open"]
    with pytest.raises(HTTPException) as f:
        await regel_store.maak_leeg(wg, b["uit"]["id"], "rekenregel", [], "jurist-a", None)
    assert f.value.detail["fout"] == "geen_markering"


async def test_a3_het_besluit_valt_in_de_transactie_die_de_regel_maakt(client, monkeypatch):
    """Review A3: een overname die het kaartje open zag maar het besloten aantreft als ze de regel maakt (een
    gelijktijdige overname of *Niet nu*), maakt geen regel en geen regelbegrip: 409 `voorstel_besloten`."""
    from test_regels import _opzet
    wg, ids, b = await _opzet(client)
    v = await _leg(client, wg, begrip_id=b["uit"]["id"], sleutel="b:termijnbedrag", element_ids=[ids["ar"]],
                   ontbreekt=[])
    begrippen = await _tel(db.begrippen, wg["id"])

    async def intussen_besloten(conn, werkgebied_id, uitvoer_begrip_id):
        async with db.get_engine().begin() as c:
            await c.execute(update(db.regel_voorstellen).where(db.regel_voorstellen.c.id == v["id"]).values(
                status="overgenomen", regel_id="r-ander"))
        return None
    monkeypatch.setattr(store, "_regel_met_uitvoer", intussen_besloten)
    r = await client.post(f"{_pad(wg)}/{v['id']}/overnemen", json={"naam": "bepalen termijnbedrag nieuw"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "voorstel_besloten", r.text
    assert (await _tel(db.regels, wg["id"]), await _tel(db.begrippen, wg["id"])) == (0, begrippen)
