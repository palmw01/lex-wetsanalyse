"""Twee nodes die een plan van de centrale agent voorleggen, zonder model (ADR-016 §A5).

- `subagent_plan`: meer dan één subagent. De overdracht `subagent` met twee of meer opdrachten zette de opdrachten in `State.subagent_plan`; deze
  node bewaart het plan bij de api als delegatie die wacht, en eindigt met de bevestiging als vraagkaart (`sa_start`).
  Een klik start ze (`nodes/subagent_vervolg.py`).
- `regie_voorstel`: de regisseur als tool. De overdracht `regie_plan` zette de opdracht (bronnen of annoteren); deze
  node maakt het plan uit de stand bij de api, met dezelfde tekst en knop als de regie zelf (`regisseur.voorstel`).

Beide schrijven alleen tekst uit code; het model schrijft er niets overheen.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import httpx
from langgraph.config import get_stream_writer

from .. import subagent as sub
from ..agents.uitvoering import draai
from ..models import SubagentOpdracht
from ..narratie import _stap
from ..state import State
from ..wetsanalyse_api import WetsanalyseApiFout
from .context import Bouw, met_api

if TYPE_CHECKING:
    from ..regie.plan import Opdracht

logger = logging.getLogger("graph_qa.subagent")

STORING = "Het plan kon ik niet maken: de wetsanalyse-api haperde. Vraag het zo opnieuw."


def _klaar(writer, tekst: str, **extra: Any) -> dict[str, Any]:
    writer({"type": "token", "content": tekst})
    for soort, waarde in extra.items():
        writer({"type": soort, soort: waarde})
    return {"answer": tekst, "messages": [{"role": "assistant", "content": tekst}]}


def subagent_plan_node(b: Bouw, state: State) -> dict[str, Any]:
    writer = get_stream_writer()
    _stap(writer, "Lex", "legt het plan met subagents voor", route="subagent")
    opdrachten = [(o["profiel"], SubagentOpdracht(**o["opdracht"])) for o in state.get("subagent_plan") or []]

    async def maak(_stuur) -> tuple[str, dict[str, Any] | None]:
        async with met_api(b, state.get("user_id", "")) as api:
            return await sub.plan_klaar(state, opdrachten, settings=b.settings, api=api)

    tekst, kaart = draai(maak, loop=b.loop, schrijf=writer)
    return _klaar(writer, tekst, **({"vraagkaart": kaart} if kaart else {}))


def regie_voorstel_node(b: Bouw, state: State) -> dict[str, Any]:
    from ..regie.regisseur import FASEN_TEKST, REGIE_PARALLEL, plan_van, plan_volgorde, voorstel

    writer = get_stream_writer()
    # "Werk dit werkgebied uit" (agentset M04, G11): de volgende fase langs de werkvolgorde van het werkgebied.
    fasen = state.get("regie_plan") == "uitwerken"
    # `plan_van` kent buiten de werkvolgorde twee opdrachten: alles wat niet "bronnen" is, is annoteren.
    opdracht: Opdracht = "bronnen" if (state.get("regie_plan") or "bronnen") == "bronnen" else "annoteren"
    _stap(writer, "Lex", "maakt het plan voor de regie uit de stand van het werkgebied", route="regie")

    async def maak(_stuur) -> tuple[str, dict[str, Any] | None]:
        async with met_api(b, state.get("user_id", "")) as api:
            wid = state.get("werkgebied_id", "")
            plan = await plan_volgorde(api, wid) if fasen else await plan_van(api, wid, opdracht)
            return voorstel(plan, getattr(b.settings, "regie_parallel", REGIE_PARALLEL))

    try:
        tekst, bevestiging = draai(maak, loop=b.loop, schrijf=writer)
    except WetsanalyseApiFout:
        logger.warning("regie_plan: api-fout", extra={"categorie": "technisch"})
        return _klaar(writer, STORING)
    return _klaar(writer, (FASEN_TEKST if fasen and bevestiging else "") + tekst,
                  **({"bevestiging": bevestiging} if bevestiging else {}))


#: Wat de leesronde zegt zonder open punt of begrip als onderwerp, of buiten een werkgebied.
LEESRONDE_ZONDER = ("De leesronde start ik vanuit een open punt (*Onderbouw de lezingen*), een begrip of een regel (*Zoek "
                    "de interpretatie*) in een werkgebied. Kies daar *Vraag Lex*, dan maak ik het plan.")


def leesronde_plan_node(b: Bouw, state: State) -> dict[str, Any]:
    """De leesronde (G12, plan methode-gaten fase 5e): het plan uit code bij een open punt of een begrip, met dezelfde
    bevestiging als meer subagents (`sa_start`). Geen passende toets of geen dragende passage: geen plan, met de reden.
    Na de klik legt `subagent_vervolg` de uitkomst vast (`leesronde.leg_vast`); Lex kiest geen lezing."""
    from .. import leesronde
    from .antwoord import MAX_TOKENS_SUBAGENT

    writer = get_stream_writer()
    onderwerp = state.get("onderwerp") or {}
    wid = str(onderwerp.get("werkgebied_id") or state.get("werkgebied_id") or "")
    soort, oid = onderwerp.get("soort"), str(onderwerp.get("id") or "")
    if not wid or soort not in {"open_punt", "begrip", "regel"} or not oid:
        return _klaar(writer, LEESRONDE_ZONDER)
    budgetten = {p: MAX_TOKENS_SUBAGENT for p in leesronde.LEESPROFIEL.values()}

    async def maak(_stuur) -> tuple[str, dict[str, Any] | None]:
        async with met_api(b, state.get("user_id", "")) as api:
            if soort == "open_punt":
                plan = leesronde.plan_open_punt(await api.haal_open_punt(wid, oid), wid)
            elif soort == "regel":
                plan = leesronde.plan_regel(await api.haal_regel(wid, oid), wid)
            else:
                plan = leesronde.plan_begrip(await api.haal_begrip(wid, oid), wid)
            if not plan.taken:
                return plan.reden, None
            opdrachten = [(t.profiel, t.opdracht) for t in plan.taken]
            return await sub.plan_klaar({**state, "werkgebied_id": wid}, opdrachten, settings=b.settings, api=api,
                                        leesronde=plan.meta, schatting=leesronde.toelichting(plan, budgetten),
                                        plafond_plan=plan.plafond, **({"parallel": plan.parallel} if plan.parallel else {}))

    try:
        tekst, kaart = draai(maak, loop=b.loop, schrijf=writer)
    except WetsanalyseApiFout as fout:
        logger.warning("leesronde: api-fout", extra={"categorie": "technisch", "status": fout.status})
        return _klaar(writer, "Dat open punt, begrip of die regel vind ik niet (meer) in dit werkgebied." if fout.status == 404
                      else STORING)
    except httpx.HTTPError:
        # Een weggevallen verbinding of time-out (review dec 2026, GK8): een storing, geen afgebroken beurt.
        logger.warning("leesronde: api onbereikbaar", extra={"categorie": "technisch"}, exc_info=True)
        return _klaar(writer, STORING)
    return _klaar(writer, tekst, **({"vraagkaart": kaart} if kaart else {}))
