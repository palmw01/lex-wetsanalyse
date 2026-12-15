// Wat een beurt vraagt, als één waarde.
//
// `verstuur` had zeven positionele parameters, en elke knop telde `undefined`s af tot zijn plek. Een verzoek is nu een
// object: wat erin staat gaat mee, de rest niet. Omdat het een waarde is kan een beurt hem later ook opnieuw sturen.
// Hoe het verzoek de run-aanvraag wordt (`startOpties`) en wat het user-bericht draagt (`userVelden`) staat hier puur,
// zodat vitest het kan toetsen.

import type { startRun } from "./api";
import type { AgentDoelInvoer, RegieOpdracht } from "./types";
import { antwoordOp, type IntakeActie } from "./vraagkaart";
import { actieVerzoek, verzoekVan, type Onderwerp, type VraagLexActie, isObjectOnderwerp } from "./vraagLex";

/** De knop bij een voorstel van Lex (fase B en C): het werkgebied en wat de analist bevestigde. */
export interface WerkgebiedAnnoteren {
  werkgebiedId: string;
  bevestigd?: number;
  modus?: "werkgebied_annoteren" | "begrippen_verdiepen";
  /** Alleen de bronnen onder de deelvragen (met `deelvraagId`: onder die ene), uit de bevestiging. */
  bereik?: "deelvragen";
  deelvraagId?: string;
  /** Bij meedenken: de inhoud van de werkvoorraad uit de bevestiging (spoor M). */
  werkvoorraadId?: string;
}

export interface BeurtVerzoek {
  /** De vraag; zonder prompt geldt wat er in het invoerveld staat. */
  prompt?: string;
  /** De bepaling, als die al vaststaat (zie `startRun`). */
  doel?: AgentDoelInvoer;
  /** "opnieuw" = de jurist vraagt expliciet om een nieuwe ronde op een al geannoteerd artikel; zonder doel betekent dat
   *  niets (de agent weet dan nog niet welk). */
  hergebruik?: "opnieuw";
  /** Meerdere onderdelen van één artikel: één run, elk onderdeel een eigen laag. */
  doelen?: AgentDoelInvoer[];
  annoteren?: WerkgebiedAnnoteren;
  /** Een klik op een vraagkaartje (activiteit 1, de bronselectie). */
  intake?: IntakeActie;
  /** Een suggestie met een actie: een vaste route, zonder model. */
  actie?: VraagLexActie;
  /** Een lijstcommando (`/regelingen`, `lib/lijst.ts`): alleen de actie, zonder werkgebied of onderwerp, want dezelfde
   *  lijst geldt overal. */
  lijst?: VraagLexActie;
  /** De knop bij een regie (ADR-012): het bevestigde plan van een regie over deelgesprekken. */
  regie?: { werkgebiedId: string; opdracht: RegieOpdracht; planId: string;
    /** Het plan volgt de werkvolgorde van het werkgebied (fase 4d, G11): de knop start `regie_uitwerken`. */
    volgorde?: boolean };
}

export type StartOpties = NonNullable<Parameters<typeof startRun>[2]>;

/** Waar een beurt staat: het werkgebied van het gesprek en het onderwerp (de chip). */
interface BeurtPlek { werkgebiedId?: string | null; onderwerp?: Onderwerp }

/** Een vaste route: de run-aanvraag als het verzoek erbij hoort, anders `null`. */
type VasteRoute = (v: BeurtVerzoek, plek: BeurtPlek) => StartOpties | null;

// Een lijst: alleen de actie. Een onderwerp of werkgebied verandert de lijst niet, en een markering zou er een
// adviesvraag van maken.
const lijstRoute: VasteRoute = ({ lijst }) => (lijst ? { actie: lijst } : null);

/** De actie van een regie per opdracht, buiten de werkvolgorde; wat hier niet staat, is annoteren. */
const REGIE_ACTIE: Partial<Record<RegieOpdracht, VraagLexActie>> = { bronnen: "regie_bronnen", begrippen_uitwerken: "regie_begrippen" };

// Een regie: het plan uit de bevestiging, op het werkgebied van de bevestiging.
const regieRoute: VasteRoute = ({ regie }) => (regie
  ? { actie: regie.volgorde ? "regie_uitwerken" : REGIE_ACTIE[regie.opdracht] ?? "regie_annoteren",
      werkgebied_id: regie.werkgebiedId,
      plan_id: regie.planId }
  : null);

