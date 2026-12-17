import { describe, expect, it } from "vitest";

import type { Werkgebied } from "./types";
import { DOSSIER_TABS, artefactKaarten, artefactPad, isDossierDeel, begripPad, bronPad, deelvraagPad, elementPad, oudeTabNaar, overzichtTellers, projectPad, selectieStand, tellerVoortgang, type Werkvoorraad } from "./werkgebiedPaden";

const wg = (extra: Partial<Werkgebied> = {}): Werkgebied => ({
  id: "wg1", naam: "Invorderingsrente", status: "in_voorbereiding", revisie: 4, peildatum: null, aangemaakt_door: "t",
  aangemaakt: "", gewijzigd: "", analysevraag: "Hoe?", afbakening: "", aanleiding: "", context: "", doel: "",
  praktijkvoorbeeld: "", bronnen: [], deelvragen: [], ...extra,
} as Werkgebied);

describe("paden", () => {
  it("de vier tabs en de detailpagina's zijn echte paden", () => {
    expect(projectPad("wg1")).toBe("/werkgebieden/wg1");
    expect(projectPad("wg1", "bronnen")).toBe("/werkgebieden/wg1/bronnen");
    expect(deelvraagPad("wg1", "d 1")).toBe("/werkgebieden/wg1/deelvragen/d%201");
    expect(artefactPad("wg1", "begrippen", { deel: "samenhang" }))
      .toBe("/werkgebieden/wg1/artefacten/begrippen?deel=samenhang");
  });

  it("het analysedossier heeft tabs: overzicht zonder parameter, herleiding en toets met (G4, G5)", () => {
    expect(artefactPad("wg1", "dossier")).toBe("/werkgebieden/wg1/artefacten/dossier");
    expect(artefactPad("wg1", "begrippen", { deel: "markeringen", voor: "b 1" }))
      .toBe("/werkgebieden/wg1/artefacten/begrippen?deel=markeringen&voor=b+1");
    expect(artefactPad("wg1", "begrippen", { voor: "b1" })).toBe("/werkgebieden/wg1/artefacten/begrippen");
    expect(artefactPad("wg1", "dossier", { deel: "overzicht" })).toBe("/werkgebieden/wg1/artefacten/dossier");
    expect(artefactPad("wg1", "dossier", { deel: "herleiding" })).toBe("/werkgebieden/wg1/artefacten/dossier?deel=herleiding");
    expect(artefactPad("wg1", "dossier", { deel: "toets" })).toBe("/werkgebieden/wg1/artefacten/dossier?deel=toets");
    expect(DOSSIER_TABS.map((t) => t.key)).toEqual(["overzicht", "herleiding", "toets"]);
    expect(isDossierDeel("herleiding")).toBe(true);
    expect(isDossierDeel("toets")).toBe(true);
    expect(isDossierDeel("samenhang")).toBe(false);
    expect(isDossierDeel(undefined)).toBe(false);
  });

  it("elk juridisch object heeft een eigen pad", () => {
    expect(bronPad("urn:bwb:BWBR0004770:artikel:9")).toBe("/bronnen?bron_iri=urn%3Abwb%3ABWBR0004770%3Aartikel%3A9");
    expect(bronPad("urn:bwb:X", "wg1")).toBe("/bronnen?bron_iri=urn%3Abwb%3AX&werkgebied=wg1");
    expect(elementPad("e 1")).toBe("/annotaties/element/e%201");
    expect(begripPad("wg1", "b9")).toBe("/werkgebieden/wg1/begrippen/b9");
  });

  it("een oude ?tab= gaat naar zijn nieuwe plek", () => {
    expect(oudeTabNaar("wg1", { tab: "bronnen" })).toBe("/werkgebieden/wg1/bronnen");
    expect(oudeTabNaar("wg1", { tab: "elementen" })).toBe("/werkgebieden/wg1/artefacten/annotaties");
    expect(oudeTabNaar("wg1", { tab: "begrippen", begrip: "b9" })).toBe(begripPad("wg1", "b9"));
    expect(oudeTabNaar("wg1", { tab: "samenhang" })).toBe("/werkgebieden/wg1/artefacten/begrippen?deel=samenhang");
    expect(oudeTabNaar("wg1", { tab: "historie" })).toBe("/werkgebieden/wg1/historie");
    expect(oudeTabNaar("wg1", {})).toBeNull();
    expect(oudeTabNaar("wg1", { tab: "onzin" })).toBeNull();
  });
});

describe("selectieStand", () => {
  const sel = (per_stand: Werkvoorraad["selecties"][number]["per_stand"], eenheden: number, onbereikbaar: string | null = null) =>
    ({ id: "s1", bron_iri: "x", label: "x", eenheden, per_stand, onbereikbaar });
  it("zegt hoe ver de bepaling is, zonder verzonnen getal", () => {
    expect(selectieStand(undefined)).toBeNull();
    expect(selectieStand(sel({}, 0))).toBeNull();
    expect(selectieStand(sel({ afgerond: 2, zonder_markeringen: 1 }, 3))?.tekst).toBe("Beoordeeld");
    expect(selectieStand(sel({ nieuw: 3 }, 3))?.tekst).toBe("Nog niet geannoteerd");
    expect(selectieStand(sel({ afgerond: 1, te_beoordelen: 2 }, 3))).toEqual({ tekst: "1 van 3 beoordeeld", toon: "geel" });
    expect(selectieStand(sel({}, 0, "weg"))?.tekst).toBe("Niet te lezen");
  });
});

