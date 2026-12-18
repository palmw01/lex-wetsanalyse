"""Onderhoud van begrippen (spoor D, fase F1): herbeoordeling, herkoppeling, bevestigen en dekking.

Acceptatie: een gewijzigde dragende passage verschijnt bij de geraakte begrippen; de oude bewijsstand
blijft."""
from __future__ import annotations

import hashlib

from sqlalchemy import delete

from app import annotatie_v2_relaties as rel, annotatie_v2_store as store, db, werkgebieden
from app.annotatie_v2_contracts import RelatieBeslissing, RelatieInvoer
from app.begrip_onderhoud_store import _samenhang
from app.begrip_onderhoud_store import _redenen, bron_signalen, opvolgers
from gedeelde_bron import ART2, ONE, TWO, element, request, snapshot
from test_begrippen import DEFINITIE, _annoteer, _begrip, _beslis, _url, _werkgebied
from test_begrippen_runs import _groep, _start, _uitkomst
from gedeelde_bron import client, database, graaf, snapshot2  # noqa: F401


async def _geaccordeerd(client, wg, element_ids, naam="Belastingschuldige") -> dict:
    b = await _begrip(client, wg, element_ids, naam=naam)
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                               "inhoud": {"naam": naam, **DEFINITIE}})).json()
    for k in b["koppelingen"]:
        b = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                                json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    r = await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    return r.json()


async def _herbeoordelingen(client, wg, **params) -> dict:
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/herbeoordelingen", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def _herannoteer(tekst: str) -> str:
    """Lid 2 opnieuw annoteren op een nieuwe wettekst; geeft het id van het nieuwe element."""
    changed = snapshot(TWO, second=tekst)
    view = await store.weergave(changed)
    revs = {l["bron_iri"]: l["revisie"] for l in view["lagen"]}
    uit = await store.batch(request(changed, [element(changed, TWO, 0, len(tekst))], batch_id="herannotatie",
                                    revisions=revs), changed, "lex")
    return uit["elementen"][0]["id"]


async def test_lezen_mag_uit_de_cache_koppelen_toetst_tegen_de_bron_van_nu(client, graaf, monkeypatch):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    gebruikt: list[str] = []

    async def lees(doel):
        gebruikt.append("cache")
        return await graaf.resolve(doel)

    async def vers(doel):
        gebruikt.append("vers")
        return await graaf.resolve(doel)
    monkeypatch.setattr(werkgebieden, "_lees_bron", lees)
    monkeypatch.setattr(werkgebieden, "_resolve_bron", vers)

    for pad in ("herbeoordelingen", "dekking", "elementen", "annotatie-werkvoorraad"):
        assert (await client.get(f"/v1/werkgebieden/{wg['id']}/{pad}")).status_code == 200, pad
    assert set(gebruikt) == {"cache"}

    gebruikt.clear()
    await _begrip(client, wg, [ids["lid2"]])
    assert set(gebruikt) == {"vers"}, "wat iets vastlegt, leest geen bewaarde bron"


# --- de acceptatie --------------------------------------------------------------------------------

