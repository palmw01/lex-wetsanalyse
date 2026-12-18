// Rekenkern van de werkgebiedpagina's (spoor D, levering 1): labels, foutherkenning, de invoer van
// een bepaling en de indeling van de inventaris. Puur, zodat vitest (node-env) het kan toetsen.

import { aantal } from "./aantal";
import { BEOORDEELD_LIFECYCLES } from "./annotatie";
import { herkomstVan } from "./herkomst";
import { isApiError } from "./api";
import { TYPE_LABEL } from "./begripRelaties";
import { revisieZin } from "./begrippen";
import type { GraafModel } from "./graaf/model";
import { jasVolgorde, klasseLabel } from "./jas";
import type {
  BronBereik,
  BronRol,
  Toestanden,
  InventarisElement,
  InventarisSelectie,
  RelatieType,
  WerkgebiedAuditRegel,
  WerkgebiedStatus,
} from "./types";

export const STATUS_LABEL: Record<WerkgebiedStatus, string> = {
  in_voorbereiding: "In voorbereiding",
  actief: "Actief",
  afgerond: "Afgerond",
};

/** Startactiviteit a van de Leidraad (§2.2): aanleiding, context en doel. De aanleiding en het doel hebben ook een code
 *  uit een vaste lijst (`aanleiding_code`, `doel_codes`); de tekst licht die toe. Ze staan in het blok
 *  *Startactiviteiten*, samen met b (projecttypologie) en c (de activiteiten), en niet in de analyseopdracht. */
const STARTACTIVITEIT_A_VELDEN = [
  { veld: "aanleiding", label: "Aanleiding" },
  { veld: "context", label: "Context" },
  { veld: "doel", label: "Doel" },
] as const;

/** Activiteit 1 van de Handleiding (§3.3.2): de analysevraag (1a, die ook het werkgebied afbakent), de
 *  praktijkvoorbeelden (1b), de afbakening en de gebeurtenis (1e). De kaart *Analyseopdracht* en haar formulier. */
export const ANALYSEOPDRACHT_VELDEN = [
  { veld: "analysevraag", label: "Analysevraag" },
  { veld: "praktijkvoorbeeld", label: "Praktijkvoorbeeld" },
  { veld: "afbakening", label: "Afbakening" },
  { veld: "gebeurtenis", label: "Gebeurtenis" },
] as const;

/** Het hele dossier in de volgorde van de methode: startactiviteit a, dan activiteit 1 (spoor F, F2). Voor de
 *  samenvatting naast het gesprek en de Markdown; op de pagina staan de twee delen elk in hun eigen blok. */
export const DOSSIER_VELDEN = [...STARTACTIVITEIT_A_VELDEN, ...ANALYSEOPDRACHT_VELDEN] as const;

/** Wat een dossierveld vraagt, in de woorden van de vraagkaarten. */
export const DOSSIER_HINT: Partial<Record<(typeof DOSSIER_VELDEN)[number]["veld"], string>> = {
  aanleiding: "waarom we analyseren",
  context: "de situatie eromheen",
  doel: "wat de analyse moet opleveren",
  praktijkvoorbeeld: "hoe een burger of bedrijf het doorloopt",
  gebeurtenis: "de handeling in de term van de wet, zoals kwijtschelding of verrekening",
};

export type DossierVeld = (typeof DOSSIER_VELDEN)[number]["veld"];

/** Eén regeling in het dossier: uit het zoekbereik (waarin Lex de bronnen zoekt), of alleen uit de bronselectie. */
export interface DossierRegeling { bwb_id: string; label: string; herkomst: "zoekbereik" | "bronselectie" }

/** De regelingen van het dossier: eerst het zoekbereik, dan de regelingen waaruit de bronselectie bronnen heeft die
 *  niet in het zoekbereik staan, elk één keer. Alleen het zoekbereik tonen zei "Nog geen regelingen" bij een
 *  werkgebied met 22 bronnen uit zes regelingen (melding gebruiker 9 dec 2026). De naam komt uit het label van de bron
 *  (`herkomstVan`), anders het BWB-id. */
