import { describe, expect, it } from "vitest";

import {
  citaatIsLang, eersteRegelzin, kaartRegel, isKorteNaam, nogNodig, overnameMelding, voorstelReden, voorstelSub, voorstelTitel,
  type UitvoerVraag,
} from "@/lib/regelVoorstellen";

const ZIN = "De eerste termijn vervalt één maand na de dagtekening van het aanslagbiljet.";
const BRON = { element_id: "e1", label: "Invorderingswet 1990, art. 9 lid 5", citaat: ZIN };
const VRAAG: UitvoerVraag = { naam: "vervaldag van de eerste termijn", soort: "datum", waarom: "lid 5 noemt een termijn" };

describe("de titel van het voorstelkaartje", () => {
  it("heet naar de regel die het wordt", () => {
    expect(voorstelTitel({ uitvoer: "termijnbedrag" })).toBe("bepalen termijnbedrag");
  });

  it("vraagt wat de bepaling bepaalt als Lex nog een naam voorstelt", () => {
    expect(voorstelTitel({ uitvoer: VRAAG.naam, uitvoer_vraag: VRAAG, bron: BRON })).toBe("Wat bepaalt deze bepaling?");
  });

  it("zet nooit een hele wetszin in de titel (een ouder voorstel)", () => {
    expect(voorstelTitel({ uitvoer: ZIN, bron: BRON })).toBe("Invorderingswet 1990, art. 9 lid 5");
    expect(voorstelTitel({ uitvoer: ZIN })).toBe("Voorstel bij een bepaling");
  });
});

describe("een korte naam", () => {
  it("is hoogstens acht woorden en geen zin", () => {
    expect(isKorteNaam("vervaldag van de eerste termijn")).toBe(true);
    expect(isKorteNaam("bedrag van 1.000 euro")).toBe(true);
    expect(isKorteNaam(ZIN)).toBe(false);
    expect(isKorteNaam("een twee drie vier vijf zes zeven acht negen")).toBe(false);
    expect(isKorteNaam("termijn: één maand")).toBe(false);
    expect(isKorteNaam("  ")).toBe(false);
  });
});

describe("de subregel", () => {
  it("noemt soort en bepaling", () => {
    expect(voorstelSub({ soort: "rekenregel", concept: {}, element_ids: ["e1"], uitvoer: "termijnbedrag", bron: BRON }))
      .toBe("rekenregel · Invorderingswet 1990, art. 9 lid 5");
  });

  it("herhaalt het label niet als het al de titel is", () => {
    expect(voorstelSub({ soort: "rekenregel", concept: {}, element_ids: ["e1"], uitvoer: ZIN, bron: BRON }))
      .toBe("rekenregel · 1 passage");
  });

  it("valt zonder bepaling terug op gevallen en passages", () => {
    expect(voorstelSub({ soort: "rekenregel", concept: { gevallen: [{}] }, element_ids: ["e1"], uitvoer: "x" }))
      .toBe("rekenregel · 1 passage");
    expect(voorstelSub({ soort: "beslisregel", concept: { gevallen: [{}, {}] }, element_ids: ["e1", "e2"], uitvoer: "x" }))
      .toBe("beslisregel · 2 gevallen · 2 passages");
    expect(voorstelSub({ soort: "specialisatie", concept: {}, element_ids: [], uitvoer: "x" })).toBe("specialisatie · 0 passages");
  });
});

describe("nog nodig", () => {
  it("noemt elk begrip één keer, zonder zinnen of dubbele vormen", () => {
    expect(nogNodig({ ontbreekt: ["één maand", "een maand", "de maand", " Maand ", ZIN, "dagtekening", ""] }))
      .toEqual(["één maand", "dagtekening"]);
    expect(nogNodig({ ontbreekt: [] })).toEqual([]);
  });
});

