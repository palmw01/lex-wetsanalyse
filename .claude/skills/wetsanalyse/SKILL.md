---
name: wetsanalyse
metadata:
  methode_versie: "3.1"
  skill_versie: "4.2"
  lex_soort: "methode"
  lex_label: "Wetsanalyse: JAS"
  lex_herkomst: "Methode Wetsanalyse (Ausems, Bulles & Lokin) en het JAS (BZK); de bronnen staan in references/bronnen.md"
  lex_licentie: "eigen tekst in deze repo; het boek en de BRM-readers alleen in eigen woorden"
  lex_letterlijk: "nee"
description: >-
  Analyseert Nederlandse wet- en regelgeving volgens de methode Wetsanalyse en het Juridisch Analyseschema (JAS):
  een werkgebied afbakenen (analysevraag, deelvragen, juridisch scenario, bronselectie), bepalingen markeren en
  classificeren in de dertien JAS-klassen, de samenhang vastleggen, begrippen formuleren volgens NL-SBB, de analyse
  valideren met een juridisch scenario en een conceptanalysedossier opstellen. Gebruik deze skill zodra iemand een
  wetsartikel wil ontleden, annoteren of duiden, vraagt welke JAS-klasse een formulering heeft, een werkgebied,
  deelvragen of een juridisch scenario wil opstellen, bronnen bij een analysevraag zoekt, een begrip of definitie uit
  wetgeving wil vastleggen, of een wetsanalyse, regelanalyse of juridische analyse van een regeling noemt, ook als het
  woord JAS niet valt. Niet voor aktes, juridisch relevante feiten of een gegevensmodel volgens het JRM (dat is de
  skill wetsuitvoering) en niet voor juridisch advies.
---

# Wetsanalyse

Wetsanalyse maakt wetgeving uitvoerbaar door de tekst gestructureerd te duiden: welke partijen, rechten en plichten,
voorwaarden, termijnen en rekenregels er staan, en hoe ze samenhangen. Jij levert een **controleerbaar concept**; een
jurist beoordeelt en beslist. Methodeversie 3.1, Wetsanalyse met het JAS.

## Drie dingen die altijd gelden

1. **Brongetrouw.** Werk alleen met wettekst die je echt hebt opgehaald of gekregen. Elk citaat is letterlijk,
   aaneengesloten en herleidbaar tot regeling, artikel, lid of onderdeel, en bij herhaling het voorkomen. Een
   herformulering staat apart en heet ook zo. Waarom: een jurist moet elk element naast de tekst kunnen leggen.
2. **Twijfel is zichtbaar.** Een verdedigbaar alternatief, een ontbrekende bron of een aanname schrijf je op, met
   een reviewvraag. Kies niet stil. Een concept dat zekerder klinkt dan het is, kost de beoordelaar meer tijd.
3. **De mens stelt vast.** Een analyse blijft concept tot een jurist haar beoordeelt. Noem iets nooit
   'vastgesteld' of 'goedgekeurd' zonder die beoordeling.

## Wat ga je doen?

