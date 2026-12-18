import { vraagSuggesties as markeringSuggesties } from "./annotatie";
import type { NodeElement, NodeWeergave } from "./annotatieNode";
import { bronDoel } from "./samenhang";
import type { AgentContext } from "./types";
import type { DossierVeld } from "./werkgebied";
import { ARTEFACT_LABEL, isArtefactSoort, type ArtefactSoort } from "./werkgebiedPaden";

/** Eén *Vraag Lex* vanuit elk object (spoor F, F3b).
 *
 *  Vanuit een markering, deelvraag, bronselectie, kandidaat, begrip of het werkgebied leidt dezelfde knop
 *  naar het gesprek: een chip boven het invoerveld zegt waar de vraag over gaat, met suggesties die bij
 *  dat object passen. Per soort één module (`MODULES`) met de chip, de suggesties en wat er naar de agent
 *  gaat (`verzoek`).
 *
 *  - **markering** blijft de adviesvraag: `modus: "advies"` met de context, byte-gelijk aan wat de
 *    werkplek al stuurde (`vraagLex.test.ts` bewaakt het). graph-qa routeert die hard naar de duiding.
 *  - **de rest** stuurt alleen soort en id's (`onderwerp`); graph-qa haalt het object bij de api
 *    (`agent/onderwerp.py`) en zet het als context naast de vraag. Context, geen filter.
 *  - **Een suggestie met een `actie`** is een vaste handeling: graph-qa kiest er zonder model een agent
 *    en een taak bij (`models.ACTIE_TAAK`). Wat duur is vraagt daar eerst een bevestiging, zoals altijd.
 *  - **Een suggestie zonder actie** is een vraag die je zo ook had kunnen typen: ze gaat met het onderwerp
 *    dezelfde route als een getypte vraag – eerst de routes in code, en anders de centrale agent (ADR-016). Met
 *    `invullen` komt ze in het invoerveld in plaats van verstuurd te worden –
 *    voor een vraag die de analist zelf moet afmaken ("Wat is het betekenisverschil met …").
 *  - **Het dossier aanvullen** (`dossier_aanvullen`) is geen taak van een agent maar de vraagkaarten van de
 *    intake (graph-qa `INTAKE_ACTIES`); welk veld leest graph-qa uit de tekst ("Vul het praktijkvoorbeeld
 *    aan"). *Vraag Lex* bij een leeg veld zet dat veld op het werkgebied (`veld`), en de suggestie noemt het.
 *  - **De bronselectie** (`bronselectie`, spoor J) is evenmin een taak van een agent: graph-qa routeert hem naar
 *    de bronselectie-worker (`BRONSELECTIE_ACTIES`), op de stand die de api bewaart. Ook `bronnen_zoeken` gaat
 *    daarheen: zoeken is een stap van de bronselectie, en ook `bepaling_toevoegen` – zelf een bepaling opzoeken en
 *    toevoegen, met de treffers en hun tekst als kaartje. Zoeken in de graaf hoort bij het gesprek, niet bij een
 *    artefact: daarop lees, bewerk en besluit je. */

export type OnderwerpSoort = "markering" | "deelvraag" | "bron" | "kandidaat" | "begrip" | "werkgebied" | "bepaling" | "stuk"
  | "open_punt" | "scenario" | "regel" | "artefact";
/** De objecten uit een werkgebied: ze dragen altijd een werkgebied en een id daarin. Een `artefact` is een verzameling
 *  van het werkgebied (het dossier, de scenario's, de regels, …): zijn `id` is de naam uit `ARTEFACT_SOORTEN`. */
export type ObjectSoort = Exclude<OnderwerpSoort, "markering" | "bepaling" | "stuk">;

/** Een bepaling en een stuk uit een bronconnector (ontdubbelen PR 5): *Vraag Lex* in het bronvenster, op de bronpagina en
 *  de annotatiepagina, ook buiten een werkgebied. graph-qa haalt de tekst zelf met zijn tools (`agent/onderwerp.py`). */
type BronOnderwerp =
  | { soort: "bepaling"; bron_iri: string; label: string; werkgebied_id?: string;
      /** Er ligt een annotatie op (de laag is aan): andere suggesties. */
      annotatie?: boolean }
  | { soort: "stuk"; connector: string; stuk_id: string; label: string; werkgebied_id?: string };

export type Onderwerp =
  | { soort: "markering"; element: NodeElement; view: NodeWeergave }
  | BronOnderwerp
  | { soort: ObjectSoort; werkgebied_id: string; id: string; label: string;
      /** Het lege veld waarvoor de analist *Vraag Lex* koos: een dossierveld bij het werkgebied, de uitleg
       *  bij een begrip (spoor I2). */
      veld?: DossierVeld | BegripVeld };

/** De velden van een begrip waarvoor *Vraag Lex* bij een leeg veld een eigen suggestie heeft. */
type BegripVeld = "uitleg";

/** De acties die graph-qa kent (`agent/models.py`, `Actie`: een taak van een agent uit `ACTIE_TAAK`, of het
 *  dossier aanvullen); `vraagLex.test.ts` leest die bron. */
