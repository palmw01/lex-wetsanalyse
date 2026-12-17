/** Een reeks termen: de bouwstenen van een regel (afleidingsregels terug naar de basis, 18 dec 2026).
 *
 *  Een regel verwijst alleen naar begrippen, vaste taal en waarden; vrije tekst wordt nooit een term. De invoer is
 *  `TermInvoer` (`components/ui/TermInvoer.tsx`): de jurist typt `/` en kiest uit wat de aanroeper als keuzes meegeeft,
 *  of typt een waarde en bevestigt die met Enter. Alles wat hier staat is pure logica: wat bij een zoekterm past, in welke
 *  volgorde, wat een keuze met de reeks doet en wat Backspace verwijdert. */

/** Eén term van een regel. Een begrip wijst naar zijn id (de naam kan veranderen), een woord is vaste taal (een operator),
 *  een waarde is een getal, datum, duur, `onbekend` of een waarde uit een waardebereik. */
export type Term =
  | { soort: "begrip"; begrip_id: string }
  | { soort: "woord"; woord: string }
  | { soort: "waarde"; waarde: string };

export type TermSoort = Term["soort"];

/** Eén keuze in het menu: een term met wat de invoer toont. `hulp` is een korte toelichting (de definitie, het bereik). */
export type TermKeuze =
  | { soort: "begrip"; begrip_id: string; naam: string; hulp?: string }
  | { soort: "woord"; woord: string; hulp?: string }
  | { soort: "waarde"; waarde: string; hulp?: string };

/** De groepen van het menu, in hun vaste volgorde. */
export const TERM_GROEPEN: readonly { soort: TermSoort; titel: string }[] = [
  { soort: "begrip", titel: "Begrippen" },
  { soort: "woord", titel: "Woorden" },
  { soort: "waarde", titel: "Waarden" },
];

/** De vaste taal die een regel kent: rekenen, vergelijken en combineren. Een aanroeper mag een eigen lijst meegeven. */
export const OPERATOR_WOORDEN: readonly string[] = [
  "plus", "min", "maal", "gedeeld door",
  "gelijk aan", "ongelijk aan", "kleiner dan", "kleiner of gelijk aan", "groter dan", "groter of gelijk aan",
  "en", "of", "niet",
];

/** De woorden als keuzes. */
export function woordKeuzes(woorden: readonly string[] = OPERATOR_WOORDEN): TermKeuze[] {
  return woorden.map((woord) => ({ soort: "woord", woord }));
}

/** Wat een keuze of term toont. Een begrip zonder bekende naam (verwijderd, nog niet geladen) heet "onbekend begrip". */
export function termTekst(t: Term | TermKeuze, keuzes: readonly TermKeuze[] = []): string {
  if (t.soort === "woord") return t.woord;
  if (t.soort === "waarde") return t.waarde;
  if ("naam" in t) return t.naam;
  const k = keuzes.find((x) => x.soort === "begrip" && x.begrip_id === t.begrip_id);
  return k && k.soort === "begrip" ? k.naam : "onbekend begrip";
}

/** De term van een keuze: alleen de verwijzing, zonder wat de invoer toont. */
export function termVan(k: TermKeuze): Term {
  if (k.soort === "begrip") return { soort: "begrip", begrip_id: k.begrip_id };
  if (k.soort === "woord") return { soort: "woord", woord: k.woord };
  return { soort: "waarde", waarde: k.waarde };
}

/** Een vaste sleutel voor een keuze of term, uniek binnen zijn soort. */
export function termSleutel(t: Term | TermKeuze): string {
  return t.soort === "begrip" ? `begrip:${t.begrip_id}` : t.soort === "woord" ? `woord:${t.woord}` : `waarde:${t.waarde}`;
}

const DUUR_EENHEDEN = "dag|dagen|week|weken|maand|maanden|kwartaal|kwartalen|jaar|jaren";
const WAARDE_VORMEN: readonly RegExp[] = [
  /^onbekend$/i,
  // Een getal, met desgewenst een teken, decimalen, een procent of een euroteken ervoor.
  /^(€\s?)?-?\d+([.,]\d+)?\s?%?$/,
  // Een datum: dd-mm-jjjj of jjjj-mm-dd.
  /^(\d{1,2}-\d{1,2}-\d{4}|\d{4}-\d{2}-\d{2})$/,
  new RegExp(`^\\d+\\s(${DUUR_EENHEDEN})$`, "i"),
];

/** De waarde die de gebruiker zelf typt, of `null` als de tekst geen waarde is: een getal (`12`, `-3,5`, `21%`, `€ 100`),
 *  een datum (`1-1-2027`, `2027-01-01`), een duur (`6 weken`) of `onbekend`. Vrije tekst is geen waarde. */
