import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  DRAGER_ROL_LABEL, REGEL_SOORT_LABEL, VOORBEELD_OORDEEL_LABEL, bronLink, buren, dragerTekst, inKetenVolgorde,
  isRegelbegripNaam, lexRekent, regelbegripVoorstel, regelsBijBegrip, rekenenNiet, voorbeeldenBij, type Regel, type RegelKeten,
} from "./regels";

/** R4 van Termijnen in de vorm van de api: één rekenregel met twee gevallen (de vorm van `regel_store._regel`). */
function r4(over: Partial<Regel> = {}): Regel {
  return {
    id: "r4", werkgebied_id: "w", status: "concept", revisie: 3, herkomst: "import", opvolger_van: null,
    inhoud: {
      soort: "rekenregel", regelbegrip_id: "rb4", uitvoer_begrip_id: "tb", onderwerp_begrip_id: "",
      invoer: [{ begrip_id: "bedrag", rol: "invoer" }, { begrip_id: "aantal", rol: "parameter" }],
      gevallen: [
        { label: "1", voorwaarden: null, uitkomst: [{ soort: "begrip", begrip_id: "bedrag" }], voorrang: 0 },
        { label: "2", voorwaarden: null, uitkomst: [{ soort: "tekst", tekst: "nihil" }], voorrang: 1 },
      ],
      voorbeelden: [
        { geval: "1", invoer: "€ 1.200 in 12 termijnen", uitkomst: "€ 100", oordeel: "juist", toelichting: "" },
        { geval: "2", invoer: "geen aanslag", uitkomst: "nihil", oordeel: "open", toelichting: "" },
      ],
      toelichting: "Uit art. 9 lid 1.", brontype: "wet", lidwoord: "het",
    },
    naam: "bepalen termijnbedrag", uitvoer: "termijnbedrag",
    regeltekst: {
      tekst: "Het termijnbedrag moet bepaald worden volgens het geval dat geldt:",
      markdown: "_Het termijnbedrag_ moet bepaald worden volgens het geval dat geldt:\n- **Geval 2 (gaat voor)**: nihil.\n- **Geval 1**: _bedrag_.",
      gevallen: [{ label: "2", tekst: "nihil." }, { label: "1", tekst: "bedrag." }],
    },
    begrippen: { bedrag: { id: "bedrag", naam: "bedrag van de aanslag", status: "geaccordeerd" },
      aantal: { id: "aantal", naam: "aantal termijnen", status: "concept" } },
    dragers: [
      { id: "d1", element_id: "el-9-1", rol: "grondslag", geval: "", bewijs: null, beoordeling: "akkoord", beoordeeld_door: "jurist", actualiteit: "actueel" },
      { id: "d2", element_id: "el-9-2", rol: "voorwaarde", geval: "2", bewijs: null, beoordeling: "afgewezen", beoordeeld_door: "jurist" },
    ],
    accorderen: { mag: false, redenen: ["Nog geen beoordeeld voorbeeld bij geval 2."] }, signalen: [],
    aangemaakt_door: "import", aangemaakt: null, gewijzigd: null,
    geaccordeerd_door: null, geaccordeerd_op: null, geaccordeerd_revisie: null,
    ...over,
  };
}

describe("de vorm volgt de api (regel_contracts.py)", () => {
  const bron = readFileSync(path.resolve(__dirname, "../../api/app/regel_contracts.py"), "utf8");
  const waarden = (klasse: string) => {
    const blok = bron.split(`class ${klasse}(str, Enum):`)[1].split(/\n\n/)[0];
    return [...blok.matchAll(/^\s+\w+ = "([a-z_]+)"/gm)].map((m) => m[1]).sort();
  };
  it.each([
    ["RegelSoort", REGEL_SOORT_LABEL], ["DragerRol", DRAGER_ROL_LABEL], ["VoorbeeldOordeel", VOORBEELD_OORDEEL_LABEL],
  ] as const)("%s", (klasse, labels) => expect(Object.keys(labels).sort()).toEqual(waarden(klasse)));
});

