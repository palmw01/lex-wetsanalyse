// @vitest-environment happy-dom
//
// Het scenario (G10b): Escape in het stapformulier sluit het formulier, net als *Annuleren* (anders bleef het staan met
// *Opslaan* uit), en de historie laadt pas bij openklappen, wist een fout bij een nieuwe poging en laadt opnieuw bij een
// nieuwe revisie zolang ze openstaat.
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Scenario, ScenarioRevisie } from "@/lib/scenario";
import type { ScenarioStand } from "@/lib/useScenario";

const api = vi.hoisted(() => ({
  haalScenarioRevisies: vi.fn(), lijstBegrippen: vi.fn(), haalScenarioVoorstel: vi.fn(), haalScenarioControle: vi.fn(),
}));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), ...api }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: unknown }) =>
  h("a", { href, ...rest }, children as never) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

import { ScenarioInhoud } from "./ScenarioInhoud";

const scenario = (revisie = 2) => ({
  id: "s1", werkgebied_id: "wg1", sid: "S01", nr: 1, naam: "Uitstel", happy: true, volgorde: 0, revisie, status: "concept",
  inhoud: { naam: "Uitstel", happy: true, praktijkvoorbeeld_id: "", variant_van: "", afwijking: "", toelichting: "",
    rechtssubject: { rol: "", naam: "" }, stappen: [] },
}) as unknown as Scenario;
const stand = (s: Scenario): ScenarioStand => ({
  scenario: s, fout: null, verwijderd: false, melding: null, bezig: false, alleenLezen: false,
  laad: vi.fn(), muteer: vi.fn(async () => true),
});
const revisie = (n: number): ScenarioRevisie => ({ revisie: n, actie: "scenario-gewijzigd", actor: "jurist", tijdstip: "2026-12-08T10:00:00Z" }) as ScenarioRevisie;

beforeEach(() => {
  api.lijstBegrippen.mockResolvedValue({ begrippen: [] });
  api.haalScenarioVoorstel.mockResolvedValue(null);
  api.haalScenarioControle.mockResolvedValue(null);
  api.haalScenarioRevisies.mockReset();
});
afterEach(() => cleanup());

describe("het stapformulier", () => {
  it("Escape sluit een nieuwe stap, net als Annuleren", async () => {
    render(h(ScenarioInhoud, { stand: stand(scenario()) }));
    fireEvent.click(document.querySelector("[data-scenario-stap-erbij]")!);
    const formulier = document.querySelector("[data-stap-formulier]") as HTMLElement;
    expect(formulier).toBeTruthy();
    fireEvent.keyDown(formulier.querySelector("input")!, { key: "Escape" });
    await waitFor(() => expect(document.querySelector("[data-stap-formulier]")).toBeNull());
    expect(document.querySelector("[data-scenario-stap-erbij]")).toBeTruthy();
  });

  it("Annuleren sluit het formulier ook", async () => {
    render(h(ScenarioInhoud, { stand: stand(scenario()) }));
    fireEvent.click(document.querySelector("[data-scenario-stap-erbij]")!);
    fireEvent.click(screen.getByRole("button", { name: "Annuleren" }));
    await waitFor(() => expect(document.querySelector("[data-stap-formulier]")).toBeNull());
  });
});

