"""Aanvullen en naspelen zonder Lex (G10e, plan methode-gaten fase 2e): de signalen van 3c met hun besluiten, het
naspelen van 4a met een open punt aan een stap, opnieuw naspelen na een wijziging (K4), de begrippen uit een naspeling
waarin alles klopte (V3), de controles van M02 §3.6.1 en het rapport."""
from __future__ import annotations

from sqlalchemy import insert, select, update

from app import db
from app import werkgebied_export as export
from gedeelde_bron import ART, ONE, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _accordeer_begrip, _annoteer, _begrip, _keur_goed
from test_scenarios import _happy, _url, _wg_met_voorbeelden


async def _klasse(eid: str, klasse: str) -> None:
    e = db.annotatie_v2_elementen
    async with db.get_engine().begin() as conn:
        inhoud = (await conn.execute(select(e.c.inhoud).where(e.c.id == eid))).scalar()
        await conn.execute(update(e).where(e.c.id == eid).values(inhoud={**inhoud, "klasse": klasse}))


async def _opzet(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _wg_met_voorbeelden(client), bron_iri=ART))["werkgebied"]
    return wg, ids


async def _zonder_passage(b: dict) -> dict:
    """De koppeling van het begrip afgewezen: het begrip draagt dan geen bron meer (`begrip_store.met_passage`)."""
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrip_koppelingen).where(db.begrip_koppelingen.c.begrip_id == b["id"])
                           .values(beoordeling="afgewezen"))
    return b


def _kaal(stappen: list[dict]) -> list[dict]:
    """De stappen zoals een client ze terugstuurt: zonder wat de api bij het lezen toevoegt."""
    weg = {"nr", "deelvragen"}

    def schoon(x):
        if isinstance(x, dict):
            return {k: schoon(v) for k, v in x.items()
                    if k not in weg and k not in ("bestaat", "label", "stand") and not k.endswith(("_bestaat", "_label"))}
        if isinstance(x, list):
            return [schoon(v) for v in x]
        return x
    return [schoon(st) for st in stappen]


# --- 3c: de signalen --------------------------------------------------------------------------------------

