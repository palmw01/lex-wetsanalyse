"""Werkgebieden: opslag, revisies en audit (spoor D, levering 1).

Gedeeld tussen analisten, zoals de annotaties. Elke mutatie neemt een rij-lock op het werkgebied
(`SELECT … FOR UPDATE`), toetst `verwachte_revisie` (412 bij een tussentijdse wijziging), hoogt de
revisie op en schrijft een auditregel. Het annotatieslot (`annotatie_v2_state`) wordt niet
geraakt: een werkgebied schrijft geen annotaties.

Een bronselectie weghalen is soft: een tijdstip, zodat de historie klopt. Een werkgebied
**verwijderen** is echt wissen, net als een annotatie: het werkgebied en alles wat eraan hangt gaat uit
de database (`wis`), de auditregels blijven als bewijs, en de annotaties van de bronnen blijven
onaangeroerd – die horen bij een bronnode, niet bij een werkgebied.
"""
from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from collections.abc import Mapping
from typing import Any, Awaitable, Callable

from fastapi import HTTPException
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from . import db, jas_startactiviteiten as startactiviteiten, tooi
from .auth import huidige_client
from .werkgebied_contracts import (
    BronselectieInvoer, BronselectieWijziging, WerkgebiedInvoer, WerkgebiedWijziging,
)


_NL = ZoneInfo("Europe/Amsterdam")


def dag_in_nl(moment) -> str:
    """De kalenderdag van een tijdstip in Nederland (JJJJ-MM-DD): de standaard-peildatum."""
    return db.aware(moment).astimezone(_NL).date().isoformat()


def regelingen_van(wg: dict) -> list[str]:
    """De regelingen van een werkgebied (BWB-id's): eerst het zoekbereik dat de analist koos, dan die van de bronnen.
    Eén plek, zodat de peildatum, het thema-voorstel en het zoeken dezelfde regelingen bedoelen."""
    return list(dict.fromkeys([r["bwb_id"] for r in wg.get("regelingen") or [] if r.get("bwb_id")]
                              + [b["bwb_id"] for b in wg.get("bronnen") or [] if b.get("bwb_id")]))


def _werkgebied(row) -> dict:
    # De peildatum is standaard de dag waarop het werkgebied werd aangemaakt (besluit gebruiker 3 nov 2026);
    # een oude rij zonder peildatum krijgt die ook. `peildatum_standaard` zegt of hij dat nog is.
    aanmaakdag = dag_in_nl(row.aangemaakt)
    peildatum = row.peildatum or aanmaakdag
    return {"id": row.id, "naam": row.naam, "analysevraag": row.analysevraag,
            "afbakening": row.afbakening, "aanleiding": row.aanleiding, "context": row.context,
            "doel": row.doel, "praktijkvoorbeeld": row.praktijkvoorbeeld,
            "praktijkvoorbeelden": [{**v, "meest_gangbaar": i == 0} for i, v in enumerate(row.praktijkvoorbeelden or [])],
            "gebeurtenis": row.gebeurtenis,
            "regelingen": list(row.regelingen or []),
            "thema": row.thema, "thema_label": tooi.thema_label(row.thema),
            "standaard_connectors": row.standaard_connectors,
            **startactiviteiten_van(row),
            "peildatum": peildatum, "peildatum_standaard": peildatum == aanmaakdag, "status": row.status,
            "revisie": row.revisie, "aangemaakt_door": row.aangemaakt_door,
            "aangemaakt": db.aware(row.aangemaakt).isoformat(),
            "gewijzigd": db.aware(row.gewijzigd).isoformat()}


