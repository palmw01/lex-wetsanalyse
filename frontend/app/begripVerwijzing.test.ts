import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/** Eén verwijzing naar een begrip (aanklikbare regelzin, 18 dec 2026): de naam van een begrip in een werkgebied is
 *  `BegripVerwijzing` – lintblauw en onderstreept, een stippellijn als het nog niet vaststaat, de tooltip met het
 *  waardebereik en "afgeleid door". Ervoor waren er vier eigen varianten: een lokale `BegripLink` in de kenmerken van
 *  een regel, losse `Link`s in de relaties, een knop in de relaties van een begrip en de basisgegevens als label. */

const ROOT = join(__dirname, "..");
const MAP = "components/werkgebieden";
const bestanden = readdirSync(join(ROOT, MAP)).filter((n) => n.endsWith(".tsx")).map((n) => `${MAP}/${n}`);
const lees = (p: string) => readFileSync(join(ROOT, p), "utf8");

/** Waar `begripPad` nog mag staan buiten een navigatie (`router.push`), met de reden. */
const UITZONDERINGEN: Record<string, string> = {
  [`${MAP}/BegripVerwijzing.tsx`]: "de verwijzing zelf",
  // "Open het begrip" in een melding en "begrip openen" bij een besloten groep zijn handelingen, geen naam van een begrip.
  [`${MAP}/BegripTerm.tsx`]: "handelingslinks zonder de naam",
  // De terugweg na het koppelen (`router.push(terug)`, *Annuleren*); de naam erboven is een BegripVerwijzing.
  [`${MAP}/NogZonderBegrip.tsx`]: "de terugweg naar het begrip",
};

describe("een begrip in een werkgebied is BegripVerwijzing", () => {
  it("geen eigen link naar begripPad naast BegripVerwijzing", () => {
    const fout = bestanden.filter((p) => !(p in UITZONDERINGEN)).filter((p) => {
      const zonderNavigatie = lees(p).replace(/router\.(push|replace)\(begripPad\(/g, "");
      return /\bbegripPad\(/.test(zonderNavigatie);
    });
    expect(fout).toEqual([]);
  });

  it("geen lokale BegripLink of eigen knop met de naam van een begrip", () => {
    expect(bestanden.filter((p) => /function BegripLink\b[\s\S]{0,200}<Link\b/.test(lees(p)))).toEqual([]);
    expect(bestanden.filter((p) => /onClick=\{\(\) => onNaarBegrip\??\.?\(/.test(lees(p)))).toEqual([]);
  });

  it("de regeltekst gaat door RegelZin, niet rechtstreeks door Markdown", () => {
    for (const p of [`${MAP}/RegelInhoud.tsx`, `${MAP}/RegelVoorstellenPerBlok.tsx`]) {
      const s = lees(p);
      expect(s, p).toContain("<RegelZin");
      expect(s, p).not.toMatch(/<Markdown tekst=\{[^}]*regeltekst/);
    }
  });

  it("de uitzonderingen bestaan nog en gebruiken begripPad", () => {
    for (const p of Object.keys(UITZONDERINGEN)) expect(lees(p), p).toMatch(/\bbegripPad\(/);
  });
});
