import { describe, expect, it } from "vitest";

import { bronselectieVanKaart } from "./artefact";
import {
  deelvraagInhoud, ledenVan, ordenVoorstellen, paneelTelling, voorstellenBij,
  bronnenZin, deelvraagStand, parseBronselectie, zoekvraagZin, slotZin, voortgangZin, zoekBeperkingen,
} from "./bronselectie";
import { parseVraagkaart } from "./vraagkaart";

const deelvraag = (id: string, over: Record<string, unknown> = {}) => ({
  id, nr: Number(id.slice(1)), vraag: `Vraag ${id}?`, status: "niet_gestart", fase: "kern", open_punten: [], revisie: 0,
  opnieuw_bekijken: false, klaar: false, bronnen: [], kandidaten: [],
  telling: { voorgesteld: 0, niet_gekozen: 0, uitgesloten: 0, opgenomen: 0 }, beoordelen: { mag: true, redenen: [] }, ...over,
});
const RUW = {
  werkgebied_id: "wg1", naam: "Betalingstermijnen", revisie: 3, modus: "deelvragen", actief: "d2", volgende: "d3",
  alle_klaar: false, zonder_deelvraag: [],
  deelvragen: [
    deelvraag("d1", { status: "voorlopig_afgerond", klaar: true,
      bronnen: [{ selectie_id: "s1", bron_iri: "urn:bwb:BWBR0004770:artikel:9", label: "Artikel 9", rol: "context" }] }),
    deelvraag("d2", { status: "in_behandeling", open_punten: [{ tekst: "Bijzondere invorderbaarheid" }],
      kandidaten: [{ id: "K1", bron_iri: "urn:bwb:BWBR0004770:artikel:10", label: "Artikel 10", rol: "kern",
        bewijs_soorten: ["verwijzing", "onzin"], stand: "niet_gekozen", overal: false },
      { id: "K2", bron_iri: "urn:bwb:BWBR0004770:artikel:3", label: "Artikel 3", rol: "kern",
        bewijs_soorten: ["genoemd"], stand: "voorgesteld", overal: false,
        bewijs: [{ methode: "deelvraag", detail: { zoekvraag: "c" } }, { methode: "grondslag", detail: { zoekvraag: "a" } },
          { methode: "deelvraag", detail: { zoekvraag: "x" } }] }] }),
    deelvraag("d3"), { geen: "id" },
  ],
  zoekdekking: { gezocht: true, verouderd: false, volledig: false, onvolledig: ["deelvraag"], reden: "" },
};

describe("bronselectie", () => {
  it("maakt van een onbekende stand geen voorstel", () => {
    const o = parseBronselectie({ werkgebied_id: "w", deelvragen: [{ id: "d1", vraag: "v", kandidaten: [
      { id: "k1", bron_iri: "urn:x", label: "x", stand: "nieuwe_stand" }] }] });
    expect(o?.deelvragen[0].kandidaten[0].stand).toBe("onbekend");
  });
  it("leest het overzicht streng waar het telt", () => {
    const o = parseBronselectie(RUW)!;
    expect(o.deelvragen.map((d) => d.id)).toEqual(["d1", "d2", "d3"]);
    expect(o.deelvragen[0].bronnen[0].rol).toBe("context");
    expect(o.deelvragen[1].kandidaten[0]).toMatchObject({ stand: "niet_gekozen", bewijs_soorten: ["verwijzing"] });
    // Zelf genoemd (4 nov 2026) is een eigen soort bewijs, naast die van Lex.
    expect(o.deelvragen[1].kandidaten[1].bewijs_soorten).toEqual(["genoemd"]);
    // De zoekvraag (a–d) uit het bewijs, op volgorde; een onbekende telt niet.
    expect(o.deelvragen[1].kandidaten[1].zoekvragen).toEqual(["a", "c"]);
    expect(o.deelvragen[1].kandidaten[0].zoekvragen).toEqual([]);
    expect(zoekvraagZin("a")).toBe("zoekvraag a · bestaansrecht");
    expect(parseBronselectie({ deelvragen: [] })).toBeUndefined();
    expect(voortgangZin(o)).toBe("1 van 3 deelvragen afgerond");
  });

  it("een afgekapte zoekopdracht staat er, en de slotzin zegt nooit 'volledig'", () => {
    const o = parseBronselectie(RUW)!;
    expect(zoekBeperkingen(o.zoekdekking)).toEqual(["Niet alles is doorzocht (deelvraag): de voorstellen kunnen onvolledig zijn."]);
    expect(slotZin(o)).toMatch(/nog niet beoordeeld/);
    const klaar = parseBronselectie({ ...RUW, deelvragen: [deelvraag("d1", { status: "beoordeeld", klaar: true })],
      zoekdekking: { gezocht: true, volledig: true, onvolledig: [] } })!;
    expect(slotZin(klaar)).toMatch(/binnen de vastgestelde afbakening en de beschikbare bronnen/);
    expect(slotZin(klaar)).toMatch(/geen oordeel dat de analyse juridisch volledig is/);
  });

  it("een kaartje van de bronselectie wijst naar het paneel van zijn werkgebied", () => {
    const k = parseVraagkaart({ intake_id: "bs-wg1", modus: "bronselectie", stap: "bs_afronden", deelvraag_id: "d2",
      vraag: "Hoe rond je deelvraag 2 af?" });
    expect(bronselectieVanKaart(k)).toEqual({ soort: "bronselectie", werkgebied_id: "wg1", run_id: "", deelvraag_id: "d2", titel: "" });
    expect(bronselectieVanKaart(parseVraagkaart({ intake_id: "ik1", stap: "naam", vraag: "Naam?" }))).toBeUndefined();
  });
});

