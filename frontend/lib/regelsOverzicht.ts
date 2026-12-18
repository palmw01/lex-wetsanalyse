// Het overzicht van de afleidingsregels over werkgebieden heen (ADR-018, de zijbalk), in de vorm van het
// begrippenoverzicht (`lib/begrippenOverzicht.ts`): een leesingang die zoekt, filtert en doorklikt naar de regel in zijn
// werkgebied. Zoeken doet de api (`GET /v1/regels`); hier staan de URL-stand van de filters en de labels.
import { uitvoerNaam, type Regel, type RegelSoort, type RegelStatus } from "./regels";
import {
  ALLE, filterUitParam, parseStand, pastBijStatus, statusFilters, zetStatusParam, type Stand, type StandTelling, type StatusFilter,
} from "./status";

export interface RegelOverzichtRij {
  id: string;
  werkgebied_id: string;
  werkgebied_naam: string;
  naam: string;
  uitvoer: string;
  status: RegelStatus;
  revisie: number;
  soort: RegelSoort;
  gevallen: number;
  /** De regel in het taalpatroon, afgeleid door de api. */
  regeltekst: string;
  herkomst: "lex" | "jurist" | "import";
  gewijzigd: string | null;
  /** De ene status op het scherm, met de reden als er iets te doen is (`lib/status.ts`); de api bepaalt hem. */
  stand?: Stand;
}

/** Met de tellers bij de chips (`StandTelling`): dezelfde filters zonder het statusfilter, zodat een teller klopt met
 *  wat de chip geeft. */
export interface RegelsOverzicht extends StandTelling {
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
  const status = filterUitParam(KETEN_KEUZES, param, VROEGER);
  const werkgebied = p.get("werkgebied") ?? "";
  return { q: (p.get("q") ?? "").slice(0, 200), status, werkgebied: ID.test(werkgebied) ? werkgebied : "", mijn: p.get("mijn") === "1" };
}

/** Oude links: *Concept* ging op in *Te doen*, *Beleidsregel* is een kenmerk van een geaccordeerde regel. */
const VROEGER: Record<string, KetenFilter> = { concept: "te_doen", geaccordeerd_als_beleidsregel: "geaccordeerd" };

/** De querystring voor de pagina-URL én de api: de chip heet naar de api `stand`, het werkgebied `werkgebied_id`. */
export function regelParamsVan(f: RegelFilters, voor: "pagina" | "api"): URLSearchParams {
  const p = new URLSearchParams();
  if (f.q.trim()) p.set("q", f.q.trim());
  zetStatusParam(p, f.status, voor);
  if (f.werkgebied) p.set(voor === "api" ? "werkgebied_id" : "werkgebied", f.werkgebied);
  if (f.mijn) p.set("mijn", voor === "api" ? "true" : "1");
  return p;
}

/** Een regel van een werkgebied in de vorm van het overzicht, voor hetzelfde kaartje (`RegelOverzichtKaart`). */
export function overzichtRijVan(r: Regel, werkgebiedNaam = ""): RegelOverzichtRij {
  return {
    id: r.id, werkgebied_id: r.werkgebied_id, werkgebied_naam: werkgebiedNaam, naam: r.naam, uitvoer: uitvoerNaam(r),
    status: r.status, revisie: r.revisie, soort: r.inhoud.soort,
    gevallen: r.inhoud.gevallen.length, regeltekst: r.regeltekst.tekst,
    herkomst: r.herkomst, gewijzigd: r.gewijzigd, stand: parseStand(r.stand),
  };
}

/** De chips van de regels, in het werkgebied en in het overzicht (`lib/status.ts`): *Alle* en de statussen van een regel.
 *  Een concept is Te doen; *Beleidsregel* is een kenmerk in de ondertitel, geen chip. */
export const KETEN_KEUZES = statusFilters("regel");
export type KetenFilter = StatusFilter<(typeof KETEN_KEUZES)[number]["waarde"]>;

/** Past de regel bij de chip en de zoekterm (naam, uitvoer, regeltekst; woord voor woord)? */
export function regelPast(r: Pick<Regel, "stand" | "naam" | "relaties" | "regeltekst">, filter: KetenFilter, term: string): boolean {
  const hooiberg = [r.naam, uitvoerNaam(r), r.regeltekst.tekst].join(" ").toLowerCase();
  const woorden = term.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return woorden.every((w) => hooiberg.includes(w))
    && pastBijStatus(filter, parseStand(r.stand));
}

/** De lege toestand van de regels van een werkgebied: niets te doen, niets bij deze keuze, of nog geen regels. */
/** De ene regel inhoud op een regelkaartje (zoals de definitie op de begripskaart): de hoofdzin, de eerste regel van de
 *  regeltekst, zonder de voorwaarden eronder en hun opsommingstekens; ingekort als hij lang is. */
export function regelKaartTekst(tekst: string, n = 220): string {
  const eerste = (tekst ?? "").split("\n").map((r) => r.trim()).find(Boolean) ?? "";
  const t = eerste.replace(/^[-*•]\s+/, "").replace(/\s+/g, " ");
  return t.length <= n ? t : `${t.slice(0, n).trimEnd()}…`;
}

export function legeKetenTekst(filter: KetenFilter, term: string): string {
  const zoekt = term.trim() !== "";
  if (filter === ALLE && !zoekt) return "Nog geen afleidingsregels. Vraag Lex in het gesprek om ze voor te stellen.";
  if (filter === "te_doen" && !zoekt) return "Niets te doen: elke regel is beoordeeld.";
  return "Geen afleidingsregels bij deze keuze.";
}
