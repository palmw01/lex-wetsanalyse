"""Atomische node-lagen. PostgreSQL is waarheid; RDF is een herbouwbare projectie.

Een database-slot serialiseert de kleine schrijftransacties, ook over API-processen.
Dit voorkomt gedeeltelijke batches en eigenaarverplaatsingen; geen process-local locks.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterable
from contextlib import asynccontextmanager

from fastapi import HTTPException
from sqlalchemy import ColumnElement, delete, insert, literal_column, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from bronmodel import BronFout, anker_actueel, element_actueel, valideer_ankers

from . import db, weergavestatus
from .auth import huidige_client
from .config import get_settings
from .annotatie_v2_contracts import (AFGEHANDELD, VERGRENDELD, Batch, Beslissing, Element, Laagbesluiten, Lifecycle,
                                      is_vervangen)
from .jas_klassen import JAS_SUBTYPEN, afleidt_past, subtype_past
from .validation import GELDIGE_JAS_KLASSEN


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def nodes_van(snapshot: dict) -> dict[str, dict]:
    nodes = snapshot["nodes"]
    return nodes if isinstance(nodes, dict) else {n["bron_iri"]: n for n in nodes}


#: De velden van een bronnode die een lezer nodig heeft om naar de wettekst terug te gaan (de bronreferentie).
BRONVELDEN = ("bron_iri", "jci", "url", "bron_url", "vindplaats", "label", "bwb_id")
#: Een snapshot-id is de hash van zijn inhoud, dus wat erin staat verandert nooit: de bronreferenties per snapshot
#: mogen in het proces blijven. Alleen de kleine velden van `BRONVELDEN`, niet de tekst.
_BRONREFERENTIES: dict[str, dict[str, dict]] = {}
_MAX_SNAPSHOTS = 64


def bronreferentie(node: dict | None) -> dict:
    """De weg van een bronnode naar de wettekst: de jci waar de BWB er een toekent, anders de werkende vindplaats
    (`bron_url`, het anker op de toestandspagina). Een jci verzinnen doen we niet: een afgeleide jci ziet er geldig uit
    en wijst soms naar de verkeerde tekst (`tools/bwb-import/app/rdf_vocab.py`, `bron_url`). `soort` zegt welke weg er
    is: `jci`, `anker` of `geen`."""
    n = node or {}
    uit = {k: n.get(k, "") or "" for k in BRONVELDEN}
    uit["soort"] = "jci" if uit["jci"] else ("anker" if uit["bron_url"] or uit["url"] else "geen")
    return uit


async def bronreferenties(conn, paren: set[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    """De bronreferentie per (snapshot-id, bron-IRI), uit de vastgelegde snapshots in Postgres (niet de graaf): zo
    noemt een drager de bron zoals die gold toen hij werd vastgelegd. Een paar zonder snapshot geeft soort `geen`."""
    nodig = {s for s, _ in paren if s and s not in _BRONREFERENTIES}
    if nodig:
        s = db.annotatie_v2_snapshots
        for r in (await conn.execute(select(s).where(s.c.id.in_(sorted(nodig))))).all():
            if len(_BRONREFERENTIES) >= _MAX_SNAPSHOTS:
                _BRONREFERENTIES.pop(next(iter(_BRONREFERENTIES)))
            _BRONREFERENTIES[r.id] = {iri: {k: n.get(k, "") for k in BRONVELDEN}
                                      for iri, n in nodes_van(r.inhoud).items()}
    return {(s, iri): bronreferentie((_BRONREFERENTIES.get(s) or {}).get(iri) or {"bron_iri": iri})
            for s, iri in paren}


def keten(nodes: dict, iri: str) -> list[str]:
    chain: list[str] = []
    while iri:
        if iri not in nodes or iri in chain:
            raise HTTPException(422, "Onvolledige of cyclische bronstructuur.")
        chain.append(iri)
        iri = nodes[iri].get("parent_iri") or ""
    return chain


def bereik_van(snapshot: dict, iri: str | None = None) -> set[str]:
    nodes = nodes_van(snapshot)
    iri = iri or snapshot["doel"]["bron_iri"]
    if iri not in nodes:
        raise HTTPException(404, "Bronnode bestaat niet in deze bronstand.")
    # Elke knoop één keer: per knoop de hele keten lopen is kwadratisch, en een regeling telt duizenden knopen.
    binnen: dict[str, bool] = {}
    for start in nodes:
        pad: list[str] = []
        key = start
        while key and key not in binnen:
            if key not in nodes or key in pad:
                raise HTTPException(422, "Onvolledige of cyclische bronstructuur.")
            pad.append(key)
            key = nodes[key].get("parent_iri") or ""
        onder = binnen.get(key, False)
        for key in reversed(pad):
            onder = onder or key == iri
            binnen[key] = onder
    return {key for key, onder in binnen.items() if onder}


#: Wat een eigen markering vastlegt: wie markeerde is een feit voor de audit, maar geen oordeel over een voorstel.
MARKERING = "markering"
#: Het zware deel van een element. Een antwoord op een besluit herhaalt het niet: het staat al bij de lezer.
ZWAAR = frozenset({"trace", "geproduceerd_door"})


#: De duiding van een agentvoorstel die een ronde opnieuw mag verversen (`batch`). Klasse, tekst en ankers horen
#: daar niet bij: die maken het id, dus een ander voorstel heeft een ander id. `trace` reist mee als er iets verandert.
VERVERS = frozenset({"jas_subtype", "afleidt", "toelichting", "alternatieven", "aandacht", "review_uitleg", "grounded"})


def _ververs(bestaand: dict, nieuw: dict) -> bool:
    """Mag een ronde opnieuw dit voorstel bijwerken, en verandert er iets? Alleen een actueel agentvoorstel waar
    niemand iets over besloot; een gelijk voorstel blijft byte-gelijk staan."""
    return (bestaand.get("herkomst") == "agent" and bestaand.get("lifecycle") == "voorgesteld"
            and not heeft_oordeel(bestaand) and not bestaand.get("verouderd")
            and any(bestaand.get(k) != nieuw.get(k) for k in VERVERS if k in nieuw))


def heeft_oordeel(element: dict) -> bool:
    """Draagt dit element een oordeel? De regel van de eigen markering zelf telt niet: die mag de maker nog
    bijwerken en wissen, tot iemand er iets over besloot."""
    return any(b.get("type") != MARKERING for b in element.get("beslissingen") or [])


def compact_element(element: dict) -> dict:
    return {k: v for k, v in element.items() if k not in ZWAAR}


def run_sleutel(run: dict) -> str:
    """De identiteit van een agent-ronde; de werkplek rekent dezelfde sleutel (`runSleutel`)."""
    return f"{run.get('ronde', '')}|{run.get('tijd', '')}|{run.get('model', '')}"


def zonder_meting(run: dict) -> dict:
    instellingen = {k: v for k, v in (run.get("instellingen") or {}).items() if k != "meting"}
    return {**{k: v for k, v in run.items() if k != "instellingen"}, **({"instellingen": instellingen} if instellingen else {})}


def compacte_weergave(view: dict) -> dict:
    """De weergave met de meting van elke ronde één keer (`runs`), in plaats van op elk element: anders groeit een
    artikel met het aantal elementen maal de meting. De export leest de volledige `weergave`."""
    runs: dict[str, dict] = {}
    elementen = []
    for e in view["elementen"]:
        run = e.get("geproduceerd_door") or {}
        if run:
            runs.setdefault(run_sleutel(run), run)
            e = {**e, "geproduceerd_door": zonder_meting(run)}
        elementen.append(e)
    return {**view, "elementen": elementen, "runs": runs}


#: Wat een element in de lijstvorm draagt (`GET weergave?vorm=lijst`, B-1): genoeg om het te beoordelen en erover te
#: beslissen, zonder trace, meting, beslissingen en bronsegmenten. De tekst van de bron haal je los (`bron_lezen`).
LIJST_ELEMENT = ("id", "laag_id", "eigenaar_iri", "klasse", "jas_subtype", "afleidt", "tekst", "toelichting", "ankers",
                 "lifecycle", "herkomst", "aandacht", "verouderd", "beslist_door")
LIJST_RELATIE = ("id", "type", "leesvorm", "van", "naar", "lifecycle", "herkomst", "volgorde", "veranderd")


def lijst_weergave(view: dict) -> dict:
    """De weergave als lijst (B-1): per element alleen wat de jurist beoordeelt, plus de lagen met hun revisie (voor
    een besluit) en de relaties zonder bewijs. De weergave van één lid was 105k tekens; een agent of MCP-client liep
    daarop vast. De werkplek leest de gewone weergave."""
    def kort(d: dict, sleutels: tuple[str, ...]) -> dict:
        return {k: d[k] for k in sleutels if k in d}
    return {"schema_versie": view["schema_versie"], "vorm": "lijst", "doel": view["doel"],
            "snapshot_id": view["snapshot_id"],
            "lagen": [kort(laag, ("id", "bron_iri", "revisie", "status")) for laag in view["lagen"]],
            "elementen": [{**kort(e, LIJST_ELEMENT), "beslissingen": len(e.get("beslissingen") or [])}
                          for e in view["elementen"]],
            "relaties": [kort(r, LIJST_RELATIE) for r in view.get("relaties") or []],
            "impliciet": view.get("impliciet") or [],
            "vervangen": len(view.get("vervangen") or []), "verwijzingen": len(view.get("verwijzingen") or []),
            "dekking": view.get("dekking"), "verwijderd": view.get("verwijderd")}


def is_terugval(element: dict | Element) -> bool:
    """Een voorstel waarbij geen klasse gekozen is: het draagt bewust geen klasse, de jurist kiest."""
    trace = element.trace if isinstance(element, Element) else (element.get("trace") or {})
    return ((trace or {}).get("beslissing") or {}).get("door") == "terugval"


def valideer(element: Element, snapshot: dict, scope: set[str]) -> dict:
    # Een lege klasse mag alleen bij een terugval: daar doet het element bewust geen klasseclaim.
    zonder_klasse = element.klasse == "" and is_terugval(element)
    if not (zonder_klasse or element.klasse in GELDIGE_JAS_KLASSEN) or not element.tekst.strip():
        raise HTTPException(422, "Ongeldige klasse of leeg fragment.")
    nodes = nodes_van(snapshot)
    seen = set()
    for anker in element.ankers:
        if anker.bron_iri not in scope:
            raise HTTPException(422, "Anker valt buiten het gevraagde bereik.")
        node = nodes[anker.bron_iri]
        if (anker.eind <= anker.start or anker.eind > len(node.get("tekst", ""))
                or node.get("bron_hash") != anker.bron_hash
                or node.get("tekst", "")[anker.start:anker.eind] != anker.tekst):
            raise HTTPException(422, "Anker komt niet overeen met de actuele brontekst.")
        key = (anker.bron_iri, anker.start, anker.eind)
        if key in seen:
            raise HTTPException(422, "Dubbel anker.")
        seen.add(key)
    if element.tekst != " ".join(a.tekst for a in element.ankers):
        raise HTTPException(422, "Elementtekst moet de ankerfragmenten in volgorde bevatten.")
    try:
        owner = valideer_ankers(snapshot, [a.model_dump() for a in element.ankers])
    except BronFout as exc:
        raise HTTPException(422, str(exc)) from exc
    result = element.model_dump(mode="json")
    result.update(eigenaar_iri=owner, snapshot_id=snapshot["snapshot_id"])
    return result


@asynccontextmanager
async def schrijftransactie():
    # Elke laagwijziging loopt via `_raak`, die de laag hier noteert. Pas ná een geslaagde commit gaan
    # die lagen naar de graaf; bij een fout (ook een 409/412) komt de regel eronder nooit aan de beurt.
    te_projecteren: set[str] = set()
    async with db.get_engine().begin() as conn:
        conn.info["te_projecteren"] = te_projecteren
        conn.info["geraakt"], conn.info["acties"] = {}, []
        try:
            try:
                async with conn.begin_nested():
                    await conn.execute(insert(db.annotatie_v2_state).values(id=1, revisie=0))
            except IntegrityError:
                pass
            await conn.execute(select(db.annotatie_v2_state).where(
                db.annotatie_v2_state.c.id == 1).with_for_update())
            yield conn  # NOSONAR: na de yield staat het wegschrijven, dat alleen bij succes mag; bij een fout niets schrijven is bedoeld
            await _revisieregels(conn)
        finally:
            for sleutel in ("te_projecteren", "geraakt", "acties", "actor"):
                conn.info.pop(sleutel, None)
    from .graaf_projectie_v2 import na_mutatie
    na_mutatie(sorted(te_projecteren))


@asynccontextmanager
async def leestransactie():
    async with db.get_engine().connect() as conn:
        if conn.dialect.name == "postgresql":
            await conn.execution_options(isolation_level="REPEATABLE READ")
        async with conn.begin():
            yield conn


async def _audit(conn, actor: str, actie: str, detail: dict, element_id: str | None = None,
                 laag_id: str | None = None):
    await conn.execute(insert(db.annotatie_v2_audit).values(
        actor=actor, actie=actie, detail=detail, element_id=element_id, laag_id=laag_id, tijdstip=db.utcnow(),
        client=huidige_client.get() or None))
    # Wat deze transactie deed, voor de revisieregels aan het eind ervan (`_revisieregels`).
    if "acties" in conn.info:
        conn.info["actor"] = actor
        conn.info["acties"].append({"actie": actie, "laag_id": laag_id, **({"element_id": element_id} if element_id else {}),
                                    **({"status": detail["status"]} if actie == "laag-status" else {})})


async def _revisieregels(conn):
    """Eén auditregel `revisie` per laag die deze transactie raakte, met wat er gebeurde.

    De revisie zelf komt uit `_raak`; de acties zijn de auditregels van dezelfde transactie die bij
    deze laag horen, of bij geen enkele laag (de batch van een ronde van Lex). Zo is de historie per
    laag één select op `laag_id`, zonder de volgorde van losse regels te hoeven reconstrueren."""
    for laag_id, revisie in conn.info.get("geraakt", {}).items():
        acties = [{k: v for k, v in a.items() if k != "laag_id"} for a in conn.info.get("acties", [])
                  if a["laag_id"] in (None, laag_id)]
        await conn.execute(insert(db.annotatie_v2_audit).values(
            actor=conn.info.get("actor", ""), actie="revisie", detail={"revisie": revisie, "acties": acties},
            element_id=None, laag_id=laag_id, tijdstip=db.utcnow(), client=huidige_client.get() or None))


async def _lagen(conn) -> dict[str, dict]:
    rows = (await conn.execute(select(db.annotatie_v2_lagen))).mappings().all()
    return {r["bron_iri"]: dict(r) for r in rows}


def laag_stand(status: str, elementen: list[dict]) -> dict:
    """De weergavestatus van een laag (`weergavestatus.van_annotatie`), over de actuele markeringen: niet verouderd en
    niet vervangen. Het overzicht en het paneel tellen zo hetzelfde."""
    actueel = [e for e in elementen if not e.get("verouderd") and not is_vervangen(e)]
    return weergavestatus.van_annotatie(status, markeringen=len(actueel),
                                        te_beoordelen=sum(e["lifecycle"] not in AFGEHANDELD for e in actueel))


def publiek_laag(layer: dict) -> dict:
    return {k: v for k, v in layer.items() if k != "updated"}


def slot_van(element: dict, laag_status: str | None) -> str:
    """Waarom dit element niet zomaar te wijzigen is. De werkplek rekent dezelfde regel (`slotVan`), met
    dezelfde gevallen in `frontend/lib/slotregel.json`, zodat er geen knop staat waar de api een 409 geeft.

    `alleen-lezen`: verouderd of vervangen, er kan niets meer. `laag`: eerst de laag heropenen. `element`: heropenen of
    een opmerking kan, de rest niet. Een eigen markering zonder oordeel van een ander blijft bewerkbaar."""
    if element.get("verouderd") or is_vervangen(element):
        return "alleen-lezen"
    if laag_status not in (None, "in_review"):
        return "laag"
    if element["lifecycle"] in VERGRENDELD and (element.get("herkomst") != "mens" or heeft_oordeel(element)):
        return "element"
    return "geen"


async def _bewaar_snapshot(conn, snapshot: dict):
    table = db.annotatie_v2_snapshots
    if not (await conn.execute(select(table.c.id).where(table.c.id == snapshot["snapshot_id"]))).first():
        await conn.execute(insert(table).values(id=snapshot["snapshot_id"], inhoud=snapshot))


def _heropen_eerst(melding: str) -> HTTPException:
    """Afgerond werk is alleen-lezen tot het heropend is. graph-qa herkent dit aan de code, de werkplek toont `melding`."""
    return HTTPException(409, {"fout": "heropen_nodig", "melding": melding})


def verwacht_per_bron(expected: dict, layers: dict) -> dict:
    """`verwachte_revisies` per bron-IRI. Een client mag een laag ook met haar id noemen: de routes per laag
    (`/lagen/{laag}/…`) spreken in laag-id's, en een agent die dat overnam kreeg een 412 zonder uitleg. Twee sleutels voor
    dezelfde laag met een ander getal zijn een fout (422 `dubbele_sleutel`)."""
    per_id = {layer["id"]: iri for iri, layer in layers.items()}
    uit: dict = {}
    for sleutel, revisie in expected.items():
        iri = per_id.get(sleutel, sleutel)
        if iri in uit and uit[iri] != revisie:
            raise HTTPException(422, {"fout": "dubbele_sleutel", "bron_iri": iri,
                                      "melding": "Deze laag staat twee keer in verwachte_revisies, met een ander getal."})
        uit[iri] = revisie
    return uit


async def _laag(conn, layers: dict, iri: str, snapshot_id: str, expected: dict) -> dict:
    layer = layers.get(iri)
    revision = layer["revisie"] if layer else 0
    if verwacht_per_bron(expected, layers).get(iri, 0) != revision:
        raise HTTPException(412, {"fout": "revisie_conflict", "bron_iri": iri, "revisie": revision,
                                  "melding": f"De laag van {iri} staat op revisie {revision}. Geef die mee in "
                                             "verwachte_revisies, met de bron-IRI of het laag-id als sleutel."})
    if layer and layer["status"] != "in_review":
        raise _heropen_eerst("Heropen de laag voordat je haar wijzigt.")
    if layer is None:
        layer = dict(id=uuid.uuid4().hex, bron_iri=iri, revisie=0, status="in_review",
                     snapshot_id=snapshot_id, geprojecteerd_revisie=0, updated=db.utcnow())
        await conn.execute(insert(db.annotatie_v2_lagen).values(**layer))
        layers[iri] = layer
    return layer


async def _raak(conn, layer: dict, snapshot_id: str):
    layer.update(revisie=layer["revisie"] + 1, snapshot_id=snapshot_id, updated=db.utcnow())
    conn.info.get("te_projecteren", set()).add(layer["id"])
    if "geraakt" in conn.info:
        conn.info["geraakt"][layer["id"]] = layer["revisie"]
    await conn.execute(update(db.annotatie_v2_lagen).where(
        db.annotatie_v2_lagen.c.id == layer["id"]).values(**layer))
    await conn.execute(update(db.annotatie_v2_state).where(db.annotatie_v2_state.c.id == 1).values(
        revisie=db.annotatie_v2_state.c.revisie + 1))


def _sleutel(e: dict) -> str:
    """Canonieke ankers onderscheiden identieke woorden op verschillende plekken."""
    return digest({"klasse": e["klasse"], "ankers": e["ankers"]})


def _levend(e: dict) -> bool:
    """Verouderd en vervangen zijn historie: een nieuw voorstel vergelijkt er niet mee."""
    return not e.get("verouderd") and not is_vervangen(e)


def _toets_batch(req: Batch, snapshot: dict, scope: set[str]) -> list[dict]:
    """De gevalideerde elementen van de batch; een batch die niet bij de bronstand of het bereik past, gaat niet door."""
    values = [valideer(e, snapshot, scope) for e in req.elementen]
    if not set(req.dekking.bereik) <= scope:
        raise HTTPException(422, "Dekking valt buiten het gevraagde bereik.")
    if req.dekking.voltooid:
        text_nodes = {i for i in scope if nodes_van(snapshot)[i].get("tekst")}
        if not text_nodes <= set(req.dekking.bereik):
            raise HTTPException(422, "Voltooide dekking mist tekstsegmenten.")
        if len(text_nodes) > 1 and not req.dekking.parent_context:
            raise HTTPException(422, "Volledige ouderdekking vereist analyse van de oudercontext.")
    return values


class _Ronde:
    """Eén batch in zijn schrijftransactie: de lagen, de elementen van nu en de lagen die de batch raakt."""

    def __init__(self, conn, req: Batch, snapshot: dict, actor: str, mens: bool, scope: set[str], layers: dict,
                 current: dict):
        self.conn, self.req, self.snapshot, self.actor, self.mens = conn, req, snapshot, actor, mens
        self.scope, self.layers, self.current = scope, layers, current
        self.touched: dict = {}

    async def raak(self, owner: str) -> dict:
        if owner not in self.touched:
            self.touched[owner] = await _laag(self.conn, self.layers, owner, self.req.snapshot_id, self.req.verwachte_revisies)
        return self.touched[owner]

    def bekend(self, value: dict) -> dict | None:
        # Het id volgt uit de kandidaat. Is het element daarna gecorrigeerd, dan wijkt de digest af
        # terwijl het hetzelfde voorstel blijft: een nieuwe ronde mag daar niet op stranden.
        bestaand = self.current.get(value["id"]) if value["id"] else None
        return bestaand if bestaand and _levend(bestaand) else None

    def niet_actueel(self, e: dict) -> bool:
        return any(a["bron_iri"] in self.scope and not anker_actueel(a, nodes_van(self.snapshot)) for a in e["ankers"])

    async def heropen_gewijzigde_lagen(self) -> set[str]:
        """Een nieuwe brontekst heropent de getroffen laag, maar wist nooit het oude oordeel."""
        changed_owners = {e["eigenaar_iri"] for e in self.current.values() if not e.get("verouderd") and self.niet_actueel(e)}
        for iri in changed_owners:
            layer = self.layers.get(iri)
            if layer and layer["status"] != "in_review":
                if verwacht_per_bron(self.req.verwachte_revisies, self.layers).get(iri, 0) != layer["revisie"]:
                    raise HTTPException(412, "Laag is intussen gewijzigd.")
                layer["status"] = "in_review"
                await _audit(self.conn, self.actor, "laag-bron-gewijzigd",
                             {"laag_id": layer["id"], "snapshot_id": self.req.snapshot_id}, laag_id=layer["id"])
        return changed_owners

    async def raak_eigenaren(self, values: list[dict], changed_owners: set[str]) -> None:
        """Iedere volledig behandelde tekstnode krijgt ook zonder gevonden elementen een laag."""
        existing_keys = {_sleutel(e) for e in self.current.values() if _levend(e)}
        owners = ({v["eigenaar_iri"] for v in values if _sleutel(v) not in existing_keys and not self.bekend(v)}
                  | {i for i in self.req.dekking.bereik if i not in self.layers} | changed_owners)
        for iri in sorted(owners):
            self.touched[iri] = await _laag(self.conn, self.layers, iri, self.req.snapshot_id, self.req.verwachte_revisies)

    async def verouder(self) -> None:
        """Verouder alleen werkelijk gewijzigde bronankers; oordelen blijven als historie staan."""
        for old in self.current.values():
            if old.get("verouderd") or not any(a["bron_iri"] in self.scope for a in old["ankers"]):
                continue
            if self.niet_actueel(old):
                await self.raak(old["eigenaar_iri"])
                old["verouderd"] = True
                await self.conn.execute(update(db.annotatie_v2_elementen).where(
                    db.annotatie_v2_elementen.c.id == old["id"]).values(inhoud=old))
                await _audit(self.conn, self.actor, "bron-gewijzigd", {"snapshot_id": self.req.snapshot_id}, old["id"],
                             old["laag_id"])

    async def leg_vast(self, value: dict, opnieuw: bool) -> dict:
        """Eén voorgesteld element: een bestaand voorstel blijft of wordt ververst, anders komt er een nieuw."""
        existing = next((x for x in self.current.values() if _levend(x) and _sleutel(x) == _sleutel(value)), None)
        existing = existing or self.bekend(value)
        if existing and opnieuw and _ververs(existing, value):
            return await self._ververs_voorstel(existing, value)
        if existing:
            return existing  # nooit menselijke historie of afwijzingen met agentwerk overschrijven
        # Een terugval (geen klasse) en een element mét klasse op dezelfde ankers zijn hetzelfde
        # voorstel. Een nieuwe terugval laat een bestaande klasse staan; een nieuwe klassekeuze
        # vervangt een terugval die nog niemand beoordeelde – anders staan ze naast elkaar.
        zelfde = next((x for x in self.current.values() if _levend(x) and x["ankers"] == value["ankers"]
                       and (x["klasse"] == "" or value["klasse"] == "")), None)
        if zelfde and value["klasse"] == "":
            return zelfde
        if zelfde and not zelfde.get("beslissingen") and zelfde.get("herkomst") != "mens":
            return await self._kies_klasse(zelfde, value)
        # Maakt een latere ronde een vervangen voorstel weer (zelfde id), dan leeft het weer op: niemand
        # besliste erover (anders was het niet vervangen), dus de nieuwe uitkomst neemt zijn plaats in.
        terug = self.current.get(value["id"]) if value["id"] and not self.mens else None
        if terug and is_vervangen(terug) and not terug.get("verouderd"):
            return await self._herstel(terug, value)
        return await self._maak(value)

    async def _ververs_voorstel(self, existing: dict, value: dict) -> dict:
        # Een ronde opnieuw ververst een voorstel waar niemand over besliste: anders bereikt een betere
        # keten (subtype, toelichting, alternatieven) een element met hetzelfde id nooit.
        await self.raak(existing["eigenaar_iri"])
        velden = sorted(k for k in VERVERS if existing.get(k) != value.get(k))
        bijgewerkt = {**existing, **{k: value[k] for k in VERVERS | {"trace"} if k in value},
                      "geproduceerd_door": self.req.run}
        await self.conn.execute(update(db.annotatie_v2_elementen).where(
            db.annotatie_v2_elementen.c.id == existing["id"]).values(inhoud=bijgewerkt))
        await _audit(self.conn, self.actor, "element-bijgewerkt", {"batch_id": self.req.batch_id, "velden": velden},
                     existing["id"], existing["laag_id"])
        self.current[existing["id"]] = bijgewerkt
        return bijgewerkt

    async def _kies_klasse(self, zelfde: dict, value: dict) -> dict:
        bijgewerkt = {**zelfde, **{k: v for k, v in value.items() if k not in {"id", "eigenaar_iri"}},
                      "laag_id": self.touched[zelfde["eigenaar_iri"]]["id"] if zelfde["eigenaar_iri"] in self.touched
                      else zelfde["laag_id"], "geproduceerd_door": self.req.run}
        await self.conn.execute(update(db.annotatie_v2_elementen).where(
            db.annotatie_v2_elementen.c.id == zelfde["id"]).values(inhoud=bijgewerkt))
        await _audit(self.conn, self.actor, "element-klasse-gekozen", {"batch_id": self.req.batch_id,
                     "klasse": value["klasse"]}, zelfde["id"], bijgewerkt["laag_id"])
        self.current[zelfde["id"]] = bijgewerkt
        return bijgewerkt

    async def _herstel(self, terug: dict, value: dict) -> dict:
        hersteld = {**{k: v for k, v in terug.items() if k != "vervangen_in"},
                    **{k: v for k, v in value.items() if k != "id"},
                    "laag_id": self.touched[value["eigenaar_iri"]]["id"], "lifecycle": Lifecycle.voorgesteld.value,
                    "geproduceerd_door": self.req.run}
        await self.conn.execute(update(db.annotatie_v2_elementen).where(
            db.annotatie_v2_elementen.c.id == terug["id"]).values(laag_id=hersteld["laag_id"], inhoud=hersteld))
        await _audit(self.conn, self.actor, "element-hersteld", {"batch_id": self.req.batch_id}, terug["id"], hersteld["laag_id"])
        self.current[terug["id"]] = hersteld
        return hersteld

    async def _maak(self, value: dict) -> dict:
        mens, actor = self.mens, self.actor
        # Een verouderd element met dit id blijft als historie staan; het nieuwe krijgt een eigen id.
        element_id = value["id"] if value["id"] and value["id"] not in self.current else uuid.uuid4().hex
        value.update(id=element_id, laag_id=self.touched[value["eigenaar_iri"]]["id"],
                     lifecycle="human_approved" if mens else "voorgesteld", herkomst="mens" if mens else "agent",
                     aangemaakt_door=actor, verouderd=False, geproduceerd_door=self.req.run,
                     # Ook een eigen markering staat in de beslissingen: de audit van een element is compleet.
                     beslissingen=[{"type": MARKERING, "actor": actor, "tijd": db.utcnow().isoformat(), "comment": "",
                                    "review_reason": None, "wijziging": {"klasse": value["klasse"]}}] if mens else [])
        await self.conn.execute(insert(db.annotatie_v2_elementen).values(
            id=element_id, laag_id=value["laag_id"], inhoud=value))
        await _audit(self.conn, actor, "element-gemaakt", {"batch_id": self.req.batch_id}, element_id, value["laag_id"])
        self.current[element_id] = value
        return value


async def batch(req: Batch, snapshot: dict, actor: str, *, mens: bool = False) -> dict:
    # Zonder relatievoorstellen dezelfde vingerafdruk als voor het veld bestond: een herhaalde batch blijft idempotent.
    fingerprint = digest({"request": req.model_dump(mode="json", exclude=None if req.relaties else {"relaties"}),
                          "actor": actor, "mens": mens})
    async with schrijftransactie() as conn:
        cached = (await conn.execute(select(db.annotatie_v2_batches).where(
            db.annotatie_v2_batches.c.id == req.batch_id))).mappings().first()
        if cached:
            if cached["payload_hash"] != fingerprint:
                raise HTTPException(409, "Batch-ID is al gebruikt voor andere inhoud of gebruiker.")
            return cached["antwoord"]
        if req.snapshot_id != snapshot["snapshot_id"]:
            raise HTTPException(409, "Bronstand gewijzigd; laad het bereik opnieuw.")
        scope = bereik_van(snapshot)
        values = _toets_batch(req, snapshot, scope)
        await _bewaar_snapshot(conn, snapshot)
        layers = await _lagen(conn)
        all_elements = (await conn.execute(select(db.annotatie_v2_elementen))).mappings().all()
        r = _Ronde(conn, req, snapshot, actor, mens, scope, layers, {e["id"]: e["inhoud"] for e in all_elements})
        changed_owners = await r.heropen_gewijzigde_lagen()
        reuse = req.run.get("modus") == "hergebruik" and not values
        if reuse and not (await dekking(snapshot, conn))["voltooid"]:
            raise HTTPException(409, "Dit bereik is nog niet volledig geannoteerd.")
        # Dekkingsregistratie is geen inhoudswijziging: een ouderanalyse mag afgeronde,
        # ongewijzigde kindlagen hergebruiken zonder hun status/revisie aan te raken.
        if not reuse:
            await r.raak_eigenaren(values, changed_owners)
            await r.verouder()
        opnieuw = req.run.get("modus") == "opnieuw" and not mens
        saved = [await r.leg_vast(value, opnieuw) for value in values]
        return await _rond_af(r, saved, opnieuw, fingerprint)


async def _rond_af(r: _Ronde, saved: list[dict], opnieuw: bool, fingerprint: str) -> dict:
    """Na de elementen: vervangen voorstellen, relatievoorstellen, de revisies, de dekking en het antwoord."""
    conn, req, snapshot, actor, mens, touched = r.conn, r.req, r.snapshot, r.actor, r.mens, r.touched
    vervangen = await _vervang_oude_voorstellen(conn, req, r.current, saved, r.scope, r.layers, touched, actor) \
        if req.run.get("modus") == "opnieuw" and req.dekking.voltooid and not mens else []
    # Relatievoorstellen van de keten (ADR-011): ná de elementen, onder hetzelfde slot, met de ankers omgezet naar de
    # elementen die hier net zijn opgeslagen. Een eigen markering (`mens`) draagt er geen.
    relaties: dict[str, list] = {"relaties": [], "overgeslagen": [], "vervangen": []}
    if not mens and (req.relaties or (opnieuw and req.dekking.voltooid)):
        from .annotatie_v2_relaties import leg_voorstellen
        relaties = await leg_voorstellen(conn, req, saved, r.layers, touched, r.scope, actor,
                                         opnieuw=opnieuw and req.dekking.voltooid)
    for layer in touched.values():
        await _raak(conn, layer, req.snapshot_id)
    if req.dekking.voltooid:
        await conn.execute(insert(db.annotatie_v2_dekking).values(id=uuid.uuid4().hex,
            bron_iri=snapshot["doel"]["bron_iri"], snapshot_id=req.snapshot_id,
            inhoud={**req.dekking.model_dump(), "run": req.run, "batch_id": req.batch_id,
                    "tijd": db.utcnow().isoformat()}))
    result = {"schema_versie": 2, "batch_id": req.batch_id, "doel": snapshot["doel"],
              "annotatie_doel": {**snapshot["doel"], "snapshot_id": req.snapshot_id},
              "snapshot_id": req.snapshot_id, "lagen": [publiek_laag(x) for x in touched.values()],
              "elementen": saved, "vervangen": vervangen, "relaties": relaties["relaties"],
              "relaties_overgeslagen": relaties["overgeslagen"], "relaties_vervangen": relaties["vervangen"]}
    # Het beslisregister (V4) hoort bij de batch en staat daarom in dit auditrecord: zo is het
    # terug te lezen via de weergave en de export, ook voor kandidaten zonder element.
    await _audit(conn, actor, "batch", {"batch_id": req.batch_id,
        "bron_iri": snapshot["doel"]["bron_iri"], "run": req.run, "dekking": req.dekking.model_dump(),
        "beslissingen": [b.model_dump() for b in req.beslissingen]})
    await conn.execute(insert(db.annotatie_v2_batches).values(
        id=req.batch_id, payload_hash=fingerprint, antwoord=result))
    return result


async def _vervang_oude_voorstellen(conn, req: Batch, current: dict, saved: list[dict], scope: set[str], layers: dict,
                                    touched: dict, actor: str) -> list[str]:
    """Een ronde `opnieuw` met voltooide dekking is de nieuwe uitkomst voor haar bereik: een voorstel van Lex dat
    ze niet meer maakte, is daarna `vervangen`. Alleen wat van de agent kwam, nog actueel is en waarover niemand
    besliste (geen oordeel, geen opmerking); een eigen markering, een besluit en een afgeronde laag blijven staan.
    Niets wordt gewist: de rij, de herkomst en de audit blijven, met een regel `element-vervangen`."""
    nieuw = {v["id"] for v in saved}
    uit = []
    for old in sorted(current.values(), key=lambda e: e["id"]):
        if (old["id"] in nieuw or old["eigenaar_iri"] not in scope or old.get("herkomst") == "mens"
                or old.get("verouderd") or is_vervangen(old) or old["lifecycle"] in AFGEHANDELD or heeft_oordeel(old)):
            continue
        owner = old["eigenaar_iri"]
        layer = touched.get(owner) or layers.get(owner)
        if layer is None or layer["status"] != "in_review":
            continue
        if owner not in touched:
            touched[owner] = await _laag(conn, layers, owner, req.snapshot_id, req.verwachte_revisies)
        value = {**old, "lifecycle": Lifecycle.vervangen.value,
                 "vervangen_in": {"batch_id": req.batch_id, "tijd": db.utcnow().isoformat()}}
        await conn.execute(update(db.annotatie_v2_elementen).where(
            db.annotatie_v2_elementen.c.id == old["id"]).values(inhoud=value))
        await _audit(conn, actor, "element-vervangen", {"batch_id": req.batch_id, "run": run_sleutel(req.run)},
                     old["id"], old["laag_id"])
        current[old["id"]] = value
        uit.append(old["id"])
    return uit


#: Snapshots per id, per proces. Een snapshot-id is de hash van zijn inhoud, dus een bewaarde snapshot verandert nooit.
_SNAPSHOTS: dict[str, dict] = {}
MAX_SNAPSHOTS = 64


async def _snapshots(conn, ids: set[str]) -> dict[str, dict]:
    """De snapshots met deze id's, uit het geheugen waar dat kan. Gedeeld: niet wijzigen."""
    uit = {i: _SNAPSHOTS[i] for i in ids if i in _SNAPSHOTS}
    ontbreekt = sorted(ids - set(uit))
    if ontbreekt:
        for r in (await conn.execute(select(db.annotatie_v2_snapshots).where(
                db.annotatie_v2_snapshots.c.id.in_(ontbreekt)))).all():
            uit[r.id] = r.inhoud
            while len(_SNAPSHOTS) >= MAX_SNAPSHOTS:
                del _SNAPSHOTS[next(iter(_SNAPSHOTS))]
            _SNAPSHOTS[r.id] = r.inhoud
    return uit


