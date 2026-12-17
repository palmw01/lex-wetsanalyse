"""De wetsverwijzingen in een document (plan kennis-retrieval, X1a): *noemt*, door code, bij het verwerken.

Na de extractie herkent de api in elke pagina of elk blok, in elke scope, welke bepalingen en regelingen de tekst noemt
(`bronmodel.wetsverwijzingen`: de vormen van de importer en van graph-qa, geen tweede herkenning). Per verwijzing komt
er een rij in `document_verwijzingen`, bij de chunk waarin ze begint (KR2): offsets, bronnode en status. Geen model, en
Lex ziet ze in zijn documenttools (X1b): per treffer of pagina de bepalingen die de passage noemt (`noemt_bij`), en
vanaf een bepaling de passages die haar noemen (`passages_die_noemen`).

De status zegt wat de graaf van de bronnode weet:

- `in_graaf`: de regeling staat in de graaf en het artikel (of lid) ook;
- `buiten_graaf`: het BWB-id is bekend, maar de regeling staat niet in de graaf;
- `vervallen`: het artikel staat in de graaf met de status vervallen (KR4: melden, niet weigeren);
- `niet_in_regeling`: de regeling staat in de graaf, maar dit artikel niet: vernummerd, of vervallen en uit de tekst
  geschrapt (X1c). Geen bronnode (er is er geen), wel het BWB-id en het artikelnummer;
- `onbekend`: de regeling is niet te bepalen, of de graaf kent dit artikel van die regeling niet;
- `afgeleid`: de verwijzing noemt geen regeling, maar de titel of de kop van het document precies één, en de graaf kent
  het artikel daarin.

Een lid dat de graaf niet kent, wijst naar zijn artikel: dat is minder precies, niet verkeerd. Zonder graaf herkent de
api niets (een BWB-id zonder graaf zegt niets over de status): het document houdt `verwijzingen_versie` 0 en de
bewaartaak probeert het later opnieuw (`herken_open`). Herkennen is idempotent: de rijen van een document worden
vervangen.

**Na een graafimport opnieuw toetsen (X1c).** Een artikel kan na een import vervallen of vernummerd zijn. De api toetst
daarom in de bewaartaak, niet op verzoek: elk document onthoudt tegen welke stand van de graaf het getoetst is
(`documenten.verwijzingen_graaf`, een hash over de regelingen en hun toestand-URL), en `herken_open` neemt ook de
documenten waarvan die stand afwijkt. Zo is het signaal er voor Lex en in *Beheer › Kennisbank* zonder dat iemand op
een knop drukt, en kost het niets zolang de graaf niet verandert (de graafwacht zet na verlies dezelfde toestanden terug,
dus dezelfde hash). Op verzoek toetsen zou bij elke zoekvraag een graafvraag kosten, en de telling in het beheer pas
kloppen als iemand ging kijken.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote

import httpx
from bronmodel.wetsverwijzingen import (AFGELEID, ARTIKEL, BUITEN_GRAAF, IN_GRAAF, NIET_IN_REGELING, STATUSSEN,
                                        VERVALLEN, Knopen, Namen, Regeling, Wetsverwijzing, herken, knoopstanden_query,
                                        met_context, regeling_uit, te_vragen, toestand)
from sqlalchemy import delete, insert, select, update

from . import db
from .graaf_client import sparql_select

logger = logging.getLogger("wetsanalyse.documenten")

#: Een hogere versie laat de bewaartaak de verwijzingen van elk document opnieuw herkennen. 3: de vindplaats van een
#: beleidsregel ("divisie 25", "Leidraad Invordering 2008, artikel 25") en een divisie op haar `id:`-knoop.
VERSIE = 3
#: Zo lang geldt de lijst regelingen uit de graaf in dit proces (een herimport verandert hem zelden).
GELDIG_S = 600.0
#: Zoveel bronnodes per graafvraag.
PER_VRAAG = 200
#: Zoveel documenten per ronde van de bewaartaak.
PER_RONDE = 20
#: Een verwijzing die niet meer klopt (X1c, KR4: melden, niet weigeren): Lex noemt haar als leemte, de beheerder ziet de
#: telling per stuk.
KLOPT_NIET = (VERVALLEN, NIET_IN_REGELING)
#: Wat een toolresultaat een *noemt* noemt: een verwijzing met een bronnode, of een die niet meer klopt.
MET_BETEKENIS = (IN_GRAAF, BUITEN_GRAAF, VERVALLEN, NIET_IN_REGELING, AFGELEID)
#: Zoveel verwijzingen per chunk of pagina geeft de api hoogstens (graph-qa toont er minder).
MAX_NOEMT = 12
#: Zoveel passages geeft `passages_die_noemen` hoogstens.
MAX_PASSAGES = 20
_PREFIX = "PREFIX bwb: <urn:bwb-ns:>\n"


@dataclass(frozen=True)
class Graafstand:
    """Wat de herkenning van de graaf nodig heeft: de namen van de regelingen en welke erin staan."""

    namen: Namen
    regelingen: frozenset[str]
    #: Een hash over de regelingen en hun toestand: verandert na een import die een regeling raakt (X1c).
    versie: str = ""


_cache: dict[str, Any] = {}


def _regelingen_query() -> str:
    return _PREFIX + (
        "SELECT ?r (SAMPLE(?c) AS ?citeertitel) (GROUP_CONCAT(DISTINCT ?a; separator=\"|\") AS ?afkortingen) "
        "(SAMPLE(?t) AS ?toestand) WHERE { ?r a bwb:Regeling . OPTIONAL { ?r bwb:citeertitel ?c } "
        "OPTIONAL { ?r bwb:afkorting ?a } OPTIONAL { ?r bwb:toestandUrl ?t } } GROUP BY ?r")


def graafstand_uit(rijen: Iterable[dict[str, str]]) -> Graafstand:
    rijen = [r for r in rijen if (r.get("r") or "").startswith("urn:bwb:BWB")]
    regelingen = [Regeling(r["r"].removeprefix("urn:bwb:"), r.get("citeertitel") or "",
                           tuple(a for a in (r.get("afkortingen") or "").split("|") if a)) for r in rijen]
    toestanden = sorted(f"{r['r']}|{r.get('toestand') or ''}" for r in rijen)
    versie = hashlib.sha256("\n".join(toestanden).encode()).hexdigest()[:32]
    return Graafstand(Namen(regelingen), frozenset(r.bwb_id for r in regelingen), versie)


async def graafstand(client: httpx.AsyncClient) -> Graafstand:
    """De regelingen in de graaf, per proces `GELDIG_S` bewaard."""
    if (stand := _cache.get("stand")) and time.monotonic() - _cache["op"] < GELDIG_S:
        return stand
    # Duizenden regelingen met hun namen: het opbouwen is rekenwerk, buiten de event loop (AD3).
    stand = await asyncio.to_thread(graafstand_uit, await sparql_select(client, _regelingen_query()))
    if not stand.regelingen:
        raise ConnectionError("De graaf heeft geen regelingen")
    _cache.update(stand=stand, op=time.monotonic())
    return stand


async def knoopstanden(client: httpx.AsyncClient, iris: Iterable[str]) -> Knopen:
    """Per bronnode die de graaf kent zijn `bwb:status` (leeg als hij er geen heeft); een onbekende iri ontbreekt. Een
    divisie met een decimaal nummer draagt haar echte knoop in `Knopen.echt`."""
    rijen = [r for query in knoopstanden_query(iris, PER_VRAAG) for r in await sparql_select(client, query)]
    return Knopen.uit(rijen)


def status_van(v: Wetsverwijzing, stand: Graafstand, knopen: Knopen | dict[str, str]) -> tuple[str, str, str]:
    """(status, bronnode, graafstatus) van één verwijzing (`bronmodel.wetsverwijzingen.toestand`)."""
    return toestand(v, stand.regelingen, knopen)


@dataclass(frozen=True)
class Pagina:
    nummer: int
    tekst: str
    kop: str | None
    chunks: tuple[tuple[int, int], ...]


def herken_paginas(titel: str, paginas: list[Pagina], namen: Namen) -> list[tuple[Pagina, Wetsverwijzing, int]]:
    """Per pagina de verwijzingen met de chunk waarin ze beginnen. Een verwijzing buiten elke chunk (in een kop- of
    voetregel die het masker wegliet) telt niet: die staat op elke pagina en is geen inhoud."""
    titelregeling = regeling_uit([titel], namen)
    uit = []
    for p in paginas:
        context = titelregeling or regeling_uit([p.kop], namen)
        for v in met_context(herken(p.tekst, namen), context):
            chunk = next((s for s, e in p.chunks if s <= v.start < e), None)
            if chunk is not None:
                uit.append((p, v, chunk))
    return uit


async def _lees(conn, document_id: str) -> tuple[str, list[Pagina]] | None:
    d = db.documenten.c
    titel = (await conn.execute(select(d.titel).where(d.id == document_id))).scalar()
    if titel is None:
        return None
    p, c = db.document_paginas.c, db.document_chunks.c
    per_pagina: dict[int, list[tuple[int, int]]] = {}
    for r in await conn.execute(select(c.pagina, c.start, c.eind).where(c.document_id == document_id)):
        per_pagina.setdefault(r.pagina, []).append((r.start, r.eind))
    rijen = (await conn.execute(select(p.nummer, p.tekst, p.soort).where(p.document_id == document_id)
                                .order_by(p.nummer))).all()
    from .documenten_store import koppen  # hier: documenten_store roept deze module aan na het verwerken

    soorten = [r.soort for r in rijen]
    per_kop = koppen([r.tekst for r in rijen], soorten if any(soorten) else None)
    return titel, [Pagina(r.nummer, r.tekst, kop, tuple(sorted(per_pagina.get(r.nummer, []))))
                   for r, kop in zip(rijen, per_kop, strict=True)]


async def leg_vast(document_id: str, client: httpx.AsyncClient | None = None) -> int | None:
    """Herken de verwijzingen van één document en zet ze in `document_verwijzingen` (de vorige gaan weg). Geeft het
    aantal, of None als de graaf niet te bereiken is: dan blijft alles staan en volgt een nieuwe poging."""
    engine = db.get_engine()
    async with engine.connect() as conn:
        gelezen = await _lees(conn, document_id)
    if gelezen is None:
        return None
    titel, paginas = gelezen
    try:
        async with (httpx.AsyncClient(timeout=30) if client is None else _zelfde(client)) as c:
            stand = await graafstand(c)
            gevonden = await asyncio.to_thread(herken_paginas, titel, paginas, stand.namen)
            knopen = await knoopstanden(c, te_vragen(v for _, v, _ in gevonden))
    except (ConnectionError, httpx.HTTPError, KeyError, ValueError):
        logger.warning("document_verwijzingen_graaf_weg", extra={"categorie": "documenten", "document_id": document_id})
        return None
    rijen = []
    for p, v, chunk in gevonden:
        status, bron, graafstatus = status_van(v, stand, knopen)
        rijen.append({"document_id": document_id, "pagina": p.nummer, "start": v.start, "eind": v.eind,
                      "chunk_start": chunk, "soort": v.soort, "naam": v.naam[:300], "bwb_id": v.bwb_id,
                      "artikel": v.artikel[:32], "lid": v.lid[:16], "bron_iri": bron, "status": status,
                      "graafstatus": graafstatus})
    d = db.documenten.c
    async with engine.begin() as conn:
        # Alleen een document dat nog inhoud heeft: een verwijderd of geweigerd document krijgt geen rijen terug.
        status = (await conn.execute(select(d.status).where(d.id == document_id).with_for_update())).scalar()
        if status not in ("klaar", "ingetrokken"):
            return None
        await conn.execute(delete(db.document_verwijzingen).where(db.document_verwijzingen.c.document_id == document_id))
        if rijen:
            await conn.execute(insert(db.document_verwijzingen), rijen)
        await conn.execute(update(db.documenten).where(d.id == document_id).values(
            verwijzingen_versie=VERSIE, verwijzingen_graaf=stand.versie))
    logger.info("document_verwijzingen_herkend", extra={
        "categorie": "documenten", "document_id": document_id, "aantal": len(rijen),
        **{f"status_{s}": sum(1 for r in rijen if r["status"] == s) for s in STATUSSEN}})
    return len(rijen)


class _zelfde:
    """Een meegegeven client als context, zonder hem te sluiten."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def __aenter__(self) -> httpx.AsyncClient:
        return self.client

    async def __aexit__(self, *_: object) -> None:
        return None


