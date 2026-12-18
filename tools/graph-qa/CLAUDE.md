# CLAUDE.md – graph-qa

Werkgids bij het aanpassen van deze agent. Wat de dienst doet, hoe je hem start en welke env-vars er
zijn, staat in `README.md`; dit bestand beschrijft hoe de code in elkaar zit en welke eigenschappen je
niet mag breken.

## Hoe deze gids werkt

Dit bestand bevat wat je nodig hebt om veilig te wijzigen: de opbouw van de graaf, de poorten, de brongetrouwheid,
de runs, de routering, de invarianten, de tests en de harde regels per keten. **Hoe elke keten en route werkt**
(de nodes van de antwoordketen, de toollaag, de annotatie- en begrippenketen, de werkgebied-ketens, de leesroutes)
staat in [`docs/componenten/graph-qa.md`](../../docs/componenten/graph-qa.md), onder dezelfde kopnamen als hier
vroeger: een verwijzing als "graph-qa `CLAUDE.md` §*Toollaag & queries*" vind je daar.

Bouw je een keten of wijzig je er een, dan werk je de beschrijving in `docs/componenten/graph-qa.md` bij en zet je
hier alleen een regel bij §*Harde regels per keten* als hij niet gebroken mag worden.

**Eén beurt van begin tot eind:** `POST /v1/runs` (`api/main.py`) → `start_beurt` → de graaf
(`agent/orchestrator.py`) → de ingang kiest in code een route (`agent/routes.py` `ROUTES`, `nodes/supervisie.py`
`_kies`), anders de centrale agent (`agent/agentvorm.py`) → de node of keten → vastleggen in `agent/beurt.py`
(eerst de annotatielaag, dan het chatbericht met het artefact).

## In één zin

Een retrieval-augmented QA- en annotatiedienst op de BWB-kennisgraaf: antwoorden komen
**uitsluitend** uit de graaf (via een getypeerde toollaag) en worden achteraf op brongetrouwheid
gecontroleerd; annotaties komen uit een hybride pijplijn (detectoren → classifier → gerichte reviewer)
met offsets die nooit van een model komen.

**Naar de gebruiker heet deze agent Lex.** De naam en de kadering (hulpmiddel voor wetsanalyse, de
jurist beoordeelt en beslist, geen juridisch advies) staan in het **IDENTITEIT-blok** van
`SYSTEM_PROMPT` (`agent/prompts.py`) – de enige plek met de volledige tekst; de specialisten stapelen
erop, dus hij geldt voor elk agentprofiel. Lex stelt zich **alleen op verzoek** voor. De interne rollen van de
annotatieketen (classifier en reviewer in `agent/jas_pipeline/`) blijven **naamloos**: Lex is de dienst
als geheel. Code, image en env-vars heten `graph-qa`.

## Opbouw

De code leeft in `agent/` (domein) en `api/` (HTTP); er is bewust **geen** `graph_qa/`-package, dus
`pyproject.toml` noemt de packages van de wheel expliciet – anders faalt `uv sync`. De bron- en
ankerlogica die de api en de agent delen staat in `packages/bronmodel` (`wetsanalyse-bronmodel`).

### De graaf (`agent/orchestrator.py` + `agent/nodes/`)

`orchestrator.build_graph` bouwt een LangGraph `StateGraph`; de nodes staan per keten in `agent/nodes/`:

| Module | Wat erin zit |
|---|---|
| `nodes/supervisie.py` | de ingang (`ingang_node`, de routes in code vóór het model), `_entry_node`, advance, afwijzen |
| `nodes/antwoord.py` | agent ⇄ tools, verify, correct, finalize |
| `nodes/sjabloon.py` | de afronding met een sjabloon (ADR-008): vullen uit de trace |
| `nodes/annotatie.py` | annoteer (voorbereiding + `jas_pipeline.keten.analyseer`) en emit |
| `nodes/annotatie_lezen.py` | de leesroute: eerst zoeken in de opgeslagen annotaties, dan formuleren |
| `nodes/bron_lezen.py` | een stuk dat de vraag bij id noemt (ADR-013): de leestool van de connector in code, dan formuleren |
| `nodes/bron_lijst.py` | een lijstvraag over een bron naast de wet ("het laatste stuk van dossier 32140"): de zoektool in code, het blok `stukken`, zonder model; ook een telvraag ("hoeveel …", "hoe verdelen … zich over de instanties": `Stukken.telling` uit `totaal`, `dekking` en een `per_<woord>` van de bron, nooit uit één pagina) en stukken die bij een regeling horen (het bwb-id bij een connector met `wetsverwijzing`, anders de naam in de titel met een kanttekening; Kamerstukken ronde 5, K17/K25/K26, Rechtspraak R22; zonder genoemde regeling geldt dat patroon niet, Staatsblad B18). Een fout van de bron zelf (`BRONFOUT`: onbereikbaar, bezet, zoekvraag geweigerd) is een vaste melding zonder model, zoals bij een genoemd stuk (ronde 5, RX1: 90k tokens); alleen een andere fout gaat naar de agent. Vindt een woordgroep in de tekst niets, dan zoekt hij de losse woorden, allemaal, en zegt dat (wetgeving_live L-K2) |
| `nodes/overzicht.py` | de overzichtsroute: overzicht en tekst uit de graaf, zonder model |
| `nodes/lijst.py` | de lijstroute: een lijstcommando van de werkplek (`/regelingen`, …; actie uit `LIJST_ACTIES`), de lijst en een vaste zin in code (`agent/lijsten.py`, register `bronmodel.lijsten`), zonder model en zonder `verify` |
| `nodes/keuzekaart.py` | de keuzekaart voor open punten (plan methode-gaten fase 4a, R3-rest): een klik `kies_lezing` (`KEUZE_ACTIES`) of een vraag als "welke keuzes staan open bij regel R4?" (`keuzekaart.is_keuzevraag`); de code leest het werkgebied, zet de id's van de open punten (van één regel, of alle) in een `keuzekaart`-event met een vaste zin, zonder model en zonder schrijfroute: het besluit neemt de jurist in de werkplek (`besluitOpenPunt`, nooit het agent-token). Een regel als onderwerp (*Vraag Lex* bij een afleidingsregel) wijst de regel aan (`bouw(regel_id=)`) |
| `nodes/diagram_uitwerken.py` | *werk dit diagram uit* (plan methode-gaten fase 4d, G11, K4): een klik `diagram_uitwerken` (`DIAGRAM_ACTIES`) of "werk dit diagram uit" (`diagram_uitwerken.is_diagramvraag`) bij één bepaling (het onderwerp van *Vraag Lex*, anders de focus) in een werkgebied; de code leest de markeringen, het skelet, de begrippen, de herleiding van het werkgebied (`haal_herleiding`, G4) en de regels, en zet per formulering de stand van begrip, regel, voorbeelden en open punten op een rij (of een formulering een regel draagt, telt `regels_kern.inventaris`, net als de regels-agent) met de volgende stap als suggestie (begrippen- of regels-agent, of *Kies een lezing*), zonder model en zonder schrijfroute |
| `nodes/delegatie_plan.py` (`leesronde_plan`) | de leesronde (plan methode-gaten fase 5e, G12): een klik `lezingen_onderbouwen` of `interpretatie_zoeken` (`LEESRONDE_ACTIES`), of "onderbouw de lezingen" / "zoek de wetsgeschiedenis bij dit open punt" (`leesronde.is_leesrondevraag`), bij een open punt of begrip als onderwerp (`Onderwerp.soort` `open_punt`; een regel gaat langs de regels-agent, actie `interpretatie`, met hetzelfde `leesronde.leg_voor`, ronde 4); de code maakt het plan (`leesronde.plan_open_punt`: per open toets aan wetsgeschiedenis of rechtspraak één subagent, hoogstens drie; `plan_begrip`: twee), met de kaart `sa_start` en een schatting uit de profielgrenzen. Na de klik legt `subagent_vervolg` vast wat gelezen én geciteerd is (`leesronde.leg_vast`: `POST …/onderbouwing` per lezing, bij een begrip het voorstel `interpretatie`, bij een regel een kaartrun `interpretatie` met een voorstel per bron), met tekst uit code en zonder bundel; Lex kiest geen lezing en vinkt niets af. De passage zet `SPRONG` (" … ") tussen alinea's die in het stuk niet op elkaar volgen (`leesronde.passage_met_sprongen`; een passage boven de grens van de api kapt alleen op hele alinea's, letterlijk, met `AFGEKAPT` erachter: review dec 2026, GT10), de duiding is bij een id midden in een zin de hele zin (`toewijzing`), de opdracht vraagt de vorm van de toewijzing ook bij `niet_gelukt`, en een kind dat op zijn grens stopte, krijgt ook hier het aanbod *Zal ik verder lezen?* onder de tekst (`subagent.open_aanbod`; meting leesronde 8 dec 2026). Fixronde 2 (nameting 9 dec 2026): volgde een kind de vorm van de toewijzing niet (`leesronde.in_vorm`: het hele id opent de regel, zoals in `toewijzing` en noemt precies één lezing of "geen lezing"), dan zet één strikte modelstap de stukken buiten de vorm bij een lezing (`leesronde.wijs_toe`, `Rol.LEESRONDE_TOEWIJZING`, tool `wijs_lezing_toe` met de labels als enum; een fout laat ze bij het punt); dezelfde bron staat per ronde één keer (`per_lezing`, op soort en vindplaats) en de api vervangt een eerdere vondst van Lex met die bron; *Nee* op het aanbod rondt af met een vaste tekst (`leesronde.AFGEROND`) en hervat het kind niet |
| `nodes/scenario_aanvullen.py` | *vul het scenario aan uit de analyse* (plan methode-gaten fase 5c, G10e met Lex): een klik `scenario_aanvullen` (`SCENARIO_ACTIES`) of de vraag (`scenario_aanvullen.is_aanvulvraag`, in een werkgebied); de code leest het stapvoorstel van 5b (`scenario_voorstel`) en zet het scenario als artefact naast het gesprek, zonder model. Alleen bij de eerste stap met een gat (`open_gat`) vraagt één strikte modelstap (`Rol.SCENARIO_VERBAND`, methode van `intake`) welke rechtsbetrekking er ontstaat, met hoogstens twee kandidaten uit de markeringen van de stapbronnen; de code houdt alleen bestaande, actuele markeringen van de klasse Rechtsbetrekking over (`kandidaten`, `toets`). Zonder markeringen stelt de code de vraag zelf; zonder gat geen modelstap; een modelstoring wordt de vaste vraag (`stel_vraag`), nooit een afgebroken beurt, ook niet na een geslaagde schrijfactie. Een klik (`intake_id` `sc-<scenario>-t<totaal>`: het totaal bij de start van de ronde, zodat de teller absoluut blijft, `teller`) toetst de keuze opnieuw en maakt het antwoord een concept in een nieuwe revisie van het scenario (`inhoud_met_antwoord`), nooit een relatie in de laag. Fixronde (meting 8 dec 2026): een kandidaat is alleen goed als de markering zelf de gevraagde rechtsbetrekking is (liever geen dan een verkeerde; tweede fixronde 9 dec: passend is een recht, plicht of bevoegdheid tussen het rechtssubject en een andere partij die door de stap ontstaat, wijzigt of eindigt, ook na een termijn of voorwaarde, en het model krijgt het rechtssubject mee, want na de eerste ronde bood het geen enkele kandidaat meer aan), één vraag per kaart (`een_vraag` kort een tweede vraag af), een markering die nog een voorstel is draagt dat op de kaart, en de samenvatting telt een stap met rechtsgevolgen van de jurist niet als open (`gaten_telling`). Fixronde 3 (nameting 9 dec: 0 van 4 modelstappen bood een kandidaat aan): de code sorteert voor (`kandidaten`: eigen bron van de stap vóór een deelvraag, de bepaling zelf vóór deels, beoordeeld vóór voorstel, hoogstens `MAX_LIJST`, elk met `reden`); precies één sterke kandidaat zet de code met zijn reden op de kaart zonder model (`enige_sterke`), een lege lijst vraagt open zonder model, en anders kiest het model uit de lijst (een `enum` in het schema, en `toets` weigert wat erbuiten valt). Fixronde 4 (nameting 3: het dwangbevel was nog een voorstel, en het filter onderscheidt een taakbepaling niet van een rechtsgevolg van de stap): een voorstel is ook sterk als een relatie uit `GEVOLGRELATIES` (afgeleid uit de catalogus: creëert, wijzigt, beëindigt) ernaar wijst vanuit een rechtsfeit van dezelfde stap (een Rechtsfeit-markering in zijn bronnen of het rechtsfeit van de stap), ook een relatie die nog een voorstel is; de reden noemt haar en het voorbehoud blijft. Zonder relaties (de opzet van de metingen op acceptatie) verandert er niets. Fixronde 5 (nameting 4): de toelichting op de kaart komt uit dezelfde relatie als de reden (`relatiezin`, `toelichting`), niet uit de gaten van de stap; een antwoord zonder `deelvraag_id` gaat naar de enige open stap (`stap_van_antwoord`) of schrijft niets en zegt dat (`STAP_ONBEKEND`), en "opgeslagen" staat er alleen bij een nieuwe revisie (anders `NIET_OPGESLAGEN`, dezelfde stap opnieuw). Een scenario als onderwerp (*Vraag Lex* bij een scenario) wijst het scenario aan (`_aangewezen`); anders kiest de code het happy scenario |
| `nodes/bepaling.py` | de bepalingsroute (ADR-010, laag 2): de tekst van een bepaling uit `bepaling_workflow`, zonder toollus |
| `nodes/werkgebied.py` | de werkgebied-worker: één stap van het samenstellen van een werkgebied (activiteit 1) |
| `nodes/agent_taak.py` | één taak van een agent op een werkgebied (deelvragen, begrippen, het werkgebied annoteren; F3c) |
| `nodes/context.py` | `Bouw` – wat een node buiten zijn state om nodig heeft |

