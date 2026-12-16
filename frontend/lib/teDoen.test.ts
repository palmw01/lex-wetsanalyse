import { describe, expect, it } from "vitest";

import {
  ALLE, TE_DOEN, apiTellers, filterUitParam, pastBijFilter, teDoenFilters, teDoenTellers, teDoenVooraan, zetFilterParam,
} from "./teDoen";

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

  it("past een item bij Alle, bij Te doen als er iets te doen is, en anders bij zijn status (ook meer dan één)", () => {
    const item = { teDoen: true, status: "open" as const };
    expect(pastBijFilter(ALLE, item)).toBe(true);
    expect(pastBijFilter(TE_DOEN, item)).toBe(true);
    expect(pastBijFilter(TE_DOEN, { ...item, teDoen: false })).toBe(false);
    // De chips sluiten elkaar uit: wat te doen is, hoort niet ook bij zijn status.
    expect(pastBijFilter<"open" | "dicht">("open", item)).toBe(false);
    expect(pastBijFilter<"open" | "dicht">("open", { ...item, teDoen: false })).toBe(true);
    expect(pastBijFilter<"open" | "dicht">("dicht", item)).toBe(false);
    expect(pastBijFilter<"open" | "dicht">("dicht", { teDoen: false, status: ["open", "dicht"] })).toBe(true);
  });

  it("telt per chip wat hij toont: de chips samen zijn Alle; en zet te doen vooraan", () => {
    const items = [{ teDoen: true, status: "open" as const }, { teDoen: false, status: "dicht" as const },
      { teDoen: false, status: "open" as const }];
    const t = teDoenTellers(keuzes, items, (f, i) => pastBijFilter(f, i));
    expect(t).toEqual({ alle: 3, te_doen: 1, open: 1, dicht: 1 });
    expect(t.te_doen + t.open + t.dicht).toBe(t.alle);
    expect(teDoenVooraan([1, 2, 3, 4], (n) => n % 2 === 0)).toEqual([2, 4, 1, 3]);
  });

  it("zet de chip in de querystring: Te doen als te_doen naar de api, Alle nergens", () => {
    const qs = (f: Parameters<typeof zetFilterParam>[1], voor: "pagina" | "api") => {
      const p = new URLSearchParams();
      zetFilterParam(p, f, voor);
      return p.toString();
    };
    expect(qs(ALLE, "api")).toBe("");
    expect(qs(TE_DOEN, "api")).toBe("te_doen=true");
    expect(qs(TE_DOEN, "pagina")).toBe("status=te_doen");
    expect(qs("open", "api")).toBe("status=open&te_doen=false");
    expect(qs("open", "pagina")).toBe("status=open");
  });

  it("leest de tellers per chip uit het antwoord van de api; Alle is de som, ook van een status zonder chip", () => {
    expect(apiTellers(keuzes, null)).toEqual({});
    // Een oudere api zonder per_chip: geen tellers (per_status telt de status zelf, met te doen dubbel).
    expect(apiTellers(keuzes, { per_status: { open: 2 } })).toEqual({});
    expect(apiTellers(keuzes, { per_chip: { te_doen: 3, open: 2, dicht: 1, ander: 4 } as Record<string, number> }))
      .toEqual({ alle: 10, te_doen: 3, open: 2, dicht: 1 });
    expect(apiTellers(keuzes, { per_chip: { open: 2 } })).toEqual({ alle: 2, te_doen: 0, open: 2, dicht: 0 });
  });
});
