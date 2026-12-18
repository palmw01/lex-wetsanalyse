// De werkgebiedpagina als project (spoor G2): de tabs als echte paden, de detailpagina's eronder, en
// de artefactkaarten. Zuiver, zodat vitest het zonder DOM toetst; de componenten lezen alleen.

import { aantal } from "./aantal";
import type { BegripSamenvatting, BronKandidaat, Werkgebied } from "./types";
import { isGeaccordeerd, type Regel } from "./regels";
import type { Scenario } from "./scenario";
import { isOpen } from "./bronKandidaten";
import { parseStand } from "./status";
import type { OpenPunt } from "./openPunten";
import type { BronselectieOverzicht } from "./bronselectie";

/** Dezelfde tonen als `StatusLabel` (`components/ui/Lijst`); `lib/` importeert geen componenten. */
type StatusToon = "groen" | "geel" | "neutraal";

export const PROJECT_TABS = [
  { key: "overzicht", label: "Overzicht" },
  { key: "gesprekken", label: "Gesprekken" },
  { key: "bronnen", label: "Bronnen" },
  { key: "artefacten", label: "Artefacten" },
  // De eigen documenten die in het werkgebied gedeeld zijn (ADR-019, plan fase 5, 5e); alleen met de proefvlag
  // `documenten` (`ProjectKop` laat de tab anders weg).
  { key: "documenten", label: "Documenten" },
  // De tijdlijn van het werkgebied: wie wat deed, nieuwste eerst (vijfde tab, besluit gebruiker 3 nov 2026).
  { key: "historie", label: "Historie" },
] as const;
export type ProjectTab = (typeof PROJECT_TABS)[number]["key"];

/** De artefacten van een werkgebied: bestaande zelfstandige objecten, als projectproduct getoond (besluit
 *  26 okt 2026, geen eigen tabel). Sinds R2 (ADR-018) ook de afleidingsregels, als keten, en sinds G1 (plan
 *  methode-gaten) de open punten: één lijst van wat de analyse niet stil mag beslissen. */
/** Sinds fase 2b (G10b, plan methode-gaten) ook de juridische scenario's, na het dossier: de methode vraagt ze in
 *  activiteit 1, vóór de bronnen. */
export const ARTEFACT_SOORTEN = ["dossier", "scenarios", "bronselectie", "annotaties", "begrippen", "regels", "open-punten"] as const;
export type ArtefactSoort = (typeof ARTEFACT_SOORTEN)[number];
/** De naam van elk artefact van een werkgebied, overal gelijk: kaart, kop van de pagina, kruimelpad en filter. Een
 *  artefact van het werkgebied is een verzameling, dus de naam is de titel, en het werkgebied staat er niet in: dat
 *  noemen de kop van het project en het kruimelpad al (besluit gebruiker 7 nov 2026, `artefactKop` in `lib/artefact.ts`). */
export const ARTEFACT_LABEL: Record<ArtefactSoort, string> = {
  dossier: "Analysedossier", bronselectie: "Bronselectie", annotaties: "JAS-annotaties", begrippen: "Begrippenkader",
  regels: "Afleidingsregels", scenarios: "Juridische scenario's", "open-punten": "Open punten",
};

export function isArtefactSoort(s: string | undefined): s is ArtefactSoort {
  return ARTEFACT_SOORTEN.some((a) => a === s);
}

const basis = (id: string) => `/werkgebieden/${encodeURIComponent(id)}`;

export function projectPad(id: string, tab: ProjectTab = "overzicht"): string {
  return tab === "overzicht" ? basis(id) : `${basis(id)}/${tab}`;
}

export function historiePad(id: string): string {
  return `${basis(id)}/historie`;
}

export function voorstellenPad(id: string): string {
  return `${basis(id)}/bronnen/voorstellen`;
}

/** Eén afleidingsregel op een eigen pagina binnen zijn werkgebied (ADR-018), zoals een begrip. */
export function regelPad(id: string, regelId: string): string {
  return `${basis(id)}/regels/${encodeURIComponent(regelId)}`;
}

/** Eén juridisch scenario op een eigen pagina binnen zijn werkgebied (G10b), zoals een afleidingsregel. */
export function scenarioPad(id: string, scenarioId: string): string {
  return `${basis(id)}/scenarios/${encodeURIComponent(scenarioId)}`;
}

export function deelvraagPad(id: string, deelvraagId: string): string {
  return `${basis(id)}/deelvragen/${encodeURIComponent(deelvraagId)}`;
}

