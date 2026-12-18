"""De regels-agent (R5, ADR-018 bijlage A §2.2): afleidingsregels (activiteit 3b) inventariseren, voorstellen en toetsen.

| Taak | Keten | Model |
|---|---|---|
| `inventariseren` | dossier → `regels_kern.inventaris` → per uitvoer de dragers en de stand | nee |
| `voorstellen` | per uitvoer zonder regel: `voorstel` (het concept in contract v2, met bepaling, citaat en grondslag uit code) → `POST …/regels/voorstellen` → stand starten; geen kaartje zonder begrip of bewerking | één stap per run: de naam van de uitvoer als er geen uitvoerbegrip is (`regel_uitvoernaam`), code toetst |
| `volledigheidstoets` | de gaten van skelet, regel en keten, zoals de api ze rekent | nee |
| `uitsluiting_toetsen` | per uitvoer met meer gevallen: sluiten ze elkaar uit; en de kringen in de keten | nee |
| `voorbeelden` | één regel → een voorbeeldtabel per geval (normaal, niet vervuld, grens, nul/negatief/onbekend) | nee |
| `uitwerken` | één regel, per blok (ADR-021 bijlage B): `regel` (de gevallen), `uitleg`, `toelichting`, `voorbeelden` als kaartrun (`regel_kaart.py`), `interpretatie` langs de leesronde, of `alles`: eerst de gevallen, dan op dat voorstel uitleg en voorbeelden | ja, één stap per blok |

Alles behalve `uitwerken` en de naam van de uitvoer in code, op `agent/regels_kern.py`; het dossier komt uit de api (`lees_dossier`). Lex schrijft geen regel
(ADR-021 §7): hij legt per uitvoer een voorstelkaartje neer op de tab Regels, en de jurist maakt de regel (*Regel
maken*) of zegt *Niet nu*. Ontbreekt een begrip, dan maakt deze agent het niet: het kaartje en het gesprek zeggen welk,
en de jurist maakt het op Begrippen. Open punten en voorbeelden schrijft hij niet weg (bouwplan fase 4b): hij noemt ze
in het gesprek.
"""
from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from .. import regels_kern as kern
from ..wetsanalyse_api import WetsanalyseApiFout
from . import Context, Uitkomst, fout, geweigerd

DOEL = ("Inventariseert welke afleidingsregels een werkgebied nodig heeft, stelt ze voor als kaartje op de tab Regels, "
        "en toetst volledigheid, uitsluiting en voorbeelden; de regel maken en accorderen doet de jurist.")


class Taak(StrEnum):
    INVENTARISEREN = "inventariseren"
    VOORSTELLEN = "voorstellen"
    VOLLEDIGHEIDSTOETS = "volledigheidstoets"
    UITSLUITING_TOETSEN = "uitsluiting_toetsen"
    VOORBEELDEN = "voorbeelden"
    UITWERKEN = "uitwerken"


#: *Uitwerken* heeft een modelstap per blok (`regel_kaartacties.py`); *voorstellen* één per run voor de naam van de
#: uitvoer van de kaartjes zonder uitvoerbegrip (`regel_uitvoernaam.py`), die code toetst. Al het andere is code.
MODEL_TAKEN: frozenset[Taak] = frozenset({Taak.VOORSTELLEN, Taak.UITWERKEN})

#: De blokken van *uitwerken* (ADR-021 bijlage B), en `alles`.
UitwerkActie = Literal["regel", "uitleg", "toelichting", "interpretatie", "voorbeelden", "alles"]
#: Een klik op *Bespreek met Lex* bij een regel (`models.ACTIE_TAAK`) → het blok. *Zoek de interpretatie* is de actie
#: `interpretatie_zoeken` van de leesronde, met de regel als onderwerp.
ACTIE_BLOK: dict[str, str] = {"regel_uitwerken": "alles", "regel_gevallen": "regel", "regel_uitleg": "uitleg",
                              "regel_toelichting": "toelichting", "regel_interpretatie": "interpretatie",
                              "regel_voorbeelden": "voorbeelden"}

#: De taken die de drempel van ADR-018 bijlage A §7.4 op de ontwikkelset (Termijnen) nog niet halen, met wat er
#: ontbreekt. Zo'n taak blijft aangeboden, maar zegt bij elke uitkomst dat het een proef is. Sinds ADR-021 §7 schrijft
#: geen taak meer een regel: een voorstel is een kaartje dat de jurist overneemt of weglegt, dus er staat geen proef meer.
#: Metingen: `docs/architectuur/metingen/r5-regels-agent-2026-12-08/` en `…/regels-voorstellen-2026-12-18/`.
PROEF: dict[Taak, str] = {}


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
#: Zoveel voorstelkaartjes per beurt: van onder naar boven, de rest bij de volgende beurt.
MAX_VOORSTELLEN = 12
#: Zoveel regels in een lijst in het gesprek.
MAX_REGELS_TEKST = 25


