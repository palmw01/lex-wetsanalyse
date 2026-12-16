// De lijstcommando's van de werkplek (`/regelingen`, `/klassen`, `/werkgebieden`, `/connectors`, `/graaf`): de spiegel van
// `packages/bronmodel/bronmodel/lijsten.py` (`lijst.test.ts` leest die bron). graph-qa bouwt de lijst zonder model
// (`agent/lijsten.py`) en stuurt haar als `lijst`-event; de werkplek toont elke lijst op dezelfde manier: een kaartje in
// het gesprek (`LijstKaartje`) en de rijen naast het gesprek (`LijstPaneel`). Geen weergave per commando.

import { aantal } from "./aantal";
import { datumTekst } from "./datum";
import { JAS_KLASSEN } from "./jas";

/** Eén lijstcommando: de naam is het commando én de actie op de beurt. */
export interface LijstCommando {
  naam: string;
  titel: string;
  hulp: string;
  eenheid: readonly [string, string];
  /** De proefvlag waarachter het commando staat (`bronmodel.lijsten.LijstSoort.vlag`); zonder: altijd. */
  vlag?: string;
}

export const LIJST_COMMANDOS: readonly LijstCommando[] = [
  { naam: "regelingen", titel: "Regelingen in de kennisgraaf",
    hulp: "Alle regelingen in de kennisgraaf: naam, BWB-id, afkorting, artikelen en geldende versie",
    eenheid: ["regeling", "regelingen"] },
  { naam: "klassen", titel: "De JAS-klassen",
    hulp: "De dertien JAS-klassen met hun kleur, omschrijving en herkenningsvraag", eenheid: ["klasse", "klassen"] },
  { naam: "werkgebieden", titel: "Werkgebieden",
    hulp: "Alle werkgebieden met hun analysevraag, status en aantal bronnen", eenheid: ["werkgebied", "werkgebieden"] },
  { naam: "regels", titel: "Afleidingsregels",
    hulp: "De afleidingsregels over alle werkgebieden: naam, status, uitvoer en werkgebied",
    eenheid: ["regel", "regels"] },
  { naam: "connectors", titel: "Bronnen naast de wet",
    hulp: "De bronconnectors: wat ze dekken en of ze in dit gesprek aanstaan", eenheid: ["connector", "connectors"] },
  { naam: "graaf", titel: "Stand van de kennisgraaf",
    hulp: "Hoeveel regelingen, artikelen, annotatielagen en begrippenkaders de kennisgraaf heeft",
    eenheid: ["telling", "tellingen"] },
  { naam: "documenten", titel: "Documenten bij dit gesprek",
    hulp: "De eigen documenten bij dit gesprek: soort, omvang, status en afbeeldingen",
    eenheid: ["document", "documenten"], vlag: "documenten" },
];

export const LIJST_ACTIES = LIJST_COMMANDOS.map((c) => c.naam);

export interface Kenmerk { sleutel: string; label: string }
type LabelToon = "groen" | "geel" | "rood" | "neutraal" | "lint" | "gevalideerd";
/** @public Gelezen door een drift-test buiten de frontend. */
export interface RijLabel { klasse?: string; toon: LabelToon; tekst: string }
/** @public Gelezen door een drift-test buiten de frontend. */
export interface RijDoel { soort: "bron" | "werkgebied" | "document"; id: string; jci?: string }
export interface LijstRij {
  id: string; titel: string; sub: string;
  waarden: Record<string, string | number>;
  label?: RijLabel; doel?: RijDoel;
}
export interface Lijst {
  soort: string; titel: string; eenheid: readonly [string, string]; bron: string; peildatum: string;
  kenmerken: Kenmerk[]; rijen: LijstRij[]; toelichting: string;
  /** Een tweede weergave in het paneel (`bronmodel.lijsten.LijstSoort.graaf`): de hele kennisgraaf in de bestaande
   *  graafweergave (`/graaf`). Zonder: alleen de rijen. */
  graaf?: "kennisgraaf";
}

const TONEN: readonly LabelToon[] = ["groen", "geel", "rood", "neutraal", "lint", "gevalideerd"];
const isTekst = (x: unknown): x is string => typeof x === "string";
const isObject = (x: unknown): x is Record<string, unknown> => !!x && typeof x === "object" && !Array.isArray(x);

function parseWaarden(w: unknown): Record<string, string | number> {
  const waarden: Record<string, string | number> = {};
  if (isObject(w)) for (const [k, v] of Object.entries(w)) if (isTekst(v) || typeof v === "number") waarden[k] = v;
  return waarden;
}

/** Het label van een rij; zonder klasse en zonder tekst geen label. */
function parseRijLabel(l: unknown): RijLabel | undefined {
  if (!isObject(l) || !(isTekst(l.klasse) || isTekst(l.tekst))) return undefined;
  const label = { ...(isTekst(l.klasse) && l.klasse ? { klasse: l.klasse } : {}),
    toon: TONEN.includes(l.toon as LabelToon) ? l.toon as LabelToon : "neutraal", tekst: isTekst(l.tekst) ? l.tekst : "" };
  return label.klasse || label.tekst ? label : undefined;
}

function parseRijDoel(d: unknown): RijDoel | undefined {
  if (!isObject(d) || (d.soort !== "bron" && d.soort !== "werkgebied" && d.soort !== "document") || !isTekst(d.id) || !d.id)
    return undefined;
  return { soort: d.soort, id: d.id, ...(isTekst(d.jci) && d.jci ? { jci: d.jci } : {}) } as RijDoel;
}

