# wetsanalyse-acceptatie-mcp

Een **stdio-MCP-server** die de webapp op acceptatie bedient zoals een gebruiker dat doet, zodat een
MCP-client (Claude Code) een acceptatietest van begin tot eind kan doen zonder schermen aan te raken.

De acties van de gebruiker lopen via de **BFF**. De MCP wisselt een accounttoken in voor een gewone sessie, dus er gelden
dezelfde controles als voor een gebruiker: sessie, rol, eigenaarschap en tokenbudget. De BFF is ook de
enige publieke weg naar graph-qa. De rendering test dit niet: dat doet Playwright op een gemockte BFF.

`src/client.ts` kent geen MCP, zodat scenario's die later ook los kunnen gebruiken; `src/index.ts` is de
dunne laag met de tools. `src/runruimte.ts` is de vangrail voor verwijderen en het opruimen van een run; `src/keten.ts` is het ketenscenario dat
de workflow `acceptatie-keten` draait (`dist/keten-cli.js`). `src/bron.ts`, `src/graaf.ts`, `src/logs.ts` (via Grafana) en `src/logboek.ts` staan
buiten de BFF: ze dienen de beoordeling en de samenwerking, en doen niets wat een scherm hoort te doen.

De agent-jurist, de agent-gegevensspecialist en de agent-regelspecialist (`.claude/agents/`) gebruiken deze MCP om op
acceptatie samen een wetsanalyse uit te voeren, inclusief echte beslissingen; het scenario staat in
[`docs/acceptatie/wetsanalyse-e2e.md`](../../docs/acceptatie/wetsanalyse-e2e.md), de briefing in
[`docs/acceptatie/briefing-team.md`](../../docs/acceptatie/briefing-team.md).

## Tools

| tool | wat |
|---|---|
| `wie_ben_ik` | het account en de rol, of het token bij het verwachte account hoort (`WETSANALYSE_ACC_ACCOUNT`), en uit welke checkout de MCP draait (branch, commit, achter master) |
| `bff` | één aanroep op een BFF-route; elke status komt terug, met een `trace_id`. Verwijderen gaat langs een vangrail: alleen in de ruimte van een testrun |
| `opruimen` | wist wat een testrun maakte (voorvoegsel `lex-bench-keten · `, `acc-test-` of `Bench `); zonder `bevestig: true` alleen de lijst |
| `lex_start`, `lex_wacht`, `lex_stop` | een beurt van Lex starten, volgen en stoppen; een klik is `intake_actie` of `actie`. `lex_start` bewaart eerst de vraag als user-bericht in het gesprek, zoals de werkplek, zodat wie meekijkt vraag én antwoord ziet (`vraag_bewaren: false` slaat dat over) |
| `werkgebied_lezen` | dossier, dekking, een overzicht van de elementen (tellingen) en de nieuwste audit; met `bron_iri` alleen de elementen van die bepaling en wat eronder valt, met `volledig` alles |
| `weergave_lezen` | de annotatie van één bepaling als lijst (`?vorm=lijst`), om te beoordelen; met `vorm: "skelet"` alleen het skelet per afleidingsregel en wat het mist |
| `annotatie_lezen` | één element met klasse, ankers, bron en graaf |
| `begrip_lezen` | een begrip met revisies (`vorm: "kort"`: alleen de stand), of een overzicht van de begrippen van een werkgebied met meldingen en relaties (`term` filtert, `volledig` geeft alles) |
| `logs_zoek` | de keten op `trace_id`, de logregels op `run_id`, of de fouten; alleen vaste queries |
| `bron_lezen` | de officiële XML en tekst van één artikel of lid, met de toestand en de url |
| `graaf_lezen` | alleen-lezen SPARQL op de kennisgraaf van acceptatie, om te vergelijken met de bron |
| `logboek_aanvullen`, `logboek_lezen` | het gedeelde logboek van een run: alleen aanvullen, en lezen vanaf een stand |
| `bench_opdracht_lezen`, `bench_inleveren` | Lex Bench: de opdracht van een run lezen, en een formulier inleveren met de controle erop |

