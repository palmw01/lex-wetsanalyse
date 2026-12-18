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

export type RegelWoord = {
  code: WoordCode;
  label: string;
  bewerking: string;
  /** de waardebereiksoorten die het woord verbindt */
  soorten_in: readonly string[];
  /** wat eruit komt; `zelfde`: de soort van de operanden */
  soort_uit: string;
};

export const REGEL_WOORDEN: readonly RegelWoord[] = [
  {
    code: "plus",
    label: "plus",
    bewerking: "som",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "duur", "datum"],
    soort_uit: "zelfde",
  },
  {
    code: "min",
    label: "min",
    bewerking: "verschil",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "duur", "datum"],
    soort_uit: "zelfde",
  },
  {
    code: "maal",
    label: "maal",
    bewerking: "product",
    soorten_in: ["getal", "bedrag", "aantal", "percentage"],
    soort_uit: "zelfde",
  },
  {
    code: "gedeeld_door",
    label: "gedeeld door",
    bewerking: "quotient",
    soorten_in: ["getal", "bedrag", "aantal", "percentage"],
    soort_uit: "zelfde",
  },
  {
    code: "gelijk_aan",
    label: "gelijk aan",
    bewerking: "gelijk",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur", "waar_onwaar", "opsomming", "tekst"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "ongelijk_aan",
    label: "ongelijk aan",
    bewerking: "ongelijk",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur", "waar_onwaar", "opsomming", "tekst"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "groter_dan",
    label: "groter dan",
    bewerking: "groter_dan",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "kleiner_dan",
    label: "kleiner dan",
    bewerking: "kleiner_dan",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "ten_minste",
    label: "groter of gelijk aan",
    bewerking: "ten_minste",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "ten_hoogste",
    label: "kleiner of gelijk aan",
    bewerking: "ten_hoogste",
    soorten_in: ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "eerder_dan",
    label: "eerder dan",
    bewerking: "kleiner_dan",
    soorten_in: ["datum", "tijdstip"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "later_dan",
    label: "later dan",
    bewerking: "groter_dan",
    soorten_in: ["datum", "tijdstip"],
    soort_uit: "waar_onwaar",
  },
  {
    code: "na",
    label: "na",
    bewerking: "termijn_na",
    soorten_in: ["datum", "duur"],
    soort_uit: "datum",
  },
];

export const WOORD_LABEL: Record<WoordCode, string> = Object.fromEntries(
  REGEL_WOORDEN.map((w) => [w.code, w.label]),
) as Record<WoordCode, string>;

// De operatoren (operatorbegrippen): een begrip waarvan de naam of een alternatieve term precies een patroon is
// (zonder hoofdletters en dubbele spaties), of de code met spaties, rekent met deze bewerking (api
// `jas_operatoren.herken`). De terminvoer behandelt het als een woord met dezelfde bewerking.

export type RegelOperator = {
  code: string;
  bewerking: string;
  patronen: readonly string[];
};

export const REGEL_OPERATOREN: readonly RegelOperator[] = [
  {
    code: "som",
    bewerking: "som",
    patronen: ["vermeerderd met", "verhoogd met", "het gezamenlijke bedrag van", "opgeteld bij", "plus"],
  },
  {
    code: "verschil",
    bewerking: "verschil",
    patronen: ["verminderd met", "na aftrek van", "min"],
  },
  {
    code: "meer_dan",
    bewerking: "groter_dan",
    patronen: ["meer bedraagt dan", "groter is dan", "hoger is dan", "meer dan", "groter dan", "hoger dan"],
  },
  {
    code: "ten_minste",
    bewerking: "ten_minste",
    patronen: ["ten minste bedraagt", "ten minste", "tenminste", "minimaal", "niet minder dan"],
  },
  {
    code: "minder_dan",
    bewerking: "kleiner_dan",
    patronen: ["minder bedraagt dan", "kleiner is dan", "lager is dan", "minder dan", "kleiner dan", "lager dan"],
  },
  {
    code: "ten_hoogste",
    bewerking: "ten_hoogste",
    patronen: ["ten hoogste bedraagt", "ten hoogste", "maximaal", "niet meer dan"],
  },
  {
    code: "termijn_na",
    bewerking: "termijn_na",
    patronen: ["na", "later"],
  },
];
