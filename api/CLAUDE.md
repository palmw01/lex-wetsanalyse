# CLAUDE.md – wetsanalyse-api

Headless FastAPI-backend voor de **Wetsanalyse-werkplek**: een zelfstandige, Dockeriseerbare dienst
die de [frontend](../frontend) (werkplek, login, beheervenster) en graph-qa bedient. Lees ook de
projectroot-`CLAUDE.md`. Endpoints, env-vars met defaults en lokaal draaien staan in
[`README.md`](README.md); dit bestand gaat over hoe de code in elkaar zit en wat je niet mag breken.

## Hoe deze gids werkt

Dit bestand bevat alleen wat je nodig hebt om veilig te wijzigen: de lijn van de code, de architectuurkaart, de
harde regels per onderdeel, schema, garanties, commando's en uitrol. **Hoe elk domein werkt** (de ontwerpbeschrijving
per feature, met besluiten en historie) staat in [`docs/componenten/api.md`](../docs/componenten/api.md), onder
dezelfde kopnamen als hier vroeger: een verwijzing als "`api/CLAUDE.md` §*Begrippen*" in code of docs vind je daar.

Bouw je een feature of wijzig je er een, dan werk je de beschrijving in `docs/componenten/api.md` bij en zet je hier
alleen een regel bij §*Harde regels per onderdeel* als hij niet gebroken mag worden.

## Lijn van de code

Nieuwe domeinen volgen **stijl C**: de store gooit de HTTP-fouten in de transactie, de router is dun. Zo zitten de
sloten waar de transactie zit. Oudere modules wijken af en dat is geen bug: `gesprek_store` is een klasse met `Depends`
(A), `users`, `registraties`, `profiles`, `api_tokens`, `verbruik`, `berichten` en `feedback` geven domeinfouten die de
router vertaalt (B), en `begrippen_overzicht` en `artefact_versies` hebben router en store in één bestand (D). Niet
ombouwen zonder reden.

## Wat de API doet

1. **Het JAS-annotatiedomein** (`/v1/annotatie/*`): markeringen, beslissingen, append-only audit,
   export. De agent stelt voor, de jurist beslist, de API bewaart de review-state en projecteert hem
   naar de kennisgraaf. Eén laag per bronnode (artikel, lid of onderdeel) – zie §*Annotaties*.
2. **De chatgeschiedenis** (`/v1/gesprekken/*`), per gebruiker gescopet.
3. **Login en gebruikersbeheer** (`/v1/auth/*`, `/v1/admin/users`, `/v1/admin/registraties`): de API
   is de identiteitsbron van de webapp.
4. **LLM-modelprofielbeheer** (`/v1/admin/profiles`) en de **modelkeuzes van Lex** per agentprofiel en per stap
   (`/v1/admin/modelkeuzes`, `/v1/modelkeuzes`) – zie §*Modelkeuzes van Lex*.
5. **Tokenbudget** (`/v1/verbruik/*`, `/v1/admin/budget`, `/v1/admin/budget/rollen/{rol}`, `/v1/admin/verbruik`,
   `/v1/admin/users/{userid}/verbruik/reset`).
6. **Berichten** (release notes, `/v1/berichten/*` + `/v1/admin/berichten/*`) met leesbewijzen per
   (bericht, gebruiker), en **gebruikersfeedback** (`/v1/feedback` + `/v1/admin/feedback/*`).
7. **Werkgebieden** (`/v1/werkgebieden/*`, spoor D levering 1): benoemde analyses met
   bronselecties en een inventaris van de geannoteerde elementen – zie §*Werkgebieden*.
8. **Begrippen** (`/v1/werkgebieden/{id}/begrippen/*`, spoor D levering 2): begrippen per werkgebied
   met koppelingen naar annotatie-elementen, beoordeling, revisies en export – zie §*Begrippen*.
9. **Voorstellen van Lex** (`/v1/werkgebieden/{id}/begrippen-runs/*`, `…/groepen/*`, levering 3a):
   het manifest voor de begrippenketen, runs en de betekenisgroepen – zie §*Voorstellen van Lex*.
10. **Lex naast de kaart** (`/v1/werkgebieden/{id}/begrippen/{begrip_id}/kaart-runs/*`, `…/voorstellen/*`,
   fase E): voorstellen per veld van een begrip en de besluiten erover – zie §*Lex naast de kaart*.
11. **Bronnen vinden met Lex** (`/v1/werkgebieden/{id}/bronnen-runs/*`, `…/kandidaten/*`, fase A):
   kandidaatbepalingen met rol en bewijs per ontdekmethode, en de besluiten erover – zie §*Bronnen
   vinden met Lex*.
12. **Onderhoud van begrippen** (`/v1/werkgebieden/{id}/herbeoordelingen`, `…/koppelingen/{k}/herkoppelen`
   en `/bevestigen`, `…/dekking/*`, fase F1): geraakte dragende passages, opvolgers na herannotatie en de
   dekking van het werkgebied – zie §*Onderhoud van begrippen*.
13. **Begripsrelaties en opvolging** (`/v1/werkgebieden/{id}/relaties/*`, `…/begrippen/{b}/nieuwe-betekenis`
   en `/combineren`, fase F2) – zie §*Begripsrelaties en opvolging*.
14. **Begrippen naar de kennisgraaf** (`…/begrippen/export?formaat=ttl`, `…/begrippen/conformiteit`,
   `…/begrippen/samenhang`, fase F3): NL-SBB-projectie per werkgebied, conformiteit en Turtle-export –
   zie §*Begrippen naar de kennisgraaf*.
