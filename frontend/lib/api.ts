// Client-side fetch-helpers. Praten UITSLUITEND met de eigen Next.js-origin (/api/**);
// de BFF-laag injecteert het token server-side. Hier dus geen Authorization-header.

import type {
  RegelVoorstel, RegelVoorstelOvername, RegelVoorstelUitvoerbegrip,
} from "@/lib/regelVoorstellen";
import {
  parseOverzicht as parseModelOverzicht, parseStand as parseModelStand, type Overzicht as ModelOverzicht, type Stand as ModelStand,
} from "@/lib/modelkeuzes";
import { parseContextopbouw, type ContextBoom } from "./contextweergave";
import { parseAntwoord } from "./antwoord";
import { parseKeuzekaart } from "./keuzekaart";
import { parseLijst } from "./lijst";
import { parsePad } from "./pad";
import type { Toetsbesluit, ToetsbesluitInvoer } from "./contenttoets";
import {
  parseKennisvoorstellen, type Aanvulling as KennisAanvulling, type BeheerBesluit, type Indienen as KennisIndienen,
  type Kennisvoorstel,
} from "./kennisvoorstel";
import {
  UIT as WERKPLAATS_UIT, parseImageOnderdeel, parseOnderdeel as parseWerkplaatsOnderdeel, parseOnderdelen, parseStand, parseToets,
  parseVersie, type ImageOnderdeel, type Toets, type WerkplaatsOnderdeel, type WerkplaatsSoort, type WerkplaatsStand, type WerkplaatsVersie,
} from "./werkplaats";
import {
  DOCUMENTEN_UIT, leesbaar, parseDocument, parseDocumentAudit, parseDocumentBeheer, parseDocumentInstellingen, parseDocumenten,
  parseDocumentStand, type DocumentAuditRegel, type DocumentBeheer, type DocumentBeleid, type DocumentInstellingen,
  type DocumentStand, type EigenDocument, type KennisSoort, uploadType,
} from "./documenten";
import { parseBronselectie, type BronselectieOverzicht } from "./bronselectie";
import {
  geldig,
  parseBronnen,
  parseDoel,
  parseElement,
  parseGrounding,
  parseHergebruik,
  parseOverzicht,
  parseKandidaten,
  parseKeuze,
  parseRun,
  parseRunStart,
  parseUitkomst,
} from "./agentEvents";
import { isBegripSamenhang, isConformiteit, type BegripSamenhang, type Conformiteit } from "./begripGraaf";
import type { BegrippenOverzicht } from "./begrippenOverzicht";
import type { BeschikbareConnector } from "./connectorsMenu";
import type {
  ThemaVoorstel,
  Toestanden,
  ApiError,
  ApiTokenCreated,
  ApiTokenOut,
  LlmProfileIn,
  LlmProfileOut,
  LoginVerifyResult,
  BudgetBeleid,
  BudgetProef,
  Connector,
  ConnectorAuditRegel,
  RolBudget,
  MeAccount,
  RegistratieBulkRegel,
  RegistratieOut,
  Role,
  TempPassword,
  TestResult,
  TotpBegin,
  UserCreated,
  UserOut,
  VerbruikRegel,
  Verbruiksstand,
  WaardeSoort,
} from "./types";
import type {
  ArtefactVersie,
  KaartVoorstellenAntwoord,
  RegelKaartVoorstellenAntwoord,
  VoorbeeldOordeel,
  Bevestiging,
  AdminBerichtenPaginaOut,
  AdminBerichtOut,
  AgentContext,
  AgentDoelInvoer,
  AgentDoel,
  AgentGrounding,
  BeurtUitkomst,
  AgentHergebruik,
  AgentKandidaat,
  AgentRun,
  Bericht,
  BerichtAanmakenIn,
  BerichtenPaginaOut,
  BerichtInvoer,
  BerichtOut,
  BerichtPublicatieIn,
  AkkoordAntwoord,
  AkkoordInvoer,
  Begrip,
  BegripInhoud,
  BegrippenRun,
  BronnenRun,
  BegripRelatie,
  BegripRevisie,
  BegrippenLijst,
  Bron,
  Bronselectie,
  BronselectieInvoer,
  BronRol,
  Dekking,
  DocumentSamenvatting,
  WerkgebiedLagen,
  Gesprek,
  GesprekSamenvatting,
  GroepenAntwoord,
  Herbeoordelingen,
  RelatiesAntwoord,
  RelatieType,
  KandidatenAntwoord,
  KoppelBeoordeling,
  KoppelRol,
  KoppelStand,
  OngelezenAantalOut,
  RunStart,
  VoorstelElement,
  Werkgebied,
  DeelvraagDetail,
  DeelvraagOnderwerpen,
  DeelvraagSoort,
  NieuweDeelvraag,
  WerkgebiedAuditRegel,
  WerkgebiedInvoer,
  WerkgebiedSamenvatting,
  WerkgebiedWijziging,
} from "./types";
import { parseDelegaties } from "./delegatie";
import { parseArtefact } from "./artefact";
import { parseCatalogus, parseOnderdeel, type Catalogus, type OnderdeelDetail } from "./catalogus";
import { isRelatiesAntwoord } from "./begripRelaties";
import { isDekking, isHerbeoordelingen } from "./herbeoordeling";
import { pathSegment } from "./url";
import type {
  PassageBeoordeling, Regel, RegelInhoudDeel, RegelKeten, RegelRevisie, RegelSoort, VoorbeeldOordeel as RegelOordeel,
} from "./regels";
import type { RegelsOverzicht } from "./regelsOverzicht";
import {
  teBewaren, type NaspeelContext, type Naspeling, type Oordeel, type Scenario, type ScenarioControle, type ScenarioInhoud,
  type ScenarioRevisie, type ScenarioSignalen, type ScenarioVoorstel,
} from "./scenario";
import type { Aanhaking, BesluitInvoer, OpenPunt } from "./openPunten";
import { parseHerleiding, type Herleiding, type Ingang as HerleidingIngang } from "./herleiding";
import { parseWerkgebiedToets, type WerkgebiedToets } from "./toets";
import { parseBevestiging } from "./werkgebiedAnnoteren";
import { parseVervolg } from "./vraagLex";
import { parseVraagkaart } from "./vraagkaart";

export async function parseError(res: Response): Promise<ApiError> {
  // Onder HTTP/2 is `statusText` leeg; zonder JSON-body stond er dan niets ("niet geladen ()").
  let detail = res.statusText || `HTTP ${res.status}`;
  let reden: string | undefined;
  let data: Record<string, unknown> | undefined;
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") {
      detail = body.detail;
    } else if (body?.detail && typeof body.detail === "object") {
      // Een gestructureerde fout (`{reden, melding, …}`). Het `melding`-veld bestaat juist om
      // getoond te worden; die eruit halen scheelt dat er rauwe JSON in beeld komt. Zonder melding
      // blijft de JSON de terugval – een fout zonder leesbare tekst mag niet onzichtbaar worden.
      data = body.detail as Record<string, unknown>;
      reden = typeof data.reden === "string" ? data.reden : undefined;
      detail =
        typeof data.melding === "string" && data.melding.trim()
          ? data.melding
          : JSON.stringify(body.detail);
    }
  } catch {
    /* geen JSON-body */
  }
  if (res.status === 401) naarInloggen();
  return { status: res.status, detail, reden, data };
}

let opWegNaarInloggen = false;

/** De sessie is verlopen of ingetrokken: naar het inlogscherm, met de huidige plek als terugweg.
 *
 *  Een 401 betekent bij de BFF en de api altijd "geen geldige sessie" (een verkeerd wachtwoord is een
 *  400 of een `ok: false`). Zonder deze stap kwam "Niet ingelogd." als losse tekst in een bubbel of
 *  melding terecht en bleef de werkplek doen alsof er gewerkt kon worden. Eén keer per paginaleven:
 *  een handvol gelijktijdige calls die allemaal 401 krijgen, hoeven niet elk opnieuw te navigeren.
 *  De login-routes zelf komen hier niet langs – die handelen hun 401 af zonder `parseError`. */
export function naarInloggen(): void {
  if (typeof window === "undefined" || opWegNaarInloggen) return;
  if (window.location.pathname.startsWith("/login")) return;
  opWegNaarInloggen = true;
  const terug = window.location.pathname + window.location.search;
  // Harde navigatie, geen router: de sessie is weg, en de middleware moet de volgende paginalaad
  // opnieuw beoordelen (zie ook `LoginClient`).
  const doel = new URL("/login", window.location.origin);
  doel.searchParams.set("callbackUrl", terug);
  window.location.href = doel.href;
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as T;
}

const lopendeGets = new Map<string, Promise<unknown>>();

/** Elke aanroep naar de eigen `/api/**` loopt hierlangs. Een mutatie (alles behalve GET/HEAD) vergeet de lopende gedeelde
 *  GET's, bij het versturen én als hij terug is: een herlaadactie na de mutatie mag niet aansluiten bij een GET die vóór
 *  of tijdens de mutatie startte, anders staat de oude stand in beeld (codereview dec 2026, FL1; na een 412 meldt de
 *  webapp "De nieuwste stand staat nu in beeld"). */
function bff(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const methode = (init?.method ?? "GET").toUpperCase();
  if (methode === "GET" || methode === "HEAD") return fetch(input, init);
  lopendeGets.clear();
  const vergeet = () => lopendeGets.clear();
  const uit = fetch(input, init);
  uit.then(vergeet, vergeet);
  return uit;
}

/** Een GET die gelijktijdige identieke aanroepen één verzoek laat delen: de werkgebiedschil en een artefact vragen bij het
 *  laden soms hetzelfde (de begrippen), en de api rekent dat anders twee keer (performance, 17 dec 2026). Alleen zolang
 *  het verzoek loopt: daarna vraagt de volgende aanroep weer vers. Elke aanroeper krijgt een eigen kopie. */
async function gedeeldeGet<T>(url: string): Promise<T> {
  let lopend = lopendeGets.get(url) as Promise<T> | undefined;
  if (!lopend) {
    lopend = bff(url, { cache: "no-store" }).then((res) => json<T>(res));
    lopendeGets.set(url, lopend);
    const weg = () => { if (lopendeGets.get(url) === lopend) lopendeGets.delete(url); };
    lopend.then(weg, weg);
  }
  return structuredClone(await lopend);
}

/** JSON.parse dat `null` teruggeeft in plaats van te gooien. Bewust `unknown`: wat er binnenkomt
 *  staat niet vast, en dat is precies waarom de aanroeper het langs een schema haalt. */
function veiligJson(s: string): unknown {
  try {
    return JSON.parse(s);
  } catch {
    return null;
  }
}

export function isApiError(e: unknown): e is ApiError {
  return typeof e === "object" && e !== null && "status" in e && "detail" in e;
}

/** De leesbare reden achter een mislukte aanroep.
 *
 *  Let op waaróm dit bestaat: een `ApiError` is een object-literal, géén `Error`-instantie. Een
 *  handler die `e instanceof Error ? e.message : "<generiek>"` schrijft, valt dus bij *elke*
 *  api-fout terug op de generieke tekst – en dan wordt "een agent-voorstel verwerp je" (409)
 *  onzichtbaar achter "de markering is niet gewist". Gebruik deze helper, niet `instanceof`.
 */
export function foutTekst(e: unknown, terugval = "Er ging iets mis."): string {
  if (isApiError(e)) return e.detail;
  return (e as Error)?.message || terugval;
}

// --- De catalogus van Lex (ADR-014): alleen lezen -----------------------------

