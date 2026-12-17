"""Juridische scenario's: opslag, revisies, audit en het accorderen (G10b, plan methode-gaten fase 2b).

Het patroon is dat van een open punt (`open_punt_store`) en een afleidingsregel:

- **Eén schrijfpad** (`_gewijzigd_in`): het rij-slot op het werkgebied, dan op het scenario. `verwachte_revisie` → 412,
  daarna revisie +1, een volledige kopie in `scenario_revisies` en een regel in `werkgebied_audit` (acties
  `scenario-*`). Een wijziging van de inhoud maakt een geaccordeerd scenario weer een concept.
- **Wat een scenario noemt, bestaat.** Bij schrijven toetst de store elke verwijzing: het praktijkvoorbeeld en de
  bronselecties van dit werkgebied, een ander scenario als `variant_van`, een begrip, een markering en een relatie uit de
  catalogus van het type dat bij het rechtsgevolg hoort (creëert, wijzigt, beëindigt). Een onbekende is een 422, en een
  vervangen of verworpen markering of relatie telt als onbekend (`NIET_ACTUEEL`), net als een begrip buiten het
  werkgebied. Bij lezen draagt elke verwijzing `bestaat`: een markering kan later verdwijnen of verworpen worden, en het
  scenario blijft dan staan.
- **De identiteit** volgt de skill: het scenario heet S01, S02 (`nr`, nooit opnieuw uitgegeven), een stap S01.3 (de
  plaats in de tijd). Elke stap houdt een eigen `id`, zodat een koppeling met een deelvraag (fase 2c) een andere
  volgorde overleeft.
- **Eén happy scenario per werkgebied**; de rest zijn varianten, op `volgorde` van gangbaar naar zeldzaam.
"""
from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, func, insert, select, update

from . import db, jas_relaties, scenario_controle, scenario_naspelen, weergavestatus
from .annotatie_v2_contracts import Lifecycle
from .scenario_contracts import RELATIETYPE, Besluit, Effect, ScenarioAanmaak, ScenarioWijziging, Volgorde
from .scenario_voorstel import actueel, geldt
from .werkgebied_store import _audit as werkgebied_audit, toets_revisie, werkgebied_rij

#: Zoveel scenario's gaan mee in het werkgebied (de context van Lex); de rest staat in de lijst.
MAX_SAMENVATTING = 20


def _iso(t) -> str | None:
    return db.aware(t).isoformat() if t else None


def sid(nr: int) -> str:
    """De S-ID van de skill: S01, S02, …"""
    return f"S{nr:02d}"


def _niet_gevonden() -> HTTPException:
    return HTTPException(404, {"fout": "niet_gevonden", "melding": "Dit scenario bestaat niet (meer)."})


# --- verwijzingen ----------------------------------------------------------------------------------------

def _rechtsbetrekkingen(stap: dict) -> list[dict]:
    return [*stap.get("toestand_voor", []), *stap.get("toestand_na", []),
            *(g["rechtsbetrekking"] for g in stap.get("rechtsgevolgen", []))]


def _verwijzingen(inhoud: dict) -> list[tuple[str, str]]:
    """Elke (soort, id) die de inhoud noemt."""
    uit: list[tuple[str, str]] = []
    if inhoud.get("praktijkvoorbeeld_id"):
        uit.append(("praktijkvoorbeeld", inhoud["praktijkvoorbeeld_id"]))
    if inhoud.get("variant_van"):
        uit.append(("scenario", inhoud["variant_van"]))
    for stap in inhoud.get("stappen", []):
        feit = stap.get("rechtsfeit") or {}
        uit += [(s, feit[k]) for s, k in (("markering", "markering_id"), ("begrip", "begrip_id")) if feit.get(k)]
        uit += [(b["soort"], b["id"]) for b in stap.get("bronnen", [])]
        for rb in _rechtsbetrekkingen(stap):
            if rb.get("verwijzing"):
                uit.append((rb["verwijzing"]["soort"], rb["verwijzing"]["id"]))
            uit += [(b["soort"], b["id"]) for b in rb.get("bronnen", [])]
        uit += [("relatie", g["grondslag"]["relatie_id"]) for g in stap.get("rechtsgevolgen", []) if g.get("grondslag")]
    return uit


def _kort(tekst: str, n: int = 120) -> str:
    tekst = " ".join((tekst or "").split())
    return tekst if len(tekst) <= n else tekst[: n - 1].rstrip() + "…"


async def _praktijkvoorbeelden(conn, werkgebied_id: str, wg_row, ids: set[str]) -> list[tuple[str, str, str]]:
    return [(v["id"], v.get("tekst", ""), "") for v in wg_row.praktijkvoorbeelden or [] if v["id"] in ids]


