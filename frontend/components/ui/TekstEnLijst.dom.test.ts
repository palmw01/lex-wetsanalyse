// @vitest-environment happy-dom
//
// Tekst en lijst met een venster onder de tekst (vraag gebruiker 17 dec 2026): de wettekst en *Over deze bepaling* zijn
// twee vensters, en de verdeling ertussen sleep je, net als die tussen tekst en lijst. Een klik zonder slepen verschuift
// niets, zodat een dubbelklik de standaard terugzet.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AANDEEL_STANDAARD, ONDER_STANDAARD, OPSLAG_AANDEEL, OPSLAG_ONDER } from "@/lib/tekstEnLijst";

import { TekstEnLijst } from "./TekstEnLijst";

const vlak = (rect: Partial<DOMRect>) => ({ left: 0, top: 0, width: 0, height: 0, right: 0, bottom: 0, x: 0, y: 0, ...rect }) as DOMRect;

function teken(onder = true) {
  render(h(TekstEnLijst, {
    tekst: h("p", null, "de wettekst"),
    onderTekst: onder ? h("p", null, "over deze bepaling") : undefined,
    lijst: h("p", null, "de lijst"),
  }));
}

const onderScheiding = () => screen.getByRole("separator", { name: "Verdeling tussen tekst en informatie" });
const tekstScheiding = () => screen.getByRole("separator", { name: "Verdeling tussen tekst en lijst" });
const waarde = (el: HTMLElement) => Number(el.getAttribute("aria-valuenow"));

/** Een gebaar met de wijzer: neer, bewegen naar elke positie, los op de laatste. */
function sleep(el: HTMLElement, as: "x" | "y", van: number, naar: number[]) {
  const punt = (p: number) => (as === "x" ? { clientX: p, clientY: 0 } : { clientX: 0, clientY: p });
  fireEvent.pointerDown(el, { button: 0, pointerId: 1, ...punt(van) });
  for (const p of naar) fireEvent.pointerMove(el, { pointerId: 1, ...punt(p) });
  fireEvent.pointerUp(el, { pointerId: 1, ...punt(naar.at(-1) ?? van) });
}

beforeEach(() => {
  localStorage.clear();
  HTMLElement.prototype.setPointerCapture = vi.fn();
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    if (this.hasAttribute("data-gedeeld")) return vlak({ top: 100, height: 1000, bottom: 1100 });
    if (this.hasAttribute("data-tekst-en-lijst")) return vlak({ left: 0, width: 1000, right: 1000 });
    return vlak({});
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("het venster onder de tekst", () => {
  it("staat er alleen als er iets onder de tekst hoort, met een horizontale scheiding", () => {
    teken(false);
    expect(screen.queryByRole("separator", { name: "Verdeling tussen tekst en informatie" })).toBeNull();
    cleanup();
    teken();
    expect(onderScheiding().getAttribute("aria-orientation")).toBe("horizontal");
    expect(onderScheiding().className).toContain("cursor-row-resize");
    expect(tekstScheiding().getAttribute("aria-orientation")).toBe("vertical");
    expect(waarde(onderScheiding())).toBe(ONDER_STANDAARD);
  });

  it("↑ en ↓ verschuiven en bewaren; een andere toets doet niets; dubbelklik zet de standaard terug", () => {
    teken();
    const s = onderScheiding();
    fireEvent.keyDown(s, { key: "ArrowUp" });
    expect(waarde(s)).toBe(ONDER_STANDAARD + 2);
    expect(JSON.parse(localStorage.getItem(OPSLAG_ONDER) ?? "null")).toBe(ONDER_STANDAARD + 2);
    fireEvent.keyDown(s, { key: "a" });
    expect(waarde(s)).toBe(ONDER_STANDAARD + 2);
    fireEvent.doubleClick(s);
    expect(waarde(s)).toBe(ONDER_STANDAARD);
    expect(localStorage.getItem(OPSLAG_ONDER)).toBeNull();
  });

  it("slepen zet het deel uit de positie van de wijzer en bewaart het bij loslaten", () => {
    teken();
    const s = onderScheiding();
    // Kolom van 100 tot 1100: op y = 700 is het venster eronder 40%.
    sleep(s, "y", 750, [745, 700]);
    expect(waarde(s)).toBe(40);
    expect(JSON.parse(localStorage.getItem(OPSLAG_ONDER) ?? "null")).toBe(40);
  });

  it("leest een bewaard deel terug", () => {
    localStorage.setItem(OPSLAG_ONDER, "50");
    teken();
    expect(waarde(onderScheiding())).toBe(50);
  });
});

describe("een klik zonder slepen", () => {
  it("verschuift de scheiding niet en bewaart niets", () => {
    teken();
    const s = tekstScheiding();
    sleep(s, "x", 500, [501]);
    expect(waarde(s)).toBe(AANDEEL_STANDAARD);
    expect(localStorage.getItem(OPSLAG_AANDEEL)).toBeNull();
  });

  it("een echte sleep tussen tekst en lijst telt wel", () => {
    teken();
    const s = tekstScheiding();
    sleep(s, "x", 570, [560, 470]);
    expect(waarde(s)).toBe(47);
  });

  it("een afgebroken sleep (pointercancel) zet de waarde van vóór het slepen terug en bewaart niets (FC13)", () => {
    teken();
    const s = tekstScheiding();
    fireEvent.pointerDown(s, { button: 0, pointerId: 1, clientX: 570, clientY: 0 });
    fireEvent.pointerMove(s, { pointerId: 1, clientX: 470, clientY: 0 });
    expect(waarde(s)).toBe(47);
    fireEvent.pointerCancel(s, { pointerId: 1, clientX: 300, clientY: 0 });
    expect(waarde(s)).toBe(AANDEEL_STANDAARD);
    expect(localStorage.getItem(OPSLAG_AANDEEL)).toBeNull();
    expect(s.className).not.toContain("bg-lint/30");
    // De luisteraars zijn weg: verder bewegen doet niets meer.
    fireEvent.pointerMove(s, { pointerId: 1, clientX: 400, clientY: 0 });
    expect(waarde(s)).toBe(AANDEEL_STANDAARD);
  });

  it("afgebroken zonder te bewegen verandert niets", () => {
    localStorage.setItem(OPSLAG_ONDER, "50");
    teken();
    const s = onderScheiding();
    fireEvent.pointerDown(s, { button: 0, pointerId: 1, clientX: 0, clientY: 600 });
    fireEvent.pointerCancel(s, { pointerId: 1, clientX: 0, clientY: 900 });
    expect(waarde(s)).toBe(50);
    expect(localStorage.getItem(OPSLAG_ONDER)).toBe("50");
  });

  it("een andere knop dan de linker begint geen sleep", () => {
    teken();
    const s = tekstScheiding();
    fireEvent.pointerDown(s, { button: 2, pointerId: 1, clientX: 500 });
    expect(HTMLElement.prototype.setPointerCapture).not.toHaveBeenCalled();
  });
});
