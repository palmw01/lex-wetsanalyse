import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  EFFECT_LABEL, STAP_SOORT_LABEL, betrekkingTekst, isGeanalyseerd, nieuweStap, rustOpVoorstel, opVolgorde,
  scenarioSoort, teBewaren, verschuif, type Scenario,
  controleZin, signalenVoor, stapDeelvragenNa, stapKeuzes, stapLabel, type ScenarioControle,
  OORDELEN, OORDEEL_LABEL, naspelingZin, signalenVan, metVoorstel, voorstelZin, type ScenarioVoorstel, type StapDeel,
} from "./scenario";

const CONTRACT = readFileSync(path.join(__dirname, "../../api/app/scenario_contracts.py"), "utf8");

/** De waarden van een `str, Enum` in het contract van de api. */
function enumWaarden(klasse: string): string[] {
  const blok = CONTRACT.split(`class ${klasse}(str, Enum):`)[1]?.split(/\n\n/)[0] ?? "";
  return [...blok.matchAll(/^\s+\w+ = "([a-z_]+)"/gm)].map((m) => m[1]).sort();
}

/** Een scenario zoals de api het leest (`scenario_store._scenario`): met nr, stand, bestaat en label. */
function scenario(over: Partial<Scenario> = {}): Scenario {
  return {
    id: "s1", werkgebied_id: "w", sid: "S01", nr: 1, volgorde: 0, status: "concept", revisie: 2, naam: "Uitstel aangevraagd",
    happy: true, variant_van_sid: "", besluit: null, herkomst: "jurist", aangemaakt_door: "a", aangemaakt: "", gewijzigd: "",
    inhoud: {
      naam: "Uitstel aangevraagd", praktijkvoorbeeld_id: "p1", happy: true, variant_van: "", afwijking: "",
      rechtssubject: { rol: "belastingschuldige", naam: "Sanne" }, toelichting: "",
      stappen: [{
        id: "st1", nr: "S01.1", gebeurtenis: "Aanslag opgelegd", moment: "1 maart", soort: "gebeurtenis",
        rechtsfeit: { markering_id: "m1", begrip_id: "b1", markering_bestaat: true, markering_label: "aanslag", begrip_bestaat: true, begrip_label: "aanslag" },
        toestand_voor: [],
        toestand_na: [{ tekst: "betalingsverplichting", verwijzing: null, bronnen: [], stand: "nog_niet_geanalyseerd" }],
        rechtsgevolgen: [{
          effect: "ontstaat",
          rechtsbetrekking: { tekst: "", verwijzing: { soort: "begrip", id: "b2", bestaat: true, label: "betalingsverplichting" }, bronnen: [{ soort: "bronselectie", id: "bs1", bestaat: true, label: "art. 9" }], stand: "geanalyseerd" },
          grondslag: { relatie_id: "R0123456789abcdef", bestaat: true, label: "creëert" },
        }],
        bronnen: [{ soort: "bronselectie", id: "bs1", bestaat: true, label: "art. 9" }],
        buiten_werkgebied: null, toelichting: "",
      }],
    },
    ...over,
  };
}