export const ACTIES = [
  "werkgebied_annoteren", "deelvragen_annoteren", "deelvragen_voorstellen", "deelvraag_herformuleren", "deelvraag_splitsen",
  "bronnen_zoeken", "dekking", "begrippen_voorstellen", "begrippen_meedenken", "brondefinitie", "scherper",
  "uitleg", "voorbeelden", "betekenisverschil", "begrip_uitwerken", "relaties", "dossier_aanvullen", "bronselectie",
  "bepaling_toevoegen", "regie_bronnen", "regie_annoteren", "regie_uitwerken", "regie_begrippen", "contenttoets",
  // De regels-agent (R5): alles in code, zonder model.
  "regels_inventariseren", "regels_voorstellen", "regels_toetsen", "regels_uitsluiting", "regels_voorbeelden",
  // Lex werkt een regel uit (ADR-021 bijlage B): een blok als voorstel (de gevallen, uitleg, toelichting, voorbeelden) of alles.
  "regel_uitwerken", "regel_gevallen", "regel_uitleg", "regel_toelichting", "regel_interpretatie", "regel_voorbeelden",
  // De keuzekaart voor open punten (graph-qa `KEUZE_ACTIES`, fase 4a): Lex legt voor, de jurist kiest.
  "kies_lezing",
  // *Werk dit diagram uit* (graph-qa `DIAGRAM_ACTIES`, fase 4d, G11): de stand per formulering, zonder model.
  "diagram_uitwerken",
  // De leesronde (graph-qa `LEESRONDE_ACTIES`, fase 5e, G12): het leesplan uit code, eerst een bevestiging.
  "lezingen_onderbouwen", "interpretatie_zoeken",
  // *Vul het scenario aan uit de analyse* (graph-qa `SCENARIO_ACTIES`, fase 5c): het stapvoorstel, en een vraag bij een gat.
  "scenario_aanvullen",
  // De lijstcommando's (`lib/lijst.ts`, graph-qa `LIJST_ACTIES`): een lijst in code, zonder werkgebied.
  "regelingen", "klassen", "werkgebieden", "connectors", "graaf", "documenten", "regels",
] as const;

/** Hoe de suggestie bij een leeg dossierveld het veld noemt; graph-qa herkent het woord (`dossiervelden_in`). De
 *  gebeurtenis hoort sinds 4 nov 2026 bij het dossier (samenstellen en aanvullen), net als de regelingen. */
const VELD_ZIN: Record<DossierVeld, string> = {
  aanleiding: "Vul de aanleiding aan", context: "Vul de context aan", doel: "Vul het doel aan",
  analysevraag: "Vul de analysevraag aan", praktijkvoorbeeld: "Vul het praktijkvoorbeeld aan",
  afbakening: "Vul de afbakening aan", gebeurtenis: "Vul de gebeurtenis aan",
};
const VELD_ACTIE: Partial<Record<DossierVeld, VraagLexActie>> = {};
export type VraagLexActie = (typeof ACTIES)[number];

export interface Suggestie {
  tekst: string;
  actie?: VraagLexActie;
  /** Annoteren van één bepaling: de bestaande annotatieweg (`doel` op `startRun`), geen actie en geen onderwerp. */
  doel?: { bron_iri: string; bwbId: string };
  hergebruik?: "opnieuw";
  /** Niet versturen, maar in het invoerveld zetten: de analist maakt de vraag af. */
  invullen?: true;
  /** Dezelfde handeling als `/commando` in het invoerveld (`lib/commandos.ts`): de naam en een korte hulptekst. Een
   *  commando ís deze suggestie – geen tweede lijst en geen tweede router. */
  commando?: { naam: string; hulp: string };
}

/** Wat er bij een gewone vraag over het onderwerp naar `startRun` gaat. */
export type OnderwerpVerzoek =
  | { modus: "advies"; context: AgentContext }
  | { onderwerp: { soort: ObjectSoort; werkgebied_id: string; id?: string; label?: string } }
  | { onderwerp: { soort: "bepaling"; bron_iri: string; label?: string; werkgebied_id?: string } }
  | { onderwerp: { soort: "stuk"; connector: string; stuk_id: string; label?: string; werkgebied_id?: string } };

export const SOORT_LABEL: Record<OnderwerpSoort, string> = {
  markering: "Markering", deelvraag: "Deelvraag", bron: "Bron", kandidaat: "Kandidaat", begrip: "Begrip",
  werkgebied: "Werkgebied", bepaling: "Bepaling", stuk: "Stuk", open_punt: "Open punt", scenario: "Juridisch scenario",
  regel: "Afleidingsregel", artefact: "Artefact",
};

interface Module<O> {
  /** De tekst in de chip: zonder aanhalingstekens, die zet de chip zelf waar het een citaat is. */
  chip: (o: O) => string;
  suggesties: (o: O) => Suggestie[];
  verzoek: (o: O) => OnderwerpVerzoek;
  /** Waar de vraag over ging, in het bewaarde bericht ("Bij <dit>: <vraag>"). */
  over: (o: O) => string;
}

type Markering = Extract<Onderwerp, { soort: "markering" }>;
type Object_ = Extract<Onderwerp, { soort: ObjectSoort }>;
type Bepaling = Extract<Onderwerp, { soort: "bepaling" }>;
type Stuk = Extract<Onderwerp, { soort: "stuk" }>;

/** "dit onderdeel", "dit lid", "dit artikel" of "deze bepaling": uit de vorm van de bronnode. */
function ditDeel(iri: string): string {
  if (/:o:[^:]+$/.test(iri)) return "dit onderdeel";
  if (/:lid:[^:]+$/.test(iri)) return "dit lid";
  if (/:artikel:[^:]+$/.test(iri)) return "dit artikel";
  return "deze bepaling";
}

