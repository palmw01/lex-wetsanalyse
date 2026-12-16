/** Browserregressie voor de samenhangsgraaf (sigma.js) op echte Next-UI met gemockte BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * TEST_URL=http://localhost:3109 node scripts/test-samenhang.mjs   (na npx playwright install chromium)
 * Screenshots: MOCK_SCREENSHOTS (default /tmp/wetsanalyse-samenhang). Scenario 6 is het afgelegde pad (X3a).
 * Gebruik `localhost`, niet `127.0.0.1`: Next 16 weigert dev-assets aan een andere origin dan de
 * server kent, en dan hydrateert de pagina niet – elke stap time-out dan zonder duidelijke fout.
 */
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";

const base = process.env.TEST_URL || "http://localhost:3109";
const DEF = "urn:bwb:BWBR0004770:artikel:2:lid:1:o:m";
let echteKetting = false;
const shots = process.env.MOCK_SCREENSHOTS || "/tmp/wetsanalyse-samenhang";
mkdirSync(shots, { recursive: true });
const LAW = "urn:bwb:BWBR0004770", ART = `${LAW}:artikel:9`, L1 = `${ART}:lid:1`, L2 = `${ART}:lid:2`;
const A10 = `${LAW}:artikel:10`, A10L1 = `${A10}:lid:1`, STUB = "urn:bwb:BWBR0002320:artikel:3";

const knoop = (id, soort, extra = {}) => ({ id, soort, label: id, tekst: "", klasse: "", lifecycle: "", element_id: "",
  bwb_id: "BWBR0004770", artikel: "", lid: "", rand: false, ...extra });
const rel = (bron, doel, soort, groep, anker_tekst = "") => ({ bron, doel, soort, groep, anker_tekst });
const HII = `${LAW}:hoofdstuk:II`, HV = `${LAW}:hoofdstuk:V`, A28 = `${LAW}:artikel:28`;
function samenhang(iri) {
  // Een structuurdeel: de api levert het deel met zijn artikelen, zonder leden (api/app/samenhang.py).
  if (iri === HII) return { schema_versie: 1, doel: { bron_iri: iri }, snapshot_id: "s2", artikel_iri: HII,
    verwijzingen_beschikbaar: true, afgekapt: false,
    knopen: [knoop(LAW, "regeling", { label: "Invorderingswet 1990" }), knoop(HII, "deel", { label: "Hoofdstuk II" }),
      knoop(ART, "artikel", { label: "Artikel 9", artikel: "9" }), knoop(A10, "artikel", { label: "Artikel 10", artikel: "10" })],
    relaties: [rel(LAW, HII, "bevat", "structuur"), rel(HII, ART, "bevat", "structuur"), rel(HII, A10, "bevat", "structuur")] };
  if (iri === HV) return { schema_versie: 1, doel: { bron_iri: iri }, snapshot_id: "s2", artikel_iri: HV,
    verwijzingen_beschikbaar: true, afgekapt: false,
    knopen: [knoop(LAW, "regeling", { label: "Invorderingswet 1990" }), knoop(HV, "deel", { label: "Hoofdstuk V" }),
      knoop(A28, "artikel", { label: "Artikel 28", artikel: "28" })],
    relaties: [rel(LAW, HV, "bevat", "structuur"), rel(HV, A28, "bevat", "structuur")] };
  if (iri.startsWith(A10)) return { schema_versie: 1, doel: { bron_iri: iri }, snapshot_id: "s10", artikel_iri: A10,
    verwijzingen_beschikbaar: true, afgekapt: false,
    knopen: [knoop(LAW, "regeling", { label: "Invorderingswet 1990" }), knoop(A10, "artikel", { label: "Artikel 10", artikel: "10" }),
      knoop(A10L1, "lid", { label: "Lid 1", artikel: "10", lid: "1", tekst: "De ontvanger kan uitstel verlenen." })],
    relaties: [rel(LAW, A10, "bevat", "structuur"), rel(A10, A10L1, "bevat", "structuur")] };
  return { schema_versie: 1, doel: { bron_iri: iri }, snapshot_id: "s9", artikel_iri: ART, verwijzingen_beschikbaar: true, afgekapt: false,
    knopen: [knoop(LAW, "regeling", { label: "Invorderingswet 1990" }), knoop(ART, "artikel", { label: "Artikel 9", artikel: "9" }),
      knoop(L1, "lid", { label: "Lid 1", artikel: "9", lid: "1", tekst: "De ontvanger vordert de belastingaanslag in." }),
      knoop(L2, "lid", { label: "Lid 2", artikel: "9", lid: "2", tekst: "In afwijking van het eerste lid geldt artikel 10." }),
      knoop("element:e1", "markering", { label: "ontvanger", tekst: "ontvanger", klasse: "Rechtssubject", lifecycle: "voorgesteld", element_id: "e1", artikel: "9", lid: "1",
        herkomst: "agent", aandacht: "" }),
      knoop("klasse:Rechtssubject", "klasse", { label: "Rechtssubject", klasse: "Rechtssubject" }),
      knoop(A10, "artikel", { label: "Artikel 10", artikel: "10", rand: true }),
      knoop(STUB, "extern", { label: "Awb, artikel 3", bwb_id: "BWBR0002320", artikel: "3", rand: true })],
    relaties: [rel(LAW, ART, "bevat", "structuur"), rel(ART, L1, "bevat", "structuur"), rel(ART, L2, "bevat", "structuur"),
      rel(L2, L1, "verwijst_naar", "verwijzingen", "het eerste lid"), rel(L2, A10, "verwijst_naar", "verwijzingen", "artikel 10"),
      rel(L1, STUB, "verwijst_naar", "verwijzingen", "artikel 3 van de Awb"),
      rel("element:e1", L1, "markeert", "annotaties"), rel("element:e1", "klasse:Rechtssubject", "heeft_klasse", "annotaties")] };
}
// Na een mutatie (afronden, markeren, …) levert de api een extra markering op lid 2: zo is te zien
// of de graaf zonder herladen meeloopt.
let bijgewerkt = false;
/** De ketting (`GET samenhang/antwoord`): keten en doel, de markeringen op het doel, één wettelijk begrip. */
function ketenVan(iris) {
  const eerste = samenhangNu(iris[0]);
  const delen = iris.map(samenhangNu);
  const ketting = new Set();
  const ouder = new Map(delen.flatMap((d) => d.relaties.filter((r) => r.soort === "bevat").map((r) => [r.doel, r.bron])));
  for (const iri of iris) for (let i = iri; i; i = ouder.get(i)) ketting.add(i);
  // Eén niveau onder de doelen, zoals de api.
  for (const d of delen) for (const r of d.relaties) if (r.soort === "bevat" && iris.includes(r.bron)) ketting.add(r.doel);
  const knopen = new Map();
  for (const d of delen) for (const k of d.knopen) if (ketting.has(k.id)) knopen.set(k.id, k);
  const relaties = delen.flatMap((d) => d.relaties).filter((r) => r.soort === "bevat" && ketting.has(r.bron) && ketting.has(r.doel));
  for (const d of delen) for (const r of d.relaties) {
    if (r.soort !== "markeert" || !ketting.has(r.doel)) continue;
    knopen.set(r.bron, d.knopen.find((k) => k.id === r.bron));
    relaties.push(r);
  }
  const begrip = { id: "term:BWBR0004770:aanslag", soort: "begrip", label: "aanslag", tekst: "aanslag: de aanslag;", klasse: "", lifecycle: "", element_id: "",
    bwb_id: "BWBR0004770", artikel: "", lid: "", rand: false, begrip_bron: "wet", definities: [
      { bron_iri: DEF, vindplaats: "Artikel 2, lid 1, onderdeel m", aanhef: "In deze wet wordt verstaan onder:", tekst: "aanslag: de aanslag;", bereik: "regeling", formule: "deze wet" }] };
  knopen.set(begrip.id, begrip);
  knopen.set(DEF, { ...begrip, id: DEF, soort: "onderdeel", label: "Onderdeel m.", begrip_bron: "", definities: [], rand: true, vindplaats: "Artikel 2, lid 1, onderdeel m" });
  relaties.push({ bron: DEF, doel: begrip.id, soort: "definieert", groep: "begrippen", anker_tekst: "" },
    { bron: begrip.id, doel: iris[0], soort: "komt_voor_in", groep: "begrippen", anker_tekst: "aanslag" });
  return { ...eerste, keten: true, doelen: iris, knopen: [...knopen.values()], relaties, begrippen_beschikbaar: true,
    ingekort: { kinderen: {}, markeringen: {}, begrippen: 0, onzekere_verwijzingen: 0 }, fouten: [] };
}

