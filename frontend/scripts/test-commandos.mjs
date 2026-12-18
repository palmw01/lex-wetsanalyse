/** Browserregressie voor de `/commando's` in het invoerveld (`lib/commandos.ts`). Op de echte Next-UI met een gemockte
 * BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * en draai `node scripts/test-commandos.mjs`.
 *
 * Bewaakt:
 *  - `/` vooraan opent het menu (een combobox met een listbox); de suggestierij wijkt;
 *  - `/dee` + Enter verstuurt precies wat de suggestie *Stel deelvragen voor* verstuurt: dezelfde tekst en `actie`,
 *    zonder modus of doel – graph-qa kiest dan zonder model;
 *  - ↓ kiest een volgende regel, Tab vult de naam aan, Escape sluit het menu en laat de tekst staan;
 *  - een onbekend commando zegt dat, en Enter verstuurt de tekst gewoon als vraag (zonder actie);
 *  - bij een deelvraag als onderwerp zijn het de commando's van de deelvraag; de eerste regel is de beste treffer (de
 *    kortste naam die met het getypte begint), draagt "Enter", en Enter voert hem uit;
 *  - `/help` zet het overzicht van alle commando's in het gesprek (zonder beurt): wat hier kan, en ingeklapt wat elders kan
 *    met de reden; een klik zet een commando in het veld. `/nieuw` begint een leeg gesprek, zonder beurt;
 *  - op een telefoon (375 px, touch) past het menu en zijn de regels minstens 44 px hoog; het overzicht van `/help` past ook;
 *  - een lijstcommando (`/regelingen`, `lib/lijst.ts`) staat ook zonder werkgebied in het menu, start een beurt met alleen
 *    de actie, zet een kaartje in het gesprek en de lijst naast het gesprek (zoeken filtert de rijen), en `/help` noemt het
 *    als lijst zonder model;
 *  - `/graaf` opent de tellingen met de hele kennisgraaf als tweede weergave (Tekst | Graaf), zonder antwoord eromheen:
 *    geen samenhang opgehaald, geen schakelaar *Dit antwoord*.
 *
 * Met `COMMANDO_SCREENSHOT=<map>` schrijft hij het overzicht van `/help` weg op 1440 en 390 px, en de lijst op 1440 px.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { enkel, totDat, voerCommandoUit } from "./wacht.mjs";
import { zichtbareTekst } from "./zichtbareTekst.mjs";
import { SCHIL, controleerOnbekend, onbekend, sse } from "./nepApi.mjs";

/** Paden die de werkplek hier aanroept en deze test bewust niet nabootst (`nepApi.mjs`); al het andere is een fout. */
const NIET_NAGEBOOTST = [];

const base = process.env.TEST_URL || "http://localhost:3109";
const beelden = process.env.COMMANDO_SCREENSHOT;
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
await context.addCookies(await sessieCookies(base));
const errors = [], runs = [];
let graafGehaald = 0, samenhangGehaald = 0;

const nu = "2026-10-20T10:00:00+00:00";
const wg = { id: "wg1", naam: "Invordering", status: "in_voorbereiding", revisie: 1, peildatum: null, aangemaakt_door: "t",
  aangemaakt: nu, gewijzigd: nu, analysevraag: "Wanneer is een aanslag invorderbaar?", afbakening: "", aanleiding: "",
  context: "", doel: "", praktijkvoorbeeld: "", bronnen: [],
  deelvragen: [{ id: "d1", vraag: "Wanneer vervalt de termijn?", volgorde: 0, status: "actief", herkomst: "analist", reden: "",
    aangemaakt_door: "t", aangemaakt: nu, bronnen: [], begrippen: [] }] };
