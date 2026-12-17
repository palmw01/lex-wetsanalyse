// @vitest-environment happy-dom
//
// Behouden op beleid (plan contenttoets-bronnen, T1): bij "niet in de bron" houdt de redacteur de bewering aan en noemt
// hij de gepubliceerde regeling; dat maakt een kennisvoorstel. Alleen met de proefvlag documenten, alleen bij die
// bevinding, en zolang het voorstel open is ligt het besluit vast.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ContenttoetsBlok, Toetsbesluit } from "@/lib/contenttoets";
import type { Kennisvoorstel } from "@/lib/kennisvoorstel";

const api = vi.hoisted(() => ({
  haalToetsbesluiten: vi.fn(), zetToetsbesluit: vi.fn(), lijstMijnKennisvoorstellen: vi.fn(), dienKennisvoorstelIn: vi.fn(),
  trekKennisvoorstelTerug: vi.fn(), lijstDocumenten: vi.fn(), uploadDocument: vi.fn(), haalDocument: vi.fn(),
}));
const stand = vi.hoisted(() => ({ documentStand: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
vi.mock("@/lib/useBijlagen", async (orig) => ({ ...(await orig<typeof import("@/lib/useBijlagen")>()), ...stand }));

import { ContenttoetsPaneel } from "./ContenttoetsPaneel";

const toets = {
  soort: "contenttoets", door: "lex", content: "Uw schuld is niet hoger dan € 90.000. U betaalt in 12 maanden.",
  peildatum: "2026-12-01", getoetst_tegen: [], voor_redacteur: [], niet_getoetst: [], ontbreekt: [],
  bevindingen: [
    { nr: 1, citaat: "niet hoger dan € 90.000", begin: 12, eind: 36, oordeel: "niet_in_de_bron", criterium: "", bronnen: [],
      toelichting: "", twijfel: "", voorstel: "Waar komt € 90.000 vandaan?" },
    { nr: 2, citaat: "in 12 maanden", begin: 47, eind: 60, oordeel: "juist", criterium: "", bronnen: [], toelichting: "",
      twijfel: "", voorstel: "" },
  ],
} as unknown as ContenttoetsBlok;

const voorstel = (over: Partial<Kennisvoorstel> = {}): Kennisvoorstel => ({
  id: "v1", bronsoort: "regeling", status: "ingediend", titel: "Leidraad Invordering 2008 (BWBR0024096)",
  gegevens: { bwb_id: "BWBR0024096" }, besluit: null, ingediend_door: "ada", ingediend_op: "2026-12-04T10:00:00Z",
  bijgewerkt_op: "2026-12-04T10:00:00Z", indieners: ["ada"], aantal_toetsen: 1,
  herkomst: [{ gesprek_id: "g1", run_id: "r1", nr: 1, citaat: "niet hoger dan € 90.000", oordeel: "niet_in_de_bron",
    peildatum: "2026-12-01", toelichting: "", door: "ada", op: "2026-12-04T10:00:00Z" }],
  ...over,
});

let besluiten: Toetsbesluit[];
let voorstellen: Kennisvoorstel[];
beforeEach(() => {
  for (const f of [...Object.values(api), ...Object.values(stand)]) f.mockReset();
  besluiten = [];
  voorstellen = [];
  stand.documentStand.mockResolvedValue({ aan: true, beleid: null });
  api.haalToetsbesluiten.mockImplementation(async () => besluiten);
  api.lijstMijnKennisvoorstellen.mockImplementation(async () => voorstellen);
  api.dienKennisvoorstelIn.mockImplementation(async () => {
    voorstellen = [voorstel()];
    besluiten = [{ nr: 1, oordeel: "behouden", voorstel: null, tekst: "", reden: "", door: "ada", op: "", voorstel_id: "v1" }];
    return voorstellen[0];
  });
  api.trekKennisvoorstelTerug.mockImplementation(async () => { voorstellen = []; besluiten = []; return voorstel({ status: "teruggetrokken" }); });
});
afterEach(() => cleanup());

const bericht = { gesprek_id: "g1", run_id: "r1" };
const beoordeling = (nr: number) => within(document.querySelector(`[data-toets-beoordeling="${nr}"]`) as HTMLElement);
async function vind(sel: string): Promise<HTMLElement> {
  return waitFor(() => {
    const el = document.querySelector(sel) as HTMLElement | null;
    expect(el).not.toBeNull();
    return el!;
  });
}
const behoudKnop = (nr: number) => document.querySelector(`[data-toets-beoordeling="${nr}"] [data-toets-oordeel="behouden"]`);

describe("behouden op beleid", () => {
  it("staat alleen bij niet in de bron, en alleen met de proefvlag", async () => {
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    expect(behoudKnop(2)).toBeNull();
    cleanup();
    stand.documentStand.mockResolvedValue({ aan: false, beleid: null });
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(api.haalToetsbesluiten).toHaveBeenCalled());
    expect(behoudKnop(1)).toBeNull();
  });

  it("toetst vooraf, vraagt de vrijgave, en dient dan in met de herkomst", async () => {
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    fireEvent.click(behoudKnop(1)!);
    // Behouden vervangt eens: er staat er nooit twee aan.
    expect(behoudKnop(1)!.getAttribute("aria-pressed")).toBe("true");
    expect(beoordeling(1).getByText("Eens").getAttribute("aria-pressed")).toBe("false");
    const indienen = document.querySelector("[data-behouden-indienen]") as HTMLButtonElement;
    expect(indienen.disabled).toBe(true);
    fireEvent.click(document.querySelector("[data-behouden-vrijgave]")!);
    fireEvent.click(indienen);
    expect(await screen.findByText(/Noem de regeling/)).toBeTruthy();
    fireEvent.change(document.querySelector("[data-behouden-link]")!, { target: { value: "1234" } });
    fireEvent.change(document.querySelector("[data-behouden-titel]")!, { target: { value: "" } });
    fireEvent.click(indienen);
    expect(await screen.findByText(/Een link begint met https/)).toBeTruthy();
    fireEvent.change(document.querySelector("[data-behouden-link]")!, { target: { value: "bwbr0024096" } });
    fireEvent.change(document.querySelector("[data-behouden-toelichting]")!, { target: { value: "Art. 25.5" } });
    fireEvent.click(indienen);
    await waitFor(() => expect(api.dienKennisvoorstelIn).toHaveBeenCalledWith({
      herkomst: { gesprek_id: "g1", run_id: "r1", nr: 1 },
      bron: { soort: "regeling", bwb_id: "bwbr0024096", url: "", citeertitel: "" }, toelichting: "Art. 25.5", vrijgave: true,
    }));
    const stand1 = await vind('[data-voorstel-stand="ingediend"]');
    expect(stand1.textContent).toContain("voorgesteld voor de graaf");
    // Eens of oneens kan pas na terugtrekken.
    expect((beoordeling(1).getByText("Eens") as HTMLButtonElement).disabled).toBe(true);
    expect(beoordeling(1).getByText(/Behouden op beleid ·/)).toBeTruthy();
    fireEvent.click(document.querySelector("[data-voorstel-terugtrekken]")!);
    await waitFor(() => expect(document.querySelector("[data-voorstel-stand]")).toBeNull());
    expect(api.trekKennisvoorstelTerug).toHaveBeenCalledWith("v1");
    expect((beoordeling(1).getByText("Eens") as HTMLButtonElement).disabled).toBe(false);
  });

  it("een fout van de api staat in het formulier", async () => {
    api.dienKennisvoorstelIn.mockRejectedValue({ status: 409, message: "Bij deze bewering staat al een voorstel." });
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    fireEvent.click(behoudKnop(1)!);
    fireEvent.change(document.querySelector("[data-behouden-titel]")!, { target: { value: "Leidraad Invordering 2008" } });
    fireEvent.click(document.querySelector("[data-behouden-vrijgave]")!);
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    expect(await screen.findByText(/niet ingediend|al een voorstel/)).toBeTruthy();
    fireEvent.click(beoordeling(1).getByText("Annuleren"));
    expect(document.querySelector("[data-behouden-formulier]")).toBeNull();
  });

  it("toont een besluit van de beheerder, en dan mag het oordeel weer anders", async () => {
    voorstellen = [voorstel({ status: "afgewezen", besluit: { besluit: "afgewezen", reden: "Geen vastgesteld beleid.", door: "bob", op: "2026-12-05T09:00:00Z" } })];
    besluiten = [{ nr: 1, oordeel: "behouden", voorstel: null, tekst: "", reden: "", door: "ada", op: "", voorstel_id: "v1" }];
    render(h(ContenttoetsPaneel, { toets, bericht }));
    const blok = await vind('[data-voorstel-stand="afgewezen"]');
    expect(blok.textContent).toContain("Geen vastgesteld beleid.");
    expect(document.querySelector("[data-voorstel-terugtrekken]")).toBeNull();
    expect((beoordeling(1).getByText("Eens") as HTMLButtonElement).disabled).toBe(false);
  });

  it("noemt een opgenomen regeling, en het oordeel van Lex blijft staan", async () => {
    voorstellen = [voorstel({ status: "opgenomen", besluit: { besluit: "opgenomen", waar: "graaf", link: "https://x/pull/1", reden: "", door: "bob", op: "2026-12-05T09:00:00Z" } })];
    besluiten = [{ nr: 1, oordeel: "behouden", voorstel: null, tekst: "", reden: "", door: "ada", op: "", voorstel_id: "v1" }];
    render(h(ContenttoetsPaneel, { toets, bericht }));
    const blok = await vind('[data-voorstel-stand="opgenomen"]');
    expect(blok.textContent).toContain("opgenomen in de graaf");
    expect(blok.textContent).toContain("Het oordeel van Lex blijft staan");
  });
});

describe("een document als bron (T2)", () => {
  const doc = (over: object = {}) => ({ id: "d1", titel: "Werkinstructie uitstel", status: "klaar", scope: "gebruiker", ...over });
  const vul = (attr: string, waarde: string) => fireEvent.change(document.querySelector(`[${attr}]`)!, { target: { value: waarde } });
  const gegevens = () => {
    vul("data-behouden-pagina", "4");
    vul("data-behouden-vaststeller", "MT Invordering");
    vul("data-behouden-versie", "3");
    vul("data-behouden-datum", "2026-03-12");
  };

  it("kiest een eigen document dat klaar is, en vraagt de gegevens voor de kennisbank", async () => {
    api.lijstDocumenten.mockResolvedValue([doc(), doc({ id: "d2", titel: "Nog bezig", status: "verwerken" }),
      doc({ id: "k1", titel: "Uit de kennisbank", scope: "platform" }), doc({ id: "d3", titel: "Gedeeld stuk", scope: "werkgebied" })]);
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    fireEvent.click(behoudKnop(1)!);
    fireEvent.click(document.querySelector('[data-behouden-keuze="bestaand"]')!);
    await screen.findByText("Werkinstructie uitstel");
    const opties = [...document.querySelectorAll("[data-behouden-document] option")].map((o) => o.textContent);
    expect(opties).toEqual(["Kies een document", "Werkinstructie uitstel", "Gedeeld stuk (gedeeld)"]);
    fireEvent.click(document.querySelector("[data-behouden-vrijgave]")!);
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    expect(await screen.findByText("Kies het document.")).toBeTruthy();
    vul("data-behouden-document", "d1");
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    expect(await screen.findByText(/pagina of het blok/)).toBeTruthy();
    gegevens();
    vul("data-behouden-passage", "tot € 90.000 online");
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    await waitFor(() => expect(api.dienKennisvoorstelIn).toHaveBeenCalled());
    expect(api.dienKennisvoorstelIn.mock.calls[0][0].bron).toEqual({ soort: "document", document_id: "d1", pagina: 4,
      passage: "tot € 90.000 online", titel: "", kennissoort: "beleid", versie: "3", datum: "2026-03-12", vaststeller: "MT Invordering" });
  });

  it("een nieuw bestand wordt eerst geüpload en verwerkt; een weigering staat in het formulier", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    api.uploadDocument.mockResolvedValue(doc({ id: "n1", status: "ontvangen" }));
    api.haalDocument.mockResolvedValueOnce(doc({ id: "n1", status: "verwerken" })).mockResolvedValueOnce(doc({ id: "n1" }));
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    fireEvent.click(behoudKnop(1)!);
    fireEvent.click(document.querySelector('[data-behouden-keuze="nieuw"]')!);
    fireEvent.click(document.querySelector("[data-behouden-vrijgave]")!);
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    expect(await screen.findByText("Kies een bestand.")).toBeTruthy();
    const bestand = new File(["%PDF-1.4"], "werkinstructie.pdf", { type: "application/pdf" });
    fireEvent.change(document.querySelector("[data-behouden-bestand]")!, { target: { files: [bestand] } });
    gegevens();
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    await vi.advanceTimersByTimeAsync(4000);
    await waitFor(() => expect(api.dienKennisvoorstelIn).toHaveBeenCalled());
    expect(api.uploadDocument).toHaveBeenCalledWith(bestand);
    expect(api.dienKennisvoorstelIn.mock.calls[0][0].bron.document_id).toBe("n1");
    vi.useRealTimers();
  });

  it("annuleren tijdens het verwerken breekt af: er wordt niets ingediend (FC1)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    api.uploadDocument.mockResolvedValue(doc({ id: "n3", status: "ontvangen" }));
    api.haalDocument.mockResolvedValue(doc({ id: "n3", status: "verwerken" }));
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    fireEvent.click(behoudKnop(1)!);
    fireEvent.click(document.querySelector('[data-behouden-keuze="nieuw"]')!);
    fireEvent.change(document.querySelector("[data-behouden-bestand]")!, { target: { files: [new File(["x"], "a.pdf", { type: "application/pdf" })] } });
    gegevens();
    fireEvent.click(document.querySelector("[data-behouden-vrijgave]")!);
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    await screen.findByText("Verwerken…");
    api.haalDocument.mockResolvedValue(doc({ id: "n3" }));
    fireEvent.click(beoordeling(1).getByText("Annuleren"));
    expect(document.querySelector("[data-behouden-formulier]")).toBeNull();
    await vi.advanceTimersByTimeAsync(5000);
    expect(api.dienKennisvoorstelIn).not.toHaveBeenCalled();
    vi.useRealTimers();
  });

  it("een fout bij het herladen na indienen zegt dat het voorstel wél is ingediend (FC2)", async () => {
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    fireEvent.click(behoudKnop(1)!);
    fireEvent.change(document.querySelector("[data-behouden-link]")!, { target: { value: "BWBR0024096" } });
    fireEvent.click(document.querySelector("[data-behouden-vrijgave]")!);
    api.haalToetsbesluiten.mockRejectedValue({ status: 502, detail: "Upstream onbereikbaar" });
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    expect(await screen.findByText(/Het voorstel is ingediend\. De stand kon niet worden bijgewerkt: Upstream onbereikbaar/)).toBeTruthy();
    expect(screen.queryByText(/niet ingediend/)).toBeNull();
    expect(document.querySelector("[data-behouden-formulier]")).toBeNull();
  });

  it("een geweigerd bestand dient niets in", async () => {
    api.uploadDocument.mockResolvedValue(doc({ id: "n2", status: "geweigerd", weigerreden: "Geen tekstlaag." }));
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await waitFor(() => expect(behoudKnop(1)).not.toBeNull());
    fireEvent.click(behoudKnop(1)!);
    fireEvent.click(document.querySelector('[data-behouden-keuze="nieuw"]')!);
    fireEvent.change(document.querySelector("[data-behouden-bestand]")!, { target: { files: [new File(["x"], "a.pdf", { type: "application/pdf" })] } });
    gegevens();
    fireEvent.click(document.querySelector("[data-behouden-vrijgave]")!);
    fireEvent.click(document.querySelector("[data-behouden-indienen]")!);
    expect(await screen.findByText("Geen tekstlaag.")).toBeTruthy();
    expect(api.dienKennisvoorstelIn).not.toHaveBeenCalled();
  });
});

