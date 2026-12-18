import { describe, expect, it } from "vitest";

import {
  MAX_VOORBEELDEN, eenheidVan, toonWaarde, veldVoor, voorbeeldSignalen, voorspellingTekst, gevalKeuzes, gevallenZonderJa, gevallenZonderLabel, voorbeeldenNaGevallen, verwijderKolom, invoerRijen, kolommen, nieuwVoorbeeld, openPuntVraag,
  redenenNietRekenen, teOpslaan, voegKolomToe, voorspellingVan, waardeVan, wijktAf, zetVeld, zetWaarde,
  type RegelVoorbeeld, type RegelVoorspelling, type VoorbeeldRegel,
} from "./regelVoorbeelden";

const vb = (over: Partial<RegelVoorbeeld> = {}): RegelVoorbeeld => ({ ...nieuwVoorbeeld(), ...over });

const regel = (over: Partial<VoorbeeldRegel> = {}, inhoud: Partial<VoorbeeldRegel["inhoud"]> = {}): VoorbeeldRegel => ({
  id: "r1", werkgebied_id: "wg1", revisie: 2,
  inhoud: { voorbeelden: [], gevallen: [{ label: "" }], ...inhoud },
  relaties: {
    uitvoer: { id: "u", naam: "verschuldigde rente" },
    invoer: [{ id: "a", naam: "aanslagbedrag", waardebereik: { soort: "bedrag" } }, { id: "d", naam: "dagen" }],
    parameters: [{ id: "p", naam: "rentepercentage" }, { id: "a", naam: "aanslagbedrag" }],
  },
  voorspellingen: [],
  ...over,
});

describe("invoerRijen", () => {
  it("geeft eerst de invoer, dan de parameters, elk begrip één keer", () => {
    expect(invoerRijen(regel())).toEqual([
      { begrip_id: "a", naam: "aanslagbedrag", soort: "invoer", bereik: { soort: "bedrag" } },
      { begrip_id: "d", naam: "dagen", soort: "invoer", bereik: null },
      { begrip_id: "p", naam: "rentepercentage", soort: "parameter", bereik: null },
    ]);
  });

  it("houdt een begrip dat alleen nog in een voorbeeld staat, als losse rij", () => {
    const r = regel({}, { voorbeelden: [vb({ waarden: [{ begrip_id: "x", waarde: "3" }, { begrip_id: "a", waarde: "1" }] })] });
    expect(invoerRijen(r).at(-1)).toEqual({ begrip_id: "x", naam: "x", soort: "los", bereik: null });
    expect(invoerRijen(r)).toHaveLength(4);
  });

  it("valt terug op het id als de naam leeg is", () => {
    const r = regel({ relaties: { invoer: [{ id: "q", naam: "" }], parameters: [] } });
    expect(invoerRijen(r)[0].naam).toBe("q");
  });
});

describe("gevalKeuzes", () => {
  it("is leeg bij één geval", () => {
    expect(gevalKeuzes(regel())).toEqual([]);
  });
  it("noemt de gevallen; een geval zonder label is niet te kiezen, want de api kent alleen labels (review F1)", () => {
    expect(gevalKeuzes(regel({}, { gevallen: [{ label: "lid 1" }, { label: "" }] }))).toEqual([
      { waarde: "lid 1", label: "lid 1", kiesbaar: true }, { waarde: "", label: "geval 2 (nog zonder label)", kiesbaar: false },
    ]);
    // Nooit een plekwaarde als "2": die geeft bij opslaan een 422.
    expect(gevalKeuzes(regel({}, { gevallen: [{ label: "" }, { label: "" }] })).map((g) => g.waarde)).toEqual(["", ""]);
  });
  it("zegt welke gevallen nog een label nodig hebben", () => {
    expect(gevallenZonderLabel(regel({}, { gevallen: [{ label: "lid 1" }, { label: "" }, { label: " " }] }))).toEqual([2, 3]);
    expect(gevallenZonderLabel(regel())).toEqual([]);
  });
});

