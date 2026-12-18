#!/usr/bin/env python3
"""De afleidingsregels van het team als eerste bestand in het werkgebied Termijnen (ADR-018, bouwplan R4).

    WETSANALYSE_ACC_URL=… WETSANALYSE_ACC_TOKEN=… python api/scripts/importeer_regels_termijnen.py            # droog
    WETSANALYSE_ACC_URL=… WETSANALYSE_ACC_TOKEN=… python api/scripts/importeer_regels_termijnen.py --uitvoeren

Zet R1–R8 uit `docs/architectuur/afleidingsregels-termijnen-team.md` als regels in Termijnen, met herkomst `import`, en
daarbij de open punten (§4: de interpretatiekeuzes met de keuze van de jurist, het te signaleren uitvoeringsbeleid, de
onderzoekspunten en de gaten) en de parameterwaarden. R8 volgt de methode (plan §10 punt 7): een beslisregel met uitvoer
*bevoegdheid tot verrekening vóór het verstrijken van de betalingstermijn*, op de Rechtsbetrekking van art. 24 lid 2.

- **Via de webapp, zoals een gebruiker.** Het script logt in met een accounttoken (`wa_pat_…`, zoals de acceptatie-MCP)
  en gebruikt de BFF-routes. Wie het token heeft, staat in de revisies en de audit. Geen token in de repo: alles komt
  uit de omgeving.
- **Brongetrouw, en los van de id's.** De sleutels zijn de id's die het verslag noemt (begrippen met hun eerste acht
  tekens, markeringen met hun eerste twaalf), maar het script lost ze op inhoud op: een begrip op zijn naam
  (`BEGRIPPEN`), een markering op haar bepaling, klasse en letterlijke tekst (`MARKERINGEN`). Zo werkt het ook in een
  werkgebied dat opnieuw is opgebouwd, waar de id's anders zijn (bouwplan fase 4, deel 4c). Het stopt bij een sleutel
  zonder treffer of met meer dan één: het verzint niets.
- **Idempotent.** Een regel en een open punt dragen hun sleutel vooraan in de toelichting ("Import termijnen-team R1.");
  een parameterwaarde is zichzelf (begrip, waarde, eenheid); het regelbegrip van R8 is zijn naam. Wat er al is, slaat
  het over; een tweede run maakt niets.
- **De regels blijven concept.** Het team accordeerde ze in zijn logboek, maar een regel in Lex gaat door de poort: elk
  geval heeft een beoordeeld voorbeeld nodig (activiteit 4, niet gedaan), en het te signaleren uitvoeringsbeleid staat
  open. De passages zijn open: die beoordeelt de jurist in Lex.
- **Contract v2 (ADR-021).** Een uitkomst en een voorwaarde bestaan uit termen: begrippen, woorden en waarden. Wat het
  verslag alleen in vrije tekst zegt, staat woordelijk in de `uitleg` van de regel; het script verzint er geen begrip
  voor.
- **De keuzes zijn genomen**, zoals de jurist van het team ze nam (§4), met de motivering uit het verslag. De methode
  van de interpretatie staat er niet bij: het verslag noemt haar niet.
- **Het regelbegrip van R8** bestaat nog niet. Het script maakt het als concept, op de Rechtsbetrekking met de rol
  context (die duidt al de uitvoer aan). Zo wacht R8 in de poort tot de gegevensspecialist het beoordeelt (ADR-018,
  besluit 9).

Het script verwijdert niets.
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

WERKGEBIED_NAAM = "Termijnen"
BRON = "docs/architectuur/afleidingsregels-termijnen-team.md"
SLEUTEL = "Import termijnen-team {}."
HERKOMST = ("Overgenomen uit het logboek van het team van 19 november 2026 ({bron}, {waar}).")


# --- de inhoud, zoals het verslag haar geeft -----------------------------------------------------------------------
# Een begrip is "b:<8 tekens>", een markering "e:<12 tekens>". `oplossen` maakt er de volle id's van.

def b(kort: str) -> dict:
    """Een term die een begrip noemt."""
    return {"soort": "begrip", "begrip_id": f"b:{kort}"}


def w(code: str) -> dict:
    """Een term uit het woordenregister (`operatoren.json`, sectie `woorden`)."""
    return {"soort": "woord", "woord": code}


def v(waarde: str) -> dict:
    """Een term met een vaste waarde."""
    return {"soort": "waarde", "waarde": waarde}


def vw(*termen: dict, niet: bool = False) -> dict:
    return {"termen": list(termen), "niet": niet}


def alle(*delen: dict) -> dict:
    return {"verband": "alle", "delen": list(delen)}


IW = "urn:bwb:BWBR0004770:artikel:9:lid:{}"
IW24_SLOT = "urn:bwb:BWBR0004770:id:BWBR0004770%2FHoofdstukIV%2FAfdeling2%2FArtikel24%2FLid1%2FSlottekst1"
IW24_2 = "urn:bwb:BWBR0004770:artikel:24:lid:2"
AWR13_1 = "urn:bwb:BWBR0002320:artikel:13:lid:1"
LEIDRAAD = "urn:bwb:BWBR0024096:id:BWBR0024096%2FCirculaire.divisie9%2FCirculaire.divisie9.{}"

#: Elk begrip dat het verslag noemt: de sleutel (de eerste acht tekens van zijn id in november) en zijn naam. Opgelost
#: wordt op de naam: precies één begrip in het werkgebied, niet vervangen, met die naam (zonder hoofdletters).
BEGRIPPEN: dict[str, str] = {
    "f87474ca": "bepalen van het aantal termijnen",
    "de1bae54": "aantal termijnen",
    "0337495b": "jaar",
    "11c714db": "dagtekening van het aanslagbiljet",
    "c25b97af": "bedrag van de belastingaanslag",
    "6bce8f07": "bepalen van de vervaldag bij betaling ineens",
    "08ffc11c": "vervaldag",
    "855cd256": "wettelijke betalingstermijn",
    "a9afb082": "bepalen van de vervaldag een maand na de dagtekening",
    "e48826ff": "betalingstermijn",
    "225d18a3": "bepalen van de vervaldagen van de termijnen",
    "f0a7053f": "laatste dag van de kalendermaand",
    "27426263": "bepalen van het termijnbedrag",
    "cbc694db": "termijnbedrag",
    "d23d063b": "bepalen van de wijze van uitbetaling",
    "ef13d661": "wijze van uitbetaling",
    "82165e28": "drempel voor uitbetaling in één keer",
    "ef9a1c46": "bepalen van het tijdstip van verrekening",
    "6334736f": "tijdstip van verrekening",
    "fb9f3866": "bevoegdheid tot verrekening vóór het verstrijken van de betalingstermijn",
}

#: Elke markering die het verslag noemt: de sleutel (de eerste twaalf tekens van haar id in november), de bepaling
#: waarvan ze is, haar klasse en haar letterlijke tekst. Opgelost wordt op die drie: precies één actuele markering.
MARKERINGEN: dict[str, tuple[str, str, str]] = {
    # R1: het aantal termijnen
    "1cb47880a331": (IW.format(5), "Afleidingsregel", "zoveel gelijke termijnen als er na de maand, die in de "
                     "dagtekening van het aanslagbiljet is vermeld, nog maanden van het jaar overblijven"),
    "e65b6e0f8d78": (IW.format(6), "Afleidingsregel", "zoveel gelijke termijnen als er met inbegrip van de maand die in "
                     "de dagtekening van het aanslagbiljet is vermeld, nog maanden van het jaar overblijven"),
    "747ecbc0a10e": (IW.format(7), "Afleidingsregel", "zoveel gelijke termijnen als er maanden van het jaar zijn"),
    "02c651028863": (IW.format(6), "Voorwaarde", "die een uit te betalen bedrag behelst"),
    # R2: betaling ineens
    "8263fa226caa": (IW.format(1), "Afleidingsregel", "invorderbaar zes weken na de dagtekening van het aanslagbiljet"),
    "1d46b64dc6aa": (IW.format(5), "Afleidingsregel", "vindt het eerste lid toepassing"),
    # R3: een maand na de dagtekening (beleid)
    "398711121c90": (LEIDRAAD.format(5), "Afleidingsregel", "Als de dagtekening van het aanslagbiljet valt op een andere "
                     "dag dan de laatste dag van de kalendermaand, vervalt de termijn een maand later (bij een "
                     "betalingstermijn van een maand) op de dag die hetzelfde nummer heeft als dat van de dagtekening."),
    # R4: de vervaldagen van de termijnen
    "e9f2f0428ec5": (IW.format(5), "Afleidingsregel", "De eerste termijn vervalt één maand na de dagtekening van het "
                     "aanslagbiljet en elk van de volgende termijnen telkens een maand later"),
    "c8429eaa55cb": (IW.format(6), "Afleidingsregel", "De eerste termijn vervalt aan het eind van de maand van de "
                     "dagtekening van het aanslagbiljet en elk van de volgende termijnen telkens een maand later"),
    "8cfe37e92e8d": (IW.format(7), "Afleidingsregel", "De eerste termijn vervalt aan het eind van de eerste maand van het "
                     "jaar waarover de voorlopige aanslag is vastgesteld en elk van de volgende termijnen telkens een "
                     "maand later"),
    # R5: het termijnbedrag
    "52525d2b22c8": (IW.format(5), "Afleidingsregel", "gelijke termijnen"),
    "264c4001bc2d": (IW.format(6), "Afleidingsregel", "gelijke termijnen"),
    "d963056fc488": (IW.format(7), "Afleidingsregel", "gelijke termijnen"),
    "70ca61bc3d45": (LEIDRAAD.format(3), "Variabele en variabelewaarde", "het maandelijks termijnbedrag"),
    "dc43143ba8c4": (AWR13_1, "Variabele en variabelewaarde", "een positief bedrag"),
    "6eec78b767f3": (IW.format(6), "Variabele en variabelewaarde", "een uit te betalen bedrag"),
    # R6: de wijze van uitbetaling (beleid)
    "0fb9888eeb85": (LEIDRAAD.format(3), "Afleidingsregel", "In dat geval worden de voorlopige teruggaven in één keer "
                     "uitbetaald"),
    "d7d4d9913a3d": (LEIDRAAD.format(3), "Voorwaarde", "als het maandelijks termijnbedrag niet groter is dan € 49 per "
                     "maand"),
    "9735579d6282": (LEIDRAAD.format(3), "Voorwaarde", "indien een derde aanspraak maakt op een voorlopige teruggaaf "
                     "ingevolge een gelegd derdenbeslag"),
    "3f1c4b922310": (LEIDRAAD.format(3), "Variabele en variabelewaarde", "één keer"),
    "f6df5e32bb29": (LEIDRAAD.format(3), "Variabele en variabelewaarde", "maandelijkse termijnen"),
    # R7: het tijdstip van verrekening
    "43f4f3f1798d": (IW24_SLOT, "Afleidingsregel", "In afwijking van artikel 4:93, derde lid, van de Algemene wet "
                     "bestuursrecht geldt als tijdstip van verrekening de dagtekening van het aanslagbiljet waaruit van "
                     "het te betalen bedrag blijkt."),
    "c5d1c19d1503": (IW24_SLOT, "Afleidingsregel", "In afwijking van de vorige volzin geldt met betrekking tot een "
                     "verrekening van een termijn van een voorlopige aanslag als bedoeld in artikel 9, zesde en zevende "
                     "lid, als tijdstip van verrekening het tijdstip waarop de desbetreffende termijn vervalt."),
    "e41c96f34c84": (IW24_SLOT, "Variabele en variabelewaarde", "de dagtekening van het aanslagbiljet waaruit van het te "
                     "betalen bedrag blijkt"),
    # R8: verrekening vóór het verstrijken van de termijn
    "0f01cda739e9": (IW24_2, "Rechtsbetrekking", "De verrekening is ook mogelijk"),
    "f2f5a4beb58e": (IW24_2, "Voorwaarde", "ingeval de termijn, bedoeld in artikel 9, nog niet is verstreken"),
    "4c520bdbace7": (IW24_2, "Voorwaarde", "indien het betreft belastingaanslagen als bedoeld in artikel 9, vijfde en "
                     "zevende lid"),
    "f9e23c7cf2d6": (IW24_2, "Voorwaarde", "belastingaanslagen die op dezelfde belasting en hetzelfde tijdvak betrekking "
                     "hebben"),
}


AKKOORD_TEAM = ("In het logboek {status} door de jurist en de gegevensspecialist. In Lex gaat de regel door de poort: "
                "elk geval vraagt een beoordeeld voorbeeld (activiteit 4, nog niet gedaan).")

#: Contract v2 (ADR-021): een uitkomst en een voorwaarde bestaan uit termen (begrip, woord, waarde). Wat het verslag in
#: vrije tekst zegt en nog geen begrip heeft (het tellen van maanden, de soort aanslag, derdenbeslag), staat in de
#: `uitleg`, woordelijk zoals het team het schreef, en niet als verzonnen begrip: de jurist maakt er in Lex termen van.
#: Een geval zonder uitdrukbare uitkomst blijft leeg; de poort vraagt hem dan (`uitkomst_ontbreekt`).
REGELS: list[dict] = [
    {
        "sleutel": "R1",
        "toelichting": "Onderste regel. Er is geen operatorbegrip voor het tellen van de maanden (open punt). De "
                       "voorwaarden van lid 5 volgen lezing C van art. 72 Mijnbouwwet (open punt K1).",
        "status_team": "geaccordeerd",
        "uitleg": "Lid 5: bij een voorlopige aanslag in de inkomstenbelasting of de vennootschapsbelasting, een "
                  "voorlopige conserverende aanslag, of via art. 72 Mijnbouwwet een voorlopige aanslag winstaandeel "
                  "(lezing C), met de dagtekening van het aanslagbiljet in het jaar en een bedrag dat niet negatief "
                  "is: het aantal maanden van het jaar dat overblijft na de maand van de dagtekening. Lid 6: bij een "
                  "aanslag als bedoeld in lid 5 die een uit te betalen bedrag behelst, met de dagtekening in het jaar: "
                  "het aantal maanden van het jaar dat overblijft, met inbegrip van de maand van de dagtekening. Lid "
                  "7: bij een dagtekening vóór het jaar (elke voorlopige aanslag): het aantal maanden van het jaar.",
        "inhoud": {"soort": "rekenregel", "regelbegrip_id": "b:f87474ca", "uitvoer_begrip_id": "b:de1bae54",
                   "lidwoord": "het", "gevallen": [{"label": "lid 5"}, {"label": "lid 6"}, {"label": "lid 7"}]},
        "passages": ["1cb47880a331", "e65b6e0f8d78", "747ecbc0a10e", "02c651028863"],
    },
    {
        "sleutel": "R2",
        "toelichting": "Volgt op R1 en sluit R4 uit: alleen bij geen termijnen, of niet meer dan één termijn. Een "
                       "aanslag van lid 6 met één termijn valt níét terug op lid 1 (keuze K6).",
        "status_team": "geaccordeerd",
        "uitleg": "Als de aanslag niet in termijnen invorderbaar is, of de termijnregeling niet tot meer dan één "
                  "termijn leidt: de vervaldag ligt de wettelijke betalingstermijn na de dagtekening van het "
                  "aanslagbiljet.",
        "inhoud": {"soort": "rekenregel", "regelbegrip_id": "b:6bce8f07", "uitvoer_begrip_id": "b:08ffc11c",
                   "gevallen": [{"uitkomst": [b("855cd256"), w("na"), b("11c714db")]}]},
        "passages": ["8263fa226caa", "1d46b64dc6aa"],
    },
    {
        "sleutel": "R3",
        "toelichting": "Beleidsregel (Leidraad Invordering 2008, 9.5). Levert de eerste vervaldag voor geval lid 5 van "
                       "R4. De betalingstermijn is één maand (parameterwaarde).",
        "status_team": "geaccordeerd als beleidsregel",
        "uitleg": "Als de dagtekening van het aanslagbiljet niet op de laatste dag van de kalendermaand valt: de "
                  "vervaldag ligt de betalingstermijn na de dagtekening.",
        "inhoud": {"soort": "rekenregel", "regelbegrip_id": "b:a9afb082", "uitvoer_begrip_id": "b:08ffc11c",
                   "gevallen": [{"uitkomst": [b("e48826ff"), w("na"), b("11c714db")]}]},
        "passages": ["398711121c90"],
    },
    {
        "sleutel": "R4",
        "toelichting": "De vervaldag is hier een kenmerk van de termijn. Een termijn heeft in de wet geen volgnummer; de "
                       "regel gebruikt er ook geen. Geval lid 5 volgt R3. \"Eind van de maand\" is de laatste dag van "
                       "de kalendermaand (keuze K7).",
        "status_team": "geaccordeerd",
        "uitleg": "Lid 5: de eerste vervaldag een maand na de dagtekening van het aanslagbiljet (Leidraad 9.5), en "
                  "daarna telkens een maand later, totdat er evenveel vervaldagen zijn als het aantal termijnen. Lid "
                  "6: de eerste vervaldag op de laatste dag van de kalendermaand van de maand van de dagtekening, en "
                  "daarna telkens een maand later. Lid 7: de eerste vervaldag op de laatste dag van de kalendermaand "
                  "van de eerste maand van het jaar, en daarna telkens een maand later.",
        "inhoud": {"soort": "rekenregel", "regelbegrip_id": "b:225d18a3", "uitvoer_begrip_id": "b:08ffc11c",
                   "gevallen": [{"label": "lid 5"}, {"label": "lid 6"}, {"label": "lid 7"}]},
        "passages": ["e9f2f0428ec5", "c8429eaa55cb", "8cfe37e92e8d"],
    },
    {
        "sleutel": "R5",
        "toelichting": "Het termijnbedrag is zonder teken: met teken wordt het termijnbedrag van een teruggaaf negatief, "
                       "en voldoet het in R6 altijd aan \"ten hoogste € 49\". De wet noemt het bedrag per termijn zelf "
                       "niet; de uitvoer rust op het termijnbedrag in Leidraad 9.3.",
        "status_team": "geaccordeerd (na herindiening)",
        "uitleg": "Lid 5: bij een positief bedrag (art. 13 lid 1 AWR); lid 6: bij een uit te betalen bedrag; lid 7: "
                  "als het aantal termijnen volgens art. 9 lid 7 is bepaald. Telkens het bedrag van de "
                  "belastingaanslag zonder teken, gedeeld door het aantal termijnen.",
        "inhoud": {"soort": "rekenregel", "regelbegrip_id": "b:27426263", "uitvoer_begrip_id": "b:cbc694db",
                   "lidwoord": "het",
                   "gevallen": [{"label": f"lid {lid}", "uitkomst": [b("c25b97af"), w("gedeeld_door"), b("de1bae54")]}
                                for lid in (5, 6, 7)]},
        "passages": ["52525d2b22c8", "264c4001bc2d", "d963056fc488", "70ca61bc3d45", "dc43143ba8c4", "6eec78b767f3"],
    },
    {
        "sleutel": "R6",
        "toelichting": "Beleidsregel (Leidraad Invordering 2008, 9.3). De wijze van uitbetaling kent twee waarden; volgens "
                       "Leidraad 9.3 is die lijst volledig. De drempel is € 49 per maand (parameterwaarde).",
        "status_team": "geaccordeerd als beleidsregel (na herindiening)",
        "uitleg": "In één keer: bij een voorlopige teruggaaf, met een termijnbedrag van ten hoogste de drempel, en "
                  "zonder derdenbeslag. Anders in maandelijkse termijnen.",
        "inhoud": {"soort": "beslisregel", "regelbegrip_id": "b:d23d063b", "uitvoer_begrip_id": "b:ef13d661",
                   "gevallen": [
                       {"label": "in één keer", "uitkomst": [v("in één keer")],
                        "voorwaarden": alle(vw(b("cbc694db"), w("ten_hoogste"), b("82165e28")))},
                       {"label": "anders", "uitkomst": [v("in maandelijkse termijnen")],
                        "voorwaarden": alle(vw(b("cbc694db"), w("groter_dan"), b("82165e28")))},
                   ]},
        "passages": ["0fb9888eeb85", "d7d4d9913a3d", "9735579d6282", "3f1c4b922310", "f6df5e32bb29"],
    },
    {
        "sleutel": "R7",
        "toelichting": "Rij 2 gaat voor (de uitzondering_op van volzin 7 op volzin 6). Geval rij 2 volgt de keuze K4 (ook "
                       "een positieve aanslag van lid 7), geval rij 1 de keuze K5.",
        "status_team": "geaccordeerd",
        "uitleg": "Rij 2: bij een termijn van een voorlopige aanslag als bedoeld in art. 9 lid 6 of 7, ook een "
                  "positieve aanslag van lid 7: de vervaldag van die termijn. Rij 1, in de andere gevallen: de "
                  "dagtekening van de aanslag waaruit het te betalen bedrag blijkt.",
        "inhoud": {"soort": "rekenregel", "regelbegrip_id": "b:ef9a1c46", "uitvoer_begrip_id": "b:6334736f",
                   "lidwoord": "het",
                   "gevallen": [{"label": "rij 2", "uitkomst": [b("08ffc11c")]},
                                {"label": "rij 1", "uitkomst": [b("11c714db")]}]},
        "passages": ["43f4f3f1798d", "c5d1c19d1503", "e41c96f34c84"],
    },
    {
        "sleutel": "R8",
        "toelichting": "Het team wees R8 af als afleidingsregel omdat art. 24 lid 2 een bevoegdheid geeft. Volgens de "
                       "methode is het een beslisregel (M-3b-0, plan §10 punt 7), op de Rechtsbetrekking. Het "
                       "regelbegrip is bij de import als concept gemaakt en wacht op de gegevensspecialist.",
        "status_team": "afgewezen als afleidingsregel",
        "regelbegrip": "bepalen van de bevoegdheid tot verrekening vóór het verstrijken van de betalingstermijn",
        "uitleg": "Aanwezig als de termijn, bedoeld in artikel 9, nog niet is verstreken, en het niet een "
                  "belastingaanslag als bedoeld in artikel 9, vijfde of zevende lid, betreft, of de "
                  "belastingaanslagen betrekking hebben op dezelfde belasting en hetzelfde tijdvak.",
        "inhoud": {"soort": "beslisregel", "regelbegrip_id": "regelbegrip:R8", "uitvoer_begrip_id": "b:fb9f3866",
                   "gevallen": [{"uitkomst": [v("aanwezig")]}]},
        "passages": ["0f01cda739e9", "f2f5a4beb58e", "4c520bdbace7", "f9e23c7cf2d6"],
    },
]


def regel(sleutel: str) -> dict:
    return {"soort": "regel", "id": f"regel:{sleutel}"}


def geval(sleutel: str, label: str) -> dict:
    return {"soort": "geval", "id": f"regel:{sleutel}", "geval": label}


def lezing(label: str, omschrijving: str) -> dict:
    return {"label": label, "omschrijving": omschrijving}


def toets(bronsoort: str, omschrijving: str) -> dict:
    return {"bronsoort": bronsoort, "omschrijving": omschrijving}


#: De open punten van §4. Een keuze draagt `keuze`: de lezing die de jurist van het team koos en waarom.
OPEN_PUNTEN: list[dict] = [
    {"sleutel": "K1", "soort": "interpretatiekeuze",
     "vraag": "Hoe werkt \"met overeenkomstige toepassing van … de Invorderingswet 1990\" in art. 72 Mijnbouwwet door "
              "op de termijnen van een voorlopige aanslag winstaandeel?",
     "hangt_aan": [geval("R1", "lid 5"), regel("R8")],
     "lezingen": [lezing("A", "Het winstaandeel geldt als vennootschapsbelasting."),
                  lezing("B", "Lid 5 en 6 van art. 9 gelden niet voor het winstaandeel."),
                  lezing("C", "Het winstaandeel is de belasting waarop de aanslag rust; \"dezelfde belasting\" in art. "
                              "24 lid 2 is winstaandeel met winstaandeel.")],
     "te_toetsen": [toets("wetsgeschiedenis", "de memorie van toelichting bij art. 72 Mijnbouwwet"),
                    toets("jurisprudentie", "rechtspraak over art. 72 Mijnbouwwet")],
     "keuze": ("C", "Lezing A en B zijn verworpen. Niet getoetst aan de memorie van toelichting of aan rechtspraak.")},
    {"sleutel": "K2", "soort": "interpretatiekeuze",
     "vraag": "Valt een aanslag van art. 9 lid 6 onder \"het vijfde lid\" in art. 24 lid 2?",
     "hangt_aan": [regel("R8")],
     "lezingen": [lezing("A", "Ja: een aanslag van lid 6 is een aanslag als bedoeld in lid 5."),
                  lezing("B", "Nee: art. 24 lid 2 noemt alleen het vijfde en zevende lid.")],
     "keuze": ("A", "Een aanslag van lid 6 valt onder art. 24 lid 2.")},
    {"sleutel": "K3", "soort": "interpretatiekeuze",
     "vraag": "Welk tijdvak is \"hetzelfde tijdvak\"?",
     "hangt_aan": [regel("R8"), regel("R1")],
     "lezingen": [lezing("A", "Het jaar waarover de aanslag is vastgesteld; jaar is een soort van tijdvak."),
                  lezing("B", "Een ander tijdvak dan het jaar van de aanslag.")],
     "keuze": ("A", "Het tijdvak is het jaar waarover de aanslag is vastgesteld; jaar is een soort van tijdvak.")},
    {"sleutel": "K4", "soort": "interpretatiekeuze",
     "vraag": "Geldt rij 2 van R7 (de vervaldag van de termijn) ook voor een positieve aanslag van art. 9 lid 7?",
     "hangt_aan": [geval("R7", "rij 2")],
     "lezingen": [lezing("A", "Ja, ook voor een positieve aanslag van lid 7."),
                  lezing("B", "Nee, alleen voor een aanslag van lid 6.")],
     "keuze": ("A", "R7 rij 2 geldt ook voor een positieve aanslag van lid 7.")},
    {"sleutel": "K5", "soort": "interpretatiekeuze",
     "vraag": "Welke aanslag wijst \"te betalen bedrag\" in art. 24 lid 1 aan?",
     "hangt_aan": [geval("R7", "rij 1")],
     "lezingen": [lezing("A", "De aanslag met het te innen bedrag."),
                  lezing("B", "De aanslag met het uit te betalen bedrag.")],
     "keuze": ("A", "\"Te betalen bedrag\" in art. 24 lid 1 wijst de aanslag met het te innen bedrag aan.")},
    {"sleutel": "K6", "soort": "interpretatiekeuze",
     "vraag": "Valt een aanslag van art. 9 lid 6 met één termijn terug op lid 1?",
     "hangt_aan": [regel("R2"), geval("R1", "lid 6")],
     "lezingen": [lezing("A", "Nee: de vervaldag volgt uit lid 6."),
                  lezing("B", "Ja: zoals bij lid 5 volzin 3 geldt dan lid 1.")],
     "keuze": ("A", "Lid 6 met één termijn valt niet terug op lid 1.")},
    {"sleutel": "K7", "soort": "interpretatiekeuze",
     "vraag": "Wat is \"eind van de maand\", ook bij \"telkens een maand later\"?",
     "hangt_aan": [geval("R4", "lid 6"), geval("R4", "lid 7")],
     "lezingen": [lezing("A", "De laatste dag van de kalendermaand; telkens een maand later valt weer op de laatste "
                              "dag van de volgende maand."),
                  lezing("B", "Telkens een maand later valt op dezelfde dagtekening van de volgende maand.")],
     "te_toetsen": [toets("beleid", "bevestiging in de Leidraad Invordering 2008")],
     "keuze": ("A", "\"Eind van de maand\" is de laatste kalenderdag, ook bij \"telkens een maand later\". Beleid moet "
                    "dat bevestigen.")},
    {"sleutel": "U1", "soort": "ontbrekend_uitvoeringsbeleid",
     "vraag": "Leidraad 9.1 legt de enige of laatste termijn op 31 december; in het praktijkvoorbeeld schuift de laatste "
              "termijn dan van 15 naar 31 december.",
     "hangt_aan": [regel("R4")],
     "toelichting": "Leidraad 9.1 staat als context in het werkgebied en is niet geannoteerd, dus draagt ze geen regel.",
     "te_toetsen": [toets("beleid", "Leidraad Invordering 2008, 9.1")]},
    {"sleutel": "U2", "soort": "ontbrekend_uitvoeringsbeleid",
     "vraag": "Wat is het tijdstip van verrekening bij uitbetaling in één keer?",
     "hangt_aan": [regel("R6"), regel("R7")],
     "te_toetsen": [toets("beleid", "Leidraad Invordering 2008")]},
    {"sleutel": "U3", "soort": "ontbrekend_uitvoeringsbeleid",
     "vraag": "Hoe wordt het termijnbedrag afgerond, en waar landt het restant?",
     "hangt_aan": [regel("R5")],
     "te_toetsen": [toets("beleid", "Leidraad Invordering 2008")]},
    {"sleutel": "U4", "soort": "ontbrekend_uitvoeringsbeleid",
     "vraag": "Welke vervaldagen gelden bij een dagtekening op de 29e tot en met de 31e, en welke laatste dag bij "
              "\"telkens een maand later\"?",
     "hangt_aan": [regel("R3"), regel("R4")],
     "toelichting": "De laatste dag van de maand staat alleen in de rekenvoorbeelden van de Leidraad; voor een "
                    "dagtekening op de 29e tot en met de 31e geeft de bron geen uitkomst.",
     "te_toetsen": [toets("beleid", "Leidraad Invordering 2008, 9.5")]},
    {"sleutel": "U5", "soort": "ontbrekend_uitvoeringsbeleid",
     "vraag": "In welk tijdvak geldt de drempel van € 49 per maand?",
     "hangt_aan": [regel("R6")],
     "te_toetsen": [toets("beleid", "Leidraad Invordering 2008, 9.3")]},
    {"sleutel": "U6", "soort": "ontbrekend_uitvoeringsbeleid",
     "vraag": "Wat zegt Leidraad 24.3 over de verrekening?",
     "hangt_aan": [regel("R7")],
     "toelichting": "Leidraad 24.3 is niet gelezen.",
     "te_toetsen": [toets("beleid", "Leidraad Invordering 2008, 24.3")]},
    {"sleutel": "O1", "soort": "onderzoekspunt",
     "vraag": "Is het citaat van Leidraad 9.5 en 9.3 gelijk aan de officiële tekst?",
     "hangt_aan": [regel("R3"), regel("R6")],
     "toelichting": "De bronlezer leest geen Leidraad-onderdelen; R3 en R6 zijn alleen tegen de graaf getoetst.",
     "te_toetsen": [toets("beleid", "de officiële tekst van Leidraad Invordering 2008, 9.3 en 9.5")]},
    {"sleutel": "O2", "soort": "onderzoekspunt",
     "vraag": "Geldt de wettelijke betalingstermijn van zes weken ook in de toestanden tussen 1 januari 2025 en "
              "1 oktober 2026?",
     "hangt_aan": [regel("R2")],
     "toelichting": "De zes weken zijn vastgesteld in de toestanden van 1 januari 2025 en 1 oktober 2026 van art. 9 "
                    "lid 1 Invorderingswet 1990; de toestanden daartussen zijn niet gelezen.",
     "te_toetsen": [toets("wettekst", "de toestanden van art. 9 lid 1 Invorderingswet 1990 tussen 1 januari 2025 en "
                                      "1 oktober 2026")]},
    {"sleutel": "G1", "soort": "gat_in_de_annotatie",
     "vraag": "Er is geen gemarkeerde formulering voor de operatoren tellen van maanden, tijdsduur na tijdstip en "
              "gedeeld door.",
     "hangt_aan": [regel("R1"), regel("R2"), regel("R3"), regel("R4"), regel("R5")],
     "toelichting": "Zonder formulering wordt een operator geen begrip; de regeltekst noemt de bewerking (gat A2 uit "
                    "het plan)."},
    {"sleutel": "G2", "soort": "gat_in_de_annotatie",
     "vraag": "Geval lid 7 van R5 heeft geen invoer voor het bedrag: de tekst heeft er geen formulering voor.",
     "hangt_aan": [geval("R5", "lid 7")]},
    {"sleutel": "G3", "soort": "gat_in_de_annotatie",
     "vraag": "De voorwaarde van geval rij 2 van R7 (lid 6 en lid 7) is niet als eigen markering gelegd.",
     "hangt_aan": [geval("R7", "rij 2")]},
    {"sleutel": "G4", "soort": "gat_in_de_annotatie",
     "vraag": "Een uitzondering_op naar Awb 4:93 lid 3 kan niet: dat lid staat als context in de selectie en heeft "
              "geen elementen.",
     "hangt_aan": [regel("R7")]},
]

#: De parameterwaarden uit het verslag. Het tijdvak staat er niet bij, omdat het verslag het niet vaststelde.
PARAMETERWAARDEN: list[dict] = [
    {"parameter_begrip_id": "b:855cd256", "waarde": "6", "eenheid": "weken", "element_id": "e:8263fa226caa",
     "getoetst": "Vastgesteld in de toestanden van 1 januari 2025 en 1 oktober 2026 van art. 9 lid 1 Invorderingswet "
                 "1990; de toestanden daartussen zijn niet gelezen."},
    {"parameter_begrip_id": "b:e48826ff", "waarde": "1", "eenheid": "maand", "element_id": "e:398711121c90",
     "getoetst": "Leidraad Invordering 2008, 9.5; alleen tegen de graaf getoetst."},
    {"parameter_begrip_id": "b:82165e28", "waarde": "49", "eenheid": "euro per maand", "element_id": "e:d7d4d9913a3d",
     "getoetst": "Leidraad Invordering 2008, 9.3; het tijdvak waarin de waarde geldt, is niet vastgesteld."},
]


# --- oplossen ------------------------------------------------------------------------------------------------------

class ImportFout(Exception):
    pass


def _gewoon(tekst: str) -> str:
    """Tekst zoals ze vergeleken wordt: witruimte samengevoegd, zonder hoofdletters."""
    return " ".join((tekst or "").split()).casefold()


def _een(treffers: list[str], wat: str) -> str:
    if len(treffers) != 1:
        raise ImportFout(f"{wat}: {'niet gevonden' if not treffers else f'{len(treffers)} treffers'}.")
    return treffers[0]


def begrip_van(sleutel: str, begrippen: list[dict[str, Any]]) -> str:
    """De id van het begrip achter een sleutel uit het verslag: op naam, precies één, niet vervangen."""
    if sleutel not in BEGRIPPEN:
        raise ImportFout(f"Begrip {sleutel!r} staat niet in BEGRIPPEN.")
    naam = BEGRIPPEN[sleutel]
    return _een([x["id"] for x in begrippen if x.get("status") != "vervangen"
                 and _gewoon(x["inhoud"]["naam"]) == _gewoon(naam)], f"Begrip {sleutel} ({naam!r})")


def markering_van(sleutel: str, elementen: list[dict[str, Any]]) -> str:
    """De id van de markering achter een sleutel uit het verslag: op bepaling, klasse en letterlijke tekst."""
    if sleutel not in MARKERINGEN:
        raise ImportFout(f"Markering {sleutel!r} staat niet in MARKERINGEN.")
    bron, klasse, tekst = MARKERINGEN[sleutel]
    return _een([x["id"] for x in elementen if x["eigenaar_iri"] == bron and x["klasse"] == klasse
                 and _gewoon(x["tekst"]) == _gewoon(tekst)], f"Markering {sleutel} ({klasse}, {tekst[:60]!r})")


def oplosser(begrippen: list[dict[str, Any]], elementen: list[dict[str, Any]],
             extra: dict[str, str]) -> Callable[[Any], Any]:
    """Vervangt elke "b:<sleutel>" en "e:<sleutel>" door de id die erbij hoort, en "regelbegrip:…"/"regel:…" uit
    `extra`."""
    def los(waarde: Any) -> Any:
        if isinstance(waarde, dict):
            return {k: los(v) for k, v in waarde.items()}
        if isinstance(waarde, list):
            return [los(v) for v in waarde]
        if isinstance(waarde, str):
            if waarde.startswith("b:"):
                return begrip_van(waarde[2:], begrippen)
            if waarde.startswith("e:"):
                return markering_van(waarde[2:], elementen)
            if waarde.startswith(("regelbegrip:", "regel:")):
                if waarde not in extra:
                    raise ImportFout(f"{waarde} is nog niet aangemaakt.")
                return extra[waarde]
        return waarde
    return los


def regel_aanmaak(r: dict) -> dict:
    """Het verzoek voor `POST …/regels`, met de korte id's nog erin."""
    waar = f"§2, {r['sleutel']}"
    toelichting = " ".join([SLEUTEL.format(r["sleutel"]), HERKOMST.format(bron=BRON, waar=waar),
                            AKKOORD_TEAM.format(status=r["status_team"]) if r["status_team"].startswith("geaccordeerd")
                            else f"In het logboek {r['status_team']}.", r["toelichting"]])
    return {"inhoud": {**r["inhoud"], "uitleg": r["uitleg"], "toelichting": toelichting},
            "element_ids": [f"e:{e}" for e in r["passages"]], "herkomst": "import"}


