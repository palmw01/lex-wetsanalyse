"""De annotatie-werkvoorraad van een werkgebied (spoor D, fase B): wat Lex nog moet annoteren.

- Alleen bronselecties met rol `analyseren` – van de selectie, of bij een actieve deelvraag (`met_deelvraagrol`);
  contextbronnen worden geteld, niet meegenomen.
- Per selectie de **annotatie-eenheden** (`bronmodel.annotatie_eenheden`, de regel van de
  keuzekaart: een artikel met leden gaat per lid). Een eenheid die in meer selecties valt, staat er
  één keer.
- Per eenheid de stand, uit Postgres (lagen, elementen, dekking) en zonder de graaf behalve voor de
  bronboom: `afgerond` (elke laag in de subtree geaccordeerd), `te_beoordelen` (voorstellen zonder
  oordeel), `beoordeeld`, `zonder_markeringen` (geannoteerd, niets gevonden) of `nieuw`.
  `te_annoteren` zijn de eenheden die `nieuw` zijn.
- De schatting is de mediaan van het verbruik van de laatste annotatiebeurten van deze gebruiker,
  keer het aantal. Zonder geschiedenis geen getal.
- Een onbereikbare bron maakt de werkvoorraad `volledig: false` met een open punt; nooit stil kleiner.
- **Het bereik** (`selecties_in_bereik`): het hele werkgebied, of alleen de selecties die aan de actieve
  deelvragen gekoppeld zijn – allemaal, of die van één deelvraag. Een selectie onder meer deelvragen
  telt één keer; wat buiten het bereik valt, wordt geteld (`buiten_bereik`), niet meegenomen.
"""
from __future__ import annotations

from statistics import median

from bronmodel import BronFout, annotatie_eenheden, subtree
from sqlalchemy import select

from . import annotatie_v2_store as store, db, verbruik
from .annotatie_v2_contracts import AFGEHANDELD, is_vervangen
from .werkgebied_inventaris import Resolver, bronbomen, bwb_van, nodes_met_titel

SCHATTING_BASIS = 20                    # de laatste n annotatiebeurten


def _label(nodes: dict[str, dict], iri: str) -> str:
    """Het pad onder de regeling ('Artikel 9, Lid 1'): een lid alleen zegt in een werkgebied niets."""
    keten = []
    while iri and iri in nodes and nodes[iri].get("parent_iri"):
        keten.append(nodes[iri].get("label") or nodes[iri].get("nummer") or "")
        iri = nodes[iri]["parent_iri"]
    return ", ".join(x for x in reversed(keten) if x)


def _regeling(nodes: dict[str, dict], iri: str) -> str:
    while nodes.get(iri, {}).get("parent_iri"):
        iri = nodes[iri]["parent_iri"]
    return nodes.get(iri, {}).get("label", "")


# Per snapshot de bron-hash van elke bronnode. Een snapshot-id is de hash van zijn inhoud en een snapshot verandert
# nooit, dus dit veroudert niet; een snapshot bevat een hele regeling en die lees je niet bij elk scherm opnieuw.
MAX_BRONSTANDEN = 256
_BRONSTANDEN: dict[str, dict[str, str]] = {}


async def _bronstanden(conn, ids: set[str]) -> dict[str, dict[str, str]]:
    uit = {i: _BRONSTANDEN[i] for i in ids if i in _BRONSTANDEN}
    ontbreekt = sorted(ids - set(uit))
    if ontbreekt:
        s = db.annotatie_v2_snapshots
        for rij in (await conn.execute(select(s).where(s.c.id.in_(ontbreekt)))).all():
            uit[rij.id] = {i: n["bron_hash"] for i, n in store.nodes_van(rij.inhoud).items()}
            while len(_BRONSTANDEN) >= MAX_BRONSTANDEN:
                del _BRONSTANDEN[next(iter(_BRONSTANDEN))]
            _BRONSTANDEN[rij.id] = uit[rij.id]
    return uit


async def _annotatiestaat(nodes: dict[str, dict]) -> tuple[dict[str, dict], list[dict], set[str]]:
    """De lagen en elementen, en welke `nodes` een annotatiebeurt over déze tekst bereikte."""
    async with store.leestransactie() as conn:
        # Alleen de lagen, elementen en metingen van deze regelingen: het bereik van een meting ligt onder haar eigen
        # bronnode, en `nodes` zijn hele regelingen, dus een meting die hier iets dekt heeft haar node in `nodes`.
        lagen = {r["bron_iri"]: dict(r) for r in
                 (await conn.execute(select(db.annotatie_v2_lagen))).mappings().all() if r["bron_iri"] in nodes}
        elementen = [e for e in await store.compacte_elementen(conn, [l["id"] for l in lagen.values()])
                     if not is_vervangen(e)]
        dekking = [r for r in (await conn.execute(select(db.annotatie_v2_dekking).where(
                       db.annotatie_v2_dekking.c.bron_iri.in_(sorted(nodes))))).mappings().all()
                   if any(i in nodes for i in r["inhoud"].get("bereik", []))]
        standen = await _bronstanden(conn, {r["snapshot_id"] for r in dekking})
    return lagen, elementen, _gedekt(dekking, standen, nodes)


