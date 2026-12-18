// Afleidingsregels (activiteit 3b, ADR-021 bijlage A, contract v2): de vorm uit de api (`api/app/regel_contracts.py`),
// de namen die overal gelijk zijn, en de pure hulpjes van de regelpagina. Een regel bestaat uit termen (begrip, woord,
// waarde), niet uit vrije tekst; de voorwaarden zijn hooguit twee lagen. De regeltekst maakt de api (`regeltekst.py`):
// de frontend typt hem nooit na, zodat kaart, paneel en export dezelfde tekst tonen.

import type { RegelVoorbeeld, RegelVoorbeeldOordeel } from "@/lib/regelVoorbeelden";
import type { Stand } from "@/lib/status";
import type { Term, TermKeuze } from "@/lib/termen";
import type { Interpretatiebron, Waardebereik } from "@/lib/types";

export type RegelStatus = "concept" | "geaccordeerd" | "afgewezen" | "vervangen";
export type RegelSoort = "rekenregel" | "beslisregel" | "specialisatie";
export type Verband = "alle" | "een_van";
export type PassageBeoordeling = "open" | "akkoord" | "afgewezen";

// --- Termen -------------------------------------------------------------------------------------------------------------
// Een term en een keuze van de terminvoer staan in `lib/termen.ts` (ADR-021 PR 2); hier alleen opnieuw uitgevoerd, zodat
// de regelcode één bron heeft.

export type { Term, TermKeuze };

/** De vaste taal van een regel (ADR-021 §3), met het label dat de regel toont.
 *  TODO(ADR-021 PR 1a): uit `lib/regelWoorden.ts` (`WOORD_LABEL`), gegenereerd uit `operatoren.json`, zodra dat er is;
 *  de labels zijn die van de generator. */
export const REGEL_WOORDEN: Readonly<Record<string, string>> = {
  plus: "plus", min: "min", maal: "maal", gedeeld_door: "gedeeld door", gelijk_aan: "gelijk aan",
  ongelijk_aan: "ongelijk aan", groter_dan: "groter dan", kleiner_dan: "kleiner dan", ten_minste: "groter of gelijk aan",
  ten_hoogste: "kleiner of gelijk aan", eerder_dan: "eerder dan", later_dan: "later dan", na: "na",
};

// --- De inhoud ----------------------------------------------------------------------------------------------------------

export interface Voorwaarde { termen: Term[]; niet?: boolean }
/** De tweede laag: een groep voorwaarden binnen de lijst. */
export interface Groep { verband: Verband; voorwaarden: Voorwaarde[] }
/** De eerste laag. */
export interface Voorwaarden { verband: Verband; delen: (Voorwaarde | Groep)[] }
export interface Geval { label: string; uitkomst: Term[]; voorwaarden: Voorwaarden | null }

/** Een voorbeeld en zijn oordeel: het type van het contract staat bij de voorbeeldtabel (`lib/regelVoorbeelden.ts`). */
export type { RegelVoorbeeld };
export type VoorbeeldOordeel = RegelVoorbeeldOordeel;

export interface RegelInhoud {
  soort: RegelSoort;
  regelbegrip_id: string;
  uitvoer_begrip_id: string;
  onderwerp_begrip_id: string;
  tijd_begrip_id: string;
  lidwoord: "de" | "het" | "";
  gevallen: Geval[];
  voorbeelden: RegelVoorbeeld[];
  uitleg: string;
  toelichting: string;
  eigenaar: string;
  geldig_vanaf: string;
  geldig_tot: string;
  interpretatiebronnen: Interpretatiebron[];
}

/** Wat `PATCH …/regels/{r}` aanneemt: alleen de meegestuurde delen wijzigen. */
export type RegelInhoudDeel = Partial<RegelInhoud>;

/** Een gekoppelde passage: de markering waarop de regel rust, met de klasse die zegt wat zij draagt. */
export interface RegelPassage {
  koppeling_id: string;
  element_id: string;
  klasse: string;
  tekst: string;
  vindplaats: string;
  bronreferentie: string;
  beoordeling: PassageBeoordeling;
  actueel: boolean;
}