15. **Begrippen over werkgebieden heen** (`/v1/begrippen`, `/v1/begrippen/verifieer`, `/v1/begrippen/{id}`,
   fase F4): het overzicht in de webapp en de verificatie van wat Lex in de graaf vond – zie §*Begrippen
   lezen*.
16. **Deelvragen** (`/v1/werkgebieden/{id}/deelvragen/*`, vervolg op F): optionele deelvragen bij een
   werkgebied, voorstellen van Lex en de dekkingscheck per deelvraag – zie §*Deelvragen*.
17. **Bronselectie per deelvraag** (`/v1/werkgebieden/{id}/bronselectie/*`, spoor J): de voortgang van de
   bronselectie per deelvraag en de besluiten per deelvraag – zie §*Bronselectie per deelvraag*.
18. **Versies van artefacten** (`/v1/artefact-versies/*`, 4 nov 2026): de stand van een artefact na elke beurt van
   Lex, voor de versiekiezer – zie §*Versies van artefacten*.
19. **Generieke begrippen** (`/v1/begrippen/{id}`, `…/begrippen/gebruik/*`, `…/generiek-maken`, ADR-006): begrippen boven
   de werkgebieden, gebruikt zonder kopie – zie §*Generieke begrippen*.
20. **Delegaties** (`/v1/delegaties/*`, ADR-016 §A5, ADR-012): het object waarmee graph-qa werk in kindgesprekken
   uitzet – een regie in een werkgebied of een subagent van de centrale agent – zie §*Delegaties*.

21. **De werkplaats** (`/v1/werkplaats/*`, `/v1/admin/werkplaats/*`, ADR-016 deel B): wat een gebruiker zelf maakt
   (een skill, een agentprofiel) als concept met versies – zie §*De werkplaats*.
22. **Afleidingsregels** (`/v1/werkgebieden/{id}/regels/*`, `…/parameterwaarden`, ADR-018, activiteit 3b): regels per
   werkgebied met dragers, de afgeleide regeltekst, de poort, de hiërarchie en parameterwaarden – zie §*Afleidingsregels*.
23. **Eigen documenten** (`/v1/documenten/*`, `/v1/admin/documenten/*`, ADR-019 fase 1): een gebruiker uploadt een PDF
   met tekstlaag; de api controleert, extraheert per pagina in een eigen proces, zoekt fulltext en verwijdert met een
   grafsteen. Privé per gebruiker, achter de proefvlag `DOCUMENTEN` – zie §*Eigen documenten*.
24. **Juridische scenario's** (`/v1/werkgebieden/{id}/scenarios/*`, G10b, plan methode-gaten fase 2b): het pad van één
   burger of bedrijf door de juridische gebeurtenissen, met revisies en audit – zie §*Juridische scenario's*.
25. **Open punten, validatiegevallen, herleiding, werkgebiedtoets en werkvoortgang** (`/v1/werkgebieden/{id}/open-punten/*`,
   `…/validatiegevallen`, `…/herleiding`, `…/toets`, `…/werkvoortgang/*`): de interpretatiekeuzes bij regels en
   begrippen, en de controles en de stand van het dossier – zie de gelijknamige secties.
26. **Kennisbank en kennisvoorstellen** (`/v1/kennisbank/*`, `/v1/kennisvoorstellen/*`, `/v1/admin/kennisbank/*`,
   `/v1/admin/kennisvoorstellen/*`, `/v1/opschoning/documenten/*`), achter `DOCUMENTEN` – zie §*Eigen documenten*.
27. **Registers** (`/v1/connectors`, `/v1/plugins`, `/v1/modelkeuzes` en hun `/v1/admin/*`-tegenhangers): welke
   bronconnectors, plugins en modellen aan staan – zie §*Plugins*, §*Bronconnectors* en §*Modelkeuzes van Lex*.
28. **De prullenbak van de annotaties** (`/v1/annotatie/prullenbak/*`, legen via `/v1/admin/annotatie/prullenbak/*`,
   `app/annotatie_prullenbak.py`): verwijderen is terug te draaien tot een beheerder hem leegt.

> **De wettekst komt uit de graaf.** De API leest uit GraphDB de **bronboom** (`bron_resolver.py`):
> daarmee toetst hij ankers, legt hij snapshots vast en levert hij de segmenten van de weergave.

## Architectuur (`app/`)