function samenhangNu(iri) {
  const s = samenhang(iri);
  if (!bijgewerkt || iri.startsWith(A10)) return s;
  return { ...s, knopen: [...s.knopen,
      knoop("element:e2", "markering", { label: "artikel 10", tekst: "artikel 10", klasse: "Rechtsobject", lifecycle: "voorgesteld", element_id: "e2", artikel: "9", lid: "2" }),
      knoop("klasse:Rechtsobject", "klasse", { label: "Rechtsobject", klasse: "Rechtsobject" })],
    relaties: [...s.relaties, rel("element:e2", L2, "markeert", "annotaties"), rel("element:e2", "klasse:Rechtsobject", "heeft_klasse", "annotaties")] };
}
const segment = (iri, lid, tekst) => ({ bron_iri: iri, parent_iri: ART, type: "Lid", nummer: lid, label: `Lid ${lid}`, tekst, bron_hash: `h${lid}`, volgorde: Number(lid) });
function weergave(iri) {
  const segs = [segment(L1, "1", "De ontvanger vordert de belastingaanslag in."), segment(L2, "2", "In afwijking van het eerste lid geldt artikel 10.")]
    .filter((s) => iri === ART || s.bron_iri === iri);
  return { schema_versie: 2, snapshot_id: "s9", segmenten: segs,
    doel: { bron_iri: iri, label: iri === ART ? "Artikel 9" : `Artikel 9 lid ${iri.at(-1)}`, type: iri === ART ? "Artikel" : "Lid",
      bwb_id: "BWBR0004770", artikel: "9", lid: iri === ART ? "" : iri.at(-1), citeertitel: "Invorderingswet 1990" },
    lagen: segs.map((s) => ({ id: `laag${s.nummer}`, bron_iri: s.bron_iri, status: "in_review", revisie: 1 })),
    elementen: segs.some((s) => s.bron_iri === L1) ? [{ id: "e1", eigenaar_iri: L1, laag_id: "laag1", klasse: "Rechtssubject",
      tekst: "ontvanger", toelichting: "Voert de invordering uit", lifecycle: "voorgesteld", herkomst: "agent",
      ankers: [{ bron_iri: L1, start: 3, eind: 12, tekst: "ontvanger", bron_hash: "h1" }],
      trace: { kandidaat: { bewijs: [{ detector: "rol", code: "ROL_ACTOR", regel: "jas.subject.actor" }] }, beslissing: { door: "regel" } } }] : [],
    verwijzingen: [],
    // Dekking: in lid 2 gaf "geldt artikel 10" geen enkele detectortreffer.
    dekking: segs.some((s) => s.bron_iri === L2) ? { voltooid: true, structureel: { [L2]: { dimensies: { actor: "uitgevoerd" },
      ongedekt: [{ tekst: "geldt artikel 10", start: 32, eind: 48 }] } } } : {} };
}
/** Wat de kennisgraaf over een knoop weet (api/app/knoopinfo.py): artikel 9 met geldigheid en "genoemd
 *  in" (artikel 10 staat op de kaart, de AWR niet); lid 2 met een uit de tekst herkende verwijzing. */
function knoopInfo(iri) {
  const leeg = { schema_versie: 1, bron_iri: iri, beschikbaar: true, groepen: [], ruw: [], verwijzingen: [] };
  if (iri === ART) return { ...leeg,
    groepen: [
      { naam: "Geldigheid", feiten: [{ eigenschap: "In werking", waarden: [{ tekst: "2026-07-01" }] }] },
      { naam: "Herkomst van de tekst", feiten: [{ eigenschap: "Eerstverantwoordelijke", waarden: [{ tekst: "Financiën" }] }] },
      { naam: "Genoemd in", feiten: [{ eigenschap: "Genoemd in", waarden: [
        { tekst: "Algemene wet inzake rijksbelastingen", iri: "urn:bwb:BWBR0002320" }, { tekst: "Artikel 10", iri: A10 }] }] },
      { naam: "Vindplaats", feiten: [{ eigenschap: "JCI", waarden: [{ tekst: "jci1.3:c:BWBR0004770&hoofdstuk=II&artikel=9&lid=2&z=2026-10-01&g=2026-10-01" }] }] }],
    ruw: [{ predicaat: "bwb:inwerking", waarde: "2026-07-01" }, { predicaat: "bwb:nummer", waarde: "9" }, { predicaat: "eli:has_part", waarde: L1, iri: L1 }] };
  if (iri === L2) return { ...leeg, verwijzingen: [{ richting: "uit", van: L2, naar: A10, anker: "artikel 10", soort: "tekstueel",
    doel_soort: "artikel", doel_pad: "", betrouwbaarheid: "laag" }] };
  return leeg;
}