def startactiviteiten_van(row) -> dict:
    """G8: de codes van startactiviteit a en b, de set van de jurist en het advies bij de aanleiding (uit code, nooit
    opgeslagen). `afwijkingen` noemt waar de set van het advies afwijkt; `zonder_reden` welke afwijking (na een andere
    aanleiding) nog geen reden heeft. Een oud werkgebied: lege codes, geen set, geen advies."""
    aanleiding = getattr(row, "aanleiding_code", "") or ""
    keuze = getattr(row, "activiteiten", None)
    afwijkingen = startactiviteiten.afwijkingen(keuze["gekozen"], aanleiding) if keuze else []
    redenen = (keuze or {}).get("redenen") or {}
    return {"aanleiding_code": aanleiding, "doel_codes": list(getattr(row, "doel_codes", None) or []),
            "typologie": getattr(row, "typologie", "") or "", "activiteiten": keuze,
            "activiteiten_advies": startactiviteiten.advies(aanleiding),
            "activiteiten_afwijkingen": afwijkingen,
            "activiteiten_zonder_reden": [c for c in afwijkingen if not redenen.get(c)]}


def praktijkvoorbeelden_bij(oud: list[dict], *, lijst: list | None = None, eerste: str | None = None) -> list[dict]:
    """De nieuwe lijst praktijkvoorbeelden (G7). Met `lijst` de hele lijst in die volgorde: een bekend id blijft, een
    ander voorbeeld krijgt een nieuw id. Met `eerste` alleen de tekst van het meest gangbare (het oude veld
    `praktijkvoorbeeld`): leeg haalt het weg. `praktijkvoorbeeld` is daarna altijd de tekst van de eerste."""
    if lijst is not None:
        bekend = {v["id"] for v in oud}
        return [{"id": v.id if v.id in bekend else db.nieuw_voorbeeld_id(), "tekst": v.tekst} for v in lijst]
    if eerste is None:
        return list(oud)
    if not eerste.strip():
        return list(oud[1:])
    if not oud:
        return [{"id": db.nieuw_voorbeeld_id(), "tekst": eerste}]
    return [{**oud[0], "tekst": eerste}, *oud[1:]]


async def _toets_voorbeelden_in_gebruik(conn, werkgebied_id: str, oud: list[dict], nieuw: list[dict]) -> None:
    """Een voorbeeld waaruit een scenario komt, haal je niet weg (409): het scenario verwijst ernaar."""
    weg = {v["id"] for v in oud} - {v["id"] for v in nieuw}
    if not weg:
        return
    t = db.scenarios
    gebruikt = sorted({r.inhoud.get("praktijkvoorbeeld_id") for r in (await conn.execute(
        select(t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id))).all()} & weg)
    if gebruikt:
        raise HTTPException(409, {"fout": "voorbeeld_in_gebruik", "praktijkvoorbeelden": gebruikt,
                                  "melding": "Uit dit praktijkvoorbeeld komt een scenario. Koppel het scenario eerst aan "
                                             "een ander voorbeeld, of verwijder het."})


def _selectie(row) -> dict:
    return {"id": row.id, "bron_iri": row.bron_iri, "bereik": row.bereik, "rol": row.rol,
            "reden": row.reden, "label": row.label, "bwb_id": row.bwb_id,
            "snapshot_id": row.snapshot_id, "bron_hash": row.bron_hash,
            "toegevoegd_door": row.toegevoegd_door, "toegevoegd": db.aware(row.toegevoegd).isoformat(),
            "voorgesteld_door": row.voorgesteld_door or ""}


async def _audit(conn, werkgebied_id: str, actor: str, actie: str, detail: dict) -> None:
    # Wat geaudit wordt, kan de begrippengraaf raken: na de commit projecteren (fase F3). Een mutatie
    # die niets aan de graph verandert, kost alleen het lezen en vergelijken (`begrip_projectie.projecteer`).
    db.noteer_na_commit(conn, "werkgebieden", werkgebied_id)
    await conn.execute(insert(db.werkgebied_audit).values(
        werkgebied_id=werkgebied_id, actor=actor, actie=actie, detail=detail, tijdstip=db.utcnow(),
        client=huidige_client.get() or None))


