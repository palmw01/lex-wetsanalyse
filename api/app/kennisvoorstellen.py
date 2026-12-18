"""Kennisvoorstellen: van de contenttoets naar de kennis van Lex (plan docs/architectuur/plan-contenttoets-bronnen.md).

Zegt de contenttoets bij een bewering *niet in de bron*, en houdt de redacteur haar aan op grond van beleid, dan kiest
hij *Behouden op beleid* en wijst hij de bron aan (P2). Dat besluit maakt een **kennisvoorstel**: een eigen object hier,
los van het gesprek, met een append-only audit (P3). Lex stelt niets voor: de routes staan niet in
`agent_toegang.TOEGESTAAN`. De toets zelf blijft in het gesprek; het besluit staat er als
toetsbesluit met `oordeel: behouden` en `voorstel_id`.

- **Wie voorstelt, beslist niet** (P4): iedere gebruiker stelt voor, een beheerder met 2FA beslist, en nooit iemand die
  het voorstel mee indiende (403 `vier_ogen`).
- **Eén voorstel per bron** zolang het open is: dezelfde regeling (het BWB-id, of de titel) of hetzelfde document krijgt
  er een herkomst bij. Zo ziet de beoordelaar hoe vaak de praktijk de bron mist.
- **Alleen het citaat** van de bewering gaat mee, nooit de content (privacy). Indienen is de vrijgave voor beoordeling;
  het staat in de audit.
- **Een gepubliceerde regeling** (T1, optie B) is een importverzoek: de beheerder zet het BWB-id op de importlijst (een
  PR op `tools/bwb-import/app/regelingen.txt`) en legt de link vast; het voorstel heet dan *opgenomen in de graaf*.

Achter de proefvlag `DOCUMENTEN` (de kennisbank waar het heen gaat); de knop staat alleen in het paneel van de
contenttoets, en dat bestaat alleen met de proefvlag `CONTENTTOETS`. Stijl D: router en store in één bestand.
"""
from __future__ import annotations

import re
import uuid
from datetime import date
from typing import Annotated, Any, Literal

from bronmodel.contenttoets import BEHOUDEN, OPEN_STATUSSEN
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from . import db
from . import documenten_store as docs
from .auth import require_admin, require_client
from .config import get_settings
from .documenten import AAN, vereis_aan
from .gesprek_store import _contenttoets_van
from .routers.admin import beheerder_met_2fa
from .routers.auth import actieve_userid

router = APIRouter(prefix="/kennisvoorstellen", tags=["kennisvoorstellen"], dependencies=[Depends(require_client), *AAN])
admin_router = APIRouter(prefix="/admin/kennisvoorstellen", tags=["admin"],
                         dependencies=[Depends(require_admin), Depends(vereis_aan)])

#: Een BWB-id, los of in een link naar wetten.overheid.nl.
BWB = re.compile(r"\b(BWBR\d{7})\b", re.IGNORECASE)
#: Een link die de beheerder vastlegt (de PR op de importlijst): https, geen spaties.
LINK = re.compile(r"^https://\S{4,500}$")

Tekst = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


def _fout(status: int, melding: str, code: str, **extra) -> HTTPException:
    return HTTPException(status, {"fout": code, "melding": melding, **extra})


# --- contracten ---------------------------------------------------------------------------------------------------

class Herkomst(BaseModel):
    """Welke bevinding van welke toets: het bericht van de run in een eigen gesprek."""
    model_config = ConfigDict(extra="forbid")
    gesprek_id: str = Field(min_length=1, max_length=64)
    run_id: str = Field(min_length=1, max_length=128)
    nr: int = Field(ge=1, le=10_000)


class RegelingBron(BaseModel):
    """Een gepubliceerde regeling: een BWB-id, een link naar wetten.overheid.nl of een citeertitel (één is genoeg)."""
    model_config = ConfigDict(extra="forbid")
    soort: Literal["regeling"] = "regeling"
    bwb_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=16)] = ""
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    citeertitel: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""

    @model_validator(mode="after")
    def _iets(self):
        if not (self.bwb_id or self.url or self.citeertitel):
            raise ValueError("Noem de regeling: een BWB-id, een link of de citeertitel.")
        if self.bwb_id and not BWB.fullmatch(self.bwb_id):
            raise ValueError("Een BWB-id heeft de vorm BWBR0024096.")
        if self.url and not self.url.startswith(("https://", "http://")):
            raise ValueError("Een link begint met https://.")
        return self


Kort = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class DocumentBron(BaseModel):
    """Een document dat al in Lex staat (een eigen document, of een document dat in een werkgebied gedeeld is): de plek
    van de regel erin, en wat de kennisbank vraagt (P6: vastgesteld, met vaststeller, versie en datum)."""
    model_config = ConfigDict(extra="forbid")
    soort: Literal["document"] = "document"
    document_id: str = Field(min_length=1, max_length=64)
    #: De pagina of het blok waar de regel staat (1 = de eerste).
    pagina: int = Field(ge=1, le=10_000)
    #: De passage, letterlijk of kort; leeg mag.
    passage: Tekst = ""
    titel: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    kennissoort: Literal["beleid", "handleiding", "overig"] = "beleid"
    versie: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    datum: date
    geldig_tot: date | None = None
    vaststeller: Kort

    @model_validator(mode="after")
    def _data(self):
        if self.geldig_tot is not None and self.geldig_tot < self.datum:
            raise ValueError("Geldig tot ligt voor de datum van vaststelling.")
        return self


