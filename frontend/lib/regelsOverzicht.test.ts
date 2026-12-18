import { describe, expect, it } from "vitest";

import type { Regel } from "./regels";
import { ALLE } from "./status";
import {
  KETEN_KEUZES, legeKetenTekst, overzichtRijVan, type KetenFilter, regelFiltersUitParams, regelKaartTekst, regelParamsVan, regelPast,
} from "./regelsOverzicht";

describe("regelsOverzicht", () => {
  it("maakt van een regel in het werkgebied de rij van het overzicht, voor hetzelfde kaartje", () => {
    const r = {
      id: "r1", werkgebied_id: "wg", status: "concept", revisie: 2, herkomst: "jurist", naam: "bepalen termijnbedrag",
      relaties: { uitvoer: { id: "tb", naam: "termijnbedrag", status: "concept" } }, inhoud: { soort: "rekenregel", gevallen: [{}, {}] },
      regeltekst: { tekst: "Het termijnbedrag is …", markdown: "", gevallen: [] }, gewijzigd: "2026-12-16",
      poort: { mag: true, redenen: [] },
      stand: { status: "te_doen", reden: "Accorderen: eerst 2 open punten besluiten." },
    } as unknown as Regel;
    expect(overzichtRijVan(r, "Termijnen")).toEqual({
      id: "r1", werkgebied_id: "wg", werkgebied_naam: "Termijnen", naam: "bepalen termijnbedrag", uitvoer: "termijnbedrag",
      status: "concept", revisie: 2, soort: "rekenregel", gevallen: 2, regeltekst: "Het termijnbedrag is …",
      herkomst: "jurist", gewijzigd: "2026-12-16", stand: { status: "te_doen", reden: "Accorderen: eerst 2 open punten besluiten." },
    });
  });

  it("houdt een wetsregel van Lex zoals hij is, zonder werkgebiednaam", () => {
    const r = {
      id: "r2", werkgebied_id: "wg", status: "geaccordeerd", revisie: 1, herkomst: "lex", naam: "", relaties: { uitvoer: null },
      inhoud: { soort: "beslisregel", gevallen: [] }, regeltekst: { tekst: "", markdown: "", gevallen: [] },
      gewijzigd: "2026-12-16",
    } as unknown as Regel;
    expect(overzichtRijVan(r)).toMatchObject({ werkgebied_naam: "", uitvoer: "", herkomst: "lex", gevallen: 0 });
  });

  it("filtert de keten met de chips van een regel, op de stand van de api", () => {
    expect(KETEN_KEUZES.map((k) => k.label)).toEqual(["Alle", "Te doen", "Geaccordeerd", "Gevalideerd", "Afgewezen", "Vervangen"]);
    const r = (status: string, naam = "bepalen termijn") =>
      ({ stand: { status, reden: "" }, naam, relaties: { uitvoer: { id: "t", naam: "termijn", status: "concept" } }, regeltekst: { tekst: "De termijn is …" } }) as unknown as Regel;
    expect(regelPast(r("te_doen"), "te_doen", "")).toBe(true);
    expect(regelPast(r("geaccordeerd"), "te_doen", "")).toBe(false);
    expect(regelPast(r("geaccordeerd"), "geaccordeerd", "")).toBe(true);
    expect(regelPast(r("gevalideerd"), "geaccordeerd", "")).toBe(false);
    expect(regelPast(r("afgewezen"), "alle", "")).toBe(true);
    expect(regelPast(r("te_doen", "bepalen rente"), "alle", "termijn rente")).toBe(true);
    expect(regelPast(r("te_doen"), "alle", "boete")).toBe(false);
  });

  it("leest en schrijft de filters; een oude link op Concept opent Te doen, op Beleidsregel Geaccordeerd", () => {
    const f = regelFiltersUitParams(new URLSearchParams("q=termijn&status=concept&werkgebied=wg-1&mijn=1"));
    expect(f).toEqual({ q: "termijn", status: "te_doen", werkgebied: "wg-1", mijn: true });
    expect(regelParamsVan(f, "api").toString()).toBe("q=termijn&stand=te_doen&werkgebied_id=wg-1&mijn=true");
    expect(regelParamsVan(f, "pagina").toString()).toBe("q=termijn&status=te_doen&werkgebied=wg-1&mijn=1");
    const g = regelFiltersUitParams(new URLSearchParams("status=afgewezen"));
    expect(regelParamsVan(g, "api").toString()).toBe("stand=afgewezen");
    expect(regelFiltersUitParams(new URLSearchParams("status=geaccordeerd_als_beleidsregel")).status).toBe("geaccordeerd");
    expect(regelFiltersUitParams(new URLSearchParams("status=onzin")).status).toBe("alle");
    expect(regelParamsVan(regelFiltersUitParams(new URLSearchParams("")), "api").toString()).toBe("");
  });
});

describe("legeKetenTekst", () => {
  it("zegt per keuze wat er leeg is", () => {
    expect(legeKetenTekst(ALLE, "")).toMatch(/^Nog geen afleidingsregels/);
    expect(legeKetenTekst("te_doen" as KetenFilter, " ")).toBe("Niets te doen: elke regel is beoordeeld.");
    expect(legeKetenTekst("te_doen" as KetenFilter, "x")).toBe("Geen afleidingsregels bij deze keuze.");
    expect(legeKetenTekst(ALLE, "x")).toBe("Geen afleidingsregels bij deze keuze.");
  });
});

describe("de regel inhoud op een regelkaartje", () => {
  it("is de hoofdzin zonder voorwaarden en opsommingstekens", () => {
    expect(regelKaartTekst("De vervaldag is de dagtekening plus één maand\n- als er een aanslag is\n  - en …")).toBe("De vervaldag is de dagtekening plus één maand");
    expect(regelKaartTekst("\n- alleen een voorwaarde")).toBe("alleen een voorwaarde");
    expect(regelKaartTekst("")).toBe("");
    expect(regelKaartTekst("a ".repeat(200), 10)).toBe("a a a a a…");
  });
});
