"""Leestool voor juridische scenario's (G10b, plan methode-gaten fase 2b).

Een juridisch scenario is een analyse-uitkomst van juristen in een werkgebied: het pad van één burger of bedrijf door de
juridische gebeurtenissen, met per stap de toestand ervoor en erna en de rechtsgevolgen (skill wetsanalyse,
`references/juridisch-scenario.md`). Geen wettekst. Lex leest het bij de api (`agent/regel_read.py`, dezelfde poort als
de afleidingsregels): Postgres is de waarheid, en of een verwijzing nog bestaat rekent de api. Het resultaat is afgeleide
duiding (`AFGELEIDE_TOOL_NAMEN`): nooit een bron, nooit grounding.

Alleen lezen: een scenario opstellen of accorderen doet Lex niet (het opstellen via het gesprek is fase 2d).
"""
from __future__ import annotations

import json
import re
from typing import Any

from .. import stand
from .annotatie_tools import _d, schema

SCENARIO_TOOL_NAMEN = frozenset({"get_scenario"})
TOELICHTING = ("Een juridisch scenario is een analyse-uitkomst van juristen binnen een werkgebied, geen wettekst. Noem de "
               "status (te doen, geaccordeerd, gevalideerd); bij te doen zegt `te_doen` wat er nog moet. Een rechtsbetrekking 'nog niet geanalyseerd' is vrije tekst van "
               "de jurist. Citeer de wettekst pas nadat je de bepaling met een brontool hebt opgehaald.")
#: Een kort id (S01, S2): dan zoekt de tool het scenario in de lijst van het werkgebied.
_SID = re.compile(r"^[Ss]0*(\d{1,4})$")
MAX_STAPPEN = 40

S = {"type": "string"}

SCENARIO_TOOLS = [
    schema("get_scenario", "Lees één juridisch scenario van een werkgebied: het pad van één burger of bedrijf door de "
           "gebeurtenissen, met per stap (S01.1, S01.2, …) de gebeurtenis, het moment, het rechtsfeit, de toestand "
           "ervoor en erna, de rechtsgevolgen (ontstaat, wijzigt, eindigt) en de bronnen, en of een stap buiten het "
           "werkgebied valt. Analyse-uitkomst; haal de wettekst apart op. De scenario's van het werkgebied staan in de "
           "context van het gesprek.",
           {"werkgebied_id": _d(S, "Het werkgebied van het scenario; leeg = het werkgebied van het gesprek."),
            "scenario_id": _d(S, "Het id van het scenario uit de context, of zijn korte naam (S01).")},
           ("scenario_id",)),
]


def _kort(tekst: str, n: int) -> str:
    tekst = " ".join((tekst or "").split())
    return tekst if len(tekst) <= n else tekst[: n - 1].rstrip() + "…"


def _verwijzing(v: dict[str, Any]) -> str:
    label = v.get("label") or v.get("id", "")
    return f"{v.get('soort', '')} {label}" + ("" if v.get("bestaat", True) else " (bestaat niet meer)")


def _rb(rb: dict[str, Any]) -> dict[str, Any]:
    uit: dict[str, Any] = {"tekst": _kort(rb.get("tekst", ""), 300), "stand": rb.get("stand", "")}
    if rb.get("verwijzing"):
        uit["verwijzing"] = _verwijzing(rb["verwijzing"])
    return uit


