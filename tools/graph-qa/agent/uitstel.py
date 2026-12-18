"""Een uitgestelde stap die al klaarstond (hermeting spoor X, BK-05).

Lex las art. 25 Iw en schreef dat de Leidraad "als beleidsregel in de kennisgraaf … apart kan worden opgezocht", terwijl
de beurt het id en de leesaanroep al had. Die zin verschuift werk naar de jurist dat één aanroep is. Dit is één regel,
niet per geval: zegt het antwoord dat iets apart of later op te zoeken is, en draagt de beurt een bron met een
leesaanroep die nog niet gelezen is (`klaarstaand`: het beleid in het ANKER-blok, `anker.beleid`, en de rijen met
`lezen` van `omgeving`) die de zin noemt, dan is dat een bewering voor de correctieronde: lees het, of zeg waarom het er
niet toe doet.

Een zin die zo'n verwijzing maakt zonder dat de beurt een leesaanroep had, raakt deze regel niet: dan is er niets om te
lezen, en dat mag het antwoord zeggen.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

#: Het voorvoegsel van de bewering (zoals `subagent.RAPPORT_ONTBREEKT`): de correctieronde herkent haar eraan.
UITGESTELD = "uitgesteld: "
#: Hoogstens zoveel klaarstaande bronnen per correctie.
MAX_UITGESTELD = 3

#: Een zin die een stap uitstelt: "kan apart worden opgezocht", "is afzonderlijk op te vragen", "zelf nalezen".
_UITSTEL = re.compile(
    r"[^.!?\n]*\b(?:apart|afzonderlijk|zelf|nader|verder|later)\b[^.!?\n]{0,80}?"
    r"\b(?:opgezocht|opzoeken|op\s+te\s+zoeken|opgevraagd|opvragen|op\s+te\s+vragen|geraadpleegd|raadplegen|"
    r"nagezocht|nazoeken|na\s+te\s+zoeken|nagelezen|nalezen|na\s+te\s+lezen|nageslagen|naslaan|na\s+te\s+slaan)\b"
    r"[^.!?\n]*", re.IGNORECASE)
#: De leestools: een bron die daarmee gelezen is, staat niet meer klaar.
_LEESTOOLS = ("get_", "lees_")
_GEEN_LEZING = frozenset({"get_context", "get_regeling_info"})


@dataclass(frozen=True)
class Klaar:
    """Een bron met haar leesaanroep die de beurt al had."""

    id: str
    label: str
    tool: str
    args: tuple[tuple[str, str], ...]
    #: Komt de bron uit het beleid (het beleid bij het anker, of een rij beleidsregels van `omgeving`)? Alleen dan raakt
    #: een zin over "beleid" in het algemeen haar (`_noemt`; review dec 2026, GK5).
    beleid: bool = False

    def leesregel(self) -> str:
        return f"{self.tool}({', '.join(f'{k}={v}' for k, v in self.args)})"


def _json(tekst: str) -> dict[str, Any]:
    try:
        data = json.loads(tekst)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _klaar(id_: str, label: str, lezen: Any, *, beleid: bool = False) -> Klaar | None:
    if not isinstance(lezen, dict) or not isinstance(lezen.get("args"), dict) or not lezen.get("tool"):
        return None
    return Klaar(id_, label, str(lezen["tool"]), tuple((str(k), str(v)) for k, v in lezen["args"].items()), beleid)


def klaarstaand(ankers: Iterable[dict[str, Any]] | None, trace: Iterable[tuple[str, str]]) -> list[Klaar]:
    """De bronnen met een leesaanroep die de beurt had: het beleid bij het anker en de rijen van `omgeving`."""
    uit: list[Klaar] = []
    for a in ankers or []:
        if a.get("soort") == "beleidsregel" and a.get("argumenten"):
            tool = str(a.get("toestand", "")).rsplit(" ", 1)[-1]
            if k := _klaar(a.get("id", ""), a.get("label", ""), {"tool": tool, "args": a["argumenten"]}, beleid=True):
                uit.append(k)
    for naam, tekst in trace:
        if naam != "omgeving":
            continue
        data = _json(tekst)
        rijen = [(r, "beleid" in str(g.get("soort") or "")) for g in data.get("resultaten") or [] if isinstance(g, dict)
                 for r in ([g] if "lezen" in g else g.get("eerste") or []) if isinstance(r, dict)]
        for r, beleid in rijen:
            label = ", ".join(x for x in (r.get("regeling"), r.get("label")) if x)
            if k := _klaar(str(r.get("id", "")), label, r.get("lezen"), beleid=beleid):
                uit.append(k)
    # Eén keer per aanroep; draagt één van de twee hem als beleid, dan is hij beleid.
    per: dict[tuple[str, tuple[tuple[str, str], ...]], Klaar] = {}
    for k in uit:
        eerder = per.get((k.tool, k.args))
        per[(k.tool, k.args)] = eerder if eerder and (eerder.beleid or not k.beleid) else k
    return list(per.values())


def _gelezen(k: Klaar, trace: Iterable[tuple[str, str]]) -> bool:
    """Las de beurt deze bron al: haar id in het resultaat van een leestool, of dezelfde regeling en hetzelfde nummer."""
    args = dict(k.args)
    nummer = args.get("nummer") or args.get("artikel") or ""
    for naam, tekst in trace:
        if not naam.startswith(_LEESTOOLS) or naam in _GEEN_LEZING:
            continue
        # Zonder regeling of nummer telt die tak niet: een lege string staat in elke tekst (review dec 2026, GK6).
        bwb_id = args.get("bwb_id", "")
        if (k.id and k.id in tekst) or (bwb_id and nummer and bwb_id in tekst and f'"{nummer}"' in tekst):
            return True
    return False


def _noemt(zin: str, k: Klaar) -> bool:
    """Gaat deze zin over die bron: haar regeling bij het eerste woord van de naam, haar nummer, of beleid in het
    algemeen (alleen bij een bron uit het beleid, `Klaar.beleid`)?"""
    z = zin.casefold()
    eerste = k.label.split(",")[0].split()
    if eerste and len(eerste[0]) >= 5 and eerste[0].casefold() in z:
        return True
    nummer = dict(k.args).get("nummer") or dict(k.args).get("artikel") or ""
    if nummer and re.search(rf"(?<![\w.]){re.escape(nummer)}(?![\w])", zin):
        return True
    return k.beleid and bool(re.search(r"\b(?:beleid|beleidsregel|circulaire|leidraad)", z))


def uitgesteld(tekst: str, ankers: Iterable[dict[str, Any]] | None, trace: list[tuple[str, str]]) -> list[str]:
    """De beweringen voor de correctieronde: per klaarstaande, ongelezen bron die een uitstellende zin noemt."""
    zinnen = [m.group(0) for m in _UITSTEL.finditer(tekst or "")]
    if not zinnen:
        return []
    open_ = [k for k in klaarstaand(ankers, trace) if not _gelezen(k, trace)]
    raak = [k for k in open_ if any(_noemt(z, k) for z in zinnen)]
    return [f"{UITGESTELD}{k.label or k.id} met {k.leesregel()}" for k in raak[:MAX_UITGESTELD]]


def opdracht(beweringen: list[str]) -> str:
    """De opdracht in de correctieronde."""
    lijst = "; ".join(b.removeprefix(UITGESTELD) for b in beweringen)
    return (f"Je schreef dat iets apart of later op te zoeken is, maar de leesaanroep stond al klaar: {lijst}. Lees het met "
            "die aanroep en neem op wat het over de vraag zegt, of zeg in één zin waarom het er niet toe doet. Schrijf niet "
            "dat het apart kan worden opgezocht. Laat de rest van je antwoord staan.")


__all__ = ["MAX_UITGESTELD", "UITGESTELD", "Klaar", "klaarstaand", "opdracht", "uitgesteld"]