// Het werkgebied annoteren (fase B) is een eigen opdracht: geen context, geen doel, het werkgebied uit de bevestiging
// (een oud gesprek kan buiten de context van dat werkgebied staan).
const annoteerRoute: VasteRoute = ({ annoteren: a }) => (a
  ? { modus: a.modus ?? "werkgebied_annoteren", werkgebied_id: a.werkgebiedId,
      ...(a.bevestigd !== undefined ? { bevestigd: a.bevestigd } : {}),
      ...(a.bereik ? { bereik: a.bereik } : {}),
      ...(a.deelvraagId ? { deelvraag_id: a.deelvraagId } : {}),
      ...(a.werkvoorraadId ? { werkvoorraad_id: a.werkvoorraadId } : {}) }
  : null);

// Een klik op een vraagkaartje: geen context en geen doel; het werkgebied van het gesprek mag mee.
const intakeRoute: VasteRoute = ({ intake }, { werkgebiedId }) => (intake
  ? { intake_actie: intake, ...(werkgebiedId ? { werkgebied_id: werkgebiedId } : {}) }
  : null);

const actieRoute: VasteRoute = ({ actie }, { werkgebiedId, onderwerp }) => {
  if (!actie) return null;
  // Een suggestie met een actie: een vaste route op het werkgebied van het onderwerp, zonder model.
  if (isObjectOnderwerp(onderwerp)) return { ...actieVerzoek(onderwerp, actie), werkgebied_id: onderwerp.werkgebied_id };
  // Een actie op een bepaling (*Werk dit diagram uit*, fase 4d): de bepaling gaat mee, want daar gaat de workflow over.
  if (onderwerp?.soort === "bepaling") {
    const wg = onderwerp.werkgebied_id || werkgebiedId;
    return wg ? { ...actieVerzoek(onderwerp, actie), werkgebied_id: wg } : null;
  }
  // Een werkgebiedsuggestie: dezelfde vaste handeling, op het werkgebied van het gesprek.
  return werkgebiedId ? { actie, werkgebied_id: werkgebiedId } : null;
};

/** In deze volgorde: de eerste die past, wint. */
const VASTE_ROUTES: VasteRoute[] = [lijstRoute, regieRoute, annoteerRoute, intakeRoute, actieRoute];

/** De run-aanvraag bij een verzoek. `onderwerp` is waar de vraag over gaat (de chip), `werkgebiedId` het werkgebied van
 *  het gesprek. */
export function startOpties(v: BeurtVerzoek, plek: BeurtPlek): StartOpties | undefined {
  for (const route of VASTE_ROUTES) {
    const opties = route(v, plek);
    if (opties) return opties;
  }
  // Een vraag bij een markering gaat als advies, een ander object als `onderwerp` (`lib/vraagLex.ts`). Een vraag over
  // een onderwerp draagt nooit een doel: die route annoteert niet.
  const extra = doelOpties(v, plek.onderwerp);
  return plek.werkgebiedId ? { ...extra, werkgebied_id: plek.werkgebiedId } : extra;
}

/** De vraag met haar onderwerp, en wat er te annoteren is. */
function doelOpties({ doel, doelen, hergebruik }: BeurtVerzoek, onderwerp: Onderwerp | undefined): StartOpties | undefined {
  const basis = onderwerp ? verzoekVan(onderwerp) : undefined;
  const metHergebruik = hergebruik ? { hergebruik } : {};
  // Meerdere onderdelen van één artikel: één run, elk onderdeel een eigen laag.
  if (doelen?.length && !onderwerp) return { ...basis, doelen };
  if (doel && !onderwerp) return { ...basis, doel, ...metHergebruik };
  // *Annoteer dit onderdeel* bij een bepaling (ontdubbelen PR 5): de annotatieweg met het doel, zonder het onderwerp.
  if (doel && onderwerp?.soort === "bepaling") return { doel, ...metHergebruik };
  return basis;
}

/** Een knop bij een voorstel van Lex beantwoordt dat voorstel; daarna staat er geen knop meer. */
export function bevestigt(v: BeurtVerzoek): boolean {
  return v.annoteren?.bevestigd !== undefined || v.regie !== undefined;
}

/** Wat het user-bericht draagt. De chip is UI-state en reist niet mee naar de api, dus de contextregel staat in de
 *  tekst; zonder die regel leest een herladen gesprek als een losse vraag zonder onderwerp. */
export function userVelden(v: BeurtVerzoek, prompt: string, contextLabel: string): Record<string, unknown> {
  return { tekst: contextLabel ? `Bij ${contextLabel}: ${prompt}` : prompt,
    // Een klik op een vraagkaartje: zo staat het antwoord na herladen weer in de Vragen-kaart.
    ...(v.intake ? { intake_antwoord: antwoordOp(v.intake) } : {}),
    ...(bevestigt(v) ? { bevestiging_antwoord: { keuze: "gestart" } } : {}) };
}
