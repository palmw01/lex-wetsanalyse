"""De bronselectie per deelvraag (spoor J): voortgang, besluiten per deelvraag en het overzicht.

Lex begeleidt de bronselectie in het gesprek, maar de applicatie onthoudt waar de analist is – hier, niet
in de gesprek-checkpointer. Zo staat de voortgang er ook na herladen, in een ander gesprek of bij een
collega.

- **Voortgang per deelvraag** (`bronselectie_voortgang`): `niet_gestart` (geen rij) → `in_behandeling` →
  `voorlopig_afgerond` (de analist sluit af, open punten mogen blijven) → `beoordeeld` (alleen door de
  poort: de vragen zijn doorlopen en er staat geen onderzoekspunt open; een onderzoekspunt is een open punt van
  `open_punt_store`, soort onderzoekspunt, aan de deelvraag of aan het werkgebied). Een werkgebied zonder deelvragen heeft één rij onder
  `ANALYSEVRAAG`. Elke rij draagt een eigen revisie (412); `openen` is navigeren en draagt er geen.
- **Wat is afgerond, staat op een scope.** `scope_stand` is de hash van analysevraag, afbakening en de
  tekst van de deelvraag, bij het afronden. Wijkt die nu af, of staat er een nieuw voorstel dat voor deze deelvraag
  zelf gevonden is (`nieuw_voorstel`: open, niet gezien bij het afronden, niet zelf genoemd), dan staat de afronding op
  `opnieuw_bekijken` en telt ze niet meer als klaar; er wordt niets gewist. Een ander dossier (context,
  praktijkvoorbeeld) heropent dus pas iets als de nieuwe zoekopdracht er iets nieuws door vindt. Een voorstel dat de
  nieuwste run niet meer vond, of dat alleen via een bron binnenkwam, heropent niets.
- **Wat er ligt, is wat de laatste zoekopdracht vond.** Een open voorstel (voorgesteld, niet gekozen) telt
  alleen als de laatste klare run het vond (`bronnen_run_store.vervallen`); een besluit blijft staan.
- **Eén bron, meer deelvragen.** Een bronselectie is één rij per werkgebied; opnemen bij een deelvraag is
  een koppeling (met een eigen rol), geen tweede selectie. Een besluit *uitgesloten* hoort bij
  één deelvraag (`bron_kandidaat_deelvragen`); het besluit op `bron_kandidaten` blijft het
  werkgebiedbrede besluit en geldt voor elke deelvraag. Bestaande uitsluitingen blijven dus wat ze waren.
- **Kiezen is het besluit.** Wie het kaartje van een deelvraag beantwoordt, kiest; wat niet aangevinkt is, heet
  daarna `niet_gekozen` (afgeleid uit de fase en `gezien`: de voorstellen die openstonden toen de fase sloot). Wat een
  latere zoekopdracht vindt of tot kernbepaling maakt, heeft de jurist niet gezien en blijft een voorstel (acceptatie
  18 nov 2026: na *Klaar* zocht Lex opnieuw, en drie nieuwe kernkandidaten stonden meteen op *niet gekozen*). Er is geen *later*. Een bepaling die er niet bij stond, noemt de analist zelf (`noem`), en de vragen
  opnieuw doorlopen maakt van *niet gekozen* weer een keuze.
- **De volgende deelvraag kiest de code** (`volgende`): na de gegeven deelvraag de eerste in de volgorde
  die niet klaar is, en anders vooraan verder. Het model kiest hier niets.
"""
from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Sequence
from typing import Any, cast

from fastapi import HTTPException
from sqlalchemy import delete, insert, select, update

from . import bronnen_run_store, db, werkgebied_deelvragen, weergavestatus, werkgebied_store
from .bronnen_run_contracts import ROL_VOLGORDE, Opnemen
from .bronselectie_contracts import ANALYSEVRAAG, Fase, KandidaatBesluit, StatusActie, Voortgang
from .werkgebied_contracts import DeelvraagStatus
from .werkgebied_store import _audit, _gewijzigd

logger = logging.getLogger(__name__)

KLAAR = (Voortgang.voorlopig_afgerond.value, Voortgang.beoordeeld.value)
#: Hoe een voorstel bij een deelvraag ervoor staat (naast `opgenomen`, dat de bronnen telt).
STANDEN_TELLING = ("voorgesteld", "niet_gekozen", "uitgesloten")

#: Wat voor bewijs een methode levert. Een tekstuele overeenkomst is geen bewijs van juridische noodzaak;
#: een verwijzing of definitie in de graaf is een aantoonbare relatie.
BEWIJS_SOORT = {"verwijzing_uit": "verwijzing", "verwijzing_in": "verwijzing", "definitie": "definitie",
                # Het opschrift van een artikel staat in de kern: een begrip dat daar geregeld is, net als een definitie.
                "opschrift": "definitie",
                "lid_verwijzing": "verwijzing", "beleidsregel": "verwijzing", "artikelleden": "structuur", "opbouw": "structuur", "overzicht": "tekst", "deelvraag": "tekst", "gelijkenis": "gelijkenis",
                "grondslag": "grondslag", "genoemd": "genoemd"}
#: De grondslag (zoekvraag a: waar de gekozen gebeurtenis haar bestaansrecht krijgt) staat vooraan: zij is het
#: vertrekpunt van de andere zoekvragen.
BEWIJS_VOLGORDE = {"grondslag": -1, "genoemd": -0.5, "verwijzing": 0, "definitie": 1, "structuur": 2, "tekst": 3, "gelijkenis": 4}


ZOEKVRAGEN = ("a", "b", "c", "d")


#: Voorvoegsel van de scope-stand sinds 18 nov 2026: alleen de tekst (analysevraag, afbakening, deelvraag), zonder de
#: kandidaat-ids. Een rij met een stand zonder dit voorvoegsel is van daarvoor (`_oude_scope`).
SCOPE_VERSIE = "v2:"


def scope_stand(werkgebied: dict, vraag: str) -> str:
    """De tekst waarop een afronding rust: analysevraag, afbakening en de deelvraag. Wat een latere zoekopdracht vindt,
    telt apart (`nieuw_voorstel`): een nieuw voorstel heropent, een voorstel dat de nieuwste run niet meer vond of dat
    alleen via een bron van een andere deelvraag binnenkwam niet. Anders zette elke werkgebiedbrede zoekronde (bij een
    volgende deelvraag) een beoordeelde deelvraag terug op *opnieuw bekijken* (Termijnen, 18 nov 2026)."""
    data = {"analysevraag": " ".join((werkgebied.get("analysevraag") or "").split()),
            "afbakening": " ".join((werkgebied.get("afbakening") or "").split()),
            "vraag": werkgebied_deelvragen.normaliseer(vraag)}
    return SCOPE_VERSIE + hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def nieuw_voorstel(kandidaat: dict) -> bool:
    """Een voorstel dat de jurist bij het afronden nog niet zag en dat voor deze deelvraag zelf gevonden is: het staat
    open (dus niet in `gezien`), het bewijs noemt deze deelvraag en de analist noemde het niet zelf (een genoemd voorstel
    blijft open tot er een besluit is, ook na afronden)."""
    return kandidaat["stand"] == "voorgesteld" and kandidaat["_direct"] and not kandidaat["_genoemd"]


