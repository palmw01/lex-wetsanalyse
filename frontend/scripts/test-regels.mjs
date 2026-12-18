/** Browserregressie voor de afleidingsregels (ADR-018, R2): de keten en de regelkaart op de echte Next-UI met een
 * gemockte BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * en draai `node scripts/test-regels.mjs`. Met `REGELS_SCREENSHOT=<map>` maakt hij een beeld van de kaart.
 *
 * De mock gedraagt zich als de api (`api/app/regel_store.py`, ADR-021): revisies, de smalle poort voor accorderen (een
 * passage akkoord, geen open punt), passages beoordelen, het oordeel over een voorbeeld, heropenen, en 412 bij een oude
 * revisie.
 *
 * Bewaakt:
 *  - de zijbalk heeft *Afleidingsregels* na *Begrippen*; het overzicht over werkgebieden heen heeft de vorm van de andere
 *    (statusknoppen met tellers in de URL, werkgebiedkeuze, zoeken) en een kaart opent de regel;
 *  - de tab Artefacten heeft de kaart Afleidingsregels met de telling;
 *  - de keten staat van onder naar boven (R2 vóór R4), met de basisgegevens en het signaal "zelfde uitvoer";
 *  - de regelpagina van R4: de regeltekst van de api, de voorbeeldtabel, de passages, de poort letterlijk, *volgt op* uit
 *    de relaties;
 *  - een passage akkoord geven, accorderen met een reden en heropenen, elk tegen de revisie in beeld;
 *  - een open interpretatiekeuze op een geval (R3, lessenbundel 4) houdt de poort tegen; de jurist besluit op de kaart
 *    (lezing, methode, motivering) via de ene besluitroute, en dan opent de poort;
 *  - een voorbeeld beoordeel je in de voorbeeldtabel, via de eigen route (#2361), en een open punt hang je om met de
 *    route `omhangen`, die alleen `hangt_aan` meestuurt (A2);
 *  - een 412 laadt de nieuwste stand en zegt dat;
 *  - het artefact *Open punten* (G1): alle punten met waar ze aan hangen, een voorstel van de api (G13) als voorstel,
 *    *Vraag Lex* over het begrip en het filter op waar het aan hangt, zonder export;
 *  - op 390 px schuift de pagina niet zijwaarts.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { SCHIL, controleerOnbekend, onbekend } from "./nepApi.mjs";
import { totDat } from "./wacht.mjs";

/** Paden die de werkplek hier aanroept en deze test bewust niet nabootst (`nepApi.mjs`); al het andere is een fout. */
const NIET_NAGEBOOTST = [
  /^GET \/api\/werkgebieden\/wg1\/kandidaten$/,
  /^GET \/api\/werkgebieden\/wg1\/begrippen$/,
  /^GET \/api\/begrippen$/,
];

const base = process.env.TEST_URL || "http://localhost:3109";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const errors = [], mutaties = [];
page.on("pageerror", (e) => errors.push(e.message));
await page.context().addCookies(await sessieCookies(base));
await page.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));

const nu = "2026-11-19T10:00:00Z";
const wg = { id: "wg1", naam: "Termijnen", status: "in_voorbereiding", revisie: 1, peildatum: null, aangemaakt_door: "t",
  aangemaakt: nu, gewijzigd: nu, analysevraag: "Hoe hoog is een termijnbedrag?", afbakening: "", aanleiding: "", context: "",
  doel: "", praktijkvoorbeeld: "", deelvragen: [], bronnen: [] };
const begrippen = {
  rb2: "bepalen aantal termijnen", rb4: "bepalen termijnbedrag", at: "aantal termijnen", tb: "termijnbedrag",
  ab: "bedrag van de aanslag", rb3: "bepalen aantal termijnen bij uitstel",
};
const b = (id) => ({ id, naam: begrippen[id], status: "geaccordeerd" });

/** De smalle poort (ADR-021 §6, `regel_store.poort`): een passage akkoord, geen fout voorbeeld, geen open punt. */
function poort(r) {
  const redenen = [];
  if (!r.passages.some((x) => x.beoordeling === "akkoord" && x.actueel))
    redenen.push({ code: "geen_passage", melding: "De regel rust nog op geen beoordeelde passage." });
  if (r.inhoud.voorbeelden.some((v) => v.oordeel === "nee"))
    redenen.push({ code: "fout_voorbeeld", melding: "Een voorbeeld is juridisch niet juist." });
  // Elk open punt van elke soort houdt tegen (besluit gebruiker 20 nov 2026), zoals `regel_store.poort`.
  const keuzes = openPunten.filter((p) => p.status === "open" && p.inhoud.hangt_aan.some((a) => a.id === r.id));
  if (keuzes.length) redenen.push({ code: "open_punt",
    melding: `${keuzes.length} open punt is nog niet besloten: ${keuzes.map((p) => p.inhoud.vraag.replace(/[.?]$/, "")).join("; ")}.` });
  return { mag: !redenen.length, redenen };
}

