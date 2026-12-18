"""Open punten: opslag, de keuze van de jurist, revisies en audit (L-X-1, ADR-018 §6).

Het patroon is dat van een afleidingsregel (`regel_store`), met dezelfde bouwstenen:

- **Eén schrijfpad** (`_gewijzigd_in`): het rij-slot op het werkgebied, dan op het punt. `verwachte_revisie` → 412,
  daarna revisie +1, een volledige kopie in `open_punt_revisies` en een regel in `werkgebied_audit` (acties
  `open-punt-*`).
- **Waar het aan hangt, bestaat.** Bij schrijven toetst de store elke aanhaking: een regel en een deelvraag van dit
  werkgebied, een begrip, een markering. Een onbekende is een 422. Bij lezen draagt elke aanhaking `bestaat`: een
  markering of regel kan later verdwijnen, en het punt blijft dan staan met de verwijzing (zoals een regeldrager).
- **De keuze is van de jurist** (`besluit`). De route staat niet in `agent_toegang.TOEGESTAAN`, dus het agent-token
  kan hem niet aanroepen, en de actor is het userid uit de sessie. Lex stelt lezingen voor, nooit de keuze.
- **De status volgt uit de keuze en de toetsen**: `open` zonder keuze, `gekozen` met een keuze, `getoetst` als ook
  alles wat te toetsen was, getoetst is. De client zet hem nooit zelf.
- **Een onderbouwing is geen beslissing** (G12, `onderbouw`): de route voegt bronnen met hun passage toe aan een lezing
  of aan het punt, en raakt de keuze, de status, `te_toetsen` en de regels niet. Het agent-token mag haar (Lex vond het);
  wie het vond staat bij elke bron (`door`). Alleen die route schrijft de onderbouwing: aanmaken laat haar weg, een
  PATCH neemt haar over per label, en de onderbouwing van een lezing die verdwijnt, gaat naar het punt.
"""
from __future__ import annotations

import re
import uuid
from contextlib import asynccontextmanager
from typing import Any

from bronmodel.vindplaats import plek_label
from fastapi import HTTPException
from sqlalchemy import delete, insert, select, update

from . import db, weergavestatus
from .open_punt_contracts import (
    MAX_ONDERBOUWING, Besluit, Omhangen, Onderbouwing, OnderbouwingInvoer, OpenPuntAanmaak, OpenPuntInhoud,
    OpenPuntWijziging, Soort, SOORT_NAMEN,
)
from .werkgebied_store import _audit as werkgebied_audit, toets_revisie, werkgebied_rij

#: Zoveel open punten gaan mee in het werkgebied (de context van Lex); de rest staat in de lijst.
MAX_SAMENVATTING = 40


def _iso(t) -> str | None:
    return db.aware(t).isoformat() if t else None


def geadresseerde_van(soort: str, status: str, keuze: dict | None) -> str:
    """Aan wie het punt wordt opgeleverd (G2, M03 resultaat 21; M01 h.5 §5.5.3–4). Een gesignaleerd punt gaat naar wie
    de jurist noemde; een besloten interpretatiekeuze en ontbrekend uitvoeringsbeleid zijn interpretaties en invullingen
    voor het beleid; de rest (een onderzoekspunt, een gat in de annotatie) blijft in het team (`intern`). Ook een open
    punt krijgt zo zijn geadresseerde: het staat er pas in de oplevering als het besloten is."""
    k = keuze or {}
    if status == "gesignaleerd" and k.get("geadresseerde"):
        return k["geadresseerde"]
    if soort in (Soort.interpretatiekeuze.value, Soort.ontbrekend_uitvoeringsbeleid.value):
        return "beleid"
    return "intern"


def status_van(inhoud: dict, keuze: dict | None) -> str:
    if not keuze:
        return "open"
    if keuze.get("uitkomst") == "gesignaleerd":
        return "gesignaleerd"
    toetsen = inhoud.get("te_toetsen") or []
    return "getoetst" if toetsen and all(t.get("getoetst") for t in toetsen) else "gekozen"


def lezing_zonder_grondslag(inhoud: dict, keuze: dict | None) -> str:
    """De gekozen lezing als ze nergens op rust (kwaliteitsrubriek, aspect Interpretatie: "materiële keuzes
    onderbouwd"), anders leeg. Een besluit zonder lezingen rust op zijn motivering en telt niet. Voor de werkgebiedtoets
    (G5)."""
    gekozen = (keuze or {}).get("gekozen", "")
    lezing = next((x for x in inhoud.get("lezingen") or [] if gekozen and x.get("label") == gekozen), None)
    return gekozen if lezing is not None and not lezing.get("grondslag") else ""



def zonder_vervolgstap(soort: str, status: str, inhoud: dict) -> bool:
    """Een open punt waarvan niet blijkt hoe het verder gaat (kwaliteitsrubriek, aspect Reviewbaarheid: "open vragen
    hebben impact en vervolgstap"). De impact is er altijd (`hangt_aan`, verplicht). De vervolgstap is iets wat nog getoetst
    moet worden (`te_toetsen`, niet getoetst), of de keuze tussen de lezingen van een interpretatiekeuze. Een gat in de
    annotatie noemt zijn vervolgstap zelf (de relatie leggen, of besluiten dat ze niet in deze tekst staat), en ontbrekend
    uitvoeringsbeleid heeft er een eigen regel voor (signaleren). Voor de werkgebiedtoets (G5)."""
    if status != "open" or soort in ("gat_in_de_annotatie", "ontbrekend_uitvoeringsbeleid"):
        return False
    if any(not t.get("getoetst") for t in inhoud.get("te_toetsen") or []):
        return False
    return not (soort == "interpretatiekeuze" and len(inhoud.get("lezingen") or []) >= 2)

# --- aanhakingen ---------------------------------------------------------------------------------------