async def herken_open(limiet: int = PER_RONDE) -> int:
    """De documenten met een oudere versie van de verwijzingen opnieuw (ook wat bij het verwerken de graaf niet bereikte),
    en die getoetst zijn tegen een andere stand van de graaf (X1c: na een import kan een artikel vervallen of vernummerd
    zijn). Geeft hoeveel er lukten; 0 als er niets is, of als de graaf weg is (dan de volgende ronde)."""
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            versie = (await graafstand(c)).versie
    except (ConnectionError, httpx.HTTPError, KeyError, ValueError):
        return 0
    d = db.documenten.c
    mislukt = mislukt_merk(versie)
    async with db.get_engine().connect() as conn:
        ids = list((await conn.execute(select(d.id).where(
            d.status.in_(("klaar", "ingetrokken")),
            (d.verwijzingen_versie < VERSIE) | (d.verwijzingen_graaf != versie),
            d.verwijzingen_graaf != mislukt).order_by(d.id).limit(limiet))).scalars())
    verwerkt = 0
    for document_id in ids:
        try:
            if await leg_vast(document_id) is None:
                break
        except Exception:  # noqa: BLE001 – één document houdt de rest niet tegen (AD4)
            logger.exception("document_verwijzingen_mislukt", extra={"categorie": "documenten",
                                                                     "document_id": document_id})
            await _markeer_mislukt(document_id, mislukt)
        verwerkt += 1
    return verwerkt


