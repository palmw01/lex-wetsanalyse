"""Waar een markering landt als ze geen groep met een ander vormt (plan begrippen-uit-markeringen, S3 stap 1, 4 en 5).

Drie regels, zonder model:

- **Groep van één** (B4): een formulering waarvan de klasse een begrip verwacht (skill `begripverwachting.json`), die
  geen functiewoord, operator, waarde of zin is, krijgt een voorstel, ook als ze maar één keer voorkomt.
- **Operator** (B5): een operator waarvan de tekst precies een taalpatroon uit de uitdrukkingstabel is
  (`jas_operatoren.py`, uit de skill `operatoren.json`) wordt één groep per operator, met de naam van de operator als
  voorstel. Een operator die niet in de tabel staat, blijft zonder voorstel: dat is geen gok.
- **Waarde** (V1, `ook_waarde` in de skill): een variabelewaarde, een parameterwaarde die alleen een getal of bedrag is,
  of een kale duur krijgt geen eigen begrip maar landt als waarde bij het begrip in dezelfde bepaling: de formulering die
  haar omvat, anders de dichtstbijzijnde ervoor, anders erna. Zonder anker in de bepaling blijft ze zonder voorstel.

Een groep van één is groen alleen als haar naam een aaneengesloten naamwoordgroep uit de tekst is. Een naam uit losse
stukken ("zaak zover", "weken dagtekening"), een taalanalyse zonder volledige parse, of een zinsvorm (rechtsbetrekking,
rechtsfeit, delegatiebevoegdheid: de naam komt uit S4) maakt haar geel (`naam_twijfel`; meting na bundel 2, 10 dec 2026).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..jas_operatoren import herken
from .model import Formulering, Manifest, Taalanalyse
from .taal import geen_begrip

#: De klassen waarvoor de methode een begrip verwacht (skill `begripverwachting.json`, `verwacht: begrip`). Een
#: drift-test leest de skill (`tests/begrippen/test_begrippen_landing.py`).
VERWACHT_BEGRIP = frozenset({
    "Rechtssubject", "Rechtsobject", "Rechtsbetrekking", "Rechtsfeit", "Afleidingsregel",
    "Variabele en variabelewaarde", "Parameter en parameterwaarde", "Operator", "Tijdsaanduiding",
    "Plaatsaanduiding", "Delegatiebevoegdheid en delegatie-invulling",
})
#: De klassen waarvan een formulering ook alleen een waarde kan zijn (skill: `ook_waarde`).
OOK_WAARDE = frozenset({"Variabele en variabelewaarde", "Parameter en parameterwaarde", "Tijdsaanduiding"})
OPERATOR = "Operator"
#: Telt mee in de ketenversie (`keten.versie`): een andere landing is een andere uitkomst.
VERSIE = "2"
#: Waar een waarde aan kan landen: een begrip dat een waarde draagt.
ANKERKLASSEN = OOK_WAARDE

_TELWOORD = (r"(?:\d+(?:[.,]\d+)?|een|één|twee|drie|vier|vijf|zes|zeven|acht|negen|tien|elf|twaalf|dertien|"
             r"veertien|vijftien|zestien|achttien|twintig|dertig|veertig|vijftig|zestig|negentig|honderd)")
_EENHEID = (r"(?:werk)?(?:dag|dagen|week|weken|maand|maanden|kalendermaand|kalendermaanden|jaar|jaren|"
            r"kalenderjaar|kalenderjaren|uur|uren|kwartaal|kwartalen)")
_DUUR = rf"(?:telkens\s+)?{_TELWOORD}\s+{_EENHEID}(?:\s+(?:later|eerder))?"
_BEDRAG = (r"(?:€|eur|euro)\s*\d[\d.,]*(?:\s+(?:per|voor)\s+\w+)?"
           r"|\d[\d.,]*\s*(?:euro|eur)(?:\s+(?:per|voor)\s+\w+)?")
_PERCENTAGE = r"\d+(?:[.,]\d+)?\s*(?:%|procent)"
_TEKEN = r"(?:een\s+)?(?:negatief|positief)\s+bedrag|nihil"
WAARDE = re.compile(rf"^(?:{_DUUR}|{_BEDRAG}|{_PERCENTAGE}|{_TELWOORD}|{_TEKEN})$")
#: Zinsvormen: hun naam is een formulering van het model (S4), niet een stuk uit de tekst.
ZINSVORM = frozenset({"Rechtsbetrekking", "Rechtsfeit", "Delegatiebevoegdheid en delegatie-invulling"})
#: Wat de term weglaat en dus niet tussen de woorden van de naam telt (zie `taal._term`).
_WEGGELATEN = frozenset({"de", "het", "een", "'t", "die", "deze", "dat", "dit"})
_TEL = re.compile(rf"^{_TELWOORD}$")


def _norm(tekst: str) -> str:
    return " ".join((tekst or "").casefold().split())


def is_waarde(f: Formulering) -> bool:
    """Alleen een waarde of duur: geen eigen begrip (V1)."""
    return f.jas_klasse in OOK_WAARDE and bool(WAARDE.match(_norm(f.tekst)))


def operator_van(f: Formulering) -> str:
    """De code van de operator uit de uitdrukkingstabel, of leeg."""
    return (herken(f.tekst) or "") if f.jas_klasse == OPERATOR else ""


def operatornaam(code: str) -> str:
    return code.replace("_", " ")


def naam_twijfel(f: Formulering, t: Taalanalyse) -> bool:
    """Is de naam van een groep van één twijfelachtig? Ja bij een zinsvorm, een gedegradeerde analyse, of een term die
    niet als aaneengesloten woordreeks in de formulering staat (lidwoorden en telwoorden tellen niet als tussenruimte)."""
    if f.jas_klasse in ZINSVORM or t.gedegradeerd:
        return True
    naam = t.term.split()
    woorden = [w for w in re.findall(r"\w[\w'-]*", f.tekst.casefold()) if w not in _WEGGELATEN and not _TEL.match(w)]
    vorm = (t.kernvorm or t.kern).casefold()

    def past(w: str, n: str) -> bool:
        return w == n or (n == t.kern and w == vorm)

    return not any(all(past(w, n) for w, n in zip(woorden[i:i + len(naam)], naam, strict=True))
                   for i in range(len(woorden) - len(naam) + 1))


@dataclass(frozen=True)
class Landing:
    enkel: frozenset[str] = frozenset()                       # mag een groep van één zijn
    operator: dict[str, str] = field(default_factory=dict)    # element → operatorcode
    anker: dict[str, str] = field(default_factory=dict)       # waarde → het element waar ze landt
    zonder_anker: tuple[str, ...] = ()
    naam_twijfel: frozenset[str] = frozenset()                # groep van één, maar geel: de naam is geen naamwoordgroep


def _anker(f: Formulering, kandidaten: list[Formulering]) -> str:
    omvat = [k for k in kandidaten if k.start <= f.start and f.eind <= k.eind]
    if omvat:
        return min(omvat, key=lambda k: (k.eind - k.start, k.element_id)).element_id
    voor = [k for k in kandidaten if k.eind <= f.start]
    if voor:
        return max(voor, key=lambda k: (k.eind, k.element_id)).element_id
    na = [k for k in kandidaten if k.start >= f.eind]
    return min(na, key=lambda k: (k.start, k.element_id)).element_id if na else ""


def bepaal(manifest: Manifest, taal: dict[str, Taalanalyse]) -> Landing:
    enkel, twijfel, operator, per_bron = set(), set(), {}, {}
    for f in manifest.formuleringen:
        t = taal.get(f.element_id)
        if t is None:
            continue
        if code := operator_van(f):
            operator[f.element_id] = code
        elif f.jas_klasse in VERWACHT_BEGRIP and not t.zin and not is_waarde(f) and not geen_begrip(f, t):
            enkel.add(f.element_id)
            if naam_twijfel(f, t):
                twijfel.add(f.element_id)
            if f.jas_klasse in ANKERKLASSEN:
                per_bron.setdefault(f.bron_iri, []).append(f)
    anker, zonder = {}, []
    for f in manifest.formuleringen:
        if f.element_id in taal and is_waarde(f):
            if a := _anker(f, per_bron.get(f.bron_iri, [])):
                anker[f.element_id] = a
            else:
                zonder.append(f.element_id)
    return Landing(frozenset(enkel), operator, anker, tuple(sorted(zonder)), frozenset(twijfel))