const berichten = [
  { rol: "user", tekst: "Wat regelt artikel 9 lid 2 van de Invorderingswet?", denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" },
  { rol: "assistant", tekst: "Artikel 9 lid 2 wijkt af van het eerste lid en verwijst naar artikel 10.", denk: "",
    bronnen: [{ label: "Invorderingswet 1990, artikel 9 lid 2", uri: "jci1.3:c:BWBR0004770&artikel=9&lid=2" }],
    annotatie_slug: "", annotatie_titel: "" },
];

// Een antwoord met het afgelegde pad (X3a): van artikel 9 langs een verwijzing naar lid 2, en een leemte.
const berichtenPad = [
  { rol: "user", tekst: "Waar verwijst artikel 9 naar?", denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" },
  { rol: "assistant", tekst: "Artikel 9 lid 2 wijkt af van het eerste lid en verwijst naar artikel 10.",
    denk: "· Lex · bekijkt de vraag\n· Lex · pad: Invorderingswet 1990, artikel 9 → Artikel 9, lid 2; niets gevonden: standpunt\n· Klaar · 1 bron",
    bronnen: [{ label: "Artikel 9, lid 2", uri: L2, bron_iri: L2, jci: "jci1.3:c:BWBR0004770&artikel=9&lid=2", bwb_id: "BWBR0004770", soort: "lid", regeling: "Invorderingswet 1990" }],
    annotatie_slug: "", annotatie_titel: "", run_id: "rp",
    pad: { stappen: [{ van: ART, van_label: "Invorderingswet 1990, artikel 9", verbinding: "verwijst_naar", naar: L2, naar_label: "Artikel 9, lid 2", rang: "Norm", ronde: 1 }],
      leemtes: [{ van: ART, verbinding: "standpunten" }], knopen: [ART, L2, "ECLI:NL:HR:2005:AR7930"],
      route: "Invorderingswet 1990, artikel 9 → Artikel 9, lid 2; niets gevonden: standpunt" } },
];

// Een antwoord dat twee artikelen noemt, met de bronnen in de canonieke vorm van graph-qa.
const berichtenTwee = [
  { rol: "user", tekst: "Hoe verhouden artikel 9 en 10 zich?", denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" },
  { rol: "assistant", tekst: "Artikel 9 lid 2 verwijst naar artikel 10, dat uitstel regelt.", denk: "",
    bronnen: [
      { label: "Artikel 9, lid 2", uri: L2, bron_iri: L2, jci: "jci1.3:c:BWBR0004770&artikel=9&lid=2", bwb_id: "BWBR0004770", soort: "lid", regeling: "Invorderingswet 1990" },
      { label: "Artikel 10", uri: A10, bron_iri: A10, bwb_id: "BWBR0004770", soort: "artikel", regeling: "Invorderingswet 1990" },
      { label: "Invorderingswet 1990", uri: LAW, bron_iri: LAW, bwb_id: "BWBR0004770", soort: "regeling", regeling: "Invorderingswet 1990" }],
    annotatie_slug: "", annotatie_titel: "" },
];

// Een overzichtsantwoord: de duiding van Lex plus het overzicht uit de graaf (graph-qa
// `agent/overzicht.py`), zoals het in het bericht bewaard wordt.
const berichtenOverzicht = [
  { rol: "user", tekst: "Welke artikelen gaan over invordering?", denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" },
  { rol: "assistant", tekst: "De invordering staat vooral in de Invorderingswet 1990.", denk: "",
    overzicht: {
      gevraagd: "invordering", onderwerp_opbouw: "invordering", onderwerp_tekst: "invordering", scope: [], volledig: true,
      definities: [], trefwoorden: [],
      regelingen: [{ bwb_id: "BWBR0004770", citeertitel: "Invorderingswet 1990", soort: "wet",
        delen: [{ iri: HII, soort: "Hoofdstuk", label: "Hoofdstuk II – Invordering in eerste aanleg", jci: "",
          bepalingen: [{ iri: ART, nummer: "9", label: "Artikel 9" }, { iri: A10, nummer: "10", label: "Artikel 10" }], subdelen: [] },
          { iri: HV, soort: "Hoofdstuk", label: "Hoofdstuk V – Invorderingsrente", jci: "",
            bepalingen: [{ iri: A28, nummer: "28", label: "Artikel 28" }], subdelen: [] }],
        ook_genoemd: [{ iri: `${LAW}:artikel:4`, nummer: "4", label: "Artikel 4", in_deel: { iri: `${LAW}:hoofdstuk:I`, label: "Hoofdstuk I – Algemene bepalingen" } }] }],
    },
    bronnen: [
      { label: "Hoofdstuk II – Invordering in eerste aanleg", uri: HII, bron_iri: HII, bwb_id: "BWBR0004770", soort: "hoofdstuk", regeling: "Invorderingswet 1990" },
      { label: "Artikel 4", uri: `${LAW}:artikel:4`, bron_iri: `${LAW}:artikel:4`, bwb_id: "BWBR0004770", soort: "artikel", regeling: "Invorderingswet 1990" }],
    annotatie_slug: "", annotatie_titel: "" },
];

// Een overzicht met de grens van 30 delen (`MAX_OVERZICHT_DOELEN`): de twee hoofdstukken van de Iw en 28
// hoofdstukken uit de proefregelingen van de kennisgraaf hieronder.
const PROEFDELEN = Array.from({ length: 28 }, (_, i) => `urn:bwb:BWBR90000${1 + Math.floor(i / 8)}0:hoofdstuk:${1 + (i % 8)}`);
const berichtenOverzicht30 = [
  { rol: "user", tekst: "Welke delen gaan over termijnen?", denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" },
  { rol: "assistant", tekst: "Termijnen staan op veel plaatsen.", denk: "",
    overzicht: { ...berichtenOverzicht[1].overzicht, gevraagd: "termijnen",
      regelingen: [berichtenOverzicht[1].overzicht.regelingen[0], { bwb_id: "BWBR9000010", citeertitel: "Proefregelingen", soort: "wet",
        delen: PROEFDELEN.map((iri) => ({ iri, soort: "Hoofdstuk", label: `Hoofdstuk ${iri.split(":").at(-1)}`, jci: "", bepalingen: [], subdelen: [] })),
        ook_genoemd: [] }] },
    bronnen: [], annotatie_slug: "", annotatie_titel: "" },
];

/** De hele kennisgraaf (`/graaf`) op echte schaal: de Invorderingswet van de fixtures (zodat de focus van
 *  een overzicht erin valt) plus gegenereerde regelingen tot ~6.500 knopen en ~2.000 verwijzingen.
 *  Deterministisch (vaste reeks), één keer opgebouwd. */
let kennisgraafCache;
function kennisgraaf() {
  if (kennisgraafCache) return kennisgraafCache;
  let t = 7;
  const r = () => (t = (Math.imul(t, 1103515245) + 12345) >>> 0) / 4294967296;
  const knopen = [], relaties = [], bepalingen = [];
  const voeg = (k) => knopen.push(k);
  for (const k of [...samenhang(ART).knopen, ...samenhang(HII).knopen, ...samenhang(HV).knopen, ...samenhang(A10).knopen]) {
    if (!knopen.some((x) => x.id === k.id) && k.soort !== "markering" && k.soort !== "klasse" && !k.rand) voeg({ ...k, tekst: "" });
  }
  for (const [a, b] of [[LAW, HII], [LAW, HV], [HII, ART], [HII, A10], [HV, A28], [ART, L1], [ART, L2], [A10, A10L1]]) relaties.push(rel(a, b, "bevat", "structuur"));
  voeg(knoop(`${LAW}:hoofdstuk:I`, "deel", { label: "Hoofdstuk I" })); relaties.push(rel(LAW, `${LAW}:hoofdstuk:I`, "bevat", "structuur"));
  voeg(knoop(`${LAW}:artikel:4`, "artikel", { label: "Artikel 4", artikel: "4" })); relaties.push(rel(`${LAW}:hoofdstuk:I`, `${LAW}:artikel:4`, "bevat", "structuur"));
  for (let g = 1; g <= 6; g++) {
    const bwb = `BWBR90000${g}0`, wortel = `urn:bwb:${bwb}`;
    voeg(knoop(wortel, "regeling", { label: `Proefregeling ${g}`, bwb_id: bwb }));
    for (let h = 1; h <= 8; h++) {
      const hid = `${wortel}:hoofdstuk:${h}`;
      voeg(knoop(hid, "deel", { label: `Hoofdstuk ${h}`, bwb_id: bwb })); relaties.push(rel(wortel, hid, "bevat", "structuur"));
      for (let a = 1; a <= 44; a++) {
        const nr = `${h}.${a}`, aid = `${wortel}:artikel:${nr}`;
        voeg(knoop(aid, "artikel", { label: `Artikel ${nr}`, artikel: nr, bwb_id: bwb })); relaties.push(rel(hid, aid, "bevat", "structuur"));
        bepalingen.push(aid);
        for (let l = 1; l <= 2; l++) {
          const lid = `${aid}:lid:${l}`;
          voeg(knoop(lid, "lid", { label: `Lid ${l}`, artikel: nr, lid: String(l), bwb_id: bwb })); relaties.push(rel(aid, lid, "bevat", "structuur"));
        }
      }
    }
  }
  for (let i = 0; i < 2000; i++) {
    const a = bepalingen[Math.floor(r() * bepalingen.length)], b = bepalingen[Math.floor(r() * bepalingen.length)];
    if (a !== b) relaties.push(rel(a, b, "verwijst_naar", "verwijzingen", "artikel"));
  }
  kennisgraafCache = { schema_versie: 1, versie: "proef", regelingen: [], knopen, relaties };
  return kennisgraafCache;
}

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true,
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });

async function nieuwePagina({ width = 1440, height = 1000, webgl = true } = {}) {
  const page = await browser.newPage({ viewport: { width, height }, acceptDownloads: true });
  const log = { errors: [], console: [], samenhang: [], samenhangMeer: [], keten: [], mutaties: [], graaf: [], graafAnnotaties: [] };
  page.on("pageerror", (e) => log.errors.push(e.message));
  // React meldt in dev dat de CSP geen eval toestaat; in productie gebruikt React geen eval.
  page.on("console", (m) => { if (m.type() === "error" && !/React will never use eval\(\) in production/.test(m.text())) log.console.push(m.text()); });
  await page.context().addCookies(await sessieCookies(base));
  await page.addInitScript((webgl) => {
    localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true }));
    if (!webgl) {
      const orig = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (type, ...rest) { return /webgl/.test(type) ? null : orig.call(this, type, ...rest); };
    }
  }, webgl);
  await page.route("**/api/**", async (route) => {
    const req = route.request(), url = new URL(req.url());
    if (url.pathname.startsWith("/api/auth/")) return route.continue();
    if (req.method() !== "GET") { log.mutaties.push(`${req.method()} ${url.pathname}`); bijgewerkt = true; }
    if (url.pathname.endsWith("/v2/capabilities")) return route.fulfill({ json: { schema_versie: 2, bronnodes_actief: true, samenhang: true } });
    if (url.pathname.endsWith("/v2/samenhang")) { log.samenhang.push(url.searchParams.get("bron_iri")); return route.fulfill({ json: samenhangNu(url.searchParams.get("bron_iri")) }); }
    if (url.pathname.endsWith("/v2/samenhang/antwoord")) {
      const iris = url.searchParams.getAll("bron_iri");
      log.keten.push(iris);
      if (echteKetting) return route.fulfill({ json: ketenVan(iris) });
      // De bediening hieronder (zoeken, kiezen, bijladen) is dezelfde als op een hele samenhang. Die route
      // geeft het hele artikel terug, zodat die scenario's dezelfde kaart houden; de ketting zelf staat in 0.
      (iris.length > 1 ? log.samenhangMeer.push(iris) : log.samenhang.push(iris[0]));
      const delen = iris.map(samenhangNu);
      return route.fulfill({ json: { ...delen[0], knopen: [...new Map(delen.flatMap((d) => d.knopen).map((k) => [k.id, k])).values()], relaties: delen.flatMap((d) => d.relaties) } });
    }
    if (url.pathname.endsWith("/v2/samenhang/meer")) {
      const iris = url.searchParams.getAll("bron_iri");
      log.samenhangMeer.push(iris);
      // Zoals de api (`MAX_SAMENHANG_MEER`): meer dan 30 doelen weigert het hele verzoek.
      if (iris.length > 30) return route.fulfill({ status: 422, json: { detail: "Hoogstens 30 doelen per verzoek." } });
      return route.fulfill({ json: { resultaten: iris.map(samenhangNu), fouten: [] } });
    }
    if (url.pathname.endsWith("/v2/graaf")) {
      // Twee delen (`lib/graaf/data.ts`): de wettekst is de lading die telt, de annotaties zijn klein en komen bij elke
      // verversing opnieuw. De fixture draagt alles in de wettekst.
      if (url.searchParams.get("deel") === "annotaties") {
        log.graafAnnotaties.push(url.search);
        return route.fulfill({ json: { schema_versie: 1, versie: kennisgraaf().versie, knopen: [], relaties: [], relaties_weggelaten: 0 } });
      }
      log.graaf.push(url.search);
      return route.fulfill({ json: kennisgraaf() });
    }
    if (url.pathname.endsWith("/v2/knoop")) return route.fulfill({ json: knoopInfo(url.searchParams.get("bron_iri")) });
    if (url.pathname.endsWith("/v2/weergave")) return route.fulfill({ json: weergave(url.searchParams.get("bron_iri")) });
    if (url.pathname.endsWith("/v2/elementen/e1")) return route.fulfill({ json: { element: weergave(ART).elementen[0] } });
    if (url.pathname.endsWith("/v2/elementen/e1/graaf")) return route.fulfill({ json: { element_id: "e1", laag_id: "laag1",
      turtle: "<urn:jas:element:e1> a <urn:jas-ns:Markering> .",
      graafcontrole: { laag_id: "laag1", revisie: 1, status: "achterstand", afwijkingen: [], shacl: null } } });
    if (url.pathname === "/api/gesprekken/g1") return route.fulfill({ json: { id: "g1", user_id: "browser-test", titel: "Samenhang", berichten } });
    if (url.pathname === "/api/gesprekken/g2") return route.fulfill({ json: { id: "g2", user_id: "browser-test", titel: "Twee artikelen", berichten: berichtenTwee } });
    if (url.pathname === "/api/gesprekken/g3") return route.fulfill({ json: { id: "g3", user_id: "browser-test", titel: "Overzicht", berichten: berichtenOverzicht } });
    if (url.pathname === "/api/gesprekken/g5") return route.fulfill({ json: { id: "g5", user_id: "browser-test", titel: "Pad", berichten: berichtenPad } });
    if (url.pathname === "/api/gesprekken/g4") return route.fulfill({ json: { id: "g4", user_id: "browser-test", titel: "Dertig delen", berichten: berichtenOverzicht30 } });
    if (url.pathname === "/api/gesprekken") return route.fulfill({ json: [{ id: "g1", titel: "Samenhang", aantal_berichten: 2 }] });
    if (url.pathname.includes("/actief")) return route.fulfill({ status: 404, json: {} });
    if (url.pathname.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
    if (url.pathname.includes("/verklaringen")) return route.fulfill({ json: {
      besluit: { regel: { naam: "vaste regel", uitleg: "" } }, regels: { "jas.subject.actor": { naam: "Handelende partij", uitleg: "" } } } });
    return route.fulfill({ status: 200, json: [] });
  });
  return { page, log };
}

const detail = (page) => page.getByTestId("graaf-detail");
const graaf = (page) => page.getByTestId("samenhang-graaf");
const zoekveld = (page) => page.getByRole("combobox", { name: "Zoek in de graaf" });
const gekozen = (page) => graaf(page).getAttribute("data-selectie");
/** Kies een knoop via het zoekveld (ook als een laag hem verbergt). */
async function zoekEnKies(page, vraag, id) {
  await zoekveld(page).fill(vraag);
  const optie = page.locator(`[role="option"][data-knoop-id="${id}"]`);
  for (let i = 0; i < 3; i++) {
    try { await optie.click({ timeout: 5000 }); return; } catch { await zoekveld(page).click(); }
  }
  await optie.click();
}
/** Wat de zoeklijst over een knoop zegt: bestaat hij, en verbergt een laag hem? */
async function zoekStand(page, vraag, id) {
  await zoekveld(page).fill(vraag);
  const optie = page.locator(`[role="option"][data-knoop-id="${id}"]`);
  const er = await optie.count() > 0 || await optie.waitFor({ timeout: 1500 }).then(() => true, () => false);
  const tekst = er ? await optie.innerText() : "";
  await zoekveld(page).fill("");
  return { er, verborgen: /laag staat uit/.test(tekst) };
}
async function detailsOpen(page) {
  const knop = page.getByRole("button", { name: "Details tonen" });
  if (await knop.count()) await knop.click();
}
/** Een klik zoals een trackpad of een snelle muis hem geeft: een paar pixels trilling tussen indrukken
 *  en loslaten. Sigma telt bewegingen in plaats van afstand en zag zo'n klik als slepen. */
async function trilKlik(page, x, y) {
  await page.mouse.move(x, y);
  await page.mouse.down();
  for (const [dx, dy] of [[1, 0], [1, 1], [0, 1], [-1, 1], [0, 0]]) await page.mouse.move(x + dx, y + dy);
  await page.mouse.up();
}
/** De samenhang onder een antwoord (ontdubbelen PR 3): de kaart van de bepaling opent haar als tab, en de graaf is de
 *  tab Graaf van dat venster – er is geen tweede kaart voor de graaf. Met `beoordelen` eerst de annotatielaag aan. */
async function openGraaf(page, { beoordelen = false } = {}) {
  await page.locator("[data-bepaling-chip]").first().click();
  await page.locator('[data-context-paneel="bron"]').waitFor();
  if (beoordelen) {
    await page.locator('[data-context-paneel="bron"] [data-beoordelen]').click();
    await page.locator("[data-artefact]").waitFor();
  }
  await page.getByRole("tab", { name: "Graaf", exact: true }).click();
}
/** Een overzicht heeft één kaartje; zijn graaf is de tab Graaf van het overzicht. */
async function openOverzichtGraaf(page) {
  await page.getByTestId("overzicht-kaartje").click();
  await page.locator('[data-context-paneel="overzicht"]').waitFor();
  await page.getByRole("tab", { name: "Graaf", exact: true }).click();
}
async function wachtGereed(page) {
  await page.locator('[data-testid="samenhang-graaf"][data-gereed="true"]').waitFor({ timeout: 30000 });
  await page.getByTestId("graaf-tekenaar").waitFor();
}

// 0. De ketting bij een antwoord: geen broers, wel de weg vanaf de regeling, het begrip uit de wet met zijn definitie.
{
  bijgewerkt = false;
  echteKetting = true;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g1`);
  await page.locator("[data-bepaling-chip]").first().waitFor();
  assert.equal(await page.locator("[data-samenhang-chip]").count(), 0, "geen tweede kaart voor de graaf");
  await openGraaf(page);
  await graaf(page).waitFor();
  await wachtGereed(page);
  assert.deepEqual(log.keten, [[L2]], "de kaart vraagt de ketting van de diepste bepaling");
  assert.deepEqual(log.samenhang, [], "niet het hele artikel");
  const aantal = Number(await page.getByTestId("graaf-tekenaar").getAttribute("data-knopen"));
  assert.ok(aantal < 8, `de ketting toont minder dan het hele artikel (${aantal})`);
  assert.equal((await zoekStand(page, "lid 1", L1)).er, false, "geen broer van het doel");
  assert.match(await page.getByTestId("graaf-keten-zin").innerText(), /Je ziet de weg van Invorderingswet 1990 naar Artikel 9, lid 2, met 0 markeringen, 1 begrip en 0 verwijzingen\. De rest van de regeling staat er niet bij\./);
  await page.screenshot({ path: `${shots}/0a-ketting.png` });
  await zoekEnKies(page, "aanslag", "term:BWBR0004770:aanslag");
  const wet = page.getByTestId("graaf-wetbegrip");
  assert.match(await wet.innerText(), /Wettelijk begrip[\s\S]*In deze wet wordt verstaan onder:[\s\S]*aanslag: de aanslag;[\s\S]*Artikel 2, lid 1, onderdeel m[\s\S]*geldt in de hele regeling/);
  await page.screenshot({ path: `${shots}/0b-begrip.png` });
  await wet.getByRole("button", { name: "Artikel 2, lid 1, onderdeel m" }).click();
  assert.equal(await gekozen(page), DEF, "de vindplaats kiest de definitiebepaling");
  await page.getByRole("button", { name: "Selectie opheffen" }).click();
  // Los daarvan: het hele artikel erbij. De ketting blijft licht, de rest staat gedimd.
  await page.getByTestId("graaf-heel-artikel").click();
  for (let i = 0; i < 40 && !(await zoekStand(page, "lid 1", L1)).er; i++) await page.waitForTimeout(150);
  assert.ok((await zoekStand(page, "lid 1", L1)).er, "het hele artikel staat erbij");
  assert.deepEqual(log.samenhang, [ART], "het hele artikel komt uit /samenhang");
  await page.getByTestId("graaf-heel-artikel").waitFor({ state: "detached" });
  await page.screenshot({ path: `${shots}/0c-heel-artikel.png` });
  assert.deepEqual(log.errors, [], "geen fouten");
  await page.close();
  echteKetting = false;
}

// 0b. De bepaling in het bronvenster heeft zelf Tekst | Graaf (ontdubbelen PR 1): geen losse knop *Samenhang* in de kop,
// de graaf is een weergave van het venster. *Bekijk in de tekst* gaat terug met de markering gekozen; Escape pelt af.
{
  bijgewerkt = false;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g1`);
  await page.getByRole("button", { name: "Artikel 9 lid 2", exact: true }).click();
  await page.getByTestId("bronkaart").getByRole("button", { name: "Openen", exact: true }).click();
  const venster = page.locator('[data-context-paneel="bron"]');
  await venster.locator("[data-bronvenster]").waitFor();
  assert.equal(await venster.locator("[data-bron-samenhang]").count(), 0, "geen losse samenhangknop in de kop");
  assert.equal(await venster.getByRole("tab", { name: "Tekst", exact: true }).getAttribute("aria-selected"), "true");
  await venster.getByRole("tab", { name: "Graaf", exact: true }).click();
  await wachtGereed(page);
  assert.equal(await venster.locator("[data-bronvenster]").isVisible(), false, "de tekst staat weg op de graaf");
  assert.ok(log.keten.length >= 1, "de graaf van de bepaling is de ketting");
  // Geen schakelaar naar de hele kennisgraaf: die toont alleen `/graaf` (besluit gebruiker 9 dec 2026).
  assert.equal(await page.getByRole("group", { name: "Wat de graaf toont" }).count(), 0, "geen schakelaar");
  // Een knoop van deze bepaling: *Bekijk in de tekst* gaat terug naar de tekst, op die plek.
  await zoekEnKies(page, "lid 2", L2);
  await detailsOpen(page);
  await page.getByRole("button", { name: "Bekijk in de tekst" }).click();
  assert.equal(await venster.getByRole("tab", { name: "Tekst", exact: true }).getAttribute("aria-selected"), "true");
  await venster.locator(`[data-bronvenster] [data-segment="${L2}"]`).waitFor();
  await venster.getByRole("tab", { name: "Graaf", exact: true }).click();
  await wachtGereed(page);
  // Een markering op een ander lid: *Open in het paneel* opent die bepaling als eigen tab, op de graaf.
  await zoekEnKies(page, "ontvanger", "element:e1");
  await detailsOpen(page);
  await page.getByRole("button", { name: "Open in het paneel" }).click();
  for (let i = 0; i < 40 && await page.locator("[data-paneel-tab]").count() < 2; i++) await page.waitForTimeout(100);
  assert.equal(await page.locator("[data-paneel-tab]").count(), 2, "de andere bepaling is een eigen tab");
  await wachtGereed(page);
  assert.equal(await page.locator('[data-context-paneel="bron"]').getByRole("tab", { name: "Graaf", exact: true }).getAttribute("aria-selected"), "true");
  await page.screenshot({ path: `${shots}/0d-bronvenster-graaf.png` });
  // Escape: eerst de keuze, dan verbergt het paneel (de tab blijft).
  await zoekEnKies(page, "lid 1", L1);
  await page.keyboard.press("Escape");
  assert.equal(await gekozen(page), "", "Escape heft eerst de keuze op");
  assert.equal(await venster.isVisible(), true, "het paneel staat er nog");
  await page.keyboard.press("Escape");
  await page.locator("[data-paneel-ingeklapt]").waitFor();
  assert.deepEqual(log.errors, [], "geen fouten");
  await page.close();
}

