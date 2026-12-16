// @vitest-environment happy-dom
//
// Het ene annotatieoverzicht (plan annotaties-en-begrippen-scheiden A2/A3): de gedeelde lagen, of met een werkgebied de
// lagen van dat werkgebied met wat nog niet geannoteerd is; en de schil van /annotaties met de keuze van het werkgebied.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DocumentSamenvatting, WerkgebiedLagen } from "@/lib/types";

const api = vi.hoisted(() => ({
  lijstLagen: vi.fn(), lijstWerkgebiedLagen: vi.fn(), lijstWerkgebieden: vi.fn(),
  isApiError: (e: unknown) => !!e && typeof e === "object" && "status" in e,
  foutTekst: (_e: unknown, t: string) => t,
}));
vi.mock("@/lib/api", () => api);
const node = vi.hoisted(() => ({ verwijderAnnotatie: vi.fn(), terugzetten: vi.fn(), verwijderImpact: vi.fn() }));
vi.mock("@/lib/annotatieNode", async (orig) => ({
  ...(await orig<typeof import("@/lib/annotatieNode")>()),
  verwijderAnnotatie: node.verwijderAnnotatie,
  apiOpslag: { terugzetten: node.terugzetten, verwijderImpact: node.verwijderImpact },
}));
const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/annotaties", useSearchParams: () => new URLSearchParams() }));
vi.mock("@/lib/uiSpoor", () => ({ metSpoor: (_n: string, f: () => unknown) => f() }));
vi.mock("@/components/werkplek/AppSidebar", () => ({ AppSidebar: () => null }));

import { AnnotatieOverzicht } from "./AnnotatieOverzicht";
import { AnnotatiesClient } from "./AnnotatiesClient";

const doc = (extra: Partial<DocumentSamenvatting> = {}): DocumentSamenvatting => ({
  bron_iri: "urn:bwb:BWBR0004770/art9/lid2", snapshot_id: "s", slug: "l2", bwbId: "BWBR0004770", artikel: "9", lid: "2",
  citeertitel: "Invorderingswet 1990", werkgebied: "", status: "in_review", aantal_elementen: 2, te_beoordelen: 1,
  per_aandacht: {}, per_klasse: { Rechtssubject: 2 }, laatste_model: "",
  stand: { status: "te_doen", reden: "Beoordelen: 1 markering staat nog open." }, ...extra } as DocumentSamenvatting);
const WG: WerkgebiedLagen = { werkgebied_id: "wg", naam: "Invordering", lagen: [doc({ rol: "context" } as Partial<DocumentSamenvatting>)],
  totaal: 1, volledig: false, open_punten: ["Regeling X was niet te lezen."],
  eenheden: [
    { bron_iri: "urn:bwb:BWBR0004770/art9/lid4", label: "Artikel 9, lid 4", regeling: "Invorderingswet 1990",
      bwb_id: "BWBR0004770", rol: "analyseren", stand: { status: "nieuw" }, lagen: [] },
    { bron_iri: "urn:bwb:BWBR0004770/art9/lid5", label: "Artikel 9, lid 5", regeling: "Invorderingswet 1990",
      bwb_id: "BWBR0004770", rol: "analyseren", stand: { status: "zonder_markeringen" }, lagen: [] },
  ] };
afterEach(() => { cleanup(); vi.clearAllMocks(); });
const kaart = () => waitFor(() => { const a = document.querySelector("article"); if (!a) throw new Error("geen kaart"); return a; });