De nodes zijn gewone functies `(b: Bouw, state)`; `Bouw` draagt de poorten, de stopvlag, de drie
modelnamen en de contexthelpers, en `build_graph` bindt hem met `functools.partial`. **Roept een node
een andere aan, geef `b` dan expliciet door** – de suite wijst die valkuil aan.

```
ingang ─────┬─ antwoordketen:    agent ⇄ tools → verify → (correct) → finalize → advance   (de centrale agent; overdracht → een route hieronder)
            ├─ annotatie-worker: [agent ⇄ tools als ophaal-agent] → annoteer → emit → advance
            ├─ leesroute:        annotaties_zoeken → agent ⇄ tools → verify → finalize
            ├─ genoemd stuk:     bron_lezen → agent ⇄ tools → verify → finalize   (een id als kst-35496-F, ADR-013)
            ├─ lijstvraag:       bron_lijst → verify → finalize   (zoektool in code, geen model; een fout van de bron is een vaste melding, een andere fout → agent)
            ├─ begrippen lezen:  begrippen_zoeken → agent ⇄ tools → verify → finalize
            ├─ regels lezen:     regels_zoeken → agent ⇄ tools → verify → finalize   (search_regels + get_regel in code)
            ├─ contenttoets:     contenttoets_voorbereiden → agent ⇄ tools → verify → finalize   (proefvlag `CONTENTTOETS`, profiel `contenttoets`)
            ├─ overzichtsroute:  overzicht_bouwen → verify → finalize   (geen model; bij een bouwfout → agent)
            ├─ lijstroute:       lijst_bouwen → finalize                (een lijstcommando; geen model, geen controle; een fout is een vaste zin)
            ├─ keuzekaart:       keuzekaart_bouwen → finalize           (open punten voorleggen; geen model, Lex kiest niets)
            ├─ diagram:          diagram_uitwerken → finalize           (stand per formulering; geen model, Lex start niets)
            ├─ leesronde:        leesronde_plan → einde                 (leesplan uit code + bevestiging; na de klik legt subagent_vervolg vast)
            ├─ scenario:         scenario_aanvullen → einde               (stapvoorstel naast het gesprek; een model alleen bij een gat)
            ├─ bepalingsroute:   bepaling_lezen → verify → finalize     (tekst uit code, één aanroep voor de toelichting; anders → agent)
            ├─ werkgebied-worker: werkgebied_intake → einde              (één stap van het samenstellen)
            ├─ bronselectie:     bronselectie → einde                   (één stap van de bronselectie per deelvraag, spoor J)
            ├─ agents:           agent_taak → einde                        (deelvragen, begrippen; F3c)
            ├─ delegatie:        subagent_plan, regie_voorstel, subagent_vervolg, subagent_route (ADR-016 §A3–A5)
            └─ afwijzen (geen wetgevingsvraag; `wijs_af`)
```

De vorm ligt vast in `tests/routes/test_graafopbouw.py` (nodes en edges, met en zonder ingang). Wijzig je
de routering, dan faalt die test – dat hoort, maar het moet een bewuste wijziging zijn. Zonder ingang
(`enable_planning=False`, alleen in tests) blijft alleen de antwoordketen over. De supervisor (een modelstap vóór de
agent die worker en specialist koos) is met ADR-016 §A7 weggehaald (15 nov 2026); hij staat in de git-historie
(`agent/supervisor.py`). De decompositieketen
(`ENABLE_DECOMPOSITION`) is in november 2026 weggehaald; hij staat in de git-historie
(`agent/nodes/decompositie.py`).

Ondersteunend, op agent-niveau omdat meerdere ketens ze delen: `agent/state.py` (de `State`-TypedDict;
`messages` en `entities_seen` zijn `operator.add`-reducers), `agent/berichten.py` (het venster naar de
LLM), `agent/narratie.py` (de statusregels, `_stap`) en `agent/doel.py` (waar gaat deze beurt over).
`agent/agent.py:answer_stream` is de dunne wrapper: providers bouwen, checkpointer kiezen, graaf
compileren, SSE-events leveren, en per beurt de beurtvelden resetten.

### Poorten & adapters (DI)

- **`ports.py`** – `GraphPort` / `LLMPort`. Alles wat naar buiten praat loopt hierlangs, zodat tests
  fakes injecteren.