describe("voorbeeldenNaGevallen (review F1: een label hernoemen of verwijderen)", () => {
  const vbn = [vb({ geval: "lid 1", oordeel: "ja" }), vb({ geval: "lid 2" }), vb({ geval: "" })];
  it("laat de voorbeelden staan als de labels niet veranderen", () => {
    expect(voorbeeldenNaGevallen(vbn, [{ label: "lid 1" }, { label: "lid 2" }], [{ label: "lid 1" }, { label: "lid 2" }])).toBeNull();
  });
  it("volgt een hernoemd label op dezelfde plek", () => {
    const uit = voorbeeldenNaGevallen(vbn, [{ label: "lid 1" }, { label: "lid 2" }], [{ label: "eerste lid" }, { label: "lid 2" }]);
    expect(uit?.map((v) => v.geval)).toEqual(["eerste lid", "lid 2", ""]);
    expect(uit?.[0].oordeel).toBe("ja");
  });
  it("maakt het geval leeg als het label wegvalt of het geval verdwijnt", () => {
    expect(voorbeeldenNaGevallen(vbn, [{ label: "lid 1" }, { label: "lid 2" }], [{ label: "lid 1" }, { label: "" }])?.map((v) => v.geval))
      .toEqual(["lid 1", "", ""]);
    expect(voorbeeldenNaGevallen(vbn, [{ label: "lid 1" }, { label: "lid 2" }], [{ label: "lid 2" }])?.map((v) => v.geval))
      .toEqual(["", "lid 2", ""]);
  });
  it("volgt bij hetzelfde aantal gevallen de plek, ook als labels doorschuiven", () => {
    expect(voorbeeldenNaGevallen(vbn, [{ label: "lid 1" }, { label: "lid 2" }], [{ label: "lid 2" }, { label: "lid 3" }])?.map((v) => v.geval))
      .toEqual(["lid 2", "lid 3", ""]);
  });
});

describe("kolommen bewerken", () => {
  const begin = kolommen([vb({ waarden: [{ begrip_id: "a", waarde: "100" }] }), vb()]);

  it("nummert de herkomst vanaf 1", () => {
    expect(begin.map((k) => k.herkomst)).toEqual([1, 2]);
  });

  it("voegt een lege, nieuwe kolom toe, tot het maximum", () => {
    const k = voegKolomToe(begin);
    expect(k).toHaveLength(3);
    expect(k[2]).toEqual({ herkomst: null, voorbeeld: nieuwVoorbeeld() });
    const vol = kolommen(Array.from({ length: MAX_VOORBEELDEN }, () => vb()));
    expect(voegKolomToe(vol)).toHaveLength(MAX_VOORBEELDEN);
  });

  it("haalt een kolom weg", () => {
    expect(verwijderKolom(begin, 0).map((k) => k.herkomst)).toEqual([2]);
  });

  it("zet, vervangt en wist een waarde", () => {
    let k = zetWaarde(begin, 1, "d", "30");
    expect(waardeVan(k[1].voorbeeld, "d")).toBe("30");
    k = zetWaarde(k, 0, "a", "onbekend");
    expect(k[0].voorbeeld.waarden).toEqual([{ begrip_id: "a", waarde: "onbekend" }]);
    k = zetWaarde(k, 0, "a", "  ");
    expect(k[0].voorbeeld.waarden).toEqual([]);
    expect(waardeVan(k[0].voorbeeld, "a")).toBe("");
    // De andere kolom blijft gelijk.
    expect(k[1].voorbeeld.waarden).toEqual([{ begrip_id: "d", waarde: "30" }]);
  });

  it("zet de uitvoer, de toelichting en het geval", () => {
    let k = zetVeld(begin, 0, "uitvoer", "5");
    k = zetVeld(k, 0, "toelichting", "zie lid 2");
    k = zetVeld(k, 1, "geval", "lid 2");
    expect(k[0].voorbeeld).toMatchObject({ uitvoer: "5", toelichting: "zie lid 2" });
    expect(k[1].voorbeeld.geval).toBe("lid 2");
  });
});

describe("teOpslaan", () => {
  const origineel = [
    vb({ waarden: [{ begrip_id: "a", waarde: "100" }], uitvoer: "5", oordeel: "ja", door: "ada", beoordeeld_door: "ada" }),
    vb({ uitvoer: "7", oordeel: "nee" }),
  ];

  it("houdt het oordeel als alleen de toelichting verandert, zonder de velden van de server", () => {
    const k = zetVeld(kolommen(origineel), 0, "toelichting", " voetnoot ");
    expect(teOpslaan(k, origineel)[0]).toEqual({
      waarden: [{ begrip_id: "a", waarde: "100" }], uitvoer: "5", oordeel: "ja", toelichting: "voetnoot", geval: "",
    });
  });

  it("zet een gewijzigd of nieuw voorbeeld op open", () => {
    let k = zetWaarde(kolommen(origineel), 0, "a", "200");
    k = voegKolomToe(k);
    const uit = teOpslaan(k, origineel);
    expect(uit.map((v) => v.oordeel)).toEqual(["open", "nee", "open"]);
  });

  it("volgt de herkomst als er een kolom ervoor wegging", () => {
    const k = verwijderKolom(kolommen(origineel), 0);
    expect(teOpslaan(k, origineel)).toEqual([{ waarden: [], uitvoer: "7", oordeel: "nee", toelichting: "", geval: "" }]);
  });

  it("trimt waarden en laat lege weg", () => {
    const k = kolommen([vb({ waarden: [{ begrip_id: "a", waarde: " 3 " }, { begrip_id: "b", waarde: " " }] })]);
    expect(teOpslaan(k, [])[0].waarden).toEqual([{ begrip_id: "a", waarde: "3" }]);
  });
});