async def _bestaande(conn, werkgebied_id: str, aanhakingen: list[dict]) -> set[tuple[str, str]]:
    """Welke (soort, id) er nu zijn. Een geval hoort bij een regel van dit werkgebied."""
    per: dict[str, set[str]] = {}
    for a in aanhakingen:
        per.setdefault("regel" if a["soort"] == "geval" else a["soort"], set()).add(a["id"])
    uit: set[tuple[str, str]] = set()

    async def ids(tabel, *voorwaarden) -> set[str]:
        return set((await conn.execute(select(tabel.c.id).where(*voorwaarden))).scalars().all())
    if per.get("regel"):
        r = db.regels
        uit |= {("regel", i) for i in await ids(r, r.c.werkgebied_id == werkgebied_id, r.c.id.in_(per["regel"]))}
    if per.get("deelvraag"):
        d = db.werkgebied_deelvragen
        uit |= {("deelvraag", i) for i in await ids(d, d.c.werkgebied_id == werkgebied_id, d.c.id.in_(per["deelvraag"]))}
    if per.get("begrip"):
        b = db.begrippen
        uit |= {("begrip", i) for i in await ids(b, b.c.id.in_(per["begrip"]))}
    if per.get("markering"):
        e = db.annotatie_v2_elementen
        uit |= {("markering", i) for i in await ids(e, e.c.id.in_(per["markering"]))}
    if werkgebied_id in per.get("werkgebied", set()):
        uit.add(("werkgebied", werkgebied_id))
    if per.get("stap"):
        # Een stap bestaat zolang hij in een scenario van dit werkgebied staat (G10e), in het scenario dat het punt noemt.
        from . import scenario_store
        stappen = await scenario_store.stappen_in(conn, werkgebied_id)
        uit |= {("stap", a["id"]) for a in aanhakingen if a["soort"] == "stap" and a["id"] in stappen
                and stappen[a["id"]]["scenario_id"] == a.get("scenario")}
    return uit


def _aanhaking_sleutels(inhoud: dict) -> list[tuple[str, str, str]]:
    return sorted((a["soort"], a["id"], a.get("geval", "")) for a in inhoud.get("hangt_aan", []))


def _sleutel(a: dict) -> tuple[str, str]:
    return ("regel" if a["soort"] == "geval" else a["soort"], a["id"])


async def _toets_aanhakingen(conn, werkgebied_id: str, inhoud: dict) -> None:
    er = await _bestaande(conn, werkgebied_id, inhoud["hangt_aan"])
    onbekend = [a for a in inhoud["hangt_aan"] if _sleutel(a) not in er]
    if onbekend:
        raise HTTPException(422, {"fout": "onbekend", "aanhakingen": onbekend,
                                  "melding": "Het open punt hangt aan iets dat niet in dit werkgebied bestaat: "
                                             + ", ".join(f"{a['soort']} {a['id']}" for a in onbekend) + "."})


# --- lezen ---------------------------------------------------------------------------------------------

def _punt(row, er: set[tuple[str, str]]) -> dict:
    inhoud = row.inhoud
    return {"id": row.id, "werkgebied_id": row.werkgebied_id, "status": row.status, "revisie": row.revisie,
            "stand": weergavestatus.van_open_punt(row.status), "soort": inhoud["soort"], "soort_naam": SOORT_NAMEN[Soort(inhoud["soort"])],
            "geadresseerde": geadresseerde_van(inhoud["soort"], row.status, row.keuze),
            "inhoud": {**inhoud, "hangt_aan": [{**a, "bestaat": _sleutel(a) in er} for a in inhoud["hangt_aan"]]},
            "keuze": row.keuze, "herkomst": row.herkomst, "aangemaakt_door": row.aangemaakt_door,
            "aangemaakt": _iso(row.aangemaakt), "gewijzigd": _iso(row.gewijzigd)}


async def _lees(conn, werkgebied_id: str, rows) -> list[dict]:
    er = await _bestaande(conn, werkgebied_id, [a for r in rows for a in r.inhoud["hangt_aan"]])
    return [_punt(r, er) for r in rows]


def _niet_gevonden() -> HTTPException:
    return HTTPException(404, {"fout": "niet_gevonden", "melding": "Dit open punt bestaat niet (meer)."})


async def haal(werkgebied_id: str, punt_id: str) -> dict:
    t = db.open_punten
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        row = (await conn.execute(select(t).where(t.c.id == punt_id, t.c.werkgebied_id == werkgebied_id))).first()
        if row is None:
            raise _niet_gevonden()
        return (await _lees(conn, werkgebied_id, [row]))[0]


async def lijst(werkgebied_id: str, *, status: str | None = None, soort: str | None = None,
                hangt_aan: tuple[str, str] | None = None, geadresseerde: str | None = None) -> list[dict]:
    """Alle open punten van het werkgebied, oudste eerst; te filteren op status, soort, waar het aan hangt
    (`hangt_aan=("regel", id)` vindt ook de punten op een geval van die regel) en aan wie het gaat (`geadresseerde_van`)."""
    t = db.open_punten
    q = select(t).where(t.c.werkgebied_id == werkgebied_id)
    if status:
        q = q.where(t.c.status == status)
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        rows = (await conn.execute(q.order_by(t.c.aangemaakt, t.c.id))).all()
        if soort:
            rows = [r for r in rows if r.inhoud["soort"] == soort]
        if hangt_aan:
            rows = [r for r in rows if hangt_aan in {_sleutel(a) for a in r.inhoud["hangt_aan"]}]
        if geadresseerde:
            rows = [r for r in rows if geadresseerde_van(r.inhoud["soort"], r.status, r.keuze) == geadresseerde]
        return await _lees(conn, werkgebied_id, rows)


