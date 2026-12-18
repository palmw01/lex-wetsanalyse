"""Afleidingsregels in de api (ADR-021, contract v2): termen in plaats van tekst, de smalle poort met codes, het oordeel
per voorbeeld (open, ja, nee), passages, revisies, opvolging, open punten, de hiërarchie, parameterwaarden, het wissen met
het werkgebied en het wissen van de regels van vóór ADR-021."""
from __future__ import annotations

from sqlalchemy import func, select

from app import annotatie_v2_store as store, db, regels as regels_router
from app.annotatie_v2_contracts import Beslissing
from gedeelde_bron import ART, ONE, TWO, element, request, snapshot
from gedeelde_bron import _bron, _nieuw, client, database, graaf  # noqa: F401

DEF = {"definitie": "Een definitie.", "context": "Een toelichting.",
       "voorbeelden": [{"tekst": "Een voorbeeld.", "oordeel": "wel"}]}


def _als(el: dict, klasse: str) -> dict:
    return {**el, "klasse": klasse}


async def _annoteer() -> dict[str, str]:
    """Lid 1 ("😀 Alfa Alfa"): een Afleidingsregel en een Variabele; lid 2 ("Beta"): een Rechtssubject."""
    snap = snapshot()
    uit = await store.batch(request(snap, [_als(element(snap, ONE, 2, 6), "Afleidingsregel"),
                                           _als(element(snap, ONE, 7, 11), "Variabele en variabelewaarde"),
                                           element(snap, TWO, 0, 4)]), snap, "lex")
    per = {(e["klasse"]): e["id"] for e in uit["elementen"]}
    return {"ar": per["Afleidingsregel"], "var": per["Variabele en variabelewaarde"], "rs": per["Rechtssubject"]}


async def _keur_goed(eid: str):
    snap = snapshot()
    view = await store.weergave(snap)
    revs = {l["bron_iri"]: l["revisie"] for l in view["lagen"]}
    await store.beslis(eid, Beslissing(type="approve", snapshot_id=snap["snapshot_id"], verwachte_revisies=revs),
                       snap, "jurist-a")


async def _begrip(client, wg, naam, eid=None, rol="duiding", waardebereik=None) -> dict:
    extra = {"waardebereik": waardebereik} if waardebereik else {}
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen",
                          json={"inhoud": {"naam": naam, **DEF, **extra}, "element_ids": [eid] if eid else [], "rol": rol})
    assert r.status_code == 201, r.text
    return r.json()


