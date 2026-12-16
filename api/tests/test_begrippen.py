"""Begrippen (spoor D, levering 2): koppelingen met bewijsstand, de poort, actualiteit, de primaire
duiding, revisies en de export."""
from __future__ import annotations

import csv
import io
import re

import pytest
from sqlalchemy import delete

from app import annotatie_v2_store as store, db
from app.annotatie_v2_contracts import Beslissing
from gedeelde_bron import ART, ONE, TWO, element, request, snapshot
from gedeelde_bron import ART2, _bron, _nieuw, client, database, graaf, snapshot2  # noqa: F401

DEFINITIE = {"definitie": "Degene die de belasting verschuldigd is.",
             "context": "Invordering van rijksbelastingen.",
             # Zonder voorbeeld is een begrip niet te accorderen (besluit gebruiker 15 dec 2026).
             "voorbeelden": [{"tekst": "Jan is belastingschuldige voor zijn aanslag 2026.", "oordeel": "wel"}]}


async def _annoteer() -> dict[str, str]:
    """Drie elementen in twee regelingen: lid 1 en lid 2 van artikel 9, en artikel 2 van de AWR."""
    snap = snapshot()
    uit = await store.batch(request(snap, [element(snap, ONE), element(snap, TWO, 0, 4)]), snap, "lex")
    snap2 = snapshot2()
    uit2 = await store.batch(request(snap2, [element(snap2, ART2, 0, 4)], batch_id="awr"), snap2, "lex")
    per_bron = {e["eigenaar_iri"]: e["id"] for e in uit["elementen"] + uit2["elementen"]}
    return {"lid1": per_bron[ONE], "lid2": per_bron[TWO], "awr": per_bron[ART2]}


async def _beslis(eid: str, soort: str, snap: dict, **extra):
    view = await store.weergave(snap)
    revs = {l["bron_iri"]: l["revisie"] for l in view["lagen"]}
    await store.beslis(eid, Beslissing(type=soort, snapshot_id=snap["snapshot_id"], verwachte_revisies=revs, **extra),
                       snap, "jurist-a")


async def _keur_alles_goed(ids: dict[str, str]):
    snap = snapshot()
    for eid in (ids["lid1"], ids["lid2"]):
        await _beslis(eid, "approve", snap)
    await _beslis(ids["awr"], "approve", snapshot2())


async def _werkgebied(client) -> dict:
    wg = await _nieuw(client)
    wg = (await _bron(client, wg, bron_iri=ART))["werkgebied"]
    return (await _bron(client, wg, bron_iri=ART2))["werkgebied"]


async def _begrip(client, wg, element_ids=(), rol="duiding", naam="Belastingschuldige") -> dict:
    """Een begrip in `wg`. Een begrip rust altijd op een annotatie (422 `geen_passage`); zonder `element_ids` krijgt het
    daarom de AWR-passage als context, die geen primaire duiding bezet en de poort niets geeft."""
    if not element_ids:
        element_ids, rol = [(await _annoteer())["awr"]], "context"
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen",
                          json={"inhoud": {"naam": naam}, "element_ids": list(element_ids), "rol": rol})
    if r.status_code == 422 and "element_buiten_werkgebied" in r.text:
        await _bron(client, (await client.get(f"/v1/werkgebieden/{wg['id']}")).json(), bron_iri=ART2)
        r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen",
                              json={"inhoud": {"naam": naam}, "element_ids": list(element_ids), "rol": rol})
    assert r.status_code == 201, r.text
    return r.json()


