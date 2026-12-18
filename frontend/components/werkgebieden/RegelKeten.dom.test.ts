// @vitest-environment happy-dom
//
// De afleidingsregels van een werkgebied (ADR-018 §6): op de pagina het kaartje van het regeloverzicht in de volgorde van
// de keten (16 dec 2026), naast het gesprek een rij die in hetzelfde paneel opent.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Regel, RegelKeten as Keten } from "@/lib/regels";

const api = vi.hoisted(() => ({ lijstRegels: vi.fn(), haalRegelKeten: vi.fn(), verwijderRegel: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
vi.mock("@/lib/uiSpoor", () => ({ metSpoor: (_n: string, f: () => unknown) => f() }));

import { RegelKeten } from "./RegelKeten";

const regel = (id: string, over: Partial<Regel> = {}): Regel => ({
  id, werkgebied_id: "wg1", status: "concept", revisie: 1, herkomst: "lex", naam: `regel ${id}`, uitvoer: `uit ${id}`,
  inhoud: { soort: "berekening", brontype: "wet", gevallen: [{}] }, regeltekst: { tekst: `Tekst ${id}.`, markdown: "", gevallen: [] },
  gewijzigd: "2026-12-16", vervangen_door: null, ...over,
} as unknown as Regel);
const REGELS = [
  regel("r2"), regel("r1", { inhoud: { soort: "berekening", brontype: "beleid", gevallen: [{}, {}] } as unknown as Regel["inhoud"] }),
  regel("r3", { status: "vervangen", vervangen_door: "r1" }), regel("r4", { status: "afgewezen", vervangen_door: "rx" }),
];
const KETEN: Keten = {
  regels: [], volgorde: ["r1", "r2"], pijlen: [{ van: "r1", naar: "r2", begrip_id: "b1" }],
  basisgegevens: [{ begrip_id: "b9", naam: "" }], signalen: [{ soort: "zelfde_uitvoer", melding: "Twee regels, één uitkomst." } as Keten["signalen"][number]],
};
const kaarten = () => [...document.querySelectorAll("[data-regel-kaart]")].map((k) => k.getAttribute("data-regel-kaart"));

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.lijstRegels.mockResolvedValue(REGELS);
  api.haalRegelKeten.mockResolvedValue(KETEN);
  api.verwijderRegel.mockResolvedValue(undefined);
});
afterEach(() => cleanup());

describe("op de pagina: kaartjes", () => {
  it("toont de regels als kaartjes in de volgorde van de keten, met plek, signaal en basisgegevens", async () => {
    render(h(RegelKeten, { werkgebiedId: "wg1" }));
    await screen.findByText("regel r1");
    await waitFor(() => expect(kaarten()).toEqual(["r1", "r2", "r3", "r4"]));
    const r2 = within(document.querySelector('[data-regel-kaart="r2"]') as HTMLElement);
    expect(r2.getByText(/nr\. 2 in de keten · volgt op 1 regel/)).toBeTruthy();
    const r1 = within(document.querySelector('[data-regel-kaart="r1"]') as HTMLElement);
    expect(r1.getByText(/2 gevallen · beleidsregel/)).toBeTruthy();
    expect(within(document.querySelector('[data-regel-kaart="r3"]') as HTMLElement).getByText(/vervangen door regel r1/)).toBeTruthy();
    expect(within(document.querySelector('[data-regel-kaart="r4"]') as HTMLElement).getByText(/vervangen door rx/)).toBeTruthy();
    expect(document.querySelector('[data-keten-signaal="zelfde_uitvoer"]')).toBeTruthy();
    expect(within(document.querySelector("[data-basisgegevens]") as HTMLElement).getByText("b9")).toBeTruthy();
    expect(screen.getByText(/^Afgewezen en vervangen \(\d+\)$/)).toBeTruthy();
    expect(screen.queryByText("Regels in de volgorde van de keten")).toBeNull();
  });

  it("verwijdert een regel en laadt opnieuw; een fout staat erboven", async () => {
    render(h(RegelKeten, { werkgebiedId: "wg1" }));
    await screen.findByText("regel r2");
    const kaart = within(document.querySelector('[data-regel-kaart="r2"]') as HTMLElement);
    fireEvent.click(kaart.getByText("Verwijderen"));
    fireEvent.click(await kaart.findByText("Verwijderen?"));
    await waitFor(() => expect(api.verwijderRegel).toHaveBeenCalledWith("wg1", "r2", 1));
    await waitFor(() => expect(api.lijstRegels).toHaveBeenCalledTimes(2));

    api.verwijderRegel.mockRejectedValueOnce(new Error("kapot"));
    const k1 = within(document.querySelector('[data-regel-kaart="r1"]') as HTMLElement);
    fireEvent.click(k1.getByText("Verwijderen"));
    fireEvent.click(await k1.findByText("Verwijderen?"));
    expect(await screen.findByText("kapot", { exact: false })).toBeTruthy();
  });

  it("zegt het als er nog geen regels zijn, en werkt zonder keten", async () => {
    api.lijstRegels.mockResolvedValue([regel("r1")]);
    api.haalRegelKeten.mockRejectedValue(new Error("weg"));
    render(h(RegelKeten, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(kaarten()).toEqual(["r1"]));
    expect(document.querySelector("[data-basisgegevens]")).toBeNull();
    cleanup();
    api.lijstRegels.mockResolvedValue([]);
    render(h(RegelKeten, { werkgebiedId: "wg1" }));
    expect(await screen.findByText(/Nog geen afleidingsregels/)).toBeTruthy();
  });
});

describe("naast het gesprek: rijen", () => {
  it("toont rijen die in hetzelfde paneel openen, uit de opname", () => {
    const onOpen = vi.fn();
    render(h(RegelKeten, { werkgebiedId: "wg1", onOpen, opname: { regels: REGELS, keten: KETEN } }));
    expect(api.lijstRegels).not.toHaveBeenCalled();
    expect(document.querySelectorAll("[data-regel-kaart]").length).toBe(0);
    const rij = document.querySelector('[data-regel-rij="r2"]') as HTMLElement;
    expect(within(rij).getByText(/volgt op 1 regel/)).toBeTruthy();
    expect(within(document.querySelector('[data-regel-rij="r1"]') as HTMLElement).getByText(/beleidsregel/)).toBeTruthy();
    expect(within(document.querySelector('[data-regel-rij="r4"]') as HTMLElement).getByText(/vervangen door rx/)).toBeTruthy();
    fireEvent.click(within(rij).getAllByRole("button")[0] ?? within(rij).getAllByRole("link")[0]);
    expect(onOpen).toHaveBeenCalledWith(expect.objectContaining({ id: "r2" }));
  });
});

describe("de tabs Regels en Samenhang (17 dec 2026)", () => {
  it("Regels: de kaartjes zonder signalen en basisgegevens", async () => {
    render(h(RegelKeten, { werkgebiedId: "wg1", deel: "lijst" }));
    await waitFor(() => expect(kaarten()).toEqual(["r1", "r2", "r3", "r4"]));
    expect(document.querySelector("[data-keten-signaal]")).toBeNull();
    expect(document.querySelector("[data-basisgegevens]")).toBeNull();
  });

  it("Samenhang: de keten als rijen, met signalen en basisgegevens", async () => {
    render(h(RegelKeten, { werkgebiedId: "wg1", deel: "samenhang" }));
    await waitFor(() => expect([...document.querySelectorAll("[data-regel-rij]")].map((r) => r.getAttribute("data-regel-rij")))
      .toEqual(["r1", "r2", "r3", "r4"]));
    expect(kaarten()).toEqual([]);
    expect(document.querySelector('[data-keten-signaal="zelfde_uitvoer"]')).toBeTruthy();
    expect(document.querySelector("[data-basisgegevens]")).toBeTruthy();
  });

  it("Regels: filters en zoeken zeggen wat er leeg is; afgewezen en vervangen in een uitklap", async () => {
    render(h(RegelKeten, { werkgebiedId: "wg1", deel: "lijst" }));
    await waitFor(() => expect(kaarten()).toEqual(["r1", "r2", "r3", "r4"]));
    expect(document.querySelector("[data-regels-weg]")).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "bestaat niet" } });
    expect(await screen.findByText("Geen afleidingsregels bij deze keuze.")).toBeTruthy();
    expect(document.querySelector("[data-regels-weg]")).toBeNull();
  });

  it("Samenhang zonder regels: de lege keten in de kaart", async () => {
    api.lijstRegels.mockResolvedValue([]);
    render(h(RegelKeten, { werkgebiedId: "wg1", deel: "samenhang" }));
    expect(await screen.findByText(/Nog geen afleidingsregels/)).toBeTruthy();
    expect(screen.getByText("Regels in de volgorde van de keten")).toBeTruthy();
  });
});
