// @vitest-environment happy-dom
//
// Vormtest (ADR-021 §4): de regelpagina ís de begrippagina. Regel en begrip hebben dezelfde blokvolgorde – hoofd:
// inhoud, kenmerken, interpretatiebronnen, voorbeelden, passages; zij: beoordeling, relaties, open punten, historie –
// en dezelfde knoppen: het potlood per bewerkbaar blok, *Accorderen* in de beoordeling. De begripsblokken die hun
// eigen gegevens laden (relaties, regels, open punten, passages) zijn hier stubs met hun `data-blok`; hun inhoud
// testen hun eigen tests.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { createElement as h } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { userid: "jurist" } } }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
const stub = vi.hoisted(() => (blok: string) => () => ({ $$typeof: Symbol.for("react.transitional.element"), type: "section", key: null, ref: null, props: { "data-blok": blok }, _owner: null, _store: {} }));
vi.mock("./BegripRelaties", () => ({ BegripRelaties: stub("relaties") }));
vi.mock("./BegripRegels", () => ({ BegripRegels: () => null }));
vi.mock("./BegripPassages", () => ({ BegripPassages: stub("passages") }));
vi.mock("./OpenPunten", () => ({ OpenPunten: () => h("section", { "data-open-punten": "" }) }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), lijstOpenPunten: vi.fn().mockResolvedValue([]) }));

import type { Begrip } from "@/lib/types";
import type { BegripStand } from "@/lib/useBegrip";
import type { Regel } from "@/lib/regels";
import type { RegelStand } from "@/lib/useRegel";

import { BegripInhoud } from "./BegripInhoud";
import { RegelInhoud } from "./RegelInhoud";

afterEach(() => cleanup());

const begrip = {
  id: "c1", revisie: 2, status: "concept", stand: { status: "te_doen", reden: "Accorderen." }, klasse: null, herkomst: "jurist",
  inhoud: { naam: "termijnbedrag", definitie: "Het bedrag per termijn.", voorbeelden: [], interpretatiebronnen: [] },
  koppelingen: [], accorderen: { mag: true, redenen: [] }, signalen: [],
} as unknown as Begrip;

const begripStand = {
  context: { soort: "werkgebied", werkgebiedId: "w" }, id: "w", generiek: false, begripId: "c1", begrip, lijst: { begrippen: [] },
  fout: null, melding: null, verwijderd: null, verouderd: false, herbeoordeling: null, alleenLezen: false, relatiesOpname: null,
  relatiesGeneriek: null, voorstellen: [], api: { conformiteit: vi.fn().mockResolvedValue(null), revisies: vi.fn().mockResolvedValue([]) }, laad: vi.fn(), herbeoordeel: vi.fn(), muteer: vi.fn(), bezig: false,
} as unknown as BegripStand;

const regel = {
  id: "r4", werkgebied_id: "w", status: "concept", revisie: 3, herkomst: "jurist", opvolger_van: null, vervangen_door: null,
  naam: "bepalen termijnbedrag", stand: { status: "te_doen", reden: "Accorderen." },
  inhoud: { soort: "rekenregel", regelbegrip_id: "rb", uitvoer_begrip_id: "c1", onderwerp_begrip_id: "", tijd_begrip_id: "",
    lidwoord: "het", gevallen: [{ label: "", uitkomst: [], voorwaarden: null }], voorbeelden: [], uitleg: "", toelichting: "",
    eigenaar: "", geldig_vanaf: "", geldig_tot: "", interpretatiebronnen: [] },
  regeltekst: { tekst: "", markdown: "", gevallen: [] }, passages: [],
  relaties: { uitvoer: { id: "c1", naam: "termijnbedrag", status: "concept" }, invoer: [], parameters: [], afgeleid_door: [], invoer_van: [] },
  voorspellingen: [], poort: { mag: true, redenen: [] }, signalen: [],
} as unknown as Regel;

const regelStand = {
  regel, fout: null, melding: null, bezig: false, laad: vi.fn(), muteer: vi.fn(), wijzig: vi.fn(), begrippen: [], keten: null,
  alleenLezen: false, lex: null, voorstellen: [], verouderd: null, overnemen: vi.fn(), afwijzen: vi.fn(),
} as unknown as RegelStand;

/** De blokken in volgorde, met de open punten als blok, en de knoppen die erbij horen. */
async function vorm() {
  await waitFor(() => expect(document.querySelector("[data-open-punten]")).toBeTruthy());
  const blokken = [...document.querySelectorAll("[data-blok], [data-open-punten]")]
    .map((x) => x.getAttribute("data-blok") ?? "open punten");
  const potloden = screen.queryAllByLabelText(/ bewerken$/).map((x) => x.getAttribute("aria-label"));
  const accorderen = !!screen.queryByRole("button", { name: /^Accorderen/ });
  cleanup();
  return { blokken, potloden, accorderen };
}

describe("de regel heeft de vorm van het begrip", () => {
  it("dezelfde blokvolgorde en dezelfde knoppen", async () => {
    render(h(BegripInhoud, { stand: begripStand, weergave: "pagina", onOnbewaard: () => undefined }));
    const b = await vorm();
    render(h(RegelInhoud, { stand: regelStand, weergave: "pagina" }));
    const r = await vorm();

    // Het eerste blok is de inhoud zelf: de betekenis van een begrip, de regel van een regel.
    expect(b.blokken[0]).toBe("betekenis");
    expect(r.blokken[0]).toBe("regel");
    expect(r.blokken.slice(1)).toEqual(b.blokken.slice(1));
    expect(r.blokken).toEqual(["regel", "kenmerken", "interpretatiebronnen", "voorbeelden", "passages",
      "beoordeling", "relaties", "open punten", "historie"]);

    expect(b.potloden).toEqual(["Betekenis bewerken", "Kenmerken bewerken", "Interpretatiebronnen bewerken", "Voorbeelden bewerken"]);
    // Alleen het eerste blok heet anders (Betekenis, Regel); de rest is hetzelfde, ook de voorbeelden (#2361).
    expect(r.potloden).toEqual(["Regel bewerken", ...b.potloden.slice(1)]);
    expect(b.accorderen && r.accorderen).toBe(true);
  });
});
