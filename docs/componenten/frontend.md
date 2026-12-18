# Werking van de frontend (de werkplek)

Hoe elk onderdeel van de frontend (de werkplek) werkt: per domein, keten of scherm het ontwerp, de besluiten en waar het in de code
zit. Dit is een **specificatie die met de code meebeweegt**: wie een onderdeel wijzigt, werkt de beschrijving hier bij.

- De **werkinstructie** (lagen, invarianten, harde regels per onderdeel, commando's) staat in [`frontend/CLAUDE.md`](../../frontend/CLAUDE.md).
- **Draaien, configuratie en endpoints** staan in [`frontend/README.md`](../../frontend/README.md).

Tot 12 dec 2026 stonden deze secties in `frontend/CLAUDE.md`; ze zijn letterlijk verhuisd. Verwijzingen in code en docs naar
"`frontend/CLAUDE.md` §…" vind je hier onder dezelfde kop. Bij twijfel is de code leidend.

## Werkplek – de Lex-pagina (`/workbench`)

> **De agent heet Lex** in beeld: de paginatitel, het label boven elk antwoord (`ThreadRij`), *Vraag
> Lex*, "voorstel van Lex", "Kanttekening van Lex". In de **code** heet alles `graph-qa` (map, image,
> env-vars) en in het **berichtcontract** blijft de rol `assistant` – de naam is presentatie. De
> **`WerkplekHeader`** draagt een begroeting bij het uur (`lib/begroeting.ts`, pas na het mounten –
> de server kent de lokale tijd niet) en een korte zelfbeschrijving; volledig in de lege werkplek, een
> smalle strook met silhouet (`Skyline`, eigen tekening) en tagline zodra er een gesprek is, en op een
> smal scherm dan helemaal weg. De volledige zelfbeschrijving staat in `tools/graph-qa/agent/prompts.py`
> (§IDENTITEIT), de toon in `docs/schrijfrichtlijn-lex.md`.

`app/workbench/page.tsx` → `WerkplekVenster` → `components/werkplek/WorkbenchShell.tsx`: een
volledige chat-app-shell met bovenaan de klikbare testomgeving-strook (naar de disclaimer; `Teststrook`). Het
kruisje klikt hem weg voor de rest van de login (verzoek gebruiker 11 nov 2026): `localStorage` bewaart de sleutel
`<userid>:<loginAt>` die de session-callback als `loginSleutel` op de sessie zet (`lib/teststrook.ts`), dus herladen en
een tweede tab houden hem weg, en een nieuwe login of een ander account brengt hem terug zonder dat uitloggen iets hoeft
te wissen. Geen Escape: het is geen laag. Het gebruikersmenu draagt de voorwaarden niet (besluit gebruiker 16 nov 2026). Browserregressie: `scripts/test-teststrook.mjs`. Er is
**geen globale chrome**: `app/layout.tsx` bevat alleen `Providers`, `{children}` en het
`modal`-slot. De shell-pagina's zetten zelf `h-[100dvh] overflow-hidden`; alles daarbuiten gebruikt
`AuthFrame` (zie §*Buiten de schil*).

- **Links de sidebar** (`AppSidebar` → `GesprekSidebar` + `GesprekLijst`): logo, *Nieuw gesprek*,
  de per gebruiker bewaarde gesprekken en onderin het gebruikersblok, ingedeeld zoals het menu van Claude (besluit gebruiker 16 nov 2026): wie je
  bent, *Instellingen* (het hele venster), *Verbruik*, *Beheer* voor een beheerder, *Feedback geven* en *Uitloggen*, met de
  verbruiksmeter onder je naam. De rondleiding staat in het venster (tab *Rondleiding*). **De gesprekken zijn ingedeeld zoals projecten** (spoor G1,
  `deelIn` in `lib/gesprekGroepen.ts`): per werkgebied een uitklapbare groep met de eigen gesprekken
  (de stand per browser, `leesDicht`/`bewaarDicht`, in try/catch) en een *+* voor een nieuw gesprek in dat
  werkgebied, daaronder *Recente gesprekken* (los) en ingeklapt *Archief*. Elke rij heeft een menu
  (`GesprekActies`, inline onder de rij omdat de lijst scrolt): hernoemen, verplaatsen, naar recente
  gesprekken, archiveren of herstellen, en verwijderen – dat laatste pas na een eigen bevestiging die eerst
  archiveren aanbiedt en zegt dat annotaties, begrippen en werkgebieden blijven. Alles optimistisch met
  herstel bij een fout, en met `metSpoor` (`gesprek_archiveren`, `gesprek_verplaatsen`). Onder `lg` is het een off-canvas drawer via **`Dialog`
  met variant `drawer`** – niet als eigen constructie, want `Dialog` levert de enige focus-trap in de
  codebase; zonder die trap loopt Tab achter de scrim door naar de chat.
- **Rechts het chatvenster** (`WerkplekClient.tsx`): vragen én annotatie, beide als run bij
  graph-qa's unified agent. De thread hydrateert uit het actieve gesprek en **persisteert elke beurt**
  naar de API (`/v1/gesprekken/*`). De shell remount het venster (via `key`) alleen bij echt van
  gesprek wisselen, niet wanneer een verse chat bij de eerste beurt zijn id krijgt – anders breekt de
  stream. De graph-qa `conversation_id` (thread_id) is het `gesprekId`.
- **Wat Lex oplevert is een artefact** (`Bericht.artefact`, `lib/artefact.ts`): `{soort, ref, titel}`
  met soort `annotatie`, `begrippen`, `werkgebied`, `deelvraag`, `begrip`, `bronselectie`, `regie`, `regel`, `regels`,
  `scenario` of `scenarios`. Elke soort heeft een chip in de thread en een paneel
  in dezelfde schil (kolom vanaf 800px, anders een sheet); er staat er één in beeld, de rest als tab ernaast (§*De artefact-werkbank*).
  - **De titel noemt het object zelf, nooit het werkgebied waar het in staat** (besluit gebruiker 7 nov 2026, `artefactKop`
    in `lib/artefact.ts`): een object met een eigen naam (bepaling, begrip, deelvraag, het werkgebied zelf) heeft die naam als
    titel en de soort klein erboven; een verzameling (`VERZAMELING`: begripsvoorstellen, bronselectie, afleidingsregels) heeft
    de soortnaam als titel en geen soortregel. De bewaarde `titel` telt bij een verzameling niet, dus een oud bericht krijgt
    vanzelf de nieuwe titel. Eén namentabel (`ARTEFACT_SOORT_LABEL`) voor chip, `PaneelKop`, de balk *laatste artefact* en het
    `aria-label`; het werkgebied staat al in `ChatKop`. `app/artefactTitels.test.ts` bewaakt het.
  - **annotatie** – het `annotatie`-item met `AnnotatieChip`, dat **`NodeAnnotatiePaneel`** opent
    `AnnotatieTekst` toont de wettekst met de **letterlijke** fragmenten
    (`laagVan` + `MarkeerStuk`, alle markeringen in banen), `ReviewQueue` de beslissingskaarten.
  - **begrippen** – het `artefact`-item met `ArtefactChip`, dat
    **`WerkgebiedArtefactPaneel`** opent: dezelfde `BegripVoorstellen` (`inklapbaar={false}`) als op de tab
    Begrippen, met een link naar het werkgebied. Het oude artefact *Gevonden bepalingen* (`bronnen`) bestaat niet
    meer: `parseArtefact` maakt er de bronselectie van dat werkgebied van (4 nov 2026); de bronverkenner is een pagina. Eén inhoud,
    twee schillen (`werkgebiedArtefactVan` in `lib/artefact.ts`). De voorstellen zijn altijd die van de
    laatste ronde; wijst de chip naar een eerdere (`ref.run_id`), dan zegt het paneel dat.
  - **begrip** (F3d) – een taak van de begrippen-agent op één begrip ("geef voorbeelden van termijn",
    *Werk het begrip volledig uit*) levert `ref: {werkgebied_id, begrip_id, kaart_run_id?, actie?}`. Een
    bericht van vóór F3d droeg dat als `begrippen` mét `begrip_id`; `parseArtefact` maakt er `begrip` van.
    Het paneel is **`BegripCompact`**, om `BegripInhoud`: dezelfde blokken als op de pagina, onder elkaar (spoor N). Je
    leest, bewerkt per blok, beoordeelt passages en accordeert hier. **Geen Lex-knoppen** – dat vraag je in het gesprek.
  - **deelvraag** (F3d) – een taak op één deelvraag (*Formuleer scherper*, *Splits*, en zoeken of dekking
    bij die deelvraag) levert `ref: {werkgebied_id, deelvraag_id}`. **`DeelvraagPaneel`** haalt
    `GET …/deelvragen/{id}` (ook een vervangen deelvraag) en toont de vraag met haar stand, de voorstellen
    van Lex die haar vervangen (`DeelvraagVoorstel` uit `Deelvragen.tsx`, met "Vervangt “…”"), de bronnen en
    begrippen, en `BronnenBijDeelvraag` (de bronselectie van die deelvraag). Overnemen
    vervangt de oude (api): na herladen zegt het paneel "vervangen door …" en opent de opvolger in hetzelfde
    paneel (`onWissel`).
  - **werkgebied** (activiteit 1) – een werkgebied dat Lex met de analist samenstelde: ref
    `{werkgebied_id}`. De chip heet *Werkgebied · bekijken* en opent hetzelfde `WerkgebiedArtefactPaneel`
    met eigen inhoud (`WerkgebiedInhoud`: status en revisie, de **`WerkgebiedSamenvatting`** en *Open het
    werkgebied*) – los van het annotatiepaneel. De samenvatting staat ook bovenaan de werkgebiedpagina
    (één component, F3a): het dossier in de volgorde van `DOSSIER_VELDEN` – aanleiding, context, doel,
    analysevraag, praktijkvoorbeeld, afbakening, een leeg veld als "Nog geen …" –, de actieve deelvragen
    met de voortgang van hun bronselectie (`useBronselectieStand`: `GET …/bronselectie` per revisie, faalt stil) en de
    bronnen met rol *analyseren*. Komt het binnen via `opgeslagen`, dan opent het
    paneel én gaat de werkplek verder in dat werkgebied (`onKiesWerkgebied`; het gesprek wordt eraan gekoppeld, de chatkop noemt het).
  - **regel** en **regels** (ADR-018, R2) – één afleidingsregel (ref `{werkgebied_id, regel_id}`) of de keten van het
    werkgebied (ref `{werkgebied_id}`). Het paneel is `RegelInhoud` (`RegelPaneel`, dezelfde regelkaart als op de pagina)
    of `RegelKeten` (een rij opent de regel in hetzelfde paneel). Een oud bericht `regels` zonder werkgebied is geen
    artefact meer (`parseArtefact`). Zie §*Afleidingsregels*.
  - **De delegatie** (ADR-016 §A5, en de regie van ADR-012) is geen artefact maar een blok op de beurt: `DelegatieBlok`,
    rekenkern `lib/delegatie.ts`. De events `regie` en `regie_taak` worden in de stroomstand (`StroomStand.delegaties`) het
    plan met per subagent de stand (loopt, wacht op antwoord, klaar, afgesloten, niet gelukt, gestopt, mislukt), het
    profiel, het model, de afbakening en de periode, en een link naar het deelgesprek. Zolang de beurt loopt is de stroom
    de bron; daarna, en na herladen, de stand van nu bij de api (`GET /api/delegaties?gesprek_id=`, één verzoek per gesprek
    via `haalDelegaties`, opnieuw na `vergeetDelegaties`). Het bericht draagt alleen de id's (`Bericht.delegaties`, graph-qa
    schrijft ze), zodat een vraag die de jurist later beantwoordde niet als open blijft staan. De sidebar toont de stand per
    deelgesprek uit dezelfde delegaties (`useDelegatieStanden`). Browserregressie: `scripts/test-subagent.mjs`.
  - **De versiekiezer** (deel 2 van de artefacten, `components/ui/VersieKiezer`, rekenkern `lib/artefactVersie.ts`):
    - een versie is de stand direct na een beurt van Lex (`artefact.ref.versie`, api §*Versies van artefacten*);
    - in het slot `onder` van `PaneelKop` staat ‹ *Versie n van m* › en daarachter *Nu*;
    - een chip opent zijn eigen versie; de nieuwste opent als *Nu*, live en bewerkbaar (`beginPlek`);
    - een oudere versie is alleen te lezen, met "Je bekijkt de versie van … · *Ga naar de huidige versie*";
    - het paneel toont niets zolang de kiezer nog niet koos, zodat er nooit even knoppen op een oude versie staan;
    - zonder `ref.versie` (een ouder bericht, een mislukte opname) is er geen kiezer;
    - een paneel krijgt de opname als prop `opname`: het haalt dan niets op en verbergt alles wat iets wijzigt.
      Bij elke soort: werkgebied, deelvraag, bronselectie, begrip en begrippen;
    - de annotatie krijgt de opname via haar `opslag`-haak (`momentopnameOpslag`, zoals de rondleiding): ze is
      vergrendeld, zonder graaf en zonder afronden of verwijderen. Het paneel heeft twee koppen (Tekst en Graaf), dus
      de kiezer krijgt `gekozen` mee en begint na een tabwissel waar je was. `NodeDoel.versie` draagt de versie;
    - browserregressie: `scripts/test-artefacten.mjs`.
  - **Het werkgebied hoort bij het gesprek** (spoor G1). Een geopend gesprek neemt zijn `werkgebied_id`
    mee (uit de lijst of, via `onGesprekGeladen`, uit het geladen gesprek); een nieuw gesprek krijgt het van
    `/workbench?werkgebied=<id>` (*Vraag Lex* op de werkgebiedpagina, de *+* bij een groep) en `maakGesprek`
    koppelt het bij de eerste beurt. Een expliciete keuze (verplaatsen, een werkgebied dat Lex net
    samenstelde – dat koppelt ook een bestaand gesprek) staat in `gekozenWg` en gaat voor. De URL volgt het
    werkgebied van het gesprek. **`ChatKop`** boven de chat noemt de titel (vanaf `lg`; daaronder staat die
    in de topbar), het werkgebied of *Los gesprek*, en het menu van het gesprek; hij vervangt de
    werkgebiedbalk met *Verlaten* (dat heet nu *Naar recente gesprekken* en koppelt echt los). Wat Lex met het werkgebied kan, staat sinds F3d als **suggesties boven het
    invoerveld** (`werkgebiedSuggesties`, zonder chip; ze wijken zodra je typt of er een onderwerp is).
    Elke beurt draagt dan `werkgebied_id`; bij een getypte vraag kiest graph-qa de route in code of de centrale agent (ADR-016), een
    suggestie met actie doet dat zonder model. *Annoteer wat nog niet geannoteerd is* gaat zonder
    `bevestigd`: de bevestiging komt in het gesprek.
  - **Een context naast het gesprek** (spoor G4, `ContextPaneel`): wat geen artefact van een beurt is – een
    bepaling (`bron`), één JAS-element (`element`) of de bronnen van het werkgebied van het gesprek
    (`bibliotheek`). Zelfde schil (kolom vanaf 800px, anders een sheet) en hoogstens één paneel: een
    artefact of annotatie sluit de context, een context sluit die (`ctx` in `WerkplekClient`, bijgesteld in de
    render). Ingangen: *Openen* op de bronkaart van een citatie-chip (via `useOpenBron`,
    alleen in de werkplek), *Bronnen* in de chatkop (`bronnenSignaal`) en een markering of elementrij in het
    paneel zelf (`onWissel`). Een bron krijgt het werkgebied van het gesprek mee. **Om te raadplegen, niet om
    in te werken**: geen beoordelingsknoppen; elk paneel – ook het artefact- en het annotatiepaneel – heeft in ⋯
    *Openen als pagina* (`paginaVanContext`, `paginaVan`, `nodeLink`). Weg uit de werkplek is het
    paneel weg; terug in het gesprek staan zijn tabs er weer (per browser bewaard). **De weg terug** (melding gebruiker
    23 nov 2026: na de pagina kon je niet meer terug naar gesprek plus paneel): `PaneelKop` zet het gesprek als `?vanuit=` op de
    link (`usePaneel().gesprekId`, gegeven door `WerkplekClient`), en één strook in de root-layout (`TerugNaarGesprek`,
    net als `?instellingen=`) toont op elke pagina *Terug naar het gesprek* (`data-terug-naar-gesprek`), ook na herladen;
    het paneel staat er dan weer met dezelfde tabs, uitgeklapt. Eén patroon voor elke soort; `lib/terugNaarGesprek.ts`. Browserregressie: `scripts/test-contextpaneel.mjs`.
  - `artefactVanBericht` maakt van een ouder bericht met alleen `annotatie_doel` een
    annotatie-artefact; `parseArtefact` is streng (onbekende soort of ref zonder verplichte sleutels:
    geen chip). Het `opgeslagen`-event draagt het artefact, `toonVastgelegdeBeurt` opent het.
- **Drie backends, de frontend orkestreert:**
  - *Chatgeschiedenis via de API* – `app/api/gesprekken/*` → `/v1/gesprekken/*` via `proxy()`, met
    `X-User-Id` uit de sessie (`lijstGesprekken`/`maakGesprek`/`haalGesprek`/`voegBerichtToe`/
    `hernoemGesprek`/`verwijderGesprek`). **Twee stores op dezelfde `conversation_id`**: de
    UI-historie in de API, het agent-geheugen in graph-qa's checkpointer. De BFF-DELETE wist daarom
    beide: na de API-delete ook graph-qa `DELETE /v1/conversations/{id}` (best-effort).
  - *Live agentverkeer via graph-qa* – `app/api/annotatie/run/**` (starten, events, `cancel`) met
    `graphQaBaseUrl()` + `GRAPH_QA_TOKEN` en `X-User-Id` (`startRun`/`volgRun`/`stopRun`/
    `haalActieveRun`).
  - *Review-state via de API* – de catch-all `app/api/annotatie/v2/[...pad]/route.ts` → `/v1/annotatie/{weergave,elementen,lagen,
    node-lagen,samenhang,graaf,knoop,bepaling,capabilities,verklaringen}` (een allowlist op het eerste padsegment), met client-helpers in `lib/annotatieNode.ts`. De lagen zijn **gedeeld**,
    niet per gebruiker; gesprekken zijn per gebruiker.

### De tijdlijn en het toolspoor van een beurt

graph-qa stuurt per fase een `status`-regel met duur (ingang → ophaal-agent → Bron →
Taalanalyse → Detectie → Besluit → Classificatie → Review → Resultaat → Klaar); `onStatus` plakt die
als `· <regel>` aan `denk`, en `DenkProces` toont ze live. Zoals Claude (besluit gebruiker 28 nov 2026) staat het denkproces
altijd **ingeklapt** en klapt het nooit vanzelf open of dicht (geen sprong in de lay-out): de kop is één regel, tijdens
de beurt de drie puntjes van Lex (`Denkt`, tot de beurt klaar is; besluit gebruiker 29 nov 2026) en de laatste stap met een
zachte glans (`motion-safe:animate-glans`), na afloop *Denkproces · N stappen* (`denkKop`
in `lib/denkproces.ts`, live en na herladen gelijk). Een klik of Enter/Spatie toont de tijdlijn; die stapregels met `·`
blijven zoals ze zijn (`scripts/test-denkproces.mjs`). Onder de annotatiechip staat de **beurtsamenvatting** van de laatste
ronde (`beurtSamenvatting` in `lib/waarom.ts`; de meting komt live uit `instellingen.meting` van het
`run`-event en na herladen uit `Bericht.dekking`, via `metingUitDekking` in `lib/agentEvents.ts`):
resultaat, bronnodes zonder zinsontleding en de totale duur. Het `annotatie`-item is een beurt van
Lex: naam, zijn **samenvatting** (`tekst`, hoogstens vier zinnen, door graph-qa uit de data opgebouwd
in `agent/nodes/annotatie_samenvatting.py` en als berichttekst bewaard), dan de chip. Het draagt ook
een `denk`-veld: de tijdlijn staat ingeklapt bovenaan als *"Denkproces"*, op dezelfde plek en met hetzelfde label als bij een antwoord (besluit gebruiker 15 nov 2026), wordt met
de beurt bewaard en bij hydratatie teruggehaald. Achteraf moet te zien zijn hoe een annotatie tot
stand kwam.

**Eén spoor per beurt** (9 nov 2026). Er is geen tweede blok met de toolaanroepen ("Graaf geraadpleegd · N
aanroepen": toolnamen, ruwe JSON en milliseconden, en "graaf" ook bij een Kamerstuk). Wat de jurist eruit nodig heeft,
zet graph-qa als regel in het denkproces, met de bron als actor uit één register (`agent/spoorbronnen.py`, ook voor elke
connector): "Kamerstukken · 16 gevonden", "Begrippen · niets gevonden", "Kamerstukken · kst-33755-3 deels gelezen, er
is meer dan dit", "Wetgeving · niet bereikbaar". Het `tool_execution`-event en `Bericht.tool_executions` blijven voor
eval en audit; de werkplek leest ze niet. `app/eenSpoor.test.ts` bewaakt dat het tweede blok niet terugkomt.

### Commando's in het invoerveld (`/`)

Een `/` als eerste teken in het invoerveld opent een menu met wat Lex hier kan (`lib/commandos.ts`, `CommandoMenu`).
Het is een versneller naast de suggesties, geen vervanging, en **geen tweede router**:

- **Een commando ís een suggestie.** Een regel in `SUGGESTIES` (`lib/vraagLex.ts`) met `commando: {naam, hulp}` is ook
  `/naam`; welke er zijn, volgt het onderwerp of anders het werkgebied – dezelfde suggesties als de rij boven het veld,
  ook als je typt. Uitvoeren is `voerSuggestieUit`, dezelfde functie als de klik: dezelfde tekst in de thread, dezelfde
  `actie` of hetzelfde `doel`, dus zonder modelstap voor de route bij graph-qa. Een nieuw commando is een `commando` op een
  suggestie, geen eigen lijst.
- **Clientcommando's** (`CLIENT_COMMANDOS`) zijn geen beurt en kosten geen tokens: `/nieuw` (*Nieuw gesprek*, in het
  werkgebied), `/bron <naam>` (een bron naast de wet om, via `kiesConnector`; de namen uit het connectormenu, alleen wat
  aan te zetten is), `/context` (de contextweergave naast het gesprek, zie hieronder), `/help` (het overzicht, zie hieronder)
  en `/wetsanalyse` (de uitleg van de methode, zie hieronder). Geen `/compact`: de historie is al begrensd en wordt gecachet gelezen
  (sessie contextbeheer, 12 nov 2026), dus samenvatten levert bijna geen tokens op.
- **Lijstcommando's** (`LIJST_COMMANDO_REGELS`, uit `lib/lijst.ts`, de spiegel van `bronmodel/lijsten.py`): `/regelingen`,
  `/klassen`, `/werkgebieden`, `/regels` (de afleidingsregels per werkgebied met status en aantal gevallen, fase 4b), `/connectors` en `/graaf`. Overal beschikbaar, met of zonder werkgebied of onderwerp. Enter is
  een beurt met alleen de actie (de naam; `BeurtVerzoek.lijst`, `startOpties` stuurt geen werkgebied of onderwerp mee):
  graph-qa bouwt de lijst zonder model en zonder tokens (`agent/lijsten.py`, route `lijst_bouwen`) en stuurt haar als
  `lijst`-event (`parseLijst`, `onLijst`), bewaard op het bericht (`Bericht.lijst`). **Eén weergave voor elke lijst**: in het
  gesprek de vaste zin met `LijstKaartje` (een `PaneelChip`, "Bekijk de 22 regelingen"), naast het gesprek `LijstPaneel`
  (soort `lijst` van `ContextPaneel`, één tab per soort lijst): zoeken (vanaf zes rijen), sorteren op een kenmerk, en de
  rijen als `GroepRij` met de kenmerken eronder (`metaRegel`) en een `KlasseLabel` of `StatusLabel`. Een rij met een
  werkgebied opent zijn pagina, een regeling linkt naar wetten.overheid.nl. Wat een rij toont, staat in de lijst zelf
  (`kenmerken`): een nieuw lijstcommando is een regel in `bronmodel.lijsten` en een bouwer in graph-qa, geen code hier. De
  kopieerknop neemt de lijst mee als Markdown (`lijstAlsMarkdown`, lijsten, geen tabel). In `/help` staan ze als *een lijst
  uit de code, zonder model en zonder tokens* (`Beurt` `lijst`); tijdens een beurt of zonder budget kunnen ze niet.
  **Een lijst kan een tweede weergave dragen** (`Lijst.graaf`, per soort in `bronmodel.lijsten`): `/graaf` opent op de
  tellingen, met *Tekst | Graaf* (`WeergaveBalk`) de **hele kennisgraaf** in de bestaande graafweergave (`BronGraaf`,
  besluit gebruiker 28 nov 2026: geen nieuwe graafcomponent, tellingen eerst, nog geen filter op rechtsgebied). **Alleen
  `/graaf` toont de hele kennisgraaf** (besluit gebruiker 9 dec 2026): elke andere graaf (een antwoord, een bepaling, een
  overzicht, een werkgebied) toont wat hij opende, zonder schakelaar naar de hele kennisgraaf. Er is dan
  geen antwoord: `useGraafStand` laadt zonder doel geen samenhang (`metAntwoord: false`), en een klik op de achtergrond brengt de hele graaf terug (`HELE_KENNISGRAAF` in
  `ContextPaneel`). De kennisgraaf laadt pas als je de tab Graaf opent: de wettekst één keer per versie, daarna bij een
  annotatiewijziging alleen de annotaties (`haalKennisgraaf` in `lib/graaf/data.ts`, `deel=` bij de api); sluit het paneel,
  dan breekt het ophalen af, en een 502/504 wordt een gewone zin (`KENNISGRAAF_TRAAG`).
- **Plugincommando's** (`PLUGIN_COMMANDOS`, uit `lib/plugins.ts`, de spiegel van `bronmodel/plugins.py`): een plugin naast
  de wetsanalyse met tekst erachter, nu `/contenttoets <tekst>` (plan `docs/architectuur/plan-contenttoets.md`). Enter op de
  regel vult het commando aan; met tekst erachter is het menu dicht en gaat de hele tekst als gewone vraag naar Lex, die het
  commando zonder model herkent (graph-qa `agent/contenttoets.py`). Geen actie of doel op de beurt. Het rapport is het blok
  `contenttoets` in het antwoord (`ContenttoetsBlok`, rekenkern `lib/contenttoets.ts`). Een bevinding met `grond: "beleid"`
  (alleen bronnen uit de kennisbank, plan contenttoets-bronnen T4) heet *Juist volgens beleid* (`oordeelTekst`), met
  "beleid uit de kennisbank · geen wettekst"; zo'n bron opent met `DocumentVindplaats` als stuk uit de kennisbank. In de werkplek toont het gesprek
  alleen de korte toelichting met de kaart *Bekijk de contenttoets*; het rapport staat naast het gesprek
  (`ContenttoetsPaneel`, soort `contenttoets` van `ContextPaneel`), met de content en de markeringen op de ankers. De
  markering is zelf de knop (`role="button"`): een `<button>` is in Chrome altijd inline-block en breekt de regel. Per
  bevinding beslist de mens daar (C7: eens/oneens, overnemen/aanpassen/afwijzen, en bij *niet in de bron* met de proefvlag
  `documenten` *Behouden op beleid*: `BehoudenOpBeleid` dient een kennisvoorstel in (`lib/kennisvoorstel.ts`,
  `POST /api/kennisvoorstellen`), en de stand ervan staat bij de bevinding; *Annuleren* tijdens het uploaden of verwerken
  breekt af, er wordt dan niets ingediend; lukt het herladen na indienen niet, dan zegt de melding dat het voorstel wél is
  ingediend. De keuzes per bevinding zijn `FilterChip` in een `KeuzeRij`; zolang een besluit loopt staan die van die
  bevinding uit, en uit een antwoord neemt het paneel alleen het besluit van die bevinding over; de beheerder beslist in Beheer › Kennisbank,
  `KennisVoorstellen`, met *Document lezen* na de vrijgave (een laat antwoord van een andere pagina komt niet in beeld), *Opnemen…* als kopie of nieuwe versie en *Aanvulling vragen…*; *Mijn voorstellen* staat bij Kennisbank in het instellingenvenster, met *Aanvullen…*; na opname zet *Opnieuw toetsen* de
  toets klaar in het invoerveld via `VulInContext` (`ContextPaneel.tsx`), en Beheer › Kennisbank heeft het filter *Te
  herbeoordelen* met *Herbeoordeeld* (`teHerbeoordelen`, P7);
  plan contenttoets-bronnen; browserregressie `scripts/test-kennisvoorstel.mjs`); dat staat op het bericht, geadresseerd
  met de run (`BerichtRunContext` uit `ThreadRij`, `runId` op het antwoord-item), en het paneel leest het vers bij elke
  opening. Zonder bewaard bericht (een demo, een beurt die nog loopt) is het paneel alleen om te lezen. Browserregressie:
  `scripts/test-contenttoets.mjs` (met `CONTENTTOETS_SCREENSHOT=<map>` beelden op 1440 en 390 px).
- **De catalogus (ADR-014)**: een suggestiecommando wijst naar een actie uit graph-qa (`ACTIE_TAAK` en de andere
  actielijsten), en die actie is een ingang van een `Onderdeel`. Er komt dus geen eigen lijst van wat Lex kan. Vanaf
  C1 toetst een drift-test dat elke actie van een commando een ingang van een onderdeel is.
- **Toetsen**: ↑/↓ kiest, Tab vult aan, Enter voert uit (een commando met een argument vult eerst aan), Escape sluit het menu
  en laat de tekst staan. **De gemarkeerde regel is de beste treffer** (`menuRegels`): de exacte naam, anders het kortste
  commando dat met het getypte begint, bij gelijke lengte in de volgorde van het menu; zonder letters (alleen `/`) de
  volgorde van het menu. Zo hangt wat Enter doet af van wat je typte, niet van welke groep er later bij kwam (`/con` is
  `/context`, `/conn` is `/connectors`). De gemarkeerde regel zegt het zelf: "Enter", of "Enter vult aan" bij een argument
  (`data-commando-enter`, niet op een aanraakscherm). Geen treffer: het menu zegt dat en Enter verstuurt de tekst als vraag. `/` is tekst, geen
  sneltoets: niets reageert op `/` buiten het veld (`app/commandos.test.ts`).
- **Toegankelijk**: zolang het menu openstaat is het veld een combobox (`aria-expanded`, `aria-controls`,
  `aria-activedescendant`) met een listbox; de focus blijft in het veld en een `aria-live`-regel telt de treffers.
  De toetsen en de ARIA komen uit de generieke `useComboKeuze`, de lijst uit `ComboLijst` (`components/ui`), dezelfde
  als die van de terminvoer (§*Generieke terminvoer*).
  Daarbuiten is het een gewoon tekstveld. Op een telefoon zijn de regels 44 px en voert een tik uit.
- **Eén regel per commando**, zoals het slash-menu van Claude: de naam, dan de hulp die afkapt (voluit in de tooltip);
  waarom een commando nu niet kan, staat apart aan het eind en kapt nooit af.
- Tijdens een beurt of zonder budget staat een suggestiecommando er met de reden, en doet Enter niets.
- **`/help`** zet een overzicht van álle commando's in het gesprek: een bericht van de werkplek (`LexRij` met de naam
  *Werkplek*, het item `hulp` in `lib/threadItem.ts`), geen beurt en niet bewaard. Bovenaan wat hier kan (precies het menu
  bij `/`), daaronder ingeklapt per context wat daar kan met de reden (*alleen in een werkgebied*, *alleen met Vraag Lex bij
  een deelvraag*), en wat nergens in het menu staat (`/bron` zonder bron om om te zetten). Per commando: of het een beurt
  start, en een voorbeeld als dat helpt. Een klik zet het in het veld, zoals Tab. Het komt uit `hulpOverzicht`, dat
  `beschikbaar` per context draait (`commandoContexten` in `lib/vraagLex.ts`, een `Record` op de soort onderwerp): een
  nieuw commando komt vanzelf mee, en `lib/commandos.test.ts` bewaakt dat het menu nooit voorloopt op `/help`.
- **`/wetsanalyse`** opent de uitleg van de methode als venster over de pagina (besluit gebruiker 5 dec 2026): `Dialog`
  `center`, dezelfde vorm als het instellingenvenster, en net zo aan een parameter: `?wetsanalyse=<stap>`
  (`WetsanalyseVenster` in `app/layout.tsx`, `components/methode/`), dus herladen of een link houdt het open. **Het begint
  op de overzichtsplaat** (`?wetsanalyse=overzicht`, `MethodePlaat`, besluit gebruiker 6 dec 2026): de hele methode in één
  beeld, met de startactiviteiten als één kaart met vier tegels, de zes hoofdactiviteiten als kaarten met pijlen ertussen (kolommen en pijlen per breedte van de plaat zelf, een
  containerquery `.methode-plaat-raster` in `globals.css` met `PLAAT_KOLOMMEN`; een pijl alleen binnen een rij, in de tussenruimte),
  de band "2 tot en met 6 in iteraties" en de drie uitgangspunten (`UITGANGSPUNTEN`). De iconen zijn eigen lijniconen in
  `components/ui/Icoon.tsx`: één `MethodeIcoon` met een tabel van tekeningen (een nieuw icoon is een regel, geen functie), geen
  emoji of tekens. Een klik zoomt in op een stap; daar
  brengt *‹ Overzicht* je terug. Ingezoomd staat bovenaan een
  processtroom met **alle stappen van de methode, ook wat Lex niet doet** (besluit gebruiker 5 dec 2026): de vier
  startactiviteiten (a–d) en de zes hoofdactiviteiten van de Leidraad, die het boek stappen noemt. Een cirkeltje bij elk
  bolletje (`MateCirkel`: vol, half, leeg, met een legenda) zegt hoe ver Lex de stap ondersteunt (`stapMate`), en bij elke
  deelactiviteit (1a–1g, 2a–2c, 3a–3d, 4a–4b) staat *In Lex*, *Deels in Lex* of *Niet in Lex* met één zin hoe, of waar het
  werk dan gebeurt. Laat niets weg omdat Lex het niet kan. Per stap verder een korte uitleg, *Meer uitleg* of *Voorbeeld*
  uitklapbaar (`Uitklap`), bij 2b de dertien JAS-klassen met hun kleur (`KlasseLabel`, `KLASSE_UITLEG`), wat de stap
  oplevert, en onderaan de bron. **Alleen uitleg**: geen knop die Lex start. De inhoud staat in `lib/wetsanalyseUitleg.ts`,
  in eigen woorden naar de skill (`.claude/skills/wetsanalyse/`) en de indeling van de Leidraad; het boek en de
  BRM-readers komen er niet letterlijk in. Er is bewust nog geen andere ingang (geen sidebar, help of rondleiding;
  besluit gebruiker 5 dec 2026); de rondleiding kan hier later als eigen stap of tab bij landen. Openen, een stap kiezen en sluiten gaan via `lib/wetsanalyseVenster.ts`
  op **`lib/paramVenster.ts`**: de History-mechaniek van elk venster aan een parameter, die ook het instellingenvenster
  gebruikt (één markering `vensterGeopend` in de state). Een nieuw venster aan een parameter gebruikt die, geen eigen
  `pushState`. Tests: `lib/wetsanalyseUitleg.test.ts`, `components/methode/WetsanalyseUitleg.dom.test.ts` en
  `scripts/test-wetsanalyse.mjs` (met `WETSANALYSE_SCREENSHOT=<map>` beelden op 1440 en 390 px).
- Tests: `lib/commandos.test.ts` (register, context, menu, `/help`), `lib/lijst.test.ts` (de spiegel, `parseLijst`, zoeken
  en sorteren), `app/commandos.test.ts` (één ingang) en `scripts/test-commandos.mjs` (ook `/regelingen` naast het gesprek;
  met `COMMANDO_SCREENSHOT=<map>` beelden van `/help` op 1440 en 390 px en van de lijst).

### De contextweergave: de meter en `/context` (plan contextweergave, ADR-015)

Wat `/context` in Claude Code laat zien, voor Lex: hoe het verzoek aan het model is opgebouwd en wat de beurt kostte. Eén
component (`components/werkplek/Contextweergave.tsx`) met twee ingangen, rekenkern in `lib/contextweergave.ts`.

- **Twee getallen, elk met een eigen naam.** *Context* is het laatste verzoek van een agent (zoveel van het venster);
  *Verbruik van deze beurt* is alles wat de beurt las en schreef, over alle rondes, zoals het budget het telt. Zet ze nooit
  onder één kop.
- **De werkplek telt zelf niets.** Ze leest `contextopbouw` (graph-qa `agent/contextopbouw.py`): op het bericht
  (`Bericht.contextopbouw`, na herladen) en op het `meting`-event vlak vóór `done` (`onContextopbouw`, live).
  `parseContextopbouw` is tolerant: een vorm die niet past is "nog niet gemeten", nooit een fout. De beurten staan in
  `WerkplekClient` (`contextBeurten`), buiten de thread-items: een item wisselt van soort, de meting hoort bij de run.
