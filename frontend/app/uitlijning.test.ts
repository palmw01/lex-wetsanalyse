import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

// Uitlijning op elke breedte (7 nov 2026, melding van de gebruiker op een iPhone: filterknoppen die over twee regels
// liepen, kaartknoppen die ongelijk uit elkaar stonden). Elk patroon is één component in `components/ui`; deze toetsen
// houden de rest van de app daaraan. De browsertoets op 390 px staat in `scripts/test-werkgebieden.mjs`.

const ROOT = join(__dirname, "..");
const bron = (pad: string) => readFileSync(join(ROOT, pad), "utf8");
const alle = (map: string): string[] => readdirSync(join(ROOT, map)).flatMap((n) => {
  const pad = `${map}/${n}`;
  return statSync(join(ROOT, pad)).isDirectory() ? alle(pad) : pad.endsWith(".tsx") ? [pad] : [];
});
const tsx = () => [...alle("components"), ...alle("app")];

describe("filterchips staan in één KeuzeRij", () => {
  it("de rij wrapt nooit en scrolt horizontaal als hij niet past", () => {
    const chip = bron("components/ui/FilterChip.tsx");
    const rij = chip.slice(chip.indexOf("const KEUZERIJ"), chip.indexOf("export function KeuzeRij"));
    expect(rij).toMatch(/overflow-x-auto/);
    expect(rij).toMatch(/overflow-y-hidden/);
    expect(rij).toMatch(/min-w-0/);
    expect(rij).not.toMatch(/flex-wrap/);
    // Een chip breekt zijn eigen tekst niet af en krimpt niet in de rij.
    const knop = chip.slice(chip.indexOf("export function FilterChip"), chip.indexOf("const KEUZERIJ"));
    expect(knop).toMatch(/whitespace-nowrap/);
    expect(knop).toMatch(/shrink-0/);
  });

  it("wie een FilterChip gebruikt, zet hem in een KeuzeRij", () => {
    const los = tsx()
      .filter((f) => f !== "components/ui/FilterChip.tsx" && /<FilterChip\b/.test(bron(f)))
      .filter((f) => !/<KeuzeRij\b/.test(bron(f)));
    expect(los).toEqual([]);
  });

  it("de overzichtsbalk heeft een vaste indeling: chips en zoekveld op één regel vanaf sm", () => {
    const balk = bron("components/ui/OverzichtBalk.tsx");
    expect(balk).toMatch(/<KeuzeRij\b/);
    expect(balk).toMatch(/sm:grid-cols-\[minmax\(0,1fr\)_auto\]/);
    expect(balk).not.toMatch(/flex-wrap/);
  });
});

describe("een overzichtskaart eindigt in KaartActies", () => {
  const KAARTEN = ["components/werkgebieden/WerkgebiedKaart.tsx", "components/annotaties/AnnotatieKaart.tsx",
    "components/begrippen/BegripOverzichtKaart.tsx"];

  it("twee gelijke helften, even hoog", () => {
    const pagina = bron("components/ui/Pagina.tsx");
    const acties = pagina.slice(pagina.indexOf("function KaartActies"), pagina.indexOf("export function Tellers"));
    expect(acties).toMatch(/<KnopHelften/);
    // Gelijke delen die onder elkaar vallen als ze niet passen (melding gebruiker 17 dec 2026).
    expect(pagina).toMatch(/KNOP_HELFTEN = "flex flex-wrap gap-2 \[&>\*\]:min-w-fit \[&>\*\]:grow \[&>\*\]:basis-0/);
    // De overzichtskaart (`OverzichtKaart`) draagt de actierij; elke kaart geeft hem alleen zijn VerwijderKnop.
    const kaart = pagina.slice(pagina.indexOf("export function OverzichtKaart"), pagina.indexOf("export function OverzichtRaster"));
    expect(kaart).toMatch(/<KaartActies>/);
    expect(kaart).toMatch(/knopKlasse\("secondary", "sm"\)\}`\}>Openen</);
    for (const f of KAARTEN) {
      const s = bron(f);
      expect(s, f).toMatch(/<OverzichtKaart\b/);
      expect(s, f).toMatch(/<VerwijderKnop\b/);
      // Geen eigen kaartvorm of rijactie naast OverzichtKaart.
      expect(s, f).not.toMatch(/<article|<KaartActies|hover:-translate-y-0\.5|text-\[11px\]/);
    }
  });

  it("Verwijderen springt nergens met ml-auto naar rechts, en deelt de maten van Button", () => {
    const metMarge = tsx().filter((f) => /<VerwijderKnop[^>]*ml-auto/.test(bron(f)));
    expect(metMarge).toEqual([]);
    const knop = bron("components/ui/VerwijderKnop.tsx");
    expect(knop).toMatch(/knopVorm\("sm"\)/);
    expect(knop).not.toMatch(/min-h-\[|text-\[11px\]/);
  });
});

describe("een blok heeft één kop: BlokKop", () => {
  it("Sectie en Kaart gebruiken BlokKop, met de acties rechtsboven op elke breedte", () => {
    const lijst = bron("components/ui/Lijst.tsx");
    const kop = lijst.slice(lijst.indexOf("export function BlokKop"), lijst.indexOf("export function Sectie"));
    expect(kop).toMatch(/flex items-start justify-between/);
    expect(kop).not.toMatch(/flex-col/);
    const sectie = lijst.slice(lijst.indexOf("export function Sectie"), lijst.indexOf("export function Lijst("));
    expect(sectie).toMatch(/<BlokKop\b/);
    const pagina = bron("components/ui/Pagina.tsx");
    const kaart = pagina.slice(pagina.indexOf("export function Kaart("));
    expect(kaart.slice(0, kaart.indexOf("\n}\n"))).toMatch(/<BlokKop\b/);
  });
});

describe("een hoofdknop buiten de paginakop staat op een telefoon over de volle breedte", () => {
  it("Bespreek met Lex is w-full tot sm", () => {
    expect(bron("components/werkplek/VraagLexKnop.tsx")).toMatch(/const PRIMAIR = `\$\{knopKlasse\("primary", "sm"\)\} w-full sm:w-auto`/);
  });
});

describe("suggesties en kleine knoprijen", () => {
  it("de voorbeeldvragen staan in SuggestieRij: op een telefoon onder elkaar over de volle breedte", () => {
    const rij = bron("components/ui/Suggestie.tsx");
    expect(rij.slice(rij.indexOf("export function SuggestieRij"))).toMatch(/flex flex-col gap-2 \[&>\*\]:w-full sm:flex-row/);
    expect(bron("components/werkplek/WerkplekClient.tsx")).toMatch(/<SuggestieRij[^>]*>\s*\{VOORBEELDEN\.map/);
  });

  it("geen handgemaakte knop naast knopKlasse in KeuzeKaart en ElementPagina", () => {
    for (const f of ["components/werkplek/KeuzeKaart.tsx", "components/annotaties/ElementPagina.tsx"]) {
      const knoppen = [...bron(f).matchAll(/<button\b[\s\S]*?>/g)].map((m) => m[0]);
      const zelf = knoppen.filter((k) => /className="[^"]*\brounded-knop(-xs)?\b[^"]*\bborder\b/.test(k));
      expect(zelf, f).toEqual([]);
    }
    // De hint in de voet krijgt op een telefoon een eigen regel en springt pas vanaf sm naar rechts.
    expect(bron("components/werkplek/KeuzeKaart.tsx")).toMatch(/basis-full text-2xs text-faint sm:ml-auto/);
  });
});
