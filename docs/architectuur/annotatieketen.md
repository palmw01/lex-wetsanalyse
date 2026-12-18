# Annotatieketen `hybrid_v1`

Soort: *specificatie* (zie [`../README.md`](../README.md)) · Stand: 12 oktober 2026 (baseline
29 september 2026) · JAS 1.0.10

Dit document beschrijft hoe de annotatieketen **nu** werkt: welke stap wat ontvangt, wat hij mag
beslissen, hoe je hem instelt en waar zijn grenzen liggen. Het moet met de code meebewegen. Het
**waarom** van de opzet staat in [ADR-001](adr-001-hybride-jas-pijplijn.md), de taalprovider in
[ADR-002](adr-002-taalprovider.md), het contract voor opslag en ankers in
[`annotatie-bronnodes.md`](annotatie-bronnodes.md) en de metingen in het
[meetlogboek](metingen/README.md). Het open werk staat in [`../PLAN.md`](../PLAN.md), spoor A.

Codepaden zijn relatief aan `tools/graph-qa/agent/`, tenzij anders vermeld.

**Grondregel.** Detectoren bepalen fragmentgrenzen en de ruimte van mogelijke klassen. Het model
kiest daarbinnen, of wijst af. Het model voegt nooit een span, klasse, partij of anker toe. Procesdekking,
stabiliteit en technische validiteit zeggen niets over juridische juistheid.

## Ketenkaart

```mermaid
flowchart TD
    A[Doel en canonieke bronboom] --> B[Snapshot, eigen bronsegmenten en hashes]
    B --> C{Hergebruik en menselijke afronding}
    C -->|bestaande dekking| D[Bestaande laag tonen]
    C -->|nog te analyseren nodes| E[Taalanalyse per eigen node, beschermde grenzen]
    E --> F[Detectoren: spans, mogelijke klassen, bewijs en bijdragen]
    F --> G[Fusie op bron en offsets, tijdkernrelatie, specificiteit, labels]
    G --> V[Rekenvoorbeeld: waarde en norm weg, kenmerk in een voorbeeld]
    V --> H{Deterministisch besluit: bewijssterkte uit de regeldefinities}
    H -->|geen regelbesluit| I[Classifier kiest uit de toegestane klassen of wijst af]
    X[Broncontext: ouderpassages als CONTEXT-blok] --> I
    H --> J[Voorstel en bronvalidatie]
    I --> J
    J --> K[Onzekerheid, afgewezen centrale norm, gerichte review, vaste resolver]
    X --> K
    K --> L[Tweede validatie, ontdubbeling tijdfunctie, procesdekking]
    L --> M[Emitter: run, dekking, beslisregister, elementen]
    M --> N[Batch: bron- en revisiecontrole, opslag en audit]
    N --> O[Menselijke beoordeling en correctie]
```

## Stappen

