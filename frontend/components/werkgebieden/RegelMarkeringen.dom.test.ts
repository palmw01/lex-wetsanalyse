// @vitest-environment happy-dom
//
// De tab Markeringen van de afleidingsregels (17 en 18 dec 2026): de afleidingsregel-markeringen waarop nog geen regel
// rust, per term, met een link naar de markering en de handelingen van de begrippen in de vorm van een regel: *Regel
// maken* (het regelbegrip "bepalen …"), *Koppelen aan regel*, *Geen regel*, en *Eén regel maken* over meer termen.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DekkingElement } from "@/lib/types";

const api = vi.hoisted(() => ({
  haalDekking: vi.fn(), lijstRegels: vi.fn(), haalRegelKeten: vi.fn(), maakBegrip: vi.fn(), zetBuitenBehandeling: vi.fn(),
  haalRegel: vi.fn(), voegRegelDragersToe: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { RegelMarkeringen } from "./RegelMarkeringen";

const el = (id: string, tekst: string, klasse: string, extra: Partial<DekkingElement> = {}): DekkingElement => ({
  element_id: id, tekst, klasse, rol: "analyseren", stand: "te_verwerken", begrippen: [], buiten_behandeling: null,
  nieuw_sinds_run: false, ...extra,
});
const dekking = (elementen: DekkingElement[], volledig = true) => ({ werkgebied_id: "wg1", totaal: elementen.length,
  nieuw_sinds_run: 0, laatste_run: null, volledig, totalen: {}, elementen });

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.haalRegelKeten.mockResolvedValue(null);
  api.lijstRegels.mockResolvedValue([
    { id: "r1", status: "concept", dragers: [{ element_id: "a1" }], revisie: 3,
      inhoud: { regelbegrip_id: "b1" }, begrippen: { b1: { naam: "bepalen invorderingstermijn" } } },
    { id: "r2", status: "afgewezen", dragers: [{ element_id: "a2" }], revisie: 1, inhoud: { regelbegrip_id: "b2" }, begrippen: {} },
  ]);
});
afterEach(() => cleanup());

describe("afleidingsregels zonder regel", () => {
  it("toont alleen de afleidingsregels waarop geen geldende regel rust, met een link naar de markering", async () => {
    api.haalDekking.mockResolvedValue(dekking([
      el("a1", "invorderbaar zes weken na de dagtekening", "Afleidingsregel"),
      el("a2", "eerste termijn vervalt aan het eind van de maand", "Afleidingsregel"),
      el("a3", "nog niet beoordeeld", "Afleidingsregel", { beoordeeld: false }),
      el("t1", "de termijn", "Tijdsaanduiding"),
    ]));
    const { container } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(container.querySelector("[data-regel-markeringen]")).toBeTruthy());
    const rijen = [...container.querySelectorAll("[data-term-rij]")];
    expect(rijen.map((r) => r.getAttribute("data-term-rij"))).toEqual(["regels:eerste termijn vervalt aan het eind van de maand"]);
    fireEvent.click(container.querySelector("[data-term-rij] button[aria-expanded]")!);
    const link = screen.getByRole("link", { name: "Open de markering" });
    expect(link.getAttribute("href")).toContain("/annotaties/element/a2");
  });

  it("zegt het als op elke afleidingsregel een regel rust, en waarschuwt bij een onvolledige dekking", async () => {
    api.haalDekking.mockResolvedValue(dekking([el("a1", "x", "Afleidingsregel")], false));
    render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    expect(await screen.findByText("Op elke akkoord bevonden afleidingsregel rust een regel.")).toBeTruthy();
    expect(screen.getByText(/Niet elke bron kon worden gelezen/)).toBeTruthy();
  });

  it("een laadfout zegt het en laadt opnieuw", async () => {
    api.haalDekking.mockRejectedValueOnce(new Error("x")).mockResolvedValue(dekking([]));
    render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    fireEvent.click(await screen.findByRole("button", { name: /Opnieuw proberen/ }));
    expect(await screen.findByText("Op elke akkoord bevonden afleidingsregel rust een regel.")).toBeTruthy();
  });

  it("Regel maken: het regelbegrip “bepalen …” op de gekozen markeringen, daarna Lex", async () => {
    api.haalDekking.mockResolvedValue(dekking([
      el("a3", "gelijke termijnen", "Afleidingsregel"), el("a4", "gelijke termijnen", "Afleidingsregel"),
    ]));
    api.maakBegrip.mockRejectedValueOnce(new Error("x")).mockResolvedValue({ id: "b9" });
    const { container: c } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(c.querySelector("[data-term-rij]")).toBeTruthy());
    fireEvent.click(c.querySelector("[data-term-rij] button[aria-expanded]")!);
    expect(screen.getAllByRole("link", { name: "Open de markering" })).toHaveLength(2);
    expect((screen.getByRole("button", { name: "Koppelen aan regel" }) as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(c.querySelectorAll<HTMLInputElement>("[data-term-handelingen] input[type=checkbox]")[1]);
    fireEvent.click(screen.getByRole("button", { name: "Regel maken" }));
    const naam = screen.getByLabelText("Naam van het regelbegrip") as HTMLInputElement;
    expect(naam.value).toBe("bepalen gelijke termijnen");
    fireEvent.change(naam, { target: { value: "bepalen van de termijnen" } });
    expect(screen.getByText(/zonder “van de”/)).toBeTruthy();
    expect((screen.getAllByRole("button", { name: "Regel maken" }).at(-1) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(naam, { target: { value: "bepalen aantal termijnen" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Regel maken" }).at(-1)!);
    expect((await screen.findByRole("alert")).textContent).toBe("x");
    fireEvent.keyDown(naam, { key: "Enter" });
    await waitFor(() => expect(api.maakBegrip).toHaveBeenLastCalledWith("wg1",
      { inhoud: { naam: "bepalen aantal termijnen" }, element_ids: ["a3"], rol: "duiding" }));
    expect((await screen.findByRole("status", {}, { timeout: 2000 })).textContent).toContain("Regelbegrip “bepalen aantal termijnen” gemaakt.");
    expect(screen.getByRole("link", { name: "Laat Lex de regel opstellen" }).getAttribute("href")).toContain("vraag=artefact%3Aregels");
    expect(api.haalDekking).toHaveBeenCalledTimes(2);
  });

  it("Koppelen aan regel: de markeringen als grondslag, één keer opnieuw bij een revisieconflict", async () => {
    api.haalDekking.mockResolvedValue(dekking([el("a3", "gelijke termijnen", "Afleidingsregel")]));
    api.haalRegel.mockResolvedValueOnce({ revisie: 3 }).mockResolvedValueOnce({ revisie: 4 });
    api.voegRegelDragersToe.mockRejectedValueOnce({ status: 412, detail: "", data: { fout: "revisie_conflict" } }).mockResolvedValue({});
    const { container: c } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(c.querySelector("[data-term-rij]")).toBeTruthy());
    fireEvent.click(c.querySelector("[data-term-rij] button[aria-expanded]")!);
    fireEvent.click(screen.getByRole("button", { name: "Koppelen aan regel" }));
    const keuze = screen.getByLabelText("Regel") as HTMLSelectElement;
    expect([...keuze.options].map((o) => o.textContent)).toEqual(["Kies een regel…", "bepalen invorderingstermijn"]);
    fireEvent.change(keuze, { target: { value: "r1" } });
    fireEvent.click(screen.getByRole("button", { name: "Koppelen" }));
    expect((await screen.findByRole("status", {}, { timeout: 2000 })).textContent).toBe("Gekoppeld aan de regel “bepalen invorderingstermijn”.");
    expect(api.voegRegelDragersToe).toHaveBeenLastCalledWith("wg1", "r1", 4, [{ element_id: "a3", rol: "grondslag" }]);
    expect(screen.queryByRole("link", { name: "Laat Lex de regel opstellen" })).toBeNull();
  });

  it("Koppelen aan regel staat uit zonder geldende regel; Geen regel zet buiten behandeling, Escape annuleert", async () => {
    api.lijstRegels.mockResolvedValue([]);
    api.haalDekking.mockResolvedValue(dekking([el("a3", "gelijke termijnen", "Afleidingsregel")]));
    api.zetBuitenBehandeling.mockResolvedValue({ element_ids: ["a3"] });
    const { container: c } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(c.querySelector("[data-term-rij]")).toBeTruthy());
    fireEvent.click(c.querySelector("[data-term-rij] button[aria-expanded]")!);
    expect((screen.getByRole("button", { name: "Koppelen aan regel" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Geen regel" }));
    fireEvent.keyDown(screen.getByLabelText("Reden voor geen regel"), { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: "Geen regel" }));
    fireEvent.change(screen.getByLabelText("Reden voor geen regel"), { target: { value: "alleen een verwijzing" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Geen regel" }).at(-1)!);
    expect((await screen.findByRole("status", {}, { timeout: 2000 })).textContent).toContain("“gelijke termijnen” heeft geen regel.");
    expect(api.zetBuitenBehandeling).toHaveBeenCalledWith("wg1", { element_ids: ["a3"], reden: "alleen een verwijzing" });
    expect(document.activeElement).toBe(c.querySelector("[data-regel-markeringen]"));
  });

  it("Eén regel maken: meer termen tot één regelbegrip, en de keuze wissen", async () => {
    api.haalDekking.mockResolvedValue(dekking([
      el("a3", "gelijke termijnen", "Afleidingsregel"), el("a4", "het termijnbedrag", "Afleidingsregel"),
      el("a5", "het termijnbedrag", "Afleidingsregel"),
    ]));
    api.maakBegrip.mockResolvedValue({ id: "b9" });
    const { container: c } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(c.querySelector("[data-term-rij]")).toBeTruthy());
    const kies = (t: string) => fireEvent.click(screen.getByRole("checkbox", { name: `Kies de term “${t}” voor één regel` }));
    kies("termijnbedrag");
    expect(c.querySelector("[data-samen-een-regel]")).toBeNull();
    kies("gelijke termijnen");
    expect(c.querySelector("[data-samen-een-regel]")!.textContent).toContain("2 termen gekozen, 3 markeringen.");
    fireEvent.click(screen.getByRole("button", { name: "Keuze wissen" }));
    expect(c.querySelector("[data-samen-een-regel]")).toBeNull();
    kies("termijnbedrag");
    kies("gelijke termijnen");
    fireEvent.click(screen.getByRole("button", { name: "Eén regel maken" }));
    expect((screen.getByLabelText("Naam van het regelbegrip") as HTMLInputElement).value).toBe("bepalen gelijke termijnen");
    fireEvent.click(screen.getByRole("button", { name: "Annuleren" }));
    fireEvent.click(screen.getByRole("button", { name: "Eén regel maken" }));
    fireEvent.click(screen.getByRole("button", { name: "Regel maken" }));
    await waitFor(() => expect(api.maakBegrip).toHaveBeenCalledWith("wg1",
      { inhoud: { naam: "bepalen gelijke termijnen" }, element_ids: ["a3", "a4", "a5"], rol: "duiding" }));
    await waitFor(() => expect(c.querySelector("[data-samen-een-regel]")).toBeNull());
  });
});
