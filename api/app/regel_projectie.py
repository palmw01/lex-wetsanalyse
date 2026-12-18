"""Afleidingsregels naar de kennisgraaf (ADR-018 §7, ADR-021; rapport *regels-herleidbaarheid*, 20 nov 2026).

De regels staan in de named graph van hun werkgebied (`urn:wa:graph:werkgebied:<id>`), naast het begrippenkader: dat is
één graph met één PUT, dus de begrippenprojectie (`begrip_projectie.invoer` en `bouw_graaf`) neemt ze mee. Hier staan
de invoer uit Postgres en de triples; projecteren, register, reconcile en graafcontrole zijn die van de begrippen.

- **Alle regels, met hun status**: ook concept, afgewezen en vervangen. Het doel is dat elke regel naar de wettekst te
  herleiden is; `wa:status` zegt wat geaccordeerd is.
- **De weg naar de wettekst**: regel → `wa:drager` (een passage, met beoordeling) → `wa:element` (de W3C-annotatie in
  de JAS-laag, `urn:jas:element:*`) → `oa:hasTarget/oa:hasSource` → de bronnode. De regel draagt ook `wa:rustOp` (de
  passages die niet zijn afgewezen) en `prov:wasDerivedFrom` (hun bronnodes), zodat één SPARQL-stap volstaat.
- **De termen** (ADR-021 §3): een geval draagt zijn regeltekst en `wa:gebruiktBegrip` naar elk begrip in zijn
  uitkomst en voorwaarden; een voorwaarde is een knoop met haar tekst (afgeleid uit de termen), `wa:niet` en
  `wa:gebruiktBegrip`. Een groep (`alle`, `een_van`) is een `wa:Voorwaardengroep` met `wa:deel`. De regel zelf draagt
  `wa:gebruiktBegrip` naar alle begrippen in zijn termen.
- **Een voorbeeld** (`wa:Voorbeeld`) draagt zijn waarden per invoerbegrip (`wa:waarde`), het geval (`wa:inGeval`), de
  voorspelde uitvoer en het oordeel (open, ja, nee).
- **Geen subject onder `urn:bwb:`** en geen personen: wie iets deed, staat in Postgres.
- Zuiver: `invoer` leest, `bouw` schrijft triples in een gegeven graph. `conformiteit` is diagnostisch (SHACL,
  `shapes/regels-wa.ttl`), nooit in het schrijfpad.
"""
from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

from rdflib import Graph, Literal, Namespace, RDF, URIRef
from sqlalchemy import select

from . import db
from .graaf_projectie_v2 import element_iri
from .regel_contracts import begrippen_in_termen, termen_van
from .regeltekst import genoemde_begrippen, regeltekst, uitdrukking

WA = Namespace("urn:wa-ns:")
DCT = Namespace("http://purl.org/dc/terms/")
PROV = Namespace("http://www.w3.org/ns/prov#")
XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
SH = Namespace("http://www.w3.org/ns/shacl#")
SHAPES = Path(__file__).parent / "shapes" / "regels-wa.ttl"


def regel_iri(regel_id: str) -> URIRef:
    return URIRef(f"urn:wa:regel:{regel_id}")


def geval_iri(regel_id: str, nr: int) -> URIRef:
    return URIRef(f"urn:wa:regel:{regel_id}:geval:{nr}")


def _t(waarde) -> str | None:
    return db.aware(waarde).isoformat() if waarde else None


