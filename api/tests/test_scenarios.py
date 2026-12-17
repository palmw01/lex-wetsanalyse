"""Juridische scenario's (G10b) en de praktijkvoorbeelden als lijst (G7), plan methode-gaten fase 2b.

De vorm volgt de skill (`references/juridisch-scenario.md`): S01, stap S01.2, een rechtsgevolg is een relatie
creëert/wijzigt/beëindigt. Getoetst: de verwijzingen bestaan, één happy scenario, revisies en audit, accorderen en weer
concept, de volgorde, wissen, Lex leest mee in het werkgebied, de momentopname, het rapport en de migratie van het oude
veld `praktijkvoorbeeld`."""
from __future__ import annotations

from sqlalchemy import func, insert, select, update

from app import artefact_versies, db
from app import werkgebied_export as export
from gedeelde_bron import ART, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _annoteer, _begrip

RELATIE = "R" + "0123456789abcdef"


def _url(wg, *rest) -> str:
    return "/".join([f"/v1/werkgebieden/{wg['id']}/scenarios", *rest])


async def _wg_met_voorbeelden(client) -> dict:
    wg = await _nieuw(client)
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}", json={
        "verwachte_revisie": wg["revisie"],
        "praktijkvoorbeelden": [{"tekst": "Een ondernemer vraagt uitstel van betaling."},
                                {"tekst": "Het verzoek komt na de termijn."}]})
    assert r.status_code == 200, r.text
    return r.json()


def _happy(wg, **extra) -> dict:
    return {"naam": "Uitstel verleend", "happy": True, "praktijkvoorbeeld_id": wg["praktijkvoorbeelden"][0]["id"],
            "rechtssubject": {"rol": "de belastingschuldige", "naam": "Bakkerij De Korenaar"},
            "stappen": [{"gebeurtenis": "verzoek om uitstel van betaling", "moment": "na de dagtekening",
                         "soort": "handeling",
                         "toestand_voor": [{"tekst": "belastingschuld"}],
                         "toestand_na": [{"tekst": "belastingschuld met uitstel"}]},
                        {"gebeurtenis": "verlenen van uitstel", "soort": "handeling"}], **extra}


# --- G7 --------------------------------------------------------------------------------------------------

async def test_praktijkvoorbeelden_als_lijst_met_het_oude_veld_als_eerste(client):
    wg = await _wg_met_voorbeelden(client)
    eerste, tweede = wg["praktijkvoorbeelden"]
    assert (eerste["meest_gangbaar"], tweede["meest_gangbaar"]) == (True, False)
    assert wg["praktijkvoorbeeld"] == eerste["tekst"]
    assert eerste["id"].startswith("pv-") and eerste["id"] != tweede["id"]

    # Omdraaien: de ids blijven, de eerste is nu de andere, en het oude veld volgt.
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}", json={
        "verwachte_revisie": wg["revisie"], "praktijkvoorbeelden": [{"id": tweede["id"], "tekst": tweede["tekst"]},
                                                       {"id": eerste["id"], "tekst": eerste["tekst"]}]})
    wg = r.json()
    assert [v["id"] for v in wg["praktijkvoorbeelden"]] == [tweede["id"], eerste["id"]]
    assert wg["praktijkvoorbeeld"] == tweede["tekst"]

    # Alleen het oude veld zet de tekst van de eerste; leeg haalt de eerste weg.
    wg = (await client.patch(f"/v1/werkgebieden/{wg['id']}",
                             json={"verwachte_revisie": wg["revisie"], "praktijkvoorbeeld": "Nieuw"})).json()
    assert [v["tekst"] for v in wg["praktijkvoorbeelden"]] == ["Nieuw", eerste["tekst"]]
    assert wg["praktijkvoorbeelden"][0]["id"] == tweede["id"]
    wg = (await client.patch(f"/v1/werkgebieden/{wg['id']}",
                             json={"verwachte_revisie": wg["revisie"], "praktijkvoorbeeld": ""})).json()
    assert [v["tekst"] for v in wg["praktijkvoorbeelden"]] == [eerste["tekst"]] and wg["praktijkvoorbeeld"] == eerste["tekst"]

    # Allebei tegelijk is een fout van de client; een lege tekst ook.
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}", json={"verwachte_revisie": wg["revisie"], "praktijkvoorbeeld": "x",
                                                                 "praktijkvoorbeelden": []})
    assert r.status_code == 422
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}", json={"verwachte_revisie": wg["revisie"],
                                                                 "praktijkvoorbeelden": [{"tekst": "  "}]})
    assert r.status_code == 422


async def test_aanmaken_met_een_praktijkvoorbeeld_maakt_een_rij(client):
    r = await client.post("/v1/werkgebieden", json={"naam": "A", "praktijkvoorbeeld": "Een burger vraagt bijstand."})
    wg = r.json()
    assert [v["tekst"] for v in wg["praktijkvoorbeelden"]] == ["Een burger vraagt bijstand."]
    r = await client.post("/v1/werkgebieden", json={"naam": "B", "praktijkvoorbeelden": [{"tekst": "Een"}, {"tekst": "Twee"}]})
    wg = r.json()
    assert wg["praktijkvoorbeeld"] == "Een" and len(wg["praktijkvoorbeelden"]) == 2


async def test_de_migratie_maakt_het_oude_veld_de_eerste_rij(client):
    wg = await _nieuw(client)
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.werkgebieden).where(db.werkgebieden.c.id == wg["id"])
                           .values(praktijkvoorbeeld="Oud voorbeeld", praktijkvoorbeelden=[]))
        await db._na_kolom(conn, db.werkgebieden, db.werkgebieden.c.praktijkvoorbeelden)
        await db._na_kolom(conn, db.werkgebieden, db.werkgebieden.c.praktijkvoorbeelden)  # idempotent
    wg = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    assert [(v["tekst"], v["meest_gangbaar"]) for v in wg["praktijkvoorbeelden"]] == [("Oud voorbeeld", True)]


