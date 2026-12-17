"""De inventaris van een werkgebied: welke geannoteerde elementen vallen binnen de selecties.

- Per regeling één bronboom (`_resolve_bron` levert altijd de hele regeling); de scope van een
  selectie is de bronnode zelf (`node`) of de node met alles eronder (`onderliggend`, via
  `annotatie_v2_store.bereik_van`).
- Elementen uit `annotatie_v2_store.actuele_elementen`, met de eigenaar binnen de scope. Elk
  element staat één keer in de inventaris, ook als selecties overlappen.
- Rol: `analyseren` als een analyse-selectie het element dekt, anders `context`.
- Een element met een anker buiten de samengevoegde scope krijgt `deels_buiten`; het wordt niet
  stil verbreed.
- Afgewezen elementen staan apart (`afgewezen`) en worden per selectie geteld. In `elementen` horen ze niet: wat daaruit
  leest (het manifest, koppelen) mag ze niet oppakken. Ze blijven wel terug te vinden.
- Vervangen elementen (een nieuwe ronde van Lex maakte ze niet meer) staan om dezelfde reden apart (`vervangen`), zonder
  telling per selectie: het zijn geen voorstellen meer.
- Per selectie: `bron_gewijzigd` als de huidige hash van de bronnode afwijkt van de bewaarde (een
  signaal, geen ongeldigverklaring), en `onbereikbaar` als de bronboom niet op te halen is. De rest
  van de inventaris komt dan gewoon: een niet-beschikbare bron is een open punt.
"""
from __future__ import annotations

import copy
from typing import Awaitable, Callable

from fastapi import HTTPException
from sqlalchemy import select

from . import annotatie_v2_store as store, db
from .annotatie_v2_contracts import is_vervangen

Resolver = Callable[[dict], Awaitable[dict]]

_VELDEN = ("id", "klasse", "tekst", "lifecycle", "aandacht", "jas_subtype", "afleidt", "eigenaar_iri",
           "laag_id", "ankers", "verouderd", "toelichting")


def nodes_met_titel(snapshot: dict) -> dict[str, dict]:
    """De nodes van een bronboom, met de citeertitel op de wortel. In de graaf heet de wortel kaal
    "Regeling"; een vindplaats als "Artikel 9 · Lid 5 – Regeling" zegt dan niets."""
    nodes = dict(store.nodes_van(snapshot))
    titel = (snapshot.get("doel") or {}).get("citeertitel") or ""
    for iri, n in nodes.items():
        if titel and n.get("type") == "Regeling" and not n.get("parent_iri"):
            nodes[iri] = {**n, "label": titel}
    return nodes


def bwb_van(sel: dict) -> str:
    return sel["bwb_id"] or sel["bron_iri"].split(":")[2]


async def bronbomen(selecties: list[dict], resolve: Resolver) -> tuple[dict[str, dict], dict[str, str]]:
    """Eén bronboom per regeling (`_resolve_bron` levert altijd de hele regeling), en per regeling
    die niet op te halen was de reden."""
    per_bwb: dict[str, dict] = {}
    fouten: dict[str, str] = {}
    for sel in selecties:
        bwb = bwb_van(sel)
        if bwb in per_bwb or bwb in fouten:
            continue
        try:
            per_bwb[bwb] = await resolve({"bron_iri": sel["bron_iri"]})
        except HTTPException as exc:
            fouten[bwb] = str(exc.detail)
    return per_bwb, fouten


#: De laatst berekende inventarissen, per proces (zie `_sleutel`). Een scherm van een werkgebied vraagt de inventaris een
#: paar keer tegelijk (dekking, herbeoordelingen, de laatste ronde van Lex, de werkvoorraad); zonder dit las elke vraag de
#: hele elementtabel en rekende het opnieuw. Klein gehouden: een inventaris kan duizenden elementen dragen.
_INVENTARIS: dict[tuple, tuple[dict, dict[str, dict]]] = {}
MAX_INVENTARIS = 16


def leeg_cache() -> None:
    """Voor tests."""
    _INVENTARIS.clear()


async def _tijdperk() -> int:
    """De globale revisie van de annotaties: `_raak` hoogt haar op bij elke laagwijziging, in dezelfde transactie. Ze
    geldt dus over replica's heen, en een inventaris met hetzelfde tijdperk gaat over dezelfde elementen."""
    async with db.get_engine().connect() as conn:
        return (await conn.execute(select(db.annotatie_v2_state.c.revisie).where(
            db.annotatie_v2_state.c.id == 1))).scalar() or 0


def _sleutel(selecties: list[dict], per_bwb: dict[str, dict], fouten: dict[str, str], tijdperk: int) -> tuple:
    """Wat een inventaris bepaalt: de selecties, de bronstand per regeling (de snapshot-id is een inhoudshash), wat niet
    op te halen was, en het tijdperk van de annotaties."""
    return (tuple((sel["id"], sel["bron_iri"], sel.get("bwb_id"), sel["bereik"], sel["rol"], sel["label"],
                   sel.get("bron_hash")) for sel in selecties),
            tuple(sorted((bwb, s["snapshot_id"]) for bwb, s in per_bwb.items())),
            tuple(sorted(fouten.items())), tijdperk)


