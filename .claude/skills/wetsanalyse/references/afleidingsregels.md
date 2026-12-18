# Afleidingsregels maken (deelactiviteit 3b)

Grondslag: [bronnen en beslisregister](bronnen.md), P22 en P24, met M01, M02, M03, M04, M07, M15 en M16. Het boek, de
handleiding en de BRM-readers (M01–M03) staan hier in eigen woorden. Het platform volgt ADR-021 (*afleidingsregels
terug naar de basis*, 18 dec 2026): een regel is gemaakt van termen, op de blauwdruk van een begrip. De lessen uit de
eerste volledige proef (Termijnen, 19 nov 2026) staan in `docs/architectuur/plan-lessen-e2e-termijnen.md` §0.

Een afleidingsregel leg je vast met begrippen. Hij komt dus na de begrippen (activiteit 3a) en rust op de markeringen
en relaties uit activiteit 2 (zie [relaties](relaties.md)). RegelSpraak, het feitmodel en het gegevensmodel vallen
buiten deze skill.

## Wat een afleidingsregel is

- Een afleidingsregel maakt een nieuwe waarde of een nieuw feit uit bestaande waarden of feiten (M04 H2
  *Afleidingsregel*). Er zijn drie soorten:
  - een **rekenregel** bepaalt een hoogte, een aantal, een duur of een datum;
  - een **beslisregel** bepaalt of iets zo is, met waar of onwaar als uitkomst, of welke waarde uit een opsomming
    geldt. Dat kan ook gaan over de vraag of een recht, plicht of bevoegdheid in een geval bestaat;
  - een **specialisatie** bepaalt of een rechtssubject of rechtsobject tot een bepaalde groep hoort.

  Lokin noemt dezelfde drie de kwalificatie-, reken- en classificatieregel (M16 §3.2.3.2). Ze zijn te herkennen aan het
  werkwoord dat een geval met een eigenschap verbindt: "is", "heeft", "is van toepassing" (kwalificeren), "verminderd
  met", "vermeerderd met", "het gezamenlijke bedrag van" (rekenen), "wordt aangemerkt als", "wordt geacht", "wordt
  gerekend tot" (classificeren; zie [fragmentgrenzen](markeren-fragmentgrenzen.md), *Gelijkstellingen en ficties*).
  Een "voor zover" in een rekenregel betekent "in de mate dat" (M07 Ar 3.11).
- Een regel heeft precies één **uitvoer**: het begrip dat hij afleidt. De begrippen waaruit hij afleidt, zijn de
  **invoer**. Je vult de invoer niet apart in: ze volgt uit de begrippen die in de regel staan. Ook de parameters en de
  keten van regels leidt het platform af uit de termen en de grondslag.
- Het boek maakt bij een afleidingsregel eerst een begrip dat zegt wat de regel doet, en schrijft dan de regel op met de
  begrippen die er al zijn (M01 h.3 stap 3b; M02 §3.5.2b). Dat begrip heet **"bepalen ‹uitvoer›"**: het werkwoord
  "bepalen", met de uitvoer erachter, zonder "van de" of "van het". Op het platform zijn regel en regelbegrip één
  object: de naam van het regelbegrip is de titel van de regel en wordt daar bewerkt.
- De **soort** volgt uit het waardebereik van de uitvoer. Het platform stelt haar voor: waar/onwaar of een opsomming
  geeft een beslisregel; een getal, bedrag, aantal, percentage, datum, tijdstip of duur een rekenregel; een
  rechtssubject of rechtsobject een specialisatie. De jurist mag een andere soort kiezen; past die niet bij de uitvoer,
  dan houdt de poort de regel tegen (`soort_regel_past_niet`).

## De zin van een regel

De handleiding geeft per soort een vaste zin (M02 §3.5.2b). Het platform maakt die zin uit de termen; niemand typt hem.

| Soort | Zin |
|---|---|
| rekenregel | De ‹uitvoer› [van een ‹onderwerp›] [in een ‹tijd›] **moet berekend worden als** ‹uitkomst› [indien …] |
| beslisregel | ‹onderwerp› **heeft** ‹uitvoer› [in een ‹tijd›] indien …; zonder onderwerp: De ‹uitvoer› **is** ‹uitkomst› indien … |
| specialisatie | Een ‹onderwerp› **is** ‹uitvoer› indien … |

