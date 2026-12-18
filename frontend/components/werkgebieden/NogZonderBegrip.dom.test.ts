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
const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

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
  it("vinkt meer termen aan, maakt er één begrip van en opent het", async () => {
    api.maakBegrip.mockResolvedValue({ id: "N" });
    const c = await blok();
    expect(c.querySelector("[data-samen-een-begrip]")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “aanslag” voor één begrip" }));
    expect(c.querySelector("[data-samen-een-begrip]")).toBeNull();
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
    // Het nieuwe begrip opent meteen: daar werk je het uit (vraag gebruiker 17 dec 2026).
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/werkgebieden/wg/begrippen/N"));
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
  it("toont de termen per blok in de volgorde van de methode, zonder kop met tellingen erboven", async () => {
    const c = await blok();
    expect(c.querySelector("[data-landing]")).toBeNull();
    expect(screen.queryByText("Nog zonder begrip")).toBeNull();
    expect([...c.querySelectorAll("[data-blok]")].map((b) => b.getAttribute("data-blok"))).toEqual(["sokkel", "variabelen", "voorwaarden"]);
    expect(c.querySelector("[data-term-rij='sokkel:aanslag']")!.textContent).toContain("2 markeringen");
  });

  it("maakt een begrip uit de gekozen markeringen, met een eigen naam, en opent het", async () => {
    api.maakBegrip.mockResolvedValue({ id: "N" });
    const c = await blok();
    open(c, "sokkel:aanslag");
    fireEvent.click(c.querySelectorAll<HTMLInputElement>("[data-term-handelingen] input[type=checkbox]")[1]);
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    fireEvent.change(screen.getByLabelText("Naam van het begrip"), { target: { value: "belastingaanslag" } });
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    await waitFor(() => expect(api.maakBegrip).toHaveBeenCalledWith("wg", { inhoud: { naam: "belastingaanslag" }, element_ids: ["c"], rol: "duiding" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/werkgebieden/wg/begrippen/N"));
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

  it("een laadfout zegt het en laadt opnieuw; ook als alleen de voorstellen falen (review 17 dec 2026)", async () => {
    api.haalDekking.mockRejectedValueOnce(new Error("weg"));
    const r = render(h(NogZonderBegrip, { id: "wg", begrippen, onGewijzigd: vi.fn() }));
    expect(await screen.findByText(/kon niet worden geladen/)).toBeTruthy();
    expect(r.container.querySelector("[data-term-rij]")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Opnieuw proberen" }));
    await waitFor(() => expect(r.container.querySelector("[data-term-rij]")).toBeTruthy());
    cleanup();
    // Zonder de voorstellen geen termen: een term uit een open voorstel zou er anders nog eens staan.
    api.haalGroepen.mockRejectedValueOnce(new Error("weg"));
    const r2 = render(h(NogZonderBegrip, { id: "wg", begrippen, onGewijzigd: vi.fn() }));
    expect(await screen.findByText(/kon niet worden geladen/)).toBeTruthy();
    expect(r2.container.querySelector("[data-term-rij]")).toBeNull();
  });

  it("zonder termen zegt het blok dat, en een onvolledige dekking waarschuwt", async () => {
    api.haalDekking.mockResolvedValue({ werkgebied_id: "wg", totaal: 0, nieuw_sinds_run: 0, laatste_run: null, volledig: false,
      totalen: { te_verwerken: 0, voorstel: 0, gekoppeld: 0, bij_drager: 0, buiten_behandeling: 0 }, elementen: [] });
    const c = await blok();
    expect(screen.getByText(/Elke akkoord bevonden markering heeft een plek/)).toBeTruthy();
    expect(c.querySelector("[data-dekking-onvolledig]")).toBeTruthy();
  });

  it("na een handeling zegt een statusregel wat er gebeurde en krijgt het blok de focus", async () => {
    api.zetBuitenBehandeling.mockResolvedValue({ element_ids: ["v"] });
    const onGewijzigd = vi.fn();
    const c = await blok(onGewijzigd);
    open(c, "voorwaarden:indien");
    fireEvent.click(screen.getByRole("button", { name: "Geen begrip" }));
    // Enter in het veld voert uit, zoals elk bewerkveld.
    fireEvent.keyDown(screen.getByLabelText("Reden voor geen begrip"), { key: "Enter" });
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("“indien” staat onder Geen begrip."));
    expect(document.activeElement).toBe(c.querySelector("[data-nog-zonder-begrip]"));
    expect(onGewijzigd).toHaveBeenCalled();
  });

  it("Escape sluit een stap, en de naam van één begrip volgt de keuze", async () => {
    const c = await blok();
    open(c, "sokkel:aanslag");
    fireEvent.click(screen.getByRole("button", { name: "Begrip maken" }));
    fireEvent.keyDown(screen.getByLabelText("Naam van het begrip"), { key: "Escape" });
    expect(screen.queryByLabelText("Naam van het begrip")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “aanslag” voor één begrip" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “zes weken” voor één begrip" }));
    fireEvent.click(screen.getByRole("button", { name: "Eén begrip maken" }));
    const voor = (screen.getByLabelText("Naam van het begrip") as HTMLInputElement).value;
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “aanslag” voor één begrip" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “indien” voor één begrip" }));
    fireEvent.click(screen.getByRole("button", { name: "Eén begrip maken" }));
    expect((screen.getByLabelText("Naam van het begrip") as HTMLInputElement).value).not.toBe(voor);
  });
});

describe("passages toevoegen aan een begrip (?voor=, 17 dec 2026)", () => {
  async function toevoegen() {
    api.haalBegrip.mockResolvedValue({ id: "T", revisie: 4, status: "concept", inhoud: { naam: "termijn" }, koppelingen: [] });
    const r = render(h(NogZonderBegrip, { id: "wg", begrippen, onGewijzigd: vi.fn(), voor: "T" }));
    await waitFor(() => expect(r.container.querySelector("[data-passages-toevoegen='T']")).toBeTruthy());
    return r.container;
  }

  it("kiest termen en losse markeringen, met een rol, en gaat terug naar het begrip", async () => {
    api.koppelElementen.mockResolvedValue({});
    const c = await toevoegen();
    expect(c.querySelector("[data-geen-begrip]")).toBeNull();
    const knop = screen.getByRole("button", { name: "Toevoegen" });
    expect((knop as HTMLButtonElement).disabled).toBe(true);
    // Een term met twee markeringen: uitklappen en er één kiezen geeft een half vinkje.
    fireEvent.click(c.querySelector("[data-term-rij='sokkel:aanslag'] button[aria-expanded]")!);
    fireEvent.click(screen.getAllByRole("checkbox", { name: /“aanslag”/ }).at(-1)!);
    expect((screen.getByRole("checkbox", { name: "Kies de term “aanslag”" }) as HTMLInputElement).indeterminate).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “zes weken”" }));
    fireEvent.change(screen.getByLabelText("Rol van de nieuwe passages"), { target: { value: "definitie" } });
    fireEvent.click(screen.getByRole("button", { name: "2 passages toevoegen" }));
    await waitFor(() => expect(api.koppelElementen).toHaveBeenCalledWith("wg", "T",
      { verwachte_revisie: 4, element_ids: ["d", "g"], rol: "definitie" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/werkgebieden/wg/begrippen/T"));
  });

  it("alle markeringen toont ook wat een ander begrip aanduidt; een fout zegt het", async () => {
    api.koppelElementen.mockRejectedValue(new Error("x"));
    const c = await toevoegen();
    expect(c.querySelector("[data-term-rij='sokkel:ontvanger']")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Alle markeringen" }));
    expect(c.querySelector("[data-term-rij='sokkel:ontvanger']")).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “indien”" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “indien”" }));
    expect((screen.getByRole("button", { name: "Toevoegen" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: "Kies de term “indien”" }));
    fireEvent.click(screen.getByRole("button", { name: "1 passage toevoegen" }));
    expect(await screen.findByText("De passages zijn niet toegevoegd.")).toBeTruthy();
    expect(router.push).not.toHaveBeenCalled();
  });

  it("een begrip dat niet laadt, zegt het", async () => {
    api.haalBegrip.mockRejectedValue(new Error("x"));
    render(h(NogZonderBegrip, { id: "wg", begrippen, onGewijzigd: vi.fn(), voor: "T" }));
    expect(await screen.findByText("Het begrip kon niet worden geladen.")).toBeTruthy();
  });
});

describe("afleidingsregels horen bij de regels (handleiding 3b, 17 dec 2026)", () => {
  it("toont geen blok Regels maar verwijst naar Afleidingsregels › Markeringen", async () => {
    api.haalDekking.mockResolvedValue({ werkgebied_id: "wg", totaal: 2, nieuw_sinds_run: 0, laatste_run: null, volledig: true,
      totalen: {}, elementen: [el("r", "invorderbaar zes weken na de dagtekening", "Afleidingsregel"), el("v", "indien", "Voorwaarde")] });
    const c = await blok();
    expect(c.querySelector("[data-blok='regels']")).toBeNull();
    const link = screen.getByRole("link", { name: "Afleidingsregels › Markeringen" });
    expect(link.getAttribute("href")).toBe("/werkgebieden/wg/artefacten/regels?deel=markeringen");
    expect(c.querySelector("[data-naar-regelmarkeringen]")!.textContent).toContain("1 afleidingsregel staat nog zonder regel");
  });
});