const BEPALING: Module<Bepaling> = {
  chip: (o) => o.label || SOORT_LABEL.bepaling,
  suggesties: (o) => {
    const deel = ditDeel(o.bron_iri);
    const doel = { bron_iri: o.bron_iri, bwbId: bronDoel(o.bron_iri)?.bwb_id ?? "" };
    // *Werk dit diagram uit* (fase 4d, G11): alleen in een werkgebied en op een annotatie, want de stand komt uit de
    // herleiding van het werkgebied.
    const uitwerken: Suggestie[] = o.annotatie && o.werkgebied_id ? [{ tekst: "Werk dit diagram uit",
      actie: "diagram_uitwerken", commando: { naam: "diagram", hulp: "Per formulering de stand van begrip, regel, voorbeeld en open punt" } }] : [];
    return o.annotatie ? [
      ...uitwerken,
      { tekst: `Annoteer ${deel} opnieuw`, doel, hergebruik: "opnieuw", commando: { naam: "annoteer", hulp: `Annoteer ${deel} opnieuw` } },
      { tekst: "Welke markeringen vragen nog aandacht?" },
      { tekst: `Wat betekent ${deel}?` },
      { tekst: `Naar welke bepalingen verwijst ${deel}?` },
    ] : [
      { tekst: `Annoteer ${deel}`, doel, commando: { naam: "annoteer", hulp: `Annoteer ${deel}` } },
      { tekst: `Wat betekent ${deel}?` },
      { tekst: `Naar welke bepalingen verwijst ${deel}?` },
    ];
  },
  verzoek: (o) => ({ onderwerp: { soort: "bepaling", bron_iri: o.bron_iri, ...(o.label ? { label: o.label.slice(0, 300) } : {}),
    ...(o.werkgebied_id ? { werkgebied_id: o.werkgebied_id } : {}) } }),
  over: (o) => `bepaling ${o.label || o.bron_iri}`,
};

const STUK: Module<Stuk> = {
  chip: (o) => o.label || SOORT_LABEL.stuk,
  suggesties: () => [
    { tekst: "Vat dit stuk samen" },
    { tekst: "Wat zegt dit stuk over de wet?" },
    { tekst: "Welke bepalingen noemt dit stuk?" },
  ],
  verzoek: (o) => ({ onderwerp: { soort: "stuk", connector: o.connector, stuk_id: o.stuk_id,
    ...(o.label ? { label: o.label.slice(0, 300) } : {}), ...(o.werkgebied_id ? { werkgebied_id: o.werkgebied_id } : {}) } }),
  over: (o) => `stuk ${o.label || o.stuk_id}`,
};

const MARKERING: Module<Markering> = {
  chip: (o) => o.element.tekst,
  suggesties: (o) => markeringSuggesties(o.element).map((tekst) => ({ tekst })),
  verzoek: ({ element, view }) => ({
    modus: "advies", context: {
      bron_iri: element.eigenaar_iri, snapshot_id: view.snapshot_id,
      bwbId: view.doel.bwb_id, artikel: view.doel.artikel, lid: view.doel.lid,
      element_id: element.id, klasse: element.klasse, fragment: element.tekst,
      corpus: view.segmenten.map((s) => s.tekst).join("\n\n"),
    },
  }),
  over: ({ element, view }) => `${view.doel.label}: ${element.tekst}`,
};

function objectModule(suggesties: (o: Object_) => Suggestie[] = () => []): Module<Object_> {
  return {
    chip: (o) => o.label || SOORT_LABEL[o.soort],
    suggesties,
    verzoek: (o) => ({
      onderwerp: { soort: o.soort, werkgebied_id: o.werkgebied_id, ...(o.id ? { id: o.id } : {}),
        ...(o.label ? { label: o.label.slice(0, 300) } : {}) },
    }),
    over: (o) => `${SOORT_LABEL[o.soort].toLowerCase()} ${o.label || o.id}`.trim(),
  };
}

/** Per soort wat Lex met het object kan (F3d), in de volgorde van de methode. Een actie is een taak van een
 *  agent (de deelvragen-, begrippen- of annotatie-agent); een bron of kandidaat heeft alleen vragen, die
 *  de antwoord-worker met het object als context beantwoordt. In de werkplek staan de suggesties van het
 *  werkgebied ook zonder chip boven het invoerveld (`werkgebiedSuggesties`). */
