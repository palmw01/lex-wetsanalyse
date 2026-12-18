"""De regels-agent (R5, ADR-018 bijlage A §2.2): afleidingsregels (activiteit 3b) inventariseren, opstellen en toetsen.

| Taak | Keten | Model |
|---|---|---|
| `inventariseren` | dossier → `regels_kern.inventaris` → per uitvoer de dragers en de stand | nee |
| `opstellen` | per uitvoer zonder regel: stand starten → `concept` → `POST …/regels` (herkomst `lex`) → afronden | nee |
| `volledigheidstoets` | de gaten van skelet, regel en keten, zoals de api ze rekent | nee |
| `uitsluiting_toetsen` | per uitvoer met meer gevallen: sluiten ze elkaar uit; en de kringen in de keten | nee |
| `voorbeelden` | één regel → een voorbeeldtabel per geval (normaal, niet vervuld, grens, nul/negatief/onbekend) | nee |

Alles in code, op `agent/regels_kern.py`; het dossier komt uit de api (`lees_dossier`). Een conceptregel is een
voorstel: de jurist accordeert, heropent of wijst af, en *beoordeeld* volgt in de stand uit het accorderen. Ontbreekt
een begrip, dan maakt deze agent het niet: hij zegt welk, en de begrippen-agent stelt het voor. Open punten en
voorbeelden schrijft hij niet weg (bouwplan fase 4b): hij noemt ze in het gesprek.
"""
from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from .. import regels_kern as kern
from ..wetsanalyse_api import WetsanalyseApiFout
from . import Context, Uitkomst, fout, geweigerd

DOEL = ("Inventariseert welke afleidingsregels een werkgebied nodig heeft, stelt ze als concept op uit het regelskelet, "
        "en toetst volledigheid, uitsluiting en voorbeelden; accorderen doet de jurist.")


class Taak(StrEnum):
    INVENTARISEREN = "inventariseren"
    OPSTELLEN = "opstellen"
    VOLLEDIGHEIDSTOETS = "volledigheidstoets"
    UITSLUITING_TOETSEN = "uitsluiting_toetsen"
    VOORBEELDEN = "voorbeelden"


#: Geen taak heeft een modelstap (K2 van het bouwplan fase 4 is een latere keuze).
MODEL_TAKEN: frozenset[Taak] = frozenset()

#: De taken die de drempel van ADR-018 bijlage A §7.4 op de ontwikkelset (Termijnen) nog niet halen, met wat er
#: ontbreekt. Zo'n taak blijft aangeboden, maar zegt bij elke uitkomst dat het een proef is (§7.4: "haalt een stap het
#: niet, dan blijft hij uit"; de regel van de jurist werkt zonder). Haalt een meting de drempel, dan gaat de taak eruit.
#: Meting: `docs/architectuur/metingen/r5-regels-agent-2026-12-08/` en de PR die dit zette.
PROEF: dict[Taak, str] = {
    Taak.OPSTELLEN: "de invoer van een conceptregel klopt nog niet vaak genoeg (een op de drie regels in de meting)",
}


def _als_proef(taak: Taak, u: Uitkomst) -> Uitkomst:
    if taak in PROEF and u.status == "ok":
        u.tekst = (f"*Dit is een proef:* {PROEF[taak]}. Toets elke regel, vooral de invoer; accorderen doe jij.\n\n"
                   + u.tekst)
        u.meting = {**u.meting, "proef": True}
    return u

#: De soort van de stand (`api/app/werkvoortgang_contracts.Soort`).
SOORT = "regels"
#: Zoveel bepalingen leest de agent per beurt; daarboven zegt hij het.
MAX_BEPALINGEN = 60
#: Zoveel weergaven leest het dossier tegelijk bij de api (twee per bepaling).
PARALLEL_LEZEN = 8
#: Zoveel conceptregels per beurt: van onder naar boven, de rest bij de volgende beurt.
MAX_OPSTELLEN = 8
#: Zoveel regels in een lijst in het gesprek.
MAX_REGELS_TEKST = 25


