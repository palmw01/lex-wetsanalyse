"""De bevindingen uit de codereview van december 2026 over de eigen documenten (AD1–AD4, AD11, AD13).

Elke test faalde vóór de fix: rekenwerk en processen buiten de event loop (AD2, AD3), een bewaartaak die doorgaat na
één falend document (AD4), opschonen na een gewist werkgebied (AD1), de eigendomstoets op een gesprek (AD11) en de
beheerder in de audit van een geweigerde upload (AD13).
"""
from __future__ import annotations

import threading

from sqlalchemy import select, update
from test_document_verwijzingen import MD, graaf  # noqa: F401 – fixture
from test_documenten import _ADMIN, A, B, C, MEMO, _gesprek, audit_rijen, client, klaar, maak_pdf  # noqa: F401
from test_documenten_delen import _gedeeld, _in_werkgebied, _werkgebied
from test_documenten_tekst import klaar_tekst

from app import db
from app import document_verwijzingen as dv
from app import documenten_store as store


def _spion(threads: dict[str, set[str]], naam: str, echt):
    def f(*a, **k):
        threads.setdefault(naam, set()).add(threading.current_thread().name)
        return echt(*a, **k)
    return f


# --- AD2 en AD3: processen in een eigen pool, rekenwerk buiten de event loop ----------------------------------------

def test_de_processen_hebben_een_eigen_kleine_pool():
    assert store.MAX_PROCESSEN == 1
    assert store._processen._max_workers == store.MAX_PROCESSEN


async def test_extractie_en_rekenwerk_draaien_niet_op_de_event_loop(client, monkeypatch):
    lus = threading.current_thread().name
    threads: dict[str, set[str]] = {}
    for naam in ("_extraheer_in_proces", "masker", "tekst_hash", "chunks", "beeldstand"):
        monkeypatch.setattr(store, naam, _spion(threads, naam, getattr(store, naam)))
    doc = await klaar(client)
    assert doc["status"] == "klaar"
    assert set(threads) == {"_extraheer_in_proces", "masker", "tekst_hash", "chunks", "beeldstand"}
    # De extractie in de procespool, niet in de standaard-executor van asyncio.
    assert all(t.startswith("documentproces") for t in threads["_extraheer_in_proces"]), threads
    assert all(lus not in t for t in threads.values()), threads


async def test_het_paginabeeld_rendert_in_de_procespool(client, monkeypatch):
    threads: dict[str, set[str]] = {}
    monkeypatch.setattr(store, "_render_in_proces", _spion(threads, "render", lambda *_a: b"\x89PNG..."))
    doc = await klaar(client)
    r = await client.get(f"/v1/documenten/{doc['id']}/paginas/1/beeld", headers=B)
    assert r.status_code == 200
    assert all(t.startswith("documentproces") for t in threads["render"]), threads


async def test_herkennen_en_opschonen_draaien_niet_op_de_event_loop(client, graaf, monkeypatch):  # noqa: F811
    lus = threading.current_thread().name
    threads: dict[str, set[str]] = {}
    monkeypatch.setattr(dv, "herken_paginas", _spion(threads, "herken", dv.herken_paginas))
    monkeypatch.setattr(dv, "graafstand_uit", _spion(threads, "graafstand", dv.graafstand_uit))
    monkeypatch.setattr(store, "schoon_bericht", _spion(threads, "schoon", store.schoon_bericht))
    doc = await klaar_tekst(client, MD, "notitie.md", headers={"Content-Type": "text/markdown"})
    await _gesprek("g-b", "gebruiker-b")
    async with db.get_engine().begin() as conn:
        await conn.execute(db.gesprek_berichten.insert().values(
            gesprek_id="g-b", rol="assistant", created=db.utcnow(), inhoud={"tekst": f"Zie doc:{doc['id']}:b1."}))
    await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g-b", headers=B)
    assert (await client.delete(f"/v1/documenten/{doc['id']}", headers=B)).status_code == 200
    assert set(threads) == {"herken", "graafstand", "schoon"}
    assert all(lus not in t for t in threads.values()), threads


async def test_de_citaten_van_het_rapport_buiten_de_event_loop(client, monkeypatch):
    lus = threading.current_thread().name
    threads: dict[str, set[str]] = {}
    monkeypatch.setattr(store, "citaten_in", _spion(threads, "citaten", store.citaten_in))
    wg = await _werkgebied(client)
    doc = await _gedeeld(client, wg)
    await _gesprek("g-c", "gebruiker-c")
    await _in_werkgebied("g-c", wg)
    async with db.get_engine().begin() as conn:
        await conn.execute(db.gesprek_berichten.insert().values(
            gesprek_id="g-c", rol="assistant", created=db.utcnow(), inhoud={"tekst": f"Zie doc:{doc['id']}:p1."}))
    await store.rapport_documenten(wg)
    assert threads and all(lus not in t for t in threads["citaten"]), threads