export function dossierRegelingen(wg: {
  regelingen?: { bwb_id: string; label: string }[];
  bronnen?: { bwb_id: string; bron_iri: string; label: string }[];
}): DossierRegeling[] {
  const uit: DossierRegeling[] = (wg.regelingen ?? []).map((r) => ({ bwb_id: r.bwb_id, label: r.label || r.bwb_id, herkomst: "zoekbereik" }));
  const gezien = new Set(uit.map((r) => r.bwb_id));
  for (const b of wg.bronnen ?? []) {
    const h = herkomstVan({ iri: b.bron_iri, label: b.label });
    const id = b.bwb_id || h.bwb_id;
    const naam = h.regeling && h.regeling !== id ? h.regeling : "";
    if (!id) continue;
    if (gezien.has(id)) {
      // Een eerdere bron gaf alleen het id ("Artikel 9" zonder regeling): neem de naam van deze over.
      const eerder = uit.find((r) => r.bwb_id === id && r.herkomst === "bronselectie" && r.label === id);
      if (eerder && naam) eerder.label = naam;
      continue;
    }
    gezien.add(id);
    uit.push({ bwb_id: id, label: naam || id, herkomst: "bronselectie" });
  }
  return uit;
}

/** Staat er iets in dit dossierveld? Bij het praktijkvoorbeeld telt de lijst. */
export function dossierGevuld(wg: { praktijkvoorbeelden?: { tekst: string }[] } & Partial<Record<DossierVeld, string>>, veld: DossierVeld): boolean {
  return veld === "praktijkvoorbeeld" ? praktijkvoorbeeldenVan(wg).length > 0 : !!(wg[veld] ?? "").trim();
}

/** De praktijkvoorbeelden van een werkgebied (G7), van gangbaar naar zeldzaam; een oudere api kent alleen het ene veld. */
export function praktijkvoorbeeldenVan(wg: { praktijkvoorbeeld?: string; praktijkvoorbeelden?: { tekst: string }[] }): string[] {
  if (wg.praktijkvoorbeelden?.length) return wg.praktijkvoorbeelden.map((v) => v.tekst);
  return wg.praktijkvoorbeeld?.trim() ? [wg.praktijkvoorbeeld] : [];
}

/** Het hele werkgebied als één bestand (api `werkgebied_export`): één vaste inhoud, op de stand van nu. De PDF en
 *  hetzelfde rapport als JSON zijn de enige exports van Lex (besluit gebruiker 9 dec 2026): geen Markdown, geen export
 *  per artefact. */
export const WERKGEBIED_EXPORT_FORMATEN = [
  { formaat: "pdf" as const, label: "PDF", uitleg: "dossier, bronnen met wettekst, annotaties en begrippen" },
  { formaat: "json" as const, label: "JSON", uitleg: "hetzelfde rapport, machineleesbaar, met schema (v2)" },
];

export const ROL_LABEL: Record<BronRol, string> = {
  analyseren: "Analyseren",
  context: "Contextbron",
};

/** Iemand anders wijzigde het werkgebied tussendoor (412 met `revisie_conflict`). */
export function isRevisieConflict(e: unknown): boolean {
  return isApiError(e) && e.status === 412 && e.data?.fout === "revisie_conflict";
}

/** De bron staat er al, met een andere rol of een ander bereik (409 `al_opgenomen`). */
export function isAlOpgenomen(e: unknown): boolean {
  return isApiError(e) && e.status === 409 && e.data?.fout === "al_opgenomen";
}

/** De vormen die de BFF onder `/v1/werkgebieden/` doorlaat – geen generieke proxy. `pad` begint met
 *  het werkgebied-id: `[id, ...rest]`. */
/** Wat de werkplek mag op `/v1/begrippen/...`: het generieke kader en één generiek begrip (ADR-006). `verifieer` is van
 *  graph-qa. */
