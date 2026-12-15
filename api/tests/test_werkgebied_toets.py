"""De werkgebiedtoets (G5, `docs/architectuur/plan-methode-gaten-fase3.md` §5): per aspect van de kwaliteitsrubriek een
oordeel met de items. Elk aspect met een voldoende en een tekort, `niet_van_toepassing` zonder objecten, een voorbeeld als
signaal en niet als poort, Grammatica en Interpretatie altijd bij de jurist, en de toets in het rapport."""
from __future__ import annotations

from app import werkgebied_toets
from gedeelde_bron import ART, ONE, TWO, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _annoteer, _begrip, _keur_goed
from test_scenarios import _happy, _url as _scenario_url, _wg_met_voorbeelden
from test_werkgebied_deelvragen import _dv

WG = "/v1/werkgebieden"
NAMEN = ["Bronintegriteit", "Grammatica", "JAS", "Samenhang", "Interpretatie", "Dekking", "Begrippen",
         "Afleidingsregels", "Praktijkvoorbeelden", "Reviewbaarheid"]


async def _toets(client, wg) -> dict:
    r = await client.get(f"{WG}/{wg['id']}/toets")
    assert r.status_code == 200, r.text
    return r.json()


def _a(doc, sleutel) -> dict:
    return next(a for a in doc["aspecten"] if a["sleutel"] == sleutel)


def _punten(aspect) -> list[str]:
    return [p for i in aspect["items"] for p in i["punten"]]


async def _opzet(client):
    """Lid 1 en lid 2 om te analyseren, met de drie markeringen van `test_regels._annoteer`."""
    ids = await _annoteer()
    wg = await _wg_met_voorbeelden(client)
    wg = (await _bron(client, wg, bron_iri=ONE, bereik="node"))["werkgebied"]
    wg = (await _bron(client, wg, bron_iri=TWO, bereik="node"))["werkgebied"]
    return wg, ids


async def test_een_leeg_werkgebied_volgt_de_rubriek_en_zegt_wat_niet_van_toepassing_is(client):
    wg = await _nieuw(client)
    doc = await _toets(client, wg)
    assert doc["schema"] == "toets-v1" and doc["werkgebied_id"] == wg["id"]
    assert [a["aspect"] for a in doc["aspecten"]] == NAMEN
    oordeel = {a["sleutel"]: a["oordeel"] for a in doc["aspecten"]}
    assert oordeel["grammatica"] == oordeel["interpretatie"] == "niet_beoordeelbaar"
    for sleutel in ("bronintegriteit", "jas", "samenhang", "begrippen", "afleidingsregels", "praktijkvoorbeelden",
                    "reviewbaarheid"):
        assert oordeel[sleutel] == "niet_van_toepassing", sleutel
    assert _a(doc, "grammatica")["zin"].startswith("Beoordeelt de jurist")
    assert all(a["door_jurist"] == (a["sleutel"] in ("grammatica", "interpretatie")) for a in doc["aspecten"])
    s = doc["samenvatting"]
    assert sum(s[o] for o in werkgebied_toets.OORDELEN) == 10
    assert s["tekst"].startswith(f"{s['voldoende']} voldoende, {s['tekort']} tekort, 2 door de jurist")
    assert "alleen wat de code kan zien" in s["toelichting"]


async def test_een_onbekend_werkgebied_is_een_404(client):
    assert (await client.get(f"{WG}/bestaat-niet/toets")).status_code == 404


async def test_jas_en_samenhang_tekort_tot_alles_beoordeeld_is(client):
    wg, ids = await _opzet(client)
    doc = await _toets(client, wg)
    jas = _a(doc, "jas")
    assert jas["oordeel"] == "tekort"
    assert {i["object"]["id"] for i in jas["items"]} == {ONE, TWO}
    assert all(i["object"]["soort"] == "bepaling" for i in jas["items"])
    # Een Variabele en een Rechtssubject zonder relatie staan los: het diagram sluit niet.
    samenhang = _a(doc, "samenhang")
    assert samenhang["oordeel"] == "tekort" and any("los" in p for p in _punten(samenhang))

    for eid in ids.values():
        await _keur_goed(eid)
    assert _a(await _toets(client, wg), "jas")["oordeel"] == "voldoende"


