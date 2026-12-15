"""Akkoord op een voorstel van Lex (spoor D, fase D): uit een voorstel in één handeling een begrip met
beoordeelde koppelingen, geaccordeerd als de poort het toelaat – zonder leeg formulier."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app import annotatie_v2_store as store, begrip_projectie, begrip_store, begrippen_run_store, db
from app.annotatie_v2_contracts import Beslissing
from gedeelde_bron import ART, ONE, snapshot
from test_begrippen_runs import _annoteer, _groep, _start, _uitkomst, _werkgebied
from gedeelde_bron import client, database, graaf, snapshot2  # noqa: F401

LID1 = "Artikel 9 · Lid 1 – Wet"


async def _keur_goed(*element_ids: str) -> None:
    """Een jurist keurt de annotaties goed (de poort vraagt dat voor dragende passages)."""
    for eid in element_ids:
        d = await store.detail(eid)
        iri = d["element"]["eigenaar_iri"]
        snap = snapshot() if iri.startswith(ART) else snapshot2()
        await store.beslis(eid, Beslissing(type="approve", snapshot_id=d["snapshot_id"],
                                           verwachte_revisies={iri: d["laag"]["revisie"]}), snap, "jurist")


async def _voorstel(client, groepen, **extra):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    r = await _uitkomst(client, wg, run, groepen(ids), **extra)
    assert r.status_code == 200, r.text
    return ids, wg, run


def _alfa(ids, **extra):
    return [_groep("Gaaa111", [ids["alfa1"], ids["alfa2"]], **extra)]


TOELICHTING = "Alleen de alfa uit de eerste bepaling."
#: Zonder voorbeeld is een begrip niet te accorderen (besluit gebruiker 15 dec 2026).
VB = {"voorbeelden": [{"tekst": "De alfa uit de eerste bepaling valt eronder.", "oordeel": "wel"}]}


async def _akkoord(client, wg, **body):
    return await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/akkoord", json={"naam": "Alfa", "reden": "Getoetst", **body})


async def _groepen(client, wg) -> dict:
    return {g["id"]: g for g in (await client.get(f"/v1/werkgebieden/{wg['id']}/groepen")).json()["groepen"]}


async def test_akkoord_accordeert_meteen_als_de_poort_het_toelaat(client):
    ids, wg, _ = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1))
    await _keur_goed(ids["alfa1"], ids["alfa2"])
    g = (await _groepen(client, wg))["Gaaa111"]
    # De vindplaatsregel is geen toelichting: die vult de jurist in (S6).
    assert g["poort_vooraf"] == {"mag": False, "redenen": ["De toelichting ontbreekt.", "Er is nog geen voorbeeld."]}
    assert all(x["annotatie_beoordeeld"] for x in g["leden"])

    r = await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={"context": TOELICHTING, **VB})
    assert r.status_code == 201, r.text
    uit = r.json()
    b = uit["begrip"]
    assert (uit["geaccordeerd"], b["status"], b["revisie"]) == (True, "geaccordeerd", 2)
    assert b["inhoud"]["definitie_herkomst"] == "letterlijk"
    # Zonder kaart: de context komt uit de vindplaatsen, zoals de concept-kaart hem zou schrijven.
    assert b["inhoud"]["context"] == TOELICHTING
    assert {k["beoordeling"] for k in b["koppelingen"]} == {"akkoord"}
    assert all(k["beoordeeld_door"] == b["aangemaakt_door"] for k in b["koppelingen"])
    g = (await _groepen(client, wg))["Gaaa111"]
    assert (g["besluit"], g["begrip_id"], g["poort_vooraf"]) == ("overgenomen", b["id"], None)
    regels = [x for x in (await client.get(f"/v1/werkgebieden/{wg['id']}/audit")).json()["audit"]
              if x["actie"] == "groep-akkoord"]
    assert len(regels) == 1 and regels[0]["detail"]["geaccordeerd"] is True


async def test_de_letterlijke_definitie_van_een_groep_houdt_haar_onderbouwing(client):
    """Spoor M: ook langs het akkoord op een groep blijft zichtbaar waarop de definitie rust, en de
    projectie maakt de bron een `dct:source` met de rol definitieonderbouwing."""
    ids, wg, run = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1,
                                                              definitie_bron_iri=ONE))
    await _keur_goed(ids["alfa1"], ids["alfa2"])
    b = (await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={"context": TOELICHTING, **VB})).json()["begrip"]
    assert b["status"] == "geaccordeerd"                     # accorderen raakt de definitie niet
    o = b["definitie_onderbouwing"]
    assert (o["groep_id"], o["run_id"], o["herkomst"]) == ("Gaaa111", run["id"], "letterlijk")
    assert (o["definitie_bron_iri"], o["definitie_vindplaats"], o["fragmenten"]) == (ONE, LID1, [])
    async with db.get_engine().connect() as conn:
        inv = await begrip_projectie.invoer(conn, wg["id"])
    assert next(x for x in inv["begrippen"] if x["id"] == b["id"])["onderbouwing"] == [ONE]


async def test_een_aangepaste_definitie_houdt_haar_onderbouwing_en_zegt_dat(client):
    _, wg, _ = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1,
                                                          definitie_bron_iri=ONE))
    b = (await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={"definitie": "Een eigen definitie."})).json()
    o = b["begrip"]["definitie_onderbouwing"]                # S8: de bronnen blijven, de tekst is niet meer die van hen
    assert o["aangepast"] is True and o["definitie_bron_iri"] == ONE
    # Een andere aanpassing laat de definitie, en dus haar onderbouwing, staan.
    _, wg, _ = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1,
                                                          definitie_bron_iri=ONE))
    b = (await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={"context": "Eigen toelichting.", **VB})).json()
    assert b["begrip"]["definitie_onderbouwing"]["definitie_bron_iri"] == ONE
    assert b["begrip"]["definitie_onderbouwing"]["aangepast"] is False


async def test_onbeoordeelde_annotaties_laten_een_concept_achter_dat_later_kan(client):
    ids, wg, _ = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1))
    g = (await _groepen(client, wg))["Gaaa111"]
    assert g["poort_vooraf"]["mag"] is False
    assert g["poort_vooraf"]["redenen"] == ["De toelichting ontbreekt.", "Er is nog geen voorbeeld.",
                                            "2 dragende annotaties zijn nog niet door een jurist beoordeeld."]

    uit = (await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={"context": TOELICHTING, **VB})).json()
    assert (uit["geaccordeerd"], uit["begrip"]["status"]) == (False, "concept")
    assert uit["poort"]["redenen"] == g["poort_vooraf"]["redenen"][2:]   # toelichting en voorbeeld gaven we mee
    # De jurist keurt de annotaties goed ("Annotatie akkoord"), daarna lukt accorderen.
    await _keur_goed(ids["alfa1"], ids["alfa2"])
    b = uit["begrip"]
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}/accorderen",
                          json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "geaccordeerd"


async def test_zonder_definitie_een_concept_en_met_eigen_definitie_geformuleerd(client):
    ids, wg, _ = await _voorstel(client, _alfa)
    await _keur_goed(ids["alfa1"], ids["alfa2"])
    assert (await _groepen(client, wg))["Gaaa111"]["poort_vooraf"]["redenen"][:1] == ["Er is nog geen definitie."]
    uit = (await _akkoord(client, wg, groep_ids=["Gaaa111"], element_ids=[ids["alfa1"]],
                          aanpassing={"definitie": "de eerste van twee", "context": TOELICHTING, **VB})).json()
    b = uit["begrip"]
    assert uit["geaccordeerd"] is True
    assert (b["inhoud"]["definitie"], b["inhoud"]["definitie_herkomst"]) == ("de eerste van twee", "geformuleerd")
    # Splitsen: de andere passage blijft als voorstel staan.
    g = (await _groepen(client, wg))["Gaaa111"]
    assert (g["besluit"], [x["element_id"] for x in g["leden"]], g["afgehandeld"]) == ("open", [ids["alfa2"]], 1)


async def test_een_aangepaste_letterlijke_definitie_is_niet_meer_letterlijk(client):
    _, wg, _ = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1))
    # Letterlijk kiezen bestaat niet meer (spoor I1): wat de client meestuurt, telt niet.
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={
        "definitie": "Alfa en meer", "definitie_herkomst": "letterlijk", "context": "Eigen"})
    assert r.status_code == 201, r.text
    inhoud = r.json()["begrip"]["inhoud"]
    assert (inhoud["definitie_herkomst"], inhoud["definitie_door"], inhoud["context"]) == (
        "geformuleerd", "analist", "Eigen")
    assert "onderbouwing" not in inhoud


async def test_een_ongewijzigde_brondefinitie_blijft_letterlijk(client):
    _, wg, _ = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1))
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={"definitie": "Alfa Alfa"})
    assert r.status_code == 201, r.text
    assert r.json()["begrip"]["inhoud"]["definitie_herkomst"] == "letterlijk"


async def test_een_tweede_akkoord_noemt_het_begrip(client):
    _, wg, _ = await _voorstel(client, _alfa)
    eerste = (await _akkoord(client, wg, groep_ids=["Gaaa111"])).json()["begrip"]
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"])
    assert r.status_code == 409
    assert r.json()["detail"]["begrippen"] == {"Gaaa111": eerste["id"]}


async def test_combineren_met_de_definitie_van_een_gekozen_groep(client):
    ids, wg, _ = await _voorstel(client, lambda ids: [
        _groep("Gaaa111", [ids["alfa1"], ids["alfa2"]], definitie="Alfa Alfa", definitie_vindplaats=LID1),
        _groep("Gbbb222", [ids["beta"], ids["awr"]], naam="beta", definitie="Beta", definitie_vindplaats="Lid 2")])
    base = {"groep_ids": ["Gaaa111", "Gbbb222"], "naam": "Samen"}
    assert (await _akkoord(client, wg, **base, definitie_van="Gccc333")).status_code == 422
    # Twee definities en geen keuze: er gaat er geen mee.
    r = await _akkoord(client, wg, **base, element_ids=[ids["alfa1"], ids["beta"]])
    assert r.json()["begrip"]["inhoud"].get("definitie", "") == ""
    r = await _akkoord(client, wg, **base, element_ids=[ids["alfa2"], ids["awr"]], definitie_van="Gbbb222")
    assert r.status_code == 201, r.text
    assert r.json()["begrip"]["inhoud"]["definitie"] == "Beta"
    assert {g["besluit"] for g in (await _groepen(client, wg)).values()} == {"overgenomen"}


async def test_samen_bij_een_twijfelvraag_beantwoordt_de_vraag(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, _alfa(ids), vragen=[{"kandidaat_id": "P1", "van": ids["alfa1"], "naar": ids["beta"]}])
    body = {"groep_ids": ["Gaaa111"], "element_ids": [ids["alfa1"], ids["alfa2"], ids["beta"]]}
    assert (await _akkoord(client, wg, **body, kandidaat_id="P9")).status_code == 404
    r = await _akkoord(client, wg, **body, kandidaat_id="P1")
    assert r.status_code == 201, r.text
    run = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}")).json()
    assert run["vragen_besluiten"]["P1"]["antwoord"] == "samen"


async def test_een_begrip_van_een_term_beantwoordt_al_zijn_vragen(client):
    """Spoor H4, de termpagina: één akkoord over de gekozen groepen zet elke twijfelvraag ertussen op
    *samen*; een vraag naar een passage buiten de keuze kan niet mee."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    await _uitkomst(client, wg, run, _alfa(ids), vragen=[
        {"kandidaat_id": "P1", "van": ids["alfa1"], "naar": ids["beta"]},
        {"kandidaat_id": "P2", "van": ids["alfa2"], "naar": ids["beta"]},
        {"kandidaat_id": "P3", "van": ids["alfa1"], "naar": ids["awr"]}])
    body = {"groep_ids": ["Gaaa111"], "element_ids": [ids["alfa1"], ids["alfa2"], ids["beta"]]}
    r = await _akkoord(client, wg, **body, kandidaat_ids=["P1", "P3"])
    assert r.status_code == 422 and r.json()["detail"]["vragen"] == ["P3"]
    assert (await _akkoord(client, wg, **body, kandidaat_ids=["P9"])).status_code == 404
    r = await _akkoord(client, wg, **body, kandidaat_ids=["P1", "P2"])
    assert r.status_code == 201, r.text
    run = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen-runs/{run['id']}")).json()
    assert {k: v["antwoord"] for k, v in run["vragen_besluiten"].items()} == {"P1": "samen", "P2": "samen"}