/** De tabs van het artefact Analysedossier (G4, plan methode-gaten fase 3): het dossier zelf, de herleiding van elk
 *  resultaat tot zijn bron, en (3c) de toets. Een nieuwe tab is een regel hier; `DOSSIER_TABS` zegt welke er al staan. */
const DOSSIER_DELEN = ["overzicht", "herleiding", "toets"] as const;
export type DossierDeel = (typeof DOSSIER_DELEN)[number];
export const DOSSIER_TABS: { key: DossierDeel; label: string }[] = [
  { key: "overzicht", label: "Overzicht" },
  { key: "herleiding", label: "Herleiding" },
  { key: "toets", label: "Toets" },
];
/** De deelweergave van een artefact in de URL (`?deel=`): bij de begrippen *Markeringen* en *Samenhang*, bij het dossier
 *  een tab. */
export type ArtefactDeel = "lijst" | "markeringen" | "samenhang" | DossierDeel;

export function isDossierDeel(s: string | null | undefined): s is DossierDeel {
  return DOSSIER_TABS.some((t) => t.key === s);
}

/** Het artefact Begrippen draagt de deelweergave *Samenhang* in de URL, het dossier zijn tab (behalve *Overzicht*). */
export function artefactPad(id: string, soort: ArtefactSoort, extra: { deel?: ArtefactDeel; voor?: string } = {}): string {
  const qs = new URLSearchParams();
  if ((soort === "begrippen" || soort === "regels") && (extra.deel === "samenhang" || extra.deel === "markeringen")) qs.set("deel", extra.deel);
  // *Passages toevoegen* aan een begrip: de pagina Markeringen met dat begrip als doel.
  if (soort === "begrippen" && extra.deel === "markeringen" && extra.voor) qs.set("voor", extra.voor);
  if (soort === "dossier" && extra.deel && extra.deel !== "overzicht" && isDossierDeel(extra.deel)) qs.set("deel", extra.deel);
  // Spoor L: de bronselectie per deelvraag woont op de tab Bronnen; het artefact is daar één plek mee.
  if (soort === "bronselectie") return `${basis(id)}/bronnen`;
  const pad = `${basis(id)}/artefacten/${soort}`;
  return qs.size ? `${pad}?${qs}` : pad;
}

/** De eigen pagina's van de juridische objecten (spoor G3): één bepaling uit de graaf, één JAS-element en
 *  één begrip. Elk is direct te openen en te delen; het werkgebied gaat mee als context, niet als eigenaar. */
/** De voorstellen van Lex voor één term in het begrippenkader (spoor H4); de term genormaliseerd. */
export function termPad(id: string, sleutel: string): string {
  return `${artefactPad(id, "begrippen")}/term/${encodeURIComponent(sleutel)}`;
}

export function bronPad(bronIri: string, werkgebiedId?: string): string {
  const qs = new URLSearchParams({ bron_iri: bronIri });
  if (werkgebiedId) qs.set("werkgebied", werkgebiedId);
  return `/bronnen?${qs}`;
}

/** Eén JAS-element. Met een werkgebied (vanuit een begrip of regel) kun je er een open punt bij vastleggen (G1). */
export function elementPad(elementId: string, werkgebiedId?: string): string {
  const pad = `/annotaties/element/${encodeURIComponent(elementId)}`;
  return werkgebiedId ? `${pad}?werkgebied=${encodeURIComponent(werkgebiedId)}` : pad;
}

export function begripPad(werkgebiedId: string, begripId: string): string {
  return `${basis(werkgebiedId)}/begrippen/${encodeURIComponent(begripId)}`;
}

/** De eigen pagina van een generiek begrip (ADR-006): zonder werkgebied, met zijn passages per werkgebied. */
export function generiekPad(begripId: string): string {
  return `/begrippen/${encodeURIComponent(begripId)}`;
}

/** Waar een oude link met `?tab=` heen gaat: bladwijzers en berichten van vóór G2 blijven werken. */
export function oudeTabNaar(id: string, p: { tab?: string; begrip?: string }): string | null {
  switch (p.tab) {
    case "bronnen": return projectPad(id, "bronnen");
    case "elementen": return artefactPad(id, "annotaties");
    case "begrippen": return p.begrip ? begripPad(id, p.begrip) : artefactPad(id, "begrippen");
    case "samenhang": return artefactPad(id, "begrippen", { deel: "samenhang" });
    case "historie": return historiePad(id);
    default: return null;
  }
}

