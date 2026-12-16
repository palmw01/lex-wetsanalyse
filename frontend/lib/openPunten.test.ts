import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  BLOKKERENDE_STANDEN, BRONSOORT_LABEL, METHODE_LABEL, VORM_LABEL, aanSoorten, aanhakingTekst, besluitFout, blokkeert,
  alleOnderbouwing, filterPunten, inhoudMetToets, keuzeZin, uitkomstUitVondsten, vondstenVoor, nieuwePuntInhoud, nieuwFout, ordenPunten, telPer, vraagOnderwerp, kanOnderbouwen, onderbouwOnderwerp,
  type OpenPunt,
} from "./openPunten";

const punt = (over: Partial<OpenPunt> & { id: string }, inhoud: Partial<OpenPunt["inhoud"]> = {}): OpenPunt => ({
  werkgebied_id: "w", status: "open", revisie: 1, soort: "interpretatiekeuze", soort_naam: "interpretatiekeuze",
  keuze: null, herkomst: "jurist",
  stand: { status: (over.status ?? "open") === "open" ? "te_doen" : "besloten", reden: "" }, ...over,
  inhoud: { soort: over.soort ?? "interpretatiekeuze", vraag: "Telt een deelbetaling?", toelichting: "",
    hangt_aan: [{ soort: "regel", id: "r4", geval: "" }],
    lezingen: [{ label: "A", omschrijving: "Ja", grondslag: [] }, { label: "B", omschrijving: "Nee", grondslag: [] }],
    te_toetsen: [], ...inhoud },
});

describe("de vorm volgt de api (open_punt_contracts.py)", () => {
  const bron = readFileSync(path.resolve(__dirname, "../../api/app/open_punt_contracts.py"), "utf8");
  const waarden = (klasse: string) => [...bron.split(`class ${klasse}(str, Enum):`)[1].split(/\n\n/)[0]
    .matchAll(/^\s+\w+ = "([a-z_]+)"/gm)].map((m) => m[1]).sort();
  it("methoden en bronsoorten", () => {
    expect(Object.keys(METHODE_LABEL).sort()).toEqual(waarden("Methode"));
    expect(Object.keys(BRONSOORT_LABEL).sort()).toEqual(waarden("Bronsoort"));
  });
  it("de standen die tegenhouden zijn die van de poort in de api", () => {
    const api = readFileSync(path.resolve(__dirname, "../../api/app/regel_store.py"), "utf8");
    expect(api).toContain(`BLOKKERENDE_STANDEN = (${BLOKKERENDE_STANDEN.map((s) => `"${s}"`).join(", ")},)`);
  });
});

describe("open punten bij een regel", () => {
  const opRegel = punt({ id: "p1" });
  it("elk open punt houdt tegen, ook een onderzoekspunt (20 nov 2026); eerst wat tegenhoudt", () => {
    const onderzoek = punt({ id: "p3", soort: "onderzoekspunt", soort_naam: "onderzoekspunt" }, { lezingen: [] });
    const gekozen = punt({ id: "p4", status: "gekozen" });
    const gesignaleerd = punt({ id: "p5", soort: "ontbrekend_uitvoeringsbeleid", status: "gesignaleerd" });
    expect([opRegel, onderzoek, gekozen, gesignaleerd].map(blokkeert)).toEqual([true, true, false, false]);
    expect(ordenPunten([gekozen, gesignaleerd, onderzoek, opRegel]).map((p) => p.id)).toEqual(["p3", "p1", "p5", "p4"]);
  });
});

describe("het besluit", () => {
  it("vraagt een lezing, een motivering en bij een interpretatiekeuze de methode", () => {
    const p = punt({ id: "p1" });
    expect(besluitFout(p, { gekozen: "", motivering: "x", methode: "grammaticaal" })).toBe("Kies een lezing.");
    expect(besluitFout(p, { gekozen: "B", motivering: " ", methode: "grammaticaal" })).toBe("Zeg waarom je deze lezing kiest.");
    expect(besluitFout(p, { gekozen: "B", motivering: "lid 2", methode: null })).toBe("Kies de methode van de interpretatie.");
    expect(besluitFout(p, { gekozen: "B", motivering: "lid 2", methode: "grammaticaal" })).toBeNull();
  });
  it("zonder lezingen is de motivering het besluit", () => {
    const p = punt({ id: "p3", soort: "onderzoekspunt", soort_naam: "onderzoekspunt" }, { lezingen: [] });
    expect(besluitFout(p, { gekozen: "", motivering: "", methode: null })).toBe("Zeg hoe het verder gaat.");
    expect(besluitFout(p, { gekozen: "", motivering: "Vragen bij de kennisgroep", methode: null })).toBeNull();
  });
  it("de zin van een genomen keuze", () => {
    const p = punt({ id: "p1", status: "gekozen",
      keuze: { gekozen: "B", motivering: "Volgt uit lid 2.", methode: "grammaticaal", door: "jurist", op: null } },
    { te_toetsen: [{ bronsoort: "wetsgeschiedenis", omschrijving: "MvT", getoetst: false, uitkomst: "" }] });
    expect(keuzeZin(p)).toBe("Lezing B (grammaticaal): Volgt uit lid 2.");
  });
});

