/** Browserregressie voor de deelvragen van een werkgebied (optioneel; open keuze 4) op de echte Next-UI
 * met een gemockte BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * en draai `node scripts/test-deelvragen.mjs`.
 *
 * De mock gedraagt zich als api (`api/app/werkgebied_deelvragen.py`): elke wijziging draagt de revisie en
 * geeft het werkgebied terug. De stand per deelvraag is de voortgang van haar bronselectie (spoor K): de mock
 * zegt *in behandeling* zodra er een bron bij hoort.
 * Lex stelt deelvragen voor in het gesprek (F3e); hier landen ze als voorstel bij de api.
 *
 * Bewaakt:
 *  - zelf een deelvraag toevoegen, met de revisie in beeld, en de bewerkstand als één verzoek;
 *  - geen Lex-knop op de pagina, wel *Vraag Lex* bij elke deelvraag (een link naar het gesprek);
 *  - de voorstellen van Lex geel; overnemen en afwijzen (met reden);
 *  - bronnen koppelen (geen begrippen: die horen bij het werkgebied, spoor K), en de stand per deelvraag;
 *  - weghalen met een tweede klik.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { SCHIL, controleerOnbekend, onbekend, bronselectieStand } from "./nepApi.mjs";

/** Paden die de werkplek hier aanroept en deze test bewust niet nabootst (`nepApi.mjs`); al het andere is een fout. */
const NIET_NAGEBOOTST = [];

const base = process.env.TEST_URL || "http://localhost:3109";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const errors = [], requests = [];
page.on("pageerror", (e) => errors.push(e.message));
await page.context().addCookies(await sessieCookies(base));
await page.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));

const nu = "2026-10-19T10:00:00+00:00";
const A9 = "urn:bwb:BWBR0004770:artikel:9";
const wg = { id: "wg1", naam: "Invorderbaarheid", analysevraag: "Wanneer is een aanslag invorderbaar?", afbakening: "",
  peildatum: null, status: "in_voorbereiding", revisie: 1, aangemaakt_door: "t", aangemaakt: nu, gewijzigd: nu,
  gearchiveerd: null, deelvragen: [],
  bronnen: [{ id: "s9", bron_iri: A9, label: "Artikel 9 – Invorderingswet 1990", rol: "analyseren", bereik: "onderliggend",
    reden: "", bwb_id: "BWBR0004770", snapshot_id: "s", bron_hash: "h", toegevoegd_door: "t", toegevoegd: nu }] };
const begrippen = [
  { id: "b1", status: "geaccordeerd", inhoud: { naam: "invorderbaar" } },
  { id: "b2", status: "concept", inhoud: { naam: "termijn" } },
];
let teller = 0;
const dv = (vraag, extra = {}) => ({ id: `d${++teller}`, vraag, volgorde: teller, status: "actief", herkomst: "analist", reden: "",
  aangemaakt_door: "browser-test", aangemaakt: nu, bronnen: [], begrippen: [], ...extra });
const wijzig = (f) => { f(); wg.revisie += 1; return wg; };
const bronselectie = () => ({
  werkgebied_id: "wg1", naam: wg.naam, revisie: wg.revisie, modus: "deelvragen", actief: null, volgende: null,
  alle_klaar: false, zonder_deelvraag: [], zoekdekking: { gezocht: false, verouderd: false, volledig: true, onvolledig: [], reden: "" },
  deelvragen: wg.deelvragen.filter((d) => d.status === "actief").map((d, i) => ({
    id: d.id, nr: i + 1, vraag: d.vraag, status: d.bronnen.length ? "in_behandeling" : "niet_gestart", fase: "kern",
    open_punten: [], revisie: 0, opnieuw_bekijken: false, klaar: false, kandidaten: [],
    stand: bronselectieStand(d.bronnen.length ? "in_behandeling" : "niet_gestart"),
    bronnen: d.bronnen.map((id) => ({ selectie_id: id, bron_iri: A9, label: "Artikel 9", rol: "analyseren" })),
    telling: { voorgesteld: 0, niet_gekozen: 0, uitgesloten: 0, opgenomen: d.bronnen.length }, beoordelen: { mag: false, redenen: [] },
  })),
});