async def test_een_gewijzigde_dragende_passage_verschijnt_en_de_oude_bewijsstand_blijft(client, graaf):
    ids = await _annoteer()
    await _beslis(ids["lid2"], "approve", snapshot())
    wg = await _werkgebied(client)
    b = await _geaccordeerd(client, wg, [ids["lid2"]])
    assert (await _herbeoordelingen(client, wg))["begrippen"] == []

    # De wet verandert: "Beta" wordt "Other". Nog niet opnieuw geannoteerd.
    graaf.tweede_lid = "Other"
    [h] = (await _herbeoordelingen(client, wg))["begrippen"]
    assert (h["begrip_id"], h["naam"], h["status"]) == (b["id"], "Belastingschuldige", "geaccordeerd")
    [k] = h["koppelingen"]
    assert k["toen"]["tekst"] == "Beta"
    assert [x["stand"] for x in k["bron"]] == ["gewijzigd"] and k["bron"][0]["fragment_gelijk"] is False
    assert any("ook op de gemarkeerde plek" in r for r in k["redenen"]), k["redenen"]
    assert k["opvolgers"] == [] and k["opnieuw_annoteren"] == [TWO]
    assert k["acties"] == ["loskoppelen"]                       # bevestigen kan niet: het fragment is weg
    # De status verandert niet vanzelf.
    assert (await client.get(_url(wg, b))).json()["status"] == "geaccordeerd"

    # Herannotatie: het oude element veroudert, er komt een nieuw element – de opvolger.
    nieuw = await _herannoteer("Other")
    [h] = (await _herbeoordelingen(client, wg))["begrippen"]
    [k] = h["koppelingen"]
    assert k["actualiteit"] == "gewijzigd" and k["nu"]["verouderd"] is True
    [o] = k["opvolgers"]
    assert o["element_id"] == nieuw and o["tekst"] == "Other"
    assert {(s["richting"], s["uitleg"]) for s in o["signalen"]} >= {
        ("steun", "Zelfde JAS-klasse (Rechtssubject)."), ("tegen", "Andere tekst."),
        ("steun", "Op dezelfde plek in de bepaling.")}
    assert k["acties"] == ["herkoppelen", "loskoppelen"]

    r = await client.post(_url(wg, b, "koppelingen", k["koppeling_id"], "herkoppelen"),
                          json={"verwachte_revisie": h["revisie"], "element_id": nieuw})
    assert r.status_code == 200, r.text
    b2 = (await client.get(_url(wg, b))).json()
    [kn] = b2["koppelingen"]
    assert (kn["element_id"], kn["beoordeling"], kn["actualiteit"]) == (nieuw, "akkoord", "actueel")
    # De oude bewijsstand blijft, bij de nieuwe koppeling te lezen.
    assert kn["vervangt"]["element_id"] == ids["lid2"] and kn["vervangt"]["bewijs"]["tekst"] == "Beta"
    # Geaccordeerd blijft geaccordeerd; de aandacht zegt wat er nog openstaat.
    assert b2["status"] == "geaccordeerd"
    # Daarna volgen de signalen van de methode (naamregels, geen voorbeeld; plan lessen Termijnen §10).
    assert b2["aandachtspunten"][0] == "1 dragende annotatie is nog niet door een jurist beoordeeld."
    assert not any("passage" in p for p in b2["aandachtspunten"][1:])
    assert (await _herbeoordelingen(client, wg))["begrippen"] == []
    acties = [x["actie"] for x in (await client.get(_url(wg, b, "revisies"))).json()["revisies"]]
    assert acties[0] == "koppeling-herkoppeld"


# --- herindeling: de importer splitst een node, de wet blijft gelijk -------------------------------

SLOT = "urn:bwb:BWBR0004770:id:BWBR0004770%2FArtikel9%2FLid2%2FSlottekst1"


def _hash(tekst: str) -> str:
    return hashlib.sha256(tekst.encode()).hexdigest()


def _gesplitst(target=TWO, kop="Alfa", slot="Beta Gamma") -> dict:
    """Lid 2 zoals na de splitsing: de kop op de node zelf, de rest in een slottekst eronder."""
    snap = snapshot(target, second=kop)
    nodes = [*snap["nodes"], dict(bron_iri=SLOT, parent_iri=TWO, type="Onderdeel", label="Slottekst", tekst=slot,
                                  bron_hash=_hash(slot), volgorde=len(snap["nodes"]), bwb_id="BWBR0004770")]
    return {**snap, "snapshot_id": store.digest(nodes), "nodes": nodes}


def _anker(start: int, eind: int, heel="Alfa Beta Gamma") -> dict:
    return dict(bron_iri=TWO, start=start, eind=eind, tekst=heel[start:eind], bron_hash=_hash(heel))


