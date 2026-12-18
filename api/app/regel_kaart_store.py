"""Lex werkt een regel uit: kaartruns en kaartvoorstellen per blok (ADR-021 bijlage B, PR 7).

Het patroon van de voorstellen bij een begrip (`begrip_voorstel_store`), bovenop een regel (`regel_store`). graph-qa
rekent (`agent/regel_kaart.py`), de api legt de invoer vast, toetst en bewaart:

- **Een voorstel is geen wijziging.** Lex schrijft nooit in de regel. Pas `overnemen` door de jurist raakt haar, via
  het schrijfpad van `regel_store` (`_gewijzigd_in`: revisie, revisiekopie, audit; een geaccordeerde regel wordt weer
  een concept), in dezelfde transactie als het besluit over het voorstel.
- **Niets stil overschreven.** Gevallen, uitleg en toelichting vervangen het blok; zo'n voorstel bewaart waarop het rust
  (`basis`). Staat er intussen iets anders, dan weigert overnemen met 409 `voorstel_verouderd` en `{toen, nu,
  voorstel}`, tenzij de jurist de stand van nu zag (`nu_gezien`). Een interpretatiebron en een voorbeeld worden
  toegevoegd.
- **Op voorgestelde gevallen.** Uitleg, toelichting en voorbeelden rusten op gevallen: zonder één term weigert `start`
  met 409 `geen_regel`, tenzij de run rust op een open voorstel `gevallen` (`op_voorstel_id`). Zolang dat open is,
  wacht het voorstel (`wacht_op_regel`; overnemen: 409 `wacht_op_regel`); wordt het afgewezen of vervalt het, dan
  vervalt wat erop rust mee (`vervallen`, met de reden); wordt het anders overgenomen, dan is het `verouderd`.
- **Code beslist, het model formuleert.** De zin bij voorgestelde gevallen maakt de api (`regeltekst`), de poort ook;
  bij een voorbeeld rekent de api de voorspelling (`regel_rekenen`). Wijkt die af van wat Lex verwacht, dan is het
  voorstel geel met een aandachtspunt.
- **De api toetst de uitkomst opnieuw.** Wat niet past (een begrip buiten het werkgebied, gevallen die niet als
  `RegelInhoud` valideren, termen zonder leesbare vorm (`regel_rekenen.termfouten`), een voorbeeld met een begrip dat
  geen invoer is), valt weg met een regel in `melding` die begrippen bij hun naam noemt; de rest blijft. Nooit stil
  weg. Een concept van de jurist mag een onaffe vorm nog hebben: daar is het een poortreden (`termen_vorm`).
- **Idempotent op de invoer.** Dezelfde actie op dezelfde revisie (en dezelfde termen) geeft de lopende run terug, of
  de klare zolang er open voorstellen aan hangen die de toets van nu nog halen. Een open voorstel dat de toets intussen
  niet meer haalt (een strengere poort), vervalt bij die start met de reden; het houdt geen nieuwe run tegen.
- **Vervallen is geen besluit.** Een voorstel dat vervalt, is niet meer open en niet over te nemen; het blijft bewaard
  met de reden, zonder `besloten_door`, en de audit krijgt `regel-voorstel-vervallen`.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from types import SimpleNamespace
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import insert, select, update

from . import begrip_store, db, regel_rekenen, regel_store, runs, verbruik
from .jas_operatoren import WOORDEN
from .regel_contracts import RegelInhoud, begrippen_in_termen, termen_van
from .regel_kaart_contracts import BLOK, OP_REGEL, VERVANGT, KaartRunStart, KaartUitkomst, VoorstelInvoer, VoorstelOvername
from .regeltekst import genoemde_begrippen, regeltekst
from .werkgebied_store import _audit as werkgebied_audit, werkgebied_rij

#: De standen van een begrip die geen term meer van een regel mogen worden.
_NIET_IN_TERMEN = ("afgewezen", "vervangen")


def _hash(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def heeft_termen(gevallen: list[dict]) -> bool:
    """Staat er minstens één term in een uitkomst of voorwaarde? Anders is er nog geen regel om op te rusten."""
    return any(termen_van(g) for g in gevallen or [])


def _run(row, met_invoer: bool = False) -> dict:
    uit = {"id": row.id, "werkgebied_id": row.werkgebied_id, "regel_id": row.regel_id, "actie": row.actie,
           "invoer_id": row.invoer_id, "status": runs.status(row), "melding": row.melding, "reden": row.reden,
           "basis_revisie": row.invoer["regel"]["revisie"],
           "op_voorstel_id": (row.invoer.get("op_voorstel") or {}).get("id"),
           "gestart_door": row.gestart_door, "gestart": db.aware(row.gestart).isoformat(),
           "gewijzigd": db.aware(row.gewijzigd).isoformat()}
    if met_invoer:
        uit["invoer"] = row.invoer
    return uit


def _invoer_id(invoer: dict) -> str:
    sleutel = {"actie": invoer["actie"], "regel": [invoer["regel"]["id"], invoer["regel"]["revisie"]],
               "termen": _hash(invoer["termen"]), "op_voorstel": (invoer.get("op_voorstel") or {}).get("id")}
    return _hash(sleutel)[:32]


# --- starten -----------------------------------------------------------------------------------

async def _termen(conn, werkgebied_id: str, inhoud: dict) -> dict:
    """De lijst waaruit Lex kiest: de begrippen van het werkgebied (niet afgewezen of vervangen; zonder het regelbegrip
    en de uitvoer, die geen invoer van hun eigen regel zijn) en de woorden van het register."""
    b = db.begrippen
    ids = set((await conn.execute(select(b.c.id).where(
        begrip_store.in_werkgebied(werkgebied_id), b.c.status.notin_(_NIET_IN_TERMEN)))).scalars().all())
    ids -= {inhoud["regelbegrip_id"], inhoud["uitvoer_begrip_id"]}
    gevonden = await regel_store._begrippen(conn, werkgebied_id, ids)
    begrippen = sorted(({"begrip_id": x["id"], "naam": x["naam"], "klasse": x["klasse"],
                         **({"waardebereik": x["waardebereik"]} if x.get("waardebereik") else {})}
                        for x in gevonden.values()), key=lambda x: (x["naam"].casefold(), x["begrip_id"]))
    woorden = [{"code": code, "label": w["label"], "soorten_in": w["soorten_in"], "soort_uit": w["soort_uit"]}
               for code, w in WOORDEN.items()]
    return {"begrippen": begrippen, "woorden": woorden}


async def _basisvoorstel(conn, werkgebied_id: str, regel: dict, voorstel_id: str) -> dict:
    """Het open voorstel `gevallen` waarop een uitleg, toelichting of voorbeeld gaat rusten. Het hoort bij deze regel, is
    open en rust nog op de huidige gevallen: een verouderd voorstel is geen basis."""
    t = db.regel_kaartvoorstellen
    row = (await conn.execute(select(t).where(t.c.id == voorstel_id, t.c.werkgebied_id == werkgebied_id,
                                              t.c.regel_id == regel["id"]))).first()
    if row is None or row.blok != "gevallen" or row.status != "open":
        raise HTTPException(409, {"fout": "basis_ongeldig", "melding": "Dat is geen open voorstel voor de gevallen van "
                                                                      "deze regel."})
    if row.basis["gevallen"] != regel["inhoud"]["gevallen"]:
        raise HTTPException(409, {"fout": "voorstel_verouderd",
                                  "melding": "De gevallen veranderden nadat Lex dit voorstelde; daar rust niets meer op."})
    return {"id": row.id, "gevallen": row.waarde["gevallen"]}


async def start(werkgebied: dict, regel_id: str, s: KaartRunStart, actor: str) -> tuple[dict, bool]:
    """Legt de invoer vast en geeft de run erop. Geeft (run, nieuw)."""
    wid = werkgebied["id"]
    regel = await regel_store.haal(wid, regel_id)
    if regel["status"] == "vervangen":
        raise HTTPException(409, {"fout": "vervangen", "melding": "Deze regel is vervangen en alleen nog te lezen."})
    r = db.regel_kaartruns
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, wid, slot=True)
        op_voorstel = await _basisvoorstel(conn, wid, regel, s.op_voorstel_id) if s.op_voorstel_id else None
        if s.actie in OP_REGEL and op_voorstel is None and not heeft_termen(regel["inhoud"]["gevallen"]):
            raise HTTPException(409, {"fout": "geen_regel", "melding": "Dit rust op de regel zelf; geef de regel eerst "
                                                                      "gevallen met termen, of laat Lex ze voorstellen."})
        invoer: dict[str, Any] = {
            "actie": s.actie,
            "werkgebied": {"id": wid, "naam": werkgebied.get("naam", ""), "analysevraag": werkgebied.get("analysevraag", "")},
            "regel": regel, "termen": await _termen(conn, wid, regel["inhoud"])}
        if op_voorstel:
            invoer["op_voorstel"] = op_voorstel
        invoer["invoer_id"] = iid = _invoer_id(invoer)
        bestaand = (await conn.execute(select(r).where(r.c.regel_id == regel_id, r.c.actie == s.actie,
                                                       r.c.invoer_id == iid).order_by(r.c.gestart.desc()).limit(1))).first()
        if bestaand is not None:
            stand = runs.status(bestaand)
            if stand in runs.LOPEND or (stand == "klaar" and await _houdt_stand(conn, wid, regel_id, bestaand, actor)):
                return _run(bestaand), False
        nu, rid = db.utcnow(), str(uuid.uuid4())
        await conn.execute(insert(r).values(
            id=rid, werkgebied_id=wid, regel_id=regel_id, actie=s.actie, invoer_id=iid, invoer=json.loads(
                json.dumps(invoer, default=str)), status="wacht", melding="", reden="", gestart_door=actor,
            gestart=nu, gewijzigd=nu))
        await werkgebied_audit(conn, wid, actor, "regel-kaartrun-gestart",
                               {"run": rid, "regel_id": regel_id, "actie": s.actie, "regel_revisie": regel["revisie"],
                                **({"op_voorstel_id": op_voorstel["id"]} if op_voorstel else {})})
        row = (await conn.execute(select(r).where(r.c.id == rid))).first()
    return _run(row), True


async def _houdt_stand(conn, werkgebied_id: str, regel_id: str, run, actor: str) -> bool:
    """Hangen er aan deze klare run nog open voorstellen die de toets van nu halen? Wat de toets niet meer haalt (dezelfde
    `_toets` als bij de uitkomst van graph-qa), vervalt hier met de reden; anders zou het een nieuwe run tegenhouden
    terwijl niemand het nog kan overnemen."""
    t = db.regel_kaartvoorstellen
    rows = (await conn.execute(select(t).where(t.c.run_id == run.id, t.c.status == "open"))).all()
    if not rows:
        return False
    begrippen = await _invoer_begrippen(conn, werkgebied_id, run.invoer)
    weg = {row.id: reden for row in rows if (reden := _toets_opnieuw(run.invoer, row, begrippen))}
    if weg:
        await _laat_vervallen(conn, werkgebied_id, regel_id, weg, actor, "toets")
    return len(weg) < len(rows)


def _toets_opnieuw(invoer: dict, row, begrippen: dict[str, dict]) -> str:
    """Een bewaard open voorstel opnieuw door `_toets`: "" als het die nog haalt, anders de reden waarom het vervalt."""
    try:
        waarde, reden = _toets(invoer, _als_invoer(row), begrippen)
    except ValidationError as e:
        waarde, reden = None, "het past niet meer in het contract: " + _fout(e)
    return "" if waarde is not None else f"De toets van nu keurt dit af: {reden}."


def _als_invoer(row) -> VoorstelInvoer:
    """Een bewaard voorstel terug in de vorm waarin graph-qa het aanleverde, om het opnieuw te toetsen."""
    w, veld = row.waarde, {"blok": row.blok, "motivatie": row.motivatie, "aandacht": row.aandacht}
    if "gevallen" in w:
        return VoorstelInvoer(**veld, gevallen=w["gevallen"])
    if "voorbeeld" in w:
        return VoorstelInvoer(**veld, voorbeeld=w["voorbeeld"])
    if "bron" in w:
        return VoorstelInvoer(**veld, interpretatiebron={**w["bron"], "passage": w["passage"]})
    return VoorstelInvoer(**veld, tekst=w["tekst"])


async def _laat_vervallen(conn, werkgebied_id: str, regel_id: str, redenen: dict[str, str], actor: str,
                          oorzaak: str) -> None:
    """Deze open voorstellen vervallen (ADR-021 bijlage B): niet meer open, niet over te nemen, bewaard met de reden en
    zonder `besloten_door`, want de jurist besliste er niet over. Wat op een vervallen voorstel `gevallen` rust,
    vervalt mee. `oorzaak`: `toets`, of het id van het voorstel waarop het rustte."""
    t = db.regel_kaartvoorstellen
    nu = db.utcnow()
    for vid, reden in redenen.items():
        row = (await conn.execute(update(t).where(t.c.id == vid, t.c.status == "open").values(
            status="vervallen", reden=reden, besloten_door=None, besloten_op=nu).returning(t.c.blok))).first()
        if row is None:
            continue
        await werkgebied_audit(conn, werkgebied_id, actor, "regel-voorstel-vervallen",
                               {"voorstel_id": vid, "regel_id": regel_id, "blok": row.blok, "reden": reden,
                                "oorzaak": oorzaak})
        if row.blok == "gevallen":
            await _laat_rustende_vervallen(conn, werkgebied_id, regel_id, vid, "vervallen", actor)


async def _laat_rustende_vervallen(conn, werkgebied_id: str, regel_id: str, voorstel_id: str, hoe: str,
                                   actor: str) -> None:
    """Wat op het voorstel `gevallen` rust dat nu `hoe` (afgewezen of vervallen) is, vervalt mee."""
    t = db.regel_kaartvoorstellen
    rows = (await conn.execute(select(t.c.id, t.c.basis).where(t.c.regel_id == regel_id, t.c.status == "open"))).all()
    rustend = [x.id for x in rows if (x.basis or {}).get("voorstel_id") == voorstel_id]
    if rustend:
        reden = f"Het voorstel voor de gevallen waarop dit rust, is {hoe}."
        await _laat_vervallen(conn, werkgebied_id, regel_id, dict.fromkeys(rustend, reden), actor, voorstel_id)


async def _run_rij(conn, werkgebied_id: str, regel_id: str, run_id: str, slot: bool = False):
    r = db.regel_kaartruns
    q = select(r).where(r.c.id == run_id, r.c.werkgebied_id == werkgebied_id, r.c.regel_id == regel_id)
    row = (await conn.execute(q.with_for_update() if slot else q)).first()
    if row is None:
        raise HTTPException(404, "Run bestaat niet.")
    return row


async def haal_run(werkgebied_id: str, regel_id: str, run_id: str, met_invoer: bool = False) -> dict:
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        return _run(await _run_rij(conn, werkgebied_id, regel_id, run_id), met_invoer)


async def loopt(werkgebied_id: str, regel_id: str, run_id: str) -> dict:
    """graph-qa begint (of leeft nog): de stilteklok begint opnieuw."""
    await haal_run(werkgebied_id, regel_id, run_id)            # 404 als de run hier niet hoort
    await runs.zet_loopt(db.regel_kaartruns, run_id)
    return await haal_run(werkgebied_id, regel_id, run_id)


async def mislukt(werkgebied_id: str, regel_id: str, run_id: str, reden: str) -> dict:
    await haal_run(werkgebied_id, regel_id, run_id)
    await runs.zet_mislukt(db.regel_kaartruns, run_id, reden)
    return await haal_run(werkgebied_id, regel_id, run_id)


# --- de uitkomst van graph-qa --------------------------------------------------------------------

def _gevallen_eff(invoer: dict) -> list[dict]:
    """De gevallen waarop deze run rekent: die van het voorstel waarop hij rust, anders die van de regel."""
    return (invoer.get("op_voorstel") or {}).get("gevallen") or invoer["regel"]["inhoud"]["gevallen"]


def _fout(e: ValidationError) -> str:
    fouten = e.errors()
    if not fouten:
        return "past niet in het contract"
    plek = ".".join(str(p) for p in fouten[0]["loc"])
    return fouten[0]["msg"] + (f" ({plek})" if plek else "")


def _toets(invoer: dict, v: VoorstelInvoer, begrippen: dict[str, dict]) -> tuple[dict | None, str]:
    """Toetst één voorstel en geeft (waarde, reden): de waarde zoals ze wordt bewaard, of None met de reden waarom het
    wegvalt. `begrippen`: de begrippen die de invoer kent (termen en regel), met klasse en waardebereik."""
    if v.blok != BLOK[invoer["actie"]]:
        return None, f"een voorstel voor {v.blok} hoort niet bij de actie {invoer['actie']}"
    inhoud = invoer["regel"]["inhoud"]
    if v.gevallen is not None:
        gevallen = [g.model_dump(mode="json") for g in v.gevallen]
        mag = {x["begrip_id"] for x in invoer["termen"]["begrippen"]}
        vreemd = sorted(set(begrippen_in_termen({"gevallen": gevallen})) - mag)
        if vreemd:
            # Buiten de lijst kent de api geen naam: dan het id, als id herkenbaar.
            return None, ("het noemt een begrip dat niet in de lijst van het werkgebied staat ("
                          + regel_store.opsomming([f"id {i}" for i in vreemd]) + ")")
        try:
            nieuw = regel_store.inhoud_van(RegelInhoud.model_validate({**inhoud, "gevallen": gevallen}))
        except ValidationError as e:
            return None, "de gevallen passen niet in de regel: " + _fout(e)
        if (fouten := regel_rekenen.termfouten(nieuw, begrippen)):
            return None, "de termen kloppen niet: " + "; ".join(f[:1].lower() + f[1:].rstrip(".") for f in fouten)
        return {"gevallen": nieuw["gevallen"]}, ""
    if v.voorbeeld is not None:
        eff = {**inhoud, "gevallen": _gevallen_eff(invoer)}
        a = regel_store.afgeleid(eff, begrippen)
        vreemd = sorted({w.begrip_id for w in v.voorbeeld.waarden} - set(a["invoer"]) - set(a["parameters"]))
        if vreemd:
            return None, ("het voorbeeld geeft een waarde voor een begrip dat geen invoer van de regel is: "
                          + regel_store.opsomming([(begrippen.get(i) or {}).get("naam") or i for i in vreemd]))
        return {"voorbeeld": v.voorbeeld.model_dump(mode="json")}, ""
    if v.interpretatiebron is not None:
        b = v.interpretatiebron.model_dump(mode="json")
        return {"bron": {k: x for k, x in b.items() if k != "passage" and x not in ("", None)},
                "passage": b["passage"]}, ""
    return {"tekst": v.tekst}, ""


async def _invoer_begrippen(conn, werkgebied_id: str, invoer: dict) -> dict[str, dict]:
    """De begrippen die de invoer van een run kent (termen en regel), met klasse en waardebereik: waarmee `_toets` werkt."""
    ids = {x["begrip_id"] for x in invoer["termen"]["begrippen"]} | set(genoemde_begrippen(invoer["regel"]["inhoud"]))
    return await regel_store._begrippen(conn, werkgebied_id, ids)


def _voorspelling(inhoud: dict, gevallen: list[dict], voorbeeld: dict, begrippen: dict[str, dict]) -> dict:
    b = regel_rekenen.voorspel({**inhoud, "gevallen": gevallen}, voorbeeld, begrippen)
    return {"uitvoer": b["uitvoer"], "kan": b["kan"], "reden": b["reden"],
            "wijkt_af": regel_rekenen.wijkt_af(b, voorbeeld, regel_rekenen.uitvoer_bereik(inhoud, begrippen))}


def _basis(invoer: dict, blok: str) -> dict:
    inhoud = invoer["regel"]["inhoud"]
    basis: dict[str, Any] = {"revisie": invoer["regel"]["revisie"], "gevallen": inhoud["gevallen"]}
    if blok in ("uitleg", "toelichting"):
        basis["tekst"] = inhoud.get(blok) or ""
    if invoer.get("op_voorstel"):
        basis["voorstel_id"] = invoer["op_voorstel"]["id"]
        basis["op_gevallen"] = invoer["op_voorstel"]["gevallen"]
    return basis


async def zet_uitkomst(werkgebied_id: str, regel_id: str, run_id: str, u: KaartUitkomst, actor: str) -> dict:
    """De voorstellen van graph-qa, getoetst en bewaard; daarmee is de run klaar. Wat de toets niet haalt, valt weg met
    een regel in `melding`."""
    h = _hash(u.model_dump(mode="json", exclude={"meting", "tokens"}))
    r, t = db.regel_kaartruns, db.regel_kaartvoorstellen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = await _run_rij(conn, werkgebied_id, regel_id, run_id, slot=True)
        if u.invoer_id != row.invoer_id:
            raise HTTPException(422, "De uitkomst hoort bij een andere invoer dan deze run.")
        if row.status == "klaar":
            if row.uitkomst_hash == h:
                return await _voorstellen_in(conn, werkgebied_id, regel_id, "alle")
            raise HTTPException(409, "Deze run is al klaar, met een andere uitkomst.")
        invoer = row.invoer
        begrippen = await _invoer_begrippen(conn, werkgebied_id, invoer)
        door = {"bron": "model", "model": u.model, "promptversie": u.promptversie}
        nu, weg, n = db.utcnow(), [], 0
        for i, v in enumerate(u.voorstellen, start=1):
            waarde, reden = _toets(invoer, v, begrippen)
            if waarde is None:
                weg.append(f"Voorstel {i} viel weg: {reden}.")
                continue
            aandacht, punten = v.aandacht, list(v.aandachtspunten)
            if "voorbeeld" in waarde:
                vs = _voorspelling(invoer["regel"]["inhoud"], _gevallen_eff(invoer), waarde["voorbeeld"], begrippen)
                if vs["wijkt_af"]:
                    aandacht, punten = "geel", [*punten, vs["wijkt_af"]][:20]
            await conn.execute(insert(t).values(
                id=str(uuid.uuid4()), werkgebied_id=werkgebied_id, regel_id=regel_id, run_id=run_id, actie=row.actie,
                blok=v.blok, volgorde=n, basis=_basis(invoer, v.blok), waarde=waarde,
                motivatie=" ".join(v.motivatie.split()), aandacht=aandacht, aandachtspunten=punten, door=door,
                status="open", reden="", gemaakt=nu))
            n += 1
        melding = "\n".join(x for x in [u.melding.strip(), *weg] if x)
        await conn.execute(update(r).where(r.c.id == run_id).values(
            status="klaar", melding=melding, uitkomst_hash=h, gewijzigd=nu,
            meting={**u.meting, "model": u.model, "promptversie": u.promptversie, "tokens": u.tokens,
                    "weggevallen": len(weg)}))
        await werkgebied_audit(conn, werkgebied_id, actor, "regel-kaartvoorstellen",
                               {"run": run_id, "regel_id": regel_id, "actie": row.actie, "voorstellen": n,
                                "weggevallen": len(weg), "model": u.model})
        return await _voorstellen_in(conn, werkgebied_id, regel_id, "alle")


# --- lezen ------------------------------------------------------------------------------------

def _stand(row, inhoud: dict, basis_status: str) -> str:
    """`klaar` (over te nemen), `wacht` (het voorstel `gevallen` waarop het rust is nog open) of `verouderd`."""
    b = row.basis or {}
    if b.get("voorstel_id"):
        if inhoud["gevallen"] != b["op_gevallen"]:
            return "wacht" if basis_status == "open" else "verouderd"
    elif row.blok == "gevallen" and inhoud["gevallen"] != b["gevallen"]:
        return "verouderd"
    if row.blok in ("uitleg", "toelichting") and (inhoud.get(row.blok) or "") != b.get("tekst", ""):
        return "verouderd"
    return "klaar"


async def _regel_met(conn, werkgebied_id: str, rij, gevallen: list[dict]) -> dict:
    """De regel zoals hij zou zijn met deze gevallen: zin, poort en de rest, zonder iets te schrijven."""
    nu = SimpleNamespace(**{**rij._mapping, "inhoud": {**rij.inhoud, "gevallen": gevallen}})
    return (await regel_store._lees(conn, werkgebied_id, [nu]))[0]


#: Wat een voorstel `gevallen` van de regeltekst meegeeft: de zin, en per geval de zinnen in delen (ADR-021 bijlage A).
_ZIN = ("tekst", "markdown", "gevallen")


async def _voorstel(conn, werkgebied_id: str, row, rij, begrippen: dict[str, dict], status_van: dict[str, str]) -> dict:
    inhoud = rij.inhoud
    uit: dict[str, Any] = {
        "id": row.id, "regel_id": row.regel_id, "run_id": row.run_id, "actie": row.actie, "blok": row.blok,
        "volgorde": row.volgorde, "basis": row.basis, "waarde": row.waarde, "motivatie": row.motivatie,
        "aandacht": row.aandacht, "aandachtspunten": row.aandachtspunten, "door": row.door, "status": row.status,
        "verouderd": False, "wacht_op_regel": False, "reden": row.reden, "besloten_door": row.besloten_door,
        "besloten_op": db.aware(row.besloten_op).isoformat() if row.besloten_op else None,
        "regel_revisie": row.regel_revisie, "gemaakt": db.aware(row.gemaakt).isoformat()}
    stand = _stand(row, inhoud, status_van.get((row.basis or {}).get("voorstel_id", ""), ""))
    if row.status == "open":
        uit.update(verouderd=stand == "verouderd", wacht_op_regel=stand == "wacht")
        if (row.basis or {}).get("voorstel_id"):
            uit["op_voorstel"] = {"id": row.basis["voorstel_id"], "status": status_van.get(row.basis["voorstel_id"], "")}
    if row.blok == "gevallen":
        if row.status == "open":
            regel = await _regel_met(conn, werkgebied_id, rij, row.waarde["gevallen"])
            uit["regeltekst"] = {k: regel["regeltekst"][k] for k in _ZIN}
            uit["poort"] = {"mag": regel["poort"]["mag"], "redenen": regel["poort"]["redenen"]}
        else:
            namen = {i: b["naam"] for i, b in begrippen.items()}
            tekst = regeltekst({**inhoud, "gevallen": row.waarde["gevallen"]}, namen, begrippen)
            uit["regeltekst"] = {k: tekst[k] for k in _ZIN}
    elif row.blok == "voorbeelden":
        gevallen = row.basis["op_gevallen"] if stand == "wacht" else inhoud["gevallen"]
        vs = _voorspelling(inhoud, gevallen, row.waarde["voorbeeld"], begrippen)
        uit["voorspelling"] = {k: vs[k] for k in ("uitvoer", "kan", "reden")}
    return uit


async def _voorstellen_in(conn, werkgebied_id: str, regel_id: str, status: str = "open") -> dict:
    t, r, g = db.regel_kaartvoorstellen, db.regel_kaartruns, db.regels
    rij = (await conn.execute(select(g).where(g.c.id == regel_id, g.c.werkgebied_id == werkgebied_id))).first()
    if rij is None:
        raise regel_store._niet_gevonden()
    rows = (await conn.execute(select(t).where(t.c.regel_id == regel_id, t.c.werkgebied_id == werkgebied_id)
                               .order_by(t.c.gemaakt.desc(), t.c.volgorde))).all()
    status_van = {x.id: x.status for x in rows}
    if status == "open":
        rows = [x for x in rows if x.status == "open"]
    ids = set(genoemde_begrippen(rij.inhoud))
    for x in rows:
        if x.blok == "gevallen":
            ids |= set(begrippen_in_termen(x.waarde))
        ids |= set(begrippen_in_termen({"gevallen": (x.basis or {}).get("op_gevallen") or []}))
        if x.blok == "voorbeelden":
            ids |= {w["begrip_id"] for w in x.waarde["voorbeeld"]["waarden"]}
    begrippen = await regel_store._begrippen(conn, werkgebied_id, ids)
    laatste: dict[str, dict] = {}
    for x in (await conn.execute(select(r).where(r.c.regel_id == regel_id, r.c.werkgebied_id == werkgebied_id)
                                 .order_by(r.c.gestart.desc()))).all():
        laatste.setdefault(x.actie, _run(x))
    return {"voorstellen": [await _voorstel(conn, werkgebied_id, x, rij, begrippen, status_van) for x in rows],
            "runs": laatste}


async def voorstellen(werkgebied_id: str, regel_id: str, status: str = "open") -> dict:
    """De voorstellen van Lex bij deze regel (standaard alleen open; `alle`: ook besloten, nieuwste eerst) en per actie
    de laatste run (lopend, klaar of mislukt)."""
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        return await _voorstellen_in(conn, werkgebied_id, regel_id, status)


async def budget(userid: str) -> dict:
    stand = await verbruik.stand(userid)
    return {"resterend": stand.resterend, "budget": stand.budget, "actief": stand.actief,
            "geblokkeerd": stand.geblokkeerd}


# --- besluiten ----------------------------------------------------------------------------------

async def _voorstel_rij(conn, werkgebied_id: str, regel_id: str, voorstel_id: str):
    t = db.regel_kaartvoorstellen
    row = (await conn.execute(select(t).where(t.c.id == voorstel_id, t.c.werkgebied_id == werkgebied_id,
                                              t.c.regel_id == regel_id).with_for_update())).first()
    if row is None:
        raise HTTPException(404, {"fout": "niet_gevonden", "melding": "Dit voorstel bestaat niet (meer)."})
    if row.status != "open":
        raise HTTPException(409, {"fout": "al_besloten", "status": row.status, "regel_revisie": row.regel_revisie,
                                  "melding": "Over dit voorstel is al besloten."})
    return row


def _toets_stand(row, inhoud: dict, o: VoorstelOvername, basis_status: str) -> None:
    """Wacht het voorstel op voorgestelde gevallen, dan 409 `wacht_op_regel`; is het verouderd en zag de jurist de stand
    van nu niet, dan 409 `voorstel_verouderd`."""
    stand = _stand(row, inhoud, basis_status)
    if stand == "wacht":
        raise HTTPException(409, {"fout": "wacht_op_regel", "voorstel_id": row.basis["voorstel_id"],
                                  "melding": "Dit rust op voorgestelde gevallen; neem die eerst over (of wijs dit af)."})
    if stand == "verouderd" and not o.nu_gezien:
        blok = row.blok if row.blok in VERVANGT else "gevallen"
        toen = row.basis.get("tekst", "") if blok in ("uitleg", "toelichting") else \
            row.basis.get("op_gevallen", row.basis["gevallen"])
        nu = (inhoud.get(blok) or "") if blok in ("uitleg", "toelichting") else inhoud["gevallen"]
        raise HTTPException(409, {"fout": "voorstel_verouderd", "toen": toen, "nu": nu, "voorstel": row.waarde,
                                  "melding": "De regel veranderde nadat Lex dit voorstelde; vergelijk voordat je iets "
                                             "overneemt."})


def _neem_over(inhoud: dict, row, o: VoorstelOvername) -> tuple[dict, bool]:
    """De inhoud na overnemen, en of de jurist het voorstel aanpaste."""
    w = row.waarde
    if o.aanpassing is not None and row.blok not in ("uitleg", "toelichting"):
        raise HTTPException(422, {"fout": "aanpassing", "melding": "Aanpassen kan bij uitleg en toelichting; pas de "
                                                                  "regel daarna aan op de pagina."})
    if row.blok == "gevallen":
        return {**inhoud, "gevallen": w["gevallen"]}, False
    if row.blok in ("uitleg", "toelichting"):
        tekst = (o.aanpassing or "").strip() or w["tekst"]
        return {**inhoud, row.blok: tekst}, tekst != w["tekst"]
    if row.blok == "interpretatie":
        bronnen = list(inhoud.get("interpretatiebronnen") or [])
        if not any(x.get("soort") == w["bron"]["soort"] and x.get("vindplaats") == w["bron"]["vindplaats"]
                   for x in bronnen):
            bronnen.append(w["bron"])
        return {**inhoud, "interpretatiebronnen": bronnen}, False
    vb = w["voorbeeld"]
    return {**inhoud, "voorbeelden": [*(inhoud.get("voorbeelden") or []),
                                      {"waarden": vb["waarden"], "uitvoer": vb["uitvoer"],
                                       "toelichting": vb.get("toelichting", "")}]}, False


async def overnemen(werkgebied: dict, regel_id: str, voorstel_id: str, o: VoorstelOvername, actor: str) -> dict:
    """Het voorstel in de regel, langs het schrijfpad van `regel_store` (revisie, revisiekopie, audit; een geaccordeerde
    regel gaat terug naar concept), in één transactie met het besluit erover. Geeft de regel."""
    wid, t = werkgebied["id"], db.regel_kaartvoorstellen
    detail: dict = {}
    async with db.get_engine().begin() as conn:
        async with regel_store._gewijzigd_in(conn, wid, regel_id, o.verwachte_revisie, actor,
                                             "regel-voorstel-overgenomen", detail) as (rij, stand):
            row = await _voorstel_rij(conn, wid, regel_id, voorstel_id)
            basis_status = ""
            if (row.basis or {}).get("voorstel_id"):
                basis_status = (await conn.execute(select(t.c.status).where(
                    t.c.id == row.basis["voorstel_id"], t.c.regel_id == regel_id))).scalar() or ""
            _toets_stand(row, rij.inhoud, o, basis_status)
            nieuw, aangepast = _neem_over(rij.inhoud, row, o)
            try:
                nieuw = regel_store.inhoud_van(RegelInhoud.model_validate(nieuw))
            except ValidationError as fout:
                raise regel_store._contractfout(fout) from fout
            await regel_store.in_vaste_vorm(conn, wid, nieuw)
            oud_vb = rij.inhoud.get("voorbeelden") or []
            nieuw["voorbeelden"] = regel_store.voorbeelden_na(oud_vb, nieuw.get("voorbeelden") or [], actor)
            if row.blok == "voorbeelden" and len(nieuw["voorbeelden"]) > len(oud_vb):
                nieuw["voorbeelden"][-1]["door"] = "lex"      # Lex maakte het voorbeeld; de jurist beoordeelt het
            detail.update(voorstel_id=voorstel_id, actie=row.actie, blok=row.blok, door=row.door, aangepast=aangepast)
            if (heropend := regel_store.heropen_oordelen(rij.inhoud, nieuw)):
                detail["voorbeelden_heropend"] = heropend
            if nieuw == rij.inhoud:
                stand["geen_wijziging"] = True
            else:
                await regel_store._toets_begrippen(conn, wid, nieuw)
                stand["inhoud"] = nieuw
            revisie = rij.revisie if stand["geen_wijziging"] else rij.revisie + 1
        await conn.execute(update(t).where(t.c.id == voorstel_id).values(
            status="aangepast" if aangepast else "overgenomen", besloten_door=actor, besloten_op=db.utcnow(),
            regel_revisie=revisie))
        if stand["geen_wijziging"]:
            # De regel draagt dit al: geen revisie, wel het besluit.
            await werkgebied_audit(conn, wid, actor, "regel-voorstel-overgenomen",
                                   {**detail, "regel_id": regel_id, "regel_revisie": revisie, "geen_wijziging": True})
    return await regel_store.haal(wid, regel_id)


async def afwijzen(werkgebied_id: str, regel_id: str, voorstel_id: str, reden: str, actor: str) -> dict:
    """Het voorstel blijft bewaard, met wie het afwees en waarom; de regel verandert niet. Wat op een afgewezen voorstel
    `gevallen` rust, vervalt mee."""
    t = db.regel_kaartvoorstellen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = await _voorstel_rij(conn, werkgebied_id, regel_id, voorstel_id)
        await conn.execute(update(t).where(t.c.id == voorstel_id).values(
            status="afgewezen", reden=reden.strip(), besloten_door=actor, besloten_op=db.utcnow()))
        await werkgebied_audit(conn, werkgebied_id, actor, "regel-voorstel-afgewezen",
                               {"voorstel_id": voorstel_id, "regel_id": regel_id, "actie": row.actie, "blok": row.blok,
                                "reden": reden.strip()})
        if row.blok == "gevallen":
            await _laat_rustende_vervallen(conn, werkgebied_id, regel_id, voorstel_id, "afgewezen", actor)
        return await _voorstellen_in(conn, werkgebied_id, regel_id)