describe("na de e2e-run van Termijnen (20 nov 2026)", () => {
  it("ontbrekend beleid zegt of het beleid er is; gesignaleerd is geen keuze", () => {
    const p = punt({ id: "b", soort: "ontbrekend_uitvoeringsbeleid", soort_naam: "ontbrekend uitvoeringsbeleid" }, { lezingen: [] });
    expect(besluitFout(p, { gekozen: "", motivering: "Signaleren", methode: null })).toBe("Zeg of het beleid gevonden is of ontbreekt.");
    expect(besluitFout(p, { gekozen: "", motivering: "", methode: null, uitkomst: "gesignaleerd" })).toBe("Zeg welk beleid ontbreekt.");
    expect(besluitFout(p, { gekozen: "", motivering: "Geen afronding", methode: null, uitkomst: "gesignaleerd" })).toBeNull();
    expect(besluitFout(p, { gekozen: "", motivering: "LI 9.5", methode: null, uitkomst: "gekozen" })).toBeNull();
    const g = punt({ id: "g", soort: "ontbrekend_uitvoeringsbeleid", status: "gesignaleerd",
      keuze: { gekozen: "", motivering: "Geen afronding.", methode: null, door: "j", op: null, uitkomst: "gesignaleerd" } }, { lezingen: [] });
    expect(keuzeZin(g)).toBe("Het beleid ontbreekt: Geen afronding.");
    expect(blokkeert(g)).toBe(false);
  });
  it("een nieuw punt: een vraag, en bij een keuze twee lezingen met labels", () => {
    const n = { soort: "interpretatiekeuze" as const, vraag: "Per termijn?", toelichting: "", geval: "lid 5", lezingen: ["Ja", " "] };
    expect(nieuwFout(n)).toBe("Een interpretatiekeuze heeft ten minste twee lezingen.");
    expect(nieuwFout({ ...n, vraag: " " })).toBe("Zeg wat er open is.");
    const inhoud = nieuwePuntInhoud("r1", { ...n, lezingen: ["Ja", "Nee"] });
    expect(inhoud.hangt_aan).toEqual([{ soort: "geval", id: "r1", geval: "lid 5" }]);
    expect(inhoud.lezingen.map((l) => l.label)).toEqual(["A", "B"]);
    expect(nieuwePuntInhoud("r1", { ...n, geval: "", soort: "onderzoekspunt", lezingen: [] }).hangt_aan)
      .toEqual([{ soort: "regel", id: "r1", geval: "" }]);
  });
});

describe("een interpretatiekeuze signaleren (B9)", () => {
  const p = punt({ id: "i", soort: "interpretatiekeuze", status: "open" },
    { lezingen: [{ label: "A", omschrijving: "a", grondslag: [] }, { label: "B", omschrijving: "b", grondslag: [] }] });
  it("vraagt aan wie, een lezing, wat je signaleert en de methode", () => {
    const b = { gekozen: "", motivering: "", methode: null, uitkomst: "gesignaleerd" as const };
    expect(besluitFout(p, b)).toBe("Zeg aan wie je de keuze signaleert.");
    expect(besluitFout(p, { ...b, geadresseerde: "wetgever" })).toBe("Kies een lezing.");
    expect(besluitFout(p, { ...b, geadresseerde: "wetgever", gekozen: "B" })).toBe("Zeg wat je signaleert.");
    expect(besluitFout(p, { ...b, geadresseerde: "wetgever", gekozen: "B", motivering: "Twee termen, één betekenis." }))
      .toBe("Kies de methode van de interpretatie.");
    expect(besluitFout(p, { ...b, geadresseerde: "wetgever", gekozen: "B", motivering: "x", methode: "systematisch" })).toBeNull();
  });
  it("de zin noemt de keuze en aan wie", () => {
    const g = punt({ id: "g", soort: "interpretatiekeuze", status: "gesignaleerd",
      keuze: { gekozen: "B", motivering: "Synoniemen", methode: "systematisch", door: "j", op: null, uitkomst: "gesignaleerd",
        geadresseerde: "wetgever" } }, { lezingen: [] });
    expect(keuzeZin(g)).toBe("Lezing B (systematisch): Synoniemen · gesignaleerd aan de wetgever");
  });
});

