// @vitest-environment happy-dom
//
// De voorstelkaartjes van Lex op de tab Regels (ADR-021 §7; kaartjes die iets zeggen, 18 dec 2026): het kaartje in het
// patroon van de begripskaart, de uitklap met bepaling en *Begrip maken*, en de knoppen *Regel maken* en *Niet nu*.
import { cleanup, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RegelVoorstel } from "@/lib/regelVoorstellen";

const api = vi.hoisted(() => ({
  haalRegelVoorstellen: vi.fn(), legRegelVoorstelWeg: vi.fn(), maakRegelUitVoorstel: vi.fn(),
  maakUitvoerbegripVoorVoorstel: vi.fn(),
}));
const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("@/lib/uiSpoor", () => ({ metSpoor: (_n: string, f: () => unknown) => f() }));

import { RegelVoorstelKaart, useRegelVoorstellen } from "./RegelVoorstellen";

const LANG = "De eerste termijn vervalt één maand na de dagtekening van het aanslagbiljet en elk van de volgende termijnen "
  + "telkens een maand later, tenzij de ontvanger anders bepaalt bij een beschikking die hij daartoe geeft.";

const voorstel = (over: Partial<RegelVoorstel> = {}): RegelVoorstel => ({
  id: "v1", werkgebied_id: "wg1", sleutel: "el:e1", uitvoer: "vervaldag van de eerste termijn", uitvoer_begrip_id: "",
  soort: "rekenregel", waarom: "het skelet heeft operatoren", element_ids: ["e1"], concept: { gevallen: [] },
  invoer: [{ begrip_id: "b1", naam: "dagtekening van het aanslagbiljet" }, { begrip_id: "b1", naam: "dubbel" }],
  ontbreekt: ["een maand"], signalen: [], kan_maken: false, status: "open", reden: "", regel_id: null,
  gemaakt: "2026-12-18", gewijzigd: "2026-12-18",
  bron: { element_id: "e1", label: "Invorderingswet 1990, art. 9 lid 5", citaat: LANG },
  uitvoer_vraag: { naam: "vervaldag van de eerste termijn", soort: "datum", waarom: "lid 5 noemt een termijn na de dagtekening" },
  grondslag: "art. 9 lid 5 rekent met 'na': een berekening van een datum",
  ...over,
} as RegelVoorstel);

const knop = (naam: string) => screen.getByRole("button", { name: naam }) as HTMLButtonElement;

beforeEach(() => {
  for (const f of [...Object.values(api), router.push]) f.mockReset();
});
afterEach(() => cleanup());

describe("het kaartje", () => {
  it("vraagt om de uitvoer, met bepaling, grondslag, invoer en wat nog nodig is in de uitklap", () => {
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: voorstel(), onBesloten: vi.fn(), onFout: vi.fn() }));
    expect(screen.getByText("Wat bepaalt deze bepaling?")).toBeTruthy();
    expect(knop("Regel maken").disabled).toBe(true);
    expect(document.querySelector("[data-voorstel-meer] summary")?.textContent).toContain("Bepaling en begrip maken");
    expect(document.querySelector("[data-voorstel-citaat]")?.textContent).toContain("De eerste termijn vervalt");
    expect(document.querySelector("[data-uitvoer-vraag]")).toBeTruthy();
    expect(document.querySelectorAll("[data-invoer] a, [data-invoer] button, [data-invoer] span span").length).toBeGreaterThan(0);
    expect(document.querySelector("[data-ontbreekt]")?.textContent).toContain("een maand");
    expect(screen.queryByText("het skelet heeft operatoren")).toBeNull();
  });

  it("klapt een lange bepaling uit en weer in", () => {
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: voorstel(), onBesloten: vi.fn(), onFout: vi.fn() }));
    fireEvent.click(screen.getByRole("button", { name: "Hele bepaling" }));
    expect(screen.getByRole("button", { name: "Minder" }).getAttribute("aria-expanded")).toBe("true");
  });

  it("een ouder voorstel zonder de nieuwe velden heeft geen uitklap", () => {
    const oud = voorstel({ bron: null, uitvoer_vraag: null, grondslag: "", invoer: [], ontbreekt: [], uitvoer_begrip_id: "u1", kan_maken: true });
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: oud, onBesloten: vi.fn(), onFout: vi.fn() }));
    expect(document.querySelector("[data-voorstel-meer]")).toBeNull();
    expect(knop("Regel maken").disabled).toBe(false);
  });
});