async def test_bronintegriteit_een_begrip_zonder_bron_is_een_tekort(client):
    from sqlalchemy import update

    from app import db
    wg, ids = await _opzet(client)
    b = await _begrip(client, wg, "termijnbedrag", ids["var"])
    doc = await _toets(client, wg)
    assert _a(doc, "bronintegriteit")["oordeel"] == "voldoende" and doc["zonder_bron"] == 0
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrip_koppelingen).where(db.begrip_koppelingen.c.begrip_id == b["id"])
                           .values(verwijderd=db.utcnow()))
    doc = await _toets(client, wg)
    a = _a(doc, "bronintegriteit")
    assert a["oordeel"] == "tekort" and doc["zonder_bron"] == 1
    assert a["items"][0]["object"] == {"soort": "begrip", "id": b["id"]}


async def test_een_begrip_zonder_voorbeeld_is_een_tekort_en_houdt_het_accorderen_tegen(client):
    wg, ids = await _opzet(client)
    r = await client.post(f"{WG}/{wg['id']}/begrippen", json={"inhoud": {
        "naam": "termijnbedrag", "definitie": "Een definitie.", "context": "Een toelichting."},
        "element_ids": [ids["var"]], "rol": "duiding"})
    assert r.status_code == 201, r.text
    b = r.json()
    a = _a(await _toets(client, wg), "begrippen")
    assert a["oordeel"] == "tekort"
    assert any("voorbeeld" in p for p in _punten(a))
    # Een Variabele zonder waardebereik: de toets zegt het, uit de store van het begrip.
    assert "Het waardebereik is nog niet vastgelegd." in _punten(a)
    # Sinds 15 dec 2026 (besluit gebruiker) houdt het ontbreken van een voorbeeld het accorderen tegen.
    assert "Er is nog geen voorbeeld." in b["accorderen"]["redenen"]
    assert any("gevalideerd" in t for t in a["informatie"])


async def test_begrippen_niet_van_toepassing_zonder_begrippen_en_voldoende_zonder_aandachtspunt(client):
    from app import begrip_store
    wg, ids = await _opzet(client)
    assert _a(await _toets(client, wg), "begrippen")["oordeel"] == "niet_van_toepassing"
    assert begrip_store.waardebereik_onbekend({}, "Variabele en variabelewaarde")
    assert not begrip_store.waardebereik_onbekend({"waardebereik": {"soort": "bedrag"}}, "Variabele en variabelewaarde")
    assert not begrip_store.waardebereik_onbekend({}, "Rechtssubject")


async def test_een_concept_begrip_is_een_tekort_en_een_vervangen_begrip_telt_niet(client, monkeypatch):
    """Hertest #2197 op acceptatie: bij "0 van 1 begrippen geaccordeerd" gaf de toets voldoende. Een concept is niet af."""
    from app import begrip_store

    wg, ids = await _opzet(client)
    b = await _begrip(client, wg, "termijnbedrag", ids["var"])
    echt = begrip_store.lijst

    def met(status: str | None):
        async def lijst(werkgebied_id):         # alleen de status telt hier: geen ander aandachtspunt
            return [{**x, "aandachtspunten": [], "inhoud": {**x["inhoud"], "waardebereik": {"soort": "bedrag"}},
                     **({"status": status} if status else {})} for x in await echt(werkgebied_id)]
        monkeypatch.setattr(begrip_store, "lijst", lijst)

    met(None)
    a = _a(await _toets(client, wg), "begrippen")
    assert a["oordeel"] == "tekort"
    [item] = a["items"]
    assert item["object"] == {"soort": "begrip", "id": b["id"]}
    assert item["punten"][0].startswith("Nog een concept")
    assert "0 van 1 begrippen geaccordeerd" in a["informatie"][0]
    met("geaccordeerd")
    assert _a(await _toets(client, wg), "begrippen")["oordeel"] == "voldoende"
    met("vervangen")
    assert _a(await _toets(client, wg), "begrippen")["oordeel"] == "niet_van_toepassing"


