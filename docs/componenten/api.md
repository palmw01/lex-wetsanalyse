# Werking van de wetsanalyse-api

Hoe elk onderdeel van de wetsanalyse-api werkt: per domein, keten of scherm het ontwerp, de besluiten en waar het in de code
zit. Dit is een **specificatie die met de code meebeweegt**: wie een onderdeel wijzigt, werkt de beschrijving hier bij.

- De **werkinstructie** (lagen, invarianten, harde regels per onderdeel, commando's) staat in [`api/CLAUDE.md`](../../api/CLAUDE.md).
- **Draaien, configuratie en endpoints** staan in [`api/README.md`](../../api/README.md).

Tot 12 dec 2026 stonden deze secties in `api/CLAUDE.md`; ze zijn letterlijk verhuisd. Verwijzingen in code en docs naar
"`api/CLAUDE.md` §…" vind je hier onder dezelfde kop. Bij twijfel is de code leidend.

## Annotaties: bronnodes

De specificatie is [`docs/architectuur/annotatie-bronnodes.md`](../architectuur/annotatie-bronnodes.md)
(ankers, dekkingsregels, leestools, uitvoeringsspoor); het RDF-model staat in
[`docs/wetsanalyse-workbench/jas-annotatie-ontologie.md`](../wetsanalyse-workbench/jas-annotatie-ontologie.md).
Hieronder wat je moet weten om de code te wijzigen.

- **Een laag hoort bij één canonieke bron-IRI** – een artikel, een lid of een onderdeel. Lagen zijn
  **gedeeld**, niet per gebruiker: wie wat deed staat in `annotatie_v2_audit` en in de beslissingen
  op het element. Elke route vraagt wel een actieve gebruiker (`actieve_userid`).
- **Postgres is de waarheid, RDF een herbouwbare projectie.** Tabellen: `annotatie_v2_state`,
  `_snapshots`, `_lagen`, `_elementen`, `_batches`, `_dekking`, `_audit`.
- **Eén globaal schrijfslot.** `annotatie_v2_store.schrijftransactie` neemt een rij-lock op
  `annotatie_v2_state` (id 1) en serialiseert zo alle kleine schrijfacties, ook over processen en
  replica's heen. Geen process-local locks.
- **Revisies en snapshots.** Elke laag draagt een revisie; schrijfacties sturen
  `verwachte_revisies` mee en krijgen **412** bij een tussentijdse wijziging. De sleutel is de bron-IRI of het
  laag-id (`verwacht_per_bron`; twee sleutels voor één laag met een ander getal: 422 `dubbele_sleutel`). Elke schrijfactie legt
  de snapshot van de bronboom vast; een beslissing of export tegen een andere bronstand geeft
  **409**.
- **Revisiehistorie.** `schrijftransactie` houdt bij welke lagen `_raak` raakte en welke
  auditregels er vielen, en schrijft ná de laatste mutatie (vóór de commit) per laag één regel
  `revisie` met `laag_id` in een eigen kolom. `GET lagen/{laag_id}/revisies` leest alleen die regels.
  Een geweigerde mutatie (409/412) schrijft er dus geen. Geef `_audit` een `laag_id` mee waar de
  regel bij één laag hoort; een regel zonder laag (de `batch`) telt bij elke laag van de transactie.
- **Grenskeuze** (`type: "grens"`, `wijziging: {"optie": i}`): de jurist kiest een van de
  grensopties die de keten voorstelde (`trace.kandidaat.spanopties`). De client stuurt alleen de
  index; `_grens_wijziging` rekent het anker uit de brontekst en daarna loopt het als een `edit`
  (validatie, eigenaar, `edited`, slot). De beslissing legt `voor` en `nieuw` vast.
- **Batches zijn idempotent** op `batch_id` plus payload (`POST lagen/batch`). Een eigen markering
  van de jurist (`POST elementen`) loopt door hetzelfde pad met `mens=True`.
- **De API toetst ankers zelf** (`annotatie_v2_store.valideer`): klasse bestaat, fragment niet
  leeg, elk anker valt binnen het gevraagde bereik, `tekst[start:eind]` van de bronnode is exact het
  ankerfragment en de `bron_hash` klopt, geen dubbele ankers, en de elementtekst is de
  ankerfragmenten in volgorde. De eigenaar van het element volgt uit de ankers
  (`bronmodel.valideer_ankers`), niet uit wat de client zegt.
- **Verouderd.** Wijkt de hash van een geankerde bronnode af van de actuele bron, dan is het
  element verouderd: alleen-lezen (409), telt niet mee bij afronden. De lifecycle blijft staan als
  historie.
- **Opnieuw annoteren ruimt op** (`_vervang_oude_voorstellen`). Een batch met `run.modus == "opnieuw"` en een voltooide
  dekking zet elk element met de eigenaar in het bereik dat van de agent komt, actueel is, geen oordeel draagt en niet
  opnieuw in de batch zit op `vervangen` (`vervangen_in`, auditregel `element-vervangen`); wissen doet hij niet. De
  respons draagt `vervangen` (ids). Komt hetzelfde id later terug, dan leeft het op (`element-hersteld`). Staat het er nog met een andere duiding (`VERVERS`: subtype, toelichting, alternatieven, aandacht, reviewuitleg, grounded), dan ververst de ronde het als niemand erover besliste (`_ververs`, auditregel `element-bijgewerkt` met de velden); een gelijk voorstel blijft byte-gelijk. `vervangen` is
  niet actueel (`NIET_ACTUEEL`, `is_vervangen`): `weergave` en `actuele_elementen` laten het weg (de weergave en de
  inventaris noemen het apart in `vervangen`, `actuele_elementen(inclusief_vervangen=True)` voor wie het wil tonen), net
  als zoeken, werkvoorraad, statistiek, overzicht, afronden en `laag_invoer` (de projectie); `slot_van` en `_beslis_in`
  maken het alleen-lezen; `begrip_store.actualiteit` geeft `gewijzigd`. Een nieuwe lezer van de elementtabel moet
  dezelfde keuze maken. Zie de specificatie §*Opslag en projectie*.
- **Eén definitie van beoordeeld** (`annotatie_v2_contracts`): `BEOORDEELD` (`human_approved`, `edited`, `published`),
  `AFGEHANDELD` (daarnaast `rejected`), `VERGRENDELD` (`AFGEHANDELD` zonder `edited`) en `NIET_ACTUEEL` (`vervangen`).
  Schrijf de lifecycles nergens los uit; `frontend/lib/annotatie.ts` draagt dezelfde waarden en `tests/test_lifecycle_drift.py` bewaakt dat.
- **Relaties tussen markeringen** (ADR-011, `annotatie_v2_relaties.py`).
  - Een relatie hoort bij de laag van de drager: leggen, beoordelen en wissen lopen door het schrijfslot met
    revisie, 412 en audit.
  - De typen en klassenparen komen uit de gegenereerde `jas_relaties.py`; bewerk die niet. Een tijdsaanduiding met een
    subtype *verbijzondert parameter* of *verbijzondert variabele* neemt de relaties van die klasse over
    (`jas_relaties.als_klassen`, de sleutel `verbijzonderingen` in de catalogus; H2:107, M01 h.4 §12): de api toetst bij
    elke relatie het subtype van beide eindpunten. Het subtype kiest de jurist met een `edit` (`jas_subtype`); het moet
    bij de klasse horen (`jas_klassen.JAS_SUBTYPEN`, 422 `subtype_past_niet`), en wisselt de klasse, dan vervalt een
    subtype dat niet meer past (`_herzien_subtype`).
  - **Wat een afleidingsregel afleidt** (besluit gebruiker 18 dec 2026): een element van klasse Afleidingsregel draagt
    `afleidt`, de uitvoer in woorden ("aantal termijnen"); leeg is nog niet benoemd. Alleen die klasse
    (`jas_klassen.afleidt_past`): een voorstel met een uitvoer bij een andere klasse verliest haar stil, een `edit` geeft
    422 `afleidt_past_niet`, en wisselt de klasse weg van Afleidingsregel, dan vervalt de uitvoer (`_herzien_afleidt`).
    Een ronde van Lex mag het verversen (`VERVERS`); de lijstvorm en de inventaris dragen het mee. Zo is een
    afleidingsregel binnen een andere met dezelfde uitvoer als dubbeling te herkennen; met een andere uitvoer mag zij.
  - **Een volgordeplek** (invoer, operand) is uniek per type en eindpunt, en alleen een geldende relatie bezet haar
    (`plek_bezet`, voor de jurist, de keten en heropenen): een afgewezen of vervangen relatie is historie. Een afgewezen
    relatie heropenen op een intussen bezette plek is 409 `volgorde_bezet`.
  - Een gewist element of een verwijderde bepaling neemt haar relaties mee (`wis_bij`).
  - Een impliciete partij (`annotatie_v2_impliciet`) is geen markering. Een nieuwe lezer van de elemententabel
    hoeft haar dus niet te kennen.
  - **Een hele bepaling als eindpunt** (M-1-1): een eindpunt van de soort `bron` (een bron-IRI `urn:bwb:BWBR…`),
    alleen aan de kant naar en alleen bij een type met `eindpunt_bron` (`uitzondering_op`, `toepassing`). `_info` geeft
    de pseudoklasse `jas_relaties.BRON`, geen laag en geen stand; een bron draagt nooit een relatie (422
    `bron_draagt_niet`). De keten stelt haar voor met `naar_bron` in plaats van `naar_ankers`. De dekking van een
    werkgebied noemt in `contextsignalen` een contextbron waarnaar een beoordeelde relatie wijst (L-1-2,
    `werkgebied_deelvragen.contextsignalen`).
  - De weergave draagt `relaties` en `impliciet`.
  - De projectie (schema 4) zet ze in de graph van de dragerlaag (`laag_invoer` levert ze, `bouw_graaf(…,
    relaties=)`). Een directe triple `rel:<type>` komt er alleen bij een beoordeelde relatie; `veranderd` niet,
    want dat hangt af van een andere laag.
  - De graafcontrole meldt `relaties.hangend` en `relaties.kardinaliteit`, diagnostisch en buiten `in_orde`.
  - **Voorstellen van de keten** komen mee in de batch (`Batch.relaties`, `RelatieVoorstel`: `van_ankers`, `naar_ankers`,
    `type`, `volgorde`, `spoor`; graph-qa-proefvlag `RELATIE_VOORSTELLEN`). `annotatie_v2_relaties.leg_voorstellen` draait
    ná de elementen in dezelfde transactie: een eindpunt is het element in `saved` met precies die ankers (twee klassen
    op dezelfde ankers: de catalogus kiest, anders `dubbelzinnig`), daarna `toegestaan`. Vastgelegd als `herkomst:
    "agent"`, `voorgesteld`, `aandacht: "groen"`, met het spoor en `geproduceerd_door` (zonder meting); auditregel
    `relatie-voorgesteld`. Wat niet kan, staat in `relaties_overgeslagen` met een reden (`eindpunt_onbekend:<kant>`,
    `klassen_passen_niet`, `dubbelzinnig`, `eindpunt_niet_actueel`, `laag_afgerond`, `volgorde_bezet`, …), nooit geraden.
    Het id volgt uit de inhoud: een gelijk voorstel blijft gelijk, een afgewezen komt niet terug. Een ronde `opnieuw` met
    voltooide dekking zet oude agentrelaties zonder oordeel in het bereik die niet opnieuw kwamen op `vervangen`
    (`relaties_vervangen`, `relatie-vervangen`); een relatie van de jurist nooit. Een vervangen relatie staat niet in de
    weergave en niet in de projectie; komt ze terug, dan leeft ze op (`relatie-hersteld`). Zonder relaties is de
    vingerafdruk van de batch dezelfde als voor het veld bestond.
  - **Beoordelen per laag** (`POST lagen/{laag_id}/relatiebesluiten`, `annotatie_v2_relaties.beslis_laag`): hoogstens
    500 besluiten over relaties van één laag in één transactie en één revisie, alles of niets (409/422
    `besluit_geweigerd` met de relatie), met dezelfde regels als los (`_beslis_in`). Een los besluit geeft de relatie
    zonder `geproduceerd_door` en `spoor` terug (`compact`). Afronden noemt `open_relaties`: de voorstellen van de keten
    die nog open staan; het blokkeert niet.
  - Zie de specificatie §*Relaties tussen markeringen*.
- **Een oordeel vergrendelt.** Een element in `VERGRENDELD` dat van de agent komt of een oordeel draagt
  (`heeft_oordeel`), accepteert alleen `comment` en `heropen` (`annotatie_v2_store._beslis_in`). Afronden (`zet_status`
  → `geaccordeerd`) kan pas als elk actueel element afgehandeld is en de bron niet veranderde.
- **Een eigen markering heeft een beslissingsregel** (`type: "markering"`, met actor, tijd en klasse), zodat de audit van
  elk element compleet is. Die regel is geen oordeel: de maker mag nog bijwerken en wissen, en de statistiek telt hem niet.
- **De toelichting volgt de klasse.** Wisselt een `edit` de klasse zonder eigen toelichting, dan ging de oude over de
  vorige klasse: ze wijkt voor een zin die dat zegt (`_herzien_toelichting`), en de beslissing bewaart haar in `voor`.
- **`GET weergave?vorm=lijst`** (B-1, `lijst_weergave`): per element alleen wat de jurist beoordeelt (`LIJST_ELEMENT`),
  plus de lagen met hun revisie en de relaties zonder bewijs. Er zijn geen segmenten: de brontekst haal je los op. Dit is
  voor agents en de acceptatie-MCP; de werkplek leest de gewone vorm.
- **`GET weergave?vorm=skelet`** (`regelskelet.weergave`): per afleidingsregel van de bepaling haar skelet (de relaties van
  ADR-011, zonder afgewezen en vervangen) en `gaten` in woorden (geen of meer uitvoeren, geen invoer, invoer zonder volgorde,
  alleen een rechtsobject als invoer). `regelskelet.opbouw` is de ene berekening van het skelet: het rapport
  (`werkgebied_export._regelskelet`) gebruikt haar ook. Wie een skelet nodig heeft, rekent het hier, niet opnieuw.
- **Antwoorden op een besluit zijn klein** (`compact_element`): zonder `trace` en `geproduceerd_door`. De werkplek laadt
  de weergave daarna toch opnieuw. Elk element droeg de hele meting van zijn ronde; **`GET weergave` draagt elke meting nu
  één keer** (`compacte_weergave`, `runs` op `run_sleutel`) en `GET elementen/{id}` geen. De opslag, de export en
  `bouw_graaf` lezen de volledige `store.weergave`: daar hoort de meting bij.
- **Bulk per laag** (`POST lagen/{id}/beslissingen`, `beslis_laag`): hoogstens 500 besluiten in één transactie en één
  revisie, alles of niets (409 `besluit_geweigerd` met het element), met `_beslis_in` als enige pad, dus dezelfde regels en
  auditregels als los. `edit` alleen op klasse en toelichting: ankers kunnen de eigenaar verplaatsen.
- **Wissen van één element** (`DELETE elementen/{id}`) mag alleen voor een eigen, nog niet
  beoordeelde markering.
- **Verwijderen van de bepaling in beeld mag iedereen** (`POST weergave/verwijder`,
  `annotatie_v2_store.verwijder_weergave`): alle lagen op het doel en de bronnodes eronder, met hun
  elementen, in één transactie onder het schrijfslot en met de revisietoets (412).
  - **Naar de prullenbak, niet definitief** (`annotatie_prullenbak.py`, tabel `annotatie_v2_prullenbak`, 24 nov 2026):
    vóór het wissen gaan de lagen, elementen, relaties en impliciete partijen die meegaan, de dekkingsrijen van de
    bronnodes en de artefactversies als één item de prullenbak in. De actuele tabellen en de graaf verliezen ze wel,
    dus geen ander pad hoeft een `verwijderd`-vlag te kennen. De respons draagt `prullenbak: {id, bewaartermijn_dagen}`.
  - **Terugzetten** (`POST prullenbak/{id}/terugzetten`, iedereen, zoals verwijderen) zet de rijen terug met hun eigen
    id's, geeft elke laag een revisie (`laag-teruggezet` in de audit) en projecteert ze opnieuw. Staat er op een van de
    bronnodes intussen een nieuwe laag, dan 409 `nieuwe_laag` met `bezet` en per bronnode de telling van nu; de
    weergave noemt dan `prullenbak.terugzetbaar: false`, en `GET prullenbak/{id}` levert de markeringen van toen voor de
    vergelijking. Een relatie met een drager buiten de bepaling komt terug als die laag en de andere kant er nog zijn.
    Een dekkingsrij van een ruimere bepaling die bij het verwijderen inkromp, blijft ingekrompen (niet `voltooid`).
  - **Bewaartermijn en legen**: minstens `ANNOTATIE_PRULLENBAK_DAGEN` (30); vanzelf gaat er niets weg. Legen is een
    beheeractie: `GET /v1/admin/annotatie/prullenbak` en `POST /v1/admin/annotatie/prullenbak/legen` (zonder id wat
    over de termijn is, met `id` dat ene item, met `alles` alles), met `prullenbak-geleegd` in de annotatie-audit.
  - **De bevestiging** leest `POST weergave/verwijder-impact`: markeringen, hoeveel beoordeeld (`AFGEHANDELD`), historie,
    relaties, en de begrippen en afleidingsregels die ernaar verwijzen (`annotatie_prullenbak.verwijzers`).
  - **Bron verwijderd**: een begripkoppeling of regeldrager met `actualiteit: "verdwenen"` krijgt `bron_verwijderd: {op,
    door, weergave, prullenbak_id}` (`met_bron_verwijderd`, uit de audit `laag-verwijderd`/`element-verwijderd`, dus ook
    na legen en voor wat vóór de prullenbak verdween). `prullenbak_id` is `null` als het item er niet meer is.
  - **De dekking gaat mee**, anders leest Lex de bepaling bij de volgende beurt als "al
    geannoteerd". Een dekkingsrij van een ruimere bepaling houdt haar bereik buiten deze scope en
    verliest `voltooid`.
  - **Een element van een ruimere laag blijft staan.** Valt het met één anker in deze bepaling, dan
    is het daar een verwijzing, geen eigendom.
  - **De audit blijft**: per laag een regel `laag-verwijderd` (met `prullenbak_id`) naast de bestaande regels. Daaruit
    leest de weergave `verwijderd: {op, door}`, zodat een heropend gesprek "verwijderd" toont in plaats
    van een leeg paneel; `prullenbak` noemt het nieuwste item dat de bepaling raakt.
  - **Geen afhankelijkheid van de brongraaf.** De route neemt de bewaarde snapshot
    (`historische_snapshot`); alleen een bronstand die nooit is weggeschreven wordt opnieuw
    opgehaald, en die geeft 409 als hij intussen veranderde.
  - **De graaf direct, de lus als vangnet**: na de commit `graaf_projectie_v2.verwijder_projecties`
    (DROP van de graph plus de registerregels). Hapert GraphDB, dan meldt de respons
    `graaf: "volgt"` en ruimt `verwijder_verweesde_projecties` de wees bij de volgende ronde op.
- **Zoeken** (`annotatie_v2_zoeken.zoek`) haalt kandidaten uit de graaf en **verifieert ze tegen
  Postgres** (manifest van lagen en revisies). Elk filter staat dus twee keer: in `zoek_query`
  (SPARQL) en in de Python-controle – ook de herkomstfilters `herkomst`, `aandacht`, `subtype`,
  `beslist_door` en `met_twijfel` (`_past_herkomst`). `tools/graph-qa/tests/runs/test_contract_drift.py`
  bewaakt dat het toolschema van `search_annotaties` niets vraagt wat `Zoekvraag` niet kent. Een storing of een achterlopende projectie is nooit
  een leeg, succesvol resultaat: de respons draagt `volledig`.
- **Bronboom** (`bron_resolver.resolve_bron`): leest alleen de expliciete BWB-named graph, nooit
  een union met de annotatiegraphs. Zonder `GRAPHDB_URL` of bij een haperende GraphDB geeft de
  router 503; een ongeldige bron-IRI 422.
- **`/verklaringen`** levert `vocabulaire/verklaringen.json`: leesbare namen voor alles wat in een
  `trace` kan staan. Dat bestand en `vocabulaire/jas-vocabulaire.ttl` worden **gegenereerd** door
  `tools/graph-qa/scripts/genereer_jas_vocabulaire.py`; bewerk ze niet met de hand.
  `tests/test_vocabulaire.py` bewaakt dat elke klasse van de API een concept heeft.
- **Elke export is een eigen bestand** (`bestandsnaam.met_tijd`): de naam draagt datum en tijd op de seconde, in Nederland,
  in dezelfde vorm als de Markdown van de werkplek (`bestandsnaam` in `frontend/lib/artefactMarkdown.ts`).
- **Export** (`POST weergave/export`, `annotatie_export.py`): `json` (v4, schema in
  `schemas/annotatie-export-v4.schema.json`, ook op `GET export-schema`; v3 blijft staan als historie), `csv`, `pdf` en `trig`.
  v4 maakt `relaties` en `impliciet` (ADR-011) expliciet, ook als ze leeg zijn. De CSV krijgt per relatie een rij van soort
  `relatie`, met de kolommen `leesvorm`, `relatietype`, `van_*`/`naar_*` (klasse en tekst), `volgorde` en `veranderd` achteraan
  (lifecycle en herkomst in de bestaande kolommen); de PDF een lijst *Relaties* per bepaling (de dragerlaag) en de impliciete
  partijen. Hier staan ook afgewezen relaties, met hun lifecycle, net als afgewezen markeringen.
  `herkomst_regels` zet het spoor om in de leesbare namen uit `verklaringen.json`, met dezelfde
  opzoekregels als `frontend/lib/waarom.ts`. De oude CSV-kolommen blijven vooraan staan; nieuwe komen
  erachter. TriG bouwt per laag met `laag_invoer` + `bouw_graaf`, dus exact wat de projectie schrijft.
- **`/samenhang/antwoord`** (`samenhang_antwoord.py`) is de ketting bij een antwoord: per doel de keten
  erboven, het doel, één niveau eronder, de markeringen daarop (boven `MAX_MARKERINGEN` alleen de telling), de
  begrippen die daar gelden en de uitgaande verwijzingen, zonder broers en zonder klasseknopen. Een wettelijk
  begrip komt uit `bwb:definieertBegrip` en staat er alleen als de term letterlijk in de getoonde tekst staat én
  het doel binnen het geldingsbereik valt (formules in `bronmodel.definities`, op te lossen via de boom; niet op te
  lossen is niet tonen). `komt_voor_in` zegt dus alleen dat de term er letterlijk staat. Een begrip uit een
  werkgebied hangt aan een getoonde markering; in een los gesprek alleen geaccordeerde generieke begrippen.
  `begrippen_beschikbaar: false` bij een haperende graaf, nooit "geen begrippen".
- **`/samenhang`** (`samenhang.py`) geeft drie soorten relaties en niets anders: de bronboom, de
  letterlijke verwijzingen uit de BWB-import (één stap in en uit, max. `MAX_VERWIJZINGEN`) en de
  actuele markeringen. Er wordt niets afgeleid. Een doel buiten de boom krijgt een leesbaar label:
  de naam uit de graaf, anders het anker als dat een naam noemt of het importerlabel een kaal BWB-id
  is, anders dat label; een verwijzing met `betrouwbaarheid` laag heet "… (doel onzeker)". Een markeringsknoop draagt herkomst, aandacht,
  subtype, `beslist_door` en `twijfel` uit het element, zodat de werkplek erop kan filteren. Is het
  doel een **structuurdeel** (hoofdstuk, titeldeel, afdeling, paragraaf), dan is het een overzicht: het
  deel met de structuur en artikelen eronder, zonder leden, onderdelen, markeringen en verwijzingen
  (die horen bij een geopend artikel; anders wordt een hoofdstuk een kluwen van honderden knopen).
  Daarnaast de **relaties tussen markeringen** (ADR-011): `samenhang.jas_relaties` zet `weergave["relaties"]` om in
  lijnen `jas_relatie` (groep `relaties`, met `type`, `leesvorm` – ook in `anker_tekst` –, `lifecycle`, `veranderd`
  en `volgorde`) en `weergave["impliciet"]` in knopen `impliciet` (`impliciet:<id>`, met `klasse`, `label`,
  `toelichting`). Alleen wat is vastgelegd, niets afgeleid; een afgewezen relatie valt weg, en een relatie met een
  eindpunt dat niet in de graaf staat (ander artikel, verworpen, verouderd) ook, geteld in `relaties_weggelaten`.
  `/samenhang/meer` loopt via `samenhangen()` (waar `samenhang()` ook op rust) en krijgt ze dus mee; `/graaf` leest ze in één leestransactie
  (`annotatie_v2_relaties.alle_relaties`), met een impliciete partij alleen als de bronnode van haar laag in beeld is.
  **`/samenhang/meer`** (hoogstens 30 `bron_iri`'s) geeft de samenhang van meerdere doelen in één
  verzoek. De bronrijen komen per regeling uit de cache van `graaf._structuur` (`graaf.lees_rijen`, op `(bwb_id,
  toestandUrl)`), hoogstens `GELIJKTIJDIGE_BRONBOMEN` tegelijk, en de snapshots worden in een thread gebouwd.
  `samenhang.samenhangen` rekent per artikel één keer (leden van één artikel delen het werk), leest de markeringen van
  alle doelen in één leestransactie (`store.markeringen_bij`: alleen elementen, relaties en impliciete partijen, zonder
  dekking of prullenbak) en haalt de verwijzingen per artikel parallel (`GELIJKTIJDIG`). Zo kostte het per doel de hele
  `weergave` (≈2 s op acceptatie), en liep een werkgebied met 22 doelen in vijf regelingen op de 30 s van de BFF.
  Een doel dat niet resolvet staat in `fouten`; een regeling waarvan de bronboom nu niet komt ook, met een eigen melding,
  en de rest komt gewoon (alleen als geen enkele regeling komt: 503). De werkplek vraagt per regeling apart
  (`haalSamenhangen`), zodat één trage regeling niet de hele tab laat falen.
  **`/graaf`** (`graaf.py`, `bwb_id` herhaalbaar, leeg = alle) levert de complete graaf in dezelfde
  `Knoop`/`Relatie`-vorm, zonder tekst (~35 MB JSON voor alles, ~1 MB gzip). Structuur (`haal_bronrijen`) en
  uitgaande verwijzingen (uit de named graph van de regeling, zonder LIMIT) staan per proces in een
  cache onder `(bwb_id, bwb:inhoudHash)`: een herimport met nieuwe inhoud ververst vanzelf.
  Markeringen komen altijd vers, maar licht (`store.graaf_elementen`: zonder meting, van het spoor alleen beslissing en
  twijfel, op Postgres al in de query); de relaties lezen hun eindpunten compact. **De cache wordt warm gehouden**
  (`graaf.lus`, `GRAAF_VERWARM_INTERVAL`, standaard 600 s, ook direct na de start): koud kost de hele graaf tientallen
  seconden, en de BFF wacht er hoogstens 90 s op (`GRAAF_TIMEOUT_MS`). De replica's verwarmen om de beurt (een
  Postgres-advisory lock, `_verwarmslot`), met spreiding op het interval; elke replica houdt wel een eigen cache, want de
  veroudering van markeringen toetst tegen de tekst van de bronboom. **Twee delen** (`deel=wettekst|annotaties`, zonder
  = alles in één antwoord): de wettekst staat per stand al gecomprimeerd in het geheugen (`_WETTEKST`: alleen de gzip-JSON
  plus ids en nodes, geen knopen als dicts) en gaat met `Content-Encoding: gzip` de deur uit; de annotaties zijn klein en
  vers. De werkplek haalt de wettekst één keer per `versie` en daarna bij een wijziging alleen de annotaties
  (`frontend/lib/graaf/data.ts`). Elke bouw logt `graaf_gebouwd` met `duur_ms`, `bytes`, `deel` en `opgehaald`
  (regelingen die vers uit de graaf kwamen: > 0 is een koude bouw). `versie` = hash van de toestanden; daarop
  cachet de werkplek de layout. Een BWB-id gaat letterlijk een query in en wordt strikt gevalideerd.
  Een bronknoop draagt `vindplaats` uit de importer (`bwb:vindplaats`, "Artikel 9.2, onderdeel d") en zijn
  `artikel`/`lid` komen uit de boom (`plaats_in`), niet uit de IRI: die liegt bij de Leidraad. `bron_query` leest
  `vindplaats`, `inBepaling` en het opschrift (`bwb:titel`, als `titel`) op de node, maar `snapshot_id` hasht ze niet
  (`bronmodel.PLEK`): een veld dat later bij de node komt, verandert de snapshot van bestaande lagen niet. Zo ook
  `bron_url` (`bwb:bronUrl`, het anker op de toestandspagina): de enige weg naar de wettekst van een node zonder jci.
  Het label van een deel krijgt zijn nummer (`_label`: de bronboom draagt "Hoofdstuk" en "II" apart);
  bewust hier en niet in `bronmodel`, waar het de snapshot-identiteit van bestaande lagen zou raken.
  **`POST /plaatsen`** (`graaf.plaatsen`, hoogstens 500 `bron_iris`) geeft per bepaling de regeling en het pad
  eronder (hoofdstuk/afdeling/divisie › artikel › lid › onderdeel) met `_label` en `volgorde`, om in de
  werkplek te groeperen (spoor H). De structuur per regeling staat in een eigen cache op `(bwb_id,
  toestandUrl)` (`_structuur`) die `/graaf` deelt; een onbekende IRI krijgt `pad: []`. Alleen het BWB-id gaat
  een query in.
  **`/knoop`** (`knoopinfo.py`, `bron_iri`) geeft wat de BWB-import en de WTI-verrijking verder aan
  één knoop hangen, letterlijk en zonder afleiding: de bekende predicaten in vaste groepen met een
  Nederlandse naam (`FEITEN`: geldigheid – ook die van de regeling erboven –, herkomst, regeling,
  grondslag en bevoegdheid – ook inkomend `heeftGrondslag` –, genoemd in, begrip, vindplaats), de
  `bwb:Verwijzing`-knopen van en naar de knoop (soort, soort doel, pad, betrouwbaarheid: wat een lijn
  in de graaf niet draagt), en **alle** uitgaande triples ruw, zodat er nooit iets ontbreekt. Een
  nieuw predicaat verschijnt dus eerst alleen ruw; geef hem een plek in `FEITEN`. De IRI gaat
  letterlijk een query in en moet `samenhang._IRI` volledig matchen (422); een haperende graaf 503.
  **`/bepaling`** (`bepaling_detail.py`, `bron_iri`; ADR-008 *Detail bij een antwoord*) is wat het paneel naast het gesprek
  over één bepaling toont: plek in de opbouw met opschriften (`graaf.plaatsen` + `bwb:titel`), geldigheid, de verwijzingen
  vanuit de bepaling en haar leden met ankertekst, wie ernaar verwijst (telling, de eerste tien, zonder de bepaling zelf),
  grondslag en bevoegdheid, genoemd in en gedefinieerde begrippen. De vorm staat in `bepaling_graaf_contract.py`
  (`Structuurdeel`, `Verwijzing`, `Telling`, `BepalingDetail`), de ene graaflezing per bepaling die het werkgebiedrapport
  deelt (ADR-009). De opschriften, de uitgaande verwijzingen en de tellingen komen uit `bepaling_graaf.lees`: de bepaling met
  `met_inkomend=True`, haar leden en onderdelen zonder (één telquery, niet één per lid). Alleen wie ernaar verwijst, de
  geldigheid en grondslag/bevoegdheid/genoemd in leest het endpoint zelf: dat wil het rapport niet. `detail_uit` is puur; een
  haperende graaf geeft `beschikbaar: false` met status 200, nooit een leeg detail. De herkomst voor de kop van het
  bronvenster: `vindplaats.jci` komt uit `owl:sameAs` mét de toestand die de graaf draagt (`&z=…&g=<geldig_vanaf>`), zodat
  de link de versie opent die het paneel toont; een `id:`-divisie zonder jci-vorm krijgt geen verzonnen jci. Daarnaast
  `bwb_id` en `url` (`bwb:bronUrl`, anders `owl:sameAs`).

### Reviewstatistiek

`annotatie_statistiek.rapport` telt over element-dicts wat juristen met de voorstellen deden: de
zwaarste beslissing per element, per klasse en per model (`geproduceerd_door`), de
klasse-verschuivingen (uit `voor` en `wijziging` van een edit – `beslis` legt `voor` daarvoor vast)
en per aandacht-niveau hoe vaak de jurist corrigeerde. Twee ingangen op dezelfde functie:
`GET /v1/admin/annotatie-statistiek` (de `limit` laatst gewijzigde lagen, achter het admin-token
omdat het een meting van de agent is) en `scripts/statistiek.py` over JSON-exports. Aggregeren
gebeurt in Python, want de elementen staan als JSON en de tests draaien op SQLite.

## Werkgebieden

`werkgebieden.py`, `werkgebied_store.py`, `werkgebied_inventaris.py`; het ontwerp staat in PLAN
spoor D (*Werkgebied als node*).

- **Het thema is een TOOI-URI** (spoor I6, `app/tooi.py`): `thema` komt uit de snapshot van tooitop
  (`tooi_themas.json`, CC0, met bron en datum); een ander thema geeft 422. `GET …/thema-voorstel` stelt
  zonder model thema's voor uit de WTI-rechtsgebieden van de regelingen van de bronnen (een kleine
  afbeeldingstabel, `RECHTSGEBIED_THEMA`); zonder graaf een lege lijst.
- **De startactiviteiten a–c** (G8, plan methode-gaten fase 4 §8): `aanleiding_code`, `doel_codes` en `typologie` zijn
  codes uit de skill (`references/startactiviteiten.json`, gegenereerd in `app/jas_startactiviteiten.py`; een andere code
  geeft 422), naast de tekst. `activiteiten` is de set van de jurist (`{gekozen, redenen}`), `null` = nog niet gekozen.
  Het advies hangt alleen af van de aanleiding en wordt niet bewaard: `GET` geeft `activiteiten_advies`,
  `activiteiten_afwijkingen` en `activiteiten_zonder_reden`. Een reden bij een afwijking van het advies is optioneel (besluit
  gebruiker 10 dec 2026); `activiteiten_zonder_reden` noemt de afwijkingen zonder reden, ter informatie. De
  typologie verandert het advies niet. Het rapport (schema v4, additief) zet de set in de verantwoording, met `geldt`
  (`gekozen`, `advies` of `alles`): de set die de regie van Lex volgt (graph-qa `regie/werkvolgorde.geldende_set`).
- **Gedeeld**, zoals de annotaties: elke actieve gebruiker ziet en wijzigt alle werkgebieden; wie
  wat deed staat in `werkgebied_audit` (alleen inserts).
- **Eén schrijfpad per mutatie** (`werkgebied_store._gewijzigd`): rij-lock op het werkgebied
  (`FOR UPDATE`), `verwachte_revisie` → 412 `{fout: "revisie_conflict", revisie}`, revisie +1,
  auditregel. Het annotatieslot (`annotatie_v2_state`) blijft erbuiten: een werkgebied schrijft
  geen annotaties.
