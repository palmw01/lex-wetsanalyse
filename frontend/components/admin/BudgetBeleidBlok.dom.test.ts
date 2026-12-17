// @vitest-environment happy-dom
//
// Het tokenbudget in de beheertab: per rol hoeveel, en wanneer het venster opnieuw begint. Toetst wat er naar de api
// gaat (een nieuw anker alleen als het moment verandert, een rolbudget alleen als het wijzigde) en de proef vooraf.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { BudgetBeleid } from "@/lib/types";

const api = vi.hoisted(() => ({
  getBudgetBeleid: vi.fn(),
  proefBudgetBeleid: vi.fn(),
  zetBudgetBeleid: vi.fn(),
  zetRolBudget: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { BudgetBeleidBlok } from "./BudgetBeleidBlok";

// Maandag 30 november 2026, 08:00 Nederlandse tijd.
const beleid = (over: Partial<BudgetBeleid> = {}): BudgetBeleid => ({
  periode_dagen: 7, periode_maanden: 0, anker: "2026-11-30T07:00:00Z", actief: true, updated_by: "wpalm",
  updated: "2026-11-30T07:00:00Z", venster_start: "2026-11-30T07:00:00Z", reset_op: "2026-12-07T07:00:00Z",
  tijdzone: "Europe/Amsterdam",
  rollen: [
    { rol: "analist", tokens: 300_000, updated_by: "wpalm", updated: null },
    { rol: "beheerder", tokens: 1_000_000, updated_by: "wpalm", updated: null },
  ],
  ...over,
});

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.proefBudgetBeleid.mockResolvedValue({ anker: "", venster_start: "2026-11-30T07:00:00Z", reset_op: "2026-12-07T07:00:00Z", boven_budget: [] });
  api.zetBudgetBeleid.mockResolvedValue(undefined);
  api.zetRolBudget.mockResolvedValue(undefined);
});
afterEach(() => cleanup());

async function openBewerken(b = beleid()) {
  api.getBudgetBeleid.mockResolvedValue(b);
  const onGewijzigd = vi.fn();
  render(h(BudgetBeleidBlok, { onGewijzigd }));
  fireEvent.click(await screen.findByLabelText("Tokenbudget bewerken"));
  return onGewijzigd;
}

describe("in rust", () => {
  it("noemt de periode, de reset en het budget per rol", async () => {
    api.getBudgetBeleid.mockResolvedValue(beleid());
    render(h(BudgetBeleidBlok));
    expect(await screen.findByText(/^Per week, reset op/)).toBeTruthy();
    expect(screen.getByText("Analist: 300.000 tokens")).toBeTruthy();
    expect(screen.getByText("Beheerder: 1.000.000 tokens")).toBeTruthy();
  });

  it("zonder begrenzing zegt hij dat er alleen gemeten wordt", async () => {
    api.getBudgetBeleid.mockResolvedValue(beleid({ actief: false }));
    render(h(BudgetBeleidBlok));
    expect(await screen.findByText("De begrenzing staat uit; verbruik wordt wel gemeten.")).toBeTruthy();
  });

  it("een fout bij het laden komt met status in beeld", async () => {
    api.getBudgetBeleid.mockRejectedValue({ status: 503, detail: "api weg" });
    render(h(BudgetBeleidBlok));
    expect(await screen.findByText("api weg (503)")).toBeTruthy();
  });
});

describe("bewerken", () => {
  it("alleen een ander rolbudget: geen nieuw anker en alleen die rol naar de api", async () => {
    const onGewijzigd = await openBewerken();
    fireEvent.change(screen.getByLabelText("Analist: tokens per periode"), { target: { value: "500000" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(onGewijzigd).toHaveBeenCalled());
    expect(api.zetBudgetBeleid).toHaveBeenCalledWith({ periode_dagen: 7, periode_maanden: 0, actief: true });
    expect(api.zetRolBudget).toHaveBeenCalledTimes(1);
    expect(api.zetRolBudget).toHaveBeenCalledWith("analist", 500000);
    expect(await screen.findByText("Opgeslagen.")).toBeTruthy();
  });

  it("een andere weekdag verplaatst het anker", async () => {
    await openBewerken();
    fireEvent.change(screen.getByLabelText("Reset op"), { target: { value: "2" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.zetBudgetBeleid).toHaveBeenCalled());
    const body = api.zetBudgetBeleid.mock.calls[0][0];
    expect(body).toMatchObject({ periode_dagen: 7, periode_maanden: 0 });
    // Woensdag om 08:00 Nederlandse tijd.
    expect(new Date(body.anker).getUTCDay()).toBe(3);
  });

  it("per maand: de dag van de maand, met de begrenzing uit", async () => {
    await openBewerken();
    fireEvent.change(screen.getByLabelText("Periode"), { target: { value: "maand" } });
    fireEvent.change(screen.getByLabelText(/Reset op dag/), { target: { value: "15" } });
    fireEvent.click(screen.getByLabelText(/Begrenzing actief/));
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.zetBudgetBeleid).toHaveBeenCalled());
    const body = api.zetBudgetBeleid.mock.calls[0][0];
    expect(body).toMatchObject({ periode_dagen: 30, periode_maanden: 1, actief: false });
    expect(body.anker).toBeTruthy();
  });

  it("per dag met een andere tijd; terug naar de huidige periode brengt de huidige waarden terug", async () => {
    await openBewerken();
    fireEvent.change(screen.getByLabelText("Periode"), { target: { value: "dag" } });
    expect(screen.queryByLabelText("Reset op")).toBeNull();
    fireEvent.change(screen.getByLabelText(/^Om/), { target: { value: "06:30" } });
    fireEvent.change(screen.getByLabelText("Periode"), { target: { value: "week" } });
    expect((screen.getByLabelText(/^Om/) as HTMLInputElement).value).toBe("08:00");
    fireEvent.change(screen.getByLabelText("Periode"), { target: { value: "dag" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.zetBudgetBeleid).toHaveBeenCalled());
    expect(api.zetBudgetBeleid.mock.calls[0][0]).toMatchObject({ periode_dagen: 1, periode_maanden: 0 });
    expect(api.zetBudgetBeleid.mock.calls[0][0].anker).toBeTruthy();
  });

  it("een afwijkende periode in dagen houdt haar eigen keuze, met aantal en datum", async () => {
    await openBewerken(beleid({ periode_dagen: 10 }));
    expect((screen.getByLabelText("Periode") as HTMLSelectElement).value).toBe("dagen");
    fireEvent.change(screen.getByLabelText("Om de (dagen)"), { target: { value: "14" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.zetBudgetBeleid).toHaveBeenCalled());
    // Datum en tijd ongewijzigd: geen nieuw anker.
    expect(api.zetBudgetBeleid.mock.calls[0][0]).toEqual({ periode_dagen: 14, periode_maanden: 0, actief: true });
  });

  it("een geseed beleid stelt het begin van de werkweek voor, dus met een anker", async () => {
    await openBewerken(beleid({ updated_by: "seed" }));
    expect((screen.getByLabelText("Reset op") as HTMLSelectElement).value).toBe("0");
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(api.zetBudgetBeleid).toHaveBeenCalled());
    expect(api.zetBudgetBeleid.mock.calls[0][0].anker).toBeTruthy();
  });

  it("de proef toont het venster en wie erboven zit", async () => {
    api.proefBudgetBeleid.mockResolvedValue({ anker: "", venster_start: "2026-11-30T07:00:00Z", reset_op: "2026-12-07T07:00:00Z", boven_budget: ["ada"] });
    await openBewerken();
    expect(await screen.findByText(/Het venster loopt dan van/)).toBeTruthy();
    expect(screen.getByText(/1 gebruiker zit in het nieuwe venster boven zijn budget: ada\./)).toBeTruthy();
  });

  it("een mislukte opslag houdt het formulier open met de fout; annuleren laadt opnieuw", async () => {
    api.zetBudgetBeleid.mockRejectedValue(new Error("netwerk weg"));
    await openBewerken();
    fireEvent.click(screen.getByText("Opslaan"));
    expect(await screen.findByText("netwerk weg")).toBeTruthy();
    fireEvent.click(screen.getByText("Annuleren"));
    expect(await screen.findByText("Analist: 300.000 tokens")).toBeTruthy();
    expect(api.getBudgetBeleid).toHaveBeenCalledTimes(2);
  });
});
