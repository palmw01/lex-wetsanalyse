/** De voorbeelden van een afleidingsregel als de tabel van het boek (ADR-021 §5, bijlage A): een kolom per voorbeeld,
 *  een rij per invoervariabele, de uitvoer als voorspelling en één oordeel *juridisch juist?*. Hier staat de pure logica
 *  (kolommen en rijen uit de regel, waarden bijwerken, afwijking van wat code voorspelt); de tabel zelf is
 *  `components/werkgebieden/RegelVoorbeelden.tsx`. Het type `RegelVoorbeeld` van het contract staat hier; `lib/regels.ts`
 *  importeert het. */

/** Het oordeel *juridisch juist?*. Een nieuw voorbeeld is `open`; het oordeel gaat via `…/voorbeelden/{nr}/oordeel`. */
export type RegelVoorbeeldOordeel = "open" | "ja" | "nee";

/** De waarde van één invoervariabele in een voorbeeld. *Onbekend* is een geldige waarde (`ONBEKEND`). */
export interface VoorbeeldWaarde { begrip_id: string; waarde: string }

/** Eén voorbeeld (bijlage A). `oordeel`, `door` en `beoordeeld_*` zet de server. `geval`: het label van het geval waar het
 *  voorbeeld bij hoort; leeg bij een regel met één geval of als de jurist het niet kiest. */
export interface RegelVoorbeeld {
  waarden: VoorbeeldWaarde[];
  uitvoer: string;
  oordeel: RegelVoorbeeldOordeel;
  toelichting: string;
  geval: string;
  door?: string;
  beoordeeld_door?: string;
  beoordeeld_op?: string;
}

/** Wat code per voorbeeld voorspelt (`regel.voorspellingen`): `nr` telt vanaf 1; `kan` is `false` als de regel (nog) niet
 *  te rekenen is, met de `reden`. */
export interface RegelVoorspelling { nr: number; uitvoer: string; kan: boolean; reden: string }

/** Het waardebereik van een begrip, zoals de api het in `relaties` meegeeft (`Waardebereik` in `lib/types.ts`). De soort
 *  staat hier als tekst: `waar_onwaar`, `opsomming`, `datum`, `tijdstip`, `bedrag`, `getal`, `aantal`, `percentage`,
 *  `duur`, `tekst` (bijlage A, besluiten gebruiker 18 dec 2026). */
export interface VoorbeeldBereik {
  soort: string;
  eenheid?: string;
  decimalen?: number | null;
  minimum?: string;
  maximum?: string;
  waarden?: string[];
}

/** Een begrip zoals de api het in `relaties` noemt. */
export interface RegelBegripVerwijzing {
  id: string; naam: string; status?: string; klasse?: string; waardebereik?: VoorbeeldBereik | null;
}

/** Het deel van een regel (leesvorm, bijlage A) dat de tabel nodig heeft. De `Regel` van `lib/regels.ts` past erin. */
export interface VoorbeeldRegel {
  id: string;
  werkgebied_id: string;
  revisie: number;
  inhoud: { voorbeelden: RegelVoorbeeld[]; gevallen: { label: string }[] };
  relaties: { uitvoer?: RegelBegripVerwijzing | null; invoer: RegelBegripVerwijzing[]; parameters: RegelBegripVerwijzing[] };
  voorspellingen?: RegelVoorspelling[];
  signalen?: { code: string; melding: string }[];
}

export const ONBEKEND = "onbekend";
/** Het maximum van het contract (`RegelVoorbeeld[0..100]`). */
export const MAX_VOORBEELDEN = 100;

export const OORDEEL_LABEL: Record<RegelVoorbeeldOordeel, string> = { open: "open", ja: "ja", nee: "nee" };
export const OORDEEL_TOON: Record<RegelVoorbeeldOordeel, "groen" | "rood" | "neutraal"> = {
  open: "neutraal", ja: "groen", nee: "rood",
};

