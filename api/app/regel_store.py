"""Afleidingsregels: opslag, passages, de poort, de keten en parameterwaarden (ADR-018, ADR-021).

Het patroon is dat van de begrippen (`begrip_store`), met dezelfde bouwstenen in plaats van een tweede set:

- **Eén schrijfpad** (`_gewijzigd_in`): eerst het rij-slot op het werkgebied, dan op de regel. `verwachte_revisie` → 412,
  daarna revisie +1, een volledige kopie in `regel_revisies` en een regel in `werkgebied_audit` (acties `regel-*`).
- **Een geaccordeerde regel die verandert, is weer een concept.** Alleen accorderen zet de status hoger.
- **Een regel noemt alleen bestaande begrippen** (422 `begrip_onbekend`), heeft precies één uitvoer, en de uitvoer is
  geen invoer (het contract toetst dat).
- **De grondslag zijn de gekoppelde passages** (ADR-021 §6), zoals bij een begrip: een passage draagt haar bewijsstand
  (`begrip_store.bewijzen`), de actualiteit komt bij het lezen uit Postgres (`begrip_store.actualiteit`). De tabel heet
  nog `regel_dragers`; de kolommen `rol` en `geval` zijn sinds ADR-021 altijd `grondslag` en leeg.
- **De regeltekst rekent de server** (`regeltekst.py`), en wat de regel invoert, ook: invoer, parameters en operatoren
  komen uit de termen en de klasse van de begrippen (`afgeleid`), nooit uit een lijst die iemand invult.
- **De poort is smal** (ADR-021 §6): alle begrippen bestaan en zijn geaccordeerd, elk geval heeft een uitkomst waar de
  soort er een vraagt, de gevallen sluiten elkaar uit (hoogstens één zonder voorwaarden, als laatste), de termen hebben
  een leesbare vorm, de soorten passen, minstens één passage, geen blokkerend open punt en geen voorbeeld met oordeel
  *nee*. Wat verder aandacht vraagt (de gaten uit de skill, `regelgaten.json`), is een signaal.
- **De keten wordt afgeleid**, niet opgeslagen: een regel volgt op een andere als hij de uitvoer daarvan als invoer heeft.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from types import SimpleNamespace

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, insert, select, update

from . import annotatie_v2_store as annotaties, begrip_store, db, regel_rekenen, weergavestatus
from .begrip_store import Resolver
from .jas_regelgaten import gat
from .regel_contracts import (  # noqa: F401  (GRONDSLAG_KLASSEN: ook hier te lezen)
    GRONDSLAG_KLASSEN, ONBEKEND, Afwijzing, ParameterWaardeInvoer, PassagesBeoordelen, PassagesKoppelen, RegelAanmaak,
    RegelInhoud,
    VoorbeeldBeoordeling, begrippen_in_termen,
)
from .regeltekst import genoemde_begrippen, is_operator, regeltekst
from .waardebereik import SOORTNAAM, past_in
from .werkgebied_store import _audit as werkgebied_audit, toets_revisie, werkgebied_rij

GEACCORDEERD = ("geaccordeerd",)
#: De standen van een open punt die het accorderen tegenhouden: elk punt dat aan de regel of een geval hangt en nog
#: `open` staat. Wat gekozen, getoetst of gesignaleerd is (een besluit), houdt niet meer tegen.
BLOKKERENDE_STANDEN = ("open",)
#: De soorten waarvan elk geval een uitkomst vraagt. Een beslisregel met onderwerp ("Een *persoon* heeft *recht*") en
#: een specialisatie hebben er geen nodig: de zin zegt het.
_UITKOMST_NODIG = ("rekenregel", "beslisregel")


def _meervoud(n: int, een: str, meer: str) -> str:
    return een if n == 1 else meer.format(n=n)


def _iso(t) -> str | None:
    return db.aware(t).isoformat() if t else None


def _melding(code: str, melding: str) -> dict:
    return {"code": code, "melding": melding}


# --- lezen -------------------------------------------------------------------------------------------

def _drager(row) -> dict:
    return {"id": row.id, "element_id": row.element_id, "bewijs": row.bewijs, "beoordeling": row.beoordeling,
            "beoordeeld_door": row.beoordeeld_door, "beoordeeld_op": _iso(row.beoordeeld_op),
            "motivering": row.motivering or "", "toegevoegd_door": row.toegevoegd_door, "toegevoegd": _iso(row.toegevoegd)}


def _bronpaar(bewijs: dict | None) -> tuple[str, str]:
    """De bronnode van een passage: de eigenaar van de markering in de snapshot van het bewijs."""
    b = bewijs or {}
    return b.get("snapshot_id", ""), b.get("eigenaar_iri", "")


async def _dragers_van(conn, werkgebied_id: str, regel_ids: list[str]) -> dict[str, list[dict]]:
    if not regel_ids:
        return {}
    d = db.regel_dragers
    rows = (await conn.execute(select(d).where(d.c.werkgebied_id == werkgebied_id, d.c.regel_id.in_(regel_ids),
                                               d.c.verwijderd.is_(None)).order_by(d.c.toegevoegd, d.c.id))).all()
    huidig = await begrip_store._huidige_elementen(conn, {r.element_id for r in rows})
    bron = await annotaties.bronreferenties(conn, {_bronpaar(r.bewijs) for r in rows})
    uit: dict[str, list[dict]] = {}
    for r in rows:
        drager = {**_drager(r), "bron": bron[_bronpaar(r.bewijs)]}
        uit.setdefault(r.regel_id, []).append(begrip_store.actualiteit(drager, huidig.get(r.element_id)))
    # Een passage waarvan de annotatie werd verwijderd, zegt dat (`bron_verwijderd`), in plaats van stil leeg te zijn.
    from .annotatie_prullenbak import met_bron_verwijderd
    await met_bron_verwijderd(conn, [d for ds in uit.values() for d in ds])
    return uit


async def _begrippen(conn, werkgebied_id: str, ids: set[str]) -> dict[str, dict]:
    """Naam, status, klasse en waardebereik van de begrippen die regels noemen, zoals dit werkgebied ze ziet (ook
    gebruikte generieke). De klasse komt uit de dragende koppelingen in dit werkgebied (`begrip_store.klasse_van`):
    zo weet de regel welke begrippen een parameter of een operator zijn."""
    if not ids:
        return {}
    b, k = db.begrippen, db.begrip_koppelingen
    rows = (await conn.execute(select(b.c.id, b.c.status, b.c.inhoud).where(
        b.c.id.in_(sorted(ids)), begrip_store.in_werkgebied(werkgebied_id)))).all()
    koppel: dict[str, list[dict]] = {}
    for x in (await conn.execute(select(k.c.begrip_id, k.c.rol, k.c.beoordeling, k.c.bewijs).where(
            k.c.werkgebied_id == werkgebied_id, k.c.begrip_id.in_(sorted(ids)), k.c.verwijderd.is_(None)))).all():
        koppel.setdefault(x.begrip_id, []).append({"rol": x.rol, "beoordeling": x.beoordeling, "bewijs": x.bewijs})
    uit = {}
    for r in rows:
        i = r.inhoud or {}
        uit[r.id] = {"id": r.id, "naam": i.get("naam", ""), "status": r.status, "definitie": i.get("definitie", ""),
                     "klasse": begrip_store.klasse_van(i, koppel.get(r.id, []))["klasse"],
                     **({"waardebereik": wb} if (wb := i.get("waardebereik")) else {}),
                     **({"alternatieve_termen": at} if (at := i.get("alternatieve_termen")) else {})}
    return uit


#: De JAS-klasse van een parameter (en de korte naam, die tests en oudere aanroepers gebruiken).
PARAMETER = ("Parameter en parameterwaarde", "Parameter")
#: Een uitvoer zonder waardebereik van deze klassen maakt een specialisatie (boek klasse 6: de doelgroep).
_SPECIALISATIEKLASSEN = ("Rechtssubject", "Rechtsobject")
_REKENSOORTEN = ("bedrag", "getal", "aantal", "percentage", "datum", "tijdstip", "duur")


def voorgestelde_soort(uitvoer: dict) -> str | None:
    """De soort die bij een uitvoer past (ADR-021 bijlage A, besluit 18 dec 2026): waar/onwaar of een opsomming →
    beslisregel; een getal, bedrag, aantal, percentage, datum, tijdstip of duur → rekenregel; een rechtssubject of
    rechtsobject zonder waardebereik → specialisatie. None als het niet te zeggen is. Code stelt voor, de jurist kiest."""
    soort = regel_rekenen.soort_van_begrip(uitvoer)
    if soort in ("waar_onwaar", "opsomming"):
        return "beslisregel"
    if soort in _REKENSOORTEN:
        return "rekenregel"
    if soort is None and uitvoer.get("klasse") in _SPECIALISATIEKLASSEN:
        return "specialisatie"
    return None


def afgeleid(inhoud: dict, begrippen: dict[str, dict]) -> dict[str, list[str]]:
    """Wat de regel invoert, afgeleid uit de termen (ADR-021 §3): `invoer` (de begrippen met een waarde per voorbeeld),
    `parameters` (klasse Parameter: de regel noemt de parameter, nooit de waarde) en `operatoren` (operatorbegrippen,
    die rekenen en geen waarde hebben). Een onbekend begrip telt als invoer."""
    uit: dict[str, list[str]] = {"invoer": [], "parameters": [], "operatoren": []}
    for bid in begrippen_in_termen(inhoud):
        b = begrippen.get(bid) or {}
        soort = "operatoren" if b and is_operator(b) else "parameters" if b.get("klasse") in PARAMETER else "invoer"
        uit[soort].append(bid)
    return uit


def _begripredenen(inhoud: dict, begrippen: dict[str, dict]) -> list[dict]:
    redenen = []
    ontbreekt = [i for i in genoemde_begrippen(inhoud) if i not in begrippen]
    if ontbreekt:
        redenen.append(_melding("begrip_onbekend", _meervoud(
            len(ontbreekt), "1 genoemd begrip bestaat niet (meer) in dit werkgebied.",
            "{n} genoemde begrippen bestaan niet (meer) in dit werkgebied.")))
    if inhoud["regelbegrip_id"] in begrippen and not begrippen[inhoud["regelbegrip_id"]]["naam"].strip():
        redenen.append(_melding("naam_ontbreekt", "De regel heeft nog geen naam."))
    niet_geacc = [begrippen[i]["naam"] or i for i in genoemde_begrippen(inhoud)
                  if i in begrippen and begrippen[i]["status"] != "geaccordeerd"]
    if niet_geacc:
        redenen.append(_melding("begrip_niet_geaccordeerd", "Nog niet geaccordeerd: " + ", ".join(niet_geacc) + "."))
    return redenen


def opsomming(delen: list[str]) -> str:
    """"a", "a en b", "a, b en c"."""
    return delen[0] if len(delen) == 1 else ", ".join(delen[:-1]) + " en " + delen[-1]


def _vormredenen(inhoud: dict, begrippen: dict[str, dict]) -> list[dict]:
    """Een regel moet kloppen voordat hij geaccordeerd wordt: elk geval heeft een uitkomst waar de soort er een vraagt
    (`uitkomst_ontbreekt`; bij een uitvoer waar/onwaar of een beslisregel met onderwerp betekent leeg WAAR), de gevallen
    sluiten elkaar uit (`gevallen_zonder_voorwaarden`, `anders_niet_laatst`), de termen hebben een leesbare vorm
    (`termen_vorm`), en een specialisatie noemt haar onderwerp (`onderwerp_ontbreekt`: anders is "Een … is …" niet af).
    Een geval heet in een melding bij zijn label tussen aanhalingstekens, of bij zijn nummer: labels hebben komma's."""
    redenen = []
    if (zonder := uitkomst_ontbreekt(inhoud, begrippen)):
        redenen.append(_melding("uitkomst_ontbreekt", (
            "Het geval heeft nog geen uitkomst." if len(inhoud["gevallen"]) == 1 else
            _meervoud(len(zonder), "Nog geen uitkomst bij geval ", "Nog geen uitkomst bij de gevallen ")
            + opsomming(zonder) + ".")))
    redenen += _gevalredenen(inhoud["gevallen"])
    redenen += [_melding("termen_vorm", zin) for zin in regel_rekenen.termfouten(inhoud, begrippen)]
    if inhoud["soort"] == "specialisatie" and not inhoud.get("onderwerp_begrip_id"):
        redenen.append(_melding("onderwerp_ontbreekt", "Een specialisatie zegt wie of wat tot de groep hoort: kies het "
                                                       "onderwerp."))
    return redenen