async def test_een_fout_halverwege_laat_niets_achter(client, monkeypatch):
    _, wg, _ = await _voorstel(client, _alfa)

    async def stuk(*args, **kwargs):
        raise RuntimeError("stroomstoring")
    monkeypatch.setattr(begrip_store, "accordeer_in", stuk)
    with pytest.raises(RuntimeError):
        await _akkoord(client, wg, groep_ids=["Gaaa111"])
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["begrippen"] == []
    g = (await _groepen(client, wg))["Gaaa111"]
    assert (g["besluit"], g["afgehandeld"]) == ("open", 0)


async def test_koppelen_vanuit_de_review_houdt_een_begrip_geaccordeerd(client):
    ids, wg, _ = await _voorstel(client, lambda ids: [
        _groep("Gaaa111", [ids["alfa1"], ids["alfa2"]], definitie="Alfa Alfa", definitie_vindplaats=LID1),
        _groep("Gbbb222", [ids["beta"], ids["awr"]], naam="beta")])
    await _keur_goed(ids["alfa1"], ids["alfa2"], ids["beta"])
    b = (await _akkoord(client, wg, groep_ids=["Gaaa111"], aanpassing={"context": TOELICHTING, **VB})).json()["begrip"]
    assert b["status"] == "geaccordeerd"
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/groepen/Gbbb222/koppelen",
                          json={"begrip_id": b["id"], "element_ids": [ids["beta"]], "akkoord": True})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "geaccordeerd"
    assert {k["beoordeling"] for k in r.json()["koppelingen"]} == {"akkoord"}
    g = (await _groepen(client, wg))["Gbbb222"]
    assert (g["besluit"], [x["element_id"] for x in g["leden"]]) == ("open", [ids["awr"]])