describe("paneelTelling", () => {
  it("telt na de kernfase een kernvoorstel dat nog openstaat bij wat eraan hangt (acceptatie 18 nov 2026)", () => {
    const k = (rol: string, stand: string) => ({ rol, stand }) as never;
    const d = { kandidaten: [k("kern", "voorgesteld"), k("kern", "niet_gekozen"), k("afhankelijkheid", "voorgesteld"), k("kern", "opgenomen")] };
    expect(paneelTelling(d, "bs_bepalingen")).toEqual({ kandidaten: 2, opgenomen: 1 });
    expect(paneelTelling(d, "bs_afhankelijkheden")).toEqual({ kandidaten: 2, opgenomen: 0 });
  });
});

describe("ordenVoorstellen", () => {
  it("zet wat op een besluit wacht voorop en houdt wat niet gekozen is apart", () => {
    const k = (id: string, stand: "voorgesteld" | "niet_gekozen" | "uitgesloten") => ({ id, stand });
    const { open, nietGekozen } = ordenVoorstellen([k("a", "niet_gekozen"), k("b", "uitgesloten"), k("c", "voorgesteld"), k("d", "niet_gekozen")]);
    expect(open.map((x) => x.id)).toEqual(["c", "b"]);
    expect(nietGekozen.map((x) => x.id)).toEqual(["a", "d"]);
  });
});

describe("voorstellenBij: de uitgesloten voorstellen (verzoek gebruiker 9 dec 2026)", () => {
  const k = (id: string, stand: "voorgesteld" | "niet_gekozen" | "uitgesloten" | "opgenomen") => ({ id, stand });
  const lijst = [k("a", "voorgesteld"), k("b", "uitgesloten"), k("c", "opgenomen"), k("d", "niet_gekozen")];
  it("toont ze op de deelvraagpagina en naast het gesprek", () => {
    expect(voorstellenBij(lijst, "tonen").map((x) => x.id)).toEqual(["a", "b", "d"]);
  });
  it("verbergt ze op de tab Bronnen zonder filter", () => {
    expect(voorstellenBij(lijst, "verbergen").map((x) => x.id)).toEqual(["a", "d"]);
  });
  it("toont alleen die met het filter Uitgesloten", () => {
    expect(voorstellenBij(lijst, "alleen").map((x) => x.id)).toEqual(["b"]);
  });
});

describe("de stand van een deelvraag in een rij (spoor K)", () => {
  it("is de voortgang van de bronselectie, geen begrip", () => {
    expect(deelvraagStand(undefined)).toBeUndefined();
    const stand = { status: "te_doen", reden: "Beoordelen." } as const;
    expect(deelvraagStand({ stand })).toBe(stand);
  });

  it("telt bronnen in gewone woorden", () => {
    expect([bronnenZin(0), bronnenZin(1), bronnenZin(3)]).toEqual(["nog geen bronnen", "1 bron", "3 bronnen"]);
  });
});