| Module | Rol |
|---|---|
| `main.py` | Routers, `/health`, `/ready`, gzip voor grote antwoorden (`GZipMiddleware`, ≥1 kB; Starlette slaat `text/event-stream` over), lifespan: LLM-throttle, DB-init met bounded retry (`_init_db_met_retry`), seeding van profiel en budgetbeleid, start van de projectielussen als `GRAPHDB_URL` gezet is. |
| `config.py` | `Settings` uit de env; `_read_secret` leest `NAAM` of `NAAM_FILE`. |
| `db.py` | Async SQLAlchemy Core: engine en alle tabellen. Zie §*Schema*. |
| `deps.py` | `get_gesprek_store`. |
| `auth.py`, `api_tokens.py` | Client-bearer (`require_client`) en admin-bearer (`require_admin`). |
| `user.py`, `users.py`, `registraties.py`, `routers/auth.py` | Login, 2FA, zelfregistratie. |
| `llm_profile.py`, `profiles.py`, `secrets_crypto.py`, `llm/` | Modelprofielen, Fernet-versleuteling, LiteLLM-client, `llm/throttle.py`. |
| `modelkeuzes.py`, `routers/modelkeuzes.py` + `bronmodel.modelkeuzes` | Welk modelprofiel elk agentprofiel en elke stap van Lex gebruikt, met audit. |
| `verbruik.py`, `verbruik_contracts.py`, `routers/verbruik.py` | Tokenbudget. |
| `berichten.py`, `feedback.py` + routers | Release notes en feedback. |
| `gesprek_contracts.py`, `gesprek_store.py`, `routers/gesprekken.py` | Chatgeschiedenis. |
| `annotatie_v2.py` (router), `annotatie_v2_store.py`, `annotatie_v2_contracts.py`, `annotatie_v2_zoeken.py` | Het annotatiedomein. |
| `bron_resolver.py` + `packages/bronmodel` | Bronboom ophalen uit de BWB-named graph, snapshot bouwen, ankers valideren. `bronmodel` is een lokaal pakket dat de API en graph-qa delen (één bronidentiteit en ankerbasis). |
| `graaf_projectie_v2.py`, `vocabulaire/` | Projectie van de lagen naar GraphDB, en de JAS-vocabulaire. |
| `graaf_client.py` | De weg naar de kennisgraaf: `repo()`, `sparql_select` en `sparql_ask`. Elke module die de graaf leest, gebruikt deze; niet `_select` uit de projectie lenen. |
| `graafcontrole.py`, `shacl.py`, `shapes/jas-v2.ttl` | Controle achteraf: klopt de graaf met Postgres? |
| `samenhang.py` | Structuur, annotaties en verwijzingen van één artikel (of het overzicht van een structuurdeel), voor de graafweergave; de bouwstenen (`bronknoop`, `markeringen`, `verwijzingen`) deelt hij met `graaf.py`. |
| `graaf.py` | De complete graaf (`/graaf`): alle regelingen met structuur, verwijzingen en markeringen; structuur en verwijzingen gecachet per `(bwb_id, toestandUrl)`. Ook `lees_bron`: de gecachete bronboom voor leesroutes. |
| `knoopinfo.py` | Wat de kennisgraaf over één knoop weet (`/knoop`), voor de inspector van de graaf. |
| `werkgebieden.py` (router), `werkgebied_store.py`, `werkgebied_contracts.py`, `werkgebied_inventaris.py`, `werkgebied_werkvoorraad.py` | Werkgebieden: bronselecties, revisies, audit, de inventaris en de annotatie-werkvoorraad. Elke store vraagt het werkgebied via `werkgebied_store.werkgebied_rij` (404 via `niet_gevonden`) en toetst een revisie met `toets_revisie`; een bepaling opnemen verifieert `werkgebieden.geverifieerde_bron`. |
| `werkgebied_export.py`, `werkgebied_rapport.py`, `bepaling_graaf.py`, `markdown_opmaak.py`, `pdf_opmaak.py`, `pdf_zetwerk.py`, `fonts/` | Het hele werkgebied als één rapport (ADR-009; `bepaling_graaf` is de graaflezing die het deelt met het paneel bij een antwoord): `werkgebied_rapport` is het contract en de tekstlaag, `werkgebied_export` leest de stand en vult het; de gedeelde PDF-opmaak met ingesloten lettertypen. |
| `werkgebied_herleiding.py`, `werkgebied_toets.py` | De herleiding van elk resultaat tot zijn bron (G4) en de werkgebiedtoets per aspect van de kwaliteitsrubriek (G5); afgeleid, niet opgeslagen. |
| `werkgebied_deelvragen.py` | Deelvragen: opslag, voorstellen van Lex, koppelingen en de dekkingscheck. |
| `begrippen.py` (router), `begrip_store.py`, `begrip_contracts.py` | Begrippen: inhoud, koppelingen met bewijsstand, actualiteit, de accorderingspoort, revisies en export. |
| `begrippen_runs.py` (router), `begrippen_run_store.py`, `begrippen_run_contracts.py`, `begrip_manifest.py` | Voorstellen van Lex: manifest voor de begrippenketen, runs, betekenisgroepen en besluiten. |
| `begrip_voorstellen.py` (router), `begrip_voorstel_store.py`, `begrip_voorstel_contracts.py` | Lex naast de kaart: kaartruns en voorstellen per veld, overnemen en afwijzen. |
| `bronnen_runs.py` (router), `bronnen_run_store.py`, `bronnen_run_contracts.py` | Bronnen vinden met Lex: runs van de ontdekmethoden, kandidaatbepalingen en hun besluiten. |
| `runs.py` | De statusmachine van de drie runsoorten (bronnen-, begrippen- en kaartruns): `VERLOPEN`, de status voor de client, en `loopt`/`mislukt` als één conditionele UPDATE, zodat een klare run nooit meer verandert. |
| `bronselectie.py`, `bronselectie_contracts.py` (routes in `bronnen_runs.py`) | Bronselectie per deelvraag: voortgang, besluiten per deelvraag, de volgende deelvraag en het overzicht. |
| `begrip_onderhoud.py` (router), `begrip_onderhoud_store.py`, `begrip_onderhoud_contracts.py` | Onderhoud van begrippen: herbeoordelingen, opvolgers, herkoppelen, bevestigen en dekking. |
| `begrip_relaties.py` (router), `begrip_relatie_store.py`, `begrip_relatie_contracts.py` | Begripsrelaties (voorstellen uit de keten, vastleggen, afwijzen, doorwerking) en opvolging: nieuwe betekenis, combineren. |
| `begrip_projectie.py`, `shapes/nl-sbb-1.0.0.ttl`, `shapes/begrippen-wa.ttl` | Begrippen naar de kennisgraaf (NL-SBB), conformiteit per begrip en de Turtle-export. |
| `begrippen_overzicht.py` (router) | Begrippen over werkgebieden heen: zoeken, verifiëren voor Lex, één begrip. |
| `scenarios.py` (router), `scenario_store.py`, `scenario_contracts.py`, `scenario_controle.py`, `scenario_naspelen.py`, `scenario_voorstel.py` | Juridische scenario's (G10b): stappen met toestand, rechtsfeit en rechtsgevolgen, verwijzingen met `bestaat`, één happy scenario, accorderen, revisies en audit; de controle van 1e en §3.6.1, de signalen van 3c, het naspelen en het stapvoorstel uit de relaties (G10e). |
| `regels.py` (router), `regel_store.py`, `regel_contracts.py`, `regeltekst.py` | Afleidingsregels (ADR-018): regels met gevallen, dragers met bewijsstand, de poort, de afgeleide regeltekst, de hiërarchie en parameterwaarden. |
| `regel_kaart.py` (router), `regel_kaart_store.py`, `regel_kaart_contracts.py` | Lex werkt een regel uit (ADR-021 bijlage B): kaartruns en voorstellen per blok (gevallen, uitleg, toelichting, interpretatie, voorbeelden), overnemen via `regel_store._gewijzigd_in` en afwijzen. |
| `regel_rekenen.py`, `jas_operatoren.py` | De evaluator (G16 stap 2, besluit V5): rekent de voorbeelden van een regel na, puur en zonder opslag; de operatoren zijn gegenereerd uit de skill (`operatoren.json`). Zie §*Afleidingsregels*. |
| `delegaties.py` (router), `delegatie_store.py`, `delegatie_contracts.py` | Delegaties (ADR-016 §A5): één lopende per gebruiker en één regie per werkgebied, hartslag en afronden. |
| `werkplaats.py` (router), `werkplaats_store.py` + `bronmodel.werkplaats` | De werkplaats: onderdelen met een eigenaar, versies die alleen aangroeien, poort 1 bij elke opslag, audit en beleid. |
| `documenten.py` (router), `documenten_store.py`, `documenten_extractie.py` | Eigen documenten (ADR-019): upload, controle, extractie per pagina in een eigen proces, fulltext, gebruik per gesprek, verwijderen met grafsteen, bewaartaak, audit. |
| `document_verwijzingen.py` + `bronmodel.wetsverwijzingen` | De wetsverwijzingen in een document (plan kennis-retrieval X1a): na het verwerken herkend, zonder model, per chunk in `document_verwijzingen` met bronnode en status; zonder graaf later opnieuw (`herken_open` in de bewaartaak). X1b: zoektreffers en pagina's dragen `noemt` (`noemt_per_chunk`, `noemt_per_pagina`), en `GET /v1/documenten/noemt` geeft de passages die een bepaling of een deel eronder noemen (`documenten_store.passages_die_noemen`, hetzelfde bereik als zoeken). X1c: de status `niet_in_regeling` (regeling in de graaf, artikel niet: vernummerd of geschrapt) naast `vervallen` (`KLOPT_NIET`); elk document onthoudt de graafstand waartegen het getoetst is (`documenten.verwijzingen_graaf`, een hash over de regelingen en hun toestand), en `herken_open` toetst opnieuw na een import die een toestand verandert; de kennisbank noemt per stuk `verwijzingen: {aantal, kloppen_niet, getoetst}` (`tellingen`). Meting: `scripts/meet_noemt_ketens.py`. |
| `kennisbank.py` (router en store) | De kennisbank (ADR-019 plan fase 5, 5f): stukken met scope `platform` in het documentdomein; uploaden, versies, intrekken. |
| `kennisvoorstellen.py` (router en store) | Kennisvoorstellen (plan contenttoets-bronnen): behouden op beleid bij *niet in de bron* maakt een voorstel van de bron met herkomst (alleen het citaat), samengevoegd per bron zolang het open is, en het toetsbesluit `behouden` in dezelfde transactie; een beheerder met 2FA beslist, nooit een indiener (403 `vier_ogen`); append-only audit. Een gepubliceerde regeling wordt *opgenomen in de graaf* met de link naar de PR op de importlijst. Een document als bron (T2): alleen van de indiener zelf (403 `niet_eigenaar`, ook bij een gedeeld document van een ander), klaar, niet al in de kennisbank (409 `al_in_kennisbank`), samengevoegd op de sha256; een ander dan de eerste indiener ziet van een samengevoegd voorstel niet het document, de bestandsnaam of de andere indieners; verwijderen van het document wist de passages in open voorstellen; na de vrijgave leest de beheerder het (`…/paginas`, `…/bestand`, 2FA, `document-gelezen` in de audit). Opnemen (T3, `neem_op`): in één transactie onder het slot van het voorstel een kopie via `documenten_store.bewaar` met `Kennisstuk.voorstel` (kolom `documenten.kennisvoorstel_id`), eventueel `vervangt`; `aanvulling` vraagt de indiener om aan te vullen (`PATCH /v1/kennisvoorstellen/{id}`, weer `ingediend`). Actueel houden (T5, P7): `documenten.kennis_eigenaar` en `herbeoordelen_op` (`documenten_store.herbeoordelen_op`: een jaar na opname zonder einddatum), `POST /v1/admin/kennisbank/{id}/herbeoordeeld`. Achter `DOCUMENTEN`; niet in `agent_toegang.TOEGESTAAN`. Het toetsbesluit `behouden` zet alleen deze route (422 `via_voorstel`), en zolang het voorstel open is ligt het vast (409 `behouden_op_beleid`). Na een besluit mag dezelfde bevinding opnieuw: de oude herkomst gaat naar `kennisvoorstel_herkomst_archief` (audit `herkomst-gearchiveerd`) en het besloten voorstel blijft haar tonen. |
| `artefact_versies.py` | Versies van artefacten: de momentopname bij een beurt van Lex, en de routes om ze te lezen. |
| `annotatie_statistiek.py`, `scripts/statistiek.py` | Reviewstatistiek over de elementen: uitkomst per klasse en per model, klasse-verschuivingen, aandacht tegenover correctie. |
| `jas_klassen.py`, `validation.py` | De dertien JAS-klassen, volgorde en kleuren (canoniek); `GELDIGE_JAS_KLASSEN`, `JAS_KLASSE_KLEUREN`, `jas_sorteersleutel`. |
| `ratelimit.py` | In-process rate limit per client. |
| `grenzen.py` | `INT4_MAX`: de bovengrens voor een getal uit een verzoek dat een `Integer`-kolom of een `OFFSET` in gaat (anders een 500 van de driver). Een nieuwe `offset`, `pagina` of teller krijgt `le=INT4_MAX`. |
| `observability.py` | JSON-logging en OpenTelemetry. |

