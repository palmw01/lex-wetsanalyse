/** Browserregressie voor de keuzekaart in het gesprek (plan methode-gaten fase 4a, R3-rest): de jurist kiest een lezing in
 * het gesprek, en de regelkaart toont daarna die keuze. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * en draai `node scripts/test-keuzekaart.mjs`. Met `KEUZEKAART_SCREENSHOT=<map>` maakt hij een beeld van de kaart.
 *
 * Bewaakt:
 *  - `/kies-lezing` in een werkgebied is de suggestie *Kies een lezing*: een beurt met de actie `kies_lezing` en het
 *    werkgebied, zonder onderwerp of modus (graph-qa kiest de route zonder model);
 *  - het `keuzekaart`-event zet in het gesprek de kaart met de punten van de kaart, live uit de api: per punt de lezingen
 *    met hun grondslag, de methode en de reden (dezelfde rij als op de regelkaart, `PuntRij`);
 *  - het besluit gaat naar de ene besluitroute van het open punt (met de sessie van de jurist), met lezing, methode en
 *    reden; de kaart zegt daarna "alles besloten";
 *  - de regelkaart van de regel toont het punt als gekozen, met de lezing en de methode;
 *  - na herladen staat de kaart er weer, uit het bewaarde bericht, met de stand van nu;
 *  - axe (WCAG 2.2 AA) op de kaart in het gesprek.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { toetsToegankelijkheid } from "./axe.mjs";
import { SCHIL, controleerOnbekend, onbekend, sse } from "./nepApi.mjs";

/** Paden die de werkplek en de regelkaart hier aanroepen en deze test bewust niet nabootst (`nepApi.mjs`). */
const NIET_NAGEBOOTST = [
  /^GET \/api\/werkgebieden\/wg1\/kandidaten$/,
  /^GET \/api\/werkgebieden\/wg1\/begrippen$/,
  /^GET \/api\/werkgebieden\/wg1\/regels\/hierarchie$/,
  /^GET \/api\/werkgebieden\/wg1\/regels\/r4\/revisies$/,
  /^GET \/api\/werkgebieden\/wg1\/regels\/r4\/kaart-voorstellen$/,
  /^GET \/api\/begrippen$/,
];

const base = process.env.TEST_URL || "http://localhost:3109";
const beelden = process.env.KEUZEKAART_SCREENSHOT;
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
// Een eigen context: axe opent voor zijn eindberekening een tweede pagina, en dat mag niet in die van `browser.newPage()`.
const page = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
const errors = [], runs = [], besluiten = [], bewaard = [];
page.on("pageerror", (e) => errors.push(e.message));
await page.context().addCookies(await sessieCookies(base));
await page.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));

const nu = "2026-12-08T10:00:00Z";
const wg = { id: "wg1", naam: "Termijnen", status: "in_voorbereiding", revisie: 1, peildatum: null, aangemaakt_door: "t",
  aangemaakt: nu, gewijzigd: nu, analysevraag: "Hoe hoog is een termijnbedrag?", afbakening: "", aanleiding: "", context: "",
  doel: "", praktijkvoorbeeld: "", deelvragen: [], bronnen: [] };

/** Het open punt zoals `open_punt_store._punt` het geeft: een interpretatiekeuze op regel R4, voorgelegd door Lex. */
const punt = {
  id: "op1", werkgebied_id: "wg1", status: "open", revisie: 1, soort: "interpretatiekeuze", soort_naam: "interpretatiekeuze",
  herkomst: "lex", keuze: null, geadresseerde: "intern",
  inhoud: { soort: "interpretatiekeuze", vraag: "Telt een gedeeltelijke betaling als termijn?", toelichting: "",
    hangt_aan: [{ soort: "regel", id: "r4", geval: "", bestaat: true }],
    lezingen: [
      { label: "A", omschrijving: "Ja, elke betaling telt.", grondslag: [{ soort: "markering", id: "el-r4", label: "art. 9 lid 1" }] },
      { label: "B", omschrijving: "Nee, alleen het volle termijnbedrag.", grondslag: [] }],
    te_toetsen: [] },
};

/** De kaart die graph-qa stuurt (`agent/keuzekaart.py`): alleen id's, de vraag en de soort; de lezingen haalt de werkplek. */
const KAART = { werkgebied_id: "wg1", werkgebied_naam: "Termijnen", regel: { id: "r4", naam: "R4 Termijnbedrag" },
  punten: [{ id: "op1", soort: "interpretatiekeuze", soort_naam: "interpretatiekeuze", vraag: punt.inhoud.vraag }], open: 1, melding: "" };
