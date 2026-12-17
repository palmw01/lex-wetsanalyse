// De voorstellen van Lex per veld van een begrip (spoor D, fase E): de rekenkern achter
// `KaartVoorstelKaart`, in `BegripInhoud`.
//
// Een voorstel van Lex is een eigen object bij de api (`api/app/begrip_voorstel_store.py`), geen
// wijziging: pas *Overnemen* raakt het begrip. Lex vraag je in het gesprek (de begrippen-agent, F3c);
// hier staat wat de werkplek over een voorstel zegt – welk voorstel bij welk veld hoort, hoe de herkomst
// heet, wanneer het verouderd is – zonder DOM, zodat het in vitest te toetsen is.

import { aantal } from "./aantal";
import { AANDACHTSPUNT } from "@/lib/begripVoorstellen";
import { waardebereikZin } from "@/lib/begrippen";
import type {
  Begrip, DefinitieOnderbouwing, DefinitieWaarde, Duiding, InterpretatieWaarde, KaartVeld, KaartVoorstel, TekstWaarde,
  VindplaatsSoort, WaardebereikWaarde,
} from "@/lib/types";

/** De codes van graph-qa `kaartacties.TEKST`; `kaartVoorstel.test.ts` leest die bron. */
export const AANDACHTSPUNT_LEX: Record<string, string> = {
  DEFINITIE_VIA_VERWIJZING: "De definitie staat in een regeling waarnaar een begripsbepaling van het werkgebied verwijst; controleer of ze hier geldt.",
  DEFINITIE_ELDERS: "Elders in de graaf gevonden; een verband met het werkgebied is niet aangetoond.",
  DEFINITIE_VERWIJST_DOOR: "Deze bepaling noemt alleen de term en verwijst door; de bepaling waarnaar ze verwijst was niet te lezen.",
  GEEN_VERBETERING: "Lex vond geen scherpere definitie dan de huidige.",
  MODEL_ONBRUIKBAAR: "Lex gaf geen bruikbaar antwoord.",
  DOOR_LEX_VERGELEKEN: "De vergelijking is van Lex; toets haar aan de passages van beide begrippen.",
  DOOR_LEX_VOORBEELD: "Dit voorbeeld is door Lex bedacht; toets het aan de definitie en de bepalingen waarop het rust.",
  HERHAALT_DEFINITIE: "Het voorbeeld herhaalt de definitie; het toetst de afbakening niet.",
  GEEN_TEGENVOORBEELD: "Er is geen tegenvoorbeeld; een voorbeeld dat er net buiten valt, toetst de grens.",
  DOOR_LEX_UITLEG: "Deze uitleg is door Lex geschreven; toets haar aan de definitie en de passages.",
  DOOR_LEX_TOELICHTING: "Deze toelichting is door Lex geschreven; toets haar aan de definitie en de passages.",
  DOOR_LEX_WAARDEBEREIK: "Dit waardebereik is door Lex voorgesteld; toets het aan de passages.",
  WAARDE_NIET_IN_BRON: "Een grens of waarde staat niet letterlijk in de bepalingen waarop het waardebereik rust; controleer haar aan de bron.",
  B1_LANGE_ZIN: "Een zin is langer dan 20 woorden; maak er twee zinnen van.",
  B1_TE_LANG: "De uitleg heeft meer dan vijf zinnen; houd het bij één korte alinea.",
  B1_LIJDENDE_VORM: "De uitleg gebruikt een lijdende vorm; zeg wie iets doet.",
  B1_MOEILIJK_WOORD: "De uitleg gebruikt een moeilijk woord waarvoor een gewoner woord bestaat.",
  B1_VAKTERM_ONVERKLAARD: "Een vakterm uit de definitie staat in de uitleg zonder dat die hem uitlegt.",
  B1_HERHAALT_DEFINITIE: "De uitleg herhaalt de definitie; zeg het in eigen, eenvoudige woorden.",
  TERMIJN_NIET_IN_BRON: "Het voorbeeld noemt een termijn die in geen van de gelezen bepalingen staat; is het geen feit van het geval, controleer hem dan aan de bron.",
  TERMIJN_ANDERE_BEPALING: "Het voorbeeld noemt een termijn die niet staat in de bepaling waarop het rust, wel in een andere; controleer welke bepaling het geval regelt.",
  TERMIJN_ZONDER_BRON: "Het voorbeeld noemt een termijn zonder de bepaling waarop die rust; controleer hem aan de bron.",
  VERWIJZING_NIET_GELEZEN: "Het voorbeeld verwijst naar een artikel of lid dat Lex niet las; controleer de verwijzing.",
  TOETST_ANDERE_VRAAG: "Dit voorbeeld toetst niet het begrip maar een scenario, voorwaarde of rechtsgevolg; controleer of het de afbakening van de definitie raakt.",
  SEMANTISCH_DUBBEL: "Een voorbeeld toetste hetzelfde kenmerk met hetzelfde oordeel als een ander, alleen met andere getallen of namen; het is weggelaten.",
};

