import { describe, expect, it } from "vitest";

import { ALLE, TE_DOEN, filterUitParam, pastBijFilter, teDoenFilters, teDoenTellers, teDoenVooraan } from "./teDoen";

describe("Te doen als één status", () => {
  const keuzes = teDoenFilters<"open" | "dicht">([{ waarde: "open", label: "Open" }, { waarde: "dicht", label: "Dicht" }]);

  it("zet Alle en Te doen vooraan, dan de statussen van de soort", () => {
    expect(keuzes.map((k) => k.label)).toEqual(["Alle", "Te doen", "Open", "Dicht"]);
    expect(keuzes.map((k) => k.waarde)).toEqual([ALLE, TE_DOEN, "open", "dicht"]);
  });

  it("leest een filter uit de URL en valt terug op Alle", () => {
    expect(filterUitParam(keuzes, "te_doen")).toBe("te_doen");
    expect(filterUitParam(keuzes, "dicht")).toBe("dicht");
    expect(filterUitParam(keuzes, "onzin")).toBe("alle");
    expect(filterUitParam(keuzes, null)).toBe("alle");
  });

  it("past een item bij Alle, bij Te doen als er iets te doen is, en bij zijn status (ook meer dan één)", () => {
    const item = { teDoen: true, status: "open" as const };
    expect(pastBijFilter(ALLE, item)).toBe(true);
    expect(pastBijFilter(TE_DOEN, item)).toBe(true);
    expect(pastBijFilter(TE_DOEN, { ...item, teDoen: false })).toBe(false);
    expect(pastBijFilter<"open" | "dicht">("dicht", item)).toBe(false);
    expect(pastBijFilter<"open" | "dicht">("dicht", { teDoen: false, status: ["open", "dicht"] })).toBe(true);
  });

  it("telt per chip wat hij toont, en zet te doen vooraan", () => {
    const items = [{ teDoen: true, status: "open" as const }, { teDoen: false, status: "dicht" as const }];
    expect(teDoenTellers(keuzes, items, (f, i) => pastBijFilter(f, i))).toEqual({ alle: 2, te_doen: 1, open: 1, dicht: 1 });
    expect(teDoenVooraan([1, 2, 3, 4], (n) => n % 2 === 0)).toEqual([2, 4, 1, 3]);
  });
});
