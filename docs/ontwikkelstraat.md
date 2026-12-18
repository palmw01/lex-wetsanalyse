# Ontwikkelstraat – uitrollen, de poort en de kwaliteitsmeting

Hoe code van een branch naar acceptatie en productie gaat, wat de verplichte check `poort` toetst, wat het
kwaliteitsrapport meet en hoe de infra wordt beheerd. De werkinstructie (wat je bij een wijziging moet doen) staat
kort in de root-[`CLAUDE.md`](../CLAUDE.md) §*Uitrollen en de poort*; de runbooks, secrets en de inrichting van de
straten staan in [`deploy/azure/README.md`](../deploy/azure/README.md). Tot 12 dec 2026 stond deze tekst in de
root-`CLAUDE.md`; hij is letterlijk verhuisd. Bij twijfel zijn de workflows in `.github/workflows/` leidend.

## De straten

**Azure is het enige uitrolpad; er is geen dev-omgeving.** Acceptatie is de proeftuin: wie een
wijziging wil proberen, merget naar `master` en kijkt op acceptatie. Twee straten, elk een
zelfstandige omgeving (eigen PostgreSQL, GraphDB, importer, api, graph-qa, frontend, collector):

| straat | wanneer | `appName` | poort ervoor |
|---|---|---|---|
| **acceptatie** | elke merge naar `master` | `wetsanalyse` | geen – automatisch |
| **productie** | een tag `v*` | `wetsanalyse-prd` | required reviewer op de GitHub-environment |

**Beide straten staan in dezelfde resource group `rg-wetsanalyse`.** De service principal is
Contributor op die groep en mag er geen tweede aanmaken, dus scheiden gebeurt via `appName` – de
bicep is daar volledig op geparametriseerd. Gevolgen om te kennen: geen RBAC-scheiding tussen de
straten, `afbreken` haalt ze allebei weg, en kosten scheid je via de tag `straat: <appName>` die op
elke resource staat. De `opruimen`-actie kent beide straten via de repo-vars `ACCEPTATIE_APP_NAME`
en `PRODUCTIE_APP_NAME` – een derde straat hoort daar ook in, anders ruimt hij die op als wees.
Details, inrichting en runbooks: **`deploy/azure/README.md`**.

## Workflows

| workflow | trigger | wat hij doet |
|---|---|---|
| `api-`, `frontend-`, `graph-qa-`, `bwb-import-docker-publish.yml` | push naar `master` (padgefilterd, `*.md` uitgezonderd), `workflow_dispatch` | tests + pip-audit/npm-audit → build naar GHCR → Trivy-gate (HIGH/CRITICAL) → `deploy`-job: image-swap op **digest** naar acceptatie, wacht tot de revisie draait. bwb-import werkt de jobs `bwb-import` en `graafwacht` bij, graph-qa ook de `eval`-job. Luisteren niet op tags. Een `--ignore-vuln` in pip-audit draagt een einddatum (`uiterlijk <dag> <maand> <jaar>`); is die voorbij, dan maakt `tests/poort/test_audituitzonderingen_verlopen.py` de poort rood. |
| `promote.yml` | tag `v*` | bouwt niets: neemt de digests over die op acceptatie draaien, toetst per image het OCI-label `org.opencontainers.image.revision` tegen de getagde commit, rolt uit naar productie, wacht op gezonde revisies, zet de GHCR-tags `prd`/`prd-vorige` en verzet de branch `release/prd`. |
| `rollback.yml` | handmatig | toont de revisies van `api`, `frontend` of `graph-qa` in een straat; met `revisie` ingevuld zet hij het image van die revisie terug (een image-swap, geen `revision activate`) en wacht tot hij draait. Achter dezelfde environment-poort als een uitrol. |
| `azure-infra.yml` | handmatig | de enige die resources aanmaakt, wijzigt of verwijdert (bicep) – zie hieronder. |
| `poort.yml` | pull request en push naar `master` | de verplichte check `poort`, en het kwaliteitsrapport – zie hieronder. |
| `acceptatie-keten.yml` | na elke geslaagde publish van api, frontend of graph-qa op `master`, of handmatig | het ketenscenario op acceptatie zonder model: met het accounttoken (`WA_ACC_TOKEN`) via de BFF een werkgebied en een gesprek maken, teruglezen en precies die weer opruimen. Zonder token wordt de job overgeslagen, niet groen; nooit op een PR (`tests/poort/test_acceptatie_keten.py`). |
| `projectie-graphdb.yml` | push naar `master` (padgefilterd op de api en `packages/bronmodel/`), handmatig | de projectie van de annotatielagen tegen een echte GraphDB (dezelfde versie als `main.bicep`, met de licentie uit de environment `acceptatie`); nooit op een PR (`tests/poort/test_projectie_graphdb.py`). |
| `bronnenwacht.yml` | dagelijks (`17 6 * * *`), handmatig | de live-tests van de bronconnectors tegen de echte externe diensten; faalt zichtbaar bij een veranderd contract of `DIENST ONBEREIKBAAR`. |
| `bouwwacht.yml` | elk kwartier (`7,22,37,52`) en na elke `poort`-run | vergelijkt `:latest` per component met master en dispatcht bij achterstand de publish-workflow; mislukte alleen de `deploy`-job, dan draait hij die opnieuw. |
| `ghcr-cleanup.yml` | na elke geslaagde publish, of handmatig (default dry-run) | bewaart per image de vijf nieuwste getagde builds; `latest`, `prd` en `prd-vorige` zijn uitgesloten. |
| `geen-omgevingsgegevens.yml` | PR en push naar `master` | faalt op hostnamen, interne IP's en machinenamen in de repo. |
| `codeql.yml` | PR en push naar `master` (zonder Markdown en `docs/`), wekelijks | CodeQL op Python, TypeScript en de workflows: invoer die zonder filter in een query, pad of commando belandt. Meldingen in de Security-tab en bij de PR; geen verplichte check. |
| `dependabot-auto-merge.yml` | Dependabot-PR | zet auto-merge aan voor patch/minor en de groep `patch-and-minor`; majors wachten op een mens. |