def _gevalredenen(gevallen: list[dict]) -> list[dict]:
    """Gevallen sluiten elkaar uit (boek en handleiding): hoogstens één geval is zonder voorwaarden, het geval "anders",
    en dat staat als laatste. Anders rekent de evaluator stil met het eerste geval dat geldt (`regel_rekenen.voorspel`)."""
    if len(gevallen) < 2:
        return []
    zonder = [n for n, g in enumerate(gevallen, start=1) if not (g.get("voorwaarden") or {}).get("delen")]
    namen = [regel_rekenen.geval_naam(gevallen[n - 1], n) for n in zonder]
    if len(zonder) > 1:
        return [_melding("gevallen_zonder_voorwaarden", (
            f"De gevallen {opsomming(namen)} hebben geen voorwaarden. Gevallen sluiten elkaar uit: hoogstens één geval is "
            "zonder voorwaarden (het geval “anders”), en dat staat als laatste. Nu rekent Lex altijd met het eerste."))]
    if zonder and zonder[0] != len(gevallen):
        return [_melding("anders_niet_laatst", (
            f"Geval {namen[0]} heeft geen voorwaarden maar staat niet als laatste: de gevallen erna komen nooit aan de "
            "beurt. Zet het geval zonder voorwaarden (“anders”) als laatste, of geef het voorwaarden."))]
    return []


def _soortredenen(inhoud: dict, begrippen: dict[str, dict]) -> list[dict]:
    """De poortredenen van het waardebereik (ADR-021 bijlage A, besluiten 18 dec 2026): een variabele of parameter
    zonder waardebereik, een soortfout, een vaste waarde buiten het bereik, en een soort die niet bij de uitvoer past."""
    redenen = []
    a = afgeleid(inhoud, begrippen)
    uitvoer = begrippen.get(inhoud["uitvoer_begrip_id"])
    rollen = [*a["invoer"], *a["parameters"]]
    zonder_soort = _uitvoer_zonder_soort(inhoud, uitvoer, begrippen)
    redenen += zonder_soort
    if uitvoer and inhoud["soort"] != "specialisatie" and not zonder_soort:
        rollen.insert(0, inhoud["uitvoer_begrip_id"])
    zonder = list(dict.fromkeys(begrippen[i]["naam"] or i for i in rollen if i in begrippen
                                and not begrippen[i].get("waardebereik")))
    if zonder:
        redenen.append(_melding("waardebereik_ontbreekt", "Zonder waardebereik: " + ", ".join(zonder)
                                + ". Leg bij het begrip vast wat voor waarde het heeft."))
    fouten = regel_rekenen.soortfouten(inhoud, begrippen, past_in)
    redenen += [_melding(code, zin) for code in ("soort_past_niet", "waarde_buiten_bereik") for zin in fouten[code]]
    past = voorgestelde_soort(uitvoer) if uitvoer else None
    # Een specialisatie met een uitvoer waar/onwaar ("is verzekerde indien") is ook een ja-of-nee: dat past.
    ook = inhoud["soort"] == "specialisatie" and regel_rekenen.soort_van_begrip(uitvoer or {}) == "waar_onwaar"
    if past and past != inhoud["soort"] and not ook:
        redenen.append(_melding("soort_regel_past_niet", f"Een {inhoud['soort']} past niet bij de uitvoer "
                                f"{uitvoer['naam']} ({SOORTNAAM.get(regel_rekenen.soort_van_begrip(uitvoer) or '', 'zonder waardebereik')}): "
                                f"dat is een {past}."))
    return redenen


def _uitvoer_zonder_soort(inhoud: dict, uitvoer: dict | None, begrippen: dict[str, dict]) -> list[dict]:
    """Bevinding 1 (beoordeling 18 dec 2026): de uitvoer heeft geen waardebereik, maar code weet wat de uitkomsten zijn.
    Dan zegt de poort wat de jurist kan vastleggen, met een `voorstel` (het waardebereik voor de uitvoer en, als die
    anders is, de soort van de regel uit `voorgestelde_soort`). Bij uitkomsten van verschillende soort stelt code niets
    voor."""
    if not uitvoer or inhoud["soort"] == "specialisatie" or regel_rekenen.soort_van_begrip(uitvoer):
        return []
    soorten = regel_rekenen.uitkomstsoorten(inhoud, begrippen)
    if not soorten:
        return []
    naam = uitvoer["naam"] or inhoud["uitvoer_begrip_id"]
    if len(soorten) > 1:
        return [_melding("uitvoer_zonder_soort", (
            "De uitkomsten zijn van verschillende soort: " + opsomming([regel_rekenen.soortwoord(s) for s in soorten])
            + f". Kies wat {naam} is en leg dat vast als waardebereik."))]
    s, woord = soorten[0], regel_rekenen.soortwoord(soorten[0])
    soort = voorgestelde_soort({"waardebereik": {"soort": s}})
    zin = (f"De uitkomst is {woord}; leg bij {naam} een waardebereik {SOORTNAAM.get(s, s)} vast, of kies een uitvoer die "
           f"{woord} is.")
    voorstel: dict = {"begrip_id": inhoud["uitvoer_begrip_id"], "waardebereik": {"soort": s}}
    if soort and soort != inhoud["soort"]:
        zin += f" Een uitvoer die {woord} is, hoort bij een {soort}."
        voorstel["soort"] = soort
    return [{**_melding("uitvoer_zonder_soort", zin), "voorstel": voorstel}]


def uitkomst_ontbreekt(inhoud: dict, begrippen: dict[str, dict] | None = None) -> list[str]:
    """De labels van de gevallen zonder uitkomst waar de soort er een vraagt (een lege uitkomst mag in een concept). Bij
    een uitvoer waar/onwaar is een lege uitkomst WAAR, net als bij een beslisregel met onderwerp."""
    if inhoud["soort"] not in _UITKOMST_NODIG or (inhoud["soort"] == "beslisregel" and inhoud.get("onderwerp_begrip_id")):
        return []
    if regel_rekenen.soort_van_begrip((begrippen or {}).get(inhoud.get("uitvoer_begrip_id") or "") or {}) == "waar_onwaar":
        return []
    return [regel_rekenen.geval_naam(g, n) for n, g in enumerate(inhoud["gevallen"], start=1) if not g.get("uitkomst")]


def _puntredenen(open_punten: list[dict] | None, geerfd: list[dict] | None) -> list[dict]:
    redenen = []
    open_ = [p for p in open_punten or [] if p["status"] in BLOKKERENDE_STANDEN]
    if open_:
        redenen.append(_melding("open_punt", _meervoud(len(open_), "1 open punt is nog niet besloten: ",
                                                       "{n} open punten zijn nog niet besloten: ")
                                + "; ".join(_punt_zin(p) for p in open_) + "."))
    oud = [p for p in geerfd or [] if p["status"] in BLOKKERENDE_STANDEN]
    if oud:
        redenen.append(_melding("open_punt_voorganger", _meervoud(
            len(oud), "1 open punt hangt nog aan de regel die deze vervangt: ",
            "{n} open punten hangen nog aan de regel die deze vervangt: ")
            + "; ".join(_punt_zin(p) for p in oud) + ". Hang ze om naar deze regel."))
    return redenen


def poort(inhoud: dict, dragers: list[dict], begrippen: dict[str, dict], open_punten: list[dict] | None = None,
          geerfd: list[dict] | None = None) -> dict:
    """Mag deze regel geaccordeerd worden (ADR-021 §6), en wat er nog openstaat. `open_punten`: de punten die aan de
    regel of een van zijn gevallen hangen; `geerfd`: die nog aan een regel hangen die door deze is vervangen."""
    redenen = _begripredenen(inhoud, begrippen) + _vormredenen(inhoud, begrippen) + _soortredenen(inhoud, begrippen)
    if not any(d["beoordeling"] != "afgewezen" for d in dragers):
        redenen.append(_melding("geen_passage", "De regel rust nog op geen passage die niet is afgewezen."))
    redenen += _puntredenen(open_punten, geerfd)
    nee = voorbeeldnummers(inhoud.get("voorbeelden") or [], "nee")
    if nee:
        redenen.append(_melding("voorbeeld_nee", _meervoud(
            len(nee), "Voorbeeld <nrs> is juridisch onjuist: pas de regel of het voorbeeld aan.",
            "De voorbeelden <nrs> zijn juridisch onjuist: pas de regel of de voorbeelden aan.").replace("<nrs>", _nrs(nee))))
    # Een reden bij accorderen is optioneel (besluit gebruiker 10 dec 2026); `vraagt` is daarom leeg.
    return {"mag": not redenen, "redenen": redenen, "vraagt": []}


def _punt_zin(p: dict) -> str:
    """Een open punt in de reden van de poort: de soort, het korte id, het geval en de vraag."""
    soort = p["soort"].replace("_", " ")
    gevallen = ", ".join(g for g in p.get("gevallen") or [] if g)
    return f"{soort} {p['id'][:8]}{f' (geval {gevallen})' if gevallen else ''}: {p['vraag'].rstrip('.?')}"


def voorbeeldnummers(voorbeelden: list[dict], oordeel: str) -> list[int]:
    return [i for i, v in enumerate(voorbeelden, start=1) if v.get("oordeel", "open") == oordeel]


def _nrs(nrs: list[int]) -> str:
    return ", ".join(map(str, nrs[:-1])) + f" en {nrs[-1]}" if len(nrs) > 1 else str(nrs[0])


def _waarden_buiten_bereik(voorbeelden: list[dict], begrippen: dict[str, dict]) -> list[str]:
    uit = []
    for n, v in enumerate(voorbeelden, start=1):
        for x in v.get("waarden") or []:
            b = begrippen.get(x["begrip_id"]) or {}
            if (wb := b.get("waardebereik")) and past_in(x["waarde"], wb) is False:
                uit.append(f"Voorbeeld {n}: de waarde \"{x['waarde']}\" van {b.get('naam') or 'een invoerbegrip'} past "
                           f"niet in zijn waardebereik ({SOORTNAAM.get(wb['soort'], wb['soort'])}"
                           + (f": {', '.join(wb['waarden'])}" if wb.get("waarden") else "") + ").")
    return uit


def signalen(inhoud: dict, dragers: list[dict], open_punten: list[dict] | None = None,
             begrippen: dict[str, dict] | None = None, gaten: list[dict] | None = None,
             voorspellingen: list[dict] | None = None) -> list[dict]:
    """Wat aandacht vraagt zonder accorderen te blokkeren: de gaten uit de skill, passages die open of niet actueel
    zijn, voorbeelden die niet passen of afwijken van wat Lex rekent, en besluiten die het beleid nog moet nemen."""
    uit: list[dict] = [_melding(g["code"], g["tekst"]) for g in gaten or []]
    actief = [d for d in dragers if d["beoordeling"] != "afgewezen"]
    open_ = sum(d["beoordeling"] == "open" for d in actief)
    if open_:
        uit.append(_melding("passage_open", _meervoud(open_, "1 passage is nog niet beoordeeld.",
                                                      "{n} passages zijn nog niet beoordeeld.")))
    weg = sum(d.get("actualiteit", "actueel") != "actueel" for d in actief)
    if weg:
        uit.append(_melding("passage_niet_actueel", _meervoud(
            weg, "1 passage is gewijzigd, verworpen of verdwenen.", "{n} passages zijn gewijzigd, verworpen of verdwenen.")))
    voorgelegd = sum(p["status"] == "gesignaleerd" and p.get("soort") == "interpretatiekeuze" for p in open_punten or [])
    beleid = sum(p["status"] == "gesignaleerd" and p.get("soort") != "interpretatiekeuze" for p in open_punten or [])
    if voorgelegd:
        uit.append(_melding("keuze_gesignaleerd", _meervoud(
            voorgelegd, "1 interpretatiekeuze is gesignaleerd aan het beleid of de wetgever.",
            "{n} interpretatiekeuzes zijn gesignaleerd aan het beleid of de wetgever.")))
    if beleid:
        uit.append(_melding("beleid_ontbreekt", _meervoud(
            beleid, "1 punt van ontbrekend uitvoeringsbeleid is gesignaleerd: het beleid ontbreekt.",
            "{n} punten van ontbrekend uitvoeringsbeleid zijn gesignaleerd: het beleid ontbreekt.")))
    janee = [x["naam"] for i in genoemde_begrippen(inhoud) if (x := (begrippen or {}).get(i))
             and (x.get("waardebereik") or {}).get("soort") == "opsomming"
             and {w.casefold() for w in x["waardebereik"].get("waarden") or []} in ({"ja", "nee"}, {"waar", "onwaar"})]
    if janee:
        uit.append(_melding("opsomming_waar_onwaar", "Een keuze uit ja en nee is waar of onwaar: geef "
                            + ", ".join(janee) + " het waardebereik waar/onwaar."))
    uit += [_melding("waarde_buiten_bereik", t) for t in _waarden_buiten_bereik(inhoud.get("voorbeelden") or [],
                                                                                 begrippen or {})]
    for v in voorspellingen or []:
        if v.get("wijkt_af"):
            uit.append(_melding("voorspelling_wijkt_af", f"Voorbeeld {v['nr']}: {v['wijkt_af']}"))
    voorbeelden = inhoud.get("voorbeelden") or []
    zelf = sum(bool(v.get("door")) and v.get("beoordeeld_door") == v.get("door") for v in voorbeelden
               if v.get("oordeel", "open") != "open")
    if zelf:
        uit.append(_melding("zelf_beoordeeld", _meervoud(zelf, "1 voorbeeld is beoordeeld door wie het maakte.",
                                                         "{n} voorbeelden zijn beoordeeld door wie ze maakte.")))
    return uit