/** Een rij van de tabel: een invoerbegrip, een parameter, of een begrip dat alleen nog in een voorbeeld staat (`los`: de
 *  regel noemt het niet meer, maar de waarde gaat niet stil verloren). */
export interface InvoerRij {
  begrip_id: string; naam: string; soort: "invoer" | "parameter" | "los"; bereik: VoorbeeldBereik | null;
}

/** De rijen met invoervariabelen: eerst de invoer, dan de parameters (elk begrip één keer), dan wat alleen nog in een
 *  voorbeeld staat. */
export function invoerRijen(regel: VoorbeeldRegel): InvoerRij[] {
  const rijen: InvoerRij[] = [];
  const gezien = new Set<string>();
  const neem = (b: RegelBegripVerwijzing, soort: InvoerRij["soort"]) => {
    if (gezien.has(b.id)) return;
    gezien.add(b.id);
    rijen.push({ begrip_id: b.id, naam: b.naam || b.id, soort, bereik: b.waardebereik ?? null });
  };
  for (const b of regel.relaties.invoer) neem(b, "invoer");
  for (const b of regel.relaties.parameters) neem(b, "parameter");
  for (const v of regel.inhoud.voorbeelden) for (const w of v.waarden) neem({ id: w.begrip_id, naam: w.begrip_id }, "los");
  return rijen;
}

/** De gevallen waaruit je per voorbeeld kiest; leeg bij een regel met één geval (dan is er niets te kiezen). De api kent
 *  een geval alleen aan zijn label (`regel_contracts.RegelInhoud._samenhang`), dus een geval zonder label is niet te
 *  kiezen (`kiesbaar: false`, waarde leeg): de jurist geeft het eerst een label in het blok Regel (review F1, 18 dec
 *  2026). Een plekwaarde als "2" gaf bij opslaan een 422. */
export function gevalKeuzes(regel: VoorbeeldRegel): { waarde: string; label: string; kiesbaar: boolean }[] {
  const g = regel.inhoud.gevallen;
  if (g.length < 2) return [];
  return g.map((x, i) => {
    const label = x.label.trim();
    return label ? { waarde: label, label, kiesbaar: true } : { waarde: "", label: `geval ${i + 1} (nog zonder label)`, kiesbaar: false };
  });
}

/** De nummers (vanaf 1) van de gevallen zonder label, bij een regel met meer gevallen: daar kies je nog geen voorbeeld bij. */
export function gevallenZonderLabel(regel: VoorbeeldRegel): number[] {
  return gevalKeuzes(regel).flatMap((g, i) => (g.kiesbaar ? [] : [i + 1]));
}

/** De voorbeelden na een wijziging van de gevallen (review F1): een voorbeeld noemt zijn geval bij het label, dus een
 *  hernoemd label gaat mee en een label dat wegvalt maakt het geval van het voorbeeld leeg (anders weigert de api de
 *  hele wijziging met een 422). Bij hetzelfde aantal gevallen volgt het voorbeeld de plek (de gevallen verschuiven niet
 *  in de bewerking); anders blijft een label staan zolang het bestaat. `null`: er verandert niets. */
export function voorbeeldenNaGevallen(voorbeelden: readonly RegelVoorbeeld[], oud: readonly { label: string }[],
  nieuw: readonly { label: string }[]): RegelVoorbeeld[] | null {
  const labels = new Set(nieuw.map((g) => g.label.trim()).filter(Boolean));
  const plek = new Map(oud.map((g, i) => [g.label.trim(), i]));
  const naar = (geval: string): string => {
    if (!geval) return "";
    if (oud.length === nieuw.length && plek.has(geval)) return nieuw[plek.get(geval)!].label.trim();
    return labels.has(geval) ? geval : "";
  };
  const uit = voorbeelden.map((v) => ({ ...v, geval: naar(v.geval) }));
  return uit.some((v, i) => v.geval !== voorbeelden[i].geval) ? uit : null;
}

export function waardeVan(v: RegelVoorbeeld, begripId: string): string {
  return v.waarden.find((w) => w.begrip_id === begripId)?.waarde ?? "";
}

