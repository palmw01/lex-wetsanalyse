// Afleidingsregels (activiteit 3b, ADR-018): de vorm uit de api (`api/app/regel_contracts.py`, `regel_store._regel`),
// de namen die overal gelijk zijn, en de export. De regeltekst maakt de api (`regeltekst.py`): de frontend typt hem
// nooit na, zodat kaart, paneel en export dezelfde tekst tonen.

import { bronHref } from "@/lib/url";
import type { Stand } from "@/lib/status";

/** Dezelfde tonen als `StatusLabel` (`components/ui/Lijst`); `lib/` importeert geen componenten. */

export type RegelStatus = "concept" | "geaccordeerd" | "geaccordeerd_als_beleidsregel" | "afgewezen" | "vervangen";
export type RegelSoort = "rekenregel" | "beslisregel" | "specialisatie";
export type DragerRol = "grondslag" | "voorwaarde" | "invoer" | "uitvoer" | "tijd" | "context";
export type DragerBeoordeling = "open" | "akkoord" | "afgewezen";
export type VoorbeeldOordeel = "open" | "juist" | "onjuist" | "kan_niet";

interface Term { soort: "begrip" | "operator" | "tekst"; begrip_id?: string; tekst?: string }
/** Een voorwaarde over een geval van een andere regel ("bepaald volgens geval lid 5 van de regel aantal termijnen"). */
interface GevalVerwijzing { regel_id: string; geval: string }
interface Voorwaarde { tekst: string; element_ids?: string[]; niet?: boolean; geval_van?: GevalVerwijzing }
interface Voorwaarden { verband: "alle" | "een_van"; delen: (Voorwaarden | Voorwaarde)[] }
interface Geval { label: string; voorwaarden: Voorwaarden | null; uitkomst: Term[]; voorrang: number }
/** Een voorbeeld. Het oordeel, de maker en de beoordelaar zet de api: een nieuw voorbeeld is open, en een oordeel gaat via
 *  `beoordeelVoorbeeld` (maken en beoordelen zijn twee handelingen, e2e-run 20 nov 2026). */
export interface RegelVoorbeeld {
  geval: string; invoer: string; uitkomst: string; oordeel: VoorbeeldOordeel; toelichting: string;
  door?: string; beoordeeld_door?: string; beoordeeld_op?: string;
  /** Narekenbaar: de invoer per invoerbegrip en het geval van de regels eronder; een oudere api stuurt het niet. */
  waarden?: { begrip_id: string; waarde: string }[];
  van_geval?: GevalVerwijzing[];
}

/** De voorbeelden van één geval als tabel (V3, de vorm van de praktijk): een kolom per voorbeeld, een rij per
 *  invoerbegrip met zijn waarde. Alleen als minstens één voorbeeld zijn invoer per begrip noemt; anders `null`. */
export function voorbeeldTabel(regel: Regel, voorbeelden: RegelVoorbeeld[]):
  { kolommen: number[]; rijen: { begrip: string; waarden: string[] }[] } | null {
  if (!voorbeelden.some((v) => (v.waarden?.length ?? 0) > 0)) return null;
  const begrippen: string[] = [];
  for (const v of voorbeelden) for (const w of v.waarden ?? []) if (!begrippen.includes(w.begrip_id)) begrippen.push(w.begrip_id);
  return {
    kolommen: voorbeelden.map((v) => voorbeeldNr(regel, v)),
    rijen: begrippen.map((b) => ({
      begrip: begripNaam(regel, b),
      waarden: voorbeelden.map((v) => v.waarden?.find((w) => w.begrip_id === b)?.waarde ?? ""),
    })),
  };
}

interface RegelInhoud {
  soort: RegelSoort;
  regelbegrip_id: string;
  uitvoer_begrip_id: string;
  onderwerp_begrip_id: string;
  invoer: { begrip_id: string; rol: "invoer" | "parameter" }[];
  gevallen: Geval[];
  voorbeelden: RegelVoorbeeld[];
  toelichting: string;
  brontype: "wet" | "beleid";
  lidwoord: "de" | "het" | "";
  /** Wie de regel beheert (V4). Een regel zonder eigenaar draagt het veld niet. */
  eigenaar?: string;
}