#: Een waarde in een definitie (M04 H2 *Parameter*: de waarde is een eigen begrip): een bedrag, een percentage, of een
#: getal of telwoord met een eenheid ("6 weken", "zes weken"). Een kaal getal is geen waarde: "art. 9 lid 1" is een
#: vindplaats. Een bekende parameterwaarde telt ook (`_noemt_waarde`).
_TELWOORD = (r"(?:\d+(?:[.,]\d+)?|een|één|twee|drie|vier|vijf|zes|zeven|acht|negen|tien|elf|twaalf|dertien|veertien|"
             r"vijftien|twintig|dertig|veertig|vijftig|zestig|honderd|duizend)")
_EENHEID = r"(?:dag|dagen|werkdagen|weken|week|maand|maanden|kwartaal|kwartalen|jaar|jaren|uur|uren|procent|euro)"
_WAARDE = re.compile(rf"€\s*\d|\d\s*%|\b{_TELWOORD}\s+{_EENHEID}\b", re.IGNORECASE)


def _noemt_waarde(definitie: str, waarden: list[dict]) -> bool:
    if _WAARDE.search(definitie):
        return True
    tekst = f" {definitie.lower()} "
    for w in waarden:
        waarde = " ".join(x for x in (w.get("waarde") or "", w.get("eenheid") or "") if x).strip().lower()
        if waarde and re.search(rf"(?<![\w]){re.escape(waarde)}(?![\w])", tekst):
            return True
    return False


#: Het regelbegrip heet "bepalen <uitvoer>" (boek stap 3b; ADR-021 §1).
_BEPALEN = re.compile(r"^\s*(?:het\s+)?bepalen\b", re.IGNORECASE)
#: "bepalen van de/het/een …": de vorm is "bepalen <uitvoer>", zonder lidwoord en voorzetsel (besluit eigenaar 24 nov
#: 2026). Een "van" dat bij de uitvoer zelf hoort ("bepalen termijn van betaling") valt hier niet onder.
_BEPALEN_VAN = re.compile(r"^(\s*(?:het\s+)?bepalen)\s+van\s+(?:de|het|een)\s+(?=\S)", re.IGNORECASE)


def regelbegrip_voorstel(naam: str) -> str | None:
    """De naam in de vorm "bepalen <uitvoer>" als `naam` "bepalen van de/het …" is, anders None."""
    m = _BEPALEN_VAN.match(naam)
    return f"{m.group(1).strip()} {naam[m.end():]}" if m else None


def regelbegrip_naam(uitvoer: str) -> str:
    """De naam van het regelbegrip bij een uitvoer: "bepalen ‹uitvoer›" (ADR-021 §1)."""
    return f"bepalen {' '.join(uitvoer.split())}"


#: De rollen waarmee een begrip op een formulering rust (niet `afgeleid` en niet `context`).
_OP_FORMULERING = ("duiding", "definitie")


def contextbronnen(bron_iris, context: list[str]) -> list[str]:
    """De bronselecties met de rol context (hun bron-IRI's uit `context`) waaronder een van deze bronnodes valt: het gat
    `rust_op_contextbron`. Eén regel voor de regels (`regel_gaten`) en de herleiding (`werkgebied_herleiding`)."""
    return sorted({c for iri in bron_iris for c in context if iri and iri.startswith(c)})


def regel_gaten(inhoud: dict, dragers: list[dict], begrippen: dict[str, dict], g: dict) -> list[dict]:
    """De gaten van het regelobject (plek `regel` in de skill) die in v2 nog iets zeggen. `g` komt uit `_gatgegevens`.
    Wat de termen al uitsluiten (een voorwaarde zonder markering of begrip, een verwijzing naar een geval, een
    uitkomstbegrip dat geen invoer is), meet het niet meer. Alleen lezen; een signaal, geen poort."""
    uit: list[dict] = []
    actief = [d for d in dragers if d["beoordeling"] != "afgewezen"]
    naam = begrippen.get(inhoud["regelbegrip_id"], {}).get("naam", "")
    if naam and not _BEPALEN.match(naam):
        uit.append(gat("regelbegrip_zonder_bepalen"))
    elif naam and (voorstel := regelbegrip_voorstel(naam)):
        uit.append(gat("regelbegrip_bepalen_van", naam=naam, voorstel=voorstel))
    rollen = afgeleid(inhoud, begrippen)
    for p in rollen["parameters"]:
        b = begrippen.get(p, {})
        if not any(w.get("geldig_vanaf") for w in g["waarden"].get(p, [])):
            uit.append(gat("parameter_zonder_tijdvak", naam=b.get("naam") or p))
        if _noemt_waarde(b.get("definitie") or "", g["waarden"].get(p, [])):
            uit.append(gat("parameterwaarde_in_definitie", naam=b.get("naam") or p))
    for i in rollen["invoer"]:
        if i not in g["uitvoeren"] and not g["rollen"].get(i, set()) & set(_OP_FORMULERING):
            uit.append(gat("impliciete_invoer", naam=begrippen.get(i, {}).get("naam") or i))
    context = contextbronnen([(d.get("bewijs") or {}).get("eigenaar_iri", "") for d in actief], g["context"])
    if context:
        uit.append(gat("rust_op_contextbron", bron=", ".join(g["labels"].get(c, c) for c in context)))
    grondslag = {d["element_id"] for d in actief}
    for op in g["operatoren"]:
        if op["binnen"] & grondslag and op["id"] not in g["met_begrip"]:
            uit.append(gat("operator_zonder_begrip", tekst=op["tekst"]))
    return uit


def _binnen(ankers: list[dict], om: list[dict]) -> bool:
    return any(a.get("bron_iri") == o.get("bron_iri") and o.get("start", 0) <= a.get("start", -1)
               and a.get("eind", 0) <= o.get("eind", -1) for a in ankers for o in om)


async def _gatgegevens(conn, werkgebied_id: str, rows, dragers: dict[str, list[dict]]) -> dict:
    """Alles wat `regel_gaten` en de relaties lezen, in een paar queries voor alle regels samen."""
    alle_dragers = [d for ds in dragers.values() for d in ds if d["beoordeling"] != "afgewezen"]
    # De operatoren in de laag van een passage, binnen haar span (alleen de lagen die geraakt zijn: geïndexeerd).
    lagen = {(d.get("bewijs") or {}).get("laag_id") for d in alle_dragers} - {None, ""}
    operatoren = []
    if lagen:
        e = db.annotatie_v2_elementen
        for r in (await conn.execute(select(e.c.id, e.c.inhoud).where(e.c.laag_id.in_(sorted(lagen))))).all():
            el = r.inhoud or {}
            if el.get("klasse") != "Operator" or el.get("lifecycle") in ("rejected", "vervangen"):
                continue
            binnen = {d["element_id"] for d in alle_dragers
                      if _binnen(el.get("ankers") or [], (d.get("bewijs") or {}).get("ankers") or [])}
            if binnen:
                operatoren.append({"id": r.id, "tekst": el.get("tekst", ""), "binnen": binnen})
    elementen = {d["element_id"] for d in alle_dragers} | {o["id"] for o in operatoren}
    invoer = {i for r in rows for i in begrippen_in_termen(r.inhoud)}
    k = db.begrip_koppelingen
    koppel = (await conn.execute(select(k.c.element_id, k.c.begrip_id, k.c.rol).where(
        k.c.werkgebied_id == werkgebied_id, k.c.verwijderd.is_(None),
        (k.c.element_id.in_(sorted(elementen)) | k.c.begrip_id.in_(sorted(invoer)))))).all() if elementen or invoer else []
    rollen: dict[str, set[str]] = {}
    for x in koppel:
        rollen.setdefault(x.begrip_id, set()).add(x.rol)
    w = db.parameter_waarden
    waarden: dict[str, list[dict]] = {}
    for x in (await conn.execute(select(w.c.parameter_begrip_id, w.c.geldig_vanaf, w.c.waarde, w.c.eenheid).where(
            w.c.werkgebied_id == werkgebied_id, w.c.verwijderd.is_(None)))).all():
        waarden.setdefault(x.parameter_begrip_id, []).append(
            {"geldig_vanaf": x.geldig_vanaf, "waarde": x.waarde, "eenheid": x.eenheid})
    s = db.werkgebied_bronselecties
    ctx = (await conn.execute(select(s.c.bron_iri, s.c.label).where(
        s.c.werkgebied_id == werkgebied_id, s.c.rol == "context"))).all()
    r = db.regels
    alle = (await conn.execute(select(r.c.id, r.c.inhoud, r.c.status).where(r.c.werkgebied_id == werkgebied_id))).all()
    geldig = [x for x in alle if x.status not in ("vervangen", "afgewezen")]
    b = db.begrippen
    ids = sorted({x.inhoud["regelbegrip_id"] for x in alle})
    namen = {x.id: (x.inhoud or {}).get("naam", "") for x in (await conn.execute(
        select(b.c.id, b.c.inhoud).where(b.c.id.in_(ids))))} if ids else {}
    regels = {x.id: {"status": x.status, "uitvoer": x.inhoud["uitvoer_begrip_id"],
                     "termen": begrippen_in_termen(x.inhoud), "naam": namen.get(x.inhoud["regelbegrip_id"], "")}
              for x in alle}
    return {"regels": regels, "met_begrip": {x.element_id for x in koppel}, "rollen": rollen, "waarden": waarden,
            "context": [c.bron_iri for c in ctx], "labels": {c.bron_iri: c.label or c.bron_iri for c in ctx},
            "operatoren": operatoren, "uitvoeren": {x.inhoud["uitvoer_begrip_id"] for x in geldig},
            "geldig": {x.id for x in geldig}}


def _passage(d: dict) -> dict:
    """Een passage zoals de regel haar toont (ADR-021 bijlage A): de markering met klasse, tekst en vindplaats, de weg
    naar de wettekst (`bronreferentie`: de jci, anders het anker) en haar beoordeling. `koppeling_id` is de sleutel voor
    beoordelen en ontkoppelen."""
    b, bron = d.get("bewijs") or {}, d.get("bron") or {}
    return {"koppeling_id": d["id"], "element_id": d["element_id"], "klasse": b.get("klasse", ""),
            "tekst": b.get("tekst", ""), "vindplaats": b.get("vindplaats", ""),
            "bronreferentie": bron.get("jci") or bron.get("bron_url") or bron.get("url") or "", "bron": bron,
            "beoordeling": d["beoordeling"], "actueel": d.get("actualiteit", "actueel") == "actueel",
            "actualiteit": d.get("actualiteit", "actueel"), "motivering": d.get("motivering", ""),
            "beoordeeld_door": d.get("beoordeeld_door"), "beoordeeld_op": d.get("beoordeeld_op"),
            "toegevoegd_door": d.get("toegevoegd_door"), "toegevoegd": d.get("toegevoegd"),
            **({"bron_verwijderd": d["bron_verwijderd"]} if d.get("bron_verwijderd") else {})}