def leeg_cache() -> None:
    """Voor tests."""
    _SNAPSHOTS.clear()


async def dekking(snapshot: dict, conn=None) -> dict:
    if conn is None:
        async with db.get_engine().connect() as connection:
            return await dekking(snapshot, connection)
    target = snapshot["doel"]["bron_iri"]
    scope = bereik_van(snapshot)
    nodes = nodes_van(snapshot)
    # Alleen de metingen die iets over dit doel kunnen zeggen: het bereik van een meting ligt onder haar eigen bronnode
    # (`_Ronde` toetst dat), dus een meting telt mee als haar node in de scope ligt of erboven. De rest van de tabel en
    # de snapshots van andere regelingen blijven ongelezen.
    relevant = sorted(scope | set(keten(nodes, target)))
    rows = (await conn.execute(select(db.annotatie_v2_dekking).where(
        db.annotatie_v2_dekking.c.bron_iri.in_(relevant)))).mappings().all()
    snapshots = await _snapshots(conn, {r["snapshot_id"] for r in rows})
    covered: set[str] = set()
    complete = False
    parent_context = False
    # Per bronnode de recentste structurele meting die nog over déze tekst gaat (zelfde hash): een
    # oudere meting wijst met haar offsets naar een tekst die er niet meer staat.
    structureel: dict[str, tuple[str, dict]] = {}
    def signature(tree: dict, keys: set[str]):
        return {i: (tree[i].get("parent_iri"), tree[i]["bron_hash"]) for i in keys}
    huidig = signature(nodes, scope)
    text_nodes = {i for i in scope if nodes[i].get("tekst")}
    # Per bronstand één keer vergelijken: de rijen van één regeling delen meestal dezelfde stand.
    zelfde_stand: dict[str, bool] = {}
    for row in rows:
        old_snapshot = snapshots.get(row["snapshot_id"])
        if old_snapshot is None:
            continue
        old = nodes_van(old_snapshot)
        reached = set(row["inhoud"].get("bereik", []))
        tijd = str(row["inhoud"].get("tijd", ""))
        for iri, meting in (row["inhoud"].get("structureel") or {}).items():
            if (iri in scope and iri in old and old[iri]["bron_hash"] == nodes[iri]["bron_hash"]
                    and tijd >= structureel.get(iri, ("", {}))[0]):
                structureel[iri] = (tijd, meting)
        covered.update(i for i in reached & scope if i in old
                       and old[i]["bron_hash"] == nodes[i]["bron_hash"]
                       and old[i].get("parent_iri") == nodes[i].get("parent_iri"))
        if target not in old or row["bron_iri"] not in old:
            continue
        if row["bron_iri"] not in keten(old, target):
            continue
        if row["snapshot_id"] not in zelfde_stand:
            zelfde_stand[row["snapshot_id"]] = signature(old, bereik_van(old_snapshot, target)) == huidig
        context = len(text_nodes) <= 1 or row["inhoud"].get("parent_context", False)
        if zelfde_stand[row["snapshot_id"]] and text_nodes <= reached and context:
            complete, parent_context = True, True
    return {"status": "ok", "doel": snapshot["doel"], "snapshot_id": snapshot["snapshot_id"],
            "voltooid": complete, "bereik": sorted(covered), "parent_context": parent_context,
            "structureel": {iri: m for iri, (_t, m) in sorted(structureel.items())}}