class Indienen(BaseModel):
    model_config = ConfigDict(extra="forbid")
    herkomst: Herkomst
    bron: Annotated[RegelingBron | DocumentBron, Field(discriminator="soort")]
    #: Welke regel staat daar, en waarom geldt hij.
    toelichting: Tekst = ""
    #: De indiener verklaart dat de bron aan de eisen voldoet en geeft haar vrij voor beoordeling.
    vrijgave: bool

    @model_validator(mode="after")
    def _vrijgave(self):
        if not self.vrijgave:
            raise ValueError("Een voorstel geef je vrij voor beoordeling.")
        return self


class Besluit(BaseModel):
    """Het besluit van de beheerder. `opgenomen` vraagt bij een regeling de link naar de PR op de importlijst, en neemt
    een document op als kopie in de kennisbank (met de gegevens van het voorstel, of wat de beheerder aanpaste, en met
    `vervangt` als nieuwe versie van een geldend stuk). `afgewezen` en `aanvulling` dragen een reden: de indiener ziet
    haar."""
    model_config = ConfigDict(extra="forbid")
    besluit: Literal["in_behandeling", "opgenomen", "afgewezen", "aanvulling"]
    reden: Tekst = ""
    link: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    titel: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    kennissoort: Literal["beleid", "handleiding", "overig"] | None = None
    versie: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    datum: date | None = None
    geldig_tot: date | None = None
    vervangt: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] = ""


class Aanvulling(BaseModel):
    """Wat de indiener aanvult als de beheerder erom vraagt: de toelichting, en bij een document de gegevens voor de
    kennisbank. Wat ontbreekt, blijft staan."""
    model_config = ConfigDict(extra="forbid")
    toelichting: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    titel: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    kennissoort: Literal["beleid", "handleiding", "overig"] | None = None
    versie: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)] | None = None
    datum: date | None = None
    geldig_tot: date | None = None
    wis_geldig_tot: bool = False
    vaststeller: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)] | None = None


# --- de bron ------------------------------------------------------------------------------------------------------

def _normaal(tekst: str) -> str:
    return re.sub(r"\s+", " ", tekst).strip().lower()


def regeling_van(bron: RegelingBron) -> tuple[dict[str, str], str, str]:
    """De gegevens van een regeling, de sleutel om samen te voegen en de titel. Het BWB-id komt uit het veld of de link;
    zonder BWB-id is de citeertitel de sleutel."""
    gevonden = BWB.search(bron.bwb_id) or BWB.search(bron.url)
    bwb_id = gevonden.group(1).upper() if gevonden else ""
    gegevens = {"bwb_id": bwb_id, "url": bron.url, "citeertitel": bron.citeertitel}
    sleutel = f"bwb:{bwb_id}" if bwb_id else f"titel:{_normaal(bron.citeertitel or bron.url)}"
    titel = bron.citeertitel or bwb_id or bron.url
    if bron.citeertitel and bwb_id:
        titel = f"{bron.citeertitel} ({bwb_id})"
    return gegevens, sleutel[:320], titel[:300]


async def document_van(conn, bron: DocumentBron, userid: str) -> tuple[dict[str, str], str, str, dict[str, Any]]:
    """De gegevens van een document als bron: het moet van de indiener zijn, klaar, en nog niet in de kennisbank staan
    (dan vond Lex het niet: een zoekprobleem, geen voorstel). De sleutel is de sha256.

    Alleen wie het document uploadde, geeft het vrij voor de kennisbank (AD5): een document dat een ander in een
    werkgebied deelde, mag hij lezen, maar niet buiten dat werkgebied brengen (403 `niet_eigenaar`)."""
    rij = await docs._leesbaar(conn, bron.document_id, userid)
    if rij["scope"] == docs.PLATFORM:
        raise _fout(409, "Dit stuk staat al in de kennisbank. Dat Lex het niet vond, is een bevinding voor het zoeken, "
                         "geen voorstel.", "al_in_kennisbank")
    if rij["eigenaar"] != userid:
        raise _fout(403, "Alleen wie dit document uploadde, kan het voorstellen voor de kennisbank. Vraag het aan "
                         "hem of haar.", "niet_eigenaar")
    if rij["status"] != "klaar":
        raise _fout(409, "Dit document is nog niet klaar om te lezen.", "niet_klaar", stand=rij["status"])
    if bron.pagina > (rij["paginas"] or 0):
        raise _fout(422, f"Het document heeft {rij['paginas']} pagina's of blokken.", "pagina")
    kennis = {"soort": bron.kennissoort, "versie": bron.versie, "datum": bron.datum.isoformat(),
              "geldig_tot": bron.geldig_tot.isoformat() if bron.geldig_tot else "", "vaststeller": bron.vaststeller}
    gegevens = {"document_id": rij["id"], "sha256": rij["sha256"], "bestandsnaam": rij["bestandsnaam"],
                "eenheid": rij["eenheid"] or docs.PAGINA, "paginas": rij["paginas"], "kennis": kennis}
    passage = {"pagina": bron.pagina, "tekst": bron.passage}
    return gegevens, f"sha:{rij['sha256']}", (bron.titel or rij["titel"])[:300], passage


