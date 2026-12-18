"""Afleidingsregels-API (activiteit 3b, ADR-018, ADR-021), onder `/v1/werkgebieden/{id}/regels` en `…/parameterwaarden`.
Gedeeld zoals de begrippen; elke route vraagt een actieve gebruiker, die als actor in de revisies en de audit komt.
Stijl C: de store gooit de fouten, de router is dun."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from . import regel_store as store, weergavestatus, werkgebied_store
from .agent_toegang import AGENT_CLIENT
from .auth import huidige_client, require_client
from .regel_contracts import (
    Accordering, Afwijzing, NieuweVersie, ParameterWaardeInvoer, PassagesBeoordelen, PassagesKoppelen, RegelAanmaak, RegelMaken,
    RegelWijziging, Revisie, VoorbeeldBeoordeling,
)
from .routers.auth import actieve_userid
from .werkgebieden import resolve_bron

router = APIRouter(prefix="/werkgebieden/{werkgebied_id}", tags=["afleidingsregels"],
                   dependencies=[Depends(require_client)])
#: De regels over werkgebieden heen, alleen lezen: het overzicht in de zijbalk (zoals `GET /v1/begrippen`).
overzicht_router = APIRouter(prefix="/regels", tags=["afleidingsregels"], dependencies=[Depends(require_client)])

RegelStatusFilter = Literal["concept", "geaccordeerd", "afgewezen", "vervangen"]
#: `kort` (of `stand`, de naam bij de begrippen): alleen de stand (revisie, status, poort, signalen; bij een passage ook
#: die passage). De standaard blijft de kaart, want de werkplek leest die.
Vorm = Literal["volledig", "kort", "stand"]


def _vorm(regel: dict, vorm: str) -> dict:
    return store.kort(regel) if vorm in ("kort", "stand") else regel


@overzicht_router.get("")
async def get_overzicht(q: str = Query("", max_length=200), status: list[RegelStatusFilter] = Query(default=[]),
                        werkgebied_id: str | None = Query(None, max_length=64), mijn: bool = False,
                        stand: weergavestatus.Status | None = None, actor: str = Depends(actieve_userid)):
    return await store.overzicht(q, list(status), werkgebied_id, actor if mijn else None, stand)


@router.get("/regels")
async def get_lijst(werkgebied_id: str, vorm: Vorm = "volledig", actor: str = Depends(actieve_userid)):
    return {"regels": [_vorm(r, vorm) for r in await store.lijst(werkgebied_id)]}


@router.post("/regels", status_code=201)
async def post_regel(werkgebied_id: str, req: RegelMaken | RegelAanmaak, vorm: Vorm = "volledig",
                     actor: str = Depends(actieve_userid)):
    """*Regel maken* (`RegelMaken`): het regelbegrip en een regel met één leeg geval. Met een hele inhoud
    (`RegelAanmaak`) legt de import een regel in één keer vast."""
    _geen_agent()
    werkgebied = await werkgebied_store.haal(werkgebied_id)
    if isinstance(req, RegelMaken):
        soort = req.soort.value if req.soort else None
        return _vorm(await store.maak_leeg(werkgebied, req.uitvoer_begrip_id, soort, req.element_ids, actor,
                                           resolve_bron, naam=req.naam, herkomst=req.herkomst), vorm)
    return _vorm(await store.maak(werkgebied, req, actor, resolve_bron), vorm)


def _geen_agent() -> None:
    """Lex schrijft geen regel (ADR-021 §7): hij stelt alleen voor, en de jurist maakt de regel. Het agent-token krijgt
    hier een 403, ook als de route in `agent_toegang.TOEGESTAAN` staat."""
    if huidige_client.get() == AGENT_CLIENT:
        raise HTTPException(403, {"fout": "alleen_voorstellen",
                                  "melding": "Lex maakt geen regel: hij stelt een regel voor, en de jurist maakt hem."})


# Vóór `/regels/{regel_id}`, anders leest de router "hierarchie" als een regel-id.
@router.get("/regels/hierarchie")
async def get_hierarchie(werkgebied_id: str, actor: str = Depends(actieve_userid)):
    """De afleidingshiërarchie, afgeleid: pijlen, de volgorde van onder naar boven, basisgegevens en signalen."""
    return await store.hierarchie(werkgebied_id)


@router.get("/regels/{regel_id}")
async def get_regel(werkgebied_id: str, regel_id: str, vorm: Vorm = "volledig", actor: str = Depends(actieve_userid)):
    return _vorm(await store.haal(werkgebied_id, regel_id), vorm)


@router.get("/regels/{regel_id}/poort")
async def get_poort(werkgebied_id: str, regel_id: str, actor: str = Depends(actieve_userid)):
    """Wat er openstaat voor accorderen, zonder de kaart: de stand, de poort en de signalen."""
    return store.stand(await store.haal(werkgebied_id, regel_id))


@router.get("/regels/{regel_id}/voorbeelden")
async def get_voorbeelden(werkgebied_id: str, regel_id: str, actor: str = Depends(actieve_userid)):
    """De voorbeelden smal, met hun nummer voor `…/voorbeelden/{nr}/oordeel` en de voorspelling van Lex."""
    regel = await store.haal(werkgebied_id, regel_id)
    return {"id": regel["id"], "revisie": regel["revisie"], "status": regel["status"],
            "voorbeelden": store.smalle_voorbeelden(regel)}


@router.get("/regels/{regel_id}/passages")
async def get_passages(werkgebied_id: str, regel_id: str, actor: str = Depends(actieve_userid)):
    """De passages van een regel, met hun beoordeling en de weg naar de wettekst."""
    regel = await store.haal(werkgebied_id, regel_id)
    return {"id": regel["id"], "revisie": regel["revisie"], "status": regel["status"], "passages": regel["passages"]}


@router.patch("/regels/{regel_id}")
async def patch_regel(werkgebied_id: str, regel_id: str, req: RegelWijziging, vorm: Vorm = "volledig",
                      actor: str = Depends(actieve_userid)):
    """Wijzigt alleen de meegestuurde velden; `naam` hernoemt het regelbegrip, `akkoord` houdt een geaccordeerde regel
    geaccordeerd als de poort het toelaat."""
    werkgebied = await werkgebied_store.haal(werkgebied_id)
    return _vorm(await store.wijzig(werkgebied, regel_id, req.verwachte_revisie, req.deel(), actor, naam=req.naam,
                                    akkoord=req.akkoord), vorm)


@router.post("/regels/{regel_id}/voorbeelden/{nr}/oordeel")
async def post_voorbeeld_oordeel(werkgebied_id: str, regel_id: str, nr: int, req: VoorbeeldBeoordeling,
                                 vorm: Vorm = "volledig", actor: str = Depends(actieve_userid)):
    """Het oordeel over voorbeeld `nr` (vanaf 1): open, ja of nee. De PATCH van de regel zet nooit een oordeel."""
    return _vorm(await store.beoordeel_voorbeeld(werkgebied_id, regel_id, nr, req, actor), vorm)


@router.delete("/regels/{regel_id}")
async def delete_regel(werkgebied_id: str, regel_id: str, verwachte_revisie: int = Query(ge=1),
                       actor: str = Depends(actieve_userid)):
    return await store.verwijder(werkgebied_id, regel_id, verwachte_revisie, actor)


@router.post("/regels/{regel_id}/passages")
async def post_passages(werkgebied_id: str, regel_id: str, req: PassagesKoppelen, vorm: Vorm = "volledig",
                        actor: str = Depends(actieve_userid)):
    """Passages koppelen (ADR-021 §6); met `akkoord` meteen beoordeeld."""
    return _vorm(await store.koppel_passages(await werkgebied_store.haal(werkgebied_id), regel_id, req, actor,
                                             resolve_bron), vorm)


@router.post("/regels/{regel_id}/passages/beoordelen")
async def post_passages_beoordelen(werkgebied_id: str, regel_id: str, req: PassagesBeoordelen, vorm: Vorm = "volledig",
                                   actor: str = Depends(actieve_userid)):
    """Dezelfde beoordeling op meer passages, in één revisie: alles of niets."""
    return _vorm(await store.beoordeel_passages(werkgebied_id, regel_id, req, actor), vorm)


@router.delete("/regels/{regel_id}/passages/{koppeling_id}")
async def delete_passage(werkgebied_id: str, regel_id: str, koppeling_id: str, verwachte_revisie: int = Query(ge=1),
                         vorm: Vorm = "volledig", actor: str = Depends(actieve_userid)):
    """Een passage ontkoppelen; de laatste geeft 409 `laatste_passage`."""
    return _vorm(await store.ontkoppel_passage(werkgebied_id, regel_id, koppeling_id, verwachte_revisie, actor), vorm)


@router.post("/regels/{regel_id}/accorderen")
async def post_accorderen(werkgebied_id: str, regel_id: str, req: Accordering, vorm: Vorm = "volledig",
                          actor: str = Depends(actieve_userid)):
    return _vorm(await store.accordeer(werkgebied_id, regel_id, req.verwachte_revisie, req.reden, actor), vorm)


@router.post("/regels/{regel_id}/heropenen")
async def post_heropenen(werkgebied_id: str, regel_id: str, req: Revisie, vorm: Vorm = "volledig",
                         actor: str = Depends(actieve_userid)):
    return _vorm(await store.heropen(werkgebied_id, regel_id, req.verwachte_revisie, actor), vorm)


@router.post("/regels/{regel_id}/afwijzen")
async def post_afwijzen(werkgebied_id: str, regel_id: str, req: Afwijzing, vorm: Vorm = "volledig",
                        actor: str = Depends(actieve_userid)):
    return _vorm(await store.wijs_af(werkgebied_id, regel_id, req, actor), vorm)


@router.post("/regels/{regel_id}/nieuwe-versie", status_code=201)
async def post_nieuwe_versie(werkgebied_id: str, regel_id: str, req: NieuweVersie, vorm: Vorm = "volledig",
                             actor: str = Depends(actieve_userid)):
    """Een opvolger met een kopie van inhoud en passages, in één transactie; deze regel wordt vervangen. Geeft de
    opvolger."""
    _geen_agent()
    return _vorm(await store.nieuwe_versie(werkgebied_id, regel_id, req.verwachte_revisie, req.reden, actor), vorm)


@router.get("/regels/{regel_id}/revisies")
async def get_revisies(werkgebied_id: str, regel_id: str, limit: int = Query(100, ge=1, le=500),
                       vorm: Vorm = "volledig", actor: str = Depends(actieve_userid)):
    """`?vorm=kort` (of `stand`): zonder de inhoud per revisie."""
    return {"revisies": await store.revisies(werkgebied_id, regel_id, limit, kort=vorm in ("kort", "stand"))}


@router.get("/parameterwaarden")
async def get_parameterwaarden(werkgebied_id: str, actor: str = Depends(actieve_userid)):
    return {"parameterwaarden": await store.parameterwaarden(werkgebied_id)}


@router.post("/parameterwaarden", status_code=201)
async def post_parameterwaarde(werkgebied_id: str, req: ParameterWaardeInvoer, actor: str = Depends(actieve_userid)):
    return await store.voeg_parameterwaarde_toe(werkgebied_id, req, actor)


@router.delete("/parameterwaarden/{waarde_id}")
async def delete_parameterwaarde(werkgebied_id: str, waarde_id: str, actor: str = Depends(actieve_userid)):
    return await store.verwijder_parameterwaarde(werkgebied_id, waarde_id, actor)
