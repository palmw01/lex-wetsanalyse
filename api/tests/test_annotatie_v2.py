"""Gedragsregressies voor scope, idempotentie, bronversies en gedeelde reviews."""
import hashlib

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import db
from app import annotatie_v2_store as store
from app.annotatie_v2_contracts import Batch, Beslissing, Element, Zoekvraag
from gedeelde_bron import ART, LAW, ONE, TERUGVAL, TWO, database, element, request, snapshot  # noqa: F401


async def test_lid_view_contains_no_sibling_and_lca_only_reference():
    snap = snapshot()
    first = element(snap)
    second = element(snap, TWO, 0, 4)
    multi = dict(klasse="Voorwaarde", tekst=first["tekst"] + " " + second["tekst"],
                 ankers=[*first["ankers"], *second["ankers"]])
    await store.batch(request(snap, [first, second, multi]), snap, "a")
    child = await store.weergave(snapshot(ONE))
    assert [s["bron_iri"] for s in child["segmenten"]] == [ONE]
    assert len(child["elementen"]) == 1
    assert len(child["verwijzingen"]) == 1
    assert child["verwijzingen"][0]["eigenaar_iri"] == ART
    assert "Beta" not in str(child)
    whole = await store.weergave(snap)
    assert len(whole["elementen"]) == 3
    assert not whole["verwijzingen"]


async def test_idempotent_batch_preserves_exact_reply_and_no_extra_audit():
    snap = snapshot(ONE)
    req = request(snap, [element(snap)])
    first = await store.batch(req, snap, "a")
    assert await store.batch(req, snap, "a") == first
    async with db.get_engine().connect() as conn:
        # element-gemaakt, batch en de revisieregel van de laag – en bij herhalen niets erbij.
        assert len((await conn.execute(select(db.annotatie_v2_audit))).all()) == 3
    altered = req.model_copy(update={"run": {"model": "ander"}})
    with pytest.raises(HTTPException) as exc:
        await store.batch(altered, snap, "a")
    assert exc.value.status_code == 409


async def test_invalid_fragment_rolls_back_entire_batch():
    snap = snapshot()
    bad = element(snap, TWO, 0, 4)
    bad["ankers"][0]["tekst"] = "fake"
    with pytest.raises(HTTPException):
        await store.batch(request(snap, [element(snap), bad]), snap, "a")
    assert not (await store.weergave(snap))["elementen"]
    assert not (await store.weergave(snap))["lagen"]


async def test_unicode_codepoints_and_repeated_quotes_are_distinct():
    snap = snapshot(ONE)
    result = await store.batch(request(snap, [element(snap), element(snap, start=7, end=11)]), snap, "a")
    assert len(result["elementen"]) == 2
    assert len({e["id"] for e in result["elementen"]}) == 2


async def test_child_selection_rejects_sibling_anchor():
    snap = snapshot(ONE)
    with pytest.raises(HTTPException) as exc:
        await store.batch(request(snap, [element(snap, TWO, 0, 4)]), snap, "a")
    assert exc.value.status_code == 422


async def test_revision_conflict_is_atomic():
    snap = snapshot()
    await store.batch(request(snap, [element(snap)]), snap, "a")
    with pytest.raises(HTTPException) as exc:
        await store.batch(request(snap, [element(snap, TWO, 0, 4), element(snap, start=7, end=11)], batch_id="b"), snap, "b")
    assert exc.value.status_code == 412
    assert len((await store.weergave(snap))["elementen"]) == 1


async def test_completed_empty_child_is_covered_but_parent_context_missing():
    snap = snapshot(ONE)
    await store.batch(request(snap, dekking={"voltooid": True, "bereik": [ONE]}), snap, "a")
    assert (await store.dekking(snap))["voltooid"]
    parent = await store.dekking(snapshot())
    assert not parent["voltooid"]
    assert parent["bereik"] == [ONE]
    assert not parent["parent_context"]


async def test_parent_completed_coverage_covers_children():
    snap = snapshot()
    await store.batch(request(snap, dekking={"voltooid": True, "bereik": [ONE, TWO], "parent_context": True}), snap, "a")
    assert (await store.dekking(snapshot(ONE)))["voltooid"]
    assert not (await store.dekking(snapshot(second="Changed")))["voltooid"]
    # Een wijziging in lid 2 wist de afgeronde dekking van ongewijzigd lid 1 niet.
    assert (await store.dekking(snapshot(ONE, second="Changed")))["voltooid"]


async def test_move_correction_preserves_id_history_and_changes_both_revisions():
    snap = snapshot()
    first = await store.batch(request(snap, [element(snap)]), snap, "a")
    eid = first["elementen"][0]["id"]
    moved = element(snap, TWO, 0, 4)
    result = await store.beslis(eid, Beslissing(type="edit", snapshot_id=snap["snapshot_id"],
        verwachte_revisies={ONE: 1, TWO: 0}, wijziging={k: moved[k] for k in ("tekst", "ankers")}), snap, "b")
    assert result["element"]["id"] == eid
    assert result["element"]["eigenaar_iri"] == TWO
    assert result["element"]["beslissingen"][0]["actor"] == "b"
    assert {l["bron_iri"]: l["revisie"] for l in result["lagen"]} == {ONE: 2, TWO: 1}
    assert not (await store.weergave(snapshot(ONE)))["elementen"]


async def test_changed_source_invalidates_only_affected_anchors():
    snap = snapshot()
    await store.batch(request(snap, [element(snap), element(snap, TWO, 0, 4)]), snap, "a")
    changed = snapshot(second="Other")
    view = await store.weergave(changed)
    assert {e["eigenaar_iri"]: e["verouderd"] for e in view["elementen"]} == {ONE: False, TWO: True}


async def _ronde_na(snap, type_, wijziging=None):
    """Een voorstel met vast id, een besluit daarover, en een nieuwe ronde met hetzelfde voorstel."""
    voorstel = element(snap, id="kandidaat-1")
    await store.batch(request(snap, [voorstel]), snap, "agent")
    await store.beslis("kandidaat-1", Beslissing(type=type_, snapshot_id=snap["snapshot_id"], wijziging=wijziging or {},
                                                 verwachte_revisies={ONE: 1}), snap, "jurist")
    return voorstel