describe("de lijst van het werkgebied (G1, G2)", () => {
  const p1 = punt({ id: "p1", geadresseerde: "beleid", soort: "ontbrekend_uitvoeringsbeleid" },
    { hangt_aan: [{ soort: "begrip", id: "b1", geval: "", label: "begrip “termijn”" }] });
  const p2 = punt({ id: "p2", status: "gesignaleerd", geadresseerde: "wetgever" },
    { hangt_aan: [{ soort: "geval", id: "r4", geval: "2", label: "geval “2” van regel “x”" }, { soort: "deelvraag", id: "d1", geval: "" }] });
  const p3 = punt({ id: "p3", status: "gekozen" }, { hangt_aan: [{ soort: "werkgebied", id: "w", geval: "" }] });
  const alle = [p1, p2, p3];

  it("de vorm en de geadresseerde komen uit de api", () => {
    const bron = readFileSync(path.resolve(__dirname, "../../api/app/open_punt_contracts.py"), "utf8");
    expect(bron).toContain(`vorm: Literal["", ${Object.keys(VORM_LABEL).map((v) => `"${v}"`).join(", ")}]`);
    expect(bron).toContain('GEADRESSEERDEN = ("beleid", "wetgever", "intern")');
  });

  it("filtert op soort, stand, aan wie en waar het aan hangt; een geval telt bij zijn regel", () => {
    const ids = (f: Parameters<typeof filterPunten>[1]) => filterPunten(alle, f).map((p) => p.id);
    expect(ids({})).toEqual(["p1", "p2", "p3"]);
    expect(ids({ adres: "intern" })).toEqual(["p3"]);
    expect(ids({ adres: "wetgever", status: "besloten" })).toEqual(["p2"]);
    expect(ids({ status: "te_doen" })).toEqual(["p1"]);
    expect(ids({ soort: "ontbrekend_uitvoeringsbeleid" })).toEqual(["p1"]);
    expect(ids({ aan: "regel" })).toEqual(["p2"]);
    expect(ids({ aan: "deelvraag", adres: "beleid" })).toEqual([]);
    expect(telPer(alle, aanSoorten)).toEqual({ begrip: 1, regel: 1, deelvraag: 1, werkgebied: 1 });
    expect(telPer(alle, (p) => [p.geadresseerde ?? "intern"])).toEqual({ beleid: 1, wetgever: 1, intern: 1 });
  });

  it("zegt waar een punt aan hangt, met de naam van de api of de soort", () => {
    expect(aanhakingTekst(p2)).toBe("geval “2” van regel “x” · een deelvraag");
    expect(aanhakingTekst(p3)).toBe("het werkgebied");
  });

  it("Vraag Lex gaat over het begrip of de deelvraag, en anders over het werkgebied", () => {
    expect(vraagOnderwerp(p1, "Termijnen")).toEqual({ soort: "begrip", werkgebied_id: "w", id: "b1", label: "termijn" });
    expect(vraagOnderwerp(p2, "Termijnen")).toEqual({ soort: "deelvraag", werkgebied_id: "w", id: "d1", label: "d1" });
    expect(vraagOnderwerp(p3, "Termijnen")).toEqual({ soort: "werkgebied", werkgebied_id: "w", id: "", label: "Termijnen" });
  });

  it("het besluit noemt de vorm van het ontbrekende beleid; een nieuw punt hangt aan een begrip of markering", () => {
    expect(keuzeZin({ ...p1, keuze: { gekozen: "", motivering: "Geen regel.", methode: null, door: "", op: null,
      uitkomst: "gesignaleerd", vorm: "beleidsregel" } })).toBe("Het beleid ontbreekt: Geen regel. · vorm: een beleidsregel");
    const n = { soort: "onderzoekspunt" as const, vraag: " Waarom? ", toelichting: "", geval: "1", lezingen: [] };
    expect(nieuwePuntInhoud({ soort: "markering", id: "e1" }, n).hangt_aan).toEqual([{ soort: "markering", id: "e1", geval: "" }]);
    expect(nieuwePuntInhoud({ soort: "regel", id: "r1" }, n).hangt_aan).toEqual([{ soort: "geval", id: "r1", geval: "1" }]);
  });
});

