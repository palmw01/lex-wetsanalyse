# Plan — lex-wetsanalyse

Soort: *plan* (zie [`README.md`](README.md)) · Bijgewerkt: 12 december 2026

Dit is het **enige plan** van het project. Het vervangt de losse plannen voor de workbench, het
herkomstspoor, werkgebieden en begrippen en de kennisbank. Hier staat wat er openstaat, niet wat er
al gebeurd is. Is een onderdeel af? Haal het dan hier weg en laat een verwijzing achter naar de PR
of de specificatie die het nu beschrijft. Ontwerpbesluiten die blijven gelden horen in een
ADR of specificatie, niet in dit bestand.

## Leidende principes

- **De AI stelt voor, de mens beslist.** Agent-gedreven annotatie met menselijke review is het
  product. Handmatig annoteren bestaat alleen als correctie tijdens de review. Een voorstel is nooit
  definitief zonder menselijke beslissing, en een goedkeuring op het ene niveau (begrip) geeft niet
  stilzwijgend goedkeuring op een ander niveau (annotatie).
- **Brongetrouwheid.** Elk element is herleidbaar naar bronnode, anker en bronhash. Citaten komen uit
  de tool-trace, nooit uit de prozatekst van het model (`provenance.iter_refs`,
  `grounding.check_grounding`). Een nieuwe bronsoort krijgt dezelfde controle of hij komt er niet in.
- **De api is system of record.** PostgreSQL is de waarheid. De graaf is een herbouwbare projectie
  die alleen de api schrijft. Het model krijgt geen directe graafmutaties.
- **Normhiërarchie.** De wet is de norm, beleid en handleidingen zijn toepassing. Bij tegenspraak
  prevaleert de wet en benoemt Lex het verschil.
- **Geen schijnzekerheid.** Er komt geen rauwe modelconfidence in beeld, wel een aandacht-niveau op
  basis van echte signalen. Kwaliteit laat zich zien in indicatoren, niet in één cijfer.
  Stabiliteit, technische validiteit en consensus zijn geen maat voor juridische juistheid.

## Wat er staat

Kort en alleen als wegwijzer; de inhoud staat in de genoemde documenten.

- **Annotatiedomein, contract 2**: een laag per bronnode, lokale ankers, review en audit, directe
  projectie naar `urn:jas:graph:v2:<laag-id>`, leestools voor Lex →
  [`architectuur/annotatie-bronnodes.md`](architectuur/annotatie-bronnodes.md),
  [`wetsanalyse-workbench/jas-annotatie-ontologie.md`](wetsanalyse-workbench/jas-annotatie-ontologie.md).
- **Hybride annotatieketen `hybrid_v1`**: detectoren → kandidaten → kleine classifier → gerichte
  review; sinds PR 18 de enige route →
  [`architectuur/adr-001-hybride-jas-pijplijn.md`](architectuur/adr-001-hybride-jas-pijplijn.md),
  [`architectuur/adr-002-taalprovider.md`](architectuur/adr-002-taalprovider.md).
