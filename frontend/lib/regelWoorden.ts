// Gegenereerd uit .claude/skills/wetsanalyse/operatoren.json; niet handmatig bewerken.
// Draai tools/graph-qa/scripts/genereer_operatoren.py.
// De woorden van een afleidingsregel (ADR-021 §3): vaste taal, vet in de regel, geen begrip.

export type WoordCode =
  | "plus"
  | "min"
  | "maal"
  | "gedeeld_door"
  | "gelijk_aan"
  | "ongelijk_aan"
  | "groter_dan"
  | "kleiner_dan"
  | "ten_minste"
  | "ten_hoogste"
  | "eerder_dan"
  | "later_dan"
  | "na";

export type RegelWoord = { code: WoordCode; label: string; bewerking: string };

export const REGEL_WOORDEN: readonly RegelWoord[] = [
  { code: "plus", label: "plus", bewerking: "som" },
  { code: "min", label: "min", bewerking: "verschil" },
  { code: "maal", label: "maal", bewerking: "product" },
  { code: "gedeeld_door", label: "gedeeld door", bewerking: "quotient" },
  { code: "gelijk_aan", label: "gelijk aan", bewerking: "gelijk" },
  { code: "ongelijk_aan", label: "ongelijk aan", bewerking: "ongelijk" },
  { code: "groter_dan", label: "groter dan", bewerking: "groter_dan" },
  { code: "kleiner_dan", label: "kleiner dan", bewerking: "kleiner_dan" },
  { code: "ten_minste", label: "groter of gelijk aan", bewerking: "ten_minste" },
  { code: "ten_hoogste", label: "kleiner of gelijk aan", bewerking: "ten_hoogste" },
  { code: "eerder_dan", label: "eerder dan", bewerking: "kleiner_dan" },
  { code: "later_dan", label: "later dan", bewerking: "groter_dan" },
  { code: "na", label: "na", bewerking: "termijn_na" },
];

export const WOORD_LABEL: Record<WoordCode, string> = Object.fromEntries(
  REGEL_WOORDEN.map((w) => [w.code, w.label]),
) as Record<WoordCode, string>;
