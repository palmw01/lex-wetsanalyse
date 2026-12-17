/** De uitleg van de methode Wetsanalyse die `/wetsanalyse` opent (`components/methode/WetsanalyseUitleg.tsx`).
 *
 *  **Alle stappen van de methode, los van wat Lex kan** (besluit gebruiker 5 dec 2026): de indeling van de Leidraad
 *  Wetsanalyse, met vier startactiviteiten (a–d) en zes hoofdactiviteiten met hun deelactiviteiten (1a–1g, 2a–2c, 3a–3d,
 *  4a–4b). Het boek noemt dezelfde zes hoofdactiviteiten stappen (`.claude/skills/wetsanalyse/references/bronnen.md`,
 *  §*De zes stappen van het boek*). Per deelactiviteit staat erbij of Lex hem ondersteunt (`lex`); wat Lex niet doet,
 *  blijft in de uitleg staan.
 *
 *  De tekst is in eigen woorden, naar de methode-skill (`SKILL.md` en de `references/`) en de indeling van de Leidraad en
 *  de Handleiding. Het boek en de BRM-readers zijn van derden en staan hier niet letterlijk in.
 *
 *  Bewust een module **zonder** `"use client"` en zonder React: de rekenkern is zo te testen
 *  (`lib/wetsanalyseUitleg.test.ts`). */

import { JAS_KLASSEN } from "./jas";

/** De parameter waarmee het venster openstaat: `?wetsanalyse=<stap>`, ook na herladen of via een link. */
export const WETSANALYSE_PARAM = "wetsanalyse";

/** Een icoon van de overzichtsplaat; de tekening staat in `components/ui/Icoon.tsx` (`METHODE_ICOON` in de component). */
export type IcoonNaam =
  | "vlag" | "lagen" | "takenlijst" | "team" | "richten" | "markeerstift" | "boek" | "schild" | "beleid" | "netwerk"
  | "aanhaling" | "oog" | "persoon";

/** Of Lex een deelactiviteit ondersteunt: helemaal, voor een deel, of (nog) niet. */
export type Mate = "ja" | "deels" | "nee";

export const MATE_LABEL: Record<Mate, string> = {
  ja: "In Lex",
  deels: "Deels in Lex",
  nee: "Niet in Lex",
};

export interface Deelactiviteit {
  /** De code zoals de methode hem gebruikt ("b", "2a"), of leeg als de hoofdactiviteit geen deelactiviteiten kent. */
  code: string;
  titel: string;
  /** Eén of twee zinnen: wat je doet. */
  kort: string;
  /** Wat erbij hoort, als lijst; uitklapbaar. */
  detail?: readonly string[];
  /** Een klein voorbeeld (eigen woorden of een zelfgekozen geval), uitklapbaar. */
  voorbeeld?: string;
  /** Toon de dertien JAS-klassen met hun kleur en omschrijving. */
  klassen?: boolean;
  /** Of Lex dit ondersteunt. */
  lex: Mate;
  /** Hoe Lex helpt, of waar het werk dan gebeurt; één zin. */
  lexUitleg: string;
  /** Het icoon op de overzichtsplaat (alleen de startactiviteiten staan daar elk apart). */
  icoon?: IcoonNaam;
}

export interface Stap {
  /** De waarde van `?wetsanalyse=`. */
  key: string;
  /** Het label in het bolletje van de processtroom ("a–d", "1"). */
  nummer: string;
  /** Wat erboven staat in de uitleg ("Startactiviteiten", "Hoofdactiviteit 2"). */
  soort: string;
  titel: string;
  /** Eén woord onder het bolletje. */
  kortTitel: string;
  /** De alinea bovenaan de uitleg. */
  inleiding: string;
  /** Eén korte zin op de overzichtsplaat. */
  samenvatting: string;
  /** Het icoon op de overzichtsplaat. */
  icoon: IcoonNaam;
  /** Wat de stap oplevert. */
  oplevert: string;
  delen: readonly Deelactiviteit[];
}

