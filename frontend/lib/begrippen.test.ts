import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import {
  LEGE_INHOUD, begripUitParam, metKoppelstand, filterBegrippen, revisieZin, gevalideerdZin, interpretatiebronUit,
  interpretatiebronZin, kanValiderenZin, waardebereikZin, SOORTEN_MET_DECIMALEN, SOORTEN_MET_EENHEID, SOORTEN_MET_GRENZEN,
  sorteerKoppelingen, volledigeInhoud, voorbeeldenOpOordeel,
} from "./begrippen";
import { INTERPRETATIE_SOORTEN, WAARDE_SOORTEN, type Begrip, type KoppelStand, type Koppeling } from "./types";

describe("volledigeInhoud", () => {
  it("vult een onvolledige inhoud van de api aan", () => {
    expect(volledigeInhoud({ naam: "X" }).voorbeelden).toEqual([]);
    // Spoor I1: wat een oud begrip nog meer droeg, valt weg.
    const oud = volledigeInhoud({ naam: "X", jas_klasse: "Rechtssubject", open_vragen: ["v"],
      voorbeelden: [{ tekst: "a", oordeel: "wel", toelichting: "t" }] } as never);
    expect(Object.keys(oud).sort()).toEqual(Object.keys(LEGE_INHOUD).sort());
    // De toelichting bij een voorbeeld is terug (B5); een lege valt weg.
    expect(oud.voorbeelden).toEqual([{ tekst: "a", oordeel: "wel", toelichting: "t" }]);
    expect(volledigeInhoud({ naam: "X", voorbeelden: [{ tekst: "a", oordeel: "wel", toelichting: "" }] }).voorbeelden)
      .toEqual([{ tekst: "a", oordeel: "wel" }]);
  });
});

it("sorteert passages op rol, dan natuurlijk op vindplaats", () => {
  const k = (id: string, rol: Koppeling["rol"], vindplaats: string) =>
    ({ id, rol, bewijs: { vindplaats, tekst: id } }) as unknown as Koppeling;
  expect(sorteerKoppelingen([k("c", "context", "A"), k("b", "duiding", "Artikel 10"), k("a", "duiding", "Artikel 9"),
    k("d", "definitie", "A")]).map((x) => x.id)).toEqual(["a", "b", "d", "c"]);
});

it("begripUitParam laat alleen een id door", () => {
  expect(begripUitParam("3f2a-9c")).toBe("3f2a-9c");
  expect(begripUitParam("../x")).toBeUndefined();
  expect(begripUitParam(undefined)).toBeUndefined();
});


describe("revisieZin", () => {
  it("noemt de gewijzigde velden in gewone woorden", () => {
    expect(revisieZin({ actie: "begrip-gewijzigd", detail: { velden: ["definitie", "definitie_herkomst"] } }))
      .toBe("Gewijzigd: definitie, herkomst van de definitie");
  });
  it("telt passages en zegt het oordeel", () => {
    expect(revisieZin({ actie: "begrip-aangemaakt", detail: { element_ids: ["a", "b"] } })).toBe("Aangemaakt (2 passages)");
    expect(revisieZin({ actie: "begrip-gekoppeld", detail: { element_ids: [] } })).toBe("Passages gekoppeld");
    expect(revisieZin({ actie: "koppeling-gewijzigd", detail: { beoordeling: "akkoord" } })).toBe("Passage beoordeeld: akkoord");
    expect(revisieZin({ actie: "iets-nieuws", detail: {} })).toBe("iets-nieuws");
  });
});

describe("definitieAard", () => {
  it("alleen een letterlijke definitie is een brondefinitie; de rest is een analysebegrip", async () => {
    const { definitieAard } = await import("./begrippen");
    expect(definitieAard({ definitie: "", definitie_herkomst: "letterlijk" }).soort).toBe("geen");
    expect(definitieAard({ definitie: "x", definitie_herkomst: "letterlijk" }).soort).toBe("brondefinitie");
    expect(definitieAard({ definitie: "x", definitie_herkomst: "samengesteld" })).toMatchObject({
      soort: "analysebegrip", uitleg: expect.stringContaining("geen wettelijke definitie") });
    expect(definitieAard({ definitie: "x", definitie_herkomst: "geformuleerd" }).soort).toBe("analysebegrip");
    expect(definitieAard({ definitie: "x" }).soort).toBe("analysebegrip");
  });
});