const SUGGESTIES: Record<Exclude<ObjectSoort, "artefact">, Suggestie[]> = {
  werkgebied: [
    { tekst: "Vul het dossier aan", actie: "dossier_aanvullen", commando: { naam: "dossier", hulp: "Vul de lege velden van het dossier aan" } },
    // Een vraagkaart van het aanvullen (spoor I7): graph-qa leest het veld `thema` uit de tekst.
    { tekst: "Kies een thema", actie: "dossier_aanvullen", commando: { naam: "thema", hulp: "Kies het thema van het werkgebied" } },
    { tekst: "Stel deelvragen voor", actie: "deelvragen_voorstellen", commando: { naam: "deelvragen", hulp: "Lex stelt deelvragen voor bij de analysevraag" } },
    // De bronselectie per deelvraag (spoor J): beginnen, of verder waar je was – ook in een ander gesprek. Er is
    // geen losse zoekknop meer: de bronselectie zoekt zelf.
    { tekst: "Bepaal de bronnen per deelvraag", actie: "bronselectie", commando: { naam: "bronnen", hulp: "De bronselectie per deelvraag: beginnen of verder waar je was" } },
    // Zelf een bepaling toevoegen: Lex zoekt haar op en toont de tekst (geen zoekvenster op het artefact).
    { tekst: "Noem een bepaling", actie: "bepaling_toevoegen", commando: { naam: "bepaling", hulp: "Noem zelf een bepaling; Lex zet haar als voorstel in het paneel" } },
    { tekst: "Annoteer de bepalingen van de deelvragen", actie: "deelvragen_annoteren", commando: { naam: "annoteer-deelvragen", hulp: "Annoteer alleen de bronnen onder de deelvragen (eerst een bevestiging)" } },
    { tekst: "Annoteer wat nog niet geannoteerd is", actie: "werkgebied_annoteren", commando: { naam: "annoteer", hulp: "Annoteer de nieuwe bepalingen van het werkgebied (eerst een bevestiging)" } },
    { tekst: "Stel begrippen voor", actie: "begrippen_voorstellen", commando: { naam: "begrippen", hulp: "Lex stelt begrippen voor uit de annotaties" } },
    { tekst: "Denk mee over de begrippen", actie: "begrippen_meedenken", commando: { naam: "meedenken", hulp: "Lex denkt mee over twijfelparen en definities (eerst een bevestiging)" } },
    // De begrippen uitwerken als regie: per begrip dat nog niet af is een deelgesprek, zoals annoteren per deelvraag.
    { tekst: "Werk alle begrippen uit", actie: "regie_begrippen", commando: { naam: "begrippen-uitwerken", hulp: "Per begrip dat nog niet af is een deelgesprek: definitie, uitleg, toelichting, voorbeelden en relaties als voorstel (eerst een voorstel met de kosten)" } },
    // Generieke begrippen (ADR-006): een vraag, geen actie; Lex zoekt ze zelf en koppelen doe je op het artefact.
    { tekst: "Welke generieke begrippen passen bij dit werkgebied?" },
    // De open punten (R3, fase 4a): Lex legt ze voor met de lezingen, de jurist kiest; zonder model.
    // De regie langs het scenario (fase 4d, G11): stap voor stap, per stap de fasen; eerst een voorstel met een knop.
    { tekst: "Werk dit werkgebied uit", actie: "regie_uitwerken", commando: { naam: "uitwerken", hulp: "Stap voor stap langs het happy scenario: bronnen, annoteren, begrippen, regels (eerst een voorstel)" } },
    // Het juridisch scenario aanvullen uit de analyse (fase 5c): het stapvoorstel naast het gesprek, en bij een stap
    // zonder rechtsgevolg één vraag met hoogstens twee markeringen als kandidaat.
    { tekst: "Vul het scenario aan uit de analyse", actie: "scenario_aanvullen", commando: { naam: "scenario-aanvullen", hulp: "Het voorstel uit de relaties naast het gesprek, en een vraag bij een stap zonder rechtsgevolg" } },
    { tekst: "Kies een lezing", actie: "kies_lezing", commando: { naam: "kies-lezing", hulp: "De open punten van het werkgebied: kies per punt een lezing" } },
    // De dekking als controle achteraf: hebben de deelvragen een bron en een geaccordeerd begrip?
    { tekst: "Hoe staat de dekking ervoor?", actie: "dekking", commando: { naam: "dekking", hulp: "Hebben de deelvragen een bron en een geaccordeerd begrip?" } },
    // De afleidingsregels (activiteit 3b, R5): de regels-agent werkt in code; een conceptregel accordeert de jurist.
    { tekst: "Welke afleidingsregels heeft dit werkgebied nodig?", actie: "regels_inventariseren", commando: { naam: "inventaris-regels", hulp: "Lex zet per uitvoer de dragers en de stand op een rij" } },
    { tekst: "Stel regels voor", actie: "regels_voorstellen", commando: { naam: "regels-voorstellen", hulp: "Lex legt voorstelkaartjes op de tab Regels, van onder naar boven" } },
    { tekst: "Toets de regels op volledigheid", actie: "regels_toetsen", commando: { naam: "regels-toetsen", hulp: "Welke gaten hebben de regels en de keten?" } },
    { tekst: "Toets de uitsluiting", actie: "regels_uitsluiting", commando: { naam: "uitsluiting", hulp: "Sluiten de gevallen van de regels elkaar uit?" } },
  ],
  deelvraag: [
    // Eerst de vraag zelf, dan haar bronnen.
    { tekst: "Formuleer scherper", actie: "deelvraag_herformuleren", commando: { naam: "scherper", hulp: "Lex stelt een scherpere formulering voor" } },
    { tekst: "Splits deze deelvraag", actie: "deelvraag_splitsen", commando: { naam: "splits", hulp: "Lex stelt voor de deelvraag te splitsen" } },
    { tekst: "Bepaal de bronnen bij deze deelvraag", actie: "bronselectie", commando: { naam: "bronnen", hulp: "De bronselectie bij deze deelvraag" } },
    { tekst: "Noem een bepaling", actie: "bepaling_toevoegen", commando: { naam: "bepaling", hulp: "Noem zelf een bepaling; Lex zet haar als voorstel in het paneel" } },
    { tekst: "Annoteer de bepalingen hierbij", actie: "deelvragen_annoteren", commando: { naam: "annoteer", hulp: "Annoteer de bronnen onder deze deelvraag (eerst een bevestiging)" } },
    { tekst: "Is deze deelvraag gedekt?", actie: "dekking", commando: { naam: "dekking", hulp: "Heeft deze deelvraag een bron en een geaccordeerd begrip?" } },
  ],
  bron: [
    { tekst: "Waarom hoort deze bepaling bij het werkgebied?" },
    { tekst: "Naar welke bepalingen verwijst deze bepaling?" },
    { tekst: "Bij welke deelvraag hoort deze bepaling?" },
  ],
  kandidaat: [
    { tekst: "Waarom stel je deze bepaling voor?" },
    { tekst: "Naar welke bepalingen verwijst deze bepaling?" },
    { tekst: "Bij welke deelvraag hoort deze bepaling?" },
  ],
  begrip: [
    { tekst: "Werk het begrip volledig uit", actie: "begrip_uitwerken", commando: { naam: "uitwerken", hulp: "Brondefinitie, scherpere definitie en voorbeelden, elk als voorstel" } },
    { tekst: "Zoek de brondefinitie", actie: "brondefinitie", commando: { naam: "brondefinitie", hulp: "Zoek de definitie in de wet, zonder model" } },
    { tekst: "Schrijf de uitleg in B1", actie: "uitleg", commando: { naam: "uitleg", hulp: "Een uitleg in eenvoudige taal, als voorstel" } },
    { tekst: "Geef voorbeelden", actie: "voorbeelden", commando: { naam: "voorbeelden", hulp: "Voorbeelden die er wel en niet onder vallen" } },
    { tekst: "Stel relaties voor", actie: "relaties", commando: { naam: "relaties", hulp: "Relaties met andere begrippen, als voorstel" } },
    { tekst: "Wat is het betekenisverschil met ", invullen: true, commando: { naam: "verschil", hulp: "Zet de vraag klaar; jij noemt het andere begrip" } },
    // De leesronde (fase 5e, G12): wetsgeschiedenis en rechtspraak bij de dragende passages, als voorstel op de kaart.
    { tekst: "Zoek de interpretatie", actie: "interpretatie_zoeken", commando: { naam: "interpretatie", hulp: "Lex leest de wetsgeschiedenis en de rechtspraak; wat hij citeert, komt als voorstel op de kaart (eerst een bevestiging)" } },
  ],
  // Een open punt (G12, fase 5e): Lex leest bij de open toetsen en legt vast wat hij citeert; de keuze blijft van jou.
  open_punt: [
    { tekst: "Onderbouw de lezingen", actie: "lezingen_onderbouwen", commando: { naam: "onderbouw", hulp: "Lex leest de wetsgeschiedenis en de rechtspraak bij de open toetsen (eerst een bevestiging)" } },
    { tekst: "Waarin verschillen de lezingen?" },
  ],
  // Eén juridisch scenario (G10b): graph-qa leest het scenario zelf (`onderwerp.scenario_regels`) en vult dít scenario aan.
  scenario: [
    { tekst: "Vul dit scenario aan uit de analyse", actie: "scenario_aanvullen", commando: { naam: "aanvullen", hulp: "Het voorstel uit de relaties naast het gesprek, en een vraag bij een stap zonder rechtsgevolg" } },
    { tekst: "Wat verandert er juridisch per stap?" },
    { tekst: "Welke deelvragen horen bij de stappen?" },
    { tekst: "Welke varianten op dit scenario zijn er nog?" },
  ],
  // Eén afleidingsregel (ADR-021 bijlage B): Lex werkt de regel uit, alles of per blok, elk als voorstel onder het blok
  // (zoals bij een begrip); daarna de open punten van díé regel.
  regel: [
    { tekst: "Werk de regel volledig uit", actie: "regel_uitwerken", commando: { naam: "uitwerken", hulp: "Gevallen, uitleg, toelichting en voorbeelden, elk als voorstel" } },
    { tekst: "Stel de gevallen op", actie: "regel_gevallen", commando: { naam: "gevallen", hulp: "De gevallen van de regel, als voorstel met de zin en de poort" } },
    { tekst: "Schrijf de uitleg", actie: "regel_uitleg", commando: { naam: "uitleg", hulp: "Een uitleg in eenvoudige taal, als voorstel" } },
    { tekst: "Schrijf de toelichting", actie: "regel_toelichting", commando: { naam: "toelichting", hulp: "Waarom de regel zo luidt, als voorstel" } },
    { tekst: "Geef voorbeelden", actie: "regel_voorbeelden", commando: { naam: "voorbeelden", hulp: "Voorbeelden met de uitvoer van Lex naast de voorspelling van code" } },
    { tekst: "Zoek de interpretatie", actie: "interpretatie_zoeken", commando: { naam: "interpretatie", hulp: "Lex leest de wetsgeschiedenis en de rechtspraak; wat hij citeert, komt als voorstel op de kaart (eerst een bevestiging)" } },
    { tekst: "Kies een lezing", actie: "kies_lezing", commando: { naam: "kies-lezing", hulp: "De open punten van deze regel: kies per punt een lezing" } },
    { tekst: "Op welke formuleringen rust deze regel?" },
    { tekst: "Welke gaten heeft deze regel nog?" },
  ],
};

