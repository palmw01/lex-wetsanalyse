"""Samenhang van één bepaling: bronstructuur, annotaties en letterlijke verwijzingen als graaf.

Voor de 3D-weergave in de werkplek. De graaf bestaat uit drie soorten relaties, en alleen die:

- **structuur** – de bronboom zelf (`parent_iri`): regeling → … → artikel → leden en onderdelen;
- **verwijzingen** – `bwb:heeftVerwijzing`/`bwb:verwijstNaar` zoals de BWB-import ze uit de tekst
  haalde, één stap uitgaand en inkomend. Een doel buiten het artikel wordt een *randknoop*; de
  werkplek kan die later zelf openen;
- **annotaties** – actuele markeringen van de gedeelde laag en hun JAS-klasse;
- **relaties** – de relaties tussen markeringen die de jurist (of Lex, als voorstel) vastlegde (ADR-011,
  `jas_relatie`), met de impliciete partijen waar ze naar wijzen (knoopsoort `impliciet`). Een eigen groep en
  niet `annotaties`: de werkplek toont ze als eigen laag, standaard alleen bij een keuze. Eindpunten zijn de
  markeringsknopen; een relatie met een eindpunt dat niet in de graaf staat (een markering in een ander
  artikel, of verworpen of verouderd) valt weg en telt in `relaties_weggelaten`. Een afgewezen relatie komt
  er niet in.

Er wordt niets afgeleid: geen juridische afhankelijkheid, geen gewicht, geen positie. De reikwijdte
is het artikel (of de Leidraad-divisie) waartoe het gevraagde doel behoort, ook als een lid werd
gevraagd, zodat een lid zijn broers en de verwijzing ertussen laat zien.

Een **structuurdeel** als doel (hoofdstuk, titeldeel, afdeling, paragraaf) is een overzicht: het deel
met de structuur en de artikelen eronder, zonder leden, onderdelen, markeringen en verwijzingen. Een
overzichtsantwoord ("welke artikelen gaan over invordering?") noemt hoofdstukken; met alle leden en
onderdelen erbij werd zo'n deel een kluwen van honderden knopen. Wie verder wil, opent een artikel.
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Literal, TypedDict

import httpx
from bronmodel.taal import BRON_IRI
from fastapi import HTTPException
from pydantic import BaseModel

from . import annotatie_v2_store as store
from .graaf_client import sparql_select

logger = logging.getLogger(__name__)

MAX_VERWIJZINGEN = 200
_IRI = BRON_IRI
_KAAL_BWB = re.compile(r"BWB[RV]\d+")
# Wat in het overzicht van een structuurdeel staat; leden en onderdelen horen bij het artikel.
_OVERZICHT = {"Hoofdstuk", "Titeldeel", "Afdeling", "Paragraaf", "Artikel", "Divisie"}
_SOORT: dict[str, Soort] = {"Regeling": "regeling", "Artikel": "artikel", "Divisie": "artikel", "Lid": "lid", "Onderdeel": "onderdeel"}
_PREFIXES = "PREFIX bwb: <urn:bwb-ns:>\nPREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"

Soort = Literal["regeling", "deel", "artikel", "lid", "onderdeel", "markering", "klasse", "extern", "impliciet"]
Groep = Literal["structuur", "verwijzingen", "annotaties", "relaties"]


class Knoop(BaseModel):
    id: str
    soort: Soort
    label: str
    tekst: str = ""
    klasse: str = ""
    lifecycle: str = ""
    element_id: str = ""
    bwb_id: str = ""
    artikel: str = ""
    lid: str = ""
    rand: bool = False
    # De vindplaats zoals de importer haar uit de echte boom schreef (`bwb:vindplaats`): "Artikel 9.2,
    # onderdeel d". Leeg bij een oudere import of een knoop buiten de bronboom.
    vindplaats: str = ""
    # Alleen bij een markering: wat de werkplek nodig heeft om op herkomst en review te filteren.
    herkomst: str = ""             # agent | mens
    aandacht: str = ""             # groen | geel, leeg = gewoon voorstel
    subtype: str = ""
    beslist_door: str = ""         # regel | model | specificiteit, leeg zonder spoor
    twijfel: bool = False
    # Alleen bij een impliciete partij (ADR-011): waaruit ze volgt, in de woorden van de jurist.
    toelichting: str = ""


class Relatie(BaseModel):
    bron: str
    doel: str
    soort: Literal["bevat", "verwijst_naar", "markeert", "heeft_klasse", "jas_relatie"]
    groep: Groep
    # Bij een verwijzing het anker uit de bron; bij een `jas_relatie` de leesvorm ("is plichthebbende van").
    anker_tekst: str = ""
    # Alleen bij een `jas_relatie`: het type uit de catalogus (`jas_relaties`), de beoordeling, en of een eindpunt
    # sinds het vastleggen veranderde (`annotatie_v2_relaties.beschrijf`).
    type: str = ""
    leesvorm: str = ""
    lifecycle: str = ""
    veranderd: bool = False
    volgorde: int | None = None


class Samenhang(BaseModel):
    schema_versie: Literal[1] = 1
    doel: dict
    snapshot_id: str
    artikel_iri: str
    knopen: list[Knoop]
    relaties: list[Relatie]
    verwijzingen_beschikbaar: bool
    afgekapt: bool = False
    relaties_weggelaten: int = 0


def citeertitel_van(snapshot: dict) -> str:
    """De citeertitel van de regeling. `bouw_snapshot` zet hem onder `doel`, niet bovenaan."""
    return (snapshot.get("doel") or {}).get("citeertitel") or snapshot.get("citeertitel") or ""


def artikel_van(nodes: dict[str, dict], iri: str) -> str:
    """Het dichtstbijzijnde artikel (of divisie) boven of op `iri`; anders `iri` zelf."""
    for kandidaat in store.keten(nodes, iri):
        if nodes[kandidaat].get("type") in {"Artikel", "Divisie"}:
            return kandidaat
    return iri


def _label(node: dict) -> str:
    """Het label van een bronknoop. De bronboom draagt `bwb:label`, en dat is bij een hoofdstuk of
    afdeling alleen het woord ("Hoofdstuk"), met het nummer apart: zonder dit zeiden inspector en kop
    van de graaf "gaan over Hoofdstuk". Hier en niet in `bronmodel`: daar raakt het label de
    snapshot-identiteit van bestaande lagen."""
    label, nummer = (node.get("label") or "").strip(), (node.get("nummer") or "").strip()
    if nummer and label and node.get("type") in _OVERZICHT - {"Artikel", "Divisie"} and nummer not in label:
        return f"{label} {nummer}"
    return label


class Plaats(TypedDict):
    bwb_id: str
    artikel: str
    lid: str


def plaats(iri: str) -> Plaats:
    """BWB-id, artikel en lid uit een bron-IRI; leeg als de IRI dat niet draagt."""
    m = _IRI.fullmatch(iri)
    if not m:
        return {"bwb_id": "", "artikel": "", "lid": ""}
    rest = iri.split(":")
    waarde = {k: rest[i + 1] for i, k in enumerate(rest[:-1]) if k in {"artikel", "lid"}}
    return {"bwb_id": m.group(1), "artikel": waarde.get("artikel", ""), "lid": waarde.get("lid", "")}


def plaats_in(nodes: dict[str, dict], iri: str) -> Plaats:
    """BWB-id, artikel en lid uit de bronboom: het nummer van het dichtstbijzijnde artikel (of divisie) en
    lid erboven. De IRI liegt bij de Leidraad (`artikel:9:o:d` hangt onder divisie 9.2); de boom niet.
    Zonder de knoop in de boom: `plaats(iri)`."""
    if iri not in nodes:
        return plaats(iri)
    artikel = lid = ""
    for kandidaat in store.keten(nodes, iri):
        node = nodes[kandidaat]
        if not lid and not artikel and node.get("type") == "Lid":
            lid = (node.get("nummer") or "").strip()
        if node.get("type") in {"Artikel", "Divisie"}:
            artikel = (node.get("nummer") or "").strip()
            break
    return {"bwb_id": nodes[iri].get("bwb_id") or plaats(iri)["bwb_id"], "artikel": artikel, "lid": lid}


def _uitgaand(iris: list[str]) -> str:
    waarden = " ".join(f"<{i}>" for i in iris)
    return _PREFIXES + f"""SELECT DISTINCT ?van ?naar ?anker ?label ?stub ?betrouwbaarheid WHERE {{
  VALUES ?van {{ {waarden} }}
  ?van bwb:heeftVerwijzing ?v . ?v bwb:naar ?naar .
  OPTIONAL {{ ?v bwb:ankerTekst ?anker }}
  OPTIONAL {{ ?v bwb:betrouwbaarheid ?betrouwbaarheid }}
  OPTIONAL {{ ?naar rdfs:label ?label }}
  OPTIONAL {{ ?naar bwb:doelLabel ?stub }}
}} LIMIT {MAX_VERWIJZINGEN + 1}"""


def _inkomend(iris: list[str]) -> str:
    waarden = " ".join(f"<{i}>" for i in iris)
    return _PREFIXES + f"""SELECT DISTINCT ?van ?naar ?anker ?label WHERE {{
  VALUES ?naar {{ {waarden} }}
  {{ ?van bwb:verwijstNaar ?naar . }}
  UNION {{ ?v bwb:naar ?naar . ?van bwb:heeftVerwijzing ?v . OPTIONAL {{ ?v bwb:ankerTekst ?anker }} }}
  FILTER(STRSTARTS(STR(?van), "urn:bwb:"))
  OPTIONAL {{ ?van rdfs:label ?label }}
}} LIMIT {MAX_VERWIJZINGEN + 1}"""


async def _verwijzingen(iris: list[str]) -> tuple[list[dict], list[dict]] | None:
    """Uitgaande en inkomende rijen, of None als de graaf de vraag niet kon beantwoorden."""
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            return await sparql_select(client, _uitgaand(iris)), await sparql_select(client, _inkomend(iris))
    except (httpx.HTTPError, ConnectionError, ValueError) as exc:
        logger.warning("verwijzingen voor samenhang niet beschikbaar", extra={"fout": type(exc).__name__})
        return None


def bronknoop(node: dict, rand: bool = False, nodes: dict[str, dict] | None = None) -> Knoop:
    """Een bronknoop uit een knoop van de bronboom (snapshot). Met `nodes` komen artikel en lid uit de
    boom in plaats van uit de IRI."""
    iri = node["bron_iri"]
    return Knoop(id=iri, soort=_SOORT.get(node.get("type", ""), "deel"), label=_label(node) or iri,
                 tekst=node.get("tekst", ""), rand=rand, vindplaats=node.get("vindplaats") or "",
                 **(plaats_in(nodes, iri) if nodes else plaats(iri)))


def markeringen(elementen: list[dict], aanwezig: set[str]) -> tuple[list[Knoop], list[Relatie]]:
    """Actuele markeringen als knopen, met hun klasse en de bronknopen die ze markeren (alleen
    `aanwezig`). Afgewezen en verouderde elementen blijven weg; een terugval zonder klasse krijgt geen
    klasseknoop."""
    knopen: dict[str, Knoop] = {}
    relaties: list[Relatie] = []
    for el in elementen:
        if el.get("lifecycle") == "rejected" or el.get("verouderd"):
            continue
        eid, klasse = f"element:{el['id']}", el["klasse"]
        spoor = el.get("trace") or {}
        knopen[eid] = Knoop(id=eid, soort="markering", label=el["tekst"], tekst=el["tekst"], klasse=klasse,
                            lifecycle=el.get("lifecycle", ""), element_id=el["id"],
                            herkomst=el.get("herkomst") or "", aandacht=el.get("aandacht") or "",
                            subtype=el.get("jas_subtype") or "",
                            beslist_door=(spoor.get("beslissing") or {}).get("door") or "",
                            twijfel=bool(spoor.get("twijfel")), **plaats(el["eigenaar_iri"]))
        for anker in sorted({a["bron_iri"] for a in el["ankers"]} & aanwezig):
            relaties.append(Relatie(bron=eid, doel=anker, soort="markeert", groep="annotaties"))
        if not klasse:
            continue
        knopen.setdefault(f"klasse:{klasse}", Knoop(id=f"klasse:{klasse}", soort="klasse", label=klasse, klasse=klasse))
        relaties.append(Relatie(bron=eid, doel=f"klasse:{klasse}", soort="heeft_klasse", groep="annotaties"))
    return list(knopen.values()), relaties


def impliciet_knoop_id(partij_id: str) -> str:
    return f"impliciet:{partij_id}"


def _eindpunt(ep: dict) -> str:
    if ep["soort"] == "bron":                    # een hele bepaling (M-1-1): haar knoop is de bepaling zelf
        return ep["id"]
    return f"element:{ep['id']}" if ep["soort"] == "element" else impliciet_knoop_id(ep["id"])


def jas_relaties(relaties: list[dict], partijen: list[dict], knopen: dict[str, Knoop]) -> tuple[list[Relatie], int]:
    """De vastgelegde relaties tussen markeringen (ADR-011) als `jas_relatie`, en de impliciete partijen als knopen
    (`knopen` wordt aangevuld). `relaties` zoals `annotatie_v2_relaties.beschrijf` ze geeft. Een relatie met een
    eindpunt buiten `knopen` valt weg en telt mee in het tweede getal; een afgewezen of vervangen relatie valt stil weg. Niets
    afgeleid: alleen wat is vastgelegd."""
    for p in partijen:
        kid = impliciet_knoop_id(p["id"])
        knopen.setdefault(kid, Knoop(id=kid, soort="impliciet", label=p["label"], klasse=p["klasse"],
                                     toelichting=p.get("toelichting", ""), herkomst=p.get("herkomst") or ""))
    uit: list[Relatie] = []
    weggelaten = 0
    for r in relaties:
        if r.get("lifecycle") in ("rejected", "vervangen"):   # niet actueel: historie, geen graaf
            continue
        bron, doel = _eindpunt(r["van"]), _eindpunt(r["naar"])
        if bron not in knopen or doel not in knopen:
            weggelaten += 1
            continue
        uit.append(Relatie(bron=bron, doel=doel, soort="jas_relatie", groep="relaties", anker_tekst=r.get("leesvorm", ""),
                           type=r["type"], leesvorm=r.get("leesvorm", ""), lifecycle=r.get("lifecycle", ""),
                           veranderd=bool(r.get("veranderd")), volgorde=r.get("volgorde")))
    return uit, weggelaten


def _noemt_naam(anker: str) -> bool:
    """Noemt de brontekst een naam ("hoofdstuk 9 van de Algemene douanewet"), of alleen een plek
    ("artikel 2, eerste lid")? Een plek zegt zonder de wet minder dan het label van de importer."""
    return any(c.isupper() for c in anker[1:])


def _doel_label(r: dict, buiten: str) -> str:
    """Het label van een verwijsdoel buiten de knopen: de naam uit de graaf, anders wat de bron zelf
    zegt als dat meer is dan een kaal BWB-id. Het id blijft in de knoop staan."""
    if r.get("label"):
        return r["label"]
    anker, stub = r.get("anker", ""), r.get("stub", "")
    if r.get("betrouwbaarheid") == "laag":
        return f"{anker or stub or buiten.removeprefix('urn:bwb:')} (doel onzeker)"
    if anker and (not stub or _KAAL_BWB.fullmatch(stub) or _noemt_naam(anker)):
        return anker
    return stub or buiten.removeprefix("urn:bwb:")


def verwijzingen(rijen: list[tuple[str, dict]], knopen: dict[str, Knoop]) -> list[Relatie]:
    """Verwijzingsrelaties uit SPARQL-rijen, als `(richting, rij)` met richting "uit" of "in". Een doel
    buiten `knopen` wordt een randknoop (geïmporteerd: artikel of lid; anders `extern`) – `knopen` wordt
    daarvoor aangevuld. Elke verwijzing één keer. Gesorteerd, met namen vooraan: zo krijgt een doel met
    meer verwijzingen altijd hetzelfde label, en het leesbaarste."""
    relaties: list[Relatie] = []
    gezien: set[tuple[str, str]] = set()
    rijen = sorted(rijen, key=lambda rij: (not _noemt_naam(rij[1].get("anker", "")), rij[1].get("anker", "")))
    for richting, r in rijen:
        van, naar = r.get("van", ""), r.get("naar", "")
        buiten = naar if richting == "uit" else van
        if not van or not naar or not _IRI.fullmatch(buiten) or (van, naar) in gezien:
            continue
        gezien.add((van, naar))
        if buiten not in knopen:
            knopen[buiten] = Knoop(id=buiten, soort="extern" if not r.get("label") else
                                   ("lid" if plaats(buiten)["lid"] else "artikel"),
                                   label=_doel_label(r, buiten), rand=True, **plaats(buiten))
        relaties.append(Relatie(bron=van, doel=naar, soort="verwijst_naar", groep="verwijzingen",
                                anker_tekst=r.get("anker", "")))
    return relaties


#: Hoeveel verwijzingsvragen `samenhangen` tegelijk aan de graaf stelt.
GELIJKTIJDIG = 4


class _Plan(TypedDict):
    snapshot: dict
    artikel_iri: str
    scope: set[str]
    deel: bool


def _plan(snapshot: dict) -> _Plan:
    """Waar de samenhang van een doel over gaat: het artikel erboven en wat daarbinnen valt."""
    nodes = store.nodes_van(snapshot)
    artikel_iri = artikel_van(nodes, snapshot["doel"]["bron_iri"])
    scope = store.bereik_van(snapshot, artikel_iri)
    deel = nodes[artikel_iri].get("type") not in {"Artikel", "Divisie"}
    if deel:
        scope = {i for i in scope if nodes[i].get("type") in _OVERZICHT}
    return {"snapshot": snapshot, "artikel_iri": artikel_iri, "scope": scope, "deel": deel}


async def samenhang(snapshot: dict) -> dict:
    uitkomst = (await samenhangen([snapshot]))[0]
    if isinstance(uitkomst, Exception):
        raise uitkomst
    return uitkomst


async def samenhangen(snapshots: list[dict]) -> list[dict | Exception]:
    """De samenhang van meerdere doelen, in hun volgorde: de delen van een overzicht (`/samenhang/meer`).

    De samenhang hangt af van het artikel waartoe een doel behoort, niet van het doel zelf: zes leden van één artikel
    zijn één berekening, met elk hun eigen `doel`. De markeringen komen in één lezing voor alle artikelen
    (`store.markeringen_bij`), de verwijzingen tegelijk (hoogstens `GELIJKTIJDIG`). Een doel dat niet op te bouwen is,
    staat als exceptie op zijn plek; de rest komt gewoon."""
    uit: list[dict | Exception | None] = [None] * len(snapshots)
    plannen: dict[tuple[str, str], _Plan] = {}
    per_plan: dict[tuple[str, str], list[int]] = {}
    for i, snapshot in enumerate(snapshots):
        try:
            plan = _plan(snapshot)
        except (HTTPException, KeyError) as exc:
            uit[i] = exc
            continue
        sleutel = (snapshot["snapshot_id"], plan["artikel_iri"])
        plannen.setdefault(sleutel, plan)
        per_plan.setdefault(sleutel, []).append(i)

    artikelen = [p for p in plannen.values() if not p["deel"]]
    weergaven = await store.markeringen_bij([(store.nodes_van(p["snapshot"]), p["scope"]) for p in artikelen])
    grens = asyncio.Semaphore(GELIJKTIJDIG)

    async def verwijzingen_van(plan: _Plan):
        async with grens:
            return await _verwijzingen(sorted(plan["scope"]))
    # Bij een structuurdeel geen verwijzingen: die hangen aan de leden, en die staan niet in het overzicht.
    # Met `return_exceptions`: een fout bij één artikel hoort bij zijn doelen, niet bij het hele verzoek.
    rijen = await asyncio.gather(*(verwijzingen_van(p) for p in artikelen), return_exceptions=True)
    for r in rijen:
        if isinstance(r, BaseException) and not isinstance(r, Exception):
            raise r                                   # een annulering gaat door
    per_artikel = {id(p): (w, r) for p, w, r in zip(artikelen, weergaven, rijen, strict=True)}

    for sleutel, plan in plannen.items():
        weergave, verwijzing = per_artikel.get(id(plan), ({"elementen": []}, ([], [])))
        gebouwd: dict | Exception
        if isinstance(verwijzing, Exception):
            gebouwd = verwijzing
        else:
            try:
                gebouwd = _bouw(plan, weergave, verwijzing)
            except HTTPException as exc:
                gebouwd = exc
        for i in per_plan[sleutel]:
            uit[i] = gebouwd if isinstance(gebouwd, Exception) else {**gebouwd, "doel": snapshots[i]["doel"]}
    return [u for u in uit if u is not None]


def _bouw(plan: _Plan, weergave: dict, rijen: tuple[list[dict], list[dict]] | None) -> dict:
    """De samenhang van één artikel uit wat al gelezen is: de bronboom, de markeringen en de verwijzingen."""
    snapshot, artikel_iri, scope = plan["snapshot"], plan["artikel_iri"], plan["scope"]
    nodes = store.nodes_van(snapshot)
    knopen: dict[str, Knoop] = {}
    relaties: list[Relatie] = []

    # Structuur: de keten van regeling naar artikel, en alles binnen het artikel.
    keten = store.keten(nodes, artikel_iri)
    for iri in [*reversed(keten), *sorted(scope - {artikel_iri}, key=lambda i: nodes[i].get("volgorde", 0))]:
        knopen[iri] = bronknoop(nodes[iri], nodes=nodes)
        ouder = nodes[iri].get("parent_iri") or ""
        if ouder in knopen:
            relaties.append(Relatie(bron=ouder, doel=iri, soort="bevat", groep="structuur"))
    regeling = next((i for i in keten if nodes[i].get("type") == "Regeling"), keten[-1])
    knopen[regeling] = knopen[regeling].model_copy(update={"label": citeertitel_van(snapshot) or knopen[regeling].label})

    # Annotaties: actuele markeringen en hun klasse.
    m_knopen, m_relaties = markeringen(weergave["elementen"], set(knopen))
    knopen.update({k.id: k for k in m_knopen})
    relaties += m_relaties

    # Relaties tussen de markeringen hierboven, en de impliciete partijen van deze lagen (ADR-011).
    r_relaties, weggelaten = jas_relaties(weergave.get("relaties", []), weergave.get("impliciet", []), knopen)
    relaties += r_relaties

    # Verwijzingen: één stap, uitgaand en inkomend, alleen wat letterlijk in de bron staat.
    afgekapt = False
    if rijen is not None:
        uit, inn = rijen
        afgekapt = len(uit) > MAX_VERWIJZINGEN or len(inn) > MAX_VERWIJZINGEN
        relaties += verwijzingen([("uit", r) for r in uit[:MAX_VERWIJZINGEN]]
                                 + [("in", r) for r in inn[:MAX_VERWIJZINGEN]], knopen)
    return Samenhang(doel=snapshot["doel"], snapshot_id=snapshot["snapshot_id"], artikel_iri=artikel_iri,
                     knopen=list(knopen.values()), relaties=relaties,
                     verwijzingen_beschikbaar=rijen is not None, afgekapt=afgekapt,
                     relaties_weggelaten=weggelaten).model_dump()
