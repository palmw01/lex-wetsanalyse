// Lex werkt een regel uit (ADR-021 bijlage B): de rekenkern achter de voorstellen onder de blokken van de regelpagina.
// Een voorstel wijzigt niets; pas *Overnemen* door de jurist raakt de regel, langs het gewone schrijfpad (revisie,
// audit). Hier staat wat de werkplek over een voorstel zegt – bij welk blok het hoort, hoe het als tekst leest, waarop
// het rust, wanneer het verouderd is – zonder DOM. De kaart zelf is `KaartVoorstelKaart`, dezelfde als bij een begrip:
// `regelBeeld` maakt het beeld waarop ze werkt.

import { aandachtTekst, openPerBlok, type VoorstelBeeld } from "./kaartVoorstel";
import { interpretatiebronZin } from "./begrippen";
import { VERBAND_LABEL, isGroep, type Geval, type Regel } from "./regels";
import { voorspellingTekst, wijktAf, type RegelVoorbeeld } from "./regelVoorbeelden";
import { termenTekst, type TermKeuze } from "./termen";
import type {
  GeciteerdeBron, Interpretatiebron, RegelKaartActie, RegelKaartBlok, RegelKaartRun, RegelKaartVoorstel, RegelKaartVoorstellenAntwoord,
  RegelVoorbeeldVoorstel,
} from "./types";

/** De blokken in de volgorde van de pagina. */
export const REGEL_KAART_BLOKKEN: readonly RegelKaartBlok[] = ["gevallen", "uitleg", "toelichting", "interpretatie", "voorbeelden"];

/** Welke actie welk blok vult: `regel` levert de gevallen. */
export const ACTIE_VAN_BLOK: Record<RegelKaartBlok, RegelKaartActie> = {
  gevallen: "regel", uitleg: "uitleg", toelichting: "toelichting", interpretatie: "interpretatie", voorbeelden: "voorbeelden",
};

/** Hoe een blok in een zin heet (met lidwoord), en of het voorstel er iets vervangt of aan toevoegt. */
const BLOK: Record<RegelKaartBlok, { naam: string; meervoud: boolean; vervangt: boolean }> = {
  gevallen: { naam: "de gevallen", meervoud: true, vervangt: true },
  uitleg: { naam: "de uitleg", meervoud: false, vervangt: true },
  toelichting: { naam: "de toelichting", meervoud: false, vervangt: true },
  interpretatie: { naam: "de interpretatiebronnen", meervoud: true, vervangt: false },
  voorbeelden: { naam: "de voorbeelden", meervoud: true, vervangt: false },
};

/** Alleen een uitleg of toelichting pas je aan vóór het overnemen; gevallen, bronnen en voorbeelden bewerk je daarna
 *  op het blok zelf (bewerken gebeurt op het artefact). */
export const isAanpasbaar = (blok: RegelKaartBlok): boolean => blok === "uitleg" || blok === "toelichting";

/** Vervangt overnemen wat er staat (en kan het dus verouderen), of voegt het toe? */
export const vervangt = (blok: RegelKaartBlok): boolean => BLOK[blok].vervangt;

/** De open voorstellen per blok. */
export function openPerRegelBlok(voorstellen: readonly RegelKaartVoorstel[]): Record<RegelKaartBlok, RegelKaartVoorstel[]> {
  return openPerBlok(voorstellen, (v) => v.blok, REGEL_KAART_BLOKKEN);
}

/** De laatste run per actie, of de api ze nu als object of als lijst geeft. */
export function runsPerActie(a: RegelKaartVoorstellenAntwoord | null): Partial<Record<RegelKaartActie, RegelKaartRun>> {
  const r = a?.runs;
  if (!r) return {};
  if (!Array.isArray(r)) return r;
  const uit: Partial<Record<RegelKaartActie, RegelKaartRun>> = {};
  for (const run of r) uit[run.actie] ??= run;
  return uit;
}

