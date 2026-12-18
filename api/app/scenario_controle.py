"""De controle van 1e (G10d, plan methode-gaten fase 2c): deelvragen en gebeurtenissen verbonden.

Elke deelvraag hoort bij een of meer gebeurtenissen uit een scenario, en elke gebeurtenis bij een of meer deelvragen.
Wat geen tegenhanger heeft, staat gemotiveerd buiten het werkgebied (skill wetsanalyse, `references/juridisch-scenario.md`).
Deterministisch, uit Postgres. De werkplek, het rapport en later de toets van G5 lezen deze ene functie; er is geen
tweede telling.

- `deelvragen_zonder_stap`: actieve deelvragen zonder geldige stap en zonder `buiten_scenario`. Een deelvraag over het
  begrippenkader hoeft geen gebeurtenis te hebben (K5); ze staat hier alleen als ze aan een stap hing die verdween.
- `stappen_zonder_deelvraag`: stappen zonder deelvraag en zonder `buiten_werkgebied`.
- `scenarios_zonder_happy`: de scenario's van een werkgebied dat er wel heeft, maar geen happy scenario.

Fase 2e (G10e) voegt twee dingen toe, ook deterministisch:

- **De controles van M02 §3.6.1** in `controle` onder `onderbouwing`, met een eigen `in_orde` (de `in_orde` bovenaan
  blijft die van 1e): `rechtsfeiten_zonder_bron`, `rechtsbetrekkingen_zonder_bron` (in een toestand) en
  `rechtsfeiten_zonder_gevolg`. Een stap buiten het werkgebied telt niet mee. Een bron is een bron van de stap, een
  markering die er nog is, of een begrip met een passage (`Bronstand`, dezelfde voorwaarde als de herleiding).
- **De signalen van 3c** (`signalen`, per scenario): een begrip op een rechtsbetrekking of rechtsfeit dat in geen stap
  voorkomt, een stap die een vervangen begrip noemt (met de opvolger), een rechtsfeit zonder bron, en *opnieuw
  naspelen* (K4). Over de eerste drie beslist de jurist met *hoort er niet in* (`scenario_signaalbesluiten`, sleutel
  soort plus het id van het begrip of de stap); zo'n signaal verdwijnt tot de sleutel verandert. Lex vult niets aan.
"""
from __future__ import annotations

from typing import Any, NamedTuple

from sqlalchemy import select

from . import db
from .scenario_contracts import BESLISBAAR, SignaalSoort
from .werkgebied_contracts import DeelvraagSoort
from .werkgebied_store import werkgebied_rij

#: De klassen waarvan een dragende passage een begrip een plek in het scenario geeft (3c, signaal 1).
SCENARIO_KLASSEN = frozenset({"Rechtsbetrekking", "Rechtsfeit"})


# --- wat een stap noemt ----------------------------------------------------------------------------------

def _betrekkingen(stap: dict) -> list[dict]:
    return [*stap.get("toestand_voor", []), *stap.get("toestand_na", []),
            *(g["rechtsbetrekking"] for g in stap.get("rechtsgevolgen", []))]


def genoemd(stap: dict) -> tuple[set[str], set[str]]:
    """De begrippen en markeringen die een stap noemt: in het rechtsfeit, een toestand of een rechtsgevolg."""
    begrippen, markeringen = set(), set()
    feit = stap.get("rechtsfeit") or {}
    if feit.get("begrip_id"):
        begrippen.add(feit["begrip_id"])
    if feit.get("markering_id"):
        markeringen.add(feit["markering_id"])
    for rb in _betrekkingen(stap):
        v = rb.get("verwijzing") or {}
        if v.get("soort") == "begrip":
            begrippen.add(v["id"])
        elif v.get("soort") == "markering":
            markeringen.add(v["id"])
    return begrippen, markeringen


def heeft_rechtsfeit(stap: dict) -> bool:
    feit = stap.get("rechtsfeit") or {}
    return bool(feit.get("markering_id") or feit.get("begrip_id"))