def voorstel_volgorde(voorstel: dict) -> tuple:
    """De vaste volgorde van de voorstellen bij een deelvraag (`GET …/bronselectie`, `deelvragen[].kandidaten`). Een
    contract: de werkplek toont deze lijst en Lex Bench meet hem (plan Lex Bench §4.4), dus verandert hij stil, dan
    verandert de meting zonder dat Lex veranderde (testplan api V8, `tests/test_voorstel_volgorde.py`).

    1. de rol: kern, afhankelijkheid, aanverwant (`ROL_VOLGORDE`), een onbekende rol achteraan;
    2. de sterkste soort bewijs (`BEWIJS_VOLGORDE`: grondslag, genoemd, verwijzing, definitie, structuur, tekst,
       gelijkenis), zonder bewijs als tekst;
    3. meer bewijs eerst;
    4. het label, en dan de bron-IRI: zo is de volgorde bij gelijke rest altijd dezelfde.
    """
    return (ROL_VOLGORDE.get(voorstel["rol"], 9), BEWIJS_VOLGORDE.get((voorstel["bewijs_soorten"] or ["tekst"])[0], 9),
            -voorstel.get("_bewijzen", 0), voorstel["label"], voorstel["bron_iri"])


def bewijs_soorten(bewijs: list[dict]) -> list[str]:
    soorten = {BEWIJS_SOORT.get(b.get("methode", ""), "tekst") for b in bewijs}
    return sorted(soorten, key=lambda s: BEWIJS_VOLGORDE.get(s, 9))


def zoekvragen(bewijs: list[dict]) -> list[str]:
    """De zoekvragen (a–d) die dit voorstel vonden. Het bewijs zelf staat in `GET …/kandidaten`: per deelvraag herhaald
    was het overzicht het grootste antwoord van de api (760 KB in de e2e-wetsanalyse), terwijl niemand het hier las."""
    return sorted({z for x in bewijs if (z := str((x.get("detail") or {}).get("zoekvraag", ""))) in ZOEKVRAGEN})


def _actief(werkgebied: dict) -> list[dict]:
    return [d for d in werkgebied["deelvragen"] if d["status"] == DeelvraagStatus.actief.value]


def _vragen(werkgebied: dict) -> list[dict]:
    """De eenheden van de bronselectie: de actieve deelvragen, of anders de analysevraag."""
    actief = _actief(werkgebied)
    if actief:
        return [{"id": d["id"], "vraag": d["vraag"]} for d in actief]
    return [{"id": ANALYSEVRAAG, "vraag": werkgebied.get("analysevraag") or werkgebied["naam"]}]


def _toets_deelvraag(werkgebied: dict, deelvraag_id: str) -> dict:
    vragen = _vragen(werkgebied)
    for v in vragen:
        if v["id"] == deelvraag_id:
            return v
    if deelvraag_id == ANALYSEVRAAG:
        raise HTTPException(409, {"fout": "heeft_deelvragen",
                                  "melding": "Dit werkgebied heeft deelvragen; kies een deelvraag."})
    alle = {d["id"]: d for d in werkgebied["deelvragen"]}
    if deelvraag_id in alle:
        raise HTTPException(409, {"fout": "niet_actief", "melding": "Deze deelvraag is (nog) niet actief."})
    raise HTTPException(404, "Deelvraag bestaat niet.")


def _rij(row) -> dict:
    return {"status": row.status, "fase": row.fase, "revisie": row.revisie,
            "scope_stand": row.scope_stand, "gewijzigd_door": row.gewijzigd_door,
            "gewijzigd": db.aware(row.gewijzigd).isoformat(), "geopend": db.aware(row.geopend).isoformat()}


async def _lees(werkgebied: dict) -> dict:
    wid = werkgebied["id"]
    v, b, k = db.bronselectie_voortgang, db.bron_kandidaat_deelvragen, db.bron_kandidaten
    kp, s = db.werkgebied_deelvraag_koppelingen, db.werkgebied_bronselecties
    vragen = _vragen(werkgebied)
    ids = [x["id"] for x in vragen]
    async with db.get_engine().connect() as conn:
        rijen = {r.deelvraag_id: r for r in (await conn.execute(select(v).where(v.c.werkgebied_id == wid))).all()}
        besluiten = (await conn.execute(select(b).where(b.c.werkgebied_id == wid))).all()
        kandidaten = (await conn.execute(select(k).where(k.c.werkgebied_id == wid))).all()
        selecties = {r.id: r for r in (await conn.execute(select(s).where(
            s.c.werkgebied_id == wid, s.c.verwijderd.is_(None)))).all()}
        koppelingen = (await conn.execute(select(kp).where(kp.c.deelvraag_id.in_(ids), kp.c.soort == "bron"))).all()
        voorgangers = await werkgebied_deelvragen.voorgangers_in(conn, wid)
        basis = await bronnen_run_store.basis_run_id(conn, wid)
        punten = await _onderzoekspunten(conn, wid)
    voorouders = await voorouders_van((x.bron_iri, kd.bron_iri) for x in selecties.values() for kd in kandidaten)
    return {"vragen": vragen, "rijen": rijen, "besluiten": besluiten, "kandidaten": kandidaten,
            "selecties": selecties, "koppelingen": koppelingen, "voorgangers": voorgangers, "basis": basis,
            "punten": punten, "voorouders": voorouders}


async def _onderzoekspunten(conn, werkgebied_id: str) -> dict[str, list[dict]]:
    """De onderzoekspunten die nog open staan, per deelvraag: de open punten van soort onderzoekspunt die aan de
    deelvraag hangen, of aan het werkgebied (dan horen ze bij de analysevraag). Eén plek voor alle open punten
    (`open_punt_store`, lessenbundel 4); de bronselectie leest ze, en schrijft ze niet zelf."""
    t = db.open_punten
    uit: dict[str, list[dict]] = {}
    for r in (await conn.execute(select(t.c.id, t.c.status, t.c.inhoud).where(
            t.c.werkgebied_id == werkgebied_id, t.c.status == "open").order_by(t.c.aangemaakt, t.c.id))).all():
        if (r.inhoud or {}).get("soort") != "onderzoekspunt":
            continue
        for a in r.inhoud.get("hangt_aan") or []:
            sleutel = a["id"] if a.get("soort") == "deelvraag" else ANALYSEVRAAG if a.get("soort") == "werkgebied" else None
            if sleutel:
                uit.setdefault(sleutel, []).append({"id": r.id, "tekst": r.inhoud.get("vraag", ""), "status": r.status})
    return uit


def onder(iri: str, ouder: str, voorouders: dict[str, set[str]] | None = None) -> bool:
    """`iri` is `ouder` zelf, of een lid of onderdeel eronder (het pad van de IRI, zoals `werkgebied_store.omvat`).
    Een `id:`-bepaling (Leidraad, slottekst) draagt haar pad URL-gecodeerd: `…divisie1.1.2%2FTekst%2FOnderdeel._10`.

    Het pad ziet niet alles: de Leidraad draagt een citeerbare topdivisie als artikel (`…:artikel:9`, de refKey van de
    BWB) en haar onderdelen als `id:` (`…:id:…Circulaire.divisie9%2FCirculaire.divisie9.5`). Dan beslist de bronboom:
    `voorouders` (uit `voorouders_van`) noemt per IRI de knopen erboven (Termijnen e2e, 20 nov 2026)."""
    return werkgebied_store.onder_pad(iri, ouder) or ouder in (voorouders or {}).get(iri, ())


