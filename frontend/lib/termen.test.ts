import { describe, expect, it } from "vitest";

import {
  OPERATOR_WOORDEN, bevestigWaarde, herkenWaarde, kiesTerm, termOpties, termSleutel, termTekst, termVan, termenTekst, treffer,
  woordKeuzes, zoekVan, zonderLaatste, zonderTerm, type Term, type TermKeuze,
} from "./termen";

const KEUZES: TermKeuze[] = [
  { soort: "begrip", begrip_id: "b1", naam: "belastingschuld", hulp: "wat de belastingschuldige verschuldigd is" },
  { soort: "begrip", begrip_id: "b2", naam: "invorderingsrente" },
  { soort: "begrip", begrip_id: "b3", naam: "termijn van betaling" },
  ...woordKeuzes(),
  { soort: "waarde", waarde: "ja" },
  { soort: "waarde", waarde: "nee" },
];

describe("termen: de reeks", () => {
  it("een keuze wordt een term met alleen de verwijzing", () => {
    expect(termVan(KEUZES[0])).toEqual({ soort: "begrip", begrip_id: "b1" });
    expect(termVan({ soort: "woord", woord: "min", hulp: "x" })).toEqual({ soort: "woord", woord: "min" });
    expect(termVan({ soort: "waarde", waarde: "12" })).toEqual({ soort: "waarde", waarde: "12" });
  });

  it("de tekst van een term: de naam van het begrip, anders 'onbekend begrip'", () => {
    expect(termTekst({ soort: "begrip", begrip_id: "b2" }, KEUZES)).toBe("invorderingsrente");
    expect(termTekst({ soort: "begrip", begrip_id: "weg" }, KEUZES)).toBe("onbekend begrip");
    expect(termTekst(KEUZES[0])).toBe("belastingschuld");
    expect(termTekst({ soort: "woord", woord: "en" })).toBe("en");
    expect(termTekst({ soort: "waarde", waarde: "6 weken" })).toBe("6 weken");
    const reeks: Term[] = [{ soort: "begrip", begrip_id: "b1" }, { soort: "woord", woord: "min" }, { soort: "waarde", waarde: "12" }];
    expect(termenTekst(reeks, KEUZES)).toBe("belastingschuld min 12");
  });

  it("de sleutel is uniek per soort", () => {
    expect(new Set(KEUZES.map(termSleutel)).size).toBe(KEUZES.length);
    expect(termSleutel({ soort: "waarde", waarde: "en" })).not.toBe(termSleutel({ soort: "woord", woord: "en" }));
  });

  it("de operatoren staan er, en een eigen lijst mag", () => {
    expect(OPERATOR_WOORDEN).toEqual(expect.arrayContaining(["min", "plus", "kleiner dan", "groter of gelijk aan", "en", "of", "niet"]));
    expect(woordKeuzes(["maal"])).toEqual([{ soort: "woord", woord: "maal" }]);
  });

  it("Backspace verwijdert de laatste, het kruisje een willekeurige", () => {
    const reeks: Term[] = [{ soort: "woord", woord: "a" }, { soort: "woord", woord: "b" }, { soort: "woord", woord: "c" }];
    expect(zonderLaatste(reeks)).toEqual(reeks.slice(0, 2));
    expect(zonderLaatste([])).toEqual([]);
    expect(zonderTerm(reeks, 1)).toEqual([reeks[0], reeks[2]]);
  });
});

describe("termen: waarden typen", () => {
  it.each([
    ["12", "12"], ["-3,5", "-3,5"], ["21%", "21%"], ["€ 100", "€ 100"], ["€100", "€100"], ["1-1-2027", "1-1-2027"],
    ["2027-01-01", "2027-01-01"], ["6 weken", "6 weken"], ["  6   weken ", "6 weken"], ["1 jaar", "1 jaar"], ["Onbekend", "onbekend"],
  ])("%s is een waarde", (tekst, waarde) => expect(herkenWaarde(tekst)).toBe(waarde));

  it.each(["", "  ", "belasting", "12 appels", "2027-1-1x", "weken"])("%j is geen waarde", (tekst) =>
    expect(herkenWaarde(tekst)).toBeNull());

  it("Enter bevestigt een waarde; vrije tekst wordt geen term", () => {
    expect(bevestigWaarde([], "12")).toEqual({ termen: [{ soort: "waarde", waarde: "12" }], tekst: "" });
    expect(bevestigWaarde([], "belastingschuld")).toBeNull();
  });
});