/** Een leeg voorbeeld: geen waarden, open. */
export function nieuwVoorbeeld(): RegelVoorbeeld {
  return { waarden: [], uitvoer: "", oordeel: "open", toelichting: "", geval: "" };
}

/** Eén kolom in het concept van de bewerking: het voorbeeld en zijn nummer in de opgeslagen regel (`null`: nieuw). Zo
 *  weet `teOpslaan` welk voorbeeld veranderde, ook als er ervoor een kolom wegging. */
export interface Kolom { herkomst: number | null; voorbeeld: RegelVoorbeeld }

export function kolommen(voorbeelden: readonly RegelVoorbeeld[]): Kolom[] {
  return voorbeelden.map((voorbeeld, i) => ({ herkomst: i + 1, voorbeeld }));
}

export function voegKolomToe(k: readonly Kolom[]): Kolom[] {
  if (k.length >= MAX_VOORBEELDEN) return [...k];
  return [...k, { herkomst: null, voorbeeld: nieuwVoorbeeld() }];
}

/** Kolom `i` (vanaf 0) verwijderen. */
export function verwijderKolom(k: readonly Kolom[], i: number): Kolom[] {
  return k.filter((_, j) => j !== i);
}

/** De waarde van een invoerbegrip in kolom `i` zetten; een lege waarde haalt hem weg (geen lege waarde in de data). */
export function zetWaarde(k: readonly Kolom[], i: number, begripId: string, waarde: string): Kolom[] {
  return k.map((x, j) => {
    if (j !== i) return x;
    const rest = x.voorbeeld.waarden.filter((w) => w.begrip_id !== begripId);
    const plek = x.voorbeeld.waarden.findIndex((w) => w.begrip_id === begripId);
    const waarden = waarde.trim() === "" ? rest
      : plek < 0 ? [...rest, { begrip_id: begripId, waarde }]
      : x.voorbeeld.waarden.map((w) => (w.begrip_id === begripId ? { begrip_id: begripId, waarde } : w));
    return { ...x, voorbeeld: { ...x.voorbeeld, waarden } };
  });
}

/** Een tekstveld van kolom `i` zetten: de uitvoer, de toelichting (de voetnoot) of het geval. */
export function zetVeld(k: readonly Kolom[], i: number, veld: "uitvoer" | "toelichting" | "geval", waarde: string): Kolom[] {
  return k.map((x, j) => (j === i ? { ...x, voorbeeld: { ...x.voorbeeld, [veld]: waarde } } : x));
}

const inhoudVan = (v: RegelVoorbeeld) => JSON.stringify({
  waarden: v.waarden.map((w) => ({ b: w.begrip_id, w: w.waarde.trim() })).sort((a, b) => a.b.localeCompare(b.b)),
  uitvoer: v.uitvoer.trim(), geval: v.geval,
});

/** De voorbeelden voor de PATCH (`inhoud.voorbeelden`): zonder wat de server zet (`door`, `beoordeeld_*`), de tekst
 *  getrimd. Een nieuw voorbeeld is open, en een voorbeeld waarvan de invoer, de uitvoer of het geval veranderde ook: het
 *  oude oordeel ging over een ander voorbeeld. Alleen de toelichting wijzigen laat het oordeel staan. */
export function teOpslaan(k: readonly Kolom[], origineel: readonly RegelVoorbeeld[]): RegelVoorbeeld[] {
  return k.map(({ herkomst, voorbeeld: v }) => {
    const oud = herkomst ? origineel[herkomst - 1] : undefined;
    const oordeel = oud && inhoudVan(oud) === inhoudVan(v) ? v.oordeel : "open";
    return {
      waarden: v.waarden.map((w) => ({ begrip_id: w.begrip_id, waarde: w.waarde.trim() })).filter((w) => w.waarde),
      uitvoer: v.uitvoer.trim(), oordeel, toelichting: v.toelichting.trim(), geval: v.geval,
    };
  });
}

export function voorspellingVan(regel: VoorbeeldRegel, nr: number): RegelVoorspelling | undefined {
  return regel.voorspellingen?.find((p) => p.nr === nr);
}