function parseRij(x: unknown): LijstRij | undefined {
  if (!isObject(x) || !isTekst(x.id) || !isTekst(x.titel)) return undefined;
  const label = parseRijLabel(x.label);
  const doel = parseRijDoel(x.doel);
  return { id: x.id, titel: x.titel, sub: isTekst(x.sub) ? x.sub : "", waarden: parseWaarden(x.waarden),
           ...(label ? { label } : {}), ...(doel ? { doel } : {}) };
}

/** Het `lijst`-event of `Bericht.lijst`. Tolerant per rij (een rij die niet past valt weg), streng op de kop: zonder
 *  soort, titel of eenheid is er geen lijst. */
export function parseLijst(x: unknown): Lijst | undefined {
  if (!isObject(x) || !isTekst(x.soort) || !isTekst(x.titel) || !Array.isArray(x.eenheid)) return undefined;
  const [een, meer] = x.eenheid;
  if (!isTekst(een) || !isTekst(meer)) return undefined;
  const kenmerken = Array.isArray(x.kenmerken)
    ? x.kenmerken.filter((k): k is Kenmerk => isObject(k) && isTekst(k.sleutel) && isTekst(k.label)) : [];
  const rijen = Array.isArray(x.rijen) ? x.rijen.map(parseRij).filter((r): r is LijstRij => !!r) : [];
  return { soort: x.soort, titel: x.titel, eenheid: [een, meer], bron: isTekst(x.bron) ? x.bron : "",
           peildatum: isTekst(x.peildatum) ? x.peildatum : "", kenmerken: kenmerken.map(({ sleutel, label }) => ({ sleutel, label })),
           rijen, toelichting: isTekst(x.toelichting) ? x.toelichting : "",
           ...(x.graaf === "kennisgraaf" ? { graaf: "kennisgraaf" as const } : {}) };
}

/** "22 regelingen". */
export function lijstAantal(l: Lijst, n = l.rijen.length): string {
  return aantal(n, l.eenheid[0], l.eenheid[1]);
}

/** De waarde van een kenmerk zoals de werkplek hem toont: een ISO-datum voluit, een getal met punten. */
export function waardeTekst(v: string | number | undefined): string {
  if (v === undefined || v === "") return "";
  if (typeof v === "number") return v.toLocaleString("nl-NL");
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return datumTekst(v);
  const bereik = /^(\d{4}-\d{2}-\d{2}) t\/m (\d{4}-\d{2}-\d{2})$/.exec(v);
  return bereik ? `${datumTekst(bereik[1])} t/m ${datumTekst(bereik[2])}` : v;
}

/** De regel onder de titel van een rij: de kenmerken met hun label, in de volgorde van de lijst. */
export function metaRegel(l: Lijst, r: LijstRij): string {
  return l.kenmerken.map((k) => ({ k, w: waardeTekst(r.waarden[k.sleutel]) }))
    .filter(({ w }) => w).map(({ k, w }) => `${k.label}: ${w}`).join(" · ");
}

/** De rijen die bij een zoekterm passen: op titel, sub, label en elke waarde, zonder hoofdletters. */
export function filterRijen(l: Lijst, zoek: string): LijstRij[] {
  const z = zoek.trim().toLowerCase();
  if (!z) return l.rijen;
  return l.rijen.filter((r) => [r.titel, r.sub, r.label?.tekst ?? "", r.label?.klasse ?? "", ...Object.values(r.waarden).map(String)]
    .some((t) => t.toLowerCase().includes(z)));
}

/** Sorteren op een kenmerk (getallen aflopend, tekst oplopend), of op de volgorde van de lijst (`""`). Stabiel. */
export function sorteerRijen(rijen: LijstRij[], sleutel: string): LijstRij[] {
  if (!sleutel) return rijen;
  return rijen.map((r, i) => ({ r, i })).sort((a, b) => {
    const x = a.r.waarden[sleutel], y = b.r.waarden[sleutel];
    if (x === undefined || y === undefined) return x === y ? a.i - b.i : x === undefined ? 1 : -1;
    const v = typeof x === "number" && typeof y === "number" ? y - x : String(x).localeCompare(String(y), "nl");
    return v || a.i - b.i;
  }).map(({ r }) => r);
}

/** Kenmerken waarop te sorteren valt: die met een waarde in meer dan één rij die verschilt. */
export function sorteerbaar(l: Lijst): Kenmerk[] {
  return l.kenmerken.filter((k) => new Set(l.rijen.map((r) => r.waarden[k.sleutel]).filter((v) => v !== undefined)).size > 1);
}

/** Een JAS-klasse die de werkplek kent (de kleur komt uit `lib/jas.ts`); een onbekende krijgt een neutraal label. */
export function isBekendeKlasse(klasse: string | undefined): boolean {
  return !!klasse && (JAS_KLASSEN as readonly string[]).includes(klasse);
}

/** De lijst als Markdown voor de kopieerknop: kopjes en lijsten, geen tabellen. */
export function lijstAlsMarkdown(l: Lijst): string {
  const regels = [`## ${l.titel}`, "", ...l.rijen.map((r) => {
    const meta = metaRegel(l, r);
    return `- **${r.titel}**${r.sub ? ` – ${r.sub}` : ""}${r.label?.tekst ? ` (${r.label.tekst})` : ""}${meta ? `\n  ${meta}` : ""}`;
  })];
  if (l.toelichting) regels.push("", l.toelichting);
  regels.push("", `Bron: ${l.bron}${l.peildatum ? `, ${waardeTekst(l.peildatum)}` : ""}.`);
  return regels.join("\n");
}
