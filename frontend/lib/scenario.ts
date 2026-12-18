// Juridische scenario's (G10b, plan methode-gaten fase 2b): de vorm uit de api (`api/app/scenario_contracts.py`,
// `scenario_store._scenario`), de namen die overal gelijk zijn, het opslaan en de export. De vorm komt uit de skill
// wetsanalyse (`references/juridisch-scenario.md`): een scenario heet S01, een stap S01.2, en een rechtsgevolg is een
// relatie (creëert, wijzigt, beëindigt), geen eigen element.

import { aantal as aantalTekst } from "./aantal";
import type { Stand } from "./status";

/** Dezelfde tonen als `StatusLabel` (`components/ui/Lijst`); `lib/` importeert geen componenten. */
type StatusToon = "groen" | "geel" | "rood" | "neutraal";

export type ScenarioStatus = "concept" | "geaccordeerd";
export type StapSoort = "handeling" | "gebeurtenis" | "tijdsverloop";
export type Effect = "ontstaat" | "wijzigt" | "eindigt";

export const STAP_SOORT_LABEL: Record<StapSoort, string> = {
  handeling: "Handeling", gebeurtenis: "Gebeurtenis", tijdsverloop: "Tijdsverloop",
};
export const EFFECT_LABEL: Record<Effect, string> = { ontstaat: "ontstaat", wijzigt: "wijzigt", eindigt: "eindigt" };
/** De relatie uit de catalogus (ADR-011) die bij elk effect de grondslag is, gelijk aan `scenario_contracts.RELATIETYPE`. */
export const EFFECT_RELATIE: Record<Effect, string> = { ontstaat: "creëert", wijzigt: "wijzigt", eindigt: "beëindigt" };

/** Een verwijzing zoals de api haar teruggeeft: met `bestaat` en wat ze is (`label`). Bij het opslaan gaan die weg. */
interface Gelezen { bestaat?: boolean; label?: string }
/** `voorstel`: de markering is nog een voorstel van de keten, door geen jurist beoordeeld (api, fase 5c). */
export interface Verwijzing extends Gelezen { soort: "begrip" | "markering"; id: string; voorstel?: boolean }
interface StapBron extends Gelezen { soort: "bronselectie" | "markering"; id: string }

export interface Rechtsbetrekking {
  tekst: string;
  verwijzing: Verwijzing | null;
  bronnen: StapBron[];
  /** Afgeleid door de api: met een verwijzing is ze geanalyseerd. */
  stand?: "geanalyseerd" | "nog_niet_geanalyseerd";
}

export interface Rechtsgevolg {
  effect: Effect;
  rechtsbetrekking: Rechtsbetrekking;
  grondslag: ({ relatie_id: string } & Gelezen) | null;
}

interface Rechtsfeit {
  markering_id: string;
  begrip_id: string;
  markering_bestaat?: boolean;
  markering_label?: string;
  begrip_bestaat?: boolean;
  begrip_label?: string;
}

export interface Stap {
  /** Stabiel: een stap met een bekend id blijft die stap (de koppeling met een deelvraag, fase 2c, hangt eraan). */
  id?: string;
  /** Afgeleid door de api: S01.3, de plaats in de tijd. */
  nr?: string;
  gebeurtenis: string;
  moment: string;
  soort: StapSoort;
  rechtsfeit: Rechtsfeit | null;
  toestand_voor: Rechtsbetrekking[];
  toestand_na: Rechtsbetrekking[];
  rechtsgevolgen: Rechtsgevolg[];
  bronnen: StapBron[];
  buiten_werkgebied: { reden: string } | null;
  toelichting: string;
  /** Afgeleid door de api (G10d): de actieve deelvragen die aan deze stap hangen. Bij het opslaan gaat dit weg. */
  deelvragen?: string[];
}

