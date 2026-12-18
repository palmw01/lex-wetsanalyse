// Rekenkern van de begrippenwerkplek (spoor D, levering 2): labels, de inhoud aanvullen en de
// volgorde van passages. Puur, voor vitest.

import { aantal } from "./aantal";
import { datumKort } from "./datum";
import type {
  Actualiteit,
  BegripValidatie,
  Interpretatiebron,
  InterpretatieSoort,
  ValidatieMogelijk,
  Begrip,
  BegripInhoud,
  BegripKlasse,
  BegripRevisie,
  BegripSamenvatting,
  DefinitieHerkomst,
  KoppelBeoordeling,
  KoppelRol,
  KoppelStand,
  Koppeling,
  VoorbeeldOordeel,
  WaardeSoort,
  Waardebereik,
} from "./types";

export const LEGE_INHOUD: BegripInhoud = {
  naam: "",
  alternatieve_termen: [],
  context: "",
  definitie: "",
  definitie_herkomst: null,
  uitleg: "",
  voorbeelden: [],
};

/** Vult een inhoud van de api aan tot een volledige: een ouder begrip kan velden missen. Alleen de velden
 *  van het slanke model (spoor I1) blijven over. */
export function volledigeInhoud(inhoud: Partial<BegripInhoud>): BegripInhoud {
  const uit = { ...LEGE_INHOUD } as Record<string, unknown>;
  for (const k of [...Object.keys(LEGE_INHOUD), "definitie_door"]) {
    if (k in inhoud) uit[k] = (inhoud as Record<string, unknown>)[k];
  }
  const i = uit as unknown as BegripInhoud;
  return { ...i, voorbeelden: (i.voorbeelden ?? []).map((v) => ({ tekst: v.tekst, oordeel: v.oordeel,
    ...(v.toelichting ? { toelichting: v.toelichting } : {}) })) };
}

/** Wat voor definitie dit is, in de woorden van de begripskaart (spoor G5). Een analysebegrip is niet
 *  automatisch een wettelijke definitie: alleen een letterlijk overgenomen brondefinitie is dat; een
 *  samengestelde of geformuleerde definitie is een analyse-uitkomst. Zonder definitie: nog niets. */
export function definitieAard(inhoud: { definitie?: string; definitie_herkomst?: DefinitieHerkomst | "" | null }):
  { soort: "brondefinitie" | "analysebegrip" | "geen"; titel: string; uitleg: string } {
  if (!inhoud.definitie?.trim()) return { soort: "geen", titel: "Nog geen definitie", uitleg: "De betekenis is nog niet vastgelegd." };
  if (inhoud.definitie_herkomst === "letterlijk")
    return { soort: "brondefinitie", titel: "Brondefinitie",
      uitleg: "Letterlijk uit de wettekst overgenomen; de bronpassage is de wettelijke definitie." };
  return { soort: "analysebegrip", titel: "Analysebegrip",
    uitleg: inhoud.definitie_herkomst === "samengesteld"
      ? "Samengesteld uit bronpassages. Dit is een analyse-uitkomst, geen wettelijke definitie."
      : "Geformuleerd in de analyse. Dit is een analyse-uitkomst, geen wettelijke definitie." };
}

export const OORDEEL_LABEL: Record<VoorbeeldOordeel, string> = {
  wel: "valt eronder",
  niet: "valt er niet onder",
  onzeker: "twijfel",
};

/** De kleur van een oordeel (spoor I3): groen valt eronder, rood niet, oker twijfel. Kleur draagt het oordeel
 *  nooit alleen: het label staat er altijd bij. */
export const OORDEEL_TOON: Record<VoorbeeldOordeel, "groen" | "rood" | "geel"> = {
  wel: "groen",
  niet: "rood",
  onzeker: "geel",
};

/** De voorbeelden op oordeel: eerst wat eronder valt, dan wat er niet onder valt, dan de twijfel (de volgorde van
 *  `OORDEEL_LABEL`). Binnen een oordeel blijft de volgorde waarin ze zijn ingevoerd. */
export function voorbeeldenOpOordeel<T extends { oordeel: VoorbeeldOordeel }>(voorbeelden: readonly T[]): T[] {
  const rang = Object.keys(OORDEEL_LABEL) as VoorbeeldOordeel[];
  return [...voorbeelden].sort((a, b) => rang.indexOf(a.oordeel) - rang.indexOf(b.oordeel));
}