async def _vrijgegeven(voorstel_id: str, door: str) -> tuple[str, str]:
    """Het document van een voorstel dat de beheerder na de vrijgave mag lezen (K9: daarvoor niet): een documentvoorstel
    dat niet is teruggetrokken. De eerste lezing per beheerder staat in de audit. Geeft (document-id, eigenaar)."""
    async with db.get_engine().begin() as conn:
        return await _vrijgegeven_in(conn, await _rij(conn, voorstel_id), door)


async def _vrijgegeven_in(conn, rij, door: str) -> tuple[str, str]:
    a = db.kennisvoorstel_audit.c
    voorstel_id = rij["id"]
    if rij["bronsoort"] != "document" or rij["status"] == "teruggetrokken":
        raise _fout(404, "Bij dit voorstel is geen document te lezen.", "geen_document")
    doc = rij["gegevens"]["document_id"]
    eigenaar = (await conn.execute(select(db.documenten.c.eigenaar).where(db.documenten.c.id == doc))).scalar()
    if eigenaar is None:
        raise _fout(409, "Het document van dit voorstel bestaat niet meer.", "document_weg")
    gelezen = (await conn.execute(select(a.id).where(a.voorstel_id == voorstel_id, a.actie == "document-gelezen",
                                                     a.door == door))).first()
    if gelezen is None:
        await _audit(conn, voorstel_id, "document-gelezen", door, document_id=doc)
    return doc, eigenaar


async def lees_document(voorstel_id: str, door: str, van: int, tot: int | None) -> dict[str, Any]:
    doc, eigenaar = await _vrijgegeven(voorstel_id, door)
    return await docs.paginas(doc, eigenaar, van, tot)


async def bestand_van(voorstel_id: str, door: str) -> tuple[bytes, str, str]:
    doc, eigenaar = await _vrijgegeven(voorstel_id, door)
    return await docs.bestand(doc, eigenaar)


async def regeling_in_graaf(bwb_id: str) -> bool | None:
    """Staat de regeling al in de kennisgraaf? None als dat niet vast te stellen is (geen graaf, een storing): dan geldt
    het voorstel gewoon, de beheerder kijkt."""
    import httpx

    from . import graaf_client
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            return await graaf_client.sparql_ask(client, f"ASK {{ GRAPH ?g {{ <urn:bwb:{bwb_id}> ?p ?o }} }}")
    except (ConnectionError, httpx.HTTPError, ValueError):
        # ValueError: een antwoord dat geen JSON is (een proxy, een storing; AD12).
        return None


# --- lezen --------------------------------------------------------------------------------------------------------

def _herkomst_dict(r) -> dict[str, Any]:
    return {"gesprek_id": r["gesprek_id"], "run_id": r["run_id"], "nr": r["nr"], "citaat": r["citaat"],
            "oordeel": r["oordeel"], "peildatum": r["peildatum"], "toelichting": r["toelichting"],
            "passage": r["passage"], "door": r["door"], "op": db.aware(r["op"]).isoformat()}


#: Wat een ander dan de eerste indiener niet ziet van een document als bron (AD9): het document en de bestandsnaam
#: zijn van de eerste indiener, en een samengevoegd voorstel mag ze niet aan een ander tonen.
_PRIVE_GEGEVENS = ("document_id", "bestandsnaam", "sha256")


def _voorstel(rij, herkomst: list, *, alleen_van: str | None = None) -> dict[str, Any]:
    """Het voorstel zoals de api het toont. `alleen_van`: de herkomst van één gebruiker (zijn eigen gesprekken), met het
    totaal erbij, zonder wie de anderen zijn en zonder het document van een ander (AD9); zonder alleen_van alles (de
    beheerder, na de vrijgave)."""
    eigen = [h for h in herkomst if alleen_van is None or h["door"] == alleen_van]
    gegevens = dict(rij["gegevens"] or {})
    indieners = sorted({h["door"] for h in herkomst} | {rij["ingediend_door"]})
    ingediend_door = rij["ingediend_door"]
    if alleen_van is not None:
        indieners = [i for i in indieners if i == alleen_van]
        if ingediend_door != alleen_van:
            ingediend_door = ""
            gegevens = {k: v for k, v in gegevens.items() if k not in _PRIVE_GEGEVENS}
    return {
        "id": rij["id"], "bronsoort": rij["bronsoort"], "status": rij["status"], "titel": rij["titel"],
        "gegevens": gegevens, "besluit": rij["besluit"],
        "ingediend_door": ingediend_door, "ingediend_op": db.aware(rij["ingediend_op"]).isoformat(),
        "bijgewerkt_op": db.aware(rij["bijgewerkt_op"]).isoformat(),
        "indieners": indieners,
        "aantal_toetsen": len(herkomst),
        "herkomst": [_herkomst_dict(h) for h in eigen],
    }


_HERKOMST_KOLOMMEN = ("voorstel_id", "gesprek_id", "run_id", "nr", "citaat", "oordeel", "peildatum", "toelichting",
                      "passage", "door", "op")