export function isGeneriekRoute(pad: readonly string[]): boolean {
  const [a, b] = pad;
  if (!a || a === "verifieer" || (pad.length > 2 && b !== "voorstellen")) return false;
  if (a === "export" || a === "conformiteit") return pad.length === 1;
  // De voorstellen van Lex (ADR-006): lezen, en overnemen of afwijzen op de eigen route.
  if (b === "voorstellen") return pad.length === 2 || (pad.length === 4 && ["overnemen", "afwijzen"].includes(pad[3]));
  return pad.length === 1 || ["accorderen", "heropenen", "valideren", "revisies", "nieuwe-betekenis"].includes(b);
}


// ── De allowlist van de werkgebiedroutes ────────────────────────────────────────────────────────────────────────────
// Dit blok staat op zichzelf (geen imports): `tests/poort/test_routecontract.py` knipt het van deze kop tot het einde van
// `isWerkgebiedRoute` uit de bron en draait het tegen elke aanroep van de client.

/** Een regel over een pad onder `/v1/werkgebieden/<id>/<deel>/…`: `a`, `b` en `c` zijn de segmenten na het deel. */
type RouteRegel = (pad: readonly string[]) => boolean;

/** Alleen het deel zelf (`<id>/<deel>`). */
const alleenDeel: RouteRegel = (pad) => pad.length === 2;

const isEen = (waarde: string | undefined, ...opties: string[]) => waarde !== undefined && opties.includes(waarde);

// Relaties (fase F2): lezen en vastleggen, één relatie weghalen, bevestigen of afwijzen, een voorstel afwijzen.
const relatieRoute: RouteRegel = (pad) => {
  const [, , a, b, c] = pad;
  if (pad.length <= 3) return true;
  if (pad.length === 4) return b === "bevestigen" || (b === "afwijzen" && a !== "voorstellen");
  return pad.length === 5 && a === "voorstellen" && !!b && c === "afwijzen";
};

// Voorstellen van Lex. Een run maken, `loopt`, `uitkomst` en `mislukt` zijn van graph-qa (de
// begrippen-agent, die je in het gesprek vraagt): die laat de werkplek nooit door.
const begrippenRunRoute: RouteRegel = (pad) => {
  const [, , a, b, c] = pad;
  if (pad.length === 3) return !!a;                                   // `laatste` of één run (lezen)
  return pad.length === 5 && b === "vragen" && !!c;                   // een twijfelvraag beantwoorden
};

// De bronselectie per deelvraag (spoor J): het overzicht lezen en een besluit over één kandidaat bij één
// deelvraag. De stand van een deelvraag zet Lex in het gesprek, en een bepaling toevoegen is een suggestie bij Lex.
const bronselectieRoute: RouteRegel = (pad) => {
  const [, , a, b, c] = pad;
  if (pad.length === 2) return true;
  return pad.length === 5 && !!a && b === "kandidaten" && !!c;
};

// Afleidingsregels (ADR-021 bijlage A): de lijst (en maken), de keten (`hierarchie`), één regel (lezen, wijzigen per
// blok, verwijderen), zijn revisies en besluiten, zijn passages en zijn poort, het oordeel over een voorbeeld, en de
// voorstellen van Lex per blok (bijlage B).
const regelRoute: RouteRegel = (pad) => {
  const [, , , b, c, d] = pad;
  if (pad.length <= 3) return true;
  // De voorstelkaartjes van Lex (ADR-021 §7): *Regel maken*, *Niet nu* en *Begrip maken* (het uitvoerbegrip).
  if (pad[2] === "voorstellen") return pad.length === 5 && !!b && isEen(c, "overnemen", "afwijzen", "uitvoerbegrip");
  if (pad.length === 4) return isEen(b, "accorderen", "heropenen", "afwijzen", "revisies", "passages", "poort", "voorbeelden",
    "nieuwe-versie", "kaart-voorstellen");
  // Lex werkt de regel uit (bijlage B): voorstellen per blok lezen en besluiten. Een kaartrun en zijn levensloop zijn van
  // graph-qa, niet van de webapp.
  if (pad.length === 6) return (b === "voorbeelden" && !!c && d === "oordeel")
    || (b === "kaart-voorstellen" && !!c && isEen(d, "overnemen", "afwijzen"));
  // `passages/beoordelen` en het ontkoppelen van één passage (ADR-021 bijlage A).
  return pad.length === 5 && b === "passages" && !!c;
};