/** Een begrip in de relaties van een regel: met de klasse en het waardebereik (bijlage A, 18 dec 2026), zodat de
 *  terminvoer kan filteren zonder extra aanroep. */
export interface BegripKort { id: string; naam: string; status: string; klasse?: string; waardebereik?: Waardebereik | null }
export interface RegelKort { id: string; naam: string }

/** De relaties die de api uit de regel afleidt (ADR-021 §4): naar invoer-, uitvoer-, onderwerp- en tijdbegrip, en naar
 *  de regels eromheen. */
export interface RegelRelaties {
  uitvoer: BegripKort | null;
  onderwerp?: BegripKort | null;
  tijd?: BegripKort | null;
  invoer: BegripKort[];
  parameters: BegripKort[];
  afgeleid_door: RegelKort[];
  invoer_van: RegelKort[];
}

export interface RegelMeldingCode { code: string; melding: string }

export interface Regel {
  id: string;
  werkgebied_id: string;
  revisie: number;
  status: RegelStatus;
  /** De ene status op het scherm met de reden van *Te doen* (`lib/status.ts`); de api bepaalt hem. */
  stand?: Stand;
  /** De naam van het regelbegrip ("bepalen termijnbedrag"): de titel van de regelpagina. */
  naam: string;
  inhoud: RegelInhoud;
  regeltekst: { tekst: string; markdown: string; gevallen: { label: string; tekst: string }[] };
  passages: RegelPassage[];
  relaties: RegelRelaties;
  /** Wat code bij de voorbeelden meerekent: een voorspelling, nooit een oordeel. */
  voorspellingen: { nr: number; uitvoer: string; kan: boolean; reden: string }[];
  /** De smalle poort (ADR-021 §6). */
  poort: { mag: boolean; redenen: RegelMeldingCode[] };
  signalen: RegelMeldingCode[];
  herkomst: "lex" | "jurist" | "import";
  opvolger_van: string | null;
  vervangen_door: string | null;
  aangemaakt_door: string;
  aangemaakt: string | null;
  gewijzigd: string | null;
  geaccordeerd_door: string | null;
  geaccordeerd_op: string | null;
}

/** De signalen van de keten (api `regel_store.keten`). De werkplek toont `melding`; een soort die ze niet kent, telt gewoon mee. */
interface KetenSignaal {
  soort: string; code?: string; regel_ids: string[]; begrip_id?: string; element_ids?: string[]; melding: string;
}
export interface RegelKeten {
  regels: { id: string; naam: string; uitvoer: string; status: RegelStatus; soort: RegelSoort; gevallen: number }[];
  /** Van onder naar boven: een regel staat na alles waarvan hij de uitkomst gebruikt. */
  volgorde: string[];
  pijlen: { van: string; naar: string; begrip_id: string; via?: "invoer" | "voorwaarde" }[];
  basisgegevens: { begrip_id: string; naam: string }[];
  signalen: KetenSignaal[];
}

export interface RegelRevisie {
  revisie: number; actie: string; detail: string | null; status: RegelStatus; actor: string; tijdstip: string | null;
}

// --- Labels -------------------------------------------------------------------------------------------------------------

export const REGEL_STATUS_LABEL: Record<RegelStatus, string> = {
  concept: "Concept", geaccordeerd: "Geaccordeerd", afgewezen: "Afgewezen", vervangen: "Vervangen",
};

export const REGEL_SOORT_LABEL: Record<RegelSoort, string> = {
  rekenregel: "Rekenregel", beslisregel: "Beslisregel", specialisatie: "Specialisatie",
};

/** Wat de soort zegt, in de zin van de handleiding (de api maakt de echte zin). */
export const REGEL_SOORT_UITLEG: Record<RegelSoort, string> = {
  rekenregel: "De uitvoer moet berekend worden als …",
  beslisregel: "Het onderwerp heeft de uitvoer indien …",
  specialisatie: "Een onderwerp is de uitvoer indien …",
};

export const VERBAND_LABEL: Record<Verband, string> = {
  alle: "aan alle volgende voorwaarden", een_van: "aan één van de volgende voorwaarden",
};

