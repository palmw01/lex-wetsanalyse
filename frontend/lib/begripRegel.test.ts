import { describe, expect, it } from "vitest";

import { begripRegel, dekkingPerElement } from "./begripRegel";
import type { Dekking, DekkingElement } from "./types";

const el = (extra: Partial<DekkingElement> = {}): DekkingElement => ({ element_id: "e", tekst: "de ontvanger",
  klasse: "Rechtssubject", rol: "analyseren", stand: "te_verwerken", begrippen: [], buiten_behandeling: null,
  nieuw_sinds_run: false, ...extra });
const KADER = "/werkgebieden/wg/artefacten/begrippen";
const MARKERINGEN = `${KADER}?deel=markeringen`;

describe("begripRegel (A5)", () => {
  it("noemt het begrip met een link naar zijn pagina, elk begrip één keer", () => {
    expect(begripRegel("wg", el({ stand: "gekoppeld", begrippen: [
      { begrip_id: "b1", naam: "Ontvanger", rol: "duiding" }, { begrip_id: "b1", naam: "Ontvanger", rol: "definitie" },
      { begrip_id: "b2", naam: "Termijn", rol: "waarde" },
    ] }))).toEqual({ soort: "begrip", begrippen: [
      { naam: "Ontvanger", href: "/werkgebieden/wg/begrippen/b1", waarde: false },
      { naam: "Termijn", href: "/werkgebieden/wg/begrippen/b2", waarde: true },
    ] });
  });

  it("een contextkoppeling is geen begrip; waarde alleen als elke rol van het begrip waarde is", () => {
    expect(begripRegel("wg", el({ stand: "gekoppeld", begrippen: [{ begrip_id: "b1", naam: "Ontvanger", rol: "context" }] })))
      .toEqual({ soort: "nog", href: MARKERINGEN });
    expect(begripRegel("wg", el({ stand: "gekoppeld", begrippen: [
      { begrip_id: "b2", naam: "Termijn", rol: "waarde" }, { begrip_id: "b2", naam: "Termijn", rol: "duiding" },
    ] }))).toEqual({ soort: "begrip", begrippen: [{ naam: "Termijn", href: "/werkgebieden/wg/begrippen/b2", waarde: false }] });
  });

  it("geen begrip met de reden, bij de drager, in een voorstel of nog zonder begrip: naar het kader", () => {
    const reden = { reden: "Alleen een voorzetsel.", door: "j", op: "2026-12-10" };
    expect(begripRegel("wg", el({ stand: "buiten_behandeling", buiten_behandeling: reden })))
      .toEqual({ soort: "geen", reden: "Alleen een voorzetsel.", href: MARKERINGEN });
    expect(begripRegel("wg", el({ stand: "bij_drager" }))).toEqual({ soort: "drager", href: MARKERINGEN });
    expect(begripRegel("wg", el({ stand: "voorstel" }))).toEqual({ soort: "voorstel", href: KADER });
    expect(begripRegel("wg", el())).toEqual({ soort: "nog", href: MARKERINGEN });
    expect(begripRegel("wg", el({ stand: "gekoppeld" }))).toEqual({ soort: "nog", href: MARKERINGEN });
  });

  it("buiten het werkgebied geen regel", () => {
    expect(begripRegel("wg", undefined)).toBeNull();
    const d = { elementen: [el()] } as unknown as Dekking;
    expect([...dekkingPerElement(d).keys()]).toEqual(["e"]);
    expect(dekkingPerElement(null).size).toBe(0);
  });
});
