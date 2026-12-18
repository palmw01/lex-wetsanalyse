"""De kennisbank (ADR-019 plan fase 5, 5f): scope `platform` in het documentdomein (besluit F4, 3 dec 2026).

Spoor E op ADR-019: de beheerder uploadt, iedereen leest (E-D6); versie, datum, `geldig_tot` en soort als kolommen;
een nieuwe versie trekt de vorige in, en intrekken is niet wissen (E-D8). Geen bewaartermijn, een eigen limiet.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update

from test_documenten import (_ADMIN, A, B, C, MEMO, PDF, _bericht, _gesprek, _inhoud, audit_rijen, client,  # noqa: F401
                             klaar, maak_pdf, upload, zet_beleid)

BEHEER = {**_ADMIN, **A}
LEIDRAAD = maak_pdf(["Werkinstructie uitstel van betaling\nDe ontvanger verleent uitstel voor ten hoogste zes maanden.",
                     "Bijlage\nEen verzoek om kwijtschelding behandelt het team Inning."])
NIEUW = maak_pdf(["Werkinstructie uitstel van betaling, versie 2\nDe ontvanger verleent uitstel voor ten hoogste "
                  "twaalf maanden."])


async def stuk(client, inhoud: bytes = LEIDRAAD, *, status: int = 202, **params) -> dict:
    standaard = {"bestandsnaam": "werkinstructie.pdf", "versie": "2026-1", "datum": "2026-01-15", "soort": "handleiding"}
    r = await client.post("/v1/admin/kennisbank", params={**standaard, **params}, content=inhoud,
                          headers={**PDF, **BEHEER})
    assert r.status_code == status, r.text
    if status != 202:
        return r.json()
    return (await client.get(f"/v1/documenten/{r.json()['id']}", headers=B)).json()


# --- uploaden en lezen --------------------------------------------------------------------------------------------

async def test_de_beheerder_uploadt_en_iedereen_leest(client):
    doc = await stuk(client, geldig_tot="2026-12-31")
    assert doc["status"] == "klaar" and doc["scope"] == "platform" and doc["eigenaar"] == "@kennisbank"
    assert doc["verloopt_op"] is None
    assert doc["kennisbank"] == {"versie": "2026-1", "datum": "2026-01-15", "geldig_vanaf": None,
                                 "geldig_tot": "2026-12-31",
                                 "soort": "handleiding", "vervangt": None, "geupload_door": "gebruiker-a",
                                 "ingetrokken_op": None, "ingetrokken_door": None, "intrekreden": None,
                                 "voorstel_id": None, "eigenaar": None, "herbeoordelen_op": None}
    # Iedere gebruiker: de lijst, de metadata, de pagina's en het origineel.
    lijst = (await client.get("/v1/kennisbank", headers=C)).json()
    assert [d["id"] for d in lijst] == [doc["id"]]
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=C)).status_code == 200
    paginas = (await client.get(f"/v1/documenten/{doc['id']}/paginas", headers=C)).json()["paginas"]
    assert "zes maanden" in paginas[0]["tekst"]
    assert (await client.get(f"/v1/documenten/{doc['id']}/bestand", headers=C)).status_code == 200
    # Het staat niet in Mijn documenten, van niemand.
    assert (await client.get("/v1/documenten", headers=A)).json() == []
    geupload = next(a for a in await audit_rijen() if a["actie"] == "geupload")
    assert (geupload["actor"], geupload["rol"], geupload["eigenaar"]) == ("gebruiker-a", "beheerder", "@kennisbank")


async def test_zoeken_in_de_kennisbank(client):
    doc = await stuk(client)
    eigen = await klaar(client, maak_pdf(["Mijn eigen memo noemt ook uitstel van betaling."]), wie=C)
    treffers = (await client.get("/v1/documenten/zoek", params={"q": "uitstel", "kennisbank": "true"},
                                 headers=C)).json()["treffers"]
    assert {t["document_id"] for t in treffers} == {doc["id"]}
    assert treffers[0]["kennisbank"] == {"versie": "2026-1", "datum": "2026-01-15", "geldig_vanaf": None,
                                         "geldig_tot": None}
    # Zonder de vlag alleen de eigen documenten; op id ook een stuk uit de kennisbank.
    eigen_treffers = (await client.get("/v1/documenten/zoek", params={"q": "uitstel"}, headers=C)).json()["treffers"]
    assert {t["document_id"] for t in eigen_treffers} == {eigen["id"]}
    assert "kennisbank" not in eigen_treffers[0]
    op_id = (await client.get("/v1/documenten/zoek", params={"q": "kwijtschelding", "document": doc["id"]},
                              headers=C)).json()["treffers"]
    assert [t["vindplaats"] for t in op_id] == [f"doc:{doc['id']}:p2"]


async def test_alleen_de_beheerder_met_2fa_uploadt(client):
    params = {"bestandsnaam": "w.pdf", "versie": "1", "datum": "2026-01-01", "soort": "beleid"}
    zonder_token = await client.post("/v1/admin/kennisbank", params=params, content=LEIDRAAD, headers={**PDF, **A})
    assert zonder_token.status_code == 401
    zonder_2fa = await client.post("/v1/admin/kennisbank", params=params, content=LEIDRAAD,
                                   headers={**PDF, **_ADMIN, **B})
    assert zonder_2fa.status_code == 403


async def test_versie_datum_en_soort_zijn_verplicht_en_kloppen(client):
    for weg in ("versie", "datum", "soort"):
        params = {"bestandsnaam": "w.pdf", "versie": "1", "datum": "2026-01-01", "soort": "beleid"}
        del params[weg]
        r = await client.post("/v1/admin/kennisbank", params=params, content=LEIDRAAD, headers={**PDF, **BEHEER})
        assert r.status_code == 422, weg
    fout = await stuk(client, status=422, soort="memo")
    assert fout["detail"]
    voor = await stuk(client, status=422, geldig_tot="2025-12-31")
    assert "geldig_tot" in voor["detail"]["melding"]


async def test_een_gebruiker_wijzigt_of_verwijdert_een_stuk_niet(client):
    await _gesprek("g1", "gebruiker-c")
    doc = await stuk(client)
    for methode, pad in (("DELETE", f"/v1/documenten/{doc['id']}"),
                         ("DELETE", f"/v1/documenten/{doc['id']}/werkgebied")):
        r = await client.request(methode, pad, headers=A)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "kennisbank", pad
    # Koppelen aan een eigen gesprek mag wel: dan is het een bijlage van dat gesprek.
    r = await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g1", headers=C)
    assert r.status_code == 200 and r.json()["gesprekken"] == ["g1"]


# --- versies en intrekken -----------------------------------------------------------------------------------------

async def test_een_nieuwe_versie_trekt_de_vorige_in(client):
    oud = await stuk(client)
    nieuw = await stuk(client, NIEUW, versie="2026-2", datum="2026-06-01", vervangt=oud["id"])
    assert nieuw["status"] == "klaar" and nieuw["kennisbank"]["vervangt"] == oud["id"]
    vorige = (await client.get(f"/v1/documenten/{oud['id']}", headers=C)).json()
    assert vorige["status"] == "ingetrokken"
    assert vorige["kennisbank"]["intrekreden"] == "nieuwe versie"
    assert vorige["kennisbank"]["ingetrokken_door"] == "gebruiker-a"
    # De lijst voor iedereen noemt alleen wat geldt; het beheer ook de ingetrokken versie, met haar opvolger.
    assert [d["id"] for d in (await client.get("/v1/kennisbank", headers=C)).json()] == [nieuw["id"]]
    beheer = {d["id"]: d for d in (await client.get("/v1/admin/kennisbank", headers=_ADMIN)).json()}
    assert beheer[oud["id"]]["kennisbank"]["vervangen_door"] == nieuw["id"]
    assert beheer[nieuw["id"]]["kennisbank"]["vervangen_door"] is None
    # Lex zoekt alleen in wat geldt; een oud citaat blijft te openen.
    treffers = (await client.get("/v1/documenten/zoek", params={"q": "uitstel", "kennisbank": "true"},
                                 headers=C)).json()["treffers"]
    assert {t["document_id"] for t in treffers} == {nieuw["id"]}
    assert (await client.get(f"/v1/documenten/{oud['id']}/paginas", headers=C)).status_code == 200
    ingetrokken = next(a for a in await audit_rijen() if a["actie"] == "ingetrokken")
    assert ingetrokken["details"] == {"vervangen_door": nieuw["id"]}


async def test_vervangen_kan_alleen_een_geldend_stuk(client):
    assert (await stuk(client, status=404, vervangt="bestaat-niet"))["detail"]["melding"]
    oud = await stuk(client)
    await client.post(f"/v1/admin/kennisbank/{oud['id']}/intrekken", json={"reden": "verouderd"}, headers=BEHEER)
    fout = await stuk(client, NIEUW, status=409, vervangt=oud["id"])
    assert fout["detail"]["code"] == "niet_geldend"
    # Een eigen document is geen stuk uit de kennisbank.
    eigen = await klaar(client)
    assert (await stuk(client, NIEUW, status=404, vervangt=eigen["id"]))["detail"]


async def test_intrekken_bewaart_de_inhoud(client):
    await _gesprek("g1", "gebruiker-c")
    doc = await stuk(client)
    r = await client.post(f"/v1/admin/kennisbank/{doc['id']}/intrekken", json={"reden": "beleid vervallen"},
                          headers=BEHEER)
    assert r.status_code == 200 and r.json()["status"] == "ingetrokken"
    assert r.json()["kennisbank"]["intrekreden"] == "beleid vervallen"
    nog = await client.post(f"/v1/admin/kennisbank/{doc['id']}/intrekken", json={"reden": "nog eens"}, headers=BEHEER)
    assert nog.json()["kennisbank"]["intrekreden"] == "beleid vervallen"
    assert [a["actie"] for a in await audit_rijen()].count("ingetrokken") == 1
    assert (await client.get(f"/v1/documenten/{doc['id']}/paginas", headers=C)).status_code == 200
    # Niet meer te koppelen, niet in de lijst en niet in de zoekresultaten.
    koppel = await client.put(f"/v1/documenten/{doc['id']}/gesprekken/g1", headers=C)
    assert koppel.status_code == 409
    assert (await client.get("/v1/kennisbank", headers=C)).json() == []
    assert (await client.get("/v1/documenten/zoek", params={"q": "uitstel", "kennisbank": "true"},
                             headers=C)).json()["treffers"] == []
    # Hetzelfde bestand opnieuw uploaden geeft geen tweede stuk.
    assert (await stuk(client, status=409))["detail"]["code"] == "ingetrokken"


async def test_intrekken_kan_alleen_een_geldend_stuk(client):
    from app import db

    doc = await stuk(client)
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.documenten).where(db.documenten.c.id == doc["id"]).values(status="verwerken"))
    r = await client.post(f"/v1/admin/kennisbank/{doc['id']}/intrekken", json={"reden": "te vroeg"}, headers=BEHEER)
    assert r.status_code == 409
    eigen = await klaar(client)
    r = await client.post(f"/v1/admin/kennisbank/{eigen['id']}/intrekken", json={"reden": "geen stuk"}, headers=BEHEER)
    assert r.status_code == 404


# --- wijzigen -----------------------------------------------------------------------------------------------------

async def test_de_beheerder_wijzigt_versie_datum_en_geldigheid(client):
    doc = await stuk(client, geldig_tot="2026-12-31")
    r = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={
        "titel": "Werkinstructie uitstel", "versie": "2026-1a", "soort": "beleid", "datum": "2026-01-15"})
    assert r.status_code == 200, r.text
    assert r.json()["titel"] == "Werkinstructie uitstel"
    assert r.json()["kennisbank"]["versie"] == "2026-1a" and r.json()["kennisbank"]["soort"] == "beleid"
    gewijzigd = [a for a in await audit_rijen() if a["actie"] == "gewijzigd"][-1]
    # Alleen wat veranderde: de datum was al zo.
    assert gewijzigd["details"]["nieuw"] == {"titel": "Werkinstructie uitstel", "versie": "2026-1a", "soort": "beleid"}
    assert gewijzigd["details"]["oud"]["versie"] == "2026-1"
    wis = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={"wis_geldig_tot": True})
    assert wis.json()["kennisbank"]["geldig_tot"] is None
    voor = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={"geldig_tot": "2025-01-01"})
    assert voor.status_code == 422
    onbekend = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={"scope": "c"})
    assert onbekend.status_code == 422
    # Zonder verandering geen auditregel.
    aantal = len(await audit_rijen())
    await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={"versie": "2026-1a"})
    assert len(await audit_rijen()) == aantal


# --- het begin van de gelding en de peildatum (ADR-020 §7, F6) ----------------------------------------------------

async def test_de_beoordelaar_vult_geldig_vanaf_in(client):
    """R3: `geldig_vanaf` vult de beoordelaar in bij opname; leeg is onbekend, en `datum` is geen terugval."""
    zonder = await stuk(client)
    assert zonder["kennisbank"]["geldig_vanaf"] is None
    met = await stuk(client, NIEUW, geldig_vanaf="2026-02-01", geldig_tot="2026-12-31")
    assert met["kennisbank"]["geldig_vanaf"] == "2026-02-01"
    # Een einde vóór het begin weigert de upload en de wijziging.
    fout = await stuk(client, maak_pdf(["Een derde stuk over uitstel."]), status=422, geldig_vanaf="2026-12-01",
                      geldig_tot="2026-06-30")
    assert "geldig_vanaf" in fout["detail"]["melding"]
    r = await client.patch(f"/v1/admin/kennisbank/{met['id']}", headers=BEHEER, json={"geldig_vanaf": "2027-01-01"})
    assert r.status_code == 422
    r = await client.patch(f"/v1/admin/kennisbank/{zonder['id']}", headers=BEHEER, json={"geldig_vanaf": "2026-01-20"})
    assert r.status_code == 200 and r.json()["kennisbank"]["geldig_vanaf"] == "2026-01-20"
    gewijzigd = [a for a in await audit_rijen() if a["actie"] == "gewijzigd"][-1]
    assert gewijzigd["details"]["nieuw"] == {"geldig_vanaf": "2026-01-20"}
    wis = await client.patch(f"/v1/admin/kennisbank/{zonder['id']}", headers=BEHEER, json={"wis_geldig_vanaf": True})
    assert wis.json()["kennisbank"]["geldig_vanaf"] is None


async def test_met_een_peildatum_vindt_zoeken_de_versie_die_toen_gold(client):
    oud = await stuk(client, geldig_vanaf="2026-01-15")
    nieuw = await stuk(client, NIEUW, versie="2026-2", datum="2026-06-01", geldig_vanaf="2026-06-01",
                       vervangt=oud["id"])

    async def zoek(**extra) -> dict:
        r = await client.get("/v1/documenten/zoek", params={"q": "uitstel", "kennisbank": "true", **extra}, headers=C)
        assert r.status_code == 200, r.text
        return r.json()

    # Zonder peildatum: alleen wat nu geldt, zonder label.
    zonder = await zoek()
    assert {t["document_id"] for t in zonder["treffers"]} == {nieuw["id"]} and "peildatum" not in zonder
    assert "op_peildatum" not in zonder["treffers"][0]["kennisbank"]
    # Op een peildatum vóór de intrekking: de oude versie gold toen, de nieuwe nog niet (en komt terug met dat label).
    toen = await zoek(peildatum="2026-03-01")
    assert toen["peildatum"] == "2026-03-01"
    per = {t["document_id"]: t["kennisbank"] for t in toen["treffers"]}
    assert per[oud["id"]]["op_peildatum"] == "ja" and per[oud["id"]]["ingetrokken_op"]
    assert per[nieuw["id"]]["op_peildatum"] == "nee"
    # Een peildatum ná de intrekking: de oude versie gold toen niet meer en blijft weg.
    later = await zoek(peildatum="2099-01-01")
    assert {t["document_id"] for t in later["treffers"]} == {nieuw["id"]}
    assert later["treffers"][0]["kennisbank"]["op_peildatum"] == "ja"
    # De lijst van de kennisbank volgt dezelfde regel.
    lijst = {d["id"]: d["kennisbank"] for d in (await client.get("/v1/kennisbank", params={"peildatum": "2026-03-01"},
                                                                 headers=C)).json()}
    assert lijst[oud["id"]]["op_peildatum"] == "ja" and lijst[nieuw["id"]]["op_peildatum"] == "nee"
    assert [d["id"] for d in (await client.get("/v1/kennisbank", params={"peildatum": "2099-01-01"},
                                               headers=C)).json()] == [nieuw["id"]]
    assert (await client.get("/v1/kennisbank", params={"peildatum": "geen-datum"}, headers=C)).status_code == 422


async def test_een_peildatum_bij_de_eigen_documenten_doet_niets(client):
    eigen = await klaar(client, maak_pdf(["Mijn eigen memo noemt ook uitstel van betaling."]), wie=C)
    r = (await client.get("/v1/documenten/zoek", params={"q": "uitstel", "peildatum": "2026-03-01"}, headers=C)).json()
    assert {t["document_id"] for t in r["treffers"]} == {eigen["id"]} and "peildatum" not in r


def test_toen_geldig_leest_begin_einde_en_intrekking():
    from datetime import datetime, timezone

    from app.documenten_store import met_peildatum, toen_geldig

    rij = {"ingetrokken_op": datetime(2026, 6, 1, 10, tzinfo=timezone.utc), "geldig_vanaf": "", "geldig_tot": ""}
    assert toen_geldig(rij, "2026-05-31") and not toen_geldig(rij, "2026-06-01")
    assert not toen_geldig({**rij, "geldig_vanaf": "2026-05-01"}, "2026-04-30")
    assert not toen_geldig({**rij, "geldig_tot": "2026-04-30"}, "2026-05-01")
    assert not toen_geldig({**rij, "ingetrokken_op": None}, "2026-05-01")
    assert toen_geldig({**rij, "ingetrokken_op": datetime(2026, 6, 1, 10)}, "2026-05-31")  # SQLite: zonder zone
    assert met_peildatum({"id": "x"}, "2026-01-01") == {"id": "x"}
    assert met_peildatum({"kennisbank": {"geldig_vanaf": None}}, "2026-01-01")["kennisbank"]["op_peildatum"] == "onbekend"


async def test_een_verwijderd_stuk_wijzig_je_niet(client):
    doc = await stuk(client)
    await client.delete(f"/v1/admin/documenten/{doc['id']}", params={"reden": "vergissing"}, headers=BEHEER)
    r = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={"versie": "x"})
    assert r.status_code == 409
    assert (await client.get("/v1/admin/kennisbank", headers=_ADMIN)).json() == []


# --- bewaren, limieten en verwijderen ------------------------------------------------------------------------------

async def test_een_stuk_verloopt_niet(client):
    from app import db
    from app import documenten_store as store

    doc = await stuk(client)
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.documenten).where(db.documenten.c.id == doc["id"])
                           .values(verloopt_op=db.utcnow() - timedelta(days=1)))
    assert (await store.ruim_op())["verlopen"] == []
    # Lezen schuift ook niets op.
    await client.get(f"/v1/documenten/{doc['id']}/paginas", headers=C)
    async with db.get_engine().connect() as conn:
        verloopt = (await conn.execute(select(db.documenten.c.verloopt_op).where(
            db.documenten.c.id == doc["id"]))).scalar()
    assert db.aware(verloopt) < db.utcnow()


async def test_de_kennisbank_heeft_een_eigen_limiet(client):
    await zet_beleid(client, max_kennisbank=1)
    eerste = await stuk(client)
    dubbel = await client.post("/v1/admin/kennisbank", params={
        "bestandsnaam": "w.pdf", "versie": "x", "datum": "2026-01-01", "soort": "beleid"},
        content=LEIDRAAD, headers={**PDF, **BEHEER})
    assert dubbel.status_code == 200 and dubbel.json()["id"] == eerste["id"]
    vol = await stuk(client, NIEUW, status=409)
    assert vol["detail"]["code"] == "limiet_aantal" and "kennisbank" in vol["detail"]["melding"]
    # Een gebruiker houdt zijn eigen limiet.
    assert (await upload(client)).status_code == 202
    await zet_beleid(client, max_kennisbank=10, max_mb_kennisbank=1)
    groot = maak_pdf(["x" * 80] * 1)
    from app import documenten_store as store

    regels = store._limietfout({**store.BELEID, "max_mb_kennisbank": 1}, 1, 1024 * 1024, len(groot),
                               store.Kennisstuk(door="a"))
    assert regels is not None and regels[1] == "limiet_omvang"


async def test_verwijderen_schoont_de_gesprekken_die_het_noemen(client):
    from app import documenten_store

    await _gesprek("g1", "gebruiker-c")
    await _gesprek("g2", "gebruiker-b")
    doc = await stuk(client)
    d = doc["id"]
    noemt = await _bericht("g1", "assistant", {"tekst": f"De werkinstructie zegt (doc:{d}:p1):\n\n\"Geheime zin.\"",
                                               "bronnen": [{"brontype": "document", "uri": f"doc:{d}:p1"}]})
    ander = await _bericht("g2", "assistant", {"tekst": "Artikel 25 regelt het uitstel."})
    r = await client.delete(f"/v1/admin/documenten/{d}", params={"reden": "vergissing"}, headers=BEHEER)
    assert r.status_code == 200 and r.json()["status"] == "verwijderd"
    assert "Geheime zin" not in (await _inhoud(noemt))["tekst"]
    assert (await _inhoud(ander))["tekst"] == "Artikel 25 regelt het uitstel."
    assert [o["gesprek_id"] for o in await documenten_store.open_opschoning()] == ["g1"]


async def test_de_vlag_uit_geeft_404(monkeypatch):
    from conftest import api_client

    async with api_client(monkeypatch, env={"WETSANALYSE_AUTH_REQUIRED": "0",
                                            "WETSANALYSE_ADMIN_TOKENS": "adm:admin-token"},
                          gebruikers=("gebruiker-a", "gebruiker-b"), met_2fa=("gebruiker-a",)) as ac:
        assert (await ac.get("/v1/kennisbank", headers=B)).status_code == 404
        assert (await ac.get("/v1/admin/kennisbank", headers=_ADMIN)).status_code == 404
        r = await ac.post("/v1/admin/kennisbank/x/intrekken", json={"reden": "abc"}, headers=BEHEER)
        assert r.status_code == 404


# --- Actueel houden (plan contenttoets-bronnen, T5, P7) ------------------------------------------------------------

async def test_een_stuk_zonder_einddatum_wordt_over_een_jaar_herbeoordeeld(client):
    from datetime import date, timedelta
    doc = await stuk(client, eigenaar="Kennisgroep Invordering")
    over_een_jaar = (date.today() + timedelta(days=365)).isoformat()
    assert doc["kennisbank"]["herbeoordelen_op"] in (over_een_jaar, (date.today() + timedelta(days=364)).isoformat())
    assert doc["kennisbank"]["eigenaar"] == "Kennisgroep Invordering"
    # Een einddatum erbij: geen herbeoordeling meer nodig; eraf: weer een jaar.
    r = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", json={"geldig_tot": "2027-06-30"}, headers=BEHEER)
    assert r.json()["kennisbank"]["herbeoordelen_op"] is None
    r = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", json={"wis_geldig_tot": True, "eigenaar": "MT"}, headers=BEHEER)
    assert r.json()["kennisbank"]["herbeoordelen_op"] and r.json()["kennisbank"]["eigenaar"] == "MT"
    # De beheerder kiest zelf een datum.
    r = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", json={"herbeoordelen_op": "2026-01-01"}, headers=BEHEER)
    assert r.json()["kennisbank"]["herbeoordelen_op"] == "2026-01-01"


async def test_herbeoordeeld_zet_de_volgende_datum_en_staat_in_de_audit(client):
    doc = await stuk(client)
    await client.patch(f"/v1/admin/kennisbank/{doc['id']}", json={"herbeoordelen_op": "2026-01-01"}, headers=BEHEER)
    r = await client.post(f"/v1/admin/kennisbank/{doc['id']}/herbeoordeeld", headers=BEHEER)
    assert r.status_code == 200, r.text
    assert r.json()["kennisbank"]["herbeoordelen_op"] > "2026-01-01"
    regel = next(a for a in await audit_rijen() if a["actie"] == "herbeoordeeld")
    assert regel["actor"] == "gebruiker-a"
    # Zonder 2FA niet; een ingetrokken stuk niet.
    assert (await client.post(f"/v1/admin/kennisbank/{doc['id']}/herbeoordeeld", headers={**_ADMIN, **B})).status_code == 403
    await client.post(f"/v1/admin/kennisbank/{doc['id']}/intrekken", json={"reden": "ingetrokken beleid"}, headers=BEHEER)
    assert (await client.post(f"/v1/admin/kennisbank/{doc['id']}/herbeoordeeld", headers=BEHEER)).status_code == 409


# --- codereview dec 2026 (AD7, AD10, AD14) --------------------------------------------------------------------------

async def test_twee_nieuwe_versies_van_hetzelfde_stuk_gelden_niet_allebei(client, monkeypatch):
    """AD7: `_toets_vorige` zonder slot liet twee uploads met dezelfde `vervangt` door, en dan golden ze allebei."""
    from app import documenten_store as store

    oud = await stuk(client)

    async def later(*_a, **_k):
        return None

    echt = store.verwerk
    monkeypatch.setattr(store, "verwerk", later)
    v2 = await stuk(client, NIEUW, versie="2026-2", vervangt=oud["id"])
    assert v2["status"] == "ontvangen"
    fout = await stuk(client, maak_pdf(["Werkinstructie uitstel, nog een versie."]), status=409, versie="2026-3",
                      vervangt=oud["id"])
    assert (fout["detail"]["code"], fout["detail"]["document_id"]) == ("al_vervangen", v2["id"])
    # Is de vorige intussen ingetrokken, dan weigert de verwerking de nieuwe versie: anders gold ze ernaast.
    await client.post(f"/v1/admin/kennisbank/{oud['id']}/intrekken", json={"reden": "weg"}, headers=BEHEER)
    await echt(v2["id"])
    na = (await client.get(f"/v1/documenten/{v2['id']}", headers=C)).json()
    assert na["status"] == "geweigerd" and "geldt intussen niet meer" in na["weigerreden"]


async def test_een_nieuwe_titel_komt_in_de_fulltext(client, monkeypatch):
    """AD10: de titel staat in de index van elke chunk; na het wijzigen ervan wordt die opnieuw gevuld."""
    from app import documenten_store as store

    doc = await stuk(client)
    gevuld = []
    echt = store._vul_fulltext

    async def spion(conn, document_id):
        gevuld.append(document_id)
        await echt(conn, document_id)

    monkeypatch.setattr(store, "_vul_fulltext", spion)
    await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={"versie": "2026-1b"})
    assert gevuld == []
    r = await client.patch(f"/v1/admin/kennisbank/{doc['id']}", headers=BEHEER, json={"titel": "Kwijtschelding"})
    assert r.status_code == 200 and gevuld == [doc["id"]]


async def test_een_geweigerd_stuk_staat_alleen_in_de_lijst_van_de_beheerder(client):
    """AD14: de lijst voor iedereen noemt alleen wat geldt of nog verwerkt wordt."""
    geweigerd = await stuk(client, maak_pdf(["", "", "Een pagina met tekst."]))
    assert geweigerd["status"] == "geweigerd"
    geldt = await stuk(client)
    assert [d["id"] for d in (await client.get("/v1/kennisbank", headers=C)).json()] == [geldt["id"]]
    beheer = {d["id"]: d["status"] for d in (await client.get("/v1/admin/kennisbank", headers=_ADMIN)).json()}
    assert beheer == {geldt["id"]: "klaar", geweigerd["id"]: "geweigerd"}