export const PASSAGE_BEOORDELING_LABEL: Record<PassageBeoordeling, string> = {
  open: "Te beoordelen", akkoord: "Akkoord", afgewezen: "Afgewezen",
};

export const HERKOMST_LABEL: Record<Regel["herkomst"], string> = {
  lex: "Voorstel van Lex", jurist: "Gemaakt door de jurist", import: "Geïmporteerd",
};

const ACTIE_ZIN: Record<string, string> = {
  "regel-aangemaakt": "Aangemaakt", "regel-gewijzigd": "Gewijzigd", "regel-geaccordeerd": "Geaccordeerd",
  "regel-heropend": "Heropend", "regel-afgewezen": "Afgewezen", "regel-vervangen": "Vervangen",
  "voorbeeld-beoordeeld": "Voorbeeld beoordeeld", "passage-gekoppeld": "Passages gekoppeld",
  "passage-beoordeeld": "Passage beoordeeld", "passage-ontkoppeld": "Passage ontkoppeld",
};

/** Een revisie in woorden; een actie die de webapp niet kent, staat er letterlijk. */
export function revisieZin(r: Pick<RegelRevisie, "actie">): string {
  return ACTIE_ZIN[r.actie] ?? r.actie;
}

// --- Lezen --------------------------------------------------------------------------------------------------------------

export function isOpen(r: Pick<Regel, "status">): boolean {
  return r.status === "concept";
}

export function isGeaccordeerd(r: Pick<Regel, "status">): boolean {
  return r.status === "geaccordeerd";
}

/** De naam van de uitvoer, uit de relaties. */
export function uitvoerNaam(r: Pick<Regel, "relaties">): string {
  return r.relaties?.uitvoer?.naam ?? "";
}

/** Alle begrippen die de regel kent (uit de relaties), op id. */
export function begrippenVan(r: Pick<Regel, "relaties">): Map<string, BegripKort> {
  const rel = r.relaties;
  const alle = [rel?.uitvoer, rel?.onderwerp, rel?.tijd, ...(rel?.invoer ?? []), ...(rel?.parameters ?? [])];
  return new Map(alle.filter((b): b is BegripKort => !!b).map((b) => [b.id, b]));
}

/** De naam van een begrip zoals de regel hem kent, of het id als het begrip er (nog) niet is. */
export function begripNaam(r: Pick<Regel, "relaties">, id: string): string {
  return begrippenVan(r).get(id)?.naam || id;
}

/** De labels van de gevallen, voor een keuzelijst. */
export function gevalLabels(r: Pick<Regel, "inhoud">): string[] {
  return r.inhoud.gevallen.map((g) => g.label).filter(Boolean);
}

export const isGroep = (d: Voorwaarde | Groep): d is Groep => "voorwaarden" in d;

/** Elk begrip-id dat in een geval staat: in de uitkomst en in elke voorwaarde. */
export function begripIdsInGeval(g: Geval): string[] {
  const termen = [...g.uitkomst, ...(g.voorwaarden?.delen ?? []).flatMap((d) =>
    isGroep(d) ? d.voorwaarden.flatMap((v) => v.termen) : d.termen)];
  return [...new Set(termen.flatMap((t) => (t.soort === "begrip" ? [t.begrip_id] : [])))];
}

/** De regels die een begrip afleiden (de uitvoer) en die het gebruiken (een term in een geval, of een relatie), voor de
 *  begripskaart. Afgewezen en vervangen regels tellen niet mee. */
export function regelsBijBegrip(regels: Regel[], begripId: string): { afgeleidDoor: Regel[]; gebruiktIn: Regel[] } {
  const actief = regels.filter((r) => r.status !== "afgewezen" && r.status !== "vervangen");
  const gebruikt = (r: Regel) => r.inhoud.gevallen.some((g) => begripIdsInGeval(g).includes(begripId))
    || [...(r.relaties?.invoer ?? []), ...(r.relaties?.parameters ?? [])].some((b) => b.id === begripId);
  return {
    afgeleidDoor: actief.filter((r) => r.inhoud.uitvoer_begrip_id === begripId),
    gebruiktIn: actief.filter((r) => r.inhoud.uitvoer_begrip_id !== begripId && gebruikt(r)),
  };
}

