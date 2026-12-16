// *Te doen* als één status in de overzichten (16 dec 2026, vraag gebruiker: "Te doen is gewoon een status, net als
// geaccordeerd"). Elk overzicht met een werkvoorraad – de annotaties, het begrippenkader, de afleidingsregels van een
// werkgebied – heeft dezelfde chips in dezelfde volgorde, *Alle · Te doen · <de statussen van de soort>*, met *Alle*
// als standaard. Wat te doen is, beslist de soort (`lib/annotatieOverzicht.ts`, `lib/begripKader.ts`,
// `lib/regelsOverzicht.ts`); hoe het heet en in welke volgorde het staat, staat alleen hier. Het kaartje draagt het
// gele label en de gele regel met wát er te doen is (`OverzichtKaart teDoen`). Zuiver, zodat vitest het zonder DOM toetst.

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

/** Past een item bij een chip? `teDoen` zegt of er iets te doen is, `status` bij welke statuschip het hoort. */
export function pastBijFilter<S extends string>(filter: TeDoenFilter<S>, item: { teDoen: boolean; status: S | S[] }): boolean {
  if (filter === ALLE) return true;
  if (filter === TE_DOEN) return item.teDoen;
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
