"""*Werk dit diagram uit* (plan methode-gaten fase 4d, G11, `agent/diagram_uitwerken.py`), zonder model.

Leest bij de api de markeringen van de bepaling, de herleiding van het werkgebied en de regels, bouwt per formulering de
stand en de volgende stap, en gaat dan meteen naar `finalize`, net als de keuzekaart: er is geen modeltekst om te
toetsen. Het overzicht gaat als `tool_use`/`tool_result`-paar de historie in, zodat een vervolgvraag de stand kent.
Lukt het lezen niet, dan zegt een vaste zin dat.
"""
from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from langgraph.config import get_stream_writer

from .. import diagram_uitwerken as du
from ..resultaat import fout
from ..state import State
from ..tool_execution import execute_tool

logger = logging.getLogger(__name__)

TOOL = "diagram_uitwerken"


def bepaling_van(state: State) -> tuple[str, str]:
    """De bepaling waar het over gaat: het onderwerp van *Vraag Lex*, anders de bepaling van het gesprek (de focus)."""
    o = state.get("onderwerp") or {}
    if o.get("soort") == "bepaling" and o.get("bron_iri"):
        return str(o["bron_iri"]), str(o.get("label") or "")
    f = state.get("focus") or {}
    return str(f.get("bron_iri") or ""), str(f.get("label") or "")


def bouw_diagram_node(b, state: State) -> dict[str, Any]:
    from ..agents.uitvoering import draai
    from .context import met_api

    writer = get_stream_writer()
    wid = state.get("werkgebied_id", "") or ""
    bron_iri, label = bepaling_van(state)
    gebouwd: dict[str, Any] = {}

    def bouw() -> str:
        async def lees(_stuur) -> tuple[dict[str, Any], ...]:
            async with met_api(b, state.get("user_id", "")) as api:
                return (await api.haal_weergave(bron_iri, "lijst"), await api.haal_herleiding(wid),
                        await api.lijst_regels(wid), await api.haal_weergave(bron_iri, "skelet"),
                        await api.lijst_begrippen(wid))

        weergave, herleiding, regels, skelet, begrippen = draai(lees, loop=b.loop, schrijf=lambda _e: None)
        # Welke markering een regel draagt, telt de regels-agent: dezelfde inventaris, anders blijft *Stel regels voor*
        # de volgende stap terwijl de agent niets vindt.
        kaart = du.bouw(weergave, herleiding, regels, bron_iri=bron_iri, label=label, skelet=skelet,
                        begrippen=begrippen)
        gebouwd["kaart"] = kaart
        return du.voor_model(kaart)

    call_id = uuid4().hex
    try:
        raw = execute_tool(b, state, writer, {"id": call_id, "name": TOOL, "input": {}}, operation=bouw)
    except Exception:  # noqa: BLE001 – een storing wordt een vaste zin, geen kapotte beurt
        logger.warning("diagram niet uitgewerkt", extra={"werkgebied_id": wid}, exc_info=True)
        gebouwd.clear()
        raw = ""
    if "kaart" not in gebouwd:
        tekst = "De stand van dit diagram kon ik nu niet ophalen. Probeer het straks opnieuw."
        return {"answer": tekst, "messages": [*_paar(call_id, fout("diagram_niet_gelezen", tekst)),
                                              {"role": "assistant", "content": tekst}]}
    tekst = du.samenvatting(gebouwd["kaart"])
    return {"answer": tekst, "messages": [*_paar(call_id, raw), {"role": "assistant", "content": tekst}]}


def _paar(call_id: str, raw: str) -> list[dict[str, Any]]:
    return [
        {"role": "assistant", "content": [{"type": "tool_use", "id": call_id, "name": TOOL, "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call_id, "content": raw}]},
    ]