describe("opnieuw toetsen (T5)", () => {
  it("zet na opname een nieuwe toets van dezelfde tekst klaar in het invoerveld", async () => {
    const { VulInContext } = await import("@/components/werkplek/ContextPaneel");
    voorstellen = [voorstel({ status: "opgenomen", besluit: { besluit: "opgenomen", waar: "kennisbank", reden: "", door: "bob", op: "2026-12-05T09:00:00Z" } })];
    besluiten = [{ nr: 1, oordeel: "behouden", voorstel: null, tekst: "", reden: "", door: "ada", op: "", voorstel_id: "v1" }];
    const vulIn = vi.fn();
    render(h(VulInContext.Provider, { value: vulIn }, h(ContenttoetsPaneel, { toets, bericht })));
    const knop = await vind("[data-voorstel-opnieuw]");
    fireEvent.click(knop);
    expect(vulIn).toHaveBeenCalledWith(`/contenttoets ${toets.content}`);
  });

  it("zonder werkplek geen knop", async () => {
    voorstellen = [voorstel({ status: "opgenomen", besluit: { besluit: "opgenomen", waar: "kennisbank", reden: "", door: "bob", op: "" } })];
    besluiten = [{ nr: 1, oordeel: "behouden", voorstel: null, tekst: "", reden: "", door: "ada", op: "", voorstel_id: "v1" }];
    render(h(ContenttoetsPaneel, { toets, bericht }));
    await vind('[data-voorstel-stand="opgenomen"]');
    expect(document.querySelector("[data-voorstel-opnieuw]")).toBeNull();
  });
});