export interface RegelDrager {
  id: string;
  element_id: string;
  rol: DragerRol;
  geval: string;
  bewijs: Record<string, unknown> | null;
  beoordeling: DragerBeoordeling;
  beoordeeld_door: string | null;
  /** De grond van het oordeel; een oudere api stuurt hem niet. */
  motivering?: string;
  /** Van `begrip_store.actualiteit`: is de dragende passage nog dezelfde? */
  actualiteit?: "actueel" | "gewijzigd" | "verworpen" | "verdwenen" | string;
  /** Bij `verdwenen`: de annotatie van de markering werd verwijderd (`bronVerwijderdZin`). */
  bron_verwijderd?: import("./annotatiePrullenbak").BronVerwijderd;
  /** De bronnode van de markering met de weg naar de wettekst (`annotatie_v2_store.bronreferentie`): de jci waar de BWB er
   *  een toekent, anders het anker op de toestandspagina. Een oudere api stuurt het niet. */
  bron?: RegelBron;
}

export interface RegelBron {
  bron_iri: string; jci: string; url: string; bron_url: string; vindplaats: string; label: string; bwb_id: string;
  soort: "jci" | "anker" | "geen";
}

/** De link naar de wettekst van een drager: de jci (met de toestand), anders het anker; zonder beide niets (geen
 *  verzonnen link). Via `bronHref`, dezelfde poort als elke andere bronlink. */
export function bronLink(b: RegelBron | undefined): string {
  if (!b) return "";
  return bronHref(b.jci || b.url || b.bron_url) ?? "";
}

/** De tekst en vindplaats van een drager, uit het bewijs (de stand bij het vastleggen). */
export function dragerTekst(d: RegelDrager): { tekst: string; vindplaats: string } {
  const b = (d.bewijs ?? {}) as { tekst?: string; vindplaats?: string };
  return { tekst: b.tekst ?? "", vindplaats: b.vindplaats || d.bron?.vindplaats || d.bron?.label || "" };
}

export interface Regel {
  id: string;
  werkgebied_id: string;
  status: RegelStatus;
  /** De ene status op het scherm met de reden van *Te doen* (`lib/status.ts`); de api bepaalt hem. */
  stand?: Stand;
  revisie: number;
  herkomst: "lex" | "jurist" | "import" | "regelspecialist";
  opvolger_van: string | null;
  /** De regel die deze verving (status `vervangen`); een oudere api stuurt het niet. */
  vervangen_door?: string | null;
  /** De opvolging met namen: wie deze regel verving en welke regels hij verving. Een oudere api stuurt het niet. */
  opvolging?: { vervangen_door: { id: string; naam: string } | null; vervangt: { id: string; naam: string }[] };
  inhoud: RegelInhoud;
  /** De naam van het regelbegrip ("bepalen termijnbedrag") en van de uitvoer. */
  naam: string;
  uitvoer: string;
  regeltekst: { tekst: string; markdown: string; gevallen: { label: string; tekst: string }[] };
  begrippen: Record<string, { id: string; naam: string; status: string }>;
  dragers: RegelDrager[];
  /** De poort. `vraagt`: wat accorderen daarna nog vraagt (de reden); een oudere api stuurt het niet. */
  accorderen: { mag: boolean; redenen: string[]; vraagt?: string[] };
  signalen: string[];
  /** Hoeveel open punten aan de regel of een geval hangen, en hoeveel daarvan nog open zijn (R3). Een oudere api stuurt
   *  het niet. */
  open_punten?: { open: number; totaal: number; bij_voorganger?: number };
  /** Wat Lex bij de voorbeelden narekent (G16 stap 2, api `regel_rekenen`): een voorspelling, nooit een oordeel. Een
   *  oudere api stuurt het niet. */
  rekenen?: RegelRekenen;
  aangemaakt_door: string;
  aangemaakt: string | null;
  gewijzigd: string | null;
  geaccordeerd_door: string | null;
  geaccordeerd_op: string | null;
  geaccordeerd_revisie: number | null;
}

