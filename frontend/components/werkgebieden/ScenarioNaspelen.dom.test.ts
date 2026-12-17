// @vitest-environment happy-dom
//
// Aanvullen (3c) en naspelen (4a) van een juridisch scenario (G10e): het signaalblok met *Hoort er niet in* en
// terugnemen, en de modus naspelen met de context per stap, beginnen en een oordeel per stap.
import { cleanup, fireEvent, render, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Naspeling, Scenario, ScenarioSignaal } from "@/lib/scenario";

const api = vi.hoisted(() => ({
  besluitScenarioSignaal: vi.fn(), neemSignaalbesluitTerug: vi.fn(), haalNaspeelContext: vi.fn(), haalNaspeling: vi.fn(),
  beginNaspeling: vi.fn(), oordeelOverStap: vi.fn(), wijzigDeelvraag: vi.fn(), wijzigScenario: vi.fn(),
  haalScenarioControle: vi.fn(), koppelStapDeelvragen: vi.fn(),
  foutTekst: (_e: unknown, standaard: string) => standaard,
}));
vi.mock("@/lib/api", () => api);

import { AanvulSignalen, NaspeelModus } from "./ScenarioNaspelen";

const nu = "2026-12-07T10:00:00Z";
const stap = (id: string, nr: string, gebeurtenis: string) => ({
  id, nr, gebeurtenis, moment: "", soort: "gebeurtenis" as const, rechtsfeit: null, toestand_voor: [], toestand_na: [],
  rechtsgevolgen: [], bronnen: [], buiten_werkgebied: null, toelichting: "",
});
const signaal = (over: Partial<ScenarioSignaal>): ScenarioSignaal => ({
  soort: "rechtsfeit_zonder_bron", sleutel: "rechtsfeit_zonder_bron:st1", melding: "S01.1 heeft een rechtsfeit, maar geen bron.",
  stappen: [{ id: "st1", nr: "S01.1", gebeurtenis: "Aanslag" }], beslisbaar: true, ...over,
});
const scenario = (over: Partial<Scenario> = {}): Scenario => ({
  id: "s1", werkgebied_id: "wg1", sid: "S01", nr: 1, volgorde: 0, status: "concept", revisie: 2, naam: "Uitstel",
  happy: true, variant_van_sid: "", besluit: null, herkomst: "jurist", aangemaakt_door: "t", aangemaakt: nu, gewijzigd: nu,
  inhoud: { naam: "Uitstel", praktijkvoorbeeld_id: "", happy: true, variant_van: "", afwijking: "",
    rechtssubject: { rol: "", naam: "" }, toelichting: "", stappen: [stap("st1", "S01.1", "Aanslag"), stap("st2", "S01.2", "Verzoek")] },
  ...over,
});
const telling = { klopt: 0, klopt_niet: 0, onduidelijk: 0, open: 2 };
const naspeling = (over: Partial<Naspeling> = {}): Naspeling => ({
  id: "n1", scenario_id: "s1", scenario_revisie: 2, door: "t", begonnen: nu, afgerond: null, actueel: true, telling, begrippen: null,
  stappen: [{ id: "st1", nr: "S01.1", gebeurtenis: "Aanslag" }, { id: "st2", nr: "S01.2", gebeurtenis: "Verzoek" }], ...over,
});
const context = { scenario_id: "s1", revisie: 2, stappen: [
  { stap_id: "st1", nr: "S01.1", begrippen: [{ id: "b1", naam: "aanslag", status: "geaccordeerd", revisie: 3 }],
    regels: [{ id: "r1", naam: "uitstel", status: "concept", revisie: 1 }] },
  { stap_id: "st2", nr: "S01.2", begrippen: [], regels: [] },
] };

afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("het signaalblok van 3c", () => {
  it("zwijgt zonder signalen", () => {
    const { container } = render(h(AanvulSignalen, { scenario: scenario(), kan: true, naWijziging: vi.fn() }));
    expect(container.querySelector("[data-scenario-aanvullen]")).toBeNull();
  });

  it("besluit een signaal met een reden, en neemt een besluit terug", async () => {
    api.besluitScenarioSignaal.mockResolvedValue({ open: [], besloten: [] });
    api.neemSignaalbesluitTerug.mockResolvedValue({ open: [], besloten: [] });
    const naWijziging = vi.fn();
    const s = scenario({ signalen: {
      open: [signaal({}), signaal({ soort: "begrip_zonder_stap", sleutel: "begrip_zonder_stap:b3", stappen: [],
        begrip: { id: "b3", naam: "termijn" }, melding: "Het begrip “termijn” komt in geen stap voor." }),
      signaal({ soort: "vervangen_begrip", sleutel: "vervangen_begrip:b4", begrip: { id: "b4", naam: "oud" },
        opvolger: { id: "b5", naam: "nieuw" }, melding: "S01.1 noemt het begrip “oud”, dat vervangen is." }),
      signaal({ soort: "opnieuw_naspelen", sleutel: "opnieuw_naspelen:n1", stappen: [], beslisbaar: false,
        melding: "Het scenario veranderde na de naspeling op revisie 1. Speel het opnieuw na." })],
      besloten: [signaal({ sleutel: "rechtsfeit_zonder_bron:st9", besluit: { reden: "Volgt uit de wet zelf.", door: "ada", op: nu } })],
    } });
    const { container } = render(h(AanvulSignalen, { scenario: s, kan: true, naWijziging }));
    expect(container.querySelectorAll("[data-aanvul-signaal]").length).toBe(4);
    expect(container.querySelector('[data-aanvul-signaal="vervangen_begrip"]')!.textContent).toContain("opvolger: nieuw");
    expect(container.querySelector('[data-aanvul-signaal="opnieuw_naspelen"] [data-signaal-niet]')).toBeNull();
    expect(container.querySelector("[data-besloten-signaal]")!.textContent).toContain("Volgt uit de wet zelf. · ada");

    fireEvent.click(container.querySelector('[data-signaal-niet="begrip_zonder_stap:b3"]')!);
    fireEvent.change(container.querySelector("[data-reden-veld]")!, { target: { value: "Alleen in een variant." } });
    fireEvent.click(container.querySelector("[data-reden-bewaar]")!);
    await waitFor(() => expect(api.besluitScenarioSignaal).toHaveBeenCalledWith("wg1", "s1", "begrip_zonder_stap:b3", "Alleen in een variant."));
    await waitFor(() => expect(naWijziging).toHaveBeenCalled());

    fireEvent.click(container.querySelector('[data-signaal-terug="rechtsfeit_zonder_bron:st9"]')!);
    await waitFor(() => expect(api.neemSignaalbesluitTerug).toHaveBeenCalledWith("wg1", "s1", "rechtsfeit_zonder_bron:st9"));
  });

  it("meldt een mislukt besluit", async () => {
    api.besluitScenarioSignaal.mockRejectedValue(new Error("nee"));
    const { container } = render(h(AanvulSignalen, { scenario: scenario({ signalen: { open: [signaal({})], besloten: [] } }),
      kan: true, naWijziging: vi.fn() }));
    fireEvent.click(container.querySelector("[data-signaal-niet]")!);
    fireEvent.change(container.querySelector("[data-reden-veld]")!, { target: { value: "x" } });
    fireEvent.click(container.querySelector("[data-reden-bewaar]")!);
    await waitFor(() => expect(container.querySelector("[data-aanvul-fout]")).toBeTruthy());
  });
});

