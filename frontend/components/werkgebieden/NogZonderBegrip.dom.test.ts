// @vitest-environment happy-dom
//
// *Nog zonder begrip* (plan begrippen-uit-markeringen, S2): de landing, de termen per blok, en per term één handeling
// tegelijk: een begrip maken, koppelen (ook als waarde) of geen begrip.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { BegripSamenvatting, DekkingElement } from "@/lib/types";

const api = vi.hoisted(() => ({
  haalDekking: vi.fn(), haalGroepen: vi.fn(), koppelElementen: vi.fn(), haalBegrip: vi.fn(), maakBegrip: vi.fn(),
  zetBuitenBehandeling: vi.fn(), zetTerugInBehandeling: vi.fn(),
  isApiError: (e: unknown) => typeof e === "object" && e !== null && "status" in e && "detail" in e,
  foutTekst: (_e: unknown, standaard: string) => standaard,
}));
vi.mock("@/lib/api", () => api);

import { NogZonderBegrip } from "./NogZonderBegrip";

const el = (id: string, tekst: string, klasse: string, extra: Partial<DekkingElement> = {}): DekkingElement => ({
  element_id: id, tekst, klasse, rol: "analyseren", stand: "te_verwerken", begrippen: [], buiten_behandeling: null,
  nieuw_sinds_run: false, ...extra,
});
const begrippen = [{ id: "T", status: "concept", inhoud: { naam: "termijn" } }] as unknown as BegripSamenvatting[];

beforeEach(() => {
  const elementen = [
    el("a", "de ontvanger", "Rechtssubject", { stand: "gekoppeld" }),
    el("c", "aanslag", "Rechtsobject"), el("d", "aanslag", "Rechtsobject"),
    el("g", "zes weken", "Tijdsaanduiding", { kan_waarde: true }),
    el("v", "indien", "Voorwaarde"),
    el("x", "binnen", "Tijdsaanduiding", { stand: "buiten_behandeling",
      buiten_behandeling: { reden: "alleen een voorzetsel", door: "jurist", op: "2026-12-10" } }),
  ];
  api.haalDekking.mockResolvedValue({ werkgebied_id: "wg", totaal: 5, nieuw_sinds_run: 0, laatste_run: null, volledig: true,
    totalen: { te_verwerken: 4, voorstel: 0, gekoppeld: 1, bij_drager: 0, buiten_behandeling: 0 }, geland: 1,
    begrippen: { totaal: 2, af: 1 }, elementen });
  api.haalGroepen.mockResolvedValue({ groepen: [] });
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });

async function blok(onGewijzigd = vi.fn()) {
  const r = render(h(NogZonderBegrip, { id: "wg", begrippen, onGewijzigd }));
  await waitFor(() => expect(r.container.querySelector("[data-nog-zonder-begrip]")).toBeTruthy());
  return r.container;
}
const open = (c: HTMLElement, sleutel: string) =>
  fireEvent.click(c.querySelector(`[data-term-rij='${sleutel}'] button[aria-expanded]`)!);

describe("één begrip uit gekozen termen en geen begrip (A4)", () => {
  it("vinkt meer termen aan en maakt er één begrip van", async () => {
    api.maakBegrip.mockResolvedValue({});
    const c = await blok();
    expect(c.querySelector("[data-samen-een-begrip]")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “aanslag” voor één begrip" }));
    expect(c.querySelector("[data-samen-een-begrip]")!.textContent).toContain("1 term gekozen, 2 markeringen.");
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “zes weken” voor één begrip" }));
    expect(c.querySelector("[data-samen-een-begrip]")!.textContent).toContain("2 termen gekozen, 3 markeringen.");
    fireEvent.click(screen.getByRole("button", { name: "Keuze wissen" }));
    expect(c.querySelector("[data-samen-een-begrip]")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “aanslag” voor één begrip" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “zes weken” voor één begrip" }));
    fireEvent.click(screen.getByRole("button", { name: "Eén begrip maken" }));
    fireEvent.change(screen.getByLabelText("Naam van het begrip"), { target: { value: "aanslagtermijn" } });
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    await waitFor(() => expect(api.maakBegrip).toHaveBeenCalledWith("wg",
      { inhoud: { naam: "aanslagtermijn" }, element_ids: ["c", "d", "g"], rol: "duiding" }));
    await waitFor(() => expect(c.querySelector("[data-samen-een-begrip]")).toBeNull());
  });

  it("maakt ook van één aangevinkte term een begrip (vraag gebruiker 17 dec 2026)", async () => {
    api.maakBegrip.mockResolvedValue({});
    const c = await blok();
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “indien” voor één begrip" }));
    expect(c.querySelector("[data-samen-een-begrip]")!.textContent).not.toContain("samen");
    fireEvent.click(screen.getByRole("button", { name: "Eén begrip maken" }));
    expect((screen.getByLabelText("Naam van het begrip") as HTMLInputElement).value).toBe("indien");
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    await waitFor(() => expect(api.maakBegrip).toHaveBeenCalledWith("wg",
      { inhoud: { naam: "indien" }, element_ids: ["v"], rol: "duiding" }));
  });

  it("een mislukt begrip zegt het; annuleren gaat terug", async () => {
    api.maakBegrip.mockRejectedValue(new Error("x"));
    await blok();
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “aanslag” voor één begrip" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “indien” voor één begrip" }));
    fireEvent.click(screen.getByRole("button", { name: "Eén begrip maken" }));
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    expect(await screen.findByText("Dat is niet gelukt.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Annuleren" }));
    expect(screen.getByRole("button", { name: "Eén begrip maken" })).toBeTruthy();
  });

  it("toont geen begrip met de reden, en haalt een markering terug", async () => {
    api.zetTerugInBehandeling.mockRejectedValueOnce(new Error("x")).mockResolvedValue({ element_id: "x" });
    const c = await blok();
    // Geen uitklap: het blok staat open, met de kop en de telling zoals elk blok (vraag gebruiker 16 dec 2026).
    expect(c.querySelector("[data-geen-begrip] summary")).toBeNull();
    expect(c.querySelector("[data-geen-begrip]")!.textContent).toContain("Geen begrip");
    expect(screen.getByText("Geen begrip: alleen een voorzetsel")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Haal “binnen” terug in behandeling" }));
    expect(await screen.findByText("Terughalen is niet gelukt.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Haal “binnen” terug in behandeling" }));
    await waitFor(() => expect(api.zetTerugInBehandeling).toHaveBeenLastCalledWith("wg", "x"));
    await waitFor(() => expect(api.haalDekking).toHaveBeenCalledTimes(2));
  });
});