def test_een_gesplitste_node_is_geen_gewijzigde_wet_en_het_anker_verhuist_exact():
    nodes = store.nodes_van(_gesplitst())
    [s] = bron_signalen([_anker(10, 15)], nodes, set())
    assert (s["stand"], s["herindeeld"], s["fragment_gelijk"], s["tekst_nu"]) == ("gewijzigd", True, False, "Beta Gamma")
    assert s["naar"] == dict(bron_iri=SLOT, start=5, eind=10, tekst="Gamma", bron_hash=_hash("Beta Gamma"))
    assert s["naar"]["tekst"] == nodes[SLOT]["tekst"][s["naar"]["start"]:s["naar"]["eind"]]
    [reden] = _redenen({"actualiteit": "actueel"}, None, [{**s, "vindplaats": "Lid 2"}])
    assert "veranderde niet" in reden and "ook op de gemarkeerde plek" not in reden


def test_een_fragment_in_de_kop_blijft_staan_en_blijft_te_bevestigen():
    [s] = bron_signalen([_anker(0, 4)], store.nodes_van(_gesplitst()), set())
    assert (s["herindeeld"], s["fragment_gelijk"]) == (True, True) and "naar" not in s


def test_een_fragment_over_de_splitsing_heen_krijgt_geen_verzonnen_plek():
    [s] = bron_signalen([_anker(2, 7)], store.nodes_van(_gesplitst()), set())
    assert (s["herindeeld"], s["fragment_gelijk"]) == (True, False) and "naar" not in s
    assert "meer dan één deel" in _redenen({"actualiteit": "actueel"}, None, [{**s, "vindplaats": "Lid 2"}])[0]


def test_meer_slotteksten_volgen_de_documentvolgorde():
    snap = _gesplitst(kop="Alfa", slot="Beta")
    tweede = {**store.nodes_van(snap)[SLOT], "bron_iri": SLOT + "2", "tekst": "Gamma", "bron_hash": _hash("Gamma"),
              "volgorde": 99}
    nodes = {**store.nodes_van(snap), tweede["bron_iri"]: tweede}
    [s] = bron_signalen([_anker(10, 15)], nodes, set())
    assert (s["naar"]["bron_iri"], s["naar"]["start"]) == (SLOT + "2", 0)


def test_een_echte_wijziging_naast_een_slottekst_blijft_een_wijziging():
    [s] = bron_signalen([_anker(10, 15, heel="Alfa Beta Delta")], store.nodes_van(_gesplitst()), set())
    assert "herindeeld" not in s and s["fragment_gelijk"] is False


async def test_na_een_herindeling_vindt_herannotatie_de_opvolger_op_de_slottekst(client, monkeypatch):
    heel = snapshot(TWO, second="Alfa Beta Gamma")
    uit = await store.batch(request(heel, [element(heel, TWO, 10, 15)], batch_id="eerste"), heel, "lex")
    oud = uit["elementen"][0]["id"]
    await _beslis(oud, "approve", heel)

    def _bronstand(snap):
        async def _lees(doel):
            return snap
        monkeypatch.setattr(werkgebieden, "_resolve_bron", _lees)
        monkeypatch.setattr(werkgebieden, "_lees_bron", _lees)

    _bronstand(heel)
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [oud])
    assert (await _herbeoordelingen(client, wg))["begrippen"] == []

    gesplitst = _gesplitst()
    _bronstand(gesplitst)
    [h] = (await _herbeoordelingen(client, wg))["begrippen"]
    [k] = h["koppelingen"]
    assert any("veranderde niet" in r for r in k["redenen"]), k["redenen"]
    assert k["bron"][0]["tekst_nu"] == "Beta Gamma" and k["opnieuw_annoteren"] == [TWO]
    assert k["acties"] == ["loskoppelen"]                       # het oude anker past niet: niet te bevestigen

    # De route die de lijst wijst: de bepaling opnieuw annoteren, met de slottekst eronder.
    revs = {l["bron_iri"]: l["revisie"] for l in (await store.weergave(gesplitst))["lagen"]}
    nieuw = (await store.batch(request(gesplitst, [element(gesplitst, SLOT, 5, 10)], batch_id="herannotatie",
                                       revisions=revs), gesplitst, "lex"))["elementen"][0]["id"]
    [h] = (await _herbeoordelingen(client, wg))["begrippen"]
    [k] = h["koppelingen"]
    [o] = k["opvolgers"]
    assert o["element_id"] == nieuw
    assert ("steun", "Op dezelfde plek in de bepaling.") in {(s["richting"], s["uitleg"]) for s in o["signalen"]}
    assert "herkoppelen" in k["acties"]
    assert b["id"] == h["begrip_id"]


