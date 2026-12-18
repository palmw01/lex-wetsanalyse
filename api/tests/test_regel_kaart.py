"""Lex werkt een regel uit (ADR-021 bijlage B, PR 7): kaartruns en voorstellen per blok. Een voorstel wijzigt niets;
pas *Overnemen* door de jurist raakt de regel, met revisie en audit. Het agent-token mag de run, niet het besluit."""
from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app import agent_toegang, auth, db
from app.regel_kaart_contracts import KaartRunStart, VoorstelInvoer
from test_regels import _accordeer, _inhoud, _klaar, _maak, _opzet, _patch, _url, b_
from gedeelde_bron import _bron, _nieuw, client, database, graaf  # noqa: F401


def _w(waarde: str) -> dict:
    return {"soort": "waarde", "waarde": waarde}


def _gedeeld(b, getal="600") -> list[dict]:
    """Het termijnbedrag is <getal> gedeeld door het aantal termijnen."""
    return [{"uitkomst": [_w(getal), {"soort": "woord", "woord": "gedeeld_door"}, b_(b["in"])]}]


async def _start(client, wg, regel, actie, status=201, **extra) -> dict:
    r = await client.post(_url(wg, regel["id"], "kaart-runs"), json={"actie": actie, **extra})
    assert r.status_code == status, r.text
    return r.json()


async def _uitkomst(client, wg, regel, run, voorstellen, status=200, **extra) -> dict:
    r = await client.put(_url(wg, regel["id"], "kaart-runs", run["id"], "uitkomst"),
                         json={"invoer_id": run["invoer_id"], "voorstellen": voorstellen, "model": "m",
                               "promptversie": "p1", "tokens": 10, **extra})
    assert r.status_code == status, r.text
    return r.json()


async def _voorstellen(client, wg, regel, **params) -> list[dict]:
    r = await client.get(_url(wg, regel["id"], "kaart-voorstellen"), params=params)
    assert r.status_code == 200, r.text
    return r.json()["voorstellen"]


async def _neem(client, wg, regel, voorstel, status=200, **extra):
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", voorstel["id"], "overnemen"),
                          json={"verwachte_revisie": regel["revisie"], **extra})
    assert r.status_code == status, r.text
    return r.json()


async def _gevallenvoorstel(client, wg, regel, b, getal="600") -> dict:
    run = await _start(client, wg, regel, "regel")
    await _uitkomst(client, wg, regel, run, [{"blok": "gevallen", "gevallen": _gedeeld(b, getal), "aandacht": "groen"}])
    return next(v for v in await _voorstellen(client, wg, regel) if v["run_id"] == run["id"])