// 1. Breed scherm: chatknop opent het paneel op de graaf; sigma tekent, de hint staat er.
{
  bijgewerkt = false;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g1`);
  // Citatie-chip: "Artikel 9 lid 2" hoort bij de bron van de beurt en opent een bronkaart;
  // "artikel 10" heeft geen bron en blijft gewone tekst.
  await page.getByRole("button", { name: "Artikel 9 lid 2", exact: true }).click();
  await page.getByTestId("bronkaart").getByText("Artikel 9, lid 2", { exact: true }).waitFor();
  // Het bronvenster (PR 4): de kaart opent de bepaling als tab; de samenhang is één chip onder het antwoord.
  await page.getByTestId("bronkaart").getByRole("button", { name: "Openen", exact: true }).waitFor();
  assert.equal(await page.getByTestId("bronkaart").getByRole("button", { name: "Bekijk in de graaf" }).count(), 0);
  await page.screenshot({ path: `${shots}/0-bronkaart.png` });
  assert.equal(await page.getByRole("button", { name: "artikel 10", exact: true }).count(), 0);
  await page.keyboard.press("Escape");
  await page.getByTestId("bronkaart").waitFor({ state: "detached" });
  await openGraaf(page, { beoordelen: true });
  await graaf(page).waitFor();
  assert.deepEqual([...new Set(log.samenhang)], [L2], "de graaf vraagt de samenhang van de geciteerde bepaling");
  assert.equal(await page.getByRole("tab", { name: "Graaf", exact: true }).getAttribute("aria-selected"), "true");
  await wachtGereed(page);
  assert.equal(await page.getByTestId("graaf-tekenaar").getAttribute("data-knopen"), "8");
  assert.match(await page.getByTestId("graaf-telling").innerText(), /1 regeling · 3 bepalingen · 1 markering · 3 verwijzingen/);
  // Geen beginkeuze: het begin is de focus – lid 2 met wat erop ligt en waarnaar het verwijst.
  assert.equal(await gekozen(page), "", "het begin is de focus, geen keuze");
  assert.match(await page.getByTestId("graaf-focus").innerText(), /Nadruk op wat het antwoord noemt \(1 deel of bepaling/);
  assert.match(await detail(page).innerText(), /Dit antwoord[\s\S]*Artikel 9, lid 2/i);
  await page.getByTestId("graaf-hint").waitFor();
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${shots}/1-graaf.png` });

  // 2. Zoeken kiest een knoop; de inspector toont meteen de wettekst en de relaties per soort; de hint
  // verdwijnt.
  await zoekEnKies(page, "lid 2", L2);
  await page.getByTestId("graaf-hint").waitFor({ state: "detached" });
  assert.match(await detail(page).innerText(), /Artikel 9, lid 2[\s\S]*In afwijking van het eerste lid[\s\S]*Verwijst naar/);
  // De lijn naar artikel 10 is alleen uit de tekst herkend: dat staat bij de regel, met een badge.
  await detail(page).getByTestId("graaf-verwijzing").first().waitFor();
  assert.match(await detail(page).getByTestId("graaf-verwijzing").first().innerText(), /uit de tekst herkend · artikel[\s\S]*lage betrouwbaarheid/);

  // 3. Een randbepaling kies je vanuit de inspector; de hoofdactie laadt haar erbij (één keer).
  await detail(page).getByRole("button", { name: /^Artikel 10\b/ }).click();
  await page.getByRole("button", { name: "In de graaf laden" }).click();
  for (let i = 0; i < 40 && !(await zoekStand(page, "lid 1", A10L1)).er; i++) await page.waitForTimeout(150);
  assert.ok((await zoekStand(page, "lid 1", A10L1)).er, "het bijgeladen artikel staat in de graaf");
  assert.deepEqual([...new Set(log.samenhang)], [L2, A10], "laden haalt het doelartikel op");
  assert.equal(log.samenhang.filter((i) => i === A10).length, 1, "één keer bijladen per klik");

  // 4. Een niet-geïmporteerde bepaling: vindbaar, zonder hoofdactie.
  await zoekEnKies(page, "awb", STUB);
  assert.match(await detail(page).innerText(), /niet in de kennisgraaf/);
  assert.equal(await page.getByRole("button", { name: "In de graaf laden" }).count(), 0, "extern is niet te laden");

  // 5. Klikken in de graaf: een knoop kiezen, de achtergrond heft de keuze op.
  await zoekEnKies(page, "lid 1", L1);
  await page.getByRole("button", { name: "Centreren" }).click();
  await page.waitForTimeout(700);
  await page.getByRole("button", { name: "Selectie opheffen" }).click();
  assert.equal(await gekozen(page), "");
  const doek = await page.getByTestId("graaf-tekenaar").boundingBox();
  // De hover noemt de volledige naam, niet het kaartlabel "Lid 1".
  await page.mouse.move(doek.x + doek.width / 2, doek.y + doek.height / 2);
  for (let i = 0; i < 20 && !(await page.getByTestId("graaf-tekenaar").getAttribute("data-hover-naam")); i++) await page.waitForTimeout(100);
  assert.equal(await page.getByTestId("graaf-tekenaar").getAttribute("data-hover-naam"), "Artikel 9, lid 1");
  // Een klik op het label telt als een klik op de knoop (`nodeLabelEvents: "extend"`): de hover toont
  // het label rechts van de knoop.
  await trilKlik(page, doek.x + doek.width / 2 + 40, doek.y + doek.height / 2);
  for (let i = 0; i < 20 && (await gekozen(page)) !== L1; i++) await page.waitForTimeout(100);
  assert.equal(await gekozen(page), L1, `een klik op het label kiest de knoop (${await gekozen(page)})`);
  await page.getByRole("button", { name: "Selectie opheffen" }).click();
  assert.equal(await gekozen(page), "");
  await page.mouse.move(doek.x + doek.width / 2, doek.y + doek.height / 2);
  await page.waitForTimeout(500);
  await trilKlik(page, doek.x + doek.width / 2, doek.y + doek.height / 2);
  for (let i = 0; i < 20 && (await gekozen(page)) !== L1; i++) await page.waitForTimeout(100);
  assert.equal(await gekozen(page), L1, `een klik met wat trilling op de knoop kiest hem (${await gekozen(page)})`);
  await page.screenshot({ path: `${shots}/1b-keuze.png` });
  // Twee klikken binnen sigma's dubbelklikvenster tellen als dubbelklik (zoomen), niet als twee klikken.
  await page.waitForTimeout(500);
  // Slepen is geen klik: de keuze blijft staan.
  await page.mouse.move(doek.x + 8, doek.y + doek.height / 2);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(doek.x + 8 + i * 5, doek.y + doek.height / 2);
  await page.mouse.up();
  await page.waitForTimeout(400);
  assert.equal(await gekozen(page), L1, "slepen kiest niets en heft niets op");
  await page.waitForTimeout(400);
  await trilKlik(page, doek.x + 8, doek.y + doek.height / 2);
  for (let i = 0; i < 20 && (await gekozen(page)) !== ""; i++) await page.waitForTimeout(100);
  assert.equal(await gekozen(page), "", "een klik met wat trilling op de achtergrond heft de keuze op");
  assert.match(await detail(page).innerText(), /Dit antwoord/i, "en brengt het begin terug");
  // "Terug naar het antwoord" staat er zolang er een keuze is, en brengt het begin terug.
  assert.equal(await page.getByTestId("graaf-terug").count(), 0);
  await zoekEnKies(page, "lid 1", L1);
  await page.getByTestId("graaf-terug").click();
  assert.equal(await gekozen(page), "", "terug naar het antwoord heft de keuze op");
  assert.equal(await page.getByTestId("graaf-terug").count(), 0);

  // 6. Markering: alles staat meteen in de inspector – de span in zijn lid, de toelichting en het
  // waarom – zonder naar de tekst te gaan; "Beoordeel in de tekst" wisselt met dezelfde keuze.
  await zoekEnKies(page, "ontvanger", "element:e1");
  assert.match(await detail(page).innerText(), /Rechtssubject/);
  await detail(page).getByText("Voert de invordering uit", { exact: false }).waitFor();
  assert.equal(await detail(page).locator('mark[data-element="e1"]').innerText(), "ontvanger", "de span staat op zijn anker");
  assert.match(await detail(page).getByTestId("graaf-knooptekst").innerText(), /De ontvanger vordert de belastingaanslag in\./);
  await detail(page).getByText("Handelende partij", { exact: true }).waitFor();
  await detail(page).getByText("vaste regel", { exact: true }).waitFor();
  await page.screenshot({ path: `${shots}/1c-markering.png` });
  await detail(page).getByText("Technisch detail", { exact: true }).click();
  await detail(page).getByText("Nog niet overal bijgewerkt", { exact: false }).waitFor();
  assert.equal(await page.getByRole("tab", { name: "Tekst", exact: true }).getAttribute("aria-selected"), "false", "je blijft in de graaf");
  // Het paneel toont lid 2; e1 staat op lid 1. Naar de tekst springen zou niets tonen: dan opent het
  // paneel op lid 1 in plaats daarvan.
  assert.equal(await page.getByRole("button", { name: "Beoordeel in de tekst" }).count(), 0, "e1 staat niet in de tekst van het paneel");
  await page.getByRole("button", { name: "Open in het paneel" }).waitFor();
  await page.getByRole("tab", { name: "Tekst", exact: true }).click();
  await page.locator("[data-artefact]").waitFor();
  // De annotatie tekent dezelfde wettekst als het leesvenster, met de markeerlaag (ontdubbelen PR 4).
  await page.locator('[data-artefact] [data-testid="wettekst-markeerlaag"]').waitFor();
  await page.screenshot({ path: `${shots}/1d-annotatie-tekst.png` });
  await page.getByRole("tab", { name: "Graaf", exact: true }).click();
  assert.match(await detail(page).innerText(), /ontvanger/, "keuze blijft na terugkeren");

  // 6b. Een JAS-klasse kiezen vanuit de inspector.
  await detailsOpen(page);
  await detail(page).getByRole("button", { name: "Rechtssubject", exact: true }).click();
  assert.match(await detail(page).innerText(), /JAS-klasse[\s\S]*Rechtssubject[\s\S]*Markeringen[\s\S]*ontvanger/i);

  // 7. ✕ heft de keuze op: de inspector zegt wat er geladen is en hoe kiezen werkt.
  await page.getByRole("button", { name: "Selectie opheffen" }).click();
  assert.match(await detail(page).innerText(), /bepalingen[\s\S]*Klik een knoop/);

  // 7a. Artikel 9: de inspector toont de tekst van álle leden, niet alleen het lid van het paneel.
  await zoekEnKies(page, "artikel 9", ART);
  await detail(page).getByTestId("graaf-knooptekst").waitFor();
  assert.match(await detail(page).getByTestId("graaf-knooptekst").innerText(), /De ontvanger vordert[\s\S]*In afwijking van het eerste lid/);
  // Uit de kennisgraaf: geldigheid in gewone woorden, "genoemd in" kiest wat op de kaart staat en linkt
  // de rest, en het ruwe vangnet telt alle triples.
  const feiten = detail(page).getByTestId("graaf-feiten");
  await feiten.waitFor();
  assert.match(await feiten.innerText(), /Geldigheid[\s\S]*In werking[\s\S]*1 juli 2026[\s\S]*Genoemd in/);
  // Een lange waarde zonder spaties (een JCI) breekt af in plaats van uit de inspector te lopen.
  const breedte = await feiten.evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
  assert.ok(breedte.scroll <= breedte.client + 1, `niets loopt uit beeld (${breedte.scroll} > ${breedte.client})`);
  assert.equal(await feiten.getByRole("link", { name: "Algemene wet inzake rijksbelastingen" }).getAttribute("href"), "https://wetten.overheid.nl/BWBR0002320");
  assert.match(await feiten.getByTestId("graaf-ruw").textContent(), /Alle eigenschappen uit de graaf \(3\)/);
  await page.screenshot({ path: `${shots}/7a-kennisgraaf-feiten.png` });
  await feiten.getByRole("button", { name: "Artikel 10" }).click();
  assert.equal(await gekozen(page), A10, "een knoop uit 'genoemd in' die op de kaart staat, kies je in de graaf");
  await page.getByRole("button", { name: "Selectie opheffen" }).click();

  // 7b. Een markering in de wettekst van de inspector aanklikken kiest haar in de graaf.
  await zoekEnKies(page, "lid 1", L1);
  await detail(page).locator('mark[data-element="e1"]').click();
  assert.equal(await gekozen(page), "element:e1", "de span kiest de markering");
  await page.getByRole("button", { name: "Selectie opheffen" }).click();

  // 8. Vergroten; Escape van binnen naar buiten: keuze op, dan verkleinen.
  await zoekEnKies(page, "lid 1", L1);
  await page.locator("[data-kop-gereedschap]").getByRole("button", { name: "Vergroten" }).click();
  assert.equal(await graaf(page).getAttribute("data-vergroot"), "true");
  await wachtGereed(page);
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${shots}/2-vergroot.png` });
  await page.keyboard.press("Escape");
  assert.match(await detail(page).innerText(), /Klik een knoop/, "eerste Escape heft de keuze op");
  assert.equal(await graaf(page).getAttribute("data-vergroot"), "true");
  await page.keyboard.press("Escape");
  assert.equal(await graaf(page).getAttribute("data-vergroot"), "false");

  // 8a. In de smalle zijkolom van de vergrote graaf loopt geen label over zijn waarde.
  await page.locator("[data-kop-gereedschap]").getByRole("button", { name: "Vergroten" }).click();
  await wachtGereed(page);
  await zoekEnKies(page, "artikel 9", ART);
  await detail(page).getByTestId("graaf-feiten").waitFor();
  const overloop = await detail(page).getByTestId("graaf-feiten").evaluate((el) =>
    [...el.querySelectorAll("dt:not(.sr-only), dd")].filter((x) => x.scrollWidth > x.clientWidth + 1).map((x) => x.textContent));
  assert.deepEqual(overloop, [], `geen label of waarde loopt uit zijn vak: ${JSON.stringify(overloop)}`);
  await page.screenshot({ path: `${shots}/8a-feiten-vergroot.png` });
  // Het muiswiel boven de inspector scrolt hem (er is één scrollvak; een tweede eromheen slikte het wiel).
  await page.setViewportSize({ width: 1440, height: 560 });
  await page.waitForTimeout(400);
  const vak = await detail(page).boundingBox();
  await page.mouse.move(vak.x + vak.width / 2, vak.y + Math.min(vak.height / 2, 200));
  await page.mouse.wheel(0, 400);
  await page.waitForTimeout(500);
  const gescrold = await detail(page).evaluate((el) => Math.max(...[el, ...el.querySelectorAll("*")].map((k) => k.scrollTop)));
  assert.ok(gescrold > 0, "het muiswiel scrolt de inspector");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.waitForTimeout(300);

  // De zijbalk is breder dan vroeger (320 px), en in te klappen tot een strook; de stand blijft.
  const zijbalk = page.getByTestId("graaf-zijbalk"), doekVak = page.getByTestId("graaf-tekenaar");
  const breed = (await zijbalk.boundingBox()).width, doekBreed = (await doekVak.boundingBox()).width;
  assert.ok(breed >= 352, `zijbalk breed genoeg (${breed}px)`);
  await page.getByRole("button", { name: "Zijbalk inklappen" }).click();
  assert.equal(await graaf(page).getAttribute("data-zijbalk"), "in");
  await page.waitForTimeout(400);
  assert.ok((await zijbalk.boundingBox()).width <= 48, "ingeklapt is het een strook");
  assert.ok((await doekVak.boundingBox()).width > doekBreed + 250, "het canvas krijgt de ruimte");
  await page.getByTestId("graaf-zijbalk-keuze").waitFor();
  await page.screenshot({ path: `${shots}/8a-zijbalk-ingeklapt.png` });
  // Onthouden: verkleinen en weer vergroten (de graaf remount) houdt hem ingeklapt.
  await page.locator("[data-kop-gereedschap]").getByRole("button", { name: "Verkleinen" }).click();
  await page.locator("[data-kop-gereedschap]").getByRole("button", { name: "Vergroten" }).click();
  await wachtGereed(page);
  assert.equal(await graaf(page).getAttribute("data-zijbalk"), "in", "de ingeklapte stand blijft");
  await page.getByRole("button", { name: "Zijbalk uitklappen" }).click();
  await page.waitForTimeout(400);
  assert.equal(Math.round((await zijbalk.boundingBox()).width), Math.round(breed), "uitgeklapt weer op breedte");
  await page.locator("[data-kop-gereedschap]").getByRole("button", { name: "Verkleinen" }).click();

  // 8b. Laag Dekking: het lid met een zinsdeel zonder detectortreffer toont dat in de inspector.
  await zoekEnKies(page, "lid 2", L2);
  await detailsOpen(page);
  await detail(page).getByTestId("graaf-dekking").getByText("“geldt artikel 10”").waitFor();
  await page.getByRole("button", { name: "Lagen" }).click();
  const lagen = page.getByRole("group", { name: "Lagen en legenda" });
  await lagen.getByTestId("graaf-legenda").getByText("Gedimd: niet verbonden met je keuze").waitFor();
  await page.screenshot({ path: `${shots}/8b-lagen.png` });
  const dekkingLaag = lagen.getByRole("checkbox", { name: /Dekking/ });
  assert.ok(await dekkingLaag.isChecked(), "de laag Dekking staat standaard aan");
  await dekkingLaag.uncheck();
  assert.equal(await detail(page).getByTestId("graaf-dekking").count(), 0, "laag uit haalt de dekking uit de inspector");
  await dekkingLaag.check();

  // 9. Lagen bepalen wat zichtbaar is; zoeken zegt het, en een keuze daaruit zet de laag weer aan.
  await lagen.getByRole("checkbox", { name: /Annotaties/ }).uncheck();
  assert.ok((await zoekStand(page, "ontvanger", "element:e1")).verborgen, "annotaties uit verbergt markeringen");
  await zoekEnKies(page, "ontvanger", "element:e1");
  if (!(await lagen.count())) await page.getByRole("button", { name: "Lagen" }).click();
  assert.ok(await lagen.getByRole("checkbox", { name: /Annotaties/ }).isChecked(), "kiezen zet de nodige laag aan");
  await lagen.getByLabel("Markeringen", { exact: true }).selectOption("aandacht");
  assert.ok((await zoekStand(page, "ontvanger", "element:e1")).verborgen, "het markeringsfilter verbergt e1");
  assert.ok(!(await zoekStand(page, "lid 1", L1)).verborgen, "structuur blijft staan");
  await lagen.getByLabel("Markeringen", { exact: true }).selectOption("alle");
  assert.ok(!(await zoekStand(page, "ontvanger", "element:e1")).verborgen, "alle brengt e1 terug");
  await page.getByRole("button", { name: "Lagen" }).focus();
  await page.keyboard.press("Escape");
  assert.equal(await lagen.count(), 0, "Escape sluit het lagenpaneel");

  // 10. Beeldknoppen.
  // Terug (pijl: keuze weg, alles in beeld) en Groot bekijken; in- en uitzoomen gaat met het muiswiel (melding gebruiker 24 nov 2026).
  assert.equal(await page.getByRole("button", { name: "Inzoomen" }).count(), 0, "geen knop Inzoomen");
  await page.getByRole("button", { name: "Alles in beeld" }).click();
  // Groot bekijken: alleen de graaf in een venster, zonder export (9 dec 2026).
  await page.getByRole("group", { name: "Beeld" }).getByRole("button", { name: "Groot bekijken" }).click();
  const grootVenster = page.locator("[data-tekening-venster]");
  await grootVenster.getByTestId("graaf-tekenaar").waitFor();
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${shots}/10a-graaf-groot.png` });
  assert.equal(await grootVenster.getByRole("button", { name: "Exporteren" }).count(), 0, "geen export");
  await page.keyboard.press("Escape");
  await grootVenster.waitFor({ state: "detached" });

  // 11. Vraag Lex over een bron zet de bepaling als onderwerp met haar suggesties, zonder iets te versturen (ontdubbelen
  // PR 5: geen voorgevulde vraag meer naast het register).
  await zoekEnKies(page, "lid 1", A10L1);
  await page.getByTestId("graaf-zijbalk").locator('[data-vraag-lex="bepaling"]').click();
  await page.locator('[data-onderwerp="bepaling"]').waitFor();
  assert.equal(await page.locator("textarea").inputValue(), "");
  assert.ok((await page.getByTestId("vraag-suggesties").getByRole("button").allTextContents()).includes("Annoteer dit lid"));
  assert.deepEqual(log.mutaties, [], "de graaf muteert niets");

  // 12. Een annotatiewijziging werkt de graaf bij zonder herladen, en de kaart verschuift niet. Zolang
  // de Tekst-tab openstaat, haalt de graaf niets op; terug op de graaf precies één ronde.
  const voor = log.samenhangMeer.length;
  await page.getByRole("tab", { name: "Tekst", exact: true }).click();
  await page.getByRole("button", { name: /accorderen/i }).first().click();
  await page.waitForTimeout(800);
  assert.equal(log.samenhangMeer.length, voor, "met de graaf onzichtbaar wordt er niets opgehaald");
  await page.getByRole("tab", { name: "Graaf", exact: true }).click();
  for (let i = 0; i < 40 && !(await zoekStand(page, "Rechtsobject", "element:e2")).er; i++) await page.waitForTimeout(250);
  assert.ok((await zoekStand(page, "Rechtsobject", "element:e2")).er, "de nieuwe markering staat in de graaf");
  assert.equal(log.samenhangMeer.length, voor + 1, "terug op de graaf: één verversing");
  assert.deepEqual([...log.samenhangMeer.at(-1)].sort(), [A10, L2].sort(), "alle geladen delen in één verzoek");
  assert.ok((await zoekStand(page, "lid 1", A10L1)).er, "het bijgeladen artikel blijft");
  assert.deepEqual(log.errors, []);
  assert.deepEqual(log.console, [], "geen consolefouten");
  // Het venster op tablet en mobiel (aan het eind: onder de tabletmaat bouwt het paneel opnieuw op).
  // Op elke schermmaat zonder horizontaal scrollen.
  // Wisselt het paneel van vorm (blad onder de tabletmaat), dan bouwt het opnieuw op en is het venster dicht.
  const weerGroot = async () => {
    if (await grootVenster.isVisible()) return;
    await page.getByRole("tab", { name: "Graaf" }).click();
    await page.getByRole("group", { name: "Beeld" }).getByRole("button", { name: "Groot bekijken" }).click();
    await grootVenster.getByTestId("graaf-telling").waitFor();
    await page.waitForTimeout(800);
  };
  for (const [w, h] of [[1440, 1000], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width: w, height: h });
    await page.waitForTimeout(500);
    await weerGroot();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${w}: geen horizontaal scrollen`);
    // Titel en kruisje van het venster staan op één lijn.
    const titelVak = await page.locator("[data-dialoog-kop] h2").boundingBox();
    const kruis = await page.locator("[data-dialoog-kop]").getByRole("button", { name: "Sluiten" }).boundingBox();
    assert.ok(Math.abs((titelVak.y + titelVak.height / 2) - (kruis.y + kruis.height / 2)) <= 2, `${w}: titel en kruisje op één lijn`);
    await page.screenshot({ path: `${shots}/10b-graaf-groot-${w}.png` });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.close();
}

// 13. Een antwoord dat twee artikelen noemt: de knop zegt het, de graaf laadt beide, en een knoop uit
// het tweede artikel opent dát in het paneel.
{
  bijgewerkt = false;
  echteKetting = true;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g2`);
  // Eén ingang per bepaling (ontdubbelen PR 3): de twee genoemde bepalingen zijn kaarten; de bronnenlijst houdt wat geen
  // kaart heeft (de regeling).
  await page.locator("[data-bepaling-chip]").first().waitFor();
  assert.equal(await page.locator("[data-bepaling-chip]").count(), 2, "per genoemde bepaling één kaart");
  await page.getByRole("button", { name: /^Bronnen \(1\)/ }).click();
  assert.match(await page.locator('[data-tour="bronnen"]').innerText(), /^Invorderingswet 1990$/m);
  await openGraaf(page);
  await graaf(page).waitFor();
  await page.getByText("Samenhang van 2 bepalingen").waitFor();
  assert.deepEqual(log.keten.at(-1), [L2, A10], "beide genoemde bepalingen in één verzoek");
  await wachtGereed(page);
  // Elke treffer noemt zijn regeling ("Artikel 10" alleen zegt niets), en de treffer waar je op staat licht op in de graaf.
  await zoekveld(page).fill("Artikel 10");
  const treffer = page.locator(`[role="option"][data-knoop-id="${A10}"]`);
  assert.match(await treffer.innerText(), /Invorderingswet 1990/);
  await treffer.hover();
  await page.waitForFunction((id) => document.querySelector("[data-testid=graaf-tekenaar]")?.dataset.aangewezen === id, A10);
  await page.screenshot({ path: `${shots}/5c-zoeken-aanwijzen.png` });
  await zoekveld(page).press("Escape");
  await page.waitForFunction(() => !document.querySelector("[data-testid=graaf-tekenaar]")?.dataset.aangewezen);
  await zoekEnKies(page, "Artikel 10", A10);
  await page.getByRole("button", { name: "Open in het paneel" }).waitFor();
  await page.screenshot({ path: `${shots}/2b-twee-artikelen.png` });
  assert.deepEqual(log.errors, []);
  assert.deepEqual(log.console, [], "geen consolefouten");
  await page.close();
  echteKetting = false;
}

