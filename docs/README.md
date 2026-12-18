# docs/ — wegwijzer

Deze map mengt zeven soorten materiaal. Ze vragen elk een andere omgang, en dat verschil is aan de
mapnamen niet af te lezen — vandaar deze index.

| soort | wat het betekent |
|---|---|
| **bron van derden** | niet van ons, niet aanpassen; wijzigingen vastleggen in `BRON.md` |
| **specificatie** | beschrijft ons systeem; moet met de code meebewegen |
| **plan** | mag verouderen, mits de status gedateerd en eerlijk is |
| **runbook** | operationeel; klopt of klopt niet, geen tussenvorm |
| **besluit** (ADR) | legt een keuze en haar afweging vast; blijft staan, een nieuw besluit vervangt het |
| **onderzoek** | onderzoeksontwerp of -protocol; gedateerd, en gevolgd tot het is uitgevoerd |
| **meting** | bewijs; nooit achteraf wijzigen, een correctie krijgt een eigen rij of map |

## De methode

- **`wetsanalyse/wetsanalyse-rijk/`** — *bron van derden.* De officiële Wetsanalyse-documentatie
  van BZK onder de **W3C-licentie** (dus buiten de EUPL van de rest van dit project); herkomst en
  afwijkingen staan in [`BRON.md`](wetsanalyse/wetsanalyse-rijk/BRON.md). `H2-JAS.md` is de
  **gezaghebbende** klassenindeling: per klasse een omschrijving, een herkenningsvraag en de
  uitdrukkingswijze.
- **`wetsanalyse/wetsuitvoering/`** — *bron van derden.* De specificatie van het Juridisch Referentiemodel (JRM 2,
  de methode wetsuitvoering) van BZK onder de **W3C-licentie**; herkomst en afwijkingen in
  [`BRON.md`](wetsanalyse/wetsuitvoering/BRON.md). De skill `.claude/skills/wetsuitvoering/` werkt haar uit.
- **`wetsanalyse/wa-table.png`** — *bron van derden.* De officiële JAS-tabel: zestien genummerde
  klassen met korte definities en de kleurcodering. De labelkleuren in
  `api/app/jas_klassen.py` en `frontend/lib/jas.ts` zijn hieruit gesampled.
  Deze afbeelding staat er twee keer, byte-identiek: ook als
  `wetsanalyse/wetsanalyse-rijk/media/wa-table.png`. Dat is bewust — de code verwijst naar het
  bovenste pad, en de kopie in `media/` hoort bij het onveranderd overgenomen bronmateriaal.
- **`wetsanalyse/WetsTaal.md`** — *bron van derden* (CC0). De WetsTaal-handreiking, een **werkversie**
  en uitdrukkelijk geen vastgestelde standaard. Een andere methodetaal dan het JAS; behandel hem
  als achtergrond, niet als gezag naast `H2-JAS.md`.

**Waar de methode wordt toegepast:** niet hier, maar in
[`.claude/skills/wetsanalyse/`](../.claude/skills/wetsanalyse/). Die skill is de operationele
annoteerinstructie voor activiteit 2 en de **bron** van de klassetekst in de code —
`tools/graph-qa/agent/jas_klassen.py` wordt eruit gegenereerd (zie
`tools/graph-qa/scripts/genereer_jas_klassen.py`, bewaakt door `tests/methode/test_methode_drift.py`).
Wil je het gedrag van de annotator bijsturen, bewerk dan de skill.

### Lokaal-only bronmateriaal

