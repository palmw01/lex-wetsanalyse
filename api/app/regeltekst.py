"""De regeltekst van een afleidingsregel, afgeleid uit de termen (ADR-021 §2). Puur: dezelfde inhoud geeft dezelfde tekst.

De zinnen komen uit de handleiding (§3.5 b): een zin per soort, met onderwerp en tijd optioneel bij elke soort. Eén
voorwaarde staat in de zin; meer worden een lijst onder "indien aan alle volgende voorwaarden is voldaan:" of "indien aan
één van de volgende voorwaarden is voldaan:", met hooguit één groep erin. In de Markdown staan woorden vet en begrippen
cursief, naar de schrijfwijze van het boek; de Markdown geeft lijsten, nooit een tabel: het is kopieertekst. Meer gevallen
met dezelfde uitvoer staan als blokken onder elkaar, elk een eigen zin.
"""
from __future__ import annotations

from typing import Any

from .jas_operatoren import WOORDEN
from .regel_contracts import begrippen_in_termen

ONBEKEND = "(onbekend begrip)"
#: Wat er staat waar de regel nog niets heeft (een lege uitkomst in een concept).
LEEG = "…"


def _naam(namen: dict[str, str], begrip_id: str) -> str:
    return namen.get(begrip_id) or ONBEKEND


def _begrip(namen: dict[str, str], begrip_id: str, md: bool) -> str:
    naam = _naam(namen, begrip_id)
    return f"_{naam}_" if md else naam


def _term(t: dict, namen: dict[str, str], md: bool) -> str:
    if t["soort"] == "woord":
        label = (WOORDEN.get(t.get("woord") or "") or {}).get("label") or (t.get("woord") or "")
        return f"**{label}**" if md else label
    if t["soort"] == "waarde":
        return (t.get("waarde") or "").strip()
    return _begrip(namen, t.get("begrip_id", ""), md)


def uitdrukking(termen: list[dict], namen: dict[str, str], md: bool = False) -> str:
    return " ".join(x for x in (_term(t, namen, md) for t in termen or []) if x)


def _kop(verband: str) -> str:
    return "aan alle volgende voorwaarden is voldaan" if verband == "alle" \
        else "aan één van de volgende voorwaarden is voldaan"


def _voorwaarde(v: dict, namen: dict[str, str], md: bool) -> str:
    tekst = uitdrukking(v.get("termen") or [], namen, md) or LEEG
    return f"niet: {tekst}" if v.get("niet") else tekst


def _indien(groep: dict | None, namen: dict[str, str], md: bool) -> tuple[str, list[str]]:
    """De zin "indien …" en de lijst eronder. Eén voorwaarde zonder groep blijft in de zin."""
    if not groep or not groep.get("delen"):
        return "", []
    delen = groep["delen"]
    if len(delen) == 1 and "termen" in delen[0]:
        return f" indien {_voorwaarde(delen[0], namen, md)}", []
    teken = "- " if md else "• "
    lijst: list[str] = []
    for deel in delen:
        if "termen" in deel:
            lijst.append(f"{teken}{_voorwaarde(deel, namen, md)}")
        else:
            lijst.append(f"{teken}{_kop(deel.get('verband', 'alle'))}:")
            lijst += [f"  {teken}{_voorwaarde(v, namen, md)}" for v in deel.get("voorwaarden") or []]
    return f" indien {_kop(groep.get('verband', 'alle'))}:", lijst


def _hoofdletter(tekst: str) -> str:
    i = next((n for n, c in enumerate(tekst) if c.isalpha()), None)
    return tekst if i is None else tekst[:i] + tekst[i].upper() + tekst[i + 1:]


def _met_lidwoord(inhoud: dict, uitvoer: str) -> str:
    lidwoord = inhoud.get("lidwoord", "de")
    return f"{lidwoord} {uitvoer}" if lidwoord else uitvoer


def _hoofdzin(inhoud: dict, geval: dict, namen: dict[str, str], md: bool) -> str:
    """De zin van de soort zonder de voorwaarden (ADR-021 §2)."""
    b = lambda i: _begrip(namen, i, md)  # noqa: E731
    uitvoer = b(inhoud["uitvoer_begrip_id"])
    onderwerp = inhoud.get("onderwerp_begrip_id") or ""
    tijd = f" in een {b(inhoud['tijd_begrip_id'])}" if inhoud.get("tijd_begrip_id") else ""
    uitkomst = uitdrukking(geval.get("uitkomst") or [], namen, md)
    soort = inhoud["soort"]
    if soort == "rekenregel":
        van = f" van een {b(onderwerp)}" if onderwerp else ""
        return f"{_met_lidwoord(inhoud, uitvoer)}{van}{tijd} moet berekend worden als {uitkomst or LEEG}"
    if soort == "specialisatie":
        return f"een {b(onderwerp) if onderwerp else '(onderwerp)'} is {uitvoer}{tijd}"
    # beslisregel
    if onderwerp:
        kaal = " ".join(t.get("waarde", "") for t in geval.get("uitkomst") or []).casefold()
        if not uitkomst or kaal == "waar":
            return f"een {b(onderwerp)} heeft {uitvoer}{tijd}"
        if kaal == "onwaar":
            return f"een {b(onderwerp)} heeft geen {uitvoer}{tijd}"
        return f"{_met_lidwoord(inhoud, uitvoer)} van een {b(onderwerp)}{tijd} is {uitkomst}"
    # Een beslisregel zonder uitkomst zegt wanneer de uitvoer waar is (handleiding §3.5.5 c).
    return f"{_met_lidwoord(inhoud, uitvoer)}{tijd} is {uitkomst or 'waar'}"


def _geval(inhoud: dict, geval: dict, namen: dict[str, str], md: bool) -> list[str]:
    zin, lijst = _indien(geval.get("voorwaarden"), namen, md)
    return [_hoofdletter(_hoofdzin(inhoud, geval, namen, md)) + zin + ("" if lijst else "."), *lijst]


def regeltekst(inhoud: dict[str, Any], namen: dict[str, str]) -> dict[str, Any]:
    """`{tekst, markdown, gevallen: [{label, tekst}]}`. `namen`: begrip-id → naam van alles wat de regel noemt."""
    tekst: list[str] = []
    markdown: list[str] = []
    per_geval: list[dict[str, str]] = []
    meer = len(inhoud["gevallen"]) > 1
    for n, g in enumerate(inhoud["gevallen"]):
        label = g.get("label", "")
        regels, regels_md = _geval(inhoud, g, namen, False), _geval(inhoud, g, namen, True)
        per_geval.append({"label": label, "tekst": "\n".join(regels)})
        if n:
            tekst.append("")
            markdown.append("")
        if meer and label:
            tekst.append(f"{label}:")
            markdown.append(f"**{label}**")
        tekst += regels
        markdown += regels_md
    return {"tekst": "\n".join(tekst), "markdown": "\n".join(markdown), "gevallen": per_geval}


def genoemde_begrippen(inhoud: dict[str, Any]) -> list[str]:
    """Elk begrip dat de regel noemt, in de volgorde van de regel, één keer: regelbegrip, uitvoer, onderwerp, tijd, de
    termen en de waarden van de voorbeelden."""
    ids = [inhoud["regelbegrip_id"], inhoud["uitvoer_begrip_id"], inhoud.get("onderwerp_begrip_id") or "",
           inhoud.get("tijd_begrip_id") or "", *begrippen_in_termen(inhoud)]
    ids += [w["begrip_id"] for v in inhoud.get("voorbeelden") or [] for w in v.get("waarden") or []]
    return list(dict.fromkeys(i for i in ids if i))
