/** Browserregressie voor de werkgebieden (spoor D, levering 1) op de echte Next-UI met een gemockte
 * BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * en draai `node scripts/test-werkgebieden.mjs` (na npx playwright install chromium).
 *
 * De mock houdt een werkgebied met revisies bij zoals de api: elke mutatie toetst
 * `verwachte_revisie` en hoogt hem op. Zo is te zien dat de pagina de revisie in beeld meestuurt,
 * en wat ze doet als iemand anders er tussendoor kwam (412).
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { toetsToegankelijkheid } from "./axe.mjs";
import { SCHIL, controleerOnbekend, onbekend } from "./nepApi.mjs";

/** Paden die de werkplek hier aanroept en deze test bewust niet nabootst (`nepApi.mjs`); al het andere is een fout. */
const NIET_NAGEBOOTST = [
  /^GET \/api\/werkgebieden\/wg1\/kandidaten$/,
  /^GET \/api\/werkgebieden\/wg1\/bronselectie$/,
  /^GET \/api\/werkgebieden\/wg1\/annotatie-werkvoorraad$/,
  /^GET \/api\/werkgebieden\/wg1\/dekking$/,
  /^GET \/api\/werkgebieden\/wg1\/begrippen\/samenhang$/,
];

const base = process.env.TEST_URL || "http://localhost:3109";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
// Een eigen context: axe opent voor zijn eindberekening een tweede pagina, en dat mag niet in die van `browser.newPage()`.
const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
const errors = [], requests = [];
page.on("pageerror", (e) => errors.push(e.message));
await page.context().addCookies(await sessieCookies(base));
await page.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));

const nu = "2026-10-15T10:00:00+00:00";
let wg = null;
const audit = [];
let volgendeConflict = false;
const IRI9 = "urn:bwb:BWBR0004770:artikel9";
const IRI3 = "urn:bwb:BWBR0002320:artikel3";
const IRI10 = "urn:bwb:BWBR0004770:artikel10";
const LABELS = { [IRI9]: "Invorderingswet 1990 – artikel 9", [IRI3]: "Algemene wet inzake rijksbelastingen – artikel 3",
  [IRI10]: "Invorderingswet 1990 – artikel 10" };
// De samenhang zoals api/app/samenhang.py hem levert: artikel 9 met een lid dat naar artikel 10 (rand)
// en naar een niet-geïmporteerde bepaling verwijst; artikel 10 en artikel 3 los.
const knoop = (id, soort, label, over = {}) => ({ id, soort, label, tekst: "", klasse: "", lifecycle: "", element_id: "",
  bwb_id: id.split(":")[2] ?? "", artikel: "", lid: "", rand: false, ...over });
function samenhang(iri) {
  const regeling = iri.split(":")[2];
  const reg = knoop(`urn:bwb:${regeling}`, "regeling", regeling === "BWBR0004770" ? "Invorderingswet 1990" : "Algemene wet inzake rijksbelastingen");
  const knopen = [reg, knoop(iri, "artikel", `Artikel ${iri.split("artikel")[1]}`)];
  const relaties = [{ bron: reg.id, doel: iri, soort: "bevat", groep: "structuur", anker_tekst: "" }];
  if (iri === IRI9) {
    knopen.push(knoop(`${IRI9}:lid1`, "lid", "Lid 1", { artikel: "9", lid: "1" }),
      knoop(IRI10, "artikel", "Artikel 10", { rand: true }), knoop("extern:bw6", "extern", "Burgerlijk Wetboek 6, artikel 44", { rand: true, bwb_id: "" }));
    relaties.push({ bron: IRI9, doel: `${IRI9}:lid1`, soort: "bevat", groep: "structuur", anker_tekst: "" },
      { bron: `${IRI9}:lid1`, doel: IRI10, soort: "verwijst_naar", groep: "verwijzingen", anker_tekst: "artikel 10" },
      { bron: `${IRI9}:lid1`, doel: "extern:bw6", soort: "verwijst_naar", groep: "verwijzingen", anker_tekst: "artikel 6:44 BW" });
  }
  return { schema_versie: 1, doel: { bron_iri: iri }, snapshot_id: "snap", artikel_iri: iri, knopen, relaties,
    verwijzingen_beschikbaar: true, afgekapt: false };
}
const uit = () => ({ ...wg, bronnen: wg.bronnen.filter((b) => !b.weg) });
/** Zoals de api een werkgebied aanmaakt. Op het overzicht staat geen formulier meer: een werkgebied
 *  stel je samen met Lex in het gesprek (activiteit 1). Het script laat het hier ontstaan. */
function nieuwWerkgebied(b) {
  wg = { id: "wg1", naam: b.naam, analysevraag: b.analysevraag ?? "", afbakening: b.afbakening ?? "", peildatum: null,
    status: "in_voorbereiding", revisie: 1, aangemaakt_door: "browser-test", aangemaakt: nu, gewijzigd: nu,
    gearchiveerd: null, bronnen: [] };
  audit.unshift({ id: 1, actor: "browser-test", actie: "aangemaakt", detail: { revisie: 1 }, tijdstip: nu });
}
function mutatie(route, verwacht, actie, detail, doe) {
  if (volgendeConflict || verwacht !== wg.revisie) {
    volgendeConflict = false;
    wg.revisie += 1; // iemand anders was ons voor
    return route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict", revisie: wg.revisie } } });
  }
  doe();
  wg.revisie += 1;
  audit.unshift({ id: audit.length + 1, actor: "browser-test", actie, detail: { ...detail, revisie: wg.revisie }, tijdstip: nu });
  return null;
}

