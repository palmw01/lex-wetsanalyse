import { describe, expect, it } from "vitest";

import { invoerTekst, overnameMelding, voorstelReden, voorstelSub, voorstelTitel } from "@/lib/regelVoorstellen";

describe("het voorstelkaartje van een afleidingsregel", () => {
  it("heet naar de regel die het wordt", () => {
    expect(voorstelTitel({ uitvoer: "termijnbedrag" })).toBe("bepalen termijnbedrag");
  });

  it("noemt soort, gevallen en passages", () => {
    expect(voorstelSub({ soort: "rekenregel", concept: { gevallen: [{}] }, element_ids: ["e1"] }))
      .toBe("rekenregel · 1 passage");
    expect(voorstelSub({ soort: "beslisregel", concept: { gevallen: [{}, {}] }, element_ids: ["e1", "e2"] }))
      .toBe("beslisregel · 2 gevallen · 2 passages");
    expect(voorstelSub({ soort: "specialisatie", concept: {}, element_ids: [] })).toBe("specialisatie · 0 passages");
  });

  it("zegt wat er eerst moet, of wat de jurist doet", () => {
    expect(voorstelReden({ kan_maken: false, ontbreekt: [] })).toMatch(/begrip van de uitvoer/);
    expect(voorstelReden({ kan_maken: true, ontbreekt: ["a", "b"] })).toMatch(/2 begrippen ontbreken/);
    expect(voorstelReden({ kan_maken: true, ontbreekt: ["a"] })).toMatch(/1 begrip ontbreekt/);
    expect(voorstelReden({ kan_maken: true, ontbreekt: [] })).toMatch(/maak de regel/);
  });

  it("meldt na Regel maken alleen iets als het concept er niet in kwam", () => {
    expect(overnameMelding({ concept_overgenomen: true, melding: "" })).toBeNull();
    expect(overnameMelding({ concept_overgenomen: false, melding: "Lid ontbreekt." })).toBe("Lid ontbreekt.");
    expect(overnameMelding({ concept_overgenomen: false, melding: "" })).toMatch(/zonder het concept/);
  });
});

describe("de invoer op het kaartje", () => {
  it("noemt elk invoerbegrip één keer", () => {
    expect(invoerTekst({ invoer: [{ begrip_id: "a", naam: "jaar" }, { begrip_id: "b", naam: " jaar " },
      { begrip_id: "c", naam: "drempel" }, { begrip_id: "d", naam: "" }] })).toBe("jaar · drempel");
    expect(invoerTekst({ invoer: [] })).toBe("");
  });
});
