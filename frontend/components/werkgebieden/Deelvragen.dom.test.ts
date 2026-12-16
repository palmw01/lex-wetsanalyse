// @vitest-environment happy-dom
//
// De deelvragen van een werkgebied: in rust met hun stand en omvang, één *Bewerken* voor het hele blok (verwijderen is
// doorstrepen tot *Opslaan*, een lege bestaande deelvraag blokkeert), en de voorstellen van Lex met overnemen of
// afwijzen met een reden. Elke wijziging gaat via `muteer` met de revisie in beeld.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Deelvraag, Werkgebied } from "@/lib/types";

const api = vi.hoisted(() => ({ slaDeelvragenOp: vi.fn(), wijzigDeelvraag: vi.fn(), haalBronselectie: vi.fn(), haalScenarioControle: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { Deelvragen } from "./Deelvragen";

const dv = (id: string, vraag: string, over: Partial<Deelvraag> = {}): Deelvraag => ({
  id, vraag, volgorde: Number(id.slice(1)), status: "actief", herkomst: "analist", reden: "", aangemaakt_door: "ada",
  aangemaakt: "2026-11-01T10:00:00Z", bronnen: [], begrippen: [], ...over,
});
const wg = (deelvragen: Deelvraag[]): Werkgebied => ({
  id: "wg1", revisie: 7, deelvragen,
  bronnen: [
    { id: "b1", bron_iri: "urn:bwb:BWBR0004770:9", bwb_id: "BWBR0004770" },
    { id: "b2", bron_iri: "urn:bwb:BWBR0002320:3", bwb_id: "BWBR0002320" },
  ],
}) as unknown as Werkgebied;

/** Zoals `WerkgebiedProject`: voert de handeling uit met de revisie in beeld en meldt of het lukte. */
const maakMuteer = () => vi.fn(async (actie: (r: number) => Promise<unknown>) => { await actie(7); return true; });

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.slaDeelvragenOp.mockResolvedValue({});
  api.wijzigDeelvraag.mockResolvedValue({});
  api.haalScenarioControle.mockResolvedValue(null);
  api.haalBronselectie.mockResolvedValue({
    modus: "deelvragen", deelvragen: [{ id: "d1", klaar: true, status: "beoordeeld", opnieuw_bekijken: false, stand: { status: "geaccordeerd", reden: "" } },
      { id: "d2", klaar: false, status: "niet_gestart", stand: { status: "te_doen", reden: "Bronnen selecteren." } }],
  });
});
afterEach(() => cleanup());

describe("in rust", () => {
  it("toont per deelvraag herkomst, omvang en de stand van haar bronselectie", async () => {
    render(h(Deelvragen, { wg: wg([dv("d1", "Wie betaalt?", { bronnen: ["b1", "b2"] }), dv("d2", "Wanneer?", { herkomst: "lex" })]), muteer: maakMuteer() }));
    expect(screen.getByText("Wie betaalt?").getAttribute("href")).toContain("/werkgebieden/wg1/");
    expect(screen.getByText(/Door ada · 2 bronnen in 2 regelingen/)).toBeTruthy();
    expect(screen.getByText(/Voorgesteld door Lex · nog geen bronnen/)).toBeTruthy();
    expect(await screen.findByText(/1 van 2 deelvragen afgerond/)).toBeTruthy();
    expect(document.querySelector('[data-stand="beoordeeld"]')).toBeTruthy();
  });

  it("zonder deelvragen een uitleg", () => {
    render(h(Deelvragen, { wg: wg([]), muteer: maakMuteer() }));
    expect(document.querySelector("[data-geen-deelvragen]")).toBeTruthy();
    expect(api.haalBronselectie).not.toHaveBeenCalled();
  });
});

describe("bewerken", () => {
  it("wijzigen, toevoegen met Enter en verwijderen met de prullenbak gaan in één opslag", async () => {
    const muteer = maakMuteer();
    const onOnbewaard = vi.fn();
    render(h(Deelvragen, { wg: wg([dv("d1", "Wie betaalt?"), dv("d2", "Wanneer?")]), muteer, onOnbewaard }));
    fireEvent.click(screen.getByLabelText("Deelvragen bewerken"));
    fireEvent.change(screen.getByLabelText("Deelvraag 1"), { target: { value: "Wie betaalt de aanslag?" } });
    expect(onOnbewaard).toHaveBeenLastCalledWith(true);
    fireEvent.click(screen.getByLabelText("Deelvraag 2 verwijderen"));
    expect(screen.getByText("wordt verwijderd")).toBeTruthy();
    fireEvent.click(screen.getByText("Terugzetten"));
    fireEvent.click(screen.getByLabelText("Deelvraag 2 verwijderen"));
    // Enter in een gevulde regel opent er een onder.
    fireEvent.keyDown(screen.getByLabelText("Deelvraag 1"), { key: "Enter" });
    fireEvent.change(screen.getByLabelText("Deelvraag 2"), { target: { value: "Hoe hoog?" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.slaDeelvragenOp).toHaveBeenCalledWith("wg1",
      { verwijderen: ["d2"], wijzigen: [{ id: "d1", vraag: "Wie betaalt de aanslag?" }], nieuw: ["Hoe hoog?"] }, 7));
    expect(muteer).toHaveBeenCalledWith(expect.any(Function), { gelukt: "Deelvragen opgeslagen." });
  });

  it("een leeggemaakte bestaande deelvraag blokkeert opslaan; een nieuwe lege regel verdwijnt met de prullenbak", () => {
    render(h(Deelvragen, { wg: wg([dv("d1", "Wie betaalt?")]), muteer: maakMuteer() }));
    fireEvent.click(screen.getByLabelText("Deelvragen bewerken"));
    fireEvent.change(screen.getByLabelText("Deelvraag 1"), { target: { value: "  " } });
    expect(screen.getByRole("alert").textContent).toMatch(/Een deelvraag is leeg/);
    expect((screen.getByText("Opslaan") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByText("+ Nog een deelvraag"));
    expect(screen.getByLabelText("Deelvraag 2")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Deelvraag 2 verwijderen"));
    expect(screen.queryByLabelText("Deelvraag 2")).toBeNull();
    fireEvent.keyDown(screen.getByLabelText("Deelvraag 1"), { key: "Escape" });
    expect(screen.queryByLabelText("Deelvraag 1")).toBeNull();
  });

  it("zonder deelvragen begint de bewerkstand met één leeg veld; Ctrl+Enter slaat op", async () => {
    render(h(Deelvragen, { wg: wg([]), muteer: maakMuteer() }));
    fireEvent.click(screen.getByLabelText("Deelvragen bewerken"));
    const veld = screen.getByPlaceholderText(/Wanneer vervalt de betalingstermijn/);
    fireEvent.change(veld, { target: { value: "Eerste deelvraag" } });
    fireEvent.keyDown(veld, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(api.slaDeelvragenOp).toHaveBeenCalledWith("wg1", { verwijderen: [], wijzigen: [], nieuw: ["Eerste deelvraag"] }, 7));
  });
});

describe("de voorstellen van Lex", () => {
  it("overnemen vervangt de deelvraag die het voorstel verbetert", async () => {
    const muteer = maakMuteer();
    render(h(Deelvragen, { wg: wg([dv("d1", "Wie betaalt?"), dv("d9", "Wie betaalt de aanslag?", { status: "voorgesteld", herkomst: "lex", vervangt: "d1" })]), muteer }));
    expect(screen.getByText("Vervangt “Wie betaalt?”")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Overnemen: Wie betaalt de aanslag?"));
    await waitFor(() => expect(api.wijzigDeelvraag).toHaveBeenCalledWith("wg1", "d9", { status: "actief" }, 7));
    expect(muteer).toHaveBeenCalledWith(expect.any(Function), { gelukt: "Deelvraag vervangen; haar bronnen en begrippen gingen mee." });
  });

  it("afwijzen met een optionele reden; annuleren klapt het formulier dicht", async () => {
    render(h(Deelvragen, { wg: wg([dv("d9", "Extra?", { status: "voorgesteld", herkomst: "lex" })]), muteer: maakMuteer() }));
    fireEvent.click(screen.getByLabelText("Afwijzen: Extra?"));
    fireEvent.click(screen.getByText("Annuleren"));
    fireEvent.click(screen.getByLabelText("Afwijzen: Extra?"));
    const knop = screen.getByText("Afwijzen") as HTMLButtonElement;
    expect(knop.disabled).toBe(false);
    fireEvent.change(screen.getByPlaceholderText("Waarom hoort dit er niet bij? (optioneel)"), { target: { value: " valt erbuiten " } });
    fireEvent.click(knop);
    await waitFor(() => expect(api.wijzigDeelvraag).toHaveBeenCalledWith("wg1", "d9", { status: "afgewezen", reden: "valt erbuiten" }, 7));
  });
});

describe("buiten het scenario", () => {
  it("zonder reden krijgt de deelvraag een vaste zin, want de tekst is de markering", async () => {
    api.haalScenarioControle.mockResolvedValue({
      deelvragen_zonder_stap: [{ id: "d1", vraag: "Wie betaalt?", soort: "direct", stap_verdwenen: false }],
      stappen_zonder_deelvraag: [], scenarios_zonder_happy: [], in_orde: false,
      telling: { deelvragen: 1, stappen: 0, scenarios: 0, deelvragen_buiten_scenario: 0, stappen_buiten_werkgebied: 0 },
    });
    render(h(Deelvragen, { wg: wg([dv("d1", "Wie betaalt?")]), muteer: maakMuteer() }));
    fireEvent.click(await screen.findByText("Buiten het scenario…"));
    fireEvent.click(document.querySelector("[data-reden-bewaar]")!);
    await waitFor(() => expect(api.wijzigDeelvraag).toHaveBeenCalledWith("wg1", "d1", { buiten_scenario: "valt buiten het scenario" }, 7));
  });
});