def _regeling_en_vorm(iri: str) -> tuple[str, str]:
    """(`BWBR…`, `artikel`/`id`/…) van een bronnode-IRI `urn:bwb:<bwb>:<vorm>:…`; leeg als het er geen is."""
    delen = iri.split(":")
    return (delen[2], delen[3]) if len(delen) > 3 and delen[0] == "urn" and delen[1] == "bwb" else ("", "")


def vraagt_bronboom(iri: str, ouder: str) -> bool:
    """Of alleen de bronboom kan zeggen of `iri` onder `ouder` valt: zelfde regeling, een andere IRI-vorm, en het pad
    zegt nee. Alleen dan wordt de graaf gevraagd; een artikel en zijn leden beslist het pad zelf."""
    r1, v1 = _regeling_en_vorm(iri)
    r2, v2 = _regeling_en_vorm(ouder)
    return bool(r1) and r1 == r2 and v1 != v2 and not werkgebied_store.onder_pad(iri, ouder)


async def voorouders_van(paren, lees=None) -> dict[str, set[str]]:
    """Per IRI de knopen erboven volgens de bronboom, alleen voor de paren (iri, ouder) waar het pad tekortschiet
    (`vraagt_bronboom`). Eén gecachete bronboom per regeling (`graaf.lees_bron`). Kan de graaf het niet zeggen, dan
    ontbreekt de IRI: liever een gemiste dan een verkeerde."""
    nodig: dict[str, set[str]] = {}
    for iri, ouder in paren:
        if vraagt_bronboom(iri, ouder):
            nodig.setdefault(_regeling_en_vorm(iri)[0], set()).add(iri)
    if not nodig:
        return {}
    if lees is None:
        from .graaf import lees_bron as lees
    from .annotatie_v2_store import nodes_van
    uit: dict[str, set[str]] = {}
    for bwb, iris in nodig.items():
        try:
            nodes = nodes_van(await lees({"bwb_id": bwb}))
        except Exception as exc:                                   # graaf weg of regeling onbekend: het pad beslist
            logger.info("bronselectie: bronboom niet gelezen, het pad beslist",
                        extra={"categorie": "technisch", "bwb_id": bwb, "fout": type(exc).__name__})
            continue
        for iri in iris:
            boven: set[str] = set()
            knoop = (nodes.get(iri) or {}).get("parent_iri") or ""
            while knoop and knoop in nodes and knoop not in boven:
                boven.add(knoop)
                knoop = nodes[knoop].get("parent_iri") or ""
            if boven:
                uit[iri] = boven
    return uit


def _hoort_bij(kandidaat, did: str, eigen: set[str], kern_iris: set[str]) -> bool:
    """Deterministisch: gevonden bij deze deelvraag (of een voorganger), of een afhankelijkheid van een
    bron die al bij deze deelvraag hoort."""
    for x in kandidaat.bewijs or []:
        # Elk bewijs dat bij een deelvraag hoort (gevonden bij haar, of door de analist bij haar genoemd).
        if str((x.get("detail") or {}).get("deelvraag_id", "")) in eigen:
            return True
        if x.get("vanuit") and x.get("vanuit") in kern_iris:
            return True
    return False


def _gehad(status: str, fase: str) -> dict[str, bool]:
    """Welke fasen de jurist heeft afgesloten: de kernbepalingen zodra de deelvraag voorbij `kern` is, de rest bij
    `afronden` (of een afgeronde deelvraag)."""
    return {"kern": status in KLAAR or fase != Fase.kern.value,
            "rest": status in KLAAR or fase == Fase.afronden.value}


def niet_gekozen(kandidaat_id: str, rol: str, gehad: dict[str, bool], gezien: dict | None) -> bool:
    """Of een open voorstel *niet gekozen* is: zijn fase is afgesloten en het stond open toen dat gebeurde. Een
    kernvoorstel dat bij het afsluiten van de rest openstond (een latere zoekopdracht maakte het kern), telt ook. Zonder
    `gezien` (een rij van vóór 18 nov 2026) beslist de fase alleen."""
    groep = "kern" if rol == "kern" else "rest"
    if not gehad[groep]:
        return False
    if gezien is None:
        return True
    ids = set(gezien.get("rest") or [])
    if groep == "kern":
        ids |= set(gezien.get("kern") or [])
    return kandidaat_id in ids


def gezien_bij(huidig: dict, oud: dict | None, gehad_oud: dict[str, bool], gehad_nieuw: dict[str, bool]) -> dict:
    """Wat er na een statuswissel in `gezien` hoort. Sluit een fase nu, dan de voorstellen die de jurist toen voor zich
    had: bij de kern de open kernvoorstellen, bij de rest alle open voorstellen. Gaat een fase weer open, dan vervalt
    haar lijst; een fase die gesloten blijft, houdt de hare."""
    open_ = [k for k in huidig["kandidaten"] if k["stand"] == "voorgesteld"]
    uit = dict(oud or {})
    for groep, lijst in (("kern", [k["id"] for k in open_ if k["rol"] == "kern"]), ("rest", [k["id"] for k in open_])):
        if gehad_nieuw[groep] and not gehad_oud[groep]:
            uit[groep] = sorted(lijst)
        elif not gehad_nieuw[groep]:
            uit.pop(groep, None)
    return uit


def _per_vraag(werkgebied: dict, lees: dict) -> list[dict]:
    selecties = lees["selecties"]
    gekoppeld: dict[str, dict[str, str]] = {}            # deelvraag → selectie-id → rol
    koppelrij: dict[tuple[str, str], Any] = {}           # (deelvraag, selectie-id) → koppeling (wie, reden)
    for x in lees["koppelingen"]:
        if x.doel_id in selecties:
            gekoppeld.setdefault(x.deelvraag_id, {})[x.doel_id] = x.rol or ""
            koppelrij[(x.deelvraag_id, x.doel_id)] = x
    besluit = {(x.kandidaat_id, x.deelvraag_id): x for x in lees["besluiten"]}
    return [_vraag(werkgebied, lees, nr, vraag, gekoppeld, koppelrij, besluit)
            for nr, vraag in enumerate(lees["vragen"], start=1)]


