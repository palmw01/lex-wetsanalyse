/** Browserregressie voor de begrippenwerkplek (spoor D, levering 2) op de echte Next-UI met een
 * gemockte BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * en draai `node scripts/test-begrippen.mjs` (na npx playwright install chromium).
 *
 * De mock gedraagt zich als de api (api/app/begrip_store.py): revisies met 412, de poort met
 * dezelfde zinnen, één primaire duiding per element (409 `al_primair`), zonder export. Het pad is de
 * acceptatie uit PLAN D: uit annotaties in twee regelingen één begrip maken (onder Nog zonder begrip), het beoordelen en
 * accorderen, en elke passage terugvinden.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { SCHIL, controleerOnbekend, metBegripStand, onbekend } from "./nepApi.mjs";

/** Paden die de werkplek hier aanroept en deze test bewust niet nabootst (`nepApi.mjs`); ze krijgen de 404 van
 *  vroeger. Al het andere is een fout. */
const NIET_NAGEBOOTST = [
  /^GET \/api\/werkgebieden\/wg1\/kandidaten$/,
  /^GET \/api\/werkgebieden\/wg1\/annotatie-werkvoorraad$/,
  /^GET \/api\/werkgebieden\/wg1\/begrippen\/b3\/voorstellen$/,
  /^GET \/api\/werkgebieden\/wg1\/herbeoordelingen$/,
  /^GET \/api\/werkgebieden\/wg1\/begrippen\/conformiteit$/,
  /^GET \/api\/werkgebieden\/wg1\/relaties$/,
  /^POST \/api\/annotatie\/v2\/plaatsen$/,
  /^GET \/api\/werkgebieden\/wg1\/begrippen\/b7\/voorstellen$/,
];

const base = process.env.TEST_URL || "http://localhost:3109";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
const page = await context.newPage();
const errors = [], requests = [];
page.on("pageerror", (e) => errors.push(e.message));
await context.addCookies(await sessieCookies(base));
await page.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));

const nu = "2026-10-15T10:00:00+00:00";
const IW = "urn:bwb:BWBR0004770", AWR = "urn:bwb:BWBR0002320";
const ART9 = `${IW}:artikel:9`, ART2 = `${AWR}:artikel:2`;
const wg = { id: "wg1", naam: "Invordering", analysevraag: "", afbakening: "", peildatum: null, status: "actief", revisie: 3,
  aangemaakt_door: "browser-test", aangemaakt: nu, gewijzigd: nu, gearchiveerd: null,
  bronnen: [
    { id: "s1", bron_iri: ART9, bereik: "onderliggend", rol: "analyseren", reden: "", label: "Invorderingswet 1990 – artikel 9", bwb_id: "BWBR0004770", snapshot_id: "s", bron_hash: "h", toegevoegd_door: "a", toegevoegd: nu },
    { id: "s2", bron_iri: ART2, bereik: "onderliggend", rol: "analyseren", reden: "", label: "AWR – artikel 2", bwb_id: "BWBR0002320", snapshot_id: "s", bron_hash: "h", toegevoegd_door: "a", toegevoegd: nu },
  ] };
// Vier annotatie-elementen; e2 is nog niet door een jurist beoordeeld, e4 duidt al "Ontvanger" aan.
const elementen = {
  e1: { tekst: "de belastingschuldige", eigenaar_iri: `${ART9}:lid:1`, vindplaats: "Invorderingswet 1990 – artikel 9 · Lid 1", selectie: "s1", lifecycle: "human_approved" },
  e2: { tekst: "degene die de belasting verschuldigd is", eigenaar_iri: `${ART9}:lid:2`, vindplaats: "Invorderingswet 1990 – artikel 9 · Lid 2", selectie: "s1", lifecycle: "voorgesteld" },
  e3: { tekst: "de belastingplichtige", eigenaar_iri: ART2, vindplaats: "AWR – artikel 2", selectie: "s2", lifecycle: "human_approved" },
  e4: { tekst: "de ontvanger", eigenaar_iri: `${ART9}:lid:1`, vindplaats: "Invorderingswet 1990 – artikel 9 · Lid 1", selectie: "s1", lifecycle: "human_approved" },
};
const inventaris = () => ({ werkgebied_id: "wg1", revisie: wg.revisie, volledig: true,
  selecties: wg.bronnen.map((s) => ({ id: s.id, bron_iri: s.bron_iri, label: s.label, rol: s.rol, bereik: s.bereik,
    aantal: 2, afgewezen: 0, bron_gewijzigd: false, onbereikbaar: null })),
  elementen: Object.entries(elementen).map(([id, e]) => ({ id, klasse: "Rechtssubject", tekst: e.tekst, lifecycle: e.lifecycle,
    eigenaar_iri: e.eigenaar_iri, laag_id: "l", ankers: [], rol: "analyseren", selecties: [e.selectie], deels_buiten: false })) });