async def test_een_voorbeeld_met_een_scenario_haal_je_niet_weg(client):
    wg = await _wg_met_voorbeelden(client)
    assert (await client.post(_url(wg), json={"inhoud": _happy(wg)})).status_code == 201
    wg = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}", json={"verwachte_revisie": wg["revisie"],
                                                                 "praktijkvoorbeelden": [{"id": wg["praktijkvoorbeelden"][1]["id"], "tekst": "x"}]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "voorbeeld_in_gebruik"


# --- G10b ------------------------------------------------------------------------------------------------

async def test_een_happy_scenario_met_stappen_revisies_en_audit(client):
    wg = await _wg_met_voorbeelden(client)
    r = await client.post(_url(wg), json={"inhoud": _happy(wg)})
    assert r.status_code == 201, r.text
    s = r.json()
    assert (s["sid"], s["status"], s["revisie"], s["happy"], s["herkomst"]) == ("S01", "concept", 1, True, "jurist")
    stappen = s["inhoud"]["stappen"]
    assert [x["nr"] for x in stappen] == ["S01.1", "S01.2"]
    assert all(x["id"].startswith("st-") for x in stappen)
    assert stappen[0]["toestand_voor"][0]["stand"] == "nog_niet_geanalyseerd"

    # Een stap ertussen: de bestaande houden hun id, de nummers volgen de tijd.
    inhoud = {**_happy(wg), "stappen": [stappen[0], {"gebeurtenis": "verstrijken van de termijn", "soort": "tijdsverloop"},
                                        stappen[1]]}
    inhoud["stappen"] = [{k: v for k, v in x.items() if k in ("id", "gebeurtenis", "moment", "soort")} for x in inhoud["stappen"]]
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1, "inhoud": inhoud})
    assert r.status_code == 200, r.text
    s2 = r.json()
    assert s2["revisie"] == 2 and [x["nr"] for x in s2["inhoud"]["stappen"]] == ["S01.1", "S01.2", "S01.3"]
    assert s2["inhoud"]["stappen"][2]["id"] == stappen[1]["id"]
    assert s2["inhoud"]["stappen"][1]["id"] not in {x["id"] for x in stappen}

    # Dezelfde inhoud nog eens: geen revisie. Een oude revisie: 412.
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 2, "inhoud": {**inhoud, "stappen": [
        {"id": x["id"], "gebeurtenis": x["gebeurtenis"], "moment": x["moment"], "soort": x["soort"]} for x in s2["inhoud"]["stappen"]]}})
    assert r.json()["revisie"] == 2
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1, "inhoud": inhoud})
    assert r.status_code == 412 and r.json()["detail"]["revisie"] == 2

    revs = (await client.get(_url(wg, s["id"], "revisies"))).json()["revisies"]
    assert [x["actie"] for x in revs] == ["scenario-gewijzigd", "scenario-aangemaakt"]
    async with db.get_engine().connect() as conn:
        acties = (await conn.execute(select(db.werkgebied_audit.c.actie).where(
            db.werkgebied_audit.c.werkgebied_id == wg["id"]))).scalars().all()
    assert {"scenario-aangemaakt", "scenario-gewijzigd"} <= set(acties)


async def test_een_tweede_happy_scenario_en_varianten(client):
    wg = await _wg_met_voorbeelden(client)
    happy = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    r = await client.post(_url(wg), json={"inhoud": _happy(wg, naam="Nog een")})
    assert r.status_code == 409 and r.json()["detail"]["sid"] == "S01"
    variant = {"naam": "Te laat", "praktijkvoorbeeld_id": wg["praktijkvoorbeelden"][1]["id"], "variant_van": happy["id"],
               "afwijking": "Het verzoek komt na de termijn.", "stappen": [{"gebeurtenis": "verzoek om uitstel"}]}
    v = (await client.post(_url(wg), json={"inhoud": variant})).json()
    assert (v["sid"], v["happy"], v["variant_van_sid"]) == ("S02", False, "S01")
    tweede = (await client.post(_url(wg), json={"inhoud": {**variant, "naam": "Bezwaar"}})).json()

    # Het happy scenario eerst, dan de varianten op volgorde; omdraaien verandert geen revisie.
    lijst = (await client.get(_url(wg))).json()["scenarios"]
    assert [x["sid"] for x in lijst] == ["S01", "S02", "S03"]
    r = await client.post(_url(wg, "volgorde"), json={"ids": [tweede["id"], v["id"], happy["id"]]})
    assert [x["sid"] for x in r.json()["scenarios"]] == ["S01", "S03", "S02"]
    assert r.json()["scenarios"][1]["revisie"] == 1
    r = await client.post(_url(wg, "volgorde"), json={"ids": [v["id"]]})
    assert r.status_code == 422

    # Een variant van zichzelf, of van iets dat er niet is, kan niet.
    r = await client.patch(_url(wg, v["id"]), json={"verwachte_revisie": 1, "inhoud": {**variant, "variant_van": v["id"]}})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "variant_van"
    r = await client.post(_url(wg), json={"inhoud": {**variant, "variant_van": "bestaat-niet"}})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "onbekend"
    # Happy én een variant tegelijk is een fout van de client.
    r = await client.post(_url(wg), json={"inhoud": {**variant, "happy": True}})
    assert r.status_code == 422

    # Het happy scenario wis je pas als de varianten los zijn.
    r = await client.delete(_url(wg, happy["id"]), params={"verwachte_revisie": 1})
    assert r.status_code == 409 and r.json()["detail"]["varianten"] == ["S02", "S03"]
    for x in (v, tweede):
        assert (await client.delete(_url(wg, x["id"]), params={"verwachte_revisie": 1})).status_code == 200
    assert (await client.delete(_url(wg, happy["id"]), params={"verwachte_revisie": 1})).status_code == 200
    assert (await client.get(_url(wg, happy["id"]))).status_code == 404
    # Een nummer wordt niet opnieuw uitgegeven.
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    assert s["sid"] == "S04"