describe("voorspelling en afwijking", () => {
  const p = (over: Partial<RegelVoorspelling> = {}): RegelVoorspelling => ({ nr: 1, uitvoer: "5", kan: true, reden: "", ...over });

  it("vindt de voorspelling per nummer", () => {
    const r = regel({ voorspellingen: [p(), p({ nr: 2, uitvoer: "8" })] });
    expect(voorspellingVan(r, 2)?.uitvoer).toBe("8");
    expect(voorspellingVan(r, 3)).toBeUndefined();
    expect(voorspellingVan(regel({ voorspellingen: undefined }), 1)).toBeUndefined();
  });

  it("wijkt af als de waarden verschillen", () => {
    expect(wijktAf(vb({ uitvoer: "6" }), p())).toBe(true);
    expect(wijktAf(vb({ uitvoer: "Ja" }), p({ uitvoer: "nee" }))).toBe(true);
  });

  it("wijkt niet af bij dezelfde waarde in een andere schrijfwijze", () => {
    expect(wijktAf(vb({ uitvoer: "5,0" }), p({ uitvoer: "5" }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: "€ 1.250,50" }), p({ uitvoer: "1250.5" }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: " Onbekend " }), p({ uitvoer: "onbekend" }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: "ja" }), p({ uitvoer: "WAAR" }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: "false" }), p({ uitvoer: "ONWAAR" }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: "1-7-2026" }), p({ uitvoer: "2026-07-01" }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: "4 %" }), p({ uitvoer: "4" }))).toBe(false);
  });

  it("zegt niets als code niet rekent of een kant leeg is", () => {
    expect(wijktAf(vb({ uitvoer: "6" }), p({ kan: false }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: "" }), p())).toBe(false);
    expect(wijktAf(vb({ uitvoer: "6" }), p({ uitvoer: " " }))).toBe(false);
    expect(wijktAf(vb({ uitvoer: "6" }), undefined)).toBe(false);
  });

  it("noemt elke reden om niet te rekenen één keer", () => {
    const r = regel({ voorspellingen: [p({ kan: false, reden: "geen uitkomst" }), p({ nr: 2, kan: false, reden: "geen uitkomst" }),
      p({ nr: 3, kan: false, reden: " " }), p({ nr: 4 })] });
    expect(redenenNietRekenen(r)).toEqual(["geen uitkomst"]);
    expect(redenenNietRekenen(regel({ voorspellingen: undefined }))).toEqual([]);
  });
});

describe("gevallenZonderJa", () => {
  it("bij één geval: leeg met een voorbeeld op ja", () => {
    expect(gevallenZonderJa(regel())).toEqual([""]);
    expect(gevallenZonderJa(regel({}, { voorbeelden: [vb({ oordeel: "ja" })] }))).toEqual([]);
  });
  it("bij meer gevallen: de gevallen zonder voorbeeld op ja", () => {
    const r = regel({}, { gevallen: [{ label: "lid 1" }, { label: "lid 2" }],
      voorbeelden: [vb({ oordeel: "ja", geval: "lid 1" }), vb({ oordeel: "nee", geval: "lid 2" })] });
    expect(gevallenZonderJa(r)).toEqual(["lid 2"]);
  });
});

describe("openPuntVraag", () => {
  it("noemt het voorbeeld en zo mogelijk de uitvoer", () => {
    expect(openPuntVraag(2, vb({ uitvoer: "5" }))).toMatch(/^Voorbeeld 2 \(uitvoer 5\) is juridisch niet juist/);
    expect(openPuntVraag(3, vb())).toMatch(/^Voorbeeld 3 is juridisch niet juist/);
  });
});

