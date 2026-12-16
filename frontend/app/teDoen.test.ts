import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/** *Te doen* is één status (16 dec 2026, vraag gebruiker: "Te doen is gewoon een status, net als geaccordeerd"). Elk
 *  overzicht met een werkvoorraad – de annotaties, het begrippenkader, de afleidingsregels van een werkgebied – heeft
 *  dezelfde chips in dezelfde volgorde (`teDoenFilters` in `lib/teDoen.ts`), en op het kaartje hetzelfde gele label met de
 *  gele regel eronder (`OverzichtKaart teDoen`, `TeDoenLabel`). Deze toets houdt een tweede variant buiten de deur. */

const ROOT = join(__dirname, "..");
const alle = (map: string): string[] => readdirSync(join(ROOT, map)).flatMap((n) => {
  const pad = `${map}/${n}`;
  if (statSync(join(ROOT, pad)).isDirectory()) return alle(pad);
  return /\.tsx?$/.test(pad) && !/\.test\.tsx?$/.test(pad) ? [pad] : [];
});
const lees = (p: string) => readFileSync(join(ROOT, p), "utf8");
/** De code zonder commentaar: de uitleg mag *Te doen* noemen. */
const code = (p: string) => lees(p).replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const BRONNEN = [...alle("app"), ...alle("components"), ...alle("lib")];

describe("Te doen is één status met één chip en één label", () => {
  it("de naam en de sleutel staan alleen in lib/teDoen.ts", () => {
    const fout = BRONNEN.filter((p) => p !== "lib/teDoen.ts")
      .filter((p) => /["'`>]Te doen\b|["']te_doen["']/.test(code(p)));
    expect(fout).toEqual([]);
  });

  it("het gele label staat alleen in TeDoenLabel, en alleen OverzichtKaart zet het neer", () => {
    expect(code("components/ui/Lijst.tsx")).toMatch(/export function TeDoenLabel[\s\S]*toon="geel"[\s\S]*TE_DOEN_LABEL/);
    const gebruikers = BRONNEN.filter((p) => /<TeDoenLabel\b/.test(code(p)));
    expect(gebruikers).toEqual(["components/ui/Pagina.tsx"]);
    expect(code("components/ui/Pagina.tsx")).toMatch(/teDoen && <p className="text-xs text-aandacht-geel-tekst" data-te-doen>/);
  });

  it("een kaartje heeft één status: wat te doen is, draagt alleen Te doen, geen tweede statuslabel ernaast", () => {
    // Melding gebruiker 16 dec 2026: "Geaccordeerd" én "Te doen" op één kaartje kan niet.
    const kaart = code("components/ui/Pagina.tsx").match(/export function OverzichtKaart[\s\S]*?\n}\n/)?.[0] ?? "";
    expect(kaart).toMatch(/\{teDoen \? <TeDoenLabel \/> : status\}/);
    expect(kaart.match(/\{status\}/g) ?? []).toEqual([]);
  });

  it("de chips sluiten elkaar uit: een statuschip toont niets wat te doen is", () => {
    expect(code("lib/teDoen.ts")).toMatch(/if \(filter === TE_DOEN\) return item\.teDoen;\s*if \(item\.teDoen\) return false;/);
  });

  it.each([
    "components/annotaties/AnnotatieKaart.tsx", "components/begrippen/BegripOverzichtKaart.tsx",
    "components/regels/RegelOverzichtKaart.tsx", "components/werkgebieden/BegripVoorstellen.tsx",
  ])("%s geeft wat te doen is aan OverzichtKaart", (pad) => {
    expect(code(pad)).toMatch(/<OverzichtKaart\b[\s\S]*?\bteDoen=\{[\s\S]*?<\/OverzichtKaart>/);
  });

  it.each([
    ["lib/annotatieOverzicht.ts", /teDoenFilters</],
    ["lib/begripKader.ts", /teDoenFilters</],
    ["lib/regelsOverzicht.ts", /teDoenFilters</],
    ["lib/begrippenOverzicht.ts", /teDoenFilters</],
  ])("%s maakt zijn chips met teDoenFilters", (pad, patroon) => {
    expect(code(pad)).toMatch(patroon);
  });

  it.each([
    ["components/begrippen/BegrippenOverzichtClient.tsx", /BEGRIP_KEUZES\.map[\s\S]*apiTellers|apiTellers[\s\S]*BEGRIP_KEUZES\.map/],
    ["components/regels/RegelsOverzichtClient.tsx", /apiTellers\(KETEN_KEUZES/],
  ])("%s neemt de chips en tellers van de api via lib/teDoen.ts", (pad, patroon) => {
    expect(code(pad)).toMatch(patroon);
  });
});