const THEMA = "https://identifier.overheid.nl/tooi/def/thes/top/c_25e30d03";
await page.route("**/api/**", async (route) => {
  const req = route.request(), url = new URL(req.url()), p = url.pathname, m = req.method();
  if (p.startsWith("/api/auth/")) return route.continue();
  if (p.startsWith("/api/werkgebieden")) requests.push({ p, m, body: m === "GET" || m === "DELETE" ? null : req.postDataJSON(), q: url.search });
  if (p === "/api/werkgebieden" && m === "GET")
    return route.fulfill({ json: { werkgebieden: wg && !wg.verwijderd ? [{ ...uit(), bronnen: undefined, aantal_bronnen: uit().bronnen.length }] : [] } });
  if (p === "/api/werkgebieden" && m === "POST") {
    nieuwWerkgebied(req.postDataJSON());
    return route.fulfill({ status: 201, json: uit() });
  }
  if (p === "/api/werkgebieden/wg1/export") return route.fulfill({ body: "%PDF-1.4", contentType: "application/pdf",
    headers: { "Content-Disposition": 'attachment; filename="werkgebied.pdf"' } });
  if (p === "/api/werkgebieden/wg1" && m === "GET") {
    // Verwijderd: een 404 met wanneer en door wie, zoals de api (`werkgebied_store.niet_gevonden`).
    if (wg.verwijderd) return route.fulfill({ status: 404, json: { detail: { fout: "verwijderd", soort: "werkgebied",
      op: nu, door: "browser-test", melding: "Werkgebied is verwijderd." } } });
    return route.fulfill({ json: uit() });
  }
  // Spoor I6: het thema dat Lex voorstelt (zonder model) en het opslaan ervan.
  // De peildatum naast de toestand in de graaf (3 nov 2026): de Iw geldt hier pas ná de peildatum.
  if (p === "/api/werkgebieden/wg1/toestanden") return route.fulfill({ json: {
    peildatum: "2026-03-01", peildatum_standaard: false, volledig: true,
    regelingen: [{ bwb_id: "BWBR0004770", citeertitel: "Invorderingswet 1990", geldig_vanaf: "2026-07-01", geldig_tot: null,
      na_peildatum: true }],
  } });
  if (p === "/api/werkgebieden/wg1/thema-voorstel") return route.fulfill({ json: {
    rechtsgebieden: ["Belastingrecht"], voorstel: [{ thema: THEMA, label: "belasting" }] } });
  if (p === "/api/werkgebieden/wg1" && m === "PATCH") {
    const b = req.postDataJSON();
    const r = mutatie(route, b.verwachte_revisie, "gewijzigd", { velden: Object.keys(b) },
      () => { Object.assign(wg, { thema: b.thema ?? wg.thema, thema_label: b.thema ? "belasting" : "" }); });
    return r ?? route.fulfill({ json: uit() });
  }
  if (p === "/api/werkgebieden/wg1" && m === "DELETE") {
    const r = mutatie(route, Number(url.searchParams.get("verwachte_revisie")), "werkgebied-verwijderd", {},
      () => { wg.verwijderd = true; });
    return r ?? route.fulfill({ json: { verwijderd: "wg1" } });
  }
  if (p === "/api/werkgebieden/wg1/bronnen" && m === "POST") {
    const b = req.postDataJSON();
    const iri = b.bron_iri || (b.bwb_id === "BWBR0004770" ? IRI9 : b.bwb_id === "BWBR0002320" ? IRI3 : null);
    if (volgendeConflict) return mutatie(route, -1, "", {}, () => {});
    if (!iri) return route.fulfill({ status: 422, json: { detail: "Bepaling niet gevonden in de graaf." } });
    const bestaand = wg.bronnen.find((s) => s.bron_iri === iri && !s.weg);
    if (bestaand && bestaand.rol === b.rol) return route.fulfill({ status: 200, json: { selectie: bestaand, werkgebied: uit() } });
    if (bestaand) return route.fulfill({ status: 409, json: { detail: { fout: "al_opgenomen", selectie: bestaand } } });
    const s = { id: `s${wg.bronnen.length + 1}`, bron_iri: iri, bereik: b.bereik, rol: b.rol, reden: b.reden,
      label: LABELS[iri],
      bwb_id: iri.split(":")[2], snapshot_id: "snap", bron_hash: "h", toegevoegd_door: "browser-test", toegevoegd: nu };
    const r = mutatie(route, b.verwachte_revisie, "bron-toegevoegd", { bron_iri: iri, rol: b.rol }, () => wg.bronnen.push(s));
    return r ?? route.fulfill({ status: 201, json: { selectie: s, werkgebied: uit() } });
  }
  const sel = p.match(/^\/api\/werkgebieden\/wg1\/bronnen\/(s\d+)$/);
  if (sel && m === "PATCH") {
    const b = req.postDataJSON();
    const r = mutatie(route, b.verwachte_revisie, "bron-gewijzigd", { velden: ["rol"] },
      () => { wg.bronnen.find((s) => s.id === sel[1]).rol = b.rol; });
    return r ?? route.fulfill({ json: uit() });
  }
  if (sel && m === "DELETE") {
    const s = wg.bronnen.find((x) => x.id === sel[1]);
    const r = mutatie(route, Number(url.searchParams.get("verwachte_revisie")), "bron-verwijderd", { bron_iri: s.bron_iri },
      () => { s.weg = true; });
    return r ?? route.fulfill({ json: uit() });
  }
  // Het artefact JAS-annotaties is het annotatieoverzicht met dit werkgebied vast (plan annotaties-en-begrippen-scheiden
  // A3): artikel 9 lid 1 met een laag, lid 2 nog niet geannoteerd, lid 3 zonder markeringen, artikel 3 als context
  // met een laag, en een regeling die niet te lezen was.
  if (p === "/api/annotatie/v2/node-lagen" && url.searchParams.get("werkgebied_id") === "wg1") {
    const laag = (iri, lid, over = {}) => ({ bron_iri: iri, label: `Artikel ${lid}`, snapshot_id: "snap", slug: iri,
      bwbId: iri.split(":")[2], artikel: iri.split("artikel")[1].split(":")[0], lid: iri.includes(":lid") ? iri.split(":lid")[1] : "",
      citeertitel: iri.includes("BWBR0004770") ? "Invorderingswet 1990" : "Algemene wet inzake rijksbelastingen",
      werkgebied: wg.naam, rol: "analyseren", status: "in_review", aantal_elementen: 2, te_beoordelen: 1,
      per_aandacht: { geel: 1 }, per_klasse: { Rechtssubject: 1, Rechtsfeit: 1 }, laatste_model: "", updated: nu, ...over });
    const eenheid = (iri, label, status, lagen = []) => ({ bron_iri: iri, label, regeling: "Invorderingswet 1990",
      bwb_id: "BWBR0004770", rol: "analyseren", stand: { status }, lagen });
    return route.fulfill({ json: { werkgebied_id: "wg1", naam: wg.naam, volledig: false,
      open_punten: ["De brongraaf is tijdelijk niet beschikbaar."],
      lagen: [laag(`${IRI9}:lid1`, "9"), laag(IRI3, "3", { rol: "context", te_beoordelen: 0, aantal_elementen: 1, per_aandacht: {} })],
      eenheden: [eenheid(`${IRI9}:lid1`, "Artikel 9, lid 1", "te_beoordelen", [`${IRI9}:lid1`]),
        eenheid(`${IRI9}:lid2`, "Artikel 9, lid 2", "nieuw"), eenheid(`${IRI9}:lid3`, "Artikel 9, lid 3", "zonder_markeringen"),
        { ...eenheid(IRI3, "Artikel 3", "beoordeeld", [IRI3]), regeling: "Algemene wet inzake rijksbelastingen",
          bwb_id: "BWBR0002320", rol: "context" }] } });
  }
  if (p === "/api/werkgebieden/wg1/audit") return route.fulfill({ json: { audit } });
  if (p === "/api/werkgebieden/wg1/begrippen") return route.fulfill({ json: { kader_iri: "urn:wa:kader:wg1", begrippen: [], primair: {} } });
  if (p === "/api/annotatie/v2/samenhang") return route.fulfill({ json: samenhang(url.searchParams.get("bron_iri")) });
  if (p === "/api/annotatie/v2/samenhang/meer")
    return route.fulfill({ json: { resultaten: url.searchParams.getAll("bron_iri").map(samenhang), fouten: [] } });
  if (p.startsWith("/api/annotatie/v2/")) return route.fulfill({ status: 404, json: { detail: "Niet in deze test." } });
  if (p === "/api/gesprekken") return route.fulfill({ json: [] });
  if (p.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
  return onbekend(route, { stil: [...SCHIL, ...NIET_NAGEBOOTST], leeg: {} });
});

// Met SCREENSHOT_DIR legt het script de kernmomenten vast, om de vormgeving na te lopen.
const foto = (naam) => process.env.SCREENSHOT_DIR
  ? page.screenshot({ path: `${process.env.SCREENSHOT_DIR}/${naam}.png`, fullPage: true }) : null;
const melding = (tekst) => page.getByText(tekst, { exact: false }).first().waitFor();
try {
  // Overzicht → nieuw werkgebied → de pagina van het werkgebied.
  await page.goto(`${base}/werkgebieden`);
  await page.getByText("Nog geen werkgebieden", { exact: false }).waitFor();
  await foto("werkgebieden-leeg");
  await toetsToegankelijkheid(page, "werkgebieden (leeg)");
  assert.equal(await page.getByRole("link", { name: "Werkgebieden" }).first().getAttribute("aria-current"), "page");
  // Aanmaken gaat via Lex: geen formulier, wel *Bespreek met Lex* naar de werkplek met de suggesties van het overzicht.
  assert.equal(await page.getByRole("button", { name: "Nieuw werkgebied" }).count(), 0);
  const bespreekOverzicht = page.locator('[data-vraag-lex="overzicht"]');
  assert.equal(await bespreekOverzicht.count(), 1, "één knop Bespreek met Lex");
  assert.equal((await bespreekOverzicht.textContent())?.trim(), "Bespreek met Lex");
  assert.equal(await bespreekOverzicht.getAttribute("href"), "/workbench?start=werkgebieden");
  nieuwWerkgebied({ naam: "Invordering bij nalatigheid", analysevraag: "Wanneer is een aanslag invorderbaar?" });

  // De balk zoals bij de annotaties: status met tellers, Door mij bewerkt, zoeken; kaarten.
  await page.reload();
  const kaart = page.locator("[data-werkgebied-kaart=wg1]");
  await kaart.waitFor();
  await page.getByRole("button", { name: "In voorbereiding (1)" }).waitFor();
  await page.getByRole("button", { name: "Actief (0)" }).click();
  await page.waitForURL(/\/werkgebieden\?status=actief$/);
  await page.getByText("Geen werkgebied dat hierop past.").waitFor();
  await page.getByRole("button", { name: "Alle (1)" }).click();
  await kaart.waitFor();
  await page.getByRole("searchbox", { name: "Zoeken in werkgebieden" }).fill("box 3");
  await kaart.waitFor({ state: "detached" });
  await page.getByRole("searchbox", { name: "Zoeken in werkgebieden" }).fill("invorderbaar");
  await kaart.waitFor();
  await page.getByRole("checkbox", { name: "Door mij bewerkt" }).click();
  for (let i = 0; i < 50 && !requests.some((r) => r.p === "/api/werkgebieden" && r.q === "?mijn=true"); i++) await page.waitForTimeout(100);
  assert.ok(requests.some((r) => r.p === "/api/werkgebieden" && r.q === "?mijn=true"), "Door mij bewerkt vraagt mijn=true");
  await kaart.getByRole("link", { name: "Invordering bij nalatigheid" }).click();
  await page.waitForURL("**/werkgebieden/wg1");
  await page.getByRole("heading", { name: "Invordering bij nalatigheid" }).waitFor();
  // Het overzicht (spoor G2): tellers, de analyseopdracht met de analysevraag centraal, de vier tabs.
  await page.locator("[data-werkgebied-overzicht]").waitFor();
  await page.locator("[data-analysevraag]").getByText("Wanneer is een aanslag invorderbaar?").waitFor();
  const tab = (naam) => page.getByRole("navigation", { name: "Werkgebied" }).getByRole("link", { name: naam });
  assert.equal(await tab("Overzicht").getAttribute("aria-current"), "page");
  await tab(/^Bronnen/).click();
  await page.waitForURL("**/werkgebieden/wg1/bronnen");
  await page.getByText("Nog geen bronnen. Neem een bepaling op", { exact: false }).waitFor();

  // Een bepaling zoeken en toevoegen gebeurt niet op het artefact maar in het gesprek (4 nov 2026): geen knop en geen
  // venster; *Bespreek met Lex* opent de werkplek in dit werkgebied, waar *Noem een bepaling* bij de suggesties staat.
  assert.equal(await page.getByRole("button", { name: /Bepaling toevoegen/ }).count(), 0, "geen zoekknop op het artefact");
  assert.equal(await page.locator("[data-bepaling-toevoegen]").count(), 0);
  const bespreek = page.locator("[data-bronnen-register] [data-vraag-lex=artefact]");
  assert.match(await bespreek.getAttribute("href"), /^\/workbench\?.*werkgebied=wg1/);
  // Wat Lex toevoegt, komt via de api binnen; de pagina toont het na het laden.
  const voegToe = (body) => page.evaluate(async (b) => (await fetch("/api/werkgebieden/wg1/bronnen", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) })).status, body);
  assert.equal(await voegToe({ bron_iri: IRI9, verwachte_revisie: 1, rol: "analyseren", bereik: "onderliggend" }) < 300, true);
  await page.reload();
  // Spoor K: de rij noemt de bepaling als titel en de regeling eronder (de mock-up), per deelvraag gegroepeerd.
  const rij9 = page.locator("[data-bron]").filter({ hasText: "Invorderingswet 1990" }).getByRole("link", { name: /^artikel 9/ });
  await rij9.waitFor();
  // De rij gaat naar de pagina van de bepaling (spoor G3), met het werkgebied als context; geen IRI in beeld.
  assert.equal(await rij9.getAttribute("href"), `/bronnen?bron_iri=${encodeURIComponent(IRI9)}&werkgebied=wg1`);
  assert.equal(await page.locator("[data-bronnen-register]").getByText(IRI9).count(), 0, "geen IRI in de rij");

  // Een contextbron in een andere regeling.
  assert.equal(await voegToe({ bron_iri: IRI3, verwachte_revisie: 2, rol: "context", bereik: "onderliggend" }) < 300, true);
  await page.reload();
  await page.locator("[data-bron]").filter({ hasText: "Algemene wet inzake rijksbelastingen" }).getByRole("link", { name: /^artikel 3/ }).waitFor();
  await tab("Bronnen (2)").waitFor();
  await page.locator("[data-peildatum='2026-03-01']").getByText("Peildatum 01-03-2026").waitFor();
  await page.locator("[data-peildatum-melding]").getByText("geldt vanaf 01-07-2026, na de peildatum", { exact: false }).waitFor();
  await foto("werkgebied-bronnen");

  // Rol wijzigen staat achter ⋯ (geen knoppen in elke rij). Daarna een conflict: iemand anders was ons
  // voor – de pagina laadt opnieuw en zegt het.
  // De rol is een keuze in het menu ⋯ (`MeerMenu`), met een vinkje bij wat nu geldt.
  const rolMenu = async () => {
    await page.getByRole("button", { name: "Rol en verwijderen: Invorderingswet 1990 – artikel 9" }).click();
    return page.getByRole("menu");
  };
  await (await rolMenu()).getByRole("menuitemradio", { name: "Contextbron" }).click();
  await melding("Rol gewijzigd naar contextbron.");
  const patch = requests.filter((r) => r.m === "PATCH").at(-1).body;
  assert.deepEqual([patch.rol, patch.verwachte_revisie], ["context", 3]);
  volgendeConflict = true;
  await (await rolMenu()).getByRole("menuitemradio", { name: "Analyseren" }).click();
  await melding("Iemand anders wijzigde dit werkgebied net.");
  const menu9 = await rolMenu();
  assert.equal(await menu9.getByRole("menuitemradio", { name: "Contextbron" }).getAttribute("aria-checked"), "true");
  await page.keyboard.press("Escape");

  // Artefacten: zeven zelfstandige producten (sinds R2 ook de afleidingsregels, sinds G1 de open punten, sinds G10b de
  // juridische scenario's), elk met een eigen
  // pagina; de filter laat er één zien.
  await tab("Artefacten (7)").click();
  await page.waitForURL("**/werkgebieden/wg1/artefacten");
  assert.equal(await page.locator("[data-artefact-kaart]").count(), 7);
  // Kort, en zonder de naam van het werkgebied (7 nov 2026).
  assert.deepEqual(await page.locator("[data-artefact-kaart] .font-display").allInnerTexts(),
    ["Analysedossier", "Juridische scenario's", "Bronselectie", "JAS-annotaties", "Begrippenkader", "Afleidingsregels", "Open punten"]);
  await page.getByRole("button", { name: "Begrippenkader", exact: true }).click();
  assert.equal(await page.locator("[data-artefact-kaart]").count(), 1);
  await page.getByRole("button", { name: "Alles", exact: true }).click();
  await page.locator("[data-artefact-kaart=dossier]").click();
  await page.waitForURL("**/werkgebieden/wg1/artefacten/dossier");
  await page.locator("[data-dossier-veld=analysevraag]").getByText("Wanneer is een aanslag invorderbaar?").waitFor();
  await page.getByRole("navigation", { name: "Kruimelpad" }).getByRole("link", { name: "Artefacten" }).waitFor();

  // Het artefact JAS-annotaties is het annotatieoverzicht met dit werkgebied vast (A3); een oude link met ?tab=elementen
  // gaat erheen.
  await page.goto(`${base}/werkgebieden/wg1?tab=elementen`);
  await page.waitForURL("**/werkgebieden/wg1/artefacten/annotaties");
  const overzicht = page.locator('[data-annotatie-overzicht="wg1"]');
  await overzicht.locator("[data-onvolledig]").getByText("De brongraaf is tijdelijk niet beschikbaar.", { exact: false }).waitFor();
  // Geen keuze van het werkgebied: het staat vast. Geen selectiebalk en geen begrip maken (A4: dat is het kader).
  assert.equal(await page.locator("select[data-werkgebied-filter]").count(), 0);
  assert.equal(await page.getByRole("button", { name: /Nieuw begrip/ }).count(), 0);
  assert.equal(await page.getByRole("checkbox", { name: /^Kies/ }).count(), 0);
  // Alle: per regeling de lagen en wat zonder laag is; een contextbron draagt het label.
  await overzicht.getByRole("button", { name: "Alle (4)" }).waitFor();
  await overzicht.locator('[data-regeling="BWBR0004770"]').getByText("art. 9 lid 1", { exact: false }).first().waitFor();
  await overzicht.locator('[data-open-eenheid="leeg"]').getByText("Geen markeringen", { exact: true }).waitFor();
  await overzicht.locator('[data-regeling="BWBR0002320"]').getByText("context", { exact: true }).waitFor();
  const openLink = await overzicht.locator("article", { hasText: "art. 9 lid 1" }).getByRole("link", { name: "Openen" }).getAttribute("href");
  assert.equal(new URL(openLink, base).pathname, "/annotaties/node");
  assert.equal(new URL(openLink, base).searchParams.get("werkgebied"), "wg1");
  // Nog niet geannoteerd: met Vraag Lex over die bepaling in dit werkgebied.
  await overzicht.getByRole("button", { name: "Nog niet geannoteerd (1)" }).click();
  const nieuw = overzicht.locator('[data-open-eenheid="nieuw"]');
  await nieuw.getByText("Artikel 9, lid 2", { exact: true }).waitFor();
  const vraag = new URL(await nieuw.locator('[data-vraag-lex="bepaling"]').getAttribute("href"), base);
  assert.equal(vraag.searchParams.get("vraag"), "bepaling");
  assert.equal(vraag.searchParams.get("werkgebied"), "wg1");
  assert.equal(await overzicht.locator("article").count(), 1);
  await overzicht.getByRole("button", { name: "Alle (4)" }).click();
  await toetsToegankelijkheid(page, "artefact JAS-annotaties");
  await foto("werkgebied-annotaties-1280");
  await page.setViewportSize({ width: 390, height: 844 });
  await overzicht.getByRole("button", { name: "Alle (4)" }).waitFor();
  await foto("werkgebied-annotaties-390");
  await page.setViewportSize({ width: 1280, height: 900 });

  // Herladen houdt de pagina; Terug gaat naar waar je was. De historie is de vijfde tab.
  await page.reload();
  await page.locator("[data-artefact-pagina=annotaties]").waitFor();
  await page.goto(`${base}/werkgebieden/wg1`);
  await page.getByRole("navigation", { name: "Werkgebied" }).waitFor();
  assert.equal(await page.locator("[data-kop-dossier]").count(), 0, "de kop heeft geen knop Dossier");
  await toetsToegankelijkheid(page, "werkgebied");
  // Spoor I6: in het dossier stelt Lex een TOOI-thema voor; overnemen en opslaan stuurt de URI.
  // 4 nov 2026: bewerken gebeurt ter plekke, op de kaart van het dossier – geen venster. 8 dec 2026: *Dossier* in de
  // kop ging naar het artefact (9 dec 2026: die knop is weg, het overzicht verwijst ernaar); daar opent *Bewerken* bij het blok het formulier, en Escape annuleert.
  assert.equal(await page.getByText("Gegevens bewerken").count(), 0, "de kop bewerkt zelf niets");
  await page.goto(`${base}/werkgebieden/wg1/artefacten/dossier`);
  await page.waitForURL("**/werkgebieden/wg1/artefacten/dossier");
  await page.getByRole("button", { name: "Analyseopdracht bewerken" }).click();
  await page.locator("[data-gegevens-formulier]").waitFor();
  assert.equal(await page.getByRole("dialog").count(), 0, "geen venster om te bewerken");
  await page.locator("[data-gegevens-formulier]").getByLabel(/^Naam/).press("Escape");
  await page.locator("[data-gegevens-formulier]").waitFor({ state: "detached" });
  await page.getByRole("button", { name: "Analyseopdracht bewerken" }).click();
  const voorstelThema = page.locator("[data-thema-voorstel]");
  await voorstelThema.getByText("belasting", { exact: true }).waitFor();
  await voorstelThema.getByRole("button", { name: "Overnemen" }).click();
  assert.equal(await page.getByLabel(/^Thema/).inputValue(), THEMA);
  // De tekstvakken groeien mee: een lang praktijkvoorbeeld staat er helemaal, zonder slepen of eigen scrollbalk.
  const formulier = page.locator("[data-gegevens-formulier]");
  // Sinds G7 een lijst (van gangbaar naar zeldzaam); wg1 heeft er nog geen, dus eerst één erbij.
  await formulier.locator("[data-praktijkvoorbeelden-invoer]").getByRole("button", { name: "Nog een voorbeeld" }).click();
  const voorbeeld = formulier.getByLabel("Praktijkvoorbeeld 1", { exact: true });
  const lang = Array.from({ length: 12 }, (_, i) => `Regel ${i + 1} van het praktijkvoorbeeld, met genoeg tekst om af te breken.`).join("\n");
  const hoogteVoor = (await voorbeeld.boundingBox()).height;
  await voorbeeld.fill(lang);
  const maat = await voorbeeld.evaluate((el) => ({ scroll: el.scrollHeight, client: el.clientHeight, hoogte: el.offsetHeight }));
  assert.ok(maat.scroll <= maat.client + 1, `tekst valt buiten het vak: ${JSON.stringify(maat)}`);
  assert.ok(maat.hoogte > hoogteVoor * 3, "het vak groeit mee met de tekst");
  // De gebeurtenis (zoekvragen a–d) staat in het formulier, op één regel.
  const gebeurtenis = formulier.getByLabel(/^Gebeurtenis/);
  assert.equal(await gebeurtenis.evaluate((el) => el.tagName), "INPUT");
  await gebeurtenis.fill("verrekening");
  await foto("werkgebied-gegevens-bewerken");
  await page.locator("[data-gegevens-formulier]").getByRole("button", { name: "Opslaan" }).click();
  await page.locator("[data-gegevens-formulier]").waitFor({ state: "detached" });
  const gegevens = requests.filter((r) => r.m === "PATCH" && r.p === "/api/werkgebieden/wg1").at(-1).body;
  assert.equal(gegevens.thema, THEMA);
  assert.equal(gegevens.gebeurtenis, "verrekening");
  assert.deepEqual(gegevens.praktijkvoorbeelden, [{ tekst: lang }]);
  assert.equal(gegevens.praktijkvoorbeeld, undefined, "de lijst is de bron");
  assert.equal(gegevens.status, undefined, "het dossier stuurt alleen zijn eigen velden");
  // Wat je bewerkt, zie je ook bij het lezen: naam, thema en regelingen op de kaart *Analyseopdracht*.
  for (const veld of ["naam", "thema", "regelingen"]) await page.locator(`[data-dossier-veld=${veld}]`).waitFor();
  // Peildatum en status bewerk je op de kaart *Versie*, waar ze staan; op die smalle kaart onder elkaar, even breed.
  await page.getByRole("button", { name: "Peildatum en status bewerken" }).click();
  const versieForm = page.locator("[data-gegevens-formulier]");
  const naastElkaar = versieForm.locator("[data-peildatum-status]");
  const datum = await naastElkaar.locator("input[type=date]").boundingBox();
  const status = await naastElkaar.locator("select").boundingBox();
  assert.ok(status.y > datum.y + datum.height && Math.abs(datum.width - status.width) <= 1 && Math.abs(datum.x - status.x) <= 1,
    `peildatum ${JSON.stringify(datum)} en status ${JSON.stringify(status)} staan niet netjes onder elkaar`);
  assert.equal(await versieForm.getByLabel(/^Naam/).count(), 0, "alleen peildatum en status");
  await foto("werkgebied-gegevens-peildatum-status");
  await naastElkaar.locator("select").selectOption("actief");
  await versieForm.getByRole("button", { name: "Opslaan" }).click();
  await versieForm.waitFor({ state: "detached" });
  const versieBody = requests.filter((r) => r.m === "PATCH" && r.p === "/api/werkgebieden/wg1").at(-1).body;
  assert.deepEqual(Object.keys(versieBody).sort(), ["peildatum", "status", "verwachte_revisie"]);
  // Het dossier is een eigen pagina (zonder de tabs): terug naar het werkgebied voor de historie.
  await page.goto(`${base}/werkgebieden/wg1`);
  // Het rapport: alleen wat een jurist beoordeelde (WA TRM H1). In het menu ⋯ één regel *Exporteren* die openklapt
  // naar PDF en JSON (9 dec 2026), zonder tweede PDF-keuze.
  const exporteer = async (formaat) => {
    await page.locator("[data-paginakop]").getByRole("button", { name: "Meer voor dit werkgebied" }).click();
    assert.equal(await page.locator(`[data-export]`).count(), 0, "de vormen staan pas na Exporteren in beeld");
    await page.locator("[data-exporteren]").click();
    await page.locator(`[data-export="${formaat}"]`).waitFor();
    await page.waitForTimeout(300);
    await foto(`werkgebied-exporteren-${formaat}`);
    await page.locator(`[data-export="${formaat}"]`).click();
    for (let i = 0; i < 60 && !requests.some((r) => r.p.endsWith("/export") && r.q.includes(`formaat=${formaat}`)); i++)
      await page.waitForTimeout(50);
  };
  await exporteer("pdf");
  await exporteer("json");
  assert.deepEqual(requests.filter((r) => r.p === "/api/werkgebieden/wg1/export").map((r) => {
    const q = new URLSearchParams(r.q);
    return `${q.get("formaat")}:${q.get("inhoud")}`;
  }), ["pdf:beoordeeld", "json:beoordeeld"]);
  await page.getByRole("navigation", { name: "Werkgebied" }).getByRole("link", { name: "Historie" }).click();
  await page.waitForURL("**/werkgebieden/wg1/historie");
  assert.equal(await page.getByRole("navigation", { name: "Werkgebied" }).getByRole("link", { name: "Historie" })
    .getAttribute("aria-current"), "page");
  await melding("Invorderingswet 1990 – artikel 9 opgenomen als analyseren");
  await melding("Werkgebied aangemaakt");
  await page.goBack();
  await page.waitForURL("**/werkgebieden/wg1");
  await foto("werkgebied-historie");

  // Samenhang hoort bij het begrippenkader. Opnemen kan vanuit de inspector.
  await page.goto(`${base}/werkgebieden/wg1?tab=samenhang`);
  await page.waitForURL("**/werkgebieden/wg1/artefacten/begrippen?deel=samenhang");
  await page.locator('[data-testid="samenhang-graaf"][data-gereed="true"]').waitFor({ timeout: 30000 });
  assert.equal(await page.getByRole("list", { name: "Verwijzingen buiten dit werkgebied" }).count(), 0);
  // In de inspector: een opgenomen bepaling zegt dat, een randbepaling is op te nemen.
  const zoek = page.getByRole("combobox", { name: "Zoek in de graaf" });
  await zoek.fill("Artikel 9");
  await page.locator(`[role="option"][data-knoop-id="${IRI9}"]`).click();
  await page.getByText("Staat in dit werkgebied").waitFor();
  await foto("werkgebied-samenhang");
  await zoek.fill("Artikel 10");
  await page.locator(`[role="option"][data-knoop-id="${IRI10}"]`).click();
  await page.getByRole("button", { name: "Opnemen in werkgebied" }).click();
  await melding("Artikel 10 opgenomen als analyseren.");
  assert.equal(requests.filter((r) => r.m === "POST" && r.p.endsWith("/bronnen")).at(-1).body.bron_iri, IRI10);

  // Weghalen vraagt een tweede klik; de bepaling verdwijnt uit het werkgebied.
  await page.goto(`${base}/werkgebieden/wg1/bronnen`);
  await tab("Bronnen (3)").waitFor();
  await page.getByRole("button", { name: /^Rol en verwijderen:/ }).first().click();
  await page.getByRole("menuitem", { name: "Verwijderen uit werkgebied", exact: true }).first().click();
  await page.getByRole("menuitem", { name: "Verwijderen?" }).click();
  await melding("De bepaling en haar annotaties blijven bestaan.");
  await tab("Bronnen (2)").waitFor();
  const del = requests.filter((r) => r.m === "DELETE").at(-1);
  assert.match(del.q, /verwachte_revisie=\d+/);

  // Vanaf de annotatie: opnemen in een werkgebied dat daar niet in beeld is. Iemand anders wijzigt het
  // tussendoor (412); de pagina haalt de revisie opnieuw op en probeert het één keer opnieuw.
  // Artikel 9 is net weggehaald; artikel 3 staat er al als contextbron, dus dat geeft de 409-melding.
  // *Opnemen in werkgebied…* staat in het menu ⋯ van de kop (9 dec 2026) en opent een venster.
  const opnemen = async () => {
    await page.locator("[data-paneel-kop] [data-meer-knop]").first().click();
    await page.getByRole("menuitem", { name: "Opnemen in werkgebied…" }).click();
    await page.locator("[data-opnemen-venster]").waitFor();
  };
  await page.goto(`${base}/annotaties/node?bron_iri=${encodeURIComponent(IRI3)}`);
  await opnemen();
  await page.getByRole("list", { name: "Werkgebieden" }).getByRole("button", { name: /Invordering bij nalatigheid/ }).click();
  await melding("met een andere rol of een ander bereik");
  await page.goto(`${base}/annotaties/node?bron_iri=${encodeURIComponent(IRI9)}`);
  await opnemen();
  await page.getByRole("list", { name: "Werkgebieden" }).getByRole("button", { name: /Invordering bij nalatigheid/ }).waitFor();
  volgendeConflict = true;
  const voor = requests.filter((r) => r.m === "POST" && r.p.endsWith("/bronnen")).length;
  await page.getByRole("list", { name: "Werkgebieden" }).getByRole("button", { name: /Invordering bij nalatigheid/ }).click();
  await melding("Opgenomen in Invordering bij nalatigheid.");
  assert.equal(requests.filter((r) => r.m === "POST" && r.p.endsWith("/bronnen")).length - voor, 2);
  await page.getByRole("link", { name: "Naar het werkgebied" }).waitFor();
  await foto("annotatie-opnemen");

  // Smal scherm: geen horizontale scroll, en de drawer is te openen.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${base}/werkgebieden/wg1`);
  await page.getByRole("navigation", { name: "Werkgebied" }).getByRole("link", { name: "Bronnen (3)" }).waitFor();
  await foto("werkgebied-mobiel");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
  // ⋯ (met de PDF erin, 9 dec 2026) staat rechts boven de hoofdknoppen, die op volle breedte blijven (6 nov 2026).
  const kop = page.locator("[data-paginakop]");
  assert.equal(await kop.getByRole("button", { name: "Exporteren" }).count(), 0, "geen losse knop Exporteren");
  const meerKnop = await kop.getByRole("button", { name: "Meer voor dit werkgebied" }).boundingBox();
  // De hoofdknop is *Bespreek met Lex* over het werkgebied (9 dec 2026: niet meer *Nieuw gesprek*).
  assert.equal(await kop.getByText("Nieuw gesprek").count(), 0, "geen Nieuw gesprek in de kop");
  const hoofdKnop = await kop.locator("[data-vraag-lex]").boundingBox();
  assert.ok(meerKnop.y + meerKnop.height <= hoofdKnop.y, "⋯ staat boven de hoofdknop");
  assert.ok(Math.abs((meerKnop.x + meerKnop.width) - (hoofdKnop.x + hoofdKnop.width)) <= 1, "⋯ staat rechts");
  assert.ok(hoofdKnop.width > 300, "de hoofdknop blijft op volle breedte");
  await kop.getByRole("button", { name: "Meer voor dit werkgebied" }).click();
  const paneel = await page.getByRole("menu").boundingBox();
  assert.ok(paneel.x >= 0 && paneel.x + paneel.width <= 390, `het menu past op het scherm (${JSON.stringify(paneel)})`);
  await foto("werkgebied-mobiel-menu");
  await page.keyboard.press("Escape");
  // Tablet en desktop: ⋯ staat als laatste in de rij van de kop, naast *Bespreek met Lex*, en het menu past in beeld.
  for (const [breedte, hoogte] of [[768, 1024], [1280, 900]]) {
    await page.setViewportSize({ width: breedte, height: hoogte });
    await page.goto(`${base}/werkgebieden/wg1`);
    const meer = kop.getByRole("button", { name: "Meer voor dit werkgebied" });
    await meer.waitFor();
    await foto(`werkgebied-kop-${breedte}`);
    const m = await meer.boundingBox();
    const n = await kop.locator("[data-vraag-lex]").boundingBox();
    assert.ok(Math.abs((m.y + m.height / 2) - (n.y + n.height / 2)) <= 1, `${breedte}: ⋯ en Bespreek met Lex op één rij`);
    assert.ok(m.x > n.x + n.width, `${breedte}: ⋯ staat als laatste`);
    // Rechtsboven, naast de titel, op elke breedte vanaf `sm` (verzoek gebruiker 10 dec 2026).
    const titel = await kop.locator("h1").boundingBox();
    assert.ok(n.y < titel.y + titel.height && n.x > titel.x + titel.width - 1, `${breedte}: Bespreek met Lex naast de titel`);
    assert.ok(Math.abs((m.x + m.width) - (await kop.boundingBox()).x - (await kop.boundingBox()).width) <= 1,
      `${breedte}: de knoppen sluiten rechts aan`);
    await meer.click();
    const p = await page.getByRole("menu").boundingBox();
    assert.ok(p.x >= 0 && p.x + p.width <= breedte, `${breedte}: het menu past (${JSON.stringify(p)})`);
    await foto(`werkgebied-${breedte}-menu`);
    await page.keyboard.press("Escape");
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${base}/werkgebieden/wg1`);
  await page.locator("[data-tabrij]").waitFor();
  // De tabbalk schuift alleen horizontaal: vijf tabs, geen verticale scroll in de rij (3 nov 2026).
  const rij = page.locator("[data-tabrij]");
  assert.equal(await rij.getByRole("link").count(), 5);
  const tabrij = await rij.evaluate((el) => ({ hoog: el.scrollHeight - el.clientHeight, y: getComputedStyle(el).overflowY }));
  assert.deepEqual(tabrij, { hoog: 0, y: "hidden" });
  await rij.evaluate((el) => { el.scrollTop = 20; });
  assert.equal(await rij.evaluate((el) => el.scrollTop), 0);
  // Het overzicht op een telefoon (7 nov 2026): de statusfilters staan op één regel en scrollen horizontaal, in plaats
  // van *Afgerond* alleen op een tweede regel te zetten; de pagina zelf scrolt niet opzij.
  await page.goto(`${base}/werkgebieden`);
  await page.locator("[data-werkgebied-kaart=wg1]").waitFor();
  const chips = await page.locator("[data-overzichtbalk] [data-keuzerij]").evaluate((el) => ({
    regels: new Set([...el.children].map((c) => Math.round(c.getBoundingClientRect().top))).size,
    aantal: el.children.length, wrap: getComputedStyle(el).flexWrap, x: getComputedStyle(el).overflowX }));
  assert.deepEqual(chips, { regels: 1, aantal: 4, wrap: "nowrap", x: "auto" }, "statusfilters op één regel");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
  // Openen en Verwijderen op de kaart: twee gelijke helften, even hoog, op één regel.
  const acties = page.locator("[data-werkgebied-kaart=wg1] [data-kaart-acties]");
  const [open, weg] = await Promise.all([acties.getByRole("link", { name: "Openen" }).boundingBox(),
    acties.getByRole("button", { name: "Werkgebied verwijderen" }).boundingBox()]);
  assert.ok(Math.abs(open.y - weg.y) <= 1 && Math.abs(open.height - weg.height) <= 1 && Math.abs(open.width - weg.width) <= 1,
    `Openen en Verwijderen gelijk (${JSON.stringify({ open, weg })})`);
  assert.ok(open.width > 140, "elke knop een halve kaart breed");
  await foto("werkgebieden-mobiel");
  // Op een tablet staan chips en zoekveld op dezelfde regel; het zoekveld staat niet los op een eigen regel.
  await page.setViewportSize({ width: 768, height: 1000 });
  await page.waitForTimeout(100);
  const balk = await page.locator("[data-overzichtbalk]").evaluate((el) => {
    const mid = (r) => r.top + r.height / 2;
    return Math.abs(mid(el.querySelector("[data-keuzerij]").getBoundingClientRect()) - mid(el.querySelector("input[type=search]").getBoundingClientRect()));
  });
  assert.ok(balk <= 4, `chips en zoekveld op één regel (verschil ${balk}px)`);
  await page.goto(`${base}/werkgebieden/wg1`);
  await page.locator("[data-paginakop] [data-meer-knop]").waitFor();
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.waitForTimeout(100);
  const opBreed = await page.locator("[data-paginakop]").evaluate((el) => {
    const y = (n) => { const r = el.querySelector(n)?.getBoundingClientRect(); return r ? Math.round(r.top + r.height / 2) : -1; };
    return Math.abs(y("[data-meer-knop]") - y('a[href^="/workbench"]')) <= 2;
  });
  assert.equal(opBreed, true, "vanaf sm staat alles op één rij");

  // Verwijderen is echt wissen, net als een annotatie: op de pagina (tweede klik bevestigt), met de
  // revisie in beeld; een 412 laadt de nieuwe stand en zegt het.
  // In de lijst een knop per kaart, op de pagina een regel in het menu ⋯ (`MeerMenu`).
  const verwijderKnop = () => page.getByRole("button", { name: "Werkgebied verwijderen" })
    .or(page.getByRole("menuitem", { name: "Werkgebied verwijderen" }));
  const verwijderTweeKeer = async () => {
    // Op de pagina staat verwijderen in het menu ⋯ van de kop; in de lijst per kaart.
    if (!(await verwijderKnop().isVisible().catch(() => false)))
      await page.getByRole("button", { name: "Meer voor dit werkgebied" }).click();
    await verwijderKnop().click();
    await page.getByRole("button", { name: "Verwijderen?", exact: true })
      .or(page.getByRole("menuitem", { name: "Verwijderen?", exact: true })).click();
  };
  await page.goto(`${base}/werkgebieden/wg1`);
  await page.getByRole("navigation", { name: "Werkgebied" }).getByRole("link", { name: "Bronnen (3)" }).waitFor();
  volgendeConflict = true;
  await verwijderTweeKeer();
  await melding("Iemand anders wijzigde dit werkgebied net");
  assert.equal(new URL(page.url()).pathname, "/werkgebieden/wg1");
  const revisie = wg.revisie;
  await verwijderTweeKeer();
  await page.waitForURL(`${base}/werkgebieden`);
  const wis = requests.filter((r) => r.m === "DELETE" && r.p === "/api/werkgebieden/wg1").at(-1);
  assert.equal(wis.q, `?verwachte_revisie=${revisie}`);
  await page.getByText("Nog geen werkgebieden", { exact: false }).waitFor();
  // Wie het later opent, hoort wanneer en door wie.
  await page.goto(`${base}/werkgebieden/wg1`);
  await page.locator("[data-verwijderd]").getByText("Dit werkgebied is verwijderd op 15 okt 2026 door browser-test.").waitFor();

  // In de lijst: dezelfde knop per kaart; de kaart gaat meteen weg.
  await page.goto(`${base}/werkgebieden`);
  nieuwWerkgebied({ naam: "Weg ermee" });
  await page.goto(`${base}/werkgebieden`);
  await page.getByRole("link", { name: "Weg ermee" }).waitFor();
  await verwijderTweeKeer();
  await page.getByText("Nog geen werkgebieden", { exact: false }).waitFor();
  assert.equal(requests.filter((r) => r.m === "DELETE" && r.p === "/api/werkgebieden/wg1").at(-1).q, "?verwachte_revisie=1");
  assert.deepEqual(errors, []);
  controleerOnbekend();
  console.log("Browser OK: overzicht met status, tellers, zoeken en Door mij bewerkt, aanmaken via Lex, het projectoverzicht en de tabs als paden, bron opnemen in een venster (ongeldig/idempotent/422/context), rol wijzigen, revisieconflict, inventaris met open punt en signalen, tab in de URL, historie, samenhang met opnemen vanuit de inspector, weghalen met bevestiging, opnemen vanaf een annotatie met herkansing na 412, smal scherm, verwijderen op de pagina (met 412) en in de lijst, de verwijderd-stand, het rapport (alleen beoordeeld) via Exporteren als PDF of JSON.");
} catch (e) {
  await foto("fout");
  throw e;
} finally { await browser.close(); }