def _met_veroudering(value: dict, nodes: dict) -> dict:
    """Een element is verouderd als een van zijn ankers niet meer op de tekst van nu staat (`bronmodel.anker_actueel`)."""
    value["verouderd"] = not element_actueel(value, nodes)
    return value


def compacte_inhoud(conn) -> ColumnElement:
    """De kolom `inhoud` van een element zonder `ZWAAR`: op Postgres al in de query, anders doet `compact_element` het."""
    inhoud: ColumnElement = db.annotatie_v2_elementen.c.inhoud
    if conn.dialect.name == "postgresql":
        for veld in sorted(ZWAAR):
            inhoud = inhoud.op("-", return_type=JSONB)(literal_column(f"'{veld}'"))
    return inhoud


async def compacte_elementen(conn, laag_ids: Iterable[str] | None = None) -> list[dict]:
    """Alle elementen zonder `ZWAAR`, of die van deze lagen. `ZWAAR` is het grootste deel van een element, dus op
    Postgres valt het al in de query weg: elke leesroute over de hele tabel betaalt anders het parsen op de event loop."""
    vraag = select(compacte_inhoud(conn))
    if laag_ids is not None:
        vraag = vraag.where(db.annotatie_v2_elementen.c.laag_id.in_(sorted(set(laag_ids))))
    return [compact_element(v) for v in (await conn.execute(vraag)).scalars().all()]