async def _scenarios(conn, werkgebied_id: str, wg_row, ids: set[str]) -> list[tuple[str, str, str]]:
    t = db.scenarios
    return [(row.id, f"{sid(row.nr)} {(row.inhoud or {}).get('naam', '')}", "") for row in (await conn.execute(
        select(t.c.id, t.c.nr, t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id, t.c.id.in_(ids)))).all()]


async def _bronselecties(conn, werkgebied_id: str, wg_row, ids: set[str]) -> list[tuple[str, str, str]]:
    b = db.werkgebied_bronselecties
    return [(row.id, row.label, "") for row in (await conn.execute(select(b.c.id, b.c.label).where(
        b.c.werkgebied_id == werkgebied_id, b.c.verwijderd.is_(None), b.c.id.in_(ids)))).all()]


async def _begrippen(conn, werkgebied_id: str, wg_row, ids: set[str]) -> list[tuple[str, str, str]]:
    """De begrippen in beeld bij dit werkgebied (de eigen en de gebruikte generieke): een begrip van een ander werkgebied
    bestaat voor dit scenario niet."""
    from .begrip_store import in_werkgebied  # begrip_store leest de scenario's
    g = db.begrippen
    return [(row.id, (row.inhoud or {}).get("naam", ""), "") for row in (await conn.execute(
        select(g.c.id, g.c.inhoud).where(g.c.id.in_(ids), in_werkgebied(werkgebied_id)))).all()]


async def _markeringen(conn, werkgebied_id: str, wg_row, ids: set[str]) -> list[tuple[str, str, str, bool]]:
    """De markeringen die er nog zijn en actueel zijn (`scenario_voorstel.actueel`): een vervangen of verworpen markering
    telt niet als bron (`NIET_ACTUEEL`, api/CLAUDE.md §*Annotaties*)."""
    e = db.annotatie_v2_elementen
    uit = []
    for row in (await conn.execute(select(e.c.id, e.c.inhoud).where(e.c.id.in_(ids)))).all():
        inhoud = row.inhoud or {}
        if actueel(inhoud):
            uit.append((row.id, inhoud.get("tekst", ""), inhoud.get("klasse", ""),
                        inhoud.get("lifecycle") == Lifecycle.voorgesteld.value))
    return uit


async def _relaties(conn, werkgebied_id: str, wg_row, ids: set[str]) -> list[tuple[str, str, str]]:
    """De relaties die meetellen (`scenario_voorstel.geldt`): een afgewezen of vervangen relatie is geen grondslag."""
    r = db.annotatie_v2_relaties
    uit = []
    for row in (await conn.execute(select(r.c.id, r.c.inhoud).where(r.c.id.in_(ids)))).all():
        if not geldt(row.inhoud or {}):
            continue
        type_ = (row.inhoud or {}).get("type", "")
        uit.append((row.id, (jas_relaties.RELATIETYPEN.get(type_) or {}).get("leesvorm", type_), type_))
    return uit


#: Per soort verwijzing de lezer: (id, label, type) van wat er nu is. Eén query per soort die het scenario noemt.
_LEZERS = {"praktijkvoorbeeld": _praktijkvoorbeelden, "scenario": _scenarios, "bronselectie": _bronselecties,
           "begrip": _begrippen, "markering": _markeringen, "relatie": _relaties}