// 14. Een overzichtsantwoord: het blok toont het overzicht uit het bericht; de graaf laadt de delen uit dát overzicht –
// niet uit de tekst – in één verzoek.
{
  bijgewerkt = false;
  echteKetting = true;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g3`);
  // In het gesprek staat een kaartje; de inhoud staat naast het gesprek. `.thread-rij` heeft
  // content-visibility: auto – eerst in beeld, dan lezen.
  const kaartje = page.getByTestId("overzicht-kaartje");
  await kaartje.scrollIntoViewIfNeeded();
  await kaartje.click();
  const blok = page.getByTestId("overzicht");
  await blok.getByRole("button", { name: "Hoofdstuk II – Invordering in eerste aanleg" }).click();
  await blok.getByRole("button", { name: "art. 10" }).waitFor();
  assert.ok(await blok.getByRole("button", { name: "art. 9" }).isVisible());
  await blok.getByRole("button", { name: /Noemt het onderwerp ook \(1\)/ }).click();
  assert.match(await blok.innerText(), /art\. 4 · in Hoofdstuk I – Algemene bepalingen/);
  assert.equal(await page.getByRole("button", { name: /^Bronnen \(/ }).count(), 0, "geen bronnenlijst bij een overzicht");
  await page.screenshot({ path: `${shots}/2b-overzicht-paneel.png` });
  await page.getByRole("tab", { name: "Graaf", exact: true }).click();
  await graaf(page).waitFor();
  await page.getByRole("heading", { name: /^Samenhang van 2 delen en bepalingen/ }).waitFor();
  assert.deepEqual(log.samenhang, [], "geen los verzoek per deel");
  assert.deepEqual(log.keten.at(-1), [HII, HV], "één verzoek met de delen in overzichtsvolgorde");
  await wachtGereed(page);
  // De tekst van het overzichtvenster is het overzicht, niet de wettekst: een artikel opent als eigen tab.
  await zoekEnKies(page, "Artikel 10", A10);
  await page.getByRole("button", { name: "Open in het paneel" }).waitFor();
  await page.screenshot({ path: `${shots}/2c-overzicht.png` });
  assert.deepEqual(log.errors, []);
  assert.deepEqual(log.console, [], "geen consolefouten");
  await page.close();
  echteKetting = false;
}

// 14b. Een overzicht opent op zijn eigen delen en bepalingen, niet op de hele kennisgraaf: die toont alleen `/graaf`
// (besluit gebruiker 9 dec 2026). Er is geen schakelaar *Hele kennisgraaf*, en de kennisgraaf wordt niet opgehaald.
{
  bijgewerkt = false;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g3`);
  await page.getByTestId("overzicht-kaartje").scrollIntoViewIfNeeded();
  await openOverzichtGraaf(page);
  await page.locator('[data-testid="samenhang-graaf"][data-bereik="antwoord"][data-gereed="true"]').waitFor({ timeout: 60000 });
  await page.getByRole("heading", { name: /^Samenhang van / }).waitFor();
  assert.equal(log.graaf.length, 0, "de hele kennisgraaf wordt niet opgehaald");
  assert.equal(await page.getByRole("group", { name: "Wat de graaf toont" }).count(), 0, "geen schakelaar");
  assert.equal(await page.getByRole("button", { name: "Hele kennisgraaf" }).count(), 0, "geen knop Hele kennisgraaf");
  await page.screenshot({ path: `${shots}/5-overzicht-graaf.png` });
  assert.deepEqual(log.errors, []);
  assert.deepEqual(log.console, [], "geen consolefouten");
  await page.close();
}