const leeg = { denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" };
/** De stand van de graaf (`/graaf`): tellingen, met de hele kennisgraaf als tweede weergave. */
const GRAAF = {
  soort: "graaf", titel: "Stand van de kennisgraaf", eenheid: ["telling", "tellingen"], bron: "de kennisgraaf", peildatum: "2026-11-28",
  toelichting: "", kenmerken: [{ sleutel: "aantal", label: "Aantal" }], graaf: "kennisgraaf",
  rijen: [{ id: "regelingen", titel: "Regelingen", waarden: { aantal: 2 } }, { id: "artikelen", titel: "Artikelen", waarden: { aantal: 3 } }],
};
const knoop = (id, soort, label) => ({ id, soort, label, tekst: "", klasse: "", lifecycle: "", element_id: "", bwb_id: id.split(":")[2],
  artikel: "", lid: "", rand: false });
const KENNISGRAAF = { schema_versie: 1, versie: "proef", regelingen: [],
  knopen: [knoop("urn:bwb:BWBR0004770", "regeling", "Invorderingswet 1990"), knoop("urn:bwb:BWBR0004770:artikel:9", "artikel", "Artikel 9"),
    knoop("urn:bwb:BWBR0005537", "regeling", "Algemene wet bestuursrecht"), knoop("urn:bwb:BWBR0005537:artikel:4%3A124", "artikel", "Artikel 4:124")],
  relaties: [{ bron: "urn:bwb:BWBR0004770", doel: "urn:bwb:BWBR0004770:artikel:9", soort: "bevat", groep: "structuur", anker_tekst: "" },
    { bron: "urn:bwb:BWBR0005537", doel: "urn:bwb:BWBR0005537:artikel:4%3A124", soort: "bevat", groep: "structuur", anker_tekst: "" },
    { bron: "urn:bwb:BWBR0004770:artikel:9", doel: "urn:bwb:BWBR0005537:artikel:4%3A124", soort: "verwijst_naar", groep: "verwijzingen", anker_tekst: "artikel 4:124" }] };
/** De lijst die graph-qa op `/regelingen` stuurt (`bronmodel.lijsten.Lijst`). */
const REGELINGEN = {
  soort: "regelingen", titel: "Regelingen in de kennisgraaf", eenheid: ["regeling", "regelingen"], bron: "de kennisgraaf",
  peildatum: "2026-11-28", toelichting: "De geldende versie is de toestand die de importer heeft opgehaald.",
  kenmerken: [{ sleutel: "bwb_id", label: "BWB-id" }, { sleutel: "soort", label: "Soort" }, { sleutel: "artikelen", label: "Artikelen" }],
  rijen: [
    { id: "BWBR0005537", titel: "Algemene wet bestuursrecht", sub: "Awb", waarden: { bwb_id: "BWBR0005537", soort: "wet", artikelen: 120 },
      doel: { soort: "bron", id: "urn:bwb:BWBR0005537" } },
    { id: "BWBR0004770", titel: "Invorderingswet 1990", sub: "IW 1990, Iw", waarden: { bwb_id: "BWBR0004770", soort: "wet", artikelen: 1800 },
      doel: { soort: "bron", id: "urn:bwb:BWBR0004770" } },
  ],
};
const gesprekken = {
  g5: [
    { rol: "user", tekst: "Kunnen we een werkgebied samenstellen?", ...leeg },
    { rol: "assistant", tekst: "Het werkgebied staat er.", ...leeg, run_id: "w1",
      artefact: { soort: "werkgebied", ref: { werkgebied_id: "wg1" }, titel: "Invordering" } },
  ],
};

async function opzet(page) {
  page.on("pageerror", (e) => errors.push(e.message));
  await page.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));
  await page.route("**/api/**", async (route) => {
    const req = route.request(), url = new URL(req.url()), p = url.pathname, m = req.method();
    if (p.startsWith("/api/auth/")) return route.continue();
    if (p === "/api/annotatie/run") {
      if (m === "GET") return route.fulfill({ json: null });
      runs.push(req.postDataJSON());
      return route.fulfill({ json: { run_id: "live", conversation_id: req.postDataJSON().conversation_id, status: "loopt" } });
    }
    if (p === "/api/annotatie/run/live/events") {
      // Een lijstcommando: de lijst uit de code, dan de vaste zin (graph-qa `nodes/lijst.py`).
      const lijst = { regelingen: REGELINGEN, graaf: GRAAF }[runs.at(-1)?.actie];
      return route.fulfill({ contentType: "text/event-stream", body: sse(lijst
        ? [{ type: "lijst", lijst }, { type: "token", content: `${lijst.titel}: ${lijst.rijen.length} ${lijst.eenheid[1]}.` },
          // Zoals graph-qa: niets getoetst, de tekst komt uit de code (`antwoord_uit_code`).
          { type: "grounding", grounded: true, cited: 0, unsupported: [], niet_letterlijk: [], niveau: "onbepaald", door: "code" },
          { type: "done" }]
        : [{ type: "token", content: "Goed." }, { type: "done" }]) });
    }
    if (p === "/api/werkgebieden/wg1") return route.fulfill({ json: wg });
    if (p === "/api/annotatie/v2/capabilities") return route.fulfill({ json: { schema_versie: 2, bronnodes_actief: true, samenhang: true } });
    if (p === "/api/annotatie/v2/graaf") {
      // De annotaties zijn een eigen, klein deel (`lib/graaf/data.ts`); de wettekst is de lading die telt.
      if (new URL(route.request().url()).searchParams.get("deel") === "annotaties")
        return route.fulfill({ json: { schema_versie: 1, versie: KENNISGRAAF.versie, knopen: [], relaties: [], relaties_weggelaten: 0 } });
      graafGehaald += 1;
      return route.fulfill({ json: KENNISGRAAF });
    }
    if (p.startsWith("/api/annotatie/v2/samenhang")) { samenhangGehaald += 1; return route.fulfill({ status: 500, json: {} }); }
    if (p === "/api/werkgebieden/wg1/kandidaten") return route.fulfill({ json: { kandidaten: [], run: null } });
    const gesprek = p.match(/^\/api\/gesprekken\/(g\d)$/);
    if (gesprek) return route.fulfill({ json: { id: gesprek[1], titel: "Test", werkgebied_id: "wg1", berichten: gesprekken[gesprek[1]] ?? [] } });
    if (p === "/api/gesprekken" && m === "POST") return route.fulfill({ status: 201, json: { id: "g2", titel: "", berichten: [] } });
    if (p === "/api/gesprekken") return route.fulfill({ json: [] });
    if (p.endsWith("/berichten") && m === "POST") return route.fulfill({ json: { id: 1 } });
    if (p.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
    if (p.endsWith("/capabilities")) return route.fulfill({ json: { samenhang: false } });
    return onbekend(route, { stil: [...SCHIL, ...NIET_NAGEBOOTST], leeg: [] });
  });
}

