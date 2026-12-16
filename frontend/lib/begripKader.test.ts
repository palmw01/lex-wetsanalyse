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
  const ga = { status: "geaccordeerd" as const, reden: "" };
  const lijst = [
    begrip("termijn", { status: "geaccordeerd", stand: ga }),
    begrip("dag", { kader: "generiek", status: "geaccordeerd", stand: ga }),
    begrip("aanslag", { status: "geaccordeerd", stand: { status: "gevalideerd", reden: "" } } as Partial<BegripSamenvatting>),
    begrip("ontvanger", { aandachtspunten: ["Nog geen voorbeeld."], stand: { status: "te_doen", reden: "Accorderen: Nog geen voorbeeld." } },
      { alternatieve_termen: ["de ontvanger"] }),
    begrip("oud", { status: "vervangen", stand: { status: "vervangen", reden: "" } }),
  ];
  const kaarten = kaderBegrippen(lijst, herbeoordeling, "wg", "Termijnen");

  it("maakt van een begrip de rij van het overzicht, met de link in het werkgebied en de stand van de api", () => {
    const r = kaderRij(lijst[3], "wg", "Termijnen");
    expect(r).toMatchObject({ id: "ontvanger", werkgebied_id: "wg", naam: "ontvanger", alternatieve_termen: ["de ontvanger"],
      definitie: "definitie van ontvanger", aantal_dragend: 4, vervangen_door: null, stand: { status: "te_doen" } });
    expect(kaarten[1].rij.werkgebied_id).toBe("wg");
  });

  it("één status per kaartje: herbeoordelen maakt een geaccordeerd begrip Te doen, met de reden", () => {
    expect(kaarten.map((k) => k.stand?.status)).toEqual(["te_doen", "te_doen", "gevalideerd", "te_doen", "vervangen"]);
    expect(kaarten[0].stand?.reden).toBe("Herbeoordelen: 2 passages veranderden");
    expect(kaarten[1].stand?.reden).toBe("Herbeoordelen: vervangen door kalenderdag");
    expect(kaarten[0].rij.stand).toEqual(kaarten[0].stand);
    // Een aandachtspunt naast Te doen zou een tweede regel zijn: de reden zegt het al.
    expect(kaarten[3].aandacht).toBeUndefined();
  });

  it("een vervangen begrip blijft vervangen, ook als zijn bron veranderde", () => {
    const k = kaderBegrippen([begrip("termijn", { status: "vervangen", stand: { status: "vervangen", reden: "" } })],
      herbeoordeling, "wg", "x");
    expect(k[0].stand?.status).toBe("vervangen");
  });

  it("filtert op de status en de zoekterm", () => {
    const ids = (f: Parameters<typeof filterKader>[1], t = "") => filterKader(kaarten, f, t).map((k) => k.begrip.id);
    expect(ids("te_doen")).toEqual(["termijn", "dag", "ontvanger"]);
    expect(ids("gevalideerd")).toEqual(["aanslag"]);
    expect(ids("geaccordeerd")).toEqual([]);
    expect(ids("vervangen")).toEqual(["oud"]);
    expect(ids("alle", "de ontvanger")).toEqual(["ontvanger"]);
  });

  it("telt de voorstellen van Lex mee bij Alle en Te doen; de chips tellen op tot Alle", () => {
    const t = kaderTellers(kaarten, 3);
    expect(t).toEqual({ alle: 8, te_doen: 6, geaccordeerd: 0, gevalideerd: 1, vervangen: 1 });
    expect(t.te_doen + t.geaccordeerd + t.gevalideerd + t.vervangen).toBe(t.alle);
    expect(voorstelZichtbaar("te_doen", "Termijnbedrag", "")).toBe(true);
    expect(voorstelZichtbaar("geaccordeerd", "Termijnbedrag", "")).toBe(false);
    expect(voorstelZichtbaar("alle", "Termijnbedrag", "bedrag")).toBe(true);
    expect(voorstelZichtbaar("alle", "Termijnbedrag", "aanslag")).toBe(false);
  });
});
