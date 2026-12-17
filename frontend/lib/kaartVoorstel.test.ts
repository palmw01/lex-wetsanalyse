import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import {
  AANDACHTSPUNT_LEX, aandachtTekst, definitieDoor, duidingTekst, duidingZin, herkomstLabel, onderbouwingKop, onderzoekTekst,
  isInterpretatie, isWaardebereik, openPerVeld, voorstelTekst, rustOp, verouderdReden, verouderdUit,
  voorbeeldTekst,
} from "./kaartVoorstel";
import { revisieZin } from "./begrippen";
import type { Begrip, DefinitieOnderbouwing, KaartVoorstel } from "./types";

const inhoud = (over: Partial<Begrip["inhoud"]> = {}): Begrip["inhoud"] => ({
  naam: "belastingaanslag", alternatieve_termen: [], context: "",
  definitie: "", definitie_herkomst: null, uitleg: "", voorbeelden: [],
  ...over,
});
const voorstel = (over: Partial<KaartVoorstel> = {}): KaartVoorstel => ({
  id: "v1", begrip_id: "b1", run_id: "r1", actie: "scherper", veld: "definitie", volgorde: 0,
  basis: { revisie: 1, definitie: "", definitie_herkomst: null },
  waarde: { definitie: "x", herkomst: "geformuleerd", fragmenten: [], definitie_bron_iri: "", definitie_vindplaats: "", vindplaats_soort: "" },
  motivatie: "", aandacht: "geel", aandachtspunten: [], door: { bron: "model", model: "m", promptversie: "p" },
  status: "open", reden: "", besloten_door: null, besloten_op: null, begrip_revisie: null, gemaakt: "2026-10-16T10:00:00Z",
  ...over,
});