describe("de leesronde (G12, fase 5e)", () => {
  it("een open punt met een open toets aan wetsgeschiedenis of rechtspraak kan Lex onderbouwen", () => {
    const toets = (bronsoort: "wetsgeschiedenis" | "jurisprudentie" | "beleid", getoetst = false) =>
      ({ bronsoort, omschrijving: "", getoetst, uitkomst: "" });
    expect(kanOnderbouwen(punt({ id: "p" }, { te_toetsen: [toets("jurisprudentie")] }))).toBe(true);
    expect(kanOnderbouwen(punt({ id: "p" }, { te_toetsen: [toets("wetsgeschiedenis", true), toets("beleid")] }))).toBe(false);
    expect(kanOnderbouwen(punt({ id: "p", status: "gekozen" }, { te_toetsen: [toets("jurisprudentie")] }))).toBe(false);
    expect(kanOnderbouwen(punt({ id: "p" }))).toBe(false);
    expect(onderbouwOnderwerp(punt({ id: "p9" }))).toEqual({ soort: "open_punt", werkgebied_id: "w", id: "p9",
      label: "Telt een deelbetaling?" });
  });
});

describe("de onderbouwing van een lezing (G12)", () => {
  const mvt = { soort: "wetsgeschiedenis" as const, vindplaats: "Kamerstukken II 2019/20, 35000, nr. 3", duiding: "ja, bedoeld",
    passage: "Een deelbetaling telt mee.", door: "lex" as const };
  const ecli = { soort: "jurisprudentie" as const, vindplaats: "ECLI:NL:HR:2020:1", passage: "Het telt.", door: "jurist" as const };
  const p = punt({ id: "p1" }, {
    hangt_aan: [{ soort: "regel", id: "r4", geval: "", bestaat: true, label: "regel R4" }],
    lezingen: [{ label: "A", omschrijving: "Ja", grondslag: [], onderbouwing: [mvt] }, { label: "B", omschrijving: "Nee", grondslag: [] }],
    onderbouwing: [ecli],
    te_toetsen: [{ bronsoort: "wetsgeschiedenis", omschrijving: "MvT", getoetst: false, uitkomst: "" },
      { bronsoort: "jurisprudentie", omschrijving: "", getoetst: true, uitkomst: "al gedaan" },
      { bronsoort: "kennisgroepstandpunt", omschrijving: "", getoetst: false, uitkomst: "" }],
  });

  it("verzamelt de bronnen van de lezingen en van het punt, en kiest per toets die van dezelfde soort", () => {
    expect(alleOnderbouwing(p)).toEqual([mvt, ecli]);
    expect(vondstenVoor(p, p.inhoud.te_toetsen[0])).toEqual([mvt]);
    expect(vondstenVoor(p, p.inhoud.te_toetsen[1])).toEqual([]);  // al getoetst
    expect(vondstenVoor(p, p.inhoud.te_toetsen[2])).toEqual([]);  // geen interpretatiebron voor deze soort
    expect(uitkomstUitVondsten([mvt, ecli])).toBe("Kamerstukken II 2019/20, 35000, nr. 3: ja, bedoeld; ECLI:NL:HR:2020:1");
  });

  it("vinkt één toets af en laat weg wat de api zelf bijhoudt", () => {
    const uit = inhoudMetToets(p, 0, "  ja, bedoeld  ");
    expect(uit.te_toetsen[0]).toEqual({ bronsoort: "wetsgeschiedenis", omschrijving: "MvT", getoetst: true, uitkomst: "ja, bedoeld" });
    expect(uit.te_toetsen[2].getoetst).toBe(false);
    expect(uit.hangt_aan).toEqual([{ soort: "regel", id: "r4", geval: "" }]);
    expect(uit.lezingen[0]).toEqual({ label: "A", omschrijving: "Ja", grondslag: [] });
    expect("onderbouwing" in uit).toBe(false);
  });
});
