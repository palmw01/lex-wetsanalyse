"""Afleidingsregels: opslag, dragers met bewijsstand, de poort, de hiërarchie en parameterwaarden (ADR-018, R1).

Het patroon is dat van de begrippen (`begrip_store`), met dezelfde bouwstenen in plaats van een tweede set:

- **Eén schrijfpad** (`_gewijzigd_in`): eerst het rij-slot op het werkgebied, dan op de regel. `verwachte_revisie` → 412,
  daarna revisie +1, een volledige kopie in `regel_revisies` en een regel in `werkgebied_audit` (acties `regel-*`).
- **Een geaccordeerde regel die verandert, is weer een concept.** Alleen accorderen zet de status hoger.
- **De grondslag is verplicht** (ADR-018 §2): een drager met rol `grondslag` op een Afleidingsregel, een
  Rechtsbetrekking of een Tijdsaanduiding, of op een passage die het uitvoerbegrip aanduidt. Zonder: 422.
- **Een drager draagt zijn bewijsstand** (`begrip_store.bewijzen`); de actualiteit komt bij het lezen uit Postgres
  (`begrip_store.actualiteit`), zoals bij een begripskoppeling.
- **De regeltekst rekent de server** (`regeltekst.py`); de client typt hem niet.
- **De poort** (`poort`) staat bij elke GET: beoordeelde begrippen, een beoordeelde actuele grondslag en een beoordeeld
  voorbeeld per geval (besluit gebruiker 19 nov 2026), en geen open punt van welke soort ook (20 nov 2026). Wat open
  blijft maar niet blokkeert, staat in `signalen`.
- **De hiërarchie wordt afgeleid**, niet opgeslagen: een regel volgt op een andere als zijn invoer de uitvoer daarvan is.
- **De volledigheidstoets** (ADR-018 besluit 7.6): elke regel draagt `gaten`, met de code, plek en melding uit de skill
  (`regelgaten.json`, gegenereerd in `jas_regelgaten`). Het skelet rekent `regelskelet.gaten`; hier de gaten van het
  regelobject (`regel_gaten`, uit gegevens die `_gatgegevens` in één keer leest), en in de keten die van de regels samen.
  Een gat is een signaal, geen poort.
"""
from __future__ import annotations

import re
from datetime import date
import uuid
from contextlib import asynccontextmanager

from fastapi import HTTPException
from sqlalchemy import delete, insert, select, update

from . import annotatie_v2_store as annotaties, begrip_store, db, weergavestatus
from .begrip_contracts import procent
from .begrip_store import Resolver
from .regel_contracts import (  # noqa: F401  (GRONDSLAG_KLASSEN: ook hier te lezen)
    GRONDSLAG_KLASSEN, Afwijzing, DragerInvoer, DragerRol, DragersToevoegen, DragerVerversing, DragerWijziging,
    ParameterWaardeInvoer, RegelAanmaak, RegelWijziging, VoorbeeldBeoordeling,
)
from . import regel_rekenen
from .jas_regelgaten import gat
from .regeltekst import genoemde_begrippen, regeltekst
from .werkgebied_store import _audit as werkgebied_audit, toets_revisie, werkgebied_rij

GEACCORDEERD = ("geaccordeerd", "geaccordeerd_als_beleidsregel")


def _meervoud(n: int, een: str, meer: str) -> str:
    return een if n == 1 else meer.format(n=n)


def _iso(t) -> str | None:
    return db.aware(t).isoformat() if t else None


# --- lezen -------------------------------------------------------------------------------------------

def _drager(row) -> dict:
    return {"id": row.id, "element_id": row.element_id, "rol": row.rol, "geval": row.geval, "bewijs": row.bewijs,
            "beoordeling": row.beoordeling, "beoordeeld_door": row.beoordeeld_door,
            "beoordeeld_op": _iso(row.beoordeeld_op), "motivering": row.motivering or "", "toegevoegd_door": row.toegevoegd_door,
            "toegevoegd": _iso(row.toegevoegd), "bevestigingen": []}


async def _dragers_van(conn, werkgebied_id: str, regel_ids: list[str]) -> dict[str, list[dict]]:
    if not regel_ids:
        return {}
    d = db.regel_dragers
    rows = (await conn.execute(select(d).where(d.c.werkgebied_id == werkgebied_id, d.c.regel_id.in_(regel_ids),
                                               d.c.verwijderd.is_(None)).order_by(d.c.toegevoegd, d.c.id))).all()
    huidig = await begrip_store._huidige_elementen(conn, {r.element_id for r in rows})
    paren = {_bronpaar(r.bewijs) for r in rows}
    bron = await annotaties.bronreferenties(conn, paren)
    uit: dict[str, list[dict]] = {}
    for r in rows:
        drager = {**_drager(r), "bron": bron[_bronpaar(r.bewijs)]}
        uit.setdefault(r.regel_id, []).append(begrip_store.actualiteit(drager, huidig.get(r.element_id)))
    # Een drager waarvan de annotatie werd verwijderd, zegt dat (`bron_verwijderd`), in plaats van stil leeg te zijn.
    from .annotatie_prullenbak import met_bron_verwijderd
    await met_bron_verwijderd(conn, [d for ds in uit.values() for d in ds])
    return uit


def _bronpaar(bewijs: dict | None) -> tuple[str, str]:
    """De bronnode van een drager: de eigenaar van de markering in de snapshot van het bewijs."""
    b = bewijs or {}
    return b.get("snapshot_id", ""), b.get("eigenaar_iri", "")


async def _begrippen(conn, werkgebied_id: str, ids: set[str]) -> dict[str, dict]:
    """Naam en status van de begrippen die regels noemen, zoals dit werkgebied ze ziet (ook gebruikte generieke)."""
    if not ids:
        return {}
    b = db.begrippen
    rows = (await conn.execute(select(b.c.id, b.c.status, b.c.inhoud).where(
        b.c.id.in_(sorted(ids)), begrip_store.in_werkgebied(werkgebied_id)))).all()
    return {r.id: {"id": r.id, "naam": (r.inhoud or {}).get("naam", ""), "status": r.status,
                   "definitie": (r.inhoud or {}).get("definitie", ""),
                   **({"waardebereik": wb} if (wb := (r.inhoud or {}).get("waardebereik")) else {}),
                   # De evaluator herkent een operatorbegrip ook aan een alternatieve term (G16 stap 2).
                   **({"alternatieve_termen": at} if (at := (r.inhoud or {}).get("alternatieve_termen")) else {})}
            for r in rows}


#: De standen van een open punt die het accorderen tegenhouden (ADR-018 besluit 2, aangevuld 20 nov 2026: "Ja,
#: blokkeren"). Elk punt van elke soort dat aan de regel of een geval hangt en nog `open` staat, houdt tegen, ook een
#: onderzoekspunt of een gat in de annotatie. Wat gekozen, getoetst of gesignaleerd is (een besluit), of omgehangen naar
#: iets anders, houdt niet meer tegen.
BLOKKERENDE_STANDEN = ("open",)
#: De dragende rollen staan in `regel_contracts.DRAGEND` (één plek, ook voor de projectie).
from .regel_contracts import DRAGEND  # noqa: E402


def voorwaarde_bladen(inhoud: dict) -> list[tuple[str, dict]]:
    """Elke voorwaarde (een blad van de boom) met het label van haar geval."""
    uit: list[tuple[str, dict]] = []

    def loop(label: str, knoop: dict | None) -> None:
        if not knoop:
            return
        if "delen" in knoop:
            for d in knoop["delen"]:
                loop(label, d)
        else:
            uit.append((label, knoop))
    for g in inhoud.get("gevallen", []):
        loop(g.get("label", ""), g.get("voorwaarden"))
    return uit


def _rust_op(inhoud: dict, dragers: list[dict]) -> tuple[list[str], list[str]]:
    """De markeringen in een voorwaarde waarvan elke drager is afgewezen, en die waarvoor er geen dragende drager is
    (B2, B3). Alleen een dragende rol telt: een contextdrager wordt niet beoordeeld, dus een voorwaarde die erop rust,
    viel buiten de beoordeling (review regelstapel 20 nov 2026, bevinding 1)."""
    per: dict[str, list[str]] = {}
    for d in dragers:
        if d["rol"] in DRAGEND:
            per.setdefault(d["element_id"], []).append(d["beoordeling"])
    genoemd = list(dict.fromkeys(e for _, blad in voorwaarde_bladen(inhoud) for e in blad.get("element_ids") or []))
    afgewezen = [e for e in genoemd if e in per and all(b == "afgewezen" for b in per[e])]
    zonder = [e for e in genoemd if e not in per]
    return afgewezen, zonder


def poort(inhoud: dict, dragers: list[dict], begrippen: dict[str, dict], open_punten: list[dict] | None = None,
          geerfd: list[dict] | None = None) -> dict:
    """Mag deze regel geaccordeerd worden (besluit gebruiker 19 nov 2026, ADR-018 besluit 2), en wat er nog openstaat.
    `open_punten`: de punten die aan de regel of een van zijn gevallen hangen (lessenbundel 4, R3). `geerfd`: de punten
    die nog aan een regel hangen die door deze is vervangen (A2): die horen hier, en een open keuze houdt ook hier tegen.

    Na de e2e-run van 20 nov 2026 (B2) vraagt de poort per geval een beoordeelde grondslag (een grondslag zonder geval
    geldt voor de hele regel), elke dragende drager beoordeeld (zoals de dragende koppelingen van een begrip), geen
    voorwaarde op een afgewezen markering of op een markering die geen drager is, en geen voorbeeld dat nog open is."""
    actief = [d for d in dragers if d["beoordeling"] != "afgewezen"]
    labels = [g.get("label", "") for g in inhoud["gevallen"]]
    redenen = (_invoerredenen(inhoud) + _begripredenen(inhoud, begrippen) + _grondslagredenen(actief, labels) + _dragerredenen(inhoud, dragers, actief)
               + _puntredenen(open_punten, geerfd) + _voorbeeldredenen(inhoud, labels))
    # Een reden bij accorderen is optioneel (besluit gebruiker 10 dec 2026); `vraagt` is daarom leeg.
    return {"mag": not redenen, "redenen": redenen, "vraagt": []}


def _invoerredenen(inhoud: dict) -> list[str]:
    """Een regel zonder invoer leidt niets af: haar uitkomst hangt van niets af, en uitvoeren kan niet (besluit gebruiker
    9 dec 2026, na een geaccordeerde import zonder invoer in Termijnen). De voorwaarden toetsen dan iets wat de regel niet
    kent; dat noemen de gaten `voorwaarde_zonder_begrip`."""
    if inhoud.get("invoer"):
        return []
    return ["De regel heeft geen invoer: noem de begrippen waarvan de uitkomst afhangt. Wat een voorwaarde toetst, is "
            "een invoer, of het geval van een andere regel waarvan de uitvoer invoer is."]


def _begripredenen(inhoud: dict, begrippen: dict[str, dict]) -> list[str]:
    redenen = []
    ontbreekt = [i for i in genoemde_begrippen(inhoud) if i not in begrippen]
    if ontbreekt:
        redenen.append(_meervoud(len(ontbreekt), "1 genoemd begrip bestaat niet (meer) in dit werkgebied.",
                                 "{n} genoemde begrippen bestaan niet (meer) in dit werkgebied."))
    niet_geacc = [begrippen[i]["naam"] or i for i in genoemde_begrippen(inhoud)
                  if i in begrippen and begrippen[i]["status"] != "geaccordeerd"]
    if niet_geacc:
        redenen.append("Nog niet geaccordeerd: " + ", ".join(niet_geacc) + ".")
    return redenen


