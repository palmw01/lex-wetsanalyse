"""De kennisbank (ADR-019 plan fase 5, 5f; spoor E herschreven op ADR-019, besluit F4 van 3 dec 2026).

Een stuk in de kennisbank is een document met scope `platform` in het documentdomein: dezelfde controle, extractie,
fulltext, tools en grounding als een eigen document, geen eigen tabellen en geen eigen pijplijn. Wat erbij komt:

- **de beheerder uploadt, iedereen leest** (E-D6). Uploaden, wijzigen en intrekken gaan via `/v1/admin/kennisbank`
  (admin-token plus een beheerder met 2FA, die in de audit staat). Lezen doet elke gebruiker langs de gewone routes
  (`/v1/documenten/{id}/paginas`, `…/bestand`, zoeken met `kennisbank=true`); de lijst staat op `GET /v1/kennisbank`.
  De eigenaar is `documenten_store.KENNISBANK`, geen gebruiker: niemand wijzigt of verwijdert een stuk langs de eigen
  routes (403 `kennisbank`);
- **versie, datum, geldigheid en soort** (E-D8), als kolommen op `documenten`. Een upload met `vervangt` is een nieuwe
  versie: zodra die klaar is, wordt de vorige ingetrokken, in dezelfde transactie (`documenten_store._vervang_versie`);
- **intrekken in plaats van wissen** (E-D8): de status `ingetrokken`, met wie, wanneer en waarom. De inhoud blijft, dus
  een oud citaat blijft te openen; Lex zoekt er niet meer in en koppelen kan niet meer. Echt verwijderen blijft de
  beheerroute van alle documenten, met een reden (een vergissing);
- **geen bewaartermijn**: een stuk verloopt niet (`ruim_op` en `_gebruikt` slaan de scope over);
- **een eigen limiet** (`max_kennisbank`, `max_mb_kennisbank` in het beleid): het origineel staat in Postgres (K5), en
  bij deze grens verhuist het naar Blob Storage.

Stijl D: router en store in één bestand; het SQL-werk dat met de eigen documenten gedeeld is, staat in
`documenten_store`.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from . import db
from . import document_verwijzingen as verwijzingen
from . import documenten_store as store
from .auth import require_admin, require_client
from .config import get_settings
from .documenten import AAN, _mimetype, lees_body, vereis_aan
from .routers.admin import beheerder_met_2fa
from .routers.auth import actieve_userid

router = APIRouter(prefix="/kennisbank", tags=["documenten"], dependencies=[Depends(require_client), *AAN])
admin_router = APIRouter(prefix="/admin/kennisbank", tags=["admin"],
                         dependencies=[Depends(require_admin), Depends(vereis_aan)])

Soort = Literal["beleid", "handleiding", "overig"]
#: De kolommen die de beheerder na het uploaden nog wijzigt (`PATCH`).
WIJZIGBAAR = ("titel", "versie", "datum", "geldig_vanaf", "geldig_tot", "soort", "kennis_eigenaar", "herbeoordelen_op")


def _iso(waarde: date | None) -> str:
    return waarde.isoformat() if waarde else ""


async def _stuk(conn, document_id: str, *, slot: bool = False):
    """Een stuk uit de kennisbank (ook ingetrokken of verwijderd), of 404."""
    d = db.documenten.c
    q = select(db.documenten).where(d.id == document_id, d.scope == store.PLATFORM)
    rij = (await conn.execute(q.with_for_update() if slot else q)).mappings().first()
    if rij is None:
        raise store._fout(404, "Onbekend stuk in de kennisbank.")
    return rij


async def lijst(*, met_ingetrokken: bool = False, peildatum: str = "", met_geweigerd: bool = False) -> list[dict[str, Any]]:
    """De stukken van de kennisbank, nieuwste upload eerst; zonder `met_ingetrokken` alleen wat geldt of nog verwerkt
    wordt. Een geweigerde upload alleen met `met_geweigerd` (de beheerder, AD14): voor iedereen is het geen stuk. Elk stuk noemt de versie die het verving (`vervangen_door`), en hoeveel wetsverwijzingen het noemt en hoeveel
    daarvan niet meer kloppen (`verwijzingen`: vervallen of vernummerd, X1c; `getoetst` False als de graaf nog niet te
    bereiken was).

    Met `peildatum` (ADR-020 §7) ook een ingetrokken versie die op die datum gold (`store.toen_geldig`), en elk stuk met
    `op_peildatum`: een stuk dat toen niet gold staat erin met dat label."""
    d = db.documenten.c
    statussen = [*store.ACTIEF, *((store.INGETROKKEN,) if met_ingetrokken or peildatum else ()),
                 *(("geweigerd",) if met_geweigerd else ())]
    q = select(db.documenten).where(d.scope == store.PLATFORM, d.status.in_(statussen))
    async with db.get_engine().connect() as conn:
        rijen = (await conn.execute(q.order_by(d.geupload_op.desc(), d.id))).mappings().all()
        opvolgers = {v: i for i, v in (await conn.execute(select(d.id, d.vervangt).where(
            d.scope == store.PLATFORM, d.vervangt != "", d.status != "verwijderd"))).all()}
        tellingen = await verwijzingen.tellingen(conn, [r["id"] for r in rijen])
    if peildatum and not met_ingetrokken:
        rijen = [r for r in rijen if r["status"] != store.INGETROKKEN or store.toen_geldig(r, peildatum)]
    uit = []
    for r in rijen:
        doc = store._document(r)
        if peildatum:
            doc = store.met_peildatum(doc, peildatum)
        doc["kennisbank"]["vervangen_door"] = opvolgers.get(r["id"])
        doc["kennisbank"]["verwijzingen"] = {**tellingen.get(r["id"], {"aantal": 0, "kloppen_niet": 0}),
                                             "getoetst": bool(r["verwijzingen_versie"])}
        uit.append(doc)
    return uit


async def _toets_vorige(vervangt: str) -> None:
    """De versie die een upload vervangt, vóór de body gelezen wordt (`store.toets_vervangt`); de upload toetst het
    opnieuw onder het slot van de kennisbank (AD7)."""
    async with db.get_engine().connect() as conn:
        await store.toets_vervangt(conn, vervangt)


async def wijzig(document_id: str, velden: dict[str, str], door: str) -> dict[str, Any]:
    """Titel, versie, datum, geldigheid of soort; alleen wat verandert, met oud en nieuw in de audit."""
    async with db.get_engine().begin() as conn:
        rij = await _stuk(conn, document_id, slot=True)
        if rij["status"] == "verwijderd":
            raise store._fout(409, "Dit stuk is verwijderd.", status=rij["status"])
        nieuw = {k: v for k, v in velden.items() if rij[k] != v}
        # Een einddatum erbij of eraf: de herbeoordeling volgt (P7), tenzij de beheerder er zelf een noemt.
        if "geldig_tot" in nieuw and "herbeoordelen_op" not in velden:
            her = store.herbeoordelen_op(nieuw["geldig_tot"])
            if her != rij["herbeoordelen_op"]:
                nieuw["herbeoordelen_op"] = her
        tot, datum = nieuw.get("geldig_tot", rij["geldig_tot"]), nieuw.get("datum", rij["datum"])
        vanaf = nieuw.get("geldig_vanaf", rij["geldig_vanaf"])
        if tot and datum and tot < datum:
            raise store._fout(422, "`geldig_tot` ligt voor de datum van het stuk.")
        if tot and vanaf and tot < vanaf:
            raise store._fout(422, "`geldig_tot` ligt voor `geldig_vanaf`.")
        if nieuw:
            await conn.execute(update(db.documenten).where(db.documenten.c.id == document_id).values(
                **nieuw, bijgewerkt_op=db.utcnow()))
            if "titel" in nieuw:
                # De titel staat in de index van elke chunk (5g): zonder dit vond zoeken de nieuwe titel niet (AD10).
                await store._vul_fulltext(conn, document_id)
            await store._audit(conn, "gewijzigd", door, "beheerder", document_id=document_id, eigenaar=rij["eigenaar"],
                               oud={k: rij[k] for k in nieuw}, nieuw=nieuw)
        return store._document(await _stuk(conn, document_id))


async def herbeoordeeld(document_id: str, door: str) -> dict[str, Any]:
    """De beheerder bekeek een geldend stuk opnieuw (P7): het blijft, en de volgende herbeoordeling is over een jaar (bij
    een stuk met een einddatum blijft ze leeg). In de audit."""
    async with db.get_engine().begin() as conn:
        rij = await _stuk(conn, document_id, slot=True)
        if rij["status"] != "klaar":
            raise store._fout(409, "Alleen een geldend stuk bekijk je opnieuw.", status=rij["status"])
        her = store.herbeoordelen_op(rij["geldig_tot"])
        await conn.execute(update(db.documenten).where(db.documenten.c.id == document_id).values(
            herbeoordelen_op=her, bijgewerkt_op=db.utcnow()))
        await store._audit(conn, "herbeoordeeld", door, "beheerder", document_id=document_id, eigenaar=rij["eigenaar"],
                           oud=rij["herbeoordelen_op"], nieuw=her)
        return store._document(await _stuk(conn, document_id))


async def trek_in(document_id: str, door: str, reden: str) -> dict[str, Any]:
    """Een geldend stuk intrekken (E-D8). Al ingetrokken: het stuk zoals het is."""
    async with db.get_engine().begin() as conn:
        rij = await _stuk(conn, document_id, slot=True)
        if rij["status"] != store.INGETROKKEN:
            if rij["status"] != "klaar":
                raise store._fout(409, "Alleen een geldend stuk kun je intrekken.", status=rij["status"])
            await store.trek_in_in(conn, rij, door, reden)
        return store._document(await _stuk(conn, document_id))


# --- routes -------------------------------------------------------------------------------------------------------

@router.get("")
async def lees_lijst(peildatum: date | None = None, _userid: str = Depends(actieve_userid)) -> list[dict[str, Any]]:
    """De geldende stukken van de kennisbank, voor iedereen (metadata; de tekst langs `/v1/documenten/{id}/…`). Met
    `peildatum` ook de ingetrokken versies die toen golden, elk stuk met `op_peildatum` (ADR-020 §7)."""
    return await lijst(peildatum=_iso(peildatum))


@admin_router.get("")
async def beheer_lijst(met_ingetrokken: bool = True) -> list[dict[str, Any]]:
    return await lijst(met_ingetrokken=met_ingetrokken, met_geweigerd=True)


@admin_router.post("", status_code=202)
async def upload(request: Request, background: BackgroundTasks,
                 bestandsnaam: str = Query(min_length=1, max_length=255),
                 titel: str | None = Query(default=None, max_length=300),
                 versie: str = Query(min_length=1, max_length=40),
                 datum: date = Query(),
                 geldig_tot: date | None = Query(default=None),
                 geldig_vanaf: date | None = Query(default=None),
                 soort: Soort = Query(),
                 vervangt: str | None = Query(default=None, min_length=1, max_length=64),
                 eigenaar: str | None = Query(default=None, max_length=300),
                 door: str = Depends(beheerder_met_2fa)):
    """Een stuk in de kennisbank, met versie en datum verplicht (E-D8). Met `vervangt` een nieuwe versie van een geldend
    stuk: de vorige wordt ingetrokken zodra deze klaar is. `geldig_vanaf` (ADR-020 R3) vult de beoordelaar in; leeg is
    onbekend, en `datum` is geen terugval. Verder als een eigen upload: 202 `ontvangen`, een dubbel 200."""
    if geldig_tot is not None and geldig_tot < datum:
        raise store._fout(422, "`geldig_tot` ligt voor de datum van het stuk.")
    if geldig_tot is not None and geldig_vanaf is not None and geldig_tot < geldig_vanaf:
        raise store._fout(422, "`geldig_tot` ligt voor `geldig_vanaf`.")
    if vervangt is not None:
        await _toets_vorige(vervangt)
    inhoud = await lees_body(request, store.KENNISBANK, bestandsnaam, actor=door, rol="beheerder")
    kennis = store.Kennisstuk(door=door, versie=versie.strip(), datum=_iso(datum), geldig_tot=_iso(geldig_tot),
                              soort=soort, vervangt=vervangt or "", eigenaar=(eigenaar or "").strip(),
                              geldig_vanaf=_iso(geldig_vanaf))
    document, nieuw = await store.ontvang(store.KENNISBANK, bestandsnaam, _mimetype(request), inhoud, titel,
                                          kennis=kennis)
    if not nieuw:
        return JSONResponse(document, status_code=200)
    background.add_task(store.verwerk, document["id"], get_settings().documenten_extractie_timeout_s)
    return document


class Wijziging(BaseModel):
    model_config = ConfigDict(extra="forbid")
    titel: str | None = Field(default=None, min_length=1, max_length=300)
    versie: str | None = Field(default=None, min_length=1, max_length=40)
    datum: date | None = None
    #: `null` laat hem staan; leegmaken is `wis_geldig_tot`.
    geldig_tot: date | None = None
    wis_geldig_tot: bool = False
    #: Het begin van de gelding (ADR-020 R3); `null` laat hem staan, leegmaken is `wis_geldig_vanaf`.
    geldig_vanaf: date | None = None
    wis_geldig_vanaf: bool = False
    soort: Soort | None = None
    #: Wie in de organisatie het stuk bijhoudt (P7); "" maakt het leeg.
    eigenaar: str | None = Field(default=None, max_length=300)
    herbeoordelen_op: date | None = None


@admin_router.patch("/{document_id}")
async def wijzig_route(document_id: str, body: Wijziging, door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    velden: dict[str, str] = {}
    if body.eigenaar is not None:
        velden["kennis_eigenaar"] = body.eigenaar.strip()
    for veld in ("titel", "versie", "datum", "geldig_vanaf", "geldig_tot", "soort", "herbeoordelen_op"):
        waarde = getattr(body, veld)
        if waarde is not None:
            velden[veld] = _iso(waarde) if isinstance(waarde, date) else waarde.strip()
    if body.wis_geldig_tot:
        velden["geldig_tot"] = ""
    if body.wis_geldig_vanaf:
        velden["geldig_vanaf"] = ""
    return await wijzig(document_id, velden, door)


class Intrekken(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reden: str = Field(default="", max_length=500)


@admin_router.post("/{document_id}/herbeoordeeld")
async def herbeoordeeld_route(document_id: str, door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    """Opnieuw bekeken (P7): de volgende herbeoordeling over een jaar."""
    return await herbeoordeeld(document_id, door)


@admin_router.post("/{document_id}/intrekken")
async def trek_in_route(document_id: str, body: Intrekken, door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    return await trek_in(document_id, door, body.reden)
