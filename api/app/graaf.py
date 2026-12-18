"""De complete graaf: alle regelingen (of een keuze) met structuur, verwijzingen, markeringen en hun relaties.

Voor de graafweergave in de werkplek, die de hele kennisgraaf moet kunnen tonen – geen grens op het
aantal delen. De vorm is die van `samenhang.py` (`Knoop`/`Relatie`), zodat de werkplek één model
heeft, ongeacht of hij één artikel of alles laadt.

Kosten en cache. Per regeling is de bronboom één SPARQL-query (Awb: ~2.300 knopen) en de
verwijzingen nog één. Beide veranderen alleen bij een herimport, dus ze worden per proces bewaard
onder `(bwb_id, bwb:inhoudHash)`: andere tekst geeft vanzelf een nieuwe sleutel, ook bij dezelfde
toestand (een herimport met een andere parser). Een graaf zonder hash valt terug op de toestand. Markeringen veranderen per beoordeling en komen altijd vers uit Postgres. De `versie` in het
antwoord is de hash van de toestanden.

Dezelfde cache draagt de leesroutes van een werkgebied (`lees_bron`). Die haalden elk elke regeling
opnieuw op en bouwden de snapshot, terwijl één scherm er drie tegelijk aanroept. Schrijfroutes doen dat
bewust niet: wat ze vastleggen toetsen ze tegen de bron van nu (`bron_resolver.resolve_bron`).

Tekst zit bewust niet in de knopen; de werkplek haalt de tekst van een gekozen bepaling op als die nodig is. Ook zonder
tekst is de hele graaf groot (63 regelingen: ~50.000 knopen, ~75.000 relaties, ~35 MB JSON), dus de omgezette wettekst
wordt bewaard (`_wettekst`) en alleen de annotaties komen per verzoek vers.

Gelijktijdige verzoeken. Direct na een (her)import is de cache leeg en kost de eerste graaf tientallen seconden. Kwamen er
dan meer verzoeken tegelijk binnen, dan bouwde elk de hele graaf en zijn JSON (35 MB) opnieuw, en liepen ze tegen de
time-out (504). `graaf_json` voegt daarom gelijktijdige verzoeken voor dezelfde keuze samen: één bouwt, de rest wacht op
dezelfde bytes. Alleen wie vroeg zonder dat er intussen iets is vastgelegd (`db.commits`), haakt aan: wie net een
markering opsloeg, krijgt een eigen, verse bouw. De regelingen zelf worden naast elkaar opgehaald (`GELIJKTIJDIG`), en
het omzetten en serialiseren gebeurt in een thread, zodat de event loop andere verzoeken blijft bedienen.

Warm houden. De cache is per proces, en de api schaalt (tot drie replica's, 0,5 vCPU): elke nieuwe replica, herstart of
import met nieuwe inhoud maakte hem koud, en dan haalde het eerste `/graaf` de 30 s van de werkplek niet (een 504 "af en
toe"). `lus` zet de wettekst daarom bij de start en daarna periodiek klaar (`verwarm`), en `graaf_gebouwd` logt per bouw
hoe lang hij duurde en hoeveel regelingen vers uit de graaf kwamen. Elke replica moet zijn eigen cache vullen (de
markeringen worden getoetst tegen de tekst van de bronboom, en die staat alleen in het geheugen), maar ze doen het om de
beurt: een advisory lock in Postgres (`_verwarmslot`) laat na een import niet drie replica's tegelijk elk 63 regelingen
uit GraphDB halen (24 zware query's naast elkaar, terwijl Lex dezelfde graaf leest). De rondes krijgen een beetje
spreiding, zodat ze ook daarna niet in de pas lopen.

Twee delen. De werkplek haalt de wettekst (`deel=wettekst`) één keer per `versie` en daarna bij elke annotatiewijziging
alleen de annotaties (`deel=annotaties`, een fractie van de grootte): eerst haalde elke beoordeling de hele 35 MB
opnieuw. De wettekst staat per stand al gecomprimeerd in het geheugen (`_WETTEKST`, ~1 MB in plaats van ~50.000 knopen
als dicts) en gaat zo de deur uit, zonder per verzoek opnieuw te serialiseren of te comprimeren. Zonder `deel` komt alles
in één antwoord, zoals voorheen.
"""
from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
import logging
import random
import re
import time
from typing import Any, cast