| Stap en code | Ontvangt en voegt toe | Mag beslissen | Grens en zichtbaarheid |
|---|---|---|---|
| **Afbakening**: `aanwijzing.py`, `nodes/supervisie.py`, `doel._meerdere_artikelen` | Vraag → genoemde artikelen en leden | Een annoteeropdracht die zelf één artikel noemt, gaat in code naar de keten (`supervisie.annoteeropdracht`), ook als ze in het gesprek herhaald wordt. Eén artikel per vraag. Meer artikelen wordt afgewezen met het verzoek de vraag per artikel te stellen: deterministisch op de vraag, via de ophaal-JSON `meerdere` en als vangnet op de fetch-calls | Geen modelcall bij een afwijzing op de vraag. Meerdere artikelen samen is een werkgebied (PLAN spoor D) |
| **Keuze van de bronnode**: `bronmodel.onderdelen_om_te_kiezen`, `BronKeuze`, `nodes/annotatie._keuzekaart`, `bron_annotatie.stand_per_optie` | Snapshot → leden (bij een artikel) of subbepalingen (bij een divisie) met hun stand uit één `weergave` | Bij twee of meer: geen analyse, maar een `kandidaten`-event met `keuze`; genoemde leden staan vooraf aangevinkt. Een onbekend lid of een dubbelzinnig nummer geeft ook een keuze. Beleidsregel "9 lid 1" wordt 9.1 als die bestaat. `doel.geheel` slaat de keuze over (eval) | Alle opties en fragmenten komen letterlijk uit de brongraaf. Vóór hergebruik en vóór elke modelcall |
| **Reeks**: `reeks.py`, `bronmodel.gedeelde_bepaling` | `doelen` (onderdelen van één bepaling) → per onderdeel een gewone beurt | Stoppen en budget tussen onderdelen; een fout in één onderdeel stopt de rest niet | Elk onderdeel een eigen laag, batch, bericht en `run_id` `<run>.<n>`; events dragen `onderdeel` |
| **Bronophaling**: `nodes/annotatie.py`, `bron_annotatie.lees_bron`, `bronmodel.resolve` | Doel → canonieke boom, snapshot-ID, node-IRI, eigen tekst, SHA-256, corpusmapping | Welke node of subboom wordt geanalyseerd; opmaak bepaalt geen offsets | Een bronfout stopt de beurt. Er is geen webterugval |
| **Hergebruik**: `bron_annotatie.controleer_hergebruik` | Snapshot + bestaande lagen → hergebruikte nodes | Volledig hergebruik slaat detectie over. Door een mens afgeronde nodes worden niet overschreven | Hergebruik heeft eigen events en een eigen runmodus. Bronversies worden niet stil gemengd |
| **Taalanalyse**: `jas_pipeline/keten._bronteksten`, `jas_pipeline/taal/provider.py` | Eigen tekst per node, oudertekst als apart veld; tokens, zinnen, lemma's, POS, dependencies, providerversie | Een volledige parser bepaalt zijn eigen zinnen en dependencies | Als de parse ontbreekt of faalt: `niveau=TOKENS`, `meting.gedegradeerd` en een waarschuwing voor de gebruiker. Parse-detectoren slaan zichtbaar over |
| **Detectie**: `jas_pipeline/detectoren/*` | Exacte spans, alternatieve spans (opties), mogelijke klassen, bewijs, oorspronkelijke bijdragen | Fragmentgrenzen en hypotheseruimte. Verwijzingsmaskers onderdrukken interne treffers | Geen juridische acceptatie. Nul treffers betekent niet dat er niets is. De identiteit van het resultaat wordt gecontroleerd (`detecteer_alles`) |
| **Fusie**: `jas_pipeline/fusie.py`, `jas_pipeline/specificiteit.py` | Eén kandidaat per bron/offsetpaar met de unie van bewijs en klassen, opties, overlaprelaties, labels. Een exacte tijdkern krijgt T als extra hypothese en verwijst naar de langere kandidaat (`TEMPORAL_KERNEL`, fusie v3) | Specificiteit (JAS-voorrang) beperkt klassen of wijst af | Overlap en nesting blijven aparte kandidaten. Fusie verlengt geen spans en vindt geen gemiste kandidaten. Oorspronkelijke bijdragen blijven intact |
| **Rekenvoorbeeld**: `jas_pipeline/voorbeeld.py` | Bronteksten + kandidaten → per voorbeeldzin (een inleiding als "bijvoorbeeld", "dus" of "dan houdt dat in dat" met een datum of bedrag als gegeven, of een voorwaardelijke zin met een kalenderdatum als gegeven én als uitkomst) bewijs op de kandidaten erbinnen | Een datum of bedrag in het voorbeeld wordt `REJECTED` (`VOORBEELD_WAARDE`); de klassen van een norm (afleidingsregel, voorwaarde, rechtsbetrekking, rechtsfeit) vervallen (`VOORBEELD_GEEN_NORM`); de rest krijgt het kenmerk `IN_VOORBEELD`, dat geen klasse aanwijst en een vast besluit niet tegenhoudt | Een duur valt er niet onder: in een voorbeeld noemt die de parameter. Zonder voorbeeld verandert er niets, ook niet in de meting (`meting.voorbeelden` alleen met een voorbeeld). De reviewer kent de regel in één zin. Plan-lessen-termijnen-bibliotheek V8/M2, meting `metingen/keten-rekenvoorbeelden-2026-11-24/` |
| **Besluit**: `jas_pipeline/besluit.py`, `jas_pipeline/bewijssterkte.py` | Kandidaat → vast regelbesluit of doorgeven aan het model | Zie *Beslisbeleid* | — |
| **Classificatie**: `jas_pipeline/classificatie.py` | Batches met labels en de toegestane klassen; broncontext als apart blok | Een aangeboden klasse of `Geen annotatie`. Spankeuze staat uit, en ingeschakeld mag hij alleen uit bestaande opties kiezen | Een ongeldige keuze wordt `UNCERTAIN` met een code. Er wordt nooit een fragment verzonnen |
| **Eerste validatie**: `jas_pipeline/validatie.py`, `jas_pipeline/keten._voorstel` | Voorstellen + corpusmapping + snapshot | Ankers, klasse, provenance en dubbele functies controleren; bij een fout `REJECTED` | De foutcode blijft bewaard. Offsets of tekst worden niet gegokt |
| **Review**: `jas_pipeline/onzekerheid.py`, `jas_pipeline/review.py`, `jas_pipeline/resolver.py`, `jas_pipeline/reviewload.py` | Concrete conflicten, abstain en een afgewezen enige centrale norm | Reviewer: KEEP / CHANGE / HUMAN_REVIEW. De resolver voert een vaste tabel uit | Alleen binnen bestaande alternatieven. Een ongeldige reviewreactie gaat naar de mens. Bij een gedegradeerde parse gaat het direct naar de jurist |
| **Tweede validatie en dekking**: `jas_pipeline/keten.py`, `jas_pipeline/dekking.py`, `jas_pipeline/besluit.ontdubbel_tijd`, `jas_pipeline/afleiding.ontdubbel_afleiding` | Gewijzigde voorstellen gaan opnieuw door de controles; één eindbesluit per kandidaat | Geen kandidaat blijft `UNHANDLED`. Van korte en lange T voor dezelfde functie blijft de lange, tenzij de korte een duur is met een eigen functie (geen rangtelwoordperiode als *de eerste maand*): de duur in een afleidingsregel (de termijn is dan het afgeleide tijdstip, *verbijzondert variabele*) of de operand van een geaccepteerde operator in de termijn (`trace.tijdkern`; skill markeren-fragmentgrenzen, besluit eigenaar 29 nov 2026). Een afleidingsregel zegt wat zij afleidt (`afleidt`, uit de `uitkomst` van de functiedetector: "aantal gelijke termijnen", bij een datumregel "tijdstip <toestand>"; leeg is het skeletgat `afleidt_ontbreekt`); een afleidingsregel binnen een andere met dezelfde uitvoer valt af (`DUBBELE_UITVOER`, `meting.dubbele_uitvoer`), met een andere uitvoer blijft zij staan (besluit gebruiker 18 dec 2026) | Structurele dekking noemt de dimensies die zijn uitgevoerd of overgeslagen, per dimensie hoeveel kandidaten een hypothese voor haar klasse droegen (`aangetroffen`: gezocht is niet gevonden), de ongedekte zinsdelen, en de zinsdelen die alleen als geheel geraakt werden (`alleen_als_geheel`: een normzin-kandidaat over de hele zin telt in `ongedekt` als treffer, terwijl er binnen de zin niets gevonden is). Dat is geen recall |
| **Registratie**: `jas_pipeline/beslisregister.py`, `jas_pipeline/uitleg.py`, `jas_pipeline/subtype.py`, `nodes/annotatie.py` | Runmeting, voorstellen, besluiten, ruwe bijdragen, toelichting en subtype → events `run`, `dekking`, `element` | Alleen voorstellen worden elementen | Afgewezen kandidaten blijven in het beslisregister met bewijs, klassen en bijdragen. De oorspronkelijke modelreden overleeft de resolver |
| **Opslag**: `beurt.py`, api `annotatie_v2_store.batch` | Batch met snapshot, revisies, elementen, run, dekking, beslisregister | Scope en ankers opnieuw valideren; idempotente transactie | Een conflict in snapshot of revisie geeft een fout. De menselijke historie wordt nooit overschreven |
| **Mens**: api `annotatie_v2_store.beslis`, frontend `NodeAnnotatiePaneel.tsx` | Voorstellen, alternatieven, bron, historie | Goedkeuren, afwijzen, corrigeren, heropenen | Een gemiste detectie is een beoordelingsvraag. Die recall wordt niet automatisch hersteld |