async def _herkomst_van(conn, ids: list[str]) -> dict[str, list]:
    """De herkomst per voorstel, ook die in het archief (AD8: een bevinding die na een besluit opnieuw is ingediend)."""
    if not ids:
        return {}
    rijen = []
    for tabel in (db.kennisvoorstel_herkomst, db.kennisvoorstel_herkomst_archief):
        rijen += (await conn.execute(select(*(tabel.c[k] for k in _HERKOMST_KOLOMMEN)).where(
            tabel.c.voorstel_id.in_(ids)).order_by(tabel.c.op, tabel.c.id))).mappings().all()
    uit: dict[str, list] = {i: [] for i in ids}
    for r in sorted(rijen, key=lambda r: db.aware(r["op"])):
        uit[r["voorstel_id"]].append(r)
    return uit


async def _archiveer(conn, herkomst, door: str) -> None:
    """De herkomst van een besloten voorstel naar het archief, zodat dezelfde bevinding een nieuw voorstel kan dragen
    (de unieke index op de bevinding blijft gelden voor `kennisvoorstel_herkomst`)."""
    await conn.execute(insert(db.kennisvoorstel_herkomst_archief).values(
        **{k: herkomst[k] for k in _HERKOMST_KOLOMMEN}, gearchiveerd_op=db.utcnow()))
    await conn.execute(delete(db.kennisvoorstel_herkomst).where(db.kennisvoorstel_herkomst.c.id == herkomst["id"]))
    await _audit(conn, herkomst["voorstel_id"], "herkomst-gearchiveerd", door, gesprek_id=herkomst["gesprek_id"],
                 run_id=herkomst["run_id"], nr=herkomst["nr"], stand=herkomst["status"])


async def _rij(conn, voorstel_id: str, *, slot: bool = False):
    q = select(db.kennisvoorstellen).where(db.kennisvoorstellen.c.id == voorstel_id)
    rij = (await conn.execute(q.with_for_update() if slot else q)).mappings().first()
    if rij is None:
        raise _fout(404, "Onbekend voorstel.", "onbekend")
    return rij


async def _audit(conn, voorstel_id: str, actie: str, door: str, **details) -> None:
    await conn.execute(insert(db.kennisvoorstel_audit).values(voorstel_id=voorstel_id, actie=actie, door=door,
                                                               details=details, tijdstip=db.utcnow()))


async def mijn(userid: str, *, gesprek_id: str | None = None, run_id: str | None = None) -> list[dict[str, Any]]:
    """De voorstellen waar deze gebruiker een herkomst in heeft, nieuwste eerst; met een gesprek en run alleen die van
    die toets (het paneel van de contenttoets)."""
    async with db.get_engine().connect() as conn:
        ids_set: set[str] = set()
        for tabel in (db.kennisvoorstel_herkomst, db.kennisvoorstel_herkomst_archief):
            h = tabel.c
            q = select(h.voorstel_id).where(h.door == userid)
            if gesprek_id:
                q = q.where(h.gesprek_id == gesprek_id)
            if run_id:
                q = q.where(h.run_id == run_id)
            ids_set |= {r[0] for r in (await conn.execute(q)).all()}
        ids = sorted(ids_set)
        if not ids:
            return []
        k = db.kennisvoorstellen.c
        rijen = (await conn.execute(select(db.kennisvoorstellen).where(k.id.in_(ids))
                                    .order_by(k.ingediend_op.desc(), k.id))).mappings().all()
        herkomst = await _herkomst_van(conn, ids)
    return [_voorstel(r, herkomst[r["id"]], alleen_van=userid) for r in rijen]


async def lijst(status: list[str] | None = None) -> list[dict[str, Any]]:
    """Alle voorstellen voor de beheerder, de open eerst en dan het nieuwste; met de hele herkomst (de vrijgave)."""
    k = db.kennisvoorstellen.c
    q = select(db.kennisvoorstellen)
    if status:
        q = q.where(k.status.in_(status))
    async with db.get_engine().connect() as conn:
        rijen = (await conn.execute(q.order_by(k.ingediend_op.desc(), k.id))).mappings().all()
        herkomst = await _herkomst_van(conn, [r["id"] for r in rijen])
    uit = [_voorstel(r, herkomst[r["id"]]) for r in rijen]
    uit.sort(key=lambda v: v["status"] not in OPEN_STATUSSEN)
    return uit


async def audit(voorstel_id: str) -> list[dict[str, Any]]:
    a = db.kennisvoorstel_audit.c
    async with db.get_engine().connect() as conn:
        await _rij(conn, voorstel_id)
        rijen = (await conn.execute(select(db.kennisvoorstel_audit).where(a.voorstel_id == voorstel_id)
                                    .order_by(a.id))).mappings().all()
    return [{"actie": r["actie"], "door": r["door"], "details": r["details"],
             "tijdstip": db.aware(r["tijdstip"]).isoformat()} for r in rijen]


# --- het toetsbesluit op het bericht ------------------------------------------------------------------------------