- Het **onderwerp** (wie of wat de uitvoer heeft) en de **tijdsaanduiding** zijn bij elke soort optioneel. Een
  specialisatie noemt haar onderwerp wel altijd: zonder onderwerp is "Een … is …" niet af (`onderwerp_ontbreekt`).
- Eén voorwaarde staat in de zin. Meer voorwaarden staan als lijst onder "indien aan alle volgende voorwaarden is
  voldaan:" of "indien aan één van de volgende voorwaarden is voldaan:".
- Het **taalpatroon** ("moet berekend worden als", "is", "heeft", "indien aan alle volgende voorwaarden is voldaan") is
  geen begrip en geen term.
- Een regel kent geen herhaling ("voor elke … tot en met …"). Geldt hij voor elk element van een reeks, dan schrijf je
  hem voor één element (zie *Ontleden in kleine regels*).

## Termen: begrip, woord en waarde

Een regel bestaat uit **gevallen**. Een geval heeft een **uitkomst** en zo nodig **voorwaarden**, en beide zijn een reeks
termen. Er is geen vrije tekst in een regel. Een term is een van drie:

- een **begrip**: een bestaand begrip van het werkgebied, ook een operatorbegrip. Een regel noemt alleen begrippen die
  er al zijn. Mis je er een, maak het dan eerst bij de begrippen (activiteit 3a), met zijn grondslag en waardebereik;
- een **woord**: vaste taal uit het register in `operatoren.json` (zie *Woorden*), zoals een vergelijking of een
  rekenwoord. Een woord is geen begrip (M01 h.6) en staat vet in de regel;
- een **waarde**: een getal, een datum (JJJJ-MM-DD), een tijdstip (JJJJ-MM-DDTHH:MM), een duur met eenheid ("6 weken"),
  waar of onwaar, *onbekend*, of een waarde uit de opsomming van een begrip. Een vaste waarde als nihil is geen
  begrip; een waarde die de wetgever per periode vaststelt wel: dat is een parameter (zie *Operatoren, tijd en
  parameters*).

Een **ontkenning** zet je niet in een begrip of een woord, maar op de voorwaarde: *niet* (M01 h.6).

### Voorwaarden in hooguit twee lagen

De voorwaarden van een geval zijn een lijst met een verband: **alle** (aan alle volgende voorwaarden is voldaan) of
**één van** (aan één van de volgende voorwaarden is voldaan). Een deel van die lijst is een voorwaarde of een **groep**:
een tweede lijst met een eigen verband, zoals de handleiding laat zien bij een verzekerde die aan ten minste één van twee
eisen voldoet en daarnaast aan nog twee (M02 §3.5.2b). Dieper gaat het niet. Heb je een derde laag nodig, dan zit er
een begrip in dat nog geen naam heeft: maak het, met een eigen regel.

### Woorden

Grondslag: M01 h.6; M04 H2 *Operator*. Per woord het label in de regel, de soorten waardebereik die het verbindt en wat
eruit komt (`zelfde`: de soort van wat het verbindt; een datum plus een duur is een datum). De webapp toont alleen de
woorden die passen, en de api toetst ermee (`soort_past_niet`).

- `plus` (plus): getal, bedrag, aantal, percentage, duur of datum → dezelfde soort.
- `min` (min): getal, bedrag, aantal, percentage, duur of datum → dezelfde soort.
- `maal` (maal): getal, bedrag, aantal of percentage → dezelfde soort.
- `gedeeld_door` (gedeeld door): getal, bedrag, aantal of percentage → dezelfde soort.
- `gelijk_aan` (gelijk aan): elke soort → waar/onwaar.
- `ongelijk_aan` (ongelijk aan): elke soort → waar/onwaar.
- `groter_dan` (groter dan): getal, bedrag, aantal, percentage, datum, tijdstip of duur → waar/onwaar.
- `kleiner_dan` (kleiner dan): getal, bedrag, aantal, percentage, datum, tijdstip of duur → waar/onwaar.
- `ten_minste` (groter of gelijk aan): getal, bedrag, aantal, percentage, datum, tijdstip of duur → waar/onwaar.
- `ten_hoogste` (kleiner of gelijk aan): getal, bedrag, aantal, percentage, datum, tijdstip of duur → waar/onwaar.
- `eerder_dan` (eerder dan): datum of tijdstip → waar/onwaar.
- `later_dan` (later dan): datum of tijdstip → waar/onwaar.
- `na` (na): een duur na een datum → datum.