describe("AnnotatieOverzicht", () => {
  it("zonder werkgebied de gedeelde lagen; zonder lagen een lege zin", async () => {
    api.lijstLagen.mockResolvedValueOnce([]);
    const { unmount } = render(h(AnnotatieOverzicht, { weergave: "alle", onWeergave: vi.fn() }));
    expect(await screen.findByText(/Nog geen annotaties/)).toBeTruthy();
    unmount();
    api.lijstLagen.mockResolvedValue([doc()]);
    const onWeergave = vi.fn();
    render(h(AnnotatieOverzicht, { weergave: "te_doen", onWeergave }));
    expect(await kaart()).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Nog niet geannoteerd/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /^Alle/ }));
    expect(onWeergave).toHaveBeenCalledWith("alle");
  });

  it("met een werkgebied: per regeling de lagen, nog niet geannoteerd en zonder markeringen, en het open punt", async () => {
    api.lijstWerkgebiedLagen.mockResolvedValue(WG);
    const { container } = render(h(AnnotatieOverzicht, { werkgebiedId: "wg", weergave: "alle", onWeergave: vi.fn() }));
    await screen.findByText("Artikel 9, lid 4");
    expect(api.lijstWerkgebiedLagen).toHaveBeenCalledWith("wg", { mijn: false });
    expect(container.querySelector("[data-onvolledig]")!.textContent).toContain("Regeling X was niet te lezen.");
    expect(container.querySelector('[data-open-eenheid="nieuw"]')).toBeTruthy();
    expect(container.querySelector('[data-open-eenheid="leeg"]')!.textContent).toContain("Lex vond hier niets");
    expect(screen.getByRole("button", { name: /^Nog niet geannoteerd \(1\)/ })).toBeTruthy();
    // *Door mij bewerkt* vraagt opnieuw, met mijn.
    fireEvent.click(screen.getByRole("checkbox", { name: /Door mij bewerkt/ }));
    await waitFor(() => expect(api.lijstWerkgebiedLagen).toHaveBeenLastCalledWith("wg", { mijn: true }));
  });

  it("een werkgebied zonder bronnen zegt waar je begint, en een fout staat als melding", async () => {
    api.lijstWerkgebiedLagen.mockResolvedValueOnce({ ...WG, lagen: [], eenheden: [], volledig: true });
    const { unmount } = render(h(AnnotatieOverzicht, { werkgebiedId: "wg", weergave: "alle", onWeergave: vi.fn() }));
    expect(await screen.findByText(/nog geen bronnen om te annoteren/)).toBeTruthy();
    unmount();
    api.lijstWerkgebiedLagen.mockRejectedValueOnce({ status: 503, detail: "graaf weg" });
    render(h(AnnotatieOverzicht, { werkgebiedId: "wg", weergave: "alle", onWeergave: vi.fn() }));
    expect(await screen.findByText("graaf weg (503)")).toBeTruthy();
  });

  it("met Door mij bewerkt geen open eenheden: die heeft niemand bewerkt", async () => {
    api.lijstWerkgebiedLagen.mockResolvedValue(WG);
    const { container } = render(h(AnnotatieOverzicht, { werkgebiedId: "wg", weergave: "alle", onWeergave: vi.fn() }));
    await screen.findByText("Artikel 9, lid 4");
    fireEvent.click(screen.getByRole("checkbox", { name: /Door mij bewerkt/ }));
    await waitFor(() => expect(container.querySelector("[data-open-eenheid]")).toBeNull());
    expect(screen.getByRole("button", { name: /^Nog niet geannoteerd \(0\)/ })).toBeTruthy();
  });

  it("met Door mij bewerkt en niets van jou: geen zin over ontbrekende bronnen", async () => {
    api.lijstWerkgebiedLagen.mockResolvedValue({ ...WG, lagen: [], totaal: 0, eenheden: [], volledig: true });
    render(h(AnnotatieOverzicht, { werkgebiedId: "wg", weergave: "alle", onWeergave: vi.fn() }));
    await screen.findByText(/nog geen bronnen om te annoteren/);
    fireEvent.click(screen.getByRole("checkbox", { name: /Door mij bewerkt/ }));
    expect(await screen.findByText("Je bewerkte in dit werkgebied nog geen annotatie.")).toBeTruthy();
  });

  it("verwijderen in een werkgebied laadt opnieuw: de bepaling staat weer onder Nog niet geannoteerd", async () => {
    api.lijstWerkgebiedLagen.mockResolvedValueOnce(WG).mockResolvedValueOnce({ ...WG, lagen: [], totaal: 0 });
    node.verwijderImpact.mockResolvedValue({ lagen: 1, markeringen: 2, beoordeeld: 0, historie: 0, relaties: 0, begrippen: [], regels: [], bewaartermijn_dagen: 30 });
    node.verwijderAnnotatie.mockResolvedValue({ prullenbak: { id: "p1", bewaartermijn_dagen: 30 } });
    render(h(AnnotatieOverzicht, { werkgebiedId: "wg", weergave: "alle", onWeergave: vi.fn() }));
    await kaart();
    fireEvent.click(screen.getByRole("button", { name: "Annotatie verwijderen" }));
    const dialoog = await screen.findByRole("dialog");
    fireEvent.click([...dialoog.querySelectorAll("button")].find((b) => /verwijder/i.test(b.textContent ?? "") && !/annuleren/i.test(b.textContent ?? ""))!);
    await waitFor(() => expect(api.lijstWerkgebiedLagen).toHaveBeenCalledTimes(2));
  });

  it("zoeken zonder treffer zegt het", async () => {
    api.lijstLagen.mockResolvedValue([doc()]);
    render(h(AnnotatieOverzicht, { weergave: "alle", onWeergave: vi.fn() }));
    await kaart();
    fireEvent.change(screen.getByLabelText("Zoeken in annotaties"), { target: { value: "zzz" } });
    expect(screen.getByText("Geen annotatie die hierop past.")).toBeTruthy();
  });

  it("verwijderen gaat via de bevestiging; daarna de melding met terugzetten", async () => {
    api.lijstLagen.mockResolvedValue([doc()]);
    node.verwijderImpact.mockResolvedValue({ lagen: 1, markeringen: 2, beoordeeld: 0, historie: 0, relaties: 0, begrippen: [], regels: [], bewaartermijn_dagen: 30 });
    node.verwijderAnnotatie.mockResolvedValue({ prullenbak: { id: "p1", bewaartermijn_dagen: 30 } });
    node.terugzetten.mockResolvedValue({});
    const { container } = render(h(AnnotatieOverzicht, { weergave: "alle", onWeergave: vi.fn() }));
    await kaart();
    fireEvent.click(screen.getByRole("button", { name: "Annotatie verwijderen" }));
    const dialoog = await screen.findByRole("dialog");
    const knoppen = dialoog.querySelectorAll("button");
    fireEvent.click([...knoppen].find((b) => /verwijder/i.test(b.textContent ?? "") && !/annuleren/i.test(b.textContent ?? ""))!);
    await waitFor(() => expect(container.querySelector("[data-verwijderd-melding]")).toBeTruthy());
    fireEvent.click(container.querySelector("[data-terugzetten]")!);
    await waitFor(() => expect(node.terugzetten).toHaveBeenCalledWith("p1"));
    expect(await screen.findByText(/is teruggezet/)).toBeTruthy();
  });
});