describe("zoekvragen in het overzicht", () => {
  const ruw = (k: object) => ({ werkgebied_id: "w", deelvragen: [{ id: "d", kandidaten: [{ id: "k", ...k }] }] });
  it("leest ze van de api, en van het bewijs in een oude versie", () => {
    expect(parseBronselectie(ruw({ zoekvragen: ["a", "x", "c"] }))?.deelvragen[0].kandidaten[0].zoekvragen).toEqual(["a", "c"]);
    expect(parseBronselectie(ruw({ bewijs: [{ detail: { zoekvraag: "b" } }] }))?.deelvragen[0].kandidaten[0].zoekvragen).toEqual(["b"]);
  });
});

describe("per lid opnemen (WA TRM H1, 8 nov 2026)", () => {
  it("de leden van een artikel zijn wat het direct bevat, in de volgorde van de api", () => {
    const A = "urn:bwb:BWBR0004770:artikel:9";
    const s = {
      knopen: [{ id: A, soort: "artikel", label: "Artikel 9" }, { id: `${A}:lid:1`, soort: "lid", label: "Lid 1" },
        { id: `${A}:lid:2`, soort: "lid", label: "Lid 2" }, { id: `${A}:lid:2:onderdeel:a`, soort: "onderdeel", label: "a" },
        { id: "urn:bwb:BWBR0004770:artikel:10:lid:1", soort: "lid", label: "Lid 1" }],
      relaties: [{ bron: A, doel: `${A}:lid:1`, soort: "bevat" }, { bron: A, doel: `${A}:lid:2`, soort: "bevat" },
        { bron: `${A}:lid:2`, doel: `${A}:lid:2:onderdeel:a`, soort: "bevat" }, { bron: A, doel: `${A}:lid:1`, soort: "verwijst_naar" }],
    };
    expect(ledenVan(s, A)).toEqual([{ bron_iri: `${A}:lid:1`, label: "Lid 1" }, { bron_iri: `${A}:lid:2`, label: "Lid 2" }]);
    expect(ledenVan(s, `${A}:lid:1`)).toEqual([]);
  });
});

describe("opnieuwZin", () => {
  it("noemt de reden van opnieuw bekijken", async () => {
    const { opnieuwZin } = await import("./bronselectie");
    expect(opnieuwZin({ opnieuw_bekijken: false, opnieuw_reden: null })).toBeNull();
    expect(opnieuwZin({ opnieuw_bekijken: true, opnieuw_reden: "voorstel" })).toContain("nieuw voorstel");
    expect(opnieuwZin({ opnieuw_bekijken: true, opnieuw_reden: "tekst" })).toContain("analysevraag");
    expect(opnieuwZin({ opnieuw_bekijken: true, opnieuw_reden: null })).toContain("Er veranderde iets");
  });
});

describe("deelvraagInhoud: bronnen en voorstellen per deelvraag, met het filter", () => {
  const d = {
    bronnen: [{ id: "b1", label: "art. 9" }, { id: "b2", label: "art. 10" }],
    kandidaten: [{ id: "k1", stand: "voorgesteld" as const }, { id: "k2", stand: "uitgesloten" as const },
      { id: "k3", stand: "niet_gekozen" as const }],
  };
  const ids = (x: { id: string }[]) => x.map((y) => y.id);
  it("zonder filter: alle bronnen, de open voorstellen en wat niet gekozen is", () => {
    const r = deelvraagInhoud(d, "verbergen")!;
    expect([ids(r.bronnen), ids(r.voorstellen), ids(r.nietGekozen)]).toEqual([["b1", "b2"], ["k1"], ["k3"]]);
  });
  it("met een zoekfilter alleen de passende bronnen, zonder voorstellen; geen treffer is geen deelvraag", () => {
    const f = (term: string) => ({ actief: true, bron: (b: { label: string }) => b.label.includes(term), kandidaat: () => true });
    const r = deelvraagInhoud(d, "verbergen", f("10"))!;
    expect([ids(r.bronnen), ids(r.voorstellen)]).toEqual([["b2"], []]);
    expect(deelvraagInhoud(d, "verbergen", f("99"))).toBeNull();
  });
  it("met Uitgesloten alleen de uitgesloten voorstellen op de zoekterm, zonder bronnen", () => {
    const r = deelvraagInhoud(d, "alleen")!;
    expect([ids(r.bronnen), ids(r.voorstellen), ids(r.nietGekozen)]).toEqual([[], ["k2"], []]);
    expect(deelvraagInhoud(d, "alleen", { actief: true, bron: () => true, kandidaat: () => false })).toBeNull();
  });
});