describe("artefactKaarten", () => {
  it("zeven kaarten uit wat er ligt; zonder data geen status", () => {
    const k = artefactKaarten(wg());
    expect(k.map((x) => x.soort)).toEqual(["dossier", "scenarios", "bronselectie", "annotaties", "begrippen", "regels", "open-punten"]);
    // Kort, en zonder de naam van het werkgebied: die staat al in de kop van het project (7 nov 2026).
    expect(k.map((x) => x.titel)).toEqual(["Analysedossier", "Juridische scenario's", "Bronselectie", "JAS-annotaties", "Begrippenkader", "Afleidingsregels", "Open punten"]);
    for (const x of k) expect(x.titel).not.toContain(wg().naam);
    expect(k[0].status?.tekst).toBe("1 van 6 velden · 0 deelvragen");
    expect(k[1].status).toBeNull();
    expect(k[3].status).toBeNull();
    expect(k[4].status).toBeNull();
    expect(k[5].status).toBeNull();
    expect(k[6].status).toBeNull();
  });

  it("telt de open punten en wat naar het beleid of de wetgever gaat (G1)", () => {
    const punten = (...s: [string, string][]) => s.map(([status, geadresseerde]) => ({ status, geadresseerde })) as never;
    expect(artefactKaarten(wg(), { openPunten: punten(["open", "beleid"], ["gesignaleerd", "wetgever"], ["gekozen", "intern"]) })[6])
      .toMatchObject({ versie: "3 punten · 2 voor beleid of wetgever", status: { tekst: "1 punt open", toon: "geel" } });
    expect(artefactKaarten(wg(), { openPunten: punten(["gekozen", "intern"]) })[6])
      .toMatchObject({ versie: "1 punt", status: { tekst: "Alles besloten", toon: "groen" } });
    expect(artefactKaarten(wg(), { openPunten: [] })[6].status).toBeNull();
  });

  it("telt de afleidingsregels zonder afgewezen en vervangen; een beleidsregel telt als geaccordeerd", () => {
    const k = artefactKaarten(wg(), {
      regels: [{ status: "geaccordeerd" }, { status: "geaccordeerd_als_beleidsregel" }, { status: "concept" },
        { status: "afgewezen" }, { status: "vervangen" }] as never,
    });
    expect(k[5]).toMatchObject({ versie: "3 regels", status: { tekst: "2 van 3 geaccordeerd", toon: "geel" } });
  });

  it("telt begrippen zonder de vervangen, en de open voorstellen van Lex", () => {
    const k = artefactKaarten(wg(), {
      begrippen: [{ status: "geaccordeerd" }, { status: "concept" }, { status: "vervangen" }] as never,
      kandidaten: [{ status: "voorgesteld" }, { status: "uitgesloten" }] as never,
    });
    expect(k[4]).toMatchObject({ versie: "2 begrippen", status: { tekst: "1 van 2 geaccordeerd", toon: "geel" } });
    expect(k[2].status?.tekst).toBe("1 voorstel van Lex");
  });

  it("termen in Te doen maken het kader niet af, ook als elk begrip geaccordeerd is", () => {
    const kaart = (begrippen: unknown[], teDoen: number) => artefactKaarten(wg(), { begrippen, teDoen } as never)[4].status;
    expect(kaart([{ status: "geaccordeerd" }], 43)).toEqual({ tekst: "43 termen te doen", toon: "geel" });
    expect(kaart([{ status: "geaccordeerd" }, { status: "concept" }], 1)).toEqual(
      { tekst: "1 term te doen · 1 van 2 geaccordeerd", toon: "geel" });
    expect(kaart([{ status: "geaccordeerd" }], 0)).toEqual({ tekst: "Geaccordeerd", toon: "groen" });
    const t = overzichtTellers(wg(), { gesprekken: null, begrippen: [{ status: "geaccordeerd" }] as never, werkvoorraad: null,
      teDoen: 43 }, null);
    expect(t.begrippen).toEqual({ getal: 1, sub: "alle geaccordeerd · 43 termen te doen" });
  });

  it("telt de scenario's uit de lijst, of anders uit de samenvatting van het werkgebied", () => {
    const k = artefactKaarten(wg(), { scenarios: [{ status: "geaccordeerd", happy: true }, { status: "concept", happy: false }] as never });
    expect(k[1]).toMatchObject({ versie: "2 scenario's", status: { tekst: "1 van 2 geaccordeerd", toon: "geel" } });
    const zonderHappy = artefactKaarten({ ...wg(), scenarios: { telling: { concept: 1, geaccordeerd: 0 }, afgekapt: 0,
      scenarios: [{ happy: false }] } } as never);
    expect(zonderHappy[1].versie).toBe("1 scenario · nog geen happy scenario");
  });
});