/** De signalen van de keten (api `regel_store.keten`). De werkplek toont `melding`; een soort die ze niet kent, telt gewoon mee. */
interface KetenSignaal {
  soort: "zelfde_uitvoer" | "regelbegrip_meer_uitvoeren" | "voorwaarde_herhaald" | "kring";
  code?: string; regel_ids: string[]; begrip_id?: string; element_ids?: string[]; melding: string;
}
export interface RegelKeten {
  regels: { id: string; naam: string; uitvoer: string; status: RegelStatus; soort: RegelSoort; gevallen: number; brontype: "wet" | "beleid" }[];
  /** Van onder naar boven: een regel staat na alles waarvan hij de uitkomst gebruikt. */
  volgorde: string[];
  /** `via`: de invoer, of een voorwaarde over een geval van de andere regel (`gevallen`: welk geval, in welk geval). */
  pijlen: { van: string; naar: string; begrip_id: string; via?: "invoer" | "voorwaarde";
    gevallen?: { van_geval: string; in_geval: string }[] }[];
  basisgegevens: { begrip_id: string; naam: string }[];
  signalen: KetenSignaal[];
}

export interface RegelRevisie {
  revisie: number; actie: string; detail: string | null; status: RegelStatus; actor: string; tijdstip: string | null;
}

export const REGEL_STATUS_LABEL: Record<RegelStatus, string> = {
  concept: "Concept",
  geaccordeerd: "Geaccordeerd",
  geaccordeerd_als_beleidsregel: "Geaccordeerd als beleidsregel",
  afgewezen: "Afgewezen",
  vervangen: "Vervangen",
};

export const REGEL_SOORT_LABEL: Record<RegelSoort, string> = {
  rekenregel: "Rekenregel", beslisregel: "Beslisregel", specialisatie: "Specialisatie",
};

export const DRAGER_ROL_LABEL: Record<DragerRol, string> = {
  grondslag: "Grondslag", voorwaarde: "Voorwaarde", invoer: "Invoer", uitvoer: "Uitvoer", tijd: "Tijd", context: "Context",
};

export const DRAGER_BEOORDELING_LABEL: Record<DragerBeoordeling, string> = {
  open: "Te beoordelen", akkoord: "Akkoord", afgewezen: "Afgewezen",
};

export const VOORBEELD_OORDEEL_LABEL: Record<VoorbeeldOordeel, string> = {
  open: "Nog niet beoordeeld", juist: "Juist", onjuist: "Niet juist", kan_niet: "Kan zich niet voordoen",
};

export const HERKOMST_LABEL: Record<Regel["herkomst"], string> = {
  lex: "Voorstel van Lex", jurist: "Opgesteld door de jurist", import: "Geïmporteerd",
  regelspecialist: "Opgesteld door de regelspecialist",
};

/** Wat de evaluator per voorbeeld uitrekent (api `regel_rekenen.reken`). `stand` `berekend`: `uitkomst` is wat Lex
 *  uitrekent (`null` als geen geval geldt); anders zegt `reden` waarom niet. Nooit een gok. */
export interface RegelBerekend {
  stand: "berekend" | "niet_te_rekenen" | "geen_invoer";
  geval: string | null;
  uitkomst: string | null;
  stappen: string[];
  reden?: string;
}
interface RegelRekenen {
  /** Kan de evaluator deze regel narekenen? Zo niet, dan zeggen `redenen` waarom (één keer, bovenaan). */
  kan: boolean;
  redenen: string[];
  voorbeelden: { nr: number; berekend: RegelBerekend; berekend_wijkt_af: string | null }[];
}

/** De regel "Lex rekent: …" bij een voorbeeld, of null als er niets te zeggen is. Is de regel niet rekenbaar, dan staat
 *  de reden één keer boven de voorbeelden (`rekenenNiet`), niet bij elk voorbeeld. */
export function lexRekent(r: Pick<Regel, "rekenen" | "inhoud">, nr: number):
  { tekst: string; wijktAf: string | null; stappen: string[] } | null {
  const rek = r.rekenen;
  if (!rek?.kan) return null;
  const v = rek.voorbeelden.find((x) => x.nr === nr);
  if (!v) return null;
  const b = v.berekend;
  const geval = b.geval && r.inhoud.gevallen.length > 1 ? ` (geval ${b.geval})` : "";
  const tekst = b.stand !== "berekend" ? `Lex rekent niet: ${b.reden ?? "onbekend waarom"}`
    : b.uitkomst === null ? "Lex rekent: geen geval geldt" : `Lex rekent: ${b.uitkomst}${geval}`;
  return { tekst, wijktAf: v.berekend_wijkt_af, stappen: b.stappen };
}