export const STAPPEN = [
  {
    key: "start",
    samenvatting: "Waarom, wat voor project, welke activiteiten en wie.",
    icoon: "vlag",
    nummer: "a–d",
    soort: "Startactiviteiten",
    titel: "Het traject inrichten",
    kortTitel: "Start",
    inleiding:
      "Voordat de analyse begint, richt je het traject in: waarom de analyse er komt, wat voor project het is, welke " +
      "activiteiten je daarvoor nodig hebt en wie er meedoen. Zo kies je bewust hoe breed en hoe diep je gaat.",
    oplevert: "De aanleiding, context en doel, de projecttypologie, de gekozen activiteiten en het team.",
    delen: [
      {
        code: "a", icoon: "vlag", titel: "Aanleiding, context en doel",
        kort: "Waarom de analyse er komt (een reden, geen doel), waar ze landt, en wat het resultaat mogelijk moet maken.",
        detail: [
          "Aanleiding: bijvoorbeeld nieuwe of gewijzigde wetgeving die een proces raakt, bestaande IT vernieuwen, een handmatig proces digitaliseren, gegevensuitwisseling of wetgeving helpen opstellen.",
          "Context: wie erom vraagt, welk proces of systeem het raakt en wat al bekend is; feiten, geen wensen.",
          "Doel van de analyse: wat het resultaat mogelijk moet maken, zoals IT-specificaties, een nieuw of aangepast uitvoeringsproces, of wetgeving. Niet te verwarren met het doel van de wet.",
        ],
        lex: "ja", lexUitleg: "Lex vraagt dit met vraagkaarten zodra je zegt dat je een wetsanalyse wilt uitvoeren.",
      },
      {
        code: "b", icoon: "lagen", titel: "Projecttypologie",
        kort: "Wat voor soort project het is, bijvoorbeeld de rechtmatigheid van bestaande IT borgen, een volledige vernieuwing of de impact van een wetswijziging bepalen.",
        lex: "ja",
        lexUitleg: "Een keuze in het blok Startactiviteiten van het werkgebied. Ze staat in het rapport, maar verandert het advies over de activiteiten niet.",
      },
      {
        code: "c", icoon: "takenlijst", titel: "Activiteiten kiezen",
        kort: "Op basis van a en b kies je welke hoofd- en deelactiviteiten minimaal nodig zijn, en je onderbouwt het als je meer doet.",
        lex: "ja", lexUitleg: "Lex adviseert de minimale set bij de aanleiding; jij neemt hem over of wijkt af met een reden, en de regie van Lex volgt die set.",
      },
      {
        code: "d", icoon: "team", titel: "Het multidisciplinaire team",
        kort: "Welke disciplines meedoen, zoals juristen, gegevens- en processpecialisten, architecten en een regelanalist, afgestemd op a tot en met c.",
        lex: "nee", lexUitleg: "Stel je zelf samen; Lex kent geen teamrollen.",
      },
    ],
  },
  {
    key: "werkgebied",
    samenvatting: "Hoofdvraag, deelvragen, scenario's en de primaire bronnen.",
    icoon: "richten",
    nummer: "1",
    soort: "Hoofdactiviteit 1",
    titel: "Werkgebied bepalen",
    kortTitel: "Werkgebied",
    inleiding:
      "Het werkgebied legt vast wát je onderzoekt, voordat je beslist welke bronnen daarbij horen. Wie bronnen kiest voordat " +
      "de vraag scherp is, analyseert wat toevallig gevonden werd in plaats van wat nodig is. De volgorde van 1b–1c en 1d " +
      "mag in de praktijk wisselen.",
    oplevert: "Een hoofdvraag met deelvragen, praktijkvoorbeelden en scenario's, en per deelvraag de primaire juridische bronnen.",
    delen: [
      {
        code: "1a", titel: "Hoofdvraag formuleren",
        kort: "Eén vraag of taak waarop de analyse antwoord geeft: concreet genoeg om te weten wanneer hij beantwoord is.",
        voorbeeld: "Wanneer is een belastingaanslag invorderbaar, en wat verandert er als de belastingschuldige bezwaar maakt?",
        lex: "ja", lexUitleg: "De analysevraag van het werkgebied.",
      },
      {
        code: "1b", titel: "Praktijkvoorbeeld beschrijven",
        kort: "Minstens één gangbaar geval dat de vraag concreet maakt; daarna variaties, van vaak naar minder vaak.",
        lex: "ja", lexUitleg: "Het werkgebied draagt de praktijkvoorbeelden als lijst, van gangbaar naar zeldzaam; Lex verzint er geen.",
      },
      {
        code: "1c", titel: "Juridische scenario's opstellen",
        kort: "Het praktijkvoorbeeld als reeks juridisch relevante gebeurtenissen, te beginnen met het meest gangbare scenario.",
        lex: "ja", lexUitleg: "Een scenario met stappen in het werkgebied, het happy scenario eerst; Lex zet het praktijkvoorbeeld om in een eerste opzet.",
      },
      {
        code: "1d", titel: "Deelvragen formuleren",
        kort: "Samen dekken ze de hoofdvraag, en elke deelvraag gaat over één onderwerp. Leg ook vast wat er bewust buiten valt.",
        lex: "ja", lexUitleg: "Lex stelt deelvragen voor, scherpt ze aan of splitst ze; jij neemt ze over.",
      },
      {
        code: "1e", titel: "Deelvragen aan gebeurtenissen koppelen",
        kort: "Verbind elke deelvraag met de gebeurtenissen uit de scenario's waar ze over gaat.",
        lex: "ja", lexUitleg: "Elke deelvraag hangt aan een stap van het scenario; de controle meldt deelvragen zonder stap en stappen zonder deelvraag.",
      },
      {
        code: "1f", titel: "Primaire juridische bronnen verzamelen",
        kort: "De wet- en regelgeving en beleidsregels die rechtstreeks gelden. Wetsgeschiedenis en rechtspraak zijn interpretatiebronnen, geen primaire bronnen.",
        detail: [
          "Begin bij het hoogste niveau en volg de grondslag naar lagere regelgeving.",
          "Volg alleen de verwijzingen die je nodig hebt; een bron die je niet kon lezen is een open punt, geen bewijs dat er niets staat.",
        ],
        lex: "ja", lexUitleg: "Het zoekbereik van het werkgebied, en Lex zoekt bepalingen in de kennisgraaf.",
      },
      {
        code: "1g", titel: "Deelvragen en gebeurtenissen aan bronnen koppelen",
        kort: "Per deelvraag de bepalingen die je analyseert, en die je alleen als context leest.",
        lex: "ja", lexUitleg: "De bronselectie per deelvraag: Lex stelt voor, jij neemt op of sluit uit.",
      },
    ],
  },
  {
    key: "structuur",
    samenvatting: "Markeren, classificeren in het JAS en de samenhang.",
    icoon: "markeerstift",
    nummer: "2",
    soort: "Hoofdactiviteit 2",
    titel: "Juridische structuur zichtbaar maken",
    kortTitel: "Structuur",
    inleiding:
      "Je ontleedt de bepalingen, markeert de formuleringen die een juridische functie dragen en geeft ze een klasse uit " +
      "het Juridisch Analyseschema (JAS). Daarna leg je vast hoe ze samenhangen. Hier begint de feitelijke analyse, " +
      "meestal bij de eerste gebeurtenis van het meest gangbare scenario.",
    oplevert: "Per bepaling de markeringen met hun klasse, en per centrale klasse een diagram van de samenhang.",
    delen: [
      {
        code: "2a", titel: "Markeren",
        kort: "Baken de formuleringen af die bij elkaar horen. Markeringen mogen overlappen als ze een andere functie dragen.",
        detail: [
          "Ontleed eerst de grammatica: onderwerp, gezegde, actor, modaliteit, ontkenning en het bereik van bijzinnen.",
          "Het grammaticale onderwerp is niet vanzelf de juridische actor, en “kan” is niet vanzelf een bevoegdheid.",
          "Markeer de hele normformulering met partij of object, niet een los gezegde als “is verplicht”.",
        ],
        lex: "ja", lexUitleg: "Lex stelt de markeringen voor; jij accordeert, past aan of wijst af.",
      },
      {
        code: "2b", titel: "Classificeren",
        kort: "Geef elke markering één van de dertien JAS-klassen. Bij twijfel noteer je een alternatief met de reden.",
        klassen: true,
        lex: "ja", lexUitleg: "Lex stelt de klasse voor, met twijfel in geel.",
      },
      {
        code: "2c", titel: "Samenhang in een diagram",
        kort:
          "Begin bij een centrale klasse (rechtsbetrekking, rechtsfeit of afleidingsregel) en verbind de markeringen eraan; " +
          "het diagram toont die samenhang.",
        detail: [
          "Een rol, zoals rechthebbende of plichthebbende, hoort bij de relatie, niet bij de markering.",
          "Noemt de tekst maar één partij, maak de andere dan expliciet met de bepaling waaruit ze volgt, of schrijf “onbekend”.",
        ],
        lex: "ja", lexUitleg: "De relaties en de tab Diagram bij een annotatie.",
      },
    ],
  },
  {
    key: "betekenis",
    samenvatting: "Begrippen en afleidingsregels, herleidbaar tot de bron.",
    icoon: "boek",
    nummer: "3",
    soort: "Hoofdactiviteit 3",
    titel: "Betekenis vaststellen",
    kortTitel: "Betekenis",
    inleiding:
      "Voor elke geclassificeerde formulering leg je de betekenis vast: een begrip, en waar nodig de afleidingsregels die " +
      "het afleiden. Hoofdactiviteit 3 tot en met 6 lopen in de praktijk vaak in één adem door, per formulering of per groep.",
    oplevert: "Begrippen met definitie, voorbeelden en relaties, afleidingsregels, en de koppeling met de bronnen.",
    delen: [
      {
        code: "3a", titel: "Begrippen",
        kort: "Een begripsnaam met definitie, voorbeelden als stelling (waar of niet waar), kenmerken en relaties met andere begrippen.",
        detail: [
          "Een begrip is een uitkomst van de analyse, geen wettelijke definitie, en bestaat niet zonder grondslag in een markering.",
          "Letterlijk uit de bron gaat voor samengesteld uit fragmenten, en dat voor zelf geformuleerd.",
          "Een uitleg schrijf je op taalniveau B1; een kenmerk dat alleen waar of onwaar kan zijn, krijgt een eigen begrip.",
        ],
        lex: "ja", lexUitleg: "Lex stelt begrippen voor en werkt ze uit; het begrippenkader volgt NL-SBB.",
      },
      {
        code: "3b", titel: "Afleidingsregels",
        kort: "Berekeningen, beslissingen, specialisaties en voorwaarden scherp vastleggen, met de begrippen als bouwstenen.",
        detail: [
          "Per uitvoer één regel; verschilt het per geval, dan een beslistabel met rijen die elkaar uitsluiten.",
          "Houd regels klein: een voorwaarde die zelf iets afleidt, wordt een eigen regel met een eigen begrip.",
        ],
        voorbeeld: "Bepalen of een aanslag invorderbaar is: ja, als de betalingstermijn is verstreken en er geen uitstel loopt.",
        lex: "ja", lexUitleg: "Lex stelt afleidingsregels voor in natuurlijke taal (geen RegelSpraak).",
      },
      {
        code: "3c", titel: "Scenario's bijwerken",
        kort: "Breid de juridische scenario's uit hoofdactiviteit 1 uit en vul ze aan met wat de analyse opleverde.",
        lex: "ja", lexUitleg: "Lex stelt de toestand en de rechtsgevolgen per stap voor uit de relaties, vraagt bij een gat, en meldt begrippen die in geen stap staan.",
      },
      {
        code: "3d", titel: "Relateren aan de bronnen",
        kort: "Elk begrip en elke regel herleidbaar tot de primaire juridische bron waarop ze rusten.",
        lex: "ja", lexUitleg: "Elk begrip en elke regel draagt de gemarkeerde passages waarop het rust; het traceerbaarheidsoverzicht volgt dat van stap tot bron.",
      },
    ],
  },
  {
    key: "valideren",
    samenvatting: "Toetsen met scenario's en voorbeeldreeksen.",
    icoon: "schild",
    nummer: "4",
    soort: "Hoofdactiviteit 4",
    titel: "Analyseresultaten valideren",
    kortTitel: "Valideren",
    inleiding:
      "Je toetst de begrippen en afleidingsregels uit hoofdactiviteit 3 aan concrete gevallen. Een analyse blijft concept " +
      "tot een jurist haar heeft beoordeeld.",
    oplevert: "Getoetste regels en begrippen, en de gevallen die dat onderbouwen.",
    delen: [
      {
        code: "4a", titel: "Toetsen met scenario's",
        kort: "Geeft elke regel per gebeurtenis de juiste rechtsgevolgen en de juiste nieuwe toestand?",
        lex: "deels", lexUitleg: "Je speelt een scenario na met de geaccordeerde begrippen en regels en oordeelt per stap; Lex rekent de regels daar niet door.",
      },
      {
        code: "4b", titel: "Toetsen met voorbeeldreeksen",
        kort: "Vul de invoer en uitvoer van een regel met waarden en kijk of de uitkomst juridisch klopt en volledig is.",
        detail: [
          "Minstens een normaal geval en een grensgeval, herleid tot de bepalingen.",
          "Legt een voorbeeld een tegenspraak bloot, werk dan terug naar de ontleding.",
        ],
        lex: "ja", lexUitleg: "De voorbeeldtabel bij een afleidingsregel; bij eenvoudige regels rekent Lex de uitkomst uit naast jouw oordeel.",
      },
    ],
  },
  {
    key: "beleid",
    samenvatting: "Interpretaties die nog in beleidsregels moeten.",
    icoon: "beleid",
    nummer: "5",
    soort: "Hoofdactiviteit 5",
    titel: "Ontbrekende beleidsregels signaleren",
    kortTitel: "Beleid",
    inleiding:
      "Bij het vaststellen van de betekenis gebruik je vaak interpretatiebronnen of kennis uit de praktijk. Wat je daaruit " +
      "interpreteert of invult, hoort in beleidsregels te staan; anders rust een resultaat op een memo of een stukje code.",
    oplevert: "De interpretaties en nadere invullingen die nog in beleid moeten, klaar voor de beleidsverantwoordelijken.",
    delen: [
      {
        code: "", titel: "Interpretaties vastleggen voor beleid",
        kort: "Leg elke interpretatie of nadere invulling vast die nog niet in beleid staat, met de vorm die ze nodig heeft.",
        lex: "ja",
        lexUitleg: "Eén lijst open punten per werkgebied, en het rapport levert ze op per geadresseerde, met de vorm; de overdracht zelf gebeurt buiten Lex.",
      },
    ],
  },
  {
    key: "kennismodel",
    samenvatting: "Begrippen, regels en scenario's samen in één model.",
    icoon: "netwerk",
    nummer: "6",
    soort: "Hoofdactiviteit 6",
    titel: "Kennismodel opstellen",
    kortTitel: "Kennismodel",
    inleiding:
      "De begrippen, scenario's en afleidingsregels gaan samen in een kennismodel, zodat de kennis bruikbaar is voor de " +
      "uitvoering, bijvoorbeeld voor IT of werkinstructies.",
    oplevert: "Een kennismodel: modellen, een begrippenlijst, scenario's en validatiegevallen.",
    delen: [
      {
        code: "", titel: "Begrippenlijst",
        kort: "Alle begrippen met hun informatie in één lijst.",
        lex: "ja", lexUitleg: "Het begrippenkader van een werkgebied, als NL-SBB in de kennisgraaf en als export.",
      },
      {
        code: "", titel: "Gegevens-, regel- en procesmodel",
        kort: "De begrippen en regels uitgewerkt tot een gegevensmodel, een regelmodel (bijvoorbeeld in RegelSpraak) en een procesmodel.",
        lex: "nee", lexUitleg: "Lex maakt geen modellen; de regels staan in natuurlijke taal.",
      },
      {
        code: "", titel: "Scenario's en validatiegevallen",
        kort: "De uitgewerkte juridische scenario's en de goedgekeurde gevallen uit de validatie, als verzameling.",
        lex: "ja", lexUitleg: "De scenario's en de voorbeeldreeksen van de afleidingsregels, met het oordeel, staan in het rapport van het werkgebied.",
      },
    ],
  },
] as const satisfies readonly Stap[];