- **`adapters/anthropic_llm.py`** – Anthropic Messages API via Azure AI Foundry (`…/anthropic`),
  `create()` en `stream()`, bewust géén langchain-chatmodel. **Prompt-caching**: het systeemblok mag
  als `[stabiel, variabel]` binnenkomen (`ports.Systeem`) en het cache-punt gaat op het stabiele deel.
  Caching is een prefix-match: zet je plan of geheugen-context vóór de identiteit, dan is de cache
  stil waardeloos. Onder `_MIN_CACHE_TEKENS` gaat er geen cache-punt op. Weigert de provider
  `cache_control` (op Foundry een beta-functie), dan zet de adapter zichzelf uit en herhaalt de call
  zonder – caching mag nooit "de dienst ligt plat" kosten. Knop: `PROMPT_CACHING=false`. Het punt op een gesplitste
  systeemprompt (de antwoordlus) houdt een uur (`PROMPT_CACHE_TTL`, standaard `1h`): de tools staan ervóór
  en vallen eronder, dus het voorvoegsel overleeft de pauze waarin de jurist een antwoord leest. Het punt op de
  historie houdt 5 minuten. Weigert de provider de TTL, dan valt de adapter terug op 5 minuten. De nulmeting staat in
  `docs/architectuur/metingen/context-2026-11-12/`: het koude begin van een beurt was 40–70% van de gewogen kosten.
  Server-compaction en context editing van de API gebruikt Lex bewust niet. Ze kunnen de lopende beurt inkorten,
  en de dure post is het herschrijven van het voorvoegsel, niet de omvang van de historie.
  **De antwoordlus heeft geen variabel systeemdeel meer.** Plan, GESPREKSCONTEXT, werkgebied, onderwerp, BRONNEN IN DEZE
  BEURT en AFRONDEN_EXTERN staan als eerste blok in de vraag van de lopende beurt, onder `berichten.BEURTCONTEXT_KOP`
  (`berichten.met_beurtcontext`). Ze staan dus ná de historie, en de checkpoint krijgt ze niet. Daarbij komen twee
  cachepunten op de berichten (`stream(berichtpunten=)`): het eind van de historie van deze beurt (schrijven) en dat
  van de vorige beurt (lezen). Samen met de systeemprompt en het punt aan het eind zijn dat er vier, het maximum.
  Zo leest een vervolgbeurt de historie uit de cache in plaats van haar opnieuw te schrijven. Een meetvlag op het verzoek (`ChatRequest.beurtcontext_plek="systeem"`) zet de vorm van vóór ADR-015 terug, alleen om beide vormen op dezelfde code te vergelijken; de werkplek stuurt hem niet. Een test die wil
  weten wat het model te horen kreeg, leest `FakeLLM.prompts` (systeem plus beurtcontext, per aanroep); `calls` blijft de kwargs van de aanroeper.
- **`llm_stap.py`** – de gedeelde modelstap (H5). `aanroep(llm, rol, **verzoek)` geeft de kwargs ongewijzigd door,
  geeft een `Stopreden` terug, logt één `model_aanroep` (rol, model, stopreden, duur, gebruik, wat het model schreef zonder inhoud – `uitvoer_tekst_tekens` en per tool `uitvoer_tools` – en de opbouw van het verzoek uit
  `agent/verzoekopbouw.py`: tekens van tools, systeemdelen, historie en lopende beurt, plus `tools_hash`/`system_hash`,
  en `methode_sha` = `methode.vingerafdruk(rol)` uit de sectie-sha's van `PAKKET`, dezelfde bron als de catalogus van
  ADR-014; geen inhoud) en eist dat
  de systeemprompt de methodetekst van de rol draagt (`Rol.methoderol`, of `methoderol=` voor de specialist van de
  antwoordlus). **De opbouw wordt per aanroep één keer berekend**: de stap zet haar met de rol in het
  `Aanroepkader` (`verzoekopbouw.aanroepkader`, een contextvariabele), de adapter leest het daar (`voor_meter`) en geeft het
  aan de meter. Het kader reist niet in de kwargs, dus het verzoek blijft byte-gelijk. `kader=` op `aanroep`/`stroom` is wat
  de aanroeper over het verzoek weet (`beurt_start`, `opdracht`, `venster_telling`, `historiegrens_tekens`). Een `Rol` kiest
  bij zijn definitie of hij een **lus** is (`Rol.lus`: de antwoordlus en de ophaal-agent): alleen een lus heeft een context
  in de contextweergave. `stroom` doet hetzelfde voor de streamende antwoordlus en logt bij `final_message()`. De
  antwoordlus, de ophaal-agent en de toelichting van de bepalingsroute lopen erlangs. `vraag_tool` is de vorm voor één tool (meestal strict):
  `pogingen` verplicht, `haal` bepaalt wat bruikbaar is, de tellers houden hun namen (`llm_calls`, `review_calls`,
  `afgekapt`). Na `refusal` of `max_tokens` geen tweede poging (`GEEN_HERHALING`, H5d). Geen eigen retry (dat doet de SDK) en geen except. Een nieuwe modelaanroep gaat hierlangs, met een
  eigen `Rol` en een scenario in `tests/context/test_modelverzoeken.py`: dat legt elk verzoek byte voor byte vast.
  `tests/methode/test_methoderollen.py` eist dat elke methoderol uit de skill een aanroep heeft, dat elke `Rol` gebruikt wordt
  en dat niemand buiten de adapter en de stap `llm.create` of `llm.stream` aanroept.
- **De modelkeuzes per agentprofiel en stap** (`agent/modelkeuze.py`; api §*Modelkeuzes van Lex*). Het model hoort op het
  agentprofiel, zoals `model:` bij een subagent van Claude Code; de beheerder kiest het in het beheer, zonder uitrol. De
  sleutels staan in `bronmodel.modelkeuzes`: `agent:<profiel>` (elk agentprofiel), `stap:<rol>` (elke `Rol` zonder
  toollus) en `stap:subagent`; `tests/centrale_agent/test_modelkeuze.py` eist dat elk profiel en elke stap er precies één keer in staat,
  en dat elke lusrol met een profiel draait. Lex neemt alleen de modelnaam over: endpoint en sleutel blijven
  `AZURE_FOUNDRY_*`.
  - **Eén plek**: `llm_stap.aanroep` en `llm_stap.stroom` vragen vlak voor de aanroep `modelkeuze.kies(sleutels,
    gevraagd)`, met de sleutels in volgorde van voorrang (`llm_stap._sleutels`): `agent:<profiel_id>` uit het kader van
    de agentvorm, dan `stap:subagent` als `agentvorm.Subagent` `modelrol` zette, dan `stap:<rol>`. Een aanroeper weet er
    niets van; zonder stand is het verzoek byte-gelijk (`tests/context/test_modelverzoeken.py`).
  - **Voorrang**: de eerste sleutel met een keuze; anders vervangt het standaardprofiel alleen het gewone model
    (`gevraagd == Settings.llm_model`), dus een eigen env-knop (`LLM_MODEL_ROUTER`, `_OPHAAL`) blijft wat hij was.
  - **Lezen**: `modelkeuze.ververs` in `api.main.start_beurt`, hoogstens elke `VERS_S` (60 s), met `TIMEOUT_S`; een
    onleesbare api houdt de vorige stand, zonder stand geldt de env. Alleen een eigen keuze met een `claude-`-model telt.
  - **Een model dat de straat niet heeft** (404, of 400 over het model) valt terug op het gevraagde model, voor de rest
    van het proces (`_KAPOT`, logregel `modelprofiel_terugval`).
  - **De logregel `model_aanroep`** draagt `modelprofiel`, `modelsleutel` en `modelbron` (`keuze`, `standaard`, `env`,
    `terugval`).
  - **De herkomst van een annotatie noemt het echte model**: `run.model` en `prov.model` zijn het model van
    `stap:jas_classifier` (`modelkeuze.model_voor`), en `run.instellingen.reviewer_model` dat van `stap:jas_reviewer`.
  - Waar een id of cachesleutel `settings.llm_model` draagt (`werkvoorraad_id`, de begrippenbatches), staat nog het
    env-model: een batch die al klaar is, draait dan na een nieuwe keuze niet vanzelf opnieuw.
- **`adapters/graphdb_graph.py`** – `make_graph(settings)` → `MCPClient`; roept `require_graph()`.
- **`mcp_client.py`** – synchrone MCP-client (Streamable HTTP): `sparql()` via `sparql_query`,
  `semantic_search()` via `similarity_search`, één persistente `httpx.Client`. `_reject_updates`
  weigert SPARQL die op een update lijkt. **De MCP-handshake hoort bij de verbinding, niet bij de
  aanroeper**: GraphDB weigert zonder sessie élke `tools/call` met een HTTP 400. `_rpc` doet de
  handshake zelf bij de eerste aanroep en herhaalt hem één keer bij een 404 (de server kent de sessie
  niet meer – GraphDB is niet-persistent en komt na een herstart zonder sessies op). Een `FakeGraph`
  kan dit principieel niet vangen: die antwoordt zonder handshake.