describe("scenario", () => {
  it("kent dezelfde statussen, soorten en effecten als de api (drift)", () => {
    expect(Object.keys(STAP_SOORT_LABEL).sort()).toEqual(enumWaarden("Soort"));
    expect(Object.keys(EFFECT_LABEL).sort()).toEqual(enumWaarden("Effect"));
  });

  it("bewaart zonder wat de api bij het lezen afleidt, en houdt het id van een stap", () => {
    const uit = teBewaren(scenario().inhoud);
    const st = uit.stappen[0];
    expect(st.id).toBe("st1");
    expect(st).not.toHaveProperty("nr");
    expect(st.rechtsfeit).toEqual({ markering_id: "m1", begrip_id: "b1" });
    expect(st.toestand_na[0]).toEqual({ tekst: "betalingsverplichting", verwijzing: null, bronnen: [] });
    expect(st.rechtsgevolgen[0].rechtsbetrekking.verwijzing).toEqual({ soort: "begrip", id: "b2" });
    expect(st.rechtsgevolgen[0].grondslag).toEqual({ relatie_id: "R0123456789abcdef" });
    expect(st.bronnen).toEqual([{ soort: "bronselectie", id: "bs1" }]);
    expect(JSON.stringify(uit)).not.toMatch(/"(label|bestaat|stand)"/);
  });

  it("maakt een leeg rechtsfeit leeg, houdt buiten het werkgebied zonder reden, en een nieuwe stap heeft geen id", () => {
    const i = scenario().inhoud;
    const uit = teBewaren({ ...i, stappen: [{ ...nieuweStap("Beslissing"), rechtsfeit: { markering_id: "", begrip_id: "" },
      buiten_werkgebied: { reden: "  " } }] });
    expect(uit.stappen[0]).not.toHaveProperty("id");
    expect(uit.stappen[0].rechtsfeit).toBeNull();
    expect(uit.stappen[0].buiten_werkgebied).toEqual({ reden: "" });
  });

  it("verschuift binnen de grenzen", () => {
    expect(verschuif([1, 2, 3], 0, 1)).toEqual([2, 1, 3]);
    expect(verschuif([1, 2, 3], 0, -1)).toEqual([1, 2, 3]);
    expect(verschuif([1, 2, 3], 2, 1)).toEqual([1, 2, 3]);
  });

  it("noemt een rechtsbetrekking met haar begrip, of zegt dat het begrip weg is", () => {
    const g = scenario().inhoud.stappen[0].rechtsgevolgen[0].rechtsbetrekking;
    expect(betrekkingTekst(g)).toBe("betalingsverplichting");
    expect(isGeanalyseerd(g)).toBe(true);
    expect(betrekkingTekst({ ...g, tekst: "schuld", verwijzing: { soort: "begrip", id: "b9", bestaat: false } }))
      .toBe("schuld (de begrip bestaat niet meer)".replace("de begrip", "de begrip"));
    expect(isGeanalyseerd({ tekst: "x", verwijzing: null, bronnen: [] })).toBe(false);
  });

  it("zegt bij een markering die nog een voorstel is dat voorbehoud, en bewaart het niet (fase 5c)", () => {
    const b = { tekst: "", verwijzing: { soort: "markering" as const, id: "m1", label: "betalen", bestaat: true, voorstel: true },
                bronnen: [], stand: "geanalyseerd" as const };
    expect(isGeanalyseerd(b)).toBe(true);
    expect(rustOpVoorstel(b)).toBe(true);
    expect(rustOpVoorstel({ ...b, verwijzing: { ...b.verwijzing, voorstel: false } })).toBe(false);
    expect(rustOpVoorstel({ ...b, verwijzing: { ...b.verwijzing, bestaat: false } })).toBe(false);
    const s = scenario();
    s.inhoud.stappen[0].toestand_na = [b];
    expect(teBewaren(s.inhoud).stappen[0].toestand_na[0].verwijzing).toEqual({ soort: "markering", id: "m1" });
  });

  it("zet het happy scenario eerst en noemt een variant", () => {
    const v = scenario({ id: "s2", sid: "S02", nr: 2, happy: false, variant_van_sid: "S01", volgorde: 0 });
    expect(opVolgorde([v, scenario()]).map((s) => s.sid)).toEqual(["S01", "S02"]);
    expect(scenarioSoort(v)).toBe("Variant van S01");
    expect(scenarioSoort(scenario())).toBe("Happy scenario");
  });


});