async def test_fragment_nog_letterlijk_dan_bevestigen_met_een_tweede_bewijsstand(client, graaf):
    ids = await _annoteer()
    await _beslis(ids["lid2"], "approve", snapshot())
    wg = await _werkgebied(client)
    b = await _geaccordeerd(client, wg, [ids["lid2"]])

    graaf.tweede_lid = "Beta gamma"                              # "Beta" staat er nog op 0:4
    [h] = (await _herbeoordelingen(client, wg))["begrippen"]
    [k] = h["koppelingen"]
    assert k["bron"][0]["fragment_gelijk"] is True
    assert any("staat er nog letterlijk" in r for r in k["redenen"])
    assert k["acties"] == ["bevestigen", "loskoppelen"]

    r = await client.post(_url(wg, b, "koppelingen", k["koppeling_id"], "bevestigen"),
                          json={"verwachte_revisie": h["revisie"], "motivatie": "Alleen aangevuld."})
    assert r.status_code == 200, r.text
    b2 = (await client.get(_url(wg, b))).json()
    [kb] = b2["koppelingen"]
    assert kb["bewijs_bij_koppelen"] == next(x for x in b["koppelingen"])["bewijs"]      # de stand van toen blijft
    assert kb["bewijs"]["ankers"] == kb["bevestigingen"][-1]["ankers"]                     # lezen toont de bevestigde
    [bev] = kb["bevestigingen"]
    assert (bev["door"], bev["motivatie"]) == ("jurist-a", "Alleen aangevuld.")
    assert b2["status"] == "geaccordeerd" and b2["revisie"] == b["revisie"] + 1
    assert (await _herbeoordelingen(client, wg))["begrippen"] == []

    # Nog eens bevestigen verandert niets.
    r = await client.post(_url(wg, b, "koppelingen", k["koppeling_id"], "bevestigen"),
                          json={"verwachte_revisie": b2["revisie"]})
    assert r.status_code == 200 and r.json()["revisie"] == b2["revisie"]


async def test_een_gewijzigde_annotatie_bevestigen_maakt_haar_weer_actueel(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    await _beslis(ids["lid1"], "edit", snapshot(), wijziging={"klasse": "Rechtsobject"})
    [h] = (await _herbeoordelingen(client, wg, begrip_id=b["id"]))["begrippen"]
    [k] = h["koppelingen"]
    assert k["actualiteit"] == "gewijzigd" and k["toen"]["klasse"] == "Rechtssubject"
    assert k["nu"]["klasse"] == "Rechtsobject"
    assert "De annotatie veranderde (klasse, tekst of anker)." in k["redenen"]
    assert "bevestigen" in k["acties"] and "herkoppelen" not in k["acties"]
    r = await client.post(_url(wg, b, "koppelingen", k["koppeling_id"], "bevestigen"),
                          json={"verwachte_revisie": h["revisie"]})
    [kb] = (await client.get(_url(wg, b))).json()["koppelingen"]
    assert kb["actualiteit"] == "actueel" and kb["bewijs_bij_koppelen"]["klasse"] == "Rechtssubject"
    assert kb["bewijs"]["klasse"] == kb["bevestigingen"][-1]["klasse"] != "Rechtssubject"      # N2
    assert b["status"] == "concept" and r.json()["status"] == "concept"


async def test_een_verdwenen_passage_bevestig_je_niet(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["awr"]])
    async with db.get_engine().begin() as conn:
        await conn.execute(delete(db.annotatie_v2_elementen).where(db.annotatie_v2_elementen.c.id == ids["awr"]))
    [h] = (await _herbeoordelingen(client, wg))["begrippen"]
    [k] = h["koppelingen"]
    assert (k["actualiteit"], k["nu"], k["acties"]) == ("verdwenen", None, ["loskoppelen"])
    r = await client.post(_url(wg, b, "koppelingen", k["koppeling_id"], "bevestigen"),
                          json={"verwachte_revisie": h["revisie"]})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "niet_te_bevestigen"


