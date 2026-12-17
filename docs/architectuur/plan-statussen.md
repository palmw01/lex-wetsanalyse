# Plan: één status per object

Stand 16 dec 2026, besloten (zie *Besluiten*). Vraag van de gebruiker: de statussen van Lex eenduidig maken, met hoogstens één status per object, ook in de filters en in het gesprek.

## Wat er nu mis is

Een inventaris over api en frontend vond vijf soorten fouten:

- **Twee of meer labels op één kaartje.** `OverzichtKaart` zet altijd de status én `TeDoenLabel` neer, met als gevolg:
  - een begrip dat Geaccordeerd, Gevalideerd en Te doen tegelijk is;
  - een regel die Concept en Te doen is;
  - een annotatie die Klaar om af te ronden en Te doen is.

  Op een voorstelkaart staan tot zeven pillen.
- **Eén ding, meerdere woorden:**
  - de geaccordeerde annotatielaag heet *Afgerond* en *Beoordeeld*;
  - afkeuren heet *verworpen* (markering), *afgewezen* (de rest) en *uitgesloten* (bron);
  - het oordeel over een regelvoorbeeld heet *Juridisch juist* in het ene scherm en *Juist* in het andere.
- **Eén ding, meerdere kleuren:** Concept is neutraal bij een begrip, maar geel bij een scenario. *Onjuist* is rood bij een regel, maar geel bij de validatiegevallen.
- **Ruwe api-waarden op het scherm:** `geaccordeerd_als_beleidsregel` in een antwoord en in de naspeling.
- **Een signaal van Lex dat op een oordeel lijkt:** *Bevestigd door review* is Lex die zeker is, geen mens.

## Wat de methode vraagt

- Het boek en de handleiding noemen bij de eigenschappen van een begrip een status, en geven als voorbeeld *wel of niet gevalideerd of geaccordeerd*.
- **Accorderen** is het oordeel van de analist over het resultaat van activiteit 1–3.
- **Valideren** is activiteit 4: toetsen met juridische scenario's en voorbeeldreeksen, of de uitkomst juridisch juist en volledig is. Een begrip krijgt daarvoor ook concrete voorbeelden.
- Het analyseprotocol eist dat het dossier concept blijft tot een mens het beoordeeld heeft.

De status zegt dus hoe ver het **menselijke oordeel** is: nog niet, geaccordeerd, of ook gevalideerd. Wat Lex denkt (zeker of twijfel) is een signaal en geen status.

## Het model

### Eén set statussen, voor elk object dat je beoordeelt

| Status | Betekenis | Toon |
|---|---|---|
| **Te doen** | Er is een handeling van jou nodig. Waarom staat in één gele regel op het kaartje: *Voorstel van Lex*, *Accorderen: …*, *Herbeoordelen: …*, *Beoordelen: n markeringen open*, *Opnieuw bekijken: …* | geel |
| **Geaccordeerd** | Je hebt het beoordeeld en goedgekeurd, en daarna is er niets veranderd | groen |
| **Gevalideerd** | Geaccordeerd én getoetst in activiteit 4 (scenario of voorbeelden). De hoogste trede, geen stempel ernaast | groen, met vinkje |
| **Afgewezen** | Je hebt het niet overgenomen. Blijft zichtbaar voor de herleidbaarheid | neutraal |
| **Vervangen** | Een nieuwere versie geldt; het object blijft ter herleiding | neutraal |

Regels voor het tonen:

- **Concept verdwijnt als schermstatus.** Een concept is altijd *Te doen* (accorderen), zoals bij de regels al zo is.
- **Herbeoordelen is geen eigen status, maar Te doen met een reden.** In de api blijft het begrip geaccordeerd tot je handelt; op het scherm staat *Te doen*.
- **Volgorde bij samenloop:** Vervangen > Afgewezen > Te doen > Gevalideerd > Geaccordeerd. Een vervangen begrip dat nog te herbeoordelen zou zijn, is *Vervangen*.
- **De statuspil is de enige pil in de status-hoek.** Kenmerken zijn geen status en staan in de ondertitel: *Generiek*, *Beleidsregel*, *context*, *aangepast door de jurist*, *n passages*. Daar staan ook de signalen van Lex (zeker of twijfel), als icoon of zin.