/** Een suggestie van het werkgebied, bij haar actie: de artefacten nemen ze over, met dezelfde tekst en hetzelfde commando. */
function vanWerkgebied(...acties: VraagLexActie[]): Suggestie[] {
  return acties.map((a) => SUGGESTIES.werkgebied.find((s) => s.actie === a)!);
}

/** Per artefact van het werkgebied wat erbij hoort: de suggesties van het werkgebied voor dat deel van het werk, en een paar
 *  vragen. Een `Record` op `ArtefactSoort`: een nieuw artefact zonder suggesties breekt de typecheck. */
const ARTEFACT_SUGGESTIES: Record<ArtefactSoort, Suggestie[]> = {
  dossier: [...vanWerkgebied("dossier_aanvullen"), SUGGESTIES.werkgebied[1], ...vanWerkgebied("deelvragen_voorstellen"),
    { tekst: "Is de analysevraag scherp genoeg?" }],
  // Opstellen gaat via de vraagkaart van de intake: graph-qa herkent de vraag in een werkgebied (`is_scenariovraag`).
  scenarios: [{ tekst: "Stel het juridisch scenario op" }, ...vanWerkgebied("scenario_aanvullen", "regie_uitwerken"),
    { tekst: "Welke varianten op het happy scenario zijn er nog?" }],
  bronselectie: [...vanWerkgebied("bronselectie", "bepaling_toevoegen", "dekking")],
  annotaties: [...vanWerkgebied("deelvragen_annoteren", "werkgebied_annoteren"), { tekst: "Welke markeringen vragen nog aandacht?" }],
  begrippen: [...vanWerkgebied("begrippen_voorstellen", "regie_begrippen", "begrippen_meedenken"),
    { tekst: "Welke generieke begrippen passen bij dit werkgebied?" }],
  regels: [...vanWerkgebied("regels_inventariseren", "regels_voorstellen", "regels_toetsen", "regels_uitsluiting", "kies_lezing")],
  "open-punten": [...vanWerkgebied("kies_lezing"), { tekst: "Welke open punten houden de regels nog tegen?" }],
};