/** De reden waarom Lex de voorbeelden van deze regel niet narekent, of null als hij dat wel doet (of de api het niet
 *  zegt). */
export function rekenenNiet(r: Pick<Regel, "rekenen">): string | null {
  if (!r.rekenen || r.rekenen.kan) return null;
  return `Lex rekent niet mee: ${r.rekenen.redenen.join(" ") || "deze regel is niet na te rekenen."}`;
}

/** Het nummer van een voorbeeld voor de api (`…/voorbeelden/{nr}/oordeel`): de plek in de lijst, vanaf 1. */
export function voorbeeldNr(r: Pick<Regel, "inhoud">, v: RegelVoorbeeld): number {
  return r.inhoud.voorbeelden.indexOf(v) + 1;
}

/** De labels van de gevallen, voor een keuzelijst ("" = de hele regel). */
export function gevalLabels(r: Pick<Regel, "inhoud">): string[] {
  return r.inhoud.gevallen.map((g) => g.label).filter(Boolean);
}

/** Is de regel nog te beoordelen (niet afgewezen of vervangen, niet geaccordeerd)? */
export function isOpen(r: Pick<Regel, "status">): boolean {
  return r.status === "concept";
}

export function isGeaccordeerd(r: Pick<Regel, "status">): boolean {
  return r.status === "geaccordeerd" || r.status === "geaccordeerd_als_beleidsregel";
}

/** De naam van een begrip zoals de regel hem kent, of het id als het begrip er (nog) niet is. */
export function begripNaam(r: Pick<Regel, "begrippen">, id: string): string {
  return r.begrippen[id]?.naam || id;
}

/** De voorbeelden van één geval (leeg label bij een regel met één geval). */
export function voorbeeldenBij(r: Pick<Regel, "inhoud">, geval: string): RegelVoorbeeld[] {
  const enkel = r.inhoud.gevallen.length === 1;
  return r.inhoud.voorbeelden.filter((v) => enkel || (v.geval || "") === geval);
}

/** De regels die een begrip afleiden (de uitvoer) en die het gebruiken (invoer of in een uitkomst), voor de begripskaart
 *  (U4). Afgewezen en vervangen regels tellen niet mee. */
export function regelsBijBegrip(regels: Regel[], begripId: string): { afgeleidDoor: Regel[]; gebruiktIn: Regel[] } {
  const actief = regels.filter((r) => r.status !== "afgewezen" && r.status !== "vervangen");
  return {
    afgeleidDoor: actief.filter((r) => r.inhoud.uitvoer_begrip_id === begripId),
    gebruiktIn: actief.filter((r) => r.inhoud.uitvoer_begrip_id !== begripId && (
      r.inhoud.invoer.some((i) => i.begrip_id === begripId)
      || r.inhoud.gevallen.some((g) => g.uitkomst.some((t) => t.begrip_id === begripId)))),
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



/** Een regelbegrip heet "bepalen <uitvoer>" (handleiding 3b; skill `afleidingsregels.md`), niet "bepalen van de …"
 *  (gat `regelbegrip_bepalen_van`): de vorm die de regels-agent herkent (`regels_kern.regelbegrip_kern`). */
export function isRegelbegripNaam(naam: string): boolean {
  return /^bepalen\s+\S/i.test(naam.trim()) && !/^bepalen\s+van\s/i.test(naam.trim());
}

/** De voorgestelde naam van het regelbegrip bij een term: "bepalen gelijke termijnen". Een lange term is een zin uit de
 *  wet en geen uitvoer; dan alleen "bepalen ", en de jurist vult de uitvoer in. */
export function regelbegripVoorstel(term: string): string {
  const t = term.trim().replace(/^(de|het|een)\s+/i, "");
  return t && t.length <= 40 && !/\s(is|zijn|wordt|worden|vervalt|bedraagt|geldt)\s/i.test(` ${t} `) ? `bepalen ${t}` : "bepalen ";
}