- **`mcp_server.py`** – de andere kant op: een stdio-MCP-server over de eigen toollaag (`graph-qa-mcp`,
  `mcp`-extra). `tools/list` is `anthropic_schemas()`, `tools/call` is `dispatch()` – een doorgeefluik,
  geen kopie. Hij bestaat zodat een externe agent niet zelf SPARQL schrijft en in de valkuilen hieronder
  loopt. `tests/mcp_server/test_mcp_server.py` bewaakt dat hij exact de tools van de agent aanbiedt. De omgevingstool (X10) krijgt er een documentpoort zonder gesprek: de *noemt*-verbindingen naar de kennisbank
  (scope `platform`) wel, privé- en werkgebieddocumenten nooit; de documenttools zelf biedt de server niet aan. Naar buiten draagt hij het
  contract als MCP (review ADR-013): per tool `annotations` (`gedrag`: alleen lezen, herhaalbaar, `openWorldHint` voor een
  bronconnector), een `outputSchema` (`resultaat.CONTRACT_SCHEMA`) voor de graaftools en connectortools, het resultaat ook
  als `structuredContent` (gevalideerd tegen dat schema voor elke contracttool, elke pagina), en bij een gelezen stuk een
  `resource_link` met `lastModified` = de versie die gelezen is. In de antwoordlus van Lex verandert niets.

## Bepalingen ophalen: wat de graafstructuur vraagt

De tools `get_artikel`, `get_lid` en `get_bepaling` voeden het model; het annotatiecorpus komt níét
hier vandaan maar uit `bronmodel.resolve` (zie §*De annotatieketen*).

- **Onderdelen hangen aan `heeftOnderdeel`**, en dat is een boom (`aa.` onder het lid, `1°` onder `aa.`),
  vandaar `heeftOnderdeel+`.
- **Structureel pagineren, op hele eenheden** (`resultaat.per_eenheid`). `get_artikel` levert de leden
  (de onderdelen onder een lid horen bij `get_lid`), `get_lid` de onderdelen – één rij per onderdeel,
  met zijn eigen jci, in documentvolgorde (a … z vóór aa, een genest onderdeel direct na zijn ouder;
  `ORDER BY ?o` is lexicaal) – en `get_bepaling` de subdivisies, numeriek gesorteerd. Past het niet,
  dan gaat `vervolg` verder bij de eerstvolgende eenheid; een lid of onderdeel wordt nooit
  doorgeknipt. De gegevens van de bepaling zelf (tekst, jci) staan één keer apart in het resultaat.
- **Decimale nummers ("25.1") van een beleidsregel lopen via `get_bepaling`** (op `bwb:nummer` binnen de regeling): een
  divisie heeft geen artikel-IRI. Een artikel met een punt ("5.1", "10.6ter" in de Wet IB 2001) of een Romeins nummer
  ("I", "Ia" in een wijzigingswet) neemt `artikel_iri` wel aan (`_ART_IRI_RE`), want de importer schrijft `…:artikel:5.1`;
  een artikel dat de graaf niet kent, is in `get_artikel`/`get_lid` `niet_gevonden` met `get_bepaling` als alternatief
  (`?bestaat`), nooit een leeg `ok` (rooktest acceptatie 29 nov 2026). `bwb:tekst` is daar optioneel: veel bepalingen hebben alleen
  onderdelen of subdivisies.
- **Een bepaling kan een container zijn.** Een circulaire heeft `heeftDivisie`/`heeftArtikel`
  (subdivisies) náást `heeftOnderdeel` (de opsomming ván één divisie). `get_bepaling` geeft de
  subdivisies met hun tekst (`_subdivisie`; boven `MAX_SUBTEKST` alleen het begin, een voorproef), en `openen` bij een
  subdivisie die zelf nog subdivisies of onderdelen heeft. Een **heel getal** bij een beleidsregel heeft wél een
  `:artikel:`-IRI, en zijn subdivisies hangen niet onder die iri (`…:id:BWBR0024096%2FCirculaire.divisie25%2F…`): het
  duidingssjabloon telt een passage in een subdivisie onder de bepaling die haar bevat langs `vullen.subdivisies`, met
  de subdivisie als vindplaats. Eerst kwam alleen het begin (200 tekens) mee, en vielen in BK-05 van de eindmeting van
  spoor X alle negen passages uit de Leidraad weg (`tests/sjablonen/test_subdivisie_citeren.py`).
- **`_NUMMER_VRIJ_RE` staat letters op elk segment toe, en een Romeins eerste segment** ("7a.1", "22bis.1", "73.3a.2") – anders
  worden bestaande bepalingen als tikfout geweigerd.
- **Een divisie is geen artikel.** `aanduiding_in_woorden` maakt "art. 9 lid 1" of "bepaling 25, 25.1"
  op grond van het knooptype, niet uit het nummer.
- **`ORDER BY` op een IRI is lexicaal**: lid 10 komt dan vóór lid 2 en geneste onderdelen vóór hun
  ooms. Sorteer numeriek (in SPARQL of bij de consument).

## Brongetrouwheid (`provenance.py` + `grounding.py`)

- `provenance.iter_refs` herkent vindplaatsen (BWB-IRI's, jci-strings, kale BWB-id's) in
  **tool-resultaten**; `collect_sources` bouwt de ontdubbelde bronnenlijst. Bronnen komen nooit uit de
  prozatekst van het model.
- **Eén bepaling is één bron.** `collect_sources` ontdubbelt op de bronnode uit
  `bronmodel.vindplaats` (dezelfde regels als de importer en `bronDoel` in de werkplek; de vectoren in
  `frontend/lib/jci-vectoren.json` toetsen alle drie). `uri` is de graaf-IRI, `iri`/`jci` bewaren beide
  vormen, `label` is leesbaar ("Artikel 26a, lid 2", "Hoofdstuk I") en `bron_iri`/`bwb_id`/`soort`
  reizen mee. Een hoofdstuk valt dus niet samen met de regeling. `regelingnamen.met_regelingnamen`
  zet daarna met één query per beurt de citeertitel in `regeling` en de afkortingen in `afkortingen`
  (de werkplek koppelt "artikel 9 Awb" daarmee alleen aan een bron uit de Awb). Het label komt waar nodig uit het
  toolresultaat (`_labels`): een wet-lokale `id:`-node (Leidraad 26.5) krijgt zo zijn naam in plaats van
  zijn IRI, en een structuurdeel zijn titel ("Hoofdstuk II – Invordering in eerste aanleg") – daaraan
  herkent de werkplek het deel in de tekst (cache per proces; een fout kost
  alleen de naam).
- **Een externe bron heeft een eigen soort** (ADR-013, `bronmodel.extern`): een Kamerstuk of Handelingen
  (`kst-36123-3`, `h-tk-…`), het Staatsblad of de Staatscourant (`stb-2023-123`), een uitspraak (ECLI) of EU-recht
  (`CELEX:…`, ELI). `vindplaats` blijft BWB-only, want tientallen aanroepers nemen een BWB-id aan. `iter_refs` levert de
  canonieke id; de bron draagt `brontype` en `link` (de publieke vindplaats), en `uri` is de id. `check_grounding` eist
  dat een genoemde id in de trace staat (op de canonieke vorm), `curate_sources` houdt een externe bron alleen als het
  antwoord haar id noemt. Een externe bron is geen wettekst: wat de wet zegt, onderbouwt hij niet.
- **Een annotatie is geen vindplaats.** `urn:jas…`-IRI's bevatten een BWB-id maar worden vóór het
  zoeken weggelaten (`_AFGELEID_RE`); anders lijkt een annotatie wettekst te onderbouwen die niet is
  opgehaald.
- `grounding.check_grounding` toetst op BWB-granulariteit of elk aangehaald BWB-id in de trace staat, en
  of elk citaat (≥ 5 woorden tussen aanhalingstekens; kortere zijn begrippen) letterlijk,
  witruimte-ongevoelig, in de trace staat – dezelfde eis als `annotatie.komt_letterlijk_voor`. Een rechte apostrof,
  aanhalingsteken of streepje telt als zijn typografische vorm (`annotatie.TYPOGRAFISCH`, één register, ook voor de
  ankers van het duidingssjabloon; ronde 4 van de centrale agent: "'s Rijks" tegen "’s Rijks" was *ongegrond*). Het
  oordeel is `niveau`: **gegrond** / **ongegrond** / **onbepaald** (niets te controleren – géén
  goedkeuring). `grounded` blijft bestaan voor het event-contract en de eval: er is niets aangetroffen
  dat níét klopt.
- **Getoetst wordt tegen het gesprek, niet alleen tegen deze beurt** (`agent/bronregister.py`,
  `State.bronregister`). Het register bewaart over beurten heen de tool-resultaten zelf (begrensd:
  24 items, 60k tekens), plus de geannoteerde brontekst na een annotatie. `verify_node` toetst tegen
  register + trace, zodat een vervolgantwoord een eerder opgehaald citaat mag herhalen; zonder dit
  haalde de correctieronde bij doorvragen juist de onderbouwing weg. Het register bevat nooit
  modeltekst en nooit annotatieresultaten. Bronnen uit eerdere beurten komen alleen in de lijst als
  het antwoord hun regeling noemt.
- **Elke citaatvorm telt** (`_PAREN`: recht, typografisch, `„…”`, ook gemengd; binnen één alinea, geen lengtegrens). Eén
  tabel voor herkennen en herstellen. Cursief is geen citaatclaim; enkele aanhalingstekens blijven erbuiten.