@pytest.mark.parametrize("type_,wijziging", [
    ("edit", {"klasse": "Rechtsobject"}),
    ("edit", {"tekst": "Alfa Alfa", "ankers": None}),
    ("reject", None),
])
async def test_nieuwe_ronde_laat_een_besluit_staan(type_, wijziging):
    snap = snapshot(ONE)
    n = store.nodes_van(snap)[ONE]
    if wijziging and "ankers" in wijziging:
        wijziging["ankers"] = element(snap, end=11)["ankers"]
    voorstel = await _ronde_na(snap, type_, wijziging)
    voor = await store.weergave(snap)
    nieuw = element(snap, start=7, end=11, id="kandidaat-2")
    res = await store.batch(request(snap, [voorstel, nieuw], batch_id="ronde-2", revisions={ONE: 2}), snap, "agent")
    na = await store.weergave(snap)
    oud = next(e for e in na["elementen"] if e["id"] == "kandidaat-1")
    assert oud == next(e for e in voor["elementen"] if e["id"] == "kandidaat-1")      # besluit en historie onaangeroerd
    assert {e["id"] for e in res["elementen"]} == {"kandidaat-1", "kandidaat-2"}      # het nieuwe voorstel is er wel
    assert n["tekst"][7:11] == next(e for e in na["elementen"] if e["id"] == "kandidaat-2")["tekst"]


async def test_nieuwe_ronde_zonder_nieuw_werk_raakt_de_laag_niet():
    snap = snapshot(ONE)
    voorstel = await _ronde_na(snap, "edit", {"klasse": "Rechtsobject"})
    await store.batch(request(snap, [voorstel], batch_id="ronde-2", revisions={ONE: 2}), snap, "agent")
    assert (await store.weergave(snap))["lagen"][0]["revisie"] == 2


async def test_verouderd_element_blijft_staan_naast_het_nieuwe_voorstel():
    snap = snapshot(TWO)
    await store.batch(request(snap, [element(snap, TWO, 0, 4, id="kandidaat-1")]), snap, "agent")
    changed = snapshot(TWO, second="Other")
    await store.batch(request(changed, [element(changed, TWO, 0, 4, id="kandidaat-1")], batch_id="eerst", revisions={TWO: 1}),
                      changed, "agent")
    view = await store.weergave(changed)
    assert sorted(e["verouderd"] for e in view["elementen"]) == [False, True]
    assert next(e for e in view["elementen"] if e["verouderd"])["id"] == "kandidaat-1"


async def test_approved_element_requires_explicit_reopen():
    snap = snapshot(ONE)
    first = await store.batch(request(snap, [element(snap)]), snap, "a")
    eid = first["elementen"][0]["id"]
    await store.beslis(eid, Beslissing(type="approve", snapshot_id=snap["snapshot_id"],
                                      verwachte_revisies={ONE: 1}), snap, "b")
    with pytest.raises(HTTPException) as exc:
        await store.beslis(eid, Beslissing(type="reject", snapshot_id=snap["snapshot_id"],
                                          verwachte_revisies={ONE: 2}), snap, "b")
    assert exc.value.status_code == 409
    # graph-qa herkent dit aan de code, de werkplek toont de melding (`parseError`, `nodeError`).
    assert exc.value.detail["fout"] == "heropen_nodig" and exc.value.detail["melding"].startswith("Heropen")


async def test_search_stale_projection_is_partial_not_false_empty(monkeypatch):
    from app import graaf_projectie_v2, annotatie_v2_zoeken
    snap = snapshot(ONE)
    await store.batch(request(snap, [element(snap)]), snap, "a")
    async def candidates(_):
        return {"ids": [], "manifest": {}, "beschikbaar": True}
    async def resolve(_):
        return snap
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)
    result = await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=ONE))
    assert result["status"] == "partial"
    assert not result["volledig"]
    assert result["resultaten"] == []


async def test_search_ignores_stale_graph_lifecycle(monkeypatch):
    from app import graaf_projectie_v2, annotatie_v2_zoeken
    snap = snapshot(ONE)
    first = await store.batch(request(snap, [element(snap)]), snap, "a")
    eid = first["elementen"][0]["id"]
    await store.beslis(eid, Beslissing(type="reject", snapshot_id=snap["snapshot_id"],
                                      verwachte_revisies={ONE: 1}), snap, "b")
    async def candidates(_):
        return {"ids": [eid], "manifest": {}, "beschikbaar": True}
    async def resolve(_):
        return snap
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)
    result = await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=ONE, lifecycle="voorgesteld"))
    assert not result["resultaten"]


async def test_api_view_active_user_and_export_scope(monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app import annotatie_v2
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()

    await maak_testgebruikers("v2-reviewer")
    from app.main import app
    async def resolve(goal):
        return snapshot(goal.get("bron_iri", ART))
    monkeypatch.setattr(annotatie_v2, "_resolve_bron", resolve)
    snap = snapshot()
    await store.batch(request(snap, [element(snap), element(snap, TWO, 0, 4)]), snap, "v2-reviewer")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/v1/annotatie/weergave", params={"bron_iri": ONE})).status_code == 401
        headers = {"X-User-Id": "v2-reviewer"}
        response = await client.get("/v1/annotatie/weergave", params={"bron_iri": ONE}, headers=headers)
        assert response.status_code == 200
        assert "Beta" not in response.text
        export = await client.post("/v1/annotatie/weergave/export", headers=headers,
            json={"bron_iri": ONE, "snapshot_id": snap["snapshot_id"], "formaat": "json"})
        assert export.status_code == 200
        assert "Beta" not in export.text
        assert export.json()["export"]["versie"] == 4
        trig = await client.post("/v1/annotatie/weergave/export", headers=headers,
            json={"bron_iri": ONE, "snapshot_id": snap["snapshot_id"], "formaat": "trig"})
        assert trig.status_code == 200 and trig.headers["content-type"].startswith("application/trig")
        assert "urn:jas:graph:v2:" in trig.text
        onbekend = await client.post("/v1/annotatie/weergave/export", headers=headers,
            json={"bron_iri": ONE, "snapshot_id": snap["snapshot_id"], "formaat": "xlsx"})
        assert onbekend.status_code == 422
        schema = await client.get("/v1/annotatie/export-schema", headers=headers)
        assert schema.status_code == 200 and schema.json()["$id"] == "urn:wetsanalyse:schema:annotatie-export-v4"
        assert (await client.get("/v1/annotatie/capabilities", headers=headers)).json()["samenhang"]
        # Er is geen artikelbreed schrijfpad naast de bronnode-lagen.
        legacy = await client.put("/v1/annotatie/lagen/BWBR0004770/9/elementen", headers=headers, json={})
        assert legacy.status_code in (404, 405)
    get_settings.cache_clear()


async def test_search_anchor_scope_and_cursor_are_verified(monkeypatch):
    from app import graaf_projectie_v2, annotatie_v2_zoeken
    snap = snapshot()
    first = element(snap)
    second = element(snap, TWO, 0, 4)
    multi = dict(klasse="Voorwaarde", tekst=first["tekst"] + " " + second["tekst"],
                 ankers=[*first["ankers"], *second["ankers"]])
    result = await store.batch(request(snap, [first, multi]), snap, "a")
    async with db.get_engine().begin() as conn:
        from sqlalchemy import update
        await conn.execute(update(db.annotatie_v2_lagen).values(geprojecteerd_revisie=1))
    async def candidates(_):
        return {"ids": [e["id"] for e in result["elementen"]],
                "manifest": {l["id"]: 1 for l in result["lagen"]}, "beschikbaar": True}
    async def resolve(_):
        return snapshot(ONE)
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)
    page = await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=ONE, limit=1))
    assert page["status"] == "ok"
    assert page["cursor"]
    next_page = await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=ONE, limit=1, cursor=page["cursor"]))
    assert next_page["resultaten"][0]["soort"] == "verwijzing"
    assert "Beta" not in str(next_page)
    with pytest.raises(HTTPException) as exc:
        await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=ONE, limit=2, cursor=page["cursor"]))
    assert exc.value.status_code == 422