def _vraag(werkgebied: dict, lees: dict, nr: int, vraag: dict, gekoppeld: dict, koppelrij: dict, besluit: dict) -> dict:
    """Eén deelvraag in het overzicht: haar bronnen, voortgang, kandidaten met hun stand hier, en de poort."""
    selecties = lees["selecties"]
    did = vraag["id"]
    alleen = did == ANALYSEVRAAG
    hier = {sid: "" for sid in selecties} if alleen else gekoppeld.get(did, {})
    bronnen = [_bron_hier(selecties[sid], rol, koppelrij.get((did, sid))) for sid, rol in hier.items()]
    bronnen.sort(key=lambda x: (x["rol"] != "analyseren", x["label"], x["bron_iri"]))
    r = lees["rijen"].get(did)
    voortgang: dict[str, Any] = _rij(r) if r is not None else {
        "status": Voortgang.niet_gestart.value, "fase": Fase.kern.value, "revisie": 0,
        "scope_stand": "", "gewijzigd_door": None, "gewijzigd": None, "geopend": None}
    voortgang["open_punten"] = lees["punten"].get(did, [])
    # Het kaartje beantwoorden is het besluit: wat er toen niet aangevinkt werd, is niet gekozen. Dat volgt
    # uit de fase (de kernbepalingen zijn gehad zodra de deelvraag voorbij `kern` is, de rest bij `afronden`)
    # en uit wat er toen openstond (`gezien`); de vragen opnieuw doorlopen maakt er weer een keuze van.
    gehad = _gehad(voortgang["status"], voortgang["fase"])
    k = _Kandidaten(lees, did, alleen, {x["bron_iri"] for x in bronnen}, besluit, koppelrij, gehad,
                    getattr(r, "gezien", None) if r is not None else None)
    lijst = [x for x in map(k.kandidaat, lees["kandidaten"]) if x is not None]
    lijst.sort(key=voorstel_volgorde)
    stand_nu = scope_stand(werkgebied, vraag["vraag"] if not alleen else "")
    bewaard = voortgang["scope_stand"] or ""
    # Een stand van vóór SCOPE_VERSIE hashte ook de kandidaten en is niet te vergelijken: dan telt alleen een
    # nieuw voorstel (proefdata, geen migratie nodig).
    tekst_anders = bewaard.startswith(SCOPE_VERSIE) and bewaard != stand_nu
    nieuw = any(nieuw_voorstel(x) for x in lijst)
    opnieuw = voortgang["status"] in KLAAR and (tekst_anders or nieuw)
    # Waarom, zodat de werkplek het goede zegt: een veranderde tekst weegt zwaarder dan een nieuw voorstel.
    opnieuw_reden = ("tekst" if tekst_anders else "voorstel") if opnieuw else None
    for x in lijst:
        for sleutel in ("_bewijzen", "_direct", "_genoemd"):
            x.pop(sleutel)
    telling = {st: sum(1 for x in lijst if x["stand"] == st) for st in STANDEN_TELLING}
    telling["opgenomen"] = len(bronnen)
    redenen = _beoordelen_redenen(gehad, voortgang, bronnen)
    return {"id": did, "nr": nr, "vraag": vraag["vraag"], **voortgang, "opnieuw_bekijken": opnieuw,
            "opnieuw_reden": opnieuw_reden,
            "stand": weergavestatus.van_bronselectie(voortgang["status"], opnieuw_bekijken=opnieuw, opnieuw_reden=opnieuw_reden),
            "klaar": voortgang["status"] in KLAAR and not opnieuw,
            "bronnen": bronnen, "kandidaten": lijst, "telling": telling, "_scope_nu": stand_nu,
            "beoordelen": {"mag": not redenen, "redenen": redenen}}


def _bron_hier(sel, rol: str, kop) -> dict:
    return {"selectie_id": sel.id, "bron_iri": sel.bron_iri, "label": sel.label,
            "rol": rol or sel.rol, "rol_selectie": sel.rol,
            # Wie haar hier opnam en waarom (de koppeling; zonder deelvragen de selectie), en wie haar voorstelde.
            "reden": (getattr(kop, "reden", "") or "") or sel.reden or "",
            "besloten_door": getattr(kop, "gekoppeld_door", "") or sel.toegevoegd_door,
            "voorgesteld_door": sel.voorgesteld_door or ""}


def _beoordelen_redenen(gehad: dict, voortgang: dict, bronnen: list[dict]) -> list[str]:
    redenen = []
    if not gehad["rest"]:
        redenen.append("De vragen bij deze deelvraag zijn nog niet doorlopen.")
    if voortgang["open_punten"]:
        redenen.append("Er staan nog onderzoekspunten open.")
    # Dekking (skill, deelvragen en bronnen): een deelvraag zonder bron om te analyseren is nog open. Voorlopig
    # afronden kan; als beoordeeld vastleggen niet, anders zegt de status meer dan er ligt.
    if not bronnen:
        redenen.append("Er is nog geen bron opgenomen bij deze deelvraag.")
    return redenen


class _Kandidaten:
    """De kandidaten van één deelvraag met hun stand hier."""

    def __init__(self, lees: dict, did: str, alleen: bool, iris_hier: set[str], besluit: dict, koppelrij: dict,
                 gehad: dict, gezien):
        self.lees, self.did, self.alleen, self.iris_hier = lees, did, alleen, iris_hier
        self.besluit, self.koppelrij, self.gehad, self.gezien = besluit, koppelrij, gehad, gezien
        self.eigen = {did} | lees["voorgangers"].get(did, set())
        self.sel_per_iri = {r.bron_iri: r for r in lees["selecties"].values()}

    def kandidaat(self, kd) -> dict | None:
        did, besluit = self.did, self.besluit
        if not self.alleen and not ((kd.id, did) in besluit or kd.bron_iri in self.iris_hier
                                    or _hoort_bij(kd, did, self.eigen, self.iris_hier)):
            return None
        rij = besluit.get((kd.id, did))
        # Opgenomen kan het geheel zijn, of een lid of onderdeel ervan (per lid opnemen).
        vo = self.lees.get("voorouders")
        delen_hier = sorted(i for i in self.iris_hier if onder(i, kd.bron_iri, vo))
        elders = any(onder(i, kd.bron_iri, vo) for i in self.sel_per_iri) and not delen_hier
        uitkomst = self._stand(kd, rij, delen_hier)
        if uitkomst is None:
            return None
        stand, overal = uitkomst
        reden, besloten_door = self._reden_en_door(kd, rij, stand, overal, delen_hier)
        direct = (kd.id, did) in besluit or any(
            str((x.get("detail") or {}).get("deelvraag_id", "")) in self.eigen for x in kd.bewijs or [])
        return {"id": kd.id, "bron_iri": kd.bron_iri, "label": kd.label, "bwb_id": kd.bwb_id,
                "_direct": direct, "_genoemd": bronnen_run_store.genoemd(kd.bewijs),
                "rol": kd.rol, "bewijs_soorten": bewijs_soorten(kd.bewijs or []), "zoekvragen": zoekvragen(kd.bewijs or []),
                "_bewijzen": len(kd.bewijs or []),
                "stand": stand, "overal": overal, "elders_opgenomen": elders,
                "reden": reden, "besloten_door": besloten_door,
                # Een deel opgenomen in plaats van het geheel: welke leden of onderdelen (anders leeg).
                "opgenomen_delen": [{"bron_iri": i, "label": self.sel_per_iri[i].label} for i in delen_hier
                                    if i != kd.bron_iri]}

    def _stand(self, kd, rij, delen_hier: list[str]) -> tuple[str, bool] | None:
        """(stand, overal), of None als het geen voorstel meer is."""
        if delen_hier:
            return "opgenomen", False
        if kd.status == "uitgesloten":
            return "uitgesloten", True
        if rij is not None and rij.status == "uitgesloten":
            return "uitgesloten", False
        # Wat de laatste zoekopdracht niet meer vond (het dossier of de selectie veranderde), is geen voorstel meer.
        if bronnen_run_store.vervallen(kd.status, kd.run_id, self.lees["basis"], kd.bewijs):
            return None
        # Een zelf genoemd voorstel blijft open tot er een besluit is: de analist vroeg er zelf om.
        if niet_gekozen(kd.id, kd.rol, self.gehad, self.gezien) and not bronnen_run_store.genoemd(kd.bewijs):
            return "niet_gekozen", False
        return "voorgesteld", False

    def _reden_en_door(self, kd, rij, stand: str, overal: bool, delen_hier: list[str]) -> tuple[str, str | None]:
        if stand == "opgenomen":
            # Opgenomen is een koppeling van de selectie aan deze deelvraag: wie dat deed en waarom staat daar
            # (zonder deelvragen: op de selectie). Eerder stond hier altijd een lege reden en `None`.
            sel = self.sel_per_iri[kd.bron_iri if kd.bron_iri in delen_hier else delen_hier[0]]
            kop = self.koppelrij.get((self.did, sel.id))
            reden = (getattr(kop, "reden", "") or "") if kop is not None else ""
            return reden or sel.reden or "", kop.gekoppeld_door if kop is not None else sel.toegevoegd_door
        if rij is not None and stand == "uitgesloten" and not overal:
            return rij.reden, rij.besloten_door
        return (kd.reden, kd.besloten_door) if overal else ("", None)