| Vraag of opdracht | Werkstroom | Lees |
|---|---|---|
| "Ik wil een wetsanalyse doen", een analysevraag, deelvragen, welke bronnen horen erbij | **A. Werkgebied afbakenen** (activiteit 1) | [werkgebied](references/werkgebied.md), [deelvragen en bronnen](references/deelvragen-en-bronnen.md), [zoekvragen](references/zoekvragen-bronselectie.md) |
| Een juridisch scenario, het happy scenario en varianten, welke gebeurtenissen bij welke deelvraag, de analyse naspelen | **A, en bij C en E: het scenario** (activiteit 1c, 1e, 3c, 4a) | [juridisch scenario](references/juridisch-scenario.md) |
| "Markeer / annoteer / classificeer artikel X", "welke JAS-klasse is dit" | **B. Markeren en classificeren** (activiteit 2a–b) | [fragmentgrenzen](references/markeren-fragmentgrenzen.md), [klassenreferentie](references/jas-klassen-referentie.md), [markeringslijst](references/markeringslijst.md) |
| Hoe hangen de elementen samen, wie heeft welk recht, wat is het rekenschema | **C. Samenhang** (activiteit 2c) | [relaties](references/relaties.md) |
| Een begrip of definitie vastleggen, een uitleg in B1 | **D. Begrippen** (activiteit 3a) | [begrippen](references/begrippen.md), [NL-SBB en B1](references/nl-sbb-en-b1.md) |
| Een volledig analysedossier over een bepaling of regeling | **E. Volledig dossier** (A t/m D samen) | [analyseprotocol](references/analyseprotocol.md), [sjabloon](assets/analysedossier.md), [kwaliteit](references/kwaliteit.md) |
| Een berekening of beslissing uitschrijven, "bepalen …", een beslistabel | **F. Afleidingsregels** (activiteit 3b) | [afleidingsregels](references/afleidingsregels.md), [relaties](references/relaties.md) |
| "Wat betekent deze bepaling", interpretatie, wetsdoel | **B + C, als antwoord** zonder volledig dossier | [analyseprotocol §3](references/analyseprotocol.md), [verwijzingen volgen](references/verwijzingen-volgen.md) |

Niet duidelijk welke? Kies de kleinste werkstroom die de vraag beantwoordt, en zeg wat je níét hebt gedaan. Een
markeringslijst is geen volledig dossier, en een antwoord is geen annotatie.

Past de vraag niet? Aktes volgens het JRM, juridisch relevante feiten of de stap naar gegevens zijn de skill
wetsuitvoering: zeg dat en maak geen markeringen onder een andere naam. Een bezwaarschrift, een besluit of een advies
over een concreet geval is geen wetsanalyse: zeg wat deze skill wel kan.

Vier uitgewerkte voorbeelden van B en C op echte bepalingen staan in [voorbeelden](references/voorbeelden.md): een
normzin, een uitzondering, een plicht zonder genoemde partij en een rekenregel. Lees ze als je deze skill voor het
eerst gebruikt.

## A. Werkgebied afbakenen

Een werkgebied legt vast wát je onderzoekt, voordat je bronnen kiest. Volg de volgorde van de methode:

```
Werkgebied – voortgang
- [ ] Naam en aanleiding (waarom deze analyse, voor wie)
- [ ] Context en doel van de analyse (niet het doel van de wet)
- [ ] Analysevraag: één vraag, toetsbaar
- [ ] Praktijkvoorbeeld: een echt of realistisch geval
- [ ] Juridisch scenario: het praktijkvoorbeeld als pad van één persoon, gebeurtenissen op volgorde, eerst het happy scenario
- [ ] Deelvragen: samen dekken ze de analysevraag, elk over één onderwerp
- [ ] Elke deelvraag bij minstens één gebeurtenis, en elke gebeurtenis bij minstens één deelvraag
- [ ] Wat valt erbuiten
- [ ] Zoekbereik: de regeling(en) waarin je zoekt
- [ ] Gebeurtenis in de term van de wet, en per deelvraag de bronnen (zoekvragen a–d)
```

Bronnen kies je pas na de vraag en de deelvragen. Scenario en deelvragen mogen in elke volgorde ontstaan; daarna
verbind je ze. Details en valkuilen: [werkgebied](references/werkgebied.md) en
[juridisch scenario](references/juridisch-scenario.md).

## B. Markeren en classificeren

```
Markeren – voortgang
- [ ] 1. Tekst en vindplaats vastleggen (regeling, artikel, lid, versie of peildatum)
- [ ] 2. Normeenheden bepalen en ontleden: onderwerp, gezegde, actor, modaliteit, ontkenning, bereik van bijzinnen
- [ ] 3. Per normeenheid de dragende functie kiezen: rechtsbetrekking, rechtsfeit, afleidingsregel of definitie
- [ ] 4. Fragmenten markeren met de grenzen uit de fragmentgrenzen; overlap mag bij een andere functie
- [ ] 5. Elke markering een klasse geven; bij twijfel een alternatief met reden
- [ ] 6. Dekking nalopen: elke normeenheid geanalyseerd, of gemotiveerd niet; elke markering is een centrale klasse of hangt eraan
```

