// @vitest-environment happy-dom
//
// De begripskenmerken van fase 3a (G6): valideren (een stempel, geen status; de ingelogde gebruiker valideert, de
// toelichting is optioneel, besluit gebruiker 17 dec 2026), *kenmerk van* met het voorstel uit een markeringrelatie (alleen overnemen
// of afwijzen), en de interpretatiebronnen.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { userid: "palmw01" } } }) }));

import type { Begrip, KaartVoorstel } from "@/lib/types";
import type { BegripStand } from "@/lib/useBegrip";

import { KenmerkenBlok, ValiderenBlok } from "./BegripKenmerken";
import { KaartVoorstelKaart } from "./KaartVoorstel";

const NASPELING = { naspeling_id: "n1", werkgebied_id: "wg1", scenario_id: "s1", sid: "S01", scenario: "Ouder vraagt aan",
  afgerond: "2026-12-08T10:00:00+00:00" };

const begrip = (over: Partial<Begrip> = {}) =>
  ({ id: "c1", revisie: 4, status: "geaccordeerd", inhoud: { naam: "toeslagpartner" }, klasse: null, ...over }) as unknown as Begrip;

function stand(over: Partial<BegripStand> = {}) {
  const api = { valideer: vi.fn().mockResolvedValue({}), wijzig: vi.fn().mockResolvedValue({}) };
  const muteer = vi.fn(async (actie: (r: number) => Promise<unknown>) => { await actie(4); return true; });
  return { api, muteer, lijst: { begrippen: [] }, ...over } as unknown as BegripStand & { api: typeof api; muteer: typeof muteer };
}

afterEach(() => cleanup());

describe("valideren", () => {
  it("noemt de naspeling als signaal, maar vraagt geen keuze", async () => {
    const s = stand();
    render(h(ValiderenBlok, { stand: s, begrip: begrip({ validatie_mogelijk: [NASPELING] }) }));
    expect(screen.getByText(/Kan gevalideerd worden: nagespeeld in scenario S01 \(Ouder vraagt aan\)/)).toBeTruthy();
    fireEvent.click(screen.getByText("Valideren"));
    expect(screen.queryByText(/Waarmee valideer je/)).toBeNull();
    expect(screen.queryByLabelText(/Discipline/)).toBeNull();
  });

  it("valideert als de ingelogde gebruiker, met een optionele toelichting", async () => {
    const s = stand();
    render(h(ValiderenBlok, { stand: s, begrip: begrip() }));
    fireEvent.click(screen.getByText("Valideren"));
    expect(screen.getByText("Je valideert als palmw01.")).toBeTruthy();
    const knop = () => screen.getAllByText("Valideren").at(-1) as HTMLButtonElement;
    expect(knop().disabled).toBe(false);
    fireEvent.click(knop());
    await waitFor(() => expect(s.api.valideer).toHaveBeenCalledWith(4, ""));
  });

  it("geeft een ingevulde toelichting mee", async () => {
    const s = stand();
    render(h(ValiderenBlok, { stand: s, begrip: begrip() }));
    fireEvent.click(screen.getByText("Valideren"));
    fireEvent.change(screen.getByLabelText(/Toelichting/), { target: { value: " klopt in de praktijk " } });
    fireEvent.click(screen.getAllByText("Valideren").at(-1)!);
    await waitFor(() => expect(s.api.valideer).toHaveBeenCalledWith(4, "klopt in de praktijk"));
  });

  it("een gevalideerd begrip toont de stempel en de toelichting, een concept niets", () => {
    const validatie = { door: "jurist", wanneer: "2026-12-08T10:00:00+00:00", revisie: 5, toelichting: "Nagelezen." };
    const { unmount } = render(h(ValiderenBlok, { stand: stand(), begrip: begrip({ validatie }) }));
    expect(screen.getByText("Gevalideerd door jurist op 8 dec 2026.")).toBeTruthy();
    expect(screen.getByText("Nagelezen.")).toBeTruthy();
    expect(screen.queryByText("Valideren")).toBeNull();
    unmount();
    render(h(ValiderenBlok, { stand: stand(), begrip: begrip({ status: "concept" }) }));
    expect(screen.queryByText("Valideren")).toBeNull();
  });
});

