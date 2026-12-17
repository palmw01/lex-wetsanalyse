// @vitest-environment happy-dom
//
// Het rapport van een contenttoets naast het gesprek (C6, C7): de content met elke bewering gemarkeerd, de telling als
// filter, en per bevinding het oordeel van de mens (eens/oneens, het voorstel overnemen, aanpassen of afwijzen, met een
// reden), bewaard op het bericht. De tekst kan met de overgenomen voorstellen erin, en gaat als Markdown mee.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ContenttoetsBlok, Toetsbesluit, ToetsbesluitInvoer } from "@/lib/contenttoets";

const api = vi.hoisted(() => ({ haalToetsbesluiten: vi.fn(), zetToetsbesluit: vi.fn(), downloadTekst: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { ContenttoetsPaneel } from "./ContenttoetsPaneel";

const vp = { iri: "urn:bwb:BWBR0024096:x", label: "Artikel 25.3a.1", jci: "", regeling: "Leidraad Invordering 2008" };
const toets = {
  soort: "contenttoets", door: "lex", content: "U betaalt in maximaal 24 maanden. Rente is verschuldigd.", peildatum: "2026-11-25",
  getoetst_tegen: ["Leidraad Invordering 2008"], voor_redacteur: ["[1] Zet 24 op 12."], niet_getoetst: [],
  bevindingen: [
    { nr: 1, citaat: "maximaal 24 maanden", begin: 13, eind: 32, oordeel: "mogelijk_onjuist", criterium: "J1",
      bronnen: [{ tekst: "maximaal twaalf maanden", vindplaats: vp }], toelichting: "", twijfel: "", voorstel: "maximaal 12 maanden" },
    { nr: 2, citaat: "Rente is verschuldigd", begin: 34, eind: 55, oordeel: "juist", criterium: "J1",
      bronnen: [], toelichting: "", twijfel: "", voorstel: "" },
  ],
  ontbreekt: [],
} as unknown as ContenttoetsBlok;

let besluiten: Toetsbesluit[];
beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  besluiten = [];
  api.haalToetsbesluiten.mockImplementation(async () => besluiten);
  api.zetToetsbesluit.mockImplementation(async (_g: string, _r: string, nr: number, i: ToetsbesluitInvoer) => {
    besluiten = [...besluiten.filter((b) => b.nr !== nr), { nr, oordeel: i.oordeel ?? null, voorstel: i.voorstel ?? null,
      tekst: i.tekst ?? "", reden: i.reden ?? "", door: "ada", op: "" }];
    return besluiten;
  });
  vi.stubGlobal("requestAnimationFrame", (f: FrameRequestCallback) => { f(0); return 0; });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const bericht = { gesprek_id: "g1", run_id: "r1" };
const beoordeling = (nr: number) => within(document.querySelector(`[data-toets-beoordeling="${nr}"]`) as HTMLElement);

describe("de tekst en de telling", () => {
  it("markeert elke bewering; een klik op een markering kiest haar bevinding, het filter dimt de rest", async () => {
    render(h(ContenttoetsPaneel, { toets }));
    const mark = document.querySelector('[data-toets-mark="1"]') as HTMLElement;
    expect(mark.getAttribute("data-oordeel")).toBe("mogelijk_onjuist");
    fireEvent.click(mark);
    fireEvent.keyDown(document.querySelector('[data-toets-mark="2"]')!, { key: "Enter" });
    fireEvent.click(document.querySelector('[data-toets-filter="juist"]')!);
    expect(mark.className).toContain("opacity-30");
    expect(document.querySelectorAll("[data-toetsbevinding]")).toHaveLength(1);
    fireEvent.click(document.querySelector('[data-toets-filter="juist"]')!);
    expect(document.querySelectorAll("[data-toetsbevinding]")).toHaveLength(2);
    fireEvent.click(screen.getByLabelText("Bevinding 1 in de tekst tonen"));
    // Zonder bericht valt er niets te beoordelen.
    expect(document.querySelector("[data-toets-beoordeling]")).toBeNull();
  });

  it("downloadt het rapport als Markdown", () => {
    render(h(ContenttoetsPaneel, { toets }));
    fireEvent.click(document.querySelector("[data-toets-download]")!);
    expect(api.downloadTekst).toHaveBeenCalledWith(expect.stringContaining("maximaal 24 maanden"), expect.stringMatching(/contenttoets/), "text/markdown");
  });
});

describe("het oordeel van de mens", () => {
  it("eens en overnemen; daarna de tekst met het voorstel erin", async () => {
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(api.haalToetsbesluiten).toHaveBeenCalledWith("g1", "r1"));
    expect(screen.getByText("Beoordeeld: 0 van 2")).toBeTruthy();
    fireEvent.click(beoordeling(1).getByText("Eens"));
    await waitFor(() => expect(beoordeling(1).getByText("Eens").getAttribute("aria-pressed")).toBe("true"));
    fireEvent.click(beoordeling(1).getByText("Overnemen"));
    await waitFor(() => expect(screen.getByText("Beoordeeld: 1 van 2")).toBeTruthy());
    expect(api.zetToetsbesluit).toHaveBeenLastCalledWith("g1", "r1", 1, { oordeel: "eens", voorstel: "overgenomen", tekst: "", reden: "" });
    expect(beoordeling(1).getByText(/Eens met Lex, voorstel overgenomen · ada/)).toBeTruthy();
    fireEvent.click(screen.getByLabelText(/Met de overgenomen voorstellen \(1\)/));
    const vervangen = document.querySelector('[data-toets-vervangen="1"]') as HTMLElement;
    expect(vervangen.querySelector("del")!.textContent).toBe("maximaal 24 maanden");
    expect(vervangen.querySelector("ins")!.textContent).toBe("maximaal 12 maanden");
    // Nog eens drukken neemt het terug.
    fireEvent.click(beoordeling(1).getByText("Eens"));
    await waitFor(() => expect(api.zetToetsbesluit).toHaveBeenLastCalledWith("g1", "r1", 1, expect.objectContaining({ oordeel: null })));
  });

  it("aanpassen begint met het voorstel van Lex en bewaart jouw tekst", async () => {
    render(h(ContenttoetsPaneel, { toets, bericht }));
    fireEvent.click(beoordeling(1).getByText("Afwijzen"));
    await waitFor(() => expect(beoordeling(1).getByText("Afwijzen").getAttribute("aria-pressed")).toBe("true"));
    fireEvent.click(beoordeling(1).getByText("Aanpassen"));
    // Tijdens het schrijven is Aanpassen de keuze in beeld, niet meer de bewaarde Afwijzen.
    expect(beoordeling(1).getByText("Aanpassen").getAttribute("aria-pressed")).toBe("true");
    expect(beoordeling(1).getByText("Afwijzen").getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(beoordeling(1).getByText("Annuleren"));
    expect(beoordeling(1).getByText("Afwijzen").getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(beoordeling(1).getByText("Aanpassen"));
    const veld = beoordeling(1).getByLabelText("Jouw tekst") as HTMLTextAreaElement;
    expect(veld.value).toBe("maximaal 12 maanden");
    fireEvent.click(beoordeling(1).getByText("Annuleren"));
    fireEvent.click(beoordeling(1).getByText("Aanpassen"));
    fireEvent.change(beoordeling(1).getByLabelText("Jouw tekst"), { target: { value: " ten hoogste 12 maanden " } });
    fireEvent.click(beoordeling(1).getByText("Bewaar"));
    expect(await screen.findByText("ten hoogste 12 maanden")).toBeTruthy();
    expect(api.zetToetsbesluit).toHaveBeenLastCalledWith("g1", "r1", 1, { oordeel: null, voorstel: "aangepast", tekst: "ten hoogste 12 maanden", reden: "" });
  });

  it("oneens of afwijzen vraagt om een reden", async () => {
    render(h(ContenttoetsPaneel, { toets, bericht }));
    fireEvent.click(beoordeling(1).getByText("Afwijzen"));
    fireEvent.click(await beoordeling(1).findByText("Reden toevoegen"));
    fireEvent.change(beoordeling(1).getByLabelText("Waarom?"), { target: { value: " de leidraad is achterhaald " } });
    fireEvent.click(beoordeling(1).getByText("Bewaar"));
    expect(await beoordeling(1).findByText("de leidraad is achterhaald")).toBeTruthy();
    fireEvent.click(beoordeling(1).getByText("Reden wijzigen"));
    fireEvent.click(beoordeling(1).getByText("Annuleren"));
    fireEvent.click(beoordeling(2).getByText("Oneens"));
    expect(await beoordeling(2).findByText("Reden toevoegen")).toBeTruthy();
  });

  it("een keuze die loopt zet de keuzes van die bevinding uit; een later antwoord van een andere bevinding wint niet (FC5)", async () => {
    let los1: (() => void) | undefined;
    api.zetToetsbesluit.mockImplementation(async (_g: string, _r: string, nr: number, i: ToetsbesluitInvoer) => {
      const eigen = { nr, oordeel: i.oordeel ?? null, voorstel: i.voorstel ?? null, tekst: "", reden: "", door: "ada", op: "" };
      // De api rekende bevinding 1 vóór bevinding 2: zijn lijst kent 2 nog niet.
      if (nr === 1) { await new Promise<void>((r) => { los1 = r; }); return [eigen]; }
      return [{ ...eigen, nr: 1, oordeel: null }, eigen];
    });
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(api.haalToetsbesluiten).toHaveBeenCalled());
    fireEvent.click(beoordeling(1).getByText("Eens"));
    fireEvent.click(beoordeling(1).getByText("Eens"));
    await waitFor(() => expect((beoordeling(1).getByText("Oneens") as HTMLButtonElement).disabled).toBe(true));
    expect(api.zetToetsbesluit).toHaveBeenCalledTimes(1);
    fireEvent.click(beoordeling(2).getByText("Oneens"));
    await waitFor(() => expect(beoordeling(2).getByText("Oneens").getAttribute("aria-pressed")).toBe("true"));
    await act(async () => { los1?.(); });
    await waitFor(() => expect(beoordeling(1).getByText("Eens").getAttribute("aria-pressed")).toBe("true"));
    expect(beoordeling(2).getByText("Oneens").getAttribute("aria-pressed")).toBe("true");
    expect((beoordeling(1).getByText("Oneens") as HTMLButtonElement).disabled).toBe(false);
  });

  it("een besluit dat niet bewaard wordt, of besluiten die niet laden, zeggen het", async () => {
    api.haalToetsbesluiten.mockRejectedValue(new Error(""));
    api.zetToetsbesluit.mockRejectedValue({ status: 404, detail: "Het bericht bestaat niet meer." });
    render(h(ContenttoetsPaneel, { toets, bericht }));
    expect(await screen.findByText("De besluiten bij deze toets konden niet worden geladen.")).toBeTruthy();
    await act(async () => { fireEvent.click(beoordeling(2).getByText("Eens")); });
    expect(await screen.findByText("Het bericht bestaat niet meer.")).toBeTruthy();
  });
});

describe("een oordeel op beleid uit de kennisbank (T4)", () => {
  it("heet volgens beleid, en de bron opent als stuk uit de kennisbank", () => {
    const kb = "doc:4f1c2b9e-0000-4000-8000-00000000abcd:p2";
    const beleid = { ...toets, bevindingen: [{ ...toets.bevindingen[1], grond: "beleid",
      bronnen: [{ tekst: "kan online worden ingediend", vindplaats: { iri: kb, label: "Werkinstructie, versie 3, p. 2", jci: "", regeling: "Werkinstructie" } }] }] } as unknown as ContenttoetsBlok;
    render(h(ContenttoetsPaneel, { toets: beleid }));
    const b = document.querySelector('[data-toetsbevinding="2"]') as HTMLElement;
    expect(b.textContent).toContain("Juist volgens beleid");
    expect(b.querySelector('[data-grond="beleid"]')!.textContent).toContain("geen wettekst");
    expect(b.querySelector(`[data-document-vindplaats="${kb}"]`)!.textContent).toContain("Werkinstructie, versie 3, p. 2");
  });
});