export const KOPPELROL_LABEL: Record<KoppelRol, string> = {
  duiding: "Duidt dit begrip aan",
  afgeleid: "Afleidingsregel die dit begrip afleidt",
  definitie: "Ondersteunt de definitie",
  waarde: "Een waarde van dit begrip",
  context: "Context",
};

export const BEOORDELING_LABEL: Record<KoppelBeoordeling, string> = {
  open: "nog niet beoordeeld",
  akkoord: "akkoord",
  afgewezen: "afgewezen",
};

/** De stand van een passage nu. Alleen wat niet actueel is, vraagt aandacht. */
export const ACTUALITEIT_LABEL: Record<Actualiteit, string> = {
  actueel: "actueel",
  gewijzigd: "annotatie gewijzigd sinds koppelen",
  verworpen: "markering afgewezen",
  verdwenen: "annotatie bestaat niet meer",
};

const ROL_VOLGORDE: Record<KoppelRol, number> = { duiding: 0, afgeleid: 1, definitie: 2, waarde: 3, context: 4 };

/** Passages: eerst wat het begrip aanduidt, dan wat de definitie draagt, dan context; daarbinnen op
 *  vindplaats (natuurlijk: lid 2 vóór lid 10) en tekst. */
export function sorteerKoppelingen(ks: readonly Koppeling[]): Koppeling[] {
  return [...ks].sort(
    (a, b) =>
      ROL_VOLGORDE[a.rol] - ROL_VOLGORDE[b.rol] ||
      a.bewijs.vindplaats.localeCompare(b.bewijs.vindplaats, "nl", { numeric: true }) ||
      a.bewijs.tekst.localeCompare(b.bewijs.tekst, "nl"),
  );
}

/** Een id uit de URL, of niets. */
export function begripUitParam(p: string | undefined): string | undefined {
  return p && /^[A-Za-z0-9-]{1,64}$/.test(p) ? p : undefined;
}

// Een revisie van vóór spoor I1 kan nog andere velden noemen; die verschijnen zoals de api ze noemt.
const VELD: Record<string, string> = {
  naam: "naam",
  alternatieve_termen: "alternatieve termen",
  context: "toelichting",
  definitie: "definitie",
  definitie_herkomst: "herkomst van de definitie",
  definitie_door: "voorgesteld door",
  uitleg: "uitleg",
  voorbeelden: "voorbeelden",
};

const ACTIE: Record<string, string> = {
  "begrip-aangemaakt": "Aangemaakt",
  "begrip-gekoppeld": "Passages gekoppeld",
  "koppeling-gewijzigd": "Koppeling gewijzigd",
  "koppeling-verwijderd": "Passage losgemaakt",
  "begrip-geaccordeerd": "Geaccordeerd",
  "begrip-heropend": "Heropend",
  "begrip-verwijderd": "Verwijderd",
  "koppeling-herkoppeld": "Passage herkoppeld aan haar opvolger",
  "koppeling-bevestigd": "Veranderde passage bevestigd",
  "begrip-vervangen": "Vervangen door een opvolger",
  "begrip-gecombineerd": "Gecombineerd met een ander begrip",
  "begrip-hersteld": "Teruggezet: de opvolger is verwijderd",
  "begrip-opgevolgd": "Opvolger gemaakt (nieuwe betekenis)",
};

/** De kaart met de stand na een besluit erover. `null`: de stand noemt iets dat de kaart niet heeft (een nieuwe passage,
 *  een nieuwe bewijsstand), en dan hoort de kaart opnieuw opgehaald te worden. */
export function metKoppelstand(begrip: Begrip, stand: KoppelStand): Begrip | null {
  const oud = new Map(begrip.koppelingen.map((k) => [k.id, k]));
  if (stand.koppelingen.some((k) => !oud.has(k.id) || (oud.get(k.id)?.bevestigingen?.length ?? 0) !== k.bevestigingen)) return null;
  return { ...begrip, ...stand, koppelingen: stand.koppelingen.map(({ bevestigingen: _, ...k }) => ({ ...oud.get(k.id)!, ...k })) };
}

type RevisieDetail = NonNullable<BegripRevisie["detail"]>;

function passagesZin(actie: string, d: RevisieDetail): string {
  const n = Array.isArray(d.element_ids) ? d.element_ids.length : 0;
  const basis = ACTIE[actie];
  return n ? `${basis} (${aantal(n, "passage", "passages")})` : basis;
}

const aantalKoppelingen = (d: RevisieDetail) => (Array.isArray(d.koppelingen) ? d.koppelingen.length : 0);