import httpx
from bronmodel import BronFout
from sqlalchemy import text

from . import annotatie_v2_relaties
from . import annotatie_v2_store as store
from . import db
from .bron_resolver import bwb_van, haal_bronrijen, snapshot_uit
from .graaf_client import sparql_select
from .samenhang import _PREFIXES, Knoop, Relatie, _label, bronknoop, citeertitel_van, jas_relaties, markeringen, verwijzingen

logger = logging.getLogger(__name__)

# Hoeveel regelingtoestanden het proces bewaart: ruim boven het aantal regelingen in de graaf, zodat
# een herimport (nieuwe toestand naast de oude, tot die vervalt) nooit de hele cache verdringt.
MAX_CACHE = 64
_CACHE: dict[tuple[str, str], dict] = {}
# Hoe lang een bronboom geldt als de graaf nog geen inhoudshash draagt (een import van vóór F4): een herimport met
# een andere parser verandert de tekst zonder nieuwe toestand. Met `bwb:inhoudHash` is de sleutel de inhoud zelf
# en vervalt deze grens.
GELDIG_S = 600
_SLOTEN: dict[str, asyncio.Lock] = {}
# De omgezette wettekst van de laatst gevraagde standen (`_wettekst`), gecomprimeerd: een paar, zodat een keuze van
# regelingen de hele graaf niet verdringt.
_WETTEKST: dict[tuple, dict] = {}
MAX_WETTEKST = 3
#: De delen van `/graaf`: alles in één antwoord, alleen de wettekst, of alleen de annotaties.
DELEN = ("alles", "wettekst", "annotaties")
# Hoeveel regelingen `graaf` tegelijk ophaalt (twee SPARQL-query's per regeling); GraphDB blijft zo bereikbaar voor Lex.
GELIJKTIJDIG = 8
# De graaf die nu gebouwd wordt, per keuze van regelingen en stand van de database (`graaf_json`).
_LOPEND: dict[tuple, asyncio.Task] = {}
# Hoeveel regelingen dit proces vers uit de graaf haalde (`_regeling`): het verschil voor en na zegt of een bouw koud was.
_OPGEHAALD = 0


def _toestanden_query(bwbs: list[str]) -> str:
    filter_ = ("VALUES ?bwbId { " + " ".join(f'"{b}"' for b in bwbs) + " }") if bwbs else ""
    return _PREFIXES + f"""SELECT ?bwbId ?toestand ?inhoud ?citeertitel WHERE {{
  {filter_}
  ?regeling a bwb:Regeling ; bwb:bwbId ?bwbId .
  FILTER(STRSTARTS(STR(?regeling), "urn:bwb:BWB"))
  OPTIONAL {{ ?regeling bwb:toestandUrl ?toestand }}
  OPTIONAL {{ ?regeling bwb:inhoudHash ?inhoud }}
  OPTIONAL {{ ?regeling bwb:citeertitel ?citeertitel }}
}} ORDER BY ?bwbId"""


def _verwijzingen_query(bwb: str) -> str:
    """Alle verwijzingen ván deze regeling, uit haar eigen named graph (zonder LIMIT: de graaf is het
    doel, niet één artikel). Het label van het doel komt uit de hele graaf."""
    return _PREFIXES + f"""SELECT ?van ?naar ?anker ?label ?stub ?betrouwbaarheid WHERE {{
  GRAPH <urn:bwb:graph:{bwb}> {{ ?van bwb:heeftVerwijzing ?v . ?v bwb:naar ?naar .
    OPTIONAL {{ ?v bwb:ankerTekst ?anker }} OPTIONAL {{ ?v bwb:betrouwbaarheid ?betrouwbaarheid }} }}
  OPTIONAL {{ ?naar rdfs:label ?label }}
  OPTIONAL {{ ?naar bwb:doelLabel ?stub }}
}} ORDER BY ?van ?naar"""


