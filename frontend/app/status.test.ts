import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/** Eén status per object (besluit gebruiker 16 dec 2026, `docs/architectuur/plan-statussen.md`). De api bepaalt de
 *  weergavestatus (`stand`); de webapp toont hem met één label (`StandLabel`) en één set woorden (`lib/status.ts`), en de
 *  chips van elk overzicht komen uit `statusFilters`. Deze toets houdt een tweede statuspil, -tabel of -chip buiten de deur. */

const ROOT = join(__dirname, "..");
const alle = (map: string): string[] => readdirSync(join(ROOT, map)).flatMap((n) => {
  const pad = `${map}/${n}`;
  if (statSync(join(ROOT, pad)).isDirectory()) return alle(pad);
  return /\.tsx?$/.test(pad) && !/\.test\.tsx?$/.test(pad) ? [pad] : [];
});
const lees = (p: string) => readFileSync(join(ROOT, p), "utf8");
/** De code zonder commentaar: de uitleg mag de woorden noemen. */
const code = (p: string) => lees(p).replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const BRONNEN = [...alle("app"), ...alle("components"), ...alle("lib")];

describe("één status per object", () => {
  it("het woord Te doen staat alleen in lib/status.ts", () => {
    const fout = BRONNEN.filter((p) => p !== "lib/status.ts").filter((p) => /["'`>]Te doen\b/.test(code(p)));
    expect(fout).toEqual([]);
  });

  it("geen eigen statustabel of tweede statuspil naast StandLabel", () => {
    const verboden = /\b(REGEL_STATUS_TOON|BEGRIP_STATUS_TOON|DOCUMENT_STATUS_TOON|SCENARIO_STATUS_LABEL|SCENARIO_STATUS_TOON|OPEN_PUNT_STATUS_LABEL|voortgangToon|GevalideerdLabel|TeDoenLabel|teDoenFilters)\b/;
    expect(BRONNEN.filter((p) => verboden.test(code(p)))).toEqual([]);
    // STATUS (de woorden en tonen) leest alleen het label zelf; de rest geeft een stand door.
    expect(BRONNEN.filter((p) => p !== "lib/status.ts" && p !== "components/ui/Lijst.tsx")
      .filter((p) => /\bSTATUS\[/.test(code(p)))).toEqual([]);
    expect(code("components/ui/Lijst.tsx")).toMatch(/export function StandLabel[\s\S]*STATUS\[s\.status\]/);
  });

  it("één woord voor één ding (besluit gebruiker 16 dec 2026)", () => {
    // De annotatie accordeer je, een markering wijs je af, en wat Lex zelf naliep is geen oordeel van een mens.
    const verboden = /Annotatie afronden|Bevestigd door review|"Verworpen\.|reject: "verworpen"|"Juridisch juist"/;
    expect(BRONNEN.filter((p) => verboden.test(code(p)))).toEqual([]);
  });

  it("een kaartje heeft één status: OverzichtKaart toont de stand, of anders één fase", () => {
    const kaart = code("components/ui/Pagina.tsx");
    expect(kaart).toMatch(/\{stand \? <StandLabel stand=\{stand\} \/> : fase\}/);
    expect(kaart).toMatch(/stand\?\.reden && <p/);
  });

  it.each([
    "components/annotaties/AnnotatieKaart.tsx",
    "components/begrippen/BegripOverzichtKaart.tsx",
    "components/regels/RegelOverzichtKaart.tsx",
    "components/werkgebieden/BegripVoorstellen.tsx",
  ])("%s geeft een stand aan OverzichtKaart, geen eigen label", (pad) => {
    expect(code(pad)).toMatch(/<OverzichtKaart\b[\s\S]*?\bstand=\{[\s\S]*?<\/OverzichtKaart>/);
    expect(code(pad)).not.toMatch(/<OverzichtKaart\b[^>]*\bstatus=\{/);
  });

  it.each([
    ["lib/annotatieOverzicht.ts", /statusFilters\("annotatie"\)/],
    ["lib/begripKader.ts", /statusFilters\("begrip"\)/],
    ["lib/regelsOverzicht.ts", /statusFilters\("regel"\)/],
    ["lib/begrippenOverzicht.ts", /statusFilters\("begrip"\)/],
  ])("%s maakt zijn chips met statusFilters", (pad, patroon) => {
    expect(code(pad)).toMatch(patroon);
  });

  it.each([
    ["components/begrippen/BegrippenOverzichtClient.tsx", /apiTellers\(BEGRIP_KEUZES/],
    ["components/regels/RegelsOverzichtClient.tsx", /apiTellers\(KETEN_KEUZES/],
  ])("%s neemt de tellers van de api over", (pad, patroon) => {
    expect(code(pad)).toMatch(patroon);
  });
});
