import { describe, expect, it } from "vitest";

import type { InventarisElement, InventarisSelectie, WerkgebiedAuditRegel } from "./types";
import {
  datumNl, dossierRegelingen, peildatumZin, toestandMeldingen, groepeerOpOnderwerp, ZONDER_ONDERWERP, isWerkgebiedRoute,
  annotatieHref,
  auditZin,
  filterElementen,
  groepeerPerSelectie,
  isAlOpgenomen,
  isRevisieConflict,
  klasseTelling,
  voortgang,
} from "./werkgebied";

const sel = (id: string, rol: "analyseren" | "context" = "analyseren"): InventarisSelectie => ({
  id, bron_iri: `urn:bwb:BWBR0004770:${id}`, label: `Artikel ${id}`, rol, bereik: "onderliggend",
  aantal: 0, afgewezen: 0, bron_gewijzigd: false, onbereikbaar: null,
});
const el = (id: string, selecties: string[], over: Partial<InventarisElement> = {}): InventarisElement => ({
  id, klasse: "Rechtssubject", tekst: id, lifecycle: "voorgesteld", eigenaar_iri: "urn:x", laag_id: "l",
  ankers: [], rol: "analyseren", selecties, deels_buiten: false, ...over,
});

describe("groepeerPerSelectie", () => {
  it("zet elk element één keer neer, onder de eerste selectie die het dekt", () => {
    const groepen = groepeerPerSelectie([sel("a"), sel("b")], [el("e1", ["b", "a"]), el("e2", ["b"])]);
    expect(groepen.map((g) => [g.selectie.id, g.elementen.map((e) => e.id)]))
      .toEqual([["a", ["e1"]], ["b", ["e2"]]]);
  });

  it("laat een element zonder bekende selectie weg in plaats van te crashen", () => {
    expect(groepeerPerSelectie([sel("a")], [el("e1", ["weg"])])[0].elementen).toEqual([]);
  });
});

describe("filter, telling en voortgang", () => {
  const els = [
    el("ontvanger", ["a"]),
    el("aanslag", ["a"], { klasse: "Rechtsobject", lifecycle: "human_approved" }),
    el("definitie", ["c"], { klasse: "Brondefinitie", rol: "context", toelichting: "begrip ontvanger" }),
    el("zonder", ["a"], { klasse: "", lifecycle: "reused" }),
  ];

  it("filtert op rol, klasse en zoekterm (ook in de toelichting)", () => {
    expect(filterElementen(els, { rol: "context", klasse: "alle", term: "" }).map((e) => e.id)).toEqual(["definitie"]);
    expect(filterElementen(els, { rol: "alle", klasse: "Rechtsobject", term: "" }).map((e) => e.id)).toEqual(["aanslag"]);
    expect(filterElementen(els, { rol: "alle", klasse: "alle", term: "ONTVANGER" }).map((e) => e.id))
      .toEqual(["ontvanger", "definitie"]);
    expect(filterElementen(els, { rol: "alle", klasse: "Nog geen klasse", term: "" }).map((e) => e.id)).toEqual(["zonder"]);
  });

  it("telt per klasse in de JAS-volgorde, met de terugval achteraan", () => {
    expect(klasseTelling(els).map((t) => t.klasse))
      .toEqual(["Rechtssubject", "Rechtsobject", "Brondefinitie", "Nog geen klasse"]);
  });

  it("rekent alleen de werkvoorraad, en hergebruik is geen oordeel", () => {
    expect(voortgang(els)).toEqual({ totaal: 3, beoordeeld: 1 });
  });
});

describe("foutherkenning", () => {
  it("herkent het revisieconflict en de dubbele bron aan status én fout", () => {
    expect(isRevisieConflict({ status: 412, detail: "x", data: { fout: "revisie_conflict", revisie: 4 } })).toBe(true);
    expect(isRevisieConflict({ status: 412, detail: "x" })).toBe(false);
    expect(isAlOpgenomen({ status: 409, detail: "x", data: { fout: "al_opgenomen" } })).toBe(true);
    expect(isAlOpgenomen(new Error("409"))).toBe(false);
  });
});

