// @vitest-environment happy-dom
//
// De review als rijen (vraag gebruiker 17 dec 2026): dicht het citaat, de herkomst en de labels; open de klasse, de details
// en de beslissing als twee helften (*Akkoord* · *Verwerpen*), zoals *Openen* · *Verwijderen* op een overzichtskaart.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h, useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/verklaringen", () => ({ haalVerklaringen: () => Promise.resolve(undefined) }));

import type { AnnotatieElement, BeslissingInvoer } from "@/lib/types";

import { ReviewQueue, type OpenRij } from "./ReviewQueue";

const el = (over: Partial<AnnotatieElement> = {}): AnnotatieElement => ({
  id: "e1", klasse: "Rechtssubject", tekst: "de ontvanger", lid: "2", toelichting: "", herkomst: "agent",
  gewijzigd_door: "", lifecycle: "voorgesteld", alternatieven: [], beslissingen: [], ...over,
}) as AnnotatieElement;

interface Spionnen {
  onAkkoord: (id: string) => Promise<void>;
  onBeslissing: (id: string, req: BeslissingInvoer) => Promise<void>;
  onVerwijder: (id: string) => Promise<void>;
}

/** De lijst met zijn eigen selectie en open rij, zoals `ArtefactInhoud` hem gebruikt. */
function Lijst({ elementen, s, zwevend, docVergrendeld }: {
  elementen: AnnotatieElement[]; s: Spionnen; zwevend?: Set<string>; docVergrendeld?: boolean;
}) {
  const [actief, setActief] = useState<string>();
  const [open, setOpen] = useState<OpenRij>("geen");
  return h(ReviewQueue, {
    elementen, getoond: elementen, filter: "alles", onFilter: () => {}, actiefId: actief, zwevendeIds: zwevend,
    open, onOpen: setOpen, onKies: (id?: string) => { setActief((a) => (a === id ? undefined : id)); setOpen("geen"); },
    onAkkoord: s.onAkkoord, onBeslissing: s.onBeslissing, onVerwijder: s.onVerwijder, docVergrendeld, toonLid: true,
  });
}