/** Wat de annotatie-werkvoorraad per selectie en per eenheid meldt (`GET …/annotatie-werkvoorraad`). */
type EenheidStatus = "afgerond" | "te_beoordelen" | "beoordeeld" | "zonder_markeringen" | "nieuw";
export interface Werkvoorraad {
  selecties: { id: string; bron_iri: string; label: string; eenheden: number;
    per_stand: Partial<Record<EenheidStatus, number>>; onbereikbaar: string | null }[];
  eenheden: { bron_iri: string; label: string; stand: { status: EenheidStatus } }[];
  te_annoteren: string[];
  volledig: boolean;
}

export function isWerkvoorraad(x: unknown): x is Werkvoorraad {
  const w = x as Werkvoorraad;
  return !!w && Array.isArray(w.selecties) && Array.isArray(w.eenheden) && Array.isArray(w.te_annoteren);
}

/** De stand van één bronselectie in gewone woorden, uit de werkvoorraad. Een contextbron telt niet mee
 *  (geen werkvoorraad); een onbekende stand is geen nul. */
export function selectieStand(sel: Werkvoorraad["selecties"][number] | undefined):
  { tekst: string; toon: StatusToon } | null {
  if (!sel) return null;
  if (sel.onbereikbaar) return { tekst: "Niet te lezen", toon: "geel" };
  const n = sel.eenheden;
  if (!n) return null;
  const klaar = (sel.per_stand.afgerond ?? 0) + (sel.per_stand.beoordeeld ?? 0) + (sel.per_stand.zonder_markeringen ?? 0);
  const nieuw = sel.per_stand.nieuw ?? 0;
  if (klaar === n) return { tekst: "Beoordeeld", toon: "groen" };
  if (nieuw === n) return { tekst: "Nog niet geannoteerd", toon: "neutraal" };
  return { tekst: `${klaar} van ${n} beoordeeld`, toon: "geel" };
}

export interface ArtefactKaart {
  soort: ArtefactSoort;
  titel: string;
  omschrijving: string;
  /** Hoe ver het product is, in één regel ("r12", "8 begrippen"). */
  versie: string;
  status: { tekst: string; toon: StatusToon } | null;
}

/** De kaarten van de tab Artefacten, uit wat er al ligt. Een bron die (nog) niet geladen is, geeft
 *  een kaart zonder status in plaats van een verzonnen getal. */
export function artefactKaarten(wg: Werkgebied, extra: ArtefactExtra = {}): ArtefactKaart[] {
  return [dossierKaart(wg), scenariosKaart(wg, extra.scenarios), bronselectieKaart(wg, extra.kandidaten),
    annotatieKaart(extra.werkvoorraad), begrippenKaart(extra.begrippen, extra.teDoen), regelsKaart(extra.regels), openPuntenKaart(extra.openPunten)];
}

interface ArtefactExtra {
  begrippen?: BegripSamenvatting[] | null;
  /** Termen in *Te doen*: open groepen van Lex, nog zonder besluit. */
  teDoen?: number | null;
  werkvoorraad?: Werkvoorraad | null;
  kandidaten?: BronKandidaat[] | null;
  regels?: Regel[] | null;
  openPunten?: OpenPunt[] | null;
  /** De volledige scenario's; zonder valt de kaart terug op de samenvatting in het werkgebied. */
  scenarios?: Scenario[] | null;
}

/** De status van een kaart die telt hoeveel er af is: geen status zonder iets om te tellen, groen als alles af is,
 *  anders "k van n …" (geel zodra er iets af is). */
function voortgangStatus(klaar: number, totaal: number, af: string, woord: string): ArtefactKaart["status"] {
  if (!totaal) return null;
  if (klaar === totaal) return { tekst: af, toon: "groen" };
  return { tekst: `${klaar} van ${totaal} ${woord}`, toon: klaar ? "geel" : "neutraal" };
}

const DOSSIER_KAART_VELDEN = ["aanleiding", "context", "doel", "analysevraag", "praktijkvoorbeeld", "afbakening"] as const;

function dossierKaart(wg: Werkgebied): ArtefactKaart {
  const gevuld = DOSSIER_KAART_VELDEN.filter((v) => (wg[v] ?? "").trim()).length;
  const deelvragen = (wg.deelvragen ?? []).filter((d) => d.status === "actief").length;
  return {
    soort: "dossier", titel: ARTEFACT_LABEL.dossier,
    omschrijving: "Startactiviteiten (aanleiding, context, doel, projecttypologie, activiteiten), analysevraag, praktijkvoorbeelden, afbakening en deelvragen.",
    versie: `revisie ${wg.revisie}`,
    status: gevuld === DOSSIER_KAART_VELDEN.length
      ? { tekst: "Volledig", toon: "groen" }
      : { tekst: `${gevuld} van ${DOSSIER_KAART_VELDEN.length} velden · ${deelvragen} deelvragen`, toon: "neutraal" },
  };
}

