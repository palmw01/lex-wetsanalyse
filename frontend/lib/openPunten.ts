// Open punten (L-X-1, lessenbundel 4; ADR-018 §6 en besluit 7.13): wat een analyse niet stil mag beslissen. De vorm komt
// uit de api (`api/app/open_punt_contracts.py`); hier staan de namen, wat bij een regel en een geval hoort, en het besluit.
// Het besluit is van de jurist en gaat via één route (`…/open-punten/{id}/besluit`), op de regelkaart én, later, vanuit
// de keuzekaart in het gesprek.

import { parseStand, type Stand, type Status } from "./status";
import type { GeciteerdeBron, InterpretatieSoort } from "./types";

export type OpenPuntSoort = "interpretatiekeuze" | "ontbrekend_uitvoeringsbeleid" | "onderzoekspunt" | "gat_in_de_annotatie";
export type OpenPuntStatus = "open" | "gesignaleerd" | "gekozen" | "getoetst";
/** Wat een besluit is: een keuze, of (alleen bij ontbrekend uitvoeringsbeleid) de vaststelling dat het beleid ontbreekt. */
type Uitkomst = "gekozen" | "gesignaleerd";
export type Methode = "grammaticaal" | "systematisch" | "wetshistorisch" | "teleologisch";
export type Bronsoort = "wettekst" | "wetsgeschiedenis" | "jurisprudentie" | "beleid" | "kennisgroepstandpunt"
  | "uitvoeringspraktijk" | "literatuur";

export interface Aanhaking {
  soort: "regel" | "geval" | "markering" | "begrip" | "deelvraag" | "werkgebied"; id: string; geval: string; bestaat?: boolean;
  /** Bij een markering: het verband dat de tekst volgens dit punt niet draagt (een gat in de annotatie). */
  rol?: string;
  /** Waar het punt aan hangt, leesbaar ("begrip “termijn”"); alleen met `labels` in de lijst (G1). */
  label?: string;
}
export interface Grondslag { soort: "markering" | "bron" | "begrip" | "stuk"; id: string; label: string }
/** Een bron naast de wettekst met de letterlijke passage (G12): wat een lezing onderbouwt. Lex of de jurist voegt haar
 *  toe (`POST …/onderbouwing`); een onderbouwing is geen beslissing. */
export interface Onderbouwing extends GeciteerdeBron { door: "lex" | "jurist"; op?: string }
interface Lezing { label: string; omschrijving: string; grondslag: Grondslag[]; onderbouwing?: Onderbouwing[] }
interface TeToetsen { bronsoort: Bronsoort; omschrijving: string; getoetst: boolean; uitkomst: string }
interface Keuze {
  gekozen: string; motivering: string; methode: Methode | null; door: string; op: string | null; uitkomst?: Uitkomst;
  /** Bij een gesignaleerd punt: aan wie (B9). */
  geadresseerde?: Geadresseerde;
  /** Bij ontbrekend beleid dat je signaleert: in welke vorm het beleid er moet komen (G2). */
  vorm?: Vorm | "";
}

/** De vorm van het beleid dat ontbreekt (G2, api `open_punt_contracts.Besluit.vorm`). */
export type Vorm = "beleidsregel" | "intern_document";
export const VORM_LABEL: Record<Vorm, string> = { beleidsregel: "Een beleidsregel", intern_document: "Een intern document" };

/** Aan wie een gesignaleerd punt gaat (B9): de beleidsverantwoordelijken of de wetgever. */
export type Geadresseerde = "beleid" | "wetgever";
const GEADRESSEERDE_LABEL: Record<Geadresseerde, string> = { beleid: "het beleid", wetgever: "de wetgever" };

