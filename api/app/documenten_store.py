"""Eigen documenten (ADR-019, fase 1): uploaden, controleren, extraheren, zoeken, verwijderen en bewaren.

Alle SQL van het domein staat hier (stijl C: de store gooit de HTTP-fouten in de transactie). Wat vastligt:

- **Privé, of gedeeld in een werkgebied** (K3, plan fase 5, 5e). Een document is privé (scope `gebruiker`): lezen gaat
  via `_leesbaar`, en een privédocument van een ander is een 404, geen 403 (D9). Gedeeld (scope `werkgebied`, `deel`) is
  het leesbaar voor iedere gebruiker, zoals de rest van het werkgebied (F5: een werkgebied heeft geen ledenlijst).
  Delen, privé maken en verwijderen doet alleen wie het uploadde (`_eigen`), of de beheerder. Koppelen en ontkoppelen
  doet iedereen die het document leest, aan een eigen gesprek. De beheerder ziet alleen metadata (K9).
- **De paginatekst is canoniek** (D4, D5): de tekst uit `documenten_extractie` per pagina met haar `teksthash`
  (`bronmodel.tekst_hash`). Een chunk is alleen een span daarin; kop- en voetregels zijn gemaskeerd, niet weggeknipt.
- **De controle** (D6): grootte en type op inhoud vóór er een document is (een weigering staat in de audit, zonder
  document-id); dubbel (hetzelfde `sha256` van dezelfde eigenaar) geeft het bestaande document; versleuteld, zonder
  tekstlaag of te veel pagina's weigert de verwerking. De virusscan (`virusscan.py`, clamd, plan fase 4, 4b) draait
  vóór de extractie en is fail-closed: alleen `schoon` gaat door, en een scanner die niet antwoordt weigert het
  document. Zonder scanner in de straat (`CLAMAV_ADRES` leeg) staat er `virusscan: overgeslagen`.
- **De extractie draait in een eigen proces** (`_extraheer_in_proces`), met een tijdgrens.
- **Verwijderen is echt verwijderen** (D8): bytes, pagina's, chunks en gebruik gaan weg in één transactie; in
  `documenten` blijft een grafsteen met status `verwijderd`, hash en metadata. Een geweigerd document houdt ook geen
  inhoud.
- **De audit groeit alleen aan** en draagt geen inhoud: geen UPDATE of DELETE op `document_audit` in deze module.
- **De bewaartermijn** (K7): elk gebruik, door wie dan ook, zet `verloopt_op` op nu plus `bewaardagen`; `ruim_op`
  verwijdert wat verlopen is (actie `verlopen`) en weigert een verwerking die bleef hangen.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import subprocess
import sys
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from bronmodel import document_opschonen as opschonen
from bronmodel import tekst_hash
from bronmodel.extern import doc_delen, eenheid_label, externe_verwijzingen
from bronmodel.extern import doc_id as doc_vindplaats
from bronmodel.rang import geldigheid
from fastapi import HTTPException
from sqlalchemy import Text, bindparam, cast, delete, func, insert, null, select, text, update
from sqlalchemy.exc import IntegrityError

from . import db
from . import document_verwijzingen as verwijzingen
from . import documenten_extractie as extractie
from . import virusscan
from .config import get_settings

logger = logging.getLogger("wetsanalyse.documenten")

#: De limieten en de bewaartermijn zonder rij in `documenten_beleid` (K4, K7). De beheerder zet ze.
BELEID: dict[str, int] = {
    "max_mb": 20,
    "max_paginas": 300,
    "max_per_gesprek": 10,
    "max_per_gebruiker": 50,
    "max_mb_per_gebruiker": 500,
    "bewaardagen": 90,
    # De kennisbank (plan fase 5, 5f): hoeveel stukken en hoeveel MB samen, ingetrokken versies meegeteld. Het origineel
    # staat in Postgres (K5); bij deze grens verhuist het naar Blob Storage.
    "max_kennisbank": 200,
    "max_mb_kennisbank": 2000,
}
#: Bovengrenzen voor wat een beheerder kan zetten: de api en de Flexible Server dragen niet meer.
BELEID_MAX: dict[str, int] = {
    "max_mb": 50, "max_paginas": 1000, "max_per_gesprek": 50, "max_per_gebruiker": 500,
    "max_mb_per_gebruiker": 5000, "bewaardagen": 365, "max_kennisbank": 1000, "max_mb_kennisbank": 10000,
}

#: Een document dat meetelt (in de limieten, voor dubbel, in gebruik).
ACTIEF = ("ontvangen", "controle", "verwerken", "klaar")
#: Privé, gedeeld in een werkgebied (plan fase 5, 5e), of in de kennisbank (`platform`, 5f: de beheerder uploadt,
#: iedereen leest).
PRIVE, GEDEELD, PLATFORM = "gebruiker", "werkgebied", "platform"
#: De scopes die iedere gebruiker leest.
VOOR_IEDEREEN = (GEDEELD, PLATFORM)
#: Een versie uit de kennisbank die niet meer geldt (spoor E D8): de inhoud blijft, zodat een oud citaat verklaarbaar
#: blijft, maar Lex zoekt er niet meer in en koppelen kan niet.
INGETROKKEN = "ingetrokken"
MIMETYPE = "application/pdf"
#: De soorten die Lex leest, op extensie: (soort, het mimetype dat het document draagt). Een PDF heeft pagina's; de rest
#: blokken (ADR-019 fase 4, 4c).
SOORTEN: dict[str, tuple[str, str]] = {
    ".pdf": ("pdf", MIMETYPE), ".txt": ("txt", "text/plain"), ".md": ("md", "text/markdown"),
    ".markdown": ("md", "text/markdown"),
    ".docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}
FORMATEN = sorted({m for _, m in SOORTEN.values()})
#: Wat een browser voor een tekstbestand meestuurt: een `.md` komt vaak als `application/octet-stream` of zonder type.
_TEKST_MIMETYPES = {"text/plain", "text/markdown", "text/x-markdown", "application/octet-stream", ""}
_DOCX_MIMETYPES = {SOORTEN[".docx"][1], "application/octet-stream", "application/zip", ""}
PAGINA, BLOK = "pagina", "blok"
#: Hoeveel tekens van een tekstbestand als één pagina tellen voor `max_paginas` (4c): een volle A4 met lopende tekst.
TEKENS_PER_PAGINA = 3_500
#: Een ruwe schatting voor *"±18k tokens als Lex het helemaal leest"* (D7): Nederlandse tekst, ±4 tekens per token.
TEKENS_PER_TOKEN = 4
#: Een chunk is hoogstens zoveel tekens (±400 tokens, D3), op een alinea- of regelgrens als dat kan.
CHUNK_TEKENS = 1600
#: De fulltext-index van een chunk (plan fase 5, 5g): 1 = alleen de tekst, 2 = ook de titel van het document en de kop
#: waaronder de chunk staat, met een lager gewicht. Een hogere versie laat `herindexeer` de bestaande documenten opnieuw
#: indexeren.
INDEX_VERSIE = 2
#: Hoeveel documenten `herindexeer` per transactie opnieuw indexeert.
HERINDEX_PER_RONDE = 20
#: Een pagina met minder niet-witruimtetekens heeft geen tekstlaag.
MIN_TEKENS_PAGINA = 10
#: Een kop- of voetregel komt op minstens dit deel van de pagina's terug (en op minstens drie).
KOPREGEL_DEEL = 0.6
#: Een tweede kop- of voetregel is kort (`masker`).
MAX_TWEEDE_KOPREGEL = 120
#: Hoeveel pagina's één leesverzoek hoogstens geeft; het tokenbudget per beurt is van graph-qa (D7).
MAX_PAGINAS_PER_VERZOEK = 50
#: Wie de gesprekken opschoont na verwijderen (D8.2), in de audit.
AGENT = "graph-qa"
#: Een pagina is "alleen beeld" als afbeeldingen er minstens zoveel van beslaan …
ALLEEN_BEELD_DEKKING = 0.4
#: … en er buiten kop- en voetregel minder tekens tekst op staan (een bijschrift, een kop- of voetregel die het masker
#: niet vond, mag).
MAX_TEKENS_BIJ_BEELD = 200
#: Het raster waarop de dekking van overlappende afbeeldingen wordt geteld.
_RASTER = 40
MAX_ZOEKTREFFERS = 50

WEIGERREDENEN = {
    "versleuteld": "Deze PDF is versleuteld. Lex leest alleen PDF's zonder wachtwoord of beveiliging.",
    "onleesbaar": "Dit bestand kon niet als PDF gelezen worden.",
    "tijd": "Het lezen van dit bestand duurde te lang.",
    "scan": "Dit lijkt een scan; Lex leest alleen PDF's met tekst.",
    "onderbroken": "De verwerking is onderbroken. Upload het document opnieuw.",
    "mislukt": "De verwerking is mislukt. Upload het document opnieuw.",
    "te_veel_tekst": "Dit document bevat meer tekst dan Lex in één document leest.",
    "geen_utf8": "Dit tekstbestand is geen UTF-8. Sla het op als UTF-8 en upload het opnieuw.",
    "leeg": "Dit bestand bevat geen tekst.",
    "zipbom": "Dit Word-bestand pakt uit tot meer dan Lex veilig leest.",
    "bijlagen": "Deze PDF bevat ingesloten bestanden. Lex leest alleen de tekst; sla de PDF op zonder bijlagen en upload "
                "hem opnieuw.",
    "geen_docx": "Dit bestand is geen Word-document (.docx).",
    "malware": "In dit bestand is malware gevonden. Het is niet opgeslagen.",
    "scan_te_groot": "Dit bestand is te groot voor de virusscan. Upload een kleiner bestand.",
    "scan_onbereikbaar": "De virusscan was niet bereikbaar, dus het document is niet verwerkt. Probeer het later opnieuw.",
    "scan_mislukt": "De virusscan gaf geen uitslag, dus het document is niet verwerkt. Probeer het later opnieuw.",
    "vervangt_niet_geldend": "De versie die dit stuk zou vervangen, geldt intussen niet meer. Upload het opnieuw als "
                             "nieuwe versie van het stuk dat nu geldt.",
}
#: De weigerreden bij elke uitslag van de virusscan behalve `schoon` en `overgeslagen` (fail-closed).
SCANREDEN = {
    virusscan.GEVONDEN: "malware",
    virusscan.TE_GROOT: "scan_te_groot",
    virusscan.NIET_BEREIKBAAR: "scan_onbereikbaar",
    virusscan.FOUT: "scan_mislukt",
}

_SCRIPT = Path(extractie.__file__).resolve()

#: Hoeveel extractie- en renderprocessen één api-proces tegelijk draait (review dec 2026, AD2). Elk proces mag
#: `documenten_extractie.GEHEUGEN_BYTES` (512 MiB) gebruiken, en een uvicorn-worker heeft 1 GiB (`apiMaat` in de bicep:
#: het geheugen groeit mee met het aantal workers). Eén tegelijk houdt de api zelf heel; de rest wacht in de rij.
MAX_PROCESSEN = 1
#: Een eigen, kleine executor voor de processen: de standaard-executor van asyncio (`to_thread`) blijft vrij voor het
#: korte rekenwerk van de andere routes, en de grootte van deze pool is de grens op gelijktijdige processen.
_processen = ThreadPoolExecutor(max_workers=MAX_PROCESSEN, thread_name_prefix="documentproces")


async def _in_proces(functie, *args):
    """Draai `functie` (die een eigen proces start en erop wacht) in de procespool, nooit in de standaard-executor."""
    return await asyncio.get_running_loop().run_in_executor(_processen, functie, *args)


def _fout(http: int, melding: str, /, **extra: Any) -> HTTPException:
    return HTTPException(http, {"melding": melding, **extra})


def _tijd(waarde) -> str | None:
    return db.aware(waarde).isoformat() if waarde else None


def _document(r, *, gesprekken: list[str] | None = None) -> dict[str, Any]:
    """De metadata van een document, nooit de inhoud. Dit is ook wat de beheerder ziet (K9)."""
    uit = {
        "id": r["id"], "scope": r["scope"], "eigenaar": r["eigenaar"], "titel": r["titel"],
        "bestandsnaam": r["bestandsnaam"], "mimetype": r["mimetype"], "grootte": r["grootte"], "sha256": r["sha256"],
        "paginas": r["paginas"], "tokens_geschat": r["tokens_geschat"], "status": r["status"],
        "weigerreden": r["weigerreden"] or None, "extractor_versie": r["extractor_versie"] or None,
        "virusscan": r["virusscan"] or None,
        "geupload_op": _tijd(r["geupload_op"]), "bijgewerkt_op": _tijd(r["bijgewerkt_op"]),
        "laatst_gebruikt_op": _tijd(r["laatst_gebruikt_op"]), "verloopt_op": _tijd(r["verloopt_op"]),
        "verwijderd_op": _tijd(r["verwijderd_op"]), "verwijderd_door": r["verwijderd_door"] or None,
        "beelden": r["beelden"], "eenheid": r["eenheid"] or PAGINA, "werkgebied_id": r["werkgebied_id"] or None,
    }
    if r["scope"] == PLATFORM:
        uit["verloopt_op"] = None
        uit["kennisbank"] = kennisbank_velden(r)
    if gesprekken is not None:
        uit["gesprekken"] = gesprekken
        uit["in_gebruik"] = len(gesprekken)
    return uit


def kennisbank_velden(r) -> dict[str, Any]:
    """Versie, datum, geldigheid, soort en intrekken van een stuk in de kennisbank (spoor E D8)."""
    return {"versie": r["versie"] or None, "datum": r["datum"] or None, "geldig_vanaf": r["geldig_vanaf"] or None,
            "geldig_tot": r["geldig_tot"] or None,
            "soort": r["soort"] or None, "vervangt": r["vervangt"] or None, "geupload_door": r["geupload_door"] or None,
            "ingetrokken_op": _tijd(r["ingetrokken_op"]), "ingetrokken_door": r["ingetrokken_door"] or None,
            "intrekreden": r["intrekreden"] or None, "voorstel_id": r["kennisvoorstel_id"] or None,
            "eigenaar": r["kennis_eigenaar"] or None, "herbeoordelen_op": r["herbeoordelen_op"] or None}


async def _audit(conn, actie: str, actor: str, rol: str, *, document_id: str = "", eigenaar: str = "",
                 reden: str = "", **details: Any) -> None:
    await conn.execute(insert(db.document_audit).values(
        document_id=document_id, eigenaar=eigenaar, actie=actie, actor=actor, rol=rol, reden=reden,
        details=details, tijdstip=db.utcnow()))


async def _slot_eigenaar(conn, eigenaar: str) -> None:
    """Uploads van één eigenaar na elkaar, zodat de limieten ook tussen replica's kloppen."""
    if conn.dialect.name == "postgresql":
        await conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"documenten:{eigenaar}"})


# --- beleid -------------------------------------------------------------------------------------------------------

async def _beleid_in(conn) -> dict[str, int]:
    rij = (await conn.execute(select(db.documenten_beleid.c.waarden).where(db.documenten_beleid.c.id == 1))).scalar()
    return {**BELEID, **(rij or {})}


async def beleid() -> dict[str, int]:
    async with db.get_engine().connect() as conn:
        return await _beleid_in(conn)


