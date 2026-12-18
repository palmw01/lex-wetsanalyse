# Gegenereerd uit .claude/skills/wetsanalyse/operatoren.json; niet handmatig bewerken.
# Draai tools/graph-qa/scripts/genereer_operatoren.py.
"""De operatoren van de evaluator (G16 stap 2): per operator de bewerking en de taalpatronen."""
from __future__ import annotations

#: De eerste twaalf tekens van de sha256 van de bron.
OPERATOREN_VERSIE = '70b7901c2bc4'

#: bewerking → wat ze uitrekent, in woorden.
BEWERKINGEN = {'som': 'a plus b; beide een bedrag, aantal of percentage van dezelfde soort',
 'verschil': 'a min b; beide een bedrag, aantal of percentage van dezelfde soort',
 'groter_dan': 'waar als a groter is dan b; twee getallen van dezelfde soort of twee datums',
 'ten_minste': 'waar als a groter is dan of gelijk aan b; twee getallen van dezelfde soort of twee datums',
 'kleiner_dan': 'waar als a kleiner is dan b; twee getallen van dezelfde soort of twee datums',
 'ten_hoogste': 'waar als a kleiner is dan of gelijk aan b; twee getallen van dezelfde soort of twee datums',
 'termijn_na': 'het tijdstip een duur na een datum; een dag die in de doelmaand niet bestaat, rekent het '
               'platform niet',
 'product': 'a maal b; twee getallen, of een bedrag maal een aantal of percentage',
 'quotient': 'a gedeeld door b; twee getallen, b niet nul',
 'gelijk': 'waar als a gelijk is aan b; twee waarden van dezelfde soort',
 'ongelijk': 'waar als a niet gelijk is aan b; twee waarden van dezelfde soort'}

#: code → bewerking en taalpatronen.
OPERATOREN = {'som': {'bewerking': 'som',
         'patronen': ['vermeerderd met',
                      'verhoogd met',
                      'het gezamenlijke bedrag van',
                      'opgeteld bij',
                      'plus']},
 'verschil': {'bewerking': 'verschil', 'patronen': ['verminderd met', 'na aftrek van', 'min']},
 'meer_dan': {'bewerking': 'groter_dan',
              'patronen': ['meer bedraagt dan',
                           'groter is dan',
                           'hoger is dan',
                           'meer dan',
                           'groter dan',
                           'hoger dan']},
 'ten_minste': {'bewerking': 'ten_minste',
                'patronen': ['ten minste bedraagt',
                             'ten minste',
                             'tenminste',
                             'minimaal',
                             'niet minder dan']},
 'minder_dan': {'bewerking': 'kleiner_dan',
                'patronen': ['minder bedraagt dan',
                             'kleiner is dan',
                             'lager is dan',
                             'minder dan',
                             'kleiner dan',
                             'lager dan']},
 'ten_hoogste': {'bewerking': 'ten_hoogste',
                 'patronen': ['ten hoogste bedraagt', 'ten hoogste', 'maximaal', 'niet meer dan']},
 'termijn_na': {'bewerking': 'termijn_na', 'patronen': ['na', 'later']}}

#: De woorden van een afleidingsregel (ADR-021 §3): code → label, bewerking en soorten (`soort_uit` `zelfde`: die van de operanden).
WOORDEN = {'plus': {'label': 'plus',
          'bewerking': 'som',
          'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage', 'duur', 'datum'],
          'soort_uit': 'zelfde'},
 'min': {'label': 'min',
         'bewerking': 'verschil',
         'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage', 'duur', 'datum'],
         'soort_uit': 'zelfde'},
 'maal': {'label': 'maal',
          'bewerking': 'product',
          'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage'],
          'soort_uit': 'zelfde'},
 'gedeeld_door': {'label': 'gedeeld door',
                  'bewerking': 'quotient',
                  'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage'],
                  'soort_uit': 'zelfde'},
 'gelijk_aan': {'label': 'gelijk aan',
                'bewerking': 'gelijk',
                'soorten_in': ['getal',
                               'bedrag',
                               'aantal',
                               'percentage',
                               'datum',
                               'tijdstip',
                               'duur',
                               'waar_onwaar',
                               'opsomming',
                               'tekst'],
                'soort_uit': 'waar_onwaar'},
 'ongelijk_aan': {'label': 'ongelijk aan',
                  'bewerking': 'ongelijk',
                  'soorten_in': ['getal',
                                 'bedrag',
                                 'aantal',
                                 'percentage',
                                 'datum',
                                 'tijdstip',
                                 'duur',
                                 'waar_onwaar',
                                 'opsomming',
                                 'tekst'],
                  'soort_uit': 'waar_onwaar'},
 'groter_dan': {'label': 'groter dan',
                'bewerking': 'groter_dan',
                'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage', 'datum', 'tijdstip', 'duur'],
                'soort_uit': 'waar_onwaar'},
 'kleiner_dan': {'label': 'kleiner dan',
                 'bewerking': 'kleiner_dan',
                 'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage', 'datum', 'tijdstip', 'duur'],
                 'soort_uit': 'waar_onwaar'},
 'ten_minste': {'label': 'groter of gelijk aan',
                'bewerking': 'ten_minste',
                'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage', 'datum', 'tijdstip', 'duur'],
                'soort_uit': 'waar_onwaar'},
 'ten_hoogste': {'label': 'kleiner of gelijk aan',
                 'bewerking': 'ten_hoogste',
                 'soorten_in': ['getal', 'bedrag', 'aantal', 'percentage', 'datum', 'tijdstip', 'duur'],
                 'soort_uit': 'waar_onwaar'},
 'eerder_dan': {'label': 'eerder dan',
                'bewerking': 'kleiner_dan',
                'soorten_in': ['datum', 'tijdstip'],
                'soort_uit': 'waar_onwaar'},
 'later_dan': {'label': 'later dan',
               'bewerking': 'groter_dan',
               'soorten_in': ['datum', 'tijdstip'],
               'soort_uit': 'waar_onwaar'},
 'na': {'label': 'na', 'bewerking': 'termijn_na', 'soorten_in': ['datum', 'duur'], 'soort_uit': 'datum'}}


def normaal(tekst: str) -> str:
    """Een naam of term zoals de tabel hem vergelijkt: zonder hoofdletters en dubbele spaties."""
    return " ".join((tekst or "").casefold().split())


#: patroon → code van de operator (elk patroon hoort bij precies één operator).
PATROON = {p: code for code, o in OPERATOREN.items() for p in o["patronen"]}

#: de naam van een operatorbegrip (de code met spaties: "termijn na") → code. Een groep operatoren krijgt die naam
#: (`landing.operatornaam`), dus een geaccordeerd operatorbegrip rekent ook zonder alternatieve termen.
NAAM = {code.replace("_", " "): code for code in OPERATOREN}


#: label van een woord → code (de terminvoer en het model kiezen op het label).
WOORD_VAN_LABEL = {w["label"]: code for code, w in WOORDEN.items()}


def herken(*termen: str) -> str | None:
    """De code van de operator waarvan een taalpatroon of de naam precies een van deze termen is (naam, alternatieve
    termen), of None. Geen gedeeltelijke treffer: een operator die niet in de tabel staat, rekent de evaluator niet."""
    for t in termen:
        if (code := PATROON.get(normaal(t)) or NAAM.get(normaal(t))) is not None:
            return code
    return None