def test_de_context_volgt_de_concept_kaart_van_graph_qa():
    """`context_uit` is de tweeling van graph-qa `kaart._context`: dezelfde zin, met of zonder kaart."""
    bron = (Path(__file__).resolve().parents[2] / "tools" / "graph-qa" / "agent" / "begrippen_pipeline"
            / "kaart.py").read_text()
    assert 'zin = "Komt voor in " + "; ".join(plekken) + "."' in bron
    assert re.search(r'zin \+= f" Wettelijke definitie in \{definitie_vindplaats\}\."', bron)
    manifest = {"formuleringen": [{"element_id": "a", "bron_iri": "x"}, {"element_id": "b", "bron_iri": "y"},
                                  {"element_id": "c", "bron_iri": "x"}],
                "bronnen": [{"bron_iri": "x", "label": "Lid 1"}, {"bron_iri": "y", "label": ""}]}
    assert begrippen_run_store.context_uit(manifest, ["a", "b", "c"], "Lid 3") == \
        "Komt voor in Lid 1; y. Wettelijke definitie in Lid 3."


async def test_een_akkoord_zonder_reden_accordeert_als_de_poort_het_toelaat(client):
    """De reden is optioneel (besluit gebruiker 10 dec 2026): de poort beslist, niet een leeg veld."""
    ids, wg, _ = await _voorstel(client, lambda ids: _alfa(ids, definitie="Alfa Alfa", definitie_vindplaats=LID1))
    await _keur_goed(ids["alfa1"], ids["alfa2"])
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"], reden="  ", aanpassing={"context": TOELICHTING, **VB})
    assert r.status_code == 201, r.text
    assert r.json()["poort"]["mag"] is True, r.json()["poort"]
    assert r.json()["geaccordeerd"] is True
    assert r.json()["begrip"]["status"] == "geaccordeerd"


