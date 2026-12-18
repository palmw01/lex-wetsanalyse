"""De afleidingsregels in de graph van hun werkgebied (ADR-018 §7, ADR-021): alle regels met hun status, de weg
regel → passage → markering → bronnode, de begrippen uit de termen, de voorwaarden in twee lagen, de voorbeelden met hun
oordeel, en de conformiteit."""
from __future__ import annotations

from rdflib import RDF, Graph, Literal, URIRef

from app import begrip_projectie as bp, db, regel_projectie as rp
from app.graaf_projectie_v2 import element_iri
from test_regels import _begrip, _inhoud, _maak, _opzet, _url, b_
from gedeelde_bron import ONE, client, database, graaf  # noqa: F401

WA, PROV, DCT = rp.WA, rp.PROV, rp.DCT


async def _invoer(wid: str) -> dict:
    async with db.get_engine().connect() as conn:
        return await bp.invoer(conn, wid)


async def _twee_regels(client):
    wg, ids, b = await _opzet(client)
    onder = await _maak(client, wg, _inhoud(b, uitleg="Gelijke termijnen.", tijd_begrip_id=b["in"]["id"]),
                        [ids["ar"], ids["rs"]])
    uit = await _begrip(client, wg, "uitbetaling", ids["ar"], rol="afgeleid")
    regel_b = await _begrip(client, wg, "bepalen uitbetaling", ids["ar"], rol="afgeleid")
    vw = {"termen": [b_(b["uit"]), {"soort": "woord", "woord": "ten_hoogste"}, {"soort": "waarde", "waarde": "49"}]}
    boven = await _maak(client, wg, {
        "soort": "beslisregel", "regelbegrip_id": regel_b["id"], "uitvoer_begrip_id": uit["id"],
        "gevallen": [{"voorwaarden": {"verband": "een_van", "delen": [
            {**vw, "niet": True}, {"verband": "alle", "voorwaarden": [vw]}]},
            "uitkomst": [{"soort": "waarde", "waarde": "in één keer"}]}]}, [ids["ar"]])
    return wg, ids, b, onder, boven


async def test_een_regel_is_in_de_graaf_te_volgen_tot_de_bronnode(client):
    wg, ids, b, onder, boven = await _twee_regels(client)
    inv = await _invoer(wg["id"])
    assert [r["id"] for r in inv["regels"]] == sorted([onder["id"], boven["id"]])
    g = bp.bouw_graaf(inv)
    r = rp.regel_iri(onder["id"])
    assert (r, RDF.type, WA.Afleidingsregel) in g and (r, WA.status, Literal("concept")) in g
    assert (r, WA.inKader, bp.kader_iri(wg["id"])) in g
    assert (r, WA.tijd, bp.begrip_iri(b["in"]["id"])) in g
    assert (r, WA.gebruiktBegrip, bp.begrip_iri(b["in"]["id"])) in g
    assert (r, WA.uitleg, Literal("Gelijke termijnen.", lang="nl")) in g
    # Regel → markering → bronnode, in één stap en via de passage.
    assert (r, WA.rustOp, element_iri(ids["ar"])) in g
    assert (r, PROV.wasDerivedFrom, URIRef(ONE)) in g
    dragers = list(g.objects(r, WA.drager))
    assert len(dragers) == 2 and not any(g.value(d, WA.rol) for d in dragers)
    assert all(g.value(d, WA.element) is not None and g.value(d, WA.elementHash) for d in dragers)
    # De voorwaarden van de bovenste regel: twee lagen, met de tekst uit de termen en het begrip erbij.
    groepen = list(g.subjects(RDF.type, WA.Voorwaardengroep))
    assert {str(g.value(x, WA.verband)) for x in groepen} == {"een_van", "alle"}
    bladen = list(g.subjects(RDF.type, WA.Voorwaarde))
    assert {str(g.value(v, WA.tekst)) for v in bladen} == {"termijnbedrag kleiner of gelijk aan 49"}
    assert any((v, WA.niet, Literal(True)) in g for v in bladen)
    assert all((v, WA.gebruiktBegrip, bp.begrip_iri(b["uit"]["id"])) in g for v in bladen)
    assert g.value(r, WA.regeltekst) is not None
    assert not any(str(s).startswith("urn:bwb:") for s in g.subjects())


async def test_alle_regels_met_hun_status_en_vervanging(client):
    wg, ids, b, onder, boven = await _twee_regels(client)
    r = await client.post(_url(wg, boven["id"], "afwijzen"),
                          json={"verwachte_revisie": boven["revisie"], "reden": "Dubbel", "opvolger_id": onder["id"]})
    assert r.status_code == 200, r.text
    g = bp.bouw_graaf(await _invoer(wg["id"]))
    assert (rp.regel_iri(boven["id"]), WA.status, Literal("vervangen")) in g
    assert (rp.regel_iri(boven["id"]), DCT.isReplacedBy, rp.regel_iri(onder["id"])) in g
    assert (rp.regel_iri(onder["id"]), DCT.replaces, rp.regel_iri(boven["id"])) in g


async def test_de_export_neemt_alleen_geaccordeerde_regels(client):
    wg, *_ = await _twee_regels(client)
    inv = await _invoer(wg["id"])
    assert "regels" not in bp.alleen_geaccordeerd(inv)
    assert not list(bp.bouw_graaf(bp.alleen_geaccordeerd(inv)).subjects(RDF.type, WA.Afleidingsregel))