#: Elke tabel met een `werkgebied_id`, behalve de audit: wat `wis` leegmaakt. Een nieuwe tabel met die
#: kolom hoort hier (of bewust niet); `tests/test_werkgebied_verwijderen.py` bewaakt dat.
WERKGEBIED_TABELLEN = ("werkgebied_bronselecties", "werkgebied_element_besluiten", "werkgebied_deelvragen",
                       "begrippen", "begrip_koppelingen", "begrip_relaties", "begrip_voorstellen",
                       "begrip_kaartruns", "bronnen_runs", "bron_kandidaten", "begrippen_runs",
                       "betekenisgroepen", "begrippen_batches", "bronselectie_voortgang",
                       "bron_kandidaat_deelvragen", "artefact_versies", "werkgebied_begrippen", "delegaties",
                       "regels", "regel_dragers", "parameter_waarden", "open_punten", "open_punt_revisies",
                       "scenarios", "scenario_revisies", "scenario_signaalbesluiten", "scenario_naspelingen",
                       "werkvoortgang", "regel_voorstellen", "regel_kaartruns", "regel_kaartvoorstellen")
#: Wat bij een verwijderd object in de audit staat (oude stand: archiveren, een soft verwijderd begrip).
VERWIJDERD_ACTIES = ("werkgebied-verwijderd", "gearchiveerd")


async def niet_gevonden(werkgebied_id: str, begrip_id: str | None = None) -> HTTPException:
    """De 404 voor een werkgebied of begrip dat er niet is. Was het er wel en is het verwijderd, dan
    zegt de 404 wanneer en door wie (uit de audit), zodat een paneel of oud gesprek dat kan tonen in
    plaats van een kale fout – zoals een verwijderde annotatie."""
    a = db.werkgebied_audit
    acties = (*VERWIJDERD_ACTIES, "begrip-verwijderd") if begrip_id else VERWIJDERD_ACTIES
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(a).where(a.c.werkgebied_id == werkgebied_id, a.c.actie.in_(acties))
                                   .order_by(a.c.id.desc()))).all()
    soort = "Werkgebied"
    for r in rows:
        if r.actie == "begrip-verwijderd" and (r.detail or {}).get("begrip_id") != begrip_id:
            continue
        if r.actie == "begrip-verwijderd":
            soort = "Begrip"
        return HTTPException(404, {"fout": "verwijderd", "soort": soort.lower(), "op": db.aware(r.tijdstip).isoformat(),
                                   "door": r.actor, "melding": f"{soort} is verwijderd."})
    return HTTPException(404, "Begrip bestaat niet." if begrip_id else "Werkgebied bestaat niet.")


def toets_revisie(revisie: int, verwacht: int, wat: str = "dit werkgebied", *, melding: str = "") -> None:
    """De optimistische revisietoets van elk schrijfpad met een revisie: 412 `revisie_conflict` met de revisie van nu,
    zodat de client weet waartegen hij opnieuw moet beginnen."""
    if revisie != verwacht:
        raise HTTPException(412, {"fout": "revisie_conflict", "revisie": revisie,
                                  "melding": melding or f"Iemand anders wijzigde {wat} intussen; laad het opnieuw."})


async def werkgebied_rij(conn, werkgebied_id: str, *, slot: bool = False):
    """De rij van een bestaand werkgebied, met `slot` onder het rij-slot: het slot dat de schrijfpaden zonder revisie
    delen (runs, besluiten over kandidaten, de voortgang per deelvraag, begrippen). Bestaat het niet, dan de 404 van
    `niet_gevonden`: bij een verwijderd werkgebied met wanneer en door wie. Elke store vraagt het werkgebied hier."""
    t = db.werkgebieden
    q = select(t).where(t.c.id == werkgebied_id)
    row = (await conn.execute(q.with_for_update() if slot else q)).first()
    if row is None:
        raise await niet_gevonden(werkgebied_id)
    return row


async def actieve_bron_iris(conn, werkgebied_id: str) -> set[str]:
    """De bepalingen die nu in de selectie staan (niet verwijderd)."""
    s = db.werkgebied_bronselecties
    return set((await conn.execute(select(s.c.bron_iri).where(
        s.c.werkgebied_id == werkgebied_id, s.c.verwijderd.is_(None)))).scalars())


