/** Browserregressie voor "Lex stelt een werkgebied samen" (activiteit 1) op de echte Next-UI met een
 * gemockte BFF. Start Next met
 * AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109
 * en draai `node scripts/test-werkgebied-intake.mjs`.
 *
 * De mock gedraagt zich als graph-qa (`agent/werkgebied_intake.py`): elke run levert het volgende
 * kaartje als `vraagkaart`-event, en *Aanmaken* een bericht met het artefact `werkgebied`.
 *
 * Bewaakt (F1, zoals Claude een vraag stelt):
 *  - de open vraag staat onderaan in plaats van het invoerveld (de dock), in de thread alleen de
 *    Vragen-kaart met "Een vraag stellen ›";
 *  - *Volgende* stuurt de `intake_actie`; het antwoord komt in de Vragen-kaart, niet als bubbel, en het
 *    user-bericht draagt `intake_antwoord` (zodat het na herladen klopt);
 *  - opties met omschrijving; een klik selecteert alleen; "Weet ik (nog) niet" sluit de rest uit; eigen
 *    tekst vervangt bij één keuze de gekozen optie (de aanleiding);
 *  - F2: de deelvragen – voorstellen kiezen én meerdere eigen regels (Enter of *+ Nog een deelvraag*),
 *    als `teksten`; de samenvatting toont het hele dossier; het paneel na aanmaken ook, met de voortgang
 *    per deelvraag;
 *  - 4 nov 2026: na de regelingen de gebeurtenis (geen bepalingen meer); na aanmaken gaat Lex zelf door met de
 *    bronselectie (`vervolg`). Vroeger (F3f): de bepalingen per deelvraag – een kaartje per deelvraag met `deel` in de
 *    klik; ‹ bladert naar het vorige deel (`naar_deel`), en de Vragen-kaart houdt een paar per deel;
 *  - de laatste vraag (het laatste deel) heeft *Verzend*; de samenvatting *Werkgebied aanmaken*;
 *  - ✕ geeft het invoerveld terug, "Een vraag stellen ›" opent de vraag weer;
 *  - ‹ stuurt `wijzig` naar de vorige stap;
 *  - na aanmaken: de werkgebiedkaart, het eigen paneel met link, de werkplek in het werkgebied, en
 *    geen open vraag meer;
 *  - na herladen: dezelfde Vragen-kaart en de open vraag onderaan;
 *  - op een smal scherm past de dock zonder horizontale scroll;
 *  - G10c: het juridisch scenario tussen praktijkvoorbeeld en deelvragen – de opzet van Lex als lijst met de vragen van
 *    Lex erboven en *Overnemen*, *Aanpassen* opent de stappen in `VolgordeInvoer`, en de klik draagt `scenario`; de
 *    samenvatting noemt het scenario.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { sessieCookies } from "./sessie.mjs";
import { SCHIL, controleerOnbekend, onbekend, sse, bronselectieStand } from "./nepApi.mjs";

/** Paden die de werkplek hier aanroept en deze test bewust niet nabootst (`nepApi.mjs`); al het andere is een fout. */
const NIET_NAGEBOOTST = [];

const base = process.env.TEST_URL || "http://localhost:3109";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
await context.addCookies(await sessieCookies(base));
await context.addInitScript(() => localStorage.setItem("wa_rondleiding", JSON.stringify({ versie: 999, gezien: true })));

