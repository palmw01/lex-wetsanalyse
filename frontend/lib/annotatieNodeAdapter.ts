// Van een bronnode-weergave (contract 2) naar de vorm waar het vertrouwde annotatiepaneel
// (`ArtefactInhoud`) mee werkt – en terug.
//
// Waarom een vertaling en geen tweede paneel: het artefact draagt maanden aan afwegingen over
// highlights, reviewkaarten, sneltoetsen en de selectiepopover. Een eigen v2-paneel laat dat
// allemaal vallen en ziet er dan uit als een formulier. Eén inhoud, twee databronnen.
//
// Twee coördinatenstelsels, en die mogen nergens door elkaar lopen:
//  • v2 rekent per bronnode in Unicode-codepoints binnen de kale nodetekst (zonder nummer);
//  • het paneel rekent in UTF-16-posities in één samengestelde bron (`bronVan(regelsVan(info))`),
//    mét het "1. "-voorvoegsel van een lid en een "a. " voor elk onderdeel.
// Alles wat van het ene naar het andere gaat, loopt via `SegmentPlek.begin`.

import { parseStand } from "./status";
import { bronVan, regelsVan, slotVan } from "./annotatie";
import {
  segmentAnker, type NodeAnker, type NodeEindpunt, type NodeEindpuntRef, type NodeElement, type NodeRelatie, type NodeSegment,
  type NodeWeergave,
} from "./annotatieNode";
import { RELATIETYPEN, typenTussen } from "./jasRelaties";
import { maakAnker, snapSelectie, vindPositie } from "./selectie";
import type {
  Anker, AnnotatieDocument, AnnotatieElement, BeslissingInvoer, GraafArtikel, Lifecycle,
} from "./types";

/** Waar de eigen tekst van één bronnode in de samengestelde bron begint (UTF-16). */
export interface SegmentPlek {
  segment: NodeSegment;
  begin: number;
  /** Het lid waar deze node onder valt, "" als er geen is. */
  lid: string;
}

export interface NodeBron {
  info: GraafArtikel;
  plekken: SegmentPlek[];
  /** Exact `bronVan(regelsVan(info))` – de tekst waar het paneel zijn posities in uitdrukt. */
  bron: string;
}

/** Het lidnummer uit een bron-IRI (`…:lid:2:onderdeel:a` → "2"), of "". */
export function lidUitIri(iri: string): string {
  return /:lid:([^:]+)/.exec(iri)?.[1] ?? "";
}

/** "a" → "a. ", "1°" → "1°. ", "b." blijft "b. ". Het paneel herkent een onderdeel aan dat nummer
 *  (`lib/wetstructuur.ts`) en zet het dan ingesprongen met een hangend nummer. */
function nummerVoorvoegsel(nummer: string): string {
  const n = nummer.trim();
  if (!n) return "";
  return `${n.endsWith(".") ? n : `${n}.`} `;
}

/** UTF-16-lengte van de eerste `codepoints` tekens. */
function utf16Van(tekst: string, codepoints: number): number {
  return Array.from(tekst).slice(0, codepoints).join("").length;
}

/** Bouw de artikelvorm uit de segmenten van een weergave.
 *
 *  Eén regel per lid, met de onderdelen eronder op een eigen regel – zo zag de wettekst er in het
 *  paneel altijd uit, en zo herkent `blokkenVan` de nesting. Een lid zonder eigen tekst (alleen
 *  onderdelen) staat niet tussen de segmenten; dan houdt het lid toch zijn kopregel, zodat je ziet
 *  waar de onderdelen bij horen. */
export function nodeBronVan(view: NodeWeergave): NodeBron {
  const groepen = groepeerSegmenten([...view.segmenten].sort((a, b) => a.volgorde - b.volgorde));
  const info: GraafArtikel = {
    bwbId: view.doel.bwb_id ?? "",
    artikel: view.doel.artikel ?? "",
    citeertitel: view.doel.citeertitel ?? "",
    opschrift: view.doel.label ?? "",
    leden_teksten: groepen.map((g) => ({ lid: g.lid, tekst: g.tekst })),
    soort: view.doel.type === "Divisie" ? "Divisie" : "Artikel",
  };
  return { info, plekken: segmentPlekken(groepen), bron: bronVan(regelsVan(info)) };
}