/** Wat er onder een blok staat over een run van Lex: hij werkt eraan, of het mislukte (met de reden). Een klare run zegt
 *  niets: zijn voorstellen staan er. */
export function runZin(run: RegelKaartRun | undefined): { soort: "bezig" | "mislukt"; tekst: string } | null {
  if (!run) return null;
  if (run.status === "wacht" || run.status === "loopt") return { soort: "bezig", tekst: "Lex werkt dit uit…" };
  if (run.status === "mislukt") {
    const reden = (run.melding || run.reden || "").trim();
    return { soort: "mislukt", tekst: `Lex kon dit niet uitwerken${reden ? `: ${reden}` : "."}` };
  }
  return null;
}

// --- De waarde van een blok ------------------------------------------------------------------------------------------

/** De gevallen uit een waarde: de lijst zelf, of `{gevallen}`. */
export function alsGevallen(x: unknown): Geval[] | null {
  if (Array.isArray(x)) return x as Geval[];
  const g = (x as { gevallen?: unknown } | null)?.gevallen;
  return Array.isArray(g) ? (g as Geval[]) : null;
}

/** Een tekst uit een waarde: de tekst zelf, of `{tekst}`. */
export function alsTekst(x: unknown): string {
  if (typeof x === "string") return x;
  const t = (x as { tekst?: unknown } | null)?.tekst;
  return typeof t === "string" ? t : "";
}

/** Een voorgestelde bron uit een waarde: `{bron, passage}` (de wire van 7a), of een geciteerde bron met haar passage. */
export function alsBron(x: unknown): { bron: Interpretatiebron; passage: string } | null {
  const o = x as { bron?: unknown; passage?: unknown; interpretatiebron?: unknown } | null;
  const b = o?.bron ?? o?.interpretatiebron ?? x;
  if (!b || typeof b !== "object" || !("vindplaats" in b)) return null;
  const passage = typeof o?.passage === "string" ? o.passage : (b as GeciteerdeBron).passage ?? "";
  return { bron: b as Interpretatiebron, passage };
}

/** Een voorbeeldrij uit een waarde: de rij zelf, of `{voorbeeld}`. */
export function alsVoorbeeld(x: unknown): RegelVoorbeeldVoorstel | null {
  const v = (x as { voorbeeld?: unknown } | null)?.voorbeeld ?? x;
  if (!v || typeof v !== "object" || !Array.isArray((v as { waarden?: unknown }).waarden)) return null;
  const r = v as Partial<RegelVoorbeeldVoorstel>;
  return { waarden: r.waarden ?? [], uitvoer: r.uitvoer ?? "", toelichting: r.toelichting ?? "" };
}

/** Eén geval als leestekst: "Geval 2: uitkomst, indien aan alle volgende voorwaarden is voldaan: a; niet b". */
export function gevalTekst(g: Geval, nr: number, keuzes: readonly TermKeuze[]): string {
  const kop = `${g.label || `Geval ${nr}`}: ${termenTekst(g.uitkomst ?? [], keuzes) || "(geen uitkomst)"}`;
  const delen = g.voorwaarden?.delen ?? [];
  if (!delen.length) return kop;
  const vw = (v: { termen: Geval["uitkomst"]; niet?: boolean }) => `${v.niet ? "niet " : ""}${termenTekst(v.termen, keuzes)}`;
  const zin = delen.map((d) => isGroep(d)
    ? `(${VERBAND_LABEL[d.verband]}: ${d.voorwaarden.map(vw).join(", ")})` : vw(d)).join("; ");
  return `${kop}, indien ${VERBAND_LABEL[g.voorwaarden!.verband]} is voldaan: ${zin}`;
}

/** De gevallen als leestekst, één per regel. */
export function gevallenTekst(gevallen: readonly Geval[], keuzes: readonly TermKeuze[]): string {
  return gevallen.map((g, i) => gevalTekst(g, i + 1, keuzes)).join("\n");
}