@asynccontextmanager
async def _gewijzigd(werkgebied_id: str, verwacht: int, actor: str, actie: str | None, detail: dict):
    """Rij-lock, revisietoets, revisie +1 en een auditregel: het gemeenschappelijke schrijfpad.
    Zonder `actie` schrijft de aanroeper zelf de auditregels (`werkgebied_deelvragen.samen`)."""
    t = db.werkgebieden
    async with db.get_engine().begin() as conn:
        row = await werkgebied_rij(conn, werkgebied_id, slot=True)
        toets_revisie(row.revisie, verwacht)
        yield conn, row
        await conn.execute(update(t).where(t.c.id == werkgebied_id).values(
            revisie=row.revisie + 1, gewijzigd=db.utcnow()))
        if actie:
            await _audit(conn, werkgebied_id, actor, actie, {**detail, "revisie": row.revisie + 1})


async def _van_intake(intake_id: str) -> str | None:
    t = db.werkgebieden
    async with db.get_engine().connect() as conn:
        return (await conn.execute(select(t.c.id).where(t.c.intake_id == intake_id))).scalar()


async def maak(invoer: WerkgebiedInvoer, actor: str) -> dict:
    """Een nieuw werkgebied. Met een `intake_id` idempotent: bestaat er al een uit die intake, dan
    komt dat terug (ook als het intussen gewijzigd is; verwijderd geeft 404).

    De deelvragen uit het samenstellen komen in dezelfde transactie mee, actief en op volgorde;
    dezelfde vraag twee keer (genormaliseerd) telt één keer."""
    if invoer.intake_id and (bestaand := await _van_intake(invoer.intake_id)):
        return await haal(bestaand)
    nu, wid = db.utcnow(), str(uuid.uuid4())
    voorbeelden = (praktijkvoorbeelden_bij([], lijst=invoer.praktijkvoorbeelden) if invoer.praktijkvoorbeelden
                   else praktijkvoorbeelden_bij([], eerste=invoer.praktijkvoorbeeld))
    try:
        async with db.get_engine().begin() as conn:
            await conn.execute(insert(db.werkgebieden).values(
                id=wid, naam=invoer.naam, analysevraag=invoer.analysevraag, afbakening=invoer.afbakening,
                aanleiding=invoer.aanleiding, context=invoer.context, doel=invoer.doel,
                praktijkvoorbeeld=voorbeelden[0]["tekst"] if voorbeelden else "", praktijkvoorbeelden=voorbeelden,
                gebeurtenis=invoer.gebeurtenis, thema=invoer.thema,
                aanleiding_code=invoer.aanleiding_code, doel_codes=invoer.doel_codes, typologie=invoer.typologie,
                activiteiten=invoer.activiteiten.model_dump() if invoer.activiteiten else None,
                regelingen=[r.model_dump() for r in invoer.regelingen],
                peildatum=invoer.peildatum or dag_in_nl(nu), status="in_voorbereiding", revisie=1, aangemaakt_door=actor,
                aangemaakt=nu, gewijzigd=nu, intake_id=invoer.intake_id))
            deelvragen = await _deelvragen_bij_aanmaken(conn, wid, invoer, actor, nu)
            await _audit(conn, wid, actor, "aangemaakt", {"naam": invoer.naam, "revisie": 1,
                                                          **({"intake_id": invoer.intake_id} if invoer.intake_id else {}),
                                                          **({"deelvragen": deelvragen} if deelvragen else {})})
    except IntegrityError:
        # Twee gelijktijdige klikken (of replica's): de unieke index besliste, de ander wint.
        if invoer.intake_id and (bestaand := await _van_intake(invoer.intake_id)):
            return await haal(bestaand)
        raise
    return await haal(wid)