async def test_afleidingsregels_tekort_met_een_regel_die_niet_door_de_poort_kan(client):
    from test_regels import _inhoud
    wg, ids = await _opzet(client)
    assert _a(await _toets(client, wg), "afleidingsregels")["oordeel"] == "niet_van_toepassing"
    begrippen = {"regel": await _begrip(client, wg, "bepalen termijnbedrag", ids["ar"]),
                 "uit": await _begrip(client, wg, "termijnbedrag", ids["var"]),
                 "in": await _begrip(client, wg, "aantal termijnen", ids["rs"])}
    r = await client.post(f"{WG}/{wg['id']}/regels", json={"inhoud": _inhoud(begrippen),
                                                           "dragers": [{"element_id": ids["ar"], "rol": "grondslag"}]})
    assert r.status_code == 201, r.text
    a = _a(await _toets(client, wg), "afleidingsregels")
    assert a["oordeel"] == "tekort" and a["items"][0]["object"] == {"soort": "regel", "id": r.json()["id"]}
    assert any("geaccordeerd" in p for p in _punten(a))


async def test_interpretatie_en_reviewbaarheid(client):
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    ids = await _annoteer()
    url = f"{WG}/{wg['id']}/open-punten"
    keuze = {"soort": "interpretatiekeuze", "vraag": "Per termijn of over het jaar?",
             "hangt_aan": [{"soort": "markering", "id": ids["ar"]}],
             "lezingen": [{"label": "A", "omschrijving": "Per termijn.", "grondslag": [{"soort": "bron", "id": ART}]},
                          {"label": "B", "omschrijving": "Over het jaar."}]}
    p = (await client.post(url, json={"inhoud": keuze})).json()
    beleid = (await client.post(url, json={"inhoud": {"soort": "ontbrekend_uitvoeringsbeleid", "vraag": "Welke termijn?",
                                                      "hangt_aan": [{"soort": "markering", "id": ids["ar"]}]}})).json()
    doc = await _toets(client, wg)
    interpretatie = _a(doc, "interpretatie")
    # De code ziet de open punten, maar het oordeel is aan de jurist.
    assert interpretatie["oordeel"] == "niet_beoordeelbaar" and len(interpretatie["items"]) == 2
    assert "De code ziet 2 punten" in interpretatie["zin"]
    review = _a(doc, "reviewbaarheid")
    assert review["oordeel"] == "tekort" and [i["object"]["id"] for i in review["items"]] == [beleid["id"]]

    # Lezing B gekozen: die rust op niets, en dat ziet de code.
    r = await client.post(f"{url}/{p['id']}/besluit", json={"verwachte_revisie": 1, "gekozen": "B",
                                                            "motivering": "De MvT spreekt van het jaar."})
    assert r.status_code == 200, r.text
    r = await client.post(f"{url}/{beleid['id']}/besluit", json={
        "verwachte_revisie": 1, "uitkomst": "gesignaleerd", "motivering": "Er is geen beleid over de termijn.",
        "vorm": "beleidsregel"})
    assert r.status_code == 200, r.text
    doc = await _toets(client, wg)
    assert _punten(_a(doc, "interpretatie")) == ["Lezing B is gekozen, maar rust op geen grondslag."]
    assert _a(doc, "reviewbaarheid")["oordeel"] == "voldoende"