## Projectie naar de kennisgraaf

`graaf_projectie_v2.py`. Named graph `urn:jas:graph:v2:<laag-id>`, register
`urn:jas:graph:register:v2`. De API is de enige schrijver onder `urn:jas:`; graph-qa leest alleen.

- **Direct na de commit.** Elke laagwijziging loopt via `_raak`, die de laag op de verbinding
  noteert; `schrijftransactie` roept ná een geslaagde commit `na_mutatie` aan, die op de achtergrond
  projecteert. Een geweigerde mutatie (409/412) projecteert dus niets, en een haperende GraphDB laat
  de beslissing van een jurist niet falen.
- **De lus is het vangnet** (`lus`, interval `JAS_PROJECTIE_INTERVAL`). `reconcile` vergelijkt de
  revisies die **in de graaf** staan met Postgres, zodat ook een lege GraphDB na een herstart wordt
  opgemerkt en opnieuw gevuld, ruimt verweesde projecties op (na een hercontrole onder het
  schrijfslot) en zet de vocabulaire neer als die ontbreekt. Elke tiende ronde logt hij de lichte
  graafcontrole (`annotatie_graaf_afwijking`, voor Grafana). Dezelfde controle meldt uit Postgres de begrippen
  zonder dragende passage (`begrippen_zonder_passage`, logregel met die naam): een wees van vóór de regel "geen begrip
  zonder annotatie", diagnostisch en buiten `in_orde`. Lex toont zo'n begrip niet als vastgelegd begrip.