- **Aanmaken vanuit het gesprek is idempotent** (activiteit 1): graph-qa stuurt de `intake_id` mee,
  en een tweede `POST` met dezelfde id geeft hetzelfde werkgebied terug (unieke index
  `ux_werkgebieden_intake`; de race tussen replica's vangt de `IntegrityError`). Zonder `intake_id`
  is elk verzoek een nieuw werkgebied.
- **Het gesprek komt mee** (15 nov 2026): graph-qa stuurt ook `gesprek_id`, en de api zet dat gesprek onder het nieuwe
  werkgebied (`koppel_gesprek` in `werkgebieden.py`): alleen een eigen gesprek dat nog los staat, anders blijft het
  zoals het is. Het veld wordt niet bij het werkgebied bewaard. Zo hangt de koppeling niet af van de werkplek in de
  browser (een beurt via de acceptatie-MCP liet het gesprek los staan).
- **Het dossier** (spoor F, F2): naast naam, analysevraag en afbakening draagt een werkgebied
  `aanleiding`, `context` en `doel` (startactiviteit a van de Leidraad) en een `praktijkvoorbeeld`
  (activiteit 1b), elk vrije tekst; wijzigen loopt door hetzelfde schrijfpad. Bij het aanmaken mogen
  `deelvragen` (`{vraag, herkomst: analist|lex}`) mee: actief, op volgorde, één keer per genormaliseerde
  vraag, in dezelfde transactie; de auditregel `aangemaakt` telt ze. Lex gebruikt dit dossier als
  context voor elk voorstel (graph-qa).
- **De praktijkvoorbeelden zijn een lijst** (G7, plan methode-gaten fase 2b): `praktijkvoorbeelden: [{id, tekst,
  meest_gangbaar}]`, van gangbaar naar zeldzaam (kolom `werkgebieden.praktijkvoorbeelden`). `praktijkvoorbeeld` blijft de
  tekst van de eerste (`werkgebied_store.praktijkvoorbeelden_bij`, één schrijfpad), zodat graph-qa, de intake en de
  bronselectie het oude veld blijven lezen. Een PATCH met `praktijkvoorbeelden` vervangt de lijst (een bekend id blijft
  dat voorbeeld), een PATCH met alleen `praktijkvoorbeeld` zet de tekst van de eerste (leeg haalt haar weg); allebei is
  422. Een voorbeeld waaruit een scenario komt, haal je niet weg (409 `voorbeeld_in_gebruik`). De migratie is
  `db._praktijkvoorbeelden_uit_veld` (via `_na_kolom`): het oude veld wordt de eerste rij. Lex verzint er geen.
- **De peildatum is standaard de aanmaakdag** (in Nederland, `werkgebied_store.dag_in_nl`; besluit gebruiker 3 nov
  2026): `maak` zet hem als er geen is opgegeven, een oude rij zonder peildatum leest hem ook zo, en
  `peildatum_standaard` zegt of hij dat nog is. **`GET {id}/toestanden`** zet de peildatum naast de toestand van elke
  regeling in de bronnen (`bwb:geldigVanaf`/`geldigTot`). De graaf heeft per regeling alleen de nieuwste toestand:
  `na_peildatum` zegt dat de tekst kan afwijken. Een haperende graaf geeft `volledig: false`.
- **Een bronselectie wordt geverifieerd** via de bronresolver (`bron_iri`, of `bwb_id` + `artikel`
  (+ `lid`)); de canonieke `bron_iri`, het label, `snapshot_id` en `bron_hash` worden bewaard.
  Dezelfde bron met dezelfde rol en hetzelfde bereik opnieuw toevoegen is idempotent (200, geen
  revisiesprong); met een andere rol of ander bereik 409.
- **Bepaling toevoegen zoekt in de echte boom** (`bepaling_zoeken.py`, 3 nov 2026; sinds 4 nov aangeroepen door
  graph-qa, het kaartje `bs_toevoegen_treffers`): `GET {id}/bepalingen?bwb_id=&q=` leest
  een getypte vindplaats ("9 lid 2", "art. 9, tweede lid", "21.1", "25.4 onderdeel b", "36 lid 5 sub a"; `lees`) en
  zoekt hem in de bronboom van die regeling (`zoek`: precies, dan wat eronder hangt, dan artikelen die met het
  nummer beginnen; zonder nummer op de kop), met vindplaats, titel en het begin van de tekst. Artikel en lid komen
  uit de boom, niet uit de IRI, en "9 lid 2" bij een beleidsregel is divisie 9.2. Een `BronKeuze` bij opnemen geeft
  422 `{melding, opties}`, zodat de werkplek kan laten kiezen.
- **De lijst** (`GET /v1/werkgebieden`) met `mijn=true` geeft alleen werkgebieden met een auditregel
  van deze gebruiker (*Door mij bewerkt* in de webapp, zoals bij de annotaties). Met `bron_iri` alleen de
  werkgebieden met een actieve selectie die die bepaling omvat (`werkgebied_store.omvat`: de bepaling zelf,
  of bij `onderliggend` een bronnode eronder volgens het pad van de IRI) – voor de bronpagina (spoor G3).
  Een selectie op een structuurdeel draagt de artikelen niet in haar pad en mist deze toets: liever een
  gemiste dan een verkeerde.
- **Een selectie weghalen is soft** (een tijdstip). De annotaties van de bron blijven altijd staan.
- **Een werkgebied verwijderen is echt wissen**, net als een annotatie (`DELETE /v1/werkgebieden/{id}`,
  `werkgebied_store.verwijder`/`wis`): onder het rij-slot en met de revisietoets (412) gaan het werkgebied
  en elke rij in `WERKGEBIED_TABELLEN` weg, plus de begriprevisies en de deelvraagkoppelingen via hun
  ouder. **De audit blijft**, met een laatste regel `werkgebied-verwijderd`; via `_audit` volgt de
  begrippengraaf (geen werkgebied → DROP van de graph). De annotaties blijven: die horen bij een
  bronnode. De `intake_id` is daarna weer vrij. Een nieuwe tabel met `werkgebied_id` (of `begrip_id`)
  hoort in de wislijst; `tests/test_werkgebied_verwijderen.py` faalt anders – behalve `gesprekken`: die
  worden los (`werkgebied_id = ""`), niet gewist, want een gesprek is een verslag van de gebruiker. Archiveren bestaat niet
  meer, en een zacht verwijderd begrip ook niet: de kolommen `werkgebieden.gearchiveerd` en `begrippen.verwijderd`
  zijn weg (H3). Wat er nog mee gemarkeerd stond, wist de start eenmalig zoals verwijderen dat doet
  (`db._wis_oude_zachte_verwijdering`).
- **Een verwijderd object zegt wanneer en door wie.** `GET` op een verwijderd werkgebied of begrip
  geeft `404 {fout: "verwijderd", soort, op, door, melding}` uit de audit (`niet_gevonden`; ook voor
  oude gearchiveerde werkgebieden, via hun auditregel `gearchiveerd`); een id dat nooit bestond blijft een
  gewone 404. De werkplek toont dan "… is verwijderd op … door …", zoals bij een annotatie.
- **Lezen uit de cache, vastleggen tegen de bron van nu.** Eén scherm vraagt `elementen`, `dekking`, `herbeoordelingen`,
  `annotatie-werkvoorraad` en `begrippen-runs/laatste` tegelijk, en elk las alle regelingen van het werkgebied (acceptatie, 5
  regelingen: samen 5,4 s). Deze GET's krijgen daarom `werkgebieden.lees_bron` (`graaf.lees_bron`): de gebouwde snapshot per
  `(bwb_id, toestandUrl)`, één keer per proces gebouwd ook bij parallelle verzoeken, hoogstens `GELDIG_S` (10 min) oud,
  want een herimport met een andere parser houdt de toestand. Hij gaat over de hele regeling (`doel` is de wortel) en is
  gedeeld: niet wijzigen. Elke route die iets vastlegt, houdt `resolve_bron`.
  De bronboom was niet de grootste post. Een leesroute over de hele elemententabel neemt daarom `store.compacte_elementen`
  (`actuele_elementen(compact=True)`): op Postgres valt `ZWAAR` al in de query weg, want dat parsen kost anders op 0,5 vCPU
  bij elk scherm rond een seconde. De werkvoorraad leest per snapshot alleen nog de bron-hashes, één keer per proces
  (`_bronstanden`; een snapshot-id is de hash van zijn inhoud). Lees `annotatie_v2_snapshots` nooit zonder filter.
  **Wat een scherm meer dan eens vraagt, rekent de api één keer** (16 dec 2026; acceptatie, werkgebied Termijnen: de
  werkvoorraad en de laatste ronde elk 5,4 s, de dekking 2,3 s). Elke cache heeft een sleutel die verandert zodra de
  uitkomst kan veranderen, zodat er nooit een oude stand terugkomt:
  - de **toestand van een regeling** (`graaf._toestand`): de SPARQL-vraag van `lees_bron` en `lees_rijen`, 20 s
    (`TOESTAND_TTL_S`); een herimport is dus na hoogstens 20 s zichtbaar;
  - de **inventaris** (`werkgebied_inventaris._INVENTARIS`): op de selecties, de snapshot-id per regeling en het tijdperk
    van de annotaties (`annotatie_v2_state.revisie`, dat `_raak` bij elke laagwijziging ophoogt, over replica's heen). Een
    aanroeper krijgt een kopie; de export (`volledige_elementen`) en een snapshot zonder id lezen altijd vers;
  - **manifest en onderzoek van de laatste ronde** (`begrippen_run_store._huidige_stand`, alleen voor `verouderd`): op de
    revisie en bronnen van het werkgebied, het tijdperk, de snapshot-id's en de begrippen (aantal, laatste wijziging, som
    van de revisies), hoogstens `STAND_TTL_S` (5 min) oud, want de verwijzingen in de graaf hebben geen revisie. Een
    stand met een storing (een bron of de verwijzingen onbereikbaar) wordt niet onthouden; een vaste reden in
    `ontbrekend` (het budget, een regeling buiten de graaf) houdt de cache niet tegen;
  - de **snapshots van de dekking en het overzicht** (`annotatie_v2_store._snapshots`, per id).
  Verder leest elke route alleen wat bij haar doel hoort: de dekking alleen de metingen onder of boven de bepaling (het
  bereik van een meting ligt onder haar eigen bronnode), de werkvoorraad alleen de lagen, elementen en metingen van de
  regelingen van het werkgebied, met de elementen per eigenaar gegroepeerd in plaats van per eenheid de hele lijst; het
  overzicht groepeert de elementen één keer per laag. De relaties bij een set markeringen (`bij_elementen`, voor de
  dekking, de toets en het rapport) lezen de elementen compact, en de dekking van de begrippen vraagt alleen de leden
  van de groepen die op een besluit wachten (`begrippen_run_store.open_leden`), niet de opgebouwde groepen.
  De groepen lezen de begrippen licht (`begrip_store.vergelijkbaar`: naam, termen, passages en klasse, zonder poort en
  aandachtspunten) en rekenen per begrip één keer de passages en namen voor `lijkt_op`. De stand van een passage
  (`_huidige_elementen`) leest het element compact, zonder spoor. `lijst` en de herbeoordelingen groeperen de
  koppelingen één keer per begrip; de opvolgers zoeken via een index per bronnode en eigenaar (`_per_plek`), niet per
  koppeling in de hele inventaris; `generiek_veranderd` leest de geziene revisies in één query.
- **De inventaris** (`GET {id}/elementen`) leest per regeling één bronboom en de actuele
  elementen. Elk element staat één keer in de inventaris; `analyseren` wint van `context`;
  `deels_buiten` als een anker buiten de selecties valt; afgewezen elementen staan apart in `afgewezen` (de tab toont ze
  achter een filter), omdat het manifest en koppelen alleen `elementen` lezen.
  Per selectie is `bron_gewijzigd` een signaal, geen ongeldigverklaring. Een onbereikbare bron geeft
  `onbereikbaar` en `volledig: false`, nooit een stil kleinere inventaris.
- **De annotatie-werkvoorraad** (`GET {id}/annotatie-werkvoorraad`, `werkgebied_werkvoorraad.py`,
  fase B) zegt wat Lex nog moet annoteren. Alleen selecties met rol *analyseren* – van de selectie, of als een actieve
  deelvraag haar met *analyseren* koppelt (`met_deelvraagrol`, Termijnen e2e 20 nov 2026); contextbronnen
  worden geteld. De eenheden volgen `bronmodel.annotatie_eenheden` – de regel van de keuzekaart, dus
  een artikel met leden per lid – en staan elk één keer. De stand per eenheid komt uit Postgres
  (lagen, elementen, dekking): `afgerond`, `te_beoordelen`, `beoordeeld`, `zonder_markeringen`
  (geannoteerd, niets gevonden – telt dus niet als nieuw) of `nieuw`; `te_annoteren` is de lijst
  `nieuw`. De schatting is de mediaan van het verbruik van de laatste 20 annotatiebeurten van de
  gebruiker (run met een annotatie-artefact of `annotatie_doel`) keer het aantal; zonder geschiedenis
  `null`, nooit een verzonnen getal. Een onbereikbare bron: `volledig: false` plus een open punt.
  **Het bereik** (`?bereik=werkgebied|deelvragen[&deelvraag_id=]`, default het hele werkgebied): met
  `deelvragen` alleen de selecties die aan de actieve deelvragen gekoppeld zijn (`selecties_in_bereik`;
  een selectie onder meer deelvragen telt één keer), met `deelvraag_id` die van één. De respons draagt dan
  `bereik`, `deelvragen` (`{id, vraag, selecties}`) en `buiten_bereik` (analysebronnen die niet meegaan).
  `deelvraag_id` zonder `bereik=deelvragen` 422; een onbekende deelvraag 404; een niet-actieve 409
  `niet_actief`; geen actieve deelvragen 409 `geen_deelvragen` (elk met `melding`).
- **Het annotatieoverzicht van een werkgebied** (`GET /v1/annotatie/node-lagen?werkgebied_id=`,
  `werkgebied_annotaties.py`, plan annotaties-en-begrippen-scheiden A1): de lagen die bij het werkgebied horen, gerekend
  uit de eenheden van de werkvoorraad (`eenheden(..., met_context=True)`), niet uit `omvat`. Een laag hoort erbij als haar
  bronnode in of boven een eenheid ligt (zonder de regeling zelf); ze draagt `werkgebied` (de naam) en `rol`
  (`analyseren` wint van `context`). De eenheden gaan mee met hun stand en `lagen` (de laagsleutels die erbij horen), een
  contextbron alleen als er een laag op ligt (keuze 4). Een onbereikbare regeling: `volledig: false` met een open punt.
  `lagen` is één bladzijde (`limit`, `offset`) en `totaal` het aantal lagen van het werkgebied; de werkplek bladert door
  (`lijstWerkgebiedLagen`), want een stille grens op 200 liet kaarten wegvallen. De eenheden komen bij elke bladzijde
  helemaal mee. Een onbekend werkgebied 404. Zonder `werkgebied_id` blijft het antwoord de lijst van altijd.
- **De export** (`GET {id}/export?formaat=pdf|md|json&inhoud=beoordeeld|alles`, `werkgebied_export.py`; het schema op `GET /v1/werkgebieden/export-schema`): het hele werkgebied als één PDF of Markdown, een
  overdrachtsdossier voor wie niet in Lex werkt. De PDF komt uit één gestructureerd document (`werkgebied_rapport.Rapport`, ADR-009):
  `bouw_rapport` vult het, `rapport_regels` maakt er tekst van, en de uitvoer gaat letterlijk door de JSON heen. Een nieuw
  veld hoort in het contract én in de tekstlaag; `test_elke_tekst_in_het_rapport_komt_in_de_uitvoer` bewaakt dat. Versie 3 (plan methode-gaten G3, 7 dec 2026) voegt de afleidingsregels toe (`Rapport.afleidingsregels`); versie 2 (ADR-009, aanvulling nov 2026) heeft
  `document` (kenmerk, concept, `inhoud_hash`: SHA-256 over de inhoud zonder `stand`, gelijk bij gelijke inhoud), `samenvatting` (kerncijfers) en een besluitenlog (`BESLUITEN`: welke audit-acties een besluit zijn). Het
  JSON-schema (`app/schemas/werkgebied-rapport-v5.schema.json`; de v2-, v3- en v4-bestanden blijven als historie; v4 (G6, 8 dec 2026) geeft de begripskaart `kenmerk_van`, `interpretatiebronnen` en `validatie`; v5 (G12, 8 dec 2026) geeft elke lezing van een open punt haar `onderbouwing`, en het punt de bronnen die niet over één lezing gaan) maak je opnieuw met `werkgebied_rapport.schrijf_schema()`, en een test vergelijkt het. Op de stand van nu en met één vaste inhoud, zonder bovengrens: voorblad met
  bronstand en waarschuwingen, inhoudsopgave en bladwijzers, dossier, deelvragen en bronnen, wettekst met markeringen,
  begrippen, korte verantwoording. De indeling (v3): titelblad, colofon, inhoud, 1 Samenvatting, 2 Leeswijzer (met de JAS-legenda),
  3 Werkgebied (met de praktijkvoorbeelden als lijst, G7), 4 Deelvragen en bronnen, 5 Juridische scenario's (G10b,
  `scenarios_regels`), 6 Analyse per bepaling, 7 Begrippen (lijst), 8 Afleidingsregels (elke regel met
  status, regeltekst, dragers, voorbeelden, gaten en de telling van haar open punten; `regel_store.lijst`), 9 Open punten, dan de bijlagen (`BIJLAGEN`, letters op volgorde):
  Begripskaarten, Begrippendiagrammen, Bronnenregister, Contextbepalingen (rol context zonder markering, `Regeling.context`), Samenhang, Niet meegenomen,
  Verantwoording, en met de proefvlag `DOCUMENTEN` als laatste *Eigen documenten* (`EIGEN_DOCUMENTEN`, `Rapport.eigen_documenten`;
  None zonder de vlag, dan staat de bijlage er niet en houden de andere hun letter). Zie §*Eigen documenten*, *Delen in een
  werkgebied*.
  - **Diagrammen (2c)** (ADR-009, aanvulling diagrammen; Handleiding §3.4c): `Bepaling.diagrammen` is per centrale markering
    het diagram (`app/diagram.py`: model, keuze van de wortels, vaste layout; `app/diagram_teken.py`: reportlab-tekening,
    SVG, Mermaid). Eén diagram per wortel over het hele rapport (`_met_diagrammen`): een voorwaarde hoort bij haar drager.
    Alleen de methodische relaties (catalogus `methodisch: true`; Handleiding §3.4c: de partijen, het voorwerp, de
    voorwaarden van de centrale formulering en wat daar aan hangt). Een tekstuele relatie (`uitzondering_op`, `toepassing`,
    `onderdeel`) is geen regelstructuur (skill `relaties.md`) en staat alleen in de relatielijst, die leidend is. Een
    markering in een andere bepaling mag erin (een partij of voorwaarde staat soms in een ander lid), maar van daar gaat
    het niet verder (`buurt(..., eindpunt=)`): wat daaraan hangt, hoort in het diagram van die bepaling.
    De buurt is die van `diagramBuurt` in de werkplek (`frontend/lib/graaf/diagram.vectoren.json`). In de regels is het de
    stijl `DIAGRAM` met het model als JSON (de PDF tekent, Markdown maakt een Mermaid-blok); bijlage *Begrippendiagrammen*
    (`DIAGRAM_BEGRIPPEN`) toont hetzelfde met de begrippen, alleen als elke formulering die een begrip verwacht er een heeft.
    `GET /v1/annotatie/diagram?element_id=&vorm=json|svg` levert hetzelfde voor elke andere plek, en
    `GET /v1/annotatie/diagrammen?bron_iri=` alle diagrammen van één bepaling (de tab *Diagram* van de werkplek; dezelfde
    keuze van wortels, maar binnen die bepaling, dus een rechtsfeit in een los lid krijgt daar wél een eigen diagram). In
    JSON dragen beide per lijn haar stuk en label (`diagram_teken.lijnstukken`, met `relatie_id`) en `ontbreekt_rollen`
    (`Diagram.open`): de werkplek tekent hetzelfde plaatje als de PDF en meet zelf niets.
    **Sluitend** (skill `relaties.md` §*Wanneer is een diagram sluitend*): wat de bron per klasse verwacht, staat in de
    catalogus (`verwacht` → `jas_relaties.VERWACHT`, gegenereerd; geen eigen tabel in de api). `diagram.getoetst` kiest
    de knopen die bij het diagram horen (alles behalve een rechtsbetrekking of rechtsfeit als eindpunt): die worden getoetst
    op al hun geldende methodische relaties, ook buiten de tekening, en gedekt (geen eigen diagram). `Diagram.open` geeft per
    knoop rol, typen, richting en `altijd`; `ontbreekt` alleen de labels met `altijd` (het rapport noemt die). Een markering
    zonder subtype telt als de hoofdvorm van haar klasse (`HOOFDVORM`). Het rechtsfeit dat de centrale rechtsbetrekking
    creëert, wijzigt of beëindigt, staat uitgewerkt in haar diagram (`GEBEURTENIS`, Handleiding p. 33). Een relatie met
    een eindpunt dat niet bestaat of afgewezen/vervangen is, telt nergens (`_actief`). `GET …/diagrammen` draagt `los`:
    de markeringen zonder diagram en zonder relatie (`diagram.los`). Een relatiekant draagt `subtype` als die er is.
    **De maat per bepaling** (`diagram.sluitendheid`, skill relaties.md §De maat per bepaling): gaten (altijd verwacht,
    niet vastgelegd, niet besloten; alleen bij markeringen van de bepaling, elk één keer), losse markeringen
    (`diagram.is_los`: geen geldende methodische relatie en geen rechtsbetrekking, rechtsfeit of afleidingsregel; één
    definitie, ook voor `zonder_samenhang` in de dekking) en `sluitend`. `GET …/diagrammen` draagt haar als
    `sluitendheid`, `GET …/sluitendheid` alleen haar (de annotatiekaart). Een gat sluit de jurist ook met een open punt
    *gat in de annotatie* aan de markering met `rol` (`Aanhaking.rol`, alleen bij een markering): besloten (status niet
    `open`) telt het niet meer, over alle werkgebieden (`open_punt_store.gatbesluiten`); per gat staat het punt erbij.
    Een gat *uitvoer* sluit ook een begrip met de rol `afgeleid` op de regel (een tussenresultaat zonder eigen formulering,
    M01 §2.2.2; `begrip_store.afgeleide_begrippen`, als `afgeleid_begrip` bij het besloten gat).
  - **Relaties en regelskelet** (ADR-009, aanvulling relaties; ADR-011): `Bepaling.relaties` (elke relatie één keer, bij de bepaling
    van de drager) en per Afleidingsregel `Markering.regelskelet` (uitvoer, invoer op volgorde, operatoren met operanden, voorwaarden,
    parameters met waarde, tijd, uitzonderingen, toepassing), uit `annotatie_v2_relaties.bij_elementen`. Een afgewezen relatie staat er
    niet in maar in de bijlage *Afgewezen relaties* (`Wettekst.afgewezen_relaties`, met de reden); wat ontbreekt zegt het skelet
    ("Geen uitvoer vastgelegd."). Altijd lijsten, nooit tabellen. Een relatie heet pas "beoordeeld: akkoord" als haar
    element-eindpunten beoordeeld zijn (`RelatieEind.lifecycle`); anders "vastgelegd; een eindpunt is nog een voorstel van Lex".
  - **De inhoud** (WA TRM H1, 8 nov 2026): de route kiest standaard `inhoud=beoordeeld`. Dan staan in de analyse alleen
    markeringen in `BEOORDEELD` (ook wat de jurist zelf markeerde) en geen relatievoorstellen van de keten; de kerncijfers en
    `Wettekst.markeringen` tellen alles, `weggelaten_voorstellen` zegt wat er niet staat, en `Document.inhoud` legt de keuze
    vast. Een relatie die de jurist legde blijft staan, ook als haar eindpunten nog voorstellen zijn. `verzamel` zelf heeft
    `inhoud="alles"` als standaard (de tests).
  - **Graaf in het rapport** (`bepaling_graaf.lees`, best-effort zoals de toestanden; dezelfde lezer als het paneel bij een antwoord, met het contract in `bepaling_graaf_contract`, ADR-009 is de eigenaar): per regeling de WTI-gegevens (soort,
    eerstverantwoordelijke, TOOI-organisatie, afkorting, toestand-URL), en per voorouder van een geselecteerde bronnode
    (`werkgebied_export.structuur_iris`) de titel, `bwb:inwerking` en `bwb:bron`. Een artikel krijgt zo zijn `plaats` in de opbouw, die
    boven het artikel en in de kopregel staat (`PLAATS`). Alleen strikte IRI's gaan de query in (`BRON_IRI`). Een haperende graaf geeft het
    signaal `graaf_onvolledig`. De router geeft `bepaling_graaf.lees` mee, de tests vervangen hem. Tellingen (inkomend, grondslag, bevoegdheid) komen alleen met `met_inkomend=True`, voor het paneel; `structuur_voor(iris)` geeft de delen boven losse bepalingen.
    De verwijzingen komen uit `bwb:heeftVerwijzing`/`bwb:naar`, alleen vanuit bronnodes in het dossier (`bron_iris`; inkomende verwijzingen
    zijn ruis), met `bwb:ankerTekst` letterlijk. De query is begrensd (`MAX_VERWIJZINGSRIJEN`, hij vraagt er één meer): raakt hij de grens, dan `volledig: false` en `verwijzingen_volledig: false`, en de bijlage zegt "minstens". Tel nooit een begrensde rijenlijst als totaal. Ze staan bij de bepaling en in de bijlage Samenhang. Een doel telt als "in dit dossier" als het
    daar zelf staat of als een van zijn delen er staat.
  - **Markeringen in de wettekst**: `Bepaling.spans` (alleen ankers die nog letterlijk op hun offsets staan) gaan als regel `SPANS` (JSON)
    vlak vóór het citaat mee. Overlap volgt optie B (`app/markeerbanen.py`, de tweeling van `frontend/lib/markeerbanen.ts`, met gedeelde
    vectoren): `pdf_opmaak.gemarkeerd` geeft een markering die niets omvat het vlak van haar klasse en een die andere omvat een streep
    eronder in haar randkleur (de regelafstand groeit mee), met het nummer waar ze eindigt; `markdown_opmaak` maakt het vlak vet en zet
    de omvattende markering tussen ⸢ en ⸣, met ⁽ⁿ⁾. Een markering in de tekst
    draagt haar nummer, en de lijst eronder herhaalt het citaat niet. `verzamel` leest met dezelfde functies als de schermen, en `regels` geeft (stijl, tekst),
  zonder reportlab te testen.
  - Geen modelvragen, hashes of beurtmeting: dat spoor staat in de annotatie-export.
  - Alles draagt zijn status; voorstellen, afgewezen en uitgesloten staan in eigen delen.
  - Staat een ankerfragment niet meer op zijn offsets, dan toont de PDF toen en nu. Wat niet te lezen was, staat op het
    voorblad én op zijn plek. Is geen enkele regeling te lezen, dan 503.
  - Reportlab is puur Python: zetten gebeurt in een thread (`asyncio.to_thread`), niet op de event loop.
  - **De pagina-opbouw ligt vast.** Een eigen pagina krijgen elk deel, elke regeling, elk begrip, *Afgewezen markeringen* en
    de *Open voorstellen van Lex*. De kop van een begrippengroep staat boven zijn eerste begrip: de breuk hoort vóór een kop,
    want een breuk erna laat hem alleen staan. Een deelvraag en een markering blijven bij elkaar (`BLOK_BEGIN`/`BLOK_EIND`).
    Een artikel krijgt geen eigen pagina: dat zijn er honderden. De begrippagina heeft altijd dezelfde kopjes, en een leeg veld
    zegt dat. Toets de opbouw met `render(..., spoor=[])`, niet met `pdftotext`: poppler staat niet op CI.
- **PDF-opmaak** (`pdf_opmaak.py`, ook voor de annotatie-export; het zetwerk met reportlab, zoals `Teller`, `Lijn` en het
  titelblad, staat in `pdf_zetwerk.py`, dat `render` pas bij de aanroep laadt). `PAGINA` is `PageBreakIfNotEmpty`: twee kale `PageBreak`s
  achter elkaar geven een blanke pagina. De lettertypen zijn ingesloten (`app/fonts/`, met licentie):
  de standaardletters kennen alleen cp1252 en maakten van een `ā` of harde afbreekstreep stil een `■`. Wat Fira Sans niet
  heeft, tekent DejaVu per teken (`opgemaakt`). Elke tekst gaat daar doorheen: hij wordt ook geëscaped.
  Vanaf pagina 2 staat er een kopregel (titel en het lopende hoofdstuk) en op elke pagina een voetregel met "Pagina n van N"
  (`Teller`: het totaal komt pas bij het opslaan). Het document draagt `/Lang nl-NL`, `DisplayDocTitle` en metadata. Citaten
  krijgen een lijn (`Lijn`), signalen een kader. Reportlab maakt geen tagged PDF, dus PDF/UA is niet haalbaar (ADR-009, aanvulling).
  Wat wél kan, bewaakt `tests/test_pdf_opmaak.py`: contrast volgens WCAG AA (`KLEURPAREN` en de JAS-kleuren), taal en metadata,
  en geen niet-ingesloten letter. De inhoudsopgave krijgt daarom een eigen tabelstijl, want de standaard zet Helvetica op elke cel.
  Regels `Titelblad:<veld>` (`TITELBLAD_VELDEN`) vooraan worden op pagina 1 getekend: het Lex-merk (`MERK`, een test vergelijkt het met
  `frontend/merk/lex-merk.svg`), titel, vraag en een statusblok, zonder kop- en voetregel. Markdown maakt er een `#`-kop en een lijst van.
  Alles op het titelblad wordt echt gezet binnen de breedte (`passend`: dezelfde zetter, met DejaVu-terugval). Wat niet in zijn ruimte
  past, wordt op een woordgrens ingekort met een ellips, en een noot zegt waar de volledige tekst staat (colofon of samenvatting). Kop- en
  voetregel kappen af op breedte (`op_breedte`); de voetregel laat ruimte voor "Pagina n van N". `paginas[i]["getekend"]` legt elk getekend
  blok vast, zodat een test kan nagaan dat niets buiten de marges of over elkaar valt.
- Tests: `tests/test_werkgebieden.py` en `tests/test_werkgebied_werkvoorraad.py` (SQLite) en
  `tests/test_werkgebieden_postgres.py` (het rij-slot, met `ANNOTATIE_TEST_DSN`).

## Begrippen

`begrippen.py`, `begrip_store.py`, `begrip_contracts.py`; het ontwerp staat in PLAN spoor D
(*Elementen, groepen en begrippen*, *Datamodel*).

- **Een slank begrip volgens NL-SBB** (spoor I1, `BegripInhoud`): naam, alternatieve termen,
  definitie, uitleg (`rdfs:comment`), context (de *toelichting*, `skos:scopeNote`) en voorbeelden
  (tekst + oordeel). JAS-duiding, begripstype, geldigheid, eigenschappen, onderbouwing en open vragen
  bestaan niet meer; een oude rij verliest ze bij het lezen (`begrip_store.slank`, `extra="ignore"`).
  **De herkomst kiest niemand**: `begrip_store.met_afgeleid` rekent bij elke schrijfactie herkomst en
  `definitie_door` – een ongewijzigde definitie houdt ze, een nieuwe of andere tekst is `geformuleerd`
  door de `analist`, geen definitie heeft geen herkomst. Letterlijk wordt een definitie alleen door een
  overgenomen brondefinitie (kaartvoorstel of het akkoord op een groep).
- **Klasse, waardebereik en eigenaar** (plan lessen Termijnen-bibliotheek, V2/V4; besluit gebruiker 24 nov 2026: P15
  bijgesteld). `BegripInhoud` draagt optioneel `waardebereik` (`Waardebereik`: soort, eenheid, decimalen, minimum,
  maximum, waarden alleen bij een opsomming; de soorten en hun toetsen staan in `app/waardebereik.py`, zie hieronder), `klasse_keuze` (een JAS-klasse
  met een optionele reden) en `eigenaar`. Elke kaart draagt `klasse` (`begrip_store.klasse_van`): afgeleid uit de klassen van
  de dragende passages (meest voorkomend, bij gelijk in JAS-volgorde), en de keuze wint. De poort vraagt ze niet. Leeg en
  afwezig tellen bij een wijziging als gelijk (`_wijzig_inhoud`), zodat een begrip van vóór deze velden geen revisie krijgt.
  De lijst zegt per begrip `regelbegrip` (V11: het benoemt een regel). Een regel draagt optioneel `eigenaar` (niet
  bewaard als hij leeg is, `inhoud_van`), en een waarde in een voorbeeld die niet in het waardebereik van haar begrip past,
  is een signaal (`waardebereik.past_in`, `_waarden_buiten_bereik`; *onbekend* past altijd). De projectie
  naar NL-SBB neemt van deze velden alleen de soort van het waardebereik mee (`wa:waardesoort`, G6 hieronder). Tests: `tests/test_begrip_waardebereik.py`.
- **Het waardebereik** (`app/waardebereik.py`; boek h.4 klasse 7–10, handleiding §3.5 a en §3.6.2 b; besluit gebruiker 18
  dec 2026, ADR-021 bijlage A). De soorten: `waar_onwaar` (de booleaanse waarde, met de waarden *waar* en *onwaar*; als
  invoer telt ook ja/nee), `datum`, `tijdstip` (datum met tijd), `bedrag`, `getal` (met decimalen, geen geld), `aantal`
  (geheel), `percentage` (0 tot en met 100), `duur`, `tekst` en `opsomming`. Wat bij welke soort hoort, toetst
  `grens_fout` in het contract (422): decimalen bij een bedrag, getal of percentage; een eenheid bij een getal of duur;
  een minimum en maximum bij een getal, datum, tijdstip of duur (bij een duur een getal in de eenheid), als waarde van de
  soort en niet omgekeerd; een opsomming van alleen waar en onwaar is `waar_onwaar`. `past_in(waarde, waardebereik)`
  toetst vorm, decimalen, grenzen en toegestane waarden (`None` bij *onbekend*, tekst, of een duur in een andere
  eenheid); de regels gebruiken hem ook. De start zet een oud waardebereik eenmalig om (`db._waardebereik_omzetten`, via
  `waardebereik.omgezet`): `ja_nee` wordt `waar_onwaar` en wat niet bij de soort past valt weg, in de begrippen, hun
  revisies en de voorstellen van Lex; geen nieuwe revisie, en de projectie volgt via de hash. De code leest alleen de
  nieuwe vorm.