const groepRoute: RouteRegel = (pad) => {
  const [, , a, b] = pad;
  if (pad.length === 2) return true;
  if (pad.length === 3) return isEen(a, "akkoord", "telling");
  return pad.length === 4 && isEen(b, "koppelen", "afwijzen", "parkeren", "heropenen");
};

const BEGRIP_ACTIES = ["koppelingen", "accorderen", "heropenen", "valideren", "revisies", "nieuwe-betekenis", "combineren",
  "generiek-maken", "combineren-generiek"];

const begripRoute: RouteRegel = (pad) => {
  const [, , a, b, c, d] = pad;
  if (pad.length <= 3) return true;                                   // lijst, export, één begrip
  if (a === "export") return false;
  // Een generiek begrip gebruiken (ADR-006): stoppen, de wijziging zien, de opvolger overnemen.
  if (a === "gebruik") return pad.length === 4 || (pad.length === 5 && isEen(c, "bevestigen", "opvolger"));
  // Lex naast de kaart (fase E): voorstellen lezen en besluiten. Een kaartrun maken, de run zelf (met
  // invoer), `loopt`, `uitkomst` en `mislukt` zijn van graph-qa (de begrippen-agent).
  if (b === "voorstellen") return pad.length === 4 || (pad.length === 6 && !!c && isEen(d, "overnemen", "afwijzen"));
  // Herbeoordelen (fase F1): een koppeling herkoppelen aan haar opvolger, of bevestigen.
  if (pad.length === 6) return b === "koppelingen" && !!c && isEen(d, "herkoppelen", "bevestigen");
  if (pad.length === 4) return isEen(b, ...BEGRIP_ACTIES);
  return b === "koppelingen" && !!c;                                  // één koppeling
};

const scenarioRoute: RouteRegel = (pad) => {
  const [, , a, b, c, d] = pad;
  if (pad.length <= 3) return true;
  if (!a) return false;
  if (pad.length === 4) return isEen(b, "accorderen", "heropenen", "revisies", "signalen", "naspelen", "naspelingen",
    "voorstel");
  if (pad.length === 5) return (b === "signalen" && c === "besluiten") || (b === "naspelingen" && !!c);
  return (b === "stappen" && !!c && d === "deelvragen") || (b === "naspelingen" && !!c && d === "oordelen");
};

/** Per deel van een werkgebied welke paden de werkplek doorlaat; een deel dat er niet in staat, gaat dicht. */
const WERKGEBIED_ROUTES = new Map<string, RouteRegel>([
  ["bronnen", (pad) => pad.length <= 3],
  // Deelvragen (optioneel): één lezen of wijzigen, samen opslaan en de dekking. `voorstellen` zet graph-qa (de
  // deelvragen-agent, die je in het gesprek vraagt).
  ["deelvragen", (pad) => pad.length === 3 && !!pad[2] && pad[2] !== "voorstellen"],
  ...["export", "elementen", "audit", "annotatie-werkvoorraad", "herbeoordelingen", "thema-voorstel", "toestanden"]
    .map((deel): [string, RouteRegel] => [deel, alleenDeel]),
  ["relaties", relatieRoute],
  // Dekking (fase F1): lezen, en een element buiten behandeling zetten of terughalen.
  ["dekking", (pad) => pad.length === 2 || (pad[2] === "buiten-behandeling" && pad.length <= 4)],
  ["begrippen-runs", begrippenRunRoute],
  // Bronnen vinden met Lex (fase A): zelfde regel als bij begrippen – een run maken, `loopt`, `uitkomst` en
  // `mislukt` zijn van graph-qa (de deelvragen-agent).
  ["bronnen-runs", (pad) => pad.length === 3 && !!pad[2]],
  ["bronselectie", bronselectieRoute],
  // De bronverkenner leest alleen (spoor J): kiezen gaat per deelvraag, via `bronselectie`.
  ["kandidaten", alleenDeel],
  ["regels", regelRoute],
  ["parameterwaarden", (pad) => pad.length <= 3],
  // Open punten (lessenbundel 4): lezen, een punt vastleggen, het besluit van de jurist en omhangen (na een vervanging) en de onderbouwing van een lezing (G12, alleen toevoegen);
  // `open-punten/export` is de lijst voor het beleid of de wetgever (G2).
  ["open-punten", (pad) => pad.length <= 3 || (pad.length === 4 && isEen(pad[3], "besluit", "revisies", "omhangen", "onderbouwing"))],
  // De validatiegevallen (G16): de beoordeelde voorbeeldreeksen van de afleidingsregels, alleen lezen. Geen scherm in de
  // werkplek (besluit gebruiker 17 dec 2026): de voorbeelden staan bij de regel zelf; de verzameling is voor een bouwteam.
  ["validatiegevallen", (pad) => pad.length === 2],
  // Het traceerbaarheidsoverzicht (G4): elk resultaat tot zijn bron, als JSON of csv. Alleen lezen.
  ["herleiding", (pad) => pad.length === 2],
  ["toets", (pad) => pad.length === 2],
  // Juridische scenario's (G10b): de lijst, de volgorde (`volgorde` staat op de plek van een id), één scenario, zijn
  // revisies en besluiten; de controle van 1e (`controle`, ook op de plek van een id) en de deelvragen van één stap
  // (G10d); de signalen van 3c met hun besluiten, het naspelen en het stapvoorstel uit de relaties (G10e).
  ["scenarios", scenarioRoute],
  ["groepen", groepRoute],
  ["begrippen", begripRoute],
]);

