import { describe, expect, it } from "vitest";

import { bewerkToets, isGewijzigd, standVerschil } from "./bewerken";

describe("bewerken", () => {
  it("Escape annuleert, Ctrl/⌘+Enter slaat op, Enter alleen in een veld van één regel", () => {
    expect(bewerkToets({ key: "Escape" }, false)).toBe("annuleren");
    expect(bewerkToets({ key: "Enter", ctrlKey: true }, false)).toBe("opslaan");
    expect(bewerkToets({ key: "Enter", metaKey: true }, false)).toBe("opslaan");
    expect(bewerkToets({ key: "Enter" }, false)).toBeNull();
    expect(bewerkToets({ key: "Enter" }, true)).toBe("opslaan");
    expect(bewerkToets({ key: "Enter", shiftKey: true }, true)).toBeNull();
    expect(bewerkToets({ key: "Enter", isComposing: true }, true)).toBeNull();
    expect(bewerkToets({ key: "a" }, true)).toBeNull();
  });

  it("gewijzigd telt geen witruimte aan de randen en geen sleutelvolgorde", () => {
    expect(isGewijzigd("Wie?", " Wie? ")).toBe(false);
    expect(isGewijzigd({ a: "x", b: "y" }, { b: "y ", a: "x" })).toBe(false);
    expect(isGewijzigd({ a: "x" }, { a: "z" })).toBe(true);
    expect(isGewijzigd(["a"], ["a", "b"])).toBe(true);
  });
});

describe("standVerschil (review F4: een ander wijzigde wat je bewerkt)", () => {
  it("noemt per veld dat de ander veranderde hun stand en die van jou", () => {
    const geopend = { naam: "termijn", uitleg: "oud", gevallen: [1] };
    const nu = { naam: "termijn", uitleg: "nieuw van een ander", gevallen: [1] };
    const concept = { naam: "termijn", uitleg: "mijn tekst", gevallen: [1] };
    expect(standVerschil(geopend, nu, concept)).toEqual([{ veld: "uitleg", hun: "nieuw van een ander", jouw: "mijn tekst" }]);
  });
  it("vat een lijst of een kale waarde samen in één regel", () => {
    expect(standVerschil([{ a: 1 }], [{ a: 2 }], [{ a: 3 }])).toEqual([{ veld: "", hun: '[{"a":2}]', jouw: '[{"a":3}]' }]);
    expect(standVerschil("a", "b", "c")).toEqual([{ veld: "", hun: "b", jouw: "c" }]);
    expect(standVerschil("a", "a ", "c")).toEqual([]);
  });
  it("kapt een lange stand af", () => {
    expect(standVerschil("a", "x".repeat(500), "c")[0].hun).toHaveLength(241);
  });
});