async def test_verwijzingen_naar_de_analyse_bestaan_en_dragen_bestaat(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _wg_met_voorbeelden(client), bron_iri=ART))["werkgebied"]
    sel = wg["bronnen"][0]["id"]
    begrip = await _begrip(client, wg, "uitstel van betaling", ids["ar"])
    async with db.get_engine().begin() as conn:
        await conn.execute(insert(db.annotatie_v2_relaties).values(
            id=RELATIE, laag_id="laag", inhoud={"id": RELATIE, "type": "creeert"}))
    stap = {"gebeurtenis": "verlenen van uitstel", "soort": "handeling",
            "rechtsfeit": {"markering_id": ids["ar"], "begrip_id": begrip["id"]},
            "toestand_voor": [{"verwijzing": {"soort": "markering", "id": ids["rs"]}, "bronnen": [{"soort": "bronselectie", "id": sel}]}],
            "rechtsgevolgen": [{"effect": "ontstaat", "rechtsbetrekking": {"verwijzing": {"soort": "begrip", "id": begrip["id"]}},
                                "grondslag": {"relatie_id": RELATIE}}],
            "toestand_na": [{"tekst": "uitstel", "verwijzing": {"soort": "begrip", "id": begrip["id"]}}],
            "bronnen": [{"soort": "markering", "id": ids["ar"]}]}
    r = await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[stap])})
    assert r.status_code == 201, r.text
    s = r.json()
    st = s["inhoud"]["stappen"][0]
    assert st["rechtsfeit"]["markering_bestaat"] and st["rechtsfeit"]["begrip_bestaat"]
    assert st["toestand_voor"][0]["stand"] == "geanalyseerd" and st["toestand_voor"][0]["verwijzing"]["bestaat"]
    assert st["toestand_voor"][0]["bronnen"][0]["bestaat"] and st["rechtsgevolgen"][0]["grondslag"]["bestaat"]
    # Elke verwijzing draagt wat ze is, voor de werkplek: de naam van het begrip, de tekst van de markering, de
    # leesvorm van de relatie en het label van de bronselectie.
    assert st["rechtsfeit"]["begrip_label"] == "uitstel van betaling" and st["rechtsfeit"]["markering_label"]
    assert st["toestand_na"][0]["verwijzing"]["label"] == "uitstel van betaling"
    assert st["rechtsgevolgen"][0]["grondslag"]["label"] == "creëert"
    assert st["toestand_voor"][0]["bronnen"][0]["label"] == wg["bronnen"][0]["label"]

    # De grondslag van "ontstaat" is creëert, niet wijzigt.
    fout = {**stap, "rechtsgevolgen": [{**stap["rechtsgevolgen"][0], "effect": "wijzigt"}]}
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1, "inhoud": _happy(wg, stappen=[fout])})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "grondslag_type"
    # Een markering die er niet is: 422 met de verwijzing.
    fout = {**stap, "bronnen": [{"soort": "markering", "id": "bestaat-niet"}]}
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1, "inhoud": _happy(wg, stappen=[fout])})
    assert r.status_code == 422 and r.json()["detail"]["verwijzingen"] == [{"soort": "markering", "id": "bestaat-niet"}]
    # Een rechtsbetrekking zonder tekst en zonder verwijzing is niets.
    leeg = {**stap, "toestand_na": [{"tekst": " "}]}
    assert (await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1,
                                                        "inhoud": _happy(wg, stappen=[leeg])})).status_code == 422

    # Een markering die nog een voorstel van de keten is, draagt dat voorbehoud (fase 5c, bevinding 5); een begrip niet.
    async def _lifecycle(waarde):
        async with db.get_engine().begin() as conn:
            rij = (await conn.execute(select(db.annotatie_v2_elementen.c.inhoud).where(
                db.annotatie_v2_elementen.c.id == ids["rs"]))).scalar_one()
            await conn.execute(update(db.annotatie_v2_elementen).where(db.annotatie_v2_elementen.c.id == ids["rs"])
                               .values(inhoud={**rij, "lifecycle": waarde}))
        return (await client.get(_url(wg, s["id"]))).json()["inhoud"]["stappen"][0]
    st = await _lifecycle("voorgesteld")
    assert st["toestand_voor"][0]["verwijzing"]["voorstel"] is True
    assert st["toestand_voor"][0]["stand"] == "geanalyseerd"
    assert "voorstel" not in st["toestand_na"][0]["verwijzing"]
    st = await _lifecycle("human_approved")
    assert st["toestand_voor"][0]["verwijzing"]["voorstel"] is False

    # Een markering die verdwijnt, laat het scenario staan met `bestaat: false`.
    async with db.get_engine().begin() as conn:
        await conn.execute(db.annotatie_v2_elementen.delete().where(db.annotatie_v2_elementen.c.id == ids["rs"]))
    st = (await client.get(_url(wg, s["id"]))).json()["inhoud"]["stappen"][0]
    assert st["toestand_voor"][0]["verwijzing"]["bestaat"] is False

    # Het rapport noemt de stap met het begrip en de bron, in hoofdstuk 5.
    tekst = [t for _, t in await _rapportregels(wg["id"])]
    assert "5. Juridische scenario's" in tekst and "S01 Uitstel verleend" in tekst
    assert "S01.1 verlenen van uitstel" in tekst
    assert any(t.startswith("Rechtsgevolg: begrip “uitstel van betaling” ontstaat — grondslag: relatie R") for t in tekst)
    assert "Persoon: de belastingschuldige, bijvoorbeeld Bakkerij De Korenaar" in tekst
    assert "Praktijkvoorbeelden" in tekst and any(t.startswith("2. Het verzoek") for t in tekst)
    assert "Praktijkvoorbeeld: 1. Een ondernemer vraagt uitstel van betaling." in tekst