async def test_herkoppelen_naar_dezelfde_passage_of_buiten_het_werkgebied(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    k = b["koppelingen"][0]
    r = await client.post(_url(wg, b, "koppelingen", k["id"], "herkoppelen"),
                          json={"verwachte_revisie": b["revisie"], "element_id": ids["lid1"]})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "zelfde_passage"
    r = await client.post(_url(wg, b, "koppelingen", k["id"], "herkoppelen"),
                          json={"verwachte_revisie": b["revisie"], "element_id": "bestaat-niet"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "element_buiten_werkgebied"
    r = await client.post(_url(wg, b, "koppelingen", k["id"], "herkoppelen"),
                          json={"verwachte_revisie": b["revisie"] + 5, "element_id": ids["lid2"]})
    assert r.status_code == 412


# --- dekking --------------------------------------------------------------------------------------

async def test_dekking_telt_elk_element_een_keer(client):
    ids = await _annoteer()
    await _beslis(ids["lid1"], "approve", snapshot())
    wg = await _werkgebied(client)
    await _geaccordeerd(client, wg, [ids["lid1"]])
    await _begrip(client, wg, [ids["awr"]], naam="Wet")
    url = f"/v1/werkgebieden/{wg['id']}/dekking"
    d = (await client.get(url)).json()
    per = {e["element_id"]: (e["stand"], e["begrip_af"]) for e in d["elementen"]}
    # Twee maten (P28, besluit V2): een concept-begrip is geland, maar het begrip is nog niet af.
    assert per == {ids["lid1"]: ("gekoppeld", True), ids["awr"]: ("gekoppeld", False), ids["lid2"]: ("te_verwerken", False)}
    assert d["totalen"] == {"te_verwerken": 1, "voorstel": 0, "gekoppeld": 2, "bij_drager": 0, "buiten_behandeling": 0}
    assert (d["geland"], d["begrip_af"], d["begrippen"]) == (2, 1, {"totaal": 2, "af": 1})
    assert d["totaal"] == 3 and d["laatste_run"] is None and d["nieuw_sinds_run"] == 0
    # Alleen een akkoord bevonden markering is beoordeeld; daarop maakt de werkplek een begrip (vraag gebruiker 17 dec 2026).
    beoordeeld = {e["element_id"]: e["beoordeeld"] for e in d["elementen"]}
    assert beoordeeld[ids["lid1"]] is True and beoordeeld[ids["lid2"]] is False
    # Wat een afleidingsregel afleidt reist mee (de tab Markeringen groepeert erop); andere klassen dragen niets.
    assert {e["afleidt"] for e in d["elementen"]} == {""}

    r = await client.post(url + "/buiten-behandeling", json={"element_ids": ["vreemd"], "reden": "x"})
    assert r.status_code == 422 and r.json()["detail"]["element_ids"] == ["vreemd"]
    r = await client.post(url + "/buiten-behandeling",
                          json={"element_ids": [ids["lid2"], ids["lid2"]], "reden": "Alleen een verwijzing."})
    assert r.json() == {"element_ids": [ids["lid2"]]}
    # Twee keer is idempotent.
    assert (await client.post(url + "/buiten-behandeling", json={"element_ids": [ids["lid2"]], "reden": "x"})
            ).json() == {"element_ids": []}
    d = (await client.get(url)).json()
    lid2 = next(e for e in d["elementen"] if e["element_id"] == ids["lid2"])
    assert (lid2["stand"], lid2["buiten_behandeling"]["reden"]) == ("buiten_behandeling", "Alleen een verwijzing.")

    assert (await client.delete(url + f"/buiten-behandeling/{ids['lid2']}")).status_code == 200
    assert (await client.delete(url + f"/buiten-behandeling/{ids['lid2']}")).status_code == 404
    d = (await client.get(url)).json()
    assert next(e for e in d["elementen"] if e["element_id"] == ids["lid2"])["stand"] == "te_verwerken"
    audit = (await client.get(f"/v1/werkgebieden/{wg['id']}/audit")).json()
    acties = [a["actie"] for a in audit["audit"]]
    assert "element-buiten-behandeling" in acties and "element-in-behandeling" in acties


async def _rechtsbetrekking_en_voorwaarde() -> dict[str, str]:
    """Lid 1 als rechtsbetrekking, lid 2 als voorwaarde, artikel 2 AWR als een los rechtssubject."""
    snap = snapshot()

    def el(iri, start, eind, klasse):
        n = store.nodes_van(snap)[iri]
        return dict(klasse=klasse, tekst=n["tekst"][start:eind], ankers=[dict(
            bron_iri=iri, start=start, eind=eind, tekst=n["tekst"][start:eind], bron_hash=n["bron_hash"])])
    uit = await store.batch(request(snap, [el(ONE, 2, 6, "Rechtsbetrekking"), el(TWO, 0, 4, "Voorwaarde")]), snap, "lex")
    snap2 = snapshot2()
    uit2 = await store.batch(request(snap2, [element(snap2, ART2, 0, 4)], batch_id="awr"), snap2, "lex")
    per = {e["eigenaar_iri"]: e["id"] for e in uit["elementen"] + uit2["elementen"]}
    return {"rb": per[ONE], "vw": per[TWO], "awr": per[ART2]}


async def test_een_voorwaarde_bij_haar_drager_is_verwerkt_en_een_los_element_mist_samenhang(client):
    """M01 h.6–7: een voorwaarde krijgt geen begrip, wel een plek bij haar drager. M02 §3.4.2c: een markering zonder
    samenhang met een centrale klasse is een vraag. Per klasse staat de verwachting uit de skill erbij."""
    ids = await _rechtsbetrekking_en_voorwaarde()
    wg = await _werkgebied(client)
    url = f"/v1/werkgebieden/{wg['id']}/dekking"
    d = (await client.get(url)).json()
    per = {e["element_id"]: e for e in d["elementen"]}
    assert {i: (e["stand"], e["verwacht"], e["zonder_samenhang"]) for i, e in per.items()} == {
        ids["rb"]: ("te_verwerken", "begrip", False),          # een centrale klasse is zelf de samenhang
        # Een voorwaarde zonder drager is los: zij hoort bij haar drager (diagram.is_los, skill relaties.md §De maat).
        ids["vw"]: ("te_verwerken", "omschrijving", True),
        ids["awr"]: ("te_verwerken", "begrip", True)}
    assert d["zonder_samenhang"] == 2
    assert [(k["klasse"], k["verwacht"], k["totaal"]) for k in d["per_klasse"]] == [
        ("Rechtssubject", "begrip", 1), ("Rechtsbetrekking", "begrip", 1), ("Voorwaarde", "omschrijving", 1)]

    # Een voorstel van de keten is nog geen oordeel: de voorwaarde blijft open, het AWR-element krijgt wel samenhang.
    revisie = (await store.weergave(snapshot()))["lagen"]
    revs = {l["bron_iri"]: l["revisie"] for l in revisie}
    r = (await rel.leg(RelatieInvoer(van={"soort": "element", "id": ids["rb"]}, naar={"soort": "element", "id": ids["vw"]},
                                     type="voorwaarde", verwachte_revisies={ONE: revs[ONE]}), "jurist"))["relatie"]
    assert r["lifecycle"] == "human_approved"
    # Een drager die zelf nog nergens landt, draagt de voorwaarde nog niet (P28).
    d = (await client.get(url)).json()
    assert {e["element_id"]: e["stand"] for e in d["elementen"]}[ids["vw"]] == "te_verwerken"

    # Zodra de drager een begrip draagt (ook een concept), staat de voorwaarde bij haar drager; een contextkoppeling
    # maakt haar niet zelf geland.
    await _beslis(ids["rb"], "approve", snapshot())
    b = await _begrip(client, wg, [ids["rb"]], naam="Verplichting")
    b = (await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["vw"]], "rol": "context"})).json()
    d = (await client.get(url)).json()
    per = {e["element_id"]: e for e in d["elementen"]}
    assert per[ids["vw"]]["stand"] == "bij_drager" and d["totalen"]["bij_drager"] == 1
    assert next(k for k in d["per_klasse"] if k["klasse"] == "Voorwaarde")["totalen"]["bij_drager"] == 1
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                               "inhoud": {"naam": "Verplichting", **DEFINITIE}})).json()
    for k in b["koppelingen"]:
        b = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                                json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    akkoord = await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})
    assert akkoord.status_code == 200, akkoord.text
    d = (await client.get(url)).json()
    per = {e["element_id"]: e["stand"] for e in d["elementen"]}
    assert (per[ids["rb"]], per[ids["vw"]]) == ("gekoppeld", "bij_drager")

    # Afgewezen: niet meer vastgelegd, dus weer te verwerken.
    revs = {l["bron_iri"]: l["revisie"] for l in (await store.weergave(snapshot()))["lagen"]}
    await rel.beslis(r["id"], RelatieBeslissing(type="reject", verwachte_revisies={ONE: revs[ONE]}), "jurist")
    d = (await client.get(url)).json()
    assert {e["element_id"]: e["stand"] for e in d["elementen"]}[ids["vw"]] == "te_verwerken"