### Per object

| Object | Te doen | Geaccordeerd | Gevalideerd | Afgewezen | Vervangen |
|---|---|---|---|---|---|
| Annotatielaag | in behandeling: markeringen open, of klaar om te accorderen | geaccordeerd (nu *Afgerond*) | – | – | – |
| Markering, relatie | voorgesteld | human_approved, edited (*aangepast* in de ondertitel) | – | rejected | vervangen |
| Begrip | concept, herbeoordelen, poortreden | geaccordeerd | geaccordeerd + validatie | – | vervangen |
| Voorstel van Lex (term) | open, geparkeerd | – (wordt een begrip, of koppelt eraan) | – | afgewezen | – |
| Koppeling, begriprelatie, drager | open, veranderd | akkoord | – | afgewezen | – |
| Afleidingsregel | concept (reden: open punt, poort, voorstel van Lex) | geaccordeerd (+ *Beleidsregel* als kenmerk) | geaccordeerd + elk voorbeeld beoordeeld en nagespeeld | afgewezen | vervangen |
| Juridisch scenario | concept, opnieuw naspelen | geaccordeerd | geaccordeerd + naspeling waarin elke stap klopt | – | – |
| Deelvraag | voorgesteld | actief | – | afgewezen | vervangen |
| Bronselectie | niet gestart, in behandeling, voorlopig afgerond, opnieuw bekijken | beoordeeld | – | – | – |
| Open punt | open | gekozen, getoetst, gesignaleerd (*Besloten* zou hier beter lezen, zie vraag 3) | – | – | – |

**Buiten dit model**, omdat het geen oordeel over een analyseresultaat is:

- het werkgebied: dat heeft een fase (*In voorbereiding · Actief · Afgerond*) en blijft een eigen set;
- het oordeel over een voorbeeld of naspeelstap (*Juist · Onjuist · Kan zich niet voordoen*, *Valt eronder · Valt er niet onder · Twijfel*): dat is een antwoord en geen status, maar krijgt overal dezelfde woorden en kleuren;
- de contenttoets, kennisvoorstellen en runs: eigen werkstromen in beheer.

## Eén bron van waarheid