const nu = "2026-10-20T10:00:00+00:00";
const IB = "BWBR0011353";
const kaart = (stap, nr, vraag, over = {}) => ({
  intake_id: "ik1", soort: "vraag", stap, nr, totaal: 10, vraag, toelichting: "", opties: [], meerkeuze: false,
  vrije_tekst: true, meer_tekst: false, overslaanbaar: stap !== "naam", vooringevuld: [], samenvatting: {},
  terug: stap !== "naam", beantwoord: false, ...over,
});
const DV1 = "Wie is belastingplichtig voor box 3?";
const NAAM = kaart("naam", 1, "Hoe noemen we het werkgebied?");
const AANLEIDING = kaart("aanleiding", 2, "Wat is de aanleiding voor deze wetsanalyse?", {
  opties: [{ label: "Een wetswijziging raakt een bestaand proces", waarde: "wetswijziging", bron: {},
    omschrijving: "Gewijzigde wetgeving vraagt om aanpassing van de uitvoering" },
  { label: "Een handmatig proces digitaliseren", waarde: "digitaliseren", bron: {}, omschrijving: "" }],
});
// G10c: na het praktijkvoorbeeld de opzet van het scenario, met wat het voorbeeld niet zegt als vraag.
const SCENARIO = kaart("scenario", 7, "Klopt dit juridisch scenario?", {
  vrije_tekst: false,
  scenario: {
    stappen: [{ gebeurtenis: "Aanslag inkomstenbelasting vastgesteld", moment: "", soort: "gebeurtenis" },
      { gebeurtenis: "Verzoek om uitstel van betaling", moment: "na de aanslag", soort: "handeling" }],
    rechtssubject: { rol: "belastingschuldige", naam: "Jansen (voorbeeld)" },
    vragen: ["Op welke datum is de aanslag opgelegd?"], variant: false, happy: [],
  },
});
const DEELVRAGEN = kaart("deelvragen", 7, "Welke deelvragen horen bij de analysevraag?", {
  meerkeuze: true, meer_tekst: true,
  opties: [{ label: DV1, waarde: DV1, bron: {}, omschrijving: "voorstel van Lex" },
    { label: "Hoe wordt het voordeel berekend?", waarde: "Hoe wordt het voordeel berekend?", bron: {}, omschrijving: "voorstel van Lex" }],
});
const REGELINGEN = kaart("regelingen", 9, "Welke regeling(en) horen erbij?", {
  meerkeuze: true,
  opties: [{ label: "Wet inkomstenbelasting 2001", waarde: IB, bron: { bwb_id: IB }, omschrijving: "wet · 2 delen over ‘box 3’ · bij een deelvraag" },
    { label: "Algemene wet inzake rijksbelastingen", waarde: "BWBR0002320", bron: { bwb_id: "BWBR0002320" }, omschrijving: "genoemd in je vraag" },
    { label: "Weet ik (nog) niet", waarde: "onbekend", bron: {}, omschrijving: "Je kunt bronnen later toevoegen" }],
});
// 4 nov 2026: na het zoekbereik de gebeurtenis (dezelfde kaart als de bronselectie); geen bepalingen meer.
const GEBEURTENIS = kaart("gebeurtenis", 10, "Om welke gebeurtenis gaat het?", {
  totaal: 11, vooringevuld: ["heffing"],
  opties: [{ label: "heffing", waarde: "heffing", bron: {}, omschrijving: "Hoofdstuk 5 Heffing" }],
});
const SAMENVATTING = kaart("samenvatting", 11, "Klopt dit werkgebied?", {
  totaal: 11,
  soort: "samenvatting", vrije_tekst: false, overslaanbaar: false, terug: true,
  samenvatting: { naam: "Box 3", aanleiding: "Een wetswijziging raakt een bestaand proces.", context: "", doel: "",
    analysevraag: "Wie is belastingplichtig voor box 3?", praktijkvoorbeeld: "",
    scenario: ["Aanslag inkomstenbelasting vastgesteld", "Verzoek om uitstel van betaling (binnen een maand)"],
    deelvragen: [DV1, "Telt een tweede huis mee?", "Wat is het heffingsvermogen?"],
    afbakening: "", regelingen: ["Wet inkomstenbelasting 2001"], gebeurtenis: "heffing" },
});
const ARTEFACT = { soort: "werkgebied", titel: "Box 3", ref: { werkgebied_id: "wg5" } };
const wg = { id: "wg5", naam: "Box 3", analysevraag: "Wie is belastingplichtig voor box 3?",
  afbakening: "Regelingen: Wet inkomstenbelasting 2001.", aanleiding: "Een wetswijziging raakt een bestaand proces.",
  context: "De aangifte 2026 moet blijven werken.", doel: "", praktijkvoorbeeld: "",
  peildatum: null, status: "in_voorbereiding", revisie: 1,
  aangemaakt_door: "t", aangemaakt: nu, gewijzigd: nu, gearchiveerd: null, bronnen: [],
  deelvragen: [{ id: "d1", vraag: DV1, volgorde: 0, status: "actief", herkomst: "lex", reden: "", aangemaakt_door: "t",
    aangemaakt: nu, bronnen: [], begrippen: [] }] };