#: Wat de complete graaf uit het spoor van een element nodig heeft (`samenhang.markeringen`): wie besliste en of er twijfel
#: was. Op Postgres rekent de query het spoor al zo klein; de rest van `ZWAAR` valt weg.
_GRAAF_INHOUD = ("(inhoud - 'trace' - 'geproduceerd_door') || jsonb_build_object('trace', jsonb_build_object("
                 "'beslissing', jsonb_build_object('door', inhoud #> '{trace,beslissing,door}'), "
                 "'twijfel', inhoud #> '{trace,twijfel}'))")


def graaf_element(element: dict) -> dict:
    """Een element zoals de complete graaf het leest: zonder `ZWAAR`, met van het spoor alleen beslissing en twijfel.
    Dezelfde vorm als `_GRAAF_INHOUD` (een ontbrekend veld is `None`)."""
    spoor = element.get("trace") or {}
    beslissing = spoor.get("beslissing") if isinstance(spoor, dict) else None
    return {**compact_element(element), "trace": {
        "beslissing": {"door": beslissing.get("door") if isinstance(beslissing, dict) else None},
        "twijfel": spoor.get("twijfel") if isinstance(spoor, dict) else None}}


async def graaf_elementen(nodes: dict) -> list[dict]:
    """`actuele_elementen` voor de complete graaf (`graaf.py`), die bij elk verzoek de hele tabel leest. Het spoor en de
    meting zijn het grootste deel van een element, en parsen gebeurt op de event loop: op 0,5 vCPU kostte dat bij de hele
    graaf seconden per verzoek. Van het spoor gaat alleen mee wat een markeringsknoop draagt (`graaf_element`)."""
    async with leestransactie() as conn:
        rows = await _graaf_rijen(conn)
    return [_met_veroudering(dict(v), nodes) for v in rows if v["eigenaar_iri"] in nodes and not is_vervangen(v)]