class Invoer(BaseModel):
    taak: Taak
    werkgebied_id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")
    regel_id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")


_ZONDER_WERKGEBIED = ("Over welk werkgebied gaat het? Open het gesprek vanuit een werkgebied, of kies *Vraag Lex* bij "
                      "een regel.")


async def voer_uit(invoer: Invoer, ctx: Context) -> Uitkomst:
    taak = invoer.taak
    if not invoer.werkgebied_id:
        return geweigerd(taak, _ZONDER_WERKGEBIED)
    if taak is Taak.VOORBEELDEN and not invoer.regel_id:
        return geweigerd(taak, "Bij welke regel? Kies *Vraag Lex* bij die regel.")
    ctx.melding("leest de regels en het regelskelet van het werkgebied")
    try:
        d, afgekapt = await lees_dossier(ctx.api, invoer.werkgebied_id)
    except WetsanalyseApiFout as f:
        if f.status == 404:
            return geweigerd(taak, "Dit werkgebied bestaat niet (meer).")
        return fout(taak, "Ik kon het werkgebied niet lezen. Probeer het zo opnieuw.")
    if taak is Taak.INVENTARISEREN:
        u = inventariseren(d)
    elif taak is Taak.OPSTELLEN:
        u = await opstellen(d, ctx)
    elif taak is Taak.VOLLEDIGHEIDSTOETS:
        u = volledigheidstoets(d)
    elif taak is Taak.UITSLUITING_TOETSEN:
        u = uitsluiting_toetsen(d)
    else:
        u = voorbeelden(d, invoer.regel_id)
    if afgekapt and u.status == "ok":
        u.tekst += f"\n\nIk las {MAX_BEPALINGEN} van de {MAX_BEPALINGEN + afgekapt} bepalingen; de rest nog niet."
    u.meting = {**u.meting, "bepalingen": len(d.bepalingen), "afgekapt": afgekapt, "model": False}
    return _als_proef(taak, u)


# --- het dossier ----------------------------------------------------------------------------------------------------

def analysebronnen(wg: dict[str, Any]) -> list[dict[str, Any]]:
    """De selecties met de rol *analyseren*, ook als een actieve deelvraag ze zo noemt (de regel van de werkvoorraad,
    `werkgebied_werkvoorraad.met_deelvraagrol`)."""
    via = {sid for dv in wg.get("deelvragen") or [] if dv.get("status", "actief") == "actief"
           for sid, rol in (dv.get("bron_rollen") or {}).items() if rol == "analyseren"}
    return [s for s in wg.get("bronnen") or [] if s.get("rol") == "analyseren" or s.get("id") in via]


async def lees_dossier(api: Any, werkgebied_id: str) -> tuple[kern.Dossier, int]:
    """Het dossier uit de api, en hoeveel bepalingen er niet in pasten."""
    wg = await api.haal_werkgebied(werkgebied_id)
    bronnen = analysebronnen(wg)
    sem = asyncio.Semaphore(PARALLEL_LEZEN)

    async def weergave(iri: str, vorm: str) -> dict[str, Any]:
        async with sem:
            return await api.haal_weergave(iri, vorm)

    async def bepaling(s: dict[str, Any]) -> dict[str, Any]:
        lijst, skelet = await asyncio.gather(weergave(s["bron_iri"], "lijst"), weergave(s["bron_iri"], "skelet"))
        return {"bron_iri": s["bron_iri"], "label": s.get("label", ""), "rol": "analyseren",
                "lijst": {"elementen": lijst.get("elementen") or [], "relaties": lijst.get("relaties") or []},
                "skelet": {"regels": skelet.get("regels") or []}}

    # Tegelijk, hoogstens `PARALLEL_LEZEN` aanroepen; `gather` houdt de volgorde van de bronnen (review dec 2026, GK7).
    bepalingen = list(await asyncio.gather(*(bepaling(s) for s in bronnen[:MAX_BEPALINGEN])))
    b = await api.lijst_begrippen(werkgebied_id)
    begrippen = [{"id": x["id"], "naam": (x.get("inhoud") or {}).get("naam", ""), "status": x.get("status", "")}
                 for x in b.get("begrippen") or []]
    d = kern.Dossier(werkgebied_id=werkgebied_id, bepalingen=bepalingen, begrippen=begrippen,
                     primair=b.get("primair") or {}, regels=await api.lijst_regels(werkgebied_id),
                     keten=await api.haal_hierarchie(werkgebied_id),
                     voortgang=await api.haal_werkvoortgang(werkgebied_id, SOORT))
    return d, max(0, len(bronnen) - MAX_BEPALINGEN)