async def invoer(conn, werkgebied_id: str) -> list[dict[str, Any]]:
    """De regels van één werkgebied met hun passages, de afgeleide regeltekst en de namen van hun begrippen, als
    JSON-vorm (voor de hash)."""
    r, d, b = db.regels, db.regel_dragers, db.begrippen
    rows = (await conn.execute(select(r).where(r.c.werkgebied_id == werkgebied_id).order_by(r.c.id))).all()
    if not rows:
        return []
    dragers: dict[str, list[dict]] = {}
    for x in (await conn.execute(select(d).where(d.c.werkgebied_id == werkgebied_id, d.c.verwijderd.is_(None))
                                 .order_by(d.c.id))).all():
        bewijs = x.bewijs or {}
        dragers.setdefault(x.regel_id, []).append({
            "id": x.id, "element_id": x.element_id, "beoordeling": x.beoordeling,
            "element_hash": bewijs.get("element_hash", ""), "tekst": bewijs.get("tekst", ""),
            "bron": sorted({a["bron_iri"] for a in bewijs.get("ankers") or [] if a.get("bron_iri")})
                    or ([bewijs["eigenaar_iri"]] if bewijs.get("eigenaar_iri") else [])})
    ids = sorted({i for x in rows for i in genoemde_begrippen(x.inhoud)})
    namen = {x.id: (x.inhoud or {}).get("naam", "") for x in (await conn.execute(
        select(b.c.id, b.c.inhoud).where(b.c.id.in_(ids))))} if ids else {}
    return [{"id": x.id, "status": x.status, "revisie": x.revisie, "herkomst": x.herkomst, "inhoud": x.inhoud,
             "regeltekst": regeltekst(x.inhoud, namen), "vervangen_door": x.vervangen_door or "",
             "opvolger_van": x.opvolger_van or "", "geaccordeerd_op": _t(x.geaccordeerd_op),
             "geaccordeerd_revisie": x.geaccordeerd_revisie, "dragers": dragers.get(x.id, []),
             "namen": {i: namen.get(i, "") for i in genoemde_begrippen(x.inhoud)}} for x in rows]


def _nl(tekst: str) -> Literal:
    return Literal(tekst, lang="nl")


def bouw(g: Graph, kader: URIRef, regels: list[dict[str, Any]]) -> None:
    """De triples van de regels van één werkgebied, in `g`."""
    g.bind("prov", PROV)
    for x in regels:
        rg = regel_iri(x["id"])
        _regel(g, rg, kader, x)
        per_label = {gv.get("label", ""): geval_iri(x["id"], n)
                     for n, gv in enumerate(x["inhoud"].get("gevallen", []), start=1)}
        _gevallen(g, rg, x)
        _voorbeelden(g, rg, x["inhoud"], per_label)
        _dragers(g, rg, x["dragers"])


def _regel(g: Graph, rg: URIRef, kader: URIRef, x: dict) -> None:
    from .begrip_projectie import begrip_iri
    i = x["inhoud"]
    g.add((rg, RDF.type, WA.Afleidingsregel))
    g.add((rg, WA.inKader, kader))
    g.add((rg, WA.status, Literal(x["status"])))
    g.add((rg, WA.revisie, Literal(x["revisie"])))
    g.add((rg, WA.soort, Literal(i["soort"])))
    g.add((rg, WA.herkomst, Literal(x["herkomst"])))
    g.add((rg, WA.regelbegrip, begrip_iri(i["regelbegrip_id"])))
    g.add((rg, WA.uitvoer, begrip_iri(i["uitvoer_begrip_id"])))
    for veld, pred in (("onderwerp_begrip_id", WA.onderwerp), ("tijd_begrip_id", WA.tijd)):
        if i.get(veld):
            g.add((rg, pred, begrip_iri(i[veld])))
    for b in begrippen_in_termen(i):
        g.add((rg, WA.gebruiktBegrip, begrip_iri(b)))
    for veld, pred in (("uitleg", WA.uitleg), ("toelichting", WA.toelichting)):
        if (i.get(veld) or "").strip():
            g.add((rg, pred, _nl(i[veld])))
    if x["regeltekst"]["tekst"]:
        g.add((rg, WA.regeltekst, _nl(x["regeltekst"]["tekst"])))
    if x["status"] == "geaccordeerd" and x.get("geaccordeerd_op"):
        g.add((rg, WA.geaccordeerdOp, Literal(x["geaccordeerd_op"], datatype=XSD.dateTime)))
        g.add((rg, WA.geaccordeerdRevisie, Literal(x["geaccordeerd_revisie"])))
    if x["vervangen_door"]:
        g.add((rg, DCT.isReplacedBy, regel_iri(x["vervangen_door"])))
    if x["opvolger_van"]:
        g.add((rg, DCT.replaces, regel_iri(x["opvolger_van"])))