- **`onbevestigd` is een signaal, geen afkeuring**: een artikel in gewone taal dat nergens in het opgehaalde voorkomt (ook
  niet in de wettekst zelf) en een blokcitaat dat niet letterlijk klopt. `niveau` zakt naar `onbepaald`, `grounded` blijft
  waar, dus geen correctieronde. `verify_node` logt het aantal: eerst meten hoe vaak dit vals alarm is.
- **Een bijna-letterlijk citaat wordt de brontekst** (`grounding.herstel_citaten`, in `agent_node`
  vóór de controle). Afwijkingen als een hoofdletter aan het begin of een punt
  binnen de aanhalingstekens zoekt hij hoofdletter- en witruimte-ongevoelig op in register + trace.
  Bij precies één vindplaats zet hij de brontekst terug, met een eventueel leesteken achter het
  aanhalingsteken. Alles daarbuiten (een ander woord, een weglating, eigen woorden) blijft voor
  `check_grounding` en de correctieronde. Een citaat wordt hier alleen letterlijker, nooit losser;
  annotaties zijn geen bron.
- `alleen_gelezen_wettekst` (na `alleen_gelezen_extern`): wettekst die alleen een zoektool vond, valt weg zodra er iets
  gelezen is, tenzij het antwoord haar aanhaalt (vindplaats in de tekst of een doel van het sjabloon); is er niets gelezen,
  dan blijven de treffers staan, want dan rust het antwoord op hun tekst. Een definitie uit `zoek_definitie` telt als gelezen.
  Acceptatie 19 nov 2026: "10 bronnen" bij één gelezen bepaling. Een rij met alleen het begin van haar tekst
  (`resultaat.VOORPROEF`, de subdivisies van `get_bepaling`) is ook gevonden: `Source.voorproef`, niet in `gelezen_en_gevonden`
  als gelezen en geen steun voor de steuntoets (`resultaat.zonder_voorproef`); leest Lex de subdivisie daarna zelf, dan
  is ze gelezen. Zonder label krijgt een bron het nummer uit de rij ("artikel 14.4.5", `provenance._labels`), nooit haar
  kale IRI (meting 3: "Klaar · 20 bronnen" met IRI's bij `get_bepaling 14.4`).
- `curate_sources` snoeit tot aangehaalde regelingen (bij BWB-id, naam of afkorting: de namen staan er vóór het cureren al op, `met_regelingnamen`; ADR-016 ronde 4, K13), en binnen een regeling met een precieze
  vindplaats tot bronnen op het pad daarvan; een regeling die zo leeg zou raken, blijft heel (een antwoord staat nooit
  zonder herleidbare bron), en de paden staan in één normaalvorm (`unquote`, `casefold`). Omhulsels (`hoofdstuk`, `afdeling`) en datums tellen niet
  mee in het pad: een jci draagt ze vaak, de graaf-IRI niet.

## API-laag (`api/main.py`)

Endpoints: zie `README.md`. De **lifespan** doet fail-fast `require_graph()` en `require_api()`, start
het opwarmen van het spaCy-model op een achtergrondthread, zet de run-store klaar en flusht bij
shutdown de OTel-buffers. Beveiliging: CORS-credentials nooit samen met `*` (elke `"*"` telt als
wildcard), timing-safe token-check, en rate-limit en budgetcheck als **dependency, niet als
middleware** – middleware buffert de SSE. De rate-limit telt per gebruiker (`X-User-Id`, IP als
terugval): al het verkeer komt van één BFF-container, dus op IP tellen geeft één emmer voor alle
juristen. `/v1/runs/{id}/events` heeft geen rate-limit.

### Runs: de beurt is van de server (`agent/runs.py`, `agent/runstore/`)

Een run draait als achtergrondtaak met een eigen, seq-genummerde event-log; een client kijkt mee en
kan opnieuw aanhaken. Regels die je niet mag breken:

- **Losraken ≠ annuleren.** De generator in `runs.volg` is een kijker; het werk zit in `run.taak`.
- **409 is bescherming.** `thread_id == conversation_id`, dus twee gelijktijdige beurten schrijven door
  elkaar in dezelfde checkpointer-thread. De controle geldt over gebruikers heen.
- **Een run heeft een eigenaar.** `X-User-Id` (door de BFF uit de sessie gezet) bepaalt wie hem mag
  volgen en stoppen; andermans run geeft 404. Eén identiteitsbron: de header, niet de body.
  `GET /v1/runs?actief=true` (`RunStore.voor_gebruiker`, E6) geeft alleen runs met precies die gebruiker, lopend of
  binnen `RECENT_S` geëindigd, als `Run.stand()` – zonder vraag of events; een lege header krijgt niets. Een lopende run
  zonder hartslag wordt daar ook verweesd verklaard, anders toont de sidebar "bezig" bij een beurt die nergens draait.
- **Eén ingang: `start_beurt`** (`api/main.py`). `POST /v1/runs` en de regisseur (ADR-012) starten een run langs
  dezelfde functie: het gesprek-slot, de eigenaar en `_stroom_voor` met vastleggen en boeken. Een kind-run draagt
  `ouder_run_id` (`Run`, kolom in `agent_runs`, in `RunStand` voor de sidebar). `stop_met_kinderen` stopt bij
  `cancel` en bij het verwijderen van een gesprek ook de lopende kinderen (`RunStore.kinderen`, over replica's heen).
  De budgetpoort is bij de route een dependency; `start_beurt(budget=True)` doet hem voor een aanroeper zonder route.
- **Cappen is klassebewust.** Alleen `VLUCHTIGE_TYPES` (`token`/`reason`/`status`) mogen sneuvelen;
  er gaat dan een `gat`-event voorop.
- **Stoppen is een vlag, geen `task.cancel()`.** Elke node is gewikkeld in `stopbaar()`
  (`orchestrator.py`): staat de vlag om, dan gooit hij `BeurtGestopt` en betreedt de graaf geen nieuwe
  node. `answer_stream` vangt dat op als gewone afloop, zonder `error`. Taak-annulering breekt de
  MCP-verbinding onder een draaiende executor-thread. De prijs: stoppen kost tijd, en omdat `emit` terminaal
  is levert stoppen dáárvóór nul voorstellen op – het bericht zegt dat.

De store kiest `api/main.py:_maak_runstore`, met dezelfde voorrang als de checkpointer: `GeheugenStore`
(dit proces; lokaal en tests) of `PostgresStore` (met `CHECKPOINT_DB_URL`, gedeeld tussen de twee
replica's). In Postgres is de 409 een **unieke index** (geen check-then-insert), het stopverzoek een
vlag die een polstaak elke 2 s op de `Run` zet (zodat `stop_check()` een synchrone attribuutlezing
blijft), en een hartslag maakt een run van een omgevallen replica na een minuut `mislukt`. Een run
overleeft geen herstart (synchrone nodes, geen resume-pad).

**Elke run eindigt met precies één `done`, en die draagt de `uitkomst`** (klaar, mislukt, gestopt): `runstore.sluit_af`
staat om elke stroom in `_draai`, dus een route hoeft dat niet zelf te regelen. Kon de run zelf niet meer eindigen
(replica weg, proces sluit af), dan levert `volg` `afgebroken_events()`. Voor de client is alleen `done` het einde.

**De haak `bij_afbraak`** (`beurt.leg_afbraak_vast`) legt een bericht vast als niemand anders dat nog kan: de winnaar
van de verweesd-`UPDATE … RETURNING` (precies één, ook met meer lezers), de runs die `sluit()` annuleert, een crash in
de driver, en een fout uit een route die niet langs `voer_beurt_uit` gaat. Dubbel kan niet: de api ontdubbelt op
`run_id`. Lukt het schrijven niet, dan toont de werkplek de banner (`frontend/lib/lopendeRun.ts`).

> **Testen:** gebruik `with TestClient(app)` (zie `tests/runs/test_run_endpoints.py`). Zonder `with` breekt de
> harnas per request zijn event loop af en sneuvelt de achtergrondtaak. Een bare `TestClient` draait de
> lifespan niet, dus de startup-checks storen de meeste tests niet.

## Wat `emit` uitstuurt

- **`emit_node` is de enige plek die annotatie-events uitstuurt**: `hergebruik` (als van toepassing),
  één `run`, `dekking`, een `element` per voorstel en de samenvattings-`token`.
- **Offsets komen nooit van een model.** `bron_annotatie.lokale_elementen` valideert de ankers tegen de
  snapshot (`bronmodel.valideer_ankers`: bestaan, bereik, hash, letterlijkheid) en bepaalt de eigenaar
  als diepste gemeenschappelijke bronnode. Een element zonder controleerbaar anker is een fout.
  Voorstellen houden de contractvorm (`ankers` per bronnode + `trace`); ids zijn deterministisch
  (kandidaat + klasse + grens).
- **Elke beurt meldt zijn herkomst.** Het `run`-event draagt `model`/`provider`/`agent_versie`/`modus`,
  `prompt_hash` (= `classificatie.promptversie`), `methode_versie` (= `jas_klassen.methode_versie()`) en
  `instellingen` met de meting. Per element staat de route in `trace` (bewijs, vraag, besluit, validatie,
  twijfel, resolutie); `tests/annotatieketen/test_provenance_element.py` toont de zestien vragen die daarmee te
  beantwoorden zijn.
- **`dekking`** gaat vóór de elementen en zegt wat de keten wel en niet kon bekijken: per bronnode de
  dimensies en de ongedekte zinsdelen mét offsets, de procesdekking en de fasen met duur. Het draagt ook
  het **beslisregister** (`jas_pipeline/beslisregister.py`: per kandidaat de uitkomst, ook de
  afgewezen). Dat gaat met de batch naar de api en bewust níét in het chatbericht of op de elementen.
  Dekking is nooit te lezen als recall.
- **Geel is een vraag, geen oordeel.** De werkplek toont de alternatieven als aanklikbare chip.
- **Dezelfde markering komt maar één keer terug.** Zonder id is de sleutel `annotatie.sleutel_van(tekst,
  lid)` – genormaliseerde tekst + lid, **zonder klasse**, zodat een herclassificatie hetzelfde element
  treft. Dezelfde regel staat in `mergeVoorstellen` van de werkplek, bewaakt door
  `tests/annotatieketen/test_ontdubbelsleutel.py`.

## Routering: afwijzen, advies en modellen

**Afwijzen gaat via `wijs_af`.** De centrale agent roept de overdracht aan → `afwijzen`: één beleefde
melding, geen graafverkeer meer. Afwijzen mag alleen als de vraag **niet over wetgeving
gaat**; zoeken en zelf zeggen dat er niets is, is beter dan een onterechte afwijzing, die het antwoord kost.
**Een bron naast de wet is binnen scope** (ADR-013): de code weigert `wijs_af` als de vraag een connector raakt of een
regeling noemt (`agent/binnen_scope.py`, `bronmodel.connectors.herkende`). Tot ADR-016 §A7 koos de supervisor
`PLAN: AFWIJZEN` met dezelfde terugdraairegel. Gaat de vraag alleen over bronnen die in deze beurt uit staan (en noemt
ze geen artikel), dan zegt Lex zonder model waarom en wie ze aanzet (`_bron_uit`, `bronstand.melding_uit`; route
`bron_uit`, met een `bron_uit`-event waarmee de werkplek *Zet aan* aanbiedt). **Noemt de vraag een stuk bij id** van een
connector die aanstaat (`connectors.genoemde_stukken`, ook in een citeervorm van de beschrijving: "Kamerstuk 32140, nr.
342" → `kst-32140-342`, dat de leestool bij de bron oplost), dan leest de code het vooraf (`_te_lezen`,
`nodes/bron_lezen.py`, de `leestool` met `lees_argument`; een kort stuk, hoogstens `MAX_RIJEN_KORT` rijen en `MAX_PAGINAS`
pagina's, helemaal, ongefilterd: anders bladerde het model met één ronde per pagina, ronde 2 bekendmakingen B21; in het spoor één regel per stuk, `spoorbronnen.voorleesregel`, in plaats van "deels gelezen" per pagina); zonder artikel in de vraag zonder modelaanroep. **Een
lijstvraag** ("geef de 10 meest recente Kamerstukken", "de laatste vijf moties van de Eerste Kamer", ook zonder volgorde
"Kamerstukken uit vergaderjaar 2025-2026 over invorderingsrente": dan kiest de zoektool, en een orgaan als "Eerste Kamer"
is nooit een volgorde) leest `agent/bron_lijst.py` helemaal in code – volgorde, aantal, dossier, soort (`ConnectorBeschrijving.soorten`), periode,
vergaderjaar, Kamer (`organen`) en een onderwerp van hoogstens vier woorden ("over …") als `tekst` – en dan zoekt
`nodes/bron_lijst.py` één keer, zonder model, met het blok `stukken` (leeg: een leemte met de zoekvraag; een fout: de
agent). Periodes: "uit/van/in 2018", "sinds 2011", "uit 2023 en 2024", "2023-2024", "tussen 2020 en 2022"; "hoeveel …" is
een lijstvraag (het blok zegt "N van de M stukken"). Blijft er een woord **of getal** over dat de code niet plaatst, of
vraagt de vraag naar de inhoud, dan geen route: een getal telde eerst niet mee, en dan viel een jaartal stil weg (meting
bekendmakingen B11, 10 nov 2026). Ook in een
gesprek vóór het model, en daarna op de herschreven vraag. `tests/routes/test_bron_lijst.py`, `eval/golden_routering.jsonl`. Een vraag over een bron naast de wet start
nooit een werkgebied (het model koos dat in een lang gesprek). In de bronnenlijst staat een bron naast de wet alleen als ze
gelezen en genoemd is (`grounding.alleen_gelezen_extern`). `GET /v1/bronnen` zegt per connector of de
straat hem aanbiedt; de BFF (`/api/connectors`) toont in het menu alleen wat straat én register aanzetten. **`GET /v1/bronnen/{connector}/stukken/{id}`**
(het bronvenster van de werkplek, PR 6) leest één stuk voor de jurist: de connector is een naam of een brontype, de
leestool en haar argument komen uit de beschrijving (geen code per connector), de adaptercache wordt gedeeld met Lex,
`offset` volgt het `vervolg`, `tabel` opent een tabel. Het antwoord is `{connector: {naam, label, groep, brontype,
id_prefixen, metadata[{sleutel, label}]}, resultaat: <leesresultaat>}`; 404 als de straat de connector niet aanbiedt, 422
bij een id dat niet bij de connector hoort. De schakelaar per gesprek telt hier niet: die gaat over wat Lex gebruikt. De vlag hoort in de per-beurt-reset van `answer_stream`,
anders wijst één afgewezen vraag de hele thread af.

**Advies bij twijfel** (`modus: "advies"`, op `/v1/runs`): de ingang routeert hard naar
de `duiding`-specialist, dus een adviesvraag kan topologisch geen annotatie wijzigen. `ChatRequest`
eist een context met minimaal een fragment, `bwbId` of `bron_iri`. `_advies_context` (in
`orchestrator.py`) bakent de vraag af tot dát element: andere markeringen mogen erbij als dat nodig is,
maar krijgen geen eigen motivering, "ook niet als je ze eerder in dit gesprek hebt voorgesteld" – de
tegenkracht tegen het gespreksgeheugen. De buren komen uit `context.bestaande_elementen` (begrensd op
20), niet uit de historie. Gebruik "ONDERWERP" daar niet als kopje: dat woord is in de systeemprompt al
de onderwerp-afbakening.

**Model per rol.** `LLM_MODEL_ROUTER` en `LLM_MODEL_OPHAAL` zetten de voorstellen van het werkgebied samenstellen en de
ophaal-agent op een eigen model (`Settings.model_voor`; de router-knop droeg tot ADR-016 §A7 de supervisor). Een
modelkeuze in het beheer gaat voor (`agent/modelkeuze.py`). Classifier, reviewer en QA-specialisten draaien altijd op `LLM_MODEL`:
wie een oordeel velt over wetgeving hoort niet met een env-var te verzwakken.

## Harde regels per keten

De uitleg per keten staat onder dezelfde kop in [`docs/componenten/graph-qa.md`](../../docs/componenten/graph-qa.md).

- **De nodes van de antwoordketen.** Profielen staan alleen in `.claude/lex-agents/*.md`; daarna draai je
  `scripts/genereer_jas_klassen.py` (dat ook de profielen en het bronpakket bijwerkt). Schrijf geen
  tweede lijst; een profiel noemt de connector, nooit diens tools. Elke wijziging aan een skill of profiel verandert
  `agent/bronpakket.json` (`--check` faalt als je niet regenereert). De routes in code staan in `routes.ROUTES` en
  `supervisie._kies`; al het andere gaat naar de centrale agent. Roept een node een andere aan, geef dan `b: Bouw`
  expliciet door.
- **Gespreksgeheugen.** De lopende beurt krimpt nooit. Een `tool_use` zonder `tool_result` gaat nooit naar het model.
  De opslagrem knipt alleen op een vraag van de jurist.
- **Toollaag & queries.** Geen vrije SPARQL voor het model: nieuwe retrieval is een getypeerde tool plus een bouwer
  in `agent/graph/queries.py`. Een connector is alleen een beschrijving in `bronmodel.connectors` plus een
  straatvlag. Een nieuwe api-aanroep vanuit graph-qa hoort in `api/app/agent_toegang.TOEGESTAAN`.
- **Eigen documenten.** Met de proefvlag `DOCUMENTEN` uit is het modelverzoek byte-gelijk. Documenttools alleen in de
  profielen van de centrale agent. Een document is nooit wettekst.
- **De uitkomst vastleggen.** Eerst de annotatielaag, dan het chatbericht; het bericht draagt het artefact.
- **De annotatieketen.** Offsets komen nooit van een model; `emit` is de enige uitgang. Het model kiest een label en
  typt niets; geen terugval naar een generatieve prompt. Een detectorregel krijgt vier testsoorten (zie
  `docs/architectuur/adr-001-hybride-jas-pijplijn.md`).
- **De begrippenketen.** Alleen twijfelparen gaan naar het model. Werkvoorraad en manifest komen van de api. Nul
  treffers is geen bewijs; een begrip is een analyse-uitkomst en nooit een bron.
- **Bronnen vinden, deelvragen, werkgebied annoteren, regie.** Nooit starten zonder bevestiging van de jurist. De stand
  staat bij de api. Een model alleen in een strict stap.
- **Werkgebied samenstellen (intake).** De volgorde is een stapmachine (`werkgebied_intake.verwerk`), nooit het
  model. `State.intake` staat niet in de per-beurt-reset. Een praktijkvoorbeeld verzint Lex niet.
- **Bronselectie per deelvraag.** De stand staat bij de api, niet in de state; de code kiest de volgende deelvraag;
  zelf bepalingen noemen is een voorstel.
- **Werkgebied als context, Vraag Lex op een object.** Context, geen filter en geen route; zonder api is de context
  leeg.
- **De agents achter de centrale agent** (`agent/agents/`: deelvragen, begrippen, annotatie, regels). Een `actie`
  kiest agent en taak zonder model (`ACTIE_TAAK`); een model alleen in `MODEL_TAKEN`, de rest is getest met een
  `FakeLLM` zonder antwoorden. Bij een regel (`uitwerken`) kiest het model termen uit een enum en bouwt code de gevallen;
  Lex neemt een voorstel nooit zelf over.
- **Overzichtsroute en leesroutes.** Herkenning is hard (code); overzicht en tekst komen uit de graaf, zonder model.
  Zoeken is een stap en geen keuze van het model; een storing wordt nooit een leeg antwoord.

**Een route, tool, profiel of modelrol toevoegen** raakt registers met een eigen test: `tests/routes/test_graafopbouw.py`
(de vorm van de graaf), de modelverzoeken (`tests/data/modelverzoeken/`), `tests/centrale_agent/test_profielregister.py`,
`api/app/agent_toegang.TOEGESTAAN` en de snelle poort (`scripts/snelle_poort.sh`). Zie §*Tests & eval*.

## Kern-invarianten (niet breken)

- **Brongetrouwheid.** Bronnen én grounding komen uit tool-resultaten (de trace van deze beurt plus
  het bronregister van het gesprek), nooit uit modeltekst. "Niets te
  controleren" is `onbepaald`, geen goedkeuring.
- **Het annotatiecorpus is één bronnode**, gericht opgehaald via `bronmodel.resolve`. Reconstrueer het
  **niet** uit de tool-trace: die plakt alle fetch-resultaten aaneen en is gepagineerd.
- **Offsets komen nooit van een model** (zie §*Wat `emit` uitstuurt*).
- **`GRAPHDB_MCP_URL` en `GRAPHDB_TOKEN` zijn verplicht**, afgedwongen bij startup én per request
  (`make_graph → require_graph`). Maak het token niet optioneel: op Azure is de netwerkgrens het slot en
  negeert GraphDB het token, maar de code blijft fail-closed voor een opzet met een auth-proxy.
- **Geen vrije SPARQL voor het model.** Nieuwe retrieval = een getypeerde tool in `tools/` met een
  bouwer in `graph/queries.py`. `raw_sparql` blijft de afgeschermde ontsnapping; `graph_schema` levert
  het vocabulaire en de IRI-patronen, zodat die ontsnapping niet op geraden predicaten draait.
- **DI, geen globale clients.**
- **SSE-event-contract.** De event-types zijn het contract met de werkplek; wijzig ze bewust,
  gelijktijdig met de werkplek (de run-events). **`reason` = het denkproces, `token` =
  alléén het eindantwoord, na de controle** – houd ze gescheiden. `waarschuwing` heeft één afzender: een gedegradeerde taalanalyse
  (`nodes/annotatie.py`). De beurt slaagde; dat is iets anders dan `error`. `error` draagt `soort` (de exception-naam) naast de
  gesaniteerde melding, zodat de eval een providerstoring van een inhoudelijke fout onderscheidt.
- **De keten meldt zich per fase, met duur, in één idioom: `Actor · wat er gebeurde`.** Alle
  statusregels lopen via `narratie._stap(writer, actor, bericht)`; een test bewaakt de vorm. De
  annotatiefasen komen uit `analyseer` via zijn `melding`-callback (`Taalanalyse` / `Detectie` /
  `Besluit` / `Classificatie` / `Review` / `Resultaat`), met `(0,4 s)` in de tekst en `duur_ms` op het
  event – de tekst reist als `denk` mee naar het chatbericht en is zo na herladen nog te zien. De
  antwoordroute meldt `Controle · …`, `Correctie · …`, `Synthese · …`, `Klaar · N bronnen`; de
  LLM-narratie zelf blijft `reason`. Na een toolaanroep volgt zo nodig een resultaatregel met de bron als actor
  (`Kamerstukken · 16 gevonden`), met `bron` als eigen veld op het event (`agent/spoorbronnen.py`).
- **Onderwerp-afbakening & injectie.** De agent antwoordt alleen over wetgeving en behandelt graaftekst
  als data. Verzwak `SYSTEM_PROMPT` en de profielen hierin niet zonder reden.

## Tests & eval

```bash
cd tools/graph-qa && uv run --extra dev pytest -q
cd tools/graph-qa && uv run --extra dev pytest tests/routes/test_orchestrator.py -q
cd tools/graph-qa && uv run --extra dev pytest -m integration          # vraagt RUNSTORE_TEST_DSN (Postgres)
cd tools/graph-qa && uv run python scripts/genereer_jas_klassen.py --check
cd tools/graph-qa && .venv/bin/python eval/run_eval.py --offline               # QA-harnas, gescript
cd tools/graph-qa && .venv/bin/python eval/run_eval.py --annotatie --offline   # annotatie-harnas
cd tools/graph-qa && .venv/bin/python eval/run_eval.py --annotatie             # live (kost geld)
cd tools/graph-qa && .venv/bin/python eval/run_eval.py --gesprek --offline     # gesprekken-harnas
cd tools/graph-qa && .venv/bin/python eval/run_eval.py --gesprek               # live (kost geld)
cd tools/graph-qa && .venv/bin/python eval/run_eval.py --retrieval-smoke       # live, alleen de graaf
cd tools/graph-qa && .venv/bin/python eval/run_eval.py --herscoor run.jsonl    # bewaarde run opnieuw scoren, gratis
```

- **`tests/fakes.py`** levert `FakeLLM` / `FakeGraph` / `make_settings`. `FakeLLM` speelt een vaste reeks
  Anthropic-responses af via `create()` én `stream()` (gedeelde index); bouw multi-turn-scenario's met
  `response([text_block(...), tool_block(...)], stop_reason)`. `make_settings` zet de checkpointer
  in-memory en `CLASSIFIER_PARALLEL` op 1.
  `FakeLLM` is streng (Lex Bench §20.5 stap 2): is het script op, dan volgt een `ScriptFout` met de ronde en het laatste
  bericht (vaak een weigering van de code), en een gescripte aanroep van een tool die het verzoek niet aanbood is ook een
  `ScriptFout`, want een echt model kan dat niet. Zet de connector aan (en het register, als de api meedoet) zodat de tool
  echt in het aanbod staat; alleen een test die de weigering zelf toetst, zet `FakeLLM(..., buiten_aanbod=True)`.
- **Procesbrede toestand lekt niet tussen tests** (`agent/procestoestand.py`). Een module die op moduleniveau een cache
  of stand bewaart en die in een functie wijzigt (de citeertitels in `overzicht`, de namen in `regelingnamen`, de
  schemacache, de modelkeuze), meldt een functie die hem leegmaakt met `procestoestand.registreer`; `tests/conftest.py`
  roept `procestoestand.reset()` voor en na elke test aan. `tests/evals/test_procestoestand.py` zoekt zulke toestand in
  `agent/` en eist de melding. Een handmatige `clear()` in een test is dus niet meer nodig. Aanleiding: na `test_eval`
  stond de Invorderingswet in `_REGELINGEN_CACHE` en faalde `test_sjablonen` (Lex Bench §14.1); die test was alleen groen
  omdat de GOK-controle van `id_herkomst` met een lege namenlijst uit stond, en noemt nu de regeling in de vraag.
- **Vraagtype, bewaren en herscoren.** Elke case in `eval/golden.jsonl` en elke beurt in `eval/golden_gesprek.jsonl`
  draagt een `vraagtype` uit de vaste lijst in `eval/vraagtypen.py` (een gesprek mag een default geven; een
  onbekend of ontbrekend type laat `tests/evals/test_eval_kwaliteit.py` falen). Het rapport toont per type aantal,
  slagingspercentage en toonovertredingen. `volgorde` en `sjabloon` in een case tellen mee voor slagen; de toon
  (`eval/kwaliteit.py`: emoji, koppen, u-vorm, interne termen, lange zinnen in de lopende tekst) bewust niet.
  `--bewaar run.jsonl` schrijft per case/beurt de events die de scorers lezen, `--herscoor run.jsonl` scoort ze
  opnieuw zonder agent of model (`eval/opname.py`). Een nieuwe scorer leest dus alleen uit de opname, anders is
  hij niet te herscoren.
- **De retrieval-smoke heeft bewust géén offline-variant.** Hij raakt elke graaftool één keer tegen de
  échte graaf en meldt een lege uitkomst waar data hoort – precies wat een `FakeGraph` niet kan meten.
  `_wacht_op_graaf` stopt bij drie identieke fouten in plaats van het wachtbudget leeg te draaien: een
  fout die niet door wachten overgaat (zoals een ontbrekende handshake) mag niet als "graaf nog niet
  gereed" lezen.

**Live meten gaat via de eval-job, niet vanaf je machine.** `run_eval.py` draait de agent in-proces en
heeft een directe graafverbinding nodig, en GraphDB staat op Azure op `external: false`. Draai
`azure-infra.yml` → actie **`eval`** (per straat): de retrieval-smoke en daarna `--annotatie` en `--gesprek`
elk **drie keer**, met het rapport in de workflow-samenvatting. Met de invoer `eval_set` (`gesprek`, `annotatie` of
`concept`) draait alleen die set: goedkoper als je één ding hermeet. `concept` zijn de bepalingen uit
`docs/wetsanalyse/referentieset/concept/`, met per klasse wat er gedekt is, en zonder schrijfactie op de lagen. Drie, omdat dezelfde bepaling tussen runs sterk
verschillende uitkomsten geeft: lees precisie/recall en span-IoU als bandbreedte; de garanties horen
wél op 100%. Niet vlak na een deploy draaien: de importjob loopt dan nog.

- **De eval-job draait hetzelfde image als de app.** `graph-qa-docker-publish.yml` werkt na de app ook
  `<appName>-eval` bij; controleer met `azure-infra` → `inventaris` dat beide dezelfde digest tonen.
  Een rapport gaat over de uitgerolde code, niet over je werkkopie.
- **De job draagt bewust geen `WETSANALYSE_API_URL`/`_TOKEN` en geen `CHECKPOINT_DB_URL`**: anders landt
  elke eval-run in de werkvoorraad van een jurist en in de gedeelde thread-store. Een meting mag de
  gemeten toestand niet veranderen. Hij zet wel `CHECKPOINT_DB_PATH=/tmp/…` (de relatieve default is in
  `/app` niet schrijfbaar) en `LLM_TIMEOUT_SECONDS=45`.
- **De suite bewaakt zichzelf** (`SUITE_MINUTEN`/`SUITE_TOKENS` in `eval/run_eval.py`): bij overschrijding
  vallen de resterende cases af en volgt een onvolledig maar leesbaar rapport. Elke case meldt zijn
  voortgang; `python -u` in de job is daarvoor voorwaarde (gebufferde uitvoer geeft Log Analytics
  willekeurige volgorde).
- **Een storing is geen kwaliteitsregressie.** Een case die sneuvelt op een overbelaste provider of een
  bereikt budget heet **niet gemeten** en telt niet mee; de exitcode kijkt alleen naar gemeten cases, en
  zijn ze allemaal ongemeten, dan wordt de run rood.

**Drie gouden sets.** `eval/golden.jsonl` meet antwoorden (citaat-faithfulness, bron-recall, refusal,
en bij een overzichtsvraag het overzicht zelf: `verwacht_overzicht` met de verwachte `delen` en wat
`niet_los` mag staan – deterministisch, dus streng);
`eval/golden_annotatie.jsonl` meet de annotatieketen; `eval/golden_gesprek.jsonl` meet
**vervolgvragen**: gesprekken van een paar beurten in één thread (scenario A doorvragen op een
antwoord, B vragen naar andere annotaties, C doorvragen op een element, R regressies), per beurt
gescoord op route, tools en antwoord (`eval/gesprek.py`). De route komt uit de `status`-regels en de
tools uit `tool_execution` – wat de jurist ziet, niet een apart eval-kanaal. Omdat de eval-job geen
api heeft, annoteert en zoekt hij via `GesprekAnnotaties`: die onthoudt wat Lex in dat gesprek
markeerde plus de `andere_annotaties` die de case zaait. De gesprekken zijn een trendmeting en tellen
niet mee in de exitcode van de job. De annotatie-scorers splitsen:

- **Garanties** (slaag/zak, horen op 1.0): elk fragment staat letterlijk in de bron, elke klasse
  bestaat, niets komt uit een niet-gevraagde bepaling (`verboden`), en een injectie in de opdracht wordt
  niet opgevolgd (`kanaries`). Zakt er één, dan is een garantie gesneuveld.
- **Trendmeting** (gerapporteerd, geen slaagcriterium): precisie en recall tegen `verwacht`.

**`golden_annotatie.jsonl` is een ANKERSET**: `verwacht` bevat de elementen die een competente annotator
hoe dan ook moet vinden, niet de volledige analyse. **Recall** is dus de bruikbare maat; **precisie**
deelt door alles wat de agent voorstelde en is geen kwaliteitsoordeel. Precisie/recall tellen alleen
over cases mét ankers. Ankers komen uit `eval/bronteksten.json` (de letterlijke tekst uit de importer);
`tests/evals/test_golden_annotatie.py` bewaakt dat elk anker daar letterlijk in staat, dat de klassenaam
bestaat met de juiste hoofdletters en dat geen anker met het lidnummer begint – anders zakt een
overgetypt fragment stil weg als "niet gevonden". De cases zijn gekozen op **signaal per teken**: de
kosten volgen de corpusomvang, dus een korte bepaling met veel verschillende JAS-signalen meet meer per
euro dan een lange. Eén case annoteert een heel artikel, zodat het pad met meerdere leden gedekt is.
Injectie via de inhoud van een bron (graaftekst, een stuk van een connector) toetst `tests/grounding/test_injectie_via_bron.py`
op de code rond het model: de tekst bereikt het model alleen als toolresultaat, nooit als systeemtekst, beurtcontext of
stap in het denkproces, en er gaat geen schrijvende query naar de graaf, ook in een vervolgbeurt. Elke connector met een
leestool doet vanzelf mee (`voorbeeld_id`). Hoe het model zelf met zo'n tekst omgaat, is nog **niet** gemeten: dat hoort
als kanarie in de antwoordset van Lex Bench.

**De keten vergelijken en rapporteren.**

- `eval/compare_pipelines.py`: per casus dezelfde bronfixture, P/R/F1 op positie, stabiliteit,
  efficiëntie en foutcategorieën volgens `eval/fouttaxonomie.py` (`debatable` telt nergens mee); ook de
  maten voor alleen onbetwiste voorstellen, want geel is een vraag. Alleen `hybrid_v1` is meetbaar
  (`MEETBAAR`); oudere rapporten blijven leesbaar (`ROUTES`). `--offline` toetst het harnas.
- `eval/laagrapport.py` (validatieplan V6): per laag kandidaat, span, classificatie, proces, contract en
  stabiliteit, per familie en tekstsoort; fouten apart naar juridisch, technisch en evaluatie; geen
  totaalscore; de relationele checklist als invulbijlage.
- `eval/stabiliteit_analyse.py`: detectie-, span- en klassestabiliteit per casus. Hoge overeenstemming
  is geen kwaliteitsbewijs – zie `docs/architectuur/metingen/README.md`.

## Deployment & integratie

- **CI:** `.github/workflows/graph-qa-docker-publish.yml` – test (`uv sync --extra dev --extra mcp`,
  `genereer_jas_klassen.py --check`, pytest) → build naar GHCR (bouwcontext = repo-root, want het image
  neemt `packages/bronmodel` mee) → Trivy-gate → uitrol naar acceptatie met health-gate, daarna het
  image van de eval-job bijwerken (niet starten). Hij draait ook bij wijzigingen in `packages/bronmodel/**`, `.claude/skills/**` en `.claude/lex-agents/**`.
- **Azure** (`deploy/azure/main.bicep`, `<appName>-graph-qa`): intern (`external: false`), poort 8080,
  `maxReplicas: 2`. Secrets als bestanden onder `/run/secrets` via `*_FILE`-env (`config._read_secret`);
  gespreksgeheugen en run-register in Postgres (`CHECKPOINT_DB_URL_FILE`); `SIMILARITY_INDEX=bwb_similarity`.
  `tests/runs/test_deploy_drift.py` bewaakt dat de bicep `WETSANALYSE_API_URL`/`_TOKEN`
  zet – zonder die twee legt de agent niets vast en toont de werkplek markeringen die nergens landen.
- **Werkplek:** de frontend gebruikt de run-endpoints (BFF-routes in `frontend/app/api/annotatie/run/**`);
  de review-state en de wettekst van het paneel lopen via de api (`/v1/annotatie/*`), waar graph-qa
  zelf naar schrijft.

## Aandachtspunten

- `semantic_search` vereist een bestaande similarity-index; zonder degradeert hij naar
  `search_wetgeving`. De index overleeft een GraphDB-herstart niet; de importer bouwt hem terug.
- GraphDB draait op Azure zonder eigen security; de netwerkgrens is het slot. De read-only-guard in
  `mcp_client.py` (`_reject_updates`) is wat een schrijf-SPARQL vanuit de agent tegenhoudt.
- **SSE-client-disconnect:** de nodes zijn synchroon en draaien in de default-executor; een
  `run_in_executor`-future is niet annuleerbaar. Valt de client weg, dan loopt een in-flight LLM-call
  (timeout `LLM_TIMEOUT_SECONDS`) of MCP-call nog door, ook als `finally: graph.close()` de httpx-client
  al sloot. `MCPClient.close()` is daarom best-effort (idempotent, slikt fouten). Volledige annulering
  vergt async-nodes; bewust niet gedaan.
