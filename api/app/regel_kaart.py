"""Lex werkt een regel uit (ADR-021 bijlage B, PR 7), onder `/v1/werkgebieden/{id}/regels/{regel_id}`: kaartruns en de
voorstellen per blok. Gedeeld zoals de regels; elke route vraagt een actieve gebruiker.

`…/kaart-runs` (POST), `…/kaart-runs/{run}` (GET met `invoer`), `…/loopt`, `…/mislukt` en `…/uitkomst` zijn ook voor
graph-qa (`agent_toegang.TOEGESTAAN`); overnemen en afwijzen zijn van de jurist: het agent-token krijgt er 403."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Response

from . import regel_kaart_store as store, werkgebied_store
from .auth import require_client
from .regel_kaart_contracts import KaartMislukt, KaartRunStart, KaartUitkomst, VoorstelAfwijzing, VoorstelOvername
from .routers.auth import actieve_userid

router = APIRouter(prefix="/werkgebieden/{werkgebied_id}/regels/{regel_id}", tags=["regel-kaart"],
                   dependencies=[Depends(require_client)])


@router.post("/kaart-runs")
async def post_run(werkgebied_id: str, regel_id: str, req: KaartRunStart, response: Response,
                   actor: str = Depends(actieve_userid)):
    run, nieuw = await store.start(await werkgebied_store.haal(werkgebied_id), regel_id, req, actor)
    response.status_code = 201 if nieuw else 200
    return {**run, "nieuw": nieuw}


@router.get("/kaart-runs/{run_id}")
async def get_run(werkgebied_id: str, regel_id: str, run_id: str, invoer: bool = False,
                  actor: str = Depends(actieve_userid)):
    return await store.haal_run(werkgebied_id, regel_id, run_id, met_invoer=invoer)


@router.post("/kaart-runs/{run_id}/loopt")
async def post_loopt(werkgebied_id: str, regel_id: str, run_id: str, actor: str = Depends(actieve_userid)):
    return await store.loopt(werkgebied_id, regel_id, run_id)


@router.post("/kaart-runs/{run_id}/mislukt")
async def post_mislukt(werkgebied_id: str, regel_id: str, run_id: str, req: KaartMislukt,
                       actor: str = Depends(actieve_userid)):
    return await store.mislukt(werkgebied_id, regel_id, run_id, req.reden)


@router.put("/kaart-runs/{run_id}/uitkomst")
async def put_uitkomst(werkgebied_id: str, regel_id: str, run_id: str, req: KaartUitkomst,
                       actor: str = Depends(actieve_userid)):
    return await store.zet_uitkomst(werkgebied_id, regel_id, run_id, req, actor)


@router.get("/kaart-voorstellen")
async def get_voorstellen(werkgebied_id: str, regel_id: str, status: Literal["open", "alle"] = "open",
                          actor: str = Depends(actieve_userid)):
    """De voorstellen van Lex bij deze regel, per actie de laatste run, en het budget voor de knoppen."""
    return {**await store.voorstellen(werkgebied_id, regel_id, status), "budget": await store.budget(actor)}


@router.post("/kaart-voorstellen/{voorstel_id}/overnemen")
async def post_overnemen(werkgebied_id: str, regel_id: str, voorstel_id: str, req: VoorstelOvername,
                         actor: str = Depends(actieve_userid)):
    """Het voorstel overnemen; geeft de regel."""
    return await store.overnemen(await werkgebied_store.haal(werkgebied_id), regel_id, voorstel_id, req, actor)


@router.post("/kaart-voorstellen/{voorstel_id}/afwijzen")
async def post_afwijzen(werkgebied_id: str, regel_id: str, voorstel_id: str, req: VoorstelAfwijzing,
                        actor: str = Depends(actieve_userid)):
    return await store.afwijzen(werkgebied_id, regel_id, voorstel_id, req.reden, actor)