def _gevallen(g: Graph, rg: URIRef, x: dict) -> None:
    from .begrip_projectie import begrip_iri
    teksten = [gv["tekst"] for gv in x["regeltekst"].get("gevallen", [])]
    namen = x.get("namen") or {}
    for n, gv in enumerate(x["inhoud"].get("gevallen", []), start=1):
        gi = geval_iri(x["id"], n)
        g.add((rg, WA.geval, gi))
        g.add((gi, RDF.type, WA.Geval))
        g.add((gi, WA.volgorde, Literal(n)))
        if gv.get("label"):
            g.add((gi, WA.label, Literal(gv["label"])))
        if n <= len(teksten) and teksten[n - 1]:
            g.add((gi, WA.regeltekst, _nl(teksten[n - 1])))
        for t in termen_van(gv):
            if t.get("soort") == "begrip":
                g.add((gi, WA.gebruiktBegrip, begrip_iri(t["begrip_id"])))
        if gv.get("voorwaarden"):
            g.add((gi, WA.voorwaarden, _voorwaarden(g, URIRef(f"{gi}:voorwaarde:1"), gv["voorwaarden"], namen)))


def _voorbeelden(g: Graph, rg: URIRef, i: dict, per_label: dict[str, URIRef]) -> None:
    """De voorbeelden: waarde per invoerbegrip, het geval, de voorspelde uitvoer en het oordeel."""
    from .begrip_projectie import begrip_iri
    enkel = next(iter(per_label.values())) if len(per_label) == 1 else None
    for n, v in enumerate(i.get("voorbeelden", []), start=1):
        vb = URIRef(f"{rg}:voorbeeld:{n}")
        g.add((rg, WA.voorbeeld, vb))
        g.add((vb, RDF.type, WA.Voorbeeld))
        g.add((vb, WA.volgorde, Literal(n)))
        if v.get("uitvoer"):
            g.add((vb, WA.verwachteUitkomst, _nl(v["uitvoer"])))
        g.add((vb, WA.oordeel, Literal(v.get("oordeel", "open"))))
        if (gi := per_label.get(v.get("geval") or "") if v.get("geval") else enkel) is not None:
            g.add((vb, WA.inGeval, gi))
        for m, w in enumerate(v.get("waarden") or [], start=1):
            wn = URIRef(f"{vb}:waarde:{m}")
            g.add((vb, WA.waarde, wn))
            g.add((wn, WA.begrip, begrip_iri(w["begrip_id"])))
            g.add((wn, WA.waarde, Literal(w["waarde"])))


def _dragers(g: Graph, rg: URIRef, dragers: list[dict]) -> None:
    for d in dragers:
        dn = URIRef(f"urn:wa:regeldrager:{d['id']}")
        g.add((rg, WA.drager, dn))
        g.add((dn, RDF.type, WA.Regeldrager))
        g.add((dn, WA.beoordeling, Literal(d["beoordeling"])))
        g.add((dn, WA.element, element_iri(d["element_id"])))
        g.add((dn, WA.elementHash, Literal(d["element_hash"])))
        if d["tekst"]:
            g.add((dn, WA.passage, Literal(d["tekst"])))
        for bron in d["bron"]:
            g.add((dn, WA.bron, URIRef(bron)))
        if d["beoordeling"] != "afgewezen":
            g.add((rg, WA.rustOp, element_iri(d["element_id"])))
            for bron in d["bron"]:
                g.add((rg, PROV.wasDerivedFrom, URIRef(bron)))


def _voorwaarde(g: Graph, node: URIRef, v: dict, namen: dict[str, str]) -> URIRef:
    from .begrip_projectie import begrip_iri
    g.add((node, RDF.type, WA.Voorwaarde))
    g.add((node, WA.tekst, _nl(uitdrukking(v.get("termen") or [], namen) or "…")))
    if v.get("niet"):
        g.add((node, WA.niet, Literal(True)))
    for t in v.get("termen") or []:
        if t.get("soort") == "begrip":
            g.add((node, WA.gebruiktBegrip, begrip_iri(t["begrip_id"])))
    return node