const wachtOp = (_page, n) => totDat(() => runs.length >= n, { timeout: 5000, bericht: `${n} runs (nu ${runs.length})` });

try {
  const page = await context.newPage();
  await opzet(page);
  const veld = page.locator('[data-tour="invoer"] textarea');
  const menu = page.locator("[data-commandomenu]");
  const regels = menu.getByRole("option");

  // --- In een werkgebied: `/` opent het menu, de suggestierij wijkt ---
  await page.goto(`${base}/workbench?werkgebied=wg1`);
  // Na het laden staat de suggestierij kort dubbel (allebei verborgen); wacht tot er één in beeld is.
  await enkel(page.getByTestId("vraag-suggesties"));
  assert.equal(await veld.getAttribute("role"), null, "zonder / een gewoon tekstveld");
  await veld.fill("/");
  await menu.waitFor();
  assert.equal(await page.getByTestId("vraag-suggesties").count(), 0, "het menu staat op de plek van de suggesties");
  assert.equal(await veld.getAttribute("role"), "combobox");
  assert.equal(await veld.getAttribute("aria-expanded"), "true");
  assert.ok((await regels.count()) > 10, "alle commando's van het werkgebied");

  // --- /dee + Enter = de suggestie *Stel deelvragen voor* ---
  await veld.fill("/dee");
  assert.deepEqual(await regels.locator("span.font-mono").allTextContents(), ["/deelvragen", "/annoteer-deelvragen"]);
  assert.equal(await veld.getAttribute("aria-activedescendant"), await regels.first().getAttribute("id"));
  await veld.press("Enter");
  await wachtOp(page, 1);
  assert.deepEqual(runs[0], { question: "Stel deelvragen voor", conversation_id: "g2", werkgebied_id: "wg1", actie: "deelvragen_voorstellen" });
  assert.equal(await veld.inputValue(), "");
  await page.getByText("Goed.").waitFor();

  // --- ↓, Tab en Escape ---
  await veld.fill("/annoteer");
  await veld.press("ArrowDown");
  assert.equal(await regels.nth(1).getAttribute("aria-selected"), "true");
  await veld.press("Tab");
  assert.equal(await veld.inputValue(), "/annoteer-deelvragen", "Tab vult aan, verstuurt niets");
  await veld.press("Escape");
  await menu.waitFor({ state: "detached" });
  assert.equal(await veld.inputValue(), "/annoteer-deelvragen", "Escape laat de tekst staan");
  assert.equal(runs.length, 1);

  // --- Onbekend: Enter verstuurt de tekst als vraag ---
  await veld.fill("/xyzq");
  await page.locator("[data-geen-commando]").waitFor();
  await veld.press("Enter");
  await wachtOp(page, 2);
  assert.equal(runs[1].question, "/xyzq");
  assert.equal(runs[1].actie, undefined, "geen commando: geen actie");
  await page.getByText("Goed.").nth(1).waitFor();

  // --- /help zet het overzicht in het gesprek, zonder beurt; /nieuw begint een leeg gesprek zonder beurt ---
  await voerCommandoUit(veld, "/help");
  const overzicht = page.locator("[data-commando-overzicht]");
  await overzicht.waitFor();
  assert.equal(await veld.inputValue(), "", "het veld is leeg: /help opent het menu niet opnieuw");
  assert.equal(await menu.count(), 0);
  assert.equal(runs.length, 2, "/help is geen beurt");
  const hier = await overzicht.locator("section [data-commando]").evaluateAll((rs) => rs.map((r) => r.getAttribute("data-commando")));
  assert.ok(hier.includes("/deelvragen") && hier.includes("/help") && hier.includes("/nieuw"), `hier: ${hier.join(" ")}`);
  assert.match(await zichtbareTekst(overzicht.locator('section [data-commando="/deelvragen"]')), /start een beurt van Lex/);
  assert.match(await zichtbareTekst(overzicht.locator('section [data-commando="/nieuw"]')), /geen beurt/);
  // Wat hier niet kan: ingeklapt per context, met de reden – ook /bron zonder bron om om te zetten.
  const deelvraagGroep = overzicht.locator('[data-commando-groep="deelvraag"]');
  assert.equal(await deelvraagGroep.getAttribute("open"), null, "ingeklapt");
  await deelvraagGroep.locator("summary").click();
  await deelvraagGroep.getByText("Vraag Lex bij een deelvraag").waitFor();
  assert.ok(await deelvraagGroep.locator('[data-commando="/scherper"]').count());
  assert.ok(await overzicht.locator('[data-commando-groep^="niet:"] [data-commando="/bron"]').count(), "/bron staat er met de reden");
  // Een klik zet het commando in het veld; er start niets.
  await overzicht.locator('section [data-commando="/deelvragen"] button').click();
  assert.equal(await veld.inputValue(), "/deelvragen");
  await menu.waitFor();
  assert.equal(runs.length, 2, "een klik verstuurt niets");
  await voerCommandoUit(veld, "/nieuw");
  // Het vorige gesprek is weg: geen antwoord van Lex meer in de thread. (De tekst "Stel deelvragen voor" blijft wel: in een
  // leeg gesprek in het werkgebied staat die weer als suggestie.)
  await page.getByText("Goed.").first().waitFor({ state: "detached" });
  assert.equal(await page.getByText("Goed.").count(), 0, "het nieuwe gesprek is leeg");
  await page.getByTestId("vraag-suggesties").locator('[data-actie="deelvragen_voorstellen"]').waitFor();
  assert.equal(runs.length, 2, "/nieuw is geen beurt");
  assert.equal(new URL(page.url()).searchParams.get("werkgebied"), "wg1", "het nieuwe gesprek blijft in het werkgebied");

  // --- Een deelvraag als onderwerp: de commando's van de deelvraag ---
  await page.goto(`${base}/workbench?werkgebied=wg1&vraag=deelvraag%3Ad1&vraag_label=${encodeURIComponent("Wanneer vervalt de termijn?")}`);
  await page.locator('[data-onderwerp="deelvraag"]').waitFor();
  await veld.fill("/s");
  // Wat met "/s" begint staat voorop, de kortste naam eerst (de beste treffer, die Enter uitvoert); een commando met de
  // letter elders in de naam (/contenttoets) mag erachter. De gemarkeerde regel zegt "Enter".
  assert.deepEqual((await regels.locator("span.font-mono").allTextContents()).slice(0, 2), ["/splits", "/scherper"]);
  assert.equal(await regels.first().locator("[data-commando-enter]").innerText(), "Enter");
  assert.equal(await menu.locator("[data-commando-enter]").count(), 1, "alleen de gemarkeerde regel");
  await veld.press("Enter");
  await wachtOp(page, 3);
  assert.equal(runs[2].actie, "deelvraag_splitsen");
  assert.equal(runs[2].question, "Splits deze deelvraag");
  assert.deepEqual([runs[2].onderwerp.soort, runs[2].onderwerp.id], ["deelvraag", "d1"]);
  await page.close();

  // --- Op een telefoon: het menu past en de regels zijn groot genoeg om te tikken ---
  const mobiel = await browser.newContext({ viewport: { width: 375, height: 740 }, isMobile: true, hasTouch: true });
  await mobiel.addCookies(await sessieCookies(base));
  const tel = await mobiel.newPage();
  await opzet(tel);
  await tel.goto(`${base}/workbench?werkgebied=wg1`);
  const telVeld = tel.locator('[data-tour="invoer"] textarea');
  await telVeld.fill("/");
  const telMenu = tel.locator("[data-commandomenu]");
  await telMenu.waitFor();
  const vak = await telMenu.boundingBox();
  assert.ok(vak && vak.x >= 0 && vak.x + vak.width <= 375, `het menu past op 375 px (${JSON.stringify(vak)})`);
  const regel = await telMenu.getByRole("option").first().boundingBox();
  assert.ok(regel && regel.height >= 43.5, `een regel is minstens 44 px hoog, op een subpixel na (${regel?.height})`);
  // Eén regel per commando, zoals het slash-menu van Claude: de hulp kapt af, de rij groeit niet mee.
  const hoogtes = await telMenu.getByRole("option").evaluateAll((rijen) => rijen.map((r) => r.getBoundingClientRect().height));
  assert.ok(Math.max(...hoogtes) <= 48, `elke regel is één regel hoog (${hoogtes.join(", ")})`);
  const hulp = telMenu.locator("[data-commando-hulp]").first();
  assert.equal(await hulp.evaluate((el) => getComputedStyle(el).textOverflow), "ellipsis");
  assert.ok((await telMenu.getByRole("option").first().getAttribute("title"))?.length, "de hulp voluit in de tooltip");
  const breedte = await tel.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(breedte <= 375, `geen horizontale scroll (${breedte})`);
  // Het overzicht van /help past ook op een telefoon, en een commando is groot genoeg om te tikken.
  await telVeld.fill("/help");
  await telMenu.getByRole("option").filter({ hasText: "/help" }).tap();
  const telOverzicht = tel.locator("[data-commando-overzicht]");
  await telOverzicht.waitFor();
  const ovVak = await telOverzicht.boundingBox();
  assert.ok(ovVak && ovVak.x >= 0 && ovVak.x + ovVak.width <= 375, `het overzicht past op 375 px (${JSON.stringify(ovVak)})`);
  const knop = await telOverzicht.locator("[data-commando] button").first().boundingBox();
  assert.ok(knop && knop.height >= 43.5, `een commando is minstens 44 px hoog, op een subpixel na (${knop?.height})`);
  assert.ok((await tel.evaluate(() => document.documentElement.scrollWidth)) <= 375, "geen horizontale scroll met het overzicht");
  await telVeld.fill("/");
  await telMenu.getByRole("option").filter({ hasText: "/deelvragen" }).tap();
  for (let i = 0; i < 100 && runs.length < 4; i++) await tel.waitForTimeout(50);
  assert.equal(runs[3]?.actie, "deelvragen_voorstellen", "een tik voert uit");
  await mobiel.close();

  // --- Een lijstcommando, ook zonder werkgebied: de actie alleen, een kaartje, en de lijst naast het gesprek ---
  const lp = await context.newPage();
  await opzet(lp);
  await lp.goto(`${base}/workbench`);
  const lVeld = lp.locator('[data-tour="invoer"] textarea');
  await lVeld.fill("/regeli");
  const lMenu = lp.locator("[data-commandomenu]");
  await lMenu.waitFor();
  assert.deepEqual(await lMenu.getByRole("option").locator("span.font-mono").allTextContents(), ["/regelingen"]);
  await lVeld.press("Enter");
  for (let i = 0; i < 100 && runs.length < 5; i++) await lp.waitForTimeout(50);
  assert.equal(runs[4].question, "/regelingen");
  assert.equal(runs[4].actie, "regelingen");
  assert.equal(runs[4].werkgebied_id, undefined, "een lijst hoort bij geen werkgebied");
  assert.equal(runs[4].modus, undefined);
  await lp.getByTestId("lijst-kaartje").waitFor();
  assert.match(await zichtbareTekst(lp.getByTestId("lijst-kaartje")), /Bekijk de 2 regelingen/);
  // Een lijst uit code beweert niets: geen melding van de brongetrouwheid (acceptatie 3 dec 2026).
  assert.equal(await lp.locator('[data-tour="grounding"]').count(), 0, "geen controlemelding onder een lijst uit code");
  const paneel = lp.locator('[data-context-paneel="lijst"]');
  await paneel.waitFor();
  assert.equal(await paneel.locator("[data-lijst-rij]").count(), 2);
  assert.match(await paneel.locator('[data-lijst-rij="BWBR0004770"]').innerText(), /Artikelen: 1\.800/);
  // Bij een korte lijst geen zoekveld; sorteren kan wel, in de werkplek zelf: er start niets.
  assert.equal(await paneel.locator("[data-lijst-zoek]").count(), 0, "twee rijen: geen zoekveld");
  await paneel.locator("[data-lijst-sorteer=artikelen]").click();
  assert.deepEqual(await paneel.locator("[data-lijst-rij]").evaluateAll((rs) => rs.map((r) => r.getAttribute("data-lijst-rij"))),
    ["BWBR0004770", "BWBR0005537"], "de meeste artikelen eerst");
  assert.equal(runs.length, 5);
  await voerCommandoUit(lVeld, "/help");
  const lOverzicht = lp.locator("[data-commando-overzicht]");
  await lOverzicht.waitFor();
  assert.match(await zichtbareTekst(lOverzicht.locator('section [data-commando="/regelingen"]')), /zonder model/);
  assert.equal(runs.length, 5, "/help is geen beurt");
  if (beelden) {
    await lp.setViewportSize({ width: 1440, height: 1000 });
    await paneel.screenshot({ path: `${beelden}/lijst-regelingen-1440.png` });
  }

  // --- /graaf: de tellingen eerst, de hele kennisgraaf als tweede weergave, zonder antwoord eromheen ---
  await voerCommandoUit(lVeld, "/graaf");
  for (let i = 0; i < 100 && runs.length < 6; i++) await lp.waitForTimeout(50);
  assert.equal(runs[5].actie, "graaf");
  const gPaneel = lp.locator('[data-context-paneel="lijst"]');
  await gPaneel.locator('[data-lijst="graaf"]').waitFor();
  assert.equal(await gPaneel.locator("[data-lijst-rij]").count(), 2, "de tellingen eerst");
  assert.equal(graafGehaald, 0, "de graaf laadt pas als je hem opent");
  await gPaneel.locator('[data-weergave-tab="graaf"]').click();
  const graaf = gPaneel.locator('[data-testid="samenhang-graaf"][data-bereik="kennisgraaf"][data-gereed="true"]');
  await graaf.waitFor({ timeout: 20000 });
  assert.equal(graafGehaald, 1, "de hele kennisgraaf één keer opgehaald");
  assert.equal(samenhangGehaald, 0, "geen samenhang: er is geen antwoord");
  assert.equal(await gPaneel.getByRole("group", { name: "Wat de graaf toont" }).count(), 0, "geen schakelaar Dit antwoord");
  assert.match(await gPaneel.getByRole("heading", { name: /^De hele kennisgraaf/ }).innerText(), /De hele kennisgraaf/);
  assert.match(await gPaneel.innerText(), /achtergrond: terug naar de hele kennisgraaf/, "geen bepaling om naar terug te gaan");
  // De tekenaar draagt de hele kennisgraaf: alle knopen staan erin (geen antwoord om op in te zoomen).
  assert.equal(Number(await gPaneel.getByTestId("graaf-tekenaar").getAttribute("data-knopen")), KENNISGRAAF.knopen.length);
  if (beelden) {
    await lp.waitForTimeout(1000);
    await gPaneel.screenshot({ path: `${beelden}/graaf-kennisgraaf-1440.png` });
  }
  await gPaneel.locator('[data-weergave-tab="tekst"]').click();
  await gPaneel.locator('[data-lijst="graaf"]').waitFor();
  await lp.close();

  // Beelden van het overzicht op 1440 en 390 px (de PR): een hoge viewport, zodat het hele overzicht in beeld staat.
  if (beelden) {
    for (const [breed, hoog, mobiel] of [[1440, 2000, false], [390, 3200, true]]) {
      const ctx = await browser.newContext({ viewport: { width: breed, height: hoog }, isMobile: mobiel, hasTouch: mobiel });
      await ctx.addCookies(await sessieCookies(base));
      const p = await ctx.newPage();
      await opzet(p);
      await p.goto(`${base}/workbench?werkgebied=wg1`);
      const v = p.locator('[data-tour="invoer"] textarea');
      await voerCommandoUit(v, "/help");
      const ov = p.locator("[data-commando-overzicht]");
      await ov.waitFor();
      await ov.locator('[data-commando-groep="deelvraag"] summary').click();
      await ov.evaluate((el) => el.scrollIntoView({ block: "start" }));
      await p.screenshot({ path: `${beelden}/help-overzicht-${breed}.png` });
      await ctx.close();
    }
  }

  assert.deepEqual(errors, []);
  controleerOnbekend();
  console.log("Browser OK: het commandomenu bij /, /dee + Enter als de suggestie, ↓/Tab/Escape, onbekend als vraag, /help als overzicht zonder beurt (klik zet in het veld), /nieuw zonder beurt, de commando's van een deelvraag, mobiel (375 px, 44 px, tikken), /regelingen als lijst naast het gesprek (zonder controlemelding), en /graaf met de hele kennisgraaf als tweede weergave.");
} finally {
  await browser.close();
}
