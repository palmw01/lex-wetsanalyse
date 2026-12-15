"""Het werkgebied als één PDF: alles staat erin, met zijn status, en een citaat blijft letterlijk."""
from __future__ import annotations

import copy
import hashlib
import json
import re
import subprocess
import threading
import types
from typing import Literal, Union, get_args, get_origin

import pytest

from app import (annotatie_v2_store as store, bestandsnaam, markdown_opmaak, pdf_opmaak, bepaling_graaf, werkgebied_export as export,
                 werkgebieden)
from app.werkgebied_rapport import (Begrippen, Rapport, Stand, Wettekst, deelvragen_regels, dossier_regels, niet_meegenomen_regels,
                                   rapport_regels)
from pydantic import BaseModel, ValidationError
from app.jas_klassen import JAS_KLASSE_KLEUREN
from gedeelde_bron import ART, LAW, ONE, TWO, element, request, snapshot
from test_begrippen import _annoteer, _begrip, _beslis, _keur_alles_goed, _url, _werkgebied
from gedeelde_bron import ART2, LAW2, _bron, _nieuw, client, database, graaf, snapshot2  # noqa: F401

V = {"besluit": {"model": {"naam": "het model"}}}


async def _toestanden(wg: dict) -> dict:
    return {"peildatum": wg["peildatum"], "peildatum_standaard": wg["peildatum_standaard"], "volledig": True,
            "regelingen": [{"bwb_id": "BWBR0004770", "citeertitel": "Invorderingswet 1990", "geldig_vanaf": "2026-01-01",
                            "geldig_tot": None, "na_peildatum": False}]}


@pytest.fixture(autouse=True)
def toestanden(monkeypatch):
    monkeypatch.setattr(werkgebieden, "toestanden_van", _toestanden)


ECHTE_LEES = bepaling_graaf.lees
GRAAF = {"volledig": True,
         "regelingen": {"BWBR0004770": {"soort": "wet", "verantwoordelijke": "Financiën", "afkorting": "IW",
                                        "organisatie": "https://identifier.overheid.nl/tooi/id/ministerie/mnre1090",
                                        "toestand_url": "http://wetten.overheid.nl/id/BWBR0004770/2026-10-01/0",
                                        "url": "https://wetten.overheid.nl/BWBR0004770"}},
         "structuur": {ART: {"titel": "", "inwerking": "2024-01-01", "gewijzigd_bij": "Stb.2023-499"}},
         "verwijzingen": [{"van": ONE, "naar": TWO, "anker": "het tweede lid", "label": "Artikel 9, lid 2", "jci": "jci1.3:c:twee",
                           "regeling": "Invorderingswet 1990"},
                          {"van": ONE, "naar": "urn:bwb:BWBR0005537:artikel:4%3A89", "anker": "artikel 4:89 van de Awb",
                           "label": "Artikel 4:89", "jci": "", "regeling": "Algemene wet bestuursrecht"}]}


@pytest.fixture(autouse=True)
def rapportgraaf(monkeypatch):
    gevraagd: list = []

    async def lees(bwbs, iris, bronnen):
        gevraagd.append((bwbs, iris, bronnen))
        return copy.deepcopy(GRAAF)
    monkeypatch.setattr(bepaling_graaf, "lees", lees)
    return gevraagd


async def _gevuld(client) -> tuple[dict, dict]:
    ids = await _annoteer()
    wg = await _werkgebied(client)
    await _keur_alles_goed(ids)
    b = await _begrip(client, wg, [ids["lid1"]], naam="belastingschuldige")
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {
        "naam": "belastingschuldige", "definitie": "Degene die schuldig is & blijft <altijd>.", "context": "Alleen hier.",
        "voorbeelden": [{"tekst": "Jan is belastingschuldige.", "oordeel": "wel"}]}})
    assert r.status_code == 200, r.text
    b = r.json()
    b = (await client.post(_url(wg, b, "koppelingen", "beoordelen"), json={
        "verwachte_revisie": b["revisie"], "koppeling_ids": [b["koppelingen"][0]["id"]], "beoordeling": "akkoord"})).json()
    r = await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst aan de wet", "verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    await _begrip(client, wg, [ids["lid2"]], naam="aanslag")
    await _beslis(ids["lid2"], "heropen", snapshot())
    await _beslis(ids["lid2"], "reject", snapshot(), comment="Geen rechtssubject")
    return (await client.get(f"/v1/werkgebieden/{wg['id']}")).json(), ids


async def _data(wg: dict) -> dict:
    return await export.verzamel(wg["id"], "jurist-a", werkgebieden.resolve_bron, werkgebieden.toestanden_van, bepaling_graaf.lees)


def _teksten(data: dict) -> list[str]:
    return [t for _s, t in export.regels(data, V)]


def _tekst(pdf: bytes) -> str:
    return " ".join(subprocess.run(["pdftotext", "-", "-"], input=pdf, capture_output=True, check=True).stdout.decode().split())


async def test_de_delen_staan_op_volgorde_met_elke_bepaling_een_keer(client):
    wg, _ids = await _gevuld(client)
    regels = export.regels(await _data(wg), V)
    koppen = [t for s, t in regels if s == "Heading1"]
    assert koppen == ["1. Samenvatting", "2. Leeswijzer", "3. Werkgebied", "4. Deelvragen en bronnen",
                      "5. Juridische scenario's", "6. Analyse per bepaling", "7. Begrippen", "8. Afleidingsregels", "9. Open punten", "Bijlage A. Begripskaarten", "Bijlage B. Begrippendiagrammen", "Bijlage C. Bronnenregister",
                      "Bijlage D. Contextbepalingen", "Bijlage E. Samenhang", "Bijlage F. Niet meegenomen", "Bijlage G. Verantwoording"]
    assert [i for i, (s, _t) in enumerate(regels) if s == pdf_opmaak.INHOUD]
    # Lid 1 heeft een emoji vooraan: de offsets tellen codepoints, en de tekst staat letterlijk en één keer.
    assert sum(s == "Citaat" and t == "😀 Alfa Alfa" for s, t in regels) == 1
    assert sum(s == "Citaat" and t == "Beta" for s, t in regels) == 1


