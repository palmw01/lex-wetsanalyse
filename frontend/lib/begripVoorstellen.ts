// Rekenkern van de voorstellen van Lex (spoor D, levering 3a; per term in `begripTermen.ts`): wat een
// overname wordt, en de woorden waarmee de werkplek de uitkomst van de keten noemt. Puur, voor vitest.

import { aantal } from "./aantal";
import type {
  Aanpassing, AkkoordInvoer, Betekenisgroep, DefinitieHerkomst, GroepBesluit, GroepenAntwoord,
  KaartFragment, ModelOordeelSoort, Passage, TwijfelVraag,
} from "./types";

/** De vraag die in het gesprek komt te staan; graph-qa herkent hem ook zonder `modus` (fase C). */
export const MEEDENK_PROMPT = "Denk mee over de begrippen";

export const HERKOMST_LABEL: Record<DefinitieHerkomst, string> = {
  letterlijk: "letterlijk uit de wet",
  samengesteld: "samengesteld uit de bron",
  geformuleerd: "geformuleerd door Lex",
};

/** Het advies van Lex bij een twijfelvraag, in gewone woorden. */
export const OORDEEL_LABEL: Record<ModelOordeelSoort, string> = {
  zelfde_betekenis: "hetzelfde begrip",
  verwant_ander_begrip: "verwant, maar een ander begrip",
  betekenisverschil: "andere betekenis",
  onbeslist: "geen uitsluitsel",
};

/** De aandachtspunten van een concept-kaart – dezelfde codes en teksten als graph-qa
 *  `begrippen_pipeline/toetsen.py` (`TEKST`); `begripVoorstellen.test.ts` bewaakt dat. */
export const AANDACHTSPUNT: Record<string, string> = {
  FRAGMENT_ONBEKEND: "De definitie noemt een fragment dat niet in het manifest bestaat.",
  FRAGMENT_NIET_LETTERLIJK: "Een fragment staat niet letterlijk op zijn plek in de bron.",
  LETTERLIJK_NIET_IN_BRON: "De 'letterlijke' definitie staat niet zo in haar bron.",
  SAMENGESTELD_NIET_UIT_FRAGMENTEN: "De samengestelde definitie is meer dan haar fragmenten.",
  CIRCULAIR: "De definitie gebruikt de naam van het begrip zelf.",
  REKENREGEL: "Dit leest als een rekenregel of hoeveelheid, niet als een definitie.",
  GEMENGDE_KLASSEN: "De passages hebben verschillende JAS-klassen; controleer of het één begrip is.",
  GEEN_BEGRIP: "De passages zijn tijdsaanduidingen, parameters of operatoren; dat is meestal geen begrip.",
  GEEN_DEFINITIE: "Er is nog geen definitie voorgesteld.",
  MODEL_GEEN_DEFINITIE: "Lex gaf voor deze groep geen bruikbare definitie.",
  CIRCULAIR_VERWORPEN: "Lex formuleerde een definitie met de naam van het begrip zelf; die is niet overgenomen.",
  DOOR_LEX_GEFORMULEERD: "De definitie is door Lex geformuleerd; toets haar aan de passages.",
  NAAM_MET_ONTKENNING: "De naam bevat een ontkenning; in een regel geeft dat later een dubbele ontkenning.",
  NAAM_MET_AFKORTING: "De naam bevat een afkorting; schrijf haar voluit, tenzij de wet haar zo gebruikt.",
  ALGEMENE_NAAM_SPECIFIEKE_DEFINITIE: "De naam is algemeen, maar de definitie beschrijft één variant uit parallelle bepalingen; kies een specifiekere naam of een algemenere definitie.",
  RECHTSGEVOLG_IN_DEFINITIE: "De definitie noemt een rechtsgevolg (wat er met het begrip gebeurt); dat hoort niet in de omschrijving.",
  AFLEIDING_IN_DEFINITIE: "De definitie beschrijft een afleiding of verrekening; die is een eigen begrip ('bepalen …').",
  ONDERBOUWING_EEN_VOORKOMEN: "De onderbouwing komt uit één bepaling, terwijl de term ook elders in de onderzochte context staat.",
  FRAGMENT_ONDERSTEUNT_NIET: "Een gekozen fragment deelt geen inhoudswoord met de definitie; controleer of het haar draagt.",
  TEGENBEWIJS_IN_ONDERZOEK: "Het onderzoek vond een andere definitie of kwalificatie die deze term raakt; vergelijk ze.",
  CONTEXT_NIET_ONDERZOCHT: "Niet alle context is onderzocht; de definitie kan iets missen.",
  ONVOLDOENDE_BEWIJS: "Lex vond onvoldoende bewijs voor een definitie; de motivatie zegt wat er ontbreekt.",
};