class Invoer(BaseModel):
    taak: Taak
    werkgebied_id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")
    regel_id: str = Field(default="", pattern=r"^[A-Za-z0-9-]{0,64}$")
    # Alleen bij `uitwerken`: welk blok.
    actie: UitwerkActie = "alles"
    # De regel die de getypte vraag noemt (`regel_beurt.regelterm_uit`); die wint van de focus (review dec 2026, L1).
    regelterm: str = Field(default="", max_length=200)


_ZONDER_WERKGEBIED = ("Over welk werkgebied gaat het? Open het gesprek vanuit een werkgebied, of kies *Vraag Lex* bij "
                      "een regel.")


async def voer_uit(invoer: Invoer, ctx: Context) -> Uitkomst:
    taak = invoer.taak
    if not invoer.werkgebied_id:
        return geweigerd(taak, _ZONDER_WERKGEBIED)
    voorzin = ""
    if taak in (Taak.VOORBEELDEN, Taak.UITWERKEN) and invoer.regelterm:
        gekozen = await _genoemde_regel(invoer, ctx)
        if isinstance(gekozen, Uitkomst):
            return gekozen
        invoer, voorzin = gekozen
    if taak in (Taak.VOORBEELDEN, Taak.UITWERKEN) and not invoer.regel_id:
        return geweigerd(taak, "Bij welke regel? Kies *Vraag Lex* bij die regel.")
    if taak is Taak.UITWERKEN:
        from ..regel_beurt import uitwerken
        u = await uitwerken(ctx, invoer.werkgebied_id, invoer.regel_id, invoer.actie)
        return _met_voorzin(u, voorzin)
    ctx.melding("leest de regels en het regelskelet van het werkgebied")
    try:
        d, afgekapt = await lees_dossier(ctx.api, invoer.werkgebied_id)
    except WetsanalyseApiFout as f:
        if f.status == 404:
            return geweigerd(taak, "Dit werkgebied bestaat niet (meer).")
        return fout(taak, "Ik kon het werkgebied niet lezen. Probeer het zo opnieuw.")
    if taak is Taak.INVENTARISEREN:
        u = inventariseren(d)
    elif taak is Taak.VOORSTELLEN:
        u = await voorstellen(d, ctx)
    elif taak is Taak.VOLLEDIGHEIDSTOETS:
        u = volledigheidstoets(d)
    elif taak is Taak.UITSLUITING_TOETSEN:
        u = uitsluiting_toetsen(d)
    else:
        u = _met_voorzin(voorbeelden(d, invoer.regel_id), voorzin)
    if afgekapt and u.status == "ok":
        u.tekst += f"\n\nIk las {MAX_BEPALINGEN} van de {MAX_BEPALINGEN + afgekapt} bepalingen; de rest nog niet."
    u.meting = {"model": False, **u.meting, "bepalingen": len(d.bepalingen), "afgekapt": afgekapt}
    return _als_proef(taak, u)


async def _genoemde_regel(invoer: Invoer, ctx: Context) -> tuple[Invoer, str] | Uitkomst:
    """De regel die de vraag noemt, in plaats van de regel uit het onderwerp of de focus (review dec 2026, L1). Precies
    één: die. Meer: een keuzekaart, zoals bij een begrip (`kaart_beurt.keuzekaart`). Geen: de focus blijft en Lex zegt
    welke regel hij neemt; zonder focus vraagt hij het."""
    from ..kaart_beurt import keuzekaart
    from ..regel_beurt import welke_regel

    term = invoer.regelterm
    try:
        keuze = await welke_regel(ctx, invoer.werkgebied_id, term, invoer.regel_id)
    except WetsanalyseApiFout as f:
        if f.status == 404:
            return geweigerd(invoer.taak, "Dit werkgebied bestaat niet (meer).")
        raise
    if keuze.regel_id:
        return invoer.model_copy(update={"regel_id": keuze.regel_id}), ""
    if keuze.opties:
        kaart = keuzekaart(f"regels/{Taak.UITWERKEN.value}", invoer.werkgebied_id, term, keuze.opties, soort="regel",
                           ander=invoer.actie if invoer.taak is Taak.UITWERKEN else "voorbeelden")
        return Uitkomst(taak=invoer.taak, status="geweigerd", reden=kaart["vraag"], vraagkaart=kaart)
    if not invoer.regel_id:
        return geweigerd(invoer.taak, f"Ik vond geen regel “{term}” in dit werkgebied. Kies *Vraag Lex* bij de regel, "
                                      "of noem hem zoals hij op de tab Regels heet.")
    return invoer, (f"Ik vond geen regel “{term}” in dit werkgebied; ik neem de regel waar we het over hadden, "
                    f"*{keuze.focus_naam}*.")