async def test_search_filters_are_and_lists_or(monkeypatch):
    from app import graaf_projectie_v2, annotatie_v2_zoeken
    snap = snapshot(ONE)
    el = element(snap, toelichting="Bijzondere toelichting")
    result = await store.batch(request(snap, [el]), snap, "a")
    async with db.get_engine().begin() as conn:
        from sqlalchemy import update
        await conn.execute(update(db.annotatie_v2_lagen).values(geprojecteerd_revisie=1))
    async def candidates(_):
        return {"ids": [result["elementen"][0]["id"]],
                "manifest": {result["lagen"][0]["id"]: 1}, "beschikbaar": True}
    async def resolve(_):
        return snap
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)
    query = Zoekvraag(bron_iri=ONE, jas_klassen=["Voorwaarde", "Rechtssubject"],
        lifecycle=["voorgesteld", "human_approved"], laagstatus=["in_review"],
        tekstveld="toelichting", tekst="BIJZONDERE", match="bevat")
    assert len((await annotatie_v2_zoeken.zoek(query))["resultaten"]) == 1
    query.match = "exact"
    assert not (await annotatie_v2_zoeken.zoek(query))["resultaten"]


async def test_missing_cursor_epoch_is_invalid_and_sources_cached_per_law(monkeypatch):
    import base64
    import json
    from app import graaf_projectie_v2, annotatie_v2_zoeken
    snap = snapshot()
    result = await store.batch(request(snap, [element(snap), element(snap, TWO, 0, 4)]), snap, "a")
    calls = []
    async def resolve(goal):
        calls.append(goal)
        return snap
    async def candidates(_):
        return {"ids": [e["id"] for e in result["elementen"]], "manifest": {}, "beschikbaar": True}
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)
    assert len((await annotatie_v2_zoeken.zoek(Zoekvraag()))["resultaten"]) == 2
    assert calls == [{"bwb_id": "BWBR0004770"}]
    req = Zoekvraag()
    req.cursor = base64.urlsafe_b64encode(json.dumps({"query": store.digest(
        req.model_dump(exclude={"cursor", "offset"})), "offset": 0}).encode()).decode()
    with pytest.raises(HTTPException) as exc:
        await annotatie_v2_zoeken.zoek(req)
    assert exc.value.status_code == 422


async def test_reuse_of_completed_locked_layer_does_not_mutate_review_revision():
    snap = snapshot(ONE)
    await store.batch(request(snap, dekking={"voltooid": True, "bereik": [ONE]}), snap, "a")
    layer = (await store.weergave(snap))["lagen"][0]
    await store.zet_status(layer["id"], "geaccordeerd", 1, "a")
    req = request(snap, batch_id="reuse", run={"modus": "hergebruik"},
                  dekking={"voltooid": True, "bereik": [ONE], "parent_context": True})
    await store.batch(req, snap, "a")
    assert (await store.weergave(snap))["lagen"][0]["revisie"] == 2


async def test_source_change_reopens_layer_without_erasing_approved_history():
    snap = snapshot(TWO)
    first = await store.batch(request(snap, [element(snap, TWO, 0, 4)]), snap, "a")
    eid, layer = first["elementen"][0]["id"], first["lagen"][0]
    await store.beslis(eid, Beslissing(type="approve", snapshot_id=snap["snapshot_id"],
                                      verwachte_revisies={TWO: 1}), snap, "b")
    await store.zet_status(layer["id"], "geaccordeerd", 2, "b", snap)
    changed = snapshot(TWO, second="Other")
    await store.batch(request(changed, [element(changed, TWO, 0, 5)], batch_id="changed",
                              revisions={TWO: 3}), changed, "a")
    view = await store.weergave(changed)
    assert view["lagen"][0]["status"] == "in_review"
    old = next(e for e in view["elementen"] if e["id"] == eid)
    assert old["verouderd"] and old["lifecycle"] == "human_approved"
    assert old["beslissingen"][0]["actor"] == "b"


async def test_parent_context_does_not_reopen_or_touch_reused_approved_children():
    for index, iri in enumerate((ONE, TWO)):
        child = snapshot(iri)
        created = await store.batch(request(child, batch_id=str(index),
            dekking={"voltooid": True, "bereik": [iri]}), child, "a")
        await store.zet_status(created["lagen"][0]["id"], "geaccordeerd", 1, "a")
    parent = snapshot()
    left, right = element(parent), element(parent, TWO, 0, 4)
    multi = dict(klasse="Voorwaarde", tekst=left["tekst"] + " " + right["tekst"],
                 ankers=[*left["ankers"], *right["ankers"]])
    await store.batch(request(parent, [multi], batch_id="parent", revisions={ONE: 2, TWO: 2},
        dekking={"voltooid": True, "bereik": [ONE, TWO], "parent_context": True}), parent, "a")
    view = await store.weergave(parent)
    children = [l for l in view["lagen"] if l["bron_iri"] in {ONE, TWO}]
    assert all(l["revisie"] == 2 and l["status"] == "geaccordeerd" for l in children)
    assert view["dekking"]["voltooid"]