## Het waardebereik

Elk begrip dat in een regel een waarde draagt, heeft een **waardebereik** (zie [begrippen](begrippen.md)). Zonder
waardebereik is een regel niet te bouwen, en ook niet na te rekenen. De soorten zijn: waar/onwaar, datum, tijdstip,
bedrag, getal, aantal, percentage, duur, tekst en opsomming (een vaste lijst waarden).

- De booleaanse soort heet **waar/onwaar**, met de waarden WAAR en ONWAAR, niet ja/nee. Typt iemand ja, nee, true of
  false, dan neemt het platform dat aan en bewaart het WAAR of ONWAAR. Een opsomming van alleen ja en nee (of waar en
  onwaar) is een signaal: geef het begrip het waardebereik waar/onwaar (`opsomming_waar_onwaar`).
- Een **variabele** of **parameter** in de regel zonder waardebereik houdt de regel tegen (`waardebereik_ontbreekt`),
  net als de uitvoer, behalve bij een specialisatie: haar uitvoer is een groep, geen waarde.
- Een woord verbindt alleen soorten die passen, en een uitkomst heeft de soort van de uitvoer (`soort_past_niet`).
- Een vaste **waarde** in de regel moet in het bereik passen waarmee zij vergeleken wordt (`waarde_buiten_bereik`).
- Een waarde in een **voorbeeld** die niet in het bereik past, is alleen een signaal: het boek toetst bewust met invoer
  die niet kan (zie *Toetsen met een voorbeeldtabel*).

## Meer gevallen, één uitvoer

- Per afgeleid begrip is er één regel. Leidt de wet hetzelfde begrip in verschillende gevallen anders af (zoals in drie
  leden), dan krijgt die ene regel **meer gevallen**, als blokken onder elkaar, elk met zo nodig een label ("lid 2").
  Er is geen voorrang tussen de gevallen. Het platform rekent ze in de volgorde van de regel en neemt het eerste geval
  waarvan de voorwaarden gelden; schrijf de voorwaarden dus zo dat ze elkaar uitsluiten. Drie regels met drie
  regelbegrippen voor dezelfde uitvoer geven drie identiteiten voor één gegeven, en een volgende regel weet dan niet op
  welke hij rust (`zelfde_uitvoer`).
- Een formulering die twee waarden oplevert ("zoveel gelijke termijnen als …" levert het aantal én het bedrag per
  termijn), draagt twee regels. In activiteit 2 zijn dat twee markeringen als Afleidingsregel, elk op het kleinste stuk
  tekst dat de eigen afleiding draagt. Die markeringen mogen overlappen.
- **Een afleidingsregel-markering zegt wat zij afleidt** (`afleidt`: "aantal termijnen", "termijnbedrag"). Ligt een
  markering binnen een andere, dan moet zij iets anders afleiden; leidt zij hetzelfde af, dan is het één regel en houd je
  de markering die de hele afleiding draagt (het gat `dubbele_uitvoer`). Een stuk van een afleiding is zelf geen
  afleidingsregel.

### Wanneer geen geval geldt

Geldt in een situatie geen enkel geval, dan hangt de uitvoer af van de soort:

- heeft de uitvoer het waardebereik **waar/onwaar**, dan is zij **ONWAAR**. Zo werkt ook een beslisregel of
  specialisatie zonder uitkomst: geldt een geval, dan is de uitvoer WAAR, anders ONWAAR;