def volgende(vragen: list[dict], na: str | None) -> str | None:
    """De eerste niet-klare deelvraag ná `na` in de volgorde; anders vooraan verder; anders geen."""
    ids = [v["id"] for v in vragen]
    start = ids.index(na) + 1 if na in ids else 0
    for v in vragen[start:] + vragen[:start]:
        if not v["klaar"] and v["id"] != na:
            return v["id"]
    return None


def _zoekdekking(run: dict | None) -> dict:
    """Wat er over het zoeken te zeggen is, los van wat de analist besloot. Een onvolledige methode
    (plafond, haperende graaf) of een mislukte run is een open punt, nooit een stil kleinere lijst."""
    if run is None:
        return {"gezocht": False, "run_id": None, "status": None, "verouderd": False, "volledig": False,
                "onvolledig": [], "reden": "", "methoden": {}, "zoekversie": ""}
    meting = run.get("meting") or {}
    onvolledig = sorted(m for m, x in meting.items() if not (x or {}).get("volledig", True))
    return {"gezocht": run["status"] == "klaar", "run_id": run["id"], "status": run["status"],
            "verouderd": bool(run.get("verouderd")), "volledig": run["status"] == "klaar" and not onvolledig,
            "onvolledig": onvolledig, "reden": run.get("reden", ""), "methoden": meting,
            "zoekversie": run.get("zoekversie", "")}


#: Wat er van een andere deelvraag overblijft in de compacte vorm (B-1): de stand, niet de lijsten.
SLANK = ("id", "nr", "vraag", "status", "stand", "fase", "revisie", "klaar", "opnieuw_bekijken", "opnieuw_reden", "telling",
         "beoordelen")


def beperk(overzicht_: dict, deelvraag_id: str | None) -> dict:
    """Het overzicht voor één deelvraag (`?vorm=deelvraag`, B-1): die deelvraag volledig, de andere alleen met hun
    stand. Een besluit gaf het hele overzicht terug, met kandidaten en bronnen van elke deelvraag (rond 15k tokens
    per keer bij vijf deelvragen); een agent of MCP-client liep daar vast op. Zonder deelvraag de actieve."""
    doel = deelvraag_id or overzicht_.get("actief")
    return {**overzicht_, "vorm": "deelvraag",
            "deelvragen": [v if v["id"] == doel else {k: v[k] for k in SLANK if k in v}
                           for v in overzicht_["deelvragen"]]}


async def kandidaat_ids(werkgebied_id: str, deelvraag_id: str) -> set[str]:
    """De kandidaten die bij één deelvraag horen, met dezelfde regel als het overzicht (`_per_vraag`); een
    onbekende deelvraag 404."""
    wg = await werkgebied_store.haal(werkgebied_id)
    vraag = next((v for v in _per_vraag(wg, await _lees(wg)) if v["id"] == deelvraag_id), None)
    if vraag is None:
        raise HTTPException(404, {"fout": "onbekende_deelvraag", "melding": "Deze deelvraag hoort niet bij het werkgebied."})
    return {k["id"] for k in vraag["kandidaten"]}


async def overzicht(werkgebied_id: str, na: str | None = None) -> dict:
    wg = await werkgebied_store.haal(werkgebied_id)
    lees = await _lees(wg)
    vragen = _per_vraag(wg, lees)
    zonder_deelvraag = []
    if vragen and vragen[0]["id"] != ANALYSEVRAAG:
        # Wat bij geen enkele deelvraag hoort, valt niet stil weg: het staat apart.
        bij = {k["id"] for v in vragen for k in v["kandidaten"]}
        zonder_deelvraag = [{"id": kd.id, "bron_iri": kd.bron_iri, "label": kd.label, "rol": kd.rol,
                             "stand": kd.status, "bewijs_soorten": bewijs_soorten(kd.bewijs or [])}
                            for kd in lees["kandidaten"] if kd.id not in bij and kd.status == "voorgesteld"
                            and not bronnen_run_store.vervallen(kd.status, kd.run_id, lees["basis"], kd.bewijs)
                            and kd.bron_iri not in {r.bron_iri for r in lees["selecties"].values()}]
    in_behandeling = [v for v in vragen if v["status"] == Voortgang.in_behandeling.value and v["geopend"]]
    actief = max(in_behandeling, key=lambda v: v["geopend"])["id"] if in_behandeling else None
    run = await bronnen_run_store.laatste(wg)
    for v in vragen:
        v.pop("_scope_nu", None)                     # intern: de stand voor `zet_status`, geen contract
    return {"werkgebied_id": wg["id"], "naam": wg["naam"], "analysevraag": wg.get("analysevraag", ""),
            "gebeurtenis": wg.get("gebeurtenis", ""), "revisie": wg["revisie"], "modus": "analysevraag" if vragen[0]["id"] == ANALYSEVRAAG else "deelvragen",
            "deelvragen": vragen, "actief": actief, "volgende": volgende(vragen, na or actief),
            "alle_klaar": all(v["klaar"] for v in vragen), "zonder_deelvraag": zonder_deelvraag,
            "zoekdekking": _zoekdekking(run)}


# --- voortgang -------------------------------------------------------------------------------

async def _slot(conn, werkgebied_id: str) -> None:
    await werkgebied_store.werkgebied_rij(conn, werkgebied_id, slot=True)


async def _start_in(conn, werkgebied_id: str, deelvraag_id: str, actor: str):
    """De rij van deze deelvraag; bestond ze niet, dan wordt ze `in_behandeling`. Onder het werkgebiedslot."""
    v = db.bronselectie_voortgang
    q = select(v).where(v.c.werkgebied_id == werkgebied_id, v.c.deelvraag_id == deelvraag_id)
    row = (await conn.execute(q.with_for_update())).first()
    if row is not None:
        return row, False
    nu = db.utcnow()
    await conn.execute(insert(v).values(werkgebied_id=werkgebied_id, deelvraag_id=deelvraag_id,
                                        status=Voortgang.in_behandeling.value, fase=Fase.kern.value,
                                        scope_stand="", revisie=1, gewijzigd_door=actor,
                                        gewijzigd=nu, geopend=nu, gezien={}))
    await _audit(conn, werkgebied_id, actor, "bronselectie-gestart", {"deelvraag": deelvraag_id})
    return (await conn.execute(q)).first(), True