export function herkenWaarde(tekst: string): string | null {
  const t = tekst.trim().replaceAll(/\s+/g, " ");
  if (!t) return null;
  if (!WAARDE_VORMEN.some((re) => re.test(t))) return null;
  return /^onbekend$/i.test(t) ? "onbekend" : t;
}

/** De zoekterm van het menu: de tekst na de laatste `/` in het veld, of `null` als er geen `/` staat (dan is het menu dicht).
 *  `voor` is wat ervoor staat; dat blijft in het veld als de gebruiker kiest. */
export function zoekVan(tekst: string): { zoek: string; voor: string } | null {
  const i = tekst.lastIndexOf("/");
  if (i < 0) return null;
  return { zoek: tekst.slice(i + 1).trimStart(), voor: tekst.slice(0, i).trimEnd() };
}

/** Hoe goed een tekst bij de zoekterm past: 0 exact, 1 begint ermee, 2 een woord begint ermee, 3 komt erin voor, 4 alleen
 *  in de hulp, `null` niet. Hoofdletters tellen niet. */
export function treffer(tekst: string, zoek: string, hulp = ""): number | null {
  const z = zoek.trim().toLowerCase();
  if (!z) return 1;
  const t = tekst.toLowerCase();
  if (t === z) return 0;
  if (t.startsWith(z)) return 1;
  if (t.split(/[\s-]+/).some((w) => w.startsWith(z))) return 2;
  if (t.includes(z)) return 3;
  return hulp.toLowerCase().includes(z) ? 4 : null;
}

/** Eén regel van het menu. `getypt`: de waarde die de gebruiker zelf typte, nog niet een van de keuzes. */
export interface TermOptie {
  keuze: TermKeuze;
  groep: TermSoort;
  getypt?: boolean;
}

/** Het menu bij een zoekterm: per groep (begrippen, woorden, waarden) de keuzes die passen, de beste eerst, bij gelijke
 *  treffer in de volgorde van de aanroeper. Is de zoekterm zelf een waarde die nog niet tussen de keuzes staat, dan staat
 *  die bovenaan de waarden. `beste` is de regel die Enter kiest: de beste treffer over alle groepen, bij gelijke treffer de
 *  eerste (`-1` als het menu leeg is). Bij een lege zoekterm staat alles er, in de volgorde van de aanroeper. */
export function termOpties(zoek: string, keuzes: readonly TermKeuze[]): { opties: TermOptie[]; beste: number } {
  const opties: TermOptie[] = [];
  const scores: number[] = [];
  const typt = herkenWaarde(zoek);
  for (const { soort } of TERM_GROEPEN) {
    const groep = keuzes
      .map((keuze, volgorde) => ({ keuze, volgorde, score: keuze.soort === soort ? treffer(termTekst(keuze), zoek, keuze.hulp) : null }))
      .filter((x): x is { keuze: TermKeuze; volgorde: number; score: number } => x.score != null)
      .sort((a, b) => a.score - b.score || a.volgorde - b.volgorde);
    if (soort === "waarde" && typt && !groep.some((x) => x.score === 0)) {
      opties.push({ keuze: { soort: "waarde", waarde: typt, hulp: "zelf getypt" }, groep: "waarde", getypt: true });
      scores.push(0);
    }
    for (const x of groep) { opties.push({ keuze: x.keuze, groep: soort }); scores.push(x.score); }
  }
  const beste = scores.length ? scores.indexOf(Math.min(...scores)) : -1;
  return { opties, beste };
}

/** Een keuze toepassen: de term achteraan de reeks, en het veld houdt alleen wat vóór de `/` stond. */
export function kiesTerm(termen: readonly Term[], keuze: TermKeuze, tekst: string): { termen: Term[]; tekst: string } {
  return { termen: [...termen, termVan(keuze)], tekst: zoekVan(tekst)?.voor ?? "" };
}

/** Enter zonder menu: is de tekst een waarde, dan wordt die een term en is het veld leeg; anders verandert er niets (vrije
 *  tekst wordt nooit een term). */
export function bevestigWaarde(termen: readonly Term[], tekst: string): { termen: Term[]; tekst: string } | null {
  const waarde = herkenWaarde(tekst);
  return waarde ? { termen: [...termen, { soort: "waarde", waarde }], tekst: "" } : null;
}

/** Backspace in een leeg veld verwijdert de laatste term. */
export function zonderLaatste(termen: readonly Term[]): Term[] {
  return termen.slice(0, -1);
}

/** Eén term verwijderen (het kruisje op de chip). */
export function zonderTerm(termen: readonly Term[], index: number): Term[] {
  return termen.filter((_, i) => i !== index);
}

/** De reeks als leesbare tekst, voor een schermlezer en een samenvatting: de namen achter elkaar. */
export function termenTekst(termen: readonly Term[], keuzes: readonly TermKeuze[]): string {
  return termen.map((t) => termTekst(t, keuzes)).join(" ");
}