def kort(p: dict) -> dict:
    """Een punt in één regel, voor het werkgebied (de context van Lex) en het rapport: wat open is, wat gekozen is."""
    keuze = p.get("keuze") or {}
    lezing = next((x for x in p["inhoud"].get("lezingen") or [] if x["label"] == keuze.get("gekozen")), None)
    return {"id": p["id"], "soort": p["soort"], "soort_naam": p["soort_naam"], "status": p["status"],
            "stand": p["stand"], "vraag": p["inhoud"]["vraag"],
            "hangt_aan": [{k: a[k] for k in ("soort", "id", "geval", "rol", "scenario") if a.get(k)} for a in p["inhoud"]["hangt_aan"]],
            "gekozen": keuze.get("gekozen", ""), "gekozen_lezing": lezing["omschrijving"] if lezing else "",
            "methode": keuze.get("methode") or "",
            "nog_te_toetsen": [t["bronsoort"] for t in p["inhoud"].get("te_toetsen") or [] if not t.get("getoetst")]}


async def samenvatting(werkgebied_id: str) -> dict:
    """De open punten van het werkgebied in het kort, met een telling per status (de open eerst)."""
    punten = await lijst(werkgebied_id)
    volgorde = {"open": 0, "gesignaleerd": 1, "gekozen": 2, "getoetst": 3}
    punten.sort(key=lambda p: (volgorde.get(p["status"], 3), p["aangemaakt"] or "", p["id"]))
    telling = {s: sum(1 for p in punten if p["status"] == s) for s in volgorde}
    return {"telling": telling, "punten": [kort(p) for p in punten[:MAX_SAMENVATTING]],
            "afgekapt": max(0, len(punten) - MAX_SAMENVATTING)}


async def revisies(werkgebied_id: str, punt_id: str, limit: int = 100) -> list[dict]:
    await haal(werkgebied_id, punt_id)
    t = db.open_punt_revisies
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(t).where(t.c.open_punt_id == punt_id).order_by(t.c.revisie.desc())
                                   .limit(limit))).all()
    return [{"revisie": r.revisie, "actie": r.actie, "detail": r.detail, "status": r.status, "inhoud": r.inhoud,
             "keuze": r.keuze, "actor": r.actor, "tijdstip": _iso(r.tijdstip)} for r in rows]


# --- schrijven -----------------------------------------------------------------------------------------

async def _revisieregel(conn, werkgebied_id, punt_id, revisie, actie, detail, status, inhoud, keuze, actor, tijdstip):
    await conn.execute(insert(db.open_punt_revisies).values(
        open_punt_id=punt_id, revisie=revisie, werkgebied_id=werkgebied_id, actie=actie, detail=detail, status=status,
        inhoud=inhoud, keuze=keuze, actor=actor, tijdstip=tijdstip))


async def maak(werkgebied_id: str, invoer: OpenPuntAanmaak, actor: str) -> dict:
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        pid = await maak_in(conn, werkgebied_id, _zonder_onderbouwing(invoer.inhoud.model_dump(mode="json")),
                            invoer.herkomst, actor)
    return await haal(werkgebied_id, pid)


async def maak_in(conn, werkgebied_id: str, inhoud: dict, herkomst: str, actor: str) -> str:
    """Een punt vastleggen in de transactie van de aanroeper, die het werkgebiedslot al heeft. `herkomst` mag hier ook
    `systeem` zijn (een voorstel dat de api zelf afleidt, G13); de route laat dat een client niet zeggen. Een punt met
    herkomst `lex` zet een geaccordeerde regel niet terug naar concept (review dec 2026, AW4); de andere wel."""
    pid, nu = str(uuid.uuid4()), db.utcnow()
    await _toets_aanhakingen(conn, werkgebied_id, inhoud)
    await _toets_gevallen(conn, werkgebied_id, inhoud["hangt_aan"])
    await conn.execute(insert(db.open_punten).values(
        id=pid, werkgebied_id=werkgebied_id, status="open", revisie=1, inhoud=inhoud, keuze=None,
        herkomst=herkomst, aangemaakt_door=actor, aangemaakt=nu, gewijzigd=nu))
    detail = {"soort": inhoud["soort"], "herkomst": herkomst, "hangt_aan": [_sleutel(a) for a in inhoud["hangt_aan"]]}
    await _revisieregel(conn, werkgebied_id, pid, 1, "open-punt-aangemaakt", detail, "open", inhoud, None, actor, nu)
    await werkgebied_audit(conn, werkgebied_id, actor, "open-punt-aangemaakt",
                           {**detail, "open_punt_id": pid, "open_punt_revisie": 1})
    if herkomst != "lex":
        # De AI stelt voor, de mens beoordeelt: een punt van Lex zet een geaccordeerde regel niet terug naar concept.
        # Het telt wel in de poort zodra de regel weer een concept is; de jurist beslist erover.
        await _regels_naar_concept(conn, werkgebied_id, inhoud, "open", actor, pid, "open-punt-aangemaakt")
    return pid


def _regels_van(inhoud: dict) -> set[str]:
    return {a["id"] for a in inhoud.get("hangt_aan", []) if a.get("soort") in ("regel", "geval")}


async def _regels_naar_concept(conn, werkgebied_id: str, inhoud: dict, status: str, actor: str, punt_id: str,
                               actie: str) -> None:
    """Een punt dat (weer) blokkeert, zet de geaccordeerde regels waar het aan hangt terug op `concept`, in dezelfde
    transactie (besluit gebruiker 20 nov 2026, review regelstapel bevinding 3, optie a)."""
    from . import regel_store
    if status in regel_store.BLOKKERENDE_STANDEN:
        await regel_store.naar_concept_door_open_punt(conn, werkgebied_id, _regels_van(inhoud), actor, punt_id, actie)