describe("stap en deelvraag (G10d)", () => {
  const controle = (over: Partial<ScenarioControle> = {}): ScenarioControle => ({
    deelvragen_zonder_stap: [], stappen_zonder_deelvraag: [], scenarios_zonder_happy: [], in_orde: true,
    telling: { deelvragen: 2, stappen: 3, scenarios: 1, deelvragen_buiten_scenario: 0, stappen_buiten_werkgebied: 0 },
    ...over,
  });

  it("koppelen en losmaken vervangen de hele lijst, zonder dubbele", () => {
    expect(stapDeelvragenNa(["a"], "b", true)).toEqual(["a", "b"]);
    expect(stapDeelvragenNa(["a", "b"], "b", true)).toEqual(["a", "b"]);
    expect(stapDeelvragenNa(["a", "b"], "a", false)).toEqual(["b"]);
    expect(stapDeelvragenNa(undefined, "a", true)).toEqual(["a"]);
  });

  it("de stappen om uit te kiezen dragen hun scenario en hun deelvragen; een stap zonder id telt niet", () => {
    const s = scenario();
    s.inhoud.stappen = [{ ...s.inhoud.stappen[0], deelvragen: ["d1"] }, { ...nieuweStap("Zonder id"), id: undefined }];
    expect(stapKeuzes([s])).toEqual([{ id: "st1", nr: "S01.1", gebeurtenis: "Aanslag opgelegd", scenario_id: "s1",
      scenario: "S01 Uitstel aangevraagd", deelvragen: ["d1"] }]);
    expect(stapKeuzes(null)).toEqual([]);
    expect(stapLabel({ nr: "S01.2", gebeurtenis: "Betaald" })).toBe("S01.2 Betaald");
  });

  it("op een scenariopagina alleen de stappen van dat scenario; de deelvragen en het happy scenario gelden overal", () => {
    const c = controle({
      in_orde: false,
      deelvragen_zonder_stap: [{ id: "d1", vraag: "Wie?", soort: "direct", stap_verdwenen: false }],
      stappen_zonder_deelvraag: [
        { id: "st1", scenario_id: "s1", sid: "S01", nr: "S01.1", gebeurtenis: "A" },
        { id: "st9", scenario_id: "s2", sid: "S02", nr: "S02.1", gebeurtenis: "B" },
      ],
      scenarios_zonder_happy: [{ id: "s1", sid: "S01", naam: "x" }],
    });
    expect(signalenVoor(c, "s1")?.stappen.map((x) => x.id)).toEqual(["st1"]);
    expect(signalenVoor(c, "s1")?.aantal).toBe(3);
    expect(signalenVoor(c)?.aantal).toBe(4);
    expect(signalenVoor(controle())?.aantal).toBe(0);
    expect(signalenVoor(null)).toBeNull();
  });

  it("de stand van 1e in één regel", () => {
    expect(controleZin(controle())).toBe("Elke deelvraag hangt aan een gebeurtenis en elke gebeurtenis aan een deelvraag.");
    expect(controleZin(controle({ telling: { deelvragen: 2, stappen: 3, scenarios: 1, deelvragen_buiten_scenario: 1,
      stappen_buiten_werkgebied: 0 } }))).toMatch(/\(1 gemotiveerde uitzondering\)\.$/);
    expect(controleZin(controle({ in_orde: false,
      deelvragen_zonder_stap: [{ id: "d1", vraag: "Wie?", soort: "direct", stap_verdwenen: false }],
      stappen_zonder_deelvraag: [
        { id: "a", scenario_id: "s", sid: "S01", nr: "S01.1", gebeurtenis: "A" },
        { id: "b", scenario_id: "s", sid: "S01", nr: "S01.2", gebeurtenis: "B" },
      ],
      scenarios_zonder_happy: [{ id: "s", sid: "S01", naam: "x" }],
    }))).toBe("1 deelvraag zonder gebeurtenis · 2 gebeurtenissen zonder deelvraag · geen happy scenario");
    expect(controleZin(controle({ telling: { deelvragen: 0, stappen: 0, scenarios: 0, deelvragen_buiten_scenario: 0,
      stappen_buiten_werkgebied: 0 } }))).toMatch(/^Nog geen/);
  });

  it("de deelvragen van een stap gaan niet mee bij het opslaan van het scenario", () => {
    const s = scenario();
    s.inhoud.stappen = [{ ...s.inhoud.stappen[0], deelvragen: ["d1"] }];
    expect(teBewaren(s.inhoud).stappen[0]).not.toHaveProperty("deelvragen");
  });
});