- **Eén register van categorieën** (`lib/contextdelen.ts`: id, label, uitleg, kleur, volgorde), gelijk aan graph-qa
  `agent/contextdelen.py`; `contextdelen.test.ts` leest die bron, ook voor de namen van de rollen (`rolLabel`). Een id dat
  de werkplek niet kent, telt als *Overig*. Blauw in stappen is het vaste deel, de rest wat per beurt verandert; kleur
  draagt nooit alleen, de legenda noemt elk deel met zijn omvang.
- **De contextmeter** (`ContextMeter`, rechts in de rij boven het invoerveld, naast *Bronnen en plugins*): `31k · 3,1%` met
  `components/ui/Meter`. Een stip (met de tekst in de toegankelijke naam) bij een signaal: de historie is ingekort, er
  vielen beurten weg, of de beurt begon koud. De tooltip noemt de drie grootste delen en het verbruik. Een klik opent het
  paneel. Zonder meting: "nog niet gemeten".
- **Het paneel** is een soort van `ContextPaneel` (`contextopbouw`, één tab, zonder pagina): de beurtkiezer, per agent de
  regel, het raster (`VAKJES` vakjes, 100% = het verzoek, niet het venster), de legenda met `≈` en bij de historie de
  grens, en hoe de beurt begon; dan het verbruik, de adviezen, de details per aanroep (ingeklapt), de deelgesprekken en
  het verloop. De inhoud komt uit `ContextopbouwContext`, niet uit het doel: de tab wordt bewaard, de meting niet.
- **De boom** komt van `GET /api/gesprekken/{id}/contextopbouw` (`haalContextBoom`): per deelgesprek een rij met zijn
  context en verbruik, die dezelfde kaart opent. Een kind hoort bij de beurt die het startte (`ouder_run_id`); een kind
  zonder meting staat bij de laatste beurt als *niet gemeten*, en het totaal zegt dan "minstens". Ook een kind waarvan de
  ouder geen gemeten beurt van dit gesprek is, staat bij de laatste beurt: een regie gebruikt zelf geen model, en de
  beurten van een reeks dragen geen ouder. Heeft het gesprek zelf geen meting (een regiegesprek), dan staan de
  deelgesprekken er op zichzelf; de kaart van een kind toont elke beurt. Heeft een agent een
  profiel (`profiel_id`, `profiel_versie` per agent, ADR-016), dan staat het bij zijn context en in de rij (`profielTekst`).
- **De adviezen zijn vaste regels** (`adviezen`), zonder model, over deze en de vorige beurt. De cache is van iedereen
  met hetzelfde vaste deel: de tekst zegt nooit "jij was een uur stil".
- **Een weergave, geen artefact**: geen besluit, geen knop die Lex start, geen *Vraag Lex*. Het advies "begin een nieuw
  gesprek" noemt `/nieuw`.
- Tests: `lib/contextweergave.test.ts`, `lib/contextdelen.test.ts` en `scripts/test-contextweergave.mjs` (met
  `CONTEXT_SCREENSHOT=<map>` een beeld van het paneel).

### Bronnen en plugins boven het invoerveld (ADR-013)

`ConnectorsMenu` (rekenkern `lib/connectorsMenu.ts`) staat boven het invoerveld zodra de beheerder een bronconnector
aanzette (`GET /api/connectors` → api `/v1/connectors`). De knop noemt *Wetgeving · Kamerstukken …* met een vinkje, *uit*,
of een geel `StatusLabel` *onbekend* / *niet beschikbaar* (een icoon, geen teken: dat valt buiten het font); het menu zet
per connector aan of uit (`MenuKeuze`), en in een werkgebied *Maak dit de standaard van het werkgebied*.

- **Nooit stil weg** (melding gebruiker 9 nov 2026: het menu ontbrak soms bij het openen van een gesprek). De lijst is
  van het venster, niet van de mount (`lib/connectorLijst.ts`, hook `useConnectorLijst`): `WorkbenchShell` mount de
  werkplek opnieuw bij elk gesprek (`mountKey`), en een eigen state begon dan leeg tot de BFF antwoordde – bij een koude
  graph-qa seconden lang. Nu toont een nieuwe mount meteen de laatst bekende stand en ververst hij op de achtergrond
  (één verzoek tegelijk). Mislukt het ophalen, dan blijft het menu staan (`laden: "mislukt"`, `toonMenu`) met de laatst
  bekende stand, of alleen Wetgeving, en een `Melding` met *Opnieuw proberen* (`menuMelding`).
- **De teksten in het menu volgen `docs/schrijfrichtlijn-lex.md`** (verzoek gebruiker 9 nov 2026): je-vorm, gewone taal,
  wat het voor de jurist betekent, geen beheer- of systeemtaal (geen beheerder, omgeving, register of connector). De
  toelichting onderaan zegt waar de stand vandaan komt: *Je koos dit voor dit gesprek.*, *Zoals ingesteld voor dit
  werkgebied.* of *Standaard: alle beschikbare bronnen staan aan.* `connectorsMenu.test.ts` toetst de meldingen.

- **De stand**: het gesprek (`Gesprek.connectors`, PATCH via `wijzigGesprek`) gaat voor het werkgebied
  (`standaard_connectors`, PATCH met de revisie), en dat voor alles wat de beheerder aanzette. Wat de beheerder niet
  aanbiedt, gaat nooit aan. Gekozen vóór er een gesprek was, wordt na het aanmaken bewaard (`connectorsTeBewaren`).
- **De beurt draagt `bronnen`** (`startRun`) alleen met een menu; zonder connector bij de beheerder beslist graph-qa.
- **Eén leesmodel, in de BFF** (`app/api/connectors/route.ts`, `metBeschikbaarheid`): het register met per connector
  `beschikbaarheid`, één van drie, generiek voor elke connector:
  - `aan`: de straat biedt hem aan; alleen dan een schakelaar;
  - `niet_aangeboden`: de beheerder zette hem aan, maar deze omgeving biedt hem niet aan. Hij staat er met "hier niet
    beschikbaar" (`data-connector-niet-aangeboden`) en een melding, gaat nooit aan en nooit mee in `bronnen`
    (incident 8 nov 2026); een opgeslagen keuze blijft bewaard;
  - `onbekend`: graph-qa was niet te lezen (3 s, `STRAAT_TIMEOUT_MS`). Zonder schakelaar en zonder *Zet … aan* (review
    ADR-013, punt 2); de beurt houdt de opgeslagen keuze (graph-qa toetst de straat zelf).

  Faalt het register, dan geeft de BFF een 503 met een reden.
- **Laden is geen oordeel** (melding gebruiker 10 nov 2026: op acceptatie stond vaak *Kamerstukken [onbekend]*, na een
  refresh goed; oorzaak: graph-qa staat op `minReplicas: 0` en start koud langer dan de time-out). Is de stand niet vast
  te stellen (een fout of `onbekend`), dan volgt in `lib/connectorLijst.ts` een korte reeks herpogingen (`HERPOGINGEN`:
  2, 4, 8 en 16 s, één reeks per venster) en staat `controleert` aan. De knop toont zo'n bron dan als `laden`: gedempt,
  zonder woord of kleur, `aria-busy` en "wordt gecontroleerd" in de naam en in het menu; geen melding, geen waarschuwing.
  Pas als de reeks op is, volgt het oordeel: `onbekend` met de melding uit `menuMelding`, of `laden: "mislukt"`. Een vaste
  stand (`niet_aangeboden`) wacht niet op de reeks. Daarna geen timer: een nieuwe reeks begint bij het openen van het
  menu, vóór en na een beurt (`verstuur`, `onBeurtKlaar`; de beurt wacht er niet op) en bij terugkomst in het venster
  (`focus`/`visibilitychange` in `useConnectorLijst`, hoogstens eens per 15 s), alleen als `moetVerversen` geldt. De
  browserregressie zet kortere wachttijden met `window.__connectorHerpogingen`.
- **De beurt werkt de stand bij**: het `bronstand`-event van graph-qa (`onBronstand`, `uitBronstand`) legt per connector
  `straat` → `niet_aangeboden`, `register_onleesbaar` → `onbekend` (en start een reeks, dus eerst `laden`) en `aan` → `aan`
  over de lijst. Uitgezet in gesprek,
  werkgebied of door de beheerder zegt niets over de omgeving.
- Het menu omzetten zet een gesprek niet bovenaan de lijst (geen `updated`).
- **Past de regel niet, dan de korte vorm** (melding gebruiker 10 nov 2026: op een telefoon liep de knop uit beeld): "Bronnen: alle 4 aan" of "3 van 4 aan" (`menuKort`; met een aangeboden plugin "Bronnen en plugins: alle 7 aan", en de plugins tellen mee), met één geel label als een bron niet beschikbaar of onbekend is, en zonder aantal zolang er gecontroleerd wordt. De knop meet het zelf tegen `[data-connectors-ruimte]` (`useTePast`), niet op een breakpoint, dus ook naast een open zijpaneel. Het menu en de toegankelijke naam blijven volledig.
- **Plugins in hetzelfde menu** (plan contenttoets, C4; `lib/plugins.ts`, `usePlugins`): wat de beheerder aanbiedt
  (`GET /api/plugins` → api `/v1/plugins`) staat onder de bronnen met een eigen uitleg (`[data-plugins-menu]`). Met een
  plugin erbij heet het menu *Bronnen en plugins* (`menuKop`) en hebben beide delen een kopje (*Bronnen*, *Plugins*). De
  termen zijn die van Claude Code: een **connector** is een bron, een **plugin** een werkwijze met een eigen commando;
  schrijf nooit "connectoren" of "tools" voor een van beide. De stand
  staat op het gesprek (`Gesprek.plugins`, PATCH via `wijzigGesprek`; `null` = alles wat aangeboden is), gaat mee met de
  beurt (`beurtPlugins` → `plugins`) en bepaalt welke plugincommando's het menu toont (`Stand.plugins`). De beheerder biedt
  een plugin aan in de eigen tab *Aanpassingen › Plugins* (`PluginsPanel`, `listPlugins`, `zetPlugin`, met audit). Een storing
  geeft een lege lijst: dan staat er geen plugin.
- Browserregressie: `scripts/test-connectors-menu.mjs`.

### Eigen documenten (ADR-019, fase 3)

Een jurist voegt een eigen PDF aan het gesprek toe; Lex leest hem naast de wet, maar een document is **nooit wettekst**
(D4). Achter de proefvlag `documenten` van de api: `GET /api/documenten/stand` zegt `{aan, beleid}`, en zonder de vlag
staat er geen paperclip, geen tab en geeft elke andere route 404. De werkplek vraagt de stand één keer per venster
(`documentStand` in `lib/useBijlagen.ts`); de browsertests zetten hem in de schil van de nep-api (`SCHIL`), een leeg
antwoord is "uit". Rekenkern in `lib/documenten.ts` (parsers, de toets vooraf, de vindplaats, de markering).

- **De BFF** (`app/api/documenten/**`, `app/api/admin/documenten/**`, alles via `proxy()` met `metTrace`): de upload is
  de kale body met `Content-Type: application/pdf` (`POST /api/documenten?bestandsnaam=`), die **stromend** doorgaat
  (`body: req.body`; `proxy()` zet daarvoor `duplex: "half"`), met 180 s tot de headers. Omdat `proxy.ts` (de Next-proxy)
  elke BFF-route langsgaat en daarvoor de body buffert, staat `experimental.proxyClientMaxBodySize` in `next.config.mjs`
  op 51 MB (de bovengrens die een beheerder kan zetten is 50 MB); zonder kapt Next een groter bestand stil af op 10 MB.
  Het origineel (`…/{id}/bestand`) gaat met `nosniff` en `private, no-store` terug. De beheerroutes zijn `admin: true`
  en dragen `X-User-Id` mee: verwijderen en instellen vraagt een beheerder mét 2FA.