describe("de gele regel", () => {
  it("zegt concreet welk begrip er eerst moet", () => {
    expect(voorstelReden({ kan_maken: false, ontbreekt: [], uitvoer_vraag: VRAAG }))
      .toBe("Voorstel van Lex: maak eerst het begrip “vervaldag van de eerste termijn”.");
    expect(voorstelReden({ kan_maken: false, ontbreekt: [], uitvoer: "termijnbedrag" }))
      .toBe("Voorstel van Lex: maak eerst het begrip “termijnbedrag”.");
    expect(voorstelReden({ kan_maken: false, ontbreekt: [], uitvoer: ZIN }))
      .toBe("Voorstel van Lex: maak eerst het begrip dat deze regel bepaalt.");
  });

  it("noemt de begrippen die nog ontbreken", () => {
    expect(voorstelReden({ kan_maken: true, ontbreekt: ["dagtekening"] }))
      .toBe("Voorstel van Lex: het begrip “dagtekening” ontbreekt nog.");
    expect(voorstelReden({ kan_maken: true, ontbreekt: ["a", "b"] })).toBe("Voorstel van Lex: de begrippen “a” en “b” ontbreken nog.");
    expect(voorstelReden({ kan_maken: true, ontbreekt: ["a", "b", "c", "d"] }))
      .toBe("Voorstel van Lex: de begrippen “a”, “b” en nog 2 ontbreken nog.");
    expect(voorstelReden({ kan_maken: true, ontbreekt: [ZIN] })).toMatch(/maak de regel/);
    expect(voorstelReden({ kan_maken: true, ontbreekt: [] })).toMatch(/maak de regel/);
  });
});

describe("regelzin en citaat", () => {
  const zinnen = [{ niveau: 0 as const, delen: [{ soort: "tekst" as const, tekst: "x" }] }];

  it("toont alleen de eerste regelzin, en alleen in delen van de api", () => {
    const rt = { tekst: "x\ny", markdown: "x", gevallen: [{ label: "a", tekst: "x", zinnen }, { label: "b", tekst: "y", zinnen }] };
    expect(eersteRegelzin({ regeltekst: rt })?.gevallen).toHaveLength(1);
    expect(eersteRegelzin({ regeltekst: { tekst: "x", markdown: "x", gevallen: [{ label: "", tekst: "x" }] } })).toBeNull();
    expect(eersteRegelzin({ regeltekst: null })).toBeNull();
    expect(eersteRegelzin({})).toBeNull();
  });

  it("klapt een lang citaat in", () => {
    expect(citaatIsLang(ZIN)).toBe(false);
    expect(citaatIsLang(ZIN.repeat(3))).toBe(true);
    expect(citaatIsLang(undefined)).toBe(false);
  });
});

describe("de regel inhoud op het kaartje", () => {
  const hoofd = { niveau: 0 as const, delen: [{ soort: "begrip" as const, begrip_id: "b1", naam: "vervaldag", rol: "uitvoer" as const },
    { soort: "tekst" as const, tekst: " is de dagtekening plus één maand" }] };
  const voorwaarde = { niveau: 1 as const, delen: [{ soort: "tekst" as const, tekst: "als er een aanslag is" }] };

  it("is de hoofdzin van de regel, zonder voorwaarden", () => {
    expect(kaartRegel({ grondslag: "g", regeltekst: { tekst: "", markdown: "", gevallen: [{ label: "", tekst: "", zinnen: [hoofd, voorwaarde] }] } }))
      .toBe("vervaldag is de dagtekening plus één maand");
  });

  it("valt terug op de eerste regel van de tekst, en dan op de grondslag", () => {
    expect(kaartRegel({ grondslag: "g", regeltekst: { tekst: "", markdown: "", gevallen: [{ label: "", tekst: "a is b\n- als c" }] } }))
      .toBe("a is b");
    expect(kaartRegel({ grondslag: " lid 5  noemt een termijn ", regeltekst: null })).toBe("lid 5 noemt een termijn");
    expect(kaartRegel({})).toBe("");
  });
});

describe("na Regel maken", () => {
  it("meldt alleen iets als het concept er niet in kwam", () => {
    expect(overnameMelding({ concept_overgenomen: true, melding: "" })).toBeNull();
    expect(overnameMelding({ concept_overgenomen: false, melding: "Lid ontbreekt." })).toBe("Lid ontbreekt.");
    expect(overnameMelding({ concept_overgenomen: false, melding: "" })).toMatch(/zonder het concept/);
  });
});