- bij elke **andere** uitvoer geeft de regel geen waarde: **geen geval van toepassing**. Moet er dan toch een waarde
  zijn (de hoofdregel, nihil), dan is dat een eigen geval in de regel, met de bepaling die het zegt.

Een voorwaarde met een onbekende waarde is zelf onbekend, tenzij de rest al beslist: bij *alle* maakt één onware
voorwaarde het geheel onwaar, bij *één van* maakt één ware voorwaarde het geheel waar. Is een geval onbekend, dan is de
uitvoer onbekend.

## Waarop een regel rust

- Elke regel en elk begrip moet via gemarkeerde formuleringen terug te voeren zijn op wetgeving of beleidsregels
  (M03, analyseresultaat 17). Een regel zonder grondslag in de tekst bestaat niet.
- De grondslag van een regel is, net als bij een begrip, de lijst **gekoppelde passages**: de markeringen die de regel
  dragen. De klasse van de markering zegt wat zij draagt; je geeft haar geen aparte rol. De jurist beoordeelt elke
  koppeling zoals bij een begrip. Een regel zonder passage wordt niet geaccordeerd.
- **Een regel rust op de formuleringen die zijn uitvoer en zijn voorwaarden dragen.**
  - Is de formulering in activiteit 2 als Afleidingsregel gemarkeerd, dan rust de regel op die markering.
  - Bij een beslisregel over een recht of bevoegdheid rust de regel op de formulering van dat recht (een
    Rechtsbetrekking) met haar voorwaarden. Je hoeft die formulering niet ook als Afleidingsregel te markeren. Voor elk
    geclassificeerd begrip maak je, waar dat aan de orde is, de regels die het afleiden (M03 hoofdactiviteit 3; het
    voorbeeld *bepalen recht op zorgtoeslag* in M02 §3.5.2b).
  - Een tijdstip dat een Tijdsaanduiding beschrijft ("zes weken na de dagtekening"), leidt een regel af. Bepaalt de zin
    daarmee wanneer een kenmerk of toestand intreedt ("is invorderbaar zes weken na …"), dan is die zin in activiteit 2
    als Afleidingsregel gemarkeerd en rust de regel daarop; anders rust hij op de Tijdsaanduiding.
- Een **contextbron** heb je niet geannoteerd. Daar kan dus geen regel op rusten. Draagt ze toch een regel die je nodig
  hebt, dan is dat een signaal: wordt zij een bron om te analyseren?

## Ontleden in kleine regels

Grondslag: M01 §2.2.2 en h.6; M02 §1.2; M15 (gevalideerd praktijkwerk); P23.

