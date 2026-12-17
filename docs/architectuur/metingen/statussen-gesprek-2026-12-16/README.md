# Eén status in het gesprek: lichte meting (16 dec 2026)

Soort: *meting* · Plan: [`plan-statussen.md`](../../plan-statussen.md), PR 3 · Regime: licht (ADR-010)

## Opzet

- **Omgeving:** acceptatie, werkgebied *Termijnen* (56 begrippen: 45 geaccordeerd, 11 te doen; 0 afleidingsregels).
- **Model:** `claude-sonnet-4-6` via de centrale agent, één run per vraag.
- **Vragen:** Q1 *Welke begrippen zijn nog te doen?* en Q2 *Welke afleidingsregels zijn geaccordeerd, en welke moeten
  nog?*.
- **Criterium (vooraf):** Lex gebruikt de begrippen- of regeltool met het statusfilter van het scherm, noemt per
  object één status in de woorden van het scherm, en het aantal klopt met `per_stand` van de api.
- **Testgesprekken:** `acc-test-2026-12-16-statussen` en `-2`, na afloop opgeruimd.

## Uitkomst

| Ronde | Code | Vraag | Toolaanroep | Uitkomst |
|---|---|---|---|---|
| 1 | `cd1513b0` (#2316) | Q1 | `search_begrippen` met `status: [te_doen]` én `zoekterm: "te doen"` | 0 treffers: de zoekterm zocht de woorden *te doen* in naam en definitie. Fout |
| 1 | `cd1513b0` | Q2 | `search_regels` met statusfilter | 0 regels; de api heeft er ook 0 (`/api/regels`, totaal 0). Juist |
| 1 | `cd1513b0` | Q1 herhaald, zelfde gesprek | `search_wetgeving` met `status: te_doen` (0), daarna zonder filter (10 wetteksttreffers) | Lex vroeg of hij alle begrippen moest opvragen. Fout: verkeerde tool, het onbekende argument werd stil genegeerd |
| 2 | `bbead495` (#2318: een zoekterm die alleen een status noemt, is een filter) | Q1, vers gesprek | `search_begrippen` met `status: [te_doen]`, `zoekterm: "te doen"` | 11 begrippen, gelijk aan `per_stand.te_doen` van de api, elk met de reden *beoordelen en accorderen*. Juist, maar met de melding *onvolledig* |

Tokens: ronde 2 Q1 ±91k (cache gelezen 77k), 3 modelaanroepen.

## Bevindingen en vervolg

1. **Zoekterm als filter** (ronde 1): opgelost in #2318 en bevestigd in ronde 2.
2. **Onvolledig zonder reden** (ronde 2): de projectie liep niet achter (graafcontrole: geen achterstand). *Te doen*
   selecteert in de graaf ook geaccordeerde begrippen voor, want een geaccordeerd begrip kan opnieuw moeten. Dat
   zijn er 56, boven de grens van 50 kandidaten per bevestiging, dus de tool meldde `volledig: false`. Opgelost in de
   nazorg-PR: tot 500 kandidaten uit de graaf, door de api in porties van 50 bevestigd.
3. **Verkeerde tool met een statusfilter** (ronde 1, herhaalde vraag): na twee lege uitkomsten koos het model
   `search_wetgeving` met `status`. Het schema kent dat argument niet, maar de tool negeerde het stil. In de
   nazorg-PR geeft een graaftool met een onbekend argument een fout; bij `status` verwijst die naar
   `search_begrippen`, `search_regels` of `search_annotaties`. Niet opnieuw gemeten: de aanleiding (de lege eerste
   uitkomst) is met punt 1 weg.
