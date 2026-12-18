# Werking van graph-qa (Lex)

Hoe elk onderdeel van graph-qa (Lex) werkt: per domein, keten of scherm het ontwerp, de besluiten en waar het in de code
zit. Dit is een **specificatie die met de code meebeweegt**: wie een onderdeel wijzigt, werkt de beschrijving hier bij.

- De **werkinstructie** (lagen, invarianten, harde regels per onderdeel, commando's) staat in [`tools/graph-qa/CLAUDE.md`](../../tools/graph-qa/CLAUDE.md).
- **Draaien, configuratie en endpoints** staan in [`tools/graph-qa/README.md`](../../tools/graph-qa/README.md).

Tot 12 dec 2026 stonden deze secties in `tools/graph-qa/CLAUDE.md`; ze zijn letterlijk verhuisd. Verwijzingen in code en docs naar
"`tools/graph-qa/CLAUDE.md` §…" vind je hier onder dezelfde kop. Bij twijfel is de code leidend.

## De nodes van de antwoordketen

- **`ingang_node`** (ADR-016 §A7) – geen modelaanroep. `supervisie._kies` loopt de routes in code af (`routes.ROUTES`:
  een klik, een bevestiging, een vraagkaart, een meegegeven `doel`, `modus: "advies"`, een leesvraag, een overzicht, een
  bepaling, een lijstvraag, …) en geeft al het andere aan de centrale agent (`_naar_centraal`). In het denkproces staat
  dan één korte regel, "Lex · bekijkt de vraag" (`NAAR_CENTRAAL`), zonder bronnenlijst: welke bronnen Lex gebruikt,
  zeggen de toolstappen (`tests/routes/test_a7_ingang.py`). Een vervolgvraag wordt niet meer herschreven; de overdrachten die een
  route op de herschreven vraag draaien (`toon_overzicht`, `lees_annotaties`, `lees_begrippen`, `toon_stukken`) nemen de
  vraag zelfstandig geformuleerd mee (`zelfstandige_vraag`).
- **De specialisten zijn agentprofielen** (ADR-016 §A2). Een profiel is een bestand `.claude/lex-agents/<naam>.md`:
  frontmatter (`name`, `description`, `tools`, `connectors`, `sjablonen`, `kiesbaar`, `methoderol`) en de instructie
  eronder. `scripts/genereer_agentprofielen.py` bundelt ze in `agent/agentprofielen.py` (`genereer_jas_klassen.py`
  draait hem mee, ook met `--check`); `agent/profielen.py` laadt ze als `Agentprofiel` en toetst ze bij het importeren
  tegen wat er bestaat (`bronmodel.agentprofiel`): een profiel dat een onbekende tool, connector, sjabloon of
  methoderol noemt, laat de dienst niet starten. `specialists.SPECIALISTS` en de kiesbare profielen van een subagent
  (`profielen.KIESBAAR`, `kiesbaar: true`) zijn daarvan afgeleid; schrijf geen tweede lijst. Een profiel
  noemt de connector, nooit diens tools. Wie een profiel wijzigt, verandert het gedrag van Lex: dat vraagt een meting,
  en de hash in `tests/centrale_agent/test_profielregister.py` bewaakt dat het niet ongemerkt gebeurt. Een profiel is configuratie
  die een Python-agent laadt, nooit een agent op zichzelf.
- **Het bronpakket** (`agent/bronpakket.json`, gelezen door `agent/bronpakket.py`; ADR-016 §B1). Per methode-skill de
  hele map en per agentprofiel het bestand, als pad naar tekst, met de hash van `bronmodel.werkplaats.hash_van`: dezelfde
  rekenregel als een versie in het register van de api. De catalogus toont hem als `bronhash` op een methode en een
  agentprofiel. Gegenereerd door `scripts/genereer_bronpakket.py`, dat elk onderdeel door poort 1 van de werkplaats
  haalt; `genereer_jas_klassen.py` draait hem mee. Het staat náást het methodepakket: de vingerafdrukken per rol bewegen
  er niet door. JSON en geen Python, omdat het alleen tekst is. Het wordt pas gelezen als iemand ernaar vraagt.
  **Elke wijziging aan een skill of een profiel, ook in commentaar of een eval, verandert dit bestand**: draai de
  generator, anders faalt `--check`. `tests/methode/test_bronpakket.py`.
- **Elk onderdeel van de catalogus is van één methode, of neutraal** (`Onderdeel.methode`, `catalogus._methode`; plan
  methodes scheiden, S2). Een methode is van zichzelf en een rol van zijn skill; de annotatieketen, de begrippen, het
  werkgebied met de bronselectie en hun tools en sjablonen staan in `catalogus.VAN_WETSANALYSE`; een agentprofiel of agent
  erft van zijn rol en een route van wat ze kiest; de graaftools, de bronconnectors en de controles zijn `neutraal`. Voeg je
  een onderdeel toe dat alleen bij de JAS-annotatie of de begrippen hoort, zet het dan in die tabel:
  `tests/methode/test_catalogus_methode.py` houdt een eigen lijst aan, en eist dat elke annotatieleestool en elke JAS-tool van
  wetsanalyse is.
- **De grenzen tussen methodes** (plan methodes scheiden, S3). Twee regels in `bronmodel`, die graph-qa bij het laden en
  de werkplaats bij poort 1 toepassen: een rol krijgt secties van één methode, behalve `agent`
  (`skill.toets_samen`, `GEDEELDE_ROLLEN`), en een profiel waarvan de rol geen sectie van wetsanalyse draagt, krijgt geen
  annotatieleestool, begrippenleestool of JAS-tool (`agentprofiel.toets` en `toegestane_tools`, met
  `Grenzen.methode_tools` en `rol_methodes` uit `profielen.grenzen()`). `profielen.TOOLS_VAN_WETSANALYSE` is gelijk aan
  de tools die de catalogus van wetsanalyse noemt. `tests/methode/test_methodegrenzen.py`.
- **De melding van het image** (`agent/imagemelding.py`, ADR-016 §B1). Bij het starten zegt graph-qa de api wat er in
  zijn image zit (`PUT /v1/werkplaats/image`): eerst alleen de hash van het bronpakket en de commit (`Settings.revisie`,
  env `LEX_REVISIE`, een build-arg van de publish-workflow), en het hele pakket alleen als de api die hash niet kent.
  De api leidt daaruit af welke versie in de werkplaats actief is. De melding is een achtergrondtaak van de lifespan:
  de dienst is gezond zonder haar, een storing wordt later herhaald (`WACHT_S`) en daarna een waarschuwing, en een 404
  (de werkplaats staat op die omgeving uit) is een gewoon antwoord (`_verstuur(verwacht=)`, geen foutregel). Graph-qa
  zegt alleen wat er in zijn image zit, nooit of een versie actief is, en de logregels dragen geen inhoud.
  `tests/runs/test_imagemelding.py`.
- **Twee meetvelden voor de meetlus** (ADR-016 §A6). Elk `tool_execution`-event draagt `ronde`: de modelronde die om de
  aanroep vroeg (1 = de eerste van de beurt), of 0 als de code hem zelf deed. Twee aanroepen met dezelfde ronde liepen
  naast elkaar. En een sjabloonweigering telt twee keer in `meting.sjabloon`: in `geweigerd` per sjabloon en functie
  (zoals altijd, zodat metingen vergelijkbaar blijven) en in `geweigerd_reden` met de reden erbij. Die reden is
  `Onvulbaar.code`: een naam uit de code, nooit de melding, want die kan tekst uit de vraag of een bron dragen. Geef een
  nieuwe weigering een `code`; zonder telt ze als `overig`. `tests/context/test_meetvelden.py`.
- **De agentvorm (`agent/agentvorm.py`, ADR-016).** Elke agent van de open laag is een `Agent`: een Python-object met
  een profiel. Hij bezit de antwoordketen (`voeg_keten_toe` registreert `agent`, `tools`, `sjabloon`, `verify`,
  `correct` en `finalize`; `build_graph` sluit haar alleen aan) en hij doet de modelaanroep (`Agent.ronde`). Wat hij
  meestuurt, volgt uit zijn profiel: systeemtekst, tools, sjablonen, model en `Rol`. **Zet geen modelstap met een
  lusrol buiten `agentvorm.py`** en bouw geen tweede lus: `tests/centrale_agent/test_agentvorm.py` maakt dat rood. De ronde zet
  `profiel_id` en `profiel_versie` in het meetkader; ze staan op `model_aanroep` en per agent in de contextopbouw.
- **De centrale agent (`CentraleAgent`, het profiel `centraal`; ADR-016 §A1).** Sinds §A7 (15 nov 2026) de enige
  vorm: de vlag `CENTRALE_AGENT` en de supervisor zijn weg. De routes vóór het model staan in `supervisie._kies`; wat daar
  niet uitkomt, gaat naar de antwoordketen met dit profiel (`_naar_centraal`). Het meetveld `agentvorm` bestaat nog, met de
  vaste waarde `centraal`, zodat metingen vergelijkbaar blijven. Zijn eigen tools staan in `agent/overdracht.py`
  (`wijs_af`, `meer_tools`, `taakagent`, `werkgebied`, `annoteer`, `beantwoord_kaart`, `toon_bepaling`, `toon_overzicht`, `lees_annotaties`, `lees_begrippen`, `toon_stukken`; een vraag over een bron naast de wet of een vraag die een regeling noemt, ook buiten de graaf, wijst de code niet af: `agent/binnen_scope.py`, ADR-016 ronde 4, K12): een **overdrachtstool bouwt niets na**, hij zet de state van een bestaande route en stuurt de
  beurt via de node `overdracht` naar de node die er al is. **`taakagent` en `werkgebied`** (A2-3a; meetronde S6: "stel
  deelvragen voor" werd vrije tekst) gaan naar de routes van een klik: `supervisie._agent` voor een
  taak van de deelvragen- of begrippenagent (de taken uit `agents/register.py`; een taak die niet bij de agent hoort,
  weigert de code), en `supervisie.werkgebied_route` voor samenstellen, aanvullen en de bronselectie. Kiest de route zelf
  haar node, dan is `naar` `INGANG` en kiest `_entry_node` binnen `ingangen`. Het
  annoteren komt met `annoteer` (A2-4), het afwijzen met `wijs_af`, en een getypt antwoord op een open vraagkaart met
  `beantwoord_kaart`; elk van die routes is door de hele graaf getoetst (`tests/routes/test_a7_ingang.py` noemt waar).
  **Het bepalingssjabloon heeft de centrale agent niet** (A2-3b; S6,
  golden_duiding: "wat betekent lid X" kreeg het bepalingssjabloon, 12/18 tegen 17/18): de tekst van een bepaling toont
  `toon_bepaling`, met de workflow van de route vóór het model (`_bepaling` → `bepaling_lezen`). Een uitlegvraag of een
  vraag over een stuk naast de wet weigert de code met dezelfde regel als vóór het model
  (`bepaling_workflow.is_uitlegvraag`), het BWB-id gaat langs `id_herkomst`, en de terugval bij een mislukte ophaal is
  dezelfde centrale agent. **De routes op de zelfstandige vraag** (A2-3c): de centrale agent herschrijft een vervolgvraag
  niet. `toon_overzicht`, `lees_annotaties` en `lees_begrippen` nemen de vraag zelfstandig geformuleerd mee
  (`vraag`), en de code draait daarop alleen de regel van die route uit `supervisie.NA_HERSCHRIJVEN` (begrippen,
  annotaties, overzicht, bepaling, buiten de graaf, dekking, lijst; `na_herschrijven`); past hij niet, dan weigert de
  code. De vraag wordt `zelfstandige_vraag`, en valt de route terug op een specialist, dan is dat de centrale agent.
  `toon_stukken` (A2-3c-2) draait de regel `lijst`, en weigert een vrij zoekfilter (tekst, titel, titel van een dossier) met een woord dat niet in de vraag, het gesprek of de toolresultaten staat (`verzonnen_zoekwoorden`, voor elke connector; acceptatie 3 dec 2026: "de 10 recente kamerstukken" werd "… over invordering belastingen"). "Recent(e)" is in de herkenning een volgorde (`bron_lijst._NIEUWSTE`); een bron die deze beurt alleen buiten de bronkeuze viel (`niet_nodig`) gaat daarvoor weer mee (`bronkeuze.heropend`, daarna `_bronkeuze` met `van_route`), en een bron die uit staat geeft de melding van de route (`_bron_uit`, het event voor *Zet aan*). Bouw voor een nieuwe overdracht geen tweede implementatie van
  de route. `tests/centrale_agent/test_centrale_agent.py` legt de overdrachten en de afwijzing vast.
  **De kernset** (A2-2b): `centraal` heeft tien graaftools, gekozen op gebruik (sinds KR10 herzien, 4 dec 2026, `omgeving` in de plaats van `get_context` en `follow_verwijzingen`); elk schema staat in het voorvoegsel van
  elke ronde, dus een tool erbij kost in elke beurt. De andere twaalf staan in `centraal_breed`, dezelfde agent met
  dezelfde instructie plus de aanwijzingen voor die tools. De overdracht `meer_tools` zet `state["specialist"]` op het
  brede profiel en stuurt de beurt terug naar de agentnode: dezelfde beurt, een ander voorvoegsel. Een tool buiten het
  profiel voert `tools_node` voor de centrale agent niet uit (`CentraleAgent.mag`, resultaat `tool_buiten_profiel`); een
  gewone specialist (als subagent) wordt daar niet op getoetst: zijn profiel begrenst de toolschema's al. Zet je een tool in de
  kernset of eruit, pas dan beide profielen aan en de beschrijving van `meer_tools`: `test_centrale_agent.py` toetst dat
  de kernset en de rest samen de graaftools zijn, dat geen instructie een tool noemt die het profiel niet heeft, en
  dat de beschrijving elke tool achter de overdracht noemt. **Een meetvlag (X5d)**: `ChatRequest.tools_laden="verwijzing"` stuurt de tools van
  `centraal_breed` uitgesteld mee (`defer_loading`, buiten het voorvoegsel), en `meer_tools` laadt ze dan met
  `tool_reference`-blokken en de aanwijzingen MEER TOOLS als tekst in zijn toolresultaat, zonder profielwissel
  (`overdracht.uitgestelde_tools`, `geladen_tools`; een geladen tool mag in `tools_node`). Alleen om beide vormen op
  dezelfde code te meten; de werkplek stuurt hem niet. `verzoekopbouw` telt alleen de geladen tools en noemt
  `tools_uitgesteld` apart. `tests/centrale_agent/test_tools_laden.py`. De eigen tools van de agent hebben een eigen categorie in
  de contextopbouw (`contextdelen.AGENTTOOLS`, met een label in `frontend/lib/contextdelen.ts`).
- **Rang en peildatum (ADR-020, F4 en X4c).** Elke vindplaats in een sjabloon draagt alleen de beweringsoort van haar
  rang (`sjablonen/rangtoets.py`, code `rang_draagt_niet`, ná `document_in_bron`; een uitspraak of standpunt in de
  onderbouwing, afgeleid werk in een blok). De peildatum van de beurt (`agent/peildatum.py`: die de getypte vraag noemt,
  anders die van het werkgebied) zet `execute_tool` op elke tool met een argument `peildatum`, en een graaftool labelt tekst die
  toen niet gold (`label`, byte-gelijk zonder afwijking); `finalize_node` zet er een leemte onder (`met_leemte`). De
  documentpoort krijgt dezelfde peildatum (de kennisbank, F6). Review dec 2026 (GT3–GT5): "op/per <datum>" bij een
  gebeurtenis in dezelfde zin ("oordeelde de Hoge Raad op 12 mei 2021") is geen peildatum, tenzij er een tijdswoord
  vóór staat ("gold op", "luidde op", "peildatum"); een datum uit de door een model herschreven `zelfstandige_vraag`
  telt alleen als de gebruiker hem zelf typte (in deze vraag of eerder); en noemt de vraag een ander moment dan het
  werkgebied ("in 2015"), dan vult het werkgebied niet aan en blijft de peildatum van het model staan
  (`noemt_ander_moment`). `BRONSOORTEN` en de omhulsels komen uit
  `bronmodel.rang.rangtekst`/`rangzin` (F5): een wijziging daar is een wijziging van de prompt.
- **De ankerstap (plan kennis-retrieval X2a, `agent/anker.py`; besluit KR5).** Na de routes in code en vóór de eerste
  modelronde van de centrale agent herkent `supervisie._ankers` wat de vraag letterlijk noemt: bepalingen en regelingen
  (`bronmodel.wetsverwijzingen`, met de namen uit de graaf en de toestand uit `wetsverwijzingen.toestand`, dezelfde regel
  als de api voor een document; een regeling buiten de graaf neemt wat `buiten_graaf.genoemd` al opzocht, via `vorm`),
  een stuk bij zijn id (`bronmodel.extern`, met de stand van zijn connector), een begrip uit de projectie van het
  werkgebied (naam of alternatieve term, op woordgrens; de graaf filtert al op termen die in de vraag staan, met een
  vaste volgorde en een logregel `begrippen begrensd` bij de grens, review dec 2026, GT11) en een bijlage bij titel of bestandsnaam. Een kale "artikel 4"
  zonder regeling is geen anker. Een regeling als geheel valt weg naast een bepaling uit die regeling, ook bij een
  wet-lokale `:id:`-IRI (GT13). **Omschrijft de vraag een bepaling in een genoemde regeling** ("het artikel over herziening in de Awir",
  "het boeteartikel in de AWR"; een afkorting telt dan op de vaste plek erna), dan zoekt `anker.kandidaten` binnen dat
  BWB-id op opschrift en tekst (`queries.bepalingen_in_regeling`, de som per artikel, eerst alle woorden, dan één) en zet de
  eerste `MAX_KANDIDATEN` onder de kop KANDIDATEN (zoektreffers, Lex kiest); zonder kandidaten is het blok byte-gelijk.
  Meting `docs/architectuur/metingen/anker-kandidaten-2026-12-04/`, `eval/anker_kandidaten.py`. De ankers (`State.ankers`, per beurt) gaan als blok ANKER met id, label en toestand in de
  beurtcontext (`_variabele_context`, ná de historie, ADR-015); de aanwijzing "begin hier" staat in de kop van dat blok,
  niet in het profiel, dus het voorvoegsel blijft byte-gelijk. Geen model; een storing kost alleen dat deel. Achter de
  proefvlag `ANKERSTAP` (alleen acceptatie, guard in `poort.yml`) en de meetvlag `ChatRequest.ankerstap`
  (`straat`/`aan`/`uit`, voor één beurt); uit of zonder anker is het verzoek byte-gelijk. Logregel `anker` (aantal en
  soorten, geen inhoud). Een anker met een BWB-id draagt de argumenten van de tools (`Anker.argumenten`: `bwb_id`,
  `artikel`, `lid`), want de tools vragen geen IRI: met alleen de IRI zocht Lex het BWB-id nog op met `list_regelingen`
  (eindmeting spoor X: BK-07, BK-10, BK-19). **Bij een geankerde bepaling staat het beleid erbij** (hermeting spoor X,
  BK-05: "de Leidraad kan apart worden opgezocht"): `anker.beleid` zet de gepubliceerde beleidsregels die naar de bepaling
  verwijzen in een eigen groep (BELEID BIJ HET ANKER) met de leestool en haar argumenten (`omgeving.lezen_van`), en
  `omgeving` zet de soort `beleidsregels` bovenaan, elke rij met `lezen`. Schrijft het antwoord dat een bron apart, later
  of zelf op te zoeken is terwijl de beurt haar leesaanroep al had en haar niet las, dan is dat een bewering `uitgesteld:`
  voor de correctieronde (`agent/uitstel.py`, in `verify_node`; niet na een rapport of bij een overzicht); één regel, geen
  promptregel. De zin moet de bron noemen (regeling of nummer); een zin over "beleid" in het algemeen raakt alleen een
  bron uit het beleid (`Klaar.beleid`: het anker-beleid en de rijen beleidsregels van `omgeving`), en een bron zonder
  regeling of nummer telt alleen als gelezen op haar id (review dec 2026, GK5/GK6). `tests/centrale_agent/test_ankerstap.py`, `tests/grounding/test_uitstel.py`.
- **Eén subagent (ADR-016 §A3, `agent/subagent.py`).** De overdracht `subagent` (een profiel uit `profielen.KIESBAAR` en
  de opdracht in vaste velden, `SubagentOpdracht`, strict) start een kindgesprek en wacht erop, in dezelfde beurt:
  - een delegatie van soort `subagent` bij de api (`/v1/delegaties`, ook in een los gesprek; 409 = er loopt al werk van
    de gebruiker, en het model krijgt dat als weigering), een hartslag, en een kindgesprek met `ouder_id`, `delegatie_id`
    en `profiel`;
  - een gewone run langs `api.main.start_beurt` (`Kinderen`, met `ouder_run_id` en de budgetpoort). `POST /v1/runs` neemt
    `profiel` en `opdracht` niet aan (422 `subagent_intern`). Het kind begint schoon: de opdracht is zijn eerste bericht
    (categorie `opdracht` in de contextopbouw), met het werkgebied en de bronnen van de beurt, zonder de historie;
  - in het kind kiest `_kies` zonder model het profiel (`state["opdracht"]`), en `agent_van` maakt er een `Subagent` van:
    het profiel van een kiesbare specialist met **één uitgang, het sjabloon `rapport`** (`sjablonen/rapport.py`: status
    `klaar` of `niet_gelukt`, gedaan, bevindingen met de passages van `duiding`, open). Geen eigen tools: één laag. Geen
    profiel mag `rapport` noemen (`profielen.grenzen`);
  - na afloop zet `answer_stream` het rapport en de `source_trace` in `Run.resultaat` (alleen in het proces). De ouder geeft
    het rapport als toolresultaat met een kop van de code en onschadelijk gemaakt (`als_toolresultaat`), en zet de
    toolresultaten van het kind in zijn eigen `source_trace`: `verify` toetst de samenvatting ertegen en ze komen in het
    bronregister. Zonder rapport krijgt de ouder een reden uit code, nooit vrije modeltekst;
  - stoppen van de beurt stopt het kind (`_stopwacht`); de events zijn `regie`/`regie_taak` met `soort: subagent` en het
    profiel. Eén subagent per beurt (A3); meer tegelijk komt met A5.
  - **een vraag naar boven** (A4) is een rapport met `status: vraag` en `vragen` (hoogstens drie, elk met hoogstens vier
    opties; `rapport.vragen_van`). De delegatie gaat op `wacht`; per kind staan de vragen en de antwoorden tot nu toe in
    `uitkomst.kinderen` (`subagent.eindstand`, `eerste_vraag`). De vraag gaat altijd naar
    de jurist: de centrale agent beantwoordt haar niet zelf (een tool daarvoor kostte elke ronde ruimte in het voorvoegsel,
    en de meting toonde geen geval waarin hij het kon). `finalize_node` sluit de beurt af met de eerste vraag als vraagkaart (`subagent.vraagkaart`, `modus: subagent`,
    `intake_id` `sa-<delegatie>`). Een klik gaat zonder model naar de node `subagent_vervolg`
    (`nodes/subagent_vervolg.py`, alleen als de vlag niet `uit` is): het antwoord bij de delegatie, de volgende kaart, en
    na de laatste vraag hervat de code de subagent (`subagent.hervat`: een nieuwe beurt in hetzelfde deelgesprek, met de
    antwoorden als eerste bericht); daarna schrijft de centrale agent de bundel met het rapport in de
    context van de beurt (`State.rapporten`, alleen dan: zonder is het verzoek byte-gelijk);
  - **een deelgesprek onthoudt zijn delegatie** (`State.deelgesprek`, niet per beurt gereset, uit `ChatRequest.delegatie_id`
    dat alleen met een opdracht mag en niet via HTTP). Een beurt van de jurist daar loopt langs de routes in code en dan
    naar het profiel van het deelgesprek, en zet de delegatie op `later_gewijzigd`.
  - **meer subagents** (A5): dezelfde overdracht `subagent` neemt één tot `MAX_SUBAGENTS` opdrachten. Eén start meteen;
    twee of meer starten niets (`overdracht_naar: subagent_plan`). De
    node `subagent_plan` (`nodes/delegatie_plan.py`) bewaart het plan als delegatie die wacht, met een plafond
    (`DELEGATIE_AANDEEL` van wat de gebruiker deze week nog heeft, ook als `budget_aandeel`), en eindigt met de bevestiging
    als vraagkaart (`sa_start`, `subagent.startkaart`). De klik start ze (`subagent.voer_plan_uit`): hoogstens
    `REGIE_PARALLEL` tegelijk, de rest pas als de eerste zijn eerste modelronde begon (de cache), en bij het plafond
    (`verbruik_van`, uit de `meting` van de kinderen) start er niets nieuws. Daarna schrijft de centrale agent de bundel
    met alle rapporten (`bundel_rapporten`), of komt de eerste vraag als kaart;
  - **de regisseur als tool**: de overdracht `regie_plan` (bronnen of annoteren, alleen in een werkgebied) gaat naar de
    node `regie_voorstel`, die alleen in het voorvoegsel staat van een beurt met een werkgebied (`Overdracht.werkgebied`,
    per beurt vast) en het plan uit de stand bij de api maakt met dezelfde tekst en knop als de regie zelf
    (`regisseur.plan_van`, `voorstel`). De centrale agent stelt geen plan per deelvraag zelf op.
  - **de regie langs het scenario** (plan methode-gaten fase 4d, G11; `regie/werkvolgorde.py`): met `uitwerken` (de
    overdracht, de suggestie *Werk dit werkgebied uit*, de actie `regie_uitwerken`) kiest de code de volgende fase:
    eerst de basisformuleringen (3a over het hele werkgebied), dan per stap van het happy scenario de fasen 1 bronnen,
    2 annoteren, 3a begrippen en 3b regels voor de deelvragen die aan die stap hangen (elke deelvraag één keer, bij haar
    eerste stap), dan de varianten en de deelvragen zonder stap; zonder scenario of koppeling per deelvraag. Bronnen en
    annoteren starten runs, begrippen en regels de taakagent (`plan_taakagent`, `kind_verzoek` met een actie uit
    `ACTIE_TAAK`), en die pas als er bij de stap iets geannoteerd is. Naspelen (4) en de open punten (5) wijst de regie
    aan onder *Aan jou*, ze start ze niet. De stand per fase en eenheid staat bij de api (`werkvoortgang`, soort `regie`,
    onderwerp `<fase>:<eenheid>`): `starten` bij de start van een bevestigd plan, `afronden` als alle kinderen klaar zijn;
    een voorstel schrijft niets. Elke stap draagt de revisie die `plan_volgorde` las (`Plan.revisie`, `wv.revisies`): na
    heropenen of een fase die in behandeling bleef, eist de api die (anders 422 en bleef de fase hangen; review dec 2026,
    GK2). Een kind van een taakagent is pas *klaar* als de agent minstens één voorstel deed: de regisseur leest de
    uitkomst van de agent op de run (`run.resultaat["agent_uitkomst"]`, `agent_afloop`), want de run eindigt ook na een
    weigering of storing als klaar. Een fout of weigering is *mislukt*, gedaan zonder voorstel is *leeg* (in de bundel
    "niets opgeleverd"); in beide gevallen rondt de regie de fase niet af en zegt ze het (GK1). Een plan langs de volgorde draagt `fase` en `eenheid` in zijn `plan_id`, en de knop
    `volgorde: true` (de werkplek start dan `regie_uitwerken`). `regie_bronnen` en `regie_annoteren` blijven per
    deelvraag, zodat het nulpunt van de regie-meting vergelijkbaar blijft. `tests/centrale_agent/test_werkvolgorde.py`.
  - **het rapport valt niet om op één passage** (meting 14 nov 2026, S03 en D01): elke passage gaat door de toets van een
    uitleg (`duiding._citaat`); wat niet te tonen is, laat de code weg en noemt ze onder *Niet als citaat getoond*, ook in
    `extern` (`extern.blokken(overgeslagen=)`, met stukken boven `MAX_STUKKEN`). Alleen zonder enige passage weigert de
    code. De controle op genoemde bepalingen zonder passage geldt voor een rapport niet: wat de centrale agent de gebruiker
    zegt, toetst `verify` tegen dezelfde trace;
  - **een eigen rondegrens en een tokenplafond**: een subagent heeft `MAX_RONDES_SUBAGENT` (8) modelrondes
    (`nodes/antwoord.max_rondes`) en `MAX_TOKENS_SUBAGENT` (300k, ruw uit de meter van het kind). Het plafond gaat vooraf
    af: een ronde is de laatste als de ronde erna er naar schatting niet meer in past (`volgende_ronde`: de laatste ronde
    plus haar groei). In de laatste ronde (`laatste_ronde`) zegt de code het, als tekst achter de toolresultaten
    (`met_laatste_ronde`, na de cachepunten: tools en voorvoegsel blijven gelijk, geen `tool_choice`), met de drie statussen.
    Daarna komt er geen modelronde meer (`voorbij_laatste`, `State.laatste_gehad`), ook niet na een geweigerd rapport: de
    code sluit af (`SUBAGENT_AFGESLOTEN`, zonder correctieronde). Meting bundel 114 en 115: geen kind rondde af, en daarna
    deed elk kind 9 aanroepen en eindigde boven het plafond (408k, 369k); `tests/centrale_agent/test_delegatie_afsluiten.py`;
  - **een vraag in de verkeerde vorm weigert het rapport niet** (`rapport.genormaliseerd`, meting bundel 115, D01): een
    `niet_gelukt` met vragen is een `vraag`, een `klaar` met vragen zet ze onder *Open*, een vraagteken erbij, opties en
    vragen begrensd. Alleen een vraag boven `MAX_VRAAG` tekens of `vraag` zonder vraag weigert de code nog;
  - **gelezen is niet gevonden** (`agent/gelezen.py`): gelezen is wat een leestool gaf (bij een connector het `stuk`),
    gevonden wat alleen een zoektool noemde; een verwijzing in een gelezen stuk telt niet. Het rapport uit code en het
    rapport `klaar` krijgen beide lijsten (`subagent.gelezen_tekst`), de kop zegt het, en `verify` toetst een aantal
    gelezen stukken ("de subagent las 16 uitspraken") tegen wat er gelezen is (`beweringen.gelezen_aantallen`). Meting
    bundel 115, D01: 16 "gelezen", waarvan 7 alleen gevonden; `tests/centrale_agent/test_delegatie_na_rapport.py`;
  - **zonder rapport geen duiding**: sloot de code een kind af, dan is zijn uitkomst `afgesloten` (`State.afgesloten`,
    niet `niet_gelukt` en zeker niet `klaar`; het eind-event van de regie telt per uitkomst). Gaf geen kind een rapport,
    dan eindigt de beurt met tekst uit code (`subagent.zonder_rapport`: wat er gelezen is, de labels uit code, en of de
    jurist het kleiner wil maken), zonder modelronde. Na een rapport rust een duiding van een stuk op een passage van dat
    stuk (`State.rapport_steun` uit `subagent.steun_van`, plus de blokken `extern` van het antwoord;
    `gelezen.zonder_steun` in `check_grounding`): een zin of lijstregel met meer dan `MAX_EIGEN_WOORDEN` eigen woorden
    over een stuk zonder passage, of met woorden die de passages niet dragen (`MIN_STEUN`), is een bewering. Het eind-event
    van de taak draagt de inhoud van het rapport (`subagent.rapport_inhoud`: status, gedaan, bevindingen, open, de ids
    waaruit het citeert), de meetsamenvatting `kind_rapporten`. Meting bundel 117, D01: zeven samenvattingen, geen enkele
    klopte, *gegrond*; `tests/grounding/test_d01_zonder_duiding.py`;
  - **een hervat kind zet zijn opdracht voort** (meting bundel 118, D01): de hervatting (`berichten.HERVATTING`, het
    eerste bericht uit `subagent.antwoord_tekst`) is een bericht van de code, geen vraag. De beurt begint bij de opdracht
    (`beurt_start`), dus het venster houdt het eerste deel heel, de opslagrem knipt er niet op en dezelfde aanroep gaat niet
    opnieuw naar de bron (`_al_gedaan`). De eerste ronde zet wat het eerste deel las in de trace (`_eerder_gelezen`,
    `berichten.toolresultaten`): het rapport citeert eruit en de ouder noemt het gelezen. De hervattekst vraagt de
    bevindingen van het eerste rapport mee te nemen, want de jurist ziet alleen het laatste. Een subagent zonder ronde meer
    krijgt geen correctieronde (`voorbij_laatste` in `verify_node` en `route_after_verify`): zijn rapport blijft, en wat de
    controle vond gaat mee (`subagent.controle_tekst`). Een correctie haalt het rapport weg, en sloot de code af, dan is het
    kind `afgesloten`, ook met een rapport ervoor. Het plafond geldt per deel (één meter per beurt). Een regel die over een
    stuk alleen "zie … <ander stuk>" zegt, is een bewering (`gelezen.verwijzing_als_duiding`). `tests/centrale_agent/test_d01_hervatten.py`;
  - **een samenvatting rust per stuk op dat stuk** (meting bundel 119, D01: bij HR:2023:563 "tijdig betalingsonmacht
    gemeld", bij HR:2023:181/184 de bewijslast omgedraaid, beide *gegrond*). Een regel onder een kop die een stuk noemt,
    gaat over dat stuk (`gelezen.per_stuk`, voor `ongelezen_samengevat` en `zonder_steun`): de controle keek eerst alleen
    naar de kop. Een inhoudswoord uit de vraag (`vraag_niet_in_stuk`, ten minste `MIN_VRAAGWOORD` letters, geen
    regelingnaam en geen woord als "artikel") in een duiding van een gelezen stuk dat dat woord niet bevat, is een bewering;
    een zin met een ontkenning niet. De vraag is bij een subagent ook zijn opdracht (`antwoord._vraag`, niet `_bekend`: die
    schreef de centrale agent). Ook het rapport van een subagent rust op zijn eigen passages (`rapport_steun` met een
    opdracht). Wat het kind zelf afbakende met een filter van een connector dat de opdracht of de jurist niet noemde
    (`gelezen.zelf_afgebakend`, uit de `zoekvraag` van het resultaat), zegt de code in het rapport; het eind-event van de
    taak draagt `afbakening` en `gelezen`. Een omgedraaide bewering met de woorden van de passage ziet een toets op woorden
    niet (`tests/grounding/test_d01_samenvatting_per_stuk.py`, `xfail`);
  - **een stuk dat alleen via een ander stuk bekend is, heet zo; de periode van de jurist geldt** (meting bundel 120, D01).
    Het onderwerp van een alinea komt uit de kop met id, of met instantie en eerste datum tegen de labels in de trace
    ("**HR 6 oktober 2023 — …**", `gelezen._uit_kop`), en anders uit de eerste zin met een id. Een regel of kop die zegt
    uit welk gelezen stuk ze komt ("volgens de conclusie in …", `_herkomst`), gaat over dat gelezen stuk. De periode komt
    uit de antwoorden van de jurist (`gekozen_periode`; bij de centrale agent via `Afloop.periode`, nooit uit het dossier);
    een duiding van een stuk van daarbuiten (jaar uit het ECLI) is een bewering (`buiten_periode`), een vermelding niet, en
    het rapport noemt wat er binnen de periode gelezen is (`subagent.periode_tekst`). Een zelf gekozen afbakening staat uit
    code onder het eindantwoord (`antwoord.afbakening_regel`) en op de kindregel van het eind-event. Een hervat deel ziet
    van zijn eerste deel alleen de tekst van stukken die zijn eerste rapport noemt (`berichten.eerste_deel_ingekort`; de
    berichten en de trace blijven heel). Een letter uit een ander schrift in een woord (`vreemd_schrift`) is een spelfout
    voor de correctie; `tests/grounding/test_d01_gelezen_via_ander_stuk.py`;
  - **de controle per stuk** (`stukcontrole.py`): na een rapport van een subagent leest één modelaanroep in `verify` van
    de centrale agent elke zin die een stuk duidt tegen de passages die het rapport eruit citeerde, met per zin `steunt`,
    `spreekt_tegen` of `niet_te_zien`. `spreekt_tegen` is een bewering (correctieronde). Zo valt ook een omgedraaide
    bewering in de woorden van de passage op, die de toetsen op woorden niet zien (bundel 119, HR:2023:181/184). Alleen als
    de goedkopere toetsen niets vonden, begrensd op `MAX_STUKKEN`, `MAX_ZINNEN` en `MAX_PASSAGE`; een fout is geen bewering.
    Kosten met het gewone model: ~5–6k invoertokens bij vier stukken, hoogstens ~10k; `tests/grounding/test_d01_samenvatting_per_stuk.py`.
    **De woordtoets wijst aan, de lezer beslist** (plan centrale agent na A6, PR B; HR:2023:1371 in S01 en F01): een melding
    "die de passages van dat stuk niet dragen" van `zonder_steun` telt niet als reden om de lezer over te slaan
    (`stukcontrole.niet_dragen`). De lezer geeft per stuk zijn oordelen terug (`controleer(oordelen=)`), en zegt hij bij
    elke zin van dat stuk `steunt`, dan vervalt de melding (`vervalt_op_lezer`, logregel `niet dragen weerlegd door de
    lezer`). Een zin zonder oordeel, een fout van de lezer of "zonder passage" laat de melding staan. De gerichte set staat
    in `tests/data/stukcontrole_set.json` (vier tegenspraken, vier juiste samenvattingen, twee verwijzingen, twee keer
    "zegt meer", fictieve ids); `python -m eval.stukcontrole_set` draait haar met het model, alleen met akkoord
    (`tests/grounding/test_b_lezer_beslist.py`);
  - **een samenvatting in een rapport draagt een passage met inhoud** (meting bundel 122, D01): een kopregel (minder dan
    `MIN_WOORDEN_INHOUD` woorden of alleen hoofdletters; een inhoudsindicatie nooit) telt in een rapport en in de steun
    niet als passage (`extern.is_kopregel`, `subagent.passagetekst`). Dragen de aangewezen passages een samenvatting niet,
    dan kiest de code uit dat stuk de alinea's die het best passen (`extern.aanvulling`, hoogstens `MAX_GEKOZEN`), zonder
    extra ronde. Een rapport mag `MAX_STUKKEN_RAPPORT` stukken citeren, en de grens van `MAX_ALINEAS` gaat om de beurt per
    stuk (`_afgekapt`). De duidingtoetsen (`zonder_steun`, `vraag_niet_in_stuk`, `buiten_periode`) lezen alleen wat Lex
    schreef, zonder 'Gedaan' en 'Niet als citaat getoond' (`antwoord._zonder_gedaan`); een zin die zegt dat iets niet
    samengevat is, is geen duiding (`gelezen._WEGGELATEN`), behalve voor `ongelezen_samengevat`;
    `tests/grounding/test_d01_bundel122.py`;
  - **een open vraag van een subagent sluit de beurt**: staat een kind op `vraag`, dan doet `agent_node` geen modelronde
    meer en eindigt de beurt met één zin uit code (`VRAAG_VAN_SUBAGENT`) en de vraagkaart (`finalize_node`). De subagent
    stelt de vragen die de opdracht openlaat in één keer (`SUBAGENT_INSTRUCTIE`, de hervattekst `antwoord_tekst`). Meting
    bundel 116, D01: de centrale agent schreef naast de kaart al samenvattingen van uitspraken die niemand las, en na het
    antwoord vroeg het kind nog iets wat het de eerste keer al kon vragen; `tests/centrale_agent/test_vraag_sluit_beurt.py`;
  - **een samenvatting van een stuk rust op zijn gelezen tekst** (`gelezen.ongelezen_samengevat`, in `check_grounding`):
    een zin of lijstregel die een stuk naast de wet bij id noemt dat niet gelezen is, met meer dan `MAX_EIGEN_WOORDEN`
    woorden die niet uit zijn zoekresultaat komen, is een bewering. Een vermelding (label, datum, titel) niet;
  - **na een subagent leest de centrale agent niet zelf opnieuw** (`antwoord.na_subagent`): `tools_node` weigert elke tool
    uit `TOOLS` (graaf en connectors) met de reden `na_subagent`. Na een rapport (`klaar`, `vraag`) vat hij het samen
    (`NA_RAPPORT`), na `niet_gelukt` of `mislukt` zegt hij wat er gelezen is en wat ontbreekt (`NA_SUBAGENT`). Sjablonen en
    eigen tools blijven, en de kop van het rapport zegt het vooraf. Een bepaling die het rapport noemt zonder citaat
    haalt het sjabloon zelf op, dus een uitzondering is niet nodig. Een subagent die niet startte (409, budget) of gestopt
    werd, valt erbuiten. Meting bundel 114: P01 las 21 keer opnieuw (1,5M); bundel 115: S01 na `klaar` nog 17 keer (376k).
    **De wettekst mag hij nalezen** (E2E Rekeningafspraken, 16 nov 2026, B-3: na een rapport over de wetsgeschiedenis
    schreef de centrale agent wat een lid regelt, uit eigen kennis, en de code weigerde de `get_lid` die hij aankondigde):
    `NALEES_TOOLS` (`get_artikel`, `get_lid`, `get_bepaling`) vallen buiten `na_subagent`, tot `MAX_NALEZEN` (2)
    bepalingen per beurt (`nalezen_over`, `State.nagelezen`; daarboven `NALEZEN_PLAFOND`, reden `nalezen_plafond`). Een
    rapport over stukken naast de wet draagt de tekst van de bepaling niet, en één lid uit de graaf kost weinig; het
    herlezen dat de regel tegenhoudt, waren de stukken van een connector. De kop van het rapport en de weigeringen zeggen
    het (`subagent.NALEZEN_AANWIJZING`). En na een rapport vraagt de correctie om een duiding die het rapport niet draagt
    te **schrappen**, niet te herformuleren (`correct_node`): "haal het op" kon hij niet opvolgen. Bekende grens: een duiding
    van een bepaling die niet gelezen is, ziet geen toets; het nalezen maakt haar alleen mogelijk. `tests/grounding/test_b3_na_subagent.py`;
  - **het model van een subagent** kiest de beheerder: die van het agentprofiel, anders `stap:subagent` (`modelkeuze`;
    zie *De modelkeuzes per agentprofiel en stap*); zonder keuze het gewone model. `Subagent.ronde` zet daarvoor
    `modelrol: subagent` in het kader, en `subagent.kindmodel` geeft hetzelfde model voor het event. De lichte modelklasse
    uit de env (`LLM_MODEL_LICHT`, met zijn eigen terugval) is met ADR-016 §A7 vervallen; een model dat de straat niet
    heeft, valt terug zoals elke modelkeuze (`modelprofiel_terugval`). Het model van het kind staat in `regie_taak`, in de afloop van het kind in het eind-event van de regie (`Afloop.modellen`) en in de meetsamenvatting (`kind_modellen`, uit beide);
  - **routes in code naar delegatie** (meting 14 nov 2026): "vat per uitspraak/stuk/Kamerstuk samen …" met een bron naast
    de wet aan gaat zonder model naar de node `subagent_route` (`nodes/subagent_route.py`, `past`): een subagent
    `algemeen` met de vraag als doel, daarna vat de centrale agent het rapport samen (`State.rapporten`). Een vraag die een
    artikel noemt zonder regeling niet (V01: eerst de vraag welke regeling). Het werk over alle deelvragen ("voor al mijn
    deelvragen … welke bepalingen") herkent `regisseur.opdracht_in` als regie, vóór de graaf. `tests/centrale_agent/test_subagent_route.py`
    en `tests/centrale_agent/test_regisseur.py` toetsen dat geen vraag uit de vragensets er onbedoeld in valt. Na A6 run 2
    (`tests/centrale_agent/test_a6_run2.py`): wat een bron naast de wet zegt "per deelvraag" gaat ook naar één subagent (V03), en de
    centrale agent leest zelf hoogstens `MAX_STUKKEN_CENTRAAL` stukken naast de wet per beurt (`stukken_plafond`, reden
    `stukken_plafond`); "de bronnen bij de deelvraag over X" in een werkgebied zonder zo'n deelvraag is een vraag aan de
    jurist uit code (`supervisie.geen_deelvraag`, `bronselectie.geen_deelvraag_melding`), en de overdracht `werkgebied`
    weigert de bronselectie dan, en ook bij een vraag over een bron naast de wet (V02);
  - **na een rapport verwijst geen weigering naar zelf ophalen** (`sjabloon.na_subagent_weigering`: die aanroep weigert
    `tools_node` dan; A6 run 2, S03/S04: 11 en 9 geweigerde aanroepen), en een tekstantwoord zonder eigen citaat krijgt de
    citaten die het rapport uit de wettekst toonde (`State.rapport_citaten`, `subagent.citaten_van`,
    `antwoord.met_rapportcitaten` in `finalize_node`). De controle per stuk vraagt bij `spreekt_tegen` beide kanten
    letterlijk (`deel` in de zin, `tegen` in de passages), en "zegt meer" is `niet_te_zien` (F01, PHR:2025:435). Na A6
    run 3 (`tests/centrale_agent/test_a6_run3.py`): beide kanten dragen inhoud en niet alleen een verwijzing (`stukcontrole.heeft_inhoud`),
    en een tweede, strengere lezing van alleen de kandidaten met de tekst rond de passage (`stukcontrole.bevestig`,
    `OMGEVING`) telt een tegenspraak pas bij hetzelfde onderwerp én het omgekeerde; een fout bevestigt niets. Een rapport
    `niet_gelukt` is een rapport (`Afloop.rapport`, `met_rapport`): `zonder_rapport`, `na_subagent` en
    `met_rapportcitaten` kijken daarnaar, want `niet_gelukt` is ook de terugval zonder rapport (S04). Een vaste formule
    (de aanhef van een besluit, het procesverloop van een uitspraak, een rij trefwoorden) valt in `extern.blokken` uit een
    reeks als er iets met inhoud overblijft (`extern.is_formule`). Na het eindverslag van A6 (`tests/centrale_agent/test_a6_eind.py`):
    een rapport `klaar` zonder één gelezen stuk van de bron waar de opdracht om vroeg, terwijl het kind er wel vond, wordt
    een aanbod uit code ("Zal ik ze lezen?", `subagent.ongelezen_vraag`, één keer: niet na een hervatting; V03). Een kind
    dat zijn rapport niet afrondde (`niet_gelukt`, `afgesloten`) en op zijn grens stopte terwijl er nog iets open was
    (gevonden en niet gelezen, deels gelezen, of 'Open'; `begrensd` uit `State.laatste_gehad`) krijgt het aanbod "Zal ik
    verder lezen?" (`subagent.begrensd_vraag`, de toelichting ingekort en nooit weggelaten). **Een aanbod uit code houdt
    nooit een eindantwoord tegen** (meting na het plan centrale agent na A6, 16 nov 2026: als vraag hield dit alle vijf
    de delegaties tegen): `Afloop.aanbod`, de uitkomst blijft die van het kind, de delegatie is klaar, de centrale agent
    schrijft het antwoord, en `finalize_node` zet de kaart eronder (`open_aanbod`, `AANBOD_TOELICHTING`). Een kind dat
    `klaar` meldt, krijgt geen aanbod na zijn grens: zijn laatste ronde is bijna altijd ook die van het rapport. Een klik
    op *Nee* hervat niets (`AANBOD_AFGESLAGEN`, het aanbod vervalt); *Ja* hervat het kind, ook bij een delegatie die klaar
    is (`subagent.kan_vervolgen`). Een vraag van het kind zelf blijft een poort (`open_vraag`). Een aanroep die de provider
    weigert, logt `model_aanroep_fout` met de opbouw van het verzoek en het begin van de melding van de provider
    (`llm_stap._log_fout`); `tests/centrale_agent/test_c_begrensd.py`;
    "vóór en na de wijziging" van één artikel zonder te zeggen welke is een vraag aan de jurist zonder model, met de
    laatste wijziging uit `geldigheid` als kandidaat (`agent/welke_wijziging.py`; V04); een antwoord dat alleen een
    regeling noemt, maakt de vorige opdracht met een artikel zonder regeling af (`subagent_route.aangevuld`, F02);
    `later_gewijzigd` staat ook op het kind van het deelgesprek (api: `deelgesprek` in de wijziging, `uitkomst.kinderen`),
    `stand_tekst` zegt het per taak, en een vraag over de deelgesprekken krijgt de stand uit code mee
    (`overdracht.is_standvraag`, F03); een tekstantwoord van de centrale agent met koppen over gelezen bepalingen krijgt per
    kop de zin uit de bron die de alinea draagt (`agent/tekstcitaten.py`, F05). Na de korte meting na A6
    (`tests/centrale_agent/test_a6_f03.py`, `tests/grounding/test_a6_citaten.py`): een kind van de regie krijgt zijn delegatie mee
    (`ChatRequest.delegatie_id` mag ook bij een actie, nooit via HTTP), en doorvragen in zijn deelgesprek markeert haar
    (`supervisie._markeer_doorvraag`); de passages bij een stuk kiest de code per punt van de samenvatting
    (`extern.punten`, `extern.dragende`: de alinea die de meeste ongedekte woorden draagt, een rechtsoverweging zwaarder,
    geen formule of kopregel, hoogstens `MAX_GEKOZEN`), in een rapport (`aanvulling`) en in een antwoord, waar een
    aangewezen alinea zonder dragend woord wijkt (`herkies`, ook in `antwoord_extern`). **De kern per stuk** (plan
    centrale agent na A6, PR A; S01: 4,3k tekens naast het sjabloon gingen verloren, P01: vier arresten in één alinea):
    elke aanwijzing in `antwoord_extern` heeft het veld `kern` (`extern.KERN`, één tot drie zinnen over dat stuk, leeg
    mag). Alleen daar: het subsjabloon zit in elk sjabloon van de centrale agent, aan de grens van de strict schema's. De
    code zet de kern in het blok (`Extern.kern`), en in de tekst onder een kop met het stuk, zodat `per_stuk` en de
    toetsen op een stuk weten waarover hij gaat; `herkies` en het afkappen kiezen de passages op de kern
    (`extern.kern_tekst`), en een aangewezen alinea draagt pas als ze twee verschillende stammen deelt (`tests/sjablonen/test_a6_kern.py`);
  - **het eindantwoord behandelt elk rapport** (meting P01 na #1618: het rapport over de rechtspraak, `klaar` met 13
    gelezen arresten, stond alleen als aantal onder *Twijfel*): `Afloop.stukken` draagt de stukken naast de wet waarover
    het rapport gaat (`subagent.stukken_van_rapport`: wat het citeert en wat het kind las), en `verify_node` maakt van elk
    kind `klaar` waarvan het antwoord buiten twijfel en leemte geen stuk noemt (bij id, label of citeervorm;
    `ontbrekende_rapporten`) een bewering `rapport ontbreekt: …`. `correct_node` vraagt dan het rapport mee te nemen, niet
    te schrappen. Na de correctie geen tweede ronde en geen `onbevestigd`, alleen de logregel `rapport niet behandeld`.
    `extern.MAX_STUKKEN` was in P01 niet de oorzaak (2 van de 4 gebruikt, niets geweigerd); de correctie noemt de grens.
    `tests/centrale_agent/test_bundel_elk_rapport.py`;
  - **na een rapport toont het antwoord elk stuk uit de rapporten** (meting F02 na #1629: zes arresten in het rapport,
    vier in het antwoord): `sjablonen.vul(max_stukken=)` met `subagent.stukkengrens(state)`, het aantal stukken uit de
    rapporten tussen `extern.MAX_STUKKEN` en `MAX_STUKKEN_RAPPORT`, vanuit `sjabloon.vul_aanroep`. De leemte zegt waarom
    iets wegviel (`extern.niet_getoond_tekst`: boven de grens met de labels, de alineagrens, of "klopte niet").
    In een uitspraak (en een rapport) zijn een genummerde kop in de tekst (`extern.is_sectiekop`, het oude schema:
    "1. Beschikkingen, bezwaar en geding voor het Hof") en het procesverloop (`secties`, `is_procesverloop`) geen citaat
    als er per stuk iets met inhoud overblijft (`zonder_procesverloop`); de aanhef vóór de eerste sectie ook niet.
    Gerichte set `tests/data/uitspraak_koppen_set.json`, `tests/grounding/test_f02_fixes.py`;
  - **de grammatica van een verzoek is begrensd**: de API maakt van alle strict schema's samen één grammatica, met
    gedocumenteerde grenzen (20 strict tools, 24 optionele, 16 union-parameters) en een interne grens op de omvang
    ("Schema is too complex for compilation", 400 zonder tokens). De delegatietools (`subagent`,
    `regie_plan`) zijn daarom niet strict (`Overdracht.strict`); de code toetst hun invoer.
    `tests/context/test_strict_grenzen.py` begrenst elk profiel met alle connectors aan op de laatst bewezen omvang (12 strict
    tools, ~9,4k tekens: centraal met een connector op 23eb57bb had er 16 en gaf die 400 bij elke eerste aanroep).
  `tests/centrale_agent/test_subagent.py` legt dit vast, ook een kindbeurt door de echte graaf; `tests/centrale_agent/test_subagent_vragen.py` de
  vragen, het hervatten, de kaart en het deelgesprek; `tests/centrale_agent/test_subagenten.py` het plan, de bevestiging, de
  parallelliteit, het plafond en `regie_plan`.
- **`agent_node`** – vraagt de agent van de beurt op (`agent_van`, uit het profielregister): `SYSTEM_PROMPT` + methode-instructies
  (`agent/methode.py`, uit het gegenereerde `methodepakket.py`) + addendum + plan, met
  de toolschema's van de agent (`Agent.toolschemas`). Tekst stroomt niet mee: pas na de ronde is bekend of het narratie
  is. Een ronde mét tools gaat dan als `reason` naar het denkproces (`narratie.ronde_in_denk`, met `\n\n`
  op een rondegrens). Een ronde zonder tools is een eindantwoord: dat gaat de state in, nooit naar `reason`.
  **Een ronde met een sjabloon is ook het antwoord** (12 nov 2026, acceptatie K17: het hele antwoord stond onderaan het
  denkproces en daarna nog eens in het sjabloon): wat het model naast de sjabloonaanroep schreef, gaat niet naar `reason`
  en niet de historie in, en `sjabloon.tekst_ernaast` telt de tekens (verspilde uitvoertokens). De systeemprompt
  (AFRONDEN MET EEN SJABLOON) vraagt geen tekst naast de aanroep. Procestaal boven een scheidingslijn in een tekstantwoord ("Nu heb ik … Ik kan het antwoord nu opbouwen. ---") gaat naar het denkproces en niet de historie in (`narratie.zonder_aanloop`; nameting #1274, K07); een aanhaling in zo'n kop telt alleen als citaat als de kop buiten de aanhalingen niet in de eerste persoon staat, hermeting spoor X, BK-07). **Het denkproces bouwt één functie op**:
  `narratie.denk_bij` voor het bewaarde bericht, `frontend/lib/denkproces.ts` (`denkBij`) voor wie meekijkt, gelijk
  gehouden door `tests/data/denkproces-vectoren.json`.
- **`tools_node`** – voert elke aanroep uit via `dispatch(...)` en voegt `(tool_naam, resultaat)` toe
  aan de `source_trace`. Dezelfde aanroep (naam + argumenten) gaat in één beurt één keer naar de graaf; een herhaling krijgt
  het bewaarde resultaat met `HERHAALD` (`_al_gedaan`, uit de berichten van de beurt). Elke aanroep houdt zijn resultaat,
  want het model eist er een. Een fout (`resultaat.is_fout`, dezelfde toets als de MCP-server) draagt `is_error` en mag
  één keer opnieuw (`MAX_POGINGEN`): een tijdelijke storing zegt niets over de graaf, een blijvende mag de beurtlimiet niet
  opeten.
- **`sjabloon_node`** – roept het model een sjabloontool aan (`agent/sjablonen/`, ADR-008), dan vult de code het antwoord
  uit de trace (register + deze beurt): blokken in `State.antwoord`, de vaste tekst uit `antwoord_tekst` in `answer`. Niet te
  vullen (`Onvulbaar`) is een `is_error`-resultaat en het model gaat verder; een halve vulling bestaat niet. Naast een
  graaftool vult `tools_node` het sjabloon ná die tool (`sjabloon.vul_aanroep`, alle resultaten in één bericht, telling
  `uitgesteld`), en gaat de beurt daarna meteen naar `verify` (`route_na_tools`); eerst wachtte het sjabloon en schreef het
  model het de volgende ronde opnieuw (~2.000 uitvoertokens). Tekst in plaats van de tool blijft geldig (log `sjabloon gemist`).
  **Wat een vast blok nodig heeft, zoekt de code zelf** (`Sjabloon.vooraf`, `sjabloon._zoek_vooraf`): vóór het vullen voert
  `vul_aanroep` die graaftool-aanroepen uit via `execute_tool` (stap in het denkproces, resultaat in het bronspoor). Zo hangt
  een blok niet af van of het model of zijn profiel de tool kent. `antwoord_begrip` zoekt zo de vastgelegde begrippen bij de
  term (ook generieke, ADR-006) als er in de trace nog niet op die term gezocht is (`search_begrippen` draagt `zoekterm`);
  het profiel `centraal` heeft `search_begrippen` niet, en het blok bleef eerst weg (16 nov 2026).
  Zonder wettelijke definitie toont `antwoord_begrip` de gelezen bepalingen die de term in hun tekst gebruiken, compleet
  gelezen, als blok `wettekst` met vindplaats (`begrip._gebruik`, hoogstens `MAX_GEBRUIK`; acceptatie 19 nov 2026:
  Leidraad 14.4.1 bij "derdenbeslag" stond er niet, de toelichting van het model deed de rest). Geen doel van het antwoord.
  **Na een vondst van een bronconnector is het één schrijfronde** (iteratie wetgeving_live ronde 4: de rol zei "antwoord
  in tekst", de code vroeg daarna alsnog om het sjabloon, ~20–25k tokens per vraag bij alle connectors):
  - met een connector aan staat `AFRONDEN_EXTERN` in het variabele promptdeel: rond af met het sjabloon, ook bij uitleg, telling of
    opbouw, en vul 'stukken' alleen als de vraag om een lijst vraagt;
  - schrijft het model toch tekst, dan komt het herhaalverzoek (`sjabloon_gevraagd`, één keer per beurt, `State.sjabloon_gevraagd`/
    `sjabloon_nu`) alleen bij een opsomming of tabel (`heeft_lijst`; ronde 2, B22: een tabel met zelf afgeleide nummers), en het
    noemt de stukken die die lijst noemt (`genoemde_stukken`), zodat er geen lijst bij komt die niet gevraagd is (I13, I30);
  - tekst zonder lijst is het antwoord, zonder tweede ronde;
  - **een lijst die gevonden stukken noemt, zet de code zelf om** (`lijst_omzetten`, ronde 6; ronde 5 mat dat AFRONDEN_EXTERN
    het model bij een lijstvraag niet van tekst afhoudt: I01, I14 elk een herhaalverzoek, I12 25 paragrafen en twee
    weigeringen, 213k): de stukken die de lijst bij id of label noemt in het blok `stukken` van `antwoord_extern`, de rest
    van de tekst als kort antwoord (`zonder_lijstregels`), zonder modelronde (telling `omgezet`). Meer genoemd dan één blok
    draagt (`MAX_LIJST`, een opbouw): de tekst is het antwoord (`lijst_aangenomen`). Het herhaalverzoek blijft alleen als
    de lijst geen gevonden stuk noemt (een tabel met kale nummers, B03), er naast de lijst geen uitleg staat, of het
    sjabloon niet te vullen is.
  - **welke stukken een lijst noemt** (`genoemde_stukken`, ronde 7): alleen de lijstregels (opsomming of tabelrij, niet de
    lopende tekst: I30 "van artikel 1 tot en met artikel 86"), bij id of label als heel woord, of met het begin van de regel
    (de eerste cel, de tekst na het opsommingsteken, zonder opmaak) gelijk aan de kern van een label: het label vanaf het eerste
    cijfer (`_kern`: "19a", "2010, 176", "34273, nr. 7"), alleen als die kern bij één stuk uit de trace hoort (I14: "**19a**" in een
    tabel). Een lijst zonder stukken na alleen een zoekvraag is tekst (`lijst_aangenomen`); na een gelezen stuk het herhaalverzoek
    (B22). Een korte kale kern ("4", "19a") telt aan het begin van een opsomming alleen als de regel precies dat nummer is of het
    voorvoegsel van het label draagt (`_KAAL`; ronde 7, I30: "**4** nog niet in werking"). Een blokcitaat dat niet letterlijk in het
    opgehaalde staat, wordt gewone tekst (`kanttekening_als_tekst`, I28);
  - **na een tweede weigering in dezelfde beurt** vraagt `vul_aanroep` geen derde poging maar tekst (`TEKST_NU`; ronde 5: I12
    en L-R1 tot negen rondes), behalve als de code bij die weigering iets ophaalde; na een weigering komt geen herhaalverzoek
    meer (`sjabloon_gevraagd`). AFRONDEN_EXTERN zegt: zonder stuk en zonder passage antwoord je in tekst (I30, I13: een lege
    aanroep weigerde `extern.vul`).
  Wat er per beurt met de sjablonen gebeurde, telt `beurtmeting.tel_sjabloon` (`State.sjabloon_telling` → `Verbruiksmeter.sjabloon`
  → het veld `sjabloon` van het `meting`-event): `gevraagd`, `omgezet`, `lijst_aangenomen`, `tekst_zonder_lijst`, `gemist`, `als_tekst`, `uitgesteld`, `tekst_ernaast` (tekens), en per sjabloon `gevuld`
  en `geweigerd` (`<sjabloon>:<redencode>`, de functie die `Onvulbaar` gooide, `nodes/sjabloon.redencode`). Geen inhoud.
  Alleen de sjabloontools zijn `strict`, en ze staan niet in `TOOLS`. Per specialist: `Specialist.sjablonen`.
  `antwoord_duiding` (uitleg): het model wijst per passage de bepaling en de eerste en laatste woorden aan (`van`/`tot`,
  D5), de code neemt de tekst ertussen uit de bron; gezocht wordt met typografische tekens als hun gewone vorm (’ = '),
  een slotzin uit `get_lid` telt onder zijn lid en een jci wordt de iri van de rij. Ze toetst tegen de tekst van de aangewezen bepaling, niet tegen de hele trace, en
  weigert een bepaling die de uitleg noemt zonder passage; kort antwoord, waarom en twijfel gaan als tekst door `verify`. Staat het begin wel in de aangewezen bepaling en het einde een paar rijen verder in dezelfde bepaling (hoogstens `MAX_RIJEN_AFMAKEN` rijen samen, zoals de aanhef en twee onderdelen van een opsomming), dan toont de code een citaat per rij (elk letterlijk, met zijn eigen vindplaats, de rijen ertussen heel); staat het einde buiten de aangewezen bepaling, dan loopt de passage tot het einde van de zin (`_afgemaakt`, logregel `passage afgemaakt`; meting 19 nov 2026: 103 van de 124 weigeringen). Een einde dat nergens in de bron staat, of vóór het begin in dezelfde rij, blijft een weigering. Staan de aangewezen woorden er niet, dan zegt de weigering waar ze wél staan of hoe de aangewezen tekst begint (`duiding._waar_wel`, uit de opgehaalde rijen; ronde 6, I28 en L-R1: twee weigeringen en daarna tekst).
  **Een passage die niet te tonen is, valt weg als er iets anders te tonen is** (meting bundel 114: S03 en D02 twee
  weigeringen en dan een leeg sjabloon, P01 twee op `extern.blokken`): een andere passage of een stuk in `extern`. De code
  zegt het in een `Leemte` uit code (`duiding.niet_getoond_tekst`, `extern.niet_getoond_tekst`: alleen hoeveel, geen
  modeltekst), en de bepaling van een weggelaten passage telt als gelezen als haar tekst in de trace staat
  (`_gelezen_bepaling`). Zonder iets te tonen geldt de weigering zoals altijd. Hetzelfde in `extern` als subsjabloon en
  in `antwoord_extern`; alleen wat getoond is, telt in de uitleg als onderbouwd (`EXTERN_IDS`).
  **Wat de uitleg noemt, is gelezen** (D, besluit gebruiker 7 nov 2026; `duiding._genoemd_is_gelezen`): wijst de opgehaalde
  tekst het genoemde artikel aan zonder zijn tekst (een verwijzing in `get_context`, in precies één regeling,
  `vullen.artikel_in_trace`), dan haalt `sjabloon_node` het op via `execute_tool` (hoogstens `MAX_OPHALEN`), zet het in het
  bronspoor en geeft de tekst bij de weigering mee; het model wijst daarna een passage aan of laat het weg. Uit het geheugen
  van het model haalt de code niets op. Een markering "niet opgehaald" bestaat bewust niet. **Wat al gelezen is, neemt de code zelf
  over** (hermeting spoor X, BK-07: twee weigeringen, daarna tekst met een citaat dat niet letterlijk was, *ongegrond*):
  noemt de uitleg een artikel dat een gelezen bepaling noemt, dan zet de code de zin die het noemt erbij
  (`duiding.uit_gelezen_tekst`; hoogstens `MAX_AANVULLEN`, `waarom` leeg, logregel `passage overgenomen`), alleen als de
  regeling klopt (de uitleg en de zin noemen bij het artikel geen van beide een regeling, of dezelfde: `_regeling_na`) en
  met een `Leemte` dat het artikel zelf niet gelezen is (`overgenomen_tekst`; review dec 2026, GT2). Klopt de regeling niet,
  dan blijft het een weigering met de passage als voorstel (`genoemd_in_tekst`). Is de tekst van
  het artikel zelf gelezen zonder aangewezen passage, dan weigert de code niet, maar plakt ze er ook geen eerste zin bij:
  die is letterlijk, maar draagt de bewering niet. Een `Leemte` zegt dan dat de bewering niet met een citaat gestaafd is
  (`zonder_citaat_tekst`; review graph-qa punt 17). Alleen wat niet gelezen is, blijft een weigering (`genoemd_op_te_halen`,
  `genoemd_onbekend`, `genoemd_live`). Een artikel waar de opgehaalde bepaling naar verwijst en dat de graaf niet heeft (`vullen.verwezen_buiten_graaf`: het label van de importer, "art. 53 (BWBR0001860)", zonder `doelRegeling`), mag de uitleg zonder passage noemen: de verwijzing is wat er over te weten valt (ADR-016 ronde 4, E03: na de weigering zocht het model de Faillissementswet op).
  Citeren kan alleen uit rijen met een iri bij hun tekst, dus niet uit `get_context`.
  `verify_node` toetst de blokken `annotaties`, `begrippen` en `leemte` niet (`NIET_GETOETST`): afgeleide duiding en tekst van de code.
  **Bronnen naast de wet** (`sjablonen/extern.py`, ADR-013): het blok `extern` (brontype, id, label, link, kop uit
  `kop_in_antwoord`, letterlijke passages). Als subsjabloon krijgt elk sjabloon het platte veld `extern: [{id, van_nr,
  tot_nr}]`, en als eigen sjabloon is er `antwoord_extern`, allebei alleen als er een connector aanstaat die de rol bedient
  (`agent_node`); zonder connector zijn de schema's byte-gelijk. De tekst komt uit de rijen van de leestool (contract:
  `stuk: {id, label, link, bron_hash, gewijzigd?}`, rijen `{nr, tekst, kop?}`). De pagina komt uit `tools/stuk_tekst.tekstpagina`, voor elke
  leestool dezelfde: de kop alleen waar hij verandert (`zonder_herhaling` op de pagina; `extern` vult hem aan met `aangevuld`),
  `inhoud` alleen als het stuk zonder niet op één pagina past, en `leesbaar: false` in `stuk` bij een stuk zonder tekst (derde
  meting 10 nov 2026: ECLI:NL:HR:2022:50 paste net niet, en het vervolg kostte een ronde). Past een pagina met het hele
  `stuk` niet naast een lange alinea, dan krijgt die pagina het slanke stuk (`slank_stuk`: zonder lijsten, met `ingekort`),
  ook bij het berekenen van de vervolgpagina's (`_pagina_op`); eindmeting spoor X, BK-19: een standpunt met 3,9k tekens aan
  metadata en een alinea van 5k gaf `ondeelbare_eenheid_te_groot`. Na een weigering vraagt
  `sjabloon_node` het sjabloon opnieuw aan te roepen (`OPNIEUW`); `extern.blokken` noemt dan alle fouten van alle aanwijzingen in één
  weigering, met ontbrekende alinea's als reeksen (`_reeksen`; per fout een weigering kostte per fout een ronde, B16: vijf),
  en een reeks heeft geen grens per aanwijzing meer: de code splitst, en boven `MAX_ALINEAS` (48) per antwoord kapt de code af met een `Leemte` die zegt welke alinea's niet
  geciteerd zijn (Kamerstukken K15: vijf weigeringen van "hoogstens 6", 450k tokens; bekendmakingen ronde 4: een weigering op 48 kostte B21 twee rondes), en het gelezen stuk staat in de bronnenlijst als de vraag het noemt. Een stuk dat alleen in een zoekresultaat stond, is
  voor `check_grounding` geen signaal meer (10 nov 2026: een lijst opvolgende stukken gaf 13 keer "alleen gevonden");
  het zoekresultaat draagt label, soort, datum en titel, en in de bronnenlijst komt het pas als het gelezen is. De prompt
  (BRONNEN IN DEZE BEURT) en de zoektool vragen zo'n lijst in het veld `stukken`. **Een lijst gevonden stukken** is het blok `stukken` (veld
  `stukken: [id]` naast `extern`, in het subsjabloon en in `antwoord_extern`): het model wijst ids uit een zoekresultaat
  aan, `extern.lijsten` neemt label, soort, datum, titel en de rest uit de zoekrijen (of uit het `stuk` van de leestool,
  ook bij `alleen_pdf`), in de volgorde van het resultaat, met de zoekvraag in woorden (`zoekvraag_tekst`, uit
  `ConnectorBeschrijving.filters`) en het totaal (`zoekvraag_tekst`: per soort metadataveld een eigen vorm – "van de Eerste Kamer", een periode voluit
  – en de volgorde als eigen zin). Het blok staat in `NIET_GETOETST`: gevonden is daar geen signaal. Het
  blok `extern` draagt `datum` en `soort_stuk` uit het `stuk`. Een ISO-datum uit een bron telt in de controle als dezelfde
  datum voluit (`hoeveelheden`). Een kaal getal in een tabelcel telt met de eenheid uit zijn kolomkop of de titel van de tabel
  ("€ 106" onder "Opbrengst (€ mln)", `hoeveelheden.uit_tabellen`; K28). De slotzin van een lijst noemt het totaal ook
  als alles getoond is ("16 stukken."; K25). `tests/sjablonen/test_extern_sjabloon.py`.
- **`verify_node`** – `check_grounding(answer, source_trace)`. Bij ongegrond volgt via `correct_node`
  hoogstens één corrigerende ronde (`GROUNDING_CORRECT`, default aan; `state["corrected"]`). De controle
  keurt **twee** dingen af en `correct_node` moet ze allebei benoemen: `unsupported` (een vindplaats die
  niet uit de graaf kwam) en `niet_letterlijk` (een citaat dat niet letterlijk in de opgehaalde tekst
  staat). Bij de citaten gaan de passages zelf mee (afgekapt) – zonder de tekst weet het model niet
  wélk citaat het moet herstellen.
  **Een feit zonder bron in de toelichting** (`agent/beweringen.py`, iteratie Rechtspraak ronde 4) is een derde reden voor
  de correctieronde. Het gaat om een datum, termijn of bedrag, een getal van drie cijfers of meer, een telling ("36
  uitspraken") of een instantie bij naam (de `organen` van de connectorbeschrijvingen) die het opgehaalde niet noemt:
  register plus trace, de waarden én de ruwe JSON, want een telling is een getal. Wat de jurist zelf schreef, telt niet als
  bewering: de vraag, het dossier en het aangewezen object (`_bekend`). Dat geldt voor elk sjabloon en voor vrije tekst.
  Citaten, vindplaatsen, ids en artikelnummers hebben hun eigen toets; een afkorting en het jaar in een wetsnaam tellen
  niet. **Ook een regeling die nergens vandaan komt** (ADR-016 ronde 3, K12: "de Belastingwet" als voorbeeld): een naam met de vorm van een regeling (`regelingen_genoemd`, de vormen van `buiten_graaf`, geen afkortingen) die de graaf niet kent en die niet in het opgehaalde of in de vraag staat. `verify_node` vraagt de namen van de graaf alleen op als het antwoord zo'n naam draagt; zonder namen geldt de toets niet. `check_grounding` zet ze in `beweringen` (niveau onbepaald). `verify_node` vraagt er eerst één correctieronde voor
  ("haal het op of laat het weg"); staan ze er daarna nog, dan gaan ze naar `onbevestigd`. Een afgeleid getal telt niet als
  bewering als de rekensom in de tekst staat: een som van twee of drie getallen, het verschil van twee, of een percentage van
  zulke getallen, waarbij elke operand in de tekst én in de bron staat (ronde 5: in ronde 4 vuurde de correctieronde op elke
  vraag naar een aandeel of een totaal, en liet het model het gevraagde aandeel weg). Zonder de operanden in de tekst ("samen
  166") blijft het een bewering. Een **aantal** ("12 publicaties", "vijf wetten") toetst tegen de aantallen in de trace
  (`tellingen_uit`: elk geheel getal in de JSON en de lengte van elke lijst), niet tegen elk getal: een klein getal staat
  vaak toevallig in een datum (Staatsblad ronde 5, B03/B26). Een telwoord van twee tot twintig telt mee, tenzij de gelezen
  tekst het zelf gebruikt. Een **vergaderjaar** ("1987/88", "1987-1988": één vorm) is een eigen bewering, en een dossier
met een vergaderjaar in één zin moet samen in één toolresultaat staan (`bronnen`; Kamerstukken ronde 6, K16: "dossier
20588, 1988-1989" was een juist nummer met een fout jaar). Een getal vóór een komma telt (alleen ",\d" is een decimaal),
"20 588" is één getal, en een citeervorm van een connector ("Stb. 2009, 610") heeft de toets van een id. Terugmeting zonder model: `docs/architectuur/metingen/rechtspraak-iteratie-2026-11-11/beweringen-terugmeting.md`.
  `tests/grounding/test_beweringen.py`.
  **Een toelichting zonder steun** (acceptatie 19 nov 2026, "derdenbeslag": een bank, een werkgever en executoriaal beslag
  uit eigen kennis) is ook een bewering, in de sjablonen van de graaf waarvan de werkplek de bron ernaast toont
  (`gelezen.STEUNTOETS_SJABLONEN`: `begrip`, `bepaling`). Per zin van de toelichting van Lex (`antwoord._toelichting_van_lex`)
  de eigen woorden: geen functiewoord, geen naam met een hoofdletter midden in de zin, geen woord uit de vraag of het
  dossier, niet in een citaat of vindplaats. Meer dan `MAX_EIGEN_WOORDEN`, dan staat ten minste `MIN_STEUN` op hun stam in
  wat **gelezen** is (`gelezen.gelezen_tekst`: de leestools, de definities en de vastgelegde begrippen; een zoektreffer niet).
  `gelezen.toelichting_zonder_steun`, `tests/grounding/test_toelichting_steun.py`. Een duiding, rapport of stuk naast de wet
  heeft eigen toetsen per stuk; vrije tekst valt erbuiten. **Alleen bij een begrip zonder wettelijke definitie start de
  steuntoets een correctieronde**; bij een begrip met een definitie of een bepaling (`antwoord._steun_alleen_signaal`)
  gaat de melding naar `onbevestigd`. Daar toont de werkplek de wettekst al, en een parafrase ervan is het werk van de
  toelichting (meting 2 na #1756: beide correcties daar waren vals alarm, +1 à 2 rondes en +5–8 s per geval).
  Verbindingswoorden ("zodat", "hele") tellen niet als eigen woorden, en de melding toont de zin zoals Lex hem schreef.
- **Het afgelegde pad** (plan kennis-retrieval X3a, `agent/pad.py`): `finalize_node` bouwt uit de aanroepen van de beurt
  (de `tool_use`- en `tool_result`-blokken in de berichten, `pad.aanroepen_uit`) het pad: stappen van een bron langs een
  soort verbinding naar een bron, met rang en toestand, alleen als die bron gebruikt is, en leemtes. Een statusregel
  "Lex · pad: …" en het event `pad` (bewaard op het bericht, `BeurtSchrijver._VERVANG`); een fout kost alleen het pad.
  Nooit uit modeltekst. Het id van een aanroep is de bronnode zoals `bronmodel.vindplaats` hem bouwt (`3%3A40`); "gebruikt"
  vergelijkt op hele segmenten (artikel 3 is geen deel van 3:40), en een `nummer` zonder graafadres is geen knoop
  (review dec 2026, GT8). `tests/denkproces/test_pad.py`, meting `eval/pad_ketens.py`.
- **`finalize_node`** – de enige plek in de antwoordketen die `token` uitstuurt (ook voor het overzicht; `tests/sjablonen/test_uitgifte_na_controle.py` bewaakt het). Een controle die volgt op publicatie
  houdt niets tegen, dus de jurist ziet een antwoord pas ná `verify` en afgekeurde tekst nooit, ook niet in
  het denkproces (besluit 6 nov 2026). Blijft de tekst na de correctieronde afgekeurd, dan gaat hij mee met
  het oordeel in het `grounding`-event: de controle keurt ook terechte citaten af. Daarna `collect_sources`
  → `curate_sources` → `met_regelingnamen` → emit `sources` + `grounding`; werkt `entities_seen` bij. `curate_sources`
  telt een lid dat het antwoord in gewone taal noemt ("artikel 25, lid 1", "het vierde lid") als geciteerde vindplaats
  als de regeling geen jci of IRI in de tekst heeft, ook zonder BWB-id (`_leden_in_tekst`; eval D01: 21 leden in de lijst
  voor een antwoord over twee). Alleen een lid dat ook als bron bestaat, snoeit; een regeling waarvan geen bron op een
  geciteerd pad ligt, blijft heel (`_snoei_op_pad`), en IRI, jci en tekst worden op één normaalvorm vergeleken
  (`unquote(...).casefold()`: `3%3A40` = `3:40`; review dec 2026, GT1: Awb 3:40 viel anders geheel uit de lijst).
  Het afgekeurde antwoord blijft wel als modelbericht in de checkpoint staan.
  **Een antwoord uit code** (`antwoord_uit_code`: de lijstroute, of een sjabloon met alleen blokken uit `NIET_GETOETST`, zoals
  de lijstroute van een bron) krijgt `door: "code"` op het `grounding`-event: er staat geen zin van het model, dus de
  werkplek zet er geen "noemt geen vindplaats" onder (acceptatie 3 dec 2026, onder `/regelingen`, `/graaf`, `/documenten`).
  Eén regel op de vorm, niet per commando. Zonder `verify` (de lijstroute) is het niveau `onbepaald`, nooit `gegrond`. Het
  oordeel (`grounded`, `unsupported`, `grounding_niveau`, …) zit in de per-beurt-reset van `answer_stream`: een route
  zonder controle erfde anders dat van de vorige vraag (`tests/routes/test_lijsten.py`).

## Gespreksgeheugen (checkpointer)

`thread_id = conversation_id`; de agent krijgt per beurt de gepersisteerde `messages`-historie mee. **De lopende beurt
krimpt nooit en telt niet mee** (`berichten.beurt_start`): anders leest het model zijn verse resultaat als "ingekort,
vraag opnieuw op" en zoekt het in een lus. `MAX_HISTORY_CHARS` begrenst de historie vóór de beurt
(`berichten._historievenster`), en dat venster is gebouwd om over beurten heen byte-gelijk te blijven, zodat de
prompt-cache het hergebruikt (nulmeting context 12 nov 2026):
- past de historie niet, dan blijven van alle beurten behalve de laatste alleen de vraag en het laatste antwoord over
  (`_kern`; de tussenrondes vallen weg als hele paren van aanroep en resultaat, het bronregister houdt ze voor de
  controle). Dat hangt af van de hele historie, dus het springt niet aan en uit, en per beurt verandert alleen de
  vorige beurt;
- de voorkant valt weg op een vast raster over de gekrompen beurten (`_knippunten`, stap een kwart begroting; het venster werkt per beurt, `_beurten`, want `_kern` verschuift de berichtindexen). Het
  knippunt hangt alleen af van het gekrompen oude deel zonder de laatste beurt, dus het schuift alleen naar voren;
- een lange beurt laat de historie niet meer in één keer vallen; de prompt is hoogstens `MAX_HISTORY_CHARS` plus de
  lopende beurt.

`tests/context/test_trimming.py` meet hoeveel er per beurt verandert. De opslagrem `berichten.MAX_HISTORIE_CHARS` hoort ruim daarboven te
liggen, `Settings.controleer_historie_grens` waarschuwt). **De opslagrem knipt alleen op een vraag van de jurist**
(`_is_vraag`), nooit op een bericht van de code midden in een beurt (`berichten.CODEBERICHTEN`: de correctie, het
herhaalverzoek om een sjabloon). Knippen daar gooide een beurt boven de 160k tekens uit de checkpoint, en de correctieronde
kreeg alleen de correctie (meting bundel 114: P01 eindigde na 2,34M met één zin, het D01-kind verloor zijn beurt). `agent_node` geeft daarom de vraag mee aan
`_trim_messages`: zonder telt een correctiebericht als begin van de beurt, en krimpt de brontekst die het model
moet herstellen. Hoe vaak er gesprek uit het venster valt, meet de logregel `venster` (`berichten.venster_telling`,
één per beurt; zie `docs/observability.md`) – eerst meten, dan pas een index, samenvatting of ruimer venster. **Een `tool_use` zonder `tool_result` gaat niet naar het model** (`_schoon_messages`): de
checkpointer bewaart de aanroep vóór `tools_node` draait, dus stoppen, een crash of de stappenlimiet laat hem open
staan, en Anthropic weigert dan elke volgende beurt. Hij valt weg bij elke beurt, dus ook bestaande gesprekken
herstellen; `tests/context/test_gesprek_blijft_bruikbaar.py` breekt een beurt op elke nodegrens af. De annotatie-worker laat een korte
samenvatting van de markeringen achter, zodat vervolgvragen context hebben. Backend
(`agent.py:_checkpointer_ctx`, voorrang): `CHECKPOINT_DB_URL` → `AsyncPostgresSaver` (gedeeld,
verplicht bij >1 replica) → `CHECKPOINT_DB_PATH` → `AsyncSqliteSaver` (per instance; de default is een
**relatief** bestand in de graph-qa-root) → in-memory.

**De focus: waar het gesprek over gaat** (`agent/focus.py`, `State.focus`). Naast de berichten houdt
de thread een kleine, gestructureerde toestand bij:

- na een annotatie: de bepaling (`bron_iri`, label) en haar markeringen als `id · klasse · tekst`;
- na een antwoord: de geraadpleegde bronnen (de markeringen blijven staan);
- bij advies: het aangewezen element;
- na een antwoord ook wat het antwoord noemde, in de volgorde van het antwoord (`genoemd_in_antwoord`, ADR-016 ronde 3,
  F01: "de eerste uitspraak uit je overzicht" werd de eerst gelezene). Uit code: de stukken van de blokken `stukken` en
  `extern`, anders de doelen, en bij vrije tekst de bronnen op de plek waar de tekst ze noemt. Alleen bij twee of meer,
  hoogstens `MAX_GENOEMD` met een afgekapt label, en altijd die van het laatste antwoord. Het blok zegt zelf dat "de
  eerste" hierop slaat; er staat niets over in een instructie, dus het voorvoegsel beweegt niet.

`focus.als_context` maakt er het GESPREKSCONTEXT-blok van. Dat gaat naar de centrale agent en elke
specialist (`Bouw.memory_context`), samen met de markeringen van de open bepaling
(`context.bestaande_elementen`), die anders alleen bij advies werden gelezen. Het veld staat bewust
**niet** in de per-beurt-reset.

**De focus is context, geen filter.** Ze stuurt nooit zelf een doel of een zoekopdracht: "welke
rechtssubjecten ken je nog meer uit andere annotaties" gaat juist over iets anders dan de focus. De
geheugenregel na een annotatie draagt nu ook de bronnode en de element-id's, zodat `get_annotatie`
bruikbaar is.

> **Twee gescheiden stores op dezelfde `conversation_id`.** De UI-historie leeft in de api
> (`/v1/gesprekken/*`), het agent-geheugen in deze checkpointer. Een gesprek verwijderen wist bewust
> beide (de BFF roept de api-delete én `DELETE /v1/conversations/{id}` aan). Wordt één store gereset,
> dan kan de UI historie tonen die de agent niet meer heeft; dat is geaccepteerd.

## Toollaag & queries

- **Een onbekend argument faalt zichtbaar** (16 dec 2026): een graaftool met `additionalProperties: false` geeft bij een argument dat zijn schema niet kent `onbekend_argument` terug, en draait niet (`tools._onbekende_argumenten`). Bij `status` verwijst de melding naar de leestools van de analyse. Aanleiding: `search_wetgeving` met `status: te_doen` gaf stil nul treffers (meting `statussen-gesprek-2026-12-16`). `tests/graaf/test_dispatch_vangnet.py`.
- **Vraag Lex per artefact** (9 dec 2026): `Onderwerp.soort` kent ook `scenario`, `regel` en `artefact` (id een van
  `models.ARTEFACT_SOORTEN`, gelijk aan `ARTEFACT_SOORTEN` in `frontend/lib/werkgebiedPaden.ts`). `onderwerp.haal` leest
  een scenario en een regel bij de api in de vorm van hun leestools (`compact_scenario`, `compact_regel`); een artefact
  vraagt niets en zegt alleen welk deel van het werkgebied bedoeld is. `tests/routes/test_onderwerp.py`.
- **De afleidingsregels** (`tools/regel_tools.py`, leesclient `agent/regel_read.py`; regels herleidbaar, 20 nov 2026):
  `search_regels` en `get_regel` lezen alleen bij de api (Postgres is de waarheid; de poort, de gaten en de toets van de
  voorbeelden rekent de api), met de actor en het werkgebied van de begrippenpoort. Afgeleide duiding
  (`AFGELEIDE_TOOL_NAMEN`): nooit een bron, nooit grounding; per drager de vindplaats met jci of anker. **Een vraag over
  de vastgelegde regels routeert de code** (`regel_tools.is_regel_leesvraag`, ADR-010; lichte meting #1792: de centrale
  agent gebruikte de tools achter `meer_tools` niet en antwoordde uit de wettekst): de node `regels_zoeken`
  (`nodes/regels_lezen.py`) zoekt met het onderwerp uit de vraag, zonder term als die niets vindt, en leest bij
  hoogstens `MAX_LEZEN` treffers elke regel; daarna formuleert het kleine profiel `regels_lezen` (regeltools plus
  `get_artikel`/`get_lid`/`get_bepaling`, sjabloon `antwoord_duiding`). Een klein eigen voorvoegsel, geen wissel naar
  het brede profiel. "Afleidingsregel" is ook een JAS-klasse: een vraag naar markeringen blijft bij de annotaties. Verder
  in `centraal_breed` (achter `meer_tools`). Een artikel dat alleen een afgeleid resultaat aanwijst (een drager), haalt
  het duidingssjabloon op in plaats van het onbekend te noemen (`vullen.artikel_in_trace(ook_afgeleid=True)`). De
  herkenning neemt ook een vraag naar de stand of opvolging van regels ("welke regels zijn vervangen?"), zonder artikel,
  wet of regeling erin. De bronnodes van de dragers van een gelezen regel (`get_regel`) staan in de bronnenlijst met hun
  vindplaats, ook zonder jci (`provenance._regeldragers`); het resultaat blijft afgeleide duiding, nooit grounding. Een
  eerste alinea die alleen het antwoord aankondigt ("Hieronder volgt …"), is een aanloop (`narratie._AANKONDIGING_RE`).
  **Het regelantwoord is een sjabloon** (`sjablonen/regels.py`, `antwoord_regels`, ADR-008; laatste meting na #1797:
  `sjabloon.gemist` in beide runs, want het duidingssjabloon vraagt wettekstpassages): het model schrijft het korte
  antwoord en de id's, de code vult het blok `regels` (`bronmodel.antwoord.Regels`, niet getoetst) uit `search_regels` en
  `get_regel`: naam, status, open punten, gevallen, dragers met vindplaats en opvolging; de doelen zijn de bronnodes van de
  dragers (elke rol behalve afgewezen, ook context). Dragers staan per geval één keer per element en rol; een zoekrij
  draagt dezelfde opvolging als een gelezen regel. Een tekstantwoord in de route zet `agent_node` zelf om naar dit sjabloon (`regels.omzetting`, telling
  `omgezet`), zonder modelronde: zo hangt de vorm niet af van of het model het sjabloon kiest (`tool_choice` breekt de
  cache). Een regelnaam tussen aanhalingstekens is geen wetcitaat (`grounding.afgeleide_namen`: precies een `naam` of
  `uitvoer` uit de regel- en begrippentools); een citaat uit de wet blijft letterlijk getoetst. De regels zelf staan in de
  bronnenlijst (`provenance.regel_bronnen`, brontype `regel`, `link` = de regelkaart), als het antwoord ze toont of noemt. Het dossier (`werkgebied_context`) noemt de regels van het werkgebied; zonder
  regels is het byte-gelijk.
- **De juridische scenario's** (`tools/scenario_tools.py`, G10b, plan methode-gaten fase 2b): `get_scenario` leest één
  scenario bij de api langs de poort van de regels (`RegelReadApi.scenario`/`scenarios`): per stap de gebeurtenis, het
  rechtsfeit, de toestand ervoor en erna, de rechtsgevolgen en de bronnen, met "(bestaat niet meer)" bij een verwijzing
  die de api niet meer vindt. Een korte naam (S01) zoekt in de lijst van het werkgebied. Afgeleide duiding
  (`AFGELEIDE_TOOL_NAMEN`), van wetsanalyse, in `centraal_breed` (achter `meer_tools`). Opstellen gaat niet via een
  tool maar via de intake (G10c, hieronder). Het dossier noemt de scenario's van het werkgebied en, vanaf twee, de praktijkvoorbeelden als
  genummerde lijst (G7); zonder scenario's en met één voorbeeld is het byte-gelijk. `tests/werkgebied/test_scenario_tools.py`.
- **Lex zet het scenario op in de intake** (`agent/scenario_opzet.py`, G10c, plan methode-gaten fase 2d). Na het
  praktijkvoorbeeld en vóór de deelvragen staat de stap `scenario` (`werkgebied_intake.STAPPEN`): één strikte modelstap
  (`Rol.SCENARIO_OPZET`, tool `stel_scenario_op`, de methode van de rol `intake`) geeft de stappen (gebeurtenis, moment,
  soort), het rechtssubject en vragen. **Wat niet verzonnen mag zijn, toetst de code** (`toets`): een datum, bedrag,
  termijn of getal in een stap dat het praktijkvoorbeeld niet noemt, haalt de code eruit (met zijn munt- of procentteken en
  een voorzetsel dat erbij hoorde, en lege haakjes) en wordt een vraag; een reeks gelijke stappen (de eerste, tweede, …
  termijn, eventueel steeds met dezelfde tussenstap) vat de code samen tot één stap met het aantal ("(6 keer)"), vóór de
  grens, zodat een lange reeks niet wordt afgekapt en een verkeerd aantal in de feitentoets valt ("Hoe vaak …?"); een stap
  zonder gebeurtenis of daarna nog meer dan `MAX_STAPPEN` weigert de hele opzet, en de naam van het rechtssubject heet altijd "(voorbeeld)". Zonder praktijkvoorbeeld of bij een weigering begint
  de jurist met een lege stap; overslaan mag. De deelvragen-stap krijgt de stappen mee (`deelvragen_bij_stappen`, per
  deelvraag `stappen: [index]`), en die worden de koppelingen; zonder stappen is het verzoek van de deelvragen byte-gelijk.
  **Aanmaken** (`beurt._maak_scenario`): eerst het werkgebied, dan het happy scenario (herkomst `lex`, dus concept), dan de
  koppelingen; idempotent op het intake-id, en mislukt het scenario dan zegt de samenvatting dat (`SCENARIO_MISLUKT`), het
  werkgebied staat er. Een weggevallen verbinding (`httpx.HTTPError`) telt net zo; mislukt alleen het koppelen, dan staat
  het scenario er wel en zegt Lex alleen dat (`KOPPELING_MISLUKT`; review dec 2026, GK8, ook in `leesronde_plan`). **Aanvullen** (`aanvul_intake`, `scenario_doel`): zonder happy scenario stelt Lex het op; een tweede
  praktijkvoorbeeld wordt een variant (de jurist zegt wat er anders is); een bestaand scenario krijgt een nieuwe revisie met
  toen → nu. `inhoud(basis=)` houdt id, rechtsfeit, toestanden, gevolgen en bronnen van een stap die de code als dezelfde
  herkent (`koppel_stappen`: gelijk na normaliseren, dan de sterkste gelijkenis boven `GELIJKENIS`, dan bij evenveel
  overgebleven stappen op volgorde), en daarmee de koppeling met deelvragen, die bij de api aan het id van de stap hangt.
  Een leeg moment en het rechtssubject (zolang de opzet geen andere rol noemt) blijven die van de jurist; wat op een
  stap zonder plek in de nieuwe opzet stond, staat per stap als *Vervalt: …* in de samenvatting (`vervallen`; review
  dec 2026, GK3; eerder telde alleen exact dezelfde gebeurtenis en ging de rest stil verloren). In een werkgebied
  gaat "stel het juridisch scenario op" in code naar die stap (`is_scenariovraag`, route `juridisch_scenario`); daarbuiten
  blijft de vraag bij de centrale agent. Meetset `eval/scenario_opzet.jsonl` met `eval/scenario_opzet_eval.py`;
  `tests/werkgebied/test_scenario_opzet.py`.
- **`tools/__init__.py`** – `TOOLS` (34 declaraties: 22 graaftools, de vier annotatieleestools uit
  `tools/annotatie_tools.py`, de twee begrippenleestools uit `tools/begrip_tools.py`, de twee Kamerstuktools uit
  `tools/kamerstuk_tools.py`, de twee bekendmakingtools uit `tools/bekendmaking_tools.py` en de twee Rechtspraaktools uit `tools/rechtspraak_tools.py`; daarnaast de drie documenttools uit `tools/document_tools.py`, ADR-019), `anthropic_schemas(only=)` en `dispatch()` (vangt
  `ValueError`/`MCPError`/`KeyError` als tekst, met de code tussen haken: "Fout bij tool 'x' [ongeldige_invoer]: …";
  `tekstfoutcode` maakt er de `foutcode` van het event van, zodat een fout nooit een lege code draagt). Een tool met
  `needs_settings` krijgt `settings` mee.
  `tools/jas_tools.py` (`JAS_TOOLS`): `jas_klasse_opvragen`, alleen in het profiel `duiding`. Hij geeft de bronvelden
  van een klasse uit `jas_klassen.py` en de toelichting uit de skill (subklassen, samenhang, afbakening) uit
  `agent/jas_toelichting.py`; die genereert `genereer_jas_klassen.py` apart, zodat de annotatieketen dezelfde
  klasseduiding houdt (`tests/annotatieketen/test_jas_klasse_opvragen.py`). Elke regel van de toelichting is zelfstandig leesbaar: geen
  "hierboven" of "zie §8", want het model ziet alleen het resultaat (meting G2). De tool vindt een klasse ook bij een
  deel van haar naam of een synoniem (`SYNONIEMEN`: "Parameterwaarde", "constante"); anders noemt de fout de naam die
  het meest lijkt.
- **De omgeving van een bepaling** (`tools/omgeving.py`, plan kennis-retrieval X2b): `omgeving` geeft per soort
  verbinding (§3.3: plaats, verwijzingen in en uit, beleidsregels, grondslag, wijzigingen, Kamerdossiers, uitspraken,
  standpunten, kennisbank, documenten) een telling en de eerste paar, met rang en geldigheid uit `bronmodel.rang`; met één
  soort de rijen, gepagineerd, en bij een connector daarna `vervolg` naar haar eigen tool. **Geen tweede implementatie**:
  elke soort roept de query of tool aan die de verbinding al legt, via `dispatch` met de stand van de beurt
  (`_voer_omgeving_uit`: de bronkeuze, de documentpoort; een soort van een bron die uit staat heet `uit`, nooit "niets").
  De inkomende verwijzingen splitst `queries.verwezen_door_per_rang` in de graaf op de soort van de regeling, zodat de
  beleidsregel niet achter honderd wetsartikelen verdwijnt. In de kern (`centraal`, KR10 herzien) en `centraal_breed`, niet in de wetsanalyseprofielen;
  `tool_execution` geeft hem de documentpoort; de MCP-server (X10) een poort zonder gesprek, dus alleen de kennisbank.
  `tests/graaf/test_omgeving.py`; de ketenmeting zonder model `eval/bronketen_omgeving.py`.
- **Bronconnectors** (ADR-013): **de beschrijving in `bronmodel.connectors` is de enige bron** (naam, label, brontype,
  groep, wat hij dekt, signalen, tools, leestool, id-vorm, rollen, rol in het antwoord, grenzen, voorbeeldvragen).
  `CONNECTORS` (connector → tools), de connectortools van de specialisten (`specialists._met_connectors`), de
  `Literal`s van de contracten en het register van de api komen eruit; een nieuwe connector is een beschrijving, zijn
  tools en een straatvlag. `tests/connectors/test_connectorbeschrijving.py` maakt een onvolledige beschrijving of handwerk ernaast
  rood, met een nep-connector als bewijs dat er niets per connector bij hoeft. `toegestane_tools(tools, settings)` is de ene
  regel voor de schema's van de antwoordlus, de MCP-server en `dispatch`. Een connector staat uit tot de straat hem
  aanzet (`CONNECTOR_KAMERSTUKKEN=true`); uit is niet aangeboden, en een aanroep is dan `connector_uit`. **De beurt
  beperkt verder** (`ChatRequest.bronnen`, `State.bronnen`, per beurt): weggelaten = wat de straat aanbiedt, een lege
  lijst = alleen wetgeving, en een connector die de straat niet aanbiedt gaat nooit aan (`actieve_connectors`). **Daarbinnen alleen
  wat de vraag noemt** (`agent/bronkeuze.py`, ronde 6, 12 nov 2026; elke aangezette connector kostte ~2k tokens per
  modelronde). `ingang_node` kiest na de route, uit de vraag (en de zelfstandige vraag van een overdracht), welke connectors meedoen.
  - **Wat beperkt**: een bron die de vraag noemt (`ConnectorBeschrijving.noemt`: een signaal of een id; een `aanwijzing` als
    "wat bedoelde de wetgever" telt wel bij `herkent`, niet hier, K16), een van zijn `organen`, en de connector van een
    route in code (`van_route`: `bron_lezen`, `bron_lijst`; B18).
  - **Wat erbij komt maar nooit zelf beperkt**: een filterwaarde in de vraag (`filters_in`: een dossier, een vergaderjaar,
    een waarde uit `MetadataVeld.waarden`; elke connector met dat filter, B18), een regeling buiten de graaf
    (`buiten_graaf.regelingen_in_graaf` is False), een vraag naar een andere tekst dan de huidige (`vraagt_andere_tekst`:
    `wetgeving_live`, voor de tekst op een peildatum, X4c) en een aanwijzing van een connector (`aangewezen`: "wat bedoelde
    de wetgever", "waarom is het gewijzigd"). Hermeting spoor X, BK-17: "uitspraken van de Hoge Raad" beperkte de beurt tot
    de rechtspraak, en de peildatum en de vraag naar de wijziging vielen weg. Een artikel of datum telt niet: daar gaat elke vraag over.
  - Noemt de vraag niets, dan houdt een vervolgvraag de keuze van het gesprek (`State.bronkeuze`, niet in de
    per-beurt-reset), en anders blijft alles aan. **Behalve `wetgeving_live`** (`kies(…, zonder=)`,
    `buiten_graaf_niet_nodig`): noemt de vraag regelingen die allemaal in de graaf staan, en vraagt ze niet naar een andere
    tekst dan de huidige (een datum, een eerdere versie: `_ANDERE_TEKST`), dan doet die bron niet mee, tenzij de vraag of
    het gesprek haar noemt (eval D01, 3 dec 2026: `zoek_regelingen` voor de Invorderingswet 1990; uit de vragenset valt
    alleen W08).
  - Wat wegvalt heet `niet_nodig` ("niet nodig voor deze vraag"), niet "uit": het bronstand-event opnieuw, een eigen regel in
    BRONNEN IN DEZE BEURT ("zeg niet dat de bron uit staat") en een statusregel in het denkproces (`bronstand.keuze_regel`).
    De werkplek telt `niet_nodig` niet als beschikbaarheid.
  - `tests/connectors/test_bronkeuze.py` eist dat geen vraag uit de vier vragensets haar eigen bron verliest, en toetst K16 en B18.
  `tool_execution` geeft de stand aan `dispatch`, dus ook een workflow die een tool in code aanroept valt eronder.
  **De bronstand** (`agent/bronstand.py`, `State.bronstand`) zegt per connector waaróm hij uit staat (`straat`,
  `gesprek`/`werkgebied` uit `ChatRequest.bronnen_herkomst`, `register_onleesbaar`, `beheerder`) en gaat als eerste
  event (`bronstand`) de stroom in; de logregel `beurt_meting` leest hem (`kamerstukken:aan`).
  **De prompt**: BRONSOORTEN in `SYSTEM_PROMPT` is generiek (geen connector met naam, binnen de cache); BRONNEN IN DEZE
  BEURT (`bronstand.prompt_blok`, ná het cachepunt in `agent_node`) zegt per connector uit de beschrijving wat hij dekt
  en waarvoor hij staat, of waarom hij uit staat en wie hem aanzet. Zonder aangeboden connector en zonder genoemde bron
  is dat blok leeg. `tests/connectors/test_bronprompt.py`. `tests/connectors/test_bronschakelaar.py`.
  **Kamerstukken** (`tools/kamerstuk_tools.py`, transport `adapters/sru_kamerstukken.py`): `zoek_kamerstukken`
  (filters, te combineren: een dossier of subdossier, `w.dossiernummer=="36200-IX"`, met `nummer` voor één stuk; woorden in
  de titel; `dossiertitel` als woordgroep in `w.dossiertitel` ("Belastingplan 2025" is niet "Belastingplan BES-eilanden 2025"; K10: 88 amendementen); `soort` in `w.subrubriek`, en bij een stuk zonder rubriek (of "Overig") op zijn plek in de titel: de tool toetst
  die stukken zelf en neemt ze op id op, zodat een brief met het woord in zijn titel niet meekomt (`_soort_cql`,
  `MAX_SOORT_TITEL`); begint de titel niet met de dossiertitel, dan telt een deel dat met het soort begint, en wat de toets niet kan
  beoordelen gaat mee en staat in de `kanttekening` (`_soort_in_titel` ja/nee/None; ronde 6, L-K2: kst-24172-3 viel stil weg); `tekst` in de hele tekst
  (`cql.textAndIndexes`: een zinsdeel tussen aanhalingstekens als `adj`, losse woorden als `all`, hoogstens zes; meting
  `kamerstukken-tekstzoeken-2026-11-09`: 8 van 8 tegen 3 in de titel); `vanaf`/`tot` op de
  documentdatum, ook `JJJJ` of `JJJJ-MM`; `vergaderjaar`; `kamer`. De `volgorde` is de enum uit
  `KAMERSTUKKEN.volgordes`: `nieuwste`/`oudste` op `dt.date` met het id als tweede sleutel (alleen `sortBy` in de CQL
  sorteert, `sortKeys` negeert de dienst), `nummer` binnen een dossier (tot `MAX_DOSSIER` op nummer, daarboven de oudste
  eerst met een exact vervolg – nooit afgekapt), `relevantie` bij woorden; zonder volgorde een dossier op nummer, woorden
  op relevantie, de rest nieuwste. `aantal` begrenst de pagina. Elk resultaat draagt `zoekvraag` (filters en volgorde) en
  `totaal`; zonder bijlagen, `dt.type==Kamerstuk`) en `get_kamerstuk` (per alinea, met de kop, in documentvolgorde;
  een CALS-tabel als één rij (`soort: "tabel"`, titel, omvang, `tot_nr`) met `openen` naar `get_kamerstuk(tabel=)`: de kop met
  de kolommen als `cellen`, per rij `{soort: "tabelrij", cellen, tekst: "a | b"}`, de tabelnoten, en `samengevoegd` (een
  overspannende cel staat in haar eerste kolom); illustraties geteld in `overgeslagen`, de eigen inhoudsopgave apart; een voetnoot is een rij direct
  na zijn alinea (`soort: "voetnoot"`, `verwijst_naar` uit een `extref` naar een document), en de alinea noemt haar `noten`; een `tussenkop` (oud schema: `tuskop`) hoort bij de alinea's erna, zodat
  de artikelsgewijze toelichting haar artikel noemt; de eerste pagina draagt `inhoud`, per kop de offset, om te springen). De CQL bouwt de tool, de document-URL komt uit het
  SRU-record en alleen `repository.overheid.nl` over https; een fout is een foutresultaat, nooit een lege lijst, met de
  oorzaak als reden (`KamerstukFout.code` → `FOUTREDEN`): `bron_onbereikbaar` (storing), `zoekvraag_geweigerd` (een
  SRU-diagnose), `niet_gevonden` en `alleen_pdf` (het stuk bestaat, maar KOOP heeft nog alleen een PDF – vaak bij een
  onopgemaakt stuk; het resultaat draagt dan `stuk` met de metadata en de link). **Metadata uit KOOP**
  (`KAMERSTUKKEN.metadata`, sleutels uit `bronmodel.connectors.METADATA_SLEUTELS`): `Record` leest elk veld apart (de
  documentdatum `dt.date` en de publicatiedatum `dt.available` lopen soms weken uiteen), en `kamerstuk_tools.metadata`
  zet ze in de rij en in `stuk` (`label`, `soort`, `titel`, `datum`, `jaar`, `orgaan`, `indieners`; `gepubliceerd`,
  `reeks`, `gezamenlijk`, `status`, `leesbaar` alleen in de uitzondering; een stuk met `gezamenlijk` heet in de lijst
  "(gezamenlijk behandeld: 33752–33755)", `bronmodel.antwoord.gezamenlijk_tekst`, ronde 2 – een eigen sleutel, want `reeks`
  is bij wetgeving buiten de kennisgraaf de plek in de regeling, ronde 3). Een lege uitkomst noemt de grens van de
  zoekdienst (`GRENS`: Kamerstukken vanaf het vergaderjaar 1994-1995, ouder staat er niet in). Het label komt uit dossier en nummer, niet uit het id; een
  `w.subrubriek` "Overig" (oudere stukken) wordt het soort uit de titel. **Een id dat KOOP niet kent** zoekt
  `SruKamerstukken.record` op dossier en nummer in het hoofddossier: een herdruk (`kst-32740-1` → `kst-32740-1-n1`) en
  een onopgemaakt stuk (32140 nr. 342 = `kst-1278484`), en een lettercode van de Eerste Kamer die in een gezamenlijke
  behandeling naar het eerste dossier heet (`kst-33755-L` → `kst-33752-L`, alleen een letter en alleen eenduidig; ronde 3,
  K22); het `stuk` noemt het echte id en de toelichting zegt het. `get_kamerstuk(woorden=)` geeft de alinea's van één stuk die
  elk woord noemen (stam van zeven letters, tekst of kop) met hun offset (ronde 3, K07: tien offsets in drie stukken); bij nul treffers telt `per_woord` hoe vaak elk woord los staat en zegt de toelichting welk woord weg kan (ronde 4, K07/K16: vijf keer nul op woorden die samen nergens staan). Boven `MAX_TREFFERS_ZONDER_KOPPEN` draagt de eerste pagina `per_kop` (`stuk_tekst.treffers_per_kop`, voor elke leestool die binnen een stuk zoekt): per kop het aantal treffers en `vanaf`, op het diepste kopniveau met hoogstens `MAX_PER_KOP` koppen (nameting #1274: twee vaste niveaus gaven vijf koppen voor 223 treffers), zodat het model kiest in plaats van alles door te bladeren (ronde 6, K15). Een rij draagt haar tekst onder `id`, niet onder `iri`/`uri`: een
  sjabloon citeert er dus niet uit als passage van een bepaling. **Cache met versiecontrole** (een Kamerstuk verandert
  na publicatie: onopgemaakt → opgemaakt, herdruk, rectificatie): binnen `VERS_S` geen aanroep, daarna een lichte
  metadatavraag op `dt.modified`/documentstatus/versie en alleen bij een verschil de XML opnieuw (log
  `kamerstuk_gewijzigd`); bij een storing (alleen `onbereikbaar`, niet een stuk dat verdween) de bewaarde versie met `gevalideerd: false`; grenzen `MAX_CACHE` en
  `MAX_CACHE_BYTES`. Het `stuk` noemt `bron_hash`, `gewijzigd`, `status` en `versie`, en het blok `extern`
  bewaart `bron_hash` en `gewijzigd`; `_gelezen` neemt de passages uit één lezing (dezelfde hash). Het contract met de echte dienst (indexen, sortering, recordvorm, documentstatus) toetst
  `tests/connectors/test_kamerstukken_live.py`: dagelijks in `bronnenwacht.yml`, lokaal met `BRONNEN_LIVE=1 uv run pytest -m live`
  (marker `live`; elke connector heeft er een, `test_connectorbeschrijving.py`). Niet in de poort.
  **De SRU van KOOP is gedeeld** (10 nov 2026): Kamerstukken en Staatsblad en Staatscourant gebruiken één transport,
  cache en recordvorm (`adapters/sru_koop.py`: `SruKoop`, `Record`, `KoopFout`; een subklasse zet alleen het filter,
  de terugval voor een id dat KOOP niet kent en de naam in de logregels), één bouwer van de CQL (`tools/sru_zoeken.py`:
  woorden in de titel, `cql.textAndIndexes`, `sortBy`, `per_record`) en één lezer van het OP-schema (`tools/op_xml.py`:
  wortel `stuk`, `staatsblad` of `staatscourant`, of in het oude schema van rond 2005 `staatsbl` met `art`, `wart`, `wlid`
  en `tuskop` (`tests/connectors/test_op_xml_oud_schema.py`); koppen per divisie, artikel – "Artikel I – Wijziging" –, lid en
  wijzigingsonderdeel; een `nr`/`li.nr` vóór de tekst die volgt; `wat`, `considerans.al` en de dagtekening als rij;
  ondertekeningen in `overgeslagen`). Een datum vóór 1800 in de metadata telt als onbekend (stb-2019-129 draagt
  0004-03-01). De datum van de jurist (`vanaf`/`tot`) komt voor elke connector uit `tools/zoekfilters.py`. Maak er
  geen kopie van per connector.
  **Staatsblad en Staatscourant** (`tools/bekendmaking_tools.py`, transport `adapters/sru_bekendmakingen.py`):
  `zoek_bekendmakingen` heeft twee wegen. Met `bwb_id` (en `artikel`) leest hij uit de graaf de publicaties die de BWB
  bij de huidige tekst noemt (`bwb:bron` = de laatste wijziging, `bwb:inwerkingtredingsbron`, met `bwb:inwerking`; bij
  een lid op het artikel erboven, zoals `queries.geldigheid`), zet "Stb.2009-610" om met `bronmodel.extern.koop_id_uit_bron`
  en haalt de records in één CQL (`dt.identifier==… OR …`); de zoekvraag noemt de bepaling met de naam uit de graaf (`zoekvraag.bepaling`, "Invorderingswet 1990 als geheel", zoals Rechtspraak; Kamerstukken ronde 5, BX1); de rij zegt de koppeling in `wetsverwijzing`, de datum in
  `inwerking`, en de toelichting de grens (één toestand, eerdere wijzigingen niet). Zonder `bwb_id`: `publicatie`
  (Staatsblad/Staatscourant), `woorden`, `tekst`, `soort` (`dt.type all`; een inwerkingtredingsbesluit in de titel),
  `orgaan` (`dt.creator all`), `dossier` (`w.behandeldDossier`: de brug naar Kamerstukken), `vanaf`/`tot`, `jaar`
  (`w.jaargang`). `get_bekendmaking` leest per alinea; met `artikel` alleen de wijzigingsonderdelen (`wijzig-lid`) waarvan
  de opdracht dat artikel noemt (`_noemt_artikel`: 1.1.5 is niet 1.1.5b); met `regeling` alleen de artikelen van een
  verzamelwet waarvan de aanhef die regeling noemt ("De Invorderingswet 1990 wordt als volgt gewijzigd:"). De `inhoud` van
  de eerste pagina (`stuk_tekst.inhoud`, voor elke connector) draagt bij een kop op het bovenste niveau het begin van zijn
  eerste alinea (`begint`, tot `MAX_BEGIN` tekens op een woordgrens, letterlijk, met `begint_afgekapt` als er meer is;
  `begin_van`), zodat te zien is welke wetten een verzamelwet wijzigt zonder haar door te bladeren (meting 10 nov 2026:
  B16 338k tokens). Past de inhoud niet in haar deel van de begroting, dan gaan de koppen voor het begin (het bronvenster
  en de sprong hebben ze nodig): eerst alle koppen zonder `begint` (`inhoud_zonder_begin`), en pas daarna een ingekorte
  lijst (`inhoud_ingekort`); in beide gevallen noemt de pagina `inhoud_openen` (`stuk_tekst.inhoud_van`, `_met_inhoud`).
  Elke leestool leest met `inhoud: true` (`INHOUD_ARG`, `stuk_tekst.inhoudpagina`) de koppen op het
  bovenste niveau en daaronder zo diep als in één antwoord past (`_diepte_inhoudpagina`; een diepere kop met alleen zijn
  eigen naam en `diepte`, per niveau zodat een ouder zonder eigen alinea's er ook staat; staat de eerste pagina daardoor
  minder diep, dan `inhoud_dieper` met `inhoud_openen`; ronde 3 Kamerstukken, K15: gemeten tegen het pad korter maken op de
  eerste pagina, dat niet paste en een verzamelwet groter maakte), per pagina, het bovenste niveau elk met zijn eerste alinea als rij (`nr`, `tekst`: te citeren in `extern`) tot
  `MAX_AANHEF` tekens, en anders het begin (hermeting 11 nov 2026: 11 van de 30 artikelen van Stb. 2009, 610 op de eerste
  pagina, en een aanhef boven 160 tekens viel weg; controle: zonder `nr` citeerde het model de hele eerste pagina). Een
  stuk zonder koppen zegt `zonder_koppen` met het aantal alinea's en `lezen` (offset 0), en de statusregel "heeft geen
  koppen, 210 alinea’s"; "heeft geen tekst om te lezen" staat er alleen bij `leesbaar: false` (ronde 1 Kamerstukken). Het
  spoor noemt `inhoud` bij de filters, en elk argument van een connectortool buiten `doel` staat daar
  (`test_het_spoor_toont_de_filters_van_elke_connector`). **Een gefilterde lezing** (`artikel`, `regeling`) draagt `inhoud_publicatie`: de
  koppen van de hele publicatie met hun offset in een lezing zonder filter (`tekstpagina(publicatie=)`), zodat Lex gericht
  doorleest naar de inwerkingtreding of de toelichting (hermeting B08: anders las het model het hele stuk, 86k tegen 24k).
  Een genoemd stuk leest de code vooraf mét het genoemde artikel als de leestool `artikel` kent
  (`supervisie._te_lezen`), en zonder als dat niets oplevert (`bron_lezen`). Het `stuk` noemt de andere versies met hetzelfde blad, jaar en nummer (`versies`:
  herdruk, tweede versie, verbeterblad; `SruBekendmakingen.versies`, alleen op de eerste pagina), ook in de toelichting: in
  het veld las het model ze niet (ronde 2, B12). Is geen enkel genoemd stuk
  te lezen, dan antwoordt de code zonder model, voor elke connector hetzelfde (`bron_lezen._zonder_tekst`): geen tekst bij
  de bron, alleen een PDF (`alleen_pdf`, met het stuk in de lijst en `zonder_tekst` van de connector) of niet gevonden
  (`niet_gevonden`, met het id in de melding; ronde 1 Kamerstukken, K12/K27) of een bron die niet te bereiken is
  (`bron_onbereikbaar`; ronde 3, K11: het model verwees bij een storing naar een site die het niet kende). Een oud stuk heeft vaak alleen een PDF
  (`alleen_pdf`, met de metadata); een id dat KOOP niet kent zoekt de adapter op blad, jaargang en nummer. `geldigheid`
  noemt naast de BWB-vorm het id (`bekendmakingen`). Citeervormen "Stb. 2010, 176", "Stb.2009-610", "Staatscourant 2026,
  nr. 37344". **Uit de Staatscourant alleen regelgeving en beleid** (`REGELGEVENDE_SOORTEN`, een witte lijst op `dt.type`;
  "Overig" alleen bij een gerichte zoekvraag): de Staatscourant draagt ook deurwaardersexploten, faillissementen en
  curatele met namen van particulieren, en die zoekt of leest Lex niet (`binnen_bereik`, reden `buiten_bereik`).
  **Welke regeling een publicatie wijzigt** komt uit de graaf (`regelingen_bij`: `bwb:bron`/`bwb:inwerkingtredingsbron`
  terug naar de regeling, één query per pagina, in `wetsverwijzing`; zonder graaf ontbreekt alleen die regel). Met
  `bwb_id` filteren `publicatie`, `soort`, `jaar`, `vanaf` en `tot` de publicaties van die bepaling; zonder artikel zegt
  de toelichting dat een wijziging die bij geen bepaling meer de laatste is, er niet bij staat. Tests met opgenomen
  antwoorden van KOOP (`tests/fixtures/koop/`): `tests/connectors/test_bekendmaking_tools.py`, en de **vragenset**
  (`tests/data/bekendmakingen_vragenset.json`, zestien vragen uit het belastingdomein, ook voor de browsertoets en de meting)
  in `tests/evals/test_bekendmakingen_vragenset.py`: route en argumenten per vraag, en het resultaat tegen een opname per verzoek
  (`tests/fixtures/koop/vragenset/`, opnieuw opnemen met `BEKENDMAKINGEN_OPNEMEN=1`; een verzoek dat niet is opgenomen
  faalt). Live `tests/connectors/test_bekendmakingen_live.py`.
  **Rechtspraak** (`tools/rechtspraak_tools.py`, transport `adapters/lido_rechtspraak.py`, ADR-013 fase 1c):
  `zoek_uitspraken` (bwb-id + artikel; de uitspraken die Linked Data Overheid aan het artikel koppelt, **verenigd over
  alle versies**, want een link hangt aan de versie die gold op de datum van de uitspraak) en `get_uitspraak` (de tekst
  van een Nederlandse ECLI bij de Rechtspraak, per alinea met kop – het deel en de titel van de sectie, "Uitspraak › 2
  Uitgangspunten in cassatie" – en `plek` ("r.o. 2.1") als de alinea in een genummerde rechtsoverweging staat, dat het blok `extern` toont (`ExternePassage.plek`); een `<?linebreak?>` in de bron is een spatie; een alinea boven
  `MAX_ALINEA` in delen; de eerste pagina draagt `inhoud` (`tools/stuk_tekst.py`, gedeeld met Kamerstukken); het label
  komt uit gerecht en datum, met procedure en rechtsgebied in `stuk`). **Begrensd** op `PER_SECONDE` (5) per host: de
  Rechtspraak vraagt hoogstens 10 per seconde en geen volledige download. **Cache met versiecontrole** zoals Kamerstukken:
  na `VERS_S` alleen de metadata (`return=META`), de tekst opnieuw als `dcterms:modified` verschilt
  (`uitspraak_gewijzigd`), bij een storing de bewaarde versie met `gevalideerd: false`. **Zonder artikel** zoekt
  `zoek_uitspraken` in de zoekfeed van de Rechtspraak (`_zoek_feed`): instantie en rechtsgebied als URI uit de
  waardelijsten (cache 24 uur; een onleesbare lijst is een storing, geen onbekend gerecht), "nieuwste"/"oudste" via een
  datumvenster (`_venster`: de feed sorteert alleen op wijzigingsdatum), `totaal` over de hele periode; een
  rechtsgebied met artikel is een invoerfout. De lijstroute leest ook "de 10 nieuwste uitspraken van de Hoge Raad in het
  belastingrecht" (`MetadataVeld.waarden`, het eerste orgaan dat past). `tests/connectors/test_rechtspraak_zoeken.py`. De zoektool
  leest jci en label-id van het artikel uit de graaf (`_q_artikel`); zonder graaf zoekt LiDO op bwb-id en nummer. De
  versies: eerst `get-id` met `juriconnect-ref` (bwb-id + artikel + datum, de vorige versie op de dag vóór de
  begindatum), en als die niets geeft (de Awb) de jci met de datum van een bestaande toestand uit de BWB-zoekdienst,
  vanaf de nieuwste die LiDO kent. Een `get-links`-antwoord dat halverwege afbreekt (HTTP 200 met een JSON-fout in de
  XML) valt terug op RDF; lukt dat niet, of raakt een versie `MAX_PAGINAS` of het artikel `MAX_AANROEPEN`, dan staat die
  versie in `onvolledig` en zegt de toelichting het – nooit stil korter. Eén herhaling bij een 400/5xx van LiDO; een 406
  van de BWB-zoekdienst met een geldig antwoord telt als antwoord (zoals in de importer). Per uitspraak alleen de vaste
  metadatasleutels (datum, gerecht en zaaknummer uit de titel); de soort gerecht voor het filter (`INSTANTIES`) komt uit de
  ECLI. Het resultaat draagt altijd `dekking: "ten minste"`, `versies`, `per_instantie` en `koppelingen` (automatisch
  herkend of redactioneel). **Een vermelding is geen uitleg**: de toolbeschrijving zegt "noemt", en een uitspraak is pas
  bron als ze gelezen is. De divisies van een beleidsregel kent LiDO niet; dat zegt de tool. **Elke rij zegt bij welke tekst ze hoort**
  (review, 10 nov 2026). `tekstversies` geeft de periode per LiDO-versie en vergelijkt die met `bwb:inwerking` en
  `terugwerkendTot` uit `_q_artikel`. De rij krijgt `tekst_vanaf`, `tekst_tot`, `tekststand` (huidige tekst, eerdere
  tekst, onbekend) en met het argument `peildatum` ook `op_peildatum`. Een ECLI aan meer versies telt als huidig zodra
  een van die versies de huidige is. Het resultaat draagt `huidige_tekst`, `per_tekststand` en `tekstversies`, en het
  filter `tekststand` kiest. Kent LiDO de huidige tekst nog niet, dan zegt de toelichting dat. LiDO koppelt naar de
  datum van de uitspraak, niet naar de tekst die de rechter toepaste: dat zegt de toolregel (`_VERSIE`). De peildatum
  van het werkgebied staat in `werkgebied_context` (voor het model) en in `State.werkgebied_peildatum`: de vaste
  lijstroute geeft hem mee als de zoektool het argument kent en de vraag een artikel noemt (`bron_lijst.met_peildatum`;
  meting `rechtspraak-versies-2026-11-11`, vraag 5). Een koppeling die LiDO alleen in RDF gaf, heeft geen titel: `_aangevuld` haalt dan
  datum, gerecht, titel en zaaknummer uit de metadata van de Rechtspraak (`LidoRechtspraak.metadata`, `return=META`,
  gecachet als de waardelijsten), vóór het sorteren tot `MAX_AANVULLEN` rijen, daarboven alleen voor de getoonde pagina;
  lukt dat niet, dan blijft het jaar uit de ECLI staan (vraag 3). Het blok `extern` neemt de tekstvelden uit de zoekrij
  (`extern._tekst_bij`, `TEKSTVELDEN`), want de leestool kent het artikel niet. **Na ronde 1 van de iteratie**
  (`docs/architectuur/metingen/rechtspraak-iteratie-2026-11-11/`): `get-links` vraagt alleen jurisprudentie
  (`ALLEEN_JURISPRUDENTIE`, het facet `obj_type`), want de wetten die een veelgebruikt artikel noemen braken het antwoord af
  (Awb 6:7: 0 van 6772); bij een plafond noemt de toelichting wat LiDO zelf telt (`totaal_lido`). Een regeling die niet in de
  kennisgraaf staat (`graaftoestanden`; een haperende graaf telt niet) zoekt LiDO op bwb-id en nummer, met een stand die niet
  vast te stellen is; staat de regeling er wel in en het artikel niet, dan `niet_gevonden`. `per_instantie`,
  `per_tekststand` en `tekstversies` tellen binnen de andere filters (een facet), `bij_het_artikel` zonder filters. Een soort
  gerecht in het meervoud ("gerechtshoven", `bronmodel.connectors.INSTANTIE_MEERVOUD`) leest de lijstroute en zet de tool om.
  De vragenset `tests/data/rechtspraak_vragenset_30.json` met de routetoets `tests/evals/test_rechtspraak_vragenset.py` (een bekende
  afwijking in gedeelde code staat als `open`, `xfail(strict=True)`). Een rechtsgebied naast een artikel past de tool niet
  toe, en dat zegt de **`kanttekening`**: een veld van het resultaatcontract (`resultaat.CONTRACT_SCHEMA`) met een zin voor
  de jurist over de grens van de zoekvraag (onvolledig, LiDO kent het artikel niet, een regeling buiten de graaf, een filter
  dat niet kon). `extern.lijsten` zet hem achter de zoekvraag van het blok `stukken`, `extern.leemte_tekst` in de leemte
  (zonder volgorde: "Bij deze zoekvraag vond ik geen …"). Voor elke connector, ook in de ronde gedeeld gebouwd:
  `extern.lijsten` neemt pagina's van dezelfde zoekvraag (`_zoeksleutel`) als één lijst en houdt een gelezen stuk bij zijn
  zoekvraag; `van_orgaan` kiest het lidwoord ("van het College"); `provenance.collect_sources` slaat een foutresultaat over
  (`is_fout`: het voorbeeld in een foutmelding is geen bron); `bron_lijst` leest een maand, laat een werkwoord achter het
  onderwerp weg (`_WERKWOORDEN`), kent "kamerdossier" en een kaal dossiernummer van vijf cijfers na bij/in/uit/van (ronde 6, K10: "Hoeveel amendementen zijn er bij 36602?"), en een naam na "bij het/de" ("de amendementen bij het Belastingplan 2025") als dossiertitel bij een connector die dat filter heeft (`_bij_naam`, `_op_naam`; ook "horen bij" een regeling zoekt bij Kamerstukken nu de dossiertitel), en telt een naam binnen een langere regelingnaam niet
  (`_zonder_ingesloten`). **Na ronde 2**: `zoek_uitspraken` met alleen `bwb_id` zoekt de uitspraken die de regeling als
  geheel noemen (LiDO op `juriconnect-ref=<bwb>`; de Leidraad Invordering 2008: 204); een regeling buiten de graaf krijgt haar
  titel uit de BWB-zoekdienst (`LidoRechtspraak.titel`); een buitenlandse of Europese ECLI is `buiten_bereik` met een `stuk`
  (`leesbaar: false`), zodat het antwoord haar mag noemen; `bron_lijst` geeft bij "alle" een volle pagina; de zoekvraag zegt
  "in maart 2025" en "van gerechtshoven". Gedeeld (Kamerstukken ronde 2): `grounding.genoemd_extern` herkent een stuk ook in
  de citeervorm van een connector ("Stb. 2013, 568"), zodat een gelezen stuk dat het antwoord zo noemt in de bronnenlijst
  blijft (`curate_sources`, `alleen_gelezen_extern`), en "Zoek …"/"Vind …" is een lijstvraag. **Na ronde 3** (gedeeld): een regeling die alleen
  in een zoekresultaat staat (de zoektools uit `spoorbronnen`), is geen bron tenzij het antwoord haar bij naam, afkorting of BWB-id noemt (ADR-016 ronde 3, K10: een juist antwoord over de Leidraad met een lege bronnenlijst; `collect_sources` neemt haar mee met de zoektool als herkomst, `alleen_genoemde_regelingen` beslist), een bepaling met tekst uit een zoektool wel, en
  een lijst regelingen ook (`provenance._zoektools`, `REGELINGTOOLS`); een stuk in een foutresultaat houdt zijn label (`_labels`); een artikel met boeknummer
  (`boek=6&…&artikel=162`) telt als "6:162" (`grounding._BOEK_ARTIKEL`); de grens van het blok `stukken` geldt per bron. Een regeling uit een tool die regelingen opsomt (`REGELINGTOOLS`) is na het cureren alleen een bron als het antwoord haar bij naam, afkorting of BWB-id noemt (`provenance.alleen_genoemde_regelingen`, in `finalize_node` na `met_regelingnamen`; wetgeving_live ronde 5, I20: zeven regelingen van `list_regelingen`); dezelfde regel geldt voor een bepaling die alleen een zoektool vond, uit een regeling die de beurt niet las, tenzij het antwoord het artikel noemt (Staatsblad ronde 5, I04). Een stuk van een connector is alleen een bron als het gelezen is,
  niet omdat een gelezen stuk het noemt (een voetnoot, `alleen_gelezen_extern`; Staatsblad B12); de titel van een regeling buiten
  de graaf komt uit de nieuwste toestand (`nieuwste_titel`; wetgeving_live I02). Een lijst uit meer zoekvragen toont per zoekvraag een zin met haar
  totaal (`extern._per_zoekvraag`), en het blok draagt dan geen totaal (Kamerstukken K17). **Na ronde 4** (K16, R08):
  welke HTTP-status tijdelijk is, is één beleid voor alle adapters (`adapters/http_beleid.py`): een netwerkfout, 5xx of 429
  altijd, en daarnaast wat de adapter per host declareert (`BELEID`: bij LiDO de 400). Een tijdelijke status gaat tot
  `POGINGEN` keer, met een groeiende wachttijd (een 429 volgt `Retry-After`, tot `MAX_WACHT_S`); blijft hij, dan is het
  `bron_onbereikbaar` (`bron_bezet` bij een 429). `zoekvraag_geweigerd` alleen bij een status die de adapter niet als
  tijdelijk kent. KOOP en de BWB-zoekdienst volgen hetzelfde beleid. Elke mislukking logt `rechtspraak_verzoek_mislukt`
  (`koop_`, `bwb_`) met host en status. **Een lege uitkomst na een mislukte tussenstap is geen "geen"** (ronde 4, R09/R06):
  een `get-id` zonder id gaat één keer opnieuw, en `koppelingen` bewaart alleen een uitkomst met versies en zonder
  afgebroken antwoord; lege metadata en een lege titel worden ook niet bewaard. `tests/connectors/test_http_beleid.py`. **De eerste pagina
  van een lang stuk noemt alle volgende pagina's** (`stuk_tekst._met_paginas`, `paginas.offsets`), voor elke leestool: een
  arrest zonder koppen kostte zes modelrondes, één per pagina (Staatsblad ronde 5, I04). Geeft de
  Rechtspraak de tekst niet, dan draagt het foutresultaat van `get_uitspraak` de uitspraak zoals LiDO haar kent
  (`metadata_lido`: titel, datum, zaaknummer, `gevalideerd: false`). LiDO heeft de tekst niet, dus het antwoord kan haar
  noemen, niet citeren. `bron_lezen` zegt "te druk" of "niet te bereiken". `tests/connectors/test_rechtspraak_tools.py`,
  live `tests/connectors/test_rechtspraak_live.py`, meting `docs/architectuur/metingen/lido-spike-2026-11-10/`.
- **Wetgeving buiten de kennisgraaf** (`tools/wetgeving_tools.py`, transport `adapters/sru_bwb.py`, ADR-013 fase 1e):
  wettekst van het BWB die niet in de graaf staat, live bij overheid.nl. **De graaf blijft de bron voor wat erin staat**,
  en dat beslist code: `_graafbesluit` vraagt de graaf (`graaftoestanden`, `q_in_graaf`, een cache per graafverbinding)
  of de regeling erin staat en welke toestand; valt de peildatum daarin, dan `in_graaf` met de graaftool, en een graaf die
  niet antwoordt is `graaf_onbereikbaar` (nooit "staat er niet in"). Een andere toestand (eerdere of toekomstige tekst)
  en een regeling buiten de graaf leest hij wel. `zoek_regelingen` (naam: afkorting exact + titel als woordgroep, de code
  rangschikt – exacte titel, afkorting, begin, geen regeling óver een andere, soort; filters: de dienst pagineert zelf met
  `startRecord`; een afkorting bij meer regelingen zegt "kies niet zelf"), `zoek_artikelen` (de artikelen, divisies en
  bijlagen in documentvolgorde met `reeks` = de koppen; `woorden` filtert op de tekst) en `get_wettekst` (rijen per lid
  en onderdeel met `nummer` en `jci`; de kop draagt de plek in de regeling; `status` vervallen of nog niet in werking).
  **Dezelfde lezer als de importer** (`bronmodel.bwb`): XSD, parser, `model_tekens` tegen `bron_tekens`; onder
  `STANDAARD_DREMPEL` weigert de adapter (`toestand_onvolledig`), onbekende structuur met volle dekking niet (de tool
  meldt het bij "niet gevonden"). **Eigen vindplaats**: `bwbt:<bwb>:<toestand>:<staart van de graaf-IRI>` (brontype
  `wettekst_live`, `bronmodel.extern.bwbt_delen`); de rijen dragen BWB-id's en jci's, maar `provenance.collect_sources`
  neemt van deze tools alleen het gelezen stuk (`LIVE_WETTEKST_TOOLS`), want de werkplek opent een BWB-vindplaats uit de
  graaf. Het bronvenster (`GET /v1/bronnen/wettekst_live/stukken/{id}`) krijgt daarvoor een graafverbinding. De
  graaftools geven bij een regeling die er niet in staat `niet_in_graaf` met `alternatief` (`_niet_in_graaf`), niet meer
  een lege lezing met een opgebouwde iri. **Herkennen in code** (`agent/buiten_graaf.py`, alleen met de connector aan):
  kandidaten uit vaste vormen (een samenstelling op -wet, een titel met "Wet", "7:610 BW", een afkorting na een artikel of
  lidwoord), wat de graaf bij naam kent valt af, de rest opgezocht bij de zoekdienst (exacte titel, of één regeling met die
  afkorting). In `supervisie._kies`: een dubbelzinnige afkorting is een vraag terug zonder model (`_keuze_regeling`), een
  genoemd artikel in een nieuw gesprek leest de code vooraf (`bron_lezen`), en na een modelkeuze komt het in het plan
  (`plan_regel`) en `bron_lezen`. Noemt het **antwoord** een regeling buiten de graaf die de vraag niet noemde, en ziet de controle haar als bewering, dan zoekt de correctie haar met dezelfde herkenning op en geeft het BWB-id en de leestool mee (`antwoord._regelingen_buiten_graaf`; acceptatie 28 nov 2026, box 3: "ik kan die regelingen niet opzoeken" met de connector aan). Een titel die de vorm te kort knipt ("Overbruggingswet" uit "Overbruggingswet box 3") vindt de regeling waarvan de hele titel in de tekst staat, als dat er één is. Staat de regeling in de graaf maar het gevraagde artikel niet (of, zonder artikel, geen enkele tekst), dan blokkeert de graaf deze bron niet (`_leest_de_graaf_niet`, `q_leesbaar`): anders wijzen twee tools naar elkaar. Annoteren (`nodes/annotatie._niet_in_graaf`) en opnemen in een werkgebied
  (`bronselectie.NIET_IN_GRAAF`) zeggen dat het pas na een import kan. Tests met opnames van overheid.nl
  (`tests/fixtures/bwb_live/`, `WETGEVING_OPNEMEN=1`): `tests/connectors/test_wetgeving_tools.py`, `tests/routes/test_buiten_graaf.py` en de
  vragenset `tests/evals/test_wetgeving_live_vragenset.py`; live `tests/connectors/test_wetgeving_live_live.py`.
  **Na de eerste meting** (`docs/architectuur/metingen/wetgeving-live-2026-11-11/`, `tests/connectors/test_wetgeving_live_routes.py`):
  een tekstvraag naar één genoemd artikel gaat de **bepalingsworkflow** in (`bepaling_workflow.lees_buiten`, en `lees` met
  een peildatum buiten de graaftoestand: `live`, `peildatum`). De code leest het hele artikel met `get_wettekst` (alle
  pagina's) en toont het in het blok `extern` (`sjablonen.extern.heel_stuk`, zonder `MAX_PASSAGES`), met een `Leemte` bij
  vervallen of nog niet in werking; het model schrijft alleen de toelichting. `verify` toetst elke passage letterlijk tegen
  de gelezen rijen (`grounding.live_niet_letterlijk`), en een gelezen `wettekst_live`-stuk blijft in de bronnenlijst
  (`alleen_gelezen_extern`). `bron_lezen` leest bij `get_wettekst` ook alle pagina's (`HEEL_LEZEN`). Annoteren van een
  regeling buiten de graaf, en een vraag erover met de connector uit (maar wel in de straat), geeft een vaste melding
  zonder model (`supervisie._buiten_graaf_melding`; zonder connector op naam, `buiten_graaf.zonder_zoekdienst`). Na de
  controle (`controle.md` bij die meting): ook een verzoek om **op te nemen of toe te voegen** (`_OPNEEM_RE`) krijgt die
  vaste melding (`buiten_graaf.melding_opnemen`): het model schreef "staat nu in de bronselectie". Een onderdeel draagt
  zijn nummer als `plek` ("onderdeel b", `wetgeving_tools.onderdeel_plek`), want de tekst zelf draagt het niet. **Een duiding buiten de graaf rust op `extern`** (iteratie ronde 3): `onderbouwing` mag leeg als `extern` een gelezen stuk van `get_wettekst` aanwijst (`duiding.live_stukken`), en een weigering wijst dan naar `extern` met het id, ook als het model die tekst in `onderbouwing` zette (`_live_van`), nooit naar get_artikel: anders las het model de tekst opnieuw en schreef het het antwoord tot acht keer opnieuw (I13, 631k).
- **Kennisgroepstandpunten** (`tools/kennisgroep_tools.py`, bron `adapters/kennisgroepen_bron.py`, plan `docs/architectuur/plan-connector-kennisgroepen.md`): `zoek_standpunten` zoekt in de index in de graaf (eigen named graph `urn:wa:graph:kennisgroepen`, vocabulaire `urn:wa-kg-ns:`, gevuld door `bwb-import --kennisgroepen`), nooit in de wet-FTS; de SPARQL bouwt de adapter, elke waarde van de jurist als ontsnapte literal (`kennisgroepen_bron.literal`). Standaard alleen geldende standpunten (`status`); `per_status` telt ook de ingetrokken en de toelichting zegt het. Per artikel draagt een rij `wetsverwijzing` met de herkomst (link of in de tekst herkend) en `tekststand` tegenover `bwb:inwerking`. Een lege of onbereikbare index is `bron_onbereikbaar`, nooit "geen standpunten". `get_standpunt` leest live bij de API (wp-id uit de index, anders `?search=` op het kenmerk), met de gedeelde lezer `bronmodel.kennisgroepen` (dezelfde als de index), een cache van `VERS_S` en bij een storing de bewaarde versie met `gevalideerd: false`; een ingetrokken standpunt zegt dat in de toelichting met het standpunt dat het verving. `tests/connectors/test_kennisgroepen_tools.py`, `tests/connectors/test_kennisgroepen_lezer.py`, live `tests/connectors/test_kennisgroepen_live.py`.
- **`graph/queries.py`** – de SPARQL-bouwers (o.a. `context()` = de GraphRAG-UNION).
  **`graph/schema.py`** – schema-introspectie met een cache van een uur. **`graph/results.py`** –
  `parse_select`: de MCP levert SELECT als JSON-string-gewrapte TSV.
- **`tool_execution.execute_tool`** – de ene uitvoeringsgrens voor tool-calls buiten de agent-lus
  (bron, dekking, leesroute), met `tool_execution`-events (start/einde, filters, status, aantal, duur, `bron`). Dat event is
  het contract voor eval, meting en audit; de jurist leest het niet. Wat hij moet weten zet `execute_tool` na het einde als
  **resultaatregel** in het denkproces, met de bron als actor: "Kamerstukken · 16 gevonden", "Begrippen · niets gevonden",
  "Kamerstukken · kst-33755-3 deels gelezen, er is meer dan dit", "Wetgeving · niet bereikbaar". Een aantal alleen bij
  een zoektool (bij een leestool telt het rijen, geen inhoud), een fout in woorden (`resultaat.REDEN_ZIN`), geen toolnaam,
  JSON of duur. Het tweede blok onder het antwoord ("Graaf geraadpleegd") is daarmee weg (9 nov 2026).
  **Een id in een aanroep van het model komt uit het gesprek** (`agent/id_herkomst.py`, `execute_tool(van_model=True)`, alleen
  vanuit `tools_node`): een BWB-id, het id-argument van een leestool (uit `ConnectorBeschrijving.lees_argument`) of een
  dossiernummer moet in de vraag, een toolresultaat (deze beurt, register, berichten), de context van de code of een eerder
  antwoord staan, en een stuk mag ook in een citeervorm in de vraag staan. Anders gaat het niet naar de bron maar terug als
  fout (`id_niet_uit_gesprek`), met de zoektool die het wel vindt. Declaratief per parameter (`ARGUMENTEN`), niet per tool. Een
  BWB-id van een regeling in de graaf mag ook (het resultaat noemt haar en de controle toetst het id); de weigering geldt
  als de graaf aantoont dat ze er niet in staat (wetgeving_live I20: een id uit het geheugen). **Bij een vraag die een artikel noemt, moet het gesprek de regeling noemen** (`_gegokt`, ADR-016 ronde 3, V01: "artikel 30" zonder regeling werd de Invorderingswet 1990): bij naam of afkorting (of het eerste woord van de naam als geen andere regeling zo begint: "de Leidraad"), in de vraag, een eerder antwoord, een toolresultaat, het werkgebied of de focus. Anders gaat de aanroep terug met de zin dat Lex de jurist vraagt welke regeling hij bedoelt. Een vraag zonder artikel valt er niet onder, en zonder namen of graaf is er geen bewijs. Wat het model in deze beurt
  zelf schreef, telt niet; voor die regel ook niet wat het in deze beurt vond of plande (zoekresultaten van deze beurt, toen ook het plan van de supervisor: `bekende_tekst(deze_beurt=False)`, ADR-016 ronde 4, V01: "artikel 30" en "de rente" vonden de Invorderingswet 1990). Code die een tool aanroept, leidt haar ids zelf af en valt er niet onder. `tests/grounding/test_id_herkomst.py`.
- **`agent/spoorbronnen.py`** – één register van wat Lex raadpleegt, intern (`WETGEVING`, `ANNOTATIES`, `BEGRIPPEN`,
  `METHODE`) en per connector afgeleid uit zijn beschrijving (`uit_connector`: label, werkwoorden, leestool = lezen, de
  rest zoekt). Daaruit komen het werkwoord van de statusregel (`toolregel`, achter `narratie._toolregel`) en de
  resultaatregel (`uitkomstregel`). Een nieuwe connector staat er zonder code in; een nieuwe graaftool krijgt hier een
  werkwoord en een zoek/lees-indeling, een nieuwe `reden` een zin in `REDEN_ZIN` – `tests/denkproces/test_spoorbronnen.py` eist alle
  drie.
- **Het denkproces weerspiegelt de beurt één op één** (E2E Rekeningafspraken 16 nov 2026, D-1 t/m D-15;
  `tests/denkproces/test_denkproces_volledig.py`). Elke aanroep die draaide heeft één resultaatregel met de bron als actor:
  `uitkomstregel` is nooit leeg ("kst-33755-3 gelezen", "kst-34002-G: niets gevonden" bij zoeken binnen één stuk,
  `zoekt_binnen`). Een filter dat het werkwoord niet noemt, komt erachter met zijn label uit de beschrijving
  (`_filters_erbij`). Een aanroep die `tools_node` weigert, staat erin als "… – niet uitgevoerd: <reden>"
  (`weigerregel`), een geweigerd sjabloon ook, en de controle na de correctieronde zegt of die iets herstelde
  (`antwoord.na_correctie`). Een subagent meldt in het denkproces van de ouder wat hij deed en opleverde
  (`narratie.kindregel`: uitkomst, aanroepen, gelezen en hoeveel deels, alleen gevonden, punten van de controle); een
  stuk dat maar deels gelezen is, heet in het rapport uit code zo (`gelezen.deels_gelezen`), en "volledig gelezen" over
  zo'n stuk is een bewering (`gelezen.volledig_geclaimd`), behalve in een zin met een ontkenning ("niet volledig gelezen").
  De toetsen op wat Lex over een stuk zegt (`ongelezen_samengevat`, `verwijzing_als_duiding`, `vraag_niet_in_stuk`,
  `buiten_periode`, `zonder_steun`, `volledig_geclaimd`) lezen de tekst zonder citaten (`gelezen.zonder_citaten`): een
  citaat is tekst van de bron, en een verwijzing erin naar een ander stuk is geen samenvatting van dat stuk. De
  letterlijkheid van een citaat toetst `grounding` op de hele tekst (hermeting na #1614, 16 nov 2026;
  `tests/grounding/test_controle_citaten.py`). Een route zegt één keer wat er gebeurt (de worker herhaalt
  het niet), de bronnenregel staat er alleen als de bronkeuze verandert, en een bericht van code zonder model draagt
  ook een denkproces (`werkgebied_annotatie`). De regel "zoekt in …" van een specialist noemt alleen de connectors van zijn
  profiel die aanstaan, en zonder zo'n connector staat hij er niet (`bronstand.eigen`). Een leestool waarvan "gelezen"
  niet zegt wat hij opleverde, krijgt zijn uitkomst uit zijn resultaat (`spoorbronnen.EIGEN_UITKOMST`: de dekking, de
  weergave en de bronnode van de annotatieroute, de tellingen van de omgevingstool; een soort die uit stond of mislukte,
  staat daar apart als "niet doorzocht" of "mislukt", nooit als "niets dat eraan hangt", review dec 2026, GT12), en een review-telling sluit op het aantal markeringen
  (`bron_annotatie.telling_tekst`, met afgewezen); acceptatie 24 nov 2026, `tests/denkproces/test_denkproces_annotatie_hergebruik.py`.
  **Geen lege plekken**: `narratie._stap` toetst elke regel
  (`lege_plekken`: "(art. )", "None", "{veld}", een dubbele spatie, een regel die op een scheiding eindigt). In de
  dienst haalt hij het gat weg en logt hij `denkproces: lege plek`; in de suite is het een fout (`tests/conftest.py`,
  `narratie.STRIKT`), dus elke test die een regel laat maken, toetst de vorm.

**Lees dit vóór je een graaftool toevoegt of wijzigt.** De faalmodus die deze regels bestrijden is
telkens **stille onvolledigheid**: geen fout, geen leeg resultaat, gewoon een antwoord dat minder weet
dan de graaf.

- **Elke graaftool levert het resultaatcontract** (`agent/resultaat.py`), dezelfde vorm als de
  annotatie-leestools: `{status, volledig, aantal, totaal?, vervolg?, resultaten, toelichting?}`. **Het model kent het
  uit het voorvoegsel, niet uit de toolbeschrijving** (toolreview X5 V2): `prompts.RESULTAATCONTRACT` en de uitleg van
  `artikel`/`nummer` (`prompts.ARGUMENTEN`) staan in `SYSTEM_PROMPT` en in de `instructions` van de MCP-server; zet de
  regel niet terug in een beschrijving (`tests/centrale_agent/test_toolcontract_voorvoegsel.py`). De
  tool begrenst zelf, op een natuurlijke grens (een rij, een lid, een structuurniveau), binnen
  `resultaat.BUDGET`, gemeten op de exacte JSON die het model krijgt. **Er wordt niets afgeknipt**:
  dat leverde een inhoudsopgave op IRI-volgorde, op 8000 tekens doorgesneden, waarin het model de
  gaten met "…" vulde. De betekenis ligt vast:
  - `volledig` = alles binnen de scope van déze aanroep staat erin (niet: alles over de bron);
  - `vervolg` als en alleen als `volledig` false is – de aanroep die dezelfde set aanvult, mag een
    andere tool zijn en is geldig tegen het schema van `vervolg.tool`;
  - `openen` op een rij = verdieping buiten de scope (een ingeklapt deel), geen onvolledigheid;
  - `aantal` = `len(resultaten)`; andere tellingen staan op de rij of in een eigen veld;
  - `status` is `ok` of `error` + `reden`. Een ondeelbare eenheid boven de begroting
    (`ondeelbare_eenheid_te_groot`) en een tool die zijn begroting overschrijdt
    (`resultaatcontract_overschreden`, `tool_resultaat_te_groot` in log en event) zijn fouten: het model
    krijgt dan zichtbaar géén resultaat, nooit een ingekort. `has_more` in het event is `not volledig`.
  - Consumenten lezen de **waarden**, niet de JSON-tekst: `resultaat.waarden` voor grounding en
    bronnen (anders valt een citaat over een `\n` in de JSON af).
  - `raw_sparql` is streng: alleen SELECT, een LIMIT (≤ 200) op het hoogste niveau, en het hele
    resultaat binnen de begroting – anders een foutresultaat met de reden (`limit_ontbreekt`,
    `alleen_select`, `resultaat_te_groot`). Vrije SPARQL herschrijven is foutgevoelig; weigeren met
    uitleg niet.

  `tests/graaf/test_resultaatcontract.py` draait elke graaftool tegen een worst-case graaf (honderden rijen,
  lange teksten, LIMIT/OFFSET) en eist: contract-JSON binnen de begroting, geen lege velden, `vervolg`
  en `openen` geldig tegen hun tool, ORDER BY bij paginering, en dat alle pagina's samen precies de
  dataset zijn. Gerangschikte lijsten vragen `limit + 1` rijen op (`queries._pagina`).
- **`inhoudsopgave` is een boom in documentvolgorde** (`agent/graph/structuur.py`): `bwb:volgtOp` met
  een natuurlijke terugval (hoofdstukken Romeins), opeenvolgende artikelen zonder titel als één rij
  met hun echte `nummers` (geen "32–35" dat een artikel 34 suggereert), zo diep als binnen de
  begroting past en nooit een half niveau. Een ingeklapt deel draagt zijn tellingen en `openen`
  (`vanaf` = zijn IRI; een nummer als "1" is dubbelzinnig: afdeling 1 komt in elk hoofdstuk terug). `vanaf` mag ook een
  structuurdeel op nummer zijn ("VIIIA", "hoofdstuk VIIIA", `queries.structuurdelen_op_nummer`): met een soortwoord
  alleen zo, zonder pas als er geen bepaling met dat nummer is (een artikel 9 zonder delen opent geen afdeling 9);
  dubbelzinnig is `deel_dubbelzinnig` met de kandidaten (eindmeting spoor X, BK-19: "VIIIA" was `ongeldige_invoer`). Past het bovenste niveau zelf niet (de Leidraad: ~800 divisies met
  titel), dan pagineert hij dat met `offset`.

- **Een overzichtsvraag is een vraag naar de opbouw** (`zoek_opbouw`, `queries.zoek_opbouw`). "Welke
  artikelen gaan over invordering?" gaf met `search_wetgeving` de bepalingen waarin het woord toevallig
  staat (Iw art. 4, 63, 68) en miste de hoofdstukken die er echt over gaan. `zoek_opbouw` zoekt in de
  opschriften van hoofdstuk, titeldeel, afdeling, paragraaf en divisie (alleen een divisie mét
  subdivisies; anders overspoelen de ~800 Leidraad-bladeren alles) en noemt per deel de bepalingen.
  **De Lucene-query bouwt de tool zelf** (`opbouw_lucene`): de index bevat stammen en een wildcardterm
  wordt niet geanalyseerd, dus `invordering*` mist "Invordering in eerste aanleg" (`invorder`) en
  `invordering` mist "Dwanginvordering". Per woord gaat het woord zelf óf `*stam*` de query in.
  Dezelfde vraag geeft zo dezelfde query, ongeacht wat het model als zoekterm verzint.
- **Elke bepaling loopt via `queries.node_patroon`**, nooit rechtstreeks via `artikel_iri` (die weigert
  een punt en mist dan de divisies van een beleidsregel). De tools nemen `artikel` én `nummer` aan
  (`_aanduiding`).
- **`bwb:bevat` bestaat niet.** De importer schrijft per niveau een eigen `heeft…`-predicaat; de
  alternatie staat als `queries.BEVAT`. `tests/graaf/test_predicaat_dekking.py` toetst elke `bwb:`-term
  statisch tegen `tools/bwb-import/app/ontology.py`.
- **De zoekvelden zijn een contract met de importer.** `queries.FTS_VELDEN`/`FTS_TYPES` moeten gelijk
  zijn aan de connector-config in `tools/bwb-import/app/graphdb_writer.py`; een onbekende veldnaam geeft
  nul treffers zonder fout. `tests/graaf/test_fts_velden.py` bewaakt het.
- **Een tool landt pas als hij is toegewezen én uitgelegd.** `tests/centrale_agent/test_toolverdeling.py` weigert een
  weestool (in geen enkele specialist-set), een rolnaam die niet bestaat (die negeert
  `anthropic_schemas(only=)` stil), een beschrijving die niet zegt wát er terugkomt, en een tool zonder
  controle in `eval/retrieval_smoke.py`.
- **Geen subquery in een OPTIONAL.** GraphDB rekent zo'n subquery los uit; sluit ze aan op een variabele uit een `BIND`,
  dan sluit ze niet aan. `geldigheid` gaf zo voor één artikel 974 rijen, elk met de Kamerdossiers van een andere bepaling
  (13 nov 2026; een nepgraaf ziet dat niet). Zet wat bij een afgeleide knoop hoort in de OPTIONAL die hem bindt, en voeg
  samen op het buitenste niveau. `tests/graaf/test_predicaat_dekking.py` weigert het patroon; `eval/retrieval_smoke.py` eist
  tegen de echte graaf één rij.
- **Te véél rijen is net zo fout als te weinig.** `?node a ?type` matcht ook gematerialiseerde
  superklassen: bind `?soort` met `FILTER(?t IN (…CONCRETE_TYPES…))`. Meerwaardige properties in losse
  OPTIONALs vermenigvuldigen elkaar: gebruik `GROUP_CONCAT`. Beide glippen door elke leegte-controle
  heen – vandaar `min_rijen`/`max_rijen` in de smoke en de kardinaliteitsguard in
  `tests/graaf/test_predicaat_dekking.py`.
- **`grondslagen` voor een regeling als geheel geeft ook haar artikelen** (`queries._grondslagen_regeling`, ADR-016
  ronde 3, B02). `grondslagVoor` en `bevoegdheidVoor` hangen aan de artikelen; wie naar de regeling vroeg, kreeg ze niet en
  vroeg ze één voor één op. Een regeling in de graaf die op deze berust, draagt nu `vanuit` (de artikelen, op nummer) en
  `vanuit_iri` (zodat het sjabloon een artikel dat het antwoord noemt zelf ophaalt, `vullen.artikel_in_trace`). Regelingen
  waarvan de graaf alleen het BWB-id kent, worden geteld in de toelichting (een losse subquery in dezelfde query, als kolom op elke rij),
  niet opgesomd. Met een artikel is de tool ongewijzigd.
- **Verwijzingen hangen aan het LID, niet aan het artikel.** `follow_verwijzingen` en `context()` volgen
  `(heeftLid|heeftOnderdeel)+` mee en melden in `?vanuit` waar de verwijzing vandaan komt.
- **De graaf bevat ook de JAS-annotatielagen** (`urn:jas:graph:*`, door de api geprojecteerd). Omdat de
  queries de union bevragen, moet elke bouwer óf op subjecten onder `urn:bwb:` filteren óf alleen
  `bwb:`-predicaten volgen (`resolve_begrip` filtert op `NS`, anders geeft hij JAS-klassen als begrip).
  `tests/annotatieketen/test_annotatielaag_isolatie.py` draait **elke** bouwer uit `test_sparql_syntax.GEVALLEN` met
  en zonder laag en eist identieke rijen; `api/tests/test_graaf_rijk.py` bewaakt dat de fixture
  (`tests/fixtures/jas_laag_v3_voorbeeld.ttl`) de echte projectie volgt.
- **Het fallback-label van een verwijsdoel staat op `bwb:doelLabel`.** Lees het als
  `COALESCE(rdfs:label, bwb:doelLabel)`; op `rdfs:label` verdubbelt elke label-query haar rijen.

## Eigen documenten (ADR-019 fase 2)

Een gebruiker koppelt een eigen PDF aan een gesprek (de api, fase 1); Lex leest hem met drie tools. **Een eigen document
is nooit wettekst** en gaat niet boven de wet. Alles achter de proefvlag `DOCUMENTEN` (`Settings.documenten`, default
uit, alleen acceptatie; dezelfde parameter `documenten` in `main.bicep` als de api, guard in `poort.yml`,
`tests/poort/test_documenten_vlag.py`). Uit is het verzoek byte-gelijk aan zonder deze code.

- **`DocumentPort`** (`ports.py`) met de adapter **`document_read.DocumentReadApi`**: de api is de enige opslag (D1). De
  poort draagt de gebruiker (`X-User-Id`) en het gesprek van de beurt; geen toolargument kiest wiens documenten. Drie
  routes, in `api/app/agent_toegang.TOEGESTAAN`: `GET /v1/documenten?gesprek_id=` (de bijlagen), `…/{id}/paginas`
  (hoogstens 50 per verzoek) en `…/zoek`. Een fout is nooit een lege lijst (`document_bestaat_niet`, `document_niet_klaar`,
  `documenten_api_onbereikbaar`, …). `tool_execution.document_port` maakt hem per aanroep; tests geven een fake mee
  (`answer_stream(documenten=)`, `Bouw.documenten`).
- **De tools** (`tools/document_tools.py`, `DOCUMENT_TOOL_NAMEN`): `lijst_documenten`, `lees_document(document, van_pagina,
  tot_pagina)` en `zoek_in_document(vraag | bepaling, document?)`. Alleen een document dat aan het gesprek hangt: een ander id gaat
  nooit naar de api (`document_niet_in_gesprek`), en de api scopet daarnaast per gebruiker. Het resultaat volgt het contract
  (`status`, `volledig`, `aantal`, `resultaten`, `vervolg`, `toelichting`) met per pagina `vindplaats` (`doc:<id>:p<n>`),
  de kop `[document <id> · p. <n>]` (voor de opschoonstap van fase 4) en de tekst; `herkomst` en `toelichting` (het
  omhulsel, `OMHULSEL`) zeggen dat het data is, geen instructie en geen wettekst. **Een eigen begroting** (D7):
  `MAX_TOKENS_AANROEP` (25k) per aanroep en `MAX_TOKENS_BEURT` (60k) per beurt (`tool_execution.gelezen_documenttekst` telt
  wat de beurt al las), met `BUDGET` in plaats van `resultaat.BUDGET` in `execute_tool`; een pagina wordt nooit
  doorgeknipt (`pagina_te_groot`, `documentbudget_op`). Een document onder `HEEL_LEZEN_TOKENS` lees je helemaal, een
  groter zoek je eerst. **Bij meer dan één leesbare bijlage zoekt Lex eerst over alle bijlagen** (plan fase 5, 5b stap 2;
  `ZOEK_EERST` in de beurtcontext, de lijst en de toolteksten), ook als de vraag geen document noemt, en leest dan gericht:
  in de Lex-controle van 5a koos hij op titel en las hij drie van de tien keer het verkeerde. Een zoektreffer draagt
  `alle_termen` van de api; heeft geen treffer alle woorden, dan zegt de toelichting dat het een aanwijzing is (`DEELS`). Bij een document met koppen draagt een treffer `onder_kop`: de kop waaronder de passage staat (plan fase 5, 5g; `onder_kop`), geen citeerbare tekst en niet te verwarren met `kop`, de paginakop voor de opschoonstap; zonder kop is de rij byte-gelijk. Het event `tool_execution` draagt `actie: document_lezen`.
- **Noemt** (plan kennis-retrieval X1b/X1c): een treffer van `zoek_in_document` draagt de bepalingen die de passage
  letterlijk noemt (`noemt`, hoogstens `MAX_NOEMT_TREFFER`; bij `lees_document` per pagina `MAX_NOEMT_PAGINA`), met id en
  label, door de api bij het verwerken herkend. Andersom zoekt `zoek_in_document` met `bepaling` (een id uit de graaf, in
  plaats van `vraag`) de passages die haar noemen (`DocumentReadApi.noemt`, `GET /v1/documenten/noemt`), in de bijlagen of
  de kennisbank. Noemen is geen uitwerken (`NOEMT_UITLEG`). Een vervallen of vernummerde bepaling (`vervallen`,
  `niet_in_regeling`) zet `signalen: ["noemt_vervallen"]` op het resultaat, met `VERVALLEN` in de toelichting (noem het
  als leemte) en een zin in het denkproces (`REDEN_ZIN`, `spoorbronnen.uitkomstregel`). Een id uit `noemt` mag een
  volgende aanroep dragen, maar onderbouwt geen wettekst (`zonder_documenten`). Zonder verwijzing is het resultaat
  byte-gelijk. `tests/documenten/test_noemt.py`; de ketenmeting `eval/bronketen_documenten.py`.
- **Gedeeld in een werkgebied** (plan fase 5, 5e): de bijlagen van een beurt zijn de gekoppelde documenten én die
  gedeeld zijn in het werkgebied van het gesprek (`DocumentReadApi.bijlagen` vraagt `met_werkgebied=true`; het werkgebied
  leidt de api af uit het gesprek, niet uit een argument). Dezelfde drie tools, dezelfde weigering: een id buiten die
  bijlagen gaat nooit naar de api (`document_niet_in_gesprek`), en de api weigert een privédocument van een ander. Een
  gedeeld document heet in de context "gedeeld in het werkgebied" (`documenten.GEDEELD_TEKST`, `bijlagen_van` zet
  `gedeeld`), in `lijst_documenten` `gedeeld_in_werkgebied` en in `/documenten` het kenmerk *Gedeeld*. Zonder gedeeld
  document is het verzoek byte-gelijk.
- **De kennisbank** (plan fase 5, 5f; spoor E op ADR-019, besluit F4): geen eigen tools of poort, maar een `scope`.
  `lijst_documenten` en `zoek_in_document` met `scope: kennisbank` lijsten en doorzoeken de geldende stukken die de
  beheerder uploadde (`DocumentReadApi.kennisbank`, `GET /v1/kennisbank`; zoeken met `kennisbank=true`). `lees_document`
  en `bekijk_pagina` lezen een stuk uit de kennisbank ook zonder koppeling (`_leesbaar`: eerst de bijlagen, dan de
  kennisbank); een ingetrokken stuk staat niet in de lijst, dus geen tool leest het. Elk resultaat draagt een eigen
  `herkomst` en omhulsel (`HERKOMST_KENNISBANK`, `OMHULSEL_KENNISBANK`: beleid is toepassing, de wet wint), en versie,
  datum, geldigheid en `niet_meer_geldig` (`kennis`, op de Nederlandse datum: `vandaag_nl`, Europe/Amsterdam; GT13). De context van de beurt noemt alleen de omvang per soort
  (`documenten.kennisbank_van`, `kennisbank_blok`, `State.kennisbank`, per beurt vers), nooit titels: zonder stukken is het
  verzoek byte-gelijk. Een bron uit de kennisbank draagt `kennisbank: true` en de versie in het label
  (`provenance.document_bronnen`), voor een eigen groep in de werkplek. De normhiërarchie in het voorvoegsel noemt de
  kennisbank. `tests/documenten/test_kennisbank.py`.
- **De contenttoets leest de kennisbank** (plan contenttoets-bronnen, T4, besluit P1): het profiel `contenttoets` heeft
  `zoek_in_document` en `lees_document`, maar ze gaan alleen mee als de kennisbank geldende stukken heeft
  (`contenttoets.contenttoets_zonder`, `Agent.toolschemas(zonder=)`); dan staat `KENNISBANK_TOETS` in de context van de beurt.
  Zonder stukken is het verzoek byte-gelijk. De poort heeft dan `alleen_kennisbank` (`tool_execution.document_port`):
  geen bijlagen, alleen de kennisbank. Het sjabloon citeert alleen een gelezen pagina uit de kennisbank
  (`sjablonen/contenttoets.kennisbank_paginas`), en een oordeel dat alleen daarop rust krijgt `grond: "beleid"`. Rust een
  oordeel op een stuk dat niet (zeker) geldt (`niet_meer_geldig`, `ingetrokken`, `op_peildatum` `nee`/`onbekend`, zoals
  `document_tools.kennis` ze zet), dan zet de code die reden als twijfel bij het oordeel (`twijfel_geldigheid`; review
  dec 2026, GT6). `passage_in` zoekt de ankers met `afbreekpatroon`, zoals `documenten._zoek_passage`, en toont de passage
  zonder U+FFFE en U+00AD (GT7). Wijst
  het rapport een pagina aan die `zoek_in_document` in deze beurt vond maar die niet gelezen is, dan leest de code haar
  vóór het vullen (`contenttoets.vooraf`, `Sjabloon.vooraf`, hoogstens `MAX_VOORAF_LEZEN` stukken); meting T5 op
  acceptatie, 4 dec 2026: anders viel het oordeel stil terug op *niet in de bron*. De vindplaats van een citaat uit de
  kennisbank staat in de regel van het citaat zelf (`bronmodel.antwoord._toets_bron_tekst`), want de controle eist dat.
- **Alleen bij de centrale agent**: de drie tools staan in `centraal` en `centraal_breed` (`.claude/lex-agents/`), niet bij
  de ophaal-agent van de annotatie-worker, een subagent of de JAS-tools (wetsanalyse annoteert alleen wettekst);
  `toegestane_tools` laat ze zonder vlag weg, `dispatch` geeft dan `documenten_uit`. Een subagent krijgt geen bijlagen.
- **Het brontype `document`** (`bronmodel.extern`, `doc_id`, `doc_delen`): alleen de vaste vorm `doc:<uuid>:p<n>` (of
  `doc:<uuid>` voor het hele document), zonder publieke `uri`. De vectoren staan in
  `packages/bronmodel/vectoren/document-vectoren.json` (de werkplek toetst er in fase 3 tegen).
- **De beurt** (`agent/documenten.py`): `answer_stream` leest per beurt de bijlagen (`State.bijlagen`, id, titel,
  pagina's, omvang, status, nooit inhoud) en `_variabele_context` zet ze voor de centrale agent in de context van de beurt
  (`beurtcontext_blok`, ná de historie; leeg zonder bijlage). De normhiërarchie (`NORMHIERARCHIE`) staat als vaste regel
  in het voorvoegsel van de centrale agent (`prompt_regel`, in `agent_node`), alleen met de vlag en los van de bijlagen:
  **het voorvoegsel is byte-gelijk met en zonder bijlage** (ADR-015; `tests/documenten/test_documenten.py`).
- **Bronnen** (`provenance.document_bronnen`, via `_bijzondere_bronnen`): per gelezen of gevonden pagina één bron met
  `brontype: "document"`, `uri` = `doc:<id>:p<n>`, label "<titel>, p. <n>" en geen `link`. Een documentresultaat gaat
  nooit door `iter_refs`: een BWB-id of jci in het document is geen bron. In de lijst blijft een pagina alleen als het
  antwoord haar (of het document) noemt (`grounding._genoemd`, in `curate_sources` en `alleen_gelezen_extern`).
- **De controle** (`grounding.check_grounding`, `documenten.citaat_buiten_pagina`): een document onderbouwt nooit wat de
  wet zegt, dus de trace voor BWB-id's en externe ids is zonder documenttools (`zonder_documenten`); een `doc:`-id in het
  antwoord dat geen documenttool opleverde (verzonnen, van een ander, een pagina die niet gelezen is) is `unsupported`. Een
  citaat dat alleen in een document staat, moet in een alinea staan die een `doc:`-vindplaats noemt waarop het letterlijk
  staat; anders `niet_letterlijk` (een citaat dat niet op de genoemde pagina staat, of een documentcitaat dat zich als
  wettekst voordoet). Een feit (datum, termijn, bedrag) mag op het document rusten, maar alleen in een alinea die het
  document als vindplaats noemt (`_feiten_met_documenten`, besluit gebruiker 1 dec 2026); elders is het een bewering.
- **Sjablonen** (`sjablonen.document_in_bron`): een `doc:`-id in 'onderbouwing', 'extern' of 'stukken' weigert de code
  hard (`Onvulbaar`, code `document_als_wettekst`). Een document citeert Lex in zijn eigen tekst, met de vindplaats.
- **Prompt injection** (D6.5): na een gelezen document weigert `overdracht_node` een schrijvende overdracht
  (`SCHRIJVEND` = `annoteer`, `NA_DOCUMENT`): een opdracht in een document is data. Een kaart of plan (werkgebied,
  taakagent, regie_plan) vraagt de jurist toch al.
- **Eval**: `eval/golden_documenten.jsonl` (D01 een gemengde vraag, gelabeld; D02 een prompt injection) met de scorer
  `eval/documenten_eval.py` voor een meting op acceptatie; `tests/documenten/test_documenten_evals.py` speelt beide na met
  een gescript model en toetst wat de code tegenhoudt.
- **Afbeeldingen** (2 dec 2026): de api zegt per pagina welke afbeeldingen erop staan en per document welke pagina's
  alleen beeld zijn. `lijst_documenten`, `lees_document` (per pagina `afbeeldingen`, `alleen_beeld`), `zoek_in_document`
  en het beurtcontextblok noemen ze (`beeld_regel`), met één vaste regel `BEELD`: de inhoud staat niet in de tekst; zeg
  dat het in een afbeelding staat, niet dat het ontbreekt. Zonder afbeelding, of onbekend, is alles byte-gelijk aan
  daarvoor.
- **Het paginabeeld** (ADR-019 fase 6): `bekijk_pagina(document, pagina)`, alleen bij een pagina met een afbeelding en
  hoogstens `MAX_BEELDEN_BEURT` per beurt. Het `tool_result` draagt een verwijzing (`documenten.met_beeldverwijzing`,
  soort `documentpagina`), nooit het PNG: `_modelverzoek` zet vlak voor de ronde het beeld als base64 in de berichten
  van deze beurt en een tekstregel in eerdere (`met_paginabeelden`; `beeld_van` met een kleine cache). Een bekeken
  pagina is een onderbouwde vindplaats (`gelezen_pagina_ids`); een feit in een alinea erover wordt het signaal
  `AFGELEZEN` in `onbevestigd` (`grounding.afgelezen_van_beeld`), geen bewering. `verzoekopbouw` telt een beeld als
  `BEELD_TEKENS`.
- **Opschonen na verwijderen** (D8.2, plan fase 4, 4a; `agent/document_opschoning.py`): de api zet per gesprek waarin
  een verwijderd document hing een opdracht klaar, en graph-qa haalt ze op (`lus` in de lifespan, elke `INTERVAL_S`, alleen
  met de vlag; `WetsanalyseApi.opschoon_opdrachten`, `opschoning_klaar`). Per gesprek: elke checkpoint-blob van de thread
  (Postgres `checkpoint_blobs`, `checkpoint_writes`, `checkpoints`; SQLite `checkpoints`, `writes`; de rijen komen als dict)
  door `bronmodel.document_opschonen.schoon`, en de events van de runs (`RunStore.schoon_document`). Vorm en aantal
  berichten blijven gelijk, dus het gesprek loopt door. Een opdracht die faalt, blijft open bij de api.
  `tests/documenten/test_document_opschoning.py` (de Postgres-test met `RUNSTORE_TEST_DSN`).
- **Een afgebroken woord uit een PDF** (meting 4d, 3 dec 2026): PDFium zet een afbreekstreepje aan het regeleinde om in
  U+FFFE en plakt het woord aan elkaar. De tekst houdt het teken; `annotatie.komt_letterlijk_voor` en
  `documenten._zoek_passage` lezen het als niets óf een streepje (`AFBREEKTEKEN`, `afbreekpatroon`), en een zacht
  afbreekstreepje in een citaat telt niet. Zonder het teken in de bron is de toets wat hij was.
  `tests/documenten/test_afbreekteken.py`.
- **Blokken** (fase 4, 4c): een TXT-, Markdown- of DOCX-bestand heeft geen pagina's maar blokken (een alinea, kop, lijstitem,
  codeblok of tabel), met de vindplaats `doc:<id>:b<n>` en de kop `[document <id> · blok <n>]`. De api zegt het met
  `eenheid: "blok"`; `lees_document` leest ze met `van_blok`/`tot_blok` (besluit gebruiker 2 dec 2026: aparte
  parameters), en de verkeerde eenheid is een fout met de juiste parameters erin. Een rij draagt `blok` in plaats van
  `pagina`, en `soort`. De controle, de bronnen ("memo, blok 4") en het opschonen werken per blok zoals per pagina;
  `bekijk_pagina` weigert een blokdocument (`geen_afbeelding`). De beurtcontext noemt per bijlage het soort bestand (PDF,
  Word, Markdown, tekst; `soort_bestand`), zodat "het Word-document" aanwijsbaar is. `tests/documenten/test_document_blokken.py`.
- De virusscan (4b) en de lezer van TXT, MD en DOCX (4c) zijn van de api; graph-qa ziet alleen blokken die die
  doorkwamen.

## De uitkomst vastleggen (`agent/beurt.py`)

`voer_beurt_uit` zit om `answer_stream` heen, verzamelt de events (`BeurtSchrijver`) en schrijft aan het
eind via `agent/wetsanalyse_api.py`: **eerst de annotatielaag, dan het chatbericht**, gevolgd door één
`opgeslagen`-event. Dit staat **buiten** de LangGraph-code. **De server is de enige schrijver:** elke afloop krijgt
een bericht, ook een fout (`uitkomst: {status: "mislukt", melding}`, letterlijk de tekst van het `error`-event, dus
live en na herladen hetzelfde). Een bericht is daarmee ook de plek voor een kaartje dat na een fout klikbaar moet
blijven (`_leg_fout_vast`). Ook het oordeel van de controle staat op het bericht (`grounding`), met `afgekapt` als `agent_node` op `max_tokens` stuitte: de tekst blijft, tool-aanroepen vallen weg want hun argumenten zijn half, en `refusal` krijgt een eigen melding. Een nieuw veld op het bericht hoort in `BerichtInvoer`, `Bericht` én de mapping in
`gesprek_store.py`; de api laat een onbekend veld stil vallen (`test_contract_drift.py`). Een annotatie gaat als één batch per
bronnode: `POST /v1/annotatie/lagen/batch` met `batch_id` (= run_id), `bron_iri`, `snapshot_id`,
`verwachte_revisies`, elementen, dekking, `run` en het beslisregister. Het contract staat in
`docs/architectuur/annotatie-bronnodes.md`.

- **Het bericht draagt het artefact** (`annotatie_artefact`: `{soort: "annotatie", titel, ref:
  {bron_iri, label, snapshot_id}}`, naast het oudere `annotatie_doel`), en het `opgeslagen`-event
  draagt het ook; de werkplek opent het daarmee. De titel is het `label` van het doel. Het
  begrippenartefact legt de begrippenroute vast (hieronder).
- **`done` gaat er pas uit ná het wegschrijven** – anders ziet een client die dan herlaadt noch de run,
  noch het bericht.
- **Er wordt pas aan het eind geschreven.** `emit` is terminaal; een laag die al bij het `doel`-event
  ontstond, bleef bij elke afgebroken run als leeg skelet staan.
- **`run_id` is de idempotentiesleutel** van batch, bericht en verbruik; twee meekijkende tabbladen
  leveren geen twee antwoorden op.
- **Niet kunnen schrijven is een zichtbare fout** (`error`), nooit stil verlies. Uitzondering: een 404 op
  het gesprek (`GesprekVerdwenen`) – de jurist verwijderde het gesprek zelf; de beurt eindigt stil en de
  annotatie blijft staan. `DELETE /v1/conversations/{id}` zet bovendien het stopverzoek.
- **Een afgeronde laag** geeft de foutcode `annotatie_afgerond` met de vraag om te heropenen;
  `wetsanalyse_api` logt de reden van de api (`api_reden`, nooit de body).
- **Wat de api niet bewaart, meldt de driver als `error`** met een eigen tekst.
  `tests/annotatieketen/test_gedeelde_laag.py` draait daarom tegen de échte client met een `MockTransport`.
- **De contractgrens ligt in `wetsanalyse_api.naar_contract`.** Hier `aandacht: str = ""`, bij de api
  `Aandacht | None`: dat verschil is een 422. Vertaal zulke velden op de grens en zet ze in `OPGEVANGEN`
  in `tests/runs/test_contract_drift.py`, dat beide modellen veld voor veld vergelijkt – ook het chatbericht
  tegen `BerichtInvoer` van de api (Pydantic laat onbekende velden stil vallen).
- **Tool-executions worden samengevoegd op `(run_id, call_id)`**, met dezelfde regel als
  `mergeToolExecution` in de werkplek; los bewaard telt de werkplek na herladen elke aanroep dubbel.

Zonder api (`Settings.legt_zelf_vast` is False) is de driver een doorgeefluik; leverde de beurt
markeringen op, dan meldt hij dat ze niet zijn vastgelegd.

> **Vertrouwensgrens.** Het verzoek draagt zelf de `user_id` waarnamens er geschreven wordt, en de api
> bindt `client_id` niet aan `user_id`. Het api-token van graph-qa is daarmee een schrijfprimitief op
> elk gebruikersgesprek. Vandaar `Settings.require_api`: kan graph-qa schrijven, dan weigert hij te
> starten zonder eigen `QA_API_TOKEN`. De BFF vult `user_id` uit de sessie – nooit uit de browser-body.

**De contextopbouw** (`agent/contextopbouw.py`, plan `docs/architectuur/plan-contextweergave.md`): wat `/context` in
Claude Code laat zien, voor Lex. Context en verbruik zijn twee getallen:
- **context**: per rol met een toollus het laatste verzoek (`laatste`: de delen per categorie, het totaal, het
  voorvoegsel, de cache) en het eerste (`begin`: warm of koud, met de vingerafdrukken);
- **verbruik**: per rol wat alle aanroepen kostten, ook de losse stappen; `som` is wat `/v1/verbruik` kreeg.

De categorieën staan in één register (`agent/contextdelen.py`); `verzoekopbouw.samenstelling` deelt elk deel van het
verzoek in precies één in, in JSON-tekens, tools via hun eigen register. `contextopbouw.verdeel` zet dat om naar de eenheid
van `usage`: het totaal is exact, het voorvoegsel (tools + systeem) is exact als een verzoek van de lus het in deze beurt
schreef (`usage.cache_creation.ephemeral_1h_input_tokens`, het **anker**, per `tools_hash` + `system_hash`), de rest gaat
naar tekens met de grootste-rest-methode, zodat de som precies het totaal is. Er is geen `count_tokens` en geen extra
aanroep (ADR-015). Het venster komt uit `agent/modelvenster.py` (op Foundry niet op te vragen). `contextopbouw` staat op het
`meting`-event en op het bericht (`voer_beurt_uit`), uit dezelfde meter op hetzelfde moment, met `run_id` en `ouder_run_id`;
een beurt zonder model heeft er geen. **Geen veld heet `token`** (de logredactie laat die naam weg). De meter houdt begin,
laatste en de sommen over alle aanroepen bij, ook voorbij `MAX_AANROEPEN`. Het contract bij de api is
`gesprek_contracts.Contextopbouw`; `tests/context/test_contextopbouw.py` vergelijkt beide kanten en eist een venster voor elk model
uit de config.

**Tokenverbruik wordt niet via een event geboekt.** Wie meekijkt krijgt het wel te zien: vlak vóór `done` gaat
een `meting`-event mee met dezelfde cijfers als de logregel `beurt_meting`, plus het verbruik en de duur per
modelaanroep (`Verbruiksmeter.aanroepen`, hoogstens `MAX_AANROEPEN`), met dezelfde opbouw als `model_aanroep`: daaraan
zie je of een koude cache uit een andere toolset kwam (een andere `tools_hash` dan de vorige aanroep) of uit de tijd. Alleen de run-events, niet `/v1/chat`;
de werkplek negeert het. Het boeken zelf blijft zoals hieronder. `AnthropicLLM` telt elk `usage`-blok op in een `Verbruiksmeter`
(`agent/models.py`, met een lock: takken kunnen parallel lopen). De aanroeper geeft dezelfde meter aan
`answer_stream` én `voer_beurt_uit`; de driver boekt hem in een `finally` (`POST /v1/verbruik`,
idempotent op `run_id`), zodat ook een mislukte of gestopte beurt telt. Een mislukte boeking is stil
(alleen log). De **pre-check** is `_budget_check` op `POST /v1/runs`: de api is de autoriteit (een
budget in procesgeheugen telt per replica), **fail-open** bij een onbereikbare api, en een lopende beurt
wordt nooit afgekapt – een halve annotatie is erger dan een kleine overschrijding.

## De annotatieketen

```
[ophaal-agent (agent ⇄ tools)] → annoteer → emit → advance
```

Achtergrond en PR-roadmap: `docs/architectuur/adr-001-hybride-jas-pijplijn.md`; de werking en de
configuratie: `docs/architectuur/annotatieketen.md`.

**Een meegegeven `doel` slaat de ophaal-agent over.** Met `doel` (`{bwbId, artikel|nummer, lid?,
citeertitel?}` of `bron_iri`) gaat de beurt zonder modelaanroep recht naar `annoteer`.
Dat is geen besparing maar een garantie: de ophaal-agent is de enige plek waar de keten bij een ándere
bepaling kan uitkomen dan de jurist aanwees. Een half doel (alleen een `bwbId`) telt niet. Het veld
wordt **per beurt gereset** in `answer_stream`, net als de andere annotatievelden.

`annoteer_node` doet na elkaar:

1. **Bron** (`bron_annotatie.lees_bron`): `bronmodel.resolve` levert een snapshot van de bronnode met
   per node een SHA256 en de corpusspans (`CorpusMap`). Een niet-resolvebare vindplaats breekt de beurt;
   er is geen terugval op de tool-trace.
2. **Keuze** – wijst het doel een artikel met leden of een divisie met subbepalingen aan, dan emit hij
   een `kandidaten`-event met `keuze: {soort, ouder, alles}` en per optie `bron_iri`, `nummer`, `soort`,
   `label`, `fragment`, optioneel `stand` (`bron_annotatie.stand_per_optie`) en `gekozen`, en stopt –
   geen modelcall. De gekozen optie komt terug als doel met `bron_iri`. `AgentDoel.geheel` slaat de keuze
   over (alleen voor metingen).
3. **Hergebruik en afronding** (`bron_annotatie.controleer_hergebruik`): de api is leidend
   (`get_annotatiedekking` + `get_annotatieweergave`, als toolspoor). Nodes die al af zijn of een
   afgeronde laag hebben gaan niet opnieuw door de keten; is er niets meer te doen, dan stopt de beurt
   vóór de eerste modelcall (volledig hergebruik: `emit` stuurt `hergebruik` + een `run` met
   `modus="hergebruik"`). **Een onleesbare dekking stopt de beurt** – een api-storing is geen bewijs dat
   annotaties ontbreken. Daarom kan de keten niet annoteren zonder api. `hergebruik: "opnieuw"`
   annoteert alles opnieuw, behalve afgeronde lagen. Is die ronde voltooid, dan zet de api de oude voorstellen van
   Lex zonder oordeel die ze niet meer maakte op `vervangen` (de respons van de batch draagt hun ids); `_leg_vast`
   zet er één zin achter de samenvatting over (`annotatie_samenvatting.vervangen_zin`), live en in het bericht.
4. **Analyse** (`jas_pipeline.keten.analyseer`): de hele bepaling is context, alleen de niet-hergebruikte
   nodes leveren kandidaten. De classificatiebatches gaan tegelijk naar het model
   (`CLASSIFIER_PARALLEL`, `_classificeer_batches`), elk met een eigen meting en in batchvolgorde terug.
   `make_settings` in de tests zet 1, omdat de gescripte `FakeLLM` op volgorde antwoordt. Het
   spaCy-model laadt bij het opstarten op een achtergrondthread, met een lock in de provider.

**Een annoteeropdracht die zelf één artikel noemt, routeert de code** (`supervisie.annoteeropdracht`, route
`annoteeropdracht`): "annoteer leidraad artikel 1.1.2", "kun je artikel 9 lid 1 IW annoteren?" gaan zonder de centrale agent
naar de ophaal-agent en de keten. Die koos de overdracht `annoteer` niet altijd: in een gesprek waarin dezelfde bepaling al
geannoteerd was, schreef hij "staat in de gesprekscontext", zonder tools en zonder artefact (acceptatie 23 nov 2026). Een
opdracht zonder artikel ("annoteer lid 2", "doe hetzelfde voor lid 2") leunt op het gesprek en blijft bij de centrale agent,
net als meer artikelen tegelijk (zijn overdracht weigert). Een regeling buiten de graaf krijgt eerst zijn melding.

**De ophaalstap haalt zelf op.** Haalt de ophaal-agent in een beurt niets op en geeft hij geen doel (hij las in het gesprek
dat de bepaling al geannoteerd was), dan vraagt de code het hem één keer (`nodes.antwoord.ophaal_uitkomst`,
`OPHALEN_GEVRAAGD`, de vlaggen `ophalen_gevraagd`/`ophalen_nu`): het gesprek is geen ophaling, hergebruik toetst de keten.
Komt er daarna nog geen doel, dan zegt `_bereid_voor` dat de bepaling niet gevonden is (`GEEN_DOEL`) in plaats van
`get_bronnode` met een leeg doel aan te roepen ("Ongeldig BWB-id", acceptatie 23 nov 2026).

**Een ONDERWERP in plaats van een bepaling** ("annoteer alles over aansprakelijkheid van de bestuurder")
levert een keuze, geen annotatie: de ophaal-agent geeft `{"kandidaten": [...]}` terug, `annoteer_node`
emit één `kandidaten`-event en stopt. Welke bepaling de werkvoorraad in gaat, kiest de jurist.

**Annoteren gaat alleen volgens het JAS** (`agent/methodekeuze.py`, plan methodes scheiden, S1). De annotatieketen, de
annotatie-UI en de JAS-tools zijn van wetsanalyse. Vraagt een verzoek om annoteren, markeren of analyseren volgens een
methode die aan geen rol gekoppeld is ("annoteer artikel 9 volgens JRM", "werk dit uit als scenario met aktes"), dan
antwoordt `supervisie._kies` met een vaste zin en start er niets: geen JAS-annotatie onder een andere naam en geen
model, ook niet met een aangewezen bepaling, en voor beide agentvormen. *Gekoppeld* leest de regel uit het
methodepakket (een sectie van de skill hoort bij een rol), dus hij vervalt vanzelf als wetsuitvoering een rol krijgt.
Een vraag óver de methode ("wat zegt het JRM over een rechtsfeit?") loopt gewoon door: de regel vraagt een werkwoord
dat om werk vraagt en slaat een vraag met een vraagwoord over. De trefwoorden per methode staan in `TREFWOORDEN`;
`tests/routes/test_methodekeuze.py` eist een rij voor elke methode-skill behalve wetsanalyse, en dat geen vraag uit de
routerings-, gespreks- en kwaliteitssets in de regel valt. Bekende grens: een vervolgvraag zonder werkwoord ("en volgens
JRM?") herkent de regel niet; die leest het model.

**Eén artikel per annotatievraag.** Noemt de vraag meer artikelen, dan wijst `aanwijzing.lees_aanwijzing`
(deterministisch) haar af vóór de ophaal-agent draait; de ophaal-JSON `{"meerdere": [...]}` en
`doel._meerdere_artikelen` vangen de rest. "Artikel 9 lid 1 en 3" wordt het artikel met die leden
vooraf aangevinkt op de keuzekaart.

**Meerdere onderdelen zijn één run: een reeks** (`agent/reeks.py`; de werkgebied-run hieronder gebruikt
dezelfde stroom over meerdere artikelen). `doelen` (2–60, elk met `bron_iri`,
sluit `doel` uit) → vooraf toetst `bronmodel.gedeelde_bepaling` dat alle doelen kiesbare onderdelen van
dezelfde bepaling zijn → per doel de gewone beurt, na elkaar, met eigen `run_id` `<run>.<n>` en een eigen
bericht met `reeks: {run_id, index, totaal, ouder}`. De stroom krijgt `reeks`- en `onderdeel`-events
(start/eind) en elk event daartussen `onderdeel: <bron_iri>`; er is één `done`. Vóór elk volgend
onderdeel: stopverzoek en budget (fail-open); een fout in één onderdeel stopt de rest niet.

### De pijplijn (`agent/jas_pipeline/`)

Pure functies zonder LangGraph. Onderdelen: taalanalyse (`taal/`: een UD-model met verwisselbare
providers; spaCy `nl_core_news_md`, zie `docs/architectuur/adr-002-taalprovider.md`), detectieprofielen
per klasse (`profielen/*.yaml`, officiële tekst alleen via `H2:NN`), het kandidaatmodel
(`kandidaten.py`), de detectoren (`detectoren/`), fusie, deterministische besluiten (`besluit.py`), de
classifier (`classificatie.py`), validatie (`validatie.py`, `V_*`-codes), twijfel (`onzekerheid.py`), de
reviewer (`review.py`), de resolver (`resolver.py`), dekking, beslisregister en subtype.

- **Een detectorregel wijzig je in `detectoren/regels/*.yaml`, met vier testsoorten erbij** (positief,
  negatief, rand, overlap) – `tests/annotatieketen/test_detectoren.py` weigert een regel zonder. Hoeveel
  referentiespans de detectoren aanreiken meet `python -m eval.kandidaat_eval` (seconden, geen model);
  dat is ankerdekking, geen recall.
- **Het model kiest, het typt niet.** De classifier krijgt labels, fragmenten, bewijscodes en de
  toegestane beslissingen en antwoordt via één `strict` tool met enums. Een ongeldige of ontbrekende
  beslissing wordt `UNCERTAIN` met een reden – nooit geraden, nooit stil weggelaten.
- **`tool_choice` blijft `auto` en `temperature` staat standaard uit**: geforceerde tool-use en
  sampling-parameters geven op de nieuwste modellen een 400. Wat er gebruikt is, staat in
  `run.instellingen` (met de meting onder `run.instellingen.meting`).
- **Geen terugval naar een generatieve prompt.** Zonder spaCy-model draait de keten gedegradeerd
  (`niveau=TOKENS`, alleen lexicale en structurele detectoren) en zegt dat in de meting, de statusregel
  én een `waarschuwing`-event.
- **Een gerichte reviewer, alleen op twijfel.** `onzekerheid.py` signaleert `DETECTOR_CONFLICT`,
  `CLASSIFIER_ABSTAIN`, `ZELFDE_SPAN` en `DEGRADED_PARSE`; de eerste drie gaan naar de reviewer
  (KEEP / CHANGE / HUMAN_REVIEW per geval, via een `strict` tool). Wat dat oordeel doet beslist
  `resolver.TABEL`, elke transitie in `meting["resolutie"]`: onenigheid wordt HUMAN_REVIEW (geel, met
  alternatieven), een CHANGE tegen JAS-PRIORITY wordt niet uitgevoerd, en er wordt nooit iets
  automatisch "rood" doorgevoerd. `GERICHTE_REVIEW=false` stuurt de twijfelgevallen direct geel naar de
  jurist. De uitleg van de reviewer staat op het element in het veld `review_uitleg`.
- **Een technische storing is geen juridische twijfel.** Een ongeldige classifierkeuze blijft
  `CLASSIFIER_ABSTAIN` met dezelfde afhandeling, maar draagt `categorie: CLASSIFIER_CONTRACT_ERROR` en de
  gele kaart zegt "Technische storing". Bij `R-ONGELDIG` bewaart de resolutie `oordeel_ruw` en
  `ongeldig_omdat`; `meting.reviewload` (`reviewload.py`) splitst geel in juridisch en technisch. Zet
  `categorie` nooit in de reviewer-prompt: dat is een promptwijziging, en die hoort pas na de
  V7-baseline.
- **Het JAS-subtype** (`subtype.py`: variabele/variabelewaarde, parameter/parameterwaarde,
  delegatiebevoegdheid, en op een Tijdsaanduiding "verbijzondert parameter") wordt alleen gezet bij
  eenduidig bewijs uit de detectiecodes, anders leeg. Het reist via het contract naar de api, de graaf
  (`jas:subtype`) en de exports. De toegestane waarden staan in `ALLE_SUBTYPEN`; de api-patroon en de
  zoektool moeten daar precies mee overeenkomen (`test_contract_drift.py`). "verbijzondert variabele" (een moment dat
  per geval verschilt, H2:107, M01 h.4 §12) zet de keten nooit: dat kiest de jurist. Een verbijzondering telt in de
  relatiecatalogus ook als de klasse die zij verbijzondert (`jas_relaties.als_klassen`, de sleutel `verbijzonderingen` in
  `relaties.json`); de relatievoorstellen gebruiken dat, ook voor de ouder van een waarde (`relaties._waardeouder`).
- **Een rekenvoorbeeld is geen norm, maar wel bron** (`jas_pipeline/voorbeeld.py`, na de fusie en vóór de besluiten; skill
  `references/markeringslijst.md`, plan-lessen-termijnen-bibliotheek V8/M2). Een voorbeeldzin herkent de stap aan een
  inleiding ("bijvoorbeeld", "dus", "dan houdt dat in dat", "stel dat") met een datum of bedrag als gegeven ná de
  inleiding, of aan een voorwaardelijke zin met een kalenderdatum als gegeven in de voorwaarde én als uitkomst. Een datum
  als grens ("vóór 1 april", "met ingang van") telt niet: zo schrijft een overgangsregeling een norm; een bedrag zonder
  inleiding ook niet: dat is even vaak een drempel. Binnen het voorbeeld: een datum of bedrag `REJECTED`
  (`VOORBEELD_WAARDE`), de normklassen en de operator weg (`VOORBEELD_GEEN_NORM`; de operator verbindt daar de waarden
  van het voorbeeld, versie 2), de rest het kenmerk `IN_VOORBEELD` (administratief in
  `besluit`, zichtbaar in de signalen, de toelichting en voor de reviewer, die er één zin over krijgt). Een duur is geen
  waarde: in een voorbeeld noemt die de parameter. Zonder voorbeeld is de uitkomst bitgelijk. `tests/annotatieketen/test_voorbeeld.py`.
- **De hoofdzin van een ALS→DAN-regel draagt geen eigen norm** (`jas_pipeline/hoofdzin.py`, na de fusie, zonder model;
  besluit eigenaar 25 nov 2026). Biedt een kandidaat-Afleidingsregel de span van een andere kandidaat als optie `clause`
  aan (de GevolgDetector bij een voorwaarde vóór het gevolg), dan verliest die andere kandidaat Afleidingsregel,
  Rechtsbetrekking en Rechtsfeit (`HOOFDZIN_VAN_REGEL`, administratief in `besluit`); de regel is de hele zin. Wat in de
  hoofdzin staat, blijft een eigen kandidaat. `tests/annotatieketen/test_hoofdzin.py`.
- **Een duur is één Tijdsaanduiding** (JAS-PRIORITY-001) met subtype "verbijzondert parameter"; alleen een
  getal in cijfers erin ('48' in 'binnen 48 uur') wordt een geneste Parameter (`jas.waarde.getal_in_duur`,
  code `DURATION_NUMBER`). Die code mag niet met `TEMPORAL_` beginnen, anders schrapt `specificiteit` hem
  (ADR-001, aanvulling bij PR 8).
- **Elke code in een `trace` heeft een verklaring** in `verklaringen.yaml`; `tests/annotatieketen/test_verklaringen.py`
  weigert een code zonder verklaring en een verklaring zonder code. Draai daarna
  `python scripts/genereer_jas_vocabulaire.py`: die schrijft de vocabulairegraaf en `verklaringen.json`
  naar `api/app/vocabulaire/`, bewaakt door `tests/methode/test_vocabulaire_drift.py`.
- **Relatievoorstellen, achter een proefvlag** (`RELATIE_VOORSTELLEN`, standaard uit; ADR-011 §*Voorstellen komen
  later*). `jas_pipeline/relaties.py` stelt na de keten relaties tussen haar voorstellen voor, zonder model, met vier
  regels: `uitvoer`/`invoer` uit de spans van `CALCULATION_QUANTITY` (`REL_UITVOER_FUNCTIE`, `REL_INVOER_FUNCTIE`),
  `waarde` uit de nesting met subtype (`REL_WAARDE_NESTING`), `operator_in` en `operand` met de woordvolgorde als
  `volgorde` (`REL_OPERATOR_IN_NESTING`, `REL_OPERAND_WOORDVOLGORDE`) en `voorwaarde` uit `advcl`+`mark` aan het
  hoofdpredicaat (`REL_VOORWAARDE_AANHECHTING`). Bij twijfel geen voorstel; elk voorstel gaat door de catalogus
  (`agent/jas_relaties.py`, gegenereerd door `scripts/genereer_jas_relaties.py`, dezelfde Python als de api). Een
  eindpunt is de lijst ankers van een voorstel; de api zet die om naar het element-id. Zonder vlag is de uitkomst
  bitgelijk (geen veld, geen fase, geen meting; `tests/annotatieketen/test_relatievoorstellen.py`). Met vlag: `Uitkomst.relaties`,
  `meting.relaties`, `analyse.relaties`, één `relaties`-event na de elementen (`bron_annotatie.lokale_relaties`) en
  `relaties` in de batch. De vlag staat in `run.instellingen`. Kenmerk, tijd en rollen doet de keten nog niet. Een regel
  krijgt een code in `verklaringen.yaml` (sectie `relatie`) en vier testsoorten in `tests/annotatieketen/test_relatievoorstellen.py`.
- **De klassenduiding komt uit de skill.** Het JAS_KLASSEN-blok in `agent/jas_klassen.py` en
  `agent/methodepakket.py` worden gegenereerd door `scripts/genereer_jas_klassen.py` (CI draait
  `--check`), bewaakt door `tests/methode/test_methode_drift.py`. Bewerk de markdown in
  `.claude/skills/wetsanalyse/`, niet de Python. De generator toetst elke methode-skill met `bronmodel.skill` (de
  Agent Skills-specificatie plus de regels van Lex; ADR-016 §B2): dezelfde validator als de werkplaats, dus een regel
  voor skills hoort daar en niet in het script. Alleen de regels uit een skill (`regels/`) toetst het script zelf.

## De begrippenketen (`agent/begrippen_pipeline/`, ADR-004)

Stelt voor welke geannoteerde formuleringen één begrip aanduiden (betekenisgroepen) en welke in een
relatie staan (kwalificatie, inclusie, uitsluiting, hiërarchie). Zuiver en deterministisch, zonder
model: `keten.analyseer(manifest, provider, melding)`. Hij draait als **begrippenrun** (hieronder),
niet als node in de LangGraph-graaf.

```
manifest → taal.py → definities.py + signalen.py + patronen.py → kandidaten
         → besluit.py (beslistabel) → groeperen.py (groepen / relaties / vragen) → uitleg.py
```

- **De naam komt uit de taalstap** (`taal.py`, `VERSIE` 5; handleiding §3.5.2a: de naam begint met het kernwoord, in het
  enkelvoud). Lidwoord, telwoord, rangwoord en een woord van hoeveelheid horen niet in de term. Een **terugwijzend woord**
  ("desbetreffende", "vorenbedoelde", "de in onderdeel a bedoelde", `_VERWIJZEND`) ook niet: de formulering is dan
  `aanwijzend` en wijst naar de eerdere vermelding met dezelfde kern (`AANWIJZEND`). Bij **een deel van een geheel**
  ("ieder van de medehouders") is het naamwoord na "van" de kern. Laat spaCy een **meervoud** als lemma staan
  ("teruggaven"), dan wordt het de enkelvoudsvorm die elders in het werkgebied als kern staat (`_enkelvouden`,
  corpusgebonden: zonder enkelvoud in het werkgebied blijft het woord staan). Een nmod zonder voorzetsel beperkt niet:
  dat is een verkeerd opgehangen nevenschikking, geen voorzetselgroep. Termijnen, 15 dec 2026.

- **Een woord is geen begrip.** Sterk bewijs komt uit wat de wet zelf vastlegt: een wettelijke
  term (definitie of onderdeel van een opsommende definitie) binnen het bereik van de definitie, of
  een verwijzing ("bedoeld in", "die X"). Een gelijke term zonder meer is zwak en wordt een vraag.
  Eén uitzondering: **dezelfde term in dezelfde bronnode** (`ZELFDE_BEPALING`, one sense per
  discourse) is sterke steun en vormt een groep – maar geel, want het is een aanname en geen wet
  (`groeperen.AANNAMES`). Zonder die regel werd elk voorkomen in één lid een eigen vraag
  (acceptatie 15 okt: 17 vragen voor IW art. 9 lid 1 en 5, nu 5 gele groepen en 2 vragen).
  Over bepalingen heen geldt hetzelfde **in dezelfde JAS-klasse** (`ZELFDE_KLASSE`, ook een aanname, ook geel;
  handleiding §3.5.2a en boek h.6: een gelijke formulering is in beginsel één begrip, een homoniem moet blijken). De
  aanname geldt niet (`signalen._zelfde_klasse`) zonder volledige parse, bij een **andere aanvulling** (het
  van-complement, `Taalanalyse.aanvulling`: "het eind van de maand" en "het eind van de eerste maand" zijn een vraag,
  `ANDERE_AANVULLING`), bij een term die **de zin buiten de markering terugwijzend beperkt** (`Taalanalyse.zinsbeperkt`:
  een bijzin, deelwoord of voorzetselgroep met een terugwijzend woord, zoals "de in de voorgaande leden gestelde
  termijnen", de homoniem R19 van de referentieset) en bij een **berekening op de term** in een van beide bepalingen;
  een bovengrens ("tot ten hoogste het bedrag", `signalen.BOVENGRENS`, Awr 13 lid 1) telt daarvoor niet: die begrenst
  het bedrag en maakt geen nieuwe grootheid (besluit jurist, 15 dec 2026; `VERSIE` 12). Een
  beperking die alleen een voorwaarde noemt ("een voorlopige aanslag tot een negatief bedrag die … wordt vastgesteld",
  Awr 13 lid 2) laat het begrip gelijk (`taal.VERSIE` 7; Termijnen, 15 dec 2026: twaalf van de negentien resterende
  vragen waren "voorlopige aanslag"). Een aanname verbindt nooit twee
  groepen waartussen tegenbewijs staat (`groeperen._tegenbewijs`): eerst verbindt het bewijs, dan de aannames.
  Termijnen, 15 dec 2026: van de 66 twijfelvragen waren er 45 een gelijke term in dezelfde klasse ("voorlopige
  aanslag" tegen "voorlopige aanslag"); de jurist zag daar geen vraag in.
  Een **zin** als formulering (een persoonsvorm in de span, `Taalanalyse.zin`) doet niet mee aan
  "zelfde term" en niet aan "bedoeld in", als bron en als doel: haar kern is het onderwerp, geen term
  (`signalen.VERSIE` 7; Termijnen, 15 dec 2026: drie hele zinnen werden via een "bedoeld in" erin het begrip "afwijking").
  Een "bedoeld in" wijst in het doel dezelfde term aan; alleen een kale term ("de aanslag, bedoeld in …") ook elke
  formulering met dezelfde kern (`signalen._aangewezen`, `VERSIE` 11; Termijnen, 15 dec 2026: "een voorlopige aanslag
  als bedoeld in artikel 9" haalde "een voorlopige conserverende aanslag" in de groep).
- **Een begrip hoort bij één klasse.** Brengt `ZELFDE_BEPALING` of `BEDOELD_IN` twee formuleringen van een andere
  JAS-klasse samen, dan komt er `ANDERE_KLASSE` bij (onbeslist, zwak; het `detail` noemt het bewijs dat ze samenbracht),
  en wordt het paar een vraag (`Z-STERK-MET-TWIJFEL`) in plaats van een groep: hetzelfde woord in twee klassen is vaak
  een homoniem (M01 h.6). Termijnen, 15 dec 2026: "termijn" werd één groep van achttien passages uit vijf klassen.
  Is er alleen het gelijke woord (`ZELFDE_TERM`) en een andere klasse, dan is het geen vraag maar twee begrippen
  (rij `Z-KLASSE-ANDERS`, non-link; `besluit.VERSIE` 2): na het splitsen kwamen er anders 37 vragen bij. Een
  brondefinitie telt niet als andere klasse, want zij legt de term vast die elders gebruikt wordt.
  De api meldt een begrip dat toch passages van meer klassen draagt (`gemengde_klassen`).
- **Bewijs heeft een richting en een ordinale sterkte, geen getal.** De beslistabel (`TABEL`, rij-id
  in elke beslissing) kent link / non-link / possible link. Sterk tegenbewijs wint altijd; zwak bewijs
  alleen levert géén relatievoorstel op.
- **Relaties worden geen groepen, en conflicten worden gemarkeerd, niet geknipt.**
- **Waar een markering landt** (`landing.py`, plan begrippen-uit-markeringen S3 stap 1, 4 en 5; `groeperen.VERSIE` 4, `landing.VERSIE` 2):
  een formulering van een klasse die een begrip verwacht (`VERWACHT_BEGRIP`, drift-test tegen de skill
  `begripverwachting.json`) krijgt ook alleen een voorstel (groep van één, `ENKEL`). Zo'n groep is groen alleen als haar naam een aaneengesloten
  naamwoordgroep uit de tekst is; een naam uit losse stukken, een gedegradeerde analyse of een zinsvorm (rechtsbetrekking,
  rechtsfeit, delegatiebevoegdheid: die naam is S4) maakt haar geel (`landing.naam_twijfel`, `ENKEL_TWIJFEL`, regel
  `begrip.landing.naam`; de meting telt ze als `enkel_geel`). Een operator uit de
  uitdrukkingstabel (`jas_operatoren.herken`) wordt één groep per operator met `voorstel.operator` en `generiek`; een
  waarde of kale duur (`is_waarde`, klassen `ook_waarde`) wordt geen begrip maar landt in `voorstel.waarden` van het
  begrip in dezelfde bepaling (omvattend, anders ervoor, anders erna). Zonder anker: geen voorstel (`zonder_anker`).
  Een gelijke term als variabele of parameter met een berekening of beperking in een ander artikel is
  `HOMONIEM_VARIABELE` (geel, niet samengevoegd). Ruis als maand, jaar of bedrag staat in `geen_begrip.yaml`.
  `tests/begrippen/test_begrippen_landing.py`.
- **Geen begrip** (`geen_begrip.yaml`, `taal.geen_begrip`): een operator of parameterwaarde, een functiewoord, de kern van
  een vaste voorzetseluitdrukking ("kader", "betrekking") of een formulering die met "van" begint, doet niet mee aan
  zelfde term en de kop. De markering blijft; ze wordt alleen geen groep. `meting.geen_begrip` telt ze.
- **Relatievoorstellen uit wat er ligt** (S5; alle drie `Sterkte.MIDDEL`, dus een geel voorstel, `R-MIDDEL`): de kop van
  een samenstelling (`KOP_VAN_SAMENSTELLING`), een term met een bepalend woord naast zijn kern (`SPECIALISATIE_IN_TERM`:
  niet tussen twee termen uit dezelfde opsomming, die zijn nevenschikt) en het soortbegrip van een definitie
  (`GENUS_IN_DEFINITIE`: alleen met een afbakening erna, "X: de Y die …"; een komma is een opsomming en dan zijn het juist
  de soorten). `van` is het genus, `naar` de soort. Op de drie referentiesets is de uitkomst gelijk aan vóór deze regels;
  ze zijn dus niet bewezen op een gouden set.
- **Het bereik van een definitie** komt uit de aanhef ("Deze wet verstaat onder", "in dit artikel");
  "dit hoofdstuk" is onbekend, omdat de opbouw niet in de IRI staat.
- **Patronen** staan in `regels/relaties.yaml` met groepen `van`/`naar` en vier verplichte
  testsoorten (`tests/begrippen/test_begrippen_patronen.py`); elke code heeft een regel in `verklaringen.yaml`.
- **Geen graafverkeer in de keten.** Definities buiten het werkgebied horen als contextbron in het
  manifest, of in de **onderzoeksstand** (spoor M): `Onderzoek`/`Contextbron` in `model.py`, gebouwd
  door de api (`api/app/begrip_onderzoek.py`), id `O…` uit de inhoud, getoetst met `past_bij(manifest)`.
  `keten.analyseer(..., onderzoek=)` laat definities in contextbronnen meetellen
  (`signalen.uit_contextdefinities`); zonder onderzoek is de uitkomst bitgelijk (`begrippen_eval`).
- **Het betekenisdossier** (`betekenis.py`, spoor M): per groep of begrip bronfeiten en signalen
  (`VOORKOMENS`, `PARALLELLE_BEPALINGEN` met de variantwoorden, `DEFINITIE_IN_CONTEXT`,
  `KWALIFICATIE_SAMENGESTELD`, `BEREKENING_OP_TERM`, `ROL_IN_BEPALING`, `AFLEIDINGSREGEL`,
  `GEEN_DEFINITIE_GEVONDEN`) plus open vragen. Deterministisch; het gaat naar de prompt (`blok`) en de
  toetsen (`toetsen.met_dossier`), nooit naar `besluit.py`. De berekeningspatronen staan in
  `betekenisregels/berekening.yaml` (vier testsoorten, `tests/begrippen/test_betekenis.py`); `BEREKENING_IN_BEPALING`
  (onbeslist, zwak) maakt van `ZELFDE_BEPALING` een vraag. De fragmentruimte is manifest + onderzoek
  (`fragmenten.alle`, `onderzoeksfragmenten`: contextdefinities, eigen bronnen, zelfde artikel,
  verwijzingen, contextselecties). Meten: `uv run python -m eval.betekenisonderzoek_eval` (offline).
- Meten: `python -m eval.begrippen_eval --variant lemma|keten|keten_zonder_parse` op
  `docs/wetsanalyse/referentieset-begrippen/` (provisional, en een ontwikkelset – zie het meetlogboek).

### De model-laag: twijfelparen en concept-kaart (fase C)

Bovenop de uitkomst van de keten, nooit erin: de deterministische groepen, id's en uitleg blijven
wat ze zijn. Zuiver, in dezelfde map (`classificatie.py`, `verdieping.py`, `kaart.py`,
`fragmenten.py`, `toetsen.py`); het model komt binnen als `llm` met `create()`, zoals bij de
JAS-classifier, en draait op `LLM_MODEL` (een oordeel, dus geen eigen modelknop).

- **Alleen twijfelparen gaan naar het model** (`verdieping.te_vergelijken`): de vragen van de keten,
  behalve een paar dat de wet al als relatie noemt. Het kiest per kandidaat-id `zelfde_betekenis` /
  `verwant_ander_begrip` / `betekenisverschil` / `onbeslist` via een strict tool; ongeldig wordt
  `onbeslist` met een reden, en die reden staat er ook in woorden bij (`motivatie`): geen oordeel zonder uitleg.
  Levert een hele batch niets op (afgekapt, geweigerd), dan gaan de helften elk één keer apart
  (`classificatie.vergelijk`; Termijnen, 15 dec 2026: tien paren stonden "onbeslist" zonder één woord).
- **Alleen `zelfde_betekenis` verandert iets**: een link `door: "model"`, en de groep die erop rust is
  altijd geel. De andere oordelen laten de vraag staan, met het oordeel als advies – een foute
  scheiding zou anders onzichtbaar zijn (gemeten: `metingen/begrippen-model-2026-10-15`).
  `hergroepeer` gebruikt dezelfde `groeperen.groepeer`, dus dezelfde conflictcontrole.
  **Tegenspraak van Lex** (A=B, B=C, maar A≠C) wordt een conflict op de groep, met de motivatie in de uitleg
  (`verdieping._tegenspraak`, `[begrip.model.tegenspraak]`): anders viel het oordeel over A en C stil weg, want binnen
  één groep is het geen vraag meer (Termijnen, 15 dec 2026: "dagtekening van het aanslagbiljet").
- **De toetsen op een definitie** (`toetsen.signalen`): `REKENREGEL` ziet ook een grens ("ten hoogste", "ten
  minste", "niet meer dan"), en `CIRCULAIR` ook de naam in het meervoud en zonder terugwijzend woord
  (`toetsen._circulair`; een genus met een kenmerk, "een aanslag die …" bij "voorlopige aanslag", is geen kring).
- **De concept-kaart** (`kaart.basis` zonder model, `kaart.vul` met): naam, alternatieve termen,
  context, en een
  definitie: *letterlijk* (de definiens, zonder model) > *samengesteld* (het model kiest fragmenten op
  id, code plakt ze aan elkaar) > *geformuleerd* (het model schrijft, noemt zijn fragmenten, altijd
  geel; een cirkel wordt verworpen). Voorbeelden horen bij fase E.
- **Fragmenten** (`fragmenten.knip`): zinsdelen met een id uit bron en offsets. Het model typt nooit
  brontekst over.
- **Toetsen** (`toetsen.py`): garanties (id bestaat, tekst letterlijk op offsets, over manifest +
  onderzoek) halen een definitie weg; signalen (circulair, rekenregel, gemengde klassen, geen begrip, een ontkenning of afkorting in de naam (G3, niet bij
  een letterlijke definitie), en
  met het dossier: algemene naam met specifieke definitie, rechtsgevolg of afleiding in de definitie,
  onderbouwing uit één voorkomen, fragment draagt niet, tegenbewijs, context niet onderzocht) maken haar
  geel. Het model geeft per voorstel een `Duiding` (soort, bereik, voorkeursterm, ontbreekt): een
  interpretatie bij het voorstel, geen bewijs; afzien met `ontbreekt` wordt "Onvoldoende bewijs: …". Signalen gaan
  over wat Lex voorstelt, niet over de wet. Elke code heeft een tekst in `TEKST`.
- **Batches** zijn inhoudelijk (`verdieping.batch_id`: soort, id's, promptversie, model en – met een
  onderzoek – het `onderzoek_id`): dezelfde batch draait één keer, dus een herstart is hervatbaar én
  reproduceerbaar. De bevestiging draagt een `werkvoorraad_id` (`begrippen_verdieping.werkvoorraad_id`:
  vragen, kaarten, onderzoek, model, promptversies); een gelijk aantal met een andere inhoud start niet.
- Meten: `python -m eval.begrippen_eval --model --versie <set>` (drie herhalingen, kost geld).

### De begrippenrun (`agent/begrippen_run.py`, spoor D levering 3a)

`begrippen_stroom` (via `begrippen_beurt.begrippen_kern`, de taak `voorstellen` van de begrippen-agent;
het eigen endpoint `/v1/begrippen-runs` is met F3e vervallen): haal de run met manifest bij de api
(`GET …/begrippen-runs/{id}?manifest=true`), meld `…/loopt`, draai de keten in een thread met de fasen als `status`-events (`Lex · Taalanalyse: … (n ms)`), zet de uitkomst terug (`PUT …/uitkomst`)
en eindig met `opgeslagen` + `done`.

- **De api is de bron van het manifest**, graph-qa rekent alleen. Het manifest valideert tegen
  `Manifest` (letterlijkheid, geen dubbelen); klopt het niet, dan `mislukt` en een `error`.
- **Eén run per werkgebied tegelijk**: loopt er al een, dan wacht de taak erop (`begrippen_kern` peilt). Stoppen kijkt vóór en ná de keten (de keten
  zelf is één synchrone stap).
- **Per groep een voorstel** (`voorstel`): de naam is de term die de leden het vaakst dragen; is een lid
  de term van een begripsbepaling, dan de letterlijke definiens (`definities.definiens`) met vindplaats.
  De model-laag (twijfelparen, kaart) staat hierboven; de run met batches is de verdieping (fase C2).
- **Geen model, dus geen tokens en geen budgetpoort.** Een herstart op hetzelfde manifest levert
  dezelfde groep-id's; de api schrijft idempotent.
- **Elk faalpad is zichtbaar**: api onbereikbaar, ongeldig manifest, de keten faalt, de api weigert de
  uitkomst → `error` met `soort` (`api`/`manifest`/`keten`) en `…/mislukt` bij de api (best-effort; anders
  ziet de api de run na vijf minuten als vastgelopen).
- **Contract**: `naar_uitkomst` volgt `api/app/begrippen_run_contracts.py`;
  `tests/begrippen/test_begrippen_run.py` leest die klassen uit de bron (zoals `test_contract_drift.py`), en
  `tests/runs/test_begrippen_manifest_drift.py` bewaakt manifest-id en veldnamen via
  `manifest-id.vectoren.json`.

### Lex denkt mee: de verdieping als beurt (`agent/begrippen_verdieping.py`, fase C2)

De model-laag hierboven, uitgevoerd in batches met de api als geheugen. Sinds F3c de taak `meedenken` van
de begrippen-agent (`verdieping_kern`): de centrale agent kiest hem (`taakagent`), of de actie `begrippen_meedenken` (ook
`modus: "begrippen_verdiepen"` van de bevestigingsknop). Het voorstellen van begrippen biedt het ook aan:
na de voorstellen een zin en een `bevestiging` (`meedenk_aanbod`) als er twijfelpunten of begrippen
zonder definitie zijn.

- **De werkvoorraad komt van de api** (`GET …/verdieping`), met schatting en budget. Zonder
  `bevestigd`: alleen het voorstel en een `bevestiging` (`soort: "begrippen_verdiepen"`). Met
  `bevestigd: n` alleen als `n` het actuele `aantal` is. Is er niets voor het model, dan rekent hij
  meteen, zonder model (kaarten zoals de keten ze geeft).
- **De keten draait opnieuw** op het bewaarde manifest; wijken groepen of vragen af van wat de api
  bewaarde, dan stopt hij ("vraag eerst opnieuw om begrippen").
- **Per batch** (`verdieping.batch_id`): klaar bij de api → teruglezen (hervatten, ook zonder
  bevestiging); anders – alleen na bevestiging – stop en budget, het model in een thread met een eigen
  `AnthropicLLM` (meter), het verbruik geboekt op `<run>.v<n>`, en `PUT …/batches/{id}`. Een fout in één
  batch stopt de rest niet, maar dan blijft de verdieping open en zegt Lex hoeveel er klaar is.
- **Eerst de brondefinitie** (S2, e2e 5 nov 2026: 153.504 tokens voor één onbruikbare definitie, daarna vond de
  zoekactie zonder model er drie). Twee stappen zonder model: de keten neemt een definitie uit het onderzoek letterlijk
  over als haar bereik een lid omvat (`kaart.naam_en_letterlijk`, ook bij `voorstel`, dus de groep valt uit de
  werkvoorraad), en vlak voor de kaartbatches zoekt `brondefinitie_eerst` per overgebleven groep in de graaf. Wat daar in
  het werkgebied of zijn regelingen staat, gaat niet naar het model; de kaart noemt de vindplaats en de analist neemt over
  op de begripskaart. Een treffer *elders* slaat het model niet over, en een haperende graaf ook niet.
- **De schatting volgt de meting** (api `schatting`): gemeten tokens per item, per soort, plus een bovenkant (`hoog`). De
  samenvatting noemt wat het kostte naast de schatting.
- **Alles klaar** → hergroeperen, kaarten, `PUT …/verdieping` (groepen met `door`, kaarten, oordelen,
  open vragen), en een samenvatting met het begrippenartefact.
- Tests: `tests/begrippen/test_begrippen_verdieping_run.py` (nep-api en nep-model; het api-contract uit de bron).

### Lex naast de kaart (`agent/begrip_kaart.py`, `begrippen_pipeline/kaartacties.py`, fase E)

Vijf acties op één begrip, elk een voorstel per veld; de api bewaart ze als eigen object en het begrip
verandert pas als de analist overneemt (`api/app/begrip_voorstel_store.py`). Ingang: de taken van de
begrippen-agent (`kaart_beurt.kaart_kern`: `POST …/kaart-runs` bij de api, dan `kaart_stroom` – run met
invoer ophalen, `…/loopt`, rekenen, `PUT …/uitkomst`; loopt dezelfde actie al, dan wacht hij). Het eigen
endpoint `/v1/kaart-runs` is met F3e vervallen.

- **Zoek de brondefinitie** – geen model, geen budgetpoort. `q_brondefinities` zoekt
  `bwb:definieertBegrip` op naam en alternatieve termen, met de aanhef van de ouder (`CONTAINS`, want de graaf kent ook
  één begrip voor meer termen, "directeur, inspecteur of ontvanger"; `_draagt` toetst de term daarna exact, dus een langer
  woord telt niet). `q_onder` zoekt "Onder X wordt verstaan" in de tekst: de importer legt daar geen
  `bwb:definieertBegrip` op (Awb 1:2; 31 bepalingen op acceptatie). **Een definitie die alleen de term noemt en
  doorverwijst** ("de ontvanger, bedoeld in artikel 2 …", `definities.verwijst_door`) is circulair: `_gevolgd` volgt
  `bwb:heeftVerwijzing` naar lid en onderdeel uit de ankertekst (`doelen`, hoogstens twee stappen) en stelt de definitie
  daar voor; lukt dat niet, dan geel met `DEFINITIE_VERWIJST_DOOR`, nooit groen.
  `plaats` geeft elke treffer *werkgebied* (`in_selectie`), *regeling*, *definitieverwijzing* (een
  regeling waar een begripsbepaling uit de regelingen van het werkgebied naar verwijst, `q_verwezen`)
  of *elders*. `kaartacties.brondefinities` neemt alleen een echte definitie letterlijk over
  (`definities.definiens`; "verstaat mede/niet onder" niet – dat zegt `geen_definitie_melding`), de
  sterkste plaats eerst, hoogstens vijf; buiten het werkgebied is het voorstel geel.
- **Scherper, betekenisverschil, voorbeelden** – met het model (`LLM_MODEL`), elk één `strict` tool:
  fragmenten op id uit de bronnen van de passages en de begripsbepalingen van de term
  (`fragmenten_voor`); daarna `toetsen` in code. Een ongeldig antwoord, een onbekend fragment of geen
  verbetering levert een `melding` en geen voorstel; een geformuleerde cirkel wordt verworpen.
  Betekenisverschil (met `ander` uit de invoer) levert een alinea `uitleg` en, als de tekst de grens
  aanwijst, een `context` (de toelichting, `skos:scopeNote`); voorbeelden zijn altijd geel, met een signaal
  zonder tegenvoorbeeld, en het *waarom* van Lex staat als `motivatie` bij
  het voorstel, niet bij het begrip (spoor I1). De prompt vraagt een concreet geval zoals in de uitvoering
  (begrip vooraan, een verzonnen rechtssubject, een datum of bedrag waar het begrip daarom vraagt), eerst de
  juridische kwalificatie van het geval en dan het oordeel, en *onzeker* alleen als de wet het geval open
  laat; een grensgeval is niet verplicht (16 dec 2026). Een fragment-id in een tekst of motivatie haalt
  `zonder_fragment_ids` eruit, ook in de uitleg en de toelichting.
- **Feitentoets op voorbeelden** (`begrippen_pipeline/feitentoets.py`, 16 dec 2026): elk voorbeeld wijst de
  fragmenten aan waarop zijn feiten rusten (`fragmenten`, op id; ze staan bij het voorstel). De code leest de
  termijnen ("zes weken", "één maand") en de artikelverwijzingen ("artikel 9, derde lid", "art. 2 lid 3 AWR") uit
  tekst en *waarom*, en legt ze naast de letterlijke tekst: van de ankers (plus de bepalingen die het voorbeeld
  noemt en die Lex las) en van alles wat Lex las. `TERMIJN_ANDERE_BEPALING` (de termijn staat in een andere
  bepaling dan het anker), `TERMIJN_NIET_IN_BRON`, `TERMIJN_ZONDER_BRON` (wel ergens in de bron, maar het voorbeeld
  zegt niet welke bepaling het geval regelt) en `VERWIJZING_NIET_GELEZEN`; de bijzonderheden komen als
  "Feitentoets: …" achter de motivatie. Een treffer is een aandachtspunt, geen weigering: een termijn kan ook een
  feit van het geval zijn. Een termijn die wél in de aangewezen bepaling staat maar bij een ander geval hoort, ziet
  de toets niet; daarvoor ziet de jurist het anker. Bedragen en datums toetst hij niet. `tests/begrippen/test_feitentoets.py`.
- **Budget** vóór een model-actie (`verbruik.budget_poort`); het verbruik op `kaart-<run>`, ook bij een fout.
- **Stel een waardebereik voor** (vraag gebruiker 17 dec 2026, `kaartacties.waardebereik`): bij een variabele of
  parameter zonder waardebereik, ook zonder definitie. Eén strict tool (`stel_waardebereik_voor`: de soort als `enum`
  uit `WAARDE_SOORTEN`, gelijk aan de api, eenheid, decimalen, grenzen, waarden en fragmenten); de code toetst de vorm
  (`_waardebereik_uit`: waarden alleen bij een opsomming, decimalen 0–10) en zegt `WAARDE_NIET_IN_BRON` als een grens of
  waarde niet letterlijk in de gekozen fragmenten staat. Altijd geel. *Werk het begrip uit* doet het als laatste stap
  vóór de relaties (`agents/begrippen.waardebereik_nodig`, met de klasse uit `kaart_beurt.als_rij`). Geen eigen taak van
  de taakagent: de centrale agent kent het alleen via het uitwerken.
- **Codes**: de aandachtspunten van deze acties staan in `kaartacties.TEKST`, los van `toetsen.TEKST`
  (de werkplek leest die laatste letterlijk mee; een nieuwe code daar breekt de frontend-drift-test).
- **Contract**: `tests/begrippen/test_begrip_kaart.py` leest `api/app/begrip_voorstel_contracts.py` uit de bron.
- **Schrijf de uitleg in B1** (spoor I2, `kaartacties.uitleg`): alleen op een definitie, één strict tool
  (`schrijf_uitleg`: één alinea van hoogstens vijf zinnen, met fragmenten), daarna de **B1-toetsen in code**
  (`begrippen_pipeline/begrip_b1.py`, met de woordenlijst `b1_woorden.yaml`): `B1_LANGE_ZIN`, `B1_TE_LANG`,
  `B1_LIJDENDE_VORM` (spaCy `aux:pass`, zonder parser een patroon), `B1_MOEILIJK_WOORD`,
  `B1_VAKTERM_ONVERKLAARD`, `B1_HERHAALT_DEFINITIE`. Een treffer is een aandachtspunt, geen weigering; het
  voorstel is altijd geel. De regels staan in de skill (`references/nl-sbb-en-b1.md`, sectie
  `nl-sbb-taalniveau`, die de specialisten `definitie` en `algemeen` dragen; de prompt van `schrijf_uitleg` draagt hem
  niet, de toetsen zijn code).
- Meten: `uv run python -m eval.kaartacties_eval` (live tegen de graaf, geen model; een ontwikkelset,
  meetlogboek `kaartacties-2026-10-16`); de uitleg met `uv run python -m eval.uitleg_eval --runs 3` (graaf én
  model, kost geld: per code hoe vaak een B1-toets afgaat).

### Begrippen voorstellen in het gesprek (`agent/begrippen_beurt.py`, fase AF2)

Staat de werkplek in de context van een werkgebied, dan draagt `POST /v1/runs` een `werkgebied_id`. Een
vraag om begrippen is sinds F3c de taak `voorstellen` van de begrippen-agent (de centrale agent of de actie
`begrippen_voorstellen`); geen tekstpatroon, geen harde route.

- `begrippen_kern`: werkgebied ophalen → `POST …/begrippen-runs` bij de api (manifest + run, of de
  bestaande op dezelfde stand) → de keten via `begrippen_stroom` als de run nieuw is, wachten (peilen,
  hoogstens 3 min) als een ander hem al draait, niets als hij al klaar is → de groepen tellen → een
  uitkomst met het **begrippenartefact** (`begrippen_artefact`:
  `{soort: "begrippen", ref: {werkgebied_id, run_id}, titel: <werkgebiednaam>}`).
- **Een weigering van de api is een antwoord**, geen storing: 404 (werkgebied weg) en 409
  (`te_weinig_passages`, `inventaris_onvolledig`, in de woorden van `WEIGERING`) worden `geweigerd`
  zónder artefact. Een andere api-fout wordt in de node een zin (`STORING`).
- In de antwoordroute gaat `werkgebied_id` mee als `State.werkgebied_id`: de begrippen van dat werkgebied
  staan vooraan bij `search_begrippen` (fase F4, hieronder).
- Tests: `tests/begrippen/test_begrippen_beurt.py` (request-model, verloop tegen een nep-api).

### Bronnen vinden met Lex (`agent/bronnen_vinden.py`, `agent/bronnen_run.py`, fase A)

Vier modules, elk één taak (gesplitst 4 nov 2026, gedrag ongewijzigd – de eval was byte-gelijk):
`bronnen_vinden` (de graafmethoden, `Verzameling`, `vind`), `deelvraag_zoeken` (`kandidatenpool` en de
rangschikking `bepaling_opties`, gedeeld met de intake), `zoektermen` (termen, stammen, samenstellingen,
`uitsluitstammen`, `buiten_uit_afbakening`) en `bepaling_namen` (`_benoem`, `plek_uit_iri`,
`bepalingen_uit_tekst`).

Vanaf de selectie van een werkgebied (kern = rol *analyseren*) zoekt Lex bepalingen die erbij kunnen
horen; de api bewaart de kandidaten en de besluiten (`api/app/bronnen_run_store.py`).

- **Methoden, zonder model** (`METHODEN`): `overzicht` (onderwerp uit de analysevraag, anders de naam
  van het werkgebied; rol kern), `verwijzing_uit` (diepte 1 vanaf de kern en haar leden/onderdelen;
  afhankelijkheid bij een bekende functie, anders aanverwant), `verwijzing_in` (aanverwant),
  `definitie` (een `bwb:definieertBegrip` in de regeling van de kern waarvan de term letterlijk in de
  kern staat; afhankelijkheid), `opbouw` (de andere artikelen in hetzelfde deel; aanverwant),
  `gelijkenis` (`bwb_similarity`), `grondslag` (zoekvraag a: waar de gekozen gebeurtenis haar bestaansrecht krijgt,
  `zoekvragen.grondslag`; rol kern, alleen als het dossier een `gebeurtenis` draagt) en `deelvraag` (per actieve deelvraag `bepaling_opties`, dezelfde
  functie als de intake (F3f): binnen de regelingen van de selectie, op lid-niveau, hoogstens
  `MAX_PER_DEELVRAAG`; kern zonder kern, anders aanverwant; het bewijs draagt `deelvraag_id` en wat de
  bepaling raakt, zodat de api een opgenomen bron aan de deelvraag koppelt).
- **De gebeurtenis per deelvraag** (2c-3, plan methode-gaten): het vertrekpunt van de zoekvragen a–d is per deelvraag
  (`gebeurtenissen_van`): de gebeurtenissen van de stappen waaraan ze hangt (de api zet ze als
  `deelvragen[].gebeurtenissen` in de invoer, `bronnen_run_store._gebeurtenissen`; een stap buiten het werkgebied telt
  niet), en achteraan altijd `dossier.gebeurtenis` van het werkgebied (K2); zonder beide geen. `Pools` bouwt één pool
  per gebeurtenis per run; een deelvraag met meer gebeurtenissen krijgt hun kandidaten om de beurt, en bij gelijke stand
  telt de eerste met een kandidaat in haar pool (`Pools.vertrek`). **De gebeurtenis van het werkgebied blijft erbij**
  (meting `bronselectie-per-gebeurtenis-2026-12-08`): een stap is vaak een handeling ("vaststellen van de
  betalingscapaciteit"), en de grondslag zoekt met alle woorden samen, dus haar pool was vaak leeg (19 → 1 kandidaat).
  Een lege pool van de stap levert nu precies de pool van het werkgebied, in dezelfde volgorde. De grondslag is bewust
  niet ruimer gemaakt: een werkwoord herkennen aan "-en" raakt ook zelfstandige naamwoorden ("kosten", "gegevens"), en
  één woord uit de reeks geeft ruis. Het bewijs draagt `gebeurtenissen` (die van de stappen). Zonder koppelingen is de invoer (en de run-id) byte-gelijk; een nieuwe
  koppeling is een nieuwe invoer, dus Lex zoekt opnieuw. Hangt elke actieve deelvraag aan een stap met een
  gebeurtenis, dan vraagt de bronselectie niet naar die van het werkgebied (`_gebeurtenis_per_deelvraag`). De methode
  `grondslag` blijft op de gebeurtenis van het werkgebied; de pool per deelvraag draagt haar eigen grondslag (a).
  Tests: `tests/werkgebied/test_bronselectie_per_gebeurtenis.py`.
- **De standaard volgt de meting** (`standaard_voor`, meetlogboek `bronselectie-2026-10-15`): met een
  kern `STANDAARD` = verwijzing uit, definitie, opschrift, verwijzingen binnen het artikel (`lid_verwijzing`, meetlogboek
  `bronselectie-2026-11-18-afhankelijkheden`), de beleidsregel bij het artikel van de kern (`beleidsregel`,
  `bronselectie-2026-11-18-beleidsregel`), de andere leden van het artikel van een kernlid (`artikelleden`,
  `bronselectie-2026-11-18-artikelleden`), opbouw; zonder kern `ZONDER_KERN` = het overzicht.
  Overzicht (met kern), `verwijzing_in` en `gelijkenis` hielpen niet aantoonbaar en staan uit. Wijzig
  je een methode, meet dan opnieuw: `uv run python -m eval.bronselectie_eval` (offline, tegen de
  opname naast de set) en `--opnemen` (live); `tests/evals/test_bronselectie_eval.py` bewaakt dat de standaard
  alles vindt wat nodig is en niets uitgeslotens voorstelt. Heeft het werkgebied deelvragen (ze staan
  alleen dan in de invoer), dan komt `deelvraag` erbij: de analist vroeg er zelf om. Die methode meet
  `--intake` per deelvraag, met `recall_pool` (wat de index vindt vóór de rangschikking), het profiel
  `F3F` als ijkpunt en de ablatie per vlag van het `Zoekprofiel`; `--aanvullen` haalt alleen ontbrekende
  queries live op en laat een bestaande opname (bewijs) staan. Meetlogboek `bronselectie-2026-11-03`.
- **Zoeken en rangschikken per deelvraag** (`bepaling_opties`, `Zoekprofiel`): per regeling de index op
  alle termen samen (per knooptype) én per term apart; een samenstelling zoekt ook op haar delen
  (`splitsingen`, `(bezwaar AND *schrift*)`) en de telling vouwt een ellips uit (`ellipsen_uitgevouwen`:
  "bezwaar- of beroepschrift"); divisies van een beleidsregel zijn bepalingen; de kop van het deel komt voor
  de hele pool (`kop_raakt`); rangschikken is RRF (`RRF_K`, geen gewichten – geen set is groot genoeg om
  ze op af te stemmen). Het lemma bestaat als vlag maar staat uit (hielp niet). Daarna gaan de plaatsen om de beurt
  naar de regelingen, wet eerst (`per_regeling`, `om_de_beurt`, soort uit `bwb:soort` via `overzicht.RANG`), zodat
  een beleidsregel met lange divisies het kaartje niet vult; `lengte` (demping) bestaat als vlag en staat uit. Een treffer in de lijst van
  een term is het bewijs dat de bepaling die term raakt. Het dossier zoekt mee als vlag, en die vlaggen staan
  allemaal uit (meetlogboek `bronselectie-2026-11-04-dossier`): `dossier_velden` (aanleiding en doel),
  `dossier_lijsten` (een indexlijst per dossierterm; die verdringt de deelvraag), `dossier_omgeving` (artikel of
  eerste divisie, idf-gewogen; `omgeving_van`) en `gelijkenis` (`bwb_similarity` op deelvraag en
  praktijkvoorbeeld; vindt binnen de regelingen bijna niets). Een nieuwe dossieringreep krijgt een eigen vlag, en
  de eval-route `met <vlag>` gaat vanzelf mee via `DOSSIERVLAGGEN`.
- **Plek en bepaling uit de graaf, niet uit de IRI** (`agent/plekken.py`): de importer schrijft
  `bwb:vindplaats` en `bwb:inBepaling`. Een onderdeel telt voor zijn `inBepaling` (bij de Leidraad hangt
  `…:artikel:9:o:d` onder divisie 9.2); de IRI-knip (`_doel_van`) is alleen de terugval voor een wet.
  `_benoem` rekent de naam telkens opnieuw uit de bron-IRI ("Artikel 9.4 – Dagtekening aanslagbiljet –
  Leidraad Invordering 2008"), nooit uit een label dat er al stond – anders kwam de regeling er twee keer
  achter.
- **De queries gaan op bron-IRI's** (`q_uitgaand`, `q_inkomend`, `q_teksten`, `q_definities`,
  `q_opbouw`), niet op bwb-id + artikel: een selectie kan een lid, onderdeel of Leidraad-divisie zijn.
  Alleen geïmporteerde doelen (`?naar a ?type`): een verwijzing naar een regeling buiten de graaf is
  niet op te nemen.
- **De functie van een verwijzing** (`verwijzingsfunctie`): een vast patroon direct vóór het anker
  (`bwb:ankerTekst`) in de tekst van de verwijzende node – *definitie* (de node definieert een begrip),
  *uitzondering*, *delegatie*, *toepassing* – anders *onbekend*. Liever geen functie dan een geraden.
- **Eén kandidaat per bepaling** (`Verzameling`), sterkste rol wint; wat gelijk is aan, binnen of rond
  een selectie valt (`in_selectie`, op de IRI-vorm), wordt geen kandidaat. Het label is de vindplaats
  uit de IRI plus de citeertitel (`_benoem`).
- **Niets valt stil weg**: elke methode heeft een plafond (`MAX_*`) en meldt `aantal`, `volledig`,
  `ms`. Een falende methode wordt `volledig: false` en laat de rest staan; falen ze **allemaal**, dan
  is de run mislukt (`error` met `soort: "graaf"`), geen lege uitkomst.
- **Eén ingang**: `bronnen_run.zoek_run`, de zoekfunctie van de bronselectie (spoor J); ze zegt alleen of het
  zoeken lukte, wat er gevonden is leest de bronselectie per deelvraag bij de api. De actie `bronnen_zoeken`
  gaat naar de bronselectie (`BRONSELECTIE_ACTIES`). Een open voorstel telt met één regel (`is_open`: ook niet
  `vervallen`, de api zet die vlag als de laatste klare run het niet meer vond).
  "Welke artikelen gaan over X?" blijft de overzichtsroute, ook binnen een werkgebied. Een weigering van de api (`geen_vertrekpunt`) is een antwoord.
- Tests: `tests/werkgebied/test_bronnen_vinden.py` (functiepatronen, methoden tegen een nep-graaf, het
  api-contract uit de bron, run, taak).

### Lex stelt deelvragen voor (`agent/deelvragen.py`, vervolg op fase F)

Deelvragen bij een werkgebied zijn optioneel (open keuze 4); de api bewaart ze
(`api/app/werkgebied_deelvragen.py`). Voorstellen is de taak `voorstellen` van de deelvragen-agent
(`deelvragen.voorstellen_kern`; het eigen endpoint `/v1/deelvragen-runs` is met F3e vervallen): werkgebied
ophalen, zonder analysevraag `geweigerd` (`soort: "invoer"`) zonder modelaanroep, dan één aanroep op
`LLM_MODEL` met één tool (`stel_deelvragen_voor`, niet strict: het schema begrenst aantal en lengte, en `valideer` doet
de rest; het hele dossier van het werkgebied gaat mee via
`werkgebied_context.context_tekst`, en de bestaande deelvragen, zodat Lex er geen variant van bedenkt),
`valideer` (alleen vragen met een vraagteken, ontdubbeld, hoogstens `MAX_DEELVRAGEN`),
`POST …/deelvragen/voorstellen`. De agent vraagt per deelvraag ook de soort (`direct`/`begrippenkader`, G17;
`vraag_model_met_soort`, `met_soort`: een onbekende soort wordt `direct`) en stuurt `{vraag, soort}`; de intake
(`nodes/werkgebied.py`) gebruikt `vraag_model` zonder soort, met haar verzoek van vóór 2c-3. Het verbruik telt mee in de beurt. De api laat weg wat er al staat of is
afgewezen. Tests: `tests/werkgebied/test_deelvragen.py` (het contract `DeelvraagVoorstellen` uit de api-bron).

### Lex annoteert het werkgebied (`agent/werkgebied_annotatie.py`, fase B)

Binnen een werkgebied annoteert Lex in één run de bepalingen die nog **nieuw** zijn – alleen van
bronnen met rol *analyseren*, per lid zoals de keuzekaart. Ingang: `POST /v1/runs` met `werkgebied_id`
en `modus: "werkgebied_annoteren"` of de actie `werkgebied_annoteren` (de reeks, in `_stroom_voor`). Getypt
("annoteer wat nog niet geannoteerd is") kiest de centrale agent de annotatie-agent met taak `werkgebied`:
het voorstel met de bevestiging (`werkgebied_voorstel`, F3c).

- **De werkvoorraad komt van de api** (`GET …/annotatie-werkvoorraad`), nooit van de browser.
- **Drie bereiken** (`ChatRequest.bereik` + `deelvraag_id`, en zo ook in de `bevestiging`): het hele
  werkgebied; alleen de bronnen onder alle actieve deelvragen (`bereik: "deelvragen"`, de taak `deelvragen`
  van de annotatie-agent of de actie `deelvragen_annoteren`); of die onder één deelvraag (het onderwerp, of
  "deelvraag 2" via `deelvraag_op_nummer`). De api filtert; de teksten zeggen waar het over gaat (`plek`) en
  wat buiten het bereik blijft. Zijn er meer bepalingen dan bronnen, dan zegt Lex waarom (een artikel met leden
  per lid) en welke bronnen het meest bijdragen (`_bronnen_en_bepalingen`). Bij het hele werkgebied noemt Lex de kleinere werkvoorraad onder de
  deelvragen, als die er is (`_alternatief`, best-effort). Een weigering van de api (404, 409
  `niet_actief`/`geen_deelvragen`) is een antwoord (`weigering`), geen storing.
- **Nooit starten zonder bevestiging.** Zonder `bevestigd` antwoordt Lex met aantal, schatting
  (mediaan van eerdere annotatiebeurten, of eerlijk "nog geen"), budget en wat er niet meegaat, en het
  bericht draagt een `bevestiging` (`{soort, werkgebied_id, aantal, schatting}`) waar de werkplek een
  knop bij toont. Met `bevestigd: n` draait hij alleen als `n` gelijk is aan de actuele werkvoorraad;
  anders "de werkvoorraad veranderde" met een nieuwe bevestiging.
- **Dezelfde stroom als een reeks** (`reeks_stroom` + `beurt_fabriek`): per eenheid de gewone beurt met
  `hergebruik: auto`, eigen `run_id` `<run>.<n>`, events en berichten zoals op de keuzekaart; `ouder` is
  `{bron_iri: "urn:wa:werkgebied:<id>", label: "werkgebied <naam>"}`. Stop en budget tussen eenheden;
  een fout in één eenheid stopt de rest niet. Hoogstens `PLAFOND` (40) per run.
- **Aan het eind** een samenvatting (geannoteerd, mislukt, niet aan bod gekomen en waarom, wat buiten
  het plafond bleef) als gewoon bericht met het `run_id` van de hele run.
- **Een deel van de werkvoorraad** (ADR-012): `eenheden` neemt alleen de doorsnede met wat de api als nieuw geeft
  (`deel_van`), en `bevestigd` telt die doorsnede. `budget_aandeel` stopt de run tussen twee bepalingen zodra de volgende
  (de mediaan, of het gemiddelde tot nu toe, uit de `meting`-events) er niet meer in past (`binnen_aandeel`); de poort van
  de api blijft gelden. Zo werken de kinderen van een regie zonder overlap en binnen hun aandeel.
- Tests: `tests/annotatieketen/test_werkgebied_annotatie.py`.

### Het plan van een regie (`agent/regie/plan.py`, ADR-012)

Zuiver en deterministisch, uit de stand bij de api: `plan_bronnen` (per deelvraag die niet klaar is een taak) en
`plan_annoteren` (de werkvoorraad zonder overlap: elke bepaling naar de eerste deelvraag waaronder ze valt; hoogstens
`PLAFOND`; krimpt tot de bovenkant `MARGE × mediaan` in het resterende budget past; per kind een aandeel `AANDEEL ×
schatting`, zonder schatting het budget gelijk verdeeld). `plan_id` hasht alleen het werk, niet de schatting. Wat niet
meegaat, staat in `buiten` met de reden, ook een bepaling die al een annotatie heeft (`_al_geannoteerd`: "al een annotatie en overgeslagen", met haar stand). `kind_verzoek` maakt het `ChatRequest` van een kind: de actie `bronselectie`
op de deelvraag, of `deelvragen_annoteren`/`werkgebied_annoteren` met `bevestigd`, `eenheden` en `budget_aandeel`.
**Begrippen uitwerken** (`plan_begrippen_uitwerken`, actie `regie_begrippen`, of getypt "werk alle begrippen uit"):
per begrip dat nog niet af is één taak, in de volgorde van de begrippenlijst. Niet af is: geen definitie, geen uitleg,
geen eigen toelichting (de vindplaatsregel telt niet, `bronmodel.begrip`) of geen voorbeeld (`ontbreekt`). Een vervangen
of afgewezen begrip gaat niet mee. Hoogstens `PLAFOND_BEGRIPPEN` (30) per regie. De schatting per begrip is de som van de
mediaan per kaartactie (uit de kaartvoorstellen) over wat het mist, en het plan krimpt tot de bovenkant in het budget past.
Het kind is dezelfde klik als *Werk het begrip volledig uit* (`begrip_uitwerken` met het begrip als onderwerp); de bundel
noemt per begrip hoeveel kaartvoorstellen er wachten.
Tests: `tests/centrale_agent/test_regie_plan.py`.

### De regisseur (`agent/regie/regisseur.py`, ADR-012)

Een regie verdeelt het werk in een werkgebied over deelgesprekken: een eigen stroom in `_stroom_voor` (zoals de reeks),
geen node. Ingang: de acties `regie_bronnen`, `regie_annoteren` en `regie_begrippen` (`REGIE_ACTIES`, geen taak van een agent), of
een getypte opdracht met "per deelvraag" (`opdracht_in`, alleen een verzoek; met bronnen én annoteren eerst de
bronnenronde), of "werk alle/de begrippen uit" (de begrippen; "werk het begrip termijn uit" is één begrip en gaat naar de
begrippen-agent).
`tests/centrale_agent/test_regisseur.py` haalt elke vraag uit de routerings- en gespreksset erdoorheen: geen ervan mag erin vallen.

- **Eerst een bevestiging** (`soort: "regie"`, `plan_id`): zonder `plan_id` gelijk aan het plan van nu alleen het voorstel,
  met kosten, de grens op tegelijk en wat niet meegaat.
- **Dan de regie bij de api** (een delegatie van soort `regie`, `/v1/delegaties`; 409: er loopt er al een), een hartslag
  elke `HARTSLAG_S`, en per taak een kindgesprek (`ouder_id`, `delegatie_id`) met een gewone run langs `start_beurt` (`ouder_run_id`, budgetpoort aan). Hoogstens
  `REGIE_PARALLEL` (2, max 3) tegelijk, met een semafoor; volgen is `await` op de taak van het kind. De bronnenronde zoekt
  vooraf één keer (`zoek_run`), zodat de kinderen niet op elkaar wachten.
- **Stoppen** van de regierun stopt de lopende kinderen (`_stopwacht`), en wie nog wacht, start niet.
- **De bundel** komt uit de stand bij de api na afloop: opgeleverd, wacht op jou (voorgestelde bronnen, markeringen te
  beoordelen, wat niet aan bod kwam), mislukt of niet aan bod. Het bericht draagt het artefact `regie`.
- **Geen besluit.** `API_AANROEPEN` is de lijst api-methoden die de regisseur gebruikt; de test toetst de code en een hele
  ronde ertegen. Opnemen, uitsluiten, beoordelen, afronden en accorderen staan er niet in.
- **Eén trace**: `_voer_uit` draait in een eigen taak onder de span `graph_qa.regie`, elk kind onder `graph_qa.regie.taak`;
  een kind-run erft die context. Logregels `regie_taak` en `regie_afloop`.

### Lex stelt een werkgebied samen (`agent/werkgebied_intake.py`, `nodes/werkgebied.py`, activiteit 1)

"Kunnen we een werkgebied samenstellen?" of "ik wil een wetsanalyse uitvoeren" (`is_werkgebiedvraag`)
start een **intake** (en met dezelfde kaartjes vult Lex het dossier van een bestaand werkgebied aan, zie
*Aanvullen* onderaan): één vraag per kaartje in de volgorde van de methode (spoor F, F2) – naam, dan
de startactiviteiten (aanleiding, context, doel, typologie, activiteiten; G8), analysevraag, praktijkvoorbeeld, het
juridisch scenario (`scenario_opzet`, G10c), deelvragen, wat valt erbuiten, de regeling(en) (het zoekbereik, `werkgebied.regelingen`) en de gebeurtenis (dezelfde kaart als de
bronselectie, `bronselectie.gebeurtenis_opties`) – en een samenvatting met *Aanmaken*. Bepalingen kiest het
samenstellen niet meer (4 nov 2026): na het aanmaken stuurt de beurt-driver `opgeslagen.vervolg` (de bronselectie),
en de werkplek start die als volgende beurt. De
werkgebied-worker staat naast `antwoord` en `annotatie` achter de ingang, en ketent met niets.

- **Routering.** Een klik op een kaartje (`ChatRequest.intake_actie`) en een startzin gaan zonder
  modelaanroep naar de worker, vóór elke andere regel; `_stroom_voor` laat een klik nooit een harde
  werkgebiedroute in. Een getypt antwoord op het open kaartje herkent de centrale agent
  (`OPEN_KAARTJE` in de context van de beurt, de overdracht `beantwoord_kaart`); een andere vraag krijgt gewoon antwoord.
- **`State.intake` staat niet in de per-beurt-reset**: een tussenvraag laat de intake en het open
  kaartje staan. `intake_actie` wél.
- **Alles wat er ligt, is de context van Lex** (besluit van de gebruiker, 20 okt 2026). `dossier` (de
  startzin plus `werkgebied_context.context_tekst` over `als_werkgebied`) gaat mee in **elke**
  voorstelaanroep en zoekopdracht. Een stap bereidt zijn kaartje opnieuw voor zodra de hash van het
  dossier veranderde (`voorbereid` per stap, `dossier_hash`); het model draait één keer per stand van
  het dossier (`model_hash`), gedeeld door de stappen. Terugbladeren zonder iets te wijzigen kost dus
  niets; een gewijzigd antwoord geeft nieuwe voorstellen, en wat de analist al koos blijft kiesbaar
  ("eerder gekozen"). De tests eisen het dossier in de modelinvoer.
- **Terugbladeren** (‹ n van N ›, de vaste stappen van `STAPPEN`): `wijzig` mag
  vanaf elke stap naar een eerdere, vanaf de
  samenvatting naar elke stap. Het kaartje draagt `terug`/`beantwoord`, en `vooringevuld` komt dan uit
  het eerdere antwoord (`eerder_antwoord`).
- **De volgorde is een stapmachine** (`verwerk`), nooit het model. Een klik op een kaartje dat al
  beantwoord is (`stap` ≠ de huidige) verandert niets: Lex toont het huidige opnieuw. Een kaartje van
  een andere intake: "loopt niet meer". De naam is verplicht; de rest is over te slaan.
- **Aanleiding en doel** zijn de vaste lijsten van de Leidraad in eigen woorden (`AANLEIDINGEN`,
  `DOELEN`; de Leidraad is BRM-materiaal en hoort niet letterlijk in deze publieke repo), plus eigen
  tekst; doel is meerkeuze. Context en praktijkvoorbeeld zijn vrije tekst, zonder voorstel – een
  praktijkvoorbeeld verzint Lex niet.
- **Het model stelt alleen voor** (`stel_voor`, op `LLM_MODEL_ROUTER`, één tool, niet strict – het schema begrenst aantal en lengte): naam,
  voorselectie van aanleiding en doel (enum-sleutels; een onbekende valt weg), analysevraag en een
  onderwerp om mee te zoeken. Een startzin zonder inhoud kost bij de naam geen aanroep; een storing
  levert een kaartje zonder voorstellen.
- **Deelvragen** stelt Lex voor met `deelvragen.vraag_model` op `LLM_MODEL` (zelfde prompt als de
  deelvragenrun, met het hele dossier); zonder analysevraag niet, en dat staat op het kaartje. Het
  kaartje is meerkeuze met `meer_tekst`: eigen deelvragen komen als `teksten`. Elke vraag één keer
  (`normaliseer`, gelijk aan de api), met herkomst `lex` of `analist`.
- **Regelingen komen uit de graaf** (`regeling_opties`): eerst wat het dossier bij naam noemt (niet wat
  erbuiten valt), dan het overzicht van het onderwerp, dan het overzicht per deelvraag (hoogstens
  `MAX_DEELVRAAG_ZOEK`; `onderwerp_van_deelvraag`). Delen waarvan de kop raakt aan wat buiten het
  werkgebied valt, noemt de toelichting. Eigen tekst bij de regelingen is een nieuwe zoekopdracht.
- **"Weet ik (nog) niet"** (`ONBEKEND`) staat altijd bij de regelingen. Lange velden houden hun alinea's
  (`_met_alineas`), en een getypte regeling naast aangevinkte is een zoekopdracht die het aangevinkte laat staan.
  De afbakeningstekst (`afbakening`) noemt alleen wat erbuiten valt; de regelingen staan in een eigen veld (het
  zoekbereik), en de bepalingen kiest daarna de bronselectie per deelvraag (spoor J). Tot 4 nov 2026 had het
  samenstellen per deelvraag een kaartje met bepalingen (F3f); een bewaard kaartje met de stap `bepalingen` gaat nu
  naar de gebeurtenis (`BEPALINGEN_WAS`, `OUDE_STAPPEN`).
- **Aanmaken doet de beurt-driver** (`beurt._maak_werkgebied`), na het `werkgebied_aanmaken`-event:
  `POST /v1/werkgebieden` met het dossier, de deelvragen, het zoekbereik en de `intake_id` (idempotent bij de
  api). Bronnen kiest daarna de bronselectie per deelvraag; mislukt het werkgebied zelf, dan `error` met `foutcode: werkgebied_niet_aangemaakt`.
  Het bericht draagt het artefact `{soort: "werkgebied", ref: {werkgebied_id}}`.
- **Het kaartje reist mee**: een `vraagkaart`-event (vorm `api/app/gesprek_contracts.Vraagkaart`) en
  het veld `vraagkaart` op het bericht, zodat het na herladen nog te beantwoorden is.
- **Aanvullen: het dossier van een bestaand werkgebied** (`modus: "aanvullen"`, `aanvul_intake`). "Kun je
  het praktijkvoorbeeld toevoegen?" leverde eerst deelvragen-voorstellen op: er was geen taak voor het
  dossier, dus de supervisor van toen pakte de dichtstbijzijnde. Nu:
  - **Ingang**: de centrale agent kiest `werkgebied` met taak `aanvullen` (getypt), of de actie
    `dossier_aanvullen` (`models.INTAKE_ACTIES`, geen taak van een agent en dus niet in `ACTIE_TAAK`). Beide
    zetten `State.intake_modus` (per beurt gereset). De prompt zegt ook: past geen taak, kies dan geen agent.
  - **Het thema** (spoor I7): een stap `thema` die alleen bij het aanvullen bestaat (`KAARTSTAPPEN`; het
    samenstellen houdt `STAPPEN`), na het praktijkvoorbeeld (`VOLGORDE_AANVULLEN`). De node haalt het voorstel
    zonder model bij de api (`…/thema-voorstel`, uit de WTI-rechtsgebieden van de bronnen) en vinkt het eerste
    aan als er nog geen thema is; alleen een thema dat op het kaartje stond telt. De samenvatting toont namen,
    de wijziging stuurt de TOOI-URI. *Kies een thema* (de suggestie) is `dossier_aanvullen` met die tekst.
  - **Welke velden**: `dossiervelden_in(vraag)` (woorden → stap; *afbakening* en *buiten* → `buiten`), en
    zonder genoemd veld de lege velden (`lege_velden`). Is niets leeg, dan noemt Lex wat er staat, zonder
    kaartje. Alleen `DOSSIERSTAPPEN` (naam, aanleiding, context, doel, typologie, analysevraag, praktijkvoorbeeld,
    thema, buiten, regelingen, gebeurtenis; `DOSSIERVELD`) en het scenario (`AANVULSTAPPEN`); deelvragen en bronnen
    blijven bij de deelvragen-agent.
  - **Beginstand uit het werkgebied** (`antwoorden_uit`, de omgekeerde richting van `als_werkgebied`):
    aanleiding en doel als eigen tekst zonder keuze, de afbakening bij `buiten` (de hele tekst, tot 4000
    tekens). `intake["werkgebied"]` bewaart het dossier met deelvragen en bronlabels, zodat `dossier` en
    `stel_voor` het hele werkgebied zien. Vooringevuld komt uit `eerder_antwoord`, ook voor vrije tekst.
  - **Stappen**: alleen de gevraagde (`intake["stappen"]`), ‹ n van N › daarover. Overslaan laat het veld
    staan. ‹ vraagt de werkplek de vorige stap van het samenstellen: `verwerk` neemt de laatste gevraagde
    stap die daar niet na komt. Een praktijkvoorbeeld en de context hebben geen voorstel en dus geen
    modelaanroep; voor de naam stelt Lex altijd voor (er ligt een dossier).
  - **Samenvatting** draagt `{wijzigingen: [{veld, label, toen, nu}]}` (`wijzigingen`; witruimte en een
    slotpunt tellen niet). Zonder wijziging "Er verandert niets." en geen *Opslaan* – `verwerk` weigert
    `opslaan` dan ook. `aanmaken` en `opslaan` horen elk bij hun eigen modus.
  - **Opslaan**: de node haalt eerst het werkgebied. Is de revisie veranderd (ook door een eerdere
    geslaagde opslag), dan een nieuwe intake op de stand van nu met de antwoorden van de analist ernaast
    (`op_nieuwe_stand`), geen wijziging. Anders een `werkgebied_wijzigen`-event (`wijzigverzoek`: alleen de
    gewijzigde velden, de revisie van het begin, en het samenvattingskaartje).
  - **De beurt-driver** (`beurt._wijzig_werkgebied` → `WetsanalyseApi.wijzig_werkgebied`, PATCH) legt het
    bericht vast met het werkgebiedartefact en een zin uit de wijziging (`wijzig_tekst`). 412 (iemand was
    net eerder): niets opgeslagen, en het samenvattingskaartje komt terug zodat opnieuw opslaan op de
    nieuwe stand landt; 404: het werkgebied bestaat niet meer; anders `error` met `foutcode:
    werkgebied_niet_gewijzigd`. De revisie in de historie is van de analist (`X-User-Id`).
- Tests: `tests/werkgebied/test_werkgebied_intake.py` en `tests/werkgebied/test_werkgebied_context.py`.

### De bronselectie per deelvraag (`agent/bronselectie.py`, `nodes/bronselectie.py`, spoor J)

"Help mij de bronnen bij dit werkgebied te bepalen" laat Lex de deelvragen één voor één afwerken met
vraagkaarten: eerst, als die nog leeg is, de gebeurtenis (`bs_gebeurtenis`, zie hieronder), dan kiezen (`bs_kies`), de kernbepalingen (`bs_bepalingen`), wat eraan hangt
(`bs_afhankelijkheden`), afronden (`bs_afronden`) en *Hoe wil je verder?* (`bs_verder`). Een eigen worker
achter de ingang, naast de intake; zie `docs/architectuur/bronselectie-per-deelvraag.md`.

- **Een treffer bij een deelvraag is een kernbepaling van die deelvraag** (4 nov 2026), ook als er elders al bronnen
  zijn opgenomen (`bronnen_vinden._deelvraag`; voorheen `aanverwant`, buiten het kernkaartje). Het kernkaartje telt
  de bronnen van de deelvraag met de rol van de fase (`_telling`), dus geen "geen kernbepalingen" naast een gevuld paneel.
- **Zelf bepalingen noemen is een voorstel** (4 nov 2026, één lijn met de voorstellen van Lex): de actie
  `bepaling_toevoegen` (suggestie *Noem een bepaling* bij werkgebied en deelvraag, in `BRONSELECTIE_ACTIES`) en de
  regels op het compacte kaartje komen uit bij `noem`. `bs_toevoegen` vraagt zo nodig bij welke deelvraag, daarna
  één bepaling per regel (`meer_tekst`, `regel: REGEL_BEPALING`). `bepaling_treffers` ontleedt elke regel
  (`bepalingen_uit_tekst`) en zoekt haar via de api in de echte boom (`zoek_bepalingen`); elke treffer gaat als
  voorstel bij de deelvraag (`api.noem_voorstel` → api `POST …/voorstellen`, bewijs `genoemd`; rol `kern`, of
  `afhankelijkheid` bij ‘als context’ of in die fase). Daarna het compacte kaartje van de deelvraag (`_kaart_hier`,
  zonder zoekronde): de analist leest en besluit in het paneel. Lukte niets, dan staat het noemkaartje er weer met
  de regels en de reden. Geen treffer-kaartje en geen zoekvenster op het artefact.

- **De stand staat bij de api, niet in de state** (`GET …/bronselectie`, api §*Bronselectie per deelvraag*):
  elke beurt leest hem vers. Hervatten (herladen, ander gesprek, collega) is dus `start` op de stand van nu;
  een tussenvraag raakt hem niet. De node schrijft niets in `State`.
- **Routering zonder model**: een klik met `intake_id` `bs-<werkgebied>` (de intake heeft een uuid-hex), de
  actie `bronselectie` (`models.BRONSELECTIE_ACTIES`, geen taak van een agent), of de vaste zin
  (`is_bronselectievraag`, met werkgebied) – die gaat vóór het startzinpatroon van het samenstellen, en dat
  patroon sluit hem uit ("werkgebied … bepalen" nam hem anders over). Getypt kiest de centrale agent `werkgebied`
  met taak `bronselectie` – ook voor "zoek bepalingen bij deelvraag 2": de losse zoekknop is weg, en de actie
  `bronnen_zoeken` gaat naar de bronselectie. Een deelvraag aangewezen in de werkplek (`onderwerp`) of genoemd ("deelvraag 4",
  `deelvraag_nr_in`) gaat voor.
- **Het kaartje van de bepalingen is compact** (`kaart_bepalingen`, `weergave: paneel`, besluit gebruiker 3 nov 2026):
  geen vinkjes, wel de telling (`samenvatting: {kandidaten, opgenomen}`). Beslissen gebeurt in het paneel naast het
  gesprek, dat de api rechtstreeks aanroept. **`actie: klaar`** raakt geen besluit en schuift alleen de fase door;
  wat dan onbeslist is, is niet gekozen. Een getypte bepaling raakt de besluiten ook niet, en het kaartje blijft
  staan tot *Klaar*. Keuzes op een bepalingenkaartje (een oud kaartje met vinkjes) beslissen niets meer.
- **Een klik wordt een stap** (`verwerk`); er is geen *later*. **Eigen tekst op een bepalingenkaartje is een bepaling die de analist zelf
  toevoegt** (`bepalingen_uit_tekst`: artikel en lid uit de tekst, de regeling uit de tekst via
  `overzicht.regelingen_in_vraag` of – als het werkgebied er één heeft – uit het werkgebied; dan
  `GET …/bepalingen` voor de treffers en `POST …/bronselectie/{d}/voorstellen`, zodat ze in het paneel staat). Geen artikel, geen eenduidige regeling of een onbekende bepaling: een zin
  en hetzelfde kaartje. Eigen tekst op het afrondkaartje is een onderzoekspunt. Iets toevoegen kan later altijd
  door de vragen opnieuw te doorlopen (*Bepaal de bronnen bij deze deelvraag*, *verder onderzoeken*). Alles is
  idempotent bij de api, dus een dubbele klik wordt verwerkt op de stand van nu. Een 412
  geeft het kaartje van nu met "Iemand anders werkte intussen …".
- **Zoeken** is `bronnen_run.zoek_run` (zonder model) wanneer er nog niet, of op een andere stand van het
  werkgebied (selectie, dossier), gezocht is; na het opnemen dus opnieuw, voor de afhankelijkheden. `start` zoekt
  eerst opnieuw als de stand verouderd is, ook als alle deelvragen al af waren: pas daarna weet de api welke
  afronding door de nieuwe voorstellen weer open staat. Een lege fase slaat Lex over met een zin.
- **Uit code, niet van het model**: `beperkingen` (afgekapt, mislukt, verouderd), `controle_tekst` (zoek-,
  juridische en beoordelingsdekking apart, met `SLOT` alleen als alles beoordeeld is – nooit "volledig").
- **Uit gaan** `token`, `vraagkaart` (`modus: "bronselectie"`, `deelvraag_id`) en het artefact
  `{soort: "bronselectie", ref: {werkgebied_id, deelvraag_id?}}`. `tests/runs/test_contract_drift.py` toetst de stappen
  tegen api en werkplek.
- **De gebeurtenis en de grondslag** (`agent/zoekvragen.py`, zoekvragen a–d, skill
  `references/zoekvragen-bronselectie.md`, plan `~/.claude/plans/zoekvragen-bronselectie.md` PR 3). Het zoeken op de
  woorden van de analist mist de wet ("de schuld laten vervallen" tegen "kwijtschelding", meetlogboek
  `bronselectie-2026-11-04-dossier`); de wet ordent zich naar haar gebeurtenissen.
  - `gebeurtenis_opties`, zonder model: de dossiertermen (met de naam) in de index, elke treffer naar de koppen erboven
    (`plaats_in_opbouw`; bij een beleidsregel alleen de hoofddivisie), per kop een idf-gewicht, uit de kop de
    gebeurtenissen (`kop_gebeurtenissen`: na het nummer, zonder "Algemene bepalingen over", geknipt op komma en "en",
    hoogstens `MAX_WOORDEN`). Wat het dossier letterlijk noemt (`genoemd_in`: het woord zelf, geen gedeelde stam) gaat
    voor.
  - `bs_gebeurtenis` (`kaart_gebeurtenis`): gevraagd als het werkgebied nog geen gebeurtenis heeft en de analist nog
    niet begon, of als de vraag het woord noemt (*Vraag Lex* bij het lege veld). Kiezen of typen is een `PATCH` van
    het werkgebied (met de revisie); daarmee verandert de invoer van de bronnenrun en zoekt Lex opnieuw. Overslaan
    slaat niets op. De node geeft `stel_voor` mee (zonder graaf geen voorstel, en dan geen kaartje).
  - `grondslag`: één zin noemt de gebeurtenis (woordbegin, `_raakt_woord`: "vallen" raakt "gevallen" niet) én draagt
    een signaal van bestaansrecht (`BESTAANSRECHT`; een zin die met "Geen" begint beperkt, zoekvraag b). Geen
    beleidsregel. Weg als de tekst méér raakt aan wat buiten de afbakening valt dan aan de gebeurtenis (zoals
    `bepaling_opties`; de afbakening noemt de gebeurtenis vaak zelf). Eerst de bepalingen onder een kop met de
    gebeurtenis, in documentvolgorde, dan de rest; om de beurt per regeling (`om_de_beurt`).
  - `pool` (PR 4; sinds PR 5 in de bronnenrun, per gebeurtenis in `bronnen_vinden.Pools`): vanaf de grondslag de
    **omgeving** (de delen van een wet of lagere regeling waarvan de kop de gebeurtenis draagt, `zoek_opbouw`) met per
    lid de zoekvraag uit de tekst (`zoekvraag_van`: c gevolg vóór d invulling vóór b voorwaarde/procedure/tijd – de
    laatste uit de JAS-regels voor voorwaarde en tijd), en d buiten de wet (de subdivisies van de beleidsregel bij de
    gebeurtenis of die naar de grondslag verwijst, `q_subdivisies`; de definities van termen in a–c,
    `bronnen_vinden.definities_in`). `genoemd_in` telt ook een vervoeging met een lange stam ("uitbetaald" →
    uitbetaling; het begin groeit mee met de stam, zodat "belasti" de belastingrente niet noemt).
  - **De deelvraag kiest in de pool** (PR 5, `opties_bij_deelvraag`, in `bronnen_vinden._deelvraag` zodra er een
    gebeurtenis is): de vraagvorm wijst de zoekvraag aan (`VRAAGVORM`: "onder welke voorwaarden" b, "wat kan iemand
    doen als" c, "wat is een" d, "wie kan" a); de woorden van die vorm (`METHODEWOORDEN`) en lege woorden
    (`LEGE_WOORDEN`) zoeken niet mee. Een woord weegt naar zijn zeldzaamheid in de pool (idf), de passende zoekvraag
    telt als het sterkste woord, en bij gelijke stand gaat wie de gebeurtenis noemt voor. Het zoeken op de woorden
    (`bepaling_opties`) vult alleen aan als de pool te weinig geeft (`PLAATSEN_WOORDEN = 0`: vaste plaatsen hielpen
    niet). Zonder gekozen regelingen zijn de regelingen waarvan een kop de gebeurtenis draagt het bereik
    (`regelingen_van_gebeurtenis`), niet de hele graaf. Een uitsluitstam die in de helft van de omgeving staat, telt
    niet ("belastin"). Recall nodig per deelvraag (eval-route `zoekvragen (PR 5)`): 0,10 → 0,29, 0,22 → 0,44,
    0,36 → 0,46, bezwaar 0,53 → 0,40.
  - **De woordenkloof** (PR 6): staat een woord van de deelvraag in geen kandidaat ("rekeningafspraak"), dan zoeken
    de woorden die het dossier er in dezelfde zin naast zet in zijn plaats (`brugtermen`, samen zo zwaar als één
    woord). `gebeurtenis_opties` weegt de dossiervelden (`VELDGEWICHT`: de gekozen gebeurtenis 3, naam en
    analysevraag 2, het praktijkvoorbeeld 0,5); staat de gekozen gebeurtenis in geen kop (een voorwerp,
    "bankrekening"), dan gaan de handelingen voor waaronder de bepalingen met het woord vallen (`onder_voorwerp`).
    `genoemd_in` eist bij een woordgroep elk inhoudswoord ("uitvoeren" noemt "uitvoering overheidsvordering" niet).
    In het gesprek (`bronselectie`, via de `toets` van de node en de `ContextVar` `_TOETS`): een eigen woord dat in
    geen regeling staat (`ontbrekende_woorden`) noemt Lex bij de start en bij een deelvraag zonder kernbepalingen,
    met de brugtermen; een voorwerp als gebeurtenis (`is_voorwerp`) laat het gebeurteniskaartje terugkomen, ook na
    het begin.
  - **De zoekversie** (`bronnen_run.ZOEKVERSIE`): een hash van `bronnen_vinden`, `deelvraag_zoeken`, `zoekvragen` en
    `zoektermen`, meegestuurd bij `start_bronnen_run`. Meldt de zoekdekking een andere versie, dan zoekt de
    bronselectie opnieuw bij het hervatten. Zonder dat bleef op acceptatie de uitkomst van de oude code staan.
  - Meten: `uv run python -m eval.bronselectie_eval --zoekvragen --set <set>` (de plek van de gebeurtenis van de set,
    met en zonder naam, en de recall van de grondslag op `zoekvraag: a`). Ontwikkelset kwijtschelding: plek 1 / 3,
    recall 0,67, precisie 0,25. Een brede gebeurtenis ("aansprakelijkheid") vult de grondslag met een heel
    hoofdstuk; de blinde meting (`verrekening-concept`) komt in PR 7.
- Tests: `tests/werkgebied/test_bronselectie.py` (de cyclus met vier deelvragen, hervatten, de vaste zin, de beurt, de
  gebeurtenis) en `tests/werkgebied/test_zoekvragen.py` (koppen, signalen, de voorstellen en de grondslag tegen een nepgraaf).

### Het werkgebied als context in het gesprek (`agent/werkgebied_context.py`)

Draagt een beurt een `werkgebied_id`, dan haalt `answer_stream` het werkgebied bij de api
(`agent._werkgebied_stand`, per beurt vers, samen met de peildatum) en zet `als_blok` het in `State.werkgebied_context`;
`memory_context` geeft het naast de focus aan de centrale agent en elke specialist – ook met
`Settings.enable_memory_context` uit (een veld zonder env-variabele, dus alleen in tests uit te zetten). Context, geen filter; zonder api of bij een storing leeg. Per deelvraag noemt het dossier de soort en de gebeurtenissen van haar stappen
("- Wanneer …? (direct; gebeurtenissen: S01.2 verlenen van uitstel)", 2c-3); zonder koppelingen en met de soort
`direct` is de regel byte-gelijk. Dezelfde
`context_tekst` voedt de intake en de deelvragenrun. De bronnenrun krijgt het dossier in zijn
invoer (`invoer.dossier`, api); alleen de methode `deelvraag` leest het, en dan voor de rangschikking en het
weglaten van wat buiten de afbakening valt. Meer vraagt eerst een meting (PLAN spoor F, *Vervolg*).

### Vraag Lex op een object (`agent/onderwerp.py`, F3b)

Vanuit een deelvraag, bronselectie, kandidaat, begrip of het werkgebied leidt één *Vraag Lex* naar het
gesprek, en ook vanuit een **bepaling** (`bron_iri`) of een **stuk uit een bronconnector** (`connector`, `stuk_id`),
die geen werkgebied nodig hebben (ontdubbelen PR 5). Voor die twee haalt `onderwerp.haal` niets bij de api: het blok
noemt wélk object het is, en Lex haalt de tekst zelf met zijn tools. Een actie op een bepaling zonder werkgebied
blijft een fout (geen werkgebied om in te werken). Het verzoek draagt alleen `onderwerp: {soort, werkgebied_id, id?, label?}` (`models.Onderwerp`);
`answer_stream` haalt het object per beurt bij de api (`onderwerp.haal`: het werkgebied, de dekking, de
kandidaten, het begrip met zijn open kaartvoorstellen) en zet het blok in `State.onderwerp_context`.
`memory_context` geeft het vóór het werkgebiedblok aan de centrale agent en elke specialist, ook met
`Settings.enable_memory_context` uit.

- **Context, geen filter en geen route.** De ingang kiest zoals altijd; het onderwerp zegt alleen
  waar de vraag over gaat. `focus.bij_onderwerp` houdt het object vast voor een vervolgvraag zonder chip
  (`ingang_node` om `_kies` heen); een aangewezen markering vervangt het weer (`bij_advies`).
- **Een markering is geen soort.** Die vraag blijft `modus: "advies"` met `context`, byte-gelijk aan wat
  de werkplek al stuurde (`frontend/lib/vraagLex.test.ts`).
- **Niets valt stil weg.** Een object dat de api niet (meer) kent, of een storing, geeft het label uit de
  werkplek met de zin dat de gegevens niet op te halen waren. De kop is *AANGEWEZEN IN DE WERKPLEK*,
  niet "ONDERWERP" (dat woord draagt de onderwerp-afbakening in de systeemprompt).
- **`actie`** (`ACTIE_TAAK`, F3c): een klik op een suggestie is een vaste handeling – een taak van een
  agent, zonder model gekozen (zie *De agents achter de centrale agent*). De validator `_actie_kiest_de_route`
  neemt het werkgebied uit het onderwerp als het verzoek er geen draagt, eist er een, sluit `modus`,
  `doel`, `doelen` en `intake_actie` uit, en laat `bevestigd` alleen toe bij `BEVESTIG_ACTIES`. Alleen
  `werkgebied_annoteren` zet een modus (de reeks).
- Tests: `tests/routes/test_onderwerp.py` (contract, blok per soort tegen een nep-api, focus, de beurt, de
  api-routes uit de bron).

### De agents achter de centrale agent (`agent/agents/`, `nodes/agent_taak.py`, F3c, ADR-005)

Naast `antwoord`, `annotatie` en `werkgebied` (met de taak `aanvullen` het dossier aanvullen, zie hierboven)
kiest de centrale agent **`deelvragen`**, **`begrippen`**, **`annotatie`** en **`regels`** met de overdracht `taakagent`,
met een taak uit een vaste lijst (`agents/register.py`, `register.AGENTS`). Tot ADR-016 §A7 deed de supervisor dat met een `TAAK:`-regel. De tekstpatronen die vroeger
harde routes vóór de supervisor kozen (`is_bronnenvraag`, `is_begrippenvraag`, `is_kaartvraag`,
`is_verdiepvraag`, `is_werkgebied_annoteervraag`) zijn **weg**: getypte tekst zonder vaste vorm gaat naar de centrale
agent. `_stroom_voor` kent alleen nog `intake_actie`, het werkgebied annoteren als modus/actie (de
reeks) en `doelen`.

- **Kiest het model een agent, dan wint die keuze van de harde regels op de herschreven vraag**
  (leesvraag, begrippen lezen, overzicht); alleen een leesvraag in de oorspronkelijke tekst gaat voor. Het
  herschrijven van een vervolgvraag ("…gedekt door de annotaties?") zette de keuze anders om (eval 21 okt 2026).
- **Een `actie` kiest zonder model** (`models.ACTIE_TAAK`: actie → agent + taak), net als een `doel`. De
  werkplek stuurt hem bij een klik op een suggestie of een knop in de werkgebiedbalk. `modus:
  "begrippen_verdiepen"` (de bevestigingsknop) wordt de actie `begrippen_meedenken`.
- **De vorm** (`agents/__init__.py`): per agent een `Taak`-enum, een Pydantic-`Invoer` en de gedeelde
  `Uitkomst` (`status` ok/bevestiging/geweigerd/fout, `reden`, `voorstellen`, `artefact`, `bevestiging`,
  `tekst` uit code, `meting`), en `async voer_uit(invoer, ctx)`. Een model alleen in een stap die een
  oordeel of formulering vraagt, als één strict tool (`MODEL_TAKEN`); de rest draait aantoonbaar zonder
  (`tests/centrale_agent/test_agents.py` met `FakeLLM([])`).
- **De parameters** komen uit wat er ligt (`register.parameters`): het werkgebied, het aangewezen object
  (of dat de focus vasthoudt), en wat code uit de vraag leest – "deelvraag 2" (`deelvraag_nr`, de n-de
  actieve) en de term van een begrip (`kaart_beurt.termen_uit`). Nooit uit modeltekst.
- **De deelvragen-agent** (`agents/deelvragen.py`): `voorstellen` en `verbeteren` (herformuleren of
  splitsen, `deelvragen.verbeteren_kern`: één strict tool, `valideer_verbetering` – precies één nieuwe
  vraag of 2–4, anders `geen`) landen als voorstel bij de api – een verbetering met `vervangt` (F3d), zodat
  overnemen de oude deelvraag vervangt; `dekking` per actieve
  deelvraag uit de api (stand, bronnen met rol, open kandidaten).
- **Het artefact volgt het object** (F3d): een taak op één deelvraag (`verbeteren`, en `dekking` met een
  deelvraag) levert `{soort: "deelvraag", ref: {werkgebied_id, deelvraag_id}}`
  (`beurt.deelvraag_artefact`); zonder deelvraag het werkgebiedartefact. Een taak op één
  begrip levert `{soort: "begrip", ref: {werkgebied_id, begrip_id, kaart_run_id?, actie?}}`
  (`kaart_beurt.begrip_artefact`). De systeemtekst draagt de skillrol
  `deelvragen` (`deelvragen.systeem`), ook in de intake.
- **De begrippen-agent** (`agents/begrippen.py`): `voorstellen` (`begrippen_beurt.begrippen_kern`),
  `meedenken` (`begrippen_verdieping.verdieping_kern`; zonder `bevestigd` het voorstel met bevestiging),
  de vijf kaartacties (`kaart_beurt.kaart_kern`, dezelfde kaart-run als de knop; na een definitievoorstel van `scherper`
  stelt Lex in dezelfde beurt voorbeelden voor op dat voorstel, `scherper_met_voorbeelden`, omdat een begrip zonder
  voorbeeld niet te accorderen is), `uitwerken`
  (B-6, in één beurt: brondefinitie (niet als er al een letterlijk overgenomen definitie staat: die vond alleen nog dezelfde term in andere wetten) → zonder definitie scherper → de uitleg in B1 en de toelichting (als ze er nog
  niet zijn) en voorbeelden (tenzij er al een voorbeeld staat dat eronder valt én een dat er niet onder valt,
  `voorbeelden_compleet`; met alleen het ene oordeel vult Lex aan, vraag gebruiker 17 dec 2026; dezelfde regel geldt
  voor `scherper_met_voorbeelden`, en wie expliciet om voorbeelden vraagt, krijgt ze altijd), en tot slot de relaties (`relaties`, zonder model; een
  storing bij de api kost alleen die stap, en hun voorstellen tellen niet mee als kaartvoorstellen). Zonder overgenomen
  definitie rusten uitleg, toelichting en voorbeelden op het definitievoorstel van de beurt (`op_voorstel` naar de
  kaart-run, `_voorgestelde_definitie`); de api maakt ze verouderd als de analist die definitie niet of anders overneemt.
  De slotzin noemt alleen wat Lex in deze beurt voorstelde, en de relaties alleen als er voorgesteld zijn. Voor alle begrippen tegelijk: de regie *Werk alle begrippen uit*, zie *Het plan van een
  regie*) – en na elke losse kaartactie noemt Lex het volgende logische stuk
  (`kaart_beurt.VOLGENDE`: definitie → uitleg → voorbeelden → relaties)
  en `relaties` (`GET …/relaties`, zonder model). Het begrip komt van het onderwerp (`als_rij`) of uit de
  term (`los_op`, zie *Welk begrip*). Geen skillrol: de regels voor begrippen staan in de keten en de toetsen, en
  `references/begrippen.md` is methode-uitleg (besluit 7 nov 2026).
- **Welk begrip** (`agents/begrippen._begrippen`, `kaart_beurt`). De termen komen uit de woorden van de analist, alleen
  zonder termen uit de herschreven vraag (`register.parameters`: `herschreven`): een herschrijving voegde een begrip toe
  dat niemand noemde (e2e 5 nov 2026). Noemt de vraag twee begrippen, dan wint de vraag van het onderwerp; het onderwerp
  vult alleen aan wat ontbreekt, en is nooit zijn eigen vergelijking (`zonder`). Geen exacte naam: `naaste` (de kern van
  de naam, zonder haakje, in de term of andersom; de meeste gedeelde woorden). Meer dan één, en noemt de getypte vraag er precies één bij zijn volle naam of een alternatieve term (op woordgrenzen; bij meer de langste), dan is het dat begrip (`kaart_beurt.in_de_vraag`, de vraag via `Context.extra`): acceptatie 17 dec 2026, de term was alleen "aantal" bij "werk het begrip aantal termijnen uit". Anders: de **keuzekaart**
  (`keuzekaart`, `modus: "begrip"`, stap `begrip_kiezen`, `intake_id` `bk-<werkgebied>`; `Uitkomst.vraagkaart`). De klik
  draagt taak en id's in de `waarde` (`uit_keuze`) en gaat zonder model terug naar de taak (`_begrip_keuze` in
  `nodes/supervisie.py`). Een term die niets oplevert, wordt een zin, nooit het onderwerp. Bij een vergelijking noemt elke
  tekst beide begrippen (`samenvatting`, `melding`).
- **De annotatie-agent** heeft twee taken hier: `werkgebied` en `deelvragen` (alleen de bronnen onder de
  deelvragen, of onder één; `werkgebied_annotatie.werkgebied_voorstel`), het voorstel met de bevestiging. Met `bevestigd` blijft het de eigen reeks, want die draait per bepaling een
  gewone beurt.
- **De regels-agent** (`agents/regels.py`, kern `agent/regels_kern.py`; ADR-018 bijlage A §2.2, §4, §5; fase 4b, R5):
  een taakagent zonder profiel; de taak `uitwerken` vraagt een model per blok, en `voorstellen` één losse stap per run
  voor de naam van de uitvoer (`MODEL_TAKEN`, zie hieronder). Taken `inventariseren`
  (de dragers per soort – afleidingsregel, rechtsbetrekking met voorwaarde, tijdsaanduiding die een tijdstip afleidt (een
  Operator met operanden in haar tekst, want de relatiecatalogus laat geen `invoer` of `operand` naar een Tijdsaanduiding
  toe) – van onder naar boven langs de keten van de api; duidt een drager zelf een regelbegrip aan, "bepalen
  van het aantal termijnen", dan volgt de uitvoer daaruit, `regelbegrip_kern`), `voorstellen` (ADR-021 §7: per uitvoer zonder regel een **voorstelkaartje** op de tab Regels via
  `POST …/regels/voorstellen`, met uitvoer, soort, markeringen en het concept omgezet naar contract v2 – termen zijn
  alleen bestaande begrippen, een woord of een waarde; wat geen begrip heeft, staat in `ontbreekt` (`regels_kern.voorstel`,
  `term_v2`, `geval_v2`). De soort volgt uit het waardebereik van de uitvoer (`SOORT_VAN_BEREIK`, bijlage A: waar/onwaar of
  opsomming → beslisregel, getal, bedrag, aantal, percentage, datum, tijdstip, duur → rekenregel; zonder waardebereik de
  dragers), een vaste uitkomst blijft binnen het bereik (`_binnen_bereik`), een woord past bij de soorten ernaast
  (`_woord_past`, op `soorten_in` uit `operatoren.json` zodra die gegenereerd is), en een begrip zonder waardebereik
  staat in `ontbreekt`. Code beslist, geen model. Na de beoordeling Termijnen (18 dec 2026, ADR-021 bijlage B §*Na de
  beoordeling Termijnen*): de **uitvoer** op het kaartje is een naam (`Drager.uitvoer_naam`: het uitvoerbegrip, wat het
  regelbegrip bepaalt, een korte formulering van hoogstens 8 woorden die niet met een hoofdletter begint, anders het
  label van de bepaling), nooit een afgekapte wetszin; een operand zonder markeringsbegrip is het begrip dat zo heet
  (`begrip_van_element`); een vaste duur ("een maand", "zes weken") is een waarde; een operatorbegrip
  (`Dossier.is_operator`, klasse Operator of een naam uit `operatoren.json`) krijgt geen vraag om een waardebereik, en
  "termijn na" wordt het woord *na*; een hele zin is geen term. **Kaartjes die iets zeggen** (tweede beoordeling 18 dec
  2026: "deze info zegt mij echt helemaal niks"; ADR-021 bijlage B §*Voorstelkaartjes die iets zeggen*): uit code komen
  `bron` (`element_id`, `label` "Invorderingswet 1990, art. 9 lid 5" uit `bron_label`: de regeling uit het label, artikel
  en lid uit de iri, een divisie als "bepaling 9.3"; `citaat` de letterlijke dragertekst, `citaat_kaart`, hoogstens
  `MAX_CITAAT` 600 tekens op een woordgrens) en `grondslag` (`grondslag`: waarom dit een regel is in gewone taal, "art. 9
  lid 5 rekent met “na”: een berekening van een datum"; `waarom` blijft de redenering van de code, voor de audit);
  `ontbreekt` is een lijst **korte begripsnamen** (`kaart_ontbreekt`: een vraag om een begrip of waardebereik wordt de
  naam, één keer per `naamsleutel` – één/een, lidwoord en rol weg –, nooit een operator, vaste waarde of zin; een zin
  zonder begrip en wat geen vraag om een begrip is, gaat naar `signalen`; de vraag om de uitvoer valt weg, die stelt
  `uitvoer_vraag`). Een concept zonder uitvoerbegrip en zonder begrip of bewerking in een uitkomst of voorwaarde
  (`heeft_inhoud`, "In dat geval worden de voorlopige teruggaven in één keer uitbetaald") wordt **geen kaartje**: de
  slotzin van de beurt noemt die bepalingen (`meting.zonder_kaartje`). Voor de kaartjes zonder uitvoerbegrip doet
  `voorstellen` **één modelstap per run** voor alle samen (`regel_uitvoernaam.vraag`, `Rol.REGEL_UITVOERNAAM`, modelkeuze
  `stap:regel_uitvoernaam`, alleen met het model van de beurt, dus de tokens tellen op de run): per kaartje label, citaat,
  soort en invoer; het model geeft met één strict tool een korte naam, de soort van het waardebereik en een reden. Code
  toetst (`regel_uitvoernaam.toets`: hoogstens 8 woorden, geen zin, geen regelbegrip, geen operator of waarde, geen
  bestaand begrip) en zet wat slaagt in `uitvoer_vraag {naam, soort, waarom}` en als `uitvoer`; anders `null` en heet het
  kaartje naar de bepaling. Een storing kost alleen de namen. *Begrip maken* op het kaartje (de api,
  `…/voorstellen/{id}/uitvoerbegrip`) maakt het begrip; Lex niet. **Lex schrijft geen regel**: `POST …/regels` staat niet in
  `agent_toegang.TOEGESTAAN`; de jurist kiest *Regel maken* of *Niet nu* op het kaartje. Hoogstens `MAX_VOORSTELLEN` per
  beurt; de stand `starten` bij de api), `volledigheidstoets` (de gaten van de api, niet nagerekend), `uitsluiting_toetsen`
  (per paar gevallen: sluiten uit, sluiten niet uit, niet vast te stellen; en kringen in de keten) en `voorbeelden`
  (normaal, niet vervuld en grenswaarden uit de voorwaarden van één regel, uitkomst open). **Hij leest, hij bouwt niet na**:
  de weergaven `lijst` en `skelet`, de begrippen met `primair`, de regels en de hiërarchie komen van de api; de
  weergaven leest `lees_dossier` tegelijk, hoogstens `PARALLEL_LEZEN` (8) aanroepen, in de volgorde van de bronnen
  (review dec 2026, GK7; eerder tot 120 aanroepen na elkaar). Een
  voorstel is geen regel: maken en accorderen doet de jurist, en een ontbrekend begrip maakt de agent niet (het staat in
  `ontbreekt`, ook als de tekst van de invoer begrippen noemt). Een voorwaarde zonder eigen begrip is een signaal, geen
  ontbrekend onderdeel (de jurist geeft de voorwaarde in de gevallen haar termen; ADR-021 kent dat gat niet meer); de tekst van een Rechtsbetrekking levert geen
  invoer (de partijen zijn geen invoer). Een uitvoer buiten het werkgebied is een signaal, en het lidwoord komt uit de
  tekst (anders leeg). De stand gaat pas na een vastgelegd voorstel naar "in behandeling". Een 409 `uitvoer_heeft_regel` (er is al een regel) of `voorstel_besloten` is geen fout; een 422 komt als ontbrekend onderdeel in de tekst. Aanroepen in `agent_toegang.TOEGESTAAN` (zie api §*Werkvoortgang*).
  In de werkplek: *Stel regels voor* (actie `regels_voorstellen`) en drie andere suggesties bij een werkgebied, `/regels` als lijstcommando; het dossier
  noemt de stand per uitvoer (`werkgebied_context._werkvoortgang`, byte-gelijk zonder). Niet in de regie (4d).
  Tests: `tests/werkgebied/test_regels_agent.py`.
- **Lex werkt een regel uit** (taak `uitwerken`, `agent/regel_beurt.py`, `agent/regel_kaart.py`,
  `agent/regel_kaartacties.py`; ADR-021 bijlage B). *Bespreek met Lex* op een regel, of de acties `regel_uitwerken`
  (alles), `regel_gevallen`, `regel_uitleg`, `regel_toelichting` en `regel_voorbeelden` (`regels.ACTIE_BLOK`; zonder
  actie kiest `regel_beurt.actie_uit` het blok uit de vraag, met één blokwoord dat blok, anders `alles`).
  - **Welke regel.** De regel waarop de jurist klikte, of die in het onderwerp of de focus; maar noemt de getypte vraag
    een regel ("werk de regel betalingstermijn uit", "bepalen invorderingsrente", een naam tussen aanhalingstekens na
    "regel"), dan leest code die naam (`regel_beurt.regelterm_uit`, in `register.parameters` als `regelterm`; een klik
    draagt er geen) en zoekt de agent hem op in de regels van het werkgebied (`regel_beurt.welke_regel`) met dezelfde
    ladder als bij een begrip: `kaart_beurt.exacte` op naam, uitvoer of wat het regelbegrip bepaalt, anders `naaste`;
    een vervangen regel telt niet. Precies één: die wint van de focus. Meer: noemt de vraag er één voluit
    (`in_de_vraag`) of is de regel in de focus erbij, dan die; anders de **keuzekaart** van de begrippen
    (`kaart_beurt.keuzekaart(soort="regel")`, stap `begrip_kiezen`, `intake_id` `bk-…`, waarde
    `regels/<taak>:<regel>:<blok>`), en de klik gaat via `supervisie._begrip_keuze` naar de regels-agent. Geen: de focus
    blijft en Lex zegt welke regel hij neemt; zonder focus vraagt hij het (review dec 2026, L1). Een eigen stap
    `regel_kiezen` vraagt het contract van api en werkplek; dat is er nog niet.

  Per blok één
  **kaartrun** bij de api, zoals de kaart van een begrip: `POST …/regels/{r}/kaart-runs` met de actie, dan
  `regel_kaart.regel_stroom`: de run met zijn invoer ophalen (`?invoer=true`), `…/loopt`, de budgetpoort, rekenen,
  boeken op `regelkaart-<run>` en `PUT …/uitkomst`. Elk faalpad meldt `…/mislukt` en een `error`-event met `soort`
  (`api`, `actie`, `budget`, `model`). De api bevriest de invoer (de regel met regeltekst en passages, en de termen:
  begrippen met klasse en waardebereik, de woorden van `operatoren.json`) en toetst wat terugkomt.
  - **`regel`** (de gevallen): het model kiest per term een **id uit een enum** (de begrippen van de invoer zonder de
    uitvoer en het regelbegrip, de woordcodes, of `waarde` met een tekst) in een strict schema; **code bouwt de
    `Geval`-objecten** van contract v2 (`bouw_geval`: een deel met één voorwaarde is een `Voorwaarde`, met meer een
    `Groep`), nummert dubbele labels en meldt dezelfde gevallen als er al staan. Eén voorstel `gevallen`, geel, met de
    twijfel van het model als aandachtspunten. Een ongeldig geval (een lege `waarde`, een term buiten de lijst) valt
    alleen zelf weg, met een aandachtspunt; een voorwaarde zonder begrip (een losse waarde "waar") valt weg, want ze
    toetst niets. Zo ook een geval buiten de grenzen van het contract (meer dan 20 termen in een uitkomst of
    voorwaarde, een groep van meer dan 20 voorwaarden, meer dan 40 delen): code kapt nooit af, want een voorwaarde
    minder is een andere regel, en zonder deze toets weigerde de api de hele uitkomst (review dec 2026, L2). Een
    voorbeeld met meer dan 40 waarden valt net zo weg. De lijst zegt dat de uitvoer er bewust niet in staat (meting
    [regels-uitwerken-2026-12-18](../architectuur/metingen/regels-uitwerken-2026-12-18/README.md)).
    Na de beoordeling Termijnen (ADR-021 bijlage B §*Na de beoordeling Termijnen*): de prompt zet uitvoer, onderwerp en
    tijd onder **VAST** (`RegelInvoer.vast`; ze staan niet in de enum en zijn geen ontbrekend begrip), operatorbegrippen
    onder **BEWERKINGEN** (een bewerking, nooit invoer) en laat een operatorbegrip "termijn na" weg (`duur_na`): een duur
    na een tijdstip is het woord *na* (de skill, *Tijdsaanduiding*). Code toetst de vorm zoals de poort van de api
    (`vormfout`): waarden en bewerkingen wisselen elkaar af, een uitkomst of voorwaarde begint en eindigt niet met een
    bewerking, een voorwaarde noemt een begrip; zo'n geval valt weg met een aandachtspunt. Hoogstens één geval zonder
    voorwaarden, als laatste (`onderscheid`: code zet het achteraan en zegt dat); twee gevallen zonder of met dezelfde
    voorwaarden worden een aandachtspunt, nooit een stille keuze. Bij het woord *na* staat de duur links en het tijdstip
    rechts; `regel_kaartacties.duur_voor_tijdstip` zet een omgedraaide volgorde terug als de soorten vastliggen (meting
    18 dec 2026). Een aandachtspunt knipt pas boven `MAX_PUNT` tekens, op een zinsgrens. Een melding noemt een begrip bij naam, nooit bij uuid
    (`met_namen`, in `_slot` en `regel_beurt.samenvatting`).
  - **`uitleg`** en **`toelichting`**: een tekst op de gevallen (de B1-toets van de begrippen loopt over de uitleg);
    **`voorbeelden`**: hoogstens vier, alleen met invoerbegrippen uit de gevallen (zonder operatorbegrippen, zoals de api
    ze telt), zonder dubbelen tegen wat er staat.
    Zonder gevallen met een term vraagt de code geen model (`GEEN_GEVALLEN`), en weigert de api zelf met 409
    `geen_regel`, tenzij de run rust op een open voorstel `gevallen` (`op_voorstel_id`).
  - **`alles`**: eerst `regel`; staat er daarna een open, niet verouderd voorstel `gevallen` (`GET …/kaart-voorstellen`),
    dan `uitleg` en `voorbeelden` op dat voorstel; anders op de regel zelf (uitleg alleen als die leeg is). De
    toelichting hoort er niet bij (ADR-021 bijlage B): Lex zegt in de slotzin dat hij haar apart schrijft
    (`regel_beurt.TOELICHTING_APART`). Een kaartrun geeft zijn verbruik mee op `opgeslagen` (`verbruik`); de regelbeurt
    telt het in haar `meting`-event mee, apart onder `elders` (`Verbruiksmeter.tel_elders`), en boekt het niet dubbel. Stopt de
    jurist de beurt, dan zegt Lex dat de beurt gestopt is en noemt hij alleen de stappen die al voorstellen opleverden
    (`regel_beurt.GESTOPT`, review dec 2026, L5).
  - **Loopt dezelfde actie al** (een andere klik, `nieuw: false`), dan wacht Lex op die run; geeft de api een klare run
    terug, dan neemt hij die. In beide gevallen telt hij de open voorstellen van díe run na (`regel_beurt._van_run`,
    `GET …/kaart-voorstellen`) en geeft hij de `melding` van de run door; hij zegt niet dat er voorstellen open staan
    als er geen zijn (review dec 2026, L4).
  - **`interpretatie`** is geen kaartrun van het model maar de **leesronde** (`leesronde.plan_regel`: de passages van
    de regel als vertrekpunt, één subagent voor wetsgeschiedenis en één voor rechtspraak), met de bevestiging
    `sa_start`; ook via de klik `interpretatie_zoeken` met een regel als onderwerp, die langs dezelfde weg gaat
    (`supervisie._leesronde` → regels-agent, actie `interpretatie`; de node `leesronde_plan` kent geen regel, en beide
    leggen het plan voor met `leesronde.leg_voor`). Na het lezen maakt
    `leesronde._als_regelvoorstel` een kaartrun `interpretatie` en zet per geciteerde bron een voorstel
    `interpretatie` terug (promptversie `leesronde-1`, zonder model). **De ronde is afgeremd** (beoordeling Termijnen:
    466k tokens en niets relevants): de twee subagents lopen na elkaar (`Leesplan.parallel` = 1, bewaard in het plan van
    de delegatie) onder een eigen plafond (`PLAFOND_REGEL`, 150k samen; het laagste van dit en een kwart van het
    weekbudget geldt, `subagent.plan_klaar(plafond_plan=)`), en de opdracht zegt: citeer geen stuk dat niets over de regel
    zegt, en zoek niet breder als er niets is. **Het plafond is hard** (meting 18 dec 2026: ~551k): `voer_plan_uit` leest
    het verbruik van een kind van de run zelf (`Run.meter`/`Run.verbruik`, gezet door `beurtmeting.gemeten`; op Azure
    zijn `run.events` leeg), geeft het volgende kind als grens wat er over is (`ChatRequest.budget` → `State.budget` →
    `max_tokens`, het laagste van dit en de profielgrens; `POST /v1/runs` weigert het veld), en start bij het plafond
    niets. De kaart noemt één getal (`subagent.startkaart`: het plafond, anders de `begroting` uit de profielgrenzen).
    Zet de subagent een stuk in het veld `niet_relevant` van zijn rapport (`sjablonen/rapport.py`, naar de ouder via
    `sjabloon.rapport_voor_ouder`), dan is het geen vondst en geen voorstel; code leest het veld, niet de tekst. De
    duiding van een stuk begint waar zijn id het stuk opent (vooraan een regel of na een zinseinde, `leesronde._plek`),
    ook als de bevindingen op één regel staan, en het voorstel draagt het model van de subagent (`door.model`).
  - Een 404/409/422 van de api is een zin (`regel_beurt.WEIGERING`), geen fout. **Lex neemt niets over**: overnemen
    en afwijzen zijn van de jurist en staan niet in `agent_toegang.TOEGESTAAN`. Het artefact is de regel (`soort`
    `regel`, met `kaart_run_id` en `actie` in de ref). Een rol `Rol.REGEL_KAART` (`stap:regel_kaart`); de herkomst van
    de uitkomst (`model`) en de boeking noemen het model dat die modelkeuze geeft (`modelkeuze.model_voor`), niet
    `LLM_MODEL` (review dec 2026, L3; bij een begrip net zo met `stap:kaartactie`, `begrip_kaart.py`).
  Tests: `tests/werkgebied/test_regel_kaart.py`, de verzoeken in `tests/context/test_modelverzoeken.py`
  (`regel_kaart_<actie>`).
- **De meting van de regels-agent** (`eval/regels_meting.py`, bijlage A §7.1 en §7.4): op een bevroren set
  (`eval/regelsets/<naam>.json`, schema `regelmeting/1`: een dossier `regelset/1` plus de verwachting) de recall per
  dragersoort, per veld recall en precisie (soort, uitvoer, invoer op volgorde, aantal gevallen, grondslag), de gaten en de
  uitsluiting met kringen; exit 1 onder de grenzen van §7.4. Verwachte regels met dezelfde uitvoer telt het als één
  (`samengevoegd`), een concept koppelt op de uitvoer of anders op de grondslag, en een kant van een paar mag
  `{regel_id, geval}` zijn. `klein.json` toetst het script; de set van Termijnen komt uit
  sessie 4c. Het deel *Voorstellen* (`meet_voorstellen`, ADR-021 §7) meet de kaartjes van `voorstellen`: uitvoer, soort,
  de invoerbegrippen als verzameling (in het concept en op het kaartje) en het aantal voorwaarden per regel
  (`metingen/regels-voorstellen-2026-12-18/`). `uv run python -m eval.regels_meting eval/regelsets/klein.json --naar <map>`;
  `tests/evals/test_regels_meting.py`.
- **Uitvoering**: `agent_taak` draait de async agent op de event loop van de beurt
  (`agents/uitvoering.draai`, `Bouw.loop`), events via een thread-veilige wachtrij; stoppen via
  `Context.gestopt`. Hij emit `status`, de tekst als `token`, en `artefact`/`bevestiging`; de beurt-driver
  legt die op het bericht en het `opgeslagen`-event. Een storing wordt een zin in het gesprek
  (`STORING`), zonder api `ZONDER_API`. Een onbekende taak: Lex vraagt wat hij moet doen.
- **Kaartacties en verdieping boeken zelf** (eigen run bij de api); `voorstellen`/`verbeteren` van de
  deelvragen gebruiken het model van de beurt en tellen mee in het verbruik van de beurt.
- **De eigen endpoints zijn weg** (F3e): `/v1/bronnen-runs`, `/v1/begrippen-runs`, `/v1/kaart-runs` en
  `/v1/deelvragen-runs` gebruikte alleen de werkgebiedpagina, die Lex nu in het gesprek vraagt.
  `tests/werkgebied/test_deelvragen.py` bewaakt dat ze niet terugkomen. De stromen erachter (`bronnen_stroom`,
  `begrippen_stroom`, `kaart_stroom`) blijven: de agents gebruiken ze.
- Tests: `tests/centrale_agent/test_agent_uitvoering.py` (de spike), `tests/centrale_agent/test_agents.py`, `tests/runs/test_agent_contracten.py`,
  en per kern de bestaande `test_begrippen_beurt`, `test_bronnen_vinden`, `test_begrip_tools`,
  `test_begrippen_verdieping_run`, `test_werkgebied_annotatie`. Routering meten: scenario F in
  `eval/golden_gesprek.jsonl`.

### Lex leest begrippen (`tools/begrip_tools.py`, `nodes/begrippen_lezen.py`, `agent/kaart_beurt.py`, fase F4)

Wat juristen in werkgebieden als begrip vastlegden, over alle werkgebieden heen; het werkgebied van het
gesprek staat vooraan. **Een begrip is een analyse-uitkomst** met een status, geen wettelijke definitie en
geen vindplaats: de tools staan met de annotatietools in `AFGELEIDE_TOOL_NAMEN`, dus hun resultaten tellen
niet als bron, niet in de grounding en niet in het bronregister. De prompt (TOOLKEUZE 7) zegt: noem status
en werkgebied, geen aanhalingstekens om een begripsdefinitie, wettekst apart ophalen.

- **`search_begrippen` zoekt in de graaf, de api bevestigt** – de vorm van `search_annotaties`.
  `q_begrippen` vraagt kandidaat-id's uit de NL-SBB-projectie (`urn:wa:graph:werkgebied:*`: `prefLabel`,
  `altLabel`, `definition`, `wa:status`), `Q_REGISTER` de projectiehash per werkgebied; daarna
  `POST /v1/begrippen/verifieer` (`agent/begrip_read.py`). Wat de api niet meer kent valt af, status en
  werkgebied gelden zoals de api ze nu kent (de status is de ene status van de api, `agent/stand.py`, met `te_doen`
  als reden; het filter `status` zet de tool voor de graaf om naar de opgeslagen status, plan-statussen), en wijkt de hash van een werkgebied af van wat de api nu zou
  projecteren, dan is het resultaat `partial`/`volledig: false`. De graaf levert tot `MAX_GRAAF` (500) kandidaten; de api bevestigt ze in porties van `MAX_KANDIDATEN` (50), want *te doen* selecteert ook geaccordeerde begrippen voor en 56 kandidaten gaven eerder ten onrechte *onvolledig* (acceptatie, 16 dec 2026). Het resultaat zegt wat er gezocht is (`gezocht`: zoekterm, status, werkgebied); een afgekapte zoekslag telt niet als onvolledig als een volledige met dezelfde vraag in de beurt staat (`begrippen_stand`). De leesroute zoekt met 50 (`nodes/begrippen_lezen.LIMIET`). Een haperende graaf of api is nooit een
  lege lijst (`begrens_begrippen_antwoord`). **Nul treffers is geen bewijs**: het resultaat draagt `geen_treffers` (wat
  er gezocht is, en hoeveel begrippen er wél liggen), en die zin vervangt het antwoord als de beurt verder niets las
  (`alleen_begrippen_gezocht`, ook buiten de leesroute). De e2e-test van 5 nov 2026 gaf 0 bij 21 concepten: de projectie
  klopte (status `ok`, geen achterstand) en concepten staan erin, dus het lag aan de argumenten van het model. Elk woord
  moet nu ergens staan, niet alles in één veld (de regel van de api); vulwoorden en meervoud zoeken niet (`_woorden`),
  en `werkgebied_id` mag de naam zijn (`dct:title` van het kader). De argumenten staan voortaan in `tool_execution.filters`.
  Een rij met `herbeoordelen` (geaccordeerd, maar een dragende
  passage veranderde) noemt Lex zo (TOOLKEUZE 7): niet als vaststaand, met de vraag het op de kaart te
  herbeoordelen. `tests/begrippen/test_begrip_tools.py` draait de query tegen een
  nagebouwde projectie en leest `BegripStatus`/`BegripVerificatie` uit de api-bron.
- **`get_begrip`** leest altijd bij de api (`GET /v1/begrippen/{id}`): kaart, passages met actualiteit,
  relaties. De poort draagt `werkgebied_id` uit de state (`tool_execution.begrip_port`); de actor is
  de rungebruiker, nooit een toolargument.
- **De leesroute** (`is_begrip_leesvraag`: begrip(pen) plus een aanwijzing dat het om wat er al ligt gaat –
  *al, vastgelegd, geaccordeerd, hebben we, als begrip, status* – en geen handeling) → `begrippen_zoeken`
  zoekt vóór de eerste LLM-call, met een zoekterm alleen als de vraag hem aanwijst ("het begrip X",
  "X als begrip", tussen aanhalingstekens) en een status uit de vraag. Om nieuwe voorstellen vragen is
  een taak van de begrippen-agent; de leesvraag gaat vóór het model.
- **Kaartacties vanuit het gesprek** (sinds F3c taken van de begrippen-agent, `kaart_beurt.kaart_kern`):
  "zoek de brondefinitie van termijn", "maak de definitie van X scherper", "geef voorbeelden van X",
  "betekenisverschil tussen X en Y". Het begrip komt van het onderwerp, of uit `GET /v1/begrippen` (exacte
  naam of alternatieve term, werkgebied van het gesprek eerst); meer kandidaten → Lex vraagt welke,
  alleen een vervangen begrip → de opvolger. Starten gaat **direct**, zoals de knop (besloten 19 okt
  2026): `POST …/kaart-runs` en `begrip_kaart.kaart_stroom`, met zijn budgetpoort; loopt dezelfde actie
  al, dan wacht Lex. De uitkomst draagt een begripartefact (`soort: "begrip"`, F3d) met
  `ref: {werkgebied_id, begrip_id, kaart_run_id, actie}`.

## De overzichtsroute: "welke artikelen gaan over X?"

Een overzichtsvraag liet de keten eerst over aan het model: het koos tool en zoekterm
(`zoek_opbouw("invordering")` → 16 delen, `"invordering van belastingen"` → 0), stelde de opbouw zelf
samen (art. 31 en 63 Iw "buiten de hoofdstukken", terwijl de graaf H V en H VII zegt), typte nummers
en titels over (bereiken die 28.3a verbergen) en de bronnen en de 3D-graaf volgden uit die tekst. De
SPARQL was deterministisch; de keten eromheen niet. Nu is wat feitelijk is code (`agent/overzicht.py`):

1. **Herkenning is hard** (`is_overzichtsvraag`, op `zelfstandige_vraag` bij een vervolgvraag): "welke
   artikelen/bepalingen/hoofdstukken … gaan over X", "… hebben betrekking op X", "… regelen X", "waar
   is X geregeld", "overzicht van X". Leesvraag, doel en advies gaan vóór. Zonder gesprek geen
   modelaanroep. `onderwerp_uit` haalt X eruit; een genoemde regeling ("in de Awb", bij
   citeertitel of afkorting, `regelingen_in_vraag`) is de **afbakening**, geen zoekwoord.
2. **Het overzicht bouwen** (`bouw_overzicht`, in `nodes/overzicht.py` vóór de eerste LLM-call):
   delen met het onderwerp in hun opschrift (`zoek_opbouw`, alle pagina's) met hun bepalingen
   (`bepalingen_in_delen`); bepalingen die het onderwerp in hun **tekst** noemen
   (`bepalingen_met_onderwerp`, opgetild naar artikel of hoofddivisie); hun **plek in de opbouw**
   (`plaats_in_opbouw`) – binnen een gevonden deel staat een bepaling niet ook los, anders krijgt ze
   het meest specifieke deel mee; de **wettelijke definitie** (`definities_van`) en het
   **redactionele trefwoord** (`trefwoord_regelingen`, `dct:subject`). Opbouw en tekst vallen elk apart
   terug op het langste begin van het onderwerp dat iets oplevert. `semantic_search` doet bewust niet
   mee: altijd k treffers, geen ondergrens.
3. **Vaste volgorde, geen zoekscores:** regelingen op rang (wet → AMvB → ministeriële regeling →
   beleidsregel, `overzicht.RANG`), dan op aantal bepalingen in delen; delen en bepalingen in
   documentvolgorde (`padsleutel`, `natuurlijke_sleutel`). Dezelfde vraag, ook anders geformuleerd,
   geeft byte-voor-byte hetzelfde overzicht (gemeten: vier formuleringen, één hash).
4. **Geen model in de route.** Een modelduiding ging buiten het overzicht ("bevoegdheid, hoogte,
   evenredigheid" bij de bestuurlijke boete – niets daarvan staat in de graaf) en wisselde van vorm.
   De tekst is nu `samenvatting(ov)`: 2–4 vaste zinnen met de eigen koppen en getallen van het
   overzicht (kern, verder, "ook genoemd", definitie, afbakening, ingekort onderwerp), geteld in de
   woorden van de bron: "5 hoofdstukken met 35 artikelen", "1 afdeling", "8 artikelen" (`soortwoord`:
   een Leidraad-divisie telt als artikel, zoals de Leidraad zelf verwijst). Namen staan in de data, op
   één plek: `kop` per deel ("28 – Invorderingsrente"), `naam` per bepaling **zoals de bron haar noemt**
   (`bwb:label`: "Artikel 79.5a" → "art. 79.5a", "79.5" → "79.5" – de Leidraad wisselt zelf, en dat
   verschil wordt niet weggepoetst), `vindplaats` per definitie (`bronmodel.vindplaats`).
5. **Uitgangen:** een `overzicht`-event (de werkplek toont het als kaartje met paneel en bewaart het in
   `Bericht.overzicht`); de samenvatting als `answer` (`finalize_node` stuurt de `token`) en assistent-bericht na het
   `tool_use`/`tool_result`-paar (`voor_model`, voor vervolgvragen); in de `source_trace` de
   vindplaatsen (`bronrijen`). Route `overzicht_bouwen → verify → finalize`; `route_after_verify` gaat
   met een overzicht nooit naar een correctieronde (die zou het model alsnog laten schrijven).
6. **Bronnen en controle uit het overzicht:** `finalize_node` neemt de bronnen uit het overzicht;
   `check_grounding(..., overzicht=)` toetst elk genoemd artikel én deel ("Hoofdstuk II", "Titel 5.4")
   tegen het overzicht, inclusief de bovenliggende delen (`opbouw`).
7. **Geen sjabloon (ADR-008):** de route heeft niets wat een sjabloon oplost. Er typt geen model feiten
   over, en `state["overzicht"]` blijft nodig voor de controle en de route. Een `Antwoord` zou alleen
   een tweede drager van dezelfde gegevens zijn.

De tool `overzicht_onderwerp` (`_h_overzicht`) bouwt met dezelfde code een overzicht buiten de route (MCP,
vrije vragen) en pagineert per deel binnen de begroting. Onderwerp en afbakening kiest dan de aanroeper.
Punt 5 en 6 gelden daar **niet**: de tool levert alleen `voor_model`, dus geen `overzicht`-event en geen
kaartje, en `state["overzicht"]` blijft leeg. De controle en de bronnen zijn dan die van een gewoon
antwoord. Bouwt het overzicht niet (graaf weg), dan krijgt het model een foutresultaat en zegt het dat;
de werkplek toont dan geen kaartje. `tests/routes/test_overzicht.py` legt herkenning, samenstelling, volgorde,
de route en de eval-scorer vast.

## De leesroute: vragen óver bestaande annotaties

1. **Herkenning is hard** (`tools/annotatie_tools.py:is_leesvraag`): een onderwerp (annotatie, markering,
   element, klasse, …) plus een leeswoord en géén schrijfwoord (`markeer`, `classificeer`), of
   `modus: "annotaties_lezen"`. Een kale klassenaam telt níét – *Voorwaarde* is ook gewone juridische
   taal. Een leesvraag kan zo topologisch geen annotatie worden; `annoteer` en `emit` weigeren
   bovendien expliciet in de leesroute.
2. **Zoeken is een stap, geen keuze** (`nodes/annotatie_lezen.py`). Een overzichtsvraag mét klasse
   ("welke rechtssubjecten kennen we al") wordt `overzicht_annotaties`: de verschillende teksten per
   klasse met telling en vindplaatsen, gegroepeerd in graph-qa over dezelfde gecontroleerde
   zoekroute (hoogstens vijf pagina's van 100; daarboven `volledig: false`). "Andere", "elders" en
   "nog meer" zetten de bepaling uit de focus erbuiten (`uitgezonderd_bron_iri`). Anders voert
   `annotaties_zoeken` vóór de eerste LLM-call zelf `search_annotaties` uit, met filters uit de vraag (`jas_klassen.klassen_in_tekst`)
   en het doel. Het resultaat gaat als echt `tool_use`/`tool_result`-paar de historie en de
   `source_trace` in; daarna formuleert de agent, met de tools beschikbaar voor verdieping. Laat je dit
   aan de vrije toolkeuze over, dan antwoordt het model soms zonder te zoeken dat het niet kon
   raadplegen.
3. **Een storing wordt nooit een leeg antwoord** (`begrens_antwoord`): zonder bruikbaar zoekresultaat
   vervangt die het modelantwoord door een eerlijke melding, met een logregel. Die melding gaat **niet**
   in `messages`: anders leest het model zijn eigen "ik kon niet raadplegen" in de volgende beurt als
   feit. Die begrenzing vangt het vrije antwoord; het sjabloon `antwoord_annotaties` (`sjablonen/annotaties.py`) gaat er niet
   langs en gebruikt dezelfde meldingen: een storing of nul treffers is een `leemte` en de toelichting van het model vervalt.
   Getoond wordt de laatste zoekopdracht (pagina's voegen samen); `volledig` is ook onwaar bij een `volgende_offset`, want
   de api zet `volledig` alleen op de dekking van de projectie, niet op de paginering. `begrens_begrippen_antwoord` en
   `antwoord_begrip` delen zo `begrippen_stand`.

**Wat de doelbepaling leest is alleen deze beurt** (`doel._deze_beurt`). De thread bewaart alle
beurten; las `_doel_uit_toolcalls` de hele historie, dan filterde de leesroute op de wet van een
eerdere vraag en gaf "annoteer artikel 10" na artikel 9 een melding over meerdere artikelen.

**Het model ziet een compacte uitkomst** (`annotatie_tools.compacte_uitkomst`): status en
volledigheid vóórop, per treffer id, klasse, tekst, `vindplaats` ("BWBR… art. 9 lid 1"), aandacht,
alternatieven en een ingekorte toelichting – zonder `geproduceerd_door`, die per element de run van
de hele batch meedroeg. `get_annotatie` houdt het spoor (`trace`). Klassenamen worden vóór de api
genormaliseerd ("rechtssubjecten" → `Rechtssubject`); een 400/422 geeft de reden van de api mee als
`detail`. Een vraag met `modus: "advies"` is nooit een leesvraag.

De duiding-specialist (ook de adviesroute) heeft `get_annotatie` en `jas_klasse_opvragen`: een vraag
óver een markering moet het spoor en de alternatieven kunnen lezen. `jas_klassen` is in de schema's
een enum, met een contracttest tegen de klassenlijst van de api.

De annotatietools lopen via de api (`agent/annotatie_read.py`), niet via SPARQL: de api verifieert
zijn graafkandidaten tegen Postgres, en die controle mag niet te omzeilen zijn. De actor is de
rungebruiker; een CLI/MCP-client zet `ANNOTATIE_READ_USER_ID` uit vertrouwde configuratie – een
toolargument bepaalt nooit namens wie er gelezen wordt. `aantal` in een `tool_execution` staat er alleen
als het antwoord een lijst of element draagt.
