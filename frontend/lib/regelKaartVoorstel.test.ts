import { describe, expect, it } from "vitest";

import { begripBeeld, openPerBlok, verouderdUit } from "./kaartVoorstel";
import {
  ACTIE_VAN_BLOK, REGEL_KAART_BLOKKEN, alsBron, alsGevallen, alsTekst, alsVoorbeeld, blokTekst, gevallenTekst, isAanpasbaar,
  nuTekst, openPerRegelBlok, opVoorstelId, regelBeeld, regelRustOp, regelVerouderdReden, runZin, runsPerActie, vervangt,
  toenTekst, verouderdTekst, voorbeeldVergelijking,
} from "./regelKaartVoorstel";
import type { Geval, Regel, TermKeuze } from "./regels";
import type { KaartVoorstel, RegelKaartVoorstel } from "./types";

const keuzes: TermKeuze[] = [
  { soort: "begrip", begrip_id: "b-in", naam: "inkomen" },
  { soort: "begrip", begrip_id: "b-uit", naam: "toeslag" },
  { soort: "woord", woord: "groter_dan", label: "groter dan" },
];
const geval: Geval = {
  label: "", uitkomst: [{ soort: "waarde", waarde: "waar" }],
  voorwaarden: { verband: "alle", delen: [
    { termen: [{ soort: "begrip", begrip_id: "b-in" }, { soort: "woord", woord: "groter_dan" }, { soort: "waarde", waarde: "100" }] },
    { verband: "een_van", voorwaarden: [{ termen: [{ soort: "begrip", begrip_id: "b-uit" }], niet: true }] },
  ] },
};
const regel = (over: Partial<Regel["inhoud"]> = {}) => ({
  id: "r1", werkgebied_id: "wg1", revisie: 3, status: "concept",
  inhoud: { gevallen: [geval], uitleg: "nu-uitleg", toelichting: "", voorbeelden: [], ...over },
  relaties: { uitvoer: null, invoer: [], parameters: [], afgeleid_door: [], invoer_van: [] },
}) as unknown as Regel;
const voorstel = (over: Partial<RegelKaartVoorstel> = {}): RegelKaartVoorstel => ({
  id: "v1", regel_id: "r1", run_id: "run1", actie: "uitleg", blok: "uitleg", volgorde: 0,
  basis: { revisie: 2, gevallen: [], tekst: "oude uitleg" }, waarde: { tekst: "Nieuwe uitleg." }, motivatie: "omdat",
  aandacht: "geel", aandachtspunten: ["ONBEKEND_PUNT"], status: "open", reden: "", besloten_door: null, besloten_op: null,
  regel_revisie: null, gemaakt: "2026-12-18T10:00:00Z", ...over,
});

describe("de waarde van een blok", () => {
  it("leest de wire van 7a en de kale vorm", () => {
    expect(alsGevallen({ gevallen: [geval] })).toEqual([geval]);
    expect(alsGevallen([geval])).toEqual([geval]);
    expect(alsGevallen("x")).toBeNull();
    expect(alsTekst({ tekst: "a" })).toBe("a");
    expect(alsTekst("b")).toBe("b");
    expect(alsTekst(null)).toBe("");
    const bron = { soort: "jurisprudentie", vindplaats: "ECLI:NL:HR:2020:1" };
    expect(alsBron({ bron, passage: "p" })).toEqual({ bron, passage: "p" });
    expect(alsBron({ ...bron, passage: "q" })?.passage).toBe("q");
    expect(alsBron({ iets: 1 })).toBeNull();
    const rij = { waarden: [{ begrip_id: "b-in", waarde: "200" }], uitvoer: "WAAR", toelichting: "t" };
    expect(alsVoorbeeld({ voorbeeld: rij })).toEqual(rij);
    expect(alsVoorbeeld({ waarden: [] })).toEqual({ waarden: [], uitvoer: "", toelichting: "" });
    expect(alsVoorbeeld({ tekst: "x" })).toBeNull();
  });

  it("maakt van gevallen leestekst met de namen van de termen", () => {
    expect(gevallenTekst([geval], keuzes)).toBe(
      "Geval 1: waar, indien aan alle volgende voorwaarden is voldaan: inkomen groter dan 100; "
      + "(aan één van de volgende voorwaarden: niet toeslag)");
    expect(gevallenTekst([{ label: "Hoofdregel", uitkomst: [], voorwaarden: null }], keuzes)).toBe("Hoofdregel: (geen uitkomst)");
  });

  it("blokTekst per blok", () => {
    expect(blokTekst("gevallen", { gevallen: [{ label: "A", uitkomst: [], voorwaarden: null }] }, keuzes)).toBe("A: (geen uitkomst)");
    expect(blokTekst("gevallen", "losse tekst", keuzes)).toBe("losse tekst");
    expect(blokTekst("uitleg", { tekst: "u" }, keuzes)).toBe("u");
    expect(blokTekst("interpretatie", { bron: { soort: "beleid", vindplaats: "Besluit X" }, passage: "" }, keuzes)).toBe("Beleid: Besluit X");
    expect(blokTekst("interpretatie", {}, keuzes)).toBe("");
    expect(blokTekst("voorbeelden", { voorbeeld: { waarden: [{ begrip_id: "b-in", waarde: "200" }, { begrip_id: "zz", waarde: "1" }],
      uitvoer: "WAAR", toelichting: "" } }, keuzes)).toBe("inkomen = 200, onbekend begrip = 1 → WAAR");
    expect(blokTekst("voorbeelden", { voorbeeld: { waarden: [], uitvoer: "", toelichting: "" } }, keuzes)).toBe("(geen invoer) → (geen uitvoer)");
    expect(blokTekst("voorbeelden", null, keuzes)).toBe("");
  });

  it("nuTekst leest wat er in de regel staat", () => {
    expect(nuTekst(regel(), "uitleg", keuzes)).toBe("nu-uitleg");
    expect(nuTekst(regel(), "toelichting", keuzes)).toBe("");
    expect(nuTekst(regel(), "gevallen", keuzes)).toMatch(/^Geval 1: waar/);
    expect(nuTekst(regel(), "voorbeelden", keuzes)).toBe("");
  });
});