export interface OpenPunt {
  id: string;
  werkgebied_id: string;
  status: OpenPuntStatus;
  /** De ene status op het scherm (`api/app/weergavestatus.van_open_punt`): Te doen of Besloten. */
  stand?: Stand;
  revisie: number;
  soort: OpenPuntSoort;
  /** De naam zoals de skill hem schrijft ("ontbrekend uitvoeringsbeleid"). */
  soort_naam: string;
  inhoud: { soort: OpenPuntSoort; vraag: string; toelichting: string; hangt_aan: Aanhaking[]; lezingen: Lezing[];
    te_toetsen: TeToetsen[]; onderbouwing?: Onderbouwing[] };
  keuze: Keuze | null;
  /** `systeem`: de api stelde het zelf voor (G13, formuleringen onder één begrip); een client zet dat nooit. */
  herkomst: "lex" | "jurist" | "import" | "regelspecialist" | "systeem";
  /** Aan wie het punt gaat, afgeleid door de api (`open_punt_store.geadresseerde_van`): intern zolang er niets naar
   *  buiten hoeft. */
  geadresseerde?: Adres;
}

/** Aan wie een punt gaat, voor de lijst van het werkgebied (G1, G2). */
export type Adres = Geadresseerde | "intern";
export const ADRES_LABEL: Record<Adres, string> = { beleid: "Voor het beleid", wetgever: "Voor de wetgever", intern: "Intern" };

/** De standen die het accorderen van een regel tegenhouden (api `regel_store.BLOKKERENDE_STANDEN`): elk punt dat nog
 *  open staat, van elke soort, ook een onderzoekspunt (besluit gebruiker 20 nov 2026, "Ja, blokkeren"). */
export const BLOKKERENDE_STANDEN: readonly OpenPuntStatus[] = ["open"];


/** De soorten in de volgorde van de skill, met een naam voor een keuzelijst. */
export const SOORT_KEUZES: { waarde: OpenPuntSoort; label: string }[] = [
  { waarde: "interpretatiekeuze", label: "Interpretatiekeuze" },
  { waarde: "ontbrekend_uitvoeringsbeleid", label: "Ontbrekend uitvoeringsbeleid" },
  { waarde: "onderzoekspunt", label: "Onderzoekspunt" },
  { waarde: "gat_in_de_annotatie", label: "Gat in de annotatie" },
];

export const METHODE_LABEL: Record<Methode, string> = {
  grammaticaal: "Grammaticaal", systematisch: "Systematisch", wetshistorisch: "Wetshistorisch", teleologisch: "Teleologisch",
};

export const BRONSOORT_LABEL: Record<Bronsoort, string> = {
  wettekst: "Wettekst", wetsgeschiedenis: "Wetsgeschiedenis", jurisprudentie: "Jurisprudentie", beleid: "Beleid",
  kennisgroepstandpunt: "Standpunt kennisgroep", uitvoeringspraktijk: "Uitvoeringspraktijk", literatuur: "Literatuur",
};

/** De naam met hoofdletter, voor een label ("Interpretatiekeuze"). */
export function soortLabel(p: Pick<OpenPunt, "soort_naam">): string {
  return p.soort_naam.charAt(0).toUpperCase() + p.soort_naam.slice(1);
}

/** Houdt dit punt het accorderen tegen? Elk punt dat nog open staat (ADR-018 besluit 2, aangevuld 20 nov 2026). */
export function blokkeert(p: Pick<OpenPunt, "soort" | "status">): boolean {
  return BLOKKERENDE_STANDEN.includes(p.status);
}

/** Eerst wat open is en tegenhoudt, dan de andere open punten, dan wat gesignaleerd, gekozen of getoetst is. */
export function ordenPunten(punten: OpenPunt[]): OpenPunt[] {
  const rang = (p: OpenPunt) => (blokkeert(p) ? 0 : p.status === "gesignaleerd" ? 1 : 2);
  return [...punten].sort((a, b) => rang(a) - rang(b));
}

export interface BesluitInvoer {
  gekozen: string; motivering: string; methode: Methode | null; uitkomst?: Uitkomst | null; geadresseerde?: Geadresseerde | "";
  vorm?: Vorm | "";
}

