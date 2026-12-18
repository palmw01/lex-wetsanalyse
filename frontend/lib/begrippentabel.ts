// Wat nog zonder begrip is (plan begrippen-uit-markeringen, S2): de markeringen die nergens landen en niet in een
// voorstel van Lex zitten, per term, en per blok in de volgorde van de methode. Eerst de sokkel (subjecten en objecten),
// dan betrekkingen en feiten, dan variabelen, tijd en parameters, dan de regels; wat geen eigen begrip krijgt
// (brondefinities, voorwaarden, operatoren) staat eronder, in een eigen blok. De voorstellen staan bij *Te doen*, de begrippen in
// de lijst: hier staat alleen wat daartussen valt. Zuiver, zodat vitest het zonder DOM toetst.

import { jasVolgorde } from "./jas";
import { normTerm } from "./begripTermen";
import type { Betekenisgroep, BegripSamenvatting, Dekking, DekkingElement, GroepenAntwoord } from "./types";

export type BlokId = "sokkel" | "betrekkingen" | "variabelen" | "regels" | "voorwaarden" | "definities" | "operatoren" | "overig";

export interface Blok {
  id: BlokId;
  kop: string;
  uitleg: string;
  klassen: readonly string[];
}

/** De volgorde van de methode: eerst de sokkel, dan wat erop rust. */
export const BLOKKEN: readonly Blok[] = [
  { id: "sokkel", kop: "Subjecten en objecten", uitleg: "Wie en waarover: hier begin je.",
    klassen: ["Rechtssubject", "Rechtsobject"] },
  { id: "betrekkingen", kop: "Rechtsbetrekkingen en rechtsfeiten", uitleg: "Wat tussen de subjecten geldt, en wat het doet ontstaan of eindigen.",
    klassen: ["Rechtsbetrekking", "Rechtsfeit"] },
  { id: "variabelen", kop: "Variabelen, tijd en parameters", uitleg: "Een waarde of duur koppel je als waarde aan haar begrip.",
    klassen: ["Variabele en variabelewaarde", "Tijdsaanduiding", "Parameter en parameterwaarde", "Plaatsaanduiding"] },
  { id: "regels", kop: "Regels", uitleg: "Het begrip van een regel werk je uit bij de afleidingsregels.",
    klassen: ["Afleidingsregel", "Delegatiebevoegdheid en delegatie-invulling"] },
  { id: "definities", kop: "Brondefinities", uitleg: "Een brondefinitie is de definitie van een begrip, geen eigen begrip.",
    klassen: ["Brondefinitie"] },
  { id: "voorwaarden", kop: "Voorwaarden", uitleg: "Een voorwaarde krijgt een omschrijving bij haar drager.",
    klassen: ["Voorwaarde"] },
  { id: "operatoren", kop: "Operatoren", uitleg: "Een operator is een generiek begrip, of krijgt geen begrip.",
    klassen: ["Operator"] },
  { id: "overig", kop: "Zonder klasse", uitleg: "Markeringen zonder bekende klasse.", klassen: [] },
];

export function blokVan(klasse: string | undefined): BlokId {
  return BLOKKEN.find((b) => b.klassen.includes(klasse?.trim() ?? ""))?.id ?? "overig";
}

/** Eén term zonder begrip: de markeringen met dezelfde tekst (zonder lidwoord en hoofdletters) in één blok. */
export interface TermRij {
  sleutel: string;
  naam: string;
  klasse: string;
  blok: BlokId;
  elementen: DekkingElement[];
  /** Mag een markering als waarde bij een begrip landen (skill `ook_waarde`)? */
  kanWaarde: boolean;  /** De begrippen die een markering van deze term al aanduidt (alleen bij *Alle markeringen*, `termenVoorBegrip`). */
  begrippen?: string[];
}

function meestVoorkomend(klassen: string[]): string {
  const tel = new Map<string, number>();
  for (const k of klassen) if (k) tel.set(k, (tel.get(k) ?? 0) + 1);
  return [...tel.entries()].sort((a, b) => b[1] - a[1] || jasVolgorde(a[0]) - jasVolgorde(b[0]))[0]?.[0] ?? "";
}

const OPEN = (g: Betekenisgroep) => g.besluit === "open" || g.besluit === "geparkeerd";

/** De termen zonder begrip: elk akkoord bevonden element dat nog te verwerken is en in geen open voorstel van Lex zit,
 *  één keer. Een markering die nog niet beoordeeld is, telt niet: een begrip rust op wat een jurist goedkeurde (vraag
 *  gebruiker 17 dec 2026). */
export function termenZonderBegrip(dekking: Dekking | null, groepen: GroepenAntwoord | null): TermRij[] {
  if (!dekking) return [];
  const inVoorstel = new Set((groepen?.groepen ?? []).filter(OPEN).flatMap((g) => g.leden.map((l) => l.element_id)));
  return perTerm(dekking.elementen.filter((e) =>
    e.stand === "te_verwerken" && e.beoordeeld !== false && !inVoorstel.has(e.element_id)));
}

/** De markeringen die je aan een bestaand begrip kunt toevoegen (*Passages toevoegen*, vraag gebruiker 17 dec 2026): met
 *  `alle` elk akkoord bevonden element dat niet onder *Geen begrip* staat en nog niet bij dit begrip hoort – een passage die
 *  al een ander begrip aanduidt kan de definitie van dit begrip dragen –, anders alleen de termen zonder begrip. Bij
 *  `alle` noemt de rij de begrippen die de term al aanduidt. */