def open_punt_aanmaak(p: dict) -> dict:
    toelichting = " ".join(x for x in [SLEUTEL.format(p["sleutel"]), HERKOMST.format(bron=BRON, waar="§4"),
                                       p.get("toelichting", "")] if x)
    inhoud = {"soort": p["soort"], "vraag": p["vraag"], "hangt_aan": p["hangt_aan"],
              "lezingen": p.get("lezingen", []), "te_toetsen": p.get("te_toetsen", []), "toelichting": toelichting}
    return {"inhoud": inhoud, "herkomst": "import"}


def besluit_van(p: dict) -> dict | None:
    if "keuze" not in p:
        return None
    gekozen, waarom = p["keuze"]
    return {"gekozen": gekozen,
            "motivering": f"Keuze van de jurist van het team, overgenomen uit het logboek van 19 november 2026 ({BRON}, "
                          f"§4): {waarom}"}


def regelbegrip_aanmaak(r: dict) -> dict:
    return {"inhoud": {"naam": r["regelbegrip"],
                       "context": f"Het regelbegrip van {r['sleutel']}, gemaakt bij de import van de afleidingsregels "
                                  f"van het team ({BRON}). Het rust op de Rechtsbetrekking van art. 24 lid 2 "
                                  "Invorderingswet 1990, die al de uitvoer aanduidt."},
            "element_ids": [f"e:{r['passages'][0]}"], "rol": "context"}