/** De naam van een begrip in de regel (uit de keuzes van de terminvoer), of "onbekend begrip". */
function begripNaamUit(id: string, keuzes: readonly TermKeuze[]): string {
  const k = keuzes.find((x) => x.soort === "begrip" && x.begrip_id === id);
  return k && k.soort === "begrip" ? k.naam : "onbekend begrip";
}

/** Een voorbeeldrij als leestekst: "inkomen = 1000, leeftijd = 30 → WAAR". */
export function voorbeeldRijTekst(v: RegelVoorbeeldVoorstel, keuzes: readonly TermKeuze[]): string {
  const invoer = v.waarden.map((w) => `${begripNaamUit(w.begrip_id, keuzes)} = ${w.waarde}`).join(", ");
  return `${invoer || "(geen invoer)"} → ${v.uitvoer || "(geen uitvoer)"}`;
}

/** De waarde van een blok als leestekst: voor het voorstel, voor *Aanpassen* en voor toen/nu bij een verouderd voorstel. */
export function blokTekst(blok: RegelKaartBlok, x: unknown, keuzes: readonly TermKeuze[]): string {
  if (blok === "gevallen") {
    const g = alsGevallen(x);
    return g ? gevallenTekst(g, keuzes) : alsTekst(x);
  }
  if (blok === "interpretatie") {
    const b = alsBron(x);
    return b ? interpretatiebronZin(b.bron) : "";
  }
  if (blok === "voorbeelden") {
    const v = alsVoorbeeld(x);
    return v ? voorbeeldRijTekst(v, keuzes) : "";
  }
  return alsTekst(x);
}

/** `toen` of `nu` uit een 409 `voorstel_verouderd` als leestekst: gevallen (een lijst; ook bij een voorstel op
 *  voorgestelde gevallen, welk blok het ook is) of een tekst (uitleg, toelichting). */
export function verouderdTekst(blok: RegelKaartBlok, x: unknown, keuzes: readonly TermKeuze[]): string {
  if (Array.isArray(x)) return gevallenTekst(x as Geval[], keuzes);
  if (typeof x === "string") return x;
  return blokTekst(blok, x, keuzes);
}

/** Wat er toen stond, uit `basis`: bij een voorstel op voorgestelde gevallen die gevallen, anders het blok zelf. */
export function toenTekst(v: RegelKaartVoorstel, keuzes: readonly TermKeuze[]): string {
  const b = v.basis ?? { revisie: 0 };
  if (opVoorstelId(v)) return gevallenTekst((b.op_gevallen ?? []) as Geval[], keuzes);
  if (v.blok === "gevallen") return gevallenTekst((b.gevallen ?? []) as Geval[], keuzes);
  return b.tekst ?? "";
}

/** Wat er nu in het blok van de regel staat, als leestekst (de vergelijking bij een verouderd voorstel). Rust het voorstel op
 *  voorgestelde gevallen, dan zijn dat de gevallen van de regel. */
export function nuTekst(regel: Regel, blok: RegelKaartBlok, keuzes: readonly TermKeuze[], opGevallen = false): string {
  const i = regel.inhoud;
  if (blok === "gevallen" || opGevallen) return gevallenTekst(i.gevallen ?? [], keuzes);
  if (blok === "uitleg") return i.uitleg ?? "";
  if (blok === "toelichting") return i.toelichting ?? "";
  return "";
}

// --- Een voorbeeld: Lex naast code -----------------------------------------------------------------------------------

/** Bij een voorbeeld: wat Lex verwacht, wat code rekent, en of die twee verschillen (dan is het voorstel geel). */
export function voorbeeldVergelijking(v: RegelKaartVoorstel): { lex: string; code: string | null; reden: string; wijktAf: boolean } | null {
  const rij = v.blok === "voorbeelden" ? alsVoorbeeld(v.waarde) : null;
  if (!rij) return null;
  const p = v.voorspelling ? { nr: 0, ...v.voorspelling } : undefined;
  const code = voorspellingTekst(p);
  return {
    lex: rij.uitvoer.trim(), code,
    reden: p && !p.kan && !code ? p.reden.trim() : "",
    wijktAf: wijktAf({ uitvoer: rij.uitvoer } as RegelVoorbeeld, p),
  };
}