async def test_de_drie_signalen_en_een_besluit(client):
    wg, ids = await _opzet(client)
    await _klasse(ids["rs"], "Rechtsbetrekking")
    schuld = await _begrip(client, wg, "belastingschuld", ids["rs"])
    # Zonder passage draagt het begrip geen bron; met een passage zou het rechtsfeit er een hebben.
    oud = await _zonder_passage(await _begrip(client, wg, "uitstel", ids["ar"]))
    stap_feit = {"gebeurtenis": "verlenen van uitstel", "soort": "handeling", "rechtsfeit": {"begrip_id": oud["id"]}}
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[stap_feit])})).json()
    st = s["inhoud"]["stappen"][0]

    # Bij lezen: het begrip op een rechtsbetrekking dat in geen stap staat, en het rechtsfeit zonder bron.
    open_ = {x["soort"]: x for x in s["signalen"]["open"]}
    assert set(open_) == {"begrip_zonder_stap", "rechtsfeit_zonder_bron"}
    assert open_["begrip_zonder_stap"]["sleutel"] == f"begrip_zonder_stap:{schuld['id']}"
    assert "“belastingschuld”" in open_["begrip_zonder_stap"]["melding"] and "variant" in open_["begrip_zonder_stap"]["melding"]
    assert open_["rechtsfeit_zonder_bron"]["sleutel"] == f"rechtsfeit_zonder_bron:{st['id']}"
    assert open_["rechtsfeit_zonder_bron"]["stappen"][0]["nr"] == "S01.1"
    assert (await client.get(_url(wg)))  .json()["scenarios"][0]["signalen"] == s["signalen"]
    assert (await client.get(_url(wg, s["id"], "signalen"))).json() == s["signalen"]

    # Het begrip vervangen (dat vraagt weer een passage): de stap noemt nu een vervangen begrip, met de opvolger.
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrip_koppelingen).where(db.begrip_koppelingen.c.begrip_id == oud["id"])
                           .values(beoordeling="open"))
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen/{oud['id']}/nieuwe-betekenis",
                          json={"verwachte_revisie": oud["revisie"], "reden": "Een andere betekenis."})
    assert r.status_code == 201, r.text
    opvolger = r.json()
    sig = (await client.get(_url(wg, s["id"], "signalen"))).json()
    vervangen = next(x for x in sig["open"] if x["soort"] == "vervangen_begrip")
    assert vervangen["sleutel"] == f"vervangen_begrip:{oud['id']}"
    assert vervangen["opvolger"]["id"] == opvolger["id"] and "S01.1" in vervangen["melding"]

    # Hoort er niet in: het signaal verdwijnt (de reden is optioneel (besluit gebruiker 10 dec 2026)); voor iets dat er niet is, niet.
    besluit_url = _url(wg, s["id"], "signalen", "besluiten")
    r = await client.post(besluit_url, json={"sleutel": "begrip_zonder_stap:bestaat-niet", "reden": "x"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "onbekend_signaal"
    r = await client.post(besluit_url, json={"sleutel": f"begrip_zonder_stap:{schuld['id']}",
                                             "reden": "Een belastingschuld ontstaat buiten dit werkgebied."})
    assert r.status_code == 200, r.text
    assert "begrip_zonder_stap" not in {x["soort"] for x in r.json()["open"]}
    (b,) = r.json()["besloten"]
    assert b["besluit"]["reden"].startswith("Een belastingschuld") and b["besluit"]["door"] == "jurist-a"
    # Het scenario verandert er niet door.
    assert (await client.get(_url(wg, s["id"]))).json()["revisie"] == 1

    # Terugnemen: het signaal staat weer open.
    r = await client.delete(besluit_url, params={"sleutel": f"begrip_zonder_stap:{schuld['id']}"})
    assert r.status_code == 200 and "begrip_zonder_stap" in {x["soort"] for x in r.json()["open"]}
    assert (await client.delete(besluit_url, params={"sleutel": "begrip_zonder_stap:x"})).status_code == 404

    async with db.get_engine().connect() as conn:
        acties = (await conn.execute(select(db.werkgebied_audit.c.actie).where(
            db.werkgebied_audit.c.werkgebied_id == wg["id"]))).scalars().all()
    assert {"scenario-signaal-besloten", "scenario-signaal-heropend"} <= set(acties)


async def test_een_begrip_in_een_stap_of_via_zijn_markering_geeft_geen_signaal(client):
    wg, ids = await _opzet(client)
    await _klasse(ids["rs"], "Rechtsfeit")
    await _begrip(client, wg, "verzoek", ids["rs"])
    # De stap noemt de markering, niet het begrip: het begrip komt dan toch in de stap voor. De markering is ook de bron.
    stap = {"gebeurtenis": "indienen van een verzoek", "rechtsfeit": {"markering_id": ids["rs"]},
            "rechtsgevolgen": [{"effect": "ontstaat", "rechtsbetrekking": {"tekst": "verzoek in behandeling"}}]}
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[stap])})).json()
    assert s["signalen"] == {"open": [], "besloten": []}


# --- de controles van M02 §3.6.1 -------------------------------------------------------------------------

async def test_de_onderbouwing_van_de_stappen(client):
    wg, ids = await _opzet(client)
    sel = wg["bronnen"][0]["id"]
    stappen = [{"gebeurtenis": "verlenen van uitstel", "rechtsfeit": {"markering_id": ids["ar"]},
                "toestand_voor": [{"tekst": "belastingschuld"},
                                  {"tekst": "aanslag", "bronnen": [{"soort": "bronselectie", "id": sel}]}]},
               {"gebeurtenis": "betalen", "rechtsfeit": {"markering_id": ids["var"]}, "bronnen": [],
                "buiten_werkgebied": {"reden": "Betalen valt erbuiten."}}]
    await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=stappen)})
    c = (await client.get(_url(wg, "controle"))).json()
    o = c["onderbouwing"]
    # Het rechtsfeit is een markering, dus het heeft een bron; maar er is geen rechtsgevolg. Een vrije rechtsbetrekking
    # zonder bron telt, die met een bronselectie niet. Een stap buiten het werkgebied telt niet mee.
    assert o["rechtsfeiten_zonder_bron"] == []
    assert [x["nr"] for x in o["rechtsfeiten_zonder_gevolg"]] == ["S01.1"]
    assert [(x["nr"], x["toestand"], x["tekst"]) for x in o["rechtsbetrekkingen_zonder_bron"]] == [
        ("S01.1", "voor", "belastingschuld")]
    assert o["in_orde"] is False
    # De `in_orde` van 1e staat er los van.
    assert c["in_orde"] is False and c["stappen_zonder_deelvraag"]

    # Verdwijnt de markering, dan heeft het rechtsfeit geen bron meer.
    async with db.get_engine().begin() as conn:
        await conn.execute(db.annotatie_v2_elementen.delete().where(db.annotatie_v2_elementen.c.id == ids["ar"]))
    o = (await client.get(_url(wg, "controle"))).json()["onderbouwing"]
    assert [x["nr"] for x in o["rechtsfeiten_zonder_bron"]] == ["S01.1"]