def heeft_sleutel(tekst: str, sleutel: str) -> bool:
    return (tekst or "").startswith(SLEUTEL.format(sleutel))


# --- uitvoeren -----------------------------------------------------------------------------------------------------

class Bff(Protocol):
    def __call__(self, methode: str, pad: str, body: Any = None) -> tuple[int, Any]: ...


@dataclass
class Verslag:
    gemaakt: dict[str, list[str]] = field(default_factory=lambda: {"regelbegrip": [], "regel": [], "open_punt": [],
                                                                     "keuze": [], "parameterwaarde": []})
    bestond: dict[str, list[str]] = field(default_factory=lambda: {"regelbegrip": [], "regel": [], "open_punt": [],
                                                                     "keuze": [], "parameterwaarde": []})

    def regels(self) -> list[str]:
        return [f"{soort}: {len(self.gemaakt[soort])} nieuw, {len(self.bestond[soort])} bestond al"
                for soort in self.gemaakt]


def _ok(status: int, data: Any, wat: str) -> Any:
    if status >= 300:
        melding = data.get("detail", data) if isinstance(data, dict) else data
        raise ImportFout(f"{wat}: {status} {json.dumps(melding, ensure_ascii=False)[:600]}")
    return data


def werkgebied_id(bff: Bff, naam: str) -> str:
    data = _ok(*bff("GET", "/api/werkgebieden?q=" + urllib.parse.quote(naam)), "Werkgebieden lezen")
    treffers = [w for w in data["werkgebieden"] if w["naam"] == naam]
    if len(treffers) != 1:
        raise ImportFout(f"Werkgebied {naam!r}: {len(treffers)} treffers.")
    return treffers[0]["id"]