export async function haalCatalogus(): Promise<Catalogus> {
  const uit = parseCatalogus(await json<unknown>(await bff("/api/catalogus", { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord van de catalogus.");
  return uit;
}

export async function haalOnderdeel(soort: string, naam: string): Promise<OnderdeelDetail> {
  const uit = parseOnderdeel(await json<unknown>(await bff(
    `/api/catalogus/${pathSegment(soort)}/${pathSegment(naam)}`, { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord van de catalogus.");
  return uit;
}

// --- De werkplaats (ADR-016 deel B): concepten met versies --------------------------------

/** Staat de werkplaats aan en wat mag deze gebruiker. Nooit een fout: wat niet te lezen is, is "uit", zodat een
 *  omgeving zonder werkplaats er precies zo uitziet als voorheen. */
export async function haalWerkplaatsStand(): Promise<WerkplaatsStand> {
  try {
    const res = await bff("/api/werkplaats/stand", { cache: "no-store" });
    return res.ok ? parseStand(await res.json()) : WERKPLAATS_UIT;
  } catch {
    return WERKPLAATS_UIT;
  }
}

export async function haalConcepten(): Promise<WerkplaatsOnderdeel[]> {
  return parseOnderdelen(await json<unknown>(await bff("/api/werkplaats/onderdelen", { cache: "no-store" })));
}

/** Een nieuw concept: leeg (met de verplichte velden), of met `uit_image` de versie die nu draait (*Bewerken*). */
export async function maakConcept(v: { soort: WerkplaatsSoort; naam: string; uit_image?: boolean }): Promise<WerkplaatsOnderdeel> {
  const uit = parseWerkplaatsOnderdeel(await json<unknown>(await bff("/api/werkplaats/onderdelen", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(v),
  })));
  if (!uit) throw new Error("Onverwacht antwoord van de werkplaats.");
  return uit;
}

export async function haalConcept(id: string): Promise<WerkplaatsOnderdeel> {
  const uit = parseWerkplaatsOnderdeel(await json<unknown>(await bff(
    `/api/werkplaats/onderdelen/${pathSegment(id)}`, { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord van de werkplaats.");
  return uit;
}

export async function haalConceptVersie(id: string, nummer: number): Promise<WerkplaatsVersie> {
  const uit = parseVersie(await json<unknown>(await bff(
    `/api/werkplaats/onderdelen/${pathSegment(id)}/versies/${nummer}`, { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord van de werkplaats.");
  return uit;
}

/** Poort 1 zonder op te slaan: wat de controle van deze bestanden vindt. */
export async function toetsConcept(v: { soort: WerkplaatsSoort; naam: string; bestanden: Record<string, string> }, signal?: AbortSignal): Promise<Toets> {
  const uit = parseToets(await json<unknown>(await bff("/api/werkplaats/toets", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(v), signal,
  })));
  if (!uit) throw new Error("Onverwacht antwoord van de werkplaats.");
  return uit;
}

/** Een volgende versie. `na_versie` is de versie waarop deze voortbouwt: is er intussen een nieuwere, dan 409. */
export async function slaConceptOp(id: string, v: { bestanden: Record<string, string>; na_versie: number; toelichting: string;
  /** De gebruiker heeft verwerkt wat er nu draait: de versie bouwt voort op deze hash uit het image. */
  basis_hash?: string }): Promise<WerkplaatsVersie> {
  const uit = parseVersie(await json<unknown>(await bff(`/api/werkplaats/onderdelen/${pathSegment(id)}/versies`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(v),
  })));
  if (!uit) throw new Error("Onverwacht antwoord van de werkplaats.");
  return uit;
}

/** De versie die nu draait, met de bestanden; voor een concept dat achterloopt. */
export async function haalImageOnderdeel(soort: WerkplaatsSoort, naam: string): Promise<ImageOnderdeel> {
  const uit = parseImageOnderdeel(await json<unknown>(await bff(
    `/api/werkplaats/image/${pathSegment(soort)}/${pathSegment(naam)}`, { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord van de werkplaats.");
  return uit;
}

export async function trekConceptIn(id: string): Promise<void> {
  await json<unknown>(await bff(`/api/werkplaats/onderdelen/${pathSegment(id)}/intrekken`, { method: "POST" }));
}

// --- Admin: LLM-modelprofielen ----------------------------------------------

export async function listProfiles(): Promise<LlmProfileOut[]> {
  const res = await bff("/api/admin/profiles", { cache: "no-store" });
  return json<LlmProfileOut[]>(res);
}

export async function saveProfile(name: string, body: LlmProfileIn): Promise<LlmProfileOut> {
  const res = await bff(`/api/admin/profiles/${encodeURIComponent(name)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return json<LlmProfileOut>(res);
}

export async function deleteProfile(name: string): Promise<void> {
  const res = await bff(`/api/admin/profiles/${encodeURIComponent(name)}`, { method: "DELETE" });
  if (!res.ok) throw await parseError(res);
}

export async function setDefaultProfile(name: string): Promise<LlmProfileOut> {
  const res = await bff(`/api/admin/profiles/${encodeURIComponent(name)}/default`, { method: "POST" });
  return json<LlmProfileOut>(res);
}

export async function testProfile(name: string): Promise<TestResult> {
  const res = await bff(`/api/admin/profiles/${encodeURIComponent(name)}/test`, { method: "POST" });
  return json<TestResult>(res);
}

// --- Admin: gebruikers ------------------------------------------------------

export async function listUsers(): Promise<UserOut[]> {
  const res = await bff("/api/admin/users", { cache: "no-store" });
  return json<UserOut[]>(res);
}

export async function createUser(userid: string, email: string, role: Role): Promise<UserCreated> {
  const res = await bff("/api/admin/users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ userid, email, role }),
  });
  return json<UserCreated>(res);
}

export async function patchUser(
  userid: string,
  body: { role?: Role; active?: boolean },
): Promise<UserOut> {
  const res = await bff(`/api/admin/users/${encodeURIComponent(userid)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return json<UserOut>(res);
}

export async function resetUserPassword(userid: string): Promise<TempPassword> {
  const res = await bff(`/api/admin/users/${encodeURIComponent(userid)}/reset-password`, { method: "POST" });
  return json<TempPassword>(res);
}

export async function resetUser2fa(userid: string): Promise<void> {
  const res = await bff(`/api/admin/users/${pathSegment(userid)}/2fa-reset`, { method: "POST" });
  if (!res.ok) throw await parseError(res);
}

export async function resetVerbruik(userid: string): Promise<VerbruikRegel> {
  const res = await bff(`/api/admin/users/${pathSegment(userid)}/verbruik-reset`, { method: "POST" });
  return json<VerbruikRegel>(res);
}

export async function deleteUser(userid: string): Promise<void> {
  const res = await bff(`/api/admin/users/${encodeURIComponent(userid)}`, { method: "DELETE" });
  if (!res.ok) throw await parseError(res);
}

// --- Tokenbudget ------------------------------------------------------------

/** De eigen stand. Stil falen is hier NIET gepast: de aanroeper beslist wat hij toont. */
export async function getVerbruik(): Promise<Verbruiksstand> {
  const res = await bff("/api/account/verbruik", { cache: "no-store" });
  return json<Verbruiksstand>(res);
}

/** Wat de beheerder aanzette, voor het menu *Bronnen en plugins* (ADR-013). */
export async function haalConnectors(): Promise<{ aan: string[]; connectors: BeschikbareConnector[] }> {
  const res = await bff("/api/connectors", { cache: "no-store" });
  return json<{ aan: string[]; connectors: BeschikbareConnector[] }>(res);
}

/** De plugins die de beheerder aanbiedt (plan contenttoets, C4); een storing geeft een lege lijst. */
export async function haalPlugins(): Promise<import("./plugins").AangebodenPlugin[]> {
  const { parsePlugins } = await import("./plugins");
  try {
    const res = await bff("/api/plugins", { cache: "no-store" });
    return res.ok ? parsePlugins(await res.json()) : [];
  } catch {
    return [];
  }
}

/** Een plugin in de beheertab: de beschrijving uit de code en of de beheerder hem aanbiedt. */
export interface PluginBeheer { naam: string; label: string; beschrijving: string; commando: string; aan: boolean; door: string; bijgewerkt: string }

export async function listPlugins(): Promise<PluginBeheer[]> {
  const res = await bff("/api/admin/plugins", { cache: "no-store" });
  return json<PluginBeheer[]>(res);
}

export async function zetPlugin(naam: string, aan: boolean): Promise<PluginBeheer> {
  const res = await bff(`/api/admin/plugins/${pathSegment(naam)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ aan }),
  });
  return json<PluginBeheer>(res);
}

export async function listConnectors(): Promise<Connector[]> {
  const res = await bff("/api/admin/connectors", { cache: "no-store" });
  return json<Connector[]>(res);
}

export async function zetConnector(naam: string, aan: boolean): Promise<Connector> {
  const res = await bff(`/api/admin/connectors/${pathSegment(naam)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ aan }),
  });
  return json<Connector>(res);
}

/** Welk model Lex per agentprofiel en stap gebruikt, voor iedereen (plan instellingen-aanpassingen, PR 5). */
export async function haalModelkeuzes(): Promise<ModelStand> {
  const uit = parseModelStand(await json<unknown>(await bff("/api/modelkeuzes", { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord over de modelkeuzes.");
  return uit;
}

/** De modelkeuzes voor het beheer: per sleutel het gekozen profiel, per profiel waar het gekozen is. */
export async function haalModelkeuzesBeheer(): Promise<ModelOverzicht> {
  const uit = parseModelOverzicht(await json<unknown>(await bff("/api/admin/modelkeuzes", { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord over de modelkeuzes.");
  return uit;
}

/** Een profiel kiezen voor een agentprofiel of stap, of `null`: terug naar de standaard. */
export async function zetModelkeuze(sleutel: string, profiel: string | null): Promise<void> {
  await json<unknown>(await bff(`/api/admin/modelkeuzes/${pathSegment(sleutel)}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ profiel }),
  }));
}

export async function connectorAudit(naam: string): Promise<ConnectorAuditRegel[]> {
  const res = await bff(`/api/admin/connectors/${pathSegment(naam)}/audit`, { cache: "no-store" });
  return json<ConnectorAuditRegel[]>(res);
}

export async function getBudgetBeleid(): Promise<BudgetBeleid> {
  const res = await bff("/api/admin/budget", { cache: "no-store" });
  return json<BudgetBeleid>(res);
}

/** `anker` weglaten laat het staan. De werkplek stuurt het met offset ("2026-11-23T00:00:00+01:00", `metOffset`). */
export interface BudgetBeleidIn {
  periode_dagen: number;
  /** Groter dan 0: per zoveel kalendermaanden. */
  periode_maanden?: number;
  actief: boolean;
  anker?: string;
}

export async function zetBudgetBeleid(body: BudgetBeleidIn): Promise<BudgetBeleid> {
  const res = await bff("/api/admin/budget", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return json<BudgetBeleid>(res);
}

/** Wat dit beleid zou doen, zonder het op te slaan: het venster en wie daarin boven zijn budget zit. */
export async function proefBudgetBeleid(body: BudgetBeleidIn): Promise<BudgetProef> {
  const res = await bff("/api/admin/budget/proef", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return json<BudgetProef>(res);
}

export async function zetRolBudget(rol: string, tokens: number): Promise<RolBudget> {
  const res = await bff(`/api/admin/budget/rollen/${pathSegment(rol)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tokens }),
  });
  return json<RolBudget>(res);
}

export async function listVerbruik(): Promise<VerbruikRegel[]> {
  const res = await bff("/api/admin/verbruik", { cache: "no-store" });
  return json<VerbruikRegel[]>(res);
}

// --- Admin: zelfregistratie-aanvragen ---------------------------------------

export async function listRegistraties(status?: string): Promise<RegistratieOut[]> {
  const q = status ? `?status=${encodeURIComponent(status)}` : "";
  const res = await bff(`/api/admin/registraties${q}`, { cache: "no-store" });
  return json<RegistratieOut[]>(res);
}

/** Goedkeuren maakt het account aan. `userid` leeg = het voorstel overnemen. */
export async function approveRegistratie(
  id: number,
  body: { userid?: string; role: Role },
): Promise<UserOut> {
  const res = await bff(`/api/admin/registraties/${id}/goedkeuren`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return json<UserOut>(res);
}

export async function rejectRegistratie(id: number, reden: string): Promise<void> {
  const res = await bff(`/api/admin/registraties/${id}/afwijzen`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reden }),
  });
  if (!res.ok) throw await parseError(res);
}

export async function approveRegistraties(
  ids: number[],
  role: Role,
): Promise<RegistratieBulkRegel[]> {
  const res = await bff("/api/admin/registraties/goedkeuren", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids, role }),
  });
  return json<RegistratieBulkRegel[]>(res);
}

/** Verwijderen is de enige manier om het e-mailadres weer vrij te geven. */
export async function deleteRegistratie(id: number): Promise<void> {
  const res = await bff(`/api/admin/registraties/${id}`, { method: "DELETE" });
  if (!res.ok) throw await parseError(res);
}

// --- Admin: genereerbare API-tokens -----------------------------------------

export async function listApiTokens(): Promise<ApiTokenOut[]> {
  const res = await bff("/api/admin/api-tokens", { cache: "no-store" });
  return json<ApiTokenOut[]>(res);
}

/** Zonder `userid` een admin-token, met `userid` een accounttoken dat als dat account inlogt. */
export async function createApiToken(label: string, userid?: string): Promise<ApiTokenCreated> {
  const res = await bff("/api/admin/api-tokens", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(userid ? { label, userid } : { label }),
  });
  return json<ApiTokenCreated>(res);
}

export async function revokeApiToken(id: string): Promise<void> {
  const res = await bff(`/api/admin/api-tokens/${encodeURIComponent(id)}`, { method: "DELETE" });
  if (!res.ok) throw await parseError(res);
}

// --- Login (pre-check vóór de Auth.js-sessie) -------------------------------

/** Stap A – pre-check: kloppen userid+wachtwoord, en is 2FA vereist? Een vertrouwd apparaat (cookie)
 *  levert direct code "ok". Zet zelf geen sessie. */
export async function loginVerify(
  userid: string,
  password: string,
): Promise<LoginVerifyResult> {
  const res = await bff("/api/login-verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ userid, password }),
  });
  // Een 5xx is een storing, geen oordeel over de inloggegevens: gooien, zodat de aanroeper zijn
  // "dienst niet bereikbaar"-melding toont. Zonder die worp werd een platte API hier stilzwijgend
  // "invalid" – en las de gebruiker dat zijn wachtwoord fout was. De API wijst een login af met een
  // 200 + `ok: false`, dus daar raakt dit niet aan.
  if (res.status >= 500) throw await parseError(res);
  if (!res.ok && res.status !== 200) {
    return { ok: false, code: res.status === 429 ? "rate" : "invalid", userid: "", email: "", role: "" };
  }
  return (await res.json()) as LoginVerifyResult;
}

/** Stap B – verifieer de 2FA-code op het aparte /login/2fa-scherm via het login-ticket (httpOnly
 *  cookie). `remember` zet de trusted-device-cookie (30 dagen). Zet zelf geen sessie. */
export async function login2fa(
  userid: string,
  totp: string,
  remember: boolean,
): Promise<LoginVerifyResult> {
  const res = await bff("/api/login-2fa", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ userid, totp, remember }),
  });
  // Zie `loginVerify`: alleen een 5xx is een storing. De 401 van deze route (login-ticket verlopen)
  // blijft een gewone afwijzing – die hoort je terug naar stap A te sturen, niet naar een storing.
  if (res.status >= 500) throw await parseError(res);
  if (!res.ok && res.status !== 200) {
    return { ok: false, code: res.status === 429 ? "rate" : "invalid", userid: "", email: "", role: "" };
  }
  return (await res.json()) as LoginVerifyResult;
}

// --- PoC-disclaimer ----------------------------------------------------------

export async function accepteerDisclaimer(): Promise<void> {
  const res = await bff("/api/disclaimer", { method: "POST" });
  if (!res.ok) throw await parseError(res);
}

/** Bij het uitloggen: de sessiecookie overleeft anders een logout in dezelfde browsersessie. */
export async function wisDisclaimer(): Promise<void> {
  await bff("/api/disclaimer", { method: "DELETE" }).catch(() => {
    /* uitloggen mag hier nooit op stuklopen */
  });
}

// --- Account (self-service): 2FA --------------------------------------------

export async function getAccount(): Promise<MeAccount> {
  const res = await bff("/api/account/me", { cache: "no-store" });
  return json<MeAccount>(res);
}

/** De stand van de rondleiding bij de gebruiker: alleen wat je meegeeft, verandert. */
export async function zetRondleiding(
  wijziging: { aangeboden?: number; knop?: boolean },
): Promise<Pick<MeAccount, "rondleiding_aangeboden" | "rondleiding_knop">> {
  const res = await bff("/api/account/rondleiding", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(wijziging),
  });
  return json(res);
}

/** Start een koppeling. Met `totp` (een code van de huidige app of een herstelcode) is het opnieuw koppelen terwijl
 *  2FA aan blijft: de nieuwe app vervangt de oude pas bij `activate2fa`. */
export async function begin2fa(password: string, totp?: string): Promise<TotpBegin> {
  const res = await bff("/api/account/2fa/begin", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(totp ? { password, totp } : { password }),
  });
  return json<TotpBegin>(res);
}

/** Geeft de herstelcodes: die zijn hierna nergens meer op te vragen. */
export async function activate2fa(totp: string): Promise<string[]> {
  const res = await bff("/api/account/2fa/activate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ totp }),
  });
  if (!res.ok) throw await parseError(res);
  return ((await res.json()) as { codes: string[] }).codes;
}

/** Een nieuwe set herstelcodes, op vertoon van een code uit de app of een herstelcode. */
export async function vervangHerstelcodes(totp: string): Promise<string[]> {
  const res = await bff("/api/account/2fa/herstelcodes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ totp }),
  });
  if (!res.ok) throw await parseError(res);
  return ((await res.json()) as { codes: string[] }).codes;
}

export async function disable2fa(totp: string): Promise<void> {
  const res = await bff("/api/account/2fa/disable", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ totp }),
  });
  if (!res.ok) throw await parseError(res);
}

export async function changePassword(current: string, nieuw: string): Promise<void> {
  const res = await bff("/api/account/password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ current, new: nieuw }),
  });
  if (!res.ok) throw await parseError(res);
}

// --- Annotatie-workbench -----------------------------------------------------

/** De annotatielagen – één per bronnode, gedeeld. `mijn` beperkt tot lagen waar je zelf iets aan
 *  deed (dat staat in de audit; een laag heeft geen eigenaar). */
export async function lijstLagen(opties: { mijn?: boolean; limit?: number } = {}): Promise<DocumentSamenvatting[]> {
  const qs = new URLSearchParams({ limit: String(opties.limit ?? 200) });
  if (opties.mijn) qs.set("mijn", "true");
  return json<DocumentSamenvatting[]>(await bff(`/api/annotatie/v2/node-lagen?${qs}`, { cache: "no-store" }));
}

/** De lagen van één werkgebied, met de eenheden van de werkvoorraad (plan annotaties-en-begrippen-scheiden A1/A2): wat
 *  bij het werkgebied hoort rekent de api uit de bronboom. `volledig: false` als een regeling niet te lezen was. */
export async function lijstWerkgebiedLagen(werkgebiedId: string, opties: { mijn?: boolean } = {}): Promise<WerkgebiedLagen> {
  // De api geeft hoogstens 200 lagen per verzoek (`le=200`) en zegt hoeveel er zijn (`totaal`): blader door tot alles er
  // is, anders vallen kaarten stil weg (review van #2267). De eenheden komen bij elke bladzijde helemaal mee.
  const blad = async (offset: number) => {
    const qs = new URLSearchParams({ limit: String(WERKGEBIED_LAGEN_PER_BLAD), offset: String(offset), werkgebied_id: werkgebiedId });
    if (opties.mijn) qs.set("mijn", "true");
    return json<WerkgebiedLagen>(await bff(`/api/annotatie/v2/node-lagen?${qs}`, { cache: "no-store" }));
  };
  const eerste = await blad(0);
  const lagen = [...eerste.lagen];
  while (lagen.length < (eerste.totaal ?? 0)) {
    const volgende = await blad(lagen.length);
    if (!volgende.lagen.length) break;
    lagen.push(...volgende.lagen);
  }
  return { ...eerste, lagen };
}
const WERKGEBIED_LAGEN_PER_BLAD = 200;

// --- Gesprekken (chatgeschiedenis; per-gebruiker via de BFF-X-User-Id) ------

export interface GesprekFilter {
  werkgebiedId?: string;
  gearchiveerd?: boolean;
  /** Zoek in de titel en de tekst van de berichten (server-side, alleen eigen gesprekken). */
  q?: string;
}

export async function lijstGesprekken(
  opties: GesprekFilter & { limit?: number; offset?: number } = {},
): Promise<GesprekSamenvatting[]> {
  const qs = new URLSearchParams();
  if (opties.werkgebiedId !== undefined) qs.set("werkgebied_id", opties.werkgebiedId);
  if (opties.gearchiveerd !== undefined) qs.set("gearchiveerd", String(opties.gearchiveerd));
  if (opties.q?.trim()) qs.set("q", opties.q.trim());
  if (opties.limit !== undefined) qs.set("limit", String(opties.limit));
  if (opties.offset) qs.set("offset", String(opties.offset));
  return json<GesprekSamenvatting[]>(await bff(qs.size ? `/api/gesprekken?${qs}` : "/api/gesprekken", { cache: "no-store" }));
}

/** De delegaties van één eigen gesprek (ADR-016 §A5, ADR-012), nieuwste eerst: de stand van zijn subagents of regie.
 *  Eén verzoek per gesprek, gedeeld door alle blokken en de sidebar, tot `vergeetDelegaties` (een `regie_taak`, het eind
 *  van een beurt). Faalt het, dan een lege lijst en de volgende keer opnieuw: de stand is een hulpmiddel. */
const delegatieCache = new Map<string, Promise<import("./types").Delegatie[]>>();

export function haalDelegaties(gesprekId: string): Promise<import("./types").Delegatie[]> {
  const bestaand = delegatieCache.get(gesprekId);
  if (bestaand) return bestaand;
  const qs = new URLSearchParams({ gesprek_id: gesprekId, limit: "50" });
  const belofte = bff(`/api/delegaties?${qs}`, { cache: "no-store" })
    .then((res) => json<unknown>(res))
    .then((body) => parseDelegaties(body))
    .catch(() => {
      delegatieCache.delete(gesprekId);
      return [];
    });
  delegatieCache.set(gesprekId, belofte);
  return belofte;
}

const delegatieLuisteraars = new Set<(gesprekId?: string) => void>();

/** De stand van de delegaties van dit gesprek (of van alle) is veranderd: de volgende vraag haalt hem opnieuw, en wie
 *  luistert (een blok op een eerder bericht, de sidebar) haalt hem nu. */
export function vergeetDelegaties(gesprekId?: string): void {
  if (gesprekId) delegatieCache.delete(gesprekId);
  else delegatieCache.clear();
  for (const f of delegatieLuisteraars) f(gesprekId);
}

/** Luister naar `vergeetDelegaties`; geeft de functie die de luisteraar weghaalt. */
export function luisterNaarDelegaties(f: (gesprekId?: string) => void): () => void {
  delegatieLuisteraars.add(f);
  return () => { delegatieLuisteraars.delete(f); };
}

/** De api geeft hoogstens zoveel gesprekken per verzoek (`limit`, `le=200`). */
export const GESPREKKEN_PER_VERZOEK = 200;

/** De eerste `aantal` gesprekken met dit filter, in zoveel verzoeken als nodig, en of er daarna nog meer zijn.
 *  Eén extra gevraagd gesprek beantwoordt die vraag; zo verdwijnt er nooit stil een gesprek uit de lijst. */
export async function laadGesprekken(
  filter: GesprekFilter,
  aantal: number,
): Promise<{ lijst: GesprekSamenvatting[]; meer: boolean }> {
  const lijst: GesprekSamenvatting[] = [];
  const gezien = new Set<string>();
  let offset = 0;
  while (offset < aantal + 1) {
    const limit = Math.min(GESPREKKEN_PER_VERZOEK, aantal + 1 - offset);
    const stuk = await lijstGesprekken({ ...filter, limit, offset });
    offset += stuk.length;
    // Tussen twee verzoeken kan een gesprek een plek opschuiven; dan niet twee keer tonen.
    for (const g of stuk) if (!gezien.has(g.id)) { gezien.add(g.id); lijst.push(g); }
    if (stuk.length < limit) return { lijst, meer: false };
  }
  return { lijst: lijst.slice(0, aantal), meer: true };
}

export async function maakGesprek(titel = "", werkgebiedId = ""): Promise<Gesprek> {
  const res = await bff("/api/gesprekken", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ titel, werkgebied_id: werkgebiedId }),
  });
  return json<Gesprek>(res);
}

export async function haalGesprek(id: string): Promise<Gesprek> {
  return json<Gesprek>(await bff(`/api/gesprekken/${pathSegment(id)}`, { cache: "no-store" }));
}

/** De contextopbouw van de deelgesprekken van een gesprek: de boom van de contextweergave. Een vorm die niet past, is
 *  een lege boom. */
export async function haalContextBoom(id: string): Promise<ContextBoom> {
  const v = await json<unknown>(await bff(`/api/gesprekken/${pathSegment(id)}/contextopbouw`, { cache: "no-store" }));
  const kinderen = typeof v === "object" && v !== null && Array.isArray((v as { kinderen?: unknown }).kinderen)
    ? (v as { kinderen: unknown[] }).kinderen : [];
  return {
    gesprek_id: id,
    kinderen: kinderen.filter((k): k is Record<string, unknown> => typeof k === "object" && k !== null).map((k) => ({
      gesprek_id: typeof k.gesprek_id === "string" ? k.gesprek_id : "", titel: typeof k.titel === "string" ? k.titel : "",
      berichten: (Array.isArray(k.berichten) ? k.berichten : [])
        .filter((b): b is Record<string, unknown> => typeof b === "object" && b !== null)
        .map((b) => ({ run_id: typeof b.run_id === "string" ? b.run_id : "", contextopbouw: b.contextopbouw })),
    })).filter((k) => k.gesprek_id),
  };
}

export async function voegBerichtToe(id: string, bericht: BerichtInvoer): Promise<Bericht> {
  const res = await bff(`/api/gesprekken/${pathSegment(id)}/berichten`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(bericht),
  });
  return json<Bericht>(res);
}

export async function hernoemGesprek(id: string, titel: string): Promise<Gesprek> {
  return wijzigGesprek(id, { titel });
}

/** Titel, werkgebied (`""` = loskoppelen) of archief; alleen wat meekomt verandert. */
export async function wijzigGesprek(
  id: string,
  wijziging: { titel?: string; werkgebied_id?: string; gearchiveerd?: boolean; connectors?: string[] | null;
    plugins?: string[] | null },
): Promise<Gesprek> {
  const res = await bff(`/api/gesprekken/${pathSegment(id)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(wijziging),
  });
  return json<Gesprek>(res);
}

/** De besluiten over de contenttoets in het bericht van een run (plan contenttoets, C7). */
export async function haalToetsbesluiten(gesprekId: string, runId: string): Promise<Toetsbesluit[]> {
  const res = await bff(`/api/gesprekken/${pathSegment(gesprekId)}/runs/${pathSegment(runId)}/toetsbesluiten`, { cache: "no-store" });
  return json<Toetsbesluit[]>(res);
}

/** Het besluit over één bevinding; een lege invoer wist het. Geeft alle besluiten van de toets terug. */
export async function zetToetsbesluit(gesprekId: string, runId: string, nr: number, invoer: ToetsbesluitInvoer): Promise<Toetsbesluit[]> {
  const res = await bff(`/api/gesprekken/${pathSegment(gesprekId)}/runs/${pathSegment(runId)}/toetsbesluiten/${nr}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(invoer),
  });
  return json<Toetsbesluit[]>(res);
}

/** Verwijder een gesprek. Een 404 telt als geslaagd: dan is het al weg, en dat is precies wat er
 *  gevraagd werd. Anders levert een tweede klik – of een tabblad dat hetzelfde gesprek al opruimde –
 *  de melding "Het gesprek is niet verwijderd" over iets dat wél verwijderd is. */
export async function verwijderGesprek(id: string): Promise<void> {
  const res = await bff(`/api/gesprekken/${pathSegment(id)}`, { method: "DELETE" });
  if (!res.ok && res.status !== 404) throw await parseError(res);
}

/** Gesprekken opruimen per groep (instellingen → Gesprekken). **Recent** = actief en los, **archief** = alles wat
 *  gearchiveerd is, ook uit een werkgebied. */
export type GesprekGroep = "recent" | "archief";

/** Na een bulkhandeling: wat er wegging of verhuisde. */
export interface GesprekkenBulkUitkomst {
  aantal: number;
  ids: string[];
}

export async function gesprekkenTelling(): Promise<Record<GesprekGroep, number>> {
  return json<Record<GesprekGroep, number>>(await bff(`/api/gesprekken/telling`, { cache: "no-store" }));
}

/** Verwijder alle eigen gesprekken in een groep, met het geheugen van Lex erover. Een lopende beurt stopt. */
export async function verwijderGesprekkenGroep(groep: GesprekGroep): Promise<GesprekkenBulkUitkomst> {
  return json<GesprekkenBulkUitkomst>(await bff(`/api/gesprekken/groep/${groep}`, { method: "DELETE" }));
}

/** Zet alle recente gesprekken in het archief. */
export async function archiveerGesprekkenGroep(groep: "recent"): Promise<GesprekkenBulkUitkomst> {
  return json<GesprekkenBulkUitkomst>(await bff(`/api/gesprekken/groep/${groep}/archiveren`, { method: "POST" }));
}

/** De callbacks waarmee een beurt binnenkomt. Gedeeld door het starten van een run (`startRun`) en
 *  het aanhaken bij een lopende (`volgRun`) – één contract, twee ingangen. */
export type AgentHandlers = {
    onStatus?: (m: string) => void;
    onReason?: (t: string) => void;
    onToken?: (t: string) => void;
    onSources?: (bronnen: Bron[]) => void;
    /** De brongetrouwheidstoets op dit antwoord. Kwam altijd al binnen als `grounding`-event, maar
     *  werd nergens uitgelezen – dus een niet-onderbouwde verwijzing bleef onzichtbaar. */
    onGrounding?: (g: AgentGrounding) => void;
    /** Het afgelegde pad uit de trace (X3a, `lib/pad.ts`), vlak vóór de bronnen. */
    onPad?: (pad: import("./pad").Pad) => void;
    onDoel?: (doel: AgentDoel) => void;
    onElement?: (el: VoorstelElement) => void;
    /** De herkomst van deze beurt (model/agentversie); komt vóór de elementen. */
    onRun?: (run: AgentRun) => void;
  /** De vraag noemde een onderwerp, geen bepaling: dit zijn de gevonden bepalingen om uit te kiezen. */
  onKandidaten?: (k: AgentKandidaat[], keuze?: import("./types").AgentKeuze) => void;
  /** Een event van een reeks (`reeks`, `onderdeel`, of een event dat bij één onderdeel hoort).
   *  Ruw doorgegeven: `lib/reeks.ts` valideert en verwerkt het. Een fout bij één onderdeel
   *  beëindigt de stroom dus niet – de rest van de reeks loopt door. */
  onReeksEvent?: (event: Record<string, unknown>) => void;
  /** Lex hergebruikte (een deel van) de gedeelde laag in plaats van opnieuw te annoteren. */
  onHergebruik?: (h: AgentHergebruik) => void;
  /** De contextopbouw van de beurt (het `meting`-event, vlak vóór `done`): voor de contextmeter en `/context`. */
  onContextopbouw?: (c: import("./contextweergave").Contextopbouw) => void;
  /** Een vraag van Lex bij het samenstellen van een werkgebied (activiteit 1). */
  onVraagkaart?: (k: import("./vraagkaart").Vraagkaart) => void;
  /** Het overzicht van een onderwerp, deterministisch uit de graaf; komt vóór de duiding. */
  onOverzicht?: (o: import("./types").Overzicht) => void;
  /** Een lijst van een lijstcommando (`/regelingen`, `lib/lijst.ts`), zonder model uit de code. */
  onLijst?: (l: import("./lijst").Lijst) => void;
  /** De open punten die Lex in het gesprek voorlegt (fase 4a): de jurist kiest per punt (`lib/keuzekaart.ts`). */
  onKeuzekaart?: (k: import("./keuzekaart").Keuzekaart) => void;
  onAntwoord?: (a: import("./antwoord").Antwoord) => void;
  /** Het volgnummer van het laatst verwerkte event. Daarmee haakt een client na een onderbreking
   *  weer aan op precies het juiste punt in plaats van vanaf het begin. */
  onSeq?: (seq: number) => void;
  /** Levensteken: er kwam een event over deze verbinding binnen. Geen inhoud, alleen het feit dát
   *  de stroom loopt – daarop haalt de werkplek de "verbinding weg"-melding weg en zet ze de
   *  herstelteller terug. Zonder dit zou een geslaagd heraanhaken pas zichtbaar zijn aan het eind. */
  onLeeft?: () => void;
  /** Er zijn events weggevallen (de eventlog van de run is gecapt). Toon een gat in plaats van te
   *  doen alsof de tekst compleet is. */
  onGat?: (aantal: number) => void;
  /** De agent legde de beurt vast. `artefact`: wat hij opleverde (annotatie, begripsvoorstellen);
   *  `annotatie_doel` is de oudere vorm van een annotatie-artefact. */
  onOpgeslagen?: (uitkomst: {
    run_id: string; artefact?: import("./artefact").Artefact; annotatie_doel?: import("./annotatieNode").NodeDoel;
    bevestiging?: Bevestiging; vervolg?: import("./vraagLex").Vervolg;
  }) => void;
  /** De beurt slaagde, maar er is iets dat de jurist hoort te weten: nu alleen een taalanalyse die
   *  gedegradeerd draaide. Een bewaarfout is een `error`. */
  onWaarschuwing?: (bericht: string) => void;
  /** De vraag ging over een bron naast de wet die uit stond (ADR-013): de werkplek biedt *Zet aan* aan. */
  onBronUit?: (bronnen: import("./connectorsMenu").BronUit[]) => void;
  /** De bronstand van de beurt (ADR-013, graph-qa `agent/bronstand.py`): per connector of hij aanstaat, en zo niet,
   *  waarom. De werkplek legt hem over het menu *Bronnen en plugins*. */
  onBronstand?: (regels: import("./connectorsMenu").BronstandRegel[]) => void;
  /** Een regie (ADR-012) startte of sloot een deelgesprek: de sidebar haalt de lijst opnieuw, zodat het deelgesprek
   *  onder het regiegesprek verschijnt en zijn stand toont. */
  onRegieTaak?: (fase: "start" | "eind") => void;
  /** Een `regie`- of `regie_taak`-event, ruw: `lib/delegatie.ts` valideert en verwerkt het tot de voortgang van de
   *  subagents (ADR-016 §A5) of de regie (ADR-012). */
  onDelegatie?: (event: Record<string, unknown>) => void;
  /** De beurt is afgelopen. Een mislukte beurt gooit al bij het `error`-event, dus dit is klaar of gestopt. */
  onDone?: (uitkomst: BeurtUitkomst["status"]) => void;
};

// --- Runs: de beurt is van de server -----------------------------------------
//
// De run draait bij graph-qa en de browser kijkt mee. Wegklikken, van gesprek wisselen of herladen
// koppelt alleen de kijker los – stoppen doe je met `stopRun`.
//
// Hier stond ook `annoteerAgentStream`: één POST naar `/api/annotatie/agent` die de beurt aan de
// verbinding van dat ene tabblad hing. Die is weg, en niet alleen omdat de run-route hem overbodig
// maakte. Hij stuurde het `conversation_id` uit de browser ongewijzigd door naar graph-qa, waar het
// de thread_id van het agent-geheugen is – zónder te controleren of dat gesprek van deze gebruiker
// was. Met een gespreks-id van iemand anders (die staat gewoon in de URL van de werkplek) las je zo
// diens gesprekshistorie terug. `startRun` hieronder verifieert het eigenaarschap wél, bij de api.

/** Start een beurt. Geeft de run terug, of – als er al een run voor dit gesprek loopt – de
 *  bestaande, zodat de aanroeper daarop aanhaakt in plaats van een tweede te starten.
 *
 *  Die tweede zou niet alleen verwarrend zijn: `conversation_id` is ook de thread_id van het
 *  agent-geheugen, dus twee gelijktijdige beurten schrijven door elkaar heen. */
export async function startRun(
  prompt: string,
  conversationId?: string,
  extra?: {
    /** "werkgebied_annoteren": de nieuwe bepalingen van het werkgebied (fase B); "begrippen_verdiepen":
     *  Lex denkt mee over twijfelpunten en begrippen zonder definitie (fase C). Zonder `bevestigd`
     *  noemt Lex alleen wat er te doen is; met `bevestigd` (het aantal dat de analist zag) begint hij. */
    modus?: "auto" | "advies" | "werkgebied_annoteren" | "begrippen_verdiepen";
    bevestigd?: number;
    /** Bij "werkgebied_annoteren": alleen de bronnen onder de deelvragen, met `deelvraag_id` onder die ene. */
    bereik?: "deelvragen";
    deelvraag_id?: string;
    /** Bij "begrippen_verdiepen" met `bevestigd`: de inhoud van de bevestigde werkvoorraad (spoor M). */
    werkvoorraad_id?: string;
    context?: AgentContext;
    doel?: AgentDoelInvoer;
    /** "opnieuw" = de jurist vraagt expliciet om een nieuwe ronde op een al geannoteerd artikel.
     *  Die vult de gedeelde laag aan; wat beoordeeld is blijft staan. */
    hergebruik?: "auto" | "opnieuw";
    /** Meerdere onderdelen van één bepaling, gekozen op de keuzekaart: één run, elk onderdeel
     *  een eigen laag (graph-qa `agent/reeks.py`). Sluit `doel` uit. */
    doelen?: AgentDoelInvoer[];
    /** De werkplek staat in de context van een werkgebied: een vraag om begrippen gaat dan de
     *  begrippenroute in (graph-qa `agent/begrippen_beurt.py`). */
    werkgebied_id?: string;
    /** Een klik op een vraagkaartje bij het samenstellen van een werkgebied (activiteit 1). */
    intake_actie?: import("./vraagkaart").IntakeActie;
    /** Het object waarop de analist *Vraag Lex* koos (F3b): alleen soort en id's (`lib/vraagLex.ts`). */
    onderwerp?: Extract<import("./vraagLex").OnderwerpVerzoek, { onderwerp: unknown }>["onderwerp"];
    /** Een klik op een suggestie: een taak van een agent, zonder model gekozen (graph-qa `models.ACTIE_TAAK`). */
    actie?: import("./vraagLex").VraagLexActie;
    /** Het bevestigde plan van een regie (ADR-012); hoort bij `regie_bronnen`/`regie_annoteren`. */
    plan_id?: string;
    /** De bronconnectors die in dit gesprek aanstaan (ADR-013, *Bronnen en plugins*); weggelaten = graph-qa beslist. */
    bronnen?: string[];
    /** Waar die stand vandaan komt (`connectorsMenu.herkomstVan`): zo zegt Lex wie een uitgezette bron aanzet. */
    bronnen_herkomst?: "gesprek" | "werkgebied" | "standaard";
    /** De plugins die in dit gesprek aanstaan (plan contenttoets, C4); weggelaten = graph-qa beslist. */
    plugins?: string[];
  },
): Promise<RunStart> {
  const res = await bff("/api/annotatie/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: prompt, conversation_id: conversationId, ...runVelden(extra) }),
  });
  if (res.status === 409 || res.status === 429) throw await runStartFout(res);
  const start = geldig(parseRunStart, await json<unknown>(res), "runs");
  if (!start) throw { status: 502, detail: "De agent gaf een onbegrijpelijk antwoord." } as ApiError;
  return start;
}