// De stand per deelvraag is de voortgang van haar bronselectie (spoor K), niet een begrip.
const BRONSELECTIE = { werkgebied_id: "wg5", naam: "Box 3", revisie: 1, modus: "deelvragen", actief: null, volgende: "d1",
  alle_klaar: false, zonder_deelvraag: [], zoekdekking: { gezocht: false, verouderd: false, volledig: true, onvolledig: [], reden: "" },
  deelvragen: [{ id: "d1", nr: 1, vraag: DV1, status: "niet_gestart", fase: "kern", open_punten: [], revisie: 0,
    opnieuw_bekijken: false, klaar: false, bronnen: [], kandidaten: [], stand: bronselectieStand("niet_gestart"),
    telling: { voorgesteld: 0, niet_gekozen: 0, uitgesloten: 0, opgenomen: 0 }, beoordelen: { mag: false, redenen: [] } }] };

const beurt = (run, tekst, k) => [{ type: "token", content: tekst }, { type: "vraagkaart", vraagkaart: k },
  { type: "opgeslagen", run_id: run }, { type: "done" }];
const stromen = {
  r1: beurt("r1", "Laten we het werkgebied samen bepalen.", NAAM),
  r2: beurt("r2", "Eerst waarom we analyseren.", AANLEIDING),
  r3: beurt("r3", "Uit het praktijkvoorbeeld een eerste opzet van het scenario.", SCENARIO),
  r4: beurt("r4", "Nu maken we de analysevraag concreet.", DEELVRAGEN),
  r5: beurt("r5", "Nu de bronnen.", REGELINGEN),
  r6: beurt("r6", "En de gebeurtenis zoals de wet haar noemt.", GEBEURTENIS),
  r7: beurt("r7", "Dit is het werkgebied.", SAMENVATTING),
  // Na aanmaken gaat Lex zelf verder (`vervolg`): de werkplek stuurt de bronselectie als volgende beurt.
  r8: [{ type: "token", content: "Werkgebied *Box 3* is aangemaakt. We gaan meteen verder met de bronnen per deelvraag." },
    { type: "opgeslagen", run_id: "r8", artefact: ARTEFACT, vervolg: { actie: "bronselectie", werkgebied_id: "wg5" } },
    { type: "done" }],
  r9: [{ type: "token", content: "We beginnen bij deelvraag 1." }, { type: "opgeslagen", run_id: "r9" }, { type: "done" }],
};
const leeg = { denk: "", bronnen: [], annotatie_slug: "", annotatie_titel: "" };
const ia = (stap) => ({ intake_id: "ik1", stap, actie: "antwoord" });
const gesprekken = {
  g9: [],
  g4: [
    { rol: "user", tekst: "Kunnen we een werkgebied samenstellen?", ...leeg },
    { rol: "assistant", tekst: "Laten we het werkgebied samen bepalen.", ...leeg, run_id: "x1", vraagkaart: NAAM },
    { rol: "user", tekst: "Box 3", ...leeg, intake_antwoord: ia("naam") },
    { rol: "assistant", tekst: "Eerst waarom we analyseren.", ...leeg, run_id: "x2", vraagkaart: AANLEIDING },
    { rol: "user", tekst: "Een wetswijziging raakt een bestaand proces", ...leeg, intake_antwoord: ia("aanleiding") },
    { rol: "assistant", tekst: "Nu de bronnen.", ...leeg, run_id: "x3", vraagkaart: REGELINGEN },
  ],
};
const starts = [], berichten = [];