def _stap(x: dict[str, Any]) -> dict[str, Any]:
    uit: dict[str, Any] = {"nr": x.get("nr", ""), "gebeurtenis": _kort(x.get("gebeurtenis", ""), 300),
                           "soort": x.get("soort", "")}
    if x.get("moment"):
        uit["moment"] = _kort(x["moment"], 200)
    if feit := x.get("rechtsfeit"):
        delen = []
        if feit.get("markering_id"):
            delen.append(_verwijzing({"soort": "markering", "label": feit.get("markering_label"),
                                      "id": feit["markering_id"], "bestaat": feit.get("markering_bestaat", True)}))
        if feit.get("begrip_id"):
            delen.append(_verwijzing({"soort": "begrip", "label": feit.get("begrip_label"),
                                      "id": feit["begrip_id"], "bestaat": feit.get("begrip_bestaat", True)}))
        if delen:
            uit["rechtsfeit"] = delen
    for veld in ("toestand_voor", "toestand_na"):
        if x.get(veld):
            uit[veld] = [_rb(rb) for rb in x[veld]]
    if x.get("rechtsgevolgen"):
        uit["rechtsgevolgen"] = [{"effect": g.get("effect", ""), **_rb(g.get("rechtsbetrekking") or {}),
                                  **({"grondslag": _verwijzing(g["grondslag"] | {"soort": "relatie"})}
                                     if g.get("grondslag") else {})} for g in x["rechtsgevolgen"]]
    if x.get("bronnen"):
        uit["bronnen"] = [_verwijzing(b) for b in x["bronnen"]]
    if (buiten := x.get("buiten_werkgebied")):
        # De reden is optioneel (10 dec 2026): zonder reden valt de stap er toch buiten, net als `scenario_store.buiten_tekst`.
        uit["buiten_werkgebied"] = _kort((buiten.get("reden") or "").strip() or "valt buiten het werkgebied", 300)
    if x.get("toelichting"):
        uit["toelichting"] = _kort(x["toelichting"], 300)
    return uit


def _status(s: dict[str, Any]) -> dict[str, Any]:
    v = stand.velden(s)
    return {"scenario_status": v["status"], **({"te_doen": v["te_doen"]} if "te_doen" in v else {})}


def compact_scenario(s: dict[str, Any]) -> dict[str, Any]:
    i = s.get("inhoud") or {}
    stappen = i.get("stappen") or []
    uit: dict[str, Any] = {
        "status": "ok", "volledig": len(stappen) <= MAX_STAPPEN, "id": s.get("id", ""), "sid": s.get("sid", ""),
        "naam": s.get("naam", ""), **_status(s), "revisie": s.get("revisie"),
        "happy": bool(s.get("happy")), "werkgebied_id": s.get("werkgebied_id", ""),
        "rechtssubject": {k: v for k, v in (i.get("rechtssubject") or {}).items() if v},
        "stappen": [_stap(x) for x in stappen[:MAX_STAPPEN]], "toelichting": TOELICHTING}
    if s.get("variant_van_sid"):
        uit["variant_van"] = s["variant_van_sid"]
        uit["afwijking"] = _kort(i.get("afwijking", ""), 600)
    if i.get("praktijkvoorbeeld_id"):
        uit["praktijkvoorbeeld_id"] = i["praktijkvoorbeeld_id"]
    return uit


def _lees(args: dict[str, Any], port) -> dict[str, Any]:
    wg = str(args.get("werkgebied_id") or "") or (getattr(port, "werkgebied_id", "") or "")
    if not wg:
        return {"status": "invalid_request", "volledig": False, "reden": "werkgebied_onbekend",
                "melding": "Geef het werkgebied mee: dit gesprek hoort bij geen werkgebied."}
    sid = str(args["scenario_id"])
    if m := _SID.match(sid):
        lijst = port.scenarios(wg)
        if lijst.get("status") != "ok":
            return lijst
        nr = int(m.group(1))
        treffer = next((s for s in lijst.get("scenarios") or [] if s.get("nr") == nr), None)
        if treffer is None:
            return {"status": "invalid_request", "volledig": False, "reden": "scenario_bestaat_niet"}
        return compact_scenario(treffer)
    antwoord = port.scenario(wg, sid)
    if antwoord.get("status") == "ok":
        return compact_scenario(antwoord["scenario"])
    # De poort is die van de regels: een 404 heet daar `regel_bestaat_niet`.
    return {**antwoord, "reden": "scenario_bestaat_niet"} if antwoord.get("http_status") == 404 else antwoord


def dispatch_scenario(name: str, args: dict[str, Any], port) -> str:
    definition = next(t for t in SCENARIO_TOOLS if t["name"] == name)["input_schema"]
    if set(args) - set(definition["properties"]) or any(k not in args for k in definition["required"]):
        raise ValueError("Ongeldige argumenten voor scenariotool")
    for key, value in args.items():
        if not isinstance(value, str) or len(value) > 200:
            raise ValueError(f"Ongeldige waarde voor {key}")
    if port is None:
        result: dict[str, Any] = {"status": "unavailable", "volledig": False, "reden": "regels_api_niet_ingesteld"}
    else:
        result = _lees(args, port)
    return json.dumps({"bewijssoort": "scenario", **result}, ensure_ascii=False)