def _grondslagredenen(actief: list[dict], labels: list[str]) -> list[str]:
    """Per geval een beoordeelde, actuele grondslag; een grondslag zonder geval geldt voor de hele regel."""
    grondslag = [d for d in actief if d["rol"] == "grondslag"]
    goed = [d for d in grondslag if d["beoordeling"] == "akkoord" and d["actualiteit"] == "actueel"]
    if not grondslag:
        return ["Er is geen grondslag meer: geen dragende formulering die niet is afgewezen."]
    if len(labels) == 1:
        return [] if goed else ["De grondslag is nog niet beoordeeld, of de passage is gewijzigd, verworpen of verdwenen."]
    zonder = [l for l in labels if not any(d["geval"] in ("", l) for d in goed)]
    if not zonder:
        return []
    return [f"Geval {zonder[0]} heeft nog geen beoordeelde, actuele grondslag." if len(zonder) == 1
            else f"De gevallen {', '.join(zonder)} hebben nog geen beoordeelde, actuele grondslag."]


def _dragerredenen(inhoud: dict, dragers: list[dict], actief: list[dict]) -> list[str]:
    """Elke dragende drager actueel en beoordeeld, en geen voorwaarde op een afgewezen markering of op een markering die
    geen drager is."""
    redenen = []
    weg = [d for d in actief if d["rol"] in DRAGEND and d.get("actualiteit", "actueel") != "actueel"]
    if weg:
        redenen.append(_meervoud(len(weg), "1 dragende passage is gewijzigd, verworpen of verdwenen: ververs de drager "
                                 "op de stand van nu, of haal hem weg.", "{n} dragende passages zijn gewijzigd, verworpen "
                                 "of verdwenen: ververs de dragers op de stand van nu, of haal ze weg."))
    open_ = sum(d["beoordeling"] == "open" and d["rol"] in DRAGEND for d in actief)
    if open_:
        redenen.append(_meervoud(open_, "1 dragende formulering is nog niet beoordeeld.",
                                 "{n} dragende formuleringen zijn nog niet beoordeeld."))
    afgewezen, geen_drager = _rust_op(inhoud, dragers)
    if afgewezen:
        redenen.append(_meervoud(len(afgewezen), "1 voorwaarde rust op een afgewezen drager: laat haar op een andere "
                                 "markering rusten, of haal de markering weg.",
                                 "{n} voorwaarden rusten op een afgewezen drager: laat ze op een andere markering "
                                 "rusten, of haal de markering weg."))
    if geen_drager:
        redenen.append(_meervoud(len(geen_drager), "1 markering in een voorwaarde is geen drager van de regel, en valt "
                                 "zo buiten de beoordeling.", "{n} markeringen in een voorwaarde zijn geen drager van de "
                                 "regel, en vallen zo buiten de beoordeling."))
    return redenen


def _puntredenen(open_punten: list[dict] | None, geerfd: list[dict] | None) -> list[str]:
    redenen = []
    open_punten_ = [p for p in open_punten or [] if p["status"] in BLOKKERENDE_STANDEN]
    if open_punten_:
        redenen.append(_meervoud(len(open_punten_), "1 open punt is nog niet besloten: ",
                                 "{n} open punten zijn nog niet besloten: ")
                       + "; ".join(_punt_zin(p) for p in open_punten_) + ".")
    oud = [p for p in geerfd or [] if p["status"] in BLOKKERENDE_STANDEN]
    if oud:
        redenen.append(_meervoud(len(oud), "1 open punt hangt nog aan de regel die deze vervangt: ",
                                 "{n} open punten hangen nog aan de regel die deze vervangt: ")
                       + "; ".join(_punt_zin(p) for p in oud) + ". Hang ze om naar deze regel.")
    return redenen


def _voorbeeldredenen(inhoud: dict, labels: list[str]) -> list[str]:
    redenen = []
    voorbeelden = inhoud.get("voorbeelden", [])
    # De nummers (vanaf 1, de route `…/voorbeelden/{nr}/oordeel`), zodat niemand de hele regel hoeft te lezen om te
    # weten welk voorbeeld het is (vervolgronde 20 nov 2026).
    nog_open = voorbeeldnummers(voorbeelden, "open")
    if nog_open:
        redenen.append(_meervoud(len(nog_open), "Voorbeeld <nrs> is nog niet beoordeeld.",
                                 "De voorbeelden <nrs> zijn nog niet beoordeeld.").replace("<nrs>", _nrs(nog_open)))
    # Een onjuist voorbeeld zegt dat de regel een uitkomst geeft die niet klopt: zo'n regel accordeer je niet.
    onjuist = voorbeeldnummers(voorbeelden, "onjuist")
    if onjuist:
        redenen.append(_meervoud(len(onjuist), "Voorbeeld <nrs> geeft een onjuiste uitkomst: pas de regel of het "
                                 "voorbeeld aan.", "De voorbeelden <nrs> geven een onjuiste uitkomst: pas de regel of de "
                                 "voorbeelden aan.").replace("<nrs>", _nrs(onjuist)))
    # Een voorbeeld op `kan_niet` beschrijft een invoer die zich niet voordoet: het hoeft niet bij zijn geval te passen,
    # en telt per geval ook niet mee (besluit gebruiker 20 nov 2026, review regelstapel bevinding 13).
    tegen = [n for n, v in enumerate(voorbeelden, start=1) if v.get("oordeel") != "kan_niet"
             and any(b["code"] in TEGENSPRAAK for b in toets_voorbeeld(inhoud, v))]
    if tegen:
        redenen.append(_meervoud(len(tegen), "Voorbeeld <nrs> past niet bij zijn geval: pas het geval of de gevallen "
                                 "eronder aan.", "De voorbeelden <nrs> passen niet bij hun geval: pas het geval of de "
                                 "gevallen eronder aan.").replace("<nrs>", _nrs(tegen)))
    # Per geval telt alleen een voorbeeld met het oordeel `juist`: alleen dan is de uitkomst van dat geval nagelopen.
    # Een `kan_niet` ("deze invoer doet zich niet voor") zegt niets over de uitkomst (besluit gebruiker 20 nov 2026,
    # review regelstapel bevinding 7).
    juist = {(v.get("geval") or "") for v in voorbeelden if v.get("oordeel") == "juist"}
    if len(labels) == 1:
        if not juist:
            redenen.append("Er is nog geen voorbeeld met een juridisch juiste uitkomst.")
    else:
        zonder = [l for l in labels if l not in juist]
        if zonder:
            redenen.append("Nog geen voorbeeld met een juridisch juiste uitkomst bij geval " + ", ".join(zonder) + ".")
    return redenen


def _evalueer(knoop: dict | None, gelden: dict[str, str]) -> bool | None:
    """De voorwaardenboom van een geval, driewaardig, op wat een voorbeeld zegt over de gevallen van de regels eronder
    (`gelden`: regel-id → geval). Alleen een blad met `geval_van` is te beslissen; de rest is onbekend (`None`): de api
    rekent niet. `alle` is onwaar zodra één deel onwaar is, `een_van` waar zodra één deel waar is."""
    if not knoop:
        return True
    if "delen" in knoop:
        uit = [_evalueer(d, gelden) for d in knoop["delen"]]
        if knoop.get("verband", "alle") == "een_van":
            return True if any(x is True for x in uit) else (False if all(x is False for x in uit) else None)
        return False if any(x is False for x in uit) else (True if all(x is True for x in uit) else None)
    v = knoop.get("geval_van")
    if not v or v["regel_id"] not in gelden:
        return None
    waar = not v.get("geval") or gelden[v["regel_id"]] == v["geval"]
    return (not waar) if knoop.get("niet") else waar


def toets_voorbeeld(inhoud: dict, v: dict) -> list[dict]:
    """Past dit voorbeeld bij het gekozen geval (regels herleidbaar, 20 nov 2026)? Zonder te rekenen:

    - `geval_past_niet`: volgens de gevallen eronder (`van_geval`) geldt het gekozen geval niet;
    - `ander_geval_gaat_voor`: een geval met meer voorrang geldt volgens die gevallen wél;
    - `invoer_ontbreekt`: het voorbeeld noemt waarden, maar niet voor elk invoerbegrip in de uitkomst van het geval;
    - `niet_narekenbaar`: het voorbeeld noemt de invoer alleen in tekst. Wat een regel eronder oplevert, zegt
      `van_geval`, niet een waarde.

    De eerste twee houden het accorderen tegen (een voorbeeld dat zichzelf tegenspreekt); de andere zijn een signaal."""
    gevallen = inhoud.get("gevallen", [])
    labels = [g.get("label", "") for g in gevallen]
    label = v.get("geval") or (labels[0] if len(labels) == 1 else "")
    geval = next((g for g in gevallen if g.get("label", "") == label), None)
    if geval is None:
        return []
    gelden = {x["regel_id"]: x.get("geval", "") for x in v.get("van_geval") or []}
    uit: list[dict] = []
    if gelden:
        if _evalueer(geval.get("voorwaarden"), gelden) is False:
            uit.append({"code": "geval_past_niet", "tekst": f"Volgens de gevallen eronder geldt geval {label or 'van de regel'} niet."})
        else:
            voor = [g for g in gevallen if int(g.get("voorrang", 0) or 0) > int(geval.get("voorrang", 0) or 0)
                    and _evalueer(g.get("voorwaarden"), gelden) is True]
            if voor:
                uit.append({"code": "ander_geval_gaat_voor",
                            "tekst": f"Volgens de gevallen eronder geldt geval {voor[0].get('label', '')}, en dat gaat voor."})
    invoer = {i["begrip_id"]: i.get("rol", "invoer") for i in inhoud.get("invoer", [])}
    nodig = {t["begrip_id"] for t in geval.get("uitkomst", []) if t.get("soort") == "begrip" and t.get("begrip_id") in invoer}
    gegeven = {w["begrip_id"] for w in v.get("waarden") or []}
    ontbreekt = sorted(b for b in nodig - gegeven if invoer.get(b) == "invoer")
    if v.get("waarden") and ontbreekt:
        uit.append({"code": "invoer_ontbreekt", "begrip_ids": ontbreekt,
                    "tekst": "Het voorbeeld noemt geen waarde voor een invoer die het geval gebruikt."})
    elif not v.get("waarden") and nodig:
        uit.append({"code": "niet_narekenbaar", "tekst": "Het voorbeeld noemt de invoer alleen in tekst, niet per "
                    "invoerbegrip: het is niet na te rekenen."})
    return uit


#: De bevindingen van `toets_voorbeeld` die het accorderen tegenhouden: een voorbeeld dat zijn eigen geval tegenspreekt.
TEGENSPRAAK = ("geval_past_niet", "ander_geval_gaat_voor")


def _punt_zin(p: dict) -> str:
    """Een open punt in de reden van de poort: de soort, het korte id (de eerste acht tekens, genoeg om het punt te
    openen), het geval en de vraag ("onderzoekspunt 68bfec2e (geval lid 5): …")."""
    soort = p["soort"].replace("_", " ")
    gevallen = ", ".join(g for g in p.get("gevallen") or [] if g)
    return f"{soort} {p['id'][:8]}{f' (geval {gevallen})' if gevallen else ''}: {p['vraag'].rstrip('.?')}"


def voorbeeldnummers(voorbeelden: list[dict], oordeel: str) -> list[int]:
    return [i for i, v in enumerate(voorbeelden, start=1) if v.get("oordeel", "open") == oordeel]


