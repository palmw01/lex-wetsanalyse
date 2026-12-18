// @vitest-environment happy-dom
//
// Twee primitives die overal terugkomen: `BevestigKnop` (een tweede klik voert uit; ontwapent na een paar seconden, bij
// blur of met Escape, behalve zolang de muis erop staat) en `useBewerken` (concept, opslaan, de toetsen van een veld).
import { act, cleanup, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { createElement as h, type KeyboardEvent } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BevestigKnop } from "./BevestigKnop";
import { BewerkKnop, useBewerken } from "./Bewerkbaar";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("BevestigKnop", () => {
  it("de eerste klik wapent, de tweede voert uit en toont zolang Bezig…", async () => {
    let klaar!: () => void;
    const onBevestig = vi.fn(() => new Promise<void>((r) => { klaar = r; }));
    render(h(BevestigKnop, { bevestigTekst: "Verwijderen?", onBevestig, ariaLabel: "Rij verwijderen", children: "Verwijderen" }));
    const knop = screen.getByRole("button", { name: "Rij verwijderen" });
    fireEvent.click(knop);
    expect(knop.textContent).toBe("Verwijderen?");
    expect(knop.getAttribute("aria-label")).toBe("Verwijderen?");
    fireEvent.click(knop);
    expect(onBevestig).toHaveBeenCalledTimes(1);
    expect(knop.getAttribute("aria-busy")).toBe("true");
    expect((knop as HTMLButtonElement).disabled).toBe(true);
    await act(async () => { klaar(); });
    expect(knop.textContent).toBe("Verwijderen");
  });

  it("ontwapent na de wachttijd, maar niet zolang de muis erop staat", () => {
    vi.useFakeTimers();
    render(h(BevestigKnop, { bevestigTekst: "Zeker?", onBevestig: vi.fn(), wachtMs: 1000, children: "Doe" }));
    const knop = screen.getByRole("button");
    fireEvent.pointerEnter(knop, { pointerType: "mouse" });
    fireEvent.click(knop);
    act(() => { vi.advanceTimersByTime(5000); });
    expect(knop.textContent).toBe("Zeker?");
    fireEvent.pointerLeave(knop, { pointerType: "mouse" });
    act(() => { vi.advanceTimersByTime(999); });
    expect(knop.textContent).toBe("Zeker?");
    act(() => { vi.advanceTimersByTime(1); });
    expect(knop.textContent).toBe("Doe");
  });

  it("een tik (geen muis) telt niet als erop staan", () => {
    vi.useFakeTimers();
    render(h(BevestigKnop, { bevestigTekst: "Zeker?", onBevestig: vi.fn(), wachtMs: 500, children: "Doe" }));
    const knop = screen.getByRole("button");
    fireEvent.pointerEnter(knop, { pointerType: "touch" });
    fireEvent.click(knop);
    act(() => { vi.advanceTimersByTime(500); });
    expect(knop.textContent).toBe("Doe");
  });

  it("Escape ontwapent en komt niet bij een venster eronder; blur ook", () => {
    const onderliggend = vi.fn();
    window.addEventListener("keydown", onderliggend);
    render(h(BevestigKnop, { bevestigTekst: "Zeker?", onBevestig: vi.fn(), children: "Doe" }));
    const knop = screen.getByRole("button");
    fireEvent.click(knop);
    fireEvent.keyDown(window, { key: "a" });
    expect(knop.textContent).toBe("Zeker?");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(knop.textContent).toBe("Doe");
    expect(onderliggend).toHaveBeenCalledTimes(1);
    fireEvent.click(knop);
    fireEvent.blur(knop);
    expect(knop.textContent).toBe("Doe");
    window.removeEventListener("keydown", onderliggend);
  });

  it("een klik gaat niet door naar de rij eromheen", () => {
    const rij = vi.fn();
    render(h("div", { onClick: rij }, h(BevestigKnop, { bevestigTekst: "Zeker?", onBevestig: vi.fn(), children: "Doe" })));
    fireEvent.click(screen.getByRole("button"));
    expect(rij).not.toHaveBeenCalled();
  });
});