describe("auditZin", () => {
  const regel = (actie: string, detail: Record<string, unknown>): WerkgebiedAuditRegel =>
    ({ id: 1, actor: "jurist", actie, detail, tijdstip: "2026-10-15T10:00:00+00:00" });
  const labels = new Map([["urn:bwb:a", "Invorderingswet 1990 – artikel 9"]]);

  it("noemt de bron bij naam als die bekend is, anders de IRI", () => {
    expect(auditZin(regel("bron-toegevoegd", { bron_iri: "urn:bwb:a", rol: "context" }), labels))
      .toBe("Invorderingswet 1990 – artikel 9 opgenomen als contextbron");
    expect(auditZin(regel("bron-verwijderd", { bron_iri: "urn:bwb:weg" }), labels))
      .toBe("urn:bwb:weg uit het werkgebied gehaald");
  });

  it("somt gewijzigde velden op, en een onbekende actie blijft leesbaar", () => {
    expect(auditZin(regel("gewijzigd", { velden: ["naam", "status"] }), labels)).toBe("Gewijzigd: naam, status");
    expect(auditZin(regel("iets-nieuws", {}), labels)).toBe("iets-nieuws");
  });
});

it("annotatieHref codeert de IRI als query-parameter", () => {
  expect(annotatieHref("urn:bwb:BWBR0004770:a#1")).toBe("/annotaties/node?bron_iri=urn%3Abwb%3ABWBR0004770%3Aa%231");
});


describe("scopeInModel", async () => {
  const { bouwModel } = await import("./graaf/model");
  const { scopeInModel } = await import("./werkgebied");
  const k = (id: string, soort: string, over: Record<string, unknown> = {}) => ({
    id, soort, label: id, tekst: "", klasse: "", lifecycle: "", element_id: "", bwb_id: "BWBR1", artikel: "", lid: "",
    rand: false, ...over,
  });
  const r = (bron: string, soort: string, doel: string) => ({ bron, soort, doel, groep: "structuur", anker_tekst: "" });
  const g = bouwModel([{
    knopen: [
      k("reg", "regeling", { label: "Invorderingswet 1990" }), k("h1", "deel"), k("a9", "artikel"), k("a9l1", "lid"),
      k("a9l2", "lid"), k("a10", "artikel", { rand: true }), k("a11", "artikel", { rand: true }),
      k("awr3", "artikel", { rand: true, bwb_id: "BWBR2" }), k("x", "extern", { rand: true, bwb_id: "" }),
    ] as never,
    relaties: [
      r("reg", "bevat", "h1"), r("h1", "bevat", "a9"), r("a9", "bevat", "a9l1"), r("a9", "bevat", "a9l2"),
      r("a9l1", "verwijst_naar", "a10"), r("a9l2", "verwijst_naar", "a10"), r("a9l2", "verwijst_naar", "awr3"),
      r("a9l1", "verwijst_naar", "a9l2"), r("a9l1", "verwijst_naar", "h1"), r("a9l2", "verwijst_naar", "x"),
      r("a11", "verwijst_naar", "a10"),
    ] as never,
  }]);

  it("dekt bij `onderliggend` alles eronder, bij `node` alleen de knoop", () => {
    expect([...scopeInModel(g, [{ bron_iri: "a9", bereik: "onderliggend" }])].sort()).toEqual(["a9", "a9l1", "a9l2"]);
    expect([...scopeInModel(g, [{ bron_iri: "a9", bereik: "node" }])]).toEqual(["a9"]);
  });
});