describe("geen geval van toepassing", () => {
  const p = (over: Partial<RegelVoorspelling> = {}): RegelVoorspelling => ({ nr: 1, uitvoer: "", kan: true, reden: "", ...over });

  it("toont de tekst als voorspelling, uit de uitvoer of de reden", () => {
    expect(voorspellingTekst(p({ uitvoer: "geen geval van toepassing" }))).toBe("geen geval van toepassing");
    expect(voorspellingTekst(p({ kan: false, reden: "Geen geval van toepassing" }))).toBe("geen geval van toepassing");
    expect(voorspellingTekst(p({ uitvoer: " ONWAAR " }))).toBe("ONWAAR");
    expect(voorspellingTekst(p({ kan: false, reden: "geen uitkomst" }))).toBeNull();
    expect(voorspellingTekst(undefined)).toBeNull();
  });

  it("wijkt af als het voorbeeld toch een uitvoer noemt", () => {
    expect(wijktAf(vb({ uitvoer: "100" }), p({ kan: false, reden: "geen geval van toepassing" }))).toBe(true);
    expect(wijktAf(vb({ uitvoer: "" }), p({ uitvoer: "geen geval van toepassing" }))).toBe(false);
  });

  it("is geen reden om niet te rekenen", () => {
    expect(redenenNietRekenen(regel({ voorspellingen: [p({ kan: false, reden: "geen geval van toepassing" })] }))).toEqual([]);
  });
});

describe("invoerveld per soort", () => {
  it("waar of onwaar is een keuze", () => {
    expect(veldVoor({ soort: "waar_onwaar" })).toEqual({ soort: "keuze", opties: ["WAAR", "ONWAAR"] });
  });
  it("datum en tijdstip", () => {
    expect(veldVoor({ soort: "datum" })).toEqual({ soort: "datum" });
    expect(veldVoor({ soort: "tijdstip" })).toEqual({ soort: "tijdstip" });
  });
  it("een getal met de stap uit de decimalen en de eenheid", () => {
    expect(veldVoor({ soort: "bedrag", decimalen: 2 })).toEqual({ soort: "getal", stap: "0.01", eenheid: "euro" });
    expect(veldVoor({ soort: "getal", decimalen: 1 })).toEqual({ soort: "getal", stap: "0.1", eenheid: "" });
    expect(veldVoor({ soort: "aantal", eenheid: "dagen" })).toEqual({ soort: "getal", stap: "1", eenheid: "dagen" });
    expect(veldVoor({ soort: "percentage" })).toEqual({ soort: "getal", stap: "any", eenheid: "%" });
    expect(veldVoor({ soort: "getal", decimalen: 0 })).toMatchObject({ stap: "1" });
  });
  it("een opsomming is tekst met de waarden als suggestie; duur, tekst en geen bereik zijn tekst", () => {
    expect(veldVoor({ soort: "opsomming", waarden: ["april", "mei"] })).toEqual({ soort: "tekst", suggesties: ["april", "mei"] });
    expect(veldVoor({ soort: "opsomming" })).toEqual({ soort: "tekst", suggesties: [] });
    expect(veldVoor({ soort: "duur" })).toEqual({ soort: "tekst", suggesties: [] });
    expect(veldVoor(null)).toEqual({ soort: "tekst", suggesties: [] });
  });
  it("de eenheid en de leesvorm", () => {
    expect(eenheidVan(undefined)).toBe("");
    expect(eenheidVan({ soort: "bedrag", eenheid: " EUR " })).toBe("EUR");
    expect(toonWaarde("1250", { soort: "bedrag" })).toBe("1250 euro");
    expect(toonWaarde("4", { soort: "percentage" })).toBe("4 %");
    expect(toonWaarde("onbekend", { soort: "bedrag" })).toBe("onbekend");
    expect(toonWaarde("", { soort: "bedrag" })).toBe("");
    expect(toonWaarde("3", { soort: "duur", eenheid: "dagen" })).toBe("3");
    expect(toonWaarde("3", null)).toBe("3");
  });
});

describe("voorbeeldSignalen", () => {
  it("neemt alleen de signalen over de voorbeelden", () => {
    const r = regel({ signalen: [{ code: "waarde_buiten_bereik", melding: "Voorbeeld 2: -5 valt buiten het bereik." },
      { code: "voorbeeld_x", melding: "x" }, { code: "waardebereik_ontbreekt", melding: "y" }] });
    expect(voorbeeldSignalen(r).map((s) => s.code)).toEqual(["waarde_buiten_bereik", "voorbeeld_x"]);
    expect(voorbeeldSignalen(regel())).toEqual([]);
  });
});
