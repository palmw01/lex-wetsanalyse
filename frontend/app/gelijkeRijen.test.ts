import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const ROOT = join(__dirname, "..");
const bron = (pad: string) => readFileSync(join(ROOT, pad), "utf8");

// Melding gebruiker 23 nov 2026: de annotatie in lijn met de begrippen en de afleidingsregels. Een markering in de review
// is gebouwd uit dezelfde gedeelde onderdelen als een passage van een begrip en een rij naar een object; geen eigen stijl.
describe("de review in lijn met begrip en regel", () => {
  const kaart = bron("components/werkplek/ReviewQueue.tsx");

  // Vraag gebruiker 17 dec 2026: de review is een lijst rijen zoals het tabblad Markeringen; open een rij voor de beslissing.
  it("de review is een lijst GroepRij's in het kader GROEP_LIJST, zonder eigen kaartje of gekleurde rand", () => {
    expect(kaart).toMatch(/<ul aria-label="Markeringen om te beoordelen" className=\{GROEP_LIJST\}>/);
    expect(kaart).toMatch(/<GroepRij\b/);
    expect(kaart).toMatch(/uitklap=\{\{ open: actief, onWissel: onKies/);
    expect(kaart).not.toMatch(/RIJ_KADER|border-l-4|border-l-aandacht/);
    expect(bron("components/ui/Pagina.tsx")).toMatch(/<ul aria-label=\{label\} className=\{GROEP_LIJST\}>/);
  });

  it("open een rij: Akkoord en Verwerpen zoals Openen · Verwijderen, als twee gelijke helften", () => {
    const beslissing = kaart.slice(kaart.indexOf("function KaartBeslissing"));
    expect(beslissing).toMatch(/<KnopHelften>/);
    expect(beslissing).toMatch(/<BeslisKnop soort="akkoord"/);
    expect(beslissing).toMatch(/knopKlasse\("afwijzen", "sm"\)/);
  });

  it("een lang citaat staat open voluit, in de gedeelde PassageCitaat", () => {
    expect(kaart).toMatch(/\{lang && <PassageCitaat tekst=\{el\.tekst\} \/>\}/);
    expect(kaart).toMatch(/<span data-kaart-citaat>/);
    expect(bron("components/werkgebieden/BegripPassages.tsx")).toMatch(/<PassageCitaat tekst=/);
  });

  it("op slot is de klasse een KlasseLabel; het oordeel een StatusLabel", () => {
    expect(kaart).toMatch(/<KlasseLabel klasse=\{el\.klasse\}>/);
    expect(kaart).toMatch(/<StatusLabel toon=\{el\.lifecycle === "rejected" \? "rood" : "groen"\}>/);
  });

  it("de metaregel zoals onder een rij: text-xs, zonder lijn erboven", () => {
    const meta = kaart.slice(kaart.indexOf("data-kaart-meta"), kaart.indexOf(">", kaart.indexOf("data-kaart-meta")));
    expect(meta).toMatch(/text-xs text-muted/);
    expect(meta).not.toMatch(/border-t|text-3xs/);
  });

  it("de filters zijn FilterChips in een KeuzeRij, zoals in de overzichten", () => {
    expect(kaart).toMatch(/<KeuzeRij label="Filter de reviewlijst"/);
    expect(kaart).toMatch(/<FilterChip key=\{f\.waarde\}/);
    expect(kaart).not.toMatch(/aria-pressed=\{filter === f\.waarde\}/);
  });
});
