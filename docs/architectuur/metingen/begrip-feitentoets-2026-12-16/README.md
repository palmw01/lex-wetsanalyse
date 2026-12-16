# Feitentoets op begripvoorbeelden (16 dec 2026)

**Code:**
- ronde 1: `ade209d3` (#2308): elk voorbeeld krijgt een anker (fragmenten), en een feitentoets in code legt termijnen en
  artikelverwijzingen naast de bron;
- ronde 2: `649cd512` (#2310): artikel en lid komen uit de bron-IRI, niet alleen uit het label.

**Model:** `claude-sonnet-4-6` op acceptatie. **Promptversie** voorbeelden: `b23fc3af127c` in beide rondes (de feitentoets
telde toen nog niet mee in de promptversie; sinds deze PR wel, via `feitentoets.VERSIE`).

**Regime:** licht, één run per begrip per ronde (zie het meetlogboek).

## Aanleiding
De meting van dezelfde dag ([`../begrip-voorbeelden-2026-12-16/`](../begrip-voorbeelden-2026-12-16/README.md)) liet zien
dat concrete voorbeelden bruikbaarder werden, maar niet juister in hun feiten. Twee keer noemde Lex een betalingstermijn
van "één maand" bij een gewone aanslag, waar art. 9 lid 1 IW 1990 zes weken geeft. Daarnaast was er een termijn uit het
verkeerde lid.

## Opzet
- Werkgebied Termijnen, dezelfde tien begrippen als in de vorige meting, in gesprek `acc-test-meting-feitentoets`.
- Vóór elke ronde zijn de open voorbeeldvoorstellen van die tien begrippen afgewezen, met een reden. Zonder dat geeft de
  api de vorige run terug: hij ontdubbelt op begriprevisie, manifest en onderzoek, niet op promptversie.
- `score.py` telt in code. De uitkomst staat in `telling.txt`, de gevlagde voorbeelden van ronde 2 in `vlaggen.json`.
  De namen in de voorbeelden zijn verzonnen.

## Uitkomst

| | ronde 1 | ronde 2 |
|---|---|---|
| voorbeelden | 41 | 42 |
| met een anker (fragmenten) | 41 | 42 |
| met een feitencode | 31 | 12 |
| `VERWIJZING_NIET_GELEZEN` | 31 | 9 |
| `TERMIJN_NIET_IN_BRON` | 1 | 3 |
| `TERMIJN_ANDERE_BEPALING` | 0 | 1 |
| met een termijn in de tekst | 7 | 8 |
| waarvan letterlijk in het anker | 4 | 5 |

- **Ronde 1 vond een fout in de toets zelf.** Op acceptatie heten de labels "Artikel 9 · Lid 5 – Invorderingswet 1990".
  Die las de labelparser niet, waardoor bijna elke verwijzing "niet gelezen" leek. #2310 haalt artikel en lid uit de
  IRI.
- **De termijnfout uit de vorige meting komt niet meer voor.**
  - Met een anker noemt Lex "zes weken" bij een gewone aanslag (art. 9 lid 1).
  - "Eén maand" noemt hij alleen bij de navorderingsaanslag of een termijnregeling.
  - Van de acht voorbeelden met een termijn staat die bij vijf letterlijk in het anker.
- **De twaalf vlaggen van ronde 2:**
  - *Negen keer een verwijzing die Lex niet las.* Voorbeelden zijn art. 11 lid 1 AWR, art. 2 lid 2 IW, art. 54
    Mijnbouwwet, en art. 9 lid 5 bij een voorbeeld dat op de Leidraad rust. Dat is terecht: de verwijzing kan kloppen,
    maar Lex las de bepaling niet.
  - *Eén termijn uit een andere bepaling.* Bij betalingstermijn rust "één maand" op art. 24 lid 2 IW. Die staat in art. 9
    lid 2 IW en Leidraad 9.5. De jurist moet nagaan welke bepaling het geval regelt.
  - *Drie termijnen die niet in de bron staan.* Het zijn uitgerekende feiten van het geval: "twee maanden" en "tien
    maanden" over van het jaar, en "dertig dagen" in een tegenvoorbeeld. Ze zijn geen fout. De tekst van
    `TERMIJN_NIET_IN_BRON` zegt dat ook.

## Grenzen
- Dit is één run per ronde, zonder blinde inhoudelijke toets. Of een termijn die wél in het anker staat bij het geval
  hoort, is niet beoordeeld.
- Een berekende termijn geeft een vlag die geen fout is: 3 van de 12.
- Bedragen en datums toetst de feitentoets niet. De drempel van € 49 uit de Leidraad blijft dus een punt voor de jurist.
- De ruwe voorstellen staan op acceptatie, bij de tien begrippen.