describe("kenmerk van", () => {
  const props = (s: BegripStand, b: Begrip) => ({ stand: s, begrip: b, weergave: "paneel" as const, bewerkbaar: true, onOnbewaard: () => {} });

  it("het voorstel uit de markeringrelatie neem je over of wijs je af; niets wordt stil gevuld", async () => {
    const s = stand();
    const b = begrip({ kenmerk_van_voorstellen: [{ begrip_id: "c2", naam: "kind", element_id: "e2", via_element_id: "e1" }] });
    render(h(KenmerkenBlok, props(s, b)));
    expect(screen.getByText("Voorstel van Lex")).toBeTruthy();
    expect(s.api.wijzig).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Afwijzen"));
    await waitFor(() => expect(s.api.wijzig).toHaveBeenCalledWith(4, expect.objectContaining({ kenmerk_van_afgewezen: ["c2"] })));
    fireEvent.click(screen.getByText("Overnemen"));
    await waitFor(() => expect(s.api.wijzig).toHaveBeenCalledWith(4, expect.objectContaining({ kenmerk_van: "c2" })));
  });

  it("Overnemen en Afwijzen staan uit zolang een mutatie loopt (FC6)", () => {
    const b = begrip({ kenmerk_van_voorstellen: [{ begrip_id: "c2", naam: "kind", element_id: "e2", via_element_id: "e1" }] });
    render(h(KenmerkenBlok, props(stand({ bezig: true }), b)));
    expect((screen.getByText("Overnemen") as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByText("Afwijzen") as HTMLButtonElement).disabled).toBe(true);
  });

  it("een andere klasse kan zonder reden; het veld zegt dat de reden optioneel is", async () => {
    const s = stand();
    render(h(KenmerkenBlok, props(s, begrip())));
    fireEvent.click(screen.getByLabelText("Kenmerken bewerken"));
    fireEvent.change(screen.getByLabelText(/^Klasse/), { target: { value: "Rechtssubject" } });
    expect(screen.getByLabelText("Reden (optioneel)")).toBeTruthy();
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.api.wijzig).toHaveBeenCalled());
    expect(s.api.wijzig.mock.calls[0][1].klasse_keuze).toEqual({ klasse: "Rechtssubject", reden: "" });
  });

  it("toont de naam van het begrip waarvan het een kenmerk is", () => {
    render(h(KenmerkenBlok, props(stand(), begrip({ inhoud: { naam: "leeftijd", kenmerk_van: "c2" }, kenmerk_van: { begrip_id: "c2", naam: "kind" } } as Partial<Begrip>))));
    expect(screen.getByText("kind")).toBeTruthy();
  });
});

