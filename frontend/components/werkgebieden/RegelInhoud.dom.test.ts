// @vitest-environment happy-dom
//
// De regelpagina is de begrippagina (ADR-021 §4): de blokken, ter plekke bewerken per blok (de gevallen in twee lagen,
// de kenmerken), de passages, de smalle poort, en het menu ⋯ met *Nieuwe versie* en *Verwijderen*. Accorderen en
// afwijzen kunnen zonder reden (besluit gebruiker 10 dec 2026); een afgewezen regel vervangen vraagt een opvolger.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement as h, Fragment } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Regel, RegelKeten } from "@/lib/regels";
import type { RegelStand } from "@/lib/useRegel";

const api = vi.hoisted(() => ({
  accordeerRegel: vi.fn(), wijsRegelAf: vi.fn(), heropenRegel: vi.fn(), beoordeelRegelPassages: vi.fn(),
  ontkoppelRegelPassage: vi.fn(), beoordeelVoorbeeld: vi.fn(), haalRegelRevisies: vi.fn(), nieuweRegelVersie: vi.fn(),
  lijstOpenPunten: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));

import { BeoordelingBlok, RegelInhoud, RegelStatus, useRegelMenu } from "./RegelInhoud";

const b = (begrip_id: string) => ({ soort: "begrip" as const, begrip_id });

const regel = (over: Partial<Regel> = {}) => ({
  id: "r4", werkgebied_id: "w", status: "concept", revisie: 3, herkomst: "jurist", opvolger_van: null, vervangen_door: null,
  naam: "bepalen termijnbedrag", stand: { status: "te_doen", reden: "Accorderen." },
  inhoud: {
    soort: "rekenregel", regelbegrip_id: "rb", uitvoer_begrip_id: "tb", onderwerp_begrip_id: "", tijd_begrip_id: "",
    lidwoord: "het", gevallen: [{ label: "", uitkomst: [b("bedrag")], voorwaarden: null }],
    voorbeelden: [{ waarden: [{ begrip_id: "bedrag", waarde: "1200" }], uitvoer: "100", oordeel: "open", toelichting: "", geval: "" }],
    uitleg: "Het bedrag per termijn.", toelichting: "", eigenaar: "", geldig_vanaf: "", geldig_tot: "", interpretatiebronnen: [],
  },
  regeltekst: { tekst: "Het termijnbedrag moet berekend worden als het bedrag.", markdown: "Het _termijnbedrag_ moet berekend worden als _bedrag_.", gevallen: [] },
  passages: [
    { koppeling_id: "k1", element_id: "e1", klasse: "Afleidingsregel", tekst: "in gelijke termijnen", vindplaats: "art. 9 lid 1",
      bronreferentie: "urn:bwb:x", beoordeling: "open", actueel: true },
    { koppeling_id: "k2", element_id: "e2", klasse: "Variabele", tekst: "het bedrag", vindplaats: "art. 9 lid 2",
      bronreferentie: "", beoordeling: "open", actueel: false },
  ],
  relaties: { uitvoer: { id: "tb", naam: "termijnbedrag", status: "concept" }, invoer: [{ id: "bedrag", naam: "bedrag", status: "geaccordeerd" }],
    parameters: [], afgeleid_door: [{ id: "r2", naam: "bepalen bedrag" }], invoer_van: [] },
  voorspellingen: [], poort: { mag: true, redenen: [] }, signalen: [{ code: "x", melding: "Een signaal." }],
  geaccordeerd_door: null, geaccordeerd_op: null, aangemaakt_door: "j", aangemaakt: null, gewijzigd: null,
  ...over,
}) as unknown as Regel;

const KETEN = { regels: [{ id: "r4", naam: "deze" }, { id: "r5", naam: "andere" }], volgorde: [], pijlen: [], basisgegevens: [], signalen: [] } as unknown as RegelKeten;

function stand(over: Partial<RegelStand> = {}) {
  const muteer = vi.fn(async (actie: (r: number) => Promise<unknown>) => { await actie(3); return true; });
  const wijzig = vi.fn(async () => true);
  return {
    regel: regel(), fout: null, melding: null, bezig: false, laad: vi.fn(), muteer, wijzig, alleenLezen: false, keten: KETEN,
    lex: null, voorstellen: [], verouderd: null, overnemen: vi.fn(), afwijzen: vi.fn(),
    begrippen: [
      { id: "tb", status: "concept", inhoud: { naam: "termijnbedrag" } },
      { id: "bedrag", status: "geaccordeerd", inhoud: { naam: "bedrag" } },
      { id: "aantal", status: "concept", inhoud: { naam: "aantal termijnen" } },
    ],
    ...over,
  } as unknown as RegelStand & { muteer: typeof muteer; wijzig: typeof wijzig };
}

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset().mockResolvedValue({});
  api.lijstOpenPunten.mockResolvedValue([]);
  api.haalRegelRevisies.mockResolvedValue([{ revisie: 1, actie: "regel-aangemaakt", detail: null, status: "concept", actor: "j", tijdstip: null }]);
});
afterEach(() => cleanup());