export const MODULES: { markering: Module<Markering>; bepaling: Module<Bepaling>; stuk: Module<Stuk> }
  & Record<ObjectSoort, Module<Object_>> = {
  markering: MARKERING,
  bepaling: BEPALING,
  stuk: STUK,
  deelvraag: objectModule(() => SUGGESTIES.deelvraag),
  bron: objectModule(() => SUGGESTIES.bron),
  kandidaat: objectModule(() => SUGGESTIES.kandidaat),
  open_punt: objectModule(() => SUGGESTIES.open_punt),
  scenario: objectModule(() => SUGGESTIES.scenario),
  regel: objectModule(() => SUGGESTIES.regel),
  artefact: { ...objectModule((o) => isArtefactSoort(o.id) ? ARTEFACT_SUGGESTIES[o.id] : SUGGESTIES.werkgebied),
    over: (o) => (isArtefactSoort(o.id) ? ARTEFACT_LABEL[o.id] : o.label).toLowerCase() },
  // Bij een leeg veld (`veld`) eerst de suggestie die precies dat veld aanvult.
  begrip: objectModule((o) => o.veld === "uitleg"
    ? [...SUGGESTIES.begrip.filter((s) => s.actie === "uitleg"), ...SUGGESTIES.begrip.filter((s) => s.actie !== "uitleg")]
    : SUGGESTIES.begrip),
  werkgebied: objectModule((o) => o.veld && o.veld in VELD_ZIN
    ? [{ tekst: VELD_ZIN[o.veld as DossierVeld], actie: VELD_ACTIE[o.veld as DossierVeld] ?? "dossier_aanvullen" },
      ...SUGGESTIES.werkgebied]
    : SUGGESTIES.werkgebied),
};

/** De suggesties van het werkgebied, voor de werkplek in een werkgebied zonder ander onderwerp. */
export const werkgebiedSuggesties = (): Suggestie[] => SUGGESTIES.werkgebied;

/** *Bespreek met Lex* op een overzicht (9 dec 2026): er is nog geen object, dus geen onderwerp. De knop opent een vers
 *  gesprek (`?start=<overzicht>`) met de suggesties van dat overzicht boven het invoerveld, tot de eerste beurt.
 *  *Stel een nieuw werkgebied samen* is een gewone vraag: graph-qa herkent hem in code (`is_werkgebiedvraag`) en start
 *  de vraagkaarten. */
export type OverzichtPagina = "werkgebieden";
const OVERZICHT_SUGGESTIES: Record<OverzichtPagina, Suggestie[]> = {
  werkgebieden: [
    { tekst: "Stel een nieuw werkgebied samen" },
    { tekst: "Hoe baken ik een werkgebied af?" },
  ],
};
export const overzichtSuggesties = (o: OverzichtPagina): Suggestie[] => OVERZICHT_SUGGESTIES[o];
export const overzichtUrl = (o: OverzichtPagina) => `/workbench?start=${o}`;

/** Het onderwerp van *Bespreek met Lex* op een artefact van het werkgebied (de pagina en het paneel naast het gesprek): één
 *  afbeelding, zodat elk artefact zijn eigen suggesties krijgt en niet die van het hele werkgebied. */