describe("Begrip maken", () => {
  it("stuurt de (aangepaste) naam met de soort en laadt opnieuw", async () => {
    api.maakUitvoerbegripVoorVoorstel.mockResolvedValue({});
    const onBesloten = vi.fn();
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: voorstel(), onBesloten, onFout: vi.fn() }));
    const veld = screen.getByLabelText("Naam van het begrip dat deze regel bepaalt") as HTMLInputElement;
    expect(veld.value).toBe("vervaldag van de eerste termijn");
    fireEvent.change(veld, { target: { value: "  vervaldag  " } });
    fireEvent.click(knop("Begrip maken"));
    await waitFor(() => expect(onBesloten).toHaveBeenCalled());
    expect(api.maakUitvoerbegripVoorVoorstel).toHaveBeenCalledWith("wg1", "v1", "vervaldag", "datum");
  });

  it("zonder naam gebeurt er niets; een fout komt bij onFout", async () => {
    api.maakUitvoerbegripVoorVoorstel.mockRejectedValue(new Error("stuk"));
    const onFout = vi.fn();
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: voorstel(), onBesloten: vi.fn(), onFout }));
    const veld = screen.getByLabelText("Naam van het begrip dat deze regel bepaalt");
    fireEvent.change(veld, { target: { value: "   " } });
    expect(knop("Begrip maken").disabled).toBe(true);
    fireEvent.submit(veld.closest("form") as HTMLFormElement);
    expect(api.maakUitvoerbegripVoorVoorstel).not.toHaveBeenCalled();
    fireEvent.change(veld, { target: { value: "vervaldag" } });
    fireEvent.click(knop("Begrip maken"));
    await waitFor(() => expect(onFout).toHaveBeenCalled());
  });
});

describe("Regel maken en Niet nu", () => {
  const klaar = voorstel({ uitvoer_vraag: null, uitvoer_begrip_id: "u1", kan_maken: true });

  it("maakt de regel en opent hem; een melding over het concept komt bij onFout", async () => {
    api.maakRegelUitVoorstel.mockResolvedValue({ voorstel: klaar, regel: { id: "r9" }, concept_overgenomen: false, melding: "" });
    const onFout = vi.fn();
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: klaar, onBesloten: vi.fn(), onFout }));
    fireEvent.click(knop("Regel maken"));
    await waitFor(() => expect(router.push).toHaveBeenCalled());
    expect(String(router.push.mock.calls[0][0])).toContain("r9");
    expect(onFout).toHaveBeenCalledWith("De regel is gemaakt zonder het concept van Lex.");
  });

  it("een mislukte Regel maken meldt de fout en laadt opnieuw", async () => {
    api.maakRegelUitVoorstel.mockRejectedValue(new Error("stuk"));
    const onBesloten = vi.fn();
    const onFout = vi.fn();
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: klaar, onBesloten, onFout }));
    fireEvent.click(knop("Regel maken"));
    await waitFor(() => expect(onBesloten).toHaveBeenCalled());
    expect(onFout).toHaveBeenCalled();
    expect(router.push).not.toHaveBeenCalled();
  });

  it("Niet nu legt het weg, ook als dat mislukt laadt het opnieuw", async () => {
    api.legRegelVoorstelWeg.mockRejectedValueOnce(new Error("stuk")).mockResolvedValueOnce(undefined);
    const onBesloten = vi.fn();
    const onFout = vi.fn();
    render(h(RegelVoorstelKaart, { werkgebiedId: "wg1", v: klaar, onBesloten, onFout }));
    fireEvent.click(knop("Niet nu"));
    await waitFor(() => expect(onBesloten).toHaveBeenCalledTimes(1));
    expect(onFout).toHaveBeenCalledTimes(1);
    fireEvent.click(knop("Niet nu"));
    await waitFor(() => expect(onBesloten).toHaveBeenCalledTimes(2));
    expect(api.legRegelVoorstelWeg).toHaveBeenCalledWith("wg1", "v1");
  });
});

describe("useRegelVoorstellen", () => {
  it("laadt de voorstellen, of zet een fout", async () => {
    api.haalRegelVoorstellen.mockResolvedValueOnce([voorstel()]);
    const goed = renderHook(() => useRegelVoorstellen("wg1", true));
    await waitFor(() => expect(goed.result.current.voorstellen).toHaveLength(1));
    api.haalRegelVoorstellen.mockRejectedValueOnce(new Error("stuk"));
    const fout = renderHook(() => useRegelVoorstellen("wg1", true));
    await waitFor(() => expect(fout.result.current.fout).toBeTruthy());
  });

  it("laadt niets als het uit staat", () => {
    renderHook(() => useRegelVoorstellen("wg1", false));
    expect(api.haalRegelVoorstellen).not.toHaveBeenCalled();
  });
});
