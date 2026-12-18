"""Een naam voor de uitvoer van een voorgestelde regel (ADR-021, beoordeling Termijnen 18 dec 2026).

Waarom. Een voorstelkaartje zonder uitvoerbegrip had als titel de hele wetszin ("bepalen De eerste termijn vervalt één
maand na de …"), en de jurist wist niet welk begrip hij eerst moest maken. De code kan die naam niet maken: "vervaldag van
de eerste termijn" staat niet letterlijk in de tekst.

Hoe. Eén afgebakende modelstap per inventarisrun (`Rol.REGEL_UITVOERNAAM`), voor alle kaartjes zonder uitvoerbegrip
samen: per kaartje de bepaling, het citaat en de soort; het model geeft met één strict tool per nummer een korte
begripsnaam, de soort van het waardebereik en een korte reden. Het model typt alleen die naam; de code toetst (`toets`):
hoogstens acht woorden, geen zin, geen regelbegrip, geen operator of vaste waarde, en geen begrip dat er al is (dan hoort
de regel dat begrip als uitvoer te krijgen, niet een tweede). Wat de toets niet haalt, valt weg: het kaartje heet dan
naar de bepaling. Een storing kost alleen de namen. De tokens tellen mee op de run van de beurt (de meter van het model
van de beurt, `Context.llm`).

De naam is een voorstel: de jurist neemt hem over of past hem aan bij *Begrip maken* op het kaartje
(`POST …/regels/voorstellen/{id}/uitvoerbegrip`).
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from . import jas_operatoren
from . import regels_kern as kern
from .llm_stap import Rol, vraag_tool

logger = logging.getLogger(__name__)

TOOL = "geef_uitvoernamen"
#: De soorten waarde van een waardebereik, zoals de api ze kent (`api/app/waardebereik.SOORTEN`).
SOORTEN: tuple[str, ...] = ("waar_onwaar", "datum", "tijdstip", "bedrag", "getal", "aantal", "percentage", "duur",
                            "tekst", "opsomming")
GEEN_SOORT = "onbekend"
#: Zoveel kaartjes in één aanroep (`agents/regels.MAX_VOORSTELLEN` per beurt), en zo lang mag een citaat in de prompt.
MAX_KAARTJES = 12
MAX_CITAAT_PROMPT = 400
MAX_TOKENS = 1024
MAX_WAAROM = 200

SYSTEEM = (
    "Je helpt een jurist bij een wetsanalyse volgens de methode Wetsanalyse. Een afleidingsregel leidt één waarde af: "
    "de uitvoer. Voor die uitvoer is een begrip nodig, met een korte naam zoals een jurist of gegevensspecialist het "
    "zou noemen: 'vervaldag van de eerste termijn', 'aantal termijnen', 'tijdstip van verrekening'. Je krijgt per "
    "nummer een bepaling met het letterlijke citaat en de soort regel. Geef per nummer de naam van wat de regel "
    "afleidt: een zelfstandig naamwoord met hoogstens acht woorden, kleine letters, zonder lidwoord vooraan, geen zin "
    "en geen werkwoord, en niet 'bepalen van …'. Geef ook de soort waarde (datum, duur, bedrag, aantal, waar_onwaar …) "
    "en in één korte zin waarom, met de woorden van het citaat. Kun je uit het citaat niet opmaken wat de regel "
    "afleidt, geef dan een lege naam.")


def prompt(kaartjes: list[dict[str, Any]]) -> str:
    delen = []
    for k in kaartjes:
        citaat = kern.citaat(k["citaat"], MAX_CITAAT_PROMPT)
        regels = [f"Nummer {k['nummer']}: {k['label']} ({k['soort']})", f"Citaat: “{citaat}”"]
        if k.get("invoer"):
            regels.append("Invoer: " + ", ".join(k["invoer"]))
        delen.append("\n".join(regels))
    return "\n\n".join([*delen, "Geef met de tool per nummer de naam van de uitvoer."])


def schema() -> dict[str, Any]:
    return {"name": TOOL, "description": "Per nummer een korte begripsnaam voor de uitvoer van de regel.",
            "strict": True,
            "input_schema": {"type": "object", "additionalProperties": False, "required": ["namen"], "properties": {
                "namen": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["nummer", "naam", "soort", "waarom"],
                    "properties": {"nummer": {"type": "integer"}, "naam": {"type": "string"},
                                   "soort": {"type": "string", "enum": [*SOORTEN, GEEN_SOORT]},
                                   "waarom": {"type": "string"}}}}}}}


def promptversie() -> str:
    """Wat een naam reproduceerbaar maakt: systeemprompt en schema (`tests/data/modelverzoeken/promptversies.json`)."""
    data = [SYSTEEM, schema()]
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def _haal(invoer: dict[str, Any]) -> list[dict[str, Any]] | None:
    namen = invoer.get("namen")
    return [n for n in namen if isinstance(n, dict)] if isinstance(namen, list) else None


def toets(naam: str, bestaand: set[str]) -> str | None:
    """De naam zoals hij op het kaartje komt, of None als hij de toets niet haalt: hoogstens acht woorden, geen zin, geen
    regelbegrip, geen operator of vaste waarde, en geen begrip dat er al is (`bestaand`: de `naamsleutel`s)."""
    t = " ".join((naam or "").split())
    # Een hoofdletter vooraan van een gewoon woord ("Vervaldag van …") mag weg; een afkorting ("WOZ-waarde") blijft.
    if t[:1].isupper() and t[1:2].islower():
        t = t[:1].lower() + t[1:]
    n = kern.als_naam(t)
    if not n or len(n) > 80 or kern.regelbegrip_kern(n) or jas_operatoren.herken(n) or kern.is_waarde(n):
        return None
    return None if kern.naamsleutel(n) in bestaand else n


def vraag(llm: Any, model: str, kaartjes: list[dict[str, Any]], bestaand: set[str],
          meting: dict[str, Any] | None = None) -> dict[int, dict[str, Any]]:
    """Per nummer de getoetste `uitvoer_vraag` ({naam, soort, waarom}); een kaartje zonder bruikbare naam ontbreekt.
    Leeg bij een storing of zonder kaartjes."""
    kaartjes = kaartjes[:MAX_KAARTJES]
    if not kaartjes:
        return {}
    verzoek = dict(model=model, max_tokens=MAX_TOKENS, system=SYSTEEM, tools=[schema()],
                   tool_choice={"type": "tool", "name": TOOL},
                   messages=[{"role": "user", "content": prompt(kaartjes)}])
    try:
        uit = vraag_tool(llm, Rol.REGEL_UITVOERNAAM, verzoek=verzoek, pogingen=1, meting=meting, haal=_haal)
    except Exception:  # noqa: BLE001 – een naam die niet komt, kost alleen de naam: het kaartje heet naar de bepaling
        logger.warning("uitvoernamen mislukt", exc_info=True, extra={"categorie": "technisch"})
        return {}
    nummers = {k["nummer"] for k in kaartjes}
    namen: dict[int, dict[str, Any]] = {}
    gezien = set(bestaand)
    for n in uit.waarde or []:
        nummer = n.get("nummer")
        if nummer not in nummers or nummer in namen or (naam := toets(str(n.get("naam") or ""), gezien)) is None:
            continue
        gezien.add(kern.naamsleutel(naam))
        soort = n.get("soort") if n.get("soort") in SOORTEN else None
        namen[nummer] = {"naam": naam, "soort": soort,
                         "waarom": " ".join(str(n.get("waarom") or "").split())[:MAX_WAAROM]}
    logger.info("uitvoernamen", extra={"categorie": "functioneel", "gevraagd": len(kaartjes), "namen": len(namen)})
    return namen
