import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import type { NodeElement, NodeWeergave } from "./annotatieNode";
import { vraagSuggesties } from "./annotatie";
import {
  ACTIES, MODULES, actieVerzoek, artefactOnderwerp, chipTekst, onderwerpUitUrl, overVan, overzichtSuggesties, overzichtUitUrl,
  overzichtUrl, suggestiesVan, verzoekVan, vraagUrl,
  werkgebiedSuggesties, type ObjectSoort, type Onderwerp,
} from "./vraagLex";
import { ARTEFACT_LABEL, ARTEFACT_SOORTEN } from "./werkgebiedPaden";

const element = {
  id: "e1", eigenaar_iri: "urn:bwb:BWBR0004770:artikel:9:lid:1", klasse: "Rechtsfeit", tekst: "de aanslag",
  alternatieven: [{ klasse: "Rechtsobject" }],
} as unknown as NodeElement;
const view = {
  snapshot_id: "snap-1", doel: { bwb_id: "BWBR0004770", artikel: "9", lid: "1", label: "Artikel 9, lid 1" },
  segmenten: [{ tekst: "1. De aanslag" }, { tekst: "a. binnen een maand" }],
} as unknown as NodeWeergave;
const markering: Onderwerp = { soort: "markering", element, view };
const deelvraag: Onderwerp = { soort: "deelvraag", werkgebied_id: "wg1", id: "dv1", label: "Wanneer is een aanslag invorderbaar?" };
const werkgebied: Onderwerp = { soort: "werkgebied", werkgebied_id: "wg1", id: "", label: "Invordering" };
const begrip: Onderwerp = { soort: "begrip", werkgebied_id: "wg1", id: "b1", label: "termijn" };

describe("de markering blijft de adviesvraag", () => {
  it("het verzoek is byte-gelijk aan wat de werkplek stuurde vóór F3b", () => {
    // Letterlijk de constructie die in `WerkplekClient.verstuur` stond.
    const nodeContext = { element, view };
    const oud = { modus: "advies" as const, context: {
      bron_iri: nodeContext.element.eigenaar_iri, snapshot_id: nodeContext.view.snapshot_id,
      bwbId: nodeContext.view.doel.bwb_id, artikel: nodeContext.view.doel.artikel, lid: nodeContext.view.doel.lid,
      element_id: nodeContext.element.id, klasse: nodeContext.element.klasse, fragment: nodeContext.element.tekst,
      corpus: nodeContext.view.segmenten.map((s) => s.tekst).join("\n\n"),
    } };
    expect(JSON.stringify(verzoekVan(markering))).toBe(JSON.stringify(oud));
  });

  it("chip, suggesties en het bewaarde onderwerp zoals voorheen", () => {
    expect(chipTekst(markering)).toBe("de aanslag");
    expect(suggestiesVan(markering).map((s) => s.tekst)).toEqual(vraagSuggesties(element));
    expect(suggestiesVan(markering).every((s) => !s.actie)).toBe(true);
    expect(overVan(markering)).toBe("Artikel 9, lid 1: de aanslag");
  });
});