async def _deelvragen_bij_aanmaken(conn, wid: str, invoer: WerkgebiedInvoer, actor: str, nu) -> int:
    from .werkgebied_deelvragen import normaliseer  # die module leest dit schrijfpad zelf
    gezien: set[str] = set()
    for d in invoer.deelvragen:
        if (sleutel := normaliseer(d.vraag)) in gezien:
            continue
        gezien.add(sleutel)
        await conn.execute(insert(db.werkgebied_deelvragen).values(
            id=str(uuid.uuid4()), werkgebied_id=wid, vraag=d.vraag, volgorde=len(gezien) - 1, status="actief",
            herkomst=d.herkomst, reden="", soort=d.soort.value, onderwerp=d.onderwerp, aangemaakt_door=actor,
            aangemaakt=nu, gewijzigd=nu))
    return len(gezien)


def onder_pad(iri: str, ouder: str) -> bool:
    """`iri` is `ouder` of een bronnode eronder volgens het pad van de IRI. Een artikel scheidt zijn delen met `:`
    (`…:artikel:24:lid:1`), een `id:`-bepaling met een gecodeerde slash (`…%2FCirculaire.divisie1.1.2%2FTekst%2F…`)."""
    return iri == ouder or iri.startswith(ouder + ":") or iri.startswith(ouder + "%2F")


def omvat(selectie: Mapping[Any, Any], bron_iri: str) -> bool:
    """Valt `bron_iri` onder deze selectie? De bepaling zelf, of – bij `onderliggend` – een bronnode eronder
    volgens het pad van de IRI (artikel → lid → onderdeel). Een selectie op een structuurdeel (hoofdstuk)
    draagt de artikelen niet in haar pad: die mist deze toets. Liever een gemiste dan een verkeerde."""
    sel = selectie["bron_iri"]
    return bron_iri == sel or (selectie["bereik"] == "onderliggend" and onder_pad(bron_iri, sel))


async def lijst(door: str | None = None, bron_iri: str | None = None) -> list[dict]:
    """Alle werkgebieden; met `door` alleen die waar deze gebruiker iets aan deed (de audit), zoals
    *Door mij bewerkt* bij de annotaties; met `bron_iri` alleen die met een selectie die deze bepaling omvat
    (`omvat`), voor de bronpagina."""
    t, s, a = db.werkgebieden, db.werkgebied_bronselecties, db.werkgebied_audit
    aantal = (select(s.c.werkgebied_id, func.count().label("n")).where(s.c.verwijderd.is_(None))
              .group_by(s.c.werkgebied_id).subquery())
    q = (select(t, func.coalesce(aantal.c.n, 0).label("aantal_bronnen"))
         .outerjoin(aantal, aantal.c.werkgebied_id == t.c.id)
         .order_by(t.c.gewijzigd.desc(), t.c.id))
    if door:
        q = q.where(t.c.id.in_(select(a.c.werkgebied_id).where(a.c.actor == door)))
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(q)).all()
        if bron_iri is not None:
            sels = (await conn.execute(select(s.c.werkgebied_id, s.c.bron_iri, s.c.bereik)
                                       .where(s.c.verwijderd.is_(None)))).all()
            met = {r.werkgebied_id for r in sels if omvat(r._mapping, bron_iri)}
            rows = [r for r in rows if r.id in met]
    return [{**_werkgebied(r), "aantal_bronnen": r.aantal_bronnen} for r in rows]


async def selecties(werkgebied_id: str) -> list[dict]:
    s = db.werkgebied_bronselecties
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(s).where(s.c.werkgebied_id == werkgebied_id,
                                                   s.c.verwijderd.is_(None))
                                   .order_by(s.c.toegevoegd, s.c.id))).all()
    return [_selectie(r) for r in rows]


async def haal(werkgebied_id: str) -> dict:
    t = db.werkgebieden
    async with db.get_engine().connect() as conn:
        row = (await conn.execute(select(t).where(t.c.id == werkgebied_id))).first()
    if row is None:
        raise await niet_gevonden(werkgebied_id)
    from . import werkgebied_deelvragen  # leest dit schrijfpad zelf; dus hier, niet bovenaan
    return {**_werkgebied(row), "bronnen": await selecties(werkgebied_id),
            "deelvragen": await werkgebied_deelvragen.lijst(werkgebied_id)}


