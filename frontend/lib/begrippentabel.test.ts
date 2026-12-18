import { describe, expect, it } from "vitest";

import { BLOKKEN, blokVan, geenBegrip, koppelbaar, perBlok, samenGekozen, termenVoorBegrip, termenZonderBegrip, termenZonderRegel } from "./begrippentabel";
import { JAS_KLASSEN } from "./jas";
import type { BegripSamenvatting, Dekking, DekkingElement, GroepenAntwoord } from "./types";

function el(id: string, tekst: string, klasse: string, extra: Partial<DekkingElement> = {}): DekkingElement {
  return { element_id: id, tekst, klasse, rol: "analyseren", stand: "te_verwerken", begrippen: [], buiten_behandeling: null,
    nieuw_sinds_run: false, ...extra };
}

function dekking(elementen: DekkingElement[], extra: Partial<Dekking> = {}): Dekking {
  const totalen = { te_verwerken: 0, voorstel: 0, gekoppeld: 0, bij_drager: 0, buiten_behandeling: 0 };
  for (const e of elementen) totalen[e.stand]++;
  return { werkgebied_id: "w", totalen, totaal: elementen.length, nieuw_sinds_run: 0, laatste_run: null, elementen, volledig: true, ...extra };
}

const begrip = (id: string, naam: string, status: string, extra: object = {}) =>
  ({ id, status, inhoud: { naam }, ...extra }) as unknown as BegripSamenvatting;

describe("de blokken", () => {
  it("dekken elke JAS-klasse precies één keer, in de volgorde van de methode", () => {
    const alle = BLOKKEN.flatMap((b) => b.klassen);
    expect([...alle].sort()).toEqual([...JAS_KLASSEN].sort());
    expect(new Set(alle).size).toBe(alle.length);
    expect(BLOKKEN.map((b) => b.id).slice(0, 4)).toEqual(["sokkel", "betrekkingen", "variabelen", "regels"]);
  });
  it("een onbekende klasse valt onder zonder klasse", () => {
    expect(blokVan("Verzonnen")).toBe("overig");
    expect(blokVan("Rechtssubject")).toBe("sokkel");
  });
});

describe("termenZonderBegrip", () => {
  const elementen = [
    el("a", "de ontvanger", "Rechtssubject", { stand: "gekoppeld" }),
    el("b", "Ontvanger", "Rechtssubject"),
    el("b2", "ontvanger", "Rechtssubject"),
    el("c", "de belastingaanslag", "Rechtsobject"),
    el("d", "zes weken", "Tijdsaanduiding", { kan_waarde: true }),
    el("f", "indien", "Voorwaarde", { stand: "bij_drager" }),
    el("g", "plus", "Operator"),
  ];
  const groepen = { groepen: [{ id: "G", besluit: "open", leden: [{ element_id: "c" }] }] } as unknown as GroepenAntwoord;
  const rijen = termenZonderBegrip(dekking(elementen), groepen);

  it("alleen wat nog te verwerken is en niet in een voorstel van Lex zit", () => {
    expect(rijen.flatMap((r) => r.elementen.map((e) => e.element_id)).sort()).toEqual(["b", "b2", "d", "g"]);
  });
  it("komt per term samen, zonder lidwoord en hoofdletters, met of een waarde mag", () => {
    expect(rijen.find((r) => r.blok === "sokkel")).toMatchObject({ naam: "Ontvanger", klasse: "Rechtssubject", kanWaarde: false });
    expect(rijen.find((r) => r.blok === "variabelen")?.kanWaarde).toBe(true);
  });
  it("per blok in de volgorde van de methode, de grootste term eerst", () => {
    const meer = termenZonderBegrip(dekking([...elementen, el("h", "de schuld", "Rechtsobject")]), null);
    const blokken = perBlok(meer);
    expect(blokken.map((b) => b.blok.id)).toEqual(["sokkel", "variabelen", "operatoren"]);
    expect(blokken[0].rijen.map((r) => r.naam)).toEqual(["Ontvanger", "belastingaanslag", "schuld"]);
  });
  it("een markering die nog niet beoordeeld is, telt niet", () => {
    const rijen = termenZonderBegrip(dekking([el("a", "schuld", "Rechtsobject", { beoordeeld: true }),
      el("b", "aanslag", "Rechtsobject", { beoordeeld: false })]), null);
    expect(rijen.map((r) => r.naam)).toEqual(["schuld"]);
  });
  it("zonder dekking is er niets", () => {
    expect(termenZonderBegrip(null, null)).toEqual([]);
  });
});

describe("de doelen", () => {
  it("koppelen kan aan een begrip dat niet vervangen is en geen regel benoemt, op naam", () => {
    expect(koppelbaar([begrip("2", "termijn", "concept"), begrip("1", "aanslag", "geaccordeerd"), begrip("3", "oud", "vervangen"),
      begrip("4", "bepalen x", "concept", { regelbegrip: true })]).map((b) => b.id)).toEqual(["1", "2"]);
  });
});