describe("de sneltoets in het stapformulier (FC4)", () => {
  const metStap = () => {
    const s = scenario();
    s.inhoud.stappen = [{ id: "st1", nr: 1, gebeurtenis: "Aanvraag", moment: "", soort: "gebeurtenis", rechtsfeit: null,
      toestand_voor: [], toestand_na: [], rechtsgevolgen: [], bronnen: [], buiten_werkgebied: null, toelichting: "" }] as never;
    return s;
  };

  it("Ctrl+Enter zonder wijziging sluit het formulier, zoals Annuleren", async () => {
    const st = stand(metStap());
    render(h(ScenarioInhoud, { stand: st }));
    fireEvent.click(screen.getByRole("button", { name: "Stap 1 bewerken" }));
    const formulier = document.querySelector("[data-stap-formulier]") as HTMLElement;
    fireEvent.keyDown(formulier.querySelector("input")!, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(document.querySelector("[data-stap-formulier]")).toBeNull());
    expect(st.muteer).not.toHaveBeenCalled();
  });

  it("Ctrl+Enter zonder gebeurtenis slaat niets op, net als de knop", async () => {
    const st = stand(metStap());
    render(h(ScenarioInhoud, { stand: st }));
    fireEvent.click(screen.getByRole("button", { name: "Stap 1 bewerken" }));
    const veld = document.querySelector("[data-stap-formulier] input") as HTMLInputElement;
    fireEvent.change(veld, { target: { value: "  " } });
    expect((screen.getByRole("button", { name: "Opslaan" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.keyDown(veld, { key: "Enter", ctrlKey: true });
    await act(async () => undefined);
    expect(st.muteer).not.toHaveBeenCalled();
    expect(document.querySelector("[data-stap-formulier]")).toBeTruthy();
  });
});

describe("de historie", () => {
  const rijen = () => (document.querySelector("[data-scenario-historie]")!.textContent!.match(/Gewijzigd/g) ?? []).length;
  const openHistorie = () => {
    const d = document.querySelector("[data-scenario-historie]") as HTMLDetailsElement;
    act(() => { d.open = true; d.dispatchEvent(new Event("toggle")); });
    return d;
  };

  it("laadt pas bij openklappen", async () => {
    api.haalScenarioRevisies.mockResolvedValue([revisie(1), revisie(2)]);
    render(h(ScenarioInhoud, { stand: stand(scenario()) }));
    expect(api.haalScenarioRevisies).not.toHaveBeenCalled();
    openHistorie();
    await waitFor(() => expect(rijen()).toBe(2));
    expect(api.haalScenarioRevisies).toHaveBeenCalledWith("wg1", "s1");
  });

  it("na een fout laadt Opnieuw proberen echt opnieuw, en de fout verdwijnt", async () => {
    api.haalScenarioRevisies.mockRejectedValueOnce(new Error("weg")).mockResolvedValue([revisie(2)]);
    render(h(ScenarioInhoud, { stand: stand(scenario()) }));
    openHistorie();
    await waitFor(() => expect(document.querySelector("[data-laadfout]")).toBeTruthy());
    expect(document.querySelector("[data-laadfout]")!.textContent).toContain("De historie kon niet worden geladen.");
    fireEvent.click(screen.getByRole("button", { name: "Opnieuw proberen" }));
    await waitFor(() => expect(rijen()).toBe(1));
    expect(document.querySelector("[data-laadfout]")).toBeNull();
    expect(api.haalScenarioRevisies).toHaveBeenCalledTimes(2);
  });

  it("laadt opnieuw bij een nieuwe revisie zolang ze openstaat", async () => {
    api.haalScenarioRevisies.mockResolvedValueOnce([revisie(2)]).mockResolvedValue([revisie(2), revisie(3)]);
    const { rerender } = render(h(ScenarioInhoud, { stand: stand(scenario(2)) }));
    openHistorie();
    await waitFor(() => expect(rijen()).toBe(1));
    rerender(h(ScenarioInhoud, { stand: stand(scenario(3)) }));
    await waitFor(() => expect(rijen()).toBe(2));
    expect(api.haalScenarioRevisies).toHaveBeenCalledTimes(2);
  });

  it("dicht laadt een nieuwe revisie niet", async () => {
    api.haalScenarioRevisies.mockResolvedValue([revisie(2)]);
    const { rerender } = render(h(ScenarioInhoud, { stand: stand(scenario(2)) }));
    rerender(h(ScenarioInhoud, { stand: stand(scenario(3)) }));
    expect(api.haalScenarioRevisies).not.toHaveBeenCalled();
  });
});