describe("een object stuurt alleen soort en id's", () => {
  it("deelvraag, bron, kandidaat en begrip", () => {
    expect(verzoekVan(deelvraag)).toEqual({
      onderwerp: { soort: "deelvraag", werkgebied_id: "wg1", id: "dv1", label: "Wanneer is een aanslag invorderbaar?" },
    });
    expect(chipTekst(deelvraag)).toBe("Wanneer is een aanslag invorderbaar?");
    expect(overVan(deelvraag)).toBe("deelvraag Wanneer is een aanslag invorderbaar?");
    for (const soort of ["bron", "kandidaat", "begrip"] as const) {
      expect(verzoekVan({ soort, werkgebied_id: "wg1", id: "x1", label: "" })).toEqual({
        onderwerp: { soort, werkgebied_id: "wg1", id: "x1" },
      });
    }
  });

  it("het werkgebied zonder id, met de handelingen als suggestie met een actie", () => {
    expect(verzoekVan(werkgebied)).toEqual({ onderwerp: { soort: "werkgebied", werkgebied_id: "wg1", label: "Invordering" } });
    const s = suggestiesVan(werkgebied);
    expect(s.map((x) => x.actie)).toEqual(["dossier_aanvullen", "dossier_aanvullen", "deelvragen_voorstellen", "bronselectie", "bepaling_toevoegen",
      "deelvragen_annoteren", "werkgebied_annoteren", "begrippen_voorstellen", "begrippen_meedenken", "regie_begrippen", undefined, "regie_uitwerken", "scenario_aanvullen", "kies_lezing", "dekking",
      "regels_inventariseren", "regels_voorstellen", "regels_toetsen", "regels_uitsluiting"]);
    // Spoor J: geen losse zoekknop meer; zoeken hoort bij de bronselectie.
    expect(s.some((x) => x.actie === "bronnen_zoeken")).toBe(false);
    expect(actieVerzoek(werkgebied as Extract<Onderwerp, { soort: "werkgebied" }>, "bronnen_zoeken")).toEqual({
      actie: "bronnen_zoeken", onderwerp: { soort: "werkgebied", werkgebied_id: "wg1", label: "Invordering" },
    });
  });

  it("elke soort heeft suggesties die passen (F3d)", () => {
    const acties = (soort: ObjectSoort) => suggestiesVan({ soort, werkgebied_id: "wg1", id: "x1", label: "" }).map((x) => x.actie);
    expect(acties("deelvraag")).toEqual(["deelvraag_herformuleren", "deelvraag_splitsen", "bronselectie", "bepaling_toevoegen", "deelvragen_annoteren",
      "dekking"]);
    expect(acties("begrip")).toEqual(["begrip_uitwerken", "brondefinitie", "uitleg", "voorbeelden", "relaties", undefined,
      "interpretatie_zoeken"]);
    // Een open punt (G12, fase 5e): de leesronde, en een vraag.
    expect(acties("open_punt")).toEqual(["lezingen_onderbouwen", undefined]);
    // Een bron of kandidaat heeft alleen vragen: de antwoord-worker, met het object als context.
    expect(acties("bron").every((x) => x === undefined)).toBe(true);
    expect(acties("kandidaat").every((x) => x === undefined)).toBe(true);
    // Het betekenisverschil vraagt een tweede begrip: de analist maakt de vraag af.
    const verschil = suggestiesVan(begrip).find((x) => x.invullen);
    expect(verschil?.tekst).toMatch(/betekenisverschil met $/);
    for (const soort of ["werkgebied", "deelvraag", "bron", "kandidaat", "begrip", "open_punt", "scenario", "regel"] as const) {
      for (const x of suggestiesVan({ soort, werkgebied_id: "wg1", id: "x1", label: "" }))
        if (x.actie) expect(ACTIES).toContain(x.actie);
    }
    expect(werkgebiedSuggesties()).toEqual(suggestiesVan(werkgebied));
  });

  it("elke soort heeft een module", () => {
    expect(Object.keys(MODULES).sort()).toEqual(["artefact", "begrip", "bepaling", "bron", "deelvraag", "kandidaat", "markering",
      "open_punt", "regel", "scenario", "stuk", "werkgebied"]);
  });

  it("een scenario en een regel hebben hun eigen suggesties, met de actie voorop", () => {
    const sc: Onderwerp = { soort: "scenario", werkgebied_id: "wg1", id: "s1", label: "S01 Aanslag" };
    expect(suggestiesVan(sc)[0]).toMatchObject({ tekst: "Vul dit scenario aan uit de analyse", actie: "scenario_aanvullen" });
    expect(verzoekVan(sc)).toEqual({ onderwerp: { soort: "scenario", werkgebied_id: "wg1", id: "s1", label: "S01 Aanslag" } });
    const r: Onderwerp = { soort: "regel", werkgebied_id: "wg1", id: "r1", label: "Termijn" };
    expect(suggestiesVan(r).map((x) => x.actie)).toEqual(["regel_uitwerken", "regel_gevallen", "regel_uitleg", "regel_toelichting",
      "regel_voorbeelden", "interpretatie_zoeken", "kies_lezing", undefined, undefined]);
    expect(overVan(r)).toBe("afleidingsregel Termijn");
    for (const o of [sc, r]) expect(onderwerpUitUrl(new URL(`http://x${vraagUrl(o)!}`).searchParams)).toEqual(o);
  });

  it("elk artefact van het werkgebied heeft een eigen set, met suggesties uit het register van het werkgebied", () => {
    for (const soort of ARTEFACT_SOORTEN) {
      const o = artefactOnderwerp("wg1", soort);
      const lijst = suggestiesVan(o);
      expect(lijst.length, soort).toBeGreaterThan(0);
      expect(lijst.length, soort).toBeLessThan(werkgebiedSuggesties().length);
      for (const x of lijst) {
        if (x.actie) expect(werkgebiedSuggesties(), `${soort}: ${x.tekst}`).toContainEqual(x);
      }
      expect(verzoekVan(o)).toEqual({ onderwerp: { soort: "artefact", werkgebied_id: "wg1", id: soort, label: ARTEFACT_LABEL[soort] } });
      expect(onderwerpUitUrl(new URL(`http://x${vraagUrl(o)!}`).searchParams)).toEqual(o);
    }
    expect(suggestiesVan(artefactOnderwerp("wg1", "regels")).map((x) => x.actie)).toContain("regels_voorstellen");
    // Streng: alleen een bekend artefact.
    expect(onderwerpUitUrl(new URLSearchParams("werkgebied=wg1&vraag=artefact:iets"))).toBeNull();
  });

  it("werk dit diagram uit: alleen op een annotatie in een werkgebied (fase 4d, G11)", () => {
    const iri = "urn:bwb:BWBR0004770:artikel:9:lid:1";
    const acties = (o: Partial<Extract<Onderwerp, { soort: "bepaling" }>>) =>
      suggestiesVan({ soort: "bepaling", bron_iri: iri, label: "", ...o }).map((x) => x.actie);
    expect(acties({ annotatie: true, werkgebied_id: "wg1" })[0]).toBe("diagram_uitwerken");
    expect(acties({ annotatie: true })).not.toContain("diagram_uitwerken");
    expect(acties({ werkgebied_id: "wg1" })).not.toContain("diagram_uitwerken");
    const o = { soort: "bepaling" as const, bron_iri: iri, label: "art. 9", werkgebied_id: "wg1", annotatie: true };
    expect(actieVerzoek(o, "diagram_uitwerken")).toEqual({ actie: "diagram_uitwerken",
      onderwerp: { soort: "bepaling", bron_iri: iri, label: "art. 9", werkgebied_id: "wg1" } });
  });

  it("een bepaling of stuk, ook zonder werkgebied (ontdubbelen PR 5)", () => {
    const k: Onderwerp = { soort: "bepaling", bron_iri: "urn:bwb:BWBR0004770:artikel:2:lid:1:o:k", label: "Artikel 2, lid 1, onderdeel k" };
    expect(verzoekVan(k)).toEqual({ onderwerp: { soort: "bepaling", bron_iri: k.bron_iri, label: k.label } });
    const [annoteer, ...rest] = suggestiesVan(k);
    expect(annoteer).toMatchObject({ tekst: "Annoteer dit onderdeel", doel: { bron_iri: k.bron_iri, bwbId: "BWBR0004770" } });
    expect(rest.every((x) => !x.actie && !x.doel)).toBe(true);
    expect(suggestiesVan({ ...k, annotatie: true })[0]).toMatchObject({ tekst: "Annoteer dit onderdeel opnieuw", hergebruik: "opnieuw" });
    const stuk: Onderwerp = { soort: "stuk", connector: "kamerstukken", stuk_id: "kst-32140-342", label: "Kamerstuk 32140, nr. 342" };
    expect(verzoekVan(stuk)).toEqual({ onderwerp: { soort: "stuk", connector: "kamerstukken", stuk_id: "kst-32140-342", label: stuk.label } });
    for (const o of [k, { ...stuk, stuk_id: "ECLI:NL:HR:2020:123", connector: "rechtspraak" } as Onderwerp]) {
      expect(onderwerpUitUrl(new URL(`http://x${vraagUrl(o)!}`).searchParams)).toEqual(o);
    }
    // Streng: geen andere IRI, geen rare id.
    expect(onderwerpUitUrl(new URLSearchParams("vraag=bepaling&vraag_bron=http://elders"))).toBeNull();
    expect(onderwerpUitUrl(new URLSearchParams("vraag=stuk&vraag_connector=Kamer&vraag_stuk=x"))).toBeNull();
    // Een markering heeft buiten de werkplek geen weg.
    expect(vraagUrl({ soort: "markering" } as Onderwerp)).toBeNull();
  });
});