async def test_een_run_legt_de_invoer_vast_en_is_idempotent(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    run = await _start(client, wg, regel, "regel")
    assert (run["status"], run["nieuw"], run["basis_revisie"], run["op_voorstel_id"]) == ("wacht", True, 1, None)
    assert (await _start(client, wg, regel, "regel", 200))["id"] == run["id"]
    r = await client.get(_url(wg, regel["id"], "kaart-runs", run["id"]), params={"invoer": True})
    invoer = r.json()["invoer"]
    assert invoer["regel"]["id"] == regel["id"] and invoer["regel"]["regeltekst"]["tekst"]
    # De lijst waaruit Lex kiest: de begrippen van het werkgebied, zonder regelbegrip en uitvoer, en de woorden.
    assert [x["begrip_id"] for x in invoer["termen"]["begrippen"]] == [b["in"]["id"]]
    assert invoer["termen"]["begrippen"][0]["waardebereik"]["soort"] == "aantal"
    assert {"code": "gedeeld_door", "label": "gedeeld door"}.items() <= next(
        w for w in invoer["termen"]["woorden"] if w["code"] == "gedeeld_door").items()
    lopend = (await client.post(_url(wg, regel["id"], "kaart-runs", run["id"], "loopt"))).json()
    assert lopend["status"] == "loopt"
    # Mislukt: een nieuwe start maakt een nieuwe run.
    weg = (await client.post(_url(wg, regel["id"], "kaart-runs", run["id"], "mislukt"), json={"reden": "stuk"})).json()
    assert (weg["status"], weg["reden"]) == ("mislukt", "stuk")
    assert (await _start(client, wg, regel, "regel"))["id"] != run["id"]
    assert (await client.get(_url(wg, regel["id"], "kaart-runs", "bestaat-niet"))).status_code == 404


async def test_gevallen_voorstellen_toetsen_tonen_en_overnemen(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    run = await _start(client, wg, regel, "regel")
    uit = await _uitkomst(client, wg, regel, run, [
        {"blok": "gevallen", "gevallen": _gedeeld(b), "motivatie": "  art. 1  lid 2 ", "aandacht": "groen"},
        # De uitvoer staat niet in de lijst (en is geen invoer van haar eigen regel).
        {"blok": "gevallen", "gevallen": [{"uitkomst": [b_(b["uit"])]}]},
        {"blok": "uitleg", "tekst": "Hoort niet bij de actie regel."},
    ], melding="Twee lezingen.")
    assert len(uit["voorstellen"]) == 1
    v = uit["voorstellen"][0]
    assert (v["blok"], v["status"], v["motivatie"], v["verouderd"], v["wacht_op_regel"]) == (
        "gevallen", "open", "art. 1 lid 2", False, False)
    assert "600" in v["regeltekst"]["tekst"] and "markdown" in v["regeltekst"]
    assert [len(g["zinnen"]) for g in v["regeltekst"]["gevallen"]] == [len(g["tekst"].split("\n"))
                                                                       for g in v["regeltekst"]["gevallen"]]
    assert set(v["poort"]) == {"mag", "redenen"} and not v["poort"]["mag"]
    assert v["basis"] == {"revisie": 1, "gevallen": regel["inhoud"]["gevallen"]}
    melding = (await client.get(_url(wg, regel["id"], "kaart-runs", run["id"]))).json()["melding"]
    assert melding.splitlines()[0] == "Twee lezingen." and "Voorstel 2 viel weg" in melding and "Voorstel 3" in melding
    # Dezelfde uitkomst nog eens: hetzelfde; een andere: 409. Een andere invoer: 422.
    await _uitkomst(client, wg, regel, run, [{"blok": "gevallen", "gevallen": _gedeeld(b), "motivatie": "  art. 1  lid 2 ",
                                             "aandacht": "groen"},
                                            {"blok": "gevallen", "gevallen": [{"uitkomst": [b_(b["uit"])]}]},
                                            {"blok": "uitleg", "tekst": "Hoort niet bij de actie regel."}],
                    melding="Twee lezingen.")
    await _uitkomst(client, wg, regel, run, [], 409)
    await _uitkomst(client, wg, regel, run, [], 422, invoer_id="anders")
    # Een klare run met een open voorstel komt terug bij dezelfde start.
    assert (await _start(client, wg, regel, "regel", 200))["id"] == run["id"]

    na = await _neem(client, wg, regel, v)
    assert na["revisie"] == 2 and na["inhoud"]["gevallen"] == v["waarde"]["gevallen"]
    alle = await _voorstellen(client, wg, regel, status="alle")
    assert (alle[0]["status"], alle[0]["regel_revisie"], alle[0]["besloten_door"]) == ("overgenomen", 2, "jurist-a")
    assert "regeltekst" in alle[0] and "poort" not in alle[0]
    assert alle[0]["regeltekst"]["gevallen"][0]["zinnen"][0]["niveau"] == 0
    assert await _voorstellen(client, wg, regel) == []
    revs = (await client.get(_url(wg, regel["id"], "revisies"))).json()["revisies"]
    assert revs[0]["actie"] == "regel-voorstel-overgenomen"
    assert revs[0]["detail"]["blok"] == "gevallen" and revs[0]["detail"]["door"]["model"] == "m"
    # Over een besloten voorstel is al besloten.
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", v["id"], "afwijzen"), json={})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "al_besloten"


async def test_een_verouderd_voorstel_gaat_alleen_bewust_de_regel_in(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    v = await _gevallenvoorstel(client, wg, regel, b)
    regel = await _patch(client, wg, regel, {"gevallen": _gedeeld(b, "900")})
    assert (await _voorstellen(client, wg, regel))[0]["verouderd"] is True
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", v["id"], "overnemen"),
                          json={"verwachte_revisie": regel["revisie"]})
    d = r.json()["detail"]
    assert r.status_code == 409 and d["fout"] == "voorstel_verouderd"
    assert d["toen"] == v["basis"]["gevallen"] and d["nu"] == regel["inhoud"]["gevallen"] and d["voorstel"] == v["waarde"]
    # Een aanpassing hoort alleen bij uitleg en toelichting.
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", v["id"], "overnemen"),
                          json={"verwachte_revisie": regel["revisie"], "nu_gezien": True, "aanpassing": "anders"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "aanpassing"
    na = await _neem(client, wg, regel, v, nu_gezien=True)
    assert "600" in na["regeltekst"]["tekst"]
    # Een verkeerde revisie: 412.
    assert (await client.post(_url(wg, regel["id"], "kaart-voorstellen", v["id"], "overnemen"),
                              json={"verwachte_revisie": 1})).status_code == 412


async def test_uitleg_rust_op_gevallen_en_wacht_op_een_voorstel(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b, gevallen=[{}]), [ids["ar"]])
    r = await client.post(_url(wg, regel["id"], "kaart-runs"), json={"actie": "uitleg"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "geen_regel"
    g = await _gevallenvoorstel(client, wg, regel, b)
    run = await _start(client, wg, regel, "uitleg", op_voorstel_id=g["id"])
    assert run["op_voorstel_id"] == g["id"]
    invoer = (await client.get(_url(wg, regel["id"], "kaart-runs", run["id"]), params={"invoer": True})).json()["invoer"]
    assert invoer["op_voorstel"] == {"id": g["id"], "gevallen": g["waarde"]["gevallen"]}
    await _uitkomst(client, wg, regel, run, [{"blok": "uitleg", "tekst": "Het bedrag per termijn."}])
    uitleg = next(v for v in await _voorstellen(client, wg, regel) if v["blok"] == "uitleg")
    assert (uitleg["wacht_op_regel"], uitleg["verouderd"], uitleg["op_voorstel"]) == (
        True, False, {"id": g["id"], "status": "open"})
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", uitleg["id"], "overnemen"),
                          json={"verwachte_revisie": regel["revisie"], "nu_gezien": True})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "wacht_op_regel"
    regel = await _neem(client, wg, regel, g)
    uitleg = next(v for v in await _voorstellen(client, wg, regel) if v["blok"] == "uitleg")
    assert uitleg["wacht_op_regel"] is False and uitleg["verouderd"] is False
    regel = await _neem(client, wg, regel, uitleg, aanpassing="  Het bedrag per termijn, in euro. ")
    assert regel["inhoud"]["uitleg"] == "Het bedrag per termijn, in euro."
    assert (await _voorstellen(client, wg, regel, status="alle"))[0]["status"] == "aangepast"


async def test_een_voorstel_op_een_afgewezen_voorstel_vervalt(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b, gevallen=[{}]), [ids["ar"]])
    g = await _gevallenvoorstel(client, wg, regel, b)
    run = await _start(client, wg, regel, "voorbeelden", op_voorstel_id=g["id"])
    await _uitkomst(client, wg, regel, run, [{"blok": "voorbeelden", "voorbeeld": {
        "waarden": [{"begrip_id": b["in"]["id"], "waarde": "12"}], "uitvoer": "50", "toelichting": "twaalf"}}])
    vb = next(v for v in await _voorstellen(client, wg, regel) if v["blok"] == "voorbeelden")
    # Code rekent op de voorgestelde gevallen: 600 / 12 = 50.
    assert vb["voorspelling"] == {"uitvoer": "50", "kan": True, "reden": ""} and vb["wacht_op_regel"]
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", g["id"], "afwijzen"), json={"reden": " nee "})
    assert r.status_code == 200
    # Wat op het afgewezen voorstel rust, vervalt: het is niet meer open en er valt niets meer over te beslissen.
    assert r.json()["voorstellen"] == []
    vb = next(v for v in await _voorstellen(client, wg, regel, status="alle") if v["blok"] == "voorbeelden")
    assert (vb["status"], vb["verouderd"], vb["wacht_op_regel"], vb["besloten_door"]) == ("vervallen", False, False, None)
    assert vb["reden"] == "Het voorstel voor de gevallen waarop dit rust, is afgewezen."
    # Op een afgewezen voorstel rust geen nieuwe run.
    r = await client.post(_url(wg, regel["id"], "kaart-runs"), json={"actie": "uitleg", "op_voorstel_id": g["id"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "basis_ongeldig"
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", vb["id"], "overnemen"),
                          json={"verwachte_revisie": regel["revisie"], "nu_gezien": True})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "al_besloten"
    a = db.werkgebied_audit
    async with db.get_engine().connect() as conn:
        details = (await conn.execute(select(a.c.detail).where(
            a.c.werkgebied_id == wg["id"], a.c.actie == "regel-voorstel-vervallen"))).scalars().all()
    assert [d["voorstel_id"] for d in details] == [vb["id"]] and details[0]["oorzaak"] == g["id"]


async def test_een_voorstel_dat_de_huidige_toets_niet_haalt_houdt_geen_run_tegen(client, monkeypatch):
    """Meting 18 dec 2026, bevinding 4: een klare run met een open voorstel wordt alleen hergebruikt als dat voorstel de
    toets van nu nog haalt. Keurt de toets het intussen af (een strengere poort), dan vervalt het, met de reden, en
    start er een nieuwe run."""
    from app import regel_rekenen
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b, gevallen=[{}]), [ids["ar"]])
    g = await _gevallenvoorstel(client, wg, regel, b)
    run = await _start(client, wg, regel, "voorbeelden", op_voorstel_id=g["id"])
    await _uitkomst(client, wg, regel, run, [{"blok": "voorbeelden", "voorbeeld": {
        "waarden": [{"begrip_id": b["in"]["id"], "waarde": "12"}], "uitvoer": "50", "toelichting": "twaalf"}}])
    # Haalt het voorstel de toets nog, dan blijft de klare run staan.
    assert (await _start(client, wg, regel, "regel", 200))["id"] == g["run_id"]
    monkeypatch.setattr(regel_rekenen, "termfouten", lambda inhoud, begrippen: ["Een term heeft geen leesbare vorm."])
    nieuw = await _start(client, wg, regel, "regel")
    assert nieuw["id"] != g["run_id"] and nieuw["nieuw"] is True
    alle = {v["id"]: v for v in await _voorstellen(client, wg, regel, status="alle")}
    assert (alle[g["id"]]["status"], alle[g["id"]]["besloten_door"]) == ("vervallen", None)
    assert alle[g["id"]]["reden"] == ("De toets van nu keurt dit af: de termen kloppen niet: een term heeft geen "
                                      "leesbare vorm.")
    # Wat erop rustte, vervalt mee.
    vb = next(v for v in alle.values() if v["blok"] == "voorbeelden")
    assert vb["status"] == "vervallen" and vb["reden"].startswith("Het voorstel voor de gevallen waarop dit rust")
    assert await _voorstellen(client, wg, regel) == []


async def test_een_voorbeeld_draagt_de_voorspelling_en_wordt_geel_als_die_afwijkt(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    run = await _start(client, wg, regel, "voorbeelden")

    def vb(uitvoer, begrip=b["in"]):
        return {"blok": "voorbeelden", "aandacht": "groen",
                "voorbeeld": {"waarden": [{"begrip_id": begrip["id"], "waarde": "12"}], "uitvoer": uitvoer}}
    uit = await _uitkomst(client, wg, regel, run, [vb("100"), vb("50"), vb("1", b["regel"])])
    goed, fout = sorted(uit["voorstellen"], key=lambda v: v["volgorde"])
    assert (goed["aandacht"], goed["voorspelling"]["uitvoer"]) == ("groen", "100")
    assert fout["aandacht"] == "geel" and "Lex rekent 100" in fout["aandachtspunten"][-1]
    assert "geen invoer" in (await client.get(_url(wg, regel["id"], "kaart-runs", run["id"]))).json()["melding"]
    na = await _neem(client, wg, regel, goed)
    laatste = na["inhoud"]["voorbeelden"][-1]
    assert (laatste["uitvoer"], laatste["oordeel"], laatste["door"]) == ("100", "open", "lex")
    assert na["voorspellingen"][-1]["uitvoer"] == "100"


async def test_interpretatie_en_toelichting(client):
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b, toelichting="Oud."), [ids["ar"]])
    bron = {"soort": "literatuur", "vindplaats": "Handboek, p. 12", "duiding": "kort", "passage": "Letterlijk."}
    run = await _start(client, wg, regel, "interpretatie")
    uit = await _uitkomst(client, wg, regel, run, [{"blok": "interpretatie", "interpretatiebron": bron}] * 2)
    een, twee = uit["voorstellen"]
    assert een["waarde"] == {"bron": {"soort": "literatuur", "vindplaats": "Handboek, p. 12", "duiding": "kort"},
                             "passage": "Letterlijk."}
    regel = await _neem(client, wg, regel, een)
    assert [{k: x[k] for k in een["waarde"]["bron"]} for x in regel["inhoud"]["interpretatiebronnen"]] == [
        een["waarde"]["bron"]]
    # Dezelfde bron nog eens: geen revisie, wel het besluit.
    zelfde = await _neem(client, wg, regel, twee)
    assert zelfde["revisie"] == regel["revisie"]
    assert (await _voorstellen(client, wg, regel, status="alle"))[0]["regel_revisie"] == regel["revisie"]

    run = await _start(client, wg, regel, "toelichting")
    t = (await _uitkomst(client, wg, regel, run, [{"blok": "toelichting", "tekst": "Nieuw."}]))["voorstellen"][0]
    assert t["basis"]["tekst"] == "Oud."
    regel = await _patch(client, wg, regel, {"toelichting": "Anders."})
    r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", t["id"], "overnemen"),
                          json={"verwachte_revisie": regel["revisie"]})
    assert r.status_code == 409 and (r.json()["detail"]["toen"], r.json()["detail"]["nu"]) == ("Oud.", "Anders.")
    assert (await _neem(client, wg, regel, t, nu_gezien=True))["inhoud"]["toelichting"] == "Nieuw."