async def _accordeer_begrip(client, wg, b):
    url = f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}"
    for k in b["koppelingen"]:
        b = (await client.patch(f"{url}/koppelingen/{k['id']}",
                                json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    r = await client.post(f"{url}/accorderen", json={"verwachte_revisie": b["revisie"], "reden": "Getoetst"})
    assert r.status_code == 200, r.text


async def _opzet(client):
    ids = await _annoteer()
    wg = await _nieuw(client)
    wg = (await _bron(client, wg, bron_iri=ART))["werkgebied"]
    begrippen = {"regel": await _begrip(client, wg, "bepalen termijnbedrag", ids["ar"]),
                 "uit": await _begrip(client, wg, "termijnbedrag", ids["var"], waardebereik={"soort": "bedrag"}),
                 "in": await _begrip(client, wg, "aantal termijnen", ids["rs"], waardebereik={"soort": "aantal"})}
    return wg, ids, begrippen


def b_(begrip: dict) -> dict:
    return {"soort": "begrip", "begrip_id": begrip["id"]}


def _inhoud(begrippen, **extra) -> dict:
    """Het termijnbedrag is 1200 gedeeld door het aantal termijnen."""
    return {"soort": "rekenregel", "regelbegrip_id": begrippen["regel"]["id"], "uitvoer_begrip_id": begrippen["uit"]["id"],
            "lidwoord": "het",
            "gevallen": [{"uitkomst": [{"soort": "waarde", "waarde": "1200"}, {"soort": "woord", "woord": "gedeeld_door"},
                                       b_(begrippen["in"])]}], **extra}


def _url(wg, *rest) -> str:
    return "/".join([f"/v1/werkgebieden/{wg['id']}/regels", *rest])


async def _maak(client, wg, inhoud, element_ids, **extra) -> dict:
    r = await client.post(_url(wg), json={"inhoud": inhoud, "element_ids": element_ids, **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def _patch(client, wg, regel, inhoud) -> dict:
    r = await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"], "inhoud": inhoud})
    assert r.status_code == 200, r.text
    return r.json()


async def _oordeel(client, wg, regel, nr=1, oordeel="ja", **extra) -> dict:
    r = await client.post(_url(wg, regel["id"], "voorbeelden", str(nr), "oordeel"),
                          json={"verwachte_revisie": regel["revisie"], "oordeel": oordeel, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _codes(regel) -> list[str]:
    return [x["code"] for x in regel["poort"]["redenen"]]


async def _klaar(client, wg, ids, b) -> dict:
    """Een regel die door de poort mag: begrippen geaccordeerd, een voorbeeld op ja."""
    for eid in ids.values():
        await _keur_goed(eid)
    for x in b.values():
        await _accordeer_begrip(client, wg, (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{x['id']}")).json())
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    vb = [{"waarden": [{"begrip_id": b["in"]["id"], "waarde": "12"}], "uitvoer": "100"}]
    regel = await _oordeel(client, wg, await _patch(client, wg, regel, _inhoud(b, voorbeelden=vb)))
    assert regel["poort"]["mag"], regel["poort"]
    return regel


async def _accordeer(client, wg, regel) -> dict:
    r = await client.post(_url(wg, regel["id"], "accorderen"), json={"verwachte_revisie": regel["revisie"], "reden": ""})
    assert r.status_code == 200, r.text
    return r.json()


async def test_een_regel_noemt_alleen_bestaande_begrippen_en_rust_op_een_passage(client):
    wg, ids, b = await _opzet(client)
    r = await client.post(_url(wg), json={"inhoud": _inhoud(b, uitvoer_begrip_id="bestaat-niet"), "element_ids": [ids["ar"]]})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "begrip_onbekend"
    r = await client.post(_url(wg), json={"inhoud": _inhoud(b), "element_ids": []})
    assert r.status_code == 422
    # De uitvoer is geen invoer: het contract weigert hem in de termen.
    zelf = _inhoud(b, gevallen=[{"uitkomst": [b_(b["uit"])]}])
    assert (await client.post(_url(wg), json={"inhoud": zelf, "element_ids": [ids["ar"]]})).status_code == 422
    # Een woord buiten het register bestaat niet.
    vreemd = _inhoud(b, gevallen=[{"uitkomst": [{"soort": "woord", "woord": "wortel"}]}])
    assert (await client.post(_url(wg), json={"inhoud": vreemd, "element_ids": [ids["ar"]]})).status_code == 422


async def test_lex_maakt_geen_regel(client, monkeypatch):
    wg, ids, b = await _opzet(client)
    monkeypatch.setattr(regels_router, "AGENT_CLIENT", "anonymous")
    r = await client.post(_url(wg), json={"inhoud": _inhoud(b), "element_ids": [ids["ar"]]})
    assert r.status_code == 403 and r.json()["detail"]["fout"] == "alleen_voorstellen"


async def test_van_aanmaken_tot_accorderen(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"], ids["rs"]], herkomst="lex")
    assert (regel["status"], regel["revisie"], regel["herkomst"]) == ("concept", 1, "lex")
    assert regel["naam"] == "bepalen termijnbedrag" and regel["uitvoer"] == "termijnbedrag"
    assert regel["regeltekst"]["tekst"] == "Het termijnbedrag moet berekend worden als 1200 gedeeld door aantal termijnen."
    assert regel["regeltekst"]["markdown"] == ("Het _termijnbedrag_ moet berekend worden als 1200 **gedeeld door** "
                                               "_aantal termijnen_.")
    assert regel["afgeleid"] == {"invoer": [b["in"]["id"]], "parameters": [], "operatoren": []}
    assert sorted(d["tekst"] for d in regel["passages"]) == ["Alfa", "Beta"]
    assert {(d["klasse"], d["beoordeling"], d["actueel"]) for d in regel["passages"]} >= {("Afleidingsregel", "open", True)}
    # De smalle poort: alleen de begrippen houden tegen; een open passage is een signaal.
    assert _codes(regel) == ["begrip_niet_geaccordeerd"]
    assert regel["poort"]["redenen"][0]["melding"] == ("Nog niet geaccordeerd: bepalen termijnbedrag, termijnbedrag, "
                                                       "aantal termijnen.")
    assert [s["code"] for s in regel["signalen"]] == ["passage_open"]
    r = await client.post(_url(wg, regel["id"], "accorderen"), json={"verwachte_revisie": 1, "reden": "Getoetst"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "poort"

    regel = await _accordeer(client, wg, await _klaar(client, wg, ids, b))
    assert (regel["status"], regel["geaccordeerd_door"]) == ("geaccordeerd", "jurist-a")
    # Gevalideerd: geaccordeerd, en het ene geval heeft een voorbeeld op ja.
    assert regel["stand"]["status"] == "gevalideerd"
    assert regel["voorspellingen"] == [{"nr": 1, "uitvoer": "100", "kan": True, "reden": "", "wijkt_af": None}]

    # Een wijziging maakt hem weer een concept en zet het oordeel van een geraakt voorbeeld terug; oud is 412.
    r = await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": 1, "inhoud": regel["inhoud"]})
    assert r.status_code == 412
    anders = {**regel["inhoud"], "gevallen": [{"uitkomst": [{"soort": "waarde", "waarde": "600"},
                                                            {"soort": "woord", "woord": "gedeeld_door"}, b_(b["in"])]}]}
    regel = await _patch(client, wg, regel, anders)
    assert regel["status"] == "concept" and regel["inhoud"]["voorbeelden"][0]["oordeel"] == "open"
    assert regel["voorspellingen"][0]["wijkt_af"] == "Lex rekent 50; het voorbeeld voorspelt 100."
    assert "voorspelling_wijkt_af" in [s["code"] for s in regel["signalen"]]

    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert revs[-1]["actie"] == "regel-aangemaakt" and revs[0]["actie"] == "regel-gewijzigd"
    async with db.get_engine().connect() as conn:
        acties = (await conn.execute(select(db.werkgebied_audit.c.actie).where(
            db.werkgebied_audit.c.werkgebied_id == wg["id"]))).scalars().all()
    assert {"regel-aangemaakt", "regel-gewijzigd", "regel-geaccordeerd"} <= set(acties)


async def test_een_voorbeeld_op_nee_houdt_tegen(client):
    wg, ids, b = await _opzet(client)
    regel = await _klaar(client, wg, ids, b)
    regel = await _oordeel(client, wg, regel, oordeel="nee", toelichting="Het is 99, door afronding.")
    assert _codes(regel) == ["voorbeeld_nee"]
    assert regel["inhoud"]["voorbeelden"][0]["toelichting"] == "Het is 99, door afronding."
    assert regel["inhoud"]["voorbeelden"][0]["beoordeeld_door"] == "jurist-a"
    regel = await _oordeel(client, wg, regel, oordeel="open")
    assert regel["poort"]["mag"] and regel["inhoud"]["voorbeelden"][0]["beoordeeld_door"] in ("", None)
    r = await client.post(_url(wg, regel["id"], "voorbeelden", "9", "oordeel"),
                          json={"verwachte_revisie": regel["revisie"], "oordeel": "ja"})
    assert r.status_code == 404
    r = await client.post(_url(wg, regel["id"], "voorbeelden", "1", "oordeel"),
                          json={"verwachte_revisie": regel["revisie"], "oordeel": "juist"})
    assert r.status_code == 422


async def test_een_lege_uitkomst_en_een_beslisregel(client):
    wg, ids, b = await _opzet(client)
    leeg = await _maak(client, wg, _inhoud(b, gevallen=[{"label": "a"}, {"label": "b"}]), [ids["ar"]])
    # Een lege uitkomst houdt het accorderen tegen: een regel moet kloppen.
    assert next(x for x in leeg["poort"]["redenen"] if x["code"] == "uitkomst_ontbreekt")["melding"] == \
        "Nog geen uitkomst bij de gevallen “a” en “b”."
    # Een beslisregel met onderwerp mag zonder uitkomst: dan heeft het onderwerp de uitvoer.
    besl = await _maak(client, wg, _inhoud(b, soort="beslisregel", onderwerp_begrip_id=b["in"]["id"],
                                           gevallen=[{}]), [ids["ar"]])
    assert "uitkomst_ontbreekt" not in _codes(besl)
    assert besl["regeltekst"]["tekst"] == "Een aantal termijnen heeft termijnbedrag."


async def test_passages_koppelen_beoordelen_en_ontkoppelen(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    r = await client.post(_url(wg, regel["id"], "passages"),
                          json={"verwachte_revisie": regel["revisie"], "element_ids": [ids["rs"], ids["ar"]]})
    assert r.status_code == 200, r.text
    regel = r.json()
    assert [p["element_id"] for p in regel["passages"]] == [ids["ar"], ids["rs"]]
    eerste, tweede = (p["koppeling_id"] for p in regel["passages"])
    # Al gekoppeld: geen nieuwe revisie.
    zelfde = (await client.post(_url(wg, regel["id"], "passages"),
                                json={"verwachte_revisie": regel["revisie"], "element_ids": [ids["rs"]]})).json()
    assert zelfde["revisie"] == regel["revisie"]
    # In bulk beoordelen; een onbekende passage maakt het geheel een 404.
    r = await client.post(_url(wg, regel["id"], "passages", "beoordelen"), json={
        "verwachte_revisie": regel["revisie"], "koppeling_ids": [eerste, "bestaat-niet"], "beoordeling": "afgewezen"})
    assert r.status_code == 404 and r.json()["detail"]["koppeling_ids"] == ["bestaat-niet"]
    r = await client.post(_url(wg, regel["id"], "passages", "beoordelen"), json={
        "verwachte_revisie": regel["revisie"], "koppeling_ids": [eerste, eerste], "beoordeling": "akkoord"})
    assert r.status_code == 422
    regel = (await client.post(_url(wg, regel["id"], "passages", "beoordelen"), json={
        "verwachte_revisie": regel["revisie"], "koppeling_ids": [eerste, tweede], "beoordeling": "afgewezen"})).json()
    assert {p["beoordeling"] for p in regel["passages"]} == {"afgewezen"}
    assert "geen_passage" in _codes(regel)
    nogmaals = (await client.post(_url(wg, regel["id"], "passages", "beoordelen"), json={
        "verwachte_revisie": regel["revisie"], "koppeling_ids": [eerste], "beoordeling": "afgewezen"})).json()
    assert nogmaals["revisie"] == regel["revisie"]
    # Ontkoppelen; de laatste passage blijft.
    r = await client.delete(_url(wg, regel["id"], "passages", tweede), params={"verwachte_revisie": regel["revisie"]})
    assert r.status_code == 200, r.text
    regel = r.json()
    assert [p["koppeling_id"] for p in regel["passages"]] == [eerste]
    r = await client.delete(_url(wg, regel["id"], "passages", eerste), params={"verwachte_revisie": regel["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "laatste_passage"
    r = await client.delete(_url(wg, regel["id"], "passages", "weg"), params={"verwachte_revisie": regel["revisie"]})
    assert r.status_code == 404
    lijst = (await client.get(_url(wg, regel["id"], "passages"))).json()
    assert lijst["passages"][0]["element_id"] == ids["ar"] and lijst["passages"][0]["bron"]["soort"] in ("jci", "anker",
                                                                                                         "geen")
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert {"passage-gekoppeld", "passage-beoordeeld", "passage-ontkoppeld"} <= {x["actie"] for x in revs}


async def test_akkoord_bij_koppelen_houdt_een_geaccordeerde_regel_geaccordeerd(client):
    wg, ids, b = await _opzet(client)
    regel = await _accordeer(client, wg, await _klaar(client, wg, ids, b))
    regel = (await client.post(_url(wg, regel["id"], "passages"), json={
        "verwachte_revisie": regel["revisie"], "element_ids": [ids["rs"]], "akkoord": True})).json()
    assert regel["status"] == "geaccordeerd" and regel["geaccordeerd_revisie"] == regel["revisie"]
    assert {p["beoordeling"] for p in regel["passages"]} >= {"akkoord"}
    # Zonder akkoord wordt hij een concept, zoals bij elke wijziging.
    regel = (await client.post(_url(wg, regel["id"], "passages"), json={
        "verwachte_revisie": regel["revisie"], "element_ids": [ids["var"]]})).json()
    assert regel["status"] == "concept"


async def test_de_relaties_van_een_regel(client):
    wg, ids, b = await _opzet(client)
    regel_b = await _begrip(client, wg, "bepalen aantal termijnen", ids["ar"], rol="definitie")
    jaar = await _begrip(client, wg, "jaar", ids["var"], rol="definitie")
    eerst = await _maak(client, wg, {"soort": "rekenregel", "regelbegrip_id": regel_b["id"],
                                     "uitvoer_begrip_id": b["in"]["id"], "tijd_begrip_id": jaar["id"],
                                     "gevallen": [{"uitkomst": [b_(jaar)]}]}, [ids["ar"]])
    daarna = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    rel = daarna["relaties"]
    assert {k: rel["uitvoer"][k] for k in ("id", "naam", "status", "klasse")} == {
        "id": b["uit"]["id"], "naam": "termijnbedrag", "status": "concept", "klasse": "Variabele en variabelewaarde"}
    assert rel["uitvoer"]["waardebereik"]["soort"] == "bedrag"
    assert [x["naam"] for x in rel["invoer"]] == ["aantal termijnen"] and rel["parameters"] == []
    assert rel["afgeleid_door"] == [{"id": eerst["id"], "naam": "bepalen aantal termijnen"}]
    assert rel["invoer_van"] == [] and "onderwerp" not in rel
    eerst = (await client.get(_url(wg, eerst["id"]))).json()
    assert eerst["relaties"]["invoer_van"] == [{"id": daarna["id"], "naam": "bepalen termijnbedrag"}]
    assert eerst["relaties"]["tijd"]["naam"] == "jaar"
    # Per begrip in de regel: welke andere regels het afleiden (de regel zelf niet), voor de aanklikbare regelzin.
    assert daarna["begrippen"][b["in"]["id"]]["afgeleid_door"] == [{"id": eerst["id"], "naam": "bepalen aantal termijnen"}]
    assert daarna["begrippen"][b["uit"]["id"]]["afgeleid_door"] == []
    assert eerst["begrippen"][b["in"]["id"]]["afgeleid_door"] == []
    zin = daarna["regeltekst"]["gevallen"][0]["zinnen"][0]
    assert {(d["begrip_id"], d["rol"]) for d in zin["delen"] if d["soort"] == "begrip"} >= {
        (b["uit"]["id"], "uitvoer"), (b["in"]["id"], "invoer")}


async def test_hierarchie_en_afwijzen(client):
    wg, ids, b = await _opzet(client)
    regel_b = await _begrip(client, wg, "bepalen van het aantal termijnen", ids["ar"], rol="definitie")
    jaar = await _begrip(client, wg, "jaar", ids["var"], rol="definitie")
    eerst = await _maak(client, wg, {"soort": "rekenregel", "regelbegrip_id": regel_b["id"],
                                     "uitvoer_begrip_id": b["in"]["id"], "gevallen": [{"uitkomst": [b_(jaar)]}]},
                        [ids["ar"]])
    daarna = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    h = (await client.get(_url(wg, "hierarchie"))).json()
    assert h["volgorde"] == [eerst["id"], daarna["id"]]
    assert h["pijlen"] == [{"van": eerst["id"], "naar": daarna["id"], "begrip_id": b["in"]["id"], "via": "invoer"}]
    assert h["basisgegevens"] == [{"begrip_id": jaar["id"], "naam": "jaar"}]
    r = await client.post(_url(wg, eerst["id"], "afwijzen"),
                          json={"verwachte_revisie": eerst["revisie"], "reden": "Geen afleiding"})
    assert r.json()["status"] == "afgewezen"
    assert [x["id"] for x in (await client.get(_url(wg, "hierarchie"))).json()["regels"]] == [daarna["id"]]


async def test_wie_de_opvolger_wist_herstelt_de_voorganger(client):
    wg, ids, b = await _opzet(client)
    oud = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    nieuw = await _maak(client, wg, _inhoud(b, uitleg="Beter."), [ids["ar"]])
    oud = (await client.post(_url(wg, oud["id"], "afwijzen"), json={
        "verwachte_revisie": oud["revisie"], "reden": "Samengevoegd", "opvolger_id": nieuw["id"]})).json()
    assert oud["status"] == "vervangen"
    nieuw = (await client.get(_url(wg, nieuw["id"]))).json()
    assert nieuw["opvolging"]["vervangt"] == [{"id": oud["id"], "naam": "bepalen termijnbedrag"}]
    r = await client.delete(_url(wg, nieuw["id"]), params={"verwachte_revisie": nieuw["revisie"]})
    assert r.status_code == 200 and r.json()["hersteld"] == [oud["id"]]
    oud = (await client.get(_url(wg, oud["id"]))).json()
    assert (oud["status"], oud["vervangen_door"]) == ("concept", None)


async def test_een_open_punt_houdt_tegen_en_zet_een_geaccordeerde_regel_terug(client):
    wg, ids, b = await _opzet(client)
    regel = await _accordeer(client, wg, await _klaar(client, wg, ids, b))
    punten = f"/v1/werkgebieden/{wg['id']}/open-punten"
    p = (await client.post(punten, json={"inhoud": {"soort": "onderzoekspunt", "vraag": "Wat zegt de MvT?",
                                                    "hangt_aan": [{"soort": "regel", "id": regel["id"]}]}})).json()
    regel = (await client.get(_url(wg, regel["id"]))).json()
    assert regel["status"] == "concept" and _codes(regel) == ["open_punt"]
    assert regel["open_punten"] == {"open": 1, "totaal": 1, "bij_voorganger": 0}
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert revs[0]["actie"] == "regel-heropend-door-open-punt" and revs[0]["detail"]["open_punt_id"] == p["id"]
    await client.post(f"{punten}/{p['id']}/besluit", json={"verwachte_revisie": p["revisie"], "motivering": "Gelezen."})
    assert (await client.get(_url(wg, regel["id"]))).json()["poort"]["mag"]


async def test_een_open_punt_van_lex_laat_een_geaccordeerde_regel_staan(client, monkeypatch):
    """De AI stelt voor, de mens beoordeelt: een punt van Lex (herkomst `lex`) zet een geaccordeerde regel niet terug
    naar concept; het agent-token maakt geen punt met een andere herkomst (403). Een punt van de jurist doet het wel
    (review dec 2026, AW4)."""
    from app import agent_toegang, auth
    wg, ids, b = await _opzet(client)
    regel = await _accordeer(client, wg, await _klaar(client, wg, ids, b))
    punten = f"/v1/werkgebieden/{wg['id']}/open-punten"
    punt = {"inhoud": {"soort": "onderzoekspunt", "vraag": "Wat zegt de MvT?",
                       "hangt_aan": [{"soort": "regel", "id": regel["id"]}]}}
    with monkeypatch.context() as m:
        m.setattr(auth, "authenticate", lambda *_a, **_k: agent_toegang.AGENT_CLIENT)
        r = await client.post(punten, json=punt)
        assert r.status_code == 403 and r.json()["detail"]["fout"] == "herkomst", r.text
        r = await client.post(punten, json={**punt, "herkomst": "jurist"})
        assert r.status_code == 403, r.text
        r = await client.post(punten, json={**punt, "herkomst": "lex"})
        assert r.status_code == 201 and r.json()["herkomst"] == "lex", r.text
    assert (await client.get(_url(wg, regel["id"]))).json()["status"] == "geaccordeerd"
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert all(rv["actie"] != "regel-heropend-door-open-punt" for rv in revs)
    r = await client.post(punten, json=punt)
    assert r.status_code == 201 and r.json()["herkomst"] == "jurist"
    assert (await client.get(_url(wg, regel["id"]))).json()["status"] == "concept"

async def test_de_compacte_vorm_en_de_smalle_routes(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b, voorbeelden=[{"waarden": [{"begrip_id": b["in"]["id"], "waarde": "4"}],
                                                             "uitvoer": "300"}]), [ids["ar"]])
    kort = (await client.get(_url(wg, regel["id"]), params={"vorm": "kort"})).json()
    assert set(kort) >= {"id", "revisie", "status", "poort", "signalen", "stand"} and "inhoud" not in kort
    poort = (await client.get(_url(wg, regel["id"], "poort"))).json()
    assert poort["poort"] == regel["poort"]
    [v] = (await client.get(_url(wg, regel["id"], "voorbeelden"))).json()["voorbeelden"]
    assert (v["nr"], v["uitvoer"], v["oordeel"], v["invoer"]) == (1, "300", "open", "aantal termijnen: 4")
    assert v["voorspelling"]["uitvoer"] == "300"
    lijst = (await client.get(_url(wg), params={"vorm": "kort"})).json()["regels"]
    assert [x["id"] for x in lijst] == [regel["id"]]
    zoek = (await client.get("/v1/regels", params={"q": "GEDEELD door", "werkgebied_id": wg["id"]})).json()
    assert [x["id"] for x in zoek["resultaten"]] == [regel["id"]]
    assert zoek["resultaten"][0]["stand"]["status"] == "te_doen"
    assert (await client.get("/v1/regels", params={"status": "geaccordeerd_als_beleidsregel"})).status_code == 422


async def test_parameterwaarden_per_tijdvak(client):
    wg, _, b = await _opzet(client)
    url = f"/v1/werkgebieden/{wg['id']}/parameterwaarden"
    r = await client.post(url, json={"parameter_begrip_id": b["in"]["id"], "waarde": "6", "eenheid": "weken",
                                     "geldig_vanaf": "2026-10-01", "geldig_tot": "2025-01-01"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "tijdvak"
    r = await client.post(url, json={"parameter_begrip_id": b["in"]["id"], "waarde": "6", "eenheid": "weken",
                                     "geldig_vanaf": "2025-01-01", "getoetst": "toestand 1 jan 2025 gelezen"})
    assert r.status_code == 201, r.text
    [w] = (await client.get(url)).json()["parameterwaarden"]
    assert (w["waarde"], w["eenheid"], w["geldig_tot"]) == ("6", "weken", "")
    assert (await client.delete(f"{url}/{w['id']}")).status_code == 200
    assert (await client.get(url)).json()["parameterwaarden"] == []


async def _tel(regel_id: str) -> list[int]:
    async with db.get_engine().connect() as conn:
        return [(await conn.execute(select(func.count()).select_from(t).where(t.c[k] == regel_id))).scalar()
                for t, k in ((db.regels, "id"), (db.regel_revisies, "regel_id"), (db.regel_dragers, "regel_id"))]


async def test_een_werkgebied_wissen_wist_zijn_regels(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    wg = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()
    r = await client.delete(f"/v1/werkgebieden/{wg['id']}", params={"verwachte_revisie": wg["revisie"]})
    assert r.status_code == 200, r.text
    assert await _tel(regel["id"]) == [0, 0, 0]


async def test_de_start_wist_de_regels_van_voor_adr_021(client):
    wg, ids, b = await _opzet(client)
    nieuw = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    oud = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    async with db.get_engine().begin() as conn:
        v1 = {**oud["inhoud"], "invoer": [{"begrip_id": b["in"]["id"]}]}
        await conn.execute(db.regels.update().where(db.regels.c.id == oud["id"]).values(inhoud=v1))
        assert await db.wis_regels_v1(conn) == 1
        assert await db.wis_regels_v1(conn) == 0
    assert await _tel(oud["id"]) == [0, 0, 0]
    assert (await _tel(nieuw["id"]))[0] == 1


def test_de_poortredenen_van_het_waardebereik():
    """ADR-021 bijlage A (besluiten 18 dec 2026): een variabele of parameter zonder waardebereik, een soortfout, een vaste
    waarde buiten het bereik en een soort die niet bij de uitvoer past, houden het accorderen tegen."""
    from app.regel_store import poort, voorgestelde_soort
    bg = {"r": {"naam": "bepalen recht", "status": "geaccordeerd"},
          "u": {"naam": "recht", "status": "geaccordeerd", "waardebereik": {"soort": "waar_onwaar"}},
          "i": {"naam": "inkomen", "status": "geaccordeerd"},
          "p": {"naam": "drempel", "status": "geaccordeerd", "klasse": "Parameter en parameterwaarde",
                "waardebereik": {"soort": "bedrag", "minimum": "0"}},
          "d": {"naam": "verzekerde", "status": "geaccordeerd", "klasse": "Rechtssubject"}}
    vw = {"delen": [{"termen": [b_({"id": "i"}), {"soort": "woord", "woord": "groter_dan"}, b_({"id": "p"})]},
                    {"termen": [b_({"id": "p"}), {"soort": "woord", "woord": "gelijk_aan"},
                                {"soort": "waarde", "waarde": "-5"}]}]}
    inhoud = {"soort": "rekenregel", "regelbegrip_id": "r", "uitvoer_begrip_id": "u",
              "gevallen": [{"uitkomst": [], "voorwaarden": vw}]}
    p = poort(inhoud, [{"beoordeling": "akkoord"}], bg)
    assert [r["code"] for r in p["redenen"]] == ["waardebereik_ontbreekt", "waarde_buiten_bereik",
                                                 "soort_regel_past_niet"]
    assert p["redenen"][0]["melding"].startswith("Zonder waardebereik: inkomen.")
    assert "dat is een beslisregel" in p["redenen"][2]["melding"]
    # Met een waardebereik bij de invoer en als beslisregel: alleen de vaste waarde houdt nog tegen.
    bg["i"]["waardebereik"] = {"soort": "bedrag"}
    p = poort({**inhoud, "soort": "beslisregel"}, [{"beoordeling": "akkoord"}], bg)
    assert [r["code"] for r in p["redenen"]] == ["waarde_buiten_bereik"]
    # Een specialisatie vraagt geen waardebereik bij haar uitvoer.
    spec = {"soort": "specialisatie", "regelbegrip_id": "r", "uitvoer_begrip_id": "d", "onderwerp_begrip_id": "i",
            "gevallen": [{"uitkomst": []}]}
    assert poort(spec, [{"beoordeling": "akkoord"}], bg)["mag"]
    # Zonder onderwerp is "Een … is …" niet af: dat houdt tegen.
    zonder = poort({**spec, "onderwerp_begrip_id": None}, [{"beoordeling": "akkoord"}], bg)
    assert [r["code"] for r in zonder["redenen"]] == ["onderwerp_ontbreekt"]
    assert [voorgestelde_soort(bg[x]) for x in ("u", "p", "d", "r")] == ["beslisregel", "rekenregel", "specialisatie",
                                                                       None]
    assert voorgestelde_soort({"waardebereik": {"soort": "opsomming", "waarden": ["a"]}}) == "beslisregel"


def _poortbegrippen() -> dict:
    def g(naam, soort=None, **x):
        return {"naam": naam, "status": "geaccordeerd", **({"waardebereik": {"soort": soort}} if soort else {}), **x}
    return {"r": g("bepalen invorderbaarheid"), "u": g("invorderbaarheid"), "dag": g("dagtekening", "datum"),
            "t": g("betalingstermijn", "duur"), "j": g("invorderbaar", "waar_onwaar"), "n": g("aantal", "aantal"),
            "op": g("na", klasse="Operator")}


def _termijn() -> list[dict]:
    return [b_({"id": "dag"}), {"soort": "woord", "woord": "na"}, b_({"id": "t"})]


def _poortcodes(inhoud: dict, bg: dict) -> dict[str, dict]:
    from app.regel_store import poort
    return {r["code"]: r for r in poort(inhoud, [{"beoordeling": "akkoord"}], bg)["redenen"]}


def test_de_poort_noemt_de_soort_van_de_uitkomst_bij_een_uitvoer_zonder_waardebereik():
    """Bevinding 1 (beoordeling 18 dec 2026): code weet dat de uitkomst een datum is; de poort zegt dan wat de jurist
    bij de uitvoer kan vastleggen, met het voorstel erbij, in plaats van alleen "zonder waardebereik"."""
    bg = _poortbegrippen()
    inhoud = {"soort": "beslisregel", "regelbegrip_id": "r", "uitvoer_begrip_id": "u",
              "gevallen": [{"uitkomst": _termijn()}]}
    r = _poortcodes(inhoud, bg)
    assert "waardebereik_ontbreekt" not in r
    assert r["uitvoer_zonder_soort"]["melding"] == (
        "De uitkomst is een datum; leg bij invorderbaarheid een waardebereik datum vast, of kies een uitvoer die een "
        "datum is. Een uitvoer die een datum is, hoort bij een rekenregel.")
    assert r["uitvoer_zonder_soort"]["voorstel"] == {"begrip_id": "u", "waardebereik": {"soort": "datum"},
                                                     "soort": "rekenregel"}
    # Als rekenregel vraagt de poort alleen het waardebereik.
    r = _poortcodes({**inhoud, "soort": "rekenregel"}, bg)
    assert r["uitvoer_zonder_soort"]["melding"].endswith("of kies een uitvoer die een datum is.")
    # Uitkomsten van verschillende soort: de poort kan niets voorstellen en zegt dat.
    twee = {**inhoud, "soort": "rekenregel", "gevallen": [
        {"label": "a", "uitkomst": _termijn(), "voorwaarden": {"delen": [{"termen": [b_({"id": "j"})]}]}},
        {"label": "b", "uitkomst": [b_({"id": "n"})]}]}
    r = _poortcodes(twee, bg)
    assert r["uitvoer_zonder_soort"]["melding"] == (
        "De uitkomsten zijn van verschillende soort: een datum en een aantal. Kies wat invorderbaarheid is en leg dat "
        "vast als waardebereik.")
    assert "voorstel" not in r["uitvoer_zonder_soort"]
    # Een beslisregel met een uitvoer waar/onwaar en een uitkomst die een datum is, is fout.
    r = _poortcodes({**inhoud, "uitvoer_begrip_id": "j"}, bg)
    assert r["soort_past_niet"]["melding"] == "De uitkomst is een datum, de uitvoer invorderbaar waar of onwaar."


def test_gevallen_sluiten_elkaar_uit():
    """Bevinding 2: hoogstens één geval is zonder voorwaarden (het geval "anders"), en dat staat als laatste; anders
    rekent code stil met het eerste geval."""
    bg = _poortbegrippen()
    vw = {"delen": [{"termen": [b_({"id": "j"})]}]}
    inhoud = {"soort": "rekenregel", "regelbegrip_id": "r", "uitvoer_begrip_id": "n",
              "gevallen": [{"label": "lid 5, eerste zin", "uitkomst": [{"soort": "waarde", "waarde": "12"}]},
                           {"label": "lid 6", "uitkomst": [{"soort": "waarde", "waarde": "6"}]},
                           {"uitkomst": [{"soort": "waarde", "waarde": "1"}]}]}
    r = _poortcodes(inhoud, bg)
    assert r["gevallen_zonder_voorwaarden"]["melding"] == (
        "De gevallen “lid 5, eerste zin”, “lid 6” en 3 hebben geen voorwaarden. Gevallen sluiten elkaar uit: "
        "hoogstens één geval is zonder voorwaarden (het geval “anders”), en dat staat als laatste. Nu rekent Lex altijd "
        "met het eerste.")
    # Eén geval zonder voorwaarden dat niet als laatste staat.
    inhoud["gevallen"][1]["voorwaarden"] = inhoud["gevallen"][2]["voorwaarden"] = vw
    r = _poortcodes(inhoud, bg)
    assert "gevallen_zonder_voorwaarden" not in r
    assert r["anders_niet_laatst"]["melding"] == (
        "Geval “lid 5, eerste zin” heeft geen voorwaarden maar staat niet als laatste: de gevallen erna komen nooit aan "
        "de beurt. Zet het geval zonder voorwaarden (“anders”) als laatste, of geef het voorwaarden.")
    # Als laatste mag het; één geval mag altijd zonder voorwaarden.
    inhoud["gevallen"] = [*inhoud["gevallen"][1:], inhoud["gevallen"][0]]
    assert not {"gevallen_zonder_voorwaarden", "anders_niet_laatst"} & set(_poortcodes(inhoud, bg))
    assert not {"gevallen_zonder_voorwaarden", "anders_niet_laatst"} & set(
        _poortcodes({**inhoud, "gevallen": inhoud["gevallen"][-1:]}, bg))


def test_de_poort_ziet_de_vorm_van_de_termen():
    """Bevinding 3: in een concept mag de jurist een onaffe uitdrukking laten staan, maar accorderen kan dan niet."""
    bg = _poortbegrippen()
    inhoud = {"soort": "rekenregel", "regelbegrip_id": "r", "uitvoer_begrip_id": "dag", "gevallen": [
        {"uitkomst": [*_termijn(), b_({"id": "op"})], "voorwaarden": {"delen": [{"termen": [
            {"soort": "waarde", "waarde": "waar"}]}]}}]}
    from app.regel_store import poort
    meldingen = [x["melding"] for x in poort(inhoud, [{"beoordeling": "akkoord"}], bg)["redenen"]
                 if x["code"] == "termen_vorm"]
    assert meldingen == ["De voorwaarde «waar» noemt geen begrip; een voorwaarde zegt iets over een begrip.",
                         "De uitkomst «dagtekening na betalingstermijn na» eindigt met «na»: een uitdrukking eindigt met "
                         "een waarde."]


def test_de_uitkomst_ontbreekt_leesbaar():
    """Bevinding 4: labels hebben zelf komma's; de poort somt ze op met aanhalingstekens en "en"."""
    bg = _poortbegrippen()
    inhoud = {"soort": "rekenregel", "regelbegrip_id": "r", "uitvoer_begrip_id": "n",
              "gevallen": [{"label": "lid 5, eerste zin"}, {"label": "lid 6", "uitkomst": [b_({"id": "n"})]}, {}]}
    assert _poortcodes(inhoud, bg)["uitkomst_ontbreekt"]["melding"] == \
        "Nog geen uitkomst bij de gevallen “lid 5, eerste zin” en 3."
    inhoud["gevallen"][2]["uitkomst"] = [b_({"id": "n"})]
    assert _poortcodes(inhoud, bg)["uitkomst_ontbreekt"]["melding"] == \
        "Nog geen uitkomst bij geval “lid 5, eerste zin”."


def test_een_opsomming_ja_nee_is_een_signaal():
    from app.regel_store import signalen
    bg = {"u": {"naam": "keuze", "waardebereik": {"soort": "opsomming", "waarden": ["Ja", "Nee"]}}}
    inhoud = {"soort": "beslisregel", "regelbegrip_id": "r", "uitvoer_begrip_id": "u", "gevallen": [{"uitkomst": []}]}
    assert [s["code"] for s in signalen(inhoud, [], begrippen=bg)] == ["opsomming_waar_onwaar"]


async def test_een_beslisregel_met_waar_onwaar_tijdstip_en_getal(client):
    """De soorten van de begripskant (besluit gebruiker 18 dec 2026) via het contract: een uitvoer waar/onwaar, een
    tijdstip en een getal als invoer. Ja wordt waar; geldt geen geval, dan is de uitvoer ONWAAR."""
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    b = {"regel": await _begrip(client, wg, "bepalen recht op uitstel", ids["ar"]),
         "uit": await _begrip(client, wg, "recht op uitstel", ids["var"], waardebereik={"soort": "waar_onwaar"}),
         "in": await _begrip(client, wg, "tijdstip van indienen", ids["rs"],
                             waardebereik={"soort": "tijdstip", "maximum": "2026-12-31T23:59"}),
         "factor": await _begrip(client, wg, "factor", ids["ar"], rol="context",
                                 waardebereik={"soort": "getal", "decimalen": 2})}
    vw = {"delen": [{"termen": [b_(b["in"]), {"soort": "woord", "woord": "eerder_dan"},
                                {"soort": "waarde", "waarde": "2026-05-01T12:00"}]},
                    {"termen": [b_(b["factor"]), {"soort": "woord", "woord": "groter_dan"},
                                {"soort": "waarde", "waarde": "0,5"}]}]}
    inhoud = {"soort": "beslisregel", "regelbegrip_id": b["regel"]["id"], "uitvoer_begrip_id": b["uit"]["id"],
              "gevallen": [{"uitkomst": [], "voorwaarden": vw}],
              "voorbeelden": [
                  {"uitvoer": "ja", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "2026-04-30 09:00"},
                                                {"begrip_id": b["factor"]["id"], "waarde": "0,75"}]},
                  {"uitvoer": "onwaar", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "2026-05-02T08:00"},
                                                    {"begrip_id": b["factor"]["id"], "waarde": "0,75"}]},
                  {"uitvoer": "WAAR", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "2027-01-02T08:00"},
                                                  {"begrip_id": b["factor"]["id"], "waarde": "0,755"}]}]}
    regel = await _maak(client, wg, inhoud, [ids["ar"]])
    assert [x["uitvoer"] for x in regel["inhoud"]["voorbeelden"]] == ["WAAR", "ONWAAR", "WAAR"]
    assert [(x["uitvoer"], x["wijkt_af"]) for x in regel["voorspellingen"]][:2] == [("WAAR", None), ("ONWAAR", None)]
    # Geen soortfout en geen ontbrekend waardebereik: alleen de begrippen zijn nog geen akkoord.
    assert not {"soort_past_niet", "soort_regel_past_niet", "waardebereik_ontbreekt", "uitkomst_ontbreekt",
                "waarde_buiten_bereik"} & set(_codes(regel))
    # Het derde voorbeeld valt buiten beide bereiken: een signaal per waarde.
    buiten = next(s["melding"] for s in regel["signalen"] if s["code"] == "waarde_buiten_bereik")
    assert "Voorbeeld 3" in buiten and "tijdstip" in buiten
    assert "recht op uitstel is waar indien" in regel["regeltekst"]["gevallen"][0]["tekst"]


async def test_regel_maken_met_uitvoer_en_soort(client):
    wg, ids, b = await _opzet(client)
    # Het regelbegrip "bepalen termijnbedrag" bestaat al: de regel hergebruikt het.
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": b["uit"]["id"], "soort": "rekenregel",
                                          "element_ids": [ids["ar"]]})
    assert r.status_code == 201, r.text
    regel = r.json()
    assert regel["inhoud"]["regelbegrip_id"] == b["regel"]["id"] and regel["naam"] == "bepalen termijnbedrag"
    assert regel["inhoud"]["gevallen"] == [{"label": "", "uitkomst": []}] and regel["herkomst"] == "jurist"
    assert [p["element_id"] for p in regel["passages"]] == [ids["ar"]]
    assert "uitkomst_ontbreekt" in _codes(regel)
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert revs[0]["detail"]["regelbegrip_nieuw"] is False
    # Een nieuw regelbegrip, met een eigen naam; de Afleidingsregel duidt al een begrip, dus rust het als context.
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": b["in"]["id"], "soort": "beslisregel",
                                          "element_ids": [ids["ar"], ids["rs"]], "naam": "  bepalen   termijnen ",
                                          "herkomst": "lex"})
    assert r.status_code == 201, r.text
    tweede = r.json()
    assert tweede["naam"] == "bepalen termijnen" and tweede["herkomst"] == "lex"
    begrip = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{tweede['inhoud']['regelbegrip_id']}")).json()
    assert [(k["element_id"], k["rol"]) for k in begrip["koppelingen"]] == [(ids["ar"], "context")]
    # Onbekende uitvoer, een onbekend veld en een uitvoer die zijn eigen regelbegrip is.
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": "bestaat-niet", "soort": "rekenregel",
                                          "element_ids": [ids["ar"]]})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "begrip_onbekend"
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": b["uit"]["id"], "soort": "rekenregel",
                                          "element_ids": [ids["ar"]], "rol": "grondslag"})
    assert r.status_code == 422
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": b["regel"]["id"], "soort": "rekenregel",
                                          "element_ids": [ids["ar"]], "naam": "bepalen termijnbedrag"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "contract"


async def test_een_nieuw_regelbegrip_duidt_een_vrije_afleidingsregel(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    uit = await _begrip(client, wg, "rente", ids["var"])
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": uit["id"], "soort": "rekenregel",
                                          "element_ids": [ids["ar"], ids["rs"]]})
    assert r.status_code == 201, r.text
    begrip = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{r.json()['inhoud']['regelbegrip_id']}")).json()
    assert begrip["inhoud"]["naam"] == "bepalen rente"
    assert [(k["element_id"], k["rol"]) for k in begrip["koppelingen"]] == [(ids["ar"], "duiding")]


async def test_wijzigen_per_deel_met_naam_en_akkoord(client):
    wg, ids, b = await _opzet(client)
    regel = await _accordeer(client, wg, await _klaar(client, wg, ids, b))
    # Alleen de uitleg, met akkoord: de regel blijft geaccordeerd.
    r = await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"],
                                                         "inhoud": {"uitleg": "Zo staat het in de wet."}, "akkoord": True})
    assert r.status_code == 200, r.text
    regel = r.json()
    assert regel["status"] == "geaccordeerd" and regel["inhoud"]["uitleg"] == "Zo staat het in de wet."
    assert regel["inhoud"]["gevallen"][0]["uitkomst"]  # de rest blijft
    # Gelijk: geen revisie.
    zelfde = (await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"],
                                                               "inhoud": {"uitleg": "Zo staat het in de wet."}})).json()
    assert zelfde["revisie"] == regel["revisie"]
    # De naam hernoemt het regelbegrip; het begrip wordt een concept, dus akkoord kan niet en de regel is een concept.
    r = await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"],
                                                         "naam": "bepalen het termijnbedrag", "akkoord": True})
    assert r.status_code == 200, r.text
    regel = r.json()
    assert regel["naam"] == "bepalen het termijnbedrag" and regel["status"] == "concept"
    assert "begrip_niet_geaccordeerd" in _codes(regel)
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert revs[0]["detail"]["naam"] == "bepalen het termijnbedrag" and revs[0]["detail"]["opnieuw_geaccordeerd"] is False
    # Een deel dat de samenhang breekt, en een onbekend veld.
    r = await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"],
                                                         "inhoud": {"onderwerp_begrip_id": b["uit"]["id"]}})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "contract"
    r = await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"],
                                                         "inhoud": {"invoer": []}})
    assert r.status_code == 422


