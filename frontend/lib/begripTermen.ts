// Het begrippenkader per term (spoor H4). De begrippenketen maakt één betekenisgroep per term per bronnode
// (`begrippen_pipeline/groeperen.py`): zeven bepalingen met "tijdvak" geven zeven groepen "tijdvak", en de
// twijfelvragen zijn de vragen of die groepen bij elkaar horen. Hier komen ze weer samen onder hun term,
// met de bestaande begrippen van die naam. Zuiver, zodat vitest het zonder DOM toetst.

import { aantal } from "./aantal";
import { kortCitaat, openVragen } from "./begripVoorstellen";
import { jasVolgorde } from "./jas";
import type { Betekenisgroep, GroepenAntwoord, Hergebruik, Passage, TwijfelVraag } from "./types";

const LIDWOORD = /^(de|het|een)\s+/;

/** Dezelfde normalisatie als de api (`begrippen_run_store._norm`): kleine letters, zonder lidwoord. */
export function normTerm(s: string): string {
  return s.trim().toLowerCase().replace(LIDWOORD, "");
}

function groepNaam(g: Pick<Betekenisgroep, "kaart" | "voorstel">): string {
  return g.kaart?.naam || g.voorstel.naam;
}

export interface Term {
  sleutel: string;
  /** Hoe de term in beeld heet: de naam van de grootste groep. */
  naam: string;
  /** Groepen die nog een besluit vragen (open of geparkeerd), grootste eerst. */
  open: Betekenisgroep[];
  besloten: Betekenisgroep[];
  /** Twijfelvragen tussen groepen van deze term: met één begrip zijn ze beantwoord. */
  vragenBinnen: TwijfelVraag[];
  /** Twijfelvragen naar een passage van een andere term (of buiten elke groep). */
  vragenBuiten: TwijfelVraag[];
  /** Bestaande begrippen waar de open groepen op lijken (`lijkt_op` van de api), zonder dubbelen. */
  lijktOp: { begrip_id: string; naam: string; generiek?: boolean }[];
  /** Het bestaande begrip met dezelfde naam (bundel 2): dan is koppelen de hoofdactie. Geel als een open groep
   *  twijfel heeft; de redenen zonder dubbelen. */
  hergebruik: Hergebruik | null;
  /** De waarden die bij het begrip landen (rol `waarde`), zonder dubbelen. */
  waarden: Passage[];
  /** De naam is geen naamwoordgroep uit de tekst (`landing.naam_twijfel` in de keten: "zaak zover", "nog maand"): dan
   *  toont de lijst het citaat, en vraagt de termpagina om een naam (review Termijnen, 15 dec 2026). */
  naamTwijfel: boolean;
  /** De passage waar de term over gaat, kort: de titel in de lijst als de naam twijfelachtig is. */
  citaat: string;
  /** De operator als het een operatorbegrip is (generiek, via de uitdrukkingstabel). */
  operator: string | null;
  passages: number;
  regelingen: string[];
}

/** De regeling uit een vindplaats "Artikel 9 · Lid 1 – Invorderingswet 1990". */
export function regelingVan(p: Pick<Passage, "vindplaats">): string {
  const i = p.vindplaats.lastIndexOf(" – ");
  return i > 0 ? p.vindplaats.slice(i + 3).trim() : "";
}

const OPEN = (g: Betekenisgroep) => g.besluit === "open" || g.besluit === "geparkeerd";

/** De termen van een ronde van Lex: alleen termen met iets open, of met een besluit in deze ronde; de
 *  meeste open passages eerst, dan op naam. */