async def test_removed_source_node_historical_detail_and_search(monkeypatch):
    from app import annotatie_v2, annotatie_v2_zoeken, graaf_projectie_v2
    old = snapshot(TWO)
    created = await store.batch(request(old, [element(old, TWO, 0, 4)]), old, "a")
    current = snapshot()
    current["nodes"] = [n for n in current["nodes"] if n["bron_iri"] != TWO]
    current["snapshot_id"] = store.digest(current["nodes"])
    calls = []
    async def resolve(goal):
        calls.append(goal)
        return current
    async def candidates(filters):
        assert filters["bron_iri"] == ""  # historical source must not require live-tree membership
        assert filters["scoped_nodes"] == [TWO]
        return {"ids": [created["elementen"][0]["id"]], "manifest": {}, "beschikbaar": True}
    monkeypatch.setattr(annotatie_v2, "resolve_bron", resolve)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    detail = await annotatie_v2.get_element(created["elementen"][0]["id"], "a")
    assert detail["element"]["verouderd"]
    assert detail["bronverwijzing"]["historisch"]
    assert detail["bronnen"][0]["tekst"] == "Beta"
    assert calls[0] == {"bwb_id": "BWBR0004770"}
    result = await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=TWO, scope="node",
        inclusief_verouderd=True, bronversie=old["snapshot_id"]))
    assert result["resultaten"][0]["verouderd"]
    assert result["resultaten"][0]["bronverwijzing"]["historisch"]


async def test_pdf_preserves_all_local_anchors_and_owner(monkeypatch, pdftotext):
    import subprocess
    from app import annotatie_v2
    snap = snapshot()
    a, b = element(snap), element(snap, TWO, 0, 4)
    multi = dict(klasse="Voorwaarde", tekst=a["tekst"] + " " + b["tekst"], ankers=a["ankers"] + b["ankers"])
    await store.batch(request(snap, [multi]), snap, "a")
    async def resolve(_):
        return snap
    monkeypatch.setattr(annotatie_v2, "resolve_bron", resolve)
    response = await annotatie_v2.post_export(annotatie_v2.ExportInvoer(
        bron_iri=ART, snapshot_id=snap["snapshot_id"], formaat="pdf"), "a")
    parsed = subprocess.run([pdftotext, "-", "-"], input=response.body, capture_output=True, check=True).stdout.decode()
    assert "Eigenaar: " + ART in parsed
    assert ONE in parsed and TWO in parsed
    assert "[2, 6)" in parsed and "[0, 4)" in parsed
    assert a["ankers"][0]["bron_hash"] in parsed.replace("\n", "")


async def test_elke_commit_projecteert_direct_en_een_fout_niet(monkeypatch, caplog):
    # Zoals v1: direct na de commit naar de graaf, met de lus als vangnet. Een geweigerde mutatie
    # projecteert niets, en een haperende graaf laat de mutatie zelf niet falen.
    import asyncio
    from app import graaf_projectie_v2
    geprojecteerd = []
    async def projecteer(laag_id):
        geprojecteerd.append(laag_id)
        return True
    monkeypatch.setattr(graaf_projectie_v2, "projecteer", projecteer)
    graaf_projectie_v2.activeer(True)
    try:
        snap = snapshot(ONE)
        created = await store.batch(request(snap, [element(snap)]), snap, "a")
        await asyncio.gather(*graaf_projectie_v2._taken)
        assert geprojecteerd == [created["lagen"][0]["id"]]

        with pytest.raises(HTTPException):
            await store.batch(request(snap, [element(snap, start=7, end=11)], batch_id="oud",
                                      revisions={ONE: 0}), snap, "a")
        await asyncio.gather(*graaf_projectie_v2._taken)
        assert len(geprojecteerd) == 1

        async def faalt(laag_id):
            raise RuntimeError("graaf weg")
        monkeypatch.setattr(graaf_projectie_v2, "projecteer", faalt)
        await store.zet_status(created["lagen"][0]["id"], "in_review", 1, "a")
        await asyncio.gather(*graaf_projectie_v2._taken)
        assert "annotatie_v2_projectie_uitgesteld" in caplog.text
    finally:
        await graaf_projectie_v2.stop()


async def test_zonder_graaf_geen_directe_projectie(monkeypatch):
    from app import graaf_projectie_v2
    monkeypatch.setattr(graaf_projectie_v2, "projecteer", lambda laag_id: pytest.fail("geen graaf geconfigureerd"))
    snap = snapshot(ONE)
    await store.batch(request(snap, [element(snap)]), snap, "a")
    assert not graaf_projectie_v2._taken


async def test_compacte_elementen_dragen_geen_spoor():
    snap = snapshot(ONE)
    await store.batch(request(snap, [element(snap, trace={"pijplijn": "hybrid_v1"})]), snap, "a")
    nodes = store.nodes_van(snap)
    [compact] = await store.actuele_elementen(nodes, compact=True)
    [vol] = await store.actuele_elementen(nodes)
    assert vol["trace"] and store.ZWAAR.isdisjoint(compact)
    assert compact == store.compact_element(vol), "de rest van het element blijft gelijk, ook `verouderd`"


async def test_herkomstspoor_per_element_blijft_bewaard_tot_in_de_weergave():
    """ADR-001: `trace` is een expliciet contractveld en reist mee tot in de opslag en de export."""
    snap = snapshot(ONE)
    spoor = {"pijplijn": "hybrid_v1", "jas_versie": "1.0.10",
             "kandidaat": {"id": "Kabc", "label": "C001", "bewijs": [{"detector": "tijd", "code": "TEMPORAL_DURATION"}]},
             "beslissing": {"door": "regel", "status": "ACCEPTED"}, "vraag": ""}
    await store.batch(request(snap, [element(snap, trace=spoor)]), snap, "a")
    [e] = (await store.weergave(snap))["elementen"]
    assert e["trace"] == spoor


async def test_element_zonder_spoor_krijgt_een_leeg_spoor():
    snap = snapshot(ONE)
    await store.batch(request(snap, [element(snap)]), snap, "a")
    [e] = (await store.weergave(snap))["elementen"]
    assert e.get("trace", {}) == {}


