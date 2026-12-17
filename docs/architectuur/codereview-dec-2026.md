# Codereview december 2026

Review van alle code die tussen 3 en 17 december 2026 veranderde (`ca115ee5..9cb33df0`: 206 commits, ±45.000 regels
code zonder tests en documentatie). Zeven reviewers, elk op één gebied, alleen lezend; elke bevinding daarna in de code
nagelopen. Vraag gebruiker 17 dec 2026: "inventariseer en breng in kaart en daarna geprioriteerd alles oplossen, groot en
klein". De kolom *Stand* houdt bij wat ermee gebeurde.

**Prioriteit.** P1: brongetrouwheid, dataverlies, privacy of beveiliging; P2: een verkeerde status, een fout die stil
blijft of een scherm dat hangt; P3: klein, latent of een regel uit een `CLAUDE.md`.

## Api – documenten en kennisbank

| # | Prio | Plek | Wat | Stand |
|---|---|---|---|---|
| AD1 | P1 | `werkgebied_store.wis`, `documenten_store._schoon_gesprekken` | Na het wissen van een werkgebied vindt verwijderen van een eerder gedeeld document de gesprekken van anderen niet meer (de koppeling via `gesprekken.werkgebied_id` is weg): citaten blijven staan | opgelost in #2348 |
| AD2 | P1 | `documenten_store` (extractie, render) | Geen grens op gelijktijdige extractie-/renderprocessen (512 MiB elk) en `to_thread` op de gedeelde executor: OOM van de api, andere routes wachten | opgelost in #2348 |
| AD3 | P2 | `document_verwijzingen.herken_paginas`, `_leg_vast`, `schoon_bericht` | Zwaar CPU-werk (regex over miljoenen tekens) op de event loop | opgelost in #2348 |
| AD4 | P2 | `documenten_store.lus`, `herken_open` | Eén falend document legt de bewaartaak stil (één transactie, één `try`) | opgelost in #2348 |
| AD5 | P1 | `kennisvoorstellen.document_van` | Een niet-eigenaar kan een in een werkgebied gedeeld document als kennisvoorstel vrijgeven; de kopie overleeft het verwijderen | opgelost in #2348 |
| AD6 | P2 | `kennisvoorstellen.neem_op`, `kennisbank.lijst` | Kopie vóór de statuscontrole: na een 409 blijft een onverwerkte kopie zichtbaar in de kennisbank | opgelost in #2348 |
| AD7 | P2 | `kennisbank._toets_vorige` | Twee versies met dezelfde `vervangt` gelden allebei | opgelost in #2348 |
| AD8 | P2 | `kennisvoorstellen.dien_in` | Na *afgewezen* kan de bevinding nooit meer op beleid behouden worden (doodlopend pad) | opgelost in #2348 |
| AD9 | P2 | `kennisvoorstellen._voorstel` | Een samengevoegd voorstel toont een ander het id en de bestandsnaam van een privédocument | opgelost in #2348 |
| AD10 | P3 | `kennisbank.wijzig` | Een nieuwe titel komt niet in de fulltext | opgelost in #2348 |
| AD11 | P3 | `documenten_store.lijst(gesprek_id=…)` | Geen eigendomscontrole op het gesprek | opgelost in #2348 |
| AD12 | P3 | `kennisvoorstellen.dien_in` | Graafaanroep binnen een open transactie; `ValueError` geeft 500 | opgelost in #2348 |
| AD13 | P3 | `kennisbank` upload | De audit van een geweigerde upload noemt de beheerder niet | opgelost in #2348 |
| AD14 | P3 | `kennisbank.lijst` | Geweigerde stukken staan voor iedereen in de lijst | opgelost in #2348 |

## Api – werkgebieden, scenario's, regels, begrippen en status

| # | Prio | Plek | Wat | Stand |
|---|---|---|---|---|
| AW1 | P2 | `annotatie_v2_store.weergave` | De stand van een laag rekent over een lege lijst (`laag_id` tegen de bron-IRI): het paneel zegt *Accorderen* terwijl er markeringen open staan | opgelost in #2347 |
| AW2 | P2 | `begrippen_overzicht._stand` | Een andere status dan de begripkaart; filter `stand` en `per_stand` kloppen niet | opgelost in #2347 |
| AW3 | P1 | `scenario_store._markeringen`, `_relaties`, `scenario_controle.bronstand` | Vervangen of verworpen markeringen en relaties tellen als bestaande bron; `_begrippen` filtert niet op werkgebied | opgelost in #2347 |
| AW4 | P1 | `open_punten.post_punt` | Een open punt van Lex zet een geaccordeerde regel terug naar concept, en de herkomst wordt niet getoetst | opgelost in #2347 |
| AW5 | P2 | `scenario_naspelen.begin` | Opnieuw naspelen haalt een gevalideerd scenario terug naar Geaccordeerd | opgelost in #2347 |
| AW6 | P3 | `graaf.py` | `deel=alles` parseert ±35 MB JSON op de event loop | opgelost in #2347 |
| AW7 | P3 | `samenhang.samenhangen`, `markeringen_bij` | `gather` zonder `return_exceptions`; de hele elementtabel wordt gelezen | opgelost in #2347 |
| AW8 | P3 | `begrip_store._met_herbeoordelen`, `scenario_store` | Reden van herbeoordelen kan een signaal worden; een kring van varianten is niet te wissen | opgelost in #2347 |