/** De regels in de volgorde van de keten (van onder naar boven); wat de keten niet kent (afgewezen, vervangen) achteraan. */
export function inKetenVolgorde<T extends { id: string }>(regels: T[], keten: Pick<RegelKeten, "volgorde"> | null): T[] {
  if (!keten) return regels;
  const plek = new Map(keten.volgorde.map((id, i) => [id, i]));
  return [...regels].sort((a, b) => (plek.get(a.id) ?? 1e6) - (plek.get(b.id) ?? 1e6));
}

/** Waar een regel op volgt en wat erop volgt, uit de pijlen van de keten. */
export function buren(keten: RegelKeten, regelId: string): { volgtOp: string[]; leidtTot: string[] } {
  return {
    volgtOp: [...new Set(keten.pijlen.filter((p) => p.naar === regelId).map((p) => p.van))],
    leidtTot: [...new Set(keten.pijlen.filter((p) => p.van === regelId).map((p) => p.naar))],
  };
}

// --- De terminvoer ------------------------------------------------------------------------------------------------------

/** De keuzes van de terminvoer (ADR-021 §7): de begrippen van het werkgebied (niet vervangen), de woorden uit het
 *  register en de vaste waarde *onbekend*. Een getal, datum of duur typt de jurist zelf. */
export function termKeuzes(begrippen: readonly { id: string; status: string; inhoud: { naam: string; definitie?: string } }[]): TermKeuze[] {
  return [
    ...begrippen.filter((b) => b.status !== "vervangen")
      .map((b): TermKeuze => ({ soort: "begrip", begrip_id: b.id, naam: b.inhoud.naam, hulp: b.inhoud.definitie || undefined })),
    ...Object.entries(REGEL_WOORDEN).map(([woord, label]): TermKeuze => ({ soort: "woord", woord, label })),
    { soort: "waarde", waarde: "onbekend" },
  ];
}

// --- Het waardebereik in de regel ------------------------------------------------------------------------------------
// Bijlage A (besluiten gebruiker 18 dec 2026): elk begrip in een regel heeft een waardebereik, de woorden verbinden
// alleen soorten die passen, en de soort van de regel volgt uit de uitvoer. De api toetst het (de poortredenen
// `waardebereik_ontbreekt`, `soort_past_niet`, `waarde_buiten_bereik`, `soort_regel_past_niet`); hier helpt het alleen
// bij het kiezen: de terminvoer biedt op elke plek wat past. Een begrip zonder waardebereik valt nooit weg (het
// ontbreken zegt de poort), en een soort die de frontend niet kent ook niet.


/** Welke soorten een woord verbindt en wat eruit komt (`zelfde`: de soort van de linkerterm).
 *  TODO(ADR-021 PR 1a): `soorten_in`/`soort_uit` uit `lib/regelWoorden.ts` zodra de generator ze maakt; dit is de
 *  indeling van het onderzoek in de coördinatienotitie (punt 3). */
export const WOORD_SOORTEN: Readonly<Record<string, { soorten_in: readonly string[]; soort_uit: string }>> = (() => {
  const getallen = ["getal", "bedrag", "aantal", "percentage", "duur"];
  const ordelijk = [...getallen, "datum", "tijdstip"];
  const alles = [...ordelijk, "tekst", "opsomming", "waar_onwaar"];
  const reken = { soorten_in: getallen, soort_uit: "zelfde" };
  const vergelijk = { soorten_in: ordelijk, soort_uit: "waar_onwaar" };
  return {
    plus: reken, min: reken, maal: reken, gedeeld_door: reken,
    gelijk_aan: { soorten_in: alles, soort_uit: "waar_onwaar" }, ongelijk_aan: { soorten_in: alles, soort_uit: "waar_onwaar" },
    groter_dan: vergelijk, kleiner_dan: vergelijk, ten_minste: vergelijk, ten_hoogste: vergelijk,
    eerder_dan: { soorten_in: ["datum", "tijdstip"], soort_uit: "waar_onwaar" },
    later_dan: { soorten_in: ["datum", "tijdstip"], soort_uit: "waar_onwaar" },
    na: { soorten_in: ["duur", "datum", "tijdstip"], soort_uit: "datum" },
  };
})();