/** De aandachtspunten om te tonen: "geen definitie" naast "Lex gaf geen definitie" zegt twee keer
 *  hetzelfde. Een onbekende code blijft zichtbaar als code. */
/** De reden van de poort (`begrip_store.poort`) als er geen definitie is; de termpagina laat haar weg zodra de analist
 *  er zelf een invult. */
export const GEEN_DEFINITIE_REDEN = "Er is nog geen definitie.";

export function aandachtspunten(codes: readonly string[]): string[] {
  const dubbel = codes.includes("MODEL_GEEN_DEFINITIE") || codes.includes("CIRCULAIR_VERWORPEN");
  return codes.filter((c) => !(dubbel && c === "GEEN_DEFINITIE")).map((c) => AANDACHTSPUNT[c] ?? c);
}

/** De definitie van een groep: uit de kaart als die er is (fase C), anders de letterlijke van de keten. */
export interface GroepDefinitie {
  tekst: string;
  herkomst: DefinitieHerkomst;
  vindplaats: string;
  fragmenten: KaartFragment[];
}

export function groepDefinitie(g: Betekenisgroep): GroepDefinitie | null {
  const k = g.kaart;
  if (k?.definitie && k.herkomst)
    return { tekst: k.definitie, herkomst: k.herkomst, vindplaats: k.definitie_vindplaats, fragmenten: k.fragmenten };
  if (g.voorstel.definitie)
    return { tekst: g.voorstel.definitie, herkomst: "letterlijk", vindplaats: g.voorstel.definitie_vindplaats ?? "", fragmenten: [] };
  return null;
}

/** De twijfelvragen die nog een antwoord vragen: na de verdieping alleen de vragen die open bleven. */
export function openVragen(data: GroepenAntwoord | null): TwijfelVraag[] {
  const vragen = data?.run?.uitkomst?.vragen ?? [];
  const open = data?.verdieping?.vragen_open;
  return open ? vragen.filter((v) => open.includes(v.kandidaat_id)) : vragen;
}

/** Groen: de wet legt het verband zelf (een definitie, "bedoeld in"). Geel: er is ook iets dat
 *  ertegen pleit; de jurist beslist. Kleur draagt het nooit alleen. */
export const AANDACHT_LABEL: Record<"groen" | "geel", string> = {
  groen: "door de wet onderbouwd",
  geel: "vraagt een oordeel",
};

export const BESLUIT_LABEL: Record<GroepBesluit, string> = {
  open: "open",
  overgenomen: "overgenomen",
  gekoppeld: "gekoppeld aan een begrip",
  afgewezen: "afgewezen",
  geparkeerd: "geparkeerd",
};

const OPEN = (g: Betekenisgroep) => g.besluit === "open" || g.besluit === "geparkeerd";

/** De overname voor de api: één of meer groepen, met de gekozen leden. Zijn alle leden gekozen, dan
 *  hoeven ze niet mee (de api neemt dan de hele groep); is het een deel, dan is het splitsen. */