def _begripkort(bid: str, begrippen: dict[str, dict]) -> dict:
    b = begrippen.get(bid) or {}
    return {"id": bid, "naam": b.get("naam", ""), "status": b.get("status", ""), "klasse": b.get("klasse", ""),
            **({"waardebereik": b["waardebereik"]} if b.get("waardebereik") else {})}


def relaties(regel_id: str, inhoud: dict, begrippen: dict[str, dict], g: dict) -> dict:
    """Met welke begrippen en regels deze regel samenhangt (ADR-021 bijlage A), afgeleid uit de termen: de uitvoer,
    het onderwerp en de tijd, de invoer en parameters (`afgeleid`), de geldende regels die een begrip van deze regel
    afleiden (`afgeleid_door`) en die de uitvoer van deze regel gebruiken (`invoer_van`)."""
    a = afgeleid(inhoud, begrippen)
    eigen = set(begrippen_in_termen(inhoud)) | {inhoud.get("onderwerp_begrip_id"), inhoud.get("tijd_begrip_id")}
    anderen = [(rid, x) for rid, x in g["regels"].items() if rid != regel_id and rid in g["geldig"]]
    uit = {"uitvoer": _begripkort(inhoud["uitvoer_begrip_id"], begrippen),
           "invoer": [_begripkort(i, begrippen) for i in a["invoer"]],
           "parameters": [_begripkort(i, begrippen) for i in a["parameters"]],
           "afgeleid_door": [{"id": rid, "naam": x["naam"]} for rid, x in anderen if x["uitvoer"] in eigen],
           "invoer_van": [{"id": rid, "naam": x["naam"]} for rid, x in anderen
                          if inhoud["uitvoer_begrip_id"] in x["termen"]]}
    for veld, sleutel in (("onderwerp", "onderwerp_begrip_id"), ("tijd", "tijd_begrip_id")):
        if inhoud.get(sleutel):
            uit[veld] = _begripkort(inhoud[sleutel], begrippen)
    return uit


def _regel(row, dragers: list[dict], begrippen: dict[str, dict], open_punten: list[dict] | None = None,
           gaten: list[dict] | None = None, geerfd: list[dict] | None = None, opvolging: dict | None = None,
           samenhang: dict | None = None, afleiders: dict[str, list[dict]] | None = None) -> dict:
    """De regel zoals de api hem toont. `afleiders`: per uitvoerbegrip de geldende regels in het werkgebied die het
    afleiden (`{id, naam}`); elk item van `begrippen` krijgt daaruit `afgeleid_door`, zonder deze regel zelf."""
    namen = {i: b["naam"] for i, b in begrippen.items()}
    inhoud = row.inhoud
    voorspellingen = regel_rekenen.voorspellingen(inhoud, begrippen)
    uit = {"id": row.id, "werkgebied_id": row.werkgebied_id, "status": row.status, "revisie": row.revisie,
           "herkomst": row.herkomst, "opvolger_van": row.opvolger_van, "vervangen_door": row.vervangen_door,
           # De opvolging met de namen erbij: wie deze regel verving en welke regels hij verving.
           "opvolging": opvolging or {"vervangen_door": None, "vervangt": []},
           "inhoud": inhoud,
           "naam": namen.get(inhoud["regelbegrip_id"], ""), "uitvoer": namen.get(inhoud["uitvoer_begrip_id"], ""),
           "regeltekst": regeltekst(inhoud, namen, begrippen),
           "begrippen": {i: {**begrippen[i], "afgeleid_door": [x for x in (afleiders or {}).get(i, [])
                                                                if x["id"] != row.id]}
                         for i in genoemde_begrippen(inhoud) if i in begrippen},
           "afgeleid": afgeleid(inhoud, begrippen), "relaties": samenhang or {},
           "passages": [_passage(d) for d in dragers], "poort": poort(inhoud, dragers, begrippen, open_punten, geerfd),
           "voorspellingen": voorspellingen,
           "signalen": signalen(inhoud, dragers, open_punten, begrippen, gaten, voorspellingen), "gaten": gaten or [],
           "open_punten": {"open": sum(p["status"] == "open" for p in open_punten or []),
                           "totaal": len(open_punten or []), "bij_voorganger": len(geerfd or [])},
           "aangemaakt_door": row.aangemaakt_door, "aangemaakt": _iso(row.aangemaakt), "gewijzigd": _iso(row.gewijzigd),
           "geaccordeerd_door": row.geaccordeerd_door, "geaccordeerd_op": _iso(row.geaccordeerd_op),
           "geaccordeerd_revisie": row.geaccordeerd_revisie}
    # De weergavestatus: één status op het scherm, met de reden als er iets te doen is.
    return {**uit, "stand": weergavestatus.regel_kaart(uit)}


async def _open_punten_van(conn, werkgebied_id: str, regel_ids: list[str]) -> dict[str, list[dict]]:
    """Per regel de open punten die eraan of aan een van zijn gevallen hangen, licht: soort, status en vraag. Alleen
    lezen; het object en zijn besluitroute zijn van `open_punt_store`."""
    if not regel_ids:
        return {}
    t = db.open_punten
    rows = (await conn.execute(select(t.c.id, t.c.status, t.c.inhoud).where(t.c.werkgebied_id == werkgebied_id)
                               .order_by(t.c.aangemaakt, t.c.id))).all()
    uit: dict[str, list[dict]] = {}
    for x in rows:
        regels = {a["id"] for a in x.inhoud.get("hangt_aan", []) if a.get("soort") in ("regel", "geval")}
        for rid in regels & set(regel_ids):
            uit.setdefault(rid, []).append({
                "id": x.id, "status": x.status, "soort": x.inhoud["soort"], "vraag": x.inhoud.get("vraag", ""),
                "gevallen": [a.get("geval", "") for a in x.inhoud.get("hangt_aan", [])
                             if a.get("soort") == "geval" and a.get("id") == rid]})
    return uit


async def _voorgangers(conn, werkgebied_id: str, regel_ids: list[str]) -> dict[str, list[str]]:
    """Per regel de regels die door hem zijn vervangen (`vervangen_door`)."""
    if not regel_ids:
        return {}
    r = db.regels
    uit: dict[str, list[str]] = {}
    for x in (await conn.execute(select(r.c.id, r.c.vervangen_door).where(
            r.c.werkgebied_id == werkgebied_id, r.c.vervangen_door.in_(regel_ids)).order_by(r.c.aangemaakt, r.c.id))).all():
        uit.setdefault(x.vervangen_door, []).append(x.id)
    return uit


async def _lees(conn, werkgebied_id: str, rows) -> list[dict]:
    dragers = await _dragers_van(conn, werkgebied_id, [r.id for r in rows])
    begrippen = await _begrippen(conn, werkgebied_id, {i for r in rows for i in genoemde_begrippen(r.inhoud)})
    voor = await _voorgangers(conn, werkgebied_id, [r.id for r in rows])
    punten = await _open_punten_van(conn, werkgebied_id, [r.id for r in rows] + [v for vs in voor.values() for v in vs])
    g = await _gatgegevens(conn, werkgebied_id, rows, dragers)
    naam = {rid: x["naam"] for rid, x in g["regels"].items()}
    kort_ = lambda rid: {"id": rid, "naam": naam.get(rid, "")}  # noqa: E731
    # Per begrip de geldende regels die het als uitvoer hebben: dezelfde gegevens als `relaties.afgeleid_door`.
    afleiders: dict[str, list[dict]] = {}
    for rid, x in g["regels"].items():
        if rid in g["geldig"]:
            afleiders.setdefault(x["uitvoer"], []).append(kort_(rid))

    def opvolging(r) -> dict:
        vervangt = list(dict.fromkeys([*([r.opvolger_van] if r.opvolger_van else []), *voor.get(r.id, [])]))
        return {"vervangen_door": kort_(r.vervangen_door) if r.vervangen_door else None,
                "vervangt": [kort_(v) for v in vervangt]}
    return [_regel(r, dragers.get(r.id, []), begrippen, punten.get(r.id, []),
                   regel_gaten(r.inhoud, dragers.get(r.id, []), begrippen, g),
                   [p for v in voor.get(r.id, []) for p in punten.get(v, [])], opvolging(r),
                   relaties(r.id, r.inhoud, begrippen, g), afleiders) for r in rows]


def voorbeeld_invoer(v: dict, begrippen: dict[str, dict]) -> str:
    """De waarden van een voorbeeld als één regel tekst ("leeftijd: 18; inkomen: onbekend"), voor export en lijsten."""
    return "; ".join(f"{(begrippen.get(w['begrip_id']) or {}).get('naam') or w['begrip_id']}: {w['waarde']}"
                     for w in v.get("waarden") or [])


def smalle_voorbeelden(regel: dict) -> list[dict]:
    """De voorbeelden met hun nummer en de voorspelling van Lex (`voorspelling`, niet bewaard), zonder de rest van de
    regel (`GET …/regels/{id}/voorbeelden`). `invoer` is de tekstvorm van de waarden, voor export en lijsten."""
    voorspeld = {x["nr"]: x for x in regel.get("voorspellingen") or []}
    begrippen = regel.get("begrippen") or {}
    return [{"nr": i, **{k: v.get(k, "") for k in ("geval", "uitvoer", "oordeel", "toelichting", "door",
                                                      "beoordeeld_door", "beoordeeld_op")},
             "waarden": v.get("waarden") or [], "invoer": voorbeeld_invoer(v, begrippen),
             "voorspelling": voorspeld.get(i)}
            for i, v in enumerate(regel["inhoud"].get("voorbeelden") or [], start=1)]


def stand(regel: dict) -> dict:
    """De stand van een regel zonder inhoud, passages en begrippen (`?vorm=kort`)."""
    return {"id": regel["id"], "revisie": regel["revisie"], "status": regel["status"],
            "vervangen_door": regel.get("vervangen_door"), "opvolger_van": regel.get("opvolger_van"),
            "opvolging": regel.get("opvolging"), "poort": regel["poort"], "signalen": regel["signalen"],
            "open_punten": regel["open_punten"], "stand": regel.get("stand")}


def kort(regel: dict) -> dict:
    return stand(regel)


def _niet_gevonden() -> HTTPException:
    return HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze afleidingsregel bestaat niet (meer)."})


async def haal(werkgebied_id: str, regel_id: str) -> dict:
    r = db.regels
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        row = (await conn.execute(select(r).where(r.c.id == regel_id, r.c.werkgebied_id == werkgebied_id))).first()
        if row is None:
            raise _niet_gevonden()
        return (await _lees(conn, werkgebied_id, [row]))[0]


async def lijst(werkgebied_id: str) -> list[dict]:
    r = db.regels
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        rows = (await conn.execute(select(r).where(r.c.werkgebied_id == werkgebied_id)
                                   .order_by(r.c.aangemaakt, r.c.id))).all()
        return await _lees(conn, werkgebied_id, rows)


STATUS_VOLGORDE = {"concept": 0, "geaccordeerd": 1, "afgewezen": 2, "vervangen": 3}