def _url(wg, b, *rest) -> str:
    return "/".join([f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}", *rest])


# --- de acceptatie --------------------------------------------------------------------------------

async def test_uit_meerdere_annotaties_een_begrip_en_elke_passage_terug(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"], ids["awr"]])
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["lid2"]], "rol": "definitie"})
    assert r.status_code == 200, r.text
    b = (await client.get(_url(wg, b))).json()
    assert {k["element_id"]: k["rol"] for k in b["koppelingen"]} == {
        ids["lid1"]: "duiding", ids["awr"]: "duiding", ids["lid2"]: "definitie"}
    assert {k["actualiteit"] for k in b["koppelingen"]} == {"actueel"}
    awr = next(k for k in b["koppelingen"] if k["element_id"] == ids["awr"])
    assert awr["bewijs"]["tekst"] == "Deze" and awr["bewijs"]["vindplaats"] == "Artikel 2"
    lid1 = next(k for k in b["koppelingen"] if k["element_id"] == ids["lid1"])
    assert lid1["bewijs"]["vindplaats"] == "Artikel 9 · Lid 1"

    # Nog niet te accorderen, en de poort zegt waarom.
    assert b["accorderen"]["mag"] is False
    redenen = " ".join(b["accorderen"]["redenen"])
    for stuk in ("geen definitie", "toelichting", "3 dragende koppelingen",
                 "3 dragende annotaties zijn nog niet door een jurist"):
        assert stuk in redenen, redenen
    assert (await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})).status_code == 409

    # Invullen, de annotaties beoordelen, de koppelingen beoordelen – dan mag het.
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                               "inhoud": {"naam": "Belastingschuldige", **DEFINITIE}})).json()
    await _keur_alles_goed(ids)
    for k in b["koppelingen"]:
        b = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                                json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    assert b["accorderen"] == {"mag": True, "redenen": []}
    r = await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    b = r.json()
    assert (b["status"], b["geaccordeerd_door"], b["geaccordeerd_revisie"]) == ("geaccordeerd", "jurist-a", b["revisie"])

    # De export draagt elke passage met haar vindplaats.
    data = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/export")).json()
    assert data["kader_iri"] == f"urn:wa:kader:{wg['id']}"
    [exp] = data["begrippen"]
    assert exp["iri"] == f"urn:wa:begrip:{b['id']}" and len(exp["koppelingen"]) == 3
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/export", params={"formaat": "csv"})
    assert re.fullmatch(r'attachment; filename="begrippen-\d{8}-\d{6}\.csv"', r.headers["content-disposition"])
    rijen = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(rijen) == 3
    assert {(x["vindplaats"], x["bron_iri"]) for x in rijen} == {
        ("Artikel 9 · Lid 1", ONE), ("Artikel 9 · Lid 2", TWO), ("Artikel 2", ART2)}
    assert {x["status"] for x in rijen} == {"geaccordeerd"}


# --- actualiteit ----------------------------------------------------------------------------------