async def _graaf_rijen(conn) -> list[dict]:
    """Alle elementen in de vorm van `graaf_element`: zonder `ZWAAR`, van het spoor alleen beslissing en twijfel. Op
    Postgres rekent de query het al zo klein."""
    if conn.dialect.name == "postgresql":
        inhoud = literal_column(_GRAAF_INHOUD, type_=JSONB)
        return list((await conn.execute(select(inhoud).select_from(db.annotatie_v2_elementen))).scalars().all())
    return [graaf_element(v) for v in (await conn.execute(select(db.annotatie_v2_elementen.c.inhoud))).scalars().all()]


async def actuele_elementen(nodes: dict, *, compact: bool = False, inclusief_vervangen: bool = False) -> list[dict]:
    """De elementen waarvan de eigenaar in `nodes` ligt (een of meer hele bronbomen), met
    `verouderd` bepaald tegen die bronbomen. De complete graaf (`graaf.py`) leest het spoor; wie dat niet doet,
    vraagt `compact`. Een vervangen element is niet actueel en blijft weg, tenzij de lezer het apart wil tonen
    (`inclusief_vervangen`, de inventaris)."""
    async with leestransactie() as conn:
        rows = (await compacte_elementen(conn) if compact else
                (await conn.execute(select(db.annotatie_v2_elementen.c.inhoud))).scalars().all())
    return [_met_veroudering(dict(v), nodes) for v in rows
            if v["eigenaar_iri"] in nodes and (inclusief_vervangen or not is_vervangen(v))]