@asynccontextmanager
async def _gewijzigd_in(conn, werkgebied_id: str, punt_id: str, verwacht: int | None, actor: str, actie: str,
                        detail: dict, *, naar_concept: bool = True):
    """Werkgebiedslot, puntslot, revisietoets; daarna revisie +1, de status opnieuw afgeleid, revisiekopie en audit.
    De aanroeper muteert via `stand` (`inhoud`, `keuze`, `geen_wijziging`). `verwacht` None slaat de revisietoets over
    (toevoegen, of een eerdere vondst van Lex vervangen; G12); `naar_concept` False laat de regels staan (een onderbouwing is geen beslissing)."""
    t = db.open_punten
    await werkgebied_rij(conn, werkgebied_id, slot=True)
    row = (await conn.execute(select(t).where(t.c.id == punt_id, t.c.werkgebied_id == werkgebied_id)
                              .with_for_update())).first()
    if row is None:
        raise _niet_gevonden()
    if verwacht is not None:
        toets_revisie(row.revisie, verwacht, "dit open punt")
    stand: dict[str, Any] = {"inhoud": row.inhoud, "keuze": row.keuze, "geen_wijziging": False}
    yield row, stand  # NOSONAR: na de yield staat het wegschrijven, dat alleen bij succes mag; bij een fout niets schrijven is bedoeld
    if stand["geen_wijziging"]:
        return
    status = status_van(stand["inhoud"], stand["keuze"])
    nieuw, nu = row.revisie + 1, db.utcnow()
    await conn.execute(update(t).where(t.c.id == punt_id).values(
        revisie=nieuw, gewijzigd=nu, status=status, inhoud=stand["inhoud"], keuze=stand["keuze"]))
    await _revisieregel(conn, werkgebied_id, punt_id, nieuw, actie, detail, status, stand["inhoud"], stand["keuze"],
                        actor, nu)
    await werkgebied_audit(conn, werkgebied_id, actor, actie,
                           {**detail, "status": status, "open_punt_id": punt_id, "open_punt_revisie": nieuw})
    if naar_concept:
        await _regels_naar_concept(conn, werkgebied_id, stand["inhoud"], status, actor, punt_id, actie)


async def wijzig(werkgebied_id: str, punt_id: str, w: OpenPuntWijziging, actor: str) -> dict:
    """De inhoud wijzigen: de vraag, de lezingen, wat te toetsen is (ook: een toets afvinken). Waar het punt aan hangt,
    wijzig je met `omhangen` (409 `omhangen`): dat toetst het geval en legt toen en nu vast (review regelstapel
    20 nov 2026, bevinding 5). Verandert de soort of de verzameling lezingen, dan vervalt de keuze: die sloeg op een
    ander punt, en anders telde een interpretatiekeuze zonder gekozen lezing als besloten (bevinding 2)."""
    detail: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, punt_id, w.verwachte_revisie, actor, "open-punt-gewijzigd",
                                 detail) as (row, stand):
            nieuw = behoud_onderbouwing(row.inhoud, w.inhoud.model_dump(mode="json"))
            if nieuw == row.inhoud:
                stand["geen_wijziging"] = True
            else:
                if _aanhaking_sleutels(nieuw) != _aanhaking_sleutels(row.inhoud):
                    raise HTTPException(409, {"fout": "omhangen", "melding": "Waar het punt aan hangt, wijzig je met "
                                              "omhangen (POST …/open-punten/{id}/omhangen); die legt toen en nu vast."})
                await _toets_aanhakingen(conn, werkgebied_id, nieuw)
                detail["velden"] = sorted(k for k in nieuw if nieuw.get(k) != row.inhoud.get(k))
                keuze = row.keuze or {}
                oude_labels = {x["label"] for x in row.inhoud.get("lezingen") or []}
                nieuwe_labels = {x["label"] for x in nieuw["lezingen"]}
                if keuze and (nieuw["soort"] != row.inhoud["soort"] or oude_labels != nieuwe_labels):
                    stand["keuze"] = None
                    detail["keuze_vervallen"] = keuze.get("gekozen") or keuze.get("uitkomst") or "motivering"
                stand["inhoud"] = nieuw
    return await haal(werkgebied_id, punt_id)


# --- de onderbouwing van een lezing (G12) -----------------------------------------------------------------

def _zonder_onderbouwing(inhoud: dict) -> dict:
    """De inhoud zonder onderbouwing: die komt er alleen via `onderbouw` bij, met `door` van de api."""
    uit = {k: v for k, v in inhoud.items() if k != "onderbouwing"}
    uit["lezingen"] = [{k: v for k, v in x.items() if k != "onderbouwing"} for x in inhoud.get("lezingen") or []]
    return uit


def _sleutel_bron(x: dict) -> tuple[str, str, str]:
    return (x.get("soort", ""), x.get("vindplaats", ""), " ".join((x.get("passage") or "").split()))


def _voeg_toe(oud: list[dict], nieuw: list[dict]) -> list[dict]:
    """Achteraan erbij, zonder een vondst die er al staat (dezelfde bron, dezelfde passage)."""
    uit, gezien = list(oud), {_sleutel_bron(x) for x in oud}
    for x in nieuw:
        if _sleutel_bron(x) not in gezien:
            gezien.add(_sleutel_bron(x))
            uit.append(x)
    return uit


def behoud_onderbouwing(oud: dict, nieuw: dict) -> dict:
    """Een PATCH wijzigt de onderbouwing niet: wat de client meestuurt telt niet, de bewaarde gaat per label mee. Valt
    een lezing weg (of krijgt ze een ander label), dan gaat haar onderbouwing naar het punt: een vondst gaat niet stil
    verloren. Lege lijsten blijven weg, zodat een punt zonder onderbouwing byte-gelijk blijft."""
    uit = _zonder_onderbouwing(nieuw)
    per_label = {x["label"]: x.get("onderbouwing") or [] for x in oud.get("lezingen") or []}
    labels = {x["label"] for x in uit["lezingen"]}
    lezingen = []
    for x in uit["lezingen"]:
        o = per_label.get(x["label"]) or []
        lezingen.append({**x, "onderbouwing": o} if o else x)
    uit["lezingen"] = lezingen
    los = list(oud.get("onderbouwing") or [])
    for label, o in per_label.items():
        if label not in labels:
            los = _voeg_toe(los, o)
    if los:
        uit["onderbouwing"] = los
    return uit