describe("contract met graph-qa", () => {
  const models = readFileSync(resolve(__dirname, "../../tools/graph-qa/agent/models.py"), "utf8");

  it("de acties zijn die van Actie: de taken uit ACTIE_TAAK, het dossier aanvullen, de bronselectie, de regie en de lijsten", () => {
    const begin = models.indexOf("ACTIE_TAAK: dict[str, tuple[str, str]] = {");
    expect(begin).toBeGreaterThan(-1);
    const blok = models.slice(begin, models.indexOf("\n}", begin));
    const taken = [...blok.matchAll(/^\s+"([a-z_]+)":/gm)].map((m) => m[1]);
    const intake = [...(models.match(/^INTAKE_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(intake).toEqual(["dossier_aanvullen"]);
    const bronselectie = [...(models.match(/^BRONSELECTIE_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(bronselectie).toEqual(["bronselectie", "bronnen_zoeken", "bepaling_toevoegen"]);
    const regie = [...(models.match(/^REGIE_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(regie).toEqual(["regie_bronnen", "regie_annoteren", "regie_uitwerken", "regie_begrippen"]);
    const plugin = [...(models.match(/^PLUGIN_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(plugin).toEqual(["contenttoets"]);
    const lijst = [...(models.match(/^LIJST_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(lijst).toEqual(["regelingen", "klassen", "werkgebieden", "regels", "connectors", "graaf", "documenten"]);
    const keuze = [...(models.match(/^KEUZE_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(keuze).toEqual(["kies_lezing"]);
    const diagram = [...(models.match(/^DIAGRAM_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(diagram).toEqual(["diagram_uitwerken"]);
    const leesronde = [...(models.match(/^LEESRONDE_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(leesronde).toEqual(["lezingen_onderbouwen", "interpretatie_zoeken"]);
    const scenario = [...(models.match(/^SCENARIO_ACTIES = \((.*?)\)/m)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(scenario).toEqual(["scenario_aanvullen"]);
    expect([...taken, ...intake, ...bronselectie, ...regie, ...plugin, ...lijst, ...keuze, ...diagram, ...leesronde, ...scenario].sort())
      .toEqual([...ACTIES].sort());
    const actie = models.match(/^Actie = Literal\[(.*?)\]/ms)?.[1] ?? "";
    expect([...actie.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]).sort()).toEqual([...ACTIES].sort());
  });

  it("de soorten zijn die van Onderwerp, zonder markering", () => {
    const regel = models.split("\n").find((r) => r.includes("soort: Literal[") && r.includes("deelvraag")) ?? "";
    const soorten = [...regel.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(soorten.sort()).toEqual(Object.keys(MODULES).filter((s) => s !== "markering").sort());
  });
});

describe("buiten de werkplek", () => {
  it("de url draagt het onderwerp, en terug", () => {
    const url = vraagUrl(deelvraag as Extract<Onderwerp, { soort: "deelvraag" }>)!;
    expect(url).toBe("/workbench?werkgebied=wg1&vraag=deelvraag%3Adv1&vraag_label=Wanneer+is+een+aanslag+invorderbaar%3F");
    expect(onderwerpUitUrl(new URL(url, "http://x").searchParams)).toEqual(deelvraag);
    const wg = vraagUrl(werkgebied as Extract<Onderwerp, { soort: "werkgebied" }>)!;
    expect(onderwerpUitUrl(new URL(wg, "http://x").searchParams)).toEqual(werkgebied);
  });

  it("een leeg dossierveld reist mee en geeft eerst de suggestie voor dat veld", () => {
    const leeg = { ...werkgebied, veld: "praktijkvoorbeeld" } as Extract<Onderwerp, { soort: "werkgebied" }>;
    const url = vraagUrl(leeg)!;
    expect(url).toContain("vraag_veld=praktijkvoorbeeld");
    expect(onderwerpUitUrl(new URL(url, "http://x").searchParams)).toEqual(leeg);
    expect(suggestiesVan(leeg)[0]).toEqual({ tekst: "Vul het praktijkvoorbeeld aan", actie: "dossier_aanvullen" });
    // Het veld gaat niet als onderwerp naar graph-qa: dat leest het veld uit de tekst van de suggestie.
    expect(verzoekVan(leeg)).toEqual(verzoekVan(werkgebied));
    expect(onderwerpUitUrl(new URLSearchParams("werkgebied=wg1&vraag=werkgebied:wg1&vraag_veld=deelvragen"))).toEqual(
      { soort: "werkgebied", werkgebied_id: "wg1", id: "", label: "" });
  });

  it("een lege uitleg bij een begrip geeft eerst de suggestie voor de uitleg in B1 (spoor I2)", () => {
    const leeg = { ...begrip, veld: "uitleg" } as Extract<Onderwerp, { soort: "begrip" }>;
    const url = vraagUrl(leeg)!;
    expect(url).toContain("vraag_veld=uitleg");
    expect(onderwerpUitUrl(new URL(url, "http://x").searchParams)).toEqual(leeg);
    expect(suggestiesVan(leeg)[0]).toMatchObject({ tekst: "Schrijf de uitleg in B1", actie: "uitleg" });
    expect(suggestiesVan(leeg)).toHaveLength(suggestiesVan(begrip).length);
    expect(verzoekVan(leeg)).toEqual(verzoekVan(begrip));
  });

  it("een onbekende soort, een markering of een vreemd id is geen onderwerp", () => {
    const q = (s: string) => onderwerpUitUrl(new URLSearchParams(s));
    expect(q("werkgebied=wg1")).toBeNull();
    expect(q("werkgebied=wg1&vraag=markering:e1")).toBeNull();
    expect(q("werkgebied=wg1&vraag=begrip:../x")).toBeNull();
    expect(q("vraag=begrip:b1")).toBeNull();
  });
});

describe("Bespreek met Lex op een overzicht", () => {
  const zoek = (url: string) => new URL(`http://x${url}`).searchParams;
  it("leest het overzicht uit ?start=, ook de oude link, en verder niets", () => {
    expect(overzichtUitUrl(zoek(overzichtUrl("werkgebieden")))).toBe("werkgebieden");
    expect(overzichtUitUrl(zoek("/workbench?start=werkgebied"))).toBe("werkgebieden");
    expect(overzichtUitUrl(zoek("/workbench?start=iets"))).toBeNull();
    expect(overzichtUitUrl(zoek("/workbench"))).toBeNull();
  });
  it("biedt bij de werkgebieden een nieuw werkgebied aan als gewone vraag, zonder actie", () => {
    const s = overzichtSuggesties("werkgebieden");
    expect(s[0].tekst).toBe("Stel een nieuw werkgebied samen");
    expect(s.every((r) => !r.actie && !r.doel)).toBe(true);
  });
});