describe("aanvullen en naspelen (G10e)", () => {
  it("kent de oordelen en signaalsoorten van de api", () => {
    expect([...OORDELEN].sort()).toEqual(enumWaarden("Oordeel"));
    expect(Object.keys(OORDEEL_LABEL).sort()).toEqual(enumWaarden("Oordeel"));
    expect(enumWaarden("SignaalSoort")).toEqual(["begrip_zonder_stap", "opnieuw_naspelen", "rechtsfeit_zonder_bron", "vervangen_begrip"]);
  });

  it("geeft lege signalen als de api ze niet meegeeft", () => {
    expect(signalenVan(null)).toEqual({ open: [], besloten: [] });
    expect(signalenVan({ signalen: { open: [], besloten: [] } }).open).toEqual([]);
  });

  it("zegt de stand van een naspeling in één regel", () => {
    expect(naspelingZin(null)).toBe("Nog niet nagespeeld.");
    const t = { klopt: 2, klopt_niet: 1, onduidelijk: 0, open: 0 };
    expect(naspelingZin({ afgerond: "2026-12-08T10:00:00Z", telling: t, scenario_revisie: 3 }))
      .toBe("Nagespeeld op revisie 3: 2 klopt, 1 klopt niet.");
    expect(naspelingZin({ afgerond: null, telling: { ...t, klopt: 0, klopt_niet: 0, open: 3 }, scenario_revisie: 3 }, true))
      .toBe("Naspelen loopt (revisie 3, nog 3 stappen open). Het scenario veranderde daarna: speel het opnieuw na.");
  });
});

describe("het stapvoorstel uit de relaties (G10e, fase 5b)", () => {
  const gevolg = {
    effect: "ontstaat" as const, grondslag: { relatie_id: "R0000000000000001", bestaat: true, label: "creëert" },
    rechtsbetrekking: { tekst: "de verplichting tot betaling", verwijzing: { soort: "markering" as const, id: "rb1", bestaat: true, label: "x" },
      bronnen: [], stand: "geanalyseerd" as const },
    relatie: { type: "creeert", leesvorm: "creëert", stand: "voorstel" as const, herkomst: "agent" },
  };
  const deel = (over: Partial<StapDeel> = {}): StapDeel => ({ toestand_voor: [], toestand_na: [], rechtsgevolgen: [], ...over });
  const voorstel = (overTeNemen: boolean): ScenarioVoorstel => ({
    scenario_id: "s1", sid: "S01", revisie: 2, status: "concept",
    telling: { stappen: 1, met_voorstel: 1, met_gat: 0, over_te_nemen: overTeNemen ? 1 : 0 },
    stappen: [{ stap_id: "st1", nr: "S01.1", gebeurtenis: "Aanslag opgelegd", toen: deel(), verschillen: [], gaten: [],
      voorstel: deel({ rechtsgevolgen: [gevolg] }),
      overnemen: deel({ rechtsgevolgen: [gevolg], toestand_na: [{ ...gevolg.rechtsbetrekking, relatie_stand: "voorstel" }] }),
      over_te_nemen: overTeNemen }],
  });

  it("neemt per stap de velden uit `overnemen` over, en bewaart ze in de contractvorm", () => {
    const i = scenario().inhoud;
    const uit = metVoorstel(i, voorstel(true));
    expect(uit.stappen[0].rechtsgevolgen).toHaveLength(1);
    const bewaard = teBewaren(uit).stappen[0];
    expect(bewaard.rechtsgevolgen[0]).toEqual({ effect: "ontstaat", grondslag: { relatie_id: "R0000000000000001" },
      rechtsbetrekking: { tekst: "de verplichting tot betaling", verwijzing: { soort: "markering", id: "rb1" }, bronnen: [] } });
    expect(bewaard.toestand_na[0]).not.toHaveProperty("relatie_stand");
    // De rest van de stap blijft.
    expect(uit.stappen[0].gebeurtenis).toBe(i.stappen[0].gebeurtenis);
  });

  it("raakt geen stap zonder iets over te nemen, of buiten de keuze", () => {
    const i = scenario().inhoud;
    expect(metVoorstel(i, voorstel(false))).toEqual(i);
    expect(metVoorstel(i, voorstel(true), ["ander"])).toEqual(i);
  });

  it("zegt de stand in één zin", () => {
    expect(voorstelZin({ stappen: 3, met_voorstel: 2, met_gat: 1, over_te_nemen: 2 }))
      .toBe("2 van 3 stappen met rechtsgevolgen uit de analyse, 1 stap met een gat, 2 stappen over te nemen.");
    expect(voorstelZin({ stappen: 0, met_voorstel: 0, met_gat: 0, over_te_nemen: 0 })).toBe("Nog geen stappen.");
  });
});
