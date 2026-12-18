"""De voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6), naar het patroon van de begripvoorstellen.

- **Een voorstel is geen regel.** Lex legt per uitvoer zonder regel een kaartje neer (`leg_vast`, alleen het
  agent-token); een regel ontstaat pas bij *Regel maken* door de jurist (`overnemen`), langs dezelfde maakfunctie als
  `POST …/regels`, met het concept als inhoud. Lex schrijft geen regel zelf.
- **Eén kaartje per uitvoer.** De sleutel is de uitvoer (`regels_kern.Drager.sleutel`). Een nieuwe ronde werkt een open
  kaartje bij; een kaartje op *Niet nu* komt alleen terug als het voorstel inhoudelijk anders is (de hash); een
  overgenomen kaartje blijft overgenomen.
- **Niets stil.** Ontbreekt het uitvoerbegrip, dan is overnemen een 409 `begrip_ontbreekt`; heeft de uitvoer intussen
  een regel, dan 409 `uitvoer_heeft_regel`. Neemt de api het concept niet aan (422), dan bestaat de regel wel, leeg,
  en zegt het antwoord dat (`concept_overgenomen: false`, `melding`).
"""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any, Awaitable, Callable

from fastapi import HTTPException
from sqlalchemy import insert, select, update

from . import db, regel_store
from .regel_voorstellen_contracts import Afwijzing, Overname, VoorstelInvoer
from .werkgebied_store import _audit as werkgebied_audit, werkgebied_rij

Resolver = Callable[[dict], Awaitable[dict]]

#: Een regel met deze status telt niet als "de uitvoer heeft een regel".
NIET_GELDEND = frozenset({"afgewezen", "vervangen"})


