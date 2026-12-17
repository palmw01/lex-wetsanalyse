// @vitest-environment happy-dom
//
// `useComboKeuze`: de toetsen van elke combobox (het `/`-menu van de werkplek, `TermInvoer`). Wat `TermInvoer.dom.test.ts`
// niet raakt: Tab vult aan, Shift+Tab en Shift+Enter blijven van het veld, een dichte lijst laat alles door, en de
// beste regel als begin.
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { comboboxAria, useComboKeuze, type ToetsGebeurtenis } from "./useComboKeuze";

afterEach(() => cleanup());

const toets = (key: string, extra: Partial<ToetsGebeurtenis> & { isComposing?: boolean } = {}) => ({
  key, shiftKey: extra.shiftKey ?? false, nativeEvent: { isComposing: extra.isComposing ?? false },
  preventDefault: vi.fn(), stopPropagation: vi.fn(),
});

describe("useComboKeuze", () => {
  it("zonder eigen keuze is de beste regel actief, begrensd op de lijst", () => {
    const { result } = renderHook(() => useComboKeuze());
    expect(result.current.actief(0)).toBe(-1);
    expect(result.current.actief(3)).toBe(0);
    expect(result.current.actief(3, 2)).toBe(2);
    expect(result.current.actief(3, 9)).toBe(2);
    expect(result.current.actief(3, -1)).toBe(0);
    act(() => result.current.zetActief(5));
    expect(result.current.actief(3)).toBe(2);
    act(() => result.current.herstel());
    expect(result.current.actief(3, 1)).toBe(1);
  });

  it("Tab vult aan met onAanvul; zonder onAanvul, of met Shift, is Tab van het veld", () => {
    const { result } = renderHook(() => useComboKeuze());
    const onAanvul = vi.fn();
    const onKies = vi.fn();
    const tab = toets("Tab");
    expect(result.current.opToets(tab, ["a", "b"], { onKies, onAanvul, beste: 1 })).toBe(true);
    expect(tab.preventDefault).toHaveBeenCalled();
    expect(onAanvul).toHaveBeenCalledWith("b");
    expect(result.current.opToets(toets("Tab"), ["a"], { onKies })).toBe(false);
    expect(result.current.opToets(toets("Tab", { shiftKey: true }), ["a"], { onKies, onAanvul })).toBe(false);
    expect(result.current.opToets(toets("Enter", { shiftKey: true }), ["a"], { onKies })).toBe(false);
    expect(onKies).not.toHaveBeenCalled();
  });

  it("een dichte lijst of een compositie laat elke toets door", () => {
    const { result } = renderHook(() => useComboKeuze());
    const onKies = vi.fn();
    expect(result.current.opToets(toets("Enter"), null, { onKies })).toBe(false);
    expect(result.current.opToets(toets("Escape"), null, { onKies })).toBe(false);
    expect(result.current.opToets(toets("Enter", { isComposing: true }), ["a"], { onKies })).toBe(false);
    expect(onKies).not.toHaveBeenCalled();
  });

  it("een lege lijst: ↑/↓ en Enter zijn van het veld, Escape sluit", () => {
    const { result } = renderHook(() => useComboKeuze());
    expect(result.current.opToets(toets("ArrowDown"), [], { onKies: vi.fn() })).toBe(false);
    expect(result.current.opToets(toets("Enter"), [], { onKies: vi.fn() })).toBe(false);
    const esc = toets("Escape");
    act(() => { expect(result.current.opToets(esc, [], { onKies: vi.fn() })).toBe(true); });
    expect(esc.stopPropagation).toHaveBeenCalled();
    expect(result.current.dicht).toBe(true);
    act(() => result.current.herstel());
    expect(result.current.dicht).toBe(false);
  });

  it("↓ gaat vanaf de beste regel verder", () => {
    const { result } = renderHook(() => useComboKeuze());
    act(() => { result.current.opToets(toets("ArrowDown"), ["a", "b", "c"], { onKies: vi.fn(), beste: 1 }); });
    expect(result.current.actief(3, 1)).toBe(2);
  });

  it("de ARIA van het veld: alleen een combobox zolang de lijst open is", () => {
    expect(comboboxAria(true, "l", 2)).toEqual({ role: "combobox", "aria-autocomplete": "list", "aria-expanded": true,
      "aria-controls": "l", "aria-activedescendant": "l-2" });
    expect(comboboxAria(false, "l", -1)).toEqual({ role: undefined, "aria-autocomplete": undefined, "aria-expanded": undefined,
      "aria-controls": undefined, "aria-activedescendant": undefined });
  });
});