export function overnameVoor(
  groepen: readonly Betekenisgroep[],
  gekozen: ReadonlySet<string>,
  naam: string,
  metDefinitie: boolean,
): { groep_ids: string[]; naam: string; element_ids?: string[]; met_definitie: boolean } {
  const alle = groepen.flatMap((g) => g.leden.map((l) => l.element_id));
  const leden = alle.filter((e) => gekozen.has(e));
  return {
    groep_ids: groepen.map((g) => g.id),
    naam: naam.trim(),
    ...(leden.length === alle.length ? {} : { element_ids: leden }),
    met_definitie: metDefinitie,
  };
}

/** De groepen waar beide passages van een twijfelvraag in staan en die nog open zijn – die zet
 *  "samen" klaar om te combineren. */
export function groepenVanVraag(vraag: TwijfelVraag, groepen: readonly Betekenisgroep[]): string[] {
  const in_ = (e: string) => groepen.find((g) => OPEN(g) && g.leden.some((l) => l.element_id === e))?.id;
  const ids = [in_(vraag.van), in_(vraag.naar)].filter((x): x is string => !!x);
  return [...new Set(ids)];
}

/** Een passage in één regel: "“tekst” (vindplaats)". Ontbreekt hij, dan het id – liever zichtbaar
 *  onbekend dan stil weg. */
export function passageTekst(e: string, passages: Record<string, Passage>, groepen: readonly Betekenisgroep[] = []): string {
  const p = passages[e] ?? groepen.flatMap((g) => g.leden).find((l) => l.element_id === e);
  return p ? `“${kortCitaat(p.tekst)}”${p.vindplaats ? ` (${p.vindplaats})` : ""}` : e;
}

/** Een markering kan een hele zin zijn; in een vraag ("Horen … en … bij hetzelfde begrip?") is dat onleesbaar. Kort af
 *  op een woordgrens; de passage zelf staat volledig op de termpagina. */
export function kortCitaat(tekst: string, max = 80): string {
  const t = tekst.trim();
  if (t.length <= max) return t;
  const knip = t.slice(0, max);
  const spatie = knip.lastIndexOf(" ");
  return `${(spatie > max / 2 ? knip.slice(0, spatie) : knip).replace(/[\s,;:]+$/, "")}…`;
}

const RICHTING: Record<string, string> = { voor: "Pleit voor", tegen: "Pleit tegen", open: "Twijfel" };
const STERKTE: Record<string, string> = { sterk: "sterk", middel: "matig", zwak: "zwak" };

/** De uitleg van de keten (`begrippen_pipeline/uitleg.py`) draagt voor de herleidbaarheid de code van het signaal en de
 *  rij van de beslistabel ("voor (zwak): Zelfde term – "termijn" [begrip.term.gelijk]", "besluit possible_link
 *  (Z-ANDERS): …"). Een jurist heeft daar niets aan (review Termijnen, 15 dec 2026): toon de zin zonder codes, en het
 *  besluit als conclusie in gewone woorden. Een regel in een andere vorm blijft zoals hij is. */
export function leesbareUitleg(regel: string): string {
  const besluit = /^besluit \S+ \([^)]*\): (.+)$/.exec(regel);
  if (besluit) return `Conclusie: ${besluit[1].charAt(0).toUpperCase()}${besluit[1].slice(1)}.`;
  const bewijs = /^(voor|tegen|open) \((sterk|middel|zwak)\): (.+?)(?: \[[\w.]+\])?$/.exec(regel);
  if (bewijs) return `${RICHTING[bewijs[1]]} (${STERKTE[bewijs[2]]}): ${bewijs[3]}`;
  return regel;
}


/** "Samen" bij een twijfelvraag wordt één begrip: beide passages, plus de leden van een open groep
 *  waar een van de twee in zit. De naam: die van zo'n groep, anders de tekst van de eerste passage. */
