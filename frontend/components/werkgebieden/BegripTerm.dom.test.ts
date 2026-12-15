// @vitest-environment happy-dom
//
// *Geen begrip* bij een term kan zonder reden (besluit gebruiker 10 dec 2026).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

import { ActieBalk, KlasseKeuze } from "./BegripTerm";

afterEach(() => cleanup());

function toon(geenBegrip: boolean) {
  const onGeenBegrip = vi.fn();
  render(h(ActieBalk, {
    aantal: 2, bezig: false, lijktOp: [], hergebruik: null, later: false, geparkeerd: false, geenBegrip,
    onGeenBegripOpen: vi.fn(), onMaak: vi.fn(), onKoppel: vi.fn(), onLater: vi.fn(), onHeropenen: vi.fn(), onGeenBegrip, onWis: vi.fn(),
  } as unknown as Parameters<typeof ActieBalk>[0]));
  return onGeenBegrip;
}

describe("geen begrip", () => {
  it("zonder reden: de knop staat aan en stuurt een lege reden", () => {
    const onGeenBegrip = toon(true);
    const knop = screen.getByRole("button", { name: "Geen begrip" }) as HTMLButtonElement;
    expect(knop.disabled).toBe(false);
    fireEvent.click(knop);
    expect(onGeenBegrip).toHaveBeenCalledWith("");
  });

  it("met een reden stuurt hij die, zonder spaties eromheen", () => {
    const onGeenBegrip = toon(true);
    fireEvent.change(screen.getByLabelText("Reden om geen begrip te maken"), { target: { value: " geen term " } });
    fireEvent.click(screen.getByRole("button", { name: "Geen begrip" }));
    expect(onGeenBegrip).toHaveBeenCalledWith("geen term");
  });
});

describe("passages uit meer klassen (15 dec 2026)", () => {
  function balk(klassen: string[]) {
    const onMaak = vi.fn();
    render(h(ActieBalk, {
      aantal: 3, klassen, bezig: false, lijktOp: [], hergebruik: null, later: false, geparkeerd: false, geenBegrip: false,
      onGeenBegripOpen: vi.fn(), onMaak, onKoppel: vi.fn(), onLater: vi.fn(), onHeropenen: vi.fn(), onGeenBegrip: vi.fn(), onWis: vi.fn(),
    } as unknown as Parameters<typeof ActieBalk>[0]));
    return onMaak;
  }

  it("één klasse: meteen maken", () => {
    const onMaak = balk(["Rechtsobject"]);
    fireEvent.click(screen.getByRole("button", { name: /Eén begrip maken/ }));
    expect(onMaak).toHaveBeenCalledOnce();
  });

  it("meer klassen: eerst een bevestiging, dan maken", () => {
    const onMaak = balk(["Rechtsobject", "Variabele en variabelewaarde"]);
    fireEvent.click(screen.getByRole("button", { name: /Eén begrip maken/ }));
    expect(onMaak).not.toHaveBeenCalled();
    expect(screen.getByText(/2 klassen/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Toch één begrip maken" }));
    expect(onMaak).toHaveBeenCalledOnce();
  });
});

describe("de keuze per klasse", () => {
  const klassen = [{ klasse: "Rechtsobject", ids: ["b", "c"] }, { klasse: "Afleidingsregel", ids: ["d"] }];

  it("toont per klasse een keuze; de gekozen klasse staat aan, een klik kiest precies die passages", () => {
    const onKies = vi.fn();
    render(h(KlasseKeuze, { klassen, gekozen: new Set(["b", "c"]), onKies }));
    const ro = screen.getByRole("button", { name: /Rechtsobject \(2\)/ });
    const ar = screen.getByRole("button", { name: /Afleidingsregel \(1\)/ });
    expect(ro.getAttribute("aria-pressed")).toBe("true");
    expect(ar.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(ar);
    expect([...onKies.mock.calls[0][0]]).toEqual(["d"]);
  });

  it("zonder tweede klasse staat er niets", () => {
    const { container } = render(h(KlasseKeuze, { klassen: klassen.slice(0, 1), gekozen: new Set<string>(), onKies: vi.fn() }));
    expect(container.innerHTML).toBe("");
  });
});

describe("de overige knoppen van de actiebalk", () => {
  it("koppelen, later, heropenen en keuze wissen roepen hun handeling aan", () => {
    const f = { onKoppel: vi.fn(), onLater: vi.fn(), onHeropenen: vi.fn(), onWis: vi.fn(), onGeenBegripOpen: vi.fn() };
    render(h(ActieBalk, {
      aantal: 1, bezig: false, later: true, geparkeerd: true, geenBegrip: false, onMaak: vi.fn(), onGeenBegrip: vi.fn(),
      hergebruik: { begrip_id: "b1", naam: "termijn", generiek: true },
      lijktOp: [{ begrip_id: "b1", naam: "termijn" }, { begrip_id: "b2", naam: "tijdvak" }], ...f,
    } as unknown as Parameters<typeof ActieBalk>[0]));
    fireEvent.click(screen.getByRole("button", { name: /Koppelen aan termijn \(generiek\)/ }));
    fireEvent.click(screen.getByRole("button", { name: /Koppelen aan tijdvak/ }));
    expect(f.onKoppel.mock.calls).toEqual([["b1"], ["b2"]]);
    fireEvent.click(screen.getByRole("button", { name: "Later" }));
    fireEvent.click(screen.getByRole("button", { name: "Heropenen" }));
    fireEvent.click(screen.getByRole("button", { name: "Keuze wissen" }));
    fireEvent.click(screen.getByRole("button", { name: /Geen begrip/ }));
    expect([f.onLater, f.onHeropenen, f.onWis].every((x) => x.mock.calls.length === 1)).toBe(true);
    expect(f.onGeenBegripOpen).toHaveBeenCalledWith(true);
  });
});
