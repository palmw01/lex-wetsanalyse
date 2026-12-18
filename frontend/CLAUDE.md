# CLAUDE.md – wetsanalyse-frontend

Next.js (App Router) + TypeScript-webapp bovenop de graph-qa-agent en, voor login, beheer en
opslag, de [wetsanalyse-API](../api). De app **is de werkplek**: `/workbench` (de *Lex-pagina*) –
één chat-achtig gespreksvenster voor **vragen én JAS-annotatie**, live tegen graph-qa. De home (`/`)
leidt daarheen door.

> **Scope: chat-werkruimte.** De app bestaat uit de werkplek, het annotatie-overzicht, de
> werkgebieden, het begrippenoverzicht, het overzicht van de afleidingsregels, Instellingen › Aanpassingen (methodes en agents uit de catalogus, ADR-014), de login-flow en het instellingenvenster (account, verbruik, berichten, *Mijn documenten*, en voor beheerders
> modelprofielen, gebruikers, aanvragen, API-tokens, berichtenbeheer, documenten en feedback).

Lees ook de projectroot-`CLAUDE.md` en `../api/CLAUDE.md` – de API is de bron van waarheid voor de
datacontracten en de state machine; deze app is een **dunne, server-getokende schil** eroverheen.
Lokaal draaien, env-vars en uitrol staan in de [`README.md`](README.md); dit bestand beschrijft de
regels die je bij code-werk *in* de frontend niet mag breken.

## Hoe deze gids werkt