const WAAR = new Set(["waar", "ja", "true"]);
const ONWAAR = new Set(["onwaar", "nee", "false"]);

/** Een waarde om te vergelijken met de vaste vorm van de voorspelling (WAAR/ONWAAR, JJJJ-MM-DD): getrimd, kleine
 *  letters, één spatie; ja/nee en true/false als waar/onwaar; een datum D-M-JJJJ als JJJJ-MM-DD; en als het een getal
 *  is (ook met een decimale komma, een euroteken, een procentteken of een punt als duizendtal) het getal. */
function vergelijkbaar(s: string): string | number {
  const t = s.trim().toLowerCase().replace(/\s+/g, " ");
  if (WAAR.has(t)) return "waar";
  if (ONWAAR.has(t)) return "onwaar";
  const d = /^(\d{1,2})-(\d{1,2})-(\d{4})$/.exec(t);
  if (d) return `${d[3]}-${d[2].padStart(2, "0")}-${d[1].padStart(2, "0")}`;
  const kaal = t.replace(/^€\s?/, "").replace(/\s?%$/, "").replace(/\s/g, "");
  if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(kaal)) return Number(kaal.replace(/\./g, "").replace(",", "."));
  if (/^-?\d+([.,]\d+)?$/.test(kaal)) return Number(kaal.replace(",", "."));
  return t;
}

const GEEN_GEVAL = /geen geval van toepassing/i;

/** Zegt de voorspelling dat geen geval van toepassing is? Bij een beslisregel met uitvoer waar/onwaar is dat ONWAAR (dan
 *  rekent code gewoon); bij een andere uitvoer geeft code geen waarde en zegt dit (ADR-021 bijlage A). */
function geenGeval(p: RegelVoorspelling | undefined): boolean {
  return !!p && (GEEN_GEVAL.test(p.uitvoer) || (!p.kan && GEEN_GEVAL.test(p.reden)));
}

/** Wat de tabel als voorspelling toont: de uitkomst van code, of "geen geval van toepassing"; anders niets. */
export function voorspellingTekst(p: RegelVoorspelling | undefined): string | null {
  if (!p) return null;
  if (geenGeval(p)) return "geen geval van toepassing";
  return p.kan && p.uitvoer.trim() ? p.uitvoer.trim() : null;
}

/** Wijkt wat code voorspelt af van de ingevulde uitvoer? Alleen als beide er zijn. Geldt er volgens code geen geval
 *  terwijl het voorbeeld een uitvoer noemt, dan wijkt het ook af: de regel is dan onvolledig (boek 4a, tabel 3.4). */
export function wijktAf(v: RegelVoorbeeld, p: RegelVoorspelling | undefined): boolean {
  if (!v.uitvoer.trim()) return false;
  if (geenGeval(p)) return true;
  if (!p?.kan || !p.uitvoer.trim()) return false;
  return vergelijkbaar(p.uitvoer) !== vergelijkbaar(v.uitvoer);
}

/** De redenen waarom code niet rekent, elk één keer (boven de tabel, niet in elke kolom). "Geen geval van toepassing"
 *  is geen reden maar een uitkomst: die staat in de kolom. */
export function redenenNietRekenen(regel: VoorbeeldRegel): string[] {
  const r = (regel.voorspellingen ?? []).filter((p) => !p.kan && p.reden.trim() && !geenGeval(p)).map((p) => p.reden.trim());
  return [...new Set(r)];
}

/** De gevallen die nog geen voorbeeld op *ja* hebben (handleiding 4b: elk geval een voorbeeld op ja maakt een
 *  geaccordeerde regel Gevalideerd). Bij één geval: `[""]` of `[]`. Een signaal; de status zet de api. */
export function gevallenZonderJa(regel: VoorbeeldRegel): string[] {
  const ja = regel.inhoud.voorbeelden.filter((v) => v.oordeel === "ja");
  const keuzes = gevalKeuzes(regel);
  if (!keuzes.length) return ja.length ? [] : [""];
  return keuzes.filter((g) => !g.kiesbaar || !ja.some((v) => v.geval === g.waarde)).map((g) => g.label);
}