export function samenOvername(
  vraag: TwijfelVraag,
  groepen: readonly Betekenisgroep[],
  passages: Record<string, Passage>,
): { groep_ids: string[]; naam: string; element_ids: string[]; met_definitie: boolean } {
  const ids = groepenVanVraag(vraag, groepen);
  const gekozen = groepen.filter((g) => ids.includes(g.id));
  const leden = [...new Set([...gekozen.flatMap((g) => g.leden.map((l) => l.element_id)), vraag.van, vraag.naar])];
  const tekst = passages[vraag.van]?.tekst ?? groepen.flatMap((g) => g.leden).find((l) => l.element_id === vraag.van)?.tekst ?? "";
  const naam = gekozen[0]?.voorstel.naam ?? tekst.replace(/^(de|het|een|die|deze|dat|dit)\s+/i, "").toLowerCase();
  return { groep_ids: ids, naam, element_ids: leden, met_definitie: true };
}

/** Wat de akkoordknop belooft: de poort vooraf zegt of het een geaccordeerd begrip wordt. */
export function akkoordLabel(g: Betekenisgroep): { label: string; concept: boolean; redenen: string[] } {
  const p = g.poort_vooraf;
  if (!p || p.mag) return { label: "Akkoord", concept: false, redenen: [] };
  const n = p.redenen.length;
  return { label: `Akkoord als concept (${aantal(n, "open punt", "open punten")})`, concept: true, redenen: p.redenen };
}

/** Het akkoord voor de api. Zijn alle leden gekozen, dan hoeven ze niet mee (de api neemt de rest van
 *  de groepen); is het een deel, dan is het splitsen. */
export function akkoordVoor(
  groepen: readonly Betekenisgroep[],
  gekozen: ReadonlySet<string>,
  naam: string,
  opties: { aanpassing?: Aanpassing; definitieVan?: string; metDefinitie?: boolean } = {},
): AkkoordInvoer {
  const o = overnameVoor(groepen, gekozen, naam, opties.metDefinitie ?? true);
  return {
    ...o,
    ...(opties.aanpassing && Object.keys(opties.aanpassing).length ? { aanpassing: opties.aanpassing } : {}),
    ...(opties.definitieVan ? { definitie_van: opties.definitieVan } : {}),
  };
}

/** "Samen" bij een twijfelvraag als akkoord: beide passages plus de open groepen waar ze in staan; de
 *  vraag wordt met hetzelfde akkoord beantwoord. */
export function samenAkkoord(
  vraag: TwijfelVraag, groepen: readonly Betekenisgroep[], passages: Record<string, Passage>, naam?: string,
): AkkoordInvoer {
  const o = samenOvername(vraag, groepen, passages);
  return { ...o, naam: (naam ?? o.naam).trim(), kandidaat_id: vraag.kandidaat_id };
}

/** Alleen wat de jurist echt veranderde gaat als aanpassing mee: een ongewijzigd veld laat de api het
 *  voorstel gebruiken (en de herkomst staan). De herkomst kiest niemand (spoor I1). */
export function aanpassingUit(
  voorstel: { definitie: string; context: string },
  invoer: { definitie: string; context: string },
): Aanpassing {
  const a: Aanpassing = {};
  if (invoer.definitie.trim() !== voorstel.definitie.trim()) a.definitie = invoer.definitie.trim();
  if (invoer.context.trim() !== voorstel.context.trim()) a.context = invoer.context.trim();
  return a;
}

/** De herkomst na een aanpassing, zoals de api haar zet: een andere tekst is `geformuleerd`, een
 *  ongewijzigde houdt haar herkomst, leeg heeft er geen. */
export function herkomstNaAanpassing(oud: { tekst: string; herkomst: DefinitieHerkomst | null }, tekst: string):
  DefinitieHerkomst | null {
  if (!tekst.trim()) return null;
  if (tekst.trim() !== oud.tekst.trim() || !oud.herkomst) return "geformuleerd";
  return oud.herkomst;
}