# De structuur van een regeling (knopen + citeertitel) apart van haar verwijzingen: de plek van een
# bepaling (`plaatsen`) heeft alleen de structuur nodig, en die is per toestand dezelfde.
_STRUCTUUR: dict[tuple[str, str], dict] = {}


def stand_van(rij: dict) -> str:
    """De cachesleutel van een regeling: haar inhoudshash, of anders haar toestand (met een geldigheidsgrens)."""
    return f"inhoud:{rij['inhoud']}" if rij.get("inhoud") else f"toestand:{rij.get('toestand', '')}"


def _bewaard(sleutel: tuple[str, str], cache: dict | None = None) -> dict | None:
    deel = (_STRUCTUUR if cache is None else cache).get(sleutel)
    if deel is None:
        return None
    return deel if sleutel[1].startswith("inhoud:") or time.monotonic() - deel["gehaald"] < GELDIG_S else None


async def _structuur(bwb: str, toestand: str) -> dict:
    """De snapshot, knopen en citeertitel van één regeling, uit de cache of vers (één SPARQL-query)."""
    sleutel = (bwb, toestand)
    if deel := _bewaard(sleutel):
        return deel
    async with _SLOTEN.setdefault(f"structuur:{bwb}", asyncio.Lock()):
        if deel := _bewaard(sleutel):   # een gelijktijdig verzoek haalde hem intussen op
            return deel
        rijen = await haal_bronrijen(bwb)
        # De snapshot bouwen is pure Python over duizenden knopen (Awb: ~2.300): in een thread, anders hield een koude
        # graaf (63 regelingen) de event loop seconden vast en wachtte elk ander scherm mee.
        snapshot, nodes = await asyncio.to_thread(_snapshot_en_nodes, rijen, bwb)
        deel = {"snapshot": snapshot, "nodes": nodes, "rijen": rijen,
                "citeertitel": citeertitel_van(snapshot), "gehaald": time.monotonic()}
        for oud in [k for k in _STRUCTUUR if k[0] == bwb]:
            del _STRUCTUUR[oud]         # een vorige toestand van deze regeling is voorbij
        while len(_STRUCTUUR) >= MAX_CACHE:
            del _STRUCTUUR[next(iter(_STRUCTUUR))]
        _STRUCTUUR[sleutel] = deel
        return deel


#: Hoe lang een leesroute de toestand van een regeling onthoudt. Elk scherm van een werkgebied vraagt per regeling een paar
#: keer de bronboom (inventaris, dekking, herbeoordeling, de laatste ronde); zonder dit kostte elke keer een SPARQL-vraag
#: en een nieuwe verbinding. Een herimport is na hoogstens zoveel seconden zichtbaar; de bronboom zelf blijft per stand
#: bewaard (`_structuur`).
TOESTAND_TTL_S = 20.0
_TOESTAND: dict[str, tuple[float, list[dict]]] = {}


async def _toestand(bwb: str) -> list[dict]:
    """De toestandsrijen van één regeling, kort onthouden (`TOESTAND_TTL_S`). Leeg als de graaf haar niet kent."""
    nu = time.monotonic()
    bewaard = _TOESTAND.get(bwb)
    if bewaard and nu - bewaard[0] < TOESTAND_TTL_S:
        return bewaard[1]
    async with httpx.AsyncClient(timeout=30) as client:
        rijen = [r for r in await sparql_select(client, _toestanden_query([bwb])) if r.get("bwbId") == bwb]
    if rijen:
        if len(_TOESTAND) >= 256:
            _TOESTAND.clear()
        _TOESTAND[bwb] = (nu, rijen)
    return rijen


