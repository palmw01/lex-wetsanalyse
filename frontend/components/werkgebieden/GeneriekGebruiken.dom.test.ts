// @vitest-environment happy-dom
//
// *Generiek begrip gebruiken* (ADR-006): zoeken in de generieke begrippen, wat het werkgebied al heeft staat er niet bij,
// en *Gebruiken* opent het begrip; een fout bij zoeken verdwijnt bij de volgende geslaagde zoekvraag.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { BegripSamenvatting } from "@/lib/types";

const api = vi.hoisted(() => ({
  zoekBegrippen: vi.fn(), gebruikGeneriek: vi.fn(),
  foutTekst: (_e: unknown, standaard: string) => standaard,
}));
vi.mock("@/lib/api", () => api);
const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { GeneriekGebruiken } from "./GeneriekGebruiken";

const rij = (id: string, naam: string, definitie = "") => ({ id, naam, definitie });
const gebruikt = [{ id: "AL" }] as unknown as BegripSamenvatting[];

beforeEach(() => {
  api.zoekBegrippen.mockResolvedValue({ resultaten: [rij("AL", "dag"), rij("G1", "termijn", "Een periode."), rij("G2", "week")] });
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("generiek begrip gebruiken", () => {
  it("laadt, laat weg wat het werkgebied al heeft en toont een lege definitie als waarde", async () => {
    render(h(GeneriekGebruiken, { id: "wg", gebruikt, onSluit: vi.fn() }));
    expect(screen.getByText("De generieke begrippen laden…")).toBeTruthy();
    expect(await screen.findByText("termijn")).toBeTruthy();
    expect(screen.queryByText("dag")).toBeNull();
    expect(screen.getByText("Nog geen definitie.")).toBeTruthy();
    expect(api.zoekBegrippen.mock.calls[0][0].toString()).toBe("kader=generiek&status=geaccordeerd");
  });

  it("zoekt op een term en meldt als er niets is", async () => {
    render(h(GeneriekGebruiken, { id: "wg", gebruikt, onSluit: vi.fn() }));
    await screen.findByText("termijn");
    api.zoekBegrippen.mockResolvedValue({ resultaten: [] });
    fireEvent.change(screen.getByLabelText("Zoeken in de generieke begrippen"), { target: { value: " uur " } });
    expect(await screen.findByText("Geen generiek begrip gevonden.")).toBeTruthy();
    expect(api.zoekBegrippen.mock.calls.at(-1)![0].get("q")).toBe("uur");
  });

  it("een zoekfout verdwijnt bij de volgende geslaagde zoekvraag", async () => {
    api.zoekBegrippen.mockRejectedValueOnce(new Error("weg"));
    render(h(GeneriekGebruiken, { id: "wg", gebruikt, onSluit: vi.fn() }));
    expect(await screen.findByText("De generieke begrippen konden niet worden geladen.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Zoeken in de generieke begrippen"), { target: { value: "ter" } });
    await screen.findByText("termijn");
    expect(screen.queryByText("De generieke begrippen konden niet worden geladen.")).toBeNull();
  });

  it("gebruikt een begrip en opent het; een fout blijft staan en de knop werkt weer", async () => {
    api.gebruikGeneriek.mockRejectedValueOnce(new Error("x")).mockResolvedValue({});
    render(h(GeneriekGebruiken, { id: "wg", gebruikt, onSluit: vi.fn() }));
    fireEvent.click(await screen.findByRole("button", { name: "Gebruik termijn" }));
    expect(await screen.findByText("Het begrip kon niet worden gebruikt.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Gebruik termijn" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/werkgebieden/wg/begrippen/G1"));
    expect(api.gebruikGeneriek).toHaveBeenLastCalledWith("wg", "G1");
  });
});