def _proef(begrippen: list[dict[str, Any]], elementen: list[dict[str, Any]], log: Callable[[str], None]) -> None:
    """Lost alles op wat al kan: een sleutel zonder eenduidige treffer stopt de import voor er iets geschreven is."""
    proef = oplosser(begrippen, elementen, {f"regelbegrip:{r['sleutel']}": "-" for r in REGELS if "regelbegrip" in r}
                     | {f"regel:{r['sleutel']}": "-" for r in REGELS})
    for r in REGELS:
        proef(regel_aanmaak(r))
        if "regelbegrip" in r:
            proef(regelbegrip_aanmaak(r))
    for p in OPEN_PUNTEN:
        proef(open_punt_aanmaak(p))
    for w in PARAMETERWAARDEN:
        proef(w)
    log(f"Alle id's opgelost: {len(REGELS)} regels, {len(OPEN_PUNTEN)} open punten, "
        f"{len(PARAMETERWAARDEN)} parameterwaarden.")


def _regelbegrippen(bff: Bff, wg: str, uitvoeren: bool, v: Verslag, begrippen: list[dict[str, Any]],
                    elementen: list[dict[str, Any]], extra: dict[str, str]) -> None:
    for r in REGELS:
        if "regelbegrip" not in r:
            continue
        al = [x for x in begrippen if x["inhoud"]["naam"] == r["regelbegrip"] and x["status"] != "vervangen"]
        if al:
            extra[f"regelbegrip:{r['sleutel']}"] = al[0]["id"]
            v.bestond["regelbegrip"].append(r["regelbegrip"])
            continue
        v.gemaakt["regelbegrip"].append(r["regelbegrip"])
        if uitvoeren:
            los = oplosser(begrippen, elementen, extra)
            nieuw = _ok(*bff("POST", f"{wg}/begrippen", los(regelbegrip_aanmaak(r))), f"Regelbegrip {r['sleutel']}")
            extra[f"regelbegrip:{r['sleutel']}"] = nieuw["id"]
            begrippen.append(nieuw)
        else:
            extra[f"regelbegrip:{r['sleutel']}"] = "(nieuw)"


