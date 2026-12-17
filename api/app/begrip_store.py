"""Begrippen: opslag, koppelingen, actualiteit, de accorderingspoort en de export (spoor D, levering 2).

Een begrip hoort bij één werkgebied, met een impliciet begrippenkader (`urn:wa:kader:<werkgebied>`), of is generiek
(ADR-006): `werkgebied_id` is dan leeg, het staat in `urn:wa:kader:generiek` en werkgebieden gebruiken het zonder kopie
(`werkgebied_begrippen`). De inhoud staat op één plek; de passages horen bij het werkgebied dat ze koppelde.

- **Eén schrijfpad** (`_gewijzigd`): eerst een rij-lock op het werkgebied, dan op het begrip – altijd
  in die volgorde, zodat er geen deadlock kan ontstaan. Het werkgebiedslot dekt ook de regel "één
  primaire duiding per element per werkgebied" bij gelijktijdige verzoeken. `verwachte_revisie` →
  412; daarna revisie +1, een volledige kopie in `begrip_revisies` en een regel in `werkgebied_audit`.
  De revisie van het werkgebied zelf blijft staan: die gaat over de scope.
- **Een geaccordeerd begrip dat verandert, is weer een concept.** Alleen accorderen zet de status
  op `geaccordeerd`; elke andere mutatie zet hem terug.
- **Een koppeling draagt haar bewijsstand.** Annotatie-elementen worden hard verwijderd; een
  koppeling cascadeert daar niet in mee, maar wordt bij het lezen `verdwenen`. De actualiteit komt
  uit Postgres, zonder graaf: `actueel`, `gewijzigd` (tekst, klasse of ankers anders, of het element
  verouderd of door een nieuwe ronde van Lex vervangen), `verworpen` of `verdwenen`.
- **Geen begrip zonder annotatie** (harde regel, 19 nov 2026): een begrip ontstaat alleen uit gemarkeerde passages
  (`maak`: 422 `geen_passage`), en de laatste passage gaat er niet af (`toets_passage`: 409 `laatste_passage`). De
  uitzonderingen staan in `api/CLAUDE.md` §*Begrippen*.
- **De poort** (`poort`) rekent de server; de werkplek toont dezelfde zinnen.
- **Een generiek begrip** wijzig je alleen met `werkgebied_id=None` (`/v1/begrippen/{id}`), niet vanuit een werkgebied
  (409 `generiek`), zodat niemand ongemerkt andere analyses wijzigt. Een passage in een werkgebied heropent het niet:
  anders zet één analyse het begrip voor iedereen terug.
"""
from __future__ import annotations

import csv
import io
import json
import re
import uuid
from collections.abc import Iterable
from contextlib import asynccontextmanager
from typing import Any, Awaitable, Callable

from bronmodel.begrip import eigen_toelichting  # de vindplaatsregel telt niet als toelichting (S6), ook voor graph-qa
from fastapi import HTTPException
from sqlalchemy import and_, delete, func, insert, or_, select, tuple_, update

from . import annotatie_v2_store as annotaties, db, weergavestatus
from .annotatie_export import cel
from .annotatie_v2_contracts import BEOORDEELD, is_vervangen
from .jas_relaties import als_klassen
from .begrip_contracts import (
    BegripInhoud, BegripInvoer, BegripWijziging, KoppelBeoordelingen, KoppelInvoer, KoppelWijziging, Validatie,
)
from .werkgebied_inventaris import inventaris
from .werkgebied_store import _audit as werkgebied_audit, niet_gevonden, toets_revisie, werkgebied_rij

Resolver = Callable[[dict], Awaitable[dict]]

DRAGEND = {"duiding", "definitie", "afgeleid"}
#: De rollen die zeggen wát het begrip is: een passage die het aanduidt, of de afleidingsregel die het afleidt.
AANDUIDEND = {"duiding", "afgeleid"}
#: Een koppeling waarmee een element een plek heeft in 3a (P28): het draagt het begrip, of is er een waarde van.
LANDEND = DRAGEND | {"waarde"}
AFLEIDINGSREGEL = "Afleidingsregel"


GENERIEK = "generiek"


def kader_iri(werkgebied_id: str | None) -> str:
    return f"urn:wa:kader:{werkgebied_id or GENERIEK}"


def met_passage(werkgebied_id: str):
    """De koppelingen die een begrip in dit werkgebied aan een passage hangen: niet verwijderd en niet afgewezen. Eén
    voorwaarde voor de herleiding (de keten van een begrip naar zijn bronnode) en de scenariocontrole (een begrip in een
    stap telt als bron); zo spreken toets en herleiding elkaar niet tegen."""
    k = db.begrip_koppelingen
    return and_(k.c.werkgebied_id == werkgebied_id, k.c.verwijderd.is_(None), k.c.beoordeling != "afgewezen")


def in_werkgebied(werkgebied_id: str):
    """De begrippen in beeld bij een werkgebied: zijn eigen, en de generieke die het gebruikt."""
    b, g = db.begrippen, db.werkgebied_begrippen
    return or_(b.c.werkgebied_id == werkgebied_id,
               b.c.id.in_(select(g.c.begrip_id).where(g.c.werkgebied_id == werkgebied_id, g.c.verwijderd.is_(None))))


async def volledig_begrip_id(werkgebied_id: str, begrip_id: str) -> str:
    """Het id zelf, of het enige begrip in beeld bij dit werkgebied waarvan het id met dit voorvoegsel begint – dezelfde
    regel als bij elementen (`annotatie_v2_store.volledig_element_id`; Termijnen e2e, 20 nov 2026: een agent noemde
    begrippen met hun eerste 8 tekens). Minstens `MIN_VOORVOEGSEL` tekens uit een id (hex en streepjes); twee of meer:
    409 met de kandidaten, nooit een gok. Geen treffer: het gewone 404 van `haal`."""
    from .annotatie_v2_store import MIN_VOORVOEGSEL

    b = db.begrippen
    if len(begrip_id) < MIN_VOORVOEGSEL or not re.fullmatch(r"[0-9a-fA-F-]+", begrip_id):
        return begrip_id
    async with db.get_engine().connect() as conn:
        ids = list((await conn.execute(select(b.c.id).where(in_werkgebied(werkgebied_id),
                                                            b.c.id.startswith(begrip_id, autoescape=True))
                                       .order_by(b.c.id).limit(11))).scalars())
    if begrip_id in ids or len(ids) == 0:
        return begrip_id
    if len(ids) > 1:
        raise HTTPException(409, {"fout": "voorvoegsel_niet_uniek", "kandidaten": ids[:10],
                                  "melding": f"Meer begrippen beginnen met {begrip_id}; geef meer tekens."})
    return ids[0]


def begrip_iri(begrip_id: str) -> str:
    return f"urn:wa:begrip:{begrip_id}"


def element_hash(el: dict) -> str:
    """Wat een passage inhoudelijk is: tekst, klasse, subtype en ankers. Een oordeel van een jurist
    (de lifecycle) hoort er niet bij – een akkoord maakt een passage niet "gewijzigd"."""
    ankers = [{k: a.get(k) for k in ("bron_iri", "start", "eind", "tekst", "bron_hash")} for a in el.get("ankers", [])]
    return annotaties.digest({"tekst": el.get("tekst", ""), "klasse": el.get("klasse", ""),
                              "jas_subtype": el.get("jas_subtype", ""), "ankers": ankers})


# --- lezen ------------------------------------------------------------------------------------

def bevestigde_stand(bewijs: dict, bevestigingen: list[dict] | None) -> dict:
    """Het bewijs zoals de analist het voor het laatst bevestigde: wat een lezer en de export moeten zien. Een
    bevestiging legt een nieuwe tekst vast; zonder deze stap toonde `wa:passage` de tekst van vóór de wijziging (N2).
    De rij verandert niet: de stand bij het koppelen blijft `bewijs_bij_koppelen`."""
    if not bevestigingen:
        return bewijs
    laatste = bevestigingen[-1]
    return {**bewijs, **{k: laatste[k] for k in ("element_hash", "ankers", "tekst", "klasse") if laatste.get(k)}}


def _koppeling(row) -> dict:
    return {"id": row.id, "begrip_id": row.begrip_id, "werkgebied_id": row.werkgebied_id, "element_id": row.element_id,
            "rol": row.rol, "motivatie": row.motivatie, "bewijs": bevestigde_stand(row.bewijs, row.bevestigingen),
            "bewijs_bij_koppelen": row.bewijs, "beoordeling": row.beoordeling,
            "beoordeeld_door": row.beoordeeld_door,
            "beoordeeld_op": db.aware(row.beoordeeld_op).isoformat() if row.beoordeeld_op else None,
            "toegevoegd_door": row.toegevoegd_door, "toegevoegd": db.aware(row.toegevoegd).isoformat(),
            "bevestigingen": row.bevestigingen or []}


def referentie_hash(k: dict) -> str:
    """De stand waartegen de actualiteit rekent: de nieuwste bevestiging (fase F1), anders het bewijs
    van het koppelen. Het bewijs zelf verandert nooit."""
    bev = k.get("bevestigingen") or []
    return bev[-1]["element_hash"] if bev else k["bewijs"].get("element_hash", "")


def actualiteit(k: dict, huidig: dict | None) -> dict:
    """De stand van de passage nu, naast de bewaarde bewijsstand."""
    if huidig is None:
        stand = "verdwenen"
    elif huidig.get("lifecycle") == "rejected":
        stand = "verworpen"
    elif huidig.get("verouderd") or is_vervangen(huidig) or element_hash(huidig) != referentie_hash(k):
        stand = "gewijzigd"
    else:
        stand = "actueel"
    lifecycle = (huidig or {}).get("lifecycle")
    return {**k, "actualiteit": stand, "lifecycle_nu": lifecycle,
            "annotatie_beoordeeld": lifecycle in BEOORDEELD}


def _meervoud(n: int, een: str, meer: str) -> str:
    return een if n == 1 else meer.format(n=n)


async def _herbeoordelen_buiten_passages(conn, werkgebied_id: str, begrip_id: str | None = None) -> dict[str, list[str]]:
    """Wat een geaccordeerd begrip naast zijn passages laat herbeoordelen, uit Postgres alleen: een vastgelegde relatie
    waarvan de andere kant veranderde (F2), en een gebruikt generiek begrip dat veranderde (ADR-006). Zo telt de status
    van de api wat de herbeoordeling noemt, en zeggen kop, chips, kaartje en begrippagina hetzelfde (review 17 dec
    2026). De bronsignalen uit de graaf blijven bij de herbeoordeling: die zijn te duur voor de lijst."""
    from . import begrip_relatie_store as relaties  # de relaties importeren deze module
    uit: dict[str, list[str]] = {}
    door = relaties.doorwerking(await relaties._rijen(conn, werkgebied_id), await relaties._begrippen(conn, werkgebied_id))
    for bid, ds in door.items():
        if begrip_id is None or bid == begrip_id:
            uit.setdefault(bid, []).append(_meervoud(len(ds), "Herbeoordelen: 1 relatie vraagt aandacht.",
                                                     "Herbeoordelen: {n} relaties vragen aandacht."))
    for g in await generiek_veranderd(conn, werkgebied_id, begrip_id):
        uit.setdefault(g["begrip_id"], []).append(
            f"Herbeoordelen: vervangen door {g['opvolger']['naam']}." if g["opvolger"]
            else "Herbeoordelen: het generieke begrip veranderde.")
    return uit


def _met_herbeoordelen(begrip: dict, redenen: list[str]) -> dict:
    """Voegt de redenen toe aan de aandachtspunten van een geaccordeerd begrip en rekent de stand opnieuw."""
    if not redenen or begrip["status"] != "geaccordeerd":
        return begrip
    begrip["aandachtspunten"] = [*begrip["aandachtspunten"], *redenen]
    begrip["stand"] = weergavestatus.begrip_kaart(begrip)
    return begrip




def poort(inhoud: dict, koppelingen: list[dict]) -> dict:
    """Mag dit begrip geaccordeerd worden, en zo nee, waarom niet. `koppelingen` met actualiteit."""
    redenen = []
    if not inhoud.get("definitie", "").strip():
        redenen.append("Er is nog geen definitie.")
    if not eigen_toelichting(inhoud.get("context", "")):
        redenen.append("De toelichting ontbreekt.")
    if not inhoud.get("voorbeelden"):
        # Besluit gebruiker 15 dec 2026: een voorbeeld toetst de afbakening van de definitie, dus zonder is een
        # begrip niet af (vervangt B4, waar het alleen een signaal was).
        redenen.append("Er is nog geen voorbeeld.")
    dragend = [k for k in koppelingen if k["rol"] in DRAGEND and k["beoordeling"] != "afgewezen"]
    if not any(k["rol"] in AANDUIDEND for k in dragend):
        redenen.append("Er is nog geen passage die dit begrip aanduidt, en geen afleidingsregel die het afleidt.")
    open_ = sum(k["beoordeling"] == "open" for k in dragend)
    if open_:
        redenen.append(_meervoud(open_, "1 dragende koppeling is nog niet beoordeeld.",
                                 "{n} dragende koppelingen zijn nog niet beoordeeld."))
    niet_actueel = sum(k["actualiteit"] != "actueel" for k in dragend)
    if niet_actueel:
        redenen.append(_meervoud(niet_actueel, "1 dragende passage is gewijzigd, verworpen of verdwenen.",
                                 "{n} dragende passages zijn gewijzigd, verworpen of verdwenen."))
    onbeoordeeld = sum(k["actualiteit"] == "actueel" and not k["annotatie_beoordeeld"] for k in dragend)
    if onbeoordeeld:
        redenen.append(_meervoud(onbeoordeeld, "1 dragende annotatie is nog niet door een jurist beoordeeld.",
                                 "{n} dragende annotaties zijn nog niet door een jurist beoordeeld."))
    return {"mag": not redenen, "redenen": redenen}


async def _huidige_elementen(conn, ids: set[str]) -> dict[str, dict]:
    if not ids:
        return {}
    # Compact: wie de stand van een passage vraagt, leest tekst, klasse, ankers en status, nooit het spoor.
    e = db.annotatie_v2_elementen
    rows = (await conn.execute(select(annotaties.compacte_inhoud(conn)).where(e.c.id.in_(sorted(ids))))).scalars().all()
    return {v["id"]: annotaties.compact_element(v) for v in rows}