async def _bestaande(conn, werkgebied_id: str, wg_row, noemt: list[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    """Welke verwijzingen er nu zijn, met wat ze zijn: `{type, label}` (het type alleen bij een relatie of markering; het
    label is wat de werkplek toont: de naam van een begrip, de tekst van een markering). Wat ontbreekt, staat er niet in."""
    per: dict[str, set[str]] = {}
    for soort, i in noemt:
        per.setdefault(soort, set()).add(i)
    uit: dict[tuple[str, str], dict] = {}
    for soort, lees in _LEZERS.items():
        if per.get(soort):
            for i, label, type_, *voorstel in await lees(conn, werkgebied_id, wg_row, per[soort]):
                uit[(soort, i)] = {"type": type_, "label": _kort(label), "voorstel": bool(voorstel and voorstel[0])}
    return uit


async def _toets_verwijzingen(conn, werkgebied_id: str, wg_row, inhoud: dict, eigen_id: str = "") -> None:
    er = await _bestaande(conn, werkgebied_id, wg_row, _verwijzingen(inhoud))
    onbekend = [{"soort": s, "id": i} for s, i in dict.fromkeys(_verwijzingen(inhoud)) if (s, i) not in er]
    if onbekend:
        raise HTTPException(422, {"fout": "onbekend", "verwijzingen": onbekend,
                                  "melding": "Het scenario noemt iets dat niet in dit werkgebied bestaat, of niet "
                                             "actueel is (verworpen of vervangen): "
                                             + ", ".join(f"{x['soort']} {x['id']}" for x in onbekend) + "."})
    if eigen_id and inhoud.get("variant_van") == eigen_id:
        raise HTTPException(422, {"fout": "variant_van", "melding": "Een scenario is geen variant van zichzelf."})
    if eigen_id and inhoud.get("variant_van") and await _in_kring(conn, werkgebied_id, eigen_id, inhoud["variant_van"]):
        # Een kring (S01 variant van S02, S02 van S01) is nergens meer te wissen: elk heeft een variant (409).
        raise HTTPException(422, {"fout": "variant_van", "melding": "Dat maakt een kring van varianten: het scenario "
                                                                    "waarvan dit een variant wordt, is er zelf een van."})
    for n, stap in enumerate(inhoud.get("stappen", []), start=1):
        for g in stap.get("rechtsgevolgen", []):
            if not g.get("grondslag"):
                continue
            verwacht, type_ = RELATIETYPE[Effect(g["effect"])], er[("relatie", g["grondslag"]["relatie_id"])]["type"]
            if type_ != verwacht:
                raise HTTPException(422, {"fout": "grondslag_type", "stap": n, "relatie_id": g["grondslag"]["relatie_id"],
                                          "melding": f"Stap {n}: een rechtsbetrekking die {g['effect']}, rust op een "
                                                     f"relatie {verwacht}, niet op {type_ or 'een ander type'}."})


async def _in_kring(conn, werkgebied_id: str, eigen_id: str, variant_van: str) -> bool:
    """Komt de keten `variant_van` vanaf dit scenario weer bij `eigen_id` uit? Eén lezing van het werkgebied."""
    t = db.scenarios
    ouder = {r.id: (r.inhoud or {}).get("variant_van") or "" for r in (await conn.execute(
        select(t.c.id, t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id))).all()}
    gezien, huidig = set(), variant_van
    while huidig and huidig not in gezien:
        if huidig == eigen_id:
            return True
        gezien.add(huidig)
        huidig = ouder.get(huidig, "")
    return False


# --- lezen -----------------------------------------------------------------------------------------------

def _label(er: dict, soort: str, i: str) -> str:
    return (er.get((soort, i)) or {}).get("label", "")


def _met_bestaat(x: dict, er: dict, soort: str, sleutel: str = "id") -> dict:
    """Een verwijzing zoals de client haar leest: of ze nog bestaat, en wat ze is (`label`). Een markering die de jurist
    nog niet beoordeelde, draagt `voorstel: true`: de rechtsbetrekking heeft een verwijzing, maar die rust op een
    voorstel van de keten (fase 5c, bevinding 5). Dat voorbehoud toont de werkplek en het rapport."""
    gevonden = er.get((soort, x[sleutel]))
    uit = {**x, "bestaat": gevonden is not None, "label": gevonden["label"] if gevonden else ""}
    if soort == "markering":
        uit["voorstel"] = bool(gevonden and gevonden.get("voorstel"))
    return uit


def _rb(rb: dict, er: dict) -> dict:
    """Een rechtsbetrekking zoals de client haar leest: met de stand en `bestaat` bij elke verwijzing."""
    uit = {**rb, "stand": "geanalyseerd" if rb.get("verwijzing") else "nog_niet_geanalyseerd",
           "bronnen": [_met_bestaat(b, er, b["soort"]) for b in rb.get("bronnen", [])]}
    if rb.get("verwijzing"):
        uit["verwijzing"] = _met_bestaat(rb["verwijzing"], er, rb["verwijzing"]["soort"])
    return uit


def _stap(stap: dict, label: str, er: dict) -> dict:
    feit = stap.get("rechtsfeit")
    return {**stap, "nr": label,
            "rechtsfeit": {**feit,
                           **({"markering_bestaat": ("markering", feit["markering_id"]) in er,
                               "markering_label": _label(er, "markering", feit["markering_id"])} if feit.get("markering_id") else {}),
                           **({"begrip_bestaat": ("begrip", feit["begrip_id"]) in er,
                               "begrip_label": _label(er, "begrip", feit["begrip_id"])} if feit.get("begrip_id") else {})}
            if feit else None,
            "toestand_voor": [_rb(x, er) for x in stap.get("toestand_voor", [])],
            "toestand_na": [_rb(x, er) for x in stap.get("toestand_na", [])],
            "rechtsgevolgen": [{**g, "rechtsbetrekking": _rb(g["rechtsbetrekking"], er),
                                "grondslag": _met_bestaat(g["grondslag"], er, "relatie", "relatie_id")
                                if g.get("grondslag") else None} for g in stap.get("rechtsgevolgen", [])],
            "bronnen": [_met_bestaat(b, er, b["soort"]) for b in stap.get("bronnen", [])]}


def _scenario(row, er: dict, nrs: dict[str, int]) -> dict:
    inhoud = row.inhoud
    s = sid(row.nr)
    return {"id": row.id, "werkgebied_id": row.werkgebied_id, "sid": s, "nr": row.nr, "volgorde": row.volgorde,
            "status": row.status, "revisie": row.revisie, "naam": inhoud["naam"], "happy": bool(inhoud.get("happy")),
            "variant_van_sid": sid(nrs[inhoud["variant_van"]]) if inhoud.get("variant_van") in nrs else "",
            "inhoud": {**inhoud, "stappen": [_stap(x, f"{s}.{n}", er)
                                             for n, x in enumerate(inhoud.get("stappen", []), start=1)]},
            "besluit": row.besluit, "herkomst": row.herkomst, "aangemaakt_door": row.aangemaakt_door,
            "aangemaakt": _iso(row.aangemaakt), "gewijzigd": _iso(row.gewijzigd)}


def _sorteer(rows) -> list:
    """Het happy scenario eerst, dan de varianten op volgorde (van gangbaar naar zeldzaam), dan op nummer."""
    return sorted(rows, key=lambda r: (not r.inhoud.get("happy"), r.volgorde, r.nr))


async def _lees(conn, werkgebied_id: str, rows) -> list[dict]:
    wg_row = await werkgebied_rij(conn, werkgebied_id)
    t = db.scenarios
    nrs = {r.id: r.nr for r in (await conn.execute(select(t.c.id, t.c.nr).where(t.c.werkgebied_id == werkgebied_id))).all()}
    er = await _bestaande(conn, werkgebied_id, wg_row, [v for r in rows for v in _verwijzingen(r.inhoud)])
    per_stap = await _deelvragen_per_stap(conn, [st["id"] for r in rows for st in r.inhoud.get("stappen", []) if st.get("id")])
    uit = [_scenario(r, er, nrs) for r in rows]
    signalen = await scenario_controle.signalen_in(conn, werkgebied_id, rows)
    naspelingen = await scenario_naspelen.laatste_in(conn, rows)
    for sc in uit:
        for st in sc["inhoud"]["stappen"]:
            st["deelvragen"] = per_stap.get(st.get("id", ""), [])
        # G10e: de signalen van 3c (open en besloten) en de laatste naspeling, met `opnieuw_naspelen`.
        sc["signalen"] = signalen.get(sc["id"], {"open": [], "besloten": []})
        sc["naspeling"] = naspelingen.get(sc["id"])
        sc["stand"] = weergavestatus.van_scenario(sc["status"], naspeling=sc["naspeling"],
                                                  open_signalen=len(sc["signalen"]["open"]))
    return uit


async def haal(werkgebied_id: str, scenario_id: str) -> dict:
    t = db.scenarios
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        row = (await conn.execute(select(t).where(t.c.id == scenario_id, t.c.werkgebied_id == werkgebied_id))).first()
        if row is None:
            raise _niet_gevonden()
        return (await _lees(conn, werkgebied_id, [row]))[0]


async def voorstel(werkgebied_id: str, scenario_id: str) -> dict:
    """Het stapvoorstel uit de relaties (G10e, fase 5b; `scenario_voorstel`): per stap `toen`, `voorstel`, `overnemen`,
    de verschillen en de gaten, op de revisie van nu. Alleen lezen. Elke verwijzing draagt `bestaat` en `label`, zoals
    bij `haal`; wie overneemt, stuurt de stap terug in de contractvorm (PATCH met `verwachte_revisie` = `revisie`)."""
    from . import scenario_voorstel as sv
    t, e, r = db.scenarios, db.annotatie_v2_elementen, db.annotatie_v2_relaties
    async with db.get_engine().connect() as conn:
        wg_row = await werkgebied_rij(conn, werkgebied_id)
        row = (await conn.execute(select(t).where(t.c.id == scenario_id, t.c.werkgebied_id == werkgebied_id))).first()
        if row is None:
            raise _niet_gevonden()
        stappen = (row.inhoud or {}).get("stappen", [])
        feiten = {(st.get("rechtsfeit") or {}).get("markering_id", "") for st in stappen} - {""}
        # In SQL gefilterd op type en de kant *van* (review api, 8 dec 2026), niet de hele relatietabel.
        relaties = [x.inhoud for x in (await conn.execute(select(r.c.inhoud).where(
            r.c.inhoud["type"].as_string().in_(sorted(sv.EFFECT_VAN)),
            r.c.inhoud[("van", "id")].as_string().in_(sorted(feiten))))).all()
                    if x.inhoud and x.inhoud.get("type") in sv.EFFECT_VAN] if feiten else []
        per_feit = sv.relaties_per_rechtsfeit(relaties, feiten)
        ids = feiten | {x["naar"]["id"] for lijst in per_feit.values() for x in lijst if x["naar"].get("soort") == "element"}
        elementen = {x.id: dict(x.inhoud or {}) for x in (await conn.execute(
            select(e.c.id, e.c.inhoud).where(e.c.id.in_(sorted(ids)))))} if ids else {}
        rijen = sv.per_stap(stappen, [x for lijst in per_feit.values() for x in lijst], elementen, sid(row.nr))
        noemt = [v for s in rijen for deel in ("toen", "voorstel") for v in _verwijzingen({"stappen": [s[deel]]})]
        er = await _bestaande(conn, werkgebied_id, wg_row, noemt)

    def lees(deel: dict) -> dict:
        return {"toestand_voor": [_rb(x, er) for x in deel["toestand_voor"]],
                "toestand_na": [_rb(x, er) for x in deel["toestand_na"]],
                "rechtsgevolgen": [{**g, "rechtsbetrekking": _rb(g["rechtsbetrekking"], er),
                                    "grondslag": _met_bestaat(g["grondslag"], er, "relatie", "relatie_id")
                                    if g.get("grondslag") else None} for g in deel["rechtsgevolgen"]]}
    stappen_uit = [{**s, **{d: lees(s[d]) for d in ("toen", "voorstel", "overnemen")}} for s in rijen]
    return {"scenario_id": row.id, "sid": sid(row.nr), "revisie": row.revisie, "status": row.status,
            "telling": sv.telling(rijen), "stappen": stappen_uit}


async def stappen_in(conn, werkgebied_id: str) -> dict[str, dict]:
    """Elke stap van de scenario's van dit werkgebied, op id (G10d): waar hij staat (S01.2), de gebeurtenis, of er een
    bron bij is en of hij buiten het werkgebied valt. Wat hier niet staat, is geen geldige stap meer."""
    t = db.scenarios
    uit: dict[str, dict] = {}
    for r in (await conn.execute(select(t.c.id, t.c.nr, t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id))).all():
        s = sid(r.nr)
        for n, st in enumerate((r.inhoud or {}).get("stappen", []), start=1):
            if st.get("id"):
                uit[st["id"]] = {"id": st["id"], "scenario_id": r.id, "sid": s, "nr": f"{s}.{n}",
                                 "gebeurtenis": st.get("gebeurtenis", ""), "met_bron": bool(st.get("bronnen")),
                                 "buiten_werkgebied": buiten_tekst(st)}
    return uit


def buiten_tekst(stap: dict) -> str:
    """Wat er over een stap buiten het werkgebied te zeggen valt: de reden, of zonder reden dat hij erbuiten valt (de reden
    is optioneel, besluit gebruiker 10 dec 2026). Leeg als de stap binnen het werkgebied valt."""
    b = stap.get("buiten_werkgebied")
    if not b:
        return ""
    return (b.get("reden") or "").strip() or "valt buiten het werkgebied"


async def stap_van(conn, werkgebied_id: str, scenario_id: str, stap_id: str) -> dict:
    """Eén stap van één scenario van dit werkgebied; 404 als het scenario of de stap er niet (meer) is."""
    t = db.scenarios
    row = (await conn.execute(select(t.c.id, t.c.nr, t.c.inhoud).where(
        t.c.id == scenario_id, t.c.werkgebied_id == werkgebied_id))).first()
    if row is None:
        raise _niet_gevonden()
    for n, st in enumerate((row.inhoud or {}).get("stappen", []), start=1):
        if st.get("id") == stap_id:
            return {"id": stap_id, "sid": sid(row.nr), "nr": f"{sid(row.nr)}.{n}", "gebeurtenis": st.get("gebeurtenis", "")}
    raise HTTPException(404, {"fout": "stap_niet_gevonden", "melding": "Deze stap staat niet (meer) in dit scenario."})


async def _deelvragen_per_stap(conn, stap_ids: list[str]) -> dict[str, list[str]]:
    """Per stap de actieve deelvragen die eraan hangen (G10d), in de volgorde van de deelvragen."""
    if not stap_ids:
        return {}
    d, k = db.werkgebied_deelvragen, db.werkgebied_deelvraag_koppelingen
    rows = (await conn.execute(select(k.c.doel_id, d.c.id).join_from(k, d, k.c.deelvraag_id == d.c.id).where(
        k.c.soort == "stap", k.c.doel_id.in_(stap_ids), d.c.verwijderd.is_(None), d.c.status == "actief")
        .order_by(d.c.volgorde, d.c.aangemaakt, d.c.id))).all()
    uit: dict[str, list[str]] = {}
    for r in rows:
        uit.setdefault(r.doel_id, []).append(r.id)
    return uit


async def lijst(werkgebied_id: str) -> list[dict]:
    """Alle scenario's van het werkgebied: het happy scenario eerst, dan de varianten van gangbaar naar zeldzaam."""
    t = db.scenarios
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        rows = (await conn.execute(select(t).where(t.c.werkgebied_id == werkgebied_id))).all()
        return await _lees(conn, werkgebied_id, _sorteer(rows))


def kort(s: dict) -> dict:
    """Een scenario in één regel, voor het werkgebied (de context van Lex) en het artefactoverzicht."""
    stappen = s["inhoud"].get("stappen", [])
    return {"id": s["id"], "sid": s["sid"], "naam": s["naam"], "happy": s["happy"], "status": s["status"],
            "stand": s["stand"], "variant_van": s["variant_van_sid"], "praktijkvoorbeeld_id": s["inhoud"].get("praktijkvoorbeeld_id", ""),
            "rechtssubject": (s["inhoud"].get("rechtssubject") or {}).get("rol", ""),
            "stappen": len(stappen), "buiten_werkgebied": sum(1 for x in stappen if x.get("buiten_werkgebied"))}


async def samenvatting(werkgebied_id: str) -> dict:
    """De scenario's in het kort, met een telling per status; het happy scenario eerst."""
    alle = await lijst(werkgebied_id)
    return {"telling": {st: sum(1 for s in alle if s["status"] == st) for st in ("concept", "geaccordeerd")},
            "per_stand": weergavestatus.tellers(s["stand"] for s in alle),
            "scenarios": [kort(s) for s in alle[:MAX_SAMENVATTING]], "afgekapt": max(0, len(alle) - MAX_SAMENVATTING)}


async def revisies(werkgebied_id: str, scenario_id: str, limit: int = 100) -> list[dict]:
    await haal(werkgebied_id, scenario_id)
    t = db.scenario_revisies
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(t).where(t.c.scenario_id == scenario_id).order_by(t.c.revisie.desc())
                                   .limit(limit))).all()
    return [{"revisie": r.revisie, "actie": r.actie, "detail": r.detail, "status": r.status, "inhoud": r.inhoud,
             "actor": r.actor, "tijdstip": _iso(r.tijdstip)} for r in rows]