async def _rapportregels(werkgebied_id: str) -> list:
    """Hoofdstuk 3 en 5 van het rapport, uit dezelfde stand als de export (zonder wettekst)."""
    from app import begrip_store, scenario_store, werkgebied_store
    from app.werkgebied_rapport import dossier_regels, scenarios_regels
    data = {"werkgebied": await werkgebied_store.haal(werkgebied_id), "inventaris": {"elementen": [], "afgewezen": []},
            "begrippen": (await begrip_store.export(werkgebied_id, "jurist-a"))["begrippen"],
            "scenarios": await scenario_store.lijst(werkgebied_id)}
    return [*dossier_regels(export._dossier(data)), *scenarios_regels(export._scenarios(data, {}))]


async def test_accorderen_en_weer_concept(client):
    wg = await _wg_met_voorbeelden(client)
    leeg = (await client.post(_url(wg), json={"inhoud": {"naam": "Nog leeg"}})).json()
    r = await client.post(_url(wg, leeg["id"], "accorderen"), json={"verwachte_revisie": 1})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "geen_stappen"

    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    s = (await client.post(_url(wg, s["id"], "accorderen"), json={"verwachte_revisie": 1, "reden": "Klopt"})).json()
    assert s["status"] == "geaccordeerd" and s["besluit"]["door"] == "jurist-a" and s["besluit"]["reden"] == "Klopt"
    # Nog eens accorderen verandert niets.
    assert (await client.post(_url(wg, s["id"], "accorderen"), json={"verwachte_revisie": 2})).json()["revisie"] == 2
    # Een wijziging maakt het weer een concept.
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 2, "inhoud": _happy(wg, naam="Anders")})
    s = r.json()
    assert (s["status"], s["besluit"]) == ("concept", None)
    s = (await client.post(_url(wg, s["id"], "accorderen"), json={"verwachte_revisie": 3})).json()
    s = (await client.post(_url(wg, s["id"], "heropenen"), json={"verwachte_revisie": 4, "reden": "Variant nodig"})).json()
    assert s["status"] == "concept" and s["revisie"] == 5
    assert (await client.post(_url(wg, s["id"], "heropenen"), json={"verwachte_revisie": 5})).json()["revisie"] == 5


async def test_het_agent_token_herschrijft_geen_geaccordeerd_scenario(client, monkeypatch):
    """Review api (8 dec 2026): een PATCH van Lex zette een geaccordeerd scenario terug op concept en wiste het besluit,
    terwijl accorderen en heropenen van de jurist zijn. Nu 409 `geaccordeerd`; na heropenen door de jurist mag het."""
    from app import agent_toegang, auth
    wg = await _wg_met_voorbeelden(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    s = (await client.post(_url(wg, s["id"], "accorderen"), json={"verwachte_revisie": 1, "reden": "Klopt"})).json()
    assert s["status"] == "geaccordeerd"

    with monkeypatch.context() as m:
        m.setattr(auth, "authenticate", lambda *_a, **_k: agent_toegang.AGENT_CLIENT)
        r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 2, "inhoud": _happy(wg, naam="Anders")})
        assert r.status_code == 409 and r.json()["detail"]["fout"] == "geaccordeerd", r.text
    na = (await client.get(_url(wg, s["id"]))).json()
    assert (na["status"], na["revisie"], na["besluit"]["reden"]) == ("geaccordeerd", 2, "Klopt")

    s = (await client.post(_url(wg, s["id"], "heropenen"), json={"verwachte_revisie": 2, "reden": "Aanvullen"})).json()
    with monkeypatch.context() as m:
        m.setattr(auth, "authenticate", lambda *_a, **_k: agent_toegang.AGENT_CLIENT)
        r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 3, "inhoud": _happy(wg, naam="Anders")})
        assert r.status_code == 200 and r.json()["status"] == "concept", r.text


async def test_lex_leest_mee_en_de_momentopname(client):
    wg = await _wg_met_voorbeelden(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    w = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    assert w["scenarios"]["telling"] == {"concept": 1, "geaccordeerd": 0}
    assert w["scenarios"]["scenarios"][0] == {
        "id": s["id"], "sid": "S01", "naam": "Uitstel verleend", "happy": True, "status": "concept",
        "stand": {"status": "te_doen", "reden": "Beoordelen en accorderen."}, "variant_van": "",
        "praktijkvoorbeeld_id": wg["praktijkvoorbeelden"][0]["id"], "rechtssubject": "de belastingschuldige",
        "stappen": 2, "buiten_werkgebied": 0}

    ref = {"werkgebied_id": wg["id"], "scenario_id": s["id"]}
    assert artefact_versies.sleutel_van("scenario", ref) == f"scenario:{wg['id']}:{s['id']}"
    assert artefact_versies.sleutel_van("scenarios", ref) == f"scenarios:{wg['id']}"
    assert artefact_versies.sleutel_van("scenario", {"werkgebied_id": wg["id"]}) is None
    assert (await artefact_versies._een_stand("scenario", ref))["scenario"]["sid"] == "S01"
    assert len((await artefact_versies._een_stand("scenarios", ref))["scenarios"]) == 1


async def test_een_stap_buiten_het_werkgebied_vraagt_een_reden(client):
    wg = await _wg_met_voorbeelden(client)
    buiten = {"gebeurtenis": "betalen van de schuld", "buiten_werkgebied": {"reden": "Betalen valt onder een ander werkgebied."}}
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[buiten])})).json()
    assert s["inhoud"]["stappen"][0]["buiten_werkgebied"]["reden"].startswith("Betalen")
    w = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    assert w["scenarios"]["scenarios"][0]["buiten_werkgebied"] == 1
    # Zonder reden valt de stap er ook buiten (besluit gebruiker 10 dec 2026).
    r = await client.post(_url(wg), json={"inhoud": _happy(wg, happy=False, stappen=[{**buiten, "buiten_werkgebied": {"reden": ""}}])})
    assert r.status_code == 201, r.text
    assert r.json()["inhoud"]["stappen"][0]["buiten_werkgebied"] == {"reden": ""}