- **De begripskenmerken van de methode** (G6, plan methode-gaten fase 3a, `tests/test_begrip_kenmerken.py`):
  - **`percentage`** is een `WaardeSoort`: minimum en maximum tussen 0 en 100, `waardebereik.past_in` weigert 120%.
  - **`kenmerk_van`** (een begrip-id in `BegripInhoud`) wijst naar een ander begrip dat het werkgebied in beeld heeft: niet
    zichzelf (422 `kenmerk_van_zelf`), niet onbekend of vervangen (422 `kenmerk_van_onbekend`), geen kring (409
    `kenmerk_van_kring`). De kaart draagt `kenmerk_van: {begrip_id, naam}` en `kenmerk_van_voorstellen`: uit een
    markeringrelatie *is kenmerk van* (type `kenmerk`) vanaf een dragende passage naar een markering die een ander begrip
    aanduidt (K3). Niets wordt stil gevuld: overnemen is een PATCH, afwijzen zet het id in `kenmerk_van_afgewezen` (ook
    een revisie, dus een geaccordeerd begrip wordt weer een concept).
  - **`interpretatiebronnen`**: soort (wetsgeschiedenis, jurisprudentie, beleid, literatuur), vindplaats met vormtoets
    (ECLI bij jurisprudentie, Kamerstuk bij wetsgeschiedenis, `doc:` alleen in de vaste vorm), een korte duiding
    (`MAX_DUIDING`), en bij jurisprudentie instantie en onherroepelijk (ja, nee, onbekend).
  - **Gevalideerd is een stempel, geen status** (K1): `POST …/begrippen/{b}/valideren` (en `/v1/begrippen/{b}/valideren`
    voor een generiek begrip) met alleen een optionele `toelichting`; wie valideert is de ingelogde gebruiker (`door`,
    uit `X-User-Id`). De keuze tussen naspeling en review is weg (besluit gebruiker 17 dec 2026); een validatie van
    daarvoor draagt nog `waarmee`, en de export en de projectie lezen beide vormen. Alleen op een geaccordeerd begrip (409
    `niet_geaccordeerd`), alleen met de hand (K2; niet in `agent_toegang.TOEGESTAAN`). Een eigen revisie die de
    accordering houdt; **elke volgende revisie wist de stempel** (`_gewijzigd_in` zet `validatie` op None), ook
    *Heropenen*, dat een gevalideerd begrip altijd mag. De kaart noemt `validatie_mogelijk` (de naspelingen die het
    kunnen, als signaal); `vorm=kort` en het overzicht dragen `gevalideerd`.
  - De projectie: `skos:related` + `wa:isKenmerkVan`, `wa:waardesoort`, een `wa:Interpretatiebron` per bron (een ECLI of
    Kamerstuk ook als `dct:source`), en `wa:gevalideerdOp` (en bij een oude validatie `wa:gevalideerdMet`) naast
    `wa:status geaccordeerd`. Het rapport noemt de toelichting onder de stempel. De CSV
    krijgt achteraan `kenmerk_van`, `interpretatiebronnen` (één cel, met `; `), `gevalideerd_op` en `gevalideerd_met`.
- **Geen begrip zonder annotatie** (harde regel, besluit gebruiker 19 nov 2026). Een begrip rust altijd op minstens één
  koppeling met een annotatie-element. `maak` weigert een nieuw begrip zonder `element_ids` (422 `geen_passage`, met
  `melding`), en `toets_passage` draait in de transactie van elke mutatie die een koppeling weghaalt of overzet
  (`ontkoppel`, `nieuwe-betekenis`): blijft er geen actieve koppeling over (over alle werkgebieden), dan 409
  `laatste_passage` en gebeurt er niets. Een vervangen begrip is historie en telt niet mee. Een tussenresultaat zonder
  eigen formulering is wél een begrip (de methode, M01 §2.2.2): het rust op de markering van de afleidingsregel die het
  afleidt, met de koppelrol `afgeleid` (dragend, telt voor de poort als aanduidend). Die rol mag alleen op een element
  van de klasse Afleidingsregel (422 `geen_afleidingsregel`, ook bij het wijzigen van een rol). In het generieke kader
  (ADR-006, aanvulling 19 nov 2026): een nieuwe betekenis ontstaat in een werkgebied met passages (`werkgebied_id`, 422
  `werkgebied_nodig`), `stop_gebruik` door het werkgebied met de laatste passages geeft 409 `laatste_passage`, en een
  werkgebied wissen neemt een generiek begrip mee als het daar zijn laatste passages had (`werkgebied_store.wis`). Een
  nieuwe schrijver die koppelingen weghaalt, roept `toets_passage` aan.
- **Eén kader per werkgebied, impliciet.** Een begrip hangt aan een werkgebied, of is generiek (§*Generieke begrippen*);
  het kader heeft geen tabel, alleen een afgeleide IRI (`urn:wa:kader:<werkgebied>`). Begrippen zijn analyse-uitkomsten,
  nooit wettelijke definities; de export zegt dat ook.
- **Tabellen**: `begrippen` (inhoud als JSON, status `concept`/`geaccordeerd`, revisie),
  `begrip_revisies` (per revisie een **volledige kopie** van de inhoud, plus actie en detail – anders
  dan bij de annotatielagen bewaren we de oude inhoud wél) en `begrip_koppelingen`. De audit gaat in
  `werkgebied_audit` (acties `begrip-*`, `koppeling-*`), zodat het werkgebied één tijdlijn heeft.
- **Eén schrijfpad** (`begrip_store._gewijzigd`): eerst de rij-lock op het werkgebied, dan die op het
  begrip – altijd in die volgorde, anders kunnen twee transacties elkaar vastzetten. Daarna
  `verwachte_revisie` → 412, revisie +1, revisiekopie en auditregel. De revisie van het werkgebied gaat
  niet omhoog: die gaat over de scope. Zonder echte wijziging (dezelfde inhoud, een element dat al
  gekoppeld is) gebeurt er niets, ook geen revisie.
- **Elke mutatie behalve accorderen maakt een geaccordeerd begrip weer een concept** – met twee
  uitzonderingen: herkoppelen en bevestigen (fase F1) laten de inhoud staan en het begrip geaccordeerd, en een
  koppeling **afwijzen** ook. Dat laatste is een besluit van de gebruiker op 20 nov 2026, na Termijnen e2e. Zijn
  antwoord was: "Ja, blijft geaccordeerd". Een afwijzing verandert de definitie niet. Dat geldt los of in bulk
  (`_blijft_geaccordeerd`), ook als een motivatie meekomt; een andere rol of andere velden maken het wel een concept.
  Valt daarmee de laatste aanduidende passage weg, dan blijft het begrip geaccordeerd, maar de aandachtspunten
  zeggen *Geen grondslag meer*.
  Een **vervangen** begrip (fase F2) is alleen-lezen: elke mutatie 409 `vervangen`.
- **Een 412 draagt een `melding`**, net als de 409's (`al_primair`, `al_gekoppeld`, `poort`): de
  werkplek toont die tekst waar hij de fout niet zelf afhandelt, in plaats van ruwe JSON. Dat geldt ook
  voor de werkgebieden.
- **`?vorm=stand`** (B-1) op POST, PATCH, `accorderen`, `heropenen`, `voorstellen/{id}/overnemen`, `combineren` en
  `nieuwe-betekenis` (`begrip_store.begripstand`): de stand en de inhoud, zonder koppelingen en bewijs. De standaard
  blijft de kaart. **`?vorm=kort`** (`begripkort`) geeft alleen id, status, revisies en de poort, voor wie veel begrippen
  na elkaar wijzigt. De relatieroutes (vastleggen, afwijzen, bevestigen, weghalen) kennen `?vorm=kort`: de tellingen.
- **Een PATCH noemt wat verandert** (`BegripInhoudDeel`, Termijnen e2e 20 nov 2026): wat de inhoud niet noemt, blijft
  staan; leegmaken is het veld met `""` of `[]`. Het geheel wordt onder het slot opnieuw getoetst. De werkplek stuurt
  alles en merkt geen verschil.
