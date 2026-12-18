// @vitest-environment happy-dom
//
// De tab Markeringen van de afleidingsregels (17 en 18 dec 2026): de afleidingsregel-markeringen waarop nog geen regel
// rust, per term, met een link naar de markering en de handelingen van de begrippen in de vorm van een regel: *Regel
// maken* (uitvoer en soort, ADR-021 bijlage A), *Koppelen aan regel*, *Geen regel*, en *Eén regel maken* over meer termen.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DekkingElement } from "@/lib/types";

const api = vi.hoisted(() => ({
  haalDekking: vi.fn(), lijstRegels: vi.fn(), haalRegelKeten: vi.fn(), maakRegel: vi.fn(), zetBuitenBehandeling: vi.fn(),
  haalRegel: vi.fn(), koppelRegelPassages: vi.fn(), lijstBegrippen: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const BEGRIPPEN = [
  { id: "tb", status: "concept", inhoud: { naam: "termijnbedrag", waardebereik: { soort: "bedrag" } } },
  { id: "rp", status: "concept", inhoud: { naam: "recht op uitstel", waardebereik: { soort: "waar_onwaar" } } },
  { id: "oud", status: "vervangen", inhoud: { naam: "oud begrip" } },
];

import { RegelMarkeringen } from "./RegelMarkeringen";

const el = (id: string, tekst: string, klasse: string, extra: Partial<DekkingElement> = {}): DekkingElement => ({
  element_id: id, tekst, klasse, rol: "analyseren", stand: "te_verwerken", begrippen: [], buiten_behandeling: null,
  nieuw_sinds_run: false, ...extra,
});
const dekking = (elementen: DekkingElement[], volledig = true) => ({ werkgebied_id: "wg1", totaal: elementen.length,
  nieuw_sinds_run: 0, laatste_run: null, volledig, totalen: {}, elementen });

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  router.push.mockReset();
  api.haalRegelKeten.mockResolvedValue(null);
  api.lijstBegrippen.mockResolvedValue({ begrippen: BEGRIPPEN });
  api.lijstRegels.mockResolvedValue([
    { id: "r1", status: "concept", naam: "bepalen invorderingstermijn", passages: [{ element_id: "a1" }] },
    { id: "r2", status: "afgewezen", naam: "bepalen x", passages: [{ element_id: "a2" }] },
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

  it("Regel maken: de uitvoer met de soort die bij haar waardebereik past, daarna de regelpagina", async () => {
    api.haalDekking.mockResolvedValue(dekking([
      el("a3", "gelijke termijnen", "Afleidingsregel"), el("a4", "gelijke termijnen", "Afleidingsregel"),
    ]));
    api.maakRegel.mockRejectedValueOnce(new Error("x")).mockResolvedValue({ id: "r9" });
    const { container: c } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(c.querySelector("[data-term-rij]")).toBeTruthy());
    fireEvent.click(c.querySelector("[data-term-rij] button[aria-expanded]")!);
    expect(screen.getAllByRole("link", { name: "Open de markering" })).toHaveLength(2);
    fireEvent.click(c.querySelectorAll<HTMLInputElement>("[data-term-handelingen] input[type=checkbox]")[1]);
    fireEvent.click(screen.getByRole("button", { name: "Regel maken" }));
    const uitvoer = await waitFor(() => {
      const s = screen.getByLabelText("Uitvoer van de regel") as HTMLSelectElement;
      expect(s.options).toHaveLength(3);
      return s;
    });
    // Een vervangen begrip is geen uitvoer; de lijst staat op naam.
    expect([...uitvoer.options].map((o) => o.textContent)).toEqual(["Kies wat de regel bepaalt…", "recht op uitstel", "termijnbedrag"]);
    const soort = screen.getByLabelText("Soort regel") as HTMLSelectElement;
    expect(soort.disabled).toBe(true);
    fireEvent.change(uitvoer, { target: { value: "tb" } });
    expect(soort.value).toBe("rekenregel");
    fireEvent.change(uitvoer, { target: { value: "rp" } });
    expect(soort.value).toBe("beslisregel");
    fireEvent.change(soort, { target: { value: "" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Regel maken" }).at(-1)!);
    expect((await screen.findByRole("alert")).textContent).toBe("x");
    // Zonder soort stelt de api hem voor: geen `soort` in het verzoek.
    expect(api.maakRegel).toHaveBeenLastCalledWith("wg1", { uitvoer_begrip_id: "rp", element_ids: ["a3"] });
    fireEvent.change(soort, { target: { value: "specialisatie" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Regel maken" }).at(-1)!);
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/werkgebieden/wg1/regels/r9"));
    expect(api.maakRegel).toHaveBeenLastCalledWith("wg1", { uitvoer_begrip_id: "rp", soort: "specialisatie", element_ids: ["a3"] });
  });

  it("Koppelen aan regel: de markeringen als passages, één keer opnieuw bij een revisieconflict", async () => {
    api.haalDekking.mockResolvedValue(dekking([el("a3", "gelijke termijnen", "Afleidingsregel")]));
    api.haalRegel.mockResolvedValueOnce({ revisie: 3 }).mockResolvedValueOnce({ revisie: 4 });
    api.koppelRegelPassages.mockRejectedValueOnce({ status: 412, detail: "", data: { fout: "revisie_conflict" } }).mockResolvedValue({});
    const { container: c } = render(h(RegelMarkeringen, { werkgebiedId: "wg1" }));
    await waitFor(() => expect(c.querySelector("[data-term-rij]")).toBeTruthy());
    fireEvent.click(c.querySelector("[data-term-rij] button[aria-expanded]")!);
    fireEvent.click(screen.getByRole("button", { name: "Koppelen aan regel" }));
    const keuze = screen.getByLabelText("Regel") as HTMLSelectElement;
    expect([...keuze.options].map((o) => o.textContent)).toEqual(["Kies een regel…", "bepalen invorderingstermijn"]);
    fireEvent.change(keuze, { target: { value: "r1" } });
    fireEvent.click(screen.getByRole("button", { name: "Koppelen" }));
    expect((await screen.findByRole("status", {}, { timeout: 2000 })).textContent).toBe("Gekoppeld aan de regel “bepalen invorderingstermijn”.");
    expect(api.koppelRegelPassages).toHaveBeenLastCalledWith("wg1", "r1", 4, ["a3"]);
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

  it("Eén regel maken: meer termen tot één regel, en de keuze wissen", async () => {
    api.haalDekking.mockResolvedValue(dekking([
      el("a3", "gelijke termijnen", "Afleidingsregel"), el("a4", "het termijnbedrag", "Afleidingsregel"),
      el("a5", "het termijnbedrag", "Afleidingsregel"),
    ]));
    api.maakRegel.mockResolvedValue({ id: "r9" });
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
    fireEvent.click(screen.getByRole("button", { name: "Annuleren" }));
    fireEvent.click(screen.getByRole("button", { name: "Eén regel maken" }));
    fireEvent.change(screen.getByLabelText("Uitvoer van de regel"), { target: { value: "tb" } });
    fireEvent.click(screen.getByRole("button", { name: "Regel maken" }));
    await waitFor(() => expect(api.maakRegel).toHaveBeenCalledWith("wg1",
      { uitvoer_begrip_id: "tb", soort: "rekenregel", element_ids: ["a3", "a4", "a5"] }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/werkgebieden/wg1/regels/r9"));
  });
});