async def _koppelingen_van(conn, werkgebied_id: str | None, begrip_id: str | None = None) -> list[dict]:
    """De koppelingen van een werkgebied; met `None` die van alle werkgebieden (een generiek begrip)."""
    k = db.begrip_koppelingen
    q = select(k).where(k.c.verwijderd.is_(None))
    if werkgebied_id is not None:
        q = q.where(k.c.werkgebied_id == werkgebied_id)
    if begrip_id:
        q = q.where(k.c.begrip_id == begrip_id)
    rows = [_koppeling(r) for r in (await conn.execute(q.order_by(k.c.toegevoegd, k.c.id))).all()]
    # Wat een koppeling verving (herkoppelen, fase F1): de oude bewijsstand blijft zo bij de nieuwe te lezen.
    vervangen = {r.vervangen_door: r for r in (await conn.execute(select(k).where(
        k.c.vervangen_door.in_([r["id"] for r in rows])))).all()} if rows else {}
    for r in rows:
        if (oud := vervangen.get(r["id"])) is not None:
            r["vervangt"] = {"koppeling_id": oud.id, "element_id": oud.element_id, "bewijs": oud.bewijs,
                             "vervangen_op": db.aware(oud.verwijderd).isoformat() if oud.verwijderd else None}
    huidig = await _huidige_elementen(conn, {r["element_id"] for r in rows})
    # Een passage die verdween omdat haar annotatie werd verwijderd, zegt dat (`bron_verwijderd`), met de prullenbak.
    from .annotatie_prullenbak import met_bron_verwijderd
    koppelingen = [actualiteit(r, huidig.get(r["element_id"])) for r in rows]
    await met_bron_verwijderd(conn, koppelingen)
    return koppelingen


def _context_open(koppelingen: list[dict]) -> list[str]:
    """Een signaal, geen poort: contextkoppelingen die nog niemand beoordeelde. Ze dragen het begrip niet, dus het
    accorderen gaat door, maar de analist ziet dat ze er liggen (Termijnen e2e, 20 nov 2026: een begrip werd
    geaccordeerd met drie open contextkoppelingen, zonder dat iets het noemde)."""
    n = sum(k["rol"] == "context" and k["beoordeling"] == "open" for k in koppelingen)
    return [_meervoud(n, "1 contextkoppeling is nog niet beoordeeld (dat houdt het accorderen niet tegen).",
                      "{n} contextkoppelingen zijn nog niet beoordeeld (dat houdt het accorderen niet tegen).")] if n else []


def _aandacht(status: str, p: dict, koppelingen: list[dict]) -> list[str]:
    """Wat de lijst bij een begrip noemt. Bij een geaccordeerd begrip: alleen wat sindsdien veranderde, en of er nog
    contextkoppelingen open staan."""
    return [*_aandacht_poort(status, p, koppelingen), *_context_open(koppelingen)]


def _aandacht_poort(status: str, p: dict, koppelingen: list[dict]) -> list[str]:
    if status == "geaccordeerd":
        dragend = [k for k in koppelingen if k["rol"] in DRAGEND and k["beoordeling"] != "afgewezen"]
        weg = [k for k in dragend if k["actualiteit"] != "actueel"]
        uit = [_meervoud(len(weg), "Herbeoordelen: 1 dragende passage veranderde na het accorderen.",
                         "Herbeoordelen: {n} dragende passages veranderden na het accorderen.")] if weg else []
        if not any(k["rol"] in AANDUIDEND for k in dragend):
            # Een afgewezen koppeling laat het begrip geaccordeerd (besluit 20 nov 2026), maar zonder aanduidende
            # passage rust het nergens meer op.
            uit.append("Geen grondslag meer: geen passage duidt dit begrip nog aan, en geen afleidingsregel leidt het af.")
        # Na herkoppelen (fase F1) kan een dragende passage op een nog niet beoordeelde annotatie rusten.
        open_ = sum(k["actualiteit"] == "actueel" and not k["annotatie_beoordeeld"] for k in dragend)
        if open_:
            uit.append(_meervoud(open_, "1 dragende annotatie is nog niet door een jurist beoordeeld.",
                                 "{n} dragende annotaties zijn nog niet door een jurist beoordeeld."))
        return uit
    return p["redenen"]


#: Een waarde in een definitie: een getal, een bedrag of een percentage (L-3a-2; M04 H2 *Parameter*).
_WAARDE = re.compile(r"\d|€|%|\bprocent\b", re.IGNORECASE)
_PARAMETER = "Parameter en parameterwaarde"


#: De naamregels van de methode die zich mechanisch laten zien (M02 §3.5.2a; plan lessen Termijnen §10, B2).
_LIDWOORD_VOORAAN = re.compile(r"^(?:de|het|een|van|voor|in|op|bij|met|aan|door|uit|over|naar|om|tot)\s", re.IGNORECASE)
#: Een Romeins cijfer als los woord in hoofdletters (II, IV, XII); één letter (I, V, X) telt niet: dat is vaak een
#: afkorting of een letter uit een opsomming.
_ROMEINS = re.compile(r"\b(?=[IVXLC]{2,}\b)C{0,3}(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\b")
_ONTKENNING = re.compile(r"\b(?:niet|geen)\b", re.IGNORECASE)
_VOOR = re.compile(r"\bvoor\b", re.IGNORECASE)
#: Een markering die een kenmerk van een object is (M02 §3.6.1): een variabele, of een tijds- of plaatsaanduiding die
#: er een verbijzondert (M3; M01 h.4 §12–13).
_VARIABELE = "Variabele en variabelewaarde"


def naamregels(inhoud: dict) -> list[str]:
    """De naam en de definitie naast de vuistregels van de methode (B2). Een signaal, geen poort: de analist beslist."""
    naam = (inhoud.get("naam") or "").strip()
    uit = []
    if _LIDWOORD_VOORAAN.match(naam):
        uit.append(f"De naam begint met \"{naam.split()[0]}\": een naam begint met het woord dat de kern draagt, zonder "
                   "lidwoord of voorzetsel.")
    elif naam[:1].isupper() and not naam[1:2].isupper():
        uit.append("De naam begint met een hoofdletter: schrijf een naam met kleine letters, tenzij de spelling het vraagt.")
    if _ROMEINS.search(naam):
        uit.append("De naam bevat een Romeins cijfer: dat lijkt op letters; gebruik een gewoon getal.")
    if _ONTKENNING.search(naam):
        uit.append("De naam bevat een ontkenning: in een regel geeft dat een dubbele ontkenning.")
    if _VOOR.search(naam) and not _LIDWOORD_VOORAAN.match(naam):
        uit.append("De naam bevat \"voor\": dat is vaak voor meer uitleg vatbaar (vóór of ten behoeve van).")
    return uit


def zonder_slotpunt(tekst: str) -> str:
    """Een definitie eindigt zonder punt (skill `references/begrippen.md`): zo kan ze de naam in een zin vervangen
    zonder dat er een punt midden in de zin staat. Een beletselteken ("…", "...") blijft staan. De api haalt de punt
    zelf weg bij elke schrijfactie (`met_definitie_zonder_punt`), in plaats van er een aandachtspunt over te geven op
    elk begrip (verzoek gebruiker 9 dec 2026)."""
    t = (tekst or "").rstrip()
    if t.endswith(".") and not t.endswith(".."):
        return t[:-1].rstrip()
    return t


def met_definitie_zonder_punt(inhoud: dict) -> dict:
    """De inhoud zoals ze wordt opgeslagen: de definitie zonder slotpunt. Een gelijke inhoud blijft hetzelfde object."""
    d = inhoud.get("definitie")
    if not isinstance(d, str) or zonder_slotpunt(d) == d:
        return inhoud
    return {**inhoud, "definitie": zonder_slotpunt(d)}


def eenduidigheid(inhoud: dict, koppelingen: list[dict], andere_namen: dict[str, str],
                  met_kenmerk: set[str] | None = None) -> list[str]:
    """Aandachtspunten die het hele werkgebied vragen (L-3a-2): een alternatieve term die de naam van een ander begrip is
    (een homoniem), en een waarde in de definitie van een begrip dat op een parameter rust (de waarde is een eigen
    begrip). Daarbij de naamregels (B2), en een controlemiddel van activiteit 4 (B4): bij een variabele staat van welk
    object zij een kenmerk is (`met_kenmerk`: de elementen die de kant *van*
    zijn van een relatie `kenmerk`; `None` = niet nagegaan). Een signaal, geen poort. `andere_namen` is naam
    (zonder hoofdletters) → naam van de andere begrippen."""
    uit = naamregels(inhoud)
    for term in inhoud.get("alternatieve_termen") or []:
        if (naam := andere_namen.get(term.strip().casefold())):
            uit.append(f"De alternatieve term \"{term}\" is ook de naam van het begrip \"{naam}\" in dit werkgebied: "
                       "een homoniem?")
    dragend = [k for k in koppelingen if k["rol"] in DRAGEND and k["beoordeling"] != "afgewezen"]
    if (any(((k.get("bewijs") or {}).get("klasse")) == _PARAMETER for k in dragend)
            and _WAARDE.search(inhoud.get("definitie") or "")):
        uit.append("De definitie noemt een waarde; bij een parameter is de waarde een eigen begrip in een tijdvak.")
    # Heeft de analist de klasse gekozen (`klasse_keuze`), dan is dat het besluit waar het signaal om vraagt: het verdwijnt
    # (review Termijnen, 15 dec 2026: "kies de klasse" haalde de melding niet weg).
    if not (inhoud.get("klasse_keuze") or {}).get("klasse") and (punt := gemengde_klassen(koppelingen)):
        uit.append(punt)
    variabelen = {k.get("element_id") for k in dragend if _is_kenmerk((k.get("bewijs") or {}))} - {None}
    if met_kenmerk is not None and variabelen and not variabelen & met_kenmerk:
        uit.append("Bij deze variabele staat niet van welk object zij een kenmerk is: leg bij de markering de relatie "
                   "\"is kenmerk van\".")
    return uit


def gemengde_klassen(koppelingen: list[dict]) -> str:
    """Rust het begrip op aanduidende passages van meer dan één klasse? Een begrip hoort bij één klasse (M02, de lijst
    van begrippen; M01 h.6: hetzelfde woord als variabele en als parameter zijn twee begrippen). Alleen de rol
    `duiding` telt: een afleidingsregel met de rol `afgeleid` of een brondefinitie heeft per definitie een andere
    klasse. Een signaal, geen poort: de analist beslist, en kan de klasse kiezen (`klasse_keuze`)."""
    from .jas_klassen import JAS_KLASSEN_VOLGORDE
    klassen = {kl for k in koppelingen if k["rol"] == "duiding" and k["beoordeling"] != "afgewezen"
               and (kl := (k.get("bewijs") or {}).get("klasse"))}
    if len(klassen) < 2:
        return ""
    volgorde = {kl: i for i, kl in enumerate(JAS_KLASSEN_VOLGORDE)}
    namen = ", ".join(sorted(klassen, key=lambda kl: (volgorde.get(kl, 99), kl)))
    return (f"De passages die dit begrip aanduiden hebben verschillende klassen ({namen}): een begrip hoort bij één "
            "klasse, en een andere klasse wijst vaak op een andere betekenis. Maak een passage die er niet bij hoort los "
            "(bij de passage: Losmaken), geef een andere betekenis een eigen begrip (menu: Nieuwe betekenis), of kies de "
            "klasse bij Kenmerken als het toch één begrip is.")


#: De klassen waarbij een waardebereik hoort (ook de kaartactie van Lex, `begrip_voorstel_store`).
MET_WAARDEBEREIK = (_VARIABELE, _PARAMETER)


def waardebereik_onbekend(inhoud: dict, klasse: str) -> bool:
    """Een variabele of parameter zonder waardebereik (kwaliteitsrubriek, aspect Begrippen: "het waardebereik is bekend";
    V2): zonder is een voorbeeld niet te toetsen en een regel niet te bouwen. `klasse` is wat `klasse_van` zegt. Een
    signaal voor de werkgebiedtoets (G5), geen poort."""
    return klasse in MET_WAARDEBEREIK and not (inhoud.get("waardebereik") or {}).get("soort")


def _is_kenmerk(bewijs: dict) -> bool:
    """Een variabele, of een tijds- of plaatsaanduiding die er een verbijzondert (de catalogus, `als_klassen`)."""
    return any(k == _VARIABELE for k, _ in als_klassen(bewijs.get("klasse") or "", bewijs.get("jas_subtype") or ""))


#: Tot zoveel elementen filtert `_met_kenmerk` ook in SQL op de kant *van*; daarboven alleen op het type.
MAX_KENMERK_FILTER = 1000


async def _met_kenmerk(conn, element_ids: set[str]) -> set[str]:
    """Van `element_ids`: de elementen die de kant *van* zijn van een relatie `kenmerk` die niet is afgewezen of
    vervangen (B4). In SQL gefilterd op het type en de elementen (review api, 8 dec 2026: niet de hele relatietabel)."""
    if not element_ids:
        return set()
    rel = db.annotatie_v2_relaties.c.inhoud
    q = select(rel).where(rel["type"].as_string() == "kenmerk")
    if len(element_ids) <= MAX_KENMERK_FILTER:
        q = q.where(rel[("van", "id")].as_string().in_(sorted(element_ids)))
    uit = set()
    for (r,) in (await conn.execute(q)).all():
        if (r or {}).get("type") == "kenmerk" and r.get("lifecycle") not in ("rejected", "vervangen") \
                and (r.get("van") or {}).get("soort") == "element" and r["van"].get("id") in element_ids:
            uit.add(r["van"]["id"])
    return uit


def _namen(rows) -> dict[str, dict[str, str]]:
    """Per begrip de namen van de andere begrippen in beeld (zonder vervangen), voor `eenduidigheid`."""
    alle = {r.id: (r.inhoud or {}).get("naam", "") for r in rows if r.status != "vervangen"}
    return {i: {n.strip().casefold(): n for j, n in alle.items() if j != i and n} for i in alle}