async def test_een_werkgebied_wissen_wist_zijn_scenarios(client):
    wg = await _wg_met_voorbeelden(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    wg = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    r = await client.delete(f"/v1/werkgebieden/{wg['id']}", params={"verwachte_revisie": wg["revisie"]})
    assert r.status_code == 200, r.text
    async with db.get_engine().connect() as conn:
        for t, k in ((db.scenarios, "id"), (db.scenario_revisies, "scenario_id")):
            assert (await conn.execute(select(func.count()).select_from(t).where(t.c[k] == s["id"]))).scalar() == 0


async def test_onbekend_scenario_en_onbekend_veld(client):
    wg = await _wg_met_voorbeelden(client)
    assert (await client.get(_url(wg, "bestaat-niet"))).status_code == 404
    assert (await client.patch(_url(wg, "bestaat-niet"), json={"verwachte_revisie": 1, "inhoud": _happy(wg)})).status_code == 404
    assert (await client.delete(_url(wg, "bestaat-niet"), params={"verwachte_revisie": 1})).status_code == 404
    r = await client.post(_url(wg), json={"inhoud": {**_happy(wg), "onbekend": 1}})
    assert r.status_code == 422
    r = await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[{"id": "st-a", "gebeurtenis": "a"},
                                                                         {"id": "st-a", "gebeurtenis": "b"}])})
    assert r.status_code == 422


# --- G10d en G17 (fase 2c): deelvragen, stappen en de controle van 1e -------------------------------------------

async def _met_deelvragen(client, wg, *nieuw) -> tuple[dict, list[dict]]:
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/deelvragen/samen",
                          json={"verwachte_revisie": wg["revisie"], "nieuw": list(nieuw)})
    assert r.status_code == 200, r.text
    wg = r.json()
    return wg, [d for d in wg["deelvragen"] if d["status"] == "actief"]


async def _controle(client, wg) -> dict:
    r = await client.get(_url(wg, "controle"))
    assert r.status_code == 200, r.text
    return r.json()


async def _patch_deelvraag(client, wg_id: str, did: str, verwacht: int = 200, **velden) -> dict:
    rev = (await client.get(f"/v1/werkgebieden/{wg_id}")).json()["revisie"]
    r = await client.patch(f"/v1/werkgebieden/{wg_id}/deelvragen/{did}?vorm=deelvraag",
                           json={"verwachte_revisie": rev, **velden})
    assert r.status_code == verwacht, r.text
    return r.json()


async def test_een_stap_koppelen_van_twee_kanten_laat_het_scenario_staan(client):
    wg = await _wg_met_voorbeelden(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    st1, st2 = [x["id"] for x in s["inhoud"]["stappen"]]
    wg, (dv1, dv2) = await _met_deelvragen(
        client, wg, {"vraag": "Wanneer verleent de ontvanger uitstel?", "onderwerp": "Uitstel"},
        {"vraag": "Wat is een belastingschuld?", "soort": "begrippenkader", "onderwerp": "Begrippen"})
    assert (dv1["soort"], dv1["onderwerp"], dv1["stappen"], dv1["buiten_scenario"]) == ("direct", "Uitstel", [], "")
    assert dv2["soort"] == "begrippenkader"

    # Vooraf: de directe deelvraag mist een gebeurtenis (de begrippenkadervraag niet), en beide stappen een deelvraag.
    c = await _controle(client, wg)
    assert [d["id"] for d in c["deelvragen_zonder_stap"]] == [dv1["id"]]
    assert [x["nr"] for x in c["stappen_zonder_deelvraag"]] == ["S01.1", "S01.2"]
    assert c["scenarios_zonder_happy"] == [] and c["in_orde"] is False

    # Van de kant van de deelvraag.
    d = (await _patch_deelvraag(client, wg["id"], dv1["id"], stappen=[st1]))["deelvraag"]
    assert d["stappen"] == [st1]
    # Van de kant van het scenario.
    r = await client.post(_url(wg, s["id"], "stappen", st2, "deelvragen"), json={"deelvragen": [dv1["id"]]})
    assert r.status_code == 200, r.text
    assert r.json()["nr"] == "S01.2" and [x["id"] for x in r.json()["deelvragen"]] == [dv1["id"]]

    s2 = (await client.get(_url(wg, s["id"]))).json()
    assert (s2["revisie"], s2["status"]) == (1, "concept")
    assert [x["deelvragen"] for x in s2["inhoud"]["stappen"]] == [[dv1["id"]], [dv1["id"]]]
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/deelvragen/{dv1['id']}")).json()["stappen"] == [st1, st2]
    c = await _controle(client, wg)
    assert c["in_orde"] is True and c["telling"]["stappen"] == 2

    # Een tweede keer hetzelfde: geen nieuwe auditregel.
    await client.post(_url(wg, s["id"], "stappen", st2, "deelvragen"), json={"deelvragen": [dv1["id"]]})
    async with db.get_engine().connect() as conn:
        acties = (await conn.execute(select(db.werkgebied_audit.c.actie).where(
            db.werkgebied_audit.c.werkgebied_id == wg["id"]))).scalars().all()
    assert acties.count("scenario-stap-gekoppeld") == 1

    # De dekking: per deelvraag haar stappen en of er een bron bij is; de bestaande velden blijven.
    dek = {x["id"]: x for x in (await client.get(f"/v1/werkgebieden/{wg['id']}/deelvragen/dekking")).json()["deelvragen"]}
    assert dek[dv1["id"]]["stand"] == "geen_bron" and dek[dv1["id"]]["bronnen"] == []
    assert dek[dv1["id"]]["stappen"]["aantal"] == 2 and dek[dv1["id"]]["stappen"]["met_bron"] == 0
    assert [x["nr"] for x in dek[dv1["id"]]["stappen"]["per_stap"]] == ["S01.1", "S01.2"]
    assert dek[dv2["id"]]["stappen"] == {"aantal": 0, "met_bron": 0, "per_stap": []}

    # Wat niet bestaat: een stap buiten de scenario's, een deelvraag die niet actief is, een stap die er niet is.
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}/deelvragen/{dv1['id']}",
                           json={"verwachte_revisie": (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()["revisie"],
                                 "stappen": ["st-0000000000"]})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "stap_onbekend"
    r = await client.post(_url(wg, s["id"], "stappen", st1, "deelvragen"), json={"deelvragen": ["bestaat-niet"]})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "deelvraag_onbekend"
    r = await client.post(_url(wg, s["id"], "stappen", "st-0000000000", "deelvragen"), json={"deelvragen": []})
    assert r.status_code == 404 and r.json()["detail"]["fout"] == "stap_niet_gevonden"
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}/deelvragen/{dv1['id']}",
                           json={"verwachte_revisie": 1, "stappen": ["geen-stap"]})
    assert r.status_code == 422