async def _bericht(conn, herkomst: Herkomst, userid: str):
    """Het bericht van de toets, onder een rij-slot, alleen in een eigen gesprek (anders 404, zoals elders)."""
    g, b = db.gesprekken.c, db.gesprek_berichten.c
    eigen = (await conn.execute(select(g.id).where(g.id == herkomst.gesprek_id, g.user_id == userid))).first()
    rij = None
    if eigen is not None:
        rij = (await conn.execute(select(db.gesprek_berichten).where(
            b.gesprek_id == herkomst.gesprek_id, b.run_id == herkomst.run_id).with_for_update())).mappings().first()
    toets = _contenttoets_van(dict(rij["inhoud"] or {})) if rij is not None else None
    if toets is None:
        raise _fout(404, "Dit bericht heeft geen contenttoets.", "geen_contenttoets")
    bevinding = next((x for x in toets.get("bevindingen") or [] if x.get("nr") == herkomst.nr), None)
    if bevinding is None:
        raise _fout(422, f"De contenttoets heeft geen bevinding {herkomst.nr}.", "onbekende_bevinding")
    return rij, toets, bevinding


async def _zet_besluit(conn, rij, nr: int, besluit: dict | None) -> None:
    """Het toetsbesluit van bevinding `nr` op het bericht vervangen (`None` wist het)."""
    inhoud = dict(rij["inhoud"] or {})
    besluiten = [x for x in inhoud.get("toetsbesluiten") or [] if x.get("nr") != nr]
    if besluit is not None:
        besluiten.append(besluit)
    besluiten.sort(key=lambda x: x["nr"])
    inhoud["toetsbesluiten"] = besluiten
    await conn.execute(update(db.gesprek_berichten).where(db.gesprek_berichten.c.id == rij["id"]).values(inhoud=inhoud))


# --- schrijven ----------------------------------------------------------------------------------------------------

async def dien_in(userid: str, invoer: Indienen) -> dict[str, Any]:
    """Behouden op beleid: het voorstel (of een herkomst erbij) en het toetsbesluit, in één transactie."""
    nu = db.utcnow()
    k, h = db.kennisvoorstellen.c, db.kennisvoorstel_herkomst.c
    passage: dict[str, Any] | None = None
    if isinstance(invoer.bron, RegelingBron):
        gegevens, sleutel, titel = regeling_van(invoer.bron)
        # Een regeling die al in de graaf staat, is geen importverzoek: Lex vond de bepaling niet, en dat is een
        # zoekprobleem (plan §De stroom, stap 2; meting T1 op acceptatie, 4 dec 2026: de Awb). Vóór de transactie
        # (AD12): een trage graaf houdt geen rij-sloten vast.
        if gegevens["bwb_id"] and await regeling_in_graaf(gegevens["bwb_id"]):
            raise _fout(409, f"{titel} staat al in de kennisgraaf. Dan vond Lex de bepaling niet: dat is een "
                             "zoekprobleem, geen importverzoek. Vraag Lex gericht naar die regeling, of meld het "
                             "aan de beheerder.", "al_in_graaf")
    async with db.get_engine().begin() as conn:
        if isinstance(invoer.bron, DocumentBron):
            gegevens, sleutel, titel, passage = await document_van(conn, invoer.bron, userid)
        rij, toets, bevinding = await _bericht(conn, invoer.herkomst, userid)
        if bevinding.get("oordeel") != "niet_in_de_bron":
            raise _fout(422, "Behouden op beleid kan alleen bij een bewering die niet in de bron staat.",
                        "niet_in_de_bron_alleen")
        bestaand = (await conn.execute(select(db.kennisvoorstel_herkomst, k.status).join(
            db.kennisvoorstellen, k.id == h.voorstel_id).where(
            h.gesprek_id == invoer.herkomst.gesprek_id, h.run_id == invoer.herkomst.run_id,
            h.nr == invoer.herkomst.nr))).mappings().first()
        if bestaand is not None and bestaand["status"] in OPEN_STATUSSEN:
            raise _fout(409, "Bij deze bewering staat al een voorstel. Trek het eerst terug.", "al_voorgesteld",
                        voorstel_id=bestaand["voorstel_id"])
        if bestaand is not None:
            # Over het vorige voorstel is besloten (bijvoorbeeld afgewezen): de bevinding mag opnieuw (AD8). De oude
            # herkomst gaat naar het archief, zodat het besloten voorstel haar blijft tonen.
            await _archiveer(conn, bestaand, userid)
        open_ = (await conn.execute(select(db.kennisvoorstellen).where(
            k.sleutel == sleutel, k.status.in_(OPEN_STATUSSEN)).with_for_update())).mappings().first()
        if open_ is None:
            voorstel_id = uuid.uuid4().hex
            await conn.execute(insert(db.kennisvoorstellen).values(
                id=voorstel_id, bronsoort=invoer.bron.soort, status="ingediend", sleutel=sleutel, titel=titel,
                gegevens=gegevens, besluit=None, ingediend_door=userid, ingediend_op=nu, bijgewerkt_op=nu))
            await _audit(conn, voorstel_id, "ingediend", userid, vrijgave=True, bron=gegevens)
        else:
            voorstel_id = open_["id"]
            await conn.execute(update(db.kennisvoorstellen).where(k.id == voorstel_id).values(bijgewerkt_op=nu))
            await _audit(conn, voorstel_id, "herkomst-toegevoegd", userid, vrijgave=True)
        await conn.execute(insert(db.kennisvoorstel_herkomst).values(
            voorstel_id=voorstel_id, gesprek_id=invoer.herkomst.gesprek_id, run_id=invoer.herkomst.run_id,
            nr=invoer.herkomst.nr, citaat=bevinding.get("citaat", ""), oordeel=bevinding["oordeel"],
            peildatum=toets.get("peildatum", "") or "", toelichting=invoer.toelichting, passage=passage, door=userid, op=nu))
        await _zet_besluit(conn, rij, invoer.herkomst.nr, {
            "nr": invoer.herkomst.nr, "oordeel": BEHOUDEN, "voorstel": None, "tekst": "", "reden": "",
            "door": userid, "op": db.aware(nu).isoformat(), "voorstel_id": voorstel_id})
        voorstel = await _rij(conn, voorstel_id)
        herkomst = (await _herkomst_van(conn, [voorstel_id]))[voorstel_id]
    return _voorstel(voorstel, herkomst, alleen_van=userid)