# --- schrijven -------------------------------------------------------------------------------------------

def _nieuw_stap_id() -> str:
    return "st-" + uuid.uuid4().hex[:10]


def _met_stap_ids(inhoud: dict, oud: dict | None = None) -> dict:
    """Een bestaande stap houdt zijn id; een nieuwe (zonder id, of met een id dat dit scenario niet kent) krijgt er een."""
    bekend = {x["id"] for x in (oud or {}).get("stappen", [])}
    return {**inhoud, "stappen": [{**x, "id": x["id"] if x.get("id") in bekend else _nieuw_stap_id()}
                                  for x in inhoud.get("stappen", [])]}


async def _toets_happy(conn, werkgebied_id: str, inhoud: dict, eigen_id: str = "") -> None:
    """Hoogstens één happy scenario per werkgebied (409): de rest is een variant."""
    if not inhoud.get("happy"):
        return
    t = db.scenarios
    for r in (await conn.execute(select(t.c.id, t.c.nr, t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id))).all():
        if r.id != eigen_id and r.inhoud.get("happy"):
            raise HTTPException(409, {"fout": "al_een_happy", "scenario_id": r.id, "sid": sid(r.nr),
                                      "melding": f"{sid(r.nr)} is al het happy scenario van dit werkgebied. Maak dit "
                                                 "een variant, of maak dat scenario eerst een variant."})