describe("de keten", () => {
  const keten: RegelKeten = {
    regels: [], volgorde: ["r2", "r4"], basisgegevens: [{ begrip_id: "bedrag", naam: "bedrag van de aanslag" }],
    pijlen: [{ van: "r2", naar: "r4", begrip_id: "aantal" }], signalen: [{ soort: "kring", regel_ids: ["r4"], melding: "Een kring." }],
  };
  it("zet de regels van onder naar boven, en wat de keten niet kent achteraan", () => {
    expect(inKetenVolgorde([{ id: "x" }, { id: "r4" }, { id: "r2" }], keten).map((r) => r.id)).toEqual(["r2", "r4", "x"]);
    expect(inKetenVolgorde([{ id: "b" }, { id: "a" }], null).map((r) => r.id)).toEqual(["b", "a"]);
  });
  it("kent de buren van een regel", () => {
    expect(buren(keten, "r4")).toEqual({ volgtOp: ["r2"], leidtTot: [] });
    expect(buren(keten, "r2")).toEqual({ volgtOp: [], leidtTot: ["r4"] });
  });

});

describe("hulpjes van de kaart", () => {
  it("de voorbeelden per geval; bij één geval alle", () => {
    expect(voorbeeldenBij(r4(), "2").map((v) => v.uitkomst)).toEqual(["nihil"]);
    const enkel = r4();
    enkel.inhoud = { ...enkel.inhoud, gevallen: [enkel.inhoud.gevallen[0]] };
    expect(voorbeeldenBij(enkel, "").length).toBe(2);
  });
  it("de begripskaart: afgeleid door en gebruikt in, zonder afgewezen regels (U4)", () => {
    const afgewezen = r4({ id: "r9", status: "afgewezen" });
    const r6 = r4({ id: "r6", inhoud: { ...r4().inhoud, uitvoer_begrip_id: "ander", invoer: [{ begrip_id: "tb", rol: "invoer" }] } });
    expect(regelsBijBegrip([r4(), r6, afgewezen], "tb")).toEqual({ afgeleidDoor: [r4()], gebruiktIn: [r6] });
    expect(regelsBijBegrip([r4()], "bedrag").gebruiktIn.map((r) => r.id)).toEqual(["r4"]);
  });
});


describe("de weg van een drager naar de wettekst", () => {
  const bron = { bron_iri: "urn:bwb:BWBR0004770:artikel:9:lid:1", jci: "", url: "", bron_url: "", vindplaats: "",
    label: "Lid 1", bwb_id: "BWBR0004770", soort: "geen" as const };
  it("linkt de jci met de toestand, anders het anker, en verzint niets", () => {
    expect(bronLink({ ...bron, soort: "jci", jci: "jci1.3:c:BWBR0004770&artikel=9&lid=1&g=2026-10-01" }))
      .toBe("https://wetten.overheid.nl/jci1.3:c:BWBR0004770&artikel=9&lid=1&z=2026-10-01&g=2026-10-01");
    expect(bronLink({ ...bron, soort: "anker", bron_url: "https://wetten.overheid.nl/BWBR0024096/2026-07-01#d9_d9.1" }))
      .toBe("https://wetten.overheid.nl/BWBR0024096/2026-07-01#d9_d9.1");
    expect(bronLink({ ...bron, bron_url: "https://elders.example/x" })).toBe("");
    expect(bronLink(bron)).toBe("");
    expect(bronLink(undefined)).toBe("");
  });
  it("haalt tekst en vindplaats uit het bewijs, met de bron als terugval", () => {
    const d = { id: "d", element_id: "e", rol: "grondslag" as const, geval: "", beoordeling: "open" as const,
      beoordeeld_door: null, bewijs: { tekst: "invorderbaar zes weken" }, bron };
    expect(dragerTekst(d)).toEqual({ tekst: "invorderbaar zes weken", vindplaats: "Lid 1" });
  });
});