export function artefactOnderwerp(werkgebiedId: string, soort: ArtefactSoort): Onderwerp {
  return { soort: "artefact", werkgebied_id: werkgebiedId, id: soort, label: ARTEFACT_LABEL[soort] };
}

/** Waar de suggesties van een soort onderwerp te krijgen zijn, voor `/help` (`lib/commandos.ts`). Een `Record` op de soort: een
 *  nieuwe soort onderwerp breekt hier de typecheck tot hij erbij staat. De markering heeft alleen vragen, geen commando's. */
const WAAR: Record<Exclude<OnderwerpSoort, "markering">, { titel: string; reden: string; voorbeeld: Onderwerp }> = {
  werkgebied: { titel: "In een werkgebied", reden: "alleen in een werkgebied",
    voorbeeld: { soort: "werkgebied", werkgebied_id: "", id: "", label: "" } },
  deelvraag: { titel: "Bij een deelvraag", reden: "alleen met Vraag Lex bij een deelvraag",
    voorbeeld: { soort: "deelvraag", werkgebied_id: "", id: "", label: "" } },
  begrip: { titel: "Bij een begrip", reden: "alleen met Vraag Lex bij een begrip",
    voorbeeld: { soort: "begrip", werkgebied_id: "", id: "", label: "" } },
  bron: { titel: "Bij een bron", reden: "alleen met Vraag Lex bij een bron van het werkgebied",
    voorbeeld: { soort: "bron", werkgebied_id: "", id: "", label: "" } },
  kandidaat: { titel: "Bij een kandidaat", reden: "alleen met Vraag Lex bij een voorgestelde bron",
    voorbeeld: { soort: "kandidaat", werkgebied_id: "", id: "", label: "" } },
  bepaling: { titel: "Bij een bepaling", reden: "alleen met Vraag Lex bij een bepaling",
    voorbeeld: { soort: "bepaling", bron_iri: "", label: "" } },
  open_punt: { titel: "Bij een open punt", reden: "alleen met Vraag Lex bij een open punt",
    voorbeeld: { soort: "open_punt", werkgebied_id: "", id: "", label: "" } },
  stuk: { titel: "Bij een stuk", reden: "alleen met Vraag Lex bij een stuk uit een bron naast de wet",
    voorbeeld: { soort: "stuk", connector: "", stuk_id: "", label: "" } },
  scenario: { titel: "Bij een juridisch scenario", reden: "alleen met Vraag Lex bij een scenario",
    voorbeeld: { soort: "scenario", werkgebied_id: "", id: "", label: "" } },
  regel: { titel: "Bij een afleidingsregel", reden: "alleen met Vraag Lex bij een regel",
    voorbeeld: { soort: "regel", werkgebied_id: "", id: "", label: "" } },
  artefact: { titel: "Bij een artefact", reden: "alleen met Bespreek met Lex bij een artefact van het werkgebied",
    voorbeeld: { soort: "artefact", werkgebied_id: "", id: "regels", label: "" } },
};

export interface CommandoContext {
  soort: Exclude<OnderwerpSoort, "markering">;
  titel: string;
  /** Waarom de commando's van deze context elders niet in het menu staan. */
  reden: string;
  suggesties: Suggestie[];
}

/** Elke context met zijn suggesties, uit dezelfde modules als de rij boven het veld en het commandomenu. */
export function commandoContexten(): CommandoContext[] {
  return (Object.keys(WAAR) as (keyof typeof WAAR)[]).map((soort) => {
    const { titel, reden, voorbeeld } = WAAR[soort];
    return { soort, titel, reden, suggesties: suggestiesVan(voorbeeld) };
  });
}

/** Een object uit een werkgebied (geen markering, bepaling of stuk): alleen dat kent een actie. */
export function isObjectOnderwerp(o: Onderwerp | undefined): o is Object_ {
  return !!o && o.soort !== "markering" && o.soort !== "bepaling" && o.soort !== "stuk";
}

function module(o: Onderwerp): Module<Onderwerp> {
  return MODULES[o.soort] as Module<Onderwerp>;
}

export const chipTekst = (o: Onderwerp) => module(o).chip(o);
export const suggestiesVan = (o: Onderwerp) => module(o).suggesties(o);
export const verzoekVan = (o: Onderwerp) => module(o).verzoek(o);
export const overVan = (o: Onderwerp) => module(o).over(o);

/** Een klik op een suggestie met een actie: geen context en geen doel, wel het onderwerp – graph-qa haalt
 *  het werkgebied daaruit als de werkplek er nog niet in staat. */
export function actieVerzoek(o: Object_ | Bepaling, actie: VraagLexActie) {
  return { actie, ...(verzoekVan(o) as Extract<OnderwerpVerzoek, { onderwerp: unknown }>) };
}

// --- Buiten de werkplek: naar het gesprek met het onderwerp klaar ---------------------------------------

const SOORTEN: ObjectSoort[] = ["deelvraag", "bron", "kandidaat", "begrip", "werkgebied", "open_punt", "scenario", "regel", "artefact"];
const ID = /^[A-Za-z0-9-]{1,64}$/;

const BRON_IRI = /^urn:bwb:[A-Za-z0-9:._-]{1,200}$/;
const CONNECTOR = /^[a-z_]{1,40}$/;
const STUK_ID = /^[A-Za-z0-9:._-]{1,120}$/;