async def _hoogste_uitgegeven(conn, werkgebied_id: str) -> int:
    """Het hoogste nummer dat dit werkgebied ooit uitgaf, ook aan een gewist scenario (uit de audit): een S-ID wordt niet
    opnieuw uitgegeven, zodat een oud rapport of gesprek dat S02 noemt, niet ineens een ander scenario bedoelt."""
    a = db.werkgebied_audit
    details = (await conn.execute(select(a.c.detail).where(a.c.werkgebied_id == werkgebied_id,
                                                           a.c.actie == "scenario-aangemaakt"))).scalars().all()
    return max((int(d["sid"][1:]) for d in details if str((d or {}).get("sid", ""))[1:].isdigit()), default=0)


async def _revisieregel(conn, werkgebied_id, scenario_id, revisie, actie, detail, status, inhoud, actor, tijdstip):
    await conn.execute(insert(db.scenario_revisies).values(
        scenario_id=scenario_id, revisie=revisie, werkgebied_id=werkgebied_id, actie=actie, detail=detail,
        status=status, inhoud=inhoud, actor=actor, tijdstip=tijdstip))


async def maak(werkgebied_id: str, invoer: ScenarioAanmaak, actor: str) -> dict:
    inhoud = _met_stap_ids(invoer.inhoud.model_dump(mode="json"))
    scenario_id, nu = str(uuid.uuid4()), db.utcnow()
    t = db.scenarios
    async with db.get_engine().begin() as conn:
        wg_row = await werkgebied_rij(conn, werkgebied_id, slot=True)
        await _toets_verwijzingen(conn, werkgebied_id, wg_row, inhoud)
        await _toets_happy(conn, werkgebied_id, inhoud)
        hoogste = (await conn.execute(select(func.max(t.c.nr), func.max(t.c.volgorde))
                                      .where(t.c.werkgebied_id == werkgebied_id))).first()
        nr, volgorde = max(hoogste[0] or 0, await _hoogste_uitgegeven(conn, werkgebied_id)) + 1, (hoogste[1] or 0) + 1
        await conn.execute(insert(t).values(
            id=scenario_id, werkgebied_id=werkgebied_id, nr=nr, volgorde=volgorde, status="concept", revisie=1,
            inhoud=inhoud, besluit=None, herkomst=invoer.herkomst.value, aangemaakt_door=actor, aangemaakt=nu,
            gewijzigd=nu))
        detail = {"sid": sid(nr), "naam": inhoud["naam"], "happy": inhoud["happy"], "herkomst": invoer.herkomst.value,
                  "stappen": len(inhoud["stappen"])}
        await _revisieregel(conn, werkgebied_id, scenario_id, 1, "scenario-aangemaakt", detail, "concept", inhoud,
                            actor, nu)
        await werkgebied_audit(conn, werkgebied_id, actor, "scenario-aangemaakt",
                               {**detail, "scenario_id": scenario_id, "scenario_revisie": 1})
    return await haal(werkgebied_id, scenario_id)


