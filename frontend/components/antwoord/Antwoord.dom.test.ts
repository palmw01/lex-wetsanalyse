// @vitest-environment happy-dom
//
// De rang bij een blok (ADR-020 F5, R7): de rangnaam als label en de zin bij een stuk naast de wet uit de rang. Een
// bepaling die geen norm is (een beleidsregel in het wettekstblok, R2) krijgt een label; een wetsartikel niet. Een ouder
// bericht zonder rang houdt de vaste zin.
import { cleanup, render, screen } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it } from "vitest";

import type { Antwoord as AntwoordData } from "@/lib/antwoord";
import { Antwoord } from "./Antwoord";

afterEach(cleanup);

const vp = (iri: string, label: string) => ({ iri, label, jci: "", regeling: "" });

function extern(rang?: 3 | null) {
  return {
    soort: "extern", door: "bron", brontype: "uitspraak", id: "ECLI:NL:HR:2020:1234", label: "HR 1 mei 2020",
    link: "", kop: "Uit de rechtspraak", passages: [{ nr: 1, tekst: "De Hoge Raad oordeelt." }],
    ...(rang ? { rang } : {}),
  };
}

function antwoord(blokken: unknown[]): AntwoordData {
  return { sjabloon: "duiding", blokken, doelen: [] } as unknown as AntwoordData;
}

describe("de rang bij een blok", () => {
  it("toont de rangnaam en leidt de zin af van de rang", () => {
    const { container } = render(h(Antwoord, { antwoord: antwoord([extern(3)]) }));
    expect(container.querySelector("[data-rang='3']")?.textContent).toBe("Uitleg");
    expect(screen.getByText(/het draagt hoe de norm wordt uitgelegd of tot stand kwam, niet wat de wet zegt/)).toBeTruthy();
  });

  it("houdt bij een ouder bericht de vaste zin, zonder label", () => {
    const { container } = render(h(Antwoord, { antwoord: antwoord([extern(null)]) }));
    expect(container.querySelector("[data-rang]")).toBeNull();
    expect(screen.getByText(/het onderbouwt een uitleg, niet wat de wet zegt/)).toBeTruthy();
  });

  it("zet gepubliceerd beleid in het wettekstblok zichtbaar als beleid, een wetsartikel niet", () => {
    const leidraad = vp("urn:bwb:BWBR0024096:id:divisie25.1", "Leidraad 25.1");
    const iw = vp("urn:bwb:BWBR0004770:artikel:9", "Artikel 9");
    const { container } = render(h(Antwoord, { antwoord: antwoord([
      { soort: "wettekst", door: "bron", items: [{ tekst: "De ontvanger kan uitstel verlenen.", vindplaats: leidraad, rang: 2 }] },
      { soort: "wettekst", door: "bron", items: [{ tekst: "Een belastingaanslag is invorderbaar.", vindplaats: iw, rang: 1 }] },
    ]) }));
    const labels = [...container.querySelectorAll("[data-rang]")].map((e) => e.textContent);
    expect(labels).toEqual(["Gepubliceerd beleid"]);
  });

  it("geeft een label per artikel met leden als een lid geen norm is", () => {
    const lid = (n: number, rang: 1 | 2) => ({ tekst: `Lid ${n}.`, vindplaats: vp(`urn:bwb:BWBR0024096:artikel:9:lid:${n}`, `Artikel 9, lid ${n}`), rang });
    const { container } = render(h(Antwoord, { antwoord: antwoord([
      { soort: "wettekst", door: "bron", items: [lid(1, 2), lid(2, 2)] },
    ]) }));
    expect([...container.querySelectorAll("[data-rang]")].map((e) => e.textContent)).toEqual(["Gepubliceerd beleid"]);
  });
});

describe("vastgelegde begrippen", () => {
  const begrip = (status: string, gevalideerd?: boolean) => ({
    id: `b-${status}`, naam: "belastingschuldige", status, definitie: "", werkgebied: "Termijnen", werkgebied_id: "wg1",
    herbeoordelen: false, ...(gevalideerd ? { gevalideerd } : {}),
  });

  it("toont één status per begrip, met de reden van te doen als tooltip", () => {
    render(h(Antwoord, { antwoord: antwoord([{ soort: "begrippen", door: "bron",
      items: [{ ...begrip("te_doen"), te_doen: "Herbeoordelen: 1 passage gewijzigd." }, begrip("gevalideerd")] }]) }));
    expect(document.querySelector('[data-stand="te_doen"]')?.getAttribute("title")).toBe("Herbeoordelen: 1 passage gewijzigd.");
    expect(document.querySelectorAll('[data-stand="gevalideerd"]')).toHaveLength(1);
    expect(document.querySelectorAll("[data-stand]")).toHaveLength(2);
  });

  it("een ouder bericht met de opgeslagen status toont dezelfde ene status", () => {
    render(h(Antwoord, { antwoord: antwoord([{ soort: "begrippen", door: "bron",
      items: [begrip("concept"), begrip("geaccordeerd", true)] }]) }));
    expect(document.querySelector('[data-stand="te_doen"]')).toBeTruthy();
    expect(document.querySelector('[data-stand="gevalideerd"]')).toBeTruthy();
    expect(screen.queryByText("concept")).toBeNull();
  });
});

describe("vastgelegde regels", () => {
  const regel = (id: string, over: Record<string, unknown>) => ({
    id, werkgebied_id: "wg1", werkgebied: "Termijnen", naam: `regel ${id}`, uitvoer: "", status: "geaccordeerd", soort: "",
    gevallen: [], dragers: [], open_punten: 0, vervangen_door: null, vervangt: [], gelezen: false, ...over,
  });

  it("toont één status per regel; beleidsregel en open punten zijn tekst, geen tweede pil", () => {
    render(h(Antwoord, { antwoord: antwoord([{ soort: "regels", door: "bron", items: [
      regel("r1", { status: "te_doen", te_doen: "Accorderen: eerst 1 open punt besluiten.", open_punten: 1 }),
      regel("r2", { beleidsregel: true, open_punten: 2 }),
      regel("r3", { status: "concept" }),
    ] }]) }));
    expect(document.querySelectorAll("[data-stand]")).toHaveLength(3);
    expect(document.querySelector('[data-stand="te_doen"]')?.getAttribute("title")).toBe("Accorderen: eerst 1 open punt besluiten.");
    expect(screen.getByText("Beleidsregel")).toBeTruthy();
    expect(screen.getByText("1 open punt")).toBeTruthy();
    expect(screen.getByText("2 open punten")).toBeTruthy();
    expect(screen.queryByText("concept")).toBeNull();
  });
});
