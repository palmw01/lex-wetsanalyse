// *Te doen* als één status in de overzichten (16 dec 2026, vraag gebruiker: "Te doen is gewoon een status, net als
// geaccordeerd"). Elk overzicht met een werkvoorraad – de annotaties, het begrippenkader, de afleidingsregels van een
// werkgebied – heeft dezelfde chips in dezelfde volgorde, *Alle · Te doen · <de statussen van de soort>*, met *Alle*
// als standaard. Wat te doen is, beslist de soort (`lib/annotatieOverzicht.ts`, `lib/begripKader.ts`,
// `lib/regelsOverzicht.ts`); hoe het heet en in welke volgorde het staat, staat alleen hier. Het kaartje draagt het
// gele label en de gele regel met wát er te doen is (`OverzichtKaart teDoen`). Zuiver, zodat vitest het zonder DOM toetst.
//
// **Te doen sluit de statussen uit** (16 dec 2026, melding gebruiker: "een kaartje heeft één status"). Wat te doen is,
// draagt alleen het label *Te doen* (geen *Geaccordeerd* of *Concept* ernaast) en telt alleen bij de chip *Te doen*;
// een statuschip toont wat níet te doen is. Zo zijn de chips samen *Alle*. De gele regel zegt waarom het te doen is.

export const ALLE = "alle" as const;
export const TE_DOEN = "te_doen" as const;
export type TeDoenFilter<S extends string> = typeof ALLE | typeof TE_DOEN | S;

export const ALLE_LABEL = "Alle";
export const TE_DOEN_LABEL = "Te doen";

/** De chips van een overzicht: *Alle*, *Te doen*, dan de statussen van de soort in hun eigen volgorde. */
export function teDoenFilters<S extends string>(statussen: readonly { waarde: S; label: string }[]):
  { waarde: TeDoenFilter<S>; label: string }[] {
  return [{ waarde: ALLE, label: ALLE_LABEL }, { waarde: TE_DOEN, label: TE_DOEN_LABEL }, ...statussen];
}

/** Een filter uit de URL; wat niet bestaat wordt *Alle*. */
export function filterUitParam<S extends string>(filters: readonly { waarde: TeDoenFilter<S> }[],
  param: string | null | undefined): TeDoenFilter<S> {
  return filters.find((f) => f.waarde === param)?.waarde ?? ALLE;
}

/** Past een item bij een chip? `teDoen` zegt of er iets te doen is, `status` bij welke statuschip het hoort. Wat te doen
 *  is, past alleen bij *Alle* en *Te doen*: de chips sluiten elkaar uit. */
export function pastBijFilter<S extends string>(filter: TeDoenFilter<S>, item: { teDoen: boolean; status: S | S[] }): boolean {
  if (filter === ALLE) return true;
  if (filter === TE_DOEN) return item.teDoen;
  if (item.teDoen) return false;
  return Array.isArray(item.status) ? item.status.includes(filter) : item.status === filter;
}

/** De tellers bij de chips: een chip telt wat hij toont. */
export function teDoenTellers<S extends string, T>(filters: readonly { waarde: TeDoenFilter<S> }[], items: readonly T[],
  past: (filter: TeDoenFilter<S>, item: T) => boolean): Record<TeDoenFilter<S>, number> {
  return Object.fromEntries(filters.map((f) => [f.waarde, items.filter((i) => past(f.waarde, i)).length])) as
    Record<TeDoenFilter<S>, number>;
}

/** Te doen vooraan, verder in de volgorde zoals ze kwamen. */
export function teDoenVooraan<T>(items: readonly T[], teDoen: (item: T) => boolean): T[] {
  return [...items.filter(teDoen), ...items.filter((i) => !teDoen(i))];
}

/** Wat een overzicht van de api (`GET /v1/begrippen`, `GET /v1/regels`) over de chips terugstuurt, met dezelfde filters
 *  zonder het statusfilter: `per_status` telt de status zelf (voor Lex), `per_chip` de chips, die elkaar uitsluiten (wat
 *  te doen is telt alleen bij te doen). Een oudere api stuurt `per_chip` niet; dan staan er geen tellers. */
export interface TeDoenTelling<S extends string> {
  per_status?: Partial<Record<S, number>>;
  per_chip?: Partial<Record<TeDoenFilter<S>, number>>;
}

/** De chip in de querystring: op de pagina als `status` (ook *Te doen*); naar de api *Te doen* als `te_doen=true` en een
 *  status met `te_doen=false`, want wat te doen is hoort niet ook bij zijn status. *Alle* staat er niet in. */
export function zetFilterParam<S extends string>(p: URLSearchParams, filter: TeDoenFilter<S>, voor: "pagina" | "api") {
  if (filter === ALLE) return;
  if (voor === "pagina") p.set("status", filter);
  else if (filter === TE_DOEN) p.set(TE_DOEN, "true");
  else {
    p.set("status", filter);
    p.set(TE_DOEN, "false");
  }
}

/** De tellers bij de chips uit het antwoord van de api: elke chip telt zijn eigen deel, *Alle* is de som. Een status zonder
 *  eigen chip telt bij *Alle* mee. Zonder `per_chip` geen tellers. */
export function apiTellers<S extends string>(filters: readonly { waarde: TeDoenFilter<S> }[],
  telling: TeDoenTelling<S> | null | undefined): Partial<Record<TeDoenFilter<S>, number>> {
  const per = telling?.per_chip;
  if (!per) return {};
  const som = (Object.values(per) as (number | undefined)[]).reduce<number>((a, b) => a + (b ?? 0), 0);
  return Object.fromEntries(filters.map((f) => [f.waarde, f.waarde === ALLE ? som : per[f.waarde] ?? 0])) as
    Partial<Record<TeDoenFilter<S>, number>>;
}
