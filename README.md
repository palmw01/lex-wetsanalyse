<div align="center">

<img src="frontend/app/icon.svg" alt="" width="88" height="88">

# Lex

**Wetsanalyse met een agent – brongetrouw, traceerbaar, de jurist beslist.**

Lex duidt Nederlandse wet- en regelgeving volgens de methode Wetsanalyse en het Juridisch Analyseschema (JAS):
van analysevraag tot annotatie, begrip en afleidingsregel, elk voorstel herleidbaar naar artikel en lid.

[![poort](https://github.com/palmw01/lex-wetsanalyse/actions/workflows/poort.yml/badge.svg)](https://github.com/palmw01/lex-wetsanalyse/actions/workflows/poort.yml)
[![codeql](https://github.com/palmw01/lex-wetsanalyse/actions/workflows/codeql.yml/badge.svg)](https://github.com/palmw01/lex-wetsanalyse/actions/workflows/codeql.yml)
[![Quality Gate](https://sonarcloud.io/api/project_badges/measure?project=palmw01_wetsanalyse-ai&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=palmw01_wetsanalyse-ai)
[![Coverage](https://sonarcloud.io/api/project_badges/measure?project=palmw01_wetsanalyse-ai&metric=coverage)](https://sonarcloud.io/summary/new_code?id=palmw01_wetsanalyse-ai)
[![Release](https://img.shields.io/github/v/tag/palmw01/lex-wetsanalyse?label=release&sort=semver)](https://github.com/palmw01/lex-wetsanalyse/tags)
[![Licentie: EUPL-1.2](https://img.shields.io/badge/licentie-EUPL--1.2-154273)](LICENSE)

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?logo=langchain&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![GraphDB](https://img.shields.io/badge/GraphDB-11.4-F26522)
![Azure Container Apps](https://img.shields.io/badge/Azure-Container%20Apps-0078D4)

[Wat het doet](#wat-je-ermee-doet) ·
[Opbouw](#opbouw) ·
[Snel starten](#snel-starten) ·
[Ontwikkelen](#ontwikkelen) ·
[Documentatie](#verder-lezen) ·
[Licentie](#licentie-en-herkomst)

</div>

<p align="center">
  <img src="docs/beeld/lex-werkplek.png" alt="De werkplek van Lex: links de zijbalk met werkgebieden, annotaties, begrippen en afleidingsregels, rechts het gesprek met voorbeeldvragen en het invoerveld" width="900">
</p>

---

> [!NOTE]
> **Status: werkend prototype in actieve ontwikkeling.** Acceptatie en productie draaien met proefdata.
> Dit is een persoonlijk project, geen officiële dienst of product van een overheidsorganisatie.
> **Lex** is de agent waarmee de jurist werkt; de repository heet `lex-wetsanalyse`.

## Waarom

Een jurist die een wetsartikel klaarmaakt voor uitvoering – een uitkering, een aanslag, een vergunning –
moet expliciet maken wie het rechtssubject is, welke voorwaarden gelden, welke termijn telt en waar een
begrip gedefinieerd staat. Lex legt dat werk stap voor stap vast in één werkplek, met elke uitkomst
herleidbaar naar de wettekst.

Lex is voor juristen, analisten, gegevens- en regelspecialisten die dat werk doen volgens de methode
Wetsanalyse (Ausems, Bulles & Lokin). Het uitgangspunt: **de AI produceert, de mens beoordeelt**.

<table>
<tr>
<td width="50%" valign="top">

### Brongetrouw
Alleen letterlijk opgehaalde wettekst. Elk voorstel is herleidbaar naar artikel, lid en `bronreferentie`
(jci-uri).

</td>
<td width="50%" valign="top">

### Traceerbaar
Elke beslissing van de jurist landt in een append-only auditlog.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Geen schijnzekerheid
Twijfel en aannames worden zichtbaar gemaakt, niet weggepoetst. Lex is een hulpmiddel voor de jurist, geen
vervanger.

</td>
<td width="50%" valign="top">

### Code beslist, het model formuleert
Routes, fragmentgrenzen, ankers, bronnenlijsten, overzichten en de controle op citaten komen uit code; een
taalmodel kiest een label, stelt iets voor of formuleert, en alleen in een afgebakende stap. Dat maakt de
uitkomst controleerbaar en herhaalbaar waar het kan.

</td>
</tr>
</table>

## Wat je ermee doet

Alles begint in één gesprek met **Lex**. Je stelt een vraag over wetgeving, of je werkt de methode stap voor stap
af: een werkgebied afbakenen (activiteit 1), bronnen kiezen per deelvraag, bepalingen annoteren in de JAS-klassen (2),
begrippen formuleren (3a), afleidingsregels vastleggen (3b) en de analyse toetsen met een juridisch scenario. Wat Lex
oplevert opent naast het gesprek, en jij accordeert, corrigeert of wijst af; elke beslissing landt in de audit.

### Gerealiseerd

Op `master` en dus op acceptatie; productie loopt achter tot de volgende tag – de juridische scenario's, de
herleiding en de werkgebiedtoets staan sinds 8 dec 2026 alleen op acceptatie.

| Activiteit | Wat Lex doet |
|---|---|
| **Vragen over wetgeving** | Antwoordt vanuit de kennisgraaf, met vaste antwoordsjablonen, bronnen uit wat hij werkelijk ophaalde en een controle op elk citaat. Overzichten ("welke artikelen gaan over X?") komen zonder model uit de graaf. |
| **Werkgebied** (activiteit 1) | Met vraagkaarten leg je naam, aanleiding, doel, analysevraag, praktijkvoorbeeld, juridisch scenario, deelvragen, afbakening, zoekbereik en gebeurtenis vast. |
| **Bronselectie** | Lex zoekt per deelvraag kernbepalingen en wat eraan hangt; jij neemt op of sluit uit. |
| **Annoteren** (activiteit 2) | Detectoren bepalen de fragmentgrenzen en de mogelijke klassen, een kleine classifier kiest in de dertien JAS-klassen, en een gerichte reviewer kijkt alleen naar twijfelgevallen. Jij keurt goed, corrigeert of wijst af. |
| **Begrippen** (activiteit 3a) | Begripskaarten rusten op annotatiepassages, met beoordeling, historie, relaties en opvolging, en gaan als NL-SBB-begrippenkader de graaf in. Een begrip kan generiek worden en boven de werkgebieden staan. |
| **Afleidingsregels** (activiteit 3b) | Een regel is een eigen object met dragers in de gemarkeerde formuleringen, een afgeleide regeltekst, een poort, narekenen met voorbeelden en open punten voor de interpretatiekeuzes. Lex inventariseert de regels en toetst ze op volledigheid. |
| **Scenario's en controle** | Juridische scenario's (het pad van één burger of bedrijf), de herleiding van het dossier, de werkgebiedtoets en validatiegevallen. Het werkgebied gaat als rapport naar PDF of JSON. |
| **Grotere opdrachten verdelen** | Lex kan een regie over deelgesprekken per deelvraag voorstellen, of subagents inzetten; altijd pas na jouw bevestiging. |

### In ontwikkeling

Achter proefvlaggen, alleen op acceptatie: eigen documenten uploaden en een kennisbank (ADR-019), de
contenttoets (content toetsen tegen de bron), de werkplaats (zelf skills en agentprofielen maken, ADR-016) en
relatievoorstellen uit de annotatieketen. Het opstellen van regels door Lex staat erin, maar meldt zichzelf als
proef. Externe bronnen (rechtspraak, Kamerstukken, Staatsblad en Staatscourant, kennisgroepen) zet een beheerder
per connector aan (ADR-013).

### Nog niet gebouwd

De formalisering in RegelSpraak. Wat verder openstaat, houdt [`docs/PLAN.md`](docs/PLAN.md) bij.

## Opbouw

De webapp is de enige die een mens ziet. Zij praat met de API voor alles wat bewaard moet blijven, en
met de agent voor de lopende beurt (SSE, via haar eigen server). De API is de waarheid over annotaties,
begrippen, regels en werkgebieden (PostgreSQL) en projecteert ze naar de graaf.

```mermaid
flowchart TB
    Browser["Browser<br/><i>de werkplek</i>"]

    subgraph straat ["per straat op Azure"]
        FE["<b>frontend</b> · Next.js BFF"]
        API["<b>wetsanalyse-api</b> · FastAPI"]
        QA["<b>graph-qa</b> – Lex · LangGraph"]
        PG[("PostgreSQL")]
        GDB[("GraphDB<br/><i>BWB-kennisgraaf</i>")]
        IMP["<b>bwb-import</b> · jobs"]
    end

    LLM(["Azure AI Foundry<br/><i>Anthropic</i>"])
    OVH(["overheid.nl"])

    Browser --> FE
    FE -->|"bearer"| API
    FE -->|"lopende beurt, SSE"| QA
    API --> PG
    API -->|"bronboom lezen,<br/>projectie schrijven"| GDB
    QA -->|"MCP"| GDB
    QA -->|"beurten vastleggen,<br/>annotaties lezen"| API
    QA -->|"geheugen, runs"| PG
    QA --> LLM
    OVH --> IMP
    IMP -->|"RDF, named graph per wet"| GDB
```

Per straat draaien vijf container apps (frontend, api, graph-qa, GraphDB, OTel-collector), drie jobs
(wekelijkse import, graafwacht, eval) en PostgreSQL. Optioneel komen daar de MCP-proxy naar de graaf en
één Grafana bij.

| Onderdeel | Map | Wat het doet |
|---|---|---|
| **frontend** | [`frontend/`](frontend/README.md) | Next.js-webapp en BFF: de werkplek, annotaties, werkgebieden, begrippen, login en beheer. |
| **wetsanalyse-api** | [`api/`](api/README.md) | Headless FastAPI. Annotaties, werkgebieden, begrippen, gesprekken, gebruikers, modelprofielen, tokenbudget. |
| **graph-qa (Lex)** | [`tools/graph-qa/`](tools/graph-qa/README.md) | De agent: één LangGraph-graaf. Een ingang kiest in code de route; anders beantwoordt een centrale agent de vraag of draagt hij haar over aan de keten voor annoteren, werkgebieden, bronselectie, begrippen of regels. |
| **bwb-import** | [`tools/bwb-import/`](tools/bwb-import/README.md) | Haalt wettekst bij overheid.nl en schrijft RDF naar GraphDB, per wet idempotent. |
| **bronmodel** | [`packages/bronmodel/`](packages/bronmodel/README.md) | Gedeeld Python-pakket: bronboom, snapshot-ID's, teksthashes en tekstankers. |
| **uitrol** | [`deploy/azure/`](deploy/azure/README.md) | Bicep voor de straten, GraphDB 11.4 met de ingebouwde MCP-server, en Grafana. |
| **de skill** | [`.claude/skills/wetsanalyse/`](.claude/skills/wetsanalyse/SKILL.md) | De JAS-methode als inhoudelijke bron, en build-input van graph-qa. |
| **MCP-hulpmiddelen** | [`admin`](tools/wetsanalyse-admin-mcp/README.md) · [`acceptatie`](tools/wetsanalyse-acceptatie-mcp/README.md) | De admin-API als tools, en de webapp op acceptatie bedienen zoals een gebruiker. |
| **lex-bench** | [`tools/lex-bench/`](tools/lex-bench/README.md) · [`docs/lex-bench/`](docs/lex-bench/README.md) | De benchmark van Lex tegen een teamverwachting. |
| **nl-sbb-begrip** | [`tools/nl-sbb-begrip/`](tools/nl-sbb-begrip/README.md) | Side project: één NL-SBB-definitie als losse bestanden. |

> [!TIP]
> De naam **Lex** is wat de gebruiker ziet; de code, het image en de env-variabelen heten `graph-qa`.

<details>
<summary><b>Kernbegrippen</b> – JAS, werkgebied, bronnode, artefact, grounding …</summary>

<br>

| Begrip | Betekenis |
|---|---|
| **JAS** | Juridisch Analyseschema: dertien klassen waarin een wetsformulering wordt ingedeeld ([uitleg per klasse](.claude/skills/wetsanalyse/references/jas-klassen-referentie.md)). |
| **werkgebied** | De analyse-eenheid: bepalingen rond één analysevraag, met deelvragen en een dossier. |
| **deelvraag** | Een onderdeel van de analysevraag. Bronnen worden per deelvraag gekozen. |
| **bron** | Eén `bwbId` + `artikel` + optioneel `lid`. De kleinste citeerbare eenheid. |
| **bronnode** | Een artikel, lid of onderdeel in de graaf. Een annotatielaag hoort bij precies één bronnode. |
| **begrip** | Een door de analist geformuleerde betekenis, gekoppeld aan de passages die haar dragen. Een analyse-uitkomst, geen wettelijke definitie. |
| **afleidingsregel** | Een regel die uit gemarkeerde formuleringen volgt (activiteit 3b): uitvoer, gevallen, voorwaarden, met open punten voor de interpretatiekeuzes. |
| **artefact** | Wat een beurt van Lex oplevert en naast het gesprek opent: annotatie, werkgebied, deelvraag, bronselectie, begrip(pen), regel(s), scenario('s) of een regie. |
| **centrale agent** | Het deel van Lex dat een vraag zelf beantwoordt of overdraagt aan een keten, als geen vaste route in code past. |
| **grounding** | Deterministische controle of elke vindplaats en elk citaat uit wat Lex ophaalde komt. |
| **straat** | Een zelfstandige omgeving op Azure: *acceptatie* of *productie*. |

</details>

## Snel starten

Azure is het enige uitrolpad; er is geen gedeelde dev-omgeving. Lokaal start elk onderdeel apart. Voor
de webapp zijn alleen de API en PostgreSQL nodig.

**Vereist:** [uv](https://docs.astral.sh/uv/) met Python ≥ 3.11, Node.js (CI draait op 26) en Docker voor
PostgreSQL.

<details open>
<summary><b>1. PostgreSQL en de API</b></summary>

```bash
docker run -d -p 5432:5432 --name wetsanalyse-postgres-lokaal \
  -e POSTGRES_USER=wetsanalyse -e POSTGRES_PASSWORD=wetsanalyse -e POSTGRES_DB=wetsanalyse postgres:16
```

```bash
cd api
cp .env.example .env
uv sync --extra llm --extra dev
uv run --env-file .env uvicorn app.main:app --reload --port 3000
```

De voorbeeldwaarden zijn genoeg om te starten. Controleer met <http://localhost:3000/ready>.

</details>

<details open>
<summary><b>2. De webapp</b>, in een tweede shell</summary>

```bash
cd frontend
cp .env.example .env.local
sed -i 's#^API_BASE_URL=.*#API_BASE_URL=http://localhost:3000#' .env.local
sed -i "s#^AUTH_SECRET=.*#AUTH_SECRET=$(openssl rand -base64 32)#" .env.local
npm install
npm run dev -- -p 3001
```

Open <http://localhost:3001/login>: de eerste keer stuurt de app je door naar `/setup`, waar je de eerste
beheerder aanmaakt. Beheer vraagt daarna 2FA, en daarvoor moet `LLM_CONFIG_SECRET` op de API gezet zijn
(zie [de API](api/README.md#lokaal-draaien)).

</details>

<details>
<summary><b>3. Lex en de kennisgraaf</b></summary>

<br>

Lex vraagt een bereikbare GraphDB ≥ 11.2 en een Azure AI Foundry-sleutel; zie
[graph-qa](tools/graph-qa/README.md#lokaal-draaien). De graaf vul je met de
[importer](tools/bwb-import/README.md#installatie). GraphDB vraagt een eigen licentie van Ontotext.

</details>

## Ontwikkelen

Lees eerst [`CLAUDE.md`](CLAUDE.md): het overzicht voor wie code wijzigt (mens of agent), met per onderdeel een
eigen `CLAUDE.md` met de regels die je niet breekt ([api](api/CLAUDE.md) · [frontend](frontend/CLAUDE.md) ·
[graph-qa](tools/graph-qa/CLAUDE.md)). Hoe elk domein, elke keten en elk scherm werkt staat in
[`docs/componenten/`](docs/componenten/); bouwen en testen in de README van elk onderdeel.

```bash
git config core.hooksPath .githooks     # eenmalig per kloon: de pre-push-hook draait de suites die je raakt
```

De verplichte PR-check `poort` draait ook alleen de suites van wat je raakt, plus de contract- en vormtests
in `scripts/kruistests.sh`, en SonarQube Cloud eist 80% dekking op nieuwe code. Een reeks bestanden is gegenereerd
uit de methode-skill en de agentprofielen: wil je het gedrag van de agent bijsturen, bewerk dan de markdown en draai
het script (zie [`CLAUDE.md`](CLAUDE.md) §*De methode-skills*). De hele ontwikkelstraat staat in
[`docs/ontwikkelstraat.md`](docs/ontwikkelstraat.md).

## Uitrollen

```mermaid
flowchart LR
    PR["Pull request"] -->|"poort groen"| M["merge naar master"]
    M -->|"automatisch"| ACC["acceptatie<br/><i>tevens proeftuin</i>"]
    ACC -->|"tag v* · required reviewer<br/>dezelfde digests"| PRD["productie"]
```

Twee straten op Azure Container Apps. Een merge naar `master` rolt uit naar **acceptatie**, dat tevens de
proeftuin is. **Productie** gaat via een tag `v*`: `promote.yml` bouwt niets, maar neemt de digests over
die op acceptatie draaien, achter een required reviewer. Terugrollen gaat met `rollback.yml`, en infra
blijft handmatig via `azure-infra.yml`. Het runbook staat in
[`deploy/azure/README.md`](deploy/azure/README.md).

## Beveiliging en privacy

- **Login.** Gebruikers loggen in op de webapp (Auth.js, bcrypt). TOTP-2FA is optioneel, behalve voor
  beheer. De BFF praat server-naar-server met een token dat de browser nooit ziet.
- **Gesprekken per gebruiker, annotaties gedeeld.** Een gesprek van een ander geeft een 404. Annotaties
  en werkgebieden zijn gedeeld; wie wat deed staat in de audit.
- **Versleuteld at rest.** API-keys van modelprofielen en 2FA-secrets, met dezelfde Fernet-sleutel.
- **Netwerkgrens.** GraphDB draait zonder eigen security en is alleen binnen de Container Apps Environment
  bereikbaar; `poort` bewaakt dat. De api is alleen op acceptatie publiek.
- **De repo is publiek.** Een CI-guard blokkeert hostnamen, interne IP's en machinenamen.
- **Afhankelijkheden en code.** `pip-audit` bij de Python-onderdelen en `npm audit` bij de frontend, Trivy met een
  gate op HIGH en CRITICAL op alle images, wekelijks Dependabot, CodeQL en SonarQube Cloud.
- **Begrensd gebruik.** Een tokenbudget per gebruiker en rol; Lex mag van de api alleen de routes op een vaste
  lijst aanroepen.

## Beperkingen

> [!WARNING]
> - **Geen RegelSpraak.** De afleidingsregels staan in natuurlijke taal; formalisering hoort nog niet tot de
>   functionaliteit.
> - **De graaf op Azure is niet-persistent.** GraphDB kan geen netwerkschijf gebruiken. De graaf is volledig
>   reproduceerbaar uit overheid.nl en vult zichzelf: na een deploy, wekelijks, en via de graafwacht binnen
>   een kwartier na verlies. Tot dan is hij leeg.
> - **Geen migratietool.** Bij het starten worden ontbrekende tabellen, kolommen en indexen toegevoegd;
>   hernoemen of van type wisselen gaat zo niet.
> - **Een beurt overleeft geen herstart van haar replica.** Meelezen en stoppen werken over replica's heen,
>   de draaiende taak zelf niet.
> - **Annotatieruns variëren sterk** tussen draaibeurten over dezelfde bepaling. Trek geen conclusie uit
>   één run.
> - **Eén LLM-provider.** Anthropic via Azure AI Foundry; een tweede vraagt een nieuwe adapter.

## Verder lezen

| Document | Onderwerp |
|---|---|
| [`docs/README.md`](docs/README.md) | Wegwijzer door `docs/`: bron van derden, specificatie, plan, meting of runbook |
| [`docs/PLAN.md`](docs/PLAN.md) | Het plan: open sporen en open keuzes |
| [`docs/componenten/`](docs/componenten/) | Hoe elk domein van de api, elke keten van Lex en elk scherm werkt |
| [`docs/ontwikkelstraat.md`](docs/ontwikkelstraat.md) | Workflows, de verplichte poort, het kwaliteitsrapport en de infra |
| [`docs/architectuur/annotatieketen.md`](docs/architectuur/annotatieketen.md) | Hoe de annotatieketen nu werkt |
| [`docs/architectuur/annotatie-bronnodes.md`](docs/architectuur/annotatie-bronnodes.md) | Het contract van de annotaties op bronnodes |
| [`docs/architectuur/bronselectie-per-deelvraag.md`](docs/architectuur/bronselectie-per-deelvraag.md) | De bronselectie per deelvraag |
| [`docs/observability.md`](docs/observability.md) | Logschema, tracing door de keten, Grafana, AVG-redactie |
| [`deploy/azure/README.md`](deploy/azure/README.md) | Uitrol, straten, secrets, release-runbook, terugrollen |
| [`.claude/skills/wetsanalyse/`](.claude/skills/wetsanalyse/SKILL.md) | De methode: klassen, fragmentgrenzen, verwijzingen |

## Hulp en bijdragen

Vragen en fouten kun je melden via
[GitHub Issues](https://github.com/palmw01/lex-wetsanalyse/issues); bijdragen graag eerst in overleg.

> [!IMPORTANT]
> Meld een beveiligingsprobleem niet in een openbare issue, maar via
> [private vulnerability reporting](https://github.com/palmw01/lex-wetsanalyse/security/advisories/new).

## Licentie en herkomst

Copyright © 2026 Willard Palm

*Licensed under the EUPL* – de broncode staat onder de **European Union Public Licence v1.2**, de
licentie die de EU en de Rijksoverheid voor overheidssoftware aanhouden. De volledige tekst staat in
[`LICENSE`](LICENSE); de officiële Nederlandse versie, juridisch gelijkwaardig, in
[`LICENSE.nl`](LICENSE.nl).

Niet alles in deze repository is van ons, en die delen vallen buiten de EUPL:

| Onderdeel | Voorwaarden |
|---|---|
| [`docs/wetsanalyse/wetsanalyse-rijk/`](docs/wetsanalyse/wetsanalyse-rijk/BRON.md) | De methode en het JAS, van het ministerie van BZK, onder de **W3C Software and Document License** – zie de [`LICENSE`](docs/wetsanalyse/wetsanalyse-rijk/LICENSE) in die map. |
| `docs/wetsanalyse/WetsTaal.md` | De WetsTaal-handreiking (Belastingdienst / PNA Group), publiek gepubliceerd. |
| De wettekst in de graaf | Van overheid.nl (SRU + BWB-repository), **CC-0**. Geen API-sleutel nodig. |
| GraphDB | Vereist een eigen licentie van Ontotext; zonder licentiebestand komt de database read-only op. |

Het boek *Wetsanalyse* (Boom uitgevers) en de readers van het Expertisecentrum BRM zijn **geen
onderdeel van deze repository** – dat is materiaal van derden dat niet publiek verspreid hoort te
worden. Wie ze rechtmatig heeft, kan ze lokaal in `docs/wetsanalyse/` plaatsen; `.gitignore` houdt
ze buiten git.

<div align="center">
<br>
<img src="frontend/app/icon.svg" alt="" width="32" height="32">
<br>
<sub>Lex · juridische analyse met AI · de jurist beslist</sub>
</div>
