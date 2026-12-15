# Plan: van markeringen naar begrippen (activiteit 3a), fundamenteel

Status: **besloten** (V1–V5 akkoord, 10 dec 2026), bundel 1 op acceptatie (#2263), bundel 2 gebouwd · 10 dec 2026. Bouwt voort op `plan-begrip-per-formulering.md` (B1–B3 gebouwd, B4–B8 open) en
vervangt daarvan fase 2 en 3. Broncodes (M01 boek, M02 handleiding, M03 leidraad, M04 rijksspecificatie) zoals in
`.claude/skills/wetsanalyse/references/bronnen.md`. Het boek en de readers staan alleen lokaal; hieronder in eigen woorden.

## 0. Aanleiding en meting

In werkgebied *Termijnen* (acceptatie, 9 dec 2026) staan 250 beoordeelde elementen:

- 34 gekoppeld aan een geaccordeerd begrip, 6 voorwaarde bij haar drager, **210 te verwerken**;
- 21 begrippen, alle met de hand gemaakt rond de afleidingsregels; **geen enkel begrip voor een rechtssubject,
  rechtsobject of rechtsfeit**; er is in dit werkgebied **nooit een begrippenrun gedraaid**;
- 127 elementen "zonder samenhang".

De 210 te verwerken elementen zijn minder werk dan het lijkt:

| Klasse | Te verwerken | Unieke termen |
|---|---|---|
| Tijdsaanduiding | 55 | 24 |
| Rechtsobject | 54 | 33 |
| Operator | 28 | 11 |
| Rechtssubject | 25 | 12 |
| Variabele en variabelewaarde | 20 | 16 |
| Voorwaarde | 12 | 11 |
| Rechtsbetrekking + Rechtsfeit | 13 | 13 (hele zinnen) |
| Overig | 3 | 3 |

- 210 elementen zijn 120 unieke termen; na het samenvoegen van varianten (lidwoord, meervoud, "die belastingschuldige")
  blijven er naar schatting **50–60 begripskandidaten**;
- ongeveer **24 elementen** horen bij een begrip dat al bestaat (zelfde term: "dagtekening van het aanslagbiljet" 4×,
  "jaar" 4×, "betalingstermijn …" 5×);
- ongeveer **80 elementen** horen geen eigen begrip te krijgen: 28 operatoren (generiek begrip), kale duren en waarden
  ("maand" 8×, "zes weken" 4×, "telkens een maand later"), voorwaarden zonder relatie naar hun drager.

**Conclusie.** Het probleem is niet de omvang maar drie dingen: de eenheid van werk is het element in plaats van het
begrip, niet elke markering heeft een plek om te landen, en Lex doet de eerste ronde niet.

## 1. Wat de theorie vraagt

1. **Een begrip is een betekenis, geen markering.** Eén begrip draagt elke formulering met dezelfde betekenis
   (lidwoord, meervoud, vervoeging, synoniem). Bij dezelfde term met een andere betekenis (homoniem) komen er juist
   meer begrippen (M01 h.3 stap 3a, h.6: "bijdrage-inkomen" valt in tien begrippen uiteen; M02 §3.5.2a). De verhouding
   is veel-op-één voor subjecten en objecten, en vaak één-op-één of splitsend voor variabelen.
2. **Elke geclassificeerde formulering landt ergens**, indien van toepassing bij de klasse (M02 §3.5; M01 h.3):
   - een begrip: nieuw, of hergebruik van een bestaand begrip;
   - een voorwaarde: een omschrijving "indien …" bij de regel of rechtsbetrekking die ze draagt, geen begrip (M01 h.6);
   - een brondefinitie: de wettelijke definitie van een begrip, geen eigen begrip (M01 h.4 punt 16; M04 H2);
   - een operator: een generiek, herbruikbaar begrip ("min", "plus", "en") (M01 h.3 stap 3b; M02 §3.5.2b);
   - een vaste waarde ("nihil"): niets (M01 h.6).
3. **De werkeenheid is de begrippentabel.** De leidraad (M03, werkblad *begrippen*) werkt met één rij per uniek begrip:
   klasse, de markeringen die ertoe leidden, omschrijving, toelichting en interpretatie. Daarnaast een tabel met
   voorbeelden en een met eigenschappen per begrip. Dat is het overzicht dat de werkplek nu mist.
4. **Volgorde.** Eerst de basisformuleringen die het hele werkgebied dragen (de rechtssubjecten en rechtsobjecten:
   de "sokkel", M03), dan de rechtsbetrekkingen, dan variabelen, tijd en parameters, dan de regels (M01 h.6; M02 §3.5).
   Bij elke formulering eerst kijken of er al een begrip is (M01 h.6–7).
5. **Eigenschappen.** Een variabele is een kenmerk van een subject, object, rechtsfeit of rechtsbetrekking (M04 H2;
   M02 controle "bij elke variabele: eigenschap van"). Een rechtsbetrekking heeft rechtkant, plichtkant en voorwerp als
   begrippen (M01 h.6 §6.3.4). Een parameterwaarde hoort bij een parameter (M01 h.6).
6. **Wat mens en wat machine doet.** Groeperen, hergebruiken en relateren volgen uit regels. Of iets een homoniem of
   synoniem is, een begrip verfijnen en de omschrijving opstellen vragen interpretatie en overleg (M01 h.3; M02
   §3.5.2a). De readers geven toetsen, geen algoritme.

Interpretatie van het plan, niet expliciet in de bron: een **variabelewaarde** en een **kale duur of waarde** ("zes
weken", "maand", "positief bedrag") krijgen geen eigen begrip, maar landen als *waarde* bij de variabele, parameter of
tijdsaanduiding waar ze bij horen. De bron werkt geen eigen begrip voor een variabelewaarde uit en noemt de waarden bij
de variabele (M01 h.4, h.6). Zie besluit V1.

## 2. Wat er nu mis is

- **De eenheid is het element.** De inventaris toont 250 rijen per bronselectie. Filteren op stand (te verwerken,
  voorstel) kan niet; selecteren gaat per vinkje; "gekoppeld" vraagt een geaccordeerd begrip, dus het werk blijft
  onzichtbaar tot de definitie af is.
- **Er is geen landing voor ±80 elementen.** Operatoren, waarden en duren hebben geen plek behalve een nieuw begrip of
  "buiten behandeling". Beide zijn methodisch fout, dus blijven ze staan.
- **De keten slaat te veel over** (`begrippen_pipeline`): alleen groepen van minstens twee (`groeperen.py`), operatoren
  en parameters uitgesloten (`geen_begrip.yaml`), zinsvormen niet gegroepeerd, geen "koppel aan bestaand begrip" voor
  een losse formulering. Dat is B4–B7 uit het vorige plan, nooit gebouwd.
- **Lex begint niet.** De werkgebiedpagina start Lex terecht niet (artefactmodel), maar ook het gesprek biedt na het
  annoteren de begrippenronde niet aan.
- **De maat meet het verkeerde.** De bestaande metingen (v1, heldout-v1/v2) meten paren "zelfde betekenis", niet welk
  aandeel van de elementen goed landt.

## 3. Het doel

**Na één begrippenronde van Lex heeft elk element een landingsvoorstel, en neemt de jurist ten minste 80 % ervan
ongewijzigd over.** Gemeten per klasse op Termijnen (ontwikkelset) en blind op een tweede werkgebied.

Een landing is één van:

| Landing | Voor | Telt als verwerkt |
|---|---|---|
| nieuw begrip | eerste formulering met deze betekenis | ja, zodra de jurist de groep aanneemt |
| hergebruik | formulering met de betekenis van een bestaand begrip | ja |
| generiek operatorbegrip | Operator | ja |
| waarde bij … | variabelewaarde, parameterwaarde als getal, kale duur | ja |
| omschrijving bij drager | Voorwaarde | ja, als de relatie naar de drager er is |
| definitie van … | Brondefinitie | ja |
| buiten behandeling | bewust niet, met reden | ja |

Twee maten, los van elkaar (besluit V2):

1. **Landing**: heeft elk element een plek? Dit is de werkvoorraad van 3a.
2. **Begrip af**: heeft elk begrip naam, definitie met herkomst, toelichting en voorbeeld, en is het geaccordeerd?
   Dit is de kwaliteit van de begrippen, per begrip en niet per element.

## 4. De stappen

Eerst de maat en het overzicht, daarna wat Lex voorstelt. Elke stap is generiek; Termijnen is ontwikkelset.

### S0 · Nulmeting (geen code)

- Draai de bestaande begrippenrun op Termijnen via het gesprek (één run, licht regime) en tel per klasse: aantal
  voorstellen, aantal elementen in een voorstel, en de twijfelvragen.
- Leg het jurist-oordeel vast op een steekproef: ongewijzigd, aangepast, fout.
- Leg vast in `docs/architectuur/metingen/` als nulmeting van dit plan.

### S1 · Landingen in het model (api, contract, skill)

- Koppelrol `waarde` naast `duiding`, `definitie`, `afgeleid` en `context`: een element is een waarde van het begrip
  (variabele, parameter, tijdsaanduiding). Telt als verwerkt, draagt het begrip niet.
- `begripverwachting.json` krijgt per klasse de mogelijke landingen, niet één verwachting. Variabele en variabelewaarde:
  `begrip` of `waarde`; Tijdsaanduiding: `begrip` of `waarde`; Operator: `begrip` (generiek).
- `dekking()` telt landing en begrip-af apart (S1 vervangt "gekoppeld vraagt geaccordeerd" door twee kolommen), met een
  noemer "verwacht een landing" en een stand `voorstel` die ook een open groep zonder begrip omvat.
- `bij_drager` controleert ook dat de drager zelf geland is (was B2, niet gebouwd).
- Skill `references/begrippen.md`: de landingentabel met bronvindplaats en de interpretatiekeuze V1 als projectkeuze in
  `bronnen.md`.

### S2 · De begrippentabel (frontend)

De werkweergave voor 3a wordt de tabel uit de leidraad: **één rij per kandidaatbegrip of begrip**, niet per element.

- Rijen gegroepeerd in de volgorde van de methode: subjecten en objecten, rechtsbetrekkingen en rechtsfeiten,
  variabelen/tijd/parameters, regels; daaronder operatoren, waarden en voorwaarden als eigen, inklapbare blokken.
- Per rij: naam, klasse, aantal markeringen en bronnen, landing, de stand (voorstel / aangenomen / begrip af), en het
  aandachtsniveau 🟢🟡 van het voorstel. De markeringen klappen uit met hun tekst en vindplaats.
- Acties per rij: *Aannemen*, *Naam aanpassen*, *Splitsen* (homoniem), *Samenvoegen met …* (synoniem), *Koppelen aan
  bestaand begrip*, *Geen begrip* (met reden). Per blok: *Alle groene aannemen*, altijd met een bevestiging die zegt
  hoeveel rijen en markeringen.
- Filters op stand en klasse; de teller bovenaan is de landing ("188 van 210 geland"), niet een losse
  dekkingsbalk.
- De huidige elementenlijst blijft voor raadplegen (de markering zelf), niet als werkweergave.
- Past op het artefactmodel: lezen, bewerken en besluiten op de tabel; een nieuwe run gaat via het gesprek (*Vraag Lex*).

### Aansluiting op de volgende stap: het begrip uitwerken

De tabel is de ingang naar het uitwerken van elk begrip (definitie, uitleg, toelichting, voorbeelden, M03 werkbladen
*begrippen*, *voorbeelden* en *eigenschappen*). Daarom:

- Elke rij heeft een kolom **uitwerking**: welke velden er staan (definitie met herkomst, uitleg, voorbeeld, *kenmerk
  van*) en wat de accordeerpoort nog mist. Dat is maat 2, *begrip af*, en dezelfde poort als nu (`begrip_store`).
- *Uitwerken* op een rij opent de begripkaart naast de tabel, en *Vraag Lex* daar start het bestaande uitwerken
  (brondefinitie zoeken, scherpere definitie, voorbeelden) met de **dragende markeringen van de rij als grondslag**. Wat
  de landing oplevert (de passages, de brondefinitie als `definitie`-koppeling, *kenmerk van*, de waarden) is precies de
  invoer die het uitwerken nodig heeft; er gaat niets verloren tussen de twee stappen.
- Een *waarde*-koppeling (V1) levert bij het uitwerken het `waardebereik` en de voorbeelden van het begrip.
- In S5 loopt de ronde van Lex na de landing door naar het uitwerken, per blok in dezelfde volgorde: eerst de begrippen
  met een brondefinitie (letterlijk), dan die samengesteld kunnen worden uit al uitgewerkte begrippen, dan de rest.
- De tabel sorteert binnen een blok op "klaar om uit te werken": begrippen waarvan de begrippen in de definitie al af
  zijn eerst, zodat definities op elkaar voortbouwen (M01 h.3: gebruik eerder gedefinieerde begrippen).

### S3 · Elk element een landingsvoorstel, deterministisch (keten)

In de keten (`begrippen_pipeline`), zonder model:

1. **Groep van één** (B4): elke formulering die een begrip verwacht krijgt een voorstel, ook als ze één keer voorkomt.
2. **Hergebruik eerst**: naam (enkelvoud, zonder lidwoord) gelijk aan een bestaand begrip in het werkgebied of het
   generieke kader → voorstel *koppel aan …*. Groen bij dezelfde klasse en geen tegenbewijs.
3. **Homoniem-bewaking**: dezelfde kernterm als variabele of parameter in een ander artikel, met een beperking of een
   berekening in de bepaling → geel, niet samenvoegen (M01 h.6).
4. **Operatoren** (B5): via de uitdrukkingstabel naar het generieke operatorbegrip; het eerste werkgebied maakt het met
   zijn passage, de volgende koppelen.
5. **Waarden**: een variabelewaarde, een parameterwaarde die alleen een getal of bedrag is, en een kale duur landen als
   `waarde` bij het begrip in dezelfde bepaling dat via een ADR-011-relatie (`kenmerk`, `waarde van`) of de
   naastgelegen variabele erbij hoort. Zonder anker geel.
6. **Voorwaarden**: een voorwaarde met een ADR-011-relatie `voorwaarde` landt bij haar drager. Zonder relatie wordt een
   relatievoorstel gedaan (de relatievoorstellen uit de annotatieketen, nu een proefvlag).
7. **Brondefinitie**: koppelen als `definitie` aan het begrip van de gedefinieerde term in hetzelfde werkgebied.
8. **Beperkte termen** (B6): "belastingschuldige die …" → eigen begrip met relatievoorstel *soort van* naar het kale
   begrip.
9. **Kenmerk van**: een variabele krijgt een voorstel `kenmerk_van` naar het subject, object of rechtsfeit uit dezelfde
   bepaling (ADR-011-relatie `kenmerk`, anders het dichtstbijzijnde subject of object; geel).

### S4 · Modelstap waar het moet (begrippen-agent, strict, ADR-010)

- **Namen voor zinsvormen** (B7): rechtsbetrekking, rechtsfeit, delegatiebevoegdheid, parameterwaarde in tijdvak. De
  afleidingsregel ("bepalen <uitvoer>") blijft deterministisch uit het skelet. Toetsen in code: werkwoord vooraan bij
  rechtsfeit en regel, geen ontkenning, geen lidwoord vooraan.
- **Definitievoorstellen per blok**: eerst de brondefinitie (letterlijk), dan samengesteld uit andere begrippen, pas dan
  geformuleerd (voorkeur uit ADR-003). Altijd geel, met de fragmenten waarop ze rusten. Begrensd door het tokenbudget,
  in batches per blok van de tabel.
- **Twijfel homoniem/synoniem**: alleen als vraag aan de jurist, nooit zelf samenvoegen.

### S5 · Lex biedt de ronde aan (centrale agent, gesprek)

- Na de laatste annotatiebeoordeling in een werkgebied, of op "help me de begrippen te maken": Lex draait de ronde
  (S3 + S4), na een bevestiging, en opent de begrippentabel naast het gesprek.
- De ronde loopt per blok in de volgorde van de methode, zoals de bronselectie per deelvraag: een compact kaartje per
  blok, de tabel in het paneel, *Klaar* gaat verder. De stand staat bij de api, niet in het gesprek.

### S6 · Samenhang op het begrip (rest van B8)

Klasse (`klasse_keuze`, afgeleid uit de dragende markeringen), soort (`waardebereik`) en `kenmerk_van` staan er al
(plan-lessen-termijnen-bibliotheek V2). Wat ontbreekt:

- Rechtsbetrekking: rechtkant, plichtkant en voorwerp als relatie naar begrippen, voorgesteld uit de ADR-011-rollen van
  de gekoppelde markeringen (M01 h.6 §6.3.4).
- In de begrippentabel een kolom "eigenschap van" voor variabelen, zodat de controle uit M02 ("bij elke variabele:
  eigenschap van") in één oogopslag zichtbaar is.

### S7 · Meten

- Per stap één run op Termijnen (licht regime): per klasse het aandeel elementen met een landingsvoorstel, en het
  aandeel dat de jurist ongewijzigd overneemt. Doel 80 %.
- Daarna één blinde run op een tweede werkgebied, met de bestaande held-out-sets als controle dat er niet verkeerd wordt
  samengevoegd.

## 5. Volgorde en bundels

- **Bundel 1**: S0 + S1 + S2. De maat en het overzicht; Lex verandert niet. Handmatig werken wordt hiermee al haalbaar.
- **Bundel 2**: S3 (stappen 1–5), meten. Gebouwd 10 dec 2026, met twee afwijkingen: een waarde zonder anker in
  dezelfde bepaling krijgt geen voorstel (liever geen dan een verkeerd anker), en een operatorbegrip wordt niet bij het
  akkoord generiek: dat blijft een handeling van de jurist (ADR-006), daarna koppelen volgende werkgebieden via hergebruik.
- **Tussen bundel 2 en 3** (15 dec 2026, uit de meting na bundel 2): een groep van één met een naam uit losse stukken
  of van een zinsvorm is geel in plaats van groen (`landing.naam_twijfel`).
- **Bundel 3**: S3 (stappen 6–9) + S4, meten.
- **Bundel 4**: S5 + S6.

## 6. Besluiten (akkoord 10 dec 2026)

- **V1**: een variabelewaarde en een kale duur of waarde krijgen geen eigen begrip maar landen als *waarde* bij een
  begrip. De bron zegt dit niet letterlijk; het boek werkt zulke begrippen niet uit.
- **V2**: twee maten, landing en begrip af, in plaats van "gekoppeld aan een geaccordeerd begrip".
- **V3**: de begrippentabel wordt de werkweergave van 3a; de elementenlijst wordt raadplegen.
- **V4**: rechtkant, plichtkant en voorwerp als relaties op het begrip van een rechtsbetrekking (rest van B8).
- **V5**: *Alle groene aannemen* per blok, met een bevestiging. De jurist blijft beslissen, maar niet per element.

## 7. Wat ik bewust niet doe

- Geen begrip voor een voorwaarde; geen automatische samenvoeging van synoniemen of homoniemen.
- Geen automatische uitsluiting op klasse: "geen begrip" blijft een besluit van de jurist.
- Geen wijziging aan de annotatieketen; een losse markering wordt gesignaleerd, niet verwijderd.
- Geen zoekvenster op de tabel: een nieuwe run of een bepaling erbij gaat via het gesprek.