def _nrs(nrs: list[int]) -> str:
    return ", ".join(map(str, nrs[:-1])) + f" en {nrs[-1]}" if len(nrs) > 1 else str(nrs[0])


def smalle_voorbeelden(regel: dict) -> list[dict]:
    """De voorbeelden met hun nummer, zonder de rest van de regel (`GET …/regels/{id}/voorbeelden`). `berekend` is wat
    Lex uitrekent (`regel_rekenen`, G16 stap 2) en `berekend_wijkt_af` een zin als dat afwijkt van de uitkomst die de
    jurist opschreef: een voorspelling naast het oordeel, niet bewaard en zonder invloed op de poort."""
    rekenen = {x["nr"]: x for x in (regel.get("rekenen") or {}).get("voorbeelden", [])}
    return [{"nr": i, **{k: v.get(k, "") for k in ("geval", "invoer", "uitkomst", "oordeel", "toelichting", "door",
                                                      "beoordeeld_door", "beoordeeld_op", "reden")},
             "waarden": v.get("waarden") or [], "van_geval": v.get("van_geval") or [],
             "toets": toets_voorbeeld(regel["inhoud"], v),
             "berekend": (rekenen.get(i) or {}).get("berekend"),
             "berekend_wijkt_af": (rekenen.get(i) or {}).get("berekend_wijkt_af")}
            for i, v in enumerate(regel["inhoud"].get("voorbeelden", []), start=1)]


_SOORTNAAM = {"ja_nee": "ja/nee-waarde", "datum": "datum", "bedrag": "bedrag", "aantal": "aantal",
              "opsomming": "keuze uit een lijst"}
_JA_NEE = {"ja", "nee", "waar", "onwaar", "true", "false"}
#: Een invoer die ontbreekt, past in elk bereik: een voorbeeldreeks toetst er met opzet mee of de regels compleet zijn
#: (M01 h.3 stap 4a; plan lessen Termijnen §10, B3).
_ONBEKEND = {"onbekend", "leeg", "n.v.t.", "nvt", "niet van toepassing", "-"}
_DATUM = re.compile(r"^(?:(\d{1,2})-(\d{1,2})-(\d{4})|(\d{4})-(\d{1,2})-(\d{1,2}))$")
_GETAL = re.compile(r"^-?\d{1,3}(?:\.\d{3})*(?:,(\d+))?$|^-?\d+(?:[,.](\d+))?$")


def past_in(waarde: str, wb: dict) -> bool | None:
    """Past een waarde uit een voorbeeld in het waardebereik van haar begrip (V3)? `None` als het niet te zeggen is (een
    duur, tekst, een waarde met een toelichting erachter). De api rekent niet: hij toetst alleen de vorm."""
    w = re.sub(r"^\s*(?:€|eur(?:o)?)\s*", "", (waarde or "").strip(), flags=re.I).strip()
    soort = wb.get("soort")
    if not w or soort in ("duur", "tekst") or w.casefold() in _ONBEKEND:
        return None
    if soort == "ja_nee":
        return w.casefold() in _JA_NEE
    if soort == "opsomming":
        return w.casefold() in {x.casefold() for x in wb.get("waarden") or []}
    if soort == "datum":
        if not (m := _DATUM.match(w)):
            return False
        d, mnd, j = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(6), m.group(5), m.group(4))
        try:
            date(int(j), int(mnd), int(d))
        except ValueError:
            return False
        return True
    if soort == "percentage":
        # G6: een getal van 0 tot en met 100 (met of zonder %), binnen het minimum en maximum als die er staan.
        if (p := procent(w)) is None or p > 100:
            return False
        lo, hi = procent(wb.get("minimum") or ""), procent(wb.get("maximum") or "")
        if (lo is not None and p < lo) or (hi is not None and p > hi):
            return False
        decimalen = len(w.rstrip("% ").replace(",", ".").partition(".")[2])
        return wb.get("decimalen") is None or decimalen <= wb["decimalen"]
    if soort in ("bedrag", "aantal"):
        if not (m := _GETAL.match(w)):
            return False
        decimalen = len(m.group(1) or m.group(2) or "")
        if soort == "aantal" and decimalen:
            return False
        return wb.get("decimalen") is None or decimalen <= wb["decimalen"]
    return None


def _waarden_buiten_bereik(voorbeelden: list[dict], begrippen: dict[str, dict]) -> list[str]:
    uit = []
    for n, v in enumerate(voorbeelden, start=1):
        if v.get("oordeel") == "kan_niet":
            continue   # een invoer die zich niet voordoet, mag buiten het bereik liggen
        for x in v.get("waarden") or []:
            b = begrippen.get(x["begrip_id"]) or {}
            if (wb := b.get("waardebereik")) and past_in(x["waarde"], wb) is False:
                uit.append(f"Voorbeeld {n} noemt voor {b.get('naam') or 'een invoerbegrip'} de waarde "
                           f"\"{x['waarde']}\", maar dat begrip is een {_SOORTNAAM.get(wb['soort'], wb['soort'])}"
                           + (f" ({', '.join(wb['waarden'])})" if wb.get("waarden") else "") + ".")
    return uit


def signalen(inhoud: dict, dragers: list[dict], open_punten: list[dict] | None = None,
             geerfd: list[dict] | None = None, begrippen: dict[str, dict] | None = None) -> list[str]:
    """Wat aandacht vraagt zonder accorderen te blokkeren (het skelet is een signaal, besluit 2)."""
    uit: list[str] = []
    # Een genomen keuze op een geval, waarvan de lezing op markeringen rust die dat geval niet draagt (vervolgronde
    # 20 nov 2026: keuze op lid 1, drager van de lezing alleen bij lid 5). Of de keuze in de regeltekst is verwerkt,
    # is niet zuiver te toetsen; of haar markeringen het geval dragen wel. Een signaal, geen poort: een lezing kan ook op
    # een bron of stuk rusten, of een voorwaarde uitsluiten.
    for p in open_punten or []:
        if not p.get("gekozen") or not p.get("lezing_markeringen"):
            continue
        for geval in p.get("gevallen") or []:
            draagt = {d["element_id"] for d in dragers if d["beoordeling"] != "afgewezen" and d["geval"] in ("", geval)}
            if not draagt & set(p["lezing_markeringen"]):
                uit.append(f"Keuze {p['gekozen']} is genomen voor geval {geval} ({p['vraag'].rstrip('.?')}), maar de "
                           f"markeringen van die lezing dragen geval {geval} niet: toets of de keuze in het geval is "
                           "verwerkt.")
    gesignaleerd = sum(p["status"] == "gesignaleerd" and p.get("soort") != "interpretatiekeuze" for p in open_punten or [])
    voorgelegd = sum(p["status"] == "gesignaleerd" and p.get("soort") == "interpretatiekeuze" for p in open_punten or [])
    if voorgelegd:
        uit.append(_meervoud(voorgelegd, "1 interpretatiekeuze is gesignaleerd aan het beleid of de wetgever.",
                             "{n} interpretatiekeuzes zijn gesignaleerd aan het beleid of de wetgever."))
    if gesignaleerd:
        uit.append(_meervoud(gesignaleerd, "1 punt van ontbrekend uitvoeringsbeleid is gesignaleerd: het beleid "
                             "ontbreekt.", "{n} punten van ontbrekend uitvoeringsbeleid zijn gesignaleerd: het beleid "
                             "ontbreekt."))
    weg = sum(d["actualiteit"] != "actueel" and d["beoordeling"] != "afgewezen" and d["rol"] not in DRAGEND
              for d in dragers)
    if weg:
        uit.append(_meervoud(weg, "1 contextpassage is gewijzigd, verworpen of verdwenen.",
                             "{n} contextpassages zijn gewijzigd, verworpen of verdwenen."))
    labels = [g.get("label", "") for g in inhoud["gevallen"]]
    grond = [d for d in dragers if d["rol"] == "grondslag" and d["beoordeling"] != "afgewezen"]
    if len(labels) > 1 and grond:
        alleen_regel = [l for l in labels if not any(d["geval"] == l for d in grond)]
        if alleen_regel:
            uit.append("Geval " + ", ".join(alleen_regel) + " rust alleen op een grondslag voor de hele regel: toets "
                       "of die grondslag dit geval ook draagt.")
    voorbeelden = inhoud.get("voorbeelden", [])
    los = [n for n, v in enumerate(voorbeelden, start=1) if v.get("oordeel") != "kan_niet"
           and any(b["code"] in ("invoer_ontbreekt", "niet_narekenbaar") for b in toets_voorbeeld(inhoud, v))]
    if los:
        uit.append(_meervoud(len(los), "Voorbeeld <nrs> is niet na te rekenen: het noemt de invoer niet per invoerbegrip.",
                             "De voorbeelden <nrs> zijn niet na te rekenen: ze noemen de invoer niet per "
                             "invoerbegrip.").replace("<nrs>", _nrs(los)))
    uit.extend(_waarden_buiten_bereik(voorbeelden, begrippen or {}))
    zelf = sum(bool(v.get("door")) and v.get("beoordeeld_door") == v.get("door") for v in voorbeelden
               if v.get("oordeel", "open") != "open")
    if zelf:
        uit.append(_meervoud(zelf, "1 voorbeeld is beoordeeld door wie het maakte.",
                             "{n} voorbeelden zijn beoordeeld door wie ze maakte."))
    return uit


#: Een waarde in een definitie (M04 H2 *Parameter*: de waarde is een eigen begrip): een bedrag, een percentage, of een
#: getal of telwoord met een eenheid ("6 weken", "zes weken", "2 maanden"). Een kaal getal is geen waarde: "art. 9 lid 1"
#: is een vindplaats (e2e-run 20 nov 2026, C). Een bekende parameterwaarde telt ook (`_noemt_waarde`).
_TELWOORD = (r"(?:\d+(?:[.,]\d+)?|een|één|twee|drie|vier|vijf|zes|zeven|acht|negen|tien|elf|twaalf|dertien|veertien|"
             r"vijftien|twintig|dertig|veertig|vijftig|zestig|honderd|duizend)")
_EENHEID = r"(?:dag|dagen|werkdagen|weken|week|maand|maanden|kwartaal|kwartalen|jaar|jaren|uur|uren|procent|euro)"
_WAARDE = re.compile(rf"€\s*\d|\d\s*%|\b{_TELWOORD}\s+{_EENHEID}\b", re.IGNORECASE)


def _noemt_waarde(definitie: str, waarden: list[dict]) -> bool:
    """Noemt de definitie een waarde: in de vorm van `_WAARDE`, of een parameterwaarde die voor dit begrip is
    vastgelegd ("zes weken" bij de wettelijke betalingstermijn)."""
    if _WAARDE.search(definitie):
        return True
    tekst = f" {definitie.lower()} "
    for w in waarden:
        waarde = " ".join(x for x in (w.get("waarde") or "", w.get("eenheid") or "") if x).strip().lower()
        if waarde and re.search(rf"(?<![\w]){re.escape(waarde)}(?![\w])", tekst):
            return True
    return False
#: Het regelbegrip heet "bepalen <uitvoer>" (M01 h.3 stap 3b; skill, *Eén regel per uitvoer*).
_BEPALEN = re.compile(r"^\s*(?:het\s+)?bepalen\b", re.IGNORECASE)
#: "bepalen van de/het/een …": de vorm is "bepalen <uitvoer>", zonder lidwoord en voorzetsel (besluit eigenaar 24 nov 2026,
#: plan lessen Termijnen-bibliotheek §7 vraag 5b). Een "van" dat bij de uitvoer zelf hoort ("bepalen termijn van betaling")
#: valt hier niet onder: alleen "van" direct na "bepalen" met een lidwoord erachter.
_BEPALEN_VAN = re.compile(r"^(\s*(?:het\s+)?bepalen)\s+van\s+(?:de|het|een)\s+(?=\S)", re.IGNORECASE)


