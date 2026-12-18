// Domeintypes – handmatig afgeleid van het API-contract (api/app/*.py).
// Dit bestand is de bron-van-waarheid voor de frontend; zie README (gen:types) voor
// een optioneel hulpmiddel om ze tegen /openapi.json te controleren.

import type { Verwachting } from "./jasBegripverwachting";
import type { RegelTekst } from "./regelZin";

// --- Admin: LLM-modelprofielen ----------------------------------------------

export interface LlmProfileIn {
  provider?: string;
  model?: string;
  api_base?: string;
  api_version?: string | null;
  output_strategy?: string;
  temperature?: number;
  /** Write-only: leeg laten = bestaande key ongewijzigd. */
  api_key?: string;
  is_default?: boolean;
}

export interface LlmProfileOut {
  name: string;
  provider: string;
  model: string;
  api_base: string;
  api_version: string | null;
  output_strategy: string;
  temperature: number;
  is_default: boolean;
  api_key_set: boolean;
  updated_by: string;
  updated: string;
}

export interface TestResult {
  ok: boolean;
  model: string;
  tokens_in: number;
  tokens_out: number;
  detail: string;
}

// --- Auth: accounts + rollen ------------------------------------------------

export type Role = "beheerder" | "analist";

export interface UserOut {
  userid: string;
  email: string;
  role: Role;
  totp_enabled: boolean;
  active: boolean;
  created: string;
  updated: string;
}

/** Antwoord bij aanmaken/resetten: het tijdelijke wachtwoord wordt eenmalig getoond. */
export interface UserCreated extends UserOut {
  temp_password: string;
}

export interface TempPassword {
  userid: string;
  temp_password: string;
}

// --- Tokenbudget ---------------------------------------------------------------

/** Waar een gebruiker staat in het huidige venster. Komt van de api; niets hiervan wordt in de
 *  browser berekend – anders kan de meter iets anders zeggen dan de blokkade doet. */
export interface Verbruiksstand {
  userid: string;
  gebruikt: number;
  budget: number;
  /** Gekapt op 100; `gebruikt` is dat niet. */
  percentage: number;
  resterend: number;
  /** ISO-8601: wanneer de teller weer op nul staat. */
  reset_op: string;
  waarschuwing: boolean;
  geblokkeerd: boolean;
  /** False = de begrenzing staat uit; er wordt wel gemeten. */
  actief: boolean;
  /** Het budget volgt uit de rol. */
  rol: string;
  /** ISO-8601: de laatste reset door een beheerder in dit venster. Niet `reset_op`, het einde van het venster. */
  gereset_op: string | null;
}

/** Het tokenbudget van één rol (beheer). */
export interface RolBudget {
  rol: string;
  tokens: number;
  updated_by: string;
  updated: string | null;
}

/** Het systeembrede beleid (beheer). Hoeveel tokens iemand heeft staat bij `rollen`. */
/** Een bronconnector (ADR-013) zoals de api hem in het register toont. */
export interface Connector {
  naam: string;
  label: string;
  brontype: string;
  beschrijving: string;
  aan: boolean;
  door: string;
  bijgewerkt: string;
}

export interface ConnectorAuditRegel {
  actie: string;
  door: string;
  details: Record<string, unknown>;
  tijdstip: string;
}

export interface BudgetBeleid {
  periode_dagen: number;
  /** Groter dan 0: vensters van zoveel kalendermaanden; `periode_dagen` telt dan niet. */
  periode_maanden: number;
  anker: string;
  actief: boolean;
  updated_by: string;
  updated: string;
  /** Afgeleid: begin en einde van het huidige venster. */
  venster_start: string;
  reset_op: string;
  /** De tijdzone waarin de vensters lopen ("Europe/Amsterdam"). */
  tijdzone: string;
  rollen: RolBudget[];
}

/** Wat een beleid zou doen als het nu werd opgeslagen (`POST /api/admin/budget/proef`). */
export interface BudgetProef {
  anker: string;
  venster_start: string;
  reset_op: string;
  /** Wie in dat venster al op of boven zijn budget zit. */
  boven_budget: string[];
}

/** Eén regel in het beheeroverzicht. */
export interface VerbruikRegel {
  userid: string;
  gebruikt: number;
  budget: number;
  percentage: number;
  rol: string;
  geblokkeerd: boolean;
  /** De laatste reset door een beheerder in dit venster. */
  gereset_op: string | null;
  gereset_door: string;
}

// --- Zelfregistratie: aanvragen (admin) ---------------------------------------

/** Een aanvraag voor toegang. Dit is nog géén account: pas bij goedkeuring ontstaat er een
 *  gebruiker, met de userid die de beheerder bevestigt of corrigeert. */
export interface RegistratieOut {
  id: number;
  voornaam: string;
  achternaam: string;
  email: string;
  userid_voorstel: string;
  // "afgewezen" bestaat niet: afwijzen verwijdert de aanvraag.
  status: "aangevraagd" | "goedgekeurd";
  reden: string | null;
  userid: string | null;
  besloten_door: string | null;
  besloten_op: string | null;
  created: string;
  updated: string;
}

/** Uitkomst per aanvraag bij bulk-goedkeuring: best-effort, dus een botsende userid blokkeert de
 *  rest niet. */
export interface RegistratieBulkRegel {
  id: number;
  ok: boolean;
  userid: string;
  fout: string;
}

// --- Genereerbare API-tokens (admin) ------------------------------------------

export interface ApiTokenOut {
  id: string;
  label: string;
  token_prefix: string;
  scope: string;
  active: boolean;
  created_by: string;
  created: string;
  last_used: string | null;
  /** Bij een accounttoken: het account waarvoor het inlogt, en tot wanneer. */
  userid: string | null;
  verloopt: string | null;
}

/** Antwoord bij genereren: het volledige token wordt eenmalig getoond en nergens bewaard. */
export interface ApiTokenCreated extends ApiTokenOut {
  token: string;
}

/** Eigen account (self-service); spiegelt /v1/auth/me. */
export interface MeAccount {
  userid: string;
  email: string;
  role: Role;
  totp_enabled: boolean;
  /** Beheerder zonder 2FA: het beheer blijft dicht tot er een app gekoppeld is. */
  tfa_nodig: boolean;
  herstelcodes_over: number;
  /** De hoogste rondleidingsversie die zich aan deze gebruiker heeft aangeboden (0 = nog nooit). */
  rondleiding_aangeboden: number;
  /** Staat de knop *Laat me de werkplek zien* op het startscherm? */
  rondleiding_knop: boolean;
}

export interface TotpBegin {
  otpauth_uri: string;
}

/** Uitkomst van de login-pre-check (/api/login-verify). code: "" | "ok" | "invalid" | "totp_required" | "rate". */
export interface LoginVerifyResult {
  ok: boolean;
  code: string;
  userid: string;
  email: string;
  role: Role | "";
}

// --- API-fout doorgegeven door de BFF ---------------------------------------

export interface ApiError {
  status: number;
  /** De leesbare reden. Bij een gestructureerde fout is dit het `melding`-veld eruit; alleen als
   *  dat ontbreekt valt hij terug op de ruwe JSON. */
  detail: string;
  /** `detail.reden` bij een gestructureerde fout: "budget_op", "run_loopt_al", … */
  reden?: string;
  /** Het volledige `detail`-object, zodat de aanroeper er losse velden uit kan lezen zonder de
   *  string opnieuw te parsen. */
  data?: Record<string, unknown>;
}

// --- Annotatie-domein: het weergavemodel van het artefact (zie lib/annotatieNodeAdapter.ts) ---

export type Lifecycle =
  | "voorgesteld" | "human_approved" | "edited" | "rejected" | "published" | "reused" | "vervangen";
export type BeslissingType = "markering" | "approve" | "edit" | "reject" | "comment" | "heropen" | "grens";
export type ReviewReason =
  | "verkeerde_klasse" | "bron_gemist" | "tekst" | "interpretatie" | "onvoldoende_context" | "anders";
export type Aandacht = "groen" | "geel" | "rood";
export type DocumentStatus = "in_review" | "geaccordeerd" | "gepromoveerd";

export interface Alternatief {
  klasse: string;
  motivatie: string;
}

/** Het herkomstspoor van één element, zoals de annotatieketen het meegeeft (graph-qa
 *  `jas_pipeline/keten.py:_spoor`). Alles optioneel: een handmatige markering heeft geen spoor, en
 *  de api bewaart het zoals het binnenkwam. De codes vertaalt `lib/verklaringen.ts`. */
export interface ElementTrace {
  pijplijn?: string;
  jas_versie?: string;
  kandidaat?: {
    id?: string;
    label?: string;
    mogelijke_klassen?: string[];
    /** Beoordeeld zonder zinsontleding: alleen de lexicale detectoren spraken mee. */
    gedegradeerd?: boolean;
    bewijs?: { detector: string; code: string; regel?: string; relatie?: string; detail?: string }[];
    spanopties?: { soort: string; start: number; eind: number }[];
  };
  /** `door`: regel | model | specificiteit. `reden` is bij `specificiteit` het regel-id. */
  beslissing?: { status?: string; klasse?: string; optie?: string; door?: string; reden?: string } | null;
  oorspronkelijke_beslissing?: ElementTrace["beslissing"];
  /** De exacte regel die het model over deze kandidaat zag; leeg als er geen model aan te pas kwam. */
  vraag?: string;
  twijfel?: { reden: string; huidig?: string; alternatieven?: string[]; detail?: string; categorie?: string }[];
  resolutie?: { reden?: string; actie?: string; regel: string; van?: string; naar?: string; motivering?: string }[];
  validatie?: { code: string; detail?: string; ernst?: string }[];
}

export interface Beslissing {
  type: BeslissingType;
  actor: string;
  tijd: string;
  review_reason?: ReviewReason | null;
  comment: string;
  wijziging: Record<string, unknown>;
}

/** De herkomst van één agent-ronde: wélk model de voorstellen maakte.
 *  Komt als `run`-SSE-event uit graph-qa en gaat mee in de PUT naar de api, die het op het
 *  document én op elk element vastlegt. Zonder dit is achteraf niet te zeggen waar een markering
 *  vandaan komt – precies wat de export en de latere graaf-promotie nodig hebben. */
export interface AgentRun {
  ronde: number;
  model: string;
  provider: string;
  agent_versie: string;
  stop_reden: string;
  /** "" (oud) | nieuw | opnieuw | hergebruik – wat deze ronde deed. */
  modus?: string;
  /** De leden die deze ronde (her)annoteerde of hergebruikte. */
  leden?: string[];
  prompt_hash?: string;
  methode_versie?: string;
  /** De meting van de beurt (graph-qa `nodes/annotatie.py:_instellingen`); de tijdlijn leest er de
   *  beurtsamenvatting uit. */
  instellingen?: { meting?: BeurtMeting };
  tijd: string;
}

export interface BeurtMeting {
  fasen?: { fase: string; samenvatting: string; ms: number }[];
  /** Bronnodes die zonder zinsontleding zijn beoordeeld. */
  gedegradeerd?: string[];
  reviewload?: { human_review?: number; juridisch?: number; technisch?: number };
  deterministisch?: number;
}

