"""De geheugens van de leesroutes (performance, 16 dec 2026): de inventaris van een werkgebied, de snapshots van de
dekking en de bronstanden van de werkvoorraad. Een scherm van een werkgebied vraagt ze een paar keer tegelijk; ze
mogen nooit een oude stand geven."""
from __future__ import annotations

from sqlalchemy import insert

from app import annotatie_v2_store as store, db, werkgebied_inventaris as inv, werkgebied_werkvoorraad as voorraad
from gedeelde_bron import ART, ONE, element, request, snapshot
from gedeelde_bron import database  # noqa: F401

SELECTIE = [{"id": "s1", "bron_iri": ART, "bwb_id": "", "label": "Artikel 9", "rol": "analyseren",
             "bereik": "onderliggend", "bron_hash": ""}]


async def _resolve(doel):
    return snapshot(doel["bron_iri"])


async def test_de_inventaris_rekent_een_keer_tot_de_annotaties_veranderen(monkeypatch):
    snap = snapshot()
    await store.batch(request(snap, [element(snap, ONE, 2, 6)]), snap, "lex")
    gelezen = []
    echt = store.actuele_elementen
    monkeypatch.setattr(store, "actuele_elementen", lambda *a, **k: gelezen.append(1) or echt(*a, **k))

    eerste = await inv.inventaris(SELECTIE, _resolve)
    eerste["elementen"].clear()          # een aanroeper mag in zijn kopie schrijven
    tweede = await inv.inventaris(SELECTIE, _resolve)
    assert len(gelezen) == 1 and len(tweede["elementen"]) == 1

    await store.batch(request(snap, [element(snap, ONE, 7, 11)], batch_id="tweede",
                              revisions={ONE: 1}), snap, "lex")
    derde = await inv.inventaris(SELECTIE, _resolve)
    assert len(gelezen) == 2 and len(derde["elementen"]) == 2, "een nieuwe markering: opnieuw gerekend"

    await inv.inventaris([{**SELECTIE[0], "rol": "context"}], _resolve)
    assert len(gelezen) == 3, "een andere selectie: een andere inventaris"
    await inv.inventaris_met_bronbomen(SELECTIE, _resolve, volledige_elementen=True)
    assert len(gelezen) == 4, "de export leest altijd vers, met het spoor"


async def test_de_inventaris_onthoudt_niets_zonder_snapshot_id(monkeypatch):
    async def zonder_id(doel):
        return {k: v for k, v in snapshot(doel["bron_iri"]).items() if k != "snapshot_id"}

    gelezen = []
    echt = store.actuele_elementen
    monkeypatch.setattr(store, "actuele_elementen", lambda *a, **k: gelezen.append(1) or echt(*a, **k))
    await inv.inventaris(SELECTIE, zonder_id)
    await inv.inventaris(SELECTIE, zonder_id)
    assert len(gelezen) == 2


async def test_veel_snapshots_tegelijk_komen_allemaal_terug(monkeypatch):
    """Meer snapshots dan het geheugen houdt: wat de aanroeper vroeg, krijgt hij toch allemaal."""
    monkeypatch.setattr(store, "MAX_SNAPSHOTS", 2)
    monkeypatch.setattr(voorraad, "MAX_BRONSTANDEN", 2)
    snap = snapshot()
    async with db.get_engine().begin() as conn:
        for i in range(5):
            await conn.execute(insert(db.annotatie_v2_snapshots).values(id=f"s{i}", inhoud=snap))
        ids = {f"s{i}" for i in range(5)}
        assert set(await store._snapshots(conn, ids)) == ids
        assert set(await store._snapshots(conn, ids)) == ids
        assert set(await voorraad._bronstanden(conn, ids)) == ids
        assert set(await voorraad._bronstanden(conn, ids)) == ids
    assert len(store._SNAPSHOTS) == 2


async def test_de_dekking_leest_alleen_de_metingen_van_deze_bepaling(monkeypatch):
    """Een meting onder een andere regeling hoort er niet bij: haar snapshot wordt niet gelezen."""
    snap = snapshot()
    async with db.get_engine().begin() as conn:
        await conn.execute(insert(db.annotatie_v2_dekking).values(
            id="d1", bron_iri="urn:bwb:BWBR0002320:artikel:2", snapshot_id="elders", inhoud={"bereik": []}))
        await conn.execute(insert(db.annotatie_v2_dekking).values(
            id="d2", bron_iri=ART, snapshot_id=snap["snapshot_id"], inhoud={"bereik": [ONE], "tijd": "1"}))
    gevraagd: list[set[str]] = []
    echt = store._snapshots
    monkeypatch.setattr(store, "_snapshots", lambda conn, ids: gevraagd.append(set(ids)) or echt(conn, ids))
    await store.dekking(snapshot(ONE))
    assert gevraagd == [{snap["snapshot_id"]}]
