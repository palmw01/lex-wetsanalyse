"""De begripskenmerken van de methode (G6, plan methode-gaten fase 3a): het percentage, *kenmerk van*, de
interpretatiebronnen en de stempel *gevalideerd* (K1–K3, K6), met de projectie, de export en het rapport."""
from __future__ import annotations

import csv
import io

import pytest
from pydantic import ValidationError
from rdflib import Literal, URIRef
from sqlalchemy import insert

from app import begrip_projectie as projectie
from app import db
from app import regel_store
from app import werkgebied_export as export
from app.begrip_contracts import BegripInhoud, Interpretatiebron, Validatie, Waardebereik
from gedeelde_bron import ART, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _accordeer_begrip, _annoteer, _begrip, _keur_goed
from test_scenarios import _happy, _url, _wg_met_voorbeelden

WA = projectie.WA


# --- het contract ------------------------------------------------------------------------------------------

def test_percentage_ligt_tussen_nul_en_honderd():
    wb = Waardebereik(soort="percentage", minimum="0%", maximum="100", decimalen=1).model_dump()
    assert regel_store.past_in("12,5%", wb) and regel_store.past_in("100%", wb)
    assert not regel_store.past_in("120%", wb) and not regel_store.past_in("12,55%", wb)
    with pytest.raises(ValidationError):
        Waardebereik(soort="percentage", maximum="120%")
    with pytest.raises(ValidationError):
        Waardebereik(soort="percentage", minimum="60", maximum="40")


@pytest.mark.parametrize("bron", [
    {"soort": "jurisprudentie", "vindplaats": "ecli:nl:hr:2020:1234", "instantie": "Hoge Raad"},
    {"soort": "wetsgeschiedenis", "vindplaats": "Kamerstukken II 35 302, nr. 3"},
    {"soort": "wetsgeschiedenis", "vindplaats": "kst-35302-3"},
    {"soort": "beleid", "vindplaats": "Leidraad Invordering 2008"},
    {"soort": "literatuur", "vindplaats": "Een handboek, p. 12", "duiding": "Kort."},
])
def test_een_geldige_interpretatiebron(bron):
    ib = Interpretatiebron(**bron)
    if ib.soort == "jurisprudentie":
        assert ib.vindplaats == "ECLI:NL:HR:2020:1234" and ib.onherroepelijk == "onbekend"


@pytest.mark.parametrize("bron", [
    {"soort": "jurisprudentie", "vindplaats": "HR 1 januari 2020"},              # geen ECLI
    {"soort": "wetsgeschiedenis", "vindplaats": "de memorie van toelichting"},     # geen Kamerstuk
    {"soort": "beleid", "vindplaats": "doc:geen-uuid"},                            # een document zonder vaste vorm
    {"soort": "literatuur", "vindplaats": "x", "instantie": "Hoge Raad"},          # instantie alleen bij jurisprudentie
    {"soort": "literatuur", "vindplaats": "x", "duiding": "x" * 501},             # te lang
    {"soort": "advies", "vindplaats": "x"},                                        # onbekende soort
])
def test_een_ongeldige_interpretatiebron(bron):
    with pytest.raises(ValidationError):
        Interpretatiebron(**bron)


def test_validatie_heeft_alleen_een_optionele_toelichting():
    assert Validatie(verwachte_revisie=1).toelichting == ""
    assert Validatie(verwachte_revisie=1, toelichting="  Gelezen. ").toelichting == "Gelezen."
    with pytest.raises(ValidationError):
        Validatie(verwachte_revisie=1, toelichting="x" * 2001)
    with pytest.raises(ValidationError):  # de oude vorm met een keuze bestaat niet meer
        Validatie(verwachte_revisie=1, waarmee={"soort": "review", "discipline": "juridisch", "toelichting": "Gelezen."})
    assert BegripInhoud(naam="x").kenmerk_van == ""


# --- kenmerk van -------------------------------------------------------------------------------------------

