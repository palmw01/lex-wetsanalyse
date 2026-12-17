// @vitest-environment happy-dom
//
// `VolgordeInvoer` met een maximum (codereview dec 2026, FC11): de hele lijst gaat erin, en bij het maximum staat
// *Nog een …* uit, in plaats van een gesneden lijst die bij de volgende wijziging de rest wist.
import { cleanup, fireEvent, render } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { VolgordeInvoer, nieuweSleutel, type VolgordeRegel } from "./VolgordeInvoer";

afterEach(() => cleanup());

const regels = (n: number): VolgordeRegel[] => Array.from({ length: n }, (_, i) => ({ sleutel: nieuweSleutel(), tekst: `stap ${i + 1}` }));
const erbij = (c: HTMLElement) => c.querySelector("[data-volgorde-erbij]") as HTMLButtonElement;

describe("VolgordeInvoer met max", () => {
  it("onder het maximum voegt Nog een … een regel toe", () => {
    const onWijzig = vi.fn();
    const { container } = render(h(VolgordeInvoer, {
      regels: regels(2), onWijzig, nieuw: () => ({ sleutel: nieuweSleutel(), tekst: "" }), wat: "stap", label: (i: number) => `Stap ${i + 1}`, max: 3,
    }));
    expect(erbij(container).disabled).toBe(false);
    fireEvent.click(erbij(container));
    expect(onWijzig.mock.calls[0][0]).toHaveLength(3);
  });

  it("bij het maximum staat Nog een … uit, met de reden", () => {
    const { container } = render(h(VolgordeInvoer, {
      regels: regels(3), onWijzig: vi.fn(), nieuw: () => ({ sleutel: nieuweSleutel(), tekst: "" }), wat: "stap", label: (i: number) => `Stap ${i + 1}`, max: 3,
    }));
    expect(erbij(container).disabled).toBe(true);
    expect(erbij(container).title).toBe("Hoogstens 3");
    expect(container.querySelectorAll("[data-volgorde-regel]")).toHaveLength(3);
  });
});
