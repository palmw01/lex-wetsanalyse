// @vitest-environment happy-dom
//
// De tab Markeringen van de afleidingsregels (17 dec 2026): de afleidingsregel-markeringen waarop nog geen regel rust,
// per term, met een link naar de markering.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DekkingElement } from "@/lib/types";

const api = vi.hoisted(() => ({ haalDekking: vi.fn(), lijstRegels: vi.fn(), haalRegelKeten: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { RegelMarkeringen } from "./RegelMarkeringen";

const el = (id: string, tekst: string, klasse: string, extra: Partial<DekkingElement> = {}): DekkingElement => ({
  element_id: id, tekst, klasse, rol: "analyseren", stand: "te_verwerken", begrippen: [], buiten_behandeling: null,
  nieuw_sinds_run: false, ...extra,
});
const dekking = (elementen: DekkingElement[], volledig = true) => ({ werkgebied_id: "wg1", totaal: elementen.length,
  nieuw_sinds_run: 0, laatste_run: null, volledig, totalen: {}, elementen });

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.haalRegelKeten.mockResolvedValue(null);
  api.lijstRegels.mockResolvedValue([
    { id: "r1", status: "concept", dragers: [{ element_id: "a1" }] },
    { id: "r2", status: "afgewezen", dragers: [{ element_id: "a2" }] },
  ]);
});
afterEach(() => cleanup());

describe("afleidingsregels zonder regel", () => {
  it("toont alleen de afleidingsregels waarop geen geldende regel rust, met een link naar de markering", async () => {
    api.haalDekking.mockResolvedValue(dekking([
      el("a1", "invorderbaar zes weken na de dagtekening", "Afleidingsregel"),
      el("a2", "eerste termijn vervalt aan het eind van de maand", "Afleidingsregel"),
      el("a3", "nog niet beoordeeld", "Afleidingsregel", { beoordeeld: false }),
      el("t1", "de termijn", "Tijdsaanduiding"),
    ]));
    const { container } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(container.querySelector("[data-regel-markeringen]")).toBeTruthy());
    const rijen = [...container.querySelectorAll("[data-term-rij]")];
    expect(rijen.map((r) => r.getAttribute("data-term-rij"))).toEqual(["regels:eerste termijn vervalt aan het eind van de maand"]);
    expect(container.querySelector("[data-term-rij] input[type=checkbox]")).toBeNull();
    fireEvent.click(container.querySelector("[data-term-rij] button[aria-expanded]")!);
    const link = screen.getByRole("link", { name: "Open de markering" });
    expect(link.getAttribute("href")).toContain("/annotaties/element/a2");
  });

  it("zegt het als op elke afleidingsregel een regel rust, en waarschuwt bij een onvolledige dekking", async () => {
    api.haalDekking.mockResolvedValue(dekking([el("a1", "x", "Afleidingsregel")], false));
    render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    expect(await screen.findByText("Op elke akkoord bevonden afleidingsregel rust een regel.")).toBeTruthy();
    expect(screen.getByText(/Niet elke bron kon worden gelezen/)).toBeTruthy();
  });

  it("een laadfout zegt het en laadt opnieuw", async () => {
    api.haalDekking.mockRejectedValueOnce(new Error("x")).mockResolvedValue(dekking([]));
    render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByRole("button", { name: /Opnieuw proberen/ }));
    expect(await screen.findByText("Op elke akkoord bevonden afleidingsregel rust een regel.")).toBeTruthy();
  });
});
