import { describe, expect, it } from "vitest";

import { gekozenKlassen, hergebruikVan, perKlasse, losseVragen, normTerm, regelingVan, standaardKeuze, termAkkoord, termenVan, termOmvang, termTitel, termVan } from "./begripTermen";
import type { Betekenisgroep, GroepenAntwoord, Passage } from "./types";

const p = (id: string, tekst: string, vindplaats: string): Passage => ({
  element_id: id, tekst, jas_klasse: "begrip", review_status: "voorgesteld", bron_iri: `urn:bwb:BWBR0004770:artikel:${id}`, vindplaats,
});

const g = (id: string, naam: string, leden: Passage[], extra: Partial<Betekenisgroep> = {}): Betekenisgroep => ({
  id, aandacht: "groen", voorstel: { naam }, uitleg: [], conflicten: [], besluit: "open", reden: "", begrip_id: null,
  besloten_door: null, leden, lijkt_op: [], ...extra,
});

const IW = "Invorderingswet 1990";
const data: GroepenAntwoord = {
  run: { id: "r1", vragen_besluiten: { v9: { antwoord: "apart", door: "x" } }, uitkomst: { relaties: [], vragen: [
    { kandidaat_id: "v1", van: "e1", naar: "e2", regel: "zelfde_term", uitleg: [] },
    { kandidaat_id: "v2", van: "e1", naar: "e5", regel: "zelfde_term", uitleg: [] },
    { kandidaat_id: "v3", van: "e1", naar: "e3", regel: "zelfde_term", uitleg: [] },
    { kandidaat_id: "v9", van: "e2", naar: "e3", regel: "zelfde_term", uitleg: [] },
  ] } } as unknown as GroepenAntwoord["run"],
  groepen: [
    g("g1", "tijdvak", [p("e1", "het tijdvak", `Artikel 9 · Lid 1 – ${IW}`)]),
    g("g2", "Tijdvak", [p("e2", "tijdvak", `Artikel 10 – ${IW}`), p("e3", "tijdvakken", "Artikel 3 – AWR")],
      { lijkt_op: [{ begrip_id: "b1", naam: "tijdvak", gedeeld: [] }] }),
    g("g3", "belastingrente", [p("e4", "belastingrente", `Artikel 30f – ${IW}`)]),
    g("g4", "tijdvak", [p("e6", "tijdvak", `Artikel 11 – ${IW}`)], { besluit: "geparkeerd" }),
    g("g5", "aanslag", [p("e7", "aanslag", `Artikel 1 – ${IW}`)], { besluit: "afgewezen" }),
  ],
  passages: { e5: p("e5", "termijn", `Artikel 9 · Lid 2 – ${IW}`) },
};