def _gedekt(dekking: list[dict], standen: dict[str, dict[str, str]], nodes: dict[str, dict]) -> set[str]:
    """De bronnodes die een annotatiebeurt over déze tekst bereikte, ook als hij niets vond."""
    uit: set[str] = set()
    for row in dekking:
        oud = standen.get(row["snapshot_id"])
        if oud is None:
            continue
        uit.update(i for i in row["inhoud"].get("bereik", [])
                   if i in nodes and oud.get(i) == nodes[i]["bron_hash"])
    return uit


def _per_eigenaar(elementen: list[dict]) -> dict[str, list[dict]]:
    """De elementen per eigenaar: een eenheid zoekt de hare dan per node in haar bereik op, niet in alle elementen."""
    uit: dict[str, list[dict]] = {}
    for e in elementen:
        uit.setdefault(e.get("eigenaar_iri") or "", []).append(e)
    return uit


def _eigen(bereik: set[str], per_eigenaar: dict[str, list[dict]]) -> list[dict]:
    return [e for i in sorted(bereik) for e in per_eigenaar.get(i, [])]


def _stand(bereik: set[str], lagen: dict[str, dict], eigen: list[dict], gedekt: set[str]) -> dict:
    te_beoordelen = sum(1 for e in eigen if e.get("lifecycle") not in AFGEHANDELD)
    eigen_lagen = [lagen[i] for i in bereik if i in lagen]
    if eigen_lagen and all(laag["status"] == "geaccordeerd" for laag in eigen_lagen):
        status = "afgerond"
    elif te_beoordelen:
        status = "te_beoordelen"
    elif eigen:
        status = "beoordeeld"
    elif eigen_lagen or bereik & gedekt:
        status = "zonder_markeringen"
    else:
        status = "nieuw"
    return {"status": status, "voorstellen": len(eigen), "te_beoordelen": te_beoordelen}


def _boven(nodes: dict[str, dict], iri: str) -> set[str]:
    """De bronnodes boven `iri`, zonder de regeling zelf: een laag op het artikel hoort bij de eenheid van een lid."""
    uit: set[str] = set()
    iri = nodes.get(iri, {}).get("parent_iri", "")
    while iri in nodes and nodes[iri].get("parent_iri"):
        uit.add(iri)
        iri = nodes[iri]["parent_iri"]
    return uit


async def schatting(userid: str) -> dict | None:
    """Mediaan van het verbruik van de laatste annotatiebeurten van `userid`, per bepaling.

    Een annotatiebeurt is een run waarvan het bericht een annotatie-artefact draagt (of, van vóór de
    artefacten, een `annotatie_doel`). Een reeks boekt per onderdeel een eigen run, dus elk lid telt.
    """
    k = db.token_verbruik.c
    async with db.get_engine().connect() as conn:
        rijen = (await conn.execute(
            select(k.run_id, k.invoer + k.uitvoer + k.cache_lees + k.cache_schrijf)
            .where(k.userid == (userid or "").strip().lower(), k.bron == "agent", k.run_id.is_not(None))
            .order_by(k.id.desc()).limit(SCHATTING_BASIS * 10))).all()
        run_ids = [r[0] for r in rijen if r[0]]
        if not run_ids:
            return None
        b = db.gesprek_berichten.c
        berichten = (await conn.execute(
            select(b.run_id, b.inhoud).where(b.run_id.in_(run_ids)))).all()
    annotatie = {run for run, inhoud in berichten
                 if ((inhoud or {}).get("artefact") or {}).get("soort") == "annotatie"
                 or (inhoud or {}).get("annotatie_doel")}
    verbruikt = [totaal for run, totaal in rijen if run in annotatie][:SCHATTING_BASIS]
    if not verbruikt:
        return None
    return {"per_bepaling": int(median(verbruikt)), "basis": len(verbruikt)}


def met_deelvraagrol(selecties: list[dict], deelvragen: list[dict]) -> list[dict]:
    """Een bron is één selectie met een rol per deelvraag (spoor J). Analyseren bij één van deze deelvragen maakt haar
    een analysebron, ook als de selectie zelf `context` heet (Termijnen e2e, 20 nov 2026: LI 9.1 was analyseren bij DV4
    en telde toch als contextbron). Zonder eigen rol bij de deelvraag geldt die van de selectie."""
    analyse = {sid for d in deelvragen if d.get("status") == "actief"
               for sid in d.get("bronnen") or [] if (d.get("bron_rollen") or {}).get(sid) == "analyseren"}
    return [{**s, "rol": "analyseren"} if s["id"] in analyse and s["rol"] != "analyseren" else s for s in selecties]