- **Het invoerveld** (`components/werkplek/DocumentBijlagen.tsx`, hook `useDocumentInvoer` in `WerkplekClient`): een
  paperclip (`PaperclipKnop`, meer bestanden tegelijk) en slepen op het hele gesprek met een dropzone (`useSleepBestanden`,
  `Dropzone`; alleen bij echte bestanden). Bij het eerste gebruik eerst de vaste melding met een vinkje (D8,
  `UploadAkkoord`, per browser bewaard). Per bestand een chip (`BijlageChips`) met de status (*Uploaden*, *Controleren*,
  *Verwerken*, *Klaar*, of *Geweigerd*/*Niet toegevoegd* met de reden van de api); een klare opent het document naast
  het gesprek, ✕ maakt hem los van het gesprek (het document blijft in *Mijn documenten*). De client toetst vooraf type,
  grootte en het aantal per gesprek (`toetsBestand`); de api beslist. `useBijlagen` uploadt, koppelt aan het gesprek (een
  nieuw gesprek koppelt zodra het een id heeft), peilt `GET …/{id}` elke 1,5 s tot de status vaststaat, en toont een
  dubbel als één chip. Een bijlage geldt vanaf de volgende beurt.
- **Afbeeldingen** (`EigenDocument.beelden`, `beeldMelding`): de chip, *Mijn documenten* en het documentvenster per
  pagina (`data-pagina-beelden`) zeggen dat er een afbeelding staat en dat Lex de tekst leest. Wat Lex van een
  paginabeeld afleest (`bekijk_pagina`), toont `Brongetrouwheid` apart (`splitsAfgelezen`, `data-afgelezen`).
- **De bron** `doc:<id>:p<n>` (brontype `document`, met `start`/`eind` in codepoints op `Bron`): `normaliseerBronnen` zet
  hem in een eigen groep **Eigen documenten** (`EIGEN_DOCUMENTEN`), altijd de laatste en met "(geen wettekst)";
  `parseDocVindplaats` herkent alleen de vaste vorm met een uuid, dus een verzonnen id krijgt geen link.
  `components/antwoord/DocumentVindplaats` tekent hem (een blad, "titel, p. 3", geen lintblauwe wettekststijl) en opent
  via `useOpenBron` de context `document` – fase 2 tekent een `doc:`-bron in een antwoord met dezelfde component.
- **Het venster** (`components/werkplek/DocumentVenster.tsx`, soort `document` van `ContextPaneel`, één tab per document):
  de pagina met ‹ › , het origineel door **pdf.js** (`pdfjs-dist`, lui geladen, met een eigen worker `lib/pdf.worker.ts`
  zoals de layout van de graaf; `worker-src 'self'` in de CSP), en eronder de tekst van de pagina zoals de api hem
  extraheerde met de passage op de offsets (`markeerDelen`, exact). Op het beeld staat de passage als best-effort
  (`passageInStukken` op de tekstlaag van pdf.js, zonder witruimte): vindt hij hem niet letterlijk, dan alleen in de
  tekst. Een verwijderd document toont de grafsteen, een geweigerd de reden. Geen Vraag Lex, geen graaf, geen pagina.
  De naam `DocumentPaneel` is bezet door een oude vormtest (`app/wettekst.test.ts`).
- **Blokken** (fase 4, 4c): een TXT-, Markdown- of Word-bestand heeft geen pagina's (`EigenDocument.eenheid === "blok"`). De
  vindplaats is `doc:<id>:b<n>` (`DocVindplaats.eenheid`, "memo, blok 4"), getoetst tegen de vectoren van `bronmodel`
  (`lib/documenten.test.ts`). Het venster toont dan geen pdf.js maar de blokken als platte tekst (`BlokkenVenster`: een
  kop vet, per 50 met ‹ ›), springt naar het blok van de bron en markeert de passage op de offsets binnen dat blok.
  De upload stuurt het type van het bestand mee (`uploadType`: een `.md` zonder type wordt `application/octet-stream`),
  en de bestandskiezer neemt `BESTANDSTYPEN`.
- **Delen in een werkgebied** (plan fase 5, 5e; besluiten F3 en F5 van 3 dec 2026). Een werkgebied heeft geen
  ledenlijst, dus een gedeeld document leest **iedere gebruiker**; dat zegt `DELEN_MELDING` ("Iedere gebruiker van Lex kan
  dit document lezen.") overal waar je deelt.
  - **In een gesprek in een werkgebied** wacht elke upload op een keuze (`useMetAkkoord` met `werkgebiedId`,
    `UploadAkkoord werkgebied`): *Alleen in dit gesprek (privé)* of *Delen in het werkgebied*, met de melding zodra je
    delen kiest. Delen stuurt `werkgebied_id` mee met de upload (`uploadDocument(bestand, werkgebiedId)`); de chip draagt
    dan het label *gedeeld*. Het akkoord bij het eerste gebruik geldt voor beide (`bewaarAkkoord`, `heeftAkkoord`).
  - **De tab *Documenten*** van het werkgebied (`/werkgebieden/[id]/documenten`, `DocumentenTab`; in `PROJECT_TABS`, maar
    `ProjectKop` laat hem weg zonder de proefvlag): de gedeelde documenten (`lijstWerkgebiedDocumenten`), wie ze deelde,
    origineel downloaden, en delen met de paperclip (`UploadAkkoord werkgebied="altijd"`: niets te kiezen, de melding vast).
    *Maak privé* (`maakDocumentPrive`, een `BevestigKnop`) en verwijderen staan alleen bij een eigen document
    (`eigenaar` tegen de sessie); de api weigert het een ander toch (403). Grafstenen staan in één regel *Verwijderd*.
  - **Achteraf delen** (verzoek gebruiker 3 dec 2026): een klaar privé-document dat er al is, deel je met `DelenKeuze`
    (`components/werkplek/DelenKeuze.tsx`, één keuze met `DELEN_MELDING`, daarna `deelDocument` → `PUT …/werkgebied`). In
    *Mijn documenten* staat bij zo'n document *Delen in werkgebied* (kies het werkgebied, `lijstWerkgebieden`); een gedeeld
    document zegt daar in welk werkgebied en heeft *Maak privé*. Op de tab *Documenten* staat naast de paperclip *Eigen
    document delen* (kies het document uit je eigen privé-documenten). Alleen de eigenaar deelt: de api geeft een ander 403.
  - `EigenDocument` draagt `scope` en `werkgebied_id` (`isGedeeld`); de BFF-route `app/api/documenten/[id]/werkgebied`
    (PUT delen, DELETE privé). Lex leest de gedeelde documenten in elk gesprek in het werkgebied (graph-qa); de chips
    boven het invoerveld tonen alleen wat aan dit gesprek hangt.
  - Tests: `components/werkgebieden/DocumentenTab.dom.test.ts`, `components/account/DocumentenPanel.dom.test.ts`, `DocumentBijlagen.dom.test.ts`, `useBijlagen.dom.test.ts`,
    `lib/documenten.test.ts` en het scenario *Delen in een werkgebied* in `scripts/test-documenten.mjs`.
- **De kennisbank** (plan fase 5, 5f; spoor E op ADR-019, besluit F4): een stuk is een document met scope `platform`
  (`isKennisbank`, `EigenDocument.kennisbank`: versie, datum, `geldig_tot`, soort, intrekken; `kennisMeta`, `nietMeerGeldig`
  met `vandaagIso`). De beheerder uploadt, iedereen leest (E-D6):
  - **Kennisbank** voor iedereen (`?instellingen=kennisbank`, `KennisbankPanel`): de geldende stukken met soort, versie,
    datum en geldigheid, en het origineel (`lijstKennisbank`, BFF `app/api/kennisbank`);
  - **Beheer › Kennisbank** (`?instellingen=kennisbankbeheer`, `KennisbankBeheerPanel`): een stuk toevoegen met versie, datum
    en soort (`kennisFout` toetst vooraf), *Nieuwe versie…* (met `vervangt`: de vorige wordt ingetrokken zodra de nieuwe
    verwerkt is; de tab volgt de verwerking), *Wijzigen…* en *Intrekken…* met een reden. Bovenaan staat ingeklapt *Eisen aan een stuk in de
    kennisbank, en de afspraken* (`KennisEisen`, tekst in `lib/kennisvoorstel.ts`, gelijk aan de skill contenttoets; plan
    contenttoets-bronnen, T0). Een ingetrokken versie staat er met
    wanneer, door wie, waarom en haar opvolger. BFF `app/api/admin/kennisbank/**`, `admin: true` met `X-User-Id` (2FA);
  - **De bron**: een pagina uit de kennisbank (`Bron.kennisbank`, door `parseBronnen` vastgehouden) staat in de groep
    *Beleid en handleidingen* (`KENNISBANK`), onder de bronnen naast de wet en boven *Eigen documenten*, ook met "(geen
    wettekst)", en opent in hetzelfde documentvenster;
  - beide tabs staan in `DOCUMENTEN_TABS`; tests `lib/kennisbank.test.ts`, `KennisbankPanel.dom.test.ts`,
    `KennisbankBeheerPanel.dom.test.ts`.
- **Mijn documenten** is een tab in het instellingenvenster (`?instellingen=documenten`, `DocumentenPanel`, D9): status,
  grootte, pagina's, de gesprekken als link, laatst gebruikt, de vervaldatum, het origineel downloaden en verwijderen met
  `VerwijderKnop soort="document"` (tweede klik *Definitief verwijderen?*). De beheertab **Documenten**
  (`?instellingen=documentenbeheer`, `DocumentenBeheerPanel`): de som per eigenaar, alle documenten met metadata en nooit
  de inhoud (K9), verwijderen van één document of alles van een gebruiker met een optionele reden, de limieten en de
  bewaartermijn (`beleidWijziging`, binnen het maximum van de api) en de audit, filterbaar op gebruiker en handeling.
  Beide tabs staan in `DOCUMENTEN_TABS` en zijn weg zolang de vlag uit staat. Het lijstcommando `/documenten` (de
  bijlagen van het gesprek) staat alleen in het menu met de vlag (`Stand.vlaggen`, `LijstCommando.vlag`); een rij opent
  het document als tab (`LijstPaneel onOpenDocument`).
- Tests: `lib/documenten.test.ts`, `lib/useBijlagen.dom.test.ts`, `components/werkplek/DocumentBijlagen.dom.test.ts` en
  `scripts/test-documenten.mjs` (de vlag uit, upload met akkoord, weigering met reden, slepen, losmaken, de bron op pagina
  3 met de markering, *Mijn documenten* en de beheertab; met `DOCUMENTEN_SCREENSHOT=<map>` beelden).

### Brongetrouwheid onder en in het antwoord

- **`Brongetrouwheid`** (`ThreadRij`) leest het `grounding`-event. Het zwijgt bij
  `niveau: "gegrond"` – een groen vinkje bij elk antwoord leert mensen erover heen te kijken – en
  spreekt bij **ongegrond** (een verwijzing die niet uit de graaf kwam, of een citaat dat niet
  letterlijk in de opgehaalde tekst staat) en **onbepaald** (geen vindplaats en geen citaat, dus niets
  te controleren). Onbepaald is geen goedkeuring; toon het niet groen. Het oordeel staat op het bericht
  (`Bericht.grounding`, `parseGrounding`), dus blok en aanwijzing in de tekst blijven na herladen staan. Het blok
  spreekt ook bij `afgekapt`, zelfs als het niveau `gegrond` is: wat er staat klopt dan, maar het is niet af.
  Bij een antwoord uit code (`door: "code"`: een lijstcommando, een lijst uit de lijstroute van een bron) zwijgt onbepaald:
  er staat niets van het model. Een ouder bericht zonder dat veld valt terug op de blokken (`alleenNietGetoetst`); de regel
  staat in `controleSpreekt` (`lib/antwoord.ts`).
  Noemt een onbepaald antwoord artikelen in gewone taal die wél in het opgehaalde staan (`vermeld`, acceptatie 19 nov
  2026: art. 475 Rv bij "derdenbeslag"), dan zegt het blok dat, in plaats van "noemt geen vindplaats".
  `onbevestigd` noemt wat Lex noemde maar niet is teruggevonden (een artikel in gewone taal, een blokcitaat): een
  signaal bij niveau `onbepaald`, geen afkeuring.
- **Een afgekeurd citaat wordt in de tekst zelf aangewezen.** `Markdown` neemt `nietLetterlijk` aan
  en wikkelt elke treffer in een `<mark>` (aandacht-geel, stippellijn en een `sr-only`-toelichting,
  zodat het signaal niet alleen aan kleur hangt). Dat is een **rehype-plugin op de hast-boom**, niet
  op de bron-markdown: er komt geen teken in de tekst die de jurist zou meekopiëren. Matchen gaat
  letterlijk – wijkt de weergave af van wat de controle vergeleek, dan markeer je liever niets dan
  het verkeerde stuk. Logica in `lib/markering.ts`.

### Het antwoord als sjabloon

Een begripsvraag komt als `antwoord`-event binnen vóór de `token` en staat op het bericht (`Bericht.antwoord`,
`parseAntwoord` in `lib/antwoord.ts`, de spiegel van `bronmodel/antwoord.py`; ADR-008). **`components/antwoord/Antwoord.tsx`**
tekent de blokken: elk soort één functie in `BLOKKEN`, dus een nieuw soort zonder component compileert niet. **Geen kaart, geen
achtergrond, geen rand**: een sjabloon is een vorm van antwoorden, geen artefact (`app/knoppen.test.ts` bewaakt het). Wat Lex schreef
staat onder een eigen kop. Het blok `extern` (een bron naast de wet) deelt zijn passages in met `externGroepen` (`lib/antwoord.ts`):
een alinea als citaat, een voetnoot klein met een link naar het stuk waar ze naar verwijst (`verwijst_naar`, via `bronHref`), en
een tabel als `<table>` met de kolomkoppen van de tabelpassage en per tabelrij de `cellen`, scrollend in een eigen vak. Een ongeldig blok geeft geen sjabloon en dan is `tekst` het antwoord, net als bij vrije tekst. Heeft het sjabloon doelen, dan staat er geen
bronnenlijst bij: de blokken noemen elke vindplaats (`Vindplaats`: een klik opent de bepaling naast het gesprek).

**Detail bij een antwoord** (ADR-008, aanvulling 7 nov 2026). Onder het antwoord staat per bepaling een chip
(`components/antwoord/BepalingChip`, de vorm van de annotatiechip; `bepalingenVan` in `lib/antwoord.ts`: de doelen, of bij
`annotaties` de `bron_iri` van de markeringen). Die opent de context `bron`, en daar toont `BepalingFeiten` onder de wettekst wat
de graaf verder weet (`GET bepaling`, `lib/bepalingDetail.ts` met een drifttest op `api/app/bepaling_graaf_contract.py`). Geen
artefactsoort: een bepaling is context, er valt niets te beoordelen. De jci die Lex las gaat mee; draagt de graaf een latere
toestand, dan zegt het paneel dat (`standMeldingen` in `lib/herkomst.ts`, getoond door `StandMelding`). Leden van één artikel staan in het blok `wettekst` onder één kop
(`groepeerWettekst`). Een antwoord met alleen `NIET_GETOETST`-blokken krijgt geen "niets te controleren".

### Het overzicht van een onderwerp

Op "welke artikelen gaan over X?" bouwt graph-qa een overzicht uit de graaf (`agent/overzicht.py`) met een
samenvatting erbij, allebei zonder model. Dit is geen sjabloon (ADR-008). Het overzicht komt als `overzicht`-event
(`parseOverzicht` in `lib/agentEvents.ts`, streng op bron-IRI's: één slechte rij en er is geen blok)
en reist mee in het bericht (`Bericht.overzicht`), ook als de werkplek het bericht zelf vastlegt.
Het staat **naast het gesprek** (besluit gebruiker 6 nov 2026, in de lijn van de bronselectie): in het gesprek de
samenvatting met een kaartje (`OverzichtKaartje`), en **`OverzichtPaneel`** in het `ContextPaneel` (`soort: "overzicht"`,
de inhoud uit het bericht, zonder pagina). Het paneel opent vanzelf vanaf 800px; daaronder met het kaartje of de balk
boven de chat. Het toont, naast de samenvatting die graph-qa uit dezelfde data schrijft, zonder model: per regeling de delen als uitklapbare rijen met **al** hun bepalingen, als knoppen die de bepaling als tab openen (het bronvenster, PR 4) (`kop`/`naam` uit de data via `deelKop` en
`bepalingNaam` – nooit een bereik; de naam zoals de bron hem geeft, ook waar de Leidraad wisselt), wat het onderwerp verder noemt met zijn
plek in de opbouw (ingeklapt; open als de regeling geen deel heeft), de wettelijke definitie met haar
`vindplaats`, het redactionele trefwoord en waarop er gezocht is (`zoekverantwoording`). **Bij een
overzicht staat er geen bronnenlijst**: het paneel linkt elke vindplaats. De kopieerknop neemt het
overzicht mee (`overzichtAlsMarkdown`). Rekenkern in `lib/overzicht.ts`.

### Citatie-chips onder en in het antwoord

Een vindplaats die Lex in gewone taal noemt ("artikel 9 lid 2", "art. 10a, derde lid") en die
**éénduidig** bij een bron van de beurt hoort, wordt een citatie-chip (`lib/citaties.ts`:
`vindVermeldingen` + `koppelVermelding`, via `bronDoel`; "onderdeel m" hoort bij de vermelding, en een
artikelbron bij "artikel 9, eerste lid" opent dat lid via `data-doel`). De rehype-plugin `markeerCitaties` wikkelt de
vermelding in een `cite` – de tekst zelf verandert niet, net als bij `markeerPassages`. Een klik
opent `CitatieChip` → een bronkaart via een portal (een `Popover` is een `div` en mag niet in een
alinea), met de wettekst (lui via `BepalingTekst`, de gedeelde weergave), een link naar wetten.overheid.nl en
*Openen* (de bepaling als tab). Geen chip bij twijfel: liever een vermelding zonder kaart dan een kaart bij de
verkeerde bepaling. Werkt ook na herladen, want alleen `tekst` en `bronnen` zijn nodig. De lijst
*Bronnen (n)* is **één bron per bepaling, gegroepeerd per regeling** (`normaliseerBronnen` in
`lib/bronnen.ts`): sleutel is de bronnode uit `vindplaatsVan` (`lib/samenhang.ts`, de spiegel van
`bronmodel.vindplaats`; `jci-vectoren.json` toetst beide), de kop is de `regeling` die graph-qa
meegeeft (anders het BWB-id), structuur staat vóór de artikelen en de link gaat bij voorkeur via de
jci. Oudere berichten, met dezelfde bepaling als graaf-IRI én jci, worden zo ook ontdubbeld. Geef
`Markdown` wél de ongenormaliseerde `bronnen`: `data-bron` van een citatie-chip is een index daarin.

### Annoteren op onderwerp

Noemt de vraag een onderwerp in plaats van een bepaling, dan komt er een `kandidaten`-event: de
thread toont `KandidatenKeuze` (in `ThreadRij`), en één klik stuurt `kandidaatPrompt(k)` als nieuwe
beurt in, **met `doelVanKandidaat(k)` als gestructureerd `doel`**. Daarmee slaat de agent de ophaal-agent
over en kan hij niet bij een andere bepaling uitkomen dan de jurist aanwees. De
prompt blijft als leesbare vraag in de thread staan, mét het bwbId, voor het geval een beurt tóch
zonder doel loopt. Algemene regel: **kent de werkplek de bepaling al, geef dan `doel` mee aan
`startRun`**. Een adviesvraag draagt nooit een doel – die route annoteert niet. Er is bewust geen
"annoteer ze allemaal": kandidaten uit verschillende artikelen samen zijn een werkgebied. De
kandidaten zitten niet in het berichtcontract; na herladen blijft de opsomming uit
`kandidatenAlsTekst`.

**Geen keuzemenu's – het is chat op de graaf.** Je kiest geen wet uit een lijst: je stelt je vraag en
de agent vindt de bepaling (het `doel`-event levert `bwbId`/`artikel`/`citeertitel`). Een keuze die de
agent ná je vraag voorlegt uit wat hij vond (kandidaten, `KeuzeKaart`) is een antwoord, geen menu.

### Een werkgebied samenstellen met vraagkaarten (activiteit 1)

"Kunnen we een werkgebied samenstellen?" of "ik wil een wetsanalyse uitvoeren" laat Lex één vraag per
kaartje stellen (graph-qa `agent/werkgebied_intake.py`), in de volgorde van de methode (F2): naam,
aanleiding, context, doel (startactiviteit a), de typologie (b, met *Sla over*), de activiteiten (c: meerkeuze, het
advies bij de aanleiding bovenaan en aangevinkt, bij een afwijking kun je een reden geven (optioneel); gaat mee als `activiteiten`), analysevraag, praktijkvoorbeeld, het juridisch scenario (G10c), deelvragen, wat valt
erbuiten, regeling(en) (het zoekbereik), de gebeurtenis, en een samenvatting met *Werkgebied aanmaken*. Daarna gaat
Lex zelf door met de bronselectie per deelvraag: `opgeslagen.vervolg` (`parseVervolg`, `VERVOLG_TEKST`) stuurt
`WerkplekClient` één keer, alleen live, als een klik op *Bepaal de bronnen per deelvraag* zodra de werkplek in het
werkgebied staat. Het kaartje komt als
`vraagkaart`-event (`parseVraagkaart` in `lib/vraagkaart.ts`) en staat op het bewaarde bericht
(`Bericht.vraagkaart`). De vorm volgt hoe Claude een vraag stelt (F1):

- **De open vraag staat onderaan, op de plek van het invoerveld** (`VraagDock`, mobiel en desktop):
  ‹ n van N › (tien vaste stappen plus één per deelvraag; ‹ = `wijzig` naar het vorige kaartje (`vorige`):
  de vorige stap, of bij de bepalingen het vorige deel met `naar_deel`; › alleen als het kaartje al
  beantwoord was), ✕ klapt hem weg
  en geeft het invoerveld terug (UI-state, niets beantwoord). De hoogte volgt `visualViewport`, zodat de
  sheet boven het mobiele toetsenbord past.
- **Opties zijn regels met titel en omschrijving** (uit de graaf); een klik selecteert alleen, pas
  *Volgende* / *Verzend* (laatste vraag) / *Werkgebied aanmaken* stuurt in. "Typ je antwoord…" is de
  laatste regel: met tekst erin krijgt hij het vinkje en vervangt hij bij één keuze een gekozen optie.
  "Weet ik (nog) niet" sluit de andere keuzes uit. Knoppen zijn pillen (`Button pil`). Context en
  praktijkvoorbeeld krijgen een hoger veld (Shift+Enter voor een nieuwe regel).
- **Meer dan één eigen antwoord** (`meer_tekst`, `MeerRegels`): één regel is één ding – wat, zegt het kaartje
  (`Vraagkaart.regel`: deelvraag, bepaling; `regelNamen`). Enter in een gevulde regel of *+ Nog een …* opent de
  volgende, Ctrl/⌘+Enter of *Volgende* stuurt in. Hetzelfde onderdeel staat op het compacte kaartje van de
  bronselectie; bouw geen tweede invoer voor meer dingen. Ze gaan als `teksten` mee (`antwoordActie`), lege regels niet. Na terugbladeren staat elke
  eigen deelvraag weer op een eigen regel (`beginstand`).
- **Het juridisch scenario** (G10c, `ScenarioKaartInvoer` met `useScenarioInvoer`): boven de opzet van Lex staan zijn
  vragen (*Dit zegt het praktijkvoorbeeld niet*), dan de persoon en de stappen als lijst om over te nemen; *Aanpassen* zet ze
  in `VolgordeInvoer` (gebeurtenis, moment en soort, op volgorde, *Nog een stap*). Zonder opzet begin je met aanpassen.
  Bij een variant staat het happy scenario erboven en zeg je wat er anders is. Het antwoord is `scenarioActie` (lege
  stappen vallen weg); de deelvragen erna noemen in hun omschrijving bij welke stap ze horen ("voorstel van Lex · bij stap
  1 en 2"), en de samenvatting toont de stappen (`data-samenvatting-scenario`).
- **De gebeurtenis** is de laatste vraag (*Verzend*, `isLaatsteVraag`), dezelfde kaart als in de bronselectie. Een
  oud kaartje van de stap `bepalingen` (met `deel`, van vóór 4 nov 2026) blijft leesbaar in de thread.
- **De samenvatting** toont het hele dossier: aanleiding, context, doel, analysevraag, praktijkvoorbeeld, de
  deelvragen, afbakening, de regelingen en de gebeurtenis – geen bronnen: die kies je per deelvraag in de
  bronselectie.
- **In de thread één Vragen-kaart per reeks** (`groepeerVragen`, `VragenKaart`): per vraag de vraag
  (grijs) en je antwoord, "Vraag" bij één en "Vragen" bij meer, daaronder "● Een vraag stellen ›" (opent
  de dock weer; alleen bij de kaart van de open vraag, als die weggeklikt is en er geen beurt loopt: `teHeropenen`.
  Een oudere kaart met een onbeantwoorde vraag krijgt hem niet, want de dock opent alleen de laatste) of "Nadenken…"
  terwijl Lex de volgende voorbereidt. De antwoordbubbels en de zinnen van
  Lex per stap renderen niet; een getypte tussenvraag breekt de reeks. Opnieuw beantwoorden na ‹
  vervangt het paar en wat erna kwam.
- **Een klik is een gewone beurt met `intake_actie`**; het user-bericht draagt **`intake_antwoord`**
  (`parseAntwoordOp`), zodat de kaart na herladen hetzelfde is. De volgorde is van graph-qa.
- `ThreadRij` vergelijkt `vragen` op inhoud in zijn `memo` (`zelfdeRij`): de groepering is elke render
  vers.
- **Aanvullen** (`Vraagkaart.modus: "aanvullen"`): dezelfde dock op een bestaand werkgebied, voor de velden
  van het dossier. ‹ n van N › telt over de gevraagde stappen, een gevuld veld staat vooringevuld in het
  tekstveld (`beginstand`), *Verzend* op de laatste gevraagde stap (`isLaatsteVraag`). De samenvatting toont
  per veld toen → nu (`Samenvatting.wijzigingen`, "(leeg)" bij een leeg veld) en de knop heet *Opslaan*
  (`actie: "opslaan"`, ook op `intake_antwoord`); zonder wijziging is er geen knop. *Stop met aanvullen*.
  ‹ stuurt de vorige stap van het samenstellen; graph-qa kiest de gevraagde stap. Na het opslaan komt het
  werkgebiedartefact binnen via `opgeslagen` en laadt het paneel opnieuw (`wgLading` in de `key`), ook als
  het al op dat werkgebied openstond.
- Browserregressie: `scripts/test-werkgebied-intake.mjs` en `scripts/test-dossier-aanvullen.mjs`.

### De bronselectie per deelvraag (spoor J)

Dezelfde dock en Vragen-kaart dragen de bronselectie (`Vraagkaart.modus: "bronselectie"`, graph-qa
`agent/bronselectie.py`; zie `docs/architectuur/bronselectie-per-deelvraag.md`). Het kaartje noemt zijn deelvraag
(`deelvraag_id`, ook op de klik en op `intake_antwoord`); "n van N" is de deelvraag van het totaal; elk kaartje
heeft *Verzend* (`isLaatsteVraag`), want wat erna komt hangt af van het antwoord.

- **De stand staat bij de api** (`GET …/bronselectie`, `lib/bronselectie.ts`), niet in de werkplek. Eén inhoud op
  drie plekken (spoor L): de tab Bronnen, de deelvraagpagina (`deelvraagId`) en het paneel naast het gesprek
  (`inGesprek`: de deelvraag van het gesprek volledig, de andere als kop met *Ga verder met deelvraag n*) –
  **`BronnenBijDeelvraag`**. Het artefact Bronselectie ís de tab Bronnen (`artefactPad` en de route sturen erheen).
  Per
  deelvraag de voortgang (`VOORTGANG_LABEL`, groen alleen bij *beoordeeld*, geel bij *opnieuw bekijken*), de
  bronnen met hun rol bij díé deelvraag, de voorstellen met hun stand, de zoekvraag waar ze bij horen (`zoekvraagZin`,
  "zoekvraag a · bestaansrecht", uit `bewijs[].detail.zoekvraag`) en het soort bewijs (`BEWIJS_LABEL`), de
  onderzoekspunten, de zoekbeperkingen en de slotzin (`slotZin`: nooit "volledig"). De volgorde is die van het werk (`ordenVoorstellen`): eerst wat op een besluit wacht, dan
  wat uitgesloten is; wat je in een eerdere stap niet koos staat ingeklapt onder *Niet gekozen (n)*, zodat de rijen die om een
  besluit vragen dezelfde zijn als die op het kaartje. Per voorstel opnemen,
  uitsluiten met reden of heropenen (`besluitBronselectie`); de stappen zet Lex. In het menu ⋯ van een voorstel staan
  *Opnemen met reden…* en, bij een artikel, *Een lid opnemen…* (WA TRM H1, 8 nov 2026): de leden komen lui uit de samenhang
  (`ledenVan`), en het besluit draagt `bron_iri`; een deel dat is opgenomen staat in de regel ("opgenomen: Lid 2"). **Geen *later***: wat je op het
  kaartje niet aanvinkt, is *niet gekozen*; iets toevoegen doe je door de vragen opnieuw te doorlopen, of door
  een bepaling in het tekstveld van het kaartje te typen.
- **Het kaartje van de bepalingen is compact, het paneel beslist** (3 nov 2026, het artefactpatroon van Claude):
  bij `weergave: "paneel"` toont de werkplek `BronselectieKaart` in plaats van `VraagDock`. Die toont de telling (live,
  via `paneelTelling` en het venster-event `BRONSELECTIE_GEWIJZIGD`) met *Bronnen beoordelen* (opent het paneel),
  *Klaar* (`klaarActie`) en regels om zelf bepalingen te noemen (`MeerRegels`, `typActie` met `teksten`; ze worden
  voorstellen in het paneel). In het paneel (`inGesprek`) opent een kandidaat of bron als tab
  ernaast (`GroepRij onOpen`), in plaats van naar de bronpagina te gaan; de bronselectie blijft als tab staan. Onder de actieve
  deelvraag staat *Klaar met deze deelvraag*; die stuurt de actie van het open
  kaartje (`onKlaar`/`klaarVoor` vanuit `WerkplekClient`). Browserregressie: `scripts/test-bronselectie-paneel.mjs`.
- **Een bronselectiebeurt blijft een antwoord met kaartje**: het artefact `bronselectie` maakt er geen
  artefact-item van (anders is de open vraag weg), live (`toonVastgelegdeBeurt`) en na herladen. Het paneel
  opent vanzelf alleen vanaf 800px; daaronder via de balk *laatste artefact* (`bronselectieVanKaart`).
- **De suggesties volgen de methode** (`SUGGESTIES` in `lib/vraagLex.ts`): bij het werkgebied dossier, thema,
  deelvragen, *Bepaal de bronnen per deelvraag*, annoteren, begrippen en als laatste de dekking; bij een deelvraag
  eerst scherper of splitsen, dan de bronnen, annoteren en gedekt.
- **Van deelvraag wisselen** gaat in het gesprek: *Ga verder met deelvraag n* in het paneel zet de deelvraag als
  onderwerp (`VraagLexKnop alleenInGesprek`), en de suggestie *Bepaal de bronnen bij deze deelvraag* stuurt de
  actie `bronselectie`. Kiezen van een onderwerp klapt een open vraag weg (`kiesOnderwerp`), anders staan chip en
  suggesties eronder; *Een vraag stellen ›* haalt hem terug. *Bepaal de bronnen per deelvraag* staat bij de
  werkgebiedsuggesties en gaat ook in een nieuw gesprek verder waar je was.
- De allowlist laat `bronselectie` en `bronselectie/{d}/kandidaten/{k}` door; de stand van een deelvraag zet Lex.
- **De peildatum staat boven de bronnen** (`PeildatumRegel` in `BronnenBijDeelvraag`, dus op de tab, de deelvraagpagina
  en naast het gesprek): de peildatum (standaard de aanmaakdatum), per regeling sinds wanneer de tekst in de graaf
  geldt, en geel als die pas ná de peildatum ging gelden (`toestandMeldingen`). `GET …/toestanden`, faalt stil;
  `haalToestanden` toetst de vorm.
- **De bronverkenner** (`BronKandidaten` op `bronnen/voorstellen`) blijft: alles wat Lex vond, ook zonder
  deelvraag, met het bewijs per methode; `BronnenBijDeelvraag` linkt ernaar. Kan de stand per deelvraag niet laden,
  dan toont de tab de bronnen van het werkgebied met een melding: een storing kost de indeling, niet de lijst.
- Browserregressie: `scripts/test-bronselectie.mjs` (vier deelvragen: 1 → 2, tussenvraag, via het paneel naar
  4, herladen, hervatten, een ander gesprek, de pagina).

### Een regie over deelgesprekken (ADR-012)

"Zoek per deelvraag de bronnen" (of de suggestie met de actie `regie_bronnen`/`regie_annoteren`) laat graph-qa's regisseur
het werk in het werkgebied verdelen. Lex legt eerst het plan voor: een `bevestiging` met `soort: "regie"`, `plan_id` en
`opdracht` (`parseBevestiging`: zonder geldig plan geen knop). *Start de regie (n deelgesprekken)* stuurt
`verstuur({regie})` → `startRun({actie, werkgebied_id, plan_id})`; *Annuleren* zoals bij de andere bevestigingen.

- **Deelgesprekken staan onder hun regiegesprek** in de sidebar (`metDeelgesprekken` in `lib/gesprekGroepen.ts`, op
  `ouder_id`; ingesprongen, `data-deelgesprek`). Elk is een gewoon gesprek met zijn eigen runstand (E6).
- **Live**: een `regie_taak`-event (`onRegieTaak`) ververst de lijst, zodat een deelgesprek verschijnt zodra het start.
- **Stop alles** is de stopknop van het regiegesprek: graph-qa stopt met de regierun ook zijn kinderen.
- **De bundel** is een gewoon bericht met het artefact `regie` (ref `{werkgebied_id, regie_id}`); de chip opent het
  werkgebied (`werkgebiedArtefactVan`).

### Kiezen binnen één artikel, en de reeks

Wijst de vraag een artikel met leden aan (of een beleidsregel met subbepalingen), dan draagt het
`kandidaten`-event een **`keuze`** (`parseKeuze`) met per optie `bron_iri`, `label`, `stand` en
eventueel `gekozen`. De thread toont dan **`KeuzeKaart`**: een listbox, focus erin bij verschijnen.
**Klik (op de regel of het vinkje) of spatie selecteert**; *Annoteer geselecteerde* start **één run
met `doelen`** (`doelenVanKandidaten`). **Enter** annoteert de selectie, of zonder selectie het
onderdeel onder de cursor (een gewone beurt met `doelVanKandidaat`). Een klik start nooit zelf een
run: dan loopt er een beurt op budget terwijl je nog kiest. De stand per onderdeel (nieuw / te
beoordelen / afgerond) staat erbij, en onderaan wat de keuze inhoudt, want elk onderdeel kost budget.

Die run is een **reeks** (graph-qa `agent/reeks.py`): per onderdeel een gewone beurt met een eigen
laag. De events komen ingedeeld binnen (`reeks`, `onderdeel`, en `onderdeel: <bron_iri>` op elk event
ertussen); `lib/api.ts` geeft ze ruw door aan `onReeksEvent`, zodat een fout bij één onderdeel de
stroom niet afbreekt. `lib/reeks.ts` (`verwerkReeksEvent`) maakt er het **`ReeksBlok`** van: per
onderdeel een regel, het lopende open met zijn eigen tijdlijn, een klaar onderdeel ingeklapt met
*Open ›*. Na herladen komt het blok terug uit de berichten: graph-qa bewaart per onderdeel een bericht
met `reeks: {run_id, index, totaal, ouder}` (`reeksUitBerichten`). Niet breken: een afgeronde reeks
herken je aan `reeks.run_id` (de berichten zelf dragen `<run>.<n>`), en bij opnieuw aanhaken aan een
lopende reeks gaat het gehydrateerde blok eerst weg – de eventlog speelt het geheel opnieuw af.

*Open ›* opent het paneel **op dat ene lid**, met een reeksbalk (`ReeksBalk` in
`NodeAnnotatiePaneel`, `reeksNavigatie` in `lib/reeks.ts`): "2 van 3" en ‹ › naar het
buurlid. Bewust niet het hele artikel in één paneel: *Afronden* en *Verwijderen* werken op álle lagen
in beeld, ook op leden die niet gekozen waren. Alleen leden met een vastgelegde annotatie tellen mee
in het bladeren.

### Eén gesprek: Vraag Lex gaat via het centrale venster

*Vraag Lex* zet een vraag klaar in het chatveld; er is geen aparte mini-chat bij het object. Sinds F3b is
dat één mechanisme voor elk object (`lib/vraagLex.ts`): `Onderwerp` is een markering (`{element, view}`)
of een object uit een werkgebied (`{soort, werkgebied_id, id, label}` – deelvraag, bron, kandidaat,
begrip, werkgebied, open punt, juridisch scenario, afleidingsregel, of een artefact van het werkgebied), met per soort een module
in `MODULES` (`chip`, `suggesties`, `verzoek`, `over`).
- **Elk artefact heeft zijn eigen *Bespreek met Lex*** (verzoek gebruiker 9 dec 2026). Een verzameling van het werkgebied
  (dossier, scenario's, bronselectie, annotaties, begrippen, afleidingsregels, open punten) is de soort `artefact` met de
  `ArtefactSoort` als id (`artefactOnderwerp`), en heeft de suggesties van dát artefact (`ARTEFACT_SUGGESTIES`, gekozen uit
  die van het werkgebied, niet de achttien). Een scenario (`scenario`) en een regel (`regel`) zijn objecten met hun eigen
  suggesties; *Vul dit scenario aan* en *Kies een lezing* gaan zo over dát scenario of díe regel. Geen knop met een eigen
  tekst ernaast (*Vul aan met Lex*, *Scenario toevoegen* zijn weg). `app/vraagLex.test.ts` eist het op elke detailpagina
  met `PaginaKop`, ook `ProjectKop` (het werkgebied als onderwerp), en `vraagOverVan` in
  `WerkgebiedArtefactPaneel` geeft elk paneel een onderwerp.

- **Markering** blijft de adviesvraag, byte-gelijk (`vraagLex.test.ts` bevat de oude constructie). De
  rest gaat als `onderwerp` (alleen soort en id's; graph-qa haalt het object bij de api,
  `agent/onderwerp.py`). Een suggestie met een **`actie`** (`ACTIES`, gelijk aan graph-qa `ACTIE_TAAK`;
  de test leest die bron) stuurt `actie` + `onderwerp` + het `werkgebied_id` van het onderwerp, zonder
  modus, context of doel – graph-qa kiest er zonder model een agent en taak bij (F3c, ADR-005).
- **Suggesties per soort** (`SUGGESTIES`, F3d): werkgebied (het dossier aanvullen, *Kies een thema* (spoor I7: `dossier_aanvullen`
  met die tekst – een vraagkaart `thema` met het voorstel van Lex aangevinkt), deelvragen voorstellen, bepalingen zoeken,
  dekking, annoteren, de bepalingen van de deelvragen annoteren, begrippen voorstellen, *Werk alle begrippen uit* (de regie `regie_begrippen`: eerst een voorstel met de kosten, dan per begrip een deelgesprek; de knop vraagt `regiePrompt`), meedenken), deelvraag
  (zoeken, de bepalingen hierbij annoteren, gedekt?, scherper, splitsen),
  begrip (uitwerken, brondefinitie, *Schrijf de uitleg in B1* (spoor I2), voorbeelden, relaties, en *Wat is
  het betekenisverschil met …* met `invullen`: in het veld, de analist noemt het andere begrip). De B1-aandachtspunten staan in `AANDACHTSPUNT_LEX` (gelijk aan graph-qa `kaartacties.TEKST`). Bron en kandidaat hebben alleen vragen
  zonder actie (waarom deze bepaling, verwijzingen, bij welke deelvraag): die gaan met het object naar de
  centrale agent.
- **Het dossier aanvullen** (`dossier_aanvullen`) is in `ACTIES` maar geen taak van een agent: graph-qa
  routeert het naar de vraagkaarten (`INTAKE_ACTIES`; de test leest `Actie` en `ACTIE_TAAK`). Een onderwerp
  met `veld` (van een oude link met `vraag_veld`) zet *Vul het … aan* (`VELD_ZIN`) voorop; graph-qa leest het
  veld uit die tekst, niet uit het onderwerp.
- **`VraagLexKnop`** (`components/werkplek/VraagLexKnop.tsx`): binnen de werkplek zet hij het onderwerp
  via `VraagLexContext` (`kiesOnderwerp` in `WerkplekClient`: chip, leeg veld, focus, op een smal scherm
  het paneel dicht); daarbuiten is hij een **link** naar `vraagUrl` (`/workbench?werkgebied=…&vraag=<soort>:<id>&vraag_label=…`),
  zodat de bewaker van niet-bewaarde wijzigingen hem ziet. `WorkbenchShell` leest `vraag` één keer
  (`onderwerpUitUrl`, streng op soort en id's), haalt de parameters uit de URL en geeft
  `beginOnderwerp` alleen aan het venster waarmee de pagina opende. Hij staat als *Bespreek met Lex* (`primair`)
  in de kop van een detailpagina, en als *Vraag Lex* in de kop van elk paneel naast het gesprek (`PaneelKop.vraag`:
  het bronvenster van een bepaling of stuk, de annotatie, het werkgebied, een begrip, een deelvraag), op de reviewkaart
  (een markering) en in de graafinspector (een bepaling of markering). **Dit vervangt de regel van spoor K** ("geen
  Vraag Lex naast het gesprek"; besluit gebruiker 10 nov 2026): één knop overal, en de suggesties van de soort staan
  daarna boven het invoerveld. Daar zet ook een klik op een deelvraag in de `WerkgebiedSamenvatting` haar als onderwerp
  (`VraagLexContext`, `data-deelvraag-onderwerp`), en *Ga verder met deelvraag n* in de bronselectie is een
  `VraagLexKnop` met eigen `tekst`. `annoteer=`/`meedenk=`
  bestaan niet meer (F3e): de bevestiging komt in het gesprek; `app/geenRunRoutes.test.ts` bewaakt dat.
- **Een bepaling en een stuk** (ontdubbelen PR 5): de soorten `bepaling` (`bron_iri`, werkgebied optioneel, `annotatie`
  als er een laag op ligt) en `stuk` (`connector`, `stuk_id`) maken *Vraag Lex* mogelijk buiten een werkgebied – in het
  bronvenster, op `/bronnen` en op `/annotaties/node`. De link heet `vraag=bepaling&vraag_bron=<urn:bwb:…>` of
  `vraag=stuk&vraag_connector=…&vraag_stuk=…` (streng in `onderwerpUitUrl`). graph-qa kent dezelfde soorten
  (`models.Onderwerp`) en haalt de tekst zelf met zijn tools. *Annoteer dit onderdeel* (en *… opnieuw* met
  `hergebruik`) is een suggestie met een `doel`: hij neemt de bestaande annotatieweg (`startOpties` stuurt het doel en
  geen onderwerp), geen actie. *Neem op in een werkgebied* is geen suggestie: opnemen is een besluit, en dat staat als
  *Opnemen in werkgebied…* in het menu ⋯ van de pagina.
- **Eén knop** (`app/vraagLex.test.ts`): de tekst *Vraag Lex*/*Bespreek met Lex* op een knop alleen in `VraagLexKnop`,
  geen `onVraagOverBron`/`onVraagLex`/`onVraag={…}`, een vraag-URL alleen uit `vraagUrl`.
- Browserregressie: `scripts/test-vraaglex.mjs`.

**De markering in het bijzonder:**

- `WerkplekClient` houdt `onderwerp`. Zolang dat een markering is, toont een **chip** boven het
  invoerveld waar de vraag over gaat en gaat de beurt met `modus: "advies"` + de context.
  De chip verdwijnt na het versturen – anders wordt je volgende vraag ongemerkt ook een adviesvraag.
  Lex vergeet het element daarmee niet: graph-qa houdt het aangewezen element vast in zijn focus
  (`agent/focus.py`), zodat een vervolgvraag zonder chip nog weet over welke markering het ging.
- **Drie vragen staan klaar** (`vraagSuggesties` in `lib/annotatie.ts`, via de markeringmodule): waarom deze klasse, klopt de
  afbakening, en – als de agent een alternatief voorstelde – waarom die andere klasse dan niet. Eén
  klik verstuurt; ze verdwijnen zolang er een beurt loopt, want een tweede vraag zou worden
  afgewezen.
- Het antwoord is een gewone beurt, dus met bronnen, grounding en kopieerknop.
- De chip is UI-state; het bewaarde bericht krijgt een contextregel (`Bij <dit>: <vraag>`, met `overVan`:
  bij een markering `<bepaling>: <fragment>`).
- **De context is één bronnode.** `MODULES.markering.verzoek` (`lib/vraagLex.ts`) stuurt het element, de
  bronnode en als `corpus` de segmenten van de weergave die openstaat – niet alles wat in het gesprek
  geopend is, anders legt Lex een fragment uit artikel 36 naast de tekst van artikel 8. De buren leest
  graph-qa zelf (`context.bestaande_elementen`) en handhaaft die grens nog eens.
- Op een **smal scherm** sluit het artefact al bij de klik op *Vraag Lex*: het paneel ligt daar over
  de chat, en anders typ je in een veld dat je niet ziet. Het versturen sluit het nog eens, als
  vangnet. De focus op de textarea blijft in dezelfde gebeurtenis als de klik: iOS opent het
  toetsenbord alleen binnen een gebruikersgebaar.

## Annotaties buiten het gesprek (`/annotaties`)

Een annotatie is een eersteklas object: een ingang in de sidebar die het hoofdgebied vult, terwijl de
sidebar blijft staan.

- **`AppSidebar`** bezit de gesprekkenlijst (laden, hernoemen, verwijderen) en de mobiele drawer, en
  is gedeeld door `WorkbenchShell` en de annotatiepagina's. In de werkplek wisselt een klik van gesprek
  in lokale state, op `/annotaties` navigeert hij naar `/workbench?gesprek=<id>`. `WorkbenchShell`
  verhoogt `verversSignaal` als een beurt een gesprek aanmaakt.
- **Elk scherm met `AppSidebar` moet de drawer openen.** Onder `lg` is de sidebar verborgen en
  verschijnt de drawer alleen als het scherm `drawerOpen` + `onDrawerSluit` doorgeeft; anders is er op
  een smal scherm geen navigatie, geen account en geen uitloggen. De hamburger zit in de gedeelde
  `components/werkplek/MobieleTopbar.tsx`; `components/werkplek/sidebar.test.ts` bewaakt dat elk
  scherm met `AppSidebar` `drawerOpen` en `onDrawerSluit` doorgeeft.
- **De drie overzichten – Annotaties, Werkgebieden, Begrippen – zien er hetzelfde uit** (besluit
  gebruiker 21 okt 2026): onder de kop één balk, `components/ui/OverzichtBalk` (een vaste indeling sinds 7 nov
  2026: op een telefoon de filterknoppen met tellers op één scrollende regel, het zoekveld over de volle breedte en dan
  *Door mij bewerkt* met eventueel iets extra's; vanaf `sm:` de filterknoppen links en het zoekveld rechts op één
  regel, *Door mij bewerkt* eronder), en daaronder kaarten in twee kolommen (`AnnotatieKaart`, `WerkgebiedKaart`,
  `BegripOverzichtKaart`) met de naam als link en onderaan *Openen* en *Verwijderen* in `KaartActies`
  (`components/ui/Pagina`, 7 nov 2026): twee gelijke helften op elke breedte, even hoog, nooit een knop die met
  `ml-auto` wegspringt. *Door mij bewerkt*
  komt overal uit de audit (de api, `mijn`).
- **Eén status per object** (besluit gebruiker 16 dec 2026, `docs/architectuur/plan-statussen.md`; `lib/status.ts`,
  vormtest `app/status.test.ts`). De api bepaalt de weergavestatus (`api/app/weergavestatus.py`) en geeft hem mee als
  `stand: {status, reden}`: *Te doen · Geaccordeerd · Gevalideerd · Besloten · Afgewezen · Vervangen*. Een concept gaat op in *Te
  doen*, herbeoordelen ook; *Gevalideerd* is de hoogste trede (geen stempel ernaast); *Afgewezen* is neutraal. Een
  kaartje, rij of kop toont hoogstens één status, met `StandLabel` (`components/ui/Lijst`), en bij *Te doen* de reden als
  gele regel onderaan, vlak boven de knoppen (`OverzichtKaart stand`): "Beoordelen: 2 markeringen staan nog open.", "Accorderen: eerst 1 open
  punt besluiten.", "Herbeoordelen: …", "Voorstel van Lex: …". Kenmerken (Generiek, Beleidsregel, context) staan in de
  ondertitel, niet als tweede label. `lib/status.ts` draagt alleen woord en toon, als kopie van de api
  (`api/tests/test_weergavestatus.py` bewaakt de drift); de webapp rekent geen status, behalve *Te doen* voor de
  herbeoordelingen van het kader, die de api apart geeft (`teDoenStand`). De chips van een overzicht zijn *Alle* plus de
  statussen van de soort (`statusFilters`): een begrip *Te doen · Geaccordeerd · Gevalideerd · Vervangen*, een regel ook
  *Afgewezen*, een annotatie *Te doen · Geaccordeerd*, een juridisch scenario *Te doen · Geaccordeerd · Gevalideerd*
  (gevalideerd na een naspeling op deze inhoud waarin elke stap klopte), een open punt *Te doen · Besloten*, en de
  bronselectie van een deelvraag *Te doen · Geaccordeerd*. Eén woord voor één ding: *Annotatie accorderen*, een markering
  is *afgewezen*, een regelvoorbeeld *Juist*, en wat Lex zelf naliep heet *Nagekeken door Lex* (een signaal, geen oordeel
  van een mens). Een waarschuwing bij een deelvraag (*Nog zonder gebeurtenis.*) staat in de tekst, niet als tweede pil. Ze sluiten elkaar uit en tellen op tot *Alle*. In `/begrippen` en
  `/afleidingsregels` filtert en telt de api: de chip gaat als `stand=…`, de tellers komen uit `per_stand`; in de URL
  staat `status=…` (`zetStatusParam`, `apiTellers`). Een oude link op `status=concept` opent *Te doen*, op de
  beleidsregel *Geaccordeerd*, en `?weergave=afgerond` van de annotaties *Geaccordeerd*.
- **`/annotaties`** (`AnnotatiesClient`) heeft de weergaven *Alle* (per regeling), *Te doen* (eerst wat te beoordelen is,
  rood → geel → langst stil, dan wat alleen nog geaccordeerd moet worden; `sorteerTeDoen`) en *Geaccordeerd* (per regeling). De
  stand staat in de URL (`?weergave=te_doen`, via `replace` – een weergavewissel is geen stap in de geschiedenis); een oude
  link (`te-beoordelen`, `af-te-ronden`, `alles`) komt op zijn opvolger uit. De kaart toont een **JAS-kleurstrip**
  (`KleurStrip`) met de klasseverdeling. Sorteer-, groepeer- en zoeklogica staan in
  `lib/annotatieOverzicht.ts`.
- **Eén annotatieoverzicht** (plan annotaties-en-begrippen-scheiden A2/A3): de inhoud is `AnnotatieOverzicht`, en
  `AnnotatiesClient` is alleen de schil met de keuzelijst *Werkgebied* (`data-werkgebied-filter`, `?werkgebied=` in de
  URL). Met een werkgebied komt de weergave *Nog niet geannoteerd* erbij (de eenheden met stand `nieuw`, met *Vraag Lex*)
  en *Geen markeringen*; de kaart opent de annotatie met `?werkgebied=` (`nodeLink(doel, werkgebiedId)`). Het artefact
  JAS-annotaties van een werkgebied is hetzelfde overzicht met het werkgebied vast. `app/annotatieOverzicht.test.ts`
  bewaakt dat er geen tweede overzicht naast komt.
- **Het overzicht toont de gedeelde lagen** (`lijstLagen` → `app/api/annotatie/lagen` plus
  `…/v2/node-lagen`): één annotatie per bepaling voor iedereen, zodat Lex een al geannoteerde bepaling
  kan hergebruiken. Een kaart met een `bron_iri` opent de bronnode-weergave (`/annotaties/node`), de
  rest het artikeldocument. *Door mij bewerkt* (`mijn=true`) beperkt tot lagen waar je zelf iets aan
  deed – een laag heeft geen eigenaar, de API leest dat uit de audit. De kaart telt verouderde
  markeringen apart. Alle query-parameters gaan ongewijzigd door de BFF-route; een parameter die daar
  sneuvelt faalt stil.
- **Verwijderen werkt voor annotatie, werkgebied en begrip gelijk** (besluit gebruiker 21 okt 2026,
  `lib/verwijderen.ts`): echt wissen (api), één knop `components/ui/VerwijderKnop` (*Verwijderen*, tweede
  klik *Verwijderen?*, `aria-label` "<Soort> verwijderen", de tooltip zegt wat weggaat en wat blijft) op
  dezelfde plekken, en daarna een toestand in plaats van een fout:

  | | paneel naast het gesprek | pagina | lijst |
  |---|---|---|---|
  | annotatie | `ArtefactInhoud` | nodepagina (dezelfde inhoud) | `AnnotatieKaart` in `/annotaties` (`verwijderAnnotatie`: eerst de weergave) |
  | werkgebied | `WerkgebiedInhoud` in `WerkgebiedArtefactPaneel` | kop van `WerkgebiedClient` | kaart in `WerkgebiedenClient` |
  | begrip | menu ⋯ van `BegripCompact` | menu ⋯ in de kop van `BegripPagina` | rij in `BegrippenOverzichtClient` |

  Een verwijderd werkgebied of begrip geeft een 404 met `{fout: "verwijderd", op, door}`; `verwijderdUit`
  leest die en het paneel of de pagina zegt "Dit werkgebied is verwijderd op … door …" (`data-verwijderd`).
  Een lijst haalt de rij meteen weg en zet hem bij een fout terug; een 412 laadt opnieuw. Verwijder je het
  werkgebied waarin de werkplek staat vanuit het paneel, dan verlaat de werkplek het (`onVerwijderd`).
  Een vervangen begrip heeft geen knop (verwijder de opvolger).
  **In beeld heet het altijd *verwijderen*** (spoor I5): niet weghalen, wegklikken of "haalt … weg".
  `app/verwijderenNietWeghalen.test.ts` toetst de tekst buiten commentaar in `app/`, `components/` en `lib/`;
  graph-qa heeft dezelfde toets op zijn strings (`tests/sjablonen/test_verwijderen_niet_weghalen.py`).
  `metSpoor` met `annotatie_verwijderen`,
  `werkgebied_verwijderen` en `begrip_verwijderen`. Archiveren bestaat niet meer.
- **Verwijderen staat in het menu ⋯ van de kop**: onderaan in het menu van `AnnotatieKop`
  (`onVerwijder`, alleen als er een laag in beeld is), als `MenuKnop gevaar`. Elke gebruiker mag het, ook
  op een afgeronde annotatie; de audit legt vast wie. `NodeAnnotatiePaneel.verwijder` stuurt
  `weergave/verwijder` met de revisies in beeld (412 als iemand intussen iets wijzigde) en laadt
  opnieuw. Lex annoteert zo'n bepaling bij een volgende vraag opnieuw.
- **Een annotatie gaat naar de prullenbak** (24 nov 2026; api `annotatie_prullenbak.py`, rekenkern
  `lib/annotatiePrullenbak.ts`, componenten in `components/annotaties/Prullenbak.tsx`):
  - **De bevestiging noemt wat er verloren gaat** (`VerwijderBevestiging`, een venster, op beide plekken: het menu van het
    paneel en de kaart in `/annotaties`): "9 markeringen, waarvan 7 beoordeeld, gaan naar de prullenbak", de begrippen en
    afleidingsregels die ernaar verwijzen, en hoe lang je terug kunt (`POST weergave/verwijder-impact`, `impactZinnen`).
    In de lijst staat het venster in `AnnotatiesClient`, niet in de kaart: die verschuift bij hover, en dat verplaatst
    een `fixed` venster. `VerwijderKnop onKies` opent zo'n eigen bevestiging in plaats van de tweede klik.
  - **Het paneel** (`PrullenbakBlok` in `NodeExtra`): "Deze annotatie is verwijderd op … door …", tot wanneer ze bewaard
    blijft en *Terugzetten* (`POST prullenbak/{id}/terugzetten`). Staat er intussen een nieuwe annotatie, dan zegt het
    paneel dat en biedt *Vergelijken* (toen naast nu, `Vergelijking`); terugzetten kan dan pas na het verwijderen van de
    nieuwe. Zonder item (geleegd, of van vóór de prullenbak): definitief, geen knop.
  - **De lijst** meldt na verwijderen "staat in de prullenbak" met *Terugzetten*.
  - **Bron verwijderd**: een passage van een begrip (`BegripPassages`) en een drager van een regel (`DragerBron`) met
    `bron_verwijderd` tonen `BronVerwijderdRegel` (wanneer, door wie, nog terug te zetten of definitief, en *Naar de
    bepaling*), in plaats van een stil lege of "verdwenen" passage.
  - Browserregressie: `scripts/test-annotatie-nodes.mjs` (met `PRULLENBAK_SCREENSHOT=<map>` beelden breed en op 390 px).
- **Hergebruik en "opnieuw annoteren" staan bij de annotatie in het gesprek** (`HergebruikMelding`).
  Het `hergebruik`-event (`parseHergebruik`) zegt welke leden uit de laag kwamen; de melding blijft na
  herladen omdat graph-qa hem in het chatbericht zet (`Bericht.hergebruik`). *Lex opnieuw laten
  annoteren* start een run met `hergebruik: "opnieuw"` en de bronnode van de beurt (`annotatie_doel`) –
  zonder doel zou de agent de bepaling opnieuw moeten zoeken. Die ronde vult de laag aan; wat
  beoordeeld is blijft staan.
- **Verouderde markeringen zijn historie** (`splitsVerouderd`). Is de wettekst van een lid veranderd,
  dan zet de API de oude markeringen op `verouderd`: ze lichten niet op en staan niet in de
  reviewlijst, maar wel ingeklapt onder *Historie – tekst gewijzigd*, met het oordeel van toen
  (`LIFECYCLE_LABEL`).
- **`/annotaties/node`** toont een bronnode-annotatie op eigen benen, bewust zonder `onVraag`: er is
  geen chatveld om een vraag in klaar te zetten – daarvoor is *Openen in de werkplek*.

**Eén inhoud, twee schillen.** `components/werkplek/ArtefactInhoud.tsx` draagt de wettekst, de
reviewlijst en alle handlers; `NodeAnnotatiePaneel` zet hem in de `Dialog`-schil en de annotatiepagina
is de tweede schil (hetzelfde patroon als `DisclaimerClient` en `InstellingenInhoud`). Een
**bronnode-annotatie** gebruikt dezelfde inhoud: `NodeAnnotatiePaneel` haalt de v2-weergave op en
vertaalt die via `lib/annotatieNodeAdapter.ts` (codepoints per bronnode ⇄ UTF-16 in de samengestelde
bron). **Bouw geen tweede weergave, breid de adapter uit** – een eigen paneel verliest alle opmaak en
bediening. `ArtefactInhoud` heeft daarvoor de optionele haak
`extra` (blokken onder de reviewlijst, zoals "overspant meerdere bepalingen" en de voortgang per
bepaling). De paginaschil (sidebar, mobiele topbar, terug naar het overzicht) is gedeeld in
`components/annotaties/AnnotatiePaginaSchil.tsx`.

**Escape handelt de inhoud zelf af** (selectie → bedieningsrij → gekozen element → `onSluiten`),
want de `Dialog`-schil is er niet altijd. `NodeAnnotatiePaneel` geeft `Dialog` daarom (op de Tekst-tab) een **no-op**
`onEscape`; reageert die ook, dan springt Escape in één klap door alle lagen heen.

**Het kruisje staat altijd rechtsboven.** De kop van `ArtefactInhoud` is de vaste `PaneelKop` (`AnnotatieKop`): titel
met ↗ ⋯ ✕, daaronder de status links en *Annotatie accorderen* rechts; verwijderen staat in het menu ⋯. In één
wrappende rij verhuist het kruisje mee zodra de ruimte krap wordt. Sluiten zit op dezelfde plek en met
hetzelfde icoon (viewBox 20, `strokeWidth` 1.6) als in `InstellingenDialog`, `DisclaimerDialog`,
`FeedbackDialoog` en de gesprekkendrawer.

**Historie** (`components/annotaties/RevisieHistorie.tsx`, logica in `lib/revisies.ts`) staat in de
`extra`-haak van het paneel: per revisie van de lagen in beeld wie wat wanneer deed, pas geladen bij
openklappen en opnieuw bij een nieuwe revisie. Een geraakt element kies je met één klik. Alleen-lezend:
de api bewaart geen oude inhoud, dus er is geen "toon de laag zoals hij toen was".

**Afronden** zit in de kop van `ArtefactInhoud` (dus in beide schillen) en zet de status van elke laag
in beeld (`NodeAnnotatiePaneel.status`, `POST lagen/{id}/status`). Expliciet, want "alle elementen beslist" is niet hetzelfde als klaar zijn;
heropenen kan altijd. Afronden **bevriest de hele annotatie** (`isDocumentVergrendeld`): de handlers
vallen stil, de selectie-popover verdwijnt, `a`/`x`/`c` doen niets en een melding boven de lijst legt
het uit. De API weigert die mutaties toch met een 409, maar de UI laat het slot zien in plaats van die
fout af te wachten.

## Werkgebieden (`/werkgebieden`)

Spoor D, levering 1 (zie `docs/PLAN.md` en `../api/CLAUDE.md` §*Werkgebieden*). Een werkgebied brengt
bepalingen samen rond één analysevraag; het is, net als een annotatie, een ingang in de sidebar en
bestaat los van de gesprekken.

- **BFF**: `app/api/werkgebieden/route.ts` (lijst, aanmaken) en `…/[...pad]/route.ts`. Die laatste
  laat alleen de vormen uit `isWerkgebiedRoute` (`lib/werkgebied.ts`, getest) door – geen generieke
  proxy; een nieuwe api-route vraagt daar een regel. De query gaat ongewijzigd mee
  (`verwachte_revisie` bij DELETE). De inventaris en elke POST onder `begrippen` (koppelen toetst
  tegen de inventaris) krijgen 90 s, want de api haalt per regeling de bronboom uit de graaf.
- **Een werkgebied is een project** (spoor G2, naar de mock-up v4). `app/werkgebieden/[id]/layout.tsx`
  zet `WerkgebiedProject` om alle pagina's eronder: die laadt het werkgebied één keer, draagt `muteer`,
  verwijderen, de meldingen en de bewaker van niet-bewaarde wijzigingen, en laadt de stand voor tellers en
  kaarten (`useWerkgebiedStand`: eigen gesprekken, begrippen, kandidaten, annotatie-werkvoorraad – elk faalt
  stil, dan geen getal). Vraagt een pagina tegelijk hetzelfde (de begrippen in het kader), dan deelt ze het lopende
  verzoek (`gedeeldeGet` in `lib/api.ts`); een mutatie (elke niet-GET via `bff()`) vergeet die lopende verzoeken, zodat een
  herlaadactie erna vers vraagt. `muteer` draagt `bezig` (het aantal lopende mutaties): een knop die muteert staat dan uit,
  net als bij `useBegrip` en `useScenario`. Pagina's lezen het met `useWerkgebied()`. Een tabwissel is een navigatie (eigen URL,
  Terug werkt) maar laadt niets opnieuw: de layout blijft staan.
  - **Vijf tabs als paden, zes met de proefvlag `documenten`** (`PROJECT_TABS`, `projectPad` in `lib/werkgebiedPaden.ts`): Overzicht
    (`OverzichtTab`: tellers, de analyseopdracht met de analysevraag centraal (activiteit 1: analysevraag,
    praktijkvoorbeelden, afbakening, gebeurtenis; `ANALYSEOPDRACHT_VELDEN`), het blok *Startactiviteiten* (G8,
    `StartActiviteiten`, rekenkern `lib/startactiviteiten.ts` op de gegenereerde `lib/jasStartactiviteiten.ts`): a –
    aanleiding (code en toelichting), context en doel (codes en toelichting), b – projecttypologie, c – de activiteiten.
    **Elk gegeven staat op één plek** (besluit gebruiker 9 dec 2026, Leidraad §2.2 tegenover Handleiding §3.3.2):
    aanleiding, context en doel staan alleen in dit blok, niet in de analyseopdracht (`STARTACTIVITEIT_A_VELDEN`); de
    samenvatting naast het gesprek en de Markdown noemen ze wel (`DOSSIER_VELDEN` is beide lijsten na elkaar). Op het
    overzicht alleen-lezen met *Dossier*; bewerken op het artefact Dossier, waar het blok vóór de analyseopdracht staat, met
    één *Bewerken* in de kop (a, b en c in één formulier, één PATCH met alleen wat veranderde bij *Opslaan*), het advies bij de aanleiding als `Voorstel` met *Overnemen* of *Aanpassen*, een afwijking vraagt
    een reden; browserregressie `scripts/test-startactiviteiten.mjs`), deelvragen als rijen naar hun
    pagina, de laatste gesprekken, de artefacten), Gesprekken (`GesprekkenTab`: de eigen gesprekken, een klik
    opent de werkplek), Bronnen (`BronnenRegister` om `BronnenBijDeelvraag`, spoor K/L: **één lijst, per deelvraag
    getoond** (methode 1f/1g) – per actieve deelvraag een `Groep` met haar voortgang en haar bronnen als `GroepRij`
    (bepaling als titel, regeling · rol · annotatiestand · "ook bij deelvraag n" eronder, *Geselecteerd* of
    *Context*), de voorstellen van Lex bij die deelvraag (*Ter beoordeling*) met *Opnemen* / *Uitsluiten…* /
    *Heropenen*, de onderzoekspunten, en wat bij geen deelvraag hoort onder *Zonder deelvraag*; erboven de
    afbakening als tekst, zoeken, rolfilter en *Bespreek met Lex*; rol en verwijderen
    achter ⋯), Artefacten (`ArtefactenTab`: zeven kaarten,
    `artefactKaarten`) en Historie (`HistoriePagina` → `HistorieTab`: de audit als zinnen, nieuwste eerst; de vijfde
    tab sinds 3 nov 2026).
  - **Detailpagina's** (`DetailPaginas.tsx`): `artefacten/[soort]` – `dossier` (de velden, *Bewerken* in
    een venster `GegevensDialoog` – met het TOOI-thema (spoor I6: een keuzelijst per hoofdthema uit
    `lib/tooiThemas.ts`, gelijk aan de api-snapshot, en het voorstel van Lex uit `…/thema-voorstel` met
    *Overnemen*) –, het beheer van de deelvragen), `bronselectie`, `annotaties` (de
    `AnnotatieOverzicht` met het werkgebied vast, zie *Het artefact JAS-annotaties* hieronder) en `begrippen` (`BegrippenKader` met de tabs *Begrippen*, *Markeringen* (`?deel=markeringen`) en *Samenhang* (`?deel=samenhang`, `SamenhangTab`); een oude link met `?begrip=` gaat
    naar de pagina van het begrip) –, `deelvragen/[did]` (`DeelvraagPaneel` op een pagina, `SplitDetail`: links de
    deelvraag met haar bronnen, rechts de analysevraag en de andere deelvragen),
    `historie` en `bronnen/voorstellen` (`BronKandidaten`).
  - **Een artefact is een bestaand object** (besluit 26 okt 2026): geen eigen opslag, de kaart leest wat
    er ligt. *Specificaties* blijft gereserveerd.
  - **Het idioom staat in `components/ui/Pagina.tsx`**: `PaginaKop` (kruimelpad, titel, één zin, meta,
    hoogstens twee knoppen), `TabLinks` (links met `aria-current`; een teller hoort in de naam, "Bronnen
    (4)"), `Kaart`, `SplitDetail` (inhoud plus een zijkolom van 20rem, naast elkaar zodra het **blok** 48rem breed is:
    een containerquery, geen schermbreedte en geen plek, dus ook vergroot en in een breed paneel; zie *Tekst en lijst*),
    `ObjectRij` (titel, subregel, status, chevron – geen knoppen en geen IRI's in een rij) en `Teller`.
  - **Een oude link met `?tab=`** gaat server-side naar zijn nieuwe plek (`oudeTabNaar`): bladwijzers en
    berichten van vóór G2 blijven werken. Bouw zelf geen `?tab=` meer; gebruik de padhelpers.
  - **De kop** (`ProjectKop`) draagt *Bespreek met Lex* met het werkgebied als onderwerp (een gesprek dat bij het
    werkgebied hoort, met zijn suggesties; tot 9 dec 2026 heette dat *Nieuw gesprek*); het rapport en verwijderen staan in
    het menu ⋯. Een leeg gesprek in het werkgebied is de *+* in de zijbalk.
- **Elk juridisch object heeft een eigen pagina** (spoor G3; paden in `lib/werkgebiedPaden.ts`):
  - **Bepaling** `/bronnen?bron_iri=…[&werkgebied=]` (`components/bronnen/BronPagina`): de letterlijke
    wettekst met álle markeringen in hun JAS-kleur (`WettekstBlok groot`; een klik opent het element), de
    elementen als rijen, wat de kennisgraaf weet (`BepalingFeiten`, met alle gegevens uit de kennisgraaf ingeklapt via `KnoopFeiten`), de werkgebieden met deze bepaling
    (`lijstWerkgebieden({bronIri})`) en *Opnemen in werkgebied…* in het menu ⋯. Met `werkgebied` gaat het kruimelpad via
    dat werkgebied en staat *Bespreek met Lex* over de bronselectie in de kop. Het bronregister linkt hierheen.
  - **JAS-element** `/annotaties/element/[id]` (`components/annotaties/ElementPagina`, `haalElementDetail`):
    het bronvoorkomen, de classificatie met *Waarom?*, en accorderen, afwijzen met een reden of heropenen
    (`beslisElement`, tegen de laagrevisie en bronstand van het element). Klasse en grens aanpassen blijft in
    de annotatie van de bepaling, waar de buren ernaast staan. De reviewkaart (*Open als pagina*) en de
    passages van een begrip (*Element*) linken hierheen.
  - **Begrip** `/werkgebieden/[id]/begrippen/[begrip]` (`BegripPagina` → `BegripInhoud`, onder `WerkgebiedProject`); het
    oude pad `/begrippen/[wg]/[id]` is een doorverwijzing.
    Een rij in het kader, het begrippenoverzicht (`kaartUrl`), de samenhangsgraaf en het paneel naast het gesprek openen hem.
- **Het overzicht** (`WerkgebiedenClient`): statusfilter met tellers (`lib/werkgebiedOverzicht.ts`; de
  status in de URL, `?status=`), *Door mij bewerkt* (`lijstWerkgebieden({mijn})`) en zoeken op naam,
  analysevraag, afbakening en context, client-side. **Aanmaken gaat via Lex**: er is geen formulier
  meer, wel *Bespreek met Lex* rechtsboven (`VraagLexKnop primair overzicht="werkgebieden"`, 9 dec 2026): een vers gesprek
  (`overzichtUrl`, `/workbench?start=werkgebieden`) met de suggesties van het overzicht boven het invoerveld tot de eerste
  beurt (`overzichtSuggesties`, `overzichtUitUrl`, één keer gelezen en uit de URL gehaald; de oude `?start=werkgebied`
  telt ook). *Stel een nieuw werkgebied samen* is een gewone vraag: graph-qa herkent hem in code
  (`is_werkgebiedvraag`) en start de vraagkaarten. De werkplek verstuurt niets zelf.
- **Verwijderen** (in het menu ⋯ van de kop, en per kaart in de lijst) wist het werkgebied echt; zie
  §*Annotaties buiten het gesprek* voor hoe verwijderen overal gelijk werkt.
- **Gedeeld, dus elke mutatie draagt de revisie in beeld.** Alle mutaties lopen via één `muteer` in
  `WerkgebiedProject`. Een 412 (`revisie_conflict`) laadt de nieuwste stand en zegt dat iemand anders
  het werkgebied wijzigde; de handeling wordt **niet** stil opnieuw uitgevoerd, want op de nieuwe stand
  kan ze iets anders betekenen. Een fout die over de invoer gaat (409 `al_opgenomen`, 422 van de
  graaf) vangt het formulier zelf af via `opFout`.
- **Op een artefact lees, bewerk en besluit je; zoeken en maken gaat via het gesprek** (4 nov 2026, het
  artefactmodel van Claude). Een bepaling zoeken en toevoegen staat daarom niet op de tab Bronnen of in het paneel,
  maar is een suggestie (*Noem een bepaling*, actie `bepaling_toevoegen`, bij het werkgebied en een deelvraag) of
  een regel op het compacte kaartje: één bepaling per regel (`MeerRegels`), Lex zet ze als voorstel (*zelf genoemd*) in
  het paneel, en daar lees en besluit je, net als bij de voorstellen van Lex. Op de tab staat *Bespreek met
  Lex*. Bouw geen eigen zoekvenster op een artefact. Verwijderen is een `BevestigKnop` en laat de
  bepaling en haar annotaties staan.
- **Nog zonder begrip** (`NogZonderBegrip` op de tab *Markeringen* van `BegrippenKader`, rekenkern `lib/begrippentabel.ts`; plan
  begrippen-uit-markeringen S2): alleen wat tussen *Te doen* (de voorstellen van Lex) en de begrippen in valt – de
  markeringen die nergens landen en in geen open voorstel zitten, per term (`termenZonderBegrip`) en per blok in de volgorde
  van de methode (`BLOKKEN`: sokkel, betrekkingen, variabelen/tijd/parameters, regels; brondefinities, voorwaarden en
  operatoren als open blokken, niet ingeklapt: besluit gebruiker 16 dec 2026). Er staat geen kop met tellingen boven: de blokken zijn de termen zonder begrip (vraag gebruiker 17 dec 2026). Alleen akkoord bevonden markeringen tellen (`beoordeeld` in de dekking: akkoord, aangepast of gepubliceerd); een voorstel van Lex dat nog niemand beoordeelde, staat er niet tussen (vraag gebruiker 17 dec 2026). Een rij klapt uit naar de
  markeringen (aan te vinken, zo splits je een homoniem) en één handeling tegelijk: *Begrip maken*, *Koppelen aan begrip*
  (ook *als waarde*, `kan_waarde`) of *Geen begrip* met een reden, elk met `BewerkVoet`. Vink je meer termen aan (het
  vinkje rechts in de rij), dan verschijnt *Eén begrip maken* (`samenGekozen`: de markeringen van de gekozen termen, als duiding). Eén term maak je een begrip in de uitgeklapte rij. Een nieuw begrip opent meteen, zodat je het daar uitwerkt (met *Bespreek met Lex*; vraag gebruiker 17 dec 2026). Wat bewust geen begrip kreeg, staat onder *Geen begrip* met de reden en *Terughalen*
  (`geenBegrip`, `DELETE …/dekking/buiten-behandeling/{id}`). Faalt de dekking of de lijst van voorstellen, dan staat er
  een `LaadStand` en geen termen (zonder de voorstellen zou een term uit een open voorstel dubbel staan); een onvolledige
  dekking (`volledig: false`) staat als waarschuwing bovenaan. Na *Koppelen*, *Geen begrip* of *Terughalen* zegt een
  `aria-live`-regel wat er gebeurde en krijgt het blok de focus; Escape en Enter werken in de velden zoals in elk
  bewerkveld (`bewerkToets`). Kies je andere termen, dan begint de voorgestelde naam van *Eén begrip maken* opnieuw. Na
  een 412 bij *Koppelen* haalt de rij de nieuwe revisie op en probeert het één keer opnieuw: koppelen voegt alleen
  passages toe, dus een tussentijdse wijziging van het begrip gaat niet verloren (bewuste uitzondering op "na een 412
  niet stil opnieuw", review 17 dec 2026). **Dit is de enige plek waar een begrip uit markeringen
  ontstaat** (plan annotaties-en-begrippen-scheiden A4; `app/begripMaken.test.ts`: `maakBegrip` alleen hier, koppelen
  hier en op de begrippagina). Geen filters, geen tabel en geen bulkknoppen: een voorstel beoordelen gebeurt bij *Te
  doen*, Lex aan het werk zetten via *Bespreek met Lex*.
- **Passages toevoegen aan een begrip** (vraag gebruiker 17 dec 2026: aansluiten op de pagina Markeringen in plaats van
  een eigen venster met een bronboom): *Passages toevoegen* in het blok *Passages* van een begrip is een link naar de tab
  *Markeringen* met het begrip als doel (`artefactPad(id, "begrippen", { deel: "markeringen", voor })`, `?voor=`). Daar
  staat bovenaan het begrip met de rol van de nieuwe passages en *n passages toevoegen* · *Annuleren* (terug naar het
  begrip); de keuze *Zonder begrip* / *Alle markeringen* (`termenVoorBegrip`): alle toont ook wat al een ander begrip
  aanduidt ("duidt al “…” aan"), want zo'n passage kan de definitie van dit begrip dragen, maar nooit wat al bij dit
  begrip hoort of onder *Geen begrip* staat. Een term kies je met het vinkje rechts (half als je een deel koos), losse
  markeringen in de uitgeklapte rij. Toevoegen koppelt met de revisie van nu (één keer opnieuw na een 412) en gaat terug
  naar het begrip. *Geen begrip* en *Eén begrip maken* staan er dan niet.
- **Eén weergave van markeringen per term** (generieke componenten, 17 dec 2026; `app/markeringTermen.test.ts`):
  `components/werkgebieden/MarkeringTermen.tsx` – `MarkeringTermen` (de blokken als `Groep`), `TermRegel` (de rij van een
  term met het vinkje, het aantal markeringen, de begrippen die hij al aanduidt en de klasse) en `MarkeringKeuze` (de
  markeringen van een term, elk met een vinkje). *Nog zonder begrip* en *Passages toevoegen* gebruiken ze; geen eigen rij
  met `data-term-rij` ernaast.
- **Het artefact JAS-annotaties is het annotatieoverzicht** (plan annotaties-en-begrippen-scheiden A3): dezelfde
  `AnnotatieOverzicht` als op `/annotaties`, met het werkgebied vast (`werkgebiedId`, geen keuzelijst). Per regeling de
  lagen van het werkgebied (`GET /v1/annotatie/node-lagen?werkgebied_id=`), een contextbron met het label *context*, en
  de eenheden *Nog niet geannoteerd* (met *Vraag Lex* over die bepaling) en *Geen markeringen*. Een onvolledig antwoord
  (`volledig: false`) staat als melding met het open punt. Een kaart opent de annotatie met `?werkgebied=`, zodat de
  reviewkaart het begrip kan noemen. Geen selectievakjes en geen begripshandelingen: die staan in het kader
  (`app/annotatieOverzicht.test.ts`; de oude tab Elementen met `SelectieBalk` en `DekkingBalk` is weg).
- **Samenhang** is de samenhangsgraaf met de bronselecties als doelen en focus (`useGraafStand` met
  stabiele doelen – een nieuw doel-object per render laadt eindeloos opnieuw) en `benaming` op het
  werkgebied in plaats van het antwoord. Opnemen kan in de inspector (`bijKnoop`), altijd met een rol.
  De suggestielijst die hier stond, is vervangen door de kandidaten van Lex op de tab Bronnen.
- **De pagina is raadplegen** (F3e). Wat Lex met een werkgebied doet – deelvragen voorstellen of
  verbeteren, bepalingen zoeken, de dekking, annoteren, begrippen voorstellen, meedenken, een begrip
  uitwerken – vraag je in het gesprek: met **één *Bespreek met Lex* in de kop van een detailpagina**
  (`VraagLexKnop primair`; spoor G2 verving *Vraag Lex* per rij, besluit 26 okt 2026), ook in de kop van het
  project, en dan een suggestie of een eigen vraag (§*Eén gesprek*). Geen knop in een rij;
  naast het gesprek één *Vraag Lex* in de kop van het paneel (ontdubbelen PR 5). Op de
  pagina staan geen knoppen die Lex starten, en de werkplek start niets vanuit de URL. De pagina toont
  wat Lex opleverde en draagt de handmatige besluiten erover. Er is daardoor geen BFF-route meer die een
  run start: de vier statische routes (`deelvragen-run`, `kaart-run`, `bronnen-run`, `begrippen-run`)
  en `annoteer=`/`meedenk=` zijn weg, en `app/geenRunRoutes.test.ts` bewaakt dat ze niet terugkomen.
- **De bronverkenner** (fase A; sinds spoor J alleen om rond te kijken): `BronKandidaten` op
  `bronnen/voorstellen`, in het deelvraagpaneel en als artefact `bronnen` – zonder zoekknop, zonder vinkjes,
  actiebalk of besluiten. Kiezen gaat per deelvraag in de bronselectie; zoeken doet de bronselectie zelf (er is
  geen suggestie *Zoek bepalingen* meer). De strook toont de laatste ronde (`bronnen-runs/laatste`) en de
  kandidaten.
  - **Per kandidaat** de rol als badge (kern / afhankelijkheid / aanverwant, met uitleg) en het bewijs
    per methode in gewone woorden (`bewijsZin` in `lib/bronKandidaten.ts`: "verwezen vanuit Artikel 9,
    lid 1 (“artikel 8”) – uitzondering"). Per methode de telling en "onvolledig" als ze haar plafond
    raakte. Filters *Voorstellen* / *Uitgesloten* / *Opgenomen* (`filterVan`: met de hand opgenomen telt als
    opgenomen, een oud *later* als voorstel).
  - **Rijen per regeling** (spoor K, was een boom in H2): de kandidaten per regeling als `Groep`, in de volgorde
    van de wet (`rijenPerRegeling` over `bouwBoom`, de plek uit `usePlaatsen`), per rij de plek ("Artikel 9 · Lid
    2"), de rol en één zin bewijs (`bewijsSamenvatting`); *Bewijs* klapt het hele bewijs uit. `BronBoom` blijft
    alleen waar je kiest met vinkjes: het koppelvenster van een deelvraag en de termpagina.
  - De allowlist (`isWerkgebiedRoute`) laat alleen `kandidaten` (lezen) en `bronnen-runs/laatste|{run}` door,
    nooit een besluit op een kandidaat, een kale POST op `bronnen-runs` of `…/uitkomst|loopt|mislukt`.
  - **Werkgebied vanuit een overzicht**: onderaan `OverzichtPaneel` de knop *Maak hier een werkgebied van*
    (`WerkgebiedUitOverzicht`): naam en analysevraag vooringevuld, de bepalingen uit het overzicht
    (`bepalingenVanOverzicht`) voorgeselecteerd. Daarna staat de werkplek in dat werkgebied; wat niet
    kon worden opgenomen staat in een zichtbare melding onder de balk.
  - Browserregressie: `scripts/test-bronkandidaten.mjs`.
- **Deelvragen** (optioneel, open keuze 4; api §*Deelvragen*, graph-qa §*Lex stelt deelvragen voor*):
  `Deelvragen` bovenaan de tab Bronnen. Zonder deelvragen verandert er niets.
  - Een deelvraag hoort bij de scope: toevoegen, bewerken, verwijderen en *Bronnen koppelen* (vinkjes, één keer
    opslaan, de hele set) lopen via `muteer` met de revisie in beeld.
  - **Eén *Bewerken* voor het hele blok** (besluit gebruiker 5 nov 2026), net als de analyseopdracht erboven:
    - in rust staan de deelvragen met hun stand, zonder invoerveld;
    - in de bewerkstand is elke deelvraag een veld, met een prullenbak per regel en *+ Nog een deelvraag*. Enter in een
      gevulde regel opent een nieuwe, Ctrl/⌘+Enter slaat op, Escape annuleert;
    - verwijderen gaat met de prullenbak: de deelvraag staat dan doorgestreept met *Terugzetten*, en gaat pas bij
      *Opslaan* echt weg. Een leeggemaakte deelvraag blokkeert *Opslaan*, zodat een leeg veld nooit stil een
      bronselectie weghaalt;
    - *Opslaan* is één `muteer`: eerst verwijderen, dan wijzigen, dan toevoegen (`deelvraagStappen` in
      `lib/deelvragen.ts`). Elke stap krijgt de revisie van de vorige. Gaat een stap mis, dan laadt het werkgebied
      opnieuw;
    - de voorstellen van Lex staan erboven en blijven los beslisbaar.
  - Voorstellen en verbeteren doet de deelvragen-agent in het gesprek (*Stel deelvragen voor*, of
    *Formuleer scherper* / *Splits* via *Bespreek met Lex* op de deelvraagpagina). Een voorstel staat hier geel met
    *Overnemen* of *Afwijzen…* (reden optioneel; Lex stelt het niet opnieuw voor).
  - De stand per deelvraag is de voortgang van haar bronselectie (spoor K; `GET …/bronselectie` per revisie,
    faalt stil, via `useBronselectieStand`), als één status van de api (`weergavestatus.van_bronselectie`, 16 dec 2026):
    *Geaccordeerd* zodra ze beoordeeld is, anders *Te doen* met de reden in de tooltip (bronnen selecteren, afmaken,
    beoordelen, opnieuw bekijken) – `deelvraagStand` in `lib/bronselectie.ts`, met het
    aantal bronnen (`bronnenZin`). Geen begrip: begrippen horen bij het werkgebied, niet bij een deelvraag, en
    het koppelvenster koppelt alleen bronnen (bestaande begripskoppelingen blijven staan).
  - Een kandidaat die Lex bij een deelvraag vond, zegt dat (`bewijsZin`: "gevonden bij de deelvraag …");
    opnemen koppelt hem aan die deelvraag (api).
  - De allowlist laat `deelvragen/{id}`, `deelvragen/samen` en `deelvragen/dekking` door, nooit
    `deelvragen/voorstellen` (van graph-qa).
  - Browserregressie: `scripts/test-deelvragen.mjs`.
- **Deelvragen met structuur** (spoor H3): in het dossier is een deelvraag een rij – de vraag als link naar
  haar pagina, herkomst en omvang ("7 bronnen in 3 regelingen"), de voortgang van haar bronselectie; bewerken en
  verwijderen gaan via *Bewerken* van het blok. Bronnen komen bij een deelvraag via de bronselectie, niet via een
  koppelvenster; begrippen koppel je niet aan een deelvraag (spoor K). Op de deelvraagpagina staan haar bronnen als
  rijen (`Groep`/`GroepRij`). Een bronselectie
  heet *Verwijderen uit werkgebied*. Ruwe IRI's in oudere dossiertekst toont de werkplek als hun plek
  (`metLeesbareBronnen`).
- **Opnemen vanuit een annotatie**: *Opnemen in werkgebied…* in het menu ⋯ van de kop van `/annotaties/node`
  (`MenuOpnemen` opent `OpnemenVenster`, ook zolang de annotatie laadt; besluit gebruiker 9 dec 2026: geen losse knop). Daar is geen revisie in beeld; `neemOpInWerkgebied` haalt hem op en
  probeert bij een 412 één keer opnieuw – de bedoeling hangt niet af van de rest van het werkgebied,
  en opnemen is idempotent.
- **Begrippen** (levering 2; api in `../api/CLAUDE.md` §*Begrippen*). `BegrippenKader` is de pagina van het kader, met drie
  tabs (16 dec 2026, vraag gebruiker: "identiek aan het begrippenoverzicht"):
  - **Begrippen**: de kaartjes van het begrippenoverzicht (`BegripOverzichtKaart` in `OverzichtRaster`, met `inKader`: de
    regel onder de naam noemt de passages in plaats van het werkgebied) onder dezelfde balk (`OverzichtBalk`). *Te doen* is
    een status en geen blok (zie *Te doen is één status*): een term met open voorstellen van Lex is een kaartje
    (`VoorstelKaart`, *Voorstel van Lex*, naar de termpagina) en een begrip om te herbeoordelen draagt *Herbeoordelen: …*;
    die staan vooraan (`teDoenVooraan`) en de chip *Te doen* toont alleen die. Een aandachtspunt zonder iets te doen blijft
    een gele regel zonder label. De rekenkern is `lib/begripKader.ts` (rijen, filter, tellers). Een generiek begrip
    verwijder je niet in het kader. Verwijderen haalt het kaartje meteen weg; mislukt het, dan komt alleen dát kaartje
    terug, en na een 412 laadt de lijst opnieuw met een melding. Laadt de lijst niet, dan staat er een `LaadStand`; de
    tellers op de chips staan er pas als de lijst er is. De kop van het werkgebied telt geaccordeerd volgens de `stand`
    (`begripAf` in `lib/werkgebiedPaden.ts`), dus een begrip om te herbeoordelen telt daar niet mee, net als op de chips
    (review 17 dec 2026). De regelbegrippen staan ingeklapt eronder. Een losse twijfelvraag van Lex
    (`losseVragen`) is ook een kaartje met *Te doen* (`TwijfelKaart`, een `OverzichtKaart` zonder `href`): je beantwoordt
    haar op het kaartje met *Samen* of *Apart*. Over de ronde van Lex zegt het kader alleen iets als ze de voorstellen
    onvolledig maakt: een melding boven het raster als ze verouderd of mislukt is (`rondeMelding`). Het verslag van de
    ronde (aantallen, *Lex dacht mee*, de relaties, wat niet meeging) staat er niet (16 dec 2026, besluit gebruiker), alleen
    naast het gesprek (`BegripVoorstellen`). Een lijst *Beoordeelde termen* staat er niet (16 dec 2026, besluit gebruiker): wat je overnam of koppelde,
    is zelf een kaartje, en het besluit per term staat op de termpagina.
  - **Markeringen**: *Nog zonder begrip*, per soort (zie hieronder). Een markering zonder begrip linkt hierheen
    (`begripRegel`); een markering in een voorstel naar de tab Begrippen.
  - **Samenhang**: de graaf met de begrippen.

  `app/knoppen.test.ts` eist het kaartje in het kader. Zolang er termen te doen zijn, is het kader niet af: de teller op het
  overzicht en de artefactkaart noemen "n termen te doen" (`useWerkgebiedStand.teDoen`, `GET …/groepen/telling`), ook als
  elk begrip geaccordeerd is. Wat de gebruiker leest, draagt geen codes van de keten: de uitleg van een voorstel gaat door
  `leesbareUitleg` (geen signaalcode, het besluit als *Conclusie*), een citaat in een vraag door `kortCitaat`, een term
  met een twijfelachtige naam (`begrip.landing.naam`) staat in de lijst als citaat met *naam nog kiezen* en krijgt op de
  termpagina een leeg naamveld, en *Nog zonder begrip* toont de term zonder lidwoord (review Termijnen, 15 dec 2026). Een nieuw begrip ontstaat alleen uit markeringen, onder *Nog zonder begrip* (A4): een begrip zonder annotatie bestaat niet (19 nov 2026, de api weigert het met 422 `geen_passage`), dus het kader heeft geen *Nieuw begrip* met alleen een naam, maar een zin die naar *Nog zonder begrip* wijst. Een kaartje opent de pagina van het
  begrip. **Eén begrip is één inhoud** (spoor N, ADR-006): `useBegrip`
  (`lib/useBegrip.ts`) laadt het en draagt `muteer` – dezelfde vorm als bij het werkgebied: revisie in beeld, 412 laadt
  opnieuw en zegt het, een fout met een `melding` van de api (`al_primair`, `poort`, `element_buiten_werkgebied`)
  verschijnt zoals de api hem formuleert. `BegripInhoud` toont de blokken op elke plek via `SplitDetail` (links
  Betekenis, Voorbeelden en passages, rechts Beoordeling, Relaties en Historie): breed naast elkaar (de pagina, vergroot),
  smal onder elkaar, in die volgorde (23 nov 2026; daarvoor stond de beoordeling naast het gesprek vóór de passages).
  *Bewerken* staat per blok (`useBewerken`); elke bewaring is een revisie, de andere velden blijven staan, en een 412
  laat je tekst in het open blok staan. Verwijderen staat in het menu ⋯ (`BegripMenu`). De prop `context` staat er voor
  het generieke kader (ADR-006).
  - **Het begrip is het slanke begrip van NL-SBB** (spoor G5, ADR-003; slank sinds spoor I1): term (voorkeursterm,
    alternatieve termen), betekenis (definitie, uitleg in eenvoudige taal, *Toelichting* = het veld `context`,
    `skos:scopeNote`) en voorbeelden (tekst en oordeel). Er is **geen herkomstkeuze**: de api leidt de herkomst af. De
    NL-SBB-eigenschap waarop de export landt, staat alleen tijdens het bewerken klein bij de kop (`data-kaart-groep`). **Brondefinitie of
    analysebegrip** staat bij de definitie (`DefinitieAard`, `definitieAard` in `lib/begrippen.ts`): alleen
    een letterlijk overgenomen definitie is een brondefinitie; samengesteld of geformuleerd is "een
    analyse-uitkomst, geen wettelijke definitie". Het label volgt de tekst meteen, ook vóór het opslaan
    (`herkomstNaAanpassing`: een andere tekst is geformuleerd); de kop van de begripspagina en
    `BegripInhoud` tonen hetzelfde, met *Van Lex overgenomen* of *Door de analist* eronder.
    Rust de definitie op een voorstel of groep van Lex, dan staat eronder ingeklapt waarop
    (`DefinitieOnderbouwing`, uit `definitie_onderbouwing` van de api, spoor M): de fragmenten met hun
    vindplaats als link naar de bepaling, en de duiding. Op de kaart alleen zolang de tekst de bewaarde is.
  - **Kenmerken** (V2/V4 van het plan lessen Termijnen-bibliotheek, `BegripKenmerken.tsx`): een eigen blok onder
    Betekenis met de klasse (van de api, of gekozen met een reden), het waardebereik (`waardebereikZin`) en de eigenaar;
    bewerken per blok zoals de andere. De regel *Waarde* staat er alleen bij een variabele of parameter
    (`vraagtWaardebereik`, een kopie van `begrip_store.MET_WAARDEBEREIK`) of als er al een waardebereik is (vraag
    gebruiker 17 dec 2026). Het voorstel van Lex voor het waardebereik (`isWaardebereik`, veld `waardebereik`) staat
    onder de kenmerken (`vanLexWaarde`), met *Overnemen* en *Afwijzen* maar zonder *Aanpassen*: dat gaat daarna met
    *Bewerken*. De rekenkern staat in `lib/begrippen.ts` (`klasseZin`, `waardebereikUit`). In het
    kader staan begrippen die een regel benoemen (`regelbegrip`) ingeklapt onder *Regelbegrippen* (V11), en op de regelkaart
    staan de voorbeelden van een geval ook als tabel (`voorbeeldTabel` in `lib/regels.ts`, V3). Tests: `lib/kenmerken.test.ts`.
  - **Begripskenmerken G6** (fase 3a van de methode-gaten, `BegripKenmerken.tsx`): het waardebereik kent `percentage`;
    *Kenmerk van* is een veld van Kenmerken, en het voorstel uit een markeringrelatie *is kenmerk van*
    (`kenmerk_van_voorstellen`) staat als `Voorstel` met alleen *Overnemen* of *Afwijzen* (afwijzen zet
    `kenmerk_van_afgewezen`; niets wordt stil gevuld). Een eigen blok *Interpretatiebronnen* (soort, vindplaats, duiding;
    instantie en onherroepelijk alleen bij jurisprudentie). **Gevalideerd is een stempel, geen status** (K1): `ValiderenBlok`
    in de beoordeling van een geaccordeerd begrip, met de hand (K2): alleen een optionele toelichting, en "Je valideert als
    …" uit de sessie (de api zet `door`; geen keuze tussen naspeling en review meer, besluit gebruiker 17 dec 2026).
    Noemt `validatie_mogelijk` een naspeling, dan staat "Kan gevalideerd worden: nagespeeld in scenario S01 …" erboven;
    *Heropenen* blijft ook na het valideren;
    *Valideren* en *Heropenen* staan naast elkaar als twee gelijke helften (`KnopHelften` uit `components/ui/Pagina`, de rij
    van `KaartActies`; vraag gebruiker 17 dec 2026);
    `GevalideerdLabel` heeft de eigen toon `gevalideerd` van `StatusLabel`; het kader filtert op *Gevalideerd*
    (`isGevalideerd`). Een volgende revisie wist de stempel (api). Tests: `BegripKenmerken.dom.test.ts`,
    `lib/begrippen.test.ts` (ook de drift van de soorten met `begrip_contracts.py`) en het scenario *valideren na
    naspelen* in `scripts/test-kenmerken.mjs` (axe).
  - **Voorbeelden in kleur, en alles zichtbaar** (spoor I3, `components/werkgebieden/Voorbeelden.tsx`): lezen
    gaat als rijen met een `OordeelLabel` (groen *valt eronder*, rood *valt er niet onder*, oker *twijfel*;
    `OORDEEL_TOON` in `lib/begrippen.ts` – kleur draagt het oordeel nooit alleen), in `BegripInhoud` en bij een
    voorbeeld van Lex in `KaartVoorstelKaart`. Bewerken kiest het oordeel met `OordeelKeuze`: drie pillen over
    echte keuzerondjes (`role="radiogroup"`), geen uitklaplijst. Tekstvakken op de kaart en in het paneel zijn
    `components/ui/AutoTextarea`: ze groeien mee met de inhoud, zonder uitrekgreep.
  - **Onbewaard werk meldt zich.** Elk open blok met een wijziging meldt zich via `onOnbewaard`; een wissel van begrip of
    tab vraagt dan eerst bevestiging (`OnbewaardMelding`), en herladen of sluiten vangt `beforeunload`. Een link elders
    (sidebar) en een knop die zelf navigeert vangt `useOnbewaardBewaker` (`lib/useOnbewaardBewaker.ts`: links in de
    capture-fase op `document`, knoppen via `bewaak`; `?instellingen=` opent over de pagina en telt niet).
    In de werkplek hoort de bewaker van het paneel naast het gesprek bij `WerkplekClient` (FB-05): elke wissel van dat
    paneel (een ander artefact, een annotatie of context ervoor in de plaats, opnieuw laden na een beurt) loopt door
    `wisselPaneel`; `bewaak` leest de stand van nu, dus ook een beurt die later klaar is vraagt eerst.
    `app/paneelWissel.test.ts` bewaakt dat de kale setter nergens anders staat.
  - **Het concept van de vraag** staat per gesprek in `sessionStorage` (UI-08, `lib/conceptVraag.ts`, in try/catch):
    een ander gesprek of herladen gooit een half getypte vraag niet weg; versturen wist hem.
  - **De poort rekent de server.** *Accorderen* staat uit zolang `accorderen.mag` onwaar is, met de
    redenen letterlijk eronder; met onbewaarde wijzigingen ook (de poort kijkt naar wat bewaard is).
  - **Elke knop per passage noemt zijn passage** (`aria-label`, "Akkoord met “…”"): dezelfde knoppen
    staan bij elke passage, en een schermlezer moet horen bij welke.
  - **`BegripPassages` toont elke passage apart**, met de bewaarde bewijstekst, vindplaats, rol,
    beoordeling en wat er nu mee is (`ACTUALITEIT_LABEL`, *annotatie nog niet door een jurist
    beoordeeld*). *Bekijk in de annotatie* gaat naar `/annotaties/node?bron_iri=…&element=<id>`; de
    pagina geeft `element` als `beginElement` aan `NodeAnnotatiePaneel`, dat die markering kiest.
  - **De reviewkaart noemt het begrip** (A5, `BegripRegel` met `useDekkingPerElement`, rekenkern `lib/begripRegel.ts`): in
    de context van een werkgebied (het gesprek, of `/annotaties/node?…&werkgebied=`) staat op de kaart *Begrip: …* met een
    link naar de begrippagina, of *Nog zonder begrip* met een link naar het kader; *Geen begrip* toont de reden, en bij de
    drager of in een voorstel van Lex zegt de regel dat. De stand komt uit de dekking (`GET …/dekking`), opnieuw bij elke
    revisie; zonder werkgebied of bij een fout staat er geen regel.
- **Voorstellen van Lex** (levering 3a; api §*Voorstellen van Lex*, graph-qa §*De begrippenrun*):
  `BegripVoorstellen` bovenaan het kader (en als artefact naast het gesprek), naast zelf
  een begrip maken. Voorstellen vraag je Lex in het gesprek (*Stel begrippen voor*, de begrippen-agent);
  het toont de laatste ronde (`begrippen-runs/laatste`): wanneer, hoeveel passages en groepen, wat
  niet meeging, of ze verouderd of mislukt is – en de reviewlijst. Geen knoppen die Lex starten.
  - **De allowlist** (`isWerkgebiedRoute`) laat `groepen/*`, `begrippen-runs/laatste|{run}` en
    `…/vragen/{kid}` door, maar nooit `…/uitkomst`, `…/loopt`, `…/mislukt` of een kale POST op
    `begrippen-runs`: een run maakt graph-qa.
  - **Per term** (spoor H4; api §*Voorstellen van Lex* – akkoord). De keten maakt één groep per term per
    bepaling, dus er staan geen groepen maar **termen** (`termenVan` in `lib/begripTermen.ts`: dezelfde
    normalisatie als de api, kleine letters zonder lidwoord): één `ObjectRij` per term met omvang, "lijkt op …"
    en *Keuze voor jou*, naar de **termpagina** `artefacten/begrippen/term/<term>` (`termPad`,
    `BegripTermPagina`). Beoordeelde termen staan niet als lijst (het besluit staat op de termpagina); een twijfelvraag die bij geen term meer hoort
    (`losseVragen`) staat in het kader als kaartje (`TwijfelKaart`), naast het gesprek onder *Losse twijfelvragen*, met
    *Samen*/*Apart*. Naast het gesprek
    dezelfde rijen; een rij opent de pagina.
    - **De termpagina**: de passages van alle open groepen van de term in een `BronBoom` (per passage een
      blad, `sleutel` = element-id). Standaard staan de passages van de grootste klasse aangevinkt, behalve wat voor
      later bewaard is (`standaardKeuze` op `perKlasse`; bij gelijke stand de eerste in JAS-volgorde). Een begrip hoort bij
      één klasse (M02; M01 h.6, een homoniem). Een brondefinitie is geen eigen klasse: ze hoort bij elke keuze en telt
      niet mee bij de bevestiging (`BRONDEFINITIE` in `lib/begripTermen.ts`). Hebben de passages meer klassen, dan staat boven de boom per klasse een
      `FilterChip` die precies die passages kiest. *Waarom stelt Lex dit voor?* is ingeklapt (termpagina "termijn", 15 dec
      2026: 22 passages uit drie klassen stonden allemaal aan). Daaronder **Het begrip**: naam, de definitie
      (bij meer dan één kies je uit welke groep, of geen; aanpassen telt als `aanpassing`, `herkomstNaAanpassing`
      zegt wat het wordt), de fragmenten en aandachtspunten van een kaart van Lex, en vooraf of het een concept
      blijft (`akkoordLabel`). Onderaan de vragen naar een andere term (*Samen* met een naam, *Apart*).
    - **De actiebalk** (sticky): komen de gekozen passages uit meer klassen (`gekozenKlassen`), dan toont *Eén begrip
      maken* eerst een waarschuwing met de klassen en *Toch één begrip maken*. De jurist beslist; een andere keuze vraagt
      de bevestiging opnieuw. *Eén begrip maken (n)* → `groepen/akkoord` met de groepen van de gekozen
      passages, `element_ids` bij een deel, en `kandidaat_ids`: de twijfelvragen met beide kanten gekozen
      (`termAkkoord`); daarna naar de begripspagina, waar een concept verder wordt afgemaakt. *Koppelen aan …*
      (per `lijkt_op`), *Later* en *Heropenen*. Heeft de term `hergebruik` (bundel 2: een bestaand begrip met dezelfde
      naam, `hergebruikVan`), dan is *Koppelen aan …* de hoofdknop en *Eén begrip maken* de tweede keuze, met een melding
      erboven (geel met de reden als het niet zeker is). De waarden die meegaan staan als *Landt als waarde*; een
      operatorvoorstel zegt dat je het na het akkoord generiek maakt op de pagina van het begrip, en *Geen begrip…* met een optionele reden (afwijzen, per hele
      groep). Een 409 `al_besloten` noemt het bestaande begrip.
    - **Geen sneltoetsen**: de oude toetsenbord-review (`BegripReview`, `j`/`k`/`a`/…) is weg.
  - Browserregressie: `scripts/test-begripvoorstellen.mjs` (het kader per term en de termpagina) en de
    termrijen in het paneel in `test-artefacten.mjs`.
- **Lex annoteert het werkgebied** (fase B; api §*Werkgebieden* – de annotatie-werkvoorraad, graph-qa
  §*Lex annoteert het werkgebied*). Lex begint nooit zonder akkoord.
  - **In de werkplek** (F3d): de suggestie *Annoteer wat nog niet geannoteerd is* vraagt Lex om het voorstel
    (aantal, schatting, budget, wat niet meegaat – graph-qa leest de werkvoorraad zelf); de bevestiging komt
    als bericht in het gesprek. Op het artefact JAS-annotaties staat geen knop.
  - **Alleen de deelvragen**: *Annoteer de bepalingen van de deelvragen* (werkgebied) en *Annoteer de
    bepalingen hierbij* (deelvraag) sturen de actie `deelvragen_annoteren`; graph-qa annoteert dan alleen de
    bronnen onder de deelvragen, of onder die ene. De bevestiging draagt `bereik` en `deelvraag_id`.
  - **In het gesprek**: een antwoord met `bevestiging` (`parseBevestiging`; ook na herladen) krijgt de
    knop *Laat Lex annoteren*. Die gaat via `verstuur(…, annoteren)` →
    `startRun({modus: "werkgebied_annoteren", werkgebied_id, bevestigd, bereik?, deelvraag_id?})`.
  - **Annuleren** staat naast de knop (ook bij *Laat Lex meedenken*): geen beurt bij de agent, alleen een
    user-bericht "Annuleren" met `bevestiging_antwoord: {keuze: "geannuleerd"}`. De knop zelf zet
    `keuze: "gestart"` op zijn bericht. Een beantwoord voorstel toont geen knoppen meer maar een regel
    (`data-bevestiging-keuze`); welk voorstel een antwoord beantwoordt, rekent `afgehandeld`
    (`lib/werkgebiedAnnoteren.ts`): het laatste voorstel ervóór. Is de werkvoorraad intussen
    veranderd, dan begint graph-qa niet en komt er een nieuwe bevestiging.
  - De voortgang is het gewone `ReeksBlok` (labels met de regeling erbij); de samenvatting van de run
    staat eronder (`item.tekst` van het reeksitem).
  - Browserregressie: `scripts/test-werkgebied-annoteren.mjs`.
- **Lex denkt mee** (fase C; api §*Voorstellen van Lex* – de verdieping, graph-qa §*Lex denkt mee*).
  Lex begint nooit zonder akkoord; het model geeft advies en kaarten, de jurist beslist.
  - **Het aanbod staat in het gesprek** (F3e): de suggestie *Denk mee over de begrippen*, of Lex biedt het
    zelf aan na het voorstellen; graph-qa leest de werkvoorraad (`…/verdieping`) en antwoordt met een
    `bevestiging` (`soort: "begrippen_verdiepen"`) die *Laat Lex meedenken (n)* geeft. Die knop gaat via
    `verstuur(MEEDENK_PROMPT, …, {werkgebiedId, bevestigd, modus: "begrippen_verdiepen"})`.
    `parseBevestiging` kent beide soorten; een onbekende soort krijgt geen knop.
  - **Na het meedenken**: twijfelvragen tonen alleen wat open bleef (`openVragen`), met *Advies van Lex*
    (op de termpagina, of los in het kader);
    een groep `door: "model"` zegt "samengevoegd op advies van Lex"; de definitie komt uit de kaart
    (`groepDefinitie`: letterlijk heet "Brondefinitie", anders "Definitie, samengesteld uit de bron /
    geformuleerd door Lex", met de fragmenten en de toelichting ingeklapt); de aandachtspunten in tekst
    (`AANDACHTSPUNT`, gelijk aan graph-qa `toetsen.TEKST` – `begripVoorstellen.test.ts` leest die bron).
    Bij akkoord vult de api het begrip uit de kaart.
  - De allowlist laat `verdieping` niet door, en ook `…/batches/*` of `…/verdieping` op een run niet: dat is graph-qa.
  - Browserregressie: `scripts/test-begrippen-verdieping.mjs`.
- **Lex naast de kaart** (fase E; api §*Lex naast de kaart*, graph-qa §*Lex naast de kaart*). De vier
  acties – de brondefinitie zoeken (zonder model), een scherpere definitie, het betekenisverschil, voorbeelden
  – zijn sinds F3c/F3e taken van de begrippen-agent: *Bespreek met Lex* op de begripspagina en een suggestie (*Zoek de
  brondefinitie*, *Geef voorbeelden*, *Wat is het betekenisverschil met …*, *Werk het begrip volledig
  uit*). Er staan geen Lex-knoppen boven de kaart. De rekenkern van een voorstel staat in
  `lib/kaartVoorstel.ts`.
  - **Een voorstel staat onder zijn veld** (`VanLex` en `KaartVoorstelKaart`, generiek voor begrip en regel, met het beeld
    uit `begripBeeld`): de tekst, de herkomst (`herkomstLabel`), de fragmenten, de aandachtspunten
    (`AANDACHTSPUNT_LEX`, gelijk aan graph-qa `kaartacties.TEKST` – de test leest die bron), en
    *Overnemen · Aanpassen · Afwijzen*. Alle knoppen zijn `type="button"` en Enter in het redenveld doet
    `preventDefault`: de kaart staat ín het formulier van het begrip.
  - **Niets stil overschreven.** Overnemen staat uit zolang de kaart onbewaarde wijzigingen heeft.
    `useBegrip` laadt de voorstellen opnieuw bij elke revisie, zodat een eigen wijziging een open
    definitievoorstel meteen `verouderd` maakt: dan staan toen, nu en voorstel naast elkaar, en *Toch
    overnemen* stuurt `nu_gezien` mee (de api weigert anders met 409 `voorstel_verouderd`; `verouderdUit`
    leest die). Overnemen loopt via `muteer`, dus een 412 laadt opnieuw zoals elke mutatie.
  - **Herkomst**: bij het veld Definitie staat *Van Lex overgenomen* of *Door de analist*
    (`definitieDoor`, uit `definitie_door` dat de api zet); de historie noemt "Overgenomen van Lex: …"
    (`revisieZin`); besloten voorstellen staan ingeklapt onder *Eerdere voorstellen van Lex*.
  - De allowlist laat `…/voorstellen` (lezen) en `…/voorstellen/{id}/overnemen|afwijzen` door, nooit
    `…/kaart-runs/*`.
  - Browserregressie: het overnemen in het paneel in `scripts/test-artefacten.mjs`.
- **Herbeoordelen en dekking** (fase F1; api §*Onderhoud van begrippen*). Acceptatie: een gewijzigde
  dragende passage verschijnt bij de geraakte begrippen; de oude bewijsstand blijft.
  - **Het kader**: een begrip met een geraakte passage is *Te doen*: het kaartje zegt *Herbeoordelen: …*
    (`herbeoordelingZin`), de chip telt het; een klik opent de pagina van het begrip. Het antwoord komt van `GET …/herbeoordelingen` en vraagt de bronboom; het faalt stil
    (`isHerbeoordelingen`; zonder antwoord staan de begrippen er gewoon).
  - **Het kader verschijnt in één keer** (`BegrippenKader`): wat te doen is staat vooraan in het raster, dus kaartjes die
    later binnenkomen duwen de rest weg. Tot begrippen, groepen (`onGeladen`) en herbeoordelingen er zijn of faalden staat er
    één skelet (`OverzichtSkelet`),
    hoogstens `GEDULD_MS` (2,5 s): een haperende bron mag de lijst niet verbergen. `BegripVoorstellen` wacht niet op
    `begrippen-runs/laatste` (die rekent `verouderd` en duurt seconden); `groepen` draagt de run ook, en `verouderd` komt als
    zin in de regel *Laatste voorstel*, zodat hij geen eigen regel laat verschijnen.
  - **Bij de passage** (`Herbeoordeling` in `BegripPassages`, uit `useBegrip` dat per revisie
    `?begrip_id=` opnieuw vraagt): de redenen van de api, *toen* (het bewijs) naast *nu*, de wettekst van
    nu met het fragment aangewezen (`markeer`) of de zin dat het er niet meer staat, de opvolgers met hun
    signalen (teken + `sr-only`-richting, nooit een score). *Herkoppelen* en *Begrip klopt nog*
    (bevestigen) lopen via `muteer`, met een optionele toelichting; zonder opvolger en met een
    veranderde tekst op de plek een link om de bepaling opnieuw te annoteren. Een herkoppelde passage
    toont *Vervangt een eerdere passage* met het oude bewijs; een bevestigde zegt door wie.
  - **Buiten behandeling** staat onder *Nog zonder begrip* in het kader: *Geen begrip* met een optionele reden per term,
    en *Geen begrip (n)* met de reden en *Terughalen*. Een fout bij terughalen is een eigen melding in dat blok.
  - De allowlist laat `herbeoordelingen`, `dekking`, `dekking/buiten-behandeling[/{element}]` en
    `…/koppelingen/{k}/herkoppelen|bevestigen` door; herbeoordelingen en dekking krijgen 90 s.
  - Browserregressie: `scripts/test-herbeoordeling.mjs`.
- **Relaties en opvolging** (fase F2; api §*Begripsrelaties en opvolging*). `BegripRelaties` is een blok in de zijkolom;
  *Nieuwe betekenis* en *Combineren* staan in het menu ⋯ (`BegripOpvolging`, een venster met een optionele reden).
  - **Een relatie is een zin met richting** (`relatieZin` in `lib/begripRelaties.ts`): "belastingaanslag
    omvat ook navorderingsaanslag", nooit alleen een lijn of "verwant". Bij `hierarchie` wijst de keten van
    de bredere term naar de soort, dus draait de zin om ("Y is een soort X"); ook de relaties "ter
    informatie" in *Voorstellen van Lex* gebruiken die zin (`hypotheseZin`).
  - **Voorstellen van Lex** staan geel met de passages waarop ze rusten: *Akkoord* (`legRelatieVast` met
    `voorstel_id`) of *Afwijzen* met reden. **Zelf toevoegen** vanuit dit begrip (`KEUZES`: geldt als, omvat
    ook, omvat niet, is een soort, heeft als soort, is verwant aan); `relatieInvoer` zet de richting,
    `magVastleggen` eist een toelichting bij verwant. Een relatie waarvan een kant veranderde staat geel met
    *Klopt nog*; *Verwijderen* is een `BevestigKnop`.
  - **Nieuwe betekenis** (reden optioneel) en **Combineren met…** (vergelijking van de definities vooraf,
    een keuzerondje welk begrip blijft) leveren een ander begrip op; `onNaarBegrip` opent dat. Een vervangen
    begrip toont *Vervangen door …*, heeft geen *Lex naast de kaart* en geen opvolgknoppen; in de lijst staat
    het ingeklapt onder *Vervangen (n)*.
  - Herbeoordelen telt de relaties mee (`herbeoordelingZin(passages, relaties)`).
  - De allowlist laat `relaties`, `relaties/{id}`, `relaties/{id}/bevestigen`,
    `relaties/voorstellen/{id}/afwijzen` en `begrippen/{id}/nieuwe-betekenis|combineren` door.
  - Browserregressie: `scripts/test-begriprelaties.mjs`.
- **Begrippen in de graaf en NL-SBB** (fase F3; api §*Begrippen naar de kennisgraaf*).
  - **Tab Samenhang**: `SamenhangTab` haalt `GET …/begrippen/samenhang` op (faalt stil) en geeft
    `begripBron` (`lib/begripGraaf.ts`) als **toevoeging** aan `useGraafStand` – het zesde argument, apart
    van de stabiele `opties`. Een begrip is een knoop `begrip:<id>` (soort `begrip`, kleur per status in
    `BEGRIPKLEUR`), met `duidt` naar zijn markeringen (`element:<id>`) en per relatie een lijn met de zin
    als ankertekst (`relatieZin`): `begripsrelatie` (vastgelegd) of `begripsvoorstel` (geel, "voorstel van
    Lex: …"). Een afgewezen koppeling gaat niet mee; een lijn naar een niet-geladen markering valt in
    `bouwModel` weg.
  - **Geen wettekst**: `isBron` sluit begrippen uit, dus de layout van de bron verandert niet en er wordt
    niets gerekend; `plaatsAnnotaties` zet een begrip bij het zwaartepunt van zijn markeringen (zonder
    passage op een binnenring), op een plek uit zijn eigen id. Laag **Begrippen** (`Lagen.begrippen`) staat
    alleen in het lagenpaneel als er begrippen op de kaart zijn (`GraafLagen begrippen`).
  - **Inspector**: status en definitie ("een analyse-uitkomst … geen wettelijke definitie"), de groepen
    *Dragende passages*, *Relaties met begrippen* en *Voorgestelde relaties*; geen *Vraag Lex*, geen
    hoofdactie. `bijKnoop` geeft *Open het begrip*.
  - **Kaart**: `NlSbbStand` in het blok Accorderen/Status (`GET …/begrippen/conformiteit`, opnieuw per
    revisie, faalt stil): "NL-SBB-conform (profiel 1.0.0)" of "Niet NL-SBB-conform: definitie ontbreekt …"
    (`conformZin`), met de meldingen uitklapbaar. Diagnostisch: accorderen volgt alleen de poort.
  - **Export**: de werkplek biedt de begrippenexport (CSV, JSON, Turtle) niet meer aan (9 dec 2026, §*Het werkgebied
    exporteren*); de api-routes blijven. De allowlist laat
    `begrippen/samenhang` en `begrippen/conformiteit` al door (pad van lengte 3).
  - Browserregressie: `scripts/test-begrippengraaf.mjs`.
- **Generieke begrippen** (ADR-006; api §*Generieke begrippen*). Een begrip kan boven de werkgebieden staan (`kader:
  "generiek"`). `useBegrip` kent twee contexten: in een werkgebied of generiek; de handelingen staan in `stand.api`, zodat
  `BegripInhoud` niet hoeft te weten welke route het is.
  - **In een werkgebied** lees je het begrip en beheer je je eigen passages; *Bewerk generiek begrip* gaat naar zijn pagina.
    `GeneriekVeranderdBlok` zet toen naast nu, met *Klopt nog voor dit werkgebied* of *Opvolger overnemen*. Voorstellen van
    Lex per veld staan er niet: die beslis je op de eigen pagina (`haalKaartVoorstellen` met een lege `id`, api
    `/v1/begrippen/{id}/voorstellen`).
  - **De eigen pagina** `/begrippen/[id]` (`BegripGeneriekPagina`, `generiekPad`): bewerken en accorderen, passages per
    werkgebied, *Gebruikt in*, relaties. Het segment heet `[wg]` omdat `app/begrippen/[wg]/[id]` (de doorverwijzing) er nog staat.
  - **Het kader**: *Generiek* op het kaartje, een wijziging als *Te doen* (*Herbeoordelen: …*), *Generiek begrip gebruiken* (`GeneriekGebruiken`), alleen als er een geaccordeerd generiek begrip is dat het werkgebied nog niet gebruikt (`generiek_te_gebruiken` in de lijst; vraag gebruiker 17 dec 2026).
  - **Het menu ⋯**: *Generiek maken*, *Combineren met generiek begrip…* (`BegripOpvolging`), *Niet meer gebruiken*.
  - **Het overzicht**: de keuze Kader (`generiek` in `OverzichtFilters`, `kader=generiek` in de URL).
  - De BFF `app/api/begrippen/[...pad]` laat alleen `isGeneriekRoute` door, nooit `verifieer`.
  - Browserregressie: `scripts/test-generieke-begrippen.mjs`.
- **Begrippen over werkgebieden heen** (fase F4; api §*Begrippen lezen*): het sidebar-item *Begrippen*
  opent `/begrippen` (`BegrippenOverzichtClient` in `WerkgebiedSchil`, binnen een `Suspense` omdat de
  filters via `useSearchParams` in de URL staan). Een leesingang in de vorm van de andere overzichten
  (`OverzichtBalk`): de chips *Alle · Te doen · <statussen>* met tellers (`per_stand` van de api), *Door mij bewerkt* (`mijn=1`
  in de URL, `mijn=true` naar de api), een compacte werkgebiedkeuze en zoeken (na 300 ms), en kaarten
  (`BegripOverzichtKaart`); `filtersUitParams`/`paramsVan` in `lib/begrippenOverzicht.ts` (de pagina heet
  het `werkgebied`, de api `werkgebied_id`; een oude URL met meer statussen leest als de eerste). Een rij noemt naam, status, werkgebied, alternatieve termen,
  definitie, *vervangen door* en – bij een geaccordeerd begrip met een veranderde dragende passage – geel
  *Herbeoordelen* (`herbeoordelen` van de api); een klik gaat naar de kaart (`kaartUrl`). BFF: de statische
  `app/api/begrippen/route.ts` geeft de query ongewijzigd door; `zoekBegrippen` toetst de vorm. Werk aan
  een begrip gebeurt op de kaart, niet hier. Browserregressie: `scripts/test-begrippenoverzicht.mjs`.
- **Tabs scrollen, alleen horizontaal.** Tabs passen niet altijd naast elkaar op een telefoon; `TabLinks` en `Tabs`
  scrollen (`TABRIJ` in `components/ui/Pagina`, tabs `whitespace-nowrap`). Een afgekapte tab is onbereikbaar, en een
  toets op horizontale scroll van de pagina ziet dat niet. `overflow-x: auto` maakt ook `overflow-y` auto: met een
  tab die met `-mb-px` over de rand stak, schoof de rij op een telefoon op en neer. Daarom `overflow-y-hidden`, de
  lijn als inset-schaduw en geen negatieve marge; `test-werkgebieden.mjs` toetst het op 390 px.
- Browserregressie: `scripts/test-werkgebieden.mjs` en `scripts/test-begrippen.mjs` (mocks die revisies,
  de poort en de primaire duiding bijhouden zoals de api; de tweede loopt de acceptatie van levering 2).

## Afleidingsregels (ADR-018, ADR-021)

De regel als object staat in de api (`../api/CLAUDE.md` §*Afleidingsregels*); hier de regelpagina en de keten. Sinds
ADR-021 is de regelpagina de begrippagina: dezelfde blokken, dezelfde knoppen, en de jurist bewerkt een regel ter plekke.
Lex stelt regels voor als kaartje (de regels-agent, ADR-021 §7: *Stel regels voor*, actie `regels_voorstellen`); de
jurist maakt, wijzigt en accordeert.

- **De voorstellen van Lex** (ADR-021 §7; `components/regels/RegelVoorstellen.tsx`, rekenkern `lib/regelVoorstellen.ts`)
  staan op de tab Regels vóór de regels in hetzelfde raster, als `VoorstelKaart` (`components/ui/VoorstelKaart.tsx`): het
  ene kaartje voor elk voorstel van Lex in een overzicht, ook voor de termen op Begrippen (`TermVoorstelKaart`). Status
  *Te doen*, de actierij (`OverzichtKaart acties`) is *Regel maken* · *Niet nu*. Het kaartje volgt de begripskaart
  (18 dec 2026): titel "bepalen <uitvoer>" of, zolang Lex een naam voor het uitvoerbegrip voorstelt (`uitvoer_vraag`),
  "Wat bepaalt deze bepaling?"; één subregel soort · bepaling (`bron.label`); als inhoud één regel platte tekst
  (`kaartRegel`: de hoofdzin van de regel als de api `regeltekst` levert, anders de `grondslag`; geen lijst); de gele
  regel noemt het begrip dat eerst moet ("maak eerst het begrip “…”") of wat nog ontbreekt. De rest staat in de uitklap,
  op rijen met het label links: *Bepaling* (het letterlijke citaat, na drie regels ingeklapt), *Grondslag* (als die niet al
  op het kaartje staat), *Bepaalt* (de naam van Lex
  in een invulveld met *Begrip maken*, `POST …/regels/voorstellen/{v}/uitvoerbegrip`), *Regel* (de eerste regelzin met
  `RegelZin`, alleen als de api `regeltekst` in delen levert), *Invoer* (`BegripVerwijzing`) en *Nog nodig*. Een ouder
  voorstel zonder die velden krijgt nooit de wetszin als titel (`isKorteNaam`: dan het label of "Voorstel bij een
  bepaling"), en *Nog nodig* toont elk begrip één keer en geen zinnen (`nogNodig`). De interne `waarom` staat niet op
  het kaartje. *Regel maken* (`POST …/regels/voorstellen/{v}/overnemen`) maakt
  de regel met het concept van Lex als inhoud en opent hem; lukt het concept niet, dan is de regel er leeg en staat de
  melding boven het raster. *Niet nu* legt het kaartje weg tot Lex iets anders voorstelt. Een voorstel telt in *Alle* en
  *Te doen*.

- **De rekenkern** is `lib/regels.ts`: de vorm van contract v2 (ADR-021 bijlage A: `Term`, `Voorwaarde`, `Groep`,
  `Geval`, `RegelInhoud`, `RegelPassage`, `RegelRelaties`), de namen (`REGEL_SOORT_LABEL`, `VERBAND_LABEL`,
  `REGEL_WOORDEN`, …, met een drifttest op `RegelSoort` in `regel_contracts.py`), `regelsBijBegrip`, `inKetenVolgorde`,
  `buren`, de keuzes van de terminvoer (`termKeuzes`; een term in woorden is `termTekst` uit `lib/termen.ts`) en het bewerken van een geval in twee lagen als pure
  functies (`voegVoorwaardeToe`, `voegGroepToe`, `zetVerband`, `zetTermen`, `wisselNiet`, `verwijderPlek`,
  `gevalOmTeBewaren`). De namen van begrippen komen uit `relaties` (`begripNaam`, `uitvoerNaam`). **De regeltekst typt de
  frontend nooit na**: die komt van de api, ook tijdens het bewerken.
- **De aanklikbare regelzin** (18 dec 2026, vraag jurist: "de regeltekst is gewoon een soort tekst"): de api levert per
  geval naast `tekst` ook `regeltekst.gevallen[].zinnen` (`{niveau: 0|1|2, delen}`; een deel is tekst, een begrip met
  zijn rol, een woord of een waarde; `lib/regelZin.ts`) en verrijkt `Regel.begrippen` met `afgeleid_door`. `RegelZin`
  (`components/werkgebieden/RegelZin.tsx`) tekent dat: een begrip als `BegripVerwijzing`, een woord vet, een waarde in
  monospace, de voorwaarden (niveau 1 en 2) als geneste lijst (`zinBoom`), en bij meer gevallen het label als kop
  (`gevalKop`). Zonder `zinnen` (een oudere api, oude data) valt hij terug op `regeltekst.markdown`. Hij staat in het
  blok Regel en op het kaartje van een voorstel voor de gevallen.
- **Een begrip in een werkgebied is `BegripVerwijzing`** (`components/werkgebieden/BegripVerwijzing.tsx`;
  `app/begripVerwijzing.test.ts`): de naam in lintblauw en onderstreept, naar `begripPad`, of naast het gesprek een knop
  (`onKies`, het begrip opent in hetzelfde paneel). Een begrip dat nog niet vaststaat (`begripStaatVast` in
  `lib/begripVerwijzing.ts`: alles behalve geaccordeerd of gevalideerd) heeft een stippellijn en zegt "concept" tegen
  een schermlezer. De tooltip (`title`, `begripTooltip`) noemt de definitie, het waardebereik, "nog niet geaccordeerd"
  en "afgeleid door ‹regel›" (zonder de regel zelf); met `afleiding` (de invoer in de regelzin) staat erachter een klein
  pijltje naar de regel die het begrip afleidt. Dezelfde verwijzing staat in de gevallen om te lezen (`TermenLezen` met
  `begrip`), de kenmerken, de relaties (bij *volgt op* ook het begrip waardoor de regels samenhangen, `begrippenVia`),
  de rijkoppen van de voorbeeldtabel, de basisgegevens van de keten, de relaties en de opvolging van een begrip, de
  scenario's en de grondslag van een open punt. Geen eigen `Link` naar `begripPad` met de naam van een begrip; een
  navigatie (`router.push`) en een handelingslink zonder naam (*Open het begrip*) vallen erbuiten. Kopiëren blijft
  `tekst` of `markdown`, zonder links.
- **`useRegel`** (`lib/useRegel.ts`) laadt één regel en draagt `muteer` en `wijzig(inhoud, naam?)` (een PATCH met alleen
  de gewijzigde delen), in de vorm van `useBegrip`: de revisie in beeld, een 412 laadt opnieuw en zegt het. Daarnaast de
  begrippen van het werkgebied (de keuzes van de terminvoer) en de keten (de opvolger). `useRegelKeten` laadt de lijst en
  `regels/hierarchie`.
- **De regelpagina** (`components/werkgebieden/RegelInhoud.tsx`) heeft de indeling van `BegripInhoud`, in `SplitDetail`
  op de pagina (`RegelPagina`, `/werkgebieden/[id]/regels/[regel]`) en naast het gesprek (`RegelPaneel`). Hoofd: **Regel**
  (naam, de regeltekst van de api, per geval uitkomst en voorwaarden, uitleg, toelichting; om te lezen elk veld als rij
  met het label links in `Regels`, zoals Definitie, Uitleg en Toelichting bij een begrip, met de regeltekst als eerste rij
  en het voorstel van Lex in de rij van zijn veld), **Kenmerken** (soort, uitvoer,
  onderwerp, tijd, lidwoord, eigenaar, geldigheid), **Interpretatiebronnen**, **Voorbeelden** en **Passages**; zij:
  **Beoordeling** (de smalle poort letterlijk, de signalen, accorderen en afwijzen met een optionele reden en een
  opvolger, heropenen), **Relaties** (afgeleid uit de inhoud: leidt af, over, in de tijd, gebruikt, parameters, volgt op,
  leidt tot, met het waardebereik bij elk begrip), **Open punten** en **Historie**. Het menu ⋯ (`useRegelMenu`, in de
  kop van de pagina en van het paneel) heeft *Nieuwe versie* (`…/nieuwe-versie`: de api maakt in één transactie een
  opvolger met dezelfde inhoud en passages en vervangt deze; de opvolger opent) en *Verwijderen*. De
  bewaker kent per blok wat onbewaard openstaat (`useOnbewaardPerBlok`, `melder("regel")`), ook de voorbeeldtabel
  (`melder("voorbeelden")`, review F5).
  `regelIsBegrip.dom.test.ts` bewaakt dat regel en begrip dezelfde blokvolgorde en knoppen houden.
- **De gemeenschappelijke blokken** staan in `ObjectBlok.tsx` (een `Kaart` op de pagina, een `Sectie` in het paneel) en
  `ObjectKenmerken.tsx`: de geldigheid en eigenaar (`GeldigheidVelden`, `GeldigheidLezen`), `InterpretatieBlok` en
  `ObjectHistorie`. Begrip en regel gebruiken ze allebei; geen tweede variant ernaast.
- **Ter plekke bewerken** (`BewerkKnop`/`BewerkVoet`/`useBewerken`, geen venster): het blok Regel bewerkt de naam, de
  gevallen (`RegelGevallen.tsx`: een geval toevoegen of weghalen, per geval een label, de uitkomst en de voorwaarden;
  een voorwaarde of een groep toevoegen, het verband *alle* of *één van* op beide lagen, *niet* per voorwaarde), de uitleg
  en de toelichting; lege voorwaarden en lege groepen vallen weg bij opslaan. Elke termenreeks is een lijst begrippen,
  woorden (`REGEL_WOORDEN`) en waarden; de invoer is de generieke `TermInvoer` (`components/ui`), met `keuzesNa` voor de keuzes per plek.
  Een voorbeeld noemt zijn geval bij het label: hernoem je een label, dan stuurt het blok de voorbeelden mee met het
  nieuwe label, en valt een label weg, dan wordt hun geval leeg (`voorbeeldenNaGevallen`; anders weigert de api de hele
  wijziging met een 422, review F1).
- **Nooit stil overschrijven** (review F4, generiek in `useBewerken`): elk blok onthoudt de stand waarop het openging.
  Verandert die terwijl het openstaat (een herlaadbeurt, of een 412 die de nieuwste stand laadt), dan toont `BewerkVoet`
  beide standen per veld (`standVerschil`) met *Hun stand overnemen* · *Mijn stand houden*; tot de jurist kiest, staat
  *Opslaan* uit. Zo zijn regel, begrip, scenario en elk ander bewerkblok op dezelfde manier beschermd;
  `app/knoppen.test.ts` eist dat elke voet van een `useBewerken` zijn `conflict` krijgt.
- **Het waardebereik stuurt de keuzes** (bijlage A, besluiten gebruiker 18 dec 2026). `keuzesNa(ervoor, …)` geeft per
  plek in een reeks wat past: aan het begin van een voorwaarde de begrippen, in een uitkomst de begrippen die zelf of via
  één woord tot de soort van de uitvoer leiden (een datum bij een duur: datum min datum) met de vaste waarden van haar
  bereik (WAAR/ONWAAR, de opsomming); na een begrip of waarde de woorden én de operatorbegrippen die die soort verbinden
  (`WOORD_SOORTEN`: `soorten_in`, `soort_uit`); na een vergelijking alleen wat bij de linkerterm past, met haar vaste
  waarden en *onbekend*, na een rekenwoord alleen wat code met de linkerterm rekent. Een begrip waar/onwaar is op zichzelf
  een hele voorwaarde (met *niet*). Een begrip zonder waardebereik valt nooit weg: dat ontbreken zegt de poort
  (`waardebereik_ontbreekt`). De uitvoer en het regelbegrip staan nergens in het menu (`plek.uitsluiten`; de api weigert
  ze als invoer van hun eigen regel, review F6).
  - **De soort van een reeks** (`soortVanReeks`, review F2) volgt de rekenregels van de api (`regel_rekenen.bewerk`, in
    `soortNa`): datum plus of min duur is een datum, datum min datum een duur, *na* een datum, twee getallen van
    dezelfde soort (of een kaal getal) houden hun soort, en bij maal en gedeeld door schaalt een aantal, percentage of
    getal de andere. Wat code niet rekent (een bedrag min een aantal), heeft geen soort.
  - **Een operatorbegrip** (review F3; `bewerkingVanBegrip`, zoals `regel_store.is_operator`) is een begrip met klasse
    Operator, of waarvan de naam of een alternatieve term precies een patroon uit `operatoren.json` is (gegenereerd naar
    `REGEL_OPERATOREN` in `lib/regelWoorden.ts`). Het telt als het woord met dezelfde bewerking: het staat na een
    operand en nooit aan het begin, en daarna komt een operand. Een operator die code niet rekent, filtert niets. De soort van de regel volgt
  bij het kiezen van de uitvoer (`soortVoorUitvoer`); kiest de jurist een andere, dan zegt een melding welke past, met
  *Neem over*. De poortredenen over soorten (`soort_past_niet`, `waarde_buiten_bereik`, `soort_regel_past_niet`) staan
  letterlijk in *Beoordeling*, zoals elke reden van de poort.
- **Lex werkt de regel uit** (ADR-021 bijlage B, PR 7). Onder de gevallen, de uitleg, de toelichting, de
  interpretatiebronnen en de voorbeeldtabel staat wat Lex voorstelt, zoals onder de velden van een begrip: dezelfde
  `VanLex` en `KaartVoorstelKaart` (`components/werkgebieden/KaartVoorstel.tsx`), die objectneutraal zijn. De kaart leest
  een `VoorstelBeeld` (`lib/kaartVoorstel.ts`); `begripBeeld` maakt het bij een begrip, `regelBeeld`
  (`lib/regelKaartVoorstel.ts`) bij een regel, en een object geeft waar nodig een eigen weergave mee (`KaartWeergave`:
  `inhoud`, `details`). De regelkant staat in `RegelVoorstellenPerBlok.tsx` (`RegelVanLex`, `regelKaart`).
  - *Overnemen* bij elk blok, *Aanpassen* alleen bij uitleg en toelichting (gevallen, bronnen en voorbeelden bewerk je
    daarna op het blok), *Afwijzen* met een optionele reden. Gevallen, uitleg en toelichting vervangen wat er staat; een
    bron en een voorbeeld (oordeel *open*) voegen toe.
  - Bij **gevallen** toont het kaartje de zin zoals de api hem maakt (`RegelZin`, met de begrippen aanklikbaar) en de poort als het voorstel
    overgenomen was (*Na overnemen nog nodig om te accorderen*). Bij een **voorbeeld** staan de invoer, de uitvoer volgens
    Lex en de voorspelling van code naast elkaar; wijken ze af (`wijktAf` uit `lib/regelVoorbeelden.ts`), dan zegt het
    kaartje het.
  - Een voorstel dat rust op voorgestelde gevallen (`op_voorstel`, `wacht_op_regel`) zegt dat en neemt niets over tot die
    gevallen er staan. Een verouderd voorstel (de vlag, of de 409 `voorstel_verouderd`) toont toen, nu en voorstel als
    tekst: wat er toen stond komt uit `basis` (de tekst, de gevallen, of bij een voorstel op voorgestelde gevallen
    `op_gevallen`; `toenTekst`), en in de 409 zijn `toen` en `nu` gevallen of een tekst (`verouderdTekst`). *Toch overnemen*
    stuurt `nu_gezien: true` mee.
  - Loopt er een kaartrun voor het blok, dan staat er *Lex werkt dit uit…*; een mislukte run zegt waarom (`runZin`).
  - `useRegel` laadt de voorstellen bij elke revisie (`haalRegelKaartVoorstellen`, `GET …/regels/{r}/kaart-voorstellen`),
    en `overnemen`/`afwijzen` gaan langs `muteer`: de nieuwe regel staat meteen in beeld (geeft de api geen regel terug,
    dan laadt hij opnieuw), een 412 laadt opnieuw. De BFF-allowlist (`regelRoute` in `lib/werkgebied.ts`) laat de lijst en
    `…/kaart-voorstellen/{v}/overnemen|afwijzen` door; een kaartrun en zijn levensloop zijn van graph-qa.
  - *Bespreek met Lex* op de regelpagina biedt de taak `uitwerken` (graph-qa `agents/regels.py`): *Werk de regel volledig
    uit* (`regel_uitwerken`) en per blok `regel_gevallen`, `regel_uitleg`, `regel_toelichting`, `regel_voorbeelden`, en
    *Zoek de interpretatie* (`interpretatie_zoeken`), zoals op de begrippagina.
- **Passages**: akkoord per passage of alle open in één keer, afwijzen, terugzetten, de markering in de annotatie, en
  ontkoppelen (niet de laatste: dat weigert de api). *Passages toevoegen* gaat naar Afleidingsregels › Markeringen.
- **Voorbeelden**: de voorbeeldtabel `RegelVoorbeelden` (zie §*De voorbeeldtabel*), in een `ObjectBlok` zoals elk blok.
  Bewaren gaat met `wijzig({voorbeelden})`, het oordeel met de revisie van de regel (`beoordeelVoorbeeld`,
  `…/voorbeelden/{nr}/oordeel`, met de toelichting); na *Open punt maken* laadt het blok *Open punten* opnieuw.
- **De keten** (`RegelKeten`) is het artefact *Afleidingsregels* van het werkgebied (`ARTEFACT_SOORTEN`, pagina
  `artefacten/regels`): de regels van onder naar boven, de basisgegevens, de signalen, en de afgewezen of vervangen regels
  apart. Op de pagina is elke regel het kaartje van het regeloverzicht (`RegelOverzichtKaart` in `OverzichtRaster`, met
  `keten`: de plaats in de keten in plaats van het werkgebied; `overzichtRijVan` in `lib/regelsOverzicht.ts`), met
  *Openen* en *Verwijderen*. Zoals de begripskaart staat er als inhoud één regel: de hoofdzin van de regeltekst zonder de
  voorwaarden eronder (`regelKaartTekst`), en "Vervangen door …" als eigen grijze regel; naast het gesprek een `ObjectRij` met `onKies`, zodat hij in hetzelfde paneel opent. Op de
  pagina staat erboven de balk van elk overzicht (`OverzichtBalk` met `KETEN_KEUZES`: *Alle · Te doen · Geaccordeerd ·
  Beleidsregel · Afgewezen · Vervangen*, en zoeken in naam, uitvoer en regeltekst; `regelPast`). Een concept is te doen;
  de gele regel zegt wat accorderen nog vraagt (`regelTeDoen`: eerst de open punten, dan de reden van de poort, anders
  "Beoordelen en accorderen", bij een regel van Lex "Voorstel van Lex: …").
- **Drie tabs op Afleidingsregels** (vraag gebruiker 17 dec 2026, naar het begrippenkader; handleiding 3b leidend):
  *Regels* (`?deel` leeg: opgebouwd als de tab Begrippen, dus altijd de balk met filters en zoeken en dan meteen de
  kaartjes, zonder kop of toelichting erboven; afgewezen en vervangen regels in een uitklap; geen signalen en basisgegevens), *Markeringen* (`?deel=markeringen`,
  `RegelMarkeringen`) en *Samenhang* (`?deel=samenhang`: de keten als rijen van onder naar boven, met de signalen en de
  basisgegevens; handleiding §c, een afgeleid begrip is invoer van de volgende regel). `RegelKeten` krijgt `deel`;
  zonder `deel` (naast het gesprek) staat alles bij elkaar. *Markeringen* toont de akkoord bevonden afleidingsregel- en
  delegatiemarkeringen waarop geen geldende regel rust (`termenZonderRegel`: niet afgewezen of vervangen, niet onder *Geen
  begrip*), per term met `MarkeringTermen` – een afleidingsregel op wat zij afleidt (`uitvoerVan`: `afleidt`, zonder
  uitvoer haar tekst; besluit gebruiker 18 dec 2026, één regel per uitvoer) –, in dezelfde vorm als Begrippen › Markeringen (vraag gebruiker 18 dec 2026):
  een vinkje per term, uitgeklapt de markeringen om aan te vinken (met *Open de markering*) en drie handelingen
  (`TermHandelingen`): *Regel maken*, *Koppelen aan regel* en *Geen regel*. *Regel maken* (ADR-021 bijlage A) vraagt
  de uitvoer (een begrip van het werkgebied, niet vervangen) en de soort: die volgt het waardebereik van de uitvoer
  (`soortVoorUitvoer`, zoals op de regelpagina), de jurist mag hem wijzigen, en leeg laat de api hem voorstellen
  (`maakRegel` zonder `soort`). De nieuwe regel rust op de gekozen markeringen en opent (`regelPad`). *Koppelen aan
  regel* koppelt de markeringen als passages aan een geldende regel (`koppelRegelPassages`, `POST …/regels/{id}/passages`;
  één regel per uitvoer), *Geen regel* zet ze buiten behandeling
  (terughalen bij Begrippen › Markeringen, onder *Geen begrip*). Meer termen aangevinkt: *Eén regel maken*
  (`SamenMaken`). Begrippen › Markeringen toont het blok *Regels* niet, maar verwijst met één regel naar deze tab
  (`data-naar-regelmarkeringen`).
- **Open punten op de regel** (R3, ADR-018 besluit 7.13; `components/werkgebieden/OpenPunten.tsx`, rekenkern
  `lib/openPunten.ts` met een drifttest op `open_punt_contracts.py`): per punt de soort, het geval, de vraag, de lezingen
  met hun grondslag (opklapbaar, de vorm van `DefinitieOnderbouwing`), wat nog getoetst moet worden en de keuze. Een
  punt van Lex dat nog open is, staat als `Voorstel`. **Het besluit valt op de kaart**: een lezing, de methode en een
  motivering, via de ene route van het open punt (`besluitOpenPunt`; het agent-token mag die niet). **De keuzekaart in het
  gesprek** (fase 4a, R3-rest; `/kies-lezing`, de suggestie *Kies een lezing* met actie `kies_lezing`, of "welke keuzes
  staan open bij regel R4?") schrijft naar dezelfde route; er is geen eigen vraagkaartmodus. graph-qa stuurt zonder model
  een `keuzekaart`-event (`parseKeuzekaart` in `lib/keuzekaart.ts`, bewaard als `Bericht.keuzekaart`) met alleen de id's
  van de open punten; `OpenPuntKeuzeKaart` laadt ze live (`lijstOpenPunten`) en toont per punt dezelfde `PuntRij` in
  `KeuzeKaartKader` (het kader van `KeuzeKaart`). Lex kiest niets: het besluit gaat met de sessie van de jurist.
  Browserregressie `scripts/test-keuzekaart.mjs` (met `KEUZEKAART_SCREENSHOT=<map>`). Na een besluit laadt de
  regel opnieuw, want de poort telt de genomen keuzes.
  **De onderbouwing van een lezing** (G12, plan methode-gaten fase 5d): per lezing en bij het punt de bronnen naast de
  wettekst met hun passage, getekend door `DefinitieOnderbouwing` in de vorm `bronnen` (één component voor beide soorten
  onderbouwing). Een toets met vondsten van dezelfde bronsoort (`vondstenVoor`) krijgt *Neem de vondst over als uitkomst*:
  de vondsten als voorstel in een veld, en *Toets afvinken* is de PATCH van de jurist (`wijzigOpenPunt`, `inhoudMetToets`).
  Toevoegen doet Lex via `…/onderbouwing` (in de allowlist van de BFF); de werkplek roept die route niet aan. Een
  voorstel `interpretatie` van Lex (de kaartactie bij een begrip) staat onder *Interpretatiebronnen* (`KenmerkenBlok
  vanLex`), met de bron en de passage (`isInterpretatie` in `lib/kaartVoorstel.ts`).
  Bij ontbrekend uitvoeringsbeleid kiest de jurist eerst of het beleid er is of ontbreekt (`uitkomst`, status
  *gesignaleerd*). Op de kaart leg je ook een open punt vast (`NieuwPunt`: soort, regel of geval, vraag, lezingen A, B, …)
  en hang je een punt om (`Omhangen`, ingeklapt per punt; de gevallen van het doel laden pas bij openklappen; alleen
  `hangt_aan` gaat mee). E2e-run Termijnen, 20 nov 2026.
- **Werk dit diagram uit en werk dit werkgebied uit** (plan methode-gaten fase 4d, G11). Op het tabblad *Diagram* staat in
  een werkgebied een *Vraag Lex* met de bepaling als onderwerp; haar eerste suggestie is *Werk dit diagram uit*
  (`/diagram`, actie `diagram_uitwerken`, alleen op een annotatie in een werkgebied). Een actie op een bepaling neemt de
  bepaling mee als onderwerp (`actieRoute` in `lib/beurtVerzoek.ts`). graph-qa zet zonder model per formulering de stand
  van begrip, regel, voorbeelden en open punten op een rij, met de volgende stap als tekst; de bestaande suggesties
  (*Stel begrippen voor*, *Stel regels voor*, *Kies een lezing*) starten die stap. *Werk dit werkgebied uit* (`/uitwerken`,
  actie `regie_uitwerken`) is de regie langs het scenario: de bevestiging draagt `volgorde: true` en een opdracht uit
  `RegieOpdracht` (ook `begrippen` en `regels`), en de knop start dan weer `regie_uitwerken` (`regieRoute`).
- **Afwijzen met een opvolger** (A2): in *Afwijzen…* kies je eventueel de regel die deze vervangt; de regel wordt
  `vervangen` en de kaart noemt *Vervangen door* en *Vervangt*. Een afgewezen regel kan zo alsnog vervangen worden.
- **Op de begripskaart** (U4) staat *Afleidingsregels* met *Afgeleid door* en *Gebruikt in* (`BegripRegels`, faalt stil).
- **Het overzicht in de zijbalk** (`/afleidingsregels`, `RegelsOverzichtClient` met `RegelOverzichtKaart`, verzoek
  gebruiker 19 nov 2026): de vorm van *Begrippen* (`OverzichtBalk`, `OverzichtKaart`, filters in de URL via
  `lib/regelsOverzicht.ts`), over de BFF `app/api/regels` naar `GET /v1/regels`. De zijbalk is één lijst (`NAVIGATIE` in
  `GesprekSidebar`): Werkgebieden, Annotaties, Begrippen, Afleidingsregels.
- De allowlist (`isWerkgebiedRoute`) laat `regels`, `regels/hierarchie`, `regels/{id}` met `accorderen|heropenen|afwijzen|
  revisies|dragers`, `regels/{id}/dragers/{d}` en `parameterwaarden[/{id}]` door.
- **Het artefact *Open punten*** (G1, plan methode-gaten; `OpenPuntenLijst`, pagina `artefacten/open-punten`): alle open
  punten van het werkgebied, over regels, begrippen, markeringen en deelvragen heen (`lijstOpenPunten(id, null, {labels:
  true})`: de api zet bij elke aanhaking een leesbaar `label`). Filters op aan wie het gaat (`KeuzeRij`, *Voor het beleid*,
  *Voor de wetgever*, *Intern*; de `geadresseerde` leidt de api af), soort, stand en waar het aan hangt (`filterPunten`,
  `telPer`). Besluiten met dezelfde `PuntRij` als op de regelkaart (`metAanhaking` noemt waar het punt aan hangt), en per
  rij *Vraag Lex* (`vraagOnderwerp`: het begrip of de deelvraag, anders het werkgebied; er is geen onderwerp-soort regel
  of markering). Maken gaat niet op het artefact: een punt leg je vast bij het object (`OpenPunten aan={…}` op de
  regelkaart, de begripskaart en de elementpagina) of Lex stelt het voor. Een punt van herkomst `systeem` (G13: twee
  formuleringen onder één begrip) staat als voorstel.
- **De vorm van het beleid** (G2): bij ontbrekend uitvoeringsbeleid met *signaleren* kies je de vorm (`data-besluit-vorm`:
  een beleidsregel of een intern document; `VORM_LABEL`). De lijsten per geadresseerde staan niet meer in de werkplek
  (9 dec 2026: de enige export is het rapport van het werkgebied, als PDF of JSON); de api-route `open-punten/export` blijft.
- **Validatiegevallen** (G16) staan niet als blok in de werkplek (besluit gebruiker 17 dec 2026): de beoordeelde
  voorbeeldreeksen staan bij de regel zelf, de voorbeelden van een begrip bij het begrip; de verzameling voor een bouwteam
  is de api-route (alleen regels, zie `docs/componenten/api.md` §*Validatiegevallen*) en het rapport van het werkgebied.
- **Een elementpagina in een werkgebied**: `elementPad(id, werkgebiedId)` zet `?werkgebied=` op de link (passages van een
  begrip, dragers van een regel, de grondslag van een open punt); alleen dan staan de open punten van die markering op de
  pagina.
- Browserregressie: `scripts/test-regels.mjs` (ook de pagina *Open punten*: filter, geen zijwaartse scroll, geen
  exportmenu). Het lezen van de regels en open punten van een werkgebied staat in `SCHIL`
  (`nepApi.mjs`): de artefactkaarten en de begripskaart vragen het op elke werkgebiedpagina; `SCHIL_LEEG` geeft daar de
  lege vorm van die lijsten.

### Generieke terminvoer

Een regel verwijst alleen naar begrippen, vaste taal en waarden (afleidingsregels terug naar de basis, besluit gebruiker
18 dec 2026). De bouwsteen daarvoor is `TermInvoer` (`components/ui/TermInvoer.tsx`), met de logica in `lib/termen.ts`:

- **De waarde is `Term[]`**, het contract van ADR-021 bijlage A: `{soort: "begrip", begrip_id}`, `{soort: "woord", woord}`
  (een `WoordCode` uit het register `lib/regelWoorden.ts`, zoals `kleiner_dan`) of `{soort: "waarde", waarde}` (een getal,
  een datum als `JJJJ-MM-DD`, een duur, `onbekend` of een waarde uit een bereik; hoogstens 200 tekens). De termen staan als
  chips op één regel voor het veld; een begrip toont zijn naam, een woord zijn label (beide uit de keuzes), of
  "onbekend begrip" en de code met spaties.
- **De keuzes geeft de aanroeper mee** (`keuzes: TermKeuze[]`): de begrippen van het werkgebied, de woorden uit het register
  (code en label) en de waarden van een bereik. `TermInvoer` en `lib/termen.ts` importeren het register niet; een woord vind
  je op zijn label en op zijn code.
- **Kiezen gaat met `/`**, ook midden in de regel: de tekst na de laatste `/` is de zoekterm (`zoekVan`), en een combobox
  toont de keuzes van de aanroeper (`keuzes: TermKeuze[]`) in drie groepen in vaste volgorde: Begrippen, Woorden, Waarden
  (`termOpties`). Binnen een groep staat de beste treffer eerst (exact, begin, woordbegin, erin, in de hulp: `treffer`);
  Enter kiest de beste treffer over alle groepen. Na de keuze houdt het veld alleen wat vóór de `/` stond (`kiesTerm`).
- **Een waarde mag je typen** (`herkenWaarde`; `1-1-2027` wordt `2027-01-01`): na `/` staat ze bovenaan de waarden als beste treffer, en zonder `/`
  bevestigt Enter haar (`bevestigWaarde`). **Vrije tekst wordt nooit een term**: Enter laat de tekst staan en toont de
  uitleg (`data-term-hint`).
- **Verwijderen**: Backspace in een leeg veld verwijdert de laatste chip (`zonderLaatste`), het kruisje op een chip die chip
  (`zonderTerm`).
- **Toetsen en toegankelijkheid** zijn die van elke combobox in de app, uit één hook: `useComboKeuze` (↑/↓, Enter, Tab als
  de aanroeper aanvullen kent, Escape tot de tekst verandert; geen keuze tijdens een IME-compositie) met `comboboxAria`
  (`aria-expanded`, `aria-controls`, `aria-activedescendant`) en de lijst `ComboLijst` (`listbox` met `role="group"` per
  groep, `mousedown` met `preventDefault` zodat de focus in het veld blijft). Het `/`-menu van de werkplek gebruikt dezelfde
  twee. Een nieuwe combobox bouwt daarop en schrijft geen eigen toetsafhandeling.
- Tests: `lib/termen.test.ts` en `components/ui/TermInvoer.dom.test.ts`, `useComboKeuze.dom.test.ts`,
  `components/werkplek/CommandoMenu.dom.test.ts`.

### De voorbeeldtabel (ADR-021 §5, PR 5)

De voorbeelden van een regel staan als de tabel van het boek (tabel 3.4): `components/werkgebieden/RegelVoorbeelden.tsx`,
met de rekenkern in `lib/regelVoorbeelden.ts` (daar staat ook het type `RegelVoorbeeld` van bijlage A; `lib/regels.ts`
importeert het). De regelpagina bouwt hem in; de component weet niets van `useRegel`.

- **Vorm**: een echte `<table>`. Elk voorbeeld is een kolom (genummerd, `scope="col"`); een rij per invoervariabele
  (`invoerRijen`: de invoer en dan de parameters uit `regel.relaties`, elk begrip één keer, de naam als link naar het
  begrip of via `onNaarBegrip` in het paneel); een begrip dat alleen nog in een voorbeeld staat blijft als rij *niet meer
  in de regel*, zodat zijn waarde niet stil verdwijnt. Daaronder de uitvoer met wat code voorspelt
  (`regel.voorspellingen`, "code: …") en een gele markering *wijkt af* (`wijktAf`: getallen vergelijkt hij als getal,
  ook met een komma of euroteken), en de rij *juridisch juist?*. De toelichting per voorbeeld staat als voetnoot onder
  de tabel. Rekent code niet, dan staat de reden één keer boven de tabel. In het paneel scrolt de tabel horizontaal
  (`scrollVlak`).
- **Een invoerveld per soort van het waardebereik** (besluiten gebruiker 18 dec 2026; `veldVoor`), voor de invoer én
  de uitvoer: bij `waar_onwaar` een keuze WAAR of ONWAAR, bij een opsomming een vrij veld met de waarden als keuzelijst,
  een datumveld, bij `tijdstip` datum en tijd (JJJJ-MM-DDTHH:MM), bij `bedrag`, `getal`, `aantal` en `percentage` een
  getal met de eenheid erbij (de stap uit de decimalen), en anders tekst. Het waardebereik komt uit `regel.relaties`.
  Een waarde buiten het bereik mag (tabel 3.4 toetst bewust met onmogelijke invoer); de api meldt haar als signaal, en
  de tabel toont die signalen (`voorbeeldSignalen`) erboven.
- ***Onbekend*** kan altijd: als optie in de keuze, anders met het vinkje *onbekend* onder het veld; de tabel toont het
  cursief.
- **De voorspelling** komt in vaste vorm (WAAR/ONWAAR, JJJJ-MM-DD) en de tabel vergelijkt daarop (ja/nee, D-M-JJJJ en
  een decimale komma tellen als dezelfde waarde). Geeft code "geen geval van toepassing" (een uitvoer die niet waar of
  onwaar is), dan staat die tekst in de kolom, en noemt het voorbeeld toch een uitvoer, dan wijkt het af.
- **Bewerken** gaat ter plekke met `BewerkKnop`/`BewerkVoet`/`useBewerken`: kolommen toevoegen en verwijderen, waarden,
  uitvoer, toelichting en bij een regel met meer gevallen het geval per voorbeeld. De api kent een geval alleen aan zijn
  label, dus een geval zonder label is niet te kiezen (`gevalKeuzes`, `kiesbaar: false`) en een melding vraagt eerst een
  label in het blok Regel (`gevallenZonderLabel`, review F1). De tabel meldt onbewaarde wijzigingen bij de bewaker
  (`onOnbewaard`). Opslaan geeft de hele lijst aan
  `onOpslaan` (de PATCH met `inhoud.voorbeelden`, door de aanroeper). Een voorbeeld waarvan invoer, uitvoer of geval
  veranderde, gaat terug naar het oordeel *open* (`teOpslaan`); alleen de toelichting wijzigen laat het oordeel staan.
- **Het oordeel** geef je per kolom met `BeslisKnop` (*Ja* · *Nee*, met een tweede klik) en *Terug naar open*, via
  `onOordeel(nr, oordeel)`. Bij *nee* maakt *Open punt maken* een onderzoekspunt aan de regel (of het gekozen geval),
  via de route van de open punten (`maakOpenPunt` met `nieuwePuntInhoud`); `onOpenPunt` laat de aanroeper de open punten
  opnieuw laden.
- De toelichting in de kop zegt welke gevallen nog geen voorbeeld op *ja* hebben (`gevallenZonderJa`); de status
  *Gevalideerd* zet de api.

## Juridische scenario's en praktijkvoorbeelden (plan methode-gaten fase 2b, G7 en G10b)

Een **juridisch scenario** is het pad van één burger of bedrijf door de regels: stappen op volgorde, met per stap de
toestand ervoor, het rechtsfeit, de rechtsgevolgen (ontstaat, wijzigt, eindigt, met een grondslag) en de toestand erna
(skill wetsanalyse `references/juridisch-scenario.md`; api `scenario_contracts.py`, `scenario_store.py`). Rekenkern in
`lib/scenario.ts` (types met een drift-test op de enums van de api, `teBewaren`, `verschuif`, de Markdown), de stand in
`lib/useScenario.ts` (het patroon van `useRegel`: `muteer` met de revisie in beeld, een 412 laadt opnieuw met een melding).

- **Een artefact zoals de afleidingsregels**: de soort `scenarios` in `ARTEFACT_SOORTEN` (na het dossier: het scenario
  hangt aan een praktijkvoorbeeld) met de kaart *Juridische scenario's* (`scenariosKaart`), en `scenario`/`scenarios` in
  `lib/artefact.ts` (ref `{werkgebied_id, scenario_id}` of `{werkgebied_id}`). Eén inhoud op de pagina
  (`/werkgebieden/[id]/scenarios/[scenario]`, `ScenarioPagina`) en naast het gesprek (`ScenarioPaneel` in
  `WerkgebiedArtefactPaneel`): `ScenarioInhoud` met de kenmerken, de **tijdlijn** (een `ol` met per stap een blok,
  `data-scenario-stap="S01.1"`), de beoordeling (accorderen met een optionele reden, heropenen) en de historie. De lijst is
  `ScenarioLijst` (het happy scenario eerst).
- **Lezen, bewerken en besluiten; maken gaat via het gesprek** (het artefactmodel): een scenario aanmaken staat niet op
  de pagina, een stap toevoegen of bewerken wel. De werkplek stuurt alleen wat de jurist schrijft (`teBewaren`): nooit
  `nr`, `stand`, `bestaat` of `label`, die leidt de api af (`extra="forbid"`). Een stap houdt zijn id; een nieuwe heeft er
  nog geen. Een verwijzing die niet meer bestaat staat er met "(bestaat niet meer)", een rechtsbetrekking zonder
  verwijzing met *nog niet geanalyseerd*.
- **Praktijkvoorbeelden zijn een lijst** (G7, van gangbaar naar zeldzaam; `Werkgebied.praktijkvoorbeelden` met id's,
  het oude veld `praktijkvoorbeeld` is de eerste). `GegevensFormulier` stuurt `praktijkvoorbeelden` (met id's, zodat een
  scenario zijn voorbeeld houdt) en nooit allebei; `DossierWaarde` toont ze genummerd met *(meest gangbaar)*.
- **`VolgordeInvoer`** (`components/ui/VolgordeInvoer.tsx`) is de ene lijsteditor met eerder, later, verwijderen en
  *Nog een …*: de praktijkvoorbeelden en de toestanden en rechtsgevolgen van een stap. Met `max` staat *Nog een …* uit bij
  het maximum (de stappen van de scenariokaart); geef altijd de hele lijst mee, nooit een gesneden. Geen tweede; `MeerRegels` is iets
  anders (losse regels voor één beurt, zonder volgorde).
- **Stap ↔ deelvraag** (G10d, plan methode-gaten fase 2c; `components/werkgebieden/ScenarioKoppeling.tsx`): elke stap
  heeft de regel *Deelvragen* (`StapDeelvragen`: de gekoppelde als `Lijst` met *Losmaken*, en een `Select` met de actieve
  deelvragen), via `koppelStapDeelvragen` (`POST …/scenarios/{s}/stappen/{stap}/deelvragen`, de lijst vervangt, zonder
  revisie van het scenario; `stapDeelvragenNa`). `teBewaren` stuurt `deelvragen` nooit mee. Boven de stappen (en boven de
  lijst) staat het **signaalblok** van 1e (`ScenarioSignalen`, `data-scenario-signalen`) alleen als er iets te melden is
  (`signalenVoor` op `GET …/scenarios/controle`, `useScenarioControle`): per signaal de handeling die het oplost – koppelen
  (`stapKeuzes`), *Buiten het scenario…* of *Buiten het werkgebied…* met een reden (`RedenKnop`), en zonder happy scenario
  *Scenario toevoegen* (een `VraagLexKnop`: maken gaat via het gesprek). Bij de deelvragen staan haar stappen als link,
  soort en onderwerp (met de bestaande onderwerpen uit `…/deelvragen/onderwerpen` als keuze, gegroepeerd met
  `groepeerOpOnderwerp`) en *zonder gebeurtenis* met *Buiten het scenario…*. `WerkgebiedSamenvatting` noemt de stand van 1e
  in één regel (`controleZin`) met een link naar de scenario's.
- **Aanvullen en naspelen** (G10e, plan methode-gaten fase 2e; `components/werkgebieden/ScenarioNaspelen.tsx`). Boven de
  stappen staat het blok *Aanvullen* (`AanvulSignalen`, `data-scenario-aanvullen`) met de signalen van 3c die de api op het
  scenario zet (`Scenario.signalen`, `signalenVan`): een begrip op een rechtsbetrekking of rechtsfeit dat in geen stap staat,
  een stap met een vervangen begrip (met de opvolger), een rechtsfeit zonder bron, en *opnieuw naspelen*. De melding is een
  zin van de api; de werkplek bouwt hem niet. *Hoort er niet in…* (`RedenKnop`, reden optioneel) besluit een signaal
  (`besluitScenarioSignaal`), *Terugnemen* onder *Hoort er niet in (n)* zet het weer open (`neemSignaalbesluitTerug`, DELETE
  met `?sleutel=`); *opnieuw naspelen* is niet te besluiten. Een keuze *Scenario* | *Naspelen* (`KeuzeRij` met `FilterChip`
  als tabs, `data-modus`) wisselt de hoofdkolom: `NaspeelModus` toont per stap de juridische kern (`StapJuridisch`, dezelfde
  weergave als de tijdlijn), daarnaast de begrippen en regels met hun status (`GET …/naspelen`, `haalNaspeelContext`,
  alleen op `stap_id` gekoppeld; zonder eigen context staat er *Geen context bij deze stap*), en
  in een lopende naspeling per stap een oordeel (`OordeelInvoer`: *Klopt*, *Klopt niet*, *Onduidelijk*; onduidelijk vraagt een
  reden, *klopt niet* maakt bij de api een open punt aan de stap). *Naspelen beginnen* / *Opnieuw naspelen* (`beginNaspeling`),
  het oordeel via `oordeelOverStap` (`POST …/naspelingen/{n}/oordelen` met `stap_id` in de body: het pad blijft binnen de
  zes segmenten van de allowlist). De stand in één zin: `naspelingZin`. Een oude naspeling (`actueel: false`) is alleen te
  lezen. Geen modelstap en geen *Vraag Lex* in de modus.
- De allowlist (`isWerkgebiedRoute`, `scenarioRoute`) laat `scenarios`, `scenarios/volgorde`, `scenarios/controle`,
  `scenarios/{id}/stappen/{stap}/deelvragen`, `scenarios/{id}` met `accorderen|heropenen|revisies|signalen|naspelen|naspelingen`,
  `scenarios/{id}/signalen/besluiten`, `scenarios/{id}/naspelingen/{n}` en `…/naspelingen/{n}/oordelen` door.
- Browserregressie: `scripts/test-scenarios.mjs` (ook koppelen en het signaalblok met axe; met `SCENARIOS_SCREENSHOT=<map>`
  beelden op 1440 en 390 px) en `scripts/test-scenario-naspelen.mjs` (aanvullen en naspelen met axe; `NASPELEN_SCREENSHOT`).
  DOM-test: `components/werkgebieden/ScenarioNaspelen.dom.test.ts`.

## De herleiding van het analysedossier (G4, plan methode-gaten fase 3 §4)

Het artefact *Analysedossier* heeft tabs (`DossierTabs` in `DetailPaginas.tsx`, met `TabLinks` zoals het begrippenkader):
*Overzicht* (het dossier, zonder parameter), *Herleiding* (`?deel=herleiding`) en *Toets* (`?deel=toets`, G5). De tabs
staan in `DOSSIER_TABS` (`lib/werkgebiedPaden.ts`). `isDossierDeel` toetst tegen de tabs, dus een link naar een deel zonder tab valt terug op
het overzicht; `artefactPad(id, "dossier", { deel })` maakt de link.

- **De tab *Herleiding*** (`components/werkgebieden/Herleiding.tsx`, rekenkern `lib/herleiding.ts`) leest
  `GET …/herleiding?ingang=soort|scenario` (`herleiding` in `lib/api.ts`, `parseHerleiding` streng op groepen en ketens).
  De keuze *Per soort* / *Per scenario* is een `KeuzeRij` met tabchips. Per groep een `Groep`; per resultaat een
  `LijstRij` met het label *zonder bron* (geel, bovenaan: de api zet die rijen voorop) of *op contextbron*, en een `Uitklap`
  met de ketens: elke schakel linkt naar zijn eigen object (`schakelHref`: begrip, regel, open punt, stap met anker
  `#stap-<id>`, markering naar de elementpagina, bronnode naar de bronpagina met het werkgebied). Een stuk naast de wet heeft
  geen pagina. Geen export (9 dec 2026).
- **Alleen lezen**: de herleiding is afgeleid, niet bewaard, en de tab start Lex niet.
- Tests: `lib/herleiding.test.ts`, `components/werkgebieden/Herleiding.dom.test.ts`, `lib/werkgebiedPaden.test.ts` en
  `scripts/test-herleiding.mjs` (dossier → *Herleiding* → bronnode, axe; met `HERLEIDING_SCREENSHOT=<map>` beelden).
- **De tab *Toets*** (G5, `components/werkgebieden/Toets.tsx`, rekenkern `lib/toets.ts`) leest `GET …/toets`
  (`werkgebiedToets` in `lib/api.ts`, `parseWerkgebiedToets` streng op de oordelen; de naam `Toets` is in `lib/api.ts` van de
  werkplaats). Bovenaan de samenvatting van de api ("7 voldoende, 2 tekort, 1 door de jurist") met haar toelichting, dan per
  aspect van de rubriek een `LijstRij` met een `StatusLabel` (`OORDEEL_TOON`: groen voldoende, geel tekort, neutraal *door de
  jurist* en *niet van toepassing*), de zin, de informatie en in een `Uitklap` de items, open bij een tekort
  (`openBijStart`). Een item linkt naar zijn object (`objectHref`: de paden van de herleiding, een scenario naar zijn pagina,
  een bepaling naar de bronpagina). Alleen lezen; de tab start Lex niet.
- Tests: `lib/toets.test.ts`, `components/werkgebieden/Toets.dom.test.ts` en `scripts/test-toets.mjs` (dossier → *Toets* →
  object, axe; met `TOETS_SCREENSHOT=<map>` beelden).

## Instellingen › Aanpassingen (plan `docs/architectuur/plan-instellingen-aanpassingen.md`)

Wat Lex gebruikt staat in de groep *Aanpassingen* van het instellingenvenster, naar het voorbeeld van Claude (Skills,
Connectors): **Methodes** (de skills in `.claude/skills/`, `MethodesPanel`), **Agents** (de agentprofielen in
`.claude/lex-agents/`, `AgentsPanel`), Connectors (de bronnen, `ConnectorsPanel`), Plugins (de werkwijzen met een eigen
commando, `PluginsPanel`) en Modellen. De werkwijze van Lex als eigen pagina en sidebaritem is
weg (besluit gebruiker 15 nov 2026): de uitleg van routes, ketens en supervisor staat in de repo (ADR's, `CLAUDE.md`'s),
niet in de app. `/werkwijze` en de oude paden eronder zijn doorverwijzingen (`app/werkwijze/**`,
`werkwijzeDoorverwijzing` in `lib/aanpassingen.ts`): een methode of rol naar Methodes, een agentprofiel naar Agents, een
connector naar Connectors, en een keten, route, controle of handeling naar Agents zonder onderdeel.

- **Eén lijstpagina** (`components/instellingen/AanpassingLijst.tsx`): kop met uitleg en *+ Voeg toe* (`VoegToeMenu`), de
  segmenten *In Lex* (de catalogus, uit graph-qa `GET /v1/catalogus` via de BFF `app/api/catalogus`, `agent: true`) en
  *Concepten* (de werkplaats, hieronder) als `OverzichtBalk`-chips met tellers, een zoekveld, en de groepen als
  `Groep`/`GroepRij`. Met de werkplaats uit zijn er geen segmenten en is er geen *Voeg toe*. Bouw voor een volgende tab
  geen eigen lijst: geef `AanpassingLijst` andere groepen.
- **Het tweede niveau** (`AanpassingDetail`, *‹ <tab>* terug) vervangt de lijst in het venster: bij een methode haar
  rollen met hun methodetekst (opklapbaar), bij een agent wat het gebruikt (methode, rol, connectors, sjablonen), de
  opdracht (ingeklapt, `LangeTekst`) en de herkomst. Alles in één kolom: het paneel naast de tabkolom is te smal voor
  `SplitDetail`. Een methode of rol in een detail opent haar eigen tab (`kiesInstellingenTab(tab, { onderdeel })`), geen
  navigatie. De stappen van een keten, *Leunt op* / *Gebruikt door* en de tests staan er bewust niet meer.
- **Het model hoort op het agentprofiel** (zoals `model:` bij een Claude Code-subagent; PR 5, api `modelkeuzes` van
  #1544): onder elke agent en in zijn detail staat het model, en onderaan Agents de groep *Stappen zonder agentprofiel*
  (de router, de classifier, … uit de catalogus van de api, `sleutels`). Een beheerder met 2FA kiest per sleutel een
  profiel of *Standaard* (`ModelKeuzeVeld`, `PUT /api/admin/modelkeuzes/<sleutel>` met `X-User-Id`); een onbruikbaar
  profiel staat uit met de reden, en bij een sleutel met een waarschuwing (het JAS-oordeel, het ophalen) staat *meet
  eerst*, met de tekst zodra er iets anders dan de standaard gekozen is. Iedereen anders ziet het model als tekst
  (`GET /api/modelkeuzes`, `modelTekst`). Modellen noemt per profiel waar het gekozen is, en verwijderen van een gekozen
  profiel (409 `in_gebruik`) zegt bij welke agents. Rekenkern: `lib/modelkeuzes.ts`.
- **De stand staat in de URL** naast `?instellingen=`: `onderdeel`, `q` en `segment` (`LIJST_PARAMS`, `useLijstStand`,
  `zetLijstStand`). Een tabwissel laat ze vallen; herladen houdt ze. `onderdeelPad` en `tabVoorSoort` beslissen waar een
  onderdeel van de catalogus staat (`lib/aanpassingen.test.ts` toetst dat elke soort een tab heeft).
- `lib/catalogus.ts` is de spiegel van het bronmodel (`catalogus.test.ts` toetst de soorten en concepten tegen
  `bronmodel/catalogus.py`); de indeling per concept en het blok *Hoe een vraag binnenkomt* zijn met de werkwijze weg.
  Browserregressie: `scripts/test-aanpassingen.mjs` (op 1280 en 375 px, met axe; `CATALOGUS_FIXTURE` voor de echte
  catalogus, `AANPASSINGEN_SCREENSHOT` voor beelden).

### De werkplaats: concepten (ADR-016 deel B, stap B2)

Wat een gebruiker zelf maakt of aanpast (nu: een skill) is een **concept** met versies bij de api (`/v1/werkplaats/*`,
`api/CLAUDE.md` §*De werkplaats*). Het staat in Instellingen › Aanpassingen (segment *Concepten* van Methodes en
Agents), achter de vlag `WERKPLAATS`.

- **Met de vlag uit is er niets te zien.** `haalWerkplaatsStand` geeft dan (en bij elke fout of onleesbaar antwoord)
  `UIT`; geen component tekent iets en niemand vraagt de concepten op. De andere routes bestaan dan niet (404), dus lees
  altijd eerst de stand. `scripts/test-werkplaats.mjs` legt vast dat Methodes dan alleen toont wat in Lex draait, en de
  andere browsertests draaien zonder de werkplaats.
- **Een concept is een artefact** (besluit 13 nov 2026): je leest het, bewerkt het en besluit erover op zijn eigen
  pagina, `/aanpassingen/concepten/<id>` (`ConceptPagina`; de oude paden onder `/werkwijze/concepten/` verwijzen
  door, met hun querystring). Het kruimelpad leidt terug naar *Instellingen › Methodes* op het segment *Concepten*. Niets op die pagina start Lex; iets laten opstellen door Lex gaat
  via het gesprek en hoort niet bij deze stap. Een eigen pagina en geen paneel naast het gesprek: een skill heeft tot
  tientallen bestanden.
- **De ingangen** (`components/aanpassingen/Concepten.tsx`): het segment *Concepten* van de lijst (`conceptGroep`: mijn
  concepten, wat met mij gedeeld is; ingetrokken staat standaard verborgen en komt met *Toon ingetrokken* terug, want
  intrekken is de manier om een concept weg te doen en verwijderen kan niet; de zoekterm filtert op naam), *+ Voeg toe*
  met *Nieuwe methode* (alleen de naam; de api begint met de verplichte bestanden) en *Vanuit een methode in Lex*
  (`uit_image`), en *Bewerken* bij een methode in het tweede niveau (`ConceptBewerken`: een concept met de versie die
  draait; heb ik er al een, dan *Open mijn concept*). Een methode in de catalogus is een skill met dezelfde naam
  (`werkplaatsSoortVan`). Wie niet mag maken (`mag_maken`), of een soort die de editor nog niet opent (`IN_EDITOR`), ziet
  geen knop (`magToevoegen`).
- **Eén stand, één functie** (`standLabel` in `lib/werkplaats.ts`, getoond door `ConceptLabels`): *Concept*, *Draait nu*,
  *Concept · op oudere versie* (Lex gebruikt intussen een nieuwere versie dan waar het concept op voortbouwt), *Ingetrokken*, en
  ***Concept · nog onbekend wat er draait*** zolang de api niet weet welke versie Lex gebruikt. **Onbekend is nooit "draait
  niet"**: `parseOnderdeel` maakt de afgeleide velden dan `null`, wat de rij ook zegt. Daarnaast of de laatste versie de
  controle haalt (`geldigLabel`). Schrijf geen eigen zin over de stand.
- **De pagina van een concept**: de bestanden van de laatste versie in een vaste volgorde
  (`bestandsvolgorde`: `SKILL.md`, de wortel, dan de mappen), het gekozen bestand in de URL (`?bestand=`), en wat de
  controle vond, per bestand. Op een telefoon staan lijst en bestand onder elkaar; een lange regel of bestandsnaam breekt af.
  **Er wordt niet automatisch samengevoegd** (zie *Loopt achter* hieronder).
- **Bewerken** (B2-2, `ConceptEditor`; rekenkern in `lib/werkplaats.ts`): alleen de eigenaar, op een concept dat niet is
  ingetrokken. Anders is het dezelfde pagina om te lezen.
  - **Een gewoon tekstvak** per bestand (`AutoTextarea`, vaste letterbreedte, regels breken af), met de omvang tegen de
    grenzen van de api (`omvang`, in codepoints zoals de api telt). Een Markdown-bestand heeft *Lezen* / *Bewerken*: de
    leesweergave toont de frontmatter los boven de opgemaakte tekst (`splitsFrontmatter`).
  - **De controle draait live**: na een korte pauze gaat de hele stand naar `POST /toets` (poort 1, zonder op te slaan).
    Een antwoord op een stand die intussen veranderde, telt niet (`ronde`). De kaart *Controle* zegt dan "Wat er nu
    staat …"; zonder wijzigingen toont ze de bevindingen van de bewaarde versie. De labels in de kop gaan altijd over
    de bewaarde versie.
  - **Bestanden**: *+ Bestand*, en in het menu ⋯ van het bestand *Hernoemen* en *Verwijderen* (tweede klik). `padFout`
    zegt een pad dat de api zou weigeren meteen. Een verwijderd bestand staat onder de lijst tot er is opgeslagen.
  - **De balk onderaan** verschijnt zodra er iets gewijzigd is: wat er gewijzigd is (`wijzigingZin`), een toelichting,
    *Opslaan als versie n* en *Verwerpen* (tweede klik). Opslaan maakt een volgende versie; ook een versie die de
    controle niet haalt wordt bewaard, en de balk zegt dat.
  - **Een nieuwere versie** (een ander venster sloeg op, 409): de editor leest bij de api na welke versie er is, laat de
    tekst staan en legt de keuze voor, met wat er met de eigen wijzigingen gebeurt: opslaan als de volgende versie (de
    andere blijft bewaard), of de eigen wijzigingen verwerpen. Lees een conflict niet uit de tekst van de fout.
  - **Niet-opgeslagen werk** staat in de browser per concept en versie (`werkSleutel`, na de pauze en bij `pagehide`) en
    staat er na herladen weer, met een melding. Weggaan vraagt eerst (`beforeunload`, `useOnbewaardBewaker` met
    `OnbewaardMelding`); wie dan toch weggaat, gooit het ook uit de browser weg. Opslaan en verwerpen ruimen het op.
  - **Intrekken** staat in het menu ⋯ van de kop (tweede klik); daarna is het concept alleen te lezen.
  - Geen sneltoets met een letter, dus ook geen Ctrl+S.
- **Versies en vergelijken** (B2-3, `components/aanpassingen/ConceptVersies.tsx`). Versies groeien alleen aan; hier wordt
  niets gewijzigd.
  - **`VersiesKaart`** staat onder de bestanden en de controle: de nieuwste boven, met wie, wanneer, de toelichting, of de
    versie de controle haalt en welke er draait (`actief`; `null` = onbekend, dan geen label). Meer dan acht klapt uit.
  - **Een versie lezen** staat in de URL (`?versie=n`, `versiePad`, `versieKeuze`): `VersieWeergave`, zonder tekstvak. Zonder
    `met` vergelijkt ze met haar voorganger, `met=k` met een andere versie, `met=0` zonder vergelijking. De lijst noemt per
    bestand *gewijzigd*, *nieuw* of *verwijderd* (een verwijderd bestand blijft in de lijst staan, anders is het niet te
    zien), en het eerste bestand met een verschil staat open. Wat gelezen is, wordt niet opnieuw gehaald: een versie
    verandert nooit.
  - **`components/ui/Tekstverschil`** (rekenkern `lib/tekstverschil.ts`) is de ene weergave van twee teksten naast elkaar:
    per regel wat erbij kwam (groen, +) en wat wegviel (rood, −), met een paar gelijke regels eromheen en de rest
    ingeklapt. Eén kolom, dus ook op een telefoon zonder zijwaarts scrollen. Kleur draagt het nooit alleen: het teken staat
    ervoor en een schermlezer hoort "erbij" of "weg". Twee heel lange teksten vergelijkt het grof (`MAX_CELLEN`), en zegt
    dat. Gebruik dit voor een volgende vergelijking; bouw er geen tweede naast.
  - **`components/ui/Bestandenlijst`** is de ene lijst van bestanden om er één uit te kiezen (de editor en de versieweergave).
- **Loopt achter** (B2-4, `components/aanpassingen/ConceptAchter.tsx`): er draait intussen een andere versie dan waar het
  concept op voortbouwt (`basis_verouderd`).
  - De melding op het concept heeft *Bekijk wat er veranderde* (`achterPad`, `?achter=1`). `LooptAchter` toont twee
    verschillen om uit te kiezen, met `Bestandenlijst` en `Tekstverschil`: *Wat er intussen veranderde* (de basis tegen
    wat er draait) en *Wat jij veranderde* (de basis tegen de laatste versie). De basis is de nieuwste eigen versie met
    de hash van `basis_hash` (`basisVersie`); staat die er niet meer bij, dan is er één vergelijking: wat er draait tegen
    het concept. Wat er draait komt van `GET /api/werkplaats/image/<soort>/<naam>` (`haalImageOnderdeel`).
  - **Er wordt niets automatisch samengevoegd.** Onder de verschillen staat hoe het verder kan, met wat er met de eigen
    wijzigingen gebeurt, en dat er niets verandert tot er is opgeslagen:
    - *Verder met mijn concept*: de gebruiker verwerkt het zelf. De balk onderaan staat er bij een concept dat
      achterloopt altijd, met het vinkje *Ik heb verwerkt wat er nu draait*; opslaan stuurt dan `basis_hash` (de hash
      van wat er draait) mee, ook als de bestanden niet veranderden. Daarna loopt het concept niet meer achter.
    - *Begin opnieuw vanaf wat er draait*: de bestanden die draaien staan klaar als wijziging (zoals *Zet terug*), het
      vinkje staat aan, en de melding zegt in welke versie de eigen wijzigingen bewaard blijven.
  - De api weigert een basis die intussen weer veranderde (409 `basis_niet_actueel`); de editor toont die melding.
  - ***Zet terug als concept*** (de eigenaar, op een eerdere versie) zet de bestanden van die versie klaar als wijziging op
    de laatste. Er verandert niets tot er is opgeslagen, en de melding zegt welke versie het wordt en welke blijft staan.
- **BFF**: `app/api/werkplaats/**` (stand, onderdelen, één onderdeel, één versie, een volgende versie, intrekken, de
  toets en de versie die draait), elk met `X-User-Id` uit de sessie en de query ongewijzigd door. `PUT /v1/werkplaats/image` is van graph-qa en heeft geen BFF-route.
- **De spiegel** (`lib/werkplaats.ts`): de soorten en de naamvorm volgen `bronmodel`, de velden de api;
  `werkplaats.test.ts` leest die bronnen. De editor opent alleen wat in `IN_EDITOR` staat (nu skills; profielen in B5).
- Browserregressie: `scripts/test-werkplaats.mjs` (met `WERKPLAATS_SCREENSHOT=<map>` beelden op 1280 en 375 px). Die
  draait tegen een gemockte BFF; de echte api zie je op acceptatie, waar de vlag aan staat (`azure-infra.yml`, `--werkplaats`).

## De artefact-werkbank

Vanaf **800px** (`lib/useBreedScherm.ts`) staat het artefact als **eigen kolom naast de chat**:
`Dialog`-variant **`kolom`**, zonder backdrop, `aria-modal` en focus-trap (die zou je opsluiten
terwijl de chat ernaast bereikbaar moet zijn); Escape sluit in alle varianten. Daaronder is het de
`side`-sheet (mobiel een bottom-sheet). De splitsing zit in `WerkplekClient` en niet in
`WorkbenchShell`, anders moeten `docs`/`infos` en alle handlers omhoog en weer omlaag.

**Het zijpaneel** (het bronvenster, PR 3a; `components/ui/Zijpaneel`, rekenkern `lib/zijpaneel.ts`) is die kolom: één
vaste kolom rechts, naar het voorbeeld van Claude Code.
- **De scheiding** (`components/ui/Scheiding`, de ene versleepbare scheiding van de app; `data-paneel-scheiding`) versleep je tussen 320 px en 60% van de werkplek, en het
  gesprek houdt minstens 300 px. Met de focus erop doen ←/→ een stap van 16 px en Home/End de grenzen; dubbelklik zet de
  standaard (`min(34rem,46%)`) terug. Een afgebroken sleep (`pointercancel`) bewaart niets: `onAfbreek` zet de waarde van
  vóór het slepen terug.
- **De bediening van een paneel** (besluit gebruiker 23 nov 2026, eenduidig). **Regel voor wie een paneel toevoegt: geef
  het een `PaneelKop` en zet het in de werkplek; bouw geen eigen knop om te vergroten, in te klappen of te sluiten, en geen
  knop naar een pagina.** Het paneel zegt wat het is; de plek bepaalt de knoppen.
  - `lib/paneelBediening.ts` is de bron: de tabel `HANDELINGEN` (handeling → label, titel, icoon), `knoppenVoor(plek)`
    (de knoppen in vaste volgorde per plek: `paneel`, `vergroot`, `ingeklapt`, `sheet`, `sheet-vergroot`, `rondleiding`,
    `pagina`) en de stand van het zijpaneel (`Weergave`: normaal, vergroot of ingeklapt, met `volgende`).
  - `components/ui/Paneel.tsx`: de ene context (`PaneelContext`, `usePaneel()`: plek, vergroten, inklappen, sluiten, het
    gesprek, de tabs op een telefoon) en de ene knop (`PaneelKnop`). Zonder provider is de plek `pagina`: geen bediening.
  - Het zijpaneel en de sheet vullen de context; `PaneelKop` tekent de knoppen, de strook van een ingeklapt paneel ook.
  - Eén knop per handeling, één ✕ (in de kop, niet ook op de tabs), één weg naar groot. `app/paneelBediening.test.ts`
    wordt rood bij een eigen label, icoon of knop voor een handeling, of bij een tweede weg.
- ***Inklappen*** maakt er een strook van 40 px van (`data-paneel-ingeklapt`), met dezelfde knoppen; de inhoud blijft
  gemount. Iets anders openen (`sleutel`) klapt hem weer uit, want een klik op een ingang moet zichtbaar iets doen.
- ***Vergroten*** is de volle weergave, binnen de werkplek: het paneel over het gesprek, met dezelfde kop; *Verkleinen*
  op dezelfde plek en Escape zetten het terug. Op een telefoon is het de sheet over het hele scherm. De pagina (*Openen
  als pagina* in ⋯) is een link om te delen, geen tweede knop. De graaf heeft geen eigen *Vergroten*: hij leest of het
  paneel groot is (`isVergroot(usePaneel().plek)`), en op de graaf claimt het venster Escape (`claimEscape`), zodat de
  volgorde lagen → selectie → verkleinen → verbergen blijft.
- **Per browser bewaard** (`lib/opslag.ts`, in try/catch, na het mounten): `lex.paneel.breedte`, en de stand
  (`lex.paneel.weergave`), die alleen telt bij een herstelde inhoud (`hersteld`, de tabs per gesprek).
- In de rondleiding is het paneel `vast`: altijd uitgeklapt, niets bewaard. Browserregressie: `scripts/test-zijpaneel.mjs`.

**De tabs** (het bronvenster, PR 3b; rekenkern `lib/paneelTabs.ts`, tabrij `TabRij` in `components/ui/Tabs`).
- **Eén paneel, veel tabs.** De slots in `WerkplekClient` (`ctx`, `nodeDoel` met zijn tab, extra doelen, graaf en reeks, en
  `wgArtefact`) zijn de actieve tab; `tabStand` is de lijst ernaast. Elke wijziging van de slots werkt de lijst bij
  (`openTab`, in de render bijgesteld). Wisselen laadt een tab in de slots (`laad`), altijd via `wisselPaneel`, dus met de
  bewaker. Een inactieve tab is een beschrijving, geen gemount paneel: de wettekst staat er bij terugkomen meteen
  (`lib/useBron.ts`), een annotatie laadt opnieuw.
- **Leestabs kunnen er meer zijn** (een bepaling, een element, de bronnen, een overzicht; de sleutel is `contextSleutelVan`).
  **Een bepaling is één tab, of je haar leest of annoteert** (ontdubbelen PR 2, besluit gebruiker 10 nov 2026): de
  annotatie is een laag op de tab van die bepaling, met dezelfde sleutel (`bepalingSleutel`). *Beoordelen* in de kop
  (rij 2, `data-beoordelen`) zet hem aan in dezelfde tab, op de weergave waar je was; een ingang naar een bepaling die in
  beoordeling openstaat (`openContext`) gaat naar die tab. Er kunnen dus meer bepalingen tegelijk in beoordeling
  openstaan. Het werkgebied-artefact heeft één tab: een tweede vervangt de eerste, via de bewaker. Hoogstens `MAX_TABS`
  (8); de oudste niet-actieve valt af.
- **Sluiten** (✕ in de kop van wat open is, de enige) gaat via `sluitPaneelTab`: de buur wordt actief.
  **Escape verbergt** en sluit geen tab (`verbergPaneel`): breed klapt het zijpaneel in (`inklapSignaal`), op een telefoon
  gaat de sheet weg (via de bewaker, want de inhoud wordt ontkoppeld), en *Paneel · n open* (`data-paneel-terug`) haalt
  hem terug. Elk paneel krijgt daarvoor `onVerberg` (de `onEscape` van zijn `Dialog`; bij de annotatie de laatste laag van
  Escape, `onEscapeEinde`). *Vraag Lex* en een gekozen onderwerp verbergen op een telefoon de sheet in plaats van te sluiten.
- **De tabrij** staat alleen bij twee of meer open items (`tabRij` in `WerkplekClient`): breed boven de inhoud van het
  zijpaneel, op een telefoon boven de kop van de sheet (`usePaneel().tabs` in `PaneelKop`). Met één item is de kop
  genoeg. Een tab heeft geen eigen ✕: ✕ in de kop sluit de actieve tab. De tooltip noemt het volle label en waar de tab geopend werd (`tabLabel`, `volgendeVanuit`: "het
  gesprek", "een antwoord", "Bronnen in de chatkop", "het paneel").
- **Per gesprek bewaard** (`lex.paneel.tabs.<gesprek>`, `bewaarVorm`/`leesBewaard`, streng): alleen de beschrijvingen,
  zonder de kennisgraaf. Een nieuw gesprek begint leeg; er wordt pas bewaard zodra het gesprek een id heeft. Breed komt
  de actieve tab na herladen terug (met de bewaarde stand); op een telefoon staat hij klaar achter
  *Paneel · Openen*, zodat herladen niet vanzelf een sheet opent.

**Het bronvenster en de ingangen** (PR 4; `app/ingangen.test.ts`).
- **Het venster van een bepaling** is `components/wettekst/BronVenster`, in vaste blokken onder de herkomstkop:
  - de stand;
  - de wettekst;
  - de markeringen, met *Beoordelen in de annotatie*;
  - *Over deze bepaling* (`BepalingFeiten`: plek, geldigheid, verwijzingen, tellingen, definieert). Een verwijzing opent
    als eigen tab.

  Het venster heeft twee weergaven, **Tekst | Graaf** (`WeergaveBalk` in de balk van de kop, dezelfde `TabRij` als de tabs
  van het paneel, `aria-selected`; ontdubbelen PR 1). De graaf is een weergave van het venster, geen eigen paneel en geen
  knop in de kop: `components/wettekst/BronGraaf` (`useBronGraaf` + `BronGraaf`) tekent hem, ook onder de annotatie. Zonder
  samenhang van een antwoord toont hij de ketting van de bepaling zelf ("Deze bepaling"); met (`ContextDoel.samenhang`,
  niet in de tabsleutel, bewaard zonder kennisgraaf) wat het antwoord noemt. *Bekijk in de tekst* gaat terug naar Tekst op
  dat segment (`data-segment`), *Open in het paneel* opent de andere bepaling als eigen tab op Graaf. Escape pelt op de
  graaf eerst lagen, keuze en vergroten af (`escape`), dan verbergt het paneel.
- **Eén ingang per plek** (`useOpenBron` in `ContextPaneel.tsx` is de enige opener; geen andere plek leest
  `ContextPaneelContext`):
  - **onder een antwoord per bepaling één kaart** (ontdubbelen PR 3; `PaneelChip`/`BepalingChips`, `kaartenVan` in
    `lib/bronnen.ts`): bij een sjabloon de bepalingen die het draagt, bij vrije tekst de bepalingen die de tekst
    éénduidig noemt (geen kaart voor een gok). Bij meer dan drie (`MAX_BEPALINGCHIPS`) staat er één kaart met de telling
    ("6 bepalingen", `data-bepaling-lijst`), die de bepalingen als lijst in het paneel opent (`ContextDoel` soort
    `bepalingen`, zoals *Bronnen* in de chatkop; melding gebruiker 10 nov 2026: de telling opende er één). Eén tab per lijst,
    dus een tweede klik opent geen tweede; per regeling een kop, een rij opent de bepaling als eigen tab met "Dit antwoord"
    op Graaf, en de tab Graaf van de lijst toont ze samen. De lijst en de bronnen van het werkgebied delen `BronRijen`.
    Er is geen tweede kaart voor de graaf: die is de tab Graaf van het venster,
    met "Dit antwoord" – elke ingang in het bericht (kaart, vindplaats, citatie) neemt de samenhang van het bericht mee
    (`BerichtSamenhangContext` in `ThreadRij`). De bronnenlijst toont alleen wat geen kaart heeft (`zonderKaarten`):
    regelingen, connectorstukken, externe bronnen. Een overzicht heeft zijn kaartje, en de overzichttab heeft zelf
    Tekst | Graaf (de hele kennisgraaf met de nadruk op het overzicht); een artikel uit die graaf opent als eigen tab;
  - de citatiekaart heeft *Openen*, zonder eigen graafknop;
  - in de bronnenlijst opent een bepaling als tab (`Vindplaats kort`; met Ctrl/⌘ de bron zelf);
  - in het overzicht en in de bronselectie naast het gesprek opent een bepaling als tab (`GroepRij onOpen`, via
    `useOpenBron`) in plaats van een eigen uitklap met de wettekst. Buiten de werkplek blijft de rij een link
    naar de bronpagina.
- **Een stuk uit een bronconnector** (PR 6, ADR-013; `app/connectorTekst.test.ts`) opent als tab (`ContextDoel` soort
  `stuk`: brontype en id, met `gelezen` en `voorbeeld` uit het antwoord). Niets in `components/` kent een connector bij naam.
  - De BFF `app/api/bronnen/[connector]/[id]` leidt door naar graph-qa `GET /v1/bronnen/{connector}/stukken/{id}`, en
    stuurt `offset` en `tabel` mee. De rekenkern staat in `lib/bronStuk.ts`, de stand per sessie in `lib/useStuk.ts`.
  - De kop komt uit de beschrijving van de connector en de metadata (`stukHerkomst`): het label, en daaronder groep ·
    soort · datum · vindplaats. `HerkomstRegel` noemt de host van de link.
  - `components/wettekst/StukVenster` heeft deze blokken:
    - stand (`stukMeldingen`: een andere versie dan Lex las, de bewaarde versie, alleen een PDF);
    - inhoud;
    - tekst per deel, met *Volgende deel laden*;
    - gegevens (`stukGegevens`, in de volgorde van de beschrijving);
    - verwijzingen uit de voetnoten (een stuk van dezelfde bron opent als tab).

    Is de bron niet te bereiken, dan toont het venster wat Lex las.
  - `components/wettekst/ConnectorTekst` tekent de rijsoorten van het contract (alinea, voetnoot, tabel met `cellen`), in
    het antwoordblok `extern` en in het venster. Wat Lex citeerde staat gemarkeerd (`data-geciteerd`).
  - In het antwoord opent het label van een stuk (in `extern` en `stukken`) de tab via `StukVindplaats`; met Ctrl/⌘ gaat
    het naar de bron. Een stuk dat alleen een PDF is, blijft een link naar de bron.
  - **Bij welke tekst een stuk hoort** (review ADR-013, 10 nov 2026). Een uitspraak bij een eerdere versie van het
    artikel heeft een geel label in de lijst ("eerdere tekst", "niet op de peildatum") en de periode in de metaregel
    (`tekstPeriode`). In het blok `extern` en in het venster staat dezelfde melding. De zinnen komen uit
    `tekstBijMeldingen` in `lib/herkomst.ts`, een eigen zin elders faalt in `app/herkomst.test.ts`. Het venster krijgt de
    stand van de lijst mee (`ContextDoel.tekst`, buiten de tabsleutel); vanuit een ander blok weet het hem niet en zegt
    het niets.
  - Browserregressie: `scripts/test-bronvenster-stuk.mjs`.
- **De bronpagina is het bronvenster als pagina** (PR 5): `BronPagina` zet `BronVenster variant="pagina"` (tekst groot,
  markeringen als rijen naar hun pagina) onder de `PaginaKop` met de herkomstregel en de meldingen over de stand
  (`useBronHerkomst`, ook de peildatum met `?werkgebied=`); de zijkolom houdt Werkgebieden en Herleidbaarheid. ↗ in het
  paneel opent deze pagina. Geen eigen tekstkaart meer (`app/wettekst.test.ts`).

**Tekst en lijst** (`components/ui/TekstEnLijst`, melding gebruiker 23 nov 2026). Wettekst en reviewlijst hebben **elk
een eigen scroll**, zodat de tekst niet uit beeld loopt als je verderop in de lijst bent. **Regel: een tekst met een lijst
die erover gaat, zet je in `TekstEnLijst`; bouw geen eigen kolommen of eigen hoogtes.**
- **Smal onder elkaar** (de tekst bovenin, hoogstens 45%), **breed genoeg naast elkaar**: links de tekst over de volle
  hoogte, rechts de lijst. "Breed genoeg" is een **containerquery** op het blok zelf (48rem, `TWEE_KOLOMMEN` in `lib/tekstEnLijst.ts`, de
  CSS in `app/globals.css`), niet de schermbreedte of de stand van het paneel: een vergroot paneel, een breed gesleept
  paneel en de pagina krijgen twee kolommen, een paneel naast het gesprek niet. Tailwind 3 heeft geen containerquery's
  zonder plugin; daarom gewone CSS.
- **Te verslepen** (de ene `Scheiding`, ook met de pijltjes; dubbelklik zet 57% terug), tussen 35% en 75%, per browser
  bewaard (`lex.tekstEnLijst.aandeel`). Alleen naast elkaar: onder elkaar is er niets te verdelen.
- **Compacter op breed**: minder lucht in en tussen de kaartjes (`data-review-kaart`, `data-kaart-citaat`,
  `data-kaart-meta`), niets weggelaten.
- Onder de wettekst staat ***Over deze bepaling*** (`OverDezeBepaling`, hetzelfde blok als in het bronvenster), in een
  eigen venster met een eigen scroll (`TekstEnLijst onderTekst`; melding gebruiker 17 dec 2026): de tekst en de
  informatie scrollen los van elkaar, en de verdeling ertussen sleep je (`Scheiding richting="horizontaal"`, ook met ↑ ↓;
  standaard 35%, per browser bewaard in `lex.tekstEnLijst.onder`). Een
  verwijzing opent in de werkplek als tab (`useOpenBron`), daarbuiten op de bronpagina. Niet bij een oude versie.
- **Eén principe voor twee kolommen**: `TekstEnLijst` (tekst en lijst, elk een eigen scroll) en `SplitDetail`
  (een object met een zijkolom, in de scroll van de pagina) kiezen allebei op de breedte van het blok, met één grens:
  48rem (768 px, `TWEE_KOLOMMEN`; besluit gebruiker 17 dec 2026, voor alle panelen). Begrip en
  regel tonen geen tekst plus lijst maar inhoud plus zijkolom; daarom `SplitDetail`, ook in het paneel.
- De annotatie gebruikt het overal (`ArtefactInhoud`: paneel, vergroot en `/annotaties/node`). Het bronvenster niet: dat
  stroomt mee in de scroll van het paneel, en de bronpagina heeft al een eigen tweedeling (`SplitDetail`).
- Selecteren scrolt **beide kanten** in beeld, elk in zijn eigen kolom: de markering (`WettekstBlok`, markeerlaag) en de
  kaart (`ReviewQueue`), met respect voor `prefers-reduced-motion`. Browserregressie: `scripts/test-tekst-en-lijst.mjs`.

- **De kaart is compact**; toelichting, uitleg van de review, alternatieven en opmerking vouwen open
  bij selectie. Eén begrip stuurt alles: `actief`.
- **Eén vaste volgorde** (`sorteerReview`): JAS-tabelvolgorde (`jasVolgorde`) → lid (numeriek) → plek
  in de tekst → invoervolgorde. Geen van die sleutels verandert door reviewen, zodat je je plek niet
  kwijtraakt; scherpstellen doen de filters (*alles* / *te beoordelen* / *met aandacht*). De positie
  per element komt uit dezelfde `vindPositie` als de markeringen in de tekst, dus lijst en tekst
  spreken elkaar nooit tegen.
- **Zwevende markeringen worden benoemd.** Is een fragment niet meer in de tekst te vinden
  (`vindPositie` → `-1`), dan staat dat op de kaart en in de teller.
- **Geen sneltoetsen** (besluit gebruiker 26 okt 2026): geen letters, geen `[`/`]`, geen hint. Een kaart
  kies je met een klik; beoordelen gaat met de knoppen. Alleen Escape pelt de lagen af (selectie →
  bedieningsrij → gekozen element → sluiten), en niet vanuit de chat ernaast. Na *Akkoord* springt de
  selectie naar het volgende dat aandacht vraagt (`onAkkoord`).
- **Volgorde en open bedieningsrij leven in `ArtefactInhoud`**, niet in de lijst: er staat nooit op twee
  kaarten tegelijk een rij open.

### De reviewkaart

- **Geen badge is een gewoon voorstel.** De annotatieketen zet `aandacht` alleen als er iets te
  zeggen valt: **groen = "Nagekeken door Lex"** (een twijfelgeval dat de gerichte review besliste),
  **geel = "Keuze voor jou"** (twijfel die de reviewer niet besliste). De UI kent ook **rood =
  "Waarschijnlijk fout"**, maar de keten zet dat niet: de resolver in graph-qa geeft alleen groen of
  geel. Het veld `review_uitleg` draagt de uitleg van de review en staat uitgeklapt als "Review: …".
- **Een markering is een rij** (vraag gebruiker 17 dec 2026, zoals het tabblad Markeringen van de begrippen): de lijst
  is `GROEP_LIJST` met per markering een `GroepRij` die openklapt. Dicht staan het citaat (afgekapt; een langer citaat
  staat open voluit in `PassageCitaat`), de herkomst met tijd en lid, en de labels: de klasse (`KlasseLabel`, of geel
  *Geen klasse*), de aandacht, *gedegradeerd*, *niet in de tekst* en het oordeel. Open staan de klasse als knop
  (het palet), de toelichting, *Waarom?*, de alternatieven en grenzen, de relaties, *Vraag Lex*, en onderaan de
  beslissing als twee gelijke helften (`KnopHelften`): *Akkoord* (`BeslisKnop`, een tweede klik beslist) en *Verwerpen*
  of *Wissen* die rood kleurt, zoals *Openen* · *Verwijderen* op een overzichtskaart; een beoordeelde rij toont *Heropenen*. Een rij openen is de
  markering kiezen (`onKies`), dus de tekst ernaast licht dezelfde markering uit.
- **Een afleidingsregel zegt wat zij afleidt** (besluit gebruiker 18 dec 2026): open staat onder de toelichting
  *Leidt af* (`InlineVeld`, de wijziging `afleidt`; op slot als tekst, leeg *Nog niet benoemd.*). Ligt de markering binnen
  een andere afleidingsregel met dezelfde uitvoer (`omvattendMetZelfdeUitvoer` in `lib/afleiding.ts`, de spiegel van
  api `regelskelet.omvattend_met_zelfde_uitvoer`), dan staat er een gele `Melding`: één regel per uitvoer. Met een
  andere uitvoer mag de nesting ("gelijke termijnen" leidt het termijnbedrag af binnen "zoveel gelijke termijnen als …",
  het aantal).
- **De aandacht is een label met tekst** (`StatusLabel`), geen gekleurde rand of tint (17 dec 2026).
- **Het lidnummer staat alleen op de kaart als het document meer dan één lid beslaat** (`toonLid`,
  afgeleid van `doc.lid`, niet van de elementen – anders verschijnt en verdwijnt het tijdens het
  reviewen).
- **Waarom?** (`components/annotaties/WaaromUitklap.tsx`, logica in `lib/waarom.ts`) toont het
  herkomstspoor van het element (`trace`): wie besliste, het bewijs, twijfel, resolutie, controles
  en het subtype, met de ruwe modelvraag onder *Technisch detail*. Codes worden leesbare namen via
  `GET verklaringen` (`lib/verklaringen.ts`, één keer per pagina); het id staat in de tooltip, en een
  onbekende code verschijnt als zichzelf. Dezelfde uitklap staat in de graafinspector bij een
  markering; ligt die buiten de weergave van het paneel, dan haalt hij het element pas bij openklappen
  op (`haalElement`). Onder *Technisch detail* staan, pas bij openklappen opgehaald
  (`haalElementGraaf` → `GET elementen/{id}/graaf`), de graafcontrole van de laag
  (`graafStatusTekst`: alleen een afwijking vraagt aandacht) en de RDF van de markering. Een kandidaat zonder zinsontleding krijgt de badge *gedegradeerd*. De
  alternatief-chips dragen de twijfelreden uit het spoor als tooltip. `api/tests/test_verklaringen_frontend_drift.py`
  bewaakt dat de secties die de werkplek leest bestaan.
- **Andere grens**: onder de alternatieven staan de grensopties van de keten als chips
  (`grensOpties` in `lib/annotatieNodeAdapter.ts`: tekst uit de bron, zonder de huidige grens en
  zonder dubbelen). Een klik stuurt `{type: "grens", wijziging: {optie}}`; het anker rekent de api.
- **Geen lifecycle-jargon in beeld**: "voorstel van Lex" / "door jou aangepast" / "door jou
  gemarkeerd" + tijd. Het volledige spoor staat in het auditlog.
- **Relaties** (ADR-011, stap 4A; `components/annotaties/Relaties.tsx`, rekenkern in `lib/annotatieNodeAdapter.ts` en
  `dragerRevisies` in `lib/annotatieNode.ts`). De uitgeklapte kaart draagt het blok *Relaties* (`elementExtra` van
  `ArtefactInhoud`): een lijst, gelezen vanaf dit element (de inverse als het element `naar` is), een veranderde relatie
  bovenaan met "Een eindpunt is veranderd …", herkomst en oordeel als bij een element. *Akkoord* (`BeslisKnop`) of *Klopt
  nog* bij een veranderde beoordeelde en *Afwijzen* met een optionele reden als gelijke delen in één rij (`KnopHelften`), *Heropenen*, en wissen alleen van een eigen
  relatie (de userid uit de sessie), in dezelfde rij en niet rechtsboven; passen ze niet naast elkaar, dan vallen ze
  onder elkaar (melding gebruiker 17 dec 2026). Een begriprelatie (`BegripRelaties`) heeft *Verwijderen* zo ook in de rij. *Verbind met…* kiest uit wat in beeld is (markeringen en impliciete partijen, geen
  zoekvenster) en biedt de typen uit `typenTussen` in beide richtingen, met de zin die zegt wat van en wat naar is; een plek
  alleen bij `invoer`/`operand`. *Impliciete partijen* staat bij de bepaling (`extra`): label en verplichte toelichting.
  `verwachte_revisies` is die van de dragerlaag; ligt die niet in beeld, dan volgt een 412 en leest het paneel opnieuw.
  Bulk (*Akkoord met de groene*) neemt relaties niet mee: `beslis_laag` kent alleen elementen. Browserregressie in
  `scripts/test-annotatie-nodes.mjs`.

### Reviewen zonder formulier

Elk veld schrijft zichzelf weg. Bij een edit stuurt de client géén `review_reason`: de beslissing
legt de correctie zelf vast (`wijziging` en de oude waarden in `voor`), en vragen wat je zojuist deed
is dubbelop. Bij **verwerpen** blijft de reden een vraag aan de jurist; die staat in geen correctie.

- **Klasse** = de badge zelf; klikken opent het palet, een klasse kiezen ís de wijziging.
- **Toelichting** is een inline veld (Enter/blur bewaart, Escape annuleert). Een gevulde toelichting
  leegmaken vraagt een tweede klik: één misklik, en er is geen undo.
- **Bevestigen doet de knop zelf.** Onomkeerbare handelingen vragen een tweede klik op dezelfde plek
  (`components/ui/BevestigKnop.tsx`), nooit `window.confirm`: een systeemvenster is niet te stylen,
  niet te testen en soms geblokkeerd. Scherp gezet ontwapent de knop vanzelf (4 s, blur of Escape).
  De vlag "nog gemount" zet hij bij elke mount opnieuw: onder StrictMode (dev) bleef een knop die na een
  mislukte handeling blijft staan anders op `Bezig…` hangen.
- **× betekent verwerpen of wissen**, met twee uitkomsten: een agent-voorstel klapt de redenen-chips uit (één
  klik = verworpen, terug te draaien met *Heropenen*); een eigen markering wordt "Wissen?" en is na de
  tweede klik weg (`DELETE`). Een agent-voorstel verwijder je niet maar verwerp je, zodat het
  auditspoor laat zien dát er een voorstel was.
- **Een oordeel vergrendelt de kaart.** Bij `human_approved`/`rejected` (`slotVan`; een ander
  begrip dan `isBeslist`, dat de filters en de telling stuurt) zijn klasse en toelichting alleen-lezen
  en zijn *Akkoord*, het kruisje, de alternatieven en de kanttekening-acties weg; **Heropenen**
  (`type: "heropen"`) zet het element terug in de review. Zonder vergrendeling zouden badge en
  toelichting na een akkoord stil een `edit` wegschrijven. Een **opmerking** mag wél op een vergrendeld
  element; `edited` vergrendelt niet (anders wringt er een heropening tussen klasse en toelichting);
  een **eigen markering** vergrendelt niet, want die is `human_approved` bij het aanmaken.
- **Verworpen markeringen tellen niet als "inmiddels gemarkeerd"** (`alGemarkeerd` in
  `lib/annotatie.ts`, voor de ongedekte zinsdelen uit de dekking), net zoals de markeerlaag
  verworpen markeringen niet oplicht.
- **Fragment inkorten/uitbreiden**: klik de markering aan en selecteer opnieuw. Overlapt de selectie
  de actieve markering (`overlaptSelectie` + `vindPositie`), dan biedt `SelectiePopover` bovenaan
  *Fragment aanpassen* aan, mét een nieuw anker. Geen overlap = een nieuwe markering. Bewust een klik:
  een selectie die je maakte om te lezen mag nooit stil een annotatie wijzigen.

**De dekking is het vangnet voor wat ontbreekt.** graph-qa meet per bronnode welke detectiedimensies
draaiden en welke zinsdelen geen enkele kandidaat opleverden; de api geeft dat mee in de weergave
(`dekking.structureel`). Een meting, geen gok en geen recall.
- `ongedektVanNode` (`lib/annotatieNodeAdapter.ts`) vertaalt de zinsdelen naar de samengestelde bron
  en laat een deel weg als de tekst daar niet letterlijk staat; `nogOngedekt` haalt weg wat een
  actueel, niet-verworpen element al raakt.
- De markeerlaag onderstreept ze gestippeld (standaard aan, *Verbergen* in de balk erboven).
  `segmentenVanBlok` knipt erop, de actieve markering gaat voor, en de segmenten blijven samen
  exact de regel. Een klik op een onderstreept zinsdeel opent dezelfde `SelectiePopover` met het
  hele deel: zelf markeren zonder de grenzen te trekken.
- `DekkingOverzicht` in de `extra`-haak toont per bronnode hoeveel dimensies volledig draaiden en
  welke niet, en per dimensie wat er gevonden werd (`aangetroffen`, `gevondenTekst` in
  `lib/dekking.ts`). Een oudere meting zonder telling toont geen regel: onbekend is geen 0. Ook het
  aantal zinsdelen dat alleen als geheel geraakt werd (`alleen_als_geheel`, bv. alleen de hele
  normzin) staat erbij: in `ongedekt` telt zo'n zin als geraakt.

### Zelf annoteren (tekstselectie)

De jurist selecteert tekst in de markeerlaag (`WettekstBlok` via `AnnotatieTekst`) en markeert die zelf. Eigen markeringen gaan via
`POST elementen` (`NodeAnnotatiePaneel.eigenMarkering`; niet de batch, dat is de uitkomst van een
agent-ronde) en zijn meteen `human_approved`.

- **Een selectie eindigt niet altijd met een muisklik.** Naast `onMouseUp` luistert de markeerlaag
  op documentniveau naar `keyup` (Shift+pijltjes, WCAG 2.1.1) en `touchend` (selectiegrepen op een
  aanraakscherm). `ArtefactInhoud.sluitSelectie` ruimt de DOM-selectie op bij het sluiten van de
  popover, anders klapt die bij de volgende tik weer open.
- **De rekenkern staat in `lib/selectie.ts`**; het component doet alleen de `TreeWalker`-wandeling
  (`offsetVanGrens`) en geeft knooplengtes door aan `offsetInBlok`.
- **Elk segment is een blok, en elk blok draagt `data-offset`** (zijn begin in de samengestelde bron, `SegmentPlek`).
  `offsetVanGrens` telt alleen binnen het blok vanaf die startpositie, zonder het nummer (`data-buiten-tekst`), zodat de
  weergave (inspringing, nummer) los staat van de offsets. **Haal `data-offset` niet weg** en zet geen tekst naast de
  segmenten – dan landt elke markering stil op de verkeerde tekst. `test-annotatie-nodes` toetst de ankers (ook emoji en
  over twee leden).
- **Een markering wordt op de blokgrens geknipt** (`segmentenVanBlok`): een `<mark>` kan niet over
  twee blokken, dus het worden twee `<mark>`s met dezelfde klasse en hetzelfde id, optisch verbonden
  door `box-decoration-clone`.
- **De structuur komt uit de graaf** (ontdubbelen PR 4): de inspringing volgt `parent_iri` van de segmenten (`diepteVan`
  in `WettekstBlok`), net als bij lezen; een los onderdeel staat op de marge, zonder lege lidregel erboven. De
  samengestelde bron (`leden_teksten`, `lib/annotatieNodeAdapter.ts`) bestaat nog voor de posities en de reviewlijst;
  `blokkenVan` (`lib/wetstructuur.ts`) wordt in geen component meer gebruikt.
- **De brontekst is een lijst `LidRegel`, geen lijst strings** (`regelsVan`/`bronVan` in
  `lib/annotatie.ts`). Het lidnummer reist mee omdat het **niet uit de volgorde af te leiden** is: bij
  een op één lid afgebakend document is index 0 bijvoorbeeld lid 3, en ingevoegde leden heten 2a.
  `lidUitOffset` leest het daarom uit de regel.
- **Elk element draagt een `anker`**: exacte offsets + quote-met-context + een hash van de bron.
  `markeringVan`/`laagVan` gebruiken die in drie stappen (offsets → context → eerste voorkomen), zodat twee
  identieke fragmenten uit elkaar blijven en een markering een herimport overleeft. `vindplaats` is
  de mensleesbare bronaanduiding; daar horen geen offsets in.
- **De tekst toont alle markeringen in banen** (optie B, 18 nov 2026; dit vervangt "hoogstens één markering"): een korte
  markering houdt haar vlak, een die andere omvat ligt als streep eronder, dus niets valt weg. De gekozen markering krijgt
  een ring; *Alles gelijk tonen* heft dat op, en een verse eigen markering wordt meteen gekozen. Een klik op een stuk met
  alleen banen kiest de binnenste; met het toetsenbord kies je in de reviewlijst. De bevriezingsregel (mens wint) leeft
  server-side.

### Het werkgebied exporteren

De enige export in de werkplek (besluit gebruiker 9 dec 2026): het **rapport van het werkgebied als PDF of als JSON**
(`WERKGEBIED_EXPORT_FORMATEN`), onder *Exporteren* in het menu ⋯ van `ProjectKop` (`exporteerWerkgebied`, `GET …/export`). Het komt uit één document in de api (`api/app/werkgebied_rapport.py`,
ADR-009). In het rapport staat alleen wat een jurist beoordeelde (WA TRM H1, 8 nov 2026; `inhoud=beoordeeld`). De keuze
voor de voorstellen van Lex is weg (9 dec 2026: één PDF); de api kent `inhoud=alles` nog. Het rapport gaat over de stand van nu.
De route krijgt een ruime timeout, want hij leest de bronbomen. De andere exportroutes van de api (annotatie, begrippen,
open punten, validatiegevallen, herleiding, het diagram) blijven bestaan, maar de werkplek biedt ze niet aan.

## De samenhangsgraaf (sigma.js)

Het venster van een bepaling (lezen én annoteren) en van een overzicht heeft naast *Tekst* een tab **Graaf**
(`components/wettekst/BronGraaf.tsx` om `components/graaf/Graaf.tsx`); de kaart van een bepaling onder een antwoord opent
het venster, en daar staat de graaf (ontdubbelen PR 1–3). Een
2D-graaf op **sigma.js v4 + graphology**: WebGL 2 (ook de labels), gebouwd om de hele kennisgraaf (~6.500
knopen, ~10.000 lijnen) vloeiend te tekenen. De overstap van v3 (okt 2026) raakte alleen `GraafTekenaar`.

**Lagen met één taak** – houd ze gescheiden:

```
api /samenhang, /samenhang/meer, /graaf ─► lib/graaf/model ─► layout (worker + cache) ─► weergave (puur) ─► GraafTekenaar (sigma)
                                                                       UI-schil: Graaf.tsx + useGraafStand ┘
```

- **`lib/graaf/model.ts`** – één graphology-graaf uit wat de api levert (alle endpoints hebben dezelfde
  `Knoop`/`Relatie`-vorm), pure data met `naam`/`kort` ("Artikel 9 · lid 2" / "Lid 2"). Gesorteerd, dus
  volgorde-onafhankelijk; een knoop is pas rand als hij dat in élk antwoord is.
- **`lib/graaf/layout.ts`** – deterministisch, twee lagen. *De wettekst*: een radiale boom per regeling
  als start, dan ForceAtlas2 met **alleen de opbouw (`bevat`) als veer** en een `adjustSizes`-fase tegen
  overlap; elke regeling wordt een eigen gebied met haar hoofdstukken erin. **Verwijzingen trekken
  niet** (3.500 verwijzingen trokken alles tot één kluwen) – behalve aan een randbepaling, die anders
  wegdrijft. *De annotaties* worden afgeleid (`plaatsAnnotaties`): een markering bij haar anker op een
  plek uit haar eigen id, de JAS-klassen in tabelvolgorde op een ring net buiten de kaart. Een
  beoordeling verschuift dus niets en vraagt geen nieuwe layout. Geen `graphology-layout-noverlap`:
  die gebruikt `Math.random`. Verhoog `LAYOUT_VERSIE` bij elke wijziging die de uitkomst verandert.
  **Per regeling** (`verdeel`): elke boom is een eigen deel (een randbepaling bij de boom van haar eerste
  buur), gelegd met Barnes-Hut vanaf 300 knopen (`inferSettings` doet dat pas vanaf 2.000, daaronder is
  het kwadratisch) en daarna samen gepakt (`zetSamen`: de grootste in het midden, de rest in ringen). Als
  één simulatie kostte de hele kennisgraaf (~51.000 knopen) ruim een minuut. `berekenLayout` doet het in
  één proces en geeft hetzelfde als de rekenaar.
- **`lib/graaf/rekenaar.ts` + `layout.worker.ts`** – `layoutVoor(model, {vast})`: per deel uit de cache,
  of in een paar Web Workers naast elkaar (hoogstens vier, één kern vrij), het duurste deel eerst, met
  gewogen voortgang. Met `vast` (bijladen, annotatiewijziging) blijft een deel dat er lag liggen, worden
  in een deel alleen nieuwe knopen geplaatst en komt een nieuwe regeling naast de kaart; zonder nieuwe
  wettekst wordt er niets gerekend. De worker vraagt `worker-src 'self'` in de CSP
  (`lib/csp.ts`), anders blokkeert `'strict-dynamic'` hem. Turbopack bundelt hem via
  `new Worker(new URL("./layout.worker.ts", import.meta.url))` – houd die vorm letterlijk.
- **`lib/graaf/cache.ts`** – posities per deel in IndexedDB onder een SHA-256 van de structuur van dat
  deel (een herimport van één regeling rekent alleen die regeling); elke toegang in try/catch, zonder
  opslag wordt er gewoon gerekend.
- **`lib/graaf/weergave.ts`** – **het enige selectiemodel**, puur en getest:
  - *zichtbaar* = lagen (*Leden en onderdelen*, *Verwijzingen*, *Annotaties*) + markeringsfilter. **Een
    klik in de graaf verandert nooit wat zichtbaar is.** Wie via zoeken of de inspector een verborgen
    knoop kiest, krijgt de nodige laag aan (`lagenVoor`) – de zoeklijst zegt "laag staat uit".
  - *nadruk* = de keuze met haar buren > de focus > alles. De rest is gedimd (`GEDIMD`: zichtbaar als
    kaart, zonder eigen label). **Er is geen beginkeuze: het begin is de focus**, in beide bereiken, en
    een klik op de achtergrond of Escape heft de keuze op en brengt dat begin terug. De keuze en (tot
    30) buren hebben voorrang op een label (`vastLabel`).
  - de focus (`focusVan`): de doelen, alles eronder, de markeringen daarop met hun klasse, en bij een
    bepaling ook haar verwijzingen (één stap, in- en uitgaand) – bij een hoofdstuk niet, dat zijn er
    honderden.
  - lijnen naar een JAS-klasse alleen bij een gekozen markering of klasse.
  - **relaties tussen markeringen** (ADR-011, lijnsoort `jas_relatie`, knoopsoort `impliciet`): de laag
    *Relaties* staat standaard uit, en dan staan relaties alleen binnen de nadruk (rond de keuze, in de focus), met
    de impliciete partijen rond de keuze – de ene plek waar een keuze iets in beeld brengt. Gericht, geel bij een
    voorstel of een veranderde relatie, neutraal (`RELATIEKLEUR`) als beoordeeld, afgewezen niet (`relatieStijl`).
    Een impliciete partij is een holle knoop (wit, omtrek in haar klasse; WebGL kent geen stippelrand). **Diagrammodus**
    (deelactiviteit 2c): is de keuze een markering van een `CENTRALE_KLASSEN`, dan is de nadruk de buurt over
    relaties tot `DIAGRAM_DIEPTE` 2 (`diagramBuurt`). Relaties trekken niet in de layout; een impliciete partij staat
    bij het zwaartepunt van haar relaties (`plaatsAnnotaties`), dus `LAYOUT_VERSIE` bleef gelijk.
- **`lib/graaf/labels.ts`** – **welke knopen een label krijgen**: nooit twee over elkaar, en meer detail
  naarmate je inzoomt. Sigma's eigen labelraster toetst de breedte van een label niet en zet
  `labelVisibility: "visible"` ongetoetst bovenop; daarom staat het op nul (`labelDensity: 0`) en kiest
  `kiesLabels` per camerastand: gulzig op prioriteit (keuze > nadruk > gewoon > gedimd, dan de soort), een
  label alleen als zijn rechthoek vrij ligt én helemaal in beeld past; wat vorig beeld stond wint bij
  gelijke prioriteit (geen geflikker). De zwevende bediening telt als bezet. Detailniveau per soort
  (`LABEL_VANAF`, `magLabel`) op een *effectieve* zoom die de grootte van de kaart meeweegt: uitgezoomd
  alleen regelingen, hoofdstukken en klassen, dan artikelen, leden, en ten slotte onderdelen en
  markeringen. Gedimde knopen dingen mee met een grijs oriëntatielabel (`GEDIMD_LABEL`). Uitgezoomd
  zijn onderdelen en markeringen kleiner (`detailFactor`).
- **`lib/graaf/spans.ts`** – de wettekst van een bronknoop met de markeringen erin, voor de inspector:
  alleen op hun **ankers** (codepoints, met dezelfde `bron_hash`), nooit via tekstzoeken; bij overlap
  de kortste bovenop; verworpen en verouderde markeringen niet.
- **`lib/graaf/bediening.ts`** – zoeken (over het hele model, diakritiek-ongevoelig, natuurlijk op
  nummer), relatiegroepen, de ene `hoofdactie` (`tekst` / `wissel` / `laden` / niets), `paneelDoel` en de
  telling in gewone woorden. **`lib/graaf/stijl.ts`** – het palet; WebGL kent geen CSS-variabelen, dus
  concrete kleuren, afgestemd op de tokens.
- **`components/graaf/GraafTekenaar.tsx`** – de **enige plek die sigma kent**: tekent het model op zijn
  posities, vraagt per knoop/lijn het beeld op bij `weergave.ts` en meldt klik/achtergrond terug. Eén
  knoopvorm (cirkel + `layerBorder` van `@sigma/node-border`): omtrek = randbepaling of laag Dekking; een
  verwijzing krijgt `head: "arrow"`. Lui geladen (`next/dynamic`).
  **Het beeld staat in de attributen van de tekengraaf, niet in een reducer** (`schrijfBeeld`, bij elke
  nieuwe context en bij een zoomdrempel van `detailFactor`): de styles lezen alleen attributen en
  knoopstatus. Een reducer laat sigma 4 bij elke hover en elk begin of einde van een gebaar álle knopen
  en lijnen opnieuw doorrekenen. **De labelkeuze is een eigen knoopstatus `label`**: `kiesLabels` draait
  op elke camera-`updated` en zet alleen het verschil met `setNodesState`, dus sigma ververst alleen die
  knopen. `schrijfBeeld` houdt per knoop bij wat de keuze nodig heeft (`labelInfo`).
  **Het font staat per label** (`labelFont`, met het gewicht in de string): sigma zet anders
  "sans-serif" en negeert het font van de primitives. Sigma tekent elke letter één keer in een
  SDF-atlas, dus de tekenaar wacht (hoogstens 1 s) tot het labelfont geladen is; anders blijft het
  reservefont voorgoed staan. SDF-tekst oogt zwaarder, vandaar gewicht 400.
  Valkuilen die hier verder opgelost zijn: een `ResizeObserver` doet `resize` én `refresh`; bij unmount
  wordt het **doel** van een lopende camerabeweging bewaard, niet de tussenstand (anders staat het
  vergrote beeld halverwege een vlucht); geen WebGL 2 of contextverlies → `onFout`. Een klik of hover
  op een label telt als op zijn knoop (`nodeLabelEvents: "extend"`).
  Inpassen op één knoop zoomt niet dieper dan de kaart vraagt (`minRatio`), zodat de buurt in beeld
  blijft.
  **Een klik herkent de tekenaar zelf** (`downNode`/`downStage` → `upNode`/`upStage`, hoogstens 5 px
  bewogen, zelfde knoop of achtergrond): sigma's `clickNode`/`clickStage` laten een klik alleen door
  bij minder dan 3 muisbewegingen – een telling, geen afstand – en met een trackpad of snelle muis
  deed klikken dan niets. Een dubbelklik zoomt nog steeds (sigma), en telt daarnaast als klik. De hover
  noemt de volledige `naam` ("Artikel 9 · lid 1"), niet het kaartlabel.
- **`components/graaf/useGraafStand.ts`** – data, laadfase, het getekende beeld (model + posities samen
  vervangen, nooit knopen zonder plek), keuze, lagen, camera. Leeft in het paneel (búiten de `Dialog`):
  vergroten remount de inhoud. Het layout-effect zet niets meer na een abort: `layoutVoor` toetst het
  `signal` na elke `await` (`blijfBijDeZaak`), anders zette een cache-lezing van een vervallen run een
  oude kaart over een nieuwere heen.
  **Twee foutkanalen.** `fout` blokkeert het tekenen in díe bron en dat bereik (samenhang, kennisgraaf,
  layout), staat midden op het canvas en heeft zijn eigen herstel (*Opnieuw proberen*); `melding`
  (verversen of bijladen mislukt) blokkeert niets en verdwijnt bij de volgende geslaagde handeling. Eén
  gedeelde foutstring liet een melding uit het andere bereik staan en hield de laadbalk weg.
  **`selectie` bevat alleen ids op de kaart.** Een keuze die van de kaart verdwijnt (verworpen markering)
  vervalt.

**Data en gedrag**:

- **De ketting bij een antwoord** (`GraafOpties.keten`, `GET samenhang/antwoord`, api §*`/samenhang/antwoord`*). *Dit
  antwoord* is de weg van regeling tot de diepste bepaling die het bericht aanwijst (`antwoordDoelen` in `lib/bronnen.ts`: per
  bepaling een doel met `herkomst`, een ouder valt weg als een kind genoemd is; de tekst selecteert alleen uit de bronnen),
  met de markeringen, de begrippen die daar gelden en de uitgaande verwijzingen. Er staat niets gedimd, want de rest is niet
  geladen; `ketenZin` zegt boven de graaf wat je ziet en wat er niet bij staat. De ketting krijgt de vorm van de hele kennisgraaf:
  een rond sterrenstel, geen boom met knopen onder elkaar (`layoutSterrenstel`, besluit gebruiker 6 nov 2026). `ketenFocus` geeft de nadruk: in de hele
  kennisgraaf licht de ketting op. *Toon het hele artikel* laadt het artikel erbij (`laadErbij`); de ketting telt daarbij niet
  als geladen. Een bepaling uit een antwoord, een annotatie in het gesprek en de
  doelen van `doel` uit de werkplek gebruiken de ketting; de tab Samenhang van een werkgebied en de annotatiepagina niet.
  Een overzicht opent in de kennisgraaf met zijn eigen focus (`eigenFocus`); zijn *Dit antwoord* is de ketting van de delen
  en de definities (`overzichtDefinities`).
  Een wettelijk begrip (`begrip_bron: "wet"`) heeft een eigen kleur (`WETBEGRIPKLEUR`) en toont in de inspector zijn
  definities met vindplaats en geldingsbereik. Browserregressie: scenario 0 in `scripts/test-samenhang.mjs`; de rest van dat
  script draait op het hele artikel, zodat de bediening getoetst blijft.
- **De graaf van een antwoord opent wat het antwoord noemt** (`antwoordDoelen` in `lib/bronnen.ts`, max.
  `MAX_SAMENHANG_DOELEN`) of de delen van een overzicht (`overzichtDoelen` in `lib/overzicht.ts`, max.
  `MAX_OVERZICHT_DOELEN`, uit het overzicht en niet uit de tekst: dezelfde vraag geeft dezelfde kaart).
  Meer dan één doel gaat in **één** verzoek (`/samenhang/meer`, één bronboom per regeling) – in
  partijen van `MAX_SAMENHANG_MEER` (30, de grens van de api, die anders het hele verzoek weigert):
  na een paar keer *Open in het paneel* vanuit een overzicht zijn het er al meer. Het eerste
  doel is het doel van het paneel (tekst en annotatie); een knoop uit een ander artikel – meegeladen of
  uit de hele kennisgraaf – opent dát in het paneel (*Open in het paneel*), en bereik en focus gaan mee:
  `onWisselArtikel(doel, { bereik, kennisgraaf })` geeft het bereik van nú door, en de geladen
  kennisgraaf als die actueel is (`kennisgraafActueel`), zodat het geremounte paneel hem niet opnieuw
  ophaalt. `WerkplekClient` haalt die doorgegeven kennisgraaf weg bij elke andere doelwissel
  (`zonderKennisgraaf`): na een beurt van Lex klopt hij niet meer. Beide alleen als de API de capability `samenhang` meldt.
- **Een randbepaling** (buiten wat geladen is, als omtrek getekend) laad je erbij met *In de graaf laden*;
  de kaart blijft liggen. Een niet-geïmporteerde bepaling (`extern`) is niet te laden. Afstand en
  positie betekenen juridisch niets; dat staat in de legenda.
- **De inspector** (`GraafInspector`) **toont alles meteen, zonder de graaf te verlaten**: soort en naam,
  *Centreren* en ✕, de wettekst met de markeringen erin in hun JAS-kleur (`WettekstBlok`; een klik op een
  span kiest die markering in de graaf), bij een markering ook toelichting, review-uitleg,
  alternatieven en de Waarom-uitklap (open), en de relaties per soort. Alleen lezen: beoordelen gebeurt
  in de tekst. De gevulde knop is er alleen voor wat in de graaf blijft (*In de graaf laden*); *Bekijk
  in de tekst* / *Beoordeel in de tekst* / *Open in het paneel* zijn rustige links. De tekst komt uit de
  weergave van het paneel, en anders één keer per knoop via `GET weergave` (`useKnoopDetail` op `haalBepalingWeergave`, cache
  per paneel, leeg na `ververs`) – de hele kennisgraaf draagt bewust geen tekst. Het element van een
  markering wordt bij het kiezen opgehaald (`useMarkeringElement`). Zonder keuze: *Dit antwoord* (de
  doelen, klikbaar) en wat er geladen is. Smal onder de graaf (details in te klappen); vergroot een
  **zijbalk** rechts (`md:w-[22rem] lg:w-[26rem] xl:w-[28rem]`), in te klappen tot een strook met een
  greep op zijn linkerrand – de stand per kijker in `localStorage` (`wa_graaf_zijbalk`, in try/catch),
  ingeklapt blijft ingeklapt bij een nieuwe keuze, de strook toont de kleur van de keuze. Per keuze
  een `key`, dus elke keuze begint bovenaan. **Eén scrollvak**: de schil geeft alleen hoogte door, het
  detailblok scrolt. Twee scrollvakken in elkaar slikken het muiswiel, want `overscroll-behavior:
  contain` (`globals.css`) laat het binnenste, dat niets te scrollen heeft, het wiel niet doorgeven.
  In *Uit de kennisgraaf* staat het label **boven** de waarde: naast elkaar liep een lang woord
  ("Eerstverantwoordelijke") in de zijbalk over zijn waarde.
- **Uit de kennisgraaf** (`KnoopFeiten`, `lib/graaf/knoopinfo.ts`, `GET knoop`, cache per paneel via
  `useKnoopInfo`): bij een bronknoop wat de graaf er verder over weet – geldigheid, herkomst van de
  tekst, regeling, grondslag en bevoegdheid, genoemd in, begrip, vindplaats – en ingeklapt alle
  triples ruw. Een waarde die op de kaart staat kies je in de graaf; de rest wordt een link via
  `bronHref` (een niet-BWB-IRI blijft tekst). Datums in gewone woorden (`datumTekst`). In *Verwijst
  naar* / *Wordt verwezen door* staat per regel wat de verwijzing is (`verwijzingTekst`: binnen deze
  regeling / naar een andere / uit de tekst herkend, soort doel, pad) en *lage betrouwbaarheid* bij een
  alleen uit de tekst herkende verwijzing. **Lijnen zijn bewust niet klikbaar**: sigma's raakgebied is
  de getekende dikte (1–1,7 px) op een picking-buffer met halve resolutie, en in de kennisgraaf liggen
  ~10.000 lijnen over elkaar – een klik naast een knoop zou dan een lijn kiezen.
- **Bediening als een kaart-app**: zoeken linksboven (`GraafZoek`, ook de toetsenbordroute), *Lagen*
  linksonder (`GraafLagen`: lagen, markeringsfilter en de legenda in één paneel), beeld rechtsonder
  (`GraafBeeld`: *Naar het antwoord*, *Alles in beeld*, zoomen), een eenmalige hint (`GraafHint`). Zolang
  er een keuze is staat onder het zoekveld *Terug naar het antwoord*. **Escape** van binnen naar buiten: zoeklijst → Lagen
  → keuze → verkleinen → sluiten.
- **Laadbalk**: "Graaf ophalen…" (onbepaald) → "Layout berekenen – n %" (`Meter`, met `percentage:
  null` voor onbepaald); hij verschijnt pas na 250 ms, zodat een layout uit de cache niet flitst.
- **Eén keuze**: de gekozen markering is in tekst en graaf dezelfde (`actiefId` van het paneel); een
  keuze uit de tekst vliegt in de graaf in beeld. *Bekijk in de tekst* wisselt naar de tekst en scrolt
  naar het lid (`data-lid`) – alleen voor wat **in de weergave van het paneel** staat
  (`knopenInWeergave`: het doel, wat het in de opbouw bevat, zijn segmenten en elementen). Het paneel
  toont vaak één lid terwijl de graaf het hele artikel heeft; de rest krijgt *Open in het paneel*, een
  markering op haar anker. Een id dat niet op de kaart staat, kiest niets.
- **Laag Dekking**: de zinsdelen zonder detectortreffer uit het paneel (`ongedektPerBron`) geven een lid
  of onderdeel een okeromtrek (`DEKKINGSKLEUR`) en in de inspector *Zonder detectortreffer*.
- **Live bij een annotatiewijziging – verversen is een toestand.** `NodeAnnotatiePaneel` roept na elke
  mutatie `graafStand.ververs()` aan, en dat noteert alleen dát de graaf achterloopt (`gevraagd` >
  `gedaan`). Mutaties gebeuren op de Tekst-tab; pas als de graaf weer zichtbaar is, haalt hij op: alle
  geladen delen in één `/samenhang/meer` en zo nodig de kennisgraaf. Eén ronde tegelijk; wat er tijdens
  een ronde nog bijkomt, geeft daarna precies één ronde – dus nooit een ouder antwoord over een
  nieuwer heen, en geen 2 MB per `a`-toets. De kaart verschuift niet.
- **Bereik: *Dit antwoord* | *Hele kennisgraaf*** (schakelaar rechtsboven, `Bereik` in `useGraafStand`;
  mobiel "Antwoord" | "Alles" met de volle naam als `aria-label`, zodat het zoekveld ernaast leesbaar
  blijft – om dezelfde reden is de focusregel in de kop mobiel één korte zin).
  De hele kennisgraaf (`/graaf`, `lib/graaf/data.ts`, ~6.500 knopen) wordt één keer per paneel opgehaald
  en samengevoegd met de geladen samenhang – die eerst, want zij draagt de wettekst. Elk bereik heeft een
  eigen layout; de kennisgraaf begint altijd vers en komt dus uit de cache (gemeten tegen de
  productiebuild: 4,6 s de eerste keer, 0,24 s daarna). Wisselen houdt keuze en lagen; bij een nieuwe kaart
  past de tekenaar de camera in (`inpassen`: de keuze, anders de focus). Na een annotatiewijziging wordt
  ook de kennisgraaf opnieuw opgehaald – de markeringen erin komen vers uit de api.
- **Focus** (in beide bereiken): wat het antwoord noemt (`focusVan`) heeft nadruk; de rest staat gedimd
  op de kaart. De kop zegt het ("Nadruk op wat het antwoord noemt (n …)"). Zonder expliciete focus zijn
  het de doelen van de knop. Beslaat de focus de hele kaart (het doel is een heel artikel), dan is er
  geen focus en dus niets gedimd.
- **Een overzicht opent de hele kennisgraaf** met als focus álles uit het overzicht (`overzichtFocus`:
  delen, subdelen, bepalingen en wat het onderwerp verder noemt – geen grens), zonder keuze: een keuze
  zou de focus overschrijven. De knop zegt het: "Bekijk de 4 delen in de kennisgraaf". *Dit antwoord*
  laadt daar de delen zelf (`/samenhang/meer`, hoogstens `MAX_OVERZICHT_DOELEN`).
- **Buiten het paneel** draagt `Graaf` twee haken: `benaming` (`GraafContext`: hoe de doelen heten in
  de bereikschakelaar, *Terug naar …*, de focusregel en de inspector; standaard het antwoord) en
  `bijKnoop` (een extra handeling in de inspector). De uitleg over "de tekst en de annotatie in het
  paneel" staat er alleen mét `weergave`. Gebruikt door de tab Samenhang van een werkgebied.
- Browserregressie: `scripts/test-samenhang.mjs` (klikken via de canvasmidden na *Centreren*, kiezen
  en lagen via de zoeklijst, `data-selectie`/`data-bereik`/`data-gereed` op de graaf,
  `data-labels`/`data-label-soorten` op de tekenaar;
  een gegenereerde kennisgraaf van ~6.500 knopen voor laadbalk, focus, koppeling en de cache).

## Buiten de schil

Alles wat geen app-schil is – inloggen, 2FA, de eerste beheerder, registratie, de blokkerende
disclaimer en de fout-/laadpagina's – gebruikt **`components/auth/AuthFrame.tsx`**: een gecentreerde
kaart op `bg-surface` met het logo van Lex (`LexLogo`) erboven. Bewust geen vervaagde werkplek achter het inlogscherm: dat
leest als "hij laadt", niet als "log eerst in".

- **De app-schil scrollt niet mee, ook niet op mobiel.** De body is `min-h-screen min-h-[100dvh]`:
  `100vh` is op mobiel de viewport zonder adresbalk, waardoor het document kan scrollen en de strook
  en topbar wegschuiven; `100dvh` volgt de zichtbare hoogte. Daarnaast staat
  `overscroll-behavior: contain` op elke scroller (`globals.css`), anders geeft een paneel aan zijn
  einde de scroll door aan het document (rubber-banding op iOS, pull-to-refresh op Android).
- **Een venster is zo hoog als zijn inhoud, tenzij die wisselt.** `Dialog`-variant `center` houdt een
  vaste hoogte (42rem) voor het instellingenvenster, dat anders bij elke tabwissel springt; `compact`
  groeit mee tot een plafond, voor een formulier of een lap tekst (feedback, voorwaarden).
- **De disclaimer heeft twee schillen, één tekst.** De edge-gate (`auth.config.ts` → `vereistAkkoord`)
  stuurt je zonder akkoord naar `/disclaimer`, de blokkerende volle pagina in `AuthFrame`. Klik je de
  teststrook aan vanuit de werkplek, dan onderschept `app/@modal/(.)disclaimer/page.tsx` dat pad en
  opent `DisclaimerDialog` over de werkplek – zelfde `DisclaimerClient`.
- **In een dialoogschil sluit je met `router.back()`, nooit met een link.** `DisclaimerClient` krijgt
  daarvoor `onSluiten`; kruisje, achtergrondklik, Escape en de knop onderin lopen erdoor. Een link
  sluit een intercepting-route-modal niet (het modal-slot houdt zijn toestand vast bij een soft
  navigation) en voegt een history-entry toe, waarna het kruisje je terugbrengt náár de dialoog.

## Berichten, feedback en rondleiding

- **Berichten** (release notes) – `BerichtenPanel` is de bel in de sidebar-kop met een
  ongelezen-badge; het archief is de tab *Berichten* van het instellingenvenster. Let op de naam: `Bericht`/
  `BerichtInvoer` in `lib/types.ts` zijn **chatbeurten**, `BerichtOut` en familie zijn release notes –
  twee API-domeinen (`/v1/gesprekken/…/berichten` vs `/v1/berichten`).
- **Feedback** – `FeedbackDialoog` opent vanuit het gebruikersmenu onderin de sidebar, bewust niet als
  zwevende knop: die valt over de chat-invoer. De ongelezen-teller voor beheerders is een badge op de
  feedbacktab (`TabDef.badge`).
- Beide halen hun teller periodiek of bij openen op en falen **stil**: een badge is een hint en mag de
  werkplek niet blokkeren.
- **Rondleiding** – `components/rondleiding/` loopt langs elementen met `data-tour="<anker>"` in de
  werkplek. Stappen en teksten staan in `lib/rondleiding.ts`. **De stand hoort bij de gebruiker**: de api
  (`rondleiding_aangeboden`, `rondleiding_knop` op `/v1/auth/me`) onthoudt of hij zich al aanbood en of de knop
  *Laat me de werkplek zien* op het startscherm staat, zodat dat op een andere computer niet terugkomt. Wegklikken of
  afronden handelt het aanbod af; de knop gaat alleen op eigen keuze weg: het vinkje aan het eind van de rondleiding, of de
  instellingen (tab *Rondleiding*), waar je hem ook weer aanzet en de rondleiding start (`START_URL`). De browser (`localStorage`, faalt stil) onthoudt
  alleen waar iemand op dit apparaat onderbroken werd. De rondleiding doet alleen iets als de gebruiker iets doet: een stap die om
  een handeling vraagt (`interactie`) laat het aangewezen element bedienen en wacht erop – geen timer
  die de handeling overneemt – en de toetsen volgen `toetsActie` (een knop of veld handelt zijn eigen
  Enter af). Alle andere browserscripts zetten de rondleiding uit; `scripts/test-rondleiding.mjs`
  loopt hem door (alle twaalf stappen op 1440, 768 en 390 px; `RONDLEIDING_SCREENSHOT=<map>` legt ze vast). **Versie 4
  (25 nov 2026) gaat alleen over annoteren**, in twaalf stappen: oriëntatie (Lex, gesprek en zijbalk met alleen
  *Annotaties*), opdracht (vragen om een annotatie, Lex werkt), beoordelen (openen, wettekst, beoordelen, jij beslist,
  zelf markeren), samenhang (*Diagram* en *Graaf*, vóór het afronden) en afronden. Werkgebieden, begrippen en
  afleidingsregels krijgen later een eigen deel. To the point (besluit gebruiker 25 nov 2026): per stap hoogstens twee
  korte zinnen, geen motivatie (`rondleiding.test.ts`). De bubbel (`TourBubbel`) heeft de vorm van een venster in de app:
  de fase en de stap klein boven de titel, `SluitKnop`, de tekst, en een voet met `Meter` en knoppen uit `knopKlasse`; het
  welkomst- en slotvenster gebruiken de kop van `Dialog` en `ButtonRow`.
  Een stap kiest de tab van het paneel (`Stap.tab`, `paneelTab`): de motor geeft hem via `WorkbenchShell` en
  `WerkplekClient` als `gevraagdeTab` aan `NodeAnnotatiePaneel`. De voorbeeldscène in `lib/rondleidingDemo.ts` is een
  v2-weergave met letterlijke wettekst en ankers die per lid berekend zijn (`segmentAnker`): artikel 9 **lid 1** van de
  Invorderingswet 1990 met de markeringen, relaties en impliciete partijen van de annotatie op acceptatie (25 nov 2026,
  zonder wat daar verworpen is). Twee bewuste afwijkingen: de zes voorstellen van Lex staan open, en de Rechtsbetrekking
  staat op *Keuze voor jou* met Rechtsfeit als alternatief. Het diagram komt uit `rondleidingDemo.diagram.json` (de
  plaatsing van de api, met de stand van de weergave van nu), de graaf uit een vaste uitsnede rond artikel 9
  (`rondleidingDemo.graaf.json`: structuur en verwijzingen, iri's onder `demo:`) plus de markeringen en relaties van de
  weergave. Hij staat in **hetzelfde
  `NodeAnnotatiePaneel` als echt werk**, via de prop `opslag` (`NodeOpslag` in `lib/annotatieNode.ts`;
  standaard `apiOpslag`): een opslag in het geheugen die de lichamen van de api krijgt, `diagrammen` levert en een eigen
  graafbron (`NodeOpslag.graaf`, een `GraafDataBron` uit `lib/graaf/databron.ts`; standaard `apiGraafBron`) en niets
  verstuurt. Zo kan de rondleiding niet meer achterlopen op het paneel; een eigen documentvorm in een
  eigen paneel deed dat wel. Het type
  `ThreadItem` staat daarom in `lib/threadItem.ts`, zodat `lib/` geen component hoeft te importeren.