**Productie krijgt het geteste artefact, niet een herbouw.** Een herbouw van dezelfde broncode levert
een ander image op (verse basis-images, verse dependency-resolutie). Daarom bouwt `promote.yml` niets
en toetst hij het revisielabel: een tag die niet overeenkomt met wat acceptatie draait, faalt. De
publish-workflows zijn padgefilterd, dus voor een release moeten alle vier de images van de getagde
commit zijn – het runbook staat in `deploy/azure/README.md`. De credentials, resource group en
`APP_NAME` komen uit de GitHub-environment; de menselijke poort vóór productie zit daar ook, en niet
in een workflow-conditie.

**`prd` en `prd-vorige` beschermen productie tegen de retentie.** `ghcr-cleanup` bewaart alleen de
vijf nieuwste builds; zonder die tags verdwijnt het image onder een draaiende straat en strandt de
volgende replica, herstart of rollback op `MANIFEST_UNKNOWN`. `promote.yml` zet ze pas ná de
health-gate, net als `release/prd` – een aanwijzer naar iets dat niet opkwam liegt.

**Terugrollen verzet de code niet.** `rollback.yml` werkt alleen omdat `main.bicep`
`maxInactiveRevisions: 5` op api, graph-qa en frontend zet; zonder die regel ruimt Azure in
single-revision-modus de oude revisies op. Voeg je een app toe aan de keuzelijst van de workflow, zet
die regel er dan ook op. `master`, de tag en `release/prd` bewegen niet mee: de volgende uitrol brengt
de nieuwere versie weer binnen.

**Een merge die uit `GITHUB_TOKEN` voortkomt bouwt niets, en daar staat een wacht voor.** GitHub
onderdrukt élk event dat door dat token wordt veroorzaakt — dus als `dependabot-auto-merge.yml` de
auto-merge aanzet en GitHub de PR daarna zelf merget, vuurt er géén `push` en géén
`pull_request: closed`, en draait er geen publish-workflow. Een job die op de merge wacht
(`merged == true`) lost dat niet op, want die wordt door dezelfde regel onderdrukt; `poort.yml`
verbiedt dat patroon. **`bouwwacht.yml`** meet daarom de toestand in plaats van op een gebeurtenis te
wachten: het OCI-label `org.opencontainers.image.revision` op `:latest` tegen de commits op master
die de paden van die component raken — en alleen bij achterstand een `workflow_dispatch`. Hij leest
de componenten, images en paden uit de publish-workflows zelf, dus een vijfde component wordt
vanzelf bewaakt, en hij herstart niets waarvan de laatste build op dezelfde commit al mislukte. Het
is ook het vangnet voor elke andere gemiste trigger (een te nauw `paths:`-filter, een run die nooit
startte). Een geslaagde build is nog geen uitrol: valt alleen de `deploy`-job uit (`ServerTimeout` van
Azure), dan klopt `:latest` en draait acceptatie toch de vorige versie. Daarom herstart de wacht die job
hoogstens twee keer, op hetzelfde image, en faalt hij daarna zelf.
Het schema alleen is niet genoeg: GitHub liet in nov 2026 van de 96 geplande runs per dag er 3 à 5 door (in dec 1),
en ook een cron op ongewone minuten komt uren te laat. Daarom start de wacht ook na elke `poort`-run (`workflow_run`;
na een poort-run van Dependabot is het token alleen-lezen en is een geweigerde dispatch een waarschuwing; na elke
andere poort-run blijft het een fout, anders loopt acceptatie stil achter); een Dependabot-merge wordt zo bij de volgende
PR opgemerkt. Een poort-run van een fork-PR start de wacht niet (`head_repository` op de job). De
wacht checkt alleen master uit en neemt niets van de PR over; `tests/poort/test_bouwwacht.py` bewaakt die vorm.