/** De vraag van het open punt bij een voorbeeld op *nee*. */
export function openPuntVraag(nr: number, v: RegelVoorbeeld): string {
  const uit = v.uitvoer.trim() ? ` (uitvoer ${v.uitvoer.trim()})` : "";
  return `Voorbeeld ${nr}${uit} is juridisch niet juist: wat ontbreekt er in de regel of de begrippen?`;
}

// --- Invoervelden per soort van het waardebereik (besluiten gebruiker 18 dec 2026) ----------------------------------

/** De vaste waarden van de soort `waar_onwaar`, zoals de voorspelling ze schrijft. */
export const WAAR_ONWAAR = ["WAAR", "ONWAAR"] as const;

/** Welk invoerveld een cel krijgt. `keuze`: alleen deze waarden (waar of onwaar); `tekst` met `suggesties`: vrij, met
 *  de waarden van een opsomming als keuzelijst, zodat een waarde buiten het bereik ook kan (tabel 3.4 toetst bewust met
 *  onmogelijke invoer); `getal` met de stap uit de decimalen en de eenheid erbij. *Onbekend* kan bij elk veld. */
export type Veld =
  | { soort: "keuze"; opties: readonly string[] }
  | { soort: "datum" }
  | { soort: "tijdstip" }
  | { soort: "getal"; stap: string; eenheid: string }
  | { soort: "tekst"; suggesties: readonly string[] };

const GETALSOORTEN = new Set(["bedrag", "getal", "aantal", "percentage"]);

/** De eenheid achter een getal: de eenheid van het bereik, anders euro bij een bedrag en % bij een percentage. */
export function eenheidVan(b: VoorbeeldBereik | null | undefined): string {
  if (!b) return "";
  if (b.eenheid?.trim()) return b.eenheid.trim();
  return b.soort === "bedrag" ? "euro" : b.soort === "percentage" ? "%" : "";
}

export function veldVoor(b: VoorbeeldBereik | null | undefined): Veld {
  const soort = b?.soort ?? "";
  if (soort === "waar_onwaar") return { soort: "keuze", opties: WAAR_ONWAAR };
  if (soort === "datum") return { soort: "datum" };
  if (soort === "tijdstip") return { soort: "tijdstip" };
  if (GETALSOORTEN.has(soort)) {
    const d = soort === "aantal" ? 0 : b?.decimalen;
    return { soort: "getal", stap: typeof d === "number" && d >= 0 ? (d === 0 ? "1" : `0.${"0".repeat(d - 1)}1`) : "any", eenheid: eenheidVan(b) };
  }
  if (soort === "opsomming") return { soort: "tekst", suggesties: b?.waarden ?? [] };
  return { soort: "tekst", suggesties: [] };
}

/** Een waarde om te lezen: met de eenheid erachter bij een getal ("1250 euro", "4 %"); *onbekend* en een lege waarde
 *  laat de tabel zelf zien. */
export function toonWaarde(waarde: string, b: VoorbeeldBereik | null | undefined): string {
  const w = waarde.trim();
  const e = eenheidVan(b);
  if (!w || w.toLowerCase() === ONBEKEND || !e || !GETALSOORTEN.has(b?.soort ?? "")) return w;
  return `${w} ${e}`;
}

/** De signalen van de api die over de voorbeelden gaan (een voorbeeldwaarde buiten het bereik blijft een signaal, geen
 *  poortreden). De andere signalen staan in de beoordeling van de regel. */
export const VOORBEELD_SIGNALEN: readonly string[] = ["waarde_buiten_bereik"];

export function voorbeeldSignalen(regel: VoorbeeldRegel): { code: string; melding: string }[] {
  return (regel.signalen ?? []).filter((s) => VOORBEELD_SIGNALEN.includes(s.code) || s.code.startsWith("voorbeeld"));
}