def _bron_sleutel(x: dict) -> tuple[str, str]:
    return (x.get("soort", ""), (x.get("vindplaats") or "").lower())


def _vervang_lex(inhoud: dict, lezingen: list[dict], bronnen: list[dict]) -> list[dict]:
    """Haal bij het punt en bij elke lezing de vondsten van Lex weg met dezelfde bron (soort en vindplaats) als een van
    `bronnen`, en geef ze terug. Een vondst van de jurist blijft altijd staan."""
    weg = {_bron_sleutel(b) for b in bronnen}
    vervangen: list[dict] = []

    def zonder(lijst: list[dict]) -> list[dict]:
        hou = []
        for x in lijst:
            (vervangen if x.get("door") == "lex" and _bron_sleutel(x) in weg else hou).append(x)
        return hou

    if inhoud.get("onderbouwing"):
        inhoud["onderbouwing"] = zonder(inhoud["onderbouwing"])
        if not inhoud["onderbouwing"]:
            inhoud.pop("onderbouwing")
    for x in lezingen:
        if x.get("onderbouwing"):
            x["onderbouwing"] = zonder(x["onderbouwing"])
            if not x["onderbouwing"]:
                x.pop("onderbouwing")
    return vervangen


async def onderbouw(werkgebied_id: str, punt_id: str, invoer: OnderbouwingInvoer, actor: str, door: str) -> dict:
    """Bronnen met hun passage bij een lezing (of, met `lezing` leeg, bij het punt), achteraan en zonder dubbele. Geen
    keuze, geen status, geen `te_toetsen` en geen regel naar concept: een onderbouwing is geen beslissing. Wat er al
    stond, geeft geen revisie. `door` is `lex` (het agent-token) of `jurist`.

    **Een nieuwe vondst van Lex vervangt een eerdere vondst van Lex met dezelfde bron** (soort en vindplaats), bij het
    punt of bij welke lezing ook: een herhaalde leesronde stapelde dezelfde bron als tweede onderbouwing, en de oude,
    foute bleef staan (nameting leesronde 9 dec 2026). Is ze gelijk (passage en duiding, op dezelfde plek), dan blijft de
    oude en is er geen revisie. Een vondst van de jurist vervangt Lex nooit; de audit noemt `vervangen`."""
    label = invoer.lezing.strip()
    op = db.utcnow().isoformat()
    bronnen = [Onderbouwing(**b.model_dump(), door=door, op=op).model_dump(mode="json") for b in invoer.bronnen]
    detail: dict = {"lezing": label, "door": door}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, punt_id, invoer.verwachte_revisie, actor, "open-punt-onderbouwd",
                                 detail, naar_concept=False) as (row, stand):
            inhoud = dict(row.inhoud)
            lezingen = [dict(x) for x in inhoud.get("lezingen") or []]
            doel = next((x for x in lezingen if x["label"] == label), None) if label else inhoud
            if doel is None:
                raise HTTPException(422, {"fout": "lezing_onbekend", "melding": f"Dit punt heeft geen lezing {label}; "
                                          "laat `lezing` leeg om de bron bij het punt zelf te zetten."})
            vervangen: list[dict] = []
            if door == "lex":
                # Wat er op deze plek al precies zo staat, blijft staan; de rest vervangt een eerdere vondst van Lex.
                gelijk = {(*_sleutel_bron(x), x.get("duiding", "")) for x in doel.get("onderbouwing") or []}
                bronnen = [b for b in bronnen if (*_sleutel_bron(b), b.get("duiding", "")) not in gelijk]
                vervangen = _vervang_lex(inhoud, lezingen, bronnen) if bronnen else []
            oud = doel.get("onderbouwing") or []
            nu = doel["onderbouwing"] = _voeg_toe(oud, bronnen)
            if not nu:
                doel.pop("onderbouwing", None)
            if "lezingen" in inhoud:
                inhoud["lezingen"] = lezingen
            if len(nu) > MAX_ONDERBOUWING:
                raise HTTPException(422, {"fout": "te_veel", "melding": f"Hoogstens {MAX_ONDERBOUWING} bronnen per "
                                          "lezing of punt."})
            detail["bronnen"] = [{"soort": x["soort"], "vindplaats": x["vindplaats"]} for x in nu[len(oud):]]
            if vervangen:
                detail["vervangen"] = [{"soort": x["soort"], "vindplaats": x["vindplaats"]} for x in vervangen]
            if not detail["bronnen"]:
                stand["geen_wijziging"] = True
            else:
                stand["inhoud"] = inhoud
    return await haal(werkgebied_id, punt_id)


async def besluit(werkgebied_id: str, punt_id: str, b: Besluit, actor: str) -> dict:

    """De keuze van de jurist. Met lezingen: `gekozen` is het label van een lezing. Zonder lezingen: de motivering
    zegt hoe het verder gaat. Leeg (geen keuze en geen motivering) heropent een besloten punt; op een open punt is dat
    een 422, want er gebeurt dan niets (B5). Bij ontbrekend uitvoeringsbeleid zegt `uitkomst` of het beleid gevonden is
    (`gekozen`) of ontbreekt (`gesignaleerd`, met in de motivering wat er ontbreekt)."""
    gekozen, motivering = b.gekozen.strip(), b.motivering.strip()
    uitkomst = b.uitkomst.value if b.uitkomst else ""
    heropenen = not gekozen and not motivering and not uitkomst
    detail = {"gekozen": gekozen, "methode": b.methode.value if b.methode else "", "heropend": heropenen,
              **({"uitkomst": uitkomst} if uitkomst else {})}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, punt_id, b.verwachte_revisie, actor,
                                 "open-punt-heropend" if heropenen else "open-punt-besloten", detail) as (row, stand):
            if heropenen:
                if not row.keuze:
                    raise HTTPException(422, {"fout": "leeg_besluit", "melding": "Dit punt staat al open. Kies een "
                                              "lezing, of leg in de motivering vast hoe het verder gaat."})
                stand["keuze"] = None
            else:
                _toets_besluit(row.inhoud, b, gekozen, motivering, uitkomst)
                stand["keuze"] = {"gekozen": gekozen, "motivering": motivering,
                                  "methode": b.methode.value if b.methode else "", "door": actor,
                                  "op": db.utcnow().isoformat(), "uitkomst": uitkomst or "gekozen",
                                  **({"geadresseerde": b.geadresseerde or "beleid"} if uitkomst == "gesignaleerd"
                                     else {}), **({"vorm": b.vorm} if b.vorm else {})}
    return await haal(werkgebied_id, punt_id)