async def test_een_waarde_landt_bij_het_akkoord_met_de_rol_waarde(client):
    """Bundel 2, stap 5 (plan begrippen-uit-markeringen S3): een waarde in dezelfde bepaling landt bij het begrip met de
    rol `waarde`; ze draagt het niet, dus de poort en de klasse blijven die van de duiding."""
    ids, wg, _ = await _voorstel(client, lambda ids: [_groep("Gaaa111", [ids["alfa1"]], waarden=[ids["alfa2"]])])
    g = (await _groepen(client, wg))["Gaaa111"]
    assert [w["element_id"] for w in g["waarden"]] == [ids["alfa2"]]
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"])
    assert r.status_code == 201, r.text
    rollen = {k["element_id"]: k["rol"] for k in r.json()["begrip"]["koppelingen"]}
    assert rollen == {ids["alfa1"]: "duiding", ids["alfa2"]: "waarde"}


async def test_een_onbekende_waarde_in_de_uitkomst_is_een_fout(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg)
    r = await _uitkomst(client, wg, run, [_groep("Gaaa111", [ids["alfa1"]], waarden=["onbekend"])])
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "onbekend_element"


async def test_een_gelijke_naam_wordt_koppelen_aan_het_bestaande_begrip(client):
    """Bundel 2, stap 2: heet een voorstel precies zoals een bestaand begrip, dan is het voorstel "koppel aan". Groen bij
    dezelfde klasse en zonder tegenbewijs, anders geel."""
    ids, wg, _ = await _voorstel(client, lambda ids: [
        _groep("Gaaa111", [ids["alfa1"]], naam="Alfa"), _groep("Gbbb222", [ids["alfa2"]], naam="alfa"),
        {**_groep("Gccc333", [ids["beta"]], naam="Alfa"), "aandacht": "geel"}])
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"])
    assert r.status_code == 201, r.text
    bid = r.json()["begrip"]["id"]
    groepen = await _groepen(client, wg)
    assert groepen["Gaaa111"]["hergebruik"] is None or groepen["Gaaa111"]["besluit"] == "overgenomen"
    h = groepen["Gbbb222"]["hergebruik"]
    assert (h["begrip_id"], h["aandacht"], h["generiek"]) == (bid, "groen", False)
    assert groepen["Gccc333"]["hergebruik"]["aandacht"] == "geel"