- **Rekenwerk met rdflib gaat via `asyncio.to_thread`** – bouwen, serialiseren, parsen, isomorfie, SHACL.
  Het is pure Python, en de lus deelt de event loop met elk verzoek: synchroon hield één ronde van de
  lichte graafcontrole ruim een halve minuut de hele api vast (acceptatie, 28 okt 2026: 504's op elk
  scherm). `test_het_rdflib_werk_draait_niet_op_de_event_loop` bewaakt dat.
- **`projecteer`** neemt een rij-lock op de laag en een lock per laag in het proces, en schrijft
  `geprojecteerd_revisie` pas na een geslaagde `PUT` plus registerupdate.
- **Invarianten** (getest, en gecontroleerd door `graafcontrole.py`): geen subject onder `urn:bwb:`,
  geen `urn:bwb-ns:`-predicaat en geen schema-axioma's (domain/range/subClassOf/sameAs) in een
  `urn:jas:graph:*`. Anders duikt een annotatie op als wettekst in de queries, de similarity-index of
  de bronnencontrole van Lex.
- **Herkomst in RDF.** `bouw_graaf` zet per element een `prov:Activity` voor de run (model als
  `prov:SoftwareAgent`) en de beoordelingen erbij.
- **Graafcontrole per laag** (`graafcontrole.controleer_laag`, via `GET /v1/annotatie/elementen/{id}/graaf`
  voor elke actieve gebruiker): dezelfde toetsen als hieronder voor één laag (`_controleer_laag` is
  gedeeld), zonder verweesde graphs en invarianten. Het endpoint geeft er de Turtle van het element
  bij, gebouwd met `bouw_graaf` – het technisch detail in de werkplek.
- **Graafcontrole** (`GET /v1/admin/annotatie/graafcontrole`, alleen lezend): consistentie
  (register, revisies, verweesde graphs), bouw (opgehaalde graph isomorf met `bouw_graaf` uit de
  Postgres-stand), SHACL per niveau (`rdf`/`jas_model`) en de invarianten. Een laag die nog niet
  geprojecteerd is heet achterstand, geen afwijking. Een onbereikbare graaf levert
  `graaf_beschikbaar: false` en `in_orde: null`, nooit "in orde". SHACL draait nooit in het
  schrijfpad; zonder pyshacl geeft `shacl.valideer` `beschikbaar: False`.