def _voorwaarden(g: Graph, node: URIRef, groep: dict, namen: dict[str, str]) -> URIRef:
    """De eerste laag, met daarin voorwaarden en hooguit één laag groepen."""
    g.add((node, RDF.type, WA.Voorwaardengroep))
    g.add((node, WA.verband, Literal(groep.get("verband", "alle"))))
    for n, deel in enumerate(groep.get("delen") or groep.get("voorwaarden") or [], start=1):
        sub = URIRef(f"{node}.{n}")
        kind = _voorwaarde(g, sub, deel, namen) if "termen" in deel else _voorwaarden(g, sub, deel, namen)
        g.add((node, WA.deel, kind))
        g.add((kind, WA.volgorde, Literal(n)))
    return node


# --- conformiteit (diagnostisch) ------------------------------------------------------------------

@cache
def _shapes() -> Graph:
    return Graph().parse(SHAPES, format="turtle")


def conformiteit(g: Graph) -> dict[str, Any]:
    """Per regel: conform de eigen shapes (geen Violation op de regel, een geval of een drager) en de meldingen.
    Zonder pyshacl `beschikbaar: False` en `conform: None`, nooit "conform"."""
    regels = sorted(str(r) for r in g.subjects(RDF.type, WA.Afleidingsregel))
    try:
        from pyshacl import validate
    except ImportError:
        return {"beschikbaar": False, "regels": {r: {"conform": None, "meldingen": []} for r in regels}}
    uit: dict[str, dict[str, Any]] = {r: {"conform": True, "meldingen": []} for r in regels}
    _c, rapport, _ = validate(g, shacl_graph=_shapes(), advanced=True, inference="none")
    for res in rapport.subjects(RDF.type, SH.ValidationResult):
        focus = str(rapport.value(res, SH.focusNode))
        regel = next((r for r in regels if focus == r or focus.startswith(r + ":")), None)
        if regel is None:
            regel = next((str(s) for s in g.subjects(WA.drager, URIRef(focus))), None)
        if regel is None:
            continue
        ernst = "fout" if rapport.value(res, SH.resultSeverity) == SH.Violation else "waarschuwing"
        uit[regel]["meldingen"].append({"ernst": ernst, "pad": str(rapport.value(res, SH.resultPath) or ""),
                                        "melding": str(rapport.value(res, SH.resultMessage) or "")})
        if ernst == "fout":
            uit[regel]["conform"] = False
    for v in uit.values():
        v["meldingen"].sort(key=lambda m: (m["ernst"], m["pad"], m["melding"]))
    return {"beschikbaar": True, "regels": uit}


#: De rooktest op de herleidbaarheid in de graaf (graafcontrole): per geprojecteerde regel of elke markering waarop hij
#: rust in een JAS-laag staat met een bronnode die tekst en een weg naar de wettekst (jci of anker) heeft. Een regel
#: zonder grondslag in de graaf telt ook.
NIET_HERLEIDBAAR = """PREFIX wa: <urn:wa-ns:> PREFIX oa: <http://www.w3.org/ns/oa#> PREFIX bwb: <urn:bwb-ns:>
SELECT ?regel ?el WHERE {
  GRAPH ?w { ?regel a wa:Afleidingsregel . OPTIONAL { ?regel wa:rustOp ?el } }
  FILTER(STRSTARTS(STR(?w), "urn:wa:graph:werkgebied:"))
  FILTER(!BOUND(?el) || NOT EXISTS {
    GRAPH ?j { ?el oa:hasTarget/oa:hasSource ?bron } FILTER(STRSTARTS(STR(?j), "urn:jas:graph:"))
    GRAPH ?b { ?bron bwb:tekst ?tekst . { ?bron bwb:jci ?jci } UNION { ?bron bwb:bronUrl ?url } }
    FILTER(STRSTARTS(STR(?b), "urn:bwb:graph:")) })
} LIMIT 201"""
#: Zoveel rijen toont de rooktest; de query vraagt er één meer, zodat `regels_niet_herleidbaar_volledig` kan zeggen of
#: de lijst afgekapt is (review regelstapel 20 nov 2026, bevinding 11: tel nooit een begrensde lijst als totaal).
MAX_NIET_HERLEIDBAAR = 200