/** De tekst bij een aandachtspunt; een onbekende code verschijnt als zichzelf. */
export function aandachtTekst(code: string): string {
  return AANDACHTSPUNT_LEX[code] ?? AANDACHTSPUNT[code] ?? code;
}

const PLAATS_LABEL: Record<Exclude<VindplaatsSoort, "">, string> = {
  werkgebied: "in het werkgebied",
  regeling: "in een regeling van het werkgebied",
  definitieverwijzing: "in een regeling waarnaar het werkgebied verwijst",
  elders: "elders in de graaf",
};

export const VERGELIJKING_LABEL: Record<NonNullable<TekstWaarde["vergelijking"]>, string> = {
  zelfde_betekenis: "Zelfde betekenis",
  verwant: "Verwant, maar een ander begrip",
  verschil: "Betekenisverschil",
  onbeslist: "Onbeslist",
};

/** Een voorstel voor één interpretatiebron (G12): de bron met de passage die Lex las; overnemen voegt hem toe. */
export function isInterpretatie(v: KaartVoorstel): v is KaartVoorstel & { waarde: InterpretatieWaarde } {
  return v.veld === "interpretatie";
}

/** Een voorstel voor het waardebereik: overnemen vult het in; aanpassen gaat daarna op de kaart (*Kenmerken*). */
export function isWaardebereik(v: KaartVoorstel): v is KaartVoorstel & { waarde: WaardebereikWaarde } {
  return v.veld === "waardebereik";
}

export function isDefinitie(v: KaartVoorstel): v is KaartVoorstel & { waarde: DefinitieWaarde } {
  return v.veld === "definitie";
}

/** "Onderzochte context: 7 bepalingen; ontbreekt: budget: 3; 1 open vraag" (spoor M), of null. */
export function onderzoekTekst(v: KaartVoorstel): string | null {
  const o = v.door?.onderzoek;
  if (!o) return null;
  const delen = [`Onderzochte context: ${aantal(o.onderzocht, "bepaling", "bepalingen")}`];
  if (o.ontbrekend.length) delen.push(`ontbreekt: ${o.ontbrekend.join(", ")}`);
  if (o.vragen) delen.push(aantal(o.vragen, "open betekenisvraag", "open betekenisvragen"));
  return delen.join("; ");
}

const SOORT_LABEL = { begrip: "een begrip", berekeningsresultaat: "een berekeningsresultaat",
  afleidingsregel: "een afleidingsregel", toepassingsgeval: "een toepassingsgeval" } as const;

/** "Lex duidt dit als een toepassingsgeval (specifiek); voorgestelde naam: …", of null zonder duiding. */
export function duidingTekst(v: KaartVoorstel): string | null {
  if (!isDefinitie(v) || !v.waarde.duiding) return null;
  return duidingZin(v.waarde.duiding);
}

/** De duiding in één zin: dezelfde bij het voorstel en, na het overnemen, onder de definitie. */
export function duidingZin(d: Duiding): string {
  let t = `Lex duidt dit als ${SOORT_LABEL[d.soort]} (${d.bereik})`;
  if (d.voorkeursterm) t += `; voorgestelde naam: ${d.voorkeursterm}`;
  return t;
}

/** De kop van de onderbouwing onder een overgenomen definitie: "Letterlijk uit Artikel 2, lid 1 – via een
 *  voorstel van Lex" of "Rust op 2 fragmenten uit de bron – via een betekenisgroep". */
export function onderbouwingKop(o: DefinitieOnderbouwing): string {
  if (o.aangepast) return "Waar Lex van uitging (de definitie is daarna aangepast)";
  const n = o.fragmenten.length;
  const wat = o.herkomst === "letterlijk" && (o.definitie_vindplaats || o.definitie_bron_iri)
    ? `Letterlijk uit ${o.definitie_vindplaats || o.definitie_bron_iri}`
    : `Rust op ${aantal(n, "fragment", "fragmenten")} uit de bron`;
  const via = o.voorstel_id ? "via een voorstel van Lex" : o.groep_id ? "via een betekenisgroep" : "";
  return via ? `${wat} – ${via}` : wat;
}

const VOORBEELD_LABEL = { positief: "Positief voorbeeld", tegenvoorbeeld: "Tegenvoorbeeld", grensgeval: "Grensgeval",
  afwijkend: "Afwijkend geval" } as const;

/** "Tegenvoorbeeld · toetst het begrip · kenmerk: een voorlopige aanslag", of null. */
export function voorbeeldTekst(v: KaartVoorstel): string | null {
  if (isDefinitie(v) || v.veld !== "voorbeelden") return null;
  const w = v.waarde as TekstWaarde;
  const delen = [w.soort_voorbeeld ? VOORBEELD_LABEL[w.soort_voorbeeld] : "",
    w.toetst ? `toetst ${w.toetst === "begrip" ? "het begrip" : `een ${w.toetst}`}` : "",
    w.kenmerk ? `kenmerk: ${w.kenmerk}` : ""].filter(Boolean);
  return delen.length ? delen.join(" · ") : null;
}