async def test_een_stap_met_een_bron_telt_in_de_dekking(client):
    wg = (await _bron(client, await _wg_met_voorbeelden(client), bron_iri=ART))["werkgebied"]
    inhoud = _happy(wg)
    inhoud["stappen"][0]["bronnen"] = [{"soort": "bronselectie", "id": wg["bronnen"][0]["id"]}]
    s = (await client.post(_url(wg), json={"inhoud": inhoud})).json()
    st1 = s["inhoud"]["stappen"][0]["id"]
    wg, (dv,) = await _met_deelvragen(client, wg, "Wanneer verleent de ontvanger uitstel?")
    await _patch_deelvraag(client, wg["id"], dv["id"], stappen=[st1])
    dek = (await client.get(f"/v1/werkgebieden/{wg['id']}/deelvragen/dekking")).json()["deelvragen"][0]
    assert dek["stappen"]["per_stap"][0]["met_bron"] is True and dek["stappen"]["met_bron"] == 1


async def test_een_verdwenen_stap_een_opvolger_en_de_uitzonderingen(client):
    wg = await _wg_met_voorbeelden(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    st1, st2 = [x["id"] for x in s["inhoud"]["stappen"]]
    wg, (dv1, dv2) = await _met_deelvragen(client, wg, "Wanneer verleent de ontvanger uitstel?",
                                           {"vraag": "Wat is een belastingschuld?", "soort": "begrippenkader"})
    await _patch_deelvraag(client, wg["id"], dv1["id"], stappen=[st1])
    await _patch_deelvraag(client, wg["id"], dv2["id"], stappen=[st2])

    # Een verbetering van Lex overnemen: de opvolger neemt de stappen mee.
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/deelvragen/voorstellen",
                          json={"vragen": [{"vraag": "Onder welke voorwaarden verleent de ontvanger uitstel?",
                                            "soort": "direct", "onderwerp": "Uitstel"}], "vervangt": dv1["id"]})
    assert r.status_code == 200, r.text
    nieuw = r.json()["nieuw"][0]
    voorstel = next(d for d in r.json()["deelvragen"] if d["id"] == nieuw)
    assert voorstel["onderwerp"] == "Uitstel" and voorstel["herkomst"] == "lex"
    d = (await _patch_deelvraag(client, wg["id"], nieuw, status="actief"))["deelvraag"]
    assert d["stappen"] == [st1]

    # Stap 1 verdwijnt uit het scenario: de koppeling telt niet meer, en de controle zegt het.
    houd = [{k: v for k, v in x.items() if k in ("id", "gebeurtenis", "moment", "soort")} for x in s["inhoud"]["stappen"][1:]]
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1, "inhoud": {**_happy(wg), "stappen": houd}})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/deelvragen/{nieuw}")).json()["stappen"] == []
    c = await _controle(client, wg)
    assert [(x["id"], x["stap_verdwenen"]) for x in c["deelvragen_zonder_stap"]] == [(nieuw, True)]

    # Met een reden staat de deelvraag gemotiveerd buiten het scenario.
    d = (await _patch_deelvraag(client, wg["id"], nieuw, buiten_scenario="Gaat over de bevoegdheid, niet over een gebeurtenis."))
    assert d["deelvraag"]["buiten_scenario"].startswith("Gaat over")
    c = await _controle(client, wg)
    assert c["deelvragen_zonder_stap"] == [] and c["telling"]["deelvragen_buiten_scenario"] == 1

    # Het scenario gewist: ook de begrippenkadervraag verloor haar gebeurtenis, en wordt gemeld.
    r = await client.delete(_url(wg, s["id"]), params={"verwachte_revisie": 2})
    assert r.status_code == 200, r.text
    c = await _controle(client, wg)
    assert [x["id"] for x in c["deelvragen_zonder_stap"]] == [dv2["id"]]
    assert c["stappen_zonder_deelvraag"] == [] and c["scenarios_zonder_happy"] == []

    # Een stap buiten het werkgebied hoeft geen deelvraag; alleen varianten is een signaal.
    variant = {"naam": "Te laat", "stappen": [{"gebeurtenis": "verzoek na de termijn",
                                              "buiten_werkgebied": {"reden": "Valt onder bezwaar."}}]}
    s = (await client.post(_url(wg), json={"inhoud": variant})).json()
    c = await _controle(client, wg)
    assert c["stappen_zonder_deelvraag"] == [] and c["telling"]["stappen_buiten_werkgebied"] == 1
    assert [x["sid"] for x in c["scenarios_zonder_happy"]] == [s["sid"]]


