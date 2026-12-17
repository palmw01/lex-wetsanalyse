"""Eigen documenten (ADR-019, fase 1): de routes `/v1/documenten/*` en `/v1/admin/documenten/*`.

Achter de proefvlag `DOCUMENTEN` (D10; standaard uit, alleen op acceptatie aan, met een poort-guard): zonder de vlag
geven alle routes 404, behalve `GET /v1/documenten/stand` (`{aan: false}`), zodat de werkplek weet of de paperclip er is.

De gebruikersroutes zijn per gebruiker gescopet zoals `/v1/gesprekken/*`: het privédocument van een ander is een 404. Een
document dat in een werkgebied gedeeld is (`PUT /{id}/werkgebied`, plan fase 5, 5e), leest iedere gebruiker; delen, privé
maken en verwijderen doet alleen wie het uploadde (403 voor een ander). De beheerroutes geven alleen metadata (K9); verwijderen vraagt een beheerder met 2FA; een reden is optioneel. De store
(`documenten_store.py`) toetst en bewaart; deze router leest alleen het verzoek.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import document_verwijzingen as verwijzingen
from . import documenten_store as store
from .agent_toegang import AGENT_CLIENT
from .auth import require_admin, require_client
from .config import get_settings
from .routers.admin import beheerder_met_2fa
from .routers.auth import actieve_userid

router = APIRouter(prefix="/documenten", tags=["documenten"], dependencies=[Depends(require_client)])


def vereis_aan() -> None:
    """Zonder de vlag bestaan de documenten niet (D10)."""
    if not get_settings().documenten:
        raise HTTPException(404, "Eigen documenten staan op deze omgeving niet aan.")


AAN = [Depends(vereis_aan)]
#: Opschonen na verwijderen (D8.2): systeemwerk van graph-qa, zonder gebruiker en zonder inhoud, dus een eigen domein
#: buiten `documenten` (dat per gebruiker gescopet is).
opschoning_router = APIRouter(prefix="/opschoning/documenten", tags=["documenten"], dependencies=[Depends(require_client)])
admin_router = APIRouter(prefix="/admin/documenten", tags=["admin"],
                         dependencies=[Depends(require_admin), Depends(vereis_aan)])


class BeleidIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_mb: int | None = None
    max_paginas: int | None = None
    max_per_gesprek: int | None = None
    max_per_gebruiker: int | None = None
    max_mb_per_gebruiker: int | None = None
    bewaardagen: int | None = None
    max_kennisbank: int | None = None
    max_mb_kennisbank: int | None = None


def _mimetype(request: Request) -> str:
    return request.headers.get("content-type", "").split(";", 1)[0].strip().lower()


async def lees_body(request: Request, eigenaar: str, bestandsnaam: str, *, actor: str | None = None,
                    rol: str = "gebruiker") -> bytes:
    """Het bestand uit de body, hoogstens de grens uit het beleid plus één byte; daarboven 413 (met een auditregel, met
    `actor` en `rol` als wie het deed: bij de kennisbank de beheerder)."""
    regels = await store.beleid()
    grens = regels["max_mb"] * 1024 * 1024
    te_groot = f"Het bestand is groter dan {regels['max_mb']} MB."
    lengte = request.headers.get("content-length", "")
    if lengte.isdigit() and int(lengte) > grens:
        raise await store.weiger_vooraf(eigenaar, bestandsnaam, 413, "grootte", te_groot, actor=actor, rol=rol,
                                        grootte=int(lengte))
    inhoud = bytearray()
    async for stuk in request.stream():
        inhoud += stuk
        if len(inhoud) > grens:
            raise await store.weiger_vooraf(eigenaar, bestandsnaam, 413, "grootte", te_groot, actor=actor, rol=rol)
    return bytes(inhoud)


@router.get("/stand")
async def stand(_userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """Of eigen documenten aanstaan, en de limieten die de werkplek vooraf toont."""
    if not get_settings().documenten:
        return {"aan": False}
    return {"aan": True, "formaten": store.FORMATEN, "beleid": await store.beleid()}


@router.get("", dependencies=AAN)
async def lijst(gesprek_id: str | None = Query(default=None, max_length=64),
               werkgebied_id: str | None = Query(default=None, min_length=1, max_length=64),
               met_werkgebied: bool = False, met_verwijderd: bool = False,
               userid: str = Depends(actieve_userid)) -> list[dict[str, Any]]:
    """De eigen documenten (*Mijn documenten*); met `gesprek_id` die bij één gesprek (D9), en met `met_werkgebied` ook
    die gedeeld zijn in het werkgebied van het gesprek (de bijlagen van een beurt); met `werkgebied_id` die gedeeld zijn
    in dat werkgebied (5e)."""
    if gesprek_id is not None and werkgebied_id is not None:
        raise HTTPException(422, {"melding": "Kies `gesprek_id` of `werkgebied_id`, niet allebei."})
    return await store.lijst(userid, gesprek_id=gesprek_id, werkgebied_id=werkgebied_id,
                             met_werkgebied=met_werkgebied, met_verwijderd=met_verwijderd)


@router.post("", status_code=202, dependencies=AAN)
async def upload(request: Request, background: BackgroundTasks,
                 bestandsnaam: str = Query(min_length=1, max_length=255),
                 titel: str | None = Query(default=None, max_length=300),
                 werkgebied_id: str | None = Query(default=None, min_length=1, max_length=64),
                 userid: str = Depends(actieve_userid)):
    """Het bestand is de body (geen multipart), met het type in `Content-Type`. De api leest hoogstens de grens uit het
    beleid plus één byte; daarboven 413. Een nieuw document komt terug met status `ontvangen` (202) en wordt na het
    antwoord verwerkt; een dubbel geeft het bestaande document (200, `bestond: true`). Met `werkgebied_id` wordt het
    meteen in dat werkgebied gedeeld (5e); een onbekend werkgebied is een 404 vóór er iets bewaard is."""
    if werkgebied_id is not None:
        await store.bestaat_werkgebied(werkgebied_id)
    inhoud = await lees_body(request, userid, bestandsnaam)
    # Delen in dezelfde transactie als bewaren (AD6): lukt delen niet, dan blijft er geen privédocument achter.
    document, nieuw = await store.ontvang(userid, bestandsnaam, _mimetype(request), inhoud, titel,
                                          werkgebied_id=werkgebied_id)
    if not nieuw:
        return JSONResponse(document, status_code=200)
    background.add_task(store.verwerk, document["id"], get_settings().documenten_extractie_timeout_s)
    return document


@router.get("/zoek", dependencies=AAN)
async def zoek(q: str = Query(min_length=1, max_length=500),
               document: list[str] | None = Query(default=None, max_length=store.MAX_ZOEKTREFFERS),
               limiet: int = Query(default=10, ge=1, le=store.MAX_ZOEKTREFFERS),
               kennisbank: bool = False,
               peildatum: date | None = None,
               userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """Fulltext in de eigen documenten (D3), in de genoemde (`document`, herhaalbaar), of met `kennisbank` in de geldende
    stukken van de kennisbank (5f). Met `kennisbank` en `peildatum` ook een ingetrokken versie die toen gold, en elke
    treffer met `op_peildatum` (ADR-020 §7)."""
    return await store.zoek(userid, q, document, limiet, kennisbank=kennisbank,
                            peildatum=peildatum.isoformat() if peildatum else "")


@router.get("/noemt", dependencies=AAN)
async def noemt(bepaling: str = Query(min_length=12, max_length=300, pattern=verwijzingen.BEPALING.pattern),
                document: list[str] | None = Query(default=None, max_length=store.MAX_ZOEKTREFFERS),
                limiet: int = Query(default=10, ge=1, le=verwijzingen.MAX_PASSAGES),
                kennisbank: bool = False,
                userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """De passages die een bepaling noemen (plan kennis-retrieval X1b, *noemt* andersom): in de genoemde documenten
    (`document`, herhaalbaar), in de eigen, of met `kennisbank` in de geldende stukken van de kennisbank. `bepaling` is
    een bronnode (`urn:bwb:BWBR…:artikel:25`); een deel eronder telt mee."""
    if not verwijzingen.BEPALING.fullmatch(bepaling):
        raise HTTPException(422, {"melding": "Geef een bepaling als urn:bwb:BWBR…(:artikel:…)."})
    return await store.passages_die_noemen(userid, bepaling, document, limiet, kennisbank=kennisbank)


class OpschoningKlaar(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: Wat graph-qa opschoonde, zonder inhoud: aantallen per plek.
    telling: dict[str, int] = {}


def _alleen_graph_qa(client: str) -> None:
    if client != AGENT_CLIENT:
        raise HTTPException(403, {"melding": "Alleen graph-qa schoont zijn eigen gesprekken op."})


@opschoning_router.get("", dependencies=AAN)
async def opschoning(limiet: int = Query(default=50, ge=1, le=200),
                     client: str = Depends(require_client)) -> dict[str, Any]:
    """De open opdrachten om een gesprek op te schonen na het verwijderen van een document (D8.2): voor graph-qa, dat ze
    in zijn checkpoints en events uitvoert. Zonder inhoud."""
    _alleen_graph_qa(client)
    return {"opdrachten": await store.open_opschoning(limiet)}


@opschoning_router.post("/{opdracht_id}/klaar", dependencies=AAN)
async def opschoning_klaar(body: OpschoningKlaar, opdracht_id: int = Path(ge=1, le=2_147_483_647),
                           client: str = Depends(require_client)) -> dict[str, Any]:
    """graph-qa meldt een opdracht af, met wat het opschoonde. Nog eens afmelden is gelijk."""
    _alleen_graph_qa(client)
    return await store.opschoning_klaar(opdracht_id, body.telling)


@router.get("/{document_id}", dependencies=AAN)
async def lees(document_id: str, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """De status van één document; een verwijderd document is een grafsteen zonder inhoud."""
    return await store.lees(document_id, userid)


@router.get("/{document_id}/paginas", dependencies=AAN)
async def paginas(document_id: str, van: int = Query(default=1, ge=1, le=100_000),
                  tot: int | None = Query(default=None, ge=1, le=100_000),
                  userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """De canonieke tekst per pagina, met `teksthash` en `masker` (hoogstens 50 pagina's per verzoek)."""
    if tot is not None and tot < van:
        raise HTTPException(422, {"melding": "`tot` ligt voor `van`."})
    return await store.paginas(document_id, userid, van, tot)


@router.get("/{document_id}/paginas/{nummer}/beeld", dependencies=AAN)
async def paginabeeld(document_id: str, nummer: int = Path(ge=1, le=100_000),
                      userid: str = Depends(actieve_userid)) -> Response:
    """Het beeld van één pagina als PNG (ADR-019 fase 6): voor Lex, om een tabel of schema in een afbeelding te lezen.
    Gerenderd in een eigen proces; nooit een vindplaats."""
    png = await store.paginabeeld(document_id, userid, nummer)
    return Response(png, media_type="image/png", headers={"X-Content-Type-Options": "nosniff",
                                                          "Cache-Control": "private, no-store"})


@router.get("/{document_id}/bestand", dependencies=AAN)
async def bestand(document_id: str, userid: str = Depends(actieve_userid)) -> Response:
    """Het origineel, altijd als bijlage met een vast type (D6.6): de browser voert het nooit zelf uit."""
    inhoud, naam, mimetype = await store.bestand(document_id, userid)
    veilig = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in naam) or "document"
    return Response(inhoud, media_type=mimetype, headers={
        "Content-Disposition": f'attachment; filename="{veilig}"', "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store"})