function bronselectieKaart(wg: Werkgebied, kandidaten: BronKandidaat[] | null | undefined): ArtefactKaart {
  const analyse = wg.bronnen.filter((b) => b.rol === "analyseren").length;
  const open = kandidaten?.filter(isOpen).length;
  return {
    soort: "bronselectie", titel: ARTEFACT_LABEL.bronselectie,
    omschrijving: "De bepalingen van dit werkgebied, met hun rol en reden.",
    versie: `${wg.bronnen.length} bepalingen · ${analyse} om te analyseren`,
    status: open ? { tekst: `${aantal(open, "voorstel", "voorstellen")} van Lex`, toon: "geel" } : null,
  };
}

const EENHEID_KLAAR = ["afgerond", "beoordeeld", "zonder_markeringen"];

/** De tweede regel van een teller op het overzicht: hoeveel er af is, in de woorden van de artefactkaart. Geen regel
 *  zonder iets te tellen; anders "alle beoordeeld" of "3 van 10 beoordeeld" (met `wat` erbij als het getal van de
 *  teller over iets anders gaat: "1 van 4 deelvragen beoordeeld"). */
export function tellerVoortgang(klaar: number, totaal: number, woord: string, wat?: readonly [string, string]):
  string | undefined {
  if (!totaal) return undefined;
  if (klaar === totaal) return wat ? `alle ${totaal === 1 ? wat[0] : wat[1]} ${woord}` : `alle ${woord}`;
  return `${klaar} van ${wat ? aantal(totaal, wat[0], wat[1]) : totaal} ${woord}`;
}

export interface OverzichtTeller { getal: number | undefined; sub?: string }

/** De vier tellers van het overzicht (één patroon, besluit gebruiker 8 dec 2026): elk een aantal, met de voortgang
 *  als tweede regel waar die bestaat. Een getal dat niet laadde, is `undefined` (een streep), geen nul. */
export function overzichtTellers(
  wg: Werkgebied,
  stand: { gesprekken: unknown[] | null; begrippen: BegripSamenvatting[] | null; werkvoorraad: Werkvoorraad | null;
    teDoen?: number | null },
  selectie: BronselectieOverzicht | null,
): Record<"gesprekken" | "bronnen" | "bepalingen" | "begrippen", OverzichtTeller> {
  const wv = stand.werkvoorraad;
  const dv = selectie?.modus === "deelvragen" ? selectie.deelvragen : [];
  const actief = stand.begrippen?.filter((b) => b.status !== "vervangen");
  return {
    gesprekken: { getal: stand.gesprekken?.length },
    bronnen: {
      getal: wg.bronnen.length,
      sub: tellerVoortgang(dv.filter((d) => d.status === "beoordeeld" && !d.opnieuw_bekijken).length, dv.length,
        "beoordeeld", ["deelvraag", "deelvragen"]),
    },
    bepalingen: wv ? {
      getal: wv.eenheden.length,
      sub: tellerVoortgang(wv.eenheden.filter((e) => EENHEID_KLAAR.includes(e.stand.status)).length, wv.eenheden.length,
        "beoordeeld"),
    } : { getal: undefined },
    begrippen: actief ? {
      getal: actief.length,
      sub: [tellerVoortgang(actief.filter(begripAf).length, actief.length, "geaccordeerd"),
        stand.teDoen ? `${aantal(stand.teDoen, "term", "termen")} te doen` : undefined].filter(Boolean).join(" · ") || undefined,
    } : { getal: undefined },
  };
}

function annotatieKaart(wv: Werkvoorraad | null | undefined): ArtefactKaart {
  const eenheden = wv?.eenheden.length ?? 0;
  const klaar = wv?.eenheden.filter((e) => EENHEID_KLAAR.includes(e.stand.status)).length ?? 0;
  return {
    soort: "annotaties", titel: ARTEFACT_LABEL.annotaties,
    omschrijving: "De annotaties van de bepalingen in dit werkgebied, en wat nog niet geannoteerd is.",
    // De werkvoorraad telt alleen wat Lex annoteert (rol analyseren); het overzicht noemt daarnaast de context en de
    // annotaties (`werkgebiedTelling`). Zeg dus wat dit getal is.
    versie: wv ? aantal(eenheden, "bepaling om te analyseren", "bepalingen om te analyseren") : "",
    status: wv ? voortgangStatus(klaar, eenheden, "Beoordeeld", "beoordeeld") : null,
  };
}