def test_csv_provenance_draagt_het_spoor_alleen_als_het_er_is():
    from app.annotatie_v2 import _provenance
    assert _provenance({"geproduceerd_door": {"model": "m"}}) == {"model": "m"}
    assert _provenance({"geproduceerd_door": {"model": "m"}, "trace": {"x": 1}}) == {"model": "m", "trace": {"x": 1}}


async def test_structurele_dekking_reist_mee_en_veroudert_met_de_tekst():
    """De keten meldt per bronnode wat hij wel en niet kon bekijken; de weergave toont de recentste
    meting die nog over déze tekst gaat – een oudere wijst met haar offsets naar tekst die er niet meer staat."""
    snap = snapshot(ONE)
    meting = {"dimensies": {"tijd": "uitgevoerd", "definitie": "overgeslagen"},
              "ongedekt": [{"tekst": "Alfa", "start": 7, "eind": 11}]}
    await store.batch(request(snap, [element(snap)], dekking={"voltooid": True, "bereik": [ONE],
                                                              "structureel": {ONE: meting},
                                                              "proces": {"ACCEPTED": 1}}), snap, "a")
    view = await store.weergave(snap)
    assert view["dekking"]["structureel"] == {ONE: meting}
    # Andere tekst in lid 1: de oude meting geldt niet meer.
    gewijzigd = snapshot(ONE, second="Beta")
    for n in gewijzigd["nodes"]:
        if n["bron_iri"] == ONE:
            n["tekst"], n["bron_hash"] = "Iets anders", hashlib.sha256(b"Iets anders").hexdigest()
    assert (await store.weergave(gewijzigd))["dekking"]["structureel"] == {}


async def test_afgewezen_kandidaten_zijn_na_de_batch_terug_te_lezen():
    """Validatieplan V4: het beslisregister – ook wat geen element werd – staat bij de batch en komt
    terug in de audit van de weergave, en daarmee in de export."""
    snap = snapshot(ONE)
    register = [
        {"kandidaat_id": "Ka", "label": "C001", "bron_iri": ONE, "start": 2, "eind": 6,
         "mogelijke_klassen": ["Rechtssubject"], "bewijs": ["SUBJECT_NP"], "bewijs_fingerprint": "f1",
         "status": "ACCEPTED", "door": "model", "klasse": "Rechtssubject"},
        {"kandidaat_id": "Kb", "label": "C002", "bron_iri": ONE, "start": 7, "eind": 11,
         "mogelijke_klassen": ["Tijdsaanduiding"], "bewijs": ["TEMPORAL_DATE"], "bewijs_fingerprint": "f2",
         "status": "REJECTED", "door": "model", "reden": "geen annotatie",
         "detectiebijdragen": [{"kandidaat_id": "Kb", "detector": "tijd", "versie": "1",
                               "regel_versie": "1", "mogelijke_klassen": ["Tijdsaanduiding"],
                               "bewijs": [{"code": "TEMPORAL_DATE", "regel": "jas.tijd.datum"}], "opties": []}]},
        {"kandidaat_id": "Kc", "label": "C003", "bron_iri": ONE, "start": 2, "eind": 11,
         "mogelijke_klassen": ["Rechtsobject"], "vervallen": ["Variabele en variabelewaarde"],
         "bewijs": ["OBJECT_NP"], "status": "HUMAN_REVIEW", "door": "model", "klasse": "Rechtsobject",
         "reden": "R-ONGELDIG", "classifier_reden": "CLASSIFIER_ONGELDIGE_KLASSE:Variabele en variabelewaarde"},
    ]
    await store.batch(request(snap, [element(snap)], beslissingen=register), snap, "a")
    view = await store.weergave(snap)
    view["audit"] = await store.audit_weergave(view)
    [batch] = [a for a in view["audit"] if a["actie"] == "batch"]
    terug = {b["label"]: b for b in batch["detail"]["beslissingen"]}
    assert set(terug) == {"C001", "C002", "C003"}
    assert terug["C002"]["status"] == "REJECTED" and terug["C002"]["bewijs"] == ["TEMPORAL_DATE"]
    assert terug["C002"]["detectiebijdragen"] == register[1]["detectiebijdragen"]
    assert terug["C001"]["detectiebijdragen"] == []  # oude registers blijven geldig
    assert terug["C003"]["classifier_reden"].startswith("CLASSIFIER_ONGELDIGE_KLASSE")
    assert len(view["elementen"]) == 1          # het register maakt geen elementen


def test_beslisregister_weigert_een_onbekende_status():
    with pytest.raises(ValueError):
        Batch.model_validate(dict(batch_id="b", doel={"bron_iri": ONE}, snapshot_id="s", beslissingen=[
            {"kandidaat_id": "K", "bron_iri": ONE, "start": 0, "eind": 1, "status": "MISSCHIEN"}]))


async def test_revisiehistorie_per_laag():
    snap = snapshot(TWO)
    first = await store.batch(request(snap, [element(snap, TWO, 0, 4)]), snap, "lex")
    eid, layer = first["elementen"][0]["id"], first["lagen"][0]
    await store.beslis(eid, Beslissing(type="approve", snapshot_id=snap["snapshot_id"],
                                      verwachte_revisies={TWO: 1}), snap, "jan")
    await store.zet_status(layer["id"], "geaccordeerd", 2, "piet", snap)
    historie = await store.revisies(layer["id"])
    assert [(h["revisie"], h["actor"]) for h in historie] == [(3, "piet"), (2, "jan"), (1, "lex")]
    assert historie[0]["acties"] == [{"actie": "laag-status", "status": "geaccordeerd"}]
    assert historie[1]["acties"] == [{"actie": "approve", "element_id": eid}]
    # De ronde van Lex: het element dat hij maakte en de batch, die bij geen enkele laag apart hoort.
    assert [a["actie"] for a in historie[2]["acties"]] == ["element-gemaakt", "batch"]
    assert historie[2]["acties"][0]["element_id"] == eid
    assert historie[0]["tijdstip"].endswith("+00:00")


