// @vitest-environment happy-dom
//
// De knoppen van een relatie op de reviewkaart staan in één rij gelijke delen (`KnopHelften`), ook *Wissen* van een eigen
// relatie; niet los rechtsboven (melding gebruiker 17 dec 2026).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { NodeRelatie, NodeWeergave } from "@/lib/annotatieNode";

import { RelatieBlok, type RelatieBediening } from "./Relaties";

const ep = (id: string) => ({ soort: "element" as const, id, bestaat: true, tekst: id });
const rel = (extra: Partial<NodeRelatie> = {}): NodeRelatie => ({
  id: "R1", type: "plichthebbende", leesvorm: "is plichthebbende van", lifecycle: "voorgesteld", herkomst: "mens",
  aangemaakt_door: "jan", laag_id: "L1", veranderd: false, van: ep("subject"), naar: ep("betrekking"), ...extra,
});
const view = (r: NodeRelatie): NodeWeergave => ({
  schema_versie: 2, doel: { bron_iri: "urn:L1" }, snapshot_id: "s", segmenten: [], verwijzingen: [], dekking: {},
  lagen: [{ id: "L1", bron_iri: "urn:L1", revisie: 3, status: "in_review" }], elementen: [], relaties: [r],
} as unknown as NodeWeergave);

function bediening(): RelatieBediening {
  return { leg: vi.fn(), beslis: vi.fn().mockResolvedValue(undefined), wis: vi.fn().mockResolvedValue(undefined),
    bevestig: vi.fn().mockResolvedValue(undefined) };
}
const toon = (r: NodeRelatie, b: RelatieBediening, gebruiker = "jan") =>
  render(h(RelatieBlok, { view: view(r), elementId: "subject", gebruiker, bediening: b, zonderDiagram: true }));
const rij = (knop: string) => screen.getByRole("button", { name: new RegExp(`^${knop}`) }).closest("[class*=flex-wrap]");

afterEach(() => cleanup());

describe("de knoppen van een relatie in één rij", () => {
  it("open: Akkoord · Afwijzen · Wissen naast elkaar; wissen met een tweede klik", async () => {
    const b = bediening();
    toon(rel(), b);
    const r = rij("Akkoord")!;
    expect(r).toBe(rij("Wis relatie"));
    expect(r.textContent).toBe("AkkoordAfwijzenWissen");
    fireEvent.click(screen.getByRole("button", { name: /^Wis relatie/ }));
    fireEvent.click(screen.getByText("Wissen?"));
    await waitFor(() => expect(b.wis).toHaveBeenCalled());
  });

  it("veranderd na het oordeel: Klopt nog · Afwijzen · Wissen", async () => {
    const b = bediening();
    toon(rel({ lifecycle: "human_approved", veranderd: true }), b);
    expect(rij("Klopt nog")!.textContent).toBe("Klopt nogAfwijzenWissen");
    fireEvent.click(screen.getByRole("button", { name: /^Klopt nog/ }));
    await waitFor(() => expect(b.bevestig).toHaveBeenCalled());
  });

  it("afgehandeld: Heropenen · Wissen in dezelfde rij", async () => {
    const b = bediening();
    toon(rel({ lifecycle: "human_approved" }), b);
    expect(rij("Heropen")!.textContent).toBe("HeropenenWissen");
    fireEvent.click(screen.getByRole("button", { name: /^Heropen/ }));
    await waitFor(() => expect(b.beslis).toHaveBeenCalledWith(expect.objectContaining({ id: "R1" }), "heropen"));
  });

  it("afgewezen en sindsdien veranderd: alleen Wissen, ook in de rij; een relatie van een ander kun je niet wissen", () => {
    toon(rel({ lifecycle: "rejected", veranderd: true }), bediening());
    expect(rij("Wis relatie")!.textContent).toBe("Wissen");
    cleanup();
    toon(rel({ lifecycle: "rejected", veranderd: true }), bediening(), "piet");
    expect(screen.queryByRole("button", { name: /^Wis relatie/ })).toBeNull();
  });

  it("Akkoord met een tweede klik; Afwijzen opent de reden en beslist", async () => {
    const b = bediening();
    toon(rel({ herkomst: "agent", aangemaakt_door: "" }), b);
    expect(rij("Akkoord")!.textContent).toBe("AkkoordAfwijzen");
    fireEvent.click(screen.getByRole("button", { name: /^Akkoord/ }));
    fireEvent.click(screen.getByText("Akkoord?"));
    await waitFor(() => expect(b.beslis).toHaveBeenCalledWith(expect.objectContaining({ id: "R1" }), "approve"));
    fireEvent.click(screen.getByRole("button", { name: /^Wijs af/ }));
    expect(screen.queryByRole("button", { name: /^Akkoord/ })).toBeNull();
    const veld = screen.getByPlaceholderText("Waarom niet? (optioneel)");
    fireEvent.change(veld, { target: { value: " te ruim " } });
    fireEvent.submit(veld.closest("form")!);
    await waitFor(() => expect(b.beslis).toHaveBeenCalledWith(expect.objectContaining({ id: "R1" }), "reject", "te ruim"));
  });

  it("een mislukte beslissing zegt het; zonder bediening alleen te lezen", async () => {
    const b = bediening();
    (b.bevestig as ReturnType<typeof vi.fn>).mockRejectedValue({ status: 409, detail: "Al veranderd." });
    toon(rel({ lifecycle: "human_approved", veranderd: true }), b);
    fireEvent.click(screen.getByRole("button", { name: /^Klopt nog/ }));
    expect((await screen.findByRole("alert")).textContent).toContain("Al veranderd.");
    cleanup();
    render(h(RelatieBlok, { view: view(rel()), elementId: "subject", gebruiker: "jan", zonderDiagram: true }));
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("zolang een beslissing loopt, staan alle knoppen van de rij uit", async () => {
    let klaar: () => void = () => {};
    const b = bediening();
    (b.beslis as ReturnType<typeof vi.fn>).mockReturnValue(new Promise<void>((r) => { klaar = r; }));
    toon(rel({ lifecycle: "human_approved" }), b);
    fireEvent.click(screen.getByRole("button", { name: /^Heropen/ }));
    await waitFor(() => expect((screen.getByRole("button", { name: /^Heropen/ }) as HTMLButtonElement).disabled).toBe(true));
    expect((screen.getByRole("button", { name: /^Wis relatie/ }) as HTMLButtonElement).disabled).toBe(true);
    klaar();
    await waitFor(() => expect((screen.getByRole("button", { name: /^Heropen/ }) as HTMLButtonElement).disabled).toBe(false));
    cleanup();
    let klaar2: () => void = () => {};
    const b2 = bediening();
    (b2.bevestig as ReturnType<typeof vi.fn>).mockReturnValue(new Promise<void>((r) => { klaar2 = r; }));
    toon(rel({ lifecycle: "human_approved", veranderd: true }), b2);
    fireEvent.click(screen.getByRole("button", { name: /^Klopt nog/ }));
    await waitFor(() => expect((screen.getByRole("button", { name: /^Wijs af/ }) as HTMLButtonElement).disabled).toBe(true));
    klaar2();
    await waitFor(() => expect((screen.getByRole("button", { name: /^Wijs af/ }) as HTMLButtonElement).disabled).toBe(false));
  });
});
