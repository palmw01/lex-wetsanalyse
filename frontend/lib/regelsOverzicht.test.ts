import { describe, expect, it } from "vitest";

import type { Regel } from "./regels";
import { overzichtRijVan, regelFiltersUitParams, regelParamsVan } from "./regelsOverzicht";

describe("regelsOverzicht", () => {
  it("maakt van een regel in het werkgebied de rij van het overzicht, voor hetzelfde kaartje", () => {
    const r = {
      id: "r1", werkgebied_id: "wg", status: "concept", revisie: 2, herkomst: "regelspecialist", naam: "bepalen termijnbedrag",
      uitvoer: "termijnbedrag", inhoud: { soort: "berekening", brontype: "beleid", gevallen: [{}, {}] },
      regeltekst: { tekst: "Het termijnbedrag is …", markdown: "", gevallen: [] }, gewijzigd: "2026-12-16",
    } as unknown as Regel;
    expect(overzichtRijVan(r, "Termijnen")).toEqual({
      id: "r1", werkgebied_id: "wg", werkgebied_naam: "Termijnen", naam: "bepalen termijnbedrag", uitvoer: "termijnbedrag",
      status: "concept", revisie: 2, soort: "berekening", brontype: "beleid", gevallen: 2, regeltekst: "Het termijnbedrag is …",
      herkomst: "jurist", gewijzigd: "2026-12-16",
    });
  });

  it("houdt een wetsregel van Lex zoals hij is, zonder werkgebiednaam", () => {
    const r = {
      id: "r2", werkgebied_id: "wg", status: "geaccordeerd", revisie: 1, herkomst: "lex", naam: "", uitvoer: "x",
      inhoud: { soort: "beslissing", brontype: "wet", gevallen: [] }, regeltekst: { tekst: "", markdown: "", gevallen: [] },
      gewijzigd: "2026-12-16",
    } as unknown as Regel;
    expect(overzichtRijVan(r)).toMatchObject({ werkgebied_naam: "", brontype: "wet", herkomst: "lex", gevallen: 0 });
  });

  it("leest en schrijft de filters", () => {
    const f = regelFiltersUitParams(new URLSearchParams("q=termijn&status=concept&werkgebied=wg-1&mijn=1"));
    expect(f).toEqual({ q: "termijn", status: "concept", werkgebied: "wg-1", mijn: true });
    expect(regelParamsVan(f, "api").toString()).toBe("q=termijn&status=concept&werkgebied_id=wg-1&mijn=true");
  });
});