async def wijzig(werkgebied_id: str, w: WerkgebiedWijziging, actor: str) -> dict:
    velden = {k: (v.value if hasattr(v, "value") else v) for k, v in w.model_dump().items()
              if k in w.model_fields_set and k not in ("verwachte_revisie", "praktijkvoorbeelden")}
    if "naam" in velden and not (velden["naam"] or "").strip():
        raise HTTPException(422, "Naam is verplicht.")
    voorbeelden_gezet = "praktijkvoorbeelden" in w.model_fields_set and w.praktijkvoorbeelden is not None
    async with _gewijzigd(werkgebied_id, w.verwachte_revisie, actor, "gewijzigd",
                          {"velden": sorted({*velden, *(["praktijkvoorbeelden"] if voorbeelden_gezet else [])})}
                          ) as (conn, row):
        if voorbeelden_gezet or "praktijkvoorbeeld" in velden:
            oud = list(row.praktijkvoorbeelden or [])
            nieuw = (praktijkvoorbeelden_bij(oud, lijst=w.praktijkvoorbeelden) if voorbeelden_gezet
                     else praktijkvoorbeelden_bij(oud, eerste=velden["praktijkvoorbeeld"] or ""))
            await _toets_voorbeelden_in_gebruik(conn, werkgebied_id, oud, nieuw)
            velden.update(praktijkvoorbeelden=nieuw, praktijkvoorbeeld=nieuw[0]["tekst"] if nieuw else "")
        if "activiteiten" in velden and w.activiteiten is not None:
            # Een afwijking van het advies mag zonder reden (besluit gebruiker 10 dec 2026); `activiteiten_zonder_reden`
            # noemt ze bij het lezen.
            velden["activiteiten"] = w.activiteiten.model_dump()
        if velden:
            await conn.execute(update(db.werkgebieden).where(db.werkgebieden.c.id == werkgebied_id)
                               .values(**velden))
    return await haal(werkgebied_id)


async def verwijder(werkgebied_id: str, verwacht: int, actor: str) -> dict:
    """Echt wissen, onder het rij-slot en met de revisietoets: het werkgebied en alles wat eraan hangt.
    De audit krijgt een laatste regel en blijft staan; via die regel volgt de begrippengraaf (de
    projectie vindt geen werkgebied meer en haalt de graph weg)."""
    async with db.get_engine().begin() as conn:
        row = await werkgebied_rij(conn, werkgebied_id, slot=True)
        toets_revisie(row.revisie, verwacht)
        await wis(conn, werkgebied_id)
        await _audit(conn, werkgebied_id, actor, "werkgebied-verwijderd", {"naam": row.naam, "revisie": row.revisie})
    return {"verwijderd": werkgebied_id}