def regelbegrip_voorstel(naam: str) -> str | None:
    """De naam in de vorm "bepalen <uitvoer>" als `naam` "bepalen van de/het …" is, anders None."""
    m = _BEPALEN_VAN.match(naam)
    return f"{m.group(1).strip()} {naam[m.end():]}" if m else None
#: De rollen waarmee een begrip op een formulering rust (niet `afgeleid` en niet `context`).
_OP_FORMULERING = ("duiding", "definitie")


def contextbronnen(bron_iris, context: list[str]) -> list[str]:
    """De bronselecties met de rol context (hun bron-IRI's uit `context`) waaronder een van deze bronnodes valt: het gat
    `rust_op_contextbron`. Eén regel voor de regels (`regel_gaten`) en de herleiding (`werkgebied_herleiding`)."""
    return sorted({c for iri in bron_iris for c in context if iri and iri.startswith(c)})


def regel_gaten(inhoud: dict, dragers: list[dict], begrippen: dict[str, dict], g: dict) -> list[dict]:
    """De gaten van het regelobject (plek `regel` in de skill). `g` komt uit `_gatgegevens`: welke elementen een begrip
    dragen, met welke rol de begrippen rusten, de parameterwaarden, de contextbronnen, de operatoren in de grondslag en
    de uitvoeren van de andere regels. Alleen lezen; geen oordeel over de inhoud."""
    uit: list[dict] = []
    actief = [d for d in dragers if d["beoordeling"] != "afgewezen"]
    if any(d["rol"] == "uitvoer" and d["element_id"] not in g["met_begrip"] for d in actief):
        uit.append(gat("uitvoer_zonder_begrip"))
    naam = begrippen.get(inhoud["regelbegrip_id"], {}).get("naam", "")
    if naam and not _BEPALEN.match(naam):
        uit.append(gat("regelbegrip_zonder_bepalen"))
    elif naam and (voorstel := regelbegrip_voorstel(naam)):
        uit.append(gat("regelbegrip_bepalen_van", naam=naam, voorstel=voorstel))
    for i in inhoud.get("invoer", []):
        b = begrippen.get(i["begrip_id"], {})
        if i.get("rol") == "parameter":
            if not any(w.get("geldig_vanaf") for w in g["waarden"].get(i["begrip_id"], [])):
                uit.append(gat("parameter_zonder_tijdvak", naam=b.get("naam") or i["begrip_id"]))
            if _noemt_waarde(b.get("definitie") or "", g["waarden"].get(i["begrip_id"], [])):
                uit.append(gat("parameterwaarde_in_definitie", naam=b.get("naam") or i["begrip_id"]))
        elif (i["begrip_id"] not in g["uitvoeren"]
              and not g["rollen"].get(i["begrip_id"], set()) & set(_OP_FORMULERING)):
            uit.append(gat("impliciete_invoer", naam=b.get("naam") or i["begrip_id"]))
    context = contextbronnen([(d.get("bewijs") or {}).get("eigenaar_iri", "") for d in actief], g["context"])
    if context:
        uit.append(gat("rust_op_contextbron", bron=", ".join(g["labels"].get(c, c) for c in context)))
    grondslag = {d["element_id"] for d in actief if d["rol"] == "grondslag"}
    for op in g["operatoren"]:
        if op["binnen"] & grondslag and op["id"] not in g["met_begrip"]:
            uit.append(gat("operator_zonder_begrip", tekst=op["tekst"]))
    uit += dragen_gaten(inhoud, begrippen, g.get("regels", {}), g.get("begrip_van"))
    return uit


def _kort(tekst: str, n: int = 80) -> str:
    tekst = " ".join(tekst.split())
    return tekst if len(tekst) <= n else tekst[: n - 1].rstrip() + "…"


def dragen_gaten(inhoud: dict, begrippen: dict[str, dict], regels: dict[str, dict],
                 begrip_van: dict[str, set[str]] | None = None) -> list[dict]:
    """Wat van een regel op niets rust (herleidbaarheid, rapport van 20 nov 2026): een voorwaarde zonder markering en
    zonder verwijzing, een verwijzing naar een geval dat niet (meer) geldt of waarvan de uitvoer geen invoer is, en een
    begrip in een uitkomst dat geen invoer is. `regels`: per regel-id van dit werkgebied `{status, labels, uitvoer,
    naam}`. Met `begrip_van` (per element de begrippen die erop rusten) ook een voorwaarde waarvan geen markering een
    invoerbegrip draagt (V6, plan lessen Termijnen-bibliotheek: wat ze toetst, is een begrip met een eigen regel). Een
    signaal, geen poort."""
    uit: list[dict] = []
    invoer = {i["begrip_id"] for i in inhoud.get("invoer", [])}
    genoemd = invoer | {inhoud.get("onderwerp_begrip_id") or ""}
    naam = lambda b: begrippen.get(b, {}).get("naam") or b  # noqa: E731
    for label, blad in voorwaarde_bladen(inhoud):
        v = blad.get("geval_van")
        if not v:
            if not blad.get("element_ids"):
                uit.append(gat("voorwaarde_zonder_markering", tekst=_kort(blad.get("tekst", "")),
                               geval=label or "de regel"))
            elif begrip_van is not None and not any(begrip_van.get(e, set()) & genoemd for e in blad["element_ids"]):
                uit.append(gat("voorwaarde_zonder_begrip", tekst=_kort(blad.get("tekst", "")),
                               geval=label or "de regel"))
            continue
        doel = regels.get(v["regel_id"])
        if doel is None or doel["status"] in ("afgewezen", "vervangen") or (
                v.get("geval") and v["geval"] not in doel["labels"]):
            uit.append(gat("verwijzing_niet_geldig", tekst=_kort(blad.get("tekst", "")), geval=label or "de regel"))
        elif doel["uitvoer"] not in invoer:
            uit.append(gat("verwijzing_zonder_invoer", regel=doel["naam"] or v["regel_id"],
                           uitvoer=naam(doel["uitvoer"])))
    vrij = invoer | {inhoud["uitvoer_begrip_id"], inhoud.get("onderwerp_begrip_id") or ""}
    los = list(dict.fromkeys(t["begrip_id"] for geval in inhoud.get("gevallen", []) for t in geval.get("uitkomst", [])
                             if t.get("soort") == "begrip" and t.get("begrip_id") not in vrij))
    for b in los:
        uit.append(gat("uitkomstbegrip_geen_invoer", naam=naam(b)))
    return uit


def _binnen(ankers: list[dict], om: list[dict]) -> bool:
    return any(a.get("bron_iri") == o.get("bron_iri") and o.get("start", 0) <= a.get("start", -1)
               and a.get("eind", 0) <= o.get("eind", -1) for a in ankers for o in om)


async def _gatgegevens(conn, werkgebied_id: str, rows, dragers: dict[str, list[dict]]) -> dict:
    """Alles wat `regel_gaten` leest, in een paar queries voor alle regels samen."""
    alle_dragers = [d for ds in dragers.values() for d in ds]
    # De operatoren in de laag van een grondslag, binnen haar span (alleen de lagen die geraakt zijn: geïndexeerd).
    grond = [d for d in alle_dragers if d["rol"] == "grondslag"]
    lagen = {(d.get("bewijs") or {}).get("laag_id") for d in grond} - {None, ""}
    operatoren = []
    if lagen:
        e = db.annotatie_v2_elementen
        for r in (await conn.execute(select(e.c.id, e.c.inhoud).where(e.c.laag_id.in_(sorted(lagen))))).all():
            el = r.inhoud or {}
            if el.get("klasse") != "Operator" or el.get("lifecycle") in ("rejected", "vervangen"):
                continue
            binnen = {d["element_id"] for d in grond if _binnen(el.get("ankers") or [], (d.get("bewijs") or {}).get("ankers") or [])}
            if binnen:
                operatoren.append({"id": r.id, "tekst": el.get("tekst", ""), "binnen": binnen})
    elementen = {d["element_id"] for d in alle_dragers} | {o["id"] for o in operatoren}
    invoer = {i["begrip_id"] for r in rows for i in r.inhoud.get("invoer", [])}
    k = db.begrip_koppelingen
    koppel = (await conn.execute(select(k.c.element_id, k.c.begrip_id, k.c.rol).where(
        k.c.werkgebied_id == werkgebied_id, k.c.verwijderd.is_(None),
        (k.c.element_id.in_(sorted(elementen)) | k.c.begrip_id.in_(sorted(invoer)))))).all() if elementen or invoer else []
    rollen: dict[str, set[str]] = {}
    begrip_van: dict[str, set[str]] = {}
    for x in koppel:
        rollen.setdefault(x.begrip_id, set()).add(x.rol)
        if x.rol != "context":
            begrip_van.setdefault(x.element_id, set()).add(x.begrip_id)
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
    uitvoeren = {x.inhoud["uitvoer_begrip_id"] for x in alle if x.status not in ("vervangen", "afgewezen")}
    b = db.begrippen
    ids = sorted({x.inhoud["regelbegrip_id"] for x in alle})
    namen = {x.id: (x.inhoud or {}).get("naam", "") for x in (await conn.execute(
        select(b.c.id, b.c.inhoud).where(b.c.id.in_(ids))))} if ids else {}
    regels = {x.id: {"status": x.status, "uitvoer": x.inhoud["uitvoer_begrip_id"],
                     "labels": [gv.get("label", "") for gv in x.inhoud.get("gevallen", [])],
                     "naam": namen.get(x.inhoud["regelbegrip_id"], "")} for x in alle}
    return {"regels": regels, "met_begrip": {x.element_id for x in koppel}, "begrip_van": begrip_van, "rollen": rollen,
            "waarden": waarden,
            "context": [c.bron_iri for c in ctx], "labels": {c.bron_iri: c.label or c.bron_iri for c in ctx},
            "operatoren": operatoren, "uitvoeren": uitvoeren}


def _regel(row, dragers: list[dict], begrippen: dict[str, dict], open_punten: list[dict] | None = None,
           gaten: list[dict] | None = None, geerfd: list[dict] | None = None, opvolging: dict | None = None) -> dict:
    namen = {i: b["naam"] for i, b in begrippen.items()}
    inhoud = row.inhoud
    uit = {"id": row.id, "werkgebied_id": row.werkgebied_id, "status": row.status, "revisie": row.revisie,
            "herkomst": row.herkomst, "opvolger_van": row.opvolger_van, "vervangen_door": row.vervangen_door,
            # De opvolging met de namen erbij (herhaalmeting na #1796): wie deze regel verving en welke regels hij
            # verving, zodat een lezer (Lex) de namen uit het resultaat heeft en niet alleen de id's.
            "opvolging": opvolging or {"vervangen_door": None, "vervangt": []},
            "inhoud": inhoud,
            "naam": namen.get(inhoud["regelbegrip_id"], ""), "uitvoer": namen.get(inhoud["uitvoer_begrip_id"], ""),
            "regeltekst": regeltekst(inhoud, namen),
            "begrippen": {i: begrippen[i] for i in genoemde_begrippen(inhoud) if i in begrippen},
            "dragers": dragers, "accorderen": poort(inhoud, dragers, begrippen, open_punten, geerfd),
            "signalen": signalen(inhoud, dragers, open_punten, geerfd, begrippen), "gaten": gaten or [],
            "open_punten": {"open": sum(p["status"] == "open" for p in open_punten or []), "totaal": len(open_punten or []),
                            "bij_voorganger": len(geerfd or [])},
            "aangemaakt_door": row.aangemaakt_door, "aangemaakt": _iso(row.aangemaakt), "gewijzigd": _iso(row.gewijzigd),
            "geaccordeerd_door": row.geaccordeerd_door, "geaccordeerd_op": _iso(row.geaccordeerd_op),
            "geaccordeerd_revisie": row.geaccordeerd_revisie}
    # De weergavestatus (plan-statussen): één status op het scherm, met de reden als er iets te doen is.
    return {**uit, "stand": weergavestatus.regel_kaart(uit)}