def klasse_van(inhoud: dict, koppelingen: list[dict]) -> dict:
    """De klasse van een begrip (V2): afgeleid uit de klassen van de dragende passages (de meest voorkomende, bij gelijk
    aantal in JAS-volgorde), en de keuze van de analist als die afwijkt. `klasse` is wat geldt. Geen passage: leeg."""
    from .jas_klassen import JAS_KLASSEN_VOLGORDE
    tel: dict[str, int] = {}
    for k in koppelingen:
        if k["rol"] in DRAGEND and k["beoordeling"] != "afgewezen" and (kl := (k.get("bewijs") or {}).get("klasse")):
            tel[kl] = tel.get(kl, 0) + 1
    volgorde = {kl: i for i, kl in enumerate(JAS_KLASSEN_VOLGORDE)}
    afgeleid = min(tel, key=lambda kl: (-tel[kl], volgorde.get(kl, 99))) if tel else ""
    keuze = inhoud.get("klasse_keuze") or None
    klasse = (keuze or {}).get("klasse") or afgeleid
    # B6 (plan lessen Termijnen §10; M02 §3.5.2a): de verdieping van de klasse, zoals de soort rechtsbetrekking. Uit de
    # dragende passages van de klasse die geldt; wijkt het af, dan kiest de analist het op de markering.
    sub: dict[str, int] = {}
    for k in koppelingen:
        bw = k.get("bewijs") or {}
        if (k["rol"] in DRAGEND and k["beoordeling"] != "afgewezen" and bw.get("klasse") == klasse
                and (st := bw.get("jas_subtype"))):
            sub[st] = sub.get(st, 0) + 1
    subtype = min(sub, key=lambda st: (-sub[st], st)) if sub else ""
    return {"klasse": klasse, "afgeleid": afgeleid, "uit_passages": tel, "subtype": subtype,
            "gekozen": (keuze or {}).get("klasse", ""), "reden": (keuze or {}).get("reden", "")}


def _begrip(row, koppelingen: list[dict], opvolging: dict | None = None) -> dict:
    p = poort(row.inhoud, koppelingen)
    o = (opvolging or {}).get(row.id, {})
    uit = {"id": row.id, "iri": begrip_iri(row.id), "werkgebied_id": row.werkgebied_id,
            "kader": GENERIEK if row.werkgebied_id is None else "werkgebied", "ontstaan_in": row.ontstaan_in,
            "kader_iri": kader_iri(row.werkgebied_id), "status": row.status, "revisie": row.revisie,
            "inhoud": slank(row.inhoud), "aangemaakt_door": row.aangemaakt_door,
            "aangemaakt": db.aware(row.aangemaakt).isoformat(), "gewijzigd": db.aware(row.gewijzigd).isoformat(),
            "geaccordeerd_door": row.geaccordeerd_door,
            "geaccordeerd_op": db.aware(row.geaccordeerd_op).isoformat() if row.geaccordeerd_op else None,
            "geaccordeerd_revisie": row.geaccordeerd_revisie,
            # V3, G6 (K1): de stempel op een geaccordeerd begrip, geen eigen status. Elke nieuwe revisie wist hem.
            "validatie": getattr(row, "validatie", None) if row.status == "geaccordeerd" else None,
            "koppelingen": koppelingen, "accorderen": p, "klasse": klasse_van(row.inhoud or {}, koppelingen),
            "aandachtspunten": [] if row.status == "vervangen" else _aandacht(row.status, p, koppelingen),
            # Opvolging (fase F2): door welk begrip dit vervangen is, en welke dit vervangt.
            "vervangen_door": o.get("vervangen_door"), "vervangt": o.get("vervangt", [])}
    # De weergavestatus (plan-statussen): één status op het scherm, met de reden als er iets te doen is.
    return {**uit, "stand": weergavestatus.begrip_kaart(uit)}


#: Wat een besluit over een koppeling kan veranderen. De kaart en het bewijs blijven staan.
_KOPPELSTAND = ("id", "element_id", "rol", "motivatie", "beoordeling", "beoordeeld_door", "beoordeeld_op", "actualiteit",
                "lifecycle_nu", "annotatie_beoordeeld")
_BEGRIPSTAND = ("id", "status", "revisie", "gewijzigd", "geaccordeerd_door", "geaccordeerd_op", "geaccordeerd_revisie",
                "validatie", "accorderen", "aandachtspunten", "stand")


def koppelstand(begrip: dict) -> dict:
    """Het antwoord op een besluit over koppelingen. Niet de hele kaart: die groeit met het aantal passages, en de
    jurist neemt ze één voor één door, dus een reeks besluiten werd kwadratisch. De werkplek legt dit over wat ze heeft."""
    return {**{k: begrip[k] for k in _BEGRIPSTAND}, "koppelingen": [
        {k: x[k] for k in _KOPPELSTAND} | {"bevestigingen": len(x.get("bevestigingen") or [])} for x in begrip["koppelingen"]]}


def begripkort(begrip: dict) -> dict:
    """Het antwoord met `?vorm=kort`: alleen of het lukte – id, status, revisies en de poort. Voor wie veel begrippen na
    elkaar wijzigt (een MCP-client) en de inhoud die hij net stuurde niet terug hoeft te lezen."""
    return {k: begrip[k] for k in ("id", "status", "revisie", "geaccordeerd_revisie", "accorderen", "stand") if k in begrip}


def begripstand(begrip: dict) -> dict:
    """Het antwoord op een wijziging met `?vorm=stand` (B-1): de stand en de inhoud, zonder koppelingen en bewijs. De
    kaart is rond 10k tokens, met de koppelingen er dubbel in; een agent of MCP-client liep daarop vast. De werkplek
    leest de hele kaart."""
    return {**{k: begrip[k] for k in _BEGRIPSTAND if k in begrip}, "vorm": "stand",
            "naam": begrip.get("naam") or (begrip.get("inhoud") or {}).get("naam", ""), "inhoud": begrip.get("inhoud") or {},
            "koppelingen": len(begrip.get("koppelingen") or [])}


async def _opvolging(conn, werkgebied_id: str | None) -> dict[str, dict]:
    """Per begrip `vervangen_door` en `vervangt` ({begrip_id, naam, reden}) uit de opvolgingsrelaties. De opvolging van
    een generiek begrip heeft geen werkgebied en geldt overal."""
    r, b = db.begrip_relaties, db.begrippen
    plek = r.c.werkgebied_id.is_(None) if werkgebied_id is None else or_(r.c.werkgebied_id == werkgebied_id,
                                                                          r.c.werkgebied_id.is_(None))
    rows = (await conn.execute(select(r).where(plek, r.c.type == "opvolging", r.c.verwijderd.is_(None)))).all()
    if not rows:
        return {}
    namen = {x.id: x.inhoud.get("naam", "") for x in (await conn.execute(select(b.c.id, b.c.inhoud).where(
        b.c.id.in_({x.van_begrip for x in rows} | {x.naar_begrip for x in rows})))).all()}
    uit: dict[str, dict] = {}
    for x in rows:
        uit.setdefault(x.van_begrip, {})["vervangen_door"] = {"begrip_id": x.naar_begrip,
                                                               "naam": namen.get(x.naar_begrip, ""),
                                                               "reden": x.toelichting}
        uit.setdefault(x.naar_begrip, {}).setdefault("vervangt", []).append(
            {"begrip_id": x.van_begrip, "naam": namen.get(x.van_begrip, ""), "reden": x.toelichting})
    return uit


async def definitie_onderbouwing(conn, begrip_id: str, inhoud: dict) -> dict | None:
    """Waarop de huidige definitie rust (spoor M), afgeleid en alleen gelezen: het voorstel achter de
    revisie die deze definitie zette (`begrip_revisies.detail.voorstel_id`), met zijn fragmenten, de
    vindplaats van een brondefinitie, de duiding en het onderzoek van de run. Komt de definitie uit een
    groep van de keten (overnemen of akkoord), dan staat de onderbouwing bevroren in het revisiedetail
    (`onderbouwing`). `inhoud` blijft slank. Paste de analist de definitie aan, bij het overnemen of later, dan blijft
    de onderbouwing staan met `aangepast: true` (S8): de bronnen zijn nog steeds waar hij mee begon, maar de tekst is
    niet meer wat ze dragen. None als er nooit een voorstel of groep achter zat."""
    definitie = zonder_slotpunt(inhoud.get("definitie") or "")
    if not definitie:
        return None
    r, v, k = db.begrip_revisies, db.begrip_voorstellen, db.begrip_kaartruns
    revisies = (await conn.execute(select(r.c.detail, r.c.inhoud).where(r.c.begrip_id == begrip_id)
                                   .order_by(r.c.revisie.desc()))).all()
    aangepast = False
    for x in revisies:
        if zonder_slotpunt((x.inhoud or {}).get("definitie", "")) != definitie:
            aangepast = True                            # de definitie van nu is hierna geschreven
        d = x.detail or {}
        if d.get("onderbouwing"):
            o = d["onderbouwing"]
            return {**o, "aangepast": aangepast or bool(o.get("aangepast")),
                    "fragmenten": [{**f, "rol": "ondersteunend"} for f in o.get("fragmenten") or []]}
        if d.get("voorstel_id") and d.get("veld") == "definitie":
            aangepast = aangepast or bool(d.get("aangepast"))
            vrow = (await conn.execute(select(v.c.id, v.c.run_id, v.c.actie, v.c.waarde)
                                       .where(v.c.id == d["voorstel_id"]))).first()
            if vrow is None:
                return None
            krow = (await conn.execute(select(k.c.invoer).where(k.c.id == vrow.run_id))).first()
            w = vrow.waarde or {}
            return {"voorstel_id": vrow.id, "actie": vrow.actie, "herkomst": w.get("herkomst", ""), "aangepast": aangepast,
                    "definitie_bron_iri": w.get("definitie_bron_iri", ""),
                    "definitie_vindplaats": w.get("definitie_vindplaats", ""),
                    "fragmenten": [{"bron_iri": f["bron_iri"], "start": f["start"], "eind": f["eind"],
                                    "tekst": f["tekst"], "rol": "ondersteunend"} for f in w.get("fragmenten") or []],
                    "duiding": w.get("duiding"),
                    "onderzoek_id": ((krow.invoer if krow else {}) or {}).get("onderzoek_id", "")}
    return None


async def haal(werkgebied_id: str | None, begrip_id: str) -> dict:
    """Eén begrip zoals een werkgebied het ziet: met zijn eigen passages. Met `None` een generiek begrip met de passages
    van alle werkgebieden en waar het gebruikt wordt."""
    if werkgebied_id is None:
        return await haal_generiek(begrip_id)
    b = db.begrippen
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        row = (await conn.execute(select(b).where(b.c.id == begrip_id, in_werkgebied(werkgebied_id)))).first()
        if row is None:
            raise await niet_gevonden(werkgebied_id, begrip_id)
        ks = await _koppelingen_van(conn, werkgebied_id, begrip_id)
        uit = _begrip(row, ks, await _opvolging(conn, werkgebied_id))
        uit["definitie_onderbouwing"] = await definitie_onderbouwing(conn, begrip_id, row.inhoud)
        if row.status != "vervangen":
            rows = (await conn.execute(select(b.c.id, b.c.status, b.c.inhoud).where(in_werkgebied(werkgebied_id)))).all()
            uit["aandachtspunten"] = [*uit["aandachtspunten"],
                                      *eenduidigheid(row.inhoud, ks, _namen(rows).get(begrip_id, {}),
                                                     await _met_kenmerk(conn, {k["element_id"] for k in ks}))]
            _met_herbeoordelen(uit, (await _herbeoordelen_buiten_passages(conn, werkgebied_id, begrip_id)).get(begrip_id, []))
        await _met_kenmerken(conn, uit, werkgebied_id)
        return uit


async def haal_generiek(begrip_id: str) -> dict:
    b = db.begrippen
    async with db.get_engine().connect() as conn:
        row = (await conn.execute(select(b).where(b.c.id == begrip_id, b.c.werkgebied_id.is_(None)))).first()
        if row is None:
            raise HTTPException(404, "Begrip bestaat niet.")
        uit = _begrip(row, await _koppelingen_van(conn, None, begrip_id), await _opvolging(conn, None))
        uit["definitie_onderbouwing"] = await definitie_onderbouwing(conn, begrip_id, row.inhoud)
        uit["gebruik"] = await gebruik_van(conn, begrip_id)
        await _met_kenmerken(conn, uit, None)
        return uit


async def maak_generiek_in(conn, inhoud: dict, ontstaan_in: str | None, actor: str) -> str:
    """De opvolger van een generiek begrip: een nieuw concept in het generieke kader, zonder passages. Elk werkgebied
    neemt hem zelf over."""
    bid, nu = str(uuid.uuid4()), db.utcnow()
    await conn.execute(insert(db.begrippen).values(
        id=bid, werkgebied_id=None, ontstaan_in=ontstaan_in, status="concept", revisie=1, inhoud=inhoud,
        aangemaakt_door=actor, aangemaakt=nu, gewijzigd=nu))
    await _revisieregel(conn, bid, 1, "begrip-aangemaakt", {"naam": inhoud["naam"], "element_ids": [], "rol": "duiding"},
                        "concept", inhoud, actor, nu)
    return bid


async def gebruik_van(conn, begrip_id: str) -> list[dict]:
    """Welke werkgebieden dit generieke begrip gebruiken, met hun aantal passages."""
    g, w, k = db.werkgebied_begrippen, db.werkgebieden, db.begrip_koppelingen
    rows = (await conn.execute(select(g.c.werkgebied_id, g.c.gezien_revisie, w.c.naam)
                               .join_from(g, w, g.c.werkgebied_id == w.c.id)
                               .where(g.c.begrip_id == begrip_id, g.c.verwijderd.is_(None))
                               .order_by(w.c.naam, g.c.werkgebied_id))).all()
    tellingen = dict((await conn.execute(select(k.c.werkgebied_id, func.count()).where(
        k.c.begrip_id == begrip_id, k.c.verwijderd.is_(None)).group_by(k.c.werkgebied_id))).all())
    return [{"werkgebied_id": x.werkgebied_id, "naam": x.naam, "gezien_revisie": x.gezien_revisie,
             "passages": tellingen.get(x.werkgebied_id, 0)} for x in rows]


async def lijst(werkgebied_id: str) -> list[dict]:
    """De begrippen in beeld bij het werkgebied, zonder de koppelingen zelf (wel tellingen en aandacht)."""
    b = db.begrippen
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        rows = (await conn.execute(select(b).where(in_werkgebied(werkgebied_id))
                                   .order_by(b.c.aangemaakt, b.c.id))).all()
        alle = await _koppelingen_van(conn, werkgebied_id)
        opvolging = await _opvolging(conn, werkgebied_id)
        # V11: het begrip dat een regel benoemt ("bepalen …") staat in de lijst bij de regels, niet tussen de begrippen.
        r = db.regels
        regelbegrippen = {(x.inhoud or {}).get("regelbegrip_id") for x in (await conn.execute(
            select(r.c.inhoud).where(r.c.werkgebied_id == werkgebied_id))).all()}
        met_kenmerk = await _met_kenmerk(conn, {k["element_id"] for k in alle})
        herbeoordelen = await _herbeoordelen_buiten_passages(conn, werkgebied_id)
    uit = []
    namen = _namen(rows)
    per_begrip: dict[str, list[dict]] = {}
    for k in alle:
        per_begrip.setdefault(k["begrip_id"], []).append(k)
    for row in rows:
        ks = per_begrip.get(row.id, [])
        volledig = _begrip(row, ks, opvolging)
        if row.status != "vervangen":
            volledig["aandachtspunten"] = [*volledig["aandachtspunten"],
                                           *eenduidigheid(row.inhoud, ks, namen.get(row.id, {}), met_kenmerk)]
            _met_herbeoordelen(volledig, herbeoordelen.get(row.id, []))
        uit.append({**{k: v for k, v in volledig.items() if k != "koppelingen"},
                    "aantal_koppelingen": len(ks), "regelbegrip": row.id in regelbegrippen,
                    "element_ids": sorted({k["element_id"] for k in ks})})
    return uit