async def inventaris(selecties: list[dict], resolve: Resolver) -> dict:
    return (await inventaris_met_bronbomen(selecties, resolve))[0]


async def inventaris_met_bronbomen(selecties: list[dict], resolve: Resolver, *,
                                   volledige_elementen: bool = False) -> tuple[dict, dict[str, dict]]:
    """De inventaris, plus de bronboom per regeling die ervoor is opgehaald – zodat wie daarna de
    teksten nodig heeft (het manifest van de begrippenketen) de graaf niet opnieuw vraagt. Met
    `volledige_elementen` dragen de elementen ook hun spoor en beslissingen (de export)."""
    per_bwb, fouten = await bronbomen(selecties, resolve)
    if volledige_elementen or not all(s.get("snapshot_id") for s in per_bwb.values()):
        return await _bereken(selecties, per_bwb, fouten, volledige_elementen=volledige_elementen), per_bwb
    sleutel = _sleutel(selecties, per_bwb, fouten, await _tijdperk())
    if (bewaard := _INVENTARIS.get(sleutel)) is None:
        bewaard = (await _bereken(selecties, per_bwb, fouten), per_bwb)
        while len(_INVENTARIS) >= MAX_INVENTARIS:
            del _INVENTARIS[next(iter(_INVENTARIS))]
        _INVENTARIS[sleutel] = bewaard
    # Een kopie van de inventaris: een aanroeper mag erin schrijven. De bronbomen zijn gedeeld (zoals uit `lees_bron`).
    return copy.deepcopy(bewaard[0]), bewaard[1]


async def _bereken(selecties: list[dict], per_bwb: dict[str, dict], fouten: dict[str, str], *,
                   volledige_elementen: bool = False) -> dict:
    alle_nodes: dict[str, dict] = {}
    volgorde: dict[str, int] = {}
    scopes: dict[str, set[str]] = {}
    samenvatting = []
    for sel in selecties:
        bwb = bwb_van(sel)
        regel = {"id": sel["id"], "bron_iri": sel["bron_iri"], "label": sel["label"], "rol": sel["rol"],
                 "bereik": sel["bereik"], "aantal": 0, "afgewezen": 0, "bron_gewijzigd": False,
                 "onbereikbaar": None}
        samenvatting.append(regel)
        snapshot = per_bwb.get(bwb)
        if snapshot is None:
            regel["onbereikbaar"] = fouten.get(bwb, "Bron niet beschikbaar.")
            continue
        nodes = store.nodes_van(snapshot)
        if sel["bron_iri"] not in nodes:
            regel["onbereikbaar"] = "De bepaling staat niet (meer) in de actuele bronstand."
            continue
        scope = store.bereik_van(snapshot, sel["bron_iri"]) if sel["bereik"] == "onderliggend" \
            else {sel["bron_iri"]}
        scopes[sel["id"]] = scope
        for iri in scope:
            alle_nodes[iri] = nodes[iri]
        for i, n in enumerate(snapshot["nodes"] if isinstance(snapshot["nodes"], list) else nodes.values()):
            volgorde.setdefault(n["bron_iri"], n.get("volgorde", i))
        regel["bron_gewijzigd"] = bool(sel["bron_hash"]) and nodes[sel["bron_iri"]].get("bron_hash") != sel["bron_hash"]

    elementen = await store.actuele_elementen(alle_nodes, compact=True, inclusief_vervangen=True) if alle_nodes else []
    alle_scope = set(alle_nodes)
    per_id = {r["id"]: r for r in samenvatting}
    uit: list[dict] = []
    afgewezen: list[dict] = []
    vervangen: list[dict] = []
    for el in elementen:
        dekkend = [sid for sid, scope in scopes.items() if el["eigenaar_iri"] in scope]
        if not dekkend:
            continue
        verworpen = el.get("lifecycle") == "rejected"
        weg = is_vervangen(el)
        if not weg:
            for sid in dekkend:
                per_id[sid]["afgewezen" if verworpen else "aantal"] += 1
        analyse = any(per_id[sid]["rol"] == "analyseren" for sid in dekkend)
        (vervangen if weg else afgewezen if verworpen else uit).append({
            **(el if volledige_elementen else {k: el.get(k) for k in _VELDEN if k in el}),
            "rol": "analyseren" if analyse else "context",
            "selecties": sorted(dekkend),
            "deels_buiten": any(a["bron_iri"] not in alle_scope for a in el.get("ankers", []))})

    def sleutel(e: dict):
        eerste = min(e.get("ankers") or [{"bron_iri": e["eigenaar_iri"], "start": 0}],
                     key=lambda a: (volgorde.get(a["bron_iri"], 1 << 30), a.get("start", 0)))
        return (volgorde.get(eerste["bron_iri"], 1 << 30), eerste.get("start", 0), e["id"])

    uit.sort(key=sleutel)
    afgewezen.sort(key=sleutel)
    vervangen.sort(key=sleutel)
    return {"selecties": samenvatting, "elementen": uit, "afgewezen": afgewezen, "vervangen": vervangen,
            "volledig": not any(r["onbereikbaar"] for r in samenvatting)}