/** "Letterlijk uit Artikel 2, lid 1, onderdeel m – Invorderingswet 1990" / "Geformuleerd door Lex". */
export function herkomstLabel(v: KaartVoorstel): string {
  if (isInterpretatie(v)) return "Gevonden door Lex";
  if (!isDefinitie(v)) return v.veld === "voorbeelden" ? "Bedacht door Lex" : "Voorgesteld door Lex";
  const w = v.waarde;
  if (w.herkomst === "letterlijk") {
    const plek = w.definitie_vindplaats || w.definitie_bron_iri;
    const waar = w.vindplaats_soort && w.vindplaats_soort !== "werkgebied" ? ` (${PLAATS_LABEL[w.vindplaats_soort]})` : "";
    return `Letterlijk uit ${plek}${waar}`;
  }
  if (w.herkomst === "samengesteld") {
    const n = w.fragmenten.length;
    return `Samengesteld uit de bron (${aantal(n, "fragment", "fragmenten")})`;
  }
  return "Geformuleerd door Lex";
}

/** Bij het veld definitie op de kaart: wie de bewaarde definitie voorstelde. */
export function definitieDoor(inhoud: Begrip["inhoud"]): string {
  if (!inhoud.definitie?.trim()) return "";
  if (inhoud.definitie_door === "lex") return "Van Lex overgenomen";
  if (inhoud.definitie_door === "analist") return "Door de analist";
  return "";
}

/** De open voorstellen per veld, in de volgorde van de api (nieuwste run eerst, dan de volgorde van Lex). */
export function openPerVeld(voorstellen: readonly KaartVoorstel[]): Record<KaartVeld, KaartVoorstel[]> {
  const uit: Record<KaartVeld, KaartVoorstel[]> = {
    definitie: [], uitleg: [], context: [], voorbeelden: [], interpretatie: [], waardebereik: [],
  };
  for (const v of voorstellen) if (v.status === "open") uit[v.veld].push(v);
  return uit;
}

/** De tekst die een voorstel draagt, voor het voorstel zelf en voor *Aanpassen*. Bij een interpretatiebron is dat de
 *  duiding: de bron en de passage pas je niet aan. */
export function voorstelTekst(v: KaartVoorstel): string {
  if (isInterpretatie(v)) return v.waarde.bron.duiding ?? "";
  if (isWaardebereik(v)) return waardebereikZin(v.waarde.waardebereik);
  return isDefinitie(v) ? v.waarde.definitie : (v.waarde as TekstWaarde).tekst;
}

/** B-6: rust dit voorstel op een voorgestelde definitie van Lex (niet op de bewaarde), dan de zin die dat zegt –
 *  "rust op de voorgestelde definitie" zolang die open staat, en na overnemen dat ze nu de definitie is. Null als
 *  het op de bewaarde definitie rust, of als het verouderd is (dan toont de kaart toen, nu en het voorstel). */
export function rustOp(v: KaartVoorstel): string | null {
  if (isDefinitie(v) || !v.basis.voorstel_id || v.verouderd) return null;
  if (v.wacht_op_definitie) {
    return "Rust op de voorgestelde definitie. Neem die eerst over; neem je haar niet of anders over, dan vervalt dit voorstel.";
  }
  return "Rust op de voorgestelde definitie, die je hebt overgenomen.";
}

/** Waarom een verouderd voorstel verouderd is: de definitie veranderde, of de voorgestelde werd niet (zo) overgenomen. */
export function verouderdReden(v: KaartVoorstel): string {
  if (!isDefinitie(v) && v.basis.voorstel_id) {
    return "Dit rust op een voorgestelde definitie die je niet, of anders, hebt overgenomen. Er wordt niets overschreven: vergelijk en kies opnieuw.";
  }
  return "De definitie veranderde nadat Lex dit voorstelde. Er wordt niets overschreven: vergelijk en kies opnieuw.";
}

/** De 409 bij een veranderde definitie: wat er stond, wat er staat, wat Lex voorstelde. */
export interface Verouderd {
  voorstelId: string;
  toen: string;
  nu: string;
  voorstel: string;
}

export function verouderdUit(e: unknown, voorstelId: string): Verouderd | null {
  const d = (e as { status?: number; data?: Record<string, unknown> } | null)?.data;
  if ((e as { status?: number })?.status !== 409 || d?.fout !== "voorstel_verouderd") return null;
  // Bij een uitleg, toelichting of voorbeeld op een voorgestelde definitie (B-6) draagt het voorstel een tekst.
  const def = (x: unknown) => {
    const w = x as { definitie?: string; tekst?: string } | undefined;
    return w?.definitie ?? w?.tekst ?? "";
  };
  return { voorstelId, toen: def(d.toen), nu: def(d.nu), voorstel: def(d.voorstel) };
}