def _regels(bff: Bff, wg: str, uitvoeren: bool, v: Verslag, regels: list[dict[str, Any]],
            begrippen: list[dict[str, Any]], elementen: list[dict[str, Any]], extra: dict[str, str],
            log: Callable[[str], None]) -> None:
    for r in REGELS:
        al = [x for x in regels if heeft_sleutel(x["inhoud"].get("toelichting", ""), r["sleutel"])]
        if al:
            extra[f"regel:{r['sleutel']}"] = al[0]["id"]
            v.bestond["regel"].append(r["sleutel"])
            continue
        v.gemaakt["regel"].append(r["sleutel"])
        if uitvoeren:
            nieuw = _ok(*bff("POST", f"{wg}/regels", oplosser(begrippen, elementen, extra)(regel_aanmaak(r))),
                        f"Regel {r['sleutel']}")
            extra[f"regel:{r['sleutel']}"] = nieuw["id"]
        else:
            extra[f"regel:{r['sleutel']}"] = "(nieuw)"
        log(f"Regel {r['sleutel']}: {'gemaakt' if uitvoeren else 'te maken'}.")


def _open_punten(bff: Bff, wg: str, uitvoeren: bool, v: Verslag, punten: list[dict[str, Any]],
                 los: Callable[[Any], Any], log: Callable[[str], None]) -> None:
    for p in OPEN_PUNTEN:
        al = [x for x in punten if heeft_sleutel(x["inhoud"].get("toelichting", ""), p["sleutel"])]
        punt = al[0] if al else None
        if punt:
            v.bestond["open_punt"].append(p["sleutel"])
        else:
            v.gemaakt["open_punt"].append(p["sleutel"])
            if uitvoeren:
                punt = _ok(*bff("POST", f"{wg}/open-punten", los(open_punt_aanmaak(p))), f"Open punt {p['sleutel']}")
        besluit = besluit_van(p)
        if besluit is None:
            continue
        if punt and punt["status"] != "open":
            v.bestond["keuze"].append(p["sleutel"])
            continue
        v.gemaakt["keuze"].append(p["sleutel"])
        if uitvoeren and punt:
            _ok(*bff("POST", f"{wg}/open-punten/{punt['id']}/besluit", {**besluit, "verwachte_revisie": punt["revisie"]}),
                f"Keuze {p['sleutel']}")
        log(f"Open punt {p['sleutel']}: {'bestond al' if al else 'gemaakt' if uitvoeren else 'te maken'}"
            f"{', keuze ' + besluit['gekozen'] if besluit else ''}.")