async def test_een_veranderde_passage_blijft_staan_met_haar_bewijs(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"], ids["awr"]])

    snap = snapshot()
    await _beslis(ids["lid1"], "edit", snap, wijziging={"klasse": "Rechtsobject"})
    await _beslis(ids["awr"], "reject", snapshot2())
    b = (await client.get(_url(wg, b))).json()
    per = {k["element_id"]: k for k in b["koppelingen"]}
    assert per[ids["lid1"]]["actualiteit"] == "gewijzigd"
    assert per[ids["lid1"]]["bewijs"]["klasse"] == "Rechtssubject"        # de bewaarde stand
    assert per[ids["awr"]]["actualiteit"] == "verworpen"

    # Een hard verwijderd element: de koppeling cascadeert niet, ze is verdwenen.
    async with db.get_engine().begin() as conn:
        await conn.execute(delete(db.annotatie_v2_elementen).where(db.annotatie_v2_elementen.c.id == ids["awr"]))
    b = (await client.get(_url(wg, b))).json()
    awr = next(k for k in b["koppelingen"] if k["element_id"] == ids["awr"])
    assert (awr["actualiteit"], awr["bewijs"]["tekst"]) == ("verdwenen", "Deze")
    assert any("gewijzigd, verworpen of verdwenen" in x for x in b["accorderen"]["redenen"])


async def test_een_wijziging_noemt_alleen_wat_verandert_en_een_nieuw_begrip_kent_vorm(client):
    """Termijnen e2e (20 nov 2026): een PATCH vroeg de hele inhoud (naam verplicht), en POST negeerde `vorm=stand`."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen?vorm=stand",
                          json={"inhoud": {"naam": "termijn", "uitleg": "Een deel van de aanslag."},
                                "element_ids": [ids["lid1"]], "rol": "duiding"})
    assert r.status_code == 201 and r.json()["vorm"] == "stand", r.text
    b = r.json()
    r = await client.patch(_url(wg, b) + "?vorm=stand", json={"verwachte_revisie": b["revisie"],
                                                              "inhoud": {"definitie": "Een deelbetaling."}})
    assert r.status_code == 200, r.text
    inhoud = r.json()["inhoud"]
    assert (inhoud["naam"], inhoud["uitleg"], inhoud["definitie"]) == ("termijn", "Een deel van de aanslag.",
                                                                        "Een deelbetaling")  # zonder slotpunt
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": r.json()["revisie"], "inhoud": {"naam": " "}})
    assert r.status_code == 422


async def test_de_lijst_kent_een_korte_vorm_en_filters(client):
    """Termijnen e2e (20 nov 2026): de lijst was ~230k tekens en niet te filteren; GET begrip ~40 kB zonder vorm."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    a = await _begrip(client, wg, [ids["lid1"]], naam="termijn")
    b = await _begrip(client, wg, naam="vervaldag")
    pad = f"/v1/werkgebieden/{wg['id']}/begrippen"
    kort = (await client.get(pad, params={"vorm": "kort"})).json()
    assert kort["vorm"] == "kort" and "primair" not in kort and {x["naam"] for x in kort["begrippen"]} == {"termijn", "vervaldag"}
    assert "element_ids" not in kort["begrippen"][0]
    assert [x["id"] for x in (await client.get(pad, params={"term": "VERVAL"})).json()["begrippen"]] == [b["id"]]
    assert [x["id"] for x in (await client.get(pad, params={"id": a["id"]})).json()["begrippen"]] == [a["id"]]
    assert (await client.get(f"{pad}/{a['id']}", params={"vorm": "kort"})).json()["id"] == a["id"]
    assert "koppelingen" not in (await client.get(f"{pad}/{a['id']}", params={"vorm": "kort"})).json()


async def test_een_motivatie_aanvullen_houdt_de_vorige(client):
    """Een koppeling-PATCH verving de motivatie van de vorige beoordelaar (Termijnen e2e, 20 nov 2026)."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    [k] = (await client.get(_url(wg, b))).json()["koppelingen"]
    b = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                            json={"verwachte_revisie": b["revisie"], "motivatie": "Eerste."})).json()
    b = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                            json={"verwachte_revisie": b["revisie"], "motivatie": "Tweede.", "motivatie_aanvullen": True})).json()
    [k] = (await client.get(_url(wg, b))).json()["koppelingen"]
    assert k["motivatie"].startswith("Eerste.") and k["motivatie"].endswith("Tweede.")


async def test_een_akkoord_op_de_annotatie_is_geen_wijziging(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    await _beslis(ids["lid1"], "approve", snapshot())
    k = (await client.get(_url(wg, b))).json()["koppelingen"][0]
    assert (k["actualiteit"], k["annotatie_beoordeeld"]) == ("actueel", True)


# --- primaire duiding, idempotentie, scope ----------------------------------------------------------

async def test_open_contextkoppelingen_zijn_een_signaal_en_geen_poort(client):
    """Termijnen e2e (20 nov 2026): een begrip werd geaccordeerd met drie open contextkoppelingen, zonder signaal."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    b = (await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                             "element_ids": [ids["awr"]], "rol": "context"})).json()
    kaart = (await client.get(_url(wg, b))).json()
    assert any("contextkoppeling is nog niet beoordeeld" in a for a in kaart["aandachtspunten"])
    assert not any("context" in r for r in kaart["accorderen"]["redenen"])


async def test_een_koppeling_afwijzen_laat_een_geaccordeerd_begrip_geaccordeerd(client):
    """Besluit gebruiker 20 nov 2026, "Ja, blijft geaccordeerd": een afwijzing verandert de definitie niet. Valt de laatste
    aanduidende passage weg, dan zegt een aandachtspunt dat het begrip geen grondslag meer heeft."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                               "inhoud": {"naam": "Belastingschuldige", **DEFINITIE}})).json()
    await _keur_alles_goed(ids)
    for k in b["koppelingen"]:
        b = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                                json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    b = (await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})).json()
    assert b["status"] == "geaccordeerd"
    [k] = [x for x in b["koppelingen"] if x["rol"] == "duiding"]
    b = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                            json={"verwachte_revisie": b["revisie"], "beoordeling": "afgewezen", "motivatie": "Te ruim."})).json()
    kaart = (await client.get(_url(wg, b))).json()
    assert kaart["status"] == "geaccordeerd"
    assert any(a.startswith("Geen grondslag meer") for a in kaart["aandachtspunten"])
    # Een andere rol is een inhoudelijke wijziging: dan wel een concept.
    b = (await client.patch(_url(wg, kaart, "koppelingen", k["id"]),
                            json={"verwachte_revisie": kaart["revisie"], "rol": "context"})).json()
    assert (await client.get(_url(wg, b))).json()["status"] == "concept"


async def test_een_afgewezen_duiding_houdt_het_element_niet_vast(client):
    """Termijnen e2e (20 nov 2026): een afgewezen duiding gaf bij een nieuwe duiding nog 409 `al_primair`."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    a = await _begrip(client, wg, [ids["lid1"]], naam="A")
    [k] = a["koppelingen"]
    r = await client.patch(_url(wg, a, "koppelingen", k["id"]),
                           json={"verwachte_revisie": a["revisie"], "beoordeling": "afgewezen"})
    assert r.status_code == 200, r.text
    b = await _begrip(client, wg, naam="B")
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["lid1"]], "rol": "duiding"})
    assert r.status_code == 200, r.text
    primair = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["primair"]
    assert primair[ids["lid1"]]["begrip_id"] == b["id"]


