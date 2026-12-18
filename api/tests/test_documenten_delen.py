"""Een eigen document delen in een werkgebied (ADR-019, plan fase 5, 5e; scope `werkgebied`, K3).

Besluit F5 (3 dec 2026): een werkgebied heeft geen ledenlijst, dus een gedeeld document leest iedere gebruiker. Delen,
privé maken en verwijderen doet alleen wie het uploadde (of de beheerder); koppelen aan een eigen gesprek doet iedereen
die het leest. De bewaartermijn telt het gebruik van iedereen, en opschonen na verwijderen raakt elk gesprek in het
werkgebied.
"""
from __future__ import annotations

from sqlalchemy import select, update

from test_documenten import _ADMIN, A, B, C, MEMO, PDF, _gesprek, audit_rijen, client, klaar, maak_pdf, upload  # noqa: F401


async def _werkgebied(client, naam: str = "Invordering") -> str:
    r = await client.post("/v1/werkgebieden", json={"naam": naam, "analysevraag": "Wanneer?"}, headers=B)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _in_werkgebied(gesprek_id: str, werkgebied_id: str) -> None:
    from app import db

    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.gesprekken).where(db.gesprekken.c.id == gesprek_id)
                           .values(werkgebied_id=werkgebied_id))


async def _gedeeld(client, wg: str, inhoud: bytes = MEMO, doc: dict | None = None) -> dict:
    doc = doc or await klaar(client, inhoud)
    r = await client.put(f"/v1/documenten/{doc['id']}/werkgebied", json={"werkgebied_id": wg}, headers=B)
    assert r.status_code == 200, r.text
    return r.json()


# --- delen en lezen -------------------------------------------------------------------------------------------------

async def test_een_gedeeld_document_leest_iedere_gebruiker(client):
    wg = await _werkgebied(client)
    doc = await klaar(client)
    # Privé: een ander ziet het niet.
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=C)).status_code == 404
    gedeeld = await _gedeeld(client, wg, doc=doc)
    assert gedeeld["scope"] == "werkgebied" and gedeeld["werkgebied_id"] == wg
    # Nu wel: metadata, de pagina's, het origineel en zoeken op het id.
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=C)).json()["werkgebied_id"] == wg
    paginas = (await client.get(f"/v1/documenten/{doc['id']}/paginas", headers=C)).json()["paginas"]
    assert "uitstel van betaling" in paginas[0]["tekst"]
    assert (await client.get(f"/v1/documenten/{doc['id']}/bestand", headers=C)).status_code == 200
    treffers = (await client.get("/v1/documenten/zoek", params={"q": "kwijtschelding", "document": doc["id"]},
                                 headers=C)).json()["treffers"]
    assert [t["vindplaats"] for t in treffers] == [f"doc:{doc['id']}:p2"]
    # Zonder genoemd document zoekt een ander alleen in zijn eigen documenten.
    assert (await client.get("/v1/documenten/zoek", params={"q": "kwijtschelding"}, headers=C)).json()["treffers"] == []
    # De lijst van het werkgebied, voor iedereen; Mijn documenten van een ander noemt het niet.
    lijst = (await client.get("/v1/documenten", params={"werkgebied_id": wg}, headers=C)).json()
    assert [d["id"] for d in lijst] == [doc["id"]]
    assert (await client.get("/v1/documenten", headers=C)).json() == []
    assert [a["actie"] for a in await audit_rijen()][-1] == "gedeeld"
    assert (await audit_rijen())[-1]["details"] == {"werkgebied_id": wg}


async def test_een_privedocument_van_een_ander_zoek_je_niet_op_id(client):
    doc = await klaar(client)
    r = await client.get("/v1/documenten/zoek", params={"q": "kwijtschelding", "document": doc["id"]}, headers=C)
    assert r.json()["treffers"] == []


async def test_alleen_wie_uploadde_deelt_maakt_prive_of_verwijdert(client):
    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    for methode, pad, body in (("PUT", f"/v1/documenten/{doc['id']}/werkgebied", {"werkgebied_id": wg}),
                               ("DELETE", f"/v1/documenten/{doc['id']}/werkgebied", None),
                               ("DELETE", f"/v1/documenten/{doc['id']}", None)):
        r = await client.request(methode, pad, json=body, headers=C)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "niet_eigenaar", (methode, pad)
    # Een privédocument van een ander bestaat voor hem niet.
    prive = await klaar(client, maak_pdf(["Een ander memo over de termijn van betaling."]))
    assert (await client.put(f"/v1/documenten/{prive['id']}/werkgebied", json={"werkgebied_id": wg},
                             headers=C)).status_code == 404
    # De beheerder verwijdert wel, met een reden.
    r = await client.delete(f"/v1/admin/documenten/{doc['id']}", params={"reden": "op verzoek"}, headers={**_ADMIN, **A})
    assert r.status_code == 200 and r.json()["status"] == "verwijderd"