/** Soorten die je met elkaar vergelijkt: getallen onderling, een datum met een tijdstip. */
const familie = (soort: string) =>
  ["getal", "bedrag", "aantal", "percentage"].includes(soort) ? "getal" : soort === "tijdstip" ? "datum" : soort;

/** De vaste waarden van een bereik: WAAR/ONWAAR, of de waarden van een opsomming. */
export function bereikWaarden(b: Waardebereik | null | undefined): string[] {
  if (b?.soort === "waar_onwaar") return ["waar", "onwaar"];
  if (b?.soort === "opsomming") return b.waarden ?? [];
  return [];
}

/** De soort van een getypte waarde, als die vastligt: waar/onwaar, een tijdstip, een datum of een getal. */
export function soortVanWaarde(w: string): string | null {
  if (/^(waar|onwaar)$/i.test(w)) return "waar_onwaar";
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(w)) return "tijdstip";
  if (/^\d{4}-\d{2}-\d{2}$/.test(w)) return "datum";
  if (/^-?\d+([.,]\d+)?$/.test(w)) return "getal";
  return null;
}

/** Wat de terminvoer over een begrip weet: uit de relaties van de regel en uit de begrippen van het werkgebied. */
export type BegripBereiken = ReadonlyMap<string, { klasse?: string; waardebereik?: Waardebereik | null }>;

export function begripBereiken(
  regel: Pick<Regel, "relaties"> | null,
  begrippen: readonly { id: string; klasse?: { klasse?: string; gekozen?: string } | null; inhoud: { waardebereik?: unknown } }[],
): BegripBereiken {
  const uit = new Map<string, { klasse?: string; waardebereik?: Waardebereik | null }>();
  for (const b of begrippen) {
    uit.set(b.id, { klasse: b.klasse?.gekozen || b.klasse?.klasse, waardebereik: (b.inhoud.waardebereik as Waardebereik | null) ?? null });
  }
  if (regel) for (const [id, b] of begrippenVan(regel)) uit.set(id, { klasse: b.klasse ?? uit.get(id)?.klasse, waardebereik: b.waardebereik ?? uit.get(id)?.waardebereik ?? null });
  return uit;
}

function soortVanTerm(t: Term, bereiken: BegripBereiken): string | null {
  if (t.soort === "begrip") return bereiken.get(t.begrip_id)?.waardebereik?.soort ?? null;
  if (t.soort === "waarde") return soortVanWaarde(t.waarde);
  return null;
}

/** De soort van een reeks termen, van links naar rechts: een woord maakt van de linkerterm en de rechterterm zijn
 *  `soort_uit`. `null` als ze niet vastligt. */
export function soortVanReeks(termen: readonly Term[], bereiken: BegripBereiken): string | null {
  let soort: string | null = null;
  let woord: string | null = null;
  for (const t of termen) {
    if (t.soort === "woord") { woord = t.woord; continue; }
    if (woord) {
      const uit = WOORD_SOORTEN[woord]?.soort_uit;
      soort = uit === "zelfde" ? soort : (uit ?? null);
      woord = null;
    } else soort = soortVanTerm(t, bereiken);
  }
  return woord ? null : soort;
}

/** Waar een reeks staat: de uitkomst van een geval (met het waardebereik van de uitvoer) of een voorwaarde. */
export type TermPlek = { rol: "uitkomst"; uitvoer: Waardebereik | null } | { rol: "voorwaarde" };