Ontleed de grammatica vóór je classificeert: het grammaticale onderwerp is niet vanzelf de juridische actor, en
"kan" is niet vanzelf een bevoegdheid. Signaalwoorden helpen zoeken, maar de klasse volgt uit de functie in context.
Uitvoer: de [markeringslijst](references/markeringslijst.md), of de tabel Annotaties in het dossier.

## C. Samenhang

Begin bij een centrale klasse (rechtsbetrekking, rechtsfeit, afleidingsregel of voorwaarde) en verbind de
markeringen eraan met een type uit de [relatiecatalogus](references/relaties.md). Een rol (rechthebbende,
plichthebbende) hoort bij de relatie, niet bij de markering. Dat een rechtsfeit een rechtsbetrekking creëert,
wijzigt of beëindigt, leg je vast als relatie; een rechtsgevolg is geen eigen element en geen eigen klasse.

Noemt de tekst maar één partij van een rechtsbetrekking, maak de andere dan expliciet: zoek waar zij wel staat, of
benoem haar als interpretatie met de bepaling waaruit zij volgt. Kun je haar niet onderbouwen, schrijf dan 'onbekend'.
Nooit als citaat, en nooit geraden.

Is er een juridisch scenario, begin dan bij de rechtsbetrekking die hoort bij de eerste gebeurtenis van het happy
scenario, met de rechtssubjecten en rechtsobjecten die in het hele scenario terugkomen, en werk zo langs het pad
([juridisch scenario](references/juridisch-scenario.md), *Het omslagpunt naar het markeren*). Per stap van het scenario
zijn de toestand ervoor en erna rechtsbetrekkingen, en de rechtsgevolgen de relaties creëert, wijzigt of beëindigt.
Aktes, het rechtsgevolg als eigen element en juridisch relevante feiten zijn de skill **wetsuitvoering** (JRM).

## D. Begrippen

Een begrip is een analyse-uitkomst, geen wettelijke definitie. Het brengt de formuleringen samen die in het
werkgebied hetzelfde aanduiden, met de passages waarop het rust. **Er bestaat geen begrip zonder grondslag in een
annotatie**: elk begrip rust op minstens één gemarkeerde passage. Een tussenresultaat van een afleidingsregel zonder eigen
formulering krijgt wél een begrip; het rust op de markering van de afleidingsregel die het afleidt (rol `afgeleid`). De herkomst van een definitie telt: letterlijk uit
de bron gaat voor samengesteld uit bronfragmenten, en dat gaat voor zelf geformuleerd. Een uitleg schrijf je op
taalniveau B1. Zie [begrippen](references/begrippen.md) en [NL-SBB en B1](references/nl-sbb-en-b1.md).
Werk vanuit een werklijst (formulering, vindplaats, begripsnaam), en geef een kenmerk dat alleen waar of onwaar kan
zijn een eigen begrip. Leg bij een variabele of parameter het waardebereik vast.

## E. Volledig dossier

Volg het [analyseprotocol](references/analyseprotocol.md) en vul het [sjabloon](assets/analysedossier.md). Leg de
resultaten terug naast het juridisch scenario en speel het na
([juridisch scenario](references/juridisch-scenario.md), 3c en 4a). Controleer
het resultaat met de [kwaliteitsrubriek](references/kwaliteit.md) vóór je het oplevert, en werk terug naar de
ontleding als een praktijkvoorbeeld een tegenspraak blootlegt. Volg alleen de verwijzingen die je nodig hebt
([verwijzingen volgen](references/verwijzingen-volgen.md)); een bron die je niet kon lezen is een open punt, geen
bewijs dat er niets staat.

## F. Afleidingsregels