describe("filterBegrippen", () => {
  const b = (naam: string, status: "concept" | "geaccordeerd" | "vervangen", definitie = "", alternatieve_termen: string[] = []) =>
    ({ status, inhoud: { ...LEGE_INHOUD, naam, definitie, alternatieve_termen } });
  const lijst = [b("Aanslag", "concept", "Een beschikking"), b("Schuld", "geaccordeerd", "", ["last"]), b("Oud", "vervangen")];
  it("filtert op status en zoekt in naam, termen en definitie", () => {
    expect(filterBegrippen(lijst, { term: "", status: "vervangen" }).map((x) => x.inhoud.naam)).toEqual(["Oud"]);
    expect(filterBegrippen(lijst, { term: "BESCHIK", status: "alle" }).map((x) => x.inhoud.naam)).toEqual(["Aanslag"]);
    expect(filterBegrippen(lijst, { term: "last", status: "alle" }).map((x) => x.inhoud.naam)).toEqual(["Schuld"]);
  });
});

describe("metKoppelstand", () => {
  const k = (id: string, x = {}) => ({ id, element_id: id, rol: "duiding", motivatie: "", bewijs: { tekst: id }, beoordeling: "open",
    beoordeeld_door: null, beoordeeld_op: null, actualiteit: "actueel", lifecycle_nu: "human_approved", annotatie_beoordeeld: true, ...x });
  const begrip = { id: "b", revisie: 2, status: "concept", inhoud: { naam: "Alfa" }, koppelingen: [k("a"), k("b")] } as unknown as Begrip;
  const stand = (kop: object[]) => ({ id: "b", revisie: 3, status: "concept", koppelingen: kop }) as unknown as KoppelStand;
  const s = (id: string, x = {}) => { const { bewijs: _, ...r } = k(id, x); return { ...r, bevestigingen: 0 }; };

  it("legt de stand over de kaart en houdt het bewijs", () => {
    const uit = metKoppelstand(begrip, stand([s("a", { beoordeling: "akkoord" }), s("b")]))!;
    expect(uit.revisie).toBe(3);
    expect(uit.inhoud.naam).toBe("Alfa");
    expect(uit.koppelingen[0]).toMatchObject({ beoordeling: "akkoord", bewijs: { tekst: "a" } });
  });

  it("laat een losgemaakte passage weg", () => {
    expect(metKoppelstand(begrip, stand([s("b")]))!.koppelingen.map((x) => x.id)).toEqual(["b"]);
  });

  it("vraagt de kaart opnieuw bij een nieuwe passage of bewijsstand", () => {
    expect(metKoppelstand(begrip, stand([s("a"), s("b"), s("c")]))).toBeNull();
    expect(metKoppelstand(begrip, stand([{ ...s("a"), bevestigingen: 1 }, s("b")]))).toBeNull();
  });
});

describe("revisieZin bij bulk en accorderen", () => {
  it("noemt de reden en het aantal", () => {
    expect(revisieZin({ actie: "begrip-geaccordeerd", detail: { reden: "Getoetst." } })).toBe("Geaccordeerd: Getoetst.");
    expect(revisieZin({ actie: "koppeling-gewijzigd", detail: { beoordeling: "akkoord", koppelingen: ["a", "b"] } })).toBe("2 passages beoordeeld: akkoord");
    expect(revisieZin({ actie: "koppeling-bevestigd", detail: { koppelingen: ["a", "b"] } })).toBe("2 veranderde passages bevestigd");
  });
});