async def trek_terug(userid: str, voorstel_id: str) -> dict[str, Any]:
    """De indiener trekt zijn deel terug: zijn herkomst gaat eraf en zijn toetsbesluiten worden gewist. Zonder herkomst
    is het voorstel `teruggetrokken`. Alleen zolang het open is."""
    h = db.kennisvoorstel_herkomst.c
    async with db.get_engine().begin() as conn:
        rij = await _rij(conn, voorstel_id, slot=True)
        eigen = (await conn.execute(select(db.kennisvoorstel_herkomst).where(
            h.voorstel_id == voorstel_id, h.door == userid))).mappings().all()
        if not eigen:
            raise _fout(404, "Onbekend voorstel.", "onbekend")
        if rij["status"] not in OPEN_STATUSSEN:
            raise _fout(409, "Over dit voorstel is al besloten.", "besloten", stand=rij["status"])
        for e in eigen:
            b = db.gesprek_berichten.c
            bericht = (await conn.execute(select(db.gesprek_berichten).where(
                b.gesprek_id == e["gesprek_id"], b.run_id == e["run_id"]).with_for_update())).mappings().first()
            if bericht is not None:
                await _zet_besluit(conn, bericht, e["nr"], None)
        await conn.execute(delete(db.kennisvoorstel_herkomst).where(h.voorstel_id == voorstel_id, h.door == userid))
        rest = (await _herkomst_van(conn, [voorstel_id]))[voorstel_id]
        nieuw = {"bijgewerkt_op": db.utcnow()}
        if not rest:
            nieuw["status"] = "teruggetrokken"
        await conn.execute(update(db.kennisvoorstellen).where(db.kennisvoorstellen.c.id == voorstel_id).values(**nieuw))
        await _audit(conn, voorstel_id, "teruggetrokken", userid, toetsen=len(eigen), rest=len(rest))
        rij = await _rij(conn, voorstel_id)
    return _voorstel(rij, rest, alleen_van=userid)


async def beslis(voorstel_id: str, door: str, invoer: Besluit) -> dict[str, Any]:
    """Het besluit van de beheerder: in behandeling nemen, opnemen of afwijzen. Nooit door wie het voorstel indiende
    (vier ogen, P4), en alleen zolang het open is."""
    async with db.get_engine().begin() as conn:
        rij = await _rij(conn, voorstel_id, slot=True)
        herkomst = (await _herkomst_van(conn, [voorstel_id]))[voorstel_id]
        if door in {rij["ingediend_door"], *(x["door"] for x in herkomst)}:
            raise _fout(403, "Over een voorstel dat je zelf indiende, beslist een andere beheerder.", "vier_ogen")
        if rij["status"] not in OPEN_STATUSSEN:
            raise _fout(409, "Over dit voorstel is al besloten.", "besloten", stand=rij["status"])
        nieuw: dict[str, Any] = {"bijgewerkt_op": db.utcnow()}
        if invoer.besluit == "in_behandeling":
            nieuw["status"] = "in_behandeling"
        elif invoer.besluit in ("afgewezen", "aanvulling"):
            nieuw["status"] = "afgewezen" if invoer.besluit == "afgewezen" else "aanvulling_gevraagd"
            nieuw["besluit"] = {"besluit": invoer.besluit, "reden": invoer.reden, "door": door,
                                "op": db.aware(nieuw["bijgewerkt_op"]).isoformat()}
        else:
            # Een document neemt `neem_op` op (de route kiest); hier alleen een regeling.
            if not LINK.match(invoer.link):
                raise _fout(422, "Leg de link naar de PR op de importlijst vast (https://…).", "link")
            nieuw["status"] = "opgenomen"
            nieuw["besluit"] = {"besluit": "opgenomen", "waar": "graaf", "link": invoer.link, "reden": invoer.reden,
                                "door": door, "op": db.aware(nieuw["bijgewerkt_op"]).isoformat()}
        await conn.execute(update(db.kennisvoorstellen).where(db.kennisvoorstellen.c.id == voorstel_id).values(**nieuw))
        await _audit(conn, voorstel_id, invoer.besluit, door, reden=invoer.reden, link=invoer.link)
        rij = await _rij(conn, voorstel_id)
    return _voorstel(rij, herkomst)