async def test_overnemen_zet_een_geaccordeerde_regel_terug_naar_te_doen(client):
    wg, ids, b = await _opzet(client)
    regel = await _accordeer(client, wg, await _klaar(client, wg, ids, b))
    run = await _start(client, wg, regel, "uitleg")
    v = (await _uitkomst(client, wg, regel, run, [{"blok": "uitleg", "tekst": "Uitleg."}]))["voorstellen"][0]
    na = await _neem(client, wg, regel, v)
    assert (na["status"], na["inhoud"]["uitleg"]) == ("concept", "Uitleg.")


async def test_het_agent_token_mag_niet_overnemen_of_afwijzen(client, monkeypatch):
    """Overnemen en afwijzen zijn van de jurist (`tests/poort/test_agent_toegang.py`, BESLISSINGEN). Welke routes het
    agent-token wel mag, volgt de aanroepen van graph-qa (7b)."""
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    v = await _gevallenvoorstel(client, wg, regel, b)
    with monkeypatch.context() as m:
        m.setattr(auth, "authenticate", lambda *_a, **_k: agent_toegang.AGENT_CLIENT)
        for actie in ("overnemen", "afwijzen"):
            r = await client.post(_url(wg, regel["id"], "kaart-voorstellen", v["id"], actie),
                                  json={"verwachte_revisie": regel["revisie"]} if actie == "overnemen" else {})
            assert r.status_code == 403, r.text
    assert {x["status"] for x in await _voorstellen(client, wg, regel)} == {"open"}
    for actie in ("overnemen", "afwijzen"):
        assert not agent_toegang.mag(agent_toegang.AGENT_CLIENT, "POST",
                                     f"/werkgebieden/{{w}}/regels/{{r}}/kaart-voorstellen/{{v}}/{actie}")