export interface ScenarioInhoud {
  naam: string;
  praktijkvoorbeeld_id: string;
  happy: boolean;
  /** Het id van het scenario waarvan dit een variant is. */
  variant_van: string;
  afwijking: string;
  rechtssubject: { rol: string; naam: string };
  stappen: Stap[];
  toelichting: string;
}

export interface Scenario {
  id: string;
  werkgebied_id: string;
  sid: string;
  nr: number;
  volgorde: number;
  status: ScenarioStatus;
  /** De ene status op het scherm (`api/app/weergavestatus.van_scenario`): Te doen, Geaccordeerd of Gevalideerd. */
  stand?: Stand;
  revisie: number;
  naam: string;
  happy: boolean;
  variant_van_sid: string;
  inhoud: ScenarioInhoud;
  besluit: { door: string; op: string; reden: string } | null;
  /** De signalen van 3c en *opnieuw naspelen* (G10e); een oudere api geeft ze niet. */
  signalen?: ScenarioSignalen;
  /** De laatste naspeling in het kort (4a), of `null` als het scenario nog niet is nagespeeld. */
  naspeling?: NaspelingKort | null;
  herkomst: "jurist" | "lex";
  aangemaakt_door: string;
  aangemaakt: string;
  gewijzigd: string;
}

export interface ScenarioRevisie {
  revisie: number; actie: string; detail: Record<string, unknown>; status: ScenarioStatus;
  inhoud: ScenarioInhoud; actor: string; tijdstip: string;
}

/** Een lege stap, om toe te voegen. */
export function nieuweStap(gebeurtenis = ""): Stap {
  return { gebeurtenis, moment: "", soort: "gebeurtenis", rechtsfeit: null, toestand_voor: [], toestand_na: [],
    rechtsgevolgen: [], bronnen: [], buiten_werkgebied: null, toelichting: "" };
}

const verw = <T extends { soort: string; id: string }>(v: T) => ({ soort: v.soort, id: v.id }) as T;
const betrekking = (b: Rechtsbetrekking): Rechtsbetrekking => ({
  tekst: b.tekst, verwijzing: b.verwijzing ? verw(b.verwijzing) : null, bronnen: b.bronnen.map(verw),
});

/** De inhoud zoals de api haar wil ontvangen (`extra="forbid"`): zonder wat de api bij het lezen afleidt (`nr`, `stand`,
 *  `bestaat`, `label`). Een stap houdt zijn id. */
export function teBewaren(i: ScenarioInhoud): ScenarioInhoud {
  return {
    naam: i.naam, praktijkvoorbeeld_id: i.praktijkvoorbeeld_id, happy: i.happy, variant_van: i.variant_van,
    afwijking: i.afwijking, rechtssubject: { rol: i.rechtssubject.rol, naam: i.rechtssubject.naam }, toelichting: i.toelichting,
    stappen: i.stappen.map((s) => ({
      ...(s.id ? { id: s.id } : {}),
      gebeurtenis: s.gebeurtenis, moment: s.moment, soort: s.soort, toelichting: s.toelichting,
      rechtsfeit: s.rechtsfeit && (s.rechtsfeit.markering_id || s.rechtsfeit.begrip_id)
        ? { markering_id: s.rechtsfeit.markering_id, begrip_id: s.rechtsfeit.begrip_id } : null,
      toestand_voor: s.toestand_voor.map(betrekking),
      toestand_na: s.toestand_na.map(betrekking),
      rechtsgevolgen: s.rechtsgevolgen.map((g) => ({
        effect: g.effect, rechtsbetrekking: betrekking(g.rechtsbetrekking),
        grondslag: g.grondslag ? { relatie_id: g.grondslag.relatie_id } : null,
      })),
      bronnen: s.bronnen.map(verw),
      buiten_werkgebied: s.buiten_werkgebied ? { reden: s.buiten_werkgebied.reden.trim() } : null,
    })),
  };
}