/** Is het begrip af: geaccordeerd of gevalideerd volgens de stand van de api, dus zonder iets te herbeoordelen. Zo telt de
 *  kop wat de chips en de kaartjes tonen (één status per object, review 17 dec 2026); een oudere api zonder `stand`
 *  telt de opgeslagen status. */
export function begripAf(b: BegripSamenvatting): boolean {
  const st = parseStand(b.stand);
  return st ? st.status === "geaccordeerd" || st.status === "gevalideerd" : b.status === "geaccordeerd";
}

function begrippenKaart(b: BegripSamenvatting[] | null | undefined, teDoen?: number | null): ArtefactKaart {
  const geaccordeerd = b?.filter((x) => x.status !== "vervangen" && begripAf(x)).length ?? 0;
  const actief = b?.filter((x) => x.status !== "vervangen").length ?? 0;
  const status = b ? voortgangStatus(geaccordeerd, actief, "Geaccordeerd", "geaccordeerd") : null;
  return {
    soort: "begrippen", titel: ARTEFACT_LABEL.begrippen,
    omschrijving: "De begrippen van dit werkgebied: betekenis, passages, relaties en beoordeling.",
    versie: b ? aantal(actief, "begrip", "begrippen") : "",
    // Staan er nog termen in *Te doen*, dan is het kader niet af, ook als elk begrip geaccordeerd is: "Geaccordeerd"
    // zei dan dat alles klaar was terwijl Lex nog 43 termen voorstelde (review Termijnen, 15 dec 2026).
    status: teDoen
      ? { tekst: `${aantal(teDoen, "term", "termen")} te doen${status && status.toon !== "groen" ? ` · ${status.tekst}` : ""}`,
          toon: "geel" }
      : status,
  };
}

function regelsKaart(regels: Regel[] | null | undefined): ArtefactKaart {
  const rg = regels?.filter((x) => x.status !== "vervangen" && x.status !== "afgewezen");
  return {
    soort: "regels", titel: ARTEFACT_LABEL.regels,
    omschrijving: "Hoe de uitkomsten uit de begrippen volgen: regels in de volgorde van de keten, met grondslag en voorbeelden.",
    versie: rg ? aantal(rg.length, "regel", "regels") : "",
    status: rg ? voortgangStatus(rg.filter(isGeaccordeerd).length, rg.length, "Geaccordeerd", "geaccordeerd") : null,
  };
}

function openPuntenKaart(punten: OpenPunt[] | null | undefined): ArtefactKaart {
  const open = punten?.filter((p) => p.status === "open").length ?? 0;
  const naarBuiten = punten?.filter((p) => p.geadresseerde === "beleid" || p.geadresseerde === "wetgever").length ?? 0;
  return {
    soort: "open-punten", titel: ARTEFACT_LABEL["open-punten"],
    omschrijving: "Wat de analyse niet stil mag beslissen: interpretatiekeuzes, ontbrekend beleid, onderzoekspunten, met het besluit.",
    versie: punten ? [aantal(punten.length, "punt", "punten"), naarBuiten ? `${naarBuiten} voor beleid of wetgever` : ""]
      .filter(Boolean).join(" · ") : "",
    status: !punten?.length ? null
      : open ? { tekst: aantal(open, "punt open", "punten open"), toon: "geel" } : { tekst: "Alles besloten", toon: "groen" },
  };
}

function scenariosKaart(wg: Werkgebied, scenarios: Scenario[] | null | undefined): ArtefactKaart {
  const lijst = scenarios ?? wg.scenarios?.scenarios;
  const t = scenarios
    ? { concept: scenarios.filter((x) => x.status === "concept").length, geaccordeerd: scenarios.filter((x) => x.status === "geaccordeerd").length }
    : wg.scenarios?.telling;
  const totaal = t ? t.concept + t.geaccordeerd : 0;
  const happy = lijst?.some((x) => x.happy);
  return {
    soort: "scenarios", titel: ARTEFACT_LABEL.scenarios,
    omschrijving: "Het pad van een burger of bedrijf door de regels: de gebeurtenissen op volgorde, met wat er juridisch verandert.",
    versie: t ? `${aantal(totaal, "scenario", "scenario's")}${totaal && !happy ? " · nog geen happy scenario" : ""}` : "",
    status: t ? voortgangStatus(t.geaccordeerd, totaal, "Geaccordeerd", "geaccordeerd") : null,
  };
}
