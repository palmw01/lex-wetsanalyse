# ADR-021 — Afleidingsregels terug naar de basis, op de blauwdruk van de begrippen

Status: **aangenomen (gebruiker, 18 dec 2026)** · Datum: 2026-12-18 · Vervangt delen van
[ADR-018](adr-018-afleidingsregels.md) (besluit 3 voorrang, 4 invoerlijst, 5 taalpatronen, 7 voorbeelden, 8 poort en
de dragerrollen) · Hoort bij: [ADR-003](adr-003-nl-sbb-begrippencontract.md), [ADR-006](adr-006-generieke-begrippen.md),
[ADR-010](adr-010-agentarchitectuur.md), [ADR-011](adr-011-relaties-tussen-markeringen.md),
[ADR-016](adr-016-centrale-agent-en-werkplaats.md), skill
[`references/afleidingsregels.md`](../../.claude/skills/wetsanalyse/references/afleidingsregels.md).

## Context

Voor begrippen (3a) staat de werkwijze: Lex stelt voor, de jurist maakt een begrip uit markeringen, laat het uitwerken
of bewerkt het ter plekke, en accordeert. Eén scherm, één vorm, generieke componenten.

Voor afleidingsregels (3b) is dat niet zo. Het regelobject van ADR-018 is dichtgegroeid: een aparte invoerlijst naast
de begrippen in de regel, voorwaarden als vrije tekst, voorrang tussen gevallen, verwijzingen naar gevallen van andere
regels, dragers met zes rollen per geval en een poort met zes soorten redenen. En de jurist kan geen regel maken of
bewerken: alleen Lex (een proef; in de meting van 8 dec klopte de invoer in 17%) en de import schrijven regels.

Op 18 dec 2026 zijn de bronnen opnieuw naast de code gelegd, in deze volgorde van gezag: het boek *Wetsanalyse* (stap
3b, h.4 klasse 6, h.6), de handleiding 1.0 (§3.5 b, p. 38–42, §3.6 c, §3.6.2 b), de afleidingsregelbibliotheek die
juristen en regelanalisten voor Termijnen opstelden (als meetlat, niet als norm; manifest in
`docs/wetsanalyse/referentieset-bibliotheek/`), en daarna de skill. De vergelijking staat in het plan van die dag; de
besluiten hieronder zijn van de gebruiker.

## Besluit

### 1. Eén object: de regel met zijn naam

Het boek maakt bij een afleidingsregel eerst een begrip "bepalen …" dat aard en functie aangeeft, en stelt dan de
regel op met de begrippen die er al zijn. In de bibliotheek is de regelpagina een begrippagina met de regel op de plek
van de definitie. In Lex zijn regel en regelbegrip daarom **één object in de UI**: de naam "bepalen ‹uitvoer›" is de
titel van de regelpagina en wordt daar bewerkt. Het regelbegrip blijft in de data (graaf, NL-SBB), maar krijgt geen
eigen kaartje of pagina. De werkwoordsvorm is **"bepalen"** (boek, handleiding), niet "bepaal".

### 2. Drie soorten, met de zinnen van de handleiding

| Soort | Zin (de api leidt hem af) |
|---|---|
| rekenregel | De ‹uitvoer› [van een ‹onderwerp›] [in een ‹tijd›] **moet berekend worden als** ‹uitkomst› [indien …] |
| beslisregel | ‹onderwerp› **heeft** ‹uitvoer› [in een ‹tijd›] indien …; zonder onderwerp: De ‹uitvoer› **is** ‹uitkomst› indien … |
| specialisatie | Een ‹onderwerp› **is** ‹uitvoer› indien … |

Onderwerp en tijdsaanduiding zijn optioneel bij **elke** soort. Eén voorwaarde staat in de zin; meer worden een lijst
onder "indien aan alle volgende voorwaarden is voldaan:" of "indien aan één van de volgende voorwaarden is voldaan:".
Er is geen herhaling ("voor elke … tot en met …"): de gebruiker neemt die vorm uit de bibliotheek niet over.

### 3. Een regel bestaat uit termen, niet uit vrije tekst

Een geval heeft een **uitkomst** en optioneel **voorwaarden**, allebei als reeks termen:
- `begrip`: een bestaand begrip van het werkgebied, ook een operatorbegrip (*min*, *plus*: een rekenoperator die in de
  wet staat krijgt een begrip, boek 3b);
- `woord`: vaste taal uit `operatoren.json`, zoals een vergelijking ("kleiner dan", "groter of gelijk aan") of een
  logisch woord; die is geen begrip (boek h.6);
- `waarde`: een getal, datum, duur, *onbekend* of een waarde uit een waardebereik; een vaste waarde als nihil is geen
  begrip, een parameter wel.

Een regel noemt **alleen bestaande begrippen**; wie er een mist, maakt het eerst op Begrippen. Voorwaarden zijn hooguit
**twee lagen** (een lijst met daarin één groep, handleiding p. 50), met `alle` of `een_van`, en een ontkenning als
`niet` per voorwaarde. Een regel heeft **precies één uitvoer**; meer gevallen met dezelfde uitvoer staan als blokken
onder elkaar (een optioneel label, zoals "lid 2"), zonder voorrang.

De invoer, de parameters, het brontype en de keten leidt code af uit de termen en de grondslag; ze worden niet
ingevuld.

### 4. Dezelfde velden en blokken als een begrip

| Begrip | Regel |
|---|---|
| Betekenis: term, definitie, uitleg, toelichting | **Regel**: naam, de regel (gevallen), uitleg (gewone taal), toelichting (grenzen, keuzes) |
| Kenmerken: klasse, waardebereik, eigenaar, geldigheid | **Kenmerken**: soort, uitvoer, onderwerp, tijd, eigenaar, geldigheid |
| Interpretatiebronnen | **Interpretatiebronnen**, hetzelfde type |
| Voorbeelden | **Voorbeelden** als tabel (besluit 5) |
| Passages | **Passages**: de grondslag |
| zij: Beoordeling, Relaties, Regels, Open punten, Historie | zij: Beoordeling, **Relaties** (naar invoer-, uitvoer-, onderwerp- en tijdbegrip, afgeleid uit de regel), Open punten, Historie |