/** Een stap verschuiven in de tijd (−1 eerder, +1 later); daarbuiten blijft alles staan. */
export function verschuif<T>(lijst: T[], i: number, richting: -1 | 1): T[] {
  const j = i + richting;
  if (j < 0 || j >= lijst.length) return lijst;
  const uit = [...lijst];
  [uit[i], uit[j]] = [uit[j], uit[i]];
  return uit;
}

/** Wat de werkplek bij een rechtsbetrekking toont: de naam van het begrip of de tekst van de markering, anders de vrije
 *  tekst. Een verwijzing die niet meer bestaat, zegt dat. */
export function betrekkingTekst(b: Rechtsbetrekking): string {
  const v = b.verwijzing;
  if (!v) return b.tekst;
  if (v.bestaat === false) return `${b.tekst || v.id} (de ${v.soort} bestaat niet meer)`;
  return v.label || b.tekst || v.id;
}

/** Een verwijzing naar een markering die nog een voorstel is: geanalyseerd, met dat voorbehoud. */
export function rustOpVoorstel(b: Rechtsbetrekking): boolean {
  return Boolean(b.verwijzing?.voorstel) && b.verwijzing?.bestaat !== false;
}

export function isGeanalyseerd(b: Rechtsbetrekking): boolean {
  return (b.stand ?? (b.verwijzing ? "geanalyseerd" : "nog_niet_geanalyseerd")) === "geanalyseerd";
}

/** Het soort scenario in één woordgroep: het happy scenario, of een variant (van welk scenario). */
export function scenarioSoort(s: Pick<Scenario, "happy" | "variant_van_sid">): string {
  return s.happy ? "Happy scenario" : s.variant_van_sid ? `Variant van ${s.variant_van_sid}` : "Variant";
}

/** Het happy scenario eerst, dan de varianten op volgorde: dezelfde sortering als de api, voor een lijst die de client
 *  zelf ordent (na het verschuiven). */
export function opVolgorde(scenarios: Scenario[]): Scenario[] {
  return [...scenarios].sort((a, b) => Number(b.happy) - Number(a.happy) || a.volgorde - b.volgorde || a.nr - b.nr);
}

// --- Stap ↔ deelvraag en de controle van 1e (G10d, plan methode-gaten fase 2c) ---------------------------------------

/** De controle van 1e, zoals `api/app/scenario_controle.py` haar geeft: één telling voor de werkplek, het rapport en
 *  later de toets van G5. De werkplek telt niet zelf. */
export interface ScenarioControle {
  deelvragen_zonder_stap: { id: string; vraag: string; soort: "direct" | "begrippenkader"; stap_verdwenen: boolean }[];
  stappen_zonder_deelvraag: { id: string; scenario_id: string; sid: string; nr: string; gebeurtenis: string }[];
  scenarios_zonder_happy: { id: string; sid: string; naam: string }[];
  in_orde: boolean;
  telling: {
    deelvragen: number; stappen: number; scenarios: number;
    deelvragen_buiten_scenario: number; stappen_buiten_werkgebied: number;
  };
}

/** Een stap om uit te kiezen of naar te linken: waar hij staat en hoe hij heet. */
export interface StapKeuze {
  id: string; nr: string; gebeurtenis: string; scenario_id: string; scenario: string;
  /** De deelvragen die er nu aan hangen: koppelen vervangt de lijst. */
  deelvragen: string[];
}

/** Alle stappen met een id van de scenario's, in de volgorde van de scenario's en de tijd. */
export function stapKeuzes(scenarios: readonly Scenario[] | null | undefined): StapKeuze[] {
  return opVolgorde([...(scenarios ?? [])]).flatMap((s) => s.inhoud.stappen.flatMap((st) => st.id ? [{
    id: st.id, nr: st.nr ?? "", gebeurtenis: st.gebeurtenis, scenario_id: s.id, scenario: `${s.sid} ${s.naam}`,
    deelvragen: st.deelvragen ?? [],
  }] : []));
}