export function isWerkgebiedRoute(pad: readonly string[]): boolean {
  const [id, deel] = pad;
  if (!id || pad.length > 6) return false;
  if (pad.length === 1) return true;
  return WERKGEBIED_ROUTES.get(deel)?.(pad) ?? false;
}

export interface SelectieGroep {
  selectie: InventarisSelectie;
  elementen: InventarisElement[];
}

/** Elk element één keer, onder de eerste selectie (in de volgorde van het werkgebied) die het
 *  dekt. Overlappende selecties tellen het element dus niet dubbel – zelfde regel als de api. */
export function groepeerPerSelectie(
  selecties: InventarisSelectie[],
  elementen: InventarisElement[],
): SelectieGroep[] {
  const volgorde = new Map(selecties.map((s, i) => [s.id, i]));
  const groepen = selecties.map((selectie) => ({ selectie, elementen: [] as InventarisElement[] }));
  for (const el of elementen) {
    const eerste = [...el.selecties].sort(
      (a, b) => (volgorde.get(a) ?? Infinity) - (volgorde.get(b) ?? Infinity),
    )[0];
    const i = eerste === undefined ? undefined : volgorde.get(eerste);
    if (i !== undefined) groepen[i].elementen.push(el);
  }
  return groepen;
}

export interface ElementFilter {
  rol: BronRol | "alle";
  klasse: string | "alle";
  term: string;
}

export function filterElementen(elementen: InventarisElement[], f: ElementFilter): InventarisElement[] {
  const term = f.term.trim().toLowerCase();
  return elementen.filter(
    (e) =>
      (f.rol === "alle" || e.rol === f.rol) &&
      (f.klasse === "alle" || klasseLabel(e.klasse) === f.klasse) &&
      (!term || e.tekst.toLowerCase().includes(term) || (e.toelichting ?? "").toLowerCase().includes(term)),
  );
}

/** Aantal elementen per klasse, in de canonieke JAS-volgorde. */
export function klasseTelling(elementen: InventarisElement[]): { klasse: string; aantal: number }[] {
  const n = new Map<string, number>();
  for (const e of elementen) n.set(klasseLabel(e.klasse), (n.get(klasseLabel(e.klasse)) ?? 0) + 1);
  return [...n.entries()]
    .map(([klasse, aantal]) => ({ klasse, aantal }))
    .sort((a, b) => jasVolgorde(a.klasse) - jasVolgorde(b.klasse) || a.klasse.localeCompare(b.klasse));
}

/** Door een jurist beoordeeld. Een voorstel van Lex of een hergebruikt element is dat (nog) niet:
 *  het mag als input dienen, maar met zichtbaar voorbehoud. */