async def test_een_werkgebied_zonder_regels_houdt_zijn_vorm(client):
    wg, *_ = await _opzet(client)
    assert "regels" not in await _invoer(wg["id"])


async def test_de_regels_zijn_conform(client):
    wg, ids, b, onder, boven = await _twee_regels(client)
    g = bp.bouw_graaf(await _invoer(wg["id"]))
    c = rp.conformiteit(g)
    if not c["beschikbaar"]:
        return
    assert all(v["conform"] for v in c["regels"].values()), c
    # Een passage zonder bron: een fout; een oordeel buiten open/ja/nee ook.
    d = next(g.objects(rp.regel_iri(onder["id"]), WA.drager))
    g.remove((d, WA.bron, None))
    assert rp.conformiteit(g)["regels"][str(rp.regel_iri(onder["id"]))]["conform"] is False


def test_de_rooktest_volgt_markering_bronnode_en_tekst():
    for stuk in ("wa:rustOp", "oa:hasTarget/oa:hasSource", "bwb:tekst", "bwb:jci", "bwb:bronUrl", "urn:jas:graph:"):
        assert stuk in rp.NIET_HERLEIDBAAR


async def test_de_graafcontrole_volgt_een_regel_tot_de_wettekst(client, monkeypatch):
    """Eind tot eind in de nep-graaf: zonder JAS-laag en bronnode is elke regel niet herleidbaar; met de markering in een
    laag en de bronnode met tekst en jci valt de regel uit die lijst."""
    from rdflib import Namespace
    from app.graafcontrole import controleer
    from graafdb_fake import installeer

    nep = installeer(monkeypatch)
    wg, ids, b, onder, boven = await _twee_regels(client)
    await bp.reconcile()
    uit = (await controleer(shacl=True))["begrippen"]
    assert uit["achterstand"] == [] and uit["afwijkingen"] == [] and uit["regels_niet_conform"] == 0
    assert {r["regel_id"] for r in uit["regels_niet_herleidbaar"]} == {onder["id"], boven["id"]}

    oa, bwb = Namespace("http://www.w3.org/ns/oa#"), Namespace("urn:bwb-ns:")
    jas = nep.ds.graph(URIRef("urn:jas:graph:v2:test"))
    bron = nep.ds.graph(URIRef("urn:bwb:graph:BWBR0004770"))
    for eid in (ids["ar"], ids["rs"], ids["var"]):
        doel = URIRef(f"urn:test:doel:{eid}")
        jas.add((element_iri(eid), oa.hasTarget, doel))
        jas.add((doel, oa.hasSource, URIRef(ONE)))
    bron.add((URIRef(ONE), bwb.tekst, Literal("😀 Alfa Alfa", lang="nl")))
    bron.add((URIRef(ONE), bwb.jci, Literal("jci1.3:c:BWBR0004770&artikel=9&lid=1")))
    assert (await controleer(shacl=False))["begrippen"]["regels_niet_herleidbaar"] == []


async def test_een_voorbeeld_staat_met_zijn_waarden_en_oordeel_in_de_graaf(client):
    wg, ids, b = await _opzet(client)
    vb = {"uitvoer": "100", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "12"}]}
    regel = await _maak(client, wg, {**_inhoud(b), "voorbeelden": [vb]}, [ids["ar"]])
    g = bp.bouw_graaf(await _invoer(wg["id"]))
    [v] = list(g.objects(rp.regel_iri(regel["id"]), WA.voorbeeld))
    assert (v, WA.inGeval, rp.geval_iri(regel["id"], 1)) in g and (v, WA.oordeel, Literal("open")) in g
    assert (v, WA.verwachteUitkomst, Literal("100", lang="nl")) in g
    [w] = list(g.objects(v, WA.waarde))
    assert (w, WA.waarde, Literal("12")) in g and (w, WA.begrip, bp.begrip_iri(b["in"]["id"])) in g


def test_bouw_zonder_database():
    regel = {"id": "r1", "status": "geaccordeerd", "revisie": 2, "herkomst": "jurist", "vervangen_door": "",
             "opvolger_van": "", "geaccordeerd_op": "2026-12-18T10:00:00+00:00", "geaccordeerd_revisie": 2,
             "regeltekst": {"tekst": "x", "gevallen": [{"label": "A", "tekst": "x"}]}, "namen": {},
             "inhoud": {"soort": "rekenregel", "regelbegrip_id": "b1", "uitvoer_begrip_id": "b2",
                        "gevallen": [{"label": "A", "uitkomst": [{"soort": "begrip", "begrip_id": "b3"}]}],
                        "voorbeelden": [{"geval": "A", "oordeel": "ja", "waarden": []}]},
             "dragers": [{"id": "d1", "beoordeling": "afgewezen", "element_id": "e1", "element_hash": "h",
                          "tekst": "", "bron": ["urn:bwb:BWBR0004770:artikel:9"]}]}
    g = Graph()
    rp.bouw(g, URIRef("urn:wa:kader:test"), [regel])
    r = rp.regel_iri("r1")
    assert g.value(r, WA.geaccordeerdRevisie) == Literal(2)
    assert (r, WA.rustOp, None) not in g
    assert (rp.geval_iri("r1", 1), WA.gebruiktBegrip, None) in g
    [v] = list(g.objects(r, WA.voorbeeld))
    assert (v, WA.inGeval, rp.geval_iri("r1", 1)) in g and (v, WA.oordeel, Literal("ja")) in g