describe("isWerkgebiedRoute", async () => {
  const { isWerkgebiedRoute } = await import("./werkgebied");
  it.each([
    [["w"]], [["w", "bronnen"]], [["w", "bronnen", "s"]], [["w", "elementen"]], [["w", "audit"]], [["w", "toestanden"]],
    [["w", "begrippen"]], [["w", "begrippen", "export"]], [["w", "begrippen", "b"]],
    [["w", "begrippen", "b", "koppelingen"]], [["w", "begrippen", "b", "accorderen"]],
    [["w", "begrippen", "b", "heropenen"]], [["w", "begrippen", "b", "valideren"]], [["w", "begrippen", "b", "revisies"]],
    [["w", "begrippen", "b", "koppelingen", "k"]],
    [["w", "begrippen", "b", "koppelingen", "beoordelen"]], [["w", "begrippen", "b", "koppelingen", "bevestigen"]],
    [["w", "begrippen-runs", "laatste"]], [["w", "begrippen-runs", "r"]], [["w", "begrippen-runs", "r", "vragen", "P1"]],
    [["w", "groepen"]], [["w", "groepen", "akkoord"]], [["w", "groepen", "telling"]], [["w", "groepen", "G1", "koppelen"]],
    [["w", "groepen", "G1", "afwijzen"]], [["w", "groepen", "G1", "parkeren"]], [["w", "groepen", "G1", "heropenen"]],
    [["w", "bronnen-runs", "laatste"]], [["w", "bronnen-runs", "r"]], [["w", "kandidaten"]],
    [["w", "annotatie-werkvoorraad"]],
    // Lex naast de kaart (fase E): voorstellen lezen en besluiten.
    [["w", "begrippen", "b", "voorstellen"]], [["w", "begrippen", "b", "voorstellen", "v", "overnemen"]],
    [["w", "begrippen", "b", "voorstellen", "v", "afwijzen"]],
    // Onderhoud (fase F1): herbeoordelen, herkoppelen, bevestigen en de dekking.
    [["w", "herbeoordelingen"]], [["w", "begrippen", "b", "koppelingen", "k", "herkoppelen"]],
    [["w", "begrippen", "b", "koppelingen", "k", "bevestigen"]], [["w", "dekking"]],
    [["w", "dekking", "buiten-behandeling"]], [["w", "dekking", "buiten-behandeling", "e"]],
    // Relaties en opvolging (fase F2).
    [["w", "relaties"]], [["w", "relaties", "r"]], [["w", "relaties", "r", "bevestigen"]], [["w", "relaties", "r", "afwijzen"]],
    [["w", "relaties", "voorstellen", "R1", "afwijzen"]], [["w", "begrippen", "b", "nieuwe-betekenis"]],
    [["w", "begrippen", "b", "combineren"]],
    // Deelvragen (optioneel).
    [["w", "deelvragen", "d"]], [["w", "deelvragen", "dekking"]], [["w", "deelvragen", "samen"]],
    // De bronselectie per deelvraag (spoor J).
    [["w", "bronselectie"]], [["w", "bronselectie", "d", "kandidaten", "K1"]],
    [["w1", "export"]],
    // Afleidingsregels (ADR-021 bijlage A).
    [["w", "regels"]], [["w", "regels", "hierarchie"]], [["w", "regels", "r4"]], [["w", "regels", "r4", "accorderen"]],
    [["w", "regels", "r4", "heropenen"]], [["w", "regels", "r4", "afwijzen"]], [["w", "regels", "r4", "revisies"]],
    [["w", "regels", "r4", "passages"]], [["w", "regels", "r4", "passages", "beoordelen"]], [["w", "regels", "r4", "passages", "k1"]],
    [["w", "regels", "r4", "poort"]], [["w", "regels", "r4", "nieuwe-versie"]], [["w", "regels", "r4", "voorbeelden"]], [["w", "regels", "r4", "voorbeelden", "2", "oordeel"]],
    [["w", "regels", "r4", "kaart-voorstellen"]], [["w", "regels", "r4", "kaart-voorstellen", "v1", "overnemen"]],
    [["w", "regels", "r4", "kaart-voorstellen", "v1", "afwijzen"]],
    // De voorstelkaartjes van Lex (ADR-021 §7).
    [["w", "regels", "voorstellen"]], [["w", "regels", "voorstellen", "v1", "overnemen"]],
    [["w", "regels", "voorstellen", "v1", "afwijzen"]], [["w", "regels", "voorstellen", "v1", "uitvoerbegrip"]],
    [["w", "parameterwaarden"]], [["w", "parameterwaarden", "p1"]],
    // Open punten (lessenbundel 4, R3).
    [["w", "open-punten"]], [["w", "open-punten", "o1"]], [["w", "open-punten", "o1", "besluit"]],
    [["w", "open-punten", "o1", "revisies"]], [["w", "open-punten", "o1", "omhangen"]], [["w", "open-punten", "o1", "onderbouwing"]], [["w", "open-punten", "export"]], [["w", "validatiegevallen"]], [["w", "herleiding"]], [["w", "toets"]],
    // Juridische scenario's (G10b).
    [["w", "scenarios"]], [["w", "scenarios", "volgorde"]], [["w", "scenarios", "s1"]], [["w", "scenarios", "s1", "accorderen"]],
    [["w", "scenarios", "s1", "heropenen"]], [["w", "scenarios", "s1", "revisies"]],
  ])("laat %j door", (pad) => expect(isWerkgebiedRoute(pad)).toBe(true));
  it.each([
    [[]], [["w", "onbekend"]], [["w", "regels", "r4", "iets"]], [["w", "regels", "r4", "dragers"]], [["w", "regels", "r4", "passages", "k1", "x"]],
    [["w", "regels", "r4", "voorbeelden", "1", "iets"]],
    [["w", "regels", "r4", "kaart-runs"]], [["w", "regels", "r4", "kaart-voorstellen", "v1"]],
    [["w", "regels", "r4", "kaart-voorstellen", "v1", "accorderen"]],
    [["w", "regels", "voorstellen", "v1"]], [["w", "regels", "voorstellen", "v1", "accorderen"]],
    [["w", "regels", "voorstellen", "v1", "dragers", "d1"]],
    [["w", "parameterwaarden", "p1", "x"]], [["w", "open-punten", "o1", "iets"]], [["w", "validatiegevallen", "x"]], [["w", "herleiding", "x"]], [["w", "toets", "x"]], [["w", "scenarios", "s1", "iets"]],
    [["w", "scenarios", "s1", "revisies", "x"]], [["w", "elementen", "x"]], [["w", "bronnen", "s", "x"]],
    [["w", "begrippen", "export", "x"]], [["w", "begrippen", "b", "iets"]],
    [["w", "begrippen", "b", "accorderen", "x"]], [["w", "begrippen", "b", "koppelingen", "k", "x"]],
    // Alleen graph-qa maakt de run en schrijft de uitkomst (de begrippen-agent).
    [["w", "begrippen-runs"]], [["w", "begrippen-runs", "r", "uitkomst"]], [["w", "begrippen-runs", "r", "loopt"]],
    [["w", "begrippen-runs", "r", "mislukt"]], [["w", "begrippen-runs", "r", "vragen"]],
    [["w", "groepen", "G1"]], [["w", "groepen", "G1", "verwijderen"]], [["w", "groepen", "akkoord", "x"]],
    // Niets in de werkplek gebruikt ze (meer): de verdieping, de regelingen en bepalingen van het oude zoekvenster,
    // de stand van een deelvraag en zelf een bepaling toevoegen (dat gaat via Lex), en `groepen/overnemen`.
    [["w", "verdieping"]], [["w", "regelingen"]], [["w", "bepalingen"]], [["w", "groepen", "overnemen"]],
    [["w", "bronselectie", "d1", "status"]], [["w", "bronselectie", "d1", "bronnen"]],
    // Ook bij de bronnen: de run is van graph-qa (de deelvragen-agent).
    [["w", "bronnen-runs"]], [["w", "bronnen-runs", "r", "uitkomst"]], [["w", "bronnen-runs", "r", "loopt"]],
    [["w", "bronnen-runs", "r", "mislukt"]], [["w", "kandidaten", "K1"]], [["w", "kandidaten", "K1", "wissen"]],
    // Spoor J: de bronverkenner beslist niets meer.
    [["w", "kandidaten", "K1", "opnemen"]], [["w", "kandidaten", "K1", "later"]], [["w", "kandidaten", "K1", "uitsluiten"]],
    [["w", "annotatie-werkvoorraad", "x"]],
    // De verdieping (fase C): de batches en de uitkomst zijn van graph-qa.
    [["w", "verdieping", "x"]], [["w", "begrippen-runs", "r", "batches", "B1"]], [["w", "begrippen-runs", "r", "verdieping"]],
    // Een kaartrun, de run zelf (met invoer) en zijn uitkomst zijn van graph-qa (de begrippen-agent).
    [["w", "begrippen", "b", "kaart-runs"]], [["w", "begrippen", "b", "kaart-runs", "r"]],
    [["w", "begrippen", "b", "kaart-runs", "r", "uitkomst"]], [["w", "begrippen", "b", "kaart-runs", "r", "loopt"]],
    [["w", "begrippen", "b", "voorstellen", "v"]], [["w", "begrippen", "b", "voorstellen", "v", "wissen"]],
    [["w", "begrippen", "b", "voorstellen", "v", "overnemen", "x"]], [["w", "begrippen", "b", "koppelingen", "k", "x", "y"]],
    [["w", "herbeoordelingen", "x"]], [["w", "dekking", "x"]], [["w", "dekking", "buiten-behandeling", "e", "x"]],
    [["w", "begrippen", "b", "koppelingen", "k", "wissen"]], [["w", "begrippen", "b", "voorstellen", "v", "herkoppelen"]],
    [["w", "relaties", "r", "wissen"]], [["w", "relaties", "voorstellen", "R1", "akkoord"]], [["w", "relaties", "r", "x", "y"]],
    // Voorstellen van deelvragen zet graph-qa (de deelvragen-agent).
    [["w", "deelvragen", "voorstellen"]], [["w", "deelvragen", "d", "x"]], [["w", "deelvragen", "dekking", "koppelingen"]],
    // Een deelvraag toevoegen of weghalen gaat via `samen`; koppelen en zelf een bepaling toevoegen zijn weg (H3).
    [["w", "deelvragen"]], [["w", "deelvragen", "d", "koppelingen"]], [["w", "bronselectie", "d", "bronnen"]],
    [["w", "regelingen"]],
    [["w", "bronselectie", "d"]], [["w", "bronselectie", "d", "kandidaten"]], [["w", "bronselectie", "d", "wissen"]],
    [["w", "bronselectie", "d", "kandidaten", "K1", "x"]],
    [["w1", "export", "pdf"]],
  ])("weigert %j", (pad) => expect(isWerkgebiedRoute(pad)).toBe(false));
});