// De terminvoer (`TermInvoer`): `/` opent het menu, Enter kiest de beste treffer of bevestigt een getypte waarde,
// Backspace in een leeg veld haalt de laatste term weg.
const veld = (label: string) => screen.getByLabelText(label) as HTMLInputElement;
function kies(label: string, zoek: string) {
  fireEvent.change(veld(label), { target: { value: `/${zoek}` } });
  fireEvent.keyDown(veld(label), { key: "Enter" });
}
function typWaarde(label: string, waarde: string) {
  fireEvent.change(veld(label), { target: { value: waarde } });
  fireEvent.keyDown(veld(label), { key: "Enter" });
}
const haalLaatsteWeg = (label: string) => fireEvent.keyDown(veld(label), { key: "Backspace" });
/** Wat het menu op de volgende plek biedt, als tekst. */
function opties(label: string): string[] {
  fireEvent.change(veld(label), { target: { value: "/" } });
  const uit = [...document.querySelectorAll("[data-termmenu] [role=option] span:first-child")].map((x) => x.textContent ?? "");
  fireEvent.change(veld(label), { target: { value: "" } });
  return uit;
}

const blokken = () => [...document.querySelectorAll("[data-blok]")].map((x) => x.getAttribute("data-blok"));

describe("de blokken", () => {
  it("staan in de volgorde van een begrip, met de regeltekst van de api", async () => {
    render(h(RegelInhoud, { stand: stand(), weergave: "pagina" }));
    expect(blokken()).toEqual(["regel", "kenmerken", "interpretatiebronnen", "voorbeelden", "passages", "beoordeling", "relaties", "historie"]);
    expect(document.querySelector("[data-regeltekst]")!.textContent).toBe("Het termijnbedrag moet berekend worden als bedrag.");
    expect(screen.getByText("Het bedrag per termijn.")).toBeTruthy();
    await waitFor(() => expect(document.querySelector("[data-open-punten]")).toBeTruthy());
    expect(screen.getByText("Rekenregel")).toBeTruthy();
    expect(within(document.querySelector('[data-blok="relaties"]') as HTMLElement).getByText("bepalen bedrag")).toBeTruthy();
  });

  it("het blok Regel staat op rijen met het label links, zoals de begrippagina: de regeltekst is de eerste rij", () => {
    render(h(RegelInhoud, { stand: stand(), weergave: "pagina" }));
    const blok = document.querySelector('[data-blok="regel"]') as HTMLElement;
    const lees = blok.querySelector("[data-regel-lees]") as HTMLElement;
    expect(lees.tagName).toBe("DL");
    // Niets in de leesweergave staat buiten de rijen: elk kind van de lijst is een rij met een label en een waarde.
    const rijen = [...lees.children];
    expect(rijen.map((r) => r.getAttribute("data-regel-veld"))).toEqual(["regeltekst", "uitleg", "toelichting"]);
    expect(rijen.map((r) => r.querySelector("dt")?.textContent)).toEqual(["Regeltekst", "Uitleg", "Toelichting"]);
    expect(rijen[0].querySelector("dd [data-regeltekst]")).toBeTruthy();
    expect(lees.parentElement?.querySelector(":scope > [data-regeltekst]")).toBeNull();
  });

  it("een opname is alleen te lezen", () => {
    render(h(RegelInhoud, { stand: stand({ alleenLezen: true }), weergave: "paneel" }));
    expect(document.querySelector("[data-alleen-lezen]")).toBeTruthy();
    expect(screen.queryByLabelText("Regel bewerken")).toBeNull();
    expect(blokken()).not.toContain("beoordeling");
  });

  it("zonder regel een laadstand", () => {
    render(h(RegelInhoud, { stand: stand({ regel: null, fout: "Weg." }), weergave: "pagina" }));
    expect(screen.getByText(/kon niet worden geladen/)).toBeTruthy();
  });

  it("de stand in de kop", () => {
    render(h(Fragment, null, h(RegelStatus, { regel: regel() })));
    expect(screen.getByText("Rekenregel · revisie 3")).toBeTruthy();
  });
});

