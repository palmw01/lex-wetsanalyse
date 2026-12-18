"""De voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6), onder `/v1/werkgebieden/{id}/regels/voorstellen`.
Gedeeld zoals de regels; elke route vraagt een actieve gebruiker.

`POST ""` is van graph-qa: alleen het agent-token legt een voorstel vast (de webapp krijgt 403), en dat token komt nooit
bij `…/overnemen` of `…/afwijzen` (`agent_toegang.TOEGESTAAN`). De router staat in `main.py` vóór die van de regels,
anders leest `GET /regels/{regel_id}` "voorstellen" als een regel-id. `…/uitvoerbegrip` (*Begrip maken*) is van de
jurist, net als overnemen en afwijzen."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from . import regel_voorstellen_store as store, werkgebied_store
from .agent_toegang import AGENT_CLIENT
from .auth import huidige_client, require_client
from .regel_voorstellen_contracts import Afwijzing, Overname, UitvoerBegripInvoer, VoorstelInvoer
from .routers.auth import actieve_userid
from .werkgebieden import resolve_bron

router = APIRouter(prefix="/werkgebieden/{werkgebied_id}/regels/voorstellen", tags=["regel-voorstellen"],
                   dependencies=[Depends(require_client)])


@router.get("")
async def get_voorstellen(werkgebied_id: str, alle: bool = False, actor: str = Depends(actieve_userid)):
    return {"voorstellen": await store.lijst(werkgebied_id, alle=alle)}


@router.post("")
async def post_voorstel(werkgebied_id: str, req: VoorstelInvoer, response: Response,
                        actor: str = Depends(actieve_userid)):
    """Een kaartje van Lex. Alleen het agent-token (zonder auth, lokaal en in tests, is de client `anonymous`)."""
    if huidige_client.get() not in (AGENT_CLIENT, "anonymous"):
        raise HTTPException(403, {"fout": "alleen_lex", "melding": "Alleen Lex legt een regelvoorstel neer."})
    voorstel, nieuw = await store.leg_vast(werkgebied_id, req)
    response.status_code = 201 if nieuw else 200
    return {**voorstel, "nieuw": nieuw}


@router.post("/{voorstel_id}/overnemen")
async def post_overnemen(werkgebied_id: str, voorstel_id: str, req: Overname | None = None,
                         actor: str = Depends(actieve_userid)):
    """*Regel maken* met het voorstel: `{voorstel, regel, concept_overgenomen, melding}`."""
    return await store.overnemen(await werkgebied_store.haal(werkgebied_id), voorstel_id, req or Overname(), actor,
                                 resolve_bron)


@router.post("/{voorstel_id}/afwijzen")
async def post_afwijzen(werkgebied_id: str, voorstel_id: str, req: Afwijzing | None = None,
                        actor: str = Depends(actieve_userid)):
    """*Niet nu*."""
    return await store.afwijzen(werkgebied_id, voorstel_id, req or Afwijzing(), actor)


@router.post("/{voorstel_id}/uitvoerbegrip")
async def post_uitvoerbegrip(werkgebied_id: str, voorstel_id: str, req: UitvoerBegripInvoer,
                             actor: str = Depends(actieve_userid)):
    """*Begrip maken*: het begrip van de uitvoer op de passage van de bron; het kaartje rust er daarna op.
    `{voorstel, begrip, begrip_nieuw}`."""
    return await store.uitvoerbegrip(await werkgebied_store.haal(werkgebied_id), voorstel_id, req, actor, resolve_bron)