/** De keuzes die passen na de termen `ervoor` (de cursorplek), uit alle keuzes van de terminvoer.
 *  - Aan het begin: in een voorwaarde de begrippen; in een uitkomst de begrippen van de soort van de uitvoer en de vaste
 *    waarden van haar bereik (WAAR/ONWAAR, de opsomming).
 *  - Na een begrip of waarde: de woorden die die soort verbinden. Een begrip waar/onwaar is in een voorwaarde op zichzelf
 *    een hele voorwaarde (met *niet*): daarna komt niets.
 *  - Na een woord: de begrippen van een soort die het woord aanneemt (bij een vergelijking: die bij de linkerterm past),
 *    de vaste waarden van de linkerterm, en *onbekend*. */
export function keuzesNa(ervoor: readonly Term[], alle: readonly TermKeuze[], bereiken: BegripBereiken, plek: TermPlek): TermKeuze[] {
  const soortVan = (k: TermKeuze) => (k.soort === "begrip" ? bereiken.get(k.begrip_id)?.waardebereik?.soort ?? null : null);
  const begrippen = (past: (soort: string) => boolean) =>
    alle.filter((k) => k.soort === "begrip" && (soortVan(k) === null || past(soortVan(k)!)));
  const waarden = (b: Waardebereik | null | undefined, onbekend: boolean): TermKeuze[] => [
    ...bereikWaarden(b).map((waarde): TermKeuze => ({ soort: "waarde", waarde, hulp: b?.soort === "waar_onwaar" ? "waar of onwaar" : "uit de opsomming" })),
    ...(onbekend ? alle.filter((k) => k.soort === "waarde") : []),
  ];
  const laatste = ervoor.at(-1);

  if (!laatste) {
    if (plek.rol === "voorwaarde" || !plek.uitvoer) return begrippen(() => true);
    const doel = familie(plek.uitvoer.soort);
    return [...begrippen((s) => familie(s) === doel), ...waarden(plek.uitvoer, false)];
  }
  if (laatste.soort === "woord") {
    const w = WOORD_SOORTEN[laatste.woord];
    if (!w) return [...alle];
    const links = soortVanReeks(ervoor.slice(0, -1), bereiken);
    const vergelijkt = w.soort_uit === "waar_onwaar";
    const past = (s: string) => w.soorten_in.includes(s) && (!vergelijkt || links === null || familie(s) === familie(links));
    const linkerTerm = ervoor.at(-2);
    const bereik = linkerTerm?.soort === "begrip" ? bereiken.get(linkerTerm.begrip_id)?.waardebereik : null;
    return [...begrippen(past), ...waarden(vergelijkt ? bereik : null, true)];
  }
  const soort = soortVanReeks(ervoor, bereiken);
  if (plek.rol === "voorwaarde" && ervoor.length === 1 && soort === "waar_onwaar") return [];
  return alle.filter((k) => k.soort === "woord" && (soort === null || (WOORD_SOORTEN[k.woord]?.soorten_in.includes(soort) ?? true)));
}

/** De soort die code voor een regel voorstelt uit haar uitvoer (bijlage A): waar/onwaar of een opsomming maakt een
 *  beslisregel, een getal, bedrag, aantal, percentage, datum, tijdstip of duur een rekenregel, en een rechtssubject of
 *  rechtsobject (zonder waardebereik) een specialisatie. De jurist mag het wijzigen. */