# --- AD4: één falend document legt de bewaartaak niet stil --------------------------------------------------------

async def _verloop(doc_id: str) -> None:
    from datetime import timedelta

    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.documenten).where(db.documenten.c.id == doc_id)
                           .values(verloopt_op=db.utcnow() - timedelta(days=1)))


async def test_opruimen_slaat_een_falend_document_over(client, monkeypatch):
    een = await klaar(client)
    twee = await klaar(client, maak_pdf(["Een tweede memo over de invordering van belastingen."]))
    await _verloop(een["id"])
    await _verloop(twee["id"])
    echt = store._verwijder_in

    async def kapot(conn, rij, *a, **k):
        if rij["id"] == een["id"]:
            raise RuntimeError("stuk")
        return await echt(conn, rij, *a, **k)

    monkeypatch.setattr(store, "_verwijder_in", kapot)
    assert (await store.ruim_op())["verlopen"] == [twee["id"]]
    assert (await client.get(f"/v1/documenten/{een['id']}", headers=B)).json()["status"] == "klaar"
    assert (await client.get(f"/v1/documenten/{twee['id']}", headers=B)).json()["status"] == "verwijderd"
    # De volgende ronde probeert het opnieuw.
    monkeypatch.setattr(store, "_verwijder_in", echt)
    assert (await store.ruim_op())["verlopen"] == [een["id"]]


async def test_herindexeren_markeert_een_falend_document_en_gaat_door(client, monkeypatch):
    een = await klaar(client)
    twee = await klaar(client, maak_pdf(["Een tweede memo over de invordering van belastingen."]))
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.documenten).values(index_versie=1))
    echt = store._herindexeer_een

    async def kapot(conn, document_id):
        if document_id == een["id"]:
            raise RuntimeError("stuk")
        return await echt(conn, document_id)

    monkeypatch.setattr(store, "_herindexeer_een", kapot)
    assert await store.herindexeer() == 2
    assert await store.herindexeer() == 0  # het falende document komt niet elke ronde terug
    async with db.get_engine().connect() as conn:
        versies = dict((await conn.execute(select(db.documenten.c.id, db.documenten.c.index_versie))).all())
    assert versies == {een["id"]: -store.INDEX_VERSIE, twee["id"]: store.INDEX_VERSIE}


async def test_herkennen_slaat_een_falend_document_over(client, graaf, monkeypatch):  # noqa: F811
    een = await klaar_tekst(client, MD, "een.md", headers={"Content-Type": "text/markdown"})
    twee = await klaar_tekst(client, MD + b"\nNog een regel.\n", "twee.md", headers={"Content-Type": "text/markdown"})
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.documenten).values(verwijzingen_versie=0))
    echt = dv.leg_vast
    gezien = []

    async def kapot(document_id, client=None):
        gezien.append(document_id)
        if document_id == min(een["id"], twee["id"]):
            raise RuntimeError("stuk")
        return await echt(document_id, client)

    monkeypatch.setattr(dv, "leg_vast", kapot)
    assert await dv.herken_open() == 2
    assert sorted(gezien) == sorted([een["id"], twee["id"]])
    assert await dv.herken_open() == 0  # gemarkeerd tegen deze graafstand: niet elke ronde opnieuw
    async with db.get_engine().connect() as conn:
        graaf_stand = dict((await conn.execute(select(db.documenten.c.id, db.documenten.c.verwijzingen_graaf))).all())
    assert graaf_stand[min(een["id"], twee["id"])].startswith("!")


async def test_elke_deeltaak_van_de_ronde_heeft_een_eigen_try(monkeypatch):
    gedaan = []

    async def kapot():
        gedaan.append("opruimen")
        raise RuntimeError("database weg")

    async def herindexeer():
        gedaan.append("herindexeren")
        return 0

    async def herken_open():
        gedaan.append("herkennen")
        return 0

    monkeypatch.setattr(store, "ruim_op", kapot)
    monkeypatch.setattr(store, "herindexeer", herindexeer)
    monkeypatch.setattr(dv, "herken_open", herken_open)
    await store.ronde()
    assert gedaan == ["opruimen", "herindexeren", "herkennen"]