/** "S01.2 De aanslag wordt opgelegd": een stap in één regel. */
export function stapLabel(st: Pick<StapKeuze, "nr" | "gebeurtenis">): string {
  return [st.nr, st.gebeurtenis].filter(Boolean).join(" ");
}

/** De deelvragen van een stap na koppelen (`aan`) of losmaken: de lijst vervangt bij de api, dus de hele set. Een
 *  deelvraag die er al staat, staat er één keer. */
export function stapDeelvragenNa(huidig: readonly string[] | undefined, deelvraagId: string, aan: boolean): string[] {
  const nu = (huidig ?? []).filter((x) => x !== deelvraagId);
  return aan ? [...nu, deelvraagId] : nu;
}

/** De signalen van de controle die op deze plek horen: op een scenariopagina de stappen van dat scenario, op de lijst
 *  alles. Een deelvraag zonder gebeurtenis en een werkgebied zonder happy scenario gelden overal. */
export function signalenVoor(c: ScenarioControle | null | undefined, scenarioId?: string) {
  if (!c) return null;
  const stappen = scenarioId ? c.stappen_zonder_deelvraag.filter((x) => x.scenario_id === scenarioId) : c.stappen_zonder_deelvraag;
  const uit = { deelvragen: c.deelvragen_zonder_stap, stappen, zonderHappy: c.scenarios_zonder_happy.length > 0 };
  return { ...uit, aantal: uit.deelvragen.length + uit.stappen.length + (uit.zonderHappy ? 1 : 0) };
}

/** De stand van 1e in één regel, voor de werkgebiedsamenvatting: wat er te melden is, of dat alles verbonden is. Zonder
 *  scenario's en deelvragen is er nog niets te controleren. */
export function controleZin(c: ScenarioControle): string {
  const t = c.telling;
  if (!t.scenarios && !t.deelvragen) return "Nog geen scenario's en deelvragen om te verbinden.";
  if (c.in_orde) {
    const uitzondering = t.deelvragen_buiten_scenario + t.stappen_buiten_werkgebied;
    return `Elke deelvraag hangt aan een gebeurtenis en elke gebeurtenis aan een deelvraag${
      uitzondering ? ` (${aantalTekst(uitzondering, "gemotiveerde uitzondering", "gemotiveerde uitzonderingen")})` : ""}.`;
  }
  const delen = [
    c.deelvragen_zonder_stap.length && aantalTekst(c.deelvragen_zonder_stap.length, "deelvraag zonder gebeurtenis", "deelvragen zonder gebeurtenis"),
    c.stappen_zonder_deelvraag.length && aantalTekst(c.stappen_zonder_deelvraag.length, "gebeurtenis zonder deelvraag", "gebeurtenissen zonder deelvraag"),
    c.scenarios_zonder_happy.length && "geen happy scenario",
  ].filter(Boolean) as string[];
  const zin = delen.join(" · ");
  return zin.charAt(0).toUpperCase() + zin.slice(1);
}

// --- Aanvullen (3c) en naspelen (4a), G10e: plan methode-gaten fase 2e ------------------------------------------------

type SignaalSoort = "begrip_zonder_stap" | "vervangen_begrip" | "rechtsfeit_zonder_bron" | "opnieuw_naspelen";

/** Eén signaal zoals `scenario_controle.signalen_in` het geeft: de melding is al een zin, de werkplek bouwt hem niet. */
export interface ScenarioSignaal {
  soort: SignaalSoort;
  /** `soort:id`: de sleutel van een besluit. */
  sleutel: string;
  melding: string;
  stappen: { id: string; nr: string; gebeurtenis: string }[];
  begrip?: { id: string; naam: string };
  opvolger?: { id: string; naam: string } | null;
  naspeling_id?: string;
  /** *Opnieuw naspelen* is niet beslisbaar: naspelen lost het op, niet een reden. */
  beslisbaar: boolean;
  besluit?: { reden: string; door: string; op: string };
}