De tools tot en met `begrip_lezen` nemen optioneel `als: "beheerder"` of `als: "test-analist"` (het analistaccount voor
K10, met `WETSANALYSE_ACC_TOKEN_TEST_ANALIST`); `opruimen` en `wie_ben_ik` ook. `lex_wacht` wacht hooguit 110 seconden; bij `klaar: false`
loopt de run door en vraag je opnieuw met de teruggegeven `vanaf`.

Inloggen met een wachtwoord kan hier niet: de client blokkeert dat. Tokens maken en wachtwoord of 2FA wijzigen
kan evenmin: dat weigert de server voor een sessie uit een accounttoken.

## Routes voor `bff`

De agents vonden de routes en hun body's door te proberen (Termijnen e2e, 20 nov 2026: 404's en vijf 422's). Hier de
routes die het team het meest nodig heeft. Een onbekend `/api/`-pad geeft een 404 als JSON. Elke schrijfroute
vraagt de revisie die je las: een 412 betekent opnieuw lezen. `<wg>` is `/api/werkgebieden/<werkgebied_id>`.

**Annotaties** (`/api/annotatie/v2/…` → api `/v1/annotatie/…`):
- `GET weergave?bron_iri=<iri>&vorm=lijst`: de lagen met hun revisie, de elementen en de relaties van één bepaling
  (dat is `weergave_lezen`).
- `POST elementen/<id>/beslissing`:
  `{"type": "approve" | "reject" | "heropen" | "comment" | "edit", "snapshot_id": "…", "verwachte_revisies": {"<eigenaar_iri>": <laagrevisie>}, "wijziging": {"klasse": "Voorwaarde"}}`.
  `verwachte_revisies` is een object per bronnode, en `klasse` hoort ín `wijziging`. Een onbekend veld is 422.
- `POST lagen/<laag_id>/beslissingen`: `{"verwachte_revisie": n, "snapshot_id": "…", "besluiten": [{"element_id": "…", "type": "approve"}]}`.
  Alles of niets, en één revisie.
- `POST lagen/<laag_id>/status`: `{"status": "geaccordeerd", "verwachte_revisie": n}` (afronden; `afgerond` mag ook).
- `POST relaties`:
  `{"van": {"soort": "element", "id": "…"}, "naar": {"soort": "element", "id": "…"}, "type": "voorwaarde", "volgorde": 1, "verwachte_revisies": {"<eigenaar_iri>": n}}`.
  `soort` is `element`, `impliciet` of `bron`.
- `POST relaties/<id>/beslissing`: `{"type": "approve" | "reject" | "heropen" | "comment", "verwachte_revisies": {…}}`.

**Begrippen** (`<wg>/begrippen…`):
- `GET ?vorm=kort&term=<deel van de naam>` of `?id=<id>`: een smalle lijst.
- `GET /<id>?vorm=kort`: alleen de stand en de poort.
- `PATCH /<id>?vorm=stand`: `{"verwachte_revisie": n, "inhoud": {"definitie": "…"}}`. Alleen de velden die veranderen;
  leegmaken is `""`.
- `PATCH /<id>/koppelingen/<kid>`: `{"verwachte_revisie": n, "beoordeling": "akkoord", "motivatie": "…", "motivatie_aanvullen": true}`.
- `DELETE /<id>/koppelingen/<kid>?verwachte_revisie=n`: een passage losmaken (een bewerking met revisie en audit). De
  vangrail laat dat alleen toe in een werkgebied van de run (het voorvoegsel, door dit account gemaakt).
- `GET /<id>` en `GET /<id>/revisies`: een uniek voorvoegsel van het id (minstens 6 tekens) mag ook.