describe("samen één begrip en geen begrip (A4)", () => {
  it("samenGekozen neemt de markeringen van de gekozen termen, elk één keer, en de naam van de eerste", () => {
    const rijen = termenZonderBegrip(dekking([
      el("a", "de ontvanger", "Rechtssubject"), el("b", "ontvanger", "Rechtssubject"),
      el("c", "de inspecteur", "Rechtssubject"), el("d", "de aanslag", "Rechtsobject"),
    ]), null);
    const sleutel = (naam: string) => rijen.find((r) => r.naam === naam)!.sleutel;
    const samen = samenGekozen(rijen, new Set([sleutel("ontvanger"), sleutel("inspecteur")]));
    expect(samen.naam).toBe("ontvanger");
    expect([...samen.elementIds].sort()).toEqual(["a", "b", "c"]);
    expect(samenGekozen(rijen, new Set())).toEqual({ naam: "", elementIds: [] });
  });

  it("geenBegrip geeft alleen wat buiten behandeling staat, met reden, op tekst", () => {
    const reden = { reden: "Alleen een tijdsaanduiding.", door: "jurist", op: "2026-12-10" };
    const lijst = geenBegrip(dekking([
      el("a", "zes weken", "Tijdsaanduiding", { stand: "buiten_behandeling", buiten_behandeling: reden }),
      el("b", "de ontvanger", "Rechtssubject"),
      el("c", "binnen", "Tijdsaanduiding", { stand: "buiten_behandeling", buiten_behandeling: reden }),
    ]));
    expect(lijst.map((e) => e.element_id)).toEqual(["c", "a"]);
    expect(geenBegrip(null)).toEqual([]);
  });
});

describe("termenVoorBegrip", () => {
  const elementen = [
    el("a", "de ontvanger", "Rechtssubject", { stand: "gekoppeld", begrippen: [{ begrip_id: "O", naam: "Ontvanger", rol: "duiding" }] }),
    el("b", "ontvanger", "Rechtssubject"),
    el("t", "termijn", "Tijdsaanduiding", { stand: "gekoppeld", begrippen: [{ begrip_id: "T", naam: "termijn", rol: "duiding" }] }),
    el("x", "binnen", "Tijdsaanduiding", { stand: "buiten_behandeling" }),
    el("n", "nieuw", "Rechtsobject", { beoordeeld: false }),
  ];
  const ids = (rijen: { elementen: { element_id: string }[] }[]) => rijen.flatMap((r) => r.elementen.map((e) => e.element_id)).sort();

  it("zonder begrip: wat nog te verwerken is, zoals op de pagina Markeringen", () => {
    expect(ids(termenVoorBegrip(dekking(elementen), null, "T", false))).toEqual(["b"]);
  });
  it("alle: ook wat een ander begrip aanduidt, met dat begrip erbij; niet wat al bij dit begrip hoort", () => {
    const rijen = termenVoorBegrip(dekking(elementen), null, "T", true);
    expect(ids(rijen)).toEqual(["a", "b"]);
    expect(rijen[0]).toMatchObject({ naam: "ontvanger", begrippen: ["Ontvanger"] });
  });
  it("geen geen-begrip, geen onbeoordeelde markering, en zonder dekking niets", () => {
    expect(ids(termenVoorBegrip(dekking(elementen), null, "O", true))).toEqual(["b", "t"]);
    expect(termenVoorBegrip(null, null, "T", true)).toEqual([]);
  });
});

describe("termenZonderRegel", () => {
  it("alleen afleidingsregels en delegaties, akkoord, niet onder Geen begrip en zonder geldende regel", () => {
    const elementen = [
      el("a", "regel a", "Afleidingsregel"), el("b", "regel b", "Afleidingsregel"),
      el("c", "regel c", "Afleidingsregel", { beoordeeld: false }), el("d", "regel d", "Afleidingsregel", { stand: "buiten_behandeling" }),
      el("e", "gedelegeerd", "Delegatiebevoegdheid en delegatie-invulling"), el("f", "termijn", "Tijdsaanduiding"),
    ];
    const regels = [{ status: "concept", passages: [{ element_id: "a" }] }, { status: "vervangen", passages: [{ element_id: "b" }] }];
    expect(termenZonderRegel(dekking(elementen), regels).flatMap((r) => r.elementen.map((e) => e.element_id)).sort())
      .toEqual(["b", "e"]);
    expect(termenZonderRegel(null, regels)).toEqual([]);
  });

  it("groepeert een afleidingsregel op wat zij afleidt, zonder uitvoer op haar tekst (18 dec 2026)", () => {
    const elementen = [
      el("lang", "zoveel gelijke termijnen als maanden", "Afleidingsregel", { afleidt: "aantal termijnen" }),
      el("kort", "gelijke termijnen", "Afleidingsregel", { afleidt: "termijnbedrag" }),
      el("kort2", "gelijke termijnen", "Afleidingsregel", { afleidt: "Termijnbedrag " }),
      el("los", "gelijke termijnen", "Afleidingsregel"),
    ];
    const rijen = termenZonderRegel(dekking(elementen), []);
    expect(rijen.map((r) => [r.naam, r.elementen.map((e) => e.element_id)])).toEqual([
      ["aantal termijnen", ["lang"]], ["termijnbedrag", ["kort", "kort2"]], ["gelijke termijnen", ["los"]],
    ]);
  });
});
