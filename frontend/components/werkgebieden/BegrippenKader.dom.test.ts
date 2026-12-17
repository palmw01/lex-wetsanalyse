// @vitest-environment happy-dom
//
// Het begrippenkader van een werkgebied (16 dec 2026): de kaartjes van het begrippenoverzicht, Te doen als status (een
// voorstel van Lex, een begrip om te herbeoordelen, een losse twijfelvraag) vooraan, de regelbegrippen ingeklapt, een
// melding als de ronde van Lex verouderd of mislukt is, en de tab Markeringen.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Betekenisgroep, BegripSamenvatting, GroepenAntwoord, Herbeoordelingen } from "@/lib/types";

const api = vi.hoisted(() => ({
  lijstBegrippen: vi.fn(), haalHerbeoordelingen: vi.fn(), verwijderBegrip: vi.fn(), haalGroepen: vi.fn(),
  haalLaatsteBegrippenRun: vi.fn(), beantwoordVraag: vi.fn(), akkoordGroep: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
vi.mock("@/lib/uiSpoor", () => ({ metSpoor: (_n: string, f: () => unknown) => f() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));
vi.mock("@/components/werkgebieden/NogZonderBegrip", () => ({
  NogZonderBegrip: ({ begrippen }: { begrippen: unknown[] }) => h("div", { "data-nog-zonder-begrip": "" }, `${begrippen.length} begrippen`),
}));
vi.mock("@/components/werkgebieden/GeneriekGebruiken", () => ({
  GeneriekGebruiken: ({ onSluit }: { onSluit: () => void }) => h("button", { "data-generiek-venster": "", onClick: onSluit }, "Sluit"),
}));

import { BegrippenKader } from "./BegrippenKader";

const begrip = (id: string, over: Partial<BegripSamenvatting> = {}) => ({
  id, iri: `urn:b:${id}`, werkgebied_id: "wg1", kader_iri: "urn:k", status: "concept", revisie: 3,
  inhoud: { naam: id, alternatieve_termen: [], definitie: `definitie van ${id}` },
  aangemaakt_door: "a", aangemaakt: "2026-12-01", gewijzigd: "2026-12-02", geaccordeerd_door: null, geaccordeerd_op: null,
  geaccordeerd_revisie: null, accorderen: { mag: true, redenen: [] }, aandachtspunten: [], aantal_koppelingen: 2,
  element_ids: [], ...over,
}) as unknown as BegripSamenvatting;
const BEGRIPPEN = [
  begrip("aanslag", { status: "geaccordeerd", stand: { status: "geaccordeerd", reden: "" } }),
  begrip("termijn", { stand: { status: "te_doen", reden: "Beoordelen en accorderen." } }),
  begrip("dag", { kader: "generiek", status: "geaccordeerd", stand: { status: "geaccordeerd", reden: "" } } as Partial<BegripSamenvatting>),
  begrip("bepalen termijnbedrag", { regelbegrip: true } as Partial<BegripSamenvatting>),
];
const HERBEOORDELING = {
  werkgebied_id: "wg1", volledig: false, open_punten: [], generiek: [],
  begrippen: [{ begrip_id: "termijn", naam: "termijn", status: "concept", revisie: 3, koppelingen: [{}, {}], relaties: [] }],
} as unknown as Herbeoordelingen;
const lid = (id: string) => ({ element_id: id, tekst: id, jas_klasse: "Rechtssubject", review_status: "voorgesteld",
  bron_iri: "urn:x", vindplaats: "Artikel 9 · Lid 1" });
const groep = (id: string, naam: string): Betekenisgroep => ({
  id, aandacht: "groen", voorstel: { naam }, uitleg: [], conflicten: [], besluit: "open", reden: "", begrip_id: null,
  besloten_door: null, leden: [lid(`${id}1`)], lijkt_op: [],
} as unknown as Betekenisgroep);
const GROEPEN = { run: null, groepen: [groep("G1", "ontvanger")], passages: {} } as unknown as GroepenAntwoord;

const kaarten = () => [...document.querySelectorAll("[data-testid=begrippenkader] > *")]
  .map((k) => k.getAttribute("data-begrip-kaart") ?? k.getAttribute("data-term"));
const chip = (naam: RegExp) => within(screen.getByRole("group", { name: "Status" })).getByRole("button", { name: naam });

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.lijstBegrippen.mockResolvedValue({ begrippen: BEGRIPPEN });
  api.haalHerbeoordelingen.mockResolvedValue(HERBEOORDELING);
  api.haalGroepen.mockResolvedValue(GROEPEN);
  api.haalLaatsteBegrippenRun.mockResolvedValue(null);
  api.verwijderBegrip.mockResolvedValue(undefined);
});
afterEach(() => cleanup());

const RUN = {
  id: "r1", werkgebied_id: "wg1", manifest_id: "m", status: "klaar", reden: "", overgeslagen: [], aantal_formuleringen: 3,
  uitkomst: { groep_ids: ["G1"], relaties: [], meting: {},
    vragen: [{ kandidaat_id: "V1", van: "p1", naar: "p2", regel: "r", uitleg: [] }] },
  vragen_besluiten: {}, gestart_door: "a", gestart: "2026-12-15", gewijzigd: "2026-12-15",
};
const MET_TWIJFEL = {
  ...GROEPEN, run: RUN,
  passages: { p1: { ...lid("p1"), tekst: "de termijn" }, p2: { ...lid("p2"), tekst: "het tijdvak" } },
} as unknown as GroepenAntwoord;

const twijfelKaart = () => waitFor(() => {
  const k = document.querySelector<HTMLElement>("[data-twijfel=V1]");
  expect(k).toBeTruthy();
  return k!;
});

describe("de ronde van Lex in het kader", () => {
  it("zet een losse twijfelvraag als kaartje bij Te doen; Apart beantwoordt haar en laadt opnieuw", async () => {
    api.haalGroepen.mockResolvedValue(MET_TWIJFEL);
    api.beantwoordVraag.mockRejectedValueOnce(new Error("mislukt")).mockResolvedValue(RUN);
    render(h(BegrippenKader, { id: "wg1" }));
    const kaart = await twijfelKaart();
    expect(within(kaart).getByText("Eén begrip of twee?").tagName).toBe("SPAN");
    expect(within(kaart).queryByRole("link", { name: "Openen" })).toBeNull();
    expect(kaart.querySelector('[data-stand="te_doen"]')).toBeTruthy();
    expect(chip(/^Te doen/).textContent).toContain("3");
    expect(screen.queryByText(/Laatste ronde van Lex|ter informatie/)).toBeNull();
    fireEvent.click(within(kaart).getByRole("button", { name: /^Apart:/ }));
    expect(await screen.findByText("mislukt")).toBeTruthy();
    fireEvent.click(within(kaart).getByRole("button", { name: /^Apart:/ }));
    await waitFor(() => expect(api.beantwoordVraag).toHaveBeenLastCalledWith("wg1", "r1", "V1", "apart"));
    await waitFor(() => expect(api.haalGroepen).toHaveBeenCalledTimes(2));
  });

  it("Samen maakt één begrip van de twee passages", async () => {
    api.haalGroepen.mockResolvedValue(MET_TWIJFEL);
    api.akkoordGroep.mockResolvedValue({ begrip: { id: "nieuw" } });
    render(h(BegrippenKader, { id: "wg1" }));
    const kaart = await twijfelKaart();
    fireEvent.click(within(kaart).getByRole("button", { name: /^Samen:/ }));
    fireEvent.change(within(kaart).getByRole("textbox"), { target: { value: "termijn" } });
    fireEvent.click(within(kaart).getByRole("button", { name: "Eén begrip maken" }));
    await waitFor(() => expect(api.akkoordGroep).toHaveBeenCalled());
  });

  it("meldt boven het raster als de ronde verouderd is, en als ze mislukte", async () => {
    api.haalLaatsteBegrippenRun.mockResolvedValue({ ...RUN, verouderd: true });
    render(h(BegrippenKader, { id: "wg1" }));
    expect(await screen.findByText(/van een oudere stand van het werkgebied/)).toBeTruthy();
    cleanup();
    api.haalLaatsteBegrippenRun.mockResolvedValue({ ...RUN, status: "mislukt", reden: "time-out" });
    render(h(BegrippenKader, { id: "wg1" }));
    expect(await screen.findByText(/De laatste ronde van Lex mislukte \(time-out\)/)).toBeTruthy();
  });

  it("zegt niets over een ronde die klopt", async () => {
    api.haalLaatsteBegrippenRun.mockResolvedValue({ ...RUN, verouderd: false });
    render(h(BegrippenKader, { id: "wg1" }));
    await waitFor(() => expect(kaarten().length).toBe(4));
    expect(document.querySelector("[data-ronde-melding]")).toBeNull();
  });
});

describe("de tab Begrippen", () => {
  it("zet Te doen vooraan: het voorstel van Lex, dan het begrip om te herbeoordelen, dan de rest", async () => {
    render(h(BegrippenKader, { id: "wg1" }));
    await waitFor(() => expect(kaarten().length).toBe(4));
    expect(kaarten()[1]).toBe("termijn");
    expect(kaarten().slice(2)).toEqual(["aanslag", "dag"]);
    expect(screen.getByText("Herbeoordelen: 2 passages veranderden")).toBeTruthy();
    expect(screen.getByText(/Niet elke bron kon worden opgehaald/)).toBeTruthy();
    expect(chip(/^Te doen/).textContent).toContain("2");

    // De regelbegrippen staan ingeklapt eronder, niet tussen de begrippen.
    expect(document.querySelector("[data-regelbegrippen]")?.textContent).toContain("Regelbegrippen (1)");

    // De chip Te doen toont alleen wat te doen is.
    fireEvent.click(chip(/^Te doen/));
    await waitFor(() => expect(kaarten().length).toBe(2));
    fireEvent.click(chip(/^Geaccordeerd/));
    await waitFor(() => expect(kaarten()).toEqual(["aanslag", "dag"]));
    fireEvent.click(chip(/^Vervangen/));
    expect(await screen.findByText("Geen begrippen bij deze keuze.")).toBeTruthy();
  });

  it("zoekt, en verwijdert een begrip meteen; bij een fout komt het terug met de reden", async () => {
    render(h(BegrippenKader, { id: "wg1" }));
    await waitFor(() => expect(kaarten().length).toBe(4));
    expect(within(document.querySelector('[data-begrip-kaart="dag"]') as HTMLElement).queryByText("Verwijderen")).toBeNull();

    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "aanslag" } });
    await waitFor(() => expect(kaarten()).toEqual(["aanslag"]));
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "" } });

    const aanslag = within(await waitFor(() => document.querySelector('[data-begrip-kaart="aanslag"]') as HTMLElement));
    fireEvent.click(aanslag.getByText("Verwijderen"));
    fireEvent.click(await aanslag.findByText("Verwijderen?"));
    await waitFor(() => expect(api.verwijderBegrip).toHaveBeenCalledWith("wg1", "aanslag", 3));
    await waitFor(() => expect(document.querySelector('[data-begrip-kaart="aanslag"]')).toBeNull());

    api.verwijderBegrip.mockRejectedValueOnce(new Error("bezet"));
    const termijn = within(document.querySelector('[data-begrip-kaart="termijn"]') as HTMLElement);
    fireEvent.click(termijn.getByText("Verwijderen"));
    fireEvent.click(await termijn.findByText("Verwijderen?"));
    expect(await screen.findByText("bezet", { exact: false })).toBeTruthy();
    await waitFor(() => expect(document.querySelector('[data-begrip-kaart="termijn"]')).toBeTruthy());
  });

  it("toont Generiek begrip gebruiken alleen als er een generiek begrip te gebruiken is", async () => {
    api.lijstBegrippen.mockResolvedValue({ begrippen: [], generiek_te_gebruiken: 0 });
    api.haalGroepen.mockResolvedValue({ run: null, groepen: [], passages: {} });
    api.haalHerbeoordelingen.mockRejectedValue(new Error("traag"));
    const r = render(h(BegrippenKader, { id: "wg1" }));
    expect(await screen.findByText(/Nog geen begrippen\. Maak er een op de tab Markeringen/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Generiek begrip gebruiken" })).toBeNull();
    r.unmount();
    api.lijstBegrippen.mockResolvedValue({ begrippen: [], generiek_te_gebruiken: 2 });
    render(h(BegrippenKader, { id: "wg1" }));
    expect(await screen.findByRole("button", { name: "Generiek begrip gebruiken" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Generiek begrip gebruiken" }));
    fireEvent.click(screen.getByText("Sluit"));
    expect(document.querySelector("[data-generiek-venster]")).toBeNull();
  });

  it("toont de fout als de begrippen niet laden, laadt opnieuw en ruimt de melding op", async () => {
    api.lijstBegrippen.mockRejectedValueOnce(new Error("kapot"));
    render(h(BegrippenKader, { id: "wg1" }));
    expect(await screen.findByText("Het begrippenkader kon niet worden geladen.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Opnieuw proberen" }));
    await waitFor(() => expect(kaarten().length).toBe(4));
    expect(screen.queryByText("Het begrippenkader kon niet worden geladen.")).toBeNull();
  });

  it("na een 412 bij verwijderen laadt de lijst opnieuw en zegt het waarom", async () => {
    api.verwijderBegrip.mockRejectedValueOnce({ status: 412, detail: "", data: { fout: "revisie_conflict" } });
    render(h(BegrippenKader, { id: "wg1" }));
    await waitFor(() => expect(kaarten().length).toBe(4));
    const aanslag = within(document.querySelector('[data-begrip-kaart="aanslag"]') as HTMLElement);
    fireEvent.click(aanslag.getByText("Verwijderen"));
    fireEvent.click(await aanslag.findByText("Verwijderen?"));
    expect(await screen.findByText(/Iemand anders wijzigde dit begrip net/)).toBeTruthy();
    await waitFor(() => expect(api.lijstBegrippen).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(document.querySelector('[data-begrip-kaart="aanslag"]')).toBeTruthy());
  });

  it("toont geen tellers zolang de lijst er niet is", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    api.lijstBegrippen.mockReturnValue(new Promise(() => undefined));
    render(h(BegrippenKader, { id: "wg1" }));
    await vi.advanceTimersByTimeAsync(3000);
    expect(chip(/^Alle/).textContent).not.toMatch(/\d/);
    vi.useRealTimers();
  });
});

describe("de tab Markeringen", () => {
  it("toont Nog zonder begrip met de uitleg, zonder voorstellen of herbeoordeling te laden", async () => {
    render(h(BegrippenKader, { id: "wg1", deel: "markeringen" }));
    expect(await screen.findByText("4 begrippen")).toBeTruthy();
    expect(document.querySelector("[data-nieuw-begrip-uitleg]")).toBeTruthy();
    expect(api.haalHerbeoordelingen).not.toHaveBeenCalled();
    expect(api.haalGroepen).not.toHaveBeenCalled();
  });
});
