import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

// Begrippen alleen in het kader (plan annotaties-en-begrippen-scheiden A4, kernprincipe: één component per patroon). Een
// begrip uit markeringen maken gebeurt alleen in *Nog zonder begrip*; markeringen aan een bestaand begrip koppelen ook,
// want *Passages toevoegen* op de begrippagina opent die pagina met het begrip als doel (17 dec 2026). Geen tweede selectiebalk ernaast, zoals de oude tab Elementen had.
// De ene andere plek is Afleidingsregels › Markeringen (18 dec 2026, handleiding 3b): daar maak je het regelbegrip
// "bepalen <uitvoer>" op de afleidingsregel-markeringen, en zet je ze buiten behandeling (*Geen regel*), met dezelfde
// generieke handelingen (`TermHandelingen` in `MarkeringTermen`).
const ROOT = join(__dirname, "..");
const bron = (pad: string) => readFileSync(join(ROOT, pad), "utf8");
function bestanden(map: string): string[] {
  return readdirSync(join(ROOT, map)).flatMap((naam) => {
    const pad = join(map, naam);
    if (statSync(join(ROOT, pad)).isDirectory()) return bestanden(pad);
    return /\.tsx?$/.test(naam) && !/\.test\.tsx?$/.test(naam) ? [pad] : [];
  });
}
const CODE = ["app", "components", "lib"].flatMap(bestanden).filter((p) => p !== join("lib", "api.ts"));
const gebruikers = (fn: string) => CODE.filter((p) => new RegExp(`\\b${fn}\\(`).test(bron(p))).sort();
const NOG_ZONDER = join("components", "werkgebieden", "NogZonderBegrip.tsx");
const PASSAGES = join("components", "werkgebieden", "BegripPassages.tsx");
const REGEL_MARKERINGEN = join("components", "werkgebieden", "RegelMarkeringen.tsx");

describe("begrippen maken alleen in het kader", () => {
  it("maakBegrip staat alleen in NogZonderBegrip en, voor het regelbegrip, in RegelMarkeringen", () => {
    expect(gebruikers("maakBegrip")).toEqual([NOG_ZONDER, REGEL_MARKERINGEN]);
  });

  it("koppelElementen staat alleen in NogZonderBegrip; de begrippagina heeft geen eigen kiezer", () => {
    expect(gebruikers("koppelElementen")).toEqual([NOG_ZONDER]);
    expect(bron(PASSAGES)).not.toMatch(/<Dialog\b|haalInventaris|BronBoom/);
  });

  it("buiten behandeling zetten staat alleen in NogZonderBegrip en RegelMarkeringen; terughalen alleen in NogZonderBegrip", () => {
    expect(gebruikers("zetBuitenBehandeling")).toEqual([NOG_ZONDER, REGEL_MARKERINGEN]);
    expect(gebruikers("zetTerugInBehandeling")).toEqual([NOG_ZONDER]);
  });

  it("de knop Nieuw begrip uit selectie komt niet terug", () => {
    expect(CODE.filter((p) => /Nieuw begrip uit selectie/.test(bron(p)))).toEqual([]);
  });
});