async def test_een_begrip_met_een_passage_is_een_bron_net_als_in_de_herleiding(client):
    """Toets en herleiding gebruiken één regel (`begrip_store.met_passage`): een rechtsbetrekking of rechtsfeit dat naar
    een begrip met een passage verwijst, heeft een bron (acceptatietest fase 3, 8 dec 2026: de toets meldde "geen bron"
    terwijl de herleiding het begrip bij lid 1 liet uitkomen). Zonder passage, of met alleen een afgewezen koppeling, heeft
    het er in beide geen."""
    wg, ids = await _opzet(client)
    met = await _begrip(client, wg, "uitstel", ids["ar"])
    zonder = await _zonder_passage(await _begrip(client, wg, "betalingsregeling", ids["var"]))
    stappen = [{"gebeurtenis": "verlenen van uitstel", "rechtsfeit": {"begrip_id": met["id"]},
                "rechtsgevolgen": [{"effect": "ontstaat", "rechtsbetrekking": {"tekst": "uitstel"}}],
                "toestand_na": [{"tekst": "uitstel", "verwijzing": {"soort": "begrip", "id": met["id"]}}]},
               {"gebeurtenis": "treffen van een regeling", "rechtsfeit": {"begrip_id": zonder["id"]},
                "rechtsgevolgen": [{"effect": "ontstaat", "rechtsbetrekking": {"tekst": "regeling"}}],
                "toestand_na": [{"tekst": "regeling", "verwijzing": {"soort": "begrip", "id": zonder["id"]}}]}]
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=stappen)})).json()
    o = (await client.get(_url(wg, "controle"))).json()["onderbouwing"]
    assert [x["nr"] for x in o["rechtsfeiten_zonder_bron"]] == ["S01.2"]
    assert [(x["nr"], x["toestand"]) for x in o["rechtsbetrekkingen_zonder_bron"]] == [("S01.2", "na")]
    assert [x["sleutel"] for x in s["signalen"]["open"] if x["soort"] == "rechtsfeit_zonder_bron"] == [
        f"rechtsfeit_zonder_bron:{s['inhoud']['stappen'][1]['id']}"]

    # De herleiding zegt hetzelfde: de eerste stap komt bij lid 1 uit, de tweede bij geen bronnode.
    h = (await client.get(f"/v1/werkgebieden/{wg['id']}/herleiding")).json()
    stap = {r["id"]: r for g in h["groepen"] if g["soort"] == "stap" for r in g["rijen"]}
    een, twee = (stap[st["id"]] for st in s["inhoud"]["stappen"])
    assert not een["zonder_bron"] and [b["id"] for b in een["bronnen"]] == [ONE]
    assert twee["zonder_bron"]

    # De toets leest dezelfde controle: alleen de tweede stap mist een bron.
    t = (await client.get(f"/v1/werkgebieden/{wg['id']}/toets")).json()
    items = [i for a in t["aspecten"] if a["sleutel"] == "praktijkvoorbeelden" for i in a["items"]]
    zonder = [(i["label"], p) for i in items for p in i["punten"] if "geen bron" in p]
    assert len(zonder) == 3 and all("S01.2" in label or "S01.2" in p for label, p in zonder), zonder