/** `/workbench?werkgebied=<id>&vraag=<soort>:<id>&vraag_label=<label>`: een vers gesprek in het
 *  werkgebied, met de chip al gezet. Een bepaling heet daar `vraag=bepaling&vraag_bron=<urn:bwb:…>`, een stuk
 *  `vraag=stuk&vraag_connector=…&vraag_stuk=…`, met het werkgebied alleen als ze erin staan. Een markering heeft hier
 *  geen weg: daarvoor is het paneel (`null`). */
export function vraagUrl(o: Onderwerp): string | null {
  if (o.soort === "markering") return null;
  if (o.soort === "bepaling" || o.soort === "stuk") {
    const qs = new URLSearchParams(o.werkgebied_id ? { werkgebied: o.werkgebied_id } : {});
    qs.set("vraag", o.soort);
    if (o.soort === "bepaling") qs.set("vraag_bron", o.bron_iri);
    else { qs.set("vraag_connector", o.connector); qs.set("vraag_stuk", o.stuk_id); }
    if (o.label) qs.set("vraag_label", o.label.slice(0, 200));
    return `/workbench?${qs}`;
  }
  const qs = new URLSearchParams({ werkgebied: o.werkgebied_id, vraag: `${o.soort}:${o.id || o.werkgebied_id}` });
  if (o.label) qs.set("vraag_label", o.label.slice(0, 200));
  if ((o.soort === "werkgebied" || o.soort === "begrip") && o.veld) qs.set("vraag_veld", o.veld);
  return `/workbench?${qs}`;
}

const VELDEN = new Set<string>(Object.keys(VELD_ZIN));

type Zoek = { get(naam: string): string | null };
type UrlOnderwerp = Exclude<Onderwerp, Markering>;
const param = (zoek: Zoek, naam: string) => zoek.get(naam) ?? "";

/** Het overzicht uit `?start=`; alleen de vaste waarden tellen. `werkgebied` is de link van vóór 9 dec 2026, toen de
 *  werkplek een vraag klaarzette. */
export function overzichtUitUrl(zoek: Zoek): OverzichtPagina | null {
  const start = param(zoek, "start");
  return start === "werkgebieden" || start === "werkgebied" ? "werkgebieden" : null;
}

/** Het onderwerp uit de URL van de werkplek, of `null` als het er niet (geldig) staat. */
export function onderwerpUitUrl(zoek: Zoek): UrlOnderwerp | null {
  const vraag = param(zoek, "vraag");
  const werkgebied = param(zoek, "werkgebied");
  const label = param(zoek, "vraag_label").slice(0, 200);
  const wg = werkgebied && ID.test(werkgebied) ? { werkgebied_id: werkgebied } : {};
  if (vraag === "bepaling") {
    const bron = param(zoek, "vraag_bron");
    return BRON_IRI.test(bron) ? { soort: "bepaling", bron_iri: bron, label, ...wg } : null;
  }
  if (vraag === "stuk") {
    const connector = param(zoek, "vraag_connector"), stuk = param(zoek, "vraag_stuk");
    return CONNECTOR.test(connector) && STUK_ID.test(stuk) ? { soort: "stuk", connector, stuk_id: stuk, label, ...wg } : null;
  }
  return objectUitUrl(vraag, werkgebied, label, param(zoek, "vraag_veld"));
}

/** Een object uit een werkgebied: `vraag=<soort>:<id>`, met het werkgebied verplicht. */
function objectUitUrl(vraag: string, werkgebied: string, label: string, veld: string): UrlOnderwerp | null {
  const [soort, id] = vraag.split(":");
  if (!SOORTEN.includes(soort as ObjectSoort) || !ID.test(id ?? "") || !ID.test(werkgebied)) return null;
  if (soort === "artefact" && !isArtefactSoort(id)) return null;
  return {
    soort: soort as ObjectSoort, werkgebied_id: werkgebied, id: soort === "werkgebied" ? "" : id, label,
    ...(soort === "werkgebied" && VELDEN.has(veld) ? { veld: veld as DossierVeld } : {}),
    ...(soort === "begrip" && veld === "uitleg" ? { veld: "uitleg" as const } : {}),
  };
}


// --- Lex gaat zelf verder ---------------------------------------------------------------------------

/** Een vervolgstap die Lex na een beurt zelf aankondigt (`opgeslagen.vervolg`, graph-qa `beurt.py`): na *Werkgebied
 *  aanmaken* de bronselectie per deelvraag. De werkplek stuurt hem als een klik op de suggestie met die actie, één
 *  keer en alleen live; na herladen start er niets vanzelf. */
export interface Vervolg { actie: "bronselectie"; werkgebied_id: string }

export const VERVOLG_TEKST: Record<Vervolg["actie"], string> = {
  bronselectie: "Bepaal de bronnen per deelvraag",
};

export function parseVervolg(ruw: unknown): Vervolg | undefined {
  const r = (ruw ?? {}) as Record<string, unknown>;
  return r.actie === "bronselectie" && typeof r.werkgebied_id === "string" && /^[A-Za-z0-9-]{1,64}$/.test(r.werkgebied_id)
    ? { actie: "bronselectie", werkgebied_id: r.werkgebied_id } : undefined;
}
