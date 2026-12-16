// Eén status per object (besluit gebruiker 16 dec 2026, `docs/architectuur/plan-statussen.md`). De api bepaalt de
// weergavestatus (`api/app/weergavestatus.py`) en geeft hem mee als `stand: {status, reden}`; hier staan alleen het woord
// en de toon, als kopie van de api (`api/tests/test_weergavestatus.py` bewaakt de drift, zoals bij `lib/jas.ts`). Een
// kaartje of rij toont hoogstens één status (`StandLabel`), en de reden van *Te doen* als gele regel eronder. De chips van
// een overzicht zijn *Alle* plus de statussen van de soort; ze sluiten elkaar uit en tellen op tot *Alle*.

export type Status = "te_doen" | "geaccordeerd" | "gevalideerd" | "besloten" | "afgewezen" | "vervangen";
export type StatusToon = "geel" | "groen" | "gevalideerd" | "neutraal";

/** De weergavestatus van één object, zoals de api hem geeft. `reden` alleen bij te doen. */
export interface Stand {
  status: Status;
  reden: string;
}

export const STATUS: Record<Status, { label: string; toon: StatusToon }> = {
  te_doen: { label: "Te doen", toon: "geel" },
  geaccordeerd: { label: "Geaccordeerd", toon: "groen" },
  gevalideerd: { label: "Gevalideerd", toon: "gevalideerd" },
  besloten: { label: "Besloten", toon: "groen" },
  afgewezen: { label: "Afgewezen", toon: "neutraal" },
  vervangen: { label: "Vervangen", toon: "neutraal" },
};

/** Welke statussen een soort kan hebben: de chips van zijn overzicht, in deze volgorde. */
export const STATUSSEN_PER_SOORT = {
  begrip: ["te_doen", "geaccordeerd", "gevalideerd", "vervangen"],
  regel: ["te_doen", "geaccordeerd", "gevalideerd", "afgewezen", "vervangen"],
  annotatie: ["te_doen", "geaccordeerd"],
  scenario: ["te_doen", "geaccordeerd", "gevalideerd"],
  open_punt: ["te_doen", "besloten"],
  bronselectie: ["te_doen", "geaccordeerd"],
} as const satisfies Record<string, readonly Status[]>;

export type Soort = keyof typeof STATUSSEN_PER_SOORT;

const BEKEND = new Set<string>(Object.keys(STATUS));

/** Een stand uit een antwoord, streng: een onbekende status valt weg (dan staat er geen label). */
export function parseStand(v: unknown): Stand | undefined {
  if (!v || typeof v !== "object") return undefined;
  const { status, reden } = v as { status?: unknown; reden?: unknown };
  if (typeof status !== "string" || !BEKEND.has(status)) return undefined;
  return { status: status as Status, reden: status === "te_doen" && typeof reden === "string" ? reden : "" };
}

/** Te doen met een reden: voor wat alleen een apart antwoord van de api weet (de herbeoordelingen van het kader, die de
 *  bronboom vragen), en voor een voorstel van Lex dat nog geen object is. */
export function teDoenStand(reden: string): Stand {
  return { status: "te_doen", reden };
}

/** De stand van een begrip of regel in een antwoord van Lex (`bronmodel.antwoord`): `status` is sinds 16 dec 2026 de
 *  ene status van de api, met `te_doen` als reden. Een ouder bericht droeg de opgeslagen status met losse vlaggen; die
 *  vertaling staat hier, zodat ook een oud gesprek één status toont. */
export function standUitAntwoord(item: { status: string; te_doen?: string; herbeoordelen?: boolean; gevalideerd?: boolean }): Stand | undefined {
  if (item.status === "geaccordeerd" && item.gevalideerd && !item.herbeoordelen) return { status: "gevalideerd", reden: "" };
  if (BEKEND.has(item.status) && !(item.status === "geaccordeerd" && item.herbeoordelen)) return { status: item.status as Status, reden: item.status === "te_doen" ? item.te_doen ?? "" : "" };
  if (item.status === "concept" || item.herbeoordelen) return { status: "te_doen", reden: item.herbeoordelen ? "Herbeoordelen." : "" };
  if (item.status === "geaccordeerd_als_beleidsregel") return { status: "geaccordeerd", reden: "" };
  return undefined;
}