export function termenVan(data: GroepenAntwoord | null): Term[] {
  if (!data) return [];
  const perSleutel = new Map<string, Betekenisgroep[]>();
  for (const g of data.groepen) {
    const k = normTerm(groepNaam(g));
    perSleutel.set(k, [...(perSleutel.get(k) ?? []), g]);
  }
  // Van welke term is een passage? (Een vraag verwijst naar elementen, niet naar groepen.) Alleen open
  // groepen tellen: een vraag naar een afgewezen of overgenomen voorstel valt anders weg in een term
  // zonder iets te beoordelen.
  const termVan = new Map<string, string>();
  for (const [k, gs] of perSleutel) for (const g of gs.filter(OPEN)) for (const l of g.leden) termVan.set(l.element_id, k);
  const beantwoord = data.run?.vragen_besluiten ?? {};
  const vragen = openVragen(data).filter((v) => !beantwoord[v.kandidaat_id]);
  const termen: Term[] = [];
  for (const [sleutel, gs] of perSleutel) {
    const open = gs.filter(OPEN).sort((a, b) => b.leden.length - a.leden.length);
    const besloten = gs.filter((g) => !OPEN(g));
    const leden = open.flatMap((g) => g.leden);
    const binnen = vragen.filter((v) => termVan.get(v.van) === sleutel && termVan.get(v.naar) === sleutel);
    const buiten = vragen.filter((v) => (termVan.get(v.van) === sleutel) !== (termVan.get(v.naar) === sleutel)
      && (termVan.get(v.van) === sleutel || termVan.get(v.naar) === sleutel));
    termen.push({
      sleutel,
      naam: groepNaam(open[0] ?? gs[0]),
      open, besloten, vragenBinnen: binnen, vragenBuiten: buiten,
      lijktOp: [...new Map(open.flatMap((g) => g.lijkt_op).map((b) => [b.begrip_id, { begrip_id: b.begrip_id, naam: b.naam, generiek: b.generiek }])).values()],
      hergebruik: hergebruikVan(open),
      waarden: [...new Map(open.flatMap((g) => g.waarden ?? []).map((p) => [p.element_id, p])).values()],
      operator: open.find((g) => g.voorstel.operator)?.voorstel.operator ?? null,
      naamTwijfel: open.length > 0 && open.every(heeftNaamTwijfel),
      citaat: kortCitaat((open[0] ?? gs[0]).leden[0]?.tekst ?? "", 60),
      passages: leden.length,
      regelingen: [...new Set(leden.map(regelingVan).filter(Boolean))].sort((a, b) => a.localeCompare(b, "nl")),
    });
  }
  return termen.sort((a, b) => b.passages - a.passages || a.naam.localeCompare(b.naam, "nl"));
}

/** De keten zet bij een groep met een twijfelachtige naam het signaal `begrip.landing.naam` in de uitleg. */
const NAAM_TWIJFEL = "begrip.landing.naam";
function heeftNaamTwijfel(g: Pick<Betekenisgroep, "uitleg" | "kaart">): boolean {
  return !g.kaart?.naam && g.uitleg.some((u) => u.includes(NAAM_TWIJFEL));
}

/** Hoe een term in een lijst heet: de naam, of bij een twijfelachtige naam het citaat uit de wet. */
export function termTitel(t: Pick<Term, "naam" | "naamTwijfel" | "citaat">): string {
  return t.naamTwijfel && t.citaat ? `“${t.citaat}”` : t.naam;
}

/** Het hergebruik van de open groepen van een term: één begrip; geel zodra één groep geel is. */
export function hergebruikVan(open: readonly Betekenisgroep[]): Hergebruik | null {
  const alle = open.map((g) => g.hergebruik).filter((h): h is Hergebruik => !!h);
  if (!alle.length) return null;
  const geel = alle.filter((h) => h.aandacht === "geel");
  return {
    ...alle[0],
    aandacht: geel.length ? "geel" : "groen",
    reden: [...new Set((geel.length ? geel : alle).map((h) => h.reden).filter(Boolean))].join(" "),
  };
}

/** De open twijfelvragen die bij geen term horen: geen van beide passages staat (nog) in een open groep,
 *  bijvoorbeeld omdat beide kanten al een begrip werden. Het kader toont ze apart, zodat er geen vraag
 *  uit beeld verdwijnt. */
export function losseVragen(data: GroepenAntwoord | null, termen: readonly Term[]): TwijfelVraag[] {
  if (!data) return [];
  const bij = new Set(termen.flatMap((t) => [...t.vragenBinnen, ...t.vragenBuiten]).map((v) => v.kandidaat_id));
  const beantwoord = data.run?.vragen_besluiten ?? {};
  return openVragen(data).filter((v) => !bij.has(v.kandidaat_id) && !beantwoord[v.kandidaat_id]);
}