/** Eén lid met zijn tekst, en waar elk segment daarin begint. */
interface LidGroep { lid: string; tekst: string; delen: { segment: NodeSegment; binnen: number }[] }

/** Het lid van een segment. Een onderdeel zonder lid in zijn IRI (een slottekst, tekst ná een opsomming) blijft bij het
 *  lid waarin het staat: de segmenten staan in documentvolgorde. */
function lidVan(s: NodeSegment, huidig: LidGroep | undefined): string {
  if (s.type === "Lid") return s.nummer?.trim() || lidUitIri(s.bron_iri);
  return lidUitIri(s.bron_iri) || (s.type === "Onderdeel" ? (huidig?.lid ?? "") : "");
}

function groepeerSegmenten(segmenten: NodeSegment[]): LidGroep[] {
  const groepen: LidGroep[] = [];
  for (const s of segmenten) {
    const huidig = groepen.at(-1);
    const onderdeel = s.type === "Onderdeel";
    const lid = lidVan(s, huidig);
    if (onderdeel && huidig && huidig.lid === lid) {
      const kop = "\n" + nummerVoorvoegsel(s.nummer ?? "");
      huidig.delen.push({ segment: s, binnen: huidig.tekst.length + kop.length });
      huidig.tekst += kop + s.tekst;
      continue;
    }
    // Een onderdeel dat een groep opent heeft een lid zonder eigen tekst boven zich (dan een lege
    // kopregel voor het lidnummer) of geen lid (dan meteen het onderdeel).
    const kop = onderdeel ? (lid ? "\n" : "") + nummerVoorvoegsel(s.nummer ?? "") : "";
    groepen.push({ lid, tekst: kop + s.tekst, delen: [{ segment: s, binnen: kop.length }] });
  }
  return groepen;
}

/** Dezelfde rekensom als `regelsVan` + `bronVan`: "<lid>. " ervoor, "\n\n" ertussen. De test houdt
 *  beide kanten gelijk; loopt dit uiteen, dan landt elke markering naast zijn tekst. */
function segmentPlekken(groepen: LidGroep[]): SegmentPlek[] {
  const plekken: SegmentPlek[] = [];
  let pos = 0;
  for (const g of groepen) {
    if (!g.tekst.trim()) continue; // `regelsVan` slaat lege regels over, dus hier ook
    const voorvoegsel = g.lid ? g.lid.length + 2 : 0;
    for (const d of g.delen) plekken.push({ segment: d.segment, begin: pos + voorvoegsel + d.binnen, lid: g.lid });
    pos += voorvoegsel + g.tekst.length + 2;
  }
  return plekken;
}

/** Het bereik van een element in de samengestelde bron, of `null` als een anker hier niet (meer)
 *  op de tekst past – dan is het element historie of hoort het bij een andere bronstand. */
function bereikVan(nb: NodeBron, ankers: NodeAnker[]): { start: number; eind: number; lid: string } | null {
  let start = -1, eind = -1, lid = "";
  for (const a of ankers) {
    const p = nb.plekken.find((x) => x.segment.bron_iri === a.bron_iri && x.segment.bron_hash === a.bron_hash);
    if (!p) return null;
    const s = p.begin + utf16Van(p.segment.tekst, a.start);
    const e = p.begin + utf16Van(p.segment.tekst, a.eind);
    if (start < 0) { start = s; lid = p.lid; }
    eind = e;
  }
  return start < 0 || eind <= start ? null : { start, eind, lid };
}

/** Een zinsdeel zonder detectortreffer, in de coördinaten van het paneel (UTF-16, samengestelde bron). */
export interface OngedektDeel { start: number; eind: number; tekst: string; lid: string; bron_iri: string }

/** De ongedekte zinsdelen van de weergave, vertaald naar het paneel.
 *
 *  Brongetrouw: een deel komt alleen mee als de tekst op die plek letterlijk de gemeten tekst is.
 *  Een bronnode die niet in beeld staat, of een meting die niet meer past, levert niets – liever
 *  een onderstreping te weinig dan een op de verkeerde woorden. */