describe("begripTermen", () => {
  it("een twijfelachtige naam van de keten: het citaat als titel, en de termpagina vraagt een naam", () => {
    const twijfel = "tegen (zwak): de naam is geen aaneengesloten naamwoordgroep uit de tekst [begrip.landing.naam]";
    const [t] = termenVan({ run: null, passages: {}, groepen: [
      g("gz", "zaak zover", [p("z1", "zake van rijksbelastingen en andere belastingen en heffingen voor zover",
        `Artikel 2 – ${IW}`)], { aandacht: "geel", uitleg: [twijfel] }),
    ] } as never);
    expect(t.naamTwijfel).toBe(true);
    expect(termTitel(t)).toBe("“zake van rijksbelastingen en andere belastingen en…”");
    const [gewoon] = termenVan(data).filter((x) => x.sleutel === "belastingrente");
    expect([gewoon.naamTwijfel, termTitel(gewoon)]).toEqual([false, "belastingrente"]);
  });

  it("normaliseert zoals de api: kleine letters, zonder lidwoord", () => {
    expect(normTerm("Het Tijdvak ")).toBe("tijdvak");
    expect(normTerm("een aanslag")).toBe("aanslag");
    expect(normTerm("dezelfde")).toBe("dezelfde");
  });

  it("brengt de groepen per term samen, grootste eerst", () => {
    const t = termenVan(data);
    expect(t.map((x) => x.sleutel)).toEqual(["tijdvak", "belastingrente", "aanslag"]);
    const tv = t[0];
    expect(tv.naam).toBe("Tijdvak");
    expect(tv.open.map((x) => x.id)).toEqual(["g2", "g1", "g4"]);
    expect(tv.passages).toBe(4);
    expect(tv.regelingen).toEqual(["AWR", IW]);
    expect(tv.lijktOp).toEqual([{ begrip_id: "b1", naam: "tijdvak" }]);
    expect(t[2].open).toEqual([]);
    expect(t[2].besloten.map((x) => x.id)).toEqual(["g5"]);
  });

  it("hergebruik, waarden en operator per term (bundel 2)", () => {
    const h = { begrip_id: "b9", naam: "tijdvak", generiek: true, status: "geaccordeerd", reden: "" };
    const w = p("w1", "zes maanden", `Artikel 9 · Lid 1 – ${IW}`);
    const d: GroepenAntwoord = { ...data, groepen: [
      g("a", "tijdvak", [p("e1", "tijdvak", `Artikel 9 – ${IW}`)], { hergebruik: { ...h, aandacht: "groen" }, waarden: [w] }),
      g("b", "tijdvak", [p("e2", "tijdvak", `Artikel 10 – ${IW}`)],
        { hergebruik: { ...h, aandacht: "geel", reden: "Andere klasse." }, waarden: [w] }),
      g("c", "vermeerderd met", [p("e3", "vermeerderd met", `Artikel 9 – ${IW}`)],
        { voorstel: { naam: "vermeerderd met", operator: "optellen", generiek: true } }),
    ] };
    const [tv, op] = termenVan(d);
    expect(tv.hergebruik).toMatchObject({ begrip_id: "b9", aandacht: "geel", reden: "Andere klasse." });
    expect(tv.waarden.map((x) => x.element_id)).toEqual(["w1"]);
    expect(tv.operator).toBeNull();
    expect(op.operator).toBe("optellen");
    expect(op.hergebruik).toBeNull();
    expect(hergebruikVan([])).toBeNull();
    expect(hergebruikVan(d.groepen.slice(0, 1))).toMatchObject({ aandacht: "groen" });
  });

  it("splitst de vragen binnen de term van die naar een andere passage", () => {
    const tv = termenVan(data)[0];
    expect(tv.vragenBinnen.map((v) => v.kandidaat_id)).toEqual(["v1", "v3"]);
    expect(tv.vragenBuiten.map((v) => v.kandidaat_id)).toEqual(["v2"]);
  });

  it("een akkoord neemt de groepen van de gekozen passages en de vragen met beide kanten gekozen", () => {
    const tv = termenVan(data)[0];
    const vragen = [...tv.vragenBinnen, ...tv.vragenBuiten];
    const a = termAkkoord(tv, new Set(["e1", "e2"]), vragen);
    expect(a.groepen.map((x) => x.id)).toEqual(["g2", "g1"]);
    expect(a.kandidaat_ids).toEqual(["v1"]);
    expect(termAkkoord(tv, new Set(["e1", "e2", "e3"]), vragen).kandidaat_ids).toEqual(["v1", "v3"]);
  });

  it("vinkt standaard alles open aan, niet wat voor later bewaard is", () => {
    expect([...standaardKeuze(termenVan(data)[0])].sort()).toEqual(["e1", "e2", "e3"]);
  });

  it("vinkt alleen de grootste klasse aan; bij gelijke stand de eerste in JAS-volgorde (15 dec 2026)", () => {
    const k = (id: string, klasse: string): Passage => ({ ...p(id, "termijn", `Artikel 9 – ${IW}`), jas_klasse: klasse });
    const RO = "Rechtsobject", VAR = "Variabele en variabelewaarde", AR = "Afleidingsregel";
    const gemengd: GroepenAntwoord = { ...data, groepen: [
      g("t1", "termijn", [k("a", VAR), k("b", RO)]),
      g("t2", "termijn", [k("c", RO), k("d", AR)]),
      g("t3", "termijn", [k("e", VAR)], { besluit: "geparkeerd" }),
    ] };
    const t = termenVan(gemengd)[0];
    expect(perKlasse(t).map((x) => [x.klasse, x.ids])).toEqual([[RO, ["b", "c"]], [AR, ["d"]], [VAR, ["a"]]]);
    expect([...standaardKeuze(t)].sort()).toEqual(["b", "c"]);
    expect(gekozenKlassen(t, new Set(["a", "b"]))).toEqual([RO, VAR]);
    expect(gekozenKlassen(t, new Set(["b"]))).toEqual([RO]);
  });

  it("vindt een term bij zijn sleutel en beschrijft de omvang", () => {
    const t = termenVan(data);
    expect(termVan(t, "Het tijdvak")?.sleutel).toBe("tijdvak");
    expect(termVan(t, "onbekend")).toBeUndefined();
    expect(termOmvang(t[0])).toBe("3 voorstellen in 2 regelingen");
    expect(termOmvang(t[1])).toBe(`1 voorstel · ${IW}`);
    expect(regelingVan({ vindplaats: "Artikel 9" })).toBe("");
  });

  it("een vraag zonder open groep aan een van beide kanten staat los", () => {
    const los = { ...data, run: { ...data.run!, uitkomst: { ...data.run!.uitkomst!,
      vragen: [...data.run!.uitkomst!.vragen, { kandidaat_id: "v4", van: "e7", naar: "e5", regel: "", uitleg: [] }] } } };
    expect(losseVragen(los, termenVan(los)).map((v) => v.kandidaat_id)).toEqual(["v4"]);
    expect(losseVragen(data, termenVan(data))).toEqual([]);
  });

  it("zonder data geen termen", () => {
    expect(termenVan(null)).toEqual([]);
  });
});

describe("een brondefinitie bij de klassekeuze", () => {
  const lid = (id: string, jas_klasse: string) => ({ element_id: id, jas_klasse }) as never;
  const term = { open: [{ besluit: "open", leden: [lid("d", "Brondefinitie"), lid("a", "Rechtsobject"),
    lid("b", "Rechtsobject"), lid("c", "Tijdsaanduiding")] }] } as never;

  it("is geen eigen klasse en hoort bij elke keuze", () => {
    expect(perKlasse(term)).toEqual([
      { klasse: "Rechtsobject", ids: ["a", "b", "d"] },
      { klasse: "Tijdsaanduiding", ids: ["c", "d"] },
    ]);
    expect([...standaardKeuze(term)]).toEqual(["a", "b", "d"]);
  });

  it("telt niet als tweede klasse bij de bevestiging", () => {
    expect(gekozenKlassen(term, new Set(["a", "d"]))).toEqual(["Rechtsobject"]);
  });

  it("staat alleen als er niets anders is", () => {
    const alleen = { open: [{ besluit: "open", leden: [lid("d", "Brondefinitie")] }] } as never;
    expect(perKlasse(alleen)).toEqual([{ klasse: "Brondefinitie", ids: ["d"] }]);
  });
});