type RunExtra = NonNullable<Parameters<typeof startRun>[2]>;

/** De velden van `extra` die meegaan, in deze volgorde. Kennen we de bepaling al (`doel`), dan hoeft niemand
 *  hem meer te zoeken: de agent slaat de ophaal-agent over en annoteert precies deze. */
const RUN_VELDEN = [
  "modus", "context", "doel", "hergebruik", "doelen", "werkgebied_id", "bevestigd", "bereik", "deelvraag_id",
  "werkvoorraad_id", "intake_actie", "onderwerp", "actie", "plan_id", "bronnen", "bronnen_herkomst", "plugins",
] as const satisfies readonly (keyof RunExtra)[];

/** Alleen de ingevulde velden; `bevestigd` telt ook als het 0 is. */
function runVelden(extra: RunExtra | undefined): Partial<RunExtra> {
  const uit: Record<string, unknown> = {};
  for (const veld of RUN_VELDEN) {
    const waarde = extra?.[veld];
    if (veld === "bevestigd" ? typeof waarde === "number" : waarde) uit[veld] = waarde;
  }
  return uit as Partial<RunExtra>;
}

/** De fout bij een 409 of 429 van de run-route. */
async function runStartFout(res: Response): Promise<ApiError> {
  const fout = await parseError(res);
  if (res.status === 409) {
    // Er loopt al een beurt op dit gesprek. Dat is geen storing, maar deze vraag is óók niet
    // aangenomen – en dat mag de aanroeper niet verwarren met "hij loopt". Gaf `startRun` hier de
    // bestaande run terug, dan verscheen het antwoord op de vórige vraag onder de nieuwe, en ging
    // de nieuwe vraag stilzwijgend verloren.
    const lopend = fout.data?.run_id;
    return { ...fout, loopendeRun: typeof lopend === "string" ? lopend : undefined } as RunLooptAlFout;
  }
  // Twee soorten 429 met een heel verschillende betekenis: het tokenbudget is op (wachten tot de
  // reset, de invoer gaat dicht), of de gewone verzoek-rate-limit van de agent (zo nog eens
  // proberen). Alleen de eerste krijgt een eigen afhandeling; de tweede blijft een gewone fout.
  if (fout.reden === "budget_op") return { ...fout, budgetOp: true } as RunBudgetOpFout;
  return fout;
}