- **De api bepaalt de status** ("code beslist"). Eén functie per soort, `weergavestatus(obj) -> {status, reden}`. Elke lijst en elk detail geeft `stand: {status, reden}` mee. De opgeslagen lifecycle blijft zoals hij is: er is geen migratie nodig.
- **De filters en tellers** van de api gebruiken dezelfde functie. De query-param heet `status=te_doen|geaccordeerd|gevalideerd|afgewezen|vervangen`. De tellers sluiten elkaar uit en tellen op tot het totaal.
- **De frontend rekent niets.** Er is één `StatusLabel` voor `stand.status`, met één tabel van woord en toon (`lib/status.ts`) en een drift-test tegen de api, zoals bij de JAS-klassen. Hij toont de reden als gele regel. Een vormtest houdt een tweede statuspil op een kaartje of rij tegen.
- **De filterchips:** één rij *Status* met precies de statussen die voor de soort bestaan, plus *Alle*. Een kenmerk (Generiek, Beleidsregel, Door mij, werkgebied) is een aparte keuze naast de rij, nooit een statuschip.
- **In het gesprek:**
  - De tools van Lex (`zoek_regels`, begrippen, annotaties, scenario's) geven `stand` terug en nemen dezelfde `status`-filter aan (enum = de set hierboven).
  - De lijsten en commando's (`bronmodel/lijsten.py`, `RijLabel`) gebruiken hetzelfde woord en dezelfde toon.
  - Een antwoord toont nooit een ruwe api-waarde (`Antwoord.tsx`, `ScenarioNaspelen.tsx`).
  - In zijn tekst gebruikt Lex dezelfde woorden: dat komt in de schrijfrichtlijn en de toolbeschrijvingen. Een vraag als "welke begrippen zijn nog te doen?" komt zo uit bij `status=te_doen`.
  - Een wijziging van de toolbeschrijving verandert het gedrag van Lex, dus hoort er een lichte meting bij (ADR-010).

## Besluiten (gebruiker, 16 dec 2026)

1. **Concept** gaat op in *Te doen*; de reden staat in de gele regel.
2. **Gevalideerd** is de hoogste trede van de status, voor begrippen, regels en scenario's.
3. **Woorden:** de annotatielaag *Afgerond* heet *Geaccordeerd* (knop *Annotatie accorderen*), een markering *verworpen*
   heet *afgewezen*, en een open punt is *Besloten* in plaats van *Geaccordeerd*.
4. **Afgewezen** is neutraal.

## Uitvoering

- **De query-param heet `stand`, niet `status`** (afwijking van *Eén bron van waarheid*, PR 1). `status` blijft de
  opgeslagen levensloop filteren, want graph-qa gebruikt hem tot de tools in stap 3 omgaan; zo landen er geen twee
  betekenissen op één param. Het antwoord draagt `per_stand` (de weergavestatus, elkaar uitsluitend) naast
  `per_status` (de opgeslagen status, voor Lex). Stap 3 kan `status` daarna laten vervallen of omzetten.
- **Het annotatiepaneel** krijgt `stand` op de weergave (`samen` over de lagen, met de voorrang van hierboven); het
  overzicht per laag. Het paneel laadt na elke handeling opnieuw, dus de stand loopt niet achter.
- **De herbeoordelingen van het begrippenkader** vragen de bronboom en komen apart van de api
  (`…/herbeoordelingen`); het kader maakt daar *Te doen* van (`teDoenStand`), behalve bij een vervangen begrip. Dat is
  de enige plek waar de webapp een stand samenstelt.
- **PR 2** (16 dec 2026): het juridisch scenario (`van_scenario`), het open punt (`van_open_punt`, met de status
  *Besloten*, groen) en de bronselectie van een deelvraag (`van_bronselectie`) dragen ook `stand`; de woorden
  *Annotatie accorderen*, *afgewezen* (markering), *Juist* en *Nagekeken door Lex*. De reden van *Te doen* staat op een
  rij zonder gele regel als tooltip op het label. De deelvraag zelf (voorgesteld, actief, afgewezen) houdt haar eigen
  levensloop: die toont het scherm als voorstel van Lex, niet als status.
- **PR 3** (16 dec 2026), het gesprek: `agent/stand.py` in graph-qa (de woorden en de sets van de api, kruistest
  `tests/werkgebied/test_stand.py`). `search_begrippen`, `get_begrip`, `search_regels`, `get_regel` en `get_scenario`
  geven de ene status (`status`, `regel_status`, `scenario_status`) met `te_doen` als reden; *herbeoordelen* en
  *gevalideerd* zijn geen losse velden meer, *beleidsregel* is een kenmerk. Het filter `status` van de zoektools is de
  ene status; bij de begrippen zet de tool hem om naar de opgeslagen status voor de voorselectie in de graaf, en beslist
  de api. De vraag "welke begrippen zijn nog te doen?" komt uit bij `te_doen`; "geaccordeerd" neemt gevalideerd mee.
  Het antwoordblok (`bronmodel.antwoord`, `Antwoord.tsx`) toont één `StandLabel`; een ouder bericht vertaalt
  `standUitAntwoord`. De lijst van de regels (`/regels`) heeft het woord en de toon van de werkplek. De schrijfwijze van
  Lex (promptblok en richtlijn §13) noemt de woorden. Meting: [`metingen/statussen-gesprek-2026-12-16`](metingen/statussen-gesprek-2026-12-16/README.md).
- **Gevalideerd** heeft de bestaande eigen toon (groen gevuld), in api en webapp gelijk (`TOON`, drift-test).

## Volgorde van bouwen

1. In de api: `weergavestatus` per soort, met tests, `stand` in de contracten, en het filter en de tellers.
2. In de frontend: `lib/status.ts` met de drift-test, `StatusLabel` op `stand`, `TeDoenLabel` weg, de chips per soort, en de vormtest.
3. In het gesprek: de tools, `lijsten.py`, `Antwoord.tsx`, de schrijfrichtlijn en een meting.
4. Documentatie: `docs/componenten/`, `frontend/CLAUDE.md` §Generieke componenten, en de api-`CLAUDE.md`.