async def zet_beleid(waarden: dict[str, int], door: str) -> dict[str, int]:
    onbekend = set(waarden) - set(BELEID)
    if onbekend:
        raise _fout(422, f"Onbekende instelling: {', '.join(sorted(onbekend))}.")
    for sleutel, waarde in waarden.items():
        if not 1 <= waarde <= BELEID_MAX[sleutel]:
            raise _fout(422, f"{sleutel} moet tussen 1 en {BELEID_MAX[sleutel]} liggen.", veld=sleutel)
    async with db.get_engine().begin() as conn:
        oud = await _beleid_in(conn)
        nieuw = {**oud, **waarden}
        bestaat = (await conn.execute(select(db.documenten_beleid.c.id).where(db.documenten_beleid.c.id == 1))).scalar()
        if bestaat:
            await conn.execute(update(db.documenten_beleid).where(db.documenten_beleid.c.id == 1).values(
                waarden=nieuw, door=door, bijgewerkt=db.utcnow()))
        else:
            await conn.execute(insert(db.documenten_beleid).values(id=1, waarden=nieuw, door=door,
                                                                   bijgewerkt=db.utcnow()))
        await _audit(conn, "beleid", door, "beheerder", oud=oud, nieuw=nieuw)
    return nieuw


# --- de controle vóór het document er is -------------------------------------------------------------------------

def soort_van(bestandsnaam: str) -> tuple[str, str] | None:
    """(soort, mimetype) bij de extensie, of None."""
    naam = bestandsnaam.lower()
    return next((v for ext, v in SOORTEN.items() if naam.endswith(ext)), None)


def soort_fout(bestandsnaam: str, mimetype: str, inhoud: bytes) -> str | None:
    """Type op inhoud, niet op naam (D6.2): extensie, mimetype en inhoud moeten hetzelfde zeggen. Een PDF: de magic
    bytes en `application/pdf`. Een tekstbestand (4c): geldige UTF-8 zonder NUL, geen PDF of zip, en een mimetype dat
    niet tegenspreekt (een browser stuurt bij `.md` vaak `application/octet-stream`)."""
    if not inhoud:
        return "Het bestand is leeg."
    soort = soort_van(bestandsnaam)
    if soort is None:
        return "Lex leest PDF-, Word-, tekst- en Markdown-bestanden (.pdf, .docx, .txt, .md)."
    if soort[0] == "docx":
        if mimetype not in _DOCX_MIMETYPES:
            return f"Het type {mimetype} past niet bij een Word-document."
        if not inhoud.startswith(b"PK\x03\x04"):
            return "De inhoud van dit bestand is geen Word-document (.docx)."
        return None
    if soort[0] == "pdf":
        if mimetype != MIMETYPE:
            return f"Het type {mimetype or '(geen)'} past niet bij een PDF."
        if not inhoud.startswith(b"%PDF-"):
            return "De inhoud van dit bestand is geen PDF."
        return None
    if mimetype not in _TEKST_MIMETYPES:
        return f"Het type {mimetype} past niet bij een tekstbestand."
    if inhoud.startswith((b"%PDF-", b"PK\x03\x04")) or b"\x00" in inhoud:
        return "De inhoud van dit bestand is geen tekst."
    try:
        inhoud.decode("utf-8-sig")
    except UnicodeDecodeError:
        return "Dit tekstbestand is geen UTF-8. Sla het op als UTF-8 en upload het opnieuw."
    return None


async def weiger_vooraf(eigenaar: str, bestandsnaam: str, status: int, code: str, melding: str, *,
                        actor: str | None = None, rol: str = "gebruiker", **details: Any) -> HTTPException:
    """Een upload die al bij de deur stopt: er komt geen document, wel een auditregel (eigen transactie, want de
    weigering zelf is een HTTP-fout). `actor` en `rol` zijn wie het deed: zonder de eigenaar zelf, bij de kennisbank
    de beheerder (de eigenaar is daar `KENNISBANK`, AD13)."""
    async with db.get_engine().begin() as conn:
        await _audit(conn, "geweigerd", actor or eigenaar, rol, eigenaar=eigenaar, reden=code,
                     bestandsnaam=bestandsnaam, **details)
    logger.info("document_geweigerd", extra={"categorie": "documenten", "reden": code})
    return _fout(status, melding, code=code)


def _titel(bestandsnaam: str, titel: str | None) -> str:
    if titel and titel.strip():
        return titel.strip()[:300]
    naam = bestandsnaam.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    ext = next((e for e in SOORTEN if naam.lower().endswith(e)), "")
    return (naam[:-len(ext)] if ext else naam)[:300] or "Document"


#: Titels die een programma invult als er geen is, of die alleen de bron noemen.
_LEGE_TITEL = re.compile(r"^(untitled|naamloos|document\d*|titel|title|microsoft word - .*|.*\.(docx?|odt|pdf|rtf))$",
                         re.IGNORECASE)


def metadata_titel(titel: object) -> str | None:
    """De titel uit de metadata van de PDF als die iets zegt (bevinding B6, proef op acceptatie 1 dec 2026), anders
    None: een lege titel, een standaardtitel van een programma of een bestandsnaam."""
    if not isinstance(titel, str):
        return None
    titel = " ".join(titel.split())
    if len(titel) < 3 or _LEGE_TITEL.match(titel):
        return None
    return titel[:300]


async def _gebruikt(conn, ids: list[str], dagen: int) -> None:
    """Gebruik schuift de vervaldatum op (K7)."""
    if not ids:
        return
    nu = db.utcnow()
    d = db.documenten.c
    await conn.execute(update(db.documenten).where(d.id.in_(ids), d.status.in_(ACTIEF), d.scope != PLATFORM)
                       .values(laatst_gebruikt_op=nu, verloopt_op=nu + timedelta(days=dagen)))


@dataclass(frozen=True)
class Kennisstuk:
    """Wat een upload naar de kennisbank meedraagt (5f, spoor E D8): wie het doet en de gegevens van het stuk."""
    door: str
    versie: str = ""
    datum: str = ""
    geldig_tot: str = ""
    soort: str = ""
    vervangt: str = ""
    #: Het kennisvoorstel waaruit het stuk komt (plan contenttoets-bronnen, T3); leeg bij een eigen upload.
    voorstel: str = ""
    #: Wie in de organisatie het stuk bijhoudt (P7); leeg = onbekend.
    eigenaar: str = ""
    #: Het begin van de gelding (ADR-020 R3); leeg = onbekend.
    geldig_vanaf: str = ""


#: Na hoeveel dagen een stuk zonder einddatum opnieuw bekeken wordt (P7: standaard een jaar na opname).
HERBEOORDELEN_NA_DAGEN = 365


def herbeoordelen_op(geldig_tot: str, vanaf: datetime | None = None) -> str:
    """De datum waarop de beheerder een stuk opnieuw bekijkt: een jaar na `vanaf` (standaard nu) bij een stuk zonder
    einddatum, leeg met een einddatum (dan vervalt het vanzelf)."""
    if geldig_tot:
        return ""
    return ((vanaf or db.utcnow()) + timedelta(days=HERBEOORDELEN_NA_DAGEN)).date().isoformat()


#: De eigenaar van elk stuk in de kennisbank. Geen geldige userid (`users._USERID_RE`), dus geen gebruiker leest of
#: wijzigt het als eigen document; wie het uploadde staat in `geupload_door` en de audit.
KENNISBANK = "@kennisbank"


def _limietfout(regels: dict[str, int], aantal: int, bytes_: int, grootte: int,
                kennis: Kennisstuk | None) -> tuple[int, str, str] | None:
    """De weigering als een upload de limiet van de gebruiker (of van de kennisbank) overschrijdt, anders None."""
    if kennis is not None:
        if aantal >= regels["max_kennisbank"]:
            return (409, "limiet_aantal", f"De kennisbank heeft al {aantal} stukken; het maximum is "
                                          f"{regels['max_kennisbank']}.")
        if bytes_ + grootte > regels["max_mb_kennisbank"] * 1024 * 1024:
            return (409, "limiet_omvang", f"De kennisbank is samen groter dan {regels['max_mb_kennisbank']} MB.")
        return None
    if aantal >= regels["max_per_gebruiker"]:
        return (409, "limiet_aantal", f"Je hebt al {aantal} documenten; het maximum is {regels['max_per_gebruiker']}. "
                                      "Verwijder er eerst een.")
    if bytes_ + grootte > regels["max_mb_per_gebruiker"] * 1024 * 1024:
        return (409, "limiet_omvang", f"Je documenten zijn samen groter dan {regels['max_mb_per_gebruiker']} MB. "
                                      "Verwijder er eerst een.")
    return None


#: Een weigering vóór er een document is: (HTTP-status, code, melding, details voor de audit).
Weigering = tuple[int, str, str, dict[str, Any]]


async def ontvang(eigenaar: str, bestandsnaam: str, mimetype: str, inhoud: bytes,
                  titel: str | None = None, *, kennis: Kennisstuk | None = None,
                  werkgebied_id: str | None = None) -> tuple[dict[str, Any], bool]:
    """Bewaar een upload met status `ontvangen`. Geeft `(document, nieuw)`: bij een dubbel het bestaande document
    met `nieuw` False, en dan verwerkt niemand het opnieuw.

    Met `kennis` is het een stuk voor de kennisbank (5f): eigenaar `KENNISBANK`, scope `platform`, de limiet van de
    kennisbank (ingetrokken versies tellen mee: hun inhoud blijft), en de beheerder in de audit. Met `werkgebied_id`
    wordt het in dezelfde transactie gedeeld (5e): lukt delen niet, dan blijft er ook geen document achter (AD6)."""
    actor, rol = (kennis.door, "beheerder") if kennis is not None else (eigenaar, "gebruiker")
    if kennis is not None:
        eigenaar = KENNISBANK
    try:
        async with db.get_engine().begin() as conn:
            document, nieuw, weigering = await bewaar(conn, eigenaar, bestandsnaam, mimetype, inhoud, titel, kennis)
            if weigering is None:
                if werkgebied_id is not None:
                    document = {**await _deel_in(conn, document["id"], eigenaar, werkgebied_id),
                                **({"bestond": True} if not nieuw else {})}
                return document, nieuw
    except IntegrityError:
        # Twee gelijke uploads tegelijk: de unieke index liet er één door; geef die. Is die intussen geweigerd of
        # verwijderd (of kwam de fout van iets anders), dan een melding in plaats van een kale 500.
        sha = hashlib.sha256(inhoud).hexdigest()
        async with db.get_engine().connect() as conn:
            bestaand = (await conn.execute(select(db.documenten).where(
                db.documenten.c.eigenaar == eigenaar, db.documenten.c.sha256 == sha,
                db.documenten.c.status.in_(ACTIEF)))).mappings().first()
        if bestaand is None:
            raise _fout(409, "Dit document werd tegelijk al geüpload en is intussen niet meer beschikbaar. "
                             "Probeer het opnieuw.", code="gelijktijdig") from None
        if werkgebied_id is not None:
            return {**await deel(bestaand["id"], eigenaar, werkgebied_id), "bestond": True}, False
        return {**_document(bestaand), "bestond": True}, False
    status, code, melding, details = weigering
    raise await weiger_vooraf(eigenaar, bestandsnaam, status, code, melding, actor=actor, rol=rol, **details)


async def bewaar(conn, eigenaar: str, bestandsnaam: str, mimetype: str, inhoud: bytes, titel: str | None,
                 kennis: Kennisstuk | None) -> tuple[dict[str, Any], bool, Weigering | None]:
    """Het werk van `ontvang` in een transactie van de aanroeper, zodat die er meer in kan doen (delen, een voorstel
    afsluiten, AD6) en alles samen terugdraait. Geeft `(document, nieuw, None)`, of `({}, False, weigering)`: de
    aanroeper schrijft de weigering na het terugdraaien in de audit (`weiger_vooraf`). `eigenaar` is bij `kennis` al
    `KENNISBANK`."""
    reden = soort_fout(bestandsnaam, mimetype, inhoud)
    if reden:
        return {}, False, (415, "type", reden, {"mimetype": mimetype, "grootte": len(inhoud)})
    actor, rol = (kennis.door, "beheerder") if kennis is not None else (eigenaar, "gebruiker")
    sha = hashlib.sha256(inhoud).hexdigest()
    telt = ACTIEF + ((INGETROKKEN,) if kennis is not None else ())
    await _slot_eigenaar(conn, eigenaar)
    regels = await _beleid_in(conn)
    d = db.documenten.c
    bestaand = (await conn.execute(select(db.documenten).where(
        d.eigenaar == eigenaar, d.sha256 == sha, d.status.in_(telt)))).mappings().first()
    if bestaand and bestaand["status"] == INGETROKKEN:
        raise _fout(409, "Dit bestand staat al in de kennisbank als ingetrokken versie.", code="ingetrokken",
                    document_id=bestaand["id"])
    if bestaand:
        await _gebruikt(conn, [bestaand["id"]], regels["bewaardagen"])
        rij = (await conn.execute(select(db.documenten).where(d.id == bestaand["id"]))).mappings().one()
        return {**_document(rij), "bestond": True}, False, None
    if kennis is not None and kennis.vervangt:
        await toets_vervangt(conn, kennis.vervangt, slot=True)
    aantal, bytes_ = (await conn.execute(select(func.count(), func.coalesce(func.sum(d.grootte), 0)).where(
        d.eigenaar == eigenaar, d.status.in_(telt)))).one()
    weigering = _limietfout(regels, aantal, bytes_, len(inhoud), kennis)
    if weigering is not None:
        return {}, False, (*weigering, {"grootte": len(inhoud)})
    nu = db.utcnow()
    doc_id = str(uuid.uuid4())
    extra = ({"scope": PLATFORM, "versie": kennis.versie, "datum": kennis.datum,
              "geldig_tot": kennis.geldig_tot, "geldig_vanaf": kennis.geldig_vanaf, "soort": kennis.soort,
              "vervangt": kennis.vervangt,
              "geupload_door": kennis.door, "kennisvoorstel_id": kennis.voorstel,
              "kennis_eigenaar": kennis.eigenaar, "herbeoordelen_op": herbeoordelen_op(kennis.geldig_tot, nu)}
             if kennis is not None else {"scope": PRIVE})
    await conn.execute(insert(db.documenten).values(
        id=doc_id, eigenaar=eigenaar,
        titel=_titel(bestandsnaam, titel), bestandsnaam=bestandsnaam[:255],
        mimetype=(soort_van(bestandsnaam) or ("", mimetype))[1],
        grootte=len(inhoud), sha256=sha, paginas=0, tokens_geschat=0, status="ontvangen",
        eenheid=PAGINA if (soort_van(bestandsnaam) or ("pdf",))[0] == "pdf" else BLOK,
        weigerreden="", extractor_versie="", virusscan="", geupload_op=nu, bijgewerkt_op=nu,
        laatst_gebruikt_op=nu, verloopt_op=nu + timedelta(days=regels["bewaardagen"]), **extra))
    await conn.execute(insert(db.document_bestanden).values(document_id=doc_id, inhoud=inhoud))
    await _audit(conn, "geupload", actor, rol, document_id=doc_id, eigenaar=eigenaar,
                 grootte=len(inhoud), sha256=sha, mimetype=mimetype,
                 **({"vervangt": kennis.vervangt} if kennis is not None and kennis.vervangt else {}),
                 **({"voorstel": kennis.voorstel} if kennis is not None and kennis.voorstel else {}))
    rij = (await conn.execute(select(db.documenten).where(d.id == doc_id))).mappings().one()
    return _document(rij), True, None


