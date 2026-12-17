// @vitest-environment happy-dom
//
// `CommandoMenu` op de generieke `ComboLijst`: dezelfde regels, attributen en muis als vóór de hook (`useComboKeuze`).
import { cleanup, fireEvent, render } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Regel } from "@/lib/commandos";

import { CommandoMenu } from "./CommandoMenu";

afterEach(() => cleanup());

const REGELS: Regel[] = [
  { sleutel: "nieuw", label: "/nieuw", hulp: "Begin een nieuw gesprek", aanvulling: "/nieuw", uitvoer: { soort: "client", handeling: "nieuw" } },
  { sleutel: "bron", label: "/bron", hulp: "Zet een bron aan", aanvulling: "/bron ", uitvoer: null },
  { sleutel: "lijst", label: "/regelingen", hulp: "De regelingen", aanvulling: "/regelingen", uit: "Lex is nog bezig", uitvoer: null },
];

describe("CommandoMenu", () => {
  it("één optie per regel, met naam, hulp, tooltip en de Enter-hint op de actieve", () => {
    const { container } = render(h(CommandoMenu, { id: "m", regels: REGELS, actief: 1, onKies: vi.fn(), onActief: vi.fn() }));
    const opties = [...container.querySelectorAll('[role="option"]')] as HTMLElement[];
    expect(container.querySelector('[role="listbox"]')?.getAttribute("aria-label")).toBe("Commando's");
    expect(opties.map((o) => o.id)).toEqual(["m-0", "m-1", "m-2"]);
    expect(opties.map((o) => o.getAttribute("data-commando"))).toEqual(["/nieuw", "/bron", "/regelingen"]);
    expect(opties[1].getAttribute("aria-selected")).toBe("true");
    expect(opties[1].querySelector("[data-commando-enter]")?.textContent).toBe("Enter vult aan");
    expect(opties[0].title).toBe("Begin een nieuw gesprek");
    expect(opties[2].title).toBe("De regelingen · Lex is nog bezig");
    expect(opties[2].getAttribute("aria-disabled")).toBe("true");
    expect(opties[2].textContent).toContain("Lex is nog bezig");
  });

  it("de muis wijst aan en kiest, zonder de focus uit het veld te halen", () => {
    const onKies = vi.fn();
    const onActief = vi.fn();
    const { container } = render(h(CommandoMenu, { id: "m", regels: REGELS, actief: 0, onKies, onActief }));
    const optie = container.querySelectorAll('[role="option"]')[0] as HTMLElement;
    expect(optie.querySelector("[data-commando-enter]")?.textContent).toBe("Enter");
    const md = new MouseEvent("mousedown", { bubbles: true, cancelable: true });
    optie.dispatchEvent(md);
    expect(md.defaultPrevented).toBe(true);
    fireEvent.mouseEnter(container.querySelectorAll('[role="option"]')[2]);
    expect(onActief).toHaveBeenCalledWith(2);
    fireEvent.click(optie);
    expect(onKies).toHaveBeenCalledWith(REGELS[0]);
  });

  it("zonder commando zegt het menu dat Enter de tekst als vraag verstuurt", () => {
    const { container } = render(h(CommandoMenu, { id: "m", regels: [], actief: -1, onKies: vi.fn(), onActief: vi.fn() }));
    expect(container.querySelector('[role="listbox"]')).toBeNull();
    expect(container.querySelector("[data-geen-commando]")?.id).toBe("m");
  });
});