class Bronstand(NamedTuple):
    """Wat in de stappen een bron draagt: de markeringen die er nog zijn en actueel zijn, en de begrippen met een passage
    (`begrip_store.met_passage`, dezelfde voorwaarde als de herleiding)."""
    markeringen: set[str]
    begrippen: set[str]

    def draagt(self, verwijzing: dict | None) -> bool:
        v = verwijzing or {}
        return v.get("id", "") in {"markering": self.markeringen, "begrip": self.begrippen}.get(v.get("soort", ""), ())


def rechtsfeit_met_bron(stap: dict, bron: Bronstand) -> bool:
    """Een rechtsfeit heeft een bron als de stap er een draagt, als het rechtsfeit een markering is die er nog is (de
    markering staat in de wettekst), of een begrip met een passage (die staat in de wettekst)."""
    feit = stap.get("rechtsfeit") or {}
    return bool(stap.get("bronnen")) or bron.draagt({"soort": "markering", "id": feit.get("markering_id", "")}) \
        or bron.draagt({"soort": "begrip", "id": feit.get("begrip_id", "")})


def betrekking_met_bron(rb: dict, bron: Bronstand) -> bool:
    return bool(rb.get("bronnen")) or bron.draagt(rb.get("verwijzing"))


def _binnen(stap: dict) -> bool:
    return not stap.get("buiten_werkgebied")


async def bronstand(conn, werkgebied_id: str, scenarios) -> Bronstand:
    """De bronstand van wat deze scenario's noemen, in hoogstens twee queries."""
    from .begrip_store import met_passage
    stappen = [st for r in scenarios for st in (r.inhoud or {}).get("stappen", [])]
    ids = {m for st in stappen for m in genoemd(st)[1]}
    ids |= {b["id"] for st in stappen
            for b in [*st.get("bronnen", []), *(x for rb in _betrekkingen(st) for x in rb.get("bronnen", []))]
            if b["soort"] == "markering"}
    begrippen = {b for st in stappen for b in genoemd(st)[0]}
    from .scenario_voorstel import actueel
    e, k = db.annotatie_v2_elementen, db.begrip_koppelingen
    # Alleen een actuele markering is een bron: een vervangen of verworpen markering niet (`NIET_ACTUEEL`).
    er = {x.id for x in (await conn.execute(select(e.c.id, e.c.inhoud["lifecycle"].as_string().label("lifecycle"))
                                             .where(e.c.id.in_(ids)))).all()
          if actueel({"lifecycle": x.lifecycle})} if ids else set()
    met = set((await conn.execute(select(k.c.begrip_id).distinct().where(
        met_passage(werkgebied_id), k.c.begrip_id.in_(begrippen))))) if begrippen else set()
    return Bronstand(er, {r[0] for r in met})


def _stapregel(r, n: int, st: dict) -> dict:
    from .scenario_store import sid
    return {"scenario_id": r.id, "sid": sid(r.nr), "id": st.get("id", ""), "nr": f"{sid(r.nr)}.{n}",
            "gebeurtenis": st.get("gebeurtenis", "")}


def onderbouwing(scenarios, bron: Bronstand) -> dict:
    """De controles van M02 §3.6.1 over de stappen van deze scenario's: elk rechtsfeit en elke rechtsbetrekking in een
    toestand heeft een bron, en elk rechtsfeit een rechtsgevolg. Puur."""
    zonder_bron, rb_zonder_bron, zonder_gevolg = [], [], []
    for r in scenarios:
        for n, st in enumerate((r.inhoud or {}).get("stappen", []), start=1):
            if not _binnen(st):
                continue
            regel = _stapregel(r, n, st)
            if heeft_rechtsfeit(st) and not rechtsfeit_met_bron(st, bron):
                zonder_bron.append(regel)
            if heeft_rechtsfeit(st) and not st.get("rechtsgevolgen"):
                zonder_gevolg.append(regel)
            for toestand in ("voor", "na"):
                for rb in st.get(f"toestand_{toestand}", []):
                    if not betrekking_met_bron(rb, bron):
                        rb_zonder_bron.append({**regel, "toestand": toestand, "tekst": rb.get("tekst", ""),
                                               "verwijzing": rb.get("verwijzing")})
    uit = {"rechtsfeiten_zonder_bron": zonder_bron, "rechtsbetrekkingen_zonder_bron": rb_zonder_bron,
           "rechtsfeiten_zonder_gevolg": zonder_gevolg}
    return {**uit, "in_orde": not any(uit.values())}