async def toets_vervangt(conn, vervangt: str, *, slot: bool = False) -> None:
    """De versie die een nieuw stuk vervangt (spoor E D8): een geldend stuk uit de kennisbank (404, 409 `niet_geldend`),
    waarvan nog geen andere nieuwe versie onderweg of klaar is (409 `al_vervangen`, AD7: anders golden er twee). Met
    `slot` onder het rij-slot van de vorige; de uploads naar de kennisbank lopen al na elkaar (`_slot_eigenaar`)."""
    d = db.documenten.c
    q = select(db.documenten).where(d.id == vervangt, d.scope == PLATFORM)
    vorige = (await conn.execute(q.with_for_update() if slot else q)).mappings().first()
    if vorige is None:
        raise _fout(404, "Onbekend stuk in de kennisbank.")
    if vorige["status"] != "klaar":
        raise _fout(409, "Alleen een geldende versie kun je vervangen.", code="niet_geldend", status=vorige["status"])
    andere = (await conn.execute(select(d.id).where(d.scope == PLATFORM, d.vervangt == vervangt,
                                                    d.status.in_(ACTIEF)))).scalar()
    if andere is not None:
        raise _fout(409, "Van dit stuk is al een nieuwe versie geüpload.", code="al_vervangen", document_id=andere)


# --- de verwerking ------------------------------------------------------------------------------------------------