**Begriprelaties** (`<wg>/relaties…`, niet onder `/begrippen`). Elke schrijfroute kent `?vorm=stand`: de tellingen
plus de ene relatie die je raakte. `?vorm=kort` geeft alleen de tellingen.
- `GET <wg>/relaties?begrip_id=<id>`: de relaties en voorstellen van één begrip.
- `POST <wg>/relaties?vorm=stand`: `{"van_begrip": "…", "naar_begrip": "…", "type": "hierarchie", "toelichting": "…"}`
  of `{"voorstel_id": "R…"}` (een voorstel van Lex overnemen). Bij een hiërarchie is `van` het bredere begrip.
- `POST <wg>/relaties/voorstellen/<voorstel_id>/afwijzen?vorm=stand`: `{"reden": "…"}`. Lex stelt het niet opnieuw voor.
- `POST <wg>/relaties/<relatie_id>/afwijzen?vorm=stand`: `{"reden": "…"}`. Een vastgelegde relatie blijft in de historie.
- `POST <wg>/relaties/<relatie_id>/bevestigen?vorm=stand`: geen body. De relatie klopt nog na een wijziging van een begrip.
- `DELETE <wg>/relaties/<relatie_id>?vorm=stand`: weghalen. Liever afwijzen: dat houdt de historie.

**Werkgebied en bronselectie**:
- `PATCH <wg>/deelvragen/<id>?vorm=deelvraag`: `{"verwachte_revisie": n, "vraag": "…", "status": "actief" | "afgewezen", "reden": "…"}`.
- `POST <wg>/bronselectie/<deelvraag_id>/kandidaten/<kid>?vorm=deelvraag`:
  `{"besluit": "opnemen" | "loskoppelen" | "uitsluiten" | "heropenen", "verwachte_revisie": n, "rol": "analyseren", "bron_iri": "<lid of onderdeel>", "reden": "…"}`.
- `GET <wg>/annotatie-werkvoorraad?bereik=deelvragen&deelvraag_id=<id>`: wat Lex nog moet annoteren.

**Afleidingsregels**: `<wg>/regels…` (ADR-018); de vormen staan in `api/CLAUDE.md` §*Afleidingsregels*.

## Bron, graaf en logboek

**`bron_lezen`** volgt de weg van de importer: de SRU-zoekdienst noemt de toestanden, de repository
(`repository.officiele-overheidspublicaties.nl`) levert de XML. Het geeft één artikel of lid, omdat een hele wet niet in
de context van een agent hoort; het nummer `artikel` is verplicht. Zonder `peildatum` krijg je de nieuwste toestand,
dezelfde die de importer in de graaf zet. De SRU-dienst geeft HTTP 406 bij een geldig antwoord, dus de inhoud beslist
en niet de status. Er is één eerlijke aanroep: een eigen User-Agent, geen tweede poging en geen redirect. Is het
antwoord geen XML, bijvoorbeeld door een botcontrole, dan komt dat terug als fout om te melden, niet om te omzeilen.

De uitvoer van `bron_lezen` en `graaf_lezen` wordt afgekapt op 40.000 tekens.

**`graaf_lezen`** gaat via de MCP-proxy van acceptatie. Alleen `SELECT`, `ASK`, `CONSTRUCT` en `DESCRIBE`; update-woorden
en `SERVICE` worden geweigerd, en zonder `LIMIT` komt er `LIMIT 200` bij (niet bij `ASK`). De controle staat op de tekst, na het
weghalen van literals, IRI's en commentaar, zodat een wettekst met het woord "delete" gewoon kan. Dat houdt een
vergissing tegen en is geen slot: de proxy is dat wel, met zijn token.

**Het logboek** staat in `docs/acceptatie/lokaal/<run>/logboek.md`. Dit is de enige schrijfweg van de agents: ze hebben
geen `Write`, `Edit` of `Bash`, en dat blijft zo. Een shell zou elk bestand kunnen overschrijven en maakt omwegen om de
BFF makkelijk; de MCP legt het pad vast, opent in append-modus, en houdt de run-naam binnen de map. Het schrijft in de
hoofdcheckout, ook als de sessie in een worktree draait, omdat een worktree wordt opgeruimd en het dossier daar niet
staat. Een onenigheid vraagt het argument van elke kant (per rol in `argumenten`: `jurist`, `gegevensspecialist`,
`regelspecialist`, minstens twee), en iets wat op een token lijkt wordt geweigerd.