async def test_een_open_punt_zonder_vervolgstap_is_geen_voldoende(client):
    """Rubriek Reviewbaarheid: "open vragen hebben impact en vervolgstap" (acceptatietest fase 3, 8 dec 2026: het aspect
    sprong van niet van toepassing naar voldoende door een open onderzoekspunt zonder vervolgstap)."""
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    ids = await _annoteer()
    url = f"{WG}/{wg['id']}/open-punten"
    aan = [{"soort": "markering", "id": ids["ar"]}]
    assert _a(await _toets(client, wg), "reviewbaarheid")["oordeel"] == "niet_van_toepassing"
    p = (await client.post(url, json={"inhoud": {"soort": "onderzoekspunt", "vraag": "Geldt dit ook bij een naheffing?",
                                                 "hangt_aan": aan}})).json()
    review = _a(await _toets(client, wg), "reviewbaarheid")
    assert review["oordeel"] == "tekort" and [i["object"]["id"] for i in review["items"]] == [p["id"]]
    assert _punten(review) == ["Nog open, zonder vervolgstap: zeg wat er getoetst moet worden."]

    # Met iets om te toetsen heeft het een vervolgstap; is dat getoetst en het punt nog open, dan niet meer.
    te_toetsen = [{"bronsoort": "wetsgeschiedenis", "omschrijving": "MvT bij lid 5"}]
    r = await client.patch(f"{url}/{p['id']}", json={"verwachte_revisie": p["revisie"], "inhoud": {
        **p["inhoud"], "te_toetsen": te_toetsen}})
    assert r.status_code == 200, r.text
    assert _a(await _toets(client, wg), "reviewbaarheid")["oordeel"] == "voldoende"
    r = await client.patch(f"{url}/{p['id']}", json={"verwachte_revisie": r.json()["revisie"], "inhoud": {
        **p["inhoud"], "te_toetsen": [{**te_toetsen[0], "getoetst": True, "uitkomst": "De MvT zwijgt erover."}]}})
    assert r.status_code == 200, r.text
    assert _a(await _toets(client, wg), "reviewbaarheid")["oordeel"] == "tekort"

    # Een interpretatiekeuze heeft haar vervolgstap in de lezingen: kiezen.
    from app.open_punt_store import zonder_vervolgstap
    keuze = {"lezingen": [{"label": "A"}, {"label": "B"}]}
    assert not zonder_vervolgstap("interpretatiekeuze", "open", keuze)
    assert not zonder_vervolgstap("onderzoekspunt", "gekozen", {})


async def test_dekking_een_deelvraag_zonder_bron(client):
    wg = await _dv(client, await _nieuw(client), "Wanneer is een aanslag invorderbaar?")
    a = _a(await _toets(client, wg), "dekking")
    assert a["oordeel"] == "tekort"
    (item,) = [i for i in a["items"] if i["object"]["soort"] == "deelvraag"
               and "Er is nog geen bron opgenomen bij deze deelvraag." in i["punten"]]
    assert item["object"]["id"] == wg["deelvragen"][0]["id"]


async def test_praktijkvoorbeelden_van_geen_scenario_tot_een_naspeling_die_klopt(client):
    wg = await _wg_met_voorbeelden(client)
    a = _a(await _toets(client, wg), "praktijkvoorbeelden")
    assert a["oordeel"] == "tekort" and "geen juridisch scenario" in _punten(a)[0]

    s = (await client.post(_scenario_url(wg), json={"inhoud": _happy(wg)})).json()
    a = _a(await _toets(client, wg), "praktijkvoorbeelden")
    assert "Nog niet nagespeeld." in _punten(a)

    n = (await client.post(_scenario_url(wg, s["id"], "naspelingen"))).json()
    stappen = [st["id"] for st in s["inhoud"]["stappen"]]
    r = await client.post(_scenario_url(wg, s["id"], "naspelingen", n["id"], "oordelen"),
                          json={"stap_id": stappen[0], "oordeel": "klopt_niet", "reden": "Het verzoek is te laat."})
    assert r.status_code == 200, r.text
    await client.post(_scenario_url(wg, s["id"], "naspelingen", n["id"], "oordelen"),
                      json={"stap_id": stappen[1], "oordeel": "klopt"})
    doc = await _toets(client, wg)
    # Een "klopt niet" is een tekort onder Praktijkvoorbeelden en een open punt onder Interpretatie (Klaar als, §5).
    assert any("klopte 1 stap niet" in p for p in _punten(_a(doc, "praktijkvoorbeelden")))
    assert any(i["object"]["soort"] == "open_punt" for i in _a(doc, "interpretatie")["items"])


async def test_de_toets_in_de_verantwoording_van_het_rapport(client):
    from app import werkgebied_rapport as rapport
    wg, ids = await _opzet(client)
    r = await client.get(f"{WG}/{wg['id']}/export", params={"formaat": "json", "inhoud": "alles"})
    assert r.status_code == 200, r.text
    toets = r.json()["verantwoording"]["toets"]
    assert [a["aspect"] for a in toets["aspecten"]] == NAMEN
    jas = next(a for a in toets["aspecten"] if a["aspect"] == "JAS")
    assert jas["oordeel"] == "tekort" and jas["items"] == 2
    regels = rapport.verantwoording_regels(rapport.Verantwoording.model_validate(r.json()["verantwoording"]))
    tekst = "\n".join(t for _, t in regels)
    assert "Toets" in tekst and "JAS: tekort (2 items)" in tekst