def _snapshot_en_nodes(rijen: list[dict], bwb: str) -> tuple[dict, dict]:
    snapshot = snapshot_uit(rijen, bwb, {})
    return snapshot, store.nodes_van(snapshot)


async def lees_rijen(bwb: str) -> list[dict]:
    """De bronrijen van een regeling voor een leesroute, uit de cache van deze stand (`_structuur`), om er per doel een
    snapshot uit te bouwen (`bron_resolver.snapshot_uit`): de samenhang van een overzicht (`/samenhang/meer`), die de
    werkplek na elke annotatiewijziging opnieuw vraagt. Gedeeld: niet wijzigen. Een schrijfroute hoort hier niet."""
    if not _BWB.match(bwb):
        raise BronFout("Ongeldig BWB-id")
    rijen = await _toestand(bwb)
    if not rijen:
        raise BronFout("Regeling niet gevonden in de brongraaf")
    return (await _structuur(bwb, stand_van(rijen[0])))["rijen"]


async def lees_bron(doel: dict) -> dict:
    """De bronboom van een regeling voor een leesroute, uit de cache van deze toestand (één lichte query).

    Een `Resolver` zoals `bron_resolver.resolve_bron`, met één verschil: de snapshot gaat over de hele
    regeling, dus `doel` is de wortel en `segmenten` de hele tekst. Leesroutes gebruiken alleen de `nodes` en
    de citeertitel, en die zijn gedeeld: niet wijzigen. Een schrijfroute hoort hier niet."""
    bwb = bwb_van(doel)
    if not _BWB.match(bwb):
        raise BronFout("Ongeldig BWB-id")
    rijen = await _toestand(bwb)
    if not rijen:
        raise BronFout("Regeling niet gevonden in de brongraaf")
    deel = await _structuur(bwb, stand_van(rijen[0]))
    if (iri := doel.get("bron_iri")) and iri not in deel["nodes"]:
        raise BronFout("De gevraagde bronnode bestaat niet")
    return deel["snapshot"]


async def _regeling(client: httpx.AsyncClient, bwb: str, toestand: str) -> dict:
    """Structuur en uitgaande verwijzingen van één regeling, uit de cache of vers."""
    global _OPGEHAALD
    sleutel = (bwb, toestand)
    if deel := _bewaard(sleutel, _CACHE):
        return deel
    async with _SLOTEN.setdefault(bwb, asyncio.Lock()):
        if deel := _bewaard(sleutel, _CACHE):   # een gelijktijdig verzoek haalde hem intussen op
            return deel
        structuur = await _structuur(bwb, toestand)
        rijen = await sparql_select(client, _verwijzingen_query(bwb))
        _OPGEHAALD += 1
        # Een eigen stempel: `_wettekst` herkent hieraan een vers opgehaald deel, ook als de bronboom bleef.
        deel = {**structuur, "verwijzingen": rijen, "gehaald": time.monotonic()}
        for oud in [k for k in _CACHE if k[0] == bwb]:
            del _CACHE[oud]             # een vorige toestand van deze regeling is voorbij
        while len(_CACHE) >= MAX_CACHE:
            del _CACHE[next(iter(_CACHE))]
        _CACHE[sleutel] = deel
        return deel


_BWB = re.compile(r"^BWB[RV]\d+$")