async def test_delen_is_idempotent_en_een_document_hoort_bij_een_werkgebied(client):
    wg, ander = await _werkgebied(client), await _werkgebied(client, "Ander")
    doc = await _gedeeld(client, wg)
    nog = await client.put(f"/v1/documenten/{doc['id']}/werkgebied", json={"werkgebied_id": wg}, headers=B)
    assert nog.status_code == 200
    assert [a["actie"] for a in await audit_rijen()].count("gedeeld") == 1
    r = await client.put(f"/v1/documenten/{doc['id']}/werkgebied", json={"werkgebied_id": ander}, headers=B)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "al_gedeeld"
    onbekend = await client.put(f"/v1/documenten/{doc['id']}/werkgebied", json={"werkgebied_id": "bestaat-niet"},
                                headers=B)
    assert onbekend.status_code == 404


async def test_uploaden_in_een_werkgebied_deelt_meteen(client):
    wg = await _werkgebied(client)
    r = await upload(client, werkgebied_id=wg)
    assert r.status_code == 202 and r.json()["scope"] == "werkgebied" and r.json()["werkgebied_id"] == wg
    # Hetzelfde bestand nog eens: het bestaande document, nog steeds gedeeld.
    nog = await upload(client, werkgebied_id=wg)
    assert nog.status_code == 200 and nog.json()["bestond"] is True and nog.json()["werkgebied_id"] == wg
    # Een onbekend werkgebied: 404 en er komt geen document bij.
    from test_documenten import tel
    voor = await tel("documenten")
    assert (await upload(client, maak_pdf(["Iets anders over de termijn."]), werkgebied_id="weg")).status_code == 404
    assert await tel("documenten") == voor


async def test_prive_maken_maakt_de_gesprekken_van_anderen_los(client):
    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    await _gesprek("g-b", "gebruiker-b")
    await _gesprek("g-c", "gebruiker-c")
    assert (await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g-b", headers=B)).status_code == 200
    r = await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g-c", headers=C)
    assert r.status_code == 200
    # Een gebruiker ziet alleen zijn eigen gesprekken bij het document.
    assert r.json()["gesprekken"] == ["g-c"]
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=B)).json()["gesprekken"] == ["g-b"]
    gekoppeld = [a for a in await audit_rijen() if a["actie"] == "gekoppeld"]
    assert gekoppeld[-1]["actor"] == "gebruiker-c" and gekoppeld[-1]["eigenaar"] == "gebruiker-b"
    assert gekoppeld[-1]["details"]["werkgebied_id"] == wg
    prive = await client.delete(f"/v1/documenten/{doc['id']}/werkgebied", headers=B)
    assert prive.status_code == 200 and prive.json()["scope"] == "gebruiker" and prive.json()["werkgebied_id"] is None
    assert prive.json()["gesprekken"] == ["g-b"]
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=C)).status_code == 404
    laatste = (await audit_rijen())[-1]
    assert laatste["actie"] == "prive" and laatste["details"] == {"werkgebied_id": wg, "losgemaakt": 1}
    # Nog eens privé maken is gelijk.
    assert (await client.delete(f"/v1/documenten/{doc['id']}/werkgebied", headers=B)).status_code == 200


async def test_koppelen_en_ontkoppelen_alleen_aan_een_eigen_gesprek(client):
    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    await _gesprek("g-b", "gebruiker-b")
    await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g-b", headers=B)
    # C mag het document lezen, maar het gesprek van B niet raken.
    assert (await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g-b", headers=C)).status_code == 404
    assert (await client.delete(f"/v1/documenten/{doc['id']}/gesprekken/g-b", headers=C)).status_code == 404
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=B)).json()["gesprekken"] == ["g-b"]
    assert (await client.delete(f"/v1/documenten/{doc['id']}/gesprekken/g-b", headers=B)).json()["gesprekken"] == []


async def test_de_bijlagen_van_een_gesprek_in_een_werkgebied(client):
    """Wat Lex in een beurt leest (graph-qa `DocumentReadApi.bijlagen`): de gekoppelde documenten eerst, dan de
    gedeelde van het werkgebied van het gesprek. Alleen voor een eigen gesprek."""
    wg = await _werkgebied(client)
    gedeeld = await _gedeeld(client, wg)
    eigen = await klaar(client, maak_pdf(["Een eigen memo over de verjaring van de belastingschuld."]), wie=C)
    await _gesprek("g-c", "gebruiker-c")
    await _in_werkgebied("g-c", wg)
    await client.put(f"/v1/documenten/{eigen['id']}/gesprekken/g-c", headers=C)
    alleen = (await client.get("/v1/documenten", params={"gesprek_id": "g-c"}, headers=C)).json()
    assert [d["id"] for d in alleen] == [eigen["id"]]
    met = (await client.get("/v1/documenten", params={"gesprek_id": "g-c", "met_werkgebied": "true"}, headers=C)).json()
    assert [d["id"] for d in met] == [eigen["id"], gedeeld["id"]]
    # Het gesprek van een ander bestaat voor hem niet (AD11).
    vreemd = await client.get("/v1/documenten", params={"gesprek_id": "g-c", "met_werkgebied": "true"}, headers=B)
    assert vreemd.status_code == 404
    assert (await client.get("/v1/documenten", params={"gesprek_id": "g-c", "werkgebied_id": wg},
                             headers=C)).status_code == 422