async def test_soort_en_onderwerp_en_de_onderwerpen(client):
    wg = await _nieuw(client)
    wg, (dv1, dv2, dv3) = await _met_deelvragen(client, wg, {"vraag": "Een", "onderwerp": "  Uitstel  van betaling "},
                                                {"vraag": "Twee", "onderwerp": "Termijnen"}, "Drie")
    assert dv1["onderwerp"] == "Uitstel van betaling" and dv3["onderwerp"] == "" and dv3["soort"] == "direct"
    # In de bewerkstand: soort en onderwerp gaan mee met een wijziging; zonder blijven ze staan.
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/deelvragen/samen", json={
        "verwachte_revisie": wg["revisie"], "wijzigen": [{"id": dv3["id"], "vraag": "Drie", "soort": "begrippenkader",
                                                          "onderwerp": "Termijnen"},
                                                         {"id": dv1["id"], "vraag": "Een!"}]})
    assert r.status_code == 200, r.text
    per = {d["id"]: d for d in r.json()["deelvragen"]}
    assert (per[dv3["id"]]["soort"], per[dv3["id"]]["onderwerp"]) == ("begrippenkader", "Termijnen")
    assert per[dv1["id"]]["onderwerp"] == "Uitstel van betaling"
    d = (await _patch_deelvraag(client, wg["id"], dv2["id"], onderwerp=""))["deelvraag"]
    assert d["onderwerp"] == ""
    await _patch_deelvraag(client, wg["id"], dv2["id"], 422, soort="anders")
    await _patch_deelvraag(client, wg["id"], dv2["id"], 422, onderwerp="x" * 101)

    r = await client.get(f"/v1/werkgebieden/{wg['id']}/deelvragen/onderwerpen")
    assert r.status_code == 200
    assert r.json()["onderwerpen"] == [{"onderwerp": "Termijnen", "aantal": 1},
                                       {"onderwerp": "Uitstel van betaling", "aantal": 1}]
    # Bij het aanmaken van een werkgebied (de intake) gaan ze ook mee.
    r = await client.post("/v1/werkgebieden", json={"naam": "Met soort", "deelvragen": [
        {"vraag": "Wat is uitstel?", "herkomst": "lex", "soort": "begrippenkader", "onderwerp": "Begrippen"}]})
    assert r.status_code == 201, r.text
    assert (r.json()["deelvragen"][0]["soort"], r.json()["deelvragen"][0]["onderwerp"]) == ("begrippenkader", "Begrippen")