async def overzicht(q: str = "", status: list[str] | None = None, werkgebied_id: str | None = None,
                    door: str | None = None, stand: str | None = None) -> dict:
    """De regels van alle werkgebieden als lichte rij, voor het overzicht in de zijbalk (zoals `GET /v1/begrippen`).
    Zoeken op de naam, de uitvoer en de regeltekst; `door` beperkt tot regels waarvan deze gebruiker een revisie maakte.
    `stand` filtert op de weergavestatus. De tellers gelden voor dezelfde filters zonder het status- en standfilter."""
    from .begrippen_overzicht import normaal
    r, w, b, rev = db.regels, db.werkgebieden, db.begrippen, db.regel_revisies
    sel = select(r, w.c.naam.label("wg_naam")).join_from(r, w, r.c.werkgebied_id == w.c.id)
    if werkgebied_id:
        sel = sel.where(r.c.werkgebied_id == werkgebied_id)
    if door:
        sel = sel.where(r.c.id.in_(select(rev.c.regel_id).where(rev.c.actor == door)))
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(sel.order_by(r.c.gewijzigd.desc(), r.c.id))).all()
        ids = {i for x in rows for i in genoemde_begrippen(x.inhoud)}
        namen = {x.id: (x.inhoud or {}).get("naam", "") for x in (await conn.execute(
            select(b.c.id, b.c.inhoud).where(b.c.id.in_(sorted(ids))))).all()} if ids else {}
    regelnaam = {x.id: namen.get(x.inhoud["regelbegrip_id"], "") for x in rows}
    voorgangers: dict[str, list[str]] = {}
    for x in rows:
        if x.vervangen_door:
            voorgangers.setdefault(x.vervangen_door, []).append(x.id)
    kort_ = lambda rid: {"id": rid, "naam": regelnaam.get(rid, "")}  # noqa: E731
    rijen = []
    for x in rows:
        vervangt = list(dict.fromkeys([*([x.opvolger_van] if x.opvolger_van else []), *voorgangers.get(x.id, [])]))
        rijen.append({"id": x.id, "werkgebied_id": x.werkgebied_id, "werkgebied_naam": x.wg_naam or "",
                      "naam": regelnaam[x.id], "uitvoer": namen.get(x.inhoud["uitvoer_begrip_id"], ""),
                      "status": x.status, "revisie": x.revisie, "soort": x.inhoud["soort"],
                      "gevallen": len(x.inhoud["gevallen"]), "regeltekst": regeltekst(x.inhoud, namen)["tekst"],
                      "herkomst": x.herkomst, "gewijzigd": _iso(x.gewijzigd),
                      "stand": weergavestatus.van_regel(x.status, herkomst=x.herkomst, gevallen=x.inhoud["gevallen"],
                                                        voorbeelden=x.inhoud.get("voorbeelden") or ()),
                      "opvolging": {"vervangen_door": kort_(x.vervangen_door) if x.vervangen_door else None,
                                    "vervangt": [kort_(v) for v in vervangt]}})
    vraag = normaal(q)
    gevonden = [x for x in rijen if not vraag or all(
        woord in normaal(" ".join([x["naam"], x["uitvoer"], x["regeltekst"]])) for woord in vraag.split())]
    per_status: dict[str, int] = {}
    for rij in gevonden:
        per_status[rij["status"]] = per_status.get(rij["status"], 0) + 1
    per_stand = weergavestatus.tellers(x["stand"] for x in gevonden)
    if status:
        gevonden = [x for x in gevonden if x["status"] in status]
    if stand:
        gevonden = [x for x in gevonden if x["stand"]["status"] == stand]
    gevonden.sort(key=lambda x: (STATUS_VOLGORDE.get(x["status"], 9), normaal(x["naam"]), x["id"]))
    return {"resultaten": gevonden, "totaal": len(gevonden), "per_status": per_status, "per_stand": per_stand}


#: Zoveel regels noemt de samenvatting van een werkgebied (`samenvatting`, voor het dossier van Lex).
MAX_SAMENVATTING = 12


async def samenvatting(werkgebied_id: str) -> dict:
    """De afleidingsregels van een werkgebied in het kort: een telling per status en per regel naam, uitvoer, status en
    het aantal gevallen, de geldende eerst."""
    rijen = (await overzicht(werkgebied_id=werkgebied_id))["resultaten"]
    telling: dict[str, int] = {}
    for x in rijen:
        telling[x["status"]] = telling.get(x["status"], 0) + 1
    return {"telling": telling, "afgekapt": max(0, len(rijen) - MAX_SAMENVATTING),
            "regels": [{k: x[k] for k in ("id", "naam", "uitvoer", "status", "soort", "gevallen")}
                       for x in rijen[:MAX_SAMENVATTING]]}


def keten(regels: list[dict]) -> dict:
    """De afleidingshiërarchie, afgeleid. Pijlen van de regel die een begrip afleidt naar de regel die het als invoer
    gebruikt; de volgorde van onder naar boven; basisgegevens (invoer zonder regel) en signalen."""
    actief = [x for x in regels if x["status"] not in ("vervangen", "afgewezen")]
    door: dict[str, list[str]] = {}
    for x in actief:
        door.setdefault(x["inhoud"]["uitvoer_begrip_id"], []).append(x["id"])
    pijlen: list[dict] = []
    basis: dict[str, str] = {}
    for x in actief:
        for i in x["afgeleid"]["invoer"]:
            bronnen = door.get(i, [])
            pijlen += [{"van": van, "naar": x["id"], "begrip_id": i, "via": "invoer"} for van in bronnen]
            if not bronnen:
                basis.setdefault(i, x["begrippen"].get(i, {}).get("naam", ""))
    sig = _ketensignalen(actief, door)
    volgorde = _van_onder_naar_boven(actief, pijlen, sig)
    return {"regels": [{"id": x["id"], "naam": x["naam"], "uitvoer": x["uitvoer"], "status": x["status"],
                        "soort": x["inhoud"]["soort"], "gevallen": len(x["inhoud"]["gevallen"])} for x in actief],
            "volgorde": volgorde, "pijlen": pijlen,
            "basisgegevens": [{"begrip_id": k, "naam": v} for k, v in basis.items()], "signalen": sig}


def _signaal(soort: str, **velden) -> dict:
    g = gat(soort)
    return {"soort": soort, "code": g["code"], **velden, "melding": g["tekst"]}


def _ketensignalen(actief: list[dict], door: dict[str, list[str]]) -> list[dict]:
    sig = [_signaal("zelfde_uitvoer", regel_ids=ids, begrip_id=uitvoer) for uitvoer, ids in door.items() if len(ids) > 1]
    per_begrip: dict[str, set[str]] = {}
    for x in actief:
        per_begrip.setdefault(x["inhoud"]["regelbegrip_id"], set()).add(x["inhoud"]["uitvoer_begrip_id"])
    sig += [_signaal("regelbegrip_meer_uitvoeren", begrip_id=begrip,
                     regel_ids=[x["id"] for x in actief if x["inhoud"]["regelbegrip_id"] == begrip])
            for begrip, uitvoeren in per_begrip.items() if len(uitvoeren) > 1]
    return sig


def _van_onder_naar_boven(actief: list[dict], pijlen: list[dict], sig: list[dict]) -> list[str]:
    """Van onder naar boven: een regel komt na alles waar hij op volgt (Kahn); wat overblijft zit in een kring."""
    na = {x["id"]: {p["van"] for p in pijlen if p["naar"] == x["id"] and p["van"] != x["id"]} for x in actief}
    volgorde: list[str] = []
    rest = dict(na)
    plek = {x["id"]: n for n, x in enumerate(actief)}
    while rest:
        klaar = sorted((i for i, v in rest.items() if not (v - set(volgorde))), key=plek.__getitem__)
        if not klaar:
            sig.append({"soort": "kring", "regel_ids": sorted(rest),
                        "melding": "Deze regels leiden elkaars invoer af: een kring."})
            volgorde += sorted(rest)
            break
        volgorde += klaar
        for i in klaar:
            rest.pop(i)
    return volgorde


async def hierarchie(werkgebied_id: str) -> dict:
    return keten(await lijst(werkgebied_id))


async def revisies(werkgebied_id: str, regel_id: str, limit: int = 100, kort: bool = False) -> list[dict]:
    """De revisies, nieuwste eerst. `kort`: zonder de inhoud per revisie."""
    await haal(werkgebied_id, regel_id)
    t = db.regel_revisies
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(t).where(t.c.regel_id == regel_id).order_by(t.c.revisie.desc())
                                   .limit(limit))).all()
    return [{"revisie": r.revisie, "actie": r.actie, "detail": r.detail, "status": r.status,
             **({} if kort else {"inhoud": r.inhoud}), "actor": r.actor, "tijdstip": _iso(r.tijdstip)} for r in rows]


# --- toetsen -----------------------------------------------------------------------------------------

async def in_vaste_vorm(conn, werkgebied_id: str, inhoud: dict) -> dict:
    """Waar en onwaar in één vorm waar het waardebereik waar/onwaar is (`regel_rekenen.in_vaste_vorm`); vóór het
    vergelijken met de bewaarde inhoud, zodat "ja" voor een bewaard "waar" geen wijziging is."""
    return regel_rekenen.in_vaste_vorm(inhoud, await _begrippen(conn, werkgebied_id, set(genoemde_begrippen(inhoud))))


async def _toets_begrippen(conn, werkgebied_id: str, inhoud: dict) -> dict[str, dict]:
    """Elk begrip dat de regel noemt, bestaat in dit werkgebied (422 `begrip_onbekend`) en is niet vervangen (409); een
    voorbeeld geeft alleen waarden voor invoer en parameters (422 `waarde_geen_invoer`)."""
    ids = set(genoemde_begrippen(inhoud))
    gevonden = await _begrippen(conn, werkgebied_id, ids)
    onbekend = sorted(ids - set(gevonden))
    if onbekend:
        raise HTTPException(422, {"fout": "begrip_onbekend", "begrip_ids": onbekend,
                                  "melding": "Een regel noemt alleen begrippen die er zijn: maak het begrip eerst op "
                                             "Begrippen."})
    vervangen = [gevonden[i]["naam"] for i in sorted(ids) if gevonden[i]["status"] == "vervangen"]
    if vervangen:
        raise HTTPException(409, {"fout": "vervangen", "melding": "Een regel noemt geen vervangen begrip: "
                                  + ", ".join(vervangen) + ". Gebruik de opvolger."})
    rollen = afgeleid(inhoud, gevonden)
    mag = set(rollen["invoer"]) | set(rollen["parameters"])
    vreemd = sorted({w["begrip_id"] for v in inhoud.get("voorbeelden") or [] for w in v.get("waarden") or []} - mag)
    if vreemd:
        raise HTTPException(422, {"fout": "waarde_geen_invoer", "begrip_ids": vreemd,
                                  "melding": "Een voorbeeld geeft een waarde voor een begrip dat geen invoer van de "
                                             "regel is: " + opsomming([(gevonden.get(i) or {}).get("naam") or i
                                                                       for i in vreemd]) + "."})
    return gevonden


# --- schrijven ---------------------------------------------------------------------------------------

def _compact(term: dict) -> dict:
    """Een term zoals hij wordt bewaard: alleen wat bij zijn soort hoort."""
    veld = {"begrip": "begrip_id", "woord": "woord", "waarde": "waarde"}[term["soort"]]
    return {"soort": term["soort"], veld: term[veld]}


#: Optionele velden die leeg niet bewaard worden (het lidwoord wel: leeg betekent "geen lidwoord").
_OPTIONEEL = ("onderwerp_begrip_id", "tijd_begrip_id", "uitleg", "toelichting", "eigenaar", "geldig_vanaf", "geldig_tot",
              "interpretatiebronnen")


def inhoud_van(model) -> dict:
    """De inhoud zoals ze wordt bewaard: termen compact, zonder lege optionele velden, zodat een gelijke PATCH geen
    nieuwe revisie geeft."""
    inhoud = model.model_dump(mode="json") if hasattr(model, "model_dump") else dict(model)
    for g in inhoud["gevallen"]:
        g["uitkomst"] = [_compact(t) for t in g.get("uitkomst") or []]
        for deel in (g.get("voorwaarden") or {}).get("delen") or []:
            for v in deel.get("voorwaarden") or [deel]:
                v["termen"] = [_compact(t) for t in v["termen"]]
        if g.get("voorwaarden") is None:
            g.pop("voorwaarden", None)
    for veld in _OPTIONEEL:
        if not inhoud.get(veld):
            inhoud.pop(veld, None)
    return inhoud


async def _revisieregel(conn, regel_id, revisie, actie, detail, status, inhoud, actor, tijdstip):
    await conn.execute(insert(db.regel_revisies).values(
        regel_id=regel_id, revisie=revisie, actie=actie, detail=detail, status=status, inhoud=inhoud, actor=actor,
        tijdstip=tijdstip))


async def _voeg_dragers_toe(conn, werkgebied_id: str, regel_id: str, element_ids: list[str], bewijs: dict[str, dict],
                            actor: str, beoordeling: str = "open") -> list[str]:
    """Koppelt de passages die er nog niet zijn; geeft hun element-id's."""
    d = db.regel_dragers
    al = set((await conn.execute(select(d.c.element_id).where(d.c.regel_id == regel_id, d.c.verwijderd.is_(None))))
             .scalars().all())
    nieuw, nu = [], db.utcnow()
    for e in dict.fromkeys(element_ids):
        if e in al:
            continue
        akkoord = beoordeling == "akkoord"
        await conn.execute(insert(d).values(
            id=str(uuid.uuid4()), regel_id=regel_id, werkgebied_id=werkgebied_id, element_id=e, rol="grondslag",
            geval="", bewijs=bewijs[e], beoordeling=beoordeling, beoordeeld_door=actor if akkoord else None,
            beoordeeld_op=nu if akkoord else None, toegevoegd_door=actor, toegevoegd=nu))
        nieuw.append(e)
    return nieuw