describe("begripskenmerken G6", () => {
  it("filtert op gevalideerd: een stempel op een geaccordeerd begrip", () => {
    const lijst = [
      { status: "geaccordeerd", inhoud: { naam: "A" }, validatie: { door: "j" } },
      { status: "geaccordeerd", inhoud: { naam: "B" } },
      { status: "concept", inhoud: { naam: "C" }, validatie: { door: "j" } },
    ] as never[];
    expect(filterBegrippen(lijst, { term: "", status: "gevalideerd" }).map((x: { inhoud: { naam: string } }) => x.inhoud.naam)).toEqual(["A"]);
    expect(filterBegrippen(lijst, { term: "", status: "geaccordeerd" })).toHaveLength(2);
  });

  it("zegt een percentage, een interpretatiebron en de validatie in één regel", () => {
    expect(waardebereikZin({ soort: "percentage", minimum: "0", maximum: "100" })).toBe("percentage, van 0 tot en met 100");
    expect(interpretatiebronZin({ soort: "jurisprudentie", vindplaats: "ECLI:NL:HR:2020:1", instantie: "Hoge Raad", onherroepelijk: "ja" }))
      .toBe("Jurisprudentie: ECLI:NL:HR:2020:1 (Hoge Raad, onherroepelijk: ja)");
    expect(interpretatiebronZin({ soort: "beleid", vindplaats: "BLKB2020-1" })).toBe("Beleid: BLKB2020-1");
    expect(interpretatiebronUit({ soort: "beleid", vindplaats: " x ", duiding: "", instantie: "HR", onherroepelijk: "ja" }))
      .toEqual({ soort: "beleid", vindplaats: "x" });
    expect(gevalideerdZin({ door: "jurist", wanneer: "2026-12-08T10:00:00+00:00", revisie: 5,
      waarmee: { soort: "review", discipline: "uitvoering", toelichting: "t" } }))
      .toBe("Gevalideerd door jurist op 8 dec 2026, met een review (uitvoering).");
    expect(gevalideerdZin({ door: "jurist", wanneer: "2026-12-08T10:00:00+00:00", revisie: 5, toelichting: "t" }))
      .toBe("Gevalideerd door jurist op 8 dec 2026.");
    expect(kanValiderenZin({ naspeling_id: "n", werkgebied_id: "w", scenario_id: "s", sid: "S02", scenario: "",
      afgerond: "2026-12-08T10:00:00+00:00" })).toBe("Kan gevalideerd worden: nagespeeld in scenario S02 op 8 dec 2026.");
  });
});

describe("de soorten zijn die van de api (interpretatiebron.py, waardebereik.py)", () => {
  const lees = (f: string) => readFileSync(resolve(__dirname, `../../api/app/${f}`), "utf8");
  const namen = (tekst: string) => [...tekst.matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  const literal = (bron: string, naam: string) =>
    namen(bron.match(new RegExp(`^${naam} = Literal\\[([\\s\\S]*?)\\]`, "m"))?.[1] ?? "");
  const verzameling = (bron: string, naam: string) =>
    namen(bron.match(new RegExp(`^${naam}: frozenset\\[str\\] = frozenset\\(\\{([^}]*)\\}\\)`, "m"))?.[1] ?? "").sort();
  const wb = lees("waardebereik.py");
  it("waardesoorten en interpretatiesoorten", () => {
    expect([...WAARDE_SOORTEN]).toEqual(literal(wb, "WaardeSoort"));
    expect([...INTERPRETATIE_SOORTEN]).toEqual(literal(lees("interpretatiebron.py"), "InterpretatieSoort"));
  });
  it("welke velden bij welke soort horen", () => {
    const numeriek = verzameling(wb, "NUMERIEK");
    expect(numeriek).toEqual(["aantal", "bedrag", "getal", "percentage"]);
    expect([...SOORTEN_MET_DECIMALEN].sort()).toEqual(verzameling(wb, "MET_DECIMALEN"));
    expect([...SOORTEN_MET_EENHEID].sort()).toEqual([...numeriek, "duur"].sort());
    expect([...SOORTEN_MET_GRENZEN].sort()).toEqual([...numeriek, "datum", "tijdstip", "duur"].sort());
    expect(wb).toMatch(/^MET_EENHEID: frozenset\[str\] = NUMERIEK \| \{"duur"\}$/m);
    expect(wb).toMatch(/^GEORDEND: frozenset\[str\] = NUMERIEK \| \{"datum", "tijdstip", "duur"\}$/m);
  });
});

describe("voorbeeldenOpOordeel", () => {
  it("zet valt eronder, valt er niet onder en twijfel achter elkaar, en houdt de invoervolgorde per oordeel", () => {
    const lijst = [
      { tekst: "a", oordeel: "onzeker" as const },
      { tekst: "b", oordeel: "niet" as const },
      { tekst: "c", oordeel: "wel" as const },
      { tekst: "d", oordeel: "niet" as const },
      { tekst: "e", oordeel: "wel" as const },
    ];
    expect(voorbeeldenOpOordeel(lijst).map((v) => v.tekst)).toEqual(["c", "e", "b", "d", "a"]);
    expect(lijst.map((v) => v.tekst)).toEqual(["a", "b", "c", "d", "e"]);
  });
});
