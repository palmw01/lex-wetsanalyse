"""Lex werkt een regel uit (ADR-021 bijlage B): één actie op één regel, als voorstel per blok.

`regel_stroom` (via `agents/regels.py`, taak `uitwerken`): haal de run met invoer bij de api
(`GET …/regels/{r}/kaart-runs/{run}?invoer=true`), meld `…/loopt`, reken, en zet de voorstellen terug
(`PUT …/uitkomst`); de api toetst ze opnieuw. Het patroon van `begrip_kaart.kaart_stroom`.

- **regel, uitleg, toelichting en voorbeelden** gebruiken het model (`regel_kaartacties.py`), op `LLM_MODEL` of de
  modelkeuze `stap:regel_kaart`: een oordeel over wetgeving. De herkomst en de boeking noemen het model dat draaide. Vooraf de budgetpoort; het verbruik wordt geboekt op `regelkaart-<run>`, ook als de actie
  faalt.
- **interpretatie** loopt niet hier maar langs de leesronde (`leesronde.plan_regel`, `leesronde.leg_vast`): subagents
  lezen de wetsgeschiedenis en de rechtspraak, na de bevestiging van de jurist, net als bij een begrip.
- **Elk faalpad is zichtbaar**: run niet op te halen, model faalt, de api weigert de voorstellen, budget op, gestopt →
  `error` (of stil `done` bij stoppen) en `…/mislukt` bij de api.
- **Lege uitkomst is een antwoord**: de api bewaart de `melding` bij de run, en de werkplek toont die.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from . import modelkeuze
from . import regel_kaartacties as rka
from .config import Settings
from .llm_stap import Rol
from .wetsanalyse_api import WetsanalyseApi, WetsanalyseApiFout

logger = logging.getLogger("graph_qa.regel_kaart")

MODEL_ACTIES = frozenset(rka.MODEL_ACTIES)
NAAM = {"regel": "Gevallen voorstellen", "uitleg": "Uitleg in B1", "toelichting": "Toelichting",
        "interpretatie": "Interpretatie zoeken", "voorbeelden": "Voorbeelden"}


def _status(bericht: str) -> dict[str, Any]:
    return {"type": "status", "message": f"Lex · {bericht}"}


def _anthropic(settings: Settings) -> Any:
    from .adapters.anthropic_llm import AnthropicLLM
    return AnthropicLLM(settings)


async def _budget_op(settings: Settings, user_id: str,
                     budget_toegestaan: Callable[[], Awaitable[bool]] | None) -> bool:
    """Is het tokenbudget op? Zonder eigen poort die van de api, als graph-qa zelf vastlegt."""
    from .verbruik import budget_poort

    if budget_toegestaan is None and settings.legt_zelf_vast and user_id:
        budget_toegestaan = budget_poort(settings, user_id)
    return budget_toegestaan is not None and not await budget_toegestaan()


def _verbruik(llm: Any, meting: dict[str, Any]) -> dict[str, int]:
    """Wat deze kaartrun verbruikte: de meter van zijn llm, anders alleen het aantal aanroepen. De run boekt het zelf
    (`regelkaart-<run>`); de regelbeurt die hem startte, telt het in haar meting mee als `elders` (meting 18 dec 2026)."""
    meter = getattr(llm, "meter", None)
    uit = dict(meter.als_dict()) if meter is not None and hasattr(meter, "als_dict") else {}
    uit.setdefault("calls", int(meting.get("llm_calls") or 0))
    return {k: int(v or 0) for k, v in uit.items() if isinstance(v, (int, float))}


def _slot(uitkomst: rka.Uitkomst, api_run_id: str, opgeslagen: dict[str, Any],
          namen: dict[str, str] | None = None, verbruik: dict[str, int] | None = None) -> list[dict[str, Any]]:
    """De events na het opslaan. De api kan een voorstel laten vallen (met een regel in de `melding` van de run): het aantal
    en de melding komen dan uit haar antwoord (`{voorstellen, runs}`, alle voorstellen van de regel), niet uit wat Lex
    aanbood. Alleen de voorstellen van deze run tellen. Een begrip in de melding heet bij zijn naam (`namen`), nooit bij
    zijn uuid (beoordeling 18 dec 2026)."""
    alle = opgeslagen.get("voorstellen")
    aantal = sum(1 for v in alle if isinstance(v, dict) and v.get("run_id") == api_run_id) if isinstance(alle, list) \
        else len(uitkomst.voorstellen)
    runs = opgeslagen.get("runs") if isinstance(opgeslagen.get("runs"), dict) else {}
    van_run = next((str(r.get("melding") or "") for r in runs.values() if isinstance(r, dict)
                    and r.get("id") == api_run_id), "")
    melding = rka.met_namen(van_run or uitkomst.melding or "", namen or {})
    regel = _status(f"{aantal} {'voorstel' if aantal == 1 else 'voorstellen'} bij de regel" if aantal
                    else (melding or "Geen voorstel"))
    return [regel, {"type": "opgeslagen", "kaart_run": api_run_id, "voorstellen": aantal, "aangeboden":
                    len(uitkomst.voorstellen), "melding": melding, **({"verbruik": verbruik} if verbruik else {})},
            {"type": "done"}]


async def regel_stroom(werkgebied_id: str, regel_id: str, api_run_id: str, run: Any, *, settings: Settings,
                       user_id: str, maak_llm: Callable[[Any], Any] | None = None,
                       budget_toegestaan: Callable[[], Awaitable[bool]] | None = None,
                       api: WetsanalyseApi | None = None) -> AsyncIterator[dict[str, Any]]:
    """`maak_llm`, `budget_toegestaan` en `api` zijn er voor tests."""
    from .verbruik import boek

    eigen_api = api is None
    api = api or WetsanalyseApi(settings, user_id)
    boeking = f"regelkaart-{api_run_id}"

    async def mislukt(reden: str) -> None:
        try:
            await api.meld_regelkaart_mislukt(werkgebied_id, regel_id, api_run_id, reden)
        except Exception:
            logger.warning("mislukte regelkaartrun niet gemeld", exc_info=True)

    def gestopt() -> bool:
        return run is not None and bool(getattr(run, "stop_gevraagd", False))

    try:
        try:
            data = await api.haal_regelkaart_run(werkgebied_id, regel_id, api_run_id)
            await api.meld_regelkaart_loopt(werkgebied_id, regel_id, api_run_id)
        except WetsanalyseApiFout as fout:
            await mislukt(f"Run niet op te halen ({fout.status}).")
            yield {"type": "error", "message": "De api gaf de run niet vrij; probeer het opnieuw.", "soort": "api",
                   "status": fout.status}
            return
        actie = str(data.get("actie") or (data.get("invoer") or {}).get("actie") or "")
        if actie not in MODEL_ACTIES:
            await mislukt(f"De actie {actie or '?'} draait niet als regelkaartrun.")
            yield {"type": "error", "message": "Deze actie op een regel loopt langs een andere weg.", "soort": "actie"}
            return
        inv = rka.uit_data(data)
        yield _status(f"{NAAM.get(actie, actie)} voor “{inv.regel.get('naam') or 'de regel'}”")
        if gestopt():
            await mislukt("Gestopt op verzoek.")
            yield {"type": "done"}
            return
        if await _budget_op(settings, user_id, budget_toegestaan):
            await mislukt("Het tokenbudget is op.")
            yield {"type": "error", "message": "Je tokenbudget voor deze periode is op.", "soort": "budget"}
            return
        # Het verzoek vraagt het env-model; `llm_stap` zet daar de keuze van de beheerder voor (`stap:regel_kaart`) en valt
        # terug als de straat die niet heeft. De herkomst en de boeking noemen het model dat echt draait (review dec 2026, L3).
        model = settings.llm_model
        gedraaid = modelkeuze.model_voor([f"stap:{Rol.REGEL_KAART.naam}"], model)
        llm = (maak_llm or _anthropic)(settings)
        meting: dict[str, Any] = {"llm_calls": 0}
        try:
            uitkomst = await asyncio.to_thread(rka.reken, actie, llm, model, inv, meting)
        except Exception as fout:
            logger.exception("regelkaartrun mislukt", extra={"categorie": "technisch", "actie": actie})
            await boek(api, llm, gedraaid, "", boeking)
            await mislukt(f"{NAAM.get(actie, actie)} faalde: {type(fout).__name__}")
            yield {"type": "error", "message": "Het model gaf geen antwoord; probeer het opnieuw.", "soort": "model",
                   "verbruik": _verbruik(llm, meting)}
            return
        tokens = await boek(api, llm, gedraaid, "", boeking)
        if gestopt():
            await mislukt("Gestopt op verzoek.")
            yield {"type": "done"}
            return
        try:
            opgeslagen = await api.zet_regelkaart_uitkomst(werkgebied_id, regel_id, api_run_id, {
                "invoer_id": data.get("invoer_id") or "", "voorstellen": uitkomst.voorstellen,
                "melding": uitkomst.melding, "model": gedraaid, "promptversie": rka.promptversie(actie),
                "tokens": tokens, "meting": meting})
        except WetsanalyseApiFout as fout:
            await mislukt(f"Opslaan geweigerd ({fout.status}): {fout.reden}")
            yield {"type": "error", "message": "Lex had een voorstel, maar de api weigerde het op te slaan.",
                   "soort": "api", "status": fout.status}
            return
        for ev in _slot(uitkomst, api_run_id, opgeslagen or {}, inv.namen, _verbruik(llm, meting)):
            yield ev
    finally:
        if eigen_api:
            await api.aclose()