/** Waar een fragment stond toen het werd gemaakt: exacte offsets + quote-met-context als vangnet. */
export interface Anker {
  lid: string;
  start: number;
  eind: number;
  voor: string;
  na: string;
  bron_hash: string;
  /** Hash van alleen het lidsegment: daaraan ziet de gedeelde laag of dít lid veranderde. */
  lid_hash?: string;
}

export interface AnnotatieElement {
  id: string;
  klasse: string;
  tekst: string;
  lid: string;
  toelichting: string;
  /** Wie het element AANMAAKTE (agent | mens) – verandert nooit. */
  herkomst: string;
  /** Wie het daarna inhoudelijk aanpaste ("" | agent | mens). */
  gewijzigd_door: string;
  lifecycle: Lifecycle;
  /** Waarom dit element niet zomaar te wijzigen is (`slotVan`). Afwezig: alleen de regel op het element zelf. */
  slot?: "geen" | "element" | "laag" | "alleen-lezen";
  alternatieven: Alternatief[];
  aandacht?: Aandacht | null;
  /** De uitleg van de gerichte review bij een twijfelgeval (resolver, ADR-001). */
  review_uitleg?: string;
  /** Waarom dit element er staat; zie `ElementTrace` en de Waarom-uitklap. */
  trace?: ElementTrace;
  jas_subtype?: string;
  /** Wat een Afleidingsregel afleidt ("aantal termijnen"); leeg = nog niet benoemd (`lib/afleiding.ts`). */
  afleidt?: string;
  /** De andere grenzen die de keten voor deze kandidaat voorstelde, als tekst (zie `grensOpties`).
   *  `index` is de positie in `trace.kandidaat.spanopties` – dat is wat de api terugkrijgt. */
  grensopties?: { index: number; soort: string; tekst: string }[];
  anker?: Anker | null;
  beslissingen: Beslissing[];
  /** null = markering van de jurist, of een agent-ronde van vóór de registratie. */
  geproduceerd_door?: AgentRun | null;
  /** De wettekst van dit lid is sinds de annotatie veranderd. Het oordeel blijft als historie
   *  staan, maar de markering is alleen-lezen en hoort niet meer in de werkvoorraad. */
  verouderd?: boolean;
  verouderd_op?: string | null;
}

export interface AnnotatieDocument {
  slug: string;
  /** Naam van de regeling zoals hij in beeld komt. */
  citeertitel: string;
  bwbId: string;
  artikel: string;
  lid: string;
  status: DocumentStatus;
  /** De ene status op het scherm (`lib/status.ts`), van de api. */
  stand?: import("./status").Stand;
  elementen: AnnotatieElement[];
  /** Gevuld = de gedeelde laag van één artikel (voor iedereen, niet te verwijderen). */
  laag_sleutel?: string;
}

/** Eén regel in het annotatie-overzicht: naam, voortgang en de JAS-verdeling voor de kleurstrip,
 *  zodat de lijst zonder tweede call kan tonen wat er nog te beoordelen is. */
export interface DocumentSamenvatting {
  /** De ene status op het scherm, met de reden als er iets te doen is (`lib/status.ts`); de api bepaalt hem. */
  stand?: import("./status").Stand;
  bron_iri?: string;
  label?: string;
  /** De bronnode: Artikel, Lid, Onderdeel of Divisie (`vindplaatsLabel`). */
  soort?: string;
  snapshot_id?: string;
  slug: string;
  bwbId: string;
  artikel: string;
  lid: string;
  /** Weergavenaam; de server valt terug op werkgebied en dan bwbId. */
  citeertitel: string;
  werkgebied: string;
  status: DocumentStatus;
  aantal_elementen: number;
  te_beoordelen: number;
  per_aandacht: Record<string, number>;
  per_klasse: Record<string, number>;
  /** Leeg = geen agent-ronde geregistreerd (of alleen eigen werk). */
  laatste_model: string;
  /** Gevuld = gedeelde laag. */
  laag_sleutel?: string;
  /** Markeringen bij een oudere versie van de wettekst. */
  verouderd?: number;
  updated?: string | null;
  /** Alleen in het overzicht van een werkgebied: de rol van de bron waar de laag onder valt. */
  rol?: "analyseren" | "context";
}

/** Een annotatie-eenheid van een werkgebied (plan annotaties-en-begrippen-scheiden A1): wat de werkvoorraad telt, met
 *  de laagsleutels die erbij horen. */
export interface WerkgebiedEenheid {
  bron_iri: string;
  label: string;
  regeling: string;
  bwb_id: string;
  rol: "analyseren" | "context";
  stand: { status: "afgerond" | "te_beoordelen" | "beoordeeld" | "zonder_markeringen" | "nieuw" };
  lagen: string[];
}

/** `GET /v1/annotatie/node-lagen?werkgebied_id=`: de lagen van het werkgebied en zijn eenheden. */
export interface WerkgebiedLagen {
  werkgebied_id: string;
  naam: string;
  lagen: DocumentSamenvatting[];
  /** Hoeveel lagen het werkgebied heeft; `lagen` is één bladzijde daarvan. */
  totaal: number;
  eenheden: WerkgebiedEenheid[];
  volledig: boolean;
  open_punten: string[];
}

/** Lex hergebruikte (een deel van) de gedeelde laag: die leden waren al geannoteerd en de wettekst
 *  is sindsdien niet veranderd. Komt als `hergebruik`-event, vóór `opgeslagen`. */
export interface AgentHergebruik {
  slug: string;
  leden: string[];
  /** Alles kwam uit de laag – er is niets nieuws geannoteerd. */
  volledig: boolean;
  bijgewerkt: string;
  telling: { markeringen: number; beoordeeld: number; afgewezen: number; te_beoordelen: number };
}

export interface Wijziging {
  klasse?: string | null;
  // Hoort bij de klasse (`JAS_SUBTYPEN` in `lib/jas.ts`); "" is onbepaald. De api weigert een subtype van een andere
  // klasse, en laat een subtype vallen dat na een klassewissel niet meer past.
  jas_subtype?: string | null;
  /** Wat een Afleidingsregel afleidt; "" maakt het onbenoemd. De api weigert het bij een andere klasse. */
  afleidt?: string | null;
  tekst?: string | null;
  toelichting?: string | null;
  lid?: string | null;
  // Hoort bij `tekst`: kort de jurist een markering in of breidt hij hem uit, dan schuift de plek
  // mee. Verandert de tekst zonder anker, dan wist de server het oude – een anker dat over het oude
  // fragment gaat zou de markering na herladen naar een ander voorkomen laten springen.
  anker?: Anker | null;
}

export interface BeslissingInvoer {
  type: BeslissingType;
  review_reason?: ReviewReason | null;
  comment?: string;
  wijziging?: Wijziging | null;
}

// --- Unified agent + artikeltekst uit de graaf (graph-qa) --------------------

/** Het doel dat de ophaal-agent heeft opgehaald (uit het `doel`-SSE-event), incl. de opgehaalde tekst
 *  zodat het documentpaneel precies dát toont (ook beleidsregels/divisies zoals '9.1'). */
export interface AgentDoel {
  bron_iri?: string;
  snapshot_id?: string;
  label?: string;
  bwbId: string;
  artikel: string;
  lid: string;
  nummer?: string;
  citeertitel?: string;
  leden_teksten?: { lid: string; tekst: string }[];
}

/** De bepaling die geannoteerd moet worden, meegestuurd bij het starten van een run.
 *
 *  Weet de werkplek hem al (een gekozen kandidaat, een open document), dan slaat de agent de
 *  ophaal-agent over. Het echte winstpunt is niet de besparing maar de zekerheid:
 *  de agent kan dan niet meer bij een ándere bepaling uitkomen dan de jurist aanwees.
 *  Spiegelt `AgentDoel` in `tools/graph-qa/agent/models.py`.
 */
export interface AgentDoelInvoer {
  bron_iri?: string;
  snapshot_id?: string;
  label?: string;
  bwbId: string;
  artikel?: string;
  lid?: string;
  nummer?: string;
  citeertitel?: string;
}

/** Een bepaling die de agent vond bij een ONDERWERP-vraag (uit het `kandidaten`-SSE-event).
 *
 *  De agent kiest er zelf geen: welke bepaling de werkvoorraad in gaat, bepaalt de jurist.
 */
export interface AgentKandidaat {
  bwbId: string;
  artikel: string;
  lid?: string;
  citeertitel?: string;
  fragment?: string;
  /** Bij een keuze uit de onderdelen van één bepaling (`keuze` op het event): de bronnode zelf,
   *  zodat de gekozen beurt niets meer hoeft op te zoeken. */
  bron_iri?: string;
  nummer?: string;
  soort?: string;
  label?: string;
  /** Hoe ver het werk aan dit onderdeel is; ontbreekt als de api het niet betrouwbaar wist. */
  stand?: KandidaatStand;
  /** De vraag noemde dit onderdeel al ("lid 1 en 3"): vooraf aangevinkt. */
  gekozen?: boolean;
}

export interface KandidaatStand {
  status: "nieuw" | "te_beoordelen" | "beoordeeld" | "afgerond";
  voorstellen: number;
  te_beoordelen: number;
}

/** Wat voor keuze de kandidaten vormen. Zonder dit veld: bepalingen bij een ONDERWERP-vraag.
 *  `onderdeel` = leden of subbepalingen van één bepaling (meerdere kiezen mag, `alles` biedt ze
 *  allemaal); `bepaling` = een dubbelzinnig nummer, precies één kiezen. */
export interface AgentKeuze {
  soort: "onderdeel" | "bepaling";
  ouder: string;
  alles: boolean;
}

/** Context bij een adviesvraag of een annotatie: waar gaat het over. */
export interface AgentContext {
  bron_iri?: string;
  snapshot_id?: string;
  slug?: string;
  bwbId?: string;
  artikel?: string;
  lid?: string;
  element_id?: string;
  klasse?: string;
  fragment?: string;
  corpus?: string;
  bestaande_elementen?: { id: string; klasse: string; tekst: string; lid: string; herkomst: string }[];
}

/** Een bron onder een agent-antwoord (uit het `sources`-SSE-event). */
export interface Bron {
  label: string;
  uri: string;
  /** Sinds de canonieke bronnen van graph-qa (additief; oudere berichten hebben ze niet): de
   *  bronnode volgens `bronmodel.vindplaats`, de jci voor de link en de naam van de regeling. */
  bron_iri?: string;
  jci?: string | null;
  bwb_id?: string;
  soort?: string;
  regeling?: string | null;
  /** De afkortingen van die regeling uit de graaf ("Awb"); oudere berichten hebben ze niet. */
  afkortingen?: string[] | null;
  /** ADR-013: `wettekst` (ook als het veld ontbreekt), `kamerstuk`, `bekendmaking`, `uitspraak` of `eu`.
   *  Een externe bron heeft als `uri` haar canonieke id ("kst-36123-3", "ECLI:NL:HR:2020:1234") en als
   *  `link` de publieke vindplaats; die gaat alleen via `bronHref` in een `href`. */
  brontype?: string;
  link?: string | null;
  /** Een eigen document (ADR-019 D4, brontype `document`): `uri` is `doc:<id>:p<n>`, `label` de titel, en de passage
   *  staat op deze offsets in codepoints binnen de paginatekst. Fase 2 (graph-qa) levert ze; ontbreken ze, dan opent de
   *  pagina zonder markering. */
  start?: number | null;
  eind?: number | null;
  /** Een pagina van een stuk uit de kennisbank (ADR-019 plan fase 5, 5f): beleid of een handleiding, door de beheerder
   *  geplaatst. Een eigen groep in de bronnenlijst, onder de bronnen naast de wet. */
  kennisbank?: boolean;
}