**Eén build per image tegelijk.** De publish-workflows hebben `concurrency` met
`cancel-in-progress: false`: twee builds van hetzelfde image pushen allebei `latest`, de tweede ontagt
de digest van de eerste, `ghcr-cleanup` ruimt die op en de deploy van de eerste faalt op
`MANIFEST_UNKNOWN`.

## De poort

`poort.yml` heeft bewust **geen `paths`-filter**: een verplichte check die door een filter niet
draait, laat een PR voorgoed op "expected" staan. Hij draait **parallel**: per onderdeel een eigen job (api,
graph-qa en de browserregressie in shards, via `scripts/pytest_shard.py` en `scripts/browsertests.mjs`), met
Postgres alleen in de jobs die hem nodig hebben, en daarboven één aggregaatjob met exact de naam `poort` (`if:
always()`): rood als een benodigde job faalt, groen als een job terecht is overgeslagen. Voeg je een job toe, zet hem
dan in de `needs` van `poort`; `tests/poort/test_poort_parallel.py` bewaakt dat. Een wijziging aan `poort.yml` zelf draait alle suites. Bij elke wijziging aan code draait hij
`scripts/kruistests.sh`: het routecontract en de vormtests (`tests/poort/`, alleen stdlib) en alle tests die
buiten hun onderdeel lezen, zodat drift ook rood wordt als alleen de andere kant wijzigt. De hook doet hetzelfde.
De browsertests mocken `/api/**`; een methode- of padfout tussen de lagen vangt alleen dat contract. Daarnaast
bepaalt hij wat de PR raakt en draait alleen die suites (`*.md` telt niet mee, behalve onder `.claude/skills/` en `.claude/lex-agents/`, en
`packages/bronmodel/` triggert api én graph-qa; `scripts/browser*.mjs`, de shardrunner en zijn preloads, de frontend). De frontend draait naast vitest/lint/typecheck een
Playwright-browserregressie (`npm run test:browser`); graph-qa en api draaien tegen een
PostgreSQL-servicecontainer (`RUNSTORE_TEST_DSN`, `ANNOTATIE_TEST_DSN`), zodat de databasetests niet
alleen lokaal bestaan. Daarvóór staan structurele guards:

- geen workflow-job die op `merged == true` wacht;
- elk Python-image met `pip install` verwijdert de vendored pip-SBOM (`pip/_vendor/bom.cdx.json`) of pip zelf –
  Trivy leest die anders als geïnstalleerde pakketten; de toets staat op de vorm, niet op een lijst
  Dockerfiles. De Python-images bouwen hun venv met uv uit de lock (`uv sync --frozen --no-build`) en hebben in de
  runtime geen pip meer; CI installeert met `--locked --no-build` en npm met `--ignore-scripts` (SonarQube F2);
- alle Trivy-poorten hebben één beleid en falen minstens op HIGH;
- `apiExtern` staat default op `false` en wordt alleen op acceptatie gezet;
- inloggen met een accounttoken (`apiTokenLogin`) staat default uit en alleen op acceptatie aan;
- de bronconnectors (`connectoren`, ADR-013: één lijst, één weg naar de env) staan default uit in de bicep; elke straat biedt ze aan sinds 15 nov 2026, het register in de beheertab zet ze aan;
- de regels uit een methode-skill (`skillRegels`, ADR-014 §7, een proefvlag) staan default uit en alleen op acceptatie aan;
- de contenttoets (`contenttoets`, plan contenttoets, een proefvlag) staat default uit en alleen op acceptatie aan;
- de relatievoorstellen uit de annotatieketen (`relatieVoorstellen`, ADR-011, een proefvlag) staan default uit en alleen op
  acceptatie aan;
