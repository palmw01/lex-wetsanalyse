import { describe, expect, it } from "vitest";

import type { Regel } from "./regels";
import {
  KETEN_KEUZES, overzichtRijVan, regelFiltersUitParams, regelParamsVan, regelPast, regelTeDoen, teDoenVanRij,
} from "./regelsOverzicht";

describe("regelsOverzicht", () => {
  it("maakt van een regel in het werkgebied de rij van het overzicht, voor hetzelfde kaartje", () => {
    const r = {
      id: "r1", werkgebied_id: "wg", status: "concept", revisie: 2, herkomst: "regelspecialist", naam: "bepalen termijnbedrag",
      uitvoer: "termijnbedrag", inhoud: { soort: "berekening", brontype: "beleid", gevallen: [{}, {}] },
      regeltekst: { tekst: "Het termijnbedrag is …", markdown: "", gevallen: [] }, gewijzigd: "2026-12-16",
      accorderen: { mag: true, redenen: [] }, open_punten: { open: 2, totaal: 3 },
    } as unknown as Regel;
    expect(overzichtRijVan(r, "Termijnen")).toEqual({
      id: "r1", werkgebied_id: "wg", werkgebied_naam: "Termijnen", naam: "bepalen termijnbedrag", uitvoer: "termijnbedrag",
      status: "concept", revisie: 2, soort: "berekening", brontype: "beleid", gevallen: 2, regeltekst: "Het termijnbedrag is …",
      herkomst: "jurist", gewijzigd: "2026-12-16", te_doen_zin: "Accorderen: eerst 2 open punten besluiten.",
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

  it("een concept is te doen, en de zin zegt wat accorderen nog vraagt", () => {
    const basis: Parameters<typeof regelTeDoen>[0] = { status: "concept", herkomst: "jurist", accorderen: { mag: true, redenen: [] } };
    expect(regelTeDoen({ ...basis, open_punten: { open: 1, totaal: 1 } })).toBe("Accorderen: eerst 1 open punt besluiten.");
    expect(regelTeDoen({ ...basis, accorderen: { mag: false, redenen: ["Een drager is nog niet beoordeeld."] } }))
      .toBe("Accorderen: Een drager is nog niet beoordeeld.");
    expect(regelTeDoen(basis)).toBe("Beoordelen en accorderen.");
    expect(regelTeDoen({ ...basis, herkomst: "lex" })).toBe("Voorstel van Lex: beoordelen en accorderen.");
    expect(regelTeDoen({ ...basis, status: "geaccordeerd" })).toBeUndefined();
    // Het overzicht van de api kent alleen de status: dan de algemene zin.
    expect(teDoenVanRij({ status: "concept", herkomst: "lex" })).toBe("Voorstel van Lex: beoordelen en accorderen.");
    expect(teDoenVanRij({ status: "concept", herkomst: "jurist", te_doen_zin: "Accorderen: x" })).toBe("Accorderen: x");
    expect(teDoenVanRij({ status: "afgewezen", herkomst: "jurist" })).toBeUndefined();
  });

  it("filtert de keten met de chips van elk overzicht; Concept gaat op in Te doen", () => {
    expect(KETEN_KEUZES.map((k) => k.label)).toEqual(["Alle", "Te doen", "Geaccordeerd", "Beleidsregel", "Afgewezen", "Vervangen"]);
    const r = (status: Regel["status"], naam = "bepalen termijn") =>
      ({ status, naam, uitvoer: "termijn", regeltekst: { tekst: "De termijn is …" } }) as Regel;
    expect(regelPast(r("concept"), "te_doen", "")).toBe(true);
    expect(regelPast(r("geaccordeerd"), "te_doen", "")).toBe(false);
    expect(regelPast(r("geaccordeerd"), "geaccordeerd", "")).toBe(true);
    expect(regelPast(r("afgewezen"), "alle", "")).toBe(true);
    expect(regelPast(r("concept", "bepalen rente"), "alle", "termijn rente")).toBe(true);
    expect(regelPast(r("concept"), "alle", "boete")).toBe(false);
  });

  it("leest en schrijft de filters; een oude link op Concept opent Te doen", () => {
    const f = regelFiltersUitParams(new URLSearchParams("q=termijn&status=concept&werkgebied=wg-1&mijn=1"));
    expect(f).toEqual({ q: "termijn", status: "te_doen", werkgebied: "wg-1", mijn: true });
    expect(regelParamsVan(f, "api").toString()).toBe("q=termijn&te_doen=true&werkgebied_id=wg-1&mijn=true");
    expect(regelParamsVan(f, "pagina").toString()).toBe("q=termijn&status=te_doen&werkgebied=wg-1&mijn=1");
    const g = regelFiltersUitParams(new URLSearchParams("status=afgewezen"));
    expect(regelParamsVan(g, "api").toString()).toBe("status=afgewezen&te_doen=false");
    expect(regelFiltersUitParams(new URLSearchParams("status=onzin")).status).toBe("alle");
    expect(regelParamsVan(regelFiltersUitParams(new URLSearchParams("")), "api").toString()).toBe("");
  });
});
