# Meting: één afleidingsregel per uitvoer (18 december 2026)

Soort: *meting* (licht regime, ADR-010) · Code: `dc9668ee` (#2353–#2358 op acceptatie) · Uitgevoerd door: agent-jurist
via de acceptatie-MCP · Wijzig dit bestand niet achteraf.

## Wat er gemeten is

Besluit gebruiker 18 dec 2026: een afleidingsregel-markering zegt wat zij afleidt (`afleidt`), en een geneste
afleidingsregel met dezelfde uitvoer is een dubbeling. De keten vult `afleidt` uit het bewijs van de functiedetector
(`jas_pipeline/afleiding.py`) en verwerpt de binnenste van twee geneste regels met dezelfde uitvoer (`DUBBELE_UITVOER`).
De skill zegt het in `afleidingsregels.md` §*Eén regel per uitvoer*.

Eén run op Invorderingswet 1990, art. 9 lid 7 (`urn:bwb:BWBR0004770:artikel:9:lid:7`), het enige soort bepaling in de
graaf met "zoveel gelijke termijnen als …". De laag (revisie 19, geaccordeerd, 20 elementen) is daarvoor heropend, en na
de meting weer in de oude stand gezet: de nieuwe voorstellen afgewezen, de laag opnieuw geaccordeerd (revisie 23).

## Uitkomst

| | |
|---|---|
| Run | `651dbb31`, modus *opnieuw*, 39,7 s, 20.850 tokens in / 1.851 uit, 13 modelaanroepen |
| Kandidaten | 30: 20 aanvaard, 10 afgewezen |
| Nieuwe elementen | 2 (Variabele: "een dagtekening", "er maanden van het jaar zijn"); de rest viel samen met bestaande |
| Afleidingsregel "zoveel gelijke termijnen als er maanden van het jaar zijn" | `afleidt` = "aantal gelijke termijnen" (bewijs `CALCULATION_QUANTITY`) |
| Afleidingsregel "De eerste termijn vervalt …" | `afleidt` **leeg**: het model koos de klasse op een datumtoewijzing (`DATE_ASSIGNMENT`), en die code kende `afleiding.py` niet |
| `DUBBELE_UITVOER` | 0: de enige geneste kandidaat ("gelijke termijnen", `CALCULATION_DIVISION`) had het model al afgewezen; inhoudelijk leidt zij het termijnbedrag af, dus ook geen dubbeling |
| Gat `dubbele_uitvoer` in het skelet | geen |
| Bestaande goedgekeurde elementen en hun `afleidt` | niet overschreven |

## Wat eruit volgt

- **Opgelost na deze meting:** een datumregel krijgt als uitvoer "tijdstip <toestand>" (`DATE_ASSIGNMENT` in `_VORM`),
  en een afleidingsregel zonder `afleidt` is het skeletgat `afleidt_ontbreekt` (`regelgaten.json`, `regelskelet.dubbel_gat`),
  zodat een lege uitvoer niet stil blijft.
- **Niet getoetst:** het verwerpen van een dubbeling in de keten. Daarvoor is een bepaling nodig waar het model twee
  geneste afleidingsregels met dezelfde uitvoer aanvaardt.
- **Spreiding:** het model wees "gelijke termijnen" af, terwijl de jurist die passage op 8 dec bewust als afleidingsregel
  (termijnbedrag) markeerde.