async def test_het_rapport_noemt_de_deelvragen_per_stap_en_de_afbakening(client):
    from app import bronselectie, scenario_controle, werkgebied_store
    from app.werkgebied_rapport import deelvragen_regels, scenarios_regels
    wg = await _wg_met_voorbeelden(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    st1 = s["inhoud"]["stappen"][0]["id"]
    wg, (dv1, dv2) = await _met_deelvragen(client, wg, {"vraag": "Wanneer uitstel?", "onderwerp": "Uitstel"},
                                           {"vraag": "Wat is een belastingschuld?", "soort": "begrippenkader"})
    await _patch_deelvraag(client, wg["id"], dv1["id"], stappen=[st1])
    data = {"werkgebied": await werkgebied_store.haal(wg["id"]), "overzicht": await bronselectie.overzicht(wg["id"]),
            "scenarios": await scenario_store_lijst(wg["id"]), "controle": await scenario_controle.controle(wg["id"])}
    rapport_scenarios = export._scenarios(data, {})
    assert rapport_scenarios[0].stappen[0].deelvragen == ["Deelvraag 1: Wanneer uitstel?"]
    a = export._afbakening(data)
    assert a.in_orde is False and a.stappen_zonder_deelvraag == ["S01.2 verlenen van uitstel"]
    assert a.deelvragen_zonder_stap == []
    regels = scenarios_regels(rapport_scenarios, a)
    teksten = [t for _s, t in regels]
    assert "Deelvragen: Deelvraag 1: Wanneer uitstel?" in teksten and "Afbakening" in teksten
    assert "– S01.2 verlenen van uitstel" in teksten

    d = export._deelvragen(data, {})
    assert d.deelvragen[0].stappen == ["S01.1 verzoek om uitstel van betaling"] and d.deelvragen[1].soort == "begrippenkader"
    regels = deelvragen_regels(d)
    assert ("Heading2", "Uitstel") in regels and ("Heading2", "Zonder onderwerp") in regels
    assert ("Heading3", "Deelvraag 1") in regels
    assert ("Meta", "Gebeurtenissen: S01.1 verzoek om uitstel van betaling") in regels
    assert ("Meta", "Soort: over het begrippenkader") in regels


async def scenario_store_lijst(werkgebied_id: str) -> list:
    from app import scenario_store
    return await scenario_store.lijst(werkgebied_id)


# --- G10c: Lex stelt het scenario op in de intake --------------------------------------------------------------------

async def test_het_agent_token_maakt_alleen_een_scenario_met_herkomst_lex(client, monkeypatch):
    """Wat Lex opstelt, heet zo en is een concept; een scenario 'van de jurist' maakt het agent-token niet. Accorderen
    blijft dicht voor Lex, schrijven en koppelen mag (`agent_toegang.TOEGESTAAN`)."""
    from app import agent_toegang, auth
    wg = await _wg_met_voorbeelden(client)
    monkeypatch.setattr(auth, "authenticate", lambda *_a, **_k: agent_toegang.AGENT_CLIENT)

    r = await client.post(_url(wg), json={"inhoud": _happy(wg)})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["fout"] == "herkomst"
    r = await client.post(_url(wg), json={"inhoud": _happy(wg), "herkomst": "lex"})
    assert r.status_code == 201, r.text
    s = r.json()
    assert (s["herkomst"], s["status"]) == ("lex", "concept")


    for methode, pad in (("POST", "/werkgebieden/{a}/scenarios"), ("PATCH", "/werkgebieden/{a}/scenarios/{b}"),
                         ("POST", "/werkgebieden/{a}/scenarios/{b}/stappen/{c}/deelvragen")):
        assert agent_toegang.mag(agent_toegang.AGENT_CLIENT, methode, pad)
    assert not agent_toegang.mag(agent_toegang.AGENT_CLIENT, "POST", "/werkgebieden/{a}/scenarios/{b}/accorderen")
    assert not agent_toegang.mag(agent_toegang.AGENT_CLIENT, "DELETE", "/werkgebieden/{a}/scenarios/{b}")


async def _zet_lifecycle(tabel, i: str, waarde: str) -> None:
    async with db.get_engine().begin() as conn:
        rij = (await conn.execute(select(tabel.c.inhoud).where(tabel.c.id == i))).scalar_one()
        await conn.execute(update(tabel).where(tabel.c.id == i).values(inhoud={**rij, "lifecycle": waarde}))


async def test_een_verworpen_of_vervangen_bron_en_een_begrip_buiten_het_werkgebied_tellen_niet(client):
    """Een vervangen of verworpen markering of relatie is geen bestaande bron (`NIET_ACTUEEL`): bij lezen `bestaat:
    false`, in de controle geen bron, en bij schrijven een 422. Een begrip van een ander werkgebied bestaat hier niet."""
    ids = await _annoteer()
    wg = (await _bron(client, await _wg_met_voorbeelden(client), bron_iri=ART))["werkgebied"]
    async with db.get_engine().begin() as conn:
        await conn.execute(insert(db.annotatie_v2_relaties).values(
            id=RELATIE, laag_id="laag", inhoud={"id": RELATIE, "type": "creeert", "lifecycle": "human_approved"}))
    stap = {"gebeurtenis": "verlenen van uitstel", "soort": "handeling", "rechtsfeit": {"markering_id": ids["ar"]},
            "rechtsgevolgen": [{"effect": "ontstaat", "rechtsbetrekking": {"tekst": "uitstel"},
                                "grondslag": {"relatie_id": RELATIE}}]}
    r = await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[stap])})
    assert r.status_code == 201, r.text
    s = r.json()
    assert (await _controle(client, wg))["onderbouwing"]["rechtsfeiten_zonder_bron"] == []

    await _zet_lifecycle(db.annotatie_v2_elementen, ids["ar"], "rejected")
    await _zet_lifecycle(db.annotatie_v2_relaties, RELATIE, "vervangen")
    st = (await client.get(_url(wg, s["id"]))).json()["inhoud"]["stappen"][0]
    assert st["rechtsfeit"]["markering_bestaat"] is False
    assert st["rechtsgevolgen"][0]["grondslag"]["bestaat"] is False
    assert [x["nr"] for x in (await _controle(client, wg))["onderbouwing"]["rechtsfeiten_zonder_bron"]] == ["S01.1"]
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1, "inhoud": _happy(wg, stappen=[stap])})
    assert r.status_code == 422, r.text
    assert sorted((x["soort"], x["id"]) for x in r.json()["detail"]["verwijzingen"]) == [
        ("markering", ids["ar"]), ("relatie", RELATIE)]

    ander = (await _bron(client, await _nieuw(client, "Ander werkgebied"), bron_iri=ART))["werkgebied"]
    vreemd = await _begrip(client, ander, "uitstel van betaling", ids["var"])
    zonder = {"gebeurtenis": "verlenen van uitstel", "soort": "handeling", "rechtsfeit": {"begrip_id": vreemd["id"]}}
    r = await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 1, "inhoud": _happy(wg, stappen=[zonder])})
    assert r.status_code == 422 and r.json()["detail"]["verwijzingen"] == [{"soort": "begrip", "id": vreemd["id"]}]


async def test_een_kring_van_varianten_kan_niet(client):
    """Review dec 2026, AW8: S02 variant van S03 en S03 van S02 is een kring die niet meer te wissen is (elk heeft een
    variant, 409). Bij schrijven een 422 `variant_van`; een gewone keten mag."""
    wg = await _wg_met_voorbeelden(client)
    happy = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    variant = {"naam": "Te laat", "variant_van": happy["id"], "stappen": [{"gebeurtenis": "verzoek om uitstel"}]}
    a = (await client.post(_url(wg), json={"inhoud": variant})).json()
    b = (await client.post(_url(wg), json={"inhoud": {**variant, "naam": "Bezwaar", "variant_van": a["id"]}})).json()
    assert b["variant_van_sid"] == "S02"
    r = await client.patch(_url(wg, a["id"]), json={"verwachte_revisie": 1, "inhoud": {**variant, "variant_van": b["id"]}})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "variant_van", r.text
    # Zonder kring kan alles weer weg.
    for x in (b, a, happy):
        assert (await client.delete(_url(wg, x["id"]), params={"verwachte_revisie": 1})).status_code == 200