describe("termen: het menu", () => {
  it("de zoekterm is de tekst na de laatste /, ook midden in de regel", () => {
    expect(zoekVan("geen slash")).toBeNull();
    expect(zoekVan("/")).toEqual({ zoek: "", voor: "" });
    expect(zoekVan("/bel")).toEqual({ zoek: "bel", voor: "" });
    expect(zoekVan("iets /min")).toEqual({ zoek: "min", voor: "iets" });
    expect(zoekVan("a/b/ kl")).toEqual({ zoek: "kl", voor: "a/b" });
  });

  it("de treffer: exact, begin, woordbegin, erin, in de hulp", () => {
    expect(treffer("min", "min")).toBe(0);
    expect(treffer("minder", "MIN")).toBe(1);
    expect(treffer("kleiner dan", "dan")).toBe(2);
    expect(treffer("termijn-van", "van")).toBe(2);
    expect(treffer("invorderingsrente", "rente")).toBe(3);
    expect(treffer("x", "schuld", "de schuld")).toBe(4);
    expect(treffer("x", "y")).toBeNull();
    expect(treffer("x", "  ")).toBe(1);
  });

  it("bij een lege zoekterm alles, in groepen en in de volgorde van de aanroeper", () => {
    const { opties, beste } = termOpties("", KEUZES);
    expect(opties.map((o) => o.groep)).toEqual(KEUZES.map((k) => k.soort));
    expect(opties.map((o) => o.keuze)).toEqual(KEUZES);
    expect(beste).toBe(0);
  });

  it("de groepen staan altijd in vaste volgorde, ook als de aanroeper ze mengt", () => {
    const gemengd: TermKeuze[] = [{ soort: "waarde", waarde: "ja" }, { soort: "woord", woord: "en" }, KEUZES[0]];
    expect(termOpties("", gemengd).opties.map((o) => o.groep)).toEqual(["begrip", "woord", "waarde"]);
  });

  it("de beste treffer eerst binnen een groep, en Enter kiest de beste over alle groepen", () => {
    const { opties, beste } = termOpties("kleiner", KEUZES);
    expect(opties.map((o) => termTekst(o.keuze))).toEqual(["kleiner dan", "kleiner of gelijk aan"]);
    expect(beste).toBe(0);
    // "of" is exact een woord, en staat ná de begrippen ("termijn van betaling" bevat geen "of"); Enter kiest het woord.
    const of = termOpties("of", KEUZES);
    expect(termTekst(of.opties[of.beste].keuze)).toBe("of");
    expect(of.opties[0].groep).toBe("woord");
  });

  it("een getypte waarde staat bovenaan de waarden en is de beste", () => {
    const { opties, beste } = termOpties("12", KEUZES);
    expect(opties).toEqual([{ keuze: { soort: "waarde", waarde: "12", hulp: "zelf getypt" }, groep: "waarde", getypt: true }]);
    expect(beste).toBe(0);
  });

  it("een getypte waarde die al een keuze is, staat er één keer", () => {
    const { opties } = termOpties("onbekend", [...KEUZES, { soort: "waarde", waarde: "onbekend" }]);
    expect(opties.filter((o) => o.groep === "waarde")).toHaveLength(1);
    expect(opties.some((o) => o.getypt)).toBe(false);
  });

  it("zoeken in de hulp: een begrip op zijn definitie", () => {
    const { opties } = termOpties("verschuldigd", KEUZES);
    expect(opties.map((o) => termTekst(o.keuze))).toEqual(["belastingschuld"]);
  });

  it("niets past: een leeg menu, geen beste", () => {
    expect(termOpties("xyz", KEUZES)).toEqual({ opties: [], beste: -1 });
  });

  it("kiezen zet de term achteraan en houdt alleen wat vóór de / stond", () => {
    const begin: Term[] = [{ soort: "begrip", begrip_id: "b1" }];
    expect(kiesTerm(begin, { soort: "woord", woord: "min" }, "/mi")).toEqual({
      termen: [...begin, { soort: "woord", woord: "min" }], tekst: "",
    });
    expect(kiesTerm([], KEUZES[1], "iets /inv").tekst).toBe("iets");
    expect(kiesTerm([], KEUZES[1], "zonder").tekst).toBe("");
  });
});