def _opname(gegevens: dict[str, Any], invoer: Besluit) -> dict[str, str]:
    """De gegevens van het stuk in de kennisbank: die van het voorstel, met wat de beheerder aanpaste."""
    kennis = dict(gegevens.get("kennis") or {})
    if invoer.kennissoort:
        kennis["soort"] = invoer.kennissoort
    if invoer.versie:
        kennis["versie"] = invoer.versie
    if invoer.datum:
        kennis["datum"] = invoer.datum.isoformat()
    if invoer.geldig_tot:
        kennis["geldig_tot"] = invoer.geldig_tot.isoformat()
    if not kennis.get("versie") or not kennis.get("datum"):
        raise _fout(422, "Zonder versie en datum geen opname (P6). Vraag een aanvulling.", "gegevens")
    if kennis.get("geldig_tot") and kennis["geldig_tot"] < kennis["datum"]:
        raise _fout(422, "Geldig tot ligt voor de datum van het stuk.", "gegevens")
    return kennis


class _Weigering(Exception):
    """De kopie haalt de controle van de kennisbank niet: de transactie draait terug, en daarna de auditregel."""

    def __init__(self, bestandsnaam: str, weigering: docs.Weigering):
        super().__init__(weigering[1])
        self.bestandsnaam, self.weigering = bestandsnaam, weigering


async def neem_op(voorstel_id: str, door: str, invoer: Besluit, background: BackgroundTasks) -> dict[str, Any]:
    """Een document opnemen in de kennisbank (T3): een **kopie** met eigenaar `@kennisbank` en een verwijzing naar het
    voorstel; het privédocument van de indiener blijft van hem. Met `vervangt` een nieuwe versie van een geldend stuk
    (de vorige wordt ingetrokken zodra de nieuwe klaar is, 5f).

    Alles in één transactie, onder het rij-slot van het voorstel (AD6): eerst de toetsen (vier ogen, nog open), dan de
    kopie via `documenten_store.bewaar`, dan het besluit. Is het voorstel al besloten, dan 409 en geen kopie; haalt de
    kopie de controle niet, dan draait alles terug en staat de weigering in de audit van de documenten."""
    try:
        async with db.get_engine().begin() as conn:
            rij = await _rij(conn, voorstel_id, slot=True)
            herkomst = (await _herkomst_van(conn, [voorstel_id]))[voorstel_id]
            if door in {rij["ingediend_door"], *(x["door"] for x in herkomst)}:
                raise _fout(403, "Over een voorstel dat je zelf indiende, beslist een andere beheerder.", "vier_ogen")
            if rij["status"] not in OPEN_STATUSSEN:
                raise _fout(409, "Over dit voorstel is al besloten.", "besloten", stand=rij["status"])
            kennis = _opname(rij["gegevens"] or {}, invoer)
            doc, eigenaar = await _vrijgegeven_in(conn, rij, door)
            inhoud, naam, mimetype = await docs.bestand_in(conn, doc, eigenaar)
            stuk = docs.Kennisstuk(door=door, versie=kennis["versie"], datum=kennis["datum"],
                                   geldig_tot=kennis.get("geldig_tot", ""), soort=kennis.get("soort", "beleid"),
                                   vervangt=invoer.vervangt, voorstel=voorstel_id, eigenaar=kennis.get("vaststeller", ""))
            document, nieuw, weigering = await docs.bewaar(conn, docs.KENNISBANK, naam, mimetype, inhoud,
                                                           invoer.titel or rij["titel"], stuk)
            if weigering is not None:
                raise _Weigering(naam, weigering)
            nu = db.utcnow()
            besluit = {"besluit": "opgenomen", "waar": "kennisbank", "kennisbank_id": document["id"],
                       "vervangt": invoer.vervangt, "kennis": kennis, "reden": invoer.reden, "door": door,
                       "op": db.aware(nu).isoformat()}
            await conn.execute(update(db.kennisvoorstellen).where(db.kennisvoorstellen.c.id == voorstel_id).values(
                status="opgenomen", besluit=besluit, bijgewerkt_op=nu))
            await _audit(conn, voorstel_id, "opgenomen", door, kennisbank_id=document["id"], vervangt=invoer.vervangt,
                         al_in_kennisbank=not nieuw, reden=invoer.reden)
            rij = await _rij(conn, voorstel_id)
    except _Weigering as w:
        status, code, melding, details = w.weigering
        raise await docs.weiger_vooraf(docs.KENNISBANK, w.bestandsnaam, status, code, melding, actor=door,
                                       rol="beheerder", voorstel=voorstel_id, **details) from None
    except IntegrityError:
        raise _fout(409, "Dit stuk werd tegelijk al in de kennisbank opgenomen. Probeer het opnieuw.",
                    "gelijktijdig") from None
    if nieuw:
        background.add_task(docs.verwerk, document["id"], get_settings().documenten_extractie_timeout_s)
    return _voorstel(rij, herkomst)