def voorbeelden_na(oud: list[dict], nieuw: list[dict], actor: str) -> list[dict]:
    """De voorbeelden na een schrijfactie. Een voorbeeld dat er al was (zelfde geval, waarden en uitvoer), houdt zijn
    oordeel en wie het maakte en beoordeelde. Een nieuw of gewijzigd voorbeeld is van de actor en `open`: een oordeel
    komt alleen via `beoordeel_voorbeeld`, zodat maken en beoordelen twee handelingen zijn."""
    def sleutel(v: dict) -> tuple:
        return ((v.get("geval") or "").strip(), " ".join((v.get("uitvoer") or "").split()),
                tuple(sorted((w["begrip_id"], w["waarde"].strip()) for w in v.get("waarden") or [])))
    over: dict[tuple, list[dict]] = {}
    for v in oud:
        over.setdefault(sleutel(v), []).append(v)
    uit = []
    for v in nieuw:
        bestaand = over[sleutel(v)].pop(0) if over.get(sleutel(v)) else None
        if bestaand:
            uit.append({**v, **{k: bestaand.get(k, d) for k, d in
                                (("oordeel", "open"), ("door", ""), ("beoordeeld_door", ""), ("beoordeeld_op", ""))}})
        else:
            uit.append({**v, "oordeel": "open", "door": actor, "beoordeeld_door": "", "beoordeeld_op": ""})
    return uit


#: De velden waarvan een wijziging elk oordeel raakt: een andere regel maakt van elk voorbeeld een ander voorbeeld.
#: Uitleg, toelichting, eigenaar, geldigheid, interpretatiebronnen en lidwoord doen dat niet.
_INHOUD_VOOR_ALLE = ("soort", "regelbegrip_id", "uitvoer_begrip_id", "onderwerp_begrip_id", "tijd_begrip_id", "gevallen")


def heropen_oordelen(oud: dict, nieuw: dict) -> list[int]:
    """Zet het oordeel over een voorbeeld terug op `open` als de regel zelf veranderde (`_INHOUD_VOOR_ALLE`): een
    oordeel slaat op een versie van de regel. Wijzigt `nieuw["voorbeelden"]` en geeft de nummers (vanaf 1) terug."""
    if all((oud.get(k) or None) == (nieuw.get(k) or None) for k in _INHOUD_VOOR_ALLE):
        return []
    uit = []
    for nr, v in enumerate(nieuw.get("voorbeelden") or [], start=1):
        if v.get("oordeel", "open") != "open":
            v.update(oordeel="open", beoordeeld_door="", beoordeeld_op="")
            uit.append(nr)
    return uit


async def maak(werkgebied: dict, invoer: RegelAanmaak, actor: str, resolve: Resolver) -> dict:
    """Een nieuwe regel, als concept, met zijn passages."""
    inhoud = inhoud_van(invoer.inhoud)
    inhoud["voorbeelden"] = voorbeelden_na([], inhoud.get("voorbeelden") or [], actor)
    bewijs = await begrip_store.bewijzen(werkgebied, invoer.element_ids, resolve)
    wid, rid, nu = werkgebied["id"], str(uuid.uuid4()), db.utcnow()
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, wid, slot=True)
        regel_rekenen.in_vaste_vorm(inhoud, await _toets_begrippen(conn, wid, inhoud))
        await conn.execute(insert(db.regels).values(
            id=rid, werkgebied_id=wid, status="concept", revisie=1, inhoud=inhoud, herkomst=invoer.herkomst,
            aangemaakt_door=actor, aangemaakt=nu, gewijzigd=nu))
        nieuw = await _voeg_dragers_toe(conn, wid, rid, invoer.element_ids, bewijs, actor)
        detail = {"regelbegrip_id": inhoud["regelbegrip_id"], "uitvoer_begrip_id": inhoud["uitvoer_begrip_id"],
                  "element_ids": nieuw, "herkomst": invoer.herkomst}
        await _revisieregel(conn, rid, 1, "regel-aangemaakt", detail, "concept", inhoud, actor, nu)
        await werkgebied_audit(conn, wid, actor, "regel-aangemaakt", {**detail, "regel_id": rid, "regel_revisie": 1})
    return await haal(wid, rid)


@asynccontextmanager
async def _gewijzigd_in(conn, werkgebied_id: str, regel_id: str, verwacht: int, actor: str, actie: str, detail: dict):
    """Werkgebiedslot, regelslot, revisietoets; daarna revisie +1, revisiekopie en audit. De aanroeper muteert via
    `stand` (`inhoud`, `status`, `waarden`, `geen_wijziging`); `detail` wordt pas ná het blok gelezen."""
    r = db.regels
    await werkgebied_rij(conn, werkgebied_id, slot=True)
    row = (await conn.execute(select(r).where(r.c.id == regel_id, r.c.werkgebied_id == werkgebied_id)
                              .with_for_update())).first()
    if row is None:
        raise _niet_gevonden()
    if row.status == "vervangen":
        raise HTTPException(409, {"fout": "vervangen", "melding": "Deze regel is vervangen en alleen nog te lezen."})
    toets_revisie(row.revisie, verwacht, "deze regel")
    stand = {"inhoud": row.inhoud, "status": None, "waarden": {}, "geen_wijziging": False}
    yield row, stand  # NOSONAR: na de yield staat het wegschrijven, dat alleen bij succes mag; bij een fout niets schrijven is bedoeld
    if stand["geen_wijziging"]:
        return
    status = stand["status"] or ("concept" if row.status in GEACCORDEERD else row.status)
    nieuw, nu = row.revisie + 1, db.utcnow()
    await conn.execute(update(r).where(r.c.id == regel_id).values(
        revisie=nieuw, gewijzigd=nu, status=status, inhoud=stand["inhoud"], **stand["waarden"]))
    await _revisieregel(conn, regel_id, nieuw, actie, detail, status, stand["inhoud"], actor, nu)
    await werkgebied_audit(conn, werkgebied_id, actor, actie, {**detail, "regel_id": regel_id, "regel_revisie": nieuw})


def _contractfout(fout: ValidationError) -> HTTPException:
    eerste = fout.errors()[0] if fout.errors() else {}
    plek = ".".join(str(x) for x in eerste.get("loc", ()))
    return HTTPException(422, {"fout": "contract", "melding": f"De regel past niet in het contract: "
                                                              f"{eerste.get('msg', fout)}" + (f" ({plek})." if plek
                                                                                              else "."),
                               "fouten": fout.errors(include_url=False, include_context=False)})


async def _regelbegrip(conn, werkgebied: dict, naam: str, bewijs: dict[str, dict], actor: str) -> tuple[str, bool]:
    """Het regelbegrip met deze naam (ADR-021 §1): een bestaand begrip in het werkgebied dat niet is vervangen, anders
    een nieuw. Een nieuw begrip duidt de markeringen van de klasse Afleidingsregel die nog geen begrip duiden; zonder
    zulke markering rust het als context op de eerste passage (geen begrip zonder grondslag). Geeft (id, nieuw)."""
    wid, b, k = werkgebied["id"], db.begrippen, db.begrip_koppelingen
    sleutel = " ".join(naam.split()).casefold()
    for x in (await conn.execute(select(b.c.id, b.c.inhoud, b.c.status).where(
            begrip_store.in_werkgebied(wid), b.c.status != "vervangen").order_by(b.c.aangemaakt, b.c.id))).all():
        if " ".join(((x.inhoud or {}).get("naam") or "").split()).casefold() == sleutel:
            return x.id, False
    regel = [e for e, bw in bewijs.items() if bw.get("klasse") == "Afleidingsregel"]
    bezet = set((await conn.execute(select(k.c.element_id).join_from(k, b, k.c.begrip_id == b.c.id).where(
        k.c.werkgebied_id == wid, k.c.rol == "duiding", k.c.verwijderd.is_(None), k.c.beoordeling != "afgewezen",
        b.c.status != "vervangen", k.c.element_id.in_(regel)))).scalars().all()) if regel else set()
    vrij = [e for e in regel if e not in bezet]
    eerste = next(iter(bewijs))
    grond, rol = ({e: bewijs[e] for e in vrij}, "duiding") if vrij else ({eerste: bewijs[eerste]}, "context")
    bid = await begrip_store.maak_in(conn, wid, begrip_store.met_afgeleid(None, {"naam": " ".join(naam.split())},
                                                                          [x.get("tekst", "") for x in grond.values()]),
                                     grond, rol, actor)
    return bid, True


async def maak_leeg(werkgebied: dict, uitvoer_begrip_id: str, soort: str | None, element_ids: list[str], actor: str,
                    resolve: Resolver, *, naam: str | None = None, herkomst: str = "jurist",
                    in_transactie: Callable[[object, str], Awaitable[None]] | None = None) -> dict:
    """*Regel maken* (ADR-021 §7, bijlage A): het regelbegrip "bepalen ‹uitvoer›" (of `naam`), gemaakt of hergebruikt,
    en een regel met één leeg geval die op de elementen rust. Alles in één transactie: een fout laat geen half
    regelbegrip achter. Lex komt hier via het overnemen van een voorstel (PR 6), met herkomst `lex`. Zonder `soort` stelt code
    haar voor uit de uitvoer (`voorgestelde_soort`); lukt dat niet, dan 422 `soort_ontbreekt`. Zonder markeringen 422
    `geen_markering`: een regel rust op minstens één passage, en het regelbegrip ook (geen begrip zonder grondslag).
    `in_transactie(conn, regel_id)` draait aan het eind in dezelfde transactie, onder het werkgebiedslot: daar besluit
    het overnemen van een voorstel, zodat twee gelijktijdige overnames niet twee regels maken."""
    if not element_ids:
        raise HTTPException(422, {"fout": "geen_markering", "melding": "Een regel rust op minstens één markering: kies "
                                  "de passages waarop de regel rust."})
    bewijs = await begrip_store.bewijzen(werkgebied, element_ids, resolve)
    wid, rid, nu = werkgebied["id"], str(uuid.uuid4()), db.utcnow()
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, wid, slot=True)
        uitvoer = (await _begrippen(conn, wid, {uitvoer_begrip_id})).get(uitvoer_begrip_id)
        if uitvoer is None:
            raise HTTPException(422, {"fout": "begrip_onbekend", "begrip_ids": [uitvoer_begrip_id],
                                      "melding": "Een regel noemt alleen begrippen die er zijn: maak het begrip eerst "
                                                 "op Begrippen."})
        voorgesteld = not soort
        soort = soort or voorgestelde_soort(uitvoer)
        if not soort:
            raise HTTPException(422, {"fout": "soort_ontbreekt", "melding": "Kies de soort van de regel: het "
                                      f"waardebereik van {uitvoer['naam']} zegt haar niet."})
        regelnaam = (naam or "").strip() or regelbegrip_naam(uitvoer["naam"])
        regelbegrip_id, nieuw_begrip = await _regelbegrip(conn, werkgebied, regelnaam, bewijs, actor)
        try:
            inhoud = inhoud_van(RegelInhoud(soort=soort, regelbegrip_id=regelbegrip_id,
                                            uitvoer_begrip_id=uitvoer_begrip_id, gevallen=[{}]))
        except ValidationError as fout:
            raise _contractfout(fout) from fout
        await _toets_begrippen(conn, wid, inhoud)
        await conn.execute(insert(db.regels).values(
            id=rid, werkgebied_id=wid, status="concept", revisie=1, inhoud=inhoud, herkomst=herkomst,
            aangemaakt_door=actor, aangemaakt=nu, gewijzigd=nu))
        passages = await _voeg_dragers_toe(conn, wid, rid, element_ids, bewijs, actor)
        detail = {"regelbegrip_id": regelbegrip_id, "uitvoer_begrip_id": uitvoer_begrip_id, "element_ids": passages,
                  "herkomst": herkomst, "regelbegrip_nieuw": nieuw_begrip,
                  **({"soort_voorgesteld": soort} if voorgesteld else {})}
        await _revisieregel(conn, rid, 1, "regel-aangemaakt", detail, "concept", inhoud, actor, nu)
        await werkgebied_audit(conn, wid, actor, "regel-aangemaakt", {**detail, "regel_id": rid, "regel_revisie": 1})
        if in_transactie is not None:
            await in_transactie(conn, rid)
    return await haal(wid, rid)