def _artefact(d: kern.Dossier) -> dict[str, Any]:
    return {"soort": "regels", "titel": "Afleidingsregels", "ref": {"werkgebied_id": d.werkgebied_id}}


STAND = {"niet_gestart": "niet gestart", "in_behandeling": "in behandeling", "voorlopig_afgerond": "voorlopig afgerond",
         "beoordeeld": "beoordeeld", "opnieuw_bekijken": "opnieuw bekijken"}


# --- inventariseren -------------------------------------------------------------------------------------------------

def inventariseren(d: kern.Dossier) -> Uitkomst:
    groepen = kern.per_uitvoer(kern.inventaris(d))
    if not groepen:
        return Uitkomst(taak=Taak.INVENTARISEREN, artefact=_artefact(d), tekst=(
            "Ik vond in de analysebronnen geen formulering waarop een regel rust: geen Afleidingsregel, geen "
            "Rechtsbetrekking met voorwaarden en geen losse Tijdsaanduiding. Annoteer eerst de bepalingen."))
    regels = ["Deze afleidingsregels heeft het werkgebied nodig, van onder naar boven:", ""]
    for n, (sleutel, dragers) in enumerate(list(groepen.items())[:MAX_REGELS_TEKST], start=1):
        x = dragers[0]
        soorten = ", ".join(sorted({y.soort for y in dragers}))
        bestaand = kern.regel_bij(d, dragers)
        stand = STAND.get(d.stand(sleutel), d.stand(sleutel))
        delen = [f"{len(dragers)} {'drager' if len(dragers) == 1 else 'dragers'} ({soorten})", stand]
        if bestaand:
            delen.append(f"regel *{bestaand.get('naam') or bestaand['id']}* ({bestaand.get('status', '')})")
        if not x.begrip_id:
            delen.append("nog geen uitvoerbegrip")
        regels.append(f"{n}. **{x.uitvoer_naam}** – {'; '.join(delen)}")
    if len(groepen) > MAX_REGELS_TEKST:
        regels.append(f"… en {len(groepen) - MAX_REGELS_TEKST} meer.")
    telling = {s: sum(1 for ds in groepen.values() for y in ds if y.soort == s) for s in kern.DRAGERSOORTEN}
    return Uitkomst(taak=Taak.INVENTARISEREN, artefact=_artefact(d), tekst="\n".join(regels),
                    meting={"uitvoeren": len(groepen), "dragers": telling})


# --- opstellen ------------------------------------------------------------------------------------------------------

