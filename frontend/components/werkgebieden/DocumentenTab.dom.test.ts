// @vitest-environment happy-dom
//
// De tab *Documenten* van een werkgebied (ADR-019, plan fase 5, 5e): de gedeelde documenten, delen met de melding,
// en privé maken en verwijderen alleen voor wie uploadde.
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EigenDocument } from "@/lib/documenten";

const api = vi.hoisted(() => ({
  lijstWerkgebiedDocumenten: vi.fn(), uploadDocument: vi.fn(), maakDocumentPrive: vi.fn(), verwijderDocument: vi.fn(),
  haalDocumentStand: vi.fn(), lijstDocumenten: vi.fn(), haalDocument: vi.fn(), koppelDocument: vi.fn(), ontkoppelDocument: vi.fn(), deelDocument: vi.fn(),
  foutTekst: (_e: unknown, standaard: string) => standaard,
}));
vi.mock("@/lib/api", () => api);
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { userid: "ada" } } }) }));

import { DocumentenTab } from "./DocumentenTab";
import { vergeetDocumentStand } from "@/lib/useBijlagen";

const doc = (over: Partial<EigenDocument> = {}): EigenDocument => ({
  id: "d1", eigenaar: "ada", scope: "werkgebied", werkgebied_id: "wg1", titel: "Werkinstructie", bestandsnaam: "wi.pdf",
  grootte: 2048, paginas: 3, eenheid: "pagina", tokens_geschat: 900, status: "klaar", weigerreden: null,
  geupload_op: "2026-12-03T10:00:00+00:00", laatst_gebruikt_op: null, verloopt_op: null, verwijderd_op: null,
  verwijderd_door: null, beelden: null, gesprekken: [], ...over,
});