Een onverwachte exception, zoals een geschonden detectorcontract, komt als gesaniteerd
`error`-event bij de gebruiker; de volledige fout staat in het log. Er wordt dan geen meting en geen
set annotaties gefingeerd.

## Configuratie

`config.py`, te zetten via de omgeving:

| Instelling | Env | Standaard | Betekenis |
|---|---|---|---|
| `classifier_granulariteit` | `CLASSIFIER_GRANULARITEIT` | `klasseverzameling` | De tool-enum per batch is precies de toegestane klasseverzameling. Alternatieven: `universeel` (de oude freeze-default) en `familie`. De keuze is gemaakt met een vooraf vastgelegd criterium in de baselineproef |
| `classifier_temperature` | `CLASSIFIER_TEMPERATURE` | leeg (providerdefault) | Geen stuurknop voor reproduceerbaarheid: die komt uit de beperkte keuze (enum op labels). De gebruikte waarde staat in de provenance van de beurt |
| `classifier_parallel` | `CLASSIFIER_PARALLEL` | `4` | Hoeveel classificatiebatches tegelijk naar het model gaan. De batches zijn onafhankelijk; de beslissingen komen in batchvolgorde terug, dus de uitkomst is gelijk aan `1` (na elkaar). Vier batches van ~15 s duurden na elkaar een minuut. Staat als `classifier_parallel` in de meting en de run-instellingen |
| `deterministisch_accepteren` | `DETERMINISTISCH_ACCEPTEREN` | `true` | Regelbesluiten zonder model (zie hieronder) |
| `gerichte_review` | `GERICHTE_REVIEW` | `true` | Tweede modeloordeel op twijfelgevallen en centrale afwijzing |
| `classifier_spankeuze` | `CLASSIFIER_SPANKEUZE` | `false` | Het model mag uit de bestaande spanopties kiezen |
| `broncontext` | `BRONCONTEXT` | `true` | `BronContext.ouders` meegeven als `CONTEXT`-blok |

De taalprovider is `spacy:nl_core_news_md` ([ADR-002](adr-002-taalprovider.md)). Het model laadt
bij het opstarten van de dienst op een achtergrondthread (`keten.warm_taalmodel_op`); daarvóór
betaalde de eerste beurt na een koude start het laden (~5 s) in de fase *Taalanalyse*. Een vergelijkbare
meting vereist een echte parse. Elke run legt de versies van model, prompt, schema, detectoren,
tekstgrenzen, structuur en verwijzingen vast, plus `methode_versie` en de prompt-hash. Zet voor
metingen `AGENT_VERSION` op de commit.