async def opstellen(d: kern.Dossier, ctx: Context) -> Uitkomst:
    """Van onder naar boven een conceptregel per uitvoer zonder regel. Per uitvoer de stand: starten, voorstellen,
    voorlopig afronden. Ontbreekt een begrip, dan zegt Lex welk en start hij niets."""
    groepen = kern.per_uitvoer(kern.inventaris(d))
    voorgesteld: list[tuple[str, str]] = []
    wacht: list[tuple[str, list[str]]] = []
    al: list[str] = []
    for sleutel, dragers in groepen.items():
        if len(voorgesteld) >= MAX_OPSTELLEN:
            break
        if kern.regel_bij(d, dragers) or d.stand(sleutel) == "beoordeeld":
            al.append(dragers[0].uitvoer_naam)
            continue
        c = kern.concept(d, dragers)
        aanmaak = c.aanmaak
        if aanmaak is None:
            wacht.append((c.uitvoer, c.ontbreekt))
            continue
        ctx.melding(f"stelt de regel voor “{c.uitvoer}” op")
        # De stand gaat pas na een geslaagde POST naar "in behandeling": een 409 of 422 laat haar zoals ze was, en de
        # api kent geen weg terug van "in behandeling" naar "niet gestart".
        try:
            regel = await ctx.api.stel_regel_voor(d.werkgebied_id, aanmaak)
        except WetsanalyseApiFout as f:
            if f.status == 409:                    # intussen een regel met die uitvoer: niets dubbel
                al.append(c.uitvoer)
                continue
            if f.status == 422:
                wacht.append((c.uitvoer, [f"de api nam het voorstel niet aan ({f.reden or 'ongeldig'})"]))
                continue
            raise
        stand = await _stap(ctx, d, sleutel, "starten", c.uitvoer)
        await _stap(ctx, d, sleutel, "afronden", c.uitvoer, (stand or {}).get("revisie"))
        voorgesteld.append((regel.get("id", ""), c.uitvoer))
    tekst = _opstellen_tekst(voorgesteld, wacht, al, len(groepen))
    return Uitkomst(taak=Taak.OPSTELLEN, artefact=_artefact(d), tekst=tekst, voorstellen=[i for i, _ in voorgesteld],
                    meting={"voorgesteld": len(voorgesteld), "wacht": len(wacht), "al": len(al)})


async def _stap(ctx: Context, d: kern.Dossier, sleutel: str, actie: str, label: str,
                revisie: int | None = None) -> dict[str, Any] | None:
    """De stand zetten; een conflict (iemand anders zette haar intussen) laat het voorstel niet falen."""
    if revisie is None:
        revisie = next((v.get("revisie") for v in d.voortgang if v.get("onderwerp") == sleutel), None) or None
    try:
        return await ctx.api.zet_werkvoortgang(d.werkgebied_id, SOORT, sleutel[:64], actie,
                                               verwachte_revisie=revisie, label=label)
    except WetsanalyseApiFout as f:
        if f.status in (409, 412, 422):
            return None
        raise


def _opstellen_tekst(voorgesteld: list[tuple[str, str]], wacht: list[tuple[str, list[str]]], al: list[str],
                     totaal: int) -> str:
    if not totaal:
        return "Ik vond geen formulering waarop een regel rust. Annoteer eerst de bepalingen."
    regels: list[str] = []
    if voorgesteld:
        regels += ["Ik stelde deze regels voor, als concept:", ""]
        regels += [f"- {naam}" for _, naam in voorgesteld]
        regels += ["", "Beoordeel ze op de regelkaart; accorderen doe jij."]
    if wacht:
        regels += ["", "Deze regels kan ik nog niet opstellen, want er ontbreekt iets:", ""]
        regels += [f"- {naam}: {'; '.join(ontbreekt)}" for naam, ontbreekt in wacht[:MAX_REGELS_TEKST]]
        regels += ["", "Laat de begrippen-agent de ontbrekende begrippen voorstellen, en vraag het daarna opnieuw."]
    if al and not voorgesteld and not wacht:
        regels.append(f"Elke uitvoer heeft al een regel ({len(al)}).")
    rest = totaal - len(voorgesteld) - len(wacht) - len(al)
    if rest > 0:
        regels += ["", f"Er staan nog {rest} uitvoeren open; vraag het opnieuw voor de volgende."]
    return "\n".join(regels).strip()


# --- volledigheidstoets ---------------------------------------------------------------------------------------------