async def vergelijkbaar(werkgebied_id: str) -> list[dict]:
    """De begrippen in beeld bij het werkgebied in de vorm die `lijkt_op` en hergebruik lezen (zoals `generieke_buiten`):
    id, kader, status, inhoud, de passages en de klasse. Zonder poort, actualiteit en aandachtspunten: de groepen lezen
    die niet, en `lijst` rekent ze voor elk begrip (performance, 17 dec 2026)."""
    b, k = db.begrippen, db.begrip_koppelingen
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(b.c.id, b.c.werkgebied_id, b.c.status, b.c.inhoud)
                                   .where(in_werkgebied(werkgebied_id)).order_by(b.c.aangemaakt, b.c.id))).all()
        per_begrip: dict[str, list[dict]] = {}
        for x in (await conn.execute(select(k.c.begrip_id, k.c.element_id, k.c.rol, k.c.beoordeling, k.c.bewijs,
                                            k.c.bevestigingen).where(
                k.c.werkgebied_id == werkgebied_id, k.c.verwijderd.is_(None)))).all():
            per_begrip.setdefault(x.begrip_id, []).append(
                {"element_id": x.element_id, "rol": x.rol, "beoordeling": x.beoordeling,
                 "bewijs": bevestigde_stand(x.bewijs, x.bevestigingen)})
    return [{"id": r.id, "kader": GENERIEK if r.werkgebied_id is None else "werkgebied", "status": r.status,
             "inhoud": slank(r.inhoud), "element_ids": sorted({x["element_id"] for x in per_begrip.get(r.id, [])}),
             "klasse": klasse_van(r.inhoud or {}, per_begrip.get(r.id, []))} for r in rows]


async def generieke_buiten(werkgebied_id: str) -> list[dict]:
    """De generieke begrippen die dit werkgebied (nog) niet gebruikt, in de vorm die `lijkt_op` leest."""
    b, g = db.begrippen, db.werkgebied_begrippen
    gebruikt = select(g.c.begrip_id).where(g.c.werkgebied_id == werkgebied_id, g.c.verwijderd.is_(None))
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(b).where(b.c.werkgebied_id.is_(None),
                                                   b.c.status != "vervangen", b.c.id.not_in(gebruikt))
                                   .order_by(b.c.aangemaakt, b.c.id))).all()
        # De klasse (V2) over de passages in alle werkgebieden: hergebruik vergelijkt haar met die van een voorstel.
        k = db.begrip_koppelingen
        per_begrip: dict[str, list[dict]] = {}
        if rows:
            for x in (await conn.execute(select(k.c.begrip_id, k.c.rol, k.c.beoordeling, k.c.bewijs).where(
                    k.c.begrip_id.in_([r.id for r in rows]), k.c.verwijderd.is_(None)))).all():
                per_begrip.setdefault(x.begrip_id, []).append(
                    {"rol": x.rol, "beoordeling": x.beoordeling, "bewijs": x.bewijs})
    return [{"id": r.id, "kader": GENERIEK, "status": r.status, "inhoud": slank(r.inhoud), "element_ids": [],
             "klasse": klasse_van(r.inhoud or {}, per_begrip.get(r.id, []))} for r in rows]


async def generiek_te_gebruiken(werkgebied_id: str) -> int:
    """Hoeveel geaccordeerde generieke begrippen dit werkgebied nog kan gaan gebruiken: wat *Generiek begrip gebruiken*
    aanbiedt. Bij nul toont de werkplek de knop niet (vraag gebruiker 17 dec 2026)."""
    b, g = db.begrippen, db.werkgebied_begrippen
    gebruikt = select(g.c.begrip_id).where(g.c.werkgebied_id == werkgebied_id, g.c.verwijderd.is_(None))
    async with db.get_engine().connect() as conn:
        return (await conn.execute(select(func.count()).select_from(b).where(
            b.c.werkgebied_id.is_(None), b.c.status == "geaccordeerd", b.c.id.not_in(gebruikt)))).scalar_one()


async def samenhang(werkgebied_id: str) -> dict:
    """Begrippen en hun koppelingen, zonder bewijs: wat de samenhangsgraaf tekent (fase F3)."""
    b = db.begrippen
    async with db.get_engine().connect() as conn:
        await werkgebied_rij(conn, werkgebied_id)
        rows = (await conn.execute(select(b).where(in_werkgebied(werkgebied_id))
                                   .order_by(b.c.aangemaakt, b.c.id))).all()
        koppelingen = await _koppelingen_van(conn, werkgebied_id)
    return {"begrippen": [{"id": r.id, "iri": begrip_iri(r.id), "naam": r.inhoud.get("naam", ""), "status": r.status,
                           "definitie": r.inhoud.get("definitie", "")} for r in rows],
            "koppelingen": [{"begrip_id": k["begrip_id"], "element_id": k["element_id"], "rol": k["rol"],
                             "beoordeling": k["beoordeling"], "actualiteit": k["actualiteit"]} for k in koppelingen]}


async def generiek_bij_elementen(element_ids: set[str]) -> list[dict]:
    """Geaccordeerde generieke begrippen met een niet-afgewezen koppeling op deze elementen, voor een los gesprek."""
    k, b = db.begrip_koppelingen, db.begrippen
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(b.c.id, b.c.status, b.c.inhoud, k.c.element_id, k.c.rol)
                                   .join_from(k, b, k.c.begrip_id == b.c.id)
                                   .where(k.c.element_id.in_(element_ids), k.c.verwijderd.is_(None),
                                          k.c.beoordeling != "afgewezen", b.c.werkgebied_id.is_(None),
                                          b.c.status == "geaccordeerd"))).all()
    return [{"id": r.id, "status": r.status, "naam": r.inhoud.get("naam", ""), "definitie": r.inhoud.get("definitie", ""),
             "element_id": r.element_id, "rol": r.rol} for r in rows]


async def primaire_duidingen(werkgebied_id: str) -> dict[str, dict]:
    """Per element het begrip dat het primair aanduidt – voor de inventaris in de werkplek."""
    k, b = db.begrip_koppelingen, db.begrippen
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(k.c.element_id, b.c.id, b.c.inhoud).join_from(k, b, k.c.begrip_id == b.c.id)
                                   .where(k.c.werkgebied_id == werkgebied_id, k.c.rol == "duiding",
                                          k.c.verwijderd.is_(None), k.c.beoordeling != "afgewezen",
                                          b.c.status != "vervangen"))).all()
    return {r.element_id: {"begrip_id": r.id, "naam": r.inhoud.get("naam", "")} for r in rows}


async def revisies(werkgebied_id: str, begrip_id: str, limit: int = 100) -> list[dict]:
    await haal(werkgebied_id, begrip_id)
    return await revisies_van(begrip_id, limit)


async def revisies_van(begrip_id: str, limit: int = 100) -> list[dict]:
    r = db.begrip_revisies
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(r).where(r.c.begrip_id == begrip_id)
                                   .order_by(r.c.revisie.desc()).limit(limit))).all()
    return [{"revisie": x.revisie, "actie": x.actie, "detail": x.detail, "status": x.status, "inhoud": x.inhoud,
             "actor": x.actor, "tijdstip": db.aware(x.tijdstip).isoformat()} for x in rows]


# --- bewijs vastleggen -------------------------------------------------------------------------

async def bewijzen(werkgebied: dict, element_ids: list[str], resolve: Resolver) -> dict[str, dict]:
    """De bewijsstand per element. Alleen elementen uit de inventaris van dit werkgebied: actueel,
    niet verworpen en binnen de selecties (een contextbron mag). Gelezen vóór de schrijftransactie,
    want de inventaris vraagt de graaf."""
    inv = await inventaris(werkgebied["bronnen"], resolve)
    per_id = {e["id"]: e for e in inv["elementen"]}
    labels = {s["id"]: s["label"] or s["bron_iri"] for s in inv["selecties"]}
    sel_iri = {s["id"]: s["bron_iri"] for s in inv["selecties"]}
    onbekend = [i for i in element_ids if i not in per_id]
    if onbekend:
        raise HTTPException(422, {"fout": "element_buiten_werkgebied", "element_ids": onbekend,
                                  "melding": "Niet elk element valt binnen dit werkgebied, of het is verworpen "
                                             "of bestaat niet meer."})
    uit = {}
    details = await annotaties.details(element_ids)
    for eid in dict.fromkeys(element_ids):
        detail, inv_el = details[eid], per_id[eid]
        el = detail["element"]
        sel = inv_el["selecties"][0]
        knoop = next((n for n in detail["bronnen"] if n["bron_iri"] == el["eigenaar_iri"]), None)
        vindplaats = labels[sel] if el["eigenaar_iri"] == sel_iri[sel] or not knoop \
            else f"{labels[sel]} · {knoop.get('label', '')}"
        uit[eid] = {"tekst": el.get("tekst", ""), "klasse": el.get("klasse", ""),
                    "jas_subtype": el.get("jas_subtype", ""), "ankers": el.get("ankers", []),
                    "eigenaar_iri": el["eigenaar_iri"], "laag_id": el.get("laag_id", ""),
                    "snapshot_id": el.get("snapshot_id", detail.get("snapshot_id", "")),
                    "lifecycle": el.get("lifecycle", ""), "vindplaats": vindplaats,
                    "element_hash": element_hash(el)}
    return uit


# --- schrijven ---------------------------------------------------------------------------------

@asynccontextmanager
async def _gewijzigd(werkgebied_id: str | None, begrip_id: str, verwacht: int, actor: str, actie: str, detail: dict,
                     mag_vervangen: bool = False, passage: bool = False):
    """Werkgebiedslot, begripslot, revisietoets; daarna revisie +1, revisiekopie en audit.

    De aanroeper muteert via `stand`: `inhoud` en `status` en extra kolommen in `waarden`. Zet hij
    `geen_wijziging`, dan gebeurt er niets (idempotent). `detail` wordt pas ná het blok gelezen, dus
    de aanroeper mag het daarin nog aanvullen."""
    async with db.get_engine().begin() as conn:
        async with _gewijzigd_in(conn, werkgebied_id, begrip_id, verwacht, actor, actie, detail,
                                 mag_vervangen, passage) as uit:
            yield uit


@asynccontextmanager
async def _gewijzigd_in(conn, werkgebied_id: str | None, begrip_id: str, verwacht: int, actor: str, actie: str,
                        detail: dict, mag_vervangen: bool = False, passage: bool = False):
    """`_gewijzigd` binnen een transactie van de aanroeper: zo kan een besluit over een voorstel (fase D)
    begrip, koppelingen, accorderen en groepsbesluit samen vastleggen of samen laten mislukken.

    `werkgebied_id=None` is een generiek begrip op zijn eigen route: geen werkgebiedslot, en de auditregel gaat naar elk
    werkgebied dat het gebruikt. `passage`: de mutatie gaat over een koppeling in dit werkgebied. Alleen die mag vanuit
    een werkgebied op een generiek begrip, en ze laat de status staan."""
    b = db.begrippen
    if werkgebied_id is None:
        waar = b.c.werkgebied_id.is_(None)
    else:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        waar = in_werkgebied(werkgebied_id)
    row = (await conn.execute(select(b).where(b.c.id == begrip_id, waar)
                              .with_for_update())).first()
    if row is None:
        raise HTTPException(404, "Begrip bestaat niet.")
    generiek = row.werkgebied_id is None
    if generiek and werkgebied_id is not None and not passage:
        raise HTTPException(409, {"fout": "generiek", "melding": "Dit is een generiek begrip: het geldt voor meer "
                                  "werkgebieden. Je wijzigt het op zijn eigen pagina."})
    if row.status == "vervangen" and not mag_vervangen:
        raise HTTPException(409, {"fout": "vervangen", "melding": "Dit begrip is vervangen door een opvolger en "
                                  "is alleen nog te lezen. Verwijder de opvolger om het terug te zetten."})
    toets_revisie(row.revisie, verwacht, "dit begrip")
    stand = {"inhoud": row.inhoud, "status": None, "waarden": {}, "geen_wijziging": False}
    yield conn, row, stand  # NOSONAR: na de yield staat het wegschrijven, dat alleen bij succes mag; bij een fout niets schrijven is bedoeld
    if stand["geen_wijziging"]:
        return
    stand["inhoud"] = met_definitie_zonder_punt(stand["inhoud"])
    status = stand["status"] or (row.status if generiek and passage
                                 else "concept" if row.status == "geaccordeerd" else row.status)
    nieuw, nu = row.revisie + 1, db.utcnow()
    # Een nieuwe revisie wist de validatie (G6, K1), net als een nieuwe inhoud de accordering; alleen valideren zet haar.
    await conn.execute(update(b).where(b.c.id == begrip_id).values(
        revisie=nieuw, gewijzigd=nu, status=status, inhoud=stand["inhoud"], **{"validatie": None, **stand["waarden"]}))
    await _revisieregel(conn, begrip_id, nieuw, actie, detail, status, stand["inhoud"], actor, nu)
    audit = {**detail, "begrip_id": begrip_id, "begrip_revisie": nieuw}
    for wid in ([werkgebied_id] if werkgebied_id is not None else await _gebruikers(conn, begrip_id)):
        await werkgebied_audit(conn, wid, actor, actie, audit)


async def _gebruikers(conn, begrip_id: str) -> list[str]:
    g = db.werkgebied_begrippen
    return list((await conn.execute(select(g.c.werkgebied_id).where(
        g.c.begrip_id == begrip_id, g.c.verwijderd.is_(None)).order_by(g.c.werkgebied_id))).scalars().all())


async def _revisieregel(conn, begrip_id, revisie, actie, detail, status, inhoud, actor, tijdstip):
    await conn.execute(insert(db.begrip_revisies).values(
        begrip_id=begrip_id, revisie=revisie, actie=actie, detail=detail, status=status, inhoud=inhoud,
        actor=actor, tijdstip=tijdstip))