def _parameterwaarden(bff: Bff, wg: str, uitvoeren: bool, v: Verslag, waarden: list[dict[str, Any]],
                      los: Callable[[Any], Any]) -> None:
    for w in PARAMETERWAARDEN:
        invoer = los(w)
        al = [x for x in waarden if x["parameter_begrip_id"] == invoer["parameter_begrip_id"]
              and x["waarde"] == invoer["waarde"] and x.get("eenheid", "") == invoer["eenheid"]]
        naam = f"{w['waarde']} {w['eenheid']}"
        if al:
            v.bestond["parameterwaarde"].append(naam)
            continue
        v.gemaakt["parameterwaarde"].append(naam)
        if uitvoeren:
            _ok(*bff("POST", f"{wg}/parameterwaarden", invoer), f"Parameterwaarde {naam}")


def importeer(bff: Bff, wid: str, uitvoeren: bool, log: Callable[[str], None] = print) -> Verslag:
    """Leest het werkgebied, lost alle id's op (vóór er iets geschreven wordt) en maakt wat er nog niet is."""
    v = Verslag()
    wg = f"/api/werkgebieden/{wid}"
    begrippen = _ok(*bff("GET", f"{wg}/begrippen"), "Begrippen lezen")["begrippen"]
    elementen = _ok(*bff("GET", f"{wg}/elementen"), "Elementen lezen")["elementen"]
    regels = _ok(*bff("GET", f"{wg}/regels"), "Regels lezen")["regels"]
    punten = _ok(*bff("GET", f"{wg}/open-punten"), "Open punten lezen")["open_punten"]
    waarden = _ok(*bff("GET", f"{wg}/parameterwaarden"), "Parameterwaarden lezen")["parameterwaarden"]
    _proef(begrippen, elementen, log)
    extra: dict[str, str] = {}
    _regelbegrippen(bff, wg, uitvoeren, v, begrippen, elementen, extra)
    _regels(bff, wg, uitvoeren, v, regels, begrippen, elementen, extra, log)
    # Na de regelbegrippen en de regels: een open punt en een parameterwaarde kunnen ernaar verwijzen.
    _open_punten(bff, wg, uitvoeren, v, punten, oplosser(begrippen, elementen, extra), log)
    _parameterwaarden(bff, wg, uitvoeren, v, waarden, oplosser(begrippen, elementen, extra))
    return v