async def wis(conn, werkgebied_id: str) -> None:
    """Alles van één werkgebied uit de database, behalve de audit. Drie tabellen dragen geen
    `werkgebied_id` en gaan via hun ouder: de begriprevisies, de regelrevisies en de koppelingen van de deelvragen.

    Een generiek begrip blijft staan, behalve als dit werkgebied zijn laatste passages droeg: een begrip rust altijd
    op een annotatie, dus dan gaat het mee (de audit blijft)."""
    from . import begrip_store

    t = db.metadata.tables
    k = db.begrip_koppelingen
    generiek = (await conn.execute(select(k.c.begrip_id).distinct().join_from(
        k, db.begrippen, k.c.begrip_id == db.begrippen.c.id).where(
        k.c.werkgebied_id == werkgebied_id, k.c.verwijderd.is_(None), db.begrippen.c.werkgebied_id.is_(None),
        db.begrippen.c.status != "vervangen"))).scalars().all()
    begrippen = (await conn.execute(select(db.begrippen.c.id).where(db.begrippen.c.werkgebied_id == werkgebied_id))).scalars().all()
    deelvragen = (await conn.execute(select(db.werkgebied_deelvragen.c.id)
                                     .where(db.werkgebied_deelvragen.c.werkgebied_id == werkgebied_id))).scalars().all()
    if begrippen:
        await conn.execute(delete(db.begrip_revisies).where(db.begrip_revisies.c.begrip_id.in_(begrippen)))
    regels = (await conn.execute(select(db.regels.c.id).where(db.regels.c.werkgebied_id == werkgebied_id))).scalars().all()
    if regels:
        await conn.execute(delete(db.regel_revisies).where(db.regel_revisies.c.regel_id.in_(regels)))
    if deelvragen:
        k = db.werkgebied_deelvraag_koppelingen
        await conn.execute(delete(k).where(k.c.deelvraag_id.in_(deelvragen)))
    for naam in WERKGEBIED_TABELLEN:
        await conn.execute(delete(t[naam]).where(t[naam].c.werkgebied_id == werkgebied_id))
    # Een gedeeld document blijft van wie het uploadde en wordt weer privé (ADR-019, plan fase 5, 5e).
    from . import documenten_store
    await documenten_store.los_van_werkgebied(conn, werkgebied_id)
    # De gesprekken blijven: het zijn verslagen van de gebruiker, en ze worden weer los.
    await conn.execute(update(db.gesprekken).where(db.gesprekken.c.werkgebied_id == werkgebied_id)
                       .values(werkgebied_id="", ouder_id="", delegatie_id=""))
    await conn.execute(delete(db.werkgebieden).where(db.werkgebieden.c.id == werkgebied_id))
    if wees := [bid for bid in generiek if not await begrip_store.aantal_passages(conn, bid)]:
        await begrip_store.wis_begrippen(conn, wees)


async def voeg_bron_toe(werkgebied_id: str, invoer: BronselectieInvoer, bron: dict, actor: str,
                        binnen: Callable[[Any], Awaitable[None]] | None = None,
                        voorgesteld_door: str = "analist") -> tuple[dict, bool]:
    """Neemt een geverifieerde bron op. Geeft (selectie, nieuw) terug.

    `bron` komt uit de resolver: {bron_iri, label, bwb_id, snapshot_id, bron_hash}. Staat dezelfde
    bron er al met dezelfde rol en hetzelfde bereik, dan is dit idempotent: de bestaande selectie,
    zonder revisiesprong. Met een andere rol of ander bereik: 409 – wijzig dan de bestaande.

    `binnen(conn)` draait in dezelfde transactie, na het opnemen: zo landt een kandidaat die wordt
    opgenomen samen met zijn selectie, of geen van beide (`bronnen_run_store.opnemen`).
    `voorgesteld_door`: `analist` bij zelf toevoegen, `lex` of `analist` bij een kandidaat (naar het bewijs).
    """
    s = db.werkgebied_bronselecties
    async with db.get_engine().connect() as conn:
        bestaand = (await conn.execute(select(s).where(
            s.c.werkgebied_id == werkgebied_id, s.c.bron_iri == bron["bron_iri"],
            s.c.verwijderd.is_(None)))).first()
    if bestaand is not None:
        if bestaand.rol == invoer.rol.value and bestaand.bereik == invoer.bereik.value:
            return _selectie(bestaand), False
        raise HTTPException(409, {"fout": "al_opgenomen", "selectie": _selectie(bestaand)})
    sid = str(uuid.uuid4())
    async with _gewijzigd(werkgebied_id, invoer.verwachte_revisie, actor, "bron-toegevoegd",
                          {"selectie": sid, "bron_iri": bron["bron_iri"], "rol": invoer.rol.value,
                           "bereik": invoer.bereik.value}) as (conn, _):
        # Opnieuw kijken onder het slot: een gelijktijdige toevoeging van dezelfde bron.
        dubbel = (await conn.execute(select(s.c.id).where(
            s.c.werkgebied_id == werkgebied_id, s.c.bron_iri == bron["bron_iri"],
            s.c.verwijderd.is_(None)))).first()
        if dubbel is not None:
            raise HTTPException(409, {"fout": "al_opgenomen"})
        await conn.execute(insert(s).values(
            id=sid, werkgebied_id=werkgebied_id, bron_iri=bron["bron_iri"], bereik=invoer.bereik.value,
            rol=invoer.rol.value, reden=invoer.reden, label=bron.get("label", ""),
            bwb_id=bron.get("bwb_id", ""), snapshot_id=bron.get("snapshot_id", ""),
            bron_hash=bron.get("bron_hash", ""), toegevoegd_door=actor, toegevoegd=db.utcnow(),
            voorgesteld_door=voorgesteld_door))
        if binnen is not None:
            await binnen(conn)
    async with db.get_engine().connect() as conn:
        return _selectie((await conn.execute(select(s).where(s.c.id == sid))).first()), True