async def controle_in(conn, werkgebied_id: str) -> dict:
    from . import scenario_store, werkgebied_deelvragen
    vragen = [d for d in await werkgebied_deelvragen.lijst_in(conn, werkgebied_id) if d["status"] == "actief"]
    stappen = await scenario_store.stappen_in(conn, werkgebied_id)
    k = db.werkgebied_deelvraag_koppelingen
    ooit = set((await conn.execute(select(k.c.deelvraag_id).where(
        k.c.soort == "stap", k.c.deelvraag_id.in_([d["id"] for d in vragen])))).scalars()) if vragen else set()

    def zonder(d: dict) -> bool:
        if d["stappen"] or d["buiten_scenario"]:
            return False
        # Een begrippenkadervraag mag zonder gebeurtenis; alleen een koppeling die wegviel, meldt hem.
        return d["soort"] != DeelvraagSoort.begrippenkader.value or d["id"] in ooit

    gekoppeld = {x for d in vragen for x in d["stappen"]}
    t = db.scenarios
    scenarios = (await conn.execute(select(t.c.id, t.c.nr, t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id)
                                    .order_by(t.c.volgorde, t.c.nr))).all()
    zonder_happy = [] if any(r.inhoud.get("happy") for r in scenarios) else [
        {"id": r.id, "sid": scenario_store.sid(r.nr), "naam": r.inhoud.get("naam", "")} for r in scenarios]
    uit: dict[str, Any] = {
        "deelvragen_zonder_stap": [{"id": d["id"], "vraag": d["vraag"], "soort": d["soort"],
                                    "stap_verdwenen": d["id"] in ooit} for d in vragen if zonder(d)],
        "stappen_zonder_deelvraag": [{k_: st[k_] for k_ in ("id", "scenario_id", "sid", "nr", "gebeurtenis")}
                                     for st in stappen.values() if st["id"] not in gekoppeld and not st["buiten_werkgebied"]],
        "scenarios_zonder_happy": zonder_happy,
    }
    uit["in_orde"] = not any(uit.values())
    uit["onderbouwing"] = onderbouwing(scenarios, await bronstand(conn, werkgebied_id, scenarios))
    uit["telling"] = {"deelvragen": len(vragen), "stappen": len(stappen), "scenarios": len(scenarios),
                      "deelvragen_buiten_scenario": sum(1 for d in vragen if d["buiten_scenario"] and not d["stappen"]),
                      "stappen_buiten_werkgebied": sum(1 for st in stappen.values() if st["buiten_werkgebied"])}
    return uit


async def controle(werkgebied_id: str) -> dict:
    """De controle van 1e voor één werkgebied (404 als het er niet is)."""
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        return await controle_in(conn, werkgebied_id)


# --- 3c: de signalen per scenario --------------------------------------------------------------------------