async def test_een_gewiste_regel_neemt_zijn_runs_en_voorstellen_mee(client):
    from sqlalchemy import func, select
    wg, ids, b = await _opzet(client)
    regel = await _maak(client, wg, _inhoud(b), [ids["ar"]])
    await _gevallenvoorstel(client, wg, regel, b)
    r = await client.request("DELETE", _url(wg, regel["id"]), params={"verwachte_revisie": regel["revisie"]})
    assert r.status_code == 200, r.text
    async with db.get_engine().connect() as conn:
        for t in (db.regel_kaartruns, db.regel_kaartvoorstellen):
            assert (await conn.execute(select(func.count()).select_from(t))).scalar() == 0
    assert (await client.get(_url(wg, regel["id"], "kaart-voorstellen"))).status_code == 404


def test_het_contract_per_blok():
    with pytest.raises(ValidationError):
        KaartRunStart(actie="regel", op_voorstel_id="v1")
    KaartRunStart(actie="voorbeelden", op_voorstel_id="v1")
    with pytest.raises(ValidationError, match="draagt tekst"):
        VoorstelInvoer(blok="uitleg", tekst="  ")
    with pytest.raises(ValidationError, match="niet gevallen"):
        VoorstelInvoer(blok="uitleg", tekst="x", gevallen=[{}])
    with pytest.raises(ValidationError, match="één waarde"):
        VoorstelInvoer(blok="voorbeelden", voorbeeld={"waarden": [{"begrip_id": "a", "waarde": "1"}] * 2, "uitvoer": "x"})
    v = VoorstelInvoer(blok="voorbeelden", voorbeeld={"waarden": [{"begrip_id": "a", "waarde": "ja"}], "uitvoer": "nee",
                                                       "toelichting": " een  twee "})
    # Ja/nee zet het contract niet om (review R5): dat doet de store bij het overnemen, alleen bij waar/onwaar.
    assert (v.voorbeeld.uitvoer, v.voorbeeld.waarden[0].waarde, v.voorbeeld.toelichting) == ("nee", "ja", "een twee")