async def _open_punten_van(conn, werkgebied_id: str, regel_ids: list[str]) -> dict[str, list[dict]]:
    """Per regel de open punten die eraan of aan een van zijn gevallen hangen (het object van lessenbundel 4), licht:
    soort, status en vraag. Alleen lezen; het object en zijn besluitroute zijn van `open_punt_store`."""
    if not regel_ids:
        return {}
    t = db.open_punten
    rows = (await conn.execute(select(t.c.id, t.c.status, t.c.inhoud, t.c.keuze).where(t.c.werkgebied_id == werkgebied_id)
                               .order_by(t.c.aangemaakt, t.c.id))).all()
    uit: dict[str, list[dict]] = {}
    for x in rows:
        regels = {a["id"] for a in x.inhoud.get("hangt_aan", []) if a.get("soort") in ("regel", "geval")}
        for rid in regels & set(regel_ids):
            gekozen = (x.keuze or {}).get("gekozen", "")
            lezing = next((l for l in x.inhoud.get("lezingen") or [] if l.get("label") == gekozen), None) if gekozen else None
            uit.setdefault(rid, []).append({
                "id": x.id, "status": x.status, "soort": x.inhoud["soort"], "vraag": x.inhoud.get("vraag", ""),
                "gevallen": [a.get("geval", "") for a in x.inhoud.get("hangt_aan", [])
                             if a.get("soort") == "geval" and a.get("id") == rid],
                "gekozen": gekozen,
                "lezing_markeringen": [g["id"] for g in (lezing or {}).get("grondslag") or [] if g.get("soort") == "markering"],
            })
    return uit


async def _voorgangers(conn, werkgebied_id: str, regel_ids: list[str]) -> dict[str, list[str]]:
    """Per regel de regels die door hem zijn vervangen (`vervangen_door`), A2."""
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
    ids = {i for r in rows for i in genoemde_begrippen(r.inhoud)}
    begrippen = await _begrippen(conn, werkgebied_id, ids)
    voor = await _voorgangers(conn, werkgebied_id, [r.id for r in rows])
    punten = await _open_punten_van(conn, werkgebied_id, [r.id for r in rows] + [v for vs in voor.values() for v in vs])
    g = await _gatgegevens(conn, werkgebied_id, rows, dragers)
    # De namen van de regels in de opvolging, uit `_gatgegevens` (dat leest alle regels van het werkgebied al).
    naam = {rid: x["naam"] for rid, x in g["regels"].items()}
    kort_ = lambda rid: {"id": rid, "naam": naam.get(rid, "")}  # noqa: E731

    def opvolging(r) -> dict:
        vervangt = list(dict.fromkeys([*([r.opvolger_van] if r.opvolger_van else []), *voor.get(r.id, [])]))
        return {"vervangen_door": kort_(r.vervangen_door) if r.vervangen_door else None,
                "vervangt": [kort_(v) for v in vervangt]}
    uit = [_regel(r, dragers.get(r.id, []), begrippen, punten.get(r.id, []),
                  regel_gaten(r.inhoud, dragers.get(r.id, []), begrippen, g),
                  [p for v in voor.get(r.id, []) for p in punten.get(v, [])], opvolging(r)) for r in rows]
    for regel in uit:
        # Lex rekent de voorbeelden na (G16 stap 2, besluit V5): afgeleid bij het lezen, nooit bewaard.
        regel["rekenen"] = regel_rekenen.rekenen(regel["inhoud"], begrippen, g["begrip_van"])
    return uit


def smalle_drager(d: dict) -> dict:
    """Een drager zonder ankers en bewijsstand: wat een beoordelaar per drager nodig heeft (B1)."""
    b = d.get("bewijs") or {}
    return {"id": d["id"], "element_id": d["element_id"], "rol": d["rol"], "geval": d["geval"],
            "beoordeling": d["beoordeling"], "motivering": d.get("motivering", ""), "actualiteit": d.get("actualiteit"),
            "beoordeeld_door": d.get("beoordeeld_door"), "klasse": b.get("klasse", ""), "tekst": b.get("tekst", ""),
            "vindplaats": b.get("vindplaats", ""), "bron": d.get("bron")}


def stand(regel: dict) -> dict:
    """De stand van een regel zonder inhoud, dragers en begrippen (`?vorm=kort`, B1 van de e2e-run van 20 nov 2026):
    een drager-PATCH gaf de hele regel terug (13k–53k tekens), en wie veel dragers na elkaar beoordeelt, liep daarop
    vast. Het patroon is dat van `begrip_store.begripkort`."""
    return {"id": regel["id"], "revisie": regel["revisie"], "status": regel["status"],
            "vervangen_door": regel.get("vervangen_door"), "opvolger_van": regel.get("opvolger_van"),
            "opvolging": regel.get("opvolging"), "accorderen": regel["accorderen"],
            "signalen": regel["signalen"], "open_punten": regel["open_punten"], "stand": regel.get("stand")}


def kort(regel: dict, drager_id: str | None = None) -> dict:
    uit = stand(regel)
    if drager_id:
        uit["drager"] = next((smalle_drager(d) for d in regel["dragers"] if d["id"] == drager_id), None)
    return uit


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


STATUS_VOLGORDE = {"concept": 0, "geaccordeerd": 1, "geaccordeerd_als_beleidsregel": 1, "afgewezen": 2, "vervangen": 3}