// 14c. Een overzicht op de grens van 30 delen: de doelen gaan in partijen naar de api, nooit boven de grens.
{
  bijgewerkt = false;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g4`);
  await page.getByTestId("overzicht-kaartje").scrollIntoViewIfNeeded();
  await openOverzichtGraaf(page);
  await page.locator('[data-testid="samenhang-graaf"][data-bereik="antwoord"][data-gereed="true"]').waitFor({ timeout: 60000 });
  assert.equal(log.graaf.length, 0, "de hele kennisgraaf wordt niet opgehaald");
  assert.ok(log.samenhangMeer.every((iris) => iris.length <= 30), "geen verzoek boven de grens van de api");
  assert.equal(await page.getByTestId("graaf-fout").count(), 0, "geen fout");
  assert.deepEqual(log.errors, []);
  assert.deepEqual(log.console, [], "geen consolefouten");
  await page.close();
}

// 15. Mobiel: inspector onder de graaf, in te klappen; zoeken werkt met het toetsenbord.
{
  bijgewerkt = false;
  const { page, log } = await nieuwePagina({ width: 390, height: 844 });
  await page.goto(`${base}/workbench?gesprek=g1`);
  await openGraaf(page);
  await wachtGereed(page);
  await zoekveld(page).fill("lid 1");
  await page.keyboard.press("Enter");
  // De details staan meteen open; inklappen kan.
  assert.match(await detail(page).innerText(), /Artikel 9, lid 1[\s\S]*Onderdeel van/);
  await page.getByRole("button", { name: "Details inklappen" }).click();
  const hoogte = (await page.getByTestId("graaf-tekenaar").boundingBox()).height;
  assert.ok(hoogte >= 200, `het canvas houdt hoogte (${hoogte}px)`);
  await page.screenshot({ path: `${shots}/3-mobiel.png` });
  // Mobiel: artikel 9 met "Uit de kennisgraaf" – niets loopt horizontaal uit beeld, en de inspector
  // scrolt; ook vergroot (dan staat hij onder de graaf).
  await zoekEnKies(page, "artikel 9", ART);
  await detail(page).getByTestId("graaf-feiten").waitFor();
  const mobielBreed = async () => detail(page).evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth,
    pagina: document.documentElement.scrollWidth, venster: window.innerWidth }));
  let maat = await mobielBreed();
  assert.ok(maat.scroll <= maat.client + 1 && maat.pagina <= maat.venster, `mobiel geen horizontale overloop (${JSON.stringify(maat)})`);
  await page.screenshot({ path: `${shots}/3b-mobiel-artikel.png` });
  const mobielScroll = async () => {
    const vak = await detail(page).boundingBox();
    await page.mouse.move(vak.x + vak.width / 2, vak.y + Math.min(vak.height - 10, 120));
    await page.mouse.wheel(0, 300);
    await page.waitForTimeout(400);
    return detail(page).evaluate((el) => Math.max(...[el, ...el.querySelectorAll("*")].map((k) => k.scrollTop)));
  };
  assert.ok(await mobielScroll() > 0, "mobiel scrolt de inspector");
  await page.locator("[data-kop-gereedschap]").getByRole("button", { name: "Vergroten" }).click();
  await wachtGereed(page);
  await detail(page).getByTestId("graaf-feiten").waitFor();
  maat = await mobielBreed();
  assert.ok(maat.scroll <= maat.client + 1 && maat.pagina <= maat.venster, `mobiel vergroot geen overloop (${JSON.stringify(maat)})`);
  assert.equal(await page.getByRole("button", { name: "Zijbalk inklappen" }).isVisible(), false, "mobiel geen zijbalkgreep");
  assert.ok(await mobielScroll() > 0, "mobiel vergroot scrolt de inspector");
  const doekHoogte = (await page.getByTestId("graaf-tekenaar").boundingBox()).height;
  assert.ok(doekHoogte >= 250, `mobiel vergroot houdt het canvas hoogte (${doekHoogte}px)`);
  await page.screenshot({ path: `${shots}/3c-mobiel-vergroot.png` });
  assert.deepEqual(log.errors, []);
  assert.deepEqual(log.console, [], "geen consolefouten");
  await page.close();
}

// 16. Zonder WebGL blijven zoeken, lagen en de inspector bruikbaar.
{
  bijgewerkt = false;
  const { page, log } = await nieuwePagina({ webgl: false });
  await page.goto(`${base}/workbench?gesprek=g1`);
  await openGraaf(page);
  await page.getByText("Deze browser kan de graaf niet tekenen.", { exact: false }).waitFor();
  await zoekEnKies(page, "lid 1", L1);
  assert.match(await detail(page).innerText(), /Artikel 9, lid 1/);
  await page.getByRole("button", { name: "Lagen" }).click();
  await page.getByRole("group", { name: "Lagen en legenda" }).waitFor();
  await page.screenshot({ path: `${shots}/4-zonder-webgl.png` });
  assert.deepEqual(log.errors, []);
  assert.deepEqual(log.console, [], "geen consolefouten");
  await page.close();
}

// 5. Na een uitrol (acceptatie, 2 dec 2026): het tabblad stond open, de nieuwe container heeft de chunks van de vorige
// build niet meer. De layoutworker van de graaf faalde met "Failed to execute 'importScripts' …"; nu staat er één melding
// "Lex is bijgewerkt" met *Herladen* (`lib/nieuweBuild.ts`), en geen tekst van de browser.
{
  bijgewerkt = false;
  const { page } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g1`);
  await page.locator("[data-bepaling-chip]").first().waitFor();
  // Vanaf hier is het de nieuwe container: elke chunk van deze build geeft 404, en de server levert een andere build.
  await page.route("**/api/build", (r) => r.fulfill({ json: { build: "na-de-uitrol" } }));
  await page.route("**/_next/static/**", (r) => r.fulfill({ status: 404, body: "" }));
  await openGraaf(page);
  const herladen = page.locator("[data-herladen]");
  await herladen.waitFor({ timeout: 30000 });
  const tekst = await page.locator("body").innerText();
  assert.match(tekst, /Lex is bijgewerkt/);
  assert.match(tekst, /Herlaad de pagina om verder te gaan\./);
  assert.doesNotMatch(tekst, /importScripts|ChunkLoadError|_next\/static|kon niet worden berekend/, "geen ruwe browsertekst");
  await page.screenshot({ path: `${shots}/5-nieuwe-build.png` });
  // Herladen haalt de nieuwe build op (hier: de chunks zijn er weer), en de graaf werkt.
  await page.unroute("**/_next/static/**");
  await Promise.all([page.waitForEvent("load"), herladen.first().click()]);
  await page.locator("[data-bepaling-chip]").first().waitFor();
  assert.equal(await page.locator("[data-herladen]").count(), 0, "na herladen geen melding meer");
  await page.close();
}