it("auditZin noemt een begrip bij naam", async () => {
  const { auditZin } = await import("./werkgebied");
  const r = (actie: string, detail: Record<string, unknown>) => ({ id: 1, actor: "a", actie, detail, tijdstip: "" });
  expect(auditZin(r("begrip-aangemaakt", { naam: "Ontvanger", element_ids: ["x"] }), new Map()))
    .toBe('Begrip "Ontvanger": aangemaakt (1 passage)');
  expect(auditZin(r("begrip-geaccordeerd", { begrip_id: "b1" }), new Map(), new Map([["b1", "Aanslag"]])))
    .toBe('Begrip "Aanslag": geaccordeerd');
  expect(auditZin(r("koppeling-verwijderd", { begrip_id: "weg" }), new Map())).toBe("Een begrip: passage losgemaakt");
});

it("auditZin noemt het besluit over een voorstel van Lex", async () => {
  const { auditZin } = await import("./werkgebied");
  const r = (actie: string, detail: Record<string, unknown>) => ({ id: 1, actor: "a", actie, detail, tijdstip: "" });
  const namen = new Map([["b1", "Aanslag"]]);
  expect(auditZin(r("groep-akkoord", { begrip_id: "b1", geaccordeerd: true }), new Map(), namen))
    .toBe('Akkoord op een voorstel van Lex: begrip "Aanslag" geaccordeerd');
  expect(auditZin(r("groep-akkoord", { begrip_id: "b1", geaccordeerd: false, deels: ["G1"] }), new Map(), namen))
    .toBe('Akkoord op een voorstel van Lex: begrip "Aanslag", nog een concept (een deel van de passages)');
  expect(auditZin(r("groep-afgewezen", { reden: "andere betekenis" }), new Map()))
    .toBe("Voorstel van Lex afgewezen – andere betekenis");
});