/** Een 409 van `startRun`: er loopt al een beurt op dit gesprek. `loopendeRun` wijst hem aan, zodat
 *  de werkplek kan aanbieden om daarop aan te haken in plaats van de vraag te verliezen. */
export interface RunLooptAlFout extends ApiError {
  loopendeRun?: string;
}

/** Een 429 van `startRun` omdat het tokenbudget op is. De vraag is NIET aangenomen; de werkplek
 *  zet hem terug in het invoerveld en ververst de verbruiksstand, zodat de strook en de dichte
 *  invoerbalk meteen kloppen in plaats van pas bij het volgende minuut-interval. */
export interface RunBudgetOpFout extends ApiError {
  budgetOp?: true;
}

/** Een fout die de agent zélf over de stroom stuurde (`error`-event), en niet een verbinding die
 *  brak. Het verschil is niet uit de status af te lezen – beide zijn 502 – en het bepaalt wél of
 *  opnieuw aanhaken zin heeft. Zie `definitieveStroomfout` in `lib/lopendeRun.ts`. */
export interface AgentFout extends ApiError {
  agentFout?: true;
}

/** Hoe lang een stroom stil mag vallen voordat we hem als verbroken beschouwen.
 *
 *  sse-starlette stuurt elke ~15 seconden een `:`-heartbeat, dus drie gemiste hartslagen is een
 *  veilige ondergrens. Zonder deze bewaking blijft `reader.read()` eeuwig hangen op een halfopen
 *  socket – geen fout, geen einde, en een werkplek die tot in het oneindige "bezig" toont. */
const STROOM_STILTE_MS = 45_000;

/** Haak aan bij een run en volg hem vanaf `vanaf`. Loskoppelen (abort) laat de run doorlopen —
 *  dat is het hele verschil met de oude stream. */
export async function volgRun(
  runId: string,
  handlers: AgentHandlers,
  vanaf = 0,
  signal?: AbortSignal,
): Promise<void> {
  const res = await bff(`/api/annotatie/run/${pathSegment(runId)}/events?vanaf=${vanaf}`, {
    cache: "no-store",
    signal,
  });
  await verwerkSseStroom(res, handlers);
}

/** Vraag een run te stoppen. Een verzoek, geen feit: de agent-nodes zijn synchroon, dus een lopende
 *  LLM-call maakt zichzelf af en de run eindigt pas op de eerstvolgende grens. */
export async function stopRun(runId: string): Promise<void> {
  const res = await bff(`/api/annotatie/run/${pathSegment(runId)}/cancel`, { method: "POST" });
  if (!res.ok) throw await parseError(res);
}

/** Loopt er nog een beurt in dit gesprek? Dit vraagt de werkplek bij binnenkomst, zodat een beurt
 *  die tijdens het wegklikken doorliep weer in beeld komt. Faalt stil: geen run kunnen vinden mag de
 *  werkplek niet blokkeren – dan zie je gewoon de gehydrateerde geschiedenis. */
export async function haalActieveRun(gesprekId: string): Promise<RunStart | null | "onbekend"> {
  // Drie uitkomsten, en het verschil telt: `null` betekent "er loopt niets", `"onbekend"` betekent
  // "ik kon het niet vaststellen". Die twee op één hoop gooien leverde een melding op dat je beurt
  // was afgebroken zodra het netwerk één keer hikte – terwijl hij gewoon doorliep.
  try {
    const res = await bff(`/api/annotatie/run?gesprek=${encodeURIComponent(gesprekId)}`, {
      cache: "no-store",
    });
    if (!res.ok) return "onbekend";
    // Geen lopende run is een geldig antwoord (null); alleen een niet-lege body moet kloppen.
    const body = (await res.json()) as unknown;
    if (body === null) return null;
    return geldig(parseRunStart, body, "actieve run") ?? null;
  } catch {
    return "onbekend";
  }
}

/** De SSE-parser: frames uit de body halen en op de handlers afvuren.
 *
 *  Eén implementatie voor beide ingangen, zodat het eventcontract niet op twee plekken uit elkaar
 *  kan lopen. sse-starlette scheidt met \r\n; de CR wordt gestript zodat de framegrens klopt. */
async function verwerkSseStroom(res: Response, handlers: AgentHandlers): Promise<void> {
  if (!res.ok) throw await parseError(res);
  if (!res.body) throw { status: 0, detail: "Geen agentstroom." } as ApiError;

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  // De stiltebewaking. Bewust een verwérpende timer en géén `reader.cancel()`: cancellen levert
  // `done`, en dan zou een halve stroom als een keurig afgeronde beurt eindigen.
  let stilteTimer: ReturnType<typeof setTimeout> | undefined;
  const stilte = () =>
    new Promise<never>((_, mis) => {
      stilteTimer = setTimeout(
        () => mis(Object.assign(new Error("De verbinding viel stil."), { status: 0, detail: "De verbinding viel stil." }) as ApiError),
        STROOM_STILTE_MS,
      );
    });
  try {
    for (;;) {
      const { done, value } = await Promise.race([reader.read(), stilte()]);
      clearTimeout(stilteTimer);
      if (done) break;
      // sse-starlette scheidt met \r\n; strip de CR zodat indexOf("\n\n") de frame-grens vindt.
      buffer += decoder.decode(value, { stream: true }).replace(/\r/g, "");
      const { frames, rest } = splitsFrames(buffer);
      buffer = rest;
      for (const frame of frames) if (verwerkFrame(frame, handlers)) return;
    }
    // Zonder `done` is de verbinding weggevallen, hoe netjes de stroom ook sloot: de beurt zelf kan nog lopen.
    throw { status: 0, detail: "De verbinding viel weg." } as ApiError;
  } finally {
    clearTimeout(stilteTimer);
    reader.cancel().catch(() => {});
  }
}

/** Alleen de envelop van een SSE-event is hier bekend. De gestructureerde payloads blijven `unknown` tot
 *  een schema ze heeft goedgekeurd — anders zou één `as` ze als geldige inhoud de UI in laten lopen. */
type SseEvent = {
  type?: unknown;
  message?: string;
  content?: string;
  doel?: unknown;
  element?: unknown;
  run?: unknown;
  sources?: unknown;
  kandidaten?: unknown;
  keuze?: unknown;
  hergebruik?: unknown;
  overzicht?: unknown;
  lijst?: unknown;
  keuzekaart?: unknown;
  antwoord?: unknown;
  vraagkaart?: unknown;
  contextopbouw?: unknown;
  onderdeel?: unknown;
  bronnen?: unknown;
  fase?: unknown;
  seq?: number;
  weggevallen?: number;
  artefact?: unknown;
  bevestiging?: unknown;
  vervolg?: unknown;
  annotatie_doel?: import("./annotatieNode").NodeDoel;
  run_id?: string;
  uitkomst?: unknown;
};

/** De complete frames (tot en met de laatste `\n\n`) uit de buffer, en wat er nog na komt. */
function splitsFrames(buffer: string): { frames: string[]; rest: string } {
  const frames: string[] = [];
  let rest = buffer;
  let scheiding: number;
  while ((scheiding = rest.indexOf("\n\n")) !== -1) {
    frames.push(rest.slice(0, scheiding));
    rest = rest.slice(scheiding + 2);
  }
  return { frames, rest };
}

/** De `data:`-regels van één frame aan elkaar; een heartbeat (`:`) en andere velden tellen niet. */
function frameData(frame: string): string {
  let data = "";
  for (const regel of frame.split("\n")) {
    if (regel.startsWith(":")) continue; // heartbeat
    if (regel.startsWith("data:")) data += regel.slice(5).trim();
  }
  return data;
}

/** Hoort dit event bij een reeks (meerdere onderdelen in één run, graph-qa `agent/reeks.py`)? */
function isReeksEvent(ev: SseEvent): boolean {
  return ev.type === "reeks" || ev.type === "onderdeel" || (typeof ev.onderdeel === "string" && ev.onderdeel !== "");
}

/** Verwerk één frame. Geeft `true` als de beurt daarmee klaar is (`done`). */
function verwerkFrame(frame: string, handlers: AgentHandlers): boolean {
  const data = frameData(frame);
  if (!data) return false;
  const ev = veiligJson(data) as SseEvent | null;
  if (!ev) return false;
  // Er komt iets door: deze verbinding leeft. Vóór alle inhoudelijke afhandeling, zodat ook
  // een stroom die met een `error`-event begint het herstel eerst als geslaagd afmeldt.
  handlers.onLeeft?.();
  if (typeof ev.seq === "number") handlers.onSeq?.(ev.seq);
  // Zonder reeks-handler (een oudere aanroeper) valt het event door naar de gewone
  // afhandeling; een fout bij één onderdeel gooit dan zoals altijd.
  if (isReeksEvent(ev) && handlers.onReeksEvent) {
    handlers.onReeksEvent(ev as Record<string, unknown>);
    return false;
  }
  // Alleen `done` sluit een beurt; graph-qa stuurt hem altijd (`runstore.sluit_af`, en `volg` bij een afgebroken run).
  if (ev.type === "done") {
    handlers.onDone?.(parseUitkomst({ status: ev.uitkomst })?.status ?? "klaar");
    return true;
  }
  if (typeof ev.type === "string") SSE_EVENTS.get(ev.type)?.(ev, handlers);
  return false;
}

/** Een veld dat via een schema naar een handler gaat; een payload die het schema niet haalt komt er niet. */
function viaSchema<T>(
  waarde: unknown,
  parser: (waarde: unknown) => T | undefined,
  wat: string,
  handler: ((v: T) => void) | undefined,
): void {
  const v = geldig(parser, waarde, wat);
  if (v) handler?.(v);
}

const isBronUit = (b: unknown): b is import("./connectorsMenu").BronUit =>
  typeof b === "object" && b !== null && typeof (b as { naam?: unknown }).naam === "string" &&
  typeof (b as { label?: unknown }).label === "string" && typeof (b as { reden?: unknown }).reden === "string";

const isBronstandRegel = (b: unknown): b is import("./connectorsMenu").BronstandRegel =>
  typeof b === "object" && b !== null && typeof (b as { naam?: unknown }).naam === "string" &&
  typeof (b as { reden?: unknown }).reden === "string";

function opgeslagenUit(ev: SseEvent): Parameters<NonNullable<AgentHandlers["onOpgeslagen"]>>[0] {
  return { run_id: ev.run_id ?? "", annotatie_doel: ev.annotatie_doel,
    ...(parseArtefact(ev.artefact) ? { artefact: parseArtefact(ev.artefact) } : {}),
    ...(parseBevestiging(ev.bevestiging) ? { bevestiging: parseBevestiging(ev.bevestiging) } : {}),
    ...(parseVervolg(ev.vervolg) ? { vervolg: parseVervolg(ev.vervolg) } : {}) };
}

function regieEvent(ev: SseEvent, h: AgentHandlers): void {
  h.onDelegatie?.(ev as Record<string, unknown>);
  if (ev.type === "regie_taak") h.onRegieTaak?.(ev.fase === "eind" ? "eind" : "start");
}

/** Per eventtype de afhandeling (`done` en de reeks staan in `verwerkFrame`). Een `Map`, zodat een type als
 *  "constructor" niet bij het prototype uitkomt. */
const SSE_EVENTS = new Map<string, (ev: SseEvent, h: AgentHandlers) => void>([
  ["gat", (ev, h) => h.onGat?.(ev.weggevallen ?? 0)],
  ["status", (ev, h) => h.onStatus?.(ev.message ?? "")],
  ["reason", (ev, h) => h.onReason?.(ev.content ?? "")],
  ["token", (ev, h) => h.onToken?.(ev.content ?? "")],
  ["sources", (ev, h) => { if (ev.sources) viaSchema(ev.sources, parseBronnen, "sources", h.onSources); }],
  ["grounding", (ev, h) => {
    const grounding = parseGrounding(ev);
    if (grounding) h.onGrounding?.(grounding);
  }],
  ["pad", (ev, h) => {
    const pad = parsePad((ev as Record<string, unknown>).pad);
    if (pad) h.onPad?.(pad);
  }],
  ["doel", (ev, h) => { if (ev.doel) viaSchema(ev.doel, parseDoel, "doel", h.onDoel); }],
  ["element", (ev, h) => { if (ev.element) viaSchema(ev.element, parseElement, "element", h.onElement); }],
  ["run", (ev, h) => { if (ev.run) viaSchema(ev.run, parseRun, "run", h.onRun); }],
  ["kandidaten", (ev, h) => viaSchema(ev.kandidaten ?? [], parseKandidaten, "kandidaten",
    (kandidaten) => h.onKandidaten?.(kandidaten, parseKeuze(ev.keuze)))],
  ["overzicht", (ev, h) => { if (ev.overzicht) viaSchema(ev.overzicht, parseOverzicht, "overzicht", h.onOverzicht); }],
  ["lijst", (ev, h) => { if (ev.lijst) viaSchema(ev.lijst, parseLijst, "lijst", h.onLijst); }],
  ["keuzekaart", (ev, h) => { if (ev.keuzekaart) viaSchema(ev.keuzekaart, parseKeuzekaart, "keuzekaart", h.onKeuzekaart); }],
  ["antwoord", (ev, h) => viaSchema(ev.antwoord, parseAntwoord, "antwoord", h.onAntwoord)],
  ["vraagkaart", (ev, h) => viaSchema(ev.vraagkaart, parseVraagkaart, "vraagkaart", h.onVraagkaart)],
  ["hergebruik", (ev, h) => { if (ev.hergebruik) viaSchema(ev.hergebruik, parseHergebruik, "hergebruik", h.onHergebruik); }],
  ["meting", (ev, h) => {
    const opbouw = parseContextopbouw(ev.contextopbouw);
    if (opbouw) h.onContextopbouw?.(opbouw);
  }],
  ["opgeslagen", (ev, h) => h.onOpgeslagen?.(opgeslagenUit(ev))],
  ["waarschuwing", (ev, h) => h.onWaarschuwing?.(ev.message ?? "")],
  ["bron_uit", (ev, h) => { if (Array.isArray(ev.bronnen)) h.onBronUit?.(ev.bronnen.filter(isBronUit)); }],
  ["bronstand", (ev, h) => { if (Array.isArray(ev.bronnen)) h.onBronstand?.(ev.bronnen.filter(isBronstandRegel)); }],
  ["regie", regieEvent],
  ["regie_taak", regieEvent],
  // `agentFout` onderscheidt dit van een 502 die zegt "de BFF kon graph-qa niet bereiken":
  // die is tijdelijk en mag opnieuw, deze is een uitkomst van de beurt zelf.
  ["error", (ev) => {
    throw { status: 502, detail: ev.message ?? "Agent mislukt.", agentFout: true } as AgentFout;
  }],
]);

/** De vormen van het werkgebiedrapport (de enige export van de werkplek, 9 dec 2026). */
export type ExportFormaat = "pdf" | "json";

/** Bied een bestandsantwoord aan als download: Blob → `createObjectURL` → `<a download>`.
 *
 *  Het enige downloadpatroon in deze app – artikel- én bronnode-export lopen hierlangs, zodat de
 *  bestandsnaam overal van de server komt (`Content-Disposition`) en de link overal in het document
 *  hangt voor de klik (oudere Firefox- en Safari-versies negeren een klik op een losse `<a>`). */
export async function downloadAntwoord(res: Response, terugvalNaam: string): Promise<void> {
  downloadBlob(await res.blob(), bestandsnaamUit(res.headers.get("content-disposition")) ?? terugvalNaam);
}

/** Tekst die de browser zelf maakt (een artefact als Markdown) als bestand: hetzelfde downloadpatroon. */
export function downloadTekst(tekst: string, naam: string, type = "text/plain"): void {
  downloadBlob(new Blob([tekst], { type: `${type};charset=utf-8` }), naam);
}