/** De uitkomst van de brongetrouwheidstoets op één antwoord (graph-qa `grounding`-event).
 *
 *  `niveau` is de waarde om te tonen, niet `grounded`: **onbepaald** betekent dat het antwoord geen
 *  enkele vindplaats of citaat noemde en er dus niets te controleren viel. Dat als "gecontroleerd"
 *  presenteren zou schijnzekerheid zijn – precies wat dit platform wil vermijden. */
export interface AgentGrounding {
  niveau: "gegrond" | "onbepaald" | "ongegrond";
  grounded: boolean;
  cited: number;
  /** Verwijzingen die niet in de graafresultaten voorkwamen. */
  unsupported: string[];
  /** Als citaat gepresenteerde tekst die niet letterlijk in de opgehaalde tekst staat. */
  niet_letterlijk: string[];
  /** Het antwoord stuitte op de limiet van het model en is niet af. */
  afgekapt?: boolean;
  /** Genoemd maar niet teruggevonden in het opgehaalde: een signaal, geen afkeuring. */
  onbevestigd?: string[];
  /** Zinnen van de toelichting die op niets rusten dat het antwoord toont, zoals Lex ze schreef (graph-qa
   *  `GroundingReport.interpretatie`): de werkplek markeert ze in de tekst als interpretatie van Lex. */
  interpretatie?: string[];
  /** Artikelen die het antwoord in gewone taal noemt en die in het opgehaalde terug te vinden zijn: nagelopen, maar
   *  geen vindplaats om hard te toetsen (graph-qa `GroundingReport.vermeld`). */
  vermeld?: string[];
  /** De hele tekst van het antwoord komt uit de code (een lijstcommando, een lijst uit de lijstroute van een bron): er
   *  staat niets van het model, dus "niets te controleren" is geen melding waard (graph-qa `antwoord_uit_code`). */
  door?: "code";
}

/** Artikeltekst uit de graaf (weergave == annotatie-corpus). */
export interface GraafArtikel {
  bwbId: string;
  artikel: string;
  citeertitel: string;
  opschrift: string;
  leden_teksten: { lid: string; tekst: string }[];
  /** Knooptype uit de graaf: "Artikel" of "Divisie". Stuurt alleen de bewoording van de
   *  vindplaats — een divisie van een beleidsregel is geen artikel en heeft geen leden.
   *  Optioneel: een oudere graph-qa stuurt het niet mee, en dan geldt de terugval "artikel". */
  soort?: string;
}

/** Eén voorgesteld element uit de graph-qa annotatie-SSE (nog niet gepersisteerd). */
export interface VoorstelElement {
  /** Stabiel id van de agent. Hierop matcht de server bij een volgende ronde, zodat beslissingen en
   *  levenscyclus behouden blijven. Ontbreekt het, dan valt de server terug op de tekst. */
  id?: string;
  klasse: string;
  tekst: string;
  lid: string;
  toelichting: string;
  vindplaats: string;
  alternatieven: Alternatief[];
  grounded: boolean;
  aandacht?: Aandacht;   // geel = keuze voor de jurist, groen = door de review bevestigd; afwezig = gewoon voorstel
  review_uitleg?: string;       // uitleg van de gerichte review
}

/** Eén agent-beurt als server-object (graph-qa `/v1/runs`).
 *
 *  De run leeft bij de agent, niet in het tabblad: wegklikken of herladen koppelt alleen de kijker
 *  los. `vraag` reist mee omdat een tabblad dat halverwege aanhaakt anders tokens uit het niets
 *  krijgt, en `volgende_seq`/`weggevallen` zeggen waar de eventlog staat zodat aanhaken op het
 *  juiste punt begint. */
export interface RunStart {
  run_id: string;
  conversation_id: string;
  vraag: string;
  status: "loopt" | "klaar" | "gestopt" | "mislukt";
  volgende_seq: number;
  weggevallen: number;
}

// --- Gesprekken (chatgeschiedenis) – afgeleid van api/app/gesprek_contracts.py ---

type Rol = "user" | "assistant";

/** Eén beurt in een gesprek. Assistent-berichten dragen optioneel denkproces/bronnen, of het
 *  **artefact** dat de beurt opleverde (`artefact`: annotatie, begripsvoorstellen, later regels –
 *  zie `lib/artefact.ts`). Het artefact draagt een eigen `titel`: wordt wat erachter zit later
 *  verwijderd, dan blijft er in de thread een leesbare kaart staan in plaats van een naamloze
 *  verwijzing.
 *
 *  Oudere berichten verwijzen nog via `annotatie_doel` (een bronnode). */
export interface Bericht {
  artefact?: import("./artefact").Artefact | null;
  annotatie_doel?: import("./annotatieNode").NodeDoel;
  /** De ruwe toolaanroepen van de beurt: audit en eval. De werkplek toont ze niet; wat de jurist moet weten, staat als
   *  resultaatregel in `denk` (graph-qa `agent/spoorbronnen.py`). */
  tool_executions?: unknown[];
  id?: number;
  rol: Rol;
  tekst: string;
  denk: string;
  bronnen: Bron[];
  annotatie_titel?: string;
  /** Lex hergebruikte (een deel van) de gedeelde laag; zelfde vorm als het `hergebruik`-event
   *  (maar met de leden zoals graph-qa ze stuurde – zie `parseHergebruik`). */
  hergebruik?: unknown;
  /** Het overzicht van een onderwerp; zelfde vorm als het `overzicht`-event (zie `parseOverzicht`). */
  overzicht?: unknown;
  /** De lijst van een lijstcommando (`lib/lijst.ts`); zelfde vorm als het `lijst`-event (zie `parseLijst`). */
  lijst?: unknown;
  /** De open punten die Lex voorlegde (fase 4a, `lib/keuzekaart.ts`); zelfde vorm als het `keuzekaart`-event. */
  keuzekaart?: unknown;
  /** Het antwoord als sjabloon (ADR-008); zie `parseAntwoord`. */
  antwoord?: unknown;
  /** Wat de annotatieketen kon bekijken, met de fasen en hun duur; de werkplek leest er alleen de
   *  meting uit (`metingUitDekking`). */
  dekking?: unknown;
  /** Van welke agent-run deze beurt de uitkomst is; de api gebruikt het als idempotentiesleutel,
   *  zodat twee meekijkende tabbladen niet elk hun eigen kopie wegschrijven. */
  run_id: string;
  /** Dit bericht is één onderdeel van een reeks (meerdere leden van één artikel in één run). De
   *  werkplek toont de berichten met dezelfde `reeks.run_id` samen als één reeksblok. */
  reeks?: ReeksPlek | null;
  /** Een opdracht die Lex niet zonder akkoord start (fase B): de werkplek toont er een knop bij. */
  bevestiging?: Bevestiging | null;
  /** Een vraag van Lex bij het samenstellen van een werkgebied (activiteit 1); zie `lib/vraagkaart.ts`. */
  vraagkaart?: unknown;
  /** Op het user-bericht van een klik op een vraagkaartje (zie `lib/vraagkaart.ts:parseAntwoordOp`). */
  intake_antwoord?: unknown;
  /** Op het user-bericht dat een `bevestiging` beantwoordt: `{keuze: "gestart" | "geannuleerd"}`
   *  (zie `lib/werkgebiedAnnoteren.ts:parseBevestigingKeuze`). */
  bevestiging_antwoord?: unknown;
  /** Hoe de beurt afliep, als dat niet gewoon klaar was; zie `lib/agentEvents.ts:parseUitkomst`. */
  uitkomst?: unknown;
  /** Het oordeel van de brongetrouwheidstoets; zie `lib/agentEvents.ts:parseGrounding`. */
  grounding?: unknown;
  /** Het afgelegde pad van de beurt (X3a); zie `lib/pad.ts:parsePad`. */
  pad?: unknown;
  /** De opbouw van de context en het verbruik van de beurt (graph-qa); `parseContextopbouw` in `lib/contextweergave.ts`
   *  leest het. Oudere berichten en beurten zonder model hebben het niet. */
  contextopbouw?: unknown;
  /** De delegaties die deze beurt startte of hervatte (ADR-016 §A5): hun stand haalt de werkplek bij de api
   *  (`lib/delegatie.ts`), zodat er na herladen de stand van nu staat. */
  delegaties?: string[];
  /** Een bericht dat de code in een deelgesprek schreef (graph-qa: `rol: assistant`): de opdracht aan de subagent, of de
   *  antwoorden van de jurist die bij het hervatten zijn doorgegeven. Nooit een bericht van de jurist zelf (bugonderzoek
   *  ADR-016, B5). */
  doorgegeven?: "opdracht" | "antwoorden" | null;
  /** De besluiten over de bevindingen van een contenttoets (C7); het paneel leest ze vers bij de api. */
  toetsbesluiten?: import("./contenttoets").Toetsbesluit[];
  created?: string;
}

/** Een delegatie zoals de api haar geeft (`api/app/delegatie_contracts.py`): de regie van ADR-012 of de subagent(s) van
 *  de centrale agent (ADR-016). `plan` en `uitkomst` zijn van graph-qa; `lib/delegatie.ts` leest ze defensief. */
export interface Delegatie {
  id: string;
  soort: "regie" | "subagent";
  werkgebied_id: string;
  gesprek_id: string;
  opdracht: "bronnen" | "annoteren" | "subagent";
  plan: Record<string, unknown>;
  status: "loopt" | "wacht" | "klaar" | "gestopt" | "mislukt";
  uitkomst: Record<string, unknown>;
  later_gewijzigd: boolean;
  gestart?: string | null;
  afgerond?: string | null;
}

/** Hoe een beurt afliep (graph-qa `agent/beurt.py`). De melding is letterlijk de fout die de jurist live zag. */
export interface BeurtUitkomst {
  status: "klaar" | "mislukt" | "gestopt";
  melding?: string;
}

/** Een opdracht die Lex niet zonder akkoord start; klikken start de run met `bevestigd: aantal`. Is de
 *  werkvoorraad intussen veranderd, dan weigert graph-qa en komt er een nieuwe bevestiging.
 *  `werkgebied_annoteren` (fase B): de nieuwe bepalingen annoteren. `begrippen_verdiepen` (fase C):
 *  meedenken over twijfelpunten en begrippen zonder definitie; `aantal` telt die samen. */