it("annotatieHref neemt het element mee", async () => {
  const { annotatieHref } = await import("./werkgebied");
  expect(annotatieHref("urn:x", "e1")).toBe("/annotaties/node?bron_iri=urn%3Ax&element=e1");
});


describe("peildatum (3 nov 2026)", () => {
  it("leest een datum als dd-mm-jjjj en noemt de standaard", () => {
    expect(datumNl("2026-11-03")).toBe("03-11-2026");
    expect(peildatumZin("2026-11-03", true)).toBe("Peildatum 03-11-2026 (standaard: de aanmaakdatum van het werkgebied)");
    expect(peildatumZin("2026-01-01", false)).toBe("Peildatum 01-01-2026");
  });

  it("waarschuwt alleen bij een toestand van na de peildatum, en bij een onvolledig antwoord", () => {
    const t = {
      peildatum: "2026-03-01", peildatum_standaard: false, volledig: true,
      regelingen: [
        { bwb_id: "BWBR0004770", citeertitel: "Invorderingswet 1990", geldig_vanaf: "2026-07-01", geldig_tot: null, na_peildatum: true },
        { bwb_id: "BWBR0024096", citeertitel: "Leidraad Invordering 2008", geldig_vanaf: "2026-01-01", geldig_tot: null, na_peildatum: false },
      ],
    };
    expect(toestandMeldingen(t)).toEqual([
      "Invorderingswet 1990: de tekst in de kennisgraaf geldt vanaf 01-07-2026, na de peildatum. Hij kan afwijken van wat op de peildatum gold.",
    ]);
    expect(toestandMeldingen({ ...t, regelingen: [], volledig: false })).toEqual(["De geldigheid van de regelingen is nu niet op te halen."]);
    expect(toestandMeldingen(null)).toEqual([]);
  });
});