## Beslisbeleid

- **Deterministisch accepteren** vereist precies één mogelijke klasse en uitsluitend sterk bewijs.
  `PRIORITY_APPLIED` is administratief. De sterkte wordt **afgeleid uit de regeldefinities**
  (`jas_pipeline/bewijssterkte.py`): elke regel verklaart haar sterkte in de YAML (`bewijs:`) of als `BEWIJS` op
  een codedetector. Een code is alleen sterk als al haar regels sterk zijn en dezelfde klasse
  aanwijzen. Een klasse met determinisme `laag` in het profiel heeft geen sterke code.
- **Sterk boven generiek**: generiek NP-bewijs (`SUBJECT_NP`, `OBJECT_NP`, `ENUMERATED_NP`)
  blokkeert sterk patroonbewijs niet. Ander zwak bewijs doet dat wel.
- **Afwijzing door specificiteit** is een aparte deterministische route.
- **Handeling met een eigen voorwerp**: bij "van" + naamwoordgroep (`jas.feit.nominalisatie_met_voorwerp`) valt Rechtsobject
  af: dat voorwerp is het object, de nominalisatie niet (H2:35, H2:55). De kale kern ("de betaling") is dan geen eigen kandidaat.
  Een "door"-bepaling noemt alleen de handelende partij en laat Rechtsobject staan. Of er een rechtsgevolg is, beslist het model.
- **Afgewezen centrale norm**: blijft de enige normkandidaat afgewezen terwijl er nog
  Rechtsobject- of Tijdsaanduiding-voorstellen staan, dan volgt één gerichte herbeoordeling per
  normeenheid. De oorspronkelijke afwijzing blijft bewaard. Ontbreekt de gevraagde context, dan gaat
  het naar de mens. Bevestigt de reviewer de afwijzing (`R-CENTRAAL-KEEP`), dan gaat het ook naar de
  mens, zonder klasse en met de motivering: de hoofdnorm van een bepaling verdwijnt niet stil.
  Niet in een bronnode onder een aanhef (de oudertekst eindigt op ':'): de centrale norm van een
  onderdeel staat in de aanhef van de ouder, dus een afgewezen normkandidaat daar is geen verdwenen hoofdnorm.
- **Onzekerheid** wordt uitgedrukt in codes en aandacht-niveau, nooit in een confidence-getal.
- **Geen klasse gekozen** (abstain zonder bruikbaar reviewoordeel, `R-ABSTAIN-HUMAN`/`R-ONGELDIG`,
  of een centrale norm die het model afwees, `R-CENTRAAL-HUMAN`/`R-CENTRAAL-KEEP`): het voorstel draagt **geen
  klasse** (`klasse: ""`). De mogelijke klassen staan als alternatief, de beslisser is `terugval`.
  In de graaf is het een vraag (`oa:motivatedBy oa:questioning`, zonder `jas:klasse`; SHACL eist
  precies één van beide vormen), de export zegt "Nog geen klasse", de werkplek toont "Kies een
  klasse" en akkoord kan pas na een keuze (de api weigert het ook). Kiest een latere ronde wél een
  klasse, dan vervangt die het onbeoordeelde terugval-element op dezelfde ankers.
  Aanleiding: art. 9 lid 5 IW 1990 ("één maand" als voorlopig Rechtsobject) en een externe review
  van art. 9 lid 1, die een voorlopige Rechtsbetrekking las als een opgeslagen keuze.

## Broncontext

`jas_pipeline/broncontext.py` levert alleen passages van ouders die de keten al heeft (`BronContext.ouders`). De
runtime haalt zelf geen andere artikelen op. Het maximum is twintig unieke passages, met controle
op de teksthash. Een passage met een afwijkende hash wordt als ontbrekend gemeld en stopt de
annotatie niet. De context staat als eigen blok **ná** de afgesloten bepaling. Hij is nooit een
annotatiedoel of offsetruimte.

Let op: bij wetsartikelen zonder eigen artikeltekst levert dit in de praktijk niets op. Bij de
Leidraad wel. `herkomst=graaf` is een intern contract, geen cryptografisch bewijs.

## Gedeelde taalvoorzieningen

- **`jas_pipeline/taal/grenzen.py`**: beschermde bereiken (verwijzingen, numerieke notaties, afkortingen,
  onderdeelnummering) worden vóór de grenzen herkend. `. ! ?` sluiten een zin en segment, `; :`
  alleen een segment. Een regelovergang is tekstomloop, een lege regel is een alineagrens. De duizendpunt
  in `€ 1.000` is beschermd, maar het bedrag blijft kandidaat. Volledige parses worden niet
  aangepast.
- **`jas_pipeline/taal/telwoorden.py`**: hoofdtelwoorden als opbouwregel in plaats van een vaste
  lijst, van 0 t/m 999 999 in woorden ("eenentwintig", "tweeëntwintig", "driehonderdvijftig") en in
  cijfers, met `waarde()` voor de omrekening. Regels gebruiken het als `{TELWOORD}`. Breuken en
  rangtelwoorden vallen erbuiten: die hebben een eigen functie en een eigen patroon.