def _b(wg, b, *pad):
    return "/".join([f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}", *pad])


async def _zet(client, wg, b, **velden):
    return await client.patch(_b(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": velden})


async def test_kenmerk_van_niet_zichzelf_niet_onbekend_niet_in_een_kring(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    a = await _begrip(client, wg, "termijnbedrag", ids["var"])
    b = await _begrip(client, wg, "aanslag", ids["rs"])
    r = await _zet(client, wg, a, kenmerk_van=a["id"])
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "kenmerk_van_zelf"
    r = await _zet(client, wg, a, kenmerk_van="bestaat-niet")
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "kenmerk_van_onbekend"
    r = await _zet(client, wg, a, kenmerk_van=b["id"])
    assert r.status_code == 200, r.text
    assert r.json()["kenmerk_van"] == {"begrip_id": b["id"], "naam": "aanslag"}
    r = await _zet(client, wg, b, kenmerk_van=a["id"])
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "kenmerk_van_kring"


async def test_het_voorstel_komt_uit_de_markeringrelatie_en_wordt_niet_stil_gevuld(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    kenmerk = await _begrip(client, wg, "termijnbedrag", ids["var"])
    object_ = await _begrip(client, wg, "aanslag", ids["rs"])
    async with db.get_engine().begin() as conn:
        await conn.execute(insert(db.annotatie_v2_relaties).values(id="rel-k", laag_id="laag", inhoud={
            "type": "kenmerk", "lifecycle": "human_approved",
            "van": {"soort": "element", "id": ids["var"]}, "naar": {"soort": "element", "id": ids["rs"]}}))
    k = (await client.get(_b(wg, kenmerk))).json()
    assert k["inhoud"]["kenmerk_van"] == "" and k["kenmerk_van"] is None
    assert [(v["begrip_id"], v["via_element_id"]) for v in k["kenmerk_van_voorstellen"]] == [(object_["id"], ids["var"])]
    # Afwijzen onthoudt het; het voorstel komt niet terug.
    r = await _zet(client, wg, k, kenmerk_van_afgewezen=[object_["id"]])
    assert r.status_code == 200 and r.json()["kenmerk_van_voorstellen"] == []
    # Het andere begrip heeft geen voorstel (de relatie gaat van kenmerk naar object).
    assert (await client.get(_b(wg, object_))).json()["kenmerk_van_voorstellen"] == []


async def test_het_voorstel_leest_de_relatietabel_gefilterd(client):
    """Review api (8 dec 2026): elke lezing en mutatie van een begrip las de hele relatietabel. Nu filtert SQL op type
    en de kant *van*; ruis (een ander type, een andere drager) verandert het voorstel niet."""
    from sqlalchemy import event
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    kenmerk = await _begrip(client, wg, "termijnbedrag", ids["var"])
    object_ = await _begrip(client, wg, "aanslag", ids["rs"])
    async with db.get_engine().begin() as conn:
        for rid, type_, van in (("rel-k", "kenmerk", ids["var"]), ("rel-ander-type", "voorwaarde", ids["var"]),
                                ("rel-andere-drager", "kenmerk", "element-elders")):
            await conn.execute(insert(db.annotatie_v2_relaties).values(id=rid, laag_id="laag", inhoud={
                "type": type_, "lifecycle": "human_approved",
                "van": {"soort": "element", "id": van}, "naar": {"soort": "element", "id": ids["rs"]}}))
    gelezen: list[str] = []

    def noteer(_conn, _cursor, statement, *_):
        if "FROM annotatie_v2_relaties" in statement:
            gelezen.append(statement)
    engine = db.get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", noteer)
    try:
        k = (await client.get(_b(wg, kenmerk))).json()
    finally:
        event.remove(engine, "before_cursor_execute", noteer)
    assert [(v["begrip_id"], v["via_element_id"]) for v in k["kenmerk_van_voorstellen"]] == [(object_["id"], ids["var"])]
    assert gelezen and all("WHERE" in q for q in gelezen), gelezen


# --- valideren ---------------------------------------------------------------------------------------------

async def _nagespeeld(client):
    """Een geaccordeerd begrip in de enige stap van een naspeling waarin alles klopte."""
    ids = await _annoteer()
    wg = (await _bron(client, await _wg_met_voorbeelden(client), bron_iri=ART))["werkgebied"]
    await _keur_goed(ids["ar"])
    uitstel = await _begrip(client, wg, "uitstel", ids["ar"])
    await _accordeer_begrip(client, wg, uitstel)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[
        {"gebeurtenis": "verlenen van uitstel", "rechtsfeit": {"markering_id": ids["ar"]}}])})).json()
    n = (await client.post(_url(wg, s["id"], "naspelingen"))).json()
    return wg, ids, s, n, (await client.get(_b(wg, uitstel))).json()


async def test_valideren_alleen_na_accorderen(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    b = await _begrip(client, wg, "uitstel", ids["ar"])
    r = await client.post(_b(wg, b, "valideren"), json={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "niet_geaccordeerd"


async def test_valideren_zet_de_gebruiker_en_een_optionele_toelichting(client):
    wg, _ids, s, n, b = await _nagespeeld(client)
    st = s["inhoud"]["stappen"][0]["id"]
    assert b["validatie_mogelijk"] == []
    await client.post(_url(wg, s["id"], "naspelingen", n["id"], "oordelen"), json={"stap_id": st, "oordeel": "klopt"})
    b = (await client.get(_b(wg, b))).json()
    # De naspeling blijft een signaal op de kaart; valideren vraagt er niet om.
    assert [(x["naspeling_id"], x["sid"]) for x in b["validatie_mogelijk"]] == [(n["id"], "S01")]

    r = await client.post(_b(wg, b, "valideren"), json={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["status"] == "geaccordeerd" and v["revisie"] == b["revisie"] + 1 and v["accorderen"]
    assert v["validatie"]["door"] and v["validatie"]["toelichting"] == "" and "waarmee" not in v["validatie"]
    lijst = f"/v1/werkgebieden/{wg['id']}/begrippen"
    kort = next(x for x in (await client.get(lijst, params={"vorm": "kort"})).json()["begrippen"] if x["id"] == b["id"])
    assert kort["gevalideerd"] is True
    over = (await client.get("/v1/begrippen", params={"q": "uitstel"})).json()
    assert next(x for x in over["resultaten"] if x["id"] == b["id"])["gevalideerd"] is True

    # Een gevalideerd begrip kan altijd heropend worden: het wordt een concept, de stempel is weg.
    h = await client.post(_b(wg, b, "heropenen"), json={"verwachte_revisie": v["revisie"]})
    assert h.status_code == 200, h.text
    assert h.json()["status"] == "concept" and h.json()["validatie"] is None


async def test_een_revisie_wist_de_validatie_en_de_projectie_draagt_haar(client):
    wg, _ids, _s, _n, b = await _nagespeeld(client)
    r = await client.post(_b(wg, b, "valideren"), json={"verwachte_revisie": b["revisie"],
                                                         "toelichting": "Sluit aan op het gegevensmodel."})
    assert r.status_code == 200, r.text
    b = r.json()

    # De projectie: de validatie als triples naast de status geaccordeerd, en het begrip blijft erin.
    async with db.get_engine().connect() as conn:
        inv = await projectie.invoer(conn, wg["id"])
    g = projectie.bouw_graaf(inv)
    c = projectie.begrip_iri(b["id"])
    assert (c, WA.status, Literal("geaccordeerd")) in g
    assert (c, WA.gevalideerdOp, None) in g and (c, WA.gevalideerdMet, None) not in g

    # De export: JSON draagt de validatie, de CSV de kolommen achteraan.
    data = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/export", params={"formaat": "json"})).json()
    assert next(x for x in data["begrippen"] if x["id"] == b["id"])["validatie"]["toelichting"] == "Sluit aan op het gegevensmodel."
    tekst = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/export", params={"formaat": "csv"})).content
    rijen = list(csv.DictReader(io.StringIO(tekst.decode("utf-8-sig"))))
    kop = list(rijen[0])
    assert kop[-4:] == ["kenmerk_van", "interpretatiebronnen", "gevalideerd_op", "gevalideerd_met"]
    assert kop[kop.index("motivatie") + 1] == "definitie_door"
    assert next(x for x in rijen if x["begrip"] == "uitstel")["gevalideerd_met"] == ""

    # Elke volgende revisie wist de stempel.
    r = await _zet(client, wg, b, uitleg="Een nieuwe uitleg.", definitie=b["inhoud"]["definitie"],
                   context=b["inhoud"]["context"])
    assert r.status_code == 200, r.text
    assert r.json()["validatie"] is None


# --- interpretatiebronnen in projectie, export en rapport ---------------------------------------------------

async def test_interpretatiebronnen_en_kenmerk_van_in_graaf_export_en_rapport(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    object_ = await _begrip(client, wg, "aanslag", ids["rs"])
    b = await _begrip(client, wg, "termijnbedrag", ids["var"])
    bronnen = [{"soort": "jurisprudentie", "vindplaats": "ECLI:NL:HR:2020:1234", "instantie": "Hoge Raad",
                "onherroepelijk": "ja", "duiding": "Een termijn is een deel van de aanslag."},
               {"soort": "wetsgeschiedenis", "vindplaats": "Kamerstukken II 35 302, nr. 3"},
               {"soort": "literatuur", "vindplaats": "Een handboek, p. 12"}]
    r = await _zet(client, wg, b, kenmerk_van=object_["id"], interpretatiebronnen=bronnen,
                   waardebereik={"soort": "percentage", "minimum": "0", "maximum": "100"})
    assert r.status_code == 200, r.text
    b = r.json()

    async with db.get_engine().connect() as conn:
        g = projectie.bouw_graaf(await projectie.invoer(conn, wg["id"]))
    c, o = projectie.begrip_iri(b["id"]), projectie.begrip_iri(object_["id"])
    assert (c, WA.isKenmerkVan, o) in g and (c, projectie.SKOS.related, o) in g
    assert (c, WA.waardesoort, Literal("percentage")) in g
    ids_ = {str(x) for doc in g.objects(c, projectie.DCT.source) for x in g.objects(doc, projectie.DCT.identifier)}
    assert ids_ == {"ECLI:NL:HR:2020:1234", "Kamerstukken II 35 302, nr. 3"}       # literatuur is geen dct:source
    assert len(list(g.objects(c, WA.interpretatiebron))) == 3
    assert any(isinstance(p, URIRef) and "rechtspraak" in str(p)
               for doc in g.objects(c, projectie.DCT.source) for p in g.objects(doc, projectie.FOAF.page))

    tekst = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/export", params={"formaat": "csv"})).content
    rij = next(x for x in csv.DictReader(io.StringIO(tekst.decode("utf-8-sig"))) if x["begrip"] == "termijnbedrag")
    assert rij["kenmerk_van"] == "aanslag"
    assert rij["interpretatiebronnen"].count(";") == 2 and "ECLI:NL:HR:2020:1234, Hoge Raad" in rij["interpretatiebronnen"]

    rapport = await _rapport(wg)
    kaart = next(x for x in rapport.begrippen.begrippen if x.naam == "termijnbedrag")
    assert kaart.kenmerk_van == "aanslag" and [x.soort for x in kaart.interpretatiebronnen] == [
        "jurisprudentie", "wetsgeschiedenis", "literatuur"]
    regels = [t for _s, t in export.rapport_regels(rapport)]
    assert "Kenmerk van: aanslag" in regels
    assert any(t.startswith("Jurisprudentie: ECLI:NL:HR:2020:1234 (Hoge Raad, onherroepelijk: ja)") for t in regels)


async def _rapport(wg):
    from test_werkgebied_export import V, _data
    return export.bouw_rapport(await _data(wg), V)
