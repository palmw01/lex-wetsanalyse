// @vitest-environment happy-dom
//
// `TermInvoer` (afleidingsregels terug naar de basis, 18 dec 2026): termen als chips, `/` opent de keuzes in drie groepen,
// een waarde mag je typen, vrije tekst wordt nooit een term, Backspace en het kruisje verwijderen een chip, en het veld is
// een combobox met `aria-activedescendant`.
import { cleanup, fireEvent, render } from "@testing-library/react";
import { createElement as h, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Term, TermKeuze } from "@/lib/termen";

import { TermInvoer } from "./TermInvoer";

afterEach(() => cleanup());

const KEUZES: TermKeuze[] = [
  { soort: "begrip", begrip_id: "b1", naam: "belastingschuld", hulp: "wat verschuldigd is" },
  { soort: "begrip", begrip_id: "b2", naam: "invorderingsrente" },
  // Zoals de aanroeper ze uit het register maakt (`lib/regelWoorden.ts`): code en label.
  ...[["min", "min"], ["plus", "plus"], ["kleiner_dan", "kleiner dan"], ["ten_minste", "ten minste"]]
    .map(([woord, label]): TermKeuze => ({ soort: "woord", woord, label })),
  { soort: "waarde", waarde: "onbekend" },
];

/** De invoer met eigen stand, zoals een regeleditor hem gebruikt; `gezien` krijgt elke nieuwe reeks. */
function opzet(begin: Term[] = [], extra: { uitgeschakeld?: boolean; keuzesNa?: (ervoor: readonly Term[]) => readonly TermKeuze[] } = {}) {
  const gezien = vi.fn();
  function Houder() {
    const [termen, setTermen] = useState<Term[]>(begin);
    return h(TermInvoer, { waarde: termen, keuzes: KEUZES, label: "Uitkomst", ...extra,
      onWijzig: (t: Term[]) => { gezien(t); setTermen(t); } });
  }
  const r = render(h(Houder));
  const veld = r.container.querySelector("input") as HTMLInputElement;
  const typ = (tekst: string) => fireEvent.change(veld, { target: { value: tekst } });
  const toets = (key: string, opties: Record<string, unknown> = {}) => fireEvent.keyDown(veld, { key, ...opties });
  const opties = () => [...r.container.querySelectorAll('[role="option"]')] as HTMLElement[];
  const chips = () => [...r.container.querySelectorAll("[data-term]")].map((c) => c.textContent);
  const laatste = () => gezien.mock.calls.at(-1)?.[0] as Term[] | undefined;
  return { ...r, veld, typ, toets, opties, chips, laatste, gezien };
}

describe("TermInvoer: keuzes per plek (keuzesNa)", () => {
  it("toont na de termen die er staan alleen wat past, en benoemt de chips uit de hele lijst", () => {
    const keuzesNa = vi.fn((ervoor: readonly Term[]) => (ervoor.length ? KEUZES.filter((k) => k.soort === "woord") : KEUZES.slice(0, 1)));
    const t = opzet([{ soort: "begrip", begrip_id: "b2" }], { keuzesNa });
    expect(t.chips()).toContain("invorderingsrente");
    t.typ("/");
    expect(t.opties().map((o) => o.getAttribute("data-keuze"))).toEqual(["woord", "woord", "woord", "woord"]);
    expect(keuzesNa).toHaveBeenLastCalledWith([{ soort: "begrip", begrip_id: "b2" }]);
  });
});