describe("ter plekke bewerken", () => {
  it("de regel: naam, een voorwaarde en een groep, en alleen de gewijzigde delen", async () => {
    const s = stand();
    const onOnbewaard = vi.fn();
    render(h(RegelInhoud, { stand: s, weergave: "pagina", onOnbewaard }));
    fireEvent.click(screen.getByLabelText("Regel bewerken"));
    fireEvent.change(screen.getByDisplayValue("bepalen termijnbedrag"), { target: { value: "bepalen termijnbedragen" } });
    await waitFor(() => expect(onOnbewaard).toHaveBeenLastCalledWith(true));
    fireEvent.click(screen.getByText("Voorwaarde toevoegen"));
    kies("Voorwaarde 1", "aantal");
    fireEvent.click(screen.getByLabelText("niet"));
    fireEvent.click(screen.getByText("Groep toevoegen"));
    typWaarde("Voorwaarde 2.1", "12");
    fireEvent.change(screen.getByLabelText("Verband van de voorwaarden"), { target: { value: "een_van" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.wijzig).toHaveBeenCalled());
    const [inhoud, naam] = s.wijzig.mock.calls[0] as unknown as [Regel["inhoud"], string];
    expect(naam).toBe("bepalen termijnbedragen");
    expect(inhoud.gevallen[0].voorwaarden).toEqual({ verband: "een_van", delen: [
      { termen: [b("aantal")], niet: true },
      { verband: "een_van", voorwaarden: [{ termen: [{ soort: "waarde", waarde: "12" }], niet: false }] },
    ] });
    expect(Object.keys(inhoud).sort()).toEqual(["gevallen", "toelichting", "uitleg"]);
  });

  it("een geval toevoegen en weer weghalen; een lege voorwaarde valt weg bij opslaan", async () => {
    const s = stand();
    render(h(RegelInhoud, { stand: s, weergave: "pagina" }));
    fireEvent.click(screen.getByLabelText("Regel bewerken"));
    fireEvent.click(screen.getByText("Geval toevoegen"));
    expect(document.querySelectorAll("[data-geval-bewerken]")).toHaveLength(2);
    kies("Uitkomst (geval 2)", "bedrag");
    haalLaatsteWeg("Uitkomst (geval 2)");
    fireEvent.click(screen.getByText("Voorwaarde toevoegen", { selector: "[data-geval-bewerken='0'] *" }));
    fireEvent.click(screen.getByLabelText("Geval 2 verwijderen"));
    fireEvent.click(screen.getByText("Verwijderen?"));
    await waitFor(() => expect(document.querySelectorAll("[data-geval-bewerken]")).toHaveLength(1));
    fireEvent.change(screen.getByLabelText(/^Label/), { target: { value: "lid 1" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.wijzig).toHaveBeenCalled());
    const [inhoud, naam] = s.wijzig.mock.calls[0] as unknown as [Regel["inhoud"], string | undefined];
    expect(naam).toBeUndefined();
    expect(inhoud.gevallen).toEqual([{ label: "lid 1", uitkomst: [b("bedrag")], voorwaarden: null }]);
  });

  it("een hernoemd label gaat mee naar de voorbeelden die het noemen (review F1)", async () => {
    const r = regel();
    const s = stand({ regel: { ...r, inhoud: { ...r.inhoud,
      gevallen: [{ label: "lid 1", uitkomst: [b("bedrag")], voorwaarden: null }, { label: "lid 2", uitkomst: [b("bedrag")], voorwaarden: null }],
      voorbeelden: [{ waarden: [], uitvoer: "1", oordeel: "ja", toelichting: "", geval: "lid 1" }] } } as Regel });
    render(h(RegelInhoud, { stand: s, weergave: "pagina" }));
    fireEvent.click(screen.getByLabelText("Regel bewerken"));
    fireEvent.change(screen.getByDisplayValue("lid 1"), { target: { value: "eerste lid" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.wijzig).toHaveBeenCalled());
    const [inhoud] = s.wijzig.mock.calls[0] as unknown as [Regel["inhoud"]];
    expect(inhoud.voorbeelden.map((v) => v.geval)).toEqual(["eerste lid"]);
  });

  it("Escape annuleert", async () => {
    render(h(RegelInhoud, { stand: stand(), weergave: "pagina" }));
    fireEvent.click(screen.getByLabelText("Regel bewerken"));
    fireEvent.keyDown(screen.getByRole("group", { name: "Regel bewerken" }), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("group", { name: "Regel bewerken" })).toBeNull());
  });

  it("de kenmerken: soort, onderwerp, tijd, lidwoord, eigenaar en geldigheid", async () => {
    const s = stand();
    render(h(RegelInhoud, { stand: s, weergave: "paneel" }));
    fireEvent.click(screen.getByLabelText("Kenmerken bewerken"));
    fireEvent.change(screen.getByDisplayValue("Rekenregel"), { target: { value: "beslisregel" } });
    fireEvent.change(screen.getByDisplayValue("Geen onderwerp"), { target: { value: "aantal" } });
    fireEvent.change(screen.getByDisplayValue("het"), { target: { value: "de" } });
    fireEvent.change(screen.getByLabelText(/Eigenaar/), { target: { value: " team " } });
    fireEvent.change(screen.getByLabelText(/Geldig vanaf/), { target: { value: "2027-01-01" } });
    fireEvent.change(screen.getByLabelText(/Geldig tot en met/), { target: { value: "2026-01-01" } });
    expect(screen.getByText("Geldig tot ligt vóór geldig vanaf.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Geldig tot en met/), { target: { value: "" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.wijzig).toHaveBeenCalledWith({
      soort: "beslisregel", uitvoer_begrip_id: "tb", onderwerp_begrip_id: "aantal", tijd_begrip_id: "", lidwoord: "de",
      eigenaar: "team", geldig_vanaf: "2027-01-01", geldig_tot: "",
    }));
  });

  it("de kenmerken om te lezen", () => {
    const r = regel();
    render(h(RegelInhoud, { stand: stand({ regel: { ...r, inhoud: { ...r.inhoud, onderwerp_begrip_id: "bedrag", tijd_begrip_id: "tb",
      eigenaar: "team", geldig_vanaf: "2027-01-01" } } as Regel }), weergave: "pagina" }));
    const k = document.querySelector("[data-regel-kenmerken]") as HTMLElement;
    expect(within(k).getByText("Onderwerp")).toBeTruthy();
    expect(within(k).getByText("vanaf 01-01-2027")).toBeTruthy();
    expect(within(k).getByText("team")).toBeTruthy();
  });

  it("de interpretatiebronnen via het gedeelde blok", async () => {
    const s = stand();
    render(h(RegelInhoud, { stand: s, weergave: "pagina" }));
    fireEvent.click(screen.getByLabelText("Interpretatiebronnen bewerken"));
    fireEvent.click(screen.getByText("Interpretatiebron toevoegen"));
    fireEvent.change(screen.getByLabelText(/Vindplaats/), { target: { value: "ECLI:NL:HR:2020:1" } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.wijzig).toHaveBeenCalledWith({ interpretatiebronnen: [{ soort: "jurisprudentie", vindplaats: "ECLI:NL:HR:2020:1" }] }));
  });

  it("een vervangen regel is niet te bewerken", () => {
    render(h(RegelInhoud, { stand: stand({ regel: regel({ status: "vervangen", vervangen_door: "r5" }) }), weergave: "pagina" }));
    expect(screen.queryByLabelText("Regel bewerken")).toBeNull();
    expect(screen.getByText("andere")).toBeTruthy();
  });

  it("de gevallen om te lezen, met groepen en niet", () => {
    const r = regel();
    const gevallen = [
      { label: "lid 1", uitkomst: [b("bedrag")], voorwaarden: null },
      { label: "", uitkomst: [{ soort: "waarde", waarde: "0" }], voorwaarden: { verband: "alle", delen: [
        { termen: [b("aantal"), { soort: "woord", woord: "kleiner_dan" }, { soort: "waarde", waarde: "2" }], niet: true },
        { verband: "een_van", voorwaarden: [{ termen: [b("tb")] }, { termen: [b("onbekend")], niet: true }] }] } },
    ];
    render(h(RegelInhoud, { stand: stand({ regel: { ...r, inhoud: { ...r.inhoud, gevallen } } as Regel }), weergave: "pagina" }));
    const twee = document.querySelector('[data-geval-lezen="2"]') as HTMLElement;
    expect(twee.textContent).toBe("Geval 2: 0indien aan alle volgende voorwaarden is voldaan: niet aantal termijnen kleiner dan 2; "
      + "(aan één van de volgende voorwaarden: termijnbedrag (concept), niet onbekend begrip)");
    expect(document.querySelector('[data-geval-lezen="1"]')!.textContent).toBe("lid 1: bedrag");
    // Een begrip in de gevallen is een BegripVerwijzing (aanklikbare regelzin): een conceptbegrip met een stippellijn.
    const tb = twee.querySelector('[data-begrip-verwijzing="tb"]') as HTMLElement;
    expect(tb.getAttribute("href")).toBe("/werkgebieden/w/begrippen/tb");
    expect(tb.getAttribute("data-begrip-vast")).toBe("nee");
  });
});

describe("het waardebereik (bijlage A, 18 dec 2026)", () => {
  const begrippen = [
    { id: "tb", status: "concept", inhoud: { naam: "termijnbedrag", waardebereik: { soort: "bedrag", eenheid: "euro" } } },
    { id: "recht", status: "concept", inhoud: { naam: "recht op uitstel", waardebereik: { soort: "waar_onwaar" } } },
    { id: "persoon", status: "concept", klasse: { klasse: "Rechtssubject" }, inhoud: { naam: "belastingschuldige" } },
    { id: "rente", status: "concept", inhoud: { naam: "rentebedrag", waardebereik: { soort: "bedrag", eenheid: "euro" } } },
  ];

  it("de soort volgt de uitvoer; een andere soort zegt het en neemt over", async () => {
    const s = stand({ begrippen } as unknown as Partial<RegelStand>);
    render(h(RegelInhoud, { stand: s, weergave: "pagina" }));
    fireEvent.click(screen.getByLabelText("Kenmerken bewerken"));
    fireEvent.change(screen.getByDisplayValue("termijnbedrag"), { target: { value: "recht" } });
    expect((screen.getByDisplayValue("Beslisregel") as HTMLSelectElement).value).toBe("beslisregel");
    fireEvent.change(screen.getByDisplayValue("recht op uitstel"), { target: { value: "persoon" } });
    expect(screen.getByDisplayValue("Specialisatie")).toBeTruthy();
    fireEvent.change(screen.getByDisplayValue("Specialisatie"), { target: { value: "rekenregel" } });
    expect(document.querySelector('[data-soort-voorstel="specialisatie"]')).toBeTruthy();
    fireEvent.click(screen.getByText("Neem over"));
    expect(document.querySelector("[data-soort-voorstel]")).toBeNull();
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.wijzig).toHaveBeenCalledWith(expect.objectContaining({ soort: "specialisatie", uitvoer_begrip_id: "persoon" })));
  });

  it("de terminvoer biedt per plek wat past", () => {
    render(h(RegelInhoud, { stand: stand({ begrippen } as unknown as Partial<RegelStand>), weergave: "pagina" }));
    fireEvent.click(screen.getByLabelText("Regel bewerken"));
    // Na een begrip zonder bereik: alle woorden. Leeg, bij een uitvoer in euro: de begrippen met een getal, niet het
    // begrip waar/onwaar.
    expect(opties("Uitkomst")).toHaveLength(13);
    haalLaatsteWeg("Uitkomst");
    // `bedrag` noemt de regel zelf; zonder waardebereik valt het niet weg. De uitvoer (termijnbedrag) staat er nooit bij:
    // de api weigert haar als invoer van haar eigen regel (review F6).
    expect(opties("Uitkomst")).toEqual(["belastingschuldige", "rentebedrag", "bedrag"]);
    fireEvent.click(screen.getByText("Voorwaarde toevoegen"));
    kies("Voorwaarde 1", "recht op");
    expect(opties("Voorwaarde 1")).toEqual([]);
    haalLaatsteWeg("Voorwaarde 1");
    expect(opties("Voorwaarde 1")).not.toContain("termijnbedrag");
    kies("Voorwaarde 1", "rentebedrag");
    expect(opties("Voorwaarde 1")).toContain("kleiner dan");
    expect(opties("Voorwaarde 1")).not.toContain("eerder dan");
  });

  it("Relaties tonen het waardebereik, en zeggen het als het ontbreekt", () => {
    const r = regel();
    render(h(RegelInhoud, { stand: stand({ regel: { ...r, relaties: { ...r.relaties,
      uitvoer: { id: "tb", naam: "termijnbedrag", status: "concept", klasse: "Variabele en variabelewaarde", waardebereik: { soort: "bedrag", eenheid: "euro" } },
      invoer: [{ id: "bedrag", naam: "bedrag", status: "geaccordeerd", klasse: "Variabele en variabelewaarde" }] } } as Regel }), weergave: "pagina" }));
    const blok = document.querySelector('[data-blok="relaties"]') as HTMLElement;
    expect(within(blok).getByText("(bedrag in euro)")).toBeTruthy();
    expect(within(blok).getByText("(nog geen waardebereik)")).toBeTruthy();
  });

  it("de nieuwe poortredenen staan in de beoordeling zoals de andere", () => {
    const redenen = [
      { code: "waardebereik_ontbreekt", melding: "bedrag heeft nog geen waardebereik." },
      { code: "soort_regel_past_niet", melding: "Een rekenregel past niet bij een uitvoer waar of onwaar." },
    ];
    render(h(BeoordelingBlok, { stand: stand(), regel: regel({ poort: { mag: false, redenen } }), weergave: "pagina", onbewaard: false }));
    for (const r of redenen) expect(screen.getByText(r.melding)).toBeTruthy();
  });
});