async def dragende_begrippen(conn, werkgebied_id: str) -> dict[str, dict]:
    """Per begrip in dit werkgebied (niet vervangen) zijn naam, status, revisie, de elementen van zijn dragende passages
    (niet afgewezen) en hun klassen; de klasse van nu als het element er nog is, anders die van het bewijs."""
    from .begrip_store import DRAGEND, in_werkgebied
    k, b, e = db.begrip_koppelingen, db.begrippen, db.annotatie_v2_elementen
    rows = (await conn.execute(select(k.c.begrip_id, k.c.element_id, k.c.bewijs, b.c.status, b.c.revisie, b.c.inhoud)
                               .join_from(k, b, k.c.begrip_id == b.c.id).where(
        k.c.werkgebied_id == werkgebied_id, k.c.verwijderd.is_(None), k.c.rol.in_(DRAGEND),
        k.c.beoordeling != "afgewezen", b.c.status != "vervangen", in_werkgebied(werkgebied_id)))).all()
    klasse_nu = {r.id: (r.inhoud or {}).get("klasse", "") for r in (await conn.execute(select(e.c.id, e.c.inhoud).where(
        e.c.id.in_({r.element_id for r in rows})))).all()} if rows else {}
    uit: dict[str, dict] = {}
    for r in rows:
        x = uit.setdefault(r.begrip_id, {"id": r.begrip_id, "naam": (r.inhoud or {}).get("naam", ""), "status": r.status,
                                         "revisie": r.revisie, "elementen": set(), "klassen": set()})
        x["elementen"].add(r.element_id)
        x["klassen"].add(klasse_nu.get(r.element_id) or (r.bewijs or {}).get("klasse", ""))
    return uit


def _melding(soort: SignaalSoort, **x) -> str:
    if soort is SignaalSoort.begrip_zonder_stap:
        return (f"Het begrip “{x['naam']}” rust op een {x['klasse']}, maar komt in geen stap van een scenario voor. "
                "Hoort hier een stap bij, of een variant?")
    if soort is SignaalSoort.vervangen_begrip:
        opv = f" De opvolger is “{x['opvolger']}”." if x.get("opvolger") else ""
        return f"{', '.join(x['nrs'])} noemt het begrip “{x['naam']}”, dat vervangen is.{opv}"
    if soort is SignaalSoort.rechtsfeit_zonder_bron:
        return f"{x['nr']} heeft een rechtsfeit, maar geen bron."
    return (f"Het scenario veranderde na de naspeling op revisie {x['revisie']}. Speel het opnieuw na.")