const LEEG = { naam: "", alternatieve_termen: [], context: "", definitie: "", definitie_herkomst: null, uitleg: "", voorbeelden: [] };
const begrippen = new Map();
let teller = 0, conflictBijOpslaan = false;
const koppeling = (bid, eid, rol) => ({ id: `k${++teller}`, begrip_id: bid, element_id: eid, rol, motivatie: "",
  bewijs: { tekst: elementen[eid].tekst, klasse: "Rechtssubject", ankers: [], eigenaar_iri: elementen[eid].eigenaar_iri,
    laag_id: "l", snapshot_id: "s", lifecycle: elementen[eid].lifecycle, vindplaats: elementen[eid].vindplaats, element_hash: "h" },
  beoordeling: "open", beoordeeld_door: null, beoordeeld_op: null, toegevoegd_door: "browser-test", toegevoegd: nu });
function maak(naam, eids = [], rol = "duiding") {
  const id = `b${++teller}`;
  begrippen.set(id, { id, status: "concept", revisie: 1, inhoud: { ...LEEG, naam }, aangemaakt_door: "browser-test",
    aangemaakt: nu, gewijzigd: nu, geaccordeerd_door: null, geaccordeerd_op: null, geaccordeerd_revisie: null,
    koppelingen: eids.map((e) => koppeling(id, e, rol)), revisies: [{ revisie: 1, actie: "begrip-aangemaakt", detail: { element_ids: eids }, actor: "browser-test" }] });
  return id;
}
maak("Ontvanger", ["e4"]);                        // e4 duidt al een begrip aan
const meervoud = (n, een, meer) => (n === 1 ? een : meer.replace("{n}", n));
function poort(b) {
  const r = [], i = b.inhoud;
  if (!i.definitie.trim()) r.push("Er is nog geen definitie.");
  if (!i.context.trim()) r.push("De toelichting ontbreekt.");
  const dragend = b.koppelingen.filter((k) => k.rol !== "context" && k.beoordeling !== "afgewezen");
  if (!dragend.some((k) => k.rol === "duiding")) r.push("Er is nog geen passage die dit begrip aanduidt.");
  const open = dragend.filter((k) => k.beoordeling === "open").length;
  if (open) r.push(meervoud(open, "1 dragende koppeling is nog niet beoordeeld.", "{n} dragende koppelingen zijn nog niet beoordeeld."));
  const onb = dragend.filter((k) => elementen[k.element_id].lifecycle !== "human_approved").length;
  if (onb) r.push(meervoud(onb, "1 dragende annotatie is nog niet door een jurist beoordeeld.", "{n} dragende annotaties zijn nog niet door een jurist beoordeeld."));
  return { mag: !r.length, redenen: r };
}
const uit = (b) => {
  const { revisies, ...rest } = b;
  const koppelingen = b.koppelingen.map((k) => ({ ...k, actualiteit: "actueel", lifecycle_nu: elementen[k.element_id].lifecycle,
    annotatie_beoordeeld: elementen[k.element_id].lifecycle === "human_approved" }));
  const p = poort(b);
  // De weergavestatus zoals de api hem bepaalt (`metBegripStand`), vastgezet op het antwoord.
  const { stand } = metBegripStand({ ...rest, accorderen: p });
  return { ...rest, iri: `urn:wa:begrip:${b.id}`, werkgebied_id: "wg1", kader_iri: "urn:wa:kader:wg1", koppelingen,
    accorderen: p, aandachtspunten: b.status === "geaccordeerd" ? [] : p.redenen, stand };
};
const primair = () => Object.fromEntries([...begrippen.values()].flatMap((b) =>
  b.koppelingen.filter((k) => k.rol === "duiding").map((k) => [k.element_id, { begrip_id: b.id, naam: b.inhoud.naam }])));
function alPrimair(bid, eids, rol) {
  if (rol !== "duiding") return null;
  const p = primair();
  const eid = eids.find((e) => p[e] && p[e].begrip_id !== bid);
  return eid ? { fout: "al_primair", element_id: eid, begrip_id: p[eid].begrip_id, begrip_naam: p[eid].naam,
    melding: `Dit element duidt al het begrip "${p[eid].naam}" aan. Koppel het hier als definitie of context, of wijzig het daar.` } : null;
}
function muteer(route, b, verwacht, actie, detail, doe) {
  if (verwacht !== b.revisie) return route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict", revisie: b.revisie } } });
  const fout = doe();
  if (fout) return route.fulfill({ status: fout.status, json: { detail: fout.detail } });
  b.revisie += 1;
  if (actie !== "begrip-geaccordeerd" && b.status === "geaccordeerd") b.status = "concept";
  b.revisies.unshift({ revisie: b.revisie, actie, detail, actor: "browser-test" });
  return route.fulfill({ json: uit(b) });
}