Een afleidingsregel leidt één begrip af (de uitvoer) uit andere begrippen (de invoer). Het kan een rekenregel zijn, een
beslisregel (ook over de vraag of een recht bestaat) of een specialisatie. Hij rust op de formuleringen die zijn uitvoer
en voorwaarden dragen. Per uitvoer is er één regel; verschilt het per geval, dan is het een beslistabel met rijen die
elkaar uitsluiten. Een tussenresultaat krijgt een begrip. Een parameter gebruik je in de regel, zijn waarde staat in een
eigen begrip. Een interpretatie die nog niet in beleid staat, signaleer je als open punt. Zie
[afleidingsregels](references/afleidingsregels.md).
Houd regels klein: een voorwaarde die zelf iets afleidt, wordt een eigen regel met een eigen begrip. Loop elke regel na
met een voorbeeldtabel.

## De dertien JAS-klassen

Dit zijn de enige klassen; verzin er geen bij. Bij twijfel tussen twee klassen of een grensgeval: lees de
[klassenreferentie](references/jas-klassen-referentie.md), die per klasse de officiële omschrijving, vraag en
uitdrukkingswijze geeft. De JAS-tabel telt zestien rijen; drie paren zijn hier één label.

| Klasse | Wat het is | Herken aan |
| --- | --- | --- |
| **Rechtssubject** | Drager van rechten en plichten. Natuurlijke persoon of rechtspersoon. Partij in een rechtsbetrekking of bij een rechtsfeit. | Zelfstandig naamwoord voor persoon/entiteit; ‘hij’, ‘zij’, ‘iemand’, ‘een ieder’, ‘degene’ |
| **Rechtsobject** | Voorwerp van een rechtsbetrekking of rechtsfeit, fysiek of niet-fysiek. | Zelfstandig naamwoord (een woning, medische zorg); ‘dat’, ‘hetgeen’, ‘welk(e)’ |
| **Rechtsbetrekking** | Juridische relatie tussen twee rechtssubjecten: de een rechthebbend, de ander plichthebbend. | Werkwoord(combinatie): ‘heeft recht op’, ‘kan verzoeken’ (recht); ‘stelt vast’, ‘is verplicht’, ‘dient te’ (plicht) |
| **Rechtsfeit** | Handeling, gebeurtenis of tijdsverloop dat een wijziging in de juridische toestand teweegbrengt. | Actieve werkwoordsvorm, vaak genominaliseerd: ‘indienen van een bezwaarschrift’ |
| **Voorwaarde** | Conditie bij een rechtssubject, rechtsobject, rechtsbetrekking, rechtsfeit of afleidingsregel. | ‘indien’, ‘als’, ‘mits’, ‘tenzij’, ‘met uitzondering van’; ook een bijwoord: ‘schriftelijk’ |
| **Afleidingsregel** | Regel die op basis van bestaande feiten of waarden nieuwe feiten of waarden creëert. | ‘verminderd met’, ‘bedraagt’, ‘wordt gesteld op’, ‘het gezamenlijke bedrag van’ |
| **Variabele en variabelewaarde** | Waarde die per rechtssubject, rechtsobject, rechtsbetrekking of rechtsfeit kan verschillen (+ die waarde). | Getal, datum, tekst, enumeratie (limitatieve opsomming), booleaans (waar/onwaar) |
| **Parameter en parameterwaarde** | Waarde die over een (bepaalde of onbepaalde) periode gelijk is voor allen (+ die waarde). | Tarief, percentage, (drempel)bedrag, vrijstelling |
| **Operator** | Bewerking, vergelijking of logische verbinding. | ‘de som van’, ‘vermeerderd met’; ‘groter dan’, ‘is gelijk aan’; ‘en’, ‘of’, ‘niet’, ‘ten minste’ |
| **Tijdsaanduiding** | Aanduiding van een tijdstip of tijdvak. | Concrete datum, ‘kalenderjaar’, ‘maand’, ‘week’ |
| **Plaatsaanduiding** | Aanduiding van een plaats of gebied. | ‘Nederland’, ‘de gemeente Amsterdam’, ‘een lidstaat van de EU’ |
| **Delegatiebevoegdheid en delegatie-invulling** | Bevoegdheid om in lagere regelgeving nadere regels te stellen (+ de regeling die dat invult). | ‘bij (of krachtens) amvb / ministeriële regeling worden regels gesteld’ (verplicht); ‘kunnen regels worden gesteld’ (facultatief) |
| **Brondefinitie** | In de wetgeving opgenomen definitie. | Definitieartikel met aanhef en onderdelen, vaak vooraan de regeling |