async def vul_aan(userid: str, voorstel_id: str, invoer: Aanvulling) -> dict[str, Any]:
    """De indiener vult aan waar de beheerder om vroeg; daarna is het weer `ingediend`. Alleen een indiener, alleen bij
    `aanvulling_gevraagd`. Oud en nieuw staan in de audit."""
    h = db.kennisvoorstel_herkomst.c
    async with db.get_engine().begin() as conn:
        rij = await _rij(conn, voorstel_id, slot=True)
        eigen = (await conn.execute(select(h.id).where(h.voorstel_id == voorstel_id, h.door == userid))).all()
        if not eigen:
            raise _fout(404, "Onbekend voorstel.", "onbekend")
        if rij["status"] != "aanvulling_gevraagd":
            raise _fout(409, "Om een aanvulling is niet gevraagd.", "geen_aanvulling", stand=rij["status"])
        gegevens = dict(rij["gegevens"] or {})
        oud = dict(gegevens.get("kennis") or {})
        kennis = dict(oud)
        if rij["bronsoort"] == "document":
            for veld, waarde in (("soort", invoer.kennissoort), ("versie", invoer.versie), ("vaststeller", invoer.vaststeller)):
                if waarde is not None:
                    kennis[veld] = waarde
            if invoer.datum is not None:
                kennis["datum"] = invoer.datum.isoformat()
            if invoer.geldig_tot is not None or invoer.wis_geldig_tot:
                kennis["geldig_tot"] = invoer.geldig_tot.isoformat() if invoer.geldig_tot else ""
            if kennis.get("geldig_tot") and kennis.get("datum") and kennis["geldig_tot"] < kennis["datum"]:
                raise _fout(422, "Geldig tot ligt voor de datum van vaststelling.", "gegevens")
            gegevens["kennis"] = kennis
        waarden: dict[str, Any] = {"status": "ingediend", "gegevens": gegevens, "bijgewerkt_op": db.utcnow()}
        if invoer.titel:
            waarden["titel"] = invoer.titel
        await conn.execute(update(db.kennisvoorstellen).where(db.kennisvoorstellen.c.id == voorstel_id).values(**waarden))
        if invoer.toelichting is not None:
            await conn.execute(update(db.kennisvoorstel_herkomst).where(
                h.voorstel_id == voorstel_id, h.door == userid).values(toelichting=invoer.toelichting))
        await _audit(conn, voorstel_id, "aangevuld", userid, oud=oud, nieuw=kennis,
                     **({"titel": invoer.titel} if invoer.titel else {}),
                     **({"toelichting": invoer.toelichting} if invoer.toelichting is not None else {}))
        rij = await _rij(conn, voorstel_id)
        herkomst = (await _herkomst_van(conn, [voorstel_id]))[voorstel_id]
    return _voorstel(rij, herkomst, alleen_van=userid)


# --- routes -------------------------------------------------------------------------------------------------------

@router.get("")
async def lees_mijn(gesprek_id: str | None = Query(default=None, max_length=64),
                    run_id: str | None = Query(default=None, max_length=128),
                    userid: str = Depends(actieve_userid)) -> list[dict[str, Any]]:
    """Mijn voorstellen; met `gesprek_id` en `run_id` die van één toets."""
    return await mijn(userid, gesprek_id=gesprek_id, run_id=run_id)


@router.post("", status_code=201)
async def dien_in_route(body: Indienen, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """Behouden op beleid bij een bevinding *niet in de bron*, met de bron: het voorstel en het toetsbesluit."""
    return await dien_in(userid, body)


@router.patch("/{voorstel_id}")
async def vul_aan_route(voorstel_id: str, body: Aanvulling, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    """Aanvullen waar de beheerder om vroeg (`aanvulling_gevraagd`); daarna is het voorstel weer ingediend."""
    return await vul_aan(userid, voorstel_id, body)


@router.post("/{voorstel_id}/terugtrekken")
async def trek_terug_route(voorstel_id: str, userid: str = Depends(actieve_userid)) -> dict[str, Any]:
    return await trek_terug(userid, voorstel_id)


@admin_router.get("")
async def beheer_lijst(status: Annotated[list[str] | None, Query()] = None) -> list[dict[str, Any]]:
    return await lijst(status)


@admin_router.get("/{voorstel_id}/paginas")
async def beheer_paginas(voorstel_id: str, van: int = Query(default=1, ge=1, le=10_000),
                         tot: int | None = Query(default=None, ge=1, le=10_000),
                         door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    """De tekst van het document na de vrijgave, per pagina (zoals `/v1/documenten/{id}/paginas`). Een beheerder met
    2FA, met zijn naam in de audit."""
    return await lees_document(voorstel_id, door, van, tot)


@admin_router.get("/{voorstel_id}/bestand")
async def beheer_bestand(voorstel_id: str, door: str = Depends(beheerder_met_2fa)) -> Response:
    inhoud, naam, mimetype = await bestand_van(voorstel_id, door)
    veilig = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in naam) or "document"
    return Response(inhoud, media_type=mimetype, headers={
        "Content-Disposition": f'attachment; filename="{veilig}"',
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@admin_router.get("/{voorstel_id}/audit")
async def beheer_audit(voorstel_id: str) -> list[dict[str, Any]]:
    return await audit(voorstel_id)


@admin_router.post("/{voorstel_id}/besluit")
async def beslis_route(voorstel_id: str, body: Besluit, background: BackgroundTasks,
                       door: str = Depends(beheerder_met_2fa)) -> dict[str, Any]:
    if body.besluit == "opgenomen":
        async with db.get_engine().connect() as conn:
            if (await _rij(conn, voorstel_id))["bronsoort"] == "document":
                return await neem_op(voorstel_id, door, body, background)
    return await beslis(voorstel_id, door, body)
