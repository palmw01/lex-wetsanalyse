// De voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6): de spiegel van `api/app/regel_voorstellen_contracts.py`
// en de rekenkern van `components/regels/RegelVoorstellen.tsx`. Lex stelt voor, de jurist maakt de regel (*Regel maken*)
// of zegt *Niet nu*; Lex schrijft geen regel.

import { aantal } from "@/lib/aantal";

export type RegelVoorstelSoort = "rekenregel" | "beslisregel" | "specialisatie";

export interface RegelVoorstel {
  id: string;
  werkgebied_id: string;
  sleutel: string;
  uitvoer: string;
  uitvoer_begrip_id: string;
  soort: RegelVoorstelSoort;
  waarom: string;
  element_ids: string[];
  /** Het concept in contract v2 (`RegelInhoud`): soort, uitvoer, lidwoord, gevallen. De api vult het bij *Regel maken*. */
  concept: { gevallen?: unknown[]; lidwoord?: string; [k: string]: unknown };
  /** De invoerbegrippen uit het regelskelet; ook wat de gevallen nog niet noemen (contract v2 kent geen invoerveld). */
  invoer: { begrip_id: string; naam: string }[];
  ontbreekt: string[];
  signalen: string[];
  /** Zonder uitvoerbegrip kan de regel nog niet gemaakt worden. */
  kan_maken: boolean;
  status: "open" | "niet_nu" | "overgenomen";
  reden: string;
  regel_id: string | null;
  gemaakt: string;
  gewijzigd: string;
}

export interface RegelVoorstelOvername {
  voorstel: RegelVoorstel;
  regel: { id: string; [k: string]: unknown };
  concept_overgenomen: boolean;
  melding: string;
}

const SOORT: Record<RegelVoorstelSoort, string> = {
  rekenregel: "rekenregel", beslisregel: "beslisregel", specialisatie: "specialisatie",
};

/** De naam op het kaartje: de regel die het wordt ("bepalen termijnbedrag", ADR-021 §1). */
export function voorstelTitel(v: Pick<RegelVoorstel, "uitvoer">): string {
  return `bepalen ${v.uitvoer}`;
}

/** De regel onder de titel: soort, aantal gevallen en passages. */
export function voorstelSub(v: Pick<RegelVoorstel, "soort" | "concept" | "element_ids">): string {
  const gevallen = Array.isArray(v.concept?.gevallen) ? v.concept.gevallen.length : 0;
  return [SOORT[v.soort] ?? v.soort, gevallen > 1 ? aantal(gevallen, "geval", "gevallen") : "",
    aantal(v.element_ids.length, "passage", "passages")].filter(Boolean).join(" · ");
}

/** De gele regel van *Te doen*: wat de jurist met het kaartje doet, of wat er eerst moet. */
export function voorstelReden(v: Pick<RegelVoorstel, "kan_maken" | "ontbreekt">): string {
  if (!v.kan_maken) return "Voorstel van Lex: maak eerst het begrip van de uitvoer op Begrippen.";
  if (v.ontbreekt.length) return `Voorstel van Lex: ${aantal(v.ontbreekt.length, "begrip ontbreekt", "begrippen ontbreken")} nog.`;
  return "Voorstel van Lex: maak de regel of leg het weg.";
}

/** Na *Regel maken*: wat de jurist moet weten, of niets als het concept er helemaal in kwam. */
export function overnameMelding(o: Pick<RegelVoorstelOvername, "concept_overgenomen" | "melding">): string | null {
  return o.concept_overgenomen ? null : o.melding || "De regel is gemaakt zonder het concept van Lex.";
}

/** De invoer op het kaartje: de namen, in de volgorde van het skelet, zonder dubbele. */
export function invoerTekst(v: Pick<RegelVoorstel, "invoer">): string {
  return [...new Set((v.invoer ?? []).map((i) => i.naam.trim()).filter(Boolean))].join(" · ");
}