describe("blokken, runs en wat overnemen doet", () => {
  it("de open voorstellen per blok; een onbekend blok valt weg", () => {
    const p = openPerRegelBlok([voorstel(), voorstel({ id: "v2", status: "afgewezen" }),
      voorstel({ id: "v3", blok: "gevallen", actie: "regel" }), voorstel({ id: "v4", blok: "raar" as never })]);
    expect(Object.keys(p)).toEqual([...REGEL_KAART_BLOKKEN]);
    expect([p.uitleg.map((v) => v.id), p.gevallen.map((v) => v.id), p.voorbeelden]).toEqual([["v1"], ["v3"], []]);
    expect(openPerBlok([{ status: "open", b: "x" }], (v) => v.b, ["x", "y"] as const)).toEqual({ x: [{ status: "open", b: "x" }], y: [] });
  });

  it("alleen uitleg en toelichting zijn aan te passen; gevallen, uitleg en toelichting vervangen", () => {
    expect(REGEL_KAART_BLOKKEN.filter(isAanpasbaar)).toEqual(["uitleg", "toelichting"]);
    expect(REGEL_KAART_BLOKKEN.filter(vervangt)).toEqual(["gevallen", "uitleg", "toelichting"]);
    expect(ACTIE_VAN_BLOK.gevallen).toBe("regel");
  });

  it("de runs als object of lijst, en wat er onder het blok staat", () => {
    expect(runsPerActie(null)).toEqual({});
    const loopt = { id: "a", actie: "uitleg" as const, status: "loopt" as const };
    expect(runsPerActie({ voorstellen: [], runs: { uitleg: loopt } }).uitleg).toBe(loopt);
    expect(runsPerActie({ voorstellen: [], runs: [loopt, { ...loopt, id: "b" }] }).uitleg?.id).toBe("a");
    expect(runZin(undefined)).toBeNull();
    expect(runZin(loopt)).toEqual({ soort: "bezig", tekst: "Lex werkt dit uit…" });
    expect(runZin({ ...loopt, status: "wacht" })?.soort).toBe("bezig");
    expect(runZin({ ...loopt, status: "klaar" })).toBeNull();
    expect(runZin({ ...loopt, status: "mislukt", reden: "budget op" })?.tekst).toBe("Lex kon dit niet uitwerken: budget op");
    expect(runZin({ ...loopt, status: "mislukt" })?.tekst).toBe("Lex kon dit niet uitwerken.");
  });
});