/** Het object van lessenbundel 4, zoals `open_punt_store._punt` het geeft. */
const openPunten = [{
  id: "op1", werkgebied_id: "wg1", status: "open", revisie: 1, soort: "interpretatiekeuze", soort_naam: "interpretatiekeuze",
  herkomst: "lex", keuze: null,
  inhoud: { soort: "interpretatiekeuze", vraag: "Telt een gedeeltelijke betaling als termijn?", toelichting: "",
    hangt_aan: [{ soort: "geval", id: "r4", geval: "1", bestaat: true }],
    lezingen: [
      { label: "A", omschrijving: "Ja, elke betaling telt.", grondslag: [{ soort: "markering", id: "el-r4", label: "art. 9 lid 1" }] },
      { label: "B", omschrijving: "Nee, alleen het volle termijnbedrag.", grondslag: [] }],
    te_toetsen: [{ bronsoort: "wetsgeschiedenis", omschrijving: "de MvT bij art. 9", getoetst: false, uitkomst: "" }] },
}, {
  // Een punt dat de api zelf voorstelde (G13): twee formuleringen onder één begrip, voor de wetgever.
  id: "op2", werkgebied_id: "wg1", status: "open", revisie: 1, soort: "interpretatiekeuze", soort_naam: "interpretatiekeuze",
  herkomst: "systeem", keuze: null, geadresseerde: "intern",
  inhoud: { soort: "interpretatiekeuze", vraag: "Twee formuleringen voor één begrip: bedoelt de wet hetzelfde?", toelichting: "",
    hangt_aan: [{ soort: "begrip", id: "tb", geval: "", bestaat: true }],
    lezingen: [{ label: "A", omschrijving: "Ja.", grondslag: [] }, { label: "B", omschrijving: "Nee.", grondslag: [] }],
    te_toetsen: [] },
}];
const exportVragen = [];

// De weergavestatus zoals de api hem bepaalt (`api/app/weergavestatus.py`): een concept is Te doen, met de reden.
const standVan = (x) => x.status === "concept" ? { status: "te_doen", reden: "Beoordelen en accorderen." }
  : { status: x.status === "geaccordeerd_als_beleidsregel" ? "geaccordeerd" : x.status, reden: "" };
const kort = (i) => ({ id: i, naam: begrippen[i], status: "geaccordeerd", waardebereik: null });
/** Een regel zoals `regel_store` hem geeft (ADR-021): inhoud v2, passages, relaties. */
const regel = (id, regelbegrip, uitvoer, invoer, gevallen, voorbeelden, markdown, afgeleidDoor = []) => ({
  get stand() { return standVan(this); },
  id, werkgebied_id: "wg1", status: "concept", revisie: 1, herkomst: "import", opvolger_van: null, vervangen_door: null,
  naam: begrippen[regelbegrip],
  inhoud: { soort: "rekenregel", regelbegrip_id: regelbegrip, uitvoer_begrip_id: uitvoer, onderwerp_begrip_id: "",
    tijd_begrip_id: "", lidwoord: "het", gevallen, voorbeelden, uitleg: "", toelichting: "", eigenaar: "", geldig_vanaf: "",
    geldig_tot: "", interpretatiebronnen: [] },
  regeltekst: { tekst: markdown.replace(/[_*]/g, ""), markdown, gevallen: gevallen.map((g) => ({ label: g.label, tekst: "…" })) },
  passages: [{ koppeling_id: `${id}-k1`, element_id: `el-${id}`, klasse: "Afleidingsregel", tekst: `de passage van ${id}`,
    vindplaats: "art. 9 lid 1", bronreferentie: "", beoordeling: "open", actueel: true }],
  relaties: { uitvoer: kort(uitvoer), invoer: invoer.map(kort), parameters: [],
    afgeleid_door: afgeleidDoor.map((r) => ({ id: r, naam: begrippen[`rb${r.slice(1)}`] })), invoer_van: [] },
  voorspellingen: [], signalen: [], aangemaakt_door: "import", aangemaakt: nu, gewijzigd: nu,
  geaccordeerd_door: null, geaccordeerd_op: null,
});
const waarden = (bedrag, termijnen) => [{ begrip_id: "ab", waarde: bedrag }, { begrip_id: "at", waarde: termijnen }];
const regels = {
  r4: regel("r4", "rb4", "tb", ["ab", "at"],
    [{ label: "1", voorwaarden: null, uitkomst: [{ soort: "begrip", begrip_id: "ab" }, { soort: "woord", woord: "gedeeld_door" },
      { soort: "begrip", begrip_id: "at" }] }],
    [{ geval: "", waarden: waarden("1200", "12"), uitvoer: "100", oordeel: "ja", toelichting: "" },
     { geval: "", waarden: waarden("0", "12"), uitvoer: "0", oordeel: "open", toelichting: "" }],
    "_Het termijnbedrag_ moet berekend worden als _bedrag van de aanslag_ **gedeeld door** _aantal termijnen_.", ["r2", "r3"]),
  r2: regel("r2", "rb2", "at", [],
    [{ label: "", voorwaarden: null, uitkomst: [{ soort: "waarde", waarde: "twaalf" }] }], [],
    "_Het aantal termijnen_ moet berekend worden als twaalf."),
  r3: regel("r3", "rb3", "at", [],
    [{ label: "", voorwaarden: null, uitkomst: [{ soort: "waarde", waarde: "zes" }] }], [],
    "_Het aantal termijnen_ moet berekend worden als zes."),
};
// De aanklikbare regelzin (18 dec 2026): R4 draagt de zin in delen (`zinnen`) en de begrippen met "afgeleid door",
// zoals `regel_store._regel`; R2 en R3 niet, die vallen terug op de markdown.
const tekstDeel = (tekst) => ({ soort: "tekst", tekst });
const begripDeel = (id, rol) => ({ soort: "begrip", begrip_id: id, naam: begrippen[id], rol });
regels.r4.regeltekst.gevallen = [{ label: "1", tekst: regels.r4.regeltekst.tekst, zinnen: [{ niveau: 0, delen: [
  tekstDeel("Het "), begripDeel("tb", "uitvoer"), tekstDeel(" moet berekend worden als "), begripDeel("ab", "invoer"), tekstDeel(" "),
  { soort: "woord", code: "gedeeld_door", label: "gedeeld door" }, tekstDeel(" "), begripDeel("at", "invoer"), tekstDeel("."),
] }] }];
regels.r4.begrippen = {
  tb: { ...kort("tb"), status: "concept" }, ab: kort("ab"),
  at: { ...kort("at"), afgeleid_door: [{ id: "r2", naam: begrippen.rb2 }, { id: "r3", naam: begrippen.rb3 }] },
};
const uit = (r) => ({ ...r, stand: standVan(r), poort: poort(r) });
const keten = () => ({
  regels: Object.values(regels).map((r) => ({ id: r.id, naam: r.naam, uitvoer: r.relaties.uitvoer.naam, status: r.status, soort: "rekenregel",
    gevallen: r.inhoud.gevallen.length, brontype: "wet" })),
  volgorde: ["r2", "r3", "r4"],
  pijlen: [{ van: "r2", naar: "r4", begrip_id: "at" }, { van: "r3", naar: "r4", begrip_id: "at" }],
  basisgegevens: [{ begrip_id: "ab", naam: "bedrag van de aanslag" }],
  signalen: [{ soort: "zelfde_uitvoer", regel_ids: ["r2", "r3"], begrip_id: "at",
    melding: "Meer regels leiden hetzelfde begrip af: hun gevallen moeten elkaar uitsluiten." }],
});
let botsing = false;
/** De voorstellen van Lex per blok (ADR-021 bijlage B, de wire van 7a); alleen in het scenario *Lex werkt uit*. */
let lexAan = false;
const kaartVoorstellen = [{
  id: "kv1", regel_id: "r4", run_id: "run1", actie: "uitleg", blok: "uitleg", volgorde: 0, basis: { revisie: 1, gevallen: [], tekst: "" },
  waarde: { tekst: "Het termijnbedrag is het bedrag van de aanslag, verdeeld over de termijnen." }, motivatie: "",
  aandacht: "groen", aandachtspunten: [], status: "open", reden: "", besloten_door: null, besloten_op: null, regel_revisie: null,
  gemaakt: nu,
}, {
  id: "kv2", regel_id: "r4", run_id: "run1", actie: "voorbeelden", blok: "voorbeelden", volgorde: 1, basis: { revisie: 1, gevallen: [] },
  waarde: { voorbeeld: { waarden: waarden("600", "12"), uitvoer: "60", toelichting: "Een kleine aanslag." } },
  voorspelling: { uitvoer: "50", kan: true, reden: "" }, motivatie: "", aandacht: "geel", aandachtspunten: [], status: "open",
  reden: "", besloten_door: null, besloten_op: null, regel_revisie: null, gemaakt: nu,
}];
const overzichtVragen = [];
const rij = (x) => ({ id: x.id, werkgebied_id: "wg1", werkgebied_naam: "Termijnen", naam: x.naam, uitvoer: x.relaties.uitvoer.naam,
  status: x.status, revisie: x.revisie, soort: "rekenregel", brontype: "wet", gevallen: x.inhoud.gevallen.length,
  regeltekst: x.regeltekst.tekst, herkomst: x.herkomst, gewijzigd: nu, stand: standVan(x) });