/** Kan dit besluit weg? Met lezingen: een gekozen lezing; zonder: een motivering (hoe het verder gaat). Een
 *  interpretatiekeuze vraagt ook de methode en een motivering (ADR-018 §6: de keuze en waarom). */
export function besluitFout(p: Pick<OpenPunt, "soort" | "inhoud">, b: BesluitInvoer): string | null {
  const lezingen = p.inhoud.lezingen.map((l) => l.label);
  // B9: een interpretatiekeuze die je signaleert, is een keuze én een signaal aan het beleid of de wetgever.
  if (b.uitkomst === "gesignaleerd" && p.soort === "interpretatiekeuze") {
    if (!b.geadresseerde) return "Zeg aan wie je de keuze signaleert.";
    if (lezingen.length && !lezingen.includes(b.gekozen)) return "Kies een lezing.";
    if (!b.motivering.trim()) return "Zeg wat je signaleert.";
    return b.methode ? null : "Kies de methode van de interpretatie.";
  }
  // Bij ontbrekend beleid zegt het besluit of het beleid er is (api: `uitkomst`); "het ontbreekt" is geen keuze.
  if (b.uitkomst === "gesignaleerd") return b.motivering.trim() ? null : "Zeg welk beleid ontbreekt.";
  if (p.soort === "ontbrekend_uitvoeringsbeleid" && !b.uitkomst && !(lezingen.length && b.gekozen)) {
    return "Zeg of het beleid gevonden is of ontbreekt.";
  }
  if (lezingen.length && !lezingen.includes(b.gekozen)) return "Kies een lezing.";
  if (!b.motivering.trim()) return lezingen.length ? "Zeg waarom je deze lezing kiest." : "Zeg hoe het verder gaat.";
  if (p.soort === "interpretatiekeuze" && !b.methode) return "Kies de methode van de interpretatie.";
  return null;
}

/** De zin van een genomen keuze: "Lezing B (grammaticaal): volgt uit lid 2." */
export function keuzeZin(p: Pick<OpenPunt, "keuze" | "inhoud">): string {
  const k = p.keuze;
  if (!k) return "";
  const lezing = k.gekozen ? `Lezing ${k.gekozen}${k.methode ? ` (${METHODE_LABEL[k.methode].toLowerCase()})` : ""}` : "";
  if (k.uitkomst === "gesignaleerd" && (k.gekozen || k.geadresseerde === "wetgever")) {
    const aan = `gesignaleerd aan ${GEADRESSEERDE_LABEL[k.geadresseerde ?? "beleid"]}`;
    return [[lezing, k.motivering.trim()].filter(Boolean).join(": "), aan].filter(Boolean).join(" · ");
  }
  if (k.uitkomst === "gesignaleerd") {
    const zin = ["Het beleid ontbreekt", k.motivering.trim()].filter(Boolean).join(": ");
    return k.vorm ? `${zin} · vorm: ${VORM_LABEL[k.vorm].toLowerCase()}` : zin;
  }
  return [lezing, k.motivering.trim()].filter(Boolean).join(": ");
}


export interface OpenPuntNieuw { soort: OpenPuntSoort; vraag: string; toelichting: string; geval: string; lezingen: string[] }

/** Kan dit punt worden vastgelegd? De regels van de api (`OpenPuntInhoud`): een vraag, en bij een interpretatiekeuze ten
 *  minste twee lezingen. */
export function nieuwFout(n: OpenPuntNieuw): string | null {
  if (!n.vraag.trim()) return "Zeg wat er open is.";
  if (n.soort === "interpretatiekeuze" && n.lezingen.filter((l) => l.trim()).length < 2) {
    return "Een interpretatiekeuze heeft ten minste twee lezingen.";
  }
  return null;
}

/** Waar het punt aan hangt: de regel, of één geval ervan. */
export function aanhaking(regelId: string, geval: string): Aanhaking[] {
  return [geval ? { soort: "geval", id: regelId, geval } : { soort: "regel", id: regelId, geval: "" }];
}

