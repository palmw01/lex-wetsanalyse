// @vitest-environment happy-dom
//
// De aanklikbare regelzin (18 dec 2026): de delen van de api als tekst, begrip (`BegripVerwijzing`), woord en waarde; de
// voorwaarden als geneste lijst; bij meer gevallen het label als kop; zonder `zinnen` de markdown.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RegelBegrip, RegelTekst, Zin, ZinDeel } from "@/lib/regelZin";

import { BegripVerwijzing } from "./BegripVerwijzing";
import { RegelZin } from "./RegelZin";

afterEach(cleanup);

const t = (tekst: string): ZinDeel => ({ soort: "tekst", tekst });
const b = (begrip_id: string, naam: string, rol: "uitvoer" | "invoer" | "onderwerp" = "invoer"): ZinDeel => ({ soort: "begrip", begrip_id, naam, rol });
const zin = (niveau: 0 | 1 | 2, ...delen: ZinDeel[]): Zin => ({ niveau, delen });

const begrippen: Record<string, RegelBegrip> = {
  inv: { id: "inv", naam: "invorderbaarheid", status: "geaccordeerd", waardebereik: { soort: "datum" } },
  dag: { id: "dag", naam: "dagtekening", status: "concept", afgeleid_door: [{ id: "r2", naam: "bepalen dagtekening" }] },
};

const enkel: RegelTekst = {
  tekst: "De invorderbaarheid moet berekend worden als 6 weken na dagtekening.",
  markdown: "De _invorderbaarheid_ moet berekend worden als 6 weken **na** _dagtekening_.",
  gevallen: [{
    label: "", tekst: "",
    zinnen: [zin(0, t("De "), b("inv", "invorderbaarheid", "uitvoer"), t(" moet berekend worden als "),
      { soort: "waarde", waarde: "6 weken" }, t(" "), { soort: "woord", code: "na", label: "na" }, t(" "), b("dag", "dagtekening"), t("."))],
  }],
};

describe("RegelZin", () => {
  it("tekent elk soort deel: begrip als verwijzing, woord vet, waarde in monospace", () => {
    const { container } = render(h(RegelZin, { werkgebiedId: "wg1", regeltekst: enkel, begrippen, regelId: "r1" }));
    expect(container.querySelector("[data-regelzin]")?.getAttribute("data-regelzin")).toBe("delen");
    const inv = screen.getByRole("link", { name: "invorderbaarheid" });
    expect(inv.getAttribute("href")).toBe("/werkgebieden/wg1/begrippen/inv");
    expect(inv.className).toContain("text-lint");
    expect(inv.getAttribute("title")).toContain("Waardebereik: datum");
    expect(container.querySelector("[data-zin-deel=woord]")?.tagName).toBe("STRONG");
    expect(container.querySelector("[data-zin-deel=waarde]")?.className).toContain("font-mono");
    expect(container.querySelector("[data-zin-niveau='0']")?.textContent).toBe(enkel.tekst.replace(/\.$/, " (concept)."));
  });

  it("een conceptbegrip heeft een stippellijn, 'concept' voor de schermlezer en een pijltje naar de regel die het afleidt", () => {
    render(h(RegelZin, { werkgebiedId: "wg1", regeltekst: enkel, begrippen, regelId: "r1" }));
    const dag = screen.getByRole("link", { name: "dagtekening (concept)" });
    expect(dag.className).toContain("decoration-dotted");
    expect(dag.getAttribute("data-begrip-vast")).toBe("nee");
    expect(dag.getAttribute("title")).toContain("Afgeleid door bepalen dagtekening");
    const pijl = screen.getByRole("link", { name: "Regel die dagtekening afleidt: bepalen dagtekening" });
    expect(pijl.getAttribute("href")).toBe("/werkgebieden/wg1/regels/r2");
    const inv = screen.getByRole("link", { name: "invorderbaarheid" });
    expect(inv.className).not.toContain("decoration-dotted");
  });

  it("de voorwaarden zijn een geneste lijst, en bij meer gevallen staat het label als kop", () => {
    const rt: RegelTekst = {
      tekst: "", markdown: "",
      gevallen: [
        { label: "laag", tekst: "", zinnen: [
          zin(0, t("Het tarief is "), { soort: "waarde", waarde: "9%" }, t(" indien aan alle volgende voorwaarden is voldaan:")),
          zin(1, b("inv", "invorderbaarheid"), t(" is bekend")),
          zin(1, t("aan één van de volgende voorwaarden is voldaan:")),
          zin(2, t("niet: "), b("dag", "dagtekening"), t(" is leeg")),
          zin(2, t("x")),
        ] },
        { label: "", tekst: "", zinnen: [zin(0, t("Anders is het tarief 21%."))] },
      ],
    };
    const { container } = render(h(RegelZin, { werkgebiedId: "wg1", regeltekst: rt, begrippen }));
    expect([...container.querySelectorAll("[data-regelzin-kop]")].map((k) => k.textContent)).toEqual(["laag", "Geval 2"]);
    const buiten = container.querySelector("[data-zin-lijst='1']")!;
    expect(buiten.children).toHaveLength(2);
    const binnen = buiten.querySelector("[data-zin-lijst='2']")!;
    expect(binnen.children).toHaveLength(2);
    expect(binnen.parentElement?.textContent?.startsWith("aan één van de volgende voorwaarden is voldaan:")).toBe(true);
    expect(binnen.textContent).toContain("niet: dagtekening");
  });

  it("valt terug op de markdown als een geval geen zinnen heeft", () => {
    const oud: RegelTekst = { tekst: "De x is y.", markdown: "De _x_ is **y**.", gevallen: [{ label: "", tekst: "De x is y." }] };
    const { container } = render(h(RegelZin, { werkgebiedId: "wg1", regeltekst: oud }));
    expect(container.querySelector("[data-regelzin]")?.getAttribute("data-regelzin")).toBe("markdown");
    expect(container.querySelector("em")?.textContent).toBe("x");
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("naast het gesprek opent een begrip in hetzelfde paneel (knop in plaats van link)", () => {
    const onKies = vi.fn();
    render(h(RegelZin, { werkgebiedId: "wg1", regeltekst: enkel, begrippen, onKiesBegrip: onKies }));
    fireEvent.click(screen.getByRole("button", { name: "invorderbaarheid" }));
    expect(onKies).toHaveBeenCalledWith("inv");
  });
});

describe("BegripVerwijzing", () => {
  it("zonder status zegt hij niets over vaststaan, en zonder iets te melden heeft hij geen tooltip", () => {
    render(h(BegripVerwijzing, { werkgebiedId: "wg1", begrip: { id: "a", naam: "aanslag" } }));
    const a = screen.getByRole("link", { name: "aanslag" });
    expect(a.getAttribute("data-begrip-vast")).toBe("ja");
    expect(a.getAttribute("title")).toBeNull();
  });
});