Het boek (Boom uitgevers) en de readers van het Expertisecentrum BRM ("bestemd voor gebruik binnen
de Belastingdienst") horen niet in deze publieke repo. Ze staan in `.gitignore`, op de **vorm** van
het bestand en niet op één map (`docs/**/*.pdf`, `docs/**/*.pages.md`, `docs/**/wetsanalyse-boek.md`):
een regel op één pad laat een kopie op een andere plek door. Alle PDF's onder `docs/` zijn daarom
standaard genegeerd, ook die in `kennisbank/` en `regelspraak/`. Controleer na een wijziging aan die
regels altijd met `git check-ignore -v <pad>`.

Heb je dat materiaal rechtmatig, dan werkt het gewoon lokaal. De kennis eruit mag in de skill
landen; de tekst niet.

**`wetsanalyse/bronnen/`** — het [manifest](wetsanalyse/bronnen/manifest.json) van de lokaal
bewaarde originelen (bron-ID, herkomst, versie, SHA-256) waarnaar de skill verwijst via
`references/bronnen.md`. Alleen de README, het manifest en een `.gitignore` staan in git; de PDF's en
HTML-bestanden zelf zijn lokaal.

## Per doel één ingang

| Vraag | Document | Soort |
|---|---|---|
| Wat moeten we nog doen? | [`PLAN.md`](PLAN.md) | plan |
| Hoe werkt een domein van de api, een keten van Lex of een scherm van de werkplek? | [`componenten/api.md`](componenten/api.md), [`componenten/graph-qa.md`](componenten/graph-qa.md), [`componenten/frontend.md`](componenten/frontend.md) – de regels die je niet breekt staan in de `CLAUDE.md` van het onderdeel | specificatie |
| Hoe gaat code naar acceptatie en productie, en wat toetst de poort? | [`ontwikkelstraat.md`](ontwikkelstraat.md); de runbooks in [`deploy/azure/README.md`](../deploy/azure/README.md) | specificatie |
| Hoe werkt de annotatieketen nu? | [`architectuur/annotatieketen.md`](architectuur/annotatieketen.md) | specificatie |
| Welke klassen, eigenschappen en named graphs heeft de kennisgraaf? | [`ontologie/README.md`](ontologie/README.md) (gegenereerd) + de vocabulaires en [`CHANGELOG.md`](ontologie/CHANGELOG.md) in [`ontologie/`](ontologie/) | specificatie |
| Hoe werken het annotatiedomein en de graaf? | [`architectuur/annotatie-bronnodes.md`](architectuur/annotatie-bronnodes.md) + [`wetsanalyse-workbench/jas-annotatie-ontologie.md`](wetsanalyse-workbench/jas-annotatie-ontologie.md) | specificatie |
| Hoe werkt de bronselectie per deelvraag? | [`architectuur/bronselectie-per-deelvraag.md`](architectuur/bronselectie-per-deelvraag.md) | specificatie |
| Hoe verhouden artefacten zich tot het artefactmodel van Claude? | [`architectuur/artefacten-langs-claude.md`](architectuur/artefacten-langs-claude.md) | onderzoek |
| Wat is de projectmethode en hoe landt die in de agents? | [`wetsanalyse/methode-onderzoek.md`](wetsanalyse/methode-onderzoek.md) + de skill | specificatie |
| Wat is er gemeten? | [`architectuur/metingen/README.md`](architectuur/metingen/README.md) | meting |
| Hoe valideren we juridisch? | [`architectuur/onderzoek-empirische-validatie.md`](architectuur/onderzoek-empirische-validatie.md) + [`wetsanalyse/referentieset/`](wetsanalyse/referentieset/README.md) | onderzoek |
| Waartegen meten we begrippen en bronselectie? | [`wetsanalyse/referentieset-begrippen/`](wetsanalyse/referentieset-begrippen/README.md) en `wetsanalyse/referentieset-bronselectie/` (per set een conceptmap met eigen README); begrippen en regels uit praktijkwerk: [`wetsanalyse/referentieset-bibliotheek/`](wetsanalyse/referentieset-bibliotheek/README.md) (alleen het manifest, het materiaal is lokaal) | meting |
| Wat bleek uit het onderzoek naar invordering? | [`wetsanalyse/onderzoek-invordering-2026-09-29/`](wetsanalyse/onderzoek-invordering-2026-09-29/README.md) | onderzoek |
| Wat biedt INT-terminologie voor activiteit 2 en 3? | [Volledig onderzoek als HTML-pagina](wetsanalyse/onderzoek-int-terminologie-2026-10-08/index.html) · [dossier van 8 oktober 2026](wetsanalyse/onderzoek-int-terminologie-2026-10-08/README.md), met alle hulpmiddelen en relevante concepten | onderzoek |
| Hoe vindt een werkgebied zijn bronnen, en welke taalpatronen helpen bij begrippen? | [`architectuur/onderzoek-werkgebied-en-begrippen-2026-10.md`](architectuur/onderzoek-werkgebied-en-begrippen-2026-10.md) | onderzoek |
| Waarom miste de bronselectie bij een breed werkgebied (Termijnen) de kernbepalingen? | [`architectuur/onderzoek-bronselectie-termijnen-2026-11.md`](architectuur/onderzoek-bronselectie-termijnen-2026-11.md) | onderzoek |
| Waarom is het zo ontworpen? | [ADR-001](architectuur/adr-001-hybride-jas-pijplijn.md), [ADR-002](architectuur/adr-002-taalprovider.md), [ADR-003](architectuur/adr-003-nl-sbb-begrippencontract.md), [ADR-004](architectuur/adr-004-begrippenketen.md), [ADR-005](architectuur/adr-005-vraag-lex-en-agents.md), [ADR-006](architectuur/adr-006-generieke-begrippen.md), [ADR-007](architectuur/adr-007-llm-pad-en-verwerker.md) (concept), [ADR-008](architectuur/adr-008-antwoordsjablonen.md), [ADR-009](architectuur/adr-009-werkgebiedrapport.md), [ADR-010](architectuur/adr-010-agentarchitectuur.md), [ADR-011](architectuur/adr-011-relaties-tussen-markeringen.md), [ADR-012](architectuur/adr-012-multi-agent-regie.md), [ADR-013](architectuur/adr-013-connectors-en-externe-bronnen.md) (concept; fase 1 gebouwd), [ADR-014](architectuur/adr-014-catalogus.md) (concept; C1, C2, C5, C6 gebouwd), [ADR-015](architectuur/adr-015-contextbeheer.md), [ADR-016](architectuur/adr-016-centrale-agent-en-werkplaats.md), [ADR-018](architectuur/adr-018-afleidingsregels.md) (met [bijlage A, de agentische laag](architectuur/adr-018-bijlage-agentische-laag.md)), [ADR-019](architectuur/adr-019-documenten-uploaden.md) (met [bijlage A, het onderzoek](architectuur/adr-019-bijlage-onderzoek.md)), [ADR-020](architectuur/adr-020-rang-en-geldigheid.md), [ADR-021](architectuur/adr-021-afleidingsregels-terug-naar-de-basis.md) | besluit |
| Hoe praat Lex? | [`schrijfrichtlijn-lex.md`](schrijfrichtlijn-lex.md) | specificatie |
| Hoe test een agent-team de hele keten op acceptatie? | [`acceptatie/briefing-team.md`](acceptatie/briefing-team.md) + [`acceptatie/wetsanalyse-e2e.md`](acceptatie/wetsanalyse-e2e.md) | runbook |
| Hoe meet Lex Bench de kwaliteit naast Lex? | [`lex-bench/README.md`](lex-bench/README.md), met het plan [`architectuur/plan-lex-bench.md`](architectuur/plan-lex-bench.md) en het testplan per laag in [`architectuur/testplan/`](architectuur/testplan/) | meting |

Toelichting bij enkele documenten:

- **`PLAN.md`** is het enige plan. Wat af is gaat eruit; ontwerpbesluiten horen in een ADR of
  specificatie. Eén uitwerking staat apart, omdat `PLAN.md` ernaar verwijst:
  [`architectuur/plan-betekenisonderzoek.md`](architectuur/plan-betekenisonderzoek.md) (spoor M) en
  [`architectuur/plan-contextweergave.md`](architectuur/plan-contextweergave.md) (spoor T). Los daarvan staat
  [`architectuur/plan-methodes-scheiden.md`](architectuur/plan-methodes-scheiden.md): de inventaris en de volgorde om
  wetsanalyse (JAS) en wetsuitvoering (JRM) te scheiden, met in deel 2 de toets van de skill en de JAS-tools tegen de
  bronnen en de stappen om wetsanalyse te versterken (13 nov 2026; uitgevoerd: S1–S6, W1–W7 en G1–G3 staan op master, o.a.
  `61f70ee8` (S6), `fc2c5ae0` (W7), `67a25bad` (G3)). Ook los:
  [`architectuur/plan-annotaties-en-begrippen-scheiden.md`](architectuur/plan-annotaties-en-begrippen-scheiden.md):
  het artefact JAS-annotaties als annotatieoverzicht per werkgebied (activiteit 2), en begrippen alleen in het
  begrippenkader (3a), met de PR-stapel A1–A6 (10 dec 2026; besloten; A1–A6 gebouwd in #2267). En
  [`architectuur/plan-connector-kennisgroepen.md`](architectuur/plan-connector-kennisgroepen.md), het onderzoek en
  plan voor de kennisgroepstandpunten van de Belastingdienst als bronconnector (ADR-013), met alle metadata in de
  koppeling en een meting van 20 vragen (13 nov 2026; gebouwd en gemeten, `metingen/kennisgroepen-2026-11-14/`). Ook los: [`architectuur/plan-lex-bench.md`](architectuur/plan-lex-bench.md),
  Lex Bench (spoor Q): een onafhankelijke kwaliteitslaag naast Lex, eerst op de bronselectie (16 nov 2026; deels
  gebouwd: `tools/graph-qa/eval/lex_bench*.py`, de sets in `lex-bench/` en `metingen/lex-bench-2026-11-17-*`). Ook los: [`architectuur/plan-begrip-per-formulering.md`](architectuur/plan-begrip-per-formulering.md),
  elke geclassificeerde formulering een begrip (activiteit 3a): de verwachting per klasse uit de bron, de dekking per
  klasse en de keten erachter (19 nov 2026; fase 1 gebouwd). Het vervolg staat in
  [`architectuur/plan-begrippen-uit-markeringen.md`](architectuur/plan-begrippen-uit-markeringen.md): een landing voor
  elke markering, de begrippentabel als werkweergave en een eerste ronde van Lex die 80 % goed doet (besloten 10 dec 2026;
  bundel 1 op acceptatie, #2263).
  Ook los: [`architectuur/plan-afleidingsregels.md`](architectuur/plan-afleidingsregels.md), het onderzoek
  en plan voor activiteit 3b: van annotaties en begrippen naar afleidingsregels, met een proef op Termijnen (18 nov 2026;
  concept; de uitvoering in Lex volgde via `plan-afleidingsregels-in-lex.md`, R1–R5 gebouwd); de uitwerking staat in `architectuur/proef-afleidingsregels-termijnen.md` (op papier) en
  `architectuur/afleidingsregels-termijnen-team.md` (door het team van agents, 19 nov 2026).
  Het vervolg is [`architectuur/plan-afleidingsregels-in-lex.md`](architectuur/plan-afleidingsregels-in-lex.md): hoe de
  regels in Lex landen (datamodel, agent, artefact, rapport, projectie), de validatie van vier ontwerprichtingen, de
  gekozen richting (de regelkaart in de keten) als mock-up in `architectuur/media/afleidingsregels-*`, en het bouwplan
  R0–R7 (19 nov 2026; richting gekozen; R1 #1768, R2 #1770 en R3 #1774 gebouwd, R4–R5 in fase 4 van de methode-gaten).
  Ook los: [`architectuur/plan-lessen-e2e-termijnen.md`](architectuur/plan-lessen-e2e-termijnen.md), de lessen uit de
  end-to-end proef op Termijnen (activiteit 1 tot en met 3b): bevindingen met oorzaak in de code, generieke
  oplossingen en een gebundelde PR-volgorde (19 nov 2026; bundels 2–5 en 7 gebouwd, #1769, #1772, #1773, #1776, #1777).
  En [`architectuur/plan-lessen-termijnen-bibliotheek.md`](architectuur/plan-lessen-termijnen-bibliotheek.md): gevalideerd
  praktijkwerk over hetzelfde onderwerp (een begrippen- en een afleidingsregelbibliotheek, lokaal, niet in de repo)
  naast de methode en naast Lex, met een verbeterplan en een voorstel voor een lokale referentieset (24 nov 2026;
  concept, ter bespreking).
  En [`architectuur/plan-methode-gaten.md`](architectuur/plan-methode-gaten.md): elke stap van de methode Wetsanalyse
  (boek, Handleiding, Leidraad; zonder activiteit 6) naast wat Lex nu doet, met de gaten (G1–G17), een volgorde in
  fasen en de besluiten V1–V7. Het juridisch scenario hoort weer bij wetsanalyse (besluit 7 dec 2026). De bouwplannen
  per fase staan in [`architectuur/plan-methode-gaten-fase2c-2e.md`](architectuur/plan-methode-gaten-fase2c-2e.md),
  [`-fase3.md`](architectuur/plan-methode-gaten-fase3.md), [`-fase4.md`](architectuur/plan-methode-gaten-fase4.md) en
  [`-fase5.md`](architectuur/plan-methode-gaten-fase5.md); fase 1–5 zijn gebouwd (#2173 t/m #2224, fixronde #2232).
  Ook los: [`architectuur/plan-contenttoets.md`](architectuur/plan-contenttoets.md), de contenttoets: een eigen
  plugin-skill die content zoals een webtekst toetst op juistheid en volledigheid tegen de wet- en regelgeving, eerst
  als rapport in het gesprek en daarna in een zijpaneel (25 nov 2026; C0–C7 gebouwd, #1872 t/m #1886, gemeten in C5).
  Het vervolg is [`architectuur/plan-contenttoets-bronnen.md`](architectuur/plan-contenttoets-bronnen.md): een
  terugkoppeling van de contenttoets naar de kennisbank. Bij *niet in de bron* wijst de redacteur het beleid aan, dat
  wordt een voorstel, een beheerder beoordeelt het, en daarna vindt Lex de bron wel. Met procesafspraken en de opties voor
  beleid in de graaf (3 dec 2026; P1–P8 besloten, telkens het voorstel; T0–T5 gebouwd in #2123, T6 wacht op een meting).
  Ook los: [`architectuur/plan-kennis-retrieval.md`](architectuur/plan-kennis-retrieval.md) (spoor X): het eindbeeld
  van de kennis van Lex als één geheel (wet, beleid, kennisbank, eigen documenten, connectors, annotaties, begrippen en
  regels) met vaste identiteiten, getypeerde verbindingen, de normhiërarchie als harde regel en één tijdsmodel; de
  werkwijze van Anthropic en Claude ernaast, en tien sporen die met een meting beginnen (4 dec 2026; KR1–KR11 besloten,
  telkens het voorstel; gebouwd en gemeten tot en met de eindmeting van 4 dec 2026, zie §7 van het plan). De inventaris van stap X4a staat in
  [`architectuur/inventaris-tijd-rang.md`](architectuur/inventaris-tijd-rang.md): per brontype welke datum er is, waar de rang
  nu zit en wat dat voor X4b betekent. Stap X5a is
  [`architectuur/toolreview-centraal.md`](architectuur/toolreview-centraal.md): de tools van `centraal` en
  `centraal_breed` langs de lijst van *Writing effective tools*, met de prijs van elk schema en elf voorstellen voor X5c
  (4 dec 2026; een mens kiest).
  Ook los: [`architectuur/plan-sonarqube.md`](architectuur/plan-sonarqube.md), de bevindingen van SonarQube Cloud
  oplossen in fasen F0–F7, zonder Lex te breken (26 nov 2026; prioriteit 1, in uitvoering).
  Rond ADR-016 en de werkplek: [`architectuur/plan-agentprofielen.md`](architectuur/plan-agentprofielen.md) (ADR-016 §A2,
  15 nov 2026; gebouwd, de meting staat open),
  [`architectuur/plan-centrale-agent-na-a6.md`](architectuur/plan-centrale-agent-na-a6.md) (16 nov 2026; PR A–E gebouwd
  en gemeten, `c312cf45`), [`architectuur/plan-instellingen-aanpassingen.md`](architectuur/plan-instellingen-aanpassingen.md)
  (Instellingen › Aanpassingen, 15 nov 2026; PR 1–4 gebouwd) en
  [`architectuur/plan-generieke-componenten.md`](architectuur/plan-generieke-componenten.md) (één component per patroon in
  de frontend, 15 nov 2026). Bij ADR-019: [`architectuur/plan-documenten-fase4.md`](architectuur/plan-documenten-fase4.md)
  en [`architectuur/plan-documenten-fase5.md`](architectuur/plan-documenten-fase5.md) (2–3 dec 2026; fase 4 gebouwd
  behalve 4d, van fase 5 wachten 5c en 5d op een meting).
- **Analyses en voorstellen in `architectuur/`** (*onderzoek*, gedateerd):
  [`onderzoek-connectors-en-bronnen-2026-11.md`](architectuur/onderzoek-connectors-en-bronnen-2026-11.md) (de grondslag
  van ADR-013), [`bugonderzoek-adr016.md`](architectuur/bugonderzoek-adr016.md) en
  [`centrale-agent-aansluiting.md`](architectuur/centrale-agent-aansluiting.md) (beide 14 nov 2026, vóór de eindmeting
  A6), en [`voorstel-markeringen-en-diagrammen.md`](architectuur/voorstel-markeringen-en-diagrammen.md) (overlappende
  markeringen en een diagram per bepaling, 18 nov 2026). [`catalogus.md`](architectuur/catalogus.md) is het werkdocument
  bij ADR-014 en *specificatie*.
- **`architectuur/verbeterplan-jas-pipeline-2026-10-08.md`** is *onderzoek*: het ontwerp voor de
  kandidaten na V7 uit spoor A (bewijs per hypothese, frames, relaties), met eigen meet- en
  acceptatiecriteria. Het start na V7.
- **`architectuur/annotatieketen.md`** beschrijft de stappen, de configuratie, het beslisbeleid,
  de detectoren en de bekende beperkingen van `hybrid_v1`, de enige annotatieketen.
- **`ontologie/`** is *specificatie*, en grotendeels **gegenereerd** door
  `tools/graph-qa/scripts/genereer_ontologie_docs.py` (`--check` is de drift-test `tests/methode/test_ontologie_docs.py`,
  een kruistest). Uit de T-Box (`tools/bwb-import/app/ontology.py`), de SHACL-shapes en de vocabulaires komen
  `bwb-ontologie.ttl`, `README.md` (met Mermaid-diagrammen) en `ontologie.html`: per ontologie de klassen, de
  eigenschappen met verplicht/optioneel, de named graphs en een kwaliteitstoets van de ontologie zelf (label en uitleg
  per term, shapes tegen het vocabulaire, kloppende kardinaliteit; een fout maakt `--check` rood). Met de hand: `wa-vocabulaire.ttl` en
  `kg-vocabulaire.ttl` (de eigen termen van begrippen, regels en kennisgroepen; **alleen documentatie**, nooit in
  GraphDB laden, want een `rdfs:range` daar laat `rdfsplus` triples afleiden), `versies.json` (de versie per
  ontologie) en `CHANGELOG.md`. Verandert een bron, dan verhoog je de versie, noteer je hem en draai je de generator.
- **`wetsanalyse-workbench/jas-annotatie-ontologie.md`** beschrijft de RDF-projectie van de
  annotatielagen (`api/app/graaf_projectie_v2.py`): één laag per bronnode, in
  `urn:jas:graph:v2:<laag-id>`. De api is de waarheid over lifecycle, beslissingen en dekking; de
  graaf is een projectie.
- **ADR-001** is uitgevoerd: de hybride keten is de enige annotatieroute. **ADR-002** legt de
  taalprovider vast (spaCy, `nl_core_news_md`). **ADR-003** maakt NL-SBB het datacontract
  voor begrippen; de projectie naar de graaf staat er. **ADR-004** ontwerpt de begrippenketen die
  betekenisgroepen voorstelt; de voorstellen staan er, de meting per deelkeuze loopt door.
  **ADR-005** legt Vraag Lex en de agents vast, met een aanvulling over de tekstroutes vóór de
  supervisor, en een over het vervallen van de supervisor (ADR-016 §A7). **ADR-006** legt de generieke begrippen vast, gebouwd en op acceptatie. **ADR-007** is een
  concept over het LLM-pad en de verwerker, met open punten voor de eigenaar. **ADR-008** maakt van een
  antwoord een toolaanroep op een sjabloon; dat geldt voor de sjablonen `begrip`, `bepaling`, `duiding` en `annotaties`.
  **ADR-013** (connectors en externe bronnen) en **ADR-014** (de catalogus) dragen nog de status concept, maar zijn
  grotendeels gebouwd (`api/app/connectors.py`, `tools/graph-qa/agent/catalogus.py`); C7 van ADR-014 is vervallen.
  **ADR-015** legt het contextbeheer van de antwoordlus vast (aanvaard 12 nov 2026). **ADR-016** is aangenomen (15 nov
  2026); deel A is uitgevoerd tot en met A7. **ADR-018** legt de afleidingsregels in Lex vast (aangenomen 19 nov 2026),
  met bijlage A over de agentische laag; R1–R3 staan er (#1768, #1770, #1774).
  **ADR-019** is aanvaard voor acceptatie (1 dec 2026; gebouwd achter de proefvlag `documenten`) voor eigen documenten in het gesprek (eerst PDF): eigen extractie als bron, klein
  document helemaal lezen en groot document doorzoeken, een eigen vindplaats `doc:` die nooit wettekst is, en beheer,
  bewaartermijn en verwijderen; met een fasering achter een proefvlag.
  **ADR-020** is aangenomen (spoor X4b, 4 dec 2026; F1–F6 en X4c gebouwd) voor de rang en de geldigheid in het gedeelde bronmodel: één tabel met de
  rang per brontype (de beleidsregel via `bwb:soort`), één type `Geldigheid` (geldt, niet van toepassing, onbekend), en
  sjablonen die een bron weigeren waarvan de rang de bewering niet mag dragen; keuzes R1–R8 besloten, telkens het voorstel.
- **`architectuur/onderzoek-empirische-validatie.md`** bevat de fouttaxonomie v2, de metrics, het
  adjudicatieprotocol en de stopcriteria (§18). V1–V6 zijn uitgevoerd, V7 is open.
- **`architectuur/metingen/`** is bewijs: meetbestanden worden niet achteraf gewijzigd. Het
  onderzoek naar invordering staat in `wetsanalyse/onderzoek-invordering-2026-09-29/`, omdat
  code en meethashes dat pad gebruiken.
- **De zes familiedossiers in `wetsanalyse/referentieset/`** (`awb.md`, `bw6.md`, `iw.md`,
  `omgevingswet.md`, `rvv.md`, `wzt.md`) zijn gegenereerd uit `v1/cases.json`
  (`tools/graph-qa/scripts/render_jas_referentieset.py`, met `--check` als controle). Bewerk de
  JSON, niet de Markdown.

## Runbook

- **`observability.md`** — logschema, tracing, Grafana, de controle-meting. Operations, geen
  methode; het staat hier omdat er nog geen betere plek voor is.
- **`acceptatie/`** — het scenario en de briefing voor een acceptatietest van begin tot eind met de
  [acceptatie-MCP](../tools/wetsanalyse-acceptatie-mcp/README.md). Lokale runs staan in
  `acceptatie/lokaal/` en gaan niet in git. Verder: `testaccount.md` (testen met het account van de gebruiker) en
  `foutpaden.md` (foutpaden K1–K10 als scenario's), beide bij Lex Bench §20.5; de meetplannen `connectors-meting.md` en
  `kennisgroepen-meting.md` (*onderzoek*: vragen en criteria vooraf); en het verslag
  `verslag-e2e-rekeningafspraak-2026-11-16.md` (wijzigt niet achteraf).