await page.route("**/api/**", async (route) => {
  const req = route.request(), url = new URL(req.url()), p = url.pathname, m = req.method();
  if (p.startsWith("/api/auth/")) return route.continue();
  const body = m === "GET" || m === "DELETE" ? null : req.postDataJSON?.() ?? null;
  requests.push({ p, m, body, q: url.search });
  const revisie = body?.verwachte_revisie ?? Number(url.searchParams.get("verwachte_revisie") || 0);
  const conflict = () => route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict", melding: "Iemand anders." } } });
  if (p === "/api/werkgebieden/wg1") return route.fulfill({ json: wg });
  if (p === "/api/werkgebieden/wg1/bronselectie") return route.fulfill({ json: bronselectie() });
  if (p === "/api/werkgebieden/wg1/deelvragen" && m === "POST") {
    if (revisie !== wg.revisie) return conflict();
    return route.fulfill({ status: 201, json: wijzig(() => wg.deelvragen.push(dv(body.vraag))) });
  }
  if (p === "/api/werkgebieden/wg1/deelvragen/samen" && m === "POST") {
    if (revisie !== wg.revisie) return conflict();
    return route.fulfill({ json: wijzig(() => {
      wg.deelvragen = wg.deelvragen.filter((x) => !body.verwijderen.includes(x.id));
      for (const t of body.wijzigen) wg.deelvragen.find((x) => x.id === t.id).vraag = t.vraag;
      for (const vraag of body.nieuw) wg.deelvragen.push(dv(vraag));
    }) });
  }
  const een = p.match(/^\/api\/werkgebieden\/wg1\/deelvragen\/(d\d+)(\/koppelingen)?$/);
  if (een) {
    if (revisie !== wg.revisie) return conflict();
    const d = wg.deelvragen.find((x) => x.id === een[1]);
    if (een[2]) return route.fulfill({ json: wijzig(() => Object.assign(d, { bronnen: body.bronnen, begrippen: body.begrippen })) });
    if (m === "DELETE") return route.fulfill({ json: wijzig(() => { wg.deelvragen = wg.deelvragen.filter((x) => x !== d); }) });
    if (body.status === "afgewezen" && !body.reden) return route.fulfill({ status: 422, json: { detail: "reden" } });
    return route.fulfill({ json: wijzig(() => {
      if (body.status === "afgewezen") wg.deelvragen = wg.deelvragen.filter((x) => x !== d);
      else Object.assign(d, body.vraag ? { vraag: body.vraag } : {}, body.status ? { status: body.status } : {});
    }) });
  }
  if (p === "/api/werkgebieden/wg1/begrippen") return route.fulfill({ json: { kader_iri: "k", begrippen, primair: {} } });
  if (p.startsWith("/api/werkgebieden/wg1/")) return route.fulfill({ json: {} });
  if (p === "/api/annotatie/run") return route.fulfill({ json: null });
  if (p === "/api/gesprekken") return route.fulfill({ json: [] });
  if (p.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
  return onbekend(route, { stil: [...SCHIL, ...NIET_NAGEBOOTST], leeg: [] });
});

const sectie = () => page.locator("[data-deelvragen]");
const rij = (vraag) => sectie().locator("[data-deelvraag]", { hasText: vraag });
const stand = (vraag) => rij(vraag).locator("[data-stand]");

try {
  // De deelvragen beheer je in het dossier (spoor G2); het overzicht toont ze als rijen.
  await page.goto(`${base}/werkgebieden/wg1/artefacten/dossier`);
  await sectie().getByRole("heading", { name: "Deelvragen" }).waitFor();

  // 1. Zelf een deelvraag toevoegen; de revisie gaat mee.
  // Eén *Bewerken* voor het hele blok (5 nov 2026): geen invoerveld meer in rust, toevoegen gaat in de bewerkstand.
  assert.equal(await sectie().getByRole("textbox").count(), 0, "in rust geen invoerveld");
  await sectie().locator("[data-geen-deelvragen]").waitFor();
  await sectie().getByRole("button", { name: "Deelvragen bewerken" }).click();
  await sectie().getByLabel("Deelvraag 1", { exact: true }).fill("Wanneer is een aanslag invorderbaar?");
  await sectie().getByRole("button", { name: "Opslaan" }).click();
  await rij("Wanneer is een aanslag invorderbaar?").waitFor();
  assert.equal(requests.find((r) => r.m === "POST" && r.p.endsWith("/deelvragen/samen")).body.verwachte_revisie, 1);
  await page.waitForFunction(() => document.querySelector("[data-stand]")?.textContent === "Te doen");
  await sectie().getByText("0 van 1 deelvraag afgerond", { exact: false }).waitFor();
  assert.equal(await sectie().getByText(/geaccordeerd begrip/).count(), 0, "begrippen horen bij het werkgebied (spoor K)");

  // 2. Lex vraag je in het gesprek: geen knop in de rij, wel *Bespreek met Lex* op de pagina van de
  //    deelvraag – die opent het gesprek met de deelvraag als onderwerp.
  assert.equal(await page.getByRole("button", { name: /^Laat Lex/ }).count(), 0);
  const d1 = wg.deelvragen[0];
  assert.equal(await rij(d1.vraag).locator("[data-vraag-lex]").count(), 0);
  await page.goto(`${base}/werkgebieden/wg1`);
  await page.locator(`[data-deelvraag-rij="${d1.id}"]`).click();
  await page.waitForURL(`**/werkgebieden/wg1/deelvragen/${d1.id}`);
  assert.equal(await page.locator("[data-paginakop] [data-vraag-lex=deelvraag]").getAttribute("href"),
    `/workbench?werkgebied=wg1&vraag=deelvraag%3A${d1.id}&vraag_label=${encodeURIComponent(d1.vraag).replace(/%20/g, "+")}`);
  await page.goto(`${base}/werkgebieden/wg1/artefacten/dossier`);

  // Lex stelde in het gesprek twee deelvragen voor: geel; één overnemen, één afwijzen (pas met een reden).
  wg.deelvragen.push(dv("Wie is de belastingschuldige?", { status: "voorgesteld", herkomst: "lex" }),
    dv("Welke uitzonderingen zijn er?", { status: "voorgesteld", herkomst: "lex" }));
  await page.reload();
  const voorstellen = sectie().getByRole("list", { name: "Voorstellen van Lex" });
  await voorstellen.getByText("Wie is de belastingschuldige?").waitFor();
  await sectie().getByRole("button", { name: "Overnemen: Wie is de belastingschuldige?" }).click();
  await rij("Wie is de belastingschuldige?").waitFor();
  await sectie().getByRole("button", { name: "Afwijzen: Welke uitzonderingen zijn er?" }).click();
  const afwijzen = sectie().getByRole("button", { name: "Afwijzen", exact: true });
  assert.equal(await afwijzen.isDisabled(), false, "de reden is optioneel");
  await sectie().getByLabel("Reden van afwijzen").fill("Hoort bij een ander werkgebied");
  await afwijzen.click();
  await voorstellen.waitFor({ state: "detached" });
  const besluit = requests.filter((r) => r.m === "PATCH").at(-1).body;
  assert.deepEqual([besluit.status, besluit.reden], ["afgewezen", "Hoort bij een ander werkgebied"]);

  // 3. Bronnen komen bij een deelvraag via de bronselectie (E1): de rij heeft geen koppelknop meer. De api koppelt bij
  //    een besluit in de bronselectie; hier zet de mock dat besluit neer.
  const vraag = "Wanneer is een aanslag invorderbaar?";
  assert.equal(await sectie().getByRole("button", { name: `Acties: ${vraag}` }).count(), 0, "geen koppelknop");
  assert.equal(await page.getByRole("button", { name: `Bronnen bij: ${vraag}` }).count(), 0, "geen koppelknop");
  wijzig(() => { wg.deelvragen.find((x) => x.vraag === vraag).bronnen = ["s9"]; });

  // Spoor K: de tab Bronnen toont dezelfde ene lijst per deelvraag – de gekoppelde bron onder deelvraag 1, met
  // haar status; de lege deelvraag zegt dat er nog niets bij hoort. Geen boom.
  await page.goto(`${base}/werkgebieden/wg1/bronnen`);
  const groep1 = page.locator(`[data-bronnen-groep="${d1.id}"]`);
  await groep1.locator('[data-bron="s9"]').getByText("Geselecteerd").waitFor();
  await groep1.locator('[data-stand="te_doen"][title="Bronselectie afmaken."]').waitFor();
  const groep2 = page.locator(`[data-bronnen-groep="${wg.deelvragen.find((x) => x.vraag === "Wie is de belastingschuldige?").id}"]`);
  await groep2.getByText("Er hoort nog geen bron bij deze deelvraag", { exact: false }).waitFor();
  assert.equal(await page.locator('[data-bronnen-groep="zonder"]').count(), 0, "s9 hoort bij een deelvraag");
  assert.equal(await page.locator("[data-bronboom]").count(), 0);
  await page.goto(`${base}/werkgebieden/wg1/artefacten/dossier`);
  await rij(vraag).waitFor();

  // 4. Het blok bewerken: elk veld neemt de breedte van het blok (5 nov 2026: een korte vraag gaf een smal vak),
  //    in rust staat er geen bewerkknop per rij, en Escape annuleert zonder iets op te slaan.
  assert.equal(await sectie().getByRole("button", { name: /^Deelvraag \d+ bewerken$/ }).count(), 0, "geen bewerkknop per rij");
  await sectie().getByRole("button", { name: "Deelvragen bewerken" }).click();
  const veld = sectie().getByLabel("Deelvraag 1", { exact: true });
  await veld.waitFor();
  const [bv, bb] = [await veld.boundingBox(), await sectie().locator("[data-deelvragen-bewerken]").boundingBox()];
  assert.ok(bv.width > bb.width * 0.8, `bewerkveld ${bv.width}px in een blok van ${bb.width}px`);
  const voorEscape = requests.length;
  await veld.fill("Iets anders");
  await veld.press("Escape");
  await sectie().locator("[data-deelvragen-bewerken]").waitFor({ state: "detached" });
  assert.equal(requests.filter((r, i) => i >= voorEscape && r.m !== "GET").length, 0, "Escape slaat niets op");
  await rij(vraag).waitFor();

  // 5. In één keer: de ene wijzigen, de andere verwijderen (doorgestreept tot Opslaan, terug te zetten), een nieuwe
  //    erbij – met Enter in een gevulde regel – en Ctrl+Enter slaat op: één verzoek, alles-of-niets.
  await sectie().getByRole("button", { name: "Deelvragen bewerken" }).click();
  await sectie().getByLabel("Deelvraag 1", { exact: true }).fill("Wanneer is een aanslag precies invorderbaar?");
  await sectie().getByRole("button", { name: "Deelvraag 2 verwijderen" }).click();
  const weg = sectie().locator("[data-weg]");
  await weg.getByText("wordt verwijderd").waitFor();
  await weg.getByRole("button", { name: "Terugzetten" }).click();
  await sectie().getByRole("button", { name: "Deelvraag 2 verwijderen" }).click();
  assert.equal(await rij("Wie is de belastingschuldige?").count(), 0, "in de bewerkstand staan geen rijen");
  await sectie().getByLabel("Deelvraag 1", { exact: true }).press("End");
  await sectie().getByLabel("Deelvraag 1", { exact: true }).press("Enter");
  await sectie().getByLabel("Deelvraag 2", { exact: true }).fill("Wie betaalt de kosten?");
  const voor = requests.length;
  await sectie().getByLabel("Deelvraag 2", { exact: true }).press("Control+Enter");
  await sectie().locator("[data-deelvragen-bewerken]").waitFor({ state: "detached" });
  const stappen = requests.slice(voor).filter((r) => r.m !== "GET");
  assert.deepEqual(stappen.map((r) => `${r.m} ${r.p.split("/").pop()}`), ["POST samen"], "één verzoek");
  assert.equal(stappen[0].body.verwijderen.length, 1);
  assert.equal(stappen[0].body.wijzigen[0].vraag, "Wanneer is een aanslag precies invorderbaar?");
  assert.deepEqual(stappen[0].body.nieuw, ["Wie betaalt de kosten?"]);
  await rij("Wanneer is een aanslag precies invorderbaar?").waitFor();
  await rij("Wie betaalt de kosten?").waitFor();
  assert.equal(await rij("Wie is de belastingschuldige?").count(), 0);

  assert.deepEqual(errors, []);
  controleerOnbekend();
  console.log("OK test-deelvragen");
} finally {
  await browser.close();
}