def _wettekst(delen: list[tuple[dict, dict]]) -> dict:
    """De wettekst van de graaf – bronknopen, `bevat`, verwijzingen en randknopen – als gecomprimeerde JSON (`gz`, de vorm
    van `deel=wettekst`), met de ids en nodes van de bronknopen voor de annotaties. Draait in een thread (`graaf`).

    Die verandert alleen als een regeling opnieuw wordt opgehaald, maar het omzetten van ~50.000 knopen kostte per
    verzoek seconden. De sleutel is de identiteit van de opgehaalde delen (`gehaald`): een nieuwe toestand, andere
    inhoud of een verlopen boom geeft vanzelf een nieuwe. Markeringen horen er niet in: die komen per verzoek vers.

    Bewaard wordt alleen de gecomprimeerde JSON (~1 MB voor de hele graaf): als dicts kostte één stand een veelvoud van
    de 35 MB JSON aan geheugen, en de api heeft er 1 GiB per replica. `nodes` verwijst naar de bronbomen in `_CACHE`."""
    sleutel = tuple((r["bwbId"], deel["gehaald"]) for r, deel in delen)
    if (bewaard := _WETTEKST.pop(sleutel, None)) is not None:
        _WETTEKST[sleutel] = bewaard    # weer achteraan: het laatst gebruikt
        return bewaard
    knopen: dict[str, Knoop] = {}
    bevat: list[Relatie] = []
    alle_nodes: dict[str, dict] = {}
    for r, deel in delen:
        nodes = deel["nodes"]
        alle_nodes.update(nodes)
        for node in sorted(nodes.values(), key=lambda n: n.get("volgorde", 0)):
            knoop = bronknoop(node, nodes=nodes).model_copy(update={"tekst": ""})
            if node.get("type") == "Regeling":
                knoop = knoop.model_copy(update={"label": r.get("citeertitel") or deel["citeertitel"] or knoop.label})
            knopen[node["bron_iri"]] = knoop
            if node.get("parent_iri") in nodes:
                bevat.append(Relatie(bron=node["parent_iri"], doel=node["bron_iri"], soort="bevat", groep="structuur"))
    # Een verwijsdoel buiten de geladen regelingen wordt een randknoop; `verwijzingen` vult daarvoor een kopie aan.
    met_rand = dict(knopen)
    verwijs = verwijzingen([("uit", rij) for _, deel in delen for rij in deel["verwijzingen"]], met_rand)
    versie = store.digest(sorted((r["bwbId"], stand_van(r)) for r, _ in delen))
    regelingen = [{"bwb_id": r["bwbId"], "citeertitel": r.get("citeertitel") or deel["citeertitel"],
                   "toestand": r.get("toestand", "")} for r, deel in delen]
    lichaam = {"schema_versie": 1, "versie": versie, "regelingen": regelingen,
               # Eerst de bronknopen, dan de randknopen: dezelfde volgorde als het antwoord met alles.
               "knopen": [k.model_dump() for k in met_rand.values()],
               "relaties": [rel.model_dump() for rel in bevat] + [rel.model_dump() for rel in verwijs]}
    while len(_WETTEKST) >= MAX_WETTEKST:
        del _WETTEKST[next(iter(_WETTEKST))]   # de langst niet gebruikte stand
    _WETTEKST[sleutel] = bewaard = {"ids": frozenset(knopen), "nodes": alle_nodes, "versie": versie,
                                    "gz": gzip.compress(_json(lichaam), compresslevel=6)}
    return bewaard


async def _omgezet(delen: list[tuple[dict, dict]]) -> dict:
    # Eén omzetting tegelijk: twee gelijktijdige verzoeken op een koude cache zetten anders allebei ~50.000 knopen om.
    async with _SLOTEN.setdefault("omzetten", asyncio.Lock()):
        return await asyncio.to_thread(_wettekst, delen)


async def _delen(bwbs: list[str]) -> list[tuple[dict, dict]]:
    """Per regeling (leeg = alle) haar toestandsrij en haar deel uit `_regeling`, in de volgorde van de toestanden."""
    async with httpx.AsyncClient(timeout=60) as client:
        toestanden = [r for r in await sparql_select(client, _toestanden_query(bwbs)) if r.get("bwbId")]
        rem = asyncio.Semaphore(GELIJKTIJDIG)

        async def deel(r: dict) -> tuple[dict, dict]:
            async with rem:
                return r, await _regeling(client, r["bwbId"], stand_van(r))
        return list(await asyncio.gather(*(deel(r) for r in toestanden)))   # gather houdt de volgorde