- **Een voorwaarde die zelf iets afleidt, wordt een eigen regel.** Staat er in een voorwaarde meer dan een vergelijking
  van een begrip met een waarde (zoals "een aanslag van soort X in belasting Y waarvan de dagtekening in het jaar zelf
  ligt"), dan maak je daar een begrip van met een eigen regel. De regel erboven noemt alleen nog dat begrip. Zo staat
  elke toets op één plek, en een tweede regel die dezelfde groep nodig heeft, herhaalt de voorwaarde niet.
- **Een indeling is een regel.** Of een rechtsobject tot een groep hoort (een specialisatie), leid je af uit zijn
  kenmerken. De kenmerken zelf zijn gewone variabelen, met de toegestane waarden als waardebereik (zie
  [begrippen](begrippen.md)).
- **Klein is de maat.** De meeste regels hebben één uitkomst en een of twee voorwaarden. Twee lagen voorwaarden is het
  meeste; een regel die meer vraagt, mist een begrip.
- **Een deel van een waarde is een eigen begrip** als een regel het nodig heeft: het jaar of de maand uit een datum, het
  volgnummer van een termijn. De regel die het afleidt, is één regel tekst.
- **Algemene hulpregels maak je één keer.** Een kalenderfeit (de laatste dag van een maand, een schrikkeljaar) heeft de
  uitvoering nodig, ook al regelt de wet het niet. Kijk eerst of het begrip en de regel al bestaan in het generieke
  kader; maak ze anders daar, en laat ze rusten op de formulering in de tekst die erom vraagt.
- **Een reeks schrijf je per element.** Geldt een regel voor elk element van een reeks (elke termijn van een aanslag),
  dan schrijf je hem voor één element, met het volgnummer als begrip. De uitkomst van het vorige element mag invoer zijn
  van het volgende (een restbedrag dat doorschuift); dat is een eigen begrip, met een eigen regel.
- **Het moment van toepassen is invoer.** Een regel die zegt of iets op een moment zo ís (invorderbaar, verstreken),
  heeft de datum van beoordeling als invoer. Noem die, ook al staat ze niet in de tekst.
- **Een vaste waarde is geen vrije tekst.** Vergelijkt een voorwaarde met een waarde uit een opsomming (een soort
  aanslag, een maand), dan is die waarde een term uit het waardebereik van het begrip.
- **Twee momenten zijn twee begrippen.** De laatste dag waarop iets kan (de vervaldag) en de eerste dag waarop iets
  anders mag (de dag erna) verschillen een dag. Geef ze elk een begrip, met een regel die het ene uit het andere afleidt.

## Tussenresultaten en wat de tekst open laat

- **Een tussenresultaat krijgt een begrip**, ook als de wet het niet met een eigen formulering noemt. De uitvoering moet
  elke stap kunnen uitvoeren, uitleggen en controleren, en het oude tussenresultaat blijft bewaard (M01 §2.2.2 en h.6;
  M02 §1.2). Het begrip rust op de markering van de afleidingsregel die het afleidt (koppelrol `afgeleid`, zie
  [begrippen](begrippen.md)). Daarna kijk je opnieuw in de tekst of er toch een formulering is die het aanduidt.
- **Een invoer die de tekst niet noemt**, zoek je eerst elders: een eindpunt mag in een andere bepaling liggen (zie
  [relaties](relaties.md)). Staat hij nergens, dan krijgt het element dat de regel nodig heeft een begrip. Je gebruikt
  het als impliciete invoer en signaleert de interpretatie als ontbrekend uitvoeringsbeleid (M01 h.7, stap 5).

## Operatoren, tijd en parameters

- Een **rekenoperator die in de wet staat** ("het gezamenlijke bedrag van", "verminderd met") krijgt een
  **operatorbegrip**, zoals *min* bij "verminderd met" (M01 h.3 stap 3b, h.6; M04 H2 *Operator*). Daarna hergebruik je
  het voor elke formulering met dezelfde betekenis, en in de regel staat dat begrip. Waar de wet geen eigen formulering
  heeft, of het gaat om een vergelijking ("groter dan", "ten minste"), gebruik je een woord.
- "En" en "of" tussen voorwaarden zijn het verband van de lijst (*alle*, *één van*); een ontkenning is *niet* op de
  voorwaarde. Daar maak je geen begrip of woord voor.
- Een **duur bij een tijdstip** ("zes weken na de dagtekening", "telkens een maand later") is een Tijdsaanduiding, geen
  operator: de tijdsaanduiding gaat als meest specifieke klasse voor (M04 H2 *Tijdsaanduiding*). Het woord dat de duur
  bij het startmoment telt ("na", "later") is de operator (M04 H2 *Operator*: een rekenkundige bewerking), met het
  startmoment en de duur als operanden. Het tijdstip dat zo ontstaat, krijgt een begrip; de duur krijgt een begrip als
  parameter (zoals de duur van een termijn in M01 h.7, Awb 2:10). In de regel staat dan "‹duur› **na** ‹startmoment›".
- Een **parameter** is de omschrijving van een waarde, de **parameterwaarde** de waarde in een periode (M04 H2). De
  parameterwaarde is een eigen formulering met een eigen begrip, gerelateerd aan de parameter. De regel gebruikt de
  parameter, niet de waarde. Wijzigt de wetgever de waarde, dan verandert alleen de parameterwaarde (M01 h.6). Zet een
  waarde dus niet in de definitie van het parameterbegrip.

## Toetsen met een voorbeeldtabel

Grondslag: M01 h.3 stap 4 (tabel 3.4); M02 §3.6; M15; P23. Zie ook het [analyseprotocol](analyseprotocol.md) §5.

Een regel is pas afgestemd als hij met voorbeelden is nagelopen. Het boek doet dat met een tabel bij de regel (tabel
3.4, bij de belastbare inkomsten uit eigen woning), en die vorm volgt het platform:

- elke **kolom** is één voorbeeld, genummerd;
- de bovenste **rijen** zijn de invoerbegrippen van de regel, elk met een waarde. Welke rijen er zijn, volgt uit de
  regel;
- dan de **uitvoer**, als voorspelling: wat de regel met deze invoer geeft;
- dan één oordeel: **is deze uitkomst juridisch juist?** Ja, nee, of nog open. Een jurist beantwoordt die vraag, niet
  wie het voorbeeld opstelde. Een toelichting zegt waarom, en bij *nee* wat de juiste uitkomst is.

Het boek kiest de waarden zo dat elke variatie langskomt, ook invoer die zich niet kan voordoen (een negatief bedrag
waar de wet daar niet van uitgaat). Krijgt zo'n voorbeeld de uitkomst die de regel geeft, en is die juridisch onjuist,
dan dekt de regel dat geval niet: er ontbreekt een voorwaarde, een geval of een begrip. Een voorbeeld op *nee* leidt dus
tot een aanpassing of een open punt, en houdt het accorderen tegen tot de regel of het voorbeeld is aangepast.

Neem ook voorbeelden met een **onbekende invoer** ("onbekend"). Zo zie je of de regels compleet zijn, en wat een regel
doet als hij een invoer mist (M01 h.3 stap 4a). Onbekend past in elk waardebereik. Het boek laat zien dat de juiste
uitkomst dan soms toch bekend is (zonder voordelen geen kosten die erop drukken) en soms onbekend moet blijven.

Kies de voorbeelden bij de regel: elk geval minstens één keer, een situatie waarin geen geval geldt (ONWAAR, of geen
geval van toepassing; zie *Wanneer geen geval geldt*), de precieze grens van elke vergelijking (de dag zelf, de dag
ervoor, de dag erna), en bij een datum de randen van de kalender (de laatste dag van een maand, 28 en 29 februari, de
jaarwisseling). Dit zijn voorbeelden om de regel te begrijpen en af te stemmen; het is geen testset die elk risico
dekt.

Een rekenvoorbeeld dat in de bron zelf staat (een beleidsregel die een termijn voorrekent), hoort als voorbeeld in deze
tabel. Wijkt de regel af van wat de bron voorrekent, dan klopt de regel niet of is er een interpretatie gekozen.

Is elk geval van een geaccordeerde regel gedekt door een voorbeeld dat juridisch juist is, dan is de regel
**gevalideerd** (M02 §3.6.2 b). Een voorbeeld dat beoordeeld is door wie het maakte, is een signaal.

## Narekenen met de operatoren

Grondslag: M01 h.6; M04 H2 *Operator* en *Tijdsaanduiding*; P22. De tabel staat in `operatoren.json` bovenin de skill.

Het platform rekent een voorbeeld na waar dat kan, en zegt waar het niet kan. Het **voorspelt** de uitvoer; het oordeel
over het voorbeeld blijft van de jurist. Een berekening die afwijkt van de uitvoer die iemand bij het voorbeeld
opschreef, is een signaal om naar te kijken, nooit een besluit.

Het rekent met de woorden (zie *Woorden*) en met de operatorbegrippen in de termen. Een operatorbegrip wordt herkend
als zijn naam of een alternatieve term precies een taalpatroon is. Maal en gedeeld door gaan voor plus, min en na; een
vergelijking staat hooguit één keer, tussen twee kanten. Bij een termijn zegt de soort welke operand de duur en welke
het tijdstip is. De operatoren met hun taalpatronen:

- `som`: twee bedragen, aantallen of percentages opgeteld ("vermeerderd met", "het gezamenlijke bedrag van").
- `verschil`: het eerste min het tweede ("verminderd met", "na aftrek van").
- `meer_dan`: waar als het eerste groter is dan het tweede ("meer bedraagt dan").
- `ten_minste`: waar als het eerste groter is of gelijk ("ten minste", "niet minder dan").
- `minder_dan`: waar als het eerste kleiner is dan het tweede ("minder bedraagt dan").
- `ten_hoogste`: waar als het eerste kleiner is of gelijk ("ten hoogste", "niet meer dan").
- `termijn_na`: het tijdstip een duur na een datum ("na", "later"); dagen, weken, maanden of jaren.

Wat het platform **niet** rekent, zegt het met een reden: een begrip zonder waardebereik of zonder waarde in het
voorbeeld, een waarde die niet in het waardebereik past, een duur zonder eenheid of in werkdagen, en een maand waarin de
dag niet bestaat (31 januari plus een maand). Het kort een termijn dan niet in op de laatste dag van de maand, en het
past geen verlenging toe (zoals bij een termijn die op een zaterdag eindigt): dat is een interpretatie, en die hoort in
een open punt.

## Accorderen

Een regel heeft één status, zoals een begrip: Te doen, Geaccordeerd, Gevalideerd, Afgewezen of Vervangen. De jurist
accordeert; de poort laat dat alleen toe als:

1. de naam, de uitvoer en elk begrip in de regel bestaan en geaccordeerd zijn;
2. elk geval af is: een uitkomst waar de soort er een vraagt (bij een uitvoer waar/onwaar mag zij leeg zijn: dan is ze
   WAAR als het geval geldt), en een specialisatie met een onderwerp;
3. het waardebereik klopt: de begrippen hebben er een, de soorten passen, een vaste waarde past erin, en de soort van
   de regel past bij de uitvoer (zie *Het waardebereik*);
4. de regel rust op minstens één passage die niet is afgewezen;
5. geen open punt meer blokkeert, ook niet een dat nog aan een vervangen voorganger hangt;
6. geen voorbeeld het oordeel *nee* heeft.

Al het andere is een signaal: de gaten hieronder, passages die nog open of niet meer actueel zijn, een voorbeeld dat
niet in het bereik past of afwijkt van de voorspelling, en wat aan het beleid of de wetgever is voorgelegd. Een
wijziging van een geaccordeerde regel zet hem terug op Te doen. Een andere betekenis wordt een nieuwe versie, die de
oude vervangt.

## Wie wat doet

**De AI stelt voor, de jurist beslist.** Een regel ontstaat langs twee routes, met hetzelfde resultaat:

- **Met de hand.** De jurist kiest bij *Regel maken* de uitvoer en de soort, met de markeringen die de regel dragen. Het
  platform maakt het regelbegrip en een regel met één leeg geval; de jurist vult de termen in en bewerkt elk blok ter
  plekke.
- **Via Lex.** Lex legt per uitvoer zonder regel een voorstel neer; *Regel maken* op dat voorstel is dezelfde
  handmatige stap, met zijn concept. Op een regel werkt Lex de blokken uit: de gevallen, de uitleg, de toelichting, een
  interpretatiebron en een voorbeeld. Elk voorstel neemt de jurist over (uitleg en toelichting ook aangepast) of wijst
  hij af; pas overnemen raakt de regel.

Lex schrijft zelf geen regel. Hij kiest termen uit de lijst die het platform meegeeft (de begrippen van het werkgebied
en de woorden); het platform bouwt de gevallen en maakt de zin. Bij een voorbeeld rekent het platform de voorspelling
zelf; wijkt die af van wat Lex verwacht, dan is het voorstel geel. Twijfel, aannames en interpretatiekeuzes maakt Lex
zichtbaar, als aandachtspunt of open punt; hij lost ze niet stil op.

## Wat open blijft

Leg elk open punt vast met:
- de soort: interpretatiekeuze, ontbrekend uitvoeringsbeleid, onderzoekspunt of gat in de annotatie;
- waar het aan hangt: een regel, een geval, een markering of een begrip;
- de lezingen met hun grondslag, de keuze en wie die maakte;
- wat nog getoetst moet worden (bijvoorbeeld "niet getoetst aan de memorie van toelichting").

Interpretaties die nog niet in uitvoeringsbeleid staan, signaleer je (M01 stap 5). Denk aan de afronding van een
bedrag, een vervaldag die op een dag valt die in de volgende maand niet bestaat, of het tijdvak waarin een drempel
geldt. Kies niet stil.

Zeg bij ontbrekend uitvoeringsbeleid welke vorm het nodig heeft, voor zover je dat kunt zien (M01 h.5 §5.5.3). Er zijn
twee soorten: een **beleidsregel** in de zin van de Awb (art. 1:3 lid 4), vastgesteld en bekendgemaakt door het
bestuursorgaan, en een **intern beleidsdocument** van de uitvoeringsorganisatie zonder die status. Een
**werkinstructie** gaat vooral over de bedrijfsvoering en is geen uitvoeringsbeleid, al zit er soms een inhoudelijke
keuze in. Een keuze die alleen in de documentatie of de code van een bestaand systeem staat, is nog geen vastgesteld
beleid: signaleer haar ook. De vorm kiest het beleid, niet jij.

Ook een interpretatiekeuze kun je signaleren. Je kiest dan een lezing, zodat de analyse verder kan, en zegt aan wie de
keuze gaat. Het **beleid** legt haar vast in een beleidsregel. De **wetgever** past de wet aan, bijvoorbeeld als twee
termen hetzelfde betekenen of één term twee dingen (M02 §3.5.2a en §3.7). Ontbrekend uitvoeringsbeleid gaat altijd naar
het beleid.

## Wat een regel mist

Toets elke regel op deze gaten. Een gat is een **signaal**, geen poort: het accorderen hangt er niet van af (wat wel een
poort is, staat bij *Accorderen*). De codes staan in `regelgaten.json`; het platform rekent ze uit en toont ze bij de
regel en in het skelet. Wat de termen al uitsluiten (een voorwaarde als vrije tekst, een uitkomst met een begrip dat
het platform niet als invoer ziet), meet het niet meer.

In het skelet van de Afleidingsregel-markering:
- `uitvoer_ontbreekt`: er is geen uitvoer.
- `meer_uitvoeren`: de formulering heeft meer uitvoeren; ze draagt dan meer regels.
- `invoer_ontbreekt`: er is geen invoer.
- `invoer_zonder_volgorde`: bij meer invoeren heeft een invoer geen volgorde.
- `rechtsobject_als_invoer`: de enige invoer is een rechtsobject, geen waarde.
- `voorwaarde_bij_andere_drager`: een voorwaarde in de bepaling hangt aan een andere markering, niet aan de regel.
- `afwijking_zonder_uitzondering`: "in afwijking van" zonder relatie `uitzondering_op`.
- `dubbele_uitvoer`: de afleidingsregel ligt binnen een andere die hetzelfde afleidt (`afleidt`); één regel per uitvoer.
- `afleidt_ontbreekt`: de afleidingsregel-markering zegt niet wat zij afleidt (`afleidt` is leeg).

Bij de regel:
- `regelbegrip_zonder_bepalen`: het regelbegrip heet niet "bepalen <uitvoer>".
- `regelbegrip_bepalen_van`: het regelbegrip heet "bepalen van de …" of "bepalen van het …"; de vorm is "bepalen
  <uitvoer>", zonder lidwoord en voorzetsel.
- `parameter_zonder_tijdvak`: een parameter heeft geen waarde met een tijdvak.
- `parameterwaarde_in_definitie`: de definitie van een parameter noemt een waarde.
- `rust_op_contextbron`: de regel rust op een bron met de rol context; misschien wordt het een bron om te analyseren.
- `operator_zonder_begrip`: een operatorformulering in een passage van de regel draagt geen operatorbegrip.
- `impliciete_invoer`: een invoer rust op geen formulering en geen regel leidt haar af; signaleer ontbrekend
  uitvoeringsbeleid.

In de keten van het werkgebied:
- `zelfde_uitvoer`: meer regels leiden hetzelfde begrip af; het is één regel met meer gevallen.
- `regelbegrip_meer_uitvoeren`: één regelbegrip hoort bij regels met verschillende uitvoeren.
