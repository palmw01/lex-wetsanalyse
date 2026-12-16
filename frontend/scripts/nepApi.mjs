/** Gedeelde bouwstenen voor de nep-api van de browserscripts (Lex Bench §20.5 stap 2, testplan werkplek voorstel 2 en 4).
 *
 * **De SSE-stroom zoals graph-qa hem stuurt.** sse-starlette scheidt frames met `\r\n`, elk event draagt `seq`, en tussen
 * de events kan een commentaarregel (`: ping`) staan. Een eigen `sse()` per script met `\n\n` toetste de parser van de
 * werkplek dus nooit op de echte vorm (die viel daar eerder stil op, `frontend/lib/api.ts`). `sse(events)` maakt de
 * echte vorm; met `vanaf` begint hij bij dat volgnummer, zoals `/events?vanaf=` van graph-qa. Een stroom die halverwege
 * afbreekt, is een stroom zonder `done`: de werkplek haakt dan opnieuw aan met `vanaf` (`stroomInDelen`).
 *
 * **Een onbekend pad is een fout, geen stille 200.** Een nep-api die alles wat hij niet kent met `200 []` beantwoordt,
 * laat een gewijzigde of vergeten aanroep van de werkplek ongemerkt door. `onbekend(route)` antwoordt met 501, onthoudt
 * de aanroep, en `controleerOnbekend()` aan het eind van het script faalt als er zo'n aanroep was. Wie een pad bewust
 * niet nabootst, zegt dat per pad: `onbekend(route, { stil: [/^GET \/api\/berichten/] })`. Met `NEPAPI_LOG=1` meldt hij elk
 * onbekend pad meteen, ook als het script eerder op een assert faalt.
 */

const ONBEKEND = [];

/** De events als SSE-body in de vorm van graph-qa: `data: {...}\r\n\r\n`, met `seq` (het eigen `seq` van een event gaat
 *  voor), vanaf volgnummer `vanaf`. `ping` zet een commentaarregel vóór elk event, zoals de keep-alive van sse-starlette. */
export function sse(events, { vanaf = 0, ping = false } = {}) {
  return events
    .map((e, i) => ({ seq: i, ...e }))
    .filter((e) => e.seq >= vanaf)
    .map((e) => `${ping ? ": ping\r\n\r\n" : ""}data: ${JSON.stringify(e)}\r\n\r\n`)
    .join("");
}

/** Een stroom die na `breek` events afbreekt (zonder `done`) en bij het opnieuw aanhaken met `?vanaf=` verder gaat.
 *  Geeft een handler voor de route van `/events` en een lijst van de `vanaf`-waarden waarmee de werkplek aanhaakte. */
export function stroomInDelen(events, { breek, ping = false }) {
  const aangehaakt = [];
  const handler = (route) => {
    const vanaf = Number(new URL(route.request().url()).searchParams.get("vanaf") ?? "0");
    aangehaakt.push(vanaf);
    const eerste = aangehaakt.length === 1;
    const deel = eerste ? events.slice(0, breek) : events;
    return route.fulfill({ contentType: "text/event-stream", body: sse(deel, { vanaf: eerste ? 0 : vanaf, ping }) });
  };
  return { handler, aangehaakt };
}

/** De aanroepen van de schil om elke pagina heen (account, verbruik, berichten, de bronnen boven het invoerveld), de
 *  afleidingsregels die elke werkgebiedpagina en begripskaart leest (de artefactkaart, *Afgeleid door*; ADR-018), en de
 *  maat per bepaling in de kop van elke annotatie (`useSluitendheid`; een leeg antwoord geeft geen label). Een script dat
 *  die niet toetst, zegt dat met `stil: SCHIL`; ze krijgen dan een leeg antwoord, zoals vroeger. */
export const SCHIL = [
  /^GET \/api\/account\/me$/, /^GET \/api\/account\/verbruik$/, /^GET \/api\/berichten\/ongelezen-aantal$/,
  /^GET \/api\/connectors$/, /^GET \/api\/gesprekken$/, /^GET \/api\/annotatie\/run$/, /^POST \/api\/ui-spoor$/,
  /^GET \/api\/werkgebieden\/[^/]+\/regels$/, /^GET \/api\/plugins$/, /^GET \/api\/annotatie\/v2\/sluitendheid$/,
  // Eigen documenten (ADR-019): de werkplek en het instellingenvenster vragen of ze aanstaan; een leeg antwoord is "uit".
  /^GET \/api\/documenten\/stand$/,
  // Welke build de server levert (`lib/nieuweBuild.ts`): alleen gevraagd als er code niet laadde of een worker faalde.
  /^GET \/api\/build$/,
  // De open punten van een werkgebied (de artefactkaart, G1) en de validatiegevallen bij de afleidingsregels (G16).
  /^GET \/api\/werkgebieden\/[^/]+\/open-punten$/, /^GET \/api\/werkgebieden\/[^/]+\/validatiegevallen$/,
  // De controle van 1e (G10d) in de werkgebiedsamenvatting en bij de deelvragen, en de scenario's waarvan de deelvragen
  // hun stappen noemen. Een leeg antwoord: geen controle (dus geen signaal) en geen scenario's.
  /^GET \/api\/werkgebieden\/[^/]+\/scenarios\/controle$/, /^GET \/api\/werkgebieden\/[^/]+\/scenarios$/,
  // De dekking van het werkgebied: de reviewkaart noemt in een werkgebied het begrip van een markering (A5). Een lege
  // dekking: geen regel op de kaart.
  /^GET \/api\/werkgebieden\/[^/]+\/dekking$/,
  // Hoeveel termen nog in *Te doen* staan (de teller en de artefactkaart Begrippen); leeg: niets te doen.
  /^GET \/api\/werkgebieden\/[^/]+\/groepen\/telling$/,
];