// --- Het beeld voor de kaart -----------------------------------------------------------------------------------------

/** Rust het op voorgestelde gevallen van Lex (`op_voorstel_id`), dan de zin die dat zegt; null als het verouderd is. */
/** Het voorstel `gevallen` waarop dit rust (`op_voorstel`, of `basis.voorstel_id`), of "". */
export const opVoorstelId = (v: RegelKaartVoorstel): string => v.op_voorstel?.id || v.basis?.voorstel_id || "";

export function regelRustOp(v: RegelKaartVoorstel): string | null {
  if (!opVoorstelId(v) || v.verouderd) return null;
  if (v.wacht_op_regel) {
    return "Rust op de voorgestelde gevallen. Neem die eerst over; neem je ze niet of anders over, dan vervalt dit voorstel.";
  }
  return "Rust op de voorgestelde gevallen, die je hebt overgenomen.";
}

/** Waarom een verouderd voorstel verouderd is. */
export function regelVerouderdReden(v: RegelKaartVoorstel): string {
  if (opVoorstelId(v)) {
    return "Dit rust op voorgestelde gevallen die je niet, of anders, hebt overgenomen. Er wordt niets overschreven: vergelijk en kies opnieuw.";
  }
  const b = BLOK[v.blok];
  const wat = b.naam.charAt(0).toUpperCase() + b.naam.slice(1);
  return `${wat} ${b.meervoud ? "veranderden" : "veranderde"} nadat Lex dit voorstelde. Er wordt niets overschreven: vergelijk en kies opnieuw.`;
}

const HERKOMST: Record<RegelKaartBlok, string> = {
  gevallen: "Opgesteld door Lex", uitleg: "Geformuleerd door Lex", toelichting: "Geformuleerd door Lex",
  interpretatie: "Gevonden door Lex", voorbeelden: "Bedacht door Lex",
};

/** Het beeld van een voorstel bij een regel. `regel` en `keuzes` geven de namen van de begrippen en wat er nu staat. */
export function regelBeeld(v: RegelKaartVoorstel, regel: Regel, keuzes: readonly TermKeuze[]): VoorstelBeeld {
  const tekst = blokTekst(v.blok, v.waarde, keuzes);
  const rust = regelRustOp(v);
  const b = BLOK[v.blok];
  return {
    id: v.id, aandacht: v.aandacht, herkomst: HERKOMST[v.blok], label: tekst.slice(0, 80), tekst,
    aanpasbaar: isAanpasbaar(v.blok), aanpasLabel: v.blok === "uitleg" ? "Aangepaste uitleg" : "Aangepaste toelichting",
    aanpasRijen: 3, aanpasNotitie: null,
    wacht: !!v.wacht_op_regel, verouderd: !!v.verouderd,
    rustOp: rust ? { zin: rust, tekst: "", id: opVoorstelId(v) } : null,
    verouderdReden: regelVerouderdReden(v),
    toen: toenTekst(v, keuzes), nu: nuTekst(regel, v.blok, keuzes, !!opVoorstelId(v)), leeg: `geen ${b.naam.slice(3)}`,
    tochZin: b.vervangt
      ? `“Toch overnemen” vervangt ${b.naam} die er nu ${b.meervoud ? "staan" : "staat"} door het voorstel.`
      : `“Toch overnemen” voegt het voorstel toe aan ${b.naam}.`,
    onbewaardZin: "Sla eerst je wijzigingen op; overnemen werkt op de bewaarde regel.",
    geaccordeerdZin: "De regel is geaccordeerd; overnemen maakt hem weer een concept.",
    motivatie: v.motivatie ?? "", fragmenten: [], onderzoek: null,
    aandachtspunten: (v.aandachtspunten ?? []).map(aandachtTekst),
  };
}