describe("een regelantwoord (laatste meting na #1797)", () => {
  it("leest het blok regels en kent het als afgeleide duiding", async () => {
    const { parseAntwoord, alleenNietGetoetst } = await import("./antwoord");
    const regel = { id: "r1", werkgebied_id: "w1", werkgebied: "Termijnen", naam: "bepalen van de vervaldag", uitvoer: "vervaldag",
      status: "concept", soort: "rekenregel", gevallen: [{ label: "lid 1", tekst: "zes weken na …" }], dragers: [],
      open_punten: 1, vervangen_door: null, vervangt: [{ id: "r2", naam: "oud" }], gelezen: true };
    const a = parseAntwoord({ sjabloon: "regels", versie: 1, doelen: [], blokken: [{ soort: "regels", door: "bron", items: [regel] }] });
    expect(a?.blokken[0].soort).toBe("regels");
    expect(alleenNietGetoetst(a)).toBe(true);
    expect(parseAntwoord({ sjabloon: "regels", versie: 1, doelen: [], blokken: [{ soort: "regels", door: "bron", items: [{ id: "r1" }] }] })).toBeUndefined();
  });
  it("linkt een regel als bron alleen naar haar eigen regelkaart", async () => {
    const { bronLinkVan } = await import("./bronnen");
    expect(bronLinkVan({ brontype: "regel", link: "/werkgebieden/w1/regels/r1" })).toBe("/werkgebieden/w1/regels/r1");
    expect(bronLinkVan({ brontype: "regel", link: "https://elders.example/x" })).toBeUndefined();
    expect(bronLinkVan({ brontype: "regel", link: "//elders.example/werkgebieden/w/regels/r" })).toBeUndefined();
  });
});

describe("Lex rekent (G16 stap 2)", () => {
  const berekend = (over: object = {}) => ({ stand: "berekend" as const, geval: "1", uitkomst: "26-04-2026", stappen: ["a"], ...over });
  it("noemt de uitkomst en bij meer gevallen het geval", () => {
    const r = r4({ rekenen: { kan: true, redenen: [], voorbeelden: [{ nr: 1, berekend: berekend(), berekend_wijkt_af: null }] } });
    expect(lexRekent(r, 1)).toEqual({ tekst: "Lex rekent: 26-04-2026 (geval 1)", wijktAf: null, stappen: ["a"] });
    expect(lexRekent(r, 2)).toBeNull();
    expect(rekenenNiet(r)).toBeNull();
  });
  it("zegt waarom niet, en een afwijking is een signaal", () => {
    const r = r4({ rekenen: { kan: true, redenen: [], voorbeelden: [
      { nr: 1, berekend: berekend({ stand: "geen_invoer", uitkomst: null, reden: "Geval 1: geen waarde." }), berekend_wijkt_af: null },
      { nr: 2, berekend: berekend({ geval: null, uitkomst: null }), berekend_wijkt_af: "Lex vindt dat geen geval geldt." },
    ] } });
    expect(lexRekent(r, 1)?.tekst).toBe("Lex rekent niet: Geval 1: geen waarde.");
    expect(lexRekent(r, 2)).toMatchObject({ tekst: "Lex rekent: geen geval geldt", wijktAf: "Lex vindt dat geen geval geldt." });
  });
  it("een regel die niet rekenbaar is, zegt het één keer en niet per voorbeeld", () => {
    const r = r4({ rekenen: { kan: false, redenen: ["Geval 1: tekst rond de begrippen."], voorbeelden: [
      { nr: 1, berekend: berekend({ stand: "niet_te_rekenen", uitkomst: null, reden: "x" }), berekend_wijkt_af: null }] } });
    expect(rekenenNiet(r)).toBe("Lex rekent niet mee: Geval 1: tekst rond de begrippen.");
    expect(lexRekent(r, 1)).toBeNull();
    expect(rekenenNiet(r4())).toBeNull();
  });
});

describe("de naam van een regelbegrip (handleiding 3b)", () => {
  it("is “bepalen <uitvoer>”, niet “bepalen van de …”", () => {
    expect(isRegelbegripNaam("bepalen termijnbedrag")).toBe(true);
    expect(isRegelbegripNaam(" Bepalen aantal termijnen ")).toBe(true);
    expect(isRegelbegripNaam("bepalen ")).toBe(false);
    expect(isRegelbegripNaam("bepalen van de termijnen")).toBe(false);
    expect(isRegelbegripNaam("termijnbedrag")).toBe(false);
  });
  it("stelt bij een korte term “bepalen <term>” voor, bij een zin uit de wet alleen “bepalen ”", () => {
    expect(regelbegripVoorstel("gelijke termijnen")).toBe("bepalen gelijke termijnen");
    expect(regelbegripVoorstel("het termijnbedrag")).toBe("bepalen termijnbedrag");
    expect(regelbegripVoorstel("eerste termijn vervalt aan het eind van de maand")).toBe("bepalen ");
    expect(regelbegripVoorstel("de belastingaanslag is invorderbaar")).toBe("bepalen ");
    expect(regelbegripVoorstel("x".repeat(41))).toBe("bepalen ");
  });
});