describe("isGeneriekRoute", async () => {
  const { isGeneriekRoute, isWerkgebiedRoute } = await import("./werkgebied");
  it("laat het generieke kader en één begrip door, niet wat van graph-qa is", () => {
    expect(isGeneriekRoute(["export"])).toBe(true);
    expect(isGeneriekRoute(["conformiteit"])).toBe(true);
    expect(isGeneriekRoute(["g1"])).toBe(true);
    expect(isGeneriekRoute(["g1", "accorderen"])).toBe(true);
    expect(isGeneriekRoute(["g1", "valideren"])).toBe(true);
    expect(isGeneriekRoute(["g1", "nieuwe-betekenis"])).toBe(true);
    expect(isGeneriekRoute(["verifieer"])).toBe(false);
    expect(isGeneriekRoute(["g1", "iets"])).toBe(false);
    expect(isGeneriekRoute(["g1", "a", "b"])).toBe(false);
    expect(isGeneriekRoute([])).toBe(false);
    expect(isGeneriekRoute(["g1", "voorstellen"])).toBe(true);
    expect(isGeneriekRoute(["g1", "voorstellen", "v1", "overnemen"])).toBe(true);
    expect(isGeneriekRoute(["g1", "voorstellen", "v1", "afwijzen"])).toBe(true);
    expect(isGeneriekRoute(["g1", "voorstellen", "v1"])).toBe(false);
    expect(isGeneriekRoute(["g1", "voorstellen", "v1", "iets"])).toBe(false);
  });
  it("de werkgebiedroutes voor het gebruik", () => {
    expect(isWerkgebiedRoute(["wg", "begrippen", "gebruik"])).toBe(true);
    expect(isWerkgebiedRoute(["wg", "begrippen", "gebruik", "g1"])).toBe(true);
    expect(isWerkgebiedRoute(["wg", "begrippen", "gebruik", "g1", "bevestigen"])).toBe(true);
    expect(isWerkgebiedRoute(["wg", "begrippen", "gebruik", "g1", "opvolger"])).toBe(true);
    expect(isWerkgebiedRoute(["wg", "begrippen", "gebruik", "g1", "iets"])).toBe(false);
    expect(isWerkgebiedRoute(["wg", "begrippen", "b1", "generiek-maken"])).toBe(true);
    expect(isWerkgebiedRoute(["wg", "begrippen", "b1", "combineren-generiek"])).toBe(true);
  });
});