export function termenVoorBegrip(dekking: Dekking | null, groepen: GroepenAntwoord | null, begripId: string,
  alle: boolean): TermRij[] {
  if (!dekking) return [];
  const bijDit = (e: DekkingElement) => e.begrippen.some((b) => b.begrip_id === begripId);
  if (!alle) return termenZonderBegrip({ ...dekking, elementen: dekking.elementen.filter((e) => !bijDit(e)) }, groepen);
  return perTerm(dekking.elementen.filter((e) =>
    e.stand !== "buiten_behandeling" && e.beoordeeld !== false && !bijDit(e))).map((r) => {
    const namen = [...new Set(r.elementen.flatMap((e) => e.begrippen.map((b) => b.naam)))];
    return namen.length ? { ...r, begrippen: namen } : r;
  });
}

/** De afleidingsregel-markeringen zonder regel (de tab *Markeringen* van de afleidingsregels; handleiding 3b: een
 *  formulering die je als afleidingsregel classificeert, krijgt eerst een begrip "bepalen <uitvoer>" en dan de regel met
 *  de begrippen als invoer en uitvoer). Elk akkoord bevonden element van het blok *Regels* dat niet onder *Geen begrip*
 *  staat en geen passage is van een regel die nog geldt (niet afgewezen of vervangen). */
export function termenZonderRegel(dekking: Dekking | null,
  regels: readonly { status: string; passages: readonly { element_id: string }[] }[]): TermRij[] {
  if (!dekking) return [];
  const gedragen = new Set(regels.filter((r) => r.status !== "afgewezen" && r.status !== "vervangen")
    .flatMap((r) => r.passages.map((d) => d.element_id)));
  return perTerm(dekking.elementen.filter((e) => blokVan(e.klasse) === "regels" && e.stand !== "buiten_behandeling"
    && e.beoordeeld !== false && !gedragen.has(e.element_id)), uitvoerVan);
}

/** Een afleidingsregel groepeert op wat zij afleidt (besluit gebruiker 18 dec 2026: één regel per uitvoer), zonder
 *  benoemde uitvoer op haar tekst. Zo staan "zoveel gelijke termijnen als …" en "gelijke termijnen" niet onder
 *  dezelfde term als ze iets anders afleiden, en wel als ze hetzelfde afleiden. */
export function uitvoerVan(e: DekkingElement): string {
  return e.afleidt?.trim() || e.tekst;
}

function perTerm(elementen: readonly DekkingElement[], termVan: (e: DekkingElement) => string = (e) => e.tekst): TermRij[] {
  const groep = new Map<string, DekkingElement[]>();
  for (const e of elementen) {
    const k = `${blokVan(e.klasse)}\u0000${normTerm(termVan(e))}`;
    groep.set(k, [...(groep.get(k) ?? []), e]);
  }
  return [...groep].map(([k, leden]) => {
    const [blok, term] = k.split("\u0000") as [BlokId, string];
    return { sleutel: `${blok}:${term}`, naam: zonderLidwoord(termVan(leden[0])), klasse: meestVoorkomend(leden.map((e) => e.klasse)),
      blok, elementen: leden, kanWaarde: leden.some((e) => e.kan_waarde) };
  });
}

/** De markering zonder lidwoord vooraan: de naam van een begrip begint met het woord dat de kern draagt, en de lijst
 *  leest dan als een lijst termen in plaats van tekstfragmenten (review Termijnen, 15 dec 2026). */
export function zonderLidwoord(tekst: string): string {
  const t = tekst.trim();
  return t.replace(/^(de|het|een|die|deze|dat|dit)\s+(?=\S)/i, "") || t;
}

/** De termen per blok, in de volgorde van de methode; de grootste term eerst, dan op naam. Een leeg blok valt weg. */
export function perBlok(rijen: readonly TermRij[]): { blok: Blok; rijen: TermRij[] }[] {
  return BLOKKEN.map((blok) => ({
    blok,
    rijen: rijen.filter((r) => r.blok === blok.id).sort((a, b) => b.elementen.length - a.elementen.length || a.naam.localeCompare(b.naam, "nl")),
  })).filter((b) => b.rijen.length > 0);
}

/** De begrippen waaraan je een term kunt koppelen: niet vervangen en geen regelbegrip, op naam. */
export function koppelbaar(begrippen: readonly BegripSamenvatting[]): BegripSamenvatting[] {
  return begrippen.filter((b) => b.status !== "vervangen" && !b.regelbegrip)
    .sort((a, b) => a.inhoud.naam.localeCompare(b.inhoud.naam, "nl"));
}

/** *Samen één begrip* (plan annotaties-en-begrippen-scheiden A4): de markeringen van de gekozen termen samen, elk één
 *  keer, in de volgorde van de rijen; de naam van de eerste gekozen term is het voorstel voor de naam. */
export function samenGekozen(rijen: readonly TermRij[], gekozen: ReadonlySet<string>): { naam: string; elementIds: string[] } {
  const termen = rijen.filter((r) => gekozen.has(r.sleutel));
  const ids = [...new Set(termen.flatMap((r) => r.elementen.map((e) => e.element_id)))];
  return { naam: termen[0]?.naam ?? "", elementIds: ids };
}

/** *Geen begrip*: de markeringen die bewust buiten behandeling staan, met hun reden, op tekst. */
export function geenBegrip(d: Dekking | null): (DekkingElement & { buiten_behandeling: NonNullable<DekkingElement["buiten_behandeling"]> })[] {
  if (!d) return [];
  return d.elementen
    .filter((e): e is DekkingElement & { buiten_behandeling: NonNullable<DekkingElement["buiten_behandeling"]> } =>
      e.stand === "buiten_behandeling" && !!e.buiten_behandeling)
    .sort((a, b) => a.tekst.localeCompare(b.tekst, "nl"));
}
