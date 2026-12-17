// @vitest-environment happy-dom
//
// Beheer › Kennisbank › Voorstellen (plan contenttoets-bronnen, T1): de open voorstellen eerst, met hun herkomst; een
// regeling neemt de beheerder op in de graaf met de link naar de PR, afwijzen vraagt een reden, en over een eigen
// voorstel beslist hij niet (vier ogen; de api toetst het ook).
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Kennisvoorstel } from "@/lib/kennisvoorstel";

const api = vi.hoisted(() => ({ lijstBeheerKennisvoorstellen: vi.fn(), beslisKennisvoorstel: vi.fn(), haalVoorstelPaginas: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { userid: "beheerder-1" } } }) }));

import { KennisVoorstellen } from "./KennisVoorstellen";

const voorstel = (over: Partial<Kennisvoorstel> = {}): Kennisvoorstel => ({
  id: "v1", bronsoort: "regeling", status: "ingediend", titel: "Leidraad Invordering 2008 (BWBR0024096)",
  gegevens: { bwb_id: "BWBR0024096", url: "https://wetten.overheid.nl/BWBR0024096" }, besluit: null, ingediend_door: "ada",
  ingediend_op: "2026-12-04T10:00:00Z", bijgewerkt_op: "2026-12-04T10:00:00Z", indieners: ["ada", "els"], aantal_toetsen: 2,
  herkomst: [{ gesprek_id: "g1", run_id: "r1", nr: 1, citaat: "niet hoger dan € 90.000", oordeel: "niet_in_de_bron",
    peildatum: "2026-12-01", toelichting: "Art. 25.5", door: "ada", op: "2026-12-04T10:00:00Z" }],
  ...over,
});

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.lijstBeheerKennisvoorstellen.mockResolvedValue([
    voorstel(),
    voorstel({ id: "v2", titel: "Eigen memo", indieners: ["beheerder-1"] }),
    voorstel({ id: "v3", titel: "Oude regeling", status: "afgewezen",
      besluit: { besluit: "afgewezen", reden: "geen beleid", door: "bob", op: "2026-12-05T09:00:00Z" } }),
  ]);
  api.beslisKennisvoorstel.mockResolvedValue(voorstel({ status: "opgenomen" }));
});
afterEach(() => cleanup());

const rij = (id: string) => document.querySelector(`[data-kennisvoorstel="${id}"]`) as HTMLElement;

describe("de voorstellen", () => {
  it("toont eerst de open voorstellen met herkomst; een eigen voorstel zonder knoppen", async () => {
    render(h(KennisVoorstellen));
    await screen.findByText("Leidraad Invordering 2008 (BWBR0024096)");
    expect(rij("v1").textContent).toContain("voorgesteld door ada, els");
    expect(rij("v1").textContent).toContain("2 toetsen");
    expect(rij("v1").textContent).toContain("niet hoger dan € 90.000");
    expect(rij("v2").textContent).toContain("Eigen voorstel");
    expect(rij("v2").querySelector("[data-kennisvoorstel-afwijzen]")).toBeNull();
    expect(rij("v3")).toBeNull();
    fireEvent.click(document.querySelector('[data-voorstel-filter="besloten"]')!);
    expect(rij("v3").textContent).toContain("Afgewezen door bob");
    fireEvent.click(document.querySelector('[data-voorstel-filter="alle"]')!);
    expect(document.querySelectorAll("[data-kennisvoorstel]")).toHaveLength(3);
  });

  it("neemt een regeling op in de graaf met de link naar de PR", async () => {
    render(h(KennisVoorstellen));
    await screen.findByText("Leidraad Invordering 2008 (BWBR0024096)");
    fireEvent.click(rij("v1").querySelector("[data-kennisvoorstel-behandelen]")!);
    await waitFor(() => expect(api.beslisKennisvoorstel).toHaveBeenCalledWith("v1", { besluit: "in_behandeling" }));
    fireEvent.click(rij("v1").querySelector("[data-kennisvoorstel-opnemen]")!);
    const bevestig = rij("v1").querySelector("[data-kennisvoorstel-bevestig]") as HTMLButtonElement;
    expect(bevestig.disabled).toBe(true);
    expect(rij("v1").textContent).toContain("regelingen.txt");
    fireEvent.change(rij("v1").querySelector("[data-link]")!, { target: { value: "https://github.com/x/y/pull/9" } });
    fireEvent.click(bevestig);
    await waitFor(() => expect(api.beslisKennisvoorstel).toHaveBeenLastCalledWith("v1",
      { besluit: "opgenomen", link: "https://github.com/x/y/pull/9", reden: "" }));
  });

  it("afwijzen met een optionele reden; een fout van de api staat bij de rij", async () => {
    api.beslisKennisvoorstel.mockRejectedValue({ status: 403, message: "Over een voorstel dat je zelf indiende, beslist een andere beheerder." });
    render(h(KennisVoorstellen));
    await screen.findByText("Leidraad Invordering 2008 (BWBR0024096)");
    fireEvent.click(rij("v1").querySelector("[data-kennisvoorstel-afwijzen]")!);
    const wijsAf = rij("v1").querySelector("[data-kennisvoorstel-wijs-af]") as HTMLButtonElement;
    expect(wijsAf.disabled).toBe(false);
    fireEvent.change(rij("v1").querySelector("[data-reden]")!, { target: { value: "Geen vastgesteld beleid." } });
    fireEvent.click(wijsAf);
    expect(await screen.findByText(/niet vastgelegd|andere beheerder/)).toBeTruthy();
    expect(api.beslisKennisvoorstel).toHaveBeenCalledWith("v1", { besluit: "afgewezen", reden: "Geen vastgesteld beleid." });
  });

  it("zegt het als er niets wacht, en een laadfout met opnieuw proberen", async () => {
    api.lijstBeheerKennisvoorstellen.mockResolvedValueOnce([]);
    render(h(KennisVoorstellen));
    expect(await screen.findByText(/Geen voorstellen die op een besluit wachten/)).toBeTruthy();
    cleanup();
    api.lijstBeheerKennisvoorstellen.mockRejectedValueOnce(new Error("weg"));
    render(h(KennisVoorstellen));
    expect(await screen.findByText(/niet worden geladen/)).toBeTruthy();
  });
});

