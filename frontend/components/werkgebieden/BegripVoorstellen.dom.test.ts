// @vitest-environment happy-dom
//
// De voorstellen van Lex naast het gesprek (`BegripVoorstellen`, het artefact Begrippen): de regel over de laatste ronde,
// de termen met open voorstellen, de losse twijfelvragen, de relaties ter informatie, de strook bij een oudere ronde en de
// alleen-lezen opname. Het kader van de werkgebiedpagina gebruikt dit paneel niet meer (16 dec 2026), dus het heeft hier
// zijn eigen test.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Betekenisgroep, GroepenAntwoord } from "@/lib/types";

const api = vi.hoisted(() => ({
  haalGroepen: vi.fn(), haalLaatsteBegrippenRun: vi.fn(), beantwoordVraag: vi.fn(), akkoordGroep: vi.fn(),
}));
const push = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
vi.mock("@/lib/uiSpoor", () => ({ metSpoor: (_n: string, f: () => unknown) => f() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: vi.fn(), refresh: vi.fn() }) }));

import { BegripVoorstellen, rondeMelding } from "./BegripVoorstellen";

const lid = (id: string, tekst = id) => ({ element_id: id, tekst, jas_klasse: "Rechtssubject", review_status: "voorgesteld",
  bron_iri: "urn:x", vindplaats: "Artikel 9 · Lid 1" });
const groep = (id: string, naam: string, over: Partial<Betekenisgroep> = {}): Betekenisgroep => ({
  id, aandacht: "geel", voorstel: { naam }, uitleg: [], conflicten: [], besluit: "open", reden: "", begrip_id: null,
  besloten_door: null, leden: [lid(`${id}1`)], lijkt_op: [{ id: "b9", naam: "dag", generiek: true }], ...over,
} as unknown as Betekenisgroep);
const RUN = {
  id: "r2", werkgebied_id: "wg1", manifest_id: "m", status: "mislukt", reden: "time-out",
  overgeslagen: [{ element_id: "x1", tekst: "de dag", reden: "geen term" }], aantal_formuleringen: 3,
  uitkomst: { groep_ids: ["G1"], meting: {},
    relaties: [{ kandidaat_id: "R1", van: "p1", naar: "p2", hypothese: "specialisatie", aandacht: "geel" }],
    vragen: [{ kandidaat_id: "V1", van: "p1", naar: "p2", regel: "r", uitleg: [] }] },
  vragen_besluiten: {}, gestart_door: "a", gestart: "2026-12-15", gewijzigd: "2026-12-15",
};
const DATA = {
  run: RUN, groepen: [groep("G1", "ontvanger")], verdieping: { op: "2026-12-15" },
  passages: { p1: lid("p1", "de termijn"), p2: lid("p2", "het tijdvak") },
} as unknown as GroepenAntwoord;

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  push.mockReset();
  api.haalGroepen.mockResolvedValue(DATA);
  api.haalLaatsteBegrippenRun.mockResolvedValue({ ...RUN, id: "r3", verouderd: true });
});
afterEach(() => cleanup());

const paneel = (props: Record<string, unknown> = {}) => render(h(BegripVoorstellen, { id: "wg1", ...props }));

describe("BegripVoorstellen", () => {
  it("toont de ronde, de termen, de twijfelvraag, de relaties en de strook bij een oudere ronde", async () => {
    paneel({ runId: "r2", boven: [h("li", { key: "b" }, "herbeoordelen")] });
    await screen.findByText(/mislukt: time-out/);
    expect(document.querySelector("[data-verouderd]")).toBeTruthy();
    expect(screen.getByText(/Dit gesprek wijst naar een eerdere ronde/)).toBeTruthy();
    expect(screen.getByText(/Lex dacht mee op/)).toBeTruthy();
    expect(screen.getByText(/1 passage niet meegenomen/)).toBeTruthy();
    expect(document.querySelector("[data-term]")).toBeTruthy();
    expect(screen.getByText("lijkt op dag (generiek)")).toBeTruthy();
    expect(screen.getByText(/Losse twijfelvragen \(1\)/)).toBeTruthy();
    expect(screen.getByText(/Relaties \(1\)/)).toBeTruthy();
  });

  it("beantwoordt een twijfelvraag apart en meldt een fout", async () => {
    api.beantwoordVraag.mockRejectedValueOnce({ status: 409, detail: "Al besloten." });
    paneel();
    fireEvent.click(await screen.findByRole("button", { name: /Apart/ }));
    await screen.findByText(/Al besloten/);
    api.beantwoordVraag.mockResolvedValueOnce({});
    fireEvent.click(screen.getByRole("button", { name: /Apart/ }));
    await waitFor(() => expect(api.beantwoordVraag).toHaveBeenCalledTimes(2));
    expect(api.beantwoordVraag).toHaveBeenLastCalledWith("wg1", "r2", "V1", "apart");
  });

  it("zonder ronde vraagt het om voorstellen; een fout bij laden staat in een melding", async () => {
    api.haalGroepen.mockResolvedValueOnce({ run: null, groepen: [], passages: {} });
    api.haalLaatsteBegrippenRun.mockRejectedValueOnce(new Error("weg"));
    paneel();
    await screen.findByText(/Vraag Lex in het gesprek om begrippen voor te stellen/);
    cleanup();
    api.haalGroepen.mockRejectedValueOnce({ status: 500, detail: "Stuk." });
    paneel();
    await screen.findByText(/Stuk/);
  });

  it("alle voorstellen beoordeeld; een opname haalt niets op en beslist niets", async () => {
    const beoordeeld = { ...DATA, run: { ...RUN, status: "klaar", uitkomst: { ...RUN.uitkomst, vragen: [], relaties: [] } },
      groepen: [groep("G1", "ontvanger", { besluit: "overgenomen" })] } as unknown as GroepenAntwoord;
    api.haalGroepen.mockResolvedValueOnce(beoordeeld);
    api.haalLaatsteBegrippenRun.mockResolvedValueOnce(null);
    paneel();
    await screen.findByText(/Alle voorstellen van deze ronde zijn beoordeeld/);
    cleanup();
    api.haalGroepen.mockClear();
    paneel({ opname: DATA });
    expect(document.querySelector("[data-alleen-lezen]")).toBeTruthy();
    expect(api.haalGroepen).not.toHaveBeenCalled();
    expect(screen.queryByText(/Losse twijfelvragen/)).toBeNull();
  });
});

describe("rondeMelding", () => {
  it("zegt alleen iets bij een mislukte of verouderde ronde", () => {
    expect(rondeMelding({ data: null, laatste: null })).toBeNull();
    expect(rondeMelding({ data: DATA, laatste: null })).toMatch(/mislukte \(time-out\)/);
    expect(rondeMelding({ data: null, laatste: { ...RUN, reden: "" } as never })).toMatch(/mislukte\. Vraag/);
    expect(rondeMelding({ data: null, laatste: { ...RUN, status: "klaar", verouderd: true } as never })).toMatch(/oudere stand/);
    expect(rondeMelding({ data: null, laatste: { ...RUN, status: "klaar", verouderd: false } as never })).toBeNull();
  });
});