await context.route("**/api/**", async (route) => {
  const req = route.request(), url = new URL(req.url()), p = url.pathname, m = req.method();
  if (p.startsWith("/api/auth/")) return route.continue();
  const body = m === "GET" ? null : req.postDataJSON?.() ?? null;
  if (p === "/api/werkgebieden/wg5") return route.fulfill({ json: wg });
  if (p === "/api/werkgebieden/wg5/bronselectie") return route.fulfill({ json: BRONSELECTIE });
  if (p.startsWith("/api/werkgebieden/wg5/")) return route.fulfill({ json: {} });
  if (p === "/api/gesprekken" && m === "POST") return route.fulfill({ status: 201, json: { id: "g9", titel: body?.titel ?? "", berichten: [] } });
  if (p === "/api/gesprekken") return route.fulfill({ json: [] });
  const gesprek = p.match(/^\/api\/gesprekken\/(g\d)$/);
  if (gesprek) return route.fulfill({ json: { id: gesprek[1], titel: "Test", berichten: gesprekken[gesprek[1]] ?? [] } });
  if (p.endsWith("/berichten") && m === "POST") { berichten.push(body); return route.fulfill({ status: 201, json: { id: berichten.length } }); }
  if (p === "/api/annotatie/run" && m === "POST") {
    starts.push(body);
    return route.fulfill({ status: 201, json: { run_id: `r${starts.length}`, conversation_id: body.conversation_id, status: "loopt" } });
  }
  if (p === "/api/annotatie/run") return route.fulfill({ json: null });
  const events = p.match(/\/run\/([^/]+)\/events$/);
  if (events) return route.fulfill({ contentType: "text/event-stream", body: sse(stromen[events[1]] ?? [{ type: "done" }]) });
  if (p.includes("/verbruik")) return route.fulfill({ json: { actief: false, geblokkeerd: false } });
  if (p.endsWith("/capabilities")) return route.fulfill({ json: { samenhang: false } });
  return onbekend(route, { stil: [...SCHIL, ...NIET_NAGEBOOTST], leeg: [] });
});

const wacht = async (n) => { for (let i = 0; i < 80 && starts.length < n; i++) await page.waitForTimeout(50); };
const dock = (stap, deel) => page.locator(deel === undefined ? `[data-vraagdock=${stap}]` : `[data-vraagdock=${stap}][data-deel="${deel}"]`);
const invoer = () => page.getByPlaceholder("Vraag of opdracht voor Lex…");
const kaartIn = () => page.locator("[data-vragenkaart]");