async def signalen_in(conn, werkgebied_id: str, rows) -> dict[str, dict]:
    """Per scenario (`rows`: rijen van `db.scenarios`) de signalen van 3c en *opnieuw naspelen*: `open` en `besloten`
    (met het besluit). Eén keer lezen voor alle scenario's samen."""
    from . import begrip_store, scenario_naspelen
    from .scenario_store import sid
    if not rows:
        return {}
    t, b, sb = db.scenarios, db.begrippen, db.scenario_signaalbesluiten
    alle = (await conn.execute(select(t.c.id, t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id))).all()
    dragend = await dragende_begrippen(conn, werkgebied_id)
    per_element: dict[str, set[str]] = {}
    for x in dragend.values():
        for el in x["elementen"]:
            per_element.setdefault(el, set()).add(x["id"])

    def begrippen_van(stap: dict) -> set[str]:
        direct, markeringen = genoemd(stap)
        return direct | {bid for m in markeringen for bid in per_element.get(m, ())}
    in_een_stap = {bid for r in alle for st in (r.inhoud or {}).get("stappen", []) for bid in begrippen_van(st)}
    direct = {bid for r in rows for st in (r.inhoud or {}).get("stappen", []) for bid in genoemd(st)[0]}
    begripstand = {r.id: (r.status, (r.inhoud or {}).get("naam", "")) for r in (await conn.execute(
        select(b.c.id, b.c.status, b.c.inhoud).where(b.c.id.in_(direct)))).all()} if direct else {}
    opvolging = await begrip_store._opvolging(conn, werkgebied_id) if any(
        s_ == "vervangen" for s_, _ in begripstand.values()) else {}
    er = await bronstand(conn, werkgebied_id, rows)
    besluiten = {(r.scenario_id, r.sleutel): {"reden": r.reden, "door": r.door, "op": db.aware(r.op).isoformat()}
                 for r in (await conn.execute(select(sb).where(sb.c.scenario_id.in_([r.id for r in rows])))).all()}
    naspelingen = await scenario_naspelen.laatste_in(conn, rows)

    zonder_stap = [x for bid, x in sorted(dragend.items(), key=lambda kv: kv[1]["naam"].lower())
                   if bid not in in_een_stap and x["klassen"] & SCENARIO_KLASSEN]
    uit: dict[str, dict] = {}
    for r in rows:
        s = sid(r.nr)
        lijst: list[dict[str, Any]] = []
        stappen = [(f"{s}.{n}", st) for n, st in enumerate((r.inhoud or {}).get("stappen", []), start=1)]
        for x in zonder_stap:
            klasse = "rechtsfeit" if x["klassen"] & SCENARIO_KLASSEN == {"Rechtsfeit"} else "rechtsbetrekking"
            lijst.append({"soort": SignaalSoort.begrip_zonder_stap, "sleutel": f"begrip_zonder_stap:{x['id']}",
                          "begrip": {"id": x["id"], "naam": x["naam"]}, "stappen": [],
                          "melding": _melding(SignaalSoort.begrip_zonder_stap, naam=x["naam"], klasse=klasse)})
        vervangen: dict[str, list] = {}
        for nr, st in stappen:
            for bid in sorted(genoemd(st)[0]):
                if begripstand.get(bid, ("", ""))[0] == "vervangen":
                    vervangen.setdefault(bid, []).append((nr, st))
        for bid, waar in vervangen.items():
            opv = (opvolging.get(bid) or {}).get("vervangen_door")
            naam = begripstand[bid][1]
            lijst.append({"soort": SignaalSoort.vervangen_begrip, "sleutel": f"vervangen_begrip:{bid}",
                          "begrip": {"id": bid, "naam": naam},
                          "opvolger": {"id": opv["begrip_id"], "naam": opv["naam"]} if opv else None,
                          "stappen": [{"id": st.get("id", ""), "nr": nr, "gebeurtenis": st.get("gebeurtenis", "")}
                                      for nr, st in waar],
                          "melding": _melding(SignaalSoort.vervangen_begrip, naam=naam, nrs=[nr for nr, _ in waar],
                                              opvolger=opv["naam"] if opv else "")})
        for nr, st in stappen:
            if _binnen(st) and heeft_rechtsfeit(st) and not rechtsfeit_met_bron(st, er):
                lijst.append({"soort": SignaalSoort.rechtsfeit_zonder_bron,
                              "sleutel": f"rechtsfeit_zonder_bron:{st.get('id', '')}",
                              "stappen": [{"id": st.get("id", ""), "nr": nr, "gebeurtenis": st.get("gebeurtenis", "")}],
                              "melding": _melding(SignaalSoort.rechtsfeit_zonder_bron, nr=nr)})
        nasp = naspelingen.get(r.id)
        if nasp and nasp["opnieuw_naspelen"]:
            lijst.append({"soort": SignaalSoort.opnieuw_naspelen, "sleutel": f"opnieuw_naspelen:{nasp['id']}",
                          "stappen": [], "naspeling_id": nasp["id"],
                          "melding": _melding(SignaalSoort.opnieuw_naspelen, revisie=nasp["scenario_revisie"])})
        open_: list[dict] = []
        besloten: list[dict] = []
        for x in lijst:
            soort: SignaalSoort = x["soort"]
            y = {**x, "soort": soort.value, "beslisbaar": soort in BESLISBAAR}
            besluit = besluiten.get((r.id, y["sleutel"]))
            (besloten if besluit else open_).append({**y, "besluit": besluit} if besluit else y)
        uit[r.id] = {"open": open_, "besloten": besloten}
    return uit


async def signalen(werkgebied_id: str, scenario_id: str) -> dict:
    """De signalen van 3c voor één scenario (404 als het werkgebied of het scenario er niet is)."""
    from .scenario_store import _niet_gevonden
    t = db.scenarios
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        row = (await conn.execute(select(t).where(t.c.id == scenario_id, t.c.werkgebied_id == werkgebied_id))).first()
        if row is None:
            raise _niet_gevonden()
        return (await signalen_in(conn, werkgebied_id, [row]))[scenario_id]