/** Een bestand dat de browser zelf maakt (een tekening als PNG) als download: hetzelfde downloadpatroon. */
export function downloadBlob(blob: Blob, naam: string): void {
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = naam;
    document.body.appendChild(a);
    a.click();
    a.remove();
  } finally {
    // Niet meteen intrekken: Safari breekt de download dan af. Eén tick is genoeg.
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

/** De bestandsnaam uit `Content-Disposition`: `filename*=UTF-8''…` (RFC 5987) gaat vóór
 *  `filename="…"`, want alleen die vorm draagt tekens buiten ASCII goed over. */
export function bestandsnaamUit(header: string | null): string | undefined {
  const uitgebreid = header?.match(/filename\*=(?:UTF-8|utf-8)''([^;]+)/);
  if (uitgebreid) {
    try {
      return decodeURIComponent(uitgebreid[1].trim());
    } catch {
      /* val terug op de gewone vorm */
    }
  }
  const m = header?.match(/filename="([^"]+)"/) ?? header?.match(/filename=([^;]+)/);
  return m?.[1]?.trim();
}

// --- Gebruikersfeedback -------------------------------------------------------

export async function stuurFeedback(body: {
  categorie: string;
  tekst: string;
  pagina?: string;
}): Promise<{ id: number }> {
  const res = await bff("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return json<{ id: number }>(res);
}

// --- Admin: gebruikersfeedback -----------------------------------------------

export interface FeedbackItem {
  id: number;
  client_id: string;
  userid: string;
  categorie: string;
  tekst: string;
  pagina: string | null;
  created: string;
}

export interface FeedbackPaginaOut {
  items: FeedbackItem[];
  totaal: number;
}

export async function getFeedback(offset = 0, limit = 50): Promise<FeedbackPaginaOut> {
  const res = await bff(
    `/api/admin/feedback?offset=${offset}&limit=${limit}`,
    { cache: "no-store" },
  );
  return json<FeedbackPaginaOut>(res);
}

export async function getOngelezenFeedbackAantal(): Promise<number> {
  const res = await bff("/api/admin/feedback/ongelezen-aantal", { cache: "no-store" });
  const data = await json<{ aantal: number }>(res);
  return data.aantal;
}

export async function markeerFeedbackGezien(tot?: string): Promise<void> {
  const res = await bff("/api/admin/feedback/markeer-gezien", {
    method: "POST",
    headers: tot ? { "Content-Type": "application/json" } : {},
    body: tot ? JSON.stringify({ tot }) : undefined,
  });
  if (!res.ok) throw await parseError(res);
}

export async function verwijderFeedback(id: number): Promise<void> {
  const res = await bff(`/api/admin/feedback/${encodeURIComponent(id)}`, { method: "DELETE" });
  if (!res.ok) throw await parseError(res);
}

// --- Berichtensysteem (analist) ----------------------------------------------

export async function listBerichten(): Promise<BerichtOut[]> {
  const data = await json<BerichtenPaginaOut>(
    await bff("/api/berichten?ongelezen=true&per_pagina=100", { cache: "no-store" }),
  );
  return data.items;
}

export async function listBerichtenPagina(pagina: number): Promise<BerichtenPaginaOut> {
  return json<BerichtenPaginaOut>(
    await bff(`/api/berichten?pagina=${pagina}`, { cache: "no-store" }),
  );
}

export async function getOngelezenAantal(): Promise<OngelezenAantalOut> {
  return json<OngelezenAantalOut>(
    await bff("/api/berichten/ongelezen-aantal", { cache: "no-store" }),
  );
}

export async function markeerAllesGelezen(): Promise<void> {
  const res = await bff("/api/berichten/lees-alles", { method: "POST" });
  if (!res.ok) throw await parseError(res);
}

// --- Berichtensysteem (admin) ------------------------------------------------

export async function listAlleBerichten(pagina = 1, perPagina = 20): Promise<AdminBerichtenPaginaOut> {
  return json<AdminBerichtenPaginaOut>(
    await bff(`/api/admin/berichten?pagina=${pagina}&per_pagina=${perPagina}`, { cache: "no-store" }),
  );
}

export async function maakBericht(body: BerichtAanmakenIn): Promise<AdminBerichtOut> {
  return json<AdminBerichtOut>(
    await bff("/api/admin/berichten", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  );
}

export async function updateBericht(id: number, body: BerichtAanmakenIn): Promise<AdminBerichtOut> {
  return json<AdminBerichtOut>(
    await bff(`/api/admin/berichten/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  );
}

export async function zetPublicatie(id: number, gepubliceerd: boolean): Promise<AdminBerichtOut> {
  const body: BerichtPublicatieIn = { gepubliceerd };
  return json<AdminBerichtOut>(
    await bff(`/api/admin/berichten/${id}/publicatie`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  );
}

export async function verwijderBericht(id: number): Promise<void> {
  const res = await bff(`/api/admin/berichten/${id}`, { method: "DELETE" });
  if (!res.ok) throw await parseError(res);
}

// --- Werkgebieden (gedeeld; de BFF zet de sessie-gebruiker als actor) --------

const wg = (id: string, ...rest: string[]) =>
  `/api/werkgebieden/${[id, ...rest].map(pathSegment).join("/")}`;
const jsonInit = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export async function lijstWerkgebieden(opties: { mijn?: boolean; bronIri?: string } = {}): Promise<WerkgebiedSamenvatting[]> {
  const qs = new URLSearchParams();
  if (opties.mijn) qs.set("mijn", "true");
  // Alleen de werkgebieden met een selectie die deze bepaling omvat (de bronpagina, spoor G3).
  if (opties.bronIri) qs.set("bron_iri", opties.bronIri);
  const res = await bff(qs.size ? `/api/werkgebieden?${qs}` : "/api/werkgebieden", { cache: "no-store" });
  return (await json<{ werkgebieden: WerkgebiedSamenvatting[] }>(res)).werkgebieden;
}

export async function maakWerkgebied(invoer: WerkgebiedInvoer): Promise<Werkgebied> {
  return json<Werkgebied>(await bff("/api/werkgebieden", jsonInit("POST", invoer)));
}

export async function haalWerkgebied(id: string): Promise<Werkgebied> {
  return json<Werkgebied>(await bff(wg(id), { cache: "no-store" }));
}

export async function wijzigWerkgebied(id: string, wijziging: WerkgebiedWijziging): Promise<Werkgebied> {
  return json<Werkgebied>(await bff(wg(id), jsonInit("PATCH", wijziging)));
}

/** Echt wissen, net als een annotatie (`lib/verwijderen.ts`): het werkgebied met alles wat eraan hangt;
 *  de annotaties blijven. Daarna geeft het een 404 met de verwijderd-stand. */
export async function verwijderWerkgebied(id: string, verwachteRevisie: number): Promise<void> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  await json<unknown>(await bff(`${wg(id)}?${qs}`, { method: "DELETE" }));
}

/** Neemt een bepaling op. `nieuw` is false als dezelfde bron met dezelfde rol en hetzelfde bereik er
 *  al stond (de api antwoordt dan 200 in plaats van 201, zonder revisiesprong). */
export async function voegBronToe(
  id: string,
  invoer: BronselectieInvoer,
): Promise<{ selectie: Bronselectie; werkgebied: Werkgebied; nieuw: boolean }> {
  const res = await bff(wg(id, "bronnen"), jsonInit("POST", invoer));
  const body = await json<{ selectie: Bronselectie; werkgebied: Werkgebied }>(res);
  return { ...body, nieuw: res.status === 201 };
}

export async function wijzigBron(
  id: string,
  selectieId: string,
  wijziging: { verwachte_revisie: number; rol?: BronRol; reden?: string },
): Promise<Werkgebied> {
  return json<Werkgebied>(await bff(wg(id, "bronnen", selectieId), jsonInit("PATCH", wijziging)));
}

export async function verwijderBron(id: string, selectieId: string, verwachteRevisie: number): Promise<Werkgebied> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  return json<Werkgebied>(await bff(`${wg(id, "bronnen", selectieId)}?${qs}`, { method: "DELETE" }));
}

// --- Deelvragen (optioneel; open keuze 4) -------------------------------------------------------------
// Elke wijziging draagt de revisie in beeld en geeft het werkgebied terug, zoals de bronnen; gebruik ze
// dus via `muteer` in `WerkgebiedClient`.

/** De bewerkstand van de deelvragen: alles-of-niets, in één revisie. */
export async function slaDeelvragenOp(
  id: string,
  wijzigingen: {
    verwijderen: string[];
    wijzigen: { id: string; vraag: string; soort?: DeelvraagSoort; onderwerp?: string }[];
    nieuw: NieuweDeelvraag[];
  },
  verwachteRevisie: number,
): Promise<Werkgebied> {
  return json<Werkgebied>(await bff(wg(id, "deelvragen", "samen"),
    jsonInit("POST", { ...wijzigingen, verwachte_revisie: verwachteRevisie })));
}

/** Eén deelvraag, ook als ze vervangen is: met haar opvolgers en de voorstellen die haar vervangen. */
export async function haalDeelvraag(id: string, deelvraagId: string): Promise<DeelvraagDetail> {
  return json<DeelvraagDetail>(await bff(wg(id, "deelvragen", deelvraagId), { cache: "no-store" }));
}

export async function wijzigDeelvraag(
  id: string, deelvraagId: string,
  wijziging: {
    vraag?: string; volgorde?: number; status?: "actief" | "afgewezen"; reden?: string;
    /** G17. */
    soort?: DeelvraagSoort; onderwerp?: string;
    /** G10d: de stappen (`st-…`) waaraan de deelvraag hangt; de lijst vervangt. */
    stappen?: string[];
    /** G10d: waarom geen gebeurtenis; leeg haalt de uitzondering weg. */
    buiten_scenario?: string;
  },
  verwachteRevisie: number,
): Promise<Werkgebied> {
  return json<Werkgebied>(await bff(wg(id, "deelvragen", deelvraagId),
    jsonInit("PATCH", { ...wijziging, verwachte_revisie: verwachteRevisie })));
}

/** G17: de onderwerpen die er al zijn bij de deelvragen, als keuze. */
export async function haalDeelvraagOnderwerpen(id: string): Promise<DeelvraagOnderwerpen> {
  return json<DeelvraagOnderwerpen>(await bff(wg(id, "deelvragen", "onderwerpen"), { cache: "no-store" }));
}

/** De peildatum en de toestand van de regelingen in de bronnen; faalt stil (`null`). */
export async function haalToestanden(id: string): Promise<Toestanden | null> {
  try {
    const t = await json<Toestanden>(await bff(wg(id, "toestanden"), { cache: "no-store" }));
    // Een antwoord van een andere vorm (een oudere api) is geen peildatum: dan niets tonen.
    return t && typeof t.peildatum === "string" && Array.isArray(t.regelingen) ? t : null;
  } catch {
    return null;
  }
}

/** Eén versie van een artefact, met n van m en de buren. Een 404 (de versie of het object is verwijderd) gooit, zodat de
 *  kiezer het kan zeggen; een antwoord van een andere vorm is geen versie. */
export async function haalArtefactVersie(id: string): Promise<ArtefactVersie> {
  const v = await json<ArtefactVersie>(await bff(`/api/artefact-versies/${pathSegment(id)}`, { cache: "no-store" }));
  if (!v || typeof v.id !== "string" || typeof v.nr !== "number" || typeof v.totaal !== "number" || !v.inhoud)
    throw new Error("Deze versie kon niet worden gelezen.");
  return v;
}

/** De versies van één object, oud → nieuw (alleen id, nummer en tijd): om in één stap naar een versie of naar *Nu* te
 *  gaan. */
export async function haalArtefactVersies(sleutel: string): Promise<{ id: string; nr: number; gemaakt: string }[]> {
  const r = await json<{ versies?: { id: string; nr: number; gemaakt: string }[] }>(
    await bff(`/api/artefact-versies?${new URLSearchParams({ sleutel })}`, { cache: "no-store" }));
  return Array.isArray(r?.versies) ? r.versies : [];
}

/** Het thema dat Lex voorstelt, zonder model; faalt stil (`null`). */
export async function haalThemaVoorstel(id: string): Promise<ThemaVoorstel | null> {
  try {
    return await json<ThemaVoorstel>(await bff(wg(id, "thema-voorstel"), { cache: "no-store" }));
  } catch {
    return null;
  }
}

export async function haalWerkgebiedAudit(id: string, limit = 100): Promise<WerkgebiedAuditRegel[]> {
  const res = await bff(`${wg(id, "audit")}?limit=${limit}`, { cache: "no-store" });
  return (await json<{ audit: WerkgebiedAuditRegel[] }>(res)).audit;
}

/** Neemt één bepaling op in een werkgebied vanaf een plek waar dat werkgebied niet in beeld is (de
 *  annotatiepagina). Er is dus geen revisie in beeld: de actuele wordt opgehaald. Bij een 412 – iemand
 *  wijzigde het werkgebied tussen ophalen en opnemen – één keer opnieuw, want de bedoeling ("deze
 *  bepaling, met deze rol, erbij") hangt niet af van de rest van het werkgebied, en opnemen is
 *  idempotent. Een tweede 412 gaat als fout terug. */
export async function neemOpInWerkgebied(
  id: string,
  invoer: { bron_iri: string; rol: BronRol },
): Promise<{ werkgebied: Werkgebied; nieuw: boolean }> {
  for (let poging = 0; ; poging++) {
    const { revisie } = await haalWerkgebied(id);
    try {
      return await voegBronToe(id, { ...invoer, verwachte_revisie: revisie });
    } catch (e) {
      if (poging > 0 || !(isApiError(e) && e.status === 412)) throw e;
    }
  }
}

// --- Begrippen over werkgebieden heen (fase F4; alleen lezen) -----------------------------------

export async function zoekBegrippen(params: URLSearchParams): Promise<BegrippenOverzicht> {
  const qs = params.toString();
  const uit = await json<BegrippenOverzicht>(await bff(`/api/begrippen${qs ? `?${qs}` : ""}`, { cache: "no-store" }));
  if (!Array.isArray(uit?.resultaten)) throw new Error("Onverwacht antwoord van de begrippen.");
  return uit;
}

// --- Begrippen (per werkgebied; elke mutatie stuurt de revisie van het begrip in beeld mee) -----

export async function lijstBegrippen(id: string): Promise<BegrippenLijst> {
  return gedeeldeGet<BegrippenLijst>(wg(id, "begrippen"));
}

export async function maakBegrip(
  id: string,
  invoer: { inhoud: Partial<BegripInhoud> & { naam: string }; element_ids?: string[]; rol?: KoppelRol },
): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen"), jsonInit("POST", invoer)));
}

export async function haalBegrip(id: string, begripId: string): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId), { cache: "no-store" }));
}

/** De api vervangt de hele inhoud; een veld weglaten maakt het leeg. */
export async function wijzigBegrip(id: string, begripId: string, verwachteRevisie: number, inhoud: BegripInhoud): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId),
    jsonInit("PATCH", { verwachte_revisie: verwachteRevisie, inhoud })));
}

export async function verwijderBegrip(id: string, begripId: string, verwachteRevisie: number): Promise<void> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  await json<unknown>(await bff(`${wg(id, "begrippen", begripId)}?${qs}`, { method: "DELETE" }));
}

export async function koppelElementen(
  id: string,
  begripId: string,
  invoer: { verwachte_revisie: number; element_ids: string[]; rol?: KoppelRol; motivatie?: string },
): Promise<KoppelStand> {
  return json<KoppelStand>(await bff(wg(id, "begrippen", begripId, "koppelingen"), jsonInit("POST", invoer)));
}

export async function wijzigKoppeling(
  id: string,
  begripId: string,
  koppelingId: string,
  wijziging: { verwachte_revisie: number; rol?: KoppelRol; motivatie?: string; beoordeling?: KoppelBeoordeling },
): Promise<KoppelStand> {
  return json<KoppelStand>(await bff(wg(id, "begrippen", begripId, "koppelingen", koppelingId), jsonInit("PATCH", wijziging)));
}

/** Dezelfde beoordeling op meer passages, in één revisie: alles of niets. */
export async function beoordeelKoppelingen(id: string, begripId: string,
  invoer: { verwachte_revisie: number; koppeling_ids: string[]; beoordeling: KoppelBeoordeling }): Promise<KoppelStand> {
  return json<KoppelStand>(await bff(wg(id, "begrippen", begripId, "koppelingen", "beoordelen"), jsonInit("POST", invoer)));
}

/** Meer veranderde passages bevestigen, in één revisie: alles of niets. */
export async function bevestigKoppelingen(id: string, begripId: string,
  invoer: { verwachte_revisie: number; koppeling_ids: string[]; motivatie?: string }): Promise<KoppelStand> {
  return json<KoppelStand>(await bff(wg(id, "begrippen", begripId, "koppelingen", "bevestigen"), jsonInit("POST", invoer)));
}

export async function ontkoppel(id: string, begripId: string, koppelingId: string, verwachteRevisie: number): Promise<KoppelStand> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  return json<KoppelStand>(await bff(`${wg(id, "begrippen", begripId, "koppelingen", koppelingId)}?${qs}`, { method: "DELETE" }));
}

// --- Onderhoud van begrippen (fase F1) ---------------------------------------------------------

/** De begrippen met een geraakte dragende passage (annotatie of wettekst veranderd), per koppeling met
 *  toen, nu, de opvolgers en wat kan. Vraagt de bronboom, dus net zo traag als de inventaris. */
export async function haalHerbeoordelingen(id: string, begripId?: string): Promise<Herbeoordelingen | null> {
  const qs = begripId ? `?${new URLSearchParams({ begrip_id: begripId })}` : "";
  const h = await json<unknown>(await bff(`${wg(id, "herbeoordelingen")}${qs}`, { cache: "no-store" }));
  return isHerbeoordelingen(h) ? h : null;
}

/** De passage vervangen door haar opvolger; de oude koppeling blijft als historie. */
export async function herkoppel(id: string, begripId: string, koppelingId: string,
  body: { verwachte_revisie: number; element_id: string; motivatie?: string }): Promise<KoppelStand> {
  return json<KoppelStand>(await bff(wg(id, "begrippen", begripId, "koppelingen", koppelingId, "herkoppelen"),
    jsonInit("POST", body)));
}

/** De passage veranderde, maar het begrip klopt nog: een nieuwe bewijsstand naast de oude. */
export async function bevestigKoppeling(id: string, begripId: string, koppelingId: string,
  body: { verwachte_revisie: number; motivatie?: string }): Promise<KoppelStand> {
  return json<KoppelStand>(await bff(wg(id, "begrippen", begripId, "koppelingen", koppelingId, "bevestigen"),
    jsonInit("POST", body)));
}

export async function haalDekking(id: string): Promise<Dekking | null> {
  const d = await json<unknown>(await bff(wg(id, "dekking"), { cache: "no-store" }));
  return isDekking(d) ? d : null;
}

export async function zetBuitenBehandeling(id: string, body: { element_ids: string[]; reden: string }): Promise<{ element_ids: string[] }> {
  return json(await bff(wg(id, "dekking", "buiten-behandeling"), jsonInit("POST", body)));
}

export async function zetTerugInBehandeling(id: string, elementId: string): Promise<{ element_id: string }> {
  return json(await bff(wg(id, "dekking", "buiten-behandeling", elementId), { method: "DELETE" }));
}

// --- Begripsrelaties en opvolging (fase F2) ---------------------------------------------------

export async function haalRelaties(id: string, begripId?: string): Promise<RelatiesAntwoord | null> {
  const qs = begripId ? `?${new URLSearchParams({ begrip_id: begripId })}` : "";
  const r = await json<unknown>(await bff(`${wg(id, "relaties")}${qs}`, { cache: "no-store" }));
  return isRelatiesAntwoord(r) ? r : null;
}

/** Een relatie vastleggen: als akkoord op een voorstel van Lex, of zelf. */
export async function legRelatieVast(id: string, body: { voorstel_id: string } |
  { van_begrip: string; naar_begrip: string; type: Exclude<RelatieType, "opvolging">; toelichting?: string }): Promise<RelatiesAntwoord> {
  return json<RelatiesAntwoord>(await bff(wg(id, "relaties"), jsonInit("POST", body)));
}

export async function wijsRelatieAf(id: string, voorstelId: string, reden: string): Promise<RelatiesAntwoord> {
  return json<RelatiesAntwoord>(await bff(wg(id, "relaties", "voorstellen", voorstelId, "afwijzen"),
    jsonInit("POST", { reden })));
}

/** Een vastgelegde relatie afwijzen met een reden: ze blijft in de historie staan, in plaats van te verdwijnen. */
export async function wijsVastgelegdeRelatieAf(id: string, relatieId: string, reden: string): Promise<RelatiesAntwoord> {
  return json<RelatiesAntwoord>(await bff(wg(id, "relaties", relatieId, "afwijzen"), jsonInit("POST", { reden })));
}

export async function bevestigRelatie(id: string, relatieId: string): Promise<RelatiesAntwoord> {
  return json<RelatiesAntwoord>(await bff(wg(id, "relaties", relatieId, "bevestigen"), { method: "POST" }));
}

export async function verwijderRelatie(id: string, relatieId: string): Promise<RelatiesAntwoord> {
  return json<RelatiesAntwoord>(await bff(wg(id, "relaties", relatieId), { method: "DELETE" }));
}

/** Het begrip krijgt een opvolger met inhoud en passages; het zelf wordt vervangen. Geeft de opvolger. */
export async function geefNieuweBetekenis(id: string, begripId: string, body: { verwachte_revisie: number; reden: string; geldig_vanaf?: string }): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId, "nieuwe-betekenis"), jsonInit("POST", body)));
}

/** `begripId` blijft; `ander_begrip_id` wordt vervangen. */
export async function combineerBegrippen(id: string, begripId: string,
  body: { verwachte_revisie: number; ander_begrip_id: string; ander_revisie: number; reden: string;
    naam_als_alternatieve_term?: boolean }): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId, "combineren"), jsonInit("POST", body)));
}

export async function accordeerBegrip(id: string, begripId: string, verwachteRevisie: number, reden: string): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId, "accorderen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, reden })));
}

export async function heropenBegrip(id: string, begripId: string, verwachteRevisie: number): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId, "heropenen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie })));
}

/** Valideren (G6, K1/K2): een stempel op een geaccordeerd begrip; de api zet wie valideert, de toelichting is optioneel. */
export async function valideerBegrip(id: string, begripId: string, verwachteRevisie: number,
  toelichting: string): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId, "valideren"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, toelichting })));
}

export async function haalBegripRevisies(id: string, begripId: string): Promise<BegripRevisie[]> {
  const res = await bff(wg(id, "begrippen", begripId, "revisies"), { cache: "no-store" });
  return (await json<{ revisies: BegripRevisie[] }>(res)).revisies;
}

/** Het begrippenkader van het werkgebied als bestand; de naam komt van de server. */

/** Het hele werkgebied als PDF of als JSON-rapport, op de stand van nu; de naam komt van de server. Alleen wat een jurist
 *  beoordeelde (de api: `inhoud=beoordeeld`, WA TRM H1); de keuze voor de voorstellen van Lex is weg (9 dec 2026: één PDF). */
export async function exporteerWerkgebied(id: string, formaat: ExportFormaat = "pdf"): Promise<void> {
  const qs = new URLSearchParams({ formaat, inhoud: "beoordeeld" });
  const res = await bff(`${wg(id, "export")}?${qs}`, { cache: "no-store" });
  if (!res.ok) throw await parseError(res);
  await downloadAntwoord(res, `werkgebied.${formaat}`);
}

/** De begrippen voor de samenhangsgraaf (fase F3); `null` als het antwoord niet de verwachte vorm heeft. */
export async function haalBegripSamenhang(id: string): Promise<BegripSamenhang | null> {
  const s = await json<unknown>(await bff(wg(id, "begrippen", "samenhang"), { cache: "no-store" }));
  return isBegripSamenhang(s) ? s : null;
}

/** NL-SBB-conformiteit per begrip (fase F3, diagnostisch); `null` als het antwoord niet klopt. */
export async function haalConformiteit(id: string): Promise<Conformiteit | null> {
  const c = await json<unknown>(await bff(wg(id, "begrippen", "conformiteit"), { cache: "no-store" }));
  return isConformiteit(c) ? c : null;
}

// --- Generieke begrippen (ADR-006): boven de werkgebieden, op hun eigen route -------------------

const generiek = (...delen: string[]) => `/api/begrippen/${delen.map(pathSegment).join("/")}`;

export interface GeneriekAntwoord { begrip: Begrip; relaties: BegripRelatie[] }

export async function haalGeneriekBegrip(begripId: string): Promise<GeneriekAntwoord> {
  return json<GeneriekAntwoord>(await bff(generiek(begripId), { cache: "no-store" }));
}

export async function wijzigGeneriek(begripId: string, verwachteRevisie: number, inhoud: BegripInhoud): Promise<Begrip> {
  return json<Begrip>(await bff(generiek(begripId), jsonInit("PATCH", { verwachte_revisie: verwachteRevisie, inhoud })));
}

export async function accordeerGeneriek(begripId: string, verwachteRevisie: number, reden: string): Promise<Begrip> {
  return json<Begrip>(await bff(generiek(begripId, "accorderen"), jsonInit("POST", { verwachte_revisie: verwachteRevisie, reden })));
}

export async function heropenGeneriek(begripId: string, verwachteRevisie: number): Promise<Begrip> {
  return json<Begrip>(await bff(generiek(begripId, "heropenen"), jsonInit("POST", { verwachte_revisie: verwachteRevisie })));
}

export async function valideerGeneriek(begripId: string, verwachteRevisie: number, toelichting: string): Promise<Begrip> {
  return json<Begrip>(await bff(generiek(begripId, "valideren"), jsonInit("POST", { verwachte_revisie: verwachteRevisie, toelichting })));
}

export async function verwijderGeneriek(begripId: string, verwachteRevisie: number): Promise<void> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  await json<unknown>(await bff(`${generiek(begripId)}?${qs}`, { method: "DELETE" }));
}

export async function haalGeneriekRevisies(begripId: string): Promise<BegripRevisie[]> {
  const res = await bff(generiek(begripId, "revisies"), { cache: "no-store" });
  return (await json<{ revisies: BegripRevisie[] }>(res)).revisies;
}

export async function haalGeneriekConformiteit(): Promise<Conformiteit | null> {
  const c = await json<unknown>(await bff(generiek("conformiteit"), { cache: "no-store" }));
  return isConformiteit(c) ? c : null;
}

/** Een nieuwe betekenis van een generiek begrip ontstaat in een werkgebied dat het gebruikt (`werkgebied_id`): daar komen
 *  de passages van de opvolger vandaan, want een begrip rust altijd op een annotatie (api 422 `werkgebied_nodig`). */
export async function geefGeneriekNieuweBetekenis(begripId: string, body: { verwachte_revisie: number; reden: string; werkgebied_id: string; geldig_vanaf?: string }): Promise<Begrip> {
  return json<Begrip>(await bff(generiek(begripId, "nieuwe-betekenis"), jsonInit("POST", body)));
}

export async function maakGeneriek(id: string, begripId: string, verwachteRevisie: number): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId, "generiek-maken"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie })));
}

export async function gebruikGeneriek(id: string, begripId: string): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", "gebruik"), jsonInit("POST", { begrip_id: begripId })));
}

export async function stopGebruik(id: string, begripId: string): Promise<void> {
  await json<unknown>(await bff(wg(id, "begrippen", "gebruik", begripId), { method: "DELETE" }));
}

export async function bevestigGebruik(id: string, begripId: string): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", "gebruik", begripId, "bevestigen"), jsonInit("POST", {})));
}

export async function neemOpvolgerOver(id: string, begripId: string): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", "gebruik", begripId, "opvolger"), jsonInit("POST", {})));
}

export async function combineerMetGeneriek(id: string, begripId: string,
  body: { verwachte_revisie: number; generiek_id: string; reden: string }): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "begrippen", begripId, "combineren-generiek"), jsonInit("POST", body)));
}

// --- Voorstellen van Lex (spoor D, levering 3a) -----------------------------------------------

export async function haalLaatsteBegrippenRun(id: string): Promise<BegrippenRun | null> {
  return (await json<{ run: BegrippenRun | null }>(await bff(wg(id, "begrippen-runs", "laatste"), { cache: "no-store" }))).run;
}

/** Hoeveel groepen van Lex nog op een besluit wachten (*Te doen*), zonder de groepen zelf: voor het overzicht. */
export async function haalGroepenTelling(id: string): Promise<GroepenTelling> {
  return json<GroepenTelling>(await bff(wg(id, "groepen", "telling"), { cache: "no-store" }));
}

export interface GroepenTelling { open: number; geparkeerd: number }

export async function haalGroepen(id: string): Promise<GroepenAntwoord> {
  return json<GroepenAntwoord>(await bff(wg(id, "groepen"), { cache: "no-store" }));
}

/** Akkoord op een voorstel (fase D): het begrip met beoordeelde koppelingen, geaccordeerd als de poort
 *  het toelaat – anders een concept, en `poort` noemt wat er openstaat. */
export async function akkoordGroep(id: string, invoer: AkkoordInvoer): Promise<AkkoordAntwoord> {
  return json<AkkoordAntwoord>(await bff(wg(id, "groepen", "akkoord"), jsonInit("POST", invoer)));
}

/** Passages van een groep aan een bestaand begrip. `akkoord` vanuit de review: de koppelingen zijn dan
 *  meteen beoordeeld, en een geaccordeerd begrip blijft geaccordeerd als de poort het toelaat. */
export async function koppelGroep(
  id: string, groepId: string, begripId: string, elementIds?: string[], akkoord = false,
): Promise<Begrip> {
  return json<Begrip>(await bff(wg(id, "groepen", groepId, "koppelen"),
    jsonInit("POST", { begrip_id: begripId, ...(elementIds ? { element_ids: elementIds } : {}), ...(akkoord ? { akkoord } : {}) })));
}

/** Met `passages: "buiten_behandeling"` (alleen bij afwijzen) krijgen de passages geen begrip: ze gaan met dezelfde
 *  reden buiten behandeling, zodat de dekking ze niet als te verwerken blijft tellen. */
export async function besluitGroep(
  id: string,
  groepId: string,
  besluit: "afwijzen" | "parkeren" | "heropenen",
  reden = "",
  passages: "laten" | "buiten_behandeling" = "laten",
): Promise<GroepenAntwoord> {
  const body = besluit === "afwijzen" ? { reden, passages } : { reden };
  return json<GroepenAntwoord>(await bff(wg(id, "groepen", groepId, besluit), jsonInit("POST", body)));
}

export async function beantwoordVraag(id: string, runId: string, kandidaatId: string, antwoord: "samen" | "apart"): Promise<BegrippenRun> {
  return json<BegrippenRun>(await bff(wg(id, "begrippen-runs", runId, "vragen", kandidaatId), jsonInit("POST", { antwoord })));
}

// --- Lex naast de kaart (spoor D, fase E) ---------------------------------------------------------

/** De voorstellen van Lex bij een begrip. Met `id` leeg: een generiek begrip op zijn eigen route (ADR-006), met de
 *  voorstellen uit elk werkgebied dat het gebruikt; daar beslis je ze ook. */
function voorstellenPad(id: string, begripId: string, ...rest: string[]): string {
  return id ? wg(id, "begrippen", begripId, "voorstellen", ...rest) : generiek(begripId, "voorstellen", ...rest);
}

export async function haalKaartVoorstellen(id: string, begripId: string): Promise<KaartVoorstellenAntwoord> {
  return json<KaartVoorstellenAntwoord>(await bff(voorstellenPad(id, begripId), { cache: "no-store" }));
}

/** Een voorstel in het begrip. Met `aanpassing` is het van de analist; een veranderde definitie geeft
 *  409 `voorstel_verouderd` met toen, nu en voorstel – er wordt nooit stil overschreven. */
export async function neemKaartVoorstelOver(
  id: string, begripId: string, voorstelId: string, revisie: number,
  extra: { aanpassing?: string; oordeel?: VoorbeeldOordeel; nu_gezien?: string } = {},
): Promise<Begrip> {
  return json<Begrip>(await bff(voorstellenPad(id, begripId, voorstelId, "overnemen"),
    jsonInit("POST", { verwachte_revisie: revisie, ...extra })));
}

export async function wijsKaartVoorstelAf(id: string, begripId: string, voorstelId: string, reden = ""): Promise<KaartVoorstellenAntwoord> {
  return json<KaartVoorstellenAntwoord>(await bff(voorstellenPad(id, begripId, voorstelId, "afwijzen"),
    jsonInit("POST", { reden })));
}

// --- Bronnen vinden met Lex (spoor D, fase A) ---------------------------------------------------

export async function haalLaatsteBronnenRun(id: string): Promise<BronnenRun | null> {
  return (await json<{ run: BronnenRun | null }>(await bff(wg(id, "bronnen-runs", "laatste"), { cache: "no-store" }))).run;
}

/** Wat Lex in dit werkgebied nog moet annoteren, en de stand per bronselectie en per bepaling. Vraagt de
 *  bronboom uit de graaf, dus traag en soms onvolledig (`volledig`). */
export async function haalWerkvoorraad(id: string): Promise<import("./werkgebiedPaden").Werkvoorraad> {
  return json(await bff(`/api/werkgebieden/${pathSegment(id)}/annotatie-werkvoorraad`, { cache: "no-store" }));
}

// De bronselectie per deelvraag (spoor J): het overzicht dat paneel en pagina delen, en een besluit over één
// kandidaat bij één deelvraag. De stappen (openen, afronden) zet Lex in het gesprek; de pagina beslist alleen.
export async function haalBronselectie(id: string): Promise<BronselectieOverzicht> {
  const o = parseBronselectie(await json<unknown>(await bff(wg(id, "bronselectie"), { cache: "no-store" })));
  if (!o) throw { status: 502, message: "De bronselectie kwam in een onverwachte vorm terug." };
  return o;
}

export type BronselectieBesluit =
  | { besluit: "opnemen"; verwachte_revisie: number; rol?: "analyseren" | "context"; reden?: string; bron_iri?: string }
  | { besluit: "loskoppelen"; verwachte_revisie: number }
  | { besluit: "heropenen"; overal?: boolean }
  | { besluit: "uitsluiten"; reden: string; overal?: boolean };

export async function besluitBronselectie(id: string, deelvraagId: string, kandidaatId: string,
  besluit: BronselectieBesluit): Promise<BronselectieOverzicht> {
  const o = parseBronselectie(await json<unknown>(await bff(wg(id, "bronselectie", deelvraagId, "kandidaten", kandidaatId),
    jsonInit("POST", besluit))));
  if (!o) throw { status: 502, message: "De bronselectie kwam in een onverwachte vorm terug." };
  return o;
}

export async function haalKandidaten(id: string): Promise<KandidatenAntwoord> {
  return json<KandidatenAntwoord>(await bff(wg(id, "kandidaten"), { cache: "no-store" }));
}



// --- Afleidingsregels (activiteit 3b, ADR-021 contract v2) ------------------------------------------
// De jurist maakt een regel (uitvoer en soort), bewerkt hem per blok, koppelt en beoordeelt zijn passages en
// accordeert; Lex stelt alleen voor (PR 6).

export async function lijstRegels(id: string): Promise<Regel[]> {
  const { regels } = await json<{ regels?: Regel[] }>(await bff(wg(id, "regels"), { cache: "no-store" }));
  if (!Array.isArray(regels)) throw new Error("De afleidingsregels hebben een onbekende vorm.");
  return regels;
}

export async function haalRegelKeten(id: string): Promise<RegelKeten> {
  return json<RegelKeten>(await bff(wg(id, "regels", "hierarchie"), { cache: "no-store" }));
}

export async function haalRegel(id: string, regelId: string): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId), { cache: "no-store" }));
}

export async function haalRegelRevisies(id: string, regelId: string): Promise<RegelRevisie[]> {
  const res = await bff(wg(id, "regels", regelId, "revisies"), { cache: "no-store" });
  return (await json<{ revisies: RegelRevisie[] }>(res)).revisies;
}

/** Een regel maken (ADR-021 §7): de api maakt (of hergebruikt) het regelbegrip "bepalen ‹uitvoer›" en een regel met
 *  één leeg geval in de zin van de soort; de gekozen markeringen worden zijn passages. */
/** Een regel maken (bijlage A): de uitvoer en de markeringen waarop hij rust; zonder soort stelt de api er een voor. */
export async function maakRegel(id: string, invoer: {
  uitvoer_begrip_id: string; soort?: RegelSoort; element_ids: string[]; naam?: string;
}): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels"), jsonInit("POST", invoer)));
}

/** Een regel wijzigen per blok: alleen de meegestuurde delen van de inhoud veranderen; `naam` hernoemt het regelbegrip. */
export async function wijzigRegel(id: string, regelId: string, verwachteRevisie: number,
  wijziging: { naam?: string; inhoud?: RegelInhoudDeel; akkoord?: boolean }): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId),
    jsonInit("PATCH", { verwachte_revisie: verwachteRevisie, inhoud: {}, ...wijziging })));
}

/** Een nieuwe versie (bijlage A): de api maakt in één transactie een opvolger met dezelfde inhoud en passages en zet
 *  deze regel op `vervangen`; terug komt de opvolger. */
export async function nieuweRegelVersie(id: string, regelId: string, verwachteRevisie: number, reden?: string): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId, "nieuwe-versie"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, ...(reden ? { reden } : {}) })));
}

/** Markeringen als passages koppelen (zoals `…/koppelingen` bij een begrip). */
export async function koppelRegelPassages(id: string, regelId: string, verwachteRevisie: number,
  elementIds: string[]): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId, "passages"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, element_ids: elementIds })));
}

/** Passages in één keer beoordelen. */
export async function beoordeelRegelPassages(id: string, regelId: string, verwachteRevisie: number,
  koppelingIds: string[], beoordeling: PassageBeoordeling): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId, "passages", "beoordelen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, koppeling_ids: koppelingIds, beoordeling })));
}

/** Een passage ontkoppelen; de laatste geeft een 409 (een regel rust op minstens één passage). */
export async function ontkoppelRegelPassage(id: string, regelId: string, koppelingId: string,
  verwachteRevisie: number): Promise<Regel> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  return json<Regel>(await bff(`${wg(id, "regels", regelId, "passages", koppelingId)}?${qs}`, { method: "DELETE" }));
}

export async function accordeerRegel(id: string, regelId: string, verwachteRevisie: number, reden = ""): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId, "accorderen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, reden })));
}

export async function heropenRegel(id: string, regelId: string, verwachteRevisie: number): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId, "heropenen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie })));
}

/** Afwijzen; met `opvolgerId` is de regel vervangen door die regel (status `vervangen`, e2e-run 20 nov 2026). */
export async function wijsRegelAf(id: string, regelId: string, verwachteRevisie: number, reden: string,
  opvolgerId = ""): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId, "afwijzen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, reden, ...(opvolgerId ? { opvolger_id: opvolgerId } : {}) })));
}

/** Het oordeel over voorbeeld `nr` (vanaf 1): juridisch juist, ja, nee of open, met een toelichting als voetnoot. Maken
 *  en beoordelen zijn twee handelingen: de wijziging van een regel zet geen oordeel. */
export async function beoordeelVoorbeeld(id: string, regelId: string, nr: number, verwachteRevisie: number,
  oordeel: RegelOordeel, toelichting?: string): Promise<Regel> {
  return json<Regel>(await bff(wg(id, "regels", regelId, "voorbeelden", String(nr), "oordeel"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, oordeel, ...(toelichting !== undefined ? { toelichting } : {}) })));
}

export async function verwijderRegel(id: string, regelId: string, verwachteRevisie: number): Promise<void> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  await json<unknown>(await bff(`${wg(id, "regels", regelId)}?${qs}`, { method: "DELETE" }));
}

// Lex werkt een regel uit (ADR-021 bijlage B): voorstellen per blok onder de regelpagina. Lex maakt ze in een kaartrun
// (graph-qa, via *Bespreek met Lex*); de jurist neemt over, past aan (uitleg, toelichting) of wijst af.

/** De voorstellen van Lex bij een regel (standaard de open) en per actie de laatste run. */
export async function haalRegelKaartVoorstellen(id: string, regelId: string): Promise<RegelKaartVoorstellenAntwoord> {
  const uit = await json<RegelKaartVoorstellenAntwoord>(await bff(wg(id, "regels", regelId, "kaart-voorstellen"), { cache: "no-store" }));
  if (!Array.isArray(uit?.voorstellen)) throw new Error("Onverwacht antwoord van de voorstellen van Lex.");
  return uit;
}

/** Een voorstel in de regel: een nieuwe revisie, langs het gewone schrijfpad. `aanpassing` alleen bij uitleg en
 *  toelichting; met `nu_gezien` vervangt de jurist bewust wat er nu staat (anders 409 `voorstel_verouderd` met toen, nu
 *  en voorstel). Terug komt de regel, of `null` als het antwoord geen regel is (dan laadt de aanroeper hem). */
export async function neemRegelKaartVoorstelOver(id: string, regelId: string, voorstelId: string, verwachteRevisie: number,
  extra: { aanpassing?: string; nu_gezien?: string } = {}): Promise<Regel | null> {
  const uit = await json<unknown>(await bff(wg(id, "regels", regelId, "kaart-voorstellen", voorstelId, "overnemen"),
    jsonInit("POST", {
      verwachte_revisie: verwachteRevisie,
      ...(extra.aanpassing !== undefined ? { aanpassing: extra.aanpassing } : {}),
      ...(extra.nu_gezien !== undefined ? { nu_gezien: true } : {}),
    })));
  return uit && typeof uit === "object" && "inhoud" in uit && "revisie" in uit ? (uit as Regel) : null;
}

/** Een voorstel afwijzen, met een optionele reden. */
export async function wijsRegelKaartVoorstelAf(id: string, regelId: string, voorstelId: string, reden = ""): Promise<void> {
  await json<unknown>(await bff(wg(id, "regels", regelId, "kaart-voorstellen", voorstelId, "afwijzen"), jsonInit("POST", { reden })));
}

// De voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6). Lex legt ze neer; de jurist maakt de regel of zegt
// *Niet nu*.

/** De open voorstellen van Lex voor een afleidingsregel. */
export async function haalRegelVoorstellen(id: string): Promise<RegelVoorstel[]> {
  const uit = await json<{ voorstellen: RegelVoorstel[] }>(await bff(wg(id, "regels", "voorstellen"), { cache: "no-store" }));
  if (!Array.isArray(uit?.voorstellen)) throw new Error("Onverwacht antwoord van de regelvoorstellen.");
  return uit.voorstellen;
}

/** *Regel maken* met het voorstel: de api maakt de regel en vult het concept als inhoud. */
export async function maakRegelUitVoorstel(id: string, voorstelId: string): Promise<RegelVoorstelOvername> {
  return json<RegelVoorstelOvername>(await bff(wg(id, "regels", "voorstellen", voorstelId, "overnemen"),
    jsonInit("POST", {})));
}

/** *Begrip maken* op een kaartje: de api maakt het begrip van de uitvoer op de passage van de bepaling (of koppelt een
 * bestaand begrip met die naam), en het kaartje rust er daarna op. */
export async function maakUitvoerbegripVoorVoorstel(id: string, voorstelId: string, naam: string,
  soort?: WaardeSoort | null): Promise<RegelVoorstelUitvoerbegrip> {
  return json<RegelVoorstelUitvoerbegrip>(await bff(wg(id, "regels", "voorstellen", voorstelId, "uitvoerbegrip"),
    jsonInit("POST", { naam, ...(soort ? { soort } : {}) })));
}

/** *Niet nu*: het kaartje gaat weg tot Lex iets anders voorstelt. */
export async function legRegelVoorstelWeg(id: string, voorstelId: string): Promise<RegelVoorstel> {
  return json<RegelVoorstel>(await bff(wg(id, "regels", "voorstellen", voorstelId, "afwijzen"), jsonInit("POST", {})));
}

/** De afleidingsregels over werkgebieden heen (de zijbalk, `GET /v1/regels`). */
export async function zoekRegels(params: URLSearchParams): Promise<RegelsOverzicht> {
  const qs = params.toString();
  const uit = await json<RegelsOverzicht>(await bff(`/api/regels${qs ? `?${qs}` : ""}`, { cache: "no-store" }));
  if (!Array.isArray(uit?.resultaten)) throw new Error("Onverwacht antwoord van de afleidingsregels.");
  return uit;
}

// --- Juridische scenario's (G10b, plan methode-gaten fase 2b) ------------------------------------
// Het pad van één burger of bedrijf door de juridische gebeurtenissen. Maken gaat via het gesprek; de werkplek leest,
// bewerkt en besluit, met de revisie in beeld (412 bij een tussentijdse wijziging).

export async function lijstScenarios(id: string): Promise<Scenario[]> {
  const { scenarios } = await json<{ scenarios?: Scenario[] }>(await bff(wg(id, "scenarios"), { cache: "no-store" }));
  if (!Array.isArray(scenarios)) throw new Error("De juridische scenario's hebben een onbekende vorm.");
  return scenarios;
}

export async function haalScenario(id: string, scenarioId: string): Promise<Scenario> {
  return json<Scenario>(await bff(wg(id, "scenarios", scenarioId), { cache: "no-store" }));
}

export async function haalScenarioRevisies(id: string, scenarioId: string): Promise<ScenarioRevisie[]> {
  return (await json<{ revisies: ScenarioRevisie[] }>(await bff(wg(id, "scenarios", scenarioId, "revisies"),
    { cache: "no-store" }))).revisies;
}

/** De inhoud vervangen; wat de api bij het lezen afleidt, gaat er eerst af (`teBewaren`). */
export async function wijzigScenario(id: string, scenarioId: string, verwachteRevisie: number, inhoud: ScenarioInhoud): Promise<Scenario> {
  return json<Scenario>(await bff(wg(id, "scenarios", scenarioId),
    jsonInit("PATCH", { verwachte_revisie: verwachteRevisie, inhoud: teBewaren(inhoud) })));
}

export async function accordeerScenario(id: string, scenarioId: string, verwachteRevisie: number, reden = ""): Promise<Scenario> {
  return json<Scenario>(await bff(wg(id, "scenarios", scenarioId, "accorderen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, reden })));
}

export async function heropenScenario(id: string, scenarioId: string, verwachteRevisie: number): Promise<Scenario> {
  return json<Scenario>(await bff(wg(id, "scenarios", scenarioId, "heropenen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie })));
}

/** De controle van 1e (G10d): welke deelvraag geen gebeurtenis heeft en welke gebeurtenis geen deelvraag. Faalt stil
 *  (`null`): zonder controle toont de werkplek geen signalen, nooit "alles in orde". */
export async function haalScenarioControle(id: string): Promise<ScenarioControle | null> {
  try {
    const c = await json<ScenarioControle>(await bff(wg(id, "scenarios", "controle"), { cache: "no-store" }));
    return c && Array.isArray(c.deelvragen_zonder_stap) && Array.isArray(c.stappen_zonder_deelvraag) ? c : null;
  } catch {
    return null;
  }
}

/** De deelvragen van één stap (G10d): de lijst vervangt. Geen revisie van het scenario; alleen actieve deelvragen. */
export async function koppelStapDeelvragen(id: string, scenarioId: string, stapId: string, deelvragen: string[]):
  Promise<{ stap_id: string; nr: string; scenario_id: string; deelvragen: { id: string; vraag: string }[] }> {
  return json(await bff(wg(id, "scenarios", scenarioId, "stappen", stapId, "deelvragen"), jsonInit("POST", { deelvragen })));
}

// --- Aanvullen (3c) en naspelen (4a), G10e --------------------------------------------------------------------------

/** *Hoort er niet in*: een signaal besluiten, met een reden. Geen revisie van het scenario, wel de audit. */
export async function besluitScenarioSignaal(id: string, scenarioId: string, sleutel: string, reden: string): Promise<ScenarioSignalen> {
  return json<ScenarioSignalen>(await bff(wg(id, "scenarios", scenarioId, "signalen", "besluiten"), jsonInit("POST", { sleutel, reden })));
}

/** Een besluit over een signaal terugnemen: het signaal staat weer open. */
export async function neemSignaalbesluitTerug(id: string, scenarioId: string, sleutel: string): Promise<ScenarioSignalen> {
  const qs = new URLSearchParams({ sleutel });
  return json<ScenarioSignalen>(await bff(`${wg(id, "scenarios", scenarioId, "signalen", "besluiten")}?${qs}`, { method: "DELETE" }));
}

/** De modus *naspelen*: per stap de begrippen en regels, met hun status. */
export async function haalNaspeelContext(id: string, scenarioId: string): Promise<NaspeelContext> {
  return json<NaspeelContext>(await bff(wg(id, "scenarios", scenarioId, "naspelen"), { cache: "no-store" }));
}

/** Het stapvoorstel uit de relaties (G10e, fase 5b): per stap toen, voorstel en wat *Overnemen* oplevert, met de gaten. */
export async function haalScenarioVoorstel(id: string, scenarioId: string): Promise<ScenarioVoorstel> {
  const uit = await json<ScenarioVoorstel>(await bff(wg(id, "scenarios", scenarioId, "voorstel"), { cache: "no-store" }));
  if (!Array.isArray(uit.stappen)) throw new Error("Het voorstel heeft een onbekende vorm.");
  return uit;
}

export async function haalNaspeling(id: string, scenarioId: string, naspelingId: string): Promise<Naspeling> {
  return json<Naspeling>(await bff(wg(id, "scenarios", scenarioId, "naspelingen", naspelingId), { cache: "no-store" }));
}

/** Naspelen beginnen op de revisie van nu; loopt er al een op dezelfde inhoud, dan die. */
export async function beginNaspeling(id: string, scenarioId: string): Promise<Naspeling> {
  return json<Naspeling>(await bff(wg(id, "scenarios", scenarioId, "naspelingen"), jsonInit("POST", {})));
}

/** Het oordeel over één stap. `onduidelijk` vraagt een reden; `klopt_niet` maakt een open punt aan de stap. */
export async function oordeelOverStap(id: string, scenarioId: string, naspelingId: string, stapId: string, oordeel: Oordeel,
  reden = ""): Promise<Naspeling> {
  return json<Naspeling>(await bff(wg(id, "scenarios", scenarioId, "naspelingen", naspelingId, "oordelen"),
    jsonInit("POST", { stap_id: stapId, oordeel, reden })));
}

export async function verwijderScenario(id: string, scenarioId: string, verwachteRevisie: number): Promise<void> {
  const qs = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie) });
  await json<unknown>(await bff(`${wg(id, "scenarios", scenarioId)}?${qs}`, { method: "DELETE" }));
}

// --- Open punten (L-X-1, lessenbundel 4) -----------------------------------------------------------
// Lex legt een punt voor; de jurist besluit via één route, met de revisie in beeld.

/** De open punten van het werkgebied; met `aan` alleen die op een regel (ook op een geval ervan) of ander object. Met
 *  `labels` draagt elke aanhaking haar naam (de lijst van het werkgebied, G1). */
export async function lijstOpenPunten(id: string, aan?: { soort: "regel" | "begrip" | "markering" | "deelvraag"; id: string } | null,
  opties: { labels?: boolean } = {}): Promise<OpenPunt[]> {
  const q = new URLSearchParams(aan ? { aan: aan.soort, aan_id: aan.id } : {});
  if (opties.labels) q.set("labels", "true");
  const qs = q.size ? `?${q}` : "";
  const uit = await json<{ open_punten?: OpenPunt[] }>(await bff(`${wg(id, "open-punten")}${qs}`, { cache: "no-store" }));
  if (!Array.isArray(uit.open_punten)) throw new Error("De open punten hebben een onbekende vorm.");
  return uit.open_punten;
}

/** Het besluit van de jurist over één open punt: de gekozen lezing (of hoe het verder gaat), de motivering en de methode;
 *  bij ontbrekend beleid ook of het beleid er is (`uitkomst`). */
export async function besluitOpenPunt(id: string, puntId: string, verwachteRevisie: number, besluit: BesluitInvoer): Promise<OpenPunt> {
  const { uitkomst, ...rest } = besluit;
  return json<OpenPunt>(await bff(wg(id, "open-punten", puntId, "besluit"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, ...rest, ...(uitkomst ? { uitkomst } : {}) })));
}

/** De inhoud van een open punt wijzigen (de jurist): hier om een toets af te vinken met haar uitkomst (G12, *Neem de vondst
 *  over als uitkomst*). De onderbouwing houdt de api vast; een PATCH kan haar niet wissen. */
export async function wijzigOpenPunt(id: string, puntId: string, verwachteRevisie: number, inhoud: unknown): Promise<OpenPunt> {
  return json<OpenPunt>(await bff(wg(id, "open-punten", puntId), jsonInit("PATCH", { verwachte_revisie: verwachteRevisie, inhoud })));
}


/** Het traceerbaarheidsoverzicht (G4): elk resultaat van het werkgebied tot zijn bron, per soort of per scenario. */
export async function herleiding(id: string, ingang: HerleidingIngang = "soort"): Promise<Herleiding> {
  return parseHerleiding(await json<unknown>(await bff(`${wg(id, "herleiding")}?${new URLSearchParams({ ingang })}`,
    { cache: "no-store" })));
}

/** De werkgebiedtoets (G5): per aspect van de kwaliteitsrubriek een oordeel met de items. Alleen lezen. */
export async function werkgebiedToets(id: string): Promise<WerkgebiedToets> {
  return parseWerkgebiedToets(await json<unknown>(await bff(wg(id, "toets"), { cache: "no-store" })));
}


/** Een open punt vastleggen (de jurist, op de regelkaart). */
export async function maakOpenPunt(id: string, inhoud: unknown): Promise<OpenPunt> {
  return json<OpenPunt>(await bff(wg(id, "open-punten"), jsonInit("POST", { inhoud })));
}

/** Een open punt echt verwijderen (de jurist), ook als het nog open staat. Een reden is optioneel en komt in de audit. */
export async function verwijderOpenPunt(id: string, puntId: string, verwachteRevisie: number, reden = ""): Promise<void> {
  const q = new URLSearchParams({ verwachte_revisie: String(verwachteRevisie), ...(reden.trim() ? { reden: reden.trim() } : {}) });
  await json<unknown>(await bff(`${wg(id, "open-punten", puntId)}?${q}`, { method: "DELETE" }));
}

/** Waar een open punt aan hangt, en verder niets: na een vervanging naar de opvolger. */
export async function omhangOpenPunt(id: string, puntId: string, verwachteRevisie: number, hangtAan: Aanhaking[]): Promise<OpenPunt> {
  return json<OpenPunt>(await bff(wg(id, "open-punten", puntId, "omhangen"),
    jsonInit("POST", { verwachte_revisie: verwachteRevisie, hangt_aan: hangtAan.map(({ soort, id: i, geval }) =>
      (soort === "geval" ? { soort, id: i, geval } : { soort, id: i })) })));
}

// --- Eigen documenten (ADR-019, fase 3) ------------------------------------------------------------
// Privé per gebruiker (K1). Zonder de proefvlag `documenten` antwoordt de api 404 (en `stand` met `{aan: false}`): dan is
// er geen paperclip en geen tab.

/** Staan eigen documenten aan, en met welke limieten. Nooit een fout: wat niet te lezen is, is "uit". */
export async function haalDocumentStand(): Promise<DocumentStand> {
  try {
    const res = await bff("/api/documenten/stand", { cache: "no-store" });
    return res.ok ? parseDocumentStand(await res.json()) : DOCUMENTEN_UIT;
  } catch {
    return DOCUMENTEN_UIT;
  }
}

/** De documenten die in een werkgebied gedeeld zijn (5e): iedere gebruiker leest ze. Met `metVerwijderd` ook de
 *  grafstenen. */
export async function lijstWerkgebiedDocumenten(werkgebiedId: string, metVerwijderd = false): Promise<EigenDocument[]> {
  const qs = new URLSearchParams({ werkgebied_id: werkgebiedId, ...(metVerwijderd ? { met_verwijderd: "true" } : {}) });
  return parseDocumenten(await json<unknown>(await bff(`/api/documenten?${qs}`, { cache: "no-store" })));
}

/** Een eigen document in een werkgebied delen: daarna leest iedere gebruiker van Lex het (5e, F5). */
export async function deelDocument(id: string, werkgebiedId: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/documenten/${pathSegment(id)}/werkgebied`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ werkgebied_id: werkgebiedId }),
  })));
}

