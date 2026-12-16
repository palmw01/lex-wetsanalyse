// Het overzicht van de afleidingsregels over werkgebieden heen (ADR-018, de zijbalk), in de vorm van het
// begrippenoverzicht (`lib/begrippenOverzicht.ts`): een leesingang die zoekt, filtert en doorklikt naar de regel in zijn
// werkgebied. Zoeken doet de api (`GET /v1/regels`); hier staan de URL-stand van de filters en de labels.
import { aantal } from "./aantal";
import { REGEL_STATUS_LABEL, type Regel, type RegelSoort, type RegelStatus } from "./regels";
import {
  TE_DOEN, filterUitParam, pastBijFilter, teDoenFilters, zetFilterParam, type TeDoenFilter, type TeDoenTelling,
} from "./teDoen";

export interface RegelOverzichtRij {
  id: string;
  werkgebied_id: string;
  werkgebied_naam: string;
  naam: string;
  uitvoer: string;
  status: RegelStatus;
  revisie: number;
  soort: RegelSoort;
  brontype: "wet" | "beleid";
  gevallen: number;
  /** De regel in het taalpatroon, afgeleid door de api. */
  regeltekst: string;
  herkomst: "lex" | "jurist" | "import";
  gewijzigd: string | null;
  /** Wat er aan een concept te doen is, als de regel zelf geladen is (in het werkgebied); het overzicht van de api kent
   *  alleen de status. */
  te_doen_zin?: string;
}

/** Met de tellers bij de chips (`TeDoenTelling`): dezelfde filters zonder het statusfilter, zodat een teller klopt met
 *  wat de chip geeft. */
export interface RegelsOverzicht extends TeDoenTelling<RegelStatus> {
  resultaten: RegelOverzichtRij[];
  totaal: number;
}

/** Dezelfde chips als de regels van een werkgebied (`KETEN_KEUZES`); de filters staan in de URL. */
export interface RegelFilters {
  q: string;
  status: KetenFilter;
  werkgebied: string;
  /** *Door mij bewerkt*: alleen regels met een revisie van jou. */
  mijn: boolean;
}

const ID = /^[A-Za-z0-9-]{1,64}$/;

/** De filters uit de URL; wat niet klopt valt weg in plaats van een fout te geven. Een oude link op *Concept* opent
 *  *Te doen*, waarin het concept opging. */
export function regelFiltersUitParams(p: URLSearchParams): RegelFilters {
  const param = p.get("status");
  const status = param === "concept" ? TE_DOEN : filterUitParam(KETEN_KEUZES, param);
  const werkgebied = p.get("werkgebied") ?? "";
  return { q: (p.get("q") ?? "").slice(0, 200), status, werkgebied: ID.test(werkgebied) ? werkgebied : "", mijn: p.get("mijn") === "1" };
}

/** De querystring voor de pagina-URL én de api: dezelfde namen, behalve *Te doen*, het werkgebied en `mijn`. */
export function regelParamsVan(f: RegelFilters, voor: "pagina" | "api"): URLSearchParams {
  const p = new URLSearchParams();
  if (f.q.trim()) p.set("q", f.q.trim());
  zetFilterParam(p, f.status, voor);
  if (f.werkgebied) p.set(voor === "api" ? "werkgebied_id" : "werkgebied", f.werkgebied);
  if (f.mijn) p.set("mijn", voor === "api" ? "true" : "1");
  return p;
}

/** Een regel van een werkgebied in de vorm van het overzicht, voor hetzelfde kaartje (`RegelOverzichtKaart`). */
export function overzichtRijVan(r: Regel, werkgebiedNaam = ""): RegelOverzichtRij {
  return {
    id: r.id, werkgebied_id: r.werkgebied_id, werkgebied_naam: werkgebiedNaam, naam: r.naam, uitvoer: r.uitvoer,
    status: r.status, revisie: r.revisie, soort: r.inhoud.soort, brontype: r.inhoud.brontype === "beleid" ? "beleid" : "wet",
    gevallen: r.inhoud.gevallen.length, regeltekst: r.regeltekst.tekst,
    herkomst: r.herkomst === "regelspecialist" ? "jurist" : r.herkomst, gewijzigd: r.gewijzigd, te_doen_zin: regelTeDoen(r),
  };
}

/** Wat er aan een geladen regel te doen is: een concept is te doen (16 dec 2026, `lib/teDoen.ts`). De zin noemt wat
 *  accorderen nog vraagt: eerst de open punten, dan wat de poort tegenhoudt. */
export function regelTeDoen(r: Pick<Regel, "status" | "herkomst" | "open_punten" | "accorderen">): string | undefined {
  if (r.status !== "concept") return undefined;
  const open = r.open_punten?.open ?? 0;
  if (open) return `Accorderen: eerst ${aantal(open, "open punt", "open punten")} besluiten.`;
  // Zonder poort in het antwoord (een onvolledige regel) noemt de zin alleen wat de status zegt.
  const reden = r.accorderen && !r.accorderen.mag ? r.accorderen.redenen[0] : "";
  if (reden) return `Accorderen: ${reden}`;
  return basisZin(r.herkomst === "lex");
}

function basisZin(vanLex: boolean): string {
  return vanLex ? "Voorstel van Lex: beoordelen en accorderen." : "Beoordelen en accorderen.";
}

/** De gele regel op het kaartje van een regel (`OverzichtKaart teDoen`): bij een concept wat de regel zelf zegt, anders
 *  (het overzicht van de api) de algemene zin. */
export function teDoenVanRij(r: Pick<RegelOverzichtRij, "status" | "herkomst" | "te_doen_zin">): string | undefined {
  if (r.status !== "concept") return undefined;
  return r.te_doen_zin ?? basisZin(r.herkomst === "lex");
}

/** De chips van de regels in een werkgebied (`lib/teDoen.ts`): *Alle · Te doen*, dan de statussen. Een concept is altijd
 *  te doen, dus *Concept* heeft geen eigen chip. */
type KetenStatus = Exclude<RegelStatus, "concept">;
export type KetenFilter = TeDoenFilter<KetenStatus>;
export const KETEN_KEUZES = teDoenFilters<KetenStatus>(
  (["geaccordeerd", "geaccordeerd_als_beleidsregel", "afgewezen", "vervangen"] as const).map((s) => ({
    waarde: s, label: s === "geaccordeerd_als_beleidsregel" ? "Beleidsregel" : REGEL_STATUS_LABEL[s],
  })),
);

/** Past de regel bij de chip en de zoekterm (naam, uitvoer, regeltekst; woord voor woord)? */
export function regelPast(r: Pick<Regel, "status" | "naam" | "uitvoer" | "regeltekst">, filter: KetenFilter, term: string): boolean {
  const hooiberg = [r.naam, r.uitvoer, r.regeltekst.tekst].join(" ").toLowerCase();
  const woorden = term.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return woorden.every((w) => hooiberg.includes(w))
    && pastBijFilter<RegelStatus>(filter, { teDoen: r.status === "concept", status: r.status });
}