def _toets_besluit(inhoud: dict, b: Besluit, gekozen: str, motivering: str, uitkomst: str) -> None:
    """Of het besluit bij dit punt past; anders een 422 die zegt wat er ontbreekt."""
    lezingen = {x["label"] for x in inhoud.get("lezingen") or []}
    beleid = inhoud["soort"] == Soort.ontbrekend_uitvoeringsbeleid.value
    interpretatie = inhoud["soort"] == Soort.interpretatiekeuze.value
    if b.vorm and not (beleid and uitkomst == "gesignaleerd"):
        raise HTTPException(422, {"fout": "vorm", "melding": "Een vorm (beleidsregel of intern document) hoort alleen bij "
                                  "ontbrekend uitvoeringsbeleid dat je signaleert."})
    if uitkomst == "gesignaleerd" and interpretatie:
        # B9: de keuze is gemaakt en gaat naar het beleid of de wetgever.
        if not b.geadresseerde:
            raise HTTPException(422, {"fout": "geadresseerde", "melding": "Zeg aan wie je de keuze "
                                      "signaleert: het beleid of de wetgever."})
        _toets_lezing(lezingen, gekozen)
        if not motivering:
            raise HTTPException(422, {"fout": "motivering", "melding": "Zeg wat je signaleert."})
    elif uitkomst == "gesignaleerd":
        _toets_gesignaleerd_beleid(b, beleid, gekozen, motivering)
    else:
        _toets_lezing(lezingen, gekozen)
        if not lezingen and gekozen:
            raise HTTPException(422, {"fout": "geen_lezingen", "melding": "Dit punt heeft geen lezingen; "
                                      "leg in de motivering vast hoe het verder gaat."})
        if not lezingen and not motivering:
            raise HTTPException(422, {"fout": "motivering", "melding": "Leg vast hoe het verder gaat."})
        if beleid and not uitkomst and not (lezingen and gekozen):
            raise HTTPException(422, {"fout": "uitkomst", "melding": "Zeg of het beleid gevonden is "
                                      "(gekozen) of ontbreekt (gesignaleerd)."})


def _toets_lezing(lezingen: set[str], gekozen: str) -> None:
    if lezingen and gekozen not in lezingen:
        raise HTTPException(422, {"fout": "lezing_onbekend", "lezingen": sorted(lezingen),
                                  "melding": "Kies een van de lezingen: " + ", ".join(sorted(lezingen)) + "."})


def _toets_gesignaleerd_beleid(b: Besluit, beleid: bool, gekozen: str, motivering: str) -> None:
    """Het beleid ontbreekt: geen keuze tussen lezingen, wel vastleggen wat er ontbreekt."""
    if not beleid:
        raise HTTPException(422, {"fout": "uitkomst", "melding": "Alleen ontbrekend uitvoeringsbeleid "
                                  "en een interpretatiekeuze worden gesignaleerd; bij dit punt kies je."})
    if b.geadresseerde == "wetgever":
        raise HTTPException(422, {"fout": "geadresseerde", "melding": "Ontbrekend uitvoeringsbeleid "
                                  "gaat naar het beleid."})
    if gekozen:
        raise HTTPException(422, {"fout": "uitkomst", "melding": "Een gesignaleerd punt kiest geen "
                                  "lezing: het beleid ontbreekt."})
    if not motivering:
        raise HTTPException(422, {"fout": "motivering", "melding": "Zeg welk beleid ontbreekt."})


async def omhang(werkgebied_id: str, punt_id: str, w: Omhangen, actor: str) -> dict:
    """Alleen `hangt_aan` wijzigen (A2), met een revisie en de auditregel `open-punt-omgehangen` met toen en nu. De
    rest van de inhoud en de keuze blijven staan: anders vraagt omhangen de hele inhoud terug, en vallen er velden weg.
    Een geval moet bestaan in de regel waar het naar wijst."""
    nieuw = [a.model_dump(mode="json") for a in w.hangt_aan]
    detail: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, punt_id, w.verwachte_revisie, actor, "open-punt-omgehangen",
                                 detail) as (row, stand):
            oud = row.inhoud["hangt_aan"]
            if [_sleutel(a) + (a.get("geval", ""),) for a in nieuw] == [_sleutel(a) + (a.get("geval", ""),) for a in oud]:
                stand["geen_wijziging"] = True
            else:
                inhoud = {**row.inhoud, "hangt_aan": nieuw}
                await _toets_aanhakingen(conn, werkgebied_id, inhoud)
                await _toets_gevallen(conn, werkgebied_id, nieuw)
                detail.update(toen=oud, nu=nieuw)
                stand["inhoud"] = inhoud
    return await haal(werkgebied_id, punt_id)


async def _toets_gevallen(conn, werkgebied_id: str, aanhakingen: list[dict]) -> None:
    """Een geval noemt een label dat de regel heeft (422 `geval_onbekend`)."""
    gevallen = [a for a in aanhakingen if a["soort"] == "geval"]
    if not gevallen:
        return
    r = db.regels
    labels = {x.id: {g.get("label", "") for g in x.inhoud.get("gevallen", [])} for x in (await conn.execute(
        select(r.c.id, r.c.inhoud).where(r.c.werkgebied_id == werkgebied_id,
                                         r.c.id.in_(sorted({a["id"] for a in gevallen}))))).all()}
    fout = [a for a in gevallen if a["geval"] not in labels.get(a["id"], set())]
    if fout:
        raise HTTPException(422, {"fout": "geval_onbekend", "aanhakingen": fout,
                                  "melding": "Deze regel heeft dat geval niet: "
                                             + ", ".join(f"{a['geval']} ({a['id']})" for a in fout) + "."})