export function isBeoordeeld(e: InventarisElement): boolean {
  return BEOORDEELD_LIFECYCLES.includes(e.lifecycle);
}

/** De voortgang over de werkvoorraad: alleen elementen met rol `analyseren`. Zegt niets over
 *  juridische dekking – alleen hoeveel er nog een oordeel van een jurist vraagt. */
export function voortgang(elementen: InventarisElement[]): { totaal: number; beoordeeld: number } {
  const werk = elementen.filter((e) => e.rol === "analyseren");
  return {
    totaal: werk.length,
    beoordeeld: werk.filter(isBeoordeeld).length,
  };
}

const VELD_LABEL: Record<string, string> = {
  naam: "naam",
  analysevraag: "analysevraag",
  afbakening: "afbakening",
  peildatum: "peildatum",
  status: "status",
  rol: "rol",
  reden: "reden",
};

/** Eén regel uit de audit als zin. `labels` vertaalt een bron-IRI naar wat de analist kent,
 *  `begrippen` een begrip-id naar zijn naam (een verwijderd begrip staat er niet in). */
export function auditZin(regel: WerkgebiedAuditRegel, labels: Map<string, string>,
  begrippen: Map<string, string> = new Map()): string {
  const d = regel.detail ?? {};
  if (regel.actie.startsWith("begrip-") || regel.actie.startsWith("koppeling-")) return begripAuditZin(regel, d, begrippen);
  const zin = AUDIT_ZINNEN.get(regel.actie);
  return zin ? zin({ d, labels, begrippen, actie: regel.actie }) : regel.actie;
}

type AuditDetail = NonNullable<WerkgebiedAuditRegel["detail"]>;
interface AuditInvoer { d: AuditDetail; labels: Map<string, string>; begrippen: Map<string, string>; actie: string }

function begripAuditZin(regel: WerkgebiedAuditRegel, d: AuditDetail, begrippen: Map<string, string>): string {
  const naam = typeof d.naam === "string" ? d.naam
    : typeof d.begrip_id === "string" ? begrippen.get(d.begrip_id) : undefined;
  const wie = naam ? `Begrip "${naam}"` : "Een begrip";
  if (regel.actie === "begrip-geaccordeerd" && typeof d.reden === "string" && d.reden) return `${wie}: geaccordeerd (${d.reden})`;
  return `${wie}: ${revisieZin(regel).toLowerCase()}`;
}

/** De bron van een auditregel zoals de analist hem kent. */
const auditBron = ({ d, labels }: AuditInvoer) =>
  typeof d.bron_iri === "string" ? (labels.get(d.bron_iri) ?? d.bron_iri) : "een bron";
/** De gewijzigde velden, met het label dat de analist kent. */
const auditVelden = ({ d }: AuditInvoer) => (Array.isArray(d.velden) ? (d.velden as string[]).map((v) => VELD_LABEL[v] ?? v) : []);
const auditRol = ({ d }: AuditInvoer) => ROL_LABEL[d.rol as BronRol]?.toLowerCase() ?? "bron";
/** ` – <reden>` als er een (niet-lege) reden is. */
const metReden = ({ d }: AuditInvoer) => (typeof d.reden === "string" && d.reden ? ` – ${d.reden}` : "");

function groepZin(i: AuditInvoer): string {
  const { d, begrippen, actie } = i;
  const naam = typeof d.begrip_id === "string" ? begrippen.get(d.begrip_id) : undefined;
  const wie = naam ? `begrip "${naam}"` : "een begrip";
  const deels = Array.isArray(d.deels) && d.deels.length ? " (een deel van de passages)" : "";
  if (actie === "groep-gekoppeld") return `Voorstel van Lex gekoppeld aan ${wie}${deels}`;
  if (actie === "groep-overgenomen") return `Voorstel van Lex overgenomen als ${wie}${deels}`;
  return `Akkoord op een voorstel van Lex: ${wie}${d.geaccordeerd ? " geaccordeerd" : ", nog een concept"}${deels}`;
}