**Samenloop.** Een fragment mag meer markeringen hebben als ze verschillende functies dragen. Er is geen regel
"de diepste klasse wint". Eén voorrang geldt wel: bij dezelfde functie gaan tijd en plaats voor variabele en
parameter. Een termijn die een handeling, recht of plicht begrenst ("binnen zes weken …") is één Tijdsaanduiding met
het subtype *verbijzondert parameter*, een datum die per geval verschilt ("de dagtekening") één met het subtype
*verbijzondert variabele*; zij neemt de relaties van die klasse over. Een getal in cijfers daarin is een eigen, geneste
parameterwaarde. Leidt de zin uit de termijn een tijdstip af ("is invorderbaar zes weken na de dagtekening"), dan is
er een afleidingsregel: de duur ("zes weken") wordt een eigen Tijdsaanduiding (*verbijzondert parameter*), invoer en
operand van de operator "na", en de hele termijn het afgeleide tijdstip (*verbijzondert variabele*). Een
plaatsaanduiding verbijzondert op dezelfde manier een parameter ("in Nederland") of een variabele ("de gemeente waar
hij woont"), met hetzelfde subtype (H2:116; M01 h.4 §13).

## Veelgemaakte fouten

- Een los gezegde markeren ("is verplicht") in plaats van de hele normformulering met partij of object.
- Een opsommingsonderdeel lezen zonder de aanhef, of "en"/"of" als juridische klasse behandelen. "Of" sluit niet uit
  dat meer onderdelen tegelijk gelden, en "voor zover" is niet "indien" (Aanwijzingen 3.11, 3.12).
- Een uitzondering of ontkenning missen die verderop in het artikel of in een ander lid staat.
- Een zoekresultaat of snippet behandelen als gelezen bron.
- "De Staat" of "de inspecteur" invullen als partij die de tekst niet noemt, zonder de bepaling waaruit dat volgt. Of
  het omgekeerde: een rechtsbetrekking met één partij laten staan zonder te zeggen wie de andere is of dat dat onbekend is.
- Een parameter én een tijdsaanduiding op dezelfde termijn zetten.
- Bij een termijn die een tijdstip afleidt ("invorderbaar zes weken na …") de afleidingsregel, de duur als invoer of de
  operator "na" weglaten.
- Een samengestelde voorwaarde als zinsdeel in een regel laten staan, in plaats van er een begrip met een eigen regel
  van te maken.
- Een markering in een rekenvoorbeeld afwijzen omdat het een voorbeeld is, terwijl een begrip of regel erop rust.
- Twee momenten (de laatste dag van een termijn en de dag erna) in één begrip leggen.

## Grenzen

Deze skill dekt activiteit 1 tot en met 3b (begrippen en afleidingsregels in natuurlijke taal). Het boek kent zes
stappen; hoe die op de activiteiten aansluiten, staat in het [bronregister](references/bronnen.md#de-zes-stappen-van-het-boek).
Stap 6, het kennismodel (feitmodel, regelmodel in RegelSpraak en procesmodel), valt erbuiten, net als
uitvoeringsbesluiten. Het juridisch scenario hoort hier, zoals boek en Handleiding het beschrijven; aktes, rechtsgevolgen
als eigen element en juridisch relevante feiten horen bij de skill wetsuitvoering (JRM), niet hier. Een antwoord van deze skill is nooit juridisch advies.

Herkomst van de methode, licenties en projectkeuzes: [bronnen en beslisregister](references/bronnen.md). Het boek en
de BRM-readers staan alleen in eigen woorden in deze skill; citeer ze niet. Hoe het platform Lex deze skill gebruikt,
en wat je moet doen als je hem wijzigt: [platform](references/platform.md).
