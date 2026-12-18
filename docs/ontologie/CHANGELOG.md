# Wijzigingen in de ontologieën

Eén versie per ontologie, in `versies.json`. Verandert een bron (T-Box, shapes of vocabulaire), dan verhoog je de
versie daar, schrijf je hieronder een kop `## <ontologie> <versie>` met wat er veranderde, en draai je
`tools/graph-qa/scripts/genereer_ontologie_docs.py`. Zonder die stappen wordt de drift-test rood.

Versienummers: de JAS-versie volgt het projectieschema (`jas:schemaVersie 4`), de WA-versie de schemaversie van de
begrippenprojectie (`wa:schemaVersie 3`). Een nieuwe verplichte eigenschap of een weggehaalde term is een nieuwe
hoofdversie; een nieuwe optionele term of een strengere waardelijst een nieuwe tussenversie; uitleg alleen een
nieuwe patchversie.

## wa 4.0.0

18 dec 2026. Afleidingsregels terug naar de basis (ADR-021). Een regel bestaat uit termen (begrip, woord, waarde): een
geval en een voorwaarde dragen `wa:gebruiktBegrip` naar de begrippen in hun termen, en de tekst van een voorwaarde is
afgeleid. Weg: `wa:Invoer`, `wa:invoer`, `wa:voorrang`, `wa:brontype`, `wa:gevalVan`, `wa:voorbeeldInvoer` en de rol van
een `wa:Regeldrager` (een passage draagt de regel als geheel). Nieuw en optioneel: `wa:tijd`, `wa:uitleg` en
`wa:toelichting` bij een regel. Het oordeel over een voorbeeld is open, ja of nee (`wav:VoorbeeldShape`); de status
`geaccordeerd_als_beleidsregel` bestaat niet meer.

## wa 3.2.0

18 dec 2026. Strengere waardelijst voor `wa:waardesoort` (besluit gebruiker, ADR-021 bijlage A): de booleaanse soort heet
`waar_onwaar` (was `ja_nee`; de api zet bestaande begrippen bij de start om en projecteert opnieuw), en de soorten
`getal` (met decimalen, geen geld) en `tijdstip` (datum met tijd) komen erbij. Geen nieuwe term, geen nieuwe verplichting.

## wa 3.1.0

8 dec 2026. Begripskenmerken van de methode (plan methode-gaten fase 3, G6). Nieuwe optionele termen:
`wa:isKenmerkVan` (subproperty van `skos:related`), `wa:waardesoort` (met de waarde `percentage`), de klasse
`wa:Interpretatiebron` met `wa:interpretatiebron`, `wa:vindplaats`, `wa:instantie`, `wa:onherroepelijk` en `wa:document`
(een ECLI of Kamerstuk is daarnaast een `dct:source`), en de validatie van een geaccordeerd begrip: `wa:gevalideerdOp`,
`wa:gevalideerdMet`, `wa:gevalideerdInScenario` en `wa:gevalideerdDoorDiscipline`. `wa:soort` geldt ook voor een
interpretatiebron. Geen nieuwe verplichting.

## bwb 1.1.1

29 nov 2026. `bwb:volgnummer` staat nu op elke bronnode (structuurdeel, artikel, lid, onderdeel, divisie, bijlage), niet
alleen op een onderdeel: de plek in het document, waarop `bronmodel` de bronboom sorteert. Een nummer zegt die niet (in de
AWR staat hoofdstuk IVbis vóór IVA, "aa." volgt op "z."). Alleen de omschrijving veranderde; geen nieuwe term en geen
nieuwe verplichting.

## bwb 1.1.0

27 nov 2026. Civiel en insolventie (Rv, Faillissementswet, BW-boeken). In de shapes heeft een structuurdeel nu een
nummer óf een titel (paragrafen zonder nummer in de Faillissementswet en Boek 1 en 7 BW); `refKey` en `bronUrl` horen
alleen bij citeerbare delen. Geen nieuwe klasse: in een regeling met meer boeken (Rv) draagt de sleutel van elk deel het
boek (`…#boek=Eerste#titeldeel=Eerste`), zonder eigen boeknode, zodat de padqueries en het toolschema van Lex gelijk
blijven. Geen bestaande IRI veranderde.

## bwb 1.0.0

27 nov 2026. Eerste vastgelegde versie: de T-Box uit `ontology.py` met ELI-aansluiting en de shapes `bwb-graaf.ttl`
(veertien regelingen, droogloop 26 nov 2026).

## jas 4.0.0

27 nov 2026. Projectieschema 4 (ADR-011): relaties tussen markeringen en impliciete partijen, met de shapes
`jas-v2.ttl`.

## wa 3.0.0

27 nov 2026. Schema 3 van de begrippenprojectie: begrippenkader (NL-SBB), koppelingen, begripsrelaties en de
afleidingsregels in de graph van het werkgebied. Eerste declaratie van de eigen termen in `wa-vocabulaire.ttl`
(alleen documentatie).

## kgo 1.0.0

27 nov 2026. Eerste declaratie van de termen van de kennisgroepenindex in `kg-vocabulaire.ttl` (alleen
documentatie). Er zijn geen shapes.
