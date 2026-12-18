"""Wat een afleidingsregel afleidt, en geen tweede afleidingsregel voor dezelfde uitvoer (besluit gebruiker 18 dec 2026).

Een formulering die twee waarden oplevert ("zoveel gelijke termijnen als …": het aantal én het bedrag per termijn),
draagt twee afleidingsregels, die mogen overlappen (skill afleidingsregels.md, *Eén regel per uitvoer*). Een
afleidingsregel binnen een andere met **dezelfde** uitvoer is een dubbeling. Daarom zegt elke markering wat zij afleidt
(`afleidt`), en verwerpt de keten de binnenste van twee geneste afleidingsregels met dezelfde uitvoer.

`afleidt` komt alleen uit het bewijs van de functiedetector (`uitkomst`), nooit geraden: leeg is "nog niet benoemd".
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable

from .kandidaten import CandidateStatus

AFLEIDINGSREGEL = "Afleidingsregel"
#: Hoe de uitkomst van een bewijscode een uitvoer wordt: bij 'zoveel X als …' is de uitvoer het aantal X.
#: Een datumregel ('is invorderbaar zes weken na …') leidt het tijdstip van de toestand af (meting 18 dec 2026: zonder
#: deze regel bleef `afleidt` leeg op elke afleidingsregel die het model op een datumtoewijzing koos).
_VORM = {"CALCULATION_QUANTITY": "aantal {}", "CALCULATION_ASSIGNMENT": "{}", "CALCULATION_CALENDAR_POSITION": "{}",
         "DATE_ASSIGNMENT": "tijdstip {}"}


def _uitkomst(detail: str) -> str:
    try:
        u = json.loads(detail or "{}").get("uitkomst")
    except (ValueError, AttributeError):
        return ""
    return (u.get("tekst") if isinstance(u, dict) else u or "").strip()


def afleidt_uit(klasse: str, evidence: Iterable) -> str:
    """De uitvoer van een afleidingsregel uit haar bewijs, of "" als het bewijs niets of iets tegenstrijdigs zegt."""
    if klasse != AFLEIDINGSREGEL:
        return ""
    uit = {_VORM[e.code].format(u) for e in evidence if e.code in _VORM and (u := _uitkomst(e.detail))}
    return uit.pop() if len(uit) == 1 else ""


def gelijke_uitvoer(a: str, b: str) -> bool:
    """Dezelfde uitvoer, ongeacht hoofdletters en witruimte; leeg is nooit gelijk."""
    norm = lambda s: re.sub(r"\s+", " ", s).strip().lower()  # noqa: E731
    return bool(norm(a)) and norm(a) == norm(b)


def _plek(v: dict) -> tuple[str, int, int] | None:
    ankers = v.get("ankers") or []
    if len(ankers) != 1:
        return None
    a = ankers[0]
    return a["bron_iri"], a["start"], a["eind"]


def ontdubbel_afleiding(voorstellen: list[dict], beslissingen: list) -> tuple[list[dict], list, dict[str, str]]:
    """Verwerp een afleidingsregel die binnen een andere ligt en hetzelfde afleidt. Met een andere uitvoer blijven beide
    staan; zonder `afleidt` beslist de keten niets (geen gok). Geeft de voorstellen, de beslissingen en per verworpen
    kandidaat de omvattende."""
    regels = [(v, p) for v in voorstellen if v.get("klasse") == AFLEIDINGSREGEL and (p := _plek(v))]
    verworpen: dict[str, str] = {}
    for v, (iri, s, e) in regels:
        ouders = [(w, q) for w, q in regels if w is not v and q[0] == iri and q[1] <= s and e <= q[2]
                  and (q[1], q[2]) != (s, e) and gelijke_uitvoer(v.get("afleidt", ""), w.get("afleidt", ""))]
        if ouders:
            w, _ = max(ouders, key=lambda x: x[1][2] - x[1][1])
            verworpen[v["trace"]["kandidaat"]["id"]] = w["trace"]["kandidaat"]["id"]
    uit = [b.model_copy(update={"status": CandidateStatus.REJECTED, "klasse": "",
                                "reden": "DUBBELE_UITVOER:" + verworpen[b.kandidaat_id]})
           if b.kandidaat_id in verworpen else b for b in beslissingen]
    return [v for v in voorstellen if v["trace"]["kandidaat"]["id"] not in verworpen], uit, verworpen
