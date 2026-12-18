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


def regel_artefact(werkgebied_id: str, regel_id: str, naam: str, kaart_run_id: str = "", actie: str = "") -> dict[str, Any]:
    """In de vorm van `api/app/gesprek_contracts.Artefact` (soort regel)."""
    ref = {"werkgebied_id": werkgebied_id, "regel_id": regel_id,
           **({"kaart_run_id": kaart_run_id} if kaart_run_id else {}), **({"actie": actie} if actie else {})}
    return {"soort": "regel", "titel": (naam or "Regel")[:300], "ref": ref}


def samenvatting(actie: str, naam: str, aantal: int, melding: str, al_gedaan: bool) -> str:
    kop = f"{NAAM.get(actie, actie)} voor *{naam or 'de regel'}*"
    plek = PLEK.get(actie, "bij de regel")
    if al_gedaan:
        return f"{kop}: dit had ik voor deze stand van de regel al gedaan; de voorstellen staan nog open {plek}."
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
    async for ev in regel_stroom(wid, rid, run_id, ctx.run, settings=ctx.settings, user_id=ctx.user_id, api=ctx.api,
                                 maak_llm=ctx.maak_llm, budget_toegestaan=ctx.budget_toegestaan):
        if ev.get("type") == "status":
            ctx.melding(str(ev.get("message", "")).removeprefix("Lex · "))
        elif ev.get("type") == "opgeslagen":
            aantal, melding = int(ev.get("voorstellen") or 0), str(ev.get("melding") or "")
            meting = {"aangeboden": int(ev.get("aangeboden") or 0)}
        elif ev.get("type") == "error":
            return str(ev.get("message") or "De actie op de regel mislukte."), aantal, melding, meting
    return None, aantal, melding, meting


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
    elif not kr.get("nieuw", True):
        ctx.melding("deze actie loopt al; ik wacht op de uitkomst")
        stand = await _wacht(ctx, wid, rid, kr)
        if stand.get("status") != "klaar":
            return Uitkomst(taak=actie, status="fout", artefact=artefact,
                            reden="De actie die al liep, is niet afgerond. Vraag het straks nog eens.")
        melding, al_gedaan = str(stand.get("melding") or ""), True
    else:
        reden, aantal, melding, meting = await _volg(ctx, wid, rid, kr["id"])
        if reden is not None:
            return Uitkomst(taak=actie, status="fout", artefact=artefact, reden=reden)
    return Uitkomst(taak=actie, tekst=samenvatting(actie, naam, aantal, melding, al_gedaan), artefact=artefact,
                    voorstellen=[kr["id"]] if aantal or al_gedaan else [],
                    meting={"voorstellen": aantal, "model": actie in MODEL_ACTIES and not al_gedaan, **meting})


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
    zinnen = [s.gesprekstekst for s in stappen if s.gesprekstekst]
    if op:
        zinnen.append("De uitleg en de voorbeelden rusten op de voorgestelde gevallen: neem je die niet of anders over, "
                      "dan vervallen ze.")
    elif len(stappen) == 1 and stappen[0].status != "fout":
        zinnen.append("Zonder gevallen schrijf ik geen uitleg of voorbeelden.")
    zinnen.append("De interpretatie uit de wetsgeschiedenis en de rechtspraak zoek ik apart, met *Zoek de interpretatie*.")
    status = "fout" if all(s.status == "fout" for s in stappen) else "ok"
    laatste = next((s.artefact for s in reversed(stappen) if s.artefact), None)
    return Uitkomst(taak=TAAK, status=status, tekst="\n\n".join(zinnen),
                    voorstellen=[v for s in stappen for v in s.voorstellen],
                    artefact=laatste or regel_artefact(wid, rid, str(regel.get("naam") or "")),
                    meting={"stappen": [{"taak": s.taak, "status": s.status, **s.meting} for s in stappen],
                            "model": any(s.meting.get("model") for s in stappen), "op_voorstel": bool(op)})


async def interpretatie(ctx: Context, wid: str, regel: dict[str, Any]) -> Uitkomst:
    """Het leesplan uit code met de bevestiging (`sa_start`), dezelfde bronroute als bij een begrip."""
    from . import leesronde
    from . import subagent as sub
    from .nodes.antwoord import MAX_TOKENS_SUBAGENT

    plan = leesronde.plan_regel(regel, wid)
    if not plan.taken:
        return geweigerd(TAAK, plan.reden)
    budgetten = {p: MAX_TOKENS_SUBAGENT for p in leesronde.LEESPROFIEL.values()}
    tekst, kaart = await sub.plan_klaar(
        {"user_id": ctx.user_id, "werkgebied_id": wid, "gesprek_id": ctx.gesprek_id},
        [(t.profiel, t.opdracht) for t in plan.taken], settings=ctx.settings, api=ctx.api, leesronde=plan.meta,
        schatting=leesronde.toelichting(plan, budgetten))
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
