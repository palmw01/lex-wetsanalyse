# Meting regels-agent: voorstellen in plaats van opstellen (ADR-021 PR 6), 18 dec 2026

De lichte meting (ADR-010, één run, nul tokens) bij PR 6 van ADR-021: de taak `opstellen` (Lex schreef een conceptregel)
is `voorstellen` geworden (Lex legt een kaartje neer met het concept in contract v2; de jurist maakt de regel). De
nulmeting is [r5-regels-agent-2026-12-08](../r5-regels-agent-2026-12-08/README.md).

## Opzet

- **Code:** branch `adr021-pr6-lex-voorstellen` op `6ad61de4` (ADR-021), met het waardebereik van bijlage A (18 dec), zonder
  model.
- **Set:** `tools/graph-qa/eval/regelsets/termijnen.json`, dezelfde bevroren set als de nulmeting.
- **Draaien:**

  ```bash
  cd tools/graph-qa
  uv run python -m eval.regels_meting eval/regelsets/termijnen.json --naar <map>
  ```

  `meting.md` en `meting.json` in deze map, met het nieuwe deel *Voorstellen* (`meet_voorstellen`). Ze worden niet
  achteraf gewijzigd.
- **Aantal voorwaarden in de referentie:** lokaal geteld in de afleidingsregelbibliotheek (set
  `termijnen-bibliotheek-2026-11`, [manifest](../../../wetsanalyse/referentieset-bibliotheek/manifest.json)): de regels
  met een voorwaarde (`- …`) in de regeltekst, gelezen met `eval/extern_bibliotheek.py` (`lees_pagina`). Hier staan alleen
  de getallen; de bibliotheek en de koppeling van haar regels aan de uitvoeren blijven lokaal.

## Uitkomst

Invoerbegrippen zijn hier een **verzameling** per regel (welke begrippen noemt het voorstel), niet de invoer op volgorde
van de nulmeting; de kolom *R5-concept nu* is het concept van R5 op dezelfde basis, met dezelfde maat.

| Maat | Nulmeting 8 dec (R5) | R5-concept nu | Voorstel: concept (v2) | Voorstel: kaartje |
|---|---|---|---|---|
| uitvoer (recall / precisie) | 1,00 / 0,75 | 1,00 / 0,86 | 1,00 / 0,86 | 1,00 / 0,86 |
| soort (recall) | 0,67 | 1,00 | 1,00 | 1,00 |
| invoerbegrippen (recall / precisie) | 0,17 / 0,12 (op volgorde) | 0,64 / 0,82 | 0,43 / 1,00 | 0,64 / 0,82 |

Per regel (invoer: goed in het concept / goed op het kaartje / verwacht; voorwaarden: in het voorstel, in het R5-concept,
in de bibliotheek):

| Regel | Soort | Invoer | Voorwaarden | Ontbreekt |
|---|---|---|---|---|
| aantal termijnen | rekenregel ✓ | 2 / 2 / 3 | 0 · 0 · 8 | 8 |
| vervaldag | rekenregel ✓ | 3 / 4 / 5 | 0 · 1 · – | 12 |
| termijnbedrag | rekenregel ✓ | 0 / 0 / 2 | 0 · 0 · 1 | 3 |
| wijze van uitbetaling | beslisregel ✓ | 0 / 2 / 2 | 0 · 0 · – | 1 |
| tijdstip van verrekening | rekenregel ✓ | 1 / 1 / 2 | 0 · 0 · 6 | 5 |
| bevoegdheid tot verrekening vóór het verstrijken van de betalingstermijn | beslisregel ✓ | 0 / 0 / 0 | 0 · 0 · 4 | 1 |

– = geen eenduidige tegenhanger in de bibliotheek (die snijdt de regels fijner: 36 regels tegen 6 uitvoeren).

## Wat het zegt

1. **Uitvoer en soort** zijn gelijk aan het R5-concept: zes van zes, plus één kaartje te veel (een uitvoer die een hele
   zin uit de wettekst is). De soort was op 8 dec 0,67; dat is na de nulmeting rechtgezet, niet in deze PR.
2. **Invoerbegrippen in het concept dalen** (0,64 → 0,43) en worden **precies** (0,82 → 1,00). Contract v2 kent geen
   apart invoerveld: een begrip staat alleen in het concept als term van een uitkomst of voorwaarde. Code zet er alleen
   een begrip in dat de tekst letterlijk noemt (`_invoer_in_tekst`). Daarom noemt het **kaartje** de invoer van het
   skelet apart (`invoer`): daar is de dekking weer die van R5, en de jurist zet ze in een term.
3. **Voorwaarden: nul.** De bibliotheek telt 19 voorwaarden over vier regels; het skelet levert er één (vervaldag), en
   die valt weg omdat de markering geen begrip heeft (hij staat in `ontbreekt`). Een voorwaarde als term vraagt een
   begrip; Lex verzint er geen. Dit is het grootste gat, en het is een gat in de begrippen, niet in de omzetting.
4. **Ontbreekt** is per kaartje zichtbaar (1–12 meldingen): wat de jurist eerst op Begrippen maakt. De set heeft geen
   waardebereiken, dus elk kaartje meldt ook "het waardebereik van …" voor de uitvoer en de begrippen in het concept;
   met waardebereiken volgt de soort daaruit (bijlage A) en vallen die meldingen weg.

## Gevolg

- `voorstellen` is geen proef (`PROEF` leeg): het kaartje beslist niets, de jurist maakt de regel.
- De volgende winst zit in de begrippen onder de voorwaarden (de begrippenketen), niet in meer code hier.