/** Het object waarbij je een punt vastlegt (G1): een regel (met zijn gevallen), een begrip of een markering. */
export interface PuntDoel { soort: "regel" | "begrip" | "markering"; id: string }

/** De inhoud voor `POST …/open-punten`: lezingen krijgen de labels A, B, … in hun volgorde. Een regel-id als tekst is een
 *  regel (de regelkaart). */
export function nieuwePuntInhoud(doel: string | PuntDoel, n: OpenPuntNieuw) {
  const d: PuntDoel = typeof doel === "string" ? { soort: "regel", id: doel } : doel;
  const lezingen = n.lezingen.map((l) => l.trim()).filter(Boolean)
    .map((omschrijving, i) => ({ label: String.fromCharCode(65 + i), omschrijving, grondslag: [] }));
  return { soort: n.soort, vraag: n.vraag.trim(), toelichting: n.toelichting.trim(), hangt_aan: d.soort === "regel" ? aanhaking(d.id, n.geval) : [{ soort: d.soort, id: d.id, geval: "" }],
    lezingen, te_toetsen: [] };
}

// --- De lijst van het werkgebied (G1) -----------------------------------------------------------------------------

/** Waar een punt aan hangt, als filter: een geval telt bij zijn regel. */
export type AanSoort = "regel" | "begrip" | "markering" | "deelvraag" | "werkgebied";
export const AAN_LABEL: Record<AanSoort, string> = {
  regel: "Een regel", begrip: "Een begrip", markering: "Een markering", deelvraag: "Een deelvraag", werkgebied: "Het werkgebied",
};

export interface PuntFilter { soort?: OpenPuntSoort | ""; status?: Status | ""; adres?: Adres | ""; aan?: AanSoort | "" }

const aanSoort = (a: Aanhaking): AanSoort => (a.soort === "geval" ? "regel" : a.soort);

/** De punten die door alle gekozen filters komen; een leeg filter laat alles door. */
export function filterPunten(punten: OpenPunt[], f: PuntFilter): OpenPunt[] {
  return punten.filter((p) => (!f.soort || p.soort === f.soort) && (!f.status || parseStand(p.stand)?.status === f.status)
    && (!f.adres || (p.geadresseerde ?? "intern") === f.adres)
    && (!f.aan || p.inhoud.hangt_aan.some((a) => aanSoort(a) === f.aan)));
}

/** Hoeveel punten er per waarde van een filter zijn, voor de tellers op de filterknoppen. */
export function telPer<K extends string>(punten: OpenPunt[], sleutels: (p: OpenPunt) => K[]): Partial<Record<K, number>> {
  const uit: Partial<Record<K, number>> = {};
  for (const p of punten) for (const k of new Set(sleutels(p))) uit[k] = (uit[k] ?? 0) + 1;
  return uit;
}
export const aanSoorten = (p: OpenPunt): AanSoort[] => p.inhoud.hangt_aan.map(aanSoort);

/** Waar het punt aan hangt, in één regel: de labels van de api, of anders de soort. */
export function aanhakingTekst(p: Pick<OpenPunt, "inhoud">): string {
  return p.inhoud.hangt_aan.map((a) => a.label || (a.soort === "geval" ? `geval ${a.geval}` : AAN_LABEL[aanSoort(a)].toLowerCase()))
    .join(" · ");
}

/** Waarover *Vraag Lex* bij een punt gaat: een begrip of deelvraag als zichzelf, de rest via het werkgebied (er is geen
 *  onderwerp voor een regel; een markering vraagt haar weergave, die de lijst niet heeft). */
