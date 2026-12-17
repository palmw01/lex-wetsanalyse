/** Browserregressie op echte Next-UI met gemockte BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * npm run test:browser (na npx playwright install chromium)
 * Gebruik `localhost`, niet `127.0.0.1`: Next 16 weigert dev-assets aan een andere origin dan de
 * server kent, en dan hydrateert de pagina niet – elke stap time-out dan zonder duidelijke fout.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { toetsToegankelijkheid } from "./axe.mjs";
const base = process.env.TEST_URL || "http://localhost:3109";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
// Een eigen context: axe opent voor zijn eindberekening een tweede pagina, en dat mag niet in die van `browser.newPage()`.
const page = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
const errors = [], requests = [];
page.on("pageerror", (e) => errors.push(e.message));
await page.context().addCookies(await sessieCookies(base));
await page.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));
const doel = (lid) => ({ bron_iri: `urn:lid${lid}`, label: `Invorderingswet – artikel 9 lid ${lid}`, snapshot_id: "snapshot",
  type: "Lid", bwb_id: "BWBR0004770", artikel: "9", lid: String(lid), citeertitel: "Invorderingswet 1990" });
const segment = (lid) => ({ bron_iri: `urn:lid${lid}`, parent_iri: "urn:artikel9", type: "Lid", nummer: String(lid), label: `Lid ${lid}`,
  tekst: lid === 1 ? "A😀 ontvanger" : "UITSLUITEND TWEE", bron_hash: `hash${lid}`, volgorde: lid });
// Bepalingen waarvan de annotatie in deze run is verwijderd (POST weergave/verwijder).
const verwijderd = new Set();
const WG = { id: "wg-1", naam: "Invordering", status: "concept", revisie: 1 };
// Een verwijderde annotatie ligt in de prullenbak en is terug te zetten (`prullenbak/<id>/terugzetten`).
const prullenbak = (iri) => ({ id: `p-${iri}`, weergave_iri: iri, bron_iris: [iri], door: "jurist-b", op: "2026-09-25T10:00:00+00:00",
  bewaard_tot: "2026-10-25T10:00:00+00:00", markeringen: 9, beoordeeld: 7, lagen: 2, terugzetbaar: true, bezet: [] });
const view = (iri) => verwijderd.has(iri)
  ? { ...volledigeView(iri), lagen: [], elementen: [], verwijderd: { op: "2026-09-25T10:00:00+00:00", door: "jurist-b" },
      prullenbak: prullenbak(iri) }
  : volledigeView(iri);
// Wat verwijderen kost: de bevestiging noemt het.
const IMPACT = { lagen: 2, markeringen: 9, beoordeeld: 7, historie: 0, relaties: 0, bewaartermijn_dagen: 30,
  begrippen: [{ id: "b1", naam: "belastingschuldige", werkgebied_id: "w" }, { id: "b2", naam: "aanslag", werkgebied_id: "w" }],
  regels: [{ id: "r1", naam: "verschuldigde belasting", werkgebied_id: "w" }] };
function volledigeView(iri) {
  const ids = iri === "urn:artikel9" ? [1, 2] : [iri === "urn:lid2" ? 2 : 1];
  return { schema_versie: 2, doel: iri === "urn:artikel9"
      ? { bron_iri: iri, label: "Artikel 9", type: "Artikel", bwb_id: "BWBR0004770", artikel: "9", citeertitel: "Invorderingswet 1990" }
      : doel(ids[0]),
    snapshot_id: "snapshot", segmenten: ids.map(segment),
    lagen: ids.map((id) => ({ id: `laag${id}`, bron_iri: `urn:lid${id}`, status: "in_review", revisie: 1 })),
    stand: { status: "te_doen", reden: "Beoordelen: 1 markering staat nog open." },
    elementen: ids.includes(1) ? [{ id: "e1", eigenaar_iri: "urn:lid1", laag_id: "laag1", klasse: "Rechtssubject", tekst: "ontvanger", toelichting: "Voert de handeling uit", lifecycle: "voorgesteld", herkomst: "agent",
      ankers: [{ bron_iri: "urn:lid1", start: 3, eind: 12, tekst: "ontvanger", bron_hash: "hash1" }],
      review_uitleg: "Handelende instantie geverifieerd", aandacht: "groen",
      alternatieven: [{ klasse: "Rechtsobject", motivatie: "De ontvanger is hier handelend" }],
      beslissingen: [{ type: "comment", actor: "Reviewer", comment: "Bron nagekeken", wijziging: {} }],
      trace: { kandidaat: { gedegradeerd: true, mogelijke_klassen: ["Rechtssubject", "Rechtsobject"],
        span: { bron_iri: "urn:lid1", start: 3, eind: 12 }, spanopties: [{ soort: "zin", start: 0, eind: 12 }],
        bewijs: [{ detector: "rol", code: "ROL_ACTOR", regel: "jas.subject.actor", detail: "ontvanger" }] },
        beslissing: { door: "model", klasse: "Rechtssubject" }, vraag: "k1 | ontvanger | Rechtssubject, Rechtsobject",
        twijfel: [{ reden: "DETECTOR_CONFLICT", alternatieven: ["Rechtsobject"] }], resolutie: [{ regel: "R-CONFLICT-KEEP" }] },
    }] : iri === "urn:lid2" ? [{
      // Een terugval: geen klasse gekozen, de mogelijke klassen als keuze (alleen in de lid-2-weergave).
      id: "e2", eigenaar_iri: "urn:lid2", laag_id: "laag2", klasse: "", tekst: "UITSLUITEND",
      toelichting: "Nog geen klasse gekozen; mogelijk: Rechtsbetrekking, Rechtsfeit.", lifecycle: "voorgesteld",
      herkomst: "agent", aandacht: "geel", beslissingen: [],
      ankers: [{ bron_iri: "urn:lid2", start: 0, eind: 11, tekst: "UITSLUITEND", bron_hash: "hash2" }],
      alternatieven: [{ klasse: "Rechtsbetrekking", motivatie: "" }, { klasse: "Rechtsfeit", motivatie: "" }],
      trace: { beslissing: { door: "terugval", status: "HUMAN_REVIEW" } },
    }] : [], verwijzingen: [],
    // Dekkingsmeting: in lid 2 vond geen detector iets bij "TWEE" (codepoints 12–16), en de
    // tijdsdimensie draaide niet.
    dekking: ids.includes(2) ? { voltooid: true, structureel: { "urn:lid2": {
      dimensies: { actor: "uitgevoerd", tijd: "overgeslagen" }, ongedekt: [{ tekst: "TWEE", start: 12, eind: 16 }],
      aangetroffen: { actor: 1, tijd: 0 } } } } : {} };
}
const verklaringen = {
  besluit: { model: { naam: "model", uitleg: "Het model koos uit de klassen die het patroon toeliet." } },
  regels: { "jas.subject.actor": { naam: "Handelende partij", uitleg: "Wie de handeling verricht.", soort: "detector" } },
  twijfel: { DETECTOR_CONFLICT: { naam: "Detectoren spreken elkaar tegen", uitleg: "Twee klassen kwamen in aanmerking." } },
  resolutie: { "R-CONFLICT-KEEP": { naam: "Klasse behouden", uitleg: "De reviewer bevestigde de klasse." } },
};
// Het ruwe spoor blijft op het bericht (audit, eval), maar de werkplek toont het niet meer apart: wat de jurist
// moet weten, staat als regel in het denkproces (graph-qa `agent/spoorbronnen.py`).
const trace = [
  { run_id: "r1", call_id: "call1", tool: "search_annotaties", phase: "end", status: "ok", aantal: 2, has_more: true },
];
const SPOOR = "· Lex · zoekt in de annotaties\n· Annotaties · 2 gevonden, er is meer dan dit";
// De samenvatting zoals graph-qa hem bewaart: hoogstens vier zinnen, uit de data.
const SAMENVATTING = "Ik heb artikel 9 lid 1 van de Invorderingswet 1990 geanalyseerd en één JAS-element gevonden. "
  + "Geen voorstel vraagt om een keuze van jou. Alle voorstellen koos het model.";
const berichten = [1, 2].flatMap((lid) => [
  { rol: "user", tekst: `Annoteer artikel 9 lid ${lid}`, denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" },
  { rol: "assistant", tekst: lid === 1 ? SAMENVATTING : "", denk: SPOOR, bronnen: [], annotatie_slug: "zelfde-oude-laag", annotatie_titel: "Artikel 9", annotatie_doel: doel(lid),
    tool_executions: trace, run_id: `r${lid}` },
]);
// Relaties tussen markeringen (ADR-011): één bepaling met drie markeringen in één laag, twee relaties en later een
// impliciete partij. De eerste beslissing op een relatie krijgt een 412, zoals wanneer iemand intussen iets wijzigde.
const rel = { impliciet: [], relaties: [], eerste412: true };
const relEl = (id, klasse, tekst, start) => ({ id, eigenaar_iri: "urn:rel", laag_id: "lr", klasse, tekst, toelichting: "",
  lifecycle: "voorgesteld", herkomst: "agent", beslissingen: [], alternatieven: [],
  ankers: [{ bron_iri: "urn:rel", start, eind: start + tekst.length, tekst, bron_hash: "hrel" }] });
const relEp = (id, tekst, klasse, soort = "element") => ({ soort, id, bestaat: true, tekst, klasse, laag_id: "lr", actueel: true });
const relView = () => ({ schema_versie: 2, snapshot_id: "snapshot",
  doel: { bron_iri: "urn:rel", label: "Invorderingswet – artikel 3 lid 1", type: "Lid", bwb_id: "BWBR0004770", artikel: "3", lid: "1",
    citeertitel: "Invorderingswet 1990", snapshot_id: "snapshot" },
  segmenten: [{ bron_iri: "urn:rel", parent_iri: "urn:artikel3", type: "Lid", nummer: "1", label: "Lid 1",
    tekst: "De ontvanger is verplicht de belasting te innen.", bron_hash: "hrel", volgorde: 1 }],
  lagen: [{ id: "lr", bron_iri: "urn:rel", status: "in_review", revisie: 1 }],
  elementen: [relEl("es", "Rechtssubject", "ontvanger", 3), relEl("eb", "Rechtsbetrekking", "verplicht", 16),
    relEl("eo", "Rechtsobject", "belasting", 29)],
  verwijzingen: [], dekking: {}, impliciet: rel.impliciet,
  relaties: [
    { id: "R2", type: "voorwerp", leesvorm: "heeft als voorwerp", volgorde: null, lifecycle: "human_approved", herkomst: "mens",
      aangemaakt_door: "browser-test", laag_id: "lr", toelichting: "", beslissingen: [], veranderd: false,
      van: relEp("eb", "verplicht", "Rechtsbetrekking"), naar: relEp("eo", "belasting", "Rechtsobject") },
    { id: "R1", type: "plichthebbende", leesvorm: "is plichthebbende van", volgorde: null, lifecycle: "voorgesteld", herkomst: "agent",
      laag_id: "lr", toelichting: "", beslissingen: [], veranderd: true,
      van: relEp("es", "ontvanger", "Rechtssubject"), naar: relEp("eb", "verplicht", "Rechtsbetrekking") },
    ...rel.relaties] });
await page.route("**/api/**", async (route) => {
  const req = route.request(), url = new URL(req.url());
  if (url.pathname.startsWith("/api/auth/")) return route.continue();
  if (url.pathname.includes("/v2/") || (url.pathname === "/api/annotatie/run" && req.method() === "POST")) requests.push({ path: url.pathname, method: req.method(), body: req.postDataJSON(), query: url.search });
  if (url.pathname === "/api/annotatie/run") return route.fulfill({ json: req.method() === "POST" ? { run_id: "live", conversation_id: "g1", status: "loopt" } : null });
  if (url.pathname.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: [
    { type: "tool_execution", run_id: "live", call_id: "live-call", tool: "get_annotatie", phase: "start", status: "running" },
    { type: "tool_execution", run_id: "live", call_id: "live-call", tool: "get_annotatie", phase: "end", status: "ok", aantal: 1 },
    { type: "status", message: "Lex · leest een annotatie" },
    { type: "token", content: "Het element betreft de handelende instantie." },
    { type: "opgeslagen", run_id: "live", annotatie_slug: "" }, { type: "done" },
  ].map((event) => `data: ${JSON.stringify(event)}\n\n`).join("") });
  if (url.pathname.endsWith("/weergave") && url.searchParams.get("bron_iri") === "urn:rel") return route.fulfill({ json: relView() });
  if (/\/v2\/relaties\/[^/]+\/beslissing$/.test(url.pathname) && rel.eerste412) {
    rel.eerste412 = false;
    return route.fulfill({ status: 412, json: { detail: { fout: "revisie_conflict", bron_iri: "urn:rel", revisie: 2 } } });
  }
  if (url.pathname.endsWith("/v2/impliciet") && req.method() === "POST") {
    const b = req.postDataJSON();
    rel.impliciet.push({ id: "I9", klasse: "Rechtssubject", label: b.label, toelichting: b.toelichting, herkomst: "mens",
      aangemaakt_door: "browser-test", laag_id: "lr" });
    return route.fulfill({ status: 201, json: { impliciet: rel.impliciet.at(-1) } });
  }
  if (/\/v2\/(relaties|impliciet)(\/|$)/.test(url.pathname)) return route.fulfill({ json: {} });
  let body = [];
  // Het overzicht van een werkgebied (plan annotaties-en-begrippen-scheiden A1/A2): lid 2 met een laag, lid 4 nog niet
  // geannoteerd, lid 5 zonder markeringen.
  if (url.pathname === "/api/werkgebieden") return route.fulfill({ json: { werkgebieden: [WG] } });
  // De begripregel op de reviewkaart (A5): e1 duidt in het werkgebied het begrip Ontvanger aan.
  if (url.pathname === "/api/werkgebieden/wg-1/dekking") return route.fulfill({ json: { werkgebied_id: WG.id, totaal: 1,
    nieuw_sinds_run: 0, laatste_run: null, volledig: true, geland: 1,
    totalen: { te_verwerken: 0, voorstel: 0, gekoppeld: 1, bij_drager: 0, buiten_behandeling: 0 },
    elementen: [{ element_id: "e1", tekst: "ontvanger", klasse: "Rechtssubject", rol: "analyseren", stand: "gekoppeld",
      begrippen: [{ begrip_id: "b1", naam: "Ontvanger", rol: "duiding" }], buiten_behandeling: null, nieuw_sinds_run: false }] } });
  if (url.pathname.endsWith("/node-lagen") && url.searchParams.get("werkgebied_id")) return route.fulfill({ json: {
    werkgebied_id: WG.id, naam: WG.naam, volledig: true, open_punten: [],
    lagen: [{ bron_iri: "urn:lid2", label: "Artikel 9 · Lid 2", snapshot_id: "snapshot", slug: "lid2", bwbId: "BWBR0004770",
      artikel: "9", lid: "2", citeertitel: "Invorderingswet 1990", werkgebied: WG.naam, rol: "analyseren", status: "in_review",
      stand: { status: "te_doen", reden: "Beoordelen: 1 markering staat nog open." }, aantal_elementen: 1, te_beoordelen: 1, per_aandacht: { geel: 1 }, per_klasse: {}, laatste_model: "", updated: null }],
    eenheden: [
      { bron_iri: "urn:lid2", label: "Artikel 9, lid 2", regeling: "Invorderingswet 1990", bwb_id: "BWBR0004770", rol: "analyseren",
        stand: { status: "te_beoordelen" }, lagen: ["urn:lid2"] },
      { bron_iri: "urn:lid4", label: "Artikel 9, lid 4", regeling: "Invorderingswet 1990", bwb_id: "BWBR0004770", rol: "analyseren",
        stand: { status: "nieuw" }, lagen: [] },
      { bron_iri: "urn:lid5", label: "Artikel 9, lid 5", regeling: "Invorderingswet 1990", bwb_id: "BWBR0004770", rol: "analyseren",
        stand: { status: "zonder_markeringen" }, lagen: [] }] } });
  // Het overzicht /annotaties: één annotatie (lid 2), weg zodra ze verwijderd is.
  if (url.pathname.endsWith("/node-lagen")) return route.fulfill({ json: verwijderd.has("urn:lid2") ? [] : [{
    bron_iri: "urn:lid2", label: "Artikel 9 · Lid 2", snapshot_id: "snapshot", slug: "lid2", bwbId: "BWBR0004770", artikel: "9",
    lid: "2", citeertitel: "Invorderingswet 1990", werkgebied: "", status: "in_review", aantal_elementen: 1, te_beoordelen: 1,
    stand: { status: "te_doen", reden: "Beoordelen: 1 markering staat nog open." }, 
    per_aandacht: { geel: 1 }, per_klasse: {}, laatste_model: "", updated: null }, {
    bron_iri: "urn:lid3", label: "Artikel 9 · Lid 3", snapshot_id: "snapshot", slug: "lid3", bwbId: "BWBR0004770", artikel: "9",
    lid: "3", citeertitel: "Invorderingswet 1990", werkgebied: "", status: "in_review", aantal_elementen: 2, te_beoordelen: 0,
    stand: { status: "te_doen", reden: "Accorderen: alle markeringen zijn beoordeeld." },
    per_aandacht: {}, per_klasse: {}, laatste_model: "", updated: null }] });
  if (url.pathname.endsWith("/weergave")) body = view(url.searchParams.get("bron_iri"));
  else if (url.pathname.endsWith("/verklaringen")) body = verklaringen;
  else if (url.pathname.endsWith("/elementen/e1/graaf")) body = { element_id: "e1", laag_id: "laag1",
    turtle: "<urn:jas:element:e1> a <urn:jas-ns:Markering> .",
    graafcontrole: { laag_id: "laag1", revisie: 1, status: "in_orde", afwijkingen: [], shacl: { beschikbaar: true, conform: true, aantal: 0 } } };
  else if (url.pathname.endsWith("/lagen/laag1/revisies")) body = [
    { revisie: 2, actor: "jan", tijdstip: "2026-10-05T10:00:00+00:00", acties: [{ actie: "approve", element_id: "e1" }] },
    { revisie: 1, actor: "lex", tijdstip: "2026-10-04T10:00:00+00:00", acties: [{ actie: "element-gemaakt", element_id: "e1" }, { actie: "batch" }] }];
  else if (url.pathname === "/api/gesprekken/g1") body = { id: "g1", user_id: "browser-test", titel: "Test", berichten };
  else if (url.pathname === "/api/gesprekken") body = [{ id: "g1", titel: "Test", aantal_berichten: 4 }];
  else if (url.pathname.includes("/actief")) return route.fulfill({ status: 404, json: {} });
  else if (url.pathname.includes("/verbruik")) body = { actief: false, geblokkeerd: false };
  else if (url.pathname.endsWith("/elementen")) body = { id: "nieuw" };
  if (url.pathname.endsWith("/weergave/verwijder-impact")) return route.fulfill({ json: IMPACT });
  if (url.pathname.endsWith("/weergave/verwijder")) {
    const iri = req.postDataJSON().bron_iri;
    verwijderd.add(iri);
    return route.fulfill({ json: { verwijderd: { lagen: 2, elementen: 1 }, graaf: "verwijderd",
      prullenbak: { id: `p-${iri}`, bewaartermijn_dagen: 30 } } });
  }
  const terug = url.pathname.match(/\/prullenbak\/p-([^/]+)\/terugzetten$/);
  if (terug) {
    verwijderd.delete(decodeURIComponent(terug[1]));
    return route.fulfill({ json: { teruggezet: { lagen: 2, elementen: 1, relaties: 0, impliciet: 0 } } });
  }
  if (url.pathname.endsWith("/weergave/export")) return route.fulfill({ contentType: "application/json", body: "{}" });
  return route.fulfill({ status: 200, json: body });
});
// De wettekst is `WettekstBlok` met de markeerlaag (ontdubbelen PR 4): per segment een blok met `data-offset`; de eerste
// tekstknoop is het nummer ("1.", buiten de tekst), de tweede de tekst van het segment zelf.
const wettekst = () => page.locator('[data-tour="wettekst"]');
async function selecteer(van, tot) {
  await page.evaluate(([van, tot]) => {
    const blokken = document.querySelectorAll('[data-tour="wettekst"] [data-offset]');
    const knoop = (i) => { const w = document.createTreeWalker(blokken[i], NodeFilter.SHOW_TEXT); w.nextNode(); return w.nextNode(); };
    const r = document.createRange(); r.setStart(knoop(van[0]), van[1]); r.setEnd(knoop(tot[0]), tot[1]);
    window.getSelection().removeAllRanges(); window.getSelection().addRange(r);
    blokken[tot[0]].dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
  }, [van, tot]);
}
// Met SCREENSHOT_DIR legt het script het overzicht Te doen vast (voor de PR).
const foto = (naam) => process.env.SCREENSHOT_DIR
  ? page.screenshot({ path: `${process.env.SCREENSHOT_DIR}/${naam}.png`, fullPage: true }) : null;
// Met PRULLENBAK_SCREENSHOT=<map>: een beeld van de bevestiging en de prullenbak, breed en op 390 px (voor de PR).
async function schermBreedEnSmal(naam, inBeeld) {
  const map = process.env.PRULLENBAK_SCREENSHOT;
  if (!map) return;
  await page.waitForTimeout(600);  // de animatie van het venster
  if (inBeeld) await inBeeld.scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${map}/${naam}-desktop.png` });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(600);
  if (inBeeld) await inBeeld.scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${map}/${naam}-390.png` });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.waitForTimeout(300);
}
// Wacht op een vastgelegde request; `waitForResponse` na de klik mist een gemockt antwoord dat al binnen is.
async function verzoek(pred, aantal = 1) {
  for (let i = 0; i < 100 && requests.filter(pred).length < aantal; i++) await page.waitForTimeout(100);
  const treffers = requests.filter(pred);
  assert.ok(treffers.length >= aantal, "verwachte request bleef uit");
  return treffers.at(-1);
}
const isNieuw = (r) => r.path.endsWith("/elementen") && r.method === "POST";
try {
  await page.goto(`${base}/annotaties/node?bron_iri=urn:lid1&snapshot_id=snapshot`);
  await wettekst().getByText("ontvanger", { exact: false }).waitFor();
  assert.equal(await page.getByText("UITSLUITEND TWEE", { exact: false }).count(), 0);
  // Het vertrouwde paneel: kop met statuspil, en op de pagina de blauwe *Bespreek met Lex* met *Annotatie accorderen* ernaast,
  // even hoog (9 dec 2026), zoals op elke detailpagina.
  await page.getByText("Invorderingswet 1990 – art. 9 lid 1", { exact: true }).waitFor();
  const afronden = page.getByRole("button", { name: "Annotatie accorderen", exact: true });
  await afronden.waitFor();
  const bespreek = page.locator("[data-paneel-kop] [data-vraag-lex]").first();
  assert.equal((await bespreek.textContent()).trim(), "Bespreek met Lex");
  assert.match(await bespreek.getAttribute("class"), /bg-accent/, "Bespreek met Lex is de primaire knop");
  const [hb, ha] = [await bespreek.boundingBox(), await afronden.boundingBox()];
  assert.ok(Math.abs(hb.height - ha.height) <= 1, `even hoog (${hb.height} en ${ha.height})`);
  await toetsToegankelijkheid(page, "annotatiepaneel");
  // Historie: per revisie wie wat deed, pas bij openklappen geladen; een geraakt element kies je met één klik.
  assert.equal(requests.filter((r) => r.path.endsWith("/revisies")).length, 0);
  const historie = page.getByTestId("revisies");
  await historie.locator("summary").click();
  await historie.getByText("ronde van Lex: 1 markering", { exact: false }).waitFor();
  await historie.getByText("akkoord", { exact: false }).first().waitFor();
  await historie.getByRole("button", { name: "ontvanger" }).first().click();
  await page.getByText("Review: Handelende instantie geverifieerd", { exact: true }).waitFor();
  await historie.locator("summary").click();
  // De klasse is de knop; het palet wijzigt meteen.
  await page.getByTitle("Andere klasse kiezen").click();
  await page.getByText("Review: Handelende instantie geverifieerd", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Rechtsobject", exact: true }).first().click();
  const decision = await verzoek((r) => r.path.endsWith("/beslissing"));
  assert.equal(decision.body.type, "edit");
  assert.deepEqual(decision.body.wijziging, { klasse: "Rechtsobject" });
  assert.equal(decision.body.snapshot_id, "snapshot");
  assert.deepEqual(decision.body.verwachte_revisies, { "urn:lid1": 1 });
  // Akkoord met de groene: één bulk per laag, met één bevestiging. Het gele voorstel gaat niet mee.
  await page.getByRole("button", { name: "Akkoord met de groene (1)" }).click();
  await page.getByRole("button", { name: "1 akkoord?" }).click();
  const bulk = await verzoek((r) => r.path.endsWith("/lagen/laag1/beslissingen"));
  assert.deepEqual(bulk.body, { verwachte_revisie: 1, snapshot_id: "snapshot", besluiten: [{ element_id: "e1", type: "approve" }] });
  // Waarom: leesbare namen in beeld, het id in de tooltip, de modelvraag onder technisch detail.
  const waarom = page.getByTestId("waarom").first();
  await waarom.getByText("Waarom?", { exact: true }).click();
  await waarom.getByText("Handelende partij", { exact: true }).waitFor();
  assert.match(await waarom.getByText("Handelende partij", { exact: true }).getAttribute("title"), /^jas\.subject\.actor – /);
  await waarom.getByText("Detectoren spreken elkaar tegen", { exact: true }).waitFor();
  await waarom.getByText("Klasse behouden", { exact: true }).waitFor();
  await waarom.getByText("Beoordeeld zonder zinsontleding", { exact: false }).waitFor();
  await page.getByText("gedegradeerd", { exact: true }).first().waitFor();
  await waarom.getByText("Technisch detail", { exact: true }).click();
  await waarom.getByText("k1 | ontvanger | Rechtssubject, Rechtsobject", { exact: true }).waitFor();
  // Technisch detail: de graafcontrole van de laag en de RDF van deze markering, pas nu opgehaald.
  await waarom.getByTestId("graaf-technisch").getByText("De graaf klopt met de database (revisie 1).").waitFor();
  await waarom.getByText("<urn:jas:element:e1> a <urn:jas-ns:Markering> .", { exact: true }).waitFor();
  // Grenskeuze: de chip stuurt alleen de optie; het anker rekent de api uit de bron.
  await page.getByRole("button", { name: "“A😀 ontvanger”", exact: true }).click();
  const grens = await verzoek((r) => r.path.endsWith("/beslissing") && r.body?.type === "grens");
  assert.deepEqual(grens.body.wijziging, { optie: 0 });
  // Zelf markeren via de selectiepopover: "A😀 ontvanger", de emoji op UTF-16 1..3 = codepoint 1..2. De ankers zijn
  // dezelfde als met de oude tekstweergave: dat is de toets dat de markeerlaag dezelfde posities geeft.
  await selecteer([0, 1], [0, 3]);
  await page.getByRole("dialog", { name: "Markering toevoegen" }).getByRole("button", { name: "Rechtssubject", exact: true }).click();
  const creation = await verzoek(isNieuw);
  assert.deepEqual(creation.body.element.ankers, [{ bron_iri: "urn:lid1", start: 1, eind: 2, tekst: "😀", bron_hash: "hash1" }]);
  assert.equal(creation.body.element.tekst, "😀");
  assert.equal(creation.body.snapshot_id, "snapshot");
  assert.deepEqual(creation.body.verwachte_revisies, { "urn:lid1": 1 });
  // Geen export (9 dec 2026): het menu ⋯ houdt Openen als pagina en verwijderen.
  await page.locator("[data-paneel-kop] [data-meer-knop]").first().click();
  await page.locator("[data-meer-menu]").last().waitFor();
  assert.equal(await page.getByRole("menuitem", { name: /^(JSON|CSV|PDF|RDF)/ }).count(), 0, "geen exportregels");
  await page.keyboard.press("Escape");
  // Een selectie over twee leden wordt twee bronankers, zonder lidnummer ertussen.
  await page.goto(`${base}/annotaties/node?bron_iri=urn:artikel9`);
  await wettekst().getByText("UITSLUITEND TWEE", { exact: false }).waitFor();
  await selecteer([0, 1], [1, 4]);
  await page.getByRole("dialog", { name: "Markering toevoegen" }).getByRole("button", { name: "Rechtssubject", exact: true }).click();
  const multi = (await verzoek(isNieuw, 2)).body;
  assert.equal(multi.element.ankers.length, 2);
  assert.equal(multi.element.ankers[0].tekst, "😀 ontvanger");
  assert.equal(multi.element.ankers[1].tekst, "UITS");
  assert.equal(multi.element.tekst, "😀 ontvanger UITS");
  // Dekking: het zinsdeel zonder treffer is onderstreept; één klik opent dezelfde popover met het
  // hele zinsdeel, en het overzicht noemt de dimensie die niet draaide.
  await page.getByTestId("dekking-balk").getByText("1 zinsdeel zonder treffer", { exact: false }).waitFor();
  await wettekst().locator("[data-ongedekt]").click();
  await page.getByRole("dialog", { name: "Markering toevoegen" }).getByRole("button", { name: "Rechtsobject", exact: true }).click();
  const zelf = (await verzoek(isNieuw, 3)).body;
  assert.deepEqual(zelf.element.ankers, [{ bron_iri: "urn:lid2", start: 12, eind: 16, tekst: "TWEE", bron_hash: "hash2" }]);
  await page.getByTestId("dekking").locator("summary").click();
  await page.getByTestId("dekking").getByText("tijd overgeslagen", { exact: false }).waitFor();
  // Gezocht is niet gevonden: per dimensie wat er aangetroffen werd.
  assert.equal(await page.getByTestId("dekking-gevonden").first().textContent(), "Gevonden: actor 1 · niets: tijd");
  await page.getByTestId("dekking-balk").getByRole("button", { name: "Verbergen" }).click();
  assert.equal(await wettekst().locator("[data-ongedekt]").count(), 0);
  // Verwijderen: onderaan in het menu ⋯; een venster noemt wat er verloren gaat, en pas *Verwijderen* daarin doet het,
  // voor alle lagen in beeld met hun revisie.
  await page.locator("[data-paneel-kop] [data-meer-knop]").first().click();
  await page.getByRole("menuitem", { name: "Annotatie verwijderen", exact: true }).click();
  const bevestiging = page.getByRole("dialog", { name: "Annotatie verwijderen" });
  await bevestiging.locator("[data-verwijder-verlies]").getByText("9 markeringen, waarvan 7 beoordeeld", { exact: false }).waitFor();
  assert.equal((await bevestiging.locator("[data-verwijder-verwijzers]").textContent()).trim(),
    "2 begrippen (“belastingschuldige” en “aanslag”) en 1 afleidingsregel (“verschuldigde belasting”) verwijzen ernaar; "
    + "daar staat dan “bron verwijderd”.");
  await bevestiging.getByText("Je kunt de annotatie 30 dagen terugzetten", { exact: false }).waitFor();
  assert.deepEqual((await verzoek((r) => r.path.endsWith("/weergave/verwijder-impact"))).body,
    { bron_iri: "urn:artikel9", snapshot_id: "snapshot" });
  await schermBreedEnSmal("bevestiging");
  // Annuleren verwijdert niets.
  await bevestiging.getByRole("button", { name: "Annuleren", exact: true }).click();
  await bevestiging.waitFor({ state: "detached" });
  assert.equal(requests.filter((r) => r.path.endsWith("/weergave/verwijder")).length, 0);
  await page.locator("[data-paneel-kop] [data-meer-knop]").first().click();
  await page.getByRole("menuitem", { name: "Annotatie verwijderen", exact: true }).click();
  await bevestiging.locator("[data-verwijder-bevestig]").click();
  assert.deepEqual((await verzoek((r) => r.path.endsWith("/weergave/verwijder"))).body,
    { bron_iri: "urn:artikel9", snapshot_id: "snapshot", verwachte_revisies: { "urn:lid1": 1, "urn:lid2": 1 } });
  const inBak = page.locator('[data-prullenbak="terugzetbaar"]');
  await inBak.getByText("Deze annotatie is verwijderd op 25 sep 2026 door jurist-b", { exact: false }).waitFor();
  await inBak.getByText("9 markeringen, waarvan 7 beoordeeld", { exact: false }).waitFor();
  await schermBreedEnSmal("prullenbak", inBak);
  // Een verwijderde annotatie is niet nog eens te verwijderen.
  const meer = page.locator("[data-paneel-kop] [data-meer-knop]:visible");
  if (await meer.count()) {
    await meer.first().click();
    await page.locator("[data-meer-menu]").last().waitFor();
    assert.equal(await page.getByRole("menuitem", { name: "Annotatie verwijderen", exact: true }).count(), 0);
    await page.keyboard.press("Escape");
  }
  assert.equal(await page.getByRole("button", { name: "Annotatie accorderen", exact: true }).count(), 0);
  // Terugzetten: het item uit de prullenbak, en de annotatie staat er weer.
  await inBak.locator("[data-terugzetten]").click();
  await verzoek((r) => r.path.endsWith("/prullenbak/p-urn%3Aartikel9/terugzetten") || r.path.endsWith("/prullenbak/p-urn:artikel9/terugzetten"));
  await inBak.waitFor({ state: "detached" });
  await page.getByRole("button", { name: "Annotatie accorderen", exact: true }).first().waitFor();
  await page.goto(`${base}/workbench?gesprek=g1`);
  // Na herladen staat wat Lex over de annotatie zei boven de kaart; in een gesprek is de header compact.
  // `textContent`, niet `innerText`: de rij kan buiten beeld staan, en `content-visibility: auto`
  // (thread-rij) slaat dan de rendering over – `innerText` is dan leeg.
  assert.equal((await page.getByTestId("annotatie-samenvatting").first().textContent()).trim(), SAMENVATTING);
  assert.equal(await page.getByTestId("werkplek-header").getAttribute("data-compact"), "ja");
  await page.getByText("Juridische analyse met AI", { exact: true }).first().waitFor();
  await toetsToegankelijkheid(page, "werkplek met gesprek");
  await page.getByText("Invorderingswet – artikel 9 lid 1", { exact: true }).last().click();
  await wettekst().getByText("ontvanger", { exact: false }).waitFor();
  assert.equal(await wettekst().getByText("UITSLUITEND TWEE", { exact: false }).count(), 0);
  // Een kaart kiezen (met een klik; er zijn geen sneltoetsen), dan Vraag Lex.
  await page.locator("[data-review-kaart]").first().click();
  // De ene knop (ontdubbelen PR 5): `VraagLexKnop` met de markering als onderwerp.
  await page.locator('[data-review-kaart] [data-vraag-lex="markering"]').first().click();
  // Drie vragen per klasse als chips, het invoerveld blijft leeg; één klik verstuurt.
  const suggesties = page.getByTestId("vraag-suggesties").getByRole("button");
  assert.deepEqual(await suggesties.allTextContents(), ["Waarom is dit een Rechtssubject?",
    "Welk recht of welke plicht heeft deze partij in deze bepaling?", "Waarom geen Rechtsobject?"]);
  assert.equal(await page.getByPlaceholder("Vraag of opdracht voor Lex…").inputValue(), "");
  await suggesties.first().click();
  await page.getByText("Het element betreft de handelende instantie.", { exact: true }).waitFor();
  const advice = requests.find((r) => r.path === "/api/annotatie/run").body;
  assert.equal(advice.modus, "advies"); assert.equal(advice.context.element_id, "e1");
  assert.equal(advice.context.bron_iri, "urn:lid1");
  // Live: het tool_execution-event staat niet los in beeld, de statusregel wel, in het denkproces.
  assert.equal(await page.getByText("geraadpleegd", { exact: false }).count(), 0, "geen tweede spoorblok");
  // Het denkproces staat ingeklapt (ook als de beurt nog loopt en de kop de laatste stap is): de kop opent het.
  await page.locator("[data-tour=denkproces] button[aria-expanded]").last().click();
  await page.getByText("Lex · leest een annotatie", { exact: false }).last().waitFor();
  assert.equal(await page.getByText("get_annotatie", { exact: false }).count(), 0);
  await page.getByRole("button", { name: "Sluiten", exact: true }).last().click();
  await page.getByText("Invorderingswet – artikel 9 lid 2", { exact: true }).last().click();
  await wettekst().getByText("UITSLUITEND TWEE", { exact: false }).waitFor();
  assert.equal(await wettekst().getByText("ontvanger", { exact: false }).count(), 0);
  // Een terugval draagt geen klasse: de rij zegt het, open vraagt hij om een keuze, en akkoord kan pas daarna.
  await page.locator("[data-review-kaart]").getByText("Geen klasse", { exact: true }).first().click();
  await page.getByRole("button", { name: "Kies een klasse" }).first().waitFor();
  assert.equal(await page.getByRole("button", { name: "Akkoord", exact: true }).first().isDisabled(), true);
  await page.reload();
  // Na herladen: het spoor staat in "Denkproces", in woorden, zonder toolnaam of tweede blok.
  await page.getByRole("button", { name: "Denkproces" }).first().click();
  await page.getByText("Annotaties · 2 gevonden, er is meer dan dit", { exact: false }).first().waitFor();
  assert.equal(await page.getByText("search_annotaties", { exact: false }).count(), 0);
  assert.equal(await page.getByText("geraadpleegd", { exact: false }).count(), 0);

  // De chips van een annotatie (`lib/status.ts`): Alle · Te doen · Geaccordeerd. Te doen is beoordelen én accorderen;
  // het kaartje draagt het gele label en de reden van de api.
  await page.goto(`${base}/annotaties`);
  await page.getByRole("button", { name: "Alle (2)" }).waitFor();
  await page.getByRole("button", { name: "Geaccordeerd (0)" }).waitFor();
  assert.deepEqual(await page.locator("[data-overzichtbalk] [data-keuzerij] button").allInnerTexts(),
    ["Alle (2)", "Te doen (2)", "Geaccordeerd (0)"]);
  await toetsToegankelijkheid(page, "annotaties");
  await page.getByRole("button", { name: "Te doen (2)" }).click();
  await page.waitForURL("**/annotaties?weergave=te_doen");
  assert.equal(await page.locator("article").count(), 2);
  assert.equal(await page.locator('article [data-stand="te_doen"]').count(), 2);
  // Eerst wat te beoordelen is, dan wat alleen nog geaccordeerd moet worden.
  await page.locator("article").nth(0).locator("[data-te-doen]").getByText(/^Beoordelen: /).waitFor();
  const klaar = page.locator("article").nth(1);
  await klaar.locator("[data-te-doen]").getByText("Accorderen: alle markeringen zijn beoordeeld.").waitFor();
  // Eén status per kaartje: alleen Te doen.
  assert.equal(await klaar.locator("[data-stand]").count(), 1);
  await foto("annotaties-te-doen-1280");
  // Een oude link naar een weergave komt op zijn opvolger uit.
  await page.goto(`${base}/annotaties?weergave=af-te-ronden`);
  await page.getByRole("button", { name: "Te doen (2)", pressed: true }).waitFor();
  await page.getByRole("button", { name: "Alle (2)" }).click();
  await page.locator("article", { hasText: "art. 9 lid 2" }).locator('[data-stand="te_doen"]').waitFor();
  assert.equal(await page.locator("article", { hasText: "art. 9 lid 2" }).getByText("In behandeling", { exact: true }).count(), 0);
  await page.getByLabel("Zoeken in annotaties").fill("artikel 9 lid 3");
  await page.locator("article", { hasText: "art. 9 lid 3" }).waitFor();
  assert.equal(await page.locator("article").count(), 1);

  // Het filter op een werkgebied (A2): de weergave Nog niet geannoteerd komt erbij, het werkgebied staat in de URL, en
  // de kaart opent de annotatie mét het werkgebied.
  await page.goto(`${base}/annotaties`);
  await page.locator("select[data-werkgebied-filter]").selectOption("wg-1");
  await page.waitForURL("**/annotaties?werkgebied=wg-1");
  const lagenVraag = await verzoek((r) => r.path.endsWith("/node-lagen") && r.query.includes("werkgebied_id"));
  assert.equal(new URLSearchParams(lagenVraag.query).get("werkgebied_id"), "wg-1");
  await page.getByRole("button", { name: "Nog niet geannoteerd (1)" }).click();
  await page.waitForURL("**/annotaties?weergave=niet-geannoteerd&werkgebied=wg-1");
  const open = page.locator('[data-open-eenheid="nieuw"]');
  await open.getByText("Artikel 9, lid 4", { exact: true }).waitFor();
  assert.equal(await open.locator('[data-vraag-lex="bepaling"]').count(), 1);
  assert.equal(await page.locator("article").count(), 1);
  await page.getByRole("button", { name: "Alle (3)" }).click();
  await page.locator('[data-open-eenheid="leeg"]').getByText("Geen markeringen", { exact: true }).waitFor();
  const href = await page.locator("article", { hasText: "art. 9 lid 2" }).getByRole("link", { name: "Openen" }).getAttribute("href");
  assert.equal(new URL(href, base).searchParams.get("werkgebied"), "wg-1");
  await toetsToegankelijkheid(page, "annotaties van een werkgebied");
  // Terug naar alle werkgebieden: Nog niet geannoteerd is er dan niet.
  await page.locator("select[data-werkgebied-filter]").selectOption("");
  await page.waitForURL((url) => url.pathname === "/annotaties" && url.search === "");
  assert.equal(await page.getByRole("button", { name: /^Nog niet geannoteerd/ }).count(), 0);

  // De verwijzing van markering naar begrip (A5): vanuit het werkgebied noemt de reviewkaart het begrip, met een link
  // naar de begrippagina; zonder werkgebied staat de regel er niet.
  await page.goto(`${base}/annotaties/node?bron_iri=urn:lid1&snapshot_id=snapshot&element=e1&werkgebied=wg-1`);
  const begripRegel = page.locator("[data-begrip-regel=begrip]");
  await begripRegel.waitFor();
  assert.equal((await begripRegel.textContent()).trim(), "Begrip: Ontvanger");
  assert.equal(await begripRegel.getByRole("link", { name: "Ontvanger" }).getAttribute("href"), "/werkgebieden/wg-1/begrippen/b1");
  await toetsToegankelijkheid(page, "reviewkaart met begrip");
  await page.goto(`${base}/annotaties/node?bron_iri=urn:lid1&snapshot_id=snapshot&element=e1`);
  await page.getByText("Review: Handelende instantie geverifieerd", { exact: true }).waitFor();
  assert.equal(await page.locator("[data-begrip-regel]").count(), 0);

  // In de lijst: dezelfde knop per kaart als in het paneel; eerst de weergave (de revisies), dan
  // hetzelfde verzoek. De kaart gaat meteen weg.
  await page.goto(`${base}/annotaties?weergave=alles`);
  const kaart = page.locator("article", { hasText: "art. 9 lid 2" });
  await kaart.getByRole("button", { name: "Annotatie verwijderen", exact: true }).click();
  // Dezelfde bevestiging als in het paneel, met wat er verloren gaat.
  const lijstBevestiging = page.getByRole("dialog", { name: "Annotatie verwijderen" });
  await lijstBevestiging.locator("[data-verwijder-verwijzers]").waitFor();
  assert.deepEqual((await verzoek((r) => r.path.endsWith("/weergave/verwijder-impact"), 2)).body,
    { bron_iri: "urn:lid2", snapshot_id: "snapshot" });
  await lijstBevestiging.locator("[data-verwijder-bevestig]").click();
  await kaart.waitFor({ state: "detached" });
  assert.deepEqual((await verzoek((r) => r.path.endsWith("/weergave/verwijder"), 2)).body,
    { bron_iri: "urn:lid2", snapshot_id: "snapshot", verwachte_revisies: { "urn:lid2": 1 } });
  // De melding biedt *Terugzetten*; de kaart komt terug.
  await page.locator("[data-verwijderd-melding] [data-terugzetten]").click();
  await kaart.waitFor();
  await page.getByText(/^De annotatie van .* is teruggezet\.$/).waitFor();

  // Relaties (ADR-011): het blok in de kaart, een veranderde relatie bovenaan, beslissen, een 412 met opnieuw lezen,
  // een impliciete partij en verbinden in beide richtingen.
  await page.goto(`${base}/annotaties/node?bron_iri=urn:rel&snapshot_id=snapshot`);
  await page.locator('[data-review-kaart="eb"]').click();
  const blok = page.locator('[data-relaties="eb"]');
  await blok.getByText("Een eindpunt is veranderd sinds deze relatie werd vastgelegd", { exact: false }).waitFor();
  assert.deepEqual(await blok.locator("[data-relatie]").evaluateAll((rijen) => rijen.map((r) => r.getAttribute("data-relatie"))), ["R1", "R2"]);
  await blok.getByText("heeft als plichthebbende", { exact: true }).waitFor();
  await blok.getByText("voorstel van Lex", { exact: false }).waitFor();
  await blok.getByText("door jou gelegd", { exact: false }).waitFor();
  const weergaven = () => requests.filter((r) => r.path.endsWith("/weergave") && r.query.includes("urn%3Arel")).length;
  const voor412 = weergaven();
  const akkoord = blok.getByRole("button", { name: "Akkoord: heeft als plichthebbende ontvanger" });
  await akkoord.click();
  await blok.getByRole("button", { name: "Akkoord?" }).click();
  await blok.getByText("intussen gewijzigd", { exact: false }).waitFor();
  assert.ok(weergaven() > voor412, "na een 412 leest het paneel de weergave opnieuw");
  await akkoord.click();
  await blok.getByRole("button", { name: "Akkoord?" }).click();
  const isBeslissing = (r) => /\/relaties\/R1\/beslissing$/.test(r.path);
  const goed = await verzoek(isBeslissing, 2);
  assert.deepEqual(goed.body, { type: "approve", comment: "", verwachte_revisies: { "urn:rel": 1 } });
  await blok.getByRole("button", { name: "Wijs af: heeft als plichthebbende ontvanger" }).click();
  await blok.getByLabel("Reden om “heeft als plichthebbende ontvanger” af te wijzen").fill("De ontvanger is hier geen partij");
  await blok.getByRole("button", { name: "Afwijzen", exact: true }).click();
  assert.deepEqual((await verzoek(isBeslissing, 3)).body,
    { type: "reject", comment: "De ontvanger is hier geen partij", verwachte_revisies: { "urn:rel": 1 } });
  // Een eigen, beoordeelde relatie: heropenen en wissen.
  await blok.getByRole("button", { name: "Heropen: heeft als voorwerp belasting" }).click();
  assert.equal((await verzoek((r) => r.path.endsWith("/relaties/R2/beslissing"))).body.type, "heropen");
  await blok.getByRole("button", { name: "Wis relatie: heeft als voorwerp belasting" }).click();
  await blok.getByRole("button", { name: "Wissen?" }).click();
  assert.deepEqual((await verzoek((r) => r.path.endsWith("/relaties/R2/wis"))).body, { verwachte_revisies: { "urn:rel": 1 } });
  assert.equal(await page.locator('[data-relaties="eb"] [data-relatie="R1"]').getByRole("button", { name: /^Wis relatie/ }).count(), 0);
  // Een impliciete partij bij de bepaling: label en verplichte toelichting.
  const partijen = page.locator("[data-impliciet]");
  await partijen.getByRole("button", { name: "Partij toevoegen" }).click();
  await partijen.getByLabel("Naam van de partij").fill("de belastingschuldige");
  assert.equal(await partijen.getByRole("button", { name: "Toevoegen", exact: true }).isDisabled(), true);
  await partijen.getByLabel("Waaruit volgt de partij").fill("Wie de belasting verschuldigd is, volgt uit artikel 2");
  await partijen.getByRole("button", { name: "Toevoegen", exact: true }).click();
  assert.deepEqual((await verzoek((r) => r.path.endsWith("/v2/impliciet") && r.method === "POST")).body, {
    doel: { bron_iri: "urn:rel" }, snapshot_id: "snapshot", label: "de belastingschuldige",
    toelichting: "Wie de belasting verschuldigd is, volgt uit artikel 2", verwachte_revisies: { "urn:rel": 1 } });
  await partijen.getByText("de belastingschuldige", { exact: true }).waitFor();
  // Verbind met…: de partij is nu kiesbaar; het type komt uit de catalogus, in beide richtingen.
  await blok.getByRole("button", { name: "Verbind met…" }).click();
  await blok.getByLabel("Andere kant").selectOption("impliciet:I9");
  const typen = await blok.getByLabel("Soort relatie").locator("option").allTextContents();
  assert.ok(typen.includes("is rechthebbende van") && typen.includes("is plichthebbende van"), typen.join(", "));
  await blok.getByLabel("Soort relatie").selectOption("in:rechthebbende");
  await blok.locator("[data-verbind-zin]").getByText("de belastingschuldige is rechthebbende van “verplicht”", { exact: false }).waitFor();
  assert.equal(await blok.getByLabel("Plek in de volgorde").count(), 0);
  await blok.getByRole("button", { name: "Verbinden", exact: true }).click();
  assert.deepEqual((await verzoek((r) => r.path.endsWith("/v2/relaties") && r.method === "POST")).body, {
    van: { soort: "impliciet", id: "I9" }, naar: { soort: "element", id: "eb" }, type: "rechthebbende", volgorde: null,
    toelichting: "", verwachte_revisies: { "urn:rel": 1 } });
  await toetsToegankelijkheid(page, "annotatiepaneel met relaties");

  assert.deepEqual(errors, []);
  console.log("Browser OK: relaties in het paneel (zien, beslissen, 412, impliciete partij, verbinden); vertrouwd paneel op bronnodes, verwijderen met bevestiging (wat er verloren gaat) en terugzetten, lidselectie, twee doelen, herladen toolspoor, Unicode/multiankers, klasse via palet, Vraag Lex/live SSE, mutatiecontract, geen export, samenvatting van Lex na herladen en verwijderen en terugzetten vanuit de lijst.");
} finally { await browser.close(); }
