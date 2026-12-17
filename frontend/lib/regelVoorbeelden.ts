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

/** Een begrip zoals de api het in `relaties` noemt. */
export interface RegelBegripVerwijzing { id: string; naam: string; status?: string }

/** Het deel van een regel (leesvorm, bijlage A) dat de tabel nodig heeft. De `Regel` van `lib/regels.ts` past erin. */
export interface VoorbeeldRegel {
  id: string;
  werkgebied_id: string;
  revisie: number;
  inhoud: { voorbeelden: RegelVoorbeeld[]; gevallen: { label: string }[] };
  relaties: { uitvoer?: RegelBegripVerwijzing | null; invoer: RegelBegripVerwijzing[]; parameters: RegelBegripVerwijzing[] };
  voorspellingen?: RegelVoorspelling[];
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
export interface InvoerRij { begrip_id: string; naam: string; soort: "invoer" | "parameter" | "los" }

/** De rijen met invoervariabelen: eerst de invoer, dan de parameters (elk begrip één keer), dan wat alleen nog in een
 *  voorbeeld staat. */
export function invoerRijen(regel: VoorbeeldRegel): InvoerRij[] {
  const rijen: InvoerRij[] = [];
  const gezien = new Set<string>();
  const neem = (b: RegelBegripVerwijzing, soort: InvoerRij["soort"]) => {
    if (gezien.has(b.id)) return;
    gezien.add(b.id);
    rijen.push({ begrip_id: b.id, naam: b.naam || b.id, soort });
  };
  for (const b of regel.relaties.invoer) neem(b, "invoer");
  for (const b of regel.relaties.parameters) neem(b, "parameter");
  for (const v of regel.inhoud.voorbeelden) for (const w of v.waarden) neem({ id: w.begrip_id, naam: w.begrip_id }, "los");
  return rijen;
}

/** De labels van de gevallen waaruit je per voorbeeld kiest; leeg bij een regel met één geval (dan is er niets te kiezen).
 *  Een geval zonder label heet naar zijn plek ("geval 2"), zoals het contract het label optioneel laat. */
export function gevalKeuzes(regel: VoorbeeldRegel): { waarde: string; label: string }[] {
  const g = regel.inhoud.gevallen;
  if (g.length < 2) return [];
  return g.map((x, i) => ({ waarde: x.label || String(i + 1), label: x.label || `geval ${i + 1}` }));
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

/** Een waarde om te vergelijken: getrimd, kleine letters, één spatie, en als het een getal is (ook met een
 *  decimale komma, een euroteken of een punt als duizendtal) het getal. */
function vergelijkbaar(s: string): string | number {
  const t = s.trim().toLowerCase().replace(/\s+/g, " ");
  const kaal = t.replace(/^€\s?/, "").replace(/\s/g, "");
  if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(kaal)) return Number(kaal.replace(/\./g, "").replace(",", "."));
  if (/^-?\d+([.,]\d+)?$/.test(kaal)) return Number(kaal.replace(",", "."));
  return t;
}

/** Wijkt wat code voorspelt af van de ingevulde uitvoer? Alleen als code kan rekenen en beide er zijn. */
export function wijktAf(v: RegelVoorbeeld, p: RegelVoorspelling | undefined): boolean {
  if (!p?.kan || !p.uitvoer.trim() || !v.uitvoer.trim()) return false;
  return vergelijkbaar(p.uitvoer) !== vergelijkbaar(v.uitvoer);
}

/** De redenen waarom code niet rekent, elk één keer (boven de tabel, niet in elke kolom). */
export function redenenNietRekenen(regel: VoorbeeldRegel): string[] {
  const r = (regel.voorspellingen ?? []).filter((p) => !p.kan && p.reden.trim()).map((p) => p.reden.trim());
  return [...new Set(r)];
}

/** De gevallen die nog geen voorbeeld op *ja* hebben (handleiding 4b: elk geval een voorbeeld op ja maakt een
 *  geaccordeerde regel Gevalideerd). Bij één geval: `[""]` of `[]`. Een signaal; de status zet de api. */
export function gevallenZonderJa(regel: VoorbeeldRegel): string[] {
  const ja = regel.inhoud.voorbeelden.filter((v) => v.oordeel === "ja");
  const keuzes = gevalKeuzes(regel);
  if (!keuzes.length) return ja.length ? [] : [""];
  return keuzes.filter((g) => !ja.some((v) => v.geval === g.waarde)).map((g) => g.label);
}

/** De vraag van het open punt bij een voorbeeld op *nee*. */
export function openPuntVraag(nr: number, v: RegelVoorbeeld): string {
  const uit = v.uitvoer.trim() ? ` (uitvoer ${v.uitvoer.trim()})` : "";
  return `Voorbeeld ${nr}${uit} is juridisch niet juist: wat ontbreekt er in de regel of de begrippen?`;
}