describe("waarop het rust en wanneer het verouderd is", () => {
  it("rust op voorgestelde gevallen: wacht, of is overgenomen", () => {
    expect(opVoorstelId(voorstel({ op_voorstel: { id: "g1", status: "open" } }))).toBe("g1");
    expect(opVoorstelId(voorstel({ basis: { revisie: 1, voorstel_id: "g2" } }))).toBe("g2");
    expect(opVoorstelId(voorstel())).toBe("");
    expect(regelRustOp(voorstel({ op_voorstel: { id: "g1", status: "open" }, wacht_op_regel: true }))).toMatch(/^Rust op de voorgestelde gevallen\. Neem die eerst over/);
    expect(regelRustOp(voorstel({ op_voorstel: { id: "g1", status: "overgenomen" } }))).toMatch(/die je hebt overgenomen/);
    expect(regelRustOp(voorstel({ op_voorstel: { id: "g1", status: "afgewezen" }, verouderd: true }))).toBeNull();
    expect(regelRustOp(voorstel())).toBeNull();
  });

  it("de reden van verouderd", () => {
    expect(regelVerouderdReden(voorstel({ op_voorstel: { id: "g1", status: "afgewezen" } }))).toMatch(/niet, of anders, hebt overgenomen/);
    expect(regelVerouderdReden(voorstel())).toMatch(/^De uitleg veranderde nadat Lex/);
    expect(regelVerouderdReden(voorstel({ blok: "gevallen", actie: "regel" }))).toMatch(/^De gevallen veranderden nadat Lex/);
  });

  it("verouderdUit met de tekst van het blok", () => {
    const e = { status: 409, data: { fout: "voorstel_verouderd", toen: { gevallen: [] }, nu: { gevallen: [geval] },
      voorstel: { gevallen: [{ label: "A", uitkomst: [], voorwaarden: null }] } } };
    expect(verouderdUit(e, "v1", (x) => blokTekst("gevallen", x, keuzes))).toEqual({
      voorstelId: "v1", toen: "", nu: gevallenTekst([geval], keuzes), voorstel: "A: (geen uitkomst)" });
  });

  it("de 409 van 7a: toen en nu zijn gevallen (ook bij een voorbeeld op voorgestelde gevallen) of een tekst", () => {
    const vb = { voorbeeld: { waarden: [], uitvoer: "WAAR", toelichting: "" } };
    const e = { status: 409, data: { fout: "voorstel_verouderd", toen: [geval], nu: [], voorstel: vb } };
    expect(verouderdUit(e, "v2", (x) => verouderdTekst("voorbeelden", x, keuzes))).toEqual({
      voorstelId: "v2", toen: gevallenTekst([geval], keuzes), nu: "", voorstel: "(geen invoer) → WAAR" });
    const t = { status: 409, data: { fout: "voorstel_verouderd", toen: "oud", nu: "nieuw", voorstel: { tekst: "voorstel" } } };
    expect(verouderdUit(t, "v3", (x) => verouderdTekst("uitleg", x, keuzes))).toEqual({
      voorstelId: "v3", toen: "oud", nu: "nieuw", voorstel: "voorstel" });
  });

  it("toen uit basis: de tekst, de gevallen, of de voorgestelde gevallen waarop het rust", () => {
    expect(toenTekst(voorstel(), keuzes)).toBe("oude uitleg");
    expect(toenTekst(voorstel({ blok: "gevallen", actie: "regel", basis: { revisie: 1, gevallen: [geval] } }), keuzes))
      .toBe(gevallenTekst([geval], keuzes));
    const op = voorstel({ blok: "voorbeelden", actie: "voorbeelden", op_voorstel: { id: "g1", status: "aangepast" },
      basis: { revisie: 1, gevallen: [], op_gevallen: [geval] } });
    expect(toenTekst(op, keuzes)).toBe(gevallenTekst([geval], keuzes));
    expect(regelBeeld({ ...op, verouderd: true }, regel(), keuzes).nu).toBe(nuTekst(regel(), "gevallen", keuzes));
  });
});

describe("een voorbeeld: Lex naast code", () => {
  const vb = (uitvoer: string, voorspelling?: RegelKaartVoorstel["voorspelling"]) => voorstel({
    blok: "voorbeelden", actie: "voorbeelden", waarde: { voorbeeld: { waarden: [], uitvoer, toelichting: "" } }, voorspelling });

  it("gelijk, afwijkend, of niet te rekenen", () => {
    expect(voorbeeldVergelijking(vb("WAAR", { uitvoer: "WAAR", kan: true, reden: "" }))).toEqual({ lex: "WAAR", code: "WAAR", reden: "", wijktAf: false });
    expect(voorbeeldVergelijking(vb("ja", { uitvoer: "ONWAAR", kan: true, reden: "" }))?.wijktAf).toBe(true);
    expect(voorbeeldVergelijking(vb("100", { uitvoer: "", kan: false, reden: "Invoer zonder waardebereik." }))).toEqual({
      lex: "100", code: null, reden: "Invoer zonder waardebereik.", wijktAf: false });
    expect(voorbeeldVergelijking(vb("100"))).toEqual({ lex: "100", code: null, reden: "", wijktAf: false });
    expect(voorbeeldVergelijking(voorstel())).toBeNull();
  });
});