@asynccontextmanager
async def _gewijzigd_in(conn, werkgebied_id: str, scenario_id: str, verwacht: int, actor: str, actie: str,
                        detail: dict):
    """Werkgebiedslot, scenarioslot, revisietoets; daarna revisie +1, revisiekopie en audit. De aanroeper muteert via
    `stand` (`inhoud`, `status`, `besluit`, `geen_wijziging`)."""
    t = db.scenarios
    wg_row = await werkgebied_rij(conn, werkgebied_id, slot=True)
    row = (await conn.execute(select(t).where(t.c.id == scenario_id, t.c.werkgebied_id == werkgebied_id)
                              .with_for_update())).first()
    if row is None:
        raise _niet_gevonden()
    toets_revisie(row.revisie, verwacht, "dit scenario")
    stand: dict[str, Any] = {"inhoud": row.inhoud, "status": row.status, "besluit": row.besluit,
                             "geen_wijziging": False, "wg_row": wg_row}
    yield row, stand  # NOSONAR: na de yield staat het wegschrijven, dat alleen bij succes mag; bij een fout niets schrijven is bedoeld
    if stand["geen_wijziging"]:
        return
    nieuw, nu = row.revisie + 1, db.utcnow()
    await conn.execute(update(t).where(t.c.id == scenario_id).values(
        revisie=nieuw, gewijzigd=nu, status=stand["status"], inhoud=stand["inhoud"], besluit=stand["besluit"]))
    await _revisieregel(conn, werkgebied_id, scenario_id, nieuw, actie, detail, stand["status"], stand["inhoud"], actor, nu)
    await werkgebied_audit(conn, werkgebied_id, actor, actie,
                           {**detail, "sid": sid(row.nr), "status": stand["status"], "scenario_id": scenario_id,
                            "scenario_revisie": nieuw})