export interface Bevestiging {
  /** `regie` (ADR-012): het plan van een regie over deelgesprekken; `aantal` telt de deelgesprekken. */
  soort: "werkgebied_annoteren" | "begrippen_verdiepen" | "regie";
  werkgebied_id: string;
  aantal: number;
  /** Tokens voor deze run, of `null` zonder eerdere annotatiebeurten om op te baseren. */
  schatting: number | null;
  /** Bij `werkgebied_annoteren`: alleen de bronnen onder de deelvragen (met `deelvraag_id`: onder die ene).
   *  Afwezig = het hele werkgebied. De knop start precies dit bereik. */
  bereik?: "deelvragen";
  deelvraag_id?: string;
  /** Bij `begrippen_verdiepen`: de inhoud van de werkvoorraad; de knop stuurt hem terug (spoor M). */
  werkvoorraad_id?: string;
  /** Bij `regie`: het plan dat de knop bevestigt, en wat de regie doet. */
  plan_id?: string;
  opdracht?: RegieOpdracht;
  /** Het plan volgt de werkvolgorde van het werkgebied (fase 4d, G11): het happy scenario, stap voor stap. */
  volgorde?: boolean;
}

/** Wat een regie doet (api `Bevestiging.opdracht`): runs voor bronnen en annoteren, de taakagent voor begrippen en regels. */
export type RegieOpdracht = "bronnen" | "annoteren" | "begrippen" | "regels" | "begrippen_uitwerken";

/** Het overzicht van een onderwerp ("welke artikelen gaan over invordering?"), door graph-qa
 *  deterministisch uit de graaf opgebouwd (`tools/graph-qa/agent/overzicht.py`). De werkplek toont
 *  het zoals het is: geen bereiken, geen samenvatting – elk nummer met zijn eigen vindplaats. */
export interface OverzichtBepaling { iri: string; nummer: string; label: string; jci?: string;
  /** Zoals de jurist haar leest ("art. 9", "28.3a"), door graph-qa gezet; ontbreekt bij oudere berichten. */
  naam?: string;
  /** Alleen bij "ook genoemd": het meest specifieke deel waarin de bepaling staat. */
  in_deel?: { iri: string; label: string } }
export interface OverzichtDeel { iri: string; soort: string; label: string; jci: string;
  /** "Hoofdstuk II – …", "28 – Invorderingsrente"; door graph-qa gezet, ontbreekt bij oudere berichten. */
  kop?: string;
  bepalingen: OverzichtBepaling[]; subdelen: { iri: string; label: string }[] }
export interface OverzichtRegeling { bwb_id: string; citeertitel: string; soort: string;
  delen: OverzichtDeel[]; ook_genoemd: OverzichtBepaling[] }
export interface Overzicht {
  /** Wat er gevraagd werd, en waarop er in opschriften en tekst gezocht is (elk het langste begin
   *  van het onderwerp dat iets opleverde). */
  gevraagd: string; onderwerp_opbouw: string; onderwerp_tekst: string;
  /** De regelingen die de vraag bij naam noemde (afbakening); leeg = alle. */
  scope: string[];
  /** False als het overzicht zijn plafond raakte. */
  volledig: boolean;
  definities: { iri: string; begrip: string; label: string; tekst: string; jci: string; bwb_id: string; citeertitel: string;
    /** "Artikel 2, lid 2, onderdeel e" (graph-qa, uit `bronmodel.vindplaats`). */
    vindplaats?: string }[];
  trefwoorden: { trefwoord: string; regelingen: { bwb_id: string; citeertitel: string }[] }[];
  regelingen: OverzichtRegeling[];
}

/** Spiegelt `ReeksPlek` in api/app/gesprek_contracts.py. */
interface ReeksPlek {
  run_id: string;
  index: number;
  totaal: number;
  ouder: string;
}

/** Eén chat-gesprek met zijn berichten (volledig geladen). */
export interface Gesprek {
  id: string;
  user_id: string;
  titel: string;
  /** Leeg = een los gesprek; anders krijgt elke beurt het dossier van dit werkgebied mee. */
  werkgebied_id?: string;
  gearchiveerd?: string | null;
  /** ADR-013: de bronconnectors die in dit gesprek aanstaan; `null` = de standaard (werkgebied, anders de beheerder). */
  connectors?: string[] | null;
  /** De plugins die in dit gesprek aanstaan (plan contenttoets, C4); `null` = wat de beheerder aanbiedt. */
  plugins?: string[] | null;
  berichten: Bericht[];
  created?: string;
  updated?: string;
}

/** Lichte lijst-weergave voor de sidebar (chatgeschiedenis). */
export interface GesprekSamenvatting {
  id: string;
  titel: string;
  aantal_berichten: number;
  updated?: string;
  werkgebied_id?: string;
  werkgebied_naam?: string;
  /** Een deelgesprek (ADR-012, ADR-016 §A3): de sidebar zet het onder zijn ouder. `delegatie_id` is de regie of subagent
   * die het startte; `profiel` het profiel van de subagent (leeg bij een regie). */
  ouder_id?: string;
  delegatie_id?: string;
  profiel?: string;
  gearchiveerd?: string | null;
}

/** Eén toe te voegen bericht (append). */
export interface BerichtInvoer {
  artefact?: import("./artefact").Artefact;
  annotatie_doel?: import("./annotatieNode").NodeDoel;
  tool_executions?: unknown[];
  rol: Rol;
  tekst?: string;
  denk?: string;
  bronnen?: Bron[];
  annotatie_titel?: string;
  run_id?: string;
}

// --- Berichtensysteem --------------------------------------------------------
//
// LET OP – twee soorten "bericht" in deze codebase, met eigen API-domeinen:
//   • `Bericht` / `BerichtInvoer` hierboven = een **chatbeurt** in de werkplek
//     (`/v1/gesprekken/{id}/berichten`).
//   • `BerichtOut` en de rest hieronder = een **release note / aankondiging** die een beheerder
//     publiceert en analisten lezen (`/v1/berichten`).
// De namen komen uit de API; ze verwijzen naar niets gemeenschappelijks.

export type BerichtType = "info" | "update" | "waarschuwing" | "kritiek";

/** Gepubliceerd bericht met leesstatus (voor analisten). */
export interface BerichtOut {
  id: number;
  titel: string;
  inhoud: string;
  type: BerichtType;
  versie: string | null;
  gepubliceerd: boolean;
  gepubliceerd_op: string | null;
  gelezen: boolean;
  created: string;
  updated: string;
}

/** Bericht zonder leesstatus (voor admin-beheerlijst). */
export type AdminBerichtOut = Omit<BerichtOut, "gelezen"> & { aangemaakt_door: string };

export interface OngelezenAantalOut {
  aantal: number;
}

export interface BerichtenPaginaOut {
  items: BerichtOut[];
  totaal: number;
  pagina: number;
  per_pagina: number;
}

export interface AdminBerichtenPaginaOut {
  items: AdminBerichtOut[];
  totaal: number;
  pagina: number;
  per_pagina: number;
}

export interface BerichtAanmakenIn {
  titel: string;
  inhoud: string;
  type: BerichtType;
  versie?: string | null;
}

export interface BerichtPublicatieIn {
  gepubliceerd: boolean;
}

// --- Werkgebieden (spoor D, levering 1) – afgeleid van api/app/werkgebied_contracts.py en de
// vormen in werkgebied_store.py / werkgebied_inventaris.py ---

export type WerkgebiedStatus = "in_voorbereiding" | "actief" | "afgerond";
export type BronBereik = "node" | "onderliggend";
export type BronRol = "analyseren" | "context";

export interface Bronselectie {
  id: string;
  bron_iri: string;
  bereik: BronBereik;
  rol: BronRol;
  reden: string;
  label: string;
  bwb_id: string;
  snapshot_id: string;
  bron_hash: string;
  toegevoegd_door: string;
  toegevoegd: string;
}

export interface WerkgebiedSamenvatting {
  id: string;
  naam: string;
  analysevraag: string;
  afbakening: string;
  /** Startactiviteit a (aanleiding, context, doel) en een praktijkvoorbeeld (activiteit 1b): het dossier
   *  waarop Lex zijn voorstellen baseert (spoor F, F2). Een oudere api stuurt ze niet: lees `?? ""`. */
  aanleiding?: string;
  context?: string;
  doel?: string;
  praktijkvoorbeeld?: string;
  /** G7: de praktijkvoorbeelden van gangbaar naar zeldzaam; de eerste is de tekst van `praktijkvoorbeeld`. Een oudere
   *  api stuurt ze niet: lees `?? []`. */
  praktijkvoorbeelden?: Praktijkvoorbeeld[];
  /** De gebeurtenis in de term van de wet ("kwijtschelding"): het vertrekpunt van de bronselectie langs de vier
   *  zoekvragen. Leeg = nog niet gekozen; een oudere api stuurt het niet. */
  gebeurtenis?: string;
  /** Spoor I6: het thema als TOOI-URI uit tooitop, met zijn naam; leeg = nog niet gekozen. */
  thema?: string;
  thema_label?: string;
  /** ADR-013: de standaard van het menu *Bronnen en plugins* voor gesprekken in dit werkgebied; `null` = de beheerder. */
  standaard_connectors?: string[] | null;
  /** G8 (startactiviteiten a–c): de codes uit `lib/jasStartactiviteiten.ts` naast de tekst; leeg = niet gekozen. Een
   *  oudere api stuurt ze niet. `activiteiten` is de set van de jurist (`null` = nog niet gekozen), het advies komt uit
   *  code bij de aanleiding. */
  aanleiding_code?: string;
  doel_codes?: string[];
  typologie?: string;
  activiteiten?: ActiviteitenKeuze | null;
  activiteiten_advies?: { activiteiten: string[]; notities: Record<string, string>; open_punt?: string } | null;
  activiteiten_afwijkingen?: string[];
  activiteiten_zonder_reden?: string[];
  /** Standaard de dag van aanmaken (api, 3 nov 2026); `peildatum_standaard` zegt of hij dat nog is. */
  peildatum: string | null;
  peildatum_standaard?: boolean;
  status: WerkgebiedStatus;
  revisie: number;
  aangemaakt_door: string;
  aangemaakt: string;
  gewijzigd: string;
  /** Alleen in de lijst. */
  aantal_bronnen?: number;
}

export interface Werkgebied extends WerkgebiedSamenvatting {
  bronnen: Bronselectie[];
  /** Het zoekbereik (4 nov 2026): de regelingen waarin de bronselectie zoekt; aanvullen gaat via Lex. */
  regelingen?: { bwb_id: string; label: string }[];
  /** Optioneel (open keuze 4): actieve deelvragen en open voorstellen van Lex. Een oudere api stuurt
   *  het veld niet; lees het daarom als `wg.deelvragen ?? []`. */
  deelvragen?: Deelvraag[];
  /** G10b: de juridische scenario's in het kort (`scenario_store.samenvatting`); een oudere api stuurt ze niet. */
  scenarios?: ScenarioSamenvatting;
}

/** Eén praktijkvoorbeeld (G7). Zonder `id` is het nieuw (bij het bewaren); `meest_gangbaar` leidt de api af. */
interface Praktijkvoorbeeld {
  id?: string;
  tekst: string;
  meest_gangbaar?: boolean;
}

/** De scenario's van een werkgebied in het kort (`scenario_store.kort`), het happy scenario eerst. */
interface ScenarioSamenvatting {
  telling: { concept: number; geaccordeerd: number };
  scenarios: {
    id: string; sid: string; naam: string; happy: boolean; status: "concept" | "geaccordeerd"; variant_van: string;
    praktijkvoorbeeld_id: string; rechtssubject: string; stappen: number; buiten_werkgebied: number;
  }[];
  afgekapt: number;
}

