import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { ICOON_KNOP, SCHERP, knopKlasse } from "@/components/ui/Button";

const ROOT = join(__dirname, "..");
const bron = (pad: string) => readFileSync(join(ROOT, pad), "utf8");
const alleBronnen = () => readdirSync(join(ROOT, "components"), { recursive: true }).map(String)
  .filter((f) => /\.tsx$/.test(f) && !/\.test\./.test(f)).map((f) => [f, bron(`components/${f}`)] as const);

// Besluit gebruiker 5 nov 2026 (het stijlblad): **een pil is een label, een afgeronde rechthoek is een knop.** Besluit
// 17 dec 2026: één knop door de hele app, de vorm van *Valideren* en *Openen*; geen kleinere rijactie (xs), geen rustige
// knop zonder rand (ghost). Een beslissing heeft tekst en kleurt naar wat ze doet; een icoon zonder tekst is gereedschap.
describe("één bedieningsstijl", () => {
  it("een knop is in elke maat een afgeronde rechthoek, nooit een pil", () => {
    for (const v of ["primary", "secondary", "akkoord", "afwijzen", "danger"] as const) {
      for (const [m, hoek] of [["sm", "rounded-knop"], ["md", "rounded-kaart"]] as const) {
        const k = knopKlasse(v, m).split(" ");
        expect(k, `${v}/${m}`).toContain(hoek);
        expect(k, `${v}/${m}`).not.toContain("rounded-full");
      }
    }
    expect(ICOON_KNOP).not.toMatch(/rounded-full/);
    // Een vlak (primair, tweede keuze, een beslissing) heeft de schaduw van Nieuw gesprek, ook bij hover.
    for (const v of ["primary", "secondary", "akkoord", "afwijzen"] as const)
      expect(knopKlasse(v, "md").split(" ")).toEqual(expect.arrayContaining(["shadow-zacht", "hover:shadow-kaart"]));
    expect(bron("components/ui/Button.tsx")).not.toMatch(/rounded-button/);
  });

  it("geen kleinere knop en geen knop zonder rand meer (besluit gebruiker 17 dec 2026)", () => {
    for (const [f, s] of alleBronnen()) {
      expect(s, f).not.toMatch(/size="xs"|maat="xs"|knopKlasse\("[a-z]+", "xs"\)|KNOP_XS|variant="ghost"|knopKlasse\("ghost"/);
    }
  });

  it("een beslissing zoals Openen · Verwijderen: akkoord blauw, afwijzen wordt rood; geen groen", () => {
    expect(knopKlasse("akkoord", "sm")).toContain("bg-paper text-lint");
    expect(knopKlasse("afwijzen", "sm")).toMatch(/hover:text-fout/);
    expect(SCHERP.akkoord).toMatch(/bg-lint text-paper/);
    expect(SCHERP.afwijzen).toMatch(/bg-fout text-paper/);
    expect(knopKlasse("akkoord", "sm") + SCHERP.akkoord).not.toMatch(/groen/);
    const beslis = bron("components/ui/BeslisKnop.tsx");
    expect(beslis).toMatch(/knopKlasse\(s\.toon, "sm"\)/);
    expect(beslis).not.toMatch(/<Icoon|Prullenbak|Vinkje/);
  });

  it("bewerken is een icoon in de vorm van elke icoonknop", () => {
    const b = bron("components/ui/Bewerkbaar.tsx");
    const knop = b.slice(b.indexOf("export function BewerkKnop"), b.indexOf("export function BewerkVoet"));
    expect(knop).toMatch(/<IcoonKnop\b/);
    expect(knop).not.toMatch(/>Bewerken</);
  });

  // Besluit gebruiker 6 nov 2026: een klein gereedschap krijgt op een telefoon geen eigen regel. Besluit 9 dec 2026:
  // De enige exports zijn de PDF van het werkgebied en hetzelfde rapport als JSON, in het menu ⋯ van zijn kop (besluit
  // gebruiker 9 dec 2026): geen exportknop, geen Markdown en geen JSON, CSV of Turtle per artefact.
  it("de enige export is het rapport van het werkgebied (PDF en JSON), onder het menu ⋯", () => {
    const gebruikers = readdirSync(join(ROOT, "components"), { recursive: true }).map(String)
      .filter((f) => /\.tsx$/.test(f) && !/\.test\./.test(f) && /<ExportRegels\b|<ExportKnop\b/.test(bron(`components/${f}`)));
    expect(gebruikers).toEqual(["werkgebieden/ProjectKop.tsx"]);
    const kop = bron("components/werkgebieden/ProjectKop.tsx");
    expect(kop).toMatch(/rechts=\{<MeerMenu[\s\S]*<ExportRegels\b/);
    const formaten = bron("lib/werkgebied.ts").match(/WERKGEBIED_EXPORT_FORMATEN[^=]*= \[([^\]]*)\];/)?.[1] ?? "";
    expect([...formaten.matchAll(/formaat: "(\w+)"/g)].map((m) => m[1])).toEqual(["pdf", "json"]);
    expect(bron("components/werkplek/ExportKnop.tsx")).not.toMatch(/export function ExportKnop|Kopieer als Markdown/);
    expect(bron("components/ui/Pagina.tsx")).toMatch(/flex items-center justify-end gap-2 sm:contents/);
  });

  // 7 nov 2026: de panelen staan naast de tabkolom, dus `sm:` zegt niets over de ruimte: op 640 px is de kolom 325 px
  // breed en liep een veld over zijn label heen. Rijen breken op de ruimte die er is, via `components/ui/SettingRow`.
  it("een paneel van de instellingen legt zijn rijen niet op de vensterbreedte vast", () => {
    const panelen = ["components/account", "components/admin"].flatMap((map) =>
      readdirSync(join(ROOT, map)).map((f) => `${map}/${f}`));
    for (const pad of panelen) expect(bron(pad), pad).not.toMatch(/\bsm:(flex-row|grid-cols|w-\d)|min-w-\[\d/);
    expect(bron("components/ui/SettingRow.tsx")).not.toMatch(/\bsm:/);
  });

  it("een label is de pil van StatusLabel, en een span", () => {
    const lijst = bron("components/ui/Lijst.tsx");
    const label = lijst.slice(lijst.indexOf("export function StatusLabel"));
    expect(label).toMatch(/<span[^>]*\n?[^>]*rounded-full/);
    expect(label.slice(0, label.indexOf("\n}\n"))).not.toMatch(/<button|<Link/);
  });

  it("geen zelfgemaakt label: een pil met rand en tekst is altijd StatusLabel of KlasseLabel", () => {
    // Een kleurstip (`h-2 w-2 rounded-full`) heeft geen padding en valt erbuiten.
    const alle = (map: string): string[] => readdirSync(join(ROOT, map)).flatMap((n) => {
      const pad = `${map}/${n}`;
      return statSync(join(ROOT, pad)).isDirectory() ? alle(pad) : pad.endsWith(".tsx") ? [pad] : [];
    });
    const zelfgemaakt = [...alle("components"), ...alle("app")]
      .filter((f) => f !== "components/ui/Lijst.tsx")
      .flatMap((f) => [...bron(f).matchAll(/<span\b[^>]*className=[^>]*>/g)]
        .map((m) => m[0])
        .filter((tag) => /rounded-full/.test(tag) && /\bborder\b/.test(tag) && /\bpx-/.test(tag))
        .map((tag) => `${f}: ${tag.slice(0, 80)}`));
    expect(zelfgemaakt).toEqual([]);
  });

  it("een knop is nergens in de app een pil; alleen de verstuurknop is rond", () => {
    // Een klikbaar element herken je aan `focus-ring` (elke knop en link heeft hem). Rond mag alleen de verstuurknop
    // van het invoerveld: de hoofdactie van het gesprek, zoals bij Claude. Een teller, voortgangsbalk of avatar heeft
    // geen focus-ring en valt erbuiten.
    const alle = (map: string): string[] => readdirSync(join(ROOT, map)).flatMap((n) => {
      const pad = `${map}/${n}`;
      return statSync(join(ROOT, pad)).isDirectory() ? alle(pad) : pad.endsWith(".tsx") ? [pad] : [];
    });
    const rond = [...alle("components"), ...alle("app")].flatMap((f) =>
      bron(f).split("\n").map((regel, i) => ({ f, i: i + 1, regel }))
        .filter(({ regel }) => /focus-ring/.test(regel) && /rounded-full/.test(regel)))
      .map(({ f, i }) => `${f}:${i}`);
    expect(rond).toHaveLength(1);
    expect(rond[0]).toMatch(/^components\/werkplek\/WerkplekClient\.tsx:/);
    expect(bron("components/werkplek/WerkplekClient.tsx")).toMatch(/aria-label=\{bezig \? \(stopt[^\n]*"Versturen"/);
  });

  it("de panelen van de instellingen delen hun kop en hun verwijderknop", () => {
    // De lijsten van Aanpassingen (Modellen, Connectors, Methodes, Agents) krijgen hun kop van AanpassingLijst.
    expect(bron("components/instellingen/AanpassingLijst.tsx")).toContain("<SettingGroup");
    for (const f of ["admin/ProfielenPanel", "instellingen/ConnectorsPanel", "instellingen/MethodesPanel", "instellingen/AgentsPanel"]) {
      expect(bron(`components/${f}.tsx`), f).toContain("<AanpassingLijst");
      expect(bron(`components/${f}.tsx`), f).not.toContain("Laden…");
    }
    // Eén lijstpatroon: alleen AanpassingLijst zet in de instellingen een eigen chiprij en groepen neer.
    for (const f of readdirSync(join(ROOT, "components/instellingen")).filter((x) => x !== "AanpassingLijst.tsx").map((x) => `components/instellingen/${x}`)) {
      expect(bron(f), f).not.toMatch(/<OverzichtBalk|<Groep\b|<GroepRij\b/);
    }
    const panelen = ["admin/UsersPanel", "admin/RegistratiesPanel", "admin/BerichtenBeheerPanel",
      "admin/FeedbackLijstClient", "berichten/BerichtenArchiefClient", "account/VerbruikPanel"];
    for (const f of panelen) {
      const s = bron(`components/${f}.tsx`);
      expect(s, f).toContain("<SettingGroup");
      expect(s, f).not.toContain("Laden…");
      expect(s, f).not.toContain("border-fout px-3");
    }
    expect(bron("components/admin/ProfileEditor.tsx")).not.toContain("<select");
  });

  it("een stijlgids is voor de ontwikkeling en hoort niet in de applicatie", () => {
    expect(bron("lib/instellingen.ts")).not.toMatch(/key: "stijl"/);
    expect(bron("components/instellingen/InstellingenInhoud.tsx")).not.toContain("StijlPanel");
  });

  it("Nieuw gesprek in de sidebar is de tweede keuze van Button, geen eigen stijl meer", () => {
    expect(bron("components/werkplek/GesprekSidebar.tsx")).toContain('knopKlasse("secondary", "md")');
  });

  it("geen handgemaakte primaire knop naast knopKlasse", () => {
    for (const f of ["werkgebieden/ProjectKop", "werkgebieden/ProjectTabs", "werkplek/WerkgebiedArtefactPaneel",
      "werkplek/VraagLexKnop", "werkplek/KeuzeKaart", "rondleiding/Rondleiding", "rondleiding/TourBubbel", "graaf/GraafInspector"]) {
      const s = bron(`components/${f}.tsx`);
      expect(s, f).not.toMatch(/rounded-full (bg-accent|bg-lint) px-/);
    }
  });

  it("de werkgebiedcomponenten hebben geen eigen knopstijl meer naast knopKlasse", () => {
    for (const f of ["BegripInhoud", "BegripPassages", "BegripRelaties", "BronKandidaten", "Herbeoordeling", "SamenhangTab"]) {
      const s = bron(`components/werkgebieden/${f}.tsx`);
      expect(s, f).not.toMatch(/const KNOP\w* =\s*\n?\s*"/);
    }
  });

  // Spoor N: een begrip volgt de bediening van de rest; passages en relaties zijn rijen, geen stapel boxen.
  it("een begrip gebruikt de bouwstenen", () => {
    const inhoud = bron("components/werkgebieden/BegripInhoud.tsx");
    expect(inhoud).toContain("<SplitDetail");
    expect(inhoud.match(/<BewerkKnop/g)).toHaveLength(2);
    for (const f of ["BegripPassages", "BegripRelaties", "BegrippenKader", "BegripOpvolging"]) {
      const s = bron(`components/werkgebieden/${f}.tsx`);
      expect(s, f).not.toMatch(/rounded-kaart border/);
    }
    expect(bron("components/werkgebieden/BegripPassages.tsx")).toContain("<MeerMenu");
    // Het kader toont de kaartjes van het begrippenoverzicht (16 dec 2026), en de keten van regels die van het
    // regeloverzicht: één kaartje per soort, in het werkgebied en daarbuiten.
    const kader = bron("components/werkgebieden/BegrippenKader.tsx");
    expect(kader).toContain("<BegripOverzichtKaart");
    expect(kader).toContain("<OverzichtRaster");
    expect(kader).not.toContain("<GroepRij");
    expect(bron("components/werkgebieden/RegelKeten.tsx")).toContain("<RegelOverzichtKaart");
  });

  it("de verwijderstap in de gesprekkenlijst staat altijd onder elkaar", () => {
    const s = bron("components/werkplek/GesprekActies.tsx");
    const stap = s.slice(s.indexOf("data-gesprek-verwijderen"), s.indexOf("Annuleren"));
    expect(stap).not.toMatch(/sm:flex-row/);
  });

  // Eén manier van bewerken (4 nov 2026, naar het voorbeeld van Claude): ter plekke, met *Bewerken* bij het blok en
  // daaronder rechts Annuleren · Opslaan (`components/ui/Bewerkbaar`). Geen venster om tekst te bewerken.
  it("bewerken gebeurt ter plekke met dezelfde voet, nergens in een venster", () => {
    for (const f of ["werkgebieden/ProjectKop", "werkgebieden/Deelvragen", "werkgebieden/BegripInhoud",
      "werkgebieden/KaartVoorstel", "werkplek/ReviewQueue", "werkplek/GesprekLijst", "werkplek/ChatKop",
      "admin/ProfileEditor", "admin/BerichtEditor"]) {
      expect(bron(`components/${f}.tsx`), f).toContain("BewerkVoet");
    }
    expect(bron("components/werkgebieden/ProjectKop.tsx")).not.toMatch(/<Dialog\b/);
    expect(bron("components/werkgebieden/ProjectKop.tsx")).not.toContain("GegevensDialoog");
    for (const f of ["werkgebieden/KaartVoorstel", "werkgebieden/BegripInhoud"])
      expect(bron(`components/${f}.tsx`), f).not.toMatch(/>\s*(Terug|Wijzigingen weggooien)\s*</);
    // De deelvragen hebben één *Bewerken* voor het hele blok, net als de analyseopdracht (5 nov 2026); geen invoerveld
    // in rust en geen bewerkknop per rij.
    const dv = bron("components/werkgebieden/Deelvragen.tsx");
    expect(dv.match(/<BewerkKnop/g)).toHaveLength(1);
    expect(dv).toContain('wat="Deelvragen"');
    expect(dv).not.toMatch(/id="nieuwe-deelvraag"/);
  });

  // Review F4 (18 dec 2026): een open blok overschrijft nooit stil de wijziging van een ander. `useBewerken` geeft dan een
  // `conflict`; elke voet van een `useBewerken` toont hem. Een voet met `onAnnuleer={x.annuleer}` hoort bij hook `x`.
  // Review F5 (18 dec 2026): elk blok van een regel of begrip meldt onbewaarde wijzigingen bij de bewaker
  // (`useOnbewaardPerBlok`), ook de voorbeeldtabel; anders verdwijnt een half ingevulde tabel zonder waarschuwing.
  it("elk bewerkblok van een regel of begrip meldt onbewaarde wijzigingen", () => {
    for (const f of ["RegelInhoud", "RegelVoorbeelden", "BegripInhoud", "BegripKenmerken", "ObjectKenmerken"]) {
      const hooks = [...bron(`components/werkgebieden/${f}.tsx`).matchAll(/useBewerken(?:<[^>]*>)?\(\{[\s\S]*?\}\);/g)];
      expect(hooks.length, f).toBeGreaterThan(0);
      for (const h of hooks) expect(h[0], f).toContain("onOnbewaard");
    }
    expect(bron("components/werkgebieden/RegelInhoud.tsx")).toMatch(/<RegelVoorbeelden[\s\S]*?onOnbewaard=\{meldVoorbeelden\}/);
  });

  it("elke voet van useBewerken toont een conflict met een ander", () => {
    const zonder = alleBronnen().filter(([f]) => !f.endsWith("Bewerkbaar.tsx")).flatMap(([f, inhoud]) =>
      [...inhoud.matchAll(/<BewerkVoet\b[\s\S]*?\/>/g)]
        .map((m) => [m[0], /onAnnuleer=\{(\w+)\.annuleer\}/.exec(m[0])?.[1]] as const)
        .filter(([voet, hook]) => hook && !voet.includes(`conflict={${hook}.conflict}`)).map(() => f));
    expect(zonder).toEqual([]);
  });
});

// Het ene ⋯-menu (5 nov 2026, besluit gebruiker): bij een werkgebied, een deelvraag, een bron en een gesprek dezelfde
// knop (`MeerKnop`), hetzelfde paneel en dezelfde regels; verwijderen onderaan in het rood (`MenuVerwijder`).
describe("één menu ⋯", () => {
  const bestanden = (map: string): string[] => readdirSync(join(ROOT, map)).flatMap((n) => {
    const pad = `${map}/${n}`;
    return statSync(join(ROOT, pad)).isDirectory() ? bestanden(pad) : pad.endsWith(".tsx") ? [pad] : [];
  });

  it("het icoon ⋯ staat alleen in MeerKnop", () => {
    const met = bestanden("components").filter((f) => /<Meer\s*\/>/.test(bron(f)));
    expect(met).toEqual(["components/ui/MeerMenu.tsx"]);
  });

  it("geen losse verwijderknop of eigen menuregels in een menu ⋯", () => {
    for (const f of ["werkgebieden/ProjectKop", "werkgebieden/BronnenBijDeelvraag"]) {
      const s = bron(`components/${f}.tsx`);
      expect(s, f).toContain("<MeerMenu");
      expect(s, f).not.toMatch(/<VerwijderKnop|<Popover\b/);
    }
    for (const f of ["werkplek/ChatKop", "werkplek/GesprekLijst"]) expect(bron(`components/${f}.tsx`), f).toContain("<MeerKnop");
    expect(bron("components/werkplek/GesprekActies.tsx")).toContain("<MenuKnop");
  });
});

describe("een sjabloon staat in de tekst", () => {
  it("heeft geen kaart, achtergrond of rand", () => {
    const bron = readFileSync(join(process.cwd(), "components/antwoord/Antwoord.tsx"), "utf8");
    expect(bron).not.toMatch(/rounded-kaart|shadow-|\bbg-/);
  });
});