export function ongedektVanNode(view: NodeWeergave, nb: NodeBron): OngedektDeel[] {
  const uit: OngedektDeel[] = [];
  for (const [iri, meting] of Object.entries(view.dekking?.structureel ?? {})) {
    const p = nb.plekken.find((x) => x.segment.bron_iri === iri);
    if (!p) continue;
    for (const d of meting.ongedekt ?? []) {
      const start = p.begin + utf16Van(p.segment.tekst, d.start);
      const eind = p.begin + utf16Van(p.segment.tekst, d.eind);
      if (eind > start && nb.bron.slice(start, eind) === d.tekst) uit.push({ start, eind, tekst: d.tekst, lid: p.lid, bron_iri: iri });
    }
  }
  return uit.sort((a, b) => a.start - b.start);
}

/** De delen die nog steeds ongedekt zijn: een actueel, niet-verworpen element dat een deel raakt,
 *  dekt het af – markeert de jurist er zelf iets, dan verdwijnt de onderstreping. Verworpen telt niet,
 *  net als in `alGemarkeerd` en de tekst zelf. */
export function nogOngedekt(delen: OngedektDeel[], elementen: AnnotatieElement[], bron: string): OngedektDeel[] {
  const bereiken = elementen
    .filter((e) => e.lifecycle !== "rejected" && !e.verouderd && e.tekst.trim())
    .map((e) => {
      const fragment = e.tekst.trim();
      const s = vindPositie(bron, fragment, e.anker, []);
      return s < 0 ? null : [s, s + fragment.length] as const;
    })
    .filter((b): b is readonly [number, number] => b !== null);
  return delen.filter((d) => !bereiken.some(([s, e]) => s < d.eind && d.start < e));
}

/** De grensopties van een element als tekst: per optie het stuk bron dat ze aanwijzt. Opties die
 *  hetzelfde fragment geven als de huidige markering (of als een eerdere optie) vallen weg – een
 *  keuze die niets verandert, is geen keuze. */
export function grensOpties(el: NodeElement, nb: NodeBron): { index: number; soort: string; tekst: string }[] {
  const kandidaat = el.trace?.kandidaat as (NonNullable<NodeElement["trace"]>["kandidaat"] & { span?: { bron_iri?: string } }) | undefined;
  const iri = kandidaat?.span?.bron_iri;
  const plek = iri ? nb.plekken.find((p) => p.segment.bron_iri === iri) : undefined;
  if (!plek) return [];
  const tekens = Array.from(plek.segment.tekst);
  const gezien = new Set([el.tekst.trim()]);
  const uit: { index: number; soort: string; tekst: string }[] = [];
  (kandidaat?.spanopties ?? []).forEach((o, index) => {
    const tekst = tekens.slice(o.start, o.eind).join("").trim();
    if (!tekst || gezien.has(tekst)) return;
    gezien.add(tekst);
    uit.push({ index, soort: o.soort, tekst });
  });
  return uit;
}

/** Dezelfde sleutel als `run_sleutel` in de api: de weergave draagt de meting van een ronde één keer. */
export function runSleutel(run: { ronde?: number; tijd?: string; model?: string }): string {
  return `${run.ronde ?? ""}|${run.tijd ?? ""}|${run.model ?? ""}`;
}

/** Een v2-element als paneel-element.
 *
 *  Een element met meerdere ankers (over onderdelen heen) wordt één doorlopende markering van het
 *  eerste tot het laatste anker, precies zoals een markering over onderdelen er in het paneel al
 *  uitzag. De tekst is dan het stuk bron dat ertussen staat, inclusief het onderdeelnummer; de
 *  letterlijke ankers blijven ongewijzigd in de api staan. */