async def zet_status(werkgebied_id: str, deelvraag_id: str, req: StatusActie, actor: str) -> None:
    """De stand van één deelvraag. Geeft niets terug: de router leest het overzicht ná de commit."""
    wg = await werkgebied_store.haal(werkgebied_id)
    _toets_deelvraag(wg, deelvraag_id)
    huidig = next(x for x in _per_vraag(wg, await _lees(wg)) if x["id"] == deelvraag_id)
    v = db.bronselectie_voortgang
    async with db.get_engine().begin() as conn:
        await _slot(conn, werkgebied_id)
        if req.actie == "openen":
            row, nieuw = await _start_in(conn, werkgebied_id, deelvraag_id, actor)
            if not nieuw:
                await conn.execute(update(v).where(v.c.werkgebied_id == werkgebied_id, v.c.deelvraag_id == deelvraag_id)
                                   .values(geopend=db.utcnow()))
            return
        row = (await conn.execute(select(v).where(v.c.werkgebied_id == werkgebied_id, v.c.deelvraag_id == deelvraag_id)
                                  .with_for_update())).first()
        status = row.status if row is not None else Voortgang.niet_gestart.value
        doel = {"afronden": Voortgang.voorlopig_afgerond.value, "beoordelen": Voortgang.beoordeeld.value,
                "heropenen": Voortgang.in_behandeling.value, "fase": status}[req.actie]
        stand = huidig["_scope_nu"]
        # Al waar de actie heen wil: niets te doen, ook geen revisietoets (een dubbele klik is geen conflict).
        if row is not None and status == doel and (req.actie != "fase" or row.fase == cast(Fase, req.fase).value) \
                and (req.actie not in ("afronden", "beoordelen") or row.scope_stand == stand):
            return
        if row is None:
            raise HTTPException(409, {"fout": "niet_gestart", "melding": "Begin eerst aan deze deelvraag."})
        werkgebied_store.toets_revisie(row.revisie, cast(int, req.verwachte_revisie),
                                       melding="Iemand anders werkte intussen aan deze deelvraag; laad haar opnieuw.")
        toegestaan = {"afronden": (Voortgang.in_behandeling.value, Voortgang.voorlopig_afgerond.value),
                      "beoordelen": (Voortgang.in_behandeling.value, Voortgang.voorlopig_afgerond.value,
                                     Voortgang.beoordeeld.value),
                      "heropenen": KLAAR, "fase": (Voortgang.in_behandeling.value,)}[req.actie]
        if status not in toegestaan:
            melding = {"heropenen": "Deze deelvraag is nog niet afgerond.",
                       "fase": "Heropen de deelvraag eerst.",
                       "afronden": "Deze deelvraag is al beoordeeld; heropen haar eerst."}.get(req.actie, "")
            raise HTTPException(409, {"fout": "status", "status": status, "melding": melding})
        if req.actie == "beoordelen":
            redenen = list(huidig["beoordelen"]["redenen"])
            if redenen:
                raise HTTPException(409, {"fout": "poort", "redenen": redenen,
                                          "melding": " ".join(redenen) + " Rond de deelvraag voorlopig af, of "
                                                     "doorloop eerst de vragen en los de onderzoekspunten op."})
        waarden: dict = {"status": doel, "revisie": row.revisie + 1, "gewijzigd_door": actor,
                         "gewijzigd": db.utcnow()}
        if req.actie == "fase":
            waarden["fase"] = cast(Fase, req.fase).value
        if req.actie in ("afronden", "beoordelen"):
            waarden["scope_stand"] = stand
            waarden["fase"] = Fase.afronden.value
        gezien = getattr(row, "gezien", None)
        if gezien is not None:
            waarden["gezien"] = gezien_bij(huidig, gezien, _gehad(status, row.fase),
                                           _gehad(doel, waarden.get("fase", row.fase)))
        await conn.execute(update(v).where(v.c.werkgebied_id == werkgebied_id, v.c.deelvraag_id == deelvraag_id)
                           .values(**waarden))
        await _audit(conn, werkgebied_id, actor, f"bronselectie-{req.actie}",
                     {"deelvraag": deelvraag_id, "status": doel, "revisie": row.revisie + 1,
                      **({"fase": req.fase.value} if req.fase else {})})


# --- besluiten per deelvraag -----------------------------------------------------------------

async def _opgenomen_hier(conn, werkgebied_id: str, deelvraag_id: str, kandidaat_iri: str, gekozen_iri: str | None,
                          doel: str, voorouders: dict[str, set[str]] | None = None) -> bool:
    """Of deze kandidaat (of het gekozen lid ervan) nu bij deze deelvraag is opgenomen: dezelfde regel als `kiezen` in
    `besluit`, maar gelezen binnen de transactie die het werkgebiedslot heeft."""
    s, kp = db.werkgebied_bronselecties, db.werkgebied_deelvraag_koppelingen
    hier = set((await conn.execute(select(kp.c.doel_id).where(kp.c.deelvraag_id == deelvraag_id,
                                                               kp.c.soort == "bron"))).scalars())
    sels = (await conn.execute(select(s.c.id, s.c.bron_iri).where(s.c.werkgebied_id == werkgebied_id,
                                                                  s.c.verwijderd.is_(None)))).all()
    return any(x.id in hier and onder(x.bron_iri, kandidaat_iri, voorouders) and (not gekozen_iri or x.bron_iri == doel)
               for x in sels)


async def besluit(werkgebied_id: str, deelvraag_id: str, kandidaat_id: str, req: KandidaatBesluit, bron: dict,
                  actor: str) -> None:
    """Een besluit over één kandidaat bij één deelvraag. `bron` komt uit de resolver (alleen nodig als de
    bepaling nog niet in het werkgebied staat). Start de deelvraag als dat nog niet gebeurd was."""
    wg = await werkgebied_store.haal(werkgebied_id)
    _toets_deelvraag(wg, deelvraag_id)
    b = _Besluit(werkgebied_id, deelvraag_id, kandidaat_id, req, bron, actor)
    await b.lees(wg)
    await {"opnemen": b.opnemen, "loskoppelen": b.loskoppelen, "uitsluiten": b.uitsluiten,
           "heropenen": b.heropenen}[req.besluit]()
    # Wie over een kandidaat beslist, werkt aan deze deelvraag.
    async with db.get_engine().begin() as conn:
        await _slot(conn, werkgebied_id)
        await _start_in(conn, werkgebied_id, deelvraag_id, actor)


