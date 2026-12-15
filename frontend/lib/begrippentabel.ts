// Wat nog zonder begrip is (plan begrippen-uit-markeringen, S2): de markeringen die nergens landen en niet in een
// voorstel van Lex zitten, per term, en per blok in de volgorde van de methode. Eerst de sokkel (subjecten en objecten),
// dan betrekkingen en feiten, dan variabelen, tijd en parameters, dan de regels; wat geen eigen begrip krijgt
// (brondefinities, voorwaarden, operatoren) staat ingeklapt eronder. De voorstellen staan bij *Te doen*, de begrippen in
// de lijst: hier staat alleen wat daartussen valt. Zuiver, zodat vitest het zonder DOM toetst.

import { jasVolgorde } from "./jas";
import { normTerm } from "./begripTermen";
import type { Betekenisgroep, BegripSamenvatting, Dekking, DekkingElement, GroepenAntwoord } from "./types";

export type BlokId = "sokkel" | "betrekkingen" | "variabelen" | "regels" | "voorwaarden" | "definities" | "operatoren" | "overig";

export interface Blok {
  id: BlokId;
  kop: string;
  uitleg: string;
  /** Een blok zonder eigen begrip staat ingeklapt. */
  ingeklapt: boolean;
  klassen: readonly string[];
}

/** De volgorde van de methode: eerst de sokkel, dan wat erop rust. */
export const BLOKKEN: readonly Blok[] = [
  { id: "sokkel", kop: "Subjecten en objecten", uitleg: "Wie en waarover: hier begin je.", ingeklapt: false,
    klassen: ["Rechtssubject", "Rechtsobject"] },
  { id: "betrekkingen", kop: "Rechtsbetrekkingen en rechtsfeiten", uitleg: "Wat tussen de subjecten geldt, en wat het doet ontstaan of eindigen.",
    ingeklapt: false, klassen: ["Rechtsbetrekking", "Rechtsfeit"] },
  { id: "variabelen", kop: "Variabelen, tijd en parameters", uitleg: "Een waarde of duur koppel je als waarde aan haar begrip.",
    ingeklapt: false, klassen: ["Variabele en variabelewaarde", "Tijdsaanduiding", "Parameter en parameterwaarde", "Plaatsaanduiding"] },
  { id: "regels", kop: "Regels", uitleg: "Het begrip van een regel werk je uit bij de afleidingsregels.",
    ingeklapt: false, klassen: ["Afleidingsregel", "Delegatiebevoegdheid en delegatie-invulling"] },
  { id: "definities", kop: "Brondefinities", uitleg: "Een brondefinitie is de definitie van een begrip, geen eigen begrip.", ingeklapt: true,
    klassen: ["Brondefinitie"] },
  { id: "voorwaarden", kop: "Voorwaarden", uitleg: "Een voorwaarde krijgt een omschrijving bij haar drager.", ingeklapt: true,
    klassen: ["Voorwaarde"] },
  { id: "operatoren", kop: "Operatoren", uitleg: "Een operator is een generiek begrip, of krijgt geen begrip.", ingeklapt: true,
    klassen: ["Operator"] },
  { id: "overig", kop: "Zonder klasse", uitleg: "Markeringen zonder bekende klasse.", ingeklapt: false, klassen: [] },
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
  kanWaarde: boolean;
}

function meestVoorkomend(klassen: string[]): string {
  const tel = new Map<string, number>();
  for (const k of klassen) if (k) tel.set(k, (tel.get(k) ?? 0) + 1);
  return [...tel.entries()].sort((a, b) => b[1] - a[1] || jasVolgorde(a[0]) - jasVolgorde(b[0]))[0]?.[0] ?? "";
}

const OPEN = (g: Betekenisgroep) => g.besluit === "open" || g.besluit === "geparkeerd";

/** De termen zonder begrip: elk element dat nog te verwerken is en in geen open voorstel van Lex zit, één keer. */
export function termenZonderBegrip(dekking: Dekking | null, groepen: GroepenAntwoord | null): TermRij[] {
  if (!dekking) return [];
  const inVoorstel = new Set((groepen?.groepen ?? []).filter(OPEN).flatMap((g) => g.leden.map((l) => l.element_id)));
  const perTerm = new Map<string, DekkingElement[]>();
  for (const e of dekking.elementen) {
    if (e.stand !== "te_verwerken" || inVoorstel.has(e.element_id)) continue;
    const k = `${blokVan(e.klasse)}\u0000${normTerm(e.tekst)}`;
    perTerm.set(k, [...(perTerm.get(k) ?? []), e]);
  }
  return [...perTerm].map(([k, elementen]) => {
    const [blok, term] = k.split("\u0000") as [BlokId, string];
    return { sleutel: `${blok}:${term}`, naam: zonderLidwoord(elementen[0].tekst), klasse: meestVoorkomend(elementen.map((e) => e.klasse)),
      blok, elementen, kanWaarde: elementen.some((e) => e.kan_waarde) };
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

/** De regel boven het blok: de landing (maat 1) en hoeveel begrippen af zijn (maat 2). */
export function landingTeller(d: Dekking | null): { geland: number; totaal: number; begrippenAf: number; begrippen: number } | null {
  if (!d) return null;
  const geland = d.geland ?? (d.totalen.gekoppeld + d.totalen.bij_drager + d.totalen.buiten_behandeling);
  return { geland, totaal: d.totaal, begrippenAf: d.begrippen?.af ?? 0, begrippen: d.begrippen?.totaal ?? 0 };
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

/** *Geen begrip (n)*: de markeringen die bewust buiten behandeling staan, met hun reden, op tekst. */
export function geenBegrip(d: Dekking | null): (DekkingElement & { buiten_behandeling: NonNullable<DekkingElement["buiten_behandeling"]> })[] {
  if (!d) return [];
  return d.elementen
    .filter((e): e is DekkingElement & { buiten_behandeling: NonNullable<DekkingElement["buiten_behandeling"]> } =>
      e.stand === "buiten_behandeling" && !!e.buiten_behandeling)
    .sort((a, b) => a.tekst.localeCompare(b.tekst, "nl"));
}