beforeEach(() => {
  vergeetDocumentStand();
  localStorage.clear();
  api.haalDocumentStand.mockResolvedValue({ aan: true, formaten: ["application/pdf"], beleid: {
    max_mb: 20, max_paginas: 300, max_per_gesprek: 10, max_per_gebruiker: 50, max_mb_per_gebruiker: 500, bewaardagen: 90, max_kennisbank: 200, max_mb_kennisbank: 2000 } });
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("de tab Documenten van een werkgebied", () => {
  it("toont de gedeelde documenten; alleen bij een eigen document staan privé maken en verwijderen", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValue([
      doc(), doc({ id: "d2", eigenaar: "bob", titel: "Memo van Bob" }),
      doc({ id: "d3", titel: "Oud", status: "verwijderd", verwijderd_op: "2026-12-02T10:00:00+00:00" }),
    ]);
    const { container } = render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(container.querySelector("[data-gedeeld-document='d1']")).toBeTruthy());
    expect(api.lijstWerkgebiedDocumenten).toHaveBeenCalledWith("wg1", true);
    const eigen = container.querySelector("[data-gedeeld-document='d1']")!;
    const ander = container.querySelector("[data-gedeeld-document='d2']")!;
    expect(eigen.textContent).toContain("gedeeld door jou");
    expect(ander.textContent).toContain("gedeeld door bob");
    expect(eigen.textContent).toContain("Maak privé");
    expect(ander.textContent).not.toContain("Maak privé");
    expect(container.querySelector("[data-documenten-verwijderd]")!.textContent).toContain("Oud");
    expect(screen.getAllByText(/Iedere gebruiker van Lex kan dit document lezen/).length).toBeGreaterThan(0);
  });

  it("privé maken vraagt een tweede klik en laadt opnieuw", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValueOnce([doc()]).mockResolvedValue([]);
    api.maakDocumentPrive.mockResolvedValue(doc({ scope: "gebruiker", werkgebied_id: null }));
    render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByText("Maak privé"));
    fireEvent.click(await screen.findByText("Weer privé?"));
    await waitFor(() => expect(api.maakDocumentPrive).toHaveBeenCalledWith("d1"));
    expect(await screen.findByText(/is weer privé/)).toBeTruthy();
    expect(await screen.findByText(/Nog geen gedeelde documenten/)).toBeTruthy();
  });

  it("verwijderen vraagt een tweede klik; een fout staat in een melding", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValueOnce([doc()]).mockResolvedValue([doc({ status: "verwijderd", verwijderd_op: "2026-12-03T12:00:00+00:00" })]);
    api.verwijderDocument.mockResolvedValue(doc({ status: "verwijderd" }));
    const { container } = render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByText("Verwijderen"));
    fireEvent.click(await screen.findByText("Definitief verwijderen?"));
    await waitFor(() => expect(api.verwijderDocument).toHaveBeenCalledWith("d1"));
    expect(await screen.findByText(/is verwijderd/)).toBeTruthy();
    await waitFor(() => expect(container.querySelector("[data-documenten-verwijderd]")).toBeTruthy());
  });

  it("een document dat nog verwerkt wordt, peilt tot het klaar is", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    api.lijstWerkgebiedDocumenten.mockResolvedValueOnce([doc({ status: "verwerken" })]).mockResolvedValue([doc()]);
    render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    await screen.findByText("Verwerken");
    await vi.advanceTimersByTimeAsync(2000);
    await waitFor(() => expect(api.lijstWerkgebiedDocumenten).toHaveBeenCalledTimes(2));
    vi.useRealTimers();
  });

  it("privé maken dat mislukt, zegt dat", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValue([doc()]);
    api.maakDocumentPrive.mockRejectedValue(new Error("nee"));
    render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByText("Maak privé"));
    fireEvent.click(await screen.findByText("Weer privé?"));
    expect(await screen.findByText("Het document is niet privé gemaakt.")).toBeTruthy();
  });

  it("delen gaat met de melding en uploadt in het werkgebied", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValueOnce([]).mockResolvedValue([doc()]);
    api.uploadDocument.mockResolvedValue(doc());
    const { container } = render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    await screen.findByText(/Nog geen gedeelde documenten/);
    const veld = container.querySelector<HTMLInputElement>("[data-bestandsveld]")!;
    Object.defineProperty(veld, "files", { value: [new File(["%PDF"], "wi.pdf", { type: "application/pdf" })], configurable: true });
    fireEvent.change(veld);
    expect(container.querySelector("[data-upload-akkoord] [data-delen-melding]")).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByText("1 document delen"));
    await waitFor(() => expect(api.uploadDocument).toHaveBeenCalledWith(expect.any(File), "wg1"));
    expect(await screen.findByText(/Gedeeld in dit werkgebied/)).toBeTruthy();
  });

  it("tijdens het delen staat de paperclip uit en zegt een regel wat er gebeurt (FC7)", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValue([]);
    let klaar!: () => void;
    api.uploadDocument.mockImplementation(() => new Promise((r) => { klaar = () => r(doc()); }));
    const { container } = render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    await screen.findByText(/Nog geen gedeelde documenten/);
    const veld = container.querySelector<HTMLInputElement>("[data-bestandsveld]")!;
    Object.defineProperty(veld, "files", { value: [new File(["%PDF"], "a.pdf", { type: "application/pdf" }),
      new File(["%PDF"], "b.pdf", { type: "application/pdf" })], configurable: true });
    fireEvent.change(veld);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByText("2 documenten delen"));
    await waitFor(() => expect(container.querySelector("[data-documenten-bezig]")?.textContent).toBe("a.pdf uploaden (1 van 2)…"));
    expect((container.querySelector("[data-paperclip]") as HTMLButtonElement).disabled).toBe(true);
    expect(container.querySelector("[aria-live]")?.textContent).toContain("a.pdf uploaden");
    await act(async () => { klaar(); });
    await waitFor(() => expect(container.querySelector("[data-documenten-bezig]")?.textContent).toBe("b.pdf uploaden (2 van 2)…"));
    await act(async () => { klaar(); });
    await waitFor(() => expect(container.querySelector("[data-documenten-bezig]")).toBeNull());
    expect((container.querySelector("[data-paperclip]") as HTMLButtonElement).disabled).toBe(false);
  });

  it("een weigering bij het delen staat in een melding, met het bestand", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValue([]);
    api.uploadDocument.mockRejectedValue({ status: 415, detail: "De inhoud van dit bestand is geen PDF." });
    const { container } = render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    await screen.findByText(/Nog geen gedeelde documenten/);
    const veld = container.querySelector<HTMLInputElement>("[data-bestandsveld]")!;
    Object.defineProperty(veld, "files", { value: [new File(["x"], "nep.pdf", { type: "application/pdf" })], configurable: true });
    fireEvent.change(veld);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByText("1 document delen"));
    expect(await screen.findByText(/nep\.pdf:/)).toBeTruthy();
  });

  it("een fout bij het laden zegt dat, met opnieuw proberen", async () => {
    api.lijstWerkgebiedDocumenten.mockRejectedValue(new Error("weg"));
    render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    expect((await screen.findAllByText(/konden niet worden geladen|kon niet worden geladen/)).length).toBeGreaterThan(0);
    expect(screen.getByText("Opnieuw proberen")).toBeTruthy();
  });

  it("een eigen privé-document dat er al is, delen: kiezen, de melding, en dan PUT met het werkgebied", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValueOnce([]).mockResolvedValue([doc({ id: "p1", titel: "Eigen notitie" })]);
    api.lijstDocumenten.mockResolvedValue([
      doc({ id: "p1", titel: "Eigen notitie", scope: "gebruiker", werkgebied_id: null }),
      doc({ id: "p2", titel: "Al gedeeld" }),
      doc({ id: "p3", titel: "Nog bezig", scope: "gebruiker", werkgebied_id: null, status: "verwerken" }),
    ]);
    api.deelDocument.mockResolvedValue(doc({ id: "p1", titel: "Eigen notitie" }));
    const { container } = render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByText("Eigen document delen"));
    const keuze = await waitFor(() => {
      const k = container.querySelector("[data-delen-keuze] select");
      expect(k).toBeTruthy();
      return k as HTMLSelectElement;
    });
    expect([...keuze.options].map((o) => o.textContent)).toEqual(["Eigen notitie"]);
    expect(container.querySelector("[data-delen-keuze] [data-delen-melding]")!.textContent).toContain("Iedere gebruiker van Lex");
    fireEvent.click(screen.getByText("Delen"));
    await waitFor(() => expect(api.deelDocument).toHaveBeenCalledWith("p1", "wg1"));
    expect(await screen.findByText(/Eigen notitie is gedeeld in dit werkgebied/)).toBeTruthy();
    expect(container.querySelector("[data-delen-keuze]")).toBeNull();
  });

  it("zonder privé-document zegt de keuze dat; een geweigerd delen staat in de keuze", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValue([]);
    api.lijstDocumenten.mockResolvedValueOnce([]);
    render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByText("Eigen document delen"));
    expect(await screen.findByText(/geen privé-document om te delen/)).toBeTruthy();
    fireEvent.click(screen.getByText("Annuleren"));
    api.lijstDocumenten.mockResolvedValueOnce([doc({ id: "p1", scope: "gebruiker", werkgebied_id: null })]);
    api.deelDocument.mockRejectedValue(new Error("403"));
    fireEvent.click(await screen.findByText("Eigen document delen"));
    fireEvent.click(await screen.findByText("Delen"));
    expect(await screen.findByText("Het document is niet gedeeld.")).toBeTruthy();
  });

  it("als je documenten niet laden, sluit de keuze met een melding", async () => {
    api.lijstWerkgebiedDocumenten.mockResolvedValue([]);
    api.lijstDocumenten.mockRejectedValue(new Error("weg"));
    render(h(DocumentenTab, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByText("Eigen document delen"));
    expect(await screen.findByText("Je documenten konden niet worden geladen.")).toBeTruthy();
  });
});