it("de aandachtspunten volgen graph-qa kaartacties.TEKST, code voor code en woord voor woord", () => {
  const bron = readFileSync(resolve(__dirname, "../../tools/graph-qa/agent/begrippen_pipeline/kaartacties.py"), "utf8");
  const tabel = bron.slice(bron.indexOf("TEKST: dict"), bron.indexOf("}\n", bron.indexOf("TEKST: dict")));
  // Een Python-string mag over regels doorlopen ("…" "…"): de stukken samen zijn de tekst.
  const daar = Object.fromEntries([...tabel.matchAll(/"([A-Z0-9_]+)":\s*((?:"[^"]*"\s*)+),/g)]
    .map((m) => [m[1], [...m[2].matchAll(/"([^"]*)"/g)].map((x) => x[1]).join("")]));
  expect(AANDACHTSPUNT_LEX).toEqual(daar);
  expect(aandachtTekst("DOOR_LEX_GEFORMULEERD")).toMatch(/door Lex geformuleerd/);
  expect(aandachtTekst("ONBEKEND")).toBe("ONBEKEND");
});

describe("herkomstLabel", () => {
  it("noemt de vindplaats en waar die staat", () => {
    const v = voorstel({ actie: "brondefinitie", waarde: { definitie: "d", herkomst: "letterlijk", fragmenten: [],
      definitie_bron_iri: "urn:x", definitie_vindplaats: "Artikel 2 – AWR", vindplaats_soort: "definitieverwijzing" } });
    expect(herkomstLabel(v)).toBe("Letterlijk uit Artikel 2 – AWR (in een regeling waarnaar het werkgebied verwijst)");
    expect(herkomstLabel(voorstel())).toBe("Geformuleerd door Lex");
    expect(herkomstLabel(voorstel({ veld: "voorbeelden", waarde: { tekst: "t", fragmenten: [], oordeel: "wel" } }))).toBe("Bedacht door Lex");
  });
});

it("openPerVeld laat besloten voorstellen weg", () => {
  const p = openPerVeld([voorstel(), voorstel({ id: "v2", status: "afgewezen" }), voorstel({ id: "v3", veld: "uitleg" })]);
  expect([p.definitie.map((v) => v.id), p.uitleg.map((v) => v.id), p.voorbeelden]).toEqual([["v1"], ["v3"], []]);
});

it("definitieDoor zegt wie de definitie voorstelde", () => {
  expect(definitieDoor(inhoud({ definitie: "d", definitie_door: "lex" }))).toBe("Van Lex overgenomen");
  expect(definitieDoor(inhoud({ definitie: "d", definitie_door: "analist" }))).toBe("Door de analist");
  expect(definitieDoor(inhoud({ definitie: "d" }))).toBe("");
  expect(definitieDoor(inhoud({ definitie_door: "lex" }))).toBe("");
});

it("verouderdUit leest de 409 met toen, nu en voorstel", () => {
  const e = { status: 409, detail: "x", data: { fout: "voorstel_verouderd", toen: { definitie: "" }, nu: { definitie: "eigen" },
    voorstel: { definitie: "van Lex" } } };
  expect(verouderdUit(e, "v1")).toEqual({ voorstelId: "v1", toen: "", nu: "eigen", voorstel: "van Lex" });
  expect(verouderdUit({ status: 409, data: { fout: "al_besloten" } }, "v1")).toBeNull();
});

it("de historie noemt een overgenomen voorstel van Lex", () => {
  expect(revisieZin({ actie: "voorstel-overgenomen", detail: { veld: "definitie", aangepast: false } })).toBe("Overgenomen van Lex: definitie");
  expect(revisieZin({ actie: "voorstel-overgenomen", detail: { veld: "voorbeelden", aangepast: true } })).toBe("Aangepast overgenomen van Lex: voorbeelden");
});

describe("het betekenisonderzoek bij een voorstel (spoor M)", () => {
  it("noemt de onderzochte context, wat ontbreekt en de open vragen", () => {
    const v = voorstel({ door: { bron: "model", model: "m", promptversie: "p",
      onderzoek: { onderzocht: 7, ontbrekend: ["budget: 3"], vragen: 1 } } });
    expect(onderzoekTekst(v)).toBe("Onderzochte context: 7 bepalingen; ontbreekt: budget: 3; 1 open betekenisvraag");
    expect(onderzoekTekst(voorstel())).toBeNull();
  });
  it("toont de duiding van een definitie en de soort van een voorbeeld", () => {
    const d = voorstel({ waarde: { definitie: "d", herkomst: "geformuleerd", fragmenten: [], definitie_bron_iri: "",
      definitie_vindplaats: "", vindplaats_soort: "",
      duiding: { soort: "toepassingsgeval", bereik: "specifiek", voorkeursterm: "herziening naar een positief bedrag", ontbreekt: "" } } });
    expect(duidingTekst(d)).toBe("Lex duidt dit als een toepassingsgeval (specifiek); voorgestelde naam: herziening naar een positief bedrag");
    const vb = voorstel({ veld: "voorbeelden", actie: "voorbeelden", waarde: { tekst: "t", fragmenten: [], oordeel: "niet",
      soort_voorbeeld: "tegenvoorbeeld", toetst: "begrip", kenmerk: "een voorlopige aanslag" } });
    expect(voorbeeldTekst(vb)).toBe("Tegenvoorbeeld · toetst het begrip · kenmerk: een voorlopige aanslag");
    expect(voorbeeldTekst(d)).toBeNull();
  });
});


describe("de onderbouwing onder een overgenomen definitie (spoor M)", () => {
  const frag = (n: number) => ({ bron_iri: `urn:bwb:BWBR0002320:artikel:30fb:lid:${n}`, start: 0, eind: 4, tekst: `lid ${n}`,
    rol: "ondersteunend" });
  const o = (extra: Partial<DefinitieOnderbouwing>): DefinitieOnderbouwing => ({
    herkomst: "samengesteld", definitie_bron_iri: "", definitie_vindplaats: "", fragmenten: [frag(1)], duiding: null,
    onderzoek_id: "O1", ...extra });

  it("noemt de fragmenten en waar de definitie vandaan kwam", () => {
    expect(onderbouwingKop(o({ voorstel_id: "v1" }))).toBe("Rust op 1 fragment uit de bron – via een voorstel van Lex");
    expect(onderbouwingKop(o({ fragmenten: [frag(1), frag(2)], groep_id: "G1", run_id: "r" })))
      .toBe("Rust op 2 fragmenten uit de bron – via een betekenisgroep");
  });

  it("noemt bij een letterlijke definitie de vindplaats", () => {
    expect(onderbouwingKop(o({ herkomst: "letterlijk", fragmenten: [], definitie_vindplaats: "Artikel 2, lid 1",
      definitie_bron_iri: "urn:bwb:B:artikel:2:lid:1", groep_id: "G1" })))
      .toBe("Letterlijk uit Artikel 2, lid 1 – via een betekenisgroep");
  });

  it("zegt de duiding zoals bij het voorstel", () => {
    expect(duidingZin({ soort: "begrip", bereik: "algemeen", voorkeursterm: "", ontbreekt: "" }))
      .toBe("Lex duidt dit als een begrip (algemeen)");
  });
});

describe("een voorstel op de voorgestelde definitie (B-6)", () => {
  const uitleg = (over: Partial<KaartVoorstel> = {}) => voorstel({
    actie: "uitleg", veld: "uitleg", waarde: { tekst: "Alfa komt eerst.", fragmenten: [] },
    basis: { revisie: 1, definitie: "de eerste", definitie_herkomst: "letterlijk", voorstel_id: "d1" }, ...over });

  it("zegt dat het op de voorgestelde definitie rust zolang die open staat", () => {
    expect(rustOp(uitleg({ wacht_op_definitie: true, verouderd: false }))).toMatch(/^Rust op de voorgestelde definitie\. Neem die eerst over/);
    expect(rustOp(uitleg({ wacht_op_definitie: false, verouderd: false }))).toMatch(/die je hebt overgenomen/);
  });

  it("verouderd: geen rust-zin maar de reden, en op de bewaarde definitie niets", () => {
    expect(rustOp(uitleg({ verouderd: true }))).toBeNull();
    expect(verouderdReden(uitleg({ verouderd: true }))).toMatch(/niet, of anders, hebt overgenomen/);
    expect(rustOp(voorstel())).toBeNull();
    expect(rustOp(uitleg({ basis: { revisie: 1, definitie: "x", definitie_herkomst: null } }))).toBeNull();
    expect(verouderdReden(voorstel())).toMatch(/^De definitie veranderde/);
  });

  it("verouderdUit leest bij een tekstvoorstel de tekst", () => {
    const e = { status: 409, data: { fout: "voorstel_verouderd", toen: { definitie: "de eerste" }, nu: { definitie: "anders" },
      voorstel: { tekst: "Alfa komt eerst." } } };
    expect(verouderdUit(e, "v1")).toEqual({ voorstelId: "v1", toen: "de eerste", nu: "anders", voorstel: "Alfa komt eerst." });
  });
});

describe("een interpretatiebron van Lex (G12)", () => {
  const bron = voorstel({ id: "v9", actie: "interpretatie", veld: "interpretatie",
    waarde: { bron: { soort: "jurisprudentie", vindplaats: "ECLI:NL:HR:2020:1", duiding: "telt mee", instantie: "HR",
      onherroepelijk: "ja" }, passage: "De Hoge Raad oordeelt dat het meetelt." } });

  it("heet gevonden door Lex, de tekst is de duiding en het staat bij het eigen veld", () => {
    expect(isInterpretatie(bron)).toBe(true);
    expect(herkomstLabel(bron)).toBe("Gevonden door Lex");
    expect(voorstelTekst(bron)).toBe("telt mee");
    expect(voorstelTekst(voorstel({ ...bron, waarde: { bron: { soort: "beleid", vindplaats: "x" }, passage: "p" } }))).toBe("");
    expect(openPerVeld([bron, voorstel()]).interpretatie.map((v) => v.id)).toEqual(["v9"]);
  });
});

describe("een waardebereik van Lex (vraag gebruiker 17 dec 2026)", () => {
  const wb = voorstel({ id: "w1", actie: "waardebereik", veld: "waardebereik",
    waarde: { waardebereik: { soort: "duur", eenheid: "weken", minimum: "zes" }, fragmenten: [] } });

  it("toont het bereik in één regel en staat bij het eigen veld", () => {
    expect(isWaardebereik(wb)).toBe(true);
    expect(isWaardebereik(voorstel())).toBe(false);
    expect(herkomstLabel(wb)).toBe("Voorgesteld door Lex");
    expect(voorstelTekst(wb)).toBe("duur in weken, vanaf zes");
    expect(openPerVeld([wb, voorstel()]).waardebereik.map((v) => v.id)).toEqual(["w1"]);
  });
});
