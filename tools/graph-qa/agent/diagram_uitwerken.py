"""De workflow *werk dit diagram uit* (plan methode-gaten fase 4d, G11, K4): per formulering de stand, zonder model.

Bij één bepaling in een werkgebied laat Lex per formulering in het diagram zien hoe ver het werk is: het begrip
(activiteit 3a), de afleidingsregel (3b), de voorbeelden bij die regel en de open punten. Alles komt uit wat de api al
weet: de markeringen van de bepaling (`/v1/annotatie/weergave`, de vorm `lijst`), de herleiding van het werkgebied (G4,
`…/herleiding`: welk begrip, welke regel en welk open punt op welke markering rust) en de regels met hun voorbeelden.
Daarna noemt Lex de volgende stap als suggestie; de jurist kiest, en de suggestie start de begrippen- of de regels-agent.

Geen nieuwe agent en geen model: de route kiest de code (de actie `diagram_uitwerken`, of een vraag die
`is_diagramvraag` herkent), en de tekst is een vaste vorm. Lex beslist niets en schrijft niets weg.

Wat de methode per klasse verwacht in 3a (een begrip, een omschrijving of een definitie) staat in de skill
(`begripverwachting.json`); `GEEN_EIGEN_BEGRIP` is daarvan het deel dat hier telt, met een drifttest erop.
"""
from __future__ import annotations

import json
import re
from typing import Any

from . import regels_kern

#: De actie van de suggestie en het commando *Werk dit diagram uit* (`agent.models.DIAGRAM_ACTIES`).
ACTIE = "diagram_uitwerken"
#: Hoeveel formuleringen het overzicht hooguit noemt; de rest staat in het diagram zelf.
MAX_FORMULERINGEN = 40

#: De klassen die in 3a geen eigen begrip krijgen (skill `begripverwachting.json`: `omschrijving` of `definitie`).
#: `tests/routes/test_diagram_uitwerken.py` houdt dit gelijk aan de skill.
GEEN_EIGEN_BEGRIP = frozenset({"Voorwaarde", "Brondefinitie"})

#: De volgende stap, in de volgorde van de methode: eerst de begrippen, dan de regels, dan de voorbeelden en de keuzes.
#: Per stap de actie van de suggestie (een taak van een agent uit `ACTIE_TAAK`, of de keuzekaart) en haar tekst.
STAPPEN: tuple[tuple[str, str, str], ...] = (
    ("begrip", "begrippen_voorstellen", "Stel begrippen voor"),
    ("regel", "regels_voorstellen", "Stel regels voor"),
    ("voorbeeld", "", "Beoordeel de voorbeelden op de regelkaart"),
    ("open_punt", "kies_lezing", "Kies een lezing"),
)

_VRAAG = re.compile(r"\bwerk\s+(?:dit|het|deze|mijn)\s+(?:relatie)?diagram\w*\s+(?:verder\s+)?uit\b"
                    r"|\b(?:relatie)?diagram\w*\s+uitwerken\b")


def is_diagramvraag(vraag: str) -> bool:
    """"Werk dit diagram uit", "het diagram uitwerken": alleen die vaste vorm, zodat een vraag óver een diagram
    ("wat laat het diagram zien?") bij de centrale agent blijft."""
    return bool(_VRAAG.search(" ".join((vraag or "").casefold().split())))