async def verwijder(werkgebied_id: str, punt_id: str, verwacht: int, actor: str, reden: str = "") -> dict:
    """Echt wissen, zoals een regel: het punt en zijn revisies. De audit blijft, met de reden als die er is. Een reden
    is nergens verplicht bij verwijderen, ook niet bij een punt dat nog open is (besluit gebruiker 10 dec 2026; dat
    herziet bevinding 5 van de review regelstapel, 20 nov 2026): de audit legt vast wie het punt wiste en wat het was."""
    reden = reden.strip()
    t = db.open_punten
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = (await conn.execute(select(t).where(t.c.id == punt_id, t.c.werkgebied_id == werkgebied_id)
                                  .with_for_update())).first()
        if row is None:
            raise _niet_gevonden()
        toets_revisie(row.revisie, verwacht, "dit open punt")
        await conn.execute(delete(db.open_punt_revisies).where(db.open_punt_revisies.c.open_punt_id == punt_id))
        await conn.execute(delete(t).where(t.c.id == punt_id))
        await werkgebied_audit(conn, werkgebied_id, actor, "open-punt-verwijderd",
                               {"open_punt_id": punt_id, "soort": row.inhoud["soort"], "vraag": row.inhoud["vraag"],
                                "status": row.status, **({"reden": reden} if reden else {})})
    return {"verwijderd": punt_id}


async def gatbesluiten(element_ids: set[str]) -> dict[tuple[str, str], dict]:
    """De open punten van de soort *gat in de annotatie* die aan een van deze markeringen hangen met een rol, over alle
    werkgebieden (een annotatie is gedeeld, dus een besluit over haar samenhang ook): per (element-id, rol) het punt
    (`id`, `werkgebied_id`, `status`, `vraag`). Een besloten punt (niet `open`) wint van een open punt. Alleen lezen;
    voor de maat per bepaling (`diagram.sluitendheid`)."""
    if not element_ids:
        return {}
    t = db.open_punten
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(t.c.id, t.c.werkgebied_id, t.c.status, t.c.inhoud))).all()
    uit: dict[tuple[str, str], dict] = {}
    for r in rows:
        inhoud = r.inhoud or {}
        if inhoud.get("soort") != Soort.gat_in_de_annotatie.value:
            continue
        for a in inhoud.get("hangt_aan") or []:
            if a.get("soort") == "markering" and a.get("rol") and a.get("id") in element_ids:
                sleutel = (a["id"], a["rol"])
                nu = {"id": r.id, "werkgebied_id": r.werkgebied_id, "status": r.status, "vraag": inhoud.get("vraag", "")}
                if sleutel not in uit or (uit[sleutel]["status"] == "open" and r.status != "open"):
                    uit[sleutel] = nu
    return uit


# --- synoniemen als signaal voor de wetgever (G13) --------------------------------------------------------

#: Hoeveel formuleringen de vraag van een synoniemvoorstel letterlijk noemt; de rest staat in de lezingen en de aanhaking.
MAX_FORMULERINGEN = 8
_LIDWOORD = re.compile(r"^(de|het|een|’t|'t)\s+", re.IGNORECASE)


def formulering_sleutel(tekst: str) -> str:
    """Twee formuleringen zijn dezelfde als ze alleen in hoofdletters, witruimte, leestekens aan de rand of een lidwoord
    vooraan verschillen ("De belastingschuldige" en "belastingschuldige")."""
    t = " ".join((tekst or "").split()).strip(" .,;:()“”\"'").casefold()
    return _LIDWOORD.sub("", t)


def synoniem_inhoud(naam: str, begrip_id: str, passages: list[tuple[str, str]]) -> dict | None:
    """Het voorstel als `OpenPuntInhoud` uit de dragende passages (element-id, tekst), of None als ze allemaal dezelfde
    formulering hebben. Zuiver: dezelfde passages geven dezelfde vraag, en daarop is het voorstel idempotent."""
    per: dict[str, tuple[str, list[str]]] = {}
    for eid, tekst in passages:
        s = formulering_sleutel(tekst)
        if s:
            per.setdefault(s, (" ".join(tekst.split()), []))[1].append(eid)
    if len(per) < 2:
        return None
    vormen = [per[s] for s in sorted(per)]
    genoemd = ", ".join(f"“{t}”" for t, _ in vormen[:MAX_FORMULERINGEN]) + (
        f" en {len(vormen) - MAX_FORMULERINGEN} meer" if len(vormen) > MAX_FORMULERINGEN else "")
    grondslag = [{"soort": "markering", "id": e, "label": t} for t, ids in vormen for e in ids][:20]
    markeringen = list(dict.fromkeys(e for _, ids in vormen for e in ids))[:39]
    return OpenPuntInhoud(
        soort=Soort.interpretatiekeuze,
        vraag=(f"Het begrip “{naam}” wordt in de wet met verschillende formuleringen aangeduid: {genoemd}. Is dat één "
               "betekenis (dan kan de wet één term gebruiken), of een verschil in betekenis?")[:2000],
        hangt_aan=[{"soort": "begrip", "id": begrip_id}, *({"soort": "markering", "id": e} for e in markeringen)],
        lezingen=[{"label": "A", "omschrijving": "Synoniemen: de formuleringen hebben één betekenis. Signaal aan de "
                   "wetgever: gebruik één term.", "grondslag": grondslag},
                  {"label": "B", "omschrijving": "Een verschil in betekenis: het begrip splitsen, met een eigen begrip "
                   "per betekenis.", "grondslag": grondslag}],
        toelichting="Voorgesteld door de werkplek, omdat formuleringen onder één begrip zijn gebracht (methode 3a). "
                    "Accepteer het met een besluit, of verwijder het.",
    ).model_dump(mode="json")


