// @vitest-environment happy-dom
//
// Het artefact *Open punten* (G1, plan methode-gaten): alle punten van het werkgebied, met filters op aan wie, soort,
// stand en waar het aan hangt; per rij waar het aan hangt en *Vraag Lex*; de lijsten voor het beleid en de wetgever (G2).
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { OpenPunt } from "@/lib/openPunten";

const api = vi.hoisted(() => ({ lijstOpenPunten: vi.fn(), besluitOpenPunt: vi.fn(), verwijderOpenPunt: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { OpenPuntenLijst } from "./OpenPuntenLijst";

const punt = (id: string, over: Partial<OpenPunt>, hangt_aan: OpenPunt["inhoud"]["hangt_aan"]): OpenPunt => ({
  id, werkgebied_id: "wg1", status: "open", revisie: 1, soort: "onderzoekspunt", soort_naam: "onderzoekspunt", keuze: null,
  herkomst: "jurist", geadresseerde: "intern", stand: { status: (over.status ?? "open") === "open" ? "te_doen" : "besloten", reden: "" }, ...over,
  inhoud: { soort: over.soort ?? "onderzoekspunt", vraag: `Vraag ${id}`, toelichting: "", hangt_aan, lezingen: [], te_toetsen: [] },
} as OpenPunt);
const PUNTEN = [
  punt("p1", { soort: "ontbrekend_uitvoeringsbeleid", soort_naam: "ontbrekend uitvoeringsbeleid", geadresseerde: "beleid" },
    [{ soort: "begrip", id: "b1", geval: "", label: "begrip “termijn”" }]),
  punt("p2", { status: "gesignaleerd", geadresseerde: "wetgever", herkomst: "systeem" },
    [{ soort: "regel", id: "r1", geval: "", label: "regel “bepalen termijn”" }]),
  punt("p3", { status: "gekozen" }, [{ soort: "markering", id: "e1", geval: "", label: "markering “termijn”" }]),
];
const rijen = () => [...document.querySelectorAll("[data-open-punt]")].map((r) => r.getAttribute("data-open-punt"));

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset().mockResolvedValue(undefined);
  api.lijstOpenPunten.mockResolvedValue(PUNTEN);
});
afterEach(() => cleanup());

describe("de lijst", () => {
  it("laadt alle punten met labels en toont waar ze aan hangen, met Vraag Lex per rij", async () => {
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    expect(await screen.findByText("Vraag p1")).toBeTruthy();
    expect(api.lijstOpenPunten).toHaveBeenCalledWith("wg1", null, { labels: true });
    expect(rijen()).toEqual(["p1", "p2", "p3"]);
    const p1 = within(document.querySelector('[data-open-punt="p1"]') as HTMLElement);
    expect(p1.getByText("begrip “termijn”")).toBeTruthy();
    expect(p1.getByText("voor het beleid")).toBeTruthy();
    expect(document.querySelector('[data-open-punt="p1"] [data-vraag-lex="begrip"]')).toBeTruthy();
    expect(document.querySelector('[data-open-punt="p3"] [data-vraag-lex="werkgebied"]')).toBeTruthy();
    expect(screen.getByText("1 punt wacht op een besluit van de jurist.")).toBeTruthy();
  });

  it("verwijdert een punt dat nog open staat, zonder reden, na een tweede klik, en laadt opnieuw", async () => {
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    await screen.findByText("Vraag p1");
    const knop = within(document.querySelector('[data-open-punt-verwijder="p1"]') as HTMLElement).getByRole("button");
    fireEvent.click(knop);
    expect(api.verwijderOpenPunt).not.toHaveBeenCalled();
    fireEvent.click(within(document.querySelector('[data-open-punt-verwijder="p1"]') as HTMLElement).getByRole("button"));
    await vi.waitFor(() => expect(api.verwijderOpenPunt).toHaveBeenCalledWith("wg1", "p1", 1));
    await vi.waitFor(() => expect(api.lijstOpenPunten).toHaveBeenCalledTimes(2));
  });

  it("een mislukte verwijdering zegt het; een conflict laadt opnieuw", async () => {
    api.verwijderOpenPunt.mockRejectedValueOnce({ status: 500, detail: "stuk" })
      .mockRejectedValueOnce({ status: 412, detail: "conflict", data: { fout: "revisie_conflict" } });
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    await screen.findByText("Vraag p1");
    const knop = () => within(document.querySelector('[data-open-punt-verwijder="p1"]') as HTMLElement).getAllByRole("button").at(-1)!;
    fireEvent.click(knop()); fireEvent.click(knop());
    expect(await screen.findByText("stuk")).toBeTruthy();
    expect(api.lijstOpenPunten).toHaveBeenCalledTimes(1);
    fireEvent.click(knop()); fireEvent.click(knop());
    await vi.waitFor(() => expect(api.lijstOpenPunten).toHaveBeenCalledTimes(2));
  });

  it("een punt met een open toets aan de rechtspraak krijgt Onderbouw de lezingen (fase 5e)", async () => {
    const p4 = punt("p4", {}, [{ soort: "regel", id: "r1", geval: "", label: "regel" }]);
    p4.inhoud.te_toetsen = [{ bronsoort: "jurisprudentie", omschrijving: "", getoetst: false, uitkomst: "" }];
    api.lijstOpenPunten.mockResolvedValue([...PUNTEN, p4]);
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    await screen.findByText("Vraag p4");
    const knop = document.querySelector('[data-open-punt="p4"] [data-vraag-lex="open_punt"]') as HTMLAnchorElement;
    expect(knop.textContent).toBe("Onderbouw de lezingen");
    expect(knop.getAttribute("href")).toBe("/workbench?werkgebied=wg1&vraag=open_punt%3Ap4&vraag_label=Vraag+p4");
    expect(document.querySelector('[data-open-punt="p1"] [data-vraag-lex="open_punt"]')).toBeNull();
  });

  it("filtert op aan wie, soort, stand en waar het aan hangt", async () => {
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    fireEvent.click(await screen.findByText("Voor de wetgever (1)"));
    expect(rijen()).toEqual(["p2"]);
    fireEvent.click(screen.getByText("Alles (3)"));
    fireEvent.change(document.querySelector("[data-filter-aan]") as HTMLElement, { target: { value: "markering" } });
    expect(rijen()).toEqual(["p3"]);
    fireEvent.change(document.querySelector("[data-filter-stand]") as HTMLElement, { target: { value: "te_doen" } });
    expect(rijen()).toEqual([]);
    expect(screen.getByText("Geen open punten met deze filters.")).toBeTruthy();
    fireEvent.change(document.querySelector("[data-filter-aan]") as HTMLElement, { target: { value: "" } });
    fireEvent.change(document.querySelector("[data-filter-soort]") as HTMLElement, { target: { value: "ontbrekend_uitvoeringsbeleid" } });
    expect(rijen()).toEqual(["p1"]);
  });

  it("zonder punten zegt het waar je ze vastlegt; een laadfout zegt het", async () => {
    api.lijstOpenPunten.mockResolvedValue([]);
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    expect(await screen.findByText(/Nog geen open punten/)).toBeTruthy();
    cleanup();
    api.lijstOpenPunten.mockRejectedValue(new Error(""));
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    expect(await screen.findByText("De lijst van open punten kon niet worden geladen.")).toBeTruthy();
  });
});

describe("geen lijsten voor buiten (9 dec 2026)", () => {
  it("de enige export is het rapport van het werkgebied: hier staat geen exportmenu", async () => {
    render(h(OpenPuntenLijst, { werkgebiedId: "wg1", naam: "Termijnen" }));
    await screen.findByText("Vraag p1");
    expect(screen.queryByLabelText("Exporteren")).toBeNull();
    expect(document.querySelector("[data-oplevering-voor]")).toBeNull();
  });
});
