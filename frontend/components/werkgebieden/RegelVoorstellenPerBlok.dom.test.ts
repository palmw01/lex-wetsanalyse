// @vitest-environment happy-dom
//
// Lex werkt een regel uit (ADR-021 bijlage B): de voorstellen per blok op dezelfde kaart als bij een begrip. Wat hier
// vastligt: bij gevallen de zin en de poort, bij een voorbeeld de voorspelling van code naast de uitvoer van Lex, *Aanpassen*
// alleen bij uitleg en toelichting, een voorstel dat op de gevallen wacht, en een verouderd voorstel dat toen, nu en
// voorstel toont en pas met *Toch overnemen* bewust vervangt.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Regel, TermKeuze } from "@/lib/regels";
import type { RegelKaartVoorstel } from "@/lib/types";
import type { RegelStand } from "@/lib/useRegel";

import { RegelVanLex } from "./RegelVoorstellenPerBlok";

afterEach(() => cleanup());

const keuzes: TermKeuze[] = [{ soort: "begrip", begrip_id: "b-in", naam: "inkomen" }];
const regel = (over: Partial<Regel> = {}) => ({
  id: "r1", werkgebied_id: "wg1", revisie: 3, status: "concept",
  inhoud: { gevallen: [{ label: "", uitkomst: [], voorwaarden: null }], uitleg: "Wat er nu staat.", toelichting: "", voorbeelden: [] },
  relaties: { uitvoer: null, invoer: [], parameters: [], afgeleid_door: [], invoer_van: [] }, ...over,
}) as unknown as Regel;
const voorstel = (over: Partial<RegelKaartVoorstel> = {}): RegelKaartVoorstel => ({
  id: "v1", regel_id: "r1", run_id: "run1", actie: "uitleg", blok: "uitleg", volgorde: 0, basis: { revisie: 3, gevallen: [], tekst: "Wat er nu staat." },
  waarde: { tekst: "De regel bepaalt de toeslag." }, motivatie: "", aandacht: "groen", aandachtspunten: [], status: "open",
  reden: "", besloten_door: null, besloten_op: null, regel_revisie: null, gemaakt: "2026-12-18T10:00:00Z", ...over,
});
function stand(voorstellen: RegelKaartVoorstel[], over: Partial<RegelStand> = {}) {
  return {
    alleenLezen: false, voorstellen, lex: { voorstellen }, verouderd: null,
    overnemen: vi.fn().mockResolvedValue(true), afwijzen: vi.fn().mockResolvedValue(true), ...over,
  } as unknown as RegelStand & { overnemen: ReturnType<typeof vi.fn>; afwijzen: ReturnType<typeof vi.fn> };
}
const toon = (s: RegelStand, blok: RegelKaartVoorstel["blok"], r = regel(), onbewaard = false) =>
  render(h(RegelVanLex, { stand: s, regel: r, blok, onbewaard, keuzes }));