async def _koppel(conn, werkgebied_id: str, begrip_id: str, bewijs: dict[str, dict], rol: str,
                  motivatie: str, actor: str, beoordeling: str = "open") -> list[str]:
    """Voegt de koppelingen toe die er nog niet zijn; geeft de nieuwe element-id's terug. Draait onder
    het werkgebiedslot: daarop rust de regel van één primaire duiding per element.

    `beoordeling: akkoord` alleen als de jurist de passages zelf zag en goedkeurde: het akkoord op een
    voorstel van Lex (fase D) – dan staat de beoordelaar er meteen bij.

    Met `akkoord` krijgt een koppeling die er al is en nog open staat ook die beoordeling (idempotent, zoals de bulkroute:
    wat al akkoord is, telt niet mee); de terugkeer noemt dan ook dat element. Een afgewezen koppeling zet koppelen niet
    stil om: 409 `afgewezen`, dat besluit herzie je met PATCH op de koppeling."""
    k = db.begrip_koppelingen
    rijen = (await conn.execute(select(k.c.id, k.c.element_id, k.c.beoordeling).where(
        k.c.begrip_id == begrip_id, k.c.rol == rol, k.c.verwijderd.is_(None)))).all()
    bestaand = {r.element_id: r for r in rijen}
    nieuw = [eid for eid in bewijs if eid not in bestaand]
    nu = db.utcnow()
    te_beoordelen: list = []
    if beoordeling == "akkoord":
        gevraagd = [bestaand[eid] for eid in bewijs if eid in bestaand]
        afgewezen = [r.id for r in gevraagd if r.beoordeling == "afgewezen"]
        if afgewezen:
            raise HTTPException(409, {"fout": "afgewezen", "koppelingen": afgewezen, "melding": (
                "Deze passage is bij dit begrip afgewezen. Herzie dat besluit met PATCH op de koppeling.")})
        te_beoordelen = [r for r in gevraagd if r.beoordeling == "open"]
    if rol == "afgeleid":
        toets_afgeleid([bewijs[eid] for eid in nieuw])
    if rol == "duiding" and nieuw:
        await _toets_primair(conn, werkgebied_id, begrip_id, nieuw)
    if te_beoordelen:
        await conn.execute(update(k).where(k.c.id.in_([r.id for r in te_beoordelen])).values(
            beoordeling="akkoord", beoordeeld_door=actor, beoordeeld_op=nu))
    for eid in nieuw:
        await conn.execute(insert(k).values(
            id=str(uuid.uuid4()), begrip_id=begrip_id, werkgebied_id=werkgebied_id, element_id=eid, rol=rol,
            motivatie=motivatie, bewijs=bewijs[eid], beoordeling=beoordeling, toegevoegd_door=actor, toegevoegd=nu,
            **({"beoordeeld_door": actor, "beoordeeld_op": nu} if beoordeling != "open" else {})))
    return nieuw + [r.element_id for r in te_beoordelen]


#: Wat een begrip vóór spoor I1 nog meer droeg; het valt bij het lezen weg (er staat geen te behouden
#: data op Azure, dus geen migratie).
VERVALLEN = ("jas_klasse", "jas_subtype", "begripstype", "geldigheid", "eigenschappen", "onderbouwing",
             "open_vragen")


def slank(inhoud: dict) -> dict:
    """De inhoud zonder de velden die vervielen. De toelichting bij een voorbeeld is terug (B5, 25 nov 2026)."""
    return {k: v for k, v in (inhoud or {}).items() if k not in VERVALLEN}


MIN_WOORDEN_LETTERLIJK = 6
"""Zoveel woorden moet een definitie minstens hebben om als letterlijk uit een passage te tellen: een paar woorden (een term)
staan overal en maken nog geen definitie."""


def _norm(tekst: str) -> str:
    return " ".join(tekst.split()).rstrip(" .;:").casefold()


def herkomst_van(tekst: str, bronteksten: Iterable[str] = ()) -> str:
    """`letterlijk` als de definitie woord voor woord in een passage van het begrip staat (witruimte, hoofdletters en een
    slotpunt tellen niet), anders `geformuleerd`. Zo krijgt een wetsdefinitie die de analist overtypt of plakt dezelfde
    herkomst als een overgenomen brondefinitie."""
    t = _norm(tekst)
    if len(t.split()) >= MIN_WOORDEN_LETTERLIJK and any(t in _norm(b) for b in bronteksten if b):
        return "letterlijk"
    return "geformuleerd"


def met_afgeleid(oud: dict | None, nieuw: dict, bronteksten: Iterable[str] = ()) -> dict:
    """Herkomst en `definitie_door` rekent de api, nooit de client (spoor I1: geen keuzerondjes meer).
    Een ongewijzigde definitie houdt haar herkomst en wie ze voorstelde; een nieuwe of andere tekst is
    van de analist: letterlijk als ze woord voor woord in een passage van het begrip staat (`herkomst_van`),
    anders geformuleerd; geen definitie = geen herkomst."""
    tekst = (nieuw.get("definitie") or "").strip()
    if not tekst:
        herkomst, door = None, ""
    elif oud is not None and (oud.get("definitie") or "").strip() == tekst and oud.get("definitie_herkomst"):
        herkomst, door = oud["definitie_herkomst"], oud.get("definitie_door") or ""
    else:
        herkomst, door = herkomst_van(tekst, bronteksten), "analist"
    return {**nieuw, "definitie_herkomst": herkomst, "definitie_door": door}


GEEN_PASSAGE = ("Een begrip rust altijd op minstens één gemarkeerde passage. Kies de annotatie-elementen waaruit het "
                "begrip ontstaat, en maak het daaruit.")
LAATSTE_PASSAGE = ("Dit is de laatste passage van het begrip, en een begrip rust altijd op minstens één gemarkeerde "
                   "passage. Koppel eerst een andere passage, of verwijder het begrip.")


AFGELEID_GEEN_REGEL = ("De rol 'afgeleid' hoort bij de markering waarop de regel rust die het begrip afleidt: een "
                       "Afleidingsregel, Rechtsbetrekking of Tijdsaanduiding. Deze passage is dat niet: kies een andere "
                       "rol, of de markering van de regel.")


def toets_afgeleid(bewijzen: Iterable[dict]) -> None:
    """Een tussenresultaat rust op de afleidingsregel die het afleidt (M01 §2.2.2): de rol `afgeleid` alleen op een
    element van een grondslagklasse van een regel (ADR-018 §2: Afleidingsregel, Rechtsbetrekking, Tijdsaanduiding),
    anders 422 `geen_afleidingsregel`. Zo kan ook het regelbegrip van een beslisregel op een Rechtsbetrekking ("bepalen
    van de bevoegdheid tot …") een grondslag krijgen (A3 van de e2e-run van 20 nov 2026)."""
    from .regel_contracts import GRONDSLAG_KLASSEN
    if any((b or {}).get("klasse") not in GRONDSLAG_KLASSEN for b in bewijzen):
        raise HTTPException(422, {"fout": "geen_afleidingsregel", "melding": AFGELEID_GEEN_REGEL})


async def aantal_passages(conn, begrip_id: str) -> int:
    """Hoeveel actieve koppelingen het begrip heeft, over alle werkgebieden (een generiek begrip heeft ze per werkgebied)."""
    k = db.begrip_koppelingen
    return (await conn.execute(select(func.count()).select_from(k).where(
        k.c.begrip_id == begrip_id, k.c.verwijderd.is_(None)))).scalar_one()


async def toets_passage(conn, begrip_id: str) -> None:
    """De harde regel: een begrip rust op minstens één annotatie-element. Na een mutatie, in de transactie van de
    aanroeper, zodat een overtreding alles terugdraait. Een vervangen begrip is historie en telt niet mee."""
    status = (await conn.execute(select(db.begrippen.c.status).where(db.begrippen.c.id == begrip_id))).scalar()
    if status not in (None, "vervangen") and not await aantal_passages(conn, begrip_id):
        raise HTTPException(409, {"fout": "laatste_passage", "melding": LAATSTE_PASSAGE})


async def maak(werkgebied: dict, invoer: BegripInvoer, actor: str, resolve: Resolver) -> dict:
    if not invoer.element_ids:
        raise HTTPException(422, {"fout": "geen_passage", "melding": GEEN_PASSAGE})
    bewijs = await bewijzen(werkgebied, invoer.element_ids, resolve)
    async with db.get_engine().begin() as conn:
        bid = await maak_in(conn, werkgebied["id"], met_afgeleid(None, invoer.inhoud.model_dump(mode="json"),
                                                                 [b.get("tekst", "") for b in bewijs.values()]), bewijs,
                            invoer.rol.value, actor)
    return await haal(werkgebied["id"], bid)


async def maak_in(conn, werkgebied_id: str, inhoud: dict, bewijs: dict[str, dict], rol: str, actor: str,
                  beoordeling: str = "open", onderbouwing: dict | None = None) -> str:
    """Een nieuw begrip (revisie 1, concept) binnen de transactie van de aanroeper; geeft het id.
    `onderbouwing` (een groep van de keten) gaat in het revisiedetail, waar `definitie_onderbouwing` haar leest."""
    bid, nu = str(uuid.uuid4()), db.utcnow()
    inhoud = met_definitie_zonder_punt(inhoud)
    await werkgebied_rij(conn, werkgebied_id, slot=True)
    await toets_kenmerk_van(conn, werkgebied_id, bid, inhoud)
    await conn.execute(insert(db.begrippen).values(
        id=bid, werkgebied_id=werkgebied_id, status="concept", revisie=1, inhoud=inhoud,
        aangemaakt_door=actor, aangemaakt=nu, gewijzigd=nu))
    nieuw = await _koppel(conn, werkgebied_id, bid, bewijs, rol, "", actor, beoordeling)
    detail = {"naam": inhoud["naam"], "element_ids": nieuw, "rol": rol,
              **({"beoordeling": beoordeling} if beoordeling != "open" else {})}
    await _revisieregel(conn, bid, 1, "begrip-aangemaakt",
                        {**detail, **({"onderbouwing": onderbouwing} if onderbouwing else {})}, "concept", inhoud,
                        actor, nu)
    await werkgebied_audit(conn, werkgebied_id, actor, "begrip-aangemaakt",
                           {**detail, "begrip_id": bid, "begrip_revisie": 1})
    return bid


async def wijzig(werkgebied_id: str | None, begrip_id: str, w: BegripWijziging, actor: str) -> dict:
    deel = w.inhoud.model_dump(mode="json", exclude_unset=True)
    # `_gewijzigd` leest `detail` pas na het blok: de velden zijn pas onder het slot bekend.
    detail: dict = {}
    b = db.begrippen
    async with db.get_engine().begin() as conn:
        voor = (await conn.execute(select(b.c.status).where(b.c.id == begrip_id))).scalar()
        async with _gewijzigd_in(conn, werkgebied_id, begrip_id, w.verwachte_revisie, actor, "begrip-gewijzigd",
                                 detail) as (_, row, stand):
            # Wat de wijziging niet noemt, blijft: de inhoud onder het slot plus de genoemde velden, als geheel getoetst.
            nieuw = BegripInhoud.model_validate({**slank(row.inhoud), **deel}).model_dump(mode="json")
            await _wijzig_inhoud(conn, werkgebied_id, begrip_id, row, stand, detail, nieuw)
        if w.akkoord and voor == "geaccordeerd":
            # Het begrip was geaccordeerd en de jurist is akkoord met de nieuwe inhoud: opnieuw accorderen als de poort
            # het toelaat. Mag het niet, dan blijft het een concept en noemt de poort wat er openstaat.
            nu = (await conn.execute(select(b.c.revisie, b.c.status).where(b.c.id == begrip_id))).one()
            if nu.status == "concept":
                await accordeer_in(conn, werkgebied_id, begrip_id, nu.revisie,
                                   w.reden or "Opnieuw geaccordeerd na een wijziging van de inhoud.", actor)
    return await haal(werkgebied_id, begrip_id)


async def _wijzig_inhoud(conn, werkgebied_id: str | None, begrip_id: str, row, stand: dict, detail: dict,
                         nieuw: dict) -> None:
    oud = slank(row.inhoud)
    passages = [k.get("bewijs", {}).get("tekst", "") for k in await _koppelingen_van(conn, None, begrip_id)]
    nieuw = met_afgeleid(oud, met_definitie_zonder_punt(nieuw), passages)
    if (nieuw.get("kenmerk_van") or "") != (oud.get("kenmerk_van") or ""):
        await toets_kenmerk_van(conn, werkgebied_id if werkgebied_id is not None else row.werkgebied_id, begrip_id, nieuw)
    # Een generiek begrip heet één keer zo, ook na een nieuwe naam (`generiek_maken` toetst hetzelfde).
    if werkgebied_id is None and _term(nieuw.get("naam", "")) != _term(oud.get("naam", "")):
        await _toets_term(conn, nieuw.get("naam", ""), begrip_id)
    # Herkomst en `definitie_door` volgen uit de definitie en zijn dus geen eigen wijziging (een
    # begrip van vóór fase E mist het veld; opslaan zonder wijziging mag daar geen revisie van maken).
    # Leeg en afwezig zijn hetzelfde: een begrip van vóór waardebereik, klassekeuze en eigenaar (V2, V4) krijgt geen
    # revisie omdat een PATCH die velden leeg meestuurt.
    detail["velden"] = sorted(k for k in nieuw if k not in ("definitie_door", "definitie_herkomst")
                              and (nieuw.get(k) or None) != (oud.get(k) or None))
    stand["inhoud"] = nieuw
    stand["geen_wijziging"] = not detail["velden"]


async def verwijder(werkgebied_id: str, begrip_id: str, verwacht: int, actor: str) -> dict:
    """Echt wissen, net als een annotatie: het begrip met zijn revisies, koppelingen, relaties,
    voorstellen en kaartruns, en zijn plek bij de deelvragen. De annotaties blijven onaangeroerd; de
    auditregel blijft als bewijs. Was het de opvolger van een vervangen begrip, dan krijgt dat zijn
    vorige status terug. Een vervangen begrip zelf gaat niet weg: verwijder dan de opvolger."""
    b = db.begrippen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = (await conn.execute(select(b).where(b.c.id == begrip_id, b.c.werkgebied_id == werkgebied_id)
                                   .with_for_update())).first()
        if row is None:
            raise await niet_gevonden(werkgebied_id, begrip_id)
        if row.status == "vervangen":
            raise HTTPException(409, {"fout": "vervangen", "melding": "Dit begrip is vervangen door een opvolger. "
                                      "Verwijder de opvolger om het terug te zetten."})
        toets_revisie(row.revisie, verwacht, "dit begrip")
        hersteld = await _herstel_voorgangers(conn, werkgebied_id, begrip_id, actor, db.utcnow())
        await wis_begrippen(conn, [begrip_id])
        await werkgebied_audit(conn, werkgebied_id, actor, "begrip-verwijderd",
                               {"begrip_id": begrip_id, "naam": (row.inhoud or {}).get("naam", ""),
                                "begrip_revisie": row.revisie, "hersteld": hersteld})
    return {"verwijderd": begrip_id, "hersteld": hersteld}


