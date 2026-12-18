"""Het sjabloon voor uitleg ("hoe werkt X", "hoe verhoudt Y zich tot Z"): de ene plek waar het model veel schrijft.

Het model schrijft het korte antwoord, de reden per passage en de twijfel, en wijst de passages aan: per passage de
bepaling en de eerste en laatste woorden. De tekst ertussen neemt de code uit de bron (D5, ADR-010). Het model schreef
eerst elk citaat voluit, teken voor teken: dat was de meeste uitvoer van een duidingsbeurt, en een citaat dat net niet
klopte kostte een hele correctieronde. De code toetst
elke passage tegen de tekst van de aangewezen bepaling, niet tegen alles wat is opgehaald: een echte zin bij het
verkeerde artikel haalt anders de controle en staat er met een onjuiste vindplaats. De tekst die het model schreef
gaat als antwoordtekst door `verify`; aan die controle verandert hier niets.

Wat een vrij antwoord niet kent: de werkplek toont bij een sjabloon met doelen geen bronnenlijst, want de blokken
dragen de vindplaatsen. Een bepaling die de uitleg noemt zonder passage zou dus nergens herleidbaar zijn; die
gaat terug naar het model.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from typing import Any

from bronmodel.antwoord import Antwoord, Citaat, Citaten, Leemte, Toelichting, Twijfel
from bronmodel.vindplaats import vindplaats

from ..annotatie import TYPOGRAFISCH, _normaliseer, komt_letterlijk_voor
from ..grounding import _bekende_artikelen, herstel_citaten
from ..overzicht import vermeldingen
from .vullen import (Onvulbaar, Trace, artikel_in_trace, bevat, bron_rijen, iri_van_jci, met_toestand, ouders,
                     subdivisies, toestanden, verwezen_buiten_graaf, vindplaats_van)

SCHEMA: dict[str, Any] = {
    "name": "antwoord_duiding",
    "description": (
        "Rond een vraag om uitleg af: hoe iets werkt, hoe bepalingen zich verhouden, wat ze voor een geval betekenen. Roep deze "
        "tool aan nadat je de bepalingen hebt opgehaald, en schrijf geen antwoord ernaast. Jij schrijft de uitleg in eigen woorden "
        "en wijst de passages aan die haar dragen, met hun eerste en laatste woorden: schrijf het citaat niet uit, de code neemt "
        "de tekst ertussen uit wat de tools teruggaven en de werkplek toont hem met zijn vindplaats. Vind je geen bepaling die de vraag draagt, gebruik deze tool dan niet en zeg dat in tekst."),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "kort_antwoord": {"type": "string", "description": "Het antwoord op de vraag in twee tot vier zinnen, in eigen woorden en zonder citaten."},
            "onderbouwing": {
                "type": "array",
                "description": "De passages die het antwoord dragen, ten minste één. Elke bepaling die je noemt staat hierin.",
                "items": {
                    "type": "object",
                    "properties": {
                        "bepaling": {"type": "string", "description": "De iri van de bepaling uit het toolresultaat."},
                        "van": {"type": "string", "description": "De eerste drie tot acht woorden van de passage, letterlijk uit de tekst van één lid of onderdeel. Leeg: vanaf het begin van die tekst."},
                        "tot": {"type": "string", "description": "De laatste drie tot acht woorden van de passage, letterlijk, in dezelfde tekst na `van`. Leeg: tot het eind van die tekst."},
                        "waarom": {"type": "string", "description": "Eén zin: wat deze passage bijdraagt aan het antwoord."},
                    },
                    "required": ["bepaling", "van", "tot", "waarom"],
                    "additionalProperties": False,
                },
            },
            "twijfel": {"type": "array", "items": {"type": "string"},
                        "description": "Aannames, interpretatiekeuzes en wat de opgehaalde tekst open laat, elk als één punt. Leeg als die er niet zijn."},
        },
        "required": ["kort_antwoord", "onderbouwing", "twijfel"],
        "additionalProperties": False,
    },
}


def _lex(tekst: Any, trace: Trace) -> str:
    """Tekst van het model. Een bijna-letterlijk citaat erin wordt letterlijk, net als in een vrij antwoord: anders
    kost dat een hele correctieronde. De rest blijft van `verify`."""
    return herstel_citaten(str(tekst or "").strip(), trace)[0]


logger = logging.getLogger("graph_qa.orchestrator")

#: Zo lang mag een passage zonder `van` en `tot` zijn: een heel lid of onderdeel. Daarboven wijst het model een stuk aan.
MAX_HELE_TEKST = 600


#: Het valutateken waarna een spatie opmaak is: "€20" en "€ 20" zijn hetzelfde bedrag.
VALUTA = "€"


def valuta_patroon(patroon: str) -> str:
    """Een regex waarin de witruimte na een valutateken mag ontbreken of staan. `patroon` is al ontsnapt; `re.escape` laat
    "€" staan en ontsnapt een spatie als "\\ "."""
    return re.sub(r"€(?:\\ |\\s\+|\\s\*)?", "€\\\\s*", patroon)


def _ankers(anker: str, tekst: str) -> list[tuple[int, int]]:
    """Waar het anker in de (genormaliseerde) tekst staat, als (begin, eind). Gezocht wordt in de zoekvorm (`TYPOGRAFISCH`).
    Bijna-letterlijk herstelt `herstel_citaten`; die leest aanhalingstekens, dus een anker dat er zelf een bevat kan alleen
    letterlijk."""
    tekst, vorm = tekst.translate(TYPOGRAFISCH), _normaliseer(anker).translate(TYPOGRAFISCH)
    aangewezen = vorm
    if not komt_letterlijk_voor(tekst, vorm) and '"' not in vorm:
        _, hersteld = herstel_citaten(f'"{vorm}"', [("", tekst)])
        vorm = hersteld[0][1] if hersteld else ""
    uit, i = [], tekst.find(vorm) if vorm else -1
    while i >= 0:
        uit.append((i, i + len(vorm)))
        i = tekst.find(vorm, i + 1)
    if not uit and VALUTA in aangewezen:
        # "€20" tegen "€ 20" (of omgekeerd): de spatie na een valutateken is opmaak, geen ander woord (contenttoets C5,
        # run 1104571876: het citaat over € 20 viel weg). Alleen als de letterlijke vorm niets vond.
        uit = [(m.start(), m.end()) for m in re.finditer(valuta_patroon(re.escape(aangewezen)), tekst)]
    return uit


def _passage(van: str, tot: str, tekst: str) -> str:
    """De passage van `van` tot en met `tot`, zoals ze in deze tekst staat, of leeg. Staat `van` er vaker, dan telt de
    eerste plek waarna `tot` volgt."""
    tekst = _normaliseer(tekst)
    if not van and not tot:
        return tekst if len(tekst) <= MAX_HELE_TEKST else ""
    begins = _ankers(van, tekst) if van else [(0, 0)]
    for begin, _ in begins:
        if not tot:
            return tekst[begin:]
        eind = next((e for b, e in _ankers(tot, tekst) if b >= begin), None)
        if eind is not None:
            return tekst[begin:eind]
    return ""


def _tot_zinseinde(van: str, tekst: str) -> str:
    """De passage van de eerste plek van `van` tot het einde van die zin (een punt, puntkomma of dubbele punt gevolgd door
    witruimte, of het einde van de tekst), zoals ze in deze tekst staat; leeg als `van` er niet of meer dan eens staat.
    Hoogstens `MAX_HELE_TEKST` tekens: een langere zin kiest de code niet."""
    tekst = _normaliseer(tekst)
    plekken = _ankers(van, tekst)
    if len(plekken) != 1:
        return ""
    begin, eind = plekken[0]
    m = re.search(r"[.;:](?=\s|$)", tekst[eind:])
    stuk = tekst[begin:eind + m.end()] if m else tekst[begin:]
    return stuk if len(stuk) <= MAX_HELE_TEKST else ""


def _binnen(node: str, iri: str) -> bool:
    return bool(node) and (node == iri or node.startswith(iri + ":"))


def _citaat(stuk: dict[str, Any], rijen: dict[str, dict[str, Any]], trace: Trace,
            fouten: list[str]) -> Citaat | list[Citaat] | None:
    iri = str(stuk.get("bepaling") or "").strip()
    if iri.startswith("jci"):
        # Eerst de rij die deze jci draagt; draagt geen rij hem (de leden van `get_artikel` hebben vaak geen eigen jci,
        # eval 7 nov 2026), dan het graafadres uit de jci zelf, met dezelfde regels als de importer.
        vp = vindplaats(iri)
        iri = (jcis := iri_van_jci(trace)).get(iri) or jcis.get(iri.split("&z=", 1)[0]) or (vp.bron_iri if vp else iri)
    van, tot = str(stuk.get("van") or "").strip(), str(stuk.get("tot") or "").strip()
    # Per rij de plek die de jurist ziet: de rij zelf (ook een subdivisie van een beleidsregel, die niet onder de iri van
    # haar ouder hangt: `subdivisies`), of het lid van een slotzin met een eigen `:id:`-iri.
    lid_van, boven = ouders(trace), subdivisies(trace)
    onder = {k: (k if bevat(boven, k, iri) else lid_van[k], r) for k, r in rijen.items()
             if bevat(boven, k, iri) or bevat(boven, lid_van.get(k, ""), iri)} if iri else {}
    if not onder:
        if live := _live_van(str(stuk.get("bepaling") or ""), trace):
            # Wettekst van overheid.nl is gelezen, maar hoort in 'extern'. "Haal de bepaling op met get_artikel" liet het
            # model dezelfde tekst opnieuw lezen en het antwoord opnieuw schrijven (ronde 3, I13 en I28: 9 en 18 rondes).
            fouten.append(f"{stuk.get('bepaling')} is wettekst van overheid.nl, en die staat al in het gesprek: wijs haar "
                          f"niet in 'onderbouwing' aan maar in 'extern', met het id ({', '.join(live)}) en de "
                          "alineanummers. Lees haar niet opnieuw")
            return None
        if naast := _stuk_naast_de_wet(str(stuk.get("bepaling") or ""), trace):
            fouten.append(naast)
            return None
        fouten.append(f"{iri or 'een passage zonder bepaling'}: de tekst is niet (helemaal) opgehaald. Gebruik een iri uit een "
                      "toolresultaat, en haal de bepaling op met get_artikel, get_lid of get_bepaling")
        return None
    treffers = {k: (plek, t) for k, (plek, r) in onder.items() if (t := _passage(van, tot, r["tekst"]))}
    if not treffers and van and tot and (afgemaakt := _afgemaakt(van, tot, onder, rijen)):
        logger.info("passage afgemaakt", extra={"categorie": "functioneel", "sjabloon": "antwoord_duiding",
                                                "delen": len(afgemaakt)})
        return [_maak_citaat(plek, t, stuk, rijen, trace) for plek, t in afgemaakt]
    if not treffers:
        if not van and not tot:
            fouten.append(f"{vindplaats_van(iri).label} is te lang om heel te tonen. Wijs met `van` en `tot` de passage aan "
                          "die de uitleg draagt")
        else:
            aangewezen = " … ".join(_kort(x) for x in (van, tot) if x)
            fouten.append(f"“{aangewezen}” staat niet in {vindplaats_van(iri).label}. "
                          + _waar_wel(van, tot, onder, rijen) + " Geef de eerste en de laatste woorden van een passage uit "
                          "één lid of onderdeel, letterlijk, en wijs de bepaling aan waar ze staan")
        return None
    # De vindplaats is de diepste node met deze tekst. Staat de passage in meer leden, dan klopt alleen wat het model aanwees.
    plekken = {plek for plek, _ in treffers.values()}
    diepste = [p for p in plekken if not any(a.startswith(p + ":") for a in plekken)]
    plek = diepste[0] if len(diepste) == 1 else iri
    tekst = next(t for p, t in treffers.values() if p in diepste)
    return _maak_citaat(plek, tekst, stuk, rijen, trace)


def _maak_citaat(plek: str, tekst: str, stuk: dict[str, Any], rijen: dict[str, dict[str, Any]], trace: Trace) -> Citaat:
    rij = rijen.get(plek, {})
    return Citaat(tekst=tekst, waarom=_lex(stuk.get("waarom"), trace),
                  vindplaats=vindplaats_van(plek, jci=met_toestand(rij.get("jci", ""), toestanden(trace)), regeling=rij.get("citeertitel", ""),
                                            # Bij een subdivisie is 'label' haar titel, niet haar plek ("Artikel 25.1.3").
                                            label=rij.get("inLabel") or ("" if rij.get("sub") else rij.get("label", ""))))


#: Over zoveel opeenvolgende rijen maakt de code een passage hoogstens af; daarboven is het geen passage meer.
MAX_RIJEN_AFMAKEN = 4


def _afgemaakt(van: str, tot: str, onder: dict[str, tuple[str, dict[str, Any]]],
               rijen: dict[str, dict[str, Any]]) -> list[tuple[str, str]]:
    """Het begin staat in de aangewezen bepaling, het einde niet ná het begin in dezelfde rij: het model nam het einde uit
    een andere rij. Een weigering liet het model het hele sjabloon opnieuw schrijven (~2.900 tekens, ~10 s; meting 19 nov
    2026: 103 van de 124 weigeringen "staat niet in" hadden het begin wel). De code maakt de passage zelf af, letterlijk:

    - staat het einde in een rij kort na die van het begin (hoogstens `MAX_RIJEN_AFMAKEN` rijen samen), binnen de
      aangewezen bepaling, dan een citaat per rij: van het begin tot het eind van die rij, de rijen ertussen heel, en van
      het begin van de laatste rij tot het einde (elk met zijn eigen vindplaats);
    - staat het einde elders in de opgehaalde tekst, buiten de aangewezen bepaling, dan van het begin tot het einde van de
      zin.

    Alleen als begin en einde letterlijk in de bron staan en elk in precies één rij: een einde dat nergens staat ("zes
    weken" waar "zes maanden" staat) kan op een misverstand wijzen, en een einde vóór het begin in dezelfde rij ook. Die
    blijven een weigering. Geeft `[(plek, tekst), …]`, of leeg."""
    def rijen_met(anker: str, bron: dict[str, tuple[str, dict[str, Any]]]) -> list[str]:
        return [k for k, (_, r) in bron.items() if _ankers(anker, _normaliseer(str(r.get("tekst") or "")))]

    met_van = rijen_met(van, onder)
    if len(met_van) != 1 or len(_ankers(van, _normaliseer(onder[met_van[0]][1]["tekst"]))) != 1:
        return []
    a = met_van[0]
    plek_a, rij_a = onder[a]
    if _ankers(tot, _normaliseer(rij_a["tekst"])):
        return []                                             # einde vóór het begin, in dezelfde rij
    met_tot = rijen_met(tot, onder)
    volgorde = list(onder)
    stap = volgorde.index(met_tot[0]) - volgorde.index(a) if len(met_tot) == 1 else 0
    if 1 <= stap <= MAX_RIJEN_AFMAKEN - 1:
        # Ook over een paar rijen heen: van de aanhef tot een onderdeel, of van onderdeel 1 tot 3 (meting C5d,
        # contenttoets: "voorlopige aanslagen … conserverende aanslagen" over de aanhef en twee onderdelen van 25.3a.1
        # werd niet in de bron). De rijen ertussen staan er heel, elk met zijn eigen vindplaats.
        tussen = volgorde[volgorde.index(a) + 1:volgorde.index(met_tot[0])]
        plek_b, rij_b = onder[met_tot[0]]
        delen = [(plek_a, _passage(van, "", rij_a["tekst"])),
                 *((onder[k][0], " ".join(str(onder[k][1].get("tekst") or "").split())) for k in tussen),
                 (plek_b, _passage("", tot, rij_b["tekst"]))]
        if all(t and len(t) <= MAX_HELE_TEKST for _, t in delen):
            return delen
        return []
    if met_tot or not any(_ankers(tot, _normaliseer(str(r.get("tekst") or ""))) for r in rijen.values()):
        return []                                             # einde verderop in de bepaling, of nergens
    return [(plek_a, t)] if (t := _tot_zinseinde(van, rij_a["tekst"])) else []


def _waar_wel(van: str, tot: str, onder: dict[str, tuple[str, dict[str, Any]]], rijen: dict[str, dict[str, Any]]) -> str:
    """Wat de weigering erbij zegt om de tweede poging te laten slagen (wetgeving_live ronde 6, I28 en L-R1: twee weigeringen
    van een passage, daarna tekst zonder de vorm van de duiding): waar `van` en `tot` wél staan, of hoe de aangewezen
    tekst begint. Alleen wat in de opgehaalde rijen staat, nooit een raad."""
    def staat(anker: str, tekst: str) -> bool:
        return bool(anker) and bool(_ankers(anker, _normaliseer(tekst)))

    eigen = [(k, r) for k, (_, r) in onder.items()]
    if van and any(staat(van, r["tekst"]) for _, r in eigen):
        plek = next(k for k, r in eigen if staat(van, r["tekst"]))
        if tot and staat(tot, rijen[plek]["tekst"]):
            return (f"“{_kort(van)}” en “{_kort(tot)}” staan allebei in {vindplaats_van(plek).label}, maar “{_kort(tot)}” "
                    "niet ná “" + _kort(van) + "”: draai ze om of kies het einde uit dezelfde zin.")
        return (f"“{_kort(van)}” staat in {vindplaats_van(plek).label}, “{_kort(tot)}” daar niet: kies het einde uit "
                "hetzelfde lid of onderdeel.")
    elders = [k for k, r in rijen.items() if k not in onder and van and staat(van, r.get("tekst", ""))]
    if len(elders) == 1:
        return f"“{_kort(van)}” staat wel in {vindplaats_van(elders[0]).label} ({elders[0]}): wijs die bepaling aan."
    begin = [f"{vindplaats_van(k).label}: “{_kort(_normaliseer(r['tekst']))}”" for k, r in eigen[:3]]
    return ("Zo begint de tekst die je aanwees: " + "; ".join(begin) + ".") if begin else ""


def _live_van(bepaling: str, trace: Trace) -> list[str]:
    """De gelezen stukken van overheid.nl (`get_wettekst`) van dezelfde regeling als `bepaling` (een stuk-id, jci of iri),
    of leeg: daarmee wijst de weigering naar 'extern' in plaats van naar get_artikel."""
    import re as _re

    bwb = _re.search(r"BWB[RV]\d{7}", bepaling)
    if not bwb:
        return []
    return sorted(i for i in live_stukken(trace) if bwb.group(0) in i)[:6]


def _stuk_naast_de_wet(bepaling: str, trace: Trace) -> str:
    """De weigering voor een stuk naast de wet in 'onderbouwing' (een Kamerstuk, een publicatie, een uitspraak, een
    standpunt, wettekst van overheid.nl), of leeg als `bepaling` geen stuk naast de wet is. 'onderbouwing' kent alleen
    wettekst uit de kennisgraaf; zo'n stuk hoort in 'extern'. De oude weigering zei "haal de bepaling op met get_artikel",
    wat bij zo'n stuk niet kan: het model las opnieuw of gaf het op (meting 19 nov 2026, acceptatie: een op de drie
    weigeringen "niet opgehaald" was een link naar een Kamerstuk of Staatsblad of een ongelezen artikel van overheid.nl).
    De leestool komt uit de beschrijving van de connector, dus een nieuwe connector valt er vanzelf onder."""
    from bronmodel.connectors import CONNECTORS
    from bronmodel.extern import externe_verwijzingen

    from ..gelezen import gelezen_en_gevonden

    vps = externe_verwijzingen(bepaling)
    if len(vps) != 1:
        return ""
    vp = vps[0]
    if vp.id in {i for i, _ in gelezen_en_gevonden(trace)[0]} | live_stukken(trace):
        return (f"{bepaling} is een stuk naast de wet, en je hebt het gelezen: wijs het niet in 'onderbouwing' aan maar in "
                f"'extern', met het id ({vp.id}) en de alineanummers. Lees het niet opnieuw")
    leestool = next((c.leestool for c in CONNECTORS.values() if c.brontype == vp.brontype), "")
    return (f"{bepaling} is een stuk naast de wet dat je niet gelezen hebt"
            + (f": lees het met {leestool} en wijs het daarna aan in 'extern'" if leestool else "")
            + ", of laat het weg. 'onderbouwing' is alleen voor wettekst uit de kennisgraaf")


def _kort(tekst: str) -> str:
    return tekst[:60] + ("…" if len(tekst) > 60 else "")


def live_artikelen(trace: Trace) -> dict[str, tuple[str, ...]]:
    """De artikelen die in dit gesprek met `get_wettekst` (wettekst van overheid.nl) gelezen zijn: hun nummer ("9", en bij
    een boek van het BW ook "2:9") naar de ids van de stukken. Eén artikel kan meer stukken hebben: het hele artikel, of
    elk apart gelezen lid (`…:artikel:9:lid:2`)."""
    import json
    import re as _re

    uit: dict[str, tuple[str, ...]] = {}
    for naam, tekst in trace:
        if naam != "get_wettekst":
            continue
        try:
            stuk = json.loads(tekst).get("stuk") or {}
        except (ValueError, AttributeError):
            continue
        ident = str(stuk.get("id") or "")
        if not (m := _re.search(r":artikel:([^:]+)(?::lid:[^:]+)?(?::o:[^:]+)?$", ident)):
            continue
        nummers = [m.group(1).casefold()]
        if boek := _re.search(r"\bBoek\s+(\d+)\b", str(stuk.get("label") or "")):
            nummers.append(f"{boek.group(1)}:{nummers[0]}")
        for nummer in nummers:
            if ident not in uit.get(nummer, ()):
                uit[nummer] = (*uit.get(nummer, ()), ident)
    return uit


def live_stukken(trace: Trace) -> set[str]:
    """De ids van alle stukken die in dit gesprek met `get_wettekst` (wettekst van overheid.nl) gelezen zijn: een
    artikel, een lid, of een paragraaf van een beleidsregel (`…:id:…`)."""
    import json

    uit: set[str] = set()
    for naam, tekst in trace:
        if naam != "get_wettekst":
            continue
        try:
            ident = str((json.loads(tekst).get("stuk") or {}).get("id") or "")
        except (ValueError, AttributeError):
            continue
        if ident:
            uit.add(ident)
    return uit


def live_opbouw(trace: Trace) -> set[str]:
    """De artikelnummers die de opbouw van een regeling van overheid.nl in dit gesprek noemt (`zoek_artikelen`: de rijen
    en per deel het eerste en laatste artikel). Daarmee noemt de uitleg de indeling van de regeling uit de bron ("hoofdstuk
    3, artikel 3.1 tot en met 3.157"); wat een artikel inhoudelijk zegt, vraagt nog steeds een gelezen passage. Zonder
    dit weigerde het sjabloon vier keer het overzicht van de Wet IB 2001 (meting ronde 2, I13)."""
    import json
    import re as _re

    uit: set[str] = set()
    for naam, tekst in trace:
        if naam != "zoek_artikelen":
            continue
        try:
            data = json.loads(tekst)
        except ValueError:
            continue
        if not isinstance(data, dict) or data.get("status") not in ("ok", "partial"):
            continue
        labels = [r.get("label") for r in data.get("resultaten") or [] if isinstance(r, dict)]
        labels += [d.get(k) for d in data.get("opbouw") or [] if isinstance(d, dict) for k in ("van", "tot")]
        uit |= {m.group(1).casefold() for x in labels if isinstance(x, str)
                and (m := _re.fullmatch(r"Artikel\s+(\S+)", x.strip()))}
    return uit


#: Hoeveel stukken het subsjabloon `extern` toonde (`sjablonen.vul`): ook dat is iets te tonen.
GETOOND_EXTERN = "_extern_getoond"


def niet_getoond_tekst(aantal: int) -> str:
    """De leemte voor wat de code wegliet, uit code: geen tekst van het model, want die stond niet in de bron."""
    return (("Een passage die Lex aanwees, stond" if aantal == 1 else f"{aantal} passages die Lex aanwees, stonden")
            + " niet zo in de opgehaalde tekst en " + ("is" if aantal == 1 else "zijn") + " daarom niet als citaat getoond.")


def _gelezen_bepaling(stuk: dict[str, Any], rijen: dict[str, dict[str, Any]], trace: Trace) -> str:
    """De iri van de aangewezen bepaling als haar tekst in de trace staat, anders leeg."""
    iri = str(stuk.get("bepaling") or "").strip()
    if iri.startswith("jci"):
        vp = vindplaats(iri)
        iri = (jcis := iri_van_jci(trace)).get(iri) or jcis.get(iri.split("&z=", 1)[0]) or (vp.bron_iri if vp else iri)
    boven = subdivisies(trace)
    return iri if iri and any(bevat(boven, k, iri) for k in rijen) else ""


def _niet_onderbouwd(uitleg: str, citaten: list[Citaat], extern: frozenset[str] = frozenset(),
                     trace: Trace | None = None, *, gelezen: Sequence[str] = ()) -> list[str]:
    """De artikelen die de uitleg noemt en die geen enkele passage draagt of vermeldt. Een artikel van overheid.nl
    (`wettekst_live`) dat het blok `extern` aanwijst, is onderbouwd (iteratie ronde 1, I28: "artikel 2:9 BW" werd zes keer
    geweigerd, terwijl het gelezen en aangewezen was), en zo ook een artikel dat de opbouw van zo'n regeling noemt
    (`live_opbouw`)."""
    trace = trace if trace is not None else []
    live = {n for n, ids in live_artikelen(trace).items() if any(i in extern for i in ids)} | live_opbouw(trace)
    bekend = _bekende_artikelen([("", f"{c.vindplaats.iri} {c.vindplaats.label} {c.tekst}") for c in citaten]
                                + [("", g) for g in gelezen]) | live
    # Een artikel waar de bepaling naar verwijst en dat niet in de graaf staat, mag de uitleg noemen als verwijzing: er is
    # geen tekst om aan te wijzen (`verwezen_buiten_graaf`). Alleen als het nummer bij precies één regeling hoort.
    buiten = verwezen_buiten_graaf(trace)
    return [v for v in vermeldingen(uitleg) if v.startswith("artikel ")
            and (n := v.removeprefix("artikel ")).casefold() not in bekend
            and not ((iri := artikel_in_trace(n, trace)) and iri in buiten)]


#: Zoveel artikelen haalt de code in één weigering zelf op; de rest moet het model ophalen of weglaten.
MAX_OPHALEN = 2


#: Zoveel woorden geeft de weigering als begin en als einde van de zin die een artikel noemt.
_ANKERWOORDEN = 6


#: Een artikel met boeknummer zoals een uitleg het schrijft ("artikel 3:239"), en de vorm van de wettekst: "artikel 239
#: van Boek 3 van het Burgerlijk Wetboek".
_BOEK_ARTIKEL = re.compile(r"artikel (\d+):(\d+[a-z]*)")


def _zin_met(doel: str, tekst: str) -> str:
    """De zin uit `tekst` die `doel` ("artikel 29") noemt, of leeg. "Artikel 3:239" staat er ook als "artikel 239 van
    Boek 3" (A6 run 2, E03: de uitleg schreef "BW art. 3:239", artikel 24 lid 3 Iw "artikel 239 van Boek 3 van het
    Burgerlijk Wetboek"; de code vond het nergens en weigerde twee keer met de opdracht het op te halen)."""
    boek = _BOEK_ARTIKEL.fullmatch(doel)
    for zin in re.split(r"(?<=[.;:])\s+", " ".join(tekst.split())):
        genoemd = {v.casefold() for v in vermeldingen(zin)}
        if doel in genoemd or (boek and f"artikel {boek.group(2)}" in genoemd
                               and re.search(rf"\bboek {boek.group(1)}\b", zin.casefold())):
            return zin
    return ""


def _genoemd_in_tekst(nummer: str, rijen: dict[str, dict[str, Any]]) -> list[tuple[str, str, str]]:
    """Waar de opgehaalde tekst artikel `nummer` noemt: per bepaling (hoogstens twee) het adres dat in `bepaling` hoort, en
    het begin en het einde van de zin die het noemt, letterlijk, als `van` en `tot`. Een artikel van een andere regeling
    staat vaak alleen zo in beeld: de Leidraad bij artikel 24 Iw noemt "artikel 29, eerste lid, Wet op de omzetbelasting
    1968" (meting A2-3c, F05). Met alleen het adres vond de centrale agent de passage twee keer niet, en na de tweede
    weigering zegt de code "antwoord in tekst" (meting #1457, F05); met de zin zelf is de aanroep over te nemen."""
    doel = f"artikel {nummer}".casefold()
    uit: list[tuple[str, str, str]] = []
    for iri, rij in rijen.items():
        if (zin := _zin_met(doel, str(rij.get("tekst") or ""))) and all(iri != u[0] for u in uit):
            woorden = zin.split()
            uit.append((iri, " ".join(woorden[:_ANKERWOORDEN]), " ".join(woorden[-_ANKERWOORDEN:])))
    return uit[:2]


def _eerste_plek(iri: str, rijen: dict[str, dict[str, Any]]) -> tuple[str, str, str] | None:
    """De eerste zin van een opgehaalde bepaling als plek om aan te wijzen: het adres van de rij en het begin en het einde
    van die zin, letterlijk (`van`, `tot`). Met alleen het adres van een artikel waarvan de tekst al is opgehaald, wees de
    centrale agent twee keer geen passage aan en ging hij over op tekst (A6 run 1, E09: twee weigeringen, 204k tegen 124k
    in M0); met de plek is de aanroep over te nemen, zoals bij een artikel dat in de tekst staat (`_genoemd_in_tekst`)."""
    for rij_iri in sorted(k for k in rijen if _binnen(k, iri)):
        zinnen = re.split(r"(?<=[.;:])\s+", " ".join(str(rijen[rij_iri].get("tekst") or "").split()))
        if woorden := (zinnen[0] if zinnen else "").split():
            return rij_iri, " ".join(woorden[:_ANKERWOORDEN]), " ".join(woorden[-_ANKERWOORDEN:])
    return None


#: Zoveel passages neemt de code in één aanroep zelf over uit gelezen tekst (`uit_gelezen_tekst`); daarboven weigert ze.
MAX_AANVULLEN = 4

#: De regeling die een tekst direct achter "artikel N" noemt ("artikel 29 van de Wet op de omzetbelasting 1968", "artikel
#: 29 Wet OB 1968"), tot het einde van de zin; zonder naam met een hoofdletter geen regeling ("artikel 29 van de wet").
_NA_ARTIKEL = r"\bartikel {nummer}(?![\w:.])(?:,?\s*(?:lid\s+\w+|\w+\s+lid))?,?\s*(?:van\s+(?:de|het)\s+)?(?P<naam>[A-Z][^.;:()]{{0,60}})?"
_JAARTAL = re.compile(r"\b(?:18|19|20)\d{2}\b")


def _regeling_na(nummer: str, tekst: str) -> str | None:
    """Welke regeling een tekst bij artikel `nummer` noemt, als sleutel: het jaartal van de naam, anders haar eerste
    woord; `None` als de tekst er geen naam bij zet. "Wet OB 1968" en "Wet op de omzetbelasting 1968" zijn zo dezelfde."""
    m = re.search(_NA_ARTIKEL.format(nummer=re.escape(nummer)), " ".join(tekst.split()), re.IGNORECASE)
    if not m or not (naam := (m.group("naam") or "").strip()) or not naam[0].isupper():
        return None
    return j.group(0) if (j := _JAARTAL.search(naam)) else naam.split()[0].casefold()


def overgenomen_tekst(vermeldingen: list[str]) -> str:
    """De leemte bij een passage die de code overnam omdat zij een niet-gelezen artikel noemt, uit code (review dec 2026,
    GT2): de passage noemt het artikel, maar de tekst van het artikel zelf is niet gelezen."""
    namen = ", ".join(vermeldingen)
    return (f"De passage bij {namen} komt uit een gelezen bepaling die het noemt. De tekst van {namen} zelf is niet "
            "gelezen: wat de uitleg erover zegt, rust alleen op die vermelding.")


def uit_gelezen_tekst(los: list[str], rijen: dict[str, dict[str, Any]],
                      trace: Trace, uitleg: str = "") -> tuple[list[Citaat], list[str], list[str]]:
    """Wat de code zelf afhandelt voor artikelen die de uitleg noemt zonder passage: (citaten, de rest, zonder citaat).

    Noemt een gelezen bepaling het artikel, dan is de zin die het noemt het citaat (`_genoemd_in_tekst`): letterlijk, en
    gekozen omdat hij het artikel noemt. Is de tekst van het artikel zelf gelezen maar wees de uitleg er geen passage uit
    aan, dan neemt de code géén zin over: de eerste zin is letterlijk, maar niet gekozen omdat hij de bewering draagt, en
    de controle zou hem als steun tellen (review graph-qa punt 17). Zo'n artikel mag de uitleg noemen, want het is
    gelezen, maar het komt in de derde lijst: de bewering erover is niet met een citaat gestaafd (`zonder_citaat_tekst`).
    De weigering kostte een ronde en vaak een tweede, waarna het model in tekst antwoordde en een citaat niet letterlijk
    overnam (hermeting spoor X, BK-07). Wat niet gelezen is (ophalen, uit het geheugen, wettekst van overheid.nl) blijft
    een weigering: de code haalt niets uit het geheugen van het model op (besluit D). Geen tekst van het model bij zo'n
    passage: `waarom` blijft leeg.

    Een zin die het artikel noemt, neemt de code alleen over als de regeling klopt: de uitleg en de zin noemen bij het
    artikel geen van beide een regeling, of dezelfde (`_regeling_na`). Anders kan "artikel 29" van de uitleg een ander
    artikel 29 zijn dan dat van de zin, en blijft het een weigering met de passage als voorstel (`_genoemd_is_gelezen`).
    De aanroeper zet bij een overgenomen passage een leemte (`overgenomen_tekst`): het artikel zelf is niet gelezen
    (review dec 2026, GT2)."""
    citaten: list[Citaat] = []
    rest: list[str] = []
    zonder_citaat: list[str] = []
    live_ids = live_artikelen(trace)
    for vermelding in los:
        nummer = vermelding.removeprefix("artikel ")
        iri = artikel_in_trace(nummer, trace) or artikel_in_trace(nummer, trace, ook_afgeleid=True)
        if nummer.casefold() in live_ids:
            rest.append(vermelding)
            continue
        if iri and any(_binnen(k, iri) for k in rijen):
            zonder_citaat.append(vermelding)
            continue
        waar = _genoemd_in_tekst(nummer, rijen) if not iri and len(citaten) < MAX_AANVULLEN else None
        plek = waar[0] if waar else None
        if plek and _regeling_na(nummer, str(rijen[plek[0]].get("tekst") or "")) != _regeling_na(nummer, uitleg):
            plek = None
        gevonden = _citaat({"bepaling": plek[0], "van": plek[1], "tot": plek[2]}, rijen, trace, []) if plek else None
        if gevonden:
            citaten.extend(gevonden if isinstance(gevonden, list) else [gevonden])
        else:
            rest.append(vermelding)
    if citaten or zonder_citaat:
        logger.info("passage overgenomen", extra={"categorie": "functioneel", "sjabloon": "antwoord_duiding",
                                                   "passages": len(citaten), "zonder_citaat": len(zonder_citaat)})
    return citaten, rest, zonder_citaat


def zonder_citaat_tekst(vermeldingen: list[str]) -> str:
    """De leemte voor een gelezen artikel dat de uitleg noemt zonder passage, uit code."""
    namen = ", ".join(vermeldingen[:MAX_AANVULLEN]) + (" en meer" if len(vermeldingen) > MAX_AANVULLEN else "")
    return (f"De uitleg noemt {namen} zonder een passage die de bewering draagt. De tekst is gelezen, maar wat de "
            "uitleg erover zegt, is niet met een citaat gestaafd.")


def _genoemd_is_gelezen(los: list[str], rijen: dict[str, dict[str, Any]], trace: Trace) -> Onvulbaar:
    """Wat het antwoord noemt, moet gelezen zijn (D, besluit gebruiker 7 nov 2026). Per artikel zonder passage:

    - de tekst is opgehaald maar niet aangewezen: wijs een passage aan of laat het weg;
    - de opgehaalde resultaten wijzen het aan zonder tekst (een verwijzing in `get_context`): de code haalt het op, en
      het model kiest daarna een passage of laat het weg;
    - de tekst van een opgehaalde bepaling noemt het (een artikel van een andere regeling): wijs die passage aan of laat het
      weg; ophalen hoeft niet (`_genoemd_in_tekst`);
    - het staat nergens in wat er is opgehaald: dan komt het uit het geheugen van het model. Ophalen of weglaten.

    Een markering "niet opgehaald" bestaat niet: een artikel staat in beeld met een passage, of niet."""
    gelezen, onbekend, live, in_tekst = [], [], [], []
    ophalen: list[dict[str, str]] = []
    live_ids = live_artikelen(trace)
    for vermelding in los:
        nummer = vermelding.removeprefix("artikel ")
        # Een artikel dat alleen een afgeleid resultaat aanwijst (een drager van een regel), haalt de code op: dan wijst
        # het model er een passage uit aan, zoals bij een verwijzing in `get_context`.
        iri = artikel_in_trace(nummer, trace) or artikel_in_trace(nummer, trace, ook_afgeleid=True)
        if nummer.casefold() in live_ids:
            live.append((vermelding, live_ids[nummer.casefold()]))
        elif iri and any(_binnen(k, iri) for k in rijen):
            gelezen.append((vermelding, _eerste_plek(iri, rijen)))
        elif iri and len(ophalen) < MAX_OPHALEN:
            ophalen.append({"bwb_id": iri.split(":")[2], "artikel": nummer, "vermelding": vermelding})
        elif waar := _genoemd_in_tekst(nummer, rijen):
            in_tekst.append((vermelding, waar))
        else:
            onbekend.append(vermelding)
    zinnen = []
    if live:
        zinnen.append("Je noemt " + ", ".join(v for v, _ in live) + " zonder passage. Die tekst is van overheid.nl gelezen: "
                      "wijs de passages aan in 'extern' met het id (" + ", ".join(i for _, ids in live for i in ids) +
                      "), of laat de "
                      "vermelding weg.")
    for vermelding, plek in gelezen:
        zinnen.append(f"Je noemt {vermelding} zonder passage, terwijl de tekst al is opgehaald. Wijs er een passage uit aan"
                      + (f" in 'onderbouwing', bijvoorbeeld: bepaling {plek[0]}, van “{plek[1]}”, tot “{plek[2]}”" if plek
                         else "") + ". Of laat de vermelding weg.")
    if ophalen:
        zinnen.append(f"Je noemt {', '.join(o['vermelding'] for o in ophalen)} zonder passage. Wat je noemt, moet gelezen zijn: "
                      "de tekst staat hieronder. Wijs er een passage uit aan met `bepaling`, `van` en `tot`, of laat de "
                      "vermelding weg als het artikel er na lezing niet toe doet.")
    for vermelding, waar in in_tekst:
        plekken = "; of ".join(f"bepaling {iri}, van “{van}”, tot “{tot}”" for iri, van, tot in waar)
        zinnen.append(f"Je noemt {vermelding} zonder passage. Het staat in de tekst die je al ophaalde. Neem deze passage "
                      f"op in 'onderbouwing': {plekken}. Of laat de vermelding weg. Ophalen hoeft niet.")
    if onbekend:
        zinnen.append(f"Je noemt {', '.join(onbekend)} zonder passage, en de tekst daarvan heb je niet opgehaald. Haal het op "
                      "met get_artikel (een onderdeel van een beleidsregel met get_bepaling) als het ertoe doet en wijs dan "
                      "een passage aan, of laat de vermelding weg.")
    # De code zegt welke soorten vermelding zonder passage er waren: daaraan is te zien wat een ronde kostte.
    soorten = [naam for naam, lijst in (("live", live), ("gelezen", gelezen), ("op_te_halen", ophalen),
                                        ("in_tekst", in_tekst), ("onbekend", onbekend)) if lijst]
    return Onvulbaar(" ".join([*zinnen, "Rond daarna opnieuw af."]),
                     ophalen=[{"bwb_id": o["bwb_id"], "artikel": o["artikel"]} for o in ophalen],
                     code="genoemd_" + "+".join(soorten))


#: De ids die het subsjabloon `extern` in dezelfde aanroep aanwees (`sjablonen.vul` geeft ze mee): een artikel van
#: overheid.nl daaruit telt als onderbouwd.
EXTERN_IDS = "_extern_ids"


def _geen_passage(live: set[str]) -> str:
    """De weigering zonder aangewezen passage. Is er wettekst van overheid.nl gelezen, dan is die de onderbouwing, in
    'extern': 'onderbouwing' kent alleen wettekst uit de kennisgraaf (ronde 3, I12 en I13: het model schreef het antwoord
    acht keer opnieuw, omdat 'onderbouwing' voor een regeling buiten de graaf niet te vullen is)."""
    if live:
        return ("Wijs de passages aan in 'extern', met het id van het gelezen stuk (" + ", ".join(sorted(live)[:6]) +
                ") en de alineanummers: 'onderbouwing' is alleen voor wettekst uit de kennisgraaf, en die staat hier niet.")
    return "Wijs ten minste één passage aan. Vond je geen bepaling die de vraag draagt, zeg dat dan in tekst."


def vul(invoer: dict[str, Any], trace: Trace) -> Antwoord:
    kort = _lex(invoer.get("kort_antwoord"), trace)
    if not kort:
        raise Onvulbaar("Schrijf het korte antwoord.", code="kort_antwoord")
    stukken = invoer.get("onderbouwing") or []
    extern = frozenset(str(i) for i in invoer.get(EXTERN_IDS) or [])
    live = live_stukken(trace)
    if not stukken and not (extern & live):
        raise Onvulbaar(_geen_passage(live), code="geen_passage_live" if live else "geen_passage")
    rijen, fouten = bron_rijen(trace), []
    citaten, weg = [], []
    for stuk in stukken:
        eigen: list[str] = []
        if c := _citaat(stuk, rijen, trace, eigen):
            citaten.extend(c if isinstance(c, list) else [c])
        elif eigen:
            fouten += eigen
            weg.append(stuk)
    # Een passage die niet te tonen is, laat de code weg als er iets anders te tonen is: een andere passage of een stuk
    # in 'extern' (meting bundel 114, 14 nov 2026: S03 en D02 kregen twee weigeringen en daarna een leeg sjabloon; dezelfde
    # aanpak als het rapport, #1487). Alleen zonder iets te tonen weigert de code, zodat het model kan herstellen.
    if fouten and not (citaten or invoer.get(GETOOND_EXTERN)):
        raise Onvulbaar("Niet te tonen, dus er wordt niets getoond. " + "; ".join(fouten) + ". Rond daarna opnieuw af.",
                        code="passage_niet_te_tonen")
    twijfel = list(dict.fromkeys(t for x in invoer.get("twijfel") or [] if (t := _lex(x, trace))))
    # De bepaling van een weggelaten passage is gelezen (haar tekst staat in de trace); de uitleg mag haar noemen.
    gelezen = [g for stuk in weg if (g := _gelezen_bepaling(stuk, rijen, trace))]
    uitleg = "\n".join([kort, *(c.waarom for c in citaten), *twijfel])
    if vooraf := _niet_onderbouwd(uitleg, citaten, extern, trace, gelezen=gelezen):
        overgenomen, los, zonder_citaat = uit_gelezen_tekst(vooraf, rijen, trace, uitleg)
        citaten += [c for c in overgenomen if all(c.tekst != b.tekst for b in citaten)]
        if los:
            raise _genoemd_is_gelezen(los, rijen, trace)
        via_vermelding = [v for v in vooraf if v not in zonder_citaat] if overgenomen else []
    else:
        zonder_citaat, via_vermelding = [], []
    blokken: list[Any] = [Toelichting(kop="Kort antwoord", tekst=kort), *([Citaten(items=citaten)] if citaten else [])]
    if fouten:
        blokken.append(Leemte(tekst=niet_getoond_tekst(len(fouten))))
    if zonder_citaat:
        blokken.append(Leemte(tekst=zonder_citaat_tekst(zonder_citaat)))
    if via_vermelding:
        blokken.append(Leemte(tekst=overgenomen_tekst(via_vermelding)))
    if twijfel:
        blokken.append(Twijfel(punten=twijfel))
    return Antwoord(sjabloon="duiding", blokken=blokken, doelen=list({c.vindplaats.iri: c.vindplaats for c in citaten}.values()))