describe("het beeld voor de kaart", () => {
  it("uitleg: aan te passen, met toen, nu en de zinnen van de regel", () => {
    const b = regelBeeld(voorstel(), regel(), keuzes);
    expect(b).toMatchObject({ id: "v1", herkomst: "Geformuleerd door Lex", tekst: "Nieuwe uitleg.", aanpasbaar: true,
      aanpasLabel: "Aangepaste uitleg", toen: "oude uitleg", nu: "nu-uitleg", leeg: "geen uitleg", wacht: false,
      verouderd: false, rustOp: null, motivatie: "omdat", aandachtspunten: ["ONBEKEND_PUNT"] });
    expect(b.tochZin).toBe("“Toch overnemen” vervangt de uitleg die er nu staat door het voorstel.");
    expect(b.onbewaardZin).toMatch(/de bewaarde regel/);
    expect(b.geaccordeerdZin).toMatch(/^De regel is geaccordeerd/);
  });

  it("gevallen, bron en voorbeeld: niet aan te passen; toevoegen in plaats van vervangen", () => {
    const g = regelBeeld(voorstel({ blok: "gevallen", actie: "regel", waarde: { gevallen: [geval] }, basis: { revisie: 2 },
      wacht_op_regel: false }), regel(), keuzes);
    expect([g.aanpasbaar, g.herkomst, g.toen, g.leeg]).toEqual([false, "Opgesteld door Lex", "", "geen gevallen"]);
    expect(g.tochZin).toMatch(/vervangt de gevallen die er nu staan/);
    const v = regelBeeld(voorstel({ blok: "voorbeelden", actie: "voorbeelden", basis: { revisie: 2 }, wacht_op_regel: true,
      op_voorstel: { id: "g1", status: "open" }, waarde: { voorbeeld: { waarden: [], uitvoer: "WAAR", toelichting: "" } } }), regel(), keuzes);
    expect([v.aanpasbaar, v.herkomst, v.wacht, v.rustOp?.id]).toEqual([false, "Bedacht door Lex", true, "g1"]);
    expect(v.tochZin).toBe("“Toch overnemen” voegt het voorstel toe aan de voorbeelden.");
    expect(regelBeeld(voorstel({ blok: "interpretatie", actie: "interpretatie", waarde: {} }), regel(), keuzes).herkomst).toBe("Gevonden door Lex");
    expect(regelBeeld(voorstel({ blok: "toelichting", actie: "toelichting" }), regel(), keuzes).aanpasLabel).toBe("Aangepaste toelichting");
  });

  it("het beeld van een begripsvoorstel blijft zoals het was", () => {
    const v = {
      id: "d1", begrip_id: "b1", run_id: "r", actie: "scherper", veld: "definitie", volgorde: 0,
      basis: { revisie: 1, definitie: "oud", definitie_herkomst: null },
      waarde: { definitie: "nieuw", herkomst: "geformuleerd", fragmenten: [{ id: "f", tekst: "t" }], definitie_bron_iri: "",
        definitie_vindplaats: "", vindplaats_soort: "" },
      motivatie: "", aandacht: "groen", aandachtspunten: ["GEEN_VERBETERING"], door: { bron: "model", model: "m", promptversie: "p" },
      status: "open", reden: "", besloten_door: null, besloten_op: null, begrip_revisie: null, gemaakt: "",
    } as unknown as KaartVoorstel;
    expect(begripBeeld(v)).toMatchObject({ tekst: "nieuw", aanpasbaar: true, aanpasLabel: "Aangepaste definitie", aanpasRijen: 3,
      aanpasNotitie: { behalve: "nieuw" }, toen: "oud", nu: "", leeg: "geen definitie", fragmenten: [{ id: "f", tekst: "t" }],
      aandachtspunten: ["Lex vond geen scherpere definitie dan de huidige."] });
    expect(begripBeeld(v).oordeel).toBeUndefined();
  });
});
