import { describe, expect, it } from "vitest";

import { filterKader, kaderBegrippen, kaderRij, kaderTellers, voorstelZichtbaar } from "./begripKader";
import type { BegripSamenvatting, Herbeoordelingen } from "./types";

const begrip = (id: string, over: Partial<BegripSamenvatting> = {}, inhoud: Partial<BegripSamenvatting["inhoud"]> = {}) => ({
  id, iri: `urn:b:${id}`, werkgebied_id: "wg", kader_iri: "urn:k", status: "concept", revisie: 3,
  inhoud: { naam: id, alternatieve_termen: [], definitie: `definitie van ${id}`, ...inhoud },
  aangemaakt_door: "a", aangemaakt: "2026-12-01", gewijzigd: "2026-12-02", geaccordeerd_door: null, geaccordeerd_op: null,
  geaccordeerd_revisie: null, accorderen: { mag: true, redenen: [] }, aandachtspunten: [], aantal_koppelingen: 4,
  element_ids: [], ...over,
}) as unknown as BegripSamenvatting;

const herbeoordeling = {
  werkgebied_id: "wg", volledig: true, open_punten: [],
  begrippen: [{ begrip_id: "termijn", naam: "termijn", status: "geaccordeerd", revisie: 2, koppelingen: [{}, {}], relaties: [] }],
  generiek: [{ begrip_id: "dag", naam: "dag", opvolger: { begrip_id: "dag2", naam: "kalenderdag" } }],
} as unknown as Herbeoordelingen;

describe("het begrippenkader als kaartjes", () => {
  const lijst = [
    begrip("termijn", { status: "geaccordeerd" }),
    begrip("dag", { kader: "generiek", status: "geaccordeerd" }),
    begrip("aanslag", { status: "geaccordeerd", validatie: { op: "x" } } as unknown as Partial<BegripSamenvatting>),
    begrip("ontvanger", { aandachtspunten: ["Nog geen voorbeeld."] }, { alternatieve_termen: ["de ontvanger"] }),
  ];
  const kaarten = kaderBegrippen(lijst, herbeoordeling, "wg", "Termijnen");

  it("maakt van een begrip de rij van het overzicht, met de link in het werkgebied", () => {
    const r = kaderRij(lijst[3], "wg", "Termijnen");
    expect(r).toMatchObject({ id: "ontvanger", werkgebied_id: "wg", naam: "ontvanger", alternatieve_termen: ["de ontvanger"],
      definitie: "definitie van ontvanger", aantal_dragend: 4, vervangen_door: null });
    expect(kaarten[1].rij.werkgebied_id).toBe("wg");
  });

  it("herbeoordelen is Te doen, met de reden op het kaartje", () => {
    expect(kaarten.map((k) => k.teDoen)).toEqual([true, true, false, false]);
    expect(kaarten[0].aandacht).toBe("Herbeoordelen: 2 passages veranderden");
    expect(kaarten[1].aandacht).toBe("Herbeoordelen: vervangen door kalenderdag");
    expect(kaarten[3].aandacht).toBe("Nog geen voorbeeld.");
  });

  it("filtert op status, Te doen, Gevalideerd en zoekterm", () => {
    const ids = (f: Parameters<typeof filterKader>[1], t = "") => filterKader(kaarten, f, t).map((k) => k.begrip.id);
    expect(ids("te_doen")).toEqual(["termijn", "dag"]);
    expect(ids("concept")).toEqual(["ontvanger"]);
    expect(ids("gevalideerd")).toEqual(["aanslag"]);
    expect(ids("alle", "de ontvanger")).toEqual(["ontvanger"]);
  });

  it("telt de voorstellen van Lex mee bij Alle en Te doen, en alleen daar; te doen telt niet ook bij zijn status", () => {
    const t = kaderTellers(kaarten, 3);
    expect(t).toEqual({ alle: 7, te_doen: 5, geaccordeerd: 1, concept: 1, vervangen: 0, gevalideerd: 1 });
    expect(t.te_doen + t.geaccordeerd + t.concept + t.vervangen).toBe(t.alle);
    expect(filterKader(kaarten, "geaccordeerd", "").map((k) => k.begrip.id)).toEqual(["aanslag"]);
    expect(voorstelZichtbaar("te_doen", "Termijnbedrag", "")).toBe(true);
    expect(voorstelZichtbaar("geaccordeerd", "Termijnbedrag", "")).toBe(false);
    expect(voorstelZichtbaar("alle", "Termijnbedrag", "bedrag")).toBe(true);
    expect(voorstelZichtbaar("alle", "Termijnbedrag", "aanslag")).toBe(false);
  });
});
