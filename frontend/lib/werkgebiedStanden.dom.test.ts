// @vitest-environment happy-dom
//
// Twee hooks die een stand naast het eigenlijke object laden en stil falen: `useWerkgebiedStand` (de tellers en kaarten
// van een werkgebied, opnieuw bij een revisie, een navigatie of terugkomst) en `useDelegatieStanden` (de stand van de
// deelgesprekken in de sidebar, opnieuw als een delegatie verandert).
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { GesprekSamenvatting, Werkgebied } from "@/lib/types";

const nav = vi.hoisted(() => ({ pad: "/werkgebieden/wg1" }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.pad }));
const api = vi.hoisted(() => ({
  lijstGesprekken: vi.fn(),
  lijstBegrippen: vi.fn(),
  haalGroepenTelling: vi.fn(),
  haalKandidaten: vi.fn(),
  lijstRegels: vi.fn(),
  lijstOpenPunten: vi.fn(),
  haalWerkvoorraad: vi.fn(),
  haalDelegaties: vi.fn(),
  luisterNaarDelegaties: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { useDelegatieStanden } from "./useDelegatieStanden";
import { useWerkgebiedStand } from "./useWerkgebiedStand";

const wg = (over: Partial<Werkgebied> = {}) =>
  ({ id: "wg1", revisie: 1, bronnen: [{ id: "b1", rol: "analyseren" }], ...over }) as unknown as Werkgebied;
const werkvoorraad = { selecties: [], eenheden: [], te_annoteren: [] };

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  nav.pad = "/werkgebieden/wg1";
  api.lijstGesprekken.mockResolvedValue([{ id: "g1" }]);
  api.lijstBegrippen.mockResolvedValue({ begrippen: [{ id: "c1" }] });
  api.haalGroepenTelling.mockResolvedValue({ open: 3, geparkeerd: 1 });
  api.haalKandidaten.mockResolvedValue({ kandidaten: [{ id: "k1" }, { id: "k2" }] });
  api.lijstRegels.mockResolvedValue([{ id: "r1" }]);
  api.lijstOpenPunten.mockResolvedValue([{ id: "p1" }]);
  api.haalWerkvoorraad.mockResolvedValue(werkvoorraad);
});
afterEach(() => cleanup());

describe("useWerkgebiedStand", () => {
  it("laadt elk deel los, met alleen de eigen actieve gesprekken", async () => {
    const { result } = renderHook(() => useWerkgebiedStand(wg()));
    await waitFor(() => expect(result.current.regels).toHaveLength(1));
    expect(result.current.gesprekken).toEqual([{ id: "g1" }]);
    expect(result.current.begrippen).toEqual([{ id: "c1" }]);
    await waitFor(() => expect(result.current.teDoen).toBe(3));
    expect(result.current.kandidaten).toHaveLength(2);
    await waitFor(() => expect(result.current.openPunten).toEqual([{ id: "p1" }]));
    expect(api.lijstGesprekken).toHaveBeenCalledWith({ werkgebiedId: "wg1", gearchiveerd: false });
    await waitFor(() => expect(result.current.werkvoorraad).toEqual(werkvoorraad));
  });

  it("een deel dat faalt, geeft geen getal; een rare werkvoorraad ook niet", async () => {
    api.lijstBegrippen.mockRejectedValue(new Error("weg"));
    api.haalGroepenTelling.mockRejectedValue(new Error("weg"));
    api.lijstGesprekken.mockRejectedValue(new Error("weg"));
    api.haalKandidaten.mockRejectedValue(new Error("weg"));
    api.lijstRegels.mockRejectedValue(new Error("weg"));
    api.lijstOpenPunten.mockRejectedValue(new Error("weg"));
    api.haalWerkvoorraad.mockResolvedValue({ kapot: true });
    const { result } = renderHook(() => useWerkgebiedStand(wg()));
    await waitFor(() => expect(api.haalWerkvoorraad).toHaveBeenCalled());
    expect(result.current).toEqual({ gesprekken: null, begrippen: null, teDoen: null, kandidaten: null, regels: null, openPunten: null, werkvoorraad: null });
  });

  it("zonder bronnen of zonder de werkvoorraad vraagt hij de graaf niet", async () => {
    const { result } = renderHook(() => useWerkgebiedStand(wg({ bronnen: [] })));
    await waitFor(() => expect(result.current.gesprekken).not.toBeNull());
    renderHook(() => useWerkgebiedStand(wg(), { werkvoorraad: false }));
    await waitFor(() => expect(api.lijstRegels).toHaveBeenCalledTimes(2));
    expect(api.haalWerkvoorraad).not.toHaveBeenCalled();
    expect(result.current.werkvoorraad).toBeNull();
  });

  it("opnieuw bij een nieuwe revisie, een andere pagina en bij terugkomst; de werkvoorraad alleen bij andere bronnen", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const { rerender } = renderHook((w: Werkgebied) => useWerkgebiedStand(w), { initialProps: wg() });
      await waitFor(() => expect(api.lijstBegrippen).toHaveBeenCalledTimes(1));
      rerender(wg({ revisie: 2 }));
      await waitFor(() => expect(api.lijstBegrippen).toHaveBeenCalledTimes(2));
      expect(api.haalWerkvoorraad).toHaveBeenCalledTimes(1);
      nav.pad = "/werkgebieden/wg1/begrippen";
      rerender(wg({ revisie: 2 }));
      await waitFor(() => expect(api.lijstBegrippen).toHaveBeenCalledTimes(3));
      rerender(wg({ revisie: 2, bronnen: [{ id: "b2", rol: "context" }] as Werkgebied["bronnen"] }));
      await waitFor(() => expect(api.haalWerkvoorraad).toHaveBeenCalledTimes(2));
      vi.advanceTimersByTime(20_000);
      act(() => { window.dispatchEvent(new Event("focus")); });
      await waitFor(() => expect(api.lijstBegrippen).toHaveBeenCalledTimes(4));
      expect(api.haalWerkvoorraad).toHaveBeenCalledTimes(3);
      // Kort daarna nog eens focus: binnen de wachttijd gebeurt niets.
      act(() => { window.dispatchEvent(new Event("focus")); });
      expect(api.lijstBegrippen).toHaveBeenCalledTimes(4);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("useDelegatieStanden", () => {
  const regie = (status: string) => ({ id: "r1", soort: "regie", gesprek_id: "ouder", status, plan: {}, uitkomst: {} });
  const gesprekken: GesprekSamenvatting[] = [
    { id: "ouder", titel: "Regie", aantal_berichten: 2 },
    { id: "kind", titel: "Deelvraag 1", aantal_berichten: 1, ouder_id: "ouder", delegatie_id: "r1" },
  ];

  it("zonder deelgesprekken vraagt hij niets", () => {
    api.luisterNaarDelegaties.mockReturnValue(() => {});
    const { result } = renderHook(() => useDelegatieStanden([gesprekken[0]]));
    expect(result.current).toEqual({});
    expect(api.haalDelegaties).not.toHaveBeenCalled();
  });

  it("geeft per deelgesprek de stand van zijn regie, en leest opnieuw als een delegatie verandert", async () => {
    let opWijziging = () => {};
    const stop = vi.fn();
    api.luisterNaarDelegaties.mockImplementation((f: () => void) => { opWijziging = f; return stop; });
    api.haalDelegaties.mockResolvedValueOnce([regie("loopt")]).mockResolvedValue([regie("wacht")]);
    const { result, unmount } = renderHook(() => useDelegatieStanden(gesprekken));
    await waitFor(() => expect(result.current).toEqual({ kind: "loopt" }));
    expect(api.haalDelegaties).toHaveBeenCalledWith("ouder");
    act(() => opWijziging());
    await waitFor(() => expect(result.current).toEqual({ kind: "gepland" }));
    unmount();
    expect(stop).toHaveBeenCalled();
  });
});