/** De term bij een sleutel uit de URL (die is genormaliseerd, maar normaliseer voor de zekerheid). */
export function termVan(termen: readonly Term[], sleutel: string): Term | undefined {
  const k = normTerm(sleutel);
  return termen.find((t) => t.sleutel === k);
}

/** Eén begrip van de gekozen passages van een term: de groepen waar ze in staan, en de twijfelvragen
 *  waarvan beide passages gekozen zijn – die gaan in hetzelfde akkoord als *samen* mee (`kandidaat_ids`). */
export function termAkkoord(t: Term, gekozen: ReadonlySet<string>, vragen: readonly TwijfelVraag[]): {
  groepen: Betekenisgroep[]; kandidaat_ids: string[];
} {
  return {
    groepen: t.open.filter((g) => g.leden.some((l) => gekozen.has(l.element_id))),
    kandidaat_ids: vragen.filter((v) => gekozen.has(v.van) && gekozen.has(v.naar)).map((v) => v.kandidaat_id),
  };
}

/** Een brondefinitie is geen eigen klasse van een begrip: ze legt de term vast (api `gemengde_klassen`). */
const BRONDEFINITIE = "Brondefinitie";

/** De passages van de open groepen per klasse, grootste klasse eerst (bij gelijk aantal in JAS-volgorde). Een begrip
 *  hoort bij één klasse (M02, de lijst van begrippen; M01 h.6): dezelfde term als afleidingsregel, variabele en
 *  rechtsobject zijn drie betekenissen. Een brondefinitie
 *  hoort bij elke klasse. */
export function perKlasse(t: Term): { klasse: string; ids: string[] }[] {
  const per = new Map<string, string[]>();
  const definities: string[] = [];
  for (const g of t.open) {
    if (g.besluit !== "open") continue;
    for (const l of g.leden) {
      if (l.jas_klasse === BRONDEFINITIE) definities.push(l.element_id);
      else per.set(l.jas_klasse, [...(per.get(l.jas_klasse) ?? []), l.element_id]);
    }
  }
  if (!per.size) return definities.length ? [{ klasse: BRONDEFINITIE, ids: definities }] : [];
  // Een brondefinitie legt de term vast die de andere passages gebruiken: ze hoort bij elke keuze.
  return [...per].sort(([ka, a], [kb, b]) => b.length - a.length || jasVolgorde(ka) - jasVolgorde(kb))
    .map(([klasse, ids]) => ({ klasse, ids: [...ids, ...definities] }));
}

/** Wat standaard is aangevinkt: de passages van de grootste klasse in de open groepen; wat je voor later bewaarde
 *  niet. Een andere klasse vink je zelf aan (termpagina "termijn", 15 dec 2026: alle 22 passages stonden aan). */
export function standaardKeuze(t: Term): Set<string> {
  return new Set(perKlasse(t)[0]?.ids ?? []);
}

/** De klassen van de gekozen passages, in JAS-volgorde. Meer dan één vraagt een bevestiging bij *Eén begrip maken*. */
export function gekozenKlassen(t: Term, gekozen: ReadonlySet<string>): string[] {
  const klassen = new Set(t.open.flatMap((g) => g.leden)
    .filter((l) => gekozen.has(l.element_id) && l.jas_klasse !== BRONDEFINITIE).map((l) => l.jas_klasse));
  return [...klassen].sort((a, b) => jasVolgorde(a) - jasVolgorde(b));
}

/** "3 voorstellen in 2 regelingen", of de naam van de ene regeling. */
export function termOmvang(t: Pick<Term, "open" | "regelingen">): string {
  const n = t.open.length;
  const v = `${aantal(n, "voorstel", "voorstellen")}`;
  if (!t.regelingen.length) return v;
  return t.regelingen.length === 1 ? `${v} · ${t.regelingen[0]}` : `${v} in ${t.regelingen.length} regelingen`;
}