# --- 4a: naspelen ------------------------------------------------------------------------------------------

async def test_een_naspeling_met_een_open_punt_aan_de_stap(client):
    wg, ids = await _opzet(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    st1, st2 = [x["id"] for x in s["inhoud"]["stappen"]]
    assert s["naspeling"] is None

    r = await client.post(_url(wg, s["id"], "naspelingen"))
    assert r.status_code == 201, r.text
    n = r.json()
    assert (n["scenario_revisie"], n["afgerond"], n["actueel"]) == (1, None, True)
    assert n["telling"] == {"klopt": 0, "klopt_niet": 0, "onduidelijk": 0, "open": 2}
    # Nog eens beginnen: dezelfde naspeling.
    r = await client.post(_url(wg, s["id"], "naspelingen"))
    assert r.status_code == 200 and r.json()["id"] == n["id"]

    oordeel = lambda stap, **b: client.post(_url(wg, s["id"], "naspelingen", n["id"], "oordelen"), json={"stap_id": stap, **b})  # noqa: E731
    # Een onbekende stap: 404. (Onduidelijk mag zonder reden (besluit gebruiker 10 dec 2026).)
    assert (await oordeel("st-0000000000", oordeel="klopt")).status_code == 404

    r = await oordeel(st1, oordeel="klopt")
    assert r.status_code == 200, r.text
    assert r.json()["afgerond"] is None
    r = await oordeel(st2, oordeel="klopt_niet", reden="Uitstel wordt op verzoek verleend, niet ambtshalve.")
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["afgerond"] and n["telling"] == {"klopt": 1, "klopt_niet": 1, "onduidelijk": 0, "open": 0}
    assert n["begrippen"] is None  # niet alles klopte
    punt_id = n["stappen"][1]["open_punt_id"]
    assert n["stappen"][1]["nr"] == "S01.2" and punt_id

    # Het open punt hangt aan de stap en noemt scenario en stap.
    p = (await client.get(f"/v1/werkgebieden/{wg['id']}/open-punten/{punt_id}")).json()
    assert p["soort"] == "onderzoekspunt" and p["status"] == "open"
    assert p["inhoud"]["hangt_aan"] == [{"soort": "stap", "id": st2, "geval": "", "rol": "", "scenario": s["id"],
                                         "bestaat": True}]
    assert "S01" in p["inhoud"]["vraag"] and "S01.2" in p["inhoud"]["vraag"] and "ambtshalve" in p["inhoud"]["vraag"]
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/open-punten", params={"aan": "stap", "aan_id": st2, "labels": "true"})
    (gevonden,) = r.json()["open_punten"]
    assert gevonden["inhoud"]["hangt_aan"][0]["label"] == "stap S01.2 “verlenen van uitstel” van scenario S01"
    # Een tweede klopt-niet op dezelfde stap maakt geen tweede punt.
    n = (await oordeel(st2, oordeel="klopt_niet", reden="Anders verwoord.")).json()
    assert n["stappen"][1]["open_punt_id"] == punt_id
    assert len((await client.get(f"/v1/werkgebieden/{wg['id']}/open-punten")).json()["open_punten"]) == 1

    # Het scenario toont de laatste naspeling.
    sc = (await client.get(_url(wg, s["id"]))).json()
    assert sc["naspeling"]["id"] == n["id"] and sc["naspeling"]["opnieuw_naspelen"] is False
    assert sc["naspeling"]["telling"]["klopt_niet"] == 1
    assert [x["id"] for x in (await client.get(_url(wg, s["id"], "naspelingen"))).json()["naspelingen"]] == [n["id"]]

    # Een open punt aan een stap die niet in het genoemde scenario staat, of zonder scenario, kan niet.
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/open-punten", json={"inhoud": {
        "soort": "onderzoekspunt", "vraag": "x", "hangt_aan": [{"soort": "stap", "id": st2, "scenario": "ander"}]}})
    assert r.status_code == 422
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/open-punten", json={"inhoud": {
        "soort": "onderzoekspunt", "vraag": "x", "hangt_aan": [{"soort": "stap", "id": st2}]}})
    assert r.status_code == 422

    async with db.get_engine().connect() as conn:
        acties = (await conn.execute(select(db.werkgebied_audit.c.actie).where(
            db.werkgebied_audit.c.werkgebied_id == wg["id"]))).scalars().all()
    assert acties.count("scenario-nagespeeld") == 1 and acties.count("scenario-stap-nagespeeld") == 3