export type StapKey = (typeof STAPPEN)[number]["key"];

/** De mate waarin Lex een hele stap ondersteunt: `ja` als elke deelactiviteit erin zit, `nee` als geen, anders `deels`. */
export function stapMate(stap: Stap): Mate {
  const mates = stap.delen.map((d) => d.lex);
  if (mates.every((m) => m === "ja")) return "ja";
  if (mates.every((m) => m === "nee")) return "nee";
  return "deels";
}

/** De waarde van `?wetsanalyse=` → de stand; zonder parameter `null` (het venster is dicht). Een onbekende waarde opent de
 *  overzichtsplaat, zodat een verouderde link het venster niet stil dicht laat. */
export function standUitParam(waarde: string | null | undefined): VensterStand | null {
  if (waarde == null) return null;
  return STAPPEN.find((s) => s.key === waarde)?.key ?? "overzicht";
}

/** De vorige en volgende stap, voor ‹ › onder de uitleg. */
export function buren(key: StapKey): { vorige?: Stap; volgende?: Stap } {
  const i = STAPPEN.findIndex((s) => s.key === key);
  return { vorige: STAPPEN[i - 1], volgende: STAPPEN[i + 1] };
}

/** Per JAS-klasse wat het is, in één regel (eigen woorden naar de skill, §*De dertien JAS-klassen*). Elke klasse uit
 *  `JAS_KLASSEN` heeft er één (`lib/wetsanalyseUitleg.test.ts`). */