/** Gelijk aan `api/app/werkgebied_deelvragen.py:_deelvraag`. `bronnen` en `begrippen` zijn de id's van
 *  bronselecties en begrippen die bij deze deelvraag horen (alleen wat nog bestaat). */
export interface Deelvraag {
  id: string;
  vraag: string;
  volgorde: number;
  /** `afgewezen` en `vervangen` staan niet in de lijst van het werkgebied, wel in `GET …/deelvragen/{id}`. */
  status: "actief" | "voorgesteld" | "afgewezen" | "vervangen";
  /** `lex_aangepast`: voorgesteld door Lex, de tekst daarna door de analist gewijzigd. */
  herkomst: "analist" | "lex" | "lex_aangepast";
  reden: string;
  /** Een voorstel van Lex dat deze actieve deelvraag verbetert (F3d): overnemen vervangt haar. Oudere api: weg. */
  vervangt?: string;
  aangemaakt_door: string;
  aangemaakt: string;
  bronnen: string[];
  begrippen: string[];
  /** G17: draagt de deelvraag direct bij aan de analysevraag, of gaat ze over het begrippenkader? Oudere api: weg. */
  soort?: DeelvraagSoort;
  /** G17: vrij onderwerp om te groeperen; leeg = geen. */
  onderwerp?: string;
  /** G10d: de stappen (`st-…`) van de scenario's waaraan de deelvraag hangt. */
  stappen?: string[];
  /** G10d: waarom deze deelvraag geen gebeurtenis nodig heeft; leeg = geen uitzondering. */
  buiten_scenario?: string;
}

export type DeelvraagSoort = "direct" | "begrippenkader";

/** Een nieuwe deelvraag in de bewerkstand: een kale tekst, of met soort en onderwerp (G17). */
export type NieuweDeelvraag = string | { vraag: string; soort?: DeelvraagSoort; onderwerp?: string };

/** G17: de onderwerpen die er al zijn, als keuze (`GET …/deelvragen/onderwerpen`). */
export interface DeelvraagOnderwerpen {
  onderwerpen: { onderwerp: string; aantal: number }[];
}

/** Eén deelvraag in elke stand, voor het deelvraagpaneel (F3d): wie haar verving, en de voorstellen van
 *  Lex die haar zouden vervangen. */
export interface DeelvraagDetail extends Deelvraag {
  opvolgers: { id: string; vraag: string }[];
  voorstellen: Deelvraag[];
}

export interface WerkgebiedInvoer {
  naam: string;
  analysevraag?: string;
  afbakening?: string;
  peildatum?: string | null;
}

export interface WerkgebiedWijziging {
  verwachte_revisie: number;
  naam?: string;
  analysevraag?: string;
  afbakening?: string;
  aanleiding?: string;
  context?: string;
  doel?: string;
  praktijkvoorbeeld?: string;
  /** G7: de hele lijst in de nieuwe volgorde; niet samen met `praktijkvoorbeeld` (422). */
  praktijkvoorbeelden?: { id?: string; tekst: string }[];
  gebeurtenis?: string;
  thema?: string;
  peildatum?: string | null;
  status?: WerkgebiedStatus;
  /** ADR-013: de standaard van het menu *Bronnen en plugins*; `null` = wat de beheerder aanzette. */
  standaard_connectors?: string[] | null;
  aanleiding_code?: string;
  doel_codes?: string[];
  typologie?: string;
  /** G8: de set van de jurist; een afwijking van het advies mag een reden dragen (optioneel); `null` haalt haar weg. */
  activiteiten?: ActiviteitenKeuze | null;
}

/** Startactiviteit c (G8): de gekozen activiteiten (codes als "1a", "5") met een reden per afwijking van het advies. */
export interface ActiviteitenKeuze {
  gekozen: string[];
  redenen: Record<string, string>;
}

/** De peildatum naast de toestand van elke regeling in de bronnen (`GET …/toestanden`). De graaf heeft per
 *  regeling alleen de nieuwste toestand; `na_peildatum` zegt dat die pas ná de peildatum ging gelden. */
export interface Toestanden {
  peildatum: string;
  peildatum_standaard: boolean;
  regelingen: { bwb_id: string; citeertitel: string; geldig_vanaf: string | null; geldig_tot: string | null; na_peildatum: boolean }[];
  volledig: boolean;
}
/** `GET …/thema-voorstel` (spoor I6): de thema's die passen bij de WTI-rechtsgebieden van de bronnen. */
export interface ThemaVoorstel {
  rechtsgebieden: string[];
  voorstel: { thema: string; label: string }[];
}

/** Een bepaling opnemen: via de bron-IRI, of via regeling + artikel (+ lid). */
export interface BronselectieInvoer {
  verwachte_revisie: number;
  bron_iri?: string;
  bwb_id?: string;
  artikel?: string;
  lid?: string;
  bereik?: BronBereik;
  rol?: BronRol;
  reden?: string;
}

/** Per selectie in de inventaris. `onbereikbaar` is een open punt, geen kleinere inventaris. */
export interface InventarisSelectie {
  id: string;
  bron_iri: string;
  label: string;
  rol: BronRol;
  bereik: BronBereik;
  aantal: number;
  afgewezen: number;
  bron_gewijzigd: boolean;
  onbereikbaar: string | null;
}

export interface InventarisElement {
  id: string;
  klasse: string;
  tekst: string;
  lifecycle: Lifecycle;
  aandacht?: Aandacht;
  jas_subtype?: string;
  eigenaar_iri: string;
  laag_id: string;
  ankers: { bron_iri: string; start: number; eind: number; tekst?: string }[];
  verouderd?: boolean;
  toelichting?: string;
  /** `analyseren` als een analyse-selectie het element dekt, anders `context`. */
  rol: BronRol;
  selecties: string[];
  /** Een anker valt buiten de selecties: gemeld, niet stil verbreed. */
  deels_buiten: boolean;
}

export interface Inventaris {
  werkgebied_id: string;
  revisie: number;
  selecties: InventarisSelectie[];
  elementen: InventarisElement[];
  /** De verworpen elementen: apart, zodat ze niet meegaan in koppelen en tellingen. */
  afgewezen?: InventarisElement[];
  /** De voorstellen die een nieuwe ronde van Lex niet meer maakte (lifecycle `vervangen`): apart, om dezelfde reden. */
  vervangen?: InventarisElement[];
  volledig: boolean;
}

export interface WerkgebiedAuditRegel {
  id: number;
  actor: string;
  actie: string;
  detail: Record<string, unknown>;
  tijdstip: string;
}

// --- Begrippen (spoor D, levering 2) – afgeleid van api/app/begrip_contracts.py en de vormen in
// begrip_store.py ---

export type DefinitieHerkomst = "letterlijk" | "samengesteld" | "geformuleerd";
export type VoorbeeldOordeel = "wel" | "niet" | "onzeker";
/** `waarde` (P28, besluit V1): een waarde of duur die bij het begrip landt, zonder het te dragen. */
export type KoppelRol = "duiding" | "afgeleid" | "definitie" | "waarde" | "context";
export type KoppelBeoordeling = "open" | "akkoord" | "afgewezen";
export type Actualiteit = "actueel" | "gewijzigd" | "verworpen" | "verdwenen";
/** `vervangen` (fase F2): alleen-lezen, opgevolgd door een ander begrip (nieuwe betekenis, combineren). */
export type BegripStatus = "concept" | "geaccordeerd" | "vervangen";

export interface Voorbeeld {
  tekst: string;
  oordeel: VoorbeeldOordeel;
  /** Waarom de stelling wel of niet waar is (B5, plan lessen Termijnen §10). */
  toelichting?: string;
}

/** Het begrip volgens NL-SBB (spoor I1): term, definitie, uitleg, toelichting (`context`) en voorbeelden. */
export interface BegripInhoud {
  naam: string;
  alternatieve_termen: string[];
  /** NL-SBB `skos:scopeNote`; in beeld *Toelichting*. */
  context: string;
  definitie: string;
  /** De api rekent herkomst en `definitie_door`, nooit de client. Oudere begrippen missen `definitie_door`. */
  definitie_herkomst: DefinitieHerkomst | null;
  definitie_door?: "" | "analist" | "lex";
  /** NL-SBB `rdfs:comment`: uitleg in eenvoudige taal. */
  uitleg: string;
  voorbeelden: Voorbeeld[];
  /** V2/V4 (plan lessen Termijnen-bibliotheek): optioneel. Een oudere api stuurt ze niet. */
  waardebereik?: Waardebereik | null;
  klasse_keuze?: { klasse: string; reden: string } | null;
  eigenaar?: string;
  /** B8: per wanneer deze betekenis geldt, en tot en met wanneer (JJJJ-MM-DD); leeg als het niet vastligt. */
  geldig_vanaf?: string;
  geldig_tot?: string;
  /** G6 (K3): het begrip waarvan dit een kenmerk is (een begrip-id), en de voorstellen die de analist afwees. */
  kenmerk_van?: string;
  kenmerk_van_afgewezen?: string[];
  /** G6: bronnen naast de wettekst die de betekenis mee bepalen. */
  interpretatiebronnen?: Interpretatiebron[];
}

/** De soorten interpretatiebron, gelijk aan `InterpretatieSoort` in `api/app/begrip_contracts.py`. */
export const INTERPRETATIE_SOORTEN = ["wetsgeschiedenis", "jurisprudentie", "beleid", "literatuur"] as const;
export type InterpretatieSoort = (typeof INTERPRETATIE_SOORTEN)[number];

export interface Interpretatiebron {
  soort: InterpretatieSoort;
  /** Een ECLI bij jurisprudentie, een Kamerstuk bij wetsgeschiedenis; de api toetst de vorm. */
  vindplaats: string;
  duiding?: string;
  /** Alleen bij jurisprudentie. */
  instantie?: string;
  onherroepelijk?: "ja" | "nee" | "onbekend" | null;
}

/** Een interpretatiebron met de letterlijke passage uit het stuk (G12): de onderbouwing van een lezing van een open punt.
 *  `door` en `op` zet de api. */
export interface GeciteerdeBron extends Interpretatiebron {
  passage: string;
  door?: "lex" | "jurist";
  op?: string;
}

/** De stempel *gevalideerd* op een geaccordeerd begrip (G6, K1): geen status, een revisie wist hem. */
export interface BegripValidatie {
  door: string;
  wanneer: string;
  revisie: number;
  /** De optionele toelichting (sinds 17 dec 2026; wie valideert, zet de api uit de sessie). */
  toelichting?: string;
  /** Alleen bij een validatie van vóór 17 dec 2026: waarmee er gevalideerd werd. */
  waarmee?:
    | { soort: "naspeling"; naspeling_id: string; werkgebied_id?: string; scenario_id?: string; sid?: string;
        scenario?: string; afgerond?: string }
    | { soort: "review"; discipline: string; toelichting: string };
}