- de werkplaats van de api (`werkplaats`, ADR-016 deel B) staat default uit en alleen op acceptatie aan;
- de ankerstap (`ankerstap`, plan kennis-retrieval X2a), eigen documenten (`documenten`, ADR-019) en de virusscan
  (`virusscan`, ADR-019; clamd alleen intern) zijn proefvlaggen: default uit en alleen op acceptatie aan;
- testdossiers (`docs/acceptatie/lokaal`) staan niet in de repo;
- GraphDB blijft `external: false`; de proxy staat default uit, alleen op acceptatie, alleen mét
  token, en met een `revisionSuffix` uit de config-hash (secrets zijn niet revisie-scoped, dus een
  configwijziging rolt anders niet uit).

## Het kwaliteitsrapport

De poort meet ook de kwaliteit van de code, maar **als rapport, niet als poort**: de job `kwaliteit`
(`scripts/kwaliteit.py`) houdt niets tegen: `poort` wacht er niet op (`tests/poort/test_kwaliteit.py` bewaakt dat). Hij
meet, vergeleken met de doelbranch:

- **ruff** met de regels uit `ruff.toml`: fouten (pyflakes), bugrisico's (bugbear), beveiligingsrisico's (bandit) en
  complexiteit (mccabe), voor alle Python in de repo; geen stijlregels;
- **testdekking** van api en graph-qa (`pytest-cov` in de shards, `[tool.coverage.run]` in hun `pyproject.toml`) en van
  de frontend (vitest met `--coverage`), alleen voor de suites die de PR draaide; de browserregressie telt niet mee;
- **typefouten** van api en graph-qa: de job `typecheck` draait **mypy** op de PR en op de basis, met de instellingen uit
  `[tool.mypy]` in hun `pyproject.toml` (de gewone modus, zonder tests en gegenereerde bestanden).
- **shellcheck** (de shellscripts en `.githooks/`) en **hadolint** (de Dockerfiles), op de PR en op de basis;
- **ongebruikte code in de frontend** met **knip** (`frontend/knip.json`: bestanden, exports, types, pakketten), in de
  job `frontend`;
- **toegankelijkheid** van elk scherm waarmee een browserscenario eindigt: de preload `scripts/browsertoegankelijkheid.mjs`
  draait axe-core (WCAG 2.2 AA, de regels van `frontend/scripts/axe.mjs`) in elke browsershard en laat nooit een test
  falen. De harde toets blijft `toetsToegankelijkheid` in de scripts die hem aanroepen.

**Wat nieuw is in je eigen wijziging, ruim je op**: de ruff-bevindingen en typefouten onder *Nieuw in deze wijziging*, en de regels
onder *Gewijzigde regels zonder test* krijgen een test (of een reden waarom niet). De bestaande schuld staat er ter
informatie bij; die pak je alleen op als dat de taak is. Het rapport staat in de samenvatting van de run en als artefact
`kwaliteitsrapport` (`kwaliteit.md` en `kwaliteit.json`):

```bash
run=$(gh run list --workflow poort --branch "$(git branch --show-current)" -L1 --json databaseId -q '.[0].databaseId')
gh run download "$run" -n kwaliteitsrapport -D /tmp/kwaliteit && cat /tmp/kwaliteit/kwaliteit.md
```

**SonarQube Cloud is wél een poort** (fase F7, 1 dec 2026): de job `sonar` scant na alle testjobs met hun dekking en
testresultaten, ruff, ESLint en een Trivy-repo-scan (`scripts/sonar_dekking.py`, `sonar-project.properties`), wacht op
de quality gate, en `poort` wacht op `sonar`. Op een push naar master draait de poort daarvoor alle suites. Zie
`docs/architectuur/plan-sonarqube.md`; `tests/poort/test_sonar.py` bewaakt de koppeling.

**Dekking op nieuwe code vóór de push.** De quality gate eist ≥ 80% dekking op nieuwe code, en dat was op 1–2 dec 2026
de enige conditie waarop de job `sonar` faalde (acht rode runs, 53–79%). `scripts/sonar_lokaal.py` meet het lokaal: de
gewijzigde regels die Sonar telt (de uitsluitingen uit `sonar-project.properties`), met alleen de tests die bij de
wijziging horen (`vitest related`; in Python de tests op modulenaam), in seconden tot twee minuten. De pre-push-hook draait
het na de snelle poort, ook met `SKIP_HOOK=1`, als melding die niets tegenhoudt (`SKIP_SONAR=1` slaat het over); los:
`uv run scripts/sonar_lokaal.py` (exit 1 onder de grens). Het is een benadering aan de strenge kant: geen database en
geen browserregressie. `tests/poort/test_sonar_lokaal.py` bewaakt dat de uitsluitingen en de grens die van de gate zijn.