describe("artefactKaarten – karakterisering", () => {
  const eenheid = (status: string) => ({ stand: { status } });
  const regel = (k: { versie: string; status: { tekst: string; toon: string } | null }) =>
    `${k.versie} | ${k.status ? `${k.status.tekst} (${k.status.toon})` : "-"}`;
  const kaarten = (extra: Record<string, unknown>, w = wg()) => artefactKaarten(w, extra as never).map(regel);
  it("elke stand per kaart", () => {
    const vol = { ...wg(), aanleiding: "a", context: "c", doel: "d", analysevraag: "v", praktijkvoorbeeld: "p", afbakening: "b" };
    expect({
      dossier: [kaarten({})[0], kaarten({}, vol as never)[0]],
      bronselectie: [null, [], [{ status: "voorgesteld", in_selectie: false }]].map((kandidaten) => kaarten({ kandidaten })[2]),
      annotaties: [null, { eenheden: [] }, { eenheden: [eenheid("nieuw")] }, { eenheden: [eenheid("afgerond"), eenheid("nieuw")] },
        { eenheden: [eenheid("beoordeeld"), eenheid("zonder_markeringen")] }].map((werkvoorraad) => kaarten({ werkvoorraad })[3]),
      begrippen: [null, [], [{ status: "vervangen" }], [{ status: "concept" }], [{ status: "geaccordeerd" }, { status: "concept" }],
        [{ status: "geaccordeerd" }]].map((begrippen) => kaarten({ begrippen })[4]),
      regels: [null, [], [{ status: "concept" }], [{ status: "geaccordeerd" }, { status: "concept" }], [{ status: "geaccordeerd" }]]
        .map((regels) => kaarten({ regels })[5]),
      scenarios: [null, [], [{ status: "concept", happy: true }], [{ status: "geaccordeerd", happy: true }]]
        .map((scenarios) => kaarten({ scenarios })[1]),
    }).toMatchSnapshot();
  });
});

describe("overzichtTellers – één patroon: een aantal, de voortgang eronder", () => {
  const leeg = { gesprekken: null, begrippen: null, werkvoorraad: null };

  it("tellerVoortgang: niets te tellen geeft geen regel, anders alle of n van m", () => {
    expect(tellerVoortgang(0, 0, "beoordeeld")).toBeUndefined();
    expect(tellerVoortgang(10, 10, "beoordeeld")).toBe("alle beoordeeld");
    expect(tellerVoortgang(3, 10, "beoordeeld")).toBe("3 van 10 beoordeeld");
    expect(tellerVoortgang(1, 4, "beoordeeld", ["deelvraag", "deelvragen"])).toBe("1 van 4 deelvragen beoordeeld");
    expect(tellerVoortgang(0, 1, "beoordeeld", ["deelvraag", "deelvragen"])).toBe("0 van 1 deelvraag beoordeeld");
    expect(tellerVoortgang(4, 4, "beoordeeld", ["deelvraag", "deelvragen"])).toBe("alle deelvragen beoordeeld");
  });

  it("de bepalingen zijn een aantal, geen breuk; de beoordeling staat eronder", () => {
    const wv = { selecties: [], te_annoteren: [], volledig: true, eenheden: [
      { bron_iri: "a", label: "a", stand: { status: "afgerond" } },
      { bron_iri: "b", label: "b", stand: { status: "nieuw" } },
    ] } as unknown as Werkvoorraad;
    const t = overzichtTellers(wg(), { ...leeg, werkvoorraad: wv }, null);
    expect(t.bepalingen).toEqual({ getal: 2, sub: "1 van 2 beoordeeld" });
  });

  it("begrippen tellen zonder vervangen, met het aantal geaccordeerd", () => {
    const begrippen = [{ status: "geaccordeerd" }, { status: "concept" }, { status: "vervangen" }] as never;
    expect(overzichtTellers(wg(), { ...leeg, begrippen }, null).begrippen).toEqual({ getal: 2, sub: "1 van 2 geaccordeerd" });
  });

  it("bronnen dragen de bronselectie per deelvraag; opnieuw bekijken telt niet als beoordeeld", () => {
    const selectie = { modus: "deelvragen", deelvragen: [
      { status: "beoordeeld", opnieuw_bekijken: false }, { status: "beoordeeld", opnieuw_bekijken: true },
      { status: "in_behandeling", opnieuw_bekijken: false },
    ] } as never;
    const t = overzichtTellers(wg({ bronnen: [{}, {}] as never }), leeg, selectie);
    expect(t.bronnen).toEqual({ getal: 2, sub: "1 van 3 deelvragen beoordeeld" });
  });

  it("wat niet laadde is een streep, geen nul, en zonder voortgang geen tweede regel", () => {
    const t = overzichtTellers(wg(), leeg, null);
    expect(t.gesprekken).toEqual({ getal: undefined });
    expect(t.bepalingen).toEqual({ getal: undefined });
    expect(t.begrippen).toEqual({ getal: undefined });
    expect(t.bronnen).toEqual({ getal: 0, sub: undefined });
  });
});