/** Een gedeeld document weer privé; de gesprekken van anderen verliezen het. */
export async function maakDocumentPrive(id: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/documenten/${pathSegment(id)}/werkgebied`, { method: "DELETE" })));
}

/** *Mijn documenten*, of met `gesprekId` de bijlagen van één gesprek. */
export async function lijstDocumenten(gesprekId?: string): Promise<EigenDocument[]> {
  const qs = gesprekId ? `?${new URLSearchParams({ gesprek_id: gesprekId })}` : "";
  return parseDocumenten(await json<unknown>(await bff(`/api/documenten${qs}`, { cache: "no-store" })));
}

function eenDocument(x: unknown): EigenDocument {
  const d = parseDocument(x);
  if (!d) throw new Error("Onverwacht antwoord over het document.");
  return d;
}

/** Het bestand als kale body (geen multipart): de BFF geeft het stromend door, de api beslist (413, 415, 409). Een dubbel
 *  geeft het bestaande document met `bestond`. Met `werkgebiedId` deelt de api het meteen in dat werkgebied (5e). */
export async function uploadDocument(bestand: File, werkgebiedId?: string): Promise<EigenDocument> {
  const qs = new URLSearchParams({ bestandsnaam: bestand.name || "document.pdf",
    ...(werkgebiedId ? { werkgebied_id: werkgebiedId } : {}) });
  return eenDocument(await json<unknown>(await bff(`/api/documenten?${qs}`, {
    method: "POST", headers: { "Content-Type": uploadType(bestand) }, body: bestand,
  })));
}

export async function haalDocument(id: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/documenten/${pathSegment(id)}`, { cache: "no-store" })));
}