async def test_opnieuw_naspelen_na_een_wijziging(client):
    wg, ids = await _opzet(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    n = (await client.post(_url(wg, s["id"], "naspelingen"))).json()
    st1 = s["inhoud"]["stappen"][0]["id"]
    await client.post(_url(wg, s["id"], "naspelingen", n["id"], "oordelen"),
                      json={"stap_id": st1, "oordeel": "klopt"})

    # Accorderen verandert de inhoud niet: geen signaal.
    s = (await client.post(_url(wg, s["id"], "accorderen"), json={"verwachte_revisie": 1})).json()
    assert s["naspeling"]["opnieuw_naspelen"] is False
    assert "opnieuw_naspelen" not in {x["soort"] for x in s["signalen"]["open"]}

    # Een wijziging van de inhoud wel. De oude naspeling is een historisch feit: oordelen kan niet meer.
    inhoud = {**_happy(wg, naam="Anders"), "stappen": _kaal(s["inhoud"]["stappen"])}
    s = (await client.patch(_url(wg, s["id"]), json={"verwachte_revisie": 2, "inhoud": inhoud})).json()
    assert s["naspeling"]["opnieuw_naspelen"] is True
    (sig,) = [x for x in s["signalen"]["open"] if x["soort"] == "opnieuw_naspelen"]
    assert sig["beslisbaar"] is False and "revisie 1" in sig["melding"]
    r = await client.post(_url(wg, s["id"], "signalen", "besluiten"), json={"sleutel": sig["sleutel"], "reden": "Nee"})
    assert r.status_code == 422
    r = await client.post(_url(wg, s["id"], "naspelingen", n["id"], "oordelen"),
                      json={"stap_id": st1, "oordeel": "klopt"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "scenario_gewijzigd"
    assert (await client.get(_url(wg, s["id"], "naspelingen", n["id"]))).json()["actueel"] is False

    # Een nieuwe naspeling op de revisie van nu; het signaal blijft tot die er is.
    r = await client.post(_url(wg, s["id"], "naspelingen"))
    assert r.status_code == 201 and r.json()["id"] != n["id"] and r.json()["scenario_revisie"] == 3
    s = (await client.get(_url(wg, s["id"]))).json()
    assert s["naspeling"]["opnieuw_naspelen"] is False
    assert "opnieuw_naspelen" not in {x["soort"] for x in s["signalen"]["open"]}


async def test_naspelen_toont_begrippen_en_regels_en_legt_de_begrippen_vast(client):
    wg, ids = await _opzet(client)
    await _keur_goed(ids["ar"])
    uitstel = await _begrip(client, wg, "uitstel", ids["ar"])
    await _accordeer_begrip(client, wg, uitstel)
    concept = await _begrip(client, wg, "termijn", ids["var"])
    # Een regel met een drager op de markering van het rechtsfeit.
    nu = db.utcnow()
    async with db.get_engine().begin() as conn:
        await conn.execute(insert(db.regels).values(
            id="regel-1", werkgebied_id=wg["id"], status="concept", revisie=1, inhoud={"regelbegrip_id": uitstel["id"]},
            herkomst="jurist", aangemaakt_door="jurist-a", aangemaakt=nu, gewijzigd=nu))
        await conn.execute(insert(db.regel_dragers).values(
            id="drager-1", regel_id="regel-1", werkgebied_id=wg["id"], element_id=ids["ar"], rol="grondslag", geval="",
            bewijs={}, beoordeling="open", toegevoegd_door="jurist-a", toegevoegd=nu))
    stappen = [{"gebeurtenis": "verlenen van uitstel", "rechtsfeit": {"markering_id": ids["ar"]}},
               {"gebeurtenis": "verstrijken van de termijn", "soort": "tijdsverloop",
                "toestand_na": [{"verwijzing": {"soort": "begrip", "id": concept["id"]}}]}]
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=stappen)})).json()
    st1, st2 = [x["id"] for x in s["inhoud"]["stappen"]]

    ctx = (await client.get(_url(wg, s["id"], "naspelen"))).json()
    assert ctx["revisie"] == 1 and [x["nr"] for x in ctx["stappen"]] == ["S01.1", "S01.2"]
    assert [(b["naam"], b["status"]) for b in ctx["stappen"][0]["begrippen"]] == [("uitstel", "geaccordeerd")]
    assert [(x["id"], x["naam"], x["status"]) for x in ctx["stappen"][0]["regels"]] == [("regel-1", "uitstel", "concept")]
    assert [(b["naam"], b["status"]) for b in ctx["stappen"][1]["begrippen"]] == [("termijn", "concept")]
    assert ctx["stappen"][1]["regels"] == []

    n = (await client.post(_url(wg, s["id"], "naspelingen"))).json()
    for st in (st1, st2):
        n = (await client.post(_url(wg, s["id"], "naspelingen", n["id"], "oordelen"),
                      json={"stap_id": st, "oordeel": "klopt"})).json()
    # Alles klopte: de geaccordeerde begrippen met hun revisie, voor G6. Een concept niet. Geen status gevalideerd.
    assert n["afgerond"] and n["begrippen"] == [{"id": uitstel["id"], "naam": "uitstel",
                                                 "revisie": n["begrippen"][0]["revisie"]}]
    b = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/{uitstel['id']}")).json()
    assert b["status"] == "geaccordeerd" and n["begrippen"][0]["revisie"] == b["revisie"]