@router.put("/{document_id}/gesprekken/{gesprek_id}", dependencies=AAN)
async def koppel(document_id: str, gesprek_id: str, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    return await store.koppel(document_id, gesprek_id, userid)


@router.delete("/{document_id}/gesprekken/{gesprek_id}", dependencies=AAN)
async def ontkoppel(document_id: str, gesprek_id: str, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    return await store.ontkoppel(document_id, gesprek_id, userid)


class Delen(BaseModel):
    model_config = ConfigDict(extra="forbid")
    werkgebied_id: str = Field(min_length=1, max_length=64)


@router.put("/{document_id}/werkgebied", dependencies=AAN)
async def deel(document_id: str, body: Delen, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """Deel een eigen document in een werkgebied: iedere gebruiker van Lex kan het daarna lezen (5e, F5)."""
    return await store.deel(document_id, userid, body.werkgebied_id)


@router.delete("/{document_id}/werkgebied", dependencies=AAN)
async def maak_prive(document_id: str, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """Een gedeeld document weer privé; de gesprekken van anderen verliezen het."""
    return await store.maak_prive(document_id, userid)


@router.delete("/{document_id}", dependencies=AAN)
async def verwijder(document_id: str, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """Echt verwijderen (D8): de inhoud gaat weg, een grafsteen blijft. Niet ongedaan te maken."""
    return await store.verwijder(document_id, userid, eigenaar=userid)


# --- beheer: alleen metadata (K9) ---------------------------------------------------------------------------------

@admin_router.get("")
async def beheer_lijst(eigenaar: str | None = Query(default=None, max_length=64),
                       status: str | None = Query(default=None, max_length=16)) -> dict[str, Any]:
    return await store.beheer_lijst(eigenaar, status)


@admin_router.get("/audit")
async def beheer_audit(eigenaar: str | None = Query(default=None, max_length=64),
                       actie: str | None = Query(default=None, max_length=16),
                       document_id: str | None = Query(default=None, max_length=64),
                       limit: int = Query(default=200, ge=1, le=1000)) -> list[dict[str, Any]]:
    return await store.beheer_audit(eigenaar, actie, document_id, limit)


@admin_router.get("/instellingen")
async def instellingen() -> dict[str, Any]:
    return {"beleid": await store.beleid(), "standaard": store.BELEID, "maximum": store.BELEID_MAX}


@admin_router.put("/instellingen")
async def zet_instellingen(body: BeleidIn, door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    waarden = {k: v for k, v in body.model_dump().items() if v is not None}
    return {"beleid": await store.zet_beleid(waarden, door)}


@admin_router.delete("")
async def beheer_verwijder_van(eigenaar: str = Query(min_length=1, max_length=64),
                               reden: str = Query("", max_length=500),
                               door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    """Alles van één gebruiker (bij vertrek); de reden is optioneel."""
    return await store.verwijder_alles_van(eigenaar, door, reden)


@admin_router.delete("/{document_id}")
async def beheer_verwijder(document_id: str, reden: str = Query("", max_length=500),
                           door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    return await store.verwijder(document_id, door, rol="beheerder", reden=reden)
