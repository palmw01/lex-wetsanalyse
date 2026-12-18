import { describe, expect, it } from "vitest";

import { omvattendMetZelfdeUitvoer } from "./afleiding";
import type { AnnotatieElement } from "./types";

const regel = (id: string, start: number, eind: number, afleidt: string, over: Partial<AnnotatieElement> = {}) => ({
  id, klasse: "Afleidingsregel", tekst: id, afleidt, lifecycle: "voorgesteld",
  anker: { lid: "5", start, eind, voor: "", na: "", bron_hash: "h" }, ...over,
}) as AnnotatieElement;

describe("omvattendMetZelfdeUitvoer (besluit gebruiker 18 dec 2026)", () => {
  const lang = regel("lang", 0, 80, "aantal termijnen");
  const midden = regel("midden", 5, 40, "aantal termijnen");

  it("vindt de langste omvattende afleidingsregel met dezelfde uitvoer", () => {
    const kort = regel("kort", 7, 24, " Aantal  termijnen");
    expect(omvattendMetZelfdeUitvoer(kort, [lang, midden, kort])?.id).toBe("lang");
  });

  it("een andere uitvoer, geen uitvoer, dezelfde plek, een ander lid of afgewezen: geen dubbeling", () => {
    const alle = [lang, regel("weg", 0, 90, "aantal termijnen", { lifecycle: "rejected" })];
    expect(omvattendMetZelfdeUitvoer(regel("b", 7, 24, "termijnbedrag"), alle)).toBeNull();
    expect(omvattendMetZelfdeUitvoer(regel("c", 7, 24, ""), alle)).toBeNull();
    expect(omvattendMetZelfdeUitvoer(regel("d", 0, 80, "aantal termijnen"), alle)).toBeNull();
    expect(omvattendMetZelfdeUitvoer(regel("e", 7, 24, "aantal termijnen", {
      anker: { lid: "6", start: 7, eind: 24, voor: "", na: "", bron_hash: "h" } }), alle)).toBeNull();
    expect(omvattendMetZelfdeUitvoer(regel("f", 7, 24, "aantal termijnen", { lifecycle: "rejected" }), alle)).toBeNull();
    expect(omvattendMetZelfdeUitvoer(regel("g", 7, 24, "aantal termijnen", { klasse: "Variabele en variabelewaarde" }), alle)).toBeNull();
    expect(omvattendMetZelfdeUitvoer(regel("h", 7, 24, "aantal termijnen", { anker: null }), alle)).toBeNull();
  });
});
