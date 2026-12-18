# Regels-agent op de set *termijnen* (zonder model)

## Inventaris (recall per soort drager)

- afleidingsregel: recall 1.00, precisie 1.00
- rechtsbetrekking: recall 1.00, precisie 0.50
- tijdsaanduiding: recall –, precisie –

## Opstellen (per veld)

- soort: recall 1.00, precisie 0.86
- uitvoer: recall 1.00, precisie 0.86
- invoer: recall 0.33, precisie 0.29
- gevallen: recall 1.00, precisie 0.86
- grondslag: recall 1.00, precisie 0.86
  - aantal termijnen · invoer: verwacht ('jaar', 'dagtekening van het aanslagbiljet', 'bedrag van de belastingaanslag'), gegeven ('dagtekening van het aanslagbiljet', 'jaar')
  - vervaldag · invoer: verwacht ('dagtekening van het aanslagbiljet', 'aantal termijnen', 'wettelijke betalingstermijn', 'betalingstermijn', 'jaar'), gegeven ('dagtekening van het aanslagbiljet', 'wettelijke betalingstermijn', 'jaar', 'betalingstermijn', 'laatste dag van de kalendermaand')
  - termijnbedrag · invoer: verwacht ('bedrag van de belastingaanslag', 'aantal termijnen'), gegeven ('dagtekening van het aanslagbiljet',)
  - tijdstip van verrekening · invoer: verwacht ('vervaldag', 'dagtekening van het aanslagbiljet'), gegeven ('dagtekening van het aanslagbiljet',)
- als één regel gemeten (zelfde uitvoer): vervaldag, vervaldag, vervaldag

## Voorstellen (ADR-021 §7)

- kaartjes: 7; uitvoer recall 1.00, precisie 0.86; soort recall 1.00
- invoerbegrippen in het concept: recall 0.43, precisie 1.00
- invoerbegrippen in het kaartje: recall 0.64, precisie 0.82
  - aantal termijnen: soort rekenregel, invoer 2/2 van 3, voorwaarden 0, ontbreekt 8
  - vervaldag: soort rekenregel, invoer 3/4 van 5, voorwaarden 0, ontbreekt 12
  - termijnbedrag: soort rekenregel, invoer 0/0 van 2, voorwaarden 0, ontbreekt 3
  - wijze van uitbetaling: soort beslisregel, invoer 0/2 van 2, voorwaarden 0, ontbreekt 1
  - tijdstip van verrekening: soort rekenregel, invoer 1/1 van 2, voorwaarden 0, ontbreekt 5
  - bevoegdheid tot verrekening vóór het verstrijken van de betalingstermijn: soort beslisregel, invoer 0/0 van 0, voorwaarden 0, ontbreekt 1

## Volledigheidstoets

- recall 1.00, precisie 1.00

## Uitsluiting

- paren: recall 0.33
- kringen: recall –

## Goed genoeg (§7.4)

- inventaris: ja
- opstellen: nee
- volledigheidstoets: ja
