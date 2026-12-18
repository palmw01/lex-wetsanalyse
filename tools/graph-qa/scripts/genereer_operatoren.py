#!/usr/bin/env python3
"""Genereer de operatoren van de evaluator (G16 stap 2, besluit V5) uit de wetsanalyse-skill naar de api.

De bron is `.claude/skills/wetsanalyse/operatoren.json` (plan methode-gaten fase 5, deel 5a, besluit B2): per operator de
taalpatronen en de bewerking. De evaluator in de api (`api/app/regel_rekenen.py`) leest ze uit een gegenereerde kopie,
zoals de regelgaten. Wie een operator wil wijzigen, bewerkt de JSON en draait dit script; een met de hand bewerkte kopie
faalt op `--check`. `tests/poort/test_operatoren.py` toetst dat de skill (`references/afleidingsregels.md`, *Narekenen met
de operatoren*) dezelfde operatoren noemt.

Alleen de standaardbibliotheek: `tests/poort` gebruikt `genereer()` ook. `scripts/genereer_jas_klassen.py` roept dit
script mee aan, zodat de bestaande `--check` in CI het ook dekt.

De sectie `woorden` (ADR-021 §3) is het register van de vaste taal in een afleidingsregel: per woord het label en de
bewerking. Het gaat ook naar de webapp (`frontend/lib/regelWoorden.ts`), waar de terminvoer het aanbiedt;
`api/tests/test_regel_woorden_drift.py` toetst dat beide kopieën gelijk zijn.

Gebruik: python3 scripts/genereer_operatoren.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pprint
import sys
from pathlib import Path

WORTEL = Path(__file__).resolve().parents[3]
BRON = WORTEL / ".claude" / "skills" / "wetsanalyse" / "operatoren.json"
API_DOEL = WORTEL / "api" / "app" / "jas_operatoren.py"
#: Dezelfde tabel voor de begrippenketen (plan begrippen-uit-markeringen S3.4: een operator wordt een operatorbegrip).
GRAPHQA_DOEL = WORTEL / "tools" / "graph-qa" / "agent" / "jas_operatoren.py"
#: De woorden voor de terminvoer van de webapp (ADR-021 §3).
FRONTEND_DOEL = WORTEL / "frontend" / "lib" / "regelWoorden.ts"

BEWERKINGEN = ("som", "verschil", "groter_dan", "ten_minste", "kleiner_dan", "ten_hoogste", "termijn_na", "product",
               "quotient", "gelijk", "ongelijk")
VELDEN = {"bewerking", "bron", "patronen"}
#: De woorden van bijlage A van ADR-021, in deze volgorde: de api, de webapp en Lex delen precies deze codes.
WOORDEN = ("plus", "min", "maal", "gedeeld_door", "gelijk_aan", "ongelijk_aan", "groter_dan", "kleiner_dan", "ten_minste",
           "ten_hoogste", "eerder_dan", "later_dan", "na")
WOORD_VELDEN = {"label", "bewerking", "soorten_in", "soort_uit"}
#: De soorten van een waardebereik (ADR-021 bijlage A, besluit 18 dec 2026); `zelfde` als uitkomst: die van de operanden.
SOORTEN = ("waar_onwaar", "getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur", "tekst", "opsomming")

_API_FUNCTIES = '''

def normaal(tekst: str) -> str:
    """Een naam of term zoals de tabel hem vergelijkt: zonder hoofdletters en dubbele spaties."""
    return " ".join((tekst or "").casefold().split())


#: patroon → code van de operator (elk patroon hoort bij precies één operator).
PATROON = {p: code for code, o in OPERATOREN.items() for p in o["patronen"]}

#: de naam van een operatorbegrip (de code met spaties: "termijn na") → code. Een groep operatoren krijgt die naam
#: (`landing.operatornaam`), dus een geaccordeerd operatorbegrip rekent ook zonder alternatieve termen.
NAAM = {code.replace("_", " "): code for code in OPERATOREN}


#: label van een woord → code (de terminvoer en het model kiezen op het label).
WOORD_VAN_LABEL = {w["label"]: code for code, w in WOORDEN.items()}


def herken(*termen: str) -> str | None:
    """De code van de operator waarvan een taalpatroon of de naam precies een van deze termen is (naam, alternatieve
    termen), of None. Geen gedeeltelijke treffer: een operator die niet in de tabel staat, rekent de evaluator niet."""
    for t in termen:
        if (code := PATROON.get(normaal(t)) or NAAM.get(normaal(t))) is not None:
            return code
    return None
'''


def normaal(tekst: str) -> str:
    return " ".join((tekst or "").casefold().split())


def lees(bron: Path = BRON) -> dict:
    data = json.loads(bron.read_text(encoding="utf-8"))
    if tuple(data["bewerkingen"]) != BEWERKINGEN:
        raise ValueError(f"bewerkingen moeten precies {BEWERKINGEN} zijn")
    gezien: dict[str, str] = {}
    for code, o in data["operatoren"].items():
        if set(o) != VELDEN:
            raise ValueError(f"{code}: velden moeten precies {sorted(VELDEN)} zijn")
        if o["bewerking"] not in BEWERKINGEN or not o["bron"] or not o["patronen"]:
            raise ValueError(f"{code}: onbekende bewerking, of geen bron of patronen")
        for p in o["patronen"]:
            if p != normaal(p):
                raise ValueError(f"{code}: patroon {p!r} is niet genormaliseerd (kleine letters, enkele spaties)")
            if p in gezien:
                raise ValueError(f"patroon {p!r} staat bij {gezien[p]} en {code}")
            gezien[p] = code
    woorden = data.get("woorden") or {}
    if tuple(woorden) != WOORDEN:
        raise ValueError(f"woorden moeten precies {WOORDEN} zijn, in die volgorde")
    labels: set[str] = set()
    for code, w in woorden.items():
        if set(w) != WOORD_VELDEN:
            raise ValueError(f"woord {code}: velden moeten precies {sorted(WOORD_VELDEN)} zijn")
        if w["bewerking"] not in BEWERKINGEN or w["label"] != normaal(w["label"]) or not w["label"]:
            raise ValueError(f"woord {code}: onbekende bewerking, of een label dat niet genormaliseerd is")
        if (not w["soorten_in"] or len(set(w["soorten_in"])) != len(w["soorten_in"])
                or not set(w["soorten_in"]) <= set(SOORTEN) or w["soort_uit"] not in (*SOORTEN, "zelfde")):
            raise ValueError(f"woord {code}: soorten_in moeten bekende soorten zijn, zonder dubbele; soort_uit een soort "
                             "of zelfde")
        if w["label"] in labels:
            raise ValueError(f"woord {code}: label {w['label']!r} staat er twee keer")
        labels.add(w["label"])
    return {"versie": hashlib.sha256(bron.read_bytes()).hexdigest()[:12],
            "bewerkingen": dict(data["bewerkingen"]),
            "operatoren": {code: {"bewerking": o["bewerking"], "patronen": list(o["patronen"])}
                           for code, o in data["operatoren"].items()},
            "woorden": {code: {"label": w["label"], "bewerking": w["bewerking"], "soorten_in": list(w["soorten_in"]),
                               "soort_uit": w["soort_uit"]} for code, w in woorden.items()}}


def api_bron(v: dict) -> str:
    def blok(naam: str, waarde, uitleg: str) -> str:
        return f"#: {uitleg}\n{naam} = " + pprint.pformat(waarde, width=110, sort_dicts=False) + "\n\n"
    return ("# Gegenereerd uit .claude/skills/wetsanalyse/operatoren.json; niet handmatig bewerken.\n"
            "# Draai tools/graph-qa/scripts/genereer_operatoren.py.\n"
            '"""De operatoren van de evaluator (G16 stap 2): per operator de bewerking en de taalpatronen."""\n'
            "from __future__ import annotations\n\n"
            + blok("OPERATOREN_VERSIE", v["versie"], "De eerste twaalf tekens van de sha256 van de bron.")
            + blok("BEWERKINGEN", v["bewerkingen"], "bewerking → wat ze uitrekent, in woorden.")
            + blok("OPERATOREN", v["operatoren"], "code → bewerking en taalpatronen.")
            + blok("WOORDEN", v["woorden"], "De woorden van een afleidingsregel (ADR-021 §3): code → label, bewerking en "
                   "soorten (`soort_uit` `zelfde`: die van de operanden).")
              .rstrip("\n")
            + "\n" + _API_FUNCTIES)


def frontend_bron(v: dict) -> str:
    """De woorden voor de terminvoer: dezelfde codes en labels, in dezelfde volgorde."""
    regels = "\n".join(f"  {{\n    code: {json.dumps(code)},\n    label: {json.dumps(w['label'])},\n    bewerking: "
                        f"{json.dumps(w['bewerking'])},\n    soorten_in: {json.dumps(w['soorten_in'], separators=(', ', ': '))},"
                        f"\n    soort_uit: {json.dumps(w['soort_uit'])},\n  }}," for code, w in v["woorden"].items())
    codes = "".join(f"\n  | {json.dumps(c)}" for c in v["woorden"])
    operatoren = "\n".join(f"  {{\n    code: {json.dumps(code)},\n    bewerking: {json.dumps(o['bewerking'])},\n    patronen: "
                            f"{json.dumps(o['patronen'], ensure_ascii=False, separators=(', ', ': '))},\n  }},"
                            for code, o in v["operatoren"].items())
    return ("// Gegenereerd uit .claude/skills/wetsanalyse/operatoren.json; niet handmatig bewerken.\n"
            "// Draai tools/graph-qa/scripts/genereer_operatoren.py.\n"
            "// De woorden van een afleidingsregel (ADR-021 §3): vaste taal, vet in de regel, geen begrip.\n\n"
            f"export type WoordCode ={codes};\n\n"
            "export type RegelWoord = {\n  code: WoordCode;\n  label: string;\n  bewerking: string;\n"
            "  /** de waardebereiksoorten die het woord verbindt */\n  soorten_in: readonly string[];\n"
            "  /** wat eruit komt; `zelfde`: de soort van de operanden */\n  soort_uit: string;\n};\n\n"
            f"export const REGEL_WOORDEN: readonly RegelWoord[] = [\n{regels}\n];\n\n"
            "export const WOORD_LABEL: Record<WoordCode, string> = Object.fromEntries(\n"
            "  REGEL_WOORDEN.map((w) => [w.code, w.label]),\n"
            ") as Record<WoordCode, string>;\n\n"
            "// De operatoren (operatorbegrippen): een begrip waarvan de naam of een alternatieve term precies een patroon is\n"
            "// (zonder hoofdletters en dubbele spaties), of de code met spaties, rekent met deze bewerking (api\n"
            "// `jas_operatoren.herken`). De terminvoer behandelt het als een woord met dezelfde bewerking.\n\n"
            "export type RegelOperator = {\n  code: string;\n  bewerking: string;\n  patronen: readonly string[];\n};\n\n"
            f"export const REGEL_OPERATOREN: readonly RegelOperator[] = [\n{operatoren}\n];\n")


def genereer(bron: Path = BRON) -> dict[Path, str]:
    """Doelbestand → verwachte inhoud."""
    v = lees(bron)
    tekst = api_bron(v)
    return {API_DOEL: tekst, GRAPHQA_DOEL: tekst, FRONTEND_DOEL: frontend_bron(v)}


def main(argv: list[str] | None = None) -> int:
    """Schrijf de kopie, of toets haar met `--check` (exitcode 1 als ze niet bij de skill past)."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true", help="niets schrijven, alleen toetsen")
    toets = p.parse_args(argv).check
    verwacht = genereer()
    if not toets:
        for doel, inhoud in verwacht.items():
            doel.write_text(inhoud, encoding="utf-8")
        print("operatoren bijgewerkt uit de skill.")
        return 0
    oud = [d for d, inhoud in verwacht.items() if not d.exists() or d.read_text(encoding="utf-8") != inhoud]
    for doel in oud:
        print(f"{doel.relative_to(WORTEL)} loopt uit de pas met operatoren.json.", file=sys.stderr)
    print("Draai: python3 tools/graph-qa/scripts/genereer_operatoren.py" if oud
          else "operatoren komen overeen met de skill.", file=sys.stderr if oud else sys.stdout)
    return 1 if oud else 0


if __name__ == "__main__":
    raise SystemExit(main())