Dit bestand bevat de regels voor code-werk in de frontend: het BFF-principe, de lagen, de generieke componenten,
de vormgeving, de beurt, toegankelijkheid, observability, de regels die je niet breekt en de commando's, plus de
harde regels per scherm. **Hoe elk scherm en elke feature werkt** (de werkplek, de werkgebieden, de annotaties, de
afleidingsregels, de scenario's, de artefact-werkbank, de samenhangsgraaf, Instellingen › Aanpassingen) staat in
[`docs/componenten/frontend.md`](../docs/componenten/frontend.md), onder dezelfde kopnamen als hier vroeger: een
verwijzing als "`frontend/CLAUDE.md` §Werkgebieden" in code of tests vind je daar.

Bouw je een scherm of feature of wijzig je er een, dan werk je de beschrijving in `docs/componenten/frontend.md` bij
en zet je hier alleen een regel bij §*Harde regels per scherm* als hij niet gebroken mag worden.

## Dragend principe – BFF, token blijft server-side

De browser praat **uitsluitend** met de eigen Next.js-origin (`/api/**`). De Route Handlers (de
_backend-for-frontend_) proxyen server-side naar de API en graph-qa en injecteren het Bearer-token
(zie de README voor het schema). De **harde scheidingslijn**: alles met een token is server-only.

- `lib/config.ts` (tokens uit env/`*_FILE`, gecached), `lib/server.ts` (server→server fetch voor
  Server Components en de auth-verificatie) en `lib/logger.ts` mogen **nooit** vanuit een Client
  Component geïmporteerd worden – dan lekt het token naar de bundel.
- Client Components praten alleen via `lib/api.ts` met de eigen `/api/**`-routes, **zonder
  Authorization-header**.

## Lagen (waar hoort wat)

- **`app/api/_lib/proxy.ts`** – de kern van de BFF: één `proxy(path, init)` die de upstream-status
  en -body **ongewijzigd** teruggeeft, inclusief de headers in `PASS_THROUGH_HEADERS`
  (`Retry-After`, `Location`, `Content-Type`, `Content-Disposition`). `init.admin: true` injecteert
  het admin-token, na de rolcontrole en de 2FA-plicht: `tweeFactorOntbreekt` vraagt bij elke admin-aanroep
  `/v1/auth/me` (403 `code: "2fa_nodig"`, 503 als dat niet lukt). Bewust niet uit de JWT: de cookie loopt
  achter, dus na het koppelen bleef het beheer dan tot vijf minuten dicht. Verzin in een nieuwe route geen
  eigen fetch-logica. De helper bewaakt ook de
  **wachttijd**, want Node's `fetch` kent geen standaardtimeout en een upstream die verbindt maar niet
  antwoordt laat de UI anders eeuwig laden: default 30 s → **504** met een leesbare reden
  (onbereikbaar = 502); `timeoutMs` per route hoger waar dat hoort (de modeltest: 120 s). De grens
  geldt tot de headers: de body **stroomt door** zonder buffer, zodat een grote export (de PDF van een
  werkgebied) niet op de time-out of het geheugen strandt. `Content-Encoding` en `Content-Length` gaan
  daarom niet mee – Node's `fetch` heeft het gzip-antwoord van de api al uitgepakt. Leest een route
  alleen de status van een proxy-antwoord (een eigenaarscontrole), sluit de stroom dan met `sluit()`.
  `agent: true` maakt graph-qa de upstream, met zijn eigen token; de run-routes (starten, de actieve
  run, stoppen) lopen zo ook via `proxy()`.
  **Uitzondering: SSE.** `app/api/annotatie/run/[id]/events/route.ts` gebruikt geen `proxy()` maar
  geeft `upstream.body` rauw door met `X-Accel-Buffering: no` en `Cache-Control: no-transform`.
- **`app/api/_lib/session.ts`** – `sessionUserId()` voor de vertrouwde `X-User-Id`-header.
- **Inloggen met een accounttoken** (`auth.ts`, provider `api-token`, alleen met `API_TOKEN_LOGIN`): een
  MCP-client wisselt zijn `wa_pat_`-token in voor een gewone sessie, dus de BFF-routes weten niets van tokens.
  Zo'n sessie draagt `viaToken`, duurt een uur, vervalt met het token en mag nooit bij
  `/api/admin/api-tokens`, `/api/account/password`, `/api/account/2fa` en de 2FA-reset van een gebruiker
  (`auth.config.ts`). De 2FA-plicht geldt er niet: zo'n sessie kan niet koppelen.
- **`lib/server.ts`** – server-side helpers voor Server Components en auth
  (`verifyCredentials`/`getAccountStatus`/`getSetupStatus`), rechtstreeks server→server.
- **`lib/api.ts`** – alle client-side fetch-helpers naar `/api/**`, met één foutcontract
  (`parseError` → `ApiError`); gebruik `isApiError()` en `foutTekst()` in de UI.
- **`lib/agentEvents.ts`** – validatie van de SSE-stroom van de agent: een ongeldig event slaat
  over, het beëindigt de run niet.
- **`lib/types.ts`** – met de hand afgeleid van `../api/app/annotatie_v2_contracts.py`,
  `gesprek_contracts.py`, `werkgebied_contracts.py` en `begrip_contracts.py`; de bron van waarheid aan de TS-kant. `AnnotatieDocument` is het
  weergavemodel van het artefact, gevuld door `lib/annotatieNodeAdapter.ts`. Wijzigt
  het API-contract, werk dit bij (controle met `openapi-typescript`, zie de README).
  **`lib/jas.ts`** is de presentatie-helper voor de JAS-klassen (kleur, label, `jasVolgorde`); de
  namen en kleuren staan canoniek in `api/app/jas_klassen.py`, en `api/tests/test_jas_kleuren_drift.py`
  bewaakt dat deze kopie niet afdrijft. Verzin er geen
  klassen bij.
- **De rekenkern staat in `lib/`**, niet in componenten: vitest draait standaard node-env zonder DOM, dus
  pure helpers zijn het eerst testbaar. De lijm die alleen in de browser leefde (een hook) krijgt een DOM per bestand:
  `// @vitest-environment happy-dom` bovenaan, met Testing Library (`renderHook`, `cleanup` in `afterEach`); zie
  `lib/useBeurt.dom.test.ts` en `lib/useOnbewaardBewaker.dom.test.ts` (testplan werkplek 6). De rekenkern omvat onder meer (`selectie`, `annotatie`, `annotatieOverzicht`, `reeks`, `samenhang`,
  `markering`, `popover`, `wetstructuur`, `lopendeRun`, `geschiedenis` (de bewaarde berichten als items), `beurtStroom` (wat één poging van een beurt ophoopt), `beurtVerzoek` (wat een beurt vraagt: `verstuur(verzoek)` en de run-aanvraag `startOpties`), `beurtLus` (een run volgen tot hij afloopt), `beurtFase` (waar de beurt van een venster staat), `rondleiding`, `werkgebied`, `begrippen`,
  `begripVoorstellen`, `begripTermen`, `bronPlaats`, `kaartVoorstel`, `herbeoordeling`, `begripRelaties`, `begripGraaf`, `begrippenOverzicht`, `artefact`, `bronKandidaten`, `deelvragen`, `onbewaard`, `vraagkaart`, `gesprekGroepen`, `werkgebiedPaden`, …).
- **`app/**/page.tsx`** (Server Components) – data via `lib/server.ts`, interactie in een
  `*Client.tsx`. `app/page.tsx` doet `redirect("/workbench")`. De werkplek zit in
  `app/workbench/page.tsx` én in `app/default.tsx` (de default van het children-slot); beide renderen
  `WerkplekVenster`, zodat de router bij het wisselen tussen die twee geen remount veroorzaakt en het
  open gesprek blijft staan. Auth-schermen: `app/login/*`, `app/setup`, `app/registreren`,
  `app/disclaimer`. Account en beheer leven in het **instellingenvenster**, en dat is **altijd een pop-up**
  (besluit gebruiker 7 nov 2026, zoals in Slack): `InstellingenVenster` in `app/layout.tsx` opent hem over elke pagina
  zolang `?instellingen=<tab>` in de URL staat, ook na herladen of via een link. Openen, van tab wisselen en sluiten gaan
  met de History API (`lib/instellingenVenster.ts` op `lib/paramVenster.ts`, dezelfde mechaniek als `/wetsanalyse`), dus de pagina eronder blijft staan; links gaan via
  `InstellingenLink`. Geef in die state alleen de eigen markering mee: met `{...history.state}` erin volgt
  `useSearchParams` de stap niet en blijft het venster dicht. `app/instellingen/[[...tab]]`, `app/beheer` en `app/account`
  zijn doorverwijzingen naar de werkplek met het venster open; een losse instellingenpagina bestaat niet.
  **De tabkolom heeft groepen met een kop** (`INSTELLINGEN_GROEPEN` in `lib/instellingen.ts`, naar het voorbeeld van Claude;
  plan `docs/architectuur/plan-instellingen-aanpassingen.md`): *Persoonlijk*, *Aanpassingen* (wat Lex gebruikt: Methodes,
  Agents, Connectors, Plugins en, voor een beheerder, Modellen) en voor een beheerder *Beheer*. Elke tab draagt zijn `groep`, `alleenBeheerder` en `trefwoorden`; het zoekveld
  boven de kolom filtert op label en trefwoord (`tabsBijZoekterm`), en Escape wist eerst het veld. Een oude sleutel of
  pad staat in `vroeger` (`modelprofielen` → `modellen`). Een tab alleen voor beheerders houdt zijn pad onder `beheer/`:
  daar zit de rolgate van `auth.config.ts`. Op een telefoon is de kolom een lijst (`Tabs` verticaal): een gekozen tab
  vervangt de lijst, en *‹ Alle instellingen* gaat terug.
- **`components/`**:
  - `werkplek/` – de hele chat-werkruimte: schil, sidebar, thread (`ThreadRij`,
    `KeuzeKaart`, `VraagDock`, `VragenKaart`, `ReeksBlok`, `HergebruikMelding`, `Markdown`) en het annotatiegereedschap in het
    artefactpaneel (`ArtefactInhoud`, `AnnotatieTekst`, `ReviewQueue`,
    `SelectiePopover`).
  - `annotaties/` – het overzicht en de losse annotatiepagina (`AnnotatiesClient`, `AnnotatieKaart`,
    `NodeAnnotatiePaneel`, `AnnotatiePaginaSchil`).
  - `werkgebieden/` – overzicht en pagina van een werkgebied (`WerkgebiedenClient`,
    `WerkgebiedClient`, de tabs `OverzichtTab`/`SamenhangTab`/`HistorieTab`, het kader `BegrippenKader`,
    het begrip als `BegripInhoud` met `useBegrip` (dezelfde inhoud op de pagina en naast het gesprek),
    `WerkgebiedSchil`, en
    `OpnemenInWerkgebied`: *Opnemen in werkgebied…* in het menu ⋯ van de annotatie- en bronpagina).
  - `graaf/` – de samenhangsgraaf (sigma); de rekenkern staat in `lib/graaf/`.
  - `admin/` – de beheertabs achter het admin-token: `ProfielenPanel` (+ `ProfileEditor`; de tab *Modellen* onder
    Aanpassingen, op `AanpassingLijst`: *Test verbinding*, *Als standaard* en *Verwijderen* in het menu ⋯),
    `UsersPanel` (+ `BudgetBeleidBlok`), `RegistratiesPanel`, `ApiTokensPanel`,
    `BerichtenBeheerPanel` (+ `BerichtEditor`), `FeedbackLijstClient`.
  - `account/`, `auth/` – account, login/2FA/setup/registratie, disclaimer, `AuthFrame`.
  - `instellingen/` – de lijsten van Aanpassingen (`AanpassingLijst`, `MethodesPanel`, `AgentsPanel`, `ConnectorsPanel`: de
    bronconnectors van ADR-013 voor iedereen in één lijst, aan of uit per beheerder mét 2FA, de audit in het tweede
    niveau; welke er bestaan staat in de code; browserregressie `scripts/test-connectors.mjs`; `PluginsPanel`: de plugins,
    aangeboden per beheerder mét 2FA), en
    `InstellingenVenster` (leest de parameter), `InstellingenDialog` (de dialoogschil),
    `InstellingenInhoud` (de tabs) en `InstellingenLink`. De tabdefinities en helpers staan in `lib/instellingen.ts`,
    bewust **zonder** `"use client"`, zodat de doorverwijzing ze mag importeren.
  - `rondleiding/` – de rondleiding door de werkplek (zie §*Berichten, feedback en rondleiding*).
  - `ui/` – de primitives.

### Generieke componenten (kernprincipe, besluit gebruiker 9 nov 2026)

**Eén component per patroon, en geen deeloplossingen ernaast.** Wat op meer plekken terugkomt – een kop, een label, een
weergave van wettekst, een melding – is één component of één functie, en elke plek gebruikt die. Een tweede variant
verdwijnt; hij blijft niet "voorlopig" naast de nieuwe staan. Een vormtest in `app/*.test.ts` bewaakt dat er geen
tweede terugkomt (in de lijn van `knoppen.test.ts` en `eenSpoor.test.ts`). Bouw je iets wat er al bijna is, breid dan
het bestaande uit.

**De herkomst van een bepaling** (het bronvenster, PR 1; `app/herkomst.test.ts`): welke wet, waar in de wet en welke
stand komt uit `lib/herkomst.ts`.
- `herkomstVan` maakt de herkomst uit wat een plek weet (vindplaats, `BepalingDetail`). Het label komt uit de IRI als
  de bron alleen een staart gaf ("Lid 2" wordt "Artikel 9, lid 2"); een label dat de regeling al draagt wordt gesplitst.
  `vindplaatsTekst` is het volle label ("Artikel 9, lid 2, Invorderingswet 1990"), `bepalingKort` de korte vorm van een
  annotatie ("art. 9 lid 2"), `annotatieKopTekst` het opschrift van een annotatie.
- De kop van een paneel met een bepaling: `herkomstKop` als titel, `HerkomstRegel` (`components/ui`) als tweede regel:
  regeling · plek (`plaatsKort`, voluit in de tooltip) · stand · wetten.overheid.nl. `useBronHerkomst` haalt het
  detail (`haalBepalingDetail`, per sessie gecachet) en de peildatum van het werkgebied.
- Over de stand zegt alleen `StandMelding` iets (`standMeldingen`): nog niet in werking, een nieuwere toestand dan Lex
  las, een stand ná de peildatum. De graaf draagt één toestand per regeling; de melding suggereert nooit een oudere versie.
- Geen eigen `` `${v.label}, ${v.regeling}` ``, geen tweede `vindplaatsLabel` (die van `lib/samenhang.ts` is de spiegel
  van `bronmodel.vindplaats`), geen eigen zin over de stand.
- Wat het venster opent, is een `ContextDoel` (`components/werkplek/ContextPaneel.tsx`): onder meer een bepaling (`bron`) of een stuk uit een bronconnector (`stuk`).

**De wettekst** (het bronvenster, PR 2; `app/wettekst.test.ts`) wordt op één manier getekend en opgehaald.
- `components/wettekst/WettekstBlok` tekent de segmenten met de markeringen op hun ankers (`kiesbaar`/`onKies`,
  `gekozen`, `groot`), of een losse tekst met één fragment aangewezen (`tekst` + `markeer`, de herbeoordeling).
  `BepalingTekst` haalt de tekst van één bepaling zelf op, met laadregel, foutzin en eventueel *Open de bepaling*.
- `lib/useBron.ts` (`useBepaling`, `haalBepalingWeergave`) is de enige plek naast de
  annotatieopslag die `haalNodeWeergave` aanroept: wat bewaard is staat er meteen, de lezing ernaast houdt de
  markeringen bij (`maakWeergaveCache` in `lib/bronWeergave.ts`). `actueleElementen` is de ene filter op de markeringen
  in de lopende tekst.
- Geen eigen component `Wettekst`, geen `KnoopTekst`, en geen tweede weergave voor de annotatie (ontdubbelen PR 4):
  `AnnotatieTekst` is `WettekstBlok` met de **markeerlaag** (`laag`: alle markeringen in banen met de gekozen uitgelicht,
  de ongedekte zinsdelen, zelf selecteren), dezelfde tekst als het leesvenster. De rekenkern van die laag staat in
  `lib/markeerlaag.ts`.
- **Overlappende markeringen** (optie B, besluit gebruiker 18 nov 2026, `docs/architectuur/voorstel-markeringen-en-diagrammen.md`):
  één algoritme, `lib/markeerbanen.ts`, met als tweeling `api/app/markeerbanen.py` (het rapport) en gedeelde vectoren
  (`markeerbanen.vectoren.json`). Een markering die geen andere omvat heeft het vlak in haar klassekleur, een die andere
  omvat een baan eronder in haar randkleur (`baanStijl`, `jasRandKleur`); de regelhoogte van de alinea groeit mee
  (`regelhoogte`). `spansVan` (leesvenster, graaf, bronpagina) en `laagVan` (annotatiepaneel) leveren de stukken,
  `MarkeerStuk` in `WettekstBlok` tekent ze op beide plekken. De gekozen markering krijgt een ring en de andere banen
  dimmen; een vlak dimt niet, want dan haalt de tekst het contrast niet. Geen eigen overlapregel elders.
- **Het diagram van 2c** (Handleiding §3.4c; vraag gebruiker 24 nov 2026): het annotatiepaneel heeft een tab *Diagram*
  (`components/annotaties/DiagramTab.tsx`) naast Tekst en Graaf, met alle diagrammen van de bepaling
  (`GET /v1/annotatie/diagrammen`). Eén tekenaar, `Diagram2c`: hij tekent wat de api uitrekende (plaatsen, lijnstukken,
  labels; `lib/diagram2c.ts`), dus hetzelfde plaatje als de PDF, met kiesbare knopen en lijnen; ook het ingeklapte diagram
  onder *Relaties* op de reviewkaart gebruikt hem. Een knoop of lijn kiezen toont ernaast (`TekstEnLijst`, met een eigen
  verdeling) het blok *Relaties* van die markering – verbinden, beoordelen en wissen gaan dus langs dezelfde weg als op de
  kaart; een ontbrekende rol (`ontbreekt_rollen`) opent *Verbind met…* met het type voorgekozen. *Annotatie accorderen*
  opent eerst deze tab (één keer per paneel): na het afronden is een laag dicht en leg je geen relatie meer.
  De bediening is die van de graaf, uit één hook (`lib/useBeeld.ts`, voor elke SVG-tekening die je verschuift): het
  muiswiel zoomt rond de cursor, slepen verschuift, twee vingers knijpen en verschuiven tegelijk (op mobiel), rechtsonder
  `GraafBeeld` (*Alles in beeld*, inzoomen, uitzoomen). Een nieuwe tekening die je kunt verschuiven, gebruikt die hook en
  geen eigen wijzercode: de graaf (sigma) knijpt, dus een eigen bediening die dat vergeet, verschilt op mobiel; geen scrollbalken, het venster heeft de verhouding van de tekening (hoogstens 60vh). Zou de hele tekening in de breedte
  onleesbaar klein worden, dan begint het beeld op leesbare schaal (`leesbaarBegin`, `LEESBARE_SCHAAL` in `lib/diagram2c.ts`)
  rond de centrale formulering, en gaat *terug* daarheen; *Groot bekijken* toont alles. Een
  klik zonder slepen kiest nog steeds. Smaller dan 48rem staat de keuze onder het diagram in één doorlopende
  scroll (`TekstEnLijst smal="doorlopend"`), niet in twee vensters van 45/55. Het diagram volgt de weergave: elke nieuwe
  revisie van een laag (besluit, markering, relatie, heropenen) haalt het opnieuw op bij de api.
  **De maat per bepaling** (skill relaties.md §De maat per bepaling; api `diagram.sluitendheid`): naast de status in de
  kop van de annotatie staat `SluitendLabel` (groen *Sluitend*, geel "2 gaten · 1 los"; `useSluitendheid`, faalt stil,
  opnieuw per revisie). Bovenaan de tab Diagram staat het blok *Samenhang van de bepaling* (`SluitendBlok`): de gaten met
  hun open punt, en in een werkgebied per gat *Niet in deze tekst…*: een open punt *gat in de annotatie* met de rol,
  meteen besloten met de reden (`gatPuntInhoud`); daarna telt het gat niet meer. Een relatie leggen gaat in het diagram
  (*Nog niet vastgelegd*), losse markeringen in het blok *Hangt aan geen centrale formulering*.

**Eén ingang, één venster, één Vraag Lex** (ontdubbelen PR 1–5, besluit gebruiker 10 nov 2026, naar het voorbeeld van
Claude: een citaat in de tekst, één kaart per object, en het object opent in één paneel):
- **Eén ingang per bron** (`app/ingangen.test.ts`): onder een antwoord per bepaling één kaart (`BepalingChips`,
  `kaartenVan`), inline citaten (`Vindplaats`, `CitatieChip`) openen dezelfde tab, en elke opener gaat via `useOpenBron`.
  Er is geen tweede kaart voor de graaf.
- **Eén venster** (`app/wettekst.test.ts`): een bepaling is één tab met Tekst | Graaf (`WeergaveBalk`, `BronGraaf`);
  annoteren is een laag op die tab (*Beoordelen*), met dezelfde wettekst (`WettekstBlok` met `laag`).
- **Eén Vraag Lex** (`app/vraagLex.test.ts`): `VraagLexKnop` met een onderwerp, de suggesties uit één register per soort
  (`lib/vraagLex.ts`).

**Een kaartje naar een paneel** (generieke componenten, 15 nov 2026; `app/paneelChip.test.ts`): elk kaartje in het gesprek
dat iets naast het gesprek opent – een bepaling onder een antwoord, een annotatie, een ander artefact, een overzicht, een
kandidaat om te annoteren – is `PaneelChip` (`components/ui/PaneelChip.tsx`): icoontegel, titel, ondertitel (afgekapt, of
twee regels met `subRegels={2}`), chevron, en `uitgeschakeld` tijdens een beurt. Zonder `onClick` is het een kaart met een
gestippelde rand die niets opent (een gereserveerd artefact). De ondertitel is `chipSub(soort, handeling)`, met één
werkwoord per handeling: *bekijken* (een bepaling, een werkgebied) of *beoordelen* (een annotatie, begripsvoorstellen).
Geen eigen tegel, chevron of chipklassen elders; het plan staat in `docs/architectuur/plan-generieke-componenten.md`.
**Een melding** (generieke componenten, 15 nov 2026; `app/melding.test.ts`) is `Melding` (`components/ui/Melding.tsx`):
`fout`, `waarschuwing`, `bevestiging` of `uitleg`, gewoon, `compact` of als `strook` over de volle breedte boven een scherm
(het tokenbudget, een fout van de werkplek, een gesprek dat niet bewaard wordt). Een handeling in de tekst (*Opnieuw
proberen*, *Sluiten*, *Zet … aan*) is `MeldingActie`, een link erin krijgt `MELDING_ACTIE`; een rij knoppen onder een melding
blijft `Button`. Geen eigen gekleurd vlak (`bg-fout/10` …) en geen eigen knop in een melding. Uitzonderingen: de tweede klik
op *Verwijderen* in `MeerMenu` en de vaste band van de testomgeving (`Teststrook`).

**Een object laden** (generieke componenten, 15 nov 2026; `app/laadStand.test.ts`) is `LaadStand`
(`components/ui/LaadStand.tsx`). Zolang het object laadt, staat er een skelet: `kaart`, `tekst` of `rijen`. Bij een fout staat
er een `Melding` met de titel "{wat} kon niet worden geladen.", de reden (alleen als die iets anders zegt) en *Opnieuw
proberen*. Na een verwijdering staat er de zin van `verwijderdZin`. `compact` is voor de zijbalk. Elk paneel, elke tab en de
gesprekkenlijst gebruiken het; een kleine laadregel is `LaadRegel`. Geen eigen `…LaadStand`, geen titel "Niet geladen".
*Opnieuw proberen* staat daarbuiten alleen op het graafcanvas, in het menu van de connectors en boven het gesprek (de
geschiedenis).

**Een lege toestand** (generieke componenten, 15 nov 2026; `app/leeg.test.ts`): een lege lijst is `Leeg`
(`components/ui/Leeg.tsx`). Op een pagina en in een tab (de overzichten, de elementen, de samenhang) is het een kader met een
gestippelde rand (`kader`), in een paneel, een menu of een beheerlijst een grijze regel; `klein` is de maat van een paneelrij.
Een veld zonder waarde ("Nog geen definitie.") is `LeegWaarde`: grijs, niet cursief en niet vet. `Groep` en `ObjectRijen`
tekenen hun `leeg` met `Leeg`. Geen eigen grijze regel die met "Nog geen" of "Geen" begint, en geen eigen gestippeld kader.

**Een uitklap** (generieke componenten, 15 nov 2026; `app/uitklap.test.ts`) is `Uitklap` (`components/ui/Uitklap.tsx`),
in vier vormen: `kader` (een eigen blok in een paneel: *Historie*, *Dekking*), `regel` (een kleine grijze regel onder een rij
of voorstel), `sectie` (de kop van een deel van een lijst: *Al besloten (3)*) en `actie` (*Waarom?* op de reviewkaart, 44 px
op touch). Altijd met de chevron die meedraait op de dichtstbijzijnde uitklap, nooit het driehoekje van de browser. Geen
eigen `<details>` of `<summary>`.

**De kop van een venster** (generieke componenten, 15 nov 2026; `app/dialoog.test.ts`): een venster geeft zijn `kop` aan
`Dialog` (`titel`, eventueel `soort` erboven, `uitleg` eronder en `sluitLabel`), en `Dialog` tekent `DialoogKop`: dezelfde
maat als een paneel, het kruisje rechtsboven (`SluitKnop`), ruimte voor de notch. Elk venster kan dus met het kruisje dicht,
ook op een telefoon. Geen eigen `<h2>` in een venster en geen eigen kruisje: het kruisje staat alleen in `SluitKnop`
(ook in de rondleiding en de zijbalk); alleen een tab (`Tabs`) heeft zijn eigen, kleinere. Een paneel (`PaneelKop`) en de
rondleiding geven geen `kop` mee.

**Datum en tijd** (generieke componenten, 15 nov 2026; `app/datum.test.ts`) komen uit `lib/datum.ts`, in Nederlandse tijd
en een paar vaste vormen: `datumTijd` ("5 nov 2026, 10:42", een moment in een lijst), `datumKort` ("5 nov 2026", de dag
waarop iets gebeurde), `datumLang` ("5 november 2026", in lopende tekst), `momentKort` ("5 nov, 10:42", een versie),
`tijd` ("10:42"), `tijdOfDag` (de gesprekkenlijst: vandaag de tijd, anders de dag) en `datumTekst` (een datum uit een bron).
Niemand anders roept `toLocaleDateString`/`toLocaleTimeString` aan; alleen de reset van het tokenbudget (`resetdatum`)
rekent bewust in lokale kalenderdagen.

**Lex is bezig** (generieke componenten, 15 nov 2026; `app/eenDenkproces.test.ts`): drie stippen die na elkaar oplichten
zijn `Denkt` (`components/ui/Denkt.tsx`), bij een antwoord dat nog geen tekst heeft, vóór de kop van een lopend denkproces
en bij een vraagkaart die nadenkt. Beweging
alleen met `motion-safe:`. Geen eigen stippenrij.

**Kopiëren naar het klembord** (generieke componenten, 15 nov 2026; `app/kopieer.test.ts`) gaat via `lib/kopieer.ts`:
`useKopieer` voor een knop (de stand gekopieerd of mislukt, na 1,5 s terug, of blijvend met `null` bij een eenmalig token)
en `kopieerNaarKlembord` voor een menuregel. Een mislukte kopie zegt het altijd, met `KOPIEER_MISLUKT` (of `_KORT` in de
knop zelf). Niemand anders roept `navigator.clipboard` aan.

**Een aantal met het juiste woord** (generieke componenten, 15 nov 2026; `app/aantal.test.ts`) is `aantal(n, "bron",
"bronnen")` uit `lib/aantal.ts`: "1 bron", "3 bronnen"; het woord mag een woordgroep zijn ("passage veranderde"). Niet
zelf `n === 1 ? "1 …" : …`, `${n} ${n === 1 ? … }`, `{n} open {n === 1 ? "punt" : "punten"}` (een woord ertussen),
`n === 1 ? "Eén stap heeft" : …` of `regeling{n === 1 ? "" : "en"}`, en geen eigen hulpje.

**Het afgelegde pad** (plan kennis-retrieval X3a, `lib/pad.ts`): het `pad`-event van graph-qa (`onPad`) en `Bericht.pad`
(na herladen) staan op het antwoorditem; `ThreadRij` geeft `pad.knopen` mee in de samenhang van het bericht
(`GraafOpties.pad`), en de graaf tekent de lijnen tussen knopen op het pad in `PADKLEUR` met een legenda (`graaf-pad`,
`data-pad`). De route staat als regel in het denkproces (graph-qa). Browserregressie: scenario 6 van
`scripts/test-samenhang.mjs`.

**De graaf van een bron** (ontdubbelen PR 1): één `useBronGraaf` + `BronGraaf` (`components/wettekst/BronGraaf.tsx`) voor
het venster naast het gesprek, de bronpagina en de annotatie, met één keuze Tekst | Graaf (`WeergaveBalk`). Alleen de tab
Samenhang van een werkgebied (begrippen als toevoeging) roept `useGraafStand` nog zelf aan.

### Vormgeving (Rijkshuisstijl, Belastingdienst-stijlvak)

- **Tokens, geen hex-waarden.** Kleur en typografie lopen via CSS-variabelen in `app/globals.css` →
  Tailwind in `tailwind.config.ts` (en `lib/jas.ts` voor de JAS-badges). De JAS-klassekleuren komen exact uit
  `docs/wetsanalyse/wa-table.png`. Uitzondering: `app/global-error.tsx` gebruikt inline stijl met
  vaste huisstijlkleuren, omdat die boundary de hele documentboom vervangt en de app-CSS niet kan
  veronderstellen.
- **Het beeldmerk van Lex** (besluit gebruiker 7 nov 2026, richting *Markering*): drie regels wettekst, in de
  middelste één fragment gemarkeerd. Het is het logo van de applicatie en vervangt het Belastingdienst-logo op
  elke plek (besluit gebruiker 7 nov 2026); geen wapen, lint of ander overheidsbeeld. `LexLogo` (in `components/ui/LexMerk.tsx`;
  merk + "Lex" + "Juridische analyse met AI") staat in de sidebar (`compact`) en boven `AuthFrame` (`groot`).
  - **Eén bron**: `merk/lex-merk.svg` (raster van 32 met even maten, zodat het op 16 px op hele pixels valt) en
    `merk/lex-merk-mono.svg` (currentColor, voor print en getinte standen). `npm run iconen`
    (`scripts/genereer-iconen.mjs`, sharp) maakt er `app/icon.svg` (met een donkere stand via
    `prefers-color-scheme`), `app/favicon.ico` (16/32/48), `app/apple-icon.png` (180, opaak) en
    `public/icons/` (192, 512, maskable met de veilige zone) van. Next zet de `<link>`-tags; `app/manifest.ts`
    is het manifest. Wijzig de bron en draai het script, nooit de uitvoer.
  - **In de app** is het `components/ui/LexMerk` (decoratief, `aria-hidden`), met kleuren uit de merktokens
    `--merk-vlak`, `--merk-vorm` en `--merk-markering` in `globals.css`. De donkere stand ligt klaar achter
    `data-theme="dark"`: de tegel vervalt, de regels worden licht, het geel blijft. Het geel is een merkkleur en
    geen statuskleur: niet op knoppen of labels.
  - `app/iconen.test.ts` bewaakt de formaten, de veilige zone, SVG's zonder font of beeld, één themakleur
    (`--lint`), dat component en bron dezelfde rechthoeken tekenen, en dat het Rijkswapen en het
    Belastingdienst-logo niet terugkomen.
- **De root-font-size is overal 100%.** Schaal met de Tailwind-tekstklassen, niet met een globale
  krimp.
- **Tekstmaten, kleuren en hoeken komen uit de tokens** (generieke componenten, 15 nov 2026; `app/tokens.test.ts`). Buiten
  de schaal van Tailwind staan in `tailwind.config.ts`: `text-3xs` (10px), `text-2xs` (11px), `text-meta` (13px),
  `text-lees` (15px, de leestekst van een antwoord en de vraagkaart), `text-teller` en `rounded-vraag` (24px, de
  vraagkaarten). Geen `text-[..px]`, geen `bg-white` (de achtergrond is `bg-paper`, die de donkere stand volgt) en geen
  `rounded-[..px]`; `app/global-error.tsx` valt erbuiten.
- **Primitives in `components/ui/`**: 40px-knoppen/velden die onder de `coarse:`-variant
  (`@media (pointer: coarse)`, `tailwind.config.ts`) naar 48px groeien.
- **Knoppen zijn mobile-first.** `Button`/`LinkButton` zijn breedte-neutraal (`inline-flex
  shrink-0`); actierijen lopen via `components/ui/ButtonRow.tsx` (mobiel gestapeld op volle breedte,
  vanaf `sm:` naast elkaar). Staat een knop buiten een `ButtonRow`, geef hem dan
  `className="w-full sm:w-auto"` en laat de container op mobiel stapelen (`flex flex-col …
  sm:flex-row`). *Bespreek met Lex* (`VraagLexKnop primair`) doet dat zelf. Geen vaste of `flex-wrap`-knoprijen die op een smal scherm overlopen.
- **Een paneel van de instellingen breekt op zijn eigen ruimte, niet op `sm:`** (7 nov 2026). Het staat naast de
  tabkolom, dus op een venster van 640 px is de kolom maar 325 px breed en is `sm:` al waar. Rijen lopen via
  `components/ui/SettingRow`: `SettingRow` (`veld` voor een invoerveld), `FormRij` en `FormKnoppen` (velden en knoppen op
  één regel zolang dat past) en `FormRaster` (twee kolommen of één). `app/knoppen.test.ts` bewaakt het, en
  `scripts/test-instellingen-breedte.mjs` loopt elk scherm na op 375, 640, 800 en 1280 px met lange namen.
- **Eén bedieningsstijl** (spoor I4, voor de hoofdknoppen herzien in spoor K, besluit gebruiker 27 okt 2026, en voor labels en knoppen op 5 nov 2026;
  `app/knoppen.test.ts` legt het vast):
  - **een hoofdknop heeft de vorm van *Nieuw gesprek*** (`Button`/`LinkButton`/`knopKlasse` in maat `sm`/`md`):
    een afgeronde rechthoek (`rounded-knop` op 32px, `rounded-kaart` op 40px), en als hij een vlak heeft
    (primair, tweede keuze) een zachte schaduw die bij hover dieper wordt. *Nieuw gesprek* zelf is
    `knopKlasse("secondary", "md")`. Geen handgemaakte primaire knop naast `knopKlasse`;
  - **een pil is een label, een afgeronde rechthoek is een knop** (besluit gebruiker 5 nov 2026, na een stijlblad; dit
    vervangt "een rijactie blijft een kleine pil"). In de instellingen deelt elk paneel de kop `SettingGroup`, met de
    hoofdknop rechts (`acties`), en staan de rijacties van een gebruiker in het menu ⋯. Toets een nieuwe knop of een nieuw label aan deze regels en aan
    `app/knoppen.test.ts`. Een stijlgids is voor de ontwikkeling en hoort niet in de applicatie (besluit gebruiker 5 nov 2026).
    - **Label**: `StatusLabel`, een pil met een getint vlak. De toon draagt het oordeel (groen, geel, rood); grijs is
      neutraal en lintblauw zegt waar iets over gaat. Een label heeft geen hover en is nooit een `button` of `Link`.
      Varianten:
      - `klein`: midden in een regel tekst;
      - `rekbaar`: een lange inhoud die afkapt, zoals het onderwerp boven het invoerveld;
      - `KlasseLabel`: een JAS-klasse die alleen informeert;
      - `Tag`: een technische waarde, in monospace.
      Een eigen label-pil faalt in `app/knoppen.test.ts`. Kleurtabellen zijn tonen (`STATUS` in `lib/status.ts`).
    - **Knop** (één knop door de hele app, besluit gebruiker 17 dec 2026): de rechthoek van *Nieuw gesprek* in twee maten,
      `rounded-kaart` (md) en `rounded-knop` (sm, de vorm van *Valideren* en *Openen*), met een zachte schaduw. Er is geen
      kleinere rijactie (xs) en geen knop zonder rand (ghost) meer: *Annuleren* en elke tweede handeling is
      `secondary`. Bij hover wordt de rand lintblauw en de schaduw dieper.
    - **Een beslissing is een knop met tekst, zoals *Openen* · *Verwijderen*** (besluit gebruiker 17 dec 2026):
      `variant="akkoord"` (akkoord, klopt nog, valideren, overnemen) heeft de blauwe tekst van *Openen*,
      `variant="afwijzen"` (afwijzen, verwerpen, uitsluiten) kleurt rood zoals `VerwijderKnop`. Geen groen. Met een tweede
      klik is het `BeslisKnop` (*Akkoord?* blauw gevuld, *Verwijderen?* rood, `SCHERP`).
      De knoppen van een blok staan als gelijke delen in één rij, `KnopHelften` (*Valideren* · *Heropenen*, *Akkoord* ·
      *Afwijzen*, bij een relatie ook *Verwijderen*/*Wissen*; niet los rechtsboven). Passen ze niet naast elkaar, dan
      vallen ze onder elkaar, elk over de volle breedte (melding gebruiker 17 dec 2026).
    - **Icoonknop**: `IcoonKnop`/`ICOON_KNOP` (vorm `ICOON_VORM`), een vierkant van 32px in dezelfde vorm, alleen voor
      gereedschap: ⋯, bewerken (het potlood), ‹ ›, sluiten. Geen icoon voor een beslissing. De enige ronde knop is de
      verstuurknop van het invoerveld.
    - **Kiezen**: `FilterChip`, een kleine rechthoek. Gekozen is lintblauw gevuld.
      Chips staan altijd in **`KeuzeRij`** (7 nov 2026, melding van de gebruiker op een iPhone): één regel, nooit
      wrappen; past hij niet, dan scrolt hij horizontaal, net als de tabs. Geen eigen `flex flex-wrap` om chips heen;
      `app/uitlijning.test.ts` bewaakt het.
    - **Suggestie**: `Suggestie`, de vorm van de voorbeeldvragen in de lege werkplek; `klein` boven het invoerveld.
      Meer dan één onder elkaar staat in **`SuggestieRij`** (7 nov 2026): op een telefoon elk over de volle breedte, met de
      tekst links; vanaf `sm:` gecentreerd naast elkaar. Boven het invoerveld is het één rij die zijwaarts schuift.
    - De JAS-klasse op de reviewkaart is een knop in de kleur van de klasse: een rechthoek met ▾ en een hover-rand.
    - `app/knoppen.test.ts` bewaakt het voor de hele app: een element met `focus-ring` (elke knop en link) is nooit
      `rounded-full`. Alleen de verstuurknop van het invoerveld is rond, als hoofdactie van het gesprek zoals bij Claude.
      Ook een sluitknop (✕) of icoonknop is een afgerond vierkant (`rounded-knop`). Een teller, voortgangsbalk of
      avatar mag rond blijven: die is niet klikbaar;
  - **een overzichtskaart is `OverzichtKaart`** (generieke componenten, 15 nov 2026, `components/ui/Pagina`): de titel is de
    link en kapt af (de volle naam in de tooltip), de status rechtsboven, `sub` eronder, en onderaan `KaartActies`. Het
    raster is `OverzichtRaster`, het laden `OverzichtSkelet` (kaarten in het raster, zodat de pagina niet springt).
    `components/ui/overzicht.test.ts` en `app/uitlijning.test.ts` bewaken het;
  - **een object heeft één status** (besluit gebruiker 16 dec 2026, `lib/status.ts`; `app/status.test.ts`): de api geeft
    `stand: {status, reden}` en de webapp toont hem met `StandLabel` (op een kaartje via `OverzichtKaart stand`, met de
    reden van *Te doen* als gele regel onderaan, boven de knoppen). Geen eigen statustabel of tweede statuspil ernaast, geen eigen "Te doen"; een
    kenmerk (Generiek, Beleidsregel) staat in de ondertitel. De chips komen uit `statusFilters(soort)` en sluiten elkaar
    uit; de woorden en tonen in `lib/status.ts` zijn een kopie van `api/app/weergavestatus.py` (drift-test);
  - **de actierij van een overzichtskaart is `KaartActies`** (7 nov 2026): *Openen* (`knopKlasse("secondary", "sm")`)
    en `VerwijderKnop` als twee gelijke helften (`KnopHelften`). `VerwijderKnop` deelt vorm en maat met `Button`
    (`knopVorm("sm")`). `app/uitlijning.test.ts` bewaakt het;
  - **kaarten zijn één familie**: `rounded-kaart`, een lichte rand en `shadow-zacht`; klikbaar met `KLIK_KAART`
    (`components/ui/Pagina`: een lichte lift, een lintblauwe rand en `shadow-kaart` bij hover, zoals het
    artefactkaartje in het gesprek) – de tellers, de artefactkaarten en de drie overzichtskaarten. Een rij die een eigen
    vak is (`RIJ_KADER`, `ObjectRij`) heeft dezelfde vorm, zonder gekleurde linkerrand. Een lijst rijen die openklappen is
    `GroepRij` in `GROEP_LIJST` (`Groep`): het tabblad Markeringen en de review van een annotatie (17 dec 2026);
    markeringen per term zijn `MarkeringTermen` met `TermRegel` en `MarkeringKeuze` (Begrippen › Markeringen, *Passages
    toevoegen*, Afleidingsregels › Markeringen; `app/markeringTermen.test.ts`), de handelingen erop `TermHandelingen` met
    `TekstStap`/`KeuzeStap`, en meer termen tot één geheel `SamenMaken`;
  - **een beslissing met een tweede klik in een rij** is `BeslisKnop` (`components/ui/BeslisKnop`, tot 17 dec 2026 het
    icoon-idioom `IcoonBevestig`): *Akkoord* of *Verwijderen* als knop met tekst, die bij de eerste klik groen *Akkoord?*
    of rood *Verwijderen?* toont; de tweede voert uit (een `BevestigKnop`, dus ontwapenen na een paar seconden, bij blur
    of met Escape). Voor voorbeelden, passages, relaties en het akkoord in de review;
  - **bewerken gaat overal ter plekke** (4 nov 2026, naar het voorbeeld van Claude: een bericht aanpassen;
    `components/ui/Bewerkbaar`): *Bewerken* (`BewerkKnop`, een icoonknop met het potlood, "… bewerken" als naam en tooltip; 17 dec
    2026) staat bij het blok of de rij zelf,
    de tekst wordt op dezelfde plek een invoerveld, en daaronder staan *Annuleren* · *Opslaan* als gelijke helften
    (`BewerkVoet` op `KnopHelften`, besluit gebruiker 17 dec 2026).
    Escape annuleert, Ctrl/⌘+Enter slaat op, Enter in een veld van één regel ook (`useBewerken`, `lib/bewerken.ts`);
    opslaan zonder wijziging is annuleren (ook voor de eigenaar, `onAnnuleer`). Verplichte velden gaan in het predicaat
    `kan` van `useBewerken`, dat knop én sneltoets bewaakt: geef `BewerkVoet` dan `gewijzigd={b.magOpslaan}`, geen eigen
    `b.gewijzigd && …` ernaast;
    wat onbewaard openstaat meldt zich bij de bewaker. Geen venster om tekst te bewerken. De gegevens van een werkgebied bewerk je op het
    artefact Dossier (`GegevensFormulier`, de startactiviteiten); het overzicht (*Dossier* bij elk blok)
    verwijst daarheen en de kop bewerkt niets (8 dec 2026; de knop *Dossier* in de kop is weg sinds 9 dec 2026). `?bewerk=1` opent het formulier nog meteen. Een keuze die meteen geldt (klasse,
    rol) en een selectie in een boom (*Bronnen koppelen*) vallen erbuiten. `app/knoppen.test.ts` bewaakt het;
  - **exporteren is alleen het rapport van het werkgebied, als PDF of JSON** (besluit gebruiker 9 dec 2026): bovenaan in het menu ⋯ van
    `ProjectKop`: één regel *Exporteren* die in het menu openklapt naar *PDF* en *JSON* (`ExportRegels` in `ExportKnop.tsx`,
    met `WERKGEBIED_EXPORT_FORMATEN`), zoals *Verbruik resetten* in de regel zelf verandert. Geen tweede PDF-keuze. Geen exportknop of exportmenu op een andere pagina, in een paneel of in *Groot bekijken*,
    en geen Markdown: `app/knoppen.test.ts` eist dat `ProjectKop` de enige gebruiker van `ExportRegels` is. De
    exportroutes van de api blijven bestaan (rapport, MCP), de werkplek biedt ze niet aan;
  - **menu's** delen één rijstijl (`components/ui/Menu`: `MENU_RIJ`, `MENU_PANEEL`);
  - **⋯ staat op mobiel rechts boven de hoofdknoppen** (besluit gebruiker 6 nov 2026, `KleineActies` in
    `components/ui/Pagina`). De hoofdknoppen blijven op mobiel onder elkaar op
    volle breedte. Vanaf `sm:` staat alles in één rij, met ⋯ als laatste. `app/knoppen.test.ts` bewaakt het, en
    `scripts/test-werkgebieden.mjs` meet het op 390, 768 en 1280 px;
  - **het menu ⋯ is overal hetzelfde** (5 nov 2026, `components/ui/MeerMenu`):
    - plekken: werkgebied (kop), deelvraag, bron, gesprek (kop en zijbalk);
    - de knop is `MeerKnop`, een icoonknop van 32px, even hoog als *Bewerken* en de knoppen ernaast;
    - het paneel is `MENU_PANEEL`;
    - een gewone regel is `MenuKnop`, met een icoon ervoor;
    - een keuze die meteen geldt (de rol van een bron) is `MenuKeuze`, met een vinkje;
    - *Verwijderen* staat onderaan, rood, met een prullenbak (`MenuVerwijder`), en een tweede klik bevestigt. Een
      gesprek gebruikt daar `MenuKnop gevaar`, omdat het eerst archiveren aanbiedt, en een annotatie ook, omdat haar
      venster noemt wat er verloren gaat (`VerwijderBevestiging`);
    - geen losse knop in een menu, en *Bewerken* staat niet in het menu maar bij het blok;
    - `app/knoppen.test.ts` bewaakt dat het icoon ⋯ alleen in `MeerKnop` staat;
    - een `Groep` heeft geen `overflow-hidden`, want dat knipt het menu van de onderste rij af;
  - **`Select`** heeft een eigen chevron (`appearance-none`) en dezelfde maat en focus als `Input`;
  - **elk zijpaneel** heeft dezelfde kop (`components/ui/PaneelKop`; één vaste indeling sinds 8 nov 2026, melding van
    de gebruiker: de annotatiekop stond in drie rijen met twee uitlijningen). Hoogstens twee rijen, nooit wrappend:
    - rij 1: soort en titel (afgekapt), rechtsboven het kopgereedschap in vaste volgorde: ⋯ (`MeerMenu sm`) en dan de
      knoppen van de plek (zie *De bediening van een paneel* hieronder). De pagina staat als *Openen als pagina*
      (`data-naar-pagina`) bovenaan in ⋯;
    - rij 2, alleen als er iets is: de status links (`status`: een `StatusLabel`, eventueel met "revisie n") en
      hoogstens één hoofdactie rechts (`hoofdactie`, `knopKlasse("secondary", "xs")`; de annotatie: *Annotatie accorderen*);
    - in het menu ⋯ (`menu`): de zeldzame handelingen van de soort, onderaan rood *Verwijderen* (`MenuVerwijder`). In een
      paneel van 360 px passen ze niet naast de status. Zonder pagina en zonder handeling is er geen ⋯ (geen leeg menu);
    - een inhoud die zijn eigen object laadt (`WerkgebiedInhoud`, `BegripCompact`) zet zijn stand en menu in de kop met
      `usePaneelKopVulling`; de schil zet er `PaneelKopVuller` omheen. Geen kopregel in de inhoud;
    - de slots `onder` (één regel: de reeks, de versie) en `balk` (de weergaven Tekst | Graaf) staan eronder;
    - de annotatie heeft die kop via `AnnotatieKop` (in `ArtefactInhoud`) op de tab Tekst én op de graaf, dus hij springt
      niet bij een tabwissel; de annotatiepagina `/annotaties/node` is hetzelfde paneel. Op die pagina (`opPagina`) is
      *Vraag Lex* de blauwe *Bespreek met Lex* (`VraagLexKnop primair`) en *Annotatie accorderen* even groot (`sm`), zoals de
      kop van elke andere detailpagina (9 dec 2026). Een pagina met `PaginaKop` houdt `KleineActies` (⋯ met verwijderen;
      de regel, het scenario en het begrip).
    `app/paneelKop.test.ts` bewaakt het; `scripts/test-paneelkop.mjs` meet elk paneel op 375, 400, 768, 800 en 1280 px en
    op touch (44 px). Geen paneel bouwt een eigen kop of sluitknop. Het
    `lex`-slot gebruikt alleen nog het annotatiepaneel; de werkgebiedpanelen hebben *Vraag Lex* in de kop (`vraag`, ontdubbelen PR 5).
- **Symbolen zijn iconen, geen tekens.** `components/ui/Icoon.tsx` levert chevron, waarschuwing,
  vinkje, ruit en cirkel als inline SVG (`1em`, `currentColor`). Het font laadt alleen de
  latin-subset van Fira Sans (`app/fonts.ts`), dus tekens als `▾ ◇ ▸ ⚠ ✓ ← ○` vallen terug op het
  systeemfont en ogen per platform anders; emoji worden door het besturingssysteem in eigen kleuren
  getekend. `·` (U+00B7) zit in de subset en mag. Uitzondering: tekst die als **inhoud** wordt
  opgeslagen (de foutmelding die als chatbericht de geschiedenis in gaat) kan geen component dragen;
  daar staat een woord.
- **Kleur betekent iets, of hij hoort er niet.** Kleur is voor wat een oordeel draagt
  (aandacht-badge, JAS-badges, accentrand). Knoppen volgen de app: primair lintblauw (`bg-accent`),
  tweede keuze outline – geen volvlak statuskleuren.
- **Lijsten zijn rijen met een scheidingslijn, geen stapel boxen** (F3a, `components/ui/Lijst.tsx`):
  `Sectie` (kop, telling, toelichting, acties; geen rand) – met dezelfde kop als `Kaart`, `BlokKop` (7 nov 2026: de
  acties rechtsboven op elke breedte, want een kopactie is klein; een hoofdknop hoort in een `ButtonRow` eronder),
  `Lijst` + `LijstRij` (titel, meta, status
  rechts, acties eronder), `Voorstel` (een voorstel van Lex: gele rand links mét de tekst "Voorstel van
  Lex"), `StatusLabel` (pil met tekst; `toon` groen/geel/neutraal alleen als hij een oordeel draagt) en
  `Regels` + `Regel` (naam en waarde, zoals de samenvatting op de vraagkaart). Het voorbeeld is de
  vraagkaart. Geef een rij geen negatieve marge: de scheidingslijn loopt dan buiten de kolom. In gebruik
  bij de werkgebieden (deelvragen, kandidaten, bronselecties); de rest van de app volgt later.

## De beurt is van de server, niet van dit tabblad

Een beurt draait als **run** bij graph-qa (`POST /api/annotatie/run` → `startRun`); de werkplek kijkt
mee (`volgRun` op `/api/annotatie/run/[id]/events`). Van gesprek wisselen, naar `/annotaties` lopen of
herladen breekt hem niet af. De beurt van een venster is **`useBeurt`** (`lib/useBeurt.ts`): één fase
(`lib/beurtFase.ts`: rust, starten, volgen, herstellen, met `stopt`), synchroon in een ref bijgehouden, zodat twee
Enters in dezelfde tick geen twee beurten starten (`claim`). Wat het scherm met een beurt doet geeft `WerkplekClient`
mee (`beurtScherm`). Regels:

- **Unmount koppelt alleen los.** De cleanup van `useBeurt` aborteert de kijker, niet de run.
  Een `AbortError` in de lus (`volgTotEinde` in `lib/beurtLus.ts`) is daarom géén einde (`losgekoppeld`): niets bewaren, het antwoord komt later.
- **Bij binnenkomst haak je weer aan** (`beurt.hervat` na de hydratatie): loopt er nog een beurt, dan
  komt hij vanaf `seq 0` terug. Alleen bij status `loopt` – een afgeronde beurt staat al in de
  gehydrateerde geschiedenis, en twee keer tonen is erger dan missen.
- **Stoppen is een verzoek** (`stopRun`), geen dichtvallende socket. De agent stopt op een nodegrens,
  dat kan tientallen seconden duren; de knop blijft daarom in de `stopt`-stand. Stoppen vóór de
  voorstellen levert er nul op, en het bericht zegt dat.
- **Een run kan onbekend zijn als je terugkomt** (opgeruimd, of een agent zonder database; op Azure staat
  het register in Postgres). `lib/lopendeRun.ts` onthoudt per gesprek
  welk run-id er liep; `standVanVorigeRun` bepaalt dan of de beurt gewoon is afgerond (het bericht met
  dat `run_id` staat in de geschiedenis) of echt verdwenen is. Alleen in dat tweede geval komt er een
  melding; zonder die controle zou elke normale afloop als "afgebroken" gemeld worden.
- **Een weggevallen verbinding is geen mislukte beurt.** Bij een deploy wordt de frontend-container
  vervangen terwijl de run doorloopt. `volgTotEinde` haakt daarom opnieuw aan – één `while`-lus per run, geen recursie – zonder
  pogingen-cap, met oplopende wachttijd (`naEenGebrokenStream`, `herstelWachttijd`: 1,5 tot 15 s). De
  uitleg staat bij `naEenGebrokenStream` in `lib/lopendeRun.ts`.
- **Alleen `done` sluit een beurt.** graph-qa eindigt elke run met precies één `done` (met `uitkomst`:
  klaar, mislukt of gestopt; `runstore.sluit_af`, en `volg` bij een afgebroken run). Een stroom die sluit
  zonder `done` is een verbroken verbinding: `verwerkSseStroom` gooit, en `volgTotEinde` haakt opnieuw aan.
- **De uitkomst staat op het bericht** (`Bericht.uitkomst`, `parseUitkomst`): een mislukte beurt toont live en
  na herladen dezelfde melding (`BeurtUitkomstBlok` in `ThreadRij`), gestopt zegt de tekst zelf.
- **Bij een 409 op `startRun`** (er loopt al een beurt op dit gesprek) haakt de client aan bij die run
  in plaats van te falen: twee gelijktijdige beurten schrijven door elkaar in het agent-geheugen.
- **De agent schrijft weg, de werkplek nooit.** graph-qa legt elke afloop vast en stuurt vlak vóór het einde
  een `opgeslagen`-event met het `annotatie_doel` (de bronnode); de client opent dan de weergave
  (`toonVastgelegdeBeurt`). Zet er geen tweede schrijfpad vanuit de browser naast: bij gedeeltelijk falen
  levert dat een tweede annotatie op, en het `run_id` van zo'n bericht houdt het echte antwoord tegen. De ene
  uitzondering is de fout als `startRun` zelf mislukt: dan is er geen run en dus geen server die kan schrijven.
  Een eigen markering van de jurist is een andere handeling (`POST elementen` in `NodeAnnotatiePaneel`). Een
  graph-qa zonder API-koppeling meldt zelf met een `error`-event dat niets is vastgelegd (`agent/beurt.py`).
- **Tokens komen hooguit één keer per frame binnen** (`frameplanner` in `lib/beurtStroom.ts`, per poging in `useBeurt`). Wat een poging ophoopt is één `StroomStand` (`stroomReducer`); elke poging begint leeg, en `afronding` beslist het einde.
- **Runs buiten het open gesprek zijn zichtbaar** (E6, `lib/runStanden.ts`, `useRunStanden` in `WorkbenchShell`): de
  sidebar toont per gesprek de stip `components/ui/GesprekStatus` (*Lex is bezig* / *Nieuw antwoord*) en de tab heet
  `Bezig · …` of, bij een antwoord in een verborgen tab, `Klaar · …` (`lib/tabTitel.ts`). Bron: `GET
  /api/annotatie/run?actief=1` (graph-qa `/v1/runs?actief=true`). Peilen bij laden, focus, zichtbaar worden en
  `verversSignaal`; elke 5 s alleen zolang er een spoor is (`wa_lopende_run`, of een run die nog liep). Het register
  `wa_runs_gezien` staat in `localStorage` (try/catch); een run in het open gesprek telt als gezien. Geen
  browsermeldingen. Browserregressie: `scripts/test-runstanden.mjs`.

**Identiteit is een vertrouwensgrens.** De BFF zet `X-User-Id` uit de sessie op alle run-routes en
verifieert bij het starten eerst bij de API of het gesprek van deze gebruiker is. `conversation_id` is
ook de thread_id van het agent-geheugen: zonder die controle kan een vreemd gespreks-id (dat in de
URL van de werkplek staat) andermans historie lezen of er een vraag in injecteren. Er is daarom
**één weg naar de agent**: elk pad dat een `conversation_id` aanneemt, verifieert eerst bij de API van
wie dat gesprek is, zoals `app/api/annotatie/run/route.ts`. Zet er geen tweede ingang naast.

## Foutafhandeling in de werkplek

- **Foutmeldingen via `foutTekst` uit `lib/api.ts`, nooit via `e instanceof Error`.** Een `ApiError`
  is een object-literal, dus die test is altijd onwaar en vervangt elke serverreden door een
  generieke zin.
- **Niets faalt stil.** Het artefact openen toont een laadstand en bij een fout een `Melding` met
  *Opnieuw proberen* (`NodeAnnotatiePaneel`, met `LaadStand` uit `components/ui`). Een mislukte beslissing landt in de
  `Melding` van het artefact (`ArtefactInhoud.beslis`/`wis` vangen), niet als chatbericht.
- **Na een uitrol: "Lex is bijgewerkt"** (`lib/nieuweBuild.ts`, 2 dec 2026). De nieuwe container heeft de
  `_next/static`-chunks van de vorige build niet meer, dus een tabblad dat openstond krijgt een 404 op een worker, een
  `next/dynamic` of een `import()`. `herkenNieuweBuild` vergelijkt dan de build van de bundel (`NEXT_PUBLIC_BUILD_ID`, gezet
  in `next.config.mjs`) met `/api/build` (publiek, zonder upstream) en maakt er een `NieuweBuildFout` van; alleen als de
  server niets zegt, telt de tekst van de fout (`isNieuweBuild`). Getoond als één `NieuweBuildMelding` met *Herladen*: op
  het graafcanvas (de layoutworker in `lib/graaf/rekenaar.ts`, de tekenaar in `TekenGrens`), in het documentvenster (pdf.js
  en zijn worker), in `LaadStand` (een fout met de tekst `NIEUWE_BUILD_TEKST`), als strook boven de pagina
  (`BrowserFouten`, een onafgevangen `import()`) en in `app/error.tsx`/`app/global-error.tsx`. Een nieuwe plek die code lui
  laadt, haalt zijn fout door `herkenNieuweBuild`. Browserregressie: scenario 5 van `scripts/test-samenhang.mjs`.
- **Een verwijderde annotatie is een toestand, geen fout.** Een bericht verwijst naar zijn annotatie
  zonder foreign key. Een bronnode-annotatie die intussen is verwijderd, meldt het paneel zelf
  (`verwijderd: {op}`), met een neutrale melding zonder *Opnieuw proberen*. De kaart benoemt zichzelf via **`artefact.titel`** in het berichtcontract
  (bij oude berichten `annotatie_titel`; zonder beide: "Annotatie"). Bewust geen cascade server-side: het gesprek is een verslag van
  wat er gebeurde.
- **Het laatste artefact blijft bereikbaar** via een balk boven de chat (titel · *Openen*) zodra het
  paneel dicht is, over de soorten heen (stelde Lex na een annotatie begrippen voor, dan zijn dát het
  laatste werk), ook afleidingsregels.
- **Een knop die een call doet, toont dat.** `BevestigKnop` await't `onBevestig`, staat zolang op
  `Bezig…` en is uitgeschakeld; `AppSidebar`/`AnnotatiesClient` halen een rij meteen weg en zetten hem
  bij een fout terug. Anders is een trage call (de BFF belt bij het verwijderen van een gesprek
  diensten die koud kunnen starten, `minReplicas: 0`) niet te onderscheiden van een klik die niet
  aankwam.

## Prestaties van de thread

**Eén beurt is één `ThreadRij`, en die is een `memo`.** `WerkplekClient` rendert bij elke
toetsaanslag en elk frame van een lopende stroom opnieuw. `components/werkplek/ThreadRij.tsx` krijgt
daarom alleen stabiele props: het eigen item, het eigen document (niet de hele `docs`-map), scalaire
vlaggen en één `acties`-object dat `WerkplekClient` één keer maakt en via een ref naar de handlers van
de laatste render laat wijzen. **Geef een rij geen inline callback of vers object mee**, anders
rendert alles weer. Om de rij zit `.thread-rij` (`content-visibility: auto`, `globals.css`): buiten
beeld slaat de browser layout en paint over. **Een browsertest leest tekst uit de thread met `zichtbareTekst`**
(`scripts/zichtbareTekst.mjs`): `innerText` is leeg zolang de rij buiten beeld staat, en dat hangt af van scrollen en
timing (`test-subagent.mjs` faalde zo af en toe, 17 nov 2026).

## Toegankelijkheid (WCAG 2.2 AA, NLDS-niveau)

- **axe meet het machinaal toetsbare deel** in `npm run test:browser`: `scripts/axe.mjs`
  (`toetsToegankelijkheid(page, scherm)`, tags `wcag2a`/`wcag2aa`/`wcag21aa`/`wcag22aa`) op de werkplek, de
  annotaties, het annotatiepaneel, de werkgebieden en de instellingen. Elke overtreding faalt, zonder drempel op
  ernst; een uitzondering staat in `UITZONDERINGEN` met regel en reden, voor alle schermen tegelijk. axe opent
  een tweede pagina in de context, dus een script dat hem gebruikt maakt zijn pagina via `browser.newContext()`.
  Toetsenbord, focus en aankondigingen meet axe niet: die bewaken de scripts met hun stappen.
- **`text-faint` haalt 4,5:1 op paper, surface en surface-2, niet op een getint vlak** (`bg-lint/10`, de actieve
  gespreksrij): gebruik daar `text-muted`.

- Markeringen in de tekst zijn **`<mark role="button" tabIndex={0}>`** met een `onKeyDown` voor
  Enter/Space: bedienbaar met het toetsenbord (2.1.1) maar **inline**. Een echte `<button>` is
  inline-block en wordt bij een markering over twee regels een rechthoekig blok. Daarbij hoort
  `box-decoration-clone`, anders krijgt alleen het eerste regelfragment een linkerrand.
- **Klikdoelen ≥ 24×24 CSS-px** (2.5.8) via `min-h-[24px]`, met de `coarse:`-variant naar 44px op
  aanraakschermen (AAA 2.5.5, dat NLDS aanhoudt).
- **Dimmen met een vlak, niet met `opacity`** (1.4.3): `opacity` trekt elke tekst en elk label in de rij onder de 4,5:1.
  Een afgehandelde rij (een beslist kaartje, een afgewezen passage) krijgt `RIJ_GEDIMD` uit `components/ui/Pagina`.
  `opacity` blijft voor wat echt uitgeschakeld is (`disabled`, `aria-disabled`).
- **Een vlak dat zelf scrolt is met het toetsenbord bereikbaar** (2.1.1): `{...scrollVlak("naam")}` uit
  `lib/scrollVlak.ts` plus `focus-ring` (het gesprek, de inhoud van het contextpaneel). Een listbox bevat alleen
  opties: een eigen-antwoordveld staat eronder, niet als `<li role="presentation">` erin (`VraagDock`).
- **Het kwaliteitsrapport meet axe op het eindscherm van elk browserscenario** (`scripts/browsertoegankelijkheid.mjs`,
  zie de root-`CLAUDE.md`), met dezelfde regels en dezelfde wachttijd voor animaties als de harde toets.
- **Een uitklapper blijft binnen het scherm.** `components/ui/Popover` meet na het openen en corrigeert
  horizontaal (`lib/popover.ts:klemHorizontaal`); verticaal kiest de aanroeper (`top-full`/
  `bottom-full`). Een paneel dat de kolombreedte moet volgen gebruikt `positie="inset-x-3 …"` met
  `containerClassName="static"` (berichtenbel, gebruikersmenu). `SelectiePopover` hangt aan een
  muispositie en klemt zichzelf via `plaatsPopover`.
- Eén **`.focus-ring`-utility** in `globals.css` (2.4.13, AAA): een dubbele ring die ook op de donkere
  JAS-kleuren opvalt. Gebruik die in plaats van een eigen `focus-visible:outline`.
- **Een element met `tabIndex={-1}` krijgt geen ring** (melding gebruiker 25 nov 2026: een blauw kader om elke staptitel van
  de rondleiding). Zo'n element krijgt alleen programmatisch focus (de staptitel van de rondleiding, het paneel van een
  venster, de hoofdinhoud na de skip-link) en is geen bediening; een programmatische focus na een klik of toets is voor
  de browser toch `:focus-visible`. Dus geen `focus-ring` en wel `outline-none`; een knop houdt zijn ring bij Tab.
  `app/focusRing.test.ts` bewaakt het, `scripts/test-rondleiding.mjs` meet het in de browser.
- Elke beslissing wordt **aangekondigd** via de `sr-only aria-live`-regio in
  `NodeAnnotatiePaneel`; anders is annoteren voor een schermlezer stil.
- **Escape en Tab zijn voor het bovenste venster.** `Dialog` houdt een stapel bij; alleen het
  bovenste venster reageert, en bij sluiten gaat de focus terug naar waar hij vandaan kwam. `Popover`
  en een scherpe `BevestigKnop` vangen hun Escape in de capture-fase af. Lex heeft geen sneltoetsen;
  Escape van het artefact geldt alleen met de focus in het artefact (`focusBijArtefact`).

## Observability

`instrumentation.ts` registreert OpenTelemetry via `@vercel/otel` (alleen met
`OTEL_EXPORTER_OTLP_ENDPOINT`; tracing van route handlers en uitgaande `fetch`). **`@vercel/otel` zet
zelf geen `traceparent` op de request**, dus de keten valt dan stil uiteen in losse traces per dienst.
`lib/trace.ts` injecteert hem: **elke fetch naar een upstream loopt door `metTrace()`**, ook in routes
die hun eigen fetch doen. Zonder OTel is het een no-op.

`lib/logger.ts` is de **server-only** JSON-logger (secret-redactie, `LOG_LEVEL`, `trace_id`/`span_id`),
gebruikt in `proxy.ts`, `lib/server.ts` en de routes die zelf fetchen (de run-events, het agent-geheugen bij gesprekken,
ui-spoor). Nooit importeren in een Client Component, nooit tokens, secrets of inhoud loggen. In vitest
wordt `server-only` gestubd (`vitest.config.ts` → `test/stub-empty.ts`).

**De klik zelf laat een spoor na.** `lib/uiSpoor.ts` → `POST /api/ui-spoor` meldt per handeling
`gestart` en de uitkomst (`metSpoor(...)` om de call). Zo is "ik klik en er gebeurt niets" te
onderzoeken: een klik die nooit een request werd, laat in `proxy()` niets achter. De actienamen staan
in een **gesloten lijst** – een vrije naam zou gebruikersinhoud (een gesprekstitel) de logs in trekken
– en de route weigert al het andere. Gebruik het op mutaties die kunnen blijven hangen, niet op elke
knop. Zie `docs/observability.md`.

## Harde regels per scherm

De uitleg per scherm staat onder dezelfde kop in [`docs/componenten/frontend.md`](../docs/componenten/frontend.md).

- **Werkplek – de Lex-pagina.** Een artefact komt alleen door `parseArtefact` (streng). De titel noemt het object,
  nooit het werkgebied. Twee stores op dezelfde `conversation_id` (api en graph-qa); verwijderen wist beide.
- **Tijdlijn en toolspoor.** Eén spoor per beurt; het tweede blok komt niet terug (`app/eenSpoor.test.ts`). Het
  denkproces klapt nooit vanzelf open.
- **Commando's in het invoerveld.** Een commando ís een suggestie, geen tweede router. Een nieuw lijstcommando is
  een regel in `packages/bronmodel/bronmodel/lijsten.py`. `/` is geen sneltoets.
- **Contextweergave.** De werkplek telt zelf niets; `lib/contextdelen.ts` blijft gelijk aan graph-qa.
- **Bronnen en plugins.** `niet_aangeboden` gaat nooit mee in `bronnen`; laden is geen oordeel (herpogingen).
- **Eigen documenten.** Een document is nooit wettekst. `proxyClientMaxBodySize` blijft op 51 MB. Lees eerst de
  stand van de proefvlag.
- **Brongetrouwheid, sjabloon, overzicht, citaties.** Het blok zwijgt bij gegrond; onbepaald is nooit groen.
  Markeren in de hast-boom, niet in de bron. Een antwoordsjabloon heeft geen kaart, rand of achtergrond; elke
  bloksoort staat in `BLOKKEN`. Geen bronnenlijst bij een overzicht; `parseOverzicht` is streng. Geen chip bij
  twijfel.
- **Annoteren op onderwerp.** Kent de werkplek de bepaling al, geef dan `doel` mee aan `startRun`; een adviesvraag
  draagt nooit een doel.
- **Werkgebied met vraagkaarten.** Een klik is een beurt met `intake_actie`; het bericht draagt `intake_antwoord`.
  Geen tweede invoer voor meer dingen (gebruik `MeerRegels`).
- **Bronselectie per deelvraag, regie, de reeks.** De stand staat bij de api; een bronselectiebeurt blijft een
  antwoord met kaartje. Zonder geldig plan geen regieknop. Een klik in de reeks start nooit een run.
- **Vraag Lex.** De knoptekst staat alleen in `VraagLexKnop`; een vraag-URL komt alleen uit `vraagUrl`. De context
  is één bronnode.
- **Annotaties buiten het gesprek.** Elk scherm met `AppSidebar` geeft `drawerOpen` en `onDrawerSluit` door.
  "Verwijderen", niet "weghalen". Eén inhoud in twee schillen: breid de adapter uit.
- **Werkgebieden.** Een nieuwe api-route vraagt een regel in de BFF-allowlist `isWerkgebiedRoute`. Een mutatie draagt
  de revisie; na een 412 niet stil opnieuw uitvoeren. Geen `?tab=` meer bouwen.
- **Afleidingsregels.** De regeltekst komt van de api; de frontend typt hem nooit na. Hij staat in `RegelZin` (de delen
  van de api, terugval op de markdown); een begrip in een werkgebied is altijd `BegripVerwijzing` (`app/begripVerwijzing.test.ts`).
- **Instellingen › Aanpassingen en de werkplaats.** Eén `AanpassingLijst`. Een tab alleen voor beheerders houdt zijn
  pad onder `beheer/`. Met de vlag `WERKPLAATS` uit is er niets: lees eerst `haalWerkplaatsStand`; onbekend is nooit
  "draait niet"; er wordt niets automatisch samengevoegd.
- **De artefact-werkbank en de reviewkaart.** De bevriezingsregel leeft op de server. Geen sneltoetsen met een letter.
  De enige export is de PDF of JSON van het werkgebied in `ProjectKop`.
- **De samenhangsgraaf.** Geen reducer (`setNodesState`); `worker-src 'self'`; alleen `/graaf` toont de hele
  kennisgraaf.
- **Buiten de schil.** `AuthFrame` voor alles buiten de shell.
- **Berichten en rondleiding.** De stand van de rondleiding hoort bij de api; andere browserscripts zetten de
  rondleiding uit.

**Een nieuwe BFF-route** vraagt: `proxy()` met `metTrace` (§*Observability*), `X-User-Id` uit de sessie, zo nodig
een allowlist-regel, en de contracttests `app/api/bffContract.test.ts` en `lib/api.laagcontract.test.ts`. **Een nieuw
browserscript** (`scripts/test-*.mjs`) hoort in `test:browser` in `package.json`; de shards komen uit
`../scripts/browsertests.mjs` (in de projectroot).

## Regels (niet aan tornen)

- **Token nooit naar de client.** Geen import van `lib/config.ts`/`lib/server.ts` in Client
  Components; geen token in `NEXT_PUBLIC_*`. Nieuwe upstream-calls lopen via een Route Handler.
- **Geen onbetrouwde waarde rechtstreeks in een `href`.** Velden van de agent (`bronreferentie`,
  `verwijzing.doel.target`) kunnen een `javascript:`/`data:`-scheme bevatten; React escapet tekst,
  niet de scheme. Route ze via **`bronHref`** in `lib/url.ts` – één functie voor alle vormen (jci,
  graaf-IRI `urn:bwb:…`, kaal BWB-id, complete wetten.overheid.nl-URL); onbekend → `undefined` ⇒
  platte tekst. Zet er geen tweede helper naast: een graaf-IRI achter `wetten.overheid.nl/` plakken
  komt door de hostcontrole en levert een link naar een 404.
- **Status en headers ongewijzigd doorgeven.** De API bezit het gedrag (409 bij verkeerde state, 429 +
  `Retry-After`, 404 op andermans id); de BFF maskeert dat niet. Eén uitzondering aan de clientkant:
  een **401** betekent "geen geldige sessie", en `parseError`/`nodeError` sturen dan naar `/login`
  (`naarInloggen`). De middleware geeft op `/api/*` zonder sessie daarom een 401 als JSON en geen
  redirect – `fetch` zou die volgen naar de HTML van het inlogscherm.
- **Route-params altijd via `pathSegment`, en die weigert `.`/`..`.** `encodeURIComponent("..")` is
  `..`, en `fetch` normaliseert dat upstream weg: een param kan zo via `/v1/annotatie/lagen/../../…`
  bij elk `/v1/*`-endpoint uitkomen. De middleware weigert zulke paden met 400 (`isPuntSegment` in
  `auth.config.ts`); `pathSegment` en de v2-catch-all zijn het tweede net. Nooit een kale
  `encodeURIComponent` op een param.
- **Admin-pad apart.** `/api/admin/*` → `proxy(..., { admin: true })` → `/v1/admin/*`. Meng de twee
  tokens niet.
- **Login = Auth.js (NextAuth v5), de API is de identiteitsbron.**
  - `auth.ts` + `auth.config.ts`; `proxy.ts` (de Next 16-opvolger van `middleware`) bewaakt elke
    route en stuurt niet-ingelogden naar `/login`. De **matcher** verankert de bestandsextensies op het
    einde en zondert `/api/` daarvan uit, anders valt een route-parameter die op een bestandsnaam lijkt
    (`/api/gesprekken/abc.png`) buiten de gate. `proxy.test.ts` leest het patroon uit de bron; houd de
    matcher een **letterlijke string**, want Next analyseert hem statisch.
    `proxy.ts` geeft `auth()` een eigen handler mee (de CSP), en dan telt in `authorized` alleen een
    `Response`: een `false` negeert next-auth en de pagina rendert gewoon. `proxy.gate.test.ts` draait de
    echte proxy met echte sessiecookies; `auth.config.test.ts` ziet alleen de callback.
  - Inloggen gaat uitsluitend met de userid; e-mail is verplicht en uniek maar geen inlog-identiteit.
    De sessie is een httpOnly JWT-cookie (`AUTH_SECRET`) met `userid` + rol; de Credentials-provider
    verifieert bij de API (`verifyCredentials` → `/v1/auth/verify`). De API bewaart users, hash en
    TOTP; de BFF alleen de sessie.
  - Rollen: **`beheerder`** (beheertabs + `/api/admin/*`) en **`analist`**, afgedwongen in de
    `authorized`-callback (edge) en in de BFF (`/api/admin/*`); het instellingenvenster toont een beheer-tab alleen aan
    een beheerder (`InstellingenVenster`). `/setup` maakt eenmalig de eerste beheerder.
  - **Zelfregistratie**: `/registreren` (`RegistratieClient` → `/api/registreren`) legt een
    *aanvraag* vast, geen account. De API leidt de userid af uit voor- en achternaam en bewaart de
    bcrypt-hash van het gekozen wachtwoord; pas bij goedkeuring in de tab **Aanvragen**
    (`RegistratiesPanel`) ontstaat de gebruiker, met dat wachtwoord. **Afwijzen verwijdert de
    aanvraag** ("Afwijzen en verwijderen"), zodat e-mailadres en volgnummer vrijkomen. Er gaat bewust
    geen e-mail: wie inlogt terwijl zijn aanvraag loopt, krijgt de `code` `aanvraag_open` uit
    `/verify` (afgehandeld in `LoginClient` naast `totp_required`) – alleen bij het **juiste
    wachtwoord**, anders is het een middel om te ontdekken wie een aanvraag heeft.
  - **2FA (TOTP)** is self-service in de tab Beveiliging; inschakelen vraagt het huidige wachtwoord. De
    account/2FA-routes zetten `X-User-Id` uit de sessie, nooit uit browser-input. Voor een beheerder is het
    verplicht: `InstellingenInhoud` toont dan op de beheertabs `BeheerVraagt2fa` (de BFF houdt ze hoe dan
    ook dicht), en `AccountClient` toont een beheerder geen *Uitschakelen* (de api weigert het ook) maar wel
    *Opnieuw koppelen*: wachtwoord plus code van de huidige app, dan de QR van de nieuwe. Bij het koppelen komen de herstelcodes één keer in beeld; `TwoFactorClient` neemt een
    herstelcode aan in hetzelfde veld als de code uit de app. De 2FA-reset staat in het menu ⋯ van
    `UsersPanel` en zet `X-User-Id`, want de api wil weten welke beheerder het doet.
  - Auth.js' eigen routes leven onder `/api/auth/*`; zet daar geen eigen BFF-route bij (daarom
    `/api/setup`, `/api/registreren`, `/api/login-verify`, `/api/login-2fa`). Publieke paden staan in
    `isPublic()` in `auth.config.ts`; vergeet je er een, dan stuurt de gate een bezoeker zonder account
    naar `/login`.
- **Sessie-revocatie en CSRF.** De sessie is rollend: `session.maxAge` = `SESSIE_LANG` (30 dagen,
  cookie-bovengrens) + `updateAge` 1 dag in `auth.config.ts`; de custom `jwt.encode` in `auth.ts` zet de
  effectieve `exp` op 30 dagen bij *Ingelogd blijven op dit apparaat* (`token.rememberMe`), anders
  `SESSIE_KORT` (12 uur). Die ene checkbox op `/login` (default uit) stuurt ook de trusted-device-cookie
  (2FA overslaan); de keuze reist via `sessionStorage` (`wa_login_remember`) naar `/login/2fa`.
  **Een TOTP-code geldt één keer**: `/api/login-2fa` verbruikt hem en de API geeft een 2FA-ticket, dat
  in dezelfde httpOnly cookie als het login-ticket komt; `authorize` stuurt het bij de signIn mee en
  wist daarna de cookie. De node-`jwt`-callback herverifieert elke 5 min (`HERVERIFICATIE_MS`) de
  accountstatus (`getAccountStatus` → `/v1/auth/me`): een gedeactiveerd account invalideert de sessie,
  een rolwijziging werkt direct door. De edge draait de lichte variant zonder herverificatie
  (`lib/server.ts` is node-only); elke `auth()` in Server Components en route handlers herverifieert
  wél, en die 5 minuten zijn de feitelijke revocatiegrens. De `authorized`-callback handhaaft een
  **Origin-check** op muterende `/api/*`-calls (incl. `/api/login-verify`): vreemde Origin → 403,
  zonder Origin valt het terug op `SameSite=Lax`. De cookie-flags staan expliciet in `authConfig`.
- **Tokenbudget zichtbaar en begrenzend.** De stand komt van de API (`/api/account/verbruik` →
  `/v1/verbruik`) en wordt op één plek opgehaald – `WorkbenchShell` – zodat de drie weergaven niet
  uiteenlopen: de meter in het gebruikersblok van `GesprekSidebar`, de strook bovenin de werkplek en de
  blokkade van de invoerbalk in `WerkplekClient`. Verversen gebeurt na elke beurt (`onBeurtKlaar`), met
  60 s als vangnet.
  - **De strook wordt uit de serverstand afgeleid**, niet uit een clientvlag, zodat hij niet blijft
    hangen als hij niet meer geldt. Wegklikken duurt één sessie; bij 100% kan het niet, want dan is het
    de reden dat de invoer dicht is.
  - **De drempel komt van de server** (`stand.waarschuwing`). `WAARSCHUWINGSDREMPEL` in
    `lib/tokenbudget.ts` en `METER_WAARSCHUWING` in `ui/Meter` bestaan alleen voor de meterkleur en
    moeten dezelfde waarde houden als de API.
  - De gebruiker ziet het volledige beeld in de tab **Verbruik** (`VerbruikPanel`); de beheerder stelt
    het beleid in bovenaan de tab **Gebruikers** (`BudgetBeleidBlok`): het budget **per rol**, de
    resetperiode en aan/uit. Een budget per gebruiker bestaat niet. Per gebruiker staat wat zijn rol geeft
    (`budgetHerkomst`), en wie verbruik heeft kan een beheerder resetten in het menu ⋯ (`MenuVerwijder`, twee
    klikken): het journaal blijft staan, de teller begint opnieuw (`resetRegel` zegt wanneer en door wie).
  - **Wijzigen draagt een naam.** `PUT /api/admin/budget`, `PUT /api/admin/budget/rollen/[rol]` en `POST
    /api/admin/users/[userid]/verbruik-reset` zetten `X-User-Id` uit de sessie, naast `proxy(..., { admin: true })`.
- **CSP met een nonce per request, geen inline scripts.** `proxy.ts` zet de Content-Security-Policy
  (`lib/csp.ts`): `script-src 'self' 'nonce-…' 'strict-dynamic'`, zonder `'unsafe-inline'`. Next zet
  het nonce zelf op zijn scripts; lui geladen chunks (`next/dynamic`, sigma) mogen via
  `'strict-dynamic'`.
  - **Geen eigen inline `<script>` en geen `next/script` met inline code**: die krijgt geen nonce en
    wordt in productie stil geblokkeerd. Nodig? Lees het nonce met `(await headers()).get("x-nonce")`
    in een Server Component en geef het mee.
  - **Elke pagina rendert dynamisch** (`app/layout.tsx` roept `auth()` aan); een statische pagina kan
    geen nonce krijgen.
  - `style-src` houdt `'unsafe-inline'`, omdat de server-render `style="…"`-attributen meegeeft en een
    nonce niet voor attributen geldt.
  - `worker-src 'self'`: zonder die regel valt een worker terug op `script-src`, waar
    `'strict-dynamic'` `'self'` ongeldig maakt – en dan weigert de browser de layout-worker van de graaf.
  - De CSP staat **niet** in `next.config.mjs` (dat zet alleen de overige security-headers): twee
    CSP-headers gelden allebei, en een statische versie zou inline scripts weer toelaten.

## Commando's

```bash
cd frontend
npm install
npm run dev          # http://localhost:3000 (API óók op 3000? → npm run dev -- -p 3001)
npm run build        # productiebuild (output: 'standalone')
npm run lint         # ESLint
npm run typecheck    # tsc --noEmit
npm test             # vitest (node-env, geen DOM)
npm run test:browser # Playwright op de echte Next-UI met gemockte BFF (scripts/test-*.mjs)
```

`test:browser` draait alle `scripts/test-*.mjs` na elkaar (de volledige lijst staat in `package.json`), onder meer `test-annotatie-nodes.mjs`, `test-samenhang.mjs`, `test-reeks.mjs`,
`test-toetsen.mjs`, `test-werkgebieden.mjs`, `test-begrippen.mjs`, `test-begripvoorstellen.mjs` en
`test-artefacten.mjs` (de soorten artefacten in de werkplek), `test-bronkandidaten.mjs`, `test-sidebar-groepen.mjs` (spoor G1), `test-detailpaginas.mjs` (spoor G3), `test-contextpaneel.mjs` (spoor G4),
`test-werkgebied-annoteren.mjs`, `test-begrippen-verdieping.mjs`, `test-herbeoordeling.mjs`, `test-begriprelaties.mjs`, `test-begrippengraaf.mjs`, `test-begrippenoverzicht.mjs`, `test-deelvragen.mjs`, `test-vraaglex.mjs` en `test-rondleiding.mjs`, en verwacht een devserver op poort 3109
(`AUTH_SECRET=annotatie-browser-test-only-secret AUTH_TRUST_HOST=true npm run dev -- --port 3109`).
**De nep-api van een browserscript** gebruikt `scripts/nepApi.mjs` (Lex Bench §20.5 stap 2):
- `sse(events)` maakt de stroom in de vorm van graph-qa (`\r\n`, `seq`, desgewenst `ping`), en `stroomInDelen` een stroom die
  halverwege breekt; geen eigen `sse()` in een script;
- een pad dat het script niet nabootst, is een fout: de laatste regel van de nep-api is `onbekend(route, { stil: [...SCHIL,
  ...NIET_NAGEBOOTST], leeg })`, en `controleerOnbekend()` staat vóór de OK-regel. `SCHIL` zijn de aanroepen van de schil om
  elke pagina, `NIET_NAGEBOOTST` de paden die dit script bewust laat liggen, elk bij naam. `NEPAPI_LOG=1` meldt een onbekend
  pad meteen;
- `app/nepApi.test.ts` bewaakt het; de scripts die nog stil terugvallen staan in `NOG_TOEGEEFLIJK`, en die lijst mag alleen
  krimpen.

**Wacht op een toestand, niet op tijd** (`scripts/wacht.mjs`, 3 dec 2026). In de poort draait de browserregressie met
`next dev`, twee preloads en vier shards naast elkaar; wat lokaal in 50 ms klaar is, duurt daar soms een seconde. Gebruik
`totDat(voorwaarde)` in plaats van een eigen `for … waitForTimeout`-lus, `enkel(locator)` waar een element tijdens een
overgang kort dubbel staat (een strikte `waitFor()` faalt dan meteen), en `voerCommandoUit(veld, "/naam")` om een
commando uit te voeren: die wacht tot het menu de regel gekozen heeft voordat hij Enter geeft. Faalt een script in de
poort, dan draait `scripts/browsertests.mjs` het één keer opnieuw; elke herkansing staat als waarschuwing bij de PR en in
de samenvatting van de job. Een herkansing die slaagt is een hapering: los de oorzaak op in het script.

Praat met **`localhost`**, niet met `127.0.0.1`: Next 16 weigert dev-assets aan een andere origin,
waarna de pagina niet hydrateert en elke stap zonder duidelijke fout time-out.
`scripts/test-toetsen.mjs` bewaakt wat alleen in een browser te zien is: een letter beslist niets (geen
sneltoetsen), Escape voor het bovenste venster, focus terug na sluiten, geen herstellus na
een geslaagde beurt, een vraag die blijft staan tijdens het laden, en zelf markeren op een
aanraakscherm (`TOUCH_ENGINE=webkit` voor de Safari-engine, als het systeem die kan draaien).

Lokaal draaien vraagt een bereikbare API en graph-qa plus `.env.local` (zie de README).

**Vóór een commit: `npm test && npm run lint && npm run typecheck`.** De rekenkern staat in `lib/`
zodat hij getest kan worden; de tests overslaan maakt die keuze zinloos. CI
(`frontend-docker-publish.yml`) draait dezelfde drie plus `npm run build`.

### Dekking: wat vitest meet en wat de browser dekt

`npm test -- --coverage` (de poort, voor het kwaliteitsrapport) meet per statement over alle `.ts`/`.tsx` behalve tests,
scripts en config. Lees het totaal niet als één getal: de helft is `components/`, en die dekt vitest bewust niet.

- **Logica** (`lib/`, `app/api/`, `auth.ts`, `proxy.ts`) hoort in vitest. Doel: boven de 85%, met elke nieuwe helper of
  route meteen mee (23 nov 2026: 89,8%). Geen drempel in de poort; het rapport blijft een rapport.
- **Componenten** (`components/`, `app/**/page.tsx`) dekt de browserregressie (`scripts/test-*.mjs`), die vitest niet ziet.
  Niet dubbel testen in vitest; wat een component rekent, hoort in `lib/` (§*Lagen*).
- **Twee contracttests dekken een laag als geheel**, dus een nieuwe route of helper valt er vanzelf onder:
  - `app/api/bffContract.test.ts`: elke route onder `app/api` geeft zonder sessie 401 of 403 zonder upstream, laat een
    analist niet bij beheer, en stuurt de identiteit uit de sessie (nooit de `X-User-Id` van de browser), het token van de
    server en de traceparent (`metTrace`) mee. Een publieke route staat met een reden in `PUBLIEK`;
  - `lib/api.laagcontract.test.ts`: elke helper in `lib/api.ts` en de opslag van `lib/annotatieNode.ts` roept de échte
    route aan (die met de juiste methode bestaat en door haar allowlist komt), alleen op de eigen origin en zonder
    Authorization-header. Dit vangt de pad- en methodefouten tussen de lagen die de browsertests met hun nep-BFF missen.
- Een tijdgrens in een test houdt rekening met de instrumentatie: onder `--coverage` zet `vitest.config.ts`
  `VITEST_DEKKING=1` (v8 rekent dan tot tien keer trager).

<!-- BEGIN:nextjs-agent-rules -->

# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