async def _selectie_onder_slot(conn, werkgebied_id: str, selectie_id: str):
    s = db.werkgebied_bronselecties
    row = (await conn.execute(select(s).where(s.c.id == selectie_id, s.c.werkgebied_id == werkgebied_id,
                                              s.c.verwijderd.is_(None)))).first()
    if row is None:
        raise HTTPException(404, "Bronselectie bestaat niet.")
    return row


async def wijzig_bron(werkgebied_id: str, selectie_id: str, w: BronselectieWijziging, actor: str) -> dict:
    velden = {k: (v.value if hasattr(v, "value") else v) for k, v in w.model_dump().items()
              if k in w.model_fields_set and k != "verwachte_revisie" and v is not None}
    async with _gewijzigd(werkgebied_id, w.verwachte_revisie, actor, "bron-gewijzigd",
                          {"selectie": selectie_id, "velden": sorted(velden)}) as (conn, _):
        await _selectie_onder_slot(conn, werkgebied_id, selectie_id)
        if velden:
            await conn.execute(update(db.werkgebied_bronselecties)
                               .where(db.werkgebied_bronselecties.c.id == selectie_id).values(**velden))
    return await haal(werkgebied_id)


async def verwijder_bron(werkgebied_id: str, selectie_id: str, verwacht: int, actor: str) -> dict:
    s = db.werkgebied_bronselecties
    async with db.get_engine().connect() as conn:
        bron_iri = (await conn.execute(select(s.c.bron_iri).where(s.c.id == selectie_id))).scalar()
    async with _gewijzigd(werkgebied_id, verwacht, actor, "bron-verwijderd",
                          {"selectie": selectie_id, "bron_iri": bron_iri or ""}) as (conn, _):
        await _selectie_onder_slot(conn, werkgebied_id, selectie_id)
        await conn.execute(update(s).where(s.c.id == selectie_id).values(verwijderd=db.utcnow()))
        # Kwam de bron uit een voorstel van Lex, dan is hij weer een voorstel (fase A). Geen nieuwe run
        # nodig: de vorige vond hem al, met zijn bewijs.
        # Ook als alleen een lid van de kandidaat de selectie was, en er geen ander deel meer opgenomen staat.
        k = db.bron_kandidaten
        rest = set((await conn.execute(select(s.c.bron_iri).where(
            s.c.werkgebied_id == werkgebied_id, s.c.verwijderd.is_(None)))).scalars())
        for kid, kiri in (await conn.execute(select(k.c.id, k.c.bron_iri).where(
                k.c.werkgebied_id == werkgebied_id, k.c.status == "opgenomen"))).all():
            van_deze = onder_pad(bron_iri or "", kiri)
            if van_deze and not any(onder_pad(i, kiri) for i in rest):
                await conn.execute(update(k).where(k.c.werkgebied_id == werkgebied_id, k.c.id == kid).values(
                    status="voorgesteld", besloten_door=None, besloten_op=None, gewijzigd=db.utcnow()))
    return await haal(werkgebied_id)


async def audit(werkgebied_id: str, limit: int | None = 100) -> list[dict]:
    a = db.werkgebied_audit
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(a).where(a.c.werkgebied_id == werkgebied_id)
                                   .order_by(a.c.id.desc()).limit(limit))).all()
    return [{"id": r.id, "actor": r.actor, "actie": r.actie, "detail": r.detail,
             "tijdstip": db.aware(r.tijdstip).isoformat()} for r in rows]