const ZIN = "Bij regel *R4 Termijnbedrag* staat 1 keuze open. Kies per punt een lezing, de methode en je reden; ik kies niet voor je. Je besluit geldt meteen voor de regel.";

/** De regel zoals `regel_store` hem geeft (ADR-021): inhoud v2, passages, relaties, de smalle poort. */
const regel = {
  id: "r4", werkgebied_id: "wg1", status: "concept", revisie: 1, herkomst: "import", opvolger_van: null, vervangen_door: null,
  naam: "R4 Termijnbedrag", stand: { status: "te_doen", reden: "Beoordelen en accorderen." },
  inhoud: { soort: "rekenregel", regelbegrip_id: "rb4", uitvoer_begrip_id: "tb", onderwerp_begrip_id: "", tijd_begrip_id: "",
    lidwoord: "het", gevallen: [{ label: "", voorwaarden: null, uitkomst: [{ soort: "waarde", waarde: "twaalf" }] }],
    voorbeelden: [], uitleg: "", toelichting: "", eigenaar: "", geldig_vanaf: "", geldig_tot: "", interpretatiebronnen: [] },
  regeltekst: { tekst: "Het termijnbedrag moet berekend worden als twaalf.", markdown: "Het _termijnbedrag_ moet berekend worden als twaalf.",
    gevallen: [] },
  passages: [],
  relaties: { uitvoer: { id: "tb", naam: "termijnbedrag", status: "geaccordeerd" }, invoer: [], parameters: [], afgeleid_door: [],
    invoer_van: [] },
  voorspellingen: [], poort: { mag: false, redenen: [{ code: "grondslag", melding: "De regel rust nog op geen beoordeelde passage." }] },
  signalen: [], aangemaakt_door: "import", aangemaakt: nu, gewijzigd: nu, geaccordeerd_door: null, geaccordeerd_op: null,
};