async def test_een_scenario_wissen_neemt_naspelingen_en_besluiten_mee(client):
    wg, ids = await _opzet(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    await client.post(_url(wg, s["id"], "naspelingen"))
    assert (await client.delete(_url(wg, s["id"]), params={"verwachte_revisie": 1})).status_code == 200
    async with db.get_engine().connect() as conn:
        assert (await conn.execute(select(db.scenario_naspelingen).where(
            db.scenario_naspelingen.c.scenario_id == s["id"]))).first() is None
    # Een scenario zonder stappen speel je niet na.
    leeg = (await client.post(_url(wg), json={"inhoud": {"naam": "Leeg"}})).json()
    r = await client.post(_url(wg, leeg["id"], "naspelingen"))
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "geen_stappen"


# --- het rapport --------------------------------------------------------------------------------------------

async def test_het_rapport_noemt_de_naspeling_de_signalen_en_de_onderbouwing(client):
    from app import scenario_controle, scenario_store, werkgebied_store
    from app.werkgebied_rapport import scenarios_regels
    wg, ids = await _opzet(client)
    uitstel = await _zonder_passage(await _begrip(client, wg, "uitstel", ids["ar"]))
    stap = {"gebeurtenis": "verlenen van uitstel", "rechtsfeit": {"begrip_id": uitstel["id"]}}
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg, stappen=[stap])})).json()
    n = (await client.post(_url(wg, s["id"], "naspelingen"))).json()
    await client.post(_url(wg, s["id"], "naspelingen", n["id"], "oordelen"),
                      json={"stap_id": s["inhoud"]["stappen"][0]["id"], "oordeel": "onduidelijk", "reden": "Welk moment?"})
    data = {"werkgebied": await werkgebied_store.haal(wg["id"]), "scenarios": await scenario_store.lijst(wg["id"]), "begrippen": [],
            "controle": await scenario_controle.controle(wg["id"])}
    (sc,) = export._scenarios(data, {})
    assert sc.naspeling.startswith("Nagespeeld op revisie 1 (") and sc.naspeling.endswith("0 klopt, 0 klopt niet, 1 onduidelijk.")
    assert sc.signalen == ["S01.1 heeft een rechtsfeit, maar geen bron."]
    a = export._afbakening(data)
    assert a.rechtsfeiten_zonder_bron == ["S01.1 verlenen van uitstel"]
    assert a.rechtsfeiten_zonder_gevolg == ["S01.1 verlenen van uitstel"]
    tekst = [t for _s, t in scenarios_regels([sc], a)]
    assert sc.naspeling in tekst and "– S01.1 heeft een rechtsfeit, maar geen bron." in tekst
    assert "Onderbouwing van de stappen" in tekst and "Rechtsfeiten zonder rechtsgevolg:" in tekst
    # Nooit nagespeeld zegt dat.
    assert "Nog niet nagespeeld." in [t for _s, t in scenarios_regels([sc.model_copy(update={"naspeling": ""})])]


