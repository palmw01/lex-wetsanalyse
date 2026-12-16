// @vitest-environment happy-dom
//
// De open punten van een afleidingsregel (R3, ADR-018): de lezingen met hun grondslag, het besluit van de jurist (lezing,
// methode, motivering; signaleren aan beleid of wetgever), heropenen, omhangen naar een andere regel, en een nieuw punt
// vastleggen. Een revisieconflict laadt de nieuwste stand.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { OpenPunt } from "@/lib/openPunten";

const api = vi.hoisted(() => ({
  lijstOpenPunten: vi.fn(), besluitOpenPunt: vi.fn(), maakOpenPunt: vi.fn(), omhangOpenPunt: vi.fn(), haalRegel: vi.fn(), wijzigOpenPunt: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { OpenPunten } from "./OpenPunten";

const punt = (over: Partial<OpenPunt> & { id: string }, inhoud: Partial<OpenPunt["inhoud"]> = {}): OpenPunt => ({
  werkgebied_id: "wg1", status: "open", revisie: 3, soort: "interpretatiekeuze", soort_naam: "interpretatiekeuze",
  keuze: null, herkomst: "jurist", stand: { status: (over.status ?? "open") === "open" ? "te_doen" : "besloten", reden: "" }, ...over,
  inhoud: { soort: over.soort ?? "interpretatiekeuze", vraag: "Telt een deelbetaling?", toelichting: "",
    hangt_aan: [{ soort: "regel", id: "r1", geval: "" }],
    lezingen: [
      { label: "A", omschrijving: "Ja", grondslag: [{ soort: "markering", id: "e1", label: "art. 9 lid 1" }, { soort: "anders", id: "x", label: "" }] },
      { label: "B", omschrijving: "Nee", grondslag: [] },
    ],
    te_toetsen: [], ...inhoud },
} as OpenPunt);
const conflict = { status: 412, detail: "conflict", data: { fout: "revisie_conflict" } };

function toon(punten: OpenPunt[], props: Partial<Parameters<typeof OpenPunten>[0]> = {}) {
  api.lijstOpenPunten.mockResolvedValue(punten);
  const onBesluit = vi.fn();
  render(h(OpenPunten, { werkgebiedId: "wg1", regelId: "r1", revisie: 1, alleenLezen: false, onBesluit, gevallen: ["1", "2"], ...props }));
  return { onBesluit };
}
const rij = (id: string) => within(document.querySelector(`[data-open-punt="${id}"]`) as HTMLElement);

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset().mockResolvedValue({});
});
afterEach(() => cleanup());

describe("de lijst", () => {
  it("telt wat het accorderen tegenhoudt; een voorstel van Lex staat geel, met de grondslag van een lezing", async () => {
    toon([punt({ id: "p1", herkomst: "lex" }), punt({ id: "p2", status: "gekozen", soort: "onderzoekspunt", soort_naam: "onderzoekspunt",
      keuze: { gekozen: "", motivering: "Vragen bij de kennisgroep", methode: null, door: "ada", op: null } },
    { lezingen: [], hangt_aan: [{ soort: "geval", id: "r1", geval: "2" }],
      te_toetsen: [{ bronsoort: "wetsgeschiedenis", omschrijving: "MvT", getoetst: false, uitkomst: "" },
        { bronsoort: "jurisprudentie", omschrijving: "", getoetst: true, uitkomst: "bevestigd" }] })]);
    expect(await screen.findByText("1 open punt houdt het accorderen tegen tot je besluit.")).toBeTruthy();
    expect(rij("p1").getAllByText("Lezing A").length).toBeGreaterThan(0);
    fireEvent.click(rij("p1").getByText("Waarop lezing A rust (2)"));
    expect(rij("p1").getByText("art. 9 lid 1").getAttribute("href")).toContain("e1");
    expect(rij("p2").getByText("geval 2")).toBeTruthy();
    expect(rij("p2").getByText("Besloten")).toBeTruthy();
    expect(rij("p2").getByText("Vragen bij de kennisgroep")).toBeTruthy();
    expect(rij("p2").getByText("Nog te toetsen: wetsgeschiedenis (MvT)")).toBeTruthy();
    expect(rij("p2").getByText("Getoetst: jurisprudentie: bevestigd")).toBeTruthy();
    expect(rij("p2").getByText("1 punt moet nog getoetst worden.")).toBeTruthy();
  });

  it("alleen lezen: zonder punten niets; met punten geen knoppen; een laadfout zegt het", async () => {
    toon([], { alleenLezen: true });
    await waitFor(() => expect(api.lijstOpenPunten).toHaveBeenCalledWith("wg1", { soort: "regel", id: "r1" }));
    expect(document.querySelector("[data-open-punten]")).toBeNull();
    cleanup();
    toon([punt({ id: "p1" })], { alleenLezen: true });
    expect(await screen.findByText("Telt een deelbetaling?")).toBeTruthy();
    expect(screen.queryByText("Besluit vastleggen")).toBeNull();
    expect(screen.queryByText("Open punt toevoegen")).toBeNull();
    cleanup();
    api.lijstOpenPunten.mockRejectedValue(new Error(""));
    render(h(OpenPunten, { werkgebiedId: "wg1", regelId: "r1", revisie: 1, alleenLezen: false, onBesluit: vi.fn() }));
    expect(await screen.findByText("De open punten konden niet worden geladen.")).toBeTruthy();
  });
});

describe("het besluit", () => {
  it("vraagt lezing, motivering en methode; daarna vastleggen en de regel opnieuw laden", async () => {
    const { onBesluit } = toon([punt({ id: "p1" })]);
    const besluit = within(await screen.findByText("Besluit vastleggen").then((b) => b.closest("fieldset") as HTMLElement));
    fireEvent.click(besluit.getByText("Besluit vastleggen"));
    expect(besluit.getByText("Kies een lezing.")).toBeTruthy();
    fireEvent.click(besluit.getAllByRole("radio")[1]);
    expect(besluit.queryByText("Kies een lezing.")).toBeNull();
    fireEvent.change(besluit.getByLabelText("Waarom deze lezing"), { target: { value: "Volgt uit lid 2." } });
    fireEvent.change(besluit.getByLabelText("Methode van de interpretatie"), { target: { value: "grammaticaal" } });
    fireEvent.click(besluit.getByText("Besluit vastleggen"));
    await waitFor(() => expect(onBesluit).toHaveBeenCalled());
    expect(api.besluitOpenPunt).toHaveBeenCalledWith("wg1", "p1", 3, { gekozen: "B", motivering: "Volgt uit lid 2.", methode: "grammaticaal", uitkomst: null });
  });

  it("een interpretatiekeuze signaleren aan de wetgever; een conflict laadt opnieuw", async () => {
    api.besluitOpenPunt.mockRejectedValue(conflict);
    const { onBesluit } = toon([punt({ id: "p1" })]);
    fireEvent.change(await screen.findByLabelText("Signaleren"), { target: { value: "wetgever" } });
    fireEvent.click(screen.getAllByRole("radio")[0]);
    fireEvent.change(screen.getByLabelText("Waarom deze lezing"), { target: { value: "De wet is onduidelijk." } });
    fireEvent.change(screen.getByLabelText("Methode van de interpretatie"), { target: { value: "teleologisch" } });
    fireEvent.click(screen.getByText("Besluit vastleggen"));
    expect(await screen.findByText(/Iemand anders wijzigde dit punt net/)).toBeTruthy();
    expect(api.besluitOpenPunt).toHaveBeenCalledWith("wg1", "p1", 3, expect.objectContaining({ uitkomst: "gesignaleerd", geadresseerde: "wetgever", gekozen: "A" }));
    expect(onBesluit).toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Signaleren"), { target: { value: "niet" } });
  });

  it("ontbrekend beleid: signaleren is zonder lezing; een andere fout zegt het", async () => {
    api.besluitOpenPunt.mockRejectedValue({ status: 500, detail: "stuk" });
    toon([punt({ id: "p1", soort: "ontbrekend_uitvoeringsbeleid", soort_naam: "ontbrekend uitvoeringsbeleid" })]);
    fireEvent.click(await screen.findByText("Het beleid ontbreekt (signaleren)"));
    expect(screen.queryByRole("radiogroup", { name: "Kies een lezing" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Welk beleid ontbreekt"), { target: { value: "Geen beleidsregel." } });
    fireEvent.click(screen.getByText("Besluit vastleggen"));
    expect(await screen.findByText("stuk")).toBeTruthy();
    fireEvent.click(screen.getByText("Het beleid is er"));
    expect(screen.getByRole("radiogroup", { name: "Kies een lezing" })).toBeTruthy();
  });

  it("ontbrekend beleid dat je signaleert krijgt een vorm (G2); terug naar 'het beleid is er' wist hem", async () => {
    toon([punt({ id: "p1", soort: "ontbrekend_uitvoeringsbeleid", soort_naam: "ontbrekend uitvoeringsbeleid" }, { lezingen: [] })]);
    expect(screen.queryByLabelText("Vorm van het beleid")).toBeNull();
    fireEvent.click(await screen.findByText("Het beleid ontbreekt (signaleren)"));
    fireEvent.change(screen.getByLabelText("Vorm van het beleid"), { target: { value: "intern_document" } });
    fireEvent.change(screen.getByLabelText("Welk beleid ontbreekt"), { target: { value: "Geen afrondingsregel." } });
    fireEvent.click(screen.getByText("Besluit vastleggen"));
    await waitFor(() => expect(api.besluitOpenPunt).toHaveBeenCalledWith("wg1", "p1", 3,
      expect.objectContaining({ uitkomst: "gesignaleerd", vorm: "intern_document", motivering: "Geen afrondingsregel." })));
    fireEvent.click(screen.getByText("Het beleid is er"));
    expect(screen.queryByLabelText("Vorm van het beleid")).toBeNull();
  });

  it("heropenen zet een leeg besluit; een fout zegt het", async () => {
    api.besluitOpenPunt.mockRejectedValueOnce({ status: 500, detail: "stuk" }).mockResolvedValue({});
    const { onBesluit } = toon([punt({ id: "p1", status: "gekozen", keuze: { gekozen: "A", motivering: "x", methode: "grammaticaal", door: "", op: null } })]);
    fireEvent.click(await screen.findByText("Besluit heropenen"));
    expect(await screen.findByText("stuk")).toBeTruthy();
    fireEvent.click(screen.getByText("Besluit heropenen"));
    await waitFor(() => expect(onBesluit).toHaveBeenCalled());
    expect(api.besluitOpenPunt).toHaveBeenLastCalledWith("wg1", "p1", 3, { gekozen: "", motivering: "", methode: null });
  });
});

describe("omhangen", () => {
  it("naar de opvolger, met de gevallen van die regel; wat het punt verder raakt, blijft", async () => {
    api.haalRegel.mockResolvedValue({ inhoud: { gevallen: [{ label: "1" }, { label: "" }] } });
    const p = punt({ id: "p1" }, { hangt_aan: [{ soort: "regel", id: "r1", geval: "" }, { soort: "begrip", id: "c1", geval: "" }] as OpenPunt["inhoud"]["hangt_aan"] });
    const { onBesluit } = toon([p], { regels: [{ id: "r1", naam: "Oude regel" }, { id: "r2", naam: "" }], opvolger: "r2" });
    const details = (await screen.findByText("Omhangen", { selector: "summary *, summary" })).closest("details")!;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    expect((screen.getByLabelText("Naar regel") as HTMLSelectElement).value).toBe("r2");
    expect(screen.getByText("r2 (opvolger)")).toBeTruthy();
    await waitFor(() => expect((screen.getByLabelText("Naar geval") as HTMLSelectElement).disabled).toBe(false));
    expect(api.haalRegel).toHaveBeenCalledWith("wg1", "r2");
    fireEvent.change(screen.getByLabelText("Naar geval"), { target: { value: "1" } });
    fireEvent.click(document.querySelector("[data-omhangen-vastleggen]")!);
    await waitFor(() => expect(onBesluit).toHaveBeenCalled());
    expect(api.omhangOpenPunt).toHaveBeenCalledWith("wg1", "p1", 3, [{ soort: "geval", id: "r2", geval: "1" }, { soort: "begrip", id: "c1", geval: "" }]);
  });

  it("een andere regel kiezen leest zijn gevallen; een conflict laadt opnieuw", async () => {
    api.haalRegel.mockRejectedValue(new Error("weg"));
    api.omhangOpenPunt.mockRejectedValue(conflict);
    const { onBesluit } = toon([punt({ id: "p1" })], { regels: [{ id: "r1", naam: "Deze" }, { id: "r3", naam: "Andere" }] });
    const details = (await screen.findByText("Omhangen", { selector: "summary *, summary" })).closest("details")!;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    fireEvent.change(screen.getByLabelText("Naar regel"), { target: { value: "r3" } });
    await waitFor(() => expect(api.haalRegel).toHaveBeenLastCalledWith("wg1", "r3"));
    await waitFor(() => expect((document.querySelector("[data-omhangen-vastleggen]") as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(document.querySelector("[data-omhangen-vastleggen]")!);
    expect(await screen.findByText("conflict")).toBeTruthy();
    expect(onBesluit).toHaveBeenCalled();
  });
});

describe("een nieuw punt", () => {
  it("een interpretatiekeuze vraagt een vraag en twee lezingen, en hangt aan een geval", async () => {
    const { onBesluit } = toon([]);
    fireEvent.click(await screen.findByText("Open punt toevoegen"));
    fireEvent.click(screen.getByText("Vastleggen"));
    expect(screen.getByText("Zeg wat er open is.")).toBeTruthy();
    fireEvent.change(document.querySelector("[data-open-punt-vraag]")!, { target: { value: "Wat is tijdig?" } });
    fireEvent.change(document.querySelector('[data-open-punt-lezing="0"]')!, { target: { value: "Binnen de termijn" } });
    fireEvent.click(screen.getByText("Vastleggen"));
    expect(screen.getByText("Een interpretatiekeuze heeft ten minste twee lezingen.")).toBeTruthy();
    fireEvent.click(screen.getByText("Lezing toevoegen"));
    fireEvent.change(document.querySelector('[data-open-punt-lezing="2"]')!, { target: { value: "Op de dag zelf" } });
    fireEvent.change(screen.getByLabelText(/^Waar het aan hangt/), { target: { value: "2" } });
    fireEvent.click(screen.getByText("Vastleggen"));
    await waitFor(() => expect(onBesluit).toHaveBeenCalled());
    expect(api.maakOpenPunt).toHaveBeenCalledWith("wg1", expect.objectContaining({
      soort: "interpretatiekeuze", vraag: "Wat is tijdig?", hangt_aan: [{ soort: "geval", id: "r1", geval: "2" }],
      lezingen: [{ label: "A", omschrijving: "Binnen de termijn", grondslag: [] }, { label: "B", omschrijving: "Op de dag zelf", grondslag: [] }],
    }));
  });

  it("een onderzoekspunt heeft geen lezingen; een fout houdt het formulier open, annuleren sluit", async () => {
    api.maakOpenPunt.mockRejectedValue({ status: 422, detail: "te lang" });
    toon([]);
    fireEvent.click(await screen.findByText("Open punt toevoegen"));
    fireEvent.change(screen.getByLabelText(/^Soort/), { target: { value: "onderzoekspunt" } });
    expect(document.querySelector("[data-open-punt-lezing]")).toBeNull();
    fireEvent.change(document.querySelector("[data-open-punt-vraag]")!, { target: { value: "Uitzoeken" } });
    fireEvent.click(screen.getByText("Vastleggen"));
    expect(await screen.findByText("te lang")).toBeTruthy();
    fireEvent.click(screen.getByText("Annuleren"));
    expect(document.querySelector("[data-open-punt-formulier]")).toBeNull();
  });
});

describe("bij een begrip of een markering (G1)", () => {
  it("laadt de punten van het object en legt een nieuw punt eraan vast, zonder keuze van een geval", async () => {
    api.lijstOpenPunten.mockResolvedValue([]);
    render(h(OpenPunten, { werkgebiedId: "wg1", aan: { soort: "begrip", id: "b1" }, revisie: 2, alleenLezen: false, onBesluit: vi.fn() }));
    await waitFor(() => expect(api.lijstOpenPunten).toHaveBeenCalledWith("wg1", { soort: "begrip", id: "b1" }));
    fireEvent.click(await screen.findByText("Open punt toevoegen"));
    expect(screen.queryByText("Waar het aan hangt")).toBeNull();
    fireEvent.change(screen.getByLabelText("Soort"), { target: { value: "onderzoekspunt" } });
    fireEvent.change(document.querySelector("[data-open-punt-vraag]") as HTMLElement, { target: { value: "Valt een schenking eronder?" } });
    fireEvent.click(screen.getByText("Vastleggen"));
    await waitFor(() => expect(api.maakOpenPunt).toHaveBeenCalledWith("wg1", expect.objectContaining({
      soort: "onderzoekspunt", vraag: "Valt een schenking eronder?", hangt_aan: [{ soort: "begrip", id: "b1", geval: "" }] })));
  });

  it("een open punt dat de api zelf voorstelde (systeem) staat als voorstel, met aan wie het gaat", async () => {
    toon([punt({ id: "p1", herkomst: "systeem", geadresseerde: "wetgever" })]);
    expect(await screen.findByText("voor de wetgever")).toBeTruthy();
    expect(document.querySelector('[data-open-punt="p1"]')?.textContent).toContain("Voorstel van Lex");
  });
});

describe("de onderbouwing van een lezing (G12)", () => {
  const mvt = { soort: "wetsgeschiedenis" as const, vindplaats: "Kamerstukken II 2019/20, 35000, nr. 3", duiding: "ja, bedoeld",
    passage: "Een deelbetaling telt mee.", door: "lex" as const };
  const ecli = { soort: "jurisprudentie" as const, vindplaats: "ECLI:NL:HR:2020:1", instantie: "HR", onherroepelijk: "ja" as const,
    passage: "Het telt.", door: "jurist" as const };
  const geladen = () => waitFor(() => expect(document.querySelector('[data-open-punt="p1"]')).toBeTruthy());
  const metBronnen = () => punt({ id: "p1" }, {
    lezingen: [{ label: "A", omschrijving: "Ja", grondslag: [], onderbouwing: [mvt] }, { label: "B", omschrijving: "Nee", grondslag: [] }],
    onderbouwing: [ecli],
    te_toetsen: [{ bronsoort: "wetsgeschiedenis", omschrijving: "MvT", getoetst: false, uitkomst: "" }],
  });

  it("toont per lezing de bronnen met passage, instantie en wie ze vond", async () => {
    toon([metBronnen()]);
    await geladen();
    fireEvent.click(rij("p1").getByText("Onderbouwing van lezing A (1)"));
    expect(rij("p1").getByText("“Een deelbetaling telt mee.”")).toBeTruthy();
    expect(rij("p1").getByText("· gevonden door Lex")).toBeTruthy();
    fireEvent.click(rij("p1").getByText("Onderbouwing bij het punt (1)"));
    expect(rij("p1").getByText(/ECLI:NL:HR:2020:1 \(HR, onherroepelijk: ja\)/)).toBeTruthy();
  });

  it("neemt de vondst over als uitkomst: een PATCH van de jurist die alleen die toets afvinkt", async () => {
    const { onBesluit } = toon([metBronnen()]);
    await geladen();
    fireEvent.click(rij("p1").getByText("Neem de vondst over als uitkomst"));
    const veld = rij("p1").getByLabelText(/Uitkomst van de toets/) as HTMLTextAreaElement;
    expect(veld.value).toBe("Kamerstukken II 2019/20, 35000, nr. 3: ja, bedoeld");
    fireEvent.change(veld, { target: { value: "De MvT bevestigt lezing A." } });
    fireEvent.click(rij("p1").getByText("Toets afvinken"));
    await waitFor(() => expect(api.wijzigOpenPunt).toHaveBeenCalled());
    const [wg, id, revisie, inhoud] = api.wijzigOpenPunt.mock.calls[0];
    expect([wg, id, revisie]).toEqual(["wg1", "p1", 3]);
    expect(inhoud.te_toetsen).toEqual([{ bronsoort: "wetsgeschiedenis", omschrijving: "MvT", getoetst: true, uitkomst: "De MvT bevestigt lezing A." }]);
    expect(inhoud.lezingen[0].onderbouwing).toBeUndefined();
    expect(api.besluitOpenPunt).not.toHaveBeenCalled();
    await waitFor(() => expect(onBesluit).toHaveBeenCalled());
  });

  it("vraagt een uitkomst, meldt een conflict en annuleert", async () => {
    toon([metBronnen()]);
    await geladen();
    fireEvent.click(rij("p1").getByText("Neem de vondst over als uitkomst"));
    fireEvent.change(rij("p1").getByLabelText(/Uitkomst van de toets/), { target: { value: "  " } });
    fireEvent.click(rij("p1").getByText("Toets afvinken"));
    expect(await rij("p1").findByText("Zeg wat de toets opleverde.")).toBeTruthy();
    api.wijzigOpenPunt.mockRejectedValueOnce(conflict);
    fireEvent.change(rij("p1").getByLabelText(/Uitkomst van de toets/), { target: { value: "ja" } });
    fireEvent.click(rij("p1").getByText("Toets afvinken"));
    expect(await rij("p1").findByText(/Iemand anders wijzigde dit punt/)).toBeTruthy();
    fireEvent.click(rij("p1").getByText("Annuleren"));
    expect(rij("p1").getByText("Neem de vondst over als uitkomst")).toBeTruthy();
  });

  it("geen knop zonder vondst van die soort, en niet alleen-lezend", async () => {
    toon([punt({ id: "p1" }, { te_toetsen: [{ bronsoort: "wetsgeschiedenis", omschrijving: "", getoetst: false, uitkomst: "" }] })]);
    await geladen();
    expect(rij("p1").queryByText("Neem de vondst over als uitkomst")).toBeNull();
    cleanup();
    toon([metBronnen()], { alleenLezen: true });
    await geladen();
    expect(rij("p1").queryByText("Neem de vondst over als uitkomst")).toBeNull();
  });
});