## graph-qa – ketens, regie en taakagents

| # | Prio | Plek | Wat | Stand |
|---|---|---|---|---|
| GK1 | P1 | `regie/regisseur.py`, `nodes/agent_taak.py` | Een taakagent die faalt of weigert eindigt als *klaar*: de regie rondt de fase voorlopig af en komt er niet meer terug | opgelost in #2345 |
| GK2 | P2 | `regie/regisseur._zet_stand` | Zonder revisie na heropenen (422): de fase blijft hangen | opgelost in #2345 |
| GK3 | P1 | `scenario_opzet.inhoud` | Een nieuwe revisie van het scenario wist stil het werk van de jurist aan een stap als het model de gebeurtenis anders formuleert | opgelost in #2345 |
| GK4 | P2 | `nodes/scenario_aanvullen` | Een modelstoring bij de vraag breekt de beurt af, ook na een geslaagde schrijfactie | opgelost in #2345 |
| GK5 | P2 | `uitstel._noemt` | Elke zin met "beleid" koppelt aan elke klaarstaande bron | opgelost in #2345 |
| GK6 | P3 | `uitstel._gelezen` | Een bron zonder BWB-id of nummer telt als gelezen | opgelost in #2345 |
| GK7 | P2 | `agents/regels.py` | Het dossier leest tot 120 bepalingen achter elkaar | opgelost in #2345 |
| GK8 | P3 | `beurt._maak_scenario`, `nodes/delegatie_plan` | Een netwerkfout geeft een onjuiste melding | opgelost in #2345 |

## graph-qa – toollaag, retrieval, ankers en grounding

| # | Prio | Plek | Wat | Stand |
|---|---|---|---|---|
| GT1 | P1 | `grounding._leden_in_tekst`, `curate_sources` | Casefold tegen `%3A` (Awb 3:40): de hele regeling valt uit de bronnenlijst, het antwoord staat zonder herleidbare bron | opgelost in #2346 |
| GT2 | P1 | `sjablonen/duiding.uit_gelezen_tekst` | Een zin uit een andere regeling wordt citaat bij een niet-gelezen artikel | opgelost in #2346 |
| GT3 | P1 | `peildatum.met_peildatum` | De peildatum van het werkgebied overschrijft een moment uit de vraag ("in 2015") | opgelost in #2346 |
| GT4 | P2 | `peildatum._PEILDATUM` | "op 12 mei 2021" (een uitspraak) wordt een peildatum | opgelost in #2346 |
| GT5 | P2 | `peildatum.van_beurt` | Een datum uit de herschreven vraag van het model wordt peildatum "uit de vraag" | opgelost in #2346 |
| GT6 | P2 | `sjablonen/contenttoets` | Een kennisbankpagina die niet meer geldt, draagt een oordeel | opgelost in #2346 |
| GT7 | P3 | `sjablonen/contenttoets.passage_in` | Afbreekteken U+FFFE: een letterlijke passage wordt niet gevonden | opgelost in #2346 |
| GT8 | P2 | `pad._anker_id`, `_raakt` | Ongecodeerd artikelnummer en prefixvergelijking: een niet-gelezen artikel staat als gebruikt in het pad | opgelost in #2346 |
| GT9 | P3 | `leesronde.in_vorm` | Substring in plaats van heel id | opgelost in #2346 |
| GT10 | P3 | `leesronde` | Een lange passage is niet meer letterlijk | opgelost in #2346 |
| GT11 | P3 | `anker._q_begrippen` | `LIMIT 300` zonder volgorde | opgelost in #2346 |
| GT12 | P3 | `spoorbronnen._omgeving` | Bron uit of mislukt staat als "niets" in het denkproces | opgelost in #2346 |
| GT13 | P3 | `anker.py`, `document_tools.niet_meer_geldig` | Dubbele ankers bij een `:id:`-IRI; vandaag in UTC | opgelost in #2346 |

## Frontend