describe("auditZin – elke actie (karakterisering)", async () => {
  const { auditZin } = await import("./werkgebied");
  const r = (actie: string, detail: Record<string, unknown> = {}) =>
    ({ id: 1, actie, detail, wie: "a", wanneer: "2026-01-01" }) as unknown as Parameters<typeof auditZin>[0];
  const labels = new Map([["urn:a", "Art. 1"]]);
  const namen = new Map([["b1", "Aanslag"]]);
  const gevallen: [string, Record<string, unknown>][] = [
    ["aangemaakt", {}], ["gewijzigd", {}], ["gewijzigd", { velden: ["naam", "eigen"] }], ["gearchiveerd", {}],
    ["bron-toegevoegd", { bron_iri: "urn:a", rol: "analyseren" }], ["bron-toegevoegd", { bron_iri: "urn:b" }],
    ["bron-gewijzigd", {}], ["bron-gewijzigd", { velden: ["rol", "reden"] }], ["bron-verwijderd", {}],
    ["bronnen-run-gestart", {}], ["bronnen-voorgesteld", {}], ["bronnen-voorgesteld", { kandidaten: 4, nieuw: 2 }],
    ["kandidaat-opgenomen", { bron_iri: "urn:a", rol: "context" }], ["kandidaat-opgenomen", { bron_iri: "urn:a", rol: "raar" }],
    ["kandidaat-later", { bron_iri: "urn:a" }], ["kandidaat-uitgesloten", { bron_iri: "urn:a" }],
    ["kandidaat-uitgesloten", { bron_iri: "urn:a", reden: "te ver" }], ["kandidaat-voorgesteld", { bron_iri: "urn:a" }],
    ["groep-akkoord", {}], ["groep-akkoord", { begrip_id: "b1", geaccordeerd: true, deels: ["x"] }],
    ["groep-overgenomen", { begrip_id: "b1" }], ["groep-overgenomen", { begrip_id: "weg", deels: [] }],
    ["groep-gekoppeld", { begrip_id: "b1", deels: ["x"] }], ["groep-afgewezen", {}], ["groep-afgewezen", { reden: "" }],
    ["groep-geparkeerd", { reden: "later" }], ["groep-geparkeerd", {}], ["groep-open", {}],
    ["vraag-beantwoord", { antwoord: "samen" }], ["vraag-beantwoord", {}],
    ["element-buiten-behandeling", {}], ["element-buiten-behandeling", { element_ids: ["a"], reden: "dubbel" }],
    ["element-buiten-behandeling", { element_ids: ["a", "b"] }], ["element-in-behandeling", {}],
    ["relatie-vastgelegd", { type: "kwalificatie", herkomst: "lex" }], ["relatie-vastgelegd", { type: "eigen" }],
    ["relatie-afgewezen", {}], ["relatie-afgewezen", { reden: "niet" }], ["relatie-verwijderd", {}], ["relatie-bevestigd", {}],
    ["deelvraag-toegevoegd", {}], ["deelvraag-toegevoegd", { vraag: "Wie?" }], ["deelvraag-gewijzigd", {}],
    ["deelvraag-overgenomen", {}], ["deelvraag-afgewezen", {}], ["deelvraag-verwijderd", {}],
    ["deelvraag-gekoppeld", {}], ["deelvraag-gekoppeld", { bronnen: 1, begrippen: 3 }],
    ["deelvragen-voorgesteld", {}], ["deelvragen-voorgesteld", { nieuw: ["a"] }],
    ["begrip-aangemaakt", { naam: "X" }], ["begrip-geaccordeerd", { begrip_id: "b1", reden: "klopt" }],
    ["begrip-geaccordeerd", { reden: "" }], ["koppeling-toegevoegd", { begrip_id: "b1" }], ["iets-anders", {}],
  ];
  it.each(gevallen)("%s %j", (actie, detail) => {
    expect(auditZin(r(actie, detail), labels, namen)).toMatchSnapshot();
  });
  it("zonder detail", () => {
    expect(auditZin({ ...r("bron-verwijderd"), detail: undefined } as never, labels)).toBe("een bron uit het werkgebied gehaald");
  });
});

describe("deelvragen per onderwerp (G17)", () => {
  it("zonder onderwerpen één groep zonder kop, met de nummers op volgorde", () => {
    expect(groepeerOpOnderwerp([{ id: "a" }, { id: "b", onderwerp: " " }])).toEqual([
      { onderwerp: null, deelvragen: [{ d: { id: "a" }, nr: 1 }, { d: { id: "b", onderwerp: " " }, nr: 2 }] },
    ]);
  });

  it("met onderwerpen per groep in de volgorde van hun eerste deelvraag, zonder onderwerp als laatste; elk houdt haar nummer", () => {
    const g = groepeerOpOnderwerp([
      { id: "a", onderwerp: "Uitstel" }, { id: "b" }, { id: "c", onderwerp: "Termijn" }, { id: "d", onderwerp: "Uitstel" },
    ]);
    expect(g.map((x) => [x.onderwerp, x.deelvragen.map((y) => `${y.d.id}${y.nr}`)])).toEqual([
      ["Uitstel", ["a1", "d4"]], ["Termijn", ["c3"]], [ZONDER_ONDERWERP, ["b2"]],
    ]);
  });
});