async def overzicht(q: str = "", status: list[str] | None = None, werkgebied_id: str | None = None,
                    door: str | None = None, stand: str | None = None) -> dict:
    """De regels van alle werkgebieden als lichte rij, voor het overzicht in de zijbalk (zoals `GET /v1/begrippen`).
    Zoeken op de naam, de uitvoer en de regeltekst; `door` beperkt tot regels waarvan deze gebruiker een revisie maakte
    (*Door mij bewerkt*). `stand` filtert op de weergavestatus (plan-statussen). De tellers (`per_status`, de opgeslagen
    status, voor Lex; `per_stand`, de weergavestatus, die elkaar uitsluit) gelden voor dezelfde filters zonder het status-
    en het standfilter. De lichte rij kent de poort en de open punten niet: een concept krijgt de algemene reden."""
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
    # De opvolging met namen, in dezelfde vorm als de kaart (`opvolging`, slotmeting na #1798: `search_regels` gaf
    # `vervangen_door` niet, `get_regel` wel). De namen uit de regels zelf; buiten het filter blijft alleen het id.
    regelnaam = {x.id: namen.get(x.inhoud["regelbegrip_id"], "") for x in rows}
    voorgangers: dict[str, list[str]] = {}
    for x in rows:
        if x.vervangen_door:
            voorgangers.setdefault(x.vervangen_door, []).append(x.id)
    kort_ = lambda rid: {"id": rid, "naam": regelnaam.get(rid, "")}  # noqa: E731
    rijen = []
    for x in rows:
        tekst = regeltekst(x.inhoud, namen)["tekst"]
        vervangt = list(dict.fromkeys([*([x.opvolger_van] if x.opvolger_van else []), *voorgangers.get(x.id, [])]))
        rijen.append({"id": x.id, "werkgebied_id": x.werkgebied_id, "werkgebied_naam": x.wg_naam or "",
                      "naam": namen.get(x.inhoud["regelbegrip_id"], ""), "uitvoer": namen.get(x.inhoud["uitvoer_begrip_id"], ""),
                      "status": x.status, "revisie": x.revisie, "soort": x.inhoud["soort"],
                      "brontype": x.inhoud.get("brontype", "wet"), "gevallen": len(x.inhoud["gevallen"]),
                      "regeltekst": tekst, "herkomst": x.herkomst, "gewijzigd": _iso(x.gewijzigd),
                      "stand": weergavestatus.van_regel(x.status, herkomst=x.herkomst,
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
    """De afleidingsregels van een werkgebied in het kort (stap 7 van het rapport over de herleidbaarheid, 20 nov 2026):
    een telling per status en per regel naam, uitvoer, status en het aantal gevallen, de geldende eerst. Licht: de rijen
    van het overzicht, zonder dragers, poort en gaten. Lex leest het in het dossier van het gesprek; de regel zelf leest
    hij met `get_regel`."""
    rijen = (await overzicht(werkgebied_id=werkgebied_id))["resultaten"]
    telling: dict[str, int] = {}
    for x in rijen:
        telling[x["status"]] = telling.get(x["status"], 0) + 1
    return {"telling": telling, "afgekapt": max(0, len(rijen) - MAX_SAMENVATTING),
            "regels": [{k: x[k] for k in ("id", "naam", "uitvoer", "status", "soort", "brontype", "gevallen")}
                       for x in rijen[:MAX_SAMENVATTING]]}


def keten(regels: list[dict]) -> dict:
    """De afleidingshiërarchie (ADR-018 §3, D2), afgeleid. Pijlen van de regel die een begrip afleidt naar de regel die
    het gebruikt; de volgorde van onder naar boven; basisgegevens (invoer zonder regel) en signalen."""
    actief = [x for x in regels if x["status"] not in ("vervangen", "afgewezen")]
    door: dict[str, list[str]] = {}
    for x in actief:
        door.setdefault(x["inhoud"]["uitvoer_begrip_id"], []).append(x["id"])
    pijlen, basis = _invoerpijlen(actief, door)
    _voorwaardepijlen(actief, pijlen)
    sig = _ketensignalen(actief, door)
    volgorde = _van_onder_naar_boven(actief, pijlen, sig)
    return {"regels": [{"id": x["id"], "naam": x["naam"], "uitvoer": x["uitvoer"], "status": x["status"],
                        "soort": x["inhoud"]["soort"], "gevallen": len(x["inhoud"]["gevallen"]),
                        "brontype": x["inhoud"].get("brontype", "wet")} for x in actief],
            "volgorde": volgorde, "pijlen": pijlen,
            "basisgegevens": [{"begrip_id": k, "naam": v} for k, v in basis.items()], "signalen": sig}


def _invoerpijlen(actief: list[dict], door: dict[str, list[str]]) -> tuple[list[dict], dict[str, str]]:
    """Een pijl per invoer die een andere regel afleidt; een invoer zonder regel is een basisgegeven."""
    pijlen: list[dict] = []
    basis: dict[str, str] = {}
    for x in actief:
        for i in x["inhoud"].get("invoer", []):
            bronnen = door.get(i["begrip_id"], [])
            for van in bronnen:
                pijlen.append({"van": van, "naar": x["id"], "begrip_id": i["begrip_id"], "via": "invoer"})
            if not bronnen and i.get("rol", "invoer") == "invoer":
                basis.setdefault(i["begrip_id"], x["begrippen"].get(i["begrip_id"], {}).get("naam", ""))
    return pijlen, basis


def _voorwaardepijlen(actief: list[dict], pijlen: list[dict]) -> None:
    """Een voorwaarde over een geval van een andere regel (`geval_van`) is ook een pijl, met dat geval erbij: zo sluit de
    keten op het niveau van een geval. Een pijl die er via de invoer al is, krijgt het geval erbij in plaats van een
    tweede pijl."""
    per_id = {x["id"]: x for x in actief}
    for x in actief:
        for label, blad in voorwaarde_bladen(x["inhoud"]):
            v = blad.get("geval_van")
            if not v or v["regel_id"] not in per_id or v["regel_id"] == x["id"]:
                continue
            uitvoer = per_id[v["regel_id"]]["inhoud"]["uitvoer_begrip_id"]
            pijl = next((p for p in pijlen if p["van"] == v["regel_id"] and p["naar"] == x["id"]), None)
            if pijl is None:
                pijl = {"van": v["regel_id"], "naar": x["id"], "begrip_id": uitvoer, "via": "voorwaarde"}
                pijlen.append(pijl)
            plek = {"van_geval": v.get("geval", ""), "in_geval": label}
            if plek not in pijl.setdefault("gevallen", []):
                pijl["gevallen"].append(plek)


def _signaal(soort: str, **velden) -> dict:
    g = gat(soort)
    return {"soort": soort, "code": g["code"], **velden, "melding": g["tekst"]}


def _ketensignalen(actief: list[dict], door: dict[str, list[str]]) -> list[dict]:
    sig = [_signaal("zelfde_uitvoer", regel_ids=ids, begrip_id=uitvoer) for uitvoer, ids in door.items() if len(ids) > 1]
    # L-3a-1: één regelbegrip voor regels met verschillende uitvoeren. Het omgekeerde (twee regelbegrippen voor één
    # uitvoer) is `zelfde_uitvoer` hierboven: dan zijn het twee regels.
    per_begrip: dict[str, set[str]] = {}
    for x in actief:
        per_begrip.setdefault(x["inhoud"]["regelbegrip_id"], set()).add(x["inhoud"]["uitvoer_begrip_id"])
    sig += [_signaal("regelbegrip_meer_uitvoeren", begrip_id=begrip,
                     regel_ids=[x["id"] for x in actief if x["inhoud"]["regelbegrip_id"] == begrip])
            for begrip, uitvoeren in per_begrip.items() if len(uitvoeren) > 1]
    # V6: dezelfde voorwaarde (dezelfde markeringen, zonder verwijzing) in meer regels is één begrip met een eigen regel.
    per_voorwaarde: dict[tuple[str, ...], list[str]] = {}
    for x in actief:
        for _, blad in voorwaarde_bladen(x["inhoud"]):
            if blad.get("element_ids") and not blad.get("geval_van"):
                ids = per_voorwaarde.setdefault(tuple(sorted(blad["element_ids"])), [])
                if x["id"] not in ids:
                    ids.append(x["id"])
    sig += [_signaal("voorwaarde_herhaald", regel_ids=ids, element_ids=list(elementen))
            for elementen, ids in per_voorwaarde.items() if len(ids) > 1]
    return sig


def _van_onder_naar_boven(actief: list[dict], pijlen: list[dict], sig: list[dict]) -> list[str]:
    """Van onder naar boven: een regel komt na alles waar hij op volgt (Kahn); wat overblijft zit in een kring."""
    na = {x["id"]: {p["van"] for p in pijlen if p["naar"] == x["id"] and p["van"] != x["id"]} for x in actief}
    volgorde: list[str] = []
    rest = dict(na)
    while rest:
        klaar = sorted((i for i, v in rest.items() if not (v - set(volgorde))),
                       key=lambda i: next(n for n, x in enumerate(actief) if x["id"] == i))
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
    """De revisies, nieuwste eerst. `kort`: zonder de inhoud per revisie (die kopie is het grootste deel)."""
    await haal(werkgebied_id, regel_id)
    t = db.regel_revisies
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(t).where(t.c.regel_id == regel_id).order_by(t.c.revisie.desc())
                                   .limit(limit))).all()
    return [{"revisie": r.revisie, "actie": r.actie, "detail": r.detail, "status": r.status,
             **({} if kort else {"inhoud": r.inhoud}), "actor": r.actor, "tijdstip": _iso(r.tijdstip)} for r in rows]


# --- toetsen -----------------------------------------------------------------------------------------

async def _toets_begrippen(conn, werkgebied_id: str, inhoud: dict) -> None:
    ids = set(genoemde_begrippen(inhoud))
    gevonden = await _begrippen(conn, werkgebied_id, ids)
    onbekend = sorted(ids - set(gevonden))
    if onbekend:
        raise HTTPException(422, {"fout": "begrip_onbekend", "begrip_ids": onbekend,
                                  "melding": "Niet elk genoemd begrip bestaat in dit werkgebied."})
    vervangen = [gevonden[i]["naam"] for i in sorted(ids) if gevonden[i]["status"] == "vervangen"]
    if vervangen:
        raise HTTPException(409, {"fout": "vervangen", "melding": "Een regel noemt geen vervangen begrip: "
                                  + ", ".join(vervangen) + ". Gebruik de opvolger."})


async def _toets_grondslag(conn, werkgebied_id: str, inhoud: dict, dragers: list[DragerInvoer],
                           bewijs: dict[str, dict], al: list[dict] | None = None) -> None:
    """Minstens één grondslag (nieuw of al aanwezig), en elke nieuwe grondslag is er een (ADR-018 §2)."""
    nieuw = [d for d in dragers if d.rol.value == "grondslag"]
    bestaand = [d for d in (al or []) if d["rol"] == "grondslag" and d["beoordeling"] != "afgewezen"]
    if not nieuw and not bestaand:
        raise HTTPException(422, {"fout": "geen_grondslag", "melding": "Een regel rust op een formulering in de tekst: "
                                  "geef minstens één drager met de rol grondslag."})
    k = db.begrip_koppelingen
    duidend = set((await conn.execute(select(k.c.element_id).where(
        k.c.werkgebied_id == werkgebied_id, k.c.begrip_id == inhoud["uitvoer_begrip_id"], k.c.rol == "duiding",
        k.c.verwijderd.is_(None), k.c.beoordeling != "afgewezen"))).scalars().all())
    fout = [d.element_id for d in nieuw
            if bewijs[d.element_id].get("klasse") not in GRONDSLAG_KLASSEN and d.element_id not in duidend]
    if fout:
        raise HTTPException(422, {"fout": "geen_grondslag", "element_ids": fout,
                                  "melding": "Een grondslag is een Afleidingsregel, een Rechtsbetrekking of een "
                                             "Tijdsaanduiding, of een passage die het afgeleide begrip aanduidt."})


async def _toets_verwijzingen(conn, werkgebied_id: str, inhoud: dict, regel_id: str | None) -> None:
    """Een voorwaarde die naar een geval van een andere regel verwijst (`geval_van`), verwijst naar een geldende regel in
    dit werkgebied en naar een geval dat die regel heeft (422 `verwijzing_onbekend`). Bij een regel met meer gevallen
    is het geval verplicht. Wordt de andere regel later afgewezen of vervangen, dan is dat een gat, geen fout."""
    verwijzingen = [blad["geval_van"] for _, blad in voorwaarde_bladen(inhoud) if blad.get("geval_van")]
    verwijzingen += [x for v in inhoud.get("voorbeelden", []) for x in v.get("van_geval") or []]
    invoer = {i["begrip_id"] for i in inhoud.get("invoer", [])}
    vreemd = sorted({w["begrip_id"] for v in inhoud.get("voorbeelden", []) for w in v.get("waarden") or []} - invoer)
    if vreemd:
        raise HTTPException(422, {"fout": "waarde_geen_invoer", "begrip_ids": vreemd,
                                  "melding": "Een voorbeeld geeft een waarde voor een begrip dat geen invoer van de "
                                             "regel is."})
    if not verwijzingen:
        return
    r = db.regels
    ids = sorted({v["regel_id"] for v in verwijzingen})
    rijen = {x.id: x for x in (await conn.execute(select(r.c.id, r.c.status, r.c.inhoud).where(
        r.c.werkgebied_id == werkgebied_id, r.c.id.in_(ids)))).all()}
    for v in verwijzingen:
        x = rijen.get(v["regel_id"])
        labels = [g.get("label", "") for g in (x.inhoud.get("gevallen", []) if x else [])]
        if v["regel_id"] == regel_id:
            melding = "Een voorwaarde verwijst niet naar een geval van haar eigen regel."
        elif x is None or x.status in ("afgewezen", "vervangen"):
            melding = "Een voorwaarde verwijst naar een regel die in dit werkgebied niet (meer) geldt."
        elif v.get("geval") and v["geval"] not in labels:
            melding = f"De regel waarnaar een voorwaarde verwijst, heeft geen geval {v['geval']}."
        elif not v.get("geval") and len(labels) > 1:
            melding = "De regel waarnaar een voorwaarde verwijst, heeft meer gevallen: noem het geval."
        else:
            continue
        raise HTTPException(422, {"fout": "verwijzing_onbekend", "verwijzing": v, "melding": melding})


def _toets_gevallen(inhoud: dict, dragers: list[DragerInvoer]) -> None:
    labels = {g["label"] for g in inhoud["gevallen"]}
    fout = sorted({d.geval for d in dragers if d.geval and d.geval not in labels}
                  | {v["geval"] for v in inhoud.get("voorbeelden", []) if v.get("geval") and v["geval"] not in labels})
    if fout:
        raise HTTPException(422, {"fout": "geval_onbekend", "gevallen": fout,
                                  "melding": "Een drager of voorbeeld noemt een geval dat de regel niet heeft."})


# --- schrijven ---------------------------------------------------------------------------------------

def inhoud_van(model) -> dict:
    """De inhoud zoals ze wordt bewaard. Een voorwaarde zonder verwijzing draagt geen `geval_van: null`: anders zou een
    regel van vóór dat veld bij elke gelijke PATCH een nieuwe revisie krijgen."""
    inhoud = model.model_dump(mode="json")
    for _, blad in voorwaarde_bladen(inhoud):
        if blad.get("geval_van") is None:
            blad.pop("geval_van", None)
    for v in inhoud.get("voorbeelden", []):           # idem voor een voorbeeld zonder waarden of gevallen eronder
        for k in ("waarden", "van_geval"):
            if not v.get(k):
                v.pop(k, None)
    if not inhoud.get("eigenaar"):                    # idem voor een regel zonder eigenaar (V4)
        inhoud.pop("eigenaar", None)
    return inhoud

async def _revisieregel(conn, regel_id, revisie, actie, detail, status, inhoud, actor, tijdstip):
    await conn.execute(insert(db.regel_revisies).values(
        regel_id=regel_id, revisie=revisie, actie=actie, detail=detail, status=status, inhoud=inhoud, actor=actor,
        tijdstip=tijdstip))


async def _voeg_dragers_toe(conn, werkgebied_id: str, regel_id: str, dragers: list[DragerInvoer],
                            bewijs: dict[str, dict], actor: str) -> list[str]:
    """Voegt de dragers toe die er nog niet zijn (element, rol, geval); geeft hun element-id's."""
    d = db.regel_dragers
    al = {(r.element_id, r.rol, r.geval) for r in (await conn.execute(select(d).where(
        d.c.regel_id == regel_id, d.c.verwijderd.is_(None)))).all()}
    nieuw, nu = [], db.utcnow()
    for x in dragers:
        sleutel = (x.element_id, x.rol.value, x.geval)
        if sleutel in al:
            continue
        al.add(sleutel)
        await conn.execute(insert(d).values(
            id=str(uuid.uuid4()), regel_id=regel_id, werkgebied_id=werkgebied_id, element_id=x.element_id,
            rol=x.rol.value, geval=x.geval, bewijs=bewijs[x.element_id], beoordeling="open", toegevoegd_door=actor,
            toegevoegd=nu))
        nieuw.append(x.element_id)
    return nieuw


def voorwaarde_dragers(inhoud: dict, al: set[str]) -> list[DragerInvoer]:
    """De markeringen in de voorwaarden die nog geen drager van de regel zijn, als drager met de rol voorwaarde bij hun
    geval (B3 van de e2e-run van 20 nov 2026): zo valt geen markering waarop de regel rust buiten de beoordeling.
    `al`: de element-id's die al een *dragende* drager zijn; een contextdrager telt niet (bevinding 1)."""
    uit: list[DragerInvoer] = []
    for label, blad in voorwaarde_bladen(inhoud):
        for e in blad.get("element_ids") or []:
            if e not in al:
                al.add(e)
                uit.append(DragerInvoer(element_id=e, rol=DragerRol.voorwaarde, geval=label))
    return uit


def voorbeelden_na(oud: list[dict], nieuw: list[dict], actor: str) -> list[dict]:
    """De voorbeelden na een schrijfactie (B4: maker en beoordelaar). Een voorbeeld dat er al was (zelfde geval, invoer
    en uitkomst), houdt zijn oordeel en wie het maakte en beoordeelde. Een nieuw of gewijzigd voorbeeld is van de actor
    en `open`: een oordeel komt alleen via `beoordeel_voorbeeld`, zodat maken en beoordelen twee handelingen zijn."""
    def sleutel(v: dict) -> tuple:
        # Andere waarden of een ander geval eronder is een ander voorbeeld: dan geldt het oordeel niet meer.
        return ((v.get("geval") or "").strip(), " ".join((v.get("invoer") or "").split()),
                " ".join((v.get("uitkomst") or "").split()),
                tuple(sorted((w["begrip_id"], w["waarde"].strip()) for w in v.get("waarden") or [])),
                tuple(sorted((x["regel_id"], x.get("geval", "")) for x in v.get("van_geval") or [])))
    over: dict[tuple, list[dict]] = {}
    for v in oud:
        over.setdefault(sleutel(v), []).append(v)
    uit = []
    for v in nieuw:
        bestaand = over[sleutel(v)].pop(0) if over.get(sleutel(v)) else None
        if bestaand:
            uit.append({**v, **{k: bestaand.get(k, d) for k, d in
                                (("oordeel", "open"), ("door", ""), ("beoordeeld_door", ""), ("beoordeeld_op", ""),
                                 ("reden", ""))}})
        else:
            uit.append({**v, "oordeel": "open", "door": actor, "beoordeeld_door": "", "beoordeeld_op": "", "reden": ""})
    return uit


#: De velden buiten de gevallen waarvan een wijziging elk oordeel raakt: een andere uitvoer, invoer of soort maakt van
#: elk voorbeeld een ander voorbeeld. Toelichting, lidwoord en brontype doen dat niet.
_INHOUD_VOOR_ALLE = ("soort", "regelbegrip_id", "uitvoer_begrip_id", "onderwerp_begrip_id", "invoer")


def heropen_oordelen(oud: dict, nieuw: dict) -> list[int]:
    """Zet het oordeel over een voorbeeld terug op `open` als het geval waarbij het hoort inhoudelijk veranderde
    (voorwaarden, uitkomst of voorrang), of de regel zelf (`_INHOUD_VOOR_ALLE`). Een oordeel slaat op een versie van de
    regel; zonder dit ging de poort meteen weer open zonder dat iemand het voorbeeld tegen de nieuwe regel nakeek
    (review regelstapel 20 nov 2026, bevinding 6; ADR-018 besluit 2). Wijzigt `nieuw["voorbeelden"]` en geeft de
    nummers (vanaf 1) van wat terug op open ging."""
    def inhoud(g: dict) -> tuple:
        return (g.get("voorwaarden"), g.get("uitkomst"), g.get("voorrang", 0))
    alle = any(oud.get(k) != nieuw.get(k) for k in _INHOUD_VOOR_ALLE)
    oude = {g.get("label", ""): inhoud(g) for g in oud.get("gevallen", [])}
    enkel = len(nieuw.get("gevallen", [])) == 1
    veranderd = {g.get("label", "") for g in nieuw.get("gevallen", []) if oude.get(g.get("label", "")) != inhoud(g)}
    uit = []
    for nr, v in enumerate(nieuw.get("voorbeelden", []), start=1):
        geval = v.get("geval") or ""
        raakt = alle or geval in veranderd or (enkel and not geval and veranderd)
        if raakt and v.get("oordeel", "open") != "open":
            v.update(oordeel="open", beoordeeld_door="", beoordeeld_op="", reden="")
            uit.append(nr)
    return uit


async def _toets_enige_uitvoer(conn, werkgebied_id: str, uitvoer: str) -> None:
    """Geen tweede regel naast een geldende regel met dezelfde uitvoer (de begrenzing van het agent-token). Binnen het
    werkgebiedslot van `maak`, zodat twee runs tegelijk niet allebei een regel aanmaken (review api, 8 dec 2026)."""
    r = db.regels
    for (inhoud,) in (await conn.execute(select(r.c.inhoud).where(
            r.c.werkgebied_id == werkgebied_id, r.c.status.notin_(("afgewezen", "vervangen"))))).all():
        if (inhoud or {}).get("uitvoer_begrip_id") == uitvoer:
            raise HTTPException(409, {"fout": "uitvoer_heeft_regel",
                                      "melding": "Er ligt al een regel met deze uitvoer; vul die aan in plaats van een "
                                                 "tweede voor te stellen."})


async def maak(werkgebied: dict, invoer: RegelAanmaak, actor: str, resolve: Resolver, *,
               enige_uitvoer: bool = False) -> dict:
    """Een nieuwe regel, als concept. Met `enige_uitvoer` (een voorstel van Lex) weigert hij een tweede regel naast een
    geldende met dezelfde uitvoer: 409 `uitvoer_heeft_regel`, getoetst onder het slot."""
    inhoud = inhoud_van(invoer.inhoud)
    inhoud["voorbeelden"] = voorbeelden_na([], inhoud.get("voorbeelden", []), actor)
    dragers = [*invoer.dragers, *voorwaarde_dragers(inhoud, {d.element_id for d in invoer.dragers
                                                             if d.rol.value in DRAGEND})]
    _toets_gevallen(inhoud, dragers)
    bewijs = await begrip_store.bewijzen(werkgebied, [d.element_id for d in dragers], resolve)
    wid, rid, nu = werkgebied["id"], str(uuid.uuid4()), db.utcnow()
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, wid, slot=True)
        if enige_uitvoer:
            await _toets_enige_uitvoer(conn, wid, inhoud["uitvoer_begrip_id"])
        await _toets_begrippen(conn, wid, inhoud)
        await _toets_verwijzingen(conn, wid, inhoud, None)
        await _toets_grondslag(conn, wid, inhoud, dragers, bewijs)
        await conn.execute(insert(db.regels).values(
            id=rid, werkgebied_id=wid, status="concept", revisie=1, inhoud=inhoud, herkomst=invoer.herkomst,
            aangemaakt_door=actor, aangemaakt=nu, gewijzigd=nu))
        nieuw = await _voeg_dragers_toe(conn, wid, rid, dragers, bewijs, actor)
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