describe("de modus naspelen", () => {
  const toonStap = (st: { gebeurtenis: string }) => h("span", { "data-kern": "" }, st.gebeurtenis);

  it("toont de context per stap en begint een naspeling", async () => {
    api.haalNaspeelContext.mockResolvedValue(context);
    api.beginNaspeling.mockResolvedValue(naspeling());
    const naWijziging = vi.fn();
    const { container } = render(h(NaspeelModus, { scenario: scenario(), kan: true, toonStap, naWijziging }));
    await waitFor(() => expect(container.querySelector("[data-naspelen]")).toBeTruthy());
    expect(container.querySelector("[data-naspeling-stand]")!.textContent).toBe("Nog niet nagespeeld.");
    expect(container.querySelector('[data-naspeel-element="b1"]')!.textContent).toContain("geaccordeerd");
    expect(container.querySelector('[data-naspeel-stap="S01.2"]')!.textContent).toContain("Geen begrip bij deze stap.");
    expect(container.querySelectorAll("[data-kern]").length).toBe(2);
    expect(container.querySelector("[data-oordeel-invoer]")).toBeNull();
    fireEvent.click(container.querySelector("[data-naspelen-begin]")!);
    await waitFor(() => expect(container.querySelectorAll("[data-oordeel-invoer]").length).toBe(2));
    expect(api.beginNaspeling).toHaveBeenCalledWith("wg1", "s1");
    expect(naWijziging).toHaveBeenCalled();
  });

  it("koppelt de context alleen op id: een stap zonder eigen context krijgt niet die van een ander (FC12)", async () => {
    // De context kent alleen st2, op de eerste plek: vroeger viel st1 terug op positie 0 en toonde de context van st2.
    api.haalNaspeelContext.mockResolvedValue({ ...context, stappen: [
      { stap_id: "st2", nr: "S01.2", begrippen: [{ id: "b9", naam: "verzoek", status: "concept", revisie: 1 }], regels: [] },
    ] });
    const { container } = render(h(NaspeelModus, { scenario: scenario(), kan: true, toonStap, naWijziging: vi.fn() }));
    await waitFor(() => expect(container.querySelector("[data-naspelen]")).toBeTruthy());
    const eerste = container.querySelector('[data-naspeel-stap="S01.1"]')!;
    expect(eerste.textContent).toContain("Geen context bij deze stap.");
    expect(eerste.querySelector('[data-naspeel-element="b9"]')).toBeNull();
    expect(container.querySelector('[data-naspeel-stap="S01.2"] [data-naspeel-element="b9"]')).toBeTruthy();
  });

  it("vraagt bij onduidelijk een reden, en legt een oordeel vast", async () => {
    api.haalNaspeelContext.mockResolvedValue(context);
    api.haalNaspeling.mockResolvedValue(naspeling());
    api.oordeelOverStap.mockResolvedValue(naspeling({
      telling: { ...telling, klopt_niet: 1, open: 1 },
      stappen: [{ id: "st1", nr: "S01.1", gebeurtenis: "Aanslag", oordeel: "klopt_niet", reden: "Anders." },
        { id: "st2", nr: "S01.2", gebeurtenis: "Verzoek" }],
    }));
    const s = scenario({ naspeling: { id: "n1", scenario_revisie: 2, door: "t", begonnen: nu, afgerond: null, telling, opnieuw_naspelen: false } });
    const { container } = render(h(NaspeelModus, { scenario: s, kan: true, toonStap, naWijziging: vi.fn() }));
    await waitFor(() => expect(container.querySelectorAll("[data-oordeel-invoer]").length).toBe(2));
    expect(container.querySelector("[data-naspeling-stand]")!.textContent).toContain("Naspelen loopt");
    const stap1 = container.querySelector('[data-naspeel-stap="S01.1"]')!;
    fireEvent.click(stap1.querySelector('[data-oordeel-kies="onduidelijk"]')!);
    expect((stap1.querySelector("[data-oordeel-bewaar]") as HTMLButtonElement).disabled).toBe(false); // reden optioneel
    fireEvent.click(stap1.querySelector('[data-oordeel-kies="klopt_niet"]')!);
    fireEvent.change(stap1.querySelector("[data-oordeel-reden]")!, { target: { value: " Anders. " } });
    fireEvent.click(stap1.querySelector("[data-oordeel-bewaar]")!);
    await waitFor(() => expect(container.querySelector('[data-stap-oordeel="klopt_niet"]')).toBeTruthy());
    expect(api.oordeelOverStap).toHaveBeenCalledWith("wg1", "s1", "n1", "st1", "klopt_niet", "Anders.");
    expect(container.querySelector('[data-naspeel-stap="S01.1"]')!.textContent).toContain("Er staat een open punt aan deze stap.");
  });

  it("toont een afgeronde naspeling met de vastgelegde begrippen, en een fout bij een oordeel", async () => {
    api.haalNaspeelContext.mockResolvedValue(context);
    api.haalNaspeling.mockResolvedValue(naspeling({ afgerond: nu, telling: { klopt: 2, klopt_niet: 0, onduidelijk: 0, open: 0 },
      begrippen: [{ id: "b1", naam: "aanslag", revisie: 3 }] }));
    const s = scenario({ naspeling: { id: "n1", scenario_revisie: 2, door: "t", begonnen: nu, afgerond: nu,
      telling: { klopt: 2, klopt_niet: 0, onduidelijk: 0, open: 0 }, opnieuw_naspelen: false } });
    const { container } = render(h(NaspeelModus, { scenario: s, kan: true, toonStap, naWijziging: vi.fn() }));
    await waitFor(() => expect(container.querySelector("[data-naspeling-begrippen]")).toBeTruthy());
    expect(container.querySelector("[data-naspeling-begrippen]")!.textContent).toContain("aanslag (revisie 3)");
    expect(container.querySelector("[data-naspelen-begin]")!.textContent).toBe("Opnieuw naspelen");
    expect(container.querySelector("[data-oordeel-invoer]")).toBeNull();

    api.beginNaspeling.mockRejectedValue(new Error("nee"));
    fireEvent.click(container.querySelector("[data-naspelen-begin]")!);
    await waitFor(() => expect(container.querySelector("[data-naspeel-fout]")).toBeTruthy());
  });

  it("toont een laadfout met opnieuw proberen", async () => {
    api.haalNaspeelContext.mockRejectedValueOnce(new Error("weg")).mockResolvedValue(context);
    const { container, findByText } = render(h(NaspeelModus, { scenario: scenario(), kan: true, toonStap, naWijziging: vi.fn() }));
    fireEvent.click(await findByText("Opnieuw proberen"));
    await waitFor(() => expect(container.querySelector("[data-naspelen]")).toBeTruthy());
  });

  it("zegt dat er niets na te spelen is zonder stappen", async () => {
    api.haalNaspeelContext.mockResolvedValue({ scenario_id: "s1", revisie: 1, stappen: [] });
    const s = scenario();
    s.inhoud.stappen = [];
    const { container } = render(h(NaspeelModus, { scenario: s, kan: true, toonStap, naWijziging: vi.fn() }));
    await waitFor(() => expect(container.textContent).toContain("Nog geen stappen om na te spelen."));
    expect(container.querySelector("[data-naspelen-begin]")).toBeNull();
  });
});
