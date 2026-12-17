"""Fase 1 van de methode-gaten (`docs/architectuur/plan-methode-gaten.md`): de vorm van ontbrekend beleid en de lijst
per geadresseerde (G2), de afleidingsregels in het rapport (G3), het signaal bij samengevoegde formuleringen (G13) en
de validatiegevallen (G16, stap 1)."""
from __future__ import annotations

import csv
import io
import json

from app import db, open_punt_store, validatiegevallen, werkgebied_export
from app.werkgebied_rapport import Afleidingsregel, Oplevering, RegelDrager, RegelVoorbeeld, afleidingsregels_regels
from gedeelde_bron import ART, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _annoteer, _begrip, _inhoud

WG = "/v1/werkgebieden"


async def _opzet(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    return wg, ids


def _op(wg, *rest) -> str:
    return "/".join([f"{WG}/{wg['id']}/open-punten", *rest])


def _beleid(aan) -> dict:
    return {"soort": "ontbrekend_uitvoeringsbeleid", "vraag": "Hoe wordt het termijnbedrag afgerond?", "hangt_aan": aan}


def _keuze(aan) -> dict:
    return {"soort": "interpretatiekeuze", "vraag": "Per termijn of over het jaar?", "hangt_aan": aan,
            "lezingen": [{"label": "A", "omschrijving": "Per termijn."}, {"label": "B", "omschrijving": "Over het jaar."}]}


async def _maak(client, wg, inhoud) -> dict:
    r = await client.post(_op(wg), json={"inhoud": inhoud})
    assert r.status_code == 201, r.text
    return r.json()


async def _besluit(client, wg, p, **besluit) -> dict:
    r = await client.post(_op(wg, p["id"], "besluit"), json={"verwachte_revisie": p["revisie"], **besluit})
    assert r.status_code == 200, r.text
    return r.json()


# --- G2: de vorm en de geadresseerde -------------------------------------------------------------------------------

async def test_de_vorm_hoort_alleen_bij_ontbrekend_beleid_dat_je_signaleert(client):
    wg, ids = await _opzet(client)
    aan = [{"soort": "markering", "id": ids["ar"]}]
    beleid, keuze = await _maak(client, wg, _beleid(aan)), await _maak(client, wg, _keuze(aan))
    r = await client.post(_op(wg, keuze["id"], "besluit"), json={
        "verwachte_revisie": 1, "gekozen": "B", "methode": "grammaticaal", "motivering": "x", "vorm": "beleidsregel"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "vorm"
    r = await client.post(_op(wg, beleid["id"], "besluit"), json={
        "verwachte_revisie": 1, "uitkomst": "gekozen", "motivering": "Staat in de leidraad.", "vorm": "beleidsregel"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "vorm"
    r = await client.post(_op(wg, beleid["id"], "besluit"), json={
        "verwachte_revisie": 1, "uitkomst": "gesignaleerd", "motivering": "Er is geen afrondingsregel.", "vorm": "werkinstructie"})
    assert r.status_code == 422                                     # een werkinstructie is geen beleid
    p = await _besluit(client, wg, beleid, uitkomst="gesignaleerd", motivering="Er is geen afrondingsregel.",
                       vorm="intern_document")
    assert p["keuze"]["vorm"] == "intern_document" and p["geadresseerde"] == "beleid"


async def test_elk_punt_zegt_aan_wie_het_gaat_en_de_lijst_filtert_erop(client):
    wg, ids = await _opzet(client)
    aan = [{"soort": "markering", "id": ids["ar"]}]
    beleid = await _maak(client, wg, _beleid(aan))
    wetgever = await _besluit(client, wg, await _maak(client, wg, _keuze(aan)), gekozen="A", methode="grammaticaal",
                              motivering="De tekst is onduidelijk.", uitkomst="gesignaleerd", geadresseerde="wetgever")
    onderzoek = await _maak(client, wg, {"soort": "onderzoekspunt", "vraag": "Jurisprudentie?", "hangt_aan": aan})
    assert (beleid["geadresseerde"], wetgever["geadresseerde"], onderzoek["geadresseerde"]) == ("beleid", "wetgever", "intern")
    assert open_punt_store.geadresseerde_van("interpretatiekeuze", "gekozen", {"gekozen": "A"}) == "beleid"
    for wie, id_ in (("beleid", beleid["id"]), ("wetgever", wetgever["id"]), ("intern", onderzoek["id"])):
        r = await client.get(_op(wg) + f"?geadresseerde={wie}")
        assert [p["id"] for p in r.json()["open_punten"]] == [id_]
    assert (await client.get(_op(wg) + "?geadresseerde=iemand")).status_code == 422


async def test_de_lijst_voor_het_beleid_en_de_wetgever_als_bestand(client):
    wg, ids = await _opzet(client)
    aan = [{"soort": "markering", "id": ids["ar"]}]
    await _besluit(client, wg, await _maak(client, wg, _beleid(aan)), uitkomst="gesignaleerd",
                   motivering="Er is geen afrondingsregel.", vorm="beleidsregel")
    await _maak(client, wg, {**_beleid(aan), "vraag": "Wie stelt de termijn vast?"})              # nog open
    await _besluit(client, wg, await _maak(client, wg, _keuze(aan)), gekozen="B", methode="grammaticaal",
                   motivering="Het jaar is bedoeld.", uitkomst="gesignaleerd", geadresseerde="wetgever")

    r = await client.get(_op(wg, "export") + "?geadresseerde=beleid&formaat=md")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert 'filename="open-punten-beleid-' in r.headers["content-disposition"]
    md = r.text
    assert "Hoe wordt het termijnbedrag afgerond?" in md and "Vorm van het beleid: een beleidsregel." in md
    assert "Wie stelt de termijn vast?" not in md and "1 punt staat nog open" in md
    assert "Per termijn of over het jaar?" not in md
    assert "markering “" in md                                      # de markering met haar tekst, zonder graaf

    doc = (await client.get(_op(wg, "export") + "?geadresseerde=wetgever&formaat=json")).json()
    o = Oplevering.model_validate(doc)
    assert o.geadresseerde == "wetgever" and [p.vraag for p in o.punten] == ["Per termijn of over het jaar?"]
    assert o.nog_open == 0

    pdf = await client.get(_op(wg, "export") + "?geadresseerde=beleid&formaat=pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert (await client.get(_op(wg, "export") + "?geadresseerde=intern")).status_code == 422


async def test_waar_een_punt_aan_hangt_heeft_een_naam_zonder_graaf(client):
    wg, ids = await _opzet(client)
    b = await _begrip(client, wg, "termijnbedrag", ids["var"])
    p = await _maak(client, wg, {**_beleid([{"soort": "begrip", "id": b["id"]}, {"soort": "werkgebied", "id": wg["id"]},
                                            {"soort": "markering", "id": ids["rs"]}])})
    labels = await open_punt_store.aanhaking_labels(wg["id"], [p])
    assert labels[("begrip", b["id"], "")] == "begrip “termijnbedrag”"
    assert labels[("werkgebied", wg["id"], "")] == "het werkgebied"
    assert labels[("markering", ids["rs"], "")].startswith("markering “")
    # De lijst van het werkgebied (G1) draagt ze met `labels=true`, en zonder niet.
    r = (await client.get(_op(wg) + "?labels=true")).json()["open_punten"][0]
    assert [a["label"] for a in r["inhoud"]["hangt_aan"]][:2] == ["begrip “termijnbedrag”", "het werkgebied"]
    assert "label" not in (await client.get(_op(wg))).json()["open_punten"][0]["inhoud"]["hangt_aan"][0]


# --- G3: de afleidingsregels in het rapport -------------------------------------------------------------------------

def test_het_hoofdstuk_afleidingsregels_toont_tekst_dragers_voorbeelden_en_gaten():
    regels = afleidingsregels_regels([Afleidingsregel(
        naam="bepalen termijnbedrag", uitvoer="termijnbedrag", status="geaccordeerd", geaccordeerd_door="jurist-a",
        regeltekst="Het termijnbedrag moet berekend worden als het bedrag gedeeld door het aantal termijnen.",
        dragers=[RegelDrager(rol="grondslag", tekst="Alfa", klasse="Afleidingsregel", vindplaats="Artikel 1, lid 1",
                             beoordeling="akkoord")],
        voorbeelden=[RegelVoorbeeld(nr=1, invoer="1200 euro, 12 termijnen", uitkomst="100 euro", oordeel="juist", reden="Klopt.")],
        gaten=["De invoer heeft geen volgorde."], open_punten=1, open_punten_totaal=2)])
    tekst = [t for _s, t in regels]
    assert "8. Afleidingsregels" in tekst and "bepalen termijnbedrag" in tekst
    assert "Uitvoer: termijnbedrag · stand: geaccordeerd, door jurist-a" in tekst
    assert "Rol grondslag: “Alfa” (Afleidingsregel, Artikel 1, lid 1) · akkoord" in tekst
    assert "Voorbeeld 1: 1200 euro, 12 termijnen → 100 euro · juist" in tekst and "Reden: Klopt." in tekst
    assert "Nog niet compleet: De invoer heeft geen volgorde." in tekst
    assert "Open punten: 1 open van 2; ze staan in hoofdstuk 9." in tekst
    assert "Er zijn geen afleidingsregels vastgelegd." in [t for _s, t in afleidingsregels_regels([])]


async def test_het_rapport_neemt_de_regels_van_het_werkgebied_mee(client):
    from app import bepaling_graaf, werkgebieden
    wg, ids = await _opzet(client)
    b = {"regel": await _begrip(client, wg, "bepalen termijnbedrag", ids["ar"]),
         "uit": await _begrip(client, wg, "termijnbedrag", ids["var"]),
         "in": await _begrip(client, wg, "aantal termijnen", ids["rs"])}
    r = await client.post(f"{WG}/{wg['id']}/regels", json={"inhoud": _inhoud(b), "dragers": [
        {"element_id": ids["ar"], "rol": "grondslag"}]})
    assert r.status_code == 201, r.text
    await _maak(client, wg, _keuze([{"soort": "regel", "id": r.json()["id"]}]))
    data = await werkgebied_export.verzamel(wg["id"], "jurist-a", werkgebieden.resolve_bron, werkgebieden.toestanden_van,
                                            bepaling_graaf.lees)
    rapport = werkgebied_export.bouw_rapport(data, {})
    [regel] = rapport.afleidingsregels
    assert regel.naam == "bepalen termijnbedrag" and regel.status == "concept" and regel.open_punten == 1
    assert regel.regeltekst.startswith("Het termijnbedrag moet berekend worden")
    assert [d.rol for d in regel.dragers] == ["grondslag"]
    assert rapport.open_punten[0].hangt_aan == ["regel “bepalen termijnbedrag”"]


# --- G13: verschillende formuleringen onder één begrip ---------------------------------------------------------------

def test_dezelfde_formulering_is_geen_signaal():
    assert open_punt_store.formulering_sleutel(" De  Belastingschuldige.") == "belastingschuldige"
    assert open_punt_store.synoniem_inhoud("x", "b1", [("e1", "de schuld"), ("e2", "Schuld")]) is None
    inhoud = open_punt_store.synoniem_inhoud("schuld", "b1", [("e1", "de schuld"), ("e2", "het verschuldigde")])
    assert inhoud["soort"] == "interpretatiekeuze" and [l["label"] for l in inhoud["lezingen"]] == ["A", "B"]
    assert (inhoud["hangt_aan"][0]["soort"], inhoud["hangt_aan"][0]["id"]) == ("begrip", "b1")
    assert "“de schuld”" in inhoud["vraag"] and "“het verschuldigde”" in inhoud["vraag"]


async def test_combineren_van_twee_formuleringen_stelt_een_punt_voor_de_wetgever_voor(client):
    wg, ids = await _opzet(client)
    een = await _begrip(client, wg, "termijnbedrag", ids["var"])
    twee = await _begrip(client, wg, "aantal", ids["rs"])
    r = await client.post(f"{WG}/{wg['id']}/begrippen/{een['id']}/combineren", json={
        "verwachte_revisie": een["revisie"], "ander_begrip_id": twee["id"], "ander_revisie": twee["revisie"],
        "reden": "Hetzelfde begrip."})
    assert r.status_code == 200, r.text
    [p] = (await client.get(_op(wg))).json()["open_punten"]
    assert (p["herkomst"], p["soort"], p["status"]) == ("systeem", "interpretatiekeuze", "open")
    assert {(a["soort"], a["id"]) for a in p["inhoud"]["hangt_aan"]} >= {("begrip", een["id"]), ("markering", ids["var"]),
                                                                         ("markering", ids["rs"])}
    # Idempotent: nog een keer voorstellen geeft geen tweede punt.
    async with db.get_engine().begin() as conn:
        assert await open_punt_store.stel_synoniemen_voor(conn, wg["id"], een["id"], "jurist-a") is None
    assert len((await client.get(_op(wg))).json()["open_punten"]) == 1


async def test_een_client_kan_de_herkomst_systeem_niet_claimen(client):
    wg, ids = await _opzet(client)
    r = await client.post(_op(wg), json={"inhoud": _beleid([{"soort": "markering", "id": ids["ar"]}]), "herkomst": "systeem"})
    assert r.status_code == 422


# --- G16: validatiegevallen --------------------------------------------------------------------------------------------

def test_alleen_beoordeelde_voorbeelden_zijn_een_geval():
    regels = [{"id": "r1", "naam": "=bepalen x", "status": "geaccordeerd", "begrippen": {"b1": {"naam": "aantal"}},
               "inhoud": {"gevallen": [{"uitkomst": []}], "voorbeelden": [
                   {"invoer": "12", "uitkomst": "1", "oordeel": "juist", "waarden": [{"begrip_id": "b1", "waarde": "=12"}]},
                   {"invoer": "13", "uitkomst": "2", "oordeel": "open"}]}},
              {"id": "r2", "naam": "oud", "status": "vervangen", "begrippen": {},
               "inhoud": {"gevallen": [], "voorbeelden": [{"invoer": "1", "uitkomst": "1", "oordeel": "juist"}]}}]
    gevallen = validatiegevallen.regelgevallen(regels)
    assert [(g["soort"], g["id"], g["nr"], g["goedgekeurd"]) for g in gevallen] == [("regel", "r1", 1, True)]
    assert gevallen[0]["waarden"] == [{"begrip": "aantal", "waarde": "=12"}]
    rijen = list(csv.reader(io.StringIO(validatiegevallen.csv_export({"gevallen": gevallen}).decode("utf-8-sig"))))
    assert rijen[0] == list(validatiegevallen.KOLOMMEN)
    assert rijen[1][rijen[0].index("waarden")] == "aantal==12"
    assert rijen[1][rijen[0].index("naam")] == "'=bepalen x"         # de formuleverdediging van de exports


async def test_de_route_geeft_json_en_csv(client):
    # Een beoordeeld voorbeeld bij een begrip is geen validatiegeval (besluit gebruiker 17 dec 2026): dat toetst de
    # definitie en hoort bij het begrip. Alleen de voorbeeldreeksen van regels tellen (test_regel_rekenen).
    wg, ids = await _opzet(client)
    b = await _begrip(client, wg, "termijnbedrag", ids["var"])
    inhoud = {**b["inhoud"], "voorbeelden": [{"tekst": "100 euro per maand", "oordeel": "wel"}]}
    r = await client.patch(f"{WG}/{wg['id']}/begrippen/{b['id']}", json={"verwachte_revisie": b["revisie"], "inhoud": inhoud})
    assert r.status_code == 200, r.text
    doc = (await client.get(f"{WG}/{wg['id']}/validatiegevallen")).json()
    assert doc["schema"] == "validatiegevallen-v2" and doc["telling"] == {"totaal": 0, "goedgekeurd": 0}
    assert doc["gevallen"] == []
    r = await client.get(f"{WG}/{wg['id']}/validatiegevallen?formaat=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert 'filename="validatiegevallen-' in r.headers["content-disposition"]
    r = await client.get(f"{WG}/{wg['id']}/validatiegevallen?download=true")
    assert json.loads(r.content)["telling"]["totaal"] == 0 and "attachment" in r.headers["content-disposition"]
    assert (await client.get(f"{WG}/bestaat-niet/validatiegevallen")).status_code == 404