await page.route("**/api/**", async (route) => {
  const req = route.request(), url = new URL(req.url()), p = url.pathname, m = req.method();
  if (p.startsWith("/api/auth/")) return route.continue();
  if (p === "/api/regels") {
    overzichtVragen.push(url.search);
    const status = url.searchParams.get("status");
    const alle = Object.values(regels).map(rij);
    const per_status = {};
    for (const x of alle) per_status[x.status] = (per_status[x.status] ?? 0) + 1;
    // stand: de weergavestatus (de chip); per_stand telt hem, elkaar uitsluitend.
    const stand = url.searchParams.get("stand");
    const resultaten = alle.filter((x) => (!status || x.status === status) && (!stand || x.stand.status === stand));
    const per_stand = {};
    for (const x of alle) per_stand[x.stand.status] = (per_stand[x.stand.status] ?? 0) + 1;
    return route.fulfill({ json: { resultaten, totaal: resultaten.length, per_status, per_stand } });
  }
  if (p === "/api/werkgebieden" && m === "GET") return route.fulfill({ json: { werkgebieden: [wg] } });
  if (p === "/api/werkgebieden/wg1") return route.fulfill({ json: wg });
  if (p === "/api/werkgebieden/wg1/open-punten" && m === "GET") {
    // Zonder `aan`: de stand van het werkgebied (de artefactkaart); met `aan=regel`: de regelkaart.
    if (!url.searchParams.get("aan")) {
      const labels = url.searchParams.get("labels") === "true";
      const naam = { r4: "regel “bepalen termijnbedrag”", tb: "begrip “termijnbedrag”" };
      const label = (a) => (a.soort === "geval" ? `geval “${a.geval}” van ${naam[a.id]}` : naam[a.id]);
      const metLabels = (x) => ({ ...x, inhoud: { ...x.inhoud, hangt_aan: x.inhoud.hangt_aan.map((a) => ({ ...a, label: label(a) })) } });
      return route.fulfill({ json: { open_punten: labels ? openPunten.map(metLabels) : openPunten } });
    }
    assert.equal(url.searchParams.get("aan"), "regel");
    const id = url.searchParams.get("aan_id");
    return route.fulfill({ json: { open_punten: openPunten.filter((x) => x.inhoud.hangt_aan.some((a) => a.id === id)) } });
  }
  if (p === "/api/werkgebieden/wg1/open-punten/export" && m === "GET") {
    exportVragen.push(url.search);
    return route.fulfill({ body: "%PDF-1.7", headers: { "content-type": "application/pdf",
      "content-disposition": 'attachment; filename="open-punten-beleid-termijnen.pdf"' } });
  }
  const besluit = p.match(/^\/api\/werkgebieden\/wg1\/open-punten\/(\w+)\/besluit$/);
  if (besluit && m === "POST") {
    const body = req.postDataJSON();
    mutaties.push({ m, rest: `open-punten/${besluit[1]}/besluit`, body });
    const punt = openPunten.find((x) => x.id === besluit[1]);
    punt.keuze = body.gekozen || body.motivering ? { ...body, door: "browser-test", op: nu } : null;
    punt.status = punt.keuze ? "gekozen" : "open";
    punt.revisie += 1;
    return route.fulfill({ json: punt });
  }
  const omhang = p.match(/^\/api\/werkgebieden\/wg1\/open-punten\/(\w+)\/omhangen$/);
  if (omhang && m === "POST") {
    const body = req.postDataJSON();
    mutaties.push({ m, rest: `open-punten/${omhang[1]}/omhangen`, body });
    const punt = openPunten.find((x) => x.id === omhang[1]);
    punt.inhoud.hangt_aan = body.hangt_aan.map((a) => ({ geval: "", ...a, bestaat: true }));
    punt.revisie += 1;
    return route.fulfill({ json: punt });
  }
  if (p === "/api/werkgebieden/wg1/regels" && m === "GET") return route.fulfill({ json: { regels: Object.values(regels).map(uit) } });
  if (p === "/api/werkgebieden/wg1/regels/hierarchie") return route.fulfill({ json: keten() });
  // De voorstellen van Lex (ADR-021 §7) staan op de tab Regels; hier zijn er geen.
  if (p === "/api/werkgebieden/wg1/regels/voorstellen" && m === "GET") return route.fulfill({ json: { voorstellen: [] } });
  const een = p.match(/^\/api\/werkgebieden\/wg1\/regels\/(r\d)(?:\/(.+))?$/);
  if (een) {
    const r = regels[een[1]], rest = een[2] ?? "";
    if (m === "GET" && !rest) return route.fulfill({ json: uit(r) });
    if (m === "GET" && rest === "kaart-voorstellen")
      return route.fulfill({ json: { voorstellen: lexAan ? kaartVoorstellen.filter((v) => v.regel_id === r.id && v.status === "open") : [], runs: {} } });
    const kaart = rest.match(/^kaart-voorstellen\/(\w+)\/(overnemen|afwijzen)$/);
    if (kaart && m === "POST") {
      const body = req.postDataJSON();
      mutaties.push({ m, rest, body });
      const v = kaartVoorstellen.find((x) => x.id === kaart[1]);
      if (kaart[2] === "afwijzen") {
        v.status = "afgewezen";
        return route.fulfill({ json: { voorstellen: [], runs: {} } });
      }
      if (body.verwachte_revisie !== r.revisie) return route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict" } } });
      r.inhoud.uitleg = body.aanpassing ?? v.waarde.tekst;
      v.status = body.aanpassing ? "aangepast" : "overgenomen";
      r.revisie += 1;
      return route.fulfill({ json: uit(r) });
    }
    if (m === "GET" && rest === "revisies")
      return route.fulfill({ json: { revisies: [{ revisie: r.revisie, actie: "regel-aangemaakt", detail: null, status: r.status, actor: "import", tijdstip: nu }] } });
    if (m === "DELETE" && !rest) {
      mutaties.push({ m, rest, q: url.search });
      delete regels[een[1]];
      return route.fulfill({ json: {} });
    }
    const body = req.postDataJSON();
    mutaties.push({ m, rest, body });
    if (botsing) {
      botsing = false;
      r.revisie += 1;
      return route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict", melding: "De regel is intussen gewijzigd." } } });
    }
    if (body.verwachte_revisie !== r.revisie) return route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict" } } });
    const vb = rest.match(/^voorbeelden\/(\d+)\/oordeel$/);
    if (m === "PATCH" && !rest) {
      // Eén blok bewaren: alleen de meegestuurde delen van de inhoud (review F4).
      Object.assign(r.inhoud, body.inhoud ?? {});
      if (body.naam) r.naam = body.naam;
    } else if (rest === "passages/beoordelen" && m === "POST") {
      for (const x of r.passages) if (body.koppeling_ids.includes(x.koppeling_id)) x.beoordeling = body.beoordeling;
    } else if (vb && m === "POST") r.inhoud.voorbeelden[Number(vb[1]) - 1].oordeel = body.oordeel;
    else if (rest === "accorderen") {
      const pt = poort(r);
      if (!pt.mag) return route.fulfill({ status: 409, json: { detail: { fout: "poort", melding: pt.redenen.map((x) => x.melding).join(" ") } } });
      r.status = "geaccordeerd";
      r.geaccordeerd_door = "browser-test";
      r.geaccordeerd_op = nu;
    } else if (rest === "heropenen") r.status = "concept";
    else return onbekend(route);
    r.revisie += 1;
    return route.fulfill({ json: uit(r) });
  }
  if (p === "/api/gesprekken") return route.fulfill({ json: [] });
  if (p.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
  return onbekend(route, { stil: [...SCHIL, ...NIET_NAGEBOOTST], leeg: {}, stilStatus: 404 });
});

try {
  // De zijbalk: Afleidingsregels na Begrippen, naar het overzicht over werkgebieden heen.
  await page.goto(`${base}/begrippen`);
  const nav = page.getByRole("navigation", { name: "Overzichten" });
  await nav.getByRole("link", { name: "Afleidingsregels" }).waitFor();
  const items = await nav.getByRole("link").allInnerTexts();
  assert.deepEqual(items.map((t) => t.trim()), ["Werkgebieden", "Annotaties", "Begrippen", "Afleidingsregels"]);
  await nav.getByRole("link", { name: "Afleidingsregels" }).click();
  await page.waitForURL("**/afleidingsregels");
  assert.equal(await nav.getByRole("link", { name: "Afleidingsregels" }).getAttribute("aria-current"), "page");
  const overzicht = page.getByTestId("regels-overzicht");
  await overzicht.locator("[data-regel-kaart=r4]").waitFor();
  assert.equal(await overzicht.locator("[data-regel-kaart]").count(), 3);
  await overzicht.locator("[data-regel-kaart=r4]").getByText("moet berekend worden als", { exact: false }).waitFor();
  if (process.env.REGELS_SCREENSHOT) await page.screenshot({ path: `${process.env.REGELS_SCREENSHOT}/overzicht.png` });
  // Dezelfde chips als de regels in een werkgebied (lib/status.ts): een concept gaat op in Te doen.
  const chips = await page.locator("[data-overzichtbalk] button").allInnerTexts();
  assert.deepEqual(chips.slice(0, 6), ["Alle (3)", "Te doen (3)", "Geaccordeerd (0)", "Gevalideerd (0)", "Afgewezen (0)", "Vervangen (0)"]);
  await page.getByRole("button", { name: "Te doen (3)" }).click();
  await page.waitForURL("**/afleidingsregels?status=te_doen");
  await totDat(() => overzichtVragen.at(-1) === "?stand=te_doen");
  assert.equal(overzichtVragen.at(-1), "?stand=te_doen", "het filter gaat naar de api");
  assert.equal(await overzicht.locator('[data-stand="te_doen"]').count(), 3);
  // Eén status per kaartje: een concept draagt alleen Te doen.
  assert.doesNotMatch(await overzicht.locator("[data-regel-kaart=r4]").innerText(), /Concept/);
  if (process.env.SCREENSHOT_DIR) {
    await page.waitForTimeout(400); // de kleurovergang van de chips
    await page.screenshot({ path: `${process.env.SCREENSHOT_DIR}/afleidingsregels-te-doen-1280.png`, fullPage: true });
  }
  await page.getByRole("button", { name: "Geaccordeerd (0)", exact: true }).click();
  await page.getByText("Geen afleidingsregels bij deze filters.").waitFor();
  await page.getByRole("button", { name: "Alle (3)" }).click();
  // Een oude link op Concept opent Te doen.
  await page.goto(`${base}/afleidingsregels?status=concept`);
  await overzicht.locator("[data-regel-kaart=r2]").waitFor();
  assert.equal(await page.getByRole("button", { name: /^Te doen/ }).getAttribute("aria-pressed"), "true");
  await totDat(() => overzichtVragen.at(-1) === "?stand=te_doen");
  await overzicht.locator("[data-regel-kaart=r2]").getByRole("link", { name: "bepalen aantal termijnen", exact: true }).click();
  await page.waitForURL("**/werkgebieden/wg1/regels/r2");
  await page.locator("[data-regel-inhoud=r2]").waitFor();

  // De kaart op de tab Artefacten.
  await page.goto(`${base}/werkgebieden/wg1/artefacten`);
  const kaart = page.locator('[data-artefact-kaart="regels"]');
  await kaart.waitFor();
  await kaart.getByText("3 regels").waitFor();
  await kaart.getByText("0 van 3 geaccordeerd").waitFor();

  // De keten: de kaartjes van het regeloverzicht (16 dec 2026), in de volgorde van de keten.
  await kaart.click();
  await page.waitForURL("**/werkgebieden/wg1/artefacten/regels");
  const lijst = page.locator("[data-regel-keten-lijst]");
  await lijst.waitFor();
  await lijst.locator("[data-regel-kaart=r4]").waitFor();
  const volgorde = await lijst.locator("[data-regel-kaart]").evaluateAll((els) => els.map((e) => e.getAttribute("data-regel-kaart")));
  assert.deepEqual(volgorde, ["r2", "r3", "r4"], "van onder naar boven");
  if (process.env.REGELS_SCREENSHOT) await page.screenshot({ path: `${process.env.REGELS_SCREENSHOT}/keten.png`, fullPage: true });
  // De balk van elk overzicht (`lib/status.ts`): Alle · Te doen · …; een concept is te doen, met het gele label en de
  // zin wat accorderen nog vraagt.
  assert.deepEqual(await lijst.locator("[data-overzichtbalk] [data-keuzerij] button").allInnerTexts(),
    ["Alle (3)", "Te doen (3)", "Geaccordeerd (0)", "Gevalideerd (0)", "Afgewezen (0)", "Vervangen (0)"]);
  assert.equal(await lijst.locator('[data-regel-kaart] [data-stand="te_doen"]').count(), 3);
  assert.equal(await lijst.locator("[data-regel-kaart] [data-te-doen]").count(), 3);
  await lijst.getByRole("button", { name: "Geaccordeerd (0)" }).click();
  await lijst.getByText("Geen afleidingsregels bij deze keuze.").waitFor();
  await lijst.getByRole("button", { name: "Te doen (3)" }).click();
  await lijst.getByLabel("Afleidingsregels doorzoeken").fill("termijnbedrag");
  await totDat(async () => (await lijst.locator("[data-regel-kaart]").count()) >= 1
    && (await lijst.locator("[data-regel-kaart]").count()) < 3);
  if (process.env.SCREENSHOT_DIR) {
    await page.waitForTimeout(300);  // de overgang van de chips
    await page.screenshot({ path: `${process.env.SCREENSHOT_DIR}/regels-te-doen-1280.png`, fullPage: true });
  }
  await lijst.getByLabel("Afleidingsregels doorzoeken").fill("");
  await lijst.getByRole("button", { name: "Alle (3)" }).click();
  await lijst.locator("[data-regel-kaart]").nth(2).waitFor();
  // Signalen en basisgegevens staan op de tab Samenhang (17 dec 2026), niet bij de kaartjes.
  assert.equal(await lijst.locator("[data-keten-signaal], [data-basisgegevens]").count(), 0);

  // De regelkaart van R4.
  await lijst.locator("[data-regel-kaart=r4]").getByText("nr. 3 in de keten", { exact: false }).waitFor();
  await lijst.locator("[data-regel-kaart=r4] a").first().click();
  await page.waitForURL("**/werkgebieden/wg1/regels/r4");
  const r4 = page.locator("[data-regel-inhoud=r4]");
  await r4.waitFor();
  await page.getByRole("heading", { name: "bepalen termijnbedrag", level: 1 }).waitFor();
  const tekst = r4.locator("[data-regeltekst]");
  await tekst.getByText("moet berekend worden als", { exact: false }).waitFor();
  assert.equal(await tekst.locator("strong", { hasText: "gedeeld door" }).count(), 1, "het operatorbegrip vet");
  // Elk begrip in de zin is een BegripVerwijzing: naar de begrippagina, een concept met een stippellijn, en bij invoer
  // die een andere regel afleidt een pijltje naar die regel.
  const tb = tekst.getByRole("link", { name: "termijnbedrag (concept)", exact: true });
  assert.equal(await tb.getAttribute("href"), "/werkgebieden/wg1/begrippen/tb");
  assert.equal(await tb.getAttribute("data-begrip-vast"), "nee", "een conceptbegrip met een stippellijn");
  assert.equal(await tekst.getByRole("link", { name: "aantal termijnen", exact: true }).getAttribute("href"), "/werkgebieden/wg1/begrippen/at");
  assert.equal(await tekst.locator('[data-begrip-afleiding="r2"]').count(), 1, "een pijltje naar de regel die het afleidt");
  const tabel = r4.locator("[data-voorbeeld-tabel]");
  await tabel.locator('[data-rij="uitvoer"]').getByText("100", { exact: true }).waitFor();
  assert.equal(await tabel.locator('[data-voorbeeld-oordeel-cel="ja"]').count(), 1);
  await r4.locator("[data-regel-poort]").getByText("De regel rust nog op geen beoordeelde passage.").waitFor();
  const volgtOp = r4.locator('[data-regel-relatie="volgt op"]');
  await volgtOp.getByRole("link", { name: "bepalen aantal termijnen", exact: true }).waitFor();
  assert.equal(await volgtOp.locator("[data-relatie-regel]").count(), 2, "volgt op R2 en R3");
  assert.equal(await volgtOp.locator('[data-relatie-via] [data-begrip-verwijzing="at"]').count(), 2, "via het begrip aantal termijnen");
  assert.equal(await r4.locator("[data-regel-accorderen]").isDisabled(), true, "de poort is dicht");

  // Een voorbeeld beoordeel je in de tabel (#2361): Ja, en Juist? bevestigt; het oordeel gaat via de eigen route.
  // Een BeslisKnop: de eerste klik vraagt, de tweede beslist; het label verandert ertussen, dus houd het element vast.
  const ja2 = await tabel.getByRole("button", { name: "Voorbeeld 2 is juridisch juist" }).elementHandle();
  await ja2.click();
  await ja2.click();
  await tabel.locator('[data-voorbeeld-oordeel-cel="ja"]').nth(1).waitFor();
  assert.deepEqual(mutaties.at(-1), { m: "POST", rest: "voorbeelden/2/oordeel", body: { verwachte_revisie: 1, oordeel: "ja" } });

  // Een passage akkoord geven: de grondslag staat, maar de open keuze houdt de poort nog dicht (R3).
  const akkoord = await r4.getByRole("button", { name: "Akkoord met “de passage van r4”" }).elementHandle();
  await akkoord.click();
  await akkoord.click();
  await r4.locator("[data-regel-poort]").getByText("open punt is nog niet besloten", { exact: false }).waitFor();
  assert.deepEqual(mutaties.at(-1), { m: "POST", rest: "passages/beoordelen",
    body: { verwachte_revisie: 2, koppeling_ids: ["r4-k1"], beoordeling: "akkoord" } });

  // Het open punt staat op de kaart als voorstel van Lex, met de lezingen, de grondslag en wat nog getoetst moet worden.
  const punt = r4.locator("[data-open-punt=op1]");
  await punt.getByText("Voorstel van Lex").waitFor();
  await punt.getByText("geval 1").waitFor();
  await punt.getByText("Nog te toetsen: wetsgeschiedenis (de MvT bij art. 9)").waitFor();
  await punt.getByText("Waarop lezing A rust (1)").click();
  assert.equal(await punt.getByRole("link", { name: "art. 9 lid 1" }).getAttribute("href"), "/annotaties/element/el-r4?werkgebied=wg1");
  // Besluiten vraagt een lezing, de methode en een motivering; het besluit gaat via de route van het open punt.
  await punt.locator("[data-besluit-vastleggen]").click();
  await punt.getByText("Kies een lezing.").waitFor();
  await punt.getByRole("radio", { name: "Lezing B" }).check();
  assert.equal(await punt.getByText("Kies een lezing.").count(), 0, "de melding gaat weg na het kiezen");
  await punt.getByRole("combobox", { name: "Methode van de interpretatie" }).selectOption("grammaticaal");
  await punt.getByRole("textbox", { name: "Waarom deze lezing" }).fill("Lid 1 spreekt van het termijnbedrag.");
  if (process.env.REGELS_SCREENSHOT) await page.screenshot({ path: `${process.env.REGELS_SCREENSHOT}/open-punt.png`, fullPage: true });
  await punt.locator("[data-besluit-vastleggen]").click();
  await r4.locator('[data-open-punt=op1][data-status="gekozen"]').getByText("Lezing B (grammaticaal): Lid 1 spreekt van het termijnbedrag.").waitFor();
  assert.deepEqual(mutaties.at(-1), { m: "POST", rest: "open-punten/op1/besluit", body: { verwachte_revisie: 1, gekozen: "B",
    motivering: "Lid 1 spreekt van het termijnbedrag.", methode: "grammaticaal" } });
  await r4.locator("[data-regel-poort]").waitFor({ state: "detached" });
  assert.equal(await r4.locator("[data-regel-accorderen]").isDisabled(), false, "de reden is optioneel");
  await r4.locator("[data-regel-reden]").fill("Volgt letterlijk uit art. 9 lid 1.");
  if (process.env.REGELS_SCREENSHOT) await page.screenshot({ path: `${process.env.REGELS_SCREENSHOT}/regelkaart.png`, fullPage: true });
  await r4.locator("[data-regel-accorderen]").click();
  await page.locator('[data-regel-inhoud=r4][data-regel-status="geaccordeerd"]').waitFor();
  assert.deepEqual(mutaties.at(-1).body, { verwachte_revisie: 3, reden: "Volgt letterlijk uit art. 9 lid 1." });

  // Omhangen (A2): van geval 1 naar de hele regel; alleen `hangt_aan` gaat mee.
  const om = r4.locator("[data-omhangen=op1]");
  await om.getByText("Omhangen", { exact: true }).first().click();
  await om.getByRole("combobox", { name: "Naar geval" }).getByRole("option", { name: "Geval 1" }).waitFor({ state: "attached" });
  await om.locator("[data-omhangen-vastleggen]").click();
  for (let i = 0; i < 50 && mutaties.at(-1).rest !== "open-punten/op1/omhangen"; i++) await page.waitForTimeout(100);
  assert.deepEqual(mutaties.at(-1), { m: "POST", rest: "open-punten/op1/omhangen",
    body: { verwachte_revisie: 2, hangt_aan: [{ soort: "regel", id: "r4" }] } });

  // Een 412 laadt de nieuwste stand en zegt het; de handeling gaat niet stil opnieuw.
  botsing = true;
  const voor = mutaties.length;
  await r4.getByRole("button", { name: "Heropenen", exact: true }).click();
  await page.locator("[data-regel-melding]").getByText("Iemand anders wijzigde deze regel net", { exact: false }).waitFor();
  assert.equal(mutaties.length, voor + 1);
  await r4.getByRole("button", { name: "Heropenen", exact: true }).click();
  await page.locator('[data-regel-inhoud=r4][data-regel-status="concept"]').waitFor();

  // Nooit stil overschrijven (review F4): wijzigt een ander het blok terwijl het openstaat, dan geeft opslaan een 412, laadt
  // de nieuwste stand, en zet het blok beide standen naast elkaar. Opslaan staat uit tot de jurist kiest.
  await r4.getByRole("button", { name: "Regel bewerken" }).click();
  const regelVorm = r4.getByRole("group", { name: "Regel bewerken" });
  await regelVorm.getByLabel("Uitleg").fill("Mijn uitleg.");
  regels.r4.inhoud.uitleg = "Uitleg van een collega.";
  regels.r4.revisie += 1;
  await regelVorm.getByRole("button", { name: "Opslaan" }).click();
  const conflict = regelVorm.locator("[data-bewerk-conflict]");
  await conflict.getByText("Nu bewaard: Uitleg van een collega.").waitFor();
  await conflict.getByText("Jouw stand: Mijn uitleg.").waitFor();
  assert.equal(await regelVorm.getByRole("button", { name: "Opslaan" }).isDisabled(), true, "opslaan staat uit bij een conflict");
  await conflict.getByRole("button", { name: "Mijn stand houden" }).click();
  await regelVorm.getByRole("button", { name: "Opslaan" }).click();
  await regelVorm.waitFor({ state: "detached" });
  assert.equal(mutaties.at(-1).m, "PATCH");
  assert.equal(mutaties.at(-1).body.inhoud.uitleg, "Mijn uitleg.");
  assert.equal(mutaties.at(-1).body.verwachte_revisie, regels.r4.revisie - 1, "de tweede poging draagt de nieuwste revisie");

  // Smal scherm.
  // Dezelfde indeling op elke plek (`SplitDetail`): breed de beoordeling in een zijkolom, smal eronder.
  const kolommen = () => page.locator("[data-regel-inhoud=r4] [data-split-detail]").first().evaluate((el) => {
    const [h, z] = [el.children[0].getBoundingClientRect(), el.children[1].getBoundingClientRect()];
    return z.left >= h.right - 1 ? "naast" : "onder";
  });
  assert.equal(await kolommen(), "naast", "de regelpagina breed: de zijkolom ernaast");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await page.locator("[data-regel-inhoud=r4]").waitFor();
  await page.locator("[data-regel-inhoud=r4] [data-open-punt=op1]").waitFor();
  assert.equal(await kolommen(), "onder", "de regelpagina op 390 px: onder elkaar");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, "geen zijwaartse scroll");
  if (process.env.REGELS_SCREENSHOT) await page.screenshot({ path: `${process.env.REGELS_SCREENSHOT}/regelkaart-390.png`, fullPage: true });

  // Het artefact Open punten (G1, plan methode-gaten): alle punten van het werkgebied met waar ze aan hangen, filters, en
  // geen export (9 dec 2026). Nog op 390 px: de pagina schuift niet zijwaarts.
  await page.goto(`${base}/werkgebieden/wg1/artefacten/open-punten`);
  const puntenLijst = page.locator("[data-open-punten-lijst]");
  await puntenLijst.locator("[data-open-punt=op2]").getByText("begrip “termijnbedrag”").waitFor();
  // op1 is hierboven omgehangen van geval 1 naar de hele regel.
  await puntenLijst.locator("[data-open-punt=op1]").getByText("regel “bepalen termijnbedrag”", { exact: true }).waitFor();
  await puntenLijst.locator("[data-open-punt=op2]").getByText("Voorstel van Lex").waitFor();
  assert.equal(await puntenLijst.locator("[data-open-punt=op2] [data-vraag-lex=begrip]").count(), 1, "Vraag Lex over het begrip");
  await puntenLijst.locator("[data-filter-aan]").selectOption("begrip");
  await puntenLijst.locator("[data-open-punt=op1]").waitFor({ state: "detached" });
  assert.equal(await puntenLijst.locator("[data-open-punt]").count(), 1);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, "geen zijwaartse scroll");
  assert.equal(await page.getByRole("button", { name: "Exporteren" }).count(), 0, "geen exportmenu (9 dec 2026)");
  if (process.env.REGELS_SCREENSHOT) await page.screenshot({ path: `${process.env.REGELS_SCREENSHOT}/open-punten-390.png`, fullPage: true });

  // De tabs Regels · Markeringen · Samenhang (17 dec 2026): de keten van onder naar boven met signaal en basisgegevens.
  await page.goto(`${base}/werkgebieden/wg1/artefacten/regels`);
  await page.getByRole("link", { name: "Samenhang" }).click();
  await page.waitForURL("**/artefacten/regels?deel=samenhang");
  const keten = page.locator("[data-regel-keten-lijst]");
  await keten.locator('[data-keten-signaal="zelfde_uitvoer"]').waitFor();
  await keten.locator("[data-basisgegevens]").getByText("bedrag van de aanslag").waitFor();
  assert.deepEqual(await keten.locator("[data-regel-rij]").evaluateAll((els) => els.map((e) => e.getAttribute("data-regel-rij"))),
    ["r2", "r3", "r4"]);
  // Lex werkt de regel uit (ADR-021 bijlage B): de voorstellen staan onder hun blok, op de kaart van het begrip.
  await page.setViewportSize({ width: 1280, height: 900 });
  lexAan = true;
  await page.goto(`${base}/werkgebieden/wg1/regels/r4`);
  const uitlegVoorstel = page.locator('[data-blok="regel"] [data-voorstel="kv1"]');
  await uitlegVoorstel.waitFor();
  assert.equal(await uitlegVoorstel.getByRole("button", { name: "Aanpassen" }).count(), 1, "uitleg is aan te passen");
  const vbVoorstel = page.locator('[data-blok="voorbeelden"] [data-voorstel="kv2"]');
  await vbVoorstel.waitFor();
  assert.equal(await vbVoorstel.locator("[data-uitvoer-lex]").textContent(), "60");
  assert.equal(await vbVoorstel.locator("[data-voorspelling-code]").textContent(), "50");
  await vbVoorstel.locator("[data-voorspelling-wijkt-af]").waitFor();
  assert.equal(await vbVoorstel.getByRole("button", { name: "Aanpassen" }).count(), 0, "een voorbeeld pas je aan in de tabel");
  await uitlegVoorstel.getByRole("button", { name: "Overnemen" }).click();
  await uitlegVoorstel.waitFor({ state: "detached" });
  await page.locator("[data-regel-lees]").getByText("verdeeld over de termijnen").waitFor();
  const over = mutaties.find((x) => x.rest === "kaart-voorstellen/kv1/overnemen");
  assert.equal(typeof over?.body.verwachte_revisie, "number", "overnemen draagt de revisie");
  await vbVoorstel.getByRole("button", { name: "Afwijzen" }).click();
  await vbVoorstel.getByLabel("Reden van afwijzen").fill("past niet");
  await vbVoorstel.getByRole("button", { name: "Afwijzen" }).click();
  await vbVoorstel.waitFor({ state: "detached" });
  assert.deepEqual(mutaties.find((x) => x.rest === "kaart-voorstellen/kv2/afwijzen")?.body, { reden: "past niet" });
  lexAan = false;

  // Verwijderen staat in het menu ⋯ van de regelpagina, net als bij een scenario (9 dec 2026), en gaat terug naar de keten.
  await page.goto(`${base}/werkgebieden/wg1/regels/r4`);
  await page.locator("[data-regel-inhoud=r4]").waitFor();
  await page.locator("[data-paginakop]").getByRole("button", { name: "Meer voor deze regel" }).click();
  await page.getByRole("menuitem", { name: "Afleidingsregel verwijderen" }).click();
  await page.getByRole("menuitem", { name: "Verwijderen?", exact: true }).click();
  await page.waitForURL("**/werkgebieden/wg1/artefacten/regels");
  assert.equal(mutaties.at(-1).m, "DELETE");
  assert.match(mutaties.at(-1).q, /^\?verwachte_revisie=\d+$/);

  assert.deepEqual(errors, []);
  controleerOnbekend();
  console.log("Browser OK: open punt op een geval houdt de poort tegen, besluit op de kaart via de ene route; Afleidingsregels in de zijbalk en het overzicht met tellers, filter in de URL en doorklikken; kaart Afleidingsregels, de keten van onder naar boven met basisgegevens en signaal, de regelpagina met regeltekst, voorbeeldtabel, passages, poort en relaties; voorstellen van Lex onder hun blok, overnemen en afwijzen; voorbeeld beoordeeld in de tabel; passage akkoord, accorderen met reden, omhangen, 412 en heropenen; een wijziging van een ander naast de eigen stand bij een open blok; smal scherm; verwijderen via ⋯.");
} finally {
  await browser.close();
}