describe("TermInvoer: het menu", () => {
  it("zonder / is er geen menu en is het veld een gewoon tekstveld", () => {
    const t = opzet();
    t.typ("belasting");
    expect(t.opties()).toHaveLength(0);
    expect(t.veld.getAttribute("role")).toBeNull();
    expect(t.veld.getAttribute("aria-expanded")).toBeNull();
  });

  it("/ opent een combobox met de drie groepen, in vaste volgorde", () => {
    const t = opzet();
    t.typ("/");
    const lijst = t.container.querySelector('[role="listbox"]') as HTMLElement;
    expect(t.veld.getAttribute("role")).toBe("combobox");
    expect(t.veld.getAttribute("aria-expanded")).toBe("true");
    expect(t.veld.getAttribute("aria-controls")).toBe(lijst.id);
    const groepen = [...lijst.querySelectorAll('[role="group"]')];
    expect(groepen.map((g) => t.container.querySelector(`#${CSS.escape(g.getAttribute("aria-labelledby")!)}`)?.textContent))
      .toEqual(["Begrippen", "Woorden", "Waarden"]);
    expect(t.opties()).toHaveLength(KEUZES.length);
    // De nummering loopt over de groepen door: de eerste optie van de woorden is de derde.
    expect(t.opties()[2].id).toBe(`${lijst.id}-2`);
    expect(t.opties()[2].getAttribute("data-keuze")).toBe("woord");
  });

  it("de actieve regel staat in aria-activedescendant en volgt ↑/↓, rond", () => {
    const t = opzet();
    t.typ("/");
    const id = (t.container.querySelector('[role="listbox"]') as HTMLElement).id;
    expect(t.veld.getAttribute("aria-activedescendant")).toBe(`${id}-0`);
    expect(t.opties()[0].getAttribute("aria-selected")).toBe("true");
    t.toets("ArrowDown");
    expect(t.veld.getAttribute("aria-activedescendant")).toBe(`${id}-1`);
    t.toets("ArrowUp");
    t.toets("ArrowUp");
    expect(t.veld.getAttribute("aria-activedescendant")).toBe(`${id}-${KEUZES.length - 1}`);
  });

  it("Enter kiest de beste treffer: een begrip wordt een chip, het veld is leeg", () => {
    const t = opzet();
    t.typ("/inv");
    t.toets("Enter");
    expect(t.laatste()).toEqual([{ soort: "begrip", begrip_id: "b2" }]);
    expect(t.chips()).toEqual(["invorderingsrente"]);
    expect(t.veld.value).toBe("");
    expect(t.opties()).toHaveLength(0);
  });

  it("een woord: Enter bewaart zijn code, de chip toont zijn label", () => {
    const t = opzet();
    t.typ("/kleiner");
    t.toets("Enter");
    expect(t.laatste()).toEqual([{ soort: "woord", woord: "kleiner_dan" }]);
    expect(t.chips()).toEqual(["kleiner dan"]);
  });

  it("/ midden in de regel: wat ervoor stond blijft staan, de keuze wordt een term", () => {
    const t = opzet([{ soort: "begrip", begrip_id: "b1" }]);
    t.typ("abc /min");
    t.toets("Enter");
    expect(t.laatste()).toEqual([{ soort: "begrip", begrip_id: "b1" }, { soort: "woord", woord: "min" }]);
    expect(t.veld.value).toBe("abc");
  });

  it("een klik kiest; mousedown houdt de focus in het veld; de muis wijst aan", () => {
    const t = opzet();
    t.typ("/");
    const plus = t.opties().find((o) => o.textContent?.startsWith("plus"))!;
    const md = new MouseEvent("mousedown", { bubbles: true, cancelable: true });
    plus.dispatchEvent(md);
    expect(md.defaultPrevented).toBe(true);
    fireEvent.mouseEnter(plus);
    expect(plus.getAttribute("aria-selected")).toBe("true");
    fireEvent.click(plus);
    expect(t.laatste()).toEqual([{ soort: "woord", woord: "plus" }]);
  });

  it("Escape sluit het menu tot de tekst verandert, en laat de toets anders door", () => {
    const t = opzet();
    t.typ("/");
    const esc = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
    fireEvent(t.veld, esc);
    expect(esc.defaultPrevented).toBe(true);
    expect(t.opties()).toHaveLength(0);
    expect(t.veld.getAttribute("role")).toBeNull();
    t.typ("/m");
    expect(t.opties().length).toBeGreaterThan(0);
  });

  it("niets past: het menu zegt het, en Enter maakt geen term", () => {
    const t = opzet();
    t.typ("/xyz");
    expect(t.container.querySelector("[data-geen-keuze]")).not.toBeNull();
    expect(t.veld.getAttribute("aria-activedescendant")).toBeNull();
    t.toets("Enter");
    expect(t.gezien).not.toHaveBeenCalled();
    expect(t.container.querySelector("[data-term-hint]")).not.toBeNull();
  });

  it("Tab is niet van het menu: de focus mag door", () => {
    const t = opzet();
    t.typ("/");
    const tab = new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true });
    fireEvent(t.veld, tab);
    expect(tab.defaultPrevented).toBe(false);
    expect(t.gezien).not.toHaveBeenCalled();
  });

  it("tijdens een IME-compositie kiest Enter niets", () => {
    const t = opzet();
    t.typ("/min");
    t.toets("Enter", { isComposing: true });
    expect(t.gezien).not.toHaveBeenCalled();
  });
});