async def _huidige_dragers(conn, werkgebied_id: str, regel_id: str) -> list[dict]:
    return (await _dragers_van(conn, werkgebied_id, [regel_id])).get(regel_id, [])


async def _element_ids_van(werkgebied_id: str, regel_id: str) -> set[str]:
    """De element-id's met een dragende drager (bevinding 1: een contextdrager draagt een voorwaarde niet)."""
    d = db.regel_dragers
    async with db.get_engine().connect() as conn:
        return set((await conn.execute(select(d.c.element_id).where(
            d.c.werkgebied_id == werkgebied_id, d.c.regel_id == regel_id, d.c.verwijderd.is_(None),
            d.c.rol.in_(DRAGEND)))).scalars().all())


async def wijzig(werkgebied: dict, regel_id: str, w: RegelWijziging, actor: str, resolve: Resolver) -> dict:
    werkgebied_id = werkgebied["id"]
    nieuw = inhoud_van(w.inhoud)
    # Een nieuwe markering in een voorwaarde wordt een drager (B3). Het bewijs vraagt de graaf, dus vóór de transactie;
    # in de transactie telt alleen wat er dan nog geen drager is.
    extra = voorwaarde_dragers(nieuw, await _element_ids_van(werkgebied_id, regel_id))
    bewijs = await begrip_store.bewijzen(werkgebied, [d.element_id for d in extra], resolve) if extra else {}
    detail: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, w.verwachte_revisie, actor, "regel-gewijzigd",
                                 detail) as (row, stand):
            nieuw["voorbeelden"] = voorbeelden_na(row.inhoud.get("voorbeelden", []), nieuw.get("voorbeelden", []), actor)
            heropend = heropen_oordelen(row.inhoud, nieuw)
            if heropend:
                detail["voorbeelden_heropend"] = heropend
            if nieuw == row.inhoud:
                stand["geen_wijziging"] = True
            else:
                await _toets_begrippen(conn, werkgebied_id, nieuw)
                await _toets_verwijzingen(conn, werkgebied_id, nieuw, regel_id)
                dragers = await _huidige_dragers(conn, werkgebied_id, regel_id)
                labels = {g["label"] for g in nieuw["gevallen"]}
                if any(d["geval"] and d["geval"] not in labels for d in dragers):
                    raise HTTPException(422, {"fout": "geval_onbekend", "melding": "Een drager hoort bij een geval dat "
                                              "niet meer bestaat. Haal die drager eerst weg."})
                extra = [x for x in extra if x.element_id not in {d["element_id"] for d in dragers if d["rol"] in DRAGEND}]
                _toets_gevallen(nieuw, extra)
                detail["velden"] = sorted(k for k in nieuw if nieuw.get(k) != row.inhoud.get(k))
                if extra:
                    detail["element_ids"] = await _voeg_dragers_toe(conn, werkgebied_id, regel_id, extra, bewijs, actor)
                stand["inhoud"] = nieuw
    return await haal(werkgebied_id, regel_id)