def _bij_bereik(inhoud: list[dict], nodes: dict, scope: set[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """De elementen van een bereik uit alle elementen: de actuele (met `verouderd` tegen `nodes`), de ruimere
    annotaties die er een anker in hebben, en de vervangen elementen, kort."""
    elements, refs, vervangen = [], [], []
    for row in inhoud:
        eigen = row["eigenaar_iri"] in scope
        if not eigen and not {a["bron_iri"] for a in row["ankers"]} & scope:
            continue
        if is_vervangen(row):
            # Niet actueel, wel terug te vinden: kort, met de weg naar het hele element.
            if eigen:
                vervangen.append({"id": row["id"], "eigenaar_iri": row["eigenaar_iri"], "klasse": row["klasse"],
                                  "tekst": row["tekst"], "vervangen_in": row.get("vervangen_in") or {},
                                  "detail_url": f"/v1/annotatie/elementen/{row['id']}"})
        elif eigen:
            elements.append(_met_veroudering(dict(row), nodes))
        else:
            refs.append({"id": row["id"], "eigenaar_iri": row["eigenaar_iri"],
                         "klasse": row["klasse"], "label": "Onderdeel van een ruimere annotatie",
                         "detail_url": f"/v1/annotatie/elementen/{row['id']}"})
    return elements, refs, vervangen


async def weergave(snapshot: dict) -> dict:
    scope = bereik_van(snapshot)
    nodes = nodes_van(snapshot)
    async with leestransactie() as conn:
        layers = await _lagen(conn)
        rows = (await conn.execute(select(db.annotatie_v2_elementen))).mappings().all()
        elements, refs, vervangen = _bij_bereik([row["inhoud"] for row in rows], nodes, scope)
        lagen = [{**publiek_laag(l), "stand": laag_stand(l["status"], [e for e in elements if e["laag_id"] == l["id"]])}
                 for i, l in layers.items() if i in scope]
        from .annotatie_v2_relaties import bij_weergave
        relaties, impliciet = await bij_weergave(conn, {e["id"] for e in elements}, {l["id"] for l in lagen},
                                                 {r["id"]: dict(r["inhoud"]) for r in rows})
        return {"schema_versie": 2, "doel": snapshot["doel"], "snapshot_id": snapshot["snapshot_id"],
                "relaties": relaties, "impliciet": impliciet,
                "segmenten": [n for n in nodes.values() if n["bron_iri"] in scope and n.get("tekst")],
                "lagen": lagen, "elementen": elements, "verwijzingen": refs, "vervangen": vervangen,
                # Eén status voor de hele bepaling in het paneel (plan-statussen), over haar lagen.
                "stand": weergavestatus.samen(x["stand"] for x in lagen),
                "dekking": await dekking(snapshot, conn),
                # Een lege weergave kan twee dingen zijn: nooit geannoteerd, of verwijderd. Het tweede
                # hoort de jurist te lezen (zoals een verwijderd document in v1).
                "verwijderd": None if lagen else await _verwijderd(conn, scope),
                # Wat van deze bepaling in de prullenbak ligt: terug te zetten, of (bij een nieuwe laag) te vergelijken.
                "prullenbak": await _prullenbak_bij(conn, scope, layers)}


async def markeringen_bij(bereiken: list[tuple[dict, set[str]]]) -> list[dict]:
    """Per bereik (`nodes`, `scope`) de actuele elementen met hun relaties en impliciete partijen, zoals `weergave` ze
    geeft, voor de samenhang van meerdere doelen (`samenhang.samenhangen`). De tabellen worden één keer gelezen, en
    zonder dekking, prullenbak en verwijderd: die leest de samenhang niet. Per doel een hele `weergave` las elke keer
    alle elementen en, in `dekking`, alle bronstanden: ruim twee seconden per doel op acceptatie (dec 2026). De elementen
    komen zonder `ZWAAR`, met van het spoor alleen wat een markeringsknoop draagt (`graaf_element`, review dec 2026)."""
    from .annotatie_v2_relaties import bij_weergave_uit, lees_verband
    async with leestransactie() as conn:
        layers = await _lagen(conn)
        inhoud = await _graaf_rijen(conn)
        verband = await lees_verband(conn)
    alle = {r["id"]: dict(r) for r in inhoud}
    uit = []
    for nodes, scope in bereiken:
        elements, _, _ = _bij_bereik(inhoud, nodes, scope)
        laag_ids = {l["id"] for i, l in layers.items() if i in scope}
        relaties, impliciet = bij_weergave_uit(verband, {e["id"] for e in elements}, laag_ids, alle)
        uit.append({"elementen": elements, "relaties": relaties, "impliciet": impliciet})
    return uit


async def _prullenbak_bij(conn, scope: set[str], layers: dict) -> dict | None:
    from .annotatie_prullenbak import bij_weergave
    return await bij_weergave(conn, scope, layers)


async def details(element_ids: list[str]) -> dict[str, dict]:
    """De details van een reeks elementen in één lezing, met elke bronstand één keer gedecodeerd:
    die bronstand is veruit het zwaarste deel, en de elementen van een bewijs delen hem meestal."""
    gevraagd = list(dict.fromkeys(element_ids))
    async with db.get_engine().connect() as conn:
        e, l = db.annotatie_v2_elementen, db.annotatie_v2_lagen
        rows = (await conn.execute(select(e.c.id.label("element_id"), e.c.inhoud, l).join_from(
            e, l, e.c.laag_id == l.c.id).where(e.c.id.in_(gevraagd)))).mappings().all()
        if len(rows) != len(gevraagd):
            raise HTTPException(404, "Element niet gevonden.")
        s = db.annotatie_v2_snapshots
        bronstanden = {r.id: nodes_van(r.inhoud) for r in (await conn.execute(select(s).where(
            s.c.id.in_({row["inhoud"]["snapshot_id"] for row in rows})))).all()}
    uit = {}
    for row in rows:
        element = row["inhoud"]
        anchor_ids = {a["bron_iri"] for a in element["ankers"]}
        uit[row["element_id"]] = {
            "status": "ok", "element": element, "laag": publiek_laag({key: row[key] for key in l.c.keys()}),
            "snapshot_id": element["snapshot_id"],
            "bronnen": [n for i, n in bronstanden[element["snapshot_id"]].items() if i in anchor_ids],
            "bronverwijzing": {"bron_iri": element["eigenaar_iri"]}}
    return uit


#: Het kortste voorvoegsel waarmee een element te vinden is (`volledig_element_id`): korter raakt al snel meer elementen.
MIN_VOORVOEGSEL = 6


async def volledig_element_id(element_id: str) -> str:
    """Het id zelf, of het enige element waarvan het id met dit voorvoegsel begint (Termijnen e2e, 20 nov 2026: een
    agent noemde elementen met hun eerste 8 tekens, zoals in de logboeken, en kreeg 404). Twee of meer: 409 met de
    kandidaten, nooit een gok. Alleen letters en cijfers, minstens `MIN_VOORVOEGSEL` tekens."""
    e = db.annotatie_v2_elementen
    async with db.get_engine().connect() as conn:
        if (await conn.execute(select(e.c.id).where(e.c.id == element_id))).first() is not None:
            return element_id
        if len(element_id) < MIN_VOORVOEGSEL or not element_id.isalnum():
            raise HTTPException(404, "Element niet gevonden.")
        ids = list((await conn.execute(select(e.c.id).where(e.c.id.startswith(element_id, autoescape=True))
                                       .order_by(e.c.id).limit(11))).scalars())
    if not ids:
        raise HTTPException(404, "Element niet gevonden.")
    if len(ids) > 1:
        raise HTTPException(409, {"fout": "voorvoegsel_niet_uniek", "kandidaten": ids[:10],
                                  "melding": f"Meer elementen beginnen met {element_id}; geef meer tekens."})
    return ids[0]


async def detail(element_id: str) -> dict:
    return (await details([element_id]))[element_id]


async def historische_snapshot(snapshot_id: str) -> dict:
    async with db.get_engine().connect() as conn:
        snapshot = (await conn.execute(select(db.annotatie_v2_snapshots.c.inhoud).where(
            db.annotatie_v2_snapshots.c.id == snapshot_id))).scalar_one_or_none()
        if snapshot is None:
            raise HTTPException(404, "Opgeslagen bronversie niet gevonden.")
        return snapshot


def _grens_wijziging(element: dict, wijziging: dict, nodes: dict) -> dict:
    """Een grensoptie van de keten als nieuw anker. De client kiest alleen de optie; het anker komt
    uit de brontekst zelf, zodat er nooit een fragment ontstaat dat niet letterlijk in de wet staat."""
    if set(wijziging) != {"optie"} or not isinstance(wijziging.get("optie"), int) or isinstance(wijziging.get("optie"), bool):
        raise HTTPException(422, "Een grenskeuze bestaat uit precies één optie-index.")
    kandidaat = (element.get("trace") or {}).get("kandidaat") or {}
    opties = kandidaat.get("spanopties") or []
    iri = (kandidaat.get("span") or {}).get("bron_iri")
    i = wijziging["optie"]
    if not 0 <= i < len(opties) or iri not in nodes:
        raise HTTPException(422, "Onbekende grensoptie voor dit element.")
    optie, node = opties[i], nodes[iri]
    tekst = node.get("tekst", "")[optie["start"]:optie["eind"]]
    if not tekst.strip():
        raise HTTPException(422, "Lege grensoptie.")
    return {"ankers": [{"bron_iri": iri, "start": optie["start"], "eind": optie["eind"], "tekst": tekst,
                        "bron_hash": node["bron_hash"]}], "tekst": tekst}


def _herzien_subtype(oud: dict, wijziging: dict) -> dict:
    """Het subtype hoort bij de klasse (`jas_klassen.JAS_SUBTYPEN`). De jurist kiest het mee (een tijdsaanduiding die
    een parameter of een variabele verbijzondert, H2:107); een subtype dat niet bij de klasse past, is een 422. Wisselt
    de klasse zonder eigen subtype en past het oude niet meer, dan vervalt het: een verbijzondering van een andere
    klasse zegt over de nieuwe niets. De beslissing bewaart het oude in `voor`."""
    klasse = wijziging.get("klasse", oud.get("klasse", "")) or ""
    if "jas_subtype" in wijziging:
        if not subtype_past(klasse, wijziging["jas_subtype"] or ""):
            raise HTTPException(422, {"fout": "subtype_past_niet", "melding":
                                      f"Het subtype ‘{wijziging['jas_subtype']}’ hoort niet bij de klasse {klasse or '(geen)'}; "
                                      f"kies uit: {', '.join(JAS_SUBTYPEN.get(klasse, ())) or 'geen subtype'}."})
        return {"jas_subtype": wijziging["jas_subtype"] or ""}
    if not subtype_past(klasse, oud.get("jas_subtype") or ""):
        return {"jas_subtype": ""}
    return {}


def _herzien_afleidt(oud: dict, wijziging: dict) -> dict:
    """Wat een markering afleidt, hoort alleen bij een Afleidingsregel (`jas_klassen.afleidt_past`). Een uitvoer bij een
    andere klasse is een 422; wisselt de klasse weg van Afleidingsregel, dan vervalt de oude uitvoer (de beslissing
    bewaart haar in `voor`). De tekst wordt zonder witruimte aan de randen bewaard."""
    klasse = wijziging.get("klasse", oud.get("klasse", "")) or ""
    if "afleidt" in wijziging:
        afleidt = (wijziging["afleidt"] or "").strip()
        if not afleidt_past(klasse, afleidt):
            raise HTTPException(422, {"fout": "afleidt_past_niet", "melding":
                                      f"Alleen een Afleidingsregel zegt wat zij afleidt, niet een {klasse or 'markering zonder klasse'}."})
        return {"afleidt": afleidt}
    if not afleidt_past(klasse, oud.get("afleidt") or ""):
        return {"afleidt": ""}
    return {}


def _herzien_toelichting(oud: dict, wijziging: dict) -> dict:
    """Een klassewissel zonder nieuwe toelichting: de oude ging over de vorige klasse ("Een rechtsobject is…" bij een
    Rechtsfeit). Ze wijkt voor een zin die zegt wat er gebeurde; de beslissing bewaart haar in `voor`. Een nieuwe grens
    zet het nieuwe fragment in het citaat van de toelichting."""
    klasse, vorige = wijziging.get("klasse"), oud.get("klasse", "")
    toelichting = oud.get("toelichting", "")
    eigen = wijziging.get("toelichting", toelichting) != toelichting
    if eigen or not toelichting:
        return {}
    if klasse and klasse != vorige:
        was = f"Klasse gewijzigd van {vorige} naar {klasse}" if vorige else f"Klasse {klasse} gekozen"
        return {"toelichting": f"{was} door de jurist; de eerdere toelichting ging niet over deze klasse."}
    # Een nieuwe grens: de toelichting citeert het fragment, en dat moet het fragment zijn dat er nu staat (Termijnen,
    # 19 nov 2026: na een correctie citeerde ze nog "afwijking van het eerste lid is …").
    tekst, vorig_fragment = wijziging.get("tekst"), oud.get("tekst", "")
    if tekst and vorig_fragment and tekst != vorig_fragment and f"\"{vorig_fragment}\"" in toelichting:
        return {"toelichting": toelichting.replace(f"\"{vorig_fragment}\"", f"\"{tekst}\"")}
    return {}


async def _beslis_in(conn, element_id: str, req, verwacht: dict[str, int], snapshot: dict, actor: str,
                     layers: dict, touched: dict) -> dict:
    """Eén beslissing in de transactie van de aanroeper; die raakt daarna de lagen in `touched`, één keer per laag."""
    row = (await conn.execute(select(db.annotatie_v2_elementen).where(
        db.annotatie_v2_elementen.c.id == element_id))).mappings().first()
    if row is None:
        raise HTTPException(404, "Element niet gevonden.")
    old = row["inhoud"]
    nodes = nodes_van(snapshot)
    if not element_actueel(old, nodes):
        raise HTTPException(409, "Verouderd element is alleen-lezen.")
    if is_vervangen(old):
        raise HTTPException(409, "Dit voorstel is vervangen door een nieuwe ronde van Lex en is alleen-lezen.")
    snapshot_id = snapshot["snapshot_id"]
    touched.setdefault(old["eigenaar_iri"], await _laag(conn, layers, old["eigenaar_iri"], snapshot_id, verwacht))
    if slot_van(old, None) == "element" and req.type not in {"heropen", "comment"}:
        raise _heropen_eerst("Heropen het element voordat je het wijzigt.")
    value = dict(old)
    wijziging = req.wijziging
    if req.type in {"edit", "grens"}:
        if req.type == "grens":
            wijziging = _grens_wijziging(old, req.wijziging, nodes)
        elif set(req.wijziging) - {"klasse", "tekst", "toelichting", "ankers", "jas_subtype", "afleidt"}:
            raise HTTPException(422, "Niet-toegestane correctievelden.")
        elif not req.wijziging:
            # Termijnen e2e (20 nov 2026): `klasse` naast `wijziging` in plaats van erin gaf 200, lifecycle edited en
            # geen wijziging. Een bewerking zonder iets te wijzigen is geen oordeel.
            raise HTTPException(422, "Een bewerking zonder wijziging: zet de velden in `wijziging`.")
        wijziging = {**wijziging, **_herzien_toelichting(old, wijziging), **_herzien_subtype(old, wijziging), **_herzien_afleidt(old, wijziging)}
        candidate = Element.model_validate({**old, **wijziging})
        value.update(valideer(candidate, snapshot, set(nodes)))
        owner = value["eigenaar_iri"]
        if owner not in touched:
            touched[owner] = await _laag(conn, layers, owner, snapshot_id, verwacht)
        value.update(laag_id=touched[owner]["id"], lifecycle="edited", gewijzigd_door="mens")
    elif req.type != "comment":
        if req.type == "approve" and not old.get("klasse"):
            raise HTTPException(422, "Kies eerst een klasse: dit voorstel heeft er nog geen.")
        value["lifecycle"] = {"approve": "human_approved", "reject": "rejected", "heropen": "voorgesteld"}[req.type]
    # `voor` legt de oude waarden van een correctie vast; zonder die kant is niet te zien wat de
    # jurist anders zag dan de agent (`annotatie_statistiek`).
    decision = {"type": req.type, "actor": actor, "tijd": db.utcnow().isoformat(),
                "comment": req.comment, "review_reason": req.review_reason, "wijziging": wijziging if req.type == "edit" else req.wijziging,
                **({"voor": {k: old.get(k) for k in wijziging}} if req.type == "edit" else {}),
                **({"voor": {"ankers": old.get("ankers"), "tekst": old.get("tekst")},
                    "nieuw": {"ankers": wijziging["ankers"], "tekst": wijziging["tekst"]}} if req.type == "grens" else {})}
    value["beslissingen"] = [*old.get("beslissingen", []), decision]
    await conn.execute(update(db.annotatie_v2_elementen).where(
        db.annotatie_v2_elementen.c.id == element_id).values(laag_id=value["laag_id"], inhoud=value))
    await _audit(conn, actor, req.type, {**decision, "oude_eigenaar": old["eigenaar_iri"],
                                       "nieuwe_eigenaar": value["eigenaar_iri"]}, element_id, value["laag_id"])
    return value


async def beslis(element_id: str, req: Beslissing, snapshot: dict, actor: str) -> dict:
    if req.snapshot_id != snapshot["snapshot_id"]:
        raise HTTPException(409, "Bronstand gewijzigd.")
    async with schrijftransactie() as conn:
        layers = await _lagen(conn)
        touched: dict = {}
        value = await _beslis_in(conn, element_id, req, req.verwachte_revisies, snapshot, actor, layers, touched)
        await _bewaar_snapshot(conn, snapshot)
        for layer in touched.values():
            await _raak(conn, layer, req.snapshot_id)
        return {"element": compact_element(value), "lagen": [publiek_laag(l) for l in touched.values()]}


async def beslis_laag(laag_id: str, req: Laagbesluiten, snapshot: dict, actor: str) -> dict:
    """Besluiten op één laag in één transactie en één revisie. Weigert er één, dan gebeurt er niets."""
    if req.snapshot_id != snapshot["snapshot_id"]:
        raise HTTPException(409, "Bronstand gewijzigd.")
    async with schrijftransactie() as conn:
        layers = await _lagen(conn)
        layer = next((l for l in layers.values() if l["id"] == laag_id), None)
        if layer is None:
            raise HTTPException(404, "Laag niet gevonden.")
        e = db.annotatie_v2_elementen
        ids = [b.element_id for b in req.besluiten]
        hier = set((await conn.execute(select(e.c.id).where(e.c.laag_id == laag_id, e.c.id.in_(ids)))).scalars().all())
        if vreemd := [i for i in ids if i not in hier]:
            raise HTTPException(422, {"fout": "element_buiten_laag", "element_ids": vreemd,
                                      "melding": f"{len(vreemd)} element(en) horen niet bij deze laag."})
        touched: dict = {}
        uit = []
        for besluit in req.besluiten:
            try:
                value = await _beslis_in(conn, besluit.element_id, besluit, {layer["bron_iri"]: req.verwachte_revisie},
                                         snapshot, actor, layers, touched)
            except HTTPException as exc:
                reden = exc.detail.get("melding") if isinstance(exc.detail, dict) else exc.detail
                if exc.status_code == 409 and isinstance(reden, str):
                    raise HTTPException(409, {"fout": "besluit_geweigerd", "element_id": besluit.element_id,
                                              "melding": f"Er is niets vastgelegd. {reden}"}) from exc
                raise
            uit.append({"id": value["id"], "klasse": value["klasse"], "lifecycle": value["lifecycle"]})
        await _bewaar_snapshot(conn, snapshot)
        await _raak(conn, layer, req.snapshot_id)
        rest = (await conn.execute(select(e.c.inhoud).where(e.c.laag_id == laag_id))).scalars().all()
        return {"laag": publiek_laag(layer), "elementen": uit,
                "open": sum(not x.get("verouderd") and not is_vervangen(x) and x["lifecycle"] not in AFGEHANDELD
                            for x in rest)}


async def revisies(laag_id: str, limit: int = 100) -> list[dict]:
    """De revisiehistorie van één laag, nieuwste eerst: per revisie wie, wanneer en wat."""
    await laag_detail(laag_id)  # 404 voor een onbekende laag
    tabel = db.annotatie_v2_audit
    async with leestransactie() as conn:
        rows = (await conn.execute(select(tabel.c.actor, tabel.c.detail, tabel.c.tijdstip)
                                   .where(tabel.c.laag_id == laag_id, tabel.c.actie == "revisie")
                                   .order_by(tabel.c.id.desc()).limit(limit))).all()
    return [{"revisie": d["revisie"], "actor": actor, "tijdstip": db.aware(t).isoformat(), "acties": d["acties"]}
            for actor, d, t in rows]


async def laag_detail(laag_id: str) -> dict:
    async with db.get_engine().connect() as conn:
        row = (await conn.execute(select(db.annotatie_v2_lagen).where(
            db.annotatie_v2_lagen.c.id == laag_id))).mappings().first()
        if row is None:
            raise HTTPException(404, "Laag niet gevonden.")
        return dict(row)


async def zet_status(laag_id: str, status: str, expected: int, actor: str, snapshot: dict | None = None) -> dict:
    # De knop heet *Annotatie afronden*, de status `geaccordeerd`: `afgerond` is dezelfde handeling (Termijnen e2e, 20 nov
    # 2026: "afgerond" gaf 422 zonder te zeggen wat wel kan).
    status = {"afgerond": "geaccordeerd"}.get(status, status)
    if status not in {"in_review", "geaccordeerd"}:
        raise HTTPException(422, "Onbekende laagstatus: kies `geaccordeerd` (afronden) of `in_review` (heropenen).")
    async with schrijftransactie() as conn:
        layer = next((l for l in (await _lagen(conn)).values() if l["id"] == laag_id), None)
        if layer is None:
            raise HTTPException(404, "Laag niet gevonden.")
        if layer["revisie"] != expected:
            raise HTTPException(412, "Laag is intussen gewijzigd.")
        elements = (await conn.execute(select(db.annotatie_v2_elementen.c.inhoud).where(
            db.annotatie_v2_elementen.c.laag_id == laag_id))).scalars().all()
        if status == "geaccordeerd" and snapshot is not None:
            nodes = nodes_van(snapshot)
            if any(not e.get("verouderd") and not is_vervangen(e) and not element_actueel(e, nodes) for e in elements):
                raise HTTPException(409, "Brontekst gewijzigd; annoteer de actuele bron vóór afronden.")
        if status == "geaccordeerd" and any(not e.get("verouderd") and not is_vervangen(e)
                                            and e["lifecycle"] not in AFGEHANDELD for e in elements):
            raise HTTPException(409, "Beoordeel eerst alle actuele elementen van deze laag.")
        layer["status"] = status
        await _raak(conn, layer, layer["snapshot_id"])
        await _audit(conn, actor, "laag-status", {"laag_id": laag_id, "status": status}, laag_id=laag_id)
        # Afronden hangt niet af van relaties (ADR-011), maar zegt wel hoeveel voorstellen van de keten er nog open staan:
        # na afronden beslist niemand er nog over zonder heropenen.
        r = db.annotatie_v2_relaties
        open_ = sum(x.get("lifecycle") == "voorgesteld" for x in (await conn.execute(
            select(r.c.inhoud).where(r.c.laag_id == laag_id))).scalars().all())
        return {**publiek_laag(layer), "open_relaties": open_}


async def verwijder(element_id: str, expected: int, actor: str) -> dict:
    async with schrijftransactie() as conn:
        row = (await conn.execute(select(db.annotatie_v2_elementen).where(
            db.annotatie_v2_elementen.c.id == element_id))).mappings().first()
        if row is None:
            raise HTTPException(404, "Element niet gevonden.")
        value = row["inhoud"]
        if value["herkomst"] != "mens" or value.get("aangemaakt_door") != actor or heeft_oordeel(value):
            raise HTTPException(409, "Alleen een eigen, nog niet beoordeelde markering kan worden verwijderd.")
        layers = await _lagen(conn)
        layer = await _laag(conn, layers, value["eigenaar_iri"], value["snapshot_id"],
                            {value["eigenaar_iri"]: expected})
        await conn.execute(delete(db.annotatie_v2_elementen).where(db.annotatie_v2_elementen.c.id == element_id))
        await _raak(conn, layer, layer["snapshot_id"])
        await _audit(conn, actor, "element-verwijderd", {"element": value}, element_id, value["laag_id"])
        # Een gewist element neemt zijn relaties mee (ADR-011); een andere dragerlaag krijgt een revisie.
        from .annotatie_v2_relaties import wis_bij
        gewist = await wis_bij(conn, actor, layers, element_ids={element_id})
        return {"verwijderd": element_id, "laag": publiek_laag(layer), "relaties": gewist["relaties"]}


async def verwijder_weergave(snapshot: dict, verwachte_revisies: dict[str, int], actor: str) -> dict:
    """Verwijder de annotatie van de bepaling in beeld: elke laag op het doel en de bronnodes eronder,
    met hun elementen en hun dekking. Elke gebruiker mag dit; het staat in de
    audit (`laag-verwijderd`, append-only – die regels blijven).

    Niet definitief: wat weggaat, gaat eerst naar de prullenbak (`annotatie_prullenbak.bewaar`), en is terug te zetten
    zolang er geen nieuwe laag op dezelfde bronnodes staat. Uit de graaf gaat het wel meteen.

    Wat er níét onder valt: een element van een ruimere laag (een voorouder) dat met één anker in deze
    bepaling valt – dat is een verwijzing, geen eigendom van deze weergave.

    De dekking gaat mee, anders ziet Lex de bepaling bij een volgende beurt als "al geannoteerd" en
    hergebruikt hij niets. Een batchregel van een ruimere bepaling houdt haar bereik buiten deze scope.
    Revisies worden getoetst zoals elders: iemand die intussen iets wijzigde, geeft een 412.
    """
    scope = bereik_van(snapshot)
    async with schrijftransactie() as conn:
        layers = await _lagen(conn)
        doelen = {iri: layer for iri, layer in layers.items() if iri in scope}
        if not doelen:
            raise HTTPException(404, "Er is hier geen annotatie om te verwijderen.")
        verwacht = verwacht_per_bron(verwachte_revisies, layers)
        for iri, layer in doelen.items():
            if verwacht.get(iri) != layer["revisie"]:
                raise HTTPException(412, {"fout": "revisie_conflict", "bron_iri": iri, "revisie": layer["revisie"]})
        ids = [layer["id"] for layer in doelen.values()]
        el_rijen = [dict(r) for r in (await conn.execute(select(db.annotatie_v2_elementen).where(
            db.annotatie_v2_elementen.c.laag_id.in_(ids)))).mappings().all()]
        rows = [(r["id"], r["laag_id"]) for r in el_rijen]
        per_laag: dict[str, list[str]] = {}
        for element_id, laag_id in rows:
            per_laag.setdefault(laag_id, []).append(element_id)
        # Wat hierna weggaat, eerst in de prullenbak: de relaties en impliciete partijen zoals ze vóór `wis_bij` stonden.
        rel_voor = {r["id"]: dict(r) for r in (await conn.execute(select(db.annotatie_v2_relaties))).mappings().all()}
        imp_voor = [dict(r) for r in (await conn.execute(select(db.annotatie_v2_impliciet).where(
            db.annotatie_v2_impliciet.c.laag_id.in_(ids)))).mappings().all()]
        # Relaties met een eindpunt hier of een drager hier, en de impliciete partijen van deze lagen, gaan mee
        # (ADR-011). Een dragerlaag buiten deze weergave krijgt een revisie.
        from .annotatie_v2_relaties import wis_bij
        gewist = await wis_bij(conn, actor, layers, element_ids={e for e, _ in rows}, laag_ids=set(ids))
        sleutels = sorted({f"annotatie:{iri}" for iri in {snapshot["doel"]["bron_iri"], *doelen}})
        from . import annotatie_prullenbak
        bak = await annotatie_prullenbak.bewaar(
            conn, actor, snapshot["doel"]["bron_iri"], doelen, el_rijen,
            [rel_voor[i] for i in gewist["relaties"] if i in rel_voor], imp_voor,
            [dict(r) for r in (await conn.execute(select(db.annotatie_v2_dekking).where(
                db.annotatie_v2_dekking.c.bron_iri.in_(sorted(scope))))).mappings().all()],
            [dict(r) for r in (await conn.execute(select(db.artefact_versies).where(
                db.artefact_versies.c.sleutel.in_(sleutels)))).mappings().all()])
        await conn.execute(delete(db.annotatie_v2_elementen).where(db.annotatie_v2_elementen.c.laag_id.in_(ids)))
        await conn.execute(delete(db.annotatie_v2_lagen).where(db.annotatie_v2_lagen.c.id.in_(ids)))
        for row in (await conn.execute(select(db.annotatie_v2_dekking))).mappings().all():
            inhoud = dict(row["inhoud"])
            if row["bron_iri"] in scope:
                await conn.execute(delete(db.annotatie_v2_dekking).where(db.annotatie_v2_dekking.c.id == row["id"]))
                continue
            bereik = [i for i in inhoud.get("bereik", []) if i not in scope]
            if len(bereik) != len(inhoud.get("bereik", [])):
                inhoud.update(bereik=bereik, voltooid=False, parent_context=False,
                              structureel={k: v for k, v in (inhoud.get("structureel") or {}).items() if k not in scope})
                await conn.execute(update(db.annotatie_v2_dekking).where(
                    db.annotatie_v2_dekking.c.id == row["id"]).values(inhoud=inhoud))
        for iri, layer in sorted(doelen.items()):
            await _audit(conn, actor, "laag-verwijderd", {
                "bron_iri": iri, "laag_id": layer["id"], "revisie": layer["revisie"], "status": layer["status"],
                "weergave": snapshot["doel"]["bron_iri"], "elementen": sorted(per_laag.get(layer["id"], [])),
                "prullenbak_id": bak["id"]}, laag_id=layer["id"])
        # De versies van de annotatie (artefact_versies) gaan mee, naar de prullenbak (zie hierboven).
        from .artefact_versies import wis_sleutel
        for sleutel in sleutels:
            await wis_sleutel(conn, sleutel)
        await conn.execute(update(db.annotatie_v2_state).where(db.annotatie_v2_state.c.id == 1).values(
            revisie=db.annotatie_v2_state.c.revisie + 1))
    from .graaf_projectie_v2 import verwijder_projecties
    graaf = await verwijder_projecties(ids)
    return {"verwijderd": {"lagen": len(ids), "elementen": len(rows), "relaties": len(gewist["relaties"]),
                           "impliciet": len(gewist["impliciet"])}, "graaf": graaf,
            "prullenbak": {"id": bak["id"], "bewaartermijn_dagen": get_settings().annotatie_prullenbak_dagen}}


async def verwijder_impact(snapshot: dict) -> dict:
    """Wat er verloren gaat als je de bepaling in beeld verwijdert, voor de bevestiging: de markeringen (en hoeveel
    beoordeeld), de relaties, en de begrippen en afleidingsregels die ernaar verwijzen. Alleen lezen."""
    scope = bereik_van(snapshot)
    async with leestransactie() as conn:
        layers = await _lagen(conn)
        ids = sorted(l["id"] for iri, l in layers.items() if iri in scope)
        elementen = [dict(v) for v in (await conn.execute(select(db.annotatie_v2_elementen.c.inhoud).where(
            db.annotatie_v2_elementen.c.laag_id.in_(ids)))).scalars().all()] if ids else []
        element_ids = {e["id"] for e in elementen}
        relaties = sum(1 for r in (await conn.execute(select(db.annotatie_v2_relaties.c.inhoud))).scalars().all()
                       if r.get("laag_id") in ids or {r["van"].get("id"), r["naar"].get("id")} & element_ids)
        from . import annotatie_prullenbak
        return {"lagen": len(ids), **annotatie_prullenbak.telling(elementen), "relaties": relaties,
                **await annotatie_prullenbak.verwijzers(conn, element_ids),
                "bewaartermijn_dagen": get_settings().annotatie_prullenbak_dagen}


async def _verwijderd(conn, scope: set[str]) -> dict | None:
    """Is de annotatie in deze scope verwijderd (en sindsdien niet opnieuw gemaakt – dan was er een
    laag)? Dan zegt de werkplek dat, in plaats van een leeg paneel te tonen."""
    rows = (await conn.execute(select(db.annotatie_v2_audit.c.detail, db.annotatie_v2_audit.c.tijdstip,
                                      db.annotatie_v2_audit.c.actor)
                               .where(db.annotatie_v2_audit.c.actie == "laag-verwijderd")
                               .order_by(db.annotatie_v2_audit.c.id.desc()))).all()
    for detail, tijdstip, actor in rows:
        if (detail or {}).get("bron_iri") in scope:
            return {"op": db.aware(tijdstip).isoformat(), "door": actor}
    return None


async def overzicht(actor: str | None, bwb_id: str, limit: int, offset: int) -> list[dict]:
    from collections import Counter
    async with leestransactie() as conn:
        layers = await _lagen(conn)
        # Zonder het zware spoor (`compacte_elementen`), één keer per laag gegroepeerd; de snapshots alleen die van een
        # laag, uit het geheugen waar dat kan (een snapshot-id is een inhoudshash).
        per_laag: dict[str, list[dict]] = {}
        for e in await compacte_elementen(conn):
            per_laag.setdefault(e["laag_id"], []).append(e)
        snapshots = await _snapshots(conn, {l["snapshot_id"] for l in layers.values()})
        results = []
        for layer in sorted(layers.values(), key=lambda l: l["updated"], reverse=True):
            snapshot = snapshots[layer["snapshot_id"]]
            nodes = nodes_van(snapshot)
            node = nodes[layer["bron_iri"]]
            lineage = [nodes[i] for i in keten(nodes, layer["bron_iri"])]
            article = next((n.get("nummer", "") for n in lineage if n["type"] in {"Artikel", "Divisie"}), "")
            lid = next((n.get("nummer", "") for n in lineage if n["type"] == "Lid"), "")
            law = node.get("bwb_id") or snapshot.get("bwb_id") or snapshot["doel"].get("bwb_id", "")
            if bwb_id and law != bwb_id:
                continue
            local = per_laag.get(layer["id"], [])
            if actor and not any(e.get("aangemaakt_door") == actor or
                any(b.get("actor") == actor for b in e.get("beslissingen", [])) for e in local):
                continue
            current = [e for e in local if not e.get("verouderd") and not is_vervangen(e)]
            open_ = sum(e["lifecycle"] not in AFGEHANDELD for e in current)
            results.append({**publiek_laag(layer), "slug": layer["id"], "bwbId": law,
                "artikel": article, "lid": lid, "label": node.get("label", ""), "soort": node["type"],
                "citeertitel": node.get("citeertitel") or snapshot["doel"].get("citeertitel") or law,
                "werkgebied": "", "aantal_elementen": len(current), "te_beoordelen": open_,
                # De weergavestatus (plan-statussen): één status op het scherm, met de reden als er iets te doen is.
                "stand": laag_stand(layer["status"], current),
                "per_klasse": dict(Counter(e["klasse"] for e in current)),
                "per_aandacht": dict(Counter(e.get("aandacht") for e in current if e.get("aandacht"))),
                "laatste_model": "", "laag_sleutel": layer["bron_iri"],
                "verouderd": sum(bool(e.get("verouderd")) for e in local),
                "vervangen": sum(not e.get("verouderd") and is_vervangen(e) for e in local),
                "updated": db.aware(layer["updated"]).isoformat()})
        return results[offset:offset + limit]


async def audit_weergave(view: dict) -> list[dict]:
    ids = {e["id"] for e in view["elementen"]}
    layer_ids = {l["id"] for l in view["lagen"]}
    scope = {s["bron_iri"] for s in view["segmenten"]} | {view["doel"]["bron_iri"]}
    async with db.get_engine().connect() as conn:
        rows = (await conn.execute(select(db.annotatie_v2_audit).order_by(db.annotatie_v2_audit.c.id))).mappings().all()
        return [{**dict(r), "tijdstip": db.aware(r["tijdstip"]).isoformat()} for r in rows
                if r["element_id"] in ids or (r["element_id"] is None and (
                    r["detail"].get("laag_id") in layer_ids or r["detail"].get("bron_iri") in scope))]


async def elementen_van_recente_lagen(limit: int) -> tuple[int, list[dict]]:
    """De elementen van de `limit` laatst gewijzigde lagen, voor de reviewstatistiek."""
    async with leestransactie() as conn:
        laag_ids = (await conn.execute(select(db.annotatie_v2_lagen.c.id)
                                       .order_by(db.annotatie_v2_lagen.c.updated.desc())
                                       .limit(limit))).scalars().all()
        if not laag_ids:
            return 0, []
        rows = (await conn.execute(select(db.annotatie_v2_elementen.c.inhoud).where(
            db.annotatie_v2_elementen.c.laag_id.in_(laag_ids)))).scalars().all()
        return len(laag_ids), list(rows)
