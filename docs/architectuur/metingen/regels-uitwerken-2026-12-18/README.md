# Meting Lex werkt een regel uit, per blok (ADR-021 PR 7b), 18 dec 2026

De lichte meting (ADR-010, P19: één run, de geraakte vorm) van *Lex werkt een regel uit* op acceptatie, na de bundel
PR 7+8 (#2374). Per actie: hoeveel voorstellen de api aannam, of de gevallen na overnemen door de poort komen, of de
voorspelling van de api klopt met de uitvoer die Lex bij een voorbeeld gaf, en wat het kostte.

## Opzet

- **Code:** `master` op `e8f4d60b` (#2374), op acceptatie. Model `claude-sonnet-4-6` (stap `regel_kaart`). Promptversies:
  gevallen `56ec5afe51fe`, uitleg `cd9e8035f141`, voorbeelden `3f1c574cb07c`, toelichting `0c2fba739cb6`; de
  leesronde `leesronde-1`.
- **Werkgebied:** Termijnen (Invorderingswet 1990, art. 9), proefdata. Het had geen regels. Eerst draaide
  `regels_voorstellen` (alleen code): 11 kaartjes, waarvan 3 met `kan_maken`. Die drie nam de jurist ongewijzigd
  over. Het zijn de drie regels van deze meting:
  - **A** *bepalen aantal termijnen*: rekenregel, drie gevallen (lid 5, 6, 7), uitkomst van lid 7 leeg;
  - **B** *bepalen termijnbedrag*: drie gevallen met een lege uitkomst;
  - **C** *bepalen invorderbaarheid van een belastingaanslag*: één geval met de operator *termijn na*.
- **Draaien:** via de acceptatie-MCP, één beurt tegelijk, in één gesprek, met de actie als klik (`lex_start` met
  `actie` en het onderwerp `regel`). De tokens zijn het verschil van `gebruikt` in `/api/account/verbruik` vóór en na
  de beurt, dus inclusief de boeking van de kaartruns. Het `meting`-event van de beurt toont 0, want de kaartruns
  boeken apart. De voorstellen, de `poort` en de `voorspelling` per voorstel komen uit
  `GET …/regels/{r}/kaart-voorstellen?status=alle`.
- **Wat niet:** de jurist nam na de run niets over. *Poort na overnemen* is daarom het veld `poort` dat de api bij een
  open voorstel `gevallen` rekent: hetzelfde oordeel als na *Overnemen*. Er is geen herhaling: de spreiding is niet
  gemeten.

## Uitkomst

| Actie | Regel | Duur | Tokens | Aangeboden → aangenomen | Poort / voorspelling |
|---|---|---|---|---|---|
| `regel_uitwerken` (alles) | A | 69 s | 13.256 | gevallen 1 → 1; uitleg 1 → 1; voorbeelden 3 → 2 | gevallen: `mag` nee (`begrip_niet_geaccordeerd`); voorbeelden: 1 van 2 klopt |
| `regel_uitwerken` (alles) | B | 42 s | 9.430 | gevallen 0: de code wees het hele voorstel af (*een waarde zonder waarde*); geen uitleg en geen voorbeelden | – |
| `regel_uitwerken` (alles) | C | 47 s | 11.923 | gevallen 1 → 1; uitleg 1 → 1; voorbeelden 3 → 0 (alle drie 422 `waarde_geen_invoer`) | gevallen: `mag` nee (`begrip_niet_geaccordeerd`, `waardebereik_ontbreekt`) |
| `regel_toelichting` | A | 38 s | 1.965 | 1 → 1 | – |
| `regel_interpretatie` (plan + leesronde) | A | 1 s + 136 s | 466.247 (twee subagents) | 2 → 2, maar beide zonder waarde (zie bevinding 5) | – |

Samen: **7 van de 12 voorstellen** die het model deed bij de vier modelacties, staan bij de regel (A 4 van 5, B 0 van 1,
C 2 van 5, toelichting 1 van 1). Van de vijf die wegvielen, gingen er vier verloren aan iets wat de code kan voorkomen:
de drie voorbeelden van C en het gevallenvoorstel van B. Het weggevallen voorbeeld van A viel op de eigen toets van Lex;
de melding noemt de reden per voorbeeld niet. **Gevallen door de poort: 0 van 2.** De
redenen liggen bij het werkgebied (begrippen niet geaccordeerd, geen waardebereik), niet bij de vorm van de gevallen.
**Voorspelling = uitvoer: 1 van 2.** Uitwerken kost 10–13k tokens per regel. De leesronde kost 35 tot 45 keer zoveel.

## Bevindingen

1. **Eén ongeldige term kostte de hele regel (B).** Het model gaf in één geval een term `waarde` zonder tekst.
   `valideer_regel` keurde daarop het hele voorstel af, en zonder gevallen volgden geen uitleg en geen voorbeelden.
   9.430 tokens leverden niets op. *In deze PR:* een ongeldig geval valt alleen zelf weg, met een aandachtspunt
   (`Geval n van Lex viel weg: …`). Pas als er geen geldig geval overblijft, is het voorstel ongeldig.
2. **Een operator kreeg een waarde in een voorbeeld (C).** De drie voorbeelden gaven een waarde aan *termijn na*.
   Dat is een operatorbegrip, en voor de api geen invoer (`regel_store.afgeleid`: operatoren apart). Lex bood het
   begrip toch aan, omdat `invoerbegrippen` alle begrippen uit de gevallen nam. *In deze PR:* `RegelInvoer.operatoren`
   volgt dezelfde regel als de api (`is_operator`: klasse Operator, of een naam uit de operatorentabel). De enum van
   de voorbeelden laat die begrippen weg.
3. **Een voorwaarde zonder begrip (C).** Het geval kreeg de voorwaarde "indien waar": één losse waarde, die niets toetst.
   *In deze PR:* een voorwaarde zonder begrip valt weg in `bouw_geval`.
4. **De uitvoer ontbrak volgens het model (A).** Het noemde als twijfel dat *aantal termijnen* (de uitvoer) niet in de
   begrippenlijst staat, en nam een ander begrip als *proxy*. De lijst laat de uitvoer bewust weg. *In deze PR:* de kop
   van de lijst zegt dat, en dat de uitkomst van een geval de waarde van de uitvoer is. De prompt van de gevallen
   verandert daarmee (snapshot en promptversie bijgewerkt). De andere vier prompts blijven byte-gelijk.
5. **De leesronde bij een regel legt vondsten vast die geen vondst zijn.** Beide subagents rondden af met
   `niet_gelukt`. Ze vonden in de wetsgeschiedenis en de rechtspraak niets over lid 5 tot en met 7. Toch kwamen twee
   voorstellen `interpretatie` bij de regel, met passages over herziening en rentevergoeding, en als duiding de zin
   "bevatten evenmin passages die … ingaan op de afleidingsregel". `vondsten` neemt elk gelezen en geciteerd stuk,
   ook als de subagent zelf zegt dat het er niet over gaat. Bij een open punt (`geen lezing`) is dat bruikbaar, bij
   een regel is het ruis voor de jurist. **Niet in deze PR:** dit raakt de leesronde van open punt, begrip en regel
   samen. Het is een vervolg.
6. **Gevallen zonder onderscheidende voorwaarden (A).** De drie gevallen van A hebben geen voorwaarden. Het model
   meldde zelf dat de passages het onderscheid tussen lid 5, 6 en 7 niet geven. De evaluator rekent dan het eerste
   geval, dus het voorbeeld voor lid 7 (uitvoer 12) voorspelt 0. De voorspelling deed wat ze moet doen: ze zette het
   verschil bij het voorbeeld (*Lex rekent 0; het voorbeeld voorspelt 12*). Geen codewijziging. Het is de vraag die de
   jurist bij deze regel moet beantwoorden.
7. **De uitleg van A haalde B1 niet** (zes zinnen, lijdende vorm). De B1-toets van de code meldde het als
   aandachtspunt. Dat werkt zoals bedoeld. De uitleg van C (vier zinnen) kwam er zonder punten door.
8. **Wat goed ging:** elk voorstel rustte op de juiste basis (`op_voorstel` bij uitleg en voorbeelden na een voorstel
   `gevallen`). Er waren geen 409's. De meldingen van de api (welke voorbeelden wegvielen en waarom) kwamen letterlijk
   in het gesprek. De toelichting van A wees zelf op het ontbrekende resultaat van lid 7. Lex nam niets zelf over.

## Wat volgt

- Bevinding 5 (de leesronde bij een regel of begrip zonder vondst) als eigen spoor.
- Een nameting van B en C na uitrol van deze PR, op dezelfde regels (nu verouderd, of opnieuw uit de kaartjes).