export interface ScenarioSignalen { open: ScenarioSignaal[]; besloten: ScenarioSignaal[] }

export type Oordeel = "klopt" | "klopt_niet" | "onduidelijk";
export const OORDEEL_LABEL: Record<Oordeel, string> = { klopt: "Klopt", klopt_niet: "Klopt niet", onduidelijk: "Onduidelijk" };
export const OORDEEL_TOON: Record<Oordeel, StatusToon> = { klopt: "groen", klopt_niet: "rood", onduidelijk: "geel" };
export const OORDELEN: Oordeel[] = ["klopt", "klopt_niet", "onduidelijk"];

interface NaspelingTelling { klopt: number; klopt_niet: number; onduidelijk: number; open: number }

interface NaspelingKort {
  id: string; scenario_revisie: number; door: string; begonnen: string; afgerond: string | null;
  telling: NaspelingTelling;
  /** De inhoud veranderde na deze naspeling (K4): speel opnieuw na. */
  opnieuw_naspelen: boolean;
  /** Een nieuwe naspeling op dezelfde inhoud loopt nog: tot die af is, telt deze (de laatste afgeronde). */
  lopend?: string;
}

export interface Naspeling {
  id: string; scenario_id: string; scenario_revisie: number; door: string; begonnen: string; afgerond: string | null;
  /** Dezelfde inhoud als het scenario nu: alleen dan kun je nog oordelen. */
  actueel: boolean;
  telling: NaspelingTelling;
  /** De geaccordeerde begrippen, vastgelegd toen alles klopte (V3). */
  begrippen: { id: string; naam: string; revisie: number }[] | null;
  stappen: { id: string; nr: string; gebeurtenis: string; oordeel?: Oordeel; reden?: string; door?: string; op?: string }[];
}

export interface NaspeelElement { id: string; naam: string; status: string; revisie: number }

/** Per stap de begrippen en regels die de modus *naspelen* ernaast zet, met hun status. */
export interface NaspeelContext {
  scenario_id: string; revisie: number;
  stappen: { stap_id: string; nr: string; begrippen: NaspeelElement[]; regels: NaspeelElement[] }[];
}

const geenSignalen: ScenarioSignalen = { open: [], besloten: [] };

/** De signalen van een scenario, ook als de api ze (nog) niet meegeeft. */
export function signalenVan(s: Pick<Scenario, "signalen"> | null | undefined): ScenarioSignalen {
  return s?.signalen ?? geenSignalen;
}

/** De stand van de naspeling in één regel, voor de kop van de modus. */
export function naspelingZin(n: Pick<Naspeling, "afgerond" | "telling" | "scenario_revisie"> | null | undefined, opnieuw = false): string {
  if (!n) return "Nog niet nagespeeld.";
  const t = n.telling;
  const delen = [
    t.klopt && `${t.klopt} klopt`,
    t.klopt_niet && `${t.klopt_niet} klopt niet`,
    t.onduidelijk && `${t.onduidelijk} onduidelijk`,
  ].filter(Boolean) as string[];
  const stand = n.afgerond ? `Nagespeeld op revisie ${n.scenario_revisie}` : `Naspelen loopt (revisie ${n.scenario_revisie}, nog ${
    aantalTekst(t.open, "stap", "stappen")} open)`;
  return `${stand}${delen.length ? `: ${delen.join(", ")}` : ""}.${opnieuw ? " Het scenario veranderde daarna: speel het opnieuw na." : ""}`;
}

// --- Het stapvoorstel uit de relaties (G10e, plan methode-gaten fase 5 §4, deel 5b) --------------------------------
// De api leidt het af zonder model (`api/app/scenario_voorstel.py`); de werkplek toont toen en nu en neemt over met de
// gewone PATCH. Wat de jurist invulde, blijft: `overnemen` vult per veld alleen wat leeg is.