def selecties_in_bereik(selecties: list[dict], deelvragen: list[dict],
                        deelvraag_id: str = "") -> tuple[list[dict], list[dict]]:
    """De selecties onder de actieve deelvragen (of onder die ene), in de volgorde van het werkgebied, met de rol die
    ze bij die deelvragen hebben (`met_deelvraagrol`), en per meegenomen deelvraag hoeveel selecties ze draagt."""
    actief = [d for d in deelvragen if d.get("status") == "actief"]
    if deelvraag_id:
        actief = [d for d in actief if d["id"] == deelvraag_id]
    ids = {i for d in actief for i in d.get("bronnen") or []}
    return ([s for s in met_deelvraagrol(selecties, actief) if s["id"] in ids],
            [{"id": d["id"], "vraag": d["vraag"], "selecties": len(d.get("bronnen") or [])} for d in actief])


async def eenheden(selecties: list[dict], resolve: Resolver, *, met_context: bool = False) -> dict:
    """De annotatie-eenheden van de analysebronnen met hun stand, zonder schatting en budget. Elke eenheid draagt intern
    `_bereik` (de bronnodes eronder), `_boven` (de bronnodes erboven, zonder de regeling) en `_markeringen` (de actuele
    markeringen met hun eigenaar daarin): de werkgebiedtoets (G5) leest daaruit de maat per bepaling. `werkvoorraad`
    haalt ze weg. Met `met_context` komen de contextbronnen mee; elke eenheid draagt dan haar `rol` (`analyseren` zodra
    één selectie haar analyseert), zoals het annotatieoverzicht van een werkgebied ze toont."""
    analyse = [s for s in selecties if met_context or s["rol"] == "analyseren"]
    per_bwb, fouten = await bronbomen(analyse, resolve)
    alle_nodes = {i: n for snap in per_bwb.values() for i, n in store.nodes_van(snap).items()}
    lagen, elementen, gedekt = await _annotatiestaat(alle_nodes)
    per_eigenaar = _per_eigenaar(elementen)

    per_iri: dict[str, dict] = {}
    samenvatting, open_punten = [], []
    for sel in analyse:
        regel = {"id": sel["id"], "bron_iri": sel["bron_iri"], "label": sel["label"],
                 "bereik": sel["bereik"], "eenheden": 0, "per_stand": {}, "onbereikbaar": None}
        samenvatting.append(regel)
        snap = per_bwb.get(bwb_van(sel))
        try:
            if snap is None:
                raise BronFout(fouten.get(bwb_van(sel), "Bron niet beschikbaar."))
            lijst = snap["nodes"] if isinstance(snap["nodes"], list) else list(snap["nodes"].values())
            iris = annotatie_eenheden(lijst, sel["bron_iri"], onderliggend=sel["bereik"] == "onderliggend")
        except BronFout as exc:
            regel["onbereikbaar"] = str(exc) if snap is None else \
                "De bepaling staat niet (meer) in de actuele bronstand."
            open_punten.append(f"{sel['label'] or sel['bron_iri']}: {regel['onbereikbaar']}")
            continue
        nodes = nodes_met_titel(snap)
        for iri in iris:
            if iri not in per_iri:
                bereik = {n["bron_iri"] for n in subtree(lijst, iri)}
                eigen = _eigen(bereik, per_eigenaar)
                per_iri[iri] = {"bron_iri": iri, "label": _label(nodes, iri),
                                "regeling": _regeling(nodes, iri), "bwb_id": bwb_van(sel),
                                "stand": _stand(bereik, lagen, eigen, gedekt), "selecties": [],
                                "rol": sel["rol"], "_bereik": bereik, "_boven": _boven(nodes, iri),
                                "_markeringen": eigen}
            per_iri[iri]["selecties"].append(sel["id"])
            if sel["rol"] == "analyseren":
                per_iri[iri]["rol"] = "analyseren"
            status = per_iri[iri]["stand"]["status"]
            regel["eenheden"] += 1
            regel["per_stand"][status] = regel["per_stand"].get(status, 0) + 1

    return {"selecties": samenvatting, "eenheden": list(per_iri.values()), "open_punten": open_punten,
            "context_niet_meegenomen": sum(1 for s in selecties if s["rol"] != "analyseren")}


async def werkvoorraad(selecties: list[dict], resolve: Resolver, userid: str) -> dict:
    e = await eenheden(selecties, resolve)
    lijst = [{k: v for k, v in x.items() if not k.startswith("_")} for x in e["eenheden"]]
    open_punten = e["open_punten"]
    te_annoteren = [x["bron_iri"] for x in lijst if x["stand"]["status"] == "nieuw"]
    schat = await schatting(userid)
    stand = await verbruik.stand(userid)
    return {
        "selecties": e["selecties"],
        "eenheden": lijst,
        "te_annoteren": te_annoteren,
        "context_niet_meegenomen": e["context_niet_meegenomen"],
        "volledig": not open_punten,
        "open_punten": open_punten,
        "schatting": {**schat, "totaal": schat["per_bepaling"] * len(te_annoteren)} if schat else None,
        "schatting_toelichting": (
            f"Mediaan van je laatste {schat['basis']} annotatiebeurten, keer het aantal bepalingen."
            if schat else "Nog geen annotatiebeurten van jou om een schatting op te baseren."),
        "budget": {"resterend": stand.resterend, "budget": stand.budget, "actief": stand.actief,
                   "geblokkeerd": stand.geblokkeerd},
    }