describe("de routes van stap en controle (G10d)", () => {
  it("laat de controle en de deelvragen van één stap door, en niets ernaast", () => {
    expect(isWerkgebiedRoute(["w", "scenarios", "controle"])).toBe(true);
    expect(isWerkgebiedRoute(["w", "scenarios", "s1", "stappen", "st-1", "deelvragen"])).toBe(true);
    expect(isWerkgebiedRoute(["w", "scenarios", "s1", "stappen", "st-1"])).toBe(false);
    expect(isWerkgebiedRoute(["w", "scenarios", "s1", "stappen", "st-1", "bronnen"])).toBe(false);
    expect(isWerkgebiedRoute(["w", "deelvragen", "onderwerpen"])).toBe(true);
  });
});

describe("de routes van aanvullen en naspelen (G10e)", () => {
  it("laat de signalen, hun besluiten en het naspelen door, en niets ernaast", () => {
    for (const pad of [
      ["w", "scenarios", "s1", "signalen"], ["w", "scenarios", "s1", "signalen", "besluiten"],
      ["w", "scenarios", "s1", "naspelen"], ["w", "scenarios", "s1", "naspelingen"],
      ["w", "scenarios", "s1", "naspelingen", "n1"], ["w", "scenarios", "s1", "naspelingen", "n1", "oordelen"],
    ]) expect(isWerkgebiedRoute(pad)).toBe(true);
    for (const pad of [
      ["w", "scenarios", "s1", "signalen", "iets"], ["w", "scenarios", "s1", "naspelen", "x"],
      ["w", "scenarios", "s1", "naspelingen", "n1", "iets"], ["w", "scenarios", "s1", "naspelingen", "", "oordelen"],
      ["w", "scenarios", "", "naspelingen"], ["w", "scenarios", "s1", "naspelingen", "n1", "stappen", "st", "oordeel"],
    ]) expect(isWerkgebiedRoute(pad)).toBe(false);
  });
});

describe("de route van het stapvoorstel (G10e, fase 5b)", () => {
  it("laat het voorstel door, en niets eronder", () => {
    expect(isWerkgebiedRoute(["w", "scenarios", "s1", "voorstel"])).toBe(true);
    expect(isWerkgebiedRoute(["w", "scenarios", "s1", "voorstel", "x"])).toBe(false);
    expect(isWerkgebiedRoute(["w", "scenarios", "", "voorstel"])).toBe(false);
  });
});

describe("dossierRegelingen", () => {
  const bron = (bwb: string, staart: string, regeling: string) =>
    ({ bwb_id: bwb, bron_iri: `urn:bwb:${bwb}:${staart}`, label: `${regeling} – ${staart}` });

  it("leeg zoekbereik: elke regeling uit de bronselectie één keer, met de naam uit het label", () => {
    expect(dossierRegelingen({ regelingen: [], bronnen: [
      bron("BWBR0004770", "artikel:9", "Invorderingswet 1990"),
      bron("BWBR0004770", "artikel:24", "Invorderingswet 1990"),
      bron("BWBR0002320", "artikel:13", "Algemene wet inzake rijksbelastingen"),
    ] })).toEqual([
      { bwb_id: "BWBR0004770", label: "Invorderingswet 1990", herkomst: "bronselectie" },
      { bwb_id: "BWBR0002320", label: "Algemene wet inzake rijksbelastingen", herkomst: "bronselectie" },
    ]);
  });

  it("het zoekbereik eerst; een regeling uit de bronselectie die erin staat niet nog eens", () => {
    expect(dossierRegelingen({
      regelingen: [{ bwb_id: "BWBR0004770", label: "Invorderingswet 1990" }],
      bronnen: [bron("BWBR0004770", "artikel:9", "Invorderingswet 1990"), bron("BWBR0005537", "artikel:4%3A93", "Algemene wet bestuursrecht")],
    }).map((r) => [r.bwb_id, r.herkomst])).toEqual([["BWBR0004770", "zoekbereik"], ["BWBR0005537", "bronselectie"]]);
  });

  it("een bron zonder regelingnaam eerst: de naam komt van een latere bron van dezelfde regeling", () => {
    expect(dossierRegelingen({ bronnen: [
      { bwb_id: "BWBR0004770", bron_iri: "urn:bwb:BWBR0004770:artikel:9", label: "Artikel 9" },
      bron("BWBR0004770", "artikel:24", "Invorderingswet 1990"),
    ] })).toEqual([{ bwb_id: "BWBR0004770", label: "Invorderingswet 1990", herkomst: "bronselectie" }]);
  });

  it("zonder zoekbereik en zonder bronnen: niets", () => {
    expect(dossierRegelingen({})).toEqual([]);
  });
});