def test_het_rapport_noemt_een_stap_een_markering_en_een_telling_goed():
    """Drie fouten uit de acceptatietest van fase 3 (8 dec 2026): een open punt aan een stap heette "regel st-…", er
    stond "1 stappen nog open", en een markering zonder vindplaats gaf "(Tijdsaanduiding, )"."""
    data = {"scenarios": [{"sid": "S01", "inhoud": {"stappen": [{"id": "st-1", "nr": "S01.2",
                                                                    "gebeurtenis": "verlenen van uitstel"}]}}],
            "inventaris": {"elementen": [{"id": "m1", "tekst": "binnen zes weken", "klasse": "Tijdsaanduiding",
                                          "bron_iri": ""}], "afgewezen": []},
            "regels": [], "begrippen": [], "werkgebied": {}}
    assert export._aanhaking({"soort": "stap", "id": "st-1", "scenario": "s1"}, data, {}) == \
        "stap S01.2 “verlenen van uitstel” van scenario S01"
    assert export._aanhaking({"soort": "stap", "id": "st-weg", "scenario": "s1"}, data, {}) == \
        "stap st-weg (bestaat niet meer)"
    assert export._aanhaking({"soort": "markering", "id": "m1"}, data, {}) == \
        "markering “binnen zes weken” (Tijdsaanduiding)"

    n = {"scenario_revisie": 2, "begonnen": "2026-12-08T10:00:00+00:00", "afgerond": None,
         "telling": {"klopt": 0, "klopt_niet": 0, "onduidelijk": 0, "open": 1}}
    assert "; 1 stap nog open." in export._naspeling_zin(n)
    assert "; 3 stappen nog open." in export._naspeling_zin({**n, "telling": {**n["telling"], "open": 3}})


async def test_opnieuw_naspelen_op_gelijke_inhoud_laat_een_gevalideerd_scenario_staan(client):
    """Review dec 2026, AW5: zolang een nieuwe naspeling op dezelfde inhoud loopt, telt de laatste afgeronde. Pas als de
    nieuwe af is, telt die."""
    wg, ids = await _opzet(client)
    s = (await client.post(_url(wg), json={"inhoud": _happy(wg)})).json()
    stappen = [st["id"] for st in s["inhoud"]["stappen"]]

    async def speel(oordeel: str) -> dict:
        n = (await client.post(_url(wg, s["id"], "naspelingen"))).json()
        for st in stappen:
            r = await client.post(_url(wg, s["id"], "naspelingen", n["id"], "oordelen"),
                                  json={"stap_id": st, "oordeel": oordeel, **({"reden": "x"} if oordeel != "klopt" else {})})
            assert r.status_code == 200, r.text
        return n

    eerste = await speel("klopt")
    s = (await client.post(_url(wg, s["id"], "accorderen"), json={"verwachte_revisie": 1})).json()
    assert s["stand"]["status"] == "gevalideerd"
    tweede = (await client.post(_url(wg, s["id"], "naspelingen"))).json()
    assert tweede["id"] != eerste["id"]
    s = (await client.get(_url(wg, s["id"]))).json()
    assert s["stand"]["status"] == "gevalideerd"
    assert (s["naspeling"]["id"], s["naspeling"]["lopend"]) == (eerste["id"], tweede["id"])
    # De nieuwe naspeling af, met een stap die niet klopt: die telt nu.
    for st in stappen:
        await client.post(_url(wg, s["id"], "naspelingen", tweede["id"], "oordelen"),
                          json={"stap_id": st, "oordeel": "klopt_niet", "reden": "x"})
    s = (await client.get(_url(wg, s["id"]))).json()
    assert s["naspeling"]["id"] == tweede["id"] and "lopend" not in s["naspeling"]
    assert s["stand"]["status"] == "geaccordeerd"
