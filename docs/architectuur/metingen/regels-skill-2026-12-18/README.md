# Meting regels-skill naar ADR-021 (PR 8), 18 dec 2026

De lichte meting (ADR-010, één run, nul tokens) bij PR 8 van ADR-021: de methodeskill
`.claude/skills/wetsanalyse/references/afleidingsregels.md` beschrijft het model van ADR-021 (drie soorten met de zinnen
van de handleiding, termen begrip/woord/waarde, voorwaarden in twee lagen, het waardebereik met waar/onwaar, de
voorbeeldtabel van het boek met één oordeel, een smalle poort, Lex stelt voor). Daarbij gaan zeven gaten die de termen
van contract v2 al uitsluiten uit `regelgaten.json`, en zeggen de bewerkingen in `operatoren.json` "waar als" in plaats
van "ja als". De vergelijking is [regels-voorstellen-2026-12-18](../regels-voorstellen-2026-12-18/README.md) (PR 6).

## Wat deze wijziging aan Lex raakt

Niets in de prompt. `afleidingsregels.md` heeft geen methodemarkers (`<!-- methode:<id>:begin -->`), dus geen tekst
ervan komt via `methodepakket.py` in een systeemprompt; `methodepakket.py` en `agentprofielen.py` zijn na
`genereer_jas_klassen.py` ongewijzigd. Wel veranderen:

- `bronpakket.json`: de inhoud en hashes van de skill. Dat is de identiteit van het image (`imagemelding.py`,
  `catalogus.py`), geen prompttekst;
- `api/app/jas_regelgaten.py`: zeven codes minder. De api meldde ze in contract v2 al niet meer
  (`regel_store.regel_gaten` meet ze niet);
- `api/app/jas_operatoren.py`, `tools/graph-qa/agent/jas_operatoren.py`: de uitleg van zes bewerkingen ("waar als …").
  Die tekst gaat niet naar het model en niet in een berekening.

## Opzet

- **Code:** branch `claude/funny-mahavira-bcf363` op `adr021-pr7-basis` (`d54946a6`), met deze wijziging, zonder model.
- **Set:** `tools/graph-qa/eval/regelsets/termijnen.json`, dezelfde bevroren set als PR 6 en de nulmeting.
- **Draaien:**

  ```bash
  cd tools/graph-qa
  uv run python -m eval.regels_meting eval/regelsets/termijnen.json --naar <map>
  ```

  `meting.md` en `meting.json` in deze map. Ze worden niet achteraf gewijzigd.

## Uitkomst

`meting.md` en `meting.json` zijn, op de kopregel na, **gelijk** aan die van PR 6: inventaris, opstellen,
voorstellen (uitvoer 1,00/0,86, soort 1,00, invoerbegrippen in het concept 0,43/1,00, op het kaartje 0,64/0,82),
volledigheidstoets 1,00/1,00 en uitsluiting. Dat is wat je verwacht als de prompt niet verandert: de skilltekst volgt
hier de code, niet andersom.

## Wat nog niet gemeten is

- **Uitwerken per blok** (ADR-021 bijlage B, PR 7: `regel`, `uitleg`, `toelichting`, `interpretatie`, `voorbeelden`).
  Die taak staat nog niet op acceptatie; zijn meting hoort bij PR 7b (`regels-uitwerken-<datum>.md`). Ook daar leest Lex
  `afleidingsregels.md` niet: zijn prompts staan in graph-qa.
- **Een run met model op acceptatie** is voor deze PR niet gedaan: de prompt is byte-gelijk, dus een run meet alleen de
  spreiding van het model (zie het licht regime, ADR-010). Komt er later methodetekst over regels tussen de markers,
  dan vraagt dat wél een meting met model.