/** Per actie een eigen zin; `undefined` valt terug op de vaste naam van de actie. */
const REVISIE_ZIN = new Map<string, (d: RevisieDetail, actie: string) => string | undefined>([
  ["begrip-gewijzigd", (d) => {
    const velden = Array.isArray(d.velden) ? (d.velden as string[]).map((v) => VELD[v] ?? v) : [];
    return velden.length ? `Gewijzigd: ${velden.join(", ")}` : "Gewijzigd";
  }],
  ["begrip-gekoppeld", (d, actie) => passagesZin(actie, d)],
  ["begrip-aangemaakt", (d, actie) => passagesZin(actie, d)],
  // Lex naast de kaart (fase E): het voorstel, en of de analist het aanpaste.
  ["voorstel-overgenomen", (d) => {
    const veld = typeof d.veld === "string" ? (VELD[d.veld] ?? d.veld).toLowerCase() : "";
    return `${d.aangepast ? "Aangepast overgenomen" : "Overgenomen"} van Lex${veld ? `: ${veld}` : ""}`;
  }],
  ["koppeling-gewijzigd", (d) => {
    if (typeof d.beoordeling !== "string") return undefined;
    const uitkomst = BEOORDELING_LABEL[d.beoordeling as KoppelBeoordeling] ?? d.beoordeling;
    const n = aantalKoppelingen(d);
    return n ? `${n === 1 ? "Passage" : `${n} passages`} beoordeeld: ${uitkomst}` : `Passage beoordeeld: ${uitkomst}`;
  }],
  ["koppeling-bevestigd", (d) => {
    const n = aantalKoppelingen(d);
    return n > 1 ? `${n} veranderde passages bevestigd` : undefined;
  }],
  ["begrip-geaccordeerd", (d) => (typeof d.reden === "string" && d.reden ? `Geaccordeerd: ${d.reden}` : undefined)],
]);

/** Eén revisie als zin, voor de historie op de kaart. */
export function revisieZin(r: Pick<BegripRevisie, "actie" | "detail">): string {
  return REVISIE_ZIN.get(r.actie)?.(r.detail ?? {}, r.actie) ?? ACTIE[r.actie] ?? r.actie;
}

/** Een lijst als tekst met één item per regel, en terug. */
export const regels = (xs: readonly string[]) => xs.join("\n");
export const uitRegels = (tekst: string) => tekst.split("\n");

export type BegripStatusFilter = "alle" | BegripSamenvatting["status"] | "gevalideerd";

/** Gevalideerd is geen status maar een stempel op een geaccordeerd begrip (G6, K1). */
export function isGevalideerd(b: { status: string; validatie?: unknown }): boolean {
  return b.status === "geaccordeerd" && !!b.validatie;
}

/** De begrippen van het kader bij een zoekterm en status. De zoekterm kijkt naar naam, alternatieve termen en definitie. */
export function filterBegrippen<T extends Pick<BegripSamenvatting, "status" | "inhoud"> & { validatie?: unknown }>(
  begrippen: readonly T[], { term, status }: { term: string; status: BegripStatusFilter }): T[] {
  const t = term.trim().toLowerCase();
  return begrippen.filter((b) => (status === "alle" || b.status === status || (status === "gevalideerd" && isGevalideerd(b))) && (!t
    || [b.inhoud.naam, ...(b.inhoud.alternatieve_termen ?? []), b.inhoud.definitie ?? ""].some((x) => x.toLowerCase().includes(t))));
}


// --- Klasse, waardebereik en eigenaar (V2, V4) -----------------------------------------------------------------------

export const WAARDE_SOORT_LABEL: Record<WaardeSoort, string> = {
  waar_onwaar: "waar of onwaar", datum: "datum", tijdstip: "tijdstip (datum en tijd)", bedrag: "bedrag", getal: "getal",
  aantal: "aantal (geheel getal)", percentage: "percentage", duur: "duur", tekst: "tekst",
  opsomming: "een van een vaste lijst",
};

/** Welke velden bij welke soort horen, gelijk aan `MET_DECIMALEN`, `MET_EENHEID` en `GEORDEND` in
 *  `api/app/waardebereik.py` (drift-test in `lib/begrippen.test.ts`): decimalen bij een bedrag, getal of percentage; een
 *  eenheid bij een getal of een duur; een minimum en maximum bij een getal, een datum, een tijdstip of een duur (bij een
 *  duur een getal in de eenheid). */