export function vraagOnderwerp(p: Pick<OpenPunt, "inhoud" | "werkgebied_id">, werkgebiedNaam: string):
  { soort: "begrip" | "deelvraag" | "werkgebied"; werkgebied_id: string; id: string; label: string } {
  const a = p.inhoud.hangt_aan.find((x) => x.soort === "begrip" || x.soort === "deelvraag");
  if (a && (a.soort === "begrip" || a.soort === "deelvraag")) {
    return { soort: a.soort, werkgebied_id: p.werkgebied_id, id: a.id, label: (a.label ?? "").replace(/^\S+ “(.*)”$/, "$1") || a.id };
  }
  return { soort: "werkgebied", werkgebied_id: p.werkgebied_id, id: "", label: werkgebiedNaam };
}

/** De leesronde (G12, fase 5e): een open punt met een open toets aan de wetsgeschiedenis of de rechtspraak kan Lex
 *  onderbouwen (graph-qa `leesronde.LEESPROFIEL`); een andere bronsoort leest hij niet. */
export function kanOnderbouwen(p: Pick<OpenPunt, "status" | "inhoud">): boolean {
  return p.status === "open"
    && p.inhoud.te_toetsen.some((t) => !t.getoetst && (t.bronsoort === "wetsgeschiedenis" || t.bronsoort === "jurisprudentie"));
}

/** Het punt zelf als onderwerp van *Vraag Lex*, voor *Onderbouw de lezingen*. */
export function onderbouwOnderwerp(p: Pick<OpenPunt, "id" | "inhoud" | "werkgebied_id">):
  { soort: "open_punt"; werkgebied_id: string; id: string; label: string } {
  return { soort: "open_punt", werkgebied_id: p.werkgebied_id, id: p.id, label: p.inhoud.vraag.slice(0, 200) };
}

// --- De onderbouwing van een lezing (G12, plan methode-gaten fase 5d) ---------------------------------------------

/** Welke bronsoort van een toets een interpretatiebron kan beantwoorden; de rest (wettekst, kennisgroep, praktijk) niet. */
const VONDST_VOOR: Partial<Record<Bronsoort, InterpretatieSoort>> = {
  wetsgeschiedenis: "wetsgeschiedenis", jurisprudentie: "jurisprudentie", beleid: "beleid", literatuur: "literatuur",
};

/** Alle onderbouwing van een punt: per lezing en wat bij het punt zelf hoort. */
export function alleOnderbouwing(p: Pick<OpenPunt, "inhoud">): Onderbouwing[] {
  return [...p.inhoud.lezingen.flatMap((l) => l.onderbouwing ?? []), ...(p.inhoud.onderbouwing ?? [])];
}

/** De vondsten die een toets kunnen beantwoorden: de bronnen van dezelfde soort. Leeg bij een getoetste toets. */
export function vondstenVoor(p: Pick<OpenPunt, "inhoud">, t: TeToetsen): Onderbouwing[] {
  const soort = VONDST_VOOR[t.bronsoort];
  return !soort || t.getoetst ? [] : alleOnderbouwing(p).filter((b) => b.soort === soort);
}

/** De uitkomst van een toets uit de vondsten, als voorstel om aan te passen: per bron de vindplaats en wat ze zegt. */
export function uitkomstUitVondsten(vondsten: Onderbouwing[]): string {
  return vondsten.map((b) => `${b.vindplaats}${b.duiding ? `: ${b.duiding}` : ""}`).join("; ").slice(0, 2000);
}

/** De inhoud voor een PATCH die één toets afvinkt met haar uitkomst. Wat de api zelf afleidt (`bestaat`, `label` bij een
 *  aanhaking) en de onderbouwing (die houdt de api vast) gaan niet mee. */
export function inhoudMetToets(p: Pick<OpenPunt, "inhoud">, index: number, uitkomst: string) {
  const { onderbouwing: _o, ...rest } = p.inhoud;
  return {
    ...rest,
    hangt_aan: rest.hangt_aan.map(({ bestaat: _b, label: _l, ...a }) => a),
    lezingen: rest.lezingen.map(({ onderbouwing: _lo, ...l }) => l),
    te_toetsen: rest.te_toetsen.map((t, n) => (n === index ? { ...t, getoetst: true, uitkomst: uitkomst.trim() } : t)),
  };
}