async def test_elke_markering_staat_er_precies_een_keer_met_haar_status(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    regels = export.regels(data, V)
    legenda = regels.index(("Heading1", "3. Werkgebied"))               # de legenda in de leeswijzer toont elke klasse
    koppen = [t for s, t in regels[legenda:] if s.startswith(pdf_opmaak.MARKERING)]
    assert len(koppen) == len(data["inventaris"]["elementen"]) + len(data["inventaris"]["afgewezen"]) == 3
    assert sum("beoordeeld: akkoord" in k for k in koppen) == 2 and sum(k.endswith("afgewezen") for k in koppen) == 1
    teksten = [t for _s, t in regels]
    afgewezen = teksten.index("Afgewezen markeringen")
    assert any("afgewezen" in t for t in teksten[afgewezen:])


async def test_een_voorstel_is_als_voorstel_te_herkennen(client):
    snap = snapshot()
    await store.batch(request(snap, [element(snap, ONE)]), snap, "lex")
    wg = await _nieuw(client)
    wg = (await _bron(client, wg, bron_iri=ART))["werkgebied"]
    teksten = _teksten(await _data(wg))
    assert any(t.endswith("voorstel, nog niet beoordeeld") for t in teksten)


async def test_geen_modelvragen_hashes_of_beurtmeting(client):
    wg, ids = await _gevuld(client)
    data = await _data(wg)
    for e in data["inventaris"]["elementen"]:
        e["trace"] = {"vraag": "GEHEIME-MODELVRAAG", "beslissing": {"door": "model"}}
        e["geproduceerd_door"] = {"model": "model-x", "instellingen": {"meting": {"fasen": [{"fase": "BEURTMETING"}]}}}
    alles = "\n".join(_teksten(data))
    assert "GEHEIME-MODELVRAAG" not in alles and "BEURTMETING" not in alles and "model-x" not in alles
    assert not any(a["bron_hash"] in alles for e in data["inventaris"]["elementen"] for a in e["ankers"])
    assert "voorgesteld door Lex (het model)" in alles


async def test_citaat_draagt_vindplaats_en_jci_met_de_iri_als_terugval(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    alles = "\n".join(_teksten(data))
    assert f"· {ONE}" in alles                                  # geen jci in de fixture: de bron-IRI
    data["bomen"]["BWBR0004770"] = copy.deepcopy(data["bomen"]["BWBR0004770"])
    for n in store.nodes_van(data["bomen"]["BWBR0004770"]).values():
        n["jci"] = f"jci1.3:c:BWBR0004770&artikel=9&{n['label']}"
        n["vindplaats"] = f"Artikel 9, {n['label']}"
    alles = "\n".join(_teksten(data))
    assert "jci1.3:c:BWBR0004770&artikel=9&Lid 1" in alles and "Artikel 9, Lid 1 · rol analyseren" in alles


async def test_een_gewijzigde_brontekst_staat_met_toen_en_nu_op_voorblad_en_plek(client, graaf):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    for n in store.nodes_van(data["bomen"]["BWBR0004770"]).values():
        if n["bron_iri"] == ONE:
            n["tekst"] = "😀 Gamma Alfa"
    regels = export.regels(data, V)
    waarschuwingen = [t for s, t in regels if s == "Waarschuwing"]
    assert any("markering staat op tekst die veranderde" in w for w in waarschuwingen)
    assert any("Brontekst gewijzigd" in w and "Toen: “Alfa”" in w and "Nu: “Gamm”" in w for w in waarschuwingen)


async def test_een_veranderde_passage_bij_een_begrip_toont_toen_en_nu(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    k = next(b for b in data["begrippen"] if b["inhoud"]["naam"] == "belastingschuldige")["koppelingen"][0]
    k["actualiteit"] = "gewijzigd"
    k["bewijs"] = {**k["bewijs"], "tekst": "Oude passage"}
    teksten = [t for s, t in export.regels(data, V) if s == "Waarschuwing"]
    assert any("Na bevestiging: de passage veranderde" in t and "Toen: “Oude passage”" in t and "Nu: “Alfa”" in t for t in teksten)
    assert any("toen en nu staan bij het begrip" in t for t in teksten)


async def test_een_onbereikbare_regeling_staat_op_voorblad_en_plek(client, graaf):
    wg, _ids = await _gevuld(client)
    graaf.weg = {LAW2}
    data = await _data(wg)
    assert data["inventaris"]["volledig"] is False
    regels = export.regels(data, V)
    waarschuwingen = [(i, t) for i, (s, t) in enumerate(regels) if s == "Waarschuwing"]
    eerste_deel = regels.index(("Heading1", "3. Werkgebied"))
    assert any(i < eerste_deel and t.startswith("Niet in dit dossier") for i, t in waarschuwingen)
    assert any(i > eerste_deel and t.startswith("De tekst ontbreekt") for i, t in waarschuwingen)


async def test_zonder_enige_regeling_geen_dossier(client, graaf, monkeypatch):
    wg, _ids = await _gevuld(client)

    async def weg(_doel):
        raise ConnectionError("graaf weg")

    monkeypatch.setattr(werkgebieden, "_resolve_bron", weg)
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/export")
    assert r.status_code == 503 and "brongraaf" in r.json()["detail"]


async def test_begrippen_op_status_met_herkomst_passages_en_accordering(client):
    wg, _ids = await _gevuld(client)
    regels = export.regels(await _data(wg), V)
    teksten = [t for _s, t in regels]
    assert teksten.index("Geaccordeerde begrippen (1)") < teksten.index("Conceptbegrippen (1)")
    assert "Degene die schuldig is & blijft <altijd>" in teksten  # de api bewaart een definitie zonder slotpunt
    assert "analysebegrip, geformuleerd, door de analist." in teksten
    assert any(t.startswith("Geaccordeerd door jurist-a") and "Reden: Getoetst aan de wet" in t for t in teksten)
    assert ("Meta", "Niet ingevuld.") in regels                  # het begrip zonder definitie


async def test_uitgesloten_bronnen_en_open_voorstellen_staan_apart(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    vraag = data["overzicht"]["deelvragen"][0]
    basis = {"bron_iri": LAW + ":artikel:3", "bwb_id": "BWBR0004770", "rol": "kern", "bewijs_soorten": [], "zoekvragen": [],
             "overal": False, "elders_opgenomen": False, "reden": "", "besloten_door": None}
    vraag["kandidaten"] = [{**basis, "id": "k1", "label": "Artikel 3", "stand": "uitgesloten", "reden": "Te ruim", "besloten_door": "jurist-a"},
                           {**basis, "id": "k2", "label": "Artikel 4", "stand": "voorgesteld"},
                           {**basis, "id": "k3", "label": "Artikel 5", "stand": "niet_gekozen"}]
    vraag["telling"]["niet_gekozen"] = 1
    vraag["open_punten"] = [{"tekst": "De wet zwijgt hierover."}]
    data["overzicht"]["zonder_deelvraag"] = [{**basis, "id": "k4", "label": "Artikel 6", "stand": "voorgesteld"}]
    data["relaties"]["voorstellen"] = [{"van_naam": "a", "naar_naam": "b", "type": "inclusie"}]
    data["groepen"]["groepen"] = [{"besluit": "open", "voorstel": {"naam": "termijn"}, "kaart": None, "leden": [
        {"tekst": "zes weken", "vindplaats": "Artikel 9", "bron_iri": ONE}]}]
    regels = export.regels(data, V)
    voorstel = [t for s, t in regels if s == "Voorstel"]
    assert any("Artikel 3" in t and "door jurist-a" in t and "Reden: Te ruim" in t for _s, t in regels)
    assert "Voorstel voor een bron: Artikel 4 · kernbepaling · deelvraag 1" in voorstel
    assert "Voorstel voor een bron: Artikel 6 · kernbepaling · bij geen deelvraag" in voorstel
    assert "Voorstel voor een relatie: a omvat b" in voorstel and "Voorstel voor een begrip: termijn" in voorstel
    assert not any("Artikel 5" in t for _s, t in regels)
    assert ("Waarschuwing", "Open punt: De wet zwijgt hierover.") in regels
    assert any("1 voorstel van Lex is niet gekozen." in t for _s, t in regels)


async def test_een_regeling_zonder_einde_krijgt_geen_einddatum(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    data["toestanden"]["regelingen"] = [
        {"bwb_id": "BWBR1", "citeertitel": "Open", "geldig_vanaf": "2026-01-01", "geldig_tot": "9999-12-31", "na_peildatum": False},
        {"bwb_id": "BWBR2", "citeertitel": "Dicht", "geldig_vanaf": "2026-01-01", "geldig_tot": "2026-12-31", "na_peildatum": False}]
    teksten = _teksten(data)
    assert "Open (BWBR1): geldt vanaf 1 januari 2026" in teksten
    assert "Dicht (BWBR2): geldt vanaf 1 januari 2026 tot 31 december 2026" in teksten


async def test_een_generiek_begrip_gaat_mee(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    data["begrippen"][0]["kader"] = "generiek"
    assert any("generiek begrip" in t for t in _teksten(data))


async def test_verantwoording_telt_de_hele_audit_en_noemt_de_bronnen(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    data["audit"] = data["audit"] * 40
    assert len(data["audit"]) > 100
    teksten = _teksten(data)
    assert any(t.endswith(f"{len(data['audit'])} handelingen in de audit, per soort:") for t in teksten)
    assert "Artikel 9" in "\n".join(teksten) and f"Rol analyseren · {ART}" in teksten


async def test_de_route_geeft_een_pdf_met_een_veilige_bestandsnaam(client):
    wg = await _nieuw(client, naam='Rekeningafspraken "één" / 2026')
    wg = (await _bron(client, wg, bron_iri=ART))["werkgebied"]
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/export")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and r.headers["content-type"] == "application/pdf"
    assert re.fullmatch(r'attachment; filename="werkgebied-rekeningafspraken-een-2026-\d{8}-\d{6}\.pdf"', r.headers["content-disposition"])


async def test_de_route_kent_alleen_pdf_markdown_en_json_en_bestaande_werkgebieden(client):
    wg = await _nieuw(client)
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/export?formaat=docx")).status_code == 422
    assert (await client.get("/v1/werkgebieden/bestaat-niet/export")).status_code == 404


async def test_een_werkgebied_zonder_bronnen_geeft_toch_een_dossier(client):
    wg = await _nieuw(client)
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/export")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


async def test_het_zetten_gebeurt_niet_op_de_event_loop(client, monkeypatch):
    """Reportlab is puur Python: op de event loop houdt een groot dossier elk verzoek van de api vast."""
    wg, _ids = await _gevuld(client)
    lus, gezien = threading.get_ident(), []
    echt = export.pdf_export

    def spion(*a):
        gezien.append(threading.get_ident())
        return echt(*a)

    monkeypatch.setattr(export, "pdf_export", spion)
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/export")).status_code == 200
    assert gezien and lus not in gezien


async def test_de_echte_pdf_is_letterlijk_met_inhoud_en_bladwijzers(client, graaf, monkeypatch, pdftotext):
    """De standaardletters van een PDF maakten van deze tekens stil een ■; `≥` verloor zijn spaties."""
    bijzonder = "Een bedrag ≥ € 10 – na 1‑1‑2026 → Māori § 3   “citaat” & <tag>"

    def boom(iri=ART, second="Beta"):
        snap = snapshot(iri, second=second)
        for n in snap["nodes"]:
            if n["bron_iri"] == TWO:
                n.update(tekst=bijzonder, bron_hash=hashlib.sha256(bijzonder.encode()).hexdigest())
        snap["snapshot_id"] = store.digest(snap["nodes"])
        return snap

    async def resolve(doel):
        return boom(doel["bron_iri"])

    monkeypatch.setattr(werkgebieden, "_resolve_bron", resolve)
    snap = boom()
    fragment = element(snap, TWO, 4, 22, toelichting="Tekens: ≥ en ā.")
    await store.batch(request(snap, [fragment]), snap, "lex")
    wg = await _nieuw(client, naam="Tekens")
    wg = (await _bron(client, wg, bron_iri=ART))["werkgebied"]

    r = await client.get(f"/v1/werkgebieden/{wg['id']}/export?inhoud=alles")
    tekst = _tekst(r.content)
    assert "■" not in tekst
    # Het fragment (4–22) staat gemarkeerd in de tekst, met zijn nummer erachter: de woorden eromheen staan er letterlijk.
    assert bijzonder[:22] in tekst and "1‑1‑2026 → Māori § 3" in tekst and "“citaat” & <tag>" in tekst
    assert fragment["tekst"] in tekst and "Tekens: ≥ en ā." in tekst
    assert tekst.index("3. Werkgebied") < tekst.index("Aanleiding")             # eerst in de inhoudsopgave
    assert b"/Outlines" in r.content and b"/FontFile2" in r.content
    assert pdf_opmaak.aantal_paginas(r.content) >= 7                         # voorblad, inhoud en vijf delen


async def _spoor(data: dict) -> list[dict]:
    spoor: list[dict] = []
    pdf_opmaak.render(export.regels(data, V), spoor=spoor)
    return spoor


async def _met_begrippen(client, *namen: str) -> dict:
    """Een rapport met meer begrippen dan de fixture, in elke status een of meer."""
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    basis = next(b for b in data["begrippen"] if b["status"] == "concept")
    data["begrippen"] += [{**basis, "id": f"extra-{n}", "inhoud": {**basis["inhoud"], "naam": naam}} for n, naam in enumerate(namen)]
    data["begrippen"].append({**basis, "id": "weg", "status": "vervangen", "vervangen_door": "extra-0",
                              "inhoud": {**basis["inhoud"], "naam": "oud begrip"}})
    return data


async def test_elk_begrip_begint_op_een_eigen_pagina(client):
    data = await _met_begrippen(client, "termijn", "uitstel", "zekerheid")
    spoor = await _spoor(data)
    begrippen = [r for r in spoor if r["stijl"] == pdf_opmaak.BEGRIP]
    assert {r["tekst"] for r in begrippen} == {b["inhoud"]["naam"] for b in data["begrippen"]}
    assert len({r["pagina"] for r in begrippen}) == len(begrippen)
    for r in begrippen:
        # Bovenaan, of direct onder de kop van zijn groep: het eerste begrip van een groep deelt daarmee de pagina.
        ervoor = [x for x in spoor if x["pagina"] == r["pagina"] and spoor.index(x) < spoor.index(r)]
        assert r["bovenaan"] or all(x["stijl"] in ("Heading1", "Heading2", "Meta") for x in ervoor)


async def test_een_lang_begrip_loopt_door_en_het_volgende_begint_vers(client):
    data = await _met_begrippen(client, "termijn")
    lang = next(b for b in data["begrippen"] if b["inhoud"]["naam"] == "aanslag")
    lang["inhoud"] = {**lang["inhoud"], "uitleg": "\n\n".join(f"Alinea {n} van een lange uitleg." for n in range(120))}
    begrippen = [r for r in await _spoor(data) if r["stijl"] == pdf_opmaak.BEGRIP]
    op = {r["tekst"]: r for r in begrippen}
    assert op["termijn"]["pagina"] - op["aanslag"]["pagina"] >= 2 and op["termijn"]["bovenaan"]


async def test_een_groepskop_staat_nooit_alleen_en_er_is_geen_blanke_pagina(client):
    spoor = await _spoor(await _met_begrippen(client, "termijn", "uitstel"))
    laatste = max(r["pagina"] for r in spoor)
    # Pagina 1 is het getekende titelblad; een inhoudsopgave die doorloopt, heeft geen alinea's in het spoor.
    eerste = next(r["pagina"] for r in spoor if r["stijl"] == "Heading1")
    assert set(range(2, laatste + 1)) - {r["pagina"] for r in spoor} <= set(range(4, eerste))     # na colofon en begin inhoud
    for r in spoor:
        if r["stijl"] == "Heading2" and "begrippen (" in r["tekst"].lower():
            assert any(x["stijl"] == pdf_opmaak.BEGRIP and x["pagina"] == r["pagina"] for x in spoor)


async def test_voorstellen_en_afgewezen_hangen_niet_aan_het_vorige_stuk(client):
    spoor = await _spoor(await _met_begrippen(client, "termijn"))
    for kop in ("Afgewezen markeringen", "Open voorstellen van Lex voor begrippen"):
        assert any(r["tekst"] == kop and r["bovenaan"] for r in spoor), kop


async def test_elke_regeling_begint_op_een_nieuwe_pagina(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    titels = [export._regeling_titel(b, data) for b in data["bomen"]]
    spoor = await _spoor(data)
    assert titels and all(any(r["tekst"] == t and r["bovenaan"] for r in spoor) for t in titels)


async def test_begrippen_staan_in_de_inhoudsopgave_artikelen_niet(client):
    spoor = await _spoor(await _met_begrippen(client, "termijn"))
    assert all(r["inhoud"] for r in spoor if r["stijl"] == pdf_opmaak.BEGRIP)
    assert not any(r["inhoud"] for r in spoor if r["stijl"] == "Heading3")
    assert any(r["inhoud"] for r in spoor if r["stijl"] == "Heading1")


async def test_de_begrippagina_heeft_altijd_dezelfde_kopjes(client):
    wg, _ids = await _gevuld(client)
    regels = export.regels(await _data(wg), V)
    begin = [i for i, (s, _t) in enumerate(regels) if s == pdf_opmaak.BEGRIP]
    einde = regels.index(("Heading1", "Bijlage B. Begrippendiagrammen"))
    kopjes = ["Definitie", "Uitleg", "Toelichting", "Voorbeelden", "Interpretatiebronnen", "Waarop de definitie rust", "Passages", "Relaties", "Nog open", "Beoordeling"]
    assert len(begin) == 2
    for van, tot in zip(begin, [*begin[1:], einde], strict=True):
        assert [t for s, t in regels[van:tot] if s == "Heading4"] == kopjes


async def test_een_deelvraag_en_een_markering_blijven_bij_elkaar(client):
    wg, _ids = await _gevuld(client)
    regels = export.regels(await _data(wg), V)
    stijlen = [s for s, _t in regels]
    assert stijlen.count(pdf_opmaak.BLOK_BEGIN) == stijlen.count(pdf_opmaak.BLOK_EIND) >= 4
    open_ = 0
    for s in stijlen:                                             # nooit genest, en altijd weer dicht
        open_ += (s == pdf_opmaak.BLOK_BEGIN) - (s == pdf_opmaak.BLOK_EIND)
        assert open_ in (0, 1)
    assert open_ == 0
    assert pdf_opmaak.render(regels).startswith(b"%PDF")


def test_een_blok_dat_niet_op_een_pagina_past_loopt_door():
    regels = [(pdf_opmaak.BLOK_BEGIN, ""), ("Heading2", "Lang"), *[("BodyText", f"regel {n}") for n in range(200)], (pdf_opmaak.BLOK_EIND, "")]
    spoor: list[dict] = []
    pdf_opmaak.render(regels, spoor=spoor)
    assert len(spoor) == 201 and max(r["pagina"] for r in spoor) > 1


def test_een_breuk_op_een_lege_pagina_geeft_geen_blanke_pagina():
    regels = [(pdf_opmaak.PAGINA, ""), ("Heading1", "Een"), (pdf_opmaak.PAGINA, ""), (pdf_opmaak.PAGINA, ""), ("Heading1", "Twee")]
    spoor: list[dict] = []
    pdf_opmaak.render(regels, spoor=spoor)
    assert [(r["pagina"], r["bovenaan"]) for r in spoor] == [(1, True), (2, True)]


def test_het_spoor_is_van_de_laatste_ronde_van_de_inhoudsopgave():
    regels = [(pdf_opmaak.INHOUD, ""), (pdf_opmaak.PAGINA, ""), ("Heading1", "Een")]
    spoor: list[dict] = []
    pdf_opmaak.render(regels, spoor=spoor)
    assert len([r for r in spoor if r["tekst"] == "Een"]) == 1


def test_dossier_en_deelvragen_staan_in_het_rapport_met_hun_codes_en_komen_er_letterlijk_uit():
    wg = {"aanleiding": "Eerste alinea.\n\nTweede alinea.", "regelingen": [{"bwb_id": "BWBR1", "label": ""}], "bronnen": [
        {"id": "s1", "reden": "Kern"}], "deelvragen": [{"vraag": "Nog een vraag?", "status": "voorgesteld"}]}
    kandidaat = {"id": "k", "bron_iri": "urn:drie", "label": "Artikel 3", "rol": "kern", "overal": False, "besloten_door": None, "reden": ""}
    overzicht = {"modus": "deelvragen", "zonder_deelvraag": [], "zoekdekking": {"gezocht": True, "verouderd": True, "onvolledig": ["tekst"]},
                 "deelvragen": [{"nr": 1, "vraag": "Wie?", "status": "in_behandeling", "opnieuw_bekijken": False, "open_punten": [],
                                 "telling": {}, "bronnen": [{"bron_iri": "urn:negen", "label": "Artikel 9", "rol": "context", "selectie_id": "s1"}],
                                 "kandidaten": [{**kandidaat, "stand": "uitgesloten"}]}]}
    data = {"werkgebied": wg, "overzicht": overzicht}
    nodes = {"urn:negen": {"jci": "jci1.3:c:negen"}}
    dossier, deelvragen = export._dossier(data), export._deelvragen(data, nodes)

    assert deelvragen.deelvragen[0].status == "in_behandeling"           # de code; het label maakt de tekstlaag
    assert dossier_regels(dossier)[:5] == [
        ("Pagina", ""), ("Heading1", "3. Werkgebied"), ("Heading4", "Aanleiding"), ("BodyText", "Eerste alinea."), ("BodyText", "Tweede alinea.")]
    assert dossier_regels(dossier)[-1] == ("BodyText", "BWBR1 (BWBR1)")
    assert deelvragen_regels(deelvragen)[2:] == [
        ("BlokBegin", ""), ("Heading2", "Deelvraag 1"), ("BodyText", "Wie?"), ("Meta", "Stand: In behandeling · 1 bron"),
        ("BodyText", "Artikel 9 · context: Kern"), ("Meta", "jci1.3:c:negen"), ("BlokEind", "")]
    # Wat niet meedoet, staat in de bijlage.
    assert niet_meegenomen_regels(deelvragen, Wettekst(markeringen=0, beoordeeld=0), Begrippen())[:9] == [
        ("Heading2", "Uitgesloten bronnen"), ("BodyText", "Artikel 3 · uitgesloten voor deelvraag 1. Reden: niet vastgelegd"),
        ("Meta", "urn:drie"),
        ("Heading2", "Open voorstellen van Lex voor deelvragen en bronnen"),
        ("Meta", "Hierover is nog geen besluit genomen; ze horen niet tot de analyse."),
        ("Voorstel", "Voorstel voor een deelvraag: Nog een vraag?"),
        ("Heading2", "Zoekdekking"), ("BodyText", "Lex heeft gezocht, maar niet alles kon worden doorzocht: tekst."),
        ("Waarschuwing", "Het werkgebied veranderde na het zoeken.")]


async def test_het_rapport_overleeft_json_heen_en_terug(client):
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    terug = Rapport.model_validate_json(rapport.model_dump_json())
    assert terug == rapport and rapport_regels(terug) == rapport_regels(rapport)
    assert rapport.model_dump(mode="json")["schema_naam"] == "werkgebied-rapport-v5"


async def test_ook_de_json_draagt_geen_modelvragen_hashes_of_beurtmeting(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    for e in data["inventaris"]["elementen"]:
        e["trace"] = {"vraag": "GEHEIME-MODELVRAAG", "beslissing": {"door": "model"}}
        e["geproduceerd_door"] = {"model": "model-x", "instellingen": {"meting": {"fasen": [{"fase": "BEURTMETING"}]}}}
    alles = export.bouw_rapport(data, V).model_dump_json()
    assert "GEHEIME-MODELVRAAG" not in alles and "BEURTMETING" not in alles and "model-x" not in alles
    assert not any(a["bron_hash"] in alles for e in data["inventaris"]["elementen"] for a in e["ankers"])


# Velden die de tekst bewust niet toont: sleutels, of een keuze tussen twee velden die de andere kant van de test laat zien.
_NIET_GETOOND = {"id", "iri", "regeling", "herkomst", "code", "definitie_herkomst", "definitie_door", "oordeel", "modus", "geldig_tot",
                 "alternatieven", "r.wettekst.regelingen.0.bwb_id",
                 # Bij een bepaling is `van` de bepaling zelf, en de jci van het doel staat in de bijlage Samenhang.
                 *(f"r.wettekst.regelingen.0.{deel}.0.bepalingen.0.verwijzingen.0.{veld}" for deel in ("artikelen", "context")
                   for veld in ("van.label", "van.jci", "naar.jci")),
                 # Een markering die gemarkeerd in de wettekst staat, herhaalt haar tekst niet: die staat in het citaat erboven.
                 *(f"r.wettekst.regelingen.0.{deel}.0.bepalingen.0.markeringen.0.tekst" for deel in ("artikelen", "context")),
                 "r.wettekst.verwijzingen.0.van.jci"}


_EINDPUNT_LIFECYCLE = (".van.lifecycle", ".naar.lifecycle", ".eind.lifecycle")


def _vul(soort, pad: str, ja: bool, spoor: list[str]):
    """Een waarde voor elk veld: elke tekst is zijn eigen pad, elke keuze wordt doorlopen."""
    if get_origin(soort) in (Union, types.UnionType):
        return _vul(next(a for a in get_args(soort) if a is not type(None)), pad, ja, spoor)
    if get_origin(soort) is list:
        element = get_args(soort)[0]
        return _varianten(element, pad, ja, spoor)
    if get_origin(soort) is Literal:
        return get_args(soort)[0]
    if soort is bool:
        return ja
    if soort is int:
        return 3
    if soort is str:
        # De lifecycle van een relatie-eindpunt is een code die alleen het label kiest ("nog een voorstel van Lex").
        if pad not in _NIET_GETOOND and not _NIET_GETOOND & set(pad.split(".")) and not pad.endswith(_EINDPUNT_LIFECYCLE):
            spoor.append(pad)
        return pad
    return soort(**{naam: _vul(veld.annotation, f"{pad}.{naam}", ja, spoor) for naam, veld in soort.model_fields.items()
                    if veld.is_required() or naam not in ("door", "schema_naam", "versie")})


def _varianten(soort, pad: str, ja: bool, spoor: list[str]) -> list:
    """Een lijst krijgt een item per keuze in haar model: elke status, elke soort signaal."""
    if not (isinstance(soort, type) and issubclass(soort, BaseModel)):
        return [_vul(soort, f"{pad}.0", ja, spoor)]
    keuzes = [(n, get_args(v.annotation)) for n, v in soort.model_fields.items() if get_origin(v.annotation) is Literal and n != "door"]
    if not keuzes:
        return [_vul(soort, f"{pad}.0", ja, spoor)]
    naam, waarden = keuzes[0]
    return [_vul(soort, pad, ja, spoor).model_copy(update={naam: w}) for w in waarden]


async def test_de_reden_van_een_afwijzing_staat_bij_de_markering(client):
    wg, _ids = await _gevuld(client)
    regels = export.regels(await _data(wg), V)
    assert ("Meta", "Reden van afwijzing: Geen rechtssubject") in regels


async def test_een_heropende_markering_noemt_de_oude_afwijzing_niet(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    e = data["inventaris"]["afgewezen"][0]
    assert export._reden_afwijzing({**e, "lifecycle": "human_approved"}) == ""


async def test_een_passage_noemt_wie_haar_beoordeelde(client):
    wg, _ids = await _gevuld(client)
    regels = export.regels(await _data(wg), V)
    assert any(s == "Meta" and t.startswith("Beoordeeld door ") for s, t in regels)


async def test_een_brondefinitie_draagt_haar_vindplaats_ook_zonder_fragmenten(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    b = next(b for b in data["begrippen"] if b["inhoud"]["naam"] == "belastingschuldige")
    b["inhoud"] = {**b["inhoud"], "definitie_herkomst": "letterlijk"}
    b["definitie_onderbouwing"] = {"definitie_bron_iri": ONE, "definitie_vindplaats": "Artikel 9, eerste lid", "fragmenten": []}
    assert ("Meta", f"Vindplaats: Artikel 9, eerste lid · {ONE}") in export.regels(data, V)


async def test_elke_bron_in_deel_2_draagt_haar_bronreferentie_en_wie_haar_opnam(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    regels = export.regels(data, V)
    begin = next(i for i, (_s, t) in enumerate(regels) if t == "4. Deelvragen en bronnen")
    eind = next(i for i, (_s, t) in enumerate(regels) if t == "6. Analyse per bepaling")
    bron = data["overzicht"]["deelvragen"][0]["bronnen"][0]
    assert ("Meta", bron["bron_iri"]) in regels[begin:eind]
    s = data["werkgebied"]["bronnen"][0]
    assert ("Meta", f"Opgenomen door {s['toegevoegd_door']} op {export.datum(s['toegevoegd'])}.") in regels
    # Per deelvraag: wie haar opnam en wie haar voorstelde, en nooit als reden vermomd (WA TRM H1, 8 nov 2026).
    assert ("Meta", f"Opgenomen door {bron['besloten_door']}.") in regels[begin:eind] or \
        any(t.startswith(f"Opgenomen door {bron['besloten_door']}") for _s, t in regels[begin:eind])
    assert not any("Voorgesteld door Lex (" in t for _s, t in regels)


def test_de_bronregel_noemt_besluiter_en_herkomst():
    from app.werkgebied_rapport import DeelvraagBron, Vindplaats, _bronherkomst
    plek = Vindplaats(label="Artikel 9", iri=ONE)
    assert _bronherkomst(DeelvraagBron(vindplaats=plek, rol="analyseren", besloten_door="jurist-a",
                                       voorgesteld_door="lex")) == "Opgenomen door jurist-a, voorgesteld door Lex."
    assert _bronherkomst(DeelvraagBron(vindplaats=plek, rol="analyseren", besloten_door="jurist-a",
                                       voorgesteld_door="analist")) == "Opgenomen door jurist-a, zelf genoemd."
    assert _bronherkomst(DeelvraagBron(vindplaats=plek, rol="analyseren")) == ""


def test_elke_tekst_in_het_rapport_komt_in_de_uitvoer():
    """Een nieuw veld in het contract dat niemand toont, valt hier op: niets verdwijnt stil. Twee rondes, want een keuze
    laat soms het ene of het andere veld zien."""
    gevraagd: list[str] = []
    alles = ""
    for ja in (True, False):
        alles += "\n".join(t for _s, t in rapport_regels(_vul(Rapport, "r", ja, gevraagd)))
    assert sorted({m for m in gevraagd if m not in alles}) == []


def test_het_contract_kent_geen_onbekende_velden():
    with pytest.raises(ValidationError):
        Stand(op="2026-11-07", door="a", extra="b")


def _zonder_escape(tekst: str) -> str:
    return re.sub(r"\\(.)", r"\1", tekst)


async def test_markdown_en_pdf_hebben_dezelfde_inhoud(client):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    tekst = _zonder_escape(export.markdown_export(data, V).decode())
    for stijl, regel in export.regels(data, V):
        if stijl in (pdf_opmaak.SPANS, pdf_opmaak.DIAGRAM):          # geen tekst: markeringen in het citaat, een tekening
            continue
        if stijl == "Citaat" and "⁽" in tekst:                          # een gemarkeerd citaat: zonder **, haken en nummers letterlijk
            assert regel in re.sub(r"⁽[⁰¹²³⁴⁵⁶⁷⁸⁹]+⁾|[⸢⸣]", "", tekst.replace("**", "")), regel
        elif stijl == pdf_opmaak.TITELBLAD + "rij":                      # een rij wordt "- **Label:** waarde"
            label, _, waarde = regel.partition(": ")
            assert f"- **{label}:** {waarde}" in tekst, regel
        elif regel and stijl != "Waarschuwing":
            assert regel in tekst, regel


async def test_de_route_geeft_markdown_met_een_eigen_naam(client):
    wg, _ids = await _gevuld(client)
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/export?formaat=md")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown") and r.text.startswith("# ")
    assert re.search(r'filename="werkgebied-.*-\d{8}-\d{6}\.md"', r.headers["content-disposition"])
    assert "## 7. Begrippen" in r.text and "## Bijlage A. Begripskaarten" in r.text and "|---" not in r.text


@pytest.mark.parametrize("wettekst", ["*vet* en _schuin_ en `code`", "# geen kop", "1. geen lijst", "- geen lijst", "> geen citaat",
                                      "a <b> [c](d) \\ e", "regel een\nregel twee"])
def test_wettekst_blijft_in_markdown_letterlijk_en_wordt_geen_opmaak(wettekst):
    uit = markdown_opmaak.markdown([("Citaat", wettekst)])
    assert all(r == ">" or r.startswith("> ") for r in uit.strip().split("\n"))
    regels = [r[2:] for r in uit.strip().split("\n") if r != ">"]
    assert _zonder_escape("\n".join(regels)) == wettekst
    los = markdown_opmaak.markdown([("BodyText", wettekst)]).strip()
    assert _zonder_escape(los) == wettekst and not re.match(r"(#|-|>|\d+\.)", los)


def test_markdown_zet_koppen_en_stijlen_om_zonder_tabellen():
    uit = markdown_opmaak.markdown([
        ("Title", "Titel"), (pdf_opmaak.PAGINA, ""), (pdf_opmaak.PAGINA, ""), (pdf_opmaak.INHOUD, ""), ("Heading1", "1. Dossier"), (pdf_opmaak.BLOK_BEGIN, ""),
        ("Heading4", "Kopje"), (pdf_opmaak.MARKERING + "Rechtssubject", "Rechtssubject"), ("Waarschuwing", "Pas op"), ("Voorstel", "Een voorstel"),
        (pdf_opmaak.BEGRIP, "termijn"), (pdf_opmaak.BLOK_EIND, "")])
    assert uit == ("# Titel\n\n---\n\n- 1\\. Dossier\n\n## 1. Dossier\n\n**Kopje**\n\n**Rechtssubject**\n\n**Let op:** Pas op\n\n"
                   "*Een voorstel*\n\n#### termijn\n")


def test_de_bestandsnaam_draagt_de_nederlandse_tijd_op_de_seconde():
    assert bestandsnaam.met_tijd("x", "pdf", "2026-11-07T13:32:05+00:00") == "x-20261107-143205.pdf"
    assert bestandsnaam.met_tijd("x", "pdf", "2026-07-07T13:32:05+00:00") == "x-20260707-153205.pdf"    # zomertijd
    assert bestandsnaam.met_tijd("x", "pdf", "2026-11-07T13:32:05+00:00") != bestandsnaam.met_tijd("x", "pdf", "2026-11-07T13:32:06+00:00")


def test_een_teken_buiten_fira_valt_per_teken_terug():
    assert pdf_opmaak.opgemaakt("a b") == 'a<font name="DejaVu"> </font>b'
    assert pdf_opmaak.opgemaakt("a & <b>") == "a &amp; &lt;b&gt;"


def test_ook_een_lange_onafgebroken_iri_past():
    regels = [("Heading3", "Kop"), ("Meta", "urn:bwb:" + "x" * 900), ("Markering:Onbekend", "Klasse")]
    assert pdf_opmaak.render(regels).startswith(b"%PDF")


def test_het_schemabestand_hoort_bij_het_contract():
    """Wie het contract wijzigt, maakt het bestand opnieuw: `werkgebied_rapport.schrijf_schema()`."""
    from app import werkgebied_rapport
    assert json.loads(werkgebied_rapport.SCHEMA_PAD.read_text()) == werkgebied_rapport.json_schema()


async def test_colofon_noemt_kenmerk_status_en_wie_het_opstelde(client):
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    assert rapport.document.kenmerk == f"WG-{wg['id'][:8]}-r{wg['revisie']}" and rapport.document.concept
    regels = rapport_regels(rapport)
    begin = regels.index(("Heading4", "Colofon"))
    assert regels[begin - 1] == ("Pagina", "")                        # het colofon heeft een eigen pagina
    colofon = [t for _s, t in regels[begin:begin + 14]]
    assert "Kenmerk: " + rapport.document.kenmerk in colofon
    assert any(t.startswith("Status: ") and "concept" in t for t in colofon)
    assert "Begrippen geaccordeerd door: " + ", ".join(rapport.verantwoording.accordeurs) in colofon


async def test_samenvatting_telt_in_een_vaste_volgorde(client):
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    k = rapport.samenvatting
    assert [(t.code, t.aantal) for t in k.begrippen] == [("geaccordeerd", 1), ("concept", 1)]
    assert [t.code for t in k.markeringen][0] == "beoordeeld" and k.markeringen[-1].code == "afgewezen"
    regels = rapport_regels(rapport)
    assert ("Heading1", "1. Samenvatting") in regels
    assert ("BodyText", "Begrippen – geaccordeerd: 1, concept: 1") in regels


async def test_het_besluitenlog_noemt_wie_wat_besloot_met_onderwerp_en_reden(client):
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    akkoord = [b for b in rapport.verantwoording.besluiten if b.actie == "begrip-geaccordeerd"]
    assert len(akkoord) == 1 and akkoord[0].onderwerp == "belastingschuldige" and akkoord[0].reden == "Getoetst aan de wet"
    assert [b.op for b in rapport.verantwoording.besluiten] == sorted(b.op for b in rapport.verantwoording.besluiten)
    regels = rapport_regels(rapport)
    assert any(s == "BodyText" and "begrip geaccordeerd: belastingschuldige" in t for s, t in regels)
    assert ("Meta", "Reden: Getoetst aan de wet") in regels
    # Werk van Lex is geen besluit: alleen geteld.
    assert not any(b.actie.endswith("-gestart") for b in rapport.verantwoording.besluiten)


async def test_het_rapport_begint_met_een_titelblad_en_dan_het_colofon(client):
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    regels = rapport_regels(rapport)
    blad = [(s.removeprefix(pdf_opmaak.TITELBLAD), t) for s, t in regels if s.startswith(pdf_opmaak.TITELBLAD)]
    assert regels[:len(blad)] == [(pdf_opmaak.TITELBLAD + v, t) for v, t in blad]       # alleen vooraan
    assert {v for v, _t in blad} <= set(pdf_opmaak.TITELBLAD_VELDEN)
    assert ("titel", wg["naam"]) in blad and ("rij", "Kenmerk: " + rapport.document.kenmerk) in blad
    assert any(v == "rij" and t.startswith("Status: ") for v, t in blad)
    assert regels[len(blad):len(blad) + 2] == [("Pagina", ""), ("Heading4", "Colofon")]
    md = markdown_opmaak.markdown(regels)
    assert md.startswith(f"# {wg['naam']}\n") and f"- **Kenmerk:** {rapport.document.kenmerk}" in md


def test_een_contextbepaling_zonder_markering_staat_in_de_bijlage_en_niet_in_de_analyse():
    from bronmodel.antwoord import Vindplaats
    from app.werkgebied_rapport import Artikel, Bepaling, Regeling, context_regels, wettekst_regels
    ctx = Bepaling(vindplaats=Vindplaats(iri="urn:c", label="Artikel 2, lid 1"), rol="context", tekst="Contexttekst.")
    hoofd = Bepaling(vindplaats=Vindplaats(iri="urn:h", label="Artikel 3"), rol="analyseren", tekst="Analysetekst.")
    w = Wettekst(markeringen=0, beoordeeld=0, regelingen=[Regeling(bwb_id="BWBR1", titel="Wet", artikelen=[Artikel(kop="Artikel 3", bepalingen=[hoofd])],
                                                                    context=[Artikel(kop="Artikel 2", bepalingen=[ctx])])])
    analyse, bijlage = wettekst_regels(w), context_regels(w)
    assert ("Citaat", "Analysetekst.") in analyse and ("Citaat", "Contexttekst.") not in analyse
    assert ("Citaat", "Contexttekst.") in bijlage and ("Heading3", "Artikel 2") in bijlage
    assert ("Meta", "De contextbepalingen zonder markering staan in de bijlage Contextbepalingen.") in analyse


async def test_de_leeswijzer_toont_elke_klasse_met_naam_en_de_bijlagen_hebben_letters(client):
    from app.jas_klassen import JAS_KLASSEN_VOLGORDE
    from app.werkgebied_rapport import BIJLAGEN
    wg, _ids = await _gevuld(client)
    regels = export.regels(await _data(wg), V)
    begin, eind = regels.index(("Heading1", "2. Leeswijzer")), regels.index(("Heading1", "3. Werkgebied"))
    assert [t for s, t in regels[begin:eind] if s.startswith(pdf_opmaak.MARKERING)] == list(JAS_KLASSEN_VOLGORDE)
    bijlagen = [t for s, t in regels if s == "Heading1" and t.startswith("Bijlage")]
    assert bijlagen == [f"Bijlage {letter}. {naam}" for letter, naam in zip("ABCDEFG", BIJLAGEN, strict=True)]
    assert regels.index(("Heading1", "7. Begrippen")) < regels.index(("Heading1", bijlagen[0]))


async def test_de_graaf_geeft_regeling_en_artikel_en_vraagt_alleen_de_voorouders(client, rapportgraaf):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    bwbs, iris, _bronnen = rapportgraaf[-1]
    assert bwbs == ["BWBR0004770"] and ART in iris and ONE not in iris and "urn:bwb:BWBR0004770" not in iris
    rapport = export.bouw_rapport(data, V)
    [regeling] = rapport.voorblad.regelingen
    assert (regeling.soort, regeling.verantwoordelijke, regeling.afkorting) == ("wet", "Financiën", "IW")
    artikel = rapport.wettekst.regelingen[0].artikelen[0]
    assert artikel.inwerking == "2024-01-01" and artikel.gewijzigd_bij == "Stb.2023-499"
    regels = rapport_regels(rapport)
    assert ("Meta", "In werking sinds 1 januari 2024 · laatst gewijzigd bij Stb. 2023, 499.") in regels
    assert any(t.startswith("Invorderingswet 1990 (BWBR0004770, IW): geldt vanaf") and t.endswith("wet · verantwoordelijk: Financiën")
               for _s, t in regels)
    assert ("Meta", "Toestand in de graaf: http://wetten.overheid.nl/id/BWBR0004770/2026-10-01/0") in regels


async def test_zonder_graaf_zegt_het_rapport_wat_ontbreekt(client, monkeypatch):
    async def weg(bwbs, iris, bronnen):
        return {"volledig": False, "regelingen": {}, "structuur": {}}
    monkeypatch.setattr(bepaling_graaf, "lees", weg)
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    assert "graaf_onvolledig" in [s.soort for s in rapport.voorblad.signalen]
    assert rapport.wettekst.regelingen[0].artikelen[0].inwerking is None


def test_de_plaats_van_een_artikel_komt_uit_de_bronboom_met_titels_uit_de_graaf():
    nodes = {"urn:bwb:BWBR1": {"type": "Regeling", "parent_iri": "", "nummer": ""},
             "urn:bwb:BWBR1:hoofdstuk:2": {"type": "Hoofdstuk", "parent_iri": "urn:bwb:BWBR1", "nummer": "2"},
             "urn:bwb:BWBR1:hoofdstuk:2:paragraaf:3": {"type": "Paragraaf", "parent_iri": "urn:bwb:BWBR1:hoofdstuk:2", "nummer": "3"},
             "urn:bwb:BWBR1:artikel:25": {"type": "Artikel", "parent_iri": "urn:bwb:BWBR1:hoofdstuk:2:paragraaf:3", "nummer": "25",
                                          "vindplaats": "Artikel 25"}}
    data = {"graaf": {"volledig": True, "regelingen": {}, "structuur": {"urn:bwb:BWBR1:hoofdstuk:2": {"titel": "Uitbetaling"}}}}
    artikel = export._artikel("urn:bwb:BWBR1:artikel:25", nodes, data)
    assert [(d.soort, d.nummer, d.titel) for d in artikel.plaats] == [("Hoofdstuk", "2", "Uitbetaling"), ("Paragraaf", "3", "")]
    from app.werkgebied_rapport import _plaats
    assert _plaats(artikel.plaats) == "Hoofdstuk 2 – Uitbetaling › § 3"


def test_de_graafquery_neemt_alleen_strikte_iris_en_bwb_ids():
    q = bepaling_graaf.structuur_query(bepaling_graaf.geldige_iris(["urn:bwb:BWBR1:artikel:2", "urn:bwb:BWBR1> } DROP <x", "http://x"]))
    assert "<urn:bwb:BWBR1:artikel:2>" in q and "DROP" not in q and "http://x" not in q
    assert "BWBR0004770" in bepaling_graaf.regelingen_query(["BWBR0004770", "BWBR1> }"]) and "> }" not in bepaling_graaf.regelingen_query(["x> }"])


async def test_de_graaf_is_best_effort_en_kiest_bij_meer_waarden_de_kleinste(monkeypatch):
    rijen = [{"r": "urn:bwb:BWBR0004770", "afkorting": "IW", "soort": "wet"}, {"r": "urn:bwb:BWBR0004770", "afkorting": "Iw 1990"}]

    async def select(_client, q):
        return list(reversed(rijen)) if "afkorting" in q else []
    monkeypatch.setattr(bepaling_graaf, "sparql_select", select)
    uit = await ECHTE_LEES(["BWBR0004770"], [])
    assert uit["volledig"] and uit["regelingen"]["BWBR0004770"]["afkorting"] == "IW"

    async def kapot(_client, _q):
        raise ConnectionError("graaf weg")
    monkeypatch.setattr(bepaling_graaf, "sparql_select", kapot)
    assert (await ECHTE_LEES(["BWBR0004770"], ["urn:bwb:BWBR0004770:artikel:1"]))["volledig"] is False


async def test_verwijzingen_staan_bij_de_bepaling_en_in_de_samenhang_met_de_ankertekst_letterlijk(client, rapportgraaf):
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    assert ONE in rapportgraaf[-1][2]                                  # gevraagd vanuit de bronnodes in het dossier
    rapport = export.bouw_rapport(data, V)
    [binnen, buiten] = rapport.wettekst.verwijzingen
    assert binnen.in_dossier and not buiten.in_dossier and binnen.anker == "het tweede lid"
    assert buiten.naar.label == "Algemene wet bestuursrecht – Artikel 4:89" and buiten.naar.jci == ""
    regels = rapport_regels(rapport)
    assert ("Meta", "Verwijst naar Invorderingswet 1990 – Artikel 9, lid 2 (“het tweede lid”) · in dit dossier") in regels
    begin = regels.index(("Heading1", "Bijlage E. Samenhang"))
    eind = regels.index(("Heading1", "Bijlage F. Niet meegenomen"))
    deel = regels[begin:eind]
    assert ("Heading2", "Binnen het dossier (1)") in deel and ("Heading2", "Naar buiten het dossier (1)") in deel
    assert ("Citaat", "“artikel 4:89 van de Awb”") in deel and ("Meta", "urn:bwb:BWBR0005537:artikel:4%3A89") in deel


async def test_een_verwijzing_naar_een_artikel_waarvan_een_lid_in_het_dossier_staat_blijft_binnen(client, monkeypatch):
    graaf = copy.deepcopy(GRAAF)
    graaf["verwijzingen"] = [{"van": TWO, "naar": ART, "anker": "dit artikel", "label": "Artikel 9", "jci": "", "regeling": ""}]

    async def lees(bwbs, iris, bronnen):
        return graaf
    monkeypatch.setattr(bepaling_graaf, "lees", lees)
    wg, _ids = await _gevuld(client)
    [v] = export.bouw_rapport(await _data(wg), V).wettekst.verwijzingen
    assert v.in_dossier and v.naar.label == "Artikel 9"


async def test_verwijzingen_uit_de_graaf_zijn_ontdubbeld_en_gesorteerd(monkeypatch):
    rijen = [{"van": "urn:bwb:BWBR1:artikel:2", "naar": "urn:bwb:BWBR2:artikel:5", "anker": "a", "vindplaats": "Artikel 5", "vanlabel": "Artikel 2"},
             {"van": "urn:bwb:BWBR1:artikel:1", "naar": "urn:bwb:BWBR2:artikel:5", "anker": "b", "doellabel": "art. 5 (BWBR2)"},
             {"van": "urn:bwb:BWBR1:artikel:1", "naar": "urn:bwb:BWBR0002448", "anker": "c", "doellabel": "BWBR0002448"},
             {"van": "urn:bwb:BWBR1:artikel:2", "naar": "urn:bwb:BWBR2:artikel:5", "anker": "a", "vindplaats": "Artikel 5", "regeling": "Wet"}]

    async def select(_client, q):
        return rijen if "heeftVerwijzing" in q else []
    monkeypatch.setattr(bepaling_graaf, "sparql_select", select)
    uit = await ECHTE_LEES([], [], ["urn:bwb:BWBR1:artikel:1", "urn:bwb:BWBR1:artikel:2"])
    assert [(v["van"][-1], v["label"], v["regeling"]) for v in uit["verwijzingen"]] == [
        ("1", "", ""), ("1", "art. 5 (BWBR2)", ""), ("2", "Artikel 5", "Wet")]     # een kaal BWB-id als doelLabel is geen naam
    assert [v["van_label"] for v in uit["verwijzingen"]] == ["", "", "Artikel 2"]    # de bron zoals de graaf haar noemt (Leidraad: id:-IRI)



async def test_een_begrensde_verwijzingenlijst_telt_nooit_als_totaal(monkeypatch):
    """De grensregel: de query vraagt één rij meer dan de grens. Komt die extra rij, dan is de lijst niet alles."""
    monkeypatch.setattr(bepaling_graaf, "MAX_VERWIJZINGSRIJEN", 2)
    gevraagd: list[str] = []

    def rijen(n):
        return [{"van": "urn:bwb:BWBR1:artikel:1", "naar": f"urn:bwb:BWBR2:artikel:{i}", "anker": "a"} for i in range(n)]

    for n, volledig in ((2, True), (3, False)):
        async def select(_client, q, n=n):
            gevraagd.append(q)
            return rijen(n) if "heeftVerwijzing" in q else []
        monkeypatch.setattr(bepaling_graaf, "sparql_select", select)
        uit = await ECHTE_LEES([], [], ["urn:bwb:BWBR1:artikel:1"])
        assert (uit["volledig"], uit["verwijzingen_volledig"], len(uit["verwijzingen"])) == (volledig, volledig, 2)
    q = next(q for q in gevraagd if "heeftVerwijzing" in q)
    assert "LIMIT 3" in q
    # Wat de lezer uit een rij haalt, moet de SELECT ook teruggeven: een gebonden maar niet geselecteerde variabele is stil leeg.
    kop = q.split("WHERE")[0]
    assert all(f"?{x}" in kop for x in ("inGraaf", "vanlabel", "vindplaats", "doellabel", "jci", "regeling", "anker"))


async def test_een_onvolledige_samenhang_zegt_dat_bij_de_lijst_en_op_het_voorblad(client, monkeypatch):
    graaf = copy.deepcopy(GRAAF) | {"volledig": False, "verwijzingen_volledig": False}

    async def lees(bwbs, iris, bronnen):
        return graaf
    monkeypatch.setattr(bepaling_graaf, "lees", lees)
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    assert not rapport.wettekst.verwijzingen_volledig and "graaf_onvolledig" in [s.soort for s in rapport.voorblad.signalen]
    regels = rapport_regels(rapport)
    deel = regels[regels.index(("Heading1", "Bijlage E. Samenhang")):regels.index(("Heading1", "Bijlage F. Niet meegenomen"))]
    assert ("Heading2", "Binnen het dossier (minstens 1)") in deel and any(s == "Waarschuwing" and "onvolledig" in t for s, t in deel)


async def test_een_doel_buiten_de_graaf_zegt_dat(monkeypatch):
    rij = {"van": "urn:bwb:BWBR1:artikel:1", "naar": "urn:bwb:BWBR9:artikel:5", "anker": "a", "inGraaf": "false"}

    async def select(_client, q):
        return [rij] if "heeftVerwijzing" in q else []
    monkeypatch.setattr(bepaling_graaf, "sparql_select", select)
    [v] = (await ECHTE_LEES([], [], ["urn:bwb:BWBR1:artikel:1"]))["verwijzingen"]
    assert v["in_graaf"] is False
    from bronmodel.antwoord import Vindplaats

    from app.werkgebied_rapport import Verwijzing, _verwijst
    vp = Vindplaats(iri=v["naar"], label="Artikel 5")
    assert _verwijst(Verwijzing(van=vp, naar=vp, in_graaf=False)).endswith(" · niet in de kennisgraaf")



def test_het_doel_van_een_verwijzing_heet_een_keer_en_nooit_als_kale_iri():
    """Zoals het paneel (#1083): een regeling zonder naam in de graaf krijgt het BWB-id, en een naam staat er niet dubbel."""
    assert export._doel_label("urn:bwb:BWBR0043423", "", "") == "BWBR0043423"
    assert export._doel_label("urn:bwb:BWBR0002448", "", "", "Algemene termijnenwet") == "Algemene termijnenwet"
    assert export._doel_label("urn:bwb:BWBR0005537:artikel:3", "", "", "artikel 3 van de Awb").startswith("Artikel 3")
    assert export._doel_label("urn:bwb:BWBR0002320", "Algemene wet inzake rijksbelastingen", "BWBR0002320") == (
        "Algemene wet inzake rijksbelastingen")                     # zo staat het op acceptatie (art. 36 lid 1 Iw)
    assert export._doel_label("urn:bwb:BWBR0002320", "Algemene wet inzake rijksbelastingen",
                              "Algemene wet inzake rijksbelastingen") == "Algemene wet inzake rijksbelastingen"
    assert export._doel_label("urn:bwb:BWBR0005537:artikel:4%3A89", "Algemene wet bestuursrecht", "Artikel 4:89") == (
        "Algemene wet bestuursrecht – Artikel 4:89")
    assert export._doel_label("urn:bwb:BWBR0005537:artikel:3", "", "").startswith("Artikel 3")

async def test_tellingen_komen_alleen_mee_als_erom_gevraagd_wordt(monkeypatch):
    gevraagd: list[str] = []

    async def select(_client, q):
        gevraagd.append(q)
        return [{"wat": "in", "n": "31"}, {"wat": "urn:bwb-ns:grondslagVoor", "n": "2"}] if "COUNT" in q else []
    monkeypatch.setattr(bepaling_graaf, "sparql_select", select)
    iri = "urn:bwb:BWBR1:artikel:1"
    assert "tellingen" not in await ECHTE_LEES([], [], [iri]) and not any("COUNT" in q for q in gevraagd)
    uit = await ECHTE_LEES([], [], [iri], met_inkomend=True)
    assert uit["tellingen"] == {iri: {"in": 31, "grondslagVoor": 2}}


async def test_structuur_voor_geeft_de_delen_boven_een_bepaling_en_de_bepaling_zelf(monkeypatch):
    iri = "urn:bwb:BWBR1:hoofdstuk:2:artikel:25"

    async def plaatsen(iris):
        return [{"bron_iri": i, "pad": [{"iri": "urn:bwb:BWBR1:hoofdstuk:2"}, {"iri": i}]} for i in iris]
    monkeypatch.setattr(bepaling_graaf.graaf_mod, "plaatsen", plaatsen)
    assert await bepaling_graaf.structuur_voor([iri, "urn:bwb:BWBR1> } DROP"]) == ["urn:bwb:BWBR1:hoofdstuk:2", iri]
    assert await bepaling_graaf.structuur_voor([]) == []

async def test_een_markering_staat_gekleurd_en_genummerd_in_de_wettekst_en_het_citaat_blijft_letterlijk(client):
    wg, _ids = await _gevuld(client)
    rapport = export.bouw_rapport(await _data(wg), V)
    bepaling = next(b for a in rapport.wettekst.regelingen[0].artikelen for b in a.bepalingen if b.spans)
    for x in bepaling.spans:
        m = next(m for m in bepaling.markeringen if m.nr == x.nr)
        assert bepaling.tekst[x.start:x.eind] == m.tekst and x.klasse == m.klasse   # brongetrouw: de span is het fragment
    regels = rapport_regels(rapport)
    i = regels.index(("Citaat", bepaling.tekst))
    assert regels[i - 1][0] == pdf_opmaak.SPANS and json.loads(regels[i - 1][1])[0][2] == bepaling.spans[0].nr
    nr = bepaling.spans[0].nr
    assert any(s.startswith(pdf_opmaak.MARKERING) and t.startswith(f"{nr} · ") for s, t in regels)
    md = markdown_opmaak.markdown(regels)
    assert "⁽" in md and "**" in md


def test_overlappende_markeringen_zijn_deterministisch_en_de_woorden_blijven_letterlijk():
    t = "vindt uitbetaling aan de belanghebbende plaats"
    spans = [(22, 39, 2, "Rechtssubject"), (6, 17, 1, "Rechtsfeit"), (18, 39, 3, "Rechtsbetrekking")]
    a = pdf_opmaak.gemarkeerd(t, spans)
    assert a == pdf_opmaak.gemarkeerd(t, list(reversed(spans)))
    assert re.sub(r"<super>.*?</super>|<[^>]+>", "", a) == t
    # Optie B: de rechtsbetrekking omvat het rechtssubject, dus zij is een baan in haar randkleur; de rest heeft een vlak.
    rf, rs, rb = (JAS_KLASSE_KLEUREN[k] for k in ("Rechtsfeit", "Rechtssubject", "Rechtsbetrekking"))
    assert f'backColor="{rf[0]}"' in a and f'backColor="{rs[0]}"' in a and f'backColor="{rb[0]}"' not in a
    assert f'<u color="{rb[1]}"' in a and a.count("<u ") == 2         # "aan " en "de belanghebbende"
    md = markdown_opmaak.markdown([(pdf_opmaak.SPANS, json.dumps([list(x) for x in spans])), ("Citaat", t)])
    assert md.strip() == "> vindt **uitbetaling⁽¹⁾** ⸢aan **de belanghebbende⁽²⁾**⸣⁽³⁾ plaats"


def test_drie_niveaus_in_het_citaat_krijgen_twee_banen_en_een_ruimere_regelafstand():
    t = "Ingeval de grootte bekend is, kan de inspecteur een aanslag opleggen."
    spans = [(0, len(t), 1, "Rechtsbetrekking"), (0, 28, 2, "Voorwaarde"), (8, 18, 3, "Variabele en variabelewaarde"),
             (34, 47, 4, "Rechtssubject")]
    assert pdf_opmaak.citaatbanen(t, spans).aantal == 2
    a = pdf_opmaak.gemarkeerd(t, spans)
    assert 'offset="-2.6"' in a and 'offset="-6.2"' in a
    md = markdown_opmaak.markdown([(pdf_opmaak.SPANS, json.dumps([list(x) for x in spans])), ("Citaat", t)])
    assert md.strip() == ("> ⸢⸢Ingeval **de grootte⁽³⁾** bekend is⸣⁽²⁾, kan **de inspecteur⁽⁴⁾** een aanslag opleggen.⸣⁽¹⁾")
    spoor: list[dict] = []
    assert pdf_opmaak.render([(pdf_opmaak.SPANS, json.dumps([list(x) for x in spans])), ("Citaat", t)], spoor=spoor).startswith(b"%PDF")


async def test_de_route_geeft_het_document_als_json_met_een_schema_dat_erbij_hoort(client):
    wg, _ids = await _gevuld(client)
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/export?formaat=json")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    assert re.search(r'filename="werkgebied-.*-\d{8}-\d{6}\.json"', r.headers["content-disposition"])
    doc = r.json()
    assert doc["schema_naam"] == "werkgebied-rapport-v5" and Rapport.model_validate(doc).document.werkgebied_id == wg["id"]
    schema = await client.get("/v1/werkgebieden/export-schema")
    assert schema.status_code == 200 and schema.json()["$id"] == "urn:wetsanalyse:schema:werkgebied-rapport-v5"
    # Het document voldoet aan zijn schema: elk verplicht veld staat erin.
    assert set(schema.json()["required"]) <= set(doc)


async def test_de_inhoudscode_is_gelijk_bij_gelijke_inhoud_en_anders_bij_andere(client):
    from app.werkgebied_rapport import inhoud_hash, kort
    wg, ids = await _gevuld(client)
    data = await _data(wg)
    een = export.bouw_rapport(data, V)
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", een.document.inhoud_hash)
    # Een ander exportmoment of een andere exporteur verandert de inhoud niet.
    later = copy.deepcopy(data)
    later["export"] = {"actor": "jurist-b", "op": "2030-01-01T00:00:00+00:00"}
    assert export.bouw_rapport(later, V).document.inhoud_hash == een.document.inhoud_hash
    # Een andere beslissing wel, ook als de werkgebiedrevisie gelijk blijft.
    await _beslis(ids["lid2"], "heropen", snapshot())
    ander = export.bouw_rapport(await _data(wg), V)
    assert ander.document.kenmerk == een.document.kenmerk and ander.document.inhoud_hash != een.document.inhoud_hash
    # Na te rekenen uit de JSON: de hash leeg en zonder stand.
    terug = Rapport.model_validate_json(een.model_dump_json())
    assert inhoud_hash(terug) == een.document.inhoud_hash
    regels = rapport_regels(een)
    assert (pdf_opmaak.TITELBLAD + "rij", "Inhoudscode: " + kort(een.document.inhoud_hash)) in regels
    assert any(s == "Meta" and t.startswith("Inhoudscode: " + een.document.inhoud_hash) for s, t in regels)


async def test_de_voetregel_draagt_de_inhoudscode(client, monkeypatch):
    from app.werkgebied_rapport import kort
    wg, _ids = await _gevuld(client)
    data = await _data(wg)
    gezien = {}
    echt = pdf_opmaak.render

    def render(regels, **kw):
        gezien.update(kw)
        return echt(regels, **kw)
    monkeypatch.setattr(pdf_opmaak, "render", render)
    export.pdf_export(data, V)
    assert f"inhoud {kort(export.bouw_rapport(data, V).document.inhoud_hash)}" in gezien["voet"]


# --- relaties tussen markeringen en het regelskelet (ADR-011) ----------------------------------------------------------

AR, VAR, PAR, OP, VW, TA, RF = ("Afleidingsregel", "Variabele en variabelewaarde", "Parameter en parameterwaarde", "Operator",
                                "Voorwaarde", "Tijdsaanduiding", "Rechtsfeit")


def _el(snap, iri, start, eind, klasse, **extra) -> dict:
    return {**element(snap, iri, start, eind, **extra), "klasse": klasse}


async def _regel_met_relaties(client, *, compleet: bool = True, beoordeeld: bool = True) -> tuple[dict, dict]:
    """Een afleidingsregel in lid 1 met haar relaties; operator, operand, voorwaarde, tijd en een uitzondering staan in lid 2.
    Lid 1 is "😀 Alfa Alfa", lid 2 "Beta". Met `beoordeeld` keurt een jurist eerst alle markeringen goed; anders zijn de
    eindpunten van de relaties nog voorstellen van Lex."""
    from app import annotatie_v2_relaties as rel
    from app.annotatie_v2_contracts import RelatieBeslissing, RelatieInvoer

    snap = snapshot()
    elementen = [_el(snap, ONE, 0, 11, AR), _el(snap, ONE, 2, 6, VAR),
                 _el(snap, ONE, 7, 11, PAR, jas_subtype="parameter")]
    if compleet:
        elementen += [_el(snap, TWO, 0, 2, OP), _el(snap, TWO, 2, 4, VAR), _el(snap, TWO, 0, 4, VW),
                      _el(snap, TWO, 1, 3, PAR, jas_subtype="parameterwaarde"), _el(snap, TWO, 3, 4, TA),
                      _el(snap, TWO, 1, 4, RF)]
    uit = await store.batch(request(snap, elementen), snap, "lex")
    ids = {(e["klasse"], e["tekst"]): e["id"] for e in uit["elementen"]}
    if beoordeeld:
        for e in uit["elementen"]:
            await _beslis(e["id"], "approve", snap)
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    if not compleet:
        return wg, ids
    regel = ids[(AR, "😀 Alfa Alfa")]

    async def revisies() -> dict:
        return {l["bron_iri"]: l["revisie"] for l in (await store.weergave(snap))["lagen"]}

    async def leg(van, naar, type_, **extra) -> dict:
        def ep(x):
            return {"soort": "element", "id": x}
        return (await rel.leg(RelatieInvoer(van=ep(van), naar=ep(naar), type=type_, verwachte_revisies=await revisies(), **extra),
                              "jurist-a"))["relatie"]
    await leg(regel, ids[(VAR, "Alfa")], "uitvoer")
    await leg(ids[(PAR, "Alfa")], regel, "invoer", volgorde=2)
    await leg(ids[(VAR, "ta")], regel, "invoer", volgorde=1)
    await leg(ids[(OP, "Be")], regel, "operator_in")
    await leg(ids[(VAR, "ta")], ids[(OP, "Be")], "operand", volgorde=2)
    await leg(ids[(PAR, "Alfa")], ids[(OP, "Be")], "operand", volgorde=1)
    await leg(regel, ids[(VW, "Beta")], "voorwaarde")
    await leg(ids[(PAR, "et")], ids[(PAR, "Alfa")], "waarde")
    await leg(regel, ids[(TA, "a")], "tijd")
    await leg(ids[(VW, "Beta")], regel, "uitzondering_op")
    await leg(regel, ids[(RF, "eta")], "toepassing")
    # Een tweede uitvoer, afgewezen: die staat nergens, en telt niet als tweede uitvoer.
    weg = await leg(regel, ids[(TA, "a")], "uitvoer", toelichting="afgewezen uitvoer")
    await rel.beslis(weg["id"], RelatieBeslissing(type="reject", verwachte_revisies=await revisies(), comment="geen uitvoer"),
                     "jurist-a")
    return wg, ids


def _skelet(regels: list) -> list[tuple[str, str]]:
    begin = next(i for i, (s, t) in enumerate(regels) if s == "Heading4" and t.startswith("Regelskelet bij"))
    return regels[begin:regels.index((pdf_opmaak.BLOK_EIND, ""), begin)]


async def test_het_regelskelet_is_volledig_en_op_volgorde(client):
    wg, _ids = await _regel_met_relaties(client)
    data = await _data(wg)
    teksten = [t for _s, t in _skelet(export.regels(data, V))]
    assert teksten[0] == "Regelskelet bij 1 · “😀 Alfa Alfa”"
    akkoord = " · beoordeeld: akkoord"
    assert [t for t in teksten[2:]] == [x + akkoord for x in (
        "Uitvoer: 2 · “Alfa” (Variabele en variabelewaarde)",
        "Invoer 1: “ta” (Variabele en variabelewaarde, in Lid 2)",
        "Invoer 2: 3 · “Alfa” (Parameter en parameterwaarde)",
        "Operator: “Be” (Operator, in Lid 2)",
        "Operand 1: 3 · “Alfa” (Parameter en parameterwaarde)",
        "Operand 2: “ta” (Variabele en variabelewaarde, in Lid 2)",
        "Voorwaarde: “Beta” (Voorwaarde, in Lid 2)",
        "Parameter: 3 · “Alfa” (Parameter en parameterwaarde)",
        "Waarde: “et” (Parameter en parameterwaarde, in Lid 2)",
        "Tijd: “a” (Tijdsaanduiding, in Lid 2)",
        "Uitzondering op deze regel: “Beta” (Voorwaarde, in Lid 2)",
        "Vindt toepassing op: “eta” (Rechtsfeit, in Lid 2)")]
    # Lijsten, geen tabellen.
    assert not any(r.lstrip().startswith("|") for r in export.markdown_export(data, V).decode().splitlines())
    # Het skelet staat ook in het document zelf.
    regel = export.bouw_rapport(data, V).wettekst.regelingen[0].artikelen[0].bepalingen[0].markeringen[0]
    assert regel.klasse == AR and [d.volgorde for d in regel.regelskelet.invoer] == [1, 2]
    assert [o.operator.eind.tekst for o in regel.regelskelet.operatoren] == ["Be"]
    # En in de PDF, langs dezelfde regels: elke regel van het skelet wordt een eigen alinea, op één pagina.
    regels = export.regels(data, V)
    spoor = await _spoor(data)
    soorten = ("Heading4", "BodyText")
    gezet = [a for a in spoor if a["stijl"] in soorten]
    getoond = [t for s, t in regels if s in soorten]
    assert len(gezet) == len(getoond)
    begin = getoond.index("Regelskelet bij 1 · “😀 Alfa Alfa”")
    assert gezet[begin]["stijl"] == "Heading4"
    assert len({a["pagina"] for a in gezet[begin:begin + 13]}) == 1


async def test_een_afgewezen_relatie_staat_alleen_in_de_bijlage_met_haar_reden(client):
    """WA TRM H1 (8 nov 2026): afgewezen relaties stonden nergens. Ze tellen niet mee in de analyse en het skelet, maar
    de lezer ziet in de bijlage wat een jurist afwees en waarom."""
    wg, _ids = await _regel_met_relaties(client)
    data = await _data(wg)
    assert any(r["lifecycle"] == "rejected" for r in data["markeringsrelaties"])
    regels = export.regels(data, V)
    begin = regels.index(("Heading2", "Afgewezen relaties"))
    analyse = "\n".join(t for _s, t in regels[:begin])
    assert "afgewezen uitvoer" not in analyse and "precies één uitvoer" not in analyse
    assert sum(t.startswith("Uitvoer: ") for _s, t in regels) == 1
    rapport = export.bouw_rapport(data, V)
    assert all(r.lifecycle != "rejected" for b in rapport.wettekst.regelingen[0].artikelen[0].bepalingen for r in b.relaties)
    [weg] = rapport.wettekst.afgewezen_relaties
    assert (weg.code, weg.reden_afwijzing) == ("uitvoer", "geen uitvoer")
    assert regels[begin + 2] == ("BodyText", "1 · “😀 Alfa Alfa” (Afleidingsregel) levert op “a” (Tijdsaanduiding, in Lid 2)")
    assert regels[begin + 3] == ("Meta", "afgewezen · afgewezen uitvoer · Reden van afwijzing: geen uitvoer")


async def test_een_vervangen_relatie_staat_nergens_in_het_rapport(client):
    """`vervangen` is niet actueel (ADR-011): de lezer laat hem weg, en het rapport ook als hij er toch in staat."""
    wg, _ids = await _regel_met_relaties(client)
    data = await _data(wg)
    data["markeringsrelaties"] = [{**r, "lifecycle": "vervangen"} if r["type"] == "uitvoer" and r["lifecycle"] != "rejected"
                                  else r for r in data["markeringsrelaties"]]
    regels = export.regels(data, V)
    assert not any(t.startswith("Uitvoer: ") for _s, t in regels)
    assert all(r["lifecycle"] != "vervangen" for r in export._geldend(data))


async def test_de_relaties_staan_als_lijst_bij_de_bepaling_van_de_drager(client):
    wg, _ids = await _regel_met_relaties(client)
    data = await _data(wg)
    lid1, lid2 = export.bouw_rapport(data, V).wettekst.regelingen[0].artikelen[0].bepalingen
    # Elke relatie één keer, bij de drager: de regel en de parameter in lid 1; de operator en de uitzondering in lid 2.
    assert sorted(r.code for r in lid1.relaties) == sorted(["uitvoer", "invoer", "invoer", "operator_in", "voorwaarde", "tijd",
                                                            "toepassing", "waarde"])
    assert sorted(r.code for r in lid2.relaties) == ["operand", "operand", "uitzondering_op"]
    regels = export.regels(data, V)
    i = regels.index(("BodyText", "1 · “😀 Alfa Alfa” (Afleidingsregel) levert op 2 · “Alfa” (Variabele en variabelewaarde)"))
    assert ("Heading4", "Relaties") in regels[:i] and regels[i + 1] == ("Meta", "beoordeeld: akkoord")
    assert ("BodyText", "“ta” (Variabele en variabelewaarde, in Lid 2) is invoer van 1 · “😀 Alfa Alfa” (Afleidingsregel) · plek 1") in regels
    assert "levert op 2 · “Alfa”" in export.markdown_export(data, V).decode()


async def test_een_regel_zonder_relaties_zegt_wat_ontbreekt(client):
    wg, _ids = await _regel_met_relaties(client, compleet=False)
    regels = export.regels(await _data(wg), V)
    skelet = [t for _s, t in _skelet(regels)]
    for zin in ("Geen uitvoer vastgelegd.", "Geen invoer vastgelegd.", "Geen operatoren vastgelegd.", "Geen voorwaarden vastgelegd.",
                "Geen parameters vastgelegd.", "Geen tijdsaanduiding vastgelegd.", "Geen uitzonderingen vastgelegd.",
                "Geen toepassing vastgelegd."):
        assert zin in skelet
    assert ("Heading4", "Relaties") not in regels


async def test_een_ontbrekende_uitvoer_terwijl_de_rest_er_staat(client):
    wg, _ids = await _regel_met_relaties(client)
    data = await _data(wg)
    data["markeringsrelaties"] = [r for r in data["markeringsrelaties"] if r["type"] != "uitvoer"]
    skelet = [t for _s, t in _skelet(export.regels(data, V))]
    assert "Geen uitvoer vastgelegd." in skelet and any(t.startswith("Invoer 1: ") for t in skelet)


async def test_een_relatie_heet_niet_akkoord_zolang_haar_eindpunten_voorstel_zijn(client):
    """WA TRM H1 (8 nov 2026): een relatie die de jurist legde tussen twee voorstellen van Lex heette "beoordeeld:
    akkoord". Een goedgekeurde relatie keurt haar eindpunten niet goed (ADR-011)."""
    wg, _ids = await _regel_met_relaties(client, beoordeeld=False)
    data = await _data(wg)
    regels = export.regels(data, V)
    i = regels.index(("BodyText", "1 · “😀 Alfa Alfa” (Afleidingsregel, nog een voorstel van Lex) levert op "
                                  "2 · “Alfa” (Variabele en variabelewaarde, nog een voorstel van Lex)"))
    assert regels[i + 1] == ("Meta", "vastgelegd; een eindpunt is nog een voorstel van Lex")
    skelet = [t for _s, t in _skelet(regels)]
    assert "Uitvoer: 2 · “Alfa” (Variabele en variabelewaarde, nog een voorstel van Lex) · vastgelegd; een eindpunt is nog " \
        "een voorstel van Lex" in skelet
    assert not any(t.endswith("beoordeeld: akkoord") for t in skelet)


async def test_standaard_toont_het_rapport_alleen_wat_een_jurist_beoordeelde(client):
    """WA TRM H1 (8 nov 2026): alle onbeoordeelde voorstellen stonden uitgeschreven (153 kB). Met `inhoud=beoordeeld`
    (de standaard van de route) staat in de analyse alleen wat een jurist beoordeelde; de telling noemt wat er niet staat.
    Een relatie die de jurist legde blijft staan, ook als haar eindpunten nog voorstellen zijn."""
    wg, _ids = await _regel_met_relaties(client, beoordeeld=False)
    alles = await _data(wg)
    data = await export.verzamel(wg["id"], "jurist-a", werkgebieden.resolve_bron, werkgebieden.toestanden_van,
                                 bepaling_graaf.lees, inhoud="beoordeeld")
    rapport = export.bouw_rapport(data, V)
    assert rapport.document.inhoud == "beoordeeld" and export.bouw_rapport(alles, V).document.inhoud == "alles"
    bepalingen = [b for r in rapport.wettekst.regelingen for a in r.artikelen for b in a.bepalingen]
    assert not any(m for b in bepalingen for m in b.markeringen) and not rapport.wettekst.buiten_tekst
    assert rapport.wettekst.weggelaten_voorstellen == rapport.wettekst.markeringen > 0
    assert any(r.code == "uitvoer" for b in bepalingen for r in b.relaties), "de relatie van de jurist blijft"
    regels = export.regels(data, V)
    assert any(t.endswith("niet in dit rapport: het toont alleen wat een jurist beoordeelde. Exporteer met voorstellen om ze "
                          "te zien.") for _s, t in regels)
    assert len(export.markdown_export(data, V)) < len(export.markdown_export(alles, V))


async def test_de_route_kiest_standaard_alleen_beoordeeld(client):
    wg, _ids = await _regel_met_relaties(client, beoordeeld=False)
    standaard = (await client.get(f"/v1/werkgebieden/{wg['id']}/export?formaat=json")).json()
    met = (await client.get(f"/v1/werkgebieden/{wg['id']}/export?formaat=json&inhoud=alles")).json()
    assert (standaard["document"]["inhoud"], met["document"]["inhoud"]) == ("beoordeeld", "alles")
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/export?inhoud=soms")).status_code == 422


ONTBREEKT_REGEL = ["variabele en variabelewaarde “Alfa”: waarvan zij een kenmerk is", "voorwaarde “Beta”: wat zij toetst",
                   "variabele en variabelewaarde “ta”: waarvan zij een kenmerk is"]


async def test_een_bepaling_draagt_het_diagram_rond_haar_centrale_markering(client):
    """Deelactiviteit 2c (Handleiding §3.4c): onder de bepaling met de afleidingsregel één diagram, met de voorwaarde uit lid 2
    erin. Het rechtsfeit hangt er alleen tekstueel aan ("vindt toepassing op", geen structuur): het krijgt in lid 2 een eigen
    diagram. In de PDF een tekening, in Markdown een Mermaid-blok."""
    wg, ids = await _regel_met_relaties(client)
    data = await _data(wg)
    lid1, lid2 = export.bouw_rapport(data, V).wettekst.regelingen[0].artikelen[0].bepalingen
    [d] = lid1.diagrammen
    assert (d.centraal, d.klasse, d.nr) == (ids[(AR, "😀 Alfa Alfa")], AR, 1)
    # Sluitend (skill relaties.md): de regel zelf is compleet; wat de bron verder verwacht en ontbreekt, staat erbij, ook
    # bij de voorwaarde en variabele in lid 2 (daar eindpunt, maar wel getoetst op hun relaties).
    assert sorted(d.ontbreekt) == sorted(ONTBREEKT_REGEL)
    knopen = {k.id: k for k in d.knopen}
    assert knopen[ids[(VW, "Beta")]].elders == "Lid 2" and knopen[ids[(VW, "Beta")]].nr == 0
    assert ids[(RF, "eta")] not in knopen and [x.centraal for x in lid2.diagrammen] == [ids[(RF, "eta")]]
    assert not {"uitzondering_op", "toepassing"} & {l.code for l in d.lijnen}, "tekstuele relaties staan in de lijst, niet hier"
    assert all(l.code != "uitvoer" or l.naar != ids[(TA, "a")] for l in d.lijnen)            # de afgewezen uitvoer niet
    regels = export.regels(data, V)
    assert ("Heading4", "Diagram rond afleidingsregel 1") in regels
    assert sum(s == pdf_opmaak.DIAGRAM for s, _t in regels) == 2
    md = export.markdown_export(data, V).decode()
    assert "```mermaid\nflowchart TB" in md and "levert op" in md
    assert export.pdf_export(data, V).startswith(b"%PDF")


async def test_de_route_geeft_hetzelfde_diagram_als_json_en_als_svg(client):
    """Hergebruik buiten het rapport: dezelfde buurt en hetzelfde plaatje, rond één centrale markering."""
    _wg, ids = await _regel_met_relaties(client)
    regel = ids[(AR, "😀 Alfa Alfa")]
    r = await client.get("/v1/annotatie/diagram", params={"element_id": regel})
    assert r.status_code == 200, r.text
    d = r.json()["diagram"]
    assert d["centraal"] == regel and sorted(d["ontbreekt"]) == sorted(ONTBREEKT_REGEL)
    assert {k["id"] for k in d["knopen"]} >= {ids[(VW, "Beta")], ids[(OP, "Be")], ids[(VAR, "Alfa")]}
    assert len(r.json()["plaatsing"]["knopen"]) == len(d["knopen"])
    svg = await client.get("/v1/annotatie/diagram", params={"element_id": regel, "vorm": "svg"})
    assert svg.headers["content-type"].startswith("image/svg+xml") and "levert op" in svg.text
    geen = await client.get("/v1/annotatie/diagram", params={"element_id": ids[(VAR, "Alfa")]})
    assert geen.status_code == 422 and geen.json()["detail"]["fout"] == "geen_centrale_klasse"
    # De werkplek tekent zelf: elke lijn draagt haar stuk, haar label en de relatie die je erop kiest.
    lijnen = r.json()["lijnen"]
    assert len(lijnen) == len(d["lijnen"]) and all(l["relatie_id"].startswith("R") for l in lijnen)
    assert {"levert op"} <= {" ".join(l["label"]) for l in lijnen}


async def test_de_diagrammen_van_een_bepaling_zijn_die_van_het_rapport(client, graaf, monkeypatch):
    """De tab *Diagram* van het annotatiepaneel: per bepaling dezelfde keuze als het werkgebiedrapport (één diagram rond
    de afleidingsregel; de voorwaarde en het rechtsfeit uit lid 2 hangen erin), met de lijnen om te tekenen."""
    from app import annotatie_v2

    monkeypatch.setattr(annotatie_v2, "_resolve_bron", graaf.resolve)
    wg, ids = await _regel_met_relaties(client)
    lid1, lid2 = export.bouw_rapport(await _data(wg), V).wettekst.regelingen[0].artikelen[0].bepalingen
    for iri, verwacht in ((ONE, [d.centraal for d in lid1.diagrammen]), (ART, [ids[(AR, "😀 Alfa Alfa")], ids[(RF, "eta")]])):
        r = await client.get("/v1/annotatie/diagrammen", params={"bron_iri": iri})
        assert r.status_code == 200, r.text
        assert [x["diagram"]["centraal"] for x in r.json()["diagrammen"]] == verwacht
    een = (await client.get("/v1/annotatie/diagrammen", params={"bron_iri": ONE})).json()
    [x] = een["diagrammen"]
    knopen = {k["id"]: k for k in x["diagram"]["knopen"]}
    assert knopen[ids[(VW, "Beta")]]["elders"] == "Artikel 9, lid 2" and len(x["plaatsing"]["knopen"]) == len(knopen)
    assert all(l["relatie_id"] for l in x["lijnen"])
    assert sorted((r["knoop"], r["codes"], r["richting"]) for r in x["ontbreekt_rollen"]) == sorted([
        (ids[(VAR, "Alfa")], ["kenmerk"], "uit"), (ids[(VW, "Beta")], ["invoer"], "in"), (ids[(VAR, "ta")], ["kenmerk"], "uit")])
    assert een["los"] == []                                      # elke markering in lid 1 hangt aan de regel
    # Alleen lid 2 in beeld: de afleidingsregel in lid 1 is daar een eindpunt (wat eraan hangt, hoort bij lid 1), dus het
    # rechtsfeit en de voorwaarde in lid 2 krijgen elk een eigen diagram (in het rapport hangen ze in dat van lid 1).
    twee = (await client.get("/v1/annotatie/diagrammen", params={"bron_iri": TWO})).json()
    los = {x["diagram"]["centraal"]: x for x in twee["diagrammen"]}
    # Wat in lid 2 alleen aan de regel in lid 1 hangt, staat met alleen lid 2 in beeld in geen diagram, maar het is niet
    # los: het hangt via lid 1 aan een centrale formulering.
    assert twee["los"] == []
    assert set(los) == {ids[(RF, "eta")], ids[(VW, "Beta")]} and [x.centraal for x in lid2.diagrammen] == [ids[(RF, "eta")]]
    rf = los[ids[(RF, "eta")]]
    assert {k["id"] for k in rf["diagram"]["knopen"]} == {ids[(RF, "eta")]}, "vindt toepassing op is geen structuur"
    # Het rechtsfeit mist wat het creëert, zijn voorwerp en zijn tijdstip (altijd), en wie het verricht (na te gaan): met
    # type en richting, om meteen aan te vullen.
    rollen = {r["label"]: (r["codes"], r["richting"], r["altijd"]) for r in rf["ontbreekt_rollen"]}
    assert rollen["wie het verricht (bij een handeling)"] == (["verricht"], "in", False)
    assert {k for k, v in rollen.items() if v[2]} == set(rf["diagram"]["ontbreekt"]) == {
        "de rechtsbetrekking die het creëert, wijzigt of beëindigt", "voorwerp", "tijdstip of periode"}



async def test_de_bijlage_toont_een_diagram_met_begrippen_pas_als_elke_formulering_er_een_heeft(client):
    """Handleiding §3.4c: zodra elke formulering van een diagram haar begrip heeft, mag hetzelfde diagram met begrippen. Een
    voorwaarde houdt haar tekst (zij krijgt een omschrijving bij haar drager)."""
    wg, ids = await _regel_met_relaties(client)
    data = await _data(wg)
    regels = export.regels(data, V)
    begin = regels.index(("Heading1", "Bijlage B. Begrippendiagrammen"))
    bijlage = regels[begin:regels.index(("Heading1", "Bijlage C. Bronnenregister"))]
    assert not any(s == pdf_opmaak.DIAGRAM_BEGRIPPEN for s, _t in bijlage)
    assert any(t.startswith("Lid 1 – rond afleidingsregel 1: nog geen begrip bij 1 · Afleidingsregel") for _s, t in bijlage)
    # Geef elke formulering in het diagram een geaccordeerd begrip: dan staat het er wel, met de namen in de knopen.
    rapport = export.bouw_rapport(data, V)
    [d] = rapport.wettekst.regelingen[0].artikelen[0].bepalingen[0].diagrammen
    for i, k in enumerate(d.knopen):
        k.begrip = f"begrip {i}"
    regels = rapport_regels(rapport)
    begin = regels.index(("Heading1", "Bijlage B. Begrippendiagrammen"))
    diagrammen = [t for s, t in regels[begin:] if s == pdf_opmaak.DIAGRAM_BEGRIPPEN]
    assert len(diagrammen) == 1 and "begrip 0" in diagrammen[0]
    # Per regeling een kop van niveau 2, zoals in hoofdstuk 6: zo staat de bijlage in de inhoudsopgave (niveau 3 niet).
    bijlage = regels[begin:regels.index(("Heading1", "Bijlage C. Bronnenregister"))]
    assert ("Heading2", rapport.wettekst.regelingen[0].titel) in bijlage
    assert ("Heading3", "Lid 1 – rond afleidingsregel 1") in bijlage
    md = markdown_opmaak.markdown(regels)
    assert md.count("```mermaid") == 3 and "begrip 0" in md                    # twee diagrammen, één met begrippen


async def test_het_begrip_van_een_markering_komt_uit_een_dragende_koppeling_aan_een_geaccordeerd_begrip():
    data = {"begrippen": [
        {"status": "geaccordeerd", "inhoud": {"naam": "termijn"}, "koppelingen": [
            {"element_id": "a", "rol": "duiding", "beoordeling": "akkoord"}, {"element_id": "b", "rol": "context", "beoordeling": "akkoord"},
            {"element_id": "c", "rol": "duiding", "beoordeling": "afgewezen"}]},
        {"status": "concept", "inhoud": {"naam": "concept"}, "koppelingen": [{"element_id": "d", "rol": "duiding", "beoordeling": "open"}]}]}
    assert export._begrip_per_element(data) == {"a": "termijn"}


def test_een_ongenummerd_onderdeel_heet_naar_zijn_plaats_niet_naar_de_vindplaats_van_zijn_ouder():
    """Een streepje draagt in de graaf de vindplaats van zijn ouder ("Artikel 25.3a.1", voor elk streepje dezelfde) en het
    label "Onderdeel –": in het rapport heet het naar zijn plaats (`bronmodel.bepaling_label`)."""
    from app.werkgebied_export import _plek, _vindplaats

    ouder = "urn:bwb:BWBR0024096:id:BWBR0024096%2FCirculaire.divisie25%2FCirculaire.divisie25.3a%2FCirculaire.divisie25.3a.1"
    nodes = {f"{ouder}%2FTekst%2FOnderdeel._{n}": {"label": "Onderdeel –", "vindplaats": "Artikel 25.3a.1"} for n in (1, 2)}
    assert [_vindplaats(i, nodes) for i in nodes] == ["Artikel 25.3a.1, 1e streepje", "Artikel 25.3a.1, 2e streepje"]
    assert _plek(f"{ouder}%2FTekst%2FOnderdeel._2", {}, "Onderdeel –").label == "Artikel 25.3a.1, 2e streepje"
    assert _plek(ouder, {}, "Voorwaarden standaardbetalingsregeling").label == "Voorwaarden standaardbetalingsregeling"


async def test_de_maat_per_bepaling_en_een_besloten_gat(client, graaf, monkeypatch):
    """Skill relaties.md §De maat per bepaling en §Een gat afhandelen: `/sluitendheid` telt de gaten en losse
    markeringen van lid 1; een open punt *gat in de annotatie* met die rol telt pas niet meer als de jurist besloot."""
    from app import annotatie_v2

    monkeypatch.setattr(annotatie_v2, "_resolve_bron", graaf.resolve)
    wg, ids = await _regel_met_relaties(client)
    s = (await client.get("/v1/annotatie/sluitendheid", params={"bron_iri": ONE})).json()
    alfa = ids[(VAR, "Alfa")]
    assert not s["sluitend"] and s["los"] == []
    assert (alfa, "waarvan zij een kenmerk is") in {(g["knoop"], g["rol"]) for g in s["gaten"]}
    assert s == {**(await client.get("/v1/annotatie/diagrammen", params={"bron_iri": ONE})).json()["sluitendheid"],
                 "bron_iri": s["bron_iri"]}
    url = f"/v1/werkgebieden/{wg['id']}/open-punten"
    p = (await client.post(url, json={"inhoud": {"soort": "gat_in_de_annotatie", "vraag": "Waarvan is Alfa een kenmerk?",
                                                 "hangt_aan": [{"soort": "markering", "id": alfa,
                                                                "rol": "waarvan zij een kenmerk is"}]}})).json()
    s = (await client.get("/v1/annotatie/sluitendheid", params={"bron_iri": ONE})).json()
    gat = next(g for g in s["gaten"] if g["knoop"] == alfa)
    assert gat["open_punt"]["id"] == p["id"] and gat["open_punt"]["status"] == "open"     # open: telt nog
    r = await client.post(f"{url}/{p['id']}/besluit", json={"verwachte_revisie": p["revisie"],
                                                           "motivering": "De wet noemt het object niet."})
    assert r.status_code == 200, r.text
    s = (await client.get("/v1/annotatie/sluitendheid", params={"bron_iri": ONE})).json()
    assert alfa not in {g["knoop"] for g in s["gaten"]} and alfa in {g["knoop"] for g in s["besloten"]}


async def test_een_uitvoer_zonder_formulering_sluit_met_een_afgeleid_begrip(client, graaf, monkeypatch):
    """Skill relaties.md §Een gat afhandelen, punt 3 (M01 §2.2.2): heeft de uitkomst van een regel geen eigen formulering,
    dan legt een begrip met de rol `afgeleid` op de regel haar vast; het gat *uitvoer* telt dan niet meer."""
    from app import annotatie_v2

    monkeypatch.setattr(annotatie_v2, "_resolve_bron", graaf.resolve)
    wg, ids = await _regel_met_relaties(client, compleet=False)
    regel = ids[(AR, "😀 Alfa Alfa")]
    s = (await client.get("/v1/annotatie/sluitendheid", params={"bron_iri": ONE})).json()
    assert (regel, "uitvoer") in {(g["knoop"], g["rol"]) for g in s["gaten"]}
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen",
                          json={"inhoud": {"naam": "Vervaldag"}, "element_ids": [regel], "rol": "afgeleid"})
    assert r.status_code == 201, r.text
    s = (await client.get("/v1/annotatie/sluitendheid", params={"bron_iri": ONE})).json()
    assert (regel, "uitvoer") not in {(g["knoop"], g["rol"]) for g in s["gaten"]}
    besloten = next(g for g in s["besloten"] if g["knoop"] == regel)
    assert besloten["afgeleid_begrip"]["naam"] == "Vervaldag" and besloten["open_punt"] is None
