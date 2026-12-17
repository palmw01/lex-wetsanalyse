# Eén status in het gesprek: nameting (17 dec 2026)

Soort: *meting* · Herhaling van [`statussen-gesprek-2026-12-16`](../statussen-gesprek-2026-12-16/README.md) na de
nazorg-PR · Regime: licht (ADR-010)

## Opzet

- **Omgeving en code:** acceptatie, graph-qa op `1a57c678` (#2320), werkgebied *Termijnen* (45 geaccordeerd, 11 te
  doen).
- **Model:** `claude-sonnet-4-6`, één run per vraag, in één vers gesprek (`acc-test-2026-12-17-statussen`, opgeruimd).
- **Vragen:** *Welke begrippen zijn nog te doen?* en daarna *Welke begrippen zijn geaccordeerd?*.
- **Criterium (vooraf):** het juiste aantal, één status per begrip, en geen melding *onvolledig* als alles er is.

## Uitkomst

| Vraag | Toolaanroepen | Uitkomst |
|---|---|---|
| Te doen | `search_begrippen` (route in code) met `status: [te_doen]`, 11 treffers, `volledig: true` | 11 begrippen, elk *te doen*, zonder *onvolledig*. Juist |
| Geaccordeerd | route in code met `limit: 25` (25 van 45, `volledig: false`); model met `offset: 25` (`ongeldige_argumenten`: de tool kent geen offset); model met `limit: 50` (45, `volledig: true`) | 45 begrippen, elk *geaccordeerd*, maar met *onvolledig* eronder. Fout |

Tokens: te doen ±91k (eerste beurt na de uitrol, cache koud), geaccordeerd ±68k.

## Bevindingen en vervolg

1. **Onterecht onvolledig na een afgekapte eerste zoekslag.** De code zette *onvolledig* onder het antwoord zodra
   één zoekslag in de beurt onvolledig was, ook als een latere met dezelfde vraag alles gaf. Opgelost in de volgende
   PR: het resultaat zegt wat er gezocht is (`gezocht`), en een volledige zoekslag met dezelfde vraag haalt een
   afgekapte in.
2. **De leesroute zocht met 25.** Een vraag naar alle begrippen met een status passeert dat snel; de route zoekt nu met
   de grens van de tool (50), zodat het model niet hoeft te bladeren.
3. **De zoektool deed er in de eerste beurt 11 s over** (eerder 0,3 s); in de volgende beurt 5 s en 1 s. Waarschijnlijk
   de eerste beurt na de uitrol. Niet verder onderzocht.