/** Een afgeronde naspeling waarin alles klopte en die dit begrip noemt: hiermee kan het gevalideerd worden (K2). */
export interface ValidatieMogelijk {
  naspeling_id: string;
  werkgebied_id: string;
  scenario_id: string;
  sid: string;
  scenario: string;
  afgerond: string;
}

/** Het voorstel voor *kenmerk van* uit een markeringrelatie *is kenmerk van* (K3). */
interface KenmerkVoorstel {
  begrip_id: string;
  naam: string;
  element_id: string;
  via_element_id: string;
}

/** De soorten waarde, gelijk aan `WaardeSoort` in `api/app/waardebereik.py` (boek h.4 klasse 7–10, handleiding §3.5 a;
 *  besluit gebruiker 18 dec 2026: waar of onwaar, getal en tijdstip). */
export const WAARDE_SOORTEN = [
  "waar_onwaar", "datum", "tijdstip", "bedrag", "getal", "aantal", "percentage", "duur", "tekst", "opsomming",
] as const;
export type WaardeSoort = (typeof WAARDE_SOORTEN)[number];

export interface Waardebereik {
  soort: WaardeSoort;
  eenheid?: string;
  decimalen?: number | null;
  minimum?: string;
  maximum?: string;
  waarden?: string[];
  toelichting?: string;
}

/** De klasse van een begrip (V2): afgeleid uit de dragende passages, of gekozen door de analist met een reden. */
export interface BegripKlasse {
  klasse: string;
  afgeleid: string;
  uit_passages: Record<string, number>;
  /** De verdieping van de klasse uit de dragende passages, zoals de soort rechtsbetrekking (B6); leeg als er geen is. */
  subtype?: string;
  gekozen: string;
  reden: string;
}

/** De bewaarde bewijsstand van een passage: zo zag het element eruit toen het gekoppeld werd. */
interface Bewijs {
  tekst: string;
  klasse: string;
  jas_subtype?: string;
  ankers: { bron_iri: string; start: number; eind: number; tekst?: string; bron_hash?: string }[];
  eigenaar_iri: string;
  laag_id: string;
  snapshot_id: string;
  lifecycle: string;
  vindplaats: string;
  element_hash: string;
}

export interface Koppeling {
  id: string;
  begrip_id: string;
  /** Waar deze passage gekoppeld werd: bij een generiek begrip kan dat overal zijn (ADR-006). */
  werkgebied_id?: string;
  element_id: string;
  rol: KoppelRol;
  motivatie: string;
  bewijs: Bewijs;
  beoordeling: KoppelBeoordeling;
  beoordeeld_door: string | null;
  beoordeeld_op: string | null;
  toegevoegd_door: string;
  toegevoegd: string;
  /** Bij het lezen bepaald, tegen het element zoals het nu is. */
  actualiteit: Actualiteit;
  /** Bij `verdwenen`: de annotatie werd verwijderd – wanneer, door wie, en of ze nog in de prullenbak ligt. */
  bron_verwijderd?: import("./annotatiePrullenbak").BronVerwijderd;
  lifecycle_nu: string | null;
  annotatie_beoordeeld: boolean;
  /** Herbeoordeling (fase F1): de analist zag de veranderde passage en het begrip klopt nog. Het
   *  bewijs zelf verandert nooit; de nieuwste bevestiging is de stand waartegen de api rekent. */
  bevestigingen?: KoppelBevestiging[];
  /** Deze koppeling verving een eerdere bij herkoppelen; diens bewijs blijft zo leesbaar. */
  vervangt?: { koppeling_id: string; element_id: string; bewijs: Bewijs; vervangen_op: string | null };
}

/** Het antwoord op een besluit over koppelingen: wat er veranderde, niet de hele kaart (`koppelstand` in de api). */
export interface KoppelStand {
  id: string;
  status: Begrip["status"];
  revisie: number;
  gewijzigd: string;
  geaccordeerd_door: string | null;
  geaccordeerd_op: string | null;
  geaccordeerd_revisie: number | null;
  accorderen: Begrip["accorderen"];
  aandachtspunten: Begrip["aandachtspunten"];
  koppelingen: (Pick<Koppeling, "id" | "element_id" | "rol" | "motivatie" | "beoordeling" | "beoordeeld_door" | "beoordeeld_op"
    | "actualiteit" | "lifecycle_nu" | "annotatie_beoordeeld"> & { bevestigingen: number })[];
}

interface KoppelBevestiging {
  element_hash: string;
  tekst: string;
  klasse: string;
  door: string;
  op: string;
  motivatie: string;
}

// --- Onderhoud van begrippen (spoor D, fase F1) ------------------------------------------------

export type Richting = "steun" | "tegen" | "onbeslist";

export interface BronSignaal {
  bron_iri: string;
  vindplaats: string;
  fragment: string;
  /** `onbekend`: de regeling was niet op te halen – een open punt, geen "ongewijzigd". */
  stand: "ongewijzigd" | "gewijzigd" | "weg" | "onbekend";
  tekst_nu?: string;
  fragment_gelijk?: boolean;
  /** De wet bleef gelijk: alleen de indeling in de graaf veranderde. */
  herindeeld?: boolean;
}

export interface Opvolger {
  element_id: string;
  tekst: string;
  klasse: string;
  lifecycle: string;
  annotatie_beoordeeld: boolean;
  signalen: { richting: Richting; uitleg: string }[];
}

type HerbeoordelingsActie = "herkoppelen" | "bevestigen" | "loskoppelen";

export interface GeraakteKoppeling {
  koppeling_id: string;
  element_id: string;
  rol: KoppelRol;
  actualiteit: Actualiteit;
  redenen: string[];
  toen: Pick<Bewijs, "tekst" | "klasse" | "ankers" | "vindplaats" | "lifecycle" | "snapshot_id" | "eigenaar_iri"> & { jas_subtype?: string };
  bevestigingen: KoppelBevestiging[];
  nu: { tekst: string; klasse: string; jas_subtype: string; ankers: Bewijs["ankers"]; lifecycle: string; verouderd: boolean } | null;
  bron: BronSignaal[];
  opvolgers: Opvolger[];
  opnieuw_annoteren: string[];
  acties: HerbeoordelingsActie[];
}

/** Een generiek begrip dat veranderde sinds dit werkgebied het zag (ADR-006). */
interface GeneriekVeranderd {
  begrip_id: string;
  naam: string;
  revisie: number;
  status: BegripStatus;
  gezien_revisie: number;
  velden: string[];
  opvolger: { begrip_id: string; naam: string; reden: string } | null;
  toen: Record<string, unknown>;
  nu: Record<string, unknown>;
}

export interface Herbeoordelingen {
  werkgebied_id: string;
  /** Een oudere api stuurt het niet. */
  generiek?: GeneriekVeranderd[];
  begrippen: {
    begrip_id: string; naam: string; status: BegripStatus; revisie: number; koppelingen: GeraakteKoppeling[];
    /** Doorwerking (fase F2): vastgelegde relaties waarvan de andere kant veranderde. */
    relaties?: GeraakteRelatie[];
  }[];
  volledig: boolean;
  open_punten: { bron_iri: string; label: string; melding: string }[];
}

interface GeraakteRelatie {
  relatie_id: string;
  type: RelatieType;
  ander: { begrip_id: string; naam: string };
  reden: string;
}

// --- Begripsrelaties (spoor D, fase F2) ---------------------------------------------------------

export type RelatieType = "kwalificatie" | "inclusie" | "uitsluiting" | "hierarchie" | "verwant" | "opvolging";

export interface BegripRelatie {
  id: string;
  van_begrip: string;
  naar_begrip: string;
  van_naam: string;
  naar_naam: string;
  type: RelatieType;
  herkomst: "lex" | "analist" | "systeem";
  beoordeling: "akkoord" | "afgewezen" | "voorgesteld";
  toelichting: string;
  bewijs: {
    run_id?: string; kandidaat_id?: string; aandacht?: "groen" | "geel"; uitleg?: string[];
    van?: { element_id: string; tekst: string; vindplaats: string } | null;
    naar?: { element_id: string; tekst: string; vindplaats: string } | null;
    soort?: string; vorige_status?: string;
    /** Een vastgelegde relatie die later is afgewezen: waarom, door wie, en wie haar eerder vastlegde. */
    afwijzing?: { reden: string; door: string; op: string; was_door?: string; was_op?: string };
  };
  door?: string;
  op?: string;
  /** Een kant veranderde sinds het vastleggen (doorwerking). */
  veranderd?: boolean;
}

export interface RelatiesAntwoord {
  relaties: BegripRelatie[];
  voorstellen: BegripRelatie[];
}

export type DekkingStand = "te_verwerken" | "voorstel" | "gekoppeld" | "bij_drager" | "buiten_behandeling";

export interface DekkingElement {
  element_id: string;
  tekst: string;
  klasse: string;
  rol: BronRol;
  stand: DekkingStand;
  /** Wat de methode van deze klasse verwacht (skill `begripverwachting.json`). Een oudere api stuurt het niet. */
  verwacht?: Verwachting;
  /** Geen relatie (ADR-011) en zelf geen centrale klasse: hoort dit element bij de analyse? */
  zonder_samenhang?: boolean;
  begrippen: { begrip_id: string; naam: string; rol: KoppelRol }[];
  /** Twee maten (P28, V2): het element draagt een geaccordeerd begrip. Een oudere api stuurt het niet. */
  begrip_af?: boolean;
  /** De klasse mag als waarde bij een begrip landen (skill `ook_waarde`). */
  kan_waarde?: boolean;
  /** Wat een afleidingsregel afleidt (`AnnotatieElement.afleidt`); leeg of afwezig = nog niet benoemd. */
  afleidt?: string;
  /** Akkoord of aangepast door een jurist; alleen daarop maak je een begrip. Een oudere api stuurt het niet. */
  beoordeeld?: boolean;
  buiten_behandeling: { reden: string; door: string; op: string } | null;
  nieuw_sinds_run: boolean;
}

interface DekkingKlasse {
  klasse: string;
  verwacht: Verwachting;
  totalen: Record<DekkingStand, number>;
  totaal: number;
  kan_waarde?: boolean;
  geland?: number;
  begrip_af?: number;
}

export interface Dekking {
  werkgebied_id: string;
  totalen: Record<DekkingStand, number>;
  totaal: number;
  /** De totalen per klasse, in JAS-volgorde. Een oudere api stuurt het niet. */
  per_klasse?: DekkingKlasse[];
  /** Twee maten (P28, V2): hoeveel elementen ergens landen, en hoeveel een geaccordeerd begrip dragen. */
  geland?: number;
  begrip_af?: number;
  /** De dragende begrippen van het werkgebied, en hoeveel daarvan geaccordeerd. */
  begrippen?: { totaal: number; af: number };
  zonder_samenhang?: number;
  nieuw_sinds_run: number;
  laatste_run: string | null;
  elementen: DekkingElement[];
  volledig: boolean;
}

interface Poort {
  mag: boolean;
  redenen: string[];
}