describe("de voorstellen onder een blok van de regel", () => {
  it("uitleg: overnemen, aanpassen en afwijzen", async () => {
    const s = stand([voorstel()]);
    toon(s, "uitleg");
    expect(screen.getByLabelText("Voorstellen van Lex bij de uitleg")).toBeTruthy();
    expect(screen.getByText("De regel bepaalt de toeslag.")).toBeTruthy();
    fireEvent.click(screen.getByText("Overnemen"));
    await waitFor(() => expect(s.overnemen).toHaveBeenCalledWith(expect.objectContaining({ id: "v1" }), {}));
    fireEvent.click(screen.getByText("Aanpassen"));
    fireEvent.change(screen.getByLabelText("Aangepaste uitleg"), { target: { value: "Eigen uitleg." } });
    fireEvent.click(screen.getByText("Aangepast overnemen"));
    await waitFor(() => expect(s.overnemen).toHaveBeenLastCalledWith(expect.objectContaining({ id: "v1" }), { aanpassing: "Eigen uitleg." }));
    fireEvent.click(screen.getByText("Afwijzen"));
    fireEvent.change(screen.getByLabelText("Reden van afwijzen"), { target: { value: "te lang" } });
    fireEvent.click(screen.getAllByText("Afwijzen")[0]);
    await waitFor(() => expect(s.afwijzen).toHaveBeenCalledWith(expect.objectContaining({ id: "v1" }), "te lang"));
  });

  it("gevallen: de zin van de api en de poort, zonder aanpassen", () => {
    toon(stand([voorstel({ actie: "regel", blok: "gevallen", waarde: { gevallen: [] },
      regeltekst: { tekst: "De toeslag is waar indien …", markdown: "De **toeslag** is waar indien …" },
      poort: { mag: false, redenen: [{ code: "waardebereik_ontbreekt", melding: "inkomen heeft nog geen waardebereik." }] } })]), "gevallen");
    expect(document.querySelector("[data-voorstel-regeltekst]")?.textContent).toContain("is waar indien");
    expect(screen.getByText("inkomen heeft nog geen waardebereik.")).toBeTruthy();
    expect(screen.getByText("Opgesteld door Lex")).toBeTruthy();
    expect(screen.queryByText("Aanpassen")).toBeNull();
  });

  it("een voorbeeld: de voorspelling van code naast de uitvoer van Lex, en een verschil valt op", () => {
    toon(stand([voorstel({ actie: "voorbeelden", blok: "voorbeelden",
      waarde: { voorbeeld: { waarden: [{ begrip_id: "b-in", waarde: "200" }], uitvoer: "WAAR", toelichting: "net erboven" } },
      voorspelling: { uitvoer: "ONWAAR", kan: true, reden: "" }, aandacht: "geel" })]), "voorbeelden");
    expect(document.querySelector("[data-uitvoer-lex]")?.textContent).toBe("WAAR");
    expect(document.querySelector("[data-voorspelling-code]")?.textContent).toBe("ONWAAR");
    expect(document.querySelector("[data-voorspelling-wijkt-af]")).toBeTruthy();
    expect(screen.getByText("inkomen")).toBeTruthy();
    expect(screen.getByText("net erboven")).toBeTruthy();
    expect(screen.queryByText("Aanpassen")).toBeNull();
  });

  it("een voorstel dat op de voorgestelde gevallen wacht, neemt niets over", () => {
    toon(stand([voorstel({ op_voorstel: { id: "g1", status: "open" }, wacht_op_regel: true })]), "uitleg");
    expect(document.querySelector('[data-rust-op="g1"]')?.textContent).toMatch(/Neem die eerst over/);
    expect((screen.getByText("Overnemen") as HTMLButtonElement).disabled).toBe(true);
  });

  it("verouderd (409): toen, nu en voorstel, en *Toch overnemen* stuurt nu_gezien mee", async () => {
    const s = stand([voorstel()], { verouderd: { voorstelId: "v1", toen: "Eerste uitleg.", nu: "Andere uitleg.", voorstel: "x" } });
    toon(s, "uitleg");
    const verg = screen.getByLabelText("Vergelijking");
    expect(verg.textContent).toContain("Eerste uitleg.");
    expect(verg.textContent).toContain("Andere uitleg.");
    expect(verg.textContent).toMatch(/De uitleg veranderde/);
    expect(screen.getByText("“Toch overnemen” vervangt de uitleg die er nu staat door het voorstel.")).toBeTruthy();
    fireEvent.click(screen.getByText("Toch overnemen"));
    await waitFor(() => expect(s.overnemen).toHaveBeenCalledWith(expect.objectContaining({ id: "v1" }), { nu_gezien: "Andere uitleg." }));
  });

  it("een lopende run en een mislukte run staan onder het blok; een opname of vervangen regel toont niets", () => {
    const s = stand([], { lex: { voorstellen: [], runs: { uitleg: { id: "a", actie: "uitleg", status: "loopt" },
      toelichting: { id: "b", actie: "toelichting", status: "mislukt", reden: "budget op" } } } } as Partial<RegelStand>);
    toon(s, "uitleg");
    expect(document.querySelector('[data-lex-run="bezig"]')?.textContent).toContain("Lex werkt dit uit");
    cleanup();
    toon(s, "toelichting");
    expect(document.querySelector('[data-lex-run="mislukt"]')?.textContent).toContain("budget op");
    cleanup();
    toon(s, "gevallen");
    expect(screen.queryByLabelText(/Voorstellen van Lex/)).toBeNull();
    toon(stand([voorstel()], { alleenLezen: true }), "uitleg");
    toon(stand([voorstel()]), "uitleg", regel({ status: "vervangen" } as Partial<Regel>));
    expect(screen.queryByLabelText(/Voorstellen van Lex/)).toBeNull();
  });

  it("onbewaard of geaccordeerd: de kaart zegt het", () => {
    toon(stand([voorstel()]), "uitleg", regel(), true);
    expect(screen.getByText("Sla eerst je wijzigingen op; overnemen werkt op de bewaarde regel.")).toBeTruthy();
    expect((screen.getByText("Overnemen") as HTMLButtonElement).disabled).toBe(true);
    cleanup();
    toon(stand([voorstel()]), "uitleg", regel({ status: "geaccordeerd" } as Partial<Regel>));
    expect(screen.getByText("De regel is geaccordeerd; overnemen maakt hem weer een concept.")).toBeTruthy();
  });
});