export const KLASSE_UITLEG: Record<(typeof JAS_KLASSEN)[number], string> = {
  Rechtssubject: "Drager van rechten en plichten: een persoon of organisatie.",
  Rechtsobject: "Waar een recht, plicht of rechtsfeit over gaat, fysiek of niet.",
  Rechtsbetrekking: "Een juridische relatie tussen twee partijen: een recht tegenover een plicht.",
  Rechtsfeit: "Een handeling, gebeurtenis of tijdsverloop dat de juridische toestand verandert.",
  Voorwaarde: "Een conditie waaronder iets geldt: “indien”, “mits”, “tenzij”.",
  Afleidingsregel: "Een regel die uit bestaande feiten of waarden een nieuwe afleidt.",
  "Variabele en variabelewaarde": "Een waarde die per geval verschilt, zoals een datum of bedrag.",
  "Parameter en parameterwaarde": "Een waarde die voor iedereen gelijk is, zoals een tarief of drempel.",
  Operator: "Een bewerking, vergelijking of logische verbinding: “vermeerderd met”, “ten minste”.",
  Tijdsaanduiding: "Een tijdstip of tijdvak.",
  Plaatsaanduiding: "Een plaats of gebied.",
  "Delegatiebevoegdheid en delegatie-invulling": "De bevoegdheid om lagere regels te stellen, en de regeling die dat doet.",
  Brondefinitie: "Een definitie die in de wetgeving zelf staat.",
};