interface BegripBasis {
  /** De ene status op het scherm, met de reden als er iets te doen is (`lib/status.ts`); de api bepaalt hem. */
  stand?: import("./status").Stand;
  /** V2; een oudere api stuurt het niet. */
  klasse?: BegripKlasse;
  /** `generiek` staat boven de werkgebieden (ADR-006); `werkgebied_id` is dan leeg. Een oudere api stuurt het niet. */
  kader?: "generiek" | "werkgebied";
  ontstaan_in?: string | null;
  id: string;
  iri: string;
  werkgebied_id: string;
  kader_iri: string;
  status: BegripStatus;
  revisie: number;
  inhoud: BegripInhoud;
  aangemaakt_door: string;
  aangemaakt: string;
  gewijzigd: string;
  geaccordeerd_door: string | null;
  geaccordeerd_op: string | null;
  geaccordeerd_revisie: number | null;
  accorderen: Poort;
  aandachtspunten: string[];
  /** Opvolging (fase F2). Een oudere api laat ze weg. */
  vervangen_door?: BegripVerwijzing | null;
  vervangt?: BegripVerwijzing[];
  /** G6: de stempel *gevalideerd*, alleen op een geaccordeerd begrip. Een oudere api laat het weg. */
  validatie?: BegripValidatie | null;
}

interface BegripVerwijzing {
  begrip_id: string;
  naam: string;
  reden: string;
}

interface BegripGebruik {
  werkgebied_id: string;
  naam: string;
  gezien_revisie: number;
  passages: number;
}

export interface Begrip extends BegripBasis {
  koppelingen: Koppeling[];
  /** Waar een generiek begrip gebruikt wordt; alleen op zijn eigen route. */
  gebruik?: BegripGebruik[];
  /** Waarop de huidige definitie rust (spoor M), afgeleid door de api uit het voorstel of de groep die
   *  haar leverde; `null` bij een eigen of aangepaste definitie. Een oudere api laat het weg. */
  definitie_onderbouwing?: DefinitieOnderbouwing | null;
  /** G6: de naam bij `inhoud.kenmerk_van`, het voorstel uit de markeringrelatie en de naspelingen om mee te valideren. */
  kenmerk_van?: { begrip_id: string; naam: string } | null;
  kenmerk_van_voorstellen?: KenmerkVoorstel[];
  validatie_mogelijk?: ValidatieMogelijk[];
}

/** Afgeleid van `api/app/begrip_store.py:definitie_onderbouwing`. */
export interface DefinitieOnderbouwing {
  /** De analist paste de definitie aan: dit is waar Lex mee begon, niet wat de tekst van nu draagt. */
  aangepast?: boolean;
  herkomst: string;
  definitie_bron_iri: string;
  definitie_vindplaats: string;
  fragmenten: { bron_iri: string; start: number; eind: number; tekst: string; rol: string }[];
  duiding: Duiding | null;
  onderzoek_id: string;
  /** Een kaartvoorstel van Lex… */
  voorstel_id?: string;
  actie?: string;
  /** …of een betekenisgroep van de keten (overnemen of akkoord). */
  groep_id?: string;
  run_id?: string;
}

export interface BegripSamenvatting extends BegripBasis {
  aantal_koppelingen: number;
  /** V11: het begrip benoemt een afleidingsregel ("bepalen …") en staat in de lijst bij de regels. */
  regelbegrip?: boolean;
  element_ids: string[];
}

export interface BegrippenLijst {
  kader_iri: string;
  begrippen: BegripSamenvatting[];
  /** Per element het begrip dat het primair aanduidt. */
  primair: Record<string, { begrip_id: string; naam: string }>;
  /** Hoeveel geaccordeerde generieke begrippen dit werkgebied nog kan gaan gebruiken; bij nul geen *Generiek begrip
   *  gebruiken*. */
  generiek_te_gebruiken?: number;
}

export interface BegripRevisie {
  revisie: number;
  actie: string;
  detail: Record<string, unknown>;
  status: BegripStatus;
  inhoud: BegripInhoud;
  actor: string;
  tijdstip: string;
}

// --- Voorstellen van Lex (spoor D, levering 3a) – afgeleid van api/app/begrippen_run_contracts.py
// en de vormen in begrippen_run_store.py ---

type BegrippenRunStatus = "wacht" | "loopt" | "klaar" | "mislukt";
export type GroepBesluit = "open" | "overgenomen" | "gekoppeld" | "afgewezen" | "geparkeerd";

export interface Passage {
  element_id: string;
  tekst: string;
  jas_klasse: string;
  /** De stand van de annotatie bij de run (het manifest). */
  review_status: string;
  bron_iri: string;
  vindplaats: string;
  /** De stand van de annotatie nú (fase D); ontbreekt bij een verdwenen element. */
  lifecycle?: string;
  annotatie_beoordeeld?: boolean;
}



interface Relatie {
  kandidaat_id: string;
  hypothese: "zelfde_betekenis" | "kwalificatie" | "inclusie" | "uitsluiting" | "hierarchie" | string;
  van: string;
  naar: string;
  aandacht: "groen" | "geel";
  uitleg: string[];
}

export interface TwijfelVraag {
  kandidaat_id: string;
  van: string;
  naar: string;
  regel: string;
  uitleg: string[];
}

export interface BegrippenRun {
  id: string;
  werkgebied_id: string;
  manifest_id: string;
  status: BegrippenRunStatus;
  reden: string;
  overgeslagen: { element_id: string; tekst: string; reden: string }[];
  aantal_formuleringen: number;
  uitkomst: { groep_ids: string[]; relaties: Relatie[]; vragen: TwijfelVraag[]; meting: Record<string, unknown> } | null;
  vragen_besluiten: Record<string, { antwoord: "samen" | "apart"; door: string; op: string }>;
  gestart_door: string;
  gestart: string;
  gewijzigd: string;
  /** Alleen bij `laatste`: geeft het werkgebied nu een ander manifest? `null` = onbekend (graaf weg). */
  verouderd?: boolean | null;
}

// --- De verdieping (fase C) – afgeleid van api/app/begrippen_run_contracts.py ----------------------

export type ModelOordeelSoort = "zelfde_betekenis" | "verwant_ander_begrip" | "betekenisverschil" | "onbeslist";

/** Het advies van Lex bij een twijfelvraag; de jurist beslist. */
interface ModelOordeel {
  kandidaat_id: string;
  oordeel: ModelOordeelSoort;
  motivatie: string;
  /** Waarom er geen bruikbaar oordeel is (een code), anders leeg. */
  reden: string;
}

/** Een letterlijk stuk brontekst waar een definitie op rust. */
export interface KaartFragment {
  id: string;
  bron_iri: string;
  start: number;
  eind: number;
  tekst: string;
}

/** De concept-kaart bij een groep: een voorstel, nooit een begrip. */
export interface ConceptKaart {
  groep_id: string;
  naam: string;
  alternatieve_termen: string[];
  context: string;
  definitie: string;
  herkomst: DefinitieHerkomst | null;
  definitie_bron_iri: string;
  definitie_vindplaats: string;
  fragmenten: KaartFragment[];
  motivatie: string;
  aandacht: "groen" | "geel";
  /** Codes uit graph-qa `toetsen.TEKST`; de werkplek zet ze om (`AANDACHTSPUNT`). */
  aandachtspunten: string[];
}

export interface Hergebruik {
  begrip_id: string;
  naam: string;
  generiek: boolean;
  status: string;
  aandacht: "groen" | "geel";
  reden: string;
}

export interface Betekenisgroep {
  id: string;
  aandacht: "groen" | "geel";
  /** Wie de groep vormde: de beslistabel, of een oordeel van Lex (fase C; altijd geel). */
  door?: "regel" | "model";
  /** De concept-kaart van de verdieping (fase C); `null` zolang er niet is meegedacht. */
  kaart?: ConceptKaart | null;
  voorstel: {
    naam: string; definitie?: string; definitie_bron_iri?: string; definitie_vindplaats?: string;
    /** De operator uit de uitdrukkingstabel (bundel 2): het voorstel is een generiek operatorbegrip. */
    operator?: string | null;
    generiek?: boolean;
    /** Element-id's van waarden die bij dit begrip landen met de rol `waarde`. */
    waarden?: string[];
  };
  uitleg: string[];
  conflicten: string[];
  besluit: GroepBesluit;
  reden: string;
  begrip_id: string | null;
  besloten_door: string | null;
  /** De leden die nog geen begrip werden; na splitsen blijft de groep open met de rest. */
  leden: Passage[];
  /** Hoeveel leden al een begrip werden (splitsen, fase D). */
  afgehandeld?: number;
  lijkt_op: { begrip_id: string; naam: string; gedeeld: string[]; generiek?: boolean }[];
  /** Een bestaand begrip met dezelfde naam: het voorstel wordt koppelen (api `_hergebruik`). Groen bij dezelfde
   *  klasse zonder tegenbewijs, anders geel met de reden. */
  hergebruik?: Hergebruik | null;
  /** De waarden die bij het akkoord of koppelen landen met de rol `waarde`. */
  waarden?: Passage[];
  /** Wat de poort na een akkoord nog zou tegenhouden (alleen bij een open of geparkeerde groep). */
  poort_vooraf?: Poort | null;
}

/** Wat de jurist bij een akkoord anders wil dan het voorstel (api `Aanpassing`). */
export interface Aanpassing {
  definitie?: string;
  context?: string;
  alternatieve_termen?: string[];
}

/** `POST …/groepen/akkoord` (fase D). */
export interface AkkoordInvoer {
  groep_ids: string[];
  naam: string;
  element_ids?: string[];
  met_definitie?: boolean;
  aanpassing?: Aanpassing;
  definitie_van?: string;
  kandidaat_id?: string;
  /** Spoor H4: alle twijfelvragen tussen de gekozen groepen in één keer "samen". */
  kandidaat_ids?: string[];
  /** Waarom de jurist accordeert (optioneel). Accorderen gebeurt als de poort het toelaat. */
  reden?: string;
}

export interface AkkoordAntwoord {
  begrip: Begrip;
  geaccordeerd: boolean;
  poort: Poort;
}

// --- Bronnen vinden met Lex (spoor D, fase A) – afgeleid van api/app/bronnen_run_contracts.py ---

export type BronMethode = "overzicht" | "deelvraag" | "verwijzing_uit" | "verwijzing_in" | "definitie" | "opschrift" | "lid_verwijzing" | "beleidsregel" | "artikelleden" | "opbouw" | "gelijkenis" | "grondslag"
  /** Zelf genoemd door de analist bij één deelvraag (4 nov 2026). */
  | "genoemd";
export type KandidaatRol = "kern" | "afhankelijkheid" | "aanverwant";
type KandidaatStatus = "voorgesteld" | "opgenomen" | "uitgesloten";

/** Waarom één methode deze bepaling vond. `detail` per methode: verwijzingen `{anker, functie}`,
 *  definitie `{begrip}`, overzicht `{onderwerp}`, opbouw `{deel}`, gelijkenis `{score}`, grondslag
 *  `{zoekvraag, gebeurtenis, signaal, zin, kop?}`, genoemd `{deelvraag_id, tekst, door}`, opschrift `{opschrift, kop}`. */
export interface KandidaatBewijs {
  methode: BronMethode;
  vanuit: string;
  detail: { anker?: string; functie?: string; begrip?: string; onderwerp?: string; deel?: string; score?: string;
    deelvraag_id?: string; vraag?: string; zoekvraag?: string; gebeurtenis?: string; signaal?: string; zin?: string;
    kop?: string; tekst?: string; door?: string; opschrift?: string; richting?: string; grond?: string; beleidsregel?: string };
}