## Harde regels per onderdeel

De uitleg per onderdeel staat onder dezelfde kop in [`docs/componenten/api.md`](../docs/componenten/api.md).

- **Annotaties: bronnodes.** Eén globaal schrijfslot (`schrijftransactie`), geen process-local locks. Een
  revisietoets geeft 412, een andere bronstand 409. De api toetst de ankers zelf (`valideer`). Een nieuwe lezer van
  de elementtabel volgt `NIET_ACTUEEL`/`is_vervangen`; de lifecycles staan alleen in `annotatie_v2_contracts`
  (drift-test). Zoeken verifieert tegen Postgres. `jas_relaties.py`, `verklaringen.json` en `jas-vocabulaire.ttl`
  zijn gegenereerd: niet met de hand bewerken.
- **Werkgebieden.** Eén schrijfpad `werkgebied_store._gewijzigd`: rij-lock, `verwachte_revisie` (412), audit. Een
  nieuwe tabel met `werkgebied_id` of `begrip_id` hoort in `WERKGEBIED_TABELLEN` (bewaakt door
  `tests/test_werkgebied_verwijderen.py`). Leesroutes gebruiken `werkgebieden.lees_bron`, vastleggen `resolve_bron`.
  Lees `annotatie_v2_snapshots` nooit zonder filter.
- **Begrippen.** Geen begrip zonder grondslag: `toets_passage`, 409 `laatste_passage`. Wissen loopt via
  `BEGRIP_TABELLEN`. Accorderen alleen door de poort (409 `poort`). Een id-voorvoegsel is minstens 6 tekens; bij
  meer kandidaten 409 `voorvoegsel_niet_uniek`, nooit een gok.
- **Voorstellen van Lex en Lex naast de kaart.** Wat niet kan, staat in `overgeslagen`, nooit stil weg. Een voorstel
  wordt nooit stil overgenomen: overnemen, aanpassen en afwijzen gaat per veld.
- **Onderhoud, relaties en opvolging.** Een vervangen begrip telt niet in dekking en herbeoordeling. `opvolging` kan
  niet met de hand (422); een dubbele actieve relatie geeft 409; de opvolger verwijderen herstelt de voorganger
  (`_herstel_voorgangers`).
- **Begrippen naar de kennisgraaf, generiek, lezen.** De api is de enige schrijver van de projectie. Conformiteit is
  diagnostisch en telt niet in `in_orde`. Een generiek begrip wordt gebruikt zonder kopie; de passages blijven per
  werkgebied. Lex leest begrippen alleen via de verificatie van de api.
- **Afleidingsregels en open punten.** Het patroon van de begrippen (stijl C). Open punten van een voorganger tellen
  in de poort; het open punt en zijn besluitroute zijn van `open_punt_store`. Het agent-token maakt alleen een punt
  met herkomst `lex` (403), en een punt van Lex zet een geaccordeerde regel niet terug naar concept.
- **Validatiegevallen, herleiding, werkgebiedtoets, werkvoortgang.** Alleen lezen voor Lex, en `…/besluit` staat
  nooit in `agent_toegang.TOEGESTAAN` (`…/stap` wel). De herleiding heeft een vast aantal queries
  (`test_geen_query_per_koppeling`). Een ontbrekende controle hoort in de store van het object, niet in de toets.
- **Juridische scenario's.** Stijl C; revisie en audit zoals bij werkgebieden.
- **Bronnen vinden, deelvragen, bronselectie per deelvraag.** Idempotent op (werkgebied, invoer); besluiten lopen
  alleen via de bronselectie per deelvraag; een uitgesloten kandidaat komt niet terug. Een actieve deelvraag hoort
  bij de scope en loopt door `_gewijzigd`. De stand van de bronselectie staat bij de api, niet in het gesprek.
- **Delegaties.** Eén lopende delegatie per gebruiker en één regie per werkgebied (partiële unieke indexen). Zonder
  hartslag binnen `VERWEESD_NA` telt een delegatie als mislukt.
- **De werkplaats.** Versies groeien alleen aan. Vraag `werkplaats_store.bruikbaar`, geen eigen regel. Audit en logs
  dragen geen inhoud of naam.
- **Eigen documenten.** Het privédocument van een ander is een 404. De extractie draait in een eigen proces en
  importeert niets uit `app`; elk proces start via `_in_proces` (de pool van `MAX_PROCESSEN`), nooit via `to_thread`, en
  rekenwerk over de tekst draait niet op de event loop. Een bewaren dat samen met iets anders moet slagen (delen, een
  voorstel opnemen), loopt via `bewaar` in de transactie van de aanroeper. Wijzig je de normalisatie of de index,
  verhoog dan `VERSIE`/`INDEX_VERSIE`. Een nieuwe tabel met `document_id` hoort in `_wis_inhoud`. `document_audit` is append-only, zonder inhoud.
- **Versies van artefacten.** Een mislukte opname laat het bericht landen; idempotent op (`run_id`, `sleutel`).
- **Gesprekken.** Een veld dat graph-qa meestuurt, moet in `BerichtInvoer` staan (drift-test). `run_id` is
  idempotent (SAVEPOINT en de unieke index).