await page.route("**/api/**", async (route) => {
  const req = route.request(), url = new URL(req.url()), p = url.pathname, m = req.method();
  if (p.startsWith("/api/auth/")) return route.continue();
  if (p === "/api/annotatie/run") {
    if (m === "GET") return route.fulfill({ json: null });
    runs.push(req.postDataJSON());
    return route.fulfill({ json: { run_id: "live", conversation_id: req.postDataJSON().conversation_id, status: "loopt" } });
  }
  if (p === "/api/annotatie/run/live/events") {
    // Zoals graph-qa `nodes/keuzekaart.py`: de kaart, de vaste zin, een oordeel van de code, en het bericht bewaard.
    bewaard.push({ rol: "assistant", tekst: ZIN, denk: "", bronnen: [], run_id: "live", keuzekaart: KAART });
    return route.fulfill({ contentType: "text/event-stream", body: sse([
      { type: "keuzekaart", keuzekaart: KAART }, { type: "token", content: ZIN },
      { type: "grounding", grounded: true, cited: 0, unsupported: [], niet_letterlijk: [], niveau: "onbepaald", door: "code" },
      { type: "done" }]) });
  }
  if (p === "/api/werkgebieden/wg1") return route.fulfill({ json: wg });
  if (p === "/api/werkgebieden" && m === "GET") return route.fulfill({ json: { werkgebieden: [wg] } });
  if (p === "/api/werkgebieden/wg1/open-punten" && m === "GET") {
    const aan = url.searchParams.get("aan");
    if (aan) {
      assert.equal(aan, "regel");
      assert.equal(url.searchParams.get("aan_id"), "r4");
    }
    return route.fulfill({ json: { open_punten: [punt] } });
  }
  const besluit = p.match(/^\/api\/werkgebieden\/wg1\/open-punten\/(\w+)\/besluit$/);
  if (besluit && m === "POST") {
    const body = req.postDataJSON();
    besluiten.push({ id: besluit[1], body });
    if (body.verwachte_revisie !== punt.revisie) return route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict" } } });
    punt.keuze = { gekozen: body.gekozen, motivering: body.motivering, methode: body.methode, door: "browser-test", op: nu };
    punt.status = "gekozen";
    punt.revisie += 1;
    return route.fulfill({ json: punt });
  }
  if (p === "/api/werkgebieden/wg1/regels" && m === "GET") return route.fulfill({ json: { regels: [regel] } });
  if (p === "/api/werkgebieden/wg1/regels/r4" && m === "GET") return route.fulfill({ json: regel });
  const gesprek = p.match(/^\/api\/gesprekken\/(g\d)$/);
  if (gesprek) return route.fulfill({ json: { id: gesprek[1], titel: "Keuzes", werkgebied_id: "wg1",
    berichten: [{ rol: "user", tekst: "Kies een lezing", denk: "", bronnen: [] }, ...bewaard] } });
  if (p === "/api/gesprekken" && m === "POST") return route.fulfill({ status: 201, json: { id: "g1", titel: "", berichten: [] } });
  if (p === "/api/gesprekken") return route.fulfill({ json: [] });
  if (p.endsWith("/berichten") && m === "POST") return route.fulfill({ json: { id: 1 } });
  if (p.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
  if (p.endsWith("/capabilities")) return route.fulfill({ json: { samenhang: false } });
  return onbekend(route, { stil: [...SCHIL, ...NIET_NAGEBOOTST], leeg: {}, stilStatus: 404 });
});

try {
  // --- In het werkgebied: /kies-lezing is de suggestie, een beurt met alleen de actie en het werkgebied ---
  await page.goto(`${base}/workbench?werkgebied=wg1`);
  const veld = page.locator('[data-tour="invoer"] textarea');
  await veld.fill("/kies-lezing");
  await page.locator("[data-commandomenu]").getByRole("option").filter({ hasText: "/kies-lezing" }).waitFor();
  await veld.press("Enter");
  for (let i = 0; i < 100 && !runs.length; i++) await page.waitForTimeout(50);
  assert.equal(runs[0]?.actie, "kies_lezing");
  assert.equal(runs[0].werkgebied_id, "wg1");
  assert.equal(runs[0].modus, undefined, "geen adviesvraag");
  assert.equal(runs[0].onderwerp, undefined, "de actie kiest de route, geen onderwerp");

  // --- De kaart in het gesprek: het punt met de lezingen en hun grondslag, live uit de api ---
  const kaart = page.locator("[data-keuzekaart=wg1]");
  await kaart.waitFor();
  assert.match(await kaart.innerText(), /Open punten bij R4 Termijnbedrag/);
  const rij = kaart.locator("[data-open-punt=op1]");
  await rij.getByText("Telt een gedeeltelijke betaling als termijn?", { exact: true }).waitFor();
  assert.ok(await rij.getByText("Lezing A").first().isVisible());
  await rij.getByText("Waarop lezing A rust (1)").click();
  assert.equal(await rij.getByRole("link", { name: "art. 9 lid 1" }).getAttribute("href"), "/annotaties/element/el-r4?werkgebied=wg1");
  // Een antwoord uit code: geen controlemelding eronder.
  assert.equal(await page.locator('[data-tour="grounding"]').count(), 0);
  await toetsToegankelijkheid(page, "keuzekaart in het gesprek", { binnen: "[data-keuzekaart]" });
  if (beelden) await kaart.screenshot({ path: `${beelden}/keuzekaart-1440.png` });

  // --- De jurist kiest: lezing, methode en reden; het besluit gaat naar de route van het open punt ---
  await rij.locator("[data-besluit-vastleggen]").click();
  await rij.getByText("Kies een lezing.").waitFor();
  await rij.getByRole("radio").nth(1).check();
  await rij.getByLabel("Waarom deze lezing").fill("Lid 1 spreekt van het termijnbedrag.");
  await rij.getByLabel("Methode van de interpretatie").selectOption("grammaticaal");
  await rij.locator("[data-besluit-vastleggen]").click();
  await kaart.getByText("alles besloten").waitFor();
  assert.deepEqual(besluiten, [{ id: "op1", body: { verwachte_revisie: 1, gekozen: "B", motivering: "Lid 1 spreekt van het termijnbedrag.",
    methode: "grammaticaal" } }]);
  await kaart.locator('[data-open-punt=op1][data-status="gekozen"]').waitFor();

  // --- De regelkaart toont de keuze ---
  await page.goto(`${base}/werkgebieden/wg1/regels/r4`);
  const opKaart = page.locator('[data-open-punten] [data-open-punt=op1][data-status="gekozen"]');
  await opKaart.waitFor();
  await opKaart.getByText("Lezing B (grammaticaal): Lid 1 spreekt van het termijnbedrag.").waitFor();

  // --- Na herladen staat de kaart er weer, met de stand van nu ---
  await page.goto(`${base}/workbench?gesprek=g1`);
  const terug = page.locator("[data-keuzekaart=wg1]");
  await terug.locator('[data-open-punt=op1][data-status="gekozen"]').waitFor();
  assert.equal(runs.length, 1, "herladen start geen beurt");

  assert.deepEqual(errors, []);
  controleerOnbekend();
  console.log("Browser OK: /kies-lezing als beurt met de actie, de keuzekaart in het gesprek met de lezingen en hun grondslag, het besluit van de jurist via de besluitroute, de keuze op de regelkaart, de kaart na herladen, en axe.");
} finally {
  await browser.close();
}