def _hergebruik_van(naam, aandacht, klassen, begrip_klasse, kader="werkgebied"):
    from types import SimpleNamespace
    x = SimpleNamespace(voorstel={"naam": naam}, aandacht=aandacht, conflicten=[])
    passages = {f"e{i}": {"jas_klasse": kl} for i, kl in enumerate(klassen)}
    begrip = {"id": "b1", "status": "concept", "kader": kader, "inhoud": {"naam": naam.upper()},
              "klasse": {"klasse": begrip_klasse}}
    return begrippen_run_store._hergebruik(x, list(passages), passages, [begrip])


def test_hergebruik_vergelijkt_de_klasse_zoals_klasse_van():
    """Review bundel 2: bij gelijke stand telt de JAS-volgorde (zoals `begrip_store.klasse_van`), een generiek begrip
    met dezelfde klasse is groen, en een begrip zonder klasse is geel met een eigen reden."""
    from app.jas_klassen import JAS_KLASSEN_VOLGORDE
    eerste, tweede = JAS_KLASSEN_VOLGORDE[0], JAS_KLASSEN_VOLGORDE[1]
    h = _hergebruik_van("alfa", "groen", [tweede, eerste], eerste, kader="generiek")
    assert (h["aandacht"], h["generiek"], h["reden"]) == ("groen", True, "")
    h = _hergebruik_van("alfa", "groen", [eerste], "")
    assert h["aandacht"] == "geel" and "nog niet bekend" in h["reden"]
    assert _hergebruik_van("alfa", "groen", [eerste], tweede)["reden"] == "Het begrip draagt een andere klasse."
    assert "tegenbewijs" in _hergebruik_van("alfa", "geel", [eerste], eerste)["reden"]


async def test_een_generiek_begrip_buiten_het_werkgebied_draagt_zijn_klasse(client):
    """Review bundel 2: `generieke_buiten` geeft de klasse mee, anders is hergebruik van een generiek begrip altijd geel."""
    from test_begrippen_generiek import _nieuw, generiek
    _, _, g = await generiek(client)
    ander = await _nieuw(client, "Ander")
    buiten = await begrip_store.generieke_buiten(ander["id"])
    assert [b["id"] for b in buiten] == [g["id"]]
    assert buiten[0]["klasse"]["klasse"] == g["klasse"]["klasse"] != ""


async def test_bij_splitsen_gaat_een_waarde_naar_haar_anker(client):
    """Review bundel 2: een waarde gaat alleen mee met het begrip waarvan haar anker gekozen is (`waarde_bij`)."""
    ids, wg, _ = await _voorstel(client, lambda ids: [_groep(
        "Gaaa111", [ids["alfa1"], ids["alfa2"]], waarden=[ids["beta"]], waarde_bij={ids["beta"]: ids["alfa2"]})])
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"], element_ids=[ids["alfa1"]])
    assert r.status_code == 201, r.text
    assert {k["rol"] for k in r.json()["begrip"]["koppelingen"]} == {"duiding"}
    r = await _akkoord(client, wg, groep_ids=["Gaaa111"], element_ids=[ids["alfa2"]], naam="Alfa twee")
    assert r.status_code == 201, r.text
    rollen = {k["element_id"]: k["rol"] for k in r.json()["begrip"]["koppelingen"]}
    assert rollen == {ids["alfa2"]: "duiding", ids["beta"]: "waarde"}


async def test_een_storing_bij_de_waarden_is_geen_akkoord_zonder_waarden(monkeypatch):
    """Review bundel 2: alleen een waarde buiten de inventaris (422) laat het akkoord zonder waarden doorgaan; een
    storing van de graaf (503) breekt het af."""
    from types import SimpleNamespace
    from fastapi import HTTPException

    async def stuk(*args, **kwargs):
        raise HTTPException(503, "graaf weg")
    monkeypatch.setattr(begrip_store, "bewijzen", stuk)
    rij = SimpleNamespace(voorstel={"waarden": ["w1"]})
    with pytest.raises(HTTPException):
        await begrippen_run_store._waarden_bewijs({}, [rij], ["e1"], None)

    async def buiten(*args, **kwargs):
        raise HTTPException(422, "buiten")
    monkeypatch.setattr(begrip_store, "bewijzen", buiten)
    assert await begrippen_run_store._waarden_bewijs({}, [rij], ["e1"], None) == {}