- **Login, registratie, 2FA.** Een TOTP-code geldt één keer (voorwaardelijke UPDATE). Er blijft altijd een actieve
  beheerder (`_beheerdersslot`). Bij een openstaande registratie zegt `aanvraag_open` alleen iets bij het juiste
  wachtwoord.
- **Tokenbudget.** Verbruik is een journaal, de stand een som; het budget volgt alleen uit de rol; wijzigen vraagt
  `beheerder_met_2fa`.
- **Plugins, bronconnectors, modelkeuzes.** Welke er bestaan, staat in de code (`bronmodel`); ontbreekt de rij, dan
  is het uit of geldt de standaard. Een PUT vraagt `beheerder_met_2fa` en gaat niet via de admin-MCP.
- **Een nieuwe aanroep vanuit graph-qa** hoort in `agent_toegang.TOEGESTAAN` (`tests/poort/test_agent_toegang.py`).

## Schema

Er is geen Alembic. `db.bouw_schema` draait bij de start, onder een advisory lock zodat replica's op elkaar wachten:
`db.create_all` maakt **ontbrekende tabellen** aan;
`db.reconcile_schema` voegt daarna **ontbrekende kolommen** toe (`ALTER TABLE … ADD COLUMN`, mét
`server_default`) en maakt **ontbrekende indexen** aan (`checkfirst`). Nooit droppen of van type
wisselen: dat is een bewuste ingreep, die als benoemde uitzondering in `reconcile_schema` staat (nu: de oude
budgetkolommen, de NOT NULL van `werkgebied_id` voor generieke begrippen, en `werkgebieden.gearchiveerd` en
`begrippen.verwijderd`, waarvan de start eerst de gemarkeerde rijen wist). Declareer een nieuwe kolom dus altijd in de
`Table` in `db.py`; zonder die declaratie kent SQLAlchemy Core haar niet, ook als ze in de database
bestaat. `_na_kolom` vult een nieuw toegevoegde kolom waar de waarde al elders stond (nu
`gesprek_berichten.run_id` uit `inhoud`, en `werkgebieden.praktijkvoorbeelden` uit het oude veld).

Portable types: `JSON` wordt `JSONB` op Postgres; datetimes zijn tz-aware (`db.aware` repareert
naïeve SQLite-waarden). Een in-memory SQLite-URL krijgt een `StaticPool`. Let op: in-memory SQLite
deelt één verbinding, dus twee gelijktijdige requests zijn daarop niet te testen.

## Garanties (niet aan tornen)

- **Identiteit uit `X-User-Id`.** Gesprekken zijn per gebruiker gescopet (404 op
  andermans id, lekt niet). De header is vertrouwd omdat alleen de BFF en graph-qa hem zetten – zie
  §*Uitrol* voor wat een publieke ingress daarmee doet.
- **De admin-laag is altijd auth-plichtig.** Geen `AUTH_REQUIRED`-bypass; zonder admin-tokens is
  alles 401. De plaintext-API-key komt nooit terug (alleen `api_key_set`); opslaan vraagt een
  Fernet-master-key.
- **Append-only audit.** Elke annotatie-actie schrijft auditregels; de tijdlijn is `ORDER BY id`.
- **JAS-klassen zijn canoniek**: `validation.GELDIGE_JAS_KLASSEN`, gevoed door `jas_klassen.py`.
  Verzin er geen bij. `tests/test_jas_kleuren_drift.py` bewaakt dat `frontend/lib/jas.ts` dezelfde
  kleuren draagt.
- **De API toetst zelf wat hij vastlegt**, want hij is de laatste partij die iets kan tegenhouden.
  Hij doet de juridische interpretatie niet over: of een fragment letterlijk in de wet staat, toetst
  graph-qa. De API toetst de samenhang van anker, fragment en bron.
- **Een projectie laat nooit een beslissing falen.** GraphDB-fouten in het projectiepad worden
  gelogd en ingehaald door de lus; zoeken en graafcontrole melden onvolledigheid expliciet.
- **Secrets zijn bestanden** (`*_FILE`), nooit plain env in productie.
- **Log nooit tokens, secrets of prompt-inhoud.**

## Observability

`app/observability.py`: gestructureerde JSON-logging (`ts/niveau/categorie/bericht/…velden`,
secret-redactie, `LOG_LEVEL`/`LOG_FORMAT`) plus OpenTelemetry, gated op
`OTEL_EXPORTER_OTLP_ENDPOINT`. `setup()` draait vroeg in `main.py`; `RequestContextMiddleware`
(pure ASGI) zet een `X-Request-Id` en logt per request. `get_tracer()`/`get_meter()` geven no-op-shims
zonder de `otel`-extra, dus code mag onvoorwaardelijk spans en metrics maken. Zie
`docs/observability.md`.

## Commando's

```bash
cd api
uv sync --extra llm --extra dev
uv run --env-file .env uvicorn app.main:app --reload --port 3000   # --env-file is verplicht
uv run pytest -q                                                    # fakes, in-memory SQLite
```

Pre-commit: `uv run --extra dev --extra llm --extra otel --locked --no-build pytest -q` – dat draait CI
(`api-docker-publish.yml`) vóór de build.