async def test_de_functies_voor_het_overnemen_van_een_voorstel(client):
    """PR 6 roept `maak_leeg` en `wijzig` direct aan (coördinatienotitie ADR-021)."""
    from app import regel_store, werkgebied_store
    from app.werkgebieden import resolve_bron
    wg, ids, b = await _opzet(client)
    werkgebied = await werkgebied_store.haal(wg["id"])
    regel = await regel_store.maak_leeg(werkgebied, b["uit"]["id"], "rekenregel", [ids["ar"]], "jurist-a", resolve_bron,
                                        naam=None, herkomst="lex")
    assert regel["herkomst"] == "lex" and regel["naam"] == "bepalen termijnbedrag"
    regel = await regel_store.wijzig(werkgebied, regel["id"], regel["revisie"],
                                     {"lidwoord": "het", "gevallen": _inhoud(b)["gevallen"]}, "jurist-a")
    assert regel["regeltekst"]["tekst"] == "Het termijnbedrag moet berekend worden als 1200 gedeeld door aantal termijnen."


async def test_de_soort_komt_uit_de_uitvoer_als_ze_ontbreekt(client):
    """ADR-021 bijlage A: zonder soort stelt code haar voor uit het waardebereik van de uitvoer; de jurist mag haar
    wijzigen. Zegt het waardebereik niets, dan 422 `soort_ontbreekt`."""
    wg, ids, b = await _opzet(client)
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": b["uit"]["id"], "element_ids": [ids["ar"]]})
    assert r.status_code == 201, r.text
    regel = r.json()
    assert regel["inhoud"]["soort"] == "rekenregel"
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert revs[0]["detail"]["soort_voorgesteld"] == "rekenregel"
    regel = (await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"],
                                                             "inhoud": {"soort": "beslisregel"}})).json()
    assert regel["inhoud"]["soort"] == "beslisregel"
    assert "soort_regel_past_niet" in _codes(regel)
    zonder = await _begrip(client, wg, "termijn", ids["var"], rol="context")
    r = await client.post(_url(wg), json={"uitvoer_begrip_id": zonder["id"], "element_ids": [ids["ar"]]})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "soort_ontbreekt"


