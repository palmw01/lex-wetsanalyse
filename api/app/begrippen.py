"""Begrippen-API (spoor D, levering 2), onder `/v1/werkgebieden/{id}/begrippen`. Gedeeld tussen
analisten zoals de werkgebieden; elke route vraagt een actieve gebruiker, die als actor in de
revisies en de audit komt."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from . import begrip_projectie, begrip_relatie_store, begrip_store as store, bestandsnaam, werkgebied_store
from .auth import require_client
from .begrip_contracts import (
    Accordering, BegripInvoer, BegripWijziging, GebruikInvoer, KoppelBeoordelingen, KoppelInvoer, KoppelWijziging, Revisie,
    Validatie,
)
from .routers.auth import actieve_userid
from .werkgebieden import resolve_bron

router = APIRouter(prefix="/werkgebieden/{werkgebied_id}/begrippen", tags=["begrippen"],
                   dependencies=[Depends(require_client)])

_MIME = {"json": "application/json", "csv": "text/csv; charset=utf-8", "ttl": "text/turtle; charset=utf-8"}


LijstVorm = Literal["volledig", "kort"]


def _kort_in_lijst(b: dict) -> dict:
    """Een begrip in de lijst met `vorm=kort`: genoeg om het te vinden en te kiezen (Termijnen e2e, 20 nov 2026: de lijst
    was ~230k tekens). De kaart met alles staat op `GET …/begrippen/{id}`."""
    i = b.get("inhoud") or {}
    return {"id": b["id"], "naam": i.get("naam", ""), "status": b.get("status"), "revisie": b.get("revisie"),
            "kader": b.get("kader"), "alternatieve_termen": i.get("alternatieve_termen", []),
            "definitie": i.get("definitie", ""), "aantal_koppelingen": b.get("aantal_koppelingen", 0),
            "gevalideerd": bool(b.get("validatie")),
            "aandachtspunten": b.get("aandachtspunten", [])}


def _past(b: dict, ids: set[str], term: str) -> bool:
    if ids and b["id"] not in ids:
        return False
    if not term:
        return True
    i = b.get("inhoud") or {}
    return any(term in (t or "").casefold() for t in (i.get("naam", ""), *(i.get("alternatieve_termen") or [])))


@router.get("")
async def get_lijst(werkgebied_id: str, vorm: LijstVorm = "volledig", term: str = Query("", max_length=200),
                    id: list[str] = Query(default=[], max_length=200), actor: str = Depends(actieve_userid)):
    """De begrippen van het werkgebied. `term` filtert op (een deel van) de naam of een alternatieve term, `id` (vaker te
    geven) op begrip-id's; `vorm=kort` geeft per begrip alleen naam, status, revisie, definitie en tellingen, en laat
    `primair` weg. Zonder parameters de lijst zoals de werkplek haar leest."""
    ids, zoek = set(id), " ".join(term.split()).casefold()
    begrippen = [b for b in await store.lijst(werkgebied_id) if _past(b, ids, zoek)]
    if vorm == "kort":
        return {"kader_iri": store.kader_iri(werkgebied_id), "vorm": "kort",
                "begrippen": [_kort_in_lijst(b) for b in begrippen]}
    return {"kader_iri": store.kader_iri(werkgebied_id), "begrippen": begrippen,
            # Welk begrip elk element primair aanduidt: de inventaris toont het bij het element.
            "primair": await store.primaire_duidingen(werkgebied_id),
            # Of *Generiek begrip gebruiken* iets aan te bieden heeft.
            "generiek_te_gebruiken": await store.generiek_te_gebruiken(werkgebied_id)}


#: `?vorm=stand` (B-1): een wijziging geeft alleen de stand en de inhoud terug (`begrip_store.begripstand`). De standaard
#: blijft de kaart: de werkplek leest die.
Vorm = Literal["kaart", "stand", "kort"]


def _in_vorm(begrip: dict, vorm: str) -> dict:
    return {"stand": store.begripstand, "kort": store.begripkort}.get(vorm, lambda b: b)(begrip)


@router.post("", status_code=201)
async def post_begrip(werkgebied_id: str, req: BegripInvoer, vorm: Vorm = "kaart", actor: str = Depends(actieve_userid)):
    return _in_vorm(await store.maak(await werkgebied_store.haal(werkgebied_id), req, actor, resolve_bron), vorm)


@router.post("/gebruik")
async def post_gebruik(werkgebied_id: str, req: GebruikInvoer, actor: str = Depends(actieve_userid)):
    """Een generiek begrip gebruiken in dit werkgebied (ADR-006); idempotent."""
    return await store.gebruik(werkgebied_id, req.begrip_id, actor)


@router.delete("/gebruik/{begrip_id}")
async def delete_gebruik(werkgebied_id: str, begrip_id: str, actor: str = Depends(actieve_userid)):
    return await store.stop_gebruik(werkgebied_id, begrip_id, actor)


@router.post("/gebruik/{begrip_id}/bevestigen")
async def post_gebruik_bevestigen(werkgebied_id: str, begrip_id: str, actor: str = Depends(actieve_userid)):
    """De wijziging van een generiek begrip is gezien: het klopt nog voor dit werkgebied."""
    return await store.bevestig_gebruik(werkgebied_id, begrip_id, actor)


# Vóór `/{begrip_id}`, anders leest de router "export" als een begrip-id.
@router.get("/export")
async def get_export(werkgebied_id: str, formaat: Literal["json", "csv", "ttl"] = "json",
                     inclusief: Literal["geaccordeerd", "alle"] = "geaccordeerd",
                     actor: str = Depends(actieve_userid)):
    """JSON en CSV bevatten alle begrippen. Turtle (NL-SBB, fase F3) standaard alleen de geaccordeerde –
    wat uitwisselbaar is –, met `inclusief=alle` ook concepten en vervangen begrippen."""
    if formaat == "ttl":
        body = await begrip_projectie.export_turtle(werkgebied_id, alles=inclusief == "alle")
    else:
        data = await store.export(werkgebied_id, actor)
        body = store.json_export(data) if formaat == "json" else store.csv_export(data)
    return bestandsnaam.download(body, _MIME[formaat], bestandsnaam.met_tijd("begrippen", formaat))


@router.get("/conformiteit")
async def get_conformiteit(werkgebied_id: str, actor: str = Depends(actieve_userid)):
    """Per begrip: NL-SBB-conform ja/nee met de meldingen (diagnostisch; accorderen blijft mogelijk)."""
    await werkgebied_store.haal(werkgebied_id)
    return await begrip_projectie.conformiteit_van(werkgebied_id)


@router.get("/samenhang")
async def get_samenhang(werkgebied_id: str, actor: str = Depends(actieve_userid)):
    """De begrippen voor de samenhangsgraaf van de werkplek: begrippen, hun koppelingen met rol en de
    relaties (vastgelegd en voorgesteld). Uit Postgres, zodat de werkplek niet op de projectie wacht."""
    rel = await begrip_relatie_store.lijst(werkgebied_id)
    return {**await store.samenhang(werkgebied_id),
            "relaties": [r for r in rel["relaties"] if r["beoordeling"] == "akkoord"],
            "voorstellen": rel["voorstellen"]}


@router.get("/{begrip_id}")
async def get_begrip(werkgebied_id: str, begrip_id: str, vorm: Vorm = "kaart", actor: str = Depends(actieve_userid)):
    """De kaart; `vorm=stand` of `kort` zoals bij een wijziging (de kaart is ~40 kB met de koppelingen erin). Een uniek
    voorvoegsel van het id (minstens 6 tekens) mag ook (`store.volledig_begrip_id`)."""
    begrip_id = await store.volledig_begrip_id(werkgebied_id, begrip_id)
    return _in_vorm(await store.haal(werkgebied_id, begrip_id), vorm)


@router.patch("/{begrip_id}")
async def patch_begrip(werkgebied_id: str, begrip_id: str, req: BegripWijziging, vorm: Vorm = "kaart",
                       actor: str = Depends(actieve_userid)):
    return _in_vorm(await store.wijzig(werkgebied_id, begrip_id, req, actor), vorm)


@router.delete("/{begrip_id}")
async def delete_begrip(werkgebied_id: str, begrip_id: str, verwachte_revisie: int = Query(ge=1),
                        actor: str = Depends(actieve_userid)):
    return await store.verwijder(werkgebied_id, begrip_id, verwachte_revisie, actor)


@router.post("/{begrip_id}/koppelingen")
async def post_koppelingen(werkgebied_id: str, begrip_id: str, req: KoppelInvoer,
                           actor: str = Depends(actieve_userid)):
    await store.haal(werkgebied_id, begrip_id)          # 404 vóór de graaf wordt gevraagd
    return await store.koppel(await werkgebied_store.haal(werkgebied_id), begrip_id, req, actor, resolve_bron)


@router.post("/{begrip_id}/koppelingen/beoordelen")
async def post_koppelingen_beoordelen(werkgebied_id: str, begrip_id: str, req: KoppelBeoordelingen,
                                      actor: str = Depends(actieve_userid)):
    """Dezelfde beoordeling op meer koppelingen, in één revisie: alles of niets."""
    return await store.beoordeel_koppelingen(werkgebied_id, begrip_id, req, actor)


@router.patch("/{begrip_id}/koppelingen/{koppeling_id}")
async def patch_koppeling(werkgebied_id: str, begrip_id: str, koppeling_id: str, req: KoppelWijziging,
                          actor: str = Depends(actieve_userid)):
    return await store.wijzig_koppeling(werkgebied_id, begrip_id, koppeling_id, req, actor)


@router.delete("/{begrip_id}/koppelingen/{koppeling_id}")
async def delete_koppeling(werkgebied_id: str, begrip_id: str, koppeling_id: str,
                           verwachte_revisie: int = Query(ge=1), actor: str = Depends(actieve_userid)):
    return await store.ontkoppel(werkgebied_id, begrip_id, koppeling_id, verwachte_revisie, actor)


@router.post("/{begrip_id}/accorderen")
async def post_accorderen(werkgebied_id: str, begrip_id: str, req: Accordering, vorm: Vorm = "kaart",
                          actor: str = Depends(actieve_userid)):
    return _in_vorm(await store.accordeer(werkgebied_id, begrip_id, req.verwachte_revisie, req.reden, actor), vorm)


@router.post("/{begrip_id}/valideren")
async def post_valideren(werkgebied_id: str, begrip_id: str, req: Validatie, vorm: Vorm = "kaart",
                         actor: str = Depends(actieve_userid)):
    """De stempel *gevalideerd* op een geaccordeerd begrip (V3, G6): na een naspeling of een review, met de hand."""
    return _in_vorm(await store.valideer(werkgebied_id, begrip_id, req, actor), vorm)


@router.post("/{begrip_id}/heropenen")
async def post_heropenen(werkgebied_id: str, begrip_id: str, req: Revisie, vorm: Vorm = "kaart",
                         actor: str = Depends(actieve_userid)):
    return _in_vorm(await store.heropen(werkgebied_id, begrip_id, req.verwachte_revisie, actor), vorm)


@router.post("/{begrip_id}/generiek-maken")
async def post_generiek_maken(werkgebied_id: str, begrip_id: str, req: Revisie, actor: str = Depends(actieve_userid)):
    """Het begrip naar het generieke kader (ADR-006). Alleen geaccordeerd; dezelfde term geeft 409 `al_generiek`."""
    return await store.generiek_maken(werkgebied_id, begrip_id, req.verwachte_revisie, actor)


@router.get("/{begrip_id}/revisies")
async def get_revisies(werkgebied_id: str, begrip_id: str, limit: int = Query(100, ge=1, le=500),
                       actor: str = Depends(actieve_userid)):
    begrip_id = await store.volledig_begrip_id(werkgebied_id, begrip_id)
    return {"revisies": await store.revisies(werkgebied_id, begrip_id, limit)}