describe("AnnotatiesClient", () => {
  it("kiest een werkgebied: de URL volgt, en terug naar alle werkgebieden verlaat Nog niet geannoteerd", async () => {
    api.lijstWerkgebieden.mockResolvedValue([{ id: "wg", naam: "Invordering" }]);
    api.lijstLagen.mockResolvedValue([doc()]);
    api.lijstWerkgebiedLagen.mockResolvedValue(WG);
    render(h(AnnotatiesClient, { beginWeergave: "alle" }));
    const keuze = await screen.findByLabelText("Werkgebied");
    await screen.findByRole("option", { name: "Invordering" });
    fireEvent.change(keuze, { target: { value: "wg" } });
    expect(router.replace).toHaveBeenLastCalledWith("/annotaties?werkgebied=wg", { scroll: false });
    fireEvent.click(await screen.findByRole("button", { name: /^Nog niet geannoteerd/ }));
    expect(router.replace).toHaveBeenLastCalledWith("/annotaties?weergave=niet-geannoteerd&werkgebied=wg", { scroll: false });
    fireEvent.change(screen.getByLabelText("Werkgebied"), { target: { value: "" } });
    expect(router.replace).toHaveBeenLastCalledWith("/annotaties", { scroll: false });
  });

  it("een werkgebied dat niet in de lijst staat heet *Dit werkgebied*; de lijst faalt stil", async () => {
    api.lijstWerkgebieden.mockRejectedValue(new Error("weg"));
    api.lijstWerkgebiedLagen.mockResolvedValue(WG);
    render(h(AnnotatiesClient, { beginWeergave: "alle", beginWerkgebied: "ander" }));
    expect(await screen.findByRole("option", { name: "Dit werkgebied" })).toBeTruthy();
  });
});