- **`jas_pipeline/taal/verwijzingen.py`**: de gedeelde verwijzingspatronen. Ook `artikel 9.1` en `artikel 3:4`
  vallen volledig binnen het masker, net als meer onderdelen (*onderdelen a en b*), een lid met een cijfer (*lid 4*, *lid 2 en 3*), de aanhef, een reeks artikelen (*de artikelen 45m en
  45n*), een structuurdeel (*Hoofdstuk IV*) en de
  regeling erachter (*van de Wet educatie en beroepsonderwijs*, *van deze wet*; een jaartal sluit de naam). De masker-YAML verwijst ernaar via `herkenner`.
- **`jas_pipeline/taal/structuur.py`**: een venster vanaf de eigen aanhef (of de bronstart als de aanhef in de
  ouder staat) tot de volgende aanhef of het einde van de node. Nummering begrenst onderdelen, ook
  op één regel. `_Venster.bereik` vertaalt terug naar eigen bronoffsets. Declaratieve regels met
  `bereik=segment` gebruiken dezelfde terugvertaling.
- **`jas_pipeline/taal/afgeleid.py`**: naamwoordgroepen, bijzinnen en werkwoordgroepen, afgeleid uit
  de UD-analyse. Dit zijn grammaticale eenheden en geen JAS-klassen; de detectoren gebruiken ze als
  kandidaatgrenzen en spanopties. Bij een gedegradeerde parse leveren ze niets op, en dat is zichtbaar.
- **Detectorresultaatcontract** (`jas_pipeline/detectoren/__init__.py`): naam en versie komen alleen van het
  detectorobject, ook bij nul treffers en overslag. `detecteer_alles` controleert naam, versie,
  bron, bewijs- en bijdrage-identiteit en geldige overslag.

## Detectoren

Achttien actieve generators (`standaard_detectoren()`). Klassen: RS Rechtssubject, RO Rechtsobject,
RB Rechtsbetrekking, RF Rechtsfeit, VW Voorwaarde, AR Afleidingsregel, V Variabele(waarde), P
Parameter(waarde), O Operator, T Tijdsaanduiding, L Plaatsaanduiding, D Delegatie, B
Brondefinitie. Actuele versies staan in de runmeting. De regels en hun vier testsoorten staan in
`jas_pipeline/detectoren/regels/*.yaml`. De voorwaarde- en tijdregels zijn ook signalen van zoekvraag b in de bronselectie
(`agent/zoekvragen.py`), behalve een regel met `zoekvraag: false` (nu `jas.voorwaarde.bij_handeling`).