class _Besluit:
    """Eén besluit over een kandidaat bij een deelvraag: eerst lezen wat er staat (`lees`), dan de handeling."""

    def __init__(self, werkgebied_id: str, deelvraag_id: str, kandidaat_id: str, req: KandidaatBesluit, bron: dict,
                 actor: str):
        self.werkgebied_id, self.deelvraag_id, self.kandidaat_id = werkgebied_id, deelvraag_id, kandidaat_id
        self.req, self.bron, self.actor = req, bron, actor
        self.alleen = deelvraag_id == ANALYSEVRAAG

    async def lees(self, wg: dict) -> None:
        req, werkgebied_id, deelvraag_id, kandidaat_id = self.req, self.werkgebied_id, self.deelvraag_id, self.kandidaat_id
        k, b, kp, s = db.bron_kandidaten, db.bron_kandidaat_deelvragen, db.werkgebied_deelvraag_koppelingen, \
            db.werkgebied_bronselecties
        # De bronboom vóór de verbinding: alleen nodig als een IRI-vorm het pad breekt (Leidraad: artikel 9 › 9.5).
        kandidaat_iri = await bronnen_run_store.bron_iri_van(werkgebied_id, kandidaat_id)
        gekozen = req.bron_iri or kandidaat_iri
        self.voorouders = voorouders = await voorouders_van(
            [(gekozen, kandidaat_iri)] + [p for x in wg["bronnen"] for p in ((x["bron_iri"], kandidaat_iri),
                                                                             (gekozen, x["bron_iri"]))]
        ) if kandidaat_iri else {}
        async with db.get_engine().connect() as conn:
            kd = (await conn.execute(select(k).where(k.c.werkgebied_id == werkgebied_id,
                                                     k.c.id == kandidaat_id))).first()
            if kd is None:
                raise HTTPException(404, "Kandidaat bestaat niet.")
            self.kd = kd
            # Per lid opnemen (WA TRM H1, 8 nov 2026): `bron_iri` kiest de kandidaat zelf of een lid of onderdeel eronder.
            self.doel = doel = req.bron_iri or kd.bron_iri
            if not onder(doel, kd.bron_iri, voorouders):
                raise HTTPException(422, {"fout": "niet_onder_kandidaat",
                                          "melding": "Kies de bepaling zelf, of een lid of onderdeel ervan."})
            sels = (await conn.execute(select(s).where(s.c.werkgebied_id == werkgebied_id,
                                                       s.c.verwijderd.is_(None)))).all()
            hier_ids = set() if self.alleen else set((await conn.execute(select(kp.c.doel_id).where(
                kp.c.deelvraag_id == deelvraag_id, kp.c.soort == "bron"))).scalars())
            self.hier = [x for x in sels if self.alleen or x.id in hier_ids]
            self._kies(sels)
            self.koppeling = None if self.alleen or not self.sid or self.sid not in hier_ids else (await conn.execute(
                select(kp).where(kp.c.deelvraag_id == deelvraag_id, kp.c.soort == "bron", kp.c.doel_id == self.sid))).first()
            self.rij = (await conn.execute(select(b).where(b.c.werkgebied_id == werkgebied_id,
                                                           b.c.kandidaat_id == kandidaat_id,
                                                           b.c.deelvraag_id == deelvraag_id))).first()
        self.detail = {"deelvraag": deelvraag_id, "kandidaat": kandidaat_id, "bron_iri": doel}

    def _kies(self, sels: Sequence) -> None:
        """De selectie(s) waar het besluit over gaat: bij opnemen die van het doel, anders wat van deze kandidaat hier
        staat (het geheel, of de leden ervan)."""
        if self.req.besluit == "opnemen":
            self.sid = next((x.id for x in sels if x.bron_iri == self.doel), None)
            self.kiezen = [self.sid] if self.sid else []
            return
        self.kiezen = [x.id for x in self.hier if onder(x.bron_iri, self.kd.bron_iri, self.voorouders)
                       and (not self.req.bron_iri or x.bron_iri == self.doel)]
        self.sid = self.kiezen[0] if self.kiezen else None

    async def wis_besluit(self, conn) -> None:
        b = db.bron_kandidaat_deelvragen
        await conn.execute(delete(b).where(b.c.werkgebied_id == self.werkgebied_id, b.c.kandidaat_id == self.kandidaat_id,
                                           b.c.deelvraag_id == self.deelvraag_id))

    async def opnemen(self) -> None:
        req, doel = self.req, self.doel
        if self.kd.status == "uitgesloten":
            raise HTTPException(409, {"fout": "status", "status": "uitgesloten",
                                      "melding": "Deze bepaling is voor het hele werkgebied uitgesloten; heropen haar eerst."})
        ruimer = next((x for x in self.hier if x.bereik == "onderliggend" and doel != x.bron_iri
                       and onder(doel, x.bron_iri, self.voorouders)), None)
        if ruimer is not None:
            # Een lid onder een artikel dat hier al staat: dubbelop, en twee rollen voor één tekst.
            raise HTTPException(409, {"fout": "valt_onder", "selectie_id": ruimer.id,
                                      "melding": f"Dit valt al onder {ruimer.label or ruimer.bron_iri}, dat bij deze "
                                                 "deelvraag is opgenomen."})
        if self.sid is None:
            # Nog niet in het werkgebied: opnemen zoals altijd, gekoppeld aan alleen deze deelvraag.
            await bronnen_run_store.opnemen(
                self.werkgebied_id, self.kandidaat_id,
                Opnemen(verwachte_revisie=cast(int, req.verwachte_revisie), rol=req.rol, reden=req.reden), self.bron, self.actor,
                deelvraag_ids=[] if self.alleen else [self.deelvraag_id], koppel_rol=req.rol or "",
                binnen=self.wis_besluit, bron_iri=doel)
        elif not self.alleen:
            await _koppel(self.werkgebied_id, self.deelvraag_id, self.sid, req.rol or "", cast(int, req.verwachte_revisie),
                          self.actor, self.detail, self.koppeling, binnen=self.wis_besluit, reden=req.reden.strip())

    async def loskoppelen(self) -> None:
        if self.alleen:
            raise HTTPException(422, {"fout": "geen_deelvraag",
                                      "melding": "Zonder deelvragen haal je een bron weg op de tab Bronnen."})
        if not self.kiezen:
            return
        kp = db.werkgebied_deelvraag_koppelingen
        async with _gewijzigd(self.werkgebied_id, cast(int, self.req.verwachte_revisie), self.actor, "bronselectie-losgekoppeld",
                              self.detail) as (conn, _):
            await conn.execute(delete(kp).where(kp.c.deelvraag_id == self.deelvraag_id, kp.c.soort == "bron",
                                                kp.c.doel_id.in_(self.kiezen)))

    async def uitsluiten(self) -> None:
        if self.kiezen:
            raise HTTPException(409, {"fout": "status", "status": "opgenomen",
                                      "melding": "Deze bepaling is bij deze deelvraag opgenomen; koppel haar eerst los."})
        req, kd = self.req, self.kd
        naar = "uitgesloten"
        reden = req.reden.strip()
        async with db.get_engine().begin() as conn:
            await _slot(conn, self.werkgebied_id)
            # Opnieuw onder het slot: de toets hierboven las buiten het slot, en een gelijktijdig `opnemen` kon intussen
            # winnen. Zonder deze toets was de kandidaat daarna opgenomen én uitgesloten (testplan api V4).
            if not self.alleen and await _opgenomen_hier(conn, self.werkgebied_id, self.deelvraag_id, kd.bron_iri,
                                                         req.bron_iri, self.doel, self.voorouders):
                raise HTTPException(409, {"fout": "status", "status": "opgenomen",
                                          "melding": "Deze bepaling is bij deze deelvraag net opgenomen; koppel haar eerst los."})
            detail = {**self.detail, **({"reden": reden} if reden else {})}
            if self.alleen or (req.overal and naar == "uitgesloten"):
                if kd.status != naar or kd.reden != reden:
                    k, nu = db.bron_kandidaten, db.utcnow()
                    await conn.execute(update(k).where(k.c.werkgebied_id == self.werkgebied_id, k.c.id == self.kandidaat_id)
                                       .values(status=naar, reden=reden, besloten_door=self.actor, besloten_op=nu,
                                               gewijzigd=nu))
                    await _audit(conn, self.werkgebied_id, self.actor, f"kandidaat-{naar}", detail)
            elif self.rij is None or self.rij.status != naar or self.rij.reden != reden:
                await self.wis_besluit(conn)
                await conn.execute(insert(db.bron_kandidaat_deelvragen).values(
                    werkgebied_id=self.werkgebied_id, kandidaat_id=self.kandidaat_id, deelvraag_id=self.deelvraag_id,
                    status=naar, reden=reden, besloten_door=self.actor, besloten_op=db.utcnow()))
                await _audit(conn, self.werkgebied_id, self.actor, f"bronselectie-{naar}", detail)

    async def heropenen(self) -> None:
        async with db.get_engine().begin() as conn:
            await _slot(conn, self.werkgebied_id)
            if self.rij is not None:
                await self.wis_besluit(conn)
                await _audit(conn, self.werkgebied_id, self.actor, "bronselectie-heropend", self.detail)
            if (self.alleen or self.req.overal) and self.kd.status == "uitgesloten":
                k = db.bron_kandidaten
                await conn.execute(update(k).where(k.c.werkgebied_id == self.werkgebied_id, k.c.id == self.kandidaat_id)
                                   .values(status="voorgesteld", reden="", besloten_door=None, besloten_op=None,
                                           gewijzigd=db.utcnow()))
                await _audit(conn, self.werkgebied_id, self.actor, "kandidaat-voorgesteld", self.detail)


