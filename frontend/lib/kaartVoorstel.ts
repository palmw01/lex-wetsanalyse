// De voorstellen van Lex per veld of blok van een object (spoor D, fase E; ADR-021 bijlage B): de rekenkern achter
// `KaartVoorstelKaart` en `VanLex`, voor een begrip (`BegripInhoud`) en een regel (`RegelInhoud`, met
// `lib/regelKaartVoorstel.ts`).
//
// Een voorstel van Lex is een eigen object bij de api (`api/app/begrip_voorstel_store.py`, `regel_kaart*.py`), geen
// wijziging: pas *Overnemen* raakt het object. De kaart zelf is objectneutraal: ze leest een `VoorstelBeeld`, en per
// object maakt één functie dat beeld (`begripBeeld` hieronder, `regelBeeld` voor een regel). Lex vraag je in het gesprek (de begrippen-agent, F3c);
// hier staat wat de werkplek over een voorstel zegt – welk voorstel bij welk veld hoort, hoe de herkomst
// heet, wanneer het verouderd is – zonder DOM, zodat het in vitest te toetsen is.

import { aantal } from "./aantal";
import { AANDACHTSPUNT } from "@/lib/begripVoorstellen";
import { interpretatiebronZin, waardebereikZin } from "@/lib/begrippen";
import type {
  Begrip, DefinitieOnderbouwing, DefinitieWaarde, Duiding, InterpretatieWaarde, KaartVeld, KaartVoorstel, TekstWaarde,
  VindplaatsSoort, VoorbeeldOordeel, WaardebereikWaarde,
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

/** De open voorstellen per blok, in de volgorde van de api (nieuwste run eerst, dan de volgorde van Lex). Elk blok uit
 *  `blokken` staat erin, ook leeg; een voorstel voor een onbekend blok valt weg. */
export function openPerBlok<V extends { status: string }, B extends string>(
  voorstellen: readonly V[], blokVan: (v: V) => B, blokken: readonly B[],
): Record<B, V[]> {
  const uit = Object.fromEntries(blokken.map((b) => [b, [] as V[]])) as Record<B, V[]>;
  for (const v of voorstellen) if (v.status === "open") uit[blokVan(v)]?.push(v);
  return uit;
}

const KAART_VELDEN: readonly KaartVeld[] = ["definitie", "uitleg", "context", "voorbeelden", "interpretatie", "waardebereik"];

/** De open voorstellen per veld van een begrip. */
export function openPerVeld(voorstellen: readonly KaartVoorstel[]): Record<KaartVeld, KaartVoorstel[]> {
  return openPerBlok(voorstellen, (v) => v.veld, KAART_VELDEN);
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

/** De 409 `voorstel_verouderd`: wat er stond, wat er staat, wat Lex voorstelde, als leestekst. */
export interface Verouderd {
  voorstelId: string;
  toen: string;
  nu: string;
  voorstel: string;
}

/** De tekst van een definitie, of bij een uitleg, toelichting of voorbeeld op een voorgestelde definitie (B-6) de tekst. */
const definitieOfTekst = (x: unknown): string => {
  const w = x as { definitie?: string; tekst?: string } | undefined;
  return w?.definitie ?? w?.tekst ?? "";
};

/** Leest de 409 `voorstel_verouderd`; `tekst` maakt van toen, nu en voorstel leestekst (bij een regel: de gevallen). */
export function verouderdUit(e: unknown, voorstelId: string, tekst: (x: unknown) => string = definitieOfTekst): Verouderd | null {
  const d = (e as { status?: number; data?: Record<string, unknown> } | null)?.data;
  if ((e as { status?: number })?.status !== 409 || d?.fout !== "voorstel_verouderd") return null;
  return { voorstelId, toen: tekst(d.toen), nu: tekst(d.nu), voorstel: tekst(d.voorstel) };
}

// --- Het beeld van één voorstel, voor elk object --------------------------------------------------------------------

/** Alles wat `KaartVoorstelKaart` over een voorstel zegt, zonder te weten of het bij een begrip of een regel hoort. */
export interface VoorstelBeeld {
  id: string;
  aandacht: "groen" | "geel";
  /** "Letterlijk uit …", "Bedacht door Lex": achter "Voorstel van Lex ·". */
  herkomst: string;
  /** Kort, voor de naam van het kaartje ("Voorstel van Lex: …"). */
  label: string;
  /** De voorgestelde tekst: wat er staat als het voorstel geen eigen weergave heeft, en het begin van *Aanpassen*. */
  tekst: string;
  aanpasbaar: boolean;
  /** De naam van het veld bij *Aanpassen*. */
  aanpasLabel: string;
  aanpasRijen: number;
  /** Een zin onder het veld zodra de aangepaste tekst afwijkt van `behalve` (een aangepaste definitie heet geformuleerd). */
  aanpasNotitie: { tekst: string; behalve: string } | null;
  /** Bij een voorbeeld van een begrip: het verwachte oordeel, te kiezen bij *Aanpassen*. */
  oordeel?: VoorbeeldOordeel;
  /** Rust het op een voorstel dat nog open staat: dan neemt de kaart niets over. */
  wacht: boolean;
  /** Zegt de api dat het verouderd is (zonder 409)? */
  verouderd: boolean;
  /** Waarop het rust, als dat een voorstel van Lex is; met de tekst ervan. */
  rustOp: { zin: string; tekst: string; id: string } | null;
  verouderdReden: string;
  /** Wat er stond toen Lex het voorstelde, en wat er nu staat (de vergelijking bij verouderd). */
  toen: string;
  nu: string;
  /** Wat er staat als toen of nu leeg is ("geen definitie"). */
  leeg: string;
  /** De uitleg bij *Toch overnemen*. */
  tochZin: string;
  /** "Sla eerst je wijzigingen op; …" en "Het … is geaccordeerd; …". */
  onbewaardZin: string;
  geaccordeerdZin: string;
  motivatie: string;
  fragmenten: { id: string; tekst: string }[];
  /** Een regel over wat Lex nog meer onderzocht (spoor M), of null. */
  onderzoek: string | null;
  /** De aandachtspunten als leestekst. */
  aandachtspunten: string[];
}

/** Het beeld van een voorstel bij een begrip: hetzelfde gedrag als vóór de regel erbij kwam. */
export function begripBeeld(v: KaartVoorstel): VoorstelBeeld {
  const def = isDefinitie(v);
  const tekst = voorstelTekst(v);
  const rust = rustOp(v);
  const w = v.waarde as TekstWaarde;
  return {
    id: v.id, aandacht: v.aandacht, herkomst: herkomstLabel(v),
    label: (isInterpretatie(v) ? interpretatiebronZin(v.waarde.bron) : tekst).slice(0, 80),
    tekst, aanpasbaar: !isWaardebereik(v),
    aanpasLabel: def ? "Aangepaste definitie" : "Aangepaste tekst", aanpasRijen: def ? 3 : 2,
    aanpasNotitie: def ? { tekst: "Een aangepaste definitie wordt “geformuleerd”, door de analist.", behalve: v.waarde.definitie } : null,
    ...(v.veld === "voorbeelden" ? { oordeel: w.oordeel ?? "wel" } : {}),
    wacht: !!v.wacht_op_definitie, verouderd: !!v.verouderd,
    rustOp: rust ? { zin: rust, tekst: v.basis.definitie, id: v.basis.voorstel_id ?? "" } : null,
    verouderdReden: verouderdReden(v), toen: v.basis.definitie, nu: v.nu?.definitie ?? "", leeg: "geen definitie",
    tochZin: "“Toch overnemen” vervangt de definitie die er nu staat door het voorstel.",
    onbewaardZin: "Sla eerst je wijzigingen op; overnemen werkt op het bewaarde begrip.",
    geaccordeerdZin: "Het begrip is geaccordeerd; overnemen maakt het weer een concept.",
    motivatie: v.motivatie, fragmenten: v.waarde.fragmenten ?? [], onderzoek: onderzoekTekst(v),
    aandachtspunten: v.aandachtspunten.map(aandachtTekst),
  };
}