/** De canonieke tekst van pagina `van` tot en met `tot` (hoogstens 50); 409 zolang het document niet klaar is. Een
 *  afbreekteken uit een PDF wordt een streepje (`leesbaar`), met dezelfde offsets. */
export async function haalDocumentPaginas(id: string, van: number, tot = van): Promise<DocumentPagina[]> {
  const qs = new URLSearchParams({ van: String(van), tot: String(tot) });
  const uit = await json<{ paginas?: unknown }>(await bff(`/api/documenten/${pathSegment(id)}/paginas?${qs}`, { cache: "no-store" }));
  if (!Array.isArray(uit.paginas)) throw new Error("Onverwacht antwoord over de pagina's.");
  return uit.paginas.flatMap((p) => (p && typeof p.nummer === "number" && typeof p.tekst === "string"
    ? [{ nummer: p.nummer, tekst: leesbaar(p.tekst), afbeeldingen: Array.isArray(p.beelden) ? p.beelden.length : null,
      alleen_beeld: p.alleen_beeld === true, ...(typeof p.soort === "string" ? { soort: p.soort } : {}) }] : []));
}

/** Eén pagina met haar tekst; `afbeeldingen` is null als het aantal onbekend is. */
export interface DocumentPagina {
  nummer: number;
  tekst: string;
  afbeeldingen: number | null;
  alleen_beeld: boolean;
  /** Bij een blok (4c): `kop`, `alinea`, `lijst`, `tabel` of `code`. */
  soort?: string;
}