// --- de chips van een overzicht ------------------------------------------------------------------------------------

export const ALLE = "alle" as const;
export const ALLE_LABEL = "Alle";
/** Een chip: *Alle* of één status (of een eigen weergave van een overzicht, zoals *Nog niet geannoteerd*). */
export type StatusFilter<S extends string = Status> = typeof ALLE | S;

/** De chips van een soort: *Alle*, dan zijn statussen in de vaste volgorde. */
export function statusFilters<K extends Soort>(soort: K): { waarde: StatusFilter<(typeof STATUSSEN_PER_SOORT)[K][number]>; label: string }[] {
  return [{ waarde: ALLE, label: ALLE_LABEL },
    ...STATUSSEN_PER_SOORT[soort].map((s) => ({ waarde: s, label: STATUS[s].label }))];
}

/** Een chip uit de URL; een oude waarde staat in `vroeger` (*concept* → *Te doen*), en wat niet bestaat wordt *Alle*. */
export function filterUitParam<S extends string>(filters: readonly { waarde: StatusFilter<S> }[],
  param: string | null | undefined, vroeger: Readonly<Record<string, StatusFilter<S>>> = {}): StatusFilter<S> {
  const p = param ? vroeger[param] ?? param : param;
  return filters.find((f) => f.waarde === p)?.waarde ?? ALLE;
}

/** Past een object bij een chip? Elk object heeft één status, dus de chips sluiten elkaar uit. */
export function pastBijStatus(filter: StatusFilter<string>, stand: Stand | undefined): boolean {
  return filter === ALLE || stand?.status === filter;
}

/** De tellers bij de chips: een chip telt wat hij toont, dus de statussen samen zijn *Alle*. */
export function statusTellers<S extends string, T>(filters: readonly { waarde: StatusFilter<S> }[], items: readonly T[],
  standVan: (item: T) => Stand | undefined): Record<StatusFilter<S>, number> {
  return Object.fromEntries(filters.map((f) => [f.waarde, items.filter((i) => pastBijStatus(f.waarde, standVan(i))).length])) as
    Record<StatusFilter<S>, number>;
}

/** Te doen vooraan, verder in de volgorde zoals ze kwamen. */
export function teDoenVooraan<T>(items: readonly T[], standVan: (item: T) => Stand | undefined): T[] {
  const teDoen = (i: T) => standVan(i)?.status === "te_doen";
  return [...items.filter(teDoen), ...items.filter((i) => !teDoen(i))];
}

/** Wat een overzicht van de api (`GET /v1/begrippen`, `GET /v1/regels`) over de chips terugstuurt, met dezelfde filters
 *  zonder het status- en standfilter: `per_stand` telt de weergavestatus (de chips), `per_status` de opgeslagen status
 *  (voor Lex). Een oudere api stuurt `per_stand` niet; dan staan er geen tellers. */
export interface StandTelling {
  per_status?: Partial<Record<string, number>>;
  per_stand?: Partial<Record<Status, number>>;
}

/** De chip in de querystring: op de pagina als `status`, naar de api als `stand`. *Alle* staat er niet in. */
export function zetStatusParam(p: URLSearchParams, filter: StatusFilter<string>, voor: "pagina" | "api") {
  if (filter !== ALLE) p.set(voor === "api" ? "stand" : "status", filter);
}

/** De tellers bij de chips uit het antwoord van de api: elke chip zijn eigen deel, *Alle* de som. */
export function apiTellers<S extends string>(filters: readonly { waarde: StatusFilter<S> }[],
  telling: StandTelling | null | undefined): Partial<Record<StatusFilter<S>, number>> {
  const per = telling?.per_stand as Partial<Record<string, number>> | undefined;
  if (!per) return {};
  const som = Object.values(per).reduce<number>((a, b) => a + (b ?? 0), 0);
  return Object.fromEntries(filters.map((f) => [f.waarde, f.waarde === ALLE ? som : per[f.waarde] ?? 0])) as
    Partial<Record<StatusFilter<S>, number>>;
}