// 6. Het afgelegde pad (plan kennis-retrieval X3a): het bericht draagt `pad` uit de trace; het denkproces noemt de route,
// en de graaf van een bepaling uit dat antwoord omlijnt de knopen op het pad en zegt dat, ook na herladen (het pad staat
// op het bewaarde bericht).
{
  bijgewerkt = false;
  echteKetting = true;
  const { page, log } = await nieuwePagina();
  await page.goto(`${base}/workbench?gesprek=g5`);
  await page.locator("[data-bepaling-chip]").first().waitFor();
  await openGraaf(page);
  await wachtGereed(page);
  const opPad = (await graaf(page).getAttribute("data-pad")).split(" ").filter(Boolean);
  assert.deepEqual(opPad.sort(), [ART, L2].sort(), "de knopen van het pad die in beeld staan");
  assert.match(await page.getByTestId("graaf-pad").innerText(), /Het pad dat Lex aflegde staat in oranje \(2 bronnen in beeld\)\./);
  await page.screenshot({ path: `${shots}/6-pad-graaf.png` });
  // De route staat in het denkproces, zoals graph-qa hem schreef.
  await page.getByText(/Denkproces/).first().click();
  assert.match(await page.locator("body").innerText(), /Lex · pad: Invorderingswet 1990, artikel 9 → Artikel 9, lid 2/);
  await page.screenshot({ path: `${shots}/6-pad-denkproces.png` });
  // Zonder pad (het gesprek g1) geen regel en geen omlijning.
  await page.goto(`${base}/workbench?gesprek=g1`);
  await page.locator("[data-bepaling-chip]").first().waitFor();
  await openGraaf(page);
  await wachtGereed(page);
  assert.equal(await graaf(page).getAttribute("data-pad"), "");
  assert.equal(await page.getByTestId("graaf-pad").count(), 0);
  assert.deepEqual(log.errors, []);
  await page.close();
}

await browser.close();
console.log(`samenhang: alle controles geslaagd; screenshots in ${shots}`);