/** Per actie de zin; een actie die er niet in staat, verschijnt als zichzelf. */
const AUDIT_ZINNEN = new Map<string, (i: AuditInvoer) => string>([
  ["aangemaakt", () => "Werkgebied aangemaakt"],
  ["gewijzigd", (i) => { const v = auditVelden(i); return v.length ? `Gewijzigd: ${v.join(", ")}` : "Opgeslagen zonder wijziging"; }],
  ["gearchiveerd", () => "Gearchiveerd"],
  ["bron-toegevoegd", (i) => `${auditBron(i)} opgenomen als ${auditRol(i)}`],
  ["bron-gewijzigd", (i) => {
    const v = auditVelden(i);
    return v.length ? `Bronselectie gewijzigd: ${v.join(", ")}` : "Bronselectie opgeslagen";
  }],
  ["bron-verwijderd", (i) => `${auditBron(i)} uit het werkgebied gehaald`],
  ["bronnen-run-gestart", () => "Lex zocht bepalingen"],
  ["bronnen-voorgesteld", ({ d }) => `Lex stelde ${d.kandidaten ?? 0} bepalingen voor${d.nieuw ? ` (${d.nieuw} nieuw)` : ""}`],
  ["kandidaat-opgenomen", (i) => `Voorstel van Lex opgenomen: ${auditBron(i)} als ${auditRol(i)}`],
  ["kandidaat-later", (i) => `Voorstel van Lex voor later: ${auditBron(i)}`],
  ["kandidaat-uitgesloten", (i) =>
    `Voorstel van Lex uitgesloten: ${auditBron(i)}${typeof i.d.reden === "string" ? ` – ${i.d.reden}` : ""}`],
  ["kandidaat-voorgesteld", (i) => `Voorstel van Lex heropend: ${auditBron(i)}`],
  ["groep-akkoord", groepZin],
  ["groep-overgenomen", groepZin],
  ["groep-gekoppeld", groepZin],
  ["groep-afgewezen", (i) => `Voorstel van Lex afgewezen${metReden(i)}`],
  ["groep-geparkeerd", (i) => `Voorstel van Lex geparkeerd${metReden(i)}`],
  ["groep-open", () => "Voorstel van Lex heropend"],
  ["vraag-beantwoord", ({ d }) => `Twijfelvraag beantwoord: ${d.antwoord === "samen" ? "samen" : "apart"}`],
  ["element-buiten-behandeling", (i) => {
    const n = Array.isArray(i.d.element_ids) ? i.d.element_ids.length : 0;
    return `${aantal(n, "element", "elementen")} buiten behandeling gezet${metReden(i)}`;
  }],
  ["element-in-behandeling", () => "Element weer in behandeling"],
  ["relatie-vastgelegd", ({ d }) =>
    `Relatie vastgelegd (${TYPE_LABEL[d.type as RelatieType] ?? d.type}${d.herkomst === "lex" ? ", voorstel van Lex" : ""})`],
  ["relatie-afgewezen", (i) => `Voorstel voor een relatie afgewezen${metReden(i)}`],
  ["relatie-verwijderd", () => "Relatie verwijderd"],
  ["relatie-bevestigd", () => "Relatie bevestigd na een wijziging"],
  ["deelvraag-toegevoegd", ({ d }) => `Deelvraag toegevoegd${typeof d.vraag === "string" ? `: ${d.vraag}` : ""}`],
  ["deelvraag-gewijzigd", () => "Deelvraag gewijzigd"],
  ["deelvraag-overgenomen", () => "Deelvraag van Lex overgenomen"],
  ["deelvraag-afgewezen", () => "Deelvraag van Lex afgewezen"],
  ["deelvraag-verwijderd", () => "Deelvraag verwijderd"],
  ["deelvraag-gekoppeld", ({ d }) =>
    `Bij een deelvraag ${aantal(Number(d.bronnen ?? 0), "bron", "bronnen")} en ${aantal(Number(d.begrippen ?? 0), "begrip", "begrippen")} vastgelegd`],
  ["deelvragen-voorgesteld", ({ d }) => `Lex stelde ${aantal(Array.isArray(d.nieuw) ? d.nieuw.length : 0, "deelvraag", "deelvragen")} voor`],
]);