export const SOORTEN_MET_DECIMALEN: readonly WaardeSoort[] = ["bedrag", "getal", "percentage"];
export const SOORTEN_MET_EENHEID: readonly WaardeSoort[] = ["bedrag", "getal", "aantal", "percentage", "duur"];
export const SOORTEN_MET_GRENZEN: readonly WaardeSoort[] = [
  "bedrag", "getal", "aantal", "percentage", "datum", "tijdstip", "duur",
];

/** Hoe een grens van deze soort geschreven wordt, als hint bij Vanaf en Tot en met. */
export function grensHint(soort: string): string {
  if (soort === "datum") return "DD-MM-JJJJ";
  if (soort === "tijdstip") return "DD-MM-JJJJ UU:MM";
  if (soort === "percentage") return "0 tot en met 100";
  if (soort === "duur") return "een getal in de eenheid, bijvoorbeeld 6";
  return "een getal, bijvoorbeeld 0";
}

const heeft = (lijst: readonly WaardeSoort[], soort: WaardeSoort) => lijst.includes(soort);

/** De klassen waarbij een waardebereik hoort: een kopie van `api/app/begrip_store.MET_WAARDEBEREIK` (drift-test in
 *  `lib/begrippen.test.ts`). */
export const KLASSEN_MET_WAARDEBEREIK = ["Variabele en variabelewaarde", "Parameter en parameterwaarde"] as const;

/** Hoort bij deze klasse een waardebereik? Alleen dan toont de kaart de regel *Waarde* zonder waardebereik. */
export function vraagtWaardebereik(klasse: BegripKlasse | null | undefined): boolean {
  return (KLASSEN_MET_WAARDEBEREIK as readonly string[]).includes(klasse?.klasse ?? "");
}

/** Het waardebereik in één regel: "bedrag in euro, 0 decimalen, vanaf 0" of "een van: april, mei". */
export function waardebereikZin(w: Waardebereik | null | undefined): string {
  if (!w) return "";
  const delen: string[] = [WAARDE_SOORT_LABEL[w.soort] ?? w.soort];
  if (w.eenheid) delen[0] += ` in ${w.eenheid}`;
  if (w.decimalen != null) delen.push(aantal(w.decimalen, "decimaal", "decimalen"));
  if (w.minimum && w.maximum) delen.push(`van ${w.minimum} tot en met ${w.maximum}`);
  else if (w.minimum) delen.push(`vanaf ${w.minimum}`);
  else if (w.maximum) delen.push(`tot en met ${w.maximum}`);
  let zin = delen.join(", ");
  if (w.soort === "opsomming" && w.waarden?.length) zin = `een van: ${w.waarden.join(", ")}`;
  return w.toelichting ? `${zin} (${w.toelichting})` : zin;
}

/** Wat de kaart over de klasse zegt: de klasse, en alleen als de jurist een andere koos, wat de passages zeggen. Hoeveel
 *  passages de klasse dragen staat er niet bij (melding gebruiker 17 dec 2026): de passages staan op de kaart zelf. */
export function klasseZin(k: BegripKlasse | undefined): { klasse: string; herkomst: string } {
  if (!k || !k.klasse) return { klasse: "", herkomst: "" };
  if (k.gekozen && k.gekozen !== k.afgeleid) {
    return { klasse: k.gekozen, herkomst: k.afgeleid ? `gekozen; de passages zeggen ${k.afgeleid}` : "gekozen" };
  }
  // B6: de verdieping van de klasse (de soort rechtsbetrekking, of wat een tijdsaanduiding verbijzondert).
  return { klasse: k.subtype ? `${k.klasse} (${k.subtype})` : k.klasse, herkomst: "" };
}

/** De geldigheid van een begrip in één zin (B8), met de datum zoals de werkplek hem schrijft; leeg zonder datum. */
export function geldigheidZin(i: { geldig_vanaf?: string; geldig_tot?: string }): string {
  const d = (x: string) => x.split("-").reverse().join("-");
  const van = i.geldig_vanaf ? d(i.geldig_vanaf) : "", tot = i.geldig_tot ? d(i.geldig_tot) : "";
  if (van && tot) return `van ${van} tot en met ${tot}`;
  if (van) return `vanaf ${van}`;
  return tot ? `tot en met ${tot}` : "";
}

/** Het waardebereik uit de velden van het formulier; zonder soort geen waardebereik. Een opsomming leest één waarde
 *  per regel. */