export function elementVanNode(el: NodeElement, nb: NodeBron, runs?: NodeWeergave["runs"], lagen?: NodeWeergave["lagen"]): AnnotatieElement {
  const bereik = el.verouderd ? null : bereikVan(nb, el.ankers);
  const run = (el.geproduceerd_door && runs?.[runSleutel(el.geproduceerd_door)]) ?? el.geproduceerd_door ?? null;
  return {
    id: el.id,
    klasse: el.klasse,
    tekst: bereik ? nb.bron.slice(bereik.start, bereik.eind) : el.tekst,
    lid: bereik?.lid ?? lidUitIri(el.eigenaar_iri),
    toelichting: el.toelichting ?? "",
    herkomst: el.herkomst,
    gewijzigd_door: el.gewijzigd_door ?? "",
    lifecycle: el.lifecycle as Lifecycle,
    slot: slotVan(el, lagen?.find((l) => l.bron_iri === el.eigenaar_iri)?.status),
    alternatieven: el.alternatieven ?? [],
    aandacht: (el.aandacht as AnnotatieElement["aandacht"]) ?? null,
    review_uitleg: el.review_uitleg,
    trace: el.trace,
    jas_subtype: el.jas_subtype,
    afleidt: el.afleidt,
    grensopties: el.verouderd ? [] : grensOpties(el, nb),
    anker: bereik ? maakAnker(nb.bron, bereik.start, bereik.eind, bereik.lid) : null,
    beslissingen: el.beslissingen ?? [],
    geproduceerd_door: run,
    verouderd: !!el.verouderd,
  };
}

/** De weergave als paneel-document. Eén bepaling kan meerdere lagen dragen (een per bronnode met
 *  eigen markeringen); afgerond is hij pas als ze dat allemaal zijn. */
export function documentVanNode(view: NodeWeergave, nb: NodeBron): AnnotatieDocument {
  const afgerond = view.lagen.length > 0 && view.lagen.every((l) => l.status === "geaccordeerd");
  return {
    slug: view.doel.bron_iri,
    citeertitel: nb.info.citeertitel,
    bwbId: nb.info.bwbId,
    artikel: nb.info.artikel,
    lid: view.doel.lid ?? "",
    status: afgerond ? "geaccordeerd" : "in_review",
    stand: parseStand(view.stand),
    elementen: view.elementen.map((e) => elementVanNode(e, nb, view.runs, view.lagen)),
    // Gedeelde laag: het paneel toont dan geen verwijderknop voor het geheel.
    laag_sleutel: view.doel.bron_iri,
  };
}

/** Een selectie in de samengestelde bron als v2-ankers: één per geraakte bronnode, in bronvolgorde.
 *  Nummers en regeleindes tussen de nodes vallen erbuiten – die staan niet in de wettekst zelf. */
export function nodeAnkersUitSelectie(nb: NodeBron, start: number, eind: number): NodeAnker[] {
  const ankers: NodeAnker[] = [];
  for (const p of nb.plekken) {
    const s = Math.max(start, p.begin) - p.begin;
    const e = Math.min(eind, p.begin + p.segment.tekst.length) - p.begin;
    if (e <= s) continue;
    const bijgesneden = snapSelectie(p.segment.tekst, s, e);
    if (bijgesneden.eind <= bijgesneden.start) continue;
    ankers.push(segmentAnker(p.segment, bijgesneden.start, bijgesneden.eind));
  }
  return ankers;
}

/** De elementtekst die de api bij een set ankers verwacht: de fragmenten met één spatie ertussen. */
export function tekstVanAnkers(ankers: NodeAnker[]): string {
  return ankers.map((a) => a.tekst).join(" ");
}

/** Een beslissing uit het paneel als v2-beslissing.
 *
 *  Het paneel stuurt bij een fragmentcorrectie een anker in zijn eigen coördinaten mee; dat wordt
 *  hier een set bronnode-ankers. "Fragment overnemen" stuurt alleen tekst: die zoeken
 *  we op dezelfde manier als de weergave, dicht bij de huidige plek van het element. */
