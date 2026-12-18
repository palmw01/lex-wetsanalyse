import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

// Markeringen per term kiezen (generieke componenten, vraag gebruiker 17 dec 2026): één weergave, `MarkeringTermen` met
// `TermRegel` en `MarkeringKeuze`. Geen tweede rij voor een term ernaast, en geen eigen venster met een bronboom om
// passages aan een begrip toe te voegen: dat gaat op de pagina Markeringen.
const ROOT = join(__dirname, "..");
function bestanden(map: string): string[] {
  return readdirSync(join(ROOT, map)).flatMap((naam) => {
    const pad = join(map, naam);
    if (statSync(join(ROOT, pad)).isDirectory()) return bestanden(pad);
    return /\.tsx$/.test(naam) && !/\.test\.tsx?$/.test(naam) ? [pad] : [];
  });
}
const CODE = ["app", "components"].flatMap(bestanden);
const bron = (pad: string) => readFileSync(join(ROOT, pad), "utf8");

describe("markeringen per term", () => {
  it("de rij van een term staat alleen in MarkeringTermen", () => {
    expect(CODE.filter((p) => /data-term-rij/.test(bron(p)))).toEqual([join("components", "werkgebieden", "MarkeringTermen.tsx")]);
  });
  it("de handelingen op een term staan alleen in TermHandelingen", () => {
    expect(CODE.filter((p) => /data-term-handelingen/.test(bron(p)))).toEqual([join("components", "werkgebieden", "MarkeringTermen.tsx")]);
  });
  it("Passages toevoegen opent de pagina Markeringen, geen venster", () => {
    expect(CODE.filter((p) => /data-passages-dialoog|PassagesDialoog/.test(bron(p)))).toEqual([]);
  });
});
