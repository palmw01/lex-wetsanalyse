// @vitest-environment happy-dom
//
// De begripregel op de reviewkaart (plan annotaties-en-begrippen-scheiden A5).
import { cleanup, render, renderHook, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DekkingElement } from "@/lib/types";

const api = vi.hoisted(() => ({ haalDekking: vi.fn() }));
vi.mock("@/lib/api", () => api);

import { BegripRegel, useDekkingPerElement } from "./BegripRegel";

const el = (extra: Partial<DekkingElement> = {}): DekkingElement => ({ element_id: "e", tekst: "de ontvanger",
  klasse: "Rechtssubject", rol: "analyseren", stand: "te_verwerken", begrippen: [], buiten_behandeling: null,
  nieuw_sinds_run: false, ...extra });
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("BegripRegel", () => {
  it("noemt het begrip als link naar de begrippagina", () => {
    render(h(BegripRegel, { werkgebiedId: "wg", element: el({ stand: "gekoppeld",
      begrippen: [{ begrip_id: "b1", naam: "Ontvanger", rol: "duiding" }] }) }));
    expect(screen.getByText(/^Begrip:/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Ontvanger" }).getAttribute("href")).toBe("/werkgebieden/wg/begrippen/b1");
  });

  it("meer begrippen, en een waarde zegt dat", () => {
    render(h(BegripRegel, { werkgebiedId: "wg", element: el({ stand: "gekoppeld", begrippen: [
      { begrip_id: "b1", naam: "Termijn", rol: "duiding" }, { begrip_id: "b2", naam: "Duur", rol: "waarde" }] }) }));
    expect(document.querySelector("[data-begrip-regel]")!.textContent).toBe("Begrippen: Termijn, Duur (als waarde)");
  });

  it("nog zonder begrip linkt naar de tab Markeringen van het kader", () => {
    render(h(BegripRegel, { werkgebiedId: "wg", element: el() }));
    expect(screen.getByRole("link", { name: "Nog zonder begrip" }).getAttribute("href")).toBe("/werkgebieden/wg/artefacten/begrippen?deel=markeringen");
  });

  it("geen begrip, bij de drager en in een voorstel zeggen het, met een link naar de begrippen", () => {
    const { rerender } = render(h(BegripRegel, { werkgebiedId: "wg", element: el({ stand: "buiten_behandeling",
      buiten_behandeling: { reden: "Alleen een voorzetsel.", door: "j", op: "x" } }) }));
    expect(document.querySelector("[data-begrip-regel=geen]")!.textContent).toContain("Geen begrip: Alleen een voorzetsel.");
    rerender(h(BegripRegel, { werkgebiedId: "wg", element: el({ stand: "bij_drager" }) }));
    expect(document.querySelector("[data-begrip-regel=drager]")).toBeTruthy();
    rerender(h(BegripRegel, { werkgebiedId: "wg", element: el({ stand: "voorstel" }) }));
    expect(screen.getByRole("link", { name: "Naar de begrippen" })).toBeTruthy();
  });

  it("buiten het werkgebied staat er niets", () => {
    const { container } = render(h(BegripRegel, { werkgebiedId: "wg", element: undefined }));
    expect(container.innerHTML).toBe("");
  });
});

describe("useDekkingPerElement", () => {
  it("haalt de dekking van het werkgebied, en zonder werkgebied niets", async () => {
    api.haalDekking.mockResolvedValue({ elementen: [el()] });
    const { result } = renderHook(() => useDekkingPerElement("wg"));
    await waitFor(() => expect(result.current?.get("e")?.tekst).toBe("de ontvanger"));
    const zonder = renderHook(() => useDekkingPerElement(undefined));
    expect(zonder.result.current).toBeNull();
    expect(api.haalDekking).toHaveBeenCalledTimes(1);
  });

  it("faalt stil", async () => {
    api.haalDekking.mockRejectedValue(new Error("weg"));
    const { result } = renderHook(() => useDekkingPerElement("wg"));
    await waitFor(() => expect(api.haalDekking).toHaveBeenCalled());
    expect(result.current).toBeNull();
  });
});