let s: Spionnen;
beforeEach(() => {
  s = { onAkkoord: vi.fn().mockResolvedValue(undefined), onBeslissing: vi.fn().mockResolvedValue(undefined),
    onVerwijder: vi.fn().mockResolvedValue(undefined) };
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => cleanup());

const rij = (naam: RegExp) => screen.getByRole("button", { name: naam });

describe("dicht", () => {
  it("toont het citaat, de herkomst met lid en de labels, zonder beslissing", () => {
    render(h(Lijst, { s, elementen: [el({ aandacht: "geel" }), el({ id: "e2", klasse: "", tekst: "x" })], zwevend: new Set(["e2"]) }));
    expect(screen.getByText("“de ontvanger”")).toBeTruthy();
    expect(screen.getAllByText("voorstel van Lex · lid 2")).toHaveLength(2);
    expect(screen.getByText("Rechtssubject")).toBeTruthy();
    expect(screen.getByText("Geen klasse")).toBeTruthy();
    expect(screen.getByText("niet in de tekst")).toBeTruthy();
    expect(screen.queryByText("Akkoord")).toBeNull();
  });

  it("kort een lang citaat af en toont het open voluit", () => {
    const lang = "a ".repeat(80) + "einde";
    render(h(Lijst, { s, elementen: [el({ tekst: lang })] }));
    expect(screen.queryByText(lang)).toBeNull();
    fireEvent.click(rij(/Rechtssubject/));
    expect(document.body.textContent).toContain("a einde");
    expect(screen.getByText(/einde/)).toBeTruthy();
  });

  it("toont gedegradeerd en een oordeel als label; twijfel staat pas open", () => {
    render(h(Lijst, { s, elementen: [el({ alternatieven: [{ klasse: "Rechtsobject" }] as AnnotatieElement["alternatieven"],
      trace: { kandidaat: { gedegradeerd: true } } as AnnotatieElement["trace"], lifecycle: "rejected" })] }));
    expect(screen.getByText("afgewezen")).toBeTruthy();
    expect(screen.queryByLabelText("twijfel")).toBeNull();
    expect(screen.getByText("gedegradeerd")).toBeTruthy();
  });
});

describe("open", () => {
  it("Akkoord beslist met een tweede klik", async () => {
    render(h(Lijst, { s, elementen: [el()] }));
    fireEvent.click(rij(/Rechtssubject/));
    fireEvent.click(screen.getByRole("button", { name: "Akkoord" }));
    fireEvent.click(screen.getByRole("button", { name: "Akkoord?" }));
    await waitFor(() => expect(s.onAkkoord).toHaveBeenCalled());
  });

  it("zonder klasse kan akkoord niet; de klasseknop opent het palet en wijzigt meteen", async () => {
    render(h(Lijst, { s, elementen: [el({ klasse: "" })] }));
    fireEvent.click(rij(/nog geen klasse/));
    expect((screen.getByRole("button", { name: "Akkoord" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByTitle("Nog geen klasse gekozen – kies er een"));
    fireEvent.click(screen.getByRole("button", { name: "Rechtsobject" }));
    await waitFor(() => expect(s.onBeslissing).toHaveBeenCalledWith("e1", { type: "edit", wijziging: { klasse: "Rechtsobject" } }));
  });

  it("het palet kent het subtype van de klasse", async () => {
    render(h(Lijst, { s, elementen: [el({ klasse: "Tijdsaanduiding", jas_subtype: "verbijzondert parameter" })] }));
    fireEvent.click(rij(/Tijdsaanduiding/));
    expect(screen.getAllByText(/Subtype:/).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByTitle("Andere klasse kiezen"));
    fireEvent.click(screen.getByRole("button", { name: "verbijzondert variabele" }));
    await waitFor(() => expect(s.onBeslissing).toHaveBeenCalledWith("e1",
      { type: "edit", wijziging: { jas_subtype: "verbijzondert variabele" } } satisfies BeslissingInvoer));
  });

  it("een afleidingsregel zegt wat zij afleidt, en een geneste met dezelfde uitvoer krijgt een melding", async () => {
    const anker = (start: number, eind: number) => ({ lid: "2", start, eind, voor: "", na: "", bron_hash: "h" });
    const lang = el({ id: "lang", klasse: "Afleidingsregel", tekst: "zoveel gelijke termijnen als er maanden zijn",
      afleidt: "aantal termijnen", anker: anker(0, 44) });
    const kort = el({ id: "kort", klasse: "Afleidingsregel", tekst: "gelijke termijnen", afleidt: "Aantal termijnen",
      anker: anker(7, 24) });
    render(h(Lijst, { s, elementen: [lang, kort] }));
    fireEvent.click(rij(/“gelijke termijnen”/));
    expect(screen.getByText(/Ligt binnen “zoveel gelijke termijnen als er maanden zijn”/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Aantal termijnen" }));
    fireEvent.change(screen.getByPlaceholderText(/Wat leidt deze regel af/), { target: { value: "termijnbedrag" } });
    fireEvent.click(screen.getByRole("button", { name: "Opslaan" }));
    await waitFor(() => expect(s.onBeslissing).toHaveBeenCalledWith("kort",
      { type: "edit", wijziging: { afleidt: "termijnbedrag" } } satisfies BeslissingInvoer));
  });

  it("zonder uitvoer of op slot: 'Nog niet benoemd' of de uitvoer als tekst", () => {
    render(h(Lijst, { s, docVergrendeld: true, elementen: [el({ klasse: "Afleidingsregel", tekst: "zoveel" })] }));
    fireEvent.click(rij(/“zoveel”/));
    expect(screen.getByText("Nog niet benoemd.")).toBeTruthy();
    expect(screen.queryByPlaceholderText(/Wat leidt deze regel af/)).toBeNull();
  });

  it("Verwerpen vraagt een reden", async () => {
    render(h(Lijst, { s, elementen: [el()] }));
    fireEvent.click(rij(/Rechtssubject/));
    fireEvent.click(screen.getByRole("button", { name: "Voorstel verwerpen" }));
    fireEvent.click(screen.getByRole("button", { name: "verkeerde klasse" }));
    await waitFor(() => expect(s.onBeslissing).toHaveBeenCalledWith("e1", { type: "reject", review_reason: "verkeerde_klasse" }));
  });

  it("een eigen markering wis je met een tweede klik", async () => {
    render(h(Lijst, { s, elementen: [el({ herkomst: "mens" })] }));
    fireEvent.click(rij(/Rechtssubject/));
    expect(screen.getByText("door jou gemarkeerd · lid 2")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Markering wissen" }));
    fireEvent.click(screen.getByRole("button", { name: "Wissen?" }));
    await waitFor(() => expect(s.onVerwijder).toHaveBeenCalledWith("e1"));
  });

  it("een beoordeelde rij heropen je; een afgeronde annotatie heeft geen bediening", async () => {
    const { unmount } = render(h(Lijst, { s, elementen: [el({ lifecycle: "human_approved" })] }));
    fireEvent.click(rij(/Rechtssubject/));
    expect(screen.getAllByText("akkoord").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Heropenen" }));
    await waitFor(() => expect(s.onBeslissing).toHaveBeenCalledWith("e1", { type: "heropen" }));
    unmount();
    render(h(Lijst, { s, elementen: [el()], docVergrendeld: true }));
    fireEvent.click(rij(/Rechtssubject/));
    expect(screen.queryByRole("button", { name: "Akkoord" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Heropenen" })).toBeNull();
  });

  it("een zwevende markering zegt het, en de alternatieven en grenzen wisselen meteen", async () => {
    render(h(Lijst, { s, zwevend: new Set(["e1"]), elementen: [el({
      alternatieven: [{ klasse: "Rechtsobject", motivatie: "" }] as AnnotatieElement["alternatieven"],
      grensopties: [{ index: 1, soort: "langer", tekst: "de ontvanger van de belasting" }] })] }));
    fireEvent.click(rij(/Rechtssubject/));
    expect(screen.getByText(/Niet terug te vinden in de tekst/)).toBeTruthy();
    fireEvent.click(screen.getByText("“de ontvanger van de belasting”"));
    await waitFor(() => expect(s.onBeslissing).toHaveBeenCalledWith("e1", { type: "grens", wijziging: { optie: 1 } }));
  });
});