async def _annotaties(wettekst: dict) -> dict:
    """De markeringen, hun klassen en de relaties tussen markeringen bij deze wettekst (`deel=annotaties`): vers uit
    Postgres, klein naast de wettekst."""
    ids: frozenset[str] = wettekst["ids"]
    # De bronknopen alleen als sleutels: `jas_relaties` toetst erop en vult de impliciete partijen aan.
    knopen: dict[str, Knoop | None] = dict.fromkeys(ids)
    # Alleen wat een markeringsknoop draagt (`store.graaf_elementen`): het hele spoor parsen kostte per verzoek seconden.
    m_knopen, m_relaties = markeringen(await store.graaf_elementen(wettekst["nodes"]), set(ids))
    knopen.update({k.id: k for k in m_knopen})
    # Relaties tussen markeringen (ADR-011), in één lezing. Een impliciete partij staat erin als haar laag bij een
    # regeling in beeld hoort; een relatie met een eindpunt buiten de graaf valt weg en telt.
    alle, partijen = await annotatie_v2_relaties.alle_relaties()
    # None is hier een plaatshouder voor een wettekstknoop: `jas_relaties` kijkt alleen of de sleutel er is.
    r_relaties, weggelaten = jas_relaties(alle, [p for p in partijen if p["bron_iri"] in wettekst["nodes"]],
                                          cast(dict[str, Knoop], knopen))
    return {"schema_versie": 1, "versie": wettekst["versie"],
            "knopen": [k.model_dump() for i, k in knopen.items() if i not in ids and k is not None],
            "relaties": [rel.model_dump() for rel in m_relaties + r_relaties],
            "relaties_weggelaten": weggelaten}


def _keuze(bwbs: list[str] | None) -> list[str]:
    """Een BWB-id gaat letterlijk een SPARQL-query in: alleen de vorm `BWBR…`/`BWBV…` wordt aangenomen."""
    if any(not _BWB.match(b) for b in bwbs or []):
        raise ValueError("Ongeldig BWB-id.")
    return sorted(set(bwbs or []))


async def wettekst_gz(bwbs: list[str] | None = None) -> bytes:
    """De wettekst van de gekozen regelingen (leeg = alle) als gecomprimeerde JSON, zoals hij bewaard is (`deel=wettekst`)."""
    return (await _omgezet(await _delen(_keuze(bwbs))))["gz"]


async def graaf(bwbs: list[str] | None = None, deel: str = "alles") -> dict:
    """De graaf van de gekozen regelingen (leeg = alle) als `{versie, regelingen, knopen, relaties}`, of één deel ervan:
    `wettekst` (zonder annotaties) of `annotaties` (`{versie, knopen, relaties, relaties_weggelaten}`)."""
    if deel not in DELEN:
        raise ValueError(f"Onbekend deel: {deel[:40]}")
    wettekst = await _omgezet(await _delen(_keuze(bwbs)))
    if deel == "annotaties":
        return await _annotaties(wettekst)
    # In een thread: de wettekst van de hele graaf is ±35 MB JSON, en die parsen hield de event loop anders seconden bezet.
    basis = await asyncio.to_thread(_lees_gz, wettekst["gz"])
    if deel == "wettekst":
        return basis
    annotaties = await _annotaties(wettekst)
    return {**basis, "knopen": basis["knopen"] + annotaties["knopen"],
            "relaties": basis["relaties"] + annotaties["relaties"],
            "relaties_weggelaten": annotaties["relaties_weggelaten"]}


async def graaf_json(bwbs: list[str] | None = None, deel: str = "alles") -> bytes:
    """`graaf` als JSON-bytes, met gelijktijdige verzoeken voor dezelfde keuze samengevoegd (zie de moduledocstring).

    De bouw loopt als eigen taak: haakt het verzoek dat hem startte af, dan krijgen de anderen hem toch. Een fout gaat
    naar iedereen die wachtte; het volgende verzoek probeert het opnieuw."""
    if deel not in DELEN:
        raise ValueError(f"Onbekend deel: {deel[:40]}")
    keuze = tuple(_keuze(bwbs))
    sleutel = (keuze, deel, db.commits())
    taak = _LOPEND.get(sleutel)
    if taak is None:
        taak = asyncio.create_task(_bouw_json(list(keuze), deel))
        _LOPEND[sleutel] = taak
        taak.add_done_callback(lambda t: _klaar(sleutel, t))
    return await asyncio.shield(taak)