# --- de verbinding: de BFF met een accounttoken, zoals de acceptatie-MCP -----------------------------------------------

class _GeenDoorverwijzing(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003 - de vorm van urllib
        return None


def bff_client(basis: str, token: str, timeout: float = 120) -> Bff:
    basis = basis.rstrip("/")
    if not basis.startswith("https://"):
        raise ImportFout("De basis-URL begint met https://.")
    koekjes = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(koekjes), _GeenDoorverwijzing)

    def verzoek(methode: str, pad: str, body: Any = None, formulier: dict | None = None) -> tuple[int, Any]:
        data, kop = None, {}
        if body is not None:
            data, kop = json.dumps(body).encode(), {"Content-Type": "application/json"}
        if formulier is not None:
            data, kop = urllib.parse.urlencode(formulier).encode(), {"Content-Type": "application/x-www-form-urlencoded"}
        try:
            antwoord = opener.open(urllib.request.Request(basis + pad, data=data, headers=kop, method=methode),  # noqa: S310 – basis is hierboven op https:// getoetst
                                   timeout=timeout)
        except urllib.error.HTTPError as e:
            antwoord = e
        tekst = antwoord.read().decode()
        try:
            return antwoord.status, (json.loads(tekst) if tekst else None)
        except ValueError:
            return antwoord.status, tekst

    def login() -> None:
        koekjes.clear()
        _, csrf = verzoek("GET", "/api/auth/csrf")
        verzoek("POST", "/api/auth/callback/api-token",
                formulier={"csrfToken": csrf["csrfToken"], "token": token, "callbackUrl": basis})
        if not any("session-token" in k.name for k in koekjes):
            raise ImportFout("Inloggen met het accounttoken is geweigerd.")

    def bff(methode: str, pad: str, body: Any = None) -> tuple[int, Any]:
        if not any("session-token" in k.name for k in koekjes):
            login()
        status, data = verzoek(methode, pad, body)
        if status == 401:                 # de sessie duurt een uur
            login()
            status, data = verzoek(methode, pad, body)
        return status, data

    return bff


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--uitvoeren", action="store_true", help="schrijf echt; zonder deze vlag alleen lezen en tellen")
    ap.add_argument("--werkgebied", default="", help=f"het id van het werkgebied (standaard: het werkgebied "
                                                     f"{WERKGEBIED_NAAM!r})")
    args = ap.parse_args(argv)
    basis, token = os.environ.get("WETSANALYSE_ACC_URL", ""), os.environ.get("WETSANALYSE_ACC_TOKEN", "").strip()
    if not basis or not token:
        print("Zet WETSANALYSE_ACC_URL en WETSANALYSE_ACC_TOKEN.", file=sys.stderr)
        return 2
    try:
        bff = bff_client(basis, token)
        wid = args.werkgebied or werkgebied_id(bff, WERKGEBIED_NAAM)
        verslag = importeer(bff, wid, args.uitvoeren)
    except ImportFout as e:
        print(f"Gestopt: {e}", file=sys.stderr)
        return 1
    print(("Uitgevoerd" if args.uitvoeren else "Droog (niets geschreven)") + f" in werkgebied {wid}:")
    for regel_ in verslag.regels():
        print("  " + regel_)
    return 0


if __name__ == "__main__":
    sys.exit(main())
