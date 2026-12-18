"""Kennisvoorstellen (plan contenttoets-bronnen, T1): behouden op beleid bij *niet in de bron*, met een gepubliceerde
regeling als bron; een beheerder met 2FA beslist, nooit de indiener (P4); het voorstel bewaart alleen het citaat."""
from __future__ import annotations

import pytest

from conftest import api_client

_ADMIN = {"Authorization": "Bearer admin-token"}
A, B, C, D = ({"X-User-Id": f"gebruiker-{x}"} for x in "abcd")

_VP = {"iri": "urn:bwb:BWBR0024096:x", "label": "Artikel 25.3a.1", "jci": "", "regeling": "Leidraad Invordering 2008"}
CONTENT = "Uw schuld is niet hoger dan € 90.000. U betaalt in 12 maanden. Mijn naam is Jan Jansen."
TOETS = {
    "soort": "contenttoets", "door": "lex", "content": CONTENT, "peildatum": "2026-12-01",
    "getoetst_tegen": ["Leidraad Invordering 2008"], "voor_redacteur": [], "niet_getoetst": [], "ontbreekt": [],
    "bevindingen": [
        {"nr": 1, "citaat": "niet hoger dan € 90.000", "begin": 12, "eind": 36, "oordeel": "niet_in_de_bron",
         "criterium": "", "bronnen": [], "toelichting": "Gezocht in de Leidraad.", "twijfel": "",
         "voorstel": "Waar komt € 90.000 vandaan?"},
        {"nr": 2, "citaat": "in 12 maanden", "begin": 47, "eind": 60, "oordeel": "juist", "criterium": "",
         "bronnen": [{"tekst": "twaalf maanden", "vindplaats": _VP}], "toelichting": "", "twijfel": "", "voorstel": ""},
    ],
}
LEIDRAAD = {"soort": "regeling", "url": "https://wetten.overheid.nl/BWBR0024096/2026-01-01",
            "citeertitel": "Leidraad Invordering 2008"}


@pytest.fixture
async def client(monkeypatch):
    async with api_client(monkeypatch, env={"WETSANALYSE_AUTH_REQUIRED": "0", "DOCUMENTEN": "true",
                                            "WETSANALYSE_ADMIN_TOKENS": "adm:admin-token"}, reconcile=True,
                          gebruikers=("gebruiker-a", "gebruiker-b", "gebruiker-c", "gebruiker-d"),
                          met_2fa=("gebruiker-a", "gebruiker-d"), beheerders=("gebruiker-d",)) as ac:
        yield ac


async def toets(client, wie=B, run_id="r1") -> str:
    g = (await client.post("/v1/gesprekken", headers=wie, json={"titel": "t"})).json()["id"]
    antwoord = {"sjabloon": "contenttoets", "versie": 1, "doelen": [], "blokken": [TOETS]}
    r = await client.post(f"/v1/gesprekken/{g}/berichten", headers=wie,
                          json={"rol": "assistant", "tekst": "Het rapport.", "run_id": run_id, "antwoord": antwoord})
    assert r.status_code == 201, r.text
    return g


async def dien_in(client, g, wie=B, nr=1, bron=None, status=201, run_id="r1", **extra):
    body = {"herkomst": {"gesprek_id": g, "run_id": run_id, "nr": nr}, "bron": bron or LEIDRAAD,
            "toelichting": "Leidraad art. 25.5 noemt de grens.", "vrijgave": True, **extra}
    r = await client.post("/v1/kennisvoorstellen", json=body, headers=wie)
    assert r.status_code == status, r.text
    return r.json()


async def besluit(client, vid, wie=A, status=200, **body):
    r = await client.post(f"/v1/admin/kennisvoorstellen/{vid}/besluit", json=body, headers={**_ADMIN, **wie})
    assert r.status_code == status, r.text
    return r.json()


async def test_behouden_maakt_een_voorstel_en_een_toetsbesluit(client):
    g = await toets(client)
    v = await dien_in(client, g)
    assert (v["status"], v["bronsoort"], v["titel"]) == ("ingediend", "regeling", "Leidraad Invordering 2008 (BWBR0024096)")
    assert v["gegevens"]["bwb_id"] == "BWBR0024096"
    [h] = v["herkomst"]
    assert (h["citaat"], h["oordeel"], h["peildatum"], h["nr"]) == ("niet hoger dan € 90.000", "niet_in_de_bron",
                                                                    "2026-12-01", 1)
    [b] = (await client.get(f"/v1/gesprekken/{g}/runs/r1/toetsbesluiten", headers=B)).json()
    assert (b["oordeel"], b["voorstel_id"], b["door"]) == ("behouden", v["id"], "gebruiker-b")
    # In de lijst van de toets en in Mijn voorstellen.
    assert [x["id"] for x in (await client.get("/v1/kennisvoorstellen", params={"gesprek_id": g, "run_id": "r1"},
                                               headers=B)).json()] == [v["id"]]
    assert (await client.get("/v1/kennisvoorstellen", headers=C)).json() == []