def test_alleen_een_beoordeelde_relatie_naar_een_levende_drager_hangt_een_voorwaarde_op():
    def r(lifecycle, drager_lifecycle="human_approved", type_="voorwaarde"):
        return {"type": type_, "lifecycle": lifecycle, "van": {"soort": "element", "id": "D", "bestaat": True,
                                                              "lifecycle": drager_lifecycle},
                "naar": {"soort": "element", "id": "V"}}
    assert _samenhang([r("human_approved")]) == ({"D", "V"}, {"V": {"D"}})
    assert _samenhang([r("voorgesteld")]) == ({"D", "V"}, {})
    assert _samenhang([r("human_approved", drager_lifecycle="rejected")]) == ({"D", "V"}, {})
    assert _samenhang([r("rejected")]) == (set(), {})
    assert _samenhang([r("human_approved", type_="invoer")]) == ({"D", "V"}, {})


async def test_een_waarde_landt_bij_haar_begrip_zonder_het_te_dragen(client):
    """P28, besluit V1: een waarde of duur krijgt geen eigen begrip, maar landt als `waarde` bij het begrip waar ze bij
    hoort. Ze telt als geland, draagt het begrip niet (geen klasse, geen poort) en maakt het begrip dus niet af."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]], naam="Termijn")
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["lid2"]], "rol": "waarde"})
    assert r.status_code == 200, r.text
    d = (await client.get(f"/v1/werkgebieden/{wg['id']}/dekking")).json()
    per = {e["element_id"]: e for e in d["elementen"]}
    assert (per[ids["lid2"]]["stand"], per[ids["lid2"]]["begrip_af"]) == ("gekoppeld", False)
    assert [x["rol"] for x in per[ids["lid2"]]["begrippen"]] == ["waarde"]
    assert d["begrippen"] == {"totaal": 1, "af": 0}
    kaart = (await client.get(_url(wg, b))).json()
    # De klasse van het begrip komt alleen uit de dragende passages: de waarde telt niet mee.
    assert kaart["klasse"]["uit_passages"] == {next(e["klasse"] for e in d["elementen"] if e["element_id"] == ids["lid1"]): 1}


async def test_een_open_groep_is_een_voorstel_en_wat_de_run_niet_zag_is_nieuw(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    run = await _start(client, wg, 201)
    r = await _uitkomst(client, wg, run, [_groep("G0000001", [ids["lid1"], ids["lid2"]])])
    assert r.status_code == 200, r.text
    url = f"/v1/werkgebieden/{wg['id']}/dekking"
    d = (await client.get(url)).json()
    assert {e["element_id"]: e["stand"] for e in d["elementen"]} == {
        ids["lid1"]: "voorstel", ids["lid2"]: "voorstel", ids["awr"]: "te_verwerken"}
    assert (d["laatste_run"], d["nieuw_sinds_run"]) == (run["id"], 0)

    # Een nieuwe annotatie na de run: de keten zag haar nog niet.
    snap = snapshot()
    view = await store.weergave(snap)
    revs = {l["bron_iri"]: l["revisie"] for l in view["lagen"]}
    extra = (await store.batch(request(snap, [element(snap, ONE, 7, 11)], batch_id="extra", revisions=revs),
                               snap, "lex"))["elementen"][0]["id"]
    d = (await client.get(url)).json()
    assert d["nieuw_sinds_run"] == 1
    assert [e["element_id"] for e in d["elementen"] if e["nieuw_sinds_run"]] == [extra]


# --- opvolgers (zuiver) ---------------------------------------------------------------------------

def test_een_opvolger_die_elders_primair_is_krijgt_een_tegensignaal():
    ref = {"tekst": "Alfa", "klasse": "Rechtssubject", "eigenaar_iri": ONE,
           "ankers": [{"bron_iri": ONE, "start": 2, "eind": 6}]}
    kandidaten = [
        {"id": "oud", "tekst": "Alfa", "klasse": "Rechtssubject", "eigenaar_iri": ONE, "ankers": ref["ankers"]},
        {"id": "ver", "tekst": "alfa", "klasse": "Rechtssubject", "eigenaar_iri": ONE,
         "ankers": [{"bron_iri": ONE, "start": 7, "eind": 11}]},
        {"id": "hier", "tekst": "Alfa", "klasse": "Rechtsobject", "eigenaar_iri": ONE,
         "ankers": [{"bron_iri": ONE, "start": 2, "eind": 6}]},
        {"id": "weg", "tekst": "Alfa", "klasse": "Rechtssubject", "eigenaar_iri": ONE, "verouderd": True,
         "ankers": ref["ankers"]},
        {"id": "elders", "tekst": "Alfa", "klasse": "Rechtssubject", "eigenaar_iri": TWO,
         "ankers": [{"bron_iri": TWO, "start": 0, "eind": 4}]},
    ]
    uit = opvolgers(ref, "oud", kandidaten, {"ver": {"begrip_id": "B2", "naam": "Ander"}}, "B1", "duiding")
    assert [o["element_id"] for o in uit] == ["hier", "ver"]       # dezelfde plek eerst
    ver = {s["uitleg"] for s in uit[1]["signalen"]}
    assert "Zelfde tekst, op hoofdletters en spaties na." in ver
    assert 'Duidt al het begrip "Ander" aan; als duiding kan het hier niet.' in ver
    assert "Andere JAS-klasse: Rechtssubject → Rechtsobject." in {s["uitleg"] for s in uit[0]["signalen"]}
