# Begripvoorbeelden en uitleg na de promptwijziging (16 dec 2026)

**Code:** voor = de prompts van `fdf912bf` (de regie *Werk alle begrippen uit*, #2304); na = `ded2ce81` (#2306).
**Model:** `claude-sonnet-4-6` op acceptatie. **Regime:** licht, één run per actie (zie het meetlogboek).

## Opzet
- Werkgebied Termijnen, tien begrippen met een definitie: termijnbedrag, betalingstermijn, dagtekening van het
  aanslagbiljet, kalendermaand, winningsvergunning, voorlopige teruggaaf, aanslag, belastingschuld, ontvanger,
  aantal termijnen.
- **Voor:** de voorstellen uit de regie van 15–16 dec (promptversie voorbeelden `cd1e15734afa`, uitleg
  `04782c24a9d0`). **Na:** per begrip één run *voorbeelden* en één run *uitleg* (promptversies `10de707a740d`
  en `28a6d28d1c20`), in gesprek `acc-test-meting-voorbeelden-uitleg`.
- Bij een paar begrippen is de definitie tussen voor en na veranderd, doordat de jurist die heeft bijgesteld. De
  voorbeelden rusten dus niet overal op dezelfde definitie.
- **Telling in code** (`score.py`, uitkomst in `telling.txt`): over alle voorstellen.
- **Blinde toets:** 20 voorbeelden van voor en 20 van na, door elkaar (`blind.json`, de sleutel in
  `sleutel.json`). Een agent-jurist zonder kennis van de fase gaf per voorbeeld drie oordelen: oordeel juist,
  feiten juist, bruikbaar zonder herschrijven (`oordeel.json` noemt de nummers met "nee").
  - Bij voor zijn begrippen weggelaten waarvan de definitie toen leeg of afgekapt was.

## Uitkomst

| | voor | na |
|---|---|---|
| voorbeelden | 53 | 43 |
| concreet: naam én datum of bedrag (code) | 1 | 32 |
| begrip vooraan (code) | 0 | 38 |
| oordeel *onzeker* | 10 | 4 |
| soort *grensgeval* | 12 | 4 |
| fragment-id in tekst of motivatie (voorbeelden + uitleg) | 7 | 0 |
| blind: oordeel juist | 19/20 | 18/20 |
| blind: feiten juist | 16/20 | 16/20 |
| blind: bruikbaar zonder herschrijven | 11/20 | 15/20 |
| uitleg: B1-vlag lijdende vorm / lange zin | 4 / 3 van 11 | 3 / 1 van 10 |
| uitleg: vakterm onverklaard | 3 van 11 | 6 van 10 |

- **Wat verbeterde.** De voorbeelden zijn bruikbaarder doordat ze concreet zijn. Bij voor vielen er negen af,
  vooral omdat ze abstract of kunstmatig waren; bij na vijf. Fragment-id's komen niet meer voor.
- **Wat gelijk bleef.** Het juridische oordeel en de feiten bleven gelijk. Een concreet geval noemt meer feiten,
  en die zijn soms fout.
  - Bij na zag de jurist twee keer een betalingstermijn van "één maand" voor een gewone aanslag (art. 9 lid 1
    IW 1990 geeft zes weken).
  - Ook twee keer "onzeker" bij ontvanger, waar de definitie het beslist.
  - Eén tegenvoorbeeld (17) was tegenstrijdig: het bedrag "wordt als termijnbedrag aangemerkt", met het oordeel
    "niet". De jurist kon de drempel van € 49 daarin ook niet herleiden. Die staat in de Leidraad, par. 9.3, en
    die paragraaf las hij niet.
- **Uitleg.** De tekst noemt minder lijdende vorm en lange zinnen, maar vaker een onverklaarde vakterm. De
  bevoegdhedenteller in code (een woordlijst) is te grof om iets over de inhoud te zeggen. Dat blijft een punt
  voor de jurist.

## Grenzen
- Dit is één run, met één beoordelaar die zelf een model is. Het is geen juridisch oordeel, maar een indicatie.
- 20 tegen 20 is te klein om verschillen van één of twee gevallen te duiden.
- De ruwe voorstellen staan op acceptatie, bij de tien begrippen, en zijn niet in de repo opgenomen.