- **Herkomstspoor, eerste helft**: graafcontrole (#517), SSE-fasen met duur en dekking (#518),
  JAS-vocabulairegraaf en leesbare trace-codes (#519), rijke annotatiegraaf schema 3 (#520),
  Critic-restanten weg (#521), JAS-subtype machineleesbaar (#523). Dat zijn PR 1–4 van spoor B;
  PR 0 is af: productie draait `v1.7.0` (1 okt) en projecteert; de api logt elke tien minuten
  `annotatie_graafcontrole` met 0 afwijkingen (geverifieerd 5 okt via `azure-infra` → `telemetrie`).
- **Herkomst en dekking in de werkplek** (spoor B PR 5a, 5b, 6; op productie sinds `v1.8.0`, 5 okt):
  de Waarom-uitklap op de reviewkaart en in de graafinspector met leesbare namen uit de vocabulaire
  (#570); revisiehistorie per laag, alleen-lezend (`GET lagen/{id}/revisies`, #572); ongedekte
  zinsdelen onderstreept in het documentpaneel, zelf markeren vanaf zo'n zinsdeel en een
  dimensie-overzicht (#573); de laag *Dekking* in de 3D-graaf (6b) →
  [`frontend/CLAUDE.md`](../frontend/CLAUDE.md), [`architectuur/annotatie-bronnodes.md`](architectuur/annotatie-bronnodes.md).
- **Exports en technisch detail** (spoor B PR 7a #576, 7b): CSV met herkomstkolommen, PDF met
  herkomstzin, beurtmeting en dekking, JSON v3 met schema (`GET export-schema`), TriG via
  `bouw_graaf` (`api/app/annotatie_export.py`); in de werkplek per markering de RDF en de
  graafcontrole van haar laag (`GET elementen/{id}/graaf`, `graafcontrole.controleer_laag`).
- **Grenskeuze** (spoor B PR 8): de grensopties van de keten als chips op de reviewkaart; de
  beslissing `grens` laat de api het anker uit de bron rekenen.
- **Herkomst in de 3D-graaf** (spoor B PR 10): markeringsknopen dragen herkomst, aandacht, subtype,
  beslist_door en twijfel; *Lagen* heeft een markeringsfilter, de inspector toont herkomst en aandacht.
- **Zoekfilters op herkomst** (spoor B PR 9): `search_annotaties` en `POST zoeken` filteren op
  herkomst, aandacht, subtype, beslist_door en twijfel; in SPARQL én opnieuw tegen Postgres.
- **Citatie-chips** (spoor B PR 5c): een vindplaats in het antwoord van Lex die éénduidig bij een
  bron hoort, opent een bronkaart (`frontend/lib/citaties.ts`, `CitatieChip`).
- **Uitleg en dekking verdiept** (#605, #606, #614): de toelichting in twee lagen met een reden per
  alternatief, deterministisch uit het bewijs (`agent/jas_pipeline/uitleg.py`); per dimensie ook
  wat er gevonden is (`jas:aantal`); zinsdelen die alleen als geheel geraakt werden
  (`jas:alleenAlsGeheel`). Alles additief in projectie, SHACL en export-schema v3.
- **Vervolgvragen in één gesprek** (#607–#612, #616): gespreksfocus (`agent/focus.py`), een
  supervisor die een vervolgvraag zelfstandig herschrijft, grounding over het gesprek
  (`agent/bronregister.py`), `overzicht_annotaties` en annotatietools voor `duiding`, en het
  letterlijk maken van een bijna-letterlijk citaat (`grounding.herstel_citaten`). Gemeten met de
  gesprekseval (`run_eval.py --gesprek`): 7–9 → 11–12 van 12 vervolgbeurten →
  [`metingen/gesprek-vervolgvragen-2026-10-06/`](architectuur/metingen/gesprek-vervolgvragen-2026-10-06/README.md).
- **Samenhangsgraaf** (#540–#546): `GET /v1/annotatie/samenhang` (`api/app/samenhang.py`,
  capability `samenhang`) en de graaf in de werkplek, sinds okt 2026 een 2D-graaf op sigma.js +
  graphology (`components/graaf/Graaf.tsx`, rekenkern `lib/graaf/`) in plaats van de 3D-krachtgraaf;
  `GET /v1/annotatie/graaf` levert de hele kennisgraaf (schakelaar *Dit antwoord | Hele kennisgraaf*,
  met de nadruk op wat het antwoord noemt; een overzicht opent hem direct). Die staat als tab *Graaf* in het
  annotatiepaneel en opent ook via "Bekijk … in de graaf" onder chatbronnen. Hij toont de bronstructuur, markeringen met hun
  JAS-klasse en de letterlijke verwijzingen één stap in en uit. Randknopen zijn bij te laden, en er
  zijn zoeken, lagen, een inspector met *Open brontekst* / *Vraag Lex hierover* en live bijwerken na
  een mutatie. Afstand en positie hebben geen juridische betekenis. Browsertest:
  `frontend/scripts/test-samenhang.mjs`.
- **Annoteren per lid of subbepaling** (#550–#553): één artikel per vraag (meer artikelen = een
  werkgebied, spoor D), een keuzekaart met de stand per lid, meerdere leden als één run met een
  laag per lid (`agent/reeks.py`), een blok per lid in het gesprek en bladeren door de reeks in het
  paneel → [`architectuur/annotatieketen.md`](architectuur/annotatieketen.md) (*Afbakening*,
  *Keuze van de bronnode*, *Reeks*).
- **Validatie-infrastructuur V1–V6**: referentieset v1, adjudicatieprotocol, blind formulier,
  fouttaxonomie v2, beslisregister, contractfouten en reviewload gesplitst, en een rapport per laag
  (#525–#530) → [`architectuur/onderzoek-empirische-validatie.md`](architectuur/onderzoek-empirische-validatie.md) §16.
- **Actuele nulmeting** →
  [`architectuur/metingen/hybrid-v1-baseline-2026-09-29/`](architectuur/metingen/hybrid-v1-baseline-2026-09-29/README.md).
  Deze vervangt de freeze van 27 september als vertrekpunt.

## Open sporen

| Spoor | Onderwerp | Stand |
|---|---|---|
| A | Juridische validatie van `hybrid_v1` (V7) | Wacht op mensenwerk: 0 casussen `adjudicated` |
| B | Herkomst zichtbaar in werkplek en exports | Af: alle PR's gebouwd en op productie (`v1.11.0`) |
| C | Leerlus en knowledge-check | Te herijken |
| D | Activiteit 3: werkgebieden en begrippen | Gebouwd en op acceptatie: de leveringen in *Leveringen en fasen*, laatste PR #703; open: G2 (meten en valideren) |
| E | Kennisbank (tweede corpus) | Herschreven op ADR-019 (F4, 3 dec 2026): scope `platform` van het documentdomein, gebouwd in plan fase 5 §5f (#2073–#2076); originelen voorlopig in Postgres, naar Blob Storage bij 200 documenten of 2 GB (K5); open: de meting na de uitrol |
| F | Activiteit 1 in het gesprek: werkgebied bepalen | F0–F3f gebouwd (vraagkaarten, startactiviteit a, de agents, toen onder de supervisor; die is met ADR-016 §A7 weg, 15 nov 2026, en de agents staan nu achter de centrale agent), laatste PR #731; open: het *Vervolg* in de sectie |
| G | Lex als projectgerichte werkplek (mock-up v4) | G1–G5 gebouwd (gesprek bij een werkgebied, de projectpagina, eigen pagina's per object, het contextpaneel, de begripskaart in NL-SBB-volgorde) |
| H | Structuur: begrippen per term, bepalingen als boom | H1–H4 gebouwd (plek van een bepaling, bronvoorstellen met vinkjes en actiebalk, geen sneltoetsen, deelvragen met structuur, begrippenkader per term) |
| I | Begrippen volgens NL-SBB met uitleg in B1, TOOI, één bedieningsstijl | Af: I5, I1–I4, I6, I7 gemerged (#752–#756, #762, #763), het thema als vraagkaart erna; open: de meting `eval.uitleg_eval` (3 runs, kost geld) |
| J | Bronselectie in het gesprek, per deelvraag | Gebouwd en gemerged (#765); de zoekkant is daarna doorontwikkeld, zie de sectie |
| K | Eén bronnenlijst, deelvragen zonder begrip, rustige panelen, één stijl | K1–K5 gemerged (#767–#771) |
| L | Getypte bepalingen bij het samenstellen, één plek voor de bronnen per deelvraag | Af: L1 (#772), L2–L3 (#773) |
| M | Betekenisonderzoek: begrippen vanuit hun juridische context | M1–M4 gemerged (#774–#777) |
| N | Begrippen: nieuwe bediening en generieke begrippen | Gemerged (#836–#847) en op acceptatie, met de opvolging van de review (#848–#852) |
| P | Antwoordsjablonen: vaste vorm per vraagtype (ADR-008) | Gebouwd: `begrip`, `bepaling`, `duiding`, `annotaties`; de overzichtsroute bewust zonder sjabloon. Open: tokens en duur meten, `verwijzingen` als blok alleen als het vast kan, en de eval `gesprek` (kost geld) |
| O | Acceptatietesten via MCP | Accounttoken en acceptatie-MCP gebouwd, eerste scenario gedraaid; de regelspecialist werkt sinds R1 (#1768) met de afleidingsregel als object in Lex (de zin "buiten Lex zolang er geen regel als eigen object is" in de sectie is daarmee achterhaald); open: de fixtures voor de Playwright-mocks |
| R | Verbeterplan uit de applicatiereview (6 nov 2026) | Ronde 1 en 2 gemerged (t/m #951); ronde 3 als losse PR's (#963–#985), zie de sectie. Uitgesteld: F2, F3, E4, E6, H5; bij de eigenaar: G2 (meldkanaal), G4, G9 |
| S | Multi-agent regie binnen een werkgebied (ADR-012) | Gebouwd (#1081, #1082, #1085, #1087, #1088, #1100) en op acceptatie gemeten (8 nov 2026); open: zie de sectie |
| U | De centrale agent met subagents (ADR-016) | Af: A1–A7 gebouwd en gemeten (A6: slotmeting #1562), de supervisor en de vlag `CENTRALE_AGENT` zijn weg, en sinds `v1.14.0` (15 nov 2026) draait de centrale agent op productie. De bevindingen uit de E2E Rekeningafspraken (B-1, B-3, B-6, het denkproces D-1–D-15) staan op acceptatie (16 nov 2026). Open: zie *Centrale agent na A6*, en B-2 (vraagt een meting) |
| Q | Lex Bench: een onafhankelijke kwaliteitslaag, eerst op de bronselectie | Plan goedgekeurd (16 nov 2026, besluiten in §22). Gebouwd en gemeten op 17 nov 2026: het nulpunt van arm L1 op de zes ontwikkelsets (LB1, `metingen/lex-bench-2026-11-17-nulpunt`), de bench-analist, de bevroren teamverwachting en de reviewer (LB2), en de pilot LB3 op drie casussen (`metingen/lex-bench-2026-11-17-pilot`), met `eval/lex_bench*.py`. Het doel van §20.5: twintig casussen (vijf blind), een blind agententeam naast Lex, recall, precisie en overlap, geen automatische goedkeuring; deel B: één testset per meetas, opruimplan en de kwaliteit van de componenttests. [`architectuur/plan-lex-bench.md`](architectuur/plan-lex-bench.md) |
| T | De context van een beurt zichtbaar: contextmeter en `/context` (ADR-015) | Plan goedgekeurd en na review herzien (12 nov 2026); stap 1–6 gebouwd en gemeten dezelfde dag (o.a. 21537e67, 0f2419a2; `metingen/contextweergave-2026-11-12/`): context én verbruik per beurt, geen extra telaanroepen, de boom via de api, niets wacht op ADR-016. [`architectuur/plan-contextweergave.md`](architectuur/plan-contextweergave.md) |
| V | Activiteit 3b: afleidingsregels in Lex | **Herzien in [ADR-021](architectuur/adr-021-afleidingsregels-terug-naar-de-basis.md) (18 dec 2026): terug naar boek en handleiding, de UI van een begrip, de jurist maakt en bewerkt zelf, Lex stelt alleen voor; PR 0–8 in de bouwvolgorde daar.** Daarvoor: R0 ([ADR-018](architectuur/adr-018-afleidingsregels.md)), R1 (de regel in de api, #1768) en R2 (de regelkaart, de keten en het overzicht in de zijbalk, #1770) liggen er. De agentische laag is aangenomen op 19 nov 2026 ([bijlage A](architectuur/adr-018-bijlage-agentische-laag.md), alle dertien keuzes). Daarna gebouwd: R3 (open punten op de regel, #1774, na lessenbundel 4), R4 (het importscript voor Termijnen, #1781) en R5 (de regels-agent zonder model met `werkvoortgang`, #2207, bijgesteld in #2212; `opstellen` is nog een proef). R6 (de modelstappen) is niet gebouwd. Open migratie: de bronselectie (`bronselectie_voortgang`) gaat naar de generieke `werkvoortgang` die R5 invoert, in een eigen PR, met een test die elke soort langs dezelfde standen laat lopen. [`architectuur/plan-afleidingsregels-in-lex.md`](architectuur/plan-afleidingsregels-in-lex.md) §13 |
| W | Terugkoppeling van de contenttoets naar de kennisbank | Plan besloten (3 dec 2026, P1–P8 telkens het voorstel); T0–T5 gebouwd (#2123), T1, T4 en T5 gemeten en T6 vervallen (#2136): bij *niet in de bron* wijst de redacteur het beleid aan, een voorstel gaat langs een beheerder naar de kennisbank (of als importverzoek naar de graaf); de kennisbank wordt een tweede bron van de toets, met het label *volgens beleid*; besluit 3 en 5 van de contenttoets zijn bijgewerkt. Eerst: T0 (afspraken) en T1 (importverzoek). [`architectuur/plan-contenttoets-bronnen.md`](architectuur/plan-contenttoets-bronnen.md) |
| X | De kennis van Lex als één geheel: documenten aan de graaf, ketens over de lagen, eerst ankeren | Plan besloten (4 dec 2026, KR1–KR11 telkens het voorstel). Gebouwd en gemeten (4 dec 2026): X0, X1a–c, X2a/X2b, X3a, X4 (ADR-020, X4c), X5c (V2, V4, V6–V10), X6, X10; vervallen: X0c, X2c, X3b, X7b, X8. Eindmeting op tien ketens: −19% tokens en −0,7 ronde per beurt, `omgeving` in vijf van tien beurten, maar volledige paden 4 → 4: de winst ligt nu in de vervolgstap na het anker (§7 *Eindbalans*). Op productie sinds `v1.19.1` (5 dec 2026). Eindbeeld: vaste identiteiten, getypeerde verbindingen (*noemt* door code, *werkt uit* door een mens), de normhiërarchie als rang op het brontype, één peildatum over alle bronnen. De volgorde was: eerst X0 (een ketenset over de lagen en een gekalibreerde beoordelaar) en X1a (wetsverwijzingen in documenten herkennen, zonder model); daarna de ankerstap, de omgevingstool en het zichtbare pad, met per spoor de profielen, tools en registers in de agentische laag (§6a). Embeddings volgen de beslisregel van 5g. [`architectuur/plan-kennis-retrieval.md`](architectuur/plan-kennis-retrieval.md) |

---

### A. Validatie `hybrid_v1`: V7, en dan stoppen

**Doel.** Vaststellen of de keten juridisch juist annoteert. Alle huidige kwaliteitscijfers
(F1 39% → 49%, ankerdekking 47% → 84%) zijn ankerdekking op *provisional* referenties, geen recall.

**V7 — baseline op de adjudicated set.**
1. Het protocol en formulier uit V1–V2 uitvoeren met echte beoordelaars. De PR landt pas als
   **≥ 20 casussen `adjudicated`** zijn die alle 13 klassen en de constructiematrix (§10.3) dekken.
2. Meten met ≥ 3 runs (stabiliteit: 5), een vastgelegd manifest (commit-SHA, image-digest,
   detectorversies, `agent_versie`) en held-out eenmalig.
3. Rapport in `architectuur/metingen/`.

**Daarna stoppen.** Er komt een nieuw onderzoeksdocument met de dominante foutcategorieën,
juridisch tegenover technisch, klassespecifieke problemen en kandidaat-, span-, relationele en
contractproblemen. Pas dan gelden de beslispoorten (§15 van het onderzoek).

**Tot V7 af is:** geen nieuwe semantiek of architectuur in de keten. De stopcriteria staan in het
onderzoek §18. Blijvend verboden zijn promptpatches als primaire oplossing, nieuwe agentrollen, een
Critic, model voting, confidence-percentages en grotere modelvrijheid.

**Uitzondering (6 okt 2026): vier aantoonbare detectorfouten in art. 9 lid 5.** De gebruiker
besloot ze nu te herstellen, robuust en gemeten, in plaats van tot na V7 te wachten. De scope is
beperkt tot de detectoren:

- **C**: precieze functiespans;
- **B**: een rechtsgevolg als hoofdzin;
- **A**: een document of handeling is geen rechtssubject;
- **D**: de context van een nominalisatie.

Er is geen promptwijziging, geen nieuwe agentrol en geen tegenbewijs-semantiek (dat is kandidaat
1). Elke fix heeft een criterium dat vóór de nulmeting is vastgelegd. De meting claimt op v1
uitsluitend "geen regressie". De winst geldt alleen voor de diagnostische conceptcasus `IW05`
(onderzoek §18.6). Kandidaten 2, 3 en 10 blijven ná V7. **Uitgevoerd**, met alle vier de fouten weg
op IW05. Op v1 gaat geen anker verloren, maar de precisie is 2 procentpunt lager; dat is met drie
rondes niet van run-variatie te scheiden. Meting en criteria:
[`metingen/hybrid-v1-iw05-fixes-2026-10/`](architectuur/metingen/hybrid-v1-iw05-fixes-2026-10/README.md).

Valt eveneens onder deze uitzondering, omdat het een spellingsgat is en geen interpretatiekeuze:
telwoorden als opbouwregel in plaats van een vaste lijst (#613; "eenentwintig dagen" werd geen
Tijdsaanduiding). Ankerdekking gelijk (89%).

**Kandidaten na V7** (alleen met de V7-baseline als vergelijkingspunt; zie ook de
bekende beperkingen in [`architectuur/annotatieketen.md`](architectuur/annotatieketen.md)):
1. Candidate- en EvidenceHypothesis: ondersteuning en tegenbewijs per klasse.
2. Generieke NP uitsluitend als syntactisch bewijs.
3. Een minimaal NormFrame (predicaat, clause, voice, drager/object).
4. Een ComparisonFrame en een DerivationFrame (operanden, invoer/uitvoer).
5. Regelgebonden bewijssterkte en een expliciete routingpolicy.
6. Contextuele disambiguatie van connectieven (vergelijking, hoedanigheid, ellips).
7. Een specialistische JAS-classifier, getoetst op contractfouten.
8. De geplande regels `tijd.voorzetselgroep`, `delegatie.grondslag_wti`, `waarde.numeriek`,
   `feit.gebeurtenisbijzin`, en een eigen route voor Delegatie-invulling.

9. **Relaties tussen elementen** als additieve laag in de projectie: voorwaarde → gevolg,
   vervalmoment, invoer en uitkomst van een afleiding. Bewijs: art. 9 lid 5 (concept `IW05`).
10. Een **deterministische nestingregel** (validatie, géén Critic): een genest element moet een andere
    juridische functie hebben dan het element waarin het ligt.

Kandidaten 1, 3–6 en 9 zijn uitgewerkt in
[`architectuur/verbeterplan-jas-pipeline-2026-10-08.md`](architectuur/verbeterplan-jas-pipeline-2026-10-08.md):
bewijs per hypothese, gerichte frames en relaties, in vier PR's achter een proefvlag. Dat werk start na V7.

Kandidaten 2, 3, 4 en 6 hebben in art. 9 lid 5 een concreet voorbeeld: zie de casus onder *Bekende
beperkingen* in [`architectuur/annotatieketen.md`](architectuur/annotatieketen.md) en de
conceptcasus [`IW05`](wetsanalyse/referentieset/concept/IW05.json). Die concepten gaan pas mee in
een meting als een jurist ze heeft beoordeeld.

Open vragen die V7 moet beantwoorden staan in het onderzoek §17.

---

### B. Herkomst zichtbaar in werkplek en exports

**Doel.** De rijkdom van `trace` en run-meting (bewijs, detectoren, regels, twijfel, resolutie,
dekking) moet zichtbaar worden voor de jurist, en aantoonbaar correct in de graaf en in exports.
De samenhangsgraaf is de plek waar die herkomst ook ruimtelijk zichtbaar wordt, naast de tekst.

**Besluiten van de gebruiker:**
- regel-id's worden getoond als leesbare naam, met het id in een tooltip;
- vrij selecteren blijft bestaan naast voorgestelde grenzen;
- de exacte modelvraag komt in de JSON-export;
- beoordelingen komen in de graaf **zonder personen**;
- de samenhangsgraaf is dé graaftab van het paneel. De Turtle van een markering en de
  graafcontrole-status komen onder "technisch detail" in de graafinspector en in de export.

**UI-richting.** De huidige opzet blijft: een gespreksvenster met de annotatie als zijpaneel. Die
volgt zo dicht mogelijk de patronen van Claude: een ingeklapt stappenblok met fasen en duur, het
antwoord als proza met citatie-chips die een bronkaart openen, een zijpaneel met revisiehistorie en
de tabs *Tekst / Dekking / 3D-graaf*, en bij tekstselectie *Markeer als… / Vraag Lex*.

De huisstijl (lintblauw, Fira, JAS-kleuren) blijft.

**Werkwijze.** Per PR: branch → PR → `poort` → squash-merge. Contracten blijven additief, beide
SSE-wegen blijven gelijk en drift-tests gaan mee. Elke PR die graph-qa raakt draait ook zónder spaCy
(`uv run --isolated --extra dev pytest -q`).

Alle PR's van dit spoor zijn geleverd; zie *Wat er staat*. Wat hieronder over werkwijze en
verificatie staat, blijft gelden voor vervolgwerk aan de herkomst.

**Verificatie.** Per PR: api `uv run pytest`, graph-qa met en zonder spaCy, frontend
`npm test`/typecheck/`npm run test:browser` (met `test-samenhang.mjs`) en `poort`. Acceptatie live:
één bepaling annoteren en beoordelen, dan geeft `graafcontrole` 0 afwijkingen en is SHACL conform.
Daarna op productie. De werkplek doorlopen in Chrome: uitklap, chips, dekking, de 3D-graaftab
(inspector, dekkingslaag, technisch detail) en export in 4 formaten.

---

### C. Leerlus en knowledge-check — te herijken

Uit de oorspronkelijke workbench-fase 2 staan nog open:
- **lessons-learned** (`{pattern, trigger, resolution}` per JAS-klasse);
- een **pre-flight** vóór het annoteren (vergelijkbare artikelen en eerdere fouten ophalen);
- een **knowledge-check** vóór publicatie (consistentie met graaf en bestaande annotaties).

Die zijn ontworpen voor de generatieve keten met Critic, en die keten is met ADR-001 PR 18
verdwenen. Een few-shot-lus op eerdere beslissingen botst bovendien met het principe dat kennis in
regels en tests hoort en niet in prompts, en met de stopcriteria van spoor A.

**Eerst beslissen, niet bouwen:** blijft de leerlus een doel? Zo ja, in welke vorm? Te denken valt
aan beslissingen als regressiefixtures of als detectorregel-kandidaten in plaats van promptcontext.
En wordt de knowledge-check onderdeel van spoor D (ontdubbeling over een werkgebied)? Niet vóór V7.

---

### D. Activiteit 3: werkgebieden en begrippen

**Doel.** De analist brengt bepalingen samen in een werkgebied en formuleert daarop begrippen,
steeds verbonden met de geannoteerde bronpassages. Lex stelt groeperingen en begrippen voor, de
analist beoordeelt, formuleert en corrigeert; beginnen vanuit een eigen elementselectie kan ook.
Nu draagt het platform `scope: "act2"`; bij levering 1 gaat die afbakening in `CLAUDE.md` mee.

Bronnen:
- *Handleiding Wetsanalyse in de praktijk* §3.5 (pp. 35–44);
- *Leidraad voor Wetsanalyse op maat*, "Ad 3";
- het boek, hoofdstuk 3, stap 3.

Alle drie zijn lokaal-only. Daarnaast is gebruikt:
[NL-SBB 10 okt 2024](https://docs.geostandaarden.nl/nl-sbb/def-st-nl-sbb-20241010/), vastgelegd als
begrippencontract in [ADR-003](architectuur/adr-003-nl-sbb-begrippencontract.md). Het onderzoek
naar bronselectie, taalpatronen en retrieval staat in
[`onderzoek-werkgebied-en-begrippen-2026-10.md`](architectuur/onderzoek-werkgebied-en-begrippen-2026-10.md);
het INT-terminologieonderzoek in
[`onderzoek-int-terminologie-2026-10-08/`](wetsanalyse/onderzoek-int-terminologie-2026-10-08/README.md).

**Methodische uitgangspunten.**
1. Verschillende formuleringen kunnen één begrip aanduiden, ook over artikelen en regelingen heen.
2. Dezelfde formulering kan verschillende betekenissen hebben. Tekstgelijkheid is aanleiding tot
   vergelijking, geen bewijs.
3. De juridische context bepaalt de betekenis mee, bijvoorbeeld een definitie, uitzondering of
   verwijzing elders.
4. Een begripsdefinitie is geen rekenregel. Definitie, letterlijke brondefinitie en toelichting op
   de interpretatie blijven onderscheiden.
5. Voorbeelden, ook grensgevallen en tegenvoorbeelden, toetsen de afbakening.
6. Begrippenvorming kan activiteit 2 corrigeren of het werkgebied uitbreiden; het proces is
   iteratief.

Afleidingsregels, scenario's en RegelSpraak vallen **buiten** deze reeks. Een begrip kan wel alvast
voor een afleidingsregel worden vastgelegd.

**Uitgangssituatie.** Het werkgebied is nu een vrij tekstveld, in v2 leeg. Er zijn geen opgeslagen
betekenisgroepen en geen analysebegrippen; de JAS-begrippen in de vocabulaire zijn classificaties.
`tools/nl-sbb-begrip` is een los hulpmiddel. Samenhang zit in `api/app/samenhang.py` en
`frontend/lib/graaf/`: een samenhangsgraaf per bepaling (`/v1/annotatie/samenhang`), die
de tab *Samenhang* en de werkgebiedgraaf als basis kunnen hergebruiken. De runstore overleeft een procesuitval nog niet. De keten `hybrid_v1`
hoeft niet te veranderen.

Voor het vinden van bronnen ligt er al het volgende:
- `overzicht_bouwen` (`tools/graph-qa/agent/overzicht.py`) zoekt deterministisch op tekst, opbouw,
  definities en trefwoorden. Hij volgt geen verwijzingen, gebruikt geen semantiek en geeft geen rol
  of bewijs per bepaling.
- De graaf kent verwijzingen (`bwb:verwijstNaar`, gereïficeerd als `bwb:Verwijzing`) met
  `queries.follow_verwijzingen` en `referenced_by`. Ze zijn **niet getypeerd naar functie**:
  `soort` is alleen INTERN, EXTERN of TEKSTUEEL.
- `bwb_similarity` is SemanticVectors op alleen `bwb:tekst`, zonder context.
- De graaf houdt één toestand per regeling. Een peildatum is in de praktijk dus de actuele
  toestand.
- Er is geen retrieval-benchmark: `eval/retrieval_smoke.py` toetst alleen of er iets terugkomt.

#### Werkgebied als node

Een werkgebied heeft een stabiel ID, naam, analysevraag, afbakening, gewenste peildatum, status en
revisie. Het heeft een eigen begrippenkader en bronselecties.

- **Bronselectie** is een eigen object met gekozen bereik, rol, reden en bronstand. In de GUI
  verschijnt het als één lijn werkgebied → artikel.
- Een artikel kan in meerdere werkgebieden staan. De bronnode en annotaties worden gedeeld, de
  begripskoppelingen zijn contextgebonden. Een werkgebied is **nooit** `parent_iri` van een artikel.
- Een selectie is expliciet: deze node, of deze node met onderliggende onderdelen (standaard het
  hele artikel, vooraf getoond).
- Een selectie heeft een rol: **analyseren** of **contextbron**. Een contextbron ondersteunt
  bijvoorbeeld een definitie, maar zet haar annotaties niet in de werkvoorraad.
- Bij overlap telt elk element één keer. Een element dat gedeeltelijk buiten de selectie valt krijgt
  een melding en wordt niet stil verbreed.
- Een verwijzing naar een niet-opgenomen bepaling verschijnt als suggestie. Een niet-beschikbare bron
  blijft een open punt.
- Peildatum en technische snapshot zijn gescheiden. Is de historische stand niet leverbaar of niet
  geverifieerd, dan toont de werkplek dat.
- IRI's zijn gebaseerd op UUID's: `urn:wa:werkgebied:<uuid>`, `urn:wa:begrip:<uuid>`. Voor de
  projectie komt er een named graph `urn:wa:graph:werkgebied:<uuid>`. Voor publiceerbare HTTP-URI's
  moet later een eigen domein gekozen worden.

#### Bronnen vinden voor een werkgebied

Lex stelt bepalingen voor, de analist neemt ze op. Een voorstel is een **kandidaatbepaling**, een
eigen object naast de bronselectie:

- **Herkomst en bewijs per methode**: welke methode vond hem, en waarop (verwijzings-ID,
  definitie, zoekhit). Vinden meerdere methoden dezelfde bepaling, dan is dat één kandidaat met
  meerdere bewijsgronden.
- **Rol**: *kern* (regelt het onderwerp zelf), *afhankelijkheid* (nodig om een kernbepaling te
  begrijpen of toe te passen: definitie, uitzondering, termijn) of *aanverwant* (mogelijk
  relevant, noodzaak niet aangetoond).
- **Status**: voorgesteld, opgenomen (wordt een bronselectie met rol analyseren of contextbron),
  later, of **uitgesloten met reden**. Een uitgesloten kandidaat stelt Lex niet opnieuw voor.

Ontdekmethoden, van sterk naar zwak bewijs, allemaal zonder model:

1. handmatig, vanuit zoeken, een annotatie of de graaf;
2. verwijzingen in en uit (`queries.follow_verwijzingen`, `referenced_by`);
3. definities van termen die in de selectie voorkomen (`bwb:definieertBegrip`);
4. tekst en opbouw: de queries achter `overzicht_bouwen`;
5. `bwb_similarity`, als zwakste signaal. Semantische gelijkenis is geen bewijs van juridische
   toepasselijkheid.

**Verwijzingen gericht volgen**, volgens het beleid in de skill
([`verwijzingen-volgen.md`](../.claude/skills/wetsanalyse/references/verwijzingen-volgen.md)):
diepte 1 vanaf de kernbepalingen, verder alleen langs een concrete afhankelijkheid. Blind
uitbreiden langs de graaf maakt de selectie aantoonbaar slechter (zie het onderzoek). **Nieuw
nodig:** de functie van een verwijzing deterministisch afleiden uit de context van haar anker, bijv.
een anker in een brondefinitie → *definitie*, na "in afwijking van" → *uitzondering*. Dat is een
afleiding in de leeslaag, geen importwijziging. Zolang die er niet is, toont de werkplek "functie
onbekend".

**Analysevraag en deelvragen** (optioneel). De analist kan de analysevraag opdelen in deelvragen
("welke termijn geldt?", "wat is het startmoment?"). Een kandidaat kan een deelvraag dekken. De
**dekkingscheck** toont welke deelvragen, en welke JAS-bouwstenen van de kernbepalingen (subject,
object, rechtsfeit, voorwaarde, tijd, uitzondering), nog zonder bron zijn. Dat is een onderbouwde
volledigheidsindicatie binnen de vraag, geen garantie.

Uitbreiden en afbakenen horen bij elkaar: een selectie van honderd bepalingen waar er twaalf nodig
zijn is onbruikbaar, ook als ze alles bevat.

#### Elementen, groepen en begrippen

| Object | Betekenis |
|---|---|
| Annotatie-element | Geclassificeerde passage op een concrete bronstand (bestaat al) |
| Betekenisgroep | Voorstel dat elementen hetzelfde begrip aanduiden; werkmiddel en herkomst van het voorstel |
| Begrip | Vastgelegde betekenis: naam, definitie, voorbeelden, eigenschappen |
| Begripskoppeling | Beslissing dat een element een begrip aanduidt of een definitie ondersteunt |
| Begripsrelatie | Inhoudelijke relatie tussen begrippen, met eigen onderbouwing |

- Een filter op JAS-klasse levert geen synoniemen op. Subject + object + voorwaarde van één
  rechtsbetrekking vormen geen begrip, maar krijgen relaties.
- Beslissingen per groep: nieuw begrip, koppelen aan bestaand begrip, splitsen, combineren,
  element eruit halen, parkeren met reden. Geen van die beslissingen wijzigt de annotaties.
- Een groep mag uit één element bestaan. Een aparte groepsgoedkeuring vóór het begrip is niet
  verplicht.
- Een element kan in meerdere kandidaatgroepen staan. Als duiding heeft het binnen één werkgebied en
  geldigheidscontext in beginsel één **primair** begrip. Andere rollen worden apart vastgelegd.
- Verschillende JAS-klassen in één groep zijn een controlesignaal, geen verbod.
- **Een term is nog geen begrip.** Een termkandidaat (een formulering met lemma en woordgroep) mag
  zonder begrip blijven staan, als "zwevende term" zoals in TermWerk. De begrippenwerkplek heeft
  daarvoor een lijst *Termkandidaten*.
- **Kwalificatie is geen synoniem.** "X geldt als Y" en "X wordt aangemerkt als Y" leveren een
  kwalificatie- of fictierelatie op, nooit automatisch één begrip. "Onder X wordt mede verstaan"
  is een inclusie, "onder X wordt niet verstaan" een uitsluiting en dus negatief bewijs.
- **Bewijs heeft een richting.** Elk signaal bij een kandidaatkoppeling is *steun*, *tegen* of
  *onbeslist*. Er is geen gecombineerde score. De uitkomst van een vergelijking is een van: zelfde
  betekenis, verwant maar ander begrip, betekenisverschil, onbeslist.
- **Begripstype als werkindeling**: entiteit, actor, toestand, gebeurtenis, eigenschap, relatie.
  Dat helpt bij het kiezen van een definitiepatroon en is geen nieuwe JAS-klasse. Een waarde als
  "zes weken" is een tijdsaanduiding of parameterwaarde, geen begrip.

#### Werkwijze voor de gebruiker

1. **Werkgebied maken**: naam, vraag, afbakening; bronnen toevoegen vanuit zoeken, een annotatie of
   de graaf.
2. **Elementen inventariseren**: alle actuele, niet verworpen elementen in scope. Onbeoordeelde
   elementen mogen als input dienen, met zichtbaar voorbehoud.
3. **"Stel begrippen voor"** (hoofdactie) op het hele werkgebied of een selectie.
4. **Bronnen vergelijken**: alle passages naast de definitie; elementen toevoegen, verwijderen,
   splitsen of koppelen.
5. **Begrip uitwerken**: vanaf een lege kaart of met hulp van Lex.
6. **Beoordelen** van inhoud én koppelingen. Onbeoordeelde dragende annotaties worden apart
   beoordeeld.
7. **Bijhouden**: nieuwe bronnen leveren nieuwe voorstellen op, wijzigingen leiden tot gerichte
   herbeoordeling.

**Accorderen kan** als naam, definitie, context, dragende koppelingen, voorbeelden en de vereiste
annotatiebeoordelingen compleet zijn en er geen onopgelost betekenisconflict is. Eigenschappen
verschillen per klasse. "Minimaal één passend voorbeeld" is een kwaliteitskeuze, geen bewijs. De
voortgang (geannoteerd / beoordeeld / gekoppeld) zegt niets over juridische dekking.

#### GUI

Er komt een navigatie-item **Werkgebieden** met de tabs **Bronnen · Elementen · Begrippen ·
Samenhang**. Zolang Lex vanuit een werkgebied werkt, blijft de naam van dat werkgebied zichtbaar.

- **Begrippenscherm**, drie kolommen:
  - links voorstellen, geaccordeerde begrippen en herbeoordelingen (naam, aantallen, concreet
    aandachtspunt zoals "zelfde term, andere context");
  - midden de begripskaart;
  - rechts de bronpassages, elk apart aanklikbaar. Een samenvatting vervangt de passages nooit.
- **Begripskaart**:
  - naam en alternatieve termen, context, JAS-duiding en geldigheid;
  - definitie, uitleg en onderbouwing;
  - de herkomst van de definitie: letterlijk, samengesteld of geformuleerd;
  - voorbeelden met verwacht oordeel (wel / niet / onzeker);
  - eigenschappen per klasse;
  - relaties, koppelingen, open vragen, status en historie.
- **Splitsen** gaat met selectievakjes. **Combineren** toont eerst een vergelijking; de analist
  kiest welke identiteit blijft, en de oude begrippen blijven vindbaar als vervangen.
- Op kleine schermen kan de analist wisselen tussen Begrip en Bronnen. Alles werkt met het
  toetsenbord; slepen is hooguit aanvullend. IRI's en hashes staan alleen in de details.
- **Lex naast de kaart** met acties als "Verklaar het betekenisverschil", "Zoek de brondefinitie" en
  "Stel een scherpere definitie voor". Een chatantwoord wordt pas opgeslagen als voorstel via de api.
- **Graaf**: compact met werkgebied, bronnen en begrippen; annotaties op verzoek. Een lijn betekent
  alleen wat het relatietype zegt, en voorstellen en geaccordeerde relaties zijn te onderscheiden.
  Bouwt voort op de samenhangsgraaf (lagen, inspector, bijladen), met het werkgebied als cluster.

#### Datamodel

De verdeling over tabellen en JSON-velden wordt bij de implementatie bepaald.

| Object | Kerngegevens |
|---|---|
| `Werkgebied` | ID/IRI, naam, analysevraag, afbakening, peildatum, status, revisie, maker, tijdstippen |
| `Bronselectie` | werkgebied, canonieke bron-IRI, node/subtree, analyse/context, reden, snapshot, geverifieerde bronstand |
| `Kandidaatbepaling` | werkgebied, bron-IRI, methoden met bewijs, rol (kern/afhankelijkheid/aanverwant), gedekte deelvragen, status, reden bij uitsluiten |
| `Deelvraag` | werkgebied, vraag, volgorde, dekkingsstand |
| `Begrippenkader` | ID/IRI, werkgebied, naam, revisie; eerst één per werkgebied |
| `Analysemanifest` | onwijzigbare run-input: scope-revisie, bronstanden, element-ID's en -hashes, laagrevisies, context |
| `Betekenisgroep` | manifest/run, kandidaatleden, motivatie, aandachtspunten, voorgesteld begrip, status |
| `Begrip` + `BegripRevisie` | stabiele identiteit; versies van naam, definitie, uitleg, voorbeelden, context, klasse/subtype, eigenschappen, geldigheid, beoordeling |
| `Begripskoppeling` | werkgebied, begrip/revisie, element-ID, rol, bewaarde bewijsstand, motivatie, reviewstatus |
| `Begripsrelatie` | twee begrippen, relatietype, bewijs, geldigheid, beoordeling |
| `Begripsbeslissing` / audit | actor, actie, tijd, reden, wijziging; ook voor groepsleden en selecties |
| `BegrippenRun` | manifest, model/methodeversie, status, afgeronde batches, resultaten, fouten |

Koppelingen bewaren zowel een verwijzing naar het levende element als de bewaarde bewijsstand.
Als een annotatie verdwijnt, cascadeert dat **niet**: de koppeling wordt gemarkeerd als niet langer
actueel onderbouwd. Werkgebieden zijn eerst gedeeld tussen geauthenticeerde analisten, net als de
annotaties, en iedere mutatie is geautoriseerd en geaudit. Een werkgebied-ID geeft op zichzelf nooit
toegang. Inhoud, beoordeling en actualiteit worden apart bewaard. Een betekeniswijziging levert een
nieuw begrip op met een opvolgingsrelatie; een tekstuele verbetering blijft een revisie.

#### API, agent en graaf

| Route (`/v1/werkgebieden…`) | Verantwoordelijkheid |
|---|---|
| `/` en `/{id}` | aanmaken, lijst, detail, wijzigen met revisiecontrole |
| `/{id}/bronnen`, `/{id}/elementen` | scope onderhouden; volledige, gepagineerde inventaris |
| `/{id}/kandidaten`, `/{id}/deelvragen` | kandidaatbepalingen met bewijs; opnemen, uitsluiten met reden; dekkingscheck |
| `/{id}/begrippen-runs` | starten met manifest, status, stoppen, gerichte herstart |
| `/{id}/groepen` | voorstellen lezen; leden wijzigen, splitsen, combineren |
| `/{id}/begrippen` | zoeken, concepten, revisies, beoordelingen |
| `/{id}/koppelingen`, `/{id}/relaties` | bronduiding en relaties met eigen bewijs |
| `/{id}/samenhang`, `/{id}/export` | begrensde graafweergave; export van een benoemde stand |

Alle mutaties controleren de verwachte revisie en zijn idempotent op een sleutel. Een inhoudelijk
andere herhaling geeft een conflict met een bruikbare vergelijking.

**Verwerking.**
1. De api materialiseert een consistent manifest uit PostgreSQL. Een achterlopende projectie mag
   geen elementen laten verdwijnen.
2. Kandidaatverwantschap wordt gezocht op formulering, normalisatie, klasse/subtype, verwijzingen en
   context. Normalisatie bepaalt nooit zelf de identiteit van een begrip.
3. Per groep worden de volledige passages, bovenliggende context, brondefinities en bestaande
   begrippen opgehaald.
4. Een deterministische beslistabel zet de signalen om in voorstellen. Alleen twijfelparen gaan
   naar een klein model, dat kiest op kandidaat-ID en geen element-ID's of vindplaatsen invoert die
   niet bestaan.
5. Deterministische controles op ID's, bereik, hashes en verplichte velden. Inhoudelijke signalen
   zijn onder meer tegengestelde contexten, circulaire definities en voorbeelden die niet bij de
   definitie passen. De mens beslist.
6. De api bewaart per afgeronde batch en SSE meldt echte voortgang. Na herladen zijn de voorstellen
   er nog.

Hoe Lex groepen voorstelt staat in [ADR-004](architectuur/adr-004-begrippenketen.md): een
hybride keten zoals `hybrid_v1`, met signalen met bewijs en richting, een vaste beslistabel en een
model alleen bij twijfel.

Grote werkgebieden gaan in begrensde batches, gevolgd door een vergelijking tussen batches. Een
gedeeltelijk resultaat wordt als gedeeltelijk gemeld, met het behandelde bereik. **Nieuw nodig:**
persistente batches/checkpoints en herstart op hetzelfde manifest.

**Projectie** na commit, zoals bij annotaties: `skos:Concept`/`prefLabel`/`definition`/`inScheme`,
`skos:ConceptScheme` voor het kader, bronverwijzingen volgens het NL-SBB-profiel, en werkgebied,
selectie en review als eigen uitbreidingen. NL-SBB is vanaf levering 2 het datacontract van
begrippen, niet alleen het exportformaat
([ADR-003](architectuur/adr-003-nl-sbb-begrippencontract.md)). Conform heet alleen wat tegen de
SHACL van de vastgepinde versie gevalideerd is. JAS-classificatie en begripsrelaties krijgen eigen predicaten. Een JAS-label maakt een
begrip geen `skos:narrower` van het methodebegrip. Juridische relaties worden niet platgeslagen tot
`skos:related`. Later krijgt Lex getypeerde begripsleestools (filters: werkgebied, status,
geldigheid). Begrippen zijn analyse-uitkomsten en nooit wettelijke definities.

#### Wijzigingen, historie en dekking

- Een scopewijziging maakt een nieuwe revisie. Lopende runs blijven bij hun manifest en worden niet
  ongemerkt geaccordeerd tegen de nieuwe scope.
- Bij bron- of annotatiewijzigingen worden de werkelijk gebruikte fragmenten vergeleken. Een nieuwe
  snapshot-ID alleen is een signaal, geen ongeldigverklaring.
- Uitbreiding van de scope wordt gemarkeerd als nog te verwerken, met nieuwe kandidaten en gevolgen
  voor bestaande begrippen.
- Een selectie verwijderen laat bron, annotaties en historische koppelingen intact.
- Bij herannotatie volgt geen automatische herkoppeling, maar een voorstel dat ankers, klasse en
  context vergelijkt.
- Een inhoudelijke begripswijziging markeert afhankelijke begrippen voor herbeoordeling.
- Dekking telt elk element één keer: te verwerken / voorstel / geaccordeerd gekoppeld / bewust
  buiten behandeling.

#### Leveringen en fasen

**Gebouwd** (op acceptatie):

| Levering | Resultaat |
|---|---|
| 1. Werkgebied en scope (#659–#661) | node, bronselecties, api-opslag, tabs Bronnen/Elementen/Samenhang, verwijzingen als suggestie, opnemen vanuit graaf en annotatie |
| 2. Begrippenwerkplek (#662–#663) | begripskaart, elementselectie, koppelingen met bewijsstand, beoordeling, poort, historie, JSON/CSV-export |
| 3a. Deterministische voorstellen (#655–#658, #664–#666) | de keten van ADR-004 op het manifest van een werkgebied: groepen, relaties, twijfelvragen; overnemen, splitsen, combineren, koppelen, afwijzen |

**Herzien op 15 okt 2026: een Lex-gedreven stroom.** Na gebruik bleek het vooral handwerk: bronnen,
elementen en begrippen vult de analist zelf, en de voorstellen staan los van de werkplek. Besloten: op
elk punt waar de analist nu handwerk doet, doet Lex een voorstel met bewijs, en de analist beoordeelt
het – in dezelfde vorm als bij annoteren. Wat er staat, blijft het fundament.

```
vraag aan Lex ─► werkgebied: Lex stelt bepalingen voor ─► Lex annoteert wat ontbreekt
             ─► Lex stelt begrippen voor mét concept-kaart ─► review als artefact ─► begrip
             ─► Lex naast de kaart ─► accorderen ─► onderhoud en uitwisseling
```

| Fase | Resultaat | Acceptatie |
|---|---|---|
| AF. Eén artefactmodel – **gebouwd** (AF1 #668, AF2) | `Bericht.artefact {soort: annotatie \| begrippen \| regels, ref, titel}`; chip en artefactpaneel per soort; de werkplek opent vanuit een werkgebied en toont dat; supervisor-route *begrippen*. `regels` (afleidingsregels) wordt alleen gereserveerd | begrippen voorstellen vanuit de chat levert een artefact dat na herladen terugkomt |
| A. Bronnen vinden met Lex – **gebouwd** (#670–#672, meting A4; deelvragen en dekkingscheck volgen) | kandidaatbepalingen (herkomst en bewijs per methode, rol kern/afhankelijkheid/aanverwant, uitsluiten met reden); werkgebied vanuit een overzicht; verwijzingen diepte 1, definities, opbouw, similarity als zwakste; functie van een verwijzing; deelvragen en dekkingscheck | een uitgesloten kandidaat komt niet terug; ablatie per methode op de referentieset bronselectie |
| B. Lex annoteert het werkgebied – **gebouwd** (B1 #674, B2 #675, B3) | werkgebied-annotatierun over de bepalingen van de analysebronnen die nog **nieuw** zijn (per lid, zoals de keuzekaart; plafond 40 per run), met een bevestiging vooraf (aantal, schatting uit de laatste 20 annotatiebeurten, budget, wat niet meegaat) en voortgang als reeksblok; ingangen: tab Elementen (vers gesprek), werkgebiedbalk en de chat | na de run staan de elementen in de inventaris; hergebruik slaat afgeronde bepalingen over; een gewijzigde werkvoorraad start niet stil |
| C. Lex formuleert begrippen (was L3b) – **gebouwd** (C1 #677, C2 #678, C3; meting `metingen/begrippen-model-2026-10-15`) | model voor twijfelparen (alleen *zelfde betekenis* wordt een – gele – groep, ander advies laat de vraag staan); concept-kaart per groep (naam, begripstype, context, definitie met herkomst, dragende passages, voorbeelden) met deterministische toetsen; bestaand begrip zoeken; hervatbare batches | verschillende formuleringen met gelijke betekenis gekoppeld, gelijke woorden met andere betekenis gescheiden; garanties (letterlijkheid, id's) op 100% |
| D. Beoordelen als artefact – **gebouwd** (D1 #681, D2) | reviewlijst zoals bij annoteren (akkoord, aanpassen, afwijzen, splitsen, combineren met vergelijking, toetsenbord), in het artefactpaneel én op de tab Begrippen; akkoord is één transactie (begrip, beoordeelde koppelingen, accorderen als de poort mag), splitsen laat de rest van de groep staan, een onbeoordeelde annotatie keur je ter plekke goed | uit voorstellen een geaccordeerd begrip, zonder leeg formulier |
| E. Lex naast de kaart – **gebouwd** (E1 #683, E2 #684, E3; meting `metingen/kaartacties-2026-10-16`) | vier knoppen op de begripskaart – brondefinitie (zonder model, met plaats: werkgebied, regeling, definitieverwijzing, elders), scherpere definitie, betekenisverschil met een ander begrip, voorbeelden – elk als voorstel onder zijn veld; overnemen, aanpassen of afwijzen; `definitie_door` op het begrip | niets wordt stil overschreven (een veranderde definitie toont toen, nu en voorstel; vervangen is een bewuste keuze); herkomst gaat mee |
| F. Onderhoud en uitwisseling (was L4) – **gebouwd**: F1 (#686, #687), F2 (#688, #689), F3 (#690, #691), F4 (#695 api, #696 graph-qa, F4c werkplek) | in vier deelleveringen: **F1** gerichte herbeoordeling (annotatie én wettekst onder het anker, toen naast nu), voorstel tot herkoppeling (opvolgers na herannotatie, signalen met richting), bevestigen met een tweede bewijsstand, dekking met *buiten behandeling*; **F2** begripsrelaties en opvolging; **F3** NL-SBB-projectie, RDF-export en begrippengraaf; **F4** Lex leest begrippen, overzicht over werkgebieden heen en de chat-ingang voor Lex naast de kaart | een gewijzigde dragende passage verschijnt bij de geraakte begrippen; de oude bewijsstand blijft |

Volgorde: AF → A → B → C → D → E → F. Voorbeelden op de concept-kaart zijn van C naar E verschoven:
ze hebben geen bronanker en horen als voorstel per veld bij Lex naast de kaart. Afleidingsregels (activiteit 3b) en RegelSpraak (activiteit 6) vallen erbuiten; AF legt alleen
hun plek in het artefactmodel vast.

**Besloten voor F (16 okt 2026).** Volgorde F1 → F2 → F3 → F4. Een geaccordeerd begrip met een
gewijzigde dragende passage blijft geaccordeerd en krijgt een vlag; herkoppelen of bevestigen rondt de
herbeoordeling af, zonder statuswijziging. Herkoppelen maakt de oude koppeling historie
(`vervangen_door`), met haar bewijsstand. SHACL bij begrippen is diagnostisch (open keuze 5). F2: *Nieuwe betekenis* kopieert inhoud en passages
(opnieuw open); het oude begrip wordt `vervangen` (alleen-lezen, geen primaire duiding, terug door de
opvolger te verwijderen); combineren van twee begrippen hoort erbij; de analist legt de vier juridische
typen of `verwant` (met toelichting) vast, opvolging alleen via de knoppen. F3: de graaf krijgt **alle**
begrippen met hun status (concept, geaccordeerd, vervangen); de Turtle-export standaard alleen de
geaccordeerde (`inclusief=alle` voor de rest); de NL-SBB-shapes (profiel 1.0.0, CC-BY 4.0) staan
gevendord in `api/app/shapes/` met een hashtoets; de begrippengraaf komt op de tab *Samenhang*, met
data uit Postgres. Bij een antwoord staan begrippen in de ketting (`GET samenhang/antwoord`, 6 nov 2026): wettelijke begrippen uit
de graaf, en begrippen die aan een getoonde markering hangen.

**Besloten voor F4 (19 okt 2026).** Lex leest de begrippen van **alle** werkgebieden; opent de werkplek
vanuit een werkgebied, dan staan diens begrippen vooraan. Hij noemt **alle** begrippen met hun status
(concept, geaccordeerd, vervangen met opvolger), geaccordeerd eerst. `search_begrippen` zoekt met SPARQL
in de F3-projectie en laat de kandidaten door de api bevestigen (`POST /v1/begrippen/verifieer`); loopt
de projectie achter, dan is het resultaat onvolledig. Een begrip is afgeleide duiding: geen bron, geen
grounding. Kaartacties vanuit het gesprek ("zoek de brondefinitie van termijn") starten **direct**, net
als de knop, met de budgetpoort van de kaart-run. Het overzicht *Begrippen* in de sidebar is een
leesingang (`GET /v1/begrippen`, uit Postgres); werkgebieden en begrippen komen (nog) niet in de
rondleiding.

**Na F (19 okt 2026).** Wat na fase F openstond, in leveringen G0–G3:

| Levering | Resultaat |
|---|---|
| G0. Reparaties in de werkplek – **gebouwd** (#698) | onbewaarde begripswijzigingen ook bewaakt bij een link in de sidebar en in het artefactpaneel (`useOnbewaardBewaker`); het begrippenpaneel zegt het als de chip naar een eerdere ronde wijst; de beurtsamenvatting onder de annotatiechip komt uit het bericht |
| G1. Deelvragen en dekkingscheck – **gebouwd** (#699 api, #700 graph-qa, #701 werkplek) | deelvragen bij een werkgebied, optioneel; Lex stelt ze voor uit de analysevraag (overnemen of afwijzen met reden); per deelvraag bronnen en begrippen, en de stand *gedekt* / *nog geen geaccordeerd begrip* / *nog geen bron*; bronnen vinden zoekt ook per deelvraag (methode `deelvraag`, nog niet gemeten) |
| G3. Lex meldt herbeoordeling – **gebouwd** (#702) | Lex en het overzicht *Begrippen* noemen een geaccordeerd begrip waarvan een dragende passage veranderde (`herbeoordelen`). Werkgebieden en begrippen komen bewust niet in de rondleiding (besloten 19 okt 2026) |
| G2. Meten en valideren – **open** | de referentieset bronselectie *Invorderbaarheid* door een jurist laten vaststellen (nu een concept), daarna de ablatie opnieuw, ook voor `deelvraag`; een nieuwe held-out begrippenset met dezelfde term in één bepaling, synoniem/homoniem, "geldt als", inclusie/uitsluiting en een definitie buiten het werkgebied |

Nog niet gedaan: de dekking per deelvraag in de werkgebiedbalk van de werkplek. Buiten deze reeks blijven
hergebruik tussen begrippenkaders, publiceerbare HTTP-URI's en afleidingsregels.

**Besloten (14–15 okt 2026).** Werkgebieden zijn gedeeld. Elke analist mag een begrip accorderen (de
audit legt vast wie). De poort vraagt naam, definitie met herkomst, context, minstens één aanduidende
passage, en dragende koppelingen die beoordeeld en actueel zijn en op een door een jurist beoordeelde
annotatie rusten; een voorbeeld is een kwaliteitssignaal, geen voorwaarde. Eén begrippenkader per
werkgebied, impliciet. Bediening: Lex stelt voor en zelf maken blijft mogelijk.

**Eerste bouwopdracht:** levering 1 en 2 als één werkend pad met twee artikelen uit verschillende
regelingen, bestaande annotaties en één beoordeeld begrip met meerdere koppelingen. Buiten deze reeks
vallen een regelmodel-editor, een scenario-editor, een organisatiebrede begrippenbibliotheek en
automatische samenvoeging tussen werkgebieden.

**Verificatie.**
- **API**: node/subtree, overlap, grensoverschrijdende ankers, contextbronnen, revisieconflicten,
  idempotentie, autorisatie, verwijderen met behoud van bewijs.
- **Begrippen**: synoniem en homoniem, meerdere interpretaties, samenhang zonder synoniem,
  opvolging.
- **Actualiteit**: gebruikte tekst tegenover elders gewijzigd, scopewijziging tijdens een run,
  herannotatie.
- **Agent**: geen gefingeerde ID's, incomplete input zichtbaar, deelresultaten, herstart zonder
  duplicaten.
- **GUI**: de volledige doorloop, ook na herladen en met het toetsenbord.
- **Projectie**: reconstrueerbaar uit PostgreSQL.
- **Proefset**: dezelfde term in een andere context, andere termen met dezelfde betekenis, een
  definitie buiten de scope, en subject/object/voorwaarde. Juristen beoordelen groepering én
  definitie. Ook: kwalificatie tegenover synoniem ("geldt als"), inclusie en uitsluiting, en een
  verwijzing naar een definitie buiten het werkgebied, die als kandidaat moet verschijnen.
- **Bronselectie**: een door een jurist vastgestelde referentieset van werkgebieden, eerst
  *Invorderbaarheid van belastingaanslagen*. Meet recall@k én het aandeel overbodige bepalingen,
  per ontdekmethode apart (ablatie, zie het onderzoek). Een methode die niet aantoonbaar helpt,
  staat niet standaard aan.

---

### E. Kennisbank — een tweede corpus naast de wetsgraaf

**Herschreven op ADR-019** (besluit F4, 3 dec 2026). De kennisbank is de scope `platform` van het documentdomein: één
pijplijn, één grounding en één opschoonpad. Het ontwerp en de stand staan in
[`plan-documenten-fase5.md`](architectuur/plan-documenten-fase5.md) §5f; de besluiten in
[ADR-019](architectuur/adr-019-documenten-uploaden.md) D1.

- **Blijft** (vastgesteld op 17 aug 2026):
  - geen persoonsgegevens;
  - de beheerder uploadt, iedereen leest (E-D6);
  - wet en interne kennis mogen in één antwoord, met de normhiërarchie: de wet is de norm, beleid is toepassing, de wet
    wint;
  - een eigen groep in de bronnenlijst;
  - versie, datum, `geldig_tot` en intrekken in plaats van wissen (E-D8).
- **Vervalt**:
  - de tabellen `kennis_*`;
  - de `KennisPort` met drie eigen tools: de documenttools krijgen een scope;
  - `vector(1536)` en Azure `text-embedding-3-small`: embeddings volgen F2 en blijven uit zolang een meting ze niet vraagt;
  - de koppeling aan de specialisten `duiding` en `algemeen`, die sinds ADR-016 niet meer bestaan.

---

### F. Activiteit 1 in het gesprek: werkgebied bepalen

**Doel.** Een wetsanalyse begint in het gesprek met Lex, niet met een formulier. "Kunnen we een
werkgebied samenstellen?" of "ik wil een wetsanalyse uitvoeren" start activiteit 1 van de Leidraad
(*werkgebied bepalen*). Lex stelt de vragen zoals Claude dat doet: één per kaartje, met voorstellen
en een eigen antwoord. Na de samenvatting staat het werkgebied bij Werkgebieden, met een eigen paneel
naast het gesprek (zoals een annotatie, maar los ervan).

**F0 – vraagkaarten → werkgebied** (gebouwd, okt 2026; besluiten van de gebruiker op 19 okt 2026):

- De volgorde is vast: naam (verplicht), analysevraag, en de afbakening in drie gerichte vragen –
  regeling(en), onderdelen, wat valt erbuiten – en een samenvatting met *Aanmaken*. Geen
  peildatum-kaartje.
- Een **worker onder de supervisor** (`werkgebied`), met een deterministische stapmachine; het model
  stelt alleen voor (naam, analysevraag, onderwerp). Regelingen en onderdelen komen uit de graaf.
- **Bronnen zijn vaak nog niet bekend**: "Weet ik (nog) niet" staat altijd bij regelingen en
  onderdelen. Alleen een gekozen onderdeel wordt een bronselectie (rol *analyseren*, bereik
  *onderliggend*); *de hele regeling* blijft tekst.
- Een tussenvraag laat de intake open; wat de eerste zin al zegt staat voorgeselecteerd, nooit stil
  aangenomen. Aanmaken is idempotent (`intake_id`).
- PR's: api (#706), graph-qa (#707), werkplek.

**F1 – vraagkaarten zoals Claude** (20 okt 2026): de open vraag onderaan in plaats van het
invoerveld (✕ wegklikken, "● Een vraag stellen ›" in de thread), beantwoorde vragen in één
Vragen-kaart zonder bubbels (`intake_antwoord` op het bericht), opties met een omschrijving uit de
graaf, eigen tekst als laatste regel, pilknoppen, en terugbladeren met ‹ n van 5 ›.

**F2 – startactiviteit a en de volgorde van activiteit 1** (gepland 20 okt 2026; besluiten van de
gebruiker op 20 okt 2026). Getoetst aan Leidraad §2.2 (startactiviteiten) en §2.4, en aan Handleiding
§3.3 (activiteit 1).

- **Waarom.** De startactiviteiten gaan vooraf aan hoofdactiviteit 1–6 (Leidraad §2.2), en
  startactiviteit a – aanleiding, context en doel(en) – ontbrak. De hoofdvraag "bepaalt het doel van
  de Wetsanalyse en de afbakening van het werkgebied" (Handleiding 1a) en volgt dus uit a. En de
  bronnen horen pas te komen "als de hoofdvraag/hoofdopdracht en deelvragen bekend zijn" (1f): F0
  vroeg ze te vroeg, en zocht daardoor op te weinig.
- **Uitgangspunt: alles wat er ligt, is de context van Lex – en die wordt steeds scherper.** Elk
  antwoord en elke toevoeging aan het werkgebied voedt de volgende voorstellen; Lex vraagt nooit iets
  wat hij al weet en stelt niets voor op minder dan wat er ligt. Concreet:
  - *In de intake* bouwt één functie het dossier uit alle antwoorden tot nu toe (startzin, naam,
    aanleiding, context, doel, analysevraag, praktijkvoorbeeld, deelvragen, wat erbuiten valt), en
    **elke** voorstelaanroep en elke zoekopdracht krijgt dat hele dossier – ook de naam en de
    voorselectie van aanleiding en doel. Een test eist dat geen stap minder krijgt.
  - *Terugbladeren* en een eerder antwoord wijzigen maakt de voorstellen van de stappen erna opnieuw;
    wat de analist al koos blijft voorgeselecteerd, nooit stil vervangen.
  - *Na het aanmaken* is het werkgebied zelf het dossier: één `werkgebied_context.context_tekst`
    (alle velden, actieve deelvragen, de afbakening, de bronselecties) uit de api, per beurt vers. Die
    voedt de deelvragenrun en **het gesprek**: met een `werkgebied_id` gaat het als contextblok naar de
    supervisor en de specialisten, naast de focus. Context, geen filter – net als de focus. De
    bronnenrun krijgt het dossier in haar invoer (`dossier`), maar haar methoden gebruiken het pas in
    de iteratie over de bronvoorstellen: een methode wijzigen vraagt eerst een meting.
  - Elke bewaarde wijziging (een veld, een deelvraag, een opgenomen of uitgesloten bron) verhoogt de
    revisie, en de volgende beurt leest de nieuwe stand.
- **Volgorde van de kaartjes:** naam → aanleiding → context → doel → analysevraag → praktijkvoorbeeld
  → deelvragen → wat valt erbuiten → regeling(en) → onderdelen → samenvatting met *Aanmaken*. Alleen
  de naam is verplicht.
- **Aanleiding en doel** zijn elk een kaartje met de vaste lijst uit de Leidraad plus eigen tekst;
  **context** is vrije tekst (de Leidraad: voor de context helpt een lijst niet). De lijsten staan
  **in eigen woorden** in de repo – de Leidraad is BRM-materiaal en lokaal-only – met een verwijzing
  in `references/bronnen.md`. Lex mag uit de startzin voorselecteren, nooit stil aannemen.
- **Analysevraag** = hoofdvraag óf hoofdtaak (1a); Lex stelt haar voor uit aanleiding, context en doel.
- **Praktijkvoorbeeld** (1b), optioneel en vrije tekst: één gangbaar voorbeeld, als voeding voor
  deelvragen en bronzoeken. Geen juridische scenario's en gebeurtenissen (1c/1e): dat is de
  "deelvragen eerst"-variant die de Leidraad toestaat – een bewuste afwijking, zie *Vervolg*. Sinds 7 dec 2026 staat
  het scenario in de skill wetsanalyse (G10a); het object en de intake volgen (G10b–G10d van
  `architectuur/plan-methode-gaten.md`).
- **Deelvragen** (1d): Lex stelt er een paar voor uit alles hierboven (de prompt van
  `agent/deelvragen.py`, op `LLM_MODEL`); de analist kiest er één of meer, voegt er zelf één of meer
  toe, of kiest "Geen deelvragen (nu)" (open keuze 4: optioneel). Alleen de vraag, geen soort
  direct/indirect.
- **Wat valt erbuiten** komt na de deelvragen en vóór de bronnen.
- **Regelingen en onderdelen** zoeken met alles wat er dan ligt: de analysevraag en per deelvraag
  (`onderwerp_van_deelvraag`), met wat erbuiten valt als uitsluiting. Een onderdeel dat bij een
  deelvraag werd gevonden, wordt bij het aanmaken aan die deelvraag gekoppeld (1g, de dekkingscheck
  uit G1). Minder en betere bronvoorstellen is een volgende iteratie.
- **Het werkgebied draagt alles**: aanleiding (keuze + toelichting), context, doel (keuze +
  toelichting) en praktijkvoorbeeld als velden met revisie en audit; de deelvragen komen bij het
  aanmaken mee (actief, herkomst `analist` of `lex`, idempotent op `intake_id`). Het werkgebiedpaneel
  naast het gesprek en de werkgebiedpagina tonen alles, de pagina bewerkt het ook.
- **PR's:** api (F2a: velden, deelvragen bij aanmaken, de werkgebiedcontext), graph-qa (F2b: de
  intake met het dossier, de werkgebiedcontext in deelvragenrun, bronnenrun en gesprek), werkplek (F2c).

**F3 – Lex kiest de juiste agent, de werkplek is voor raadplegen** (gepland 20 okt 2026; besluiten
van de gebruiker op 20 okt 2026).

- **Waarom.**
  - De supervisor kent alleen `antwoord`, `annotatie` en `werkgebied`. Bronnen zoeken, begrippen
    voorstellen, meedenken en kaartacties zijn harde routes vóór de supervisor, gekozen op
    tekstpatronen (`_stroom_voor`). Een vraag als "is deelvraag 3 gedekt?" heeft geen agent.
  - Op de werkgebiedpagina starten zes knoppen Lex buiten het gesprek om. De vier kaartacties
    blokkeren elkaar.
  - "Vraag Lex" bestaat alleen voor markeringen (`nodeVraag`, `_advies_context`).
  - De intake biedt regelingen en hoofdstukken aan, nooit artikelen of leden.
    `regeling_opties` gooit de bepalingen weg, en `bepalingen_met_onderwerp` tilt een treffer op naar
    het artikel.
  - Deelvragen en bronnen staan overal in omrande boxen. De stijl van de vraagkaart (rijen met een
    scheidingslijn) is het voorbeeld.
- **Drie plekken, elk met één taak.**
  - **Gesprek:** alle redeneerwerk. De supervisor kiest uit vijf agents: antwoord, annotatie,
    werkgebied, **deelvragen** en **begrippen**.
  - **Zijpaneel:** het resultaat beoordelen (overnemen, aanpassen, afwijzen).
  - **Werkgebiedpagina:** raadplegen en kleine handmatige wijzigingen, zonder Lex-knoppen.

  Vanuit elk object – markering, deelvraag, bron, kandidaat, begrip, werkgebied – leidt één
  generieke **Vraag Lex** naar het gesprek, met suggesties die bij dat object passen. Elk resultaat
  opent als paneel: werkgebied, deelvraag met bronnen, begrip.
- **Nette agents.** Elke agent is een Python-module met:
  - een vaste lijst `Taak`;
  - per taak een Pydantic-`Invoer` en -`Uitkomst` (status, voorstellen, artefact, tekst uit code,
    meting);
  - een keten van gewone functies.

  Een model komt alleen in een stap die een oordeel of formulering vraagt. Die stap is één `strict`
  tool met validatie in code, zoals de classifier. Er is geen vrije tool-lus: zoeken, koppelen,
  dekking, rangschikken en opslaan is code. Een uitlegvraag over een object gaat naar de
  antwoord-worker (`duiding`), met de context van het object en de grounding.
- **Routering.**
  - Getypte tekst gaat altijd langs de supervisor (agent + taak); de tekstpatronen verdwijnen.
  - Een klik op een suggestie stuurt een `actie` mee en gaat zonder model naar de agent en de taak.
  - Wat duur is, vraagt eerst een bevestiging, zoals nu.
  - Lex stelt voor, de analist beslist.
- **Deelvragen-agent:**
  - `voorstellen` en `verbeteren` (herformuleren of splitsen): één modelstap elk;
  - `bronnen_zoeken`: per deelvraag, op lidniveau, met verwijzingen op diepte 1, als kandidaten met
    `deelvraag_id`. Geen model;
  - `dekking`: geen model.

  De methode (wat een goede deelvraag is, van deelvraag naar bronnen, wat dekking betekent) komt als
  agentrol in de skill (`references/deelvragen-en-bronnen.md`, in eigen woorden).
- **Begrippen-agent:**
  - zonder model: `voorstellen` (keten ADR-004), `brondefinitie`, `relaties`;
  - met model: `meedenken` (met bevestiging), `scherper`, `voorbeelden`, `betekenisverschil`, en
    `uitwerken`.

  `uitwerken` doet eerst de brondefinitie, dan een definitievoorstel, en sinds B-6 (16 nov 2026) in dezelfde
  beurt de uitleg, de toelichting en de voorbeelden, zonder overgenomen definitie op de voorgestelde (die vervallen
  als de analist haar niet of anders overneemt). De begrippenkennis komt als agentrol in de skill.
- **Intake.** `onderdelen` wordt `bepalingen`, met één kaart per deelvraag: gerichte artikelen en
  leden binnen de gekozen regelingen.
  - De kandidaten komen zonder model uit:
    - de termen van de deelvraag;
    - de dossiertermen;
    - `fts` op Lid/Artikel;
    - `bepalingen_met_onderwerp` met het lid erbij.
  - Ze zijn vast gerangschikt, hoogstens 8 per kaart, met een letterlijk tekstbegin en het label uit
    de graaf.
  - Een keuze wordt meteen aan die deelvraag gekoppeld.
  - De intake blijft een eigen stapmachine; ze deelt alleen de zoekfunctie met de deelvragen-agent.
  - Twee fixes gaan mee:
    - een uitsluiting filtert niet meer stil: wat geraakt wordt, staat achteraan, gemarkeerd, en
      wordt nooit vooringevuld;
    - de afrondingstekst noemt alleen wat er echt gekoppeld is.
- **Werkgebiedpagina.**
  - Bovenaan dezelfde samenvatting als het zijpaneel.
  - De tabbladen Bronnen, Elementen, Begrippen, Samenhang en Historie in lijststijl.
  - Weg zijn alle Lex-knoppen: deelvragen voorstellen, zoeken/opnieuw zoeken, *Laat Lex annoteren*,
    *Stel begrippen voor*, *Laat Lex meedenken*, en de kaartacties.
  - Elke rij krijgt een Vraag Lex-knop.
  - Handmatige beslissingen blijven: kandidaten opnemen of uitsluiten, groepvoorstellen, en
    kaartvoorstellen overnemen.
- **PR's**, gestapeld:
  - **F3a** frontend: lijststijl (`Lijst`/`LijstRij`/`Sectie`/`StatusLabel`/`Voorstel`) en de
    gedeelde `WerkgebiedSamenvatting` – **gebouwd** (20 okt 2026): in het paneel en bovenaan de pagina,
    en de deelvragen, kandidaten en bronselecties in lijststijl;
  - **F3b**: het Vraag Lex-contract (`onderwerp` + `actie`, `agent/onderwerp.py`). Het
    markeringsadvies blijft byte-gelijk – **gebouwd** (20 okt 2026): `Onderwerp` en `actie` aan beide
    kanten, het contextblok per soort uit de api, de focus voor vervolgvragen, `VraagLexKnop` met
    `?vraag=`, en de handelingen op het werkgebied als suggestie met een actie (die nu de bestaande harde
    routes kiest). `annoteer=`/`meedenk=` blijven tot F3e, met de paginaknoppen die ze gebruiken;
  - **F3c** graph-qa + skill: de twee agents onder de supervisor, de agentrollen, ADR-005, en
    routeringscases in `golden_gesprek.jsonl`, 3× gemeten – **gebouwd** (21 okt 2026): `agent/agents/`
    (deelvragen, begrippen, en de werkgebied-taak van de annotatie-agent), de node `agent_taak` op de event
    loop van de beurt, `TAAK:` in de supervisor, `ACTIE_TAAK` (elke taak is een actie), de tekstpatronen weg,
    de skillrollen `deelvragen` en `begrippen` (P14, P15), scenario F in de gesprekseval. Gemeten 21 okt
    (3×, meetlogboek): twee routeringsfouten → #724, hermeting met `eval_set=gesprek` (#725): scenario F 6/6
    in alle runs. `vervangt` bij een verbeterde deelvraag kwam met F3d. De 36a-diagnose: een fout in de eval (half doel, een anker met
    onderdeelletter), gecorrigeerd; daarna recall 0,50 (meetlogboek);
  - **F3d**: suggesties per object, en de artefacten/panelen `deelvraag` en `begrip` – **gebouwd** (21 okt 2026):
    suggesties per soort (`SUGGESTIES` in `lib/vraagLex.ts`; bron en kandidaat alleen vragen, het
    betekenisverschil als `invullen`), de werkgebiedsuggesties boven het invoerveld in plaats van de knoppen
    in de werkgebiedbalk, `DeelvraagPaneel` en `BegripPaneel` (zonder Lex-knoppen) in het werkgebiedpaneel,
    en `vervangt` (besluit gebruiker 21 okt 2026: **overnemen vervangt** – de oude deelvraag wordt
    `vervangen`, de opvolger krijgt haar plek en koppelingen, kandidaten volgen de opvolger);
  - **F3e** (*Vraag Lex* per rij vervangen door één *Bespreek met Lex* per detailpagina in spoor G2,
    besluit gebruiker 26 okt 2026): de werkgebiedpagina wordt raadplegen; de ongebruikte BFF-run-routes gaan eruit – **gebouwd**
    (21 okt 2026): geen Lex-knoppen meer op de pagina en in de werkgebiedpanelen (annoteren, begrippen
    voorstellen, meedenken, deelvragen voorstellen, bepalingen zoeken, de kaartacties, *Bespreek met Lex*);
    *Vraag Lex* bij elke deelvraag, bronselectie, kandidaat en elk begrip (niet bij een element: een
    markering heeft geen URL-weg). De Begrippen-tab: links de lijst, rechts `BegripPaneel` om te lezen en
    *Begripskaart* voor de kaart (besluit gebruiker 21 okt 2026; `&weergave=kaart` in de URL, herbeoordelen
    en de samenhangsgraaf openen de kaart). Weg: `annoteer=`/`meedenk=`, de BFF-routes `deelvragen-run`,
    `kaart-run`, `bronnen-run` en `begrippen-run`, de graph-qa-endpoints `/v1/*-runs` erachter (en
    `deelvragen_stroom`), `AnnoterenDoorLex`, `AnnoterenBevestiging`, `MeedenkBevestiging`, `BegripLex` en
    `lib/begripLex.ts` (wat nog gebruikt werd, staat in `lib/kaartVoorstel.ts`);
  - **F3f**: de intake met bepalingen per deelvraag en de twee fixes, met een meting op een **nieuwe**
    set – **gebouwd** (21 okt 2026): de stap `onderdelen` is `bepalingen`, één kaartje per deelvraag
    (`deel` in kaart, klik en antwoord; ‹ per deel), met `deelvraag_zoeken.bepaling_opties` (zonder model,
    lid-niveau, hoogstens acht) – ook voor de deelvragen-agent (besluit gebruiker 21 okt 2026); een keuze
    wordt een bronselectie gekoppeld aan díé deelvraag. Fix 1: wat aan de afbakening raakt staat
    gemarkeerd onderaan. Fix 2: de afrondingstekst volgt de echte koppelingen. Meting blind op de nieuwe
    set *Ontvankelijkheid van bezwaar* (Awb + AWR, door de agent opgesteld, concept): recall 0,21 tegen
    0,16 voor de vorige methode, exact 0,21 tegen 0,05 – beter, maar absoluut zwak; de rangschikking
    mist stemming en gewicht (meetlogboek `bronselectie-2026-10-21`).
- **Technisch risico.** De bestaande stromen zijn async; de LangGraph-nodes draaien synchroon. De
  agent draait op de event loop van de beurt. Stopvlag en runstore-sleutels blijven daarbij gelden.
  Een spike-test komt als eerste.
- **Later.**
  - Een toetsstap in de intake: een uitsluiting die de analysevraag tegenspreekt.
  - Een juridische verkenning: heffing op aangifte vs. aanslag, betalings- vs. aanslagtermijn, uit de
    graaf met bronnen.
  - De rest van de app in de lijststijl.

**Vervolg (open, eigen plan):**

- **Lex helpt de bronnen vinden** (nu uitgewerkt in F3) als de analist ze nog niet kent – nu valt dat buiten F0 (de
  bestaande bronnenrun en deelvragen staan klaar als volgende stap na het aanmaken).
- De rest van activiteit 1 uit de Leidraad: juridische scenario's met gebeurtenissen (1c) en die
  verbinden met de deelvragen (1e) – de controle die volgens de Handleiding de afbakening scherp maakt. Besluit 7 dec
  2026: het scenario hoort bij wetsanalyse, niet bij wetsuitvoering. G10a (de skill, de grens en de routering) is
  gebouwd; het scenario als object, de koppeling en de intake staan in `architectuur/plan-methode-gaten.md` (G10b–G10e).
- **De rangschikking van `bepaling_opties`** – zoeken en rangschikken gebouwd (#788, 3 nov 2026: per term,
  samenstellingsdelen, divisies, kop voor de hele pool, RRF; meetlogboek `bronselectie-2026-11-03`). Het
  zoeken generaliseert (held-out pool 0,56 → 0,94), de rangschikking maar half (recall nodig 0,36 → 0,27):
  de Leidraad overstroomt de top 8. Het rangsignaal is gebouwd (3 nov 2026, `per_regeling`: om de beurt per
  regeling, wet eerst; meetlogboek `bronselectie-2026-11-03-rangsignaal`): op de ontwikkelsets komt de wet terug
  (recall nodig 0,47 → 0,53 en 0,27 → 0,36), op de nieuwe held-out set *bestuurdersaansprakelijkheid* verandert
  het niets (0,22). Daar zit het verlies in de **woordenkloof**: de analist schrijft "melden" en "loonheffing",
  de wet "mededeling" en "loonbelasting".
- **Het dossier zoekt mee** (gemeten 4 nov 2026, meetlogboek `bronselectie-2026-11-04-dossier`). Er kwamen vier
  vlaggen op `Zoekprofiel`: aanleiding en doel lezen, per dossierterm een indexlijst, de omgeving die het dossier
  aanwijst (idf), en de similarity-index.
  - Ze zijn gemeten op drie ontwikkelsets en één keer blind op de nieuwe set *kwijtschelding*. Geen van de vier
    won, dus alle vier staan uit.
  - Dossierlijsten vergroten de pool (blind 0,33 → 0,54), maar verdringen de opties van de deelvraag en maken de
    kaartjes gelijker. `bwb_similarity` vindt binnen de regelingen bijna niets bruikbaars.
  - Blind zit het verlies in het zoeken. Alleen de **naam** van het werkgebied draagt het woord van de wet
    ("kwijtschelding"), en die leest het zoeken niet.
  - **Open**: de naam en de begrippen van het werkgebied (NL-SBB, `bwb:definieertBegrip`) als termen van de wet die
    meezoeken als deelvraagterm, en de RRF-telling (het aantal lijsten weegt zwaarder dan wat een bepaling
    raakt). Dat moet op een nieuwe set, want alle vier sets zijn nu ontwikkelsets.
- **Bronselectie langs de vier zoekvragen** (plan 4 nov 2026, `~/.claude/plans/zoekvragen-bronselectie.md`; methode in
  de skill, `references/zoekvragen-bronselectie.md`, uit intern BRM-materiaal): vanaf de **gebeurtenis** in de term
  van de wet zoeken langs a bestaansrecht (de grondslag), b rechtsgeldigheid, c rechtsgevolgen en d nadere invulling.
  - Gedaan: PR 1 de skill (#805), PR 2 de blinde set `verrekening-concept` met `zoekvraag` per bepaling (#806), PR 3
    de gebeurtenis op het werkgebied (`gebeurtenis`), de vraagkaart `bs_gebeurtenis` met voorstellen uit de koppen
    van de regelingen (zonder model) en de bronmethode `grondslag` (zoekvraag a, alleen met een gekozen gebeurtenis).
    Ontwikkelset kwijtschelding: de gebeurtenis op plek 1 (met de naam) of 3 (zonder), de grondslag recall 0,67.
  - PR 4: de pool a–d vanuit de grondslag (`zoekvragen.pool`), gemeten op vier ontwikkelsets (die kregen
    `zoekvraag` en `gebeurtenis`): recall nodig 0,75 (kwijtschelding; zoeken per deelvraag blind 0,33), 0,89, 0,82 en
    0,54 (bezwaar: de grondslag van het bezwaar mist een signaal).
  - PR 5: met een gebeurtenis kiest de deelvraag in de pool (vraagvorm → zoekvraag, woorden naar zeldzaamheid);
    zonder gekozen regelingen de regelingen van de gebeurtenis. Recall nodig per deelvraag op de ontwikkelsets
    0,10/0,22/0,53/0,36 → 0,29/0,44/0,40/0,46. Aanleiding: werkgebied Rekeningafspraken (acceptatie), dat in de hele
    graaf zocht op woorden als "voorwaarden" en "rechten".
  - PR 6: de woordenkloof benoemd en overbrugd. Een eigen woord dat in geen regeling staat noemt Lex, met de
    brugtermen uit de zin van het dossier die het omschrijft; die zoeken in de pool in zijn plaats (kwijtschelding
    0,29 → 0,33). Een voorwerp als gebeurtenis ("bankrekening") laat het kaartje terugkomen, met de handelingen
    erboven (*Uitbetaling*). Een deelvraag zonder bron kan niet meer als beoordeeld worden vastgelegd.
  - **Open**: PR 7 meer gebeurtenissen per werkgebied en het label in het paneel, PR 8 deelvragen langs a–d, PR 9
    de blinde meting op `verrekening-concept`.
- **Historische toestanden** (open keuze, 3 nov 2026): de graaf heeft per regeling alleen de nieuwste toestand,
  dus de wettekst is altijd de actuele. De peildatum is standaard de aanmaakdatum en de werkplek waarschuwt als de
  tekst pas ná de peildatum ging gelden (`GET …/toestanden`). De toestand van de peildatum zelf importeren raakt de
  importer (meer toestanden per regeling), het graafmodel en de bronidentiteit (`snapshot_id`): een eigen spoor.
- **Minder en betere bronvoorstellen**: de bronnenrun gebruikt het dossier.
  - Wat erbuiten valt, staat onderaan en is gemarkeerd (#802).
  - Zoeken met aanleiding, praktijkvoorbeeld en de omgeving is gemeten en helpt niet (4 nov 2026, zie hierboven).
  - Wat open blijft, is de naam en de begrippen van het werkgebied als zoektermen.
- Startactiviteit b (projecttypologie), c (hoofd- en deelactiviteiten) en d (het team): bewust nog niet
  (besloten 20 okt 2026); ze sturen vooral keuzes die het platform nog niet maakt.
- De doorstap naar activiteit 2 (annoteren) en 3 (begrippen) vanuit hetzelfde gesprek.

---

### G. Lex als projectgerichte werkplek

**Aanleiding** (26 okt 2026). De werkgebiedpagina is één lange kolom geworden: het dossier met kale
bron-IRI's, deelvragen met een knop per rij, voorstellen van Lex, alle bronselecties met hun rol, een
opneemformulier, en op de tab Begrippen honderden passages onder elkaar. Begrippen openen in een paneel
binnen die pagina, een bron en een annotatie-element hebben geen eigen pagina, en een gesprek weet niet
bij welk werkgebied het hoort (alleen `?werkgebied=` per beurt). De gebruiker leverde een mock-up
(`lex_projectruimte_v4.html`, lokaal, niet in deze publieke repo) en een functioneel wijzigingsvoorstel:
werkgebied = project zoals in ChatGPT, één chatvenster, en per juridisch object een rustige eigen pagina.

**Het ontwerpidioom** (uit de mock-up, op elke pagina): kruimelpad en kop (titel, één zin, statuspil,
hoogstens twee knoppen); *split-detail* (links de inhoud in kaarten, rechts relaties, voortgang en één
*Bespreek met Lex*); compacte rijen (titel, subregel, status, chevron) die naar een detailpagina gaan,
zonder knoppen of IRI's per rij; een overzicht met tellers, samenvattingen en *Alles bekijken*, en lange
lijsten op hun eigen tab met zoeken en een statusfilter; een zijpaneel alleen in het gesprek, met *Open
volledige pagina*.

**Besluiten** (gebruiker, 26 okt 2026):

1. Een werkgebied heeft vier tabs: Overzicht, Gesprekken, Bronnen, Artefacten. Elementen gaat op in het
   artefact Annotaties, Begrippen en Samenhang in het artefact Begrippen, Historie wordt een knop in de kop.
2. Een artefact is een bestaand zelfstandig object, als projectproduct getoond (dossier, bronselectie,
   annotaties, begrippenkader); geen nieuwe tabel. *Specificaties* blijft gereserveerd.
3. Eén *Bespreek met Lex* per detailpagina; *Vraag Lex* per rij vervalt (vervangt F3e op dat punt).
4. Drie handelingen op een gesprek, bewust verschillend: **archiveren** (uit de navigatie, terug te halen),
   **verplaatsen** (naar een werkgebied of los) en **verwijderen** (definitief, na een expliciete bevestiging
   die eerst archiveren aanbiedt). Analyseproducten overleven het gesprek altijd; ze hebben er geen
   verwijzing naar. Anders dan ChatGPT bij een project: een gewist werkgebied maakt zijn gesprekken los,
   het wist ze niet.
5. Wat Lex aan context meekrijgt, komt uit de projectgegevens (het dossier), nooit uit andere gesprekken;
   een verwijderd gesprek wist ook het agentgeheugen. Dat gold al (`agent/werkgebied_context.py`, de
   BFF-DELETE) en blijft zo.

**Fasen** (elk een PR, gestapeld):

- **G1 – gesprek hoort bij een werkgebied; navigatie** – **gebouwd** (26 okt 2026). api: `gesprekken`
  krijgt `werkgebied_id` en `gearchiveerd` (additief), `PATCH` koppelt, ontkoppelt en archiveert, `GET`
  filtert en geeft de werkgebiednaam mee, `wis` maakt gesprekken los. Werkplek: de sidebar per werkgebied
  (uitklapbaar, stand per browser), *Recente gesprekken* en ingeklapt *Archief*, een menu per gesprek
  (`GesprekActies`); de chatkop (`ChatKop`) vervangt de werkgebiedbalk en noemt het werkgebied of *Los
  gesprek*; het werkgebied volgt het gesprek; een nieuw gesprek vanuit een werkgebied wordt eraan gekoppeld.
- **G2 – werkgebiedpagina** – **gebouwd** (26 okt 2026): de vier tabs als paden
  (`/werkgebieden/[id]/{gesprekken,bronnen,artefacten}`) onder één layout die het werkgebied één keer laadt,
  gedeelde paginacomponenten (kop, tablinks, kaart, split-detail, rij, teller), de artefactpagina's
  (dossier met het beheer van de deelvragen, bronselectie, annotaties = de inventaris, begrippen met
  samenhang), de deelvraagpagina, historie en de voorstellen van Lex als eigen pagina's, één *Bespreek met
  Lex* per detailpagina, en een doorverwijzing van de oude `?tab=`. Geen `GET …/artefacten` in de api: de
  kaarten lezen wat er al exact ligt (werkgebied, begrippen, kandidaten, annotatie-werkvoorraad); een
  telling op IRI-voorvoegsel zou bij een selectie op een hoofdstuk verkeerd uitkomen.
- **G3 – detailpagina's** – **gebouwd** (26 okt 2026): bepaling (`/bronnen?bron_iri=[&werkgebied=]`, met de
  wettekst en álle markeringen, de elementen, de kennisgraaf en de werkgebieden – `GET /v1/werkgebieden?bron_iri=`),
  JAS-element (`/annotaties/element/[id]`: bronvoorkomen, classificatie, accorderen, afwijzen met reden,
  heropenen) en begrip (`/begrippen/[wg]/[id]`, de volledige kaart). De artefactpagina's kwamen in G2.
- **G4 – zijpaneel in het gesprek** – **gebouwd** (26 okt 2026): `ContextPaneel` naast de artefact- en
  annotatiepanelen, voor een bepaling, een JAS-element en de bronnen van het werkgebied (*Bronnen* in de
  chatkop, *Naast het gesprek* op de bronkaart van een citatie). Om te raadplegen: geen beoordelingsknoppen.
  Elk paneel heeft *Open volledige pagina*. Hoogstens één paneel; kolom ≥1280px, sheet daaronder; weg uit
  de werkplek is het paneel weg. Begrip, deelvraag en werkgebied bleven in het bestaande artefactpaneel
  (dat had ze al), nu met dezelfde ingang naar de pagina.
- **G5 – verdieping** – **gebouwd** (26 okt 2026): de begripskaart in de volgorde van NL-SBB (Term → Betekenis
  → Voorbeelden, dan de eigen indeling en de onderbouwing), met bij elke groep de NL-SBB-eigenschap van de
  export, en bij de definitie zichtbaar of het een brondefinitie is of een analysebegrip (`definitieAard`),
  ook in de kop van de begripspagina en naast het gesprek. Alle JAS-spans tegelijk in de wettekst staan op de
  bronpagina (G3); de annotatiepagina toont bewust één markering tegelijk (twee markeringen kunnen op
  dezelfde tekst liggen) – open: of die ook een weergave met alle markeringen krijgt.

**Buiten scope**: een begrip in meerdere werkgebieden zonder kopie (open keuze 3: één kader per
werkgebied). Annotaties zijn al gedeeld per bronnode.

---

### H. Structuur: begrippen per term, bepalingen als boom

**Aanleiding** (26 okt 2026, schermafdrukken van acceptatie): het begrippenkader toonde *tijdvak* 7× en 119
losse twijfelvragen; de keten maakt één betekenisgroep per term per bronnode en de vragen zijn de links
daartussen. De deelvragen toonden hun bronnen als kommareeks, de voorstellen van Lex 73 kaarten met elk tot
tien bewijsregels en vier knoppen. De afbakening bevatte ruwe IRI's van Leidraad-divisies.

**Besluiten** (gebruiker, 26 okt 2026): per term een eigen pagina; bepalingen in een boom regeling ›
hoofdstuk › artikel › lid met vinkjes en één actiebalk; mét hoofdstuk (een api-route); **geen sneltoetsen
in Lex** (letters, `[`/`]`, hints) – Tab, Enter, Escape en de pijltjes van een keuzelijst blijven; en
"Verwijderen" in plaats van "Weghalen".

- **H1 – gebouwd**: `POST /v1/annotatie/plaatsen` (de plek van een bepaling uit de bronboom, gecachet per
  toestand), `lib/bronPlaats.ts` (`bouwBoom`), `usePlaatsen`, `components/ui/BronBoom`; graph-qa noemt een
  divisie zonder label "divisie 26.3.9", nooit de IRI.
- **H2 – gebouwd**: de bronvoorstellen als boom met vinkjes, één zin bewijs per regel en een actiebalk; de
  sneltoetsen weg uit de annotatie, de reeks en de bronvoorstellen.
- **H3 – gebouwd**: deelvragen als rijen naar hun pagina (acties achter ⋯); daar de bronnen als boom en
  koppelen in een venster met dezelfde boom; *Verwijderen* in plaats van *Weghalen*; ruwe IRI's in oudere
  dossiertekst leesbaar.
- **H4 – gebouwd**: het begrippenkader per term (`lib/begripTermen.ts`) met een termpagina: de passages per
  regeling › artikel › lid met vinkjes, naam en definitie, één actiebalk (*Eén begrip maken*, *Koppelen aan …*,
  *Later*, *Geen begrip…*) en de vragen naar andere termen; `Akkoord.kandidaat_ids` in de api beantwoordt de
  twijfelvragen tussen de gekozen passages in hetzelfde akkoord. De toetsenbord-review (`BegripReview`) is weg;
  een vraag die bij geen term meer hoort staat los in het kader.

**Open**: groepen op een stopwoord ("en") zijn een signaal voor de keten, geen weergavekwestie.

---

### I. Begrippen volgens NL-SBB met uitleg in B1, TOOI, één bedieningsstijl

**Stand** (27 okt 2026): gebouwd in zeven PR's. Afwijkingen van het plan hieronder:
- de B1-woordenlijst staat naast de code (`begrippen_pipeline/b1_woorden.yaml`), de regels in de skill;
- het veld *toelichting* heet op de wire `context` (ook als kaartvoorstel);
- `bwb:eerstverantwoordelijke` blijft tekst; de TOOI-URI staat ernaast op `bwb:eerstverantwoordelijkeOrganisatie`;
- het thema is een vraagkaart van *Vul het dossier aan* (stap `thema`, alleen bij het aanvullen, na het
  praktijkvoorbeeld; het voorstel van Lex staat aangevinkt) en staat ook in *Gegevens bewerken*;
- `IcoonBevestig` ontwapent na 8 s zoals elke `BevestigKnop`, niet na 4 s.

**Aanleiding** (26 okt 2026):
- *Werk het begrip volledig uit* levert geen uitleg. `agents/begrippen.py:uitwerken` kent geen
  uitlegstap, en de api laat het veld uitleg alleen bij `betekenisverschil` toe.
- De begripskaart draagt velden die niets toevoegen.
- Voorbeelden tonen niet alles en hebben een dropdown voor het oordeel.
- Er staat nog "Weghalen".
- Knoppen, panelen en dropdowns zijn niet gelijk.
- In de sidebar valt *Definitief verwijderen* buiten beeld.

**Standaarden**:
- **NL-SBB** (verplicht sinds 1 jan 2026):
  - definitie `skos:definition`, bij voorkeur genus + differentia (ISO 704);
  - uitleg `rdfs:comment`, "in eenvoudige taal, op taalniveau B1";
  - toelichting `skos:scopeNote`;
  - voorbeeld `skos:example`;
  - bron `dct:source`.
- **SKOS** is de publicatievorm.
- **B1** volgens Rijkswebsites: korte actieve zinnen, bekende woorden, vaktermen uitleggen, voorbeelden.
- **TOOI**:
  - organisaties als `https://identifier.overheid.nl/tooi/id/ministerie/mnreNNNN`;
  - thema's uit `tooitop`.

**Besluiten** (gebruiker, 26 okt 2026):
- de herkomst van een definitie wordt automatisch afgeleid; het label *Brondefinitie* of *Analysebegrip*
  blijft;
- JAS-duiding, begripstype, geldigheid, eigenschappen, onderbouwing, open vragen en de toelichting bij een
  voorbeeld gaan helemaal uit het model (UI, api, export, Lex);
- alle knoppen worden pillen, behalve *Nieuw gesprek*;
- het icoon-idioom in rijen en lijsten: prullenbak → rood *Verwijderen*, vinkje → groen *Akkoord*, de
  tweede klik voert uit;
- TOOI in de kennis van Lex, als organisatie-URI en als thema.

**Fasen** (volgorde I5 → I1 → I2 → I3 → I4 → I6 → I7):
- **I5**: *Verwijderen* overal in beeld, met een toets die "weghalen" in UI-tekst weert.
- **I1**: het slanke begripmodel.
  - api-contracten, poort, projectie en conformiteit;
  - kaartvoorstellen zonder `open_vragen`; `betekenisverschil` stelt uitleg en toelichting voor;
  - graph-qa en de skill;
  - de kaart en het paneel.
- **I2**: de kaartactie `uitleg` in B1.
  - een strict modelstap;
  - de B1-toetsen in code (`begrip_b1.py`: lange zin, lijdende vorm, moeilijke woorden, onverklaarde
    vakterm, herhaling van de definitie);
  - `uitwerken` doet brondefinitie → definitie → uitleg → voorbeelden;
  - de skill `references/nl-sbb-en-b1.md`;
  - de suggestie *Schrijf de uitleg in B1*;
  - een eval van 3 runs.
- **I3**: voorbeelden met een gekleurd oordeel (groen, rood, oranje, met tekst) en meegroeiende tekstvakken,
  zonder toelichting.
- **I4**: één bedieningsstijl.
  - `Button` standaard als pil;
  - `IcoonBevestig`;
  - `GesprekActies` past in de sidebar;
  - `Select` met een eigen chevron en één menu-rijstijl;
  - één `PaneelKop` voor alle zijpanelen.
- **I6**: TOOI.
  - een snapshot van het register ministeries, zodat de importer het eerstverantwoordelijke ministerie als
    TOOI-URI zet;
  - `dct:publisher` in de export;
  - het werkgebied krijgt een `thema` uit `tooitop`, dat Lex voorstelt uit de WTI-rechtsgebieden, en dat
    in de export als `dct:subject` staat.
- **I7**: Lex en het gesprek in lijn.
  - de suggesties en vervolgsuggesties;
  - de schrijfrichtlijn krijgt een B1-regel;
  - de antwoord-worker beantwoordt vragen over NL-SBB, SKOS, TOOI en B1 uit de methode, met de vermelding
    "geen wettekst";
  - de docs en ADR-003 bijwerken.

---

### J. Bronselectie in het gesprek, per deelvraag

**Aanleiding** (27 okt 2026). De bronselectie is een boom met kandidaten waarin de analist zelf moet kiezen.
De gebruiker wil een begeleid proces in het gesprek: Lex werkt de deelvragen één voor één af, met voorstellen
en onderbouwing, en de applicatie onthoudt waar de analist is – ook na herladen, in een ander gesprek of bij
een collega. Een beoordeling van de opdracht liet zien dat veel er al is (kandidaten met besluiten, één
selectie gekoppeld aan meer deelvragen, `bepaling_opties` per deelvraag); wat ontbreekt is de voortgang per
deelvraag, een besluit per deelvraag, een vraagkaart buiten de intake en het soort bewijs.

**Besluiten** (27 okt 2026, door Claude op verzoek van de gebruiker, in de lijn van Lex):
- **één kaart per deelvraag**, meerkeuze voor *opnemen*; *uitsluiten*, *context* en *bespreken* zijn een
  vervolgvraag in het gesprek of een besluit op de pagina, niet 32 losse kaartjes;
- **geen *later*** (besluit gebruiker 27 okt 2026): kiezen is het besluit, wat niet aangevinkt is, is niet gekozen;
  iets toevoegen = de vragen opnieuw doorlopen, of zelf een bepaling als keuze typen op het kaartje. De losse
  zoekknop en de beslisknoppen in de bronnenboom zijn weg; de boom is een verkenner;
- **vier standen**: `niet_gestart`, `in_behandeling`, `voorlopig_afgerond` (de analist sluit af, open punten
  mogen) en `beoordeeld` – dat laatste alleen **door een poort** (de vragen doorlopen, geen open onderzoekspunt),
  zoals het accorderen van een begrip;
- **uitsluiten geldt standaard voor één deelvraag**; *voor het hele werkgebied* is een bewuste keuze. Het
  bestaande besluit op een kandidaat is het werkgebiedbrede en blijft staan;
- **de rangschikking is een eigen stap, ná de workflow**, op een nieuwe held-out set (de bezwaarset is een
  ontwikkelset). Een betere workflow om zwakke voorstellen heen lost de recall van 0,21 niet op;
- **de volgende deelvraag kiest de code**, niet het model; een afronding staat op de scope waarop ze
  gedaan is en komt op *opnieuw bekijken* als die verandert; een verbeterde deelvraag erft de voortgang.

**Fasen:**
- **J1** api – **gebouwd**: `bronselectie_voortgang` en `bron_kandidaat_deelvragen`, `rol` per
  deelvraagkoppeling, `GET …/bronselectie` (per deelvraag stand, bronnen met rol, kandidaten met hun stand
  hier en het soort bewijs, de volgende deelvraag, zoekdekking uit de meting, wat bij geen deelvraag hoort),
  `POST …/bronselectie/{deelvraag}/status` en `…/kandidaten/{id}`.
- **J2** graph-qa – **gebouwd**: de bronselectie-worker (`agent/bronselectie.py`), die de stand per beurt vers
  uit de api leest; *Hoe wil je verder?* na een afronding; een tussenvraag gaat naar de antwoord-worker en laat
  de stand staan; routering zonder model (klik, actie `bronselectie`, de vaste zin).
- **J3** werkplek – **gebouwd**: de vraagkaart met `modus: "bronselectie"` en `deelvraag_id`, dezelfde
  `VraagDock` en `VragenKaart`; een bronselectiebeurt blijft een antwoord met kaartje.
- **J4** – **gebouwd**: `BronselectieOverzicht` in het paneel naast het gesprek en op de pagina Bronselectie,
  op dezelfde data; de bronboom blijft als bronverkenner (`bronnen/voorstellen`).
- **J5** – **gebouwd, in J1–J4**: het soort bewijs per voorstel, de zoekdekking, wat bij geen deelvraag hoort,
  en de controle in drie delen met de afsluitzin "binnen de vastgestelde afbakening en de beschikbare
  bronnen", nooit "volledig". Architectuur: `docs/architectuur/bronselectie-per-deelvraag.md`.
- **Daarna**: de rangschikking van `bepaling_opties` – gebouwd en blind gemeten (#788, meetlogboek
  `bronselectie-2026-11-03`); het vervolg staat bij spoor F, *Vervolg*.

**Bekende beperking.** De functie van een verwijzing (definitie, uitzondering, delegatie) wordt nog niet
afgeleid; tot dan zegt Lex bij een afhankelijkheid alleen welke relatie in de graaf staat.

### K. Eén bronnenlijst, deelvragen zonder begrip, rustige panelen, één stijl

**Aanleiding** (27 okt 2026). Op acceptatie stond dezelfde bronnenlijst op drie plekken: in de afbakening (de
intake schreef alle gekozen bepalingen erin), bij de deelvragen en op de tab Bronnen – en op de pagina
Bronselectie nog eens per rol. Elke deelvraag had acht bronnen: het bepalingenkaartje vulde tot het maximum aan
met bepalingen die alleen een dossierterm raakten. Een deelvraag zei "Nog geen geaccordeerd begrip", terwijl
begrippen in de methode bij het werkgebied horen. In de panelen naast het gesprek stond nog *Vraag Lex*. En de
stijl liep uiteen: vier kaartvormen, drie filterchips, handgemaakte knoppen. Vergelijking: de mock-up v4.

**Methode** (handleiding 1f/1g): één tabel met juridische bronnen voor het werkgebied, daarna per deelvraag
gekoppeld; de afbakening is een tekstuele scope. Begrippen gaan over het hele scenario (M04 H3).

**Besluiten** (gebruiker, 27 okt 2026):
1. Eén lijst, getoond per deelvraag, met *Zonder deelvraag*; de afbakening is tekst (regelingen, wat erbuiten
   valt).
2. Een hoofdknop heeft de vorm van *Nieuw gesprek* (afgeronde rechthoek, zachte schaduw, diepere schaduw bij
   hover); rijacties, statuslabels en filterchips blijven pillen. Vervangt I4 voor de hoofdknoppen.
3. Een deelvraag toont de voortgang van haar bronselectie en het aantal bronnen, geen begrip.
4. Geen *Vraag Lex* in de panelen naast het gesprek; een deelvraag daar is aan te klikken.

**Fasen** (PR-stapel):
- **K1** (#767): de afbakening zonder bepalingen; `bepaling_opties` eist bij een deelvraag een deelvraagterm.
- **K2** (#768): de dekking per deelvraag zonder begrip (`met_bron`/`geen_bron`); de werkplek toont de voortgang.
- **K3** (#769): geen *Vraag Lex* naast het gesprek.
- **K4** (#770): de tab Bronnen per deelvraag in rijen (`Groep`/`GroepRij`); geen boom om te lezen.
- **K5** (#771): één stijl – knoppen, kaartfamilie (`KLIK_KAART`), `FilterChip`, tellers en artefactkaarten
  zoals de mock-up.

**Daarna**: welke van de drie wegen op acceptatie de acht bronnen per deelvraag gaf (de opvulling, een splitsing
die alle koppelingen erfde, of het oude opneem-endpoint) vraagt de audit van dat werkgebied. Een splitsing erft
nog alle koppelingen; dat als voorstel laten landen is een eigen wijziging. `NodeAnnotatiePaneel` heeft nog eigen
sluitknoppen en de reviewkaart eigen knopconstanten.

---

### L. Getypte bepalingen bij het samenstellen, één plek voor de bronnen per deelvraag

**Aanleiding** (27 okt 2026). Op acceptatie typte de analist bij het samenstellen eigen bepalingen per deelvraag;
bij drie regelingen negeerde Lex ze en maakte het werkgebied "nog zonder bronnen". Daarnaast toonden de tab
Bronnen, de pagina Bronselectie en de deelvraagpagina bijna hetzelfde, elk met een deel van de handelingen.

**Besluiten** (door Claude op verzoek van de gebruiker, 27 okt 2026):
1. Een getypte bepaling is een keuze: ontleed (meer artikelen en regelingen in één tekst), in de graaf getoetst, en
   bij twijfel een vraag op hetzelfde kaartje met de tekst erin – nooit stil weg. Lange velden houden hun alinea's.
2. Eén inhoud voor de bronnen per deelvraag (`BronnenBijDeelvraag`) op de tab Bronnen, de deelvraagpagina en naast
   het gesprek; de besluiten, onderzoekspunten en zoekbeperkingen van de Bronselectie-pagina gaan mee. Het artefact
   Bronselectie is de tab Bronnen. De bronverkenner blijft (alles wat Lex vond, met bewijs).

**Fasen**: L1 (#772) graph-qa; L2 het gedeelde component; L3 de deelvraagpagina als `SplitDetail`.

### M. Betekenisonderzoek: begrippen vanuit hun juridische context

**Aanleiding** (27 okt 2026). Lex stelde definities voor op alleen de geannoteerde bronnode: "herziening" werd
het toepassingsgeval van art. 30fb lid 4 AWR, en bij "belasting" belandde het rechtsgevolg (grondslag voor
belastingrente) in de definitie. Het manifest bevat geen andere leden, geen contextdefinities en geen
verwijzingsdoelen.

**Besluit**: een deterministische *onderzoeksstand* naast het manifest (eigen id), gebouwd door de api en
gebruikt door voorstellen, meedenken en alle kaartacties; betekenissignalen vóór de definitie; strengere toetsen
op definities en voorbeelden; bronbewijs dat het overnemen overleeft. Geen nieuwe agent, geen vrije zoeklus.
Plan, opdrachttoets en voortgang: [`architectuur/plan-betekenisonderzoek.md`](architectuur/plan-betekenisonderzoek.md).

**Fasen**: M1 onderzoeksstand; M2 betekenisanalyse en definities; M3 voorbeelden en runs; M4 bewijs, export,
werkplek en meting.

---

### N. Begrippen: nieuwe bediening en generieke begrippen

**Aanleiding** (5 nov 2026). De begrippenschermen volgen de bediening van werkgebieden en annotaties niet: één begrip
heeft twee weergaven, de kaart is een altijd open formulier, en naast het gesprek kun je niet over passages besluiten.
Daarnaast wil je een begrip als *belastingschuldige* één keer definiëren, terwijl een begrip nu aan één werkgebied hangt.

**Besluit.** Eén begripinhoud op pagina en paneel, en een generiek kader boven de werkgebieden:
[ADR-006](architectuur/adr-006-generieke-begrippen.md).

**Fase 1: de nieuwe bediening** (alleen frontend):

1. U1: de ene begripinhoud (`useBegrip`, `BegripInhoud`, bewerken per blok);
2. U2: passages als rijen, toevoegen in een venster met `BronBoom`;
3. U3: relaties als zijblok, opvolging in het menu ⋯;
4. U4: het kader als rijen, met *Te doen*, zoeken en filter;
5. U5: de begrippagina verhuist naar het werkgebied;
6. U6: afronden, met een vormtest.

**Fase 2: generieke begrippen:**

1. G1: model en gebruik in de api;
2. G2: doorwerking en combineren tussen kaders;
3. G3: de graaf, conformiteit en export;
4. G4: de frontend, met `/begrippen/[id]` en de keuze Kader;
5. G5: Lex leest generieke begrippen en stelt koppelingen voor.

### O. Acceptatietesten via MCP

Een MCP-client doet op acceptatie wat een gebruiker op de schermen doet en bewijst de uitkomst per laag: het
antwoord van de BFF, de opslag via de api, de graaf en de logs. De autorisatie loopt via een accounttoken dat
wordt ingewisseld voor een gewone sessie, dus dezelfde controles gelden als voor een gebruiker. De vlag
`API_TOKEN_LOGIN` staat alleen op acceptatie aan. Het eerste scenario is `docs/acceptatie/wetsanalyse-e2e.md`.

Een team van agents voert dat scenario uit: de agent-jurist, de agent-gegevensspecialist en de agent-regelspecialist
(`.claude/agents/`), naar de disciplines uit de leidraad; de regelspecialist zet na de annotatie de stap naar
afleidingsregels (3b), buiten Lex zolang er geen regel als eigen object is (`docs/architectuur/plan-afleidingsregels.md`). Ze nemen echte beslissingen; op acceptatie is dat geen vervuiling, maar de bedoeling. Uit zijn beoordeling volgen verbeteringen, die de volgende
iteratie meet. Die lus stopt bij acceptatie: productie krijgt alleen wat een mens tagt.

Open: de events van een echte run bewaren als fixtures voor de Playwright-mocks, zodat die niet stil van de
werkelijkheid afdrijven. De MCP ziet zelf geen rendering; de schermen blijven bij Playwright.

### R. Verbeterplan uit de applicatiereview

Het verbeterplan (artifact *Verbeterplan Wetsanalyse-platform*, 6 nov 2026, op `fecfa983`) bundelt 249 bevindingen in
PR-stappen A–H. Elke stap wordt vóór het bouwen opnieuw getoetst op de code van dat moment: klopt de bevinding nog, is
er een betere oplossing, mag hij vervallen. Wat volgt is de stand na ronde 3 (7 nov 2026).

**Af (gemerged):** A1–A3, B1, B4, C1–C6, D1, D2, D6, E2, F1, G7, H4, en delen van B2, E7 en E8.

**Ronde 3, als losse PR's:**
- D4 status bij de tekst (#963) en één definitie van verouderd (#965); D3 tussenkoppen, tabellen en opschriften (#976);
  D5 bijlagen na de tekst (in behandeling).
- G6 het agent-token beslist niet (#966); B3 gesprek en account wissen (#969, #970); E1 de koppeldialoog weg (#968);
  E8 budget 0 en één boeking per beurt (#974); C7 kandidaten uit de graaf (#973).
- F4 cache op de inhoud (#978); G1 de beurt en de drain (#975, #979); B5 rem op afbreken (#977); G5 de importer niet
  als root (#980); F5 de projectie zonder rijslot (#982), F6 de export van de event loop (#984), F7 een cache-punt
  op de toollus (#981), en de inloglog van B2 (#985).

**Uitgesteld, met reden:**
- F2 en F3: op acceptatie 714 elementen tegenover 12.000 in het plan, en F1 haalde de zwaarste scans al weg. Herwegen
  vóór echte data.
- E4 (de beurtlogica uit `WerkplekClient`): een grote refactor zonder eigen gebruikersgevolg. E6 wacht op cijfers
  over de cache.
- F8 vervalt: zonder gemeten winst, zoals het plan zelf zegt. E7-rest en L5 vervallen: de drifttest in de poort vangt
  het eerder.
- H5 (één gedeelde modelstap): besluit 6 is gevallen (7 nov 2026, eigenaar). De methoderol `begrippen` vervalt; herhalen gebeurt alleen bij `end_turn`, en decompositie blijft erbuiten (H6). **H5 is af**: H5a #1015, H5b–d en f in ronde 9 (#1032), H5e de roltest (`tests/methode/test_methoderollen.py`) en het schrappen van de rollen `begrippen`, `decompositie` en `synthese` uit de skill. Elke modelaanroep loopt via `agent/llm_stap.py`. De setup-code (B2) vraagt een nieuw secret; vóór echte data opnieuw bekijken.

**Bij de eigenaar:** G2 vraagt een meldkanaal; G4 (hersteloefening) en G9 (verantwoordingsdossier) zijn geen PR. De
environment-regels en OIDC bij B5, `security.txt` en de naamsvermelding van het taalmodel bij G5 ook.

**Nog te doen in de repo:** G3 (rooktest na een uitrol), G8a (axe in de browsertests), E3 (sidebar), E5-klein, de
opruimstappen H1–H3 en H6–H9, en de rem op (IP, userid) bij B2.


### S. Multi-agent regie binnen een werkgebied

**Doel.** In één regiegesprek binnen een werkgebied vraagt de jurist iets als "zoek per deelvraag de bronnen". Een
regisseur maakt in code een plan, start per deelvraag een kindgesprek met een gewone run, laat er hoogstens
`REGIE_PARALLEL` tegelijk lopen, en bundelt de uitkomst. Het ontwerp staat in
[ADR-012](architectuur/adr-012-multi-agent-regie.md).

**Besluiten.**
- Het plan komt uit code, niet van een model. Er is één ingang voor elke run (`start_beurt`).
- Agents leveren voorstellen. Bronnen zoeken en annoteren zijn twee regieronden, met de jurist ertussen.
- Er loopt één regie per werkgebied en één per gebruiker. Het budget wordt vooraf geschat, het plan krimpt tot het past,
  en elk kind krijgt een aandeel.

**Bouwvolgorde.**
1. ADR-012 en dit spoor.
2. api: `gesprekken.ouder_id` en de regies.
3. graph-qa: één ingang en `ouder_run_id`, met stoppen dat doorwerkt naar de kinderen.
4. graph-qa: het plan in code, en `eenheden` bij het annoteren van een werkgebied.
5. graph-qa: de regisseur.
6. Werkplek: de kindgesprekken, het regiekaartje en *Stop alles*.
7. Meting op acceptatie, na akkoord (kost tokens).

**Stand (8 nov 2026).** Stap 1–6 zijn gemerged (#1076, #1081, #1082, #1085, #1087, #1088, met de begrenzing van het
agent-token #1100). Stap 7, de meting op acceptatie, staat in `architectuur/metingen/regie-2026-11-08/`.

**Open.**
- Het plan noemt bepalingen die al een annotatie hebben, met de reden waarom ze niet meegaan.
- Een schatting naar de lengte van een bepaling, als een meting dat waard blijkt.
- *Stop alles* en de trace op acceptatie meten.
- Begrippen in de regie, een reservering bij de api, `minReplicas: 1` voor graph-qa, en een Grafana-paneel.


## Centrale agent na A6 (ADR-016)

A6 is afgesloten op 15 nov 2026 (besluit gebruiker: geen nieuwe meetronde per bevinding). Eindverslag en slotmeting in
`docs/architectuur/metingen/` (A6, na A6, slot). Wat nog openstaat, op te pakken als het in gebruik opvalt of samen met
het werk eromheen.

**Plan (16 nov 2026, nog niet gebouwd):** [`architectuur/plan-centrale-agent-na-a6.md`](architectuur/plan-centrale-agent-na-a6.md).
Het brengt de punten hieronder en bevinding B-2 uit de E2E-test samen in vijf PR's:
- **D:** de meetset, punt 6 en 10;
- **A:** de kern per stuk in het blok `extern`, voor punt 1, 2 en 8;
- **C:** een begrensd kind vraagt of het verder mag, punt 3;
- **B:** de woordtoets wijst aan en de lezer beslist, met een gerichte set, punt 4 en 5;
- **E:** B-2 in het spoor zoekvragen.

Punt 7 is gebouwd met de agentprofielen (#1565), en alleen de meting staat nog open. A en C worden samen met die meting
gemeten. Er zijn vijf open keuzes voor de gebruiker.

1. **S01, regressie:** de tekst die het model naast `antwoord_extern` schrijft (`tekst_ernaast`) valt weg, dus het
   overzicht per gelezen stuk ontbreekt.
2. **Citaten bij uitspraken** zijn vaak trefwoorden, feiten of procedure in plaats van de dragende passage (S01, P01,
   P02, deels F02).
3. **Vragen naar boven:** een kind dat op zijn rondegrens stopt, vraagt niets (V03).
4. **De controle per stuk** heeft een gerichte set met bekende tegenspraken nodig; sinds de nieuwe regel 4 keer gedraaid
   zonder melding.
5. **De toets op dragende passages** markeert juiste samenvattingen als niet-dragend (HR:2023:1371).
6. **`delegatie_stand`** blijft onbenut: de stand komt uit de context. Bepalen of de set het nog moet eisen.
7. **Kinderen lopen tegen hun rondegrens aan:** stukken blijven ongelezen (S04, F02, P01), 200–300k per kind. Hoort bij
   het plan agentprofielen (`max_rondes`, `budget` per profiel).
8. **P01:** het eindantwoord maakt van het rapport één alinea.
9. **Klein:** E05 gaat via duiding, E08 toont een kale IRI, E03 krijgt twee sjabloonweigeringen, K18 heeft 61 keer
   `onbevestigd`.
10. **De meetset:** K03/K09 verwachten "14 dagen", S02 meet geen delegatie, de "goed"-teksten van F05/S04 zijn niet
    scherp.

## Volgorde en samenhang

- **A** loopt los van de rest en is vooral werk voor beoordelaars. Het blokkeert alleen semantisch
  werk aan de annotatieketen, niet B, D of E.
- **B** is af; vervolgwerk aan de herkomst volgt de werkwijze en verificatie van dat spoor.
- **D** en **E** zijn onafhankelijk. Het lezen van begrippen door Lex (spoor D, gebouwd) en E-fase 3 (koppelen aan
  bepalingen) gebruiken allebei het projectie- en schrijfpad van de api. Houd daar rekening mee bij het
  ontwerp van E.
- **C** eerst herijken. Een eventuele knowledge-check past het best bij D (ontdubbeling over een
  werkgebied).

## Open keuzes

1. **D — bediening**: *besloten 15 okt 2026* – Lex stelt voor (de Lex-gedreven stroom, zie
   *Leveringen en fasen*); zelf een begrip maken blijft mogelijk.
2. **D — toegang**: *besloten 14 okt 2026* – gedeelde werkgebieden, zoals de annotaties.
3. **D — kaders**: *besloten 15 okt 2026* – één begrippenkader per werkgebied, impliciet: geen eigen
   object, de IRI `urn:wa:kader:<werkgebied>` is afgeleid. Hergebruik tussen kaders komt later en
   vraagt dan wel een eigen object.
4. **D — deelvragen**: *besloten 19 okt 2026* – optioneel; Lex stelt ze voor uit de analysevraag. Zonder
   deelvragen werkt alles zoals daarvoor; de dekkingscheck per deelvraag verschijnt alleen als ze er zijn.
5. **D — SHACL bij accorderen**: *besloten 16 okt 2026* – diagnostisch, zoals bij de JAS-projectie:
   accorderen kan, kaart en export tonen of een begrip NL-SBB-conform is (zie ADR-003, fase F3).
6. **C**: blijft de leerlus een doel, en in welke vorm?
7. **A — scope**: horen relaties (operand, afleiding) en beleidsregels met rekenvoorbeelden bij
   activiteit 2? Zie het onderzoek §17, punten 7 en 9. *Relaties besloten 8 nov 2026*: ja, als relaties
   tussen markeringen (deelactiviteit 2c), zie [ADR-011](architectuur/adr-011-relaties-tussen-markeringen.md).
   Beleidsregels met rekenvoorbeelden blijven open.
8. **A — Rechtsbetrekking zonder genoemde partijen** (jurist): telt een impliciete partij (de
   ontvanger, de belastingschuldige) voor een Rechtsbetrekking (H2:44: een relatie tussen twee
   rechtssubjecten), of is "Een belastingaanslag is invorderbaar …" een rechtsgevolg (Rechtsfeit)?
   Het model wijst de centrale norm hier af, de referentie (IW01, provisional) zegt Rechtsbetrekking.
   Na het oordeel wordt het een deterministische regel (klasse-invariant), met een meting – niet
   eerder, want anders legt de code een methodekeuze vast die nog open is. Hoe je zo'n partij
   vastlegt, staat in ADR-011: alleen als Rechtssubject en alleen door de jurist; of ze telt, blijft open.
9. **GraphDB-licentie**: de Free-sleutel volstaat voor de proeftuin. Voor gebruik in een
   organisatie moet Graphwise de licentievorm bevestigen; Enterprise geeft meer gelijktijdige
   queries, enterprise-authenticatie en clustering. Overstappen naar Jena/Fuseki is geen doel: dan
   vervallen de ingebouwde MCP-server, de Lucene-connector en de similarity-plugin waar graph-qa
   en de importer op leunen.
10. **A — subklassen als subtype** (plan methodes scheiden, deel 2, T4): moet een markering de soort rechtsbetrekking
    (aanspraak en verplichting, bevoegdheid en gehoudenheid, immuniteit, vrijheid) of rechtsfeit (rechtshandeling,
    feitelijke handeling, gebeurtenis, tijdsverloop) als `jas_subtype` dragen? *Besloten 13 nov 2026*: nu niet. De
    subklassen staan in de skill en Lex noemt ze in een duiding waar de tekst ze draagt (G1). Vastleggen raakt het
    contract van de api, de werkplek en de exports, en vraagt bewijs dat de keten zelden heeft; het blijft open.
11. **A — detectorgrenzen tegen de markeerregels van de Handleiding** (plan methodes scheiden, deel 2, T6): waar de
    detectoren afwijken van de markeerregels (een voorwaarde als heel zinsdeel, een afleidingsregel met werkwoord en
    voorwaarden, alleen markeren wat aan een centrale klasse hangt), staat in
    [annotatieketen.md](architectuur/annotatieketen.md), *De markeerregels van de Handleiding tegenover de
    detectoren*. Een detector wijzigen is een eigen stap met een annotatiemeting; welke eerst, blijft open.