async def test_revisiehistorie_alleen_eigen_laag_en_geen_regel_bij_een_geweigerde_mutatie():
    snap = snapshot(ART)
    created = await store.batch(request(snap, [element(snap), element(snap, TWO, 0, 4)]), snap, "lex")
    een, twee = sorted(created["lagen"], key=lambda l: l["bron_iri"])
    eid_een = next(e["id"] for e in created["elementen"] if e["eigenaar_iri"] == ONE)
    acties_een = (await store.revisies(een["id"]))[0]["acties"]
    assert [a.get("element_id") for a in acties_een if a["actie"] == "element-gemaakt"] == [eid_een]
    with pytest.raises(HTTPException):
        await store.beslis(eid_een, Beslissing(type="approve", snapshot_id=snap["snapshot_id"],
                                              verwachte_revisies={ONE: 99}), snap, "jan")
    assert len(await store.revisies(een["id"])) == 1
    with pytest.raises(HTTPException) as exc:
        await store.revisies("bestaat-niet")
    assert exc.value.status_code == 404


async def test_technisch_detail_van_een_element(monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from rdflib import Graph
    from app import graafcontrole
    from app.config import get_settings
    from app.graaf_projectie_v2 import element_iri
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("v2-detail")
    from app.main import app

    async def nep_controle(laag_id, *, shacl=True):
        return {"laag_id": laag_id, "revisie": 1, "status": "in_orde", "afwijkingen": [], "shacl": None}
    monkeypatch.setattr(graafcontrole, "controleer_laag", nep_controle)
    snap = snapshot()
    uit = await store.batch(request(snap, [element(snap)]), snap, "lex")
    eid, laag_id = uit["elementen"][0]["id"], uit["lagen"][0]["id"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = {"X-User-Id": "v2-detail"}
        r = await client.get(f"/v1/annotatie/elementen/{eid}/graaf", headers=headers)
        assert r.status_code == 200
        body = r.json()
        assert body["laag_id"] == laag_id and body["graafcontrole"]["status"] == "in_orde"
        g = Graph().parse(data=body["turtle"], format="turtle")
        assert (element_iri(eid), None, None) in g
        # Geen wettekst-subject en geen persoon: de projectie zet nooit een actor in de graaf.
        assert not any(str(s).startswith("urn:bwb:") for s in g.subjects())
        assert "lex" not in body["turtle"]
        assert (await client.get("/v1/annotatie/elementen/bestaat-niet/graaf", headers=headers)).status_code == 404
    get_settings.cache_clear()


def _met_opties(snap, iri=ONE):
    """Een element op 'Alfa' (2–6) met de grensopties die de keten zou meegeven."""
    n = store.nodes_van(snap)[iri]
    trace = {"kandidaat": {"span": {"bron_iri": iri, "start": 2, "eind": 6},
                           "spanopties": [{"soort": "np", "start": 2, "eind": 11}, {"soort": "kern", "start": 7, "eind": 11}]}}
    assert n["tekst"][2:11] == "Alfa Alfa" and len(n["tekst"]) == 11
    return element(snap, iri, 2, 6, trace=trace)


async def test_grenskeuze_rekent_het_anker_uit_de_bron():
    snap = snapshot(ONE)
    uit = await store.batch(request(snap, [_met_opties(snap)]), snap, "lex")
    eid = uit["elementen"][0]["id"]
    r = await store.beslis(eid, Beslissing(type="grens", wijziging={"optie": 0}, snapshot_id=snap["snapshot_id"],
                                           verwachte_revisies={ONE: 1}), snap, "jan")
    el = r["element"]
    assert el["tekst"] == "Alfa Alfa" and el["ankers"][0]["start"] == 2 and el["ankers"][0]["eind"] == 11
    assert el["lifecycle"] == "edited" and el["gewijzigd_door"] == "mens"
    besluit = el["beslissingen"][-1]
    assert besluit["type"] == "grens" and besluit["voor"]["tekst"] == "Alfa" and besluit["nieuw"]["tekst"] == "Alfa Alfa"
    laag_id = uit["lagen"][0]["id"]
    assert [a["actie"] for a in (await store.revisies(laag_id))[0]["acties"]] == ["grens"]


@pytest.mark.parametrize("wijziging", [{"optie": 5}, {"optie": -1}, {"optie": "0"}, {"optie": True}, {}, {"optie": 0, "tekst": "x"}])
async def test_grenskeuze_weigert_een_ongeldige_optie(wijziging):
    snap = snapshot(ONE)
    eid = (await store.batch(request(snap, [_met_opties(snap)]), snap, "lex"))["elementen"][0]["id"]
    with pytest.raises(HTTPException) as exc:
        await store.beslis(eid, Beslissing(type="grens", wijziging=wijziging, snapshot_id=snap["snapshot_id"],
                                           verwachte_revisies={ONE: 1}), snap, "jan")
    assert exc.value.status_code == 422


async def test_grenskeuze_zonder_opties_en_op_een_vergrendeld_element():
    snap = snapshot(ONE)
    eid = (await store.batch(request(snap, [element(snap)]), snap, "lex"))["elementen"][0]["id"]
    with pytest.raises(HTTPException) as exc:
        await store.beslis(eid, Beslissing(type="grens", wijziging={"optie": 0}, snapshot_id=snap["snapshot_id"],
                                           verwachte_revisies={ONE: 1}), snap, "jan")
    assert exc.value.status_code == 422
    snap2 = snapshot(ONE, second="Gamma")
    eid2 = (await store.batch(request(snap2, [_met_opties(snap2)], batch_id="b2"), snap2, "lex"))["elementen"][0]["id"]
    await store.beslis(eid2, Beslissing(type="approve", snapshot_id=snap2["snapshot_id"], verwachte_revisies={ONE: 1}), snap2, "jan")
    with pytest.raises(HTTPException) as exc:
        await store.beslis(eid2, Beslissing(type="grens", wijziging={"optie": 0}, snapshot_id=snap2["snapshot_id"],
                                            verwachte_revisies={ONE: 2}), snap2, "jan")
    assert exc.value.status_code == 409


async def test_zoeken_verifieert_de_herkomstfilters_in_postgres(monkeypatch):
    from app import graaf_projectie_v2, annotatie_v2_zoeken
    snap = snapshot(ONE)
    spoor = {"beslissing": {"door": "model"}, "twijfel": [{"reden": "DETECTOR_CONFLICT"}]}
    agent = (await store.batch(request(snap, [element(snap, trace=spoor, aandacht="geel", jas_subtype="parameter")]),
                               snap, "lex"))
    mens = await store.batch(request(snap, [element(snap, ONE, 7, 11)], batch_id="m", revisions={ONE: 1}), snap, "jan", mens=True)
    ids = {"agent": agent["elementen"][0]["id"], "mens": mens["elementen"][0]["id"]}
    async with db.get_engine().begin() as conn:
        from sqlalchemy import update
        await conn.execute(update(db.annotatie_v2_lagen).values(geprojecteerd_revisie=2))

    async def candidates(_):
        # De graaf levert hier bewust álles: de filters moeten in Postgres opnieuw worden toegepast.
        return {"ids": sorted(ids.values()), "manifest": {agent["lagen"][0]["id"]: 2}, "beschikbaar": True}

    async def resolve(_):
        return snap
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)

    async def gevonden(**filters):
        page = await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=ONE, **filters))
        return {r["id"] for r in page["resultaten"] if r.get("soort") != "verwijzing"}
    assert await gevonden(herkomst=["mens"]) == {ids["mens"]}
    assert await gevonden(aandacht=["geel"]) == {ids["agent"]}
    assert await gevonden(subtype=["parameter"]) == {ids["agent"]}
    assert await gevonden(beslist_door=["model"]) == {ids["agent"]}
    assert await gevonden(met_twijfel=False) == {ids["mens"]}
    with pytest.raises(ValueError):
        Zoekvraag(herkomst=["robot"])