def _gewijzigde_velden(oud: dict, nieuw: dict) -> list[str]:
    return sorted(k for k in {*oud, *nieuw} if oud.get(k) != nieuw.get(k))


async def wijzig(werkgebied_id: str, scenario_id: str, w: ScenarioWijziging, actor: str, *, agent: bool = False) -> dict:
    """De hele inhoud vervangen: naam, voorbeeld, rechtssubject, de stappen. Een stap met een bekend id blijft die stap.
    Een geaccordeerd scenario wordt weer een concept. Dat mag alleen de jurist: accorderen en heropenen zijn van hem, dus
    het agent-token (`agent`) krijgt op een geaccordeerd scenario een 409 `geaccordeerd` (review api, 8 dec 2026)."""
    detail: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, scenario_id, w.verwachte_revisie, actor, "scenario-gewijzigd",
                                 detail) as (row, stand):
            nieuw = _met_stap_ids(w.inhoud.model_dump(mode="json"), row.inhoud)
            if nieuw == row.inhoud:
                stand["geen_wijziging"] = True
            elif agent and row.status == "geaccordeerd":
                raise HTTPException(409, {"fout": "geaccordeerd", "status": row.status, "melding":
                                          "Dit scenario is geaccordeerd. Lex wijzigt het niet; heropen het eerst als "
                                          "je het wilt aanvullen."})
            else:
                await _toets_verwijzingen(conn, werkgebied_id, stand["wg_row"], nieuw, scenario_id)
                await _toets_happy(conn, werkgebied_id, nieuw, scenario_id)
                detail["velden"] = _gewijzigde_velden(row.inhoud, nieuw)
                detail["stappen"] = len(nieuw["stappen"])
                if row.status == "geaccordeerd":
                    detail["heropend"] = True
                stand.update(inhoud=nieuw, status="concept", besluit=None)
    return await haal(werkgebied_id, scenario_id)