#: Elke tabel met een `begrip_id`: wat `wis_begrippen` opruimt (de relaties via `van_begrip`/`naar_begrip`,
#: de groepen houden hun uitkomst en verliezen alleen de verwijzing). `tests/test_werkgebied_verwijderen.py`
#: bewaakt dat een nieuwe tabel met die kolom hier staat.
BEGRIP_TABELLEN = ("begrip_revisies", "begrip_koppelingen", "begrip_voorstellen", "begrip_kaartruns", "betekenisgroepen",
                   "werkgebied_begrippen")


async def wis_begrippen(conn, ids: list[str]) -> None:
    t = db.metadata.tables
    r, k = db.begrip_relaties, db.werkgebied_deelvraag_koppelingen
    await conn.execute(delete(r).where(r.c.van_begrip.in_(ids) | r.c.naar_begrip.in_(ids)))
    await conn.execute(delete(k).where(k.c.soort == "begrip", k.c.doel_id.in_(ids)))
    for naam in BEGRIP_TABELLEN:
        if naam == "betekenisgroepen":
            await conn.execute(update(t[naam]).where(t[naam].c.begrip_id.in_(ids)).values(begrip_id=None))
        else:
            await conn.execute(delete(t[naam]).where(t[naam].c.begrip_id.in_(ids)))
    await conn.execute(delete(db.begrippen).where(db.begrippen.c.id.in_(ids)))


async def _herstel_voorgangers(conn, werkgebied_id: str | None, begrip_id: str, actor: str, nu) -> list[str]:
    """Een verwijderd begrip neemt zijn relaties mee; was het de opvolger van een vervangen begrip (fase
    F2), dan krijgt dat zijn vorige status terug – met een eigen revisie, zodat de historie het zegt. Met `None` een
    generiek begrip: zijn relaties staan in meer werkgebieden."""
    r, b = db.begrip_relaties, db.begrippen
    q = select(r).where(r.c.verwijderd.is_(None), (r.c.van_begrip == begrip_id) | (r.c.naar_begrip == begrip_id))
    if werkgebied_id is not None:
        q = q.where(r.c.werkgebied_id == werkgebied_id)
    rels = (await conn.execute(q)).all()
    hersteld = []
    for x in rels:
        await conn.execute(update(r).where(r.c.id == x.id).values(verwijderd=nu))
        if x.type != "opvolging" or x.naar_begrip != begrip_id:
            continue
        oud = (await conn.execute(select(b).where(b.c.id == x.van_begrip)
                                  .with_for_update())).first()
        if oud is None or oud.status != "vervangen":
            continue
        status = x.bewijs.get("vorige_status") or "concept"
        await conn.execute(update(b).where(b.c.id == oud.id).values(status=status, revisie=oud.revisie + 1, gewijzigd=nu))
        await _revisieregel(conn, oud.id, oud.revisie + 1, "begrip-hersteld", {"opvolger": begrip_id}, status,
                            oud.inhoud, actor, nu)
        for wid in ([werkgebied_id] if werkgebied_id is not None else [x.werkgebied_id] if x.werkgebied_id
                    else await _gebruikers(conn, oud.id)):
            await werkgebied_audit(conn, wid, actor, "begrip-hersteld",
                                   {"begrip_id": oud.id, "begrip_revisie": oud.revisie + 1, "opvolger": begrip_id})
        hersteld.append(oud.id)
    return hersteld


async def koppel(werkgebied: dict, begrip_id: str, invoer: KoppelInvoer, actor: str, resolve: Resolver) -> dict:
    bewijs = await bewijzen(werkgebied, invoer.element_ids, resolve)
    b = db.begrippen
    async with db.get_engine().begin() as conn:
        voor = (await conn.execute(select(b.c.status).where(b.c.id == begrip_id))).scalar()
        await koppel_in(conn, werkgebied["id"], begrip_id, invoer.verwachte_revisie, bewijs, invoer.rol.value,
                        invoer.motivatie, actor, "akkoord" if invoer.akkoord else "open")
        if invoer.akkoord and voor == "geaccordeerd":
            # Het begrip was geaccordeerd en de jurist keurde de nieuwe passages goed: opnieuw accorderen als de poort
            # het toelaat. Mag het niet, dan blijft het een concept en noemt de poort wat er openstaat.
            nu = (await conn.execute(select(b.c.revisie, b.c.werkgebied_id).where(b.c.id == begrip_id))).one()
            if nu.werkgebied_id is not None:
                await accordeer_in(conn, werkgebied["id"], begrip_id, nu.revisie,
                                   invoer.reden or "Opnieuw geaccordeerd: passages gekoppeld en beoordeeld.", actor)
    return koppelstand(await haal(werkgebied["id"], begrip_id))


async def koppel_in(conn, werkgebied_id: str, begrip_id: str, verwacht: int, bewijs: dict[str, dict], rol: str,
                    motivatie: str, actor: str, beoordeling: str = "open") -> list[str]:
    detail: dict[str, Any] = {"rol": rol, **({"beoordeling": beoordeling} if beoordeling != "open" else {})}
    async with _gewijzigd_in(conn, werkgebied_id, begrip_id, verwacht, actor, "begrip-gekoppeld",
                             detail, passage=True) as (_, __, stand):
        nieuw = await _koppel(conn, werkgebied_id, begrip_id, bewijs, rol, motivatie, actor, beoordeling)
        detail["element_ids"] = nieuw
        stand["geen_wijziging"] = not nieuw
    return nieuw


async def wijzig_koppeling(werkgebied_id: str, begrip_id: str, koppeling_id: str, w: KoppelWijziging,
                           actor: str) -> dict:
    k = db.begrip_koppelingen
    gevraagd = {f: (v.value if hasattr(v, "value") else v) for f in ("rol", "motivatie", "beoordeling")
                if (v := getattr(w, f)) is not None}
    # `_gewijzigd` leest `detail` pas na het blok: wat er echt verandert is pas onder het slot bekend.
    detail: dict = {"koppeling": koppeling_id}
    async with _gewijzigd(werkgebied_id, begrip_id, w.verwachte_revisie, actor, "koppeling-gewijzigd",
                          detail, passage=True) as (conn, begrip, stand):
        row = (await conn.execute(select(k).where(k.c.id == koppeling_id, k.c.begrip_id == begrip_id,
                                                  k.c.werkgebied_id == werkgebied_id,
                                                  k.c.verwijderd.is_(None)))).first()
        if row is None:
            raise HTTPException(404, "Koppeling bestaat niet.")
        if w.motivatie_aanvullen and gevraagd.get("motivatie") and row.motivatie:
            # Aanvullen, niet vervangen: de motivatie van de vorige beoordelaar blijft staan (Termijnen e2e, 20 nov 2026).
            gevraagd["motivatie"] = f"{row.motivatie}\n{actor}: {gevraagd['motivatie']}"[:4000]
        velden = {f: v for f, v in gevraagd.items() if getattr(row, f) != v}
        detail["velden"] = sorted(velden)
        if "motivatie" in velden and row.motivatie:
            detail["motivatie_voor"] = row.motivatie            # wat vervangen wordt, staat in de audit
        if "beoordeling" in velden:
            detail["beoordeling"] = velden["beoordeling"]
        if "rol" in velden:
            # Dezelfde regels als bij koppelen: per begrip één koppeling per element en rol, `afgeleid` alleen op
            # een afleidingsregel, en hooguit één primaire duiding per element.
            if velden["rol"] == "afgeleid":
                toets_afgeleid([row.bewijs])
            dubbel = (await conn.execute(select(k.c.id).where(
                k.c.begrip_id == begrip_id, k.c.element_id == row.element_id, k.c.rol == velden["rol"],
                k.c.verwijderd.is_(None)))).first()
            if dubbel is not None:
                raise HTTPException(409, {"fout": "al_gekoppeld", "melding": "Deze passage staat al met die rol "
                                                                            "bij dit begrip."})
            if velden["rol"] == "duiding":
                await _toets_primair(conn, werkgebied_id, begrip_id, [row.element_id])
        if not velden:
            stand["geen_wijziging"] = True
        else:
            if velden.get("beoordeling") == "afgewezen" and set(velden) <= {"beoordeling", "motivatie"}:
                _blijft_geaccordeerd(begrip, stand)
            if "beoordeling" in velden:
                velden.update(beoordeeld_door=actor, beoordeeld_op=db.utcnow())
            await conn.execute(update(k).where(k.c.id == koppeling_id).values(**velden))
    return koppelstand(await haal(werkgebied_id, begrip_id))


def _blijft_geaccordeerd(begrip, stand: dict) -> None:
    """Besluit gebruiker 20 nov 2026 ("Ja, blijft geaccordeerd"): een koppeling afwijzen verandert de definitie niet, dus
    een geaccordeerd begrip blijft geaccordeerd. Valt daarmee de laatste aanduidende passage weg, dan noemen de
    aandachtspunten dat (`_aandacht_poort`): het begrip heeft dan geen grondslag meer."""
    if begrip.status == "geaccordeerd":
        stand["status"] = "geaccordeerd"


async def beoordeel_koppelingen(werkgebied_id: str, begrip_id: str, w: KoppelBeoordelingen, actor: str) -> dict:
    """Dezelfde beoordeling op meer koppelingen, in één revisie. Wat er al zo staat, telt niet mee."""
    k = db.begrip_koppelingen
    beoordeling = w.beoordeling.value
    detail: dict = {"velden": ["beoordeling"], "beoordeling": beoordeling}
    async with _gewijzigd(werkgebied_id, begrip_id, w.verwachte_revisie, actor, "koppeling-gewijzigd",
                          detail, passage=True) as (conn, begrip, stand):
        if beoordeling == "afgewezen":
            _blijft_geaccordeerd(begrip, stand)
        rijen = {r.id: r for r in (await conn.execute(select(k).where(
            k.c.id.in_(w.koppeling_ids), k.c.begrip_id == begrip_id, k.c.werkgebied_id == werkgebied_id,
            k.c.verwijderd.is_(None)))).all()}
        if onbekend := [i for i in w.koppeling_ids if i not in rijen]:
            raise HTTPException(404, {"fout": "onbekende_koppeling", "koppeling_ids": onbekend,
                                      "melding": f"{len(onbekend)} koppeling(en) bestaan niet (meer) bij dit begrip."})
        anders = [i for i in w.koppeling_ids if rijen[i].beoordeling != beoordeling]
        detail["koppelingen"] = anders
        stand["geen_wijziging"] = not anders
        if anders:
            await conn.execute(update(k).where(k.c.id.in_(anders)).values(
                beoordeling=beoordeling, beoordeeld_door=actor, beoordeeld_op=db.utcnow()))
    return koppelstand(await haal(werkgebied_id, begrip_id))


async def _toets_primair(conn, werkgebied_id: str, begrip_id: str, element_ids: list[str]) -> None:
    """Hooguit één primaire duiding per element per werkgebied. Draait onder het werkgebiedslot."""
    k, b = db.begrip_koppelingen, db.begrippen
    elders = (await conn.execute(select(k.c.element_id, b.c.id, b.c.inhoud).join_from(k, b, k.c.begrip_id == b.c.id)
                                 .where(k.c.werkgebied_id == werkgebied_id, k.c.rol == "duiding",
                                        k.c.verwijderd.is_(None), k.c.begrip_id != begrip_id,
                                        b.c.status != "vervangen",       # een vervangen begrip houdt niets vast
                                        # Een afgewezen duiding ook niet (Termijnen e2e, 20 nov 2026: het element
                                        # kwam pas vrij als je de rol op context zette).
                                        k.c.beoordeling != "afgewezen",
                                        k.c.element_id.in_(element_ids)))).first()
    if elders is not None:
        naam = elders.inhoud.get("naam", "")
        raise HTTPException(409, {"fout": "al_primair", "element_id": elders.element_id, "begrip_id": elders.id,
                                  "begrip_naam": naam,
                                  "melding": f"Dit element duidt al het begrip \"{naam}\" aan. Koppel het hier "
                                             f"als definitie of context, of wijzig het daar."})


async def ontkoppel(werkgebied_id: str, begrip_id: str, koppeling_id: str, verwacht: int, actor: str) -> dict:
    k = db.begrip_koppelingen
    async with _gewijzigd(werkgebied_id, begrip_id, verwacht, actor, "koppeling-verwijderd",
                          {"koppeling": koppeling_id}, passage=True) as (conn, _, __):
        row = (await conn.execute(select(k.c.id).where(k.c.id == koppeling_id, k.c.begrip_id == begrip_id,
                                                       k.c.werkgebied_id == werkgebied_id,
                                                       k.c.verwijderd.is_(None)))).first()
        if row is None:
            raise HTTPException(404, "Koppeling bestaat niet.")
        await conn.execute(update(k).where(k.c.id == koppeling_id).values(verwijderd=db.utcnow()))
        await toets_passage(conn, begrip_id)
    return koppelstand(await haal(werkgebied_id, begrip_id))


async def accordeer(werkgebied_id: str | None, begrip_id: str, verwacht: int, reden: str, actor: str) -> dict:
    async with db.get_engine().begin() as conn:
        p = await accordeer_in(conn, werkgebied_id, begrip_id, verwacht, reden, actor)
    if not p["mag"]:
        raise HTTPException(409, {"fout": "poort", "redenen": p["redenen"],
                                  "melding": "Nog niet te accorderen: " + " ".join(p["redenen"])})
    return await haal(werkgebied_id, begrip_id)


async def accordeer_in(conn, werkgebied_id: str | None, begrip_id: str, verwacht: int, reden: str, actor: str) -> dict:
    """Accorderen als de poort het toelaat, binnen de transactie van de aanroeper. Mag het niet, dan
    verandert er niets en komen de redenen terug: de aanroeper beslist of dat een fout is. De reden is optioneel
    (besluit gebruiker 10 dec 2026)."""
    reden = reden.strip()
    detail = {"reden": reden}
    async with _gewijzigd_in(conn, werkgebied_id, begrip_id, verwacht, actor, "begrip-geaccordeerd",
                             detail) as (_, row, stand):
        p = poort(row.inhoud, await _koppelingen_van(conn, werkgebied_id, begrip_id))
        if not p["mag"]:
            stand["geen_wijziging"] = True
        else:
            stand["status"] = "geaccordeerd"
            stand["waarden"] = {"geaccordeerd_door": actor, "geaccordeerd_op": db.utcnow(),
                                "geaccordeerd_revisie": row.revisie + 1}
    return p