Twee testsets draaien alleen met een echte database: `test_annotatie_v2_postgres.py` en
`test_projector_v2_integration.py` vragen `ANNOTATIE_TEST_DSN` (asyncpg-URL; elke test krijgt een
eigen schema), de laatste ook `ANNOTATIE_TEST_GRAPHDB_URL`. Raak je het schrijfslot, de revisies of
de projectie, draai ze dan: SQLite kent de rij-locks en de transactie-abort van Postgres niet.
De poort draait de eerste op Postgres en de tweede tegen een nagebootste GraphDB (rdflib). Tegen een echte GraphDB 11.4
draait `test_projector_v2_integration.py` in `.github/workflows/projectie-graphdb.yml`: na elke merge die de api of het
bronmodel raakt, en met de hand. Die job leest de licentie uit de environment `acceptatie` en draait nooit op een PR;
`tests/poort/test_projectie_graphdb.py` bewaakt dat. De races van de domeinen met een slot staan in
`test_races_postgres*.py` (Lex Bench §20.5 stap 3).

Image bouwen vanaf de **projectroot** (het image neemt `packages/bronmodel` mee):
`docker build -f api/Dockerfile -t wetsanalyse-api .`

## Uitrol

De API draait als container app `<appName>-api` (`deploy/azure/main.bicep`), `maxReplicas: 3`,
non-root. Postgres is een eigen dienst (Azure PostgreSQL Flexible Server), zodat een
image-redeploy de database nooit raakt; bij een cold start overbrugt `_init_db_met_retry` de
wachttijd (`WETSANALYSE_DB_CONNECT_RETRIES`/`_BACKOFF`). `GRAPHDB_URL` wijst naar de interne GraphDB
van dezelfde straat. De verwerking is stateless per request, dus horizontaal schalen is veilig:
de v2-schrijfacties serialiseren op de database, niet in het proces.

**Ingress per straat** (`apiExtern`, default `false`):

- **productie** – intern, alleen bereikbaar binnen de container-apps-omgeving.
- **acceptatie** – publiek (`--api-extern` in `azure-infra.yml`), zodat de admin-MCP bij
  `/v1/admin/*` kan.

> De ingress zit vóór de hele app. Publiek betekent ook `/v1/annotatie`, `/v1/gesprekken`,
> `/v1/auth`, `/v1/berichten` en `/v1/feedback`, en daarmee valt de aanname onder `X-User-Id` weg:
> wie een client-token heeft, kiest zijn eigen identiteit. Op acceptatie is dat een bewuste
> afweging (proefdata); op productie niet. Een guard in `poort.yml` bewaakt dat de default `false`
> blijft en dat `--api-extern` alleen achter de acceptatie-conditie staat.
>
> `apiInternalUrl` is afgeleid van `ingress.fqdn`, en die wordt bij een publieke ingress
> `<app>.<domein>` in plaats van `<app>.internal.<domein>`. Frontend en graph-qa lopen dan via het
> publieke endpoint. Moet dit ooit naar productie, laat die twee dan eerst op de app-naam praten.

**Secrets.** De bicep zet ze als container-app-secrets en mount ze als bestanden onder
`/run/secrets/` (`llm_api_key`, `llm_config_secret`, `api_tokens`, `admin_tokens`, `database_url`).
`azure-infra.yml` roteert ze niet: GitHub environment-secret (`WA_*`) → wat er in Azure draait →
anders vers genereren. `llm-config-secret` is de Fernet-sleutel voor de API-keys van modelprofielen
én de 2FA-secrets; genereer je hem opnieuw, dan zijn alle opgeslagen keys en 2FA-inschrijvingen
onleesbaar. De job faalt bij een ontbrekend secret en wacht na het uitrollen tot elke app een gezonde
revisie draait.

Troubleshooting van de uitrol staat in [`README.md`](README.md#troubleshooting).

## Misbruik- en kostenbeheersing

Knoppen via env (0 = uit; defaults in de README): `WETSANALYSE_RATE_LIMIT_MAX`/`_WINDOW` (per
client → 429), `WETSANALYSE_ADMIN_TEST_RATE_MAX`/`_WINDOW` (krappe limiet op de verbindingstest, die
een betaalde LLM-call doet achter alleen het admin-token), `WETSANALYSE_LLM_MAX_CONCURRENCY` en
`WETSANALYSE_LLM_TIMEOUT_S`. De testfout is gesaniteerd: een vaste melding in de respons, de ruwe
providerfout alleen in het serverlog. De rate-limiter is begrensd (sweep + harde cap van 10.000
sleutels, fail-closed), zodat aanvaller-gekozen sleutels via de publieke login-route het geheugen
niet vullen. `POST /v1/auth/registratie` heeft een eigen rate limit.

De inlogrem op `/v1/auth/verify` telt alleen **missers** (fout wachtwoord, foute code), per (client-IP, userid),
plus een globale teller op twintig keer die grens. Het IP komt uit `X-Client-IP`, en alleen van de client
`frontend` (`IP_VERTROUWD` in `routers/auth.py`); de BFF leest het in `frontend/lib/clientIp.ts`. Zonder
vertrouwd IP remt hij op de userid alleen. Zo sluiten de missers van een ander de echte gebruiker niet buiten.

De tellers staan in het geheugen van elke uvicorn-worker. De remmen tegen raden (login, wachtwoord en 2FA,
registratie) delen hun grens daarom door `WEB_CONCURRENCY` (naar boven afgerond, minimaal 1; `_per_worker` in
`ratelimit.py`), zodat 2 of 4 workers samen niet 2–4× zoveel pogingen toelaten. Over replica's heen telt elke
replica apart.