async def test_het_voorstel_bewaart_alleen_het_citaat(client):
    g = await toets(client)
    v = await dien_in(client, g)
    beheer = (await client.get("/v1/admin/kennisvoorstellen", headers=_ADMIN)).json()
    tekst = str(beheer)
    assert "niet hoger dan € 90.000" in tekst
    assert "Jan Jansen" not in tekst and CONTENT not in tekst
    [a] = (await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/audit", headers=_ADMIN)).json()
    assert (a["actie"], a["details"]["vrijgave"]) == ("ingediend", True)


async def test_alleen_bij_niet_in_de_bron_en_in_een_eigen_gesprek(client):
    g = await toets(client)
    fout = await dien_in(client, g, nr=2, status=422)
    assert fout["detail"]["fout"] == "niet_in_de_bron_alleen"
    assert (await dien_in(client, g, wie=C, status=404))["detail"]["fout"] == "geen_contenttoets"
    assert (await dien_in(client, g, nr=9, status=422))["detail"]["fout"] == "onbekende_bevinding"
    # Zonder vrijgave of zonder bron geen voorstel.
    assert (await dien_in(client, g, vrijgave=False, status=422))
    assert (await dien_in(client, g, bron={"soort": "regeling"}, status=422))
    assert (await dien_in(client, g, bron={"soort": "regeling", "bwb_id": "1234"}, status=422))


def test_de_agent_stelt_niets_voor():
    from app import agent_toegang

    for methode, pad in (("POST", "/kennisvoorstellen"), ("GET", "/kennisvoorstellen"),
                         ("POST", "/kennisvoorstellen/{a}/terugtrekken")):
        assert not agent_toegang.mag(agent_toegang.AGENT_CLIENT, methode, pad)


async def test_dezelfde_regeling_wordt_een_voorstel_met_meer_herkomst(client):
    g1 = await toets(client)
    g2 = await toets(client, wie=C, run_id="r2")
    v1 = await dien_in(client, g1)
    v2 = await dien_in(client, g2, wie=C, run_id="r2", bron={"soort": "regeling", "bwb_id": "bwbr0024096"})
    assert v1["id"] == v2["id"] and v2["aantal_toetsen"] == 2
    # Elk ziet alleen zijn eigen herkomst; de beheerder alles.
    assert [h["door"] for h in v2["herkomst"]] == ["gebruiker-c"]
    [beheer] = (await client.get("/v1/admin/kennisvoorstellen", headers=_ADMIN)).json()
    assert beheer["indieners"] == ["gebruiker-b", "gebruiker-c"] and len(beheer["herkomst"]) == 2
    # Een tweede keer dezelfde bevinding: 409.
    assert (await dien_in(client, g1, status=409))["detail"]["fout"] == "al_voorgesteld"


async def test_een_citeertitel_zonder_bwb_id_is_een_eigen_sleutel(client):
    g = await toets(client)
    v = await dien_in(client, g, bron={"soort": "regeling", "citeertitel": "Uitvoeringsbesluit X"})
    assert (v["titel"], v["gegevens"]["bwb_id"]) == ("Uitvoeringsbesluit X", "")


async def test_vier_ogen_en_opnemen_in_de_graaf(client):
    g = await toets(client, wie=A)
    v = await dien_in(client, g, wie=A)
    # De indiener is beheerder, maar beslist niet zelf.
    assert (await besluit(client, v["id"], wie=A, besluit="in_behandeling", status=403))["detail"]["fout"] == "vier_ogen"
    # Zonder 2FA nooit; zonder link niet opgenomen.
    r = await client.post(f"/v1/admin/kennisvoorstellen/{v['id']}/besluit", json={"besluit": "in_behandeling"},
                          headers={**_ADMIN, **B})
    assert r.status_code == 403
    assert (await besluit(client, v["id"], wie=D, besluit="opgenomen", status=422))["detail"]["fout"] == "link"
    assert (await besluit(client, v["id"], wie=D, besluit="in_behandeling"))["status"] == "in_behandeling"
    klaar = await besluit(client, v["id"], wie=D, besluit="opgenomen", link="https://github.com/x/y/pull/1")
    assert klaar["status"] == "opgenomen"
    assert (klaar["besluit"]["waar"], klaar["besluit"]["link"], klaar["besluit"]["door"]) == (
        "graaf", "https://github.com/x/y/pull/1", "gebruiker-d")
    assert (await besluit(client, v["id"], wie=D, besluit="afgewezen", reden="toch niet", status=409))
    # Het toetsbesluit mag nu weer anders.
    r = await client.put(f"/v1/gesprekken/{g}/runs/r1/toetsbesluiten/1", headers=A, json={"oordeel": "oneens"})
    assert r.status_code == 200, r.text
    acties = [a["actie"] for a in (await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/audit", headers=_ADMIN)).json()]
    assert acties == ["ingediend", "in_behandeling", "opgenomen"]


async def test_afwijzen_mag_zonder_reden(client):
    """De reden is optioneel (besluit gebruiker 10 dec 2026)."""
    v = await dien_in(client, await toets(client))
    af = await besluit(client, v["id"], besluit="afgewezen")
    assert af["status"] == "afgewezen" and af["besluit"]["reden"] == ""


async def test_afwijzen_bewaart_de_reden(client):
    g = await toets(client)
    v = await dien_in(client, g)
    af = await besluit(client, v["id"], besluit="afgewezen", reden="Dit is geen vastgesteld beleid.")
    assert af["status"] == "afgewezen" and af["besluit"]["reden"] == "Dit is geen vastgesteld beleid."
    mijn = (await client.get("/v1/kennisvoorstellen", headers=B)).json()
    assert mijn[0]["besluit"]["reden"] == "Dit is geen vastgesteld beleid."
    # Een nieuw voorstel voor dezelfde regeling is weer een eigen voorstel.
    g2 = await toets(client, run_id="r9")
    assert (await dien_in(client, g2, run_id="r9"))["id"] != v["id"]


async def test_het_toetsbesluit_behouden_gaat_alleen_via_een_voorstel(client):
    g = await toets(client)
    r = await client.put(f"/v1/gesprekken/{g}/runs/r1/toetsbesluiten/1", headers=B, json={"oordeel": "behouden"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "via_voorstel"
    await dien_in(client, g)
    r = await client.put(f"/v1/gesprekken/{g}/runs/r1/toetsbesluiten/1", headers=B, json={"oordeel": "eens"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "behouden_op_beleid"


async def test_terugtrekken_wist_het_toetsbesluit(client):
    g1 = await toets(client)
    g2 = await toets(client, wie=C, run_id="r2")
    v = await dien_in(client, g1)
    await dien_in(client, g2, wie=C, run_id="r2")
    assert (await client.post(f"/v1/kennisvoorstellen/{v['id']}/terugtrekken", headers=A)).status_code == 404
    na = (await client.post(f"/v1/kennisvoorstellen/{v['id']}/terugtrekken", headers=B)).json()
    assert na["status"] == "ingediend" and na["aantal_toetsen"] == 1 and na["herkomst"] == []
    assert (await client.get(f"/v1/gesprekken/{g1}/runs/r1/toetsbesluiten", headers=B)).json() == []
    laatste = (await client.post(f"/v1/kennisvoorstellen/{v['id']}/terugtrekken", headers=C)).json()
    assert laatste["status"] == "teruggetrokken"
    # Een besloten voorstel trek je niet meer terug.
    g3 = await toets(client, run_id="r3")
    v3 = await dien_in(client, g3, run_id="r3")
    await besluit(client, v3["id"], besluit="afgewezen", reden="geen beleid")
    r = await client.post(f"/v1/kennisvoorstellen/{v3['id']}/terugtrekken", headers=B)
    assert r.status_code == 409


async def test_onbekend_voorstel_en_filter_op_status(client):
    assert (await client.get("/v1/admin/kennisvoorstellen/x/audit", headers=_ADMIN)).status_code == 404
    g = await toets(client)
    v = await dien_in(client, g)
    assert [x["id"] for x in (await client.get("/v1/admin/kennisvoorstellen", params={"status": "ingediend"},
                                               headers=_ADMIN)).json()] == [v["id"]]
    assert (await client.get("/v1/admin/kennisvoorstellen", params={"status": "afgewezen"}, headers=_ADMIN)).json() == []


async def test_zonder_de_vlag_bestaat_het_niet(monkeypatch):
    async with api_client(monkeypatch, env={"WETSANALYSE_AUTH_REQUIRED": "0"}, gebruikers=("gebruiker-b",)) as ac:
        assert (await ac.get("/v1/kennisvoorstellen", headers=B)).status_code == 404


# --- T2: een document als bron ------------------------------------------------------------------------------------

def _doc_bron(document_id, **over):
    return {"soort": "document", "document_id": document_id, "pagina": 1, "passage": "uitstel van betaling",
            "titel": "Werkinstructie uitstel", "kennissoort": "beleid", "versie": "3", "datum": "2026-03-12",
            "vaststeller": "MT Invordering", **over}


async def _klaar_doc(client, wie=B, inhoud=None):
    from test_documenten import MEMO, klaar
    return await klaar(client, inhoud or MEMO, wie=wie)


async def test_een_eigen_document_wordt_een_voorstel_voor_de_kennisbank(client):
    doc = await _klaar_doc(client)
    g = await toets(client)
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    assert (v["bronsoort"], v["titel"], v["status"]) == ("document", "Werkinstructie uitstel", "ingediend")
    assert v["gegevens"]["kennis"] == {"soort": "beleid", "versie": "3", "datum": "2026-03-12", "geldig_tot": "",
                                       "vaststeller": "MT Invordering"}
    assert len(v["gegevens"]["sha256"]) == 64
    assert v["herkomst"][0]["passage"] == {"pagina": 1, "tekst": "uitstel van betaling"}
    # Hetzelfde bestand van een ander wordt hetzelfde voorstel.
    doc_c = await _klaar_doc(client, wie=C)
    g2 = await toets(client, wie=C, run_id="r2")
    v2 = await dien_in(client, g2, wie=C, run_id="r2", bron=_doc_bron(doc_c["id"], titel=""))
    assert v2["id"] == v["id"] and v2["aantal_toetsen"] == 2


async def test_het_document_moet_leesbaar_klaar_en_niet_al_in_de_kennisbank_zijn(client):
    doc = await _klaar_doc(client)
    g = await toets(client, wie=C)
    # Een privédocument van een ander bestaat voor C niet.
    assert (await dien_in(client, g, wie=C, bron=_doc_bron(doc["id"]), status=404))
    g2 = await toets(client, run_id="r2")
    assert (await dien_in(client, g2, run_id="r2", bron=_doc_bron(doc["id"], pagina=9), status=422))["detail"]["fout"] == "pagina"
    assert (await dien_in(client, g2, run_id="r2", bron=_doc_bron(doc["id"], geldig_tot="2020-01-01"), status=422))
    assert (await dien_in(client, g2, run_id="r2", bron=_doc_bron(doc["id"], vaststeller=""), status=422))
    from test_kennisbank import stuk
    kb = await stuk(client)
    fout = await dien_in(client, g2, run_id="r2", bron=_doc_bron(kb["id"]), status=409)
    assert fout["detail"]["fout"] == "al_in_kennisbank"
    from app import db
    async with db.get_engine().begin() as conn:
        await conn.execute(db.documenten.update().where(db.documenten.c.id == doc["id"]).values(status="verwerken"))
    assert (await dien_in(client, g2, run_id="r2", bron=_doc_bron(doc["id"]), status=409))["detail"]["fout"] == "niet_klaar"


async def test_de_beheerder_leest_het_document_pas_na_de_vrijgave(client):
    doc = await _klaar_doc(client)
    # Zonder voorstel: een privédocument van een ander leest de beheerder niet (K9).
    assert (await client.get(f"/v1/documenten/{doc['id']}/paginas", headers=A)).status_code == 404
    g = await toets(client)
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    r = await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/paginas", params={"van": 1, "tot": 2},
                         headers={**_ADMIN, **A})
    assert r.status_code == 200, r.text
    assert "uitstel van betaling" in r.json()["paginas"][0]["tekst"]
    b = await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/bestand", headers={**_ADMIN, **A})
    assert b.status_code == 200 and b.headers["content-disposition"].startswith("attachment")
    # Zonder 2FA niet; de eerste lezing staat één keer in de audit.
    assert (await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/paginas", headers={**_ADMIN, **B})).status_code == 403
    acties = [a["actie"] for a in (await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/audit", headers=_ADMIN)).json()]
    assert acties == ["ingediend", "document-gelezen"]
    # Een regeling heeft geen document; na terugtrekken is het weer dicht.
    g2 = await toets(client, run_id="r2")
    vr = await dien_in(client, g2, run_id="r2")
    assert (await client.get(f"/v1/admin/kennisvoorstellen/{vr['id']}/paginas", headers={**_ADMIN, **A})).status_code == 404
    await client.post(f"/v1/kennisvoorstellen/{v['id']}/terugtrekken", headers=B)
    assert (await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/paginas", headers={**_ADMIN, **A})).status_code == 404


async def test_een_verwijderd_document_is_niet_meer_te_lezen(client):
    doc = await _klaar_doc(client)
    g = await toets(client)
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    from app import db
    async with db.get_engine().begin() as conn:
        await conn.execute(db.documenten.delete().where(db.documenten.c.id == doc["id"]))
    r = await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/paginas", headers={**_ADMIN, **A})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "document_weg"


# --- T3: beoordelen en opnemen -------------------------------------------------------------------------------------

async def _kennisbank(client) -> list[dict]:
    return (await client.get("/v1/admin/kennisbank", headers=_ADMIN)).json()


async def test_opnemen_maakt_een_kopie_in_de_kennisbank_met_een_verwijzing(client):
    doc = await _klaar_doc(client)
    g = await toets(client)
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    # Vier ogen: de indiener niet, ook niet als beheerder; een ander wel.
    klaar = await besluit(client, v["id"], wie=A, besluit="opgenomen", reden="Vastgesteld beleid.")
    assert klaar["status"] == "opgenomen" and klaar["besluit"]["waar"] == "kennisbank"
    kb_id = klaar["besluit"]["kennisbank_id"]
    [stuk] = await _kennisbank(client)
    assert stuk["id"] == kb_id and stuk["id"] != doc["id"]
    assert (stuk["eigenaar"], stuk["status"], stuk["titel"]) == ("@kennisbank", "klaar", "Werkinstructie uitstel")
    assert stuk["kennisbank"]["voorstel_id"] == v["id"]
    assert (stuk["kennisbank"]["versie"], stuk["kennisbank"]["datum"], stuk["kennisbank"]["soort"]) == ("3", "2026-03-12", "beleid")
    # De vaststeller is de eigenaar in de organisatie, en zonder einddatum komt er een herbeoordeling (P7).
    assert stuk["kennisbank"]["eigenaar"] == "MT Invordering" and stuk["kennisbank"]["herbeoordelen_op"]
    # Het privédocument blijft van de indiener; verwijderen ervan raakt de kopie niet.
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=B)).json()["eigenaar"] == "gebruiker-b"
    assert (await client.delete(f"/v1/documenten/{doc['id']}", headers=B)).status_code in (200, 204)
    assert (await client.get(f"/v1/documenten/{kb_id}/paginas", headers=C)).status_code == 200
    # De indiener ziet het besluit; de audit noemt het stuk.
    mijn = (await client.get("/v1/kennisvoorstellen", headers=B)).json()
    assert mijn[0]["besluit"]["kennisbank_id"] == kb_id
    acties = [a["actie"] for a in (await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/audit", headers=_ADMIN)).json()]
    assert acties == ["ingediend", "document-gelezen", "opgenomen"]


async def test_intrekken_van_de_kopie_raakt_het_origineel_niet(client):
    doc = await _klaar_doc(client)
    g = await toets(client)
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    kb_id = (await besluit(client, v["id"], besluit="opgenomen"))["besluit"]["kennisbank_id"]
    r = await client.post(f"/v1/admin/kennisbank/{kb_id}/intrekken", json={"reden": "Ingetrokken beleid."},
                          headers={**_ADMIN, **A})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/v1/documenten/{doc['id']}", headers=B)).json()["status"] == "klaar"


async def test_opnemen_als_nieuwe_versie_trekt_de_vorige_in(client):
    from test_kennisbank import stuk
    oud = await stuk(client, soort="beleid")
    doc = await _klaar_doc(client)
    g = await toets(client)
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    klaar = await besluit(client, v["id"], besluit="opgenomen", vervangt=oud["id"], versie="4", titel="Werkinstructie v4")
    assert klaar["besluit"]["vervangt"] == oud["id"] and klaar["besluit"]["kennis"]["versie"] == "4"
    stukken = {d["id"]: d for d in await _kennisbank(client)}
    assert stukken[oud["id"]]["status"] == "ingetrokken"
    nieuw = stukken[klaar["besluit"]["kennisbank_id"]]
    assert (nieuw["titel"], nieuw["kennisbank"]["vervangt"]) == ("Werkinstructie v4", oud["id"])
    # Een vervangen stuk dat niet geldt, kan niet.
    g2 = await toets(client, run_id="r2")
    doc2 = await _klaar_doc(client, inhoud=__import__("test_documenten").maak_pdf(["Andere werkinstructie, versie 5."]))
    v2 = await dien_in(client, g2, run_id="r2", bron=_doc_bron(doc2["id"]))
    assert (await besluit(client, v2["id"], besluit="opgenomen", vervangt=oud["id"], status=409))["detail"]


async def test_opnemen_vraagt_versie_en_datum_en_vier_ogen(client):
    doc = await _klaar_doc(client, wie=A)
    g = await toets(client, wie=A)
    v = await dien_in(client, g, wie=A, bron=_doc_bron(doc["id"]))
    assert (await besluit(client, v["id"], wie=A, besluit="opgenomen", status=403))["detail"]["fout"] == "vier_ogen"
    assert (await besluit(client, v["id"], wie=D, besluit="opgenomen", geldig_tot="2020-01-01", status=422))["detail"]["fout"] == "gegevens"
    from app import db
    async with db.get_engine().begin() as conn:
        await conn.execute(db.kennisvoorstellen.update().where(db.kennisvoorstellen.c.id == v["id"]).values(
            gegevens={**v["gegevens"], "kennis": {"soort": "beleid", "versie": "", "datum": ""}}))
    assert (await besluit(client, v["id"], wie=D, besluit="opgenomen", status=422))["detail"]["fout"] == "gegevens"
    assert (await besluit(client, v["id"], wie=D, besluit="opgenomen", versie="1", datum="2026-01-01"))["status"] == "opgenomen"
    assert (await besluit(client, v["id"], wie=D, besluit="opgenomen", status=409))


async def test_een_dubbel_in_de_kennisbank_is_dat_stuk(client):
    from test_documenten import MEMO
    from test_kennisbank import stuk
    kb = await stuk(client, MEMO)
    doc = await _klaar_doc(client)
    from app import db
    # Het voorstel kwam binnen vóór het stuk in de kennisbank stond (de sleutel is gelijk, het document ook).
    g = await toets(client)
    async with db.get_engine().begin() as conn:
        await conn.execute(db.documenten.update().where(db.documenten.c.id == kb["id"]).values(scope="gebruiker"))
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    async with db.get_engine().begin() as conn:
        await conn.execute(db.documenten.update().where(db.documenten.c.id == kb["id"]).values(scope="platform"))
    klaar = await besluit(client, v["id"], besluit="opgenomen")
    assert klaar["besluit"]["kennisbank_id"] == kb["id"]


async def test_aanvulling_vragen_en_aanvullen(client):
    doc = await _klaar_doc(client)
    g = await toets(client)
    v = await dien_in(client, g, bron=_doc_bron(doc["id"]))
    gevraagd = await besluit(client, v["id"], besluit="aanvulling", reden="Vul de einddatum in.")
    assert gevraagd["status"] == "aanvulling_gevraagd" and gevraagd["besluit"]["reden"] == "Vul de einddatum in."
    # Alleen een indiener vult aan.
    assert (await client.patch(f"/v1/kennisvoorstellen/{v['id']}", json={"versie": "4"}, headers=C)).status_code == 404
    fout = await client.patch(f"/v1/kennisvoorstellen/{v['id']}", json={"geldig_tot": "2020-01-01"}, headers=B)
    assert fout.status_code == 422
    r = await client.patch(f"/v1/kennisvoorstellen/{v['id']}", headers=B,
                           json={"geldig_tot": "2027-12-31", "versie": "4", "toelichting": "Geldt tot eind 2027.", "titel": "Nieuw"})
    assert r.status_code == 200, r.text
    na = r.json()
    assert (na["status"], na["titel"], na["gegevens"]["kennis"]["geldig_tot"], na["gegevens"]["kennis"]["versie"]) == (
        "ingediend", "Nieuw", "2027-12-31", "4")
    assert na["herkomst"][0]["toelichting"] == "Geldt tot eind 2027."
    # Nog eens aanvullen kan pas als er weer om gevraagd is; leegmaken van de einddatum kan.
    assert (await client.patch(f"/v1/kennisvoorstellen/{v['id']}", json={"versie": "5"}, headers=B)).status_code == 409
    await besluit(client, v["id"], besluit="aanvulling", reden="Toch zonder einddatum.")
    r = await client.patch(f"/v1/kennisvoorstellen/{v['id']}", json={"wis_geldig_tot": True, "kennissoort": "handleiding",
                                                                     "vaststeller": "DG", "datum": "2026-04-01"}, headers=B)
    assert r.json()["gegevens"]["kennis"] == {"soort": "handleiding", "versie": "4", "datum": "2026-04-01", "geldig_tot": "",
                                              "vaststeller": "DG"}
    acties = [a["actie"] for a in (await client.get(f"/v1/admin/kennisvoorstellen/{v['id']}/audit", headers=_ADMIN)).json()]
    assert acties == ["ingediend", "aanvulling", "aangevuld", "aanvulling", "aangevuld"]


async def test_een_regeling_vult_alleen_de_toelichting_aan(client):
    g = await toets(client)
    v = await dien_in(client, g)
    await besluit(client, v["id"], besluit="aanvulling", reden="Welk artikel?")
    r = await client.patch(f"/v1/kennisvoorstellen/{v['id']}", json={"toelichting": "Artikel 25.5."}, headers=B)
    assert r.json()["herkomst"][0]["toelichting"] == "Artikel 25.5." and r.json()["status"] == "ingediend"


async def test_een_regeling_die_al_in_de_graaf_staat_is_geen_importverzoek(client, monkeypatch):
    # Meting T1 op acceptatie (4 dec 2026): de Awb (art. 4:13, acht weken) stond al in de graaf; Lex zocht er niet.
    from app import kennisvoorstellen

    async def in_graaf(bwb_id):
        return bwb_id == "BWBR0005537"

    g = await toets(client)
    monkeypatch.setattr(kennisvoorstellen, "regeling_in_graaf", in_graaf)
    fout = await dien_in(client, g, bron={"soort": "regeling", "bwb_id": "BWBR0005537", "citeertitel": "Awb"}, status=409)
    assert fout["detail"]["fout"] == "al_in_graaf" and "zoekprobleem" in fout["detail"]["melding"]
    # Een regeling die er niet in staat, of zonder BWB-id, gaat gewoon.
    assert (await dien_in(client, g))["status"] == "ingediend"


async def test_zonder_graaf_is_het_onbekend():
    from app import kennisvoorstellen
    assert await kennisvoorstellen.regeling_in_graaf("BWBR0005537") is None


# --- codereview dec 2026 (AD5, AD6, AD8, AD9, AD12) -----------------------------------------------------------------

async def test_alleen_de_eigenaar_stelt_een_gedeeld_document_voor(client):
    """AD5: een document dat B in een werkgebied deelde, leest C, maar C brengt het niet naar de kennisbank."""
    from test_documenten_delen import _gedeeld

    r = await client.post("/v1/werkgebieden", json={"naam": "Invordering", "analysevraag": "Wanneer?"}, headers=B)
    doc = await _gedeeld(client, r.json()["id"])
    g = await toets(client, wie=C, run_id="r2")
    fout = await dien_in(client, g, wie=C, run_id="r2", bron=_doc_bron(doc["id"]), status=403)
    assert fout["detail"]["fout"] == "niet_eigenaar"
    # De eigenaar zelf wel.
    assert (await dien_in(client, await toets(client), bron=_doc_bron(doc["id"])))["bronsoort"] == "document"


async def test_verwijderen_wist_de_passage_uit_een_open_voorstel(client):
    """AD5: tekst uit een verwijderd document blijft niet in de herkomst van een open voorstel staan."""
    doc = await _klaar_doc(client)
    v = await dien_in(client, await toets(client), bron=_doc_bron(doc["id"]))
    assert v["herkomst"][0]["passage"]["tekst"] == "uitstel van betaling"
    assert (await client.delete(f"/v1/documenten/{doc['id']}", headers=B)).status_code == 200
    [beheer] = (await client.get("/v1/admin/kennisvoorstellen", headers=_ADMIN)).json()
    assert beheer["herkomst"][0]["passage"] is None and beheer["status"] == "ingediend"


async def test_opnemen_toetst_onder_het_slot_van_het_voorstel_voor_de_kopie(client, monkeypatch):
    """AD6: de status werd zonder slot getoetst en de kopie al gecommit voor de tweede toets; na een 409 bleef een
    onverwerkte kopie in de kennisbank staan. Nu eerst het slot en de toets, dan de kopie, in één transactie."""
    from app import documenten_store as docs
    from app import kennisvoorstellen as kv

    doc = await _klaar_doc(client)
    v = await dien_in(client, await toets(client), bron=_doc_bron(doc["id"]))
    volgorde = []
    echt_rij, echt_bewaar = kv._rij, docs.bewaar

    async def rij(conn, voorstel_id, *, slot=False):
        volgorde.append(("rij", slot))
        return await echt_rij(conn, voorstel_id, slot=slot)

    async def bewaar(*a, **k):
        volgorde.append(("kopie", None))
        return await echt_bewaar(*a, **k)

    monkeypatch.setattr(kv, "_rij", rij)
    monkeypatch.setattr(docs, "bewaar", bewaar)
    klaar = await besluit(client, v["id"], besluit="opgenomen")
    assert klaar["status"] == "opgenomen"
    # Het slot op het voorstel komt vóór de kopie (de route las het voorstel eerst zonder slot, voor de bronsoort).
    assert ("rij", True) in volgorde[:volgorde.index(("kopie", None))], volgorde
    # Een besloten voorstel: 409 en geen tweede kopie.
    assert (await besluit(client, v["id"], besluit="opgenomen", status=409))["detail"]["fout"] == "besloten"
    assert len(await _kennisbank(client)) == 1


async def test_een_geweigerde_kopie_laat_het_voorstel_open_en_niets_achter(client):
    """AD6: haalt de kopie de controle van de kennisbank niet, dan draait alles terug; de weigering noemt de
    beheerder."""
    from test_documenten import audit_rijen
    from test_kennisbank import stuk

    await stuk(client)
    r = await client.put("/v1/admin/documenten/instellingen", json={"max_kennisbank": 1}, headers={**_ADMIN, **A})
    assert r.status_code == 200, r.text
    doc = await _klaar_doc(client)
    v = await dien_in(client, await toets(client), bron=_doc_bron(doc["id"]))
    fout = await besluit(client, v["id"], besluit="opgenomen", status=409)
    assert fout["detail"]["code"] == "limiet_aantal"
    assert len(await _kennisbank(client)) == 1
    [beheer] = [x for x in (await client.get("/v1/admin/kennisvoorstellen", headers=_ADMIN)).json() if x["id"] == v["id"]]
    assert beheer["status"] == "ingediend"
    geweigerd = [a for a in await audit_rijen() if a["actie"] == "geweigerd"][-1]
    assert (geweigerd["actor"], geweigerd["rol"], geweigerd["details"]["voorstel"]) == ("gebruiker-a", "beheerder", v["id"])


async def test_na_afwijzen_kan_de_bevinding_opnieuw_worden_voorgesteld(client):
    """AD8: de herkomst van een afgewezen voorstel blokkeerde de bevinding voor altijd (409 bij indienen én bij
    terugtrekken)."""
    g = await toets(client)
    v1 = await dien_in(client, g)
    await besluit(client, v1["id"], besluit="afgewezen", reden="Geen beleid.")
    v2 = await dien_in(client, g, toelichting="Nu met het vastgestelde beleid.")
    assert v2["id"] != v1["id"] and v2["status"] == "ingediend"
    [b] = (await client.get(f"/v1/gesprekken/{g}/runs/r1/toetsbesluiten", headers=B)).json()
    assert b["voorstel_id"] == v2["id"]
    # Het afgewezen voorstel houdt zijn herkomst; de indiener ziet beide.
    beheer = {x["id"]: x for x in (await client.get("/v1/admin/kennisvoorstellen", headers=_ADMIN)).json()}
    assert beheer[v1["id"]]["aantal_toetsen"] == 1 and beheer[v1["id"]]["herkomst"][0]["nr"] == 1
    assert {x["id"] for x in (await client.get("/v1/kennisvoorstellen", headers=B)).json()} == {v1["id"], v2["id"]}
    # Een open voorstel blijft één per bevinding, en terugtrekken van het nieuwe gaat.
    assert (await dien_in(client, g, status=409))["detail"]["fout"] == "al_voorgesteld"
    r = await client.post(f"/v1/kennisvoorstellen/{v2['id']}/terugtrekken", headers=B)
    assert r.status_code == 200 and r.json()["status"] == "teruggetrokken"
    acties = [a["actie"] for a in (await client.get(f"/v1/admin/kennisvoorstellen/{v1['id']}/audit", headers=_ADMIN)).json()]
    assert acties == ["ingediend", "afgewezen", "herkomst-gearchiveerd"]


async def test_een_samengevoegd_voorstel_toont_een_ander_niets_van_het_document_van_de_eerste(client):
    """AD9: C zag het id en de bestandsnaam van het privédocument van B, en wie het indiende."""
    doc = await _klaar_doc(client)
    v = await dien_in(client, await toets(client), bron=_doc_bron(doc["id"]))
    doc_c = await _klaar_doc(client, wie=C)
    v_c = await dien_in(client, await toets(client, wie=C, run_id="r2"), wie=C, run_id="r2", bron=_doc_bron(doc_c["id"]))
    assert v_c["id"] == v["id"]
    for gezien in (v_c, *(await client.get("/v1/kennisvoorstellen", headers=C)).json()):
        assert not {"document_id", "bestandsnaam", "sha256"} & set(gezien["gegevens"])
        assert gezien["ingediend_door"] == "" and gezien["indieners"] == ["gebruiker-c"]
        assert gezien["aantal_toetsen"] == 2 and gezien["gegevens"]["kennis"]["versie"] == "3"
    # De eerste indiener en de beheerder zien alles.
    [eigen] = (await client.get("/v1/kennisvoorstellen", headers=B)).json()
    assert eigen["gegevens"]["document_id"] == doc["id"] and eigen["ingediend_door"] == "gebruiker-b"
    [beheer] = (await client.get("/v1/admin/kennisvoorstellen", headers=_ADMIN)).json()
    assert beheer["indieners"] == ["gebruiker-b", "gebruiker-c"] and beheer["gegevens"]["bestandsnaam"]


async def test_een_graaf_die_geen_json_geeft_is_onbekend(monkeypatch):
    """AD12: een `ValueError` uit `r.json()` gaf een 500 bij het indienen."""
    from app import graaf_client, kennisvoorstellen

    async def geen_json(_client, _query):
        raise ValueError("Expecting value")

    monkeypatch.setattr(graaf_client, "sparql_ask", geen_json)
    assert await kennisvoorstellen.regeling_in_graaf("BWBR0005537") is None