async def accordeer(werkgebied_id: str, scenario_id: str, b: Besluit, actor: str) -> dict:
    """De jurist is akkoord met dit scenario. Een scenario zonder stappen is nog niets om mee akkoord te gaan (422)."""
    reden = b.reden.strip()
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, scenario_id, b.verwachte_revisie, actor, "scenario-geaccordeerd",
                                 {"reden": reden} if reden else {}) as (row, stand):
            if row.status == "geaccordeerd":
                stand["geen_wijziging"] = True
            elif not row.inhoud.get("stappen"):
                raise HTTPException(422, {"fout": "geen_stappen", "melding": "Dit scenario heeft nog geen stappen."})
            else:
                stand.update(status="geaccordeerd", besluit={"door": actor, "op": db.utcnow().isoformat(), "reden": reden})
    return await haal(werkgebied_id, scenario_id)


async def heropen(werkgebied_id: str, scenario_id: str, b: Besluit, actor: str) -> dict:
    reden = b.reden.strip()
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, scenario_id, b.verwachte_revisie, actor, "scenario-heropend",
                                 {"reden": reden} if reden else {}) as (row, stand):
            if row.status == "concept":
                stand["geen_wijziging"] = True
            else:
                stand.update(status="concept", besluit=None)
    return await haal(werkgebied_id, scenario_id)


async def zet_volgorde(werkgebied_id: str, v: Volgorde, actor: str) -> list[dict]:
    """De scenario's van gangbaar naar zeldzaam. Alle ids van het werkgebied, elk één keer (422 anders). Geen revisie
    van een scenario: de volgorde is geen inhoud. Wel een auditregel."""
    t = db.scenarios
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        rows = (await conn.execute(select(t.c.id, t.c.nr, t.c.volgorde).where(t.c.werkgebied_id == werkgebied_id))).all()
        if sorted(v.ids) != sorted(r.id for r in rows) or len(set(v.ids)) != len(v.ids):
            raise HTTPException(422, {"fout": "volgorde", "melding": "Geef elk scenario van dit werkgebied één keer."})
        nrs = {r.id: r.nr for r in rows}
        for n, i in enumerate(v.ids, start=1):
            await conn.execute(update(t).where(t.c.id == i).values(volgorde=n))
        await werkgebied_audit(conn, werkgebied_id, actor, "scenario-volgorde", {"volgorde": [sid(nrs[i]) for i in v.ids]})
    return await lijst(werkgebied_id)


async def verwijder(werkgebied_id: str, scenario_id: str, verwacht: int, actor: str) -> dict:
    """Echt wissen, zoals een open punt: het scenario en zijn revisies. De audit blijft. Een scenario waarvan een ander
    een variant is, wis je pas als die variant losgemaakt is (409)."""
    t = db.scenarios
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = (await conn.execute(select(t).where(t.c.id == scenario_id, t.c.werkgebied_id == werkgebied_id)
                                  .with_for_update())).first()
        if row is None:
            raise _niet_gevonden()
        toets_revisie(row.revisie, verwacht, "dit scenario")
        varianten = [sid(r.nr) for r in (await conn.execute(select(t.c.nr, t.c.inhoud).where(
            t.c.werkgebied_id == werkgebied_id))).all() if r.inhoud.get("variant_van") == scenario_id]
        if varianten:
            raise HTTPException(409, {"fout": "heeft_varianten", "varianten": sorted(varianten),
                                      "melding": f"{', '.join(sorted(varianten))} is een variant van dit scenario."})
        await conn.execute(delete(db.scenario_revisies).where(db.scenario_revisies.c.scenario_id == scenario_id))
        await scenario_naspelen.wis_bij(conn, scenario_id)
        await conn.execute(delete(t).where(t.c.id == scenario_id))
        await werkgebied_audit(conn, werkgebied_id, actor, "scenario-verwijderd",
                               {"scenario_id": scenario_id, "sid": sid(row.nr), "naam": row.inhoud["naam"],
                                "status": row.status})
    return {"verwijderd": scenario_id}