De componenten zijn dezelfde (het blok met `BewerkKnop`/`BewerkVoet`, de kenmerken, de interpretatiebronnen, de
relaties, open punten, historie); een vormtest bewaakt dat. Het overzicht (Regels · Markeringen · Samenhang, balk en
kaartjes) blijft zoals het is.

### 5. Voorbeelden: de tabel van het boek

Per voorbeeld (een kolom) een waarde per **invoervariabele** (een rij per invoerbegrip, uit de regel), de **uitvoer**
als voorspelling en één oordeel: **juridisch juist?** (ja, nee, open), met een toelichting als voetnoot. *Onbekend* is
een geldige waarde. Code rekent de uitvoer mee waar het kan. Bij *nee* kan de jurist een open punt maken (het boek laat
zien dat een fout voorbeeld tot een extra begrip of regel leidt). Elk geval een voorbeeld op *ja* maakt een
geaccordeerde regel **Gevalideerd** (handleiding 4b).

### 6. Grondslag als bij begrippen, een smalle poort

De grondslag is de lijst **gekoppelde passages** (markeringen), net als bij een begrip; de klasse van de markering zegt
wat zij draagt. De dragerrollen per geval, het verversen en beoordelen per drager vervallen; koppelingen worden beoordeeld
zoals bij een begrip. Accorderen vraagt alleen:
1. naam, uitvoer en alle begrippen in de regel bestaan en zijn geaccordeerd;
2. minstens één passage;
3. geen blokkerend open punt;
4. geen voorbeeld met oordeel *nee*.

De gaten uit `regelgaten.json` blijven **signalen**. Statussen volgen het ene statusmodel (Te doen · Geaccordeerd ·
Gevalideerd · Afgewezen · Vervangen). Iedere ingelogde gebruiker mag een regel wijzigen, zoals een begrip; een wijziging
zet een geaccordeerde regel terug op Te doen.

### 7. Twee routes, hetzelfde resultaat

- **Met de hand**: *Regel maken* (op Markeringen of Regels) vraagt de uitvoer en de soort; de api maakt het
  regelbegrip en een regel met een leeg geval in de zin van die soort, met de gekozen markeringen als passages, en de
  UI opent de regelpagina. Daar bewerkt de jurist elk blok ter plekke; een geval met een terminvoer waarin `/` de
  begrippen, woorden en waarden toont.
- **Via Lex**: Lex **stelt alleen voor**. Op de tab Regels legt hij voorstelkaartjes neer (per uitvoer zonder regel,
  zoals bij begrippen); *Regel maken* op een kaartje is de handmatige stap met zijn voorstel. *Bespreek met Lex* werkt
  een regel uit met voorstellen per blok (regel, uitleg, interpretatiebronnen, voorbeelden) die de jurist overneemt of
  afwijst. Het model kiest termen uit de lijst die code meegeeft; de zin komt van de api. Lex schrijft geen regel
  zelf.

### 8. Migratie

Op Azure staat alleen proefdata: de regels, revisies en dragers worden bij de uitrol gewist, en het importscript voor
Termijnen schrijft het nieuwe contract. De wijziging van de skilltekst tussen de methodemarkers komt als laatste, met
een meting (ADR-010).

## Gevolgen

- De api wordt kleiner: geen invoerlijst, voorrang, gevalverwijzingen, dragerrollen of brede poort; `regel_rekenen`
  rekent op begrip-woord-waarde.
- De UI van een regel is die van een begrip, met de regel waar de definitie staat en een tabel als voorbeelden.
- Lex verliest de taak die regels schrijft (`opstellen`); er komen voorstel- en kaarttaken voor in de plaats, met een
  meting op de referentieset van de bibliotheek.

## Bouwvolgorde

| PR | Wat |
|---|---|
| 0 | dit besluit |
| 1a | api: contract, regeltekst, rekenen, projectie, import |
| 1b | api: passages in plaats van dragers, smalle poort, relaties afgeleid |
| 2 | frontend: generieke terminvoer met `/` |
| 3 | api: maken met een leeg geval, wijzigen per blok |
| 4 | frontend: regelpagina als begrippagina, bewerken |
| 5 | frontend: voorbeeldtabel |
| 6–7 | Lex: voorstelkaartjes, uitwerken per blok, meting |
| 8 | skill bijwerken, meting |

PR 0–5 gaan als één bundel naar acceptatie.

## Bijlage A — het contract (v2)

Dit is het gedeelde contract waarop de PR's tegelijk gebouwd worden. Wie ervan afwijkt, past eerst deze bijlage aan.

### Inhoud van een regel (`RegelInhoud`, `api/app/regel_contracts.py`)