| Detector | Signaal | Mogelijke klassen | Parse | Bekend risico |
|---|---|---|---|---|
| tijd | datum (ook zonder jaartal), duur, periode, moment, peilmoment (*het einde van het kalenderjaar*, *het einde van de belastingplicht*, *de eerste maandag van de maand*), een leeftijd die iemand bereikt, wat *als tijdstip geldt*, een samenstelling op -tijd/-termijn (*een wachttijd van 104 weken*), bijwoord, een termijn als referent (*de termijn, bedoeld in …*), het uiterste moment (*uiterlijk bij de bekendmaking van …*) | T | nee | contextloze tijdswoorden; `binnen een redelijke termijn` gemist |
| voorwaarde | conditioneel of causaal voegwoord, vaste formule, een minimum of maximum (*ten minste op nihil gesteld*), een onderdeel onder *bevat ten minste:* (alleen met die aanhef, `alleen_bij`), een omgekeerde zin zonder voegwoord (*Heeft de aangifte betrekking op een tijdvak, dan …*; een vaste lijst persoonsvormen aan het begin van de zin, hoofdlettergevoelig), een handeling achter *bij* aan het begin van de zin (*Bij ontvangst van de aangifte …*, niet *Bij algemene maatregel van bestuur*) (Lokin 2018 §4.3) | VW (bij *wegens* ook RF) | nee | `zodra`, samengestelde eisen; een komma kapt een bijzin af |
| operator | vergelijkings-, reken- en logische lexemen (ook *verhoogd met*, *het totaal van*, *gelijk is aan*, *% van*); *met uitzondering van* en *niet in aanmerking genomen* alleen in een berekening (ook als het rekenwoord in de aanhef staat, `alleen_bij`); gelijkstelling (*is gesteld op*, *valt op* + dag), *in ieder geval*, *vóór*/*na*/*uiterlijk* + datum, *of eerder/later*, *na* tussen een duur en een moment, *later*/*eerder* na een duur (*telkens een maand later*). Binnen een tijdsaanduiding een eigen geneste kandidaat; de tijdspan blijft heel | O | nee | operanden ontbreken; voegwoorden van een voorwaarde (H2:64) en *en/of* tussen naamwoordgroepen bewust niet |
| afleiding | *bedraagt*, passieve berekening (ook *wordt/is … verminderd/vermeerderd met* en *wordt … op nihil gesteld*), *het totaal van*, specialisatie (*X zijn de Y die …*), gelijkstelling (ook *wordt als X tevens aangemerkt*, en *wordt (niet) gerekend tot* / *tot … worden (niet) gerekend*, niet *gerekend tot en met*), fictie of vermoeden, toepasselijkheidsregel (*is/zijn (overeenkomstig) van toepassing*, *geldt voor*; met de relatie `toepassing` naar de bepaling vóór de formule) | AR (bij *bedraagt* ook P) | nee | invoer en uitvoer niet gemodelleerd |
| numeriek | eurobedrag, percentage (ook *percent*), veelvoud, het getal na *wordt vastgesteld op* | P/V, veelvoud O/P | nee | kaal getal niet gedekt |
| delegatie | *bij/krachtens … regels gesteld*; *wordt vastgesteld bij regeling van …* en *het door Onze Minister … vastgestelde bedrag* (zwak) | D | nee | delegatie-invulling heeft geen eigen route |
| plaats | gazetteer, lidstaatomschrijving | L | nee | gebied in een eigennaam niet gemaskeerd |
| subject | rolwoord of voornaamwoord (ook elke *-plichtige*); *hetgeen*, *datgene wat* als voorwerp | RS/RO | nee | een rolvermelding bewijst geen drager |
| definitie | *verstaan onder* + term:omschrijving; de definitiezin *Onder X wordt (in dit artikel) (mede) verstaan Y* en omgekeerd *(Voor de toepassing van …) wordt onder X verstaan Y*, tot een punt vóór witruimte (een punt in een verwijzing sluit haar niet); de benoemende zin *… wordt aangeduid als X* (zwak, zonder modaal werkwoord ervoor); een lijst *term: omschrijving* zonder aanhef onder het opschrift van de ouder "Definities", "Begripsbepalingen", "Begripsomschrijvingen" of "Begrippen" (Leidraad 1.1.2; het opschrift komt als `titel` uit de snapshot, buiten de `snapshot_id`, en staat vooraan in `BronTekst.context`) | B | nee | een kop die de lijst anders noemt ("Begrippen en afkortingen") telt niet |
| betekenis | *betekent:* + term | VW/RO | nee | niet elke betekent-formule is een VW |
| norm | modaal of normatief lexeme per segment; met een parse telt een modaal werkwoord alleen in de hoofdzin, niet in een bijzin (`acl`, `acl:relcl`, `advcl`) | RB; RF alleen met rechtsgevolg (`LEGAL_EFFECT_PREDICATE`) | nee | impliciete normen; een verkeerd opgehangen bijzin houdt de norm |
| gevolg | rechtsgevolg als predicaat van de hoofdzin (*vervalt*, *ontstaat*, *gaat over*, *treedt in werking*); *vindt … toepassing* | RB/RF; toepassingsgevolg RB. Span = eigen clause, opties segment en predicaat. Legt het gevolg een moment vast (een datum-, maand-, herhalings- of tijdstiptreffer van `tijd`, of een duur met startmoment), dan ook AR (`DATE_ASSIGNMENT`). Een rechtsgevolg als toestand (*is invorderbaar zes weken na …*, woordenlijst `GEVOLGTOESTAND`) met een moment krijgt een eigen AR-kandidaat van de toestand tot het eind van haar tijdsbepaling, naast de norm (M-2-1); met een voorwaarde ervoor (voorwaardelijke bijzin of inversie) ook de als-dan-zin als eigen kandidaat AR/RB. De toestand zelf, het kenmerk zonder koppelwerkwoord (*invorderbaar*), is dan een eigen kandidaat V, de uitvoer van die regel (`STATE_PROPERTY`; voorbeelden.md E03, markeren-fragmentgrenzen.md) | ja | alleen het lexicon `GEVOLGPREDICAAT`; een gevolg in een bijzin bewust niet |
| naamwoordgroep | NP-kop, rol, eigenschap, grammaticale positie, referent (persoon, zaak, handeling) | P/V, V/RO (eigenschap of grootheid, ook *de betalingstermijn*), RS; een kale duur (*zes weken*) alleen V (`DURATION_NP`), waarna JAS-PRIORITY-001 T overlaat; generiek RS/RO/V. Geen RS zonder normcontext bij object en lijdend onderwerp, en nooit bij een zaak (`THING_NP`) of handeling (`ACTION_NP`) als kop | ja | grammatica als juridische keuzeruimte; generieke NP's ("het jaar") houden RS; parsergrenzen |
| bijzin | *als* + eigen predicatie; restrictieve relatieve bijzin; de propositie in een voorwaardelijke bijzin als ja/nee-variabele of rechtsfeit, met grenzen zonder onderwerp, zonder de wijze en als kenmerk (M01 h.7) | VW; relatief VW/RS/RO, bij een zaak of handeling VW/RO | ja | vergelijkend *als* met werkwoord; ellipsen |
| nominalisatie | Inf + *het*, of -ing met van/door-bepaling | RF/VW/RO; als referentiemoment achter een tijdvoorzetsel RF/V; als onderwerp of voorwerp in een voorwaardelijke bijzin RF/RO | ja | actienamen buiten -ing; andere contexten (*in de dagtekening … vermeld*) houden VW |
| logisch | nevenschikking tussen predicaten (niet tussen twee hoofdzinnen: dat zijn twee normeenheden), negatie in voorwaarde | O | ja | bereik en operanden ontbreken; *tenzij* is geen operator maar de voorwaarde (skill §9) |
| functie | datumtoewijzing (ook passief), aantalberekening (*zoveel X als … <werkwoord>*, met een telbare uitkomst en invoer; de invoer loopt tot het eerste werkwoord buiten een betrekkelijke bijzin), kalenderpositie, relatieve datum, elliptische voorwaarde, toepassingskeuze, een tijdstip als waarde (*de dagtekening van …*, `TEMPORAL_VALUE`) | T/AR/VW (hypothesen); een tijdstip als waarde V/T. Aantal en toepassingskeuze op hun eigen span (de constructie, de clause van *vindt*), het segment als optie | ja | begrensde patronen, geen juridische redeneerder; toewijzing en kalenderpositie nog op het segment |

## Herkomst en registratie

Elk element draagt een `trace`: bewijs, detectoren, regels, besluit, modelvraag, validatie,
twijfel en resolutie. `DetectieBijdrage` bewaart per detector of regel de oorspronkelijk aangeboden
klassen, het bewijs en de opties van vóór de interne merge en fusie. Dat gebeurt in het
beslisregister en in het additieve api-veld `detectiebijdragen`, ook bij afwijzing. Een bijdrage
met meerdere bewijsstukken betekent gezamenlijke ondersteuning, geen koppeling van één bewijsstuk
aan één klasse. Oude registers zonder dit veld krijgen een lege lijst, wat "niet vastgelegd"
betekent. De bewijsfingerprint is stabiel gedefinieerd. Leesbare verklaringen van alle codes staan
in `jas_pipeline/verklaringen.yaml` en in de vocabulairegraaf.

Twee velden worden deterministisch afgeleid uit wat de keten al weet. Er komt geen modeltekst aan te
pas:

- **Toelichting en reden per alternatief** (`jas_pipeline/uitleg.py`). De toelichting heeft twee lagen.
  Het *criterium* is de eerste zin van de klasse-omschrijving uit `jas_klassen.py`. Het *hier* noemt
  de bewijscodes van dit fragment met hun leesbare namen en zegt wie besliste. Elk alternatief krijgt
  een reden: het bewijs van de bijdragen die die klasse aandroegen, aangevuld met de verwarringsreden
  uit het profiel van de klasse. Bij een terugval blijft de reden leeg.
- **Subtype** (`jas_pipeline/subtype.py`, veld `jas_subtype`). Dit is het onderscheid binnen een
  samengevoegde klasse, zoals variabelewaarde binnen Variabele en variabelewaarde. Het wordt alleen
  gezet als het bewijs het eenduidig maakt. Anders blijft het leeg, en dat betekent "onbepaald" en
  niet "geraden". Een Tijdsaanduiding met een duur of hoeveelheid ('zes weken', 'binnen 48 uur') krijgt
  het subtype "verbijzondert parameter": één element, geen tweede markering Parameter. Alleen een getal
  in cijfers erin ('48') wordt een geneste Parameter met subtype parameterwaarde (regel
  `jas.waarde.getal_in_duur`; ADR-001, aanvulling bij PR 8).

## Bekende beperkingen

Deze punten zijn bewust open gelaten tot na V7 ([`../PLAN.md`](../PLAN.md), spoor A):

- **Relaties** (D08): operatoren hebben geen operanden, afleidingen geen invoer, uitvoer of bewerking,
  normen geen rollen.
- **Juridische context in rollen** (D02, D12): geen governor-, voice- of dragerrelatie.
  Werkingsgebied, rol en bijwoord gaan niet verder dan het lexicon.
- **Parserafhankelijkheid** (D07, D11): vergelijkend *als* met werkwoord, ellipsen, indirecte
  clause-attachment, NP- en nominalisatiegrenzen bij parataxis en conjuncten.
- **Geplande regels** (D09): `tijd.voorzetselgroep`, `delegatie.grondslag_wti`, `waarde.numeriek`,
  `feit.gebeurtenisbijzin`.
- **Fusie en classifier** gebruiken nog een vlakke klassenunie, zonder klassegebonden bewijskracht.
- **Tekstgrenzen** zijn geen algemene zinsparser. Afkortingen staan in een begrensde lijst. De
  structuurherkenning modelleert vlakke onderdelen, geen geneste documentgrammatica.
- **Centrale-afwijzingscontrole** werkt alleen in de beschreven lokale situatie en ontdekt geen
  norm die nooit kandidaat was.
- **Evaluatie** (D10): Rechtsfeit en Plaatsaanduiding hebben geen ontwikkelankers, en alle ankers
  zijn *provisional*.

**Casus art. 9 lid 5 IW 1990** (export van acceptatie, 5 okt 2026; conceptreferentie
[`IW05`](../wetsanalyse/referentieset/concept/IW05.json)) maakt deze beperkingen concreet. Van de 32
voorstellen kwamen er 20 uit de naamwoordgroepdetector en besliste het model er 29, met 14×
Rechtsobject en 0× Afleidingsregel. De keten vond de *dingen* ("de eerste termijn", "één maand", "het
aanslagbiljet"), maar niet wat er juridisch mee gebeurt: geen markering op "vervalt" of "vindt het
eerste lid toepassing", de ALS zonder de DAN, en "zoveel … als" niet als afleiding. Daarnaast waren er
33 geneste overlappen waarvan een deel uit de detectoren voortkomt en niet uit juridische functie
("de dagtekening" als Rechtsobject binnen een tijdsaanduiding). Het concept zet per exportelement
behouden, wijzigen of verwijderen; een jurist beoordeelt het voor het naar de referentieset gaat.

Vier van deze fouten zijn in oktober 2026 in de detectoren hersteld (de uitzondering in
[`../PLAN.md`](../PLAN.md), spoor A; meting in
[`metingen/hybrid-v1-iw05-fixes-2026-10/`](metingen/hybrid-v1-iw05-fixes-2026-10/README.md)):

- de afleiding en de toepassingskeuze krijgen hun eigen span;
- een rechtsgevolg als hoofdzin wordt kandidaat;
- een zaak of handeling als kop krijgt geen Rechtssubject;
- een nominalisatie als referentiemoment of binnen een voorwaarde krijgt geen Voorwaarde.

Open blijven:

- de relaties (ALS→DAN, invoer en uitkomst van de afleiding);
- generieke naamwoordgroepen met Rechtssubject ("de eerste termijn", "het jaar");
- "de dagtekening" als Rechtsobject binnen een tijdsaanduiding (nesting);
- de nominalisatie in "die in de dagtekening … is vermeld".

Bewust **niet** te wijzigen: alle uitgebreide duurspans inkorten (N01: de startgebeurtenis hoort
volgens het profiel bij T) en *dagtekening* als woord uitsluiten (N02: strijdig met de
profielvoorbeelden, eerst context).

### De markeerregels van de Handleiding tegenover de detectoren

De skill beschrijft sinds 13 november 2026 de markeerregels van de Handleiding
(`.claude/skills/wetsanalyse/references/markeren-fragmentgrenzen.md`; plan methodes scheiden, deel 2, bevinding T6). De
detectoren kiezen hun grenzen in code. Waar die twee uiteenlopen, staat hier. Het zijn open punten, geen besluiten: een
wijziging van een detector is een eigen stap met een annotatiemeting.

Bekend uit de detectortabel hierboven:

- **Een voorwaarde is de hele zin of het hele zinsdeel.** De detector `voorwaarde` kapt een bijzin af op een komma, en
  samengestelde eisen vallen uiteen.
- **Een afleidingsregel gaat met werkwoord en voorwaarden.** De detector `afleiding` modelleert invoer en uitvoer niet;
  de toewijzing en de kalenderpositie van `functie` staan nog op het segment.
- **Je markeert wat aan een centrale klasse hangt.** De detector `naamwoordgroep` biedt elke naamwoordgroep aan, ook
  waar zij aan geen norm hangt (casus IW05: 14 keer Rechtsobject, geen Afleidingsregel).

Nog niet per detector nagegaan:

- of de verwijzing in een formulering ("het overeenkomstig het eerste lid berekende bedrag") in de span van
  `naamwoordgroep` en `numeriek` meegaat;
- of het lidwoord in elke span meegaat (de regel dient de controle op dekking);
- of een variabele zonder werkwoord en zonder voorwaarden wordt aangeboden als de naamwoordgroep een beperkende bijzin
  heeft.

## Verificatie en reproductie

Vanuit `tools/graph-qa`:

```bash
uv run --isolated --extra dev pytest -q                 # zoals CI, zonder spaCy
.venv/bin/python -m pytest -q                           # met de nlp-extra
.venv/bin/python -m eval.detector_audit --json /tmp/audit.json --vergelijk <eerdere-meting.json>   # 0 modelcalls
.venv/bin/python -m eval.compare_pipelines --output /tmp/ab.json   # betaald; weigert held-out
.venv/bin/python -m eval.baseline_proef                  # variantmatrix van de baseline
```

Kernsuites: `test_detectoren.py`, `test_syntactische_detectoren.py`, `test_detectieprofielen.py`,
`test_detector_freeze_regressies.py`, `test_tekststructuur*.py`, `test_invordering_*.py`,
`test_fusie.py`. Welke meting bij welke code hoort, staat in het [meetlogboek](metingen/README.md).

## Herkomst van dit document

Dit document vervangt vijf documenten van 27–29 september 2026:
- het fixvoorstel F01–F04;
- de detectoraudit (detectormatrix, H1–H11, problemenregister, generic-NP-analyse);
- het freezevoorstel;
- de ketenkaart voor tekststructuur;
- het invorderingsvervolg A01–A10.

Die staan in de git-geschiedenis, en hun meetgegevens staan ongewijzigd in `metingen/`.