async def test_gebruik_door_een_ander_schuift_de_bewaartermijn_op(client):
    from datetime import timedelta

    from app import db

    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    oud = db.utcnow() - timedelta(days=80)
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.documenten).where(db.documenten.c.id == doc["id"]).values(
            laatst_gebruikt_op=oud, verloopt_op=oud + timedelta(days=90)))
    await client.get(f"/v1/documenten/{doc['id']}/paginas", headers=C)
    na = (await client.get(f"/v1/documenten/{doc['id']}", headers=B)).json()
    from datetime import datetime
    assert (datetime.fromisoformat(na["verloopt_op"]) - db.utcnow()).days >= 89


async def test_verwijderen_schoont_elk_gesprek_in_het_werkgebied_op(client):
    """D8.2 voor een gedeeld document: Lex las het in elk gesprek in het werkgebied, ook zonder koppeling."""
    from app import db

    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    await _gesprek("g-c", "gebruiker-c")
    await _in_werkgebied("g-c", wg)
    await _gesprek("g-los", "gebruiker-c")
    async with db.get_engine().begin() as conn:
        for gid in ("g-c", "g-los"):
            await conn.execute(db.gesprek_berichten.insert().values(
                gesprek_id=gid, rol="assistant", created=db.utcnow(),
                inhoud={"tekst": "Een tekst zonder document.", "bronnen": [
                    {"brontype": "document", "uri": f"doc:{doc['id']}:p1", "label": "memo, p. 1"}]}))
    r = await client.delete(f"/v1/documenten/{doc['id']}", headers=B)
    assert r.status_code == 200 and r.json()["werkgebied_id"] == wg
    async with db.get_engine().connect() as conn:
        opdrachten = sorted((await conn.execute(select(db.document_opschoning.c.gesprek_id))).scalars())
        berichten = {r.gesprek_id: r.inhoud for r in (await conn.execute(select(db.gesprek_berichten))).all()}
    assert opdrachten == ["g-c"]
    assert berichten["g-c"]["bronnen"][0]["label"] == "Verwijderd document"
    assert berichten["g-los"]["bronnen"][0]["label"] == "memo, p. 1"
    verwijderd = (await audit_rijen())[-1]
    assert verwijderd["actie"] == "verwijderd" and verwijderd["details"]["werkgebied_id"] == wg
    # De grafsteen staat nog in het werkgebied, voor het rapport.
    lijst = (await client.get("/v1/documenten", params={"werkgebied_id": wg, "met_verwijderd": "true"}, headers=C)).json()
    assert [(d["id"], d["status"]) for d in lijst] == [(doc["id"], "verwijderd")]


async def test_een_gewist_werkgebied_maakt_het_document_weer_prive(client):
    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    r = await client.delete(f"/v1/werkgebieden/{wg}", params={"verwachte_revisie": 1}, headers=B)
    assert r.status_code == 200, r.text
    nu = (await client.get(f"/v1/documenten/{doc['id']}", headers=B)).json()
    assert (nu["scope"], nu["werkgebied_id"], nu["status"]) == ("gebruiker", None, "klaar")
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=C)).status_code == 404
    laatste = (await audit_rijen())[-1]
    assert (laatste["actie"], laatste["actor"], laatste["reden"]) == ("prive", "systeem", "werkgebied_verwijderd")


async def test_de_beheerder_ziet_het_werkgebied_als_metadata(client):
    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    rij = next(d for d in (await client.get("/v1/admin/documenten", headers={**_ADMIN, **A})).json()["documenten"]
               if d["id"] == doc["id"])
    assert (rij["scope"], rij["werkgebied_id"]) == ("werkgebied", wg)
    assert "tekst" not in rij and "paginas" in rij


async def test_uploaden_in_een_werkgebied_dat_niet_lukt_laat_geen_document_achter(client, monkeypatch):
    """AD6: bewaren en delen in één transactie. Verdwijnt het werkgebied tussen de toets en het delen, dan bleef er een
    privédocument achter terwijl de upload een fout gaf."""
    from app import documenten_store as store

    async def bestaat(_wg):
        return None

    monkeypatch.setattr(store, "bestaat_werkgebied", bestaat)
    r = await upload(client, werkgebied_id="weg-tussendoor")
    assert r.status_code == 404, r.text
    assert (await client.get("/v1/documenten", headers=B)).json() == []