async def valideer(werkgebied_id: str | None, begrip_id: str, v: Validatie, actor: str) -> dict:
    """Valideren (V3, G6; K1 en K2): een stempel op een geaccordeerd begrip, met de hand. `waarmee` is een naspeling
    (afgerond, elke stap klopte, en ze noemt dit begrip) of een review (discipline en toelichting). Een eigen revisie en
    auditregel; de status blijft geaccordeerd. Een volgende revisie wist de stempel."""
    waarmee = v.waarmee.model_dump(mode="json")
    detail: dict = {"waarmee": waarmee}
    async with _gewijzigd(werkgebied_id, begrip_id, v.verwachte_revisie, actor, "begrip-gevalideerd",
                          detail) as (conn, row, stand):
        if row.status != "geaccordeerd":
            raise HTTPException(409, {"fout": "niet_geaccordeerd", "melding": "Alleen een geaccordeerd begrip kun je "
                                      "valideren. Accordeer het eerst."})
        if waarmee["soort"] == "naspeling":
            waarmee.update(await _naspeling_voor(conn, werkgebied_id, begrip_id, waarmee["naspeling_id"]))
        validatie = {"door": actor, "wanneer": db.utcnow().isoformat(), "waarmee": waarmee,
                     "revisie": row.revisie + 1}
        stand["status"] = "geaccordeerd"
        # De accordering blijft: de revisie die het valideren maakt, verandert de inhoud niet.
        stand["waarden"] = {"validatie": validatie, "geaccordeerd_revisie": row.revisie + 1}
    return await haal(werkgebied_id, begrip_id)


async def _naspeling_voor(conn, werkgebied_id: str | None, begrip_id: str, naspeling_id: str) -> dict:
    """De naspeling waarmee een begrip gevalideerd wordt, getoetst: afgerond, elke stap klopte (dan staat `begrippen`
    er), en dit begrip staat erin. Geeft wat de validatie over de naspeling bewaart."""
    n, s = db.scenario_naspelingen, db.scenarios
    q = select(n, s.c.nr, s.c.inhoud.label("scenario_inhoud")).join(s, s.c.id == n.c.scenario_id).where(
        n.c.id == naspeling_id)
    if werkgebied_id is not None:
        q = q.where(n.c.werkgebied_id == werkgebied_id)
    x = (await conn.execute(q)).first()
    if x is None:
        raise HTTPException(422, {"fout": "naspeling_onbekend", "melding": "Deze naspeling bestaat niet in dit werkgebied."})
    if x.afgerond is None:
        raise HTTPException(422, {"fout": "naspeling_niet_afgerond",
                                  "melding": "Deze naspeling is nog niet afgerond: niet elke stap heeft een oordeel."})
    noemt = {b.get("id") for b in (x.begrippen or [])}
    if x.begrippen is None:
        raise HTTPException(422, {"fout": "naspeling_klopt_niet",
                                  "melding": "In deze naspeling klopte niet elke stap. Valideren kan na een naspeling "
                                             "waarin alles klopte."})
    if begrip_id not in noemt:
        raise HTTPException(422, {"fout": "naspeling_noemt_begrip_niet",
                                  "melding": "Deze naspeling noemt dit begrip niet: het kwam in geen stap voor."})
    return {"werkgebied_id": x.werkgebied_id, "scenario_id": x.scenario_id, "sid": f"S{x.nr:02d}",
            "scenario": (x.scenario_inhoud or {}).get("naam", ""), "scenario_revisie": x.scenario_revisie,
            "afgerond": db.aware(x.afgerond).isoformat()}


async def _validatie_mogelijk(conn, werkgebied_id: str | None, begrip_id: str) -> list[dict]:
    """De afgeronde naspelingen waarin alles klopte en die dit begrip noemen, nieuwste eerst: de kaart toont "kan
    gevalideerd worden" (K2: een voorstel, de analist valideert zelf)."""
    n, s = db.scenario_naspelingen, db.scenarios
    q = select(n.c.id, n.c.werkgebied_id, n.c.scenario_id, n.c.afgerond, n.c.begrippen, s.c.nr,
               s.c.inhoud.label("scenario_inhoud")).join(s, s.c.id == n.c.scenario_id).where(
        n.c.afgerond.is_not(None), n.c.begrippen.is_not(None))
    if werkgebied_id is not None:
        q = q.where(n.c.werkgebied_id == werkgebied_id)
    uit = []
    for x in (await conn.execute(q.order_by(n.c.afgerond.desc(), n.c.id))).all():
        if any(b.get("id") == begrip_id for b in (x.begrippen or [])):
            uit.append({"naspeling_id": x.id, "werkgebied_id": x.werkgebied_id, "scenario_id": x.scenario_id,
                        "sid": f"S{x.nr:02d}", "scenario": (x.scenario_inhoud or {}).get("naam", ""),
                        "afgerond": db.aware(x.afgerond).isoformat()})
    return uit


# --- kenmerk van (G6, K3) -----------------------------------------------------------------------

async def toets_kenmerk_van(conn, werkgebied_id: str | None, begrip_id: str, inhoud: dict) -> None:
    """`kenmerk_van` wijst naar een ander begrip dat dit werkgebied in beeld heeft (of, bij een generiek begrip, een
    ander generiek begrip), niet naar zichzelf en niet in een kring."""
    doel = (inhoud.get("kenmerk_van") or "").strip()
    if not doel:
        return
    if doel == begrip_id:
        raise HTTPException(422, {"fout": "kenmerk_van_zelf", "melding": "Een begrip is geen kenmerk van zichzelf."})
    b = db.begrippen
    waar = b.c.werkgebied_id.is_(None) if werkgebied_id is None else in_werkgebied(werkgebied_id)
    rij = (await conn.execute(select(b.c.status).where(b.c.id == doel, waar))).first()
    if rij is None or rij.status == "vervangen":
        raise HTTPException(422, {"fout": "kenmerk_van_onbekend",
                                  "melding": "Kies een begrip uit dit werkgebied (of een generiek begrip) dat niet "
                                             "vervangen is."})
    gezien, huidig = {begrip_id}, doel
    while huidig:
        if huidig in gezien:
            raise HTTPException(409, {"fout": "kenmerk_van_kring",
                                      "melding": "Dan is het begrip via een ander begrip een kenmerk van zichzelf."})
        gezien.add(huidig)
        volgende = (await conn.execute(select(b.c.inhoud).where(b.c.id == huidig))).scalar()
        huidig = ((volgende or {}).get("kenmerk_van") or "").strip()
        if len(gezien) > 200:
            break


async def _kenmerk_voorstellen(conn, werkgebied_id: str | None, begrip: dict) -> list[dict]:
    """Het voorstel voor `kenmerk_van` (K3): een dragende passage van dit begrip is de kant *van* van een relatie *is
    kenmerk van* tussen markeringen, en de markering aan de andere kant duidt een ander begrip aan. Alleen zolang het
    veld leeg is, en niet wat de analist afwees. Niets wordt stil gevuld."""
    inhoud = begrip.get("inhoud") or {}
    if inhoud.get("kenmerk_van") or begrip.get("status") == "vervangen":
        return []
    eigen = {k["element_id"] for k in begrip.get("koppelingen") or []
             if k["rol"] in DRAGEND and k["beoordeling"] != "afgewezen"}
    if not eigen:
        return []
    naar: dict[str, str] = {}
    rel = db.annotatie_v2_relaties.c.inhoud
    # In SQL gefilterd op type en de kant *van* (review api, 8 dec 2026): de hele relatietabel lezen bij elke lezing en
    # mutatie van een begrip groeit mee met alle annotaties van alle werkgebieden.
    for (r,) in (await conn.execute(select(rel).where(rel["type"].as_string() == "kenmerk",
                                                      rel[("van", "id")].as_string().in_(sorted(eigen))))).all():
        r = r or {}
        if (r.get("type") == "kenmerk" and r.get("lifecycle") not in ("rejected", "vervangen")
                and (r.get("van") or {}).get("soort") == "element" and r["van"].get("id") in eigen
                and (r.get("naar") or {}).get("soort") == "element"):
            naar.setdefault(r["naar"]["id"], r["van"]["id"])
    if not naar:
        return []
    k, b = db.begrip_koppelingen, db.begrippen
    q = (select(k.c.begrip_id, k.c.element_id, b.c.inhoud).join(b, b.c.id == k.c.begrip_id)
         .where(k.c.element_id.in_(sorted(naar)), k.c.rol.in_(sorted(DRAGEND)), k.c.verwijderd.is_(None),
                k.c.beoordeling != "afgewezen", b.c.status != "vervangen", b.c.id != begrip["id"]))
    if werkgebied_id is not None:
        q = q.where(k.c.werkgebied_id == werkgebied_id, in_werkgebied(werkgebied_id))
    afgewezen = set(inhoud.get("kenmerk_van_afgewezen") or [])
    uit: dict[str, dict] = {}
    for x in sorted((await conn.execute(q)).all(), key=lambda x: (x.begrip_id, x.element_id)):
        if x.begrip_id not in afgewezen:
            uit.setdefault(x.begrip_id, {"begrip_id": x.begrip_id, "naam": (x.inhoud or {}).get("naam", ""),
                                         "element_id": x.element_id, "via_element_id": naar[x.element_id]})
    return sorted(uit.values(), key=lambda v: (v["naam"].casefold(), v["begrip_id"]))


async def _met_kenmerken(conn, uit: dict, werkgebied_id: str | None) -> None:
    """De kaart: de naam van `kenmerk_van`, het voorstel uit de markeringrelatie en de naspelingen waarmee het begrip
    gevalideerd kan worden."""
    doel = (uit.get("inhoud") or {}).get("kenmerk_van") or ""
    naam = (await conn.execute(select(db.begrippen.c.inhoud).where(db.begrippen.c.id == doel))).scalar() if doel else None
    uit["kenmerk_van"] = {"begrip_id": doel, "naam": (naam or {}).get("naam", "")} if doel else None
    uit["kenmerk_van_voorstellen"] = await _kenmerk_voorstellen(conn, werkgebied_id, uit)
    uit["validatie_mogelijk"] = (await _validatie_mogelijk(conn, werkgebied_id, uit["id"])
                                 if uit["status"] == "geaccordeerd" else [])


async def heropen(werkgebied_id: str | None, begrip_id: str, verwacht: int, actor: str) -> dict:
    async with _gewijzigd(werkgebied_id, begrip_id, verwacht, actor, "begrip-heropend", {}) as (_, row, stand):
        if row.status != "geaccordeerd":
            raise HTTPException(409, "Het begrip is niet geaccordeerd.")
        stand["status"] = "concept"
    return await haal(werkgebied_id, begrip_id)


# --- generieke begrippen (ADR-006) ---------------------------------------------------------------

def _term(naam: str) -> str:
    return " ".join((naam or "").casefold().split())


async def _toets_term(conn, naam: str, behalve: str) -> None:
    """Dezelfde voorkeursterm staat één keer in het generieke kader; dan is het combineren, of een andere naam."""
    b = db.begrippen
    rows = (await conn.execute(select(b.c.id, b.c.inhoud).where(
        b.c.werkgebied_id.is_(None), b.c.status != "vervangen", b.c.id != behalve))).all()
    for x in rows:
        andere = x.inhoud.get("naam", "")
        if _term(andere) == _term(naam):
            raise HTTPException(409, {"fout": "al_generiek", "begrip_id": x.id, "begrip_naam": andere,
                                      "melding": f"Er is al een generiek begrip \"{andere}\". Combineer dit begrip "
                                                 "daarmee, of geef het een onderscheidende naam."})


async def generiek_maken(werkgebied_id: str, begrip_id: str, verwacht: int, actor: str) -> dict:
    """Een geaccordeerd begrip gaat naar het generieke kader. Het id, de IRI en de passages blijven; dit werkgebied
    gebruikt het voortaan. Alleen een geaccordeerd begrip: een concept delen met andere analyses is te vroeg."""
    b, g = db.begrippen, db.werkgebied_begrippen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        row = (await conn.execute(select(b).where(b.c.id == begrip_id, b.c.werkgebied_id == werkgebied_id)
                                   .with_for_update())).first()
        if row is None:
            raise await niet_gevonden(werkgebied_id, begrip_id)
        toets_revisie(row.revisie, verwacht, "dit begrip")
        if row.status != "geaccordeerd":
            raise HTTPException(409, {"fout": "niet_geaccordeerd",
                                      "melding": "Alleen een geaccordeerd begrip kan generiek worden."})
        await _toets_term(conn, row.inhoud.get("naam", ""), begrip_id)
        nieuw, nu = row.revisie + 1, db.utcnow()
        await conn.execute(update(b).where(b.c.id == begrip_id).values(
            werkgebied_id=None, ontstaan_in=werkgebied_id, revisie=nieuw, gewijzigd=nu))
        await conn.execute(insert(g).values(id=str(uuid.uuid4()), werkgebied_id=werkgebied_id, begrip_id=begrip_id,
                                            gezien_revisie=nieuw, door=actor, op=nu))
        detail = {"werkgebied": werkgebied_id}
        await _revisieregel(conn, begrip_id, nieuw, "begrip-generiek", detail, row.status, row.inhoud, actor, nu)
        await werkgebied_audit(conn, werkgebied_id, actor, "begrip-generiek",
                               {**detail, "begrip_id": begrip_id, "begrip_revisie": nieuw})
    return await haal_generiek(begrip_id)


async def gebruik(werkgebied_id: str, begrip_id: str, actor: str) -> dict:
    """Een generiek begrip gebruiken in dit werkgebied. Idempotent; de passages koppel je daarna hier."""
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        await gebruik_in(conn, werkgebied_id, begrip_id, actor)
    return await haal(werkgebied_id, begrip_id)