describe("TermInvoer: waarden en vrije tekst", () => {
  it("een getypte waarde met Enter wordt een waarde, ook zonder /", () => {
    const t = opzet();
    t.typ("6 weken");
    t.toets("Enter");
    expect(t.laatste()).toEqual([{ soort: "waarde", waarde: "6 weken" }]);
    expect(t.chips()).toEqual(["6 weken"]);
    expect(t.veld.value).toBe("");
  });

  it("na / staat de getypte waarde bovenaan de waarden, als beste treffer", () => {
    const t = opzet();
    t.typ("/12");
    const actief = t.opties().find((o) => o.getAttribute("aria-selected") === "true")!;
    expect(actief.textContent).toContain("12");
    expect(actief.getAttribute("data-keuze")).toBe("waarde");
    t.toets("Enter");
    expect(t.laatste()).toEqual([{ soort: "waarde", waarde: "12" }]);
  });

  it("vrije tekst wordt nooit een term: Enter geeft de uitleg en laat de tekst staan", () => {
    const t = opzet();
    t.typ("de belastingschuld");
    t.toets("Enter");
    expect(t.gezien).not.toHaveBeenCalled();
    expect(t.veld.value).toBe("de belastingschuld");
    expect(t.veld.getAttribute("aria-describedby")).toBeTruthy();
    // De uitleg verdwijnt zodra je verder typt.
    t.typ("de belasting");
    expect(t.container.querySelector("[data-term-hint]")).toBeNull();
  });

  it("Enter in een leeg veld doet niets", () => {
    const t = opzet();
    t.toets("Enter");
    expect(t.gezien).not.toHaveBeenCalled();
    expect(t.container.querySelector("[data-term-hint]")).toBeNull();
  });
});

describe("TermInvoer: chips verwijderen", () => {
  const reeks: Term[] = [{ soort: "begrip", begrip_id: "b1" }, { soort: "woord", woord: "min" }, { soort: "waarde", waarde: "12" }];

  it("de chips tonen de naam; een onbekend begrip heet zo", () => {
    const t = opzet([...reeks, { soort: "begrip", begrip_id: "weg" }]);
    expect(t.chips()).toEqual(["belastingschuld", "min", "12", "onbekend begrip"]);
    expect([...t.container.querySelectorAll("[data-term]")].map((c) => c.getAttribute("data-term")))
      .toEqual(["begrip", "woord", "waarde", "begrip"]);
  });

  it("Backspace in een leeg veld verwijdert de laatste chip, met tekst niet", () => {
    const t = opzet(reeks);
    t.toets("Backspace");
    expect(t.laatste()).toEqual(reeks.slice(0, 2));
    t.typ("x");
    t.gezien.mockClear();
    t.toets("Backspace");
    expect(t.gezien).not.toHaveBeenCalled();
  });

  it("het kruisje verwijdert precies die chip en heeft een naam", () => {
    const t = opzet(reeks);
    const verwijder = t.container.querySelectorAll("[data-term-verwijder]")[1] as HTMLButtonElement;
    expect(verwijder.getAttribute("aria-label")).toBe("min verwijderen");
    fireEvent.click(verwijder);
    expect(t.laatste()).toEqual([reeks[0], reeks[2]]);
  });

  it("uitgeschakeld: geen menu en geen kruisjes", () => {
    const t = opzet(reeks, { uitgeschakeld: true });
    expect(t.veld.disabled).toBe(true);
    t.typ("/");
    expect(t.opties()).toHaveLength(0);
    expect((t.container.querySelector("[data-term-verwijder]") as HTMLButtonElement).disabled).toBe(true);
  });
});