def volledigheidstoets(d: kern.Dossier) -> Uitkomst:
    gaten = kern.gaten(d)
    if not gaten:
        return Uitkomst(taak=Taak.VOLLEDIGHEIDSTOETS, artefact=_artefact(d),
                        tekst="Ik vond geen gaten in het regelskelet, de regels of de keten.", meting={"gaten": 0})
    regels = [f"Ik vond {len(gaten)} {'gat' if len(gaten) == 1 else 'gaten'}. Een gat is een signaal, geen afwijzing.", ""]
    for soort, kop in (("skelet", "In het regelskelet"), ("regel", "In de regels"), ("keten", "In de keten")):
        hier = [g for g in gaten if g["waar"]["soort"] == soort]
        if hier:
            regels.append(f"{kop}:")
            for g in hier[:MAX_REGELS_TEKST]:
                waar = g["waar"].get("tekst") or ""
                regels.append(f"- {g.get('tekst', g.get('code', ''))}" + (f" (“{waar[:80]}”)" if waar else ""))
            regels.append("")
    return Uitkomst(taak=Taak.VOLLEDIGHEIDSTOETS, artefact=_artefact(d), tekst="\n".join(regels).strip(),
                    meting={"gaten": len(gaten)})


# --- uitsluiting ----------------------------------------------------------------------------------------------------

UITKOMST = {kern.SLUITEN_UIT: "sluiten elkaar uit", kern.SLUITEN_NIET_UIT: "overlappen",
            kern.NIET_VAST_TE_STELLEN: "niet vast te stellen in code: een open punt voor jou"}


def uitsluiting_toetsen(d: kern.Dossier) -> Uitkomst:
    per = kern.uitsluiting(d)
    kring = kern.kringen(d)
    namen = {r["id"]: r.get("naam") or r["id"] for r in d.regels}
    if not per and not kring:
        return Uitkomst(taak=Taak.UITSLUITING_TOETSEN, artefact=_artefact(d), meting={"paren": 0, "kringen": 0},
                        tekst="Geen uitvoer heeft meer dan één geval, en de keten heeft geen kring.")
    regels: list[str] = []
    for u in per:
        regels += [f"**{u['uitvoer']}**:", ""]
        for p in u["paren"]:
            regels.append(f"- {p['a']['geval'] or namen.get(p['a']['regel_id'])} en "
                          f"{p['b']['geval'] or namen.get(p['b']['regel_id'])}: {UITKOMST[p['uitkomst']]}")
        regels.append("")
    for k in kring:
        regels.append(f"Een kring in de keten: {', '.join(namen.get(i, i) for i in k)} leiden elkaars invoer af.")
    open_ = sum(p["uitkomst"] == kern.NIET_VAST_TE_STELLEN for u in per for p in u["paren"])
    if open_:
        regels += ["", "Wat de code niet kan vaststellen, leg je vast als open punt bij de regel."]
    return Uitkomst(taak=Taak.UITSLUITING_TOETSEN, artefact=_artefact(d), tekst="\n".join(regels).strip(),
                    meting={"paren": sum(len(u["paren"]) for u in per), "open": open_, "kringen": len(kring)})


# --- voorbeelden ----------------------------------------------------------------------------------------------------

def voorbeelden(d: kern.Dossier, regel_id: str) -> Uitkomst:
    regel = next((r for r in d.regels if r.get("id") == regel_id), None)
    if regel is None:
        return geweigerd(Taak.VOORBEELDEN, "Die regel ken ik niet in dit werkgebied.")
    namen = {b["id"]: b["naam"] for b in d.begrippen}
    rijen = kern.voorbeelden(regel, namen)
    regels = [f"Voorbeelden om **{regel.get('naam') or regel_id}** door te rekenen; de uitkomst vul jij in:", ""]
    geval = None
    for r in rijen:
        if r["geval"] != geval and r["geval"]:
            geval = r["geval"]
            regels += ["", f"{geval}:"]
        regels.append(f"- {r['soort'].replace('_', ' ')}: {r['invoer']}")
    return Uitkomst(taak=Taak.VOORBEELDEN, tekst="\n".join(regels).strip(), meting={"voorbeelden": len(rijen)},
                    artefact={"soort": "regel", "titel": regel.get("naam") or "Regel",
                              "ref": {"werkgebied_id": d.werkgebied_id, "regel_id": regel_id}})