def _hash(v: VoorstelInvoer) -> str:
    kern = {k: getattr(v, k) for k in ("uitvoer_begrip_id", "soort", "element_ids", "concept", "ontbreekt")}
    kern["invoer"] = [i.model_dump() for i in v.invoer]
    return hashlib.sha256(json.dumps(kern, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _voorstel(row) -> dict:
    return {"id": row.id, "werkgebied_id": row.werkgebied_id, "sleutel": row.sleutel, "uitvoer": row.uitvoer,
            "uitvoer_begrip_id": row.uitvoer_begrip_id, "soort": row.soort, "waarom": row.waarom,
            "element_ids": list(row.element_ids or []), "concept": row.concept or {}, "invoer": list(row.invoer or []),
            "ontbreekt": list(row.ontbreekt or []), "signalen": list(row.signalen or []),
            "kan_maken": bool(row.uitvoer_begrip_id), "status": row.status, "reden": row.reden,
            "regel_id": row.regel_id, "door": row.door or {}, "besloten_door": row.besloten_door,
            "besloten_op": db.aware(row.besloten_op).isoformat() if row.besloten_op else None,
            "gemaakt": db.aware(row.gemaakt).isoformat(), "gewijzigd": db.aware(row.gewijzigd).isoformat()}


async def _regel_met_uitvoer(conn, werkgebied_id: str, begrip_id: str) -> str | None:
    """De id van een geldende regel met deze uitvoer, als die er is."""
    if not begrip_id:
        return None
    t = db.regels
    for row in (await conn.execute(select(t.c.id, t.c.status, t.c.inhoud)
                                   .where(t.c.werkgebied_id == werkgebied_id))).all():
        if row.status not in NIET_GELDEND and (row.inhoud or {}).get("uitvoer_begrip_id") == begrip_id:
            return row.id
    return None


async def lijst(werkgebied_id: str, *, alle: bool = False) -> list[dict]:
    """De open kaartjes, oudste eerst; met `alle` ook *Niet nu* en overgenomen. Een open kaartje waarvan de uitvoer
    intussen een regel heeft (met de hand gemaakt), telt niet meer mee."""
    t = db.regel_voorstellen
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        q = select(t).where(t.c.werkgebied_id == werkgebied_id).order_by(t.c.gemaakt, t.c.id)
        if not alle:
            q = q.where(t.c.status == "open")
        rows = (await conn.execute(q)).all()
        uit = []
        for r in rows:
            if r.status == "open" and await _regel_met_uitvoer(conn, werkgebied_id, r.uitvoer_begrip_id):
                continue
            uit.append(_voorstel(r))
    return uit


async def leg_vast(werkgebied_id: str, v: VoorstelInvoer) -> tuple[dict, bool]:
    """Een voorstel van Lex: nieuw, of een open kaartje bijgewerkt. `(voorstel, nieuw)`. 409 `uitvoer_heeft_regel` als
    de uitvoer al een regel heeft."""
    t = db.regel_voorstellen
    h, nu = _hash(v), db.utcnow()
    velden = {"uitvoer": v.uitvoer, "uitvoer_begrip_id": v.uitvoer_begrip_id, "soort": v.soort, "waarom": v.waarom,
              "element_ids": v.element_ids, "concept": v.concept,
              "invoer": [i.model_dump() for i in v.invoer], "ontbreekt": v.ontbreekt, "signalen": v.signalen,
              "inhoud_hash": h, "door": {"bron": "code", "run_id": v.run_id}, "gewijzigd": nu}
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        if regel_id := await _regel_met_uitvoer(conn, werkgebied_id, v.uitvoer_begrip_id):
            raise HTTPException(409, {"fout": "uitvoer_heeft_regel", "regel_id": regel_id,
                                      "melding": "Deze uitvoer heeft al een regel."})
        row = (await conn.execute(select(t).where(t.c.werkgebied_id == werkgebied_id, t.c.sleutel == v.sleutel))).first()
        if row is None:
            vid = str(uuid.uuid4())
            await conn.execute(insert(t).values(id=vid, werkgebied_id=werkgebied_id, sleutel=v.sleutel, status="open",
                                                reden="", gemaakt=nu, **velden))
            nieuw = True
        elif row.status == "open" or (row.status == "niet_nu" and row.inhoud_hash != h):
            vid = row.id
            await conn.execute(update(t).where(t.c.id == vid).values(status="open", reden="", besloten_door=None,
                                                                     besloten_op=None, **velden))
            nieuw = row.status != "open"
        else:
            vid, nieuw = row.id, False
        uit = _voorstel((await conn.execute(select(t).where(t.c.id == vid))).one())
    return uit, nieuw


async def _open(conn, werkgebied_id: str, voorstel_id: str):
    t = db.regel_voorstellen
    row = (await conn.execute(select(t).where(t.c.werkgebied_id == werkgebied_id, t.c.id == voorstel_id)
                              .with_for_update())).first()
    if row is None:
        raise HTTPException(404, "Voorstel bestaat niet.")
    if row.status != "open":
        raise HTTPException(409, {"fout": "voorstel_besloten", "status": row.status,
                                  "melding": "Over dit voorstel is al besloten."})
    return row


async def _besluit(werkgebied_id: str, voorstel_id: str, status: str, actor: str, *, reden: str = "",
                   regel_id: str | None = None) -> dict:
    """Het besluit, alleen op een open voorstel (een gelijktijdig besluit geeft 409)."""
    async with db.get_engine().begin() as conn:
        return await _besluit_in(conn, werkgebied_id, voorstel_id, status, actor, reden=reden, regel_id=regel_id)


async def _besluit_in(conn, werkgebied_id: str, voorstel_id: str, status: str, actor: str, *, reden: str = "",
                      regel_id: str | None = None) -> dict:
    t = db.regel_voorstellen
    row = await _open(conn, werkgebied_id, voorstel_id)
    nu = db.utcnow()
    await conn.execute(update(t).where(t.c.id == voorstel_id, t.c.status == "open").values(
        status=status, reden=reden, regel_id=regel_id, besloten_door=actor, besloten_op=nu, gewijzigd=nu))
    await werkgebied_audit(conn, werkgebied_id, actor, f"regelvoorstel-{status.replace('_', '-')}",
                           {"voorstel_id": voorstel_id, "uitvoer": row.uitvoer, "regel_id": regel_id})
    return _voorstel((await conn.execute(select(t).where(t.c.id == voorstel_id))).one())


async def afwijzen(werkgebied_id: str, voorstel_id: str, req: Afwijzing, actor: str) -> dict:
    """*Niet nu*."""
    return await _besluit(werkgebied_id, voorstel_id, "niet_nu", actor, reden=req.reden.strip())


# --- overnemen: de maakfuncties van PR 3 (`regel_store.maak_leeg`, `regel_store.wijzig`) -----------------------------

async def _maak(wg: dict, uitvoer_begrip_id: str, soort: str, element_ids: list[str], actor: str, resolve: Resolver,
                naam: str | None, in_transactie=None) -> dict:
    return await regel_store.maak_leeg(wg, uitvoer_begrip_id, soort, element_ids, actor, resolve, naam=naam,
                                       herkomst="lex", in_transactie=in_transactie)


async def _vul(wg: dict, regel: dict, deel: dict, actor: str) -> dict:
    return await regel_store.wijzig(wg, regel["id"], regel["revisie"], deel, actor)


async def overnemen(wg: dict, voorstel_id: str, req: Overname, actor: str, resolve: Resolver) -> dict:
    """*Regel maken* met het voorstel: de handmatige stap (§7), met de uitvoer, de soort en de markeringen van het
    kaartje (of wat de jurist anders koos), en daarna het concept als inhoud. `{voorstel, regel, concept_overgenomen,
    melding}`. Het besluit over het voorstel valt in de transactie die de regel maakt (onder het werkgebiedslot): van
    twee gelijktijdige overnames maakt de tweede geen regel maar krijgt 409 `voorstel_besloten`."""
    async with db.get_engine().connect() as conn:
        row = await _open(conn, wg["id"], voorstel_id)
        bestaand = await _regel_met_uitvoer(conn, wg["id"], row.uitvoer_begrip_id)
    if not row.uitvoer_begrip_id:
        raise HTTPException(409, {"fout": "begrip_ontbreekt", "ontbreekt": list(row.ontbreekt or []),
                                  "melding": f"Er is nog geen begrip voor de uitvoer “{row.uitvoer}”. Maak het eerst "
                                             f"op Begrippen."})
    if bestaand:
        raise HTTPException(409, {"fout": "uitvoer_heeft_regel", "regel_id": bestaand,
                                  "melding": "Deze uitvoer heeft al een regel."})
    soort = req.soort or row.soort
    element_ids = req.element_ids if req.element_ids is not None else list(row.element_ids or [])
    besloten: dict = {}

    async def besluit(conn, regel_id: str) -> None:
        besloten.update(await _besluit_in(conn, wg["id"], voorstel_id, "overgenomen", actor, regel_id=regel_id))

    regel = await _maak(wg, row.uitvoer_begrip_id, soort, element_ids, actor, resolve, req.naam, besluit)
    concept_overgenomen, melding = False, ""
    deel = concept_deel(row.concept or {}, soort)
    if deel:
        try:
            regel = await _vul(wg, regel, deel, actor)
            concept_overgenomen = True
        except HTTPException as f:
            if f.status_code not in (409, 412, 422):
                raise
            melding = ("De regel is gemaakt, maar het concept van Lex paste niet; vul de regel zelf in."
                       if f.status_code == 422 else "De regel is gemaakt; het concept kwam er niet in, want hij "
                       "veranderde intussen.")
    return {"voorstel": besloten, "regel": regel, "concept_overgenomen": concept_overgenomen, "melding": melding}


#: Wat het concept aan de regel geeft: de gevallen en het lidwoord. Uitvoer en soort zet de maakfunctie al.
CONCEPTVELDEN = ("gevallen", "lidwoord")


def concept_deel(concept: dict[str, Any], soort: str) -> dict[str, Any]:
    """Het deel van het concept dat de wijziging na het maken meekrijgt. Koos de jurist een andere soort, dan past de
    zin van het concept niet meer: dan alleen het lidwoord."""
    deel = {k: concept[k] for k in CONCEPTVELDEN if k in concept}
    if concept.get("soort", soort) != soort:
        deel.pop("gevallen", None)
    return deel