try {
  await page.goto(`${base}/workbench`);

  // --- De startzin: de vraag onderaan, in plaats van het invoerveld ---
  await invoer().fill("Kunnen we een werkgebied samenstellen?");
  await page.getByRole("button", { name: "Versturen" }).click();
  await dock("naam").getByText("Hoe noemen we het werkgebied?").waitFor();
  assert.equal(await invoer().count(), 0, "de vraag vervangt het invoerveld");
  assert.equal(await dock("naam").getByRole("button", { name: "Sla over" }).count(), 0, "de naam is verplicht");
  assert.ok(await dock("naam").getByRole("button", { name: "Vorige vraag" }).isDisabled());
  // Staat de vraag onderaan open, dan opent "Een vraag stellen ›" niets, en staat hij er niet (17 nov 2026).
  assert.equal(await page.locator("[data-vraag-open]").count(), 0, "geen knop zolang de vraag openstaat");

  // --- ✕ geeft het invoerveld terug; "Een vraag stellen ›" opent de vraag weer ---
  await dock("naam").getByRole("button", { name: "Vraag sluiten" }).click();
  await invoer().waitFor();
  await page.locator("[data-vraag-open]").click();
  await dock("naam").waitFor();

  // --- Volgende: de intake_actie; het antwoord in de Vragen-kaart, geen bubbel ---
  await dock("naam").getByLabel("Typ je antwoord").fill("Box 3");
  await dock("naam").getByRole("button", { name: "Volgende", exact: true }).click();
  await wacht(2);
  assert.deepEqual(starts[1].intake_actie, { intake_id: "ik1", stap: "naam", actie: "antwoord", keuzes: [], tekst: "Box 3" });
  await dock("aanleiding").waitFor();
  await kaartIn().locator("[data-vraagpaar=naam]").getByText("Box 3", { exact: true }).waitFor();
  assert.equal(await page.getByText("Box 3", { exact: true }).count(), 1, "geen losse antwoordbubbel");
  assert.equal(await kaartIn().getByText("Vraag", { exact: true }).count(), 1, "één paar heet 'Vraag'");
  assert.deepEqual(berichten.find((b) => b.rol === "user" && b.tekst === "Box 3")?.intake_antwoord, ia("naam"));

  // --- Aanleiding: eigen tekst vervangt bij één keuze de gekozen optie ---
  await dock("aanleiding").getByText("Gewijzigde wetgeving vraagt om aanpassing van de uitvoering").waitFor();
  const voorstel = dock("aanleiding").getByRole("option", { name: /^Een wetswijziging/ });
  await voorstel.click();
  assert.equal(await voorstel.getAttribute("aria-selected"), "true");
  await dock("aanleiding").getByLabel("Typ je antwoord").fill("Herstel na het Kerstarrest");
  assert.equal(await voorstel.getAttribute("aria-selected"), "false");
  await dock("aanleiding").getByLabel("Typ je antwoord").fill("");
  await voorstel.click();
  await dock("aanleiding").getByRole("button", { name: "Volgende", exact: true }).click();
  await wacht(3);
  assert.deepEqual(starts[2].intake_actie.keuzes, ["wetswijziging"]);

  // --- Het juridisch scenario (G10c): de opzet met de vragen van Lex, Overnemen, en Aanpassen op volgorde ---
  const sc = dock("scenario");
  await sc.locator("[data-scenario-vragen]").getByText("Op welke datum is de aanslag opgelegd?").waitFor();
  assert.equal(await sc.locator("[data-scenario-stap]").count(), 2, "de opzet als lijst");
  await sc.getByText("Verzoek om uitstel van betaling (na de aanslag)").waitFor();
  await sc.getByText("Jansen (voorbeeld), belastingschuldige").waitFor();
  await sc.getByRole("button", { name: "Overnemen" }).waitFor();
  await sc.getByRole("button", { name: "Sla over" }).waitFor();
  await sc.getByRole("button", { name: "Aanpassen" }).click();
  await sc.getByLabel("Moment van stap 2", { exact: true }).fill("binnen een maand");
  await sc.getByRole("button", { name: "Gebeurtenis van stap 2 eerder" }).waitFor();
  await sc.getByRole("button", { name: "Nog een stap" }).click();
  await sc.getByLabel("Gebeurtenis van stap 3", { exact: true }).waitFor();
  assert.equal(starts.length, 3, "aanpassen start geen beurt");
  await sc.getByRole("button", { name: "Volgende", exact: true }).click();
  await wacht(4);
  assert.deepEqual(starts[3].intake_actie, { intake_id: "ik1", stap: "scenario", actie: "antwoord", scenario: {
    stappen: [{ gebeurtenis: "Aanslag inkomstenbelasting vastgesteld", moment: "", soort: "gebeurtenis" },
      { gebeurtenis: "Verzoek om uitstel van betaling", moment: "binnen een maand", soort: "handeling" }],
    rechtssubject: { rol: "belastingschuldige", naam: "Jansen (voorbeeld)" } } }, "een lege stap telt niet");
  await kaartIn().locator("[data-vraagpaar=scenario]").getByText("Scenario met 2 stappen", { exact: false }).waitFor();

  // --- Deelvragen: voorstellen kiezen én meerdere eigen regels ---
  const dv = dock("deelvragen");
  await dv.getByRole("option", { name: new RegExp(`^${DV1}`) }).click();
  await dv.getByLabel("Eigen deelvraag 1").fill("Telt een tweede huis mee?");
  await dv.getByLabel("Eigen deelvraag 1").press("Enter");
  await dv.getByLabel("Eigen deelvraag 2").waitFor();
  assert.equal(await dv.getByLabel("Eigen deelvraag 2").evaluate((el) => el === document.activeElement), true,
    "Enter opent de volgende regel, met de focus erin");
  await page.keyboard.type("Wat is het heffingsvermogen?");
  await dv.getByRole("button", { name: "+ Nog een deelvraag" }).click();
  await dv.getByLabel("Eigen deelvraag 3").waitFor();
  assert.equal(starts.length, 4, "een nieuwe regel start geen beurt");
  await dv.getByRole("button", { name: "Volgende", exact: true }).click();
  await wacht(5);
  assert.deepEqual(starts[4].intake_actie, { intake_id: "ik1", stap: "deelvragen", actie: "antwoord", keuzes: [DV1],
    teksten: ["Telt een tweede huis mee?", "Wat is het heffingsvermogen?"] });
  await kaartIn().locator("[data-vraagpaar=deelvragen]").getByText(`${DV1}; Telt een tweede huis mee?; Wat is het heffingsvermogen?`).waitFor();

  // --- Regelingen: omschrijving, alleen selecteren, "Weet ik (nog) niet" exclusief ---
  await dock("regelingen").getByText("wet · 2 delen over ‘box 3’ · bij een deelvraag").waitFor();
  const optie = (naam) => dock("regelingen").getByRole("option", { name: new RegExp(`^${naam}`) });
  await optie("Wet inkomstenbelasting 2001").click();
  await optie("Algemene wet").click();
  assert.equal(starts.length, 5, "een klik op een voorstel start geen beurt");
  await optie("Weet ik").click();
  assert.equal(await dock("regelingen").locator("[aria-selected=true]").count(), 1);
  await optie("Wet inkomstenbelasting 2001").click();
  assert.equal(await kaartIn().getByText("Vragen", { exact: true }).count(), 1, "meer paren heten 'Vragen'");
  await dock("regelingen").getByRole("button", { name: "Volgende", exact: true }).click();
  await wacht(6);
  assert.deepEqual(starts[5].intake_actie.keuzes, [IB]);

  // --- De gebeurtenis: de laatste vraag (Verzend), het voorstel uit de koppen aangevinkt ---
  const gb = dock("gebeurtenis");
  await gb.getByText("10 van 11").waitFor();
  await gb.getByText("Hoofdstuk 5 Heffing").waitFor();
  await gb.getByRole("option", { name: /^heffing/, selected: true }).waitFor();
  await gb.getByRole("button", { name: "Verzend" }).click();
  await wacht(7);
  assert.deepEqual(starts[6].intake_actie, { intake_id: "ik1", stap: "gebeurtenis", actie: "antwoord", keuzes: ["heffing"] });

  // --- De samenvatting: het hele dossier, het zoekbereik en de gebeurtenis (geen bronnen), en aanmaken ---
  const samen = dock("samenvatting");
  await samen.getByText("Een wetswijziging raakt een bestaand proces.").waitFor();
  assert.equal(await samen.locator("[data-samenvatting-scenario] li").count(), 2, "de stappen van het scenario");
  await samen.getByText("Verzoek om uitstel van betaling (binnen een maand)").waitFor();
  assert.equal(await samen.locator("ol li").count(), 5, "twee stappen en drie deelvragen");
  await samen.getByText("Wet inkomstenbelasting 2001").waitFor();
  await samen.getByText("heffing", { exact: true }).waitFor();
  assert.equal(await samen.getByText("Bronnen", { exact: true }).count(), 0, "bronnen kies je in de bronselectie");
  await samen.getByRole("button", { name: /Werkgebied aanmaken/ }).click();
  await wacht(8);
  assert.equal(starts[7].intake_actie.actie, "aanmaken");
  // Lex gaat zelf door: de bronselectie als een klik op de suggestie, in het werkgebied.
  await wacht(9);
  assert.deepEqual([starts[8].actie, starts[8].werkgebied_id], ["bronselectie", "wg5"]);

  // --- Na aanmaken: kaart, eigen paneel, de werkplek in het werkgebied, geen open vraag ---
  const paneel = page.locator("[data-artefact-soort=werkgebied][data-artefact]");
  await paneel.locator("[data-paneel-kop]").getByText("Werkgebied", { exact: true }).waitFor();
  // F2: het hele dossier en de deelvragen met hun voortgang (spoor K), ook naast het gesprek.
  await paneel.locator("[data-dossier-veld=context]").getByText("De aangifte 2026 moet blijven werken.").waitFor();
  await paneel.locator("[data-dossier-veld=doel]").getByText("Nog geen doel.").waitFor();
  await paneel.locator("[data-samenvatting=deelvragen]").getByText("Te doen", { exact: true }).waitFor();
  await paneel.locator("[data-samenvatting=deelvragen]").getByText("0 van 1 deelvraag afgerond", { exact: false }).waitFor();
  assert.equal(await paneel.getByRole("link", { name: "Open het werkgebied" }).first().getAttribute("href"), "/werkgebieden/wg5");
  for (let i = 0; i < 40 && new URL(page.url()).searchParams.get("werkgebied") !== "wg5"; i++) await page.waitForTimeout(50);
  assert.equal(new URL(page.url()).searchParams.get("werkgebied"), "wg5");
  assert.equal(await page.locator("[data-vraagdock]").count(), 0, "geen open vraag meer");
  await invoer().waitFor();
  await page.locator("button[data-artefact-soort=werkgebied]").getByText("Werkgebied · bekijken").waitFor();

  // --- Na herladen: dezelfde Vragen-kaart, de open vraag onderaan, en ‹ terug ---
  await page.goto(`${base}/workbench?gesprek=g4`);
  await dock("regelingen").waitFor();
  assert.equal(await kaartIn().locator("[data-vraagpaar]").count(), 2);
  assert.equal(await page.getByText("Box 3", { exact: true }).count(), 1, "ook na herladen geen bubbel");
  const voor = starts.length;
  await dock("regelingen").getByRole("button", { name: "Vorige vraag" }).click();
  await wacht(voor + 1);
  assert.deepEqual({ actie: starts[voor].intake_actie.actie, naar: starts[voor].intake_actie.naar, stap: starts[voor].intake_actie.stap },
    { actie: "wijzig", naar: "buiten", stap: "regelingen" });

  // --- Smal scherm: de dock past ---
  const smal = await context.newPage();
  smal.on("pageerror", (e) => errors.push(e.message));
  await smal.setViewportSize({ width: 390, height: 844 });
  await smal.goto(`${base}/workbench?gesprek=g4`);
  await smal.locator("[data-vraagdock=regelingen]").waitFor();
  const vak = await smal.locator("[data-vraagdock=regelingen]").boundingBox();
  assert.ok(vak && vak.x >= 0 && vak.x + vak.width <= 391 && vak.y + vak.height <= 845, `de dock past (${JSON.stringify(vak)})`);
  assert.equal(await smal.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, "geen horizontale scroll");
  if (process.env.SCHERMAFDRUK) {
    await smal.screenshot({ path: `${process.env.SCHERMAFDRUK}/dock-mobiel.png` });
    await page.goto(`${base}/workbench?gesprek=g4`);
    await dock("regelingen").waitFor();
    await page.screenshot({ path: `${process.env.SCHERMAFDRUK}/dock-desktop.png` });
  }

  assert.deepEqual(errors, []);
  controleerOnbekend();
  console.log("Browser OK: vraag onderaan i.p.v. het invoerveld, ✕ en 'Een vraag stellen ›', antwoorden in één Vragen-kaart zonder bubbels (ook na herladen), intake_antwoord bewaard, omschrijving, eigen tekst vervangt keuze, het juridisch scenario (opzet, vragen, Overnemen, Aanpassen), deelvragen met meerdere eigen regels, Weet ik (nog) niet exclusief, de gebeurtenis met Verzend, samenvatting met zoekbereik en gebeurtenis, Werkgebied aanmaken en meteen de bronselectie, ‹ terug, werkgebiedpaneel met dossier en dekking, smal scherm.");
} finally {
  await browser.close();
}