def _extraheer_in_proces(inhoud: bytes, timeout_s: float, max_paginas: int | None = None,
                         soort: str = "pdf") -> dict[str, Any]:
    """Start `documenten_extractie` als eigen proces (`-I`: geen omgeving, geen scriptmap op het pad) en lees één
    JSON-object. Een time-out of een kapot proces is een weigering, nooit een exceptie naar boven. Met `max_paginas`
    weigert het proces een te grote PDF vóór het tekst leest; een andere `soort` leest het in blokken (stand `tekst`)."""
    if soort != "pdf":
        opdracht = [sys.executable, "-I", str(_SCRIPT), "tekst", soort]
    else:
        opdracht = [sys.executable, "-I", str(_SCRIPT), *([str(int(max_paginas))] if max_paginas is not None else [])]
    try:
        uit = subprocess.run(  # noqa: S603 – vaste opdracht: deze interpreter met ons eigen script
            opdracht, input=inhoud, capture_output=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired:
        return {"fout": "tijd"}
    if uit.returncode != 0:
        return {"fout": "onleesbaar"}
    try:
        resultaat = json.loads(uit.stdout)
    except ValueError:
        return {"fout": "onleesbaar"}
    return resultaat if isinstance(resultaat, dict) else {"fout": "onleesbaar"}


#: Zoveel paginabeelden houdt het proces vast (per document, pagina en hash van het bestand): Lex vraagt in een beurt
#: dezelfde pagina vaak opnieuw (elke modelronde), en renderen kost een proces.
MAX_BEELDCACHE = 32
_beeldcache: OrderedDict[tuple[str, int, str], bytes] = OrderedDict()


def _render_in_proces(inhoud: bytes, pagina: int, timeout_s: float) -> bytes | None:
    """Het beeld van één pagina uit `documenten_extractie` in een eigen proces (stand `beeld`), of None."""
    opdracht = [sys.executable, "-I", str(_SCRIPT), "beeld", str(int(pagina)), str(extractie.MAX_BEELD_PX)]
    try:
        uit = subprocess.run(  # noqa: S603 – vaste opdracht: deze interpreter met ons eigen script
            opdracht, input=inhoud, capture_output=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired:
        return None
    return uit.stdout if uit.returncode == 0 and uit.stdout.startswith(b"\x89PNG") else None


async def paginabeeld(document_id: str, eigenaar: str, nummer: int, timeout_s: float = 30.0) -> bytes:
    """Het beeld van pagina `nummer` als PNG (ADR-019 fase 6), voor Lex om een tabel of schema in een afbeelding te lezen.
    Nooit een vindplaats of citaat: dat blijft de tekstlaag. Telt als gebruik."""
    async with db.get_engine().begin() as conn:
        rij = await _leesbaar(conn, document_id, eigenaar)
        _klaar(rij)
        if (rij["eenheid"] or PAGINA) != PAGINA:
            raise _fout(404, "Dit document heeft geen pagina's.")
        if not 1 <= nummer <= rij["paginas"]:
            raise _fout(404, "Deze pagina heeft het document niet.")
        await _gebruikt(conn, [document_id], (await _beleid_in(conn))["bewaardagen"])
        sleutel = (document_id, nummer, rij["sha256"])
        if sleutel in _beeldcache:
            _beeldcache.move_to_end(sleutel)
            return _beeldcache[sleutel]
        inhoud = (await conn.execute(select(db.document_bestanden.c.inhoud).where(
            db.document_bestanden.c.document_id == document_id))).scalar()
    if inhoud is None:
        raise _fout(409, "Dit document is niet te lezen.")
    png = await _in_proces(_render_in_proces, bytes(inhoud), nummer, timeout_s)
    if png is None:
        raise _fout(422, "Deze pagina kon niet als beeld worden gemaakt.")
    _beeldcache[sleutel] = png
    while len(_beeldcache) > MAX_BEELDCACHE:
        _beeldcache.popitem(last=False)
    return png


def beoordeel(resultaat: dict[str, Any], max_paginas: int) -> str | None:
    """De reden om een geëxtraheerd document te weigeren (een code uit `WEIGERREDENEN` of een zin), of None."""
    if resultaat.get("fout") == "te_veel_paginas" and isinstance(resultaat.get("paginas"), int):
        return f"Dit document heeft {resultaat['paginas']} pagina's; het maximum is {max_paginas}."
    if resultaat.get("fout"):
        return resultaat["fout"] if resultaat["fout"] in WEIGERREDENEN else "onleesbaar"
    paginas = resultaat.get("paginas")
    if not isinstance(paginas, list) or not paginas or not all(isinstance(p, str) for p in paginas):
        return "onleesbaar"
    if len(paginas) > max_paginas:
        return f"Dit document heeft {len(paginas)} pagina's; het maximum is {max_paginas}."
    met_tekst = sum(1 for p in paginas if len(re.sub(r"\s", "", p)) >= MIN_TEKENS_PAGINA)
    # Een PDF zonder tekstlaag (D6.2): geen OCR in v1. Een paar lege pagina's (een schutblad) mag.
    if met_tekst == 0 or met_tekst * 2 < len(paginas):
        return "scan"
    return None


def beoordeel_blokken(resultaat: dict[str, Any], max_paginas: int) -> str | None:
    """De reden om een tekstbestand te weigeren, of None (4c). Een document zonder pagina's houdt zich aan dezelfde grens
    `max_paginas` als een PDF, gemeten in tekst: een pagina is `TEKENS_PER_PAGINA` tekens."""
    if resultaat.get("fout"):
        return resultaat["fout"] if resultaat["fout"] in WEIGERREDENEN else "onleesbaar"
    blokken = resultaat.get("blokken")
    if not isinstance(blokken, list) or not blokken or not all(
            isinstance(b, dict) and isinstance(b.get("tekst"), str) and isinstance(b.get("soort"), str) for b in blokken):
        return "onleesbaar"
    paginas = -(-sum(len(b["tekst"]) for b in blokken) // TEKENS_PER_PAGINA)
    if paginas > max_paginas:
        return f"Dit document is ongeveer {paginas} pagina's tekst; het maximum is {max_paginas}."
    return None


def _regels(tekst: str) -> list[tuple[int, int, str]]:
    """De niet-lege regels van een pagina als (start, eind, tekst) in codepoints."""
    uit, pos = [], 0
    for regel in tekst.split("\n"):
        if regel.strip():
            uit.append((pos, pos + len(regel), regel.strip()))
        pos += len(regel) + 1
    return uit


def masker(paginas: list[str]) -> list[list[list[int]]]:
    """Per pagina de spans van kop- en voetregels: de eerste of laatste regel die (met cijfers gelijkgesteld, voor een
    paginanummer) op minstens `KOPREGEL_DEEL` van de pagina's, en minstens drie, terugkomt.

    Ook de tweede regel van boven of onder, als die kort is, er minstens twee andere regels overblijven en haar laatste
    getal meeloopt met het paginanummer (een paginateller): PDFium zet een voetregel vaak in tekenvolgorde, dus direct
    onder de kop ("Versie 2026-11 · pagina 3", proef op acceptatie 1 dec 2026). Een inhoudsregel met een getal dat niet
    met de pagina meeloopt, blijft zo buiten het masker."""
    uit: list[list[list[int]]] = [[] for _ in paginas]
    if len(paginas) < 3:
        return uit
    regels = [_regels(p) for p in paginas]
    drempel = max(3, int(len(paginas) * KOPREGEL_DEEL + 0.999))

    def kandidaat(r: list[tuple[int, int, str]], plek: int, pagina: int) -> str | None:
        if plek in (0, -1):
            return re.sub(r"\d+", "#", r[plek][2]) if len(r) > 1 else None
        if len(r) <= 3:  # eerst: een pagina met één regel heeft geen tweede regel (titelblad, nameting 2 dec 2026)
            return None
        tekst = r[plek][2]
        getallen = re.findall(r"\d+", tekst)
        if len(tekst) <= MAX_TWEEDE_KOPREGEL and getallen and len(getallen[-1]) <= 6:
            # De vorm draagt het verschil met de pagina: alleen een teller valt op elke pagina samen.
            return re.sub(r"\d+", "#", tekst) + f"\x00{int(getallen[-1]) - pagina}"
        return None

    for plek in (0, -1, 1, -2):
        vormen: dict[str, int] = {}
        per_pagina = [kandidaat(r, plek, i) if r else None for i, r in enumerate(regels, 1)]
        for vorm in per_pagina:
            if vorm:
                vormen[vorm] = vormen.get(vorm, 0) + 1
        vaak = {v for v, n in vormen.items() if n >= drempel}
        for i, vorm in enumerate(per_pagina):
            if vorm in vaak:
                span = [regels[i][plek][0], regels[i][plek][1]]
                if span not in uit[i]:
                    uit[i].append(span)
    for spans in uit:
        spans.sort()
    return uit


def _knip(tekst: str, start: int, eind: int) -> list[tuple[int, int]]:
    """Een stuk tekst in spans van hoogstens `CHUNK_TEKENS`, liefst op een lege regel, dan een regeleinde, dan een
    zinseinde, dan een spatie."""
    uit = []
    while eind - start > CHUNK_TEKENS:
        venster = tekst[start:start + CHUNK_TEKENS]
        knip = -1
        for scheiding in ("\n\n", "\n", ". ", " "):
            plek = venster.rfind(scheiding)
            if plek > CHUNK_TEKENS // 3:
                knip = plek + len(scheiding)
                break
        knip = start + (knip if knip > 0 else CHUNK_TEKENS)
        uit.append((start, knip))
        start = knip
    if tekst[start:eind].strip():
        uit.append((start, eind))
    return uit


def chunks(tekst: str, spans: list[list[int]]) -> list[tuple[int, int]]:
    """De zoekeenheden van één pagina: spans in de tekst buiten het masker, met inhoud."""
    uit: list[tuple[int, int]] = []
    pos = 0
    for s, e in [*spans, [len(tekst), len(tekst)]]:
        if s > pos:
            uit.extend(c for c in _knip(tekst, pos, s) if tekst[c[0]:c[1]].strip())
        pos = max(pos, e)
    return uit


async def _naar(document_id: str, van: str, naar: str, **waarden: Any) -> bool:
    """Zet de status alleen als hij nog `van` is: een document dat intussen verwijderd werd, verwerkt niemand meer."""
    async with db.get_engine().begin() as conn:
        r = await conn.execute(update(db.documenten).where(
            db.documenten.c.id == document_id, db.documenten.c.status == van).values(
            status=naar, bijgewerkt_op=db.utcnow(), **waarden))
        return r.rowcount == 1


async def _wis_inhoud(conn, document_id: str) -> None:
    for tabel in (db.document_bestanden, db.document_paginas, db.document_chunks, db.document_verwijzingen,
                  db.document_gebruik):
        await conn.execute(delete(tabel).where(tabel.c.document_id == document_id))


async def _vorige_geldt(conn, vorige_id: str) -> bool:
    vorige = (await conn.execute(select(db.documenten.c.status).where(
        db.documenten.c.id == vorige_id, db.documenten.c.scope == PLATFORM).with_for_update())).scalar()
    return vorige == "klaar"


async def weiger(document_id: str, reden: str) -> None:
    """Een document dat de verwerking niet haalt: status `geweigerd` met de reden in woorden, en zonder inhoud."""
    async with db.get_engine().begin() as conn:
        await _weiger_in(conn, document_id, reden)


async def _weiger_in(conn, document_id: str, reden: str) -> None:
    melding = WEIGERREDENEN.get(reden, reden)
    rij = (await conn.execute(select(db.documenten.c.eigenaar, db.documenten.c.status).where(
        db.documenten.c.id == document_id).with_for_update())).first()
    if rij is None or rij.status not in ACTIEF:
        return
    await _wis_inhoud(conn, document_id)
    await conn.execute(update(db.documenten).where(db.documenten.c.id == document_id).values(
        status="geweigerd", weigerreden=melding, bijgewerkt_op=db.utcnow()))
    await _audit(conn, "geweigerd", "systeem", "systeem", document_id=document_id, eigenaar=rij.eigenaar,
                 reden=reden if reden in WEIGERREDENEN else "inhoud")
    logger.info("document_geweigerd", extra={"categorie": "documenten", "document_id": document_id,
                                             "reden": reden if reden in WEIGERREDENEN else "inhoud"})


def koppen(paginas: list[str], soorten: list[str | None] | None) -> list[str | None]:
    """Per pagina of blok de dichtstbijzijnde kop ervóór (plan fase 5, 5g): bij een document met blokken (4c) de tekst van
    het laatste blok met soort `kop` vóór dit blok, zodat een alinea weet onder welk kopje ze staat. Een kop zelf krijgt de
    kop vóór hem. Een PDF heeft geen structuurlaag: daar is het overal None."""
    if soorten is None:
        return [None] * len(paginas)
    uit: list[str | None] = []
    huidig: str | None = None
    for tekst, soort in zip(paginas, soorten, strict=True):
        uit.append(huidig)
        if soort == "kop" and tekst.strip():
            huidig = " ".join(tekst.split())[:300]
    return uit


async def _vul_fulltext(conn, document_id: str) -> None:
    """De fulltext per chunk, uit de canonieke paginatekst: `dutch` (gestemd) en `simple` (exacte termen).

    Een woord dat in een PDF aan het eind van een regel is afgebroken, staat in de tekstlaag met U+FFFE op de plek van
    het streepje (`AFBREEKTEKEN`; meting 4d, 3 dec 2026: zoeken op "pachtovereenkomst" vond niets). De index neemt het
    woord daarom aaneen op, en bij een chunk met zo'n teken ook met een streepje ("WOZ-waarde"); de tekst zelf blijft
    canoniek.

    Context zonder model (plan fase 5, 5g; D5): de kop waaronder de chunk staat en de titel van het document gaan mee in
    de index, met een lager gewicht dan de tekst (tekst A, kop B, titel C). Ze staan alleen in de index: de tekst van een
    treffer en zijn offsets blijven die van de paginatekst, en een citaat rust nooit op de titel of de kop."""
    if conn.dialect.name != "postgresql":
        return
    await conn.execute(text(
        "UPDATE document_chunks AS c SET tsv = setweight("
        "to_tsvector('dutch', replace(substr(p.tekst, c.start + 1, c.eind - c.start), chr(65534), '')) || "
        "to_tsvector('simple', replace(substr(p.tekst, c.start + 1, c.eind - c.start), chr(65534), '')) || "
        "CASE WHEN strpos(substr(p.tekst, c.start + 1, c.eind - c.start), chr(65534)) > 0 "
        "THEN to_tsvector('simple', replace(substr(p.tekst, c.start + 1, c.eind - c.start), chr(65534), '-')) "
        "ELSE ''::tsvector END, 'A') || "
        "setweight(to_tsvector('dutch', coalesce(c.kop, '')) || to_tsvector('simple', coalesce(c.kop, '')), 'B') || "
        "setweight(to_tsvector('dutch', d.titel) || to_tsvector('simple', d.titel), 'C') "
        "FROM document_paginas AS p, documenten AS d "
        "WHERE c.document_id = :id AND p.document_id = c.document_id AND p.nummer = c.pagina "
        "AND d.id = c.document_id"), {"id": document_id})


async def herindexeer(limiet: int = HERINDEX_PER_RONDE) -> int:
    """Indexeer de documenten met een oudere index opnieuw (`INDEX_VERSIE`): de kop per chunk uit de soort van de blokken
    en de fulltext, zonder nieuwe extractie. Idempotent en veilig op elke replica (`skip_locked`). Geeft het aantal."""
    d = db.documenten.c
    mislukt = 0
    async with db.get_engine().begin() as conn:
        # Een document waarbij het al mislukte (`-INDEX_VERSIE`) komt pas bij een volgende indexversie terug: anders liep
        # de lus in `lus` er elke keer op vast (AD4).
        ids = list((await conn.execute(select(d.id).where(
            d.status.in_(("klaar", INGETROKKEN)), d.index_versie < INDEX_VERSIE, d.index_versie != -INDEX_VERSIE)
            .order_by(d.id).limit(limiet).with_for_update(skip_locked=True))).scalars())
        for document_id in ids:
            try:
                async with conn.begin_nested():
                    await _herindexeer_een(conn, document_id)
            except Exception:  # noqa: BLE001 – één document houdt de rest niet tegen
                logger.exception("document_herindexeren_mislukt", extra={"categorie": "documenten",
                                                                         "document_id": document_id})
                mislukt += 1
                await conn.execute(update(db.documenten).where(d.id == document_id).values(index_versie=-INDEX_VERSIE))
    if ids:
        logger.info("documenten_herindexeerd", extra={"categorie": "documenten", "aantal": len(ids) - mislukt,
                                                      "mislukt": mislukt, "index_versie": INDEX_VERSIE})
    return len(ids)


async def _herindexeer_een(conn, document_id: str) -> None:
    d, p, c = db.documenten.c, db.document_paginas.c, db.document_chunks.c
    rijen = (await conn.execute(select(p.nummer, p.tekst, p.soort).where(p.document_id == document_id)
                                .order_by(p.nummer))).all()
    soorten = [r.soort for r in rijen]
    per_pagina = koppen([r.tekst for r in rijen], soorten if any(soorten) else None)
    for r, kop in zip(rijen, per_pagina, strict=True):
        await conn.execute(update(db.document_chunks).where(
            c.document_id == document_id, c.pagina == r.nummer).values(kop=kop))
    await _vul_fulltext(conn, document_id)
    await conn.execute(update(db.documenten).where(d.id == document_id).values(index_versie=INDEX_VERSIE))


def beeld_dekking(beelden: list[dict[str, Any]]) -> float:
    """Welk deel van de pagina de afbeeldingen samen beslaan (overlap één keer geteld, op een raster)."""
    vakjes = set()
    for b in beelden:
        x0, y0, x1, y1 = b["vak"]
        vakjes |= {(x, y) for x in range(int(x0 * _RASTER), max(int(x0 * _RASTER) + 1, round(x1 * _RASTER)))
                   for y in range(int(y0 * _RASTER), max(int(y0 * _RASTER) + 1, round(y1 * _RASTER)))}
    return min(1.0, len(vakjes) / _RASTER ** 2)


def alleen_beeld(tekst: str, spans: list[list[int]], beelden: list[dict[str, Any]] | None) -> bool | None:
    """Of de pagina alleen uit beeld bestaat: afbeeldingen beslaan `ALLEEN_BEELD_DEKKING` van de pagina en buiten kop-
    en voetregel staat minder dan `MAX_TEKENS_BIJ_BEELD` tekens tekst. Een gescande bijlage in een document met tekst
    komt zo boven, ook al telt de controle bij het uploaden haar kopregel als tekst. None als de afbeeldingen onbekend zijn."""
    if beelden is None:
        return None
    if not beelden or beeld_dekking(beelden) < ALLEEN_BEELD_DEKKING:
        return False
    weg = sorted((max(0, a), min(len(tekst), e)) for a, e in spans or [])
    inhoud, plek = [], 0
    for a, e in weg:
        inhoud.append(tekst[plek:max(plek, a)])
        plek = max(plek, e)
    inhoud.append(tekst[plek:])
    return len(re.sub(r"\s", "", "".join(inhoud))) < MAX_TEKENS_BIJ_BEELD


def beeldstand(paginas: list[str], maskers: list[list[list[int]]], beelden: list[Any] | None) -> dict[str, list[int]] | None:
    """Per document de pagina's met een afbeelding en de pagina's die alleen beeld zijn (1-geïndexeerd)."""
    if not isinstance(beelden, list) or len(beelden) != len(paginas) or any(b is None for b in beelden):
        return None
    return {"met_beeld": [i for i, b in enumerate(beelden, 1) if b],
            "alleen_beeld": [i for i, (t, m, b) in enumerate(zip(paginas, maskers, beelden, strict=True), 1) if alleen_beeld(t, m, b)]}


def _vastlegging(document_id: str, paginas: list[str], beelden: list[Any] | None,
                 soorten: list[str] | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, list[int]] | None]:
    """Wat `_leg_vast` schrijft, puur berekend: de rijen van de pagina's, de chunks en de beeldstand."""
    maskers = masker(paginas) if soorten is None else [[] for _ in paginas]
    per_pagina = beelden if isinstance(beelden, list) and len(beelden) == len(paginas) else [None] * len(paginas)
    per_soort = soorten if soorten is not None else [None] * len(paginas)
    pagina_rijen = [{"document_id": document_id, "nummer": i, "tekst": tekst, "teksthash": tekst_hash(tekst),
                     "masker": maskers[i - 1], "beelden": per_pagina[i - 1], "soort": per_soort[i - 1]}
                    for i, tekst in enumerate(paginas, 1)]
    per_kop = koppen(paginas, soorten)
    rijen = [{"document_id": document_id, "pagina": i, "start": s, "eind": e, "kop": per_kop[i - 1]}
             for i, tekst in enumerate(paginas, 1) for s, e in chunks(tekst, maskers[i - 1])]
    stand = beeldstand(paginas, maskers, beelden) if soorten is None else None
    return pagina_rijen, rijen, stand


async def _leg_vast(document_id: str, paginas: list[str], titel: str | None = None,
                    beelden: list[Any] | None = None, soorten: list[str] | None = None) -> bool:
    """De pagina's, de zoekeenheden en de stand `klaar`. Een titel uit de metadata vervangt alleen een titel die uit
    de bestandsnaam kwam; een titel die de gebruiker bij de upload gaf, blijft. `beelden` is per pagina de lijst
    afbeeldingen uit de extractie (of None: onbekend). Met `soorten` zijn het blokken (4c): zonder masker en zonder
    afbeeldingen, elk met zijn soort."""
    # Het rekenwerk (masker, hashes, chunks, beeldstand) over misschien miljoenen tekens buiten de event loop (AD3).
    pagina_rijen, rijen, stand = await asyncio.to_thread(_vastlegging, document_id, paginas, beelden, soorten)
    async with db.get_engine().begin() as conn:
        rij = (await conn.execute(select(db.documenten.c.status, db.documenten.c.titel, db.documenten.c.bestandsnaam,
                                         db.documenten.c.scope, db.documenten.c.vervangt, db.documenten.c.geupload_door)
                                  .where(db.documenten.c.id == document_id).with_for_update())).first()
        if rij is None or rij.status != "verwerken":
            return False
        if rij.scope == PLATFORM and rij.vervangt and not await _vorige_geldt(conn, rij.vervangt):
            # De vorige versie geldt intussen niet meer (ingetrokken, of een andere nieuwe versie was eerder klaar):
            # dan zou deze ernaast gelden (AD7). Weigeren in dezelfde transactie.
            await _weiger_in(conn, document_id, "vervangt_niet_geldend")
            return False
        nieuwe_titel = {"titel": titel} if titel and rij.titel == _titel(rij.bestandsnaam, None) else {}
        await conn.execute(insert(db.document_paginas), pagina_rijen)
        if rijen:
            await conn.execute(insert(db.document_chunks), rijen)
        tekens = sum(len(p) for p in paginas)
        versie = extractie.VERSIE if soorten is None else extractie.TEKSTVERSIE
        eigenaar = (await conn.execute(update(db.documenten).where(db.documenten.c.id == document_id).values(
            status="klaar", paginas=len(paginas), tokens_geschat=-(-tekens // TEKENS_PER_TOKEN),
            extractor_versie=versie, bijgewerkt_op=db.utcnow(), index_versie=INDEX_VERSIE,
            beelden=stand,
            **nieuwe_titel).returning(db.documenten.c.eigenaar))).scalar_one()
        # Na de titel: die gaat mee in de index (5g), en een titel uit de metadata kan net vervangen zijn.
        await _vul_fulltext(conn, document_id)
        await _audit(conn, "verwerkt", "systeem", "systeem", document_id=document_id, eigenaar=eigenaar,
                     paginas=len(paginas), chunks=len(rijen), extractor_versie=versie)
        if rij.scope == PLATFORM and rij.vervangt:
            await _vervang_versie(conn, rij.vervangt, document_id, rij.geupload_door)
    return True


async def verwerk(document_id: str, timeout_s: float = 120.0) -> None:
    """`ontvangen → controle → verwerken → klaar | geweigerd`. Draait na het antwoord op de upload (een
    achtergrondtaak); valt hij uit, dan weigert `ruim_op` het document later als vastgelopen."""
    try:
        async with db.get_engine().connect() as conn:
            inhoud = (await conn.execute(select(db.document_bestanden.c.inhoud).where(
                db.document_bestanden.c.document_id == document_id))).scalar()
            bestandsnaam = (await conn.execute(select(db.documenten.c.bestandsnaam).where(
                db.documenten.c.id == document_id))).scalar()
            regels = await _beleid_in(conn)
        if inhoud is None:
            return
        # De virusscan (D6.3, plan fase 4, 4b) vóór de extractie, fail-closed: alleen `schoon` gaat door. Zonder scanner
        # in de straat (`CLAMAV_ADRES` leeg) staat in het document dat hij is overgeslagen.
        instellingen = get_settings()
        uitslag = await virusscan.scan(instellingen.clamav_adres, bytes(inhoud), instellingen.clamav_timeout_s)
        if not await _naar(document_id, "ontvangen", "controle", virusscan=uitslag.stand):
            return
        if uitslag.stand not in (virusscan.SCHOON, virusscan.OVERGESLAGEN):
            if uitslag.stand == virusscan.GEVONDEN:
                logger.warning("document_malware", extra={"categorie": "documenten", "document_id": document_id,
                                                          "signatuur": uitslag.signatuur})
            await weiger(document_id, SCANREDEN[uitslag.stand])
            return
        if not await _naar(document_id, "controle", "verwerken"):
            return
        soort = (soort_van(bestandsnaam or "") or ("pdf",))[0]
        if soort != "pdf":
            resultaat = await _in_proces(_extraheer_in_proces, bytes(inhoud), timeout_s, None, soort)
            reden = beoordeel_blokken(resultaat, regels["max_paginas"])
            if reden:
                await weiger(document_id, reden)
                return
            blokken = resultaat["blokken"]
            if await _leg_vast(document_id, [b["tekst"] for b in blokken], metadata_titel(resultaat.get("titel")),
                               soorten=[b["soort"] for b in blokken]):
                logger.info("document_verwerkt", extra={"categorie": "documenten", "document_id": document_id,
                                                        "blokken": len(blokken)})
                await _herken_verwijzingen(document_id)
            return
        resultaat = await _in_proces(_extraheer_in_proces, bytes(inhoud), timeout_s, regels["max_paginas"])
        reden = beoordeel(resultaat, regels["max_paginas"])
        if reden:
            await weiger(document_id, reden)
            return
        if await _leg_vast(document_id, resultaat["paginas"], metadata_titel(resultaat.get("titel")),
                           resultaat.get("beelden")):
            logger.info("document_verwerkt", extra={"categorie": "documenten", "document_id": document_id,
                                                    "paginas": len(resultaat["paginas"])})
            await _herken_verwijzingen(document_id)
    except Exception:  # noqa: BLE001 – een fout in de verwerking is een weigering, geen hangend document
        logger.exception("document_verwerking_mislukt", extra={"categorie": "documenten", "document_id": document_id})
        await weiger(document_id, "mislukt")


async def _herken_verwijzingen(document_id: str) -> None:
    """De wetsverwijzingen na het verwerken (plan kennis-retrieval X1a). Een fout weigert het document niet: het is al
    klaar, en de bewaartaak herkent het later opnieuw (`document_verwijzingen.herken_open`)."""
    try:
        await verwijzingen.leg_vast(document_id)
    except Exception:  # noqa: BLE001 – de verwijzingen zijn een aanvulling, het document blijft bruikbaar
        logger.exception("document_verwijzingen_mislukt", extra={"categorie": "documenten", "document_id": document_id})


# --- lezen door de eigenaar ---------------------------------------------------------------------------------------

async def _eigen(conn, document_id: str, eigenaar: str, *, slot: bool = False):
    """Het document van deze eigenaar, of 404 – ook als het van een ander is (D9). Wie een gedeeld document van een ander
    leest maar het niet mag wijzigen (delen, privé maken, verwijderen), krijgt een 403 met de reden."""
    rij = await _leesbaar(conn, document_id, eigenaar, slot=slot)
    if rij["scope"] == PLATFORM:
        raise _fout(403, "Een document in de kennisbank beheert de beheerder.", code="kennisbank")
    if rij["eigenaar"] != eigenaar:
        raise _fout(403, "Alleen wie dit document uploadde, of de beheerder, kan dit doen.", code="niet_eigenaar")
    return rij


async def _leesbaar(conn, document_id: str, gebruiker: str, *, slot: bool = False):
    """Een document dat deze gebruiker mag lezen: een eigen document, een document dat in een werkgebied gedeeld is
    (iedere gebruiker, F5) of een stuk uit de kennisbank (5f). Anders 404: een privédocument van een ander bestaat voor
    hem niet (D9)."""
    d = db.documenten.c
    q = select(db.documenten).where(d.id == document_id, _leesbaar_voor(gebruiker))
    rij = (await conn.execute(q.with_for_update() if slot else q)).mappings().first()
    if rij is None:
        raise _fout(404, "Onbekend document.")
    return rij


def _leesbaar_voor(gebruiker: str):
    """De voorwaarde op `documenten` voor wat deze gebruiker leest."""
    d = db.documenten.c
    return (d.eigenaar == gebruiker) | d.scope.in_(VOOR_IEDEREEN)


async def _eigen_gesprek(conn, gesprek_id: str, gebruiker: str):
    """Het gesprek van deze gebruiker (met zijn werkgebied), of 404."""
    g = db.gesprekken.c
    rij = (await conn.execute(select(g.id, g.werkgebied_id).where(g.id == gesprek_id, g.user_id == gebruiker))).first()
    if rij is None:
        raise _fout(404, "Onbekend gesprek.")
    return rij


async def _gesprekken_van(conn, ids: list[str], gebruiker: str | None = None) -> dict[str, list[str]]:
    """De gesprekken waaraan elk document hangt. Met `gebruiker` alleen diens eigen gesprekken: een gedeeld document hangt
    ook aan gesprekken van anderen, en die ids horen niet bij hem. Zonder (de beheerder) alles, als metadata."""
    uit: dict[str, list[str]] = {i: [] for i in ids}
    if ids:
        g = db.document_gebruik.c
        q = select(g.document_id, g.gesprek_id).where(g.document_id.in_(ids))
        if gebruiker is not None:
            q = q.where(g.gesprek_id.in_(select(db.gesprekken.c.id).where(db.gesprekken.c.user_id == gebruiker)))
        for doc_id, gesprek_id in (await conn.execute(q.order_by(g.gekoppeld_op))).all():
            uit[doc_id].append(gesprek_id)
    return uit


async def lijst(gebruiker: str, *, gesprek_id: str | None = None, werkgebied_id: str | None = None,
               met_werkgebied: bool = False, met_verwijderd: bool = False) -> list[dict[str, Any]]:
    """Drie vormen. Zonder filter de eigen documenten (*Mijn documenten*). Met `werkgebied_id` de documenten die in dat
    werkgebied gedeeld zijn (iedere gebruiker, F5). Met `gesprek_id` de documenten die aan dat gesprek hangen, en met
    `met_werkgebied` ook de documenten die gedeeld zijn in het werkgebied van het gesprek (alleen een eigen gesprek, anders
    404):
    dat zijn de bijlagen van een beurt van Lex (plan fase 5, 5e). Gekoppeld komt eerst, dan het werkgebied."""
    d = db.documenten.c
    leesbaar = _leesbaar_voor(gebruiker)
    async with db.get_engine().connect() as conn:
        if werkgebied_id is not None:
            q = select(db.documenten).where(d.werkgebied_id == werkgebied_id, d.scope == GEDEELD)
        elif gesprek_id is not None:
            # Alleen een eigen gesprek (AD11), zoals koppelen: het gesprek van een ander is een 404.
            gesprek = await _eigen_gesprek(conn, gesprek_id, gebruiker)
            gekoppeld = d.id.in_(select(db.document_gebruik.c.document_id).where(
                db.document_gebruik.c.gesprek_id == gesprek_id))
            q = select(db.documenten, gekoppeld.label("gekoppeld")).where(leesbaar, gekoppeld)
            if met_werkgebied:
                if gesprek.werkgebied_id:
                    q = select(db.documenten, gekoppeld.label("gekoppeld")).where(leesbaar, gekoppeld | (
                        (d.scope == GEDEELD) & (d.werkgebied_id == gesprek.werkgebied_id)))
        else:
            q = select(db.documenten).where(d.eigenaar == gebruiker)
        if not met_verwijderd:
            q = q.where(d.status != "verwijderd")
        rijen = (await conn.execute(q.order_by(d.geupload_op.desc(), d.id))).mappings().all()
        if gesprek_id is not None and werkgebied_id is None:
            rijen = sorted(rijen, key=lambda r: not r["gekoppeld"])
        gesprekken = await _gesprekken_van(conn, [r["id"] for r in rijen], gebruiker)
    return [_document(r, gesprekken=gesprekken[r["id"]]) for r in rijen]


async def lees(document_id: str, gebruiker: str) -> dict[str, Any]:
    """De stand van één document dat deze gebruiker leest, ook een grafsteen: een oud citaat blijft zo verklaarbaar."""
    async with db.get_engine().connect() as conn:
        rij = await _leesbaar(conn, document_id, gebruiker)
        return _document(rij, gesprekken=(await _gesprekken_van(conn, [document_id], gebruiker))[document_id])


def _klaar(rij) -> None:
    """Een document met tekst: klaar, of een ingetrokken versie uit de kennisbank (die blijft te lezen, voor een oud
    citaat)."""
    if rij["status"] not in ("klaar", INGETROKKEN):
        raise _fout(409, "Dit document is niet te lezen." if rij["status"] in ("geweigerd", "verwijderd")
                    else "Dit document wordt nog verwerkt.", status=rij["status"])


async def paginas(document_id: str, eigenaar: str, van: int, tot: int | None) -> dict[str, Any]:
    """De canonieke tekst van pagina `van` t/m `tot` (1-geïndexeerd), met hash, masker en de afbeeldingen (`beelden`,
    `alleen_beeld`; None = onbekend), en de bepalingen die de pagina noemt (`noemt`, X1b; alleen als er een is). Telt als
    gebruik."""
    async with db.get_engine().begin() as conn:
        rij = await _leesbaar(conn, document_id, eigenaar)
        _klaar(rij)
        tot = min(tot or rij["paginas"], rij["paginas"], van + MAX_PAGINAS_PER_VERZOEK - 1)
        p = db.document_paginas.c
        rijen = (await conn.execute(select(p.nummer, p.tekst, p.teksthash, p.masker, p.beelden, p.soort).where(
            p.document_id == document_id, p.nummer >= van, p.nummer <= tot).order_by(p.nummer))).all()
        await _gebruikt(conn, [document_id], (await _beleid_in(conn))["bewaardagen"])
        noemt = await verwijzingen.noemt_per_pagina(conn, document_id, van, tot)
    return {"document": {"id": rij["id"], "titel": rij["titel"], "paginas": rij["paginas"],
                         "extractor_versie": rij["extractor_versie"], "eenheid": rij["eenheid"] or PAGINA},
            "paginas": [{"nummer": r.nummer, "tekst": r.tekst, "teksthash": r.teksthash, "masker": r.masker or [],
                         "beelden": r.beelden, "alleen_beeld": alleen_beeld(r.tekst, r.masker or [], r.beelden),
                         **({"soort": r.soort} if r.soort else {}),
                         **({"noemt": noemt[r.nummer]} if noemt.get(r.nummer) else {})}
                        for r in rijen]}


async def bestand(document_id: str, eigenaar: str) -> tuple[bytes, str, str]:
    async with db.get_engine().connect() as conn:
        return await bestand_in(conn, document_id, eigenaar)


async def bestand_in(conn, document_id: str, eigenaar: str) -> tuple[bytes, str, str]:
    """Het origineel, met naam en type, in een transactie van de aanroeper."""
    rij = await _leesbaar(conn, document_id, eigenaar)
    if rij["status"] in ("geweigerd", "verwijderd"):
        raise _fout(409, "Van dit document is geen bestand meer.", status=rij["status"])
    inhoud = (await conn.execute(select(db.document_bestanden.c.inhoud).where(
        db.document_bestanden.c.document_id == document_id))).scalar()
    if inhoud is None:
        raise _fout(409, "Van dit document is geen bestand meer.", status=rij["status"])
    return bytes(inhoud), rij["bestandsnaam"], rij["mimetype"] if rij["mimetype"] in FORMATEN else MIMETYPE


def _termen(vraag: str) -> list[str]:
    return [t for t in re.findall(r"\w+", vraag.lower()) if len(t) >= 2]


#: Een uitsluiting in websearch-syntax: `-woord` of `-"een frase"`, aan het begin of na witruimte.
_UITSLUITING = re.compile(r'(?:^|(?<=\s))-("[^"]*"|\S+)')


def _vraagdelen(vraag: str) -> tuple[str, str]:
    """De vraag zonder uitsluitingen, en de uitgesloten woorden (zonder streepje). De OF-terugval zoekt op het eerste
    en houdt het tweede buiten, net als de EN-vraag."""
    uit = " ".join(m.strip('"') for m in _UITSLUITING.findall(vraag))
    return " ".join(_UITSLUITING.sub(" ", vraag).split()), uit


async def zoek(eigenaar: str, vraag: str, document_ids: list[str] | None = None,
               limiet: int = 10, *, kennisbank: bool = False, peildatum: str = "") -> dict[str, Any]:
    """Fulltext in de eigen documenten (D3, fase 1: zonder embeddings), of in de genoemde: eigen of gedeeld in een
    werkgebied (5e; zonder `document_ids` alleen de eigen). Per treffer de vindplaats (document, pagina, start, eind in
    codepoints), de tekst van de chunk, letterlijk uit de paginatekst, en `kop`: de kop waaronder de chunk staat (5g;
    None bij een PDF en vóór de eerste kop). Titel en kop zoeken mee, met een lager gewicht, maar staan nooit in `tekst`.

    Eerst de chunks met alle termen (de EN van `websearch_to_tsquery`). Zijn dat er minder dan `limiet`, dan vult de
    OF-terugval aan (plan fase 5, 5b): chunks met een deel van de termen, de meeste termen eerst, dan de zeldzaamste
    (de idf van de gevonden termen binnen het zoekbereik, 5g), daarbinnen op
    `ts_rank_cd`. Eén ontbrekend woord laat een passage zo niet meer vallen (nulmeting 5a: de vraag als zin vond 16%).
    Een uitsluiting (`-woord`) en een frase blijven gelden. `alle_termen` zegt per treffer uit welke van de twee hij
    komt.

    Met `kennisbank` zoekt hij in de geldende stukken van de kennisbank (5f) in plaats van in de eigen documenten; een
    ingetrokken versie vindt hij niet. Een treffer uit de kennisbank draagt versie, datum en geldigheid.

    Met `peildatum` (ADR-020 §7, alleen bij `kennisbank`) vindt hij daarnaast een ingetrokken versie die op die datum
    gold (`toen_geldig`), en draagt elke treffer uit de kennisbank `op_peildatum` (`ja`, `nee` of `onbekend`, uit
    `bronmodel.rang.geldigheid`): een stuk dat toen niet gold komt terug met dat label, niet weggefilterd."""
    limiet = max(1, min(limiet, MAX_ZOEKTREFFERS))
    bereik = Zoekbereik(eigenaar, document_ids or None, kennisbank, peildatum if kennisbank else "")
    async with db.get_engine().begin() as conn:
        if conn.dialect.name == "postgresql":
            treffers = await _zoek_postgres(conn, bereik, vraag, limiet)
        else:
            treffers = await _zoek_python(conn, bereik, vraag, limiet)
        await _gebruikt(conn, sorted({t["document_id"] for t in treffers}), (await _beleid_in(conn))["bewaardagen"])
        treffers = await _met_noemt(conn, treffers)
    if bereik.peildatum:
        treffers = [met_peildatum(t, bereik.peildatum) for t in treffers]
    return {"vraag": vraag, "treffers": treffers, **({"peildatum": bereik.peildatum} if bereik.peildatum else {})}


def met_peildatum(t: dict[str, Any], peildatum: str) -> dict[str, Any]:
    """De treffer (of het stuk) met `op_peildatum` in zijn kennisbankvelden: gold het stuk op de peildatum?"""
    k = t.get("kennisbank")
    if not isinstance(k, dict):
        return t
    g = geldigheid("document", {"scope": PLATFORM, "geldig_vanaf": k.get("geldig_vanaf") or "",
                                "geldig_tot": k.get("geldig_tot") or "",
                                "ingetrokken_op": k.get("ingetrokken_op") or "", "datum": k.get("datum") or ""})
    return {**t, "kennisbank": {**k, "op_peildatum": g.op(peildatum)}}


def _peil_na(peildatum: str) -> datetime:
    """Het begin van de dag na de peildatum (UTC): een stuk dat toen of later werd ingetrokken, gold op de peildatum."""
    return datetime.combine(date.fromisoformat(peildatum) + timedelta(days=1), time.min, tzinfo=timezone.utc)


def toen_geldig(r, peildatum: str) -> bool:
    """Gold een ingetrokken stuk uit de kennisbank op de peildatum? Ingetrokken ná de peildatum, en niet buiten
    `geldig_vanaf`/`geldig_tot` (leeg = onbekend: dan telt het mee, met het label `onbekend`)."""
    ingetrokken = r["ingetrokken_op"]
    if ingetrokken is None:
        return False
    if ingetrokken.tzinfo is None:
        ingetrokken = ingetrokken.replace(tzinfo=timezone.utc)
    return (ingetrokken >= _peil_na(peildatum) and not (r["geldig_vanaf"] and r["geldig_vanaf"] > peildatum)
            and not (r["geldig_tot"] and r["geldig_tot"] < peildatum))


async def _met_noemt(conn, treffers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Elke treffer met de bepalingen die zijn chunk noemt (`noemt`, X1b; alleen als er een is). Een treffer is een chunk:
    `start` is het begin ervan."""
    per = await verwijzingen.noemt_per_chunk(conn, (t["document_id"] for t in treffers))
    return [{**t, **({"noemt": n} if (n := per.get((t["document_id"], t["pagina"], t["start"]))) else {})}
            for t in treffers]


async def passages_die_noemen(gebruiker: str, bepaling: str, document_ids: list[str] | None = None,
                              limiet: int = 10, *, kennisbank: bool = False) -> dict[str, Any]:
    """De passages die deze bepaling noemen (X1b, *noemt* andersom): een chunk met een herkende verwijzing naar de
    bepaling of een deel eronder, in hetzelfde bereik als `zoek` (de genoemde documenten, de eigen, of de kennisbank).
    Een vervallen of vernummerd artikel telt mee (X1c). Elke treffer heeft de vorm van een zoektreffer, met `noemt`.
    `volledig` is False als er meer passages zijn dan `limiet`."""
    limiet = max(1, min(limiet, verwijzingen.MAX_PASSAGES))
    v, d = db.document_verwijzingen.c, db.documenten.c
    q = (select(v.document_id, v.pagina, v.chunk_start).join(db.documenten, d.id == v.document_id)
         .where(verwijzingen.onder(bepaling), d.status == "klaar"))
    if document_ids:
        q = q.where(d.id.in_(document_ids), _leesbaar_voor(gebruiker))
    elif kennisbank:
        q = q.where(d.scope == PLATFORM)
    else:
        q = q.where(d.eigenaar == gebruiker)
    async with db.get_engine().begin() as conn:
        sleutels = verwijzingen.chunk_sleutels((await conn.execute(q)).mappings().all())
        gekozen = sleutels[:limiet]
        c, p = db.document_chunks.c, db.document_paginas.c
        treffers = []
        for document_id, pagina, start in gekozen:
            r = (await conn.execute(
                select(c.document_id, d.titel, d.eenheid, d.scope, d.versie, d.datum, d.geldig_vanaf, d.geldig_tot,
                       d.status, d.ingetrokken_op, c.pagina, c.start, c.eind, c.kop, p.tekst.label("paginatekst"))
                .join(db.documenten, d.id == c.document_id)
                .join(db.document_paginas, (p.document_id == c.document_id) & (p.nummer == c.pagina))
                .where(c.document_id == document_id, c.pagina == pagina, c.start == start))).mappings().first()
            if r is not None:
                treffers.append(_treffer({**r, "tekst": r["paginatekst"][r["start"]:r["eind"]]}, 0.0, alle_termen=True))
        await _gebruikt(conn, sorted({t["document_id"] for t in treffers}), (await _beleid_in(conn))["bewaardagen"])
        treffers = await _met_noemt(conn, treffers)
    for t in treffers:
        del t["score"], t["alle_termen"]
    return {"bepaling": bepaling, "treffers": treffers, "volledig": len(sleutels) <= limiet, "aantal": len(sleutels)}


@dataclass(frozen=True)
class Zoekbereik:
    """Waarin gezocht wordt: de eigen documenten, de genoemde (eigen, gedeeld of uit de kennisbank), of de kennisbank."""
    eigenaar: str
    document_ids: list[str] | None = None
    kennisbank: bool = False
    #: Alleen bij de kennisbank (ADR-020 §7): ook een ingetrokken versie die op deze datum gold.
    peildatum: str = ""


_ZOEK_KOLOMMEN = (
    "SELECT c.document_id, d.titel, d.eenheid, d.scope, d.versie, d.datum, d.geldig_vanaf, d.geldig_tot, d.status, "
    "d.ingetrokken_op, c.pagina, c.start, c.eind, c.kop, "
    "ts_rank_cd(c.tsv, z.q) AS score, substr(p.tekst, c.start + 1, c.eind - c.start) AS tekst "
)
_ZOEK_BRON = (
    "FROM document_chunks c "
    "JOIN documenten d ON d.id = c.document_id "
    "JOIN document_paginas p ON p.document_id = c.document_id AND p.nummer = c.pagina "
)
_ZOEK_SQL = (
    _ZOEK_KOLOMMEN + _ZOEK_BRON
    + "CROSS JOIN (SELECT websearch_to_tsquery('dutch', :vraag) || websearch_to_tsquery('simple', :vraag) AS q) z "
    "WHERE d.status = 'klaar' AND c.tsv @@ z.q "
)
_ZOEK_VOLGORDE = "ORDER BY score DESC, c.document_id, c.pagina, c.start LIMIT :limiet"
#: De OF-terugval: dezelfde termen met `|` (gestemd, zonder stopwoorden: anders vindt "de" elke chunk), en per chunk
#: hoeveel van de termen erin staan (`dekking`). Een frase blijft een frase; een uitsluiting blijft buiten.
_OF_KOLOMMEN = (
    "SELECT c.document_id, d.titel, d.eenheid, d.scope, d.versie, d.datum, d.geldig_vanaf, d.geldig_tot, d.status, "
    "d.ingetrokken_op, c.pagina, c.start, c.eind, c.kop, "
    "ts_rank_cd(c.tsv, z.q) AS score, substr(p.tekst, c.start + 1, c.eind - c.start) AS tekst, "
    "(SELECT count(*) FROM unnest(z.termen) t WHERE t = ANY(tsvector_to_array(c.tsv))) AS dekking, "
    "(SELECT coalesce(sum(w.g), 0) FROM unnest(CAST(:idf_termen AS text[]), CAST(:idf_gewichten AS float8[])) AS w(t, g) "
    "WHERE w.t = ANY(tsvector_to_array(c.tsv))) AS gewicht "
)
_OF_SQL = (
    _OF_KOLOMMEN + _ZOEK_BRON
    + "CROSS JOIN (SELECT replace(websearch_to_tsquery('dutch', :positief)::text, ' & ', ' | ')::tsquery AS q, "
    "tsvector_to_array(to_tsvector('dutch', :kaal)) AS termen) z "
    "WHERE d.status = 'klaar' AND c.tsv @@ z.q "
)
_OF_UITGESLOTEN = (
    "AND NOT c.tsv @@ (replace(websearch_to_tsquery('dutch', :negatief)::text, ' & ', ' | ')::tsquery "
    "|| replace(websearch_to_tsquery('simple', :negatief)::text, ' & ', ' | ')::tsquery) "
)
_OF_VOLGORDE = "ORDER BY dekking DESC, gewicht DESC, score DESC, c.document_id, c.pagina, c.start LIMIT :limiet"
#: Hoeveel chunks in het zoekbereik elke term van de vraag hebben (de documentfrequentie, voor `idf`), en hoeveel chunks
#: er in het bereik zijn. Alleen binnen het bereik van de vraag: geen statistiek over de documenten van een ander.
_DF_SQL = (
    "SELECT t AS term, count(*) AS n FROM document_chunks c JOIN documenten d ON d.id = c.document_id "
    "CROSS JOIN unnest(tsvector_to_array(to_tsvector('dutch', :kaal))) t "
    "WHERE d.status = 'klaar' AND t = ANY(tsvector_to_array(c.tsv)) "
)
_N_SQL = "SELECT count(*) AS n FROM document_chunks c JOIN documenten d ON d.id = c.document_id WHERE d.status = 'klaar' "


def idf(n_chunks: int, df: int) -> float:
    """Hoe zeldzaam een term is in het zoekbereik (de idf van BM25, altijd positief): een woord in weinig chunks weegt
    zwaarder dan een woord dat overal staat."""
    return math.log((n_chunks - df + 0.5) / (df + 0.5) + 1)


async def _idf_gewichten(conn, bereik: Zoekbereik, kaal: str) -> dict[str, Any]:
    """De idf per term van de vraag binnen het bereik, als parameters voor de OF-terugval (`gewicht`). Een tabelscan over
    de chunks van het bereik; de OF-terugval draait alleen als de EN te weinig vond."""
    n = (await _rijen(conn, _N_SQL, "", bereik, {}))[0]["n"]
    df = {r["term"]: int(r["n"]) for r in await _rijen(conn, _DF_SQL, "GROUP BY t", bereik, {"kaal": kaal})}
    return {"idf_termen": list(df), "idf_gewichten": [idf(int(n), d) for d in df.values()]}


#: De geldende stukken plus een ingetrokken versie die op de peildatum gold (`toen_geldig`, in SQL).
_TOEN_GELDIG = ("(d.status = 'klaar' OR (d.status = 'ingetrokken' AND d.ingetrokken_op >= :peil_na "
                "AND (d.geldig_vanaf = '' OR d.geldig_vanaf <= :peildatum) "
                "AND (d.geldig_tot = '' OR d.geldig_tot >= :peildatum)))")


async def _rijen(conn, sql: str, volgorde: str, bereik: Zoekbereik, params: dict[str, Any]):
    """De eigen documenten, de kennisbank, of de genoemde die eigen, gedeeld (5e) of uit de kennisbank (5f) zijn."""
    if bereik.document_ids:
        q = text(sql + "AND d.id IN :ids AND (d.eigenaar = :eigenaar OR d.scope IN ('werkgebied', 'platform')) "
                 + volgorde).bindparams(bindparam("ids", expanding=True))
        params = {**params, "ids": bereik.document_ids}
    elif bereik.kennisbank and bereik.peildatum:
        # Ook een ingetrokken versie die op de peildatum gold (ADR-020 §7); dezelfde regel als `toen_geldig`.
        sql = sql.replace("d.status = 'klaar'", _TOEN_GELDIG)
        q = text(sql + "AND d.scope = 'platform' " + volgorde)
        params = {**params, "peildatum": bereik.peildatum, "peil_na": _peil_na(bereik.peildatum)}
    elif bereik.kennisbank:
        q = text(sql + "AND d.scope = 'platform' " + volgorde)
    else:
        q = text(sql + "AND d.eigenaar = :eigenaar " + volgorde)
    return (await conn.execute(q, {**params, "eigenaar": bereik.eigenaar})).mappings().all()


async def _zoek_postgres(conn, bereik: Zoekbereik, vraag, limiet) -> list[dict[str, Any]]:
    rijen = await _rijen(conn, _ZOEK_SQL, _ZOEK_VOLGORDE, bereik, {"vraag": vraag, "limiet": limiet})
    treffers = [_treffer(r, float(r["score"]), alle_termen=True) for r in rijen]
    positief, negatief = _vraagdelen(vraag)
    if len(treffers) >= limiet or not _termen(positief):
        return treffers
    params = {"positief": positief, "kaal": positief.replace('"', " "), "limiet": limiet}
    params |= await _idf_gewichten(conn, bereik, params["kaal"])
    sql = _OF_SQL
    if negatief:
        sql += _OF_UITGESLOTEN
        params["negatief"] = negatief
    al = {(t["document_id"], t["pagina"], t["start"]) for t in treffers}
    aanvulling = [_treffer(r, float(r["score"]), alle_termen=False)
                  for r in await _rijen(conn, sql, _OF_VOLGORDE, bereik, params)
                  if (r["document_id"], r["pagina"], r["start"]) not in al]
    return treffers + aanvulling[:limiet - len(treffers)]


#: Voor `_zoek_python`: de meest voorkomende stopwoorden van de `dutch`-configuratie van Postgres, zodat "de" of "een"
#: in een vraag als zin op SQLite niet elke chunk vindt. Postgres gebruikt zijn eigen lijst.
_STOPWOORDEN = frozenset(
    "aan al als bij dan dat de deze die dit door een en er geen het hoe hun ik in is je kan maar met mijn moet na naar "
    "niet nog of om omdat ons ook op over te tot u uit uw van voor was wat wie wij wil wordt worden zal ze zij zijn"
    .split())


#: De gewichten van kop en titel in `_zoek_python`, als B en C in `ts_rank_cd` tegen A voor de tekst (0,4 en 0,2 op 1).
_GEWICHT_KOP, _GEWICHT_TITEL = 0.4, 0.2


async def _zoek_python(conn, bereik: Zoekbereik, vraag, limiet) -> list[dict[str, Any]]:
    """Dezelfde vorm zonder Postgres (de tests op SQLite): eerst de chunks met alle termen, dan de OF-terugval met de
    meeste termen eerst; daarbinnen telt hoe vaak de termen voorkomen. Een uitgesloten woord houdt een chunk buiten.
    De kop en de titel tellen mee zoals in de index van Postgres (5g): een term daarin dekt, met een lager gewicht."""
    positief, negatief = _vraagdelen(vraag)
    termen = sorted(set(_termen(positief)) - _STOPWOORDEN)
    weg = set(_termen(negatief))
    if not termen:
        return []
    c, d, p = db.document_chunks.c, db.documenten.c, db.document_paginas.c
    q = (select(c.document_id, d.titel, d.eenheid, d.scope, d.versie, d.datum, d.geldig_vanaf, d.geldig_tot, d.status,
                d.ingetrokken_op, c.pagina, c.start, c.eind, c.kop, p.tekst.label("paginatekst"))
         .join(db.documenten, d.id == c.document_id)
         .join(db.document_paginas, (p.document_id == c.document_id) & (p.nummer == c.pagina))
         .where(d.status.in_(["klaar", INGETROKKEN] if bereik.kennisbank and bereik.peildatum else ["klaar"])))
    if bereik.document_ids:
        q = q.where(d.id.in_(bereik.document_ids), _leesbaar_voor(bereik.eigenaar))
    elif bereik.kennisbank:
        q = q.where(d.scope == PLATFORM)
    else:
        q = q.where(d.eigenaar == bereik.eigenaar)
    rijen = [r for r in (await conn.execute(q)).mappings().all()
             if r["status"] == "klaar" or toen_geldig(r, bereik.peildatum)]
    uit = []
    gezien = []
    for r in rijen:
        stuk = r["paginatekst"][r["start"]:r["eind"]]
        # Een afgebroken woord uit een PDF telt aaneen, zoals in de index van Postgres (`_vul_fulltext`).
        gewoon = stuk.replace("\ufffe", "").lower()
        kop, titel = (r["kop"] or "").lower(), (r["titel"] or "").lower()
        aanwezig = {t for t in termen if t in gewoon or t in kop or t in titel}
        gezien.append(aanwezig)  # de documentfrequentie telt elke chunk in het bereik, zoals op Postgres
        if any(t in gewoon or t in kop or t in titel for t in weg):
            continue
        dekking = len(aanwezig)
        if dekking:
            score = float(sum(gewoon.count(t) + _GEWICHT_KOP * kop.count(t) + _GEWICHT_TITEL * titel.count(t)
                              for t in termen))
            uit.append((aanwezig, _treffer({**r, "tekst": stuk}, score, alle_termen=dekking == len(termen))))
    # De idf binnen het bereik (zoals `_idf_gewichten`): bij een gelijk aantal termen gaat de zeldzaamste voor.
    gewicht = {t: idf(len(rijen), sum(1 for a in gezien if t in a)) for t in termen}
    uit.sort(key=lambda x: (-len(x[0]), -sum(gewicht[t] for t in x[0]), -x[1]["score"], x[1]["document_id"],
                            x[1]["pagina"], x[1]["start"]))
    return [t for _, t in uit[:limiet]]


def _treffer(r, score: float, *, alle_termen: bool) -> dict[str, Any]:
    """Een treffer met zijn vindplaats; `pagina` is het nummer van de pagina of het blok (zie `eenheid`).
    `alle_termen` is False voor een treffer uit de OF-terugval: er staat een deel van de zoektermen in."""
    eenheid = r["eenheid"] or PAGINA
    uit = {"document_id": r["document_id"], "titel": r["titel"], "pagina": r["pagina"], "eenheid": eenheid,
           "start": r["start"], "eind": r["eind"], "kop": r["kop"], "tekst": r["tekst"], "score": score,
           "alle_termen": alle_termen, "vindplaats": doc_vindplaats(r["document_id"], r["pagina"], eenheid)}
    if r["scope"] == PLATFORM:
        uit["kennisbank"] = {"versie": r["versie"] or None, "datum": r["datum"] or None,
                             "geldig_vanaf": r["geldig_vanaf"] or None, "geldig_tot": r["geldig_tot"] or None,
                             **({"ingetrokken_op": _tijd(r["ingetrokken_op"])} if r["status"] == INGETROKKEN else {})}
    return uit


# --- in gebruik ---------------------------------------------------------------------------------------------------

def _wg(rij) -> dict[str, str]:
    """Het werkgebied van een gedeeld document, voor de audit (5e): wie in welk werkgebied iets met het document deed."""
    return {"werkgebied_id": rij["werkgebied_id"]} if rij["werkgebied_id"] else {}


async def koppel(document_id: str, gesprek_id: str, gebruiker: str) -> dict[str, Any]:
    """Een document dat de gebruiker leest (eigen, of gedeeld in een werkgebied) bij een eigen gesprek (D9, 5e).
    Idempotent; hoogstens `max_per_gesprek` per gesprek."""
    async with db.get_engine().begin() as conn:
        # Het slot van de gebruiker vóór de telling: het slot op de documentrij alleen liet twee koppelingen van
        # verschillende documenten aan hetzelfde gesprek tegelijk door, en dan ging het maximum per gesprek eroverheen.
        # Het gesprek is van de gebruiker, dus zijn slot dekt de telling, ook bij een gedeeld document van een ander.
        await _slot_eigenaar(conn, gebruiker)
        rij = await _leesbaar(conn, document_id, gebruiker, slot=True)
        if rij["status"] not in ACTIEF:
            raise _fout(409, "Dit document is niet te gebruiken.", status=rij["status"])
        await _eigen_gesprek(conn, gesprek_id, gebruiker)
        g = db.document_gebruik.c
        al = (await conn.execute(select(g.document_id).where(g.document_id == document_id,
                                                             g.gesprek_id == gesprek_id))).scalar()
        regels = await _beleid_in(conn)
        if al is None:
            aantal = (await conn.execute(select(func.count()).select_from(db.document_gebruik).where(
                g.gesprek_id == gesprek_id))).scalar_one()
            if aantal >= regels["max_per_gesprek"]:
                raise _fout(409, f"Bij dit gesprek horen al {aantal} documenten; het maximum is "
                                 f"{regels['max_per_gesprek']}.", code="limiet_gesprek")
            await conn.execute(insert(db.document_gebruik).values(document_id=document_id, gesprek_id=gesprek_id,
                                                                  gekoppeld_op=db.utcnow()))
            await _audit(conn, "gekoppeld", gebruiker, "gebruiker", document_id=document_id, eigenaar=rij["eigenaar"],
                         gesprek_id=gesprek_id, **_wg(rij))
        await _gebruikt(conn, [document_id], regels["bewaardagen"])
        rij = await _leesbaar(conn, document_id, gebruiker)
        return _document(rij, gesprekken=(await _gesprekken_van(conn, [document_id], gebruiker))[document_id])


async def ontkoppel(document_id: str, gesprek_id: str, gebruiker: str) -> dict[str, Any]:
    """Het document los van een eigen gesprek; het document zelf blijft."""
    async with db.get_engine().begin() as conn:
        rij = await _leesbaar(conn, document_id, gebruiker, slot=True)
        await _eigen_gesprek(conn, gesprek_id, gebruiker)
        g = db.document_gebruik.c
        r = await conn.execute(delete(db.document_gebruik).where(g.document_id == document_id,
                                                                 g.gesprek_id == gesprek_id))
        if r.rowcount:
            await _audit(conn, "ontkoppeld", gebruiker, "gebruiker", document_id=document_id, eigenaar=rij["eigenaar"],
                         gesprek_id=gesprek_id, **_wg(rij))
        rij = await _leesbaar(conn, document_id, gebruiker)
        return _document(rij, gesprekken=(await _gesprekken_van(conn, [document_id], gebruiker))[document_id])


# --- delen in een werkgebied (plan fase 5, 5e) --------------------------------------------------------------------

async def deel(document_id: str, eigenaar: str, werkgebied_id: str) -> dict[str, Any]:
    """Deel een eigen document in een werkgebied: daarna leest iedere gebruiker het (F5), en Lex leest het in elk gesprek
    in dat werkgebied. Idempotent; gedeeld in een ander werkgebied is 409 (een document hoort bij één werkgebied)."""
    async with db.get_engine().begin() as conn:
        return await _deel_in(conn, document_id, eigenaar, werkgebied_id)


async def _deel_in(conn, document_id: str, eigenaar: str, werkgebied_id: str) -> dict[str, Any]:
    from . import werkgebied_store

    rij = await _eigen(conn, document_id, eigenaar, slot=True)
    if rij["status"] not in ACTIEF:
        raise _fout(409, "Dit document is niet te delen.", status=rij["status"])
    await werkgebied_store.werkgebied_rij(conn, werkgebied_id)
    if rij["scope"] == GEDEELD and rij["werkgebied_id"] != werkgebied_id:
        raise _fout(409, "Dit document is al in een ander werkgebied gedeeld. Maak het eerst weer privé.",
                    code="al_gedeeld", werkgebied_id=rij["werkgebied_id"])
    if rij["scope"] != GEDEELD:
        await conn.execute(update(db.documenten).where(db.documenten.c.id == document_id).values(
            scope=GEDEELD, werkgebied_id=werkgebied_id, bijgewerkt_op=db.utcnow()))
        await _audit(conn, "gedeeld", eigenaar, "gebruiker", document_id=document_id, eigenaar=eigenaar,
                     werkgebied_id=werkgebied_id)
    rij = await _leesbaar(conn, document_id, eigenaar)
    return _document(rij, gesprekken=(await _gesprekken_van(conn, [document_id], eigenaar))[document_id])


async def _naar_prive(conn, rij, actor: str, rol: str, reden: str = "") -> int:
    """Terug naar privé: het werkgebied valt weg, en de gesprekken van anderen verliezen het document (wat Lex er al uit
    las, blijft in hun gesprek staan: dat las hij toen terecht). Geeft het aantal losgemaakte gesprekken."""
    g = db.document_gebruik.c
    anderen = select(db.gesprekken.c.id).where(db.gesprekken.c.user_id != rij["eigenaar"])
    r = await conn.execute(delete(db.document_gebruik).where(g.document_id == rij["id"], g.gesprek_id.in_(anderen)))
    await conn.execute(update(db.documenten).where(db.documenten.c.id == rij["id"]).values(
        scope=PRIVE, werkgebied_id="", bijgewerkt_op=db.utcnow()))
    await _audit(conn, "prive", actor, rol, document_id=rij["id"], eigenaar=rij["eigenaar"], reden=reden,
                 werkgebied_id=rij["werkgebied_id"], losgemaakt=r.rowcount or 0)
    return r.rowcount or 0


async def bestaat_werkgebied(werkgebied_id: str) -> None:
    """404 (met wanneer en door wie, als het verwijderd is) als het werkgebied er niet is."""
    from . import werkgebied_store

    async with db.get_engine().connect() as conn:
        await werkgebied_store.werkgebied_rij(conn, werkgebied_id)


async def maak_prive(document_id: str, eigenaar: str) -> dict[str, Any]:
    """Een gedeeld document weer privé. Idempotent."""
    async with db.get_engine().begin() as conn:
        rij = await _eigen(conn, document_id, eigenaar, slot=True)
        if rij["scope"] == GEDEELD:
            await _naar_prive(conn, rij, eigenaar, "gebruiker")
        rij = await _eigen(conn, document_id, eigenaar)
        return _document(rij, gesprekken=(await _gesprekken_van(conn, [document_id], eigenaar))[document_id])


#: De auditactie die de gesprekken van een gewist werkgebied vastlegt bij elk document dat er ooit gedeeld was (AD1).
WERKGEBIED_WEG = "werkgebied-weg"


async def _onthoud_gesprekken(conn, werkgebied_id: str) -> None:
    """Vóór het wissen van een werkgebied: bij elk document dat er ooit gedeeld was (ook als het intussen weer privé is)
    de gesprekken van het werkgebied in de audit (AD1). `werkgebied_store.wis` maakt daarna `gesprekken.werkgebied_id`
    leeg, en zonder deze regel vond `_schoon_gesprekken` bij een later verwijderen de gesprekken van anderen niet meer,
    terwijl Lex het document daar las."""
    gesprekken = sorted((await conn.execute(select(db.gesprekken.c.id).where(
        db.gesprekken.c.werkgebied_id == werkgebied_id))).scalars())
    if not gesprekken:
        return
    a, d = db.document_audit.c, db.documenten.c
    # Een smalle voorselectie in SQL; de exacte toets op het werkgebied in Python (`details` is JSON).
    ooit = {r.document_id for r in (await conn.execute(select(a.document_id, a.details).where(
        a.actie == "gedeeld", cast(a.details, Text).like(f"%{werkgebied_id}%")))).all()
        if isinstance(r.details, dict) and r.details.get("werkgebied_id") == werkgebied_id}
    if not ooit:
        return
    for rij in (await conn.execute(select(d.id, d.eigenaar).where(d.id.in_(sorted(ooit)), d.status != "verwijderd")
                                   .order_by(d.id))).all():
        await _audit(conn, WERKGEBIED_WEG, "systeem", "systeem", document_id=rij.id, eigenaar=rij.eigenaar,
                     werkgebied_id=werkgebied_id, gesprekken=gesprekken)


async def los_van_werkgebied(conn, werkgebied_id: str) -> None:
    """Het werkgebied wordt gewist (`werkgebied_store.wis`): elk document dat er gedeeld was, wordt weer privé. Het
    document is van wie het uploadde, dus het gaat niet mee. Een grafsteen verliest alleen het werkgebied."""
    d = db.documenten.c
    await _onthoud_gesprekken(conn, werkgebied_id)
    rijen = (await conn.execute(select(db.documenten).where(d.werkgebied_id == werkgebied_id)
                                .with_for_update())).mappings().all()
    for rij in rijen:
        if rij["status"] == "verwijderd":
            await conn.execute(update(db.documenten).where(d.id == rij["id"]).values(scope=PRIVE, werkgebied_id=""))
        else:
            await _naar_prive(conn, rij, "systeem", "systeem", reden="werkgebied_verwijderd")


# --- intrekken (de kennisbank, 5f; spoor E D8) ------------------------------------------------------------------

async def trek_in_in(conn, rij, door: str, reden: str, **details: Any) -> None:
    """Een stuk uit de kennisbank intrekken: het geldt niet meer, maar de inhoud blijft (een oud citaat blijft
    verklaarbaar). Lex zoekt er niet meer in en het is niet meer aan een gesprek te koppelen."""
    nu = db.utcnow()
    await conn.execute(update(db.documenten).where(db.documenten.c.id == rij["id"]).values(
        status=INGETROKKEN, ingetrokken_op=nu, ingetrokken_door=door, intrekreden=reden, bijgewerkt_op=nu))
    await _audit(conn, "ingetrokken", door, "beheerder", document_id=rij["id"], eigenaar=rij["eigenaar"],
                 reden=reden, **details)


async def _vervang_versie(conn, vorige_id: str, nieuw_id: str, door: str) -> None:
    """Een nieuwe versie is klaar: de vorige wordt ingetrokken (spoor E D8), in dezelfde transactie, zodat er geen
    moment is zonder geldende versie of met twee."""
    vorige = (await conn.execute(select(db.documenten).where(
        db.documenten.c.id == vorige_id, db.documenten.c.scope == PLATFORM,
        db.documenten.c.status == "klaar").with_for_update())).mappings().first()
    if vorige is not None:
        await trek_in_in(conn, vorige, door or "systeem", "nieuwe versie", vervangen_door=nieuw_id)


# --- verwijderen en bewaren ---------------------------------------------------------------------------------------

def schoon_bericht(inhoud: dict[str, Any], document_id: str, verwijderd_op: str) -> dict[str, Any]:
    """Een bewaard bericht zonder het document (D8.2): een bron van het document wordt een grafsteen (zonder plek of
    passage), de signalen van de controle die tekst kunnen dragen vervallen, en elke alinea over het document in de rest
    gaat weg (`bronmodel.document_opschonen`). Raakt het bericht het document niet, dan blijft het gelijk."""
    if not opschonen.raakt(inhoud, document_id):
        return inhoud
    uit = dict(inhoud)
    if isinstance(uit.get("bronnen"), list):
        # Eén grafsteen per document: twee pagina's of blokken van hetzelfde document stonden er anders twee keer als
        # "Verwijderd document" (eindtest fase 4, 3 dec 2026).
        bronnen, gezien = [], False
        for b in uit["bronnen"]:
            steen = _grafsteen(b, document_id, verwijderd_op)
            if steen is not b:
                if gezien:
                    continue
                gezien = True
            bronnen.append(steen)
        uit["bronnen"] = bronnen
    grounding = uit.get("grounding")
    if isinstance(grounding, dict) and (opschonen.raakt(grounding, document_id) or _afgelezen(grounding)):
        uit["grounding"] = {k: ([] if k in _GROUNDING_TEKST else v) for k, v in grounding.items()}
    return {k: (v if k in ("bronnen", "grounding") else opschonen.schoon(v, document_id)) for k, v in uit.items()}


#: De velden van de controle die een citaat of waarde uit het document kunnen dragen.
_GROUNDING_TEKST = ("niet_letterlijk", "onbevestigd", "beweringen", "interpretatie", "vermeld")


def _afgelezen(grounding: dict[str, Any]) -> bool:
    return any(str(o).startswith("afgelezen van het beeld") for o in grounding.get("onbevestigd") or [])


def _grafsteen(bron: Any, document_id: str, verwijderd_op: str) -> Any:
    if not isinstance(bron, dict) or not opschonen.raakt(bron, document_id):
        return bron
    return {"brontype": "document", "uri": doc_vindplaats(document_id), "label": "Verwijderd document",
            "verwijderd_op": verwijderd_op}


def _geschoond(rijen, document_id: str, verwijderd_op: str) -> list[tuple[int, dict[str, Any]]]:
    """De berichten die het document raakten, met hun opgeschoonde inhoud (`schoon_bericht`)."""
    uit = []
    for rij in rijen:
        nieuw = schoon_bericht(rij.inhoud or {}, document_id, verwijderd_op)
        if nieuw != rij.inhoud:
            uit.append((rij.id, nieuw))
    return uit


async def _schoon_gesprekken(conn, document_id: str, nu) -> dict[str, int]:
    """De berichten in elk gesprek waaraan het document ooit hing, en een opdracht per gesprek voor graph-qa (D8.2).
    Ook een gesprek waarvan het later losgemaakt is: de audit kent elk `gekoppeld`. En bij een document dat in een
    werkgebied gedeeld was (5e) elk gesprek in dat werkgebied, van iedereen: Lex las het daar zonder koppeling. Is het
    werkgebied intussen gewist, dan staan die gesprekken in de audit (`WERKGEBIED_WEG`, AD1)."""
    a, g = db.document_audit.c, db.document_gebruik.c
    gesprekken = {r[0] for r in (await conn.execute(select(g.gesprek_id).where(g.document_id == document_id))).all()}
    werkgebieden: set[str] = set()
    for actie, details in (await conn.execute(select(a.actie, a.details).where(
            a.document_id == document_id, a.actie.in_(("gekoppeld", "gedeeld", WERKGEBIED_WEG))))).all():
        if not isinstance(details, dict):
            continue
        if actie == "gekoppeld" and details.get("gesprek_id"):
            gesprekken.add(str(details["gesprek_id"]))
        if actie == WERKGEBIED_WEG:
            # De gesprekken van een gewist werkgebied (AD1): hun `werkgebied_id` is leeg, de audit kent ze nog.
            gesprekken.update(str(g) for g in details.get("gesprekken") or [])
        if actie == "gedeeld" and details.get("werkgebied_id"):
            werkgebieden.add(str(details["werkgebied_id"]))
    if werkgebieden:
        gesprekken |= set((await conn.execute(select(db.gesprekken.c.id).where(
            db.gesprekken.c.werkgebied_id.in_(sorted(werkgebieden))))).scalars())
    b = db.gesprek_berichten.c
    scope = (await conn.execute(select(db.documenten.c.scope).where(db.documenten.c.id == document_id))).scalar()
    if scope == PLATFORM:
        # Een stuk uit de kennisbank leest Lex in elk gesprek zonder koppeling (5f): de gesprekken waarvan een antwoord
        # het noemt. Een gesprek waarin Lex het las zonder het te noemen, ziet dit niet; de kennisbank draagt geen
        # persoonsgegevens (spoor E), en intrekken is de gewone weg (E-D8).
        gesprekken |= set((await conn.execute(select(b.gesprek_id).distinct().where(
            cast(b.inhoud, Text).like(f"%doc:{document_id}%")))).scalars())
    berichten = 0
    if gesprekken:
        rijen = (await conn.execute(select(b.id, b.inhoud).where(b.gesprek_id.in_(sorted(gesprekken))))).all()
        # Elk bericht van elk geraakt gesprek doorlopen is rekenwerk: buiten de event loop (AD3).
        for bericht_id, nieuw in await asyncio.to_thread(_geschoond, rijen, document_id, db.aware(nu).isoformat()):
            await conn.execute(update(db.gesprek_berichten).where(b.id == bericht_id).values(inhoud=nieuw))
            berichten += 1
        await conn.execute(insert(db.document_opschoning), [
            {"document_id": document_id, "gesprek_id": gid, "aangemaakt_op": nu} for gid in sorted(gesprekken)])
    return {"gesprekken": len(gesprekken), "berichten": berichten}


async def open_opschoning(limiet: int = 50) -> list[dict[str, Any]]:
    """De opdrachten die graph-qa nog moet uitvoeren, oudste eerst."""
    o = db.document_opschoning.c
    async with db.get_engine().connect() as conn:
        rijen = (await conn.execute(select(o.id, o.document_id, o.gesprek_id).where(o.klaar_op.is_(None))
                                    .order_by(o.id).limit(limiet))).all()
    return [{"id": r.id, "document_id": r.document_id, "gesprek_id": r.gesprek_id} for r in rijen]


async def opschoning_klaar(opdracht_id: int, telling: dict[str, int]) -> dict[str, Any]:
    """Een opdracht afmelden, met de telling van graph-qa. Al afgemeld: de eerste afmelding blijft."""
    o = db.document_opschoning.c
    async with db.get_engine().begin() as conn:
        rij = (await conn.execute(select(db.document_opschoning).where(o.id == opdracht_id)
                                  .with_for_update())).mappings().first()
        if rij is None:
            raise _fout(404, "Onbekende opdracht.")
        if rij["klaar_op"] is None:
            await conn.execute(update(db.document_opschoning).where(o.id == opdracht_id).values(
                klaar_op=db.utcnow(), telling=telling))
            await _audit(conn, "opgeschoond", AGENT, "systeem", document_id=rij["document_id"],
                         gesprek_id=rij["gesprek_id"], telling={k: int(v) for k, v in telling.items()})
        rij = (await conn.execute(select(db.document_opschoning).where(o.id == opdracht_id))).mappings().one()
    return {"id": rij["id"], "document_id": rij["document_id"], "gesprek_id": rij["gesprek_id"],
            "klaar_op": _tijd(rij["klaar_op"]), "telling": rij["telling"]}


async def _wis_voorstelpassages(conn, rij) -> None:
    """De passages uit dit document in de open kennisvoorstellen van de eigenaar (AD5): tekst uit een verwijderd
    document blijft nergens staan (D8). Het voorstel zelf blijft; de beheerder ziet dat het document weg is."""
    from bronmodel.contenttoets import OPEN_STATUSSEN

    k, h = db.kennisvoorstellen.c, db.kennisvoorstel_herkomst.c
    open_ = select(k.id).where(k.sleutel == f"sha:{rij['sha256']}", k.status.in_(OPEN_STATUSSEN))
    await conn.execute(update(db.kennisvoorstel_herkomst).where(h.voorstel_id.in_(open_), h.door == rij["eigenaar"])
                       .values(passage=null()))


async def _verwijder_in(conn, rij, actie: str, actor: str, rol: str, reden: str) -> None:
    """De inhoud weg, de grafsteen blijft (D8.1), en de gesprekken worden opgeschoond (D8.2): de berichten hier, de
    checkpoints en events door graph-qa (`document_opschoning`)."""
    telling = await _schoon_gesprekken(conn, rij["id"], db.utcnow())
    await _wis_inhoud(conn, rij["id"])
    await _wis_voorstelpassages(conn, rij)
    nu = db.utcnow()
    await conn.execute(update(db.documenten).where(db.documenten.c.id == rij["id"]).values(
        status="verwijderd", verwijderd_op=nu, verwijderd_door=actor, bijgewerkt_op=nu))
    await _audit(conn, actie, actor, rol, document_id=rij["id"], eigenaar=rij["eigenaar"], reden=reden,
                 sha256=rij["sha256"], grootte=rij["grootte"], status_was=rij["status"], opgeschoond=telling, **_wg(rij))


async def verwijder(document_id: str, door: str, *, eigenaar: str | None = None, rol: str = "gebruiker",
                    reden: str = "") -> dict[str, Any]:
    """Met `eigenaar` alleen een eigen document (een privédocument van een ander 404, een gedeeld 403); zonder (de
    beheerder) elk document. Al verwijderd geeft de grafsteen terug."""
    async with db.get_engine().begin() as conn:
        if eigenaar is not None:
            rij = await _eigen(conn, document_id, eigenaar, slot=True)
        else:
            rij = (await conn.execute(select(db.documenten).where(
                db.documenten.c.id == document_id).with_for_update())).mappings().first()
            if rij is None:
                raise _fout(404, "Onbekend document.")
        if rij["status"] != "verwijderd":
            await _verwijder_in(conn, rij, "verwijderd", door, rol, reden)
        rij = (await conn.execute(select(db.documenten).where(db.documenten.c.id == document_id))).mappings().one()
    logger.info("document_verwijderd", extra={"categorie": "documenten", "document_id": document_id, "rol": rol})
    return _document(rij)


async def verwijder_alles_van(eigenaar: str, door: str, reden: str) -> dict[str, Any]:
    """Alles van één gebruiker in één transactie (bij vertrek, D9)."""
    async with db.get_engine().begin() as conn:
        await _slot_eigenaar(conn, eigenaar)
        rijen = (await conn.execute(select(db.documenten).where(
            db.documenten.c.eigenaar == eigenaar, db.documenten.c.status != "verwijderd")
            .with_for_update())).mappings().all()
        for rij in rijen:
            await _verwijder_in(conn, rij, "verwijderd", door, "beheerder", reden)
    return {"eigenaar": eigenaar, "verwijderd": [r["id"] for r in rijen]}


def vastgelopen_grens(extractie_timeout_s: float) -> float:
    """Na hoeveel seconden zonder voortgang een verwerking als vastgelopen telt: minstens een kwartier, en altijd ruim
    boven de tijdgrens van de extractie (drie keer plus een minuut), zodat de bewaartaak nooit een document weigert waarvan
    het subproces nog mag lopen."""
    return max(900.0, 3 * extractie_timeout_s + 60)


async def ruim_op(*, vastgelopen_na_s: float | None = None) -> dict[str, list[str]]:
    """De bewaartaak: verwijder wat verlopen is (actie `verlopen`), en weiger een verwerking die bleef hangen (een
    replica die stopte terwijl de achtergrondtaak liep). Idempotent, dus veilig op elke replica."""
    if vastgelopen_na_s is None:
        vastgelopen_na_s = vastgelopen_grens(get_settings().documenten_extractie_timeout_s)
    nu = db.utcnow()
    d = db.documenten.c
    async with db.get_engine().connect() as conn:
        kandidaten = list((await conn.execute(select(d.id).where(
            d.status != "verwijderd", d.scope != PLATFORM, d.verloopt_op < nu).order_by(d.id))).scalars())
        hangend = list((await conn.execute(select(d.id).where(
            d.status.in_(("ontvangen", "controle", "verwerken")),
            d.bijgewerkt_op < nu - timedelta(seconds=vastgelopen_na_s)).order_by(d.id))).scalars())
    # Elk document in een eigen transactie (AD4): één dat faalt, staat in het log en houdt de rest niet tegen; de
    # volgende ronde probeert het opnieuw.
    verlopen: list[str] = []
    for doc_id in kandidaten:
        try:
            if await _verloop(doc_id, nu):
                verlopen.append(doc_id)
        except Exception:  # noqa: BLE001
            logger.exception("document_verlopen_mislukt", extra={"categorie": "documenten", "document_id": doc_id})
    vastgelopen: list[str] = []
    for doc_id in hangend:
        try:
            await weiger(doc_id, "onderbroken")
            vastgelopen.append(doc_id)
        except Exception:  # noqa: BLE001
            logger.exception("document_vastgelopen_mislukt", extra={"categorie": "documenten", "document_id": doc_id})
    if verlopen or vastgelopen:
        logger.info("documenten_opgeruimd", extra={"categorie": "documenten", "verlopen": len(verlopen),
                                                   "vastgelopen": len(vastgelopen)})
    return {"verlopen": verlopen, "vastgelopen": vastgelopen}


async def _verloop(document_id: str, nu) -> bool:
    """Eén verlopen document verwijderen, onder zijn rij-slot; False als een andere replica het al heeft, of als het
    intussen gebruikt of verwijderd is."""
    d = db.documenten.c
    async with db.get_engine().begin() as conn:
        rij = (await conn.execute(select(db.documenten).where(
            d.id == document_id, d.status != "verwijderd", d.scope != PLATFORM, d.verloopt_op < nu)
            .with_for_update(skip_locked=True))).mappings().first()
        if rij is None:
            return False
        await _verwijder_in(conn, rij, "verlopen", "systeem", "systeem", "bewaartermijn")
    return True


async def lus(interval_s: float) -> None:
    """De bewaartaak elke `interval_s` seconden, zolang de api draait (alleen met de proefvlag). Elke ronde indexeert ook
    de documenten met een oudere index opnieuw (`herindexeer`), tot er geen meer is, en herkent de wetsverwijzingen van de
    documenten waarbij dat nog niet lukte (`document_verwijzingen.herken_open`)."""
    while True:
        await ronde()
        await asyncio.sleep(interval_s)


async def ronde() -> None:
    """Eén ronde van de bewaartaak. Elke deeltaak heeft een eigen `try` (AD4): een fout in het opruimen houdt het
    herindexeren en het herkennen niet tegen."""
    async def herhaal(taak) -> None:
        while await taak():
            pass

    for naam, taak in (("opruimen", ruim_op), ("herindexeren", lambda: herhaal(herindexeer)),
                       ("herkennen", lambda: herhaal(verwijzingen.herken_open))):
        try:
            await taak()
        except Exception:  # noqa: BLE001 – de volgende ronde probeert het opnieuw
            logger.exception("documenten_bewaartaak_mislukt", extra={"categorie": "documenten", "taak": naam})


# --- het werkgebiedrapport (ADR-009, plan fase 5, besluit F3) ----------------------------------------------------

#: Een citaat telt vanaf zoveel woorden (zoals de controle van graph-qa: korter is een begrip, geen citaat).
MIN_CITAATWOORDEN = 5
#: Zoveel citaten per document hoogstens in het rapport.
MAX_CITATEN_PER_DOCUMENT = 50
_ALINEA_GRENS = re.compile(r"\n[ \t]*\n")
#: Citaattekens, zoals Lex ze schrijft: recht, typografisch en „…” (`grounding._PAREN` in graph-qa).
_CITAAT = re.compile(r'"([^"\n]+)"|“([^”\n]+)”|„([^”“"\n]+)[”“"]')


def _gewoon(tekst: str) -> str:
    return " ".join(tekst.split())


def citaten_in(tekst: str, paginas: dict[tuple[str, int], str], eenheden: dict[str, str]) -> list[tuple[str, int, str]]:
    """De citaten uit een antwoord van Lex die letterlijk op een pagina of blok van een gedeeld document staan:
    (document, nummer, citaat). Een citaat hoort bij een vindplaats `doc:<id>:p<n>` in dezelfde alinea (zoals Lex citeert,
    D4), en telt alleen als het op die pagina staat, op witruimte na. Een afgebroken woord uit de PDF (U+FFFE) mag aaneen
    of met een streepje geciteerd zijn. Zo komt er in het rapport nooit tekst die het document niet draagt."""
    uit: list[tuple[str, int, str]] = []
    for alinea in _ALINEA_GRENS.split(tekst or ""):
        plekken = [p for vp in externe_verwijzingen(alinea) if vp.brontype == "document"
                   and (p := doc_delen(vp.id)) and p.nummer and p.document in eenheden]
        if not plekken:
            continue
        for m in _CITAAT.finditer(alinea):
            citaat = _gewoon(next(g for g in m.groups() if g))
            if len(citaat.split()) < MIN_CITAATWOORDEN:
                continue
            for p in plekken:
                bron = paginas.get((p.document, p.nummer))
                if bron is not None and any(citaat in _gewoon(bron.replace("\ufffe", v)) for v in ("", "-")):
                    uit.append((p.document, p.nummer, citaat))
                    break
    return uit


def _citaten_per_document(teksten: list[str], paginas: dict[tuple[str, int], str],
                          klaar: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    """Per document de citaten uit de antwoorden (`citaten_in`), elk één keer, hoogstens `MAX_CITATEN_PER_DOCUMENT`."""
    citaten: dict[str, list[dict[str, Any]]] = {i: [] for i in klaar}
    gezien: set[tuple[str, int, str]] = set()
    for tekst in teksten:
        for document, nummer, citaat in citaten_in(tekst, paginas, klaar):
            if (document, nummer, citaat) in gezien or len(citaten[document]) >= MAX_CITATEN_PER_DOCUMENT:
                continue
            gezien.add((document, nummer, citaat))
            citaten[document].append({"vindplaats": doc_vindplaats(document, nummer, klaar[document]),
                                      "plek": eenheid_label(klaar[document], nummer), "nummer": nummer, "tekst": citaat})
    return citaten


async def rapport_documenten(werkgebied_id: str) -> list[dict[str, Any]]:
    """De bijlage *Eigen documenten* van het werkgebiedrapport (besluit F3, 3 dec 2026): elk document dat in dit
    werkgebied gedeeld is (ook een grafsteen), met bestandsnaam, `sha256`, uploaddatum en wie het deelde, en de citaten
    die Lex eruit gaf in een gesprek in dit werkgebied, met hun vindplaats. Een verwijderd document heeft geen citaten:
    zijn tekst is weg (D8), en het rapport toont de grafsteen."""
    d, b = db.documenten.c, db.gesprek_berichten.c
    async with db.get_engine().connect() as conn:
        docs = (await conn.execute(select(db.documenten).where(
            d.werkgebied_id == werkgebied_id, d.status.in_(("klaar", "verwijderd")))
            .order_by(d.geupload_op, d.id))).mappings().all()
        klaar = {r["id"]: (r["eenheid"] or PAGINA) for r in docs if r["status"] == "klaar"}
        paginas: dict[tuple[str, int], str] = {}
        teksten: list[str] = []
        if klaar:
            p = db.document_paginas.c
            paginas = {(r.document_id, r.nummer): r.tekst for r in (await conn.execute(select(
                p.document_id, p.nummer, p.tekst).where(p.document_id.in_(sorted(klaar))))).all()}
            in_werkgebied = select(db.gesprekken.c.id).where(db.gesprekken.c.werkgebied_id == werkgebied_id)
            teksten = [str((r.inhoud or {}).get("tekst") or "") for r in (await conn.execute(select(b.inhoud).where(
                b.gesprek_id.in_(in_werkgebied), b.rol == "assistant").order_by(b.id))).all()]
    # Elk antwoord in het werkgebied langs elke pagina: rekenwerk, buiten de event loop (AD3).
    citaten = await asyncio.to_thread(_citaten_per_document, teksten, paginas, klaar)
    return [{"id": r["id"], "titel": r["titel"], "bestandsnaam": r["bestandsnaam"], "sha256": r["sha256"],
             "geupload_op": _tijd(r["geupload_op"]), "gedeeld_door": r["eigenaar"],
             "verwijderd_op": _tijd(r["verwijderd_op"]) if r["status"] == "verwijderd" else None,
             "citaten": sorted(citaten.get(r["id"], []), key=lambda c: c["nummer"])} for r in docs]


# --- de beheerder: alleen metadata --------------------------------------------------------------------------------

async def beheer_lijst(eigenaar: str | None = None, status: str | None = None) -> dict[str, Any]:
    d = db.documenten.c
    q = select(db.documenten)
    if eigenaar:
        q = q.where(d.eigenaar == eigenaar)
    if status:
        q = q.where(d.status == status)
    async with db.get_engine().connect() as conn:
        rijen = (await conn.execute(q.order_by(d.geupload_op.desc(), d.id))).mappings().all()
        gesprekken = await _gesprekken_van(conn, [r["id"] for r in rijen])
        sommen = (await conn.execute(select(d.eigenaar, func.count(), func.coalesce(func.sum(d.grootte), 0))
                                     .where(d.status.in_(ACTIEF)).group_by(d.eigenaar).order_by(d.eigenaar))).all()
    return {"documenten": [_document(r, gesprekken=gesprekken[r["id"]]) for r in rijen],
            "per_eigenaar": [{"eigenaar": e, "aantal": n, "grootte": int(g)} for e, n, g in sommen]}


async def beheer_audit(eigenaar: str | None = None, actie: str | None = None,
                       document_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
    a = db.document_audit.c
    q = select(db.document_audit)
    if eigenaar:
        q = q.where(a.eigenaar == eigenaar)
    if actie:
        q = q.where(a.actie == actie)
    if document_id:
        q = q.where(a.document_id == document_id)
    async with db.get_engine().connect() as conn:
        rijen = (await conn.execute(q.order_by(a.id.desc()).limit(limit))).mappings().all()
    return [{"id": r["id"], "document_id": r["document_id"] or None, "eigenaar": r["eigenaar"] or None,
             "actie": r["actie"], "actor": r["actor"], "rol": r["rol"], "reden": r["reden"] or None,
             "details": r["details"] or {}, "tijdstip": _tijd(r["tijdstip"])} for r in rijen]
