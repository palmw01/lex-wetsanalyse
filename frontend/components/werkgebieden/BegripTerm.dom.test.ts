// @vitest-environment happy-dom
//
// *Geen begrip* bij een term kan zonder reden (besluit gebruiker 10 dec 2026).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

import { ActieBalk } from "./BegripTerm";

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