# --- AD1: na het wissen van een werkgebied vindt verwijderen de gesprekken nog --------------------------------------

async def _bericht_met_bron(gesprek_id: str, doc_id: str) -> None:
    async with db.get_engine().begin() as conn:
        await conn.execute(db.gesprek_berichten.insert().values(
            gesprek_id=gesprek_id, rol="assistant", created=db.utcnow(),
            inhoud={"tekst": "Een tekst.", "bronnen": [
                {"brontype": "document", "uri": f"doc:{doc_id}:p1", "label": "memo, p. 1"}]}))


async def _opdrachten() -> list[str]:
    async with db.get_engine().connect() as conn:
        return sorted((await conn.execute(select(db.document_opschoning.c.gesprek_id))).scalars())


async def test_verwijderen_na_een_gewist_werkgebied_schoont_de_gesprekken_van_anderen_op(client):
    wg = await _werkgebied(client)
    gedeeld = await _gedeeld(client, wg)
    # Een tweede document was in het werkgebied gedeeld en is al weer privé: Lex las het daar ook.
    eerder = await _gedeeld(client, wg, maak_pdf(["Een tweede memo over uitstel van betaling van de schuld."]))
    assert (await client.delete(f"/v1/documenten/{eerder['id']}/werkgebied", headers=B)).status_code == 200
    await _gesprek("g-c", "gebruiker-c")
    await _in_werkgebied("g-c", wg)
    await _bericht_met_bron("g-c", gedeeld["id"])
    await _bericht_met_bron("g-c", eerder["id"])
    assert (await client.delete(f"/v1/werkgebieden/{wg}", params={"verwachte_revisie": 1}, headers=B)).status_code == 200
    weg = [a for a in await audit_rijen() if a["actie"] == store.WERKGEBIED_WEG]
    assert sorted(a["document_id"] for a in weg) == sorted([gedeeld["id"], eerder["id"]])
    assert all(a["details"] == {"werkgebied_id": wg, "gesprekken": ["g-c"]} for a in weg)
    for doc in (gedeeld, eerder):
        assert (await client.delete(f"/v1/documenten/{doc['id']}", headers=B)).status_code == 200
    assert await _opdrachten() == ["g-c", "g-c"]
    async with db.get_engine().connect() as conn:
        inhoud = [r.inhoud for r in (await conn.execute(select(db.gesprek_berichten))).all()]
    assert all(i["bronnen"][0]["label"] == "Verwijderd document" for i in inhoud)


# --- AD11: de documenten van een gesprek alleen bij een eigen gesprek ---------------------------------------------

async def test_de_documenten_van_een_gesprek_van_een_ander_zijn_een_404(client):
    doc = await klaar(client, wie=C)
    await _gesprek("g-c", "gebruiker-c")
    await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g-c", headers=C)
    assert [d["id"] for d in (await client.get("/v1/documenten", params={"gesprek_id": "g-c"}, headers=C)).json()] == [
        doc["id"]]
    for params in ({"gesprek_id": "g-c"}, {"gesprek_id": "g-c", "met_werkgebied": "true"}, {"gesprek_id": "bestaat-niet"}):
        assert (await client.get("/v1/documenten", params=params, headers=B)).status_code == 404


# --- AD13: de audit van een geweigerde upload in de kennisbank noemt de beheerder ----------------------------------

async def test_een_geweigerde_upload_in_de_kennisbank_noemt_de_beheerder(client):
    params = {"bestandsnaam": "w.pdf", "versie": "1", "datum": "2026-01-01", "soort": "beleid"}
    r = await client.post("/v1/admin/kennisbank", params=params, content=b"geen pdf",
                          headers={"Content-Type": "application/pdf", **_ADMIN, **A})
    assert r.status_code == 415, r.text
    r = await client.put("/v1/admin/documenten/instellingen", json={"max_mb": 1}, headers={**_ADMIN, **A})
    assert r.status_code == 200, r.text
    r = await client.post("/v1/admin/kennisbank", params=params, content=b"%PDF-" + b"x" * (1024 * 1024 + 1),
                          headers={"Content-Type": "application/pdf", **_ADMIN, **A})
    assert r.status_code == 413, r.text
    geweigerd = [a for a in await audit_rijen() if a["actie"] == "geweigerd"]
    assert [(a["actor"], a["rol"], a["eigenaar"], a["reden"]) for a in geweigerd] == [
        ("gebruiker-a", "beheerder", "@kennisbank", "type"), ("gebruiker-a", "beheerder", "@kennisbank", "grootte")]