def mislukt_merk(versie: str) -> str:
    """De graafstand van een document waarbij het herkennen tegen deze stand een fout gaf (AD4): het komt pas terug na
    een andere stand van de graaf, zodat de bewaartaak er niet elke ronde op vastloopt. `verwijzingen_versie` blijft
    staan, dus het telt niet als getoetst."""
    return ("!" + versie)[:32]


async def _markeer_mislukt(document_id: str, merk: str) -> None:
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.documenten).where(db.documenten.c.id == document_id).values(
            verwijzingen_graaf=merk))


async def van_document(document_id: str) -> list[dict[str, Any]]:
    """De verwijzingen van één document, in volgorde (voor de meting en later voor de tools van X1b)."""
    v = db.document_verwijzingen.c
    async with db.get_engine().connect() as conn:
        rijen = await conn.execute(select(db.document_verwijzingen).where(v.document_id == document_id)
                                   .order_by(v.pagina, v.start))
        return [dict(r._mapping) for r in rijen]


# --- lezen voor Lex (X1b, X1c) --------------------------------------------------------------------------------------

def label(rij: Any) -> str:
    """"artikel 25, lid 3 Invorderingswet 1990", zoals de tekst de regeling schrijft; een regeling bij naam: die naam."""
    if rij["soort"] != ARTIKEL:
        return rij["naam"] or rij["bwb_id"]
    plek = f"artikel {rij['artikel']}" + (f", lid {rij['lid']}" if rij["lid"] else "")
    return f"{plek} {rij['naam']}".strip()