def _toetsinvoer() -> tuple[dict, dict]:
    inhoud = {"soort": "rekenregel", "regelbegrip_id": "r", "uitvoer_begrip_id": "u", "gevallen": [{"uitkomst": []}]}
    begrippen = {"r": {"id": "r", "naam": "bepalen vervaldag"}, "u": {"id": "u", "naam": "vervaldag"},
                 "dag": {"id": "dag", "naam": "dagtekening", "waardebereik": {"soort": "datum"}},
                 "t": {"id": "t", "naam": "betalingstermijn", "waardebereik": {"soort": "duur"}},
                 "na": {"id": "na", "naam": "na", "klasse": "Operator"},
                 "ok": {"id": "ok", "naam": "ontvankelijk", "waardebereik": {"soort": "waar_onwaar"}}}
    invoer = {"actie": "regel", "regel": {"inhoud": inhoud},
              "termen": {"begrippen": [{"begrip_id": i} for i in ("dag", "t", "na", "ok")]}}
    return invoer, begrippen


def test_een_voorstel_met_onaffe_termen_valt_weg():
    """Bevinding 3: wat de regel structureel ongeldig maakt, weigert de api bij het voorstel van Lex, met een reden die
    de jurist en Lex kunnen lezen. Een concept van de jurist mag het nog hebben (dan is het een poortreden)."""
    from app.regel_kaart_store import _toets
    invoer, begrippen = _toetsinvoer()
    woord = {"soort": "woord", "woord": "na"}
    fout = VoorstelInvoer(blok="gevallen", gevallen=[{
        "uitkomst": [b_({"id": "t"}), woord, _w("6 weken"), b_({"id": "na"}), woord, b_({"id": "dag"})],
        "voorwaarden": {"delen": [{"termen": [_w("waar")]}]}}])
    waarde, reden = _toets(invoer, fout, begrippen)
    assert waarde is None
    assert reden == ("de termen kloppen niet: de voorwaarde «waar» noemt geen begrip; een voorwaarde zegt iets over "
                     "een begrip; in de uitkomst «betalingstermijn na 6 weken na na dagtekening» staan «na» en «na» "
                     "naast elkaar: tussen twee waarden staat precies één woord")
    goed = VoorstelInvoer(blok="gevallen", gevallen=[{
        "uitkomst": [b_({"id": "dag"}), woord, b_({"id": "t"})],
        "voorwaarden": {"delen": [{"termen": [b_({"id": "ok"})]}]}}])
    assert _toets(invoer, goed, begrippen)[0] is not None