/** De drie velden van een stap waarover het voorstel gaat. */
export const VOORSTEL_VELDEN = ["toestand_voor", "toestand_na", "rechtsgevolgen"] as const;
export type VoorstelVeld = (typeof VOORSTEL_VELDEN)[number];
export const VOORSTEL_VELD_LABEL: Record<VoorstelVeld, string> = {
  toestand_voor: "Toestand ervoor", toestand_na: "Toestand erna", rechtsgevolgen: "Rechtsgevolgen",
};

/** De relatie achter een voorgesteld rechtsgevolg: een vastgestelde, of nog een voorstel van de keten. */
interface VoorstelRelatie { type: string; leesvorm: string; stand: "vastgesteld" | "voorstel"; herkomst: string }
export interface VoorstelGevolg extends Rechtsgevolg { relatie?: VoorstelRelatie }
export interface VoorstelBetrekking extends Rechtsbetrekking { relatie_stand?: VoorstelRelatie["stand"] }
export interface StapDeel { toestand_voor: VoorstelBetrekking[]; toestand_na: VoorstelBetrekking[]; rechtsgevolgen: VoorstelGevolg[] }

interface VoorstelVerschil { veld: VoorstelVeld; soort: "alleen_voorstel" | "alleen_scenario"; label: string }
interface VoorstelGat { code: string; reden: string }

export interface StapVoorstel {
  stap_id: string; nr: string; gebeurtenis: string;
  /** Wat er nu staat. */
  toen: StapDeel;
  /** Wat de relaties zeggen. */
  voorstel: StapDeel;
  /** Wat *Overnemen* oplevert: een ingevuld veld blijft, een leeg veld krijgt het voorstel. */
  overnemen: StapDeel;
  verschillen: VoorstelVerschil[];
  gaten: VoorstelGat[];
  over_te_nemen: boolean;
}

export interface ScenarioVoorstel {
  scenario_id: string; sid: string; revisie: number; status: ScenarioStatus;
  telling: { stappen: number; met_voorstel: number; met_gat: number; over_te_nemen: number };
  stappen: StapVoorstel[];
}

/** De inhoud na *Overnemen*: voor de gekozen stappen (geen keuze = elke stap die iets over te nemen heeft) de velden uit
 *  `overnemen`. De rest blijft zoals hij is; opslaan laat weg wat de api afleidt (`teBewaren`). */
export function metVoorstel(inhoud: ScenarioInhoud, v: Pick<ScenarioVoorstel, "stappen">, stapIds?: readonly string[]): ScenarioInhoud {
  const per = new Map(v.stappen.filter((s) => s.over_te_nemen && (!stapIds || stapIds.includes(s.stap_id)))
    .map((s) => [s.stap_id, s.overnemen]));
  return {
    ...inhoud,
    stappen: inhoud.stappen.map((st) => {
      const o = st.id ? per.get(st.id) : undefined;
      return o ? { ...st, toestand_voor: o.toestand_voor, toestand_na: o.toestand_na, rechtsgevolgen: o.rechtsgevolgen } : st;
    }),
  };
}

/** De stand van het voorstel in één zin, voor de kop van de kaart. */
export function voorstelZin(t: ScenarioVoorstel["telling"]): string {
  if (!t.stappen) return "Nog geen stappen.";
  const delen = [`${t.met_voorstel} van ${aantalTekst(t.stappen, "stap", "stappen")} met rechtsgevolgen uit de analyse`];
  if (t.met_gat) delen.push(`${aantalTekst(t.met_gat, "stap", "stappen")} met een gat`);
  delen.push(t.over_te_nemen ? `${aantalTekst(t.over_te_nemen, "stap", "stappen")} over te nemen` : "niets over te nemen");
  return `${delen.join(", ")}.`;
}