def noemt_item(rij: Any) -> dict[str, Any]:
    """Eén genoemde bepaling voor een toolresultaat: de bronnode, het label en de status. Een verwijzing die niet meer
    klopt, draagt `klopt_niet` (X1c); bij `niet_in_regeling` is er geen bronnode, dan staat de regeling erbij."""
    uit: dict[str, Any] = {"label": label(rij), "status": rij["status"]}
    if rij["bron_iri"]:
        uit["bepaling"] = rij["bron_iri"]
    elif rij["bwb_id"]:
        uit["regeling"] = f"urn:bwb:{rij['bwb_id']}"
    if rij["status"] in KLOPT_NIET:
        uit["klopt_niet"] = True
    return uit


def _noemt_lijst(rijen: Iterable[Any]) -> list[dict[str, Any]]:
    """De genoemde bepalingen in volgorde van de tekst, elk één keer, hoogstens `MAX_NOEMT`; wat niet meer klopt gaat
    voor, zodat het signaal nooit wegvalt."""
    gezien: set[tuple[str, str]] = set()
    uit = []
    for r in rijen:
        item = noemt_item(r)
        sleutel = (item.get("bepaling") or item.get("regeling") or "", item["label"])
        if sleutel not in gezien:
            gezien.add(sleutel)
            uit.append(item)
    uit.sort(key=lambda i: not i.get("klopt_niet"))
    return uit[:MAX_NOEMT]