export interface BronKandidaat {
  id: string;
  bron_iri: string;
  label: string;
  bwb_id: string;
  rol: KandidaatRol;
  bewijs: KandidaatBewijs[];
  status: KandidaatStatus;
  reden: string;
  run_id: string;
  /** Een open voorstel dat de laatste zoekopdracht niet meer vond (het dossier of de selectie veranderde): de
   *  bronselectie toont het niet meer. Een besluit vervalt nooit. */
  vervallen: boolean;
  /** Intussen met de hand opgenomen: geen open voorstel meer. */
  in_selectie: boolean;
  besloten_door: string | null;
  besloten_op: string | null;
}

export interface BronnenRun {
  id: string;
  werkgebied_id: string;
  invoer_id: string;
  status: "wacht" | "loopt" | "klaar" | "mislukt";
  reden: string;
  meting: Partial<Record<BronMethode, { aantal: number; volledig: boolean; ms?: number }>> | null;
  aantal_kern: number;
  gestart: string;
  /** Alleen bij `laatste`: veranderde de selectie of de analysevraag sinds deze run? */
  verouderd?: boolean;
}

export interface KandidatenAntwoord {
  run: BronnenRun | null;
  kandidaten: BronKandidaat[];
}

export interface GroepenAntwoord {
  run: BegrippenRun | null;
  groepen: Betekenisgroep[];
  /** De passages die twijfelvragen en relaties noemen, ook buiten een groep. */
  passages: Record<string, Passage>;
  /** Na de verdieping (fase C): de vragen die open blijven en het advies van Lex per vraag. */
  verdieping?: { vragen_open: string[]; oordelen: Record<string, ModelOordeel>; model: string; op?: string } | null;
}

// --- Lex naast de kaart (spoor D, fase E) ------------------------------------------------------

type KaartActie = "brondefinitie" | "scherper" | "uitleg" | "toelichting" | "betekenisverschil" | "voorbeelden" | "interpretatie"
  | "waardebereik";
/** `context` is het veld toelichting (NL-SBB `skos:scopeNote`); `interpretatie` is één bron voor `interpretatiebronnen` (G12);
 *  `waardebereik` het waardebereik van een variabele of parameter. */
export type KaartVeld = "definitie" | "uitleg" | "context" | "voorbeelden" | "interpretatie" | "waardebereik";
export type VindplaatsSoort = "" | "werkgebied" | "regeling" | "definitieverwijzing" | "elders";

/** Een definitie zoals Lex haar voorstelt (`api/app/begrip_voorstel_contracts.DefinitieWaarde`). */
export interface DefinitieWaarde {
  definitie: string;
  herkomst: DefinitieHerkomst;
  fragmenten: KaartFragment[];
  definitie_bron_iri: string;
  definitie_vindplaats: string;
  vindplaats_soort: VindplaatsSoort;
  /** Hoe Lex het begrip duidt (spoor M): een interpretatie bij het voorstel, geen besluit. */
  duiding?: Duiding;
}

export interface Duiding {
  soort: "begrip" | "berekeningsresultaat" | "afleidingsregel" | "toepassingsgeval";
  bereik: "algemeen" | "specifiek";
  voorkeursterm: string;
  ontbreekt: string;
}

/** De waarde van een voorstel voor uitleg, toelichting of een voorbeeld. */
export interface TekstWaarde {
  tekst: string;
  fragmenten: KaartFragment[];
  oordeel?: VoorbeeldOordeel;
  vergelijking?: "zelfde_betekenis" | "verwant" | "verschil" | "onbeslist";
  /** Bij een voorbeeld (spoor M): wat voor voorbeeld, waarop het toetst en welk kenmerk. */
  soort_voorbeeld?: "positief" | "tegenvoorbeeld" | "grensgeval" | "afwijkend";
  toetst?: "begrip" | "scenario" | "voorwaarde" | "rechtsgevolg";
  kenmerk?: string;
}

/** Een voorstel `interpretatie` (G12, plan methode-gaten fase 5): de bron zoals ze het begrip in gaat, en de letterlijke
 *  passage uit het stuk dat Lex las (die blijft bij het voorstel). */
export interface InterpretatieWaarde {
  bron: Interpretatiebron;
  passage: string;
  fragmenten?: KaartFragment[];
}

/** Een voorstel `waardebereik` (vraag gebruiker 17 dec 2026): het waardebereik zoals Lex het uit de passages las. */
export interface WaardebereikWaarde {
  waardebereik: Waardebereik;
  fragmenten?: KaartFragment[];
}

export interface KaartVoorstel {
  id: string;
  begrip_id: string;
  run_id: string;
  actie: KaartActie;
  veld: KaartVeld;
  volgorde: number;
  /** Waarop het voorstel rust. Met `voorstel_id` (B-6) is de definitie een open definitievoorstel van Lex, niet de
   *  bewaarde: *Werk het begrip volledig uit* in één beurt. */
  basis: { revisie: number; definitie: string; definitie_herkomst: DefinitieHerkomst | null; voorstel_id?: string };
  waarde: DefinitieWaarde | TekstWaarde | InterpretatieWaarde | WaardebereikWaarde;
  motivatie: string;
  aandacht: "groen" | "geel";
  aandachtspunten: string[];
  door: { bron: "model" | "graaf"; model: string; promptversie: string;
    /** Spoor M: wat Lex naast de passages onderzocht. */
    onderzoek?: { onderzocht: number; ontbrekend: string[]; vragen: number } };
  status: "open" | "overgenomen" | "aangepast" | "afgewezen";
  reden: string;
  besloten_door: string | null;
  besloten_op: string | null;
  begrip_revisie: number | null;
  gemaakt: string;
  /** Bij een open definitievoorstel: is de definitie veranderd sinds Lex het voorstelde? Bij een voorstel op een
   *  voorgestelde definitie (B-6): nam de analist die definitie niet, of anders, over? */
  verouderd?: boolean;
  /** B-6: het definitievoorstel waarop dit rust, en of het nog open is (dan wacht dit voorstel erop). */
  op_voorstel?: { id: string; status: KaartVoorstel["status"] | "" };
  wacht_op_definitie?: boolean;
  nu?: { definitie: string; definitie_herkomst: DefinitieHerkomst | null };
}

interface KaartRun {
  id: string;
  begrip_id: string;
  actie: KaartActie;
  status: "wacht" | "loopt" | "klaar" | "mislukt";
  melding: string;
  reden: string;
  basis_revisie: number;
  ander_begrip_id: string | null;
  gestart_door: string;
  gestart: string;
  gewijzigd: string;
}

export interface KaartVoorstellenAntwoord {
  voorstellen: KaartVoorstel[];
  /** Per actie de laatste run. */
  runs: Partial<Record<KaartActie, KaartRun>>;
  schatting?: Partial<Record<KaartActie, { tokens: number; basis: number }>>;
  budget?: { resterend: number; budget: number; actief: boolean; geblokkeerd: boolean };
}

// --- Lex werkt een regel uit (ADR-021 bijlage B) ------------------------------------------------

/** De acties van een kaartrun op een regel; `regel` levert het blok `gevallen`. */
export type RegelKaartActie = "regel" | "uitleg" | "toelichting" | "interpretatie" | "voorbeelden";
/** De blokken van de regelpagina waaronder een voorstel van Lex staat. */
export type RegelKaartBlok = "gevallen" | "uitleg" | "toelichting" | "interpretatie" | "voorbeelden";

/** Eén rij van de voorbeeldtabel zoals Lex hem voorstelt: overnemen voegt hem toe met oordeel `open`. */
export interface RegelVoorbeeldVoorstel {
  waarden: { begrip_id: string; waarde: string }[];
  uitvoer: string;
  toelichting: string;
}

/** Een voorstel van Lex voor één blok van een regel (bijlage B, `Voorstel (GET)`). `waarde` draagt het veld van het blok:
 *  `{gevallen}`, `{tekst}` bij uitleg en toelichting, `{bron, passage}` bij `interpretatie`, `{voorbeeld}` bij
 *  `voorbeelden` (`lib/regelKaartVoorstel.ts` leest ook de kale vorm). `basis` is wat er toen stond: de gevallen van de
 *  regel, de tekst (alleen uitleg en toelichting) en bij een voorstel op voorgestelde gevallen die gevallen (`op_gevallen`). */
export interface RegelKaartVoorstel {
  id: string;
  regel_id: string;
  run_id: string;
  actie: RegelKaartActie;
  blok: RegelKaartBlok;
  volgorde: number;
  basis: { revisie: number; gevallen?: unknown[]; tekst?: string; voorstel_id?: string | null; op_gevallen?: unknown[] };
  waarde: unknown;
  motivatie: string;
  aandacht: "groen" | "geel";
  aandachtspunten: string[];
  /** `vervallen`: niet meer open, zonder besluit van de jurist (ADR-021 bijlage B); de werkplek toont alleen `open`. */
  status: "open" | "overgenomen" | "aangepast" | "afgewezen" | "vervallen";
  verouderd?: boolean;
  wacht_op_regel?: boolean;
  /** Bij een voorstel op voorgestelde gevallen: dat voorstel en zijn status. */
  op_voorstel?: { id: string; status: string } | null;
  /** Bij gevallen: de zin zoals de api hem maakt. */
  regeltekst?: RegelTekst;
  /** Bij gevallen: de poort als het voorstel overgenomen was. */
  poort?: { mag: boolean; redenen: { code: string; melding: string }[] };
  /** Bij een voorbeeld: wat code rekent. */
  voorspelling?: { uitvoer: string; kan: boolean; reden: string };
  reden: string;
  besloten_door: string | null;
  besloten_op: string | null;
  regel_revisie: number | null;
  gemaakt: string;
}

/** Een kaartrun op een regel: per actie de laatste. */
export interface RegelKaartRun {
  id: string;
  actie: RegelKaartActie;
  status: "wacht" | "loopt" | "klaar" | "mislukt";
  melding?: string;
  reden?: string;
}

export interface RegelKaartVoorstellenAntwoord {
  voorstellen: RegelKaartVoorstel[];
  budget?: { resterend: number; budget: number; actief: boolean; geblokkeerd: boolean };
  runs?: Partial<Record<RegelKaartActie, RegelKaartRun>> | RegelKaartRun[];
}

/** Eén versie van een artefact (api `artefact_versies`): de stand direct na een beurt van Lex, met haar plek tussen
 *  de andere versies van hetzelfde object. `inhoud` is wat de leesfuncties van de api toen gaven, per soort:
 *  werkgebied `{werkgebied, bronselectie}`, deelvraag `{werkgebied, deelvraag, bronselectie}`, bronselectie
 *  `{bronselectie}`, begrip `{begrip, relaties}`, begrippen `{groepen}`, annotatie `{weergave}`. */
export interface ArtefactVersie {
  id: string;
  soort: string;
  sleutel: string;
  inhoud: Record<string, unknown>;
  gemaakt: string;
  nr: number;
  totaal: number;
  vorige: string | null;
  volgende: string | null;
}