/** De drie uitgangspunten die bij elke stap gelden (de skill, §*Drie dingen die altijd gelden*), onderaan de plaat. */
export const UITGANGSPUNTEN = [
  { icoon: "aanhaling", titel: "Brongetrouw", tekst: "Alleen echt opgehaalde wettekst, letterlijk geciteerd en herleidbaar tot artikel en lid." },
  { icoon: "oog", titel: "Twijfel is zichtbaar", tekst: "Een alternatief, een ontbrekende bron of een aanname staat erbij, met een vraag." },
  { icoon: "persoon", titel: "De mens stelt vast", tekst: "Alles blijft concept tot een jurist het heeft beoordeeld." },
] as const satisfies readonly { icoon: IcoonNaam; titel: string; tekst: string }[];

/** Hoeveel kolommen de hoofdactiviteiten op de plaat krijgen bij een plaat van zoveel rem breed (de containerquery
 *  `.methode-plaat-raster` in `app/globals.css`): de pijl staat alleen tussen kaarten op dezelfde rij. */
export const PLAAT_KOLOMMEN = [{ vanaf: 0, kolommen: 1 }, { vanaf: 34, kolommen: 2 }, { vanaf: 50, kolommen: 3 }] as const;

/** Tussen welke hoofdactiviteiten (index op de plaat, 0 = de eerste) een pijl staat bij zoveel kolommen. */
export function plaatPijlen(kolommen: number, aantal = 6): number[] {
  if (kolommen < 2) return [];
  return Array.from({ length: aantal - 1 }, (_, i) => i).filter((i) => i % kolommen !== kolommen - 1);
}

/** De stand van het venster: de overzichtsplaat, of één stap waarop je hebt ingezoomd. */
export type VensterStand = "overzicht" | StapKey;

/** Waar de uitleg op rust, onderaan het venster. */
export const BRON = {
  tekst:
    "In eigen woorden naar de methode Wetsanalyse (Ausems, Bulles & Lokin) en het Juridisch Analyseschema van het ministerie " +
    "van BZK; de indeling in vier startactiviteiten en zes hoofdactiviteiten volgt de Leidraad Wetsanalyse, en het boek " +
    "noemt dezelfde zes stappen.",
  link: { label: "Wetsanalyse en het JAS bij BZK", href: "https://minbzk.github.io/wetsanalyse/" },
  /** Wat de auteurs als mogelijke uitbreiding noemen, maar geen stap van de methode is. */
  opmerking:
    "Het boek oppert nog een zevende stap, bevindingen terugkoppelen aan de wetgever; dat is een ontwikkelpunt en geen " +
    "stap van de methode.",
} as const;