def test_een_voorbeeld_met_een_vreemd_begrip_noemt_de_naam():
    """Bevinding 4: de reden noemt het begrip bij zijn naam, niet bij zijn id."""
    from app.regel_kaart_store import _toets
    invoer, begrippen = _toetsinvoer()
    invoer["regel"]["inhoud"]["gevallen"] = [{"uitkomst": [b_({"id": "dag"}), {"soort": "woord", "woord": "na"},
                                                           b_({"id": "t"})]}]
    v = VoorstelInvoer(blok="voorbeelden", voorbeeld={"waarden": [{"begrip_id": "ok", "waarde": "waar"}],
                                                      "uitvoer": "2026-01-01"})
    waarde, reden = _toets({**invoer, "actie": "voorbeelden"}, v, begrippen)
    assert waarde is None
    assert reden == "het voorbeeld geeft een waarde voor een begrip dat geen invoer van de regel is: ontvankelijk"
    vreemd = VoorstelInvoer(blok="gevallen", gevallen=[{"uitkomst": [b_({"id": "x-onbekend"})]}])
    assert _toets(invoer, vreemd, begrippen)[1] == ("het noemt een begrip dat niet in de lijst van het werkgebied "
                                                    "staat (id x-onbekend)")


def test_een_bewaard_voorstel_gaat_opnieuw_door_dezelfde_toets():
    """De hertoets bij een start (bevinding 4) gebruikt `_toets` van de uitkomst, op het voorstel zoals het bewaard is,
    voor elk blok. Past het bewaarde niet meer in het contract, dan is dat de reden."""
    from types import SimpleNamespace

    from app.regel_kaart_store import _toets_opnieuw
    invoer, begrippen = _toetsinvoer()
    goed = [b_({"id": "dag"}), {"soort": "woord", "woord": "na"}, b_({"id": "t"})]
    inhoud = {**invoer["regel"]["inhoud"], "gevallen": [{"uitkomst": goed}]}

    def rij(blok, waarde):
        return SimpleNamespace(blok=blok, waarde=waarde, motivatie="", aandacht="geel")

    def met(actie, ink=inhoud):
        return {**invoer, "actie": actie, "regel": {"inhoud": ink}}

    assert _toets_opnieuw(met("regel"), rij("gevallen", {"gevallen": [{"uitkomst": goed}]}), begrippen) == ""
    assert _toets_opnieuw(met("uitleg"), rij("uitleg", {"tekst": "Zo werkt het."}), begrippen) == ""
    bron = {"bron": {"soort": "beleid", "vindplaats": "Leidraad Invordering 2008, art. 9"}, "passage": "Letterlijk."}
    assert _toets_opnieuw(met("interpretatie"), rij("interpretatie", bron), begrippen) == ""
    vb = {"voorbeeld": {"waarden": [{"begrip_id": "dag", "waarde": "2026-01-01"}], "uitvoer": "x", "toelichting": ""}}
    assert _toets_opnieuw(met("voorbeelden"), rij("voorbeelden", vb), begrippen) == ""
    assert _toets_opnieuw(met("voorbeelden"), rij("voorbeelden", {"voorbeeld": {**vb["voorbeeld"], "waarden": [
        {"begrip_id": "ok", "waarde": "waar"}]}}), begrippen).startswith(
        "De toets van nu keurt dit af: het voorbeeld geeft een waarde voor een begrip dat geen invoer")
    reden = _toets_opnieuw(met("regel"), rij("gevallen", {"gevallen": []}), begrippen)
    assert reden.startswith("De toets van nu keurt dit af: het past niet meer in het contract: ")