async def beoordeel_voorbeeld(werkgebied_id: str, regel_id: str, nr: int, w: VoorbeeldBeoordeling, actor: str) -> dict:
    """Het oordeel over één voorbeeld (`nr` telt vanaf 1, in de volgorde van de kaart), B4. `verwachte_revisie` borgt
    dat het voorbeeld op die plek het voorbeeld is dat de beoordelaar zag. Wie het oordeel gaf, staat bij het voorbeeld;
    is dat de maker, dan noemt de regel dat als signaal."""
    detail: dict = {"nr": nr, "oordeel": w.oordeel.value}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, w.verwachte_revisie, actor, "voorbeeld-beoordeeld",
                                 detail) as (row, stand):
            voorbeelden = [dict(v) for v in row.inhoud.get("voorbeelden", [])]
            if not 1 <= nr <= len(voorbeelden):
                raise HTTPException(404, {"fout": "niet_gevonden", "melding": f"Deze regel heeft geen voorbeeld {nr}."})
            v = voorbeelden[nr - 1]
            toelichting = v.get("toelichting", "") if w.toelichting is None else w.toelichting.strip()
            beoordeeld = w.oordeel.value != "open"
            zelfde_oordeel = v.get("oordeel", "open") == w.oordeel.value
            oud = v.get("reden", "")
            reden = w.reden.strip() if beoordeeld else ""
            if w.reden_aanvullen and reden and oud:
                # Aanvullen, niet vervangen (zoals `motivatie_aanvullen` bij een begripskoppeling): de grond van de vorige
                # beoordelaar blijft staan, met wie aanvult erbij.
                reden = f"{oud}\n{actor}: {reden}"[:2000]
            if zelfde_oordeel and v.get("toelichting", "") == toelichting and oud == reden:
                stand["geen_wijziging"] = True
            else:
                v.update(oordeel=w.oordeel.value, toelichting=toelichting, reden=reden)
                # Het moment en de persoon van het oordeel schuiven alleen op als het oordeel zelf verandert: een reden
                # aanvullen of verbeteren is geen nieuw oordeel.
                if not zelfde_oordeel:
                    v.update(beoordeeld_door=actor if beoordeeld else "",
                             beoordeeld_op=db.utcnow().isoformat() if beoordeeld else "")
                if reden != oud:
                    detail["reden"] = reden
                    if oud:
                        detail["reden_voor"] = oud              # wat vervangen of aangevuld wordt, staat in de revisie
                detail["door_maker"] = beoordeeld and bool(v.get("door")) and v.get("door") == actor
                stand["inhoud"] = {**row.inhoud, "voorbeelden": voorbeelden}
    return await haal(werkgebied_id, regel_id)


async def voeg_dragers_toe(werkgebied: dict, regel_id: str, w: DragersToevoegen, actor: str, resolve: Resolver) -> dict:
    bewijs = await begrip_store.bewijzen(werkgebied, [d.element_id for d in w.dragers], resolve)
    wid = werkgebied["id"]
    detail: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, wid, regel_id, w.verwachte_revisie, actor, "drager-toegevoegd",
                                 detail) as (row, stand):
            _toets_gevallen(row.inhoud, w.dragers)
            if any(d.rol.value == "grondslag" for d in w.dragers):
                await _toets_grondslag(conn, wid, row.inhoud, [d for d in w.dragers if d.rol.value == "grondslag"],
                                       bewijs, await _huidige_dragers(conn, wid, regel_id))
            nieuw = await _voeg_dragers_toe(conn, wid, regel_id, w.dragers, bewijs, actor)
            if not nieuw:
                stand["geen_wijziging"] = True
            detail["element_ids"] = nieuw
    return await haal(wid, regel_id)


async def wijzig_drager(werkgebied_id: str, regel_id: str, drager_id: str, w: DragerWijziging, actor: str) -> dict:
    d = db.regel_dragers
    motivering = w.motivering.strip()
    detail: dict = {"drager_id": drager_id, "beoordeling": w.beoordeling.value, **({"motivering": motivering} if motivering else {})}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, w.verwachte_revisie, actor, "drager-beoordeeld",
                                 detail) as (_, stand):
            rij = (await conn.execute(select(d).where(d.c.id == drager_id, d.c.regel_id == regel_id,
                                                      d.c.verwijderd.is_(None)))).first()
            if rij is None:
                raise HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze drager bestaat niet (meer)."})
            if rij.beoordeling == w.beoordeling.value and (not motivering or motivering == (rij.motivering or "")):
                stand["geen_wijziging"] = True
            else:
                open_ = w.beoordeling.value == "open"
                await conn.execute(update(d).where(d.c.id == drager_id).values(
                    beoordeling=w.beoordeling.value, beoordeeld_door=None if open_ else actor,
                    beoordeeld_op=None if open_ else db.utcnow(), motivering=motivering))
    return await haal(werkgebied_id, regel_id)


async def ververs_drager(werkgebied: dict, regel_id: str, drager_id: str, w: DragerVerversing, actor: str,
                         resolve: Resolver) -> dict:
    """Een drager op de stand van nu (e2e-run 20 nov 2026): de markering veranderde (verlengd, andere klasse), en
    opnieuw toevoegen werd overgeslagen omdat element, rol en geval gelijk zijn. Het bewijs wordt de markering van nu,
    dus de actualiteit is weer `actueel`, en het oordeel volgt de verversing (`open`, of `akkoord` met motivering). Een
    markering die verworpen of verdwenen is, ververs je niet: 422 van `bewijzen`."""
    werkgebied_id, d = werkgebied["id"], db.regel_dragers
    async with db.get_engine().connect() as conn:
        rij = (await conn.execute(select(d).where(d.c.id == drager_id, d.c.regel_id == regel_id,
                                                  d.c.werkgebied_id == werkgebied_id, d.c.verwijderd.is_(None)))).first()
    if rij is None:
        raise HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze drager bestaat niet (meer)."})
    bewijs = (await begrip_store.bewijzen(werkgebied, [rij.element_id], resolve))[rij.element_id]
    motivering = w.motivering.strip()
    detail: dict = {"drager_id": drager_id, "element_id": rij.element_id, "beoordeling": w.beoordeling,
                    **({"motivering": motivering} if motivering else {})}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, w.verwachte_revisie, actor, "drager-ververst",
                                 detail) as (_, stand):
            nu = (await conn.execute(select(d).where(d.c.id == drager_id, d.c.verwijderd.is_(None)))).first()
            if nu is None:
                raise HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze drager bestaat niet (meer)."})
            if nu.bewijs == bewijs and nu.beoordeling == w.beoordeling:
                stand["geen_wijziging"] = True
            else:
                beoordeeld = w.beoordeling == "akkoord"
                await conn.execute(update(d).where(d.c.id == drager_id).values(
                    bewijs=bewijs, beoordeling=w.beoordeling, motivering=motivering,
                    beoordeeld_door=actor if beoordeeld else None, beoordeeld_op=db.utcnow() if beoordeeld else None))
    return await haal(werkgebied_id, regel_id)


async def verwijder_drager(werkgebied_id: str, regel_id: str, drager_id: str, verwacht: int, actor: str) -> dict:
    d = db.regel_dragers
    detail: dict = {"drager_id": drager_id}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwacht, actor, "drager-verwijderd", detail) as (_, __):
            rij = (await conn.execute(select(d).where(d.c.id == drager_id, d.c.regel_id == regel_id,
                                                      d.c.verwijderd.is_(None)))).first()
            if rij is None:
                raise HTTPException(404, {"fout": "niet_gevonden", "melding": "Deze drager bestaat niet (meer)."})
            rest = [x for x in await _huidige_dragers(conn, werkgebied_id, regel_id)
                    if x["id"] != drager_id and x["rol"] == "grondslag" and x["beoordeling"] != "afgewezen"]
            if rij.rol == "grondslag" and not rest:
                raise HTTPException(409, {"fout": "laatste_grondslag", "melding": "Dit is de laatste grondslag van de "
                                          "regel. Voeg eerst een andere toe."})
            await conn.execute(update(d).where(d.c.id == drager_id).values(verwijderd=db.utcnow()))
            detail["element_id"] = rij.element_id
    return await haal(werkgebied_id, regel_id)


async def accordeer(werkgebied_id: str, regel_id: str, verwacht: int, reden: str, actor: str) -> dict:
    reden = reden.strip()
    detail = {"reden": reden}
    p: dict = {}
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwacht, actor, "regel-geaccordeerd",
                                 detail) as (row, stand):
            # De begrippen en de markeringen van de dragers onder een leesslot: een generiek begrip en een annotatie schrijven
            # buiten het werkgebiedslot (review regelstapel 20 nov 2026, bevinding 8). Wat daarna verandert, zet de regel
            # weer op concept via de open punten (bevinding 3) of de actualiteit bij het lezen.
            await _leesslot(conn, werkgebied_id, row)
            # Dezelfde lezing als een GET, in deze transactie: ook de punten die nog aan een voorganger hangen.
            p = (await _lees(conn, werkgebied_id, [row]))[0]["accorderen"]
            if not p["mag"]:
                stand["geen_wijziging"] = True
            else:
                beleid = row.inhoud.get("brontype") == "beleid"
                stand["status"] = "geaccordeerd_als_beleidsregel" if beleid else "geaccordeerd"
                stand["waarden"] = {"geaccordeerd_door": actor, "geaccordeerd_op": db.utcnow(),
                                    "geaccordeerd_revisie": row.revisie + 1}
    if not p["mag"]:
        raise HTTPException(409, {"fout": "poort", "redenen": p["redenen"],
                                  "melding": "Nog niet te accorderen: " + " ".join(p["redenen"])})
    return await haal(werkgebied_id, regel_id)


async def _leesslot(conn, werkgebied_id: str, row) -> None:
    """`FOR SHARE` op de begrippen die de regel noemt en op de markeringen van zijn dragers (op SQLite een gewone
    lezing)."""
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
    """Een open punt dat blokkeert en aan een geaccordeerde regel komt te hangen (aanmaken, heropenen, omhangen naar de
    regel), zet die regel in dezelfde transactie terug op `concept`, met een revisieregel en een auditregel (besluit
    gebruiker 20 nov 2026 bij de review van de regelstapel, bevinding 3, optie a). Het werkgebiedslot heeft de aanroeper
    al. Geeft de id's van de regels die teruggingen."""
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


async def heropen(werkgebied_id: str, regel_id: str, verwacht: int, actor: str) -> dict:
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, regel_id, verwacht, actor, "regel-heropend", {}) as (row, stand):
            if row.status not in GEACCORDEERD:
                raise HTTPException(409, {"fout": "niet_geaccordeerd", "melding": "De regel is niet geaccordeerd."})
            stand["status"] = "concept"
    return await haal(werkgebied_id, regel_id)


async def wijs_af(werkgebied_id: str, regel_id: str, w: Afwijzing, actor: str) -> dict:
    """Een regel afwijzen bewaart hem met de reden (ADR-018 §8); hij doet niet meer mee in de keten. Met `opvolger_id`
    is hij vervangen (A2): de status wordt `vervangen` met `vervangen_door`, de opvolger draagt `opvolger_van`, en de
    open punten die hier nog hangen, tellen in de poort van de opvolger tot ze zijn omgehangen."""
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
                # De eerste voorganger blijft de `opvolger_van` van de opvolger; de rest staat in `vervangen_door`.
                if not nieuw.opvolger_van:
                    await conn.execute(update(r).where(r.c.id == opvolger).values(opvolger_van=regel_id))
            elif row.status == "afgewezen":
                stand["geen_wijziging"] = True
            else:
                stand["status"] = "afgewezen"
    return await haal(werkgebied_id, regel_id)


async def verwijder(werkgebied_id: str, regel_id: str, verwacht: int, actor: str) -> dict:
    """Echt wissen, zoals een begrip: de regel, zijn revisies en dragers. De audit blijft."""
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
        await conn.execute(delete(r).where(r.c.id == regel_id))
        await werkgebied_audit(conn, werkgebied_id, actor, "regel-verwijderd",
                               {"regel_id": regel_id, "regelbegrip_id": row.inhoud.get("regelbegrip_id", ""),
                                **({"hersteld": hersteld} if hersteld else {})})
    return {"verwijderd": regel_id, "hersteld": hersteld}


async def _herstel_voorgangers(conn, werkgebied_id: str, regel_id: str, actor: str) -> list[str]:
    """Wie de opvolger wist, zet de regels die hij verving terug op hun status van vóór de vervanging, zoals
    `begrip_store._herstel_voorgangers` bij een begrip (review regelstapel 20 nov 2026, bevinding 4). Anders bleef de
    voorganger voor altijd `vervangen` (alleen-lezen) en telden zijn open punten nergens meer."""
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