async def stel_synoniemen_voor(conn, werkgebied_id: str, begrip_id: str, actor: str) -> str | None:
    """Na het samenvoegen van formuleringen onder één begrip (combineren, of het akkoord op een of meer groepen): bij
    twee of meer verschillende formuleringen een open punt voor de wetgever (G13), in de transactie van de aanroeper,
    met herkomst `systeem`. Deterministisch en idempotent: staat er al een punt van de werkplek met dezelfde vraag op dit
    begrip, dan niets. Geeft het id van een nieuw punt."""
    k, b = db.begrip_koppelingen, db.begrippen
    naam = (await conn.execute(select(b.c.inhoud).where(b.c.id == begrip_id))).scalar()
    rows = (await conn.execute(select(k.c.element_id, k.c.bewijs).where(
        k.c.begrip_id == begrip_id, k.c.werkgebied_id == werkgebied_id, k.c.rol == "duiding",
        k.c.verwijderd.is_(None), k.c.beoordeling != "afgewezen").order_by(k.c.toegevoegd, k.c.id))).all()
    inhoud = synoniem_inhoud((naam or {}).get("naam", ""), begrip_id,
                             [(r.element_id, (r.bewijs or {}).get("tekst", "")) for r in rows])
    if inhoud is None:
        return None
    t = db.open_punten
    for x in (await conn.execute(select(t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id,
                                                         t.c.herkomst == "systeem"))).all():
        if x.inhoud.get("vraag") == inhoud["vraag"] and ("begrip", begrip_id) in {_sleutel(a) for a in x.inhoud["hangt_aan"]}:
            return None
    # Een markering die intussen niet meer bestaat, valt uit de aanhaking: anders weigert de toets het hele voorstel.
    er = await _bestaande(conn, werkgebied_id, inhoud["hangt_aan"])
    inhoud["hangt_aan"] = [a for a in inhoud["hangt_aan"] if _sleutel(a) in er]
    if not inhoud["hangt_aan"]:
        return None
    return await maak_in(conn, werkgebied_id, inhoud, "systeem", actor)


def stap_label(stap: dict) -> str:
    """Een stap als aanhaking: met haar nummer, gebeurtenis en scenario. Eén vorm voor de oplevering en het rapport."""
    return f"stap {stap['nr']} “{stap['gebeurtenis']}” van scenario {stap['sid']}"


async def aanhaking_labels(werkgebied_id: str, punten: list[dict]) -> dict[tuple[str, str, str], str]:
    """Waar de punten aan hangen, leesbaar en zonder graaf: de naam van een regel of begrip, de vraag van een deelvraag,
    een markering met haar klasse en plek uit de IRI (`plek_label`). Voor de oplevering per geadresseerde (G2)."""
    aan = [a for p in punten for a in p["inhoud"].get("hangt_aan", [])]
    per: dict[str, set[str]] = {}
    for a in aan:
        per.setdefault("regel" if a["soort"] == "geval" else a["soort"], set()).add(a["id"])
    namen: dict[tuple[str, str], str] = {}
    async with db.get_engine().connect() as conn:
        regelbegrip: dict[str, str] = {}
        if per.get("regel"):
            r = db.regels
            regelbegrip = {row.id: (row.inhoud or {}).get("regelbegrip_id", "") for row in (await conn.execute(
                select(r.c.id, r.c.inhoud).where(r.c.werkgebied_id == werkgebied_id, r.c.id.in_(per["regel"])))).all()}
        if begrip_ids := per.get("begrip", set()) | {i for i in regelbegrip.values() if i}:
            b = db.begrippen
            begrip_naam = {row.id: (row.inhoud or {}).get("naam", "")
                           for row in (await conn.execute(select(b.c.id, b.c.inhoud).where(b.c.id.in_(begrip_ids)))).all()}
            namen |= {("begrip", i): f"begrip “{begrip_naam[i]}”" for i in per.get("begrip", ()) if begrip_naam.get(i)}
            namen |= {("regel", rid): f"regel “{begrip_naam[bid]}”" for rid, bid in regelbegrip.items() if begrip_naam.get(bid)}
        if per.get("deelvraag"):
            d = db.werkgebied_deelvragen
            namen |= {("deelvraag", row.id): f"deelvraag “{row.vraag}”" for row in (await conn.execute(
                select(d.c.id, d.c.vraag).where(d.c.werkgebied_id == werkgebied_id, d.c.id.in_(per["deelvraag"])))).all()}
        if per.get("stap"):
            from . import scenario_store
            stappen = await scenario_store.stappen_in(conn, werkgebied_id)
            namen |= {("stap", i): stap_label(st) for i, st in stappen.items() if i in per["stap"]}
        if per.get("markering"):
            e = db.annotatie_v2_elementen
            for row in (await conn.execute(select(e.c.id, e.c.inhoud).where(e.c.id.in_(per["markering"])))).all():
                i = row.inhoud or {}
                waar = ", ".join(x for x in (i.get("klasse") or "", plek_label(i.get("eigenaar_iri") or "") or "") if x)
                namen[("markering", row.id)] = f"markering “{i.get('tekst', '')}”" + (f" ({waar})" if waar else "")
    uit: dict[tuple[str, str, str], str] = {}
    for a in aan:
        soort, id_, geval = a["soort"], a["id"], a.get("geval", "")
        if soort == "werkgebied":
            uit[(soort, id_, geval)] = "het werkgebied"
        elif soort == "geval":
            uit[(soort, id_, geval)] = f"geval “{geval}” van " + namen.get(("regel", id_), f"regel {id_}")
        else:
            uit[(soort, id_, geval)] = namen.get((soort, id_), f"{soort} {id_} (bestaat niet meer)")
    return uit