async def test_een_begrip_met_een_uniek_voorvoegsel_van_zijn_id(client):
    """Termijnen e2e (20 nov 2026): `begrip_lezen` weigerde een kort id; dezelfde regel als bij elementen."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    pad = f"/v1/werkgebieden/{wg['id']}/begrippen"
    assert (await client.get(f"{pad}/{b['id'][:8]}")).json()["id"] == b["id"]
    assert (await client.get(f"{pad}/{b['id'][:8]}/revisies")).status_code == 200
    assert (await client.get(f"{pad}/{b['id'][:3]}")).status_code == 404
    assert (await client.get(f"{pad}/ffffffff")).status_code == 404


async def test_een_element_duidt_hooguit_een_begrip_aan(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    a = await _begrip(client, wg, [ids["lid1"]], naam="A")
    b = await _begrip(client, wg, naam="B")
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["lid1"]], "rol": "duiding"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "al_primair"
    assert r.json()["detail"]["begrip_naam"] == "A"
    # Als definitie mag het wel.
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["lid1"]], "rol": "definitie"})
    assert r.status_code == 200
    b = r.json()
    # En die definitie-koppeling ombuigen naar duiding mag niet zolang A haar draagt.
    k = next(x for x in b["koppelingen"] if x["element_id"] == ids["lid1"])
    r = await client.patch(_url(wg, b, "koppelingen", k["id"]), json={"verwachte_revisie": b["revisie"], "rol": "duiding"})
    assert r.status_code == 409
    # A weg: de duiding is vrij.
    assert (await client.delete(_url(wg, a), params={"verwachte_revisie": a["revisie"]})).status_code == 200
    r = await client.patch(_url(wg, b, "koppelingen", k["id"]), json={"verwachte_revisie": b["revisie"], "rol": "duiding"})
    assert r.status_code == 200, r.text
    lijst = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()
    assert [x["inhoud"]["naam"] for x in lijst["begrippen"]] == ["B"]
    assert lijst["primair"] == {ids["lid1"]: {"begrip_id": b["id"], "naam": "B"}}


async def test_twee_keer_koppelen_is_idempotent(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["lid1"]]})
    assert r.status_code == 200 and r.json()["revisie"] == b["revisie"]
    assert len(r.json()["koppelingen"]) == 1


async def test_een_element_buiten_het_werkgebied_wordt_geweigerd(client):
    ids = await _annoteer()
    wg = await _nieuw(client)
    wg = (await _bron(client, wg, bron_iri=ONE, bereik="node"))["werkgebied"]
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen",
                          json={"inhoud": {"naam": "X"}, "element_ids": [ids["lid1"], ids["awr"]]})
    assert r.status_code == 422
    assert r.json()["detail"]["element_ids"] == [ids["awr"]]
    # En er is niets aangemaakt.
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["begrippen"] == []


# --- revisies, status, gearchiveerd ---------------------------------------------------------------

async def test_revisies_bewaren_de_oude_inhoud_en_412_bij_een_oude_stand(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    b2 = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                                "inhoud": {"naam": "Belastingschuldige", "definitie": "Eerste"}})).json()
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {"naam": "Ander"}})
    assert r.status_code == 412 and r.json()["detail"]["revisie"] == b2["revisie"]
    # Opslaan zonder wijziging is geen revisie.
    zelfde = (await client.patch(_url(wg, b2), json={"verwachte_revisie": b2["revisie"],
                                                     "inhoud": b2["inhoud"]})).json()
    assert zelfde["revisie"] == b2["revisie"]
    revs = (await client.get(_url(wg, b, "revisies"))).json()["revisies"]
    assert [(x["revisie"], x["actie"]) for x in revs] == [(2, "begrip-gewijzigd"), (1, "begrip-aangemaakt")]
    assert revs[0]["detail"]["velden"] == ["definitie"]
    assert (revs[1]["inhoud"]["definitie"], revs[0]["inhoud"]["definitie"]) == ("", "Eerste")
    # Eén tijdlijn: de audit van het werkgebied draagt de begripregels ook.
    audit = (await client.get(f"/v1/werkgebieden/{wg['id']}/audit")).json()["audit"]
    assert [a["actie"] for a in audit[:2]] == ["begrip-gewijzigd", "begrip-aangemaakt"]


async def test_een_wijziging_na_accorderen_maakt_het_weer_een_concept(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                               "inhoud": {"naam": "Belastingschuldige", **DEFINITIE}})).json()
    await _beslis(ids["lid1"], "approve", snapshot())
    b = (await client.patch(_url(wg, b, "koppelingen", b["koppelingen"][0]["id"]),
                            json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    b = (await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})).json()
    assert b["status"] == "geaccordeerd"
    r = await client.post(_url(wg, b, "heropenen"), json={"verwachte_revisie": b["revisie"]})
    assert r.json()["status"] == "concept"
    b = (await client.post(_url(wg, r.json(), "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": r.json()["revisie"]})).json()
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                               "inhoud": {**b["inhoud"], "uitleg": "Aanvulling"}})).json()
    assert b["status"] == "concept"


async def test_een_gearchiveerd_werkgebied_heeft_geen_begrippen_meer(client):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg)
    await client.delete(f"/v1/werkgebieden/{wg['id']}", params={"verwachte_revisie": wg["revisie"]})
    assert (await client.get(_url(wg, b))).status_code == 404
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {"naam": "Y"}})
    assert r.status_code == 404


@pytest.mark.parametrize("inhoud", [{"naam": " "},
                                    {"naam": "X", "voorbeelden": [{"tekst": "a", "oordeel": "misschien"}]}])
async def test_ongeldige_inhoud_geeft_422(client, inhoud):
    wg = await _werkgebied(client)
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen", json={"inhoud": inhoud})
    assert r.status_code == 422


# --- review 15 okt: randgevallen ------------------------------------------------------------------

async def test_een_rol_ombuigen_naar_een_rol_die_er_al_is_geeft_409(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    b = (await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                             "element_ids": [ids["lid1"]], "rol": "definitie"})).json()
    definitie = next(k for k in b["koppelingen"] if k["rol"] == "definitie")
    r = await client.patch(_url(wg, b, "koppelingen", definitie["id"]),
                           json={"verwachte_revisie": b["revisie"], "rol": "duiding"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "al_gekoppeld"
    assert len((await client.get(_url(wg, b))).json()["koppelingen"]) == 2


async def test_een_koppeling_opslaan_zonder_wijziging_is_geen_revisie(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    k = b["koppelingen"][0]
    r = await client.patch(_url(wg, b, "koppelingen", k["id"]),
                           json={"verwachte_revisie": b["revisie"], "rol": "duiding", "motivatie": ""})
    assert r.status_code == 200 and r.json()["revisie"] == b["revisie"]


async def test_een_revisieconflict_draagt_een_leesbare_melding(client):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg)
    await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {"naam": "Y"}})
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {"naam": "Z"}})
    assert r.status_code == 412 and "Iemand anders" in r.json()["detail"]["melding"]
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}", json={"verwachte_revisie": 1, "naam": "Q"})
    assert r.status_code == 412 and "Iemand anders" in r.json()["detail"]["melding"]


async def test_het_model_is_slank_en_de_herkomst_rekent_de_api(client):
    """Spoor I1: JAS-duiding, begripstype, onderbouwing e.d. vallen weg; de herkomst kiest niemand."""
    wg = await _werkgebied(client)
    awr = (await _annoteer())["awr"]
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen", json={"element_ids": [awr], "rol": "context", "inhoud": {
        "naam": "X", "jas_klasse": "Variabele en variabelewaarde", "begripstype": "actor", "onderbouwing": "o",
        "open_vragen": ["v?"], "eigenschappen": {"a": "b"}, "geldigheid": "g",
        "definitie": "Iets.", "definitie_herkomst": "letterlijk",
        "voorbeelden": [{"tekst": "a", "oordeel": "wel", "toelichting": "t"}]}})
    assert r.status_code == 201, r.text
    b = r.json()
    for weg in ("jas_klasse", "begripstype", "onderbouwing", "open_vragen", "eigenschappen", "geldigheid"):
        assert weg not in b["inhoud"]
    # De toelichting bij een voorbeeld is terug (B5, besluit 25 nov 2026).
    assert b["inhoud"]["voorbeelden"] == [{"tekst": "a", "oordeel": "wel", "toelichting": "t"}]
    # Een eigen definitie is geformuleerd, wat de client ook meestuurt.
    assert (b["inhoud"]["definitie_herkomst"], b["inhoud"]["definitie_door"]) == ("geformuleerd", "analist")
    # Zonder definitie geen herkomst. Een wijziging noemt wat verandert: de definitie leeg maken is `definitie: ""`.
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                              "inhoud": {"naam": "X", "definitie": "", "definitie_herkomst": "letterlijk"}})
    assert r.json()["inhoud"]["definitie_herkomst"] is None


def test_de_vindplaatsregel_is_geen_toelichting():
    """S6: de gegenereerde zin zegt waar de term staat, niet wat hij afbakent."""
    from app.begrip_store import eigen_toelichting

    assert not eigen_toelichting("")
    assert not eigen_toelichting("Komt voor in Artikel 9 · Lid 1; Artikel 79.5a.")
    assert not eigen_toelichting("Komt voor in Lid 1. Wettelijke definitie in Lid 3.")
    assert eigen_toelichting("Geldt alleen voor de rijksbelastingen.")
    assert eigen_toelichting("Komt voor in Lid 1. Geldt alleen voor de rijksbelastingen.")


def test_een_definitie_die_woord_voor_woord_in_een_passage_staat_is_letterlijk():
    """Bevinding Termijnen (19 nov 2026): een wetsdefinitie die de analist overnam, kreeg herkomst `geformuleerd`."""
    from app.begrip_store import herkomst_van, met_afgeleid
    passage = "Een voorlopige aanslag tot een negatief bedrag die voor of in de loop van het tijdvak wordt vastgesteld"
    assert herkomst_van("een voorlopige aanslag tot een  negatief bedrag.", [passage]) == "letterlijk"
    assert herkomst_van("een voorlopige aanslag", [passage]) == "geformuleerd"            # te kort om iets te zeggen
    assert herkomst_van("een voorlopige aanslag met een negatief bedrag", [passage]) == "geformuleerd"
    assert met_afgeleid(None, {"definitie": passage}, [passage])["definitie_herkomst"] == "letterlijk"
    oud = {"definitie": passage, "definitie_herkomst": "letterlijk", "definitie_door": "lex"}
    assert met_afgeleid(oud, {"definitie": passage}, [])["definitie_door"] == "lex"          # ongewijzigd: blijft


async def test_koppelen_met_akkoord_houdt_een_geaccordeerd_begrip_geaccordeerd(client):
    """Bevinding Termijnen: koppelen, beoordelen en opnieuw accorderen waren drie aanroepen. Met `akkoord` is het er één;
    zonder blijft het zoals het was (een concept met een open passage)."""
    ids = await _annoteer()
    await _keur_alles_goed(ids)
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {"naam": "Belastingschuldige", **DEFINITIE}})).json()
    b = (await client.patch(_url(wg, b, "koppelingen", b["koppelingen"][0]["id"]),
                            json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    b = (await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})).json()
    assert b["status"] == "geaccordeerd"
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"], "element_ids": [ids["lid2"]],
                                                            "akkoord": True})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "geaccordeerd"
    assert {k["beoordeling"] for k in r.json()["koppelingen"]} == {"akkoord"}
    zonder = await client.post(_url(wg, r.json(), "koppelingen"), json={"verwachte_revisie": r.json()["revisie"],
                                                                         "element_ids": [ids["awr"]], "rol": "context"})
    assert zonder.json()["status"] == "concept"


async def test_koppelen_met_akkoord_beoordeelt_ook_een_koppeling_die_er_al_is(client):
    """Hertest #2197 op acceptatie: POST koppelingen met `akkoord` op een bestaande koppeling gaf 200 en liet haar open.
    Nu beoordeelt hij haar (idempotent, zoals de bulkroute); nog eens is geen revisie. Een afgewezen koppeling zet hij
    niet stil om: 409 `afgewezen`, met PATCH als de weg."""
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    assert b["koppelingen"][0]["beoordeling"] == "open"
    r = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": b["revisie"],
                                                            "element_ids": [ids["lid1"]], "akkoord": True})
    assert r.status_code == 200, r.text
    assert [k["beoordeling"] for k in r.json()["koppelingen"]] == ["akkoord"]
    assert r.json()["revisie"] == b["revisie"] + 1
    nog = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": r.json()["revisie"],
                                                              "element_ids": [ids["lid1"]], "akkoord": True})
    assert nog.status_code == 200 and nog.json()["revisie"] == r.json()["revisie"]

    k = r.json()["koppelingen"][0]
    weg = (await client.patch(_url(wg, b, "koppelingen", k["id"]),
                              json={"verwachte_revisie": r.json()["revisie"], "beoordeling": "afgewezen"})).json()
    fout = await client.post(_url(wg, b, "koppelingen"), json={"verwachte_revisie": weg["revisie"],
                                                               "element_ids": [ids["lid1"]], "akkoord": True})
    assert fout.status_code == 409 and fout.json()["detail"]["fout"] == "afgewezen"
    assert "PATCH" in fout.json()["detail"]["melding"]
    assert fout.json()["detail"]["koppelingen"] == [k["id"]]


async def test_wijzigen_met_akkoord_houdt_een_geaccordeerd_begrip_geaccordeerd(client):
    """Bevinding Termijnen: uitleg en voorbeelden toevoegen aan een geaccordeerd begrip waren twee aanroepen (wijzigen,
    opnieuw accorderen), met de hele inhoud tweemaal terug. Met `akkoord` is het er één, en `vorm=kort` antwoordt kort."""
    ids = await _annoteer()
    await _keur_alles_goed(ids)
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"]])
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": {"naam": "Belastingschuldige", **DEFINITIE}})).json()
    b = (await client.patch(_url(wg, b, "koppelingen", b["koppelingen"][0]["id"]),
                            json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    b = (await client.post(_url(wg, b, "accorderen"), json={"reden": "Getoetst", "verwachte_revisie": b["revisie"]})).json()
    inhoud = {"naam": "Belastingschuldige", **DEFINITIE, "uitleg": "Wie de aanslag op zijn naam heeft, betaalt.",
              "voorbeelden": [{"tekst": "Energie BV", "oordeel": "wel"}]}
    r = await client.patch(_url(wg, b) + "?vorm=kort", json={"verwachte_revisie": b["revisie"], "inhoud": inhoud,
                                                              "akkoord": True, "reden": "Uitleg toegevoegd."})
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"id", "status", "revisie", "geaccordeerd_revisie", "accorderen", "stand"}
    assert r.json()["status"] == "geaccordeerd" and r.json()["revisie"] == b["revisie"] + 2
    zonder = await client.patch(_url(wg, r.json()) + "?vorm=kort",
                                json={"verwachte_revisie": r.json()["revisie"], "inhoud": {**inhoud, "uitleg": "Anders."}})
    assert zonder.json()["status"] == "concept"


# --- geen begrip zonder annotatie (harde regel, 19 nov 2026) --------------------------------------

async def test_een_begrip_zonder_passage_bestaat_niet(client):
    wg = await _werkgebied(client)
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen", json={"inhoud": {"naam": "Termijnregime"}})
    assert r.status_code == 422
    assert r.json()["detail"]["fout"] == "geen_passage" and "minstens één" in r.json()["detail"]["melding"]
    assert (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["begrippen"] == []


async def test_de_laatste_passage_gaat_er_niet_af(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [ids["lid1"], ids["lid2"]])
    eerste, tweede = b["koppelingen"]
    r = await client.delete(_url(wg, b, "koppelingen", eerste["id"]), params={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text
    b = (await client.get(_url(wg, b))).json()
    r = await client.delete(_url(wg, b, "koppelingen", tweede["id"]), params={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "laatste_passage"
    na = (await client.get(_url(wg, b))).json()
    assert [k["id"] for k in na["koppelingen"]] == [tweede["id"]] and na["revisie"] == b["revisie"]
    # Wie het begrip niet meer nodig heeft, verwijdert het.
    r = await client.delete(_url(wg, b), params={"verwachte_revisie": b["revisie"]})
    assert r.status_code == 200, r.text


async def _afleidingsregel() -> str:
    """Een element van de klasse Afleidingsregel in lid 1 van artikel 9."""
    snap = snapshot()
    regel = {**element(snap, ONE), "klasse": "Afleidingsregel"}
    uit = await store.batch(request(snap, [regel], batch_id="regel"), snap, "lex")
    return uit["elementen"][0]["id"]


async def test_een_tussenresultaat_rust_op_de_afleidingsregel_die_het_afleidt(client):
    """De methode geeft een tussenresultaat zonder eigen formulering een begrip (M01 §2.2.2, h.6). De grondslag is de
    markering van de afleidingsregel: rol `afgeleid`, die dragend is en voor de poort als aanduidend telt."""
    regel = await _afleidingsregel()
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, [regel], rol="afgeleid", naam="Termijnregime")
    assert [k["rol"] for k in b["koppelingen"]] == ["afgeleid"]
    b = (await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"],
                                               "inhoud": {"naam": "Termijnregime", **DEFINITIE}})).json()
    await _beslis(regel, "approve", snapshot())
    b = (await client.patch(_url(wg, b, "koppelingen", b["koppelingen"][0]["id"]),
                            json={"verwachte_revisie": b["revisie"], "beoordeling": "akkoord"})).json()
    assert b["accorderen"] == {"mag": True, "redenen": []}
    # Dezelfde afleidingsregel kan daarnaast het regelbegrip ("bepalen …") aanduiden: een andere rol, geen botsing.
    await _begrip(client, wg, [regel], rol="duiding", naam="bepalen termijnregime")


async def test_afgeleid_alleen_op_een_afleidingsregel(client):
    ids = await _annoteer()
    wg = await _werkgebied(client)
    r = await client.post(f"/v1/werkgebieden/{wg['id']}/begrippen",
                          json={"inhoud": {"naam": "Termijnregime"}, "element_ids": [ids["lid1"]], "rol": "afgeleid"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "geen_afleidingsregel"
    # Ook een rol ombuigen naar `afgeleid` toetst de klasse.
    b = await _begrip(client, wg, [ids["lid1"]])
    r = await client.patch(_url(wg, b, "koppelingen", b["koppelingen"][0]["id"]),
                           json={"verwachte_revisie": b["revisie"], "rol": "afgeleid"})
    assert r.status_code == 422 and r.json()["detail"]["fout"] == "geen_afleidingsregel"


# --- de export is een download, nooit een pagina (SonarQube S5131) ---------------------------------

@pytest.mark.parametrize("formaat", ["json", "csv", "ttl"])
async def test_export_met_html_in_de_inhoud_is_een_inerte_download(client, formaat):
    """De export geeft de inhoud letterlijk terug – een naam met `<script>` hoort er ongewijzigd in. Dat mag alleen
    omdat de browser het antwoord nooit als HTML leest: een bijlage met een eigen MIME-type, zonder sniffen, en met
    een CSP die elk script blokkeert als iemand de url toch rechtstreeks opent."""
    wg = await _werkgebied(client)
    await _begrip(client, wg, naam='<script>alert("x")</script>')
    r = await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen/export",
                         params={"formaat": formaat, "inclusief": "alle"})
    assert r.status_code == 200, r.text
    assert "text/html" not in r.headers["content-type"]
    assert r.headers["content-disposition"].startswith("attachment;")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == "default-src 'none'; sandbox"


# --- een definitie zonder slotpunt (skill references/begrippen.md; verzoek gebruiker 9 dec 2026) -----------------

def test_zonder_slotpunt_laat_een_beletselteken_staan():
    from app.begrip_store import zonder_slotpunt
    assert zonder_slotpunt("Degene die de belasting verschuldigd is. ") == "Degene die de belasting verschuldigd is"
    assert zonder_slotpunt("Het bedrag, enz...") == "Het bedrag, enz..."
    assert zonder_slotpunt("Geen punt") == "Geen punt"


async def test_de_api_haalt_de_slotpunt_weg_bij_het_opslaan(client):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg)
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": DEFINITIE})
    assert r.status_code == 200, r.text
    b = (await client.get(_url(wg, b))).json()
    assert b["inhoud"]["definitie"] == "Degene die de belasting verschuldigd is"
    assert not any("punt" in p for p in b.get("aandachtspunten", []))
    # Dezelfde definitie mét punt nog eens is geen wijziging.
    r = await client.patch(_url(wg, b), json={"verwachte_revisie": b["revisie"], "inhoud": DEFINITIE})
    assert r.status_code == 200 and r.json()["revisie"] == b["revisie"], r.text


async def test_de_start_haalt_de_slotpunt_weg_bij_bestaande_definities(client):
    from sqlalchemy import select, update
    wg = await _werkgebied(client)
    b = await _begrip(client, wg)
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrippen).where(db.begrippen.c.id == b["id"]).values(
            inhoud={**b["inhoud"], "definitie": "Iets met een punt."}))
        await db._definities_zonder_slotpunt(conn)
        await db._definities_zonder_slotpunt(conn)  # idempotent
        inhoud = (await conn.execute(select(db.begrippen.c.inhoud).where(db.begrippen.c.id == b["id"]))).scalar_one()
    assert inhoud["definitie"] == "Iets met een punt"


async def test_de_opschoning_slaat_een_database_zonder_begrippen_over():
    from sqlalchemy.ext.asyncio import create_async_engine
    leeg = create_async_engine("sqlite+aiosqlite://")
    async with leeg.begin() as conn:
        await db._definities_zonder_slotpunt(conn)  # geen tabel: niets te doen, geen fout
    await leeg.dispose()