async def _hernoem_regelbegrip(conn, werkgebied_id: str, begrip_id: str, naam: str, actor: str) -> bool:
    """`naam` bij een wijziging: het regelbegrip krijgt de nieuwe naam, met zijn eigen revisie en audit, in de
    transactie van de regel. Geeft of er iets veranderde."""
    b = db.begrippen
    rev = (await conn.execute(select(b.c.revisie).where(b.c.id == begrip_id))).scalar()
    if rev is None:
        raise HTTPException(422, {"fout": "begrip_onbekend", "begrip_ids": [begrip_id],
                                  "melding": "Het regelbegrip bestaat niet (meer)."})
    detail: dict = {}
    async with begrip_store._gewijzigd_in(conn, werkgebied_id, begrip_id, rev, actor, "begrip-gewijzigd",
                                          detail) as (_, row, stand):
        oud = begrip_store.slank(row.inhoud)
        if " ".join(naam.split()) == oud.get("naam"):
            stand["geen_wijziging"] = True
            return False
        await begrip_store._wijzig_inhoud(conn, werkgebied_id, begrip_id, row, stand, detail,
                                          {**oud, "naam": " ".join(naam.split())})
    return True


async def wijzig(werkgebied: dict, regel_id: str, verwachte_revisie: int, deel: dict, actor: str, *,
                 naam: str | None = None, akkoord: bool = False) -> dict:
    """Wijzigt alleen de velden in `deel` (ADR-021 bijlage A, `RegelInhoudDeel`); de inhoud ná de wijziging wordt als
    geheel getoetst. `naam` hernoemt het regelbegrip; `akkoord` houdt een geaccordeerde regel geaccordeerd als de poort
    het toelaat. Een gelijke wijziging geeft geen revisie."""
    werkgebied_id = werkgebied["id"]
    detail: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwachte_revisie, actor, "regel-gewijzigd",
                                 detail) as (row, stand):
            try:
                nieuw = inhoud_van(RegelInhoud.model_validate({**row.inhoud, **deel}))
            except ValidationError as fout:
                raise _contractfout(fout) from fout
            await in_vaste_vorm(conn, werkgebied_id, nieuw)
            nieuw["voorbeelden"] = voorbeelden_na(row.inhoud.get("voorbeelden") or [], nieuw.get("voorbeelden") or [],
                                                  actor)
            if (heropend := heropen_oordelen(row.inhoud, nieuw)):
                detail["voorbeelden_heropend"] = heropend
            hernoemd = bool(naam) and await _hernoem_regelbegrip(conn, werkgebied_id, nieuw["regelbegrip_id"], naam,
                                                                 actor)
            if hernoemd:
                detail["naam"] = " ".join(naam.split())
            if nieuw == row.inhoud and not hernoemd:
                stand["geen_wijziging"] = True
            else:
                await _toets_begrippen(conn, werkgebied_id, nieuw)
                detail["velden"] = sorted(k for k in {*nieuw, *row.inhoud} if nieuw.get(k) != row.inhoud.get(k))
                stand["inhoud"] = nieuw
                if akkoord:
                    detail["opnieuw_geaccordeerd"] = await _heraccordeer(conn, werkgebied_id, row, stand, actor, nieuw)
    return await haal(werkgebied_id, regel_id)


async def beoordeel_voorbeeld(werkgebied_id: str, regel_id: str, nr: int, w: VoorbeeldBeoordeling, actor: str) -> dict:
    """Het oordeel over één voorbeeld (`nr` telt vanaf 1): open, ja of nee. Wie het oordeel gaf, staat bij het
    voorbeeld; is dat de maker, dan noemt de regel dat als signaal.

    Een oordeel verandert de regel niet (ADR-021 §5): *ja* of *open* laat een geaccordeerde regel geaccordeerd, zodat
    hij met een voorbeeld op ja per geval Gevalideerd wordt. Wie en wanneer accordeerde blijft staan;
    `geaccordeerd_revisie` schuift mee naar de nieuwe revisie, want de geaccordeerde inhoud is dezelfde (zoals de
    validatie van een begrip). Alleen *nee* zet hem terug naar concept: de poort zou hem dan ook weigeren."""
    detail: dict = {"nr": nr, "oordeel": w.oordeel.value}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, w.verwachte_revisie, actor, "voorbeeld-beoordeeld",
                                 detail) as (row, stand):
            voorbeelden = [dict(v) for v in row.inhoud.get("voorbeelden") or []]
            if not 1 <= nr <= len(voorbeelden):
                raise HTTPException(404, {"fout": "niet_gevonden", "melding": f"Deze regel heeft geen voorbeeld {nr}."})
            v = voorbeelden[nr - 1]
            toelichting = v.get("toelichting", "") if w.toelichting is None else w.toelichting.strip()
            beoordeeld = w.oordeel.value != "open"
            zelfde = v.get("oordeel", "open") == w.oordeel.value
            if zelfde and v.get("toelichting", "") == toelichting:
                stand["geen_wijziging"] = True
            else:
                v.update(oordeel=w.oordeel.value, toelichting=toelichting)
                if not zelfde:
                    v.update(beoordeeld_door=actor if beoordeeld else "",
                             beoordeeld_op=db.utcnow().isoformat() if beoordeeld else "")
                detail["door_maker"] = beoordeeld and bool(v.get("door")) and v.get("door") == actor
                stand["inhoud"] = {**row.inhoud, "voorbeelden": voorbeelden}
                if row.status in GEACCORDEERD and w.oordeel.value != "nee":
                    stand["status"] = row.status
                    stand["waarden"] = {"geaccordeerd_revisie": row.revisie + 1}
    return await haal(werkgebied_id, regel_id)


async def _heraccordeer(conn, werkgebied_id: str, row, stand: dict, actor: str, inhoud: dict | None = None) -> bool:
    """`akkoord` bij een wijziging (zoals bij een begrip): een geaccordeerde regel blijft geaccordeerd als de poort het
    na de wijziging toelaat, in dezelfde transactie; anders wordt hij een concept, zoals bij elke wijziging. De
    passages moeten al geschreven zijn; `inhoud` is de nieuwe inhoud als die verandert."""
    if row.status not in GEACCORDEERD:
        return False
    nu = SimpleNamespace(**{**row._mapping, "inhoud": inhoud if inhoud is not None else row.inhoud})
    await _leesslot(conn, nu)
    if not (await _lees(conn, werkgebied_id, [nu]))[0]["poort"]["mag"]:
        return False
    stand["status"] = "geaccordeerd"
    stand["waarden"] = {"geaccordeerd_door": actor, "geaccordeerd_op": db.utcnow(),
                        "geaccordeerd_revisie": row.revisie + 1}
    return True


async def koppel_passages(werkgebied: dict, regel_id: str, w: PassagesKoppelen, actor: str, resolve: Resolver) -> dict:
    """Passages koppelen (ADR-021 §6). Wat de regel al draagt, slaat het over; met `akkoord` zijn de nieuwe meteen
    beoordeeld en blijft een geaccordeerde regel geaccordeerd als de poort het toelaat."""
    bewijs = await begrip_store.bewijzen(werkgebied, w.element_ids, resolve)
    wid = werkgebied["id"]
    detail: dict = {"akkoord": w.akkoord}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, wid, regel_id, w.verwachte_revisie, actor, "passage-gekoppeld",
                                 detail) as (row, stand):
            nieuw = await _voeg_dragers_toe(conn, wid, regel_id, w.element_ids, bewijs, actor,
                                            "akkoord" if w.akkoord else "open")
            if not nieuw:
                stand["geen_wijziging"] = True
            elif w.akkoord:
                detail["opnieuw_geaccordeerd"] = await _heraccordeer(conn, wid, row, stand, actor)
            detail["element_ids"] = nieuw
    return await haal(wid, regel_id)


async def beoordeel_passages(werkgebied_id: str, regel_id: str, w: PassagesBeoordelen, actor: str) -> dict:
    """Dezelfde beoordeling op meer passages, in één revisie (zoals `…/koppelingen/beoordelen` bij een begrip). Wat er
    al zo staat, telt niet mee; een onbekende passage maakt het geheel een 404."""
    d, beoordeling = db.regel_dragers, w.beoordeling.value
    detail: dict = {"beoordeling": beoordeling}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, w.verwachte_revisie, actor, "passage-beoordeeld",
                                 detail) as (_, stand):
            rijen = {r.id: r for r in (await conn.execute(select(d).where(
                d.c.id.in_(w.koppeling_ids), d.c.regel_id == regel_id, d.c.verwijderd.is_(None)))).all()}
            if onbekend := [i for i in w.koppeling_ids if i not in rijen]:
                raise HTTPException(404, {"fout": "onbekende_passage", "koppeling_ids": onbekend,
                                          "melding": _meervoud(len(onbekend), "1 passage bestaat niet (meer) bij "
                                                               "deze regel.", "{n} passages bestaan niet (meer) bij "
                                                               "deze regel.")})
            anders = [i for i in w.koppeling_ids if rijen[i].beoordeling != beoordeling]
            detail["koppeling_ids"] = anders
            stand["geen_wijziging"] = not anders
            if anders:
                open_ = beoordeling == "open"
                await conn.execute(update(d).where(d.c.id.in_(anders)).values(
                    beoordeling=beoordeling, beoordeeld_door=None if open_ else actor,
                    beoordeeld_op=None if open_ else db.utcnow()))
    return await haal(werkgebied_id, regel_id)


async def ontkoppel_passage(werkgebied_id: str, regel_id: str, koppeling_id: str, verwacht: int, actor: str) -> dict:
    """Een passage ontkoppelen. Een regel rust altijd op minstens één passage: de laatste geeft 409."""
    d = db.regel_dragers
    detail: dict = {"koppeling_id": koppeling_id}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwacht, actor, "passage-ontkoppeld",
                                 detail) as (_, __):
            rijen = (await conn.execute(select(d.c.id, d.c.element_id).where(
                d.c.regel_id == regel_id, d.c.verwijderd.is_(None)))).all()
            rij = next((r for r in rijen if r.id == koppeling_id), None)
            if rij is None:
                raise HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze passage bestaat niet (meer)."})
            if len(rijen) == 1:
                raise HTTPException(409, {"fout": "laatste_passage", "melding": "Een regel rust op minstens één "
                                          "passage: koppel eerst een andere, of verwijder de regel."})
            await conn.execute(update(d).where(d.c.id == koppeling_id).values(verwijderd=db.utcnow()))
            detail["element_id"] = rij.element_id
    return await haal(werkgebied_id, regel_id)


async def accordeer(werkgebied_id: str, regel_id: str, verwacht: int, reden: str, actor: str) -> dict:
    reden = reden.strip()
    detail = {"reden": reden}
    p: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwacht, actor, "regel-geaccordeerd",
                                 detail) as (row, stand):
            await _leesslot(conn, row)
            p = (await _lees(conn, werkgebied_id, [row]))[0]["poort"]
            if not p["mag"]:
                stand["geen_wijziging"] = True
            else:
                stand["status"] = "geaccordeerd"
                stand["waarden"] = {"geaccordeerd_door": actor, "geaccordeerd_op": db.utcnow(),
                                    "geaccordeerd_revisie": row.revisie + 1}
    if not p["mag"]:
        raise HTTPException(409, {"fout": "poort", "redenen": p["redenen"],
                                  "melding": "Nog niet te accorderen: " + " ".join(r["melding"] for r in p["redenen"])})
    return await haal(werkgebied_id, regel_id)


async def _leesslot(conn, row) -> None:
    """`FOR SHARE` op de begrippen die de regel noemt en op de markeringen van zijn passages (op SQLite een gewone
    lezing): een generiek begrip en een annotatie schrijven buiten het werkgebiedslot."""
    ids = sorted(set(genoemde_begrippen(row.inhoud)))
    if ids:
        await conn.execute(select(db.begrippen.c.id).where(db.begrippen.c.id.in_(ids)).with_for_update(read=True))
    d = db.regel_dragers
    elementen = sorted(set((await conn.execute(select(d.c.element_id).where(
        d.c.regel_id == row.id, d.c.verwijderd.is_(None)))).scalars().all()))
    if elementen:
        e = db.annotatie_v2_elementen
        await conn.execute(select(e.c.id).where(e.c.id.in_(elementen)).with_for_update(read=True))