/** De link naar de bronnode-annotatie van een element. Via `URLSearchParams`, want een IRI bevat
 *  `:` en `#`. */
export function annotatieHref(bronIri: string, elementId?: string): string {
  return `/annotaties/node?${new URLSearchParams({ bron_iri: bronIri, ...(elementId ? { element: elementId } : {}) })}`;
}

// --- Samenhang: wat de selecties in de graaf dekken ------------------------

/** Wat de selecties dekken in het geladen model: de bronnode zelf, en bij `onderliggend` alles wat
 *  zij via `bevat` bevat. */
export function scopeInModel(g: GraafModel, selecties: { bron_iri: string; bereik: BronBereik }[]): Set<string> {
  const scope = new Set<string>();
  for (const s of selecties) {
    if (!g.hasNode(s.bron_iri)) continue;
    const stapel = [s.bron_iri];
    while (stapel.length) {
      const id = stapel.pop()!;
      if (scope.has(id)) continue;
      scope.add(id);
      if (s.bereik === "node") continue;
      g.forEachOutEdge(id, (_, a, __, doel) => { if (a.soort === "bevat") stapel.push(doel); });
    }
  }
  return scope;
}



/** Een datum als de jurist hem leest: "2026-11-03" → "03-11-2026". Iets anders blijft zoals het is. */
export function datumNl(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}-${m[2]}-${m[1]}` : (iso ?? "");
}

/** De regel boven de bronnen: de peildatum, en of dat de standaard (de aanmaakdatum) is. */
export function peildatumZin(peildatum: string | null | undefined, standaard: boolean | undefined): string {
  if (!peildatum) return "Geen peildatum";
  return `Peildatum ${datumNl(peildatum)}${standaard ? " (standaard: de aanmaakdatum van het werkgebied)" : ""}`;
}

/** Wat de jurist moet weten over de tekst naast de peildatum: per regeling waarvan de toestand in de graaf pas
 *  ná de peildatum ging gelden één zin; leeg als alles klopt. Onvolledig zegt het ook. */
export function toestandMeldingen(t: Toestanden | null): string[] {
  if (!t) return [];
  const zinnen = t.regelingen.filter((r) => r.na_peildatum).map((r) =>
    `${r.citeertitel}: de tekst in de kennisgraaf geldt vanaf ${datumNl(r.geldig_vanaf)}, na de peildatum. ` +
    "Hij kan afwijken van wat op de peildatum gold.");
  if (!t.volledig) zinnen.push("De geldigheid van de regelingen is nu niet op te halen.");
  return zinnen;
}

// --- Deelvragen per onderwerp (G17, plan methode-gaten fase 2c) ----------------------------------------------------

/** De deelvragen per onderwerp, als er onderwerpen zijn: de groepen in de volgorde waarin hun eerste deelvraag staat,
 *  zonder onderwerp als laatste. Elke deelvraag houdt haar nummer in de hele lijst (`nr`, vanaf 1), zodat "deelvraag
 *  3" overal dezelfde is. Zonder onderwerpen: één groep met kop `null`. */
export function groepeerOpOnderwerp<T extends { onderwerp?: string }>(deelvragen: readonly T[]):
  { onderwerp: string | null; deelvragen: { d: T; nr: number }[] }[] {
  const genummerd = deelvragen.map((d, i) => ({ d, nr: i + 1 }));
  const naam = (d: T) => (d.onderwerp ?? "").trim();
  if (!genummerd.some(({ d }) => naam(d))) return [{ onderwerp: null, deelvragen: genummerd }];
  const groepen = new Map<string, { d: T; nr: number }[]>();
  for (const x of genummerd) {
    const sleutel = naam(x.d);
    if (!groepen.has(sleutel)) groepen.set(sleutel, []);
    groepen.get(sleutel)!.push(x);
  }
  const met = [...groepen].filter(([k]) => k).map(([k, v]) => ({ onderwerp: k, deelvragen: v }));
  const zonder = groepen.get("");
  return zonder ? [...met, { onderwerp: ZONDER_ONDERWERP, deelvragen: zonder }] : met;
}

export const ZONDER_ONDERWERP = "Zonder onderwerp";