describe("voorbeelden en passages", () => {
  it("een open voorbeeld beoordelen in de voorbeeldtabel (#2361): het oordeel gaat langs de revisie van de regel", async () => {
    const s = stand();
    render(h(RegelInhoud, { stand: s, weergave: "pagina" }));
    // Een BeslisKnop: de eerste klik vraagt (*Juist?*), de tweede beslist; houd dus het element vast.
    const tweeKeer = (label: string) => { const k = screen.getByLabelText(label); fireEvent.click(k); fireEvent.click(k); };
    tweeKeer("Voorbeeld 1 is juridisch juist");
    await waitFor(() => expect(api.beoordeelVoorbeeld).toHaveBeenCalledWith("w", "r4", 1, 3, "ja", undefined));
    tweeKeer("Voorbeeld 1 is juridisch niet juist");
    await waitFor(() => expect(api.beoordeelVoorbeeld).toHaveBeenLastCalledWith("w", "r4", 1, 3, "nee", undefined));
  });

  it("passages: alle open akkoord, één akkoord, afwijzen en ontkoppelen", async () => {
    const s = stand();
    render(h(RegelInhoud, { stand: s, weergave: "pagina" }));
    expect(screen.getByText("· de markering veranderde")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Akkoord met “in gelijke termijnen”"));
    fireEvent.click(screen.getByText("Akkoord?"));
    await waitFor(() => expect(api.beoordeelRegelPassages).toHaveBeenCalledWith("w", "r4", 3, ["k1"], "akkoord"));
    fireEvent.click(screen.getByLabelText("Acties: “het bedrag”"));
    fireEvent.click(screen.getByLabelText("Wijs “het bedrag” af"));
    await waitFor(() => expect(api.beoordeelRegelPassages).toHaveBeenLastCalledWith("w", "r4", 3, ["k2"], "afgewezen"));
    fireEvent.click(screen.getByLabelText("Acties: “het bedrag”"));
    fireEvent.click(screen.getByLabelText("Ontkoppel “het bedrag” van deze regel"));
    fireEvent.click(screen.getByText("Ontkoppelen?"));
    await waitFor(() => expect(api.ontkoppelRegelPassage).toHaveBeenCalledWith("w", "r4", "k2", 3));
  });

  it("alle open, actuele passages in één keer akkoord", async () => {
    const r = regel();
    render(h(RegelInhoud, { stand: stand({ regel: { ...r, passages: r.passages.map((p) => ({ ...p, actueel: true })) } as Regel }), weergave: "pagina" }));
    fireEvent.click(screen.getByText("Alle open akkoord (2)"));
    fireEvent.click(screen.getByText("2 akkoord?"));
    await waitFor(() => expect(api.beoordeelRegelPassages).toHaveBeenCalledWith("w", "r4", 3, ["k1", "k2"], "akkoord"));
  });

  it("een beoordeelde passage terugzetten; bij één passage geen ontkoppelen", async () => {
    const r = regel();
    const s = stand({ regel: { ...r, passages: [{ ...r.passages[0], beoordeling: "akkoord" }] } as Regel });
    render(h(RegelInhoud, { stand: s, weergave: "pagina" }));
    expect(screen.getByText("Akkoord")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Acties: “in gelijke termijnen”"));
    expect(screen.queryByLabelText(/Ontkoppel/)).toBeNull();
    expect(screen.getByLabelText("Bekijk “in gelijke termijnen” in de annotatie")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Beoordeling van “in gelijke termijnen” terugzetten"));
    await waitFor(() => expect(api.beoordeelRegelPassages).toHaveBeenCalledWith("w", "r4", 3, ["k1"], "open"));
  });

  it("zonder passages en voorbeelden een lege toestand", () => {
    const r = regel();
    render(h(RegelInhoud, { stand: stand({ regel: { ...r, passages: [], relaties: { ...r.relaties, uitvoer: null, invoer: [], afgeleid_door: [] },
      inhoud: { ...r.inhoud, voorbeelden: [] } } as Regel }), weergave: "pagina" }));
    expect(screen.getByText(/Nog geen passages/)).toBeTruthy();
    expect(screen.getByText("Nog geen voorbeelden.")).toBeTruthy();
    expect(screen.getByText(/Nog geen relaties/)).toBeTruthy();
  });

  it("de historie laadt bij openklappen", async () => {
    render(h(RegelInhoud, { stand: stand(), weergave: "pagina" }));
    const details = document.querySelector('[data-blok="historie"]') as HTMLDetailsElement;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    await waitFor(() => expect(screen.getByText("Aangemaakt")).toBeTruthy());
  });
});

describe("beoordeling", () => {
  const beoordeling = (s: RegelStand, onbewaard = false) =>
    render(h(BeoordelingBlok, { stand: s, regel: s.regel!, weergave: "pagina", onbewaard }));

  it("accorderen kan zonder reden; de signalen staan eronder", async () => {
    beoordeling(stand());
    expect(screen.getByText("Een signaal.")).toBeTruthy();
    fireEvent.click(screen.getByText("Accorderen"));
    await waitFor(() => expect(api.accordeerRegel).toHaveBeenCalledWith("w", "r4", 3, ""));
  });

  it("de poort met zijn redenen houdt accorderen tegen, en wat onbewaard is ook", () => {
    const s = stand({ regel: regel({ poort: { mag: false, redenen: [{ code: "passage", melding: "Minstens één passage." }] } }) });
    beoordeling(s);
    expect(screen.getByText("Minstens één passage.")).toBeTruthy();
    expect((screen.getByText("Accorderen") as HTMLButtonElement).disabled).toBe(true);
    cleanup();
    beoordeling(stand(), true);
    expect(screen.getByText(/Sla eerst je wijzigingen op/)).toBeTruthy();
  });

  it("afwijzen kan zonder reden; met een opvolger heet de knop Vervangen", async () => {
    beoordeling(stand());
    fireEvent.click(screen.getByText("Afwijzen…"));
    fireEvent.click(screen.getByText("Annuleren"));
    fireEvent.click(screen.getByText("Afwijzen…"));
    fireEvent.click(screen.getByText("Afwijzen"));
    await waitFor(() => expect(api.wijsRegelAf).toHaveBeenCalledWith("w", "r4", 3, "", ""));
  });

  it("een afgewezen regel vervangen vraagt een opvolger", async () => {
    beoordeling(stand({ regel: regel({ status: "afgewezen" }) }));
    expect((screen.getByText("Afwijzen") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Vervangen door"), { target: { value: "r5" } });
    fireEvent.click(screen.getByText("Vervangen"));
    await waitFor(() => expect(api.wijsRegelAf).toHaveBeenCalledWith("w", "r4", 3, "", "r5"));
  });

  it("een geaccordeerde regel heropenen", async () => {
    beoordeling(stand({ regel: regel({ status: "geaccordeerd", geaccordeerd_door: "jurist", opvolger_van: "r5" }) }));
    expect(screen.getByText(/Geaccordeerd door jurist/)).toBeTruthy();
    expect(screen.getByText("andere")).toBeTruthy();
    fireEvent.click(screen.getByText("Heropenen"));
    await waitFor(() => expect(api.heropenRegel).toHaveBeenCalledWith("w", "r4", 3));
  });
});

describe("het menu ⋯", () => {
  function Menu({ s, onVerwijder, onNaarRegel }: { s: RegelStand; onVerwijder: () => Promise<void>; onNaarRegel: (id: string) => void }) {
    const menu = useRegelMenu({ stand: s, onVerwijder, onNaarRegel });
    return menu ? h("div", null, menu(() => undefined)) : h("p", null, "geen menu");
  }

  it("Nieuwe versie vraagt de api om een opvolger en opent die", async () => {
    api.nieuweRegelVersie.mockResolvedValue({ id: "r9", revisie: 1 });
    const s = stand();
    const onNaarRegel = vi.fn();
    render(h(Menu, { s, onVerwijder: vi.fn(), onNaarRegel }));
    await act(async () => { fireEvent.click(screen.getByText("Nieuwe versie")); });
    await waitFor(() => expect(onNaarRegel).toHaveBeenCalledWith("r9"));
    expect(api.nieuweRegelVersie).toHaveBeenCalledWith("w", "r4", 3);
  });

  it("Verwijderen vraagt een tweede klik", async () => {
    const onVerwijder = vi.fn(async () => undefined);
    render(h(Menu, { s: stand(), onVerwijder, onNaarRegel: vi.fn() }));
    fireEvent.click(screen.getByText("Verwijderen"));
    fireEvent.click(screen.getByText("Verwijderen?"));
    await waitFor(() => expect(onVerwijder).toHaveBeenCalled());
  });

  it("een vervangen regel en een opname hebben geen menu", () => {
    render(h(Menu, { s: stand({ regel: regel({ status: "vervangen" }) }), onVerwijder: vi.fn(), onNaarRegel: vi.fn() }));
    expect(screen.getByText("geen menu")).toBeTruthy();
  });
});