describe("useBewerken", () => {
  const toets = (key: string, extra: Partial<KeyboardEvent> = {}) => ({
    key, ctrlKey: false, metaKey: false, shiftKey: false, nativeEvent: { isComposing: false },
    preventDefault: vi.fn(), stopPropagation: vi.fn(), ...extra,
  }) as unknown as KeyboardEvent;

  it("opent met de beginwaarde, ziet alleen echte wijzigingen en meldt onbewaard", () => {
    const onOnbewaard = vi.fn();
    const { result } = renderHook(() => useBewerken({ begin: "tekst", opslaan: vi.fn(), onOnbewaard }));
    act(() => result.current.start());
    expect(result.current.open).toBe(true);
    act(() => result.current.zet(" tekst "));
    expect(result.current.gewijzigd).toBe(false);
    act(() => result.current.zet("nieuw"));
    expect(result.current.gewijzigd).toBe(true);
    expect(onOnbewaard).toHaveBeenLastCalledWith(true);
    act(() => result.current.annuleer());
    expect(result.current.open).toBe(false);
    expect(result.current.concept).toBe("tekst");
    expect(onOnbewaard).toHaveBeenLastCalledWith(false);
  });

  it("opslaan zonder wijziging is annuleren: ook de eigenaar van het formulier hoort het (FC4)", async () => {
    const onAnnuleer = vi.fn();
    const opslaan = vi.fn();
    const { result } = renderHook(() => useBewerken({ begin: "a", opslaan, onAnnuleer }));
    act(() => result.current.start());
    act(() => result.current.toetsen(false)(toets("Enter", { ctrlKey: true })));
    await act(async () => undefined);
    expect(opslaan).not.toHaveBeenCalled();
    expect(onAnnuleer).toHaveBeenCalledTimes(1);
    expect(result.current.open).toBe(false);
  });

  it("kan bewaakt knop én toets; nieuw mag ook zonder wijziging (FC4)", async () => {
    const opslaan = vi.fn().mockResolvedValue(undefined);
    const { result } = renderHook(() => useBewerken({ begin: { naam: "x", tekst: "" }, opslaan, kan: (c) => !!c.naam.trim() }));
    act(() => result.current.start());
    expect(result.current.magOpslaan).toBe(false);
    act(() => result.current.zet({ naam: "  ", tekst: "iets" }));
    expect(result.current.gewijzigd).toBe(true);
    expect(result.current.magOpslaan).toBe(false);
    act(() => result.current.toetsen(false)(toets("Enter", { ctrlKey: true })));
    await act(async () => undefined);
    expect(opslaan).not.toHaveBeenCalled();
    expect(result.current.open).toBe(true);
    act(() => result.current.zet({ naam: "y", tekst: "iets" }));
    expect(result.current.magOpslaan).toBe(true);
    await act(() => result.current.slaOp());
    expect(opslaan).toHaveBeenCalledWith({ naam: "y", tekst: "iets" });

    const nieuw = renderHook(() => useBewerken({ begin: "vol", opslaan, nieuw: true }));
    act(() => nieuw.result.current.start());
    expect(nieuw.result.current.magOpslaan).toBe(true);
    await act(() => nieuw.result.current.slaOp());
    expect(opslaan).toHaveBeenLastCalledWith("vol");
  });

  it("opslaan sluit het veld; zonder wijziging sluit het zonder verzoek", async () => {
    const opslaan = vi.fn().mockResolvedValue(undefined);
    const { result } = renderHook(() => useBewerken({ begin: "a", opslaan }));
    act(() => result.current.start());
    await act(() => result.current.slaOp());
    expect(opslaan).not.toHaveBeenCalled();
    expect(result.current.open).toBe(false);
    act(() => result.current.start());
    act(() => result.current.zet("b"));
    await act(() => result.current.slaOp());
    expect(opslaan).toHaveBeenCalledWith("b");
    expect(result.current.open).toBe(false);
  });

  it("een fout blijft bij het veld en het veld blijft open; `false` houdt het open zonder fout", async () => {
    const opslaan = vi.fn().mockRejectedValueOnce({ status: 412, detail: "Iemand anders wijzigde dit." }).mockResolvedValueOnce(false);
    const { result } = renderHook(() => useBewerken({ begin: "a", opslaan }));
    act(() => result.current.start());
    act(() => result.current.zet("b"));
    await act(() => result.current.slaOp());
    expect(result.current.fout).toBe("Iemand anders wijzigde dit.");
    expect(result.current.open).toBe(true);
    await act(() => result.current.slaOp());
    expect(result.current.fout).toBeNull();
    expect(result.current.open).toBe(true);
  });

  it("de toetsen: Escape annuleert, Enter op één regel slaat op, Shift+Enter in een vak niet", async () => {
    const opslaan = vi.fn().mockResolvedValue(undefined);
    const { result } = renderHook(() => useBewerken({ begin: "a", opslaan }));
    act(() => result.current.start());
    act(() => result.current.zet("b"));
    const shift = toets("Enter", { shiftKey: true });
    act(() => result.current.toetsen(false)(shift));
    expect(shift.preventDefault).not.toHaveBeenCalled();
    const enter = toets("Enter");
    await act(async () => result.current.toetsen(true)(enter));
    expect(enter.stopPropagation).toHaveBeenCalled();
    expect(opslaan).toHaveBeenCalledWith("b");
    act(() => result.current.start());
    act(() => result.current.toetsen(false)(toets("Escape")));
    expect(result.current.open).toBe(false);
  });
});

it("BewerkKnop noemt wat je bewerkt", () => {
  const onClick = vi.fn();
  render(h(BewerkKnop, { wat: "Definitie", onClick }));
  fireEvent.click(screen.getByLabelText("Definitie bewerken"));
  expect(onClick).toHaveBeenCalled();
});