async def gebruik_in(conn, werkgebied_id: str, begrip_id: str, actor: str) -> None:
    """`gebruik` onder het werkgebiedslot van de aanroeper."""
    b, g = db.begrippen, db.werkgebied_begrippen
    row = (await conn.execute(select(b).where(b.c.id == begrip_id, b.c.werkgebied_id.is_(None)))).first()
    if row is None:
        raise HTTPException(404, "Generiek begrip bestaat niet.")
    if row.status == "vervangen":
        raise HTTPException(409, {"fout": "vervangen", "melding": "Dit begrip is vervangen door een opvolger."})
    bestaand = (await conn.execute(select(g.c.id).where(g.c.werkgebied_id == werkgebied_id, g.c.begrip_id == begrip_id,
                                                        g.c.verwijderd.is_(None)))).first()
    if bestaand is not None:
        return
    await conn.execute(insert(g).values(id=str(uuid.uuid4()), werkgebied_id=werkgebied_id, begrip_id=begrip_id,
                                        gezien_revisie=row.revisie, door=actor, op=db.utcnow()))
    await werkgebied_audit(conn, werkgebied_id, actor, "begrip-gebruikt",
                           {"begrip_id": begrip_id, "naam": row.inhoud.get("naam", "")})


async def stop_gebruik(werkgebied_id: str, begrip_id: str, actor: str) -> dict:
    """Dit werkgebied gebruikt het generieke begrip niet meer. De passages van dit werkgebied gaan los; het begrip en
    de annotaties blijven."""
    g, k = db.werkgebied_begrippen, db.begrip_koppelingen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        rij = (await conn.execute(select(g.c.id).where(g.c.werkgebied_id == werkgebied_id, g.c.begrip_id == begrip_id,
                                                       g.c.verwijderd.is_(None)))).first()
        if rij is None:
            raise HTTPException(404, "Dit werkgebied gebruikt dit begrip niet.")
        nu = db.utcnow()
        await conn.execute(update(g).where(g.c.id == rij.id).values(verwijderd=nu))
        await conn.execute(update(k).where(k.c.begrip_id == begrip_id, k.c.werkgebied_id == werkgebied_id,
                                           k.c.verwijderd.is_(None)).values(verwijderd=nu))
        # Draagt dit werkgebied de laatste passages, dan kan het niet los: verwijder dan het begrip (dat mag, zolang
        # alleen dit werkgebied het gebruikt).
        status = (await conn.execute(select(db.begrippen.c.status).where(db.begrippen.c.id == begrip_id))).scalar()
        if status != "vervangen" and not await aantal_passages(conn, begrip_id):
            raise HTTPException(409, {"fout": "laatste_passage", "melding": "Dit werkgebied draagt de laatste passages "
                                      "van dit generieke begrip, en een begrip rust altijd op een annotatie. Laat het "
                                      "eerst in een ander werkgebied passages krijgen, of verwijder het begrip."})
        await werkgebied_audit(conn, werkgebied_id, actor, "begrip-niet-meer-gebruikt", {"begrip_id": begrip_id})
    return {"gestopt": begrip_id}


async def verwijder_generiek(begrip_id: str, verwacht: int, actor: str) -> dict:
    """Echt wissen, maar niet zolang twee of meer werkgebieden het begrip gebruiken: dat raakt andere analyses (409
    `in_gebruik`). Gebruikt één werkgebied het, dan gaat het gebruik mee, net als bij een lokaal begrip: dat werkgebied
    kan het niet eerst loslaten, want het draagt dan de laatste passages (`stop_gebruik`)."""
    b = db.begrippen
    async with db.get_engine().begin() as conn:
        row = (await conn.execute(select(b).where(b.c.id == begrip_id, b.c.werkgebied_id.is_(None))
                                   .with_for_update())).first()
        if row is None:
            raise HTTPException(404, "Begrip bestaat niet.")
        if row.status == "vervangen":
            raise HTTPException(409, {"fout": "vervangen", "melding": "Dit begrip is vervangen door een opvolger."})
        toets_revisie(row.revisie, verwacht, "dit begrip")
        gebruikers = await _gebruikers(conn, begrip_id)
        if len(gebruikers) > 1:
            raise HTTPException(409, {"fout": "in_gebruik", "werkgebieden": gebruikers,
                                      "melding": f"Dit begrip wordt nog in {len(gebruikers)} werkgebieden gebruikt."})
        hersteld = await _herstel_voorgangers(conn, None, begrip_id, actor, db.utcnow())
        await wis_begrippen(conn, [begrip_id])
        for wid in set(gebruikers) - {row.ontstaan_in, ""}:
            await werkgebied_audit(conn, wid, actor, "begrip-verwijderd",
                                   {"begrip_id": begrip_id, "naam": (row.inhoud or {}).get("naam", ""),
                                    "begrip_revisie": row.revisie, "hersteld": hersteld})
        if row.ontstaan_in:
            await werkgebied_audit(conn, row.ontstaan_in, actor, "begrip-verwijderd",
                                   {"begrip_id": begrip_id, "naam": (row.inhoud or {}).get("naam", ""),
                                    "begrip_revisie": row.revisie, "hersteld": hersteld})
    return {"verwijderd": begrip_id, "hersteld": hersteld}


#: Wat een werkgebied van een generiek begrip overneemt; een andere status of passage elders is geen wijziging voor hem.
INHOUD_VELDEN = ("naam", "alternatieve_termen", "definitie", "uitleg", "context", "voorbeelden")


async def generiek_veranderd(conn, werkgebied_id: str, begrip_id: str | None = None) -> list[dict]:
    """De generieke begrippen die dit werkgebied gebruikt en die veranderden sinds het ze zag, met toen en nu: de
    inhoud uit `begrip_revisies`, of de opvolger als het begrip vervangen is. Een nieuwe revisie door een passage in een
    ander werkgebied telt niet: de inhoud bleef gelijk."""
    g, b, r, rel = db.werkgebied_begrippen, db.begrippen, db.begrip_revisies, db.begrip_relaties
    q = (select(g.c.gezien_revisie, b).join_from(g, b, g.c.begrip_id == b.c.id)
         .where(g.c.werkgebied_id == werkgebied_id, g.c.verwijderd.is_(None),
                b.c.werkgebied_id.is_(None)).order_by(b.c.aangemaakt, b.c.id))
    if begrip_id:
        q = q.where(b.c.id == begrip_id)
    uit = []
    rijen = (await conn.execute(q)).all()
    # Eén query voor alle revisies die het werkgebied zag, niet één per begrip.
    paren = sorted({(x.id, x.gezien_revisie) for x in rijen})
    gezien = {(y.begrip_id, y.revisie): y.inhoud for y in (await conn.execute(
        select(r.c.begrip_id, r.c.revisie, r.c.inhoud).where(tuple_(r.c.begrip_id, r.c.revisie).in_(paren)))).all()} \
        if paren else {}
    for x in rijen:
        toen = gezien.get((x.id, x.gezien_revisie))
        toen, nu = slank(toen or {}), slank(x.inhoud)
        # De startmigratie haalde de slotpunt alleen uit de huidige inhoud, niet uit de revisies: een punt telt niet.
        toen["definitie"] = zonder_slotpunt(toen.get("definitie") or "")
        velden = [v for v in INHOUD_VELDEN if (toen.get(v) or None) != (nu.get(v) or None)]
        opvolger = None
        if x.status == "vervangen":
            o = (await conn.execute(select(rel.c.naar_begrip, rel.c.toelichting).where(
                rel.c.van_begrip == x.id, rel.c.type == "opvolging", rel.c.verwijderd.is_(None),
                rel.c.werkgebied_id.is_(None)))).first()
            if o is not None:
                naam = (await conn.execute(select(b.c.inhoud).where(b.c.id == o.naar_begrip))).scalar() or {}
                opvolger = {"begrip_id": o.naar_begrip, "naam": naam.get("naam", ""), "reden": o.toelichting}
        if velden or opvolger:
            uit.append({"begrip_id": x.id, "naam": nu.get("naam", ""), "revisie": x.revisie, "status": x.status,
                        "gezien_revisie": x.gezien_revisie, "velden": velden, "opvolger": opvolger,
                        "toen": {v: toen.get(v) for v in velden}, "nu": {v: nu.get(v) for v in velden}})
    return uit


async def bevestig_gebruik(werkgebied_id: str, begrip_id: str, actor: str) -> dict:
    """Het begrip klopt nog voor dit werkgebied: de stand van nu is wat het zag."""
    g, b = db.werkgebied_begrippen, db.begrippen
    async with db.get_engine().begin() as conn:
        await werkgebied_rij(conn, werkgebied_id, slot=True)
        rij = (await conn.execute(select(g.c.id).where(g.c.werkgebied_id == werkgebied_id, g.c.begrip_id == begrip_id,
                                                       g.c.verwijderd.is_(None)))).first()
        if rij is None:
            raise HTTPException(404, "Dit werkgebied gebruikt dit begrip niet.")
        revisie = (await conn.execute(select(b.c.revisie).where(b.c.id == begrip_id))).scalar()
        await conn.execute(update(g).where(g.c.id == rij.id).values(gezien_revisie=revisie))
        await werkgebied_audit(conn, werkgebied_id, actor, "begrip-generiek-bevestigd",
                               {"begrip_id": begrip_id, "begrip_revisie": revisie})
    return await haal(werkgebied_id, begrip_id)


# --- export ------------------------------------------------------------------------------------

EXPORT_SCHEMA = "begrippen-export-v1"
# Nieuwe kolommen komen achteraan, zodat wie de export al inleest niet breekt.
_KOLOMMEN = ["begrip_iri", "begrip", "status", "revisie", "definitie", "definitie_herkomst", "context",
             "alternatieve_termen", "rol", "beoordeling", "actualiteit", "annotatie_beoordeeld",
             "passage", "klasse_passage", "vindplaats", "bron_iri", "element_id", "motivatie", "definitie_door",
             # G6: achteraan, zodat de bestaande kolommen hun plek houden.
             "kenmerk_van", "interpretatiebronnen", "gevalideerd_op", "gevalideerd_met"]


def interpretatiebron_tekst(ib: dict) -> str:
    """Eén interpretatiebron als korte regel: soort, vindplaats, (instantie, onherroepelijk) en duiding."""
    delen = [ib.get("soort", ""), ib.get("vindplaats", "")]
    if ib.get("instantie"):
        delen.append(ib["instantie"])
    if ib.get("onherroepelijk"):
        delen.append("onherroepelijk: " + ib["onherroepelijk"])
    tekst = ", ".join(d for d in delen if d)
    return f"{tekst} – {ib['duiding']}" if ib.get("duiding") else tekst


def validatie_tekst(v: dict | None) -> str:
    """Waarmee een begrip gevalideerd is, in één regel; leeg zonder validatie."""
    if not v:
        return ""
    w = v.get("waarmee") or {}
    if w.get("soort") == "naspeling":
        return f"naspeling van scenario {w.get('sid') or w.get('scenario_id', '')}".strip()
    if w.get("soort") == "review":
        return f"review ({w.get('discipline', '')})"
    return w.get("soort", "")


def _kenmerk_cellen(b: dict) -> list[str]:
    i, v = b["inhoud"], b.get("validatie")
    kv = b.get("kenmerk_van")
    return [(kv or {}).get("naam", "") if isinstance(kv, dict) else (i.get("kenmerk_van") or ""),
            "; ".join(interpretatiebron_tekst(x) for x in i.get("interpretatiebronnen") or []),
            (v or {}).get("wanneer", ""), validatie_tekst(v)]


async def export(werkgebied_id: str, actor: str) -> dict:
    wg = (await _lees_werkgebied(werkgebied_id))
    begrippen = [await haal(werkgebied_id, b["id"]) for b in await lijst(werkgebied_id)]
    return {"schema": EXPORT_SCHEMA, "kader_iri": kader_iri(werkgebied_id),
            "werkgebied": {"id": wg.id, "naam": wg.naam, "analysevraag": wg.analysevraag},
            "export": {"actor": actor, "op": db.utcnow().isoformat()},
            "toelichting": "Begrippen zijn analyse-uitkomsten van dit werkgebied, geen wettelijke definities.",
            "begrippen": begrippen}


async def _lees_werkgebied(werkgebied_id: str):
    async with db.get_engine().connect() as conn:
        return await werkgebied_rij(conn, werkgebied_id)


def json_export(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2).encode()


def csv_export(data: dict) -> bytes:
    """Eén rij per koppeling, zodat elke passage een eigen vindplaats heeft; een begrip zonder
    koppelingen krijgt één rij zonder passage."""
    tekst = io.StringIO()
    w = csv.writer(tekst)
    w.writerow(_KOLOMMEN)
    for b in data["begrippen"]:
        i = b["inhoud"]
        kop = [b["iri"], i["naam"], b["status"], b["revisie"], i.get("definitie", ""),
               i.get("definitie_herkomst") or "", i.get("context", ""),
               "; ".join(i.get("alternatieve_termen", []))]
        staart = [i.get("definitie_door") or "", *_kenmerk_cellen(b)]
        if not b["koppelingen"]:
            w.writerow([cel(v) for v in kop] + [""] * (len(_KOLOMMEN) - len(kop) - len(staart))
                       + [cel(v) for v in staart])
        for k in b["koppelingen"]:
            bron = k["bewijs"].get("ankers", [{}])[0].get("bron_iri", "") if k["bewijs"].get("ankers") \
                else k["bewijs"].get("eigenaar_iri", "")
            w.writerow([cel(v) for v in kop + [
                k["rol"], k["beoordeling"], k["actualiteit"], "ja" if k["annotatie_beoordeeld"] else "nee",
                k["bewijs"].get("tekst", ""), k["bewijs"].get("klasse", ""), k["bewijs"].get("vindplaats", ""),
                bron, k["element_id"], k["motivatie"], *staart]])
    return tekst.getvalue().encode("utf-8-sig")


async def afgeleide_begrippen(element_ids: set[str]) -> dict[str, dict]:
    """Per markering (een afleidingsregel) het begrip dat er met de rol `afgeleid` op rust, over alle werkgebieden: de
    uitvoer van die regel is dan vastgelegd als tussenresultaat (M01 §2.2.2). Alleen een geldende koppeling (niet
    verwijderd, niet afgewezen) aan een begrip dat niet vervangen is. Alleen lezen; voor de maat per bepaling."""
    if not element_ids:
        return {}
    k, b = db.begrip_koppelingen, db.begrippen
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(k.c.element_id, k.c.begrip_id, k.c.werkgebied_id, b.c.inhoud)
                                   .join(b, b.c.id == k.c.begrip_id)
                                   .where(k.c.element_id.in_(sorted(element_ids)), k.c.rol == "afgeleid",
                                          k.c.verwijderd.is_(None), k.c.beoordeling != "afgewezen",
                                          b.c.status != "vervangen"))).all()
    uit: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: (r.element_id, r.begrip_id)):
        uit.setdefault(r.element_id, {"begrip_id": r.begrip_id, "werkgebied_id": r.werkgebied_id,
                                      "naam": (r.inhoud or {}).get("naam", "")})
    return uit