```
Term          = {soort: "begrip", begrip_id}                 # een bestaand begrip van het werkgebied (ook een operatorbegrip)
              | {soort: "woord",  woord: WoordCode}          # vaste taal (zie Woorden), vet in de regel
              | {soort: "waarde", waarde: str (1..200)}      # getal, datum (JJJJ-MM-DD), tijdstip (JJJJ-MM-DDTHH:MM), duur,
                                                             # "waar"/"onwaar", "onbekend", waarde uit een opsomming
Voorwaarde    = {termen: Term[1..20], niet: bool = false}
Groep         = {verband: "alle" | "een_van", voorwaarden: Voorwaarde[1..20]}             # de tweede laag
Voorwaarden   = {verband: "alle" | "een_van", delen: (Voorwaarde | Groep)[1..40]}         # de eerste laag
Geval         = {label: str = "" (≤80), uitkomst: Term[0..40], voorwaarden: Voorwaarden | null}
RegelVoorbeeld= {waarden: {begrip_id, waarde}[0..40], uitvoer: str = "", oordeel: "open" | "ja" | "nee",
                 toelichting: str = "", geval: str = ""}       # oordeel/door/beoordeeld_* zet de server
RegelInhoud   = {soort: "rekenregel" | "beslisregel" | "specialisatie",
                 regelbegrip_id, uitvoer_begrip_id,
                 onderwerp_begrip_id = "", tijd_begrip_id = "", lidwoord: "de" | "het" | "" = "de",
                 gevallen: Geval[1..20], voorbeelden: RegelVoorbeeld[0..100],
                 uitleg = "", toelichting = "", eigenaar = "", geldig_vanaf = "", geldig_tot = "",
                 interpretatiebronnen: Interpretatiebron[]}   # hetzelfde type als bij een begrip
```

Weg uit v1: `invoer[]`, `Invoer`, `voorrang`, `GevalVerwijzing`/`geval_van`/`van_geval`, `Term{soort:"tekst"}`,
`Voorwaarde.tekst`/`element_ids`, `brontype`, `DragerRol`, `DragerInvoer`, de oordelen `juist`/`onjuist`/`kan_niet`.
Een lege uitkomst mag in een concept; de poort vraagt hem. Een voorbeeld `waarde` mag `"onbekend"` zijn.

**Woorden** (`WoordCode`): één register, gegenereerd uit `.claude/skills/wetsanalyse/operatoren.json` (sectie
`woorden`, met label en bewerking) naar `api/app/jas_operatoren.py` en `frontend/lib/regelWoorden.ts`, met een
drift-test: `plus`, `min`, `maal`, `gedeeld_door`, `gelijk_aan`, `ongelijk_aan`, `groter_dan`, `kleiner_dan`,
`ten_minste`, `ten_hoogste`, `eerder_dan`, `later_dan`, `na`. Per woord staan `soorten_in` en `soort_uit` (welke
waardebereiksoorten het verbindt en wat eruit komt: `min` getal/bedrag → dezelfde soort, `kleiner_dan` getal/datum →
`waar_onwaar`); de UI filtert de `/`-keuzes daarop en de api toetst ermee.

**Waardebereik** (besluiten gebruiker 18 dec 2026, onderzoek in de coördinatienotitie). De booleaanse soort heet
`waar_onwaar` (was `ja_nee`; eenmalig omgezet bij de start, de code leest één naam), met de waarden WAAR/ONWAAR; de
soorten `getal` en `tijdstip` komen erbij; de controle `past_in(waarde, waardebereik)` staat in `api/app/waardebereik.py`.
Code stelt de soort van een regel voor uit het waardebereik van de uitvoer (waar/onwaar of opsomming → beslisregel;
getal, bedrag, aantal, percentage, datum, tijdstip, duur → rekenregel; rechtssubject of rechtsobject → specialisatie);
de jurist mag haar wijzigen. Een beslisregel met uitvoer waar/onwaar is ONWAAR als geen geval van toepassing is; bij
een andere uitvoer geeft code dan geen waarde ("geen geval van toepassing").

Poortredenen erbij (§6): `waardebereik_ontbreekt` (een variabele of parameter in de regel zonder waardebereik; niet bij
de uitvoer van een specialisatie), `soort_past_niet` (een bewerking of vergelijking tussen soorten die niet passen, of
een uitkomst van een andere soort dan de uitvoer), `waarde_buiten_bereik` (een vaste waarde in de regel) en
`soort_regel_past_niet` (de soort van de regel past niet bij de uitvoer). Een voorbeeldwaarde buiten het bereik blijft
een **signaal** (tabel 3.4 toetst bewust met onmogelijke invoer).

**Aanvulling 18 dec 2026 (beoordeling op acceptatie, werkgebied Termijnen).** Wat de regel structureel ongeldig maakt,
ziet de poort, niet Lex (code beslist, het model formuleert). Vier redenen erbij:

- `uitvoer_zonder_soort`: de uitvoer heeft geen waardebereik, maar code leidt de soort van de uitkomsten af
  (`regel_rekenen.uitkomstsoorten`). De melding zegt het concreet ("De uitkomst is een datum; leg bij ‹uitvoer› een
  waardebereik datum vast, of kies een uitvoer die een datum is."), en de reden draagt een `voorstel`
  `{begrip_id, waardebereik: {soort}, soort?}`: het waardebereik voor de uitvoer en, als de regel een andere soort heeft
  dan `voorgestelde_soort` zegt, die soort. Deze reden vervangt dan de uitvoer in `waardebereik_ontbreekt`. Geven de
  uitkomsten verschillende soorten, dan stelt code niets voor. Heeft de uitvoer wel een waardebereik (een beslisregel
  met uitvoer waar/onwaar en een uitkomst die een datum is), dan is het `soort_past_niet`, zoals al.
- `gevallen_zonder_voorwaarden` en `anders_niet_laatst`: gevallen sluiten elkaar uit (boek, handleiding). Hoogstens één
  geval is zonder voorwaarden, het geval "anders", en dat staat als laatste. **Wat de evaluator anders doet:**
  `regel_rekenen.voorspel` loopt de gevallen in volgorde af en neemt het eerste dat geldt; een geval zonder voorwaarden
  geldt altijd. Bij meer gevallen zonder voorwaarden rekent hij dus stil met het eerste (in Termijnen: lid 5, 6 en 7
  zonder voorwaarden, een voorbeeld dat 12 verwacht, rekende 0), en de gevallen na een "anders" komen nooit aan de beurt.
  De evaluator blijft zo (voorspellen is geen oordeel); de poort houdt zo'n regel tegen.
- `termen_vorm`: een voorwaarde noemt een begrip (alleen "waar" is geen voorwaarde), tussen twee waarden staat precies
  één woord (geen twee woorden of een woord naast een operatorbegrip, geen twee waarden naast elkaar), en een uitdrukking
  begint en eindigt met een waarde (`regel_rekenen.termfouten`; een operatorbegrip telt als bewerking, ook met klasse
  Operator zonder bekend patroon). In een concept mag de jurist het tijdens het bewerken laten staan; een voorstel
  `gevallen` van Lex met zo'n fout valt weg ("de termen kloppen niet: …", bijlage B).

Meldingen noemen begrippen bij hun naam en gevallen bij hun label tussen aanhalingstekens (labels hebben zelf komma's),
als opsomming met "en": "Nog geen uitkomst bij de gevallen “lid 5, eerste zin” en “lid 6”."

### Wat de api afleidt bij het lezen (`GET …/regels/{id}`)

```
Regel = {id, werkgebied_id, revisie, status, stand, naam,            # naam = naam van het regelbegrip
         inhoud: RegelInhoud,
         regeltekst: {tekst, markdown, gevallen: [{label, tekst, zinnen: [Zin]}]},   # zinnen: zie hieronder
         begrippen: {begrip_id: {..., afgeleid_door: [regel]}},     # elk genoemd begrip; afgeleid_door zonder de regel zelf
         passages: [{koppeling_id, element_id, klasse, tekst, vindplaats, bronreferentie, beoordeling, actueel}],
         relaties: {uitvoer, onderwerp?, tijd?, invoer: [begrip], parameters: [begrip],
                    afgeleid_door: [regel], invoer_van: [regel]},    # begrip = {id, naam, status, klasse, waardebereik?}; regel = {id, naam}
         voorspellingen: [{nr, uitvoer, kan: bool, reden}],         # code rekent mee; uitvoer in vaste vorm (WAAR/ONWAAR, JJJJ-MM-DD)
         poort: {mag, redenen: [{code, melding}]}, signalen: [{code, melding}],
         herkomst, opvolger_van, vervangen_door, aangemaakt*, gewijzigd, geaccordeerd*}
```

### De regelzin in delen (aanvulling 18 dec 2026)

De webapp toont de regelzin met aanklikbare begrippen, en typt hem nooit na: de api levert elke zin ook in delen, in
dezelfde doorloop die `tekst` en `markdown` maakt (`regeltekst.py`; die twee zijn een weergave van de delen en blijven
byte-gelijk).

```
Zin  = {niveau: 0|1|2, delen: [Deel]}     # één zin per regel van gevallen[].tekst, in dezelfde volgorde
                                          # 0 = hoofdzin, 1 = voorwaarde, 2 = voorwaarde in een groep
Deel = {soort: "tekst", tekst}
     | {soort: "begrip", begrip_id, naam, rol: "uitvoer"|"onderwerp"|"tijd"|"invoer"|"operator"}
     | {soort: "woord", code, label}
     | {soort: "waarde", waarde}
```

- De delen van een zin achter elkaar geven precies zijn regel van `tekst`, zonder het lijstteken ("• ") en de
  inspringing: die tekent de webapp. "niet: ", "…" en de koppen "aan alle volgende voorwaarden is voldaan:" zijn
  tekstdelen. De hoofdletter aan het begin van de zin staat in het deel waar de zin begint (ook een begripnaam).
- `rol`: uitvoer, onderwerp en tijd naar hun plek in de zin; een begrip in een term is `operator` als het een
  operatorbegrip is (`regeltekst.is_operator`: klasse Operator of een naam of alternatieve term uit de operatorentabel),
  anders `invoer` (ook een parameter: die leest de webapp uit `relaties`).
- De kaartvoorstellen `gevallen` (bijlage B) dragen dezelfde `zinnen` in hun `regeltekst.gevallen`.

### Routes (onder `/v1/werkgebieden/{id}/regels`, gespiegeld aan de begrippen)

| Route | Body | Wat |
|---|---|---|
| `POST ""` | `{uitvoer_begrip_id, soort, element_ids[], naam?, herkomst?}` | maakt (of hergebruikt) het regelbegrip "bepalen ‹uitvoer›" en een regel met één leeg geval; de elementen worden passages |
| `PATCH /{r}` | `{verwachte_revisie, naam?, inhoud: RegelInhoudDeel, akkoord?}` | wijzigt alleen de meegestuurde velden; `naam` hernoemt het regelbegrip; `akkoord` accordeert opnieuw als de poort het toelaat |
| `POST /{r}/passages` | `{verwachte_revisie, element_ids[], akkoord?}` | passages koppelen (als `…/koppelingen` bij een begrip) |
| `POST /{r}/passages/beoordelen` | `{verwachte_revisie, koppeling_ids[], beoordeling}` | in bulk beoordelen |
| `DELETE /{r}/passages/{koppeling_id}` | `?verwachte_revisie=` | ontkoppelen; de laatste passage geeft 409 |
| `POST /{r}/voorbeelden/{nr}/oordeel` | `{verwachte_revisie, oordeel: open/ja/nee, toelichting?}` | het oordeel |
| `POST /{r}/accorderen`, `/heropenen`, `/afwijzen` | zoals nu | levensloop |
| `POST /{r}/nieuwe-versie` | `{verwachte_revisie, reden?}` | maakt in één transactie een opvolger met een kopie van de inhoud en de passages, en zet deze regel op `vervangen` (als *Nieuwe betekenis* bij een begrip); geeft de opvolger terug |
| `GET /voorstellen`, `POST /voorstellen/{v}/overnemen`, `POST /voorstellen/{v}/afwijzen` | | de voorstelkaartjes van Lex (PR 6) |
| `POST /voorstellen/{v}/uitvoerbegrip` | `{naam, soort?}` | *Begrip maken* op een kaartje (18 dec 2026): de api maakt het begrip van de uitvoer op de passage van `bron` (of koppelt een geldend begrip met die naam) en zet `uitvoer_begrip_id`; 409 als het kaartje niet open is of al een uitvoerbegrip heeft |
| `POST /voorstellen` | `{sleutel, uitvoer, uitvoer_begrip_id, soort, waarom, element_ids[], concept: RegelInhoudDeel, invoer: [begrip_id], ontbreekt: [naam], signalen: [...], bron: {element_id, label, citaat}, grondslag, uitvoer_vraag: {naam, soort, waarom} \| null}` | alleen het agent-token: Lex legt een kaartje neer (upsert op `sleutel`); `invoer` zijn de invoerbegrippen uit het skelet, ter informatie op het kaartje, want een concept kan nog zonder termen zijn; `bron`, `grondslag`, `ontbreekt` (korte begripsnamen) en `uitvoer_vraag`: bijlage B §*Voorstelkaartjes die iets zeggen*; de api toetst: `uitvoer` en elk item van `ontbreekt` zijn een korte naam (≤ 8 woorden, geen leesteken aan het eind; anders 422), `ontbreekt` zonder dubbele en zonder operatoren |

Het agent-token mag geen regel schrijven; alleen voorstellen (PR 6).

### Wie bouwt wat (bestanden per PR, zodat sessies niet botsen)

| PR | Eigenaar van |
|---|---|
| 1a/1b/3 (api) | `api/app/regel_*.py`, `regels.py`, `regeltekst.py`, `weergavestatus.py` (`van_regel`), de regeltabellen in `db.py`, `api/scripts/importeer_regels_termijnen.py`, `shapes/regels-wa.ttl`, `operatoren.json` + generator + `jas_operatoren.py` + `frontend/lib/regelWoorden.ts`, `api/tests/test_regel*`, `docs/componenten/api.md` |
| 2 (frontend) | `frontend/components/ui/TermInvoer*`, `frontend/lib/termen.ts`, `lib/commandos.ts`, `CommandoMenu.tsx`, `WerkplekClient.tsx` |
| 4 (frontend) | `frontend/lib/regels.ts`, de regelfuncties in `lib/api.ts`, `lib/useRegel.ts`, `RegelInhoud.tsx`, `RegelPagina.tsx`, `RegelMarkeringen.tsx` (*Regel maken*, na #2355), het generieke blok (`BegripInhoud.tsx`, `BegripKenmerken.tsx`), het regeldeel van `WerkgebiedArtefactPaneel.tsx`, `docs/componenten/frontend.md` §regel |
| 5 (frontend) | `frontend/components/werkgebieden/RegelVoorbeelden.tsx`, `frontend/lib/regelVoorbeelden.ts` (het type `RegelVoorbeeld` staat hier; `lib/regels.ts` importeert het) |
| waardebereik (begripskant) | `ja_nee` → `waar_onwaar`, `getal`, `tijdstip`: `begrip_contracts.py`, `begrip_store`/`begrip_voorstel*`, `begrip_projectie`, de startmigratie in `db.py`, `api/app/waardebereik.py` (nieuw, `past_in`), `frontend/lib/types.ts`/`begrippen.ts`, de soortenlijst in `BegripKenmerken.tsx` (alleen daar; het generieke blok is van PR 4), `kaartacties.py`, skill `begrippen.md` |
| 6 (Lex + api + frontend) | `tools/graph-qa/**`, `api/app/regel_voorstellen*.py` (nieuw) en hun router, `api/app/agent_toegang.py`, `frontend/components/regels/RegelVoorstellen.tsx` (nieuw), `RegelKeten.tsx`, `lib/vraagLex.ts`, de meting |

## Bijlage B — Lex werkt een regel uit (PR 7)

Het contract waarop PR 7 (api, Lex, frontend) tegelijk gebouwd wordt. Het volgt de voorstellen per veld bij een begrip
(`begrip_voorstel_store.py`, `begrip_kaart.py`, `KaartVoorstel.tsx`): een **kaartrun** is één actie van Lex op één
regel, en wat hij oplevert zijn **voorstellen per blok**. Een voorstel wijzigt niets; pas *Overnemen* door de jurist
raakt de regel, langs het gewone schrijfpad (revisie, audit; een geaccordeerde regel gaat terug naar Te doen). Wie van
dit contract afwijkt, past eerst deze bijlage aan.

### Acties en blokken

| Actie | Blok | Wat Lex voorstelt | Overnemen |
|---|---|---|---|
| `regel` | `gevallen` | de gevallen (`Geval[1..20]`, contract v2), met termen uit de lijst die de api meegeeft | **vervangt** de gevallen; rust op `basis` |
| `uitleg` | `uitleg` | een alinea uitleg in B1 bij de regel | **vervangt**; rust op `basis` |
| `toelichting` | `toelichting` | waar de regel ophoudt of hoe hij gebruikt wordt | **vervangt**; rust op `basis` |
| `interpretatie` | `interpretatie` | één `GeciteerdeBron` (hetzelfde type als bij een begrip) | **voegt toe** aan `interpretatiebronnen` |
| `voorbeelden` | `voorbeelden` | één rij van de voorbeeldtabel (`waarden`, verwachte `uitvoer`, `toelichting`) | **voegt toe**, met oordeel `open` |

Alle acties gebruiken het model (budgetpoort; verbruik op `regelkaart-<run>`). `uitleg`, `toelichting` en
`voorbeelden` rusten op gevallen: zonder één term in een uitkomst of voorwaarde weigert de api met 409 `geen_regel`,
tenzij de run rust op een open voorstel `gevallen` van dezelfde regel (`op_voorstel_id`, als B-6 bij een begrip). Zo'n
voorstel wacht tot dat voorstel is overgenomen (`wacht_op_regel`). Wijst de jurist het af, dan **vervalt** het
(aanvulling 18 dec 2026, meting `regels-poort-lex-2026-12-18`): het is niet meer open en er valt niets meer over te
beslissen. Neemt de jurist de gevallen anders over, dan is het verouderd en gaat het alleen bewust de regel in.

**Code beslist, het model formuleert.** Bij `regel` kiest het model termen uit een gesloten lijst (de schema-enum: de
begrip-id's en woordcodes uit de invoer; een waarde als tekst); code bouwt de `Geval`-objecten en de api maakt de zin.
Bij `voorbeelden` rekent de api de voorspelling zelf (`regel_rekenen`); wijkt de verwachte uitvoer van Lex daarvan af,
dan is het voorstel geel met een aandachtspunt.

### Wire

```
KaartRunStart   = {actie, op_voorstel_id?}                       # op_voorstel_id alleen bij uitleg/toelichting/voorbeelden
RunInvoer       = {regel: Regel (zoals GET …/regels/{id}),        # met regeltekst, passages (letterlijke tekst), relaties
                   termen: {begrippen: [{begrip_id, naam, klasse, waardebereik?}],   # begrippen van het werkgebied, niet afgewezen/vervangen
                            woorden:   [{code, label, soorten_in, soort_uit}]},
                   op_voorstel?: {id, gevallen}}
VoorstelInvoer  = {blok, gevallen?: Geval[1..20], tekst?: str (≤4000), interpretatiebron?: GeciteerdeBron,
                   voorbeeld?: {waarden: [{begrip_id, waarde}], uitvoer, toelichting},
                   motivatie (≤2000), aandacht: "groen" | "geel" = "geel", aandachtspunten: str[0..20]}
                   # precies het veld dat bij het blok hoort; tekst bij uitleg/toelichting
KaartUitkomst   = {invoer_id, voorstellen: VoorstelInvoer[0..20], melding, model, promptversie, tokens, meting}
Voorstel (GET)  = {id, regel_id, run_id, actie, blok, volgorde, basis, waarde, motivatie, aandacht, aandachtspunten,
                   status: "open" | "overgenomen" | "aangepast" | "afgewezen" | "vervallen", verouderd, wacht_op_regel,
                   regeltekst?: {tekst, markdown, gevallen},      # bij gevallen: de zin zoals de api hem maakt, met zinnen
                   poort?: {mag, redenen},                        # bij gevallen: de poort als het voorstel overgenomen was
                   voorspelling?: {uitvoer, kan, reden},          # bij een voorbeeld: wat code rekent
                   reden, besloten_door, besloten_op, regel_revisie, gemaakt}
Overname        = {verwachte_revisie, aanpassing?: str (alleen uitleg/toelichting), nu_gezien?: bool}
Afwijzing       = {reden?}
```

De api toetst een uitkomst opnieuw: elke `begrip_id` hoort bij het werkgebied, de inhoud met de voorgestelde gevallen
valideert als `RegelInhoud`, de termen hebben een leesbare vorm (`termen_vorm`, aanvulling 18 dec 2026), een voorbeeld
noemt alleen begrippen die in de regel staan. Een voorstel dat dat niet haalt, valt weg met een regel in `melding`, die
begrippen bij hun naam noemt; de rest blijft. Een voorstel met poortredenen mag (het kaartje toont ze).
Een vervangend voorstel met een andere huidige waarde dan zijn `basis` geeft bij overnemen 409 `voorstel_verouderd`
met `{toen, nu, voorstel}`, tenzij `nu_gezien`. Dezelfde actie op dezelfde revisie geeft de lopende of klare run terug;
de klare alleen zolang er open voorstellen aan hangen die de toets van nu nog halen.

**Vervallen** (aanvulling 18 dec 2026). Een open voorstel vervalt zonder besluit van de jurist in twee gevallen: het
voorstel `gevallen` waarop het rust, wordt afgewezen of vervalt zelf; of het haalt de toets hierboven niet meer bij een
nieuwe start van dezelfde invoer (de poort werd strenger nadat Lex het voorstelde). Anders hield zo'n voorstel de run
tegen: hergebruik zolang er een open voorstel is, terwijl de jurist het niet meer kon overnemen. Een vervallen voorstel
blijft bewaard met de reden, zonder `besloten_door`, en is niet over te nemen (409 `al_besloten`); audit
`regel-voorstel-vervallen`. Bij een begrip bestaat dezelfde hergebruikregel; daar is dit nog niet doorgevoerd.

**Invulling door 7a (api).** De `waarde` van een voorstel per blok: `{gevallen}` (compact, zoals bewaard), `{tekst}`,
`{bron, passage}` (de bron zonder passage, zoals ze `interpretatiebronnen` in gaat) of `{voorbeeld}`. Een voorstel draagt
daarnaast `door` (`{bron, model, promptversie}`) en, als het op voorgestelde gevallen rust, `op_voorstel: {id, status}`;
`poort` staat alleen bij een open voorstel. Een overgenomen voorbeeld draagt `door: "lex"`. Bij overnemen van een voorstel
dat nog wacht: 409 `wacht_op_regel`; een aanpassing buiten uitleg en toelichting: 422 `aanpassing`; een tweede besluit:
409 `al_besloten`. Een start met `op_voorstel_id` dat geen open voorstel `gevallen` is: 409 `basis_ongeldig`. Wat de toets
laat wegvallen, staat als "Voorstel <n> viel weg: …" in de `melding` van de run. De idempotentie neemt naast actie en
revisie de termen mee (een nieuw begrip in het werkgebied is een andere invoer). `GET /kaart-voorstellen?status=open|alle`
geeft `{voorstellen, runs, budget}` met `runs` de laatste run per actie (ook een mislukte, zodat de werkplek die kan
tonen). Audit: `regel-kaartrun-gestart`, `regel-kaartvoorstellen`, `regel-voorstel-overgenomen` (ook de revisieregel),
`regel-voorstel-afgewezen`. Het agent-token mag ook `GET /kaart-voorstellen` (Lex leest de open voorstellen);
de regels in `agent_toegang.TOEGESTAAN` komen met de aanroepen van graph-qa in 7b, omdat
`tests/poort/test_agent_toegang.py` lijst en aanroepen gelijk houdt. 7a zet overnemen en afwijzen in `BESLISSINGEN`.

### Routes (onder `/v1/werkgebieden/{wg}/regels/{r}`)

| Route | Wie | Wat |
|---|---|---|
| `POST /kaart-runs` | jurist, agent | start (of hergebruikt) een run |
| `GET /kaart-runs/{run}?invoer=true` | agent | de run met `RunInvoer` |
| `POST /kaart-runs/{run}/loopt`, `/mislukt`, `PUT /kaart-runs/{run}/uitkomst` | agent | levensloop en uitkomst |
| `GET /kaart-voorstellen` | jurist, agent | de voorstellen (standaard open) en de laatste run per actie; Lex leest er bij `alles` het open voorstel `gevallen` uit |
| `POST /kaart-voorstellen/{v}/overnemen`, `/afwijzen` | jurist | besluit; het agent-token krijgt 403 |

### Lex en de werkplek

- **graph-qa**: `agent/regel_kaart.py` (de stroom van `begrip_kaart.py`: run ophalen, `loopt`, rekenen, `uitkomst`;
  elk faalpad zichtbaar), de prompts en schema's per actie, en een taak `uitwerken` in `agents/regels.py` (*Bespreek
  met Lex* op de regelpagina; actie `regel`, `uitleg`, `toelichting`, `interpretatie`, `voorbeelden` of `alles`: eerst
  `regel`, dan op dat voorstel `uitleg` en `voorbeelden`). `interpretatie` gebruikt dezelfde bronroute als bij een
  begrip: de leesronde met een leesplan uit code en eerst een bevestiging; na het lezen een kaartrun `interpretatie`
  met een voorstel per geciteerde bron, zonder model. De werkplek stuurt de acties `regel_uitwerken` (alles),
  `regel_gevallen`, `regel_uitleg`, `regel_toelichting`, `regel_voorbeelden` en `interpretatie_zoeken`; het artefact
  is de regel, met `kaart_run_id` en `actie` in de ref. Meting in `docs/architectuur/metingen/regels-uitwerken-<datum>.md`.
- **frontend**: `VanLex` en `KaartVoorstelKaart` worden generiek (begrip én regel); de regelpagina toont onder elk blok
  wat Lex voorstelt, met *Overnemen*, *Aanpassen* (bij uitleg en toelichting) en *Afwijzen*. Bij gevallen toont het
  kaartje de zin en de poort, bij een voorbeeld de voorspelling naast de uitvoer van Lex.

### Na de beoordeling Termijnen (18 dec 2026)

De beoordeling van *alles* op het werkgebied Termijnen vond vier soorten fouten bij Lex. Wat er nu geldt:

- **Uitwerken (`gevallen`).** Uitvoer, onderwerp en tijd liggen vast en staan niet in de keuzelijst; de prompt noemt ze
  onder VAST, zodat het model ze niet als ontbrekend begrip meldt. Een operatorbegrip is een bewerking, geen invoer: het
  staat onder BEWERKINGEN en telt niet als invoer. Een duur na een tijdstip is het woord *na* met een duur (een waarde of
  een parameterbegrip), niet een operatorbegrip "termijn na" (de skill, *Tijdsaanduiding*); dat begrip staat niet in de
  lijst. Code toetst de vorm zoals de poort van de api (`regel_rekenen.termfouten`): waarden en bewerkingen wisselen af,
  een expressie begint en eindigt niet met een bewerking, een voorwaarde noemt een begrip; een lege of loze voorwaarde
  ("waar") is geen voorwaarde. Hoogstens één geval zonder voorwaarden, als laatste. Kan Lex de gevallen met dezelfde
  uitvoer niet onderscheiden, dan wordt dat een aandachtspunt; hij kiest nooit stil.
- **Meldingen** noemen een begrip bij naam, nooit bij uuid.
- **Voorstelkaartjes.** De uitvoer is een naam, nooit een afgekapte wetszin. Zonder uitvoerbegrip kan de jurist de
  regel nog niet maken (`kan_maken` = er is een uitvoerbegrip): dat was bij alle acht kaartjes zo, en dat klopt, want
  de uitvoerformuleringen hadden geen begrip. Het kaartje zegt nu als eerste wat de jurist eerst doet: het begrip voor
  de uitvoer maken op Begrippen, daarna *Regel maken*. `ontbreekt` vraagt elk begrip één keer, vraagt geen waardebereik
  voor een operator, en `waarom` is gewone taal.
- **Interpretatie.** Zegt de leesronde dat een stuk niets over de regel zegt, dan volgt er geen voorstel. De ronde bij
  een regel loopt sequentieel onder een eigen plafond (150k tokens samen), zodat de tweede subagent niet start als de
  eerste al veel verbruikte.

Wat de api en de werkplek hiervan dragen, staat in de coördinatienotitie van de hoofdsessie; de lichte meting
(Termijnen, één regel, `alles`) volgt na de uitrol op acceptatie.

### Na de meting van 18 dec 2026 (ronde 4, Lex)

De meting van de poort en Lex (`docs/architectuur/metingen/regels-poort-lex-2026-12-18/`) vond nog vijf punten. Wat er
nu geldt:

- **Eén ingang voor de leesronde bij een regel.** *Zoek de interpretatie* bij een regel (de klik `interpretatie_zoeken`
  of de vraag) gaat langs dezelfde weg als `regel_interpretatie`: de regels-agent, taak `uitwerken`, actie
  `interpretatie`. De node van de leesronde kent alleen een open punt en een begrip; beide paden leggen het plan voor met
  `leesronde.leg_voor`.
- **Het plafond is hard.** De ronde kostte ~551k tegen een plafond van 150k: op Azure staan de events van een run in de
  database, dus het verbruik van een kind telde 0 en elk kind liep tot zijn eigen 300k. Nu draagt de run zijn verbruik
  (`Run.meter`, `Run.verbruik`), krijgt een kind als grens wat er van het plafond over is (`ChatRequest.budget`, alleen
  intern, nooit via `POST /v1/runs`), en start er bij het plafond niets nieuws. De kaart noemt één getal: het plafond,
  of zonder plafond de som van de profielgrenzen.
- **Irrelevant is een veld, geen tekst.** Het rapport van een subagent draagt `niet_relevant`: de ids van stukken die hij
  las maar die niet over de opdracht gaan. Code leest dat veld; een stuk erin wordt geen voorstel, wat de bevindingen
  er ook over zeggen. De duiding hoort bij haar eigen stuk, ook als de bevindingen op één regel staan (een id na een
  zinseinde opent zijn stuk). Een voorstel draagt het model van de subagent (`door.model`).
- **Duur *na* tijdstip.** Bij het woord *na* staat de duur links en het tijdstip rechts (de skill, *Tijdsaanduiding*).
  De prompt zei het omgekeerd; nu zegt hij het goed, en `bouw_geval` zet een omgedraaide volgorde terug als de soorten
  vastliggen (waardebereik van het begrip, of een waarde als "6 weken" of een datum). De skill-JSON blijft gelijk:
  `soorten_in` is een verzameling, geen volgorde.
- **Geen toelichting in *alles*.** *Alles* is de regel, dan op dat voorstel de uitleg en de voorbeelden. De toelichting
  (waar de regel ophoudt, welke keuzes) is een oordeel over een regel die de jurist overnam, geen afgeleide van een open
  voorstel; Lex zegt in de slotzin dat hij haar apart schrijft, met *Toelichting*.
- **Klein.** De B1-toets telt zinnen op leestekens (`begrip_b1.aantal_zinnen`), niet op de knip van de parser; een
  aandachtspunt wordt niet meer op 300 tekens afgekapt; de `meting` van een regelbeurt telt de kaartruns mee, apart
  onder `elders` (de kaartrun boekt zelf, dus de boeking telt ze niet dubbel).

### Voorstelkaartjes die iets zeggen (18 dec 2026)

Op de tab Regels van Termijnen zeiden de acht open kaartjes de jurist niets: de hele wetszin als titel, `waarom` in de
taal van de code, ruis in `ontbreekt` ("één maand" en "een maand" vier keer, het waardebereik van de operator "termijn
na", een begrip voor een hele zin) en geen bepaling of citaat. Wat Lex nu neerlegt:

- **`bron`** `{element_id, label, citaat}` uit code: de bepaling zoals de jurist haar noemt ("Invorderingswet 1990, art.
  9 lid 5", "Leidraad Invordering 2008, bepaling 9.3") en de letterlijke tekst van de drager, hoogstens 600 tekens,
  afgekapt op een woordgrens.
- **`grondslag`**: waarom dit een regel is, in gewone taal uit code ("art. 9 lid 5 rekent met “na”: een berekening van een
  datum"). `waarom` blijft de redenering van de code, voor de audit.
- **`uitvoer_vraag`** `{naam, soort, waarom}` of `null`, alleen zonder uitvoerbegrip: één afgebakende modelstap per run
  stelt voor alle kaartjes samen een korte begripsnaam en de soort van het waardebereik voor; code toetst (hoogstens acht
  woorden, geen zin, geen regelbegrip, operator of waarde, geen bestaand begrip). Die naam is dan ook de `uitvoer`;
  zonder naam is de `uitvoer` het label van de bepaling. Nooit meer de wetszin.
- **`ontbreekt`**: alleen korte begripsnamen, één keer per genormaliseerde tekst (één/een, lidwoord en rol weg), nooit een
  operatorbegrip, ook niet in een uitkomst. Wat geen begripsnaam is (een zin zonder begrip, een berekening die niet uit
  de tekst volgt), staat in `signalen`.
- **Geen kaartje** als het concept geen uitvoerbegrip heeft en geen begrip of bewerking in een uitkomst of voorwaarde
  ("In dat geval worden de voorlopige teruggaven in één keer uitbetaald"); de slotzin van de beurt noemt die bepalingen.

Dit verandert het gedrag van Lex (een nieuwe modelstap, ADR-010): de lichte meting is één inventarisrun op Termijnen na
de uitrol, met de acht kaartjes van vóór de wijziging als vergelijking.

### Wie bouwt wat (PR 7 en 8)

| Deel | Eigenaar van |
|---|---|
| 7a api | `api/app/regel_kaart*.py` (nieuw) en hun router, de tabellen in `db.py`, `agent_toegang.py`, `api/tests/test_regel_kaart*.py`, `docs/componenten/api.md` §Afleidingsregels |
| 7b Lex | `tools/graph-qa/agent/regel_kaart.py` (nieuw), `agents/regels.py`, `wetsanalyse_api.py` (de nieuwe aanroepen), prompts, tests, de meting, `docs/componenten/graph-qa.md` |
| 7c frontend | `KaartVoorstel.tsx`, `lib/kaartVoorstel.ts`, `BegripInhoud.tsx` (alleen `VanLex` eruit halen), `RegelInhoud.tsx`, `RegelVoorbeelden.tsx`, `lib/useRegel.ts`, de regelfuncties in `lib/api.ts` en `lib/types.ts`, de BFF-routes, `docs/componenten/frontend.md` §regel |
| 8 skill | `.claude/skills/wetsanalyse/references/afleidingsregels.md` (en `SKILL.md` alleen als de router moet wijzigen), de gegenereerde bestanden, de meting |