async def test_een_nieuwe_versie_van_een_regel(client):
    """`POST …/nieuwe-versie`: een opvolger met een kopie van inhoud en passages, en de regel vervangen, in één
    transactie. Een vervangen of afgewezen regel krijgt er geen; het agent-token mag het niet."""
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    r = await client.post(_url(wg, regel["id"], "nieuwe-versie"), json={"verwachte_revisie": regel["revisie"],
                                                                        "reden": "Wet gewijzigd"})
    assert r.status_code == 201, r.text
    nieuw = r.json()
    assert nieuw["id"] != regel["id"] and nieuw["status"] == "concept" and nieuw["opvolger_van"] == regel["id"]
    assert nieuw["inhoud"] == regel["inhoud"]
    assert [p["element_id"] for p in nieuw["passages"]] == [p["element_id"] for p in regel["passages"]]
    oud = (await client.get(_url(wg, regel["id"]))).json()
    assert (oud["status"], oud["vervangen_door"]) == ("vervangen", nieuw["id"])
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert revs[0]["actie"] == "regel-vervangen" and revs[0]["detail"]["reden"] == "Wet gewijzigd"
    r = await client.post(_url(wg, regel["id"], "nieuwe-versie"), json={"verwachte_revisie": oud["revisie"]})
    assert r.status_code == 409
    weg = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    weg = (await client.post(_url(wg, weg["id"], "afwijzen"), json={"verwachte_revisie": weg["revisie"],
                                                                    "reden": ""})).json()
    r = await client.post(_url(wg, weg["id"], "nieuwe-versie"), json={"verwachte_revisie": weg["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "afgewezen"


async def test_r5_ja_en_nee_blijven_bij_een_opsomming_en_worden_waar_onwaar_bij_waar_onwaar(client):
    """Review R5: "ja" en "nee" zijn bij een opsomming gewone waarden; alleen bij het waardebereik waar/onwaar bewaart de
    store "waar"/"onwaar" (WAAR/ONWAAR in een voorbeeld). Een PATCH met "ja" voor een bewaard "waar" is geen wijziging."""
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    b = {"regel": await _begrip(client, wg, "bepalen advies", ids["ar"]),
         "uit": await _begrip(client, wg, "advies", ids["var"],
                              waardebereik={"soort": "opsomming", "waarden": ["ja", "nee", "later"]}),
         "in": await _begrip(client, wg, "gehuwd", ids["rs"], waardebereik={"soort": "waar_onwaar"})}
    vw = {"delen": [{"termen": [b_(b["in"]), {"soort": "woord", "woord": "gelijk_aan"}, {"soort": "waarde", "waarde": "ja"}]}]}
    inhoud = {"soort": "beslisregel", "regelbegrip_id": b["regel"]["id"], "uitvoer_begrip_id": b["uit"]["id"],
              "gevallen": [{"label": "a", "uitkomst": [{"soort": "waarde", "waarde": "nee"}], "voorwaarden": vw},
                           {"label": "b", "uitkomst": [{"soort": "waarde", "waarde": "ja"}]}],
              "voorbeelden": [{"uitvoer": "nee", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "ja"}]},
                              {"uitvoer": "ja", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "nee"}]}]}
    regel = await _maak(client, wg, inhoud, [ids["ar"]])
    g = regel["inhoud"]["gevallen"]
    assert [g[0]["uitkomst"][0]["waarde"], g[1]["uitkomst"][0]["waarde"]] == ["nee", "ja"]
    assert g[0]["voorwaarden"]["delen"][0]["termen"][2]["waarde"] == "waar"
    assert [(x["uitvoer"], x["waarden"][0]["waarde"]) for x in regel["inhoud"]["voorbeelden"]] == [
        ("nee", "WAAR"), ("ja", "ONWAAR")]
    assert [(x["uitvoer"], x["wijkt_af"]) for x in regel["voorspellingen"]] == [("nee", None), ("ja", None)]
    assert not {"soort_past_niet", "waarde_buiten_bereik"} & set(_codes(regel))
    zelfde = await _patch(client, wg, regel, inhoud)
    assert zelfde["revisie"] == regel["revisie"]


