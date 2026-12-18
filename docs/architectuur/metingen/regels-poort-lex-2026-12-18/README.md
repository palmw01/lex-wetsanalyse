# Meting poort en Lex na de beoordeling Termijnen (ADR-021), 18 dec 2026

Een lichte meting (ADR-010, P19): één run, op de vorm die geraakt is. Hij volgt op bundel #2386, die de poort strenger maakte en het gedrag van Lex aanpaste na de beoordeling van de drie Termijnen-regels. De meting toetst of Lex en de poort de bevindingen uit die beoordeling nu afvangen.

## Opzet

- **Code:** `master` op `e45b5322` (#2386), op acceptatie.
- **Werkgebied:** Termijnen (Invorderingswet 1990, art. 9), proefdata.
- **Regel:** *bepalen invorderbaarheid van een belastingaanslag* (`59afa824…`, revisie 2). Die regel bevat zelf nog de oude uitkomst *termijn na* + *dagtekening van het aanslagbiljet*.
- **Eerste poging.** Die mat niets. Lex hergebruikte een klare run, omdat het oude voorstel `gevallen` (`4c24ac9e…`, van vóór #2386) nog open stond. De nieuwe poort keurt dat voorstel zelf af (`termen_vorm`).
- **Tweede poging.** Daarvoor is alleen dat voorstel afgewezen; daarna draaide één run `alles` en één leesronde `regel_interpretatie`.
- **Runs:** uitwerken `e9c81d26…`, met de kaartruns gevallen `ba6f9391`, uitleg `adb8b3b2` en voorbeelden `9f22752b`; leesronde `a7ffd237` (kaartrun `e548b067`).
- **Tokens:** gemeten als delta van het gedeelde accountbudget. Andere sessies kunnen in die delta meetellen.

## Uitkomst

| Toets | Uitkomst | Wat we zagen |
|---|---|---|
| a. De uitvoer is geen term; er is geen operatorbegrip *termijn na* | ja | — |
| b. De uitkomst is *na* + een duur + dagtekening, zonder "na … na" | deels | Er staat geen dubbele *na* meer, maar de volgorde is omgekeerd: "*dagtekening van het aanslagbiljet* **na** 6 weken". De rekenkern leest het goed als datum plus duur. |
| c. Er staat geen "indien waar" en geen loze voorwaarde | ja | — |
| d. Meldingen noemen begrippen bij naam, zonder uuid | ja | — |
| e. De uitkomst is een datum en de uitvoer is geen datum | deels | De poort meldt `uitvoer_zonder_soort` en stelt een waardebereik datum voor. Lex zelf zegt het niet en stelt geen andere uitvoer voor. |
| f. De leesronde blijft onder 150k tokens en doet geen voorstel zonder vondst | nee | Ongeveer 551k tokens. Er kwamen 8 voorstellen, waaronder twee uit stukken die de subagent zelf irrelevant noemde. De bevestigingskaart noemt zowel ~150k als ~600k. |
| g. De toelichting staat erbij bij `alles` | nee | Er is geen run en geen voorstel, en Lex meldt dat niet. |

**Tokens:** `alles` ≈ 11,8k; de leesronde ≈ 551k. De `meting`-events van beide runs tellen de kaartruns niet mee (invoer en uitvoer 0).

**Voorbeelden:** drie voorbeelden, alle drie door de api aangenomen. De voorspelling rekent ze alle drie (2026-01-01 → 2026-02-12, 2026-03-19 → 2026-04-30, onbekend → onbekend).

## Bevindingen voor de volgende stap

1. **De leesronde weigert een regel.** *Zoek de interpretatie* vanuit een regel wordt geweigerd: `supervisie._leesronde` laat alleen `open_punt` en `begrip` door. Alleen via `regel_interpretatie` start de leesronde.
2. **Het plafond van de leesronde werkt niet in deze route.** De ronde kostte ongeveer 551k tegen een plafond van 150k. Daarnaast komen er voorstellen uit stukken die de subagent zelf irrelevant noemde, en is één duiding verkeerd geknipt (`b48a890a` begint met de tekst van een ander stuk).
3. **Lex kiest de verkeerde volgorde.** Hij schrijft "X **na** duur" waar de handleiding "duur **na** X" schrijft.
4. **Een verouderd voorstel houdt een nieuwe run tegen.** Een klare run met een open voorstel wordt hergebruikt, ook als de huidige poort dat voorstel afkeurt.
5. **De toelichting ontbreekt stil bij `alles`.**
6. **Kleinere punten:**
   - voorstellen die rusten op een afgewezen voorstel, houden status `open` met `verouderd: true`;
   - een aandachtspunt is afgekapt;
   - de zinsteller van de uitlegcontrole telt verkeerd (vijf zinnen geven "meer dan vijf");
   - `door.model` is leeg bij de interpretatie;
   - de meting-events tellen de kaartruns niet mee.