def _met_voorzin(u: Uitkomst, voorzin: str) -> Uitkomst:
    if voorzin:
        if u.tekst:
            u.tekst = f"{voorzin}\n\n{u.tekst}"
        else:
            u.reden = f"{voorzin} {u.reden}".strip()
    return u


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
    # Het waardebereik gaat mee (ADR-021 bijlage A): daaruit volgt de soort van een voorgestelde regel.
    # De klasse en de alternatieve termen: daaraan herkent de kern een operatorbegrip (geen waardebereik, geen invoer).
    begrippen = [{"id": x["id"], "naam": (x.get("inhoud") or {}).get("naam", ""), "status": x.get("status", ""),
                  "waardebereik": (x.get("inhoud") or {}).get("waardebereik") or None,
                  "klasse": x.get("klasse") or (x.get("inhoud") or {}).get("klasse") or "",
                  "alternatieve_termen": list((x.get("inhoud") or {}).get("alternatieve_termen") or [])}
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


# --- voorstellen ----------------------------------------------------------------------------------------------------

async def voorstellen(d: kern.Dossier, ctx: Context) -> Uitkomst:
    """Van onder naar boven een voorstelkaartje per uitvoer zonder regel (ADR-021 §7): de uitvoer, de soort, de
    markeringen en het concept in contract v2 (`kern.voorstel`), met de bepaling, het citaat en de grondslag uit code.
    Lex schrijft geen regel; ontbreekt een begrip, dan staat dat op het kaartje en in het gesprek.

    Een concept zonder begrip of bewerking in zijn gevallen (`kern.heeft_inhoud`) wordt geen kaartje: de slotzin noemt
    die bepalingen. Voor de kaartjes zonder uitvoerbegrip vraagt één modelstap per run een naam (`regel_uitvoernaam`),
    alleen als de beurt een model heeft; de code toetst elke naam."""
    groepen = kern.per_uitvoer(kern.inventaris(d))
    te_leggen: list[tuple[str, dict[str, Any], list[kern.Drager]]] = []
    al: list[str] = []
    zonder: list[str] = []
    for sleutel, dragers in groepen.items():
        if len(te_leggen) >= MAX_VOORSTELLEN:
            break
        if kern.regel_bij(d, dragers) or d.stand(sleutel) == "beoordeeld":
            al.append(dragers[0].uitvoer_naam)
            continue
        v = kern.voorstel(d, dragers)
        if not kern.heeft_inhoud(v):
            zonder.append(v["bron"]["label"])
            continue
        te_leggen.append((sleutel, v, dragers))
    namen, meting = await _uitvoernamen(d, ctx, [v for _, v, _ in te_leggen])
    gelegd: list[dict[str, Any]] = []
    for n, (sleutel, v, dragers) in enumerate(te_leggen, start=1):
        if n in namen:
            v = kern.voorstel(d, dragers, uitvoer_vraag=namen[n])
        ctx.melding(f"stelt de regel voor “{v['uitvoer']}” voor")
        try:
            kaart = await ctx.api.leg_regelvoorstel_vast(d.werkgebied_id, {**v, "run_id": ctx.run_id[:64]})
        except WetsanalyseApiFout as f:
            if f.status == 409:                    # intussen een regel met die uitvoer: niets dubbel
                al.append(v["uitvoer"])
                continue
            if f.status == 422:
                gelegd.append({**v, "id": "", "geweigerd": f.reden or "ongeldig"})
                continue
            raise
        await _stap(ctx, d, sleutel, "starten", v["uitvoer"])
        gelegd.append({**v, "id": kaart.get("id", "")})
    tekst = _voorstellen_tekst(gelegd, al, len(groepen), zonder)
    return Uitkomst(taak=Taak.VOORSTELLEN, artefact=_artefact(d), tekst=tekst,
                    voorstellen=[v["id"] for v in gelegd if v["id"]],
                    meting={"voorgesteld": sum(1 for v in gelegd if v["id"]),
                            "kan_maken": sum(1 for v in gelegd if v["id"] and v["uitvoer_begrip_id"]),
                            "ontbreekt": sum(1 for v in gelegd if v["ontbreekt"]), "al": len(al),
                            "zonder_kaartje": len(zonder), **meting})


async def _uitvoernamen(d: kern.Dossier, ctx: Context, voorstellen_: list[dict[str, Any]]
                        ) -> tuple[dict[int, dict[str, Any]], dict[str, Any]]:
    """De namen voor de uitvoer van de kaartjes zonder uitvoerbegrip, per volgnummer (1-based) in `voorstellen_`: één
    modelstap voor allemaal (`regel_uitvoernaam.vraag`). Zonder model van de beurt, of zonder zulke kaartjes, geen
    aanroep; de tokens tellen mee op de beurt via de meter van `ctx.llm`."""
    from .. import regel_uitvoernaam

    kaartjes = [{"nummer": n, "label": v["bron"]["label"], "citaat": v["bron"]["citaat"], "soort": v["soort"],
                 "invoer": [i["naam"] for i in v["invoer"] if i.get("naam")]}
                for n, v in enumerate(voorstellen_, start=1) if not v["uitvoer_begrip_id"]]
    if not kaartjes or ctx.llm is None or ctx.settings is None:
        return {}, {"model": False}
    bestaand = {kern.naamsleutel(b.get("naam", "")) for b in d.begrippen if b.get("naam")}
    meting: dict[str, Any] = {"llm_calls": 0}
    ctx.melding(f"zoekt een naam voor de uitvoer van {len(kaartjes)} "
                f"{'voorstel' if len(kaartjes) == 1 else 'voorstellen'}")
    namen = await asyncio.to_thread(regel_uitvoernaam.vraag, ctx.llm, ctx.settings.llm_model, kaartjes, bestaand,
                                    meting)
    return namen, {"model": True, "uitvoernamen": len(namen), "llm_calls": meting["llm_calls"],
                   "promptversie": regel_uitvoernaam.promptversie()}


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


def _voorstellen_tekst(gelegd: list[dict[str, Any]], al: list[str], totaal: int, zonder: list[str]) -> str:
    if not totaal:
        return "Ik vond geen formulering waarop een regel rust. Annoteer eerst de bepalingen."
    regels: list[str] = []
    kaartjes = [v for v in gelegd if v["id"]]
    geweigerd = [v for v in gelegd if not v["id"]]
    if kaartjes:
        regels += [f"Ik legde {len(kaartjes)} {'voorstel' if len(kaartjes) == 1 else 'voorstellen'} op de tab Regels:", ""]
        regels += [_kaartregel(v) for v in kaartjes[:MAX_REGELS_TEKST]]
        regels += ["", "Kies *Regel maken* op een kaartje om de regel te maken, of *Niet nu*."]
        if any(v["ontbreekt"] or not v["uitvoer_begrip_id"] for v in kaartjes):
            regels.append("Een regel noemt alleen bestaande begrippen: maak wat nog nodig is eerst op Begrippen.")
    if geweigerd:
        regels += ["", "Deze voorstellen kon ik niet neerleggen:", ""]
        regels += [f"- {v['uitvoer']}: de api nam het voorstel niet aan ({v['geweigerd']})"
                   for v in geweigerd[:MAX_REGELS_TEKST]]
    if al and not gelegd:
        regels.append(f"Elke uitvoer heeft al een regel ({len(al)}).")
    rest = totaal - len(gelegd) - len(al) - len(zonder)
    if rest > 0:
        regels += ["", f"Er staan nog {rest} uitvoeren open; vraag het opnieuw voor de volgende."]
    if zonder:
        namen = list(dict.fromkeys(zonder))
        regels += ["", f"Bij {_opsomming(namen[:MAX_REGELS_TEKST])} stelde ik geen regel voor: de markeringen noemen daar "
                   f"geen begrip of bewerking. Markeer eerst de begrippen in die tekst."]
    return "\n".join(regels).strip()


def _kaartregel(v: dict[str, Any]) -> str:
    """Eén kaartje in het gesprek: de uitvoer, de soort en de bepaling, en wat eerst moet."""
    bron = (v.get("bron") or {}).get("label") or ""
    regel = f"- **{v['uitvoer']}** ({v['soort']}" + (f", {bron})" if bron and bron != v["uitvoer"] else ")")
    if not v["uitvoer_begrip_id"]:
        vraag = v.get("uitvoer_vraag") or {}
        regel += (f"; maak eerst het begrip “{vraag['naam']}”" if vraag.get("naam")
                  else "; maak eerst een begrip voor wat deze regel bepaalt")
    if v["ontbreekt"]:
        regel += f"; nog nodig: {', '.join(v['ontbreekt'][:6])}"
    return regel


def _opsomming(delen: list[str]) -> str:
    return delen[0] if len(delen) == 1 else ", ".join(delen[:-1]) + " en " + delen[-1]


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