async def test_a1_een_oordeel_ja_of_open_laat_een_geaccordeerde_regel_geaccordeerd(client):
    """Review A1 (ADR-021 §5): beoordelen verandert de regel niet. Ja of open houdt hem geaccordeerd (en ja maakt hem
    Gevalideerd); alleen nee zet hem terug naar concept, want de poort zou hem dan weigeren."""
    wg, ids, b = await _opzet(client)
    regel = await _oordeel(client, wg, await _klaar(client, wg, ids, b), oordeel="open")
    regel = await _accordeer(client, wg, regel)
    assert (regel["status"], regel["stand"]["status"]) == ("geaccordeerd", "geaccordeerd")
    door, op = regel["geaccordeerd_door"], regel["geaccordeerd_op"]

    regel = await _oordeel(client, wg, regel, oordeel="ja")
    assert (regel["status"], regel["stand"]["status"]) == ("geaccordeerd", "gevalideerd")
    assert (regel["geaccordeerd_door"], regel["geaccordeerd_op"]) == (door, op)
    assert regel["geaccordeerd_revisie"] == regel["revisie"]

    regel = await _oordeel(client, wg, regel, oordeel="open", toelichting="Nog eens bekijken.")
    assert (regel["status"], regel["stand"]["status"]) == ("geaccordeerd", "geaccordeerd")

    regel = await _oordeel(client, wg, regel, oordeel="nee")
    assert regel["status"] == "concept" and "voorbeeld_nee" in _codes(regel)
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert [(r["actie"], r["status"]) for r in revs[:3]] == [
        ("voorbeeld-beoordeeld", "concept"), ("voorbeeld-beoordeeld", "geaccordeerd"),
        ("voorbeeld-beoordeeld", "geaccordeerd")]
