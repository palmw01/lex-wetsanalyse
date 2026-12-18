"""Open-punten-API (L-X-1, ADR-018 §6), onder `/v1/werkgebieden/{id}/open-punten`.

Gedeeld zoals de regels; elke route vraagt een actieve gebruiker, die als actor in de revisies en de audit komt. Lex
leest de open punten mee in het werkgebied (`GET /v1/werkgebieden/{id}`, veld `open_punten`). Het agent-token mag
alleen een punt vastleggen (`POST …/open-punten`) en een lezing onderbouwen (`POST …/{punt}/onderbouwing`, G12): dat
voegt toe en beslist niets. Het besluit (`…/besluit`) is één route voor elke plek waar de jurist kiest: de regelkaart,
de begripskaart, een markering of de keuzekaart in het gesprek; die staat niet in `agent_toegang.TOEGESTAAN`.
Stijl C: de store gooit de fouten, de router is dun.
"""
from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from . import bestandsnaam, open_punt_store as store, werkgebied_export
from .agent_toegang import AGENT_CLIENT
from .auth import huidige_client, require_client
from .open_punt_contracts import Besluit, Omhangen, OnderbouwingInvoer, OpenPuntAanmaak, OpenPuntWijziging, Soort, Status
from .routers.auth import actieve_userid

router = APIRouter(prefix="/werkgebieden/{werkgebied_id}", tags=["open punten"],
                   dependencies=[Depends(require_client)])

Aanhaking = Literal["regel", "geval", "markering", "begrip", "deelvraag", "werkgebied", "stap"]


@router.get("/open-punten")
async def get_lijst(werkgebied_id: str, status: Status | None = None, soort: Soort | None = None,
                    aan: Aanhaking | None = Query(None, description="waar het aan hangt: soort, met `aan_id`"),
                    aan_id: str | None = None,
                    regel_id: str | None = Query(None, description="kort voor `aan=regel&aan_id=…`"),
                    geadresseerde: Literal["beleid", "wetgever", "intern"] | None = Query(
                        None, description="aan wie het punt gaat (afgeleid, `open_punt_store.geadresseerde_van`)"),
                    labels: bool = Query(False, description="elke aanhaking krijgt `label`: waar het punt aan hangt, leesbaar"),
                    actor: str = Depends(actieve_userid)):
    if regel_id:
        if aan and (aan, aan_id) != ("regel", regel_id):
            raise HTTPException(422, {"fout": "aanhaking", "melding": "Geef `regel_id`, of `aan` met `aan_id`."})
        aan, aan_id = "regel", regel_id
    if bool(aan) != bool(aan_id):
        raise HTTPException(422, {"fout": "aanhaking", "melding": "Geef `aan` en `aan_id` samen."})
    hangt_aan = ("regel" if aan == "geval" else aan, aan_id) if aan and aan_id else None
    punten = await store.lijst(werkgebied_id, status=status.value if status else None,
                               soort=soort.value if soort else None, hangt_aan=hangt_aan, geadresseerde=geadresseerde)
    if labels:
        # De lijst van het werkgebied (G1) toont waar elk punt aan hangt; uit Postgres, zonder graaf.
        namen = await store.aanhaking_labels(werkgebied_id, punten)
        for p in punten:
            for a in p["inhoud"].get("hangt_aan", []):
                a["label"] = namen.get((a["soort"], a["id"], a.get("geval", "")), "")
    return {"open_punten": punten}


@router.get("/open-punten/export")
async def get_export(werkgebied_id: str, geadresseerde: Literal["beleid", "wetgever"],
                     formaat: Literal["md", "pdf", "json"] = "md", actor: str = Depends(actieve_userid)):
    """Vóór `/open-punten/{punt_id}`. De besloten punten voor het beleid of de wetgever als eigen document (G2), zonder
    graaf; wat voor die geadresseerde nog open staat, wordt geteld."""
    o = await werkgebied_export.oplevering(werkgebied_id, geadresseerde, actor)
    body = await asyncio.to_thread(werkgebied_export.oplevering_export, o, formaat)
    soort = {"md": "text/markdown; charset=utf-8", "json": "application/json"}.get(formaat, "application/pdf")
    return bestandsnaam.download(body, soort, werkgebied_export.oplevering_bestandsnaam(o, formaat))


@router.post("/open-punten", status_code=201)
async def post_punt(werkgebied_id: str, req: OpenPuntAanmaak, actor: str = Depends(actieve_userid)):
    if huidige_client.get() == AGENT_CLIENT and req.herkomst != "lex":
        # Wat Lex vastlegt, heet zo (zoals bij scenario's en regels): een punt van de jurist maakt het agent-token niet.
        raise HTTPException(403, {"fout": "herkomst", "melding": "Lex maakt alleen een open punt met herkomst lex."})
    return await store.maak(werkgebied_id, req, actor)


@router.get("/open-punten/{punt_id}")
async def get_punt(werkgebied_id: str, punt_id: str, actor: str = Depends(actieve_userid)):
    return await store.haal(werkgebied_id, punt_id)


@router.patch("/open-punten/{punt_id}")
async def patch_punt(werkgebied_id: str, punt_id: str, req: OpenPuntWijziging, actor: str = Depends(actieve_userid)):
    return await store.wijzig(werkgebied_id, punt_id, req, actor)


@router.post("/open-punten/{punt_id}/besluit")
async def post_besluit(werkgebied_id: str, punt_id: str, req: Besluit, actor: str = Depends(actieve_userid)):
    return await store.besluit(werkgebied_id, punt_id, req, actor)


@router.post("/open-punten/{punt_id}/onderbouwing")
async def post_onderbouwing(werkgebied_id: str, punt_id: str, req: OnderbouwingInvoer,
                            actor: str = Depends(actieve_userid)):
    """Bronnen met hun letterlijke passage bij een lezing, of bij het punt (G12). Alleen toevoegen: de keuze, de status
    en `te_toetsen` blijven staan. Wie het vond, zegt het token: `lex` bij het agent-token, anders `jurist`."""
    door = "lex" if huidige_client.get() == AGENT_CLIENT else "jurist"
    return await store.onderbouw(werkgebied_id, punt_id, req, actor, door)


@router.post("/open-punten/{punt_id}/omhangen")
async def post_omhangen(werkgebied_id: str, punt_id: str, req: Omhangen, actor: str = Depends(actieve_userid)):
    """Alleen waar het punt aan hangt (A2): na een vervanging naar de opvolger, zonder de rest van de inhoud."""
    return await store.omhang(werkgebied_id, punt_id, req, actor)


@router.delete("/open-punten/{punt_id}")
async def delete_punt(werkgebied_id: str, punt_id: str, verwachte_revisie: int = Query(ge=1),
                      reden: str = Query("", max_length=2000, description="optioneel; staat in de audit"),
                      actor: str = Depends(actieve_userid)):
    return await store.verwijder(werkgebied_id, punt_id, verwachte_revisie, actor, reden)


@router.get("/open-punten/{punt_id}/revisies")
async def get_revisies(werkgebied_id: str, punt_id: str, limit: int = Query(100, ge=1, le=500),
                       actor: str = Depends(actieve_userid)):
    return {"revisies": await store.revisies(werkgebied_id, punt_id, limit)}