Lokaal hetzelfde rapport, vóór je pusht: `uv run scripts/kwaliteit.py` (dekking alleen als je die lokaal mat; zie de
docstring van het script). Typefouten lokaal: `cd api && uv run --with mypy==2.4.1 mypy` (idem in `tools/graph-qa`). Ze zijn
alleen een rapport: Sonar leest ze niet, dus ze tellen niet in de quality gate (besluit 2 dec 2026).

**CodeQL** (`codeql.yml`) is een tweede, losse beveiligingsanalyse: taint-analyse met de suite `security-extended` op
Python, TypeScript en de workflows zelf. Een rapport in de Security-tab en bij de PR, geen verplichte check.

## Infra

**Infra blijft handmatig.** `azure-infra.yml` (bicep via `deploy/azure/gen-deploy.py`) kiest een
straat en een actie: `wat-if` (default; valideert, maakt niets aan), `deploy`, `afbreken`,
`opruimen`, `vul-graaf`, `eval`, `inventaris`, `telemetrie`, `grafana`, `grafana-afbreken`,
`mcp-proxy-afbreken` en `2fa-herstel` (de 2FA van de enige beheerder wissen als die app én herstelcodes kwijt
is; een eenmalige job, zie `deploy/azure/README.md` §*2FA voor beheerders*). `wat-if` is de default omdat een
deploy GraphDB raakt. Let vooral op de
GraphDB-licentie (`GRAPHDB_LICENSE_B64`), zonder welke de graaf read-only opkomt.

**De applicatie-secrets roteren niet bij een infra-deploy.** `azure-infra.yml` neemt ze over —
GitHub environment-secret (`WA_*`) → wat er in Azure draait → anders vers genereren. Dat is geen
netheid maar noodzaak: `llm-config-secret` is de Fernet-sleutel waarmee de api de API-keys van
modelprofielen én de 2FA-secrets van gebruikers versleutelt.

Twee dingen die die job bewust doet en die je niet moet weghalen: hij **faalt** bij een ontbrekend
secret of var (een overgeslagen stap zou de run groen laten terwijl er niets is uitgerold), en hij
**wacht na het uitrollen tot elke app een gezonde revisie draait**. Dat laatste is nodig omdat
`az deployment group create` al terugkeert zodra de revisie is *aangemaakt*, niet zodra hij draait —
een container die bij het starten crasht bleef anders onopgemerkt. `ScaledToZero` telt daarbij als
gezond: api en graph-qa staan standaard op `minReplicas: 0` (`MIN_REPLICAS_APPS`; de api apart via
`MIN_REPLICAS_API`) en zijn na een deploy zonder verkeer terecht ingeschaald. Dezelfde gate zit in de publish-workflows, `promote.yml` en
`rollback.yml`: het is één composite action (`.github/actions/wacht-op-revisie`, bewaakt door
`tests/poort/test_uitrolpoort.py`), die daarna een rooktest doet op de keten (`/api/health?keten=1`
van de frontend moet de api en graph-qa bereiken, de database van de api moet antwoorden en de graaf moet regelingen
hebben). Geen workflow houdt een eigen kopie van de lus.

**De graaf op Azure is niet-persistent, en vult zichzelf.** GraphDB gebruikt memory-mapped files en
kan daarom geen netwerkschijf gebruiken; de graaf is echter volledig reproduceerbaar uit overheid.nl.
Drie mechanismen houden hem gevuld:

- `azure-infra.yml` start de import-job na elke `deploy`;
- `<appName>-bwb-import` draait wekelijks (maandag 03:00 UTC) via een cron-trigger in de bicep;
- **`<appName>-graafwacht`** peilt elk kwartier met één SPARQL-query (`--alleen-bij-verlies`) en
  importeert alleen bij verlies – dus geen kwartaalbezoek aan overheid.nl. Hij dekt een onverwachte
  herstart van GraphDB, die anders tot de volgende deploy of weekcron een lege graaf zou opleveren
  (Lex antwoordt dan op elke vraag met `Repository inning doesn't exist`).

De uitval is zichtbaar in Grafana (paneel *Graaf weg*, op het logveld `graaf_weg`), en Lex zegt tegen
de jurist wat er speelt in plaats van de kale GraphDB-tekst door te geven. De similarity-index
(`bwb_similarity`) overleeft een herstart evenmin; de importer bouwt hem zelf terug
(`ensure_similarity_index`). Mislukt dat, dan degradeert `semantic_search` naar `search_wetgeving`.

