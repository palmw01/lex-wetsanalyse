"""Het naspelen van een scenario (4a) en de besluiten over de signalen van 3c (G10e, plan methode-gaten fase 2e).

Zonder Lex en zonder rekenen: de jurist loopt de stappen van één revisie van het scenario langs en zegt per stap of het
klopt, met de geaccordeerde begrippen en regels van die stap ernaast (`context`).

- **Eén naspeling hoort bij één revisie** (K4): `scenario_revisie`. Verandert de inhoud van het scenario daarna, dan is
  de naspeling een historisch feit: oordelen kan niet meer (409 `scenario_gewijzigd`), en het scenario draagt het signaal
  *opnieuw naspelen*. Accorderen of heropenen verandert de inhoud niet, dus dat telt niet als een wijziging.
- **Per stap een oordeel**: `klopt`, `klopt_niet` of `onduidelijk` (dat laatste alleen met een reden). Een `klopt_niet`
  maakt een open punt (soort onderzoekspunt) aan de stap, in dezelfde transactie (`open_punt_store.maak_in`, aanhaking
  `stap` met het scenario). Een oordeel wijzigen mag zolang het scenario gelijk is; een tweede `klopt_niet` op dezelfde
  stap maakt geen tweede punt.
- **Afgerond** zodra elke stap een oordeel heeft. Klopte alles, dan legt `begrippen` de geaccordeerde begrippen van de
  stappen vast met hun revisie (V3). De status *gevalideerd* zet dit niet: dat is G6 (fase 3).
- **Een besluit over een signaal** (*hoort er niet in*) staat in `scenario_signaalbesluiten` op de sleutel van het
  signaal; terugnemen wist het. Geen revisie van het scenario, wel de audit.

Sloten: het werkgebied (rij-slot), dan het scenario; zoals `scenario_store`.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, insert, select, update

from . import db
from .scenario_contracts import BESLISBAAR, Oordeel, SignaalBesluit, SignaalSoort, StapOordeel
from .werkgebied_store import _audit as werkgebied_audit, werkgebied_rij

OORDELEN = tuple(o.value for o in Oordeel)


def _iso(t) -> str | None:
    return db.aware(t).isoformat() if t else None


def _niet_gevonden() -> HTTPException:
    return HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze naspeling bestaat niet (meer)."})


async def _scenario(conn, werkgebied_id: str, scenario_id: str, slot: bool = False):
    from .scenario_store import _niet_gevonden as scenario_weg
    t = db.scenarios
    q = select(t).where(t.c.id == scenario_id, t.c.werkgebied_id == werkgebied_id)
    row = (await conn.execute(q.with_for_update() if slot else q)).first()
    if row is None:
        raise scenario_weg()
    return row


async def _inhoud_op(conn, scenario_id: str, revisie: int) -> dict:
    r = db.scenario_revisies
    return (await conn.execute(select(r.c.inhoud).where(r.c.scenario_id == scenario_id, r.c.revisie == revisie))).scalar() or {}


def _telling(stappen: list[dict], oordelen: dict) -> dict:
    uit = {o: 0 for o in OORDELEN}
    for st in stappen:
        o = (oordelen.get(st.get("id", "")) or {}).get("oordeel")
        if o:
            uit[o] += 1
    return {**uit, "open": len(stappen) - sum(uit.values())}


def _naspeling(row, inhoud_toen: dict, inhoud_nu: dict | None, sid: str) -> dict:
    stappen = inhoud_toen.get("stappen", [])
    oordelen = row.oordelen or {}
    return {"id": row.id, "scenario_id": row.scenario_id, "scenario_revisie": row.scenario_revisie, "door": row.door,
            "begonnen": _iso(row.begonnen), "afgerond": _iso(row.afgerond),
            "actueel": inhoud_nu is not None and inhoud_toen == inhoud_nu,
            "telling": _telling(stappen, oordelen), "begrippen": row.begrippen,
            "stappen": [{"id": st.get("id", ""), "nr": f"{sid}.{n}", "gebeurtenis": st.get("gebeurtenis", ""),
                         **(oordelen.get(st.get("id", "")) or {})} for n, st in enumerate(stappen, start=1)]}


async def laatste_in(conn, rows) -> dict[str, dict]:
    """Per scenario de laatste naspeling in het kort, met `opnieuw_naspelen`: de inhoud veranderde na die naspeling.

    Loopt er een nieuwe naspeling op dezelfde inhoud als de laatste afgeronde, dan telt de afgeronde tot de nieuwe af is
    (review dec 2026, AW5): opnieuw naspelen haalt een gevalideerd scenario niet terug naar Geaccordeerd zolang het loopt.
    `lopend` is dan het id van de nieuwe."""
    n = db.scenario_naspelingen
    ids = [r.id for r in rows]
    laatste: dict[str, Any] = {}
    afgerond: dict[str, Any] = {}
    for x in (await conn.execute(select(n).where(n.c.scenario_id.in_(ids)).order_by(n.c.begonnen, n.c.id))).all():
        laatste[x.scenario_id] = x
        if x.afgerond is not None:
            afgerond[x.scenario_id] = x
    # De inhoud van elke genaspeelde revisie in één leesronde, niet één query per scenario (plan methode-gaten fase 3
    # §7: de toets leest dit voor elk scenario). De ruimere selectie op id én revisie filtert hieronder op het paar.
    r_ = db.scenario_revisies
    paren = {(x.scenario_id, x.scenario_revisie) for x in [*laatste.values(), *afgerond.values()]}
    inhoud: dict[tuple[str, int], dict] = {}
    if paren:
        q = select(r_.c.scenario_id, r_.c.revisie, r_.c.inhoud).where(
            r_.c.scenario_id.in_({s for s, _ in paren}), r_.c.revisie.in_({v for _, v in paren}))
        inhoud = {(s, v): i or {} for s, v, i in (await conn.execute(q)).all() if (s, v) in paren}
    uit: dict[str, dict] = {}
    for r in rows:
        x = laatste.get(r.id)
        if x is None:
            continue
        toen = inhoud.get((r.id, x.scenario_revisie), {})
        lopend = ""
        vorige = afgerond.get(r.id)
        if x.afgerond is None and vorige is not None and inhoud.get((r.id, vorige.scenario_revisie), {}) == toen:
            x, lopend = vorige, x.id
        stappen = toen.get("stappen", [])
        uit[r.id] = {"id": x.id, "scenario_revisie": x.scenario_revisie, "door": x.door, "begonnen": _iso(x.begonnen),
                     "afgerond": _iso(x.afgerond), "telling": _telling(stappen, x.oordelen or {}),
                     "opnieuw_naspelen": toen != r.inhoud, **({"lopend": lopend} if lopend else {})}
    return uit


async def lijst(werkgebied_id: str, scenario_id: str) -> list[dict]:
    from .scenario_store import sid
    n = db.scenario_naspelingen
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        sc = await _scenario(conn, werkgebied_id, scenario_id)
        rows = (await conn.execute(select(n).where(n.c.scenario_id == scenario_id)
                                   .order_by(n.c.begonnen.desc(), n.c.id))).all()
        return [_naspeling(x, await _inhoud_op(conn, scenario_id, x.scenario_revisie), sc.inhoud, sid(sc.nr)) for x in rows]


async def haal(werkgebied_id: str, scenario_id: str, naspeling_id: str) -> dict:
    from .scenario_store import sid
    n = db.scenario_naspelingen
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        sc = await _scenario(conn, werkgebied_id, scenario_id)
        x = (await conn.execute(select(n).where(n.c.id == naspeling_id, n.c.scenario_id == scenario_id))).first()
        if x is None:
            raise _niet_gevonden()
        return _naspeling(x, await _inhoud_op(conn, scenario_id, x.scenario_revisie), sc.inhoud, sid(sc.nr))


async def begin(werkgebied_id: str, scenario_id: str, actor: str) -> tuple[dict, bool]:
    """Een naspeling op de revisie van nu. Loopt er al een op dezelfde inhoud die nog niet af is, dan die (`nieuw`
    False). Een scenario zonder stappen is niets om na te spelen (422)."""
    from .scenario_store import sid
    n = db.scenario_naspelingen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        sc = await _scenario(conn, werkgebied_id, scenario_id, slot=True)
        if not sc.inhoud.get("stappen"):
            raise HTTPException(422, {"fout": "geen_stappen", "melding": "Dit scenario heeft nog geen stappen."})
        for x in (await conn.execute(select(n).where(n.c.scenario_id == scenario_id, n.c.afgerond.is_(None)))).all():
            if await _inhoud_op(conn, scenario_id, x.scenario_revisie) == sc.inhoud:
                return _naspeling(x, sc.inhoud, sc.inhoud, sid(sc.nr)), False
        nid, nu = str(uuid.uuid4()), db.utcnow()
        await conn.execute(insert(n).values(id=nid, werkgebied_id=werkgebied_id, scenario_id=scenario_id,
                                            scenario_revisie=sc.revisie, door=actor, begonnen=nu, afgerond=None,
                                            oordelen={}, begrippen=None))
        await werkgebied_audit(conn, werkgebied_id, actor, "scenario-naspeling-begonnen",
                               {"scenario_id": scenario_id, "sid": sid(sc.nr), "naspeling_id": nid,
                                "scenario_revisie": sc.revisie})
        rij = (await conn.execute(select(n).where(n.c.id == nid))).one()
        return _naspeling(rij, sc.inhoud, sc.inhoud, sid(sc.nr)), True


def _vraag(nr: str, gebeurtenis: str, s: str, reden: str) -> str:
    vraag = f"Bij het naspelen van {s} klopt stap {nr} “{gebeurtenis}” niet"
    return (vraag + f": {reden}" if reden else vraag + ".")[:2000]


async def oordeel(werkgebied_id: str, scenario_id: str, naspeling_id: str, stap_id: str, o: StapOordeel,
                  actor: str) -> dict:
    """Het oordeel over één stap. `klopt_niet` maakt een open punt aan de stap; is elke stap beoordeeld, dan is de
    naspeling afgerond, en klopte alles, dan legt ze de geaccordeerde begrippen van de stappen vast."""
    from . import open_punt_store
    from .scenario_store import sid
    n = db.scenario_naspelingen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        sc = await _scenario(conn, werkgebied_id, scenario_id, slot=True)
        x = (await conn.execute(select(n).where(n.c.id == naspeling_id, n.c.scenario_id == scenario_id)
                                .with_for_update())).first()
        if x is None:
            raise _niet_gevonden()
        toen = await _inhoud_op(conn, scenario_id, x.scenario_revisie)
        if toen != sc.inhoud:
            raise HTTPException(409, {"fout": "scenario_gewijzigd", "melding":
                                      f"Het scenario veranderde na revisie {x.scenario_revisie}. Deze naspeling is "
                                      "afgesloten; begin een nieuwe."})
        s = sid(sc.nr)
        plek = next(((f"{s}.{i}", st) for i, st in enumerate(toen.get("stappen", []), start=1)
                     if st.get("id") == stap_id), None)
        if plek is None:
            raise HTTPException(404, {"fout": "stap_niet_gevonden", "melding": "Deze stap staat niet in dit scenario."})
        nr, stap = plek
        oordelen = dict(x.oordelen or {})
        vorig = oordelen.get(stap_id) or {}
        nu = db.utcnow()
        nieuw = {"oordeel": o.oordeel.value, "reden": o.reden, "door": actor, "op": nu.isoformat(),
                 "open_punt_id": vorig.get("open_punt_id", "")}
        if (vorig.get("oordeel"), vorig.get("reden")) == (nieuw["oordeel"], nieuw["reden"]):
            return _naspeling(x, toen, sc.inhoud, s)
        if o.oordeel is Oordeel.klopt_niet and not nieuw["open_punt_id"]:
            nieuw["open_punt_id"] = await open_punt_store.maak_in(conn, werkgebied_id, {
                "soort": "onderzoekspunt", "vraag": _vraag(nr, stap.get("gebeurtenis", ""), s, o.reden),
                "hangt_aan": [{"soort": "stap", "id": stap_id, "geval": "", "rol": "", "scenario": scenario_id}],
                "lezingen": [], "te_toetsen": [],
                "toelichting": f"Vastgelegd bij het naspelen van {s} {sc.inhoud.get('naam', '')} (revisie "
                               f"{x.scenario_revisie})."}, "jurist", actor)
        oordelen[stap_id] = nieuw
        stappen = toen.get("stappen", [])
        af = all(st.get("id") in oordelen for st in stappen)
        alles_klopt = af and all(oordelen[st["id"]]["oordeel"] == Oordeel.klopt.value for st in stappen)
        begrippen = None
        if alles_klopt:
            ctx = await context_in(conn, werkgebied_id, toen)
            gezien: dict[str, dict] = {}
            for st in ctx:
                for b in st["begrippen"]:
                    if b["status"] == "geaccordeerd":
                        gezien.setdefault(b["id"], {k: b[k] for k in ("id", "naam", "revisie")})
            begrippen = sorted(gezien.values(), key=lambda b: (b["naam"].lower(), b["id"]))
        await conn.execute(update(n).where(n.c.id == naspeling_id).values(
            oordelen=oordelen, afgerond=(x.afgerond or nu) if af else None, begrippen=begrippen))
        await werkgebied_audit(conn, werkgebied_id, actor, "scenario-stap-nagespeeld",
                               {"scenario_id": scenario_id, "sid": s, "naspeling_id": naspeling_id, "stap": nr,
                                "oordeel": nieuw["oordeel"], **({"reden": o.reden} if o.reden else {}),
                                **({"open_punt_id": nieuw["open_punt_id"]} if nieuw["open_punt_id"] else {})})
        if af and x.afgerond is None:
            await werkgebied_audit(conn, werkgebied_id, actor, "scenario-nagespeeld",
                                   {"scenario_id": scenario_id, "sid": s, "naspeling_id": naspeling_id,
                                    "scenario_revisie": x.scenario_revisie, **_telling(stappen, oordelen)})
        rij = (await conn.execute(select(n).where(n.c.id == naspeling_id))).one()
        return _naspeling(rij, toen, sc.inhoud, s)


# --- de besluiten over de signalen ------------------------------------------------------------------------

async def besluit(werkgebied_id: str, scenario_id: str, b: SignaalBesluit, actor: str) -> dict:
    """*Hoort er niet in*: alleen voor een signaal dat er nu is en waarover de jurist beslist (422 anders). Een signaal
    met een besluit nog eens: de reden wordt de nieuwe."""
    from . import scenario_controle
    from .scenario_store import sid
    t = db.scenario_signaalbesluiten
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        sc = await _scenario(conn, werkgebied_id, scenario_id, slot=True)
        sig = (await scenario_controle.signalen_in(conn, werkgebied_id, [sc]))[scenario_id]
        signaal = next((x for x in [*sig["open"], *sig["besloten"]] if x["sleutel"] == b.sleutel), None)
        if signaal is None or SignaalSoort(signaal["soort"]) not in BESLISBAAR:
            raise HTTPException(422, {"fout": "onbekend_signaal", "melding":
                                      "Dit signaal staat niet (meer) bij dit scenario, of je beslist er niet over."})
        nu = db.utcnow()
        bestaand = (await conn.execute(select(t.c.id).where(t.c.scenario_id == scenario_id,
                                                           t.c.sleutel == b.sleutel))).scalar()
        if bestaand:
            await conn.execute(update(t).where(t.c.id == bestaand).values(reden=b.reden, door=actor, op=nu))
        else:
            await conn.execute(insert(t).values(id=str(uuid.uuid4()), werkgebied_id=werkgebied_id,
                                                scenario_id=scenario_id, sleutel=b.sleutel, reden=b.reden, door=actor,
                                                op=nu))
        await werkgebied_audit(conn, werkgebied_id, actor, "scenario-signaal-besloten",
                               {"scenario_id": scenario_id, "sid": sid(sc.nr), "sleutel": b.sleutel,
                                "soort": signaal["soort"], "reden": b.reden})
        return (await scenario_controle.signalen_in(conn, werkgebied_id, [sc]))[scenario_id]


async def neem_terug(werkgebied_id: str, scenario_id: str, sleutel: str, actor: str) -> dict:
    """Het besluit terugnemen: het signaal staat weer open (als het er nog is). Geen besluit: 404."""
    from . import scenario_controle
    from .scenario_store import sid
    t = db.scenario_signaalbesluiten
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        sc = await _scenario(conn, werkgebied_id, scenario_id, slot=True)
        weg = await conn.execute(delete(t).where(t.c.scenario_id == scenario_id, t.c.sleutel == sleutel))
        if not weg.rowcount:
            raise HTTPException(404, {"fout": "geen_besluit", "melding": "Over dit signaal is niets besloten."})
        await werkgebied_audit(conn, werkgebied_id, actor, "scenario-signaal-heropend",
                               {"scenario_id": scenario_id, "sid": sid(sc.nr), "sleutel": sleutel})
        return (await scenario_controle.signalen_in(conn, werkgebied_id, [sc]))[scenario_id]


async def wis_bij(conn, scenario_id: str) -> None:
    """Een gewist scenario neemt zijn naspelingen en besluiten mee; de open punten aan zijn stappen blijven staan."""
    for t in (db.scenario_naspelingen, db.scenario_signaalbesluiten):
        await conn.execute(delete(t).where(t.c.scenario_id == scenario_id))


# --- wat de jurist naast een stap ziet ----------------------------------------------------------------------

def _markeringen_en_selecties(stap: dict) -> tuple[set[str], set[str]]:
    from .scenario_controle import _betrekkingen, genoemd
    markeringen = set(genoemd(stap)[1])
    selecties: set[str] = set()
    for bron in [*stap.get("bronnen", []), *(x for rb in _betrekkingen(stap) for x in rb.get("bronnen", []))]:
        (markeringen if bron["soort"] == "markering" else selecties).add(bron["id"])
    return markeringen, selecties


async def stapselectie(conn, werkgebied_id: str, inhoud: dict) -> list[dict]:
    """Per stap wat erbij hoort: de begrippen via de verwijzingen in de stap en via de markeringen van haar bronnen (een
    dragende passage op zo'n markering, of binnen een bronselectie van de stap), de regels via hun dragers op diezelfde
    markeringen. Eén selectie voor het naspelen (`context_in`) en de herleiding (`werkgebied_herleiding`, ingang
    scenario), zodat beide dezelfde begrippen en regels bij een stap zien. Alleen id's, uit Postgres, zonder graaf."""
    from .begrip_store import DRAGEND
    from .scenario_controle import genoemd
    from .werkgebied_store import omvat
    stappen = inhoud.get("stappen", [])
    per_stap = [(genoemd(st)[0], *_markeringen_en_selecties(st)) for st in stappen]
    sel_ids = {s for _, _, sel in per_stap for s in sel}
    s = db.werkgebied_bronselecties
    selecties = {r.id: {"bron_iri": r.bron_iri, "bereik": r.bereik} for r in (await conn.execute(
        select(s.c.id, s.c.bron_iri, s.c.bereik).where(s.c.werkgebied_id == werkgebied_id, s.c.verwijderd.is_(None),
                                                       s.c.id.in_(sel_ids)))).all()} if sel_ids else {}
    k = db.begrip_koppelingen
    koppelingen = (await conn.execute(select(k.c.begrip_id, k.c.element_id, k.c.bewijs).where(
        k.c.werkgebied_id == werkgebied_id, k.c.verwijderd.is_(None), k.c.rol.in_(DRAGEND),
        k.c.beoordeling != "afgewezen"))).all()
    d = db.regel_dragers
    dragers = (await conn.execute(select(d.c.regel_id, d.c.element_id, d.c.bewijs).where(
        d.c.werkgebied_id == werkgebied_id, d.c.verwijderd.is_(None), d.c.beoordeling != "afgewezen"))).all()

    def raakt(rij, markeringen: set[str], sel: set[str]) -> bool:
        if rij.element_id in markeringen:
            return True
        iri = (rij.bewijs or {}).get("eigenaar_iri", "")
        return bool(iri) and any(omvat(selecties[x], iri) for x in sel if x in selecties)

    return [{"stap_id": st.get("id", ""), "markeringen": m, "selecties": sel,
             "begrip_ids": direct | {r.begrip_id for r in koppelingen if raakt(r, m, sel)},
             "regel_ids": {r.regel_id for r in dragers if raakt(r, m, sel)}}
            for st, (direct, m, sel) in zip(stappen, per_stap, strict=True)]


async def context_in(conn, werkgebied_id: str, inhoud: dict) -> list[dict]:
    """Per stap de begrippen en regels die erbij horen (`stapselectie`), elk met zijn naam en status."""
    from .begrip_store import in_werkgebied
    b = db.begrippen
    stappen = inhoud.get("stappen", [])
    selectie = await stapselectie(conn, werkgebied_id, inhoud)
    begrip_ids_per = [x["begrip_ids"] for x in selectie]
    regel_ids_per = [x["regel_ids"] for x in selectie]
    alle_b = set().union(*begrip_ids_per) if begrip_ids_per else set()
    begrippen = {r.id: {"id": r.id, "naam": (r.inhoud or {}).get("naam", ""), "status": r.status, "revisie": r.revisie}
                 for r in (await conn.execute(select(b.c.id, b.c.status, b.c.revisie, b.c.inhoud).where(
                     b.c.id.in_(alle_b), in_werkgebied(werkgebied_id)))).all()} if alle_b else {}
    alle_r = set().union(*regel_ids_per) if regel_ids_per else set()
    rt = db.regels
    regelrijen = (await conn.execute(select(rt.c.id, rt.c.status, rt.c.revisie, rt.c.inhoud).where(
        rt.c.id.in_(alle_r), rt.c.werkgebied_id == werkgebied_id,
        rt.c.status.notin_(("afgewezen", "vervangen"))))).all() if alle_r else []
    namen = {r.id: (r.inhoud or {}).get("naam", "") for r in (await conn.execute(select(b.c.id, b.c.inhoud).where(
        b.c.id.in_({(x.inhoud or {}).get("regelbegrip_id", "") for x in regelrijen})))).all()} if regelrijen else {}
    regels = {r.id: {"id": r.id, "naam": namen.get((r.inhoud or {}).get("regelbegrip_id", ""), ""), "status": r.status,
                     "revisie": r.revisie} for r in regelrijen}

    def sorteer(xs):
        return sorted(xs, key=lambda x: (x["status"] != "geaccordeerd", x["naam"].lower(), x["id"]))
    return [{"stap_id": st.get("id", ""),
             "begrippen": sorteer(begrippen[i] for i in begrip_ids_per[n] if i in begrippen),
             "regels": sorteer(regels[i] for i in regel_ids_per[n] if i in regels)}
            for n, st in enumerate(stappen)]


async def context(werkgebied_id: str, scenario_id: str) -> dict:
    """De modus *naspelen*: per stap van de revisie van nu de begrippen en regels, met hun status."""
    from .scenario_store import sid
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        sc = await _scenario(conn, werkgebied_id, scenario_id)
        ctx = await context_in(conn, werkgebied_id, sc.inhoud)
        s = sid(sc.nr)
        return {"scenario_id": scenario_id, "revisie": sc.revisie,
                "stappen": [{**c, "nr": f"{s}.{n}"} for n, c in enumerate(ctx, start=1)]}
