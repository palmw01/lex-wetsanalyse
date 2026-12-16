import { describe, expect, it } from "vitest";

import {
  groepeerMetOpen, inWeergave, legeWeergave, openEenheden, openInWeergave, overzichtUrl, uitlegWeergave,
  weergaveUitParam, weergavenVoor, zoekOpen,
} from "./annotatieOverzicht";
import type { DocumentSamenvatting, WerkgebiedEenheid } from "./types";

function doc(over: Partial<DocumentSamenvatting> = {}): DocumentSamenvatting {
  return {
    slug: "s1", bwbId: "BWBR1", artikel: "9", lid: "", citeertitel: "Invorderingswet 1990",
    werkgebied: "", status: "in_review", aantal_elementen: 3, te_beoordelen: 3,
    per_aandacht: {}, per_klasse: {}, laatste_model: "", updated: "2026-08-01T10:00:00Z",
    ...over,
  };
}

function eenheid(over: Partial<WerkgebiedEenheid> = {}): WerkgebiedEenheid {
  return {
    bron_iri: "urn:bwb:BWBR1/artikel/9/lid/1", label: "Artikel 9, lid 1", regeling: "Invorderingswet 1990",
    bwb_id: "BWBR1", rol: "analyseren", stand: { status: "nieuw" }, lagen: [], ...over,
  };
}

describe("het overzicht van een werkgebied (plan annotaties-en-begrippen-scheiden A2/A3)", () => {
  it("kent Nog niet geannoteerd alleen in een werkgebied, achteraan", () => {
    expect(weergavenVoor(false).map((w) => w.waarde)).not.toContain("niet-geannoteerd");
    expect(weergavenVoor(true).map((w) => w.waarde)).toEqual(
      ["alle", "te_doen", "geaccordeerd", "niet-geannoteerd"]);
    expect(weergaveUitParam("niet-geannoteerd")).toBe("alle");
    expect(weergaveUitParam("niet-geannoteerd", true)).toBe("niet-geannoteerd");
  });

  it("maakt van een eenheid zonder laag een open kaart; een eenheid met laag staat er al als kaart", () => {
    const open = openEenheden([
      eenheid(),
      eenheid({ bron_iri: "b", stand: { status: "zonder_markeringen" } }),
      eenheid({ bron_iri: "c", stand: { status: "te_beoordelen" }, lagen: ["c"] }),
      // Een stand zonder laag die niet nieuw of leeg is (een laag op een artikel erboven) telt niet als open.
      eenheid({ bron_iri: "d", stand: { status: "beoordeeld" } }),
    ]);
    expect(open.map((e) => [e.bron_iri, e.soort])).toEqual([[eenheid().bron_iri, "nieuw"], ["b", "leeg"]]);
    expect(open[0]).toMatchObject({ label: "Artikel 9, lid 1", regeling: "Invorderingswet 1990", bwbId: "BWBR1" });
  });

  it("toont nieuw bij Nog niet geannoteerd en bij Alles, leeg alleen bij Alles; een laag nooit bij Nog niet geannoteerd", () => {
    const [nieuw, leeg] = openEenheden([eenheid(), eenheid({ bron_iri: "b", stand: { status: "zonder_markeringen" } })]);
    expect(openInWeergave(nieuw, "niet-geannoteerd")).toBe(true);
    expect(openInWeergave(nieuw, "alle")).toBe(true);
    expect(openInWeergave(nieuw, "te_doen")).toBe(false);
    expect(openInWeergave(leeg, "niet-geannoteerd")).toBe(false);
    expect(openInWeergave(leeg, "alle")).toBe(true);
    expect(inWeergave(doc(), "niet-geannoteerd")).toBe(false);
    expect(uitlegWeergave("niet-geannoteerd")).toMatch(/nog geen annotatie/);
    expect(uitlegWeergave("alle", true)).toMatch(/nog niet geannoteerd/);
    expect(uitlegWeergave("alle")).not.toMatch(/nog niet geannoteerd/);
    expect(legeWeergave("niet-geannoteerd")).toMatch(/geannoteerd/);
  });

  it("zoekt in de open eenheden zoals in de kaarten: woord voor woord, een kort woord heel", () => {
    const open = openEenheden([eenheid(), eenheid({ bron_iri: "x", label: "Artikel 19", regeling: "Wet X", bwb_id: "BWBR2" })]);
    expect(zoekOpen(open, "").length).toBe(2);
    expect(zoekOpen(open, "invorderingswet 9").map((e) => e.bron_iri)).toEqual([eenheid().bron_iri]);
    expect(zoekOpen(open, "bwbr2").map((e) => e.bron_iri)).toEqual(["x"]);
  });

  it("zet de open eenheden bij hun regeling, en een regeling met alleen open eenheden erachter", () => {
    const open = openEenheden([eenheid(), eenheid({ bron_iri: "y", regeling: "", bwb_id: "BWBR9" })]);
    const groepen = groepeerMetOpen([doc()], open);
    expect(groepen.map((g) => [g.bwbId, g.documenten.length, g.open.length])).toEqual([["BWBR1", 1, 1], ["BWBR9", 0, 1]]);
    expect(groepen[1].naam).toBe("BWBR9");
  });

  it("zet weergave en werkgebied in de URL, zonder de standaard", () => {
    expect(overzichtUrl("alle")).toBe("/annotaties");
    expect(overzichtUrl("te_doen")).toBe("/annotaties?weergave=te_doen");
    expect(overzichtUrl("niet-geannoteerd", "wg-1")).toBe("/annotaties?weergave=niet-geannoteerd&werkgebied=wg-1");
    expect(overzichtUrl("alle", "wg-1")).toBe("/annotaties?werkgebied=wg-1");
  });
});