def _op_markering(herleiding: dict[str, Any]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Per markering-id de rijen van de herleiding die erop rusten, per soort (begrip, regel, open_punt)."""
    uit: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for groep in herleiding.get("groepen") or []:
        for rij in groep.get("rijen") or []:
            soort = rij.get("soort", "")
            if soort not in ("begrip", "regel", "open_punt"):
                continue
            ids = {s.get("id", "") for pad in rij.get("ketens") or [] for s in pad if s.get("soort") == "markering"}
            for i in ids:
                lijst = uit.setdefault(i, {}).setdefault(soort, [])
                if all(r.get("id") != rij.get("id") for r in lijst):
                    lijst.append({"id": rij.get("id", ""), "label": rij.get("label", ""), "stand": rij.get("stand", "")})
    return uit


def _voorbeelden(regels: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Per regel-id hoeveel voorbeelden er zijn en hoeveel nog open of onjuist."""
    uit: dict[str, dict[str, int]] = {}
    for r in regels:
        vb = (r.get("inhoud") or {}).get("voorbeelden") or []
        uit[str(r.get("id", ""))] = {"aantal": len(vb),
                                     "open": sum(v.get("oordeel", "open") == "open" for v in vb),
                                     "onjuist": sum(v.get("oordeel") == "onjuist" for v in vb)}
    return uit


def _nodig(f: dict[str, Any]) -> list[str]:
    """Wat er bij deze formulering nog moet, in de volgorde van `STAPPEN`."""
    nodig = []
    if f["verwacht_begrip"] and not f["begrippen"]:
        nodig.append("begrip")
    if f["regeldrager"] and not f["regels"]:
        nodig.append("regel")
    if any(v["aantal"] == 0 or v["open"] or v["onjuist"] for v in f["voorbeelden"].values()):
        nodig.append("voorbeeld")
    if any(p["stand"] == "open" for p in f["open_punten"]):
        nodig.append("open_punt")
    return nodig


def regeldragers(weergave: dict[str, Any], *, bron_iri: str, label: str = "", skelet: dict[str, Any] | None = None,
                 begrippen: dict[str, Any] | None = None) -> set[str]:
    """De markeringen waarop een regel rust, met dezelfde telling als de regels-agent (`regels_kern.inventaris`): een
    Tijdsaanduiding die alleen iets kwalificeert of een Rechtsbetrekking zonder voorwaarde is geen drager, dus daar
    staat geen "nog geen regel". `begrippen` is het antwoord van `GET …/begrippen` (de begrippen en `primair`)."""
    b = begrippen or {}
    d = regels_kern.Dossier(
        bepalingen=[{"bron_iri": bron_iri, "label": label,
                     "lijst": {"elementen": weergave.get("elementen") or [], "relaties": weergave.get("relaties") or []},
                     "skelet": {"regels": (skelet or {}).get("regels") or []}}],
        begrippen=[{"id": x["id"], "naam": (x.get("inhoud") or {}).get("naam", ""), "status": x.get("status", "")}
                   for x in b.get("begrippen") or []],
        primair=b.get("primair") or {})
    return {x.element_id for x in regels_kern.inventaris(d)}


def bouw(weergave: dict[str, Any], herleiding: dict[str, Any], regels: list[dict[str, Any]], *,
         bron_iri: str, label: str = "", skelet: dict[str, Any] | None = None,
         begrippen: dict[str, Any] | None = None) -> dict[str, Any]:
    """Het overzicht uit wat de api geeft. Een afgewezen markering telt niet; de volgorde is die van de weergave."""
    rust = _op_markering(herleiding)
    dragers = regeldragers(weergave, bron_iri=bron_iri, label=label, skelet=skelet, begrippen=begrippen)
    vb = _voorbeelden(regels)
    elementen = [e for e in weergave.get("elementen") or [] if e.get("lifecycle") != "rejected"]
    formuleringen = []
    for e in elementen[:MAX_FORMULERINGEN]:
        op = rust.get(e.get("id", ""), {})
        f = {"id": e.get("id", ""), "klasse": e.get("klasse", ""), "tekst": e.get("tekst", ""),
             "verwacht_begrip": e.get("klasse", "") not in GEEN_EIGEN_BEGRIP,
             "regeldrager": e.get("id", "") in dragers,
             "begrippen": op.get("begrip", []), "regels": op.get("regel", []),
             "voorbeelden": {r["id"]: vb.get(r["id"], {"aantal": 0, "open": 0, "onjuist": 0}) for r in op.get("regel", [])},
             "open_punten": op.get("open_punt", [])}
        f["nodig"] = _nodig(f)
        formuleringen.append(f)
    volgende = next(({"stap": stap, "actie": actie, "tekst": tekst,
                      "aantal": sum(stap in f["nodig"] for f in formuleringen)}
                     for stap, actie, tekst in STAPPEN if any(stap in f["nodig"] for f in formuleringen)), None)
    return {"bron_iri": bron_iri, "label": label, "werkgebied_id": herleiding.get("werkgebied_id", ""),
            "totaal": len(elementen), "formuleringen": formuleringen, "volgende": volgende}


def _naam(lijst: list[dict[str, Any]]) -> str:
    return ", ".join(f"*{x['label']}* ({x['stand']})" if x.get("stand") else f"*{x['label']}*" for x in lijst)


def _regel_tekst(f: dict[str, Any]) -> str:
    delen = []
    if f["begrippen"]:
        delen.append(f"begrip {_naam(f['begrippen'])}")
    elif f["verwacht_begrip"]:
        delen.append("nog geen begrip")
    else:
        delen.append("geen eigen begrip (omschrijving of definitie)")
    if f["regels"]:
        for r in f["regels"]:
            v = f["voorbeelden"].get(r["id"], {})
            vtekst = ("geen voorbeelden" if not v.get("aantal") else
                      f"{v['aantal']} voorbeeld{'en' if v['aantal'] != 1 else ''}"
                      + (f", {v['open']} open" if v.get("open") else "")
                      + (f", {v['onjuist']} onjuist" if v.get("onjuist") else ""))
            delen.append(f"regel {_naam([r])}, {vtekst}")
    elif f["regeldrager"]:
        delen.append("nog geen regel")
    open_ = [p for p in f["open_punten"] if p["stand"] == "open"]
    if open_:
        delen.append(f"{len(open_)} open punt{'en' if len(open_) != 1 else ''}")
    tekst = f["tekst"] if len(f["tekst"]) <= 80 else f["tekst"][:79].rstrip() + "…"
    return f"- **{f['klasse']}** “{tekst}”: " + "; ".join(delen) + "."


def samenvatting(kaart: dict[str, Any]) -> str:
    """De vaste tekst: per formulering de stand, dan de volgende stap als suggestie. Lex kiest niets."""
    waar = f"*{kaart['label']}*" if kaart.get("label") else "deze bepaling"
    if not kaart["formuleringen"]:
        return (f"In {waar} staan nog geen markeringen, dus er is geen diagram om uit te werken. "
                "Annoteer eerst de bepaling (*Annoteer dit artikel*).")
    regels = [_regel_tekst(f) for f in kaart["formuleringen"]]
    meer = (f"\n\nDe eerste {len(regels)} van {kaart['totaal']} formuleringen staan hier; de rest staat in het diagram."
            if kaart["totaal"] > len(regels) else "")
    v = kaart.get("volgende")
    if v is None:
        slot = "Bij elke formulering is het begrip, de regel en de keuze rond. Naspelen doe je in het scenario."
    else:
        wie = {"begrip": "de begrippen-agent stelt ze voor", "regel": "de regels-agent stelt ze op",
               "voorbeeld": "het oordeel geef jij", "open_punt": "de keuze maak jij"}[v["stap"]]
        slot = (f"Volgende stap: *{v['tekst']}* ({v['aantal']} formulering{'en' if v['aantal'] != 1 else ''}; {wie}). "
                "Ik start niets zonder jou.")
    return f"Zo staat het werk bij {waar}:\n\n" + "\n".join(regels) + meer + "\n\n" + slot


def voor_model(kaart: dict[str, Any]) -> str:
    """Het toolresultaat in de historie: een vervolgvraag kent de stand per formulering."""
    return json.dumps({"bewijssoort": "diagram_uitwerken", "status": "ok", "bron_iri": kaart["bron_iri"],
                       "formuleringen": [{k: f[k] for k in ("id", "klasse", "begrippen", "regels", "open_punten", "nodig")}
                                         for f in kaart["formuleringen"]],
                       "volgende": kaart.get("volgende"),
                       "toelichting": "Uit de herleiding van het werkgebied; de jurist kiest de volgende stap."},
                      ensure_ascii=False)