/** Een pad uit de schil waarvan het lege antwoord een eigen vorm heeft: de werkplek toetst die vorm, dus een kale `[]`
 *  of `{}` zou een laadfout geven in plaats van een lege lijst. Gaat vóór `leeg`. */
const SCHIL_LEEG = [
  [/^GET \/api\/werkgebieden\/[^/]+\/open-punten$/, { open_punten: [] }],
  [/^GET \/api\/werkgebieden\/[^/]+\/scenarios$/, { scenarios: [] }],
  [/^GET \/api\/werkgebieden\/[^/]+\/groepen\/telling$/, { open: 0, geparkeerd: 0 }],
  [/^GET \/api\/werkgebieden\/[^/]+\/dekking$/, { werkgebied_id: "", totaal: 0, nieuw_sinds_run: 0, laatste_run: null,
    volledig: true, geland: 0, totalen: { te_verwerken: 0, voorstel: 0, gekoppeld: 0, bij_drager: 0, buiten_behandeling: 0 },
    elementen: [] }],
  [/^GET \/api\/werkgebieden\/[^/]+\/validatiegevallen$/,
    { schema: "validatiegevallen-v1", werkgebied_id: "", werkgebied: "", op: "", telling: { totaal: 0, goedgekeurd: 0 }, gevallen: [] }],
];

/** Beantwoord een pad dat de nep-api niet kent met 501 en onthoud het, tenzij het onder `stil` valt (een lijst van
 *  RegExp op `"<METHODE> <pad>"`); dat krijgt `leeg` als antwoord, met `stilStatus` (standaard 200). */
export function onbekend(route, { stil = [], leeg = [], stilStatus = 200 } = {}) {
  const req = route.request();
  const sleutel = `${req.method()} ${new URL(req.url()).pathname}`;
  if (stil.some((r) => r.test(sleutel))) {
    const eigen = SCHIL_LEEG.find(([r]) => r.test(sleutel));
    return route.fulfill({ status: stilStatus, json: eigen ? eigen[1] : leeg });
  }
  ONBEKEND.push(sleutel);
  if (process.env.NEPAPI_LOG) console.error(`nep-api: niet nagebootst: ${sleutel}`);
  return route.fulfill({ status: 501, json: { detail: `Niet nagebootst in deze test: ${sleutel}` } });
}

/** Faal als de werkplek een pad aanriep dat de nep-api niet kent. Roep dit aan het eind van het script aan. */
export function controleerOnbekend() {
  const uniek = [...new Set(ONBEKEND)];
  if (uniek.length) {
    throw new Error(`De werkplek riep paden aan die de nep-api niet kent (zet ze erbij, of zeg per pad dat ze stil mogen):\n  ${uniek.join("\n  ")}`);
  }
}

/** De weergavestatus van een begrip zoals de api hem bepaalt (`api/app/weergavestatus.py`), als `stand` op het object:
 *  een getter, zodat hij meeloopt als het script de status of de validatie verandert. */
export function metBegripStand(b) {
  return Object.defineProperty(b, "stand", {
    enumerable: true,
    get() {
      if (this.status === "vervangen") return { status: "vervangen", reden: "" };
      if (this.status !== "geaccordeerd") {
        const r = this.accorderen?.mag === false ? this.accorderen.redenen?.[0] : "";
        return { status: "te_doen", reden: r ? `Accorderen: ${r}` : "Beoordelen en accorderen." };
      }
      return { status: this.validatie ? "gevalideerd" : "geaccordeerd", reden: "" };
    },
  });
}

/** De stand van de bronselectie van één deelvraag, zoals de api hem bepaalt (`weergavestatus.van_bronselectie`). */
export function bronselectieStand(status, opnieuwBekijken = false) {
  if (opnieuwBekijken) return { status: "te_doen", reden: "Opnieuw bekijken: er veranderde iets na het beoordelen." };
  if (status === "beoordeeld") return { status: "geaccordeerd", reden: "" };
  const reden = { in_behandeling: "Bronselectie afmaken.", voorlopig_afgerond: "Beoordelen." }[status] ?? "Bronnen selecteren.";
  return { status: "te_doen", reden };
}