export function beslissingNaarNode(
  req: BeslissingInvoer, nb: NodeBron, huidig?: AnnotatieElement,
): { type: BeslissingInvoer["type"]; comment?: string; review_reason?: string | null; wijziging?: Record<string, unknown> } {
  const uit: ReturnType<typeof beslissingNaarNode> = { type: req.type };
  if (req.comment) uit.comment = req.comment;
  if (req.review_reason) uit.review_reason = req.review_reason;
  const w = req.wijziging;
  if (!w) return uit;
  // Een grenskeuze stuurt alleen de optie; het anker rekent de api uit de bron.
  if (req.type === "grens") return { ...uit, wijziging: { optie: (w as { optie?: number }).optie } };
  const wijziging: Record<string, unknown> = {};
  if (w.klasse) wijziging.klasse = w.klasse;
  if (w.toelichting != null) wijziging.toelichting = w.toelichting;
  // Het subtype (een tijdsaanduiding die een parameter of een variabele verbijzondert); "" maakt het onbepaald.
  if (w.jas_subtype != null) wijziging.jas_subtype = w.jas_subtype;
  // Wat een afleidingsregel afleidt; "" maakt het onbenoemd.
  if (w.afleidt != null) wijziging.afleidt = w.afleidt;
  if (w.tekst) {
    const bereik = w.anker ? { start: w.anker.start, eind: w.anker.eind } : zoekFragment(nb, w.tekst, huidig?.anker);
    if (!bereik) throw new Error("Dit fragment staat niet letterlijk in de wettekst van deze bepaling.");
    const ankers = nodeAnkersUitSelectie(nb, bereik.start, bereik.eind);
    if (!ankers.length) throw new Error("Dit fragment valt buiten de wettekst van deze bepaling.");
    wijziging.ankers = ankers;
    wijziging.tekst = tekstVanAnkers(ankers);
  }
  return { ...uit, wijziging };
}

function zoekFragment(nb: NodeBron, tekst: string, anker?: Anker | null): { start: number; eind: number } | null {
  const fragment = tekst.trim();
  const start = vindPositie(nb.bron, fragment, anker, []);
  return start < 0 ? null : { start, eind: start + fragment.length };
}

// --- Relaties tussen markeringen (ADR-011) ------------------------------------------------------------------------

/** Eén relatie zoals het blok *Relaties* van een element haar toont: gelezen vanaf dít element. Staat het element aan
 *  de kant `naar`, dan is de zin de inverse ("is plichthebbende in" wordt "heeft als plichthebbende"). */
export interface RelatieRegel {
  relatie: NodeRelatie;
  /** `uit`: dit element is `van`; `in`: dit element is `naar`. */
  richting: "uit" | "in";
  zin: string;
  ander: NodeEindpunt;
}

/** De relaties van of naar één element, met een relatie waarvan een eindpunt veranderde bovenaan: die vraagt
 *  opnieuw een oordeel. Verder in de volgorde van de api. */
export function relatiesBijElement(view: Pick<NodeWeergave, "relaties">, elementId: string): RelatieRegel[] {
  const regels: RelatieRegel[] = [];
  for (const r of view.relaties ?? []) {
    const uit = r.van.soort === "element" && r.van.id === elementId;
    const inn = r.naar.soort === "element" && r.naar.id === elementId;
    if (!uit && !inn) continue;
    const t = RELATIETYPEN[r.type];
    regels.push(uit
      ? { relatie: r, richting: "uit", zin: r.leesvorm || t?.leesvorm || r.type, ander: r.naar }
      : { relatie: r, richting: "in", zin: t?.invers || r.leesvorm || r.type, ander: r.van });
  }
  return regels.map((r, i) => ({ r, i }))
    .sort((a, b) => Number(b.r.relatie.veranderd) - Number(a.r.relatie.veranderd) || a.i - b.i)
    .map(({ r }) => r);
}

/** Is de relatie beoordeeld of afgewezen? Dezelfde verzameling als `AFGEHANDELD` in de api. */
export function relatieAfgehandeld(r: Pick<NodeRelatie, "lifecycle">): boolean {
  return ["human_approved", "edited", "published", "reused", "rejected"].includes(r.lifecycle);
}

/** Welke knoppen een relatie krijgt (één rij gelijke helften, besluit gebruiker 17 dec 2026): beslissen (*Akkoord* ·
 *  *Afwijzen*), *Klopt nog* · *Afwijzen* na een veranderd eindpunt, *Heropenen* als hij afgehandeld is, en anders – een
 *  afgewezen relatie die sindsdien veranderde – alleen *Wissen* van je eigen relatie. *Wissen* komt er telkens bij als
 *  het je eigen relatie is. */