describe("nog zonder begrip", () => {
  it("toont de landing en de termen per blok in de volgorde van de methode", async () => {
    const c = await blok();
    expect(c.querySelector("[data-landing]")!.textContent).toBe("1 van 5 markeringen landen bij een begrip · 1 van 2 begrippen af");
    expect([...c.querySelectorAll("[data-blok]")].map((b) => b.getAttribute("data-blok"))).toEqual(["sokkel", "variabelen", "voorwaarden"]);
    expect(c.querySelector("[data-term-rij='sokkel:aanslag']")!.textContent).toContain("2 markeringen");
  });

  it("maakt een begrip uit de gekozen markeringen, met een eigen naam, en laadt opnieuw", async () => {
    api.maakBegrip.mockResolvedValue({});
    const gewijzigd = vi.fn();
    const c = await blok(gewijzigd);
    open(c, "sokkel:aanslag");
    fireEvent.click(c.querySelectorAll<HTMLInputElement>("[data-term-handelingen] input[type=checkbox]")[1]);
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    fireEvent.change(screen.getByLabelText("Naam van het begrip"), { target: { value: "belastingaanslag" } });
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    await waitFor(() => expect(api.maakBegrip).toHaveBeenCalledWith("wg", { inhoud: { naam: "belastingaanslag" }, element_ids: ["c"], rol: "duiding" }));
    await waitFor(() => expect(gewijzigd).toHaveBeenCalled());
    expect(api.haalDekking).toHaveBeenCalledTimes(2);
  });

  it("koppelt een duur als waarde, en opnieuw na een tussentijdse wijziging", async () => {
    api.haalBegrip.mockResolvedValue({ revisie: 3 });
    api.koppelElementen.mockRejectedValueOnce({ status: 412, detail: "", data: { fout: "revisie_conflict" } }).mockResolvedValue({});
    const c = await blok();
    open(c, "variabelen:zes weken");
    fireEvent.click(screen.getByRole("button", { name: "Koppelen aan begrip" }));
    expect((screen.getByRole("checkbox", { name: "Als waarde van dit begrip" }) as HTMLInputElement).checked).toBe(true);
    fireEvent.change(screen.getByLabelText("Begrip"), { target: { value: "T" } });
    fireEvent.click(screen.getByRole("button", { name: "Koppelen" }));
    await waitFor(() => expect(api.koppelElementen).toHaveBeenCalledTimes(2));
    expect(api.koppelElementen).toHaveBeenLastCalledWith("wg", "T", { verwachte_revisie: 3, element_ids: ["g"], rol: "waarde" });
  });

  it("geen begrip vraagt een reden; annuleren gaat terug naar de keuze", async () => {
    api.zetBuitenBehandeling.mockRejectedValue(new Error("x"));
    const c = await blok();
    open(c, "sokkel:aanslag");
    fireEvent.click(screen.getByRole("button", { name: "Geen begrip" }));
    fireEvent.click(screen.getByRole("button", { name: "Annuleren" }));
    fireEvent.click(screen.getByRole("button", { name: "Geen begrip" }));
    fireEvent.change(screen.getByLabelText("Reden voor geen begrip"), { target: { value: "geen eigen betekenis" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Geen begrip" }).at(-1)!);
    await waitFor(() => expect(api.zetBuitenBehandeling).toHaveBeenCalledWith("wg", { element_ids: ["c", "d"], reden: "geen eigen betekenis" }));
    expect(await screen.findByText("Dat is niet gelukt.")).toBeTruthy();
  });

  it("zonder dekking staat er niets, en zonder termen zegt het blok dat", async () => {
    api.haalDekking.mockRejectedValueOnce(new Error("weg"));
    const { container } = render(h(NogZonderBegrip, { id: "wg", begrippen, onGewijzigd: vi.fn() }));
    await waitFor(() => expect(api.haalDekking).toHaveBeenCalled());
    expect(container.querySelector("[data-nog-zonder-begrip]")).toBeNull();
    cleanup();
    api.haalDekking.mockResolvedValue({ werkgebied_id: "wg", totaal: 0, nieuw_sinds_run: 0, laatste_run: null, volledig: true,
      totalen: { te_verwerken: 0, voorstel: 0, gekoppeld: 0, bij_drager: 0, buiten_behandeling: 0 }, elementen: [] });
    await blok();
    expect(screen.getByText(/Elke markering landt/)).toBeTruthy();
  });
});