describe("interpretatiebronnen", () => {
  it("leest ze als regel en voegt er een toe; instantie alleen bij jurisprudentie", async () => {
    const s = stand();
    const b = begrip({ inhoud: { naam: "toeslagpartner", interpretatiebronnen: [
      { soort: "jurisprudentie", vindplaats: "ECLI:NL:HR:2020:123", instantie: "Hoge Raad", onherroepelijk: "ja", duiding: "ruim uitgelegd" },
    ] } } as Partial<Begrip>);
    render(h(KenmerkenBlok, { stand: s, begrip: b, weergave: "paneel", bewerkbaar: true, onOnbewaard: () => {} }));
    expect(screen.getByText("Jurisprudentie: ECLI:NL:HR:2020:123 (Hoge Raad, onherroepelijk: ja)")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Interpretatiebronnen bewerken"));
    fireEvent.click(screen.getByText("Interpretatiebron toevoegen"));
    const soorten = screen.getAllByLabelText("Soort") as HTMLSelectElement[];
    fireEvent.change(soorten[1], { target: { value: "wetsgeschiedenis" } });
    expect(screen.getAllByLabelText(/^Instantie/)).toHaveLength(1);
    fireEvent.change(screen.getAllByLabelText(/Vindplaats/)[1], { target: { value: " Kamerstukken II 2004/05, 29764, nr. 3 " } });
    fireEvent.click(screen.getByText("Opslaan"));
    await waitFor(() => expect(s.api.wijzig).toHaveBeenCalled());
    expect(s.api.wijzig.mock.calls[0][1].interpretatiebronnen).toEqual([
      { soort: "jurisprudentie", vindplaats: "ECLI:NL:HR:2020:123", instantie: "Hoge Raad", onherroepelijk: "ja", duiding: "ruim uitgelegd" },
      { soort: "wetsgeschiedenis", vindplaats: "Kamerstukken II 2004/05, 29764, nr. 3" },
    ]);
  });
});

describe("een interpretatiebron van Lex (G12)", () => {
  const voorstel = {
    id: "v9", begrip_id: "c1", run_id: "r1", actie: "interpretatie", veld: "interpretatie", volgorde: 0,
    basis: { revisie: 4, definitie: "", definitie_herkomst: null },
    waarde: { bron: { soort: "jurisprudentie", vindplaats: "ECLI:NL:HR:2020:1", duiding: "telt mee", instantie: "HR" },
      passage: "De Hoge Raad oordeelt dat het meetelt." },
    motivatie: "", aandacht: "geel", aandachtspunten: [], door: { bron: "model", model: "m", promptversie: "p" },
    status: "open", reden: "", besloten_door: null, besloten_op: null, begrip_revisie: null, gemaakt: "2026-12-08T10:00:00Z",
  } as unknown as KaartVoorstel;

  it("staat onder de interpretatiebronnen; overnemen voegt toe, aanpassen gaat over de duiding", async () => {
    const onOvernemen = vi.fn().mockResolvedValue(true);
    const kaart = h(KaartVoorstelKaart, { v: voorstel, verouderd: null, onbewaard: false, geaccordeerd: false, onOvernemen,
      onAfwijzen: vi.fn().mockResolvedValue(true) });
    render(h(KenmerkenBlok, { stand: stand(), begrip: begrip(), weergave: "paneel", bewerkbaar: true, onOnbewaard: () => {}, vanLex: kaart }));
    const blok = document.querySelector('[data-blok="interpretatiebronnen"]') as HTMLElement;
    expect(blok.querySelector("[data-interpretatie-voorstel]")).toBeTruthy();
    expect(screen.getByText("Gevonden door Lex")).toBeTruthy();
    expect(screen.getByText("Jurisprudentie: ECLI:NL:HR:2020:1 (HR)")).toBeTruthy();
    expect(screen.getByText("“De Hoge Raad oordeelt dat het meetelt.”")).toBeTruthy();
    expect(screen.getByLabelText(/Voorstel van Lex: Jurisprudentie: ECLI/)).toBeTruthy();
    fireEvent.click(screen.getByText("Overnemen"));
    await waitFor(() => expect(onOvernemen).toHaveBeenCalledWith({}));
  });
});

describe("het waardebereik (vraag gebruiker 17 dec 2026)", () => {
  const VAR = "Variabele en variabelewaarde";
  const klasse = (k: string) => ({ klasse: k, afgeleid: k, uit_passages: { [k]: 3 }, gekozen: "", reden: "" });
  const waarde = () => document.querySelector("[data-begrip-kenmerken]")?.textContent ?? "";

  it("de regel Waarde staat er alleen bij een variabele of parameter, of als er een waardebereik is", () => {
    const { unmount } = render(h(KenmerkenBlok, { stand: stand(), begrip: begrip({ klasse: klasse("Rechtsobject") } as Partial<Begrip>),
      weergave: "paneel", bewerkbaar: false, onOnbewaard: () => {} }));
    expect(waarde()).not.toContain("Waarde");
    unmount();
    const r = render(h(KenmerkenBlok, { stand: stand(), begrip: begrip({ klasse: klasse(VAR) } as Partial<Begrip>),
      weergave: "paneel", bewerkbaar: false, onOnbewaard: () => {} }));
    expect(screen.getByText("Nog geen waardebereik.")).toBeTruthy();
    r.unmount();
    render(h(KenmerkenBlok, { stand: stand(), begrip: begrip({ klasse: klasse("Rechtsobject"),
      inhoud: { naam: "x", waardebereik: { soort: "aantal" } } } as Partial<Begrip>),
      weergave: "paneel", bewerkbaar: false, onOnbewaard: () => {} }));
    expect(screen.getByText("aantal (geheel getal)")).toBeTruthy();
  });

  it("het voorstel van Lex staat onder de kenmerken, met overnemen en afwijzen maar zonder aanpassen", async () => {
    const v = {
      id: "w1", begrip_id: "c1", run_id: "r1", actie: "waardebereik", veld: "waardebereik", volgorde: 0,
      basis: { revisie: 4, definitie: "", definitie_herkomst: null },
      waarde: { waardebereik: { soort: "duur", eenheid: "weken" }, fragmenten: [] },
      motivatie: "", aandacht: "geel", aandachtspunten: ["DOOR_LEX_WAARDEBEREIK"], door: { bron: "model", model: "m", promptversie: "p" },
      status: "open", reden: "", besloten_door: null, besloten_op: null, begrip_revisie: null, gemaakt: "2026-12-17T10:00:00Z",
    } as unknown as KaartVoorstel;
    const onOvernemen = vi.fn().mockResolvedValue(true);
    const kaart = h(KaartVoorstelKaart, { v, verouderd: null, onbewaard: false, geaccordeerd: false, onOvernemen,
      onAfwijzen: vi.fn().mockResolvedValue(true) });
    render(h(KenmerkenBlok, { stand: stand(), begrip: begrip({ klasse: klasse(VAR) } as Partial<Begrip>), weergave: "paneel",
      bewerkbaar: true, onOnbewaard: () => {}, vanLexWaarde: kaart }));
    const blok = document.querySelector('[data-blok="kenmerken"]') as HTMLElement;
    expect(blok.querySelector('[data-voorstel="w1"]')).toBeTruthy();
    expect(screen.getByText("duur in weken")).toBeTruthy();
    expect(screen.getByText("Dit waardebereik is door Lex voorgesteld; toets het aan de passages.")).toBeTruthy();
    expect(screen.queryByText("Aanpassen")).toBeNull();
    fireEvent.click(screen.getByText("Overnemen"));
    await waitFor(() => expect(onOvernemen).toHaveBeenCalledWith({}));
  });
});

describe("valideren en heropenen naast elkaar (vraag gebruiker 17 dec 2026)", () => {
  it("staan als twee gelijke helften, ook na het valideren", () => {
    const heropen = h("button", { type: "button" }, "Heropenen");
    const { unmount } = render(h(ValiderenBlok, { stand: stand(), begrip: begrip(), naast: heropen }));
    const rij = screen.getByText("Valideren").parentElement!;
    expect(rij.className).toMatch(/flex-wrap/);
    expect(rij.textContent).toBe("ValiderenHeropenen");
    fireEvent.click(screen.getByText("Valideren"));
    // Zolang het formulier open is: alleen Annuleren · Valideren, als gelijke helften; Heropenen staat er niet los onder.
    expect(screen.queryByText("Heropenen")).toBeNull();
    expect(screen.getByText("Annuleren").parentElement!.className).toMatch(/flex-wrap/);
    fireEvent.click(screen.getByText("Annuleren"));
    expect(screen.getByText("Heropenen")).toBeTruthy();
    unmount();
    const validatie = { door: "jurist", wanneer: "2026-12-08T10:00:00+00:00", revisie: 5,
      waarmee: { soort: "review" as const, discipline: "uitvoering", toelichting: "ok" } };
    render(h(ValiderenBlok, { stand: stand(), begrip: begrip({ validatie } as Partial<Begrip>), naast: heropen }));
    expect(screen.getByText("Heropenen").parentElement!.className).toMatch(/flex-wrap/);
  });
});