export async function koppelDocument(id: string, gesprekId: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/documenten/${pathSegment(id)}/gesprekken/${pathSegment(gesprekId)}`,
    { method: "PUT" })));
}

export async function ontkoppelDocument(id: string, gesprekId: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/documenten/${pathSegment(id)}/gesprekken/${pathSegment(gesprekId)}`,
    { method: "DELETE" })));
}

/** Echt verwijderen (D8): de inhoud gaat weg, een grafsteen blijft. Niet ongedaan te maken. */
export async function verwijderDocument(id: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/documenten/${pathSegment(id)}`, { method: "DELETE" })));
}

// Beheer (K9: alleen metadata). Verwijderen en instellen vraagt een beheerder met 2FA (de BFF en de api toetsen het).

export async function lijstBeheerDocumenten(eigenaar?: string): Promise<DocumentBeheer> {
  const qs = eigenaar ? `?${new URLSearchParams({ eigenaar })}` : "";
  return parseDocumentBeheer(await json<unknown>(await bff(`/api/admin/documenten${qs}`, { cache: "no-store" })));
}

export async function haalDocumentAudit(filter: { eigenaar?: string; actie?: string } = {}): Promise<DocumentAuditRegel[]> {
  const p = new URLSearchParams();
  if (filter.eigenaar) p.set("eigenaar", filter.eigenaar);
  if (filter.actie) p.set("actie", filter.actie);
  const qs = p.size ? `?${p}` : "";
  return parseDocumentAudit(await json<unknown>(await bff(`/api/admin/documenten/audit${qs}`, { cache: "no-store" })));
}

/** Eén document verwijderen als beheerder; de reden is optioneel (een lege gaat niet mee). */
export async function beheerVerwijderDocument(id: string, reden = ""): Promise<void> {
  const q = reden.trim() ? `?${new URLSearchParams({ reden: reden.trim() })}` : "";
  await json<unknown>(await bff(`/api/admin/documenten/${pathSegment(id)}${q}`, { method: "DELETE" }));
}

/** Alles van één gebruiker (bij vertrek); geeft de ids die weggingen. */
export async function beheerVerwijderDocumentenVan(eigenaar: string, reden = ""): Promise<string[]> {
  const q = new URLSearchParams({ eigenaar, ...(reden.trim() ? { reden: reden.trim() } : {}) });
  const uit = await json<{ verwijderd?: unknown }>(await bff(`/api/admin/documenten?${q}`,
    { method: "DELETE" }));
  return Array.isArray(uit.verwijderd) ? uit.verwijderd.filter((x): x is string => typeof x === "string") : [];
}

export async function haalDocumentInstellingen(): Promise<DocumentInstellingen> {
  const uit = parseDocumentInstellingen(await json<unknown>(await bff("/api/admin/documenten/instellingen", { cache: "no-store" })));
  if (!uit) throw new Error("Onverwacht antwoord over de instellingen.");
  return uit;
}

export async function zetDocumentInstellingen(wijziging: Partial<DocumentBeleid>): Promise<DocumentBeleid> {
  const uit = await json<{ beleid?: unknown }>(await bff("/api/admin/documenten/instellingen", jsonInit("PUT", wijziging)));
  const beleid = parseDocumentInstellingen({ beleid: uit.beleid })?.beleid;
  if (!beleid) throw new Error("Onverwacht antwoord over de instellingen.");
  return beleid;
}

// --- De kennisbank (ADR-019 plan fase 5, 5f) -----------------------------------------------------------------------
// De beheerder uploadt, iedereen leest (spoor E D6). Een stuk is een document met scope `platform`: lezen, het origineel
// en de pagina's gaan langs dezelfde routes als een eigen document.

/** De geldende stukken van de kennisbank, voor iedereen. */
export async function lijstKennisbank(): Promise<EigenDocument[]> {
  return parseDocumenten(await json<unknown>(await bff("/api/kennisbank", { cache: "no-store" })));
}

/** Alle stukken van de kennisbank, ook ingetrokken versies (beheer). */
export async function lijstBeheerKennisbank(): Promise<EigenDocument[]> {
  return parseDocumenten(await json<unknown>(await bff("/api/admin/kennisbank", { cache: "no-store" })));
}

/** Wat een upload naar de kennisbank meedraagt (spoor E D8): versie, datum en soort zijn verplicht. */
export interface KennisUpload {
  versie: string;
  datum: string;
  soort: KennisSoort;
  titel?: string;
  /** Het begin van de gelding (ADR-020 R3); leeg = onbekend. */
  geldigVanaf?: string;
  geldigTot?: string;
  /** De versie die dit stuk vervangt: die wordt ingetrokken zodra deze klaar is. */
  vervangt?: string;
  /** Wie in de organisatie het stuk bijhoudt (P7). */
  eigenaar?: string;
}

export async function uploadKennisstuk(bestand: File, gegevens: KennisUpload): Promise<EigenDocument> {
  const qs = new URLSearchParams({ bestandsnaam: bestand.name || "document.pdf", versie: gegevens.versie, datum: gegevens.datum,
    soort: gegevens.soort, ...(gegevens.titel ? { titel: gegevens.titel } : {}),
    ...(gegevens.geldigVanaf ? { geldig_vanaf: gegevens.geldigVanaf } : {}),
    ...(gegevens.geldigTot ? { geldig_tot: gegevens.geldigTot } : {}), ...(gegevens.vervangt ? { vervangt: gegevens.vervangt } : {}),
    ...(gegevens.eigenaar ? { eigenaar: gegevens.eigenaar } : {}) });
  return eenDocument(await json<unknown>(await bff(`/api/admin/kennisbank?${qs}`, {
    method: "POST", headers: { "Content-Type": uploadType(bestand) }, body: bestand,
  })));
}

/** Titel, versie, datum, geldigheid of soort wijzigen; `wis_geldig_tot` maakt de geldigheid leeg. */
export interface KennisWijziging {
  titel?: string;
  versie?: string;
  datum?: string;
  geldig_vanaf?: string;
  wis_geldig_vanaf?: boolean;
  geldig_tot?: string;
  wis_geldig_tot?: boolean;
  soort?: KennisSoort;
  eigenaar?: string;
  herbeoordelen_op?: string;
}

export async function wijzigKennisstuk(id: string, wijziging: KennisWijziging): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/admin/kennisbank/${pathSegment(id)}`, jsonInit("PATCH", wijziging))));
}

/** Opnieuw bekeken (P7): het stuk blijft, de volgende herbeoordeling is over een jaar. */
export async function herbeoordeelKennisstuk(id: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/admin/kennisbank/${pathSegment(id)}/herbeoordeeld`, { method: "POST" })));
}

/** Een geldend stuk intrekken (E-D8): de inhoud blijft, Lex zoekt er niet meer in. */
export async function trekKennisstukIn(id: string, reden: string): Promise<EigenDocument> {
  return eenDocument(await json<unknown>(await bff(`/api/admin/kennisbank/${pathSegment(id)}/intrekken`,
    jsonInit("POST", { reden }))));
}

// --- Kennisvoorstellen (plan contenttoets-bronnen) -----------------------------------------------------------------

/** Mijn voorstellen; met een gesprek en run die van één toets (het paneel van de contenttoets). */
export async function lijstMijnKennisvoorstellen(toets?: { gesprekId: string; runId: string }): Promise<Kennisvoorstel[]> {
  const qs = toets ? `?${new URLSearchParams({ gesprek_id: toets.gesprekId, run_id: toets.runId })}` : "";
  return parseKennisvoorstellen(await json<unknown>(await bff(`/api/kennisvoorstellen${qs}`, { cache: "no-store" })));
}

/** Behouden op beleid: het voorstel van de bron en het toetsbesluit in één keer (de api zet beide). */
export async function dienKennisvoorstelIn(invoer: KennisIndienen): Promise<Kennisvoorstel> {
  const [v] = parseKennisvoorstellen([await json<unknown>(await bff("/api/kennisvoorstellen", jsonInit("POST", invoer)))]);
  return v;
}

/** Aanvullen waar de beheerder om vroeg; daarna is het voorstel weer ingediend. */
export async function vulKennisvoorstelAan(id: string, aanvulling: KennisAanvulling): Promise<Kennisvoorstel> {
  const [v] = parseKennisvoorstellen([await json<unknown>(await bff(`/api/kennisvoorstellen/${pathSegment(id)}`,
    jsonInit("PATCH", aanvulling)))]);
  return v;
}

/** Een eigen voorstel terugtrekken; het toetsbesluit "behouden" wordt gewist. */
export async function trekKennisvoorstelTerug(id: string): Promise<Kennisvoorstel> {
  const [v] = parseKennisvoorstellen([await json<unknown>(await bff(`/api/kennisvoorstellen/${pathSegment(id)}/terugtrekken`,
    { method: "POST" }))]);
  return v;
}

/** Alle voorstellen voor de beheerder, de open eerst. */
export async function lijstBeheerKennisvoorstellen(): Promise<Kennisvoorstel[]> {
  return parseKennisvoorstellen(await json<unknown>(await bff("/api/admin/kennisvoorstellen", { cache: "no-store" })));
}

/** Na de vrijgave: de tekst van het document van een voorstel, per pagina (beheer, met 2FA en in de audit). */
export async function haalVoorstelPaginas(id: string, van: number, tot = van): Promise<DocumentPagina[]> {
  const qs = new URLSearchParams({ van: String(van), tot: String(tot) });
  const uit = await json<{ paginas?: unknown }>(await bff(`/api/admin/kennisvoorstellen/${pathSegment(id)}/paginas?${qs}`,
    { cache: "no-store" }));
  if (!Array.isArray(uit.paginas)) throw new Error("Onverwacht antwoord over de pagina's.");
  return uit.paginas.flatMap((p) => (p && typeof p.nummer === "number" && typeof p.tekst === "string"
    ? [{ nummer: p.nummer, tekst: leesbaar(p.tekst), afbeeldingen: null, alleen_beeld: false }] : []));
}

/** Het besluit van de beheerder (vier ogen: de api weigert wie het indiende). */
export async function beslisKennisvoorstel(id: string, besluit: BeheerBesluit): Promise<Kennisvoorstel> {
  const [v] = parseKennisvoorstellen([await json<unknown>(await bff(`/api/admin/kennisvoorstellen/${pathSegment(id)}/besluit`,
    jsonInit("POST", besluit)))]);
  return v;
}