async def _koppel(werkgebied_id: str, deelvraag_id: str, sid: str, rol: str, verwacht: int, actor: str,
                  detail: dict, koppeling, binnen=None, reden: str = "") -> None:
    """Een bronselectie die al in het werkgebied staat aan deze deelvraag koppelen, met haar rol en reden hier.
    Dezelfde koppeling met dezelfde rol (en geen nieuwe reden) nog eens: niets, ook geen revisie."""
    if koppeling is not None and (not rol or (koppeling.rol or "") == rol) and (not reden or koppeling.reden == reden):
        return
    rol = rol or (koppeling.rol if koppeling is not None else "") or ""
    kp = db.werkgebied_deelvraag_koppelingen
    async with _gewijzigd(werkgebied_id, verwacht, actor, "bronselectie-opgenomen",
                          {**detail, "rol": rol, **({"reden": reden} if reden else {})}) as (conn, _):
        await conn.execute(delete(kp).where(kp.c.deelvraag_id == deelvraag_id, kp.c.soort == "bron", kp.c.doel_id == sid))
        await conn.execute(insert(kp).values(deelvraag_id=deelvraag_id, soort="bron", doel_id=sid, rol=rol,
                                             reden=reden, gekoppeld_door=actor, gekoppeld=db.utcnow()))
        if binnen is not None:
            await binnen(conn)


async def noem(werkgebied_id: str, deelvraag_id: str, req, bron: dict, actor: str) -> None:
    """Een bepaling die de analist zelf noemt, als **voorstel** bij één deelvraag: in het paneel naast de voorstellen
    van Lex, met de wettekst en *Opnemen* / *Uitsluiten* (4 nov 2026: het paneel beslist, ook hierover). Het bewijs is
    `genoemd`, met de deelvraag en de tekst zoals de analist hem typte; zo'n voorstel vervalt niet bij een nieuwe
    zoekopdracht. Idempotent: dezelfde bepaling bij dezelfde deelvraag nog eens verandert niets. Een uitsluiting bij
    deze deelvraag vervalt (de analist vraagt er opnieuw om); al opgenomen of werkgebiedbreed uitgesloten: 409.
    De deelvraag is daarna in behandeling. `bron` komt uit de resolver."""
    wg = await werkgebied_store.haal(werkgebied_id)
    _toets_deelvraag(wg, deelvraag_id)
    k, b = db.bron_kandidaten, db.bron_kandidaat_deelvragen
    iri, kid = bron["bron_iri"], bronnen_run_store.kandidaat_id(bron["bron_iri"])
    bewijs = {"methode": "genoemd", "vanuit": "", "detail": {"deelvraag_id": deelvraag_id, "tekst": req.tekst.strip(),
                                                             "door": actor}}
    async with db.get_engine().begin() as conn:
        await _slot(conn, werkgebied_id)
        s, kp = db.werkgebied_bronselecties, db.werkgebied_deelvraag_koppelingen
        sid = (await conn.execute(select(s.c.id).where(s.c.werkgebied_id == werkgebied_id, s.c.bron_iri == iri,
                                                       s.c.verwijderd.is_(None)))).scalar()
        hier = sid is not None and (deelvraag_id == ANALYSEVRAAG or (await conn.execute(select(kp.c.doel_id).where(
            kp.c.deelvraag_id == deelvraag_id, kp.c.soort == "bron", kp.c.doel_id == sid))).first() is not None)
        if hier:
            raise HTTPException(409, {"fout": "status", "status": "opgenomen",
                                      "melding": "Deze bepaling is bij deze deelvraag al opgenomen."})
        oud = (await conn.execute(select(k).where(k.c.werkgebied_id == werkgebied_id, k.c.id == kid))).first()
        if oud is not None and oud.status == "uitgesloten":
            raise HTTPException(409, {"fout": "status", "status": "uitgesloten",
                                      "melding": "Deze bepaling is voor het hele werkgebied uitgesloten; heropen haar eerst."})
        nu = db.utcnow()
        if oud is None:
            await conn.execute(insert(k).values(werkgebied_id=werkgebied_id, id=kid, bron_iri=iri, label=bron.get("label") or "",
                                                bwb_id=bron.get("bwb_id") or "", rol=req.rol, bewijs=[bewijs], run_id="",
                                                status="voorgesteld", reden="", voorgesteld=nu, gewijzigd=nu))
        else:
            eerder = [x for x in oud.bewijs or [] if not (x.get("methode") == "genoemd" and
                                                          (x.get("detail") or {}).get("deelvraag_id") == deelvraag_id)]
            rol = req.rol if ROL_VOLGORDE.get(req.rol, 9) < ROL_VOLGORDE.get(oud.rol, 9) else oud.rol
            await conn.execute(update(k).where(k.c.werkgebied_id == werkgebied_id, k.c.id == kid)
                               .values(bewijs=[*eerder, bewijs], rol=rol, gewijzigd=nu))
        await conn.execute(delete(b).where(b.c.werkgebied_id == werkgebied_id, b.c.kandidaat_id == kid,
                                           b.c.deelvraag_id == deelvraag_id))
        await _audit(conn, werkgebied_id, actor, "kandidaat-genoemd", {"deelvraag": deelvraag_id, "bron_iri": iri,
                                                                       "rol": req.rol})
        await _start_in(conn, werkgebied_id, deelvraag_id, actor)


async def erf_in(conn, werkgebied_id: str, oud_id: str, nieuw_id: str) -> None:
    """Een verbetering van een deelvraag overgenomen: de opvolger erft de voortgang en de besluiten. De
    `scope_stand` blijft die van de oude tekst, dus een afronding staat daarna op *opnieuw bekijken*."""
    v, b = db.bronselectie_voortgang, db.bron_kandidaat_deelvragen
    oud = (await conn.execute(select(v).where(v.c.werkgebied_id == werkgebied_id, v.c.deelvraag_id == oud_id))).first()
    al = (await conn.execute(select(v.c.deelvraag_id).where(v.c.werkgebied_id == werkgebied_id,
                                                            v.c.deelvraag_id == nieuw_id))).first()
    if oud is not None and al is None:
        await conn.execute(insert(v).values({**oud._asdict(), "deelvraag_id": nieuw_id}))
    bestaand = set((await conn.execute(select(b.c.kandidaat_id).where(
        b.c.werkgebied_id == werkgebied_id, b.c.deelvraag_id == nieuw_id))).scalars())
    for r in (await conn.execute(select(b).where(b.c.werkgebied_id == werkgebied_id, b.c.deelvraag_id == oud_id))).all():
        if r.kandidaat_id not in bestaand:
            await conn.execute(insert(b).values({**r._asdict(), "deelvraag_id": nieuw_id}))
