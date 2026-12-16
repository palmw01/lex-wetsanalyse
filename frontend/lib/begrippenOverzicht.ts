// Het overzicht van de begrippen over werkgebieden heen (spoor D, fase F4). Een leesingang: zoeken,
// filteren en doorklikken naar de kaart in zijn werkgebied. Wat er gezocht wordt, doet de api
// (`GET /v1/begrippen`); hier staan de URL-stand van de filters en de labels.
import { ALLE, filterUitParam, teDoenFilters, zetFilterParam, type TeDoenFilter, type TeDoenTelling } from "./teDoen";
import type { BegripStatus } from "./types";
import { begripPad, generiekPad } from "./werkgebiedPaden";

export interface BegripOverzichtRij {
  id: string;
  iri: string;
  /** Leeg bij een generiek begrip (ADR-006). */
  werkgebied_id: string | null;
  werkgebied_naam: string;
  kader?: "generiek" | "werkgebied";
  gebruikt_in?: number;
  naam: string;
  alternatieve_termen: string[];
  status: BegripStatus;
  revisie: number;
  definitie: string;
  definitie_herkomst: string | null;
  vervangen_door: { begrip_id: string; naam: string } | null;
  aantal_dragend: number;
  /** Geaccordeerd, maar zoveel dragende passages veranderden sindsdien (een oudere api stuurt het niet). */
  herbeoordelen?: number;
  geaccordeerd_op: string | null;
  gewijzigd: string;
}

/** Met de tellers bij de chips (`TeDoenTelling`): dezelfde filters zonder het statusfilter. */
export interface BegrippenOverzicht extends TeDoenTelling<BegripStatus> {
  resultaten: BegripOverzichtRij[];
  totaal: number;
  volgende_offset: number | null;
}

export const BEGRIP_STATUSSEN: BegripStatus[] = ["geaccordeerd", "concept", "vervangen"];

export const BEGRIP_STATUS_LABEL: Record<BegripStatus, string> = {
  concept: "Concept",
  geaccordeerd: "Geaccordeerd",
  vervangen: "Vervangen",
};

/** De chips van het overzicht (`lib/teDoen.ts`): *Alle · Te doen*, dan de statussen. Te doen is een begrip om te
 *  herbeoordelen; dat beslist de api (`te_doen`). */
export const BEGRIP_KEUZES = teDoenFilters<BegripStatus>(BEGRIP_STATUSSEN.map((s) => ({ waarde: s, label: BEGRIP_STATUS_LABEL[s] })));
export type BegripFilter = TeDoenFilter<BegripStatus>;

/** Eén chip, zoals de filterknoppen van de andere overzichten (`OverzichtBalk`). */
export interface OverzichtFilters {
  q: string;
  status: BegripFilter;
  werkgebied: string;
  /** Alleen de generieke begrippen (ADR-006). */
  generiek: boolean;
  /** *Door mij bewerkt*: alleen begrippen met een revisie van jou (de api, `mijn`). */
  mijn: boolean;
}

const ID = /^[A-Za-z0-9-]{1,64}$/;

/** De filters uit de URL; wat niet klopt valt weg in plaats van een fout te geven. Een oude URL met meer
 *  statussen leest als de eerste geldige. */
export function filtersUitParams(p: URLSearchParams): OverzichtFilters {
  const status = p.getAll("status").map((s) => filterUitParam(BEGRIP_KEUZES, s)).find((s) => s !== ALLE) ?? ALLE;
  const werkgebied = p.get("werkgebied") ?? "";
  return { q: (p.get("q") ?? "").slice(0, 200), status, werkgebied: ID.test(werkgebied) ? werkgebied : "",
    generiek: p.get("kader") === "generiek", mijn: p.get("mijn") === "1" };
}

/** De querystring voor de pagina-URL én de api – dezelfde namen, behalve *Te doen*, het werkgebied en `mijn`. */
export function paramsVan(f: OverzichtFilters, voor: "pagina" | "api"): URLSearchParams {
  const p = new URLSearchParams();
  if (f.q.trim()) p.set("q", f.q.trim());
  zetFilterParam(p, f.status, voor);
  if (f.werkgebied) p.set(voor === "api" ? "werkgebied_id" : "werkgebied", f.werkgebied);
  if (f.generiek) p.set("kader", "generiek");
  if (f.mijn) p.set("mijn", voor === "api" ? "true" : "1");
  return p;
}

/** Waar een klik op een begrip heen gaat: zijn eigen pagina (spoor G3). */
export function kaartUrl(werkgebiedId: string | null, begripId: string): string {
  return werkgebiedId ? begripPad(werkgebiedId, begripId) : generiekPad(begripId);
}

export function kort(tekst: string, n = 220): string {
  const t = tekst.replace(/\s+/g, " ").trim();
  return t.length <= n ? t : `${t.slice(0, n).trimEnd()}…`;
}
