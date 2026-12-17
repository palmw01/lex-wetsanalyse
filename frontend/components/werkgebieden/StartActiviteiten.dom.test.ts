// @vitest-environment happy-dom
//
// Het blok *Startactiviteiten*: op het dossier is er zonder *Bewerken* niets te wijzigen; één *Bewerken* in de kop
// opent aanleiding, typologie en set samen, en pas *Opslaan* stuurt één PATCH met alleen wat veranderde. Op het
// overzicht staat het alleen-lezen, met *Dossier* als verwijzing.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ADVIES } from "@/lib/jasStartactiviteiten";
import type { Werkgebied } from "@/lib/types";

const api = vi.hoisted(() => ({ wijzigWerkgebied: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
const project = vi.hoisted(() => ({ waarde: {} as Record<string, unknown> }));
vi.mock("@/components/werkgebieden/WerkgebiedProject", () => ({ useWerkgebied: () => project.waarde }));

import { StartActiviteiten } from "./StartActiviteiten";

const ADV = ADVIES["it_volgens_wet"].activiteiten;
const wg = (over: Partial<Werkgebied> = {}) => ({
  id: "wg1", revisie: 3, aanleiding_code: "it_volgens_wet", typologie: "", activiteiten: null,
  activiteiten_afwijkingen: [], activiteiten_zonder_reden: [], ...over,
}) as unknown as Werkgebied;
const muteer = vi.fn(async (f: (rev: number) => Promise<unknown>) => f(3));

beforeEach(() => { api.wijzigWerkgebied.mockReset().mockResolvedValue({}); muteer.mockClear(); });
afterEach(() => cleanup());
const zet = (w: Werkgebied) => { project.waarde = { wg: w, muteer, meldOnbewaard: () => vi.fn() }; };
const kaart = () => document.querySelector('[data-kaart="startactiviteiten"]') as HTMLElement;

describe("startactiviteiten", () => {
  it("zonder Bewerken geen invoerveld; het advies is een voorstel dat je overneemt", async () => {
    zet(wg());
    render(h(StartActiviteiten));
    expect(kaart().querySelectorAll("select, input").length).toBe(0);
    expect(screen.getByText("Voorstel")).toBeTruthy();
    fireEvent.click(screen.getByText("Overnemen"));
    await waitFor(() => expect(api.wijzigWerkgebied).toHaveBeenCalledWith("wg1", { verwachte_revisie: 3, activiteiten: { gekozen: ADV, redenen: {} } }));
  });

  it("Overnemen staat uit zolang een mutatie loopt (FC6)", () => {
    project.waarde = { wg: wg(), muteer, bezig: true, meldOnbewaard: () => vi.fn() };
    render(h(StartActiviteiten));
    expect((screen.getByText("Overnemen") as HTMLButtonElement).disabled).toBe(true);
  });

  it("Bewerken opent alles; een keuze slaat pas op bij Opslaan, met alleen wat veranderde", async () => {
    zet(wg());
    render(h(StartActiviteiten));
    fireEvent.click(screen.getByRole("button", { name: "Startactiviteiten bewerken" }));
    const typologie = kaart().querySelector("select[data-startactiviteiten-typologie]") as HTMLSelectElement;
    fireEvent.change(typologie, { target: { value: "it_herbouw" } });
    expect(api.wijzigWerkgebied).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.wijzigWerkgebied).toHaveBeenCalledWith("wg1", { verwachte_revisie: 3, typologie: "it_herbouw" }));
  });

  it("startactiviteit a staat hier en nergens anders: aanleiding, context en doel in één formulier", async () => {
    zet(wg({ aanleiding: "Een wetswijziging", context: "", doel: "", doel_codes: ["webservices"] } as Partial<Werkgebied>));
    render(h(StartActiviteiten));
    expect(kaart().querySelector('[data-dossier-veld="aanleiding"]')?.textContent).toContain("Een wetswijziging");
    expect(kaart().querySelector("[data-doel-codes]")?.textContent).toContain("Bruikbaar voor de bouw van webservices");
    expect(kaart().querySelector("[data-doel-codes] .rounded-full"), "een doel is tekst, geen label").toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Startactiviteiten bewerken" }));
    fireEvent.change(kaart().querySelector("[data-startactiviteiten-context]") as HTMLTextAreaElement, { target: { value: "Invordering " } });
    fireEvent.click(kaart().querySelector('[data-doel="webservices"]') as HTMLInputElement);
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.wijzigWerkgebied).toHaveBeenCalledWith("wg1",
      { verwachte_revisie: 3, context: "Invordering", doel_codes: [] }));
  });

  it("de set samenstellen: een afwijking vraagt een reden; Annuleren laat alles staan", async () => {
    zet(wg({ aanleiding_code: "", activiteiten_advies: null } as Partial<Werkgebied>));
    render(h(StartActiviteiten));
    expect(screen.getAllByText("Nog niet gekozen.").length).toBe(2);
    fireEvent.click(screen.getByText("stel zelf een set samen"));
    fireEvent.click(kaart().querySelector('[data-activiteit="2a"]') as HTMLInputElement);
    expect((screen.getByText("Opslaan") as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(screen.getByText("Annuleren"));
    expect(kaart().querySelectorAll("select, input").length).toBe(0);
    fireEvent.click(screen.getByRole("button", { name: "Startactiviteiten bewerken" }));
    expect(screen.getByText(/Nog geen set gekozen/)).toBeTruthy();
    fireEvent.click(kaart().querySelector("[data-startactiviteiten-zelf]") as HTMLButtonElement);
    expect(kaart().querySelectorAll("[data-activiteit]").length).toBeGreaterThan(0);
  });

  it("een gekozen set met afwijkingen en redenen staat er als tekst", () => {
    zet(wg({ activiteiten: { gekozen: [...ADV, "3c"], redenen: { "3c": "Scenario's" } }, activiteiten_afwijkingen: ["3c"],
      activiteiten_zonder_reden: ["6"] } as Partial<Werkgebied>));
    render(h(StartActiviteiten));
    expect(screen.getByText("Eigen set")).toBeTruthy();
    expect(screen.getAllByText(/Scenario's/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/De aanleiding veranderde/)).toBeNull(); // een reden is optioneel
  });

  it("alleen-lezen op het overzicht: geen knoppen, wel Dossier", () => {
    zet(wg());
    render(h(StartActiviteiten, { alleenLezen: true }));
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Dossier").getAttribute("href")).toMatch(/\/artefacten\/dossier$/);
    expect(screen.getByText("Voorstel")).toBeTruthy();
    cleanup();
    zet(wg({ aanleiding_code: "" } as Partial<Werkgebied>));
    render(h(StartActiviteiten, { alleenLezen: true }));
    expect(screen.getByText("Nog geen set gekozen.")).toBeTruthy();
  });
});
