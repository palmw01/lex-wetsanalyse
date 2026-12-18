// @vitest-environment happy-dom
//
// De voorbeeldtabel van een afleidingsregel (ADR-021 §5, PR 5): een kolom per voorbeeld, een rij per invoervariabele met
// de naam als link, de uitvoer met wat code voorspelt en een markering als dat afwijkt, het oordeel met twee klikken,
// *Open punt maken* bij nee, de voetnoten, en ter plekke bewerken: kolommen toevoegen en verwijderen, waarden invullen.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RegelVoorbeeld, VoorbeeldRegel } from "@/lib/regelVoorbeelden";

const api = vi.hoisted(() => ({ maakOpenPunt: vi.fn() }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { RegelVoorbeelden } from "./RegelVoorbeelden";

const vb = (over: Partial<RegelVoorbeeld> = {}): RegelVoorbeeld =>
  ({ waarden: [], uitvoer: "", oordeel: "open", toelichting: "", geval: "", ...over });

const regel = (over: Partial<VoorbeeldRegel> = {}, inhoud: Partial<VoorbeeldRegel["inhoud"]> = {}): VoorbeeldRegel => ({
  id: "r1", werkgebied_id: "wg1", revisie: 4,
  inhoud: {
    gevallen: [{ label: "" }],
    voorbeelden: [
      vb({ waarden: [{ begrip_id: "a", waarde: "1000" }, { begrip_id: "p", waarde: "4" }], uitvoer: "40", toelichting: "lid 1" }),
      vb({ waarden: [{ begrip_id: "a", waarde: "onbekend" }], uitvoer: "50", oordeel: "nee" }),
    ],
    ...inhoud,
  },
  relaties: {
    uitvoer: { id: "u", naam: "verschuldigde rente" },
    invoer: [{ id: "a", naam: "aanslagbedrag" }],
    parameters: [{ id: "p", naam: "rentepercentage" }],
  },
  voorspellingen: [{ nr: 1, uitvoer: "40", kan: true, reden: "" }, { nr: 2, uitvoer: "45", kan: true, reden: "" }],
  ...over,
});

function toon(props: Partial<Parameters<typeof RegelVoorbeelden>[0]> = {}) {
  const onOpslaan = vi.fn().mockResolvedValue(undefined);
  const onOordeel = vi.fn().mockResolvedValue(undefined);
  const onOpenPunt = vi.fn();
  render(h(RegelVoorbeelden, { regel: regel(), onOpslaan, onOordeel, onOpenPunt, alleenLezen: false, weergave: "pagina", ...props }));
  return { onOpslaan, onOordeel, onOpenPunt };
}

beforeEach(() => { api.maakOpenPunt.mockReset().mockResolvedValue({}); });
afterEach(() => cleanup());

describe("de tabel lezen", () => {
  it("is een echte tabel: een kolom per voorbeeld, een rij per variabele, met kopcellen", () => {
    toon();
    const tabel = screen.getByRole("table");
    expect(within(tabel).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(["Variabele", "Voorbeeld 1", "Voorbeeld 2"]);
    const rijkoppen = within(tabel).getAllByRole("rowheader").map((c) => c.textContent);
    expect(rijkoppen).toEqual(["aanslagbedrag", "rentepercentageparameter", "verschuldigde renteuitvoer (voorspelling)", "juridisch juist?"]);
    expect(screen.getByRole("link", { name: "aanslagbedrag" }).getAttribute("href")).toBe("/werkgebieden/wg1/begrippen/a");
    expect(screen.getByText("1000")).toBeTruthy();
    expect(screen.getByText("onbekend").tagName).toBe("EM");
  });

  it("toont wat code voorspelt en markeert een afwijking", () => {
    toon();
    expect(screen.getByText("code: 45")).toBeTruthy();
    const af = document.querySelectorAll("[data-afwijking]");
    expect(af).toHaveLength(1);
    expect(af[0].textContent).toContain("wijkt af");
  });

  it("zet de toelichting als voetnoot onder de tabel", () => {
    toon();
    const noten = screen.getByRole("list", { name: "Toelichting per voorbeeld" });
    expect(noten.textContent).toBe("1. lid 1");
  });

  it("noemt de reden waarom code niet rekent één keer", () => {
    toon({ regel: regel({ voorspellingen: [{ nr: 1, uitvoer: "", kan: false, reden: "de uitkomst is leeg" },
      { nr: 2, uitvoer: "", kan: false, reden: "de uitkomst is leeg" }] }) });
    expect(screen.getAllByText(/Code rekent de uitvoer niet mee: de uitkomst is leeg/)).toHaveLength(1);
    expect(screen.queryByText(/code:/)).toBeNull();
  });

  it("zonder voorbeelden: een lege toestand", () => {
    toon({ regel: regel({}, { voorbeelden: [] }), weergave: "paneel" });
    expect(screen.getByText("Nog geen voorbeelden.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("alleen lezen: geen bewerken en geen oordeelknoppen", () => {
    toon({ alleenLezen: true });
    expect(screen.queryByLabelText("Voorbeelden bewerken")).toBeNull();
    expect(screen.queryByText("Ja")).toBeNull();
    expect(screen.queryByText("Open punt maken")).toBeNull();
  });

  it("in het paneel opent een begrip via de aanroeper", () => {
    const onNaarBegrip = vi.fn();
    toon({ onNaarBegrip, weergave: "paneel" });
    fireEvent.click(screen.getByRole("button", { name: "verschuldigde rente" }));
    expect(onNaarBegrip).toHaveBeenCalledWith("u");
  });
});

describe("het oordeel", () => {
  it("ja met een tweede klik", async () => {
    const { onOordeel } = toon();
    const ja = screen.getByLabelText("Voorbeeld 1 is juridisch juist");
    fireEvent.click(ja);
    expect(onOordeel).not.toHaveBeenCalled();
    fireEvent.click(ja);
    await waitFor(() => expect(onOordeel).toHaveBeenCalledWith(1, "ja"));
  });

  it("terug naar open, en een fout zegt het", async () => {
    const { onOordeel } = toon();
    onOordeel.mockRejectedValueOnce({ status: 409, detail: "Revisie veranderd." });
    fireEvent.click(screen.getByLabelText("Voorbeeld 2 terug naar open"));
    expect(await screen.findByText("Revisie veranderd.")).toBeTruthy();
    expect(onOordeel).toHaveBeenCalledWith(2, "open");
  });

  it("bij nee: een open punt aan de regel", async () => {
    const { onOpenPunt } = toon();
    fireEvent.click(screen.getByLabelText("Open punt maken bij voorbeeld 2"));
    expect(await screen.findByText("Open punt gemaakt")).toBeTruthy();
    const [wg, inhoud] = api.maakOpenPunt.mock.calls[0];
    expect(wg).toBe("wg1");
    expect(inhoud).toMatchObject({ soort: "onderzoekspunt", hangt_aan: [{ soort: "regel", id: "r1", geval: "" }] });
    expect(inhoud.vraag).toMatch(/^Voorbeeld 2 \(uitvoer 50\)/);
    expect(onOpenPunt).toHaveBeenCalled();
  });

  it("een mislukt open punt zegt het en laat de knop staan", async () => {
    api.maakOpenPunt.mockRejectedValueOnce({ status: 500, detail: "Stuk." });
    toon();
    fireEvent.click(screen.getByLabelText("Open punt maken bij voorbeeld 2"));
    expect(await screen.findByText("Stuk.")).toBeTruthy();
    expect(screen.getByLabelText("Open punt maken bij voorbeeld 2")).toBeTruthy();
  });
});

describe("bewerken ter plekke", () => {
  it("waarden invullen, een kolom toevoegen en opslaan", async () => {
    const { onOpslaan } = toon();
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    fireEvent.click(screen.getByText("Voorbeeld toevoegen"));
    fireEvent.change(screen.getByLabelText("aanslagbedrag, voorbeeld 3"), { target: { value: "500" } });
    fireEvent.change(screen.getByLabelText("Uitvoer, voorbeeld 3"), { target: { value: "onbekend" } });
    fireEvent.change(screen.getByLabelText("Toelichting, voorbeeld 3"), { target: { value: "grensgeval" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(onOpslaan).toHaveBeenCalled());
    const uit = onOpslaan.mock.calls[0][0] as RegelVoorbeeld[];
    expect(uit).toHaveLength(3);
    expect(uit[2]).toEqual({ waarden: [{ begrip_id: "a", waarde: "500" }], uitvoer: "onbekend", oordeel: "open", toelichting: "grensgeval", geval: "" });
    // Het niet gewijzigde voorbeeld houdt zijn oordeel.
    expect(uit[1].oordeel).toBe("nee");
    await waitFor(() => expect(screen.queryByText("Opslaan")).toBeNull());
  });

  it("een kolom verwijderen; Annuleren zet alles terug", () => {
    const { onOpslaan } = toon();
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    fireEvent.click(screen.getByLabelText("Voorbeeld 1 verwijderen"));
    expect(screen.getAllByRole("columnheader")).toHaveLength(2);
    fireEvent.click(screen.getByText("Annuleren"));
    expect(screen.getAllByRole("columnheader")).toHaveLength(3);
    expect(onOpslaan).not.toHaveBeenCalled();
  });

  it("een fout bij opslaan blijft bij de tabel", async () => {
    const { onOpslaan } = toon();
    onOpslaan.mockRejectedValueOnce({ status: 412, detail: "Iemand anders wijzigde de regel." });
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    fireEvent.click(screen.getByLabelText("Voorbeeld 2 verwijderen"));
    fireEvent.click(screen.getByText("Opslaan"));
    expect(await screen.findByText("Iemand anders wijzigde de regel.")).toBeTruthy();
    expect(screen.getByText("Opslaan")).toBeTruthy();
  });

  it("bij meer gevallen kies je per voorbeeld het geval", async () => {
    const { onOpslaan } = toon({ regel: regel({}, { gevallen: [{ label: "lid 1" }, { label: "lid 2" }],
      voorbeelden: [vb({ uitvoer: "1", oordeel: "ja", geval: "lid 1" })] }) });
    expect(screen.getByRole("rowheader", { name: "geval" })).toBeTruthy();
    expect(screen.getByText("Nog zonder juist voorbeeld: lid 2.")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    fireEvent.change(screen.getByLabelText("Geval, voorbeeld 1"), { target: { value: "lid 2" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(onOpslaan).toHaveBeenCalled());
    expect(onOpslaan.mock.calls[0][0][0]).toMatchObject({ geval: "lid 2", oordeel: "open" });
  });
});

describe("een geval zonder label (review F1)", () => {
  it("is niet te kiezen, en de tabel zegt dat het eerst een label vraagt", () => {
    toon({ regel: regel({}, { gevallen: [{ label: "lid 1" }, { label: "" }], voorbeelden: [vb({ uitvoer: "1" })] }) });
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    const opties = [...(screen.getByLabelText("Geval, voorbeeld 1") as HTMLSelectElement).options];
    expect(opties.map((o) => [o.value, o.textContent, o.disabled])).toEqual([
      ["", "–", false], ["lid 1", "lid 1", false], ["", "geval 2 (nog zonder label)", true],
    ]);
    expect(document.querySelector("[data-geval-zonder-label]")?.textContent).toContain("geval 2");
  });

  it("meldt onbewaarde wijzigingen bij de bewaker (review F5)", async () => {
    const onOnbewaard = vi.fn();
    toon({ onOnbewaard, regel: regel({}, { voorbeelden: [vb({ uitvoer: "1" })] }) });
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    fireEvent.click(screen.getByText("Voorbeeld toevoegen"));
    await waitFor(() => expect(onOnbewaard).toHaveBeenLastCalledWith(true));
  });
});

describe("invoervelden per soort van het waardebereik", () => {
  const metBereik = (over: Partial<VoorbeeldRegel> = {}) => regel({
    relaties: {
      uitvoer: { id: "u", naam: "heeft recht", waardebereik: { soort: "waar_onwaar" } },
      invoer: [
        { id: "a", naam: "aanslagbedrag", waardebereik: { soort: "bedrag", decimalen: 2 } },
        { id: "t", naam: "dagtekening", waardebereik: { soort: "datum" } },
        { id: "m", naam: "moment", waardebereik: { soort: "tijdstip" } },
        { id: "o", naam: "maand", waardebereik: { soort: "opsomming", waarden: ["april", "mei"] } },
      ],
      parameters: [{ id: "p", naam: "rentepercentage", waardebereik: { soort: "percentage" } }],
    },
    voorspellingen: [{ nr: 1, uitvoer: "ONWAAR", kan: true, reden: "" }, { nr: 2, uitvoer: "", kan: false, reden: "geen geval van toepassing" }],
    signalen: [{ code: "waarde_buiten_bereik", melding: "Voorbeeld 1: maand juni valt buiten het bereik." }],
    ...over,
  }, { voorbeelden: [vb({ waarden: [{ begrip_id: "a", waarde: "1000" }, { begrip_id: "p", waarde: "4" }, { begrip_id: "o", waarde: "juni" }], uitvoer: "WAAR" })] });

  it("leest met de eenheid, toont de signalen en de voorspelling", () => {
    toon({ regel: metBereik() });
    expect(screen.getByText("1000 euro")).toBeTruthy();
    expect(screen.getByText("4 %")).toBeTruthy();
    expect(screen.getByText("Voorbeeld 1: maand juni valt buiten het bereik.")).toBeTruthy();
    expect(screen.getByText("code: ONWAAR")).toBeTruthy();
    expect(document.querySelector("[data-afwijking]")).toBeTruthy();
  });

  it("toont 'geen geval van toepassing' in de kolom, niet boven de tabel", () => {
    const r = metBereik();
    r.inhoud.voorbeelden.push(vb({ uitvoer: "WAAR" }));
    toon({ regel: r });
    expect(screen.getByText("code: geen geval van toepassing")).toBeTruthy();
    expect(screen.queryByText(/Code rekent de uitvoer niet mee/)).toBeNull();
  });

  it("geeft elk veld zijn soort; onbekend kan altijd; waar of onwaar als keuze", async () => {
    const { onOpslaan } = toon({ regel: metBereik() });
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    expect((screen.getByLabelText("aanslagbedrag, voorbeeld 1") as HTMLInputElement).type).toBe("number");
    expect((screen.getByLabelText("aanslagbedrag, voorbeeld 1") as HTMLInputElement).step).toBe("0.01");
    expect(screen.getByText("euro")).toBeTruthy();
    expect((screen.getByLabelText("dagtekening, voorbeeld 1") as HTMLInputElement).type).toBe("date");
    expect((screen.getByLabelText("moment, voorbeeld 1") as HTMLInputElement).type).toBe("datetime-local");
    const maand = screen.getByLabelText("maand, voorbeeld 1") as HTMLInputElement;
    expect(maand.type).toBe("text");
    expect(maand.value).toBe("juni");
    const uitvoer = screen.getByLabelText("Uitvoer, voorbeeld 1") as HTMLSelectElement;
    expect([...uitvoer.options].map((o) => o.value)).toEqual(["", "WAAR", "ONWAAR", "onbekend"]);

    fireEvent.change(screen.getByLabelText("dagtekening, voorbeeld 1"), { target: { value: "2026-07-01" } });
    fireEvent.click(screen.getByLabelText("aanslagbedrag, voorbeeld 1: onbekend"));
    expect((screen.getByLabelText("aanslagbedrag, voorbeeld 1") as HTMLInputElement).disabled).toBe(true);
    fireEvent.change(uitvoer, { target: { value: "ONWAAR" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(onOpslaan).toHaveBeenCalled());
    const [v] = onOpslaan.mock.calls[0][0] as RegelVoorbeeld[];
    expect(v.uitvoer).toBe("ONWAAR");
    expect(v.waarden).toEqual([{ begrip_id: "a", waarde: "onbekend" }, { begrip_id: "p", waarde: "4" },
      { begrip_id: "o", waarde: "juni" }, { begrip_id: "t", waarde: "2026-07-01" }]);
  });

  it("onbekend weer uitzetten maakt het veld leeg", () => {
    toon({ regel: metBereik() });
    fireEvent.click(screen.getByLabelText("Voorbeelden bewerken"));
    const vink = screen.getByLabelText("rentepercentage, voorbeeld 1: onbekend") as HTMLInputElement;
    fireEvent.click(vink);
    expect(vink.checked).toBe(true);
    fireEvent.click(vink);
    expect((screen.getByLabelText("rentepercentage, voorbeeld 1") as HTMLInputElement).value).toBe("");
  });
});
