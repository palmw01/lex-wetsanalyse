"""De ene status van een object, zoals de api hem bepaalt (`api/app/weergavestatus.py`, plan-statussen).

De tools van Lex geven per object `status` (een van `STATUSSEN`) en, bij *te doen*, `te_doen` met wat er nog moet. De
opgeslagen status (concept, in_review, geaccordeerd_als_beleidsregel …) gaat niet het gesprek in: Lex zegt dezelfde
woorden als het scherm. Een filter op status is een filter op deze set. `test_stand.py` houdt de woorden gelijk aan die
van de api.
"""
from __future__ import annotations

from typing import Any

STATUSSEN = ("te_doen", "geaccordeerd", "gevalideerd", "besloten", "afgewezen", "vervangen")

LABEL = {"te_doen": "te doen", "geaccordeerd": "geaccordeerd", "gevalideerd": "gevalideerd", "besloten": "besloten",
         "afgewezen": "afgewezen", "vervangen": "vervangen"}

#: De toon van het label (`frontend/lib/status.ts`): te doen vraagt iets van je, afgewezen en vervangen zijn neutraal.
TOON = {"te_doen": "geel", "geaccordeerd": "groen", "gevalideerd": "gevalideerd", "besloten": "groen",
        "afgewezen": "neutraal", "vervangen": "neutraal"}

#: Welke statussen een soort object kent (`weergavestatus.PER_SOORT`); de enum van het filter van een tool.
PER_SOORT = {
    "begrip": ("te_doen", "geaccordeerd", "gevalideerd", "vervangen"),
    "regel": ("te_doen", "geaccordeerd", "gevalideerd", "afgewezen", "vervangen"),
    "scenario": ("te_doen", "geaccordeerd", "gevalideerd"),
}

#: Een oudere api-rij zonder `stand`: de opgeslagen status in dezelfde woorden (zonder de verfijning van de api).
_OUD = {"concept": "te_doen", "open": "te_doen", "in_review": "te_doen", "geaccordeerd": "geaccordeerd",
        "geaccordeerd_als_beleidsregel": "geaccordeerd", "afgewezen": "afgewezen", "vervangen": "vervangen"}


def van(rij: dict[str, Any]) -> dict[str, str]:
    """`{status, reden}` van een api-rij: de `stand` van de api, of anders de opgeslagen status vertaald."""
    s = rij.get("stand")
    if isinstance(s, dict) and s.get("status") in STATUSSEN:
        return {"status": s["status"], "reden": str(s.get("reden") or "")}
    return {"status": _OUD.get(str(rij.get("status") or ""), "te_doen"), "reden": ""}


def velden(rij: dict[str, Any]) -> dict[str, str]:
    """Wat een toolrij over de status draagt: `status`, en bij te doen `te_doen` (de reden)."""
    s = van(rij)
    return {"status": s["status"], **({"te_doen": s["reden"]} if s["status"] == "te_doen" and s["reden"] else {})}


_ALS_ZOEKTERM = {"te doen": "te_doen", "nog te doen": "te_doen", "concept": "te_doen", "concepten": "te_doen",
                 "geaccordeerd": "geaccordeerd", "gevalideerd": "gevalideerd", "afgewezen": "afgewezen",
                 "vervangen": "vervangen", "besloten": "besloten"}


def zoekterm_als_status(zoekterm: str, statussen: list[str], soort: str) -> tuple[str, list[str]]:
    """Een zoekterm die alleen een status noemt ("te doen"), is een filter, geen woord om op te zoeken: het model gaf hem
    soms mee naast het filter, en vond dan niets (meting acceptatie, 16 dec 2026). Code beslist, niet het model."""
    status = _ALS_ZOEKTERM.get(" ".join((zoekterm or "").casefold().split()).strip(" .?!"))
    if status is None or status not in PER_SOORT[soort]:
        return zoekterm, statussen
    return "", statussen if status in statussen else [*statussen, status]


def filter_schema(soort: str) -> dict[str, Any]:
    keuzes = PER_SOORT[soort]
    return {"type": "array", "items": {"type": "string", "enum": list(keuzes)}, "maxItems": len(keuzes),
            "description": "Alleen deze statussen (meerdere = of): " + ", ".join(LABEL[k] for k in keuzes) + ". "
                           + ("Gevalideerd is geaccordeerd én getoetst: vraag beide voor alles wat geaccordeerd is."
                              if "gevalideerd" in keuzes else "")}


def past(rij: dict[str, Any], statussen: list[str]) -> bool:
    return not statussen or van(rij)["status"] in statussen


def geldig(statussen: Any, soort: str) -> bool:
    return isinstance(statussen, list) and not set(statussen) - set(PER_SOORT[soort])