**Lex Bench** (`src/bench.ts`) gebruikt dezelfde runmap. De coördinator legt er de opdracht van een agent in
(`eval.lex_bench_team … --naar-run`); de agent leest haar met `bench_opdracht_lezen` en levert in met
`bench_inleveren`. Elke poging staat als `inlevering-<n>.json` (nooit overschreven), en de MCP draait er de controle van
Lex Bench op (`uv run python -m eval.lex_bench_inleveren controleer` in `tools/graph-qa`); een geldig formulier wordt
`ingeleverd.json` en ligt dan vast, na vijf pogingen is het aan de coördinator. Zo gaan opdracht en formulier niet door
de context van de coördinator (pilot LB3, bevinding 1). De controle vraagt `uv` op de machine.

## Activeren

Op de straat moet `API_TOKEN_LOGIN` aanstaan; `azure-infra` zet die alleen op acceptatie aan.

1. Tests draaien op het account van de gebruiker zelf. Dat account is echt, dus elke test maakt alleen eigen objecten
   met een voorvoegsel en ruimt alleen die op: zie [`docs/acceptatie/testaccount.md`](../../docs/acceptatie/testaccount.md)
   voor de regels, de vangrail, `opruimen` en het ketenscenario in CI. `WETSANALYSE_ACC_TOKEN_BEHEERDER` is alleen nodig
   om beheerrechten of het verschil tussen rollen te testen.
2. Genereer een token: instellingen → **Beheer** → **API-tokens** → kies bij *Inloggen als*
   het account. Het token is 90 dagen geldig en wordt één keer getoond. Staat `API_TOKEN_LOGIN` uit, dan
   weigert de api het (409).
3. Zet machine-lokaal, in `.claude/settings.local.json` (gitignored):

   ```json
   "env": {
     "WETSANALYSE_ACC_URL": "https://…",
     "WETSANALYSE_ACC_TOKEN": "wa_pat_…",
     "WETSANALYSE_ACC_ACCOUNT": "<userid>",
     "WETSANALYSE_ACC_TOKEN_BEHEERDER": "wa_pat_…"
   }
   ```

4. Registreer de server, ook machine-lokaal, want de repo is publiek:

   ```bash
   claude mcp add wetsanalyse-acceptatie -- node tools/wetsanalyse-acceptatie-mcp/dist/index.js
   ```

Voor `logs_zoek` komen daar `WETSANALYSE_ACC_GRAFANA_URL` en `WETSANALYSE_ACC_GRAFANA_WACHTWOORD` bij: de
Grafana van `azure-infra` → `grafana`, met het wachtwoord uit `WA_GRAFANA_ADMIN_PASSWORD`. Die tool leest via
de datasource van acceptatie, zodat er geen Azure-secret op je machine hoeft te staan.

Voor `graaf_lezen` komen daar `WETSANALYSE_ACC_GRAAF_URL` en `WETSANALYSE_ACC_GRAAF_TOKEN` bij: de MCP-proxy van
acceptatie (`azure-infra` → `graphdb_proxy: true`) met het token uit `WA_GRAPHDB_PROXY_TOKEN`. `bron_lezen` en het
logboek hebben geen configuratie nodig. Deze waarden zet de gebruiker: de agents halen geen wachtwoorden of tokens op.

Zonder URL en analist-token weigert de server te starten, en een URL van de productiestraat ook; die
controle kijkt alleen naar `prd` in de hostnaam.

## Bouwen en testen

Vereist Node ≥ 20.3.

```bash
cd tools/wetsanalyse-acceptatie-mcp
npm install
npm test
npm run build      # → dist/ (gecommit, zodat `node dist/index.js` zonder buildstap werkt)
```