export function soortVoorUitvoer(b: { klasse?: string; waardebereik?: Waardebereik | null } | null | undefined): RegelSoort | null {
  const soort = b?.waardebereik?.soort;
  if (soort === "waar_onwaar" || soort === "opsomming") return "beslisregel";
  if (soort && ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur"].includes(soort)) return "rekenregel";
  if (!soort && (b?.klasse === "Rechtssubject" || b?.klasse === "Rechtsobject")) return "specialisatie";
  return null;
}

// --- Een geval bewerken -------------------------------------------------------------------------------------------------
// Een plek in de voorwaarden is `[deel]` (een voorwaarde of groep in de eerste laag) of `[deel, voorwaarde]` (een
// voorwaarde in een groep). Elke functie geeft een nieuw geval terug; niets wordt ter plekke veranderd.

export type Plek = readonly [number] | readonly [number, number];

export const leegGeval = (label = ""): Geval => ({ label, uitkomst: [], voorwaarden: null });

const leegVoorwaarde = (): Voorwaarde => ({ termen: [], niet: false });

function metDelen(g: Geval, delen: (Voorwaarde | Groep)[]): Geval {
  return { ...g, voorwaarden: delen.length ? { verband: g.voorwaarden?.verband ?? "alle", delen } : null };
}

/** Een lege voorwaarde achteraan de eerste laag. */
export function voegVoorwaardeToe(g: Geval): Geval {
  return metDelen(g, [...(g.voorwaarden?.delen ?? []), leegVoorwaarde()]);
}

/** Een groep (de tweede laag) achteraan, met één lege voorwaarde erin. */
export function voegGroepToe(g: Geval, verband: Verband = "een_van"): Geval {
  return metDelen(g, [...(g.voorwaarden?.delen ?? []), { verband, voorwaarden: [leegVoorwaarde()] }]);
}

/** Een lege voorwaarde achteraan een groep. */
export function voegVoorwaardeInGroepToe(g: Geval, deel: number): Geval {
  return metDelen(g, (g.voorwaarden?.delen ?? []).map((d, i) =>
    (i === deel && isGroep(d) ? { ...d, voorwaarden: [...d.voorwaarden, leegVoorwaarde()] } : d)));
}

/** Het verband van de eerste laag (`plek` leeg) of van een groep. */
export function zetVerband(g: Geval, verband: Verband, deel?: number): Geval {
  if (!g.voorwaarden) return g;
  if (deel === undefined) return { ...g, voorwaarden: { ...g.voorwaarden, verband } };
  return metDelen(g, g.voorwaarden.delen.map((d, i) => (i === deel && isGroep(d) ? { ...d, verband } : d)));
}

function wijzigVoorwaarde(g: Geval, plek: Plek, f: (v: Voorwaarde) => Voorwaarde): Geval {
  return metDelen(g, (g.voorwaarden?.delen ?? []).map((d, i) => {
    if (i !== plek[0]) return d;
    if (plek.length === 1) return isGroep(d) ? d : f(d);
    return isGroep(d) ? { ...d, voorwaarden: d.voorwaarden.map((v, j) => (j === plek[1] ? f(v) : v)) } : d;
  }));
}

export function zetTermen(g: Geval, plek: Plek, termen: Term[]): Geval {
  return wijzigVoorwaarde(g, plek, (v) => ({ ...v, termen }));
}

/** *niet* aan of uit bij één voorwaarde. */
export function wisselNiet(g: Geval, plek: Plek): Geval {
  return wijzigVoorwaarde(g, plek, (v) => ({ ...v, niet: !v.niet }));
}

/** Een voorwaarde of groep weghalen. Een groep die leeg raakt, gaat mee; zonder delen zijn er geen voorwaarden. */
export function verwijderPlek(g: Geval, plek: Plek): Geval {
  const delen = g.voorwaarden?.delen ?? [];
  if (plek.length === 1) return metDelen(g, delen.filter((_, i) => i !== plek[0]));
  return metDelen(g, delen.flatMap((d, i) => {
    if (i !== plek[0] || !isGroep(d)) return [d];
    const rest = d.voorwaarden.filter((_, j) => j !== plek[1]);
    return rest.length ? [{ ...d, voorwaarden: rest }] : [];
  }));
}

/** Wat bewaard wordt: zonder voorwaarden die leeg zijn gebleven, en zonder lege groepen. Een lege uitkomst mag in een
 *  concept (de poort vraagt hem). */
export function gevalOmTeBewaren(g: Geval): Geval {
  const vol = (v: Voorwaarde) => v.termen.length > 0;
  const delen = (g.voorwaarden?.delen ?? []).flatMap((d): (Voorwaarde | Groep)[] => {
    if (!isGroep(d)) return vol(d) ? [d] : [];
    const vs = d.voorwaarden.filter(vol);
    return vs.length ? [{ ...d, voorwaarden: vs }] : [];
  });
  return { label: g.label.trim(), uitkomst: g.uitkomst, voorwaarden: delen.length ? { verband: g.voorwaarden!.verband, delen } : null };
}