// Trage antwoorden, om te zien dat het kader in één keer verschijnt: ms per route.
const traag = { herbeoordelingen: 0, laatste: 0 };
const herbeoordeling = {
  werkgebied_id: "wg1", generiek: [], volledig: true, open_punten: [],
  begrippen: [{ begrip_id: "b1", naam: "Belastingschuldige", status: "concept", revisie: 1, koppelingen: [],
    relaties: [{ relatie_id: "r1", type: "verwant", ander: { begrip_id: "b2", naam: "Ontvanger" }, reden: "Veranderd." }] }],
};
const bulkOp = [];
let geenBegripE10 = true;
function dekking() {
  const p = primair();
  const el = (element_id, tekst, klasse, extra = {}) => ({ element_id, tekst, klasse, rol: "analyseren", stand: "te_verwerken",
    begrippen: [], buiten_behandeling: null, nieuw_sinds_run: false, ...extra });
  const lijst = [
    ...Object.entries(elementen).map(([id, e]) => el(id, e.tekst, "Rechtssubject", p[id]
      ? { stand: "gekoppeld", begrippen: [{ begrip_id: p[id].begrip_id, naam: p[id].naam, rol: "duiding" }] } : {})),
    el("e9", "zes weken", "Tijdsaanduiding", { kan_waarde: true }),
    // Een markering die nog niemand akkoord bevond, staat niet bij de termen (#2330, `beoordeeld` van de api).
    el("e11", "het aanslagbiljet", "Rechtsobject", { beoordeeld: false }),
    el("e10", "binnen", "Tijdsaanduiding", geenBegripE10
      ? { stand: "buiten_behandeling", buiten_behandeling: { reden: "Alleen een voorzetsel.", door: "browser-test", op: nu } } : {}),
  ];
  const totalen = { te_verwerken: 0, voorstel: 0, gekoppeld: 0, bij_drager: 0, buiten_behandeling: 0 };
  for (const e of lijst) totalen[e.stand]++;
  return { werkgebied_id: "wg1", totaal: lijst.length, nieuw_sinds_run: 0, laatste_run: null, volledig: true,
    geland: totalen.gekoppeld + totalen.buiten_behandeling, begrippen: { totaal: begrippen.size, af: 0 }, totalen, elementen: lijst };
}
await page.route("**/api/**", async (route) => {
  const req = route.request(), url = new URL(req.url()), p = url.pathname, m = req.method();
  if (p.startsWith("/api/auth/")) return route.continue();
  const body = m === "GET" || m === "DELETE" ? null : req.postDataJSON();
  if (p.startsWith("/api/werkgebieden")) requests.push({ p, m, body });
  // Het overzicht, waar de test via de sidebar even heen gaat: of de lijst laadt vóór de stap terug, hangt van de
  // router af (Next 16.5 laadt hem wel).
  if (p === "/api/werkgebieden" && m === "GET") return route.fulfill({ json: { werkgebieden: [wg] } });
  if (p === "/api/werkgebieden/wg1") return route.fulfill({ json: wg });
  if (p === "/api/werkgebieden/wg1/elementen") return route.fulfill({ json: inventaris() });
  if (p === "/api/werkgebieden/wg1/audit") return route.fulfill({ json: { audit: [] } });
  if (p === "/api/werkgebieden/wg1/begrippen" && m === "GET")
    return route.fulfill({ json: { kader_iri: "urn:wa:kader:wg1", primair: primair(),
      begrippen: [...begrippen.values()].map((b) => { const { koppelingen, ...r } = uit(b);
        return { ...r, aantal_koppelingen: koppelingen.length, element_ids: koppelingen.map((k) => k.element_id) }; }) } });
  if (p === "/api/werkgebieden/wg1/begrippen" && m === "POST") {
    const fout = alPrimair(null, body.element_ids ?? [], body.rol ?? "duiding");
    if (fout) return route.fulfill({ status: 409, json: { detail: fout } });
    return route.fulfill({ status: 201, json: uit(begrippen.get(maak(body.inhoud.naam, body.element_ids, body.rol))) });
  }
  if (p === "/api/werkgebieden/wg1/begrippen/export") {
    const rijen = [...begrippen.values()].flatMap((b) => b.koppelingen.map((k) => [b.inhoud.naam, b.status, k.bewijs.tekst, k.bewijs.vindplaats].join(",")));
    return route.fulfill({ status: 200, headers: { "Content-Type": "text/csv", "Content-Disposition": 'attachment; filename="begrippen.csv"' },
      body: ["begrip,status,passage,vindplaats", ...rijen].join("\n") });
  }
  const pm = p.match(/^\/api\/werkgebieden\/wg1\/begrippen\/(b\d+)(?:\/(\w+))?(?:\/(k\d+|beoordelen))?$/);
  if (pm) {
    const b = begrippen.get(pm[1]), deel = pm[2], kid = pm[3];
    if (!deel && m === "GET") return route.fulfill({ json: uit(b) });
    if (!deel && m === "PATCH") {
      if (conflictBijOpslaan) {         // iemand anders slaat net eerder op
        conflictBijOpslaan = false;
        b.revisie += 1;
        b.inhoud = { ...b.inhoud, context: "Van een ander" };
      }
      return muteer(route, b, body.verwachte_revisie, "begrip-gewijzigd", { velden: ["definitie"] }, () => {
        // Zoals de api (spoor I1): de herkomst rekent de server; een eigen of gewijzigde tekst is geformuleerd.
        const def = (body.inhoud.definitie ?? "").trim();
        const herkomst = !def ? null : def === b.inhoud.definitie.trim() && b.inhoud.definitie_herkomst ? b.inhoud.definitie_herkomst : "geformuleerd";
        b.inhoud = { ...LEEG, ...body.inhoud, definitie_herkomst: herkomst };
      });
    }
    if (deel === "revisies") return route.fulfill({ json: { revisies: b.revisies.map((r) => ({ ...r, status: b.status, inhoud: b.inhoud, tijdstip: nu })) } });
    if (kid === "beoordelen")
      return muteer(route, b, body.verwachte_revisie, "koppeling-gewijzigd", { beoordeling: body.beoordeling, koppelingen: body.koppeling_ids }, () => {
        bulkOp.push(body.koppeling_ids.length);
        for (const k of b.koppelingen) if (body.koppeling_ids.includes(k.id)) Object.assign(k, { beoordeling: body.beoordeling, beoordeeld_door: "browser-test" });
      });
    if (deel === "koppelingen" && !kid)
      return muteer(route, b, body.verwachte_revisie, "begrip-gekoppeld", { element_ids: body.element_ids }, () => {
        const fout = alPrimair(b.id, body.element_ids, body.rol);
        if (fout) return { status: 409, detail: fout };
        body.element_ids.forEach((e) => b.koppelingen.push(koppeling(b.id, e, body.rol)));
      });
    if (deel === "koppelingen" && m === "PATCH")
      return muteer(route, b, body.verwachte_revisie, "koppeling-gewijzigd", { beoordeling: body.beoordeling }, () => {
        const k = b.koppelingen.find((x) => x.id === kid);
        if (body.beoordeling) Object.assign(k, { beoordeling: body.beoordeling, beoordeeld_door: "browser-test" });
        if (body.rol) k.rol = body.rol;
      });
    if (deel === "accorderen")
      return muteer(route, b, body.verwachte_revisie, "begrip-geaccordeerd", { reden: body.reden }, () => {
        const pt = poort(b);
        if (!pt.mag) return { status: 409, detail: { fout: "poort", redenen: pt.redenen, melding: "Nog niet te accorderen." } };
        Object.assign(b, { status: "geaccordeerd", geaccordeerd_door: "browser-test", geaccordeerd_op: nu, geaccordeerd_revisie: b.revisie + 1 });
      });
  }
  // De strook "Voorstellen van Lex" staat op dezelfde tab; hier zonder voorstellen.
  if (p === "/api/werkgebieden/wg1/groepen") return route.fulfill({ json: { run: null, groepen: [], passages: {} } });
  if (p === "/api/werkgebieden/wg1/begrippen-runs/laatste") {
    if (traag.laatste) await new Promise((r) => setTimeout(r, traag.laatste));
    return route.fulfill({ json: { run: null } });
  }
  if (p === "/api/werkgebieden/wg1/herbeoordelingen" && traag.herbeoordelingen) {
    await new Promise((r) => setTimeout(r, traag.herbeoordelingen));
    return route.fulfill({ json: herbeoordeling }).catch(() => {});
  }
  // Nog zonder begrip (plan begrippen-uit-markeringen, S2; annotaties-en-begrippen-scheiden A4): de dekking volgt de
  // begrippen. e1–e3 zijn drie termen tot ze samen één begrip worden, e4 duidt Ontvanger aan, e9 is een duur die nergens
  // landt, en e10 kreeg bewust geen begrip tot je hem terughaalt.
  if (p === "/api/werkgebieden/wg1/dekking/buiten-behandeling/e10" && m === "DELETE") {
    geenBegripE10 = false;
    return route.fulfill({ json: { element_id: "e10" } });
  }
  if (p === "/api/werkgebieden/wg1/dekking") return route.fulfill({ json: dekking() });
  if (p === "/api/gesprekken") return route.fulfill({ json: [] });
  if (p.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
  return onbekend(route, { stil: [...SCHIL, ...NIET_NAGEBOOTST], leeg: { detail: "Niet in deze test." }, stilStatus: 404 });
});

const foto = (naam) => process.env.SCREENSHOT_DIR
  ? page.screenshot({ path: `${process.env.SCREENSHOT_DIR}/${naam}.png`, fullPage: true }) : null;
const zie = (tekst) => page.getByText(tekst, { exact: false }).first().waitFor();
const kaart = () => page.locator("[data-begrip-paneel]");
try {
  // 1. Uit Nog zonder begrip (A4), op de tab Markeringen: drie termen uit twee regelingen één begrip. Wat geen
  // begrip kreeg, haal je terug.
  await page.goto(`${base}/werkgebieden/wg1/artefacten/begrippen?deel=markeringen`);
  const nogZonder = page.locator("[data-nog-zonder-begrip]");
  for (const t of ["belastingschuldige", "degene die de belasting verschuldigd is", "belastingplichtige"])
    await nogZonder.getByRole("checkbox", { name: `Kies de term “${t}” voor één begrip` }).check();
  const samen = nogZonder.locator("[data-samen-een-begrip]");
  assert.equal(await nogZonder.getByText("het aanslagbiljet").count(), 0);
  await samen.getByText("3 termen gekozen, 3 markeringen.").waitFor();
  await samen.getByRole("button", { name: "Eén begrip maken" }).click();
  await samen.getByRole("textbox", { name: "Naam van het begrip" }).fill("Belastingschuldige");
  await samen.getByRole("button", { name: "Begrip maken" }).click();
  const gemaakt = requests.findLast((r) => r.p === "/api/werkgebieden/wg1/begrippen" && r.m === "POST");
  assert.deepEqual([...gemaakt.body.element_ids].sort(), ["e1", "e2", "e3"]);
  assert.equal(gemaakt.body.rol, "duiding");
  // Het nieuwe begrip opent meteen (vraag gebruiker 17 dec 2026); terug op de tab staat de term er niet meer bij.
  await page.waitForURL(/\/werkgebieden\/wg1\/begrippen\/b\d+$/);
  await page.locator("[data-begrip-pagina]").waitFor();
  await page.goto(`${base}/werkgebieden/wg1/artefacten/begrippen?deel=markeringen`);
  await nogZonder.locator("[data-term-rij]").first().waitFor();
  assert.equal(await nogZonder.locator("[data-term-rij='sokkel:belastingschuldige']").count(), 0);
  // Geen begrip: een open blok met de reden, en Terughalen zet de markering weer bij de termen.
  await nogZonder.getByText("Geen begrip: Alleen een voorzetsel.").waitFor();
  await nogZonder.getByRole("button", { name: "Haal “binnen” terug in behandeling" }).click();
  await nogZonder.locator("[data-term-rij='variabelen:binnen']").waitFor();
  assert.equal(await nogZonder.locator("[data-geen-begrip]").count(), 0);
  // Spoor N: het begrip heeft een eigen pagina; in het kader is het een kaartje (16 dec 2026), op de tab Begrippen.
  await page.locator("[data-tab=lijst]").click();
  await page.locator("[data-begrip-kaart]").filter({ hasText: "Belastingschuldige" }).getByRole("link").first().click();
  await page.waitForURL(/\/werkgebieden\/wg1\/begrippen\/b\d+$/);
  await page.locator("[data-begrip-pagina]").waitFor();
  // De knop staat er zodra het begrip geladen is; eerst wachten, dan tellen.
  const bespreek = page.locator("[data-paginakop]").getByRole("link", { name: /^Bespreek .* met Lex$/ });
  await bespreek.first().waitFor();
  assert.equal(await bespreek.count(), 1);
  const passages = page.getByRole("list", { name: "Passages van dit begrip" }).getByRole("listitem");
  await page.getByRole("heading", { name: "Passages 3" }).waitFor();
  assert.equal(await passages.count(), 3);
  // Passages toevoegen gaat op de pagina Markeringen, met dit begrip als doel (vraag gebruiker 17 dec 2026): dezelfde termen
  // per blok; *Alle markeringen* toont ook wat al een ander begrip aanduidt, en zegt dat erbij.
  await page.getByRole("link", { name: "Passages toevoegen" }).click();
  await page.waitForURL(/deel=markeringen&voor=b\d+/);
  const toevoegen = page.locator("[data-passages-toevoegen]");
  await toevoegen.getByRole("button", { name: "Alle markeringen" }).click();
  await toevoegen.getByRole("checkbox", { name: "Kies de term “ontvanger”" }).waitFor();
  await toevoegen.getByText("duidt al “Ontvanger” aan", { exact: false }).waitFor();
  assert.equal(await toevoegen.getByRole("button", { name: /toevoegen$/i }).isDisabled(), true, "zonder keuze niets toe te voegen");
  await toevoegen.getByRole("link", { name: "Annuleren" }).click();
  await page.waitForURL(/\/werkgebieden\/wg1\/begrippen\/b\d+$/);
  await page.getByRole("heading", { name: "Passages 3" }).waitFor();

  // 2. De poort zegt wat er nog nodig is; accorderen kan nog niet.
  const nodig = page.getByRole("list", { name: "Nog nodig om te accorderen" });
  for (const r of ["Er is nog geen definitie.", "De toelichting ontbreekt.", "3 dragende koppelingen zijn nog niet beoordeeld.",
    "1 dragende annotatie is nog niet door een jurist beoordeeld."]) await nodig.getByText(r).waitFor();
  assert.equal(await page.getByRole("button", { name: "Accorderen" }).isDisabled(), true);
  await foto("begrip-nieuw");

  // Spoor N: in rust staat alles te lezen; *Bewerken* maakt van het blok ter plekke een formulier. De NL-SBB-eigenschappen
  // staan alleen in de bewerkstand, en niemand kiest de herkomst.
  const betekenis = () => kaart().locator("[data-blok=betekenis]");
  assert.equal(await betekenis().getByRole("textbox").count(), 0, "in rust staat er geen invoerveld");
  assert.equal(await kaart().locator("[data-kaart-groep]").count(), 0);
  await betekenis().getByRole("button", { name: "Betekenis bewerken" }).click();
  await kaart().getByLabel(/^Definitie/).fill("Degene die de belasting verschuldigd is.");
  assert.deepEqual(await kaart().locator("[data-kaart-groep]").evaluateAll((g) => g.map((x) => x.dataset.kaartGroep)),
    ["Term", "Definitie, uitleg en toelichting"]);
  assert.equal(await betekenis().getByRole("radio").count(), 0);
  for (const weg of ["JAS-duiding", "Begripstype", "Onderbouwing", "Open vragen", "Eigenschappen"])
    assert.equal(await kaart().getByText(weg, { exact: true }).count(), 0, weg);
  await betekenis().locator("[data-definitie-aard=analysebegrip]").getByText("geen wettelijke definitie", { exact: false }).waitFor();
  await betekenis().getByLabel(/^Toelichting/).fill("Invordering van rijksbelastingen.");
  await zie("Sla eerst je wijzigingen op");
  await betekenis().getByRole("button", { name: "Opslaan" }).click();
  await zie("Opgeslagen.");
  const laatstePatch = () => requests.filter((r) => r.m === "PATCH" && /begrippen\/b\d+$/.test(r.p)).at(-1);
  assert.equal(laatstePatch().body.verwachte_revisie, 1);
  assert.equal(laatstePatch().body.inhoud.jas_klasse, undefined);
  await kaart().locator("[data-begrip-lees]").getByText("Degene die de belasting verschuldigd is.").waitFor();

  // Spoor I3: een voorbeeld met het oordeel als gekleurde keuzepil, in een tekstvak dat alles toont; een eigen blok.
  await kaart().getByRole("button", { name: "Voorbeelden bewerken" }).click();
  await kaart().getByRole("button", { name: "Voorbeeld toevoegen" }).click();
  const vb = kaart().getByLabel("Voorbeeld 1", { exact: true });
  await vb.fill("Iemand die een aanslag inkomstenbelasting krijgt maar in het buitenland woont en daar ook zijn "
    + "inkomen verdient, met een lange zin die over meerdere regels loopt zodat het vak moet meegroeien.");
  assert.equal(await vb.evaluate((el) => getComputedStyle(el).resize), "none");
  assert.ok(await vb.evaluate((el) => el.scrollHeight <= el.clientHeight + 1), "het tekstvak toont alle tekst");
  const oordeel = kaart().getByRole("radiogroup", { name: "Oordeel bij voorbeeld 1" });
  assert.equal(await oordeel.getByRole("radio").count(), 3);
  await oordeel.getByText("valt er niet onder").click();
  assert.equal(await oordeel.getByRole("radio", { name: "valt er niet onder" }).isChecked(), true);
  await foto("begrip-voorbeelden");
  await kaart().locator("[data-blok=voorbeelden]").getByRole("button", { name: "Opslaan" }).click();
  await kaart().getByRole("list", { name: "Voorbeelden" }).waitFor();
  assert.equal(laatstePatch().body.verwachte_revisie, 2);
  assert.deepEqual(laatstePatch().body.inhoud.voorbeelden.map((v) => v.oordeel), ["niet"]);
  assert.equal(laatstePatch().body.inhoud.context, "Invordering van rijksbelastingen.", "een blok laat de andere velden staan");

  // Spoor M: rust de bewaarde definitie op fragmenten (een overgenomen voorstel van Lex), dan staan die eronder – bij
  // het bewerken alleen zolang de tekst de bewaarde is.
  const bid = laatstePatch().p.split("/").at(-1);
  begrippen.get(bid).definitie_onderbouwing = { voorstel_id: "v1", actie: "scherper", herkomst: "geformuleerd",
    definitie_bron_iri: "", definitie_vindplaats: "", duiding: null, onderzoek_id: "O1",
    fragmenten: [{ bron_iri: "urn:bwb:BWBR0004770:artikel:9:lid:1", start: 0, eind: 18, tekst: "de belastingschuldige", rol: "ondersteunend" }] };
  await page.reload();
  const blok = kaart().locator("[data-definitie-onderbouwing]");
  await blok.waitFor();
  assert.match(await blok.locator("summary").innerText(), /Rust op 1 fragment uit de bron – via een voorstel van Lex/);
  await kaart().getByRole("button", { name: "Betekenis bewerken" }).click();
  const definitie = kaart().getByLabel(/^Definitie/);
  await definitie.fill("Een andere tekst.");
  assert.equal(await blok.count(), 0, "een andere definitie rust niet op deze fragmenten");
  await definitie.fill("Degene die de belasting verschuldigd is.");
  await blok.waitFor();
  await kaart().locator("[data-bewerk-voet]").getByRole("button", { name: "Annuleren" }).click();
  delete begrippen.get(bid).definitie_onderbouwing;

  // Een tweede wijziging terwijl iemand anders net opsloeg: 412, de nieuwe stand erachter, jouw tekst blijft staan.
  await kaart().getByRole("button", { name: "Betekenis bewerken" }).click();
  await kaart().getByLabel(/^Uitleg/).fill("Mijn uitleg");
  conflictBijOpslaan = true;
  await kaart().locator("[data-bewerk-voet]").getByRole("button", { name: "Opslaan" }).click();
  await zie("Iemand anders wijzigde dit begrip net.");
  assert.equal(await kaart().getByLabel(/^Uitleg/).inputValue(), "Mijn uitleg");
  await kaart().locator("[data-bewerk-voet]").getByRole("button", { name: "Annuleren" }).click();
  await kaart().locator("[data-begrip-lees]").getByText("Van een ander").waitFor();
  await kaart().getByText("Nog geen uitleg.").waitFor();

  // Terug naar het begrippenkader met onbewaarde wijzigingen vraagt eerst bevestiging (het is een link).
  await kaart().getByRole("button", { name: "Betekenis bewerken" }).click();
  await kaart().getByLabel(/^Uitleg/).fill("Nog niet bewaard");
  const kaartUrl = page.url();
  await page.getByRole("navigation", { name: "Kruimelpad" }).getByRole("link").nth(1).click();
  await zie("Niet-bewaarde wijzigingen");
  await page.getByRole("button", { name: "Blijf hier" }).click();
  await page.locator("[data-begrip-pagina]").waitFor();
  assert.equal(page.url(), kaartUrl);
  assert.equal(await kaart().getByLabel(/^Uitleg/).inputValue(), "Nog niet bewaard");
  // Ook een link in de sidebar (client-side navigatie) wacht op die vraag.
  const voor = page.url();
  await page.locator("aside").getByRole("link", { name: /^Werkgebieden/ }).click();
  await page.getByRole("button", { name: "Toch verlaten" }).waitFor();
  await page.getByRole("button", { name: "Blijf hier" }).click();
  assert.equal(page.url(), voor);
  assert.equal(await kaart().getByLabel(/^Uitleg/).inputValue(), "Nog niet bewaard");
  await page.locator("[data-bewerk-voet]").getByRole("button", { name: "Annuleren" }).click();
  // Zonder wijzigingen gaat dezelfde link gewoon.
  await page.locator("aside").getByRole("link", { name: /^Werkgebieden/ }).click();
  await page.waitForURL(/\/werkgebieden$/);
  await page.goBack();
  await kaart().waitFor();

  // 3. De passages beoordelen; de jurist keurt intussen de laatste annotatie goed.
  const openPassages = (n) => page.waitForFunction((n) => [...document.querySelectorAll("button")]
    .filter((b) => b.getAttribute("aria-label")?.startsWith("Akkoord met ")).length === n, n);
  await page.getByRole("button", { name: /^Akkoord met “/ }).first().click();
  await page.getByRole("button", { name: "Akkoord?" }).click();
  await openPassages(2);
  // De rest in één handeling: één verzoek, één revisie.
  elementen.e2.lifecycle = "human_approved";
  await page.getByRole("button", { name: "Alle open akkoord (2)" }).click();
  await page.getByRole("button", { name: "2 akkoord?" }).click();
  await openPassages(0);
  assert.deepEqual(bulkOp, [2]);
  await zie("Alles is er");
  // De reden is optioneel: de knop staat aan, en een reden gaat mee.
  assert.equal(await page.getByRole("button", { name: "Accorderen" }).isDisabled(), false);
  await page.getByLabel("Reden van accorderen").fill("Getoetst aan de bron.");
  await page.getByRole("button", { name: "Accorderen" }).click();
  await zie("Geaccordeerd door browser-test");
  await foto("begrip-geaccordeerd");

  // 4. Elke passage terugvinden: de link naar de annotatie wijst het element aan.
  await passages.first().getByRole("button", { name: /^Acties: / }).click();
  const href = await page.getByRole("menuitem", { name: /^Bekijk “.*” in de annotatie$/ }).getAttribute("href");
  await page.keyboard.press("Escape");
  assert.match(href, /^\/annotaties\/node\?bron_iri=.+&element=e\d$/);
  await page.goto(`${base}/werkgebieden/wg1/artefacten/begrippen`);
  assert.equal(await page.locator("[data-begrip-kaart] [data-vraag-lex]").count(), 0);
  await page.locator("[data-begrip-kaart]").first().waitFor();
  await foto("begrippenkader");
  assert.equal(await page.locator("[data-paginakop]").getByRole("link", { name: /^Bespreek .* met Lex$/ }).count(), 1);
  // Zoeken en de status werken op de kaartjes.
  await page.getByRole("searchbox", { name: "Begrippen doorzoeken" }).fill("ontvanger");
  await page.waitForFunction(() => document.querySelectorAll("[data-begrip-kaart]").length === 1);
  await page.getByRole("searchbox", { name: "Begrippen doorzoeken" }).fill("");
  await page.getByRole("group", { name: "Status" }).getByRole("button", { name: /^Geaccordeerd/ }).click();
  await page.waitForFunction(() => document.querySelectorAll("[data-begrip-kaart]").length === 1);
  await page.getByRole("group", { name: "Status" }).getByRole("button", { name: /^Alle/ }).click();
  // Nog zonder begrip: op de tab Markeringen, één term per rij, één handeling tegelijk.
  await page.locator("[data-tab=markeringen]").click();
  await page.waitForURL(/deel=markeringen/);
  await page.locator("[data-nog-zonder-begrip] [data-term-rij]").first().waitFor();
  await foto("markeringen");
  const zonder = page.locator("[data-nog-zonder-begrip]");
  // Geen kop met tellingen boven de termen (vraag gebruiker 17 dec 2026): de blokken zeggen het zelf.
  assert.equal(await zonder.locator("[data-landing]").count(), 0);
  await zonder.locator("[data-term-rij='variabelen:zes weken'] button[aria-expanded]").click();
  await zonder.getByRole("button", { name: "Koppelen aan begrip" }).click();
  assert.ok(await zonder.getByRole("checkbox", { name: "Als waarde van dit begrip" }).isChecked(), "een duur koppel je als waarde");
  await foto("nog-zonder-begrip");
  await zonder.getByRole("button", { name: "Annuleren" }).click();
  // Geen begrip zonder annotatie (19 nov 2026): het kader heeft geen *Nieuw begrip* met alleen een naam; een begrip
  // ontstaat onder Nog zonder begrip (A4), niet bij de JAS-annotaties.
  assert.equal(await page.getByRole("button", { name: "Nieuw begrip", exact: true }).count(), 0);
  await page.locator("[data-nieuw-begrip-uitleg]").getByText("maak er één begrip van", { exact: false }).waitFor();
  // Geen export bij de begrippen (9 dec 2026): de enige export is de PDF van het werkgebied.
  assert.equal(await page.getByRole("button", { name: "Exporteren" }).count(), 0);

  // Een oude link naar een begrip gaat door naar zijn plek in het werkgebied.
  await page.goto(kaartUrl.replace("/werkgebieden/wg1/begrippen/", "/begrippen/wg1/"));
  await page.waitForURL(kaartUrl);
  // Herladen houdt de pagina en het begrip; de historie leest als zinnen.
  await page.goto(kaartUrl);
  await page.reload();
  await page.locator("[data-begrip-pagina]").waitFor();
  await kaart().waitFor();
  await kaart().getByText("Historie").click();
  await page.getByRole("list", { name: "Historie van het begrip" }).getByText("Geaccordeerd").waitFor();

  // Het kader verschijnt in één keer: de kaartjes wachten op wat te doen is (herbeoordelen), niet op de trage laatste ronde.
  Object.assign(traag, { herbeoordelingen: 800, laatste: 4000 });
  await page.goto(`${base}/werkgebieden/wg1/artefacten/begrippen`);
  await page.locator("[data-overzicht-skelet]").waitFor();
  assert.equal(await page.locator("[data-begrip-kaart]").first().isVisible(), false, "de lijst wacht op Te doen");
  await page.locator("[data-te-doen]").first().waitFor();
  assert.ok(await page.locator("[data-begrip-kaart]").first().isVisible(), "Te doen en de lijst komen tegelijk");
  const lijstY = () => page.locator("[data-begrip-kaart]").first().evaluate((el) => el.getBoundingClientRect().top);
  const lijstBegin = await lijstY();
  await page.waitForTimeout(300);
  assert.equal(await lijstY(), lijstBegin, "er komt niets meer boven de lijst bij");

  // Hapert de bron, dan staat de lijst er na de geduldsgrens toch.
  Object.assign(traag, { herbeoordelingen: 6000, laatste: 0 });
  await page.goto(`${base}/werkgebieden/wg1/artefacten/begrippen`);
  await page.locator("[data-overzicht-skelet]").waitFor();
  await page.locator("[data-begrip-kaart]").first().waitFor({ timeout: 4000 });
  assert.equal(await page.locator("[data-overzicht-skelet]").count(), 0);
  Object.assign(traag, { herbeoordelingen: 0 });
  await page.goto(kaartUrl);

  // Smal scherm: alles onder elkaar, zonder horizontale scroll.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("heading", { name: "Passages 3" }).waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
  // Het kruimelpad blijft bereikbaar.
  assert.ok(await page.getByRole("navigation", { name: "Kruimelpad" }).isVisible());
  // Beoordeling en menu van een passage staan ook op een telefoon rechts naast het citaat, rechts uitgelijnd
  // (onder het citaat lijnden ze links uit en bleef rechts een lege strook).
  const rij = await page.locator("li[data-passage]").first().evaluate((li) => {
    const r = li.getBoundingClientRect();
    const citaat = li.querySelector("blockquote").getBoundingClientRect();
    const menu = li.querySelector("button[aria-label^='Acties']").getBoundingClientRect();
    return { rechts: r.right - menu.right, naast: menu.left >= citaat.right, boven: Math.abs(menu.top - citaat.top) };
  });
  assert.ok(rij.naast && rij.rechts < 2 && rij.boven < 24, `menu rechts naast het citaat: ${JSON.stringify(rij)}`);
  await page.waitForTimeout(300);
  await foto("begrip-mobiel");
  assert.deepEqual(errors, []);
  controleerOnbekend();
  console.log("Browser OK: één begrip uit drie termen in twee regelingen dat meteen opent, Geen begrip terughalen, poort met redenen, opslaan met revisie, 412 met behoud van invoer, tabwissel bewaakt, beoordelen, accorderen, link naar het element, geen export, herladen, historie, het kader verschijnt in één keer, smal scherm.");
} catch (e) {
  await foto("begrippen-fout");
  throw e;
} finally { await browser.close(); }
