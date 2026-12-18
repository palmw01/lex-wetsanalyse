"""Lex werkt een regel uit, vanuit het gesprek (ADR-021 bijlage B; de taak `uitwerken` van de regels-agent).

*Bespreek met Lex* op de regelpagina (een klik, `models.ACTIE_TAAK`) of een vraag met een regel als onderwerp komt hier
uit. Per blok één kaartrun bij de api (`POST …/regels/{r}/kaart-runs`), en `regel_kaart.regel_stroom` rekent hem, met
de budgetpoort. De voorstellen landen onder hun blok op de regelpagina; de uitkomst draagt een regelartefact.

- **Welke actie** komt uit de klik, of uit de woorden van de vraag (`actie_uit`); zonder blok in de vraag: `alles`.
- **alles**: eerst `regel` (de gevallen). Ligt er daarna een open voorstel `gevallen` van deze run, dan rusten `uitleg`
  en `voorbeelden` erop (`op_voorstel_id`): neemt de jurist het niet of anders over, dan verouderen ze. Anders rusten ze
  op de gevallen die er staan; een uitleg die er al staat vult Lex niet opnieuw.
- **interpretatie** gaat langs de leesronde, net als bij een begrip: het plan uit code (`leesronde.plan_regel`), met de
  bevestiging van de jurist (`sa_start`); na de ronde legt `leesronde.leg_vast` een kaartrun `interpretatie` vast.
- **Loopt dezelfde actie al**, dan wacht Lex op de uitkomst; een klare run met open voorstellen telt als gedaan.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from .agents import Context, Uitkomst, geweigerd
from .regel_kaart import MODEL_ACTIES, NAAM, regel_stroom
from .wetsanalyse_api import WetsanalyseApiFout

logger = logging.getLogger("graph_qa.regel_beurt")

WACHT_OP_ANDERE_RUN_S = 180.0
PEIL_S = 2.0
TAAK = "uitwerken"

#: De weigeringen van de api (`reden`) in de woorden van Lex.
WEIGERING = {
    "geen_regel": "De regel heeft nog geen gevallen met een term; een uitleg, toelichting of voorbeeld rust daarop. "
                  "Laat mij eerst de gevallen voorstellen.",
    "basis_ongeldig": "Het voorstel voor de gevallen waarop dit zou rusten, is er niet meer open.",
    "voorstel_verouderd": "De regel veranderde intussen; het voorstel waarop dit zou rusten, is verouderd.",
    "vervangen": "Deze regel is vervangen en alleen nog te lezen; werk de regel uit die hem verving.",
}
#: Waar een voorstel van een actie staat, op de regelpagina.
PLEK = {"regel": "bij de gevallen", "uitleg": "bij de uitleg", "toelichting": "bij de toelichting",
        "voorbeelden": "bij de voorbeelden", "interpretatie": "bij de interpretatiebronnen"}

_BLOKWOORDEN = (
    ("interpretatie", re.compile(r"\b(interpretatie\w*|wetsgeschiedenis|rechtspraak|jurisprudentie)\b")),
    ("toelichting", re.compile(r"\btoelichting\w*\b")),
    ("uitleg", re.compile(r"\buitleg\w*\b|\bb1\b")),
    ("voorbeelden", re.compile(r"\bvoorbeeld\w*\b")),
    ("regel", re.compile(r"\b(geval|gevallen|voorwaarde\w*|uitkomst\w*)\b")),
)


def actie_uit(vraag: str) -> str:
    """Het blok uit de woorden van de vraag; één blok, anders `alles`. "Werk deze regel uit" is `alles`."""
    q = (vraag or "").casefold()
    gevonden = [a for a, patroon in _BLOKWOORDEN if patroon.search(q)]
    return gevonden[0] if len(gevonden) == 1 else "alles"


# --- welke regel (review dec 2026, L1) -------------------------------------------------------------------------------

#: "de regel betalingstermijn", "de regel voor de invorderingsrente", "de regel “bepalen …”": wat na "de regel" staat.
#: "deze regel" en "de regel uit" noemen geen regel.
_DE_REGEL = re.compile(r"\b(?:de|het)\s+regel\s+(?:voor|van|over|bij)?\s*(?:de\s+|het\s+)?(?P<t>(?!(?:uit|verder|af)\b)"
                       r"[^?!.,;:]+)")
#: Een regelbegrip in de vraag: "bepalen [van] …" (de vorm uit de skill, `regels_kern.regelbegrip_kern`).
_BEPALEN = re.compile(r"\b(?P<t>bepalen\s+[^?!.,;:]+)")
_AANHALING = re.compile(r"[\"“”'‘’](?P<t>[^\"“”'‘’]{2,120})[\"“”'‘’]")
#: De handeling achter de naam ("… verder uit", "… in B1") hoort niet bij de regel.
_STAART = re.compile(r"(?:\s+(?:uit|verder|af|nog|eens|volledig|helemaal|opnieuw))+$")
MAX_TERMWOORDEN = 6


def regelterm_uit(vraag: str) -> str:
    """De regel die de getypte vraag noemt, als term: tussen aanhalingstekens na "regel", na "de regel", of een
    regelbegrip ("bepalen …"). Leeg als de vraag geen regel noemt; dan geldt het onderwerp of de focus. Zoals
    `kaart_beurt.termen_uit` bij een begrip: code leest de naam, nooit het model."""
    q = (vraag or "").strip()
    lager = q.casefold()
    m = None
    if re.search(r"\bregel\b", lager):
        m = _AANHALING.search(q)
    m = m or _DE_REGEL.search(lager) or _BEPALEN.search(lager)
    if m is None:
        return ""
    t = _STAART.sub("", " ".join(m.group("t").casefold().split()))
    return " ".join(t.split()[:MAX_TERMWOORDEN])


@dataclass
class Regelkeuze:
    """Wat een genoemde regel opleverde: één regel, meer kandidaten (de jurist kiest), of niets."""
    regel_id: str = ""
    opties: list[dict[str, Any]] = field(default_factory=list)
    # De naam van de regel in de focus, voor de zin als de vraag een regel noemt die er niet is.
    focus_naam: str = ""


def _als_rijen(regels: list[dict[str, Any]], wid: str) -> list[dict[str, Any]]:
    """De regels in de vorm van een begriprij, zodat `kaart_beurt.exacte`/`naaste` ze vergelijken: de naam (het
    regelbegrip), met de uitvoer en wat het regelbegrip bepaalt als andere termen. Een vervangen regel telt niet: zijn
    opvolger heeft dezelfde naam."""
    from .regels_kern import regelbegrip_kern
    return [{"id": str(r["id"]), "naam": str(r.get("naam") or r.get("uitvoer") or r["id"]), "status": r.get("status", ""),
             "werkgebied_id": wid, "definitie": f"leidt {r.get('uitvoer') or '?'} af ({r.get('status', '')})",
             "alternatieve_termen": [x for x in (str(r.get("uitvoer") or ""), regelbegrip_kern(str(r.get("naam") or "")))
                                     if x]}
            for r in regels if r.get("id") and r.get("status") != "vervangen"]


async def welke_regel(ctx: Context, wid: str, term: str, focus_id: str = "") -> Regelkeuze:
    """De regel bij de term, in het werkgebied van het gesprek. Dezelfde ladder als bij een begrip (`kaart_beurt`): een
    exacte naam, uitvoer of regelbegrip wint; anders de regels die de woorden van de term dragen. Meer kandidaten: de
    vraag noemt er precies één voluit (`in_de_vraag`), of de regel in de focus is erbij; anders kiest de jurist."""
    from .kaart_beurt import exacte, in_de_vraag, naaste

    regels = await ctx.api.lijst_regels(wid)
    focus_naam = next((str(r.get("naam") or r["id"]) for r in regels if focus_id and r.get("id") == focus_id), focus_id)
    rijen = _als_rijen(regels, wid)
    gevonden = exacte(term, rijen) or naaste(term, rijen)
    if len(gevonden) > 1:
        genoemd = in_de_vraag(gevonden, str(ctx.extra.get("vraag") or ""))
        if genoemd is None and focus_id:
            genoemd = next((r for r in gevonden if r["id"] == focus_id), None)
        gevonden = [genoemd] if genoemd is not None else gevonden
    if len(gevonden) == 1:
        return Regelkeuze(regel_id=gevonden[0]["id"], focus_naam=focus_naam)
    return Regelkeuze(opties=gevonden, focus_naam=focus_naam)


def regel_artefact(werkgebied_id: str, regel_id: str, naam: str, kaart_run_id: str = "", actie: str = "") -> dict[str, Any]:
    """In de vorm van `api/app/gesprek_contracts.Artefact` (soort regel)."""
    ref = {"werkgebied_id": werkgebied_id, "regel_id": regel_id,
           **({"kaart_run_id": kaart_run_id} if kaart_run_id else {}), **({"actie": actie} if actie else {})}
    return {"soort": "regel", "titel": (naam or "Regel")[:300], "ref": ref}


def samenvatting(actie: str, naam: str, aantal: int, melding: str, al_gedaan: bool,
                 namen: dict[str, str] | None = None) -> str:
    """`al_gedaan`: de run liep al of was klaar (een andere klik); `aantal` zijn dan de open voorstellen van die run. Een
    begrip in de melding heet bij zijn naam (`namen`), nooit bij zijn id (beoordeling 18 dec 2026)."""
    from .regel_kaartacties import met_namen

    melding = met_namen(melding, namen or {})
    kop = f"{NAAM.get(actie, actie)} voor *{naam or 'de regel'}*"
    plek = PLEK.get(actie, "bij de regel")
    if al_gedaan and aantal:
        woord = "voorstel staat" if aantal == 1 else "voorstellen staan"
        return (f"{kop}: dit liep al voor deze stand van de regel; {aantal} {woord} nog open {plek} op de regelpagina."
                + (f" {melding}" if melding else ""))
    if aantal:
        woord = "voorstel staat" if aantal == 1 else "voorstellen staan"
        return (f"{kop}: {aantal} {woord} {plek} op de regelpagina. Neem over, pas aan of wijs af."
                + (f" {melding}" if melding else ""))
    return f"{kop}: geen voorstel. {melding}".strip()


async def _wacht(ctx: Context, wid: str, rid: str, kr: dict[str, Any]) -> dict[str, Any]:
    """Dezelfde actie loopt al (een andere klik): peil de api tot die klaar of mislukt is, of de wachttijd op is."""
    wacht, stand = 0.0, kr
    while stand.get("status") not in ("klaar", "mislukt") and wacht < WACHT_OP_ANDERE_RUN_S:  # NOSONAR: peilt de api (ander proces)
        if ctx.gestopt():
            break
        await asyncio.sleep(PEIL_S)
        wacht += PEIL_S
        stand = await ctx.api.haal_regelkaart_stand(wid, rid, kr["id"])
    return stand


async def _volg(ctx: Context, wid: str, rid: str, run_id: str) -> tuple[str | None, int, str, dict[str, Any]]:
    """Draai de run en volg zijn events: de foutreden (of `None`), het aantal voorstellen, de melding en de meting."""
    aantal, melding, meting = 0, "", {}
    meter = getattr(getattr(ctx, "llm", None), "meter", None)
    async for ev in regel_stroom(wid, rid, run_id, ctx.run, settings=ctx.settings, user_id=ctx.user_id, api=ctx.api,
                                 maak_llm=ctx.maak_llm, budget_toegestaan=ctx.budget_toegestaan):
        if isinstance(ev.get("verbruik"), dict) and hasattr(meter, "tel_elders"):
            # De kaartrun boekt zelf; de meting van deze beurt telt hem mee, apart (`elders`, meting 18 dec 2026).
            meter.tel_elders(ev["verbruik"])
        if ev.get("type") == "status":
            ctx.melding(str(ev.get("message", "")).removeprefix("Lex · "))
        elif ev.get("type") == "opgeslagen":
            aantal, melding = int(ev.get("voorstellen") or 0), str(ev.get("melding") or "")
            meting = {"aangeboden": int(ev.get("aangeboden") or 0)}
        elif ev.get("type") == "error":
            return str(ev.get("message") or "De actie op de regel mislukte."), aantal, melding, meting
    return None, aantal, melding, meting


async def _van_run(ctx: Context, wid: str, rid: str, run_id: str) -> int:
    """Hoeveel open voorstellen deze run opleverde, zoals de api ze nu kent (review dec 2026, L4): na het wachten op een
    run die al liep, of bij een klare run die de api teruggaf. Niet te lezen: 0, dan zegt Lex niets wat er niet is."""
    try:
        alle = (await ctx.api.haal_regelkaart_voorstellen(wid, rid)).get("voorstellen") or []
    except WetsanalyseApiFout:
        return 0
    return sum(1 for v in alle if v.get("run_id") == run_id and v.get("status", "open") == "open")


async def actie_kern(ctx: Context, wid: str, regel: dict[str, Any], actie: str, op_voorstel: str = "") -> Uitkomst:
    """Eén blok op één regel: de kaartrun starten (of de lopende afwachten) en rekenen."""
    rid, naam = str(regel.get("id") or ""), str(regel.get("naam") or "")
    try:
        kr = await ctx.api.start_regelkaart_run(wid, rid, actie, op_voorstel or None)
    except WetsanalyseApiFout as f:
        if f.status not in (404, 409, 422):
            raise
        return geweigerd(actie, WEIGERING.get(f.reden) or (f.reden if f.status == 404 and f.reden else
                                                           "De api weigerde deze actie op deze regel."))
    artefact = regel_artefact(wid, rid, naam, kr["id"], actie)
    aantal, melding, al_gedaan, meting = 0, "", False, {}
    if kr.get("status") == "klaar":
        al_gedaan = True
        aantal, melding = await _van_run(ctx, wid, rid, kr["id"]), str(kr.get("melding") or "")
    elif not kr.get("nieuw", True):
        ctx.melding("deze actie loopt al; ik wacht op de uitkomst")
        stand = await _wacht(ctx, wid, rid, kr)
        if stand.get("status") != "klaar":
            return Uitkomst(taak=actie, status="fout", artefact=artefact,
                            reden="De actie die al liep, is niet afgerond. Vraag het straks nog eens.")
        # Een andere klik startte deze run: wat hij opleverde, telt Lex nu na; hij zegt niet "staan nog open" als er
        # niets open staat, en geeft de melding van de run door.
        aantal, melding = await _van_run(ctx, wid, rid, kr["id"]), str(stand.get("melding") or "")
    else:
        reden, aantal, melding, meting = await _volg(ctx, wid, rid, kr["id"])
        if reden is not None:
            return Uitkomst(taak=actie, status="fout", artefact=artefact, reden=reden)
    namen = {str(i): str((b or {}).get("naam") or "") for i, b in (regel.get("begrippen") or {}).items()}
    return Uitkomst(taak=actie, tekst=samenvatting(actie, naam, aantal, melding, al_gedaan, namen), artefact=artefact,
                    voorstellen=[kr["id"]] if aantal else [],
                    meting={"voorstellen": aantal, "model": actie in MODEL_ACTIES and not al_gedaan,
                            **({"gewacht": True} if al_gedaan else {}), **meting})


async def _open_gevallen(ctx: Context, wid: str, rid: str, runs: list[str]) -> str:
    """Het id van het open, niet verouderde voorstel `gevallen`, bij voorkeur uit een run van deze beurt; anders ""."""
    try:
        alle = (await ctx.api.haal_regelkaart_voorstellen(wid, rid)).get("voorstellen") or []
    except WetsanalyseApiFout:
        return ""
    open_ = [v for v in alle if v.get("blok") == "gevallen" and v.get("status") == "open" and not v.get("verouderd")]
    eigen = [v for v in open_ if v.get("run_id") in runs]
    kandidaten = eigen or open_
    return str(kandidaten[0]["id"]) if kandidaten else ""


def _heeft_gevallen(regel: dict[str, Any]) -> bool:
    from .regel_kaartacties import termen_van_geval
    return any(termen_van_geval(g) for g in (regel.get("inhoud") or {}).get("gevallen") or [])


GESTOPT = ("De beurt is gestopt; wat al voorgesteld is, staat op de regelpagina. Vraag het opnieuw om verder te "
           "gaan.")


#: Waarom *alles* de toelichting niet meeneemt (ADR-021 bijlage B: *alles* is de regel, dan op dat voorstel de uitleg en
#: de voorbeelden). De toelichting zegt waar de regel ophoudt en welke keuzes erin zitten: dat is een oordeel over de
#: regel die de jurist overnam, geen afgeleide van een voorstel dat nog open staat (meting 18 dec 2026).
TOELICHTING_APART = ("De toelichting (waar de regel ophoudt en welke keuzes erin zitten) schrijf ik apart, met "
                     "*Toelichting*, als de gevallen staan.")


def _slotzinnen(stappen: list[Uitkomst], op: str, gestopt: bool) -> list[str]:
    """Wat Lex na *alles* zegt. Gestopt (review dec 2026, L5): dat zegt hij, met alleen de stappen die al voorstellen
    opleverden; niet "geen voorstel" of "zonder gevallen" voor een run die het stoppen afbrak."""
    if gestopt:
        return [*(s.gesprekstekst for s in stappen if s.meting.get("voorstellen") and s.gesprekstekst), GESTOPT]
    zinnen = [s.gesprekstekst for s in stappen if s.gesprekstekst]
    if op:
        zinnen.append("De uitleg en de voorbeelden rusten op de voorgestelde gevallen: neem je die niet of anders over, "
                      "dan vervallen ze.")
    elif len(stappen) == 1 and stappen[0].status != "fout":
        zinnen.append("Zonder gevallen schrijf ik geen uitleg of voorbeelden.")
    zinnen.append(TOELICHTING_APART)
    zinnen.append("De interpretatie uit de wetsgeschiedenis en de rechtspraak zoek ik apart, met *Zoek de interpretatie*.")
    return zinnen


async def alles(ctx: Context, wid: str, regel: dict[str, Any]) -> Uitkomst:
    """Eerst de gevallen; dan, op het voorstel of op wat er staat, de uitleg (als die er nog niet is) en voorbeelden."""
    rid = str(regel.get("id") or "")
    stappen = [await actie_kern(ctx, wid, regel, "regel")]
    op = "" if ctx.gestopt() else await _open_gevallen(ctx, wid, rid, stappen[0].voorstellen)
    if (op or _heeft_gevallen(regel)) and not ctx.gestopt():
        if op or not ((regel.get("inhoud") or {}).get("uitleg") or "").strip():
            stappen.append(await actie_kern(ctx, wid, regel, "uitleg", op))
        if not ctx.gestopt():
            stappen.append(await actie_kern(ctx, wid, regel, "voorbeelden", op))
    zinnen = _slotzinnen(stappen, op, ctx.gestopt())
    status = "fout" if all(s.status == "fout" for s in stappen) else "ok"
    laatste = next((s.artefact for s in reversed(stappen) if s.artefact), None)
    return Uitkomst(taak=TAAK, status=status, tekst="\n\n".join(zinnen),
                    voorstellen=[v for s in stappen for v in s.voorstellen],
                    artefact=laatste or regel_artefact(wid, rid, str(regel.get("naam") or "")),
                    meting={"stappen": [{"taak": s.taak, "status": s.status, **s.meting} for s in stappen],
                            "model": any(s.meting.get("model") for s in stappen), "op_voorstel": bool(op)})


async def interpretatie(ctx: Context, wid: str, regel: dict[str, Any]) -> Uitkomst:
    """Het leesplan uit code met de bevestiging (`sa_start`), dezelfde bronroute als bij een begrip. De ene ingang voor
    een regel: de klik `regel_interpretatie`, en *Zoek de interpretatie* (`interpretatie_zoeken`) met de regel als
    onderwerp (`supervisie._leesronde`)."""
    from . import leesronde

    plan = leesronde.plan_regel(regel, wid)
    if not plan.taken:
        return geweigerd(TAAK, plan.reden)
    tekst, kaart = await leesronde.leg_voor({"user_id": ctx.user_id, "werkgebied_id": wid, "gesprek_id": ctx.gesprek_id},
                                            plan, settings=ctx.settings, api=ctx.api)
    if kaart is None:
        return Uitkomst(taak=TAAK, status="fout", reden=tekst)
    return Uitkomst(taak=TAAK, status="bevestiging", tekst=tekst, vraagkaart=kaart,
                    artefact=regel_artefact(wid, str(regel.get("id") or ""), str(regel.get("naam") or "")),
                    meting={"stappen": [{"taak": "interpretatie", "status": "bevestiging"}], "model": False})


async def uitwerken(ctx: Context, werkgebied_id: str, regel_id: str, actie: str) -> Uitkomst:
    """De taak `uitwerken`: één blok, of `alles`."""
    try:
        regel = await ctx.api.haal_regel(werkgebied_id, regel_id)
    except WetsanalyseApiFout as f:
        if f.status == 404:
            return geweigerd(TAAK, "Die regel ken ik niet (meer) in dit werkgebied.")
        raise
    regel = {**regel, "id": regel.get("id") or regel_id}
    if regel.get("status") in ("vervangen", "afgewezen"):
        return geweigerd(TAAK, f"De regel *{regel.get('naam') or regel_id}* is {regel['status']}; daar werk ik niets "
                               "meer op uit.")
    if actie == "alles":
        return await alles(ctx, werkgebied_id, regel)
    if actie == "interpretatie":
        return await interpretatie(ctx, werkgebied_id, regel)
    u = await actie_kern(ctx, werkgebied_id, regel, actie)
    return u.model_copy(update={"taak": TAAK, "meting": {"stappen": [{"taak": actie, "status": u.status, **u.meting}],
                                                          "model": bool(u.meting.get("model"))}})