describe("een document als bron (T2)", () => {
  it("toont de gegevens en de passage, en leest het document pas bij openen", async () => {
    api.lijstBeheerKennisvoorstellen.mockResolvedValue([voorstel({
      id: "d1", bronsoort: "document", titel: "Werkinstructie uitstel",
      gegevens: { document_id: "doc1", eenheid: "pagina", paginas: 5,
        kennis: { soort: "beleid", versie: "3", datum: "2026-03-12", geldig_tot: "", vaststeller: "MT Invordering" } },
      herkomst: [{ gesprek_id: "g1", run_id: "r1", nr: 1, citaat: "€ 90.000", oordeel: "niet_in_de_bron", peildatum: "",
        toelichting: "", door: "ada", op: "2026-12-04T10:00:00Z", passage: { pagina: 4, tekst: "tot € 90.000 online" } }],
    })]);
    api.haalVoorstelPaginas.mockImplementation(async (_id: string, n: number) => [{ nummer: n, tekst: `Tekst van pagina ${n}` }]);
    render(h(KennisVoorstellen));
    await screen.findByText("Werkinstructie uitstel");
    expect(rij("d1").textContent).toContain("vastgesteld door MT Invordering");
    expect(rij("d1").textContent).toContain("Pagina 4: “tot € 90.000 online”");
    expect(rij("d1").querySelector("[data-kennisvoorstel-opnemen]")!.textContent).toBe("Opnemen…");
    expect(api.haalVoorstelPaginas).not.toHaveBeenCalled();
    const lezen = rij("d1").querySelector("[data-kennisvoorstel-document]") as HTMLDetailsElement;
    lezen.open = true;
    fireEvent(lezen, new Event("toggle"));
    expect(await screen.findByText("Tekst van pagina 4")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Volgende pagina"));
    expect(await screen.findByText("Tekst van pagina 5")).toBeTruthy();
    expect(api.haalVoorstelPaginas).toHaveBeenLastCalledWith("d1", 5);
  });

  it("een laat antwoord van een pagina die je verliet, komt niet in beeld (FC3)", async () => {
    api.lijstBeheerKennisvoorstellen.mockResolvedValue([voorstel({ id: "d3", bronsoort: "document", titel: "Traag",
      gegevens: { document_id: "doc3", paginas: 3 }, herkomst: [] })]);
    const los: Record<number, () => void> = {};
    api.haalVoorstelPaginas.mockImplementation((_id: string, n: number) =>
      new Promise((r) => { los[n] = () => r([{ nummer: n, tekst: `Tekst van pagina ${n}` }]); }));
    render(h(KennisVoorstellen));
    await screen.findByText("Traag");
    const lezen = rij("d3").querySelector("[data-kennisvoorstel-document]") as HTMLDetailsElement;
    lezen.open = true;
    fireEvent(lezen, new Event("toggle"));
    await waitFor(() => expect(los[1]).toBeDefined());
    fireEvent.click(screen.getByLabelText("Volgende pagina"));
    await waitFor(() => expect(los[2]).toBeDefined());
    await act(async () => { los[2](); });
    expect(await screen.findByText("Tekst van pagina 2")).toBeTruthy();
    await act(async () => { los[1](); });
    expect(screen.queryByText("Tekst van pagina 1")).toBeNull();
    expect(rij("d3").querySelector("[data-kennisvoorstel-tekst]")!.textContent).toBe("Tekst van pagina 2");
  });

  it("een leesfout staat in het blok", async () => {
    api.lijstBeheerKennisvoorstellen.mockResolvedValue([voorstel({ id: "d2", bronsoort: "document", titel: "Weg",
      gegevens: { document_id: "doc2", paginas: 1 }, herkomst: [] })]);
    api.haalVoorstelPaginas.mockRejectedValue({ status: 409, message: "Het document van dit voorstel bestaat niet meer." });
    render(h(KennisVoorstellen));
    await screen.findByText("Weg");
    const lezen = rij("d2").querySelector("[data-kennisvoorstel-document]") as HTMLDetailsElement;
    lezen.open = true;
    fireEvent(lezen, new Event("toggle"));
    expect(await screen.findByText(/bestaat niet meer|niet worden gelezen/)).toBeTruthy();
  });
});

describe("opnemen en aanvulling (T3)", () => {
  const doc = () => voorstel({ id: "d1", bronsoort: "document", titel: "Werkinstructie uitstel",
    gegevens: { document_id: "doc1", paginas: 5, kennis: { soort: "beleid", versie: "3", datum: "2026-03-12", geldig_tot: "", vaststeller: "MT" } },
    herkomst: [] });
  const stukken = [{ id: "k1", titel: "Werkinstructie uitstel", status: "klaar", kennisbank: { versie: "2" } },
    { id: "k0", titel: "Oud", status: "ingetrokken", kennisbank: { versie: "1" } }] as never;

  it("neemt een document op met de gegevens uit het voorstel, eventueel als nieuwe versie", async () => {
    api.lijstBeheerKennisvoorstellen.mockResolvedValue([doc()]);
    const opgenomen = vi.fn();
    render(h(KennisVoorstellen, { stukken, onOpgenomen: opgenomen }));
    await screen.findByText("Werkinstructie uitstel");
    fireEvent.click(rij("d1").querySelector("[data-kennisvoorstel-opnemen]")!);
    const opties = [...rij("d1").querySelectorAll("[data-opnemen-vervangt] option")].map((o) => o.textContent);
    expect(opties).toEqual(["Geen: een nieuw stuk", "Werkinstructie uitstel (versie 2)"]);
    fireEvent.change(rij("d1").querySelector("[data-opnemen-versie]")!, { target: { value: "" } });
    fireEvent.click(rij("d1").querySelector("[data-kennisvoorstel-neem-op]")!);
    expect(await screen.findByText("Vul de versie in.")).toBeTruthy();
    fireEvent.change(rij("d1").querySelector("[data-opnemen-versie]")!, { target: { value: "3" } });
    fireEvent.change(rij("d1").querySelector("[data-opnemen-vervangt]")!, { target: { value: "k1" } });
    fireEvent.click(rij("d1").querySelector("[data-kennisvoorstel-neem-op]")!);
    await waitFor(() => expect(api.beslisKennisvoorstel).toHaveBeenCalledWith("d1", { besluit: "opgenomen",
      titel: "Werkinstructie uitstel", kennissoort: "beleid", versie: "3", datum: "2026-03-12", vervangt: "k1", reden: "" }));
    await waitFor(() => expect(opgenomen).toHaveBeenCalled());
  });

  it("vraagt een aanvulling met een reden", async () => {
    api.lijstBeheerKennisvoorstellen.mockResolvedValue([doc()]);
    render(h(KennisVoorstellen));
    await screen.findByText("Werkinstructie uitstel");
    fireEvent.click(rij("d1").querySelector("[data-kennisvoorstel-aanvulling]")!);
    // De reden is verplicht: zolang het veld leeg is, staat de knop uit (FC8).
    expect((rij("d1").querySelector("[data-kennisvoorstel-wijs-af]") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(rij("d1").querySelector("[data-reden]")!, { target: { value: "  " } });
    expect((rij("d1").querySelector("[data-kennisvoorstel-wijs-af]") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(rij("d1").querySelector("[data-reden]")!, { target: { value: "Vul de einddatum in." } });
    fireEvent.click(rij("d1").querySelector("[data-kennisvoorstel-wijs-af]")!);
    await waitFor(() => expect(api.beslisKennisvoorstel).toHaveBeenCalledWith("d1", { besluit: "aanvulling", reden: "Vul de einddatum in." }));
  });

  it("noemt een besluit met het juiste woord", async () => {
    api.lijstBeheerKennisvoorstellen.mockResolvedValue([voorstel({ id: "a1", titel: "Gevraagd", status: "aanvulling_gevraagd",
      besluit: { besluit: "aanvulling", reden: "Welke versie?", door: "bob", op: "2026-12-05T09:00:00Z" } })]);
    render(h(KennisVoorstellen));
    await screen.findByText("Gevraagd");
    expect(rij("a1").textContent).toContain("Aanvulling gevraagd door bob");
  });
});
