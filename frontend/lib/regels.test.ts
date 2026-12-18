import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  REGEL_SOORT_LABEL, REGEL_WOORDEN, WOORD_SOORTEN, begripBereiken, begripIdsInGeval, bereikWaarden, keuzesNa,
  soortVanReeks, soortVanWaarde, soortVoorUitvoer, type BegripBereiken, type TermKeuze, begripNaam, buren, gevalLabels, gevalOmTeBewaren, inKetenVolgorde,
  isGeaccordeerd, isOpen, leegGeval, regelsBijBegrip, revisieZin, termKeuzes, uitvoerNaam, verwijderPlek,
  voegGroepToe, voegVoorwaardeInGroepToe, voegVoorwaardeToe, wisselNiet, zetTermen, zetVerband,
  type Geval, type Regel, type RegelKeten,
} from "./regels";

const b = (begrip_id: string) => ({ soort: "begrip" as const, begrip_id });
const w = (woord: string) => ({ soort: "woord" as const, woord });
const v = (waarde: string) => ({ soort: "waarde" as const, waarde });

/** R4 van Termijnen in de vorm van contract v2 (ADR-021 bijlage A): een rekenregel met twee gevallen. */
function r4(over: Partial<Regel> = {}): Regel {
  return {
    id: "r4", werkgebied_id: "w", status: "concept", revisie: 3, herkomst: "import", opvolger_van: null, vervangen_door: null,
    naam: "bepalen termijnbedrag",
    inhoud: {
      soort: "rekenregel", regelbegrip_id: "rb4", uitvoer_begrip_id: "tb", onderwerp_begrip_id: "", tijd_begrip_id: "",
      lidwoord: "het",
      gevallen: [
        { label: "lid 1", uitkomst: [b("bedrag"), w("gedeeld_door"), b("aantal")], voorwaarden: null },
        { label: "lid 2", uitkomst: [v("0")], voorwaarden: { verband: "alle", delen: [{ termen: [b("bedrag"), w("kleiner_dan"), v("10")] }] } },
      ],
      voorbeelden: [], uitleg: "", toelichting: "", eigenaar: "", geldig_vanaf: "", geldig_tot: "", interpretatiebronnen: [],
    },
    regeltekst: { tekst: "Het termijnbedrag moet berekend worden als …", markdown: "", gevallen: [] },
    passages: [{ koppeling_id: "k1", element_id: "el-9-1", klasse: "Afleidingsregel", tekst: "…", vindplaats: "art. 9 lid 1",
      bronreferentie: "", beoordeling: "akkoord", actueel: true }],
    relaties: {
      uitvoer: { id: "tb", naam: "termijnbedrag", status: "concept" }, invoer: [{ id: "bedrag", naam: "bedrag van de aanslag", status: "geaccordeerd" }],
      parameters: [{ id: "aantal", naam: "aantal termijnen", status: "concept" }], afgeleid_door: [], invoer_van: [],
    },
    voorspellingen: [], poort: { mag: false, redenen: [{ code: "begrip_niet_geaccordeerd", melding: "aantal termijnen is niet geaccordeerd." }] },
    signalen: [], aangemaakt_door: "import", aangemaakt: null, gewijzigd: null, geaccordeerd_door: null, geaccordeerd_op: null,
    ...over,
  };
}