def _met_betekenis():
    v = db.document_verwijzingen.c
    return v.status.in_(MET_BETEKENIS)


async def noemt_per_chunk(conn, document_ids: Iterable[str]) -> dict[tuple[str, int, int], list[dict[str, Any]]]:
    """Per (document, pagina, chunk-start) de genoemde bepalingen (X1b), voor de treffers van een zoekvraag."""
    ids = sorted(set(document_ids))
    if not ids:
        return {}
    v = db.document_verwijzingen.c
    rijen = (await conn.execute(select(db.document_verwijzingen).where(v.document_id.in_(ids), _met_betekenis())
                                .order_by(v.document_id, v.pagina, v.start))).mappings().all()
    per: dict[tuple[str, int, int], list[Any]] = {}
    for r in rijen:
        per.setdefault((r["document_id"], r["pagina"], r["chunk_start"]), []).append(r)
    return {k: _noemt_lijst(lijst) for k, lijst in per.items()}


async def noemt_per_pagina(conn, document_id: str, van: int, tot: int) -> dict[int, list[dict[str, Any]]]:
    """Per pagina (of blok) `van` t/m `tot` de genoemde bepalingen (X1b), voor `lees_document`."""
    v = db.document_verwijzingen.c
    rijen = (await conn.execute(select(db.document_verwijzingen).where(
        v.document_id == document_id, v.pagina >= van, v.pagina <= tot, _met_betekenis())
        .order_by(v.pagina, v.start))).mappings().all()
    per: dict[int, list[Any]] = {}
    for r in rijen:
        per.setdefault(r["pagina"], []).append(r)
    return {k: _noemt_lijst(lijst) for k, lijst in per.items()}


#: Een bepaling waarnaar gevraagd mag worden: een regeling, of een bronnode eronder, in de vorm van `bronmodel.vindplaats`.
BEPALING = re.compile(r"urn:bwb:BWB[RV]\d+(?::[a-z]+:[A-Za-z0-9%._~-]+)*")


def onder(bepaling: str):
    """De verwijzingen naar deze bepaling of een deel eronder (een lid onder het artikel, een artikel onder de
    regeling). Een vervallen of vernummerd artikel heeft geen bronnode; dat telt mee via het BWB-id en het nummer."""
    v = db.document_verwijzingen.c
    voorwaarde = (v.bron_iri == bepaling) | v.bron_iri.startswith(bepaling + ":", autoescape=True)
    delen = bepaling.removeprefix("urn:bwb:").split(":")
    if len(delen) >= 3 and delen[1] == "artikel":
        voorwaarde |= (v.status == NIET_IN_REGELING) & (v.bwb_id == delen[0]) & (v.artikel == unquote(delen[2]))
    elif len(delen) == 1:
        voorwaarde |= (v.status == NIET_IN_REGELING) & (v.bwb_id == delen[0])
    return voorwaarde & _met_betekenis()


def chunk_sleutels(rijen: Iterable[Any]) -> list[tuple[str, int, int]]:
    """De chunks van deze verwijzingen, elk één keer, in volgorde van document, pagina en plek."""
    return sorted({(r["document_id"], r["pagina"], r["chunk_start"]) for r in rijen})


async def tellingen(conn, document_ids: list[str]) -> dict[str, dict[str, int]]:
    """Per document hoeveel bepalingen het noemt (met betekenis, `MET_BETEKENIS`) en hoeveel daarvan niet meer kloppen
    (`KLOPT_NIET`): voor *Beheer › Kennisbank* (X1c)."""
    if not document_ids:
        return {}
    v = db.document_verwijzingen.c
    uit: dict[str, dict[str, int]] = {}
    for document_id, status in (await conn.execute(select(v.document_id, v.status).where(
            v.document_id.in_(document_ids), _met_betekenis()))).all():
        t = uit.setdefault(document_id, {"aantal": 0, "kloppen_niet": 0})
        t["aantal"] += 1
        t["kloppen_niet"] += status in KLOPT_NIET
    return uit