| # | Prio | Plek | Wat | Stand |
|---|---|---|---|---|
| FL1 | P2 | `lib/api.ts` `gedeeldeGet` | Een herlaadactie na een wijziging sluit aan bij een oudere lopende GET: verouderde begrippenlijst | opgelost in frontend-PR (volgt) |
| FL2 | P3 | `app/api/admin/kennisvoorstellen/[id]/bestand` | `Cache-Control: private, no-store` valt weg; time-out 30 s | opgelost in frontend-PR (volgt) |
| FL3 | P3 | `app/api/kennisbank` | De query gaat niet door | opgelost in frontend-PR (volgt) |
| FL4 | P3 | `app/annotaties/element/[id]` | Het werkgebied-id wordt niet getoetst | opgelost in frontend-PR (volgt) |
| FC1 | P1 | `antwoord/BehoudenOpBeleid` | *Annuleren* tijdens uploaden of verwerken: het voorstel wordt toch ingediend | opgelost in frontend-PR (volgt) |
| FC2 | P2 | `antwoord/ContenttoetsPaneel` | Een geslaagde indiening wordt als mislukt gemeld als herladen faalt | opgelost in frontend-PR (volgt) |
| FC3 | P2 | `admin/KennisVoorstellen` `DocumentLezen` | Een oud antwoord toont de tekst van een andere pagina | opgelost in frontend-PR (volgt) |
| FC4 | P2 | `werkgebieden/ScenarioInhoud`, `ui/Bewerkbaar` | Ctrl+Enter zonder wijziging laat het formulier vastlopen; de sneltoets omzeilt verplichte velden | opgelost in frontend-PR (volgt) |
| FC5 | P2 | `antwoord/ContenttoetsPaneel` | Keuzeknoppen zonder bezig-stand: de laatste respons wint, niet de laatste klik | opgelost in frontend-PR (volgt) |
| FC6 | P2 | `StartActiviteiten`, `BegripKenmerken` | *Overnemen*/*Afwijzen* zonder bezig-stand: een dubbelklik geeft een onterechte 412 | opgelost in frontend-PR (volgt) |
| FC7 | P3 | `werkgebieden/DocumentenTab` | Uploaden zonder bezig-stand | opgelost in frontend-PR (volgt) |
| FC8 | P3 | `admin/KennisVoorstellen`, `KennisbankBeheerPanel` | `danger` in plaats van `afwijzen`; een "verplicht" veld is niet verplicht | opgelost in frontend-PR (volgt) |
| FC9 | P3 | `antwoord/ContenttoetsPaneel` | Eigen chip, rauwe knoppen en tekstvelden naast de generieke componenten | opgelost in frontend-PR (volgt) |
| FC10 | P3 | `antwoord/Antwoord`, `ScenarioInhoud`, `ScenarioVoorstel` | Meervoud zonder `aantal()`; de vormtest mist het | opgelost in frontend-PR (volgt) |
| FC11 | P3 | `werkplek/ScenarioKaartInvoer` | Bij het maximum voegt *Nog een stap* een onzichtbare rij toe | opgelost in frontend-PR (volgt) |
| FC12 | P3 | `werkgebieden/ScenarioNaspelen` | Terugval op positie kan de context van een andere stap tonen | opgelost in frontend-PR (volgt) |
| FC13 | P3 | `ui/Scheiding` | `pointercancel` bewaart een verdeling | opgelost in frontend-PR (volgt) |

## Infra, CI en scripts

| # | Prio | Plek | Wat | Stand |
|---|---|---|---|---|
| I1 | P2 | `bouwwacht.yml` | Na elke poort-run wordt een mislukte dispatch een waarschuwing: acceptatie blijft stil achter | opgelost in #2344 |
| I2 | P1 | `ratelimit.py`, `WEB_CONCURRENCY` | De rem op inloggen en 2FA geldt per worker: met 2 of 4 workers 2–4× zoveel pogingen | opgelost in #2344 |
| I3 | P2 | `poort.yml` | Een wijziging aan de browser-preloads draait de browserregressie niet | opgelost in #2344 |
| I4 | P3 | `bouwwacht.yml` | Draait ook na poort-runs van fork-PR's | opgelost in #2344 |
| I5 | P3 | `scripts/browsertests.mjs` | Een herkansing kan een echte fout verbergen | bewust zo: een herkansing staat als waarschuwing bij de PR |
| I6 | P3 | `graph-qa-docker-publish.yml` | De orjson-uitzondering in pip-audit verloopt niet vanzelf | opgelost in #2344 |
| I7 | P3 | `scripts/kwaliteit.py` | hadolint op een tag zonder digest | opgelost in #2344 |
| I8 | P3 | `scripts/kwaliteit.py` | Een kapotte meting toont 0 of laat het rapport wegvallen | opgelost in #2344 |
| I9 | P3 | `snelle_poort.sh`, `sonar_lokaal.py` | pytest zonder vaste versie | opgelost in #2344 |
| I10 | P3 | acceptatie-MCP `runruimte.ts` | Een koppeling losmaken mag in elk werkgebied | opgelost in #2344 |
