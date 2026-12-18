import { describe, expect, it } from "vitest";

import { begripStaatVast, begripStaatWoord, begripTooltip } from "@/lib/begripVerwijzing";
import { begrippenVia, regelBegrip, type Regel } from "@/lib/regels";
import { gevalKop, heeftZinnen, zinBoom, zinTekst, type Zin } from "@/lib/regelZin";

const zin = (niveau: 0 | 1 | 2, tekst: string): Zin => ({ niveau, delen: [{ soort: "tekst", tekst }] });
const vorm = (boom: ReturnType<typeof zinBoom>): unknown =>
  boom.map((k) => [k.zin ? zinTekst(k.zin.delen) : null, vorm(k.kinderen)]);

describe("de regelzin in delen", () => {
  it("heeftZinnen: alleen als elk geval zinnen heeft", () => {
    expect(heeftZinnen({ gevallen: [{ label: "", tekst: "", zinnen: [zin(0, "a")] }] })).toBe(true);
    expect(heeftZinnen({ gevallen: [{ label: "", tekst: "", zinnen: [zin(0, "a")] }, { label: "", tekst: "" }] })).toBe(false);
    expect(heeftZinnen({ gevallen: [] })).toBe(false);
    expect(heeftZinnen(undefined)).toBe(false);
  });

  it("zinBoom hangt voorwaarden onder de hoofdzin en groepsvoorwaarden onder de laatste voorwaarde", () => {
    expect(vorm(zinBoom([zin(0, "h"), zin(1, "a"), zin(1, "g"), zin(2, "g1"), zin(2, "g2"), zin(0, "h2")])))
      .toEqual([["h", [["a", []], ["g", [["g1", []], ["g2", []]]]]], ["h2", []]]);
  });

  it("zinBoom laat geen zin vallen zonder ouder", () => {
    expect(vorm(zinBoom([zin(2, "x"), zin(1, "y")]))).toEqual([[null, [[null, [["x", []]]], ["y", []]]]]);
  });

  it("zinTekst plakt de delen aan elkaar zoals de api de regel van de tekst maakt", () => {
    expect(zinTekst([{ soort: "tekst", tekst: "De " }, { soort: "begrip", begrip_id: "b", naam: "termijn", rol: "uitvoer" },
      { soort: "tekst", tekst: " is " }, { soort: "woord", code: "na", label: "na" }, { soort: "tekst", tekst: " " },
      { soort: "waarde", waarde: "6" }])).toBe("De termijn is na 6");
  });

  it("gevalKop: alleen bij meer gevallen, het label of Geval n", () => {
    expect(gevalKop({ label: "laag" }, 1, 1)).toBe("");
    expect(gevalKop({ label: "laag" }, 1, 2)).toBe("laag");
    expect(gevalKop({ label: " " }, 2, 2)).toBe("Geval 2");
  });
});

describe("BegripVerwijzing (rekenkern)", () => {
  it("vaststaan en het woord voor de schermlezer", () => {
    expect([undefined, "geaccordeerd", "gevalideerd", "geaccordeerd_als_beleidsregel"].map(begripStaatVast)).toEqual([true, true, true, true]);
    expect(["concept", "te_doen", "vervangen", "afgewezen"].map(begripStaatWoord)).toEqual(["concept", "concept", "vervangen", "afgewezen"]);
  });

  it("de tooltip: definitie, waardebereik, status en afgeleid door, zonder de regel zelf", () => {
    const t = begripTooltip({ id: "b", naam: "termijn", status: "concept", definitie: "De termijn.", waardebereik: { soort: "duur", eenheid: "dagen" },
      afgeleid_door: [{ id: "r1", naam: "zelf" }, { id: "r2", naam: "bepalen termijn" }] }, "r1");
    expect(t.split("\n")).toEqual(["De termijn.", expect.stringMatching(/^Waardebereik: duur/), "Nog niet geaccordeerd", "Afgeleid door bepalen termijn"]);
    expect(begripTooltip({ id: "b", naam: "x" })).toBe("");
  });
});

describe("begrippen van een regel", () => {
  const regel = {
    relaties: { uitvoer: { id: "u", naam: "uitvoer", status: "concept" }, invoer: [{ id: "a", naam: "a-kort", status: "concept" }], parameters: [] },
    begrippen: {
      u: { id: "u", naam: "uitvoer", afgeleid_door: [{ id: "r9", naam: "andere" }] },
      a: { id: "a", naam: "a-rijk", status: "geaccordeerd", afgeleid_door: [{ id: "r2", naam: "bepalen a" }] },
    },
  } as unknown as Regel;

  it("regelBegrip voegt relaties en begrippen samen; onbekend wordt het id", () => {
    expect(regelBegrip(regel, "a")).toMatchObject({ id: "a", naam: "a-rijk", status: "geaccordeerd" });
    expect(regelBegrip(regel, "zz")).toEqual({ id: "zz", naam: "zz" });
  });

  it("begrippenVia: de gebruikte begrippen die de andere regel afleidt, nooit de eigen uitvoer", () => {
    expect(begrippenVia(regel, "r2").map((b) => b.id)).toEqual(["a"]);
    expect(begrippenVia(regel, "r9")).toEqual([]);
    expect(begrippenVia({ relaties: regel.relaties }, "r2")).toEqual([]);
  });
});