# --- terugval: geen klasse gekozen, geen klasseclaim -------------------------------------------------


async def test_een_lege_klasse_mag_alleen_bij_een_terugval():
    snap = snapshot(ONE)
    with pytest.raises(HTTPException) as exc:
        await store.batch(request(snap, [{**element(snap), "klasse": ""}]), snap, "lex")
    assert exc.value.status_code == 422
    uit = await store.batch(request(snap, [{**element(snap), **TERUGVAL}]), snap, "lex")
    assert uit["elementen"][0]["klasse"] == ""


async def test_akkoord_vraagt_eerst_een_klasse_en_een_edit_kiest_hem():
    snap = snapshot(ONE)
    eid = (await store.batch(request(snap, [{**element(snap), **TERUGVAL}]), snap, "lex"))["elementen"][0]["id"]
    with pytest.raises(HTTPException) as exc:
        await store.beslis(eid, Beslissing(type="approve", snapshot_id=snap["snapshot_id"],
                                          verwachte_revisies={ONE: 1}), snap, "jurist")
    assert exc.value.status_code == 422
    r = await store.beslis(eid, Beslissing(type="edit", snapshot_id=snap["snapshot_id"], verwachte_revisies={ONE: 1},
                                          wijziging={"klasse": "Rechtsfeit"}), snap, "jurist")
    assert r["element"]["klasse"] == "Rechtsfeit" and r["element"]["id"] == eid


async def test_de_jurist_kiest_welke_klasse_een_tijdsaanduiding_verbijzondert():
    """H2:107; M01 h.4 §12: de analyse legt vast of een tijdsaanduiding een parameter of een variabele verbijzondert.
    De jurist kiest het subtype bij een bewerking; een subtype van een andere klasse is een 422, en wisselt de klasse,
    dan vervalt een subtype dat niet meer past."""
    snap = snapshot(ONE)
    tijd = {**element(snap), "klasse": "Tijdsaanduiding", "jas_subtype": "verbijzondert parameter"}
    eid = (await store.batch(request(snap, [tijd]), snap, "lex"))["elementen"][0]["id"]

    def edit(revisie: int, **wijziging):
        return store.beslis(eid, Beslissing(type="edit", snapshot_id=snap["snapshot_id"], verwachte_revisies={ONE: revisie},
                                            wijziging=wijziging), snap, "jurist")

    r = await edit(1, jas_subtype="verbijzondert variabele")
    assert r["element"]["jas_subtype"] == "verbijzondert variabele"
    assert r["element"]["beslissingen"][-1]["voor"] == {"jas_subtype": "verbijzondert parameter"}
    with pytest.raises(HTTPException) as exc:
        await edit(2, jas_subtype="parameterwaarde")
    assert exc.value.status_code == 422 and exc.value.detail["fout"] == "subtype_past_niet"
    r = await edit(2, klasse="Rechtsobject")
    assert r["element"]["jas_subtype"] == ""
    r = await edit(3, klasse="Variabele en variabelewaarde", jas_subtype="variabele")
    assert (r["element"]["klasse"], r["element"]["jas_subtype"]) == ("Variabele en variabelewaarde", "variabele")


async def test_een_afleidingsregel_zegt_wat_zij_afleidt():
    """Besluit gebruiker 18 dec 2026: een Afleidingsregel draagt haar uitvoer (`afleidt`), zodat een afleidingsregel binnen
    een andere met dezelfde uitvoer als dubbeling herkenbaar is. Bij een andere klasse vervalt het stil in een voorstel,
    is het een 422 bij een bewerking, en wisselt de klasse weg, dan vervalt de oude uitvoer."""
    snap = snapshot(ONE)
    regel = {**element(snap), "klasse": "Afleidingsregel", "afleidt": "  aantal termijnen "}
    eid = (await store.batch(request(snap, [regel]), snap, "lex"))["elementen"][0]["id"]
    [el] = (await store.weergave(snap))["elementen"]
    assert el["afleidt"] == "aantal termijnen"
    view = await store.weergave(snap)
    assert store.lijst_weergave(view)["elementen"][0]["afleidt"] == "aantal termijnen"

    def edit(revisie: int, **wijziging):
        return store.beslis(eid, Beslissing(type="edit", snapshot_id=snap["snapshot_id"], verwachte_revisies={ONE: revisie},
                                            wijziging=wijziging), snap, "jurist")

    r = await edit(1, afleidt="bedrag per termijn")
    assert r["element"]["afleidt"] == "bedrag per termijn"
    assert r["element"]["beslissingen"][-1]["voor"] == {"afleidt": "aantal termijnen"}
    with pytest.raises(HTTPException) as exc:
        await edit(2, klasse="Rechtsfeit", afleidt="x")
    assert exc.value.status_code == 422 and exc.value.detail["fout"] == "afleidt_past_niet"
    r = await edit(2, klasse="Rechtsfeit")
    assert r["element"]["afleidt"] == ""

    anders = {**element(snap), "klasse": "Rechtsfeit", "afleidt": "iets"}
    assert Element.model_validate(anders).afleidt == ""