async def naar_concept_door_open_punt(conn, werkgebied_id: str, regel_ids: set[str], actor: str, punt_id: str,
                                      actie: str) -> list[str]:
    """Een open punt dat blokkeert en aan een geaccordeerde regel komt te hangen, zet die regel in dezelfde transactie
    terug op `concept`, met een revisieregel en een auditregel. Het werkgebiedslot heeft de aanroeper al. Geeft de id's
    van de regels die teruggingen."""
    if not regel_ids:
        return []
    r = db.regels
    rows = (await conn.execute(select(r).where(r.c.werkgebied_id == werkgebied_id, r.c.id.in_(sorted(regel_ids)))
                               .with_for_update())).all()
    terug = []
    for row in rows:
        if row.status not in GEACCORDEERD:
            continue
        nieuw, nu = row.revisie + 1, db.utcnow()
        await conn.execute(update(r).where(r.c.id == row.id).values(revisie=nieuw, gewijzigd=nu, status="concept"))
        detail = {"open_punt_id": punt_id, "door": actie, "was": row.status}
        await _revisieregel(conn, row.id, nieuw, "regel-heropend-door-open-punt", detail, "concept", row.inhoud, actor, nu)
        await werkgebied_audit(conn, werkgebied_id, actor, "regel-heropend-door-open-punt",
                               {**detail, "regel_id": row.id, "regel_revisie": nieuw})
        terug.append(row.id)
    return terug


async def nieuwe_versie(werkgebied_id: str, regel_id: str, verwacht: int, reden: str, actor: str) -> dict:
    """*Nieuwe versie* (ADR-021 bijlage A, als *Nieuwe betekenis* bij een begrip): in één transactie een opvolger als
    concept met een kopie van de inhoud en de passages (met hun beoordeling), en deze regel `vervangen` met
    `vervangen_door`. Open punten blijven hier hangen en tellen in de poort van de opvolger tot ze zijn omgehangen. Een
    afgewezen regel krijgt geen nieuwe versie (409). Geeft de opvolger."""
    r, d = db.regels, db.regel_dragers
    rid, nu = str(uuid.uuid4()), db.utcnow()
    reden = reden.strip()
    detail = {"opvolger_id": rid, **({"reden": reden} if reden else {})}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwacht, actor, "regel-vervangen", detail) as (row,
                                                                                                                stand):
            if row.status == "afgewezen":
                raise HTTPException(409, {"fout": "afgewezen", "melding": "Een afgewezen regel krijgt geen nieuwe "
                                          "versie: heropen hem of maak een nieuwe regel."})
            await conn.execute(insert(r).values(
                id=rid, werkgebied_id=werkgebied_id, status="concept", revisie=1, inhoud=row.inhoud,
                herkomst=row.herkomst, opvolger_van=regel_id, aangemaakt_door=actor, aangemaakt=nu, gewijzigd=nu))
            for x in (await conn.execute(select(d).where(d.c.regel_id == regel_id, d.c.verwijderd.is_(None))
                                         .order_by(d.c.toegevoegd, d.c.id))).all():
                await conn.execute(insert(d).values(
                    {**{k: v for k, v in x._mapping.items() if k not in ("id", "regel_id")}, "id": str(uuid.uuid4()),
                     "regel_id": rid}))
            nieuw = {"regelbegrip_id": row.inhoud.get("regelbegrip_id", ""), "opvolger_van": regel_id,
                     "herkomst": row.herkomst}
            await _revisieregel(conn, rid, 1, "regel-aangemaakt", nieuw, "concept", row.inhoud, actor, nu)
            await werkgebied_audit(conn, werkgebied_id, actor, "regel-aangemaakt",
                                   {**nieuw, "regel_id": rid, "regel_revisie": 1})
            stand["status"] = "vervangen"
            stand["waarden"] = {"vervangen_door": rid}
    return await haal(werkgebied_id, rid)


async def heropen(werkgebied_id: str, regel_id: str, verwacht: int, actor: str) -> dict:
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwacht, actor, "regel-heropend", {}) as (row, stand):
            if row.status not in GEACCORDEERD:
                raise HTTPException(409, {"fout": "niet_geaccordeerd", "melding": "De regel is niet geaccordeerd."})
            stand["status"] = "concept"
    return await haal(werkgebied_id, regel_id)


async def wijs_af(werkgebied_id: str, regel_id: str, w: Afwijzing, actor: str) -> dict:
    """Een regel afwijzen bewaart hem met de reden; hij doet niet meer mee in de keten. Met `opvolger_id` is hij
    vervangen: de status wordt `vervangen` met `vervangen_door`, de opvolger draagt `opvolger_van`, en de open punten die
    hier nog hangen, tellen in de poort van de opvolger tot ze zijn omgehangen."""
    reden, opvolger = w.reden.strip(), w.opvolger_id.strip()
    if opvolger == regel_id:
        raise HTTPException(422, {"fout": "opvolger", "melding": "Een regel vervangt zichzelf niet."})
    r = db.regels
    detail = {"reden": reden, **({"opvolger_id": opvolger} if opvolger else {})}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, w.verwachte_revisie, actor,
                                 "regel-vervangen" if opvolger else "regel-afgewezen", detail) as (row, stand):
            if opvolger:
                nieuw = (await conn.execute(select(r.c.status, r.c.opvolger_van).where(
                    r.c.id == opvolger, r.c.werkgebied_id == werkgebied_id).with_for_update())).first()
                if nieuw is None or nieuw.status in ("afgewezen", "vervangen"):
                    raise HTTPException(422, {"fout": "opvolger", "melding": "De opvolger is geen geldende regel in "
                                              "dit werkgebied."})
                stand["status"] = "vervangen"
                stand["waarden"] = {"vervangen_door": opvolger}
                if not nieuw.opvolger_van:
                    await conn.execute(update(r).where(r.c.id == opvolger).values(opvolger_van=regel_id))
            elif row.status == "afgewezen":
                stand["geen_wijziging"] = True
            else:
                stand["status"] = "afgewezen"
    return await haal(werkgebied_id, regel_id)


async def verwijder(werkgebied_id: str, regel_id: str, verwacht: int, actor: str) -> dict:
    """Echt wissen, zoals een begrip: de regel, zijn revisies, passages en de kaartruns en voorstellen van Lex. De audit
    blijft."""
    r = db.regels
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = (await conn.execute(select(r).where(r.c.id == regel_id, r.c.werkgebied_id == werkgebied_id)
                                  .with_for_update())).first()
        if row is None:
            raise _niet_gevonden()
        toets_revisie(row.revisie, verwacht, "deze regel")
        hersteld = await _herstel_voorgangers(conn, werkgebied_id, regel_id, actor)
        await conn.execute(delete(db.regel_dragers).where(db.regel_dragers.c.regel_id == regel_id))
        await conn.execute(delete(db.regel_revisies).where(db.regel_revisies.c.regel_id == regel_id))
        await conn.execute(delete(db.regel_kaartvoorstellen).where(db.regel_kaartvoorstellen.c.regel_id == regel_id))
        await conn.execute(delete(db.regel_kaartruns).where(db.regel_kaartruns.c.regel_id == regel_id))
        await conn.execute(delete(r).where(r.c.id == regel_id))
        await werkgebied_audit(conn, werkgebied_id, actor, "regel-verwijderd",
                               {"regel_id": regel_id, "regelbegrip_id": row.inhoud.get("regelbegrip_id", ""),
                                **({"hersteld": hersteld} if hersteld else {})})
    return {"verwijderd": regel_id, "hersteld": hersteld}


async def _herstel_voorgangers(conn, werkgebied_id: str, regel_id: str, actor: str) -> list[str]:
    """Wie de opvolger wist, zet de regels die hij verving terug op hun status van vóór de vervanging."""
    r, rev = db.regels, db.regel_revisies
    rows = (await conn.execute(select(r).where(r.c.werkgebied_id == werkgebied_id, r.c.vervangen_door == regel_id)
                               .with_for_update())).all()
    uit = []
    for row in rows:
        vorige = (await conn.execute(select(rev.c.status).where(
            rev.c.regel_id == row.id, rev.c.actie != "regel-vervangen", rev.c.revisie < row.revisie)
            .order_by(rev.c.revisie.desc()).limit(1))).scalar_one_or_none() or "concept"
        nieuw, nu = row.revisie + 1, db.utcnow()
        await conn.execute(update(r).where(r.c.id == row.id).values(
            revisie=nieuw, gewijzigd=nu, status=vorige, vervangen_door=None))
        detail = {"opvolger_verwijderd": regel_id, "status": vorige}
        await _revisieregel(conn, row.id, nieuw, "regel-hersteld", detail, vorige, row.inhoud, actor, nu)
        await werkgebied_audit(conn, werkgebied_id, actor, "regel-hersteld",
                               {**detail, "regel_id": row.id, "regel_revisie": nieuw})
        uit.append(row.id)
    return uit


# --- parameterwaarden --------------------------------------------------------------------------------

def _waarde(row) -> dict:
    return {"id": row.id, "parameter_begrip_id": row.parameter_begrip_id, "waarde_begrip_id": row.waarde_begrip_id or "",
            "waarde": row.waarde, "eenheid": row.eenheid, "geldig_vanaf": row.geldig_vanaf or "",
            "geldig_tot": row.geldig_tot or "", "element_id": row.element_id or "", "getoetst": row.getoetst,
            "door": row.door, "op": _iso(row.op)}


async def parameterwaarden(werkgebied_id: str) -> list[dict]:
    t = db.parameter_waarden
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        rows = (await conn.execute(select(t).where(t.c.werkgebied_id == werkgebied_id, t.c.verwijderd.is_(None))
                                   .order_by(t.c.parameter_begrip_id, t.c.geldig_vanaf, t.c.id))).all()
    return [_waarde(r) for r in rows]


async def voeg_parameterwaarde_toe(werkgebied_id: str, w: ParameterWaardeInvoer, actor: str) -> dict:
    """De waarde van een parameter in een tijdvak. Het parameterbegrip (en een waardebegrip) bestaan in het werkgebied."""
    if w.geldig_vanaf and w.geldig_tot and w.geldig_tot < w.geldig_vanaf:
        raise HTTPException(422, {"fout": "tijdvak", "melding": "Het tijdvak eindigt vóór het begint."})
    t, wid, nu = db.parameter_waarden, str(uuid.uuid4()), db.utcnow()
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        ids = {w.parameter_begrip_id} | ({w.waarde_begrip_id} if w.waarde_begrip_id else set())
        onbekend = sorted(ids - set(await _begrippen(conn, werkgebied_id, ids)))
        if onbekend:
            raise HTTPException(422, {"fout": "begrip_onbekend", "begrip_ids": onbekend,
                                      "melding": "Niet elk genoemd begrip bestaat in dit werkgebied."})
        await conn.execute(insert(t).values(
            id=wid, werkgebied_id=werkgebied_id, parameter_begrip_id=w.parameter_begrip_id,
            waarde_begrip_id=w.waarde_begrip_id or None, waarde=w.waarde, eenheid=w.eenheid,
            geldig_vanaf=w.geldig_vanaf or None, geldig_tot=w.geldig_tot or None, element_id=w.element_id or None,
            getoetst=w.getoetst, door=actor, op=nu))
        await werkgebied_audit(conn, werkgebied_id, actor, "parameterwaarde-toegevoegd",
                               {"parameterwaarde_id": wid, "parameter_begrip_id": w.parameter_begrip_id})
        row = (await conn.execute(select(t).where(t.c.id == wid))).first()
    return _waarde(row)


async def verwijder_parameterwaarde(werkgebied_id: str, waarde_id: str, actor: str) -> dict:
    t = db.parameter_waarden
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = (await conn.execute(select(t).where(t.c.id == waarde_id, t.c.werkgebied_id == werkgebied_id,
                                                  t.c.verwijderd.is_(None)))).first()
        if row is None:
            raise HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze parameterwaarde bestaat niet (meer)."})
        await conn.execute(update(t).where(t.c.id == waarde_id).values(verwijderd=db.utcnow()))
        await werkgebied_audit(conn, werkgebied_id, actor, "parameterwaarde-verwijderd",
                               {"parameterwaarde_id": waarde_id, "parameter_begrip_id": row.parameter_begrip_id})
    return {"verwijderd": waarde_id}