- **Lezen kan smal** (Termijnen e2e 20 nov 2026): `GET …/begrippen?vorm=kort` geeft per begrip naam, status, revisie,
  definitie en tellingen (zonder `primair` en element-id's); `term` filtert op (een deel van) naam of alternatieve term,
  `id` (vaker te geven) op begrip-id's. `GET …/begrippen/{id}?vorm=stand|kort` zoals bij een wijziging.
- **Een afgewezen duiding houdt het element niet vast**: `_toets_primair` en `primaire_duidingen` tellen haar niet.
- **Een koppeling-PATCH met `motivatie_aanvullen: true`** zet de motivatie achter de bestaande (met wie); vervangen
  blijft de standaard, en de vorige tekst staat in de audit (`motivatie_voor`).
- **Een hiërarchie gaat van breed naar smal** (`van` is het bredere begrip, de projectie zet `naar skos:broader van`); een
  hiërarchie die een kring sluit, is 409 `hierarchie_kring`.
- **Combineren neemt geen inhoud mee**: een onbekend veld is 422 (`extra="forbid"`), geen stille 200.
- **Verwant óf hiërarchie** tussen twee begrippen, niet allebei (409 `verwant_en_hierarchie`, in beide richtingen). De
  NL-SBB-melding "dezelfde voorkeursterm" telt een vervangen begrip niet mee (`_dubbel_alleen_met_vervangen`): de shape
  zelf blijft het officiële profiel.
- **Wijzigen met `akkoord: true`** (en een `reden`) houdt een geaccordeerd begrip geaccordeerd: wijzigen en opnieuw
  accorderen in één transactie, als de poort het toelaat (zoals koppelen met `akkoord`). Zonder blijft het een concept.
- **Een besluit over koppelingen geeft de stand, niet de kaart** (`begrip_store.koppelstand`): koppelen, wijzigen, losmaken,
  herkoppelen en bevestigen antwoorden met status, revisie, poort en per koppeling de rol en beoordeling, zonder inhoud en
  bewijs. Anders wordt een reeks besluiten kwadratisch in het aantal passages. De werkplek legt de stand over de kaart die
  ze heeft (`metKoppelstand`) en haalt hem alleen opnieuw op bij een nieuwe passage of bewijsstand.
- **Koppelen met akkoord** (`KoppelInvoer.akkoord`, `reden`): de nieuwe koppelingen zijn meteen beoordeeld en een
  geaccordeerd begrip wordt in dezelfde transactie opnieuw geaccordeerd als de poort het toelaat, zoals koppelen vanuit
  een groep. Zonder `akkoord` verandert er niets. Een koppeling die er al is en open staat, krijgt met `akkoord` ook die
  beoordeling (idempotent, zoals de bulkroute); een afgewezen koppeling zet koppelen niet stil om: 409 `afgewezen`, dat
  besluit herzie je met PATCH op de koppeling (hertest #2197).
- **Letterlijk is een feit, geen keuze** (`begrip_store.herkomst_van`): een nieuwe of andere definitie die woord voor
  woord (minstens `MIN_WOORDEN_LETTERLIJK` woorden, witruimte en slotpunt tellen niet) in een passage van het begrip staat,
  is `letterlijk`; anders `geformuleerd`. Bij aanmaken, wijzigen en het akkoord op een groep.
- **Bulk op koppelingen**: `POST …/koppelingen/beoordelen` en `…/koppelingen/bevestigen` (hoogstens 500), in één revisie
  en één auditregel met `koppelingen`, alles of niets. Wat er al zo staat telt niet mee; niets te doen is geen revisie.
- **Per begrip één koppeling per element en rol.** Bij koppelen idempotent; een rol ombuigen naar een
  rol die dat element bij dit begrip al heeft geeft 409 `al_gekoppeld`. Een wijziging die niets
  verandert, is geen revisie.
- **Een koppeling draagt haar bewijsstand** (tekst, klasse, ankers met `bron_hash`, eigenaar, laag,
  snapshot, vindplaats, `element_hash`). Annotatie-elementen verdwijnen uit de actuele tabel
  (`annotatie_v2_store.verwijder`, of via de prullenbak bij `verwijder_weergave`), dus er is geen foreign key en geen
  cascade; een verdwenen element leest als `verdwenen` met `bron_verwijderd`.
  Koppelen kan alleen met elementen uit de inventaris van het werkgebied (`bewijzen`: actueel, niet
  verworpen, binnen de selecties; anders 422 `element_buiten_werkgebied`). Dat vraagt de graaf, en
  gebeurt dus vóór de schrijftransactie.
- **Actualiteit bij het lezen**, uit Postgres zonder graaf: `actueel`, `gewijzigd` (`element_hash`
  over tekst, klasse, subtype en ankers wijkt af, of het element is verouderd; een oordeel van een
  jurist telt niet als wijziging), `verworpen` of `verdwenen`. Plus `annotatie_beoordeeld`
  (lifecycle `human_approved`/`edited`/`published`).
- **Eén primaire duiding per element per werkgebied**: een tweede `duiding` van hetzelfde element
  aan een ander begrip geeft 409 `al_primair` (met de naam van dat begrip). Ook bij het ombuigen van
  een rol. Het werkgebiedslot maakt dit race-vrij; `GET …/begrippen` geeft per element het primaire
  begrip mee (`primair`).
- **De poort** (`begrip_store.poort`) staat bij elke GET als `accorderen: {mag, redenen}`; accorderen
  zonder geeft 409 `{fout: "poort", redenen}`. Voorwaarden: definitie, toelichting (`context`; de gegenereerde
  vindplaatsregel "Komt voor in …" telt niet, `eigen_toelichting`, S6), minstens één aanduidende passage, en elke dragende koppeling (`duiding`/`definitie`, niet
  afgewezen) beoordeeld, actueel en op een door een jurist beoordeelde annotatie, en minstens één voorbeeld
  (besluit gebruiker 15 dec 2026: een voorbeeld toetst de afbakening van de definitie; tot dan was het een signaal, B4). Elke analist mag accorderen; de revisie en de audit leggen vast wie (en waarom, als er een reden is):
  `Accordering.reden` is optioneel (besluit gebruiker 10 dec 2026), net als elke reden bij een besluit. Een akkoord op een
  voorstel accordeert dus ook zonder reden als de poort het toelaat; alleen het opnieuw accorderen na koppelen vanuit de
  review draagt een vaste zin, omdat er dan al een geaccordeerd begrip lag.
- **Verwijderen is echt wissen** (`DELETE …/begrippen/{id}`, `begrip_store.verwijder`/`wis_begrippen`):
  het begrip met zijn revisies, koppelingen, relaties (beide richtingen), voorstellen en kaartruns
  (`BEGRIP_TABELLEN`), en zijn plek bij de deelvragen; een betekenisgroep houdt haar uitkomst en verliest
  alleen `begrip_id`. Eerst zet `_herstel_voorgangers` een vervangen voorganger terug. De audit
  `begrip-verwijderd` blijft. Een vervangen begrip zelf gaat niet weg (409: verwijder de opvolger).
- **Export** (`GET …/begrippen/export?formaat=json|csv|ttl`; Turtle zie §*Begrippen naar de kennisgraaf*): JSON (`begrippen-export-v1`) met de
  volledige begrippen en koppelingen. CSV heeft één rij per koppeling met vindplaats en bron-IRI, zodat
  elke passage terug te vinden is; cellen krijgen dezelfde formuleverdediging als de annotatie-export.
- Tests: `tests/test_begrippen.py` (SQLite, met de acceptatie uit PLAN) en
  `tests/test_begrippen_postgres.py` (de sloten, met `ANNOTATIE_TEST_DSN`).

## Voorstellen van Lex

`begrippen_runs.py`, `begrippen_run_store.py`, `begrip_manifest.py`; het ontwerp is ADR-004 en
PLAN spoor D (*Verwerking*). De keten zelf draait in graph-qa (`agent/begrippen_run.py`); de api
bouwt de invoer, toetst en bewaart de uitkomst, en legt de besluiten vast.

- **Het manifest** (`begrip_manifest.bouw`) komt uit de inventaris van het werkgebied
  (`inventaris_met_bronbomen`), dus met contextbronnen: een definitie buiten de analyseselectie
  hoort juist mee. Vorm = `Bron`/`Formulering` van `begrippen_pipeline.model`; `aanhef` is de tekst
  van de directe ouder (de houder: "Deze wet verstaat onder:"), `label` de vindplaats. Een element met
  meer dan één anker, of dat verouderd is, staat in `overgeslagen` met reden – nooit stil weg.
- **`manifest_id` rekent zoals `Manifest.id`.** Twee diensten, dus geen import:
  `docs/wetsanalyse/referentieset-begrippen/manifest-id.vectoren.json` legt id's en veldnamen vast,
  en zowel `tests/test_begrippen_runs.py` als graph-qa `tests/runs/test_begrippen_manifest_drift.py`
  toetsen ertegen. Wijzigt het model van de keten, laat de vectoren dan door de keten herberekenen.
- **De onderzoeksstand** (`begrip_onderzoek.py`, spoor M): naast het manifest de context die de keten
  moet lezen – eerst een begripsbepaling die een formuleringstekst als term definieert (`gedefinieerd`; ook in een
  regeling die alleen via een verwijzing in beeld komt, want de keten neemt haar letterlijk over en dan is er geen model
  nodig), dan leden van hetzelfde artikel, begripsbepalingen en kwalificaties met een
  formuleringstekst, verwijzingen één stap vanaf de ankers (`samenhang._uitgaand`; een andere regeling
  via `resolve`), contextselecties – in die prioriteit, binnen `MAX_*`, met `ontbrekend` (`budget`,
  `niet_in_graaf`, `onbereikbaar`; bij `budget` ook de `soort` context, die de samenvatting van de run telt als
  `budget_per_soort` en die niet in het id telt) en vergelijkingsbegrippen. `onderzoek_id` rekent zoals `Onderzoek.id`, met
  `ontbrekend` erin (het stuurt `CONTEXT_NIET_ONDERZOCHT` en de prompt: na een storing is de run dus verouderd)
  (`onderzoek-id.vectoren.json`, beide kanten). Kolommen `begrippen_runs.onderzoek(_id)`; kaartruns
  dragen het in hun `invoer`. De garanties gelden over manifest + onderzoek
  (`begrippen_verdieping.fragmentruimte`).
- **Runs zijn idempotent op (werkgebied, manifest, onderzoek)**: een andere onderzoeksstand is een nieuwe
  run, en `laatste` meldt dan `verouderd`. **De versie van de keten telt ook** (`RunStart.keten`, graph-qa
  `begrippen_pipeline.keten.versie`): een klare run die met een andere pijplijn of andere stapversies rekende
  (`uitkomst.meting`), neemt de api niet over, anders rekent een nieuwe keten nooit op een werkgebied waar de vorige al
  rekende (acceptatie 10 dec 2026). Een run die nog loopt, wel; zonder `keten` blijft de oude sleutel. Een tweede start geeft de bestaande run (200,
  `nieuw: false`). Een run in `wacht`/`loopt` die `VERLOPEN` (5 min) niets van zich liet horen, telt
  als `mislukt` en mag opnieuw; graph-qa meldt `…/loopt` bij de start. Een onvolledige inventaris of
  geen bruikbare passage: 409 met melding, geen run (bundel 2: één passage is genoeg, de keten maakt groepen van één).
- **De uitkomst wordt getoetst** (`PUT …/uitkomst`): zelfde `manifest_id`, en elk genoemd element-id
  staat in het manifest (422 `onbekend_element`). Dezelfde uitkomst nog eens is idempotent; een andere
  op een klare run 409. `…/uitkomst`, `…/loopt` en `…/mislukt` zijn voor graph-qa; de BFF laat ze niet
  door.
- **Een besluit hoort bij de groep** (`betekenisgroepen`, sleutel werkgebied + groep-id = de inhoudshash
  van de keten). Komt dezelfde groep in een latere run terug, dan blijft een afwijzing staan.
- **Akkoord** (`POST groepen/akkoord`, fase D) maakt één begrip met de gekozen leden als
  `duiding` – meer groepen is combineren, een deel van de leden splitsen. De letterlijke
  brondefinitie gaat alleen mee als er precies één is (herkomst `letterlijk`). Zonder kaart komt de
  context uit de vindplaatsen (`context_uit`, de tweeling van graph-qa `kaart._context`; een
  drift-test in `test_begrippen_akkoord.py` bewaakt de zin). Een passage buiten de gekozen groepen mag
  mee (het antwoord *samen* op een twijfelvraag), mits ze in het manifest van de laatste klare run
  staat; `groep_ids` mag dan leeg zijn. Uit elke gekozen groep moet minstens één eigen passage mee.
  `lijkt_op` per groep: begrippen die een passage delen of de voorgestelde naam als naam of
  alternatieve term dragen. **`hergebruik`** per groep (bundel 2, `_hergebruik`): een bestaand, niet vervangen begrip
  (in het werkgebied of generiek) met precies dezelfde genormaliseerde naam; het voorstel wordt dan *koppel aan …*.
  `aandacht` groen alleen bij dezelfde klasse (de meest voorkomende `jas_klasse` van de leden tegen de klasse van het
  begrip), een groene groep en geen conflicten; anders geel met een `reden`. **`waarden`** per groep: de passages uit
  `voorstel.waarden` (een waarde of kale duur in dezelfde bepaling, V1); akkoord en koppelen leggen ze vast met de rol
  `waarde` (`koppel_in`, met de revisie van na het koppelen). `zet_uitkomst` toetst ook die element-id's tegen het manifest.
  Een operatorvoorstel draagt `operator` en `generiek: true`; het akkoord maakt niets generiek (ADR-006): de jurist doet
  dat daarna met `generiek-maken`, en een volgend werkgebied koppelt via `hergebruik`.
  Het oordeel van de jurist zit erin, in **één transactie** (`akkoord`; een los *overnemen* zonder oordeel bestaat
  sinds H3 niet meer): begrip, koppelingen met `beoordeling: akkoord`, accorderen als de poort
  het toelaat (`begrip_store.accordeer_in`), groepsbesluit en – met `kandidaat_id` of `kandidaat_ids`
  (spoor H4: alle vragen tussen de gekozen passages van een term, ≤ 500) – de twijfelvragen als *samen*.
  Een onbekende vraag is 404; een vraag waarvan een kant niet bij de gekozen passages hoort 422
  `vraag_buiten_keuze`. Antwoord `{begrip, geaccordeerd, poort}`: lukt accorderen niet, dan blijft het een
  concept en noemt de poort wat er openstaat. Met `aanpassing` wijzigt de jurist naam, definitie,
  context of alternatieve termen, of geeft hij de voorbeelden mee (zonder voorbeeld accordeert een akkoord niet); een gewijzigde definitie wordt `geformuleerd` (een herkomst kiezen kan
  niet meer, spoor I1). Bij combineren kiest `definitie_van` welke
  groep zijn definitie en kaart meegeeft. Een tweede akkoord geeft 409 `al_besloten` met
  `begrippen: {groep: begrip}`.
- **Splitsen laat de rest staan.** Worden niet alle leden van een groep een begrip, dan blijft de
  groep open met de overige leden (kolom `afgehandeld`); pas als alle leden zijn afgehandeld is ze
  `overgenomen` of `gekoppeld`. Een afgehandelde passage nog eens kiezen geeft 409.
- **Koppelen** aan een bestaand begrip (`POST groepen/{id}/koppelen`) gaat langs hetzelfde pad, in
  één transactie; met `akkoord: true` zijn de koppelingen beoordeeld en wordt een geaccordeerd begrip
  opnieuw geaccordeerd als de poort het toelaat.
- `GET …/groepen/telling` geeft `{open, geparkeerd}`: hoeveel groepen nog op een besluit wachten, zonder ze op te
  bouwen (`groepen_telling`). Het overzicht van het werkgebied toont het als "n termen te doen" (review Termijnen,
  15 dec 2026: het overzicht zei "alle geaccordeerd" terwijl er nog 43 termen open stonden).
- `GET …/groepen` geeft per open groep **`poort_vooraf`**: de poort op de inhoud en de koppelingen
  zoals een akkoord ze nu zou maken. Per passage staat de stand van de annotatie nú
  (`lifecycle`, `annotatie_beoordeeld`), want het manifest is de stand bij de run.
- **Sloten**: altijd eerst het werkgebied, dan de groepen, dan het begrip. De `*_in`-varianten in
  `begrip_store` (`maak_in`, `koppel_in`, `accordeer_in`, `_gewijzigd_in`) draaien in de transactie
  van de aanroeper.
- Besluiten en runs komen in `werkgebied_audit` (`begrippen-run-gestart`, `begrippen-voorgesteld`,
  `groep-*` – waaronder `groep-akkoord` met `geaccordeerd` en de aangepaste velden –,
  `vraag-beantwoord`). Een besluit wijzigt nooit annotaties.

**De verdieping** (`begrippen_verdieping.py`, fase C): het model op twijfelparen en kaarten, bovenop de
laatste klare run. graph-qa rekent (`agent/begrippen_verdieping.py`), de api bewaart en toetst.

- `GET …/verdieping` is de **werkvoorraad**: twijfelvragen (behalve `Z-RELATIE-GAAT-VOOR`) en groepen
  zonder definitie, min wat in een klare batch zit; plus de klare batches, een schatting (gemeten
  tokens per item, per soort, over de laatste 20 batches van de gebruiker, met `hoog` als bovenkant; anders `null`) en het budget. `aantal`
  is wat een `bevestiging` (`soort: "begrippen_verdiepen"`) noemt.
- `PUT …/begrippen-runs/{run}/batches/{batch_id}` bewaart **één afgeronde batch** (`begrippen_batches`;
  alleen klare batches staan erin, dus een herstart doet de rest). Idempotent op (run, batch-id) +
  inhoud; een andere inhoud onder dezelfde id 409. Een vraagbatch noemt alleen twijfelvragen van de run.
- `PUT …/begrippen-runs/{run}/verdieping` zet de uitkomst: de groepen na hergroeperen (ook nieuwe,
  `door: model`) met hun kaart, de oordelen en de vragen die open blijven, in `begrippen_runs.verdieping`.
  Idempotent op inhoud; daarna geen batches meer.
- **De garanties toetst de api zelf** tegen het manifest (`garanties`, dezelfde codes als graph-qa
  `toetsen.garanties`): fragment-id volgt uit bron en offsets (`fragment_id`, zelfde hash), de tekst
  staat letterlijk op de offsets, een letterlijke definitie staat in haar bron, een samengestelde is
  precies haar fragmenten (`SCHEIDING`). Anders 422 `garantie` en wordt er niets bewaard.
- `GET …/groepen` geeft na de verdieping de groepen ná hergroeperen, plus elke groep van de keten met
  een besluit; per groep `door` en `kaart`, en bovenaan `verdieping` (open vragen, oordelen, model).
  `lijkt_op` kijkt ook naar de alternatieve termen van de kaart.
- **Overnemen** vult het begrip uit de kaart: alternatieve termen, context en de definitie met haar
  herkomst; de bron draagt het begrip via zijn passages (`dct:source`). Een definitie gaat alleen mee als er precies één is.
- Tests: `tests/test_begrippen_verdieping.py`.

## Lex naast de kaart

`begrip_voorstellen.py`, `begrip_voorstel_store.py`, `begrip_voorstel_contracts.py`; PLAN spoor D, fase E.
Acht acties op één begrip: `brondefinitie` (een graafquery, geen model), `scherper`, `uitleg` (spoor I2: de
uitleg in B1, alleen op een definitie – anders 409 `geen_definitie`, net als `toelichting` en `voorbeelden`),
`toelichting` (B-6: het veld `context`, skos:scopeNote), `betekenisverschil` (met een ander begrip,
`ander_begrip_id`), `voorbeelden`, `interpretatie` (G12: één interpretatiebron voor `interpretatiebronnen`) en
`waardebereik` (vraag gebruiker 17 dec 2026). graph-qa rekent, de api legt vast en toetst.

- **Een waardebereik** (actie en veld `waardebereik`): alleen bij een variabele of parameter (`begrip_store.MET_WAARDEBEREIK`,
  de klasse die `klasse_van` geeft; anders 409 `geen_waardebereik_klasse`) zonder waardebereik (409 `waardebereik_bekend`),
  en met dragende passages (409 `geen_passages`); een definitie is niet nodig. Het voorstel draagt `waardebereik` (de vorm
  van `begrip_contracts.Waardebereik`, met dezelfde toetsen) en geen tekst. Overnemen vult `inhoud.waardebereik` in
  (`_neem_waardebereik_over`), alleen zolang er geen staat: een ander waardebereik geeft 409 `waardebereik_bekend`, nooit
  stil vervangen. Aanpassen met een tekst kan niet (422); dat gaat daarna op de kaart.

- **Een interpretatiebron** (actie en veld `interpretatie`; de kolom `veld` is 16 tekens): het voorstel draagt
  `interpretatiebron`, een `GeciteerdeBron` (`begrip_contracts`: een `Interpretatiebron` met vormtoets plus de letterlijke
  `passage`), en geen definitie of tekst (422 anders). Starten vraagt dragende passages (409 `geen_passages`). De waarde is
  `{bron, passage}`; overnemen voegt de bron toe aan `interpretatiebronnen` (`_neem_interpretatie_over`), nooit vervangen:
  staat dezelfde soort en vindplaats er al, dan geen revisie. Met `aanpassing` wordt die tekst de duiding.

- **Een voorstel is geen wijziging.** `begrip_voorstellen` is een eigen tabel; Lex schrijft nooit in het
  begrip. `POST …/voorstellen/{id}/overnemen` loopt door `begrip_store._gewijzigd_in` (revisie, kopie,
  audit `voorstel-overgenomen` met voorstel-id, actie en model) en zet het besluit in dezelfde
  transactie. Sloten: werkgebied → begrip → voorstel.
- **Niets stil overschreven.** Een definitievoorstel bewaart `basis` (de definitie en herkomst bij het
  starten). Wijkt het begrip daarvan af, dan 409 `voorstel_verouderd` met `toen`, `nu` en `voorstel`;
  `GET …/voorstellen` meldt het vooraf als `verouderd`. Vervangen kan dan alleen bewust: met
  `nu_gezien` = de definitie die de analist naast het voorstel zag (klopt die niet meer: weer 409). Uitleg, toelichting en voorbeelden worden
  toegevoegd, nooit vervangen; wat er al staat, geeft geen revisie (wel het besluit).
- **Op een voorgestelde definitie** (B-6, *Werk het begrip volledig uit* in één beurt). `uitleg`, `toelichting` en
  `voorbeelden` kunnen met `op_voorstel_id` rusten op een open, niet-verouderd definitievoorstel van het begrip
  (anders 409 `basis_ongeldig` of `voorstel_verouderd`). De invoer draagt dan die definitie en `op_voorstel`; de
  voorstellen dragen haar als `basis` met `voorstel_id`. `GET …/voorstellen` meldt `op_voorstel` (id, status),
  `wacht_op_definitie` (het definitievoorstel is nog open; overnemen geeft 409 `definitie_niet_overgenomen`) en
  `verouderd` (afgewezen, aangepast of een andere definitie; overnemen alleen bewust met `nu_gezien`, en zonder
  definitie nooit: 409 `geen_definitie`). Neemt de analist de definitie ongewijzigd over, dan gaan ze gewoon.
- **Het bewijs blijft na overnemen** (spoor M): `GET` van een begrip draagt `definitie_onderbouwing`,
  afgeleid uit het voorstel achter de revisie die de huidige definitie zette (fragmenten met rol
  `ondersteunend`, vindplaats, duiding, `onderzoek_id`). Paste de analist de definitie aan, bij het overnemen of later,
  dan blijft ze staan met `aangepast: true` (S8), en de projectie noemt die bronnen dan niet meer als onderbouwing;
  `null` als er nooit een voorstel of groep achter zat.
  Langs overnemen en akkoord op een groep staat de onderbouwing bevroren in het revisiedetail van het
  aanmaken (`detail.onderbouwing`: `groep_id`, `run_id`, de kaart of het letterlijke voorstel), zodat een
  latere verdieping haar niet verandert.
  Een definitievoorstel bewaart de `duiding`, een voorbeeld `soort_voorbeeld`, `toetst` en `kenmerk`
  (in `waarde`), en `door.onderzoek` zegt wat Lex onderzocht.
- **Herkomst gaat mee.** `BegripInhoud.definitie_door` (`lex` | `analist` | leeg) zet de api, nooit de
  client (`begrip_store.met_afgeleid`): een ongewijzigde definitie houdt wie haar voorstelde, een nieuwe of
  andere tekst is van de analist. Overnemen zet `lex` en de herkomst van het voorstel; met `aanpassing`
  wordt het `geformuleerd` + `analist`. Het akkoordpad van fase D zet `lex` (of `analist` bij een aanpassing).
  Het afgeleide veld telt niet als gewijzigd veld in de revisie.
- **De run**: `POST …/kaart-runs` legt de invoer vast (begrip op zijn revisie, de actuele dragende
  passages die in het manifest staan, het manifest, de selecties). Idempotent op (actie, revisie van
  begrip en ander begrip, manifest): een lopende run, of een klare met open voorstellen, komt terug;
  anders een nieuwe. `voorbeelden` zonder definitie en `scherper`/`betekenisverschil` zonder passages: 409.
- **De garanties toetst de api zelf** (`begrippen_verdieping.definitie_fouten`/`fragment_fouten`):
  fragmenten letterlijk in het manifest, samengesteld = precies de fragmenten, letterlijk = in de bron.
  Een brondefinitie buiten het manifest wordt tegen de bronboom uit de graaf getoetst. Een veld dat
  niet bij de actie hoort: 422 `VELD_HOORT_NIET_BIJ_ACTIE`. Een geformuleerde definitie is nooit groen.
- `GET …/voorstellen` geeft ook per model-actie een schatting (mediaan tokens van de laatste 20 klare
  runs van de gebruiker) en het budget, voor de knoppen.
- Tests: `tests/test_begrip_voorstellen.py`.

## Onderhoud van begrippen

`begrip_onderhoud.py`, `begrip_onderhoud_store.py`, `begrip_onderhoud_contracts.py`; PLAN spoor D, fase F1.
Acceptatie: *een gewijzigde dragende passage verschijnt bij de geraakte begrippen; de oude bewijsstand blijft.*

- **Twee bronnen van verandering.** `begrip_store.actualiteit` ziet alleen Postgres: een gewijzigde,
  verworpen, verdwenen of door herannotatie verouderde annotatie. Een nieuwe wettekst zonder herannotatie
  ziet hij niet. `GET …/herbeoordelingen` (`?begrip_id=`) vraagt daarom ook de bronboom
  (`inventaris_met_bronbomen`) en zet per anker `bron_signalen`: `ongewijzigd`, `gewijzigd` (met
  `fragment_gelijk`: staat het gemarkeerde fragment nog letterlijk op zijn offsets), `weg` of `onbekend`
  (regeling niet op te halen – een open punt, nooit "ongewijzigd").
- **Het bewijs verandert nooit.** Een koppeling leest als `bewijs` de laatst bevestigde stand
  (`begrip_store.bevestigde_stand`, ook in de export en `wa:passage`), en als `bewijs_bij_koppelen` de stand van toen; de
  rij zelf blijft ongemoeid (N2). Per geraakte koppeling: `toen` (die bevestigde stand), `nu` (het element),
  `bron`, `redenen` (zinnen voor de werkplek), `opvolgers`, `opnieuw_annoteren` en `acties`.
- **Opvolgers** (`opvolgers`, zuiver): herannotatie maakt een nieuw element met een nieuw id. Kandidaat =
  actueel element op een bronnode van de oude ankers of met dezelfde eigenaar; signalen met richting
  (klasse, tekst, plek, al elders primair). Geen score: de volgorde is plek → tekst → positie.
- **Herkoppelen** (`POST …/koppelingen/{k}/herkoppelen {verwachte_revisie, element_id}`): nieuwe koppeling
  met de rol van de oude en `beoordeling: akkoord` (de analist zag toen en nu), de oude krijgt
  `verwijderd` + `vervangen_door`. De nieuwe draagt bij het lezen `vervangt` met het oude bewijs. Dezelfde
  passage: 422 `zelfde_passage`; buiten het werkgebied 422; al primair elders 409 `al_primair`.
- **Bevestigen** (`POST …/bevestigen`): voegt aan `bevestigingen` een stand toe (`element_hash`, ankers
  met de bron-hash van nu); daarna rekent de actualiteit daartegen (`referentie_hash`). Alleen als de
  annotatie bestaat, niet verworpen en niet verouderd is (422 `niet_te_bevestigen`), en elk fragment
  letterlijk op zijn plek staat (422 `fragment_weg`). Niets te bevestigen: geen revisie.
- **Geaccordeerd blijft geaccordeerd** bij herkoppelen en bevestigen (besloten 16 okt 2026). Wat dan nog
  openstaat, noemt `aandachtspunten` (ook een dragende annotatie die een jurist nog niet beoordeelde). De lijst en
  de kaart van een begrip tellen daar ook bij wat zonder passages te herbeoordelen is
  (`begrip_store._herbeoordelen_buiten_passages`, alleen uit Postgres): een relatie waarvan de andere kant veranderde
  ("Herbeoordelen: 1 relatie vraagt aandacht.", `begrip_relatie_store.doorwerking`) en een gebruikt generiek begrip dat
  veranderde. Zo is de `stand` van een geaccordeerd begrip dan *te doen*, en zeggen de kop van het werkgebied, de chips,
  het kaartje en de begrippagina hetzelfde (review 17 dec 2026; eerder zette alleen de webapp het kaartje op *Te doen*).
- **Dekking** (`GET …/dekking`, twee maten, plan begrippen-uit-markeringen V2/P28): elk element van de inventaris één
  keer, voorrang `gekoppeld` (een landende koppeling, `begrip_store.LANDEND`: dragend of `waarde`, aan een concept of
  geaccordeerd begrip) → `buiten_behandeling` → `bij_drager` (een voorwaarde met een beoordeelde ADR-011-relatie
  `voorwaarde` vanaf een niet-verworpen drager **die zelf geland is**: ze krijgt geen begrip, M01 h.6–7) → `voorstel`
  (open groep van de laatste klare run) → `te_verwerken`. Maat 1 is `geland` (gekoppeld, bij de drager of buiten
  behandeling), maat 2 `begrip_af` per element (een dragende koppeling aan een geaccordeerd begrip) en bovenaan
  `begrippen: {totaal, af}`. De rol `waarde` (V1) landt een waarde of duur bij haar begrip zonder het te dragen: ze telt
  niet voor de klasse, de poort of `begrip_af`, en `kan_waarde` (skill `ook_waarde`) zegt per element en klasse of dat
  mag; `beoordeeld` (lifecycle in `BEOORDEELD`: akkoord, aangepast of gepubliceerd; alleen daarop maakt de werkplek een
  begrip, vraag gebruiker 17 dec 2026); plus `nieuw_sinds_run` (niet in manifest
  of `overgeslagen` van die run). Per element `verwacht` (`jas_begripverwachting`, gegenereerd uit de skill:
  `begrip`, `omschrijving` of `definitie`) en `zonder_samenhang` (geen relatie, ook geen voorstel, en zelf geen centrale
  klasse: een vraag, geen stand, M02 §3.4.2c); `per_klasse` met de totalen per klasse in JAS-volgorde. `POST …/dekking/buiten-behandeling {element_ids, reden}` (reden optioneel, idempotent, tabel
  `werkgebied_element_besluiten`) en `DELETE …/buiten-behandeling/{element_id}` (soft). Audit
  `element-buiten-behandeling` / `element-in-behandeling`; geen revisie, het raakt de scope niet.
- Tests: `tests/test_begrip_onderhoud.py`.

## Begripsrelaties en opvolging

`begrip_relaties.py`, `begrip_relatie_store.py`, `begrip_relatie_contracts.py`; PLAN spoor D, fase F2.

- **Tabel `begrip_relaties`**: van, naar, `type` (`kwalificatie`, `inclusie`, `uitsluiting`, `hierarchie`,
  `verwant`, `opvolging`), `herkomst` (`lex` | `analist` | `systeem`), bewijs, toelichting, `beoordeling`
  (`akkoord` | `afgewezen`), `stand_van`/`stand_naar` (hash van definitie + context bij het vastleggen),
  soft delete. Audit `relatie-*`, `begrip-vervangen`, `begrip-opgevolgd`, `begrip-gecombineerd`,
  `begrip-hersteld`. Geen platslaan tot "verwant": de typen houden hun juridische betekenis.
- **Voorstellen worden afgeleid** (`_voorstellen`): een relatie tussen twee elementen uit de laatste klare
  run (`uitkomst.relaties`), die elk primair een ander, niet vervangen begrip aanduiden. Id
  `R<hash(van, naar, type)>`. Lezen schrijft niets; `POST …/relaties {voorstel_id}` legt vast (herkomst
  `lex`), `POST …/relaties/voorstellen/{id}/afwijzen {reden}` schrijft een afgewezen rij, en die sleutel
  komt niet terug. Een voorstel dat er niet meer is: 409 `voorstel_weg`.
- **Zelf vastleggen is het oordeel**: een relatie heeft alleen `akkoord` of `afgewezen`, en wie haar vastlegt
  (zelf, of door een voorstel van Lex over te nemen) beoordeelt haar daarmee. Dat is zo ontworpen in fase F2, naar het
  voorbeeld van een eigen relatie tussen markeringen (ADR-011: meteen vastgesteld). Een open stand voor een relatie van
  een ander, met vier ogen, is een keuze die nog niet gemaakt is. Een verkeerde relatie wijs je af met een reden
  (`POST …/relaties/{id}/afwijzen`).
- **Zelf vastleggen**: `{van_begrip, naar_begrip, type}`; `verwant` vraagt een toelichting (422);
  `opvolging` kan niet (422); naar zichzelf 422 `zelfde_begrip`; dezelfde actieve relatie 409
  `al_vastgelegd`; een vervangen begrip 409 `vervangen`. `DELETE …/relaties/{id}` (opvolging niet: 409).
- **Doorwerking** (`doorwerking`): wijkt de stand van één kant af van wat bij het vastleggen gold, dan staat
  de relatie bij het begrip aan de andere kant in `GET …/herbeoordelingen` (`relaties`), en in
  `GET …/relaties` als `veranderd`. `POST …/relaties/{id}/bevestigen` legt de stand van nu vast.
- **Nieuwe betekenis** (`POST …/begrippen/{b}/nieuwe-betekenis {verwachte_revisie, reden}`), één
  transactie: het begrip wordt `vervangen`, een nieuw concept krijgt de inhoud en alle niet-afgewezen
  koppelingen (met hun bewaarde bewijs, opnieuw `open`), plus een relatie `opvolging` met de vorige status
  in het bewijs. **Combineren** (`POST …/begrippen/{b}/combineren {verwachte_revisie, ander_begrip_id,
  ander_revisie, reden, naam_als_alternatieve_term}`): de ander wordt vervangen, `b` krijgt diens passages (open) en,
  standaard, naam als alternatieve term; zet dat uit als het geen synoniem is (een smaller begrip in een ruimer). Beide begrippen dragen hun revisie (412).
- **Een vervangen begrip** houdt geen primaire duiding vast (`_toets_primair`, `primaire_duidingen`),
  telt niet in de dekking en de herbeoordeling, en staat niet bij `lijkt_op`. `GET` van een begrip geeft
  `vervangen_door` en `vervangt`. **De opvolger verwijderen** zet het vervangen begrip terug op zijn vorige
  status (`_herstel_voorgangers`, revisie `begrip-hersteld`) en neemt zijn relaties mee.
- Tests: `tests/test_begrip_relaties.py`.

## Begrippen naar de kennisgraaf

`begrip_projectie.py`, `shapes/`; PLAN spoor D, fase F3; ADR-003 (NL-SBB is het datacontract).

- **TOOI in de export** (spoor I6): het kader krijgt `dct:subject <thema>`, en in de Turtle-export krijgt elk
  brondocument `dct:publisher <TOOI-organisatie>` van zijn regeling (`uitgevers`, uit
  `bwb:eerstverantwoordelijkeOrganisatie`, best-effort zoals `paginas`).
- **Per werkgebied één named graph** `urn:wa:graph:werkgebied:<id>`, register
  `urn:wa:graph:register:begrippen` (`wa:werkgebiedId`, `wa:projectieHash`, `wa:inGraaf`). Kader =
  `skos:ConceptScheme` met `dct:title` en de toelichting "analyse-uitkomst, geen wettelijke definitie";
  begrip = `skos:Concept` (`prefLabel`, `altLabel`, `definition`, `rdfs:comment` = uitleg, `scopeNote` =
  context, `example` = voorbeelden met oordeel *wel*; *niet* is `wa:tegenvoorbeeld`, *onzeker*
  `wa:grensgeval`; de bronnen van de overgenomen definitie zijn ook `dct:source`, met `wa:rol
  "definitieonderbouwing"` – een alleen onderzochte bron niet, `inScheme`, `dct:source` → `foaf:Document` met
  vindplaats en `dct:title`, de vindplaats of bij een bron zonder passage de naam uit de IRI). Eigen predicaten onder `urn:wa-ns:`: status, revisie, herkomst en `definitieDoor`,
  JAS-klasse (IRI uit de vocabulaire), geaccordeerd-op, en per koppeling (`urn:wa:koppeling:<id>`) rol,
  beoordeling, element (`urn:jas:element:<id>`), `elementHash` (de bewijsstand, of de laatste bevestiging)
  en de bronnode. **Alle begrippen met hun status**, ook concepten en vervangen begrippen.
- **Relaties houden hun type**: `wa:kwalificeert`, `wa:omvat`, `wa:omvatNiet`, `wa:heeftSoort`,
  `wa:verwantMet`, plus een `wa:Begripsrelatie` met herkomst. Alleen een hiërarchie krijgt ook
  `isothes:broaderGeneric` (de soort → de bredere term); opvolging is `dct:isReplacedBy`/`dct:replaces`.
  Alleen relaties met beoordeling *akkoord*.
- **Postgres is de waarheid.** `invoer(conn, werkgebied_id)` leest alles wat de graph draagt;
  `bouw_graaf` is zuiver en de projectie hangt niet van de brongraaf af. `invoer_hash` is de stand in
  het register. Geen personen, en geen subject onder `urn:bwb:` (een bronnode is alleen object).
- **Direct na de commit**: `werkgebied_store._audit` noteert het werkgebied op de verbinding
  (`db.noteer_na_commit`); het `commit`-event van de engine geeft het aan `begrip_projectie.na_mutatie`
  (`db.na_commit_haak`), een rollback gooit het weg. Elke audited werkgebiedmutatie projecteert dus,
  zonder dat een schrijfpad eraan hoeft te denken. Het event valt **vóór** de COMMIT: `projecteer`
  neemt daarom eerst een leesslot (`FOR SHARE`) op het werkgebied, dat de schrijver afwacht
  (`test_begrippen_postgres.py` bewijst dat). Wat dit proces al zo schreef, slaat hij over.
- **De lus** (`graaf_projectie_v2.lus`, zelfde interval) roept `begrip_projectie.reconcile` aan met een
  eigen vangnet: projecteert wat afwijkt van de hash in het register of wiens graph ontbreekt, en haalt
  graphs weg van verwijderde of lege werkgebieden.
- **Conformiteit** (`conformiteit`, `GET …/begrippen/conformiteit`): diagnostisch, nooit in het
  schrijfpad. Twee lagen: `nl_sbb` (het vastgepinde profiel `shapes/nl-sbb-1.0.0.ttl`, letterlijk uit
  `geonovum/NL-SBB`, CC-BY 4.0; herkomst en hash in `shapes/BRON.md`) en `eigen`
  (`shapes/begrippen-wa.ttl`: herkomst van de definitie, geaccordeerd-op, koppeling → element +
  hash, bron bij een dragende passage, schone wettekst). Een begrip is **conform** als het profiel geen
  Violation geeft op het begrip of zijn bronnen; waarschuwingen en eigen meldingen staan erbij. Zonder
  pyshacl `conform: null`, nooit `true`. **Rekenen** (17 dec 2026): SHACL op een werkgebied van een paar duizend
  triples kost tientallen seconden pure Python, en in een thread hield dat via de GIL het hele api-proces vast (elk
  scherm traag, ook een begrip maken). `conformiteit_van` rekent daarom in één eigen proces (`ProcessPoolExecutor`,
  spawn), één keer per werkgebied en projectiehash (`_CONFORM`, met één rekening voor gelijktijdige vragen). Is er een
  nieuwe stand, dan geeft hij na `WACHT_MET_VORIGE_S` de vorige uitkomst met `bezig: true`; zonder vorige na
  `WACHT_ZONDER_VORIGE_S` een lege uitkomst met `bezig: true`, nooit een 504. Een gestorven rekenproces start bij de
  volgende vraag opnieuw.
- **Turtle-export** (`GET …/begrippen/export?formaat=ttl[&inclusief=alle]`): dezelfde `bouw_graaf`,
  standaard alleen geaccordeerde begrippen (en relaties tussen twee die meegaan), met `dct:conformsTo`
  NL-SBB, `wa:nlSbbVersie`, `prov:generatedAtTime` en per begrip `wa:nlSbbConform`. `foaf:page` komt
  best-effort uit de brongraaf (`owl:sameAs` = de jci, anders `bwb:bronUrl`); zonder graaf ontbreekt
  hij, de bron-IRI staat er altijd.
- **`GET …/begrippen/samenhang`**: begrippen, koppelingen (rol, beoordeling, actualiteit) en relaties
  (vastgelegd en voorgesteld) voor de samenhangsgraaf van de werkplek, uit Postgres.
- **Graafcontrole** (`graafcontrole.controleer` → `begrippen`): achterstand (hash wijkt af), afwijkingen
  (graph ontbreekt, inhoud niet isomorf), verweesde graphs, de invariant en – met SHACL – het aantal
  niet-conforme begrippen (telt niet mee voor `in_orde`: een concept zonder definitie is gewoon nog niet af).
- **De afleidingsregels staan in dezelfde graph** (`regel_projectie.py`, schema 3, 20 nov 2026): één named graph per
  werkgebied en één PUT, dus `invoer` neemt `regels` mee (alleen als er regels zijn) en `bouw_graaf` roept
  `regel_projectie.bouw` aan. **Alle regels met `wa:status`** (ook concept, afgewezen en vervangen); de export alleen de
  geaccordeerde. De weg naar de wettekst: `wa:Afleidingsregel` → `wa:drager` (`wa:Regeldrager`: rol, geval, beoordeling,
  `wa:element`, `wa:elementHash`, `wa:bron`) → de JAS-annotatie (`oa:hasTarget/oa:hasSource`) → de bronnode met
  `bwb:jci` of `bwb:bronUrl` en `bwb:tekst`; plus `wa:rustOp` (dragende markeringen) en `prov:wasDerivedFrom` (de
  bronnodes van de grondslag) op de regel. Gevallen (`urn:wa:regel:<id>:geval:<n>`), invoer met volgorde, de
  voorwaardenboom (`wa:Voorwaardengroep`/`wa:Voorwaarde` met `wa:rustOp` en `wa:gevalVan`) en `dct:isReplacedBy`.
  Conformiteit per regel (`regel_projectie.conformiteit`, `shapes/regels-wa.ttl`) en de rooktest
  `regel_projectie.NIET_HERLEIDBAAR` staan in de graafcontrole als `regels_niet_conform` en `regels_niet_herleidbaar`,
  diagnostisch en buiten `in_orde`. De rooktest toont hoogstens `MAX_NIET_HERLEIDBAAR` rijen en zegt met
  `regels_niet_herleidbaar_volledig` of de lijst afgekapt is; beide sleutels staan er altijd.
- **Een nieuwe NL-SBB-versie** is een bewuste overstap: nieuw shapesbestand, nieuwe hash in de test,
  `NL_SBB_VERSIE` en `NL_SBB` mee.
- Tests: `tests/test_begrip_projectie.py` en het slot in `tests/test_begrippen_postgres.py`.

## Generieke begrippen

`begrip_store.py`, `begrip_relatie_store.py`, `begrippen_overzicht.py`, `begrip_projectie.py`; besluit in ADR-006.

- **Eén begrip, overal gebruikt.** `begrippen.werkgebied_id` leeg = generiek, in `urn:wa:kader:generiek`, met `ontstaan_in`.
  `werkgebied_begrippen` is het gebruik (`gezien_revisie`, soft delete). `in_werkgebied` is de ene plek die zegt welke
  begrippen een werkgebied in beeld heeft. Passages blijven per werkgebied; `lijst`, `haal` en `primair` gelden per
  werkgebied, `haal_generiek` geeft ze allemaal met `gebruik`. De lijst van een werkgebied (`GET …/begrippen`) telt in
  `generiek_te_gebruiken` de geaccordeerde generieke begrippen die het nog niet gebruikt;
  bij nul toont de werkplek *Generiek begrip gebruiken* niet.
- **Generiek maken** (`POST …/begrippen/{b}/generiek-maken`): alleen geaccordeerd (409 `niet_geaccordeerd`), dezelfde
  voorkeursterm één keer (409 `al_generiek`). Id en IRI blijven; het werkgebied gaat het gebruiken.
- **De inhoud wijzig je alleen op `/v1/begrippen/{id}`** (`PATCH`, `accorderen`, `heropenen`, `nieuwe-betekenis`, `DELETE`).
  Vanuit een werkgebied: 409 `generiek`. `_gewijzigd_in` met `werkgebied_id=None` neemt geen werkgebiedslot en schrijft de
  audit bij elk gebruikend werkgebied. `passage=True` (koppelen, wijzigen, ontkoppelen, herkoppelen, bevestigen) mag wel
  vanuit een werkgebied en laat de status staan: één analyse zet het begrip niet voor iedereen terug.
- **Voorstellen van Lex per veld** (fase E): een kaartrun op een generiek begrip loopt in een werkgebied dat het gebruikt
  (daar zijn de passages), en `…/voorstellen` daar toont ze. Overnemen vanuit het werkgebied is 409 `generiek`; beslissen
  gebeurt op `/v1/begrippen/{id}/voorstellen` (`GET`, `…/{v}/overnemen`, `…/{v}/afwijzen`), met de voorstellen uit elk
  werkgebied (`begrip_voorstel_store` met `werkgebied_id=None`). De auditregel van een besluit gaat naar het werkgebied waar
  het voorstel ontstond.
- **Gebruik**: `POST …/begrippen/gebruik {begrip_id}` (idempotent), `DELETE …/gebruik/{b}` (de passages hier gaan los).
  Het werkgebied met de laatste passages kan niet stoppen (409 `laatste_passage`). Een werkgebied wissen laat het begrip
  staan, behalve als het daar zijn laatste passages had: dan gaat het mee. Verwijderen kan niet zolang twee of meer
  werkgebieden het gebruiken (409 `in_gebruik`); bij één gaat dat gebruik mee.
- **Doorwerking**: `GET …/herbeoordelingen` draagt `generiek`: wat veranderde sinds `gezien_revisie`, met toen en nu uit
  `begrip_revisies` (`generiek_veranderd`). Een nieuwe revisie door een passage elders telt niet. `POST …/gebruik/{b}/bevestigen`.
- **Opvolging**: `POST /v1/begrippen/{id}/nieuwe-betekenis {…, werkgebied_id}` geeft een concept met de passages van dat
  werkgebied (opnieuw open), en dat werkgebied gaat erop over; zonder werkgebied of zonder passages daar 422/409. Elk ander
  werkgebied neemt hem zelf over met `POST …/gebruik/{b}/opvolger`, met zijn passages opnieuw open.
- **Combineren**: `POST …/begrippen/{b}/combineren-generiek {verwachte_revisie, generiek_id, reden}`: het lokale begrip wordt
  vervangen, de passages gaan mee, de inhoud van het generieke begrip verandert niet.
- **De graaf**: de id `generiek` is één extra graph (`urn:wa:graph:werkgebied:generiek`) met de passages uit alle
  werkgebieden; een werkgebied noemt `wa:gebruiktBegrip`. `GET /v1/begrippen/export` en `/conformiteit`.
- **Lex**: `lijkt_op` kijkt ook naar generieke begrippen die dit werkgebied nog niet gebruikt (`generieke_buiten`), en
  koppelen aan zo'n begrip is het gaan gebruiken. Lex maakt niets generiek.
- Tests: `tests/test_begrippen_generiek.py`.

## Begrippen lezen

`begrippen_overzicht.py`; PLAN spoor D, fase F4. Alleen lezend, uit Postgres, over alle actieve
werkgebieden. Een verwijderd begrip of werkgebied is gewist en bestaat hier dus niet.

- **`GET /v1/begrippen`** (`q`, `status` herhaalbaar, `werkgebied_id`, `eerst`, `stand`, `limit`, `offset`) is het
  overzicht van de webapp. Zoeken gebeurt in Python (de inhoud is JSON, de tests draaien op SQLite):
  zonder hoofdletters en diakrieten, rangorde exacte naam → exacte term → in de naam → in een term →
  in de definitie → alle woorden ergens; daarna het werkgebied `eerst`, dan geaccordeerd → concept →
  vervangen. Een rij noemt het werkgebied, `vervangen_door`, `aantal_dragend` en bij een geaccordeerd begrip
  `herbeoordelen`: het aantal dragende passages dat sinds het accorderen veranderde (de actualiteit uit
  Postgres, zoals de aandachtspunten van de kaart; een nieuwe wettekst zonder herannotatie ziet alleen
  `…/herbeoordelingen`). Ook in `verifieer`, zodat Lex het kan noemen. `mijn=true` (een route-parameter,
  geen veld van `BegripZoekvraag`: graph-qa heeft het niet nodig) geeft alleen begrippen met een revisie
  van deze gebruiker; `per_status` telt met dezelfde filters zonder het statusfilter, voor de tellers op
  de knoppen. **Eén status per object** (besluit gebruiker 16 dec 2026, `docs/architectuur/plan-statussen.md`): elke rij,
  elke begripkaart en elke regel draagt `stand: {status, reden}` uit `app/weergavestatus.py` (*te_doen · geaccordeerd ·
  gevalideerd · afgewezen · vervangen*; een concept is te doen, herbeoordelen ook, gevalideerd is de hoogste trede).
  `stand=<status>` filtert erop, en `per_stand` telt met dezelfde filters zonder het status- en standfilter: elk object
  telt één keer, dus de tellers samen zijn alles. `per_status` blijft de opgeslagen status, voor Lex. Een begrip krijgt
  zijn stand op de kaart, in de lijst van het werkgebied en in het overzicht uit één berekening, `begrip_store.stand_van`
  (de poort, de dragende passages en wat daarnaast veranderde: relaties en een gebruikt generiek begrip); een signaal van
  eenduidigheid is nooit een reden om te herbeoordelen. Het overzicht leest de koppelingen daarvoor één keer voor alle
  begrippen en het herbeoordelen buiten de passages één keer per werkgebied (review dec 2026, AW2/AW8). Dezelfde module geeft
  een juridisch scenario (`van_scenario`: gevalideerd na een afgeronde naspeling op deze inhoud waarin elke stap klopte),
  een open punt (`van_open_punt`: *te doen* of *besloten*) en de bronselectie van een deelvraag (`van_bronselectie`:
  beoordeeld is *geaccordeerd*) hun `stand`; de samenvatting van de scenario's telt `per_stand`. Het contract is
  `BegripZoekvraag`; graph-qa (`search_begrippen`) vraagt niets wat daar niet in staat.
- **Lex zoekt in de graaf, de api bevestigt** (`POST /v1/begrippen/verifieer {ids, werkgebieden}`), net
  als bij `search_annotaties`: per id de rij van nu of `null`, en per werkgebied de `projectie_hash`
  die `begrip_projectie.invoer_hash` nu zou geven. Wijkt die af van `wa:projectieHash` op het kader in
  de graaf, dan loopt de projectie achter en meldt Lex dat zijn resultaat onvolledig kan zijn.
- **`GET /v1/begrippen/{id}`**: `{werkgebied: {id, naam}, begrip: <kaart>, relaties: <akkoord>}`, zonder
  dat de vrager het werkgebied hoeft te kennen (`get_begrip` van Lex, de werkplek).
- Tests: `tests/test_begrippen_overzicht.py`.

## Termijnen e2e, vervolg (20 nov 2026)

- **Een relatie tussen markeringen bevestigen** (`POST /v1/annotatie/relaties/{id}/bevestig`, `{verwachte_revisies}`,
  ADR-011 §*Bevestigen*): een vastgestelde relatie die `veranderd` is (een verlengd anker), krijgt de stand van nu als
  basis. De toetsen zijn die van goedkeuren, maar de laag hoeft niet heropend te worden en het oordeel blijft. Er komt
  een beslissing `bevestig` en een auditregel `relatie-bevestigd`. In de werkplek is dit *Klopt nog*.
- **Een vastgelegde begriprelatie afwijzen** (`POST …/relaties/{id}/afwijzen`, `{reden}`): `beoordeling: afgewezen`
  met `bewijs.afwijzing` (reden, door, op, wie haar vastlegde). Ze blijft staan in plaats van te verdwijnen, en ze gaat
  uit de projectie. Een opvolging wijs je niet af.
- **Open contextkoppelingen zijn een signaal** in `aandachtspunten` (`_context_open`), geen reden van de poort.
- **Relatieroutes met `?vorm=stand`**: vastleggen, een voorstel afwijzen, een vastgelegde relatie afwijzen, bevestigen
  en weghalen geven de tellingen plus de ene relatie die geraakt werd (`relatie`, `null` als ze weg is) in plaats van
  ~85k tekens. `?vorm=kort` geeft alleen de tellingen.
- **Een begrip met een uniek voorvoegsel** van zijn id (`GET …/begrippen/{id}` en `…/revisies`,
  `begrip_store.volledig_begrip_id`). Dezelfde regel als bij elementen: minstens 6 tekens, alleen onder de begrippen
  van dit werkgebied, en meer kandidaten geeft 409.
- **Een element met een uniek voorvoegsel** van zijn id (minstens 6 tekens; `GET /v1/annotatie/elementen/{id}` en
  `…/graaf`, `store.volledig_element_id`): meer kandidaten is 409 `voorvoegsel_niet_uniek`, nooit een gok.

## Afleidingsregels

`regels.py`, `regel_store.py`, `regel_contracts.py`, `regeltekst.py`, `regel_rekenen.py`, `regel_projectie.py`; het
ontwerp is ADR-018, en sinds 18 dec 2026 ADR-021 (*terug naar de basis*, contract v2 in bijlage A). Stijl C. Het patroon
is dat van de begrippen, met dezelfde bouwstenen (`begrip_store.bewijzen`, `actualiteit`, `in_werkgebied`,
`werkgebied_store.toets_revisie`).

- **Tabellen**: `regels` (inhoud als JSON, zie hieronder), `regel_revisies` (volledige kopie per revisie),
  `regel_dragers` (de passages: element, bewijs, beoordeling; de kolommen `rol` en `geval` staan er nog, met
  `grondslag` en leeg, maar zeggen niets meer) en `parameter_waarden` (de waarde van een parameter in een tijdvak). Alles
  staat in `WERKGEBIED_TABELLEN`; de revisies gaan via hun ouder.
- **De regels van vóór ADR-021 worden gewist** bij de start (`db.wis_regels_v1`, in `bouw_schema`): een inhoud met een
  invoerlijst is v1, en gaat weg met haar revisies en passages. Op Azure stond alleen proefdata; idempotent.
- **De inhoud** (`RegelInhoud`): `soort` (rekenregel, beslisregel, specialisatie), `regelbegrip_id`, `uitvoer_begrip_id`,
  optioneel `onderwerp_begrip_id` en `tijd_begrip_id` (bij elke soort), `lidwoord`, `gevallen`, `voorbeelden`, en de
  velden van een begrip: `uitleg`, `toelichting`, `eigenaar`, `geldig_vanaf`/`geldig_tot`, `interpretatiebronnen`
  (`interpretatiebron.Interpretatiebron`, gedeeld met het begrip). Er is geen invoerlijst en geen brontype.
- **Termen** (ADR-021 §3): een uitkomst en een voorwaarde zijn reeksen termen: een `begrip`, een `woord` of een
  `waarde`. De woorden staan in het register: `.claude/skills/wetsanalyse/operatoren.json`, sectie `woorden` (code, label,
  bewerking, `soorten_in` en `soort_uit`: welke waardebereiksoorten het woord verbindt en wat eruit komt), gegenereerd naar `jas_operatoren.WOORDEN` en `frontend/lib/regelWoorden.ts`
  (`tools/graph-qa/scripts/genereer_operatoren.py`, drift-test `tests/test_regel_woorden_drift.py`). Een woord buiten het
  register is een 422. Een waarde *waar*/*onwaar* bewaart de api als `waar`/`onwaar`; ja/nee, true/false en "niet waar"
  neemt hij aan, maar **alleen waar het waardebereik waar/onwaar is** (`regel_rekenen.in_vaste_vorm`, in de store vóór
  het vergelijken met de bewaarde inhoud): een vaste waarde in een vergelijking met zo'n begrip en een uitkomst die één
  vaste waarde is bij zo'n uitvoer. Bij een opsomming zijn "ja" en "nee" gewone waarden (review 18 dec 2026, R5); het
  contract (`Term`, `voorbeeldwaarde`) zet alleen de witruimte recht. Bestaande regels lezen zoals ze zijn. Invoer, parameters en operatoren volgen uit de termen (`regel_store.afgeleid`): een begrip met
  klasse Parameter (en parameterwaarde) is een parameter, een operatorbegrip een operator, de rest invoer.
- **Gevallen en voorwaarden in twee lagen**: een geval heeft een uitkomst (leeg mag in een concept) en voorwaarden
  (`alle` of `een_van`, met voorwaarden en hooguit één laag groepen). Meer gevallen met dezelfde uitvoer staan onder
  elkaar, zonder voorrang; bij meer heeft elk een uniek label.
- **Een regel noemt alleen bestaande begrippen** (422 `begrip_onbekend`), geen vervangen begrip (409), en de uitvoer is
  geen term en niet ook het regelbegrip, onderwerp of tijdsbegrip (422). Een waarde in een voorbeeld hoort bij een
  begrip dat de regel noemt (422 `waarde_geen_invoer`, met de namen in de melding).
- **Regel maken** (ADR-021 §7, `regel_store.maak_leeg`): `POST …/regels {uitvoer_begrip_id, soort?, element_ids, naam?,
  herkomst?}` maakt in één transactie het regelbegrip "bepalen ‹uitvoer›" (of `naam`) en een regel met één leeg geval;
  de elementen worden passages. Een begrip met die naam in het werkgebied (niet vervangen) wordt hergebruikt; een nieuw
  regelbegrip duidt de markeringen van de klasse Afleidingsregel die nog geen begrip duiden, en rust anders als context
  op de eerste passage (geen begrip zonder grondslag). Met een hele inhoud (`RegelAanmaak {inhoud, element_ids,
  herkomst}`) legt de import een regel in één keer vast. Zonder `soort` stelt code haar voor uit de uitvoer
  (`voorgestelde_soort`: waar/onwaar of een opsomming → beslisregel, een getal, bedrag, aantal, percentage, datum,
  tijdstip of duur → rekenregel, een rechtssubject of rechtsobject zonder waardebereik → specialisatie; de revisie noemt
  `soort_voorgesteld`); zegt de uitvoer niets, dan 422 `soort_ontbreekt`. Zonder markeringen (`element_ids: []`, ook
  vanaf een kaartje van Lex) 422 `geen_markering`, vóór er iets geschreven wordt. De jurist mag de soort daarna wijzigen; past
  ze niet bij de uitvoer, dan houdt de poort tegen (`soort_regel_past_niet`).
- **Nieuwe versie** (`regel_store.nieuwe_versie`, als *Nieuwe betekenis* bij een begrip): `POST …/regels/{id}/nieuwe-versie
  {verwachte_revisie, reden?}` maakt in één transactie een opvolger als concept, met een kopie van de inhoud en de
  passages (met hun beoordeling) en `opvolger_van`, en zet deze regel op `vervangen` met `vervangen_door` (audit
  `regel-vervangen`, met de reden). Geeft de opvolger (201). Een vervangen of afgewezen regel krijgt er geen (409);
  het agent-token krijgt een 403.
- **Wijzigen per deel** (`regel_store.wijzig`): `PATCH …/regels/{id} {verwachte_revisie, inhoud?: RegelInhoudDeel,
  naam?, akkoord?}` legt alleen de meegestuurde velden over de bewaarde inhoud en toetst het geheel (422 `contract` als de
  samenhang breekt). `naam` hernoemt het regelbegrip, met zijn eigen revisie, in dezelfde transactie; `akkoord` houdt een
  geaccordeerde regel geaccordeerd als de poort het na de wijziging toelaat. Een gelijke wijziging geeft geen revisie.
  `RegelInhoudDeel` is afgeleid van `RegelInhoud` (elk veld optioneel), zodat het nooit afwijkt. Het overnemen van een
  voorstel van Lex (PR 6) roept `maak_leeg` en `wijzig` direct aan.
- **Lex maakt geen regel** (ADR-021 §7): `POST …/regels` geeft het agent-token een 403 `alleen_voorstellen`. Lex stelt
  voor; de jurist maakt.
- **Eén schrijfpad** (`regel_store._gewijzigd_in`): werkgebiedslot, dan het regelslot, `verwachte_revisie` → 412,
  revisie +1, revisiekopie en audit (`regel-*`, `drager-*`). Elke mutatie behalve accorderen maakt een geaccordeerde regel
  weer een concept; een vervangen regel is alleen-lezen (409).
- **De smalle poort** (ADR-021 §6; `poort: {mag, redenen: [{code, melding}], vraagt: []}`): wat accorderen tegenhoudt,
  is alleen een genoemd begrip dat niet bestaat (`begrip_onbekend`) of niet geaccordeerd is (`begrip_niet_geaccordeerd`),
  een regelbegrip zonder naam (`naam_ontbreekt`), een geval zonder uitkomst waar de soort er een vraagt
  (`uitkomst_ontbreekt`; bij een uitvoer waar/onwaar of een beslisregel met onderwerp betekent een lege uitkomst WAAR),
  een specialisatie zonder onderwerp (`onderwerp_ontbreekt`: anders is "Een … is …" niet af), geen passage die niet is afgewezen (`geen_passage`), een open punt op
  de regel of op een regel die hij vervangt (`open_punt`, `open_punt_voorganger`) en een voorbeeld op `nee`
  (`voorbeeld_nee`). Daarbij de vier redenen van het waardebereik (besluiten 18 dec 2026, `regel_store._soortredenen`):
  een variabele of parameter in de regel zonder waardebereik (`waardebereik_ontbreekt`: de uitvoer, behalve bij een
  specialisatie, de invoer en de parameters), een soortfout (`soort_past_niet`: een bewerking of vergelijking tussen
  soorten die niet samengaan, zoals een datum min een bedrag, een voorwaarde die geen waar of onwaar geeft, of een
  uitkomst van een andere soort dan de uitvoer; `regel_rekenen.soortfouten` toetst met de evaluator zelf, op een
  proefwaarde per soort), een vaste waarde in de regel die niet in het bereik van haar begrip past
  (`waarde_buiten_bereik`) en een soort van de regel die niet bij de uitvoer past (`soort_regel_past_niet`, met
  `voorgestelde_soort`; een specialisatie met een uitvoer waar/onwaar past). Een begrip zonder waardebereik zegt over
  soorten niets: daar is `waardebereik_ontbreekt` voor, behalve bij de uitvoer als code de soort van de uitkomsten wel
  kent: dan `uitvoer_zonder_soort` ("De uitkomst is een datum; leg bij ‹uitvoer› een waardebereik datum vast, of kies een
  uitvoer die een datum is."), met een `voorstel {begrip_id, waardebereik: {soort}, soort?}` in de reden. Verder houden
  tegen (aanvulling ADR-021 bijlage A, 18 dec 2026): meer gevallen zonder voorwaarden
  (`gevallen_zonder_voorwaarden`) of een geval zonder voorwaarden dat niet als laatste staat (`anders_niet_laatst`):
  gevallen sluiten elkaar uit, en de evaluator rekent anders stil met het eerste; en termen zonder leesbare vorm
  (`termen_vorm`, `regel_rekenen.termfouten`: een voorwaarde zonder begrip, twee woorden of twee waarden naast elkaar,
  een uitdrukking die met een bewerking begint of eindigt). Een geval heet in een melding bij zijn label tussen
  aanhalingstekens, of bij zijn nummer, als opsomming met "en". De reden bij accorderen is optioneel.
- **Signalen** (`signalen: [{code, melding}]`) houden niets tegen: de gaten uit de skill, een opsomming met de waarden ja en nee (`opsomming_waar_onwaar`), een passage die open of niet
  actueel is, een gesignaleerde keuze of ontbrekend beleid, een waarde buiten het
  waardebereik in een voorbeeld (`waarde_buiten_bereik`, "Voorbeeld N: …": tabel 3.4 toetst bewust met onmogelijke
  invoer), een voorspelling die afwijkt en een voorbeeld dat zijn maker zelf beoordeelde.
- **Voorbeelden** (ADR-021 §5): per invoerbegrip een waarde (`onbekend` mag; bij een begrip met waardebereik
  waar/onwaar bewaard als WAAR/ONWAAR, net als de uitvoer bij een waar/onwaar-uitvoer), de
  voorspelde `uitvoer` (ook "Geen geval van toepassing", in die schrijfwijze bewaard), het `geval`, en
  één oordeel: `open`, `ja` of `nee` (is de uitvoer juridisch juist), met `toelichting`. De POST en de PATCH zetten nooit
  een oordeel (`voorbeelden_na`); dat gaat via `POST …/regels/{id}/voorbeelden/{nr}/oordeel {verwachte_revisie, oordeel,
  toelichting?}`. Een wijziging van soort, regelbegrip, uitvoer, onderwerp, tijd of gevallen zet de oordelen terug op
  `open` (`heropen_oordelen`). **Een oordeel verandert de regel niet** (review A1): *ja* of *open* laat een geaccordeerde
  regel geaccordeerd, zodat hij met een voorbeeld op ja per geval Gevalideerd wordt; `geaccordeerd_door` en
  `geaccordeerd_op` blijven, `geaccordeerd_revisie` schuift mee naar de nieuwe revisie (zoals bij de validatie van een
  begrip). Alleen *nee* zet hem terug naar concept, want de poort weigert dan (`voorbeeld_nee`).
- **De evaluator** (`regel_rekenen.py`): voorspelt per voorbeeld wat de regel oplevert, **het oordeel blijft van de
  jurist**. Puur, zonder opslag: `voorspellingen: [{nr, uitvoer, kan, reden, wijkt_af}]` op de kaart en `voorspelling`
  per voorbeeld in `GET …/voorbeelden`. Een reeks termen is een uitdrukking: operanden met woorden ertussen (maal en
  gedeeld door eerst, hooguit één vergelijking); een operatorbegrip rekent als zijn operator (`jas_operatoren.herken`).
  *Onbekend* werkt door: een bewerking met onbekend is onbekend, `alle` is onwaar zodra één deel onwaar is, `een_van`
  waar zodra één deel waar is. Het eerste geval dat geldt, bepaalt de uitvoer; een beslisregel of specialisatie zonder
  uitkomst is WAAR. De uitvoer staat in vaste vorm (WAAR/ONWAAR, JJJJ-MM-DD, JJJJ-MM-DDTHH:MM). Geldt geen geval, dan
  is een regel met uitvoer waar/onwaar ONWAAR (`waar_onwaar_uitvoer`: het waardebereik van de uitvoer, of een beslisregel
  of specialisatie zonder één uitkomst); een andere uitvoer heeft dan geen waarde, met de reden "Geen geval van
  toepassing." Een voorbeeld dat dat voorspelt, wijkt dan niet af. Wat niet kan (werkdagen, een dag die in de doelmaand niet bestaat, delen door nul, een
  geval zonder uitkomst) is `kan: false` met een reden, nooit een gok of een 500.
  - **Eén lezer.** De evaluator leest een waarde met de functies van `waardebereik` (die `past_in` ook gebruikt):
    *onbekend* en `n.v.t.`, waar/onwaar (ook ja/nee, "niet waar"), DD-MM-JJJJ en JJJJ-MM-DD, een tijdstip als
    "10-05-2026 14:30" of met `T`, een getal, en een duur zonder eenheid in de eenheid van het waardebereik. Een opsomming
    en tekst lezen als tekst. Een vaste waarde tegenover één begrip leest in de soort van dat begrip, een uitkomst die
    één vaste waarde is in die van de uitvoer (`lezing`): zo is "ja" bij een opsomming tekst en "12" bij een bedrag € 12.
  - **Duur** (review R1, R2): een duur hoort bij een familie, dagen en weken of maanden en jaren. Duur plus of min duur
    in dezelfde eenheid houdt die eenheid (2 weken + 3 weken = 5 weken); binnen een familie rekent de evaluator om naar
    dagen of maanden (1 week + 3 dagen = 10 dagen, 1 jaar + 6 maanden = 18 maanden), en vergelijken gaat ook zo (1 jaar
    > 11 maanden). Dagen met maanden is `kan: false`: een maand heeft geen vast aantal dagen. Een duur met een breuk
    (1,5 jaar) rekent hij niet.
  - **Maal en gedeeld door** (review R3, R4): een percentage rekent als deel van honderd. Gedeeld door iets van dezelfde
    soort is een **getal**, een verhouding (€ 50 ÷ € 200 = 0,25; 3 ÷ 4 aantallen = 0,75; 10% ÷ 50% = 0,2); een
    percentage maal een percentage is een percentage (10% × 50% = 5%); een bedrag maal of gedeeld door een aantal,
    percentage of getal blijft een bedrag. Een bedrag maal een bedrag en iets anders dan een bedrag gedeeld door een
    bedrag rekenen niet, en zijn daarmee ook een `soort_past_niet` in de poort.
  - **Afronden** (review R6): de voorspelde uitvoer rondt half naar boven af op de `decimalen` van het waardebereik
    van de uitvoer, anders op vier decimalen (`PRECISIE`). `wijkt_af` leest beide kanten in dat waardebereik en rondt ze
    op dezelfde precisie af voor het vergelijkt: € 33,33 wijkt bij twee decimalen niet af van € 33,333.
- **De regeltekst rekent de server** (`regeltekst.regeltekst`, puur, ADR-021 §2): `{tekst, markdown, gevallen}`. Een
  rekenregel: "De ‹uitvoer› [van een ‹onderwerp›] [in een ‹tijd›] moet berekend worden als ‹uitkomst›"; een
  beslisregel: "Een ‹onderwerp› heeft (geen) ‹uitvoer›", of "De ‹uitvoer› is ‹uitkomst›" (zonder uitkomst: "is waar"); een specialisatie: "Een
  ‹onderwerp› is ‹uitvoer›". Eén voorwaarde staat in de zin ("indien …"); meer worden een lijst onder "indien aan alle
  (één van de) volgende voorwaarden is voldaan:". In de Markdown zijn woorden vet en begrippen cursief; lijsten, nooit een
  tabel. Meer gevallen staan als blokken onder elkaar, met hun label.
- **De regelzin in delen** (ADR-021 bijlage A, *De regelzin in delen*): elk geval draagt ook `zinnen: [{niveau, delen}]`,
  één per regel van zijn `tekst` (0 hoofdzin, 1 voorwaarde, 2 voorwaarde in een groep). Een deel is `tekst`, `begrip`
  (`{begrip_id, naam, rol}`, rol uitvoer/onderwerp/tijd/invoer/operator), `woord` (`{code, label}`) of `waarde`. De zin
  wordt één keer in delen gebouwd; `tekst` en `markdown` zijn daar een weergave van (`regeltekst.tekst_van`), zodat ze
  niet uiteen kunnen lopen. `regeltekst(inhoud, namen, begrippen=None)`: met de begrippen herkent de zin een
  operatorbegrip ook aan klasse en alternatieve term. Elk item van `begrippen` in de regel draagt `afgeleid_door: [{id,
  naam}]`: de andere geldende regels in het werkgebied met dit begrip als uitvoer, uit dezelfde gegevens als
  `relaties.afgeleid_door` (geen query per begrip).
- **Passages** (ADR-021 §6, zoals de koppelingen van een begrip): een passage draagt de regel als geheel, zonder rol of
  geval. `POST …/passages {verwachte_revisie, element_ids, akkoord?}` koppelt (wat er al is, slaat het over);
  `POST …/passages/beoordelen {verwachte_revisie, koppeling_ids, beoordeling}` beoordeelt in bulk, in één revisie en
  alles of niets (een onbekende passage is 404 `onbekende_passage`); `DELETE …/passages/{koppeling_id}` ontkoppelt, en
  de laatste passage is 409 `laatste_passage`. Met `akkoord` zijn de nieuwe passages meteen beoordeeld en blijft een
  geaccordeerde regel geaccordeerd als de poort het toelaat (`_heraccordeer`, in dezelfde transactie); anders maakt een
  wijziging hem een concept. Verversen en beoordelen per drager zijn vervallen. Een passage op de regel is
  `{koppeling_id, element_id, klasse, tekst, vindplaats, bronreferentie, beoordeling, actueel}`, met `bron` (uit de
  vastgelegde snapshot; `soort` `jci`, `anker` of `geen`; een jci wordt nooit afgeleid) en wie hem toevoegde en
  beoordeelde. `GET …/passages` geeft ze los.
- **Relaties** (`relaties`, afgeleid bij het lezen): de uitvoer, het onderwerp en de tijd, de invoer en parameters (elk
  `{id, naam, status, klasse, waardebereik?}`, zodat de regelpagina en Lex de keuzes filteren zonder extra verzoek),
  de geldende regels die een begrip van deze regel afleiden (`afgeleid_door`) en die zijn uitvoer
  gebruiken (`invoer_van`, elk `{id, naam}`).
- **Gevalideerd** (`weergavestatus.van_regel`, `regel_gevalideerd`): geaccordeerd, en elk geval heeft een voorbeeld op
  `ja` (bij meer gevallen het geval dat het voorbeeld noemt).
- **Lex leest de regels**: `GET /v1/werkgebieden/{id}` draagt `regels` (`regel_store.samenvatting`), graph-qa leest met
  `GET /v1/regels` en `GET …/regels/{id}`.
- **De regels in de kennisgraaf** (`regel_projectie.py`, `shapes/regels-wa.ttl`, WA-vocabulaire 4.0.0): per regel status,
  soort, regelbegrip, uitvoer, onderwerp en tijd, `wa:gebruiktBegrip` voor de begrippen in de termen (ook per geval en per
  voorwaarde), uitleg en toelichting, de gevallen met hun regeltekst, de voorwaarden in twee lagen (de tekst afgeleid uit
  de termen), de voorbeelden met waarden, uitvoer en oordeel (`wav:VoorbeeldShape`: open, ja of nee), en de passages met
  `wa:rustOp` en `prov:wasDerivedFrom` naar de bronnode. Zie ook §*Begrippen naar de kennisgraaf*.
- **Compact lezen en schrijven**: `?vorm=kort` (of `stand`) op elke schrijfroute, op `GET …/regels/{id}` en op de lijst
  geeft `regel_store.kort`; `GET …/regels/{id}/poort` geeft de stand.
- **De opvolging met namen** (`opvolging: {vervangen_door: {id, naam} | null, vervangt: [{id, naam}]}`), ook in het
  overzicht. **Vervangen** gaat met `POST …/afwijzen` en `opvolger_id`; de open punten van de voorganger tellen in de poort
  van de opvolger tot ze zijn omgehangen. **De opvolger wissen herstelt de voorganger** (`_herstel_voorgangers`).
- **Open punten op de regel**: het object en zijn besluitroute zijn van `open_punt_store`. Elk open punt van elke soort
  houdt het accorderen tegen (`BLOKKERENDE_STANDEN`); een geaccordeerde regel die er een krijgt, is weer een concept
  (`naar_concept_door_open_punt`, audit `regel-heropend-door-open-punt`). **Een punt van Lex (herkomst `lex`) doet dat niet**: de AI stelt voor, de mens beoordeelt
  (review dec 2026, AW4); het agent-token maakt alleen een punt met herkomst `lex` (anders 403 `herkomst`).
- **Accorderen leest onder een leesslot** (`_leesslot`, `FOR SHARE`): de begrippen en de markeringen van de passages.
- **De hiërarchie wordt afgeleid** (`GET …/regels/hierarchie`, `regel_store.keten`): pijlen van de regel die een begrip
  afleidt naar de regel die het als invoer gebruikt, de volgorde van onder naar boven, basisgegevens en signalen
  (`zelfde_uitvoer`, `regelbegrip_meer_uitvoeren`, `kring`).
- **De volledigheidstoets**: `regel_store.regel_gaten` geeft de gaten uit de skill (`regelgaten.json`) die in v2 nog iets
  zeggen: een regelbegrip zonder "bepalen" of met "bepalen van de/het …", een parameter zonder tijdvak of met een waarde
  in de definitie, een impliciete invoer, een contextbron en een operator in de grondslag zonder begrip. Wat de termen al
  uitsluiten, meet hij niet meer. Het skelet (`regelskelet.gaten` in `GET weergave?vorm=skelet`) noemt daarnaast
  `dubbele_uitvoer`: de markering ligt binnen een andere afleidingsregel met dezelfde `afleidt` (`regelskelet.dubbel_gat`).
  Een gat is een signaal.
- **Afwijzen bewaart** (reden optioneel); **verwijderen is echt wissen**, met een auditregel.
- **Het overzicht over werkgebieden heen** (`GET /v1/regels`): zoeken in naam, uitvoer en regeltekst, filteren op status
  (`concept`, `geaccordeerd`, `afgewezen`, `vervangen`), werkgebied, `mijn` en `stand`, met `per_status` en `per_stand`.
- Artefactsoorten: `regel` (ref `werkgebied_id`, `regel_id`) en `regels` (ref `werkgebied_id`), allebei met versies.
- **Termijnen als eerste bestand** (`scripts/importeer_regels_termijnen.py`): zet R1–R8 van het team met hun open
  punten, keuzes en parameterwaarden in Termijnen, via de BFF met een accounttoken uit de omgeving (herkomst `import`), in
  contract v2. Wat het verslag alleen in vrije tekst zegt (zoals het tellen van maanden), staat woordelijk in de `uitleg`;
  het script verzint er geen begrip voor. Droog tenzij `--uitvoeren`, idempotent op een sleutel vooraan in de
  toelichting; begrippen en markeringen vindt het op inhoud.
- Tests: `tests/test_regels.py`, `test_regeltekst.py`, `test_regel_rekenen.py`, `test_regel_projectie.py`,
  `test_regelgaten.py`, `test_regel_woorden_drift.py` en `test_importeer_regels_termijnen.py`.

## Regelvoorstellen van Lex

ADR-021 §7 (`regel_voorstellen.py`, `regel_voorstellen_store.py`, `regel_voorstellen_contracts.py`, tabel
`regel_voorstellen`). Lex maakt geen afleidingsregel; hij legt per uitvoer zonder regel een voorstel neer, en de jurist
maakt de regel of zegt *Niet nu* – de blauwdruk van de begripvoorstellen. Stijl C.

- `POST /v1/werkgebieden/{id}/regels/voorstellen` – alleen de agent (client `graph-qa`; anders 403 `alleen_lex`).
  Upsert op `sleutel`: een open voorstel wordt bijgewerkt, een *Niet nu* komt alleen terug als de inhoud verandert
  (`inhoud_hash`), een overgenomen voorstel blijft zoals het is. Heeft de uitvoer al een geldende regel, dan 409
  `uitvoer_heeft_regel`. Het concept is `RegelInhoud` van contract v2 (ADR-021 bijlage A); soort en uitvoer moeten gelijk
  zijn aan die van het voorstel.
  **Het kaartje zegt iets** (18 dec 2026): `bron {element_id, label, citaat}` (de bepaling; het citaat letterlijk,
  hoogstens 600 tekens, afgekapt op een woordgrens met "…"), `uitvoer_vraag {naam, soort, waarom}` (de naam die Lex
  voorstelt voor het uitvoerbegrip, alleen zolang er geen is; anders 422) en `grondslag` (waarom dit een regel is, in
  gewone taal; `waarom` blijft voor de audit). Code toetst wat het model formuleert: `uitvoer` is nooit een wetszin (meer
  dan acht woorden of een leesteken aan het eind is 422, behalve als hij gelijk is aan `bron.label`), elk item van
  `ontbreekt` ook niet, en `ontbreekt` noemt elk begrip één keer (vergelijkvorm: kleine letters, één/een, zonder lidwoord
  of rol) en nooit een operator (`jas_operatoren.herken`, ook "waardebereik van termijn na"). Een voorstel mét `bron`
  laat de open kaartjes zonder `bron` (van vóór die dag) **vervallen** (status `vervallen`, audit
  `regelvoorstel-vervallen`): ze staan niet naast de nieuwe. Oude rijen zonder de nieuwe velden blijven leesbaar
  (`bron: null`, `grondslag: ""`). De hash van een voorstel (*Niet nu* komt terug) telt de nieuwe velden niet mee.
- `GET …/regels/voorstellen` – de open voorstellen (`?alle=1`: ook de besloten), zonder de voorstellen waarvan de uitvoer
  inmiddels een regel heeft. `kan_maken` zegt of er een uitvoerbegrip is.
- `POST …/regels/voorstellen/{v}/overnemen` – *Regel maken*: de regel ontstaat met dezelfde maakfunctie als
  `POST …/regels` (`regel_store.maak_leeg`, herkomst `lex`), daarna vult `regel_store.wijzig` het concept als inhoud.
  Weigert die het concept (409/412/422), dan blijft de regel leeg en zegt `melding` waarom (`concept_overgenomen: false`).
  Zonder uitvoerbegrip 409 `begrip_ontbreekt`; zonder markeringen (op het kaartje of `element_ids: []`) 422
  `geen_markering`, en het kaartje blijft open. Een kaartje mag zonder markeringen bestaan: de jurist kiest ze dan bij
  het maken. Het besluit `overgenomen` valt in de transactie die de regel maakt (`maak_leeg(in_transactie=…)`, onder het
  werkgebiedslot): van twee gelijktijdige overnames maakt de tweede geen regel of regelbegrip, maar krijgt 409
  `voorstel_besloten` (review A3).
- `POST …/regels/voorstellen/{v}/afwijzen` – *Niet nu*, met een optionele reden. Beide besluiten staan in de audit van het
  werkgebied (`regelvoorstel-overgenomen`, `regelvoorstel-niet-nu`) en nooit in `agent_toegang.TOEGESTAAN`.
- `POST …/regels/voorstellen/{v}/uitvoerbegrip` `{naam, soort?}` – *Begrip maken* vanaf het kaartje: het begrip van de
  uitvoer op de passage van `bron.element_id` (een kaartje zonder `bron`: de eerste markering; zonder markering 422
  `geen_passage`), met `waardebereik.soort` als die gegeven is. Geen begrip zonder grondslag: de passage gaat door
  `begrip_store.bewijzen` (422 `element_buiten_werkgebied`) en het begrip ontstaat met `begrip_store.maak_in`, in dezelfde
  transactie als het kaartje, onder het werkgebiedslot. Heet een geldend begrip in het werkgebied al zo (vergelijkvorm),
  dan koppelt het kaartje dát begrip (`begrip_nieuw: false`; 409 `uitvoer_heeft_regel` als het al een regel heeft). Het
  kaartje krijgt `uitvoer_begrip_id`, `uitvoer` = de naam, `kan_maken: true`, het concept dezelfde uitvoer, en de naam
  verdwijnt uit `ontbreekt` en `uitvoer_vraag`. 409 `voorstel_besloten` als het niet open is, `uitvoerbegrip_bestaat` als
  het al een uitvoerbegrip heeft. Audit `regelvoorstel-uitvoerbegrip` (met de naam die Lex voorstelde). Antwoord
  `{voorstel, begrip (kort), begrip_nieuw}`. Niet in `agent_toegang.TOEGESTAAN`.

## Lex werkt een regel uit

ADR-021 bijlage B, PR 7 (`regel_kaart.py`, `regel_kaart_store.py`, `regel_kaart_contracts.py`, tabellen
`regel_kaartruns` en `regel_kaartvoorstellen`). De blauwdruk van *Lex naast de kaart* bij een begrip: een **kaartrun** is
één actie van Lex op één regel, en wat hij oplevert zijn **voorstellen per blok**. Een voorstel wijzigt niets; pas
*Overnemen* door de jurist raakt de regel. Stijl C. Alles onder `/v1/werkgebieden/{id}/regels/{r}`.

| Actie | Blok | `waarde` van het voorstel | Overnemen |
|---|---|---|---|
| `regel` | `gevallen` | `{gevallen}` (compact, zoals bewaard) | vervangt de gevallen; rust op `basis` |
| `uitleg` | `uitleg` | `{tekst}` | vervangt; rust op `basis`; `aanpassing` mag |
| `toelichting` | `toelichting` | `{tekst}` | vervangt; rust op `basis`; `aanpassing` mag |
| `interpretatie` | `interpretatie` | `{bron, passage}` | voegt de bron toe aan `interpretatiebronnen` (dezelfde soort en vindplaats: niets) |
| `voorbeelden` | `voorbeelden` | `{voorbeeld: {waarden, uitvoer, toelichting}}` | voegt de rij toe, oordeel `open`, `door: lex` |

- `POST …/kaart-runs` `{actie, op_voorstel_id?}` – legt de invoer vast (201) of geeft de lopende run terug, of de klare
  zolang er open voorstellen aan hangen die de toets van nu nog halen (200; `nieuw`). Die voorstellen gaan bij de start
  opnieuw door dezelfde toets als de uitkomst (`_toets`); wat hem niet meer haalt, bijvoorbeeld na een strengere poort,
  **vervalt** ("De toets van nu keurt dit af: …") en houdt geen nieuwe run tegen. Idempotent op de invoer: actie, regel-id en revisie, de termen
  (als hash) en het voorstel waarop de run rust. De invoer (`GET …/kaart-runs/{run}?invoer=true`) is `{actie, werkgebied,
  regel, termen, op_voorstel?}`: de regel zoals `GET …/regels/{r}` (regeltekst, passages, relaties), en de gesloten lijst
  waaruit het model kiest – de begrippen van het werkgebied die niet afgewezen of vervangen zijn, zonder regelbegrip en
  uitvoer, met klasse en waardebereik, en de woorden van het register (`jas_operatoren.WOORDEN`).
- **Op gevallen.** `uitleg`, `toelichting` en `voorbeelden` vragen een regel met minstens één term in een uitkomst of
  voorwaarde (409 `geen_regel`), tenzij de run rust op een open voorstel `gevallen` van dezelfde regel dat nog op de
  huidige gevallen rust (`op_voorstel_id`; anders 409 `basis_ongeldig` of `voorstel_verouderd`).
- `POST …/loopt`, `…/mislukt` en `PUT …/uitkomst` – de levensloop (`runs.py`). De api **toetst de uitkomst opnieuw**: het
  blok hoort bij de actie, elk begrip in voorgestelde gevallen staat in de lijst van de invoer, de inhoud met die
  gevallen valideert als `RegelInhoud`, de termen hebben een leesbare vorm (`regel_rekenen.termfouten`: "de termen
  kloppen niet: …"; in een concept van de jurist is dat een poortreden, `termen_vorm`), en een voorbeeld noemt alleen
  invoer of parameters van de regel. Wat dat niet haalt, valt weg met "Voorstel <n> viel weg: …" in de `melding` van de
  run, met begrippen bij hun naam; de rest blijft. Bij een voorbeeld rekent
  `regel_rekenen.voorspel`; wijkt dat af van de uitvoer van Lex (`wijkt_af`), dan wordt het voorstel geel met die zin als
  aandachtspunt. Dezelfde uitkomst nog eens geeft hetzelfde; een andere op een klare run 409.
- `GET …/kaart-voorstellen?status=open|alle` – de voorstellen (standaard open, nieuwste eerst), per actie de laatste run
  (`runs`) en het budget. Elk voorstel draagt `basis`, `status`, `verouderd` en `wacht_op_regel` (alleen bij een open
  voorstel), en `op_voorstel: {id, status}` als het op voorgestelde gevallen rust. Bij gevallen: `regeltekst` (`{tekst,
  markdown, gevallen}`, zoals de api de zin maakt, met de `zinnen` in delen per geval) en bij een open voorstel `poort` (`{mag, redenen}`, de poort als het voorstel
  was overgenomen; via `regel_store._lees` zonder te schrijven). Bij een voorbeeld: `voorspelling` (`{uitvoer, kan,
  reden}`), op de gevallen waarop het wacht of anders op de huidige.
- `POST …/kaart-voorstellen/{v}/overnemen` `{verwachte_revisie, aanpassing?, nu_gezien?}` – via
  `regel_store._gewijzigd_in` (revisie, revisiekopie en audit `regel-voorstel-overgenomen`; een geaccordeerde regel
  wordt weer een concept), met dezelfde toetsen als een wijziging (`RegelInhoud`, `_toets_begrippen`, `voorbeelden_na`,
  `heropen_oordelen`), in één transactie met het besluit. Rust het voorstel op een open voorstel `gevallen`: 409
  `wacht_op_regel`. Verouderd (gevallen of tekst anders dan `basis`, of de gevallen waarop het rustte anders
  overgenomen): 409 `voorstel_verouderd` met `{toen, nu, voorstel}`, tenzij `nu_gezien: true`. `aanpassing` buiten
  uitleg en toelichting: 422 `aanpassing`. Draagt de regel het al, dan geen revisie maar wel het besluit. Geeft de regel.
- `POST …/kaart-voorstellen/{v}/afwijzen` `{reden?}` – het voorstel blijft bewaard (audit `regel-voorstel-afgewezen`).
  Wat op een afgewezen voorstel `gevallen` rust, **vervalt** mee. Een tweede besluit: 409 `al_besloten`.
- **Vervallen** (status `vervallen`) is geen besluit van de jurist: het voorstel is niet meer open en niet over te nemen
  (409 `al_besloten`), blijft bewaard met de reden en zonder `besloten_door`, en de audit krijgt
  `regel-voorstel-vervallen` (`{voorstel_id, blok, reden, oorzaak}`; `oorzaak` is `toets` of het voorstel waarop het
  rustte). Vervalt een voorstel `gevallen`, dan vervalt wat erop rust mee. De werkplek toont alleen open voorstellen.
- **Het agent-token** mag wat graph-qa aanroept (starten, de run lezen, `loopt`, `mislukt`, `uitkomst` en de lijst
  lezen; `agent_toegang.TOEGESTAAN`, samen met de aanroepen in `wetsanalyse_api.py`). Overnemen en afwijzen zijn van de
  jurist: 403, en ze staan in `BESLISSINGEN` van `tests/poort/test_agent_toegang.py`. Een regel wissen wist zijn runs en voorstellen; een werkgebied wissen ook
  (`WERKGEBIED_TABELLEN`).
- Tests: `tests/test_regel_kaart.py`.

## Open punten

`/v1/werkgebieden/{id}/open-punten` (L-X-1 uit de lessen van Termijnen; ADR-018 §6), in `open_punten.py`,
`open_punt_store.py` en `open_punt_contracts.py`. Een open punt is wat een analyse niet stil mag beslissen. De vorm
komt uit de skill (`references/afleidingsregels.md`, *Wat open blijft*):

- **De soort**: `interpretatiekeuze`, `ontbrekend_uitvoeringsbeleid`, `onderzoekspunt` of `gat_in_de_annotatie`. De
  codes staan in `Soort`, de namen in de skill. `test_de_soorten_zijn_die_van_de_skill` leest de skill en vergelijkt.
- **Waar het aan hangt** (`hangt_aan`, een of meer): een regel, een geval van een regel, een markering, een begrip of
  een deelvraag. De store toetst bij schrijven of ze bestaan (422 `onbekend`). Bij lezen draagt elke aanhaking
  `bestaat`, want een markering kan later verdwijnen. `?aan=regel&aan_id=…` vindt ook de punten op een geval van die
  regel.
- **De lezingen** (labels A, B, …) met hun grondslag (markering, bron, begrip of stuk). Een interpretatiekeuze heeft
  er ten minste twee.
- **Wat nog getoetst moet worden** (`te_toetsen`), elk met een bronsoort (`wetsgeschiedenis`, `jurisprudentie`,
  `beleid`, …). Een getoetst punt zegt wat de toets opleverde.
- **De keuze** (`keuze`: gekozen lezing, motivering, methode, uitkomst, door, op). Die zet alleen `POST …/{punt}/besluit`.
  Het is één route voor elke plek waar de jurist kiest: de regelkaart, de begripskaart, een markering of de keuzekaart in
  het gesprek. Ze staat niet in `agent_toegang.TOEGESTAAN`, en `tests/poort/test_agent_toegang.py` noemt haar bij de
  beslissingen. Zonder lezingen is de motivering het besluit. Een leeg besluit heropent een besloten punt; op een open
  punt is het een 422 `leeg_besluit`, en een onbekend veld ook (`Revisie`: `extra="forbid"`; e2e-run 20 nov 2026, B5).
- **Ontbrekend uitvoeringsbeleid zegt wat het besluit is** (`uitkomst`): `gekozen` (het beleid is er, of een lezing is
  gekozen) of `gesignaleerd` (het beleid ontbreekt; de motivering zegt welk, M01 stap 5). Zonder lezing en zonder
  uitkomst is het een 422 `uitkomst`; `gesignaleerd` bij een andere soort ook.
- **De status volgt uit keuze en toetsen** (`status_van`): `open`, `gesignaleerd`, `gekozen`, of `getoetst` als ook elke
  toets is afgevinkt. De client zet hem nooit. Verdwijnt de gekozen lezing uit de lezingen, dan vervalt de keuze. Alleen
  `open` houdt een regel tegen; een gesignaleerd punt staat in de signalen van de regel.
- **`GET …/open-punten?regel_id=`** is kort voor `aan=regel&aan_id=…` (ook de punten op een geval van die regel).
- **Een keuze vervalt als het punt een ander punt wordt**: een PATCH die de soort of de verzameling lezingen verandert,
  laat de keuze vallen (`keuze_vervallen`). Waar een punt aan hangt, wijzig je alleen met omhangen (de PATCH geeft 409
  `omhangen`), en een geval moet al bij het aanmaken een label van zijn regel zijn (422 `geval_onbekend`). Een punt dat
  nog open is, wis je ook zonder reden (besluit gebruiker 10 dec 2026); een `reden` (query) staat in de audit. Review regelstapel,
  20 nov 2026.
- **Omhangen** (`POST …/{punt}/omhangen {verwachte_revisie, hangt_aan}`, A2): alleen waar het punt aan hangt, met een
  revisie en de auditregel `open-punt-omgehangen` (`toen`, `nu`). De rest van de inhoud en de keuze blijven staan. Een
  geval moet een label van zijn regel zijn (422 `geval_onbekend`). Het is een besluit van de jurist, niet van Lex.
- **Revisies en audit** zoals bij een regel: `verwachte_revisie` → 412, een kopie per revisie in `open_punt_revisies`
  (met het werkgebied, zodat wissen haar meeneemt) en de acties `open-punt-*` in de audit. Het besluitenlog van het
  rapport noemt `open-punt-besloten` en `open-punt-heropend`.
- **Lex leest mee, schrijft niet**: `GET /v1/werkgebieden/{id}` draagt `open_punten` (`samenvatting`: een telling per
  status en hoogstens `MAX_SAMENVATTING` punten in het kort, de open eerst). `agent/werkgebied_context.py` zet ze in
  het dossier van het gesprek. Zonder open punten is die tekst byte-gelijk.
- **Het rapport** heeft hoofdstuk 8, *Open punten* (`werkgebied_rapport.open_punten_regels`, model `OpenPunt`).
- **Aan wie een punt gaat** (G2, plan methode-gaten): elk punt draagt `geadresseerde` (`geadresseerde_van`, afgeleid):
  een gesignaleerd punt gaat naar wie de keuze noemt, ontbrekend uitvoeringsbeleid en een interpretatiekeuze naar `beleid`,
  de rest is `intern`. `GET …/open-punten?geadresseerde=` filtert erop. Bij ontbrekend beleid dat je signaleert, zegt
  `Besluit.vorm` welke vorm het beleid nodig heeft (`beleidsregel` of `intern_document`; elders 422 `vorm`).
- **De lijst voor het beleid of de wetgever** (`GET …/open-punten/export?geadresseerde=beleid|wetgever&formaat=md|pdf|json`,
  vóór `{punt_id}`): de besloten punten voor die geadresseerde als eigen document (`werkgebied_rapport.Oplevering`,
  `oplevering_regels`; `werkgebied_export.oplevering`), met de telling van wat nog open staat. Zonder graaf: waar een punt
  aan hangt, komt uit Postgres (`open_punt_store.aanhaking_labels`), een bron krijgt haar plek uit de IRI.
- **Formuleringen onder één begrip** (G13): `combineren` en het akkoord op een of meer groepen roepen in hun transactie
  `open_punt_store.stel_synoniemen_voor` aan. Dragen de duidingen van het begrip twee of meer verschillende formuleringen
  (`formulering_sleutel`: zonder hoofdletters, randleestekens en lidwoord vooraan), dan komt er een interpretatiekeuze met
  herkomst `systeem`: lezing A synoniemen (signaal aan de wetgever), lezing B een verschil in betekenis (splitsen).
  Idempotent op vraag en begrip. Geen client kan de herkomst `systeem` claimen (`OpenPuntAanmaak`).
- **Het onderzoekspunt van de bronselectie is een open punt** (soort `onderzoekspunt`, aan de deelvraag, of bij een
  werkgebied zonder deelvragen aan het werkgebied: soort `werkgebied`).
  - Het overzicht van de bronselectie toont de open punten per deelvraag (`open_punten: [{id, tekst, status}]`), en de
    poort *beoordelen* telt ze. Een besluit lost ze op.
  - De statusroute weigert het oude veld `open_punten` (422). De kolom `bronselectie_voortgang.open_punten` leest of
    schrijft niemand meer; ze blijft alleen staan voor bestaande databases.
  - Lex legt een punt vast met `POST …/open-punten`; dat staat in `agent_toegang.TOEGESTAAN`, het besluit niet.
- **De onderbouwing van een lezing** (G12, plan methode-gaten fase 5d; `tests/test_lezingen_onderbouwen.py`).
  `Lezing.onderbouwing` en, voor een bron die niet over één lezing gaat, `OpenPuntInhoud.onderbouwing`: elk een
  `Onderbouwing` (een `GeciteerdeBron`: soort, vindplaats met de vormtoets van een interpretatiebron, duiding, instantie,
  onherroepelijk, plus de letterlijke `passage`) met `door` (`lex` of `jurist`) en `op`. Lege lijsten vallen weg uit de
  inhoud, zodat een punt zonder onderbouwing byte-gelijk blijft.
  - **Alleen via `POST …/open-punten/{punt}/onderbouwing`** (`store.onderbouw`, invoer `OnderbouwingInvoer`): `{lezing,
    bronnen: [1–20], verwachte_revisie?}`, met `lezing` leeg voor het punt zelf. De route voegt toe (dubbel op soort,
    vindplaats en passage telt niet; niets nieuws is geen revisie), hoogstens `MAX_ONDERBOUWING` per lezing (422
    `te_veel`); een onbekende lezing is 422 `lezing_onbekend`. `door` zet de api: `lex` bij het agent-token, anders
    `jurist`. **Een vondst van Lex vervangt een eerdere vondst van Lex met dezelfde bron** (soort en vindplaats, zonder
    hoofdletters), bij het punt of bij welke lezing ook, en een gelijke vondst op dezelfde plek geeft geen revisie;
    `detail.vervangen` in de audit noemt wat wegging. Een vondst van de jurist blijft altijd staan (nameting leesronde
    9 dec 2026: dezelfde kst stapelde als tweede onderbouwing). Auditregel `open-punt-onderbouwd`. Ze raakt de keuze, de status en `te_toetsen` niet, en maakt geen regel
    concept (`_gewijzigd_in(..., naar_concept=False)`): **een onderbouwing is geen beslissing**. Ze staat in
    `agent_toegang.TOEGESTAAN`; het besluit en de PATCH niet.
  - Aanmaken laat een meegestuurde onderbouwing weg, en een PATCH kan haar niet wissen of invoegen
    (`behoud_onderbouwing`: per label overgenomen; die van een verdwenen lezing gaat naar het punt).
  - Afvinken van `te_toetsen` blijft de PATCH van de jurist; de werkplek zet de vondsten als voorstel klaar (*Neem de
    vondst over als uitkomst*).
  - **De vorm voor de leesronde (5e)**: graph-qa roept `WetsanalyseApi.onderbouw_open_punt(werkgebied_id, punt_id,
    {lezing, bronnen: [{soort, vindplaats, duiding?, instantie?, onherroepelijk?, passage}]})` aan, één keer per lezing
    waarover een subagent iets las en citeerde, met de passage letterlijk uit het stuk en instantie en stand uit de
    metadata van de connector. Lex kiest daarmee geen lezing en vinkt niets af.
  - Het rapport (schema v5) zet de onderbouwing per lezing en bij het punt in hoofdstuk *Open punten*
    (`werkgebied_rapport.OpenPuntOnderbouwing`).

## Validatiegevallen

`validatiegevallen.py` (G16, stap 1): `GET /v1/werkgebieden/{id}/validatiegevallen?formaat=json|csv[&download=true]`
(schema `validatiegevallen-v2`). De voorbeeldreeksen van de afleidingsregels waarover de jurist oordeelde (`ja` of `nee`:
is de uitvoer juridisch juist, ADR-021 §5), als gevallen om een uitvoeringssysteem mee te toetsen. Een afgewezen of vervangen regel doet niet
mee. **Alleen regels** (besluit gebruiker 17 dec 2026, na Handleiding §3.6.2 en §3.9c): de concrete voorbeelden bij een
begrip toetsen de definitie (activiteit 3) en horen bij het begrip; ze zijn geen validatiegeval. De werkplek toont de
verzameling niet: de voorbeelden staan bij de regel zelf en in het rapport van het werkgebied. Elk geval draagt de status van zijn regel; `goedgekeurd` is geaccordeerd. Een regelgeval draagt `berekend` (de voorspelling
`{uitvoer, kan, reden, wijkt_af}`) en `berekend_wijkt_af` van de evaluator (§*Afleidingsregels*; in de CSV de kolom `berekend` achteraan, als tekst). CSV met de formuleverdediging van de
exports (`annotatie_export.cel`). Alleen lezen; niet in `agent_toegang.TOEGESTAAN`. Tests: `tests/test_methode_gaten_fase1.py`.

## Herleiding

`werkgebied_herleiding.py` (G4, plan methode-gaten fase 3 §4): `GET /v1/werkgebieden/{id}/herleiding?ingang=soort|scenario&formaat=json|csv[&download=true]`.
Per begrip, afleidingsregel, open punt en scenariostap de ketens tot de bronnode (artikel, lid, jci), **afgeleid en niet
opgeslagen**. Een keten is een lijst schakels (`{soort, id, label, rol?, …}`), de laatste een bronnode met
`rol_bronselectie` (de meest specifieke omvattende selectie via `werkgebied_store.omvat`; leeg = buiten de bronselectie).

- **Per rij** `zonder_bron` (geen keten eindigt bij een bepaling; die rijen staan bovenaan in hun groep) en
  `rust_op_contextbron` (via `regel_store.contextbronnen`, dezelfde regel als het gat in `regel_gaten`: een bronnode onder
  een selectie met rol context).
- **De ketens**: een begrip via zijn dragende passages; een regel via zijn dragers (met het geval); een open punt via elke
  aanhaking (`AANHAKINGEN`, één functie per soort van `Aanhaking`; `tests/poort/test_herleiding_aanhakingen.py` bewaakt dat
  elke soort er een heeft) plus de grondslag van de gekozen lezing; een stap via de stapselectie van de naspeelmodus
  (`scenario_naspelen.stapselectie`, één gedeelde functie). Vervangen en afgewezen objecten doen niet mee.
- **Geen N+1**: een vast aantal queries per verzoek, de bronreferenties in één batch
  (`annotatie_v2_store.bronreferenties`); `test_geen_query_per_koppeling` bewaakt het.
- **De ingang**: `soort` geeft een groep per soort, `scenario` een groep per scenario met zijn stappen.
- **CSV**: één regel per schakel (`KOLOMMEN`), met de formuleverdediging (`annotatie_export.cel`) en `bestandsnaam.met_tijd`.
- Alleen lezen; niet in `agent_toegang.TOEGESTAAN`. Tests: `tests/test_werkgebied_herleiding.py`.

## Werkvoortgang

`werkvoortgang.py`, `werkvoortgang_contracts.py`; ADR-018 bijlage A §5.4 (besluit 7.12), PR fase 4b (R5). Stijl C, tabel
`werkvoortgang` in `WERKGEBIED_TABELLEN`.

- **Eén generieke stand** per werkgebied, soort en onderwerp: geen rij = `niet_gestart`, dan `in_behandeling`,
  `voorlopig_afgerond`, `beoordeeld` en `opnieuw_bekijken`. Regels is de eerste soort (onderwerp = het uitvoerbegrip); de
  bronselectie (`bronselectie_voortgang`) verhuist later (K3).
- **Twee routes, twee rollen**: `POST …/werkvoortgang/{soort}/{onderwerp}/stap` (starten, afronden) is van de agent en de
  werkplek en staat in `agent_toegang.TOEGESTAAN`; `…/besluit` (beoordelen, heropenen) is van de jurist en staat daar nooit in.
- **Bij regels volgt *beoordeeld* uit het accorderen**: het lezen geeft `beoordeeld` (`afgeleid: true`) zodra een regel met
  die uitvoer geaccordeerd is, en `beoordelen` via de besluitroute is dan 409 `afgeleid`. Heropent de jurist na het
  accorderen, dan wint zijn rij, ook met de stappen die de agent daarna zet (`werkvoortgang._afgeleid`: de rij wint als ze
  ná het laatste accorderen veranderde). Een stap op een afgeleid beoordeeld onderwerp is daarom 409 `stand`: eerst
  heropenen (review api, 8 dec 2026).
- **Idempotent**: een stap naar de stand waar de rij al staat doet niets, ook geen revisietoets; anders
  `verwachte_revisie` → 412.
- `GET /v1/werkgebieden/{id}` draagt `werkvoortgang` (`samenvatting`: telling per soort en stand, hoogstens
  `MAX_SAMENVATTING` onderwerpen, `afgekapt`); graph-qa zet het in het dossier van het gesprek.
- **Het agent-token en de regels**: `POST …/regels` mag met het agent-token alleen met herkomst `lex` (anders 403
  `herkomst`) en niet naast een regel met dezelfde uitvoer die niet afgewezen of vervangen is (409 `uitvoer_heeft_regel`;
  `regel_store.maak(..., enige_uitvoer=True)`, onder het werkgebiedslot en in de transactie van het aanmaken, zodat twee
  runs tegelijk niet allebei een regel maken). Accorderen, heropenen, afwijzen, wissen en een drager beoordelen staan nooit in
  `TOEGESTAAN`.
- Tests: `tests/test_werkvoortgang.py`, de rechtentabel en `tests/poort/test_agent_toegang.py`.

## Werkgebiedtoets

`werkgebied_toets.py` (G5, plan methode-gaten fase 3 §5): `GET /v1/werkgebieden/{id}/toets`. Per aspect van de
kwaliteitsrubriek (skill `references/kwaliteit.md`, tien aspecten in `ASPECTEN`; `tests/poort/test_toets_rubriek.py` houdt
ze gelijk) een oordeel: `voldoende`, `tekort`, `niet_beoordeelbaar` of `niet_van_toepassing`, met een zin, de items
(`{label, punten, object: {soort, id, scenario_id?}}`) en informatie. **Afgeleid en niet opgeslagen**, en alleen uit
bestaande functies: een controle die ontbreekt, hoort in de store van het object, niet hier.

- **Grammatica en Interpretatie beoordeelt de jurist** (`DOOR_DE_JURIST`): altijd `niet_beoordeelbaar`, met wat de code
  ziet als items. Geen objecten is `niet_van_toepassing`; een onvolledige lezing maakt een voldoende `niet_beoordeelbaar`.
- **De bronnen**: de herleiding (`zonder_bron`, contextbronnen), de herbeoordelingen, de werkvoorraad
  (`werkgebied_werkvoorraad.eenheden`, met de markeringen per eenheid), de maat per bepaling
  (`annotatie_v2.sluitendheid_per_bepaling`: relaties in twee batches, de diagrammen in een thread), de open punten
  (`open_punt_store.lezing_zonder_grondslag`), het overzicht van de bronselectie, de controle en signalen van de scenario's,
  de begrippen (`begrip_store.waardebereik_onbekend`, de aandachtspunten) en de regels (poort, gaten, waarden buiten bereik).
- **Een concept-begrip is een tekort** onder Begrippen (hertest #2197): het item noemt wat de poort nog tegenhoudt; een
  vervangen begrip telt niet mee.
- **Minstens één voorbeeld** (V2): bij een concept noemt de poort het (sinds 15 dec 2026 een voorwaarde voor
  accorderen); een begrip dat eerder zonder voorbeeld geaccordeerd werd, krijgt het als eigen item. Een gevalideerd begrip
  (3a) staat in de informatie.
- **Geen cache**: de leesroute neemt `werkgebieden.lees_bron`, en een deel dat niet te lezen is (`_of_niets`) maakt zijn
  aspect `niet_beoordeelbaar` in plaats van de toets te laten falen.
- **Het rapport** (schema v4) heeft in de bijlage Verantwoording de paragraaf *Toets* (`Verantwoording.toets`,
  `toets_regels`); lukt de toets bij een export niet, dan zegt de paragraaf dat.
- Alleen lezen; niet in `agent_toegang.TOEGESTAAN`. Tests: `tests/test_werkgebied_toets.py`.

## Juridische scenario's

`scenarios.py`, `scenario_store.py`, `scenario_contracts.py` (G10b; `docs/architectuur/plan-methode-gaten.md` fase 2b).
De vorm komt uit de skill (`.claude/skills/wetsanalyse/references/juridisch-scenario.md`). Stijl C, het patroon van een
open punt.

- **Tabellen**: `scenarios` (inhoud als JSON, `nr`, `volgorde`, `status`, `besluit`) en `scenario_revisies` (volledige
  kopie per revisie, met het werkgebied). Beide in `WERKGEBIED_TABELLEN`.
- **De identiteit**: S01, S02 (`sid`, uit `nr`), nooit opnieuw uitgegeven, ook niet na wissen (`_hoogste_uitgegeven`
  leest de audit). Een stap heet S01.3 (`nr`, de plaats in de tijd) en houdt een eigen `id` (`st-…`): een stap met een
  bekend id blijft die stap, ook als er een stap tussen komt. Daarop hangt straks de koppeling stap ↔ deelvraag (2c).
- **De inhoud**: naam, `praktijkvoorbeeld_id` (G7), `happy` (hoogstens één per werkgebied, 409 `al_een_happy`),
  `variant_van` + `afwijking` (nooit van zichzelf en nooit in een kring, 422 `variant_van`: een kring is anders niet te
  wissen), `rechtssubject {rol, naam}` en de stappen: gebeurtenis in de term van de wet, moment,
  soort (handeling, gebeurtenis, tijdsverloop), rechtsfeit (markering en/of begrip), toestand ervoor en erna
  (rechtsbetrekkingen: een verwijzing naar een begrip of markering, of vrije tekst; `stand` leidt de api af:
  `geanalyseerd` of `nog_niet_geanalyseerd`), rechtsgevolgen (`effect` ontstaat, wijzigt of eindigt, met als
  grondslag een relatie `R…` van het type creëert, wijzigt of beëindigt: 422 `grondslag_type` bij een ander type),
  bronnen (een bronselectie of markering) en `buiten_werkgebied {reden}` (het object is de markering, de reden optioneel). Een rechtsgevolg is dus geen eigen element.
- **Verwijzingen bestaan** bij schrijven (422 `onbekend` met de lijst), en dragen bij lezen `bestaat`
  (`markering_bestaat`, `begrip_bestaat` bij het rechtsfeit): een markering kan later verdwijnen. Een vervangen of verworpen
  markering of relatie bestaat hier niet (`NIET_ACTUEEL`, `scenario_voorstel.actueel`/`geldt`): `bestaat: false`, geen
  bron in de controle en 422 bij schrijven; een begrip bestaat alleen als het in beeld is bij het werkgebied
  (`begrip_store.in_werkgebied`, review dec 2026, AW3). Een verwijzing naar een markering
  draagt ook `voorstel` (de lifecycle is nog `voorgesteld`): de stand blijft `geanalyseerd`, maar werkplek, Markdown en
  rapport noemen het voorbehoud *markering nog een voorstel* (fase 5c, bevinding 5). De client stuurt het niet terug.
- **Eén schrijfpad** (`_gewijzigd_in`): werkgebiedslot, scenarioslot, `verwachte_revisie` → 412, revisie +1, kopie en
  audit `scenario-*`. Een wijziging van de inhoud maakt een geaccordeerd scenario weer `concept`. Accorderen vraagt ten
  minste één stap (422 `geen_stappen`); heropenen zet het terug. De volgorde (`POST …/scenarios/volgorde`, alle ids) is
  geen inhoud: geen revisie, wel de audit `scenario-volgorde`. Wissen is echt wissen; een scenario met varianten pas
  als die los zijn (409 `heeft_varianten`).
- **Lex leest mee**: `GET /v1/werkgebieden/{id}` draagt `scenarios` (`samenvatting`: telling per status en hoogstens
  `MAX_SAMENVATTING` in het kort, het happy scenario eerst). Het agent-token schrijft alleen wat de intake
  nodig heeft (G10c, `agent_toegang.TOEGESTAAN`): een scenario maken met herkomst `lex` (een andere herkomst is 403
  `herkomst`, dus altijd een concept), een nieuwe revisie, en de deelvragen aan een stap hangen. Accorderen, heropenen,
  de volgorde en wissen blijven van de jurist. Een nieuwe revisie van een **geaccordeerd** scenario is daarom ook van de
  jurist: het agent-token krijgt daar 409 `geaccordeerd` (`scenario_store.wijzig(..., agent=True)`; review api, 8 dec 2026).
- Artefactsoorten: `scenario` (ref `werkgebied_id`, `scenario_id`) en `scenarios` (ref `werkgebied_id`), met versies.
- **Stap ↔ deelvraag** (G10d, plan methode-gaten fase 2c): de bestaande koppeltabel `werkgebied_deelvraag_koppelingen`
  met `soort = "stap"` en `doel_id = <stap-id>`; geen eigen mechanisme. Een stap telt zolang hij in een scenario van
  het werkgebied staat (`werkgebied_deelvragen._geldig`, uit `scenario_store.stappen_in`): een stap die uit zijn
  scenario verdween, of van een gewist scenario, valt bij het lezen weg, zoals een weggehaalde bron. Koppelen kan van
  twee kanten: `stappen` op `PATCH …/deelvragen/{id}` (de lijst vervangt; een scope-wijziging met werkgebiedrevisie, 422
  `stap_onbekend`) en `POST …/scenarios/{s}/stappen/{stap}/deelvragen {deelvragen}` (alleen actieve deelvragen, 422
  `deelvraag_onbekend`; 404 `stap_niet_gevonden`). Die laatste neemt het werkgebiedslot en schrijft de audit
  `scenario-stap-gekoppeld`, zonder revisie: de revisie en de status van het scenario veranderen niet (de regel van de
  volgorde). Een vervangen deelvraag geeft haar stappen aan de opvolger (`_vervang`). Bij lezen draagt elke stap
  `deelvragen` (actieve deelvragen, in hun volgorde).
- **De controle van 1e** (`scenario_controle.controle`, `GET …/scenarios/controle`): `deelvragen_zonder_stap` (actief,
  zonder geldige stap en zonder `buiten_scenario`; een deelvraag van de soort `begrippenkader` alleen als haar stap
  verdween, K5, met `stap_verdwenen`), `stappen_zonder_deelvraag` (zonder `buiten_werkgebied`) en
  `scenarios_zonder_happy`, plus `in_orde` en een telling. De werkplek, het rapport en later G5 lezen deze ene functie.
- **Het rapport**: hoofdstuk 5, *Juridische scenario's* (`werkgebied_rapport.scenarios_regels`, model `Scenario`), met
  per stap de deelvragen en aan het eind de lijst *Afbakening* (`Rapport.afbakening`, de controle van 1e).
- **De signalen van 3c** (G10e, `scenario_controle.signalen_in`, deterministisch): `begrip_zonder_stap` (een begrip in
  het werkgebied, niet vervangen, met een dragende passage van de klasse Rechtsbetrekking of Rechtsfeit, dat in geen stap
  van een scenario van het werkgebied voorkomt; een stap noemt het via het rechtsfeit, een toestand of een rechtsgevolg,
  direct of via een markering die het begrip draagt), `vervangen_begrip` (met de opvolger) en `rechtsfeit_zonder_bron`
  (een stap binnen het werkgebied met een rechtsfeit, zonder bronnen en zonder een markering die er nog is), plus
  `opnieuw_naspelen` (K4). Elk scenario draagt bij lezen `signalen: {open, besloten}`, ook in de lijst;
  `GET …/scenarios/{s}/signalen` geeft hetzelfde. *Hoort er niet in*: `POST …/signalen/besluiten {sleutel, reden}` (de reden optioneel; alleen
  een signaal dat er nu is en waarover je beslist, anders 422 `onbekend_signaal`), terugnemen met
  `DELETE …/signalen/besluiten?sleutel=`. Tabel `scenario_signaalbesluiten` op (scenario, sleutel); de sleutel is de soort
  plus het id van het begrip of de stap. Geen revisie van het scenario, wel de audit (`scenario-signaal-*`).
- **Naspelen** (4a, `scenario_naspelen.py`): tabel `scenario_naspelingen` (scenario, `scenario_revisie`, door, begonnen,
  afgerond, `oordelen` per stap-id, `begrippen`). `POST …/naspelingen` begint er een op de revisie van nu (201), of geeft
  de lopende op dezelfde inhoud (200); een scenario zonder stappen 422. `POST …/naspelingen/{n}/oordelen`
  met `{stap_id, oordeel: klopt|klopt_niet|onduidelijk, reden}` (de stap in de body: het pad blijft binnen de allowlist): de reden is optioneel, ook bij onduidelijk; `klopt_niet` maakt in dezelfde transactie
  een open punt (onderzoekspunt) aan de stap (`Aanhaking` soort `stap` met `scenario`, `open_punt_store.maak_in`), één per
  stap per naspeling. Afgerond zodra elke stap een oordeel heeft; klopte alles, dan legt `begrippen` de geaccordeerde
  begrippen van de stappen vast met hun revisie (V3; de status *gevalideerd* is G6, fase 3). Een naspeling hoort bij één
  revisie: verandert de **inhoud** daarna (accorderen telt niet), dan 409 `scenario_gewijzigd` op een oordeel en het
  signaal *opnieuw naspelen*. Elk scenario draagt `naspeling` (de laatste, kort, met `opnieuw_naspelen`). Loopt er een
  nieuwe naspeling op dezelfde inhoud als de laatste afgeronde, dan is `naspeling` de afgeronde met `lopend` (het id van
  de nieuwe) tot de nieuwe af is: opnieuw naspelen haalt een gevalideerd scenario niet terug naar Geaccordeerd
  (`laatste_in`, review dec 2026, AW5).
  `GET …/naspelen` geeft per stap de begrippen (via de verwijzingen, de markeringen van de stap en haar bronnen, en
  dragende passages binnen een bronselectie van de stap) en de regels (via hun dragers op diezelfde markeringen), elk met
  status. Een gewist scenario neemt naspelingen en besluiten mee (`wis_bij`); de open punten aan zijn stappen blijven.
- **De controles van M02 §3.6.1** staan in `controle` onder `onderbouwing` (`rechtsfeiten_zonder_bron`,
  `rechtsbetrekkingen_zonder_bron`, `rechtsfeiten_zonder_gevolg`, met een eigen `in_orde`); de `in_orde` bovenaan blijft
  die van 1e. Het rapport (v3) noemt per scenario de laatste naspeling en de open signalen, en de onderbouwing na de
  *Afbakening*.
- **Het stapvoorstel** (5b, `scenario_voorstel.py`, puur; `GET …/scenarios/{s}/voorstel`): per stap met een rechtsfeit
  geven de relaties creëert, wijzigt en beëindigt vanaf die markering de rechtsgevolgen (een voorstel van de keten met
  zijn stand), en de toestand na volgt uit de toestand ervoor (de eerste is leeg, ketent op het voorstel). Per stap
  `toen`, `voorstel`, `overnemen` (een ingevuld veld blijft, een leeg krijgt het voorstel), `verschillen` en `gaten`
  (`GATEN`, elk met een reden). Alleen lezen; schrijft niets in de annotatielaag. Overnemen is de gewone PATCH. De vorm
  is het contract voor 5c: zie de docstring van de module.
- Tests: `tests/test_scenarios.py`, `tests/test_scenario_naspelen.py`.

## Bronnen vinden met Lex

`bronnen_runs.py`, `bronnen_run_store.py`, `bronnen_run_contracts.py`; het ontwerp staat in PLAN
spoor D (*Bronnen vinden voor een werkgebied*, fase A). De methoden draaien in graph-qa; de api legt de
invoer vast, toetst en bewaart de kandidaten, en legt de besluiten vast.

- **De invoer is de selectie** (`invoer_van`): kern = bronselecties met rol *analyseren*, context = de
  rest, plus naam en analysevraag. Zonder kern én zonder analysevraag: 409 `geen_vertrekpunt`.
  **Idempotent op (werkgebied, invoer)** (`invoer_id`, een inhoudshash, mét het dossier); `laatste` meldt
  `verouderd` als de selectie, de analysevraag of het dossier intussen veranderde. graph-qa stuurt bij het
  starten de **`zoekversie`** mee (een hash van zijn zoekcode, `bronnen_run.ZOEKVERSIE`): die gaat in de invoer en
  dus in de identiteit van de run, zodat nieuwe zoekcode opnieuw zoekt, ook bij een gelijk werkgebied (anders bleef
  de uitkomst van de oude code staan, ook na *Verder onderzoeken*). `verouderd` telt de versie niet: het zegt alleen
  dat het werkgebied veranderde. De zoekdekking van de bronselectie meldt de versie van de laatste run. Een klare run wordt alleen
  hergebruikt als hij de nieuwste is (na A → B → A zoekt Lex opnieuw), en de uitkomst van een ingehaalde run
  wordt vastgelegd zonder de kandidaten te raken. Een run die `VERLOPEN` (5 min) stil was, telt als `mislukt`
  en mag opnieuw.
- **Wat telt, is de laatste klare run** (`basis_run_id`): een open voorstel dat die run niet vond, is
  `vervallen` (vlag in `GET …/kandidaten`) en staat niet in de bronselectie; een besluit (opgenomen,
  uitgesloten) vervalt nooit. Zo blijven na een dossierwijziging geen oude voorstellen hangen.
- **Eén kandidaat per bepaling**: sleutel (werkgebied, `kandidaat_id(bron_iri)`), over runs heen.
  Vinden meer methoden haar, dan groeit het bewijs (`methode`, `vanuit`, `detail`) en wint de sterkste
  rol (`kern` > `afhankelijkheid` > `aanverwant`). Wat bij `PUT …/uitkomst` al in de selectie staat,
  wordt geen kandidaat.
- **Het besluit hoort bij de kandidaat**: een latere run werkt bewijs, rol en `run_id` bij en laat de
  status staan. **Een uitgesloten kandidaat komt dus niet terug** (de acceptatie van L1). Uitsluiten
  mag met een reden (optioneel). Besluiten lopen alleen via de bronselectie per deelvraag
  (`POST …/bronselectie/{deelvraag}/kandidaten/{id}`; zonder deelvragen `analysevraag`, dan werkgebiedbreed);
  de werkgebiedbrede routes `…/kandidaten/{id}/{opnemen,later,uitsluiten,heropenen}` en de status `later` zijn
  weg (`reconcile_schema` maakt van een oude rij een voorstel). Uitsluiten en heropenen nemen het slot op het
  werkgebied maar dragen geen revisie: ze wijzigen de scope niet.
- **Opnemen** wijzigt de scope en draagt daarom `verwachte_revisie` (412). De api verifieert de bron
  zoals bij zelf opnemen en schrijft selectie én kandidaatstatus in één transactie
  (`werkgebied_store.voeg_bron_toe(..., binnen=…)`). Rol: *analyseren* bij een kernkandidaat, anders
  *context*, tenzij de analist kiest. Haalt de analist die selectie weer weg
  (`verwijder_bron`), dan wordt de kandidaat in dezelfde transactie weer `voorgesteld`.
- `GET …/kandidaten` geeft de laatste run en de kandidaten (sterkste rol eerst), met `vervallen` (niet
  gevonden door de laatste klare run) en `in_selectie` (intussen met de hand opgenomen); de werkplek leest
  het alleen (de bronverkenner). `…/uitkomst`, `…/loopt` en `…/mislukt` zijn voor
  graph-qa.
- Het artefact van een bronnenbeurt is `{soort: "bronnen", ref: {werkgebied_id, run_id}}`.
- Tests: `tests/test_bronnen_runs.py` (SQLite) en het slot in `tests/test_werkgebieden_postgres.py`.

## Deelvragen

`werkgebied_deelvragen.py`, routes in `werkgebieden.py`; open keuze 4 is besloten op **optioneel**: een
werkgebied zonder deelvragen werkt zoals altijd.

- **Tabellen** `werkgebied_deelvragen` (vraag, volgorde, `status` `actief` | `voorgesteld` | `afgewezen` |
  `vervangen`, `herkomst` `analist` | `lex`, reden, `vervangt`, soft delete) en `werkgebied_deelvraag_koppelingen` (een set per
  deelvraag, `soort` `bron` | `begrip` | `stap`, zonder foreign key; wat niet meer bestaat valt bij het lezen weg).
  `GET /v1/werkgebieden/{id}` draagt `deelvragen` (actief en voorgesteld, met hun geldige koppelingen).
- **Een actieve deelvraag hoort bij de scope**: toevoegen en weghalen (`POST …/deelvragen/samen`, de bewerkstand in
  één revisie) en wijzigen (`PATCH …/deelvragen/{id}`: tekst, volgorde, overnemen met `status: actief`, afwijzen met
  een optionele reden) lopen door `werkgebied_store._gewijzigd` (revisie, 412, audit `deelvraag-*`). Een gewijzigde tekst
  van een voorstel van Lex zet de herkomst op `lex_aangepast`; een reden bij overnemen of aanpassen blijft staan. Met
  `?vorm=deelvraag` geeft de PATCH `{revisie, deelvraag}` (de deelvraag in elke stand, ook afgewezen met haar reden)
  in plaats van het hele werkgebied. Elke deelvraag draagt `bron_rollen` (selectie-id → eigen rol, alleen waar die er is). Dezelfde vraag nog
  eens (genormaliseerd: hoofdletters, diakrieten, leestekens) geeft 409 `al_gesteld`. De bron- en begripkoppelingen
  zet geen client zelf: ze ontstaan bij het opnemen van een kandidaat (`koppel_bron_in`) en gaan mee bij een
  vervanging. Stappen wel (`stappen`, zie §*Juridische scenario's*).
- **Voorstellen van Lex** (`POST …/deelvragen/voorstellen {vragen, model}`, graph-qa): geen revisie, alleen
  het slot en een auditregel `deelvragen-voorgesteld`. Wat er al staat, is afgewezen of weggehaald, komt er
  niet bij (`overgeslagen` met de reden).
- **Een verbetering vervangt** (F3d). Met `vervangt: <id>` (herformuleren of splitsen door de deelvragen-agent)
  moet dat een actieve deelvraag zijn (anders 422 `vervangt_onbekend`); elk voorstel draagt de kolom.
  Overnemen (`status: actief`) zet de oude op `vervangen` (audit `deelvraag-vervangen`, alleen bij de eerste
  overname van een splitsing), kopieert haar geldige koppelingen naar de opvolger en zet die op haar plek,
  ná een eerder overgenomen deel (`_op_de_plek_van` nummert de actieve deelvragen opnieuw). Een vervangen
  deelvraag staat niet meer in de lijst, wijzigen geeft 409 `vervangen`, de status zet geen client (422),
  en Lex stelt haar tekst niet opnieuw voor. `koppel_bron_in` volgt een vervangen deelvraag naar haar
  actieve opvolger(s). `GET …/deelvragen/{id}` geeft één deelvraag in elke stand, met `opvolgers` en de open
  `voorstellen` die haar vervangen (het deelvraagpaneel van de werkplek).
- **Soort en onderwerp** (G17): kolommen `soort` (`direct` | `begrippenkader`, standaard `direct`) en `onderwerp`
  (≤ 100 tekens, witruimte genormaliseerd) op `werkgebied_deelvragen`, in de PATCH, in de bewerkstand (`nieuw` mag een
  tekst of `{vraag, soort, onderwerp}` zijn; `wijzigen` neemt ze mee als ze er staan), in het voorstel van Lex (een
  item van `vragen` mag hetzelfde object zijn) en bij het aanmaken van een werkgebied. `GET …/deelvragen/onderwerpen`
  geeft de onderwerpen die er al zijn met hun aantal. Het rapport groepeert hoofdstuk 4 op onderwerp als er een is.
  `buiten_scenario` (tekst) zegt waarom een deelvraag geen gebeurtenis nodig heeft (G10d, de controle van 1e).
- **Dekking** (`GET …/deelvragen/dekking`): per actieve deelvraag `met_bron` of `geen_bron`, met de gekoppelde
  bronnen; uit Postgres, zonder graaf. Daarnaast `stappen: {aantal, met_bron, per_stap: [{id, nr, gebeurtenis,
  met_bron}]}` (G10d, 1g): een stap heeft een bron als hij er zelf een draagt of de deelvraag er een heeft. Een begrip telt niet mee: begrippen horen bij het werkgebied, niet bij
  een deelvraag (spoor K, methode M04 H3). De werkplek toont per deelvraag de voortgang van de bronselectie.
- **De bronnenrun zoekt per deelvraag**: `bronnen_run_store.invoer_van` neemt de actieve deelvragen op (alleen
  met deelvragen een sleutel, zodat de `invoer_id` van een werkgebied zonder deelvragen gelijk blijft); met
  alleen deelvragen is er ook een vertrekpunt. Op dezelfde manier gaat het dossier mee als sleutel `dossier`
  (alleen de gevulde velden van aanleiding, context, doel, praktijkvoorbeeld en afbakening). Bewijs van de methode `deelvraag` draagt `deelvraag_id`;
  opnemen koppelt de nieuwe selectie in dezelfde transactie aan die deelvragen (`koppel_bron_in`).
- **De gebeurtenissen van een deelvraag** (2c-3): een deelvraag draagt `gebeurtenissen` (per geldige stap: `stap`,
  `nr`, `gebeurtenis`, `buiten_werkgebied`), en de invoer van de bronnenrun neemt per deelvraag de gebeurtenissen mee
  (`_gebeurtenissen`; zonder stap buiten het werkgebied, en alleen als er een is). Zo zoekt graph-qa per deelvraag
  vanuit haar gebeurtenissen, en is een nieuwe koppeling een nieuwe invoer.
- Tests: `tests/test_werkgebied_deelvragen.py`, `tests/test_scenario_bronselectie.py`.

## Bronselectie per deelvraag

`bronselectie.py`, `bronselectie_contracts.py`, routes in `bronnen_runs.py`; PLAN spoor J. Lex begeleidt
de bronselectie in het gesprek, maar de stand staat hier – niet in de gesprek-checkpointer –, zodat hij er
na herladen, in een ander gesprek en bij een collega ook is.

- **`?vorm=deelvraag`** (B-1) op `GET …/bronselectie` en op elk besluit, elke status en elk genoemd voorstel
  (`bronselectie.beperk`): alleen die deelvraag volledig, de andere met hun stand (`SLANK`). `GET …/kandidaten?deelvraag_id=`
  filtert met dezelfde regel als het overzicht (`kandidaat_ids`, 404 bij een onbekende deelvraag). De standaard blijft het
  hele overzicht, want de werkplek en graph-qa lezen dat. Een agent of MCP-client kiest de compacte vorm.
- **Het overzicht herhaalt het bewijs niet.** Per kandidaat staan `bewijs_soorten` en `zoekvragen`; het bewijs zelf staat
  in `GET …/kandidaten`. Per deelvraag herhaald was het de oorzaak van 760 KB, terwijl geen afnemer het hier las.
- **Zelf genoemd is een voorstel** (4 nov 2026): `POST …/bronselectie/{deelvraag}/voorstellen {bron_iri, rol: kern|
  afhankelijkheid, tekst}` (`bronselectie.noem`) zet een bepaling die de analist noemt als kandidaat bij die
  deelvraag, met bewijs `methode: genoemd` (`detail.deelvraag_id`, `tekst`, `door`), zodat ze in het paneel staat
  zoals de voorstellen van Lex en daar beslist wordt. Zo'n voorstel vervalt niet (`bronnen_run_store.vervallen` slaat
  het over), een volgende run voegt zijn bewijs toe zonder het genoemde te wissen (`_leg_kandidaten_vast`), en het
  blijft *voorgesteld* tot er een besluit is (ook na het fase-wisselen). Al opgenomen bij deze deelvraag of
  werkgebiedbreed uitgesloten: 409. `_hoort_bij` koppelt elk bewijs met `detail.deelvraag_id` aan die deelvraag.
- **Het zoekbereik staat op het werkgebied** (`regelingen: [{bwb_id, label}]`, 4 nov 2026): gekozen bij het
  samenstellen of aanvullen, in de invoer van de bronnenrun (`invoer_van`, alleen als het er is).
  `werkgebied_store.regelingen_van` is de ene plek die "de regelingen van het werkgebied" afleidt: eerst dit veld, dan
  de regelingen van de bronnen (peildatum/toestanden, thema-voorstel).
- **Voortgang per deelvraag** (`bronselectie_voortgang`, sleutel werkgebied + deelvraag): geen rij =
  `niet_gestart`, dan `in_behandeling`, `voorlopig_afgerond`, `beoordeeld`; plus `fase` (`kern`,
  `afhankelijkheden`, `afronden`) en `open_punten`. Dit is de stand van het werk; de deelvraagstatus
  (`actief`, `vervangen`) en de dekkingscheck (`gedekt`, `geen_bron`) staan los. Een werkgebied zonder
  actieve deelvragen heeft één eenheid, `analysevraag`; met deelvragen geeft die 409 `heeft_deelvragen`.
- **`POST …/bronselectie/{deelvraag}/status {actie}`**: `openen` (navigeren: start de deelvraag als dat nog
  niet gebeurd was, maakt haar de actieve – de laatst geopende in behandeling –, geen revisie), `fase`,
  `afronden`, `beoordelen`, `heropenen` (elk met `verwachte_revisie` van de rij → 412). Staat de rij al
  waar de actie heen wil, dan gebeurt er niets, ook geen revisietoets: een dubbele klik of een opnieuw
  afgespeelde actie is geen conflict. `beoordelen` gaat door een **poort** (409 `poort` met `redenen`): de vragen
  zijn doorlopen (fase `afronden`, of al afgerond) en er staat geen onderzoekspunt open. Niet gestart: 409
  `niet_gestart`.
- **Kiezen is het besluit; er is geen *later*.** Wie het kaartje beantwoordt, kiest: een voorstel dat toen niet
  aangevinkt werd, heeft bij het lezen de stand `niet_gekozen` – afgeleid uit de fase (kernvoorstellen zodra de
  deelvraag voorbij `kern` is, de rest bij `afronden`) en uit `bronselectie_voortgang.gezien`: de voorstellen die
  openstonden toen die fase sloot (`gezien_bij`, in `zet_status`). Wat een latere zoekopdracht vindt of tot kern maakt,
  blijft `voorgesteld` tot de volgende fase sluit (acceptatie 18 nov 2026); een rij met `gezien` NULL (van vóór die
  datum) houdt de regel van de fase alleen. De fase terugzetten (de vragen opnieuw
  doorlopen) maakt er weer een `voorgesteld` van. Een oud besluit *later* op `bron_kandidaten` telt als voorstel.
- **Een afronding staat op een scope**: `scope_stand` = hash van analysevraag, afbakening, de genormaliseerde
  deelvraagtekst en de kandidaat-ids in de lijst van die deelvraag. Een ander dossier heropent dus pas iets
  als de nieuwe zoekopdracht er iets anders door vindt. Wijkt die bij het lezen af, dan `opnieuw_bekijken: true` en `klaar: false`; er wordt niets
  gewist. Een verbeterde deelvraag (F3d) erft voortgang en besluiten (`erf_in`, vanuit
  `werkgebied_deelvragen._vervang`), met de oude stand – dus op *opnieuw bekijken*.
- **Besluiten per deelvraag** (`POST …/bronselectie/{deelvraag}/kandidaten/{id} {besluit}`):
  - `opnemen` koppelt de bepaling aan deze deelvraag met een eigen `rol` (`werkgebied_deelvraag_koppelingen.rol`;
    leeg = de rol van de selectie). Staat ze nog niet in het werkgebied, dan loopt het via
    `bronnen_run_store.opnemen` met `deelvraag_ids=[deze]`. Eén selectie, meer koppelingen: nooit een duplicaat.
    Scope, dus `verwachte_revisie` van het werkgebied; dezelfde koppeling nog eens geeft geen revisie;
    een optionele `reden` staat op de koppeling (per deelvraag) en, bij een nieuwe selectie, ook op de selectie. Er is
    **geen standaardreden** meer: wie besloot is `gekoppeld_door`/`toegevoegd_door`, wie voorstelde
    `werkgebied_bronselecties.voorgesteld_door` (`analist` bij bewijs `genoemd` of zelf toevoegen, anders `lex`). De
    kandidaat met stand `opgenomen` en de bron in het overzicht dragen `reden` en `besloten_door` van de koppeling, en
    het rapport toont "Opgenomen door X, voorgesteld door Lex / zelf genoemd" (WA TRM H1, 8 nov 2026);
    **per lid**: `bron_iri` kiest de kandidaat zelf of een lid of onderdeel eronder (`bronselectie.onder`; anders 422
    `niet_onder_kandidaat`), en de selectie komt op dat deel. Het pad van de IRI beslist, behalve als de vorm wisselt
    binnen één regeling: de Leidraad draagt een topdivisie als `…:artikel:9` en haar onderdelen als `…:id:…divisie9.5`.
    Dan beslist de bronboom (`voorouders_van`, de gecachete `graaf.lees_bron`), ook in het overzicht; kan de graaf het
    niet zeggen, dan het pad (Termijnen e2e, 20 nov 2026). Een lid onder een artikel dat bij deze deelvraag al staat
    is 409 `valt_onder`; een artikel over opgenomen leden heen mag. De kandidaat heet dan `opgenomen` met
    `opgenomen_delen`; loskoppelen en uitsluiten gaan over alles van de kandidaat bij die deelvraag, en een weggehaalde
    lid-selectie maakt de kandidaat weer een voorstel als er geen deel meer staat;
  - `loskoppelen` haalt alleen de koppeling weg (revisie);
  - `uitsluiten` (reden optioneel) schrijft `bron_kandidaat_deelvragen`; met `overal: true` gaat de
    uitsluiting naar `bron_kandidaten` en geldt ze bij elke deelvraag. `heropenen` wist het besluit hier, met
    `overal` ook het werkgebiedbrede. Geen revisie, wel het slot en een audit `bronselectie-*`;
  - een besluit start de deelvraag als dat nog niet gebeurd was.
- **`GET …/bronselectie?na=`**: per eenheid `nr`, stand, `revisie`, `opnieuw_bekijken`, `klaar`, `bronnen` (met
  rol hier), `kandidaten` met `stand` hier (`voorgesteld`, `niet_gekozen`, `uitgesloten`, `opgenomen`), `overal`,
  `elders_opgenomen` en `bewijs_soorten` (`verwijzing`, `definitie`, `structuur`, `tekst`, `gelijkenis`:
  een tekstuele overeenkomst is geen bewijs van noodzaak), `telling` en `beoordelen: {mag, redenen}`. Plus
  `actief`, `volgende` (deterministisch: de eerste niet-klare na `na`, anders vooraan verder), `alle_klaar`,
  `zonder_deelvraag` (open voorstellen die bij geen deelvraag horen – niet stil weg) en `zoekdekking` uit de
  laatste run (`gezocht`, `volledig`, `onvolledig` per methode, `verouderd`, `reden`).
- **Welke kandidaat hoort bij een deelvraag** is deterministisch: bewijs `deelvraag` met haar id (of dat van
  een voorganger), een besluit hier, opgenomen hier, of een bewijs `vanuit` een bron die hier opgenomen is
  (een afhankelijkheid).
- Tests: `tests/test_bronselectie.py`.

## Delegaties

`delegaties.py`, `delegatie_store.py`, `delegatie_contracts.py`; het ontwerp is ADR-016 §A5, dat de regie van ADR-012
veralgemeent. graph-qa zet werk uit in deelgesprekken; de api houdt het object bij en de deelgesprekken
(`gesprekken.ouder_id`, `delegatie_id`, `profiel`, §*Gesprekken*). Stijl C: de store gooit de fouten.

- **Twee soorten.** `regie`: de regisseur verdeelt het werk in een werkgebied per deelvraag (`opdracht` `bronnen` of
  `annoteren`, werkgebied verplicht). `subagent`: de centrale agent zet één subagent aan het werk (`opdracht`
  `subagent`), ook in een los gesprek (`werkgebied_id` leeg). Het werkgebied is altijd dat van het gesprek (409
  `ander_werkgebied`); een soort met een opdracht die er niet bij hoort is 422.
- **Eén lopende delegatie per gebruiker, en één regie per werkgebied** (partiële unieke indexen op `status = 'loopt'`,
  dus race-vrij tussen replica's). Een subagent houdt het werkgebied niet bezet. Een tweede start geeft 409
  `delegatie_loopt_al` met `delegatie_id` en `werkgebied_id` van wie het slot heeft.
- **Een delegatie zonder hartslag telt als mislukt.** graph-qa stuurt `PATCH {status: "loopt"}` als teken van leven; na
  `VERWEESD_NA` (3 min) zonder leest ze als `mislukt`, en een nieuwe start legt haar eerst zo vast (`uitkomst:
  {reden: "verweesd"}`), anders blokkeert een omgevallen replica de gebruiker of het werkgebied.
- **Afronden is eenmalig**: een eindstand (`klaar`, `gestopt`, `mislukt`) met de `uitkomst`; dezelfde nog eens is
  idempotent, een andere 409 `delegatie_afgerond`. Alleen de eigenaar wijzigt (anders 404).
- **Wachten** (ADR-016 §A4, §A5): `wacht` is een delegatie waarin niets draait – een subagent stelde een vraag aan de
  jurist, of meer subagents wachten op de bevestiging (`DelegatieStart.status: "wacht"`, niet voor een regie). Ze houdt
  geen slot vast en verweest niet. De overgangen: `loopt → wacht`, `wacht → wacht` (de vragen of antwoorden in
  `uitkomst`), `wacht → loopt` (hervatten, met hetzelfde slot als een start: 409 `delegatie_loopt_al`) en beide naar een
  eindstand.
- **`later_gewijzigd`**: de jurist vroeg in een deelgesprek zelf door. Een wijziging zonder `status` zet alleen die vlag,
  ook op een afgeronde delegatie.
- **Lezen**: `GET /v1/delegaties?werkgebied_id=` (gedeeld, zoals het werkgebied) of `?gesprek_id=` (alleen de eigen);
  precies één van beide, anders 422.
- De api voert niets uit: het plan is wat de jurist bevestigde of wat de centrale agent opdroeg, bewaard als JSON.
  Besluiten over bronnen en markeringen lopen via hun eigen routes, door de jurist.
- De oude tabel `regies` en de kolom `gesprekken.regie_id` staan nog in een bestaande database (er wordt niets gedropt,
  §*Schema*); de code kent ze niet meer.
- Tests: `tests/test_delegaties.py`.

## De werkplaats

`werkplaats.py`, `werkplaats_store.py`, de beheerroutes in `routers/admin.py`; het ontwerp is ADR-016 deel B (stap B1-1 en B1-2).
Achter `WERKPLAATS` (default uit, alleen acceptatie, met een poort-guard): zonder de vlag geven alle routes 404, behalve
`GET /v1/werkplaats/stand` (`{aan: false}`).

- **Eén levenscyclus voor elke soort.** Tabellen `werkplaats_onderdelen`, `werkplaats_versies`, `werkplaats_audit` en de
  ene rij `werkplaats_beleid`; geen tabel per soort. Wat een soort is (naamvorm, toets, het lege begin) staat in
  `bronmodel.werkplaats.REGISTER`; een nieuwe soort is een regel daar. `mcp` staat in `SOORTEN` maar is gesloten (422).
- **Een versie is een volledige snapshot** (`bestanden`: pad → tekst) met `bronmodel.werkplaats.hash_van`. De tabel
  groeit alleen aan: geen UPDATE of DELETE op een versie. Dezelfde inhoud als de laatste versie geeft die versie terug;
  `na_versie` wijkt af van de laatste → 409; het unieke `(onderdeel_id, nummer)` vangt de race.
- **Poort 1 draait bij elke opslag** (`bronmodel.werkplaats.toets`, dezelfde validatoren als de generator in graph-qa).
  De uitkomst staat bij de versie (`geldig`, `bevindingen`). **Een ongeldige versie wordt bewaard**; alleen
  `werkplaats_store.bruikbaar` (geldig, onderdeel niet ingetrokken) mag naar de proef of een PR. Vraag het daar, niet
  met een eigen regel.
- **Wat nooit bewaard wordt** (`bronmodel.werkplaats.weiger`, 422): een pad dat geen pad is, een snapshot boven de grens,
  een onbekende of gesloten soort, een ongeldige naam. Plus hoogstens `MAX_VERSIES` per onderdeel en `MAX_ONDERDELEN`
  per gebruiker (409).
- **Een onderdeel heeft een eigenaar**; de naam is uniek per soort en eigenaar zolang het niet is ingetrokken (in de
  transactie bewaakt). `zelfde_naam` op het onderdeel telt de concepten van anderen met dezelfde soort en naam.
- **De stand wordt afgeleid**: `concept`, `actief` of `ingetrokken`. Er komt geen kolom `status`; *voorgesteld* komt
  er in een latere stap bij, ook afgeleid.
- **Wat er in het image zit, meldt graph-qa** (`PUT /v1/werkplaats/image`, tabel `werkplaats_image`: één rij). De api
  roept graph-qa nergens aan, dus graph-qa stuurt bij het starten zijn bronpakket: per skill en per agentprofiel de
  bestanden en de hash, met de hash van het hele pakket (`bronmodel.werkplaats.pakkethash`) en de commit.
  - **Idempotent op de pakkethash.** Kent de api hem, dan schrijft hij niets. Stuurde graph-qa alleen de hash en kent
    de api hem niet, dan is het antwoord `bekend: false` en volgt het hele pakket. Het schrijven is één upsert op rij 1:
    twee replica's die tegelijk melden, botsen niet. Een melding moet met zichzelf kloppen (`_toets_pakket`: elke hash
    is die van de bestanden, de pakkethash die over alle hashes), anders 422.
  - **Alleen graph-qa** (`AGENT_CLIENT`, anders 403), en het is de enige route van de werkplaats in
    `agent_toegang.TOEGESTAAN`: het agent-token maakt, leest of wijzigt geen concept.
  - **De stand volgt uit de hashes, bij het lezen** (`_stand`): `actief_versie` (de nieuwste versie met de hash van het
    image; `stand` is `actief` als dat de laatste is), `in_image`, `basis_verouderd` (de basis van het concept is niet
    meer wat er draait en het concept zelf ook niet: master veranderde) en per versie `actief`. **Kent de api het image
    niet, dan zijn ze `None`** (`image_bekend: false`): onbekend is nooit "niet actief". Lees `None` niet als nee.
  - Een image dat ouder is dan master maakt een versie dus niet actief: dat wordt ze pas als graph-qa met het nieuwe
    image start en zich meldt. `GET /stand` toont `image: {bekend, pakket_hash, revisie, gemeld_op, onderdelen}`,
    zodat te zien is van wanneer de stand is.
- **Bewerken** (`POST /onderdelen` met `uit_image: true`): versie 1 is de versie uit het image, met haar hash als
  `basis_hash`. 409 `image_onbekend` zolang graph-qa zich niet meldde, 404 `niet_in_image`.
- **Een concept dat achterloopt** (B2-4). `GET /v1/werkplaats/image/onderdelen/{soort}/{naam}` geeft de versie die nu
  draait met haar bestanden (alleen lezen, voor elke ingelogde gebruiker, achter de vlag; niet voor het agent-token), om
  te vergelijken. Een volgende versie mag `basis_hash` meesturen: de gebruiker heeft verwerkt wat er draait. Alleen de
  hash die nu in het image zit telt (anders 409 `basis_niet_actueel`); de versie wordt dan ook bewaard als de bestanden
  gelijk bleven, en volgende versies erven die basis. Er wordt nergens samengevoegd.
- **Een skill toetst ook tegen de andere skills in het image** (`_andere_skills` → `wp.toets(andere=)`): een sectie-id
  en een broncode zijn van één skill. Het concept vervangt zijn eigen versie. Zonder image toetst een skill alleen op
  zichzelf.
- **Rechten (§B4).** Lezen: de eigenaar, iedereen bij een gedeeld onderdeel, een beheerder met 2FA alles; anders 404.
  Wijzigen en intrekken: alleen de eigenaar (403). Maken: een analist alleen als het beleid dat toestaat (default aan).
  Delen, andermans concept intrekken en het beleid: `/v1/admin/werkplaats/*`, achter het admin-token én
  `beheerder_met_2fa`. Een beheerder zonder 2FA werkt als analist.
- **De audit en de logregels dragen geen inhoud en geen naam van een concept**: het onderdeel-id, het versienummer, de
  hash en wie. Een concept kan tekst bevatten die niet openbaar mag worden.
- **Stijl C**: de store gooit de HTTP-fouten (`{melding, bevindingen?}`), de router toetst alleen wie het vraagt.
- Nog niet: de proef (B3), promotie (B4). Een account
  verwijderen laat zijn concepten staan; een beheerder kan ze intrekken.
- Tests: `tests/test_werkplaats.py`, `tests/test_werkplaats_image.py` (ook met het echte bronpakket van graph-qa).

## Eigen documenten

`documenten.py`, `documenten_store.py`, `documenten_extractie.py`; het ontwerp is ADR-019 (fase 1, de api). Stijl C.
Achter `DOCUMENTEN` (default uit, alleen acceptatie, met een poort-guard en `tests/poort/test_documenten_vlag.py`): zonder
de vlag geven alle routes 404 en draait de bewaartaak niet, behalve `GET /v1/documenten/stand` (`{aan: false}`).

- **Privé, of gedeeld in een werkgebied** (K3, plan fase 5, 5e). Lezen loopt via `_leesbaar`: een eigen document, of een
  document met scope `werkgebied` (`documenten.werkgebied_id`). Het privédocument van een ander is een **404**, nooit een
  403 (D9). Zoeken zonder `document` ziet alleen de eigen documenten met status `klaar`, met `document` ook de gedeelde
  die genoemd zijn. Het agent-token mag alleen lezen (`agent_toegang.TOEGESTAAN`, fase 2): de bijlagen van een
  gesprek (`GET /v1/documenten?gesprek_id=&met_werkgebied=true`), de pagina's en zoeken, met de `X-User-Id` van de beurt;
  dus ook voor graph-qa is het privédocument van een ander een 404. De api toetst niet of een document bij het gesprek
  hoort: dat doet graph-qa.
- **Zoeken: eerst EN, dan de OF-terugval** (`zoek`, plan fase 5, 5b). De EN is `websearch_to_tsquery` (`dutch` ||
  `simple`). Zijn dat minder dan `limiet` treffers, dan vult een OF-vraag aan: de `dutch`-termen met `|` (zonder
  stopwoorden, anders vindt "de" elke chunk), gerangschikt op het aantal termen in de chunk en dan `ts_rank_cd`. Een
  frase blijft een frase, een uitsluiting (`-woord`) geldt ook in de aanvulling. Elke treffer draagt `alle_termen`; een
  vraag zonder antwoord geeft dus wel treffers, met `alle_termen: false`. Bij een gelijk aantal termen gaat de zeldzaamste
  voor (`gewicht`: de som van de `idf` van de gevonden termen, 5g), met `N` en `df` alleen binnen het zoekbereik
  (`_idf_gewichten`; nooit over de documenten van een ander), en pas daarna `ts_rank_cd`. `_zoek_python` (SQLite) volgt dezelfde regel
  met een korte stopwoordenlijst. Meten: `scripts/meet_documenten_zoeken.py` op Postgres (eigen documenten en een
  kennisbank in het klein, `scripts/documenten_zoeken_kennisbank/`).
- **Titel en kop in de index** (plan fase 5, 5g; D5). Een chunk draagt `kop`: bij een document met blokken het laatste
  blok met soort `kop` ervóór (`koppen`), bij een PDF None. De `tsv` is de tekst met gewicht A, de kop B en de titel C
  (`_vul_fulltext`, ná de titel uit de metadata); de tekst van een treffer blijft de paginatekst, en `zoek` geeft `kop`
  terug. `_zoek_python` telt kop en titel mee met 0,4 en 0,2. `documenten.index_versie` zegt welke index een document
  heeft; `INDEX_VERSIE` omhoog laat de bewaartaak (`lus` → `herindexeer`, `skip_locked`) de bestaande documenten opnieuw
  indexeren, zonder nieuwe extractie. Wijzig je wat in de index gaat, verhoog dan `INDEX_VERSIE`.
- **Delen in een werkgebied** (plan fase 5, 5e; besluiten F3 en F5 van 3 dec 2026). Een werkgebied heeft geen ledenlijst,
  dus een gedeeld document leest **iedere gebruiker** (F5). De werkplek zegt dat bij het delen ("iedere gebruiker van Lex
  kan dit document lezen"); de api vraagt geen bevestiging.
  - `PUT /v1/documenten/{id}/werkgebied {werkgebied_id}` (`deel`) en `DELETE …/werkgebied` (`maak_prive`), of meteen bij
    het uploaden met `?werkgebied_id=` (een onbekend werkgebied is een 404 vóór er iets bewaard is). Een document hoort bij
    één werkgebied: een ander is 409 `al_gedeeld`; hetzelfde nog eens is gelijk.
  - **Wie mag wat**: delen, privé maken en verwijderen alleen wie uploadde (`_eigen`; een lezer krijgt 403
    `niet_eigenaar`), of de beheerder (verwijderen, met een reden als hij die geeft). Koppelen en ontkoppelen doet iedereen die het document
    leest, alleen aan een **eigen** gesprek (`_eigen_gesprek`, anders 404). Het maximum per gesprek telt onder het slot van
    wie koppelt: het gesprek is van hem.
  - **Gesprekken van een ander zie je niet**: `gesprekken` op een document noemt alleen die van de vrager
    (`_gesprekken_van(…, gebruiker)`); de beheerder ziet ze allemaal als metadata.
  - **De lijsten**: `GET /v1/documenten?werkgebied_id=` geeft de gedeelde documenten van dat werkgebied (iedereen; met
    `met_verwijderd` ook de grafstenen); `?gesprek_id=&met_werkgebied=true` de gekoppelde én de gedeelde van het
    werkgebied van dat (eigen) gesprek, gekoppeld eerst. Beide tegelijk: 422. Het gesprek van een ander is een 404
    (`_eigen_gesprek`, AD11). Uploaden met `werkgebied_id` bewaart en deelt in één transactie (`ontvang(…,
    werkgebied_id=)`): lukt delen niet, dan blijft er geen privédocument achter.
  - **Privé maken** (`_naar_prive`) haalt het document uit de gesprekken van anderen (wat Lex er toen uit las, blijft
    staan: dat las hij terecht). Een **gewist werkgebied** maakt elk gedeeld document weer privé
    (`los_van_werkgebied`, vanuit `werkgebied_store.wis`): het document is van wie het uploadde. Vóór `wis` de
    gesprekken loskoppelt, legt de audit (`werkgebied-weg`, `WERKGEBIED_WEG`) bij elk document dat er ooit gedeeld was
    de gesprekken van het werkgebied vast, zodat een later verwijderen ze nog opschoont (AD1).
    `documenten` staat daarom niet in `WERKGEBIED_TABELLEN`.
  - **De audit** noemt het werkgebied in `details.werkgebied_id` bij `gedeeld`, `prive`, `gekoppeld`, `ontkoppeld` en
    `verwijderd`, met als actor wie het deed en als eigenaar wie uploadde.
  - **Bewaren en opschonen**: de bewaartermijn schuift op bij gebruik door wie dan ook (`_gebruikt` is per document).
    Verwijderen schoont naast de gekoppelde gesprekken ook **elk gesprek in een werkgebied waarin het gedeeld was** (uit de
    audit `gedeeld`), van iedereen: Lex las het daar zonder koppeling; is het werkgebied gewist, dan uit de audit
    `werkgebied-weg`. Een grafsteen houdt zijn `werkgebied_id`.
  - **Het rapport** (besluit F3): de bijlage *Eigen documenten* van het werkgebiedrapport (ADR-009) noemt elk document
    dat in het werkgebied gedeeld is (ook een grafsteen) met bestandsnaam, `sha256`, uploaddatum en wie het deelde, en per
    citaat de vindplaats `doc:<id>:p<n>` (`rapport_documenten`). De citaten komen uit de antwoorden van Lex in de
    gesprekken van het werkgebied (`citaten_in`): een citaat tussen aanhalingstekens van minstens `MIN_CITAATWOORDEN`
    woorden, in een alinea met de vindplaats, dat letterlijk (op witruimte na) op die pagina staat. Wat niet op de pagina
    staat, komt er nooit in; nooit tussen de wettekst. Na verwijderen de grafsteen ("Bron verwijderd op …"), zonder
    citaten.
  - Tests: `tests/test_documenten_delen.py`, `tests/test_documenten_rapport.py` en de fulltext in
    `tests/test_documenten_postgres.py`.
- **De kennisbank** (plan fase 5, 5f; spoor E herschreven op ADR-019, besluit F4 van 3 dec 2026). `kennisbank.py`. Een
  stuk is een document met scope `platform` (`documenten_store.PLATFORM`): dezelfde controle, extractie, fulltext en
  routes om te lezen. Geen eigen tabellen, geen eigen tools.
  - **De beheerder uploadt, iedereen leest** (E-D6). `POST /v1/admin/kennisbank?bestandsnaam=&versie=&datum=&soort=`
    (`geldig_tot`, `titel` en `vervangt` optioneel), `PATCH /v1/admin/kennisbank/{id}` (titel, versie, datum,
    `geldig_tot`, `wis_geldig_tot`, soort) en `POST …/{id}/intrekken {reden}`, met het admin-token en een beheerder met
    2FA, die in de audit staat (`rol: beheerder`). Lezen: `GET /v1/kennisbank` (de geldende stukken) en de gewone routes
    `/v1/documenten/{id}/…`; `_leesbaar` laat elke scope in `VOOR_IEDEREEN` door. De eigenaar is `KENNISBANK`
    (`@kennisbank`, geen geldige userid): langs de eigen routes wijzigt of verwijdert niemand een stuk (403 `kennisbank`,
    in `_eigen`), en het staat in niemands *Mijn documenten*. Koppelen aan een eigen gesprek mag wel.
  - **Versie, datum, geldigheid en soort** (E-D8) zijn kolommen op `documenten` (`versie`, `datum`, `geldig_tot`,
    `soort`, `vervangt`, `geupload_door`, `ingetrokken_*`, `intrekreden`), samen als `kennisbank` in de metadata
    (`kennisbank_velden`) en, behalve het intrekken, op een zoektreffer. Een datum is een ISO-string.
  - **Een nieuwe versie** (`vervangt`, alleen van een geldend stuk: anders 409 `niet_geldend`) trekt de vorige in zodra ze
    `klaar` is, in de transactie van `_leg_vast` (`_vervang_versie`, reden "nieuwe versie", `vervangen_door` in de audit).
    Er is hoogstens één nieuwe versie per stuk onderweg: de upload toetst onder het slot van de kennisbank
    (`toets_vervangt`, 409 `al_vervangen`), en geldt de vorige bij het vastleggen niet meer, dan weigert de verwerking
    de nieuwe (`vervangt_niet_geldend`), zodat er nooit twee versies naast elkaar gelden (AD7).
  - **De lijst** (`GET /v1/kennisbank`) noemt alleen wat geldt of nog verwerkt wordt (`ACTIEF`); een geweigerde upload
    staat alleen in de lijst van de beheerder (AD14). Een nieuwe titel vult de fulltext opnieuw (`_vul_fulltext`, AD10).
    Een geweigerde upload noemt in de audit de beheerder als actor (`weiger_vooraf(…, actor=, rol=)`, AD13).
  - **Intrekken is niet wissen**: status `ingetrokken` (`INGETROKKEN`). De pagina's, het origineel en het beeld blijven te
    lezen (`_klaar`), voor een oud citaat; zoeken met `kennisbank` en `GET /v1/kennisbank` laten het weg, koppelen kan niet
    (409). Hetzelfde bestand opnieuw is 409 `ingetrokken`. Echt verwijderen blijft de beheerroute, met een optionele reden; het
    opschonen neemt dan ook elk gesprek mee waarvan een bericht `doc:<id>` noemt (`_schoon_gesprekken`).
  - **Geen bewaartermijn**: `ruim_op` en `_gebruikt` slaan de scope over, en de metadata zegt `verloopt_op: null`.
  - **Een eigen limiet** (`max_kennisbank`, `max_mb_kennisbank` in `BELEID`, ingetrokken versies tellen mee:
    `_limietfout`). Het origineel staat in Postgres (K5); bij die grens verhuist het naar Blob Storage.
  - **Zoeken** (`zoek(…, kennisbank=True)`, route `?kennisbank=true`): alleen geldende stukken (`status = 'klaar'`). Op id
    (`document`) ook een stuk uit de kennisbank. Het bereik is één object (`Zoekbereik`) voor Postgres en SQLite.
  - **Het begin van de gelding en de peildatum** (ADR-020 §7, F6): `geldig_vanaf` (leeg = onbekend, R3; `datum` is geen
    terugval) vult de beoordelaar in. Met `peildatum` (`?kennisbank=true&peildatum=`, `GET /v1/kennisbank?peildatum=`)
    telt ook een ingetrokken versie die toen gold (`toen_geldig`, in SQL `_TOEN_GELDIG`), en draagt elk stuk
    `op_peildatum` (`met_peildatum`, uit `bronmodel.rang.geldigheid`). Een stuk dat toen niet gold, komt terug met dat
    label; filteren doet de api alleen op ingetrokken versies die toen niet meer golden.
  - Tests: `tests/test_kennisbank.py` en de fulltext in `tests/test_documenten_postgres.py`.
- **De wetsverwijzingen** (plan kennis-retrieval X1a, KR2; `document_verwijzingen.py`). Na het verwerken herkent de api,
  in elke scope en zonder model, welke artikelen en regelingen de tekst noemt (`bronmodel.wetsverwijzingen`: de vormen van
  de importer en van graph-qa, de namen uit de graaf). Per verwijzing een rij in `document_verwijzingen`, bij de chunk
  waarin ze begint (`chunk_start`; een kop- of voetregel buiten de chunks telt niet), met de bronnode (`bron_iri`, uit
  `bronmodel.vindplaats`) en een status: `in_graaf`, `buiten_graaf`, `vervallen` (KR4: melden), `onbekend` of `afgeleid`
  (alleen de titel of de kop noemt de regeling, en de graaf kent het artikel). Het is *noemt*, nooit *werkt uit* (KR3).
  Zonder graaf komt er niets en blijft `documenten.verwijzingen_versie` 0; de bewaartaak probeert het opnieuw
  (`herken_open`), ook na een hogere `VERSIE`. Een fout weigert het document niet. Verwijderen neemt de rijen mee
  (`_wis_inhoud`). Lex leest ze sinds X1b: `noemt` op een zoektreffer en `GET /v1/documenten/noemt` (graph-qa
  `agent/tools/document_tools.py`). Meting: `scripts/meet_wetsverwijzingen.py`, set
  `scripts/wetsverwijzingen_set.json`.
- **Tabellen**: `documenten` (metadata en status), `document_bestanden` (het origineel als `bytea`, apart zodat het lezen
  van pagina's de bytes niet meeneemt; K5), `document_paginas` (de canonieke tekst per pagina met `teksthash` uit
  `bronmodel.tekst_hash` en een `masker`), `document_chunks` (alleen spans in de paginatekst, met `tsv` op Postgres),
  `document_gebruik` (document ↔ gesprek), `document_audit` (append-only) en de ene rij `documenten_beleid`.
- **Uploaden is de kale body** (`POST /v1/documenten?bestandsnaam=&titel=`, `Content-Type: application/pdf`). Vóór er
  een document is: grootte (Content-Length en tijdens het lezen; 413), type op inhoud (`soort_fout`: extensie, mimetype
  én `%PDF-`; 415) en de limieten per gebruiker (409 `limiet_aantal`/`limiet_omvang`, onder een advisory lock per
  eigenaar). Zo'n weigering staat in de audit zonder document-id, in een eigen transactie (`weiger_vooraf`). Een dubbel
  (`sha256` van dezelfde eigenaar, status actief; unieke partiële index) geeft het bestaande document met
  `bestond: true` (200). Een nieuw document: 202, status `ontvangen`.
- **De verwerking** (`verwerk`, een `BackgroundTask` na het antwoord): `ontvangen → controle → verwerken → klaar |
  geweigerd`, elke stap een conditionele UPDATE (een intussen verwijderd document verwerkt niemand meer). De extractie
  draait als **eigen proces** (`_extraheer_in_proces`: `python -I documenten_extractie.py`, bytes op stdin, JSON op
  stdout, tijdgrens `DOCUMENTEN_EXTRACTIE_TIMEOUT`; het script zet zelf een geheugen- en CPU-grens). Extractie en render
  lopen in een eigen pool van `MAX_PROCESSEN` (1) per api-proces (`_in_proces`), niet in de standaard-executor: elk
  proces mag 512 MiB, een uvicorn-worker heeft 1 GiB, en de andere routes houden hun threads (AD2). Het rekenwerk erna
  (masker, chunks, hashes, beeldstand in `_vastlegging`; de verwijzingen; het opschonen van berichten; de citaten van het
  rapport) draait via `asyncio.to_thread`, niet op de event loop (AD3). Het script importeert
  niets uit `app`. Geweigerd wordt een versleutelde PDF (ook met alleen een eigenaarswachtwoord), een kapotte, een te
  trage, een met meer dan `max_paginas` pagina's, en een scan (minder dan de helft van de pagina's heeft tekst; geen OCR).
  Een geweigerd document houdt geen inhoud.
- **Tekst en Markdown in blokken** (plan fase 4, 4c): `.txt`, `.md` en `.markdown` naast `.pdf` (`SOORTEN`; type op
  inhoud: geldige UTF-8 zonder NUL, geen PDF of zip, een mimetype dat niet tegenspreekt). `documenten.eenheid` is `blok`;
  de blokken staan in `document_paginas` met hun `soort`, zonder masker en zonder afbeeldingen. De bloklezer draait in het
  eigen proces (`documenten_extractie`, stand `tekst <soort>`, `TEKSTVERSIE`); Markdown wordt platte tekst (nadruk en
  backticks weg, een link als "tekst (url)"). Zoeken geeft `doc:<id>:b<n>`; een blokdocument heeft geen paginabeeld (404),
  en het bestand houdt zijn eigen mimetype. **DOCX** (4c-2, python-docx) ook in blokken: een alinea, een kop (stijl
  kop/titel), een lijstitem (nummering of lijststijl), een tabel als één blok (`a | b` per rij). Vóór het lezen toetst
  `documenten_extractie.zip_fout` de zip (aantal delen, uitgepakte grootte, verhouding per deel: zipbom), het hoofddeel en
  elke `DOCTYPE`/`ENTITY` in een XML-deel (XXE); python-docx parseert bovendien met `resolve_entities=False`.
  `tests/test_documenten_tekst.py`.
- **De virusscan** (K6, plan fase 4, 4b; `app/virusscan.py`): vóór de extractie gaan de bytes met het INSTREAM-protocol
  naar clamd op `CLAMAV_ADRES` (`host:poort`, de interne app `<appName>-clamav`; tijdgrens `CLAMAV_TIMEOUT`). Fail-closed:
  alleen `schoon` gaat door, de rest weigert (`SCANREDEN`: `malware`, `scan_te_groot`, `scan_onbereikbaar`,
  `scan_mislukt`), en de uitslag staat in `documenten.virusscan`. Zonder adres: `overgeslagen`. De signatuur staat in de
  logregel `document_malware`, nooit inhoud. Tests met een nep-clamd: `tests/test_virusscan.py`.
- **De paginatekst is canoniek.** Alleen `documenten_extractie.normaliseer` bewerkt haar (regeleinden, NUL, losse
  surrogaten, NFC); verander je dat, verhoog dan `VERSIE`, want die staat bij elk document. Kop- en voetregels worden
  gemaskeerd (`masker`), niet weggeknipt: offsets in codepoints blijven kloppen. Chunks (`chunks`, ±1600 tekens, op een
  alinea- of regelgrens) liggen buiten het masker en dragen geen eigen tekst.
- **Afbeeldingen worden gesignaleerd, niet gelezen** (2 dec 2026): de extractie geeft per pagina de afbeeldingen met vak en
  pixelmaat (`_beelden`; een logo telt niet), de store bewaart ze per pagina (`document_paginas.beelden`) en per document
  de pagina's met een afbeelding en die alleen beeld zijn (`documenten.beelden`, `beeldstand`, `alleen_beeld`: minstens
  `ALLEEN_BEELD_DEKKING` beeld en buiten het masker minder dan `MAX_TEKENS_BIJ_BEELD` tekens). `null` = onbekend (een
  document van vóór `pypdfium2-2`). De pagina's-route geeft per pagina `beelden` en `alleen_beeld`. De scantoets
  verandert er niet door.
- **Verwijderen schoont de gesprekken op** (D8.2, plan fase 4, 4a): `_verwijder_in` schoont in dezelfde transactie de
  bewaarde berichten (`gesprek_berichten`) van elk gesprek waarin het document ooit hing (`document_gebruik` plus elk
  `gekoppeld` in de audit): een bron van het document wordt een grafsteen, de signalen van de controle vervallen, en elke
  alinea over het document wordt `[passage uit een verwijderd document]` (`schoon_bericht`, met de gedeelde regel
  `bronmodel.document_opschonen`). Per gesprek komt er een opdracht in `document_opschoning`; graph-qa haalt die op en
  meldt ze af via `/v1/opschoning/documenten` (een eigen domein zonder gebruiker, alleen de client graph-qa), want de api
  kent graph-qa niet. De audit `verwijderd` telt `opgeschoond`, en `opgeschoond` per opdracht, zonder inhoud.
- **Het paginabeeld** (`GET /v1/documenten/{id}/paginas/{n}/beeld`, ADR-019 fase 6): `paginabeeld` rendert één pagina
  als PNG in een eigen proces (`documenten_extractie` met `beeld <pagina> <max_px>`, exitcode 2 bij een fout), de
  langste zijde `MAX_BEELD_PX`. Per proces `MAX_BEELDCACHE` beelden op (document, pagina, sha256). Voor Lex om een
  tabel of schema te lezen; nooit een vindplaats. In `agent_toegang` als lezen.
- **Fulltext** (`zoek`): op Postgres `websearch_to_tsquery` in `dutch` en `simple` tegen `tsv` (GIN, alleen op Postgres
  via `ddl_if`), gerangschikt met `ts_rank_cd`; de tekst van een treffer is `substr` van de paginatekst. Op SQLite (de
  tests) telt `_zoek_python` de termen. Een treffer draagt `vindplaats` `doc:<id>:p<n>` met `start`/`eind`. `pg_trgm`
  vraagt eerst `azure.extensions` in de bicep.
- **Gebruik schuift de vervaldatum op** (`_gebruikt`: lezen, zoeken, koppelen, opnieuw uploaden): `verloopt_op` = nu plus
  `bewaardagen` (K7). De bewaartaak (`ruim_op`, elk `DOCUMENTEN_OPRUIM_INTERVAL`, idempotent en dus veilig op elke
  replica) verwijdert wat verlopen is (actie `verlopen`) en weigert een verwerking die langer dan een kwartier hangt.
  Elke ronde (`ronde`) heeft per deeltaak (opruimen, herindexeren, herkennen) een eigen `try`, en elk document een eigen
  transactie of savepoint: één falend document staat in het log en houdt de rest niet tegen (AD4). Een document waarbij
  herindexeren faalde, krijgt `index_versie = -INDEX_VERSIE`; een document waarbij herkennen faalde,
  `verwijzingen_graaf = mislukt_merk(stand)`. Zo komt het pas bij een volgende versie of graafstand terug, en loopt de
  lus er niet elke ronde op vast.
- **Verwijderen is echt verwijderen** (D8, `_verwijder_in`): bytes, pagina's, chunks en gebruik weg in één transactie; in
  `documenten` blijft een grafsteen met status `verwijderd`, hash en metadata, zodat een oud citaat verklaarbaar blijft.
  Nog eens verwijderen geeft de grafsteen zonder nieuwe auditregel. Het opschonen van gesprekken (D8.2) is fase 4. Een
  nieuwe tabel met een `document_id` hoort in `_wis_inhoud`.
- **De audit groeit alleen aan en draagt geen inhoud**: geen UPDATE of DELETE op `document_audit` (een test leest de
  bron), en geen tekst uit een document in een auditregel of logregel.
- **De beheerder ziet alleen metadata** (K9): `GET /v1/admin/documenten` (met de som per eigenaar), `…/audit` (filter op
  eigenaar, actie, document), `…/instellingen` (de limieten, met `BELEID_MAX` als bovengrens). Verwijderen (één, of alles
  van een eigenaar) en de instellingen zetten vragen `beheerder_met_2fa`; een `reden` bij verwijderen is optioneel.
- Tests: `tests/test_documenten.py` (SQLite, met zelfgemaakte PDF's uit reportlab) en `tests/test_documenten_postgres.py`
  (fulltext, gelijktijdige uploads).

## Versies van artefacten

`artefact_versies.py`, tabel `artefact_versies`; het ontwerp staat in `docs/architectuur/artefacten-langs-claude.md`
(de versiekiezer zoals bij Claude). Een artefact van Lex is een levend object: de chip opent de stand van nu. Wil je
de stand van die beurt zien, dan heb je een momentopname nodig. Alleen een begrip bewaarde oude inhoud
(`begrip_revisies`); werkgebied, deelvraag, bronselectie, annotatie en de groepen niet.

- **Eén schrijfpad.** `POST /v1/gesprekken/{id}/berichten` met `rol: assistant`, een `run_id` en een `artefact` legt
  de stand van nu vast (`leg_vast`), met dezelfde leesfuncties als de routes van het paneel:
  - `werkgebied`: het werkgebied en het bronselectie-overzicht;
  - `deelvraag`: de deelvraag, het werkgebied en het overzicht;
  - `bronselectie`: het overzicht;
  - `begrip`: het begrip met zijn relaties;
  - `begrippen`: de groepen;
  - `annotatie`: de v2-weergave van de bronnode;
  - `regel`: de regel; `regels`: de regels en de hiërarchie van het werkgebied;
  - `scenario`: het scenario; `scenarios`: de scenario's van het werkgebied.

  Het id komt in `artefact.ref.versie` van het bericht. Een user-bericht krijgt er geen. Een
  bericht is daarna onveranderlijk, dus de versie hoort voorgoed bij die beurt.
- **Een versie is de stand direct na een beurt van Lex** (besluit gebruiker). Een handmatige wijziging ertussen is
  geen eigen versie; die zie je in *Nu*.
- **Per object tellen, over gesprekken heen.** Daarvoor dient de `sleutel`: `werkgebied:<wid>`,
  `deelvraag:<wid>:<did>`, `bronselectie:<wid>`, `begrip:<wid>:<bid>`, `begrippen:<wid>`, `regel:<wid>:<rid>`,
  `regels:<wid>`, `scenario:<wid>:<sid>`, `scenarios:<wid>` of `annotatie:<bron_iri>`. De objecten zijn gedeeld, dus hun versies ook.
- **Idempotent op (`run_id`, `sleutel`)** (unieke index `ux_artefact_versies_run_sleutel`): dezelfde beurt nog eens
  geeft dezelfde versie.
- **Een mislukte opname laat het bericht landen**, zonder `versie`. Denk aan een object dat niet meer bestaat, een
  haperende graaf of een fout in de database. De versie is een gemak, geen voorwaarde. Het wordt gelogd.
- **Lezen.** Toegang heeft elke actieve gebruiker.
  - `GET /v1/artefact-versies/{id}` geeft `{id, soort, sleutel, inhoud, gemaakt, nr, totaal, vorige, volgende}`;
  - een onbekend id geeft 404;
  - `GET /v1/artefact-versies?sleutel=` geeft de lijst, van oud naar nieuw.
- **Echt wissen, zoals het object.** De tabel staat in `werkgebied_store.WERKGEBIED_TABELLEN`. Een verwijderde
  annotatie neemt de versies van de bepaling in beeld en van haar bronnodes mee naar de prullenbak
  (`annotatie_v2_store.verwijder_weergave`); terugzetten brengt ze terug. De berichten blijven staan, en hun `versie`
  geeft zolang 404.
- Tests: `tests/test_artefact_versies.py`.

## Gesprekken

`gesprek_contracts.py`, `gesprek_store.py`, `routers/gesprekken.py`. Per gebruiker gescopet via
`actieve_userid`; 404 op andermans gesprek.

- **Een gesprek hoort bij een werkgebied of is los** (spoor G1): `werkgebied_id` (leeg = los) en
  `gearchiveerd` (een tijdstip, zoals bij werkgebieden). `POST` neemt `werkgebied_id` aan, `PATCH` wijzigt
  alleen wat meekomt (`titel`, `werkgebied_id` – `""` koppelt los –, `gearchiveerd`), `GET` filtert op
  `werkgebied_id` (`""` = alleen losse) en `gearchiveerd`, en geeft per rij `werkgebied_naam` mee. Koppelen
  aan een onbekend werkgebied geeft de 404 van het werkgebied; werkgebieden zijn gedeeld, dus bestaan is
  genoeg. Verplaatsen of archiveren zet `updated` niet: het gesprek springt niet bovenaan de lijst. Geen
  foreign key: een gewist werkgebied maakt zijn gesprekken los (`werkgebied_store.wis`), en een gewist
  gesprek raakt niets in de andere domeinen. Archiveren, verplaatsen en verwijderen zijn bewust drie
  handelingen; verwijderen blijft echt wissen.
- **Deelgesprekken** (ADR-012, ADR-016 §A3): `ouder_id`, `delegatie_id` en `profiel` (van de subagent; blijft staan als
  het gesprek los wordt) op het gesprek. `POST` toetst dat de ouder een eigen gesprek is in hetzelfde werkgebied (of allebei
  los) en zelf geen ouder heeft (404, 409 `ander_werkgebied`/`te_diep`), en dat de delegatie bij die ouder hoort (409
  `andere_delegatie`), en van dezelfde gebruiker is. **Het agent-token maakt alleen zo'n deelgesprek**, onder een delegatie die loopt (403 `alleen_deelgesprek`, 409 `delegatie_afgerond`): anders kon het namens elke `X-User-Id` gesprekken aanmaken. `GET ?ouder_id=` geeft de deelgesprekken (`""` = alleen gesprekken zonder ouder). Een ouder
  verwijderen, het gesprek verhuizen of het werkgebied wissen maakt een deelgesprek los; het wordt nooit mee gewist.

- Een bericht verwijst via **`artefact`** naar wat de beurt opleverde: `{soort, ref, titel}` met
  `soort` `annotatie` (ref `{bron_iri, label?, snapshot_id?}`), `begrippen` (ref
  `{werkgebied_id, run_id}`; met `begrip_id` in plaats van `run_id` alleen nog in berichten van vóór F3d),
  `begrip` (ref `{werkgebied_id, begrip_id, kaart_run_id?, actie?}`: één begrip, F3d), `deelvraag` (ref
  `{werkgebied_id, deelvraag_id}`: één deelvraag, F3d), `bronnen` (ref `{werkgebied_id, run_id}`, fase A),
  `werkgebied` (ref `{werkgebied_id}`: een werkgebied dat Lex in het gesprek samenstelde, activiteit 1)
  `regels` (ref `{werkgebied_id}`: de afleidingsregels van het werkgebied), `regel` (ref `{werkgebied_id, regel_id}`,
  ADR-018), `bronselectie` (ref `{werkgebied_id, deelvraag_id?}`, spoor J), `regie` (ref `{werkgebied_id, regie_id}`,
  ADR-012), `scenario` (ref `{werkgebied_id, scenario_id}`, G10b) of `scenarios` (ref `{werkgebied_id}`). `Artefact` toetst de
  verplichte ref-sleutels per soort (422). Bij een beurt van Lex zet de api zelf `ref.versie` (§*Versies van
  artefacten*). Oudere berichten verwijzen via `annotatie_doel`; graph-qa
  schrijft beide voor een annotatie. Het bericht draagt ook het uitvoeringsspoor van de beurt
  (`tool_executions`). Een antwoord op een overzichtsvraag draagt het
  `overzicht` dat graph-qa uit de graaf bouwde, zodat het blok na herladen hetzelfde is.
  Een voorstel dat Lex niet zonder akkoord start (fase B: het werkgebied annoteren) draagt een
  **`bevestiging`** `{soort: "werkgebied_annoteren" | "begrippen_verdiepen" | "regie", werkgebied_id, aantal, schatting,
  bereik: "werkgebied" | "deelvragen", deelvraag_id}` (het bereik van de werkvoorraad, zodat de knop na herladen hetzelfde annoteert). Het user-bericht
  dat zo'n voorstel beantwoordt – de knop of *Annuleren* – draagt **`bevestiging_antwoord`** `{keuze: "gestart" | "geannuleerd"}`,
  zodat de knoppen na herladen weg zijn; de werkplek
  toont er een knop bij, ook na herladen. Bij het samenstellen van een werkgebied (activiteit 1) draagt
  elke vraag van Lex een **`vraagkaart`** `{intake_id, soort: vraag|samenvatting, stap, nr, totaal,
  vraag, opties[{label, waarde, bron, omschrijving}], meerkeuze, vrije_tekst, meer_tekst, overslaanbaar,
  vooringevuld, samenvatting, terug, beantwoord}`; de stappen (`IntakeStap`) zijn `naam`, `aanleiding`,
  `context`, `doel`, `typologie`, `activiteiten`, `analysevraag`, `praktijkvoorbeeld`, `scenario`, `thema`, `deelvragen`,
  `buiten`, `regelingen`, `gebeurtenis`, `samenvatting` en het oude `bepalingen`, plus de kaartjes van de bronselectie per
  deelvraag (`bs_*`), `begrip_kiezen`, de subagent (`sa_vraag`, `sa_start`) en een gat in het scenario (`sc_gat`). Het kaartje `scenario` (G10c) draagt `scenario {stappen, rechtssubject, vragen, variant,
  happy}`, en het antwoord erop gaat als `scenario` op de intake-actie mee. `modus` is `samenstellen` (default) of `aanvullen`: het dossier van een
  bestaand werkgebied, met in de samenvatting `{wijzigingen: [{veld, label, toen, nu}]}`. Het user-bericht van een klik draagt
  **`intake_antwoord`** `{intake_id, stap, actie}` (`actie` ook `opslaan`, de knop van het aanvullen): zo bundelt de werkplek na herladen de antwoorden
  in één Vragen-kaart en onderscheidt hij ze van een getypte tussenvraag. `reeks.totaal` mag 1 zijn: een werkgebied kan één nieuwe
  bepaling hebben. `modus: "begrip"` (stap `begrip_kiezen`, `intake_id` `bk-<werkgebied>`) is de keuzekaart van de
  begrippen-agent: welk begrip bedoel je? Lex gokt niet.
  De review-state zelf blijft in het annotatiedomein. **Een veld dat graph-qa meestuurt moet in
  `BerichtInvoer` staan**, anders laat Pydantic het stil vallen en verdwijnen na het heropenen de
  chip naar het annotatiepaneel en het toolspoor. `tools/graph-qa/tests/runs/test_contract_drift.py`
  toetst dat.
- **`contextopbouw`** (plan contextweergave, ADR-015): hoe de verzoeken van de beurt waren opgebouwd en wat de beurt
  kostte, door graph-qa uitgerekend. Alleen tellingen en vingerafdrukken; geen veld heet `token` (de logredactie laat
  die naam weg). Het contract (`Contextopbouw`) legt het bovenste niveau vast en begrenst de lijsten; de lagen eronder
  zijn van graph-qa. Het veld staat in `_OPTIONEEL`: een vorm die niet meer past, valt weg zonder het gesprek te
  breken. Er is geen rolfilter. **`GET /v1/gesprekken/{id}/contextopbouw`** geeft de boom bij het lezen: per
  deelgesprek (`ouder_id`, alleen de eigen) de contextopbouw van zijn assistentberichten; een kind zonder meting
  staat erin met een lege lijst. Niets is dubbel opgeslagen. Tests: `tests/test_contextopbouw.py`.
- De verwijzing heeft **geen foreign key**, dus draagt het bericht een eigen label
  (`artefact.titel`; bij oude berichten `annotatie_titel`). Een annotatie verwijderen raakt de
  berichten niet: het gesprek is een verslag.
- **`run_id` is een idempotentiesleutel.** Een agent-beurt hangt niet aan één browserverbinding en
  meerdere tabbladen kunnen op dezelfde run meekijken. `voeg_bericht_toe` geeft bij een bekend
  `run_id` het bestaande bericht terug; de partiële unieke index `ux_gesprek_berichten_run` dekt de
  race tussen replica's, en de insert staat in een SAVEPOINT omdat een `IntegrityError` op Postgres
  anders de hele transactie aborteert.
- **De schrijver is meestal graph-qa**, met een eigen client-id in `WETSANALYSE_API_TOKENS`
  (`graph-qa:<token>`) plus de `X-User-Id` van de jurist. `client_id` is niet aan `user_id`
  gebonden: dat token kan in elk gebruikersgesprek schrijven, en graph-qa blijft daarom intern.

## Login, registratie, 2FA

- **Inloggen gaat met de `userid`** (primaire sleutel van `users`); `email` is verplicht en uniek
  maar geen inlog-identiteit. bcrypt, rollen `beheerder`/`analist`. `/v1/auth/*` hangt achter
  `require_client`; de BFF (Auth.js) is de enige client en zet `X-User-Id` server-side. De
  browsersessie leeft in de frontend.
- **Een TOTP-code geldt één keer** (`users._verbruik_totp`): de gebruikte tijdstap staat in
  `users.totp_laatste_stap` en het vastleggen is één voorwaardelijke `UPDATE`, dus twee
  gelijktijdige pogingen met dezelfde code halen het nooit allebei. Omdat de webapp na het
  2FA-scherm nóg eens verifieert, geeft `/verify` na een verbruikte code een **2FA-ticket** mee
  (`maak_2fa_ticket`, 5 min, Fernet); `verify_credentials` meldt dat als `"ok_totp"`. De 2FA-secret
  is versleuteld met dezelfde Fernet-key als de LLM-keys. Tests zetten de klok stil via
  `users._nu`; `_totp_now` in `tests/test_users_auth.py` schuift per code een stap op.
- **Een 2FA-koppeling starten vraagt het wachtwoord** (`users.begin_2fa`), en actieve 2FA blijft
  staan: een sessie alleen mag de tweede factor niet vervangen. Die weigering (409, security-log
  `2fa_begin_geweigerd`) zit in de voorwaardelijke `UPDATE`, niet in een eerdere lezing. Uitzetten kan
  alleen met een code, en **niet voor een beheerder** (`BeheerderHoudt2faError`, 409): zonder 2FA is het beheer
  dicht, en voor de enige beheerder is er dan niemand die beheert. De weigering staat vóór het verbruiken van de
  code.
- **Opnieuw koppelen terwijl 2FA aan blijft** (`begin_2fa` mét `totp`, dan `activate_2fa`): met het wachtwoord
  én een code van de huidige app (of een herstelcode) komt een nieuw secret in `users.totp_nieuw_enc`. De oude app
  blijft gelden tot een code van de nieuwe het in één voorwaardelijke `UPDATE` (op precies dat klaargezette secret)
  overzet; die code telt als gebruikt en er komt een nieuwe set herstelcodes. `_wis_2fa` (uitzetten, reset) ruimt
  een klaargezette app op.
- **Herstelcodes** (`users.py`, tabel `herstelcodes`): tien stuks van 80 bits bij `activate_2fa`, één keer
  getoond en daarna alleen als sha256 over `userid|code`. Verbruiken is één voorwaardelijke `DELETE`.
  `_verbruik_tweede_factor` kiest op de **vorm** van de invoer, in hetzelfde veld als de TOTP-code; zo raakt
  een herstelcode de Fernet-sleutel niet en overleeft hij een geroteerde `LLM_CONFIG_SECRET`. Ze werken bij
  het inloggen (`"ok_herstelcode"`, security-log `herstelcode_login`), bij `disable_2fa` en bij
  `vervang_herstelcodes`, en als bewijs bij opnieuw koppelen. Een nieuwe telefoon is dus: inloggen met een code,
  opnieuw koppelen met de volgende.
- **Er blijft altijd een actieve beheerder** (`users.patch_user`, `users.delete_user`): degraderen,
  deactiveren en verwijderen weigeren (409) als het doel de laatste actieve beheerder is. Een inactieve
  beheerder telt niet mee. Beide nemen eerst hetzelfde slot (`_beheerdersslot`, een advisory xact-lock op
  Postgres) en lezen daarna de doelrij en de telling opnieuw, in de transactie van de wijziging; een toets
  vóór het slot laat twee beheerders elkaar tegelijk verwijderen. Webapp, admin-API en admin-MCP gaan alle drie
  langs deze twee functies; de races staan in `tests/test_beheerders_postgres.py`.
- **De 2FA-plicht is afgeleide toestand** (`users.moet_2fa_koppelen`): `role == "beheerder"` zonder
  `totp_enabled`, en `/v1/auth/me` meldt hem als `tfa_nodig`. Er is geen controle per ingang, dus `/setup`,
  promotie, een nieuw account en een goedgekeurde aanvraag vallen vanzelf onder dezelfde regel. Afdwingen doet
  de BFF (`proxy()`, zie `frontend/CLAUDE.md`), omdat `/v1/admin` geen gebruiker kent. Zo'n account logt
  gewoon in en werkt als analist, want koppelen vraagt een sessie. Zonder `LLM_CONFIG_SECRET` kan niemand
  koppelen, dus blijft het beheer dicht (fail-closed); de api logt dat bij het starten.
- **Reset door een beheerder** (`POST /v1/admin/users/{id}/2fa/reset`, `users.reset_2fa`): achter
  `require_admin` én `huidige_beheerder`, dus een kaal admin-token komt er niet door en de `door` in het
  security-log (`2fa_reset`) is een persoon. De uitvoerder heeft zelf 2FA en reset zichzelf niet. Secret en
  herstelcodes gaan weg, `sessions_valid_from` wordt nu. De laatste beheerder heeft geen collega: daar dragen
  de herstelcodes het, zie `deploy/azure/README.md` §*2FA voor beheerders*.
- **Noodherstel zonder collega** (`herstel_2fa.py`, `python -m app.herstel_2fa`): geen route, maar een eenmalige job
  van `azure-infra` → `2fa-herstel`. Weigert (`Weigering`, vaste codes) bij een onbekend, inactief of niet-beheerders-account,
  zonder 2FA, of zolang er een andere actieve beheerder met 2FA is; anders `users.reset_2fa` met `door: github:<login>`
  (een dubbele punt is nooit een userid). Op stdout alleen `UITKOMST:`/`UITLEG:` zonder userid: de workflowlog is openbaar.
  Tests: `tests/test_herstel_2fa.py`.
- **Zelfregistratie** (`registraties.py`): een aanvraag is **geen account** – tot de goedkeuring
  bestaat er geen rij in `users`. De userid wordt afgeleid uit de naam (vier letters achternaam +
  eerste letter voornaam + volgnummer) en is bij goedkeuren corrigeerbaar; de bcrypt-hash gaat
  ongewijzigd over (`users.insert_user_met_hash`), zodat er geen tijdelijk wachtwoord rondgaat.
  **Afwijzen verwijdert de rij**: e-mailadres en volgnummer zijn meteen weer vrij; de reden staat in
  het security-log. Er gaat geen e-mail uit: bij een openstaande aanvraag meldt `/verify` de `code`
  `aanvraag_open`, en **alleen bij het juiste wachtwoord** – anders is het een oracle voor wie er een
  aanvraag heeft liggen.
- **Actief-controle.** `actieve_userid` (`routers/auth.py`) controleert dat het account bestaat en
  actief is, met een cache van 30 s; de admin-router roept `vergeet_actief()` aan bij deactiveren of
  verwijderen, zodat dat meteen bijt. `huidige_userid` leest alleen de header, voor endpoints die hun
  eigen bewijs vragen (wachtwoord, 2FA-code).
- **Admin-bearer levert geen userid.** Admin-endpoints die per-beheerder state schrijven (zoals
  `feedback_gezien_op`) lopen daarom ook via `huidige_beheerder`.
- **Admin-tokens**: `require_admin` (async) accepteert de env-tokens (`WETSANALYSE_ADMIN_TOKENS`,
  het bootstrap-pad) en DB-tokens uit `api_tokens.py`. Die staan alleen als sha256-hash in
  `api_tokens`, worden één keer getoond en zijn intrekbaar; ze voeden o.a. de admin-MCP
  (`tools/wetsanalyse-admin-mcp/`).
- **Accounttokens** (scope `gebruiker`, prefix `wa_pat_`): een token dat bij één account hoort en na 90
  dagen verloopt. Ze staan in dezelfde tabel, maar de twee soorten kruisen niet: `verify()` kijkt alleen
  naar scope `admin`, dus een accounttoken opent `/v1/admin` nooit. De BFF wisselt zo'n token in voor een
  gewone sessie (`POST /v1/auth/api-token/verify`) en controleert het periodiek
  (`GET /v1/auth/api-token/{id}/status`); wat de sessie mag volgt uit het account. Alles hangt achter
  `API_TOKEN_LOGIN`, default uit (404). Een geweigerd account krijgt geen token, en verwijderen trekt de
  tokens in: anders erft een nieuw account met dezelfde userid ze.

## Tokenbudget

`verbruik.py`. **Verbruik is een journaal, de stand is een som.** `token_verbruik` krijgt één rij per
LLM-call; de stand is `sum(...) WHERE userid = ? AND tijdstip >= vanaf`. `vanaf` is het vensterbegin
(uit het `anker` in `budget_beleid`), of de laatste reset door een beheerder als die later ligt.
Daaruit volgt:

- **Werk weggooien geeft geen tokens terug.** `userid` is de enige harde sleutel; `gesprek_id` en
  `run_id` zijn metadata zonder foreign key, want `gesprek_store.verwijder_gesprek` en
  `annotatie_v2_store.verwijder_weergave` ruimen hun eigen rijen hard op.
- **De reset vraagt geen cronjob**, en elk getal is navraagbaar tot op de call.
- Wat meetelt is het volle promptvolume (invoer + uitvoer + cache_lees + cache_schrijf): caching
  verlaagt de factuur, niet het budget. De vier getallen staan apart, zodat een gewogen variant een
  rekenregel is en geen migratie.
- Het beleid staat in de database, want een limiet aanpassen mag geen redeploy vragen; de env-waarden
  seeden alleen de eerste rijen (`verbruik.ensure_seeded`). Boeken is idempotent op `run_id`.
- **Het budget volgt uit de rol, en uit niets anders** (`budget_rol`, `PUT /v1/admin/budget/rollen/{rol}`).
  Er is geen budget per gebruiker en geen algemeen budget: `WETSANALYSE_TOKEN_BUDGET` seedt elke rol. Een
  rolwissel geeft meteen het budget van de nieuwe rol, want `_budget_van` leest de rol elke keer vers.
  `PATCH /v1/admin/users/{id}` weigert onbekende velden, dus een oud `token_budget` geeft 422 en geen stille 200.
- **Een reset wist niets** (`POST /v1/admin/users/{userid}/verbruik/reset`, `verbruik.reset_verbruik`).
  Hij schrijft een rij in `budget_audit`, en de som begint bij de laatste reset binnen het venster. Geen
  tegenboeking: een negatieve rij is geen LLM-call, en alles wat over de calls telt (de schatting per beurt in
  `werkgebied_werkvoorraad`, een gewogen variant) zou hem moeten uitsluiten. Het venster schuift niet op, en wat
  na de reset geboekt wordt telt mee, ook van een beurt die al liep. In het volgende venster doet de reset niets meer.
- **Wijzigen draagt iemands naam.** Reset, `PUT /v1/admin/budget` en het rolbudget staan achter `require_admin`
  én `beheerder_met_2fa`: de BFF zet `X-User-Id` uit de sessie, een kaal admin-token (de admin-MCP) komt er niet
  door, en de `door` komt in `budget_audit`, append-only, met de oude en de nieuwe waarde.

## Plugins (plan contenttoets, C4)

`app/plugins.py`: het register van de plugins, in hetzelfde patroon als de bronconnectors hieronder. Welke er bestaan
staat in de code (`bronmodel.plugins`: nu de contenttoets); het register zegt alleen of de beheerder hem aanbiedt
(tabel `plugins`, een rij ontbreekt = uit), en elke wijziging is een regel in `plugin_audit`.

- `GET /v1/admin/plugins`, `GET …/{naam}/audit`: admin-token; `PUT /v1/admin/plugins/{naam}` `{aan}`: een beheerder mét
  2FA uit de sessie.
- `GET /v1/plugins` (`routers/plugins.py`, `require_client`): `{aan, plugins}` voor de werkplek (het menu *Bronnen en
  tools* en de commando's).
- Per gesprek de eigen stand: `gesprekken.plugins` (JSON, `null` = wat de beheerder aanbiedt), te zetten met
  `PATCH /v1/gesprekken/{id}` `{plugins}`. De werkplek stuurt de stand mee met de beurt; graph-qa draait een plugin alleen
  als hij daarin staat én zijn straatvlag hem aanzet. `tests/test_plugins.py`.
- **De besluiten over een contenttoets** (C7) staan op het bericht, in `inhoud["toetsbesluiten"]` (geen kolom): per
  bevinding één `Toetsbesluit` (oordeel `eens`/`oneens`, voorstel `overgenomen`/`aangepast`/`afgewezen`, de eigen tekst
  alleen bij `aangepast`, een reden, wie en wanneer). `GET /v1/gesprekken/{id}/runs/{run_id}/toetsbesluiten` en
  `PUT …/{nr}` (leeg wist): geadresseerd met de run, want die is uniek per bericht en de werkplek kent hem. Schrijven
  onder een rij-slot (`gesprek_store.zet_toetsbesluit`), zodat twee tabbladen elkaars andere bevindingen niet
  overschrijven. Een bericht zonder blok `contenttoets` is 404 `geen_contenttoets`, een onbekend nummer 422
  `onbekende_bevinding`. Het agent-token komt er niet (een besluit van de mens, `tests/poort/test_agent_toegang.py`).
  `BerichtInvoer` kent het veld niet: bij het aanmaken van een bericht zet niemand een besluit. `tests/test_toetsbesluiten.py`.

## Bronconnectors (ADR-013)

`app/connectors.py`: het register van de bronconnectors; de beheerroutes staan in `routers/admin.py`. **Welke er bestaan staat in de code** (`BEKEND`, gelijk aan
`tools.CONNECTORS` van graph-qa; `tools/graph-qa/tests/connectors/test_bronschakelaar.py` leest deze bron): een bronconnector is een
getypeerde tool met een eigen soort vindplaats, geen configuratie. Het register zegt alleen aan of uit (tabel `connectors`;
een rij ontbreekt = uit), en elke wijziging is een regel in `connector_audit`.

- `GET /v1/admin/connectors`, `GET …/{naam}/audit`: admin-token.
- `PUT /v1/admin/connectors/{naam}` `{aan}`: een beheerder mét 2FA uit de sessie (`beheerder_met_2fa`, zoals het budget),
  dus niet met een los token of de admin-MCP. Dubbel aanzetten is geen auditregel.
- `GET /v1/connectors` (`routers/connectors.py`, `require_client`, en op de lijst van het agent-token in `agent_toegang.py`):
  `{aan: [naam]}`, voor graph-qa per beurt. Graph-qa zet daarnaast zijn eigen
  straatvlag (`CONNECTOR_<NAAM>`); een connector draait alleen als beide aanstaan, en een onleesbaar register zet niets aan.
- `GET /v1/connectors` draagt ook `connectors: [{naam, label, brontype}]`: wat de werkplek in het menu toont.
- **De stand per gesprek en per werkgebied** (fase 1b, het menu *Bronnen en tools*): `Gesprek.connectors`
  (`PATCH /v1/gesprekken/{id}` `{connectors}`; `null` = terug naar de standaard, weggelaten = ongewijzigd, geen `updated`)
  en `standaard_connectors` op het werkgebied (`PATCH` met de revisie). Niet `bronnen`: zo heten de bronselecties al in de
  uitvoer van een werkgebied. De werkplek rekent de stand en stuurt hem per beurt als `bronnen` naar graph-qa.
- Credentials en een rate-limit per connector komen met de eerste connector die ze nodig heeft (EUR-Lex).

## Modelkeuzes van Lex

`app/modelkeuzes.py` (stijl C), de beheerroutes in `routers/admin.py`, de leesroute in `routers/modelkeuzes.py`. Welk
modelprofiel Lex gebruikt: het model hoort op het **agentprofiel**, zoals `model:` bij een subagent van Claude Code, en de
stappen zonder profiel krijgen elk ook zo'n keuze (besluit gebruiker 15 nov 2026). Configuratie in het beheer, niet in het
profielbestand: de beheerder wijzigt hem zonder uitrol.

- **De sleutels staan in de code**, in `bronmodel.modelkeuzes` (label, groep, beschrijving, waarschuwing): `agent:<profiel>`
  voor elk agentprofiel van Lex (`.claude/lex-agents/`), `stap:<rol>` voor elke `llm_stap.Rol` zonder toollus, en
  `stap:subagent`. graph-qa `tests/centrale_agent/test_modelkeuze.py` toetst dat elk profiel en elke stap er precies één keer in staat.
- **Een rij ontbreekt = de sleutel volgt het standaardprofiel** (tabel `modelkeuzes`, sleutel → profielnaam). Zonder keuze
  en met een standaardprofiel gelijk aan `LLM_MODEL` verandert er voor Lex dus niets. Elke wijziging is een regel in
  `modelkeuze_audit` (`gekozen` of `standaard`, `details: {was, wordt}`), append-only; dezelfde keuze nog eens niet.
- **Lex neemt alleen de modelnaam over**; endpoint en sleutel blijven die van de straat. Een profiel is daarom alleen
  te kiezen als `bronmodel.modelkeuzes.bruikbaar_voor_lex` niets zegt: een model dat met `claude-` begint, en een
  `api_base` die leeg is of gelijk aan `LLM_API_BASE` (422 `niet_bruikbaar`). Wordt een gekozen profiel later
  onbruikbaar (ander endpoint) of verdwijnt het, dan volgt de sleutel weer de standaard en meldt het beheer
  `niet_bruikbaar`.
- **Een gekozen profiel verwijderen weigert**: 409 `{fout: "in_gebruik", melding, gebruikt_door}` (`ProfielInGebruik`).
  Geen foreign key: de toets staat in dezelfde transactie als het verwijderen.
- `GET /v1/admin/modelkeuzes` (admin-token): per sleutel het profiel, het model dat Lex nu krijgt, `niet_bruikbaar`, wie
  en wanneer; plus de standaard en per modelprofiel `{niet_bruikbaar, gebruikt_door}`. `GET …/{sleutel}/audit`.
- `PUT /v1/admin/modelkeuzes/{sleutel}` `{profiel | null}`: een beheerder mét 2FA uit de sessie (`beheerder_met_2fa`),
  zoals de connectors; de admin-MCP leest alleen (`list_modelkeuzes`, `modelkeuze_audit`).
- `GET /v1/modelkeuzes` (`require_client`, in `agent_toegang.TOEGESTAAN`): het leesmodel zonder beheerrecht, voor graph-qa
  en voor elke gebruiker die wil zien welk model Lex gebruikt. Per sleutel `{profiel, model, bron: keuze|standaard}`,
  nooit endpoint of sleutel; een sleutel zonder bruikbaar model ontbreekt (dan geldt de env van graph-qa). Daarnaast
  `sleutels`: de catalogus (sleutel, soort, label, groep, beschrijving) in de volgorde van het beheer, zodat de werkplek
  elke agent en stap kan noemen zonder een eigen lijst. graph-qa leest het per beurt met een cache van een minuut.
- De temperature van een profiel stuurt Lex niet (de nieuwste modellen weigeren sampling-parameters); dat blijft zo.
- Tests: `tests/test_modelkeuzes.py`.

## Nog niet gebouwd

- **Externe IdP/OIDC.** De API is zelf de identiteitsbron.
- **Activiteit 3, verder.** Werkgebieden, begrippen en de deterministische voorstellen van Lex
  bestaan, het model voor twijfelparen en definitievoorstellen (fase C), Lex naast de kaart (fase E) en
  herbeoordeling en dekking (fase F1), begripsrelaties en opvolging (fase F2), de NL-SBB-projectie en
  Turtle-export (fase F3) en het lezen over werkgebieden heen (fase F4). Sinds nov–dec 2026 ook de
  afleidingsregels (3b, §*Afleidingsregels*), open punten, juridische scenario's, de herleiding en de
  werkgebiedtoets; wat daarvan nog open staat, houdt `docs/PLAN.md` bij.
- **RegelSpraak-formalisering.** Komt later.