def _klaar(sleutel: tuple, taak: asyncio.Task) -> None:
    if _LOPEND.get(sleutel) is taak:
        del _LOPEND[sleutel]
    # Haakte iedereen af, dan haalt niemand de fout op; log hem zelf in plaats van asyncio's ongestructureerde melding.
    if not taak.cancelled() and (fout := taak.exception()) is not None:
        logger.warning("graaf_bouw_mislukt", extra={"fout": type(fout).__name__})


def _lees_gz(gz: bytes) -> dict:
    """De bewaarde, gecomprimeerde wettekst als dict; zwaar, dus buiten de event loop (`asyncio.to_thread`)."""
    return json.loads(gzip.decompress(gz))


def _json(graaf_: dict) -> bytes:
    # Dezelfde vorm als `JSONResponse.render`.
    return json.dumps(graaf_, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


async def _bouw_json(bwbs: list[str], deel: str = "alles") -> bytes:
    # Eén keer voor iedereen die wacht, in een thread: 35 MB serialiseren hield de event loop anders seconden bezet.
    start, voor = time.monotonic(), _OPGEHAALD
    uit = await asyncio.to_thread(_json, await graaf(bwbs, deel))
    # Meetpunt voor Grafana: hoe lang de bouw duurde en of hij regelingen uit de graaf moest halen (een koude cache).
    logger.info("graaf_gebouwd", extra={"duur_ms": round((time.monotonic() - start) * 1000), "bytes": len(uit),
                                        "regelingen": len(bwbs) or None, "opgehaald": _OPGEHAALD - voor,
                                        # Uit de vaste tuple, niet de invoer zelf (CodeQL: log injection).
                                        "deel": next((d for d in DELEN if d == deel), "onbekend")})
    return uit


async def verwarm() -> int:
    """Zet de wettekst van de hele graaf klaar zonder een verzoek: de bronbomen, de verwijzingen en hun omzetting
    (`_wettekst`). Een koude cache kost tientallen seconden, en de werkplek wacht op `/graaf` hoogstens 30 s tot de
    headers (de BFF, daarna een 504). Een nieuwe replica, een herstart en een import met nieuwe inhoud maken de cache koud;
    `lus` houdt hem daarom warm. Geeft het aantal regelingen dat vers uit de graaf kwam."""
    voor = _OPGEHAALD
    await _omgezet(await _delen([]))
    return _OPGEHAALD - voor


#: De sleutel van het advisory lock waarmee de replica's om de beurt verwarmen.
_VERWARMSLOT = "wetsanalyse-graaf-verwarmen"
#: Hoe ver een ronde van het interval mag afwijken, zodat de replica's niet in de pas lopen.
SPREIDING = 0.1


@contextlib.asynccontextmanager
async def _verwarmslot():
    """Om de beurt verwarmen, over de replica's heen: een sessie-advisory lock in Postgres, op een eigen verbinding zolang
    de ronde duurt. Een warme ronde is één lichte query, dus het slot is meestal meteen weer vrij; alleen na een import
    wacht een replica tot de vorige klaar is met ophalen. Zonder Postgres (SQLite in de tests) is er geen slot."""
    async with db.get_engine().connect() as conn:
        if conn.dialect.name != "postgresql":
            yield
            return
        await conn.execute(text("SELECT pg_advisory_lock(hashtext(:k))"), {"k": _VERWARMSLOT})
        await conn.commit()
        try:
            yield
        finally:
            await conn.execute(text("SELECT pg_advisory_unlock(hashtext(:k))"), {"k": _VERWARMSLOT})
            await conn.commit()


async def lus(interval_s: float) -> None:
    """Houdt de wettekst van de hele graaf warm: direct bij de start en daarna elke `interval_s`. Warm kost een ronde één
    lichte SPARQL-query; alleen wat een import veranderde, wordt opnieuw opgehaald. Een fout (de graaf is weg) wacht op de
    volgende ronde: de graafwacht vult hem dan weer."""
    while True:
        start = time.monotonic()
        try:
            async with _verwarmslot():
                opgehaald = await verwarm()
            if opgehaald:
                logger.info("graaf_verwarmd", extra={"opgehaald": opgehaald,
                                                     "duur_ms": round((time.monotonic() - start) * 1000)})
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 – een warme cache is een gemak, nooit een reden om te stoppen
            logger.warning("graaf_verwarmen_mislukt", extra={"fout": type(exc).__name__})
        # Geen cryptografie: alleen spreiding over de replica's.
        await asyncio.sleep(interval_s * random.uniform(1 - SPREIDING, 1 + SPREIDING))  # noqa: S311  # NOSONAR


_IRI_BWB = re.compile(r"^urn:bwb:(BWB[RV]\d+)(?::.*)?$")
MAX_PLAATSEN = 500


async def plaatsen(iris: list[str]) -> list[dict]:
    """De plek van elke bepaling in haar regeling, voor het groeperen in de werkplek (spoor H): per IRI de
    regeling en het pad eronder – hoofdstuk, afdeling, paragraaf of divisie, artikel, lid, onderdeel – met
    het label zoals de graaf het toont (`_label`, met het nummer) en de documentvolgorde.

    Alleen de structuur, letterlijk uit de bronboom; niets afgeleid. Een IRI die de graaf niet (meer) kent,
    krijgt `pad: []` en `volgorde: None`: de werkplek valt dan terug op wat de IRI zelf zegt. Een IRI gaat
    niet letterlijk een query in; alleen het BWB-id, en dat wordt strikt gelezen."""
    if len(iris) > MAX_PLAATSEN:
        raise ValueError(f"Hoogstens {MAX_PLAATSEN} bepalingen per verzoek.")
    per_bwb: dict[str, list[str]] = {}
    for iri in iris:
        m = _IRI_BWB.match(iri)
        if not m:
            raise ValueError(f"Geen bron-IRI: {iri[:80]}")
        per_bwb.setdefault(m.group(1), []).append(iri)
    async with httpx.AsyncClient(timeout=60) as client:
        toestanden = {r["bwbId"]: r for r in await sparql_select(client, _toestanden_query(sorted(per_bwb))) if r.get("bwbId")}
    uit: dict[str, dict] = {}
    for bwb, lijst in per_bwb.items():
        r = toestanden.get(bwb)
        deel: dict[str, Any] = await _structuur(bwb, stand_van(r)) if r else {"nodes": {}, "citeertitel": ""}
        nodes = deel["nodes"]
        regeling = {"bwb_id": bwb, "citeertitel": (r or {}).get("citeertitel") or deel["citeertitel"]}
        for iri in lijst:
            pad, node, gezien = [], nodes.get(iri), set()
            while node and node.get("type") != "Regeling" and node["bron_iri"] not in gezien:
                gezien.add(node["bron_iri"])
                pad.append({"iri": node["bron_iri"], "type": node.get("type", ""),
                            "nummer": node.get("nummer", ""), "label": _label(node)})
                node = nodes.get(node.get("parent_iri", ""))
            uit[iri] = {"bron_iri": iri, "regeling": regeling, "pad": pad[::-1],
                        "volgorde": nodes[iri].get("volgorde") if iri in nodes else None}
    return [uit[i] for i in dict.fromkeys(iris)]


def leeg_cache() -> None:
    """Voor tests en na een bewuste herimport."""
    _CACHE.clear()
    _STRUCTUUR.clear()
    _TOESTAND.clear()
    _WETTEKST.clear()
    _SLOTEN.clear()     # een slot hoort bij de event loop waarin hij werd gebruikt