export function waardebereikUit(v: { soort: string; eenheid: string; decimalen: string; minimum: string; maximum: string;
  waarden: string; toelichting: string }): Waardebereik | null {
  if (!v.soort) return null;
  const soort = v.soort as WaardeSoort;
  const decimalen = v.decimalen.trim() === "" ? null : Number(v.decimalen);
  // Wat niet bij de soort hoort, gaat niet mee: de api weigert het (`waardebereik.grens_fout`), en na een andere soort
  // kiezen staan de oude velden nog in het formulier.
  const grenzen = heeft(SOORTEN_MET_GRENZEN, soort);
  return {
    soort, eenheid: heeft(SOORTEN_MET_EENHEID, soort) ? v.eenheid.trim() : "",
    decimalen: heeft(SOORTEN_MET_DECIMALEN, soort) && Number.isFinite(decimalen) ? decimalen : null,
    minimum: grenzen ? v.minimum.trim() : "", maximum: grenzen ? v.maximum.trim() : "", toelichting: v.toelichting.trim(),
    waarden: soort === "opsomming" ? uitRegels(v.waarden).map((x) => x.trim()).filter(Boolean) : [],
  };
}


// --- Begripskenmerken G6: interpretatiebronnen en valideren ------------------------------------------------------------

export const INTERPRETATIE_SOORT_LABEL: Record<InterpretatieSoort, string> = {
  wetsgeschiedenis: "Wetsgeschiedenis", jurisprudentie: "Jurisprudentie", beleid: "Beleid", literatuur: "Literatuur",
};

/** Waar de vindplaats van een soort uit bestaat, als hint bij het veld (de api toetst de vorm). */
export const VINDPLAATS_HINT: Record<InterpretatieSoort, string> = {
  wetsgeschiedenis: "een Kamerstuk, bijvoorbeeld Kamerstukken II 1989/90, 21287, nr. 3",
  jurisprudentie: "een ECLI, bijvoorbeeld ECLI:NL:HR:2020:123",
  beleid: "een documentnummer of de titel van de regeling",
  literatuur: "de titel en vindplaats van het stuk",
};

/** Eén interpretatiebron in één regel: "Jurisprudentie: ECLI:NL:HR:2020:123 (Hoge Raad, onherroepelijk: ja)". */
export function interpretatiebronZin(ib: Interpretatiebron): string {
  const extra = ib.soort === "jurisprudentie"
    ? [ib.instantie, ib.onherroepelijk ? `onherroepelijk: ${ib.onherroepelijk}` : ""].filter(Boolean).join(", ") : "";
  return `${INTERPRETATIE_SOORT_LABEL[ib.soort] ?? ib.soort}: ${ib.vindplaats}${extra ? ` (${extra})` : ""}`;
}

/** Een interpretatiebron uit het formulier, zonder lege velden; instantie en onherroepelijk alleen bij jurisprudentie. */
export function interpretatiebronUit(r: { soort: string; vindplaats: string; duiding: string; instantie: string;
  onherroepelijk: string }): Interpretatiebron {
  const ib: Interpretatiebron = { soort: r.soort as InterpretatieSoort, vindplaats: r.vindplaats.trim() };
  if (r.duiding.trim()) ib.duiding = r.duiding.trim();
  if (r.soort === "jurisprudentie") {
    if (r.instantie.trim()) ib.instantie = r.instantie.trim();
    if (r.onherroepelijk) ib.onherroepelijk = r.onherroepelijk as "ja" | "nee" | "onbekend";
  }
  return ib;
}

/** Waarmee een begrip gevalideerd is, alleen bij een validatie van vóór 17 dec 2026: "naspeling van scenario S01
 *  (Ouder vraagt aan)" of "review (uitvoering)". Daarna is er geen keuze meer. */
function validatieZin(v: BegripValidatie): string {
  const w = v.waarmee;
  if (!w) return "";
  if (w.soort === "naspeling") return `naspeling van scenario ${w.sid ?? ""}${w.scenario ? ` (${w.scenario})` : ""}`.trim();
  return `review (${w.discipline})`;
}

/** De stempel in één zin: "Gevalideerd door jurist op 8 dec 2026." (een oude validatie: "…, met een naspeling van
 *  scenario S01."). De toelichting staat apart. */
export function gevalideerdZin(v: BegripValidatie): string {
  const met = validatieZin(v);
  return `Gevalideerd door ${v.door} op ${datumKort(v.wanneer)}${met ? `, met een ${met}` : ""}.`;
}

/** Waarmee het begrip gevalideerd kán worden (K2: een voorstel, de analist valideert zelf). */
export function kanValiderenZin(m: ValidatieMogelijk): string {
  return `Kan gevalideerd worden: nagespeeld in scenario ${m.sid}${m.scenario ? ` (${m.scenario})` : ""} op ${datumKort(m.afgerond)}.`;
}
