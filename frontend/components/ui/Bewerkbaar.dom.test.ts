// @vitest-environment happy-dom
//
// Review F4 (18 dec 2026): een open blok mag een wijziging van een ander nooit stil overschrijven. `useBewerken` onthoudt
// de stand waarop het blok openging; verandert `begin` terwijl het open staat (een herlaadbeurt, een 412 die de
// nieuwste stand laadt), dan is er een conflict: opslaan staat uit tot de jurist kiest tussen hun stand en de zijne.
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useBewerken } from "./Bewerkbaar";

afterEach(cleanup);

function opzet(opslaan = vi.fn(async () => undefined)) {
  const hook = renderHook(({ begin }) => useBewerken({ begin, opslaan }), { initialProps: { begin: { uitleg: "oud" } } });
  return { ...hook, opslaan };
}

describe("useBewerken: een wijziging van een ander", () => {
  it("geeft geen conflict zolang de stand gelijk blijft", () => {
    const { result, rerender } = opzet();
    act(() => result.current.start());
    rerender({ begin: { uitleg: "oud" } });
    expect(result.current.conflict).toBeNull();
  });

  it("meldt een conflict met beide standen en slaat dan niet op", async () => {
    const { result, rerender, opslaan } = opzet();
    act(() => result.current.start());
    act(() => result.current.zet({ uitleg: "mijn tekst" }));
    rerender({ begin: { uitleg: "van een ander" } });
    expect(result.current.conflict?.verschil).toEqual([{ veld: "uitleg", hun: "van een ander", jouw: "mijn tekst" }]);
    expect(result.current.magOpslaan).toBe(false);
    await act(() => result.current.slaOp());
    expect(opslaan).not.toHaveBeenCalled();
    expect(result.current.open).toBe(true);
  });

  it("hun stand nemen zet het concept op de nieuwe stand", () => {
    const { result, rerender } = opzet();
    act(() => result.current.start());
    act(() => result.current.zet({ uitleg: "mijn tekst" }));
    rerender({ begin: { uitleg: "van een ander" } });
    act(() => result.current.conflict!.neemHunne());
    expect(result.current.conflict).toBeNull();
    expect(result.current.concept).toEqual({ uitleg: "van een ander" });
  });

  it("de eigen stand houden is een bewuste keuze; daarna kan opslaan weer", async () => {
    const { result, rerender, opslaan } = opzet();
    act(() => result.current.start());
    act(() => result.current.zet({ uitleg: "mijn tekst" }));
    rerender({ begin: { uitleg: "van een ander" } });
    act(() => result.current.conflict!.houdMijne());
    expect(result.current.conflict).toBeNull();
    expect(result.current.magOpslaan).toBe(true);
    await act(() => result.current.slaOp());
    expect(opslaan).toHaveBeenCalledWith({ uitleg: "mijn tekst" });
  });

  it("de eigen bewaring zelf is geen conflict", async () => {
    let zetBegin: (b: { uitleg: string }) => void = () => undefined;
    const opslaan = vi.fn(async (c: { uitleg: string }) => { zetBegin(c); });
    const { result, rerender } = renderHook(({ begin }) => useBewerken({ begin, opslaan }), { initialProps: { begin: { uitleg: "oud" } } });
    zetBegin = (b) => rerender({ begin: b });
    act(() => result.current.start());
    act(() => result.current.zet({ uitleg: "nieuw" }));
    await act(() => result.current.slaOp());
    expect(result.current.open).toBe(false);
    expect(result.current.conflict).toBeNull();
  });
});