async def test_een_latere_klassekeuze_vervangt_de_onbeoordeelde_terugval():
    snap = snapshot(ONE)
    eid = (await store.batch(request(snap, [{**element(snap), **TERUGVAL}], batch_id="r1"), snap, "lex"))["elementen"][0]["id"]
    await store.batch(request(snap, [{**element(snap), "klasse": "Rechtsfeit"}], batch_id="r2", revisions={ONE: 1}), snap, "lex")
    [el] = (await store.weergave(snap))["elementen"]
    assert (el["id"], el["klasse"]) == (eid, "Rechtsfeit")
    # Andersom laat een nieuwe terugval de gekozen klasse staan.
    await store.batch(request(snap, [{**element(snap), **TERUGVAL}], batch_id="r3", revisions={ONE: 2}), snap, "lex")
    assert [e["klasse"] for e in (await store.weergave(snap))["elementen"]] == ["Rechtsfeit"]


@pytest.mark.parametrize("bulk", [False, True])
async def test_een_oud_subtype_bij_een_tijdsaanduiding_is_te_corrigeren(bulk):
    """Acceptatie 24 nov 2026: "zes weken" (art. 9 lid 1 Iw 1990) stond als Tijdsaanduiding met het oude subtype
    parameterwaarde. Een correctie zet het op verbijzondert parameter, los en in bulk; een correctie van iets anders
    laat het subtype dat niet bij de klasse past niet staan."""
    from app.annotatie_v2_contracts import Laagbesluiten
    snap = snapshot(ONE)
    oud = {**element(snap), "klasse": "Tijdsaanduiding", "jas_subtype": "parameterwaarde"}
    r = await store.batch(request(snap, [oud, {**oud, "ankers": element(snap, start=7, end=11)["ankers"],
                                               "tekst": element(snap, start=7, end=11)["tekst"]}]), snap, "lex")
    eid, ander = (e["id"] for e in r["elementen"])
    laag_id = r["elementen"][0]["laag_id"]
    if bulk:
        await store.beslis_laag(laag_id, Laagbesluiten(verwachte_revisie=1, snapshot_id=snap["snapshot_id"], besluiten=[
            {"element_id": eid, "type": "edit", "wijziging": {"jas_subtype": "verbijzondert parameter"}},
            {"element_id": ander, "type": "edit", "wijziging": {"toelichting": "De termijn."}}]), snap, "jurist")
    else:
        for i, (x, w) in enumerate(((eid, {"jas_subtype": "verbijzondert parameter"}), (ander, {"toelichting": "De termijn."}))):
            await store.beslis(x, Beslissing(type="edit", snapshot_id=snap["snapshot_id"], verwachte_revisies={ONE: 1 + i},
                                             wijziging=w), snap, "jurist")
    per_id = {e["id"]: e for e in (await store.weergave(snap))["elementen"]}
    assert per_id[eid]["jas_subtype"] == "verbijzondert parameter"
    assert per_id[ander]["jas_subtype"] == ""   # parameterwaarde past niet bij een Tijdsaanduiding


async def test_zoeken_verifieert_klasse_tekst_en_laagstatus_in_postgres(monkeypatch):
    """Karakterisering van de inhoudsfilters: de graaf levert alles, Postgres beslist (klasse, tekst per veld, exact of
    bevat, laagstatus), en een element buiten het bereik van een lid is een verwijzing."""
    from app import graaf_projectie_v2, annotatie_v2_zoeken
    snap = snapshot(ONE)
    eerste = await store.batch(request(snap, [element(snap, toelichting="Een partij"),
                                              {**element(snap, ONE, 7, 11), "klasse": "Rechtsobject"}]), snap, "lex")
    ids = {e["klasse"]: e["id"] for e in eerste["elementen"]}
    laag = eerste["lagen"][0]["id"]
    async with db.get_engine().begin() as conn:
        from sqlalchemy import update
        await conn.execute(update(db.annotatie_v2_lagen).values(geprojecteerd_revisie=1))

    async def candidates(_):
        return {"ids": sorted(ids.values()), "manifest": {laag: 1}, "beschikbaar": True}

    async def resolve(_):
        return snap
    monkeypatch.setattr(graaf_projectie_v2, "zoek_kandidaten", candidates)
    monkeypatch.setattr(annotatie_v2_zoeken, "resolve_bron", resolve)

    async def gevonden(**filters):
        page = await annotatie_v2_zoeken.zoek(Zoekvraag(bron_iri=ONE, **filters))
        assert page["status"] == "ok" and page["volledig"]
        return {r["klasse"] for r in page["resultaten"]}
    assert await gevonden() == {"Rechtssubject", "Rechtsobject"}
    assert await gevonden(jas_klassen=["Rechtsobject"]) == {"Rechtsobject"}
    assert await gevonden(tekst="alfa") == {"Rechtssubject", "Rechtsobject"}
    assert await gevonden(tekst="alfa", match="exact") == set()
    assert await gevonden(tekst="Alfa", match="exact", tekstveld="citaat") == {"Rechtssubject", "Rechtsobject"}
    assert await gevonden(tekst="partij") == {"Rechtssubject"}
    assert await gevonden(tekst="partij", tekstveld="citaat") == set()
    assert await gevonden(tekst="partij", tekstveld="toelichting") == {"Rechtssubject"}
    assert await gevonden(laagstatus=["geaccordeerd"]) == set()
    assert await gevonden(laagstatus=[eerste["lagen"][0]["status"]]) == {"Rechtssubject", "Rechtsobject"}


async def test_stand_van_een_laag_telt_haar_open_markeringen():
    """De stand van een laag in de weergave rekent over haar eigen markeringen (op laag-id, niet op bron-IRI): een
    open markering zegt *Beoordelen*, niet *Accorderen*."""
    snap = snapshot(ONE)
    await store.batch(request(snap, [element(snap)]), snap, "agent")
    view = await store.weergave(snap)
    assert view["lagen"][0]["stand"]["reden"] == "Beoordelen: 1 markering staat nog open."


def test_afleidt_kent_een_klasse():
    """Het contract laadt los (zonder `jas_klassen`), dus het draagt de naam zelf; die blijft gelijk."""
    from app import annotatie_v2_contracts, jas_klassen
    assert annotatie_v2_contracts.AFLEIDINGSREGEL == jas_klassen.AFLEIDINGSREGEL