export type RelatieKnoppen = "beslissen" | "klopt_nog" | "heropenen" | "alleen_wissen" | "geen";

export function relatieKnoppen(r: Pick<NodeRelatie, "lifecycle" | "veranderd">, kanWissen: boolean): RelatieKnoppen {
  const afgehandeld = relatieAfgehandeld(r);
  if (r.lifecycle !== "rejected" && !afgehandeld) return "beslissen";
  if (r.lifecycle !== "rejected" && r.veranderd) return "klopt_nog";
  if (!r.veranderd) return "heropenen";
  return kanWissen ? "alleen_wissen" : "geen";
}

/** Herkomst en oordeel in mensentaal, zoals bij een element ("voorstel van Lex", "door jou gemarkeerd"). */
export function relatieStatus(r: Pick<NodeRelatie, "lifecycle" | "herkomst" | "aangemaakt_door">, gebruiker?: string): string {
  if (r.lifecycle === "rejected") return "afgewezen";
  if (r.herkomst === "mens") return gebruiker && r.aangemaakt_door === gebruiker
    ? "door jou gelegd" : `door ${r.aangemaakt_door || "een jurist"} gelegd`;
  if (relatieAfgehandeld(r)) return "akkoord bevonden";
  return "voorstel van Lex";
}

/** Alleen een eigen relatie kun je wissen; een voorstel van Lex wijs je af (`wis` in de api). */
export function eigenRelatie(r: Pick<NodeRelatie, "herkomst" | "aangemaakt_door">, gebruiker?: string): boolean {
  return !!gebruiker && r.herkomst === "mens" && r.aangemaakt_door === gebruiker;
}

/** Een eindpunt dat *Verbind met…* kan kiezen: een markering in beeld of een impliciete partij. */
export interface Verbindbaar {
  ref: NodeEindpuntRef;
  klasse: string;
  subtype: string;
  /** Hoe het in de keuzelijst staat: de tekst, of het label van de partij. */
  naam: string;
  impliciet: boolean;
}

/** Wat in beeld staat en verbonden kan worden: actuele markeringen met een klasse (niet verworpen, niet verouderd) en
 *  de impliciete partijen. Geen zoekvenster: alleen wat de weergave draagt (het artefactmodel). */
export function verbindbaar(view: Pick<NodeWeergave, "elementen" | "impliciet">): Verbindbaar[] {
  return [
    ...view.elementen
      .filter((e) => e.klasse && !e.verouderd && e.lifecycle !== "rejected" && e.lifecycle !== "vervangen")
      .map((e) => ({ ref: { soort: "element" as const, id: e.id }, klasse: e.klasse, subtype: e.jas_subtype ?? "",
        naam: e.tekst, impliciet: false })),
    ...(view.impliciet ?? []).map((i) => ({ ref: { soort: "impliciet" as const, id: i.id }, klasse: i.klasse, subtype: "",
      naam: i.label, impliciet: true })),
  ];
}

/** Een keuze in de lijst van typen: het type en welke kant `van` is. */
export interface TypeKeuze { code: string; richting: "uit" | "in"; leesvorm: string; volgorde: boolean }

/** De typen tussen dit element en de andere kant, in beide richtingen (`typenTussen` op het klassenpaar). `uit`: dit
 *  element is `van`; `in`: de andere kant is `van`. */
export function typeKeuzes(dit: Pick<Verbindbaar, "klasse" | "subtype">, ander: Pick<Verbindbaar, "klasse" | "subtype">): TypeKeuze[] {
  const keuze = (code: string, richting: "uit" | "in") => ({ code, richting, leesvorm: RELATIETYPEN[code].leesvorm,
    volgorde: RELATIETYPEN[code].volgorde });
  return [
    ...typenTussen(dit.klasse, ander.klasse, dit.subtype, ander.subtype).map((c) => keuze(c, "uit")),
    ...typenTussen(ander.klasse, dit.klasse, ander.subtype, dit.subtype).map((c) => keuze(c, "in")),
  ];
}