describe("de vorm volgt de api (regel_contracts.py)", () => {
  const bron = readFileSync(path.resolve(__dirname, "../../api/app/regel_contracts.py"), "utf8");
  it("kent dezelfde soorten", () => {
    const blok = bron.split("class RegelSoort(str, Enum):")[1].split(/\n\n/)[0];
    expect(Object.keys(REGEL_SOORT_LABEL).sort()).toEqual([...blok.matchAll(/^\s+\w+ = "([a-z_]+)"/gm)].map((m) => m[1]).sort());
  });
  it("kent de woorden van ADR-021 bijlage A", () => {
    expect(Object.keys(REGEL_WOORDEN)).toEqual(["plus", "min", "maal", "gedeeld_door", "gelijk_aan", "ongelijk_aan", "groter_dan",
      "kleiner_dan", "ten_minste", "ten_hoogste", "eerder_dan", "later_dan", "na"]);
  });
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

describe("lezen", () => {
  it("de namen komen uit de relaties", () => {
    expect(uitvoerNaam(r4())).toBe("termijnbedrag");
    expect(begripNaam(r4(), "aantal")).toBe("aantal termijnen");
    expect(begripNaam(r4(), "onbekend")).toBe("onbekend");
    expect(uitvoerNaam({ relaties: { uitvoer: null } as Regel["relaties"] })).toBe("");
  });
  it("status, gevallen en historie", () => {
    expect(isOpen(r4())).toBe(true);
    expect(isGeaccordeerd(r4({ status: "geaccordeerd" }))).toBe(true);
    expect(gevalLabels(r4())).toEqual(["lid 1", "lid 2"]);
    expect(revisieZin({ actie: "passage-gekoppeld" })).toBe("Passages gekoppeld");
    expect(revisieZin({ actie: "iets-nieuws" })).toBe("iets-nieuws");
  });
  it("de begrippen in een geval, ook in een groep", () => {
    const g: Geval = { label: "", uitkomst: [b("x")], voorwaarden: { verband: "alle", delen: [
      { termen: [b("y"), w("na"), v("3")] }, { verband: "een_van", voorwaarden: [{ termen: [b("z")] }, { termen: [b("y")] }] }] } };
    expect(begripIdsInGeval(g)).toEqual(["x", "y", "z"]);
  });
  it("de begripskaart: afgeleid door en gebruikt in, zonder afgewezen regels", () => {
    const afgewezen = r4({ id: "r9", status: "afgewezen" });
    const r6 = r4({ id: "r6", inhoud: { ...r4().inhoud, uitvoer_begrip_id: "ander", gevallen: [{ label: "", uitkomst: [b("tb")], voorwaarden: null }] },
      relaties: { ...r4().relaties, invoer: [], parameters: [] } });
    expect(regelsBijBegrip([r4(), r6, afgewezen], "tb")).toEqual({ afgeleidDoor: [r4()], gebruiktIn: [r6] });
    expect(regelsBijBegrip([r4()], "bedrag").gebruiktIn.map((r) => r.id)).toEqual(["r4"]);
  });
});

describe("de terminvoer", () => {
  it("biedt de begrippen (niet vervangen), de woorden en onbekend", () => {
    const keuzes = termKeuzes([
      { id: "a", status: "concept", inhoud: { naam: "aanslag", definitie: "een beschikking" } },
      { id: "x", status: "vervangen", inhoud: { naam: "oud" } },
    ]);
    expect(keuzes[0]).toEqual({ soort: "begrip", begrip_id: "a", naam: "aanslag", hulp: "een beschikking" });
    expect(keuzes.some((k) => k.soort === "begrip" && k.begrip_id === "x")).toBe(false);
    expect(keuzes.filter((k) => k.soort === "woord")).toHaveLength(13);
    expect(keuzes.at(-1)).toEqual({ soort: "waarde", waarde: "onbekend" });
  });
});

describe("het waardebereik in de regel (bijlage A, 18 dec 2026)", () => {
  const bereiken: BegripBereiken = new Map([
    ["bedrag", { waardebereik: { soort: "bedrag", eenheid: "euro" } }],
    ["aantal", { waardebereik: { soort: "aantal" } }],
    ["datum", { waardebereik: { soort: "datum" } }],
    ["partner", { waardebereik: { soort: "waar_onwaar" } }],
    ["maand", { waardebereik: { soort: "opsomming", waarden: ["april", "mei"] } }],
    ["los", { waardebereik: null }],
  ]);
  const alle: TermKeuze[] = [
    ...[...bereiken.keys()].map((id): TermKeuze => ({ soort: "begrip", begrip_id: id, naam: id })),
    ...Object.entries(REGEL_WOORDEN).map(([woord, label]): TermKeuze => ({ soort: "woord", woord, label })),
    { soort: "waarde", waarde: "onbekend" },
  ];
  const namen = (k: TermKeuze[]) => k.map((x) => (x.soort === "begrip" ? x.begrip_id : x.soort === "woord" ? x.woord : `=${x.waarde}`));
  const voorwaarde = { rol: "voorwaarde" as const };

  it("kent de soort van een waarde en van een reeks", () => {
    expect(["waar", "ONWAAR", "2027-01-01", "2027-01-01T09:30", "12", "-0,75", "april"].map(soortVanWaarde))
      .toEqual(["waar_onwaar", "waar_onwaar", "datum", "tijdstip", "getal", "getal", null]);
    expect(soortVanReeks([b("bedrag"), w("min"), b("aantal")], bereiken)).toBe("bedrag");
    expect(soortVanReeks([b("bedrag"), w("kleiner_dan"), v("10")], bereiken)).toBe("waar_onwaar");
    expect(soortVanReeks([b("bedrag"), w("min")], bereiken)).toBeNull();
    expect(soortVanReeks([b("datum"), w("na")], bereiken)).toBeNull();
    expect(soortVanReeks([v("3"), w("onbekend_woord"), b("datum")], bereiken)).toBeNull();
    expect(bereikWaarden({ soort: "waar_onwaar" })).toEqual(["waar", "onwaar"]);
    expect(bereikWaarden({ soort: "opsomming" })).toEqual([]);
    expect(bereikWaarden(null)).toEqual([]);
  });

  it("biedt aan het begin van een voorwaarde de begrippen, na een begrip de woorden van zijn soort", () => {
    expect(namen(keuzesNa([], alle, bereiken, voorwaarde))).toEqual([...bereiken.keys()]);
    expect(namen(keuzesNa([b("datum")], alle, bereiken, voorwaarde)))
      .toEqual(["plus", "min", "gelijk_aan", "ongelijk_aan", "groter_dan", "kleiner_dan", "ten_minste", "ten_hoogste", "eerder_dan", "later_dan", "na"]);
    expect(namen(keuzesNa([b("maand")], alle, bereiken, voorwaarde))).toEqual(["gelijk_aan", "ongelijk_aan"]);
    // Een begrip zonder waardebereik: alle woorden (het ontbreken zegt de poort).
    expect(keuzesNa([b("los")], alle, bereiken, voorwaarde).filter((k) => k.soort === "woord")).toHaveLength(13);
  });

  it("een begrip waar/onwaar is op zichzelf een hele voorwaarde", () => {
    expect(keuzesNa([b("partner")], alle, bereiken, voorwaarde)).toEqual([]);
    expect(namen(keuzesNa([b("partner")], alle, bereiken, { rol: "uitkomst", uitvoer: null }))).toEqual(["gelijk_aan", "ongelijk_aan"]);
  });

  it("na een vergelijking alleen wat bij de linkerterm past, met de waarden van haar bereik", () => {
    expect(namen(keuzesNa([b("bedrag"), w("kleiner_dan")], alle, bereiken, voorwaarde))).toEqual(["bedrag", "aantal", "los", "=onbekend"]);
    expect(namen(keuzesNa([b("maand"), w("gelijk_aan")], alle, bereiken, voorwaarde))).toEqual(["maand", "los", "=april", "=mei", "=onbekend"]);
    expect(namen(keuzesNa([b("partner"), w("gelijk_aan")], alle, bereiken, voorwaarde))).toEqual(["partner", "los", "=waar", "=onwaar", "=onbekend"]);
    expect(namen(keuzesNa([b("datum"), w("eerder_dan")], alle, bereiken, voorwaarde))).toEqual(["datum", "los", "=onbekend"]);
    // Rekenen kijkt naar de soorten van het woord, niet naar de linkerterm; een onbekend woord filtert niets.
    expect(namen(keuzesNa([b("bedrag"), w("maal")], alle, bereiken, voorwaarde))).toEqual(["bedrag", "aantal", "los", "=onbekend"]);
    expect(keuzesNa([b("bedrag"), w("vreemd")], alle, bereiken, voorwaarde)).toHaveLength(alle.length);
  });

  it("een uitkomst volgt het bereik van de uitvoer", () => {
    expect(namen(keuzesNa([], alle, bereiken, { rol: "uitkomst", uitvoer: { soort: "waar_onwaar" } }))).toEqual(["partner", "los", "=waar", "=onwaar"]);
    expect(namen(keuzesNa([], alle, bereiken, { rol: "uitkomst", uitvoer: { soort: "getal" } }))).toEqual(["bedrag", "aantal", "los"]);
    expect(namen(keuzesNa([], alle, bereiken, { rol: "uitkomst", uitvoer: { soort: "tijdstip" } }))).toEqual(["datum", "los"]);
    expect(namen(keuzesNa([], alle, bereiken, { rol: "uitkomst", uitvoer: null }))).toEqual([...bereiken.keys()]);
  });

  it("elk woord van het register heeft soorten", () => {
    expect(Object.keys(WOORD_SOORTEN)).toEqual(Object.keys(REGEL_WOORDEN));
  });

  it("weet per begrip het bereik, uit de regel en uit het werkgebied", () => {
    const regel = r4({ relaties: { ...r4().relaties, uitvoer: { id: "tb", naam: "termijnbedrag", status: "concept", klasse: "Variabele en variabelewaarde", waardebereik: { soort: "bedrag" } } } });
    const m = begripBereiken(regel, [
      { id: "tb", klasse: null, inhoud: {} },
      { id: "p", klasse: { klasse: "Rechtssubject", gekozen: "" }, inhoud: { waardebereik: null } },
      { id: "q", klasse: { klasse: "Variabele en variabelewaarde", gekozen: "Parameter en parameterwaarde" }, inhoud: { waardebereik: { soort: "getal" } } },
    ]);
    expect(m.get("tb")).toEqual({ klasse: "Variabele en variabelewaarde", waardebereik: { soort: "bedrag" } });
    expect(m.get("p")).toEqual({ klasse: "Rechtssubject", waardebereik: null });
    expect(m.get("q")?.klasse).toBe("Parameter en parameterwaarde");
    expect(m.get("bedrag")).toEqual({ klasse: undefined, waardebereik: null });
    expect(begripBereiken(null, []).size).toBe(0);
  });

  it("stelt de soort van de regel voor uit de uitvoer", () => {
    expect(soortVoorUitvoer({ waardebereik: { soort: "waar_onwaar" } })).toBe("beslisregel");
    expect(soortVoorUitvoer({ waardebereik: { soort: "opsomming" } })).toBe("beslisregel");
    for (const soort of ["getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur"] as const) {
      expect(soortVoorUitvoer({ waardebereik: { soort } })).toBe("rekenregel");
    }
    expect(soortVoorUitvoer({ klasse: "Rechtssubject" })).toBe("specialisatie");
    expect(soortVoorUitvoer({ klasse: "Rechtsobject", waardebereik: null })).toBe("specialisatie");
    expect(soortVoorUitvoer({ waardebereik: { soort: "tekst" } })).toBeNull();
    expect(soortVoorUitvoer(undefined)).toBeNull();
  });
});

describe("een geval bewerken (twee lagen)", () => {
  it("voorwaarden en groepen toevoegen, met verband en niet", () => {
    let g = voegVoorwaardeToe(leegGeval("lid 2"));
    expect(g.voorwaarden).toEqual({ verband: "alle", delen: [{ termen: [], niet: false }] });
    g = zetTermen(g, [0], [b("a"), w("kleiner_dan"), v("10")]);
    g = wisselNiet(g, [0]);
    g = voegGroepToe(g);
    g = voegVoorwaardeInGroepToe(g, 1);
    g = zetTermen(g, [1, 1], [b("c")]);
    g = wisselNiet(g, [1, 0]);
    g = zetVerband(g, "een_van");
    g = zetVerband(g, "alle", 1);
    expect(g.voorwaarden).toEqual({ verband: "een_van", delen: [
      { termen: [b("a"), w("kleiner_dan"), v("10")], niet: true },
      { verband: "alle", voorwaarden: [{ termen: [], niet: true }, { termen: [b("c")], niet: false }] },
    ] });
  });
  it("een plek die niet past verandert niets", () => {
    const g = voegGroepToe(voegVoorwaardeToe(leegGeval()));
    expect(zetTermen(g, [1], [b("x")])).toEqual(g);
    expect(zetTermen(g, [0, 0], [b("x")])).toEqual(g);
    expect(voegVoorwaardeInGroepToe(g, 0)).toEqual(g);
    expect(zetVerband(g, "alle", 0)).toEqual(g);
    expect(zetVerband(leegGeval(), "een_van")).toEqual(leegGeval());
  });
  it("weghalen: een lege groep gaat mee, zonder delen geen voorwaarden", () => {
    let g = voegGroepToe(voegVoorwaardeToe(leegGeval()));
    g = verwijderPlek(g, [1, 0]);
    expect(g.voorwaarden?.delen).toHaveLength(1);
    g = voegVoorwaardeInGroepToe(voegGroepToe(g), 1);
    expect(verwijderPlek(g, [1, 0]).voorwaarden?.delen[1]).toEqual({ verband: "een_van", voorwaarden: [{ termen: [], niet: false }] });
    expect(verwijderPlek(g, [0, 0])).toEqual(g);
    expect(verwijderPlek(verwijderPlek(g, [1]), [0]).voorwaarden).toBeNull();
  });
  it("bewaart zonder lege voorwaarden en lege groepen", () => {
    let g = voegVoorwaardeToe(voegGroepToe(voegVoorwaardeToe({ ...leegGeval(" lid 3 "), uitkomst: [v("0")] })));
    g = zetTermen(g, [2], [b("a")]);
    expect(gevalOmTeBewaren(g)).toEqual({ label: "lid 3", uitkomst: [v("0")], voorwaarden: { verband: "alle", delen: [{ termen: [b("a")], niet: false }] } });
    g = zetTermen(g, [1, 0], [b("c")]);
    expect(gevalOmTeBewaren(g).voorwaarden?.delen).toHaveLength(2);
    expect(gevalOmTeBewaren(voegVoorwaardeToe(leegGeval())).voorwaarden).toBeNull();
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

