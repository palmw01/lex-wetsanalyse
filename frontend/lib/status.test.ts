import { describe, expect, it } from "vitest";
import { standUitAntwoord } from "./status";

import {
  ALLE, STATUS, STATUSSEN_PER_SOORT, apiTellers, filterUitParam, parseStand, pastBijStatus, statusFilters, statusTellers,
  teDoenStand, teDoenVooraan, zetStatusParam, type Stand,
} from "./status";

const s = (status: Stand["status"], reden = ""): Stand => ({ status, reden });

describe("één status per object (lib/status.ts)", () => {
  it("leest een stand streng: een onbekende status valt weg, een reden alleen bij Te doen", () => {
    expect(parseStand({ status: "te_doen", reden: "Beoordelen." })).toEqual(s("te_doen", "Beoordelen."));
    expect(parseStand({ status: "geaccordeerd", reden: "x" })).toEqual(s("geaccordeerd"));
    expect(parseStand({ status: "concept" })).toBeUndefined();
    expect(parseStand({ status: "te_doen", reden: 3 })).toEqual(s("te_doen"));
    expect(parseStand(null)).toBeUndefined();
    expect(parseStand("te_doen")).toBeUndefined();
    expect(teDoenStand("Voorstel van Lex.")).toEqual(s("te_doen", "Voorstel van Lex."));
  });

  it("heeft per soort de chips Alle en zijn statussen, met de woorden van STATUS", () => {
    expect(statusFilters("begrip").map((f) => f.label)).toEqual(["Alle", "Te doen", "Geaccordeerd", "Gevalideerd", "Vervangen"]);
    expect(statusFilters("regel").map((f) => f.waarde)).toEqual([ALLE, ...STATUSSEN_PER_SOORT.regel]);
    expect(statusFilters("annotatie").map((f) => f.label)).toEqual(["Alle", "Te doen", "Geaccordeerd"]);
    expect(STATUS.te_doen.toon).toBe("geel");
    expect(STATUS.afgewezen.toon).toBe("neutraal");
  });

  it("leest een chip uit de URL, met oude waarden; onzin wordt Alle", () => {
    const f = statusFilters("begrip");
    expect(filterUitParam(f, "gevalideerd")).toBe("gevalideerd");
    expect(filterUitParam(f, "concept", { concept: "te_doen" })).toBe("te_doen");
    expect(filterUitParam(f, "onzin")).toBe(ALLE);
    expect(filterUitParam(f, null)).toBe(ALLE);
  });

  it("de chips sluiten elkaar uit en tellen op tot Alle", () => {
    const items = [s("te_doen", "a"), s("geaccordeerd"), s("te_doen", "b"), s("gevalideerd"), undefined];
    expect(pastBijStatus(ALLE, undefined)).toBe(true);
    expect(pastBijStatus("te_doen", s("geaccordeerd"))).toBe(false);
    const t = statusTellers(statusFilters("begrip"), items, (x) => x);
    expect(t).toEqual({ alle: 5, te_doen: 2, geaccordeerd: 1, gevalideerd: 1, vervangen: 0 });
    expect(teDoenVooraan([1, 2, 3], (n) => (n === 3 ? s("te_doen") : s("geaccordeerd")))).toEqual([3, 1, 2]);
  });

  it("zet de chip op de pagina als status en naar de api als stand", () => {
    const qs = (f: string, voor: "pagina" | "api") => {
      const p = new URLSearchParams();
      zetStatusParam(p, f, voor);
      return p.toString();
    };
    expect(qs("te_doen", "api")).toBe("stand=te_doen");
    expect(qs("te_doen", "pagina")).toBe("status=te_doen");
    expect(qs(ALLE, "api")).toBe("");
  });

  it("neemt de tellers van de api over; Alle is de som, zonder per_stand geen tellers", () => {
    const f = statusFilters("regel");
    expect(apiTellers(f, null)).toEqual({});
    expect(apiTellers(f, { per_status: { concept: 2 } })).toEqual({});
    expect(apiTellers(f, { per_stand: { te_doen: 3, afgewezen: 1 } }))
      .toEqual({ alle: 4, te_doen: 3, geaccordeerd: 0, gevalideerd: 0, afgewezen: 1, vervangen: 0 });
  });
});

describe("standUitAntwoord", () => {
  it("leest de ene status van een nieuw antwoord, met de reden alleen bij te doen", () => {
    expect(standUitAntwoord({ status: "te_doen", te_doen: "Accorderen." })).toEqual({ status: "te_doen", reden: "Accorderen." });
    expect(standUitAntwoord({ status: "te_doen" })).toEqual({ status: "te_doen", reden: "" });
    expect(standUitAntwoord({ status: "vervangen", te_doen: "x" })).toEqual({ status: "vervangen", reden: "" });
  });

  it("vertaalt een ouder bericht met de opgeslagen status en losse vlaggen", () => {
    expect(standUitAntwoord({ status: "concept" })).toEqual({ status: "te_doen", reden: "" });
    expect(standUitAntwoord({ status: "geaccordeerd", herbeoordelen: true, gevalideerd: true }))
      .toEqual({ status: "te_doen", reden: "Herbeoordelen." });
    expect(standUitAntwoord({ status: "geaccordeerd", gevalideerd: true })).toEqual({ status: "gevalideerd", reden: "" });
    expect(standUitAntwoord({ status: "geaccordeerd" })).toEqual({ status: "geaccordeerd", reden: "" });
    expect(standUitAntwoord({ status: "geaccordeerd_als_beleidsregel" })).toEqual({ status: "geaccordeerd", reden: "" });
    expect(standUitAntwoord({ status: "onbekend" })).toBeUndefined();
  });
});
