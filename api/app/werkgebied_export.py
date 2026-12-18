"""Het hele werkgebied als één rapport: een overdrachtsdossier voor wie niet in Lex werkt.

`verzamel` leest de stand van nu met dezelfde functies als de schermen, en de bouwfuncties maken daar het gestructureerde
rapport van (`werkgebied_rapport`, ADR-009). Dat wordt (stijl, tekst) – los van reportlab, zodat de inhoud testbaar is – en
`pdf_opmaak` maakt er het bestand van.

Brongetrouw:
- Een citaat komt uit de bronboom of uit het opgeslagen anker, nooit uit afgeleide tekst, en elke bepaling draagt haar
  vindplaats en jci. Staat een ankerfragment niet meer op zijn offsets, dan staat dat bij het citaat, met toen en nu.
- Wat niet beoordeeld is, draagt dat label. Voorstellen staan in eigen delen.
- Niets verdwijnt stil: wat niet te lezen was, staat op het voorblad én op zijn plek. Is geen enkele regeling te lezen,
  dan is er geen dossier te maken (503).
"""
from __future__ import annotations

import logging
import re
import unicodedata
from collections import Counter
from typing import Awaitable, Callable

from bronmodel.antwoord import Vindplaats
from bronmodel.vindplaats import bepaling_label, kaal_label, knoop_id_van, plek_label
from bronmodel.vindplaats import vindplaats as bron_vindplaats
from fastapi import HTTPException

from . import (annotatie_v2_relaties, regelskelet, diagram, annotatie_v2_store, begrip_relatie_store, jas_relaties, begrip_store, begrippen_run_store, bronselectie, db, markdown_opmaak,
               documenten_store, jas_startactiviteiten as startactiviteiten, open_punt_store, pdf_opmaak, regel_store, scenario_controle, scenario_store, werkgebied_store)
from .annotatie_export import herkomst_regels
from .annotatie_v2_contracts import BEOORDEELD
from .begrip_store import validatie_tekst
from .bestandsnaam import met_tijd
from .config import get_settings
from .jas_klassen import jas_sorteersleutel
from .werkgebied_inventaris import Resolver, bwb_van, inventaris_met_bronbomen
from .werkgebied_rapport import (DOSSIERVELDEN, Afbakening, Afwijking, Artikel, Begrip, Begrippen, Bepaling, Bronvoorstel, Deelvraag,
                                 DeelvraagBron, Deelvragen, Document, Dossier, DossierVeld, Fragment, Besluit, Handeling, Herkomst, Kerncijfers, KlasseTelling, Markering,
                                 Markeringsrelatie, Regelskelet, RelatieEind, SkeletOperator, SkeletParameter, Skeletdeel,
                                 Onbereikbaar, OpenGroep, OpenPunt, OpenPuntLezing, OpenPuntOnderbouwing, OpenPuntToets, OpenRelatie, Passage, Rapport, Regel, Regeling, RegelingInfo, Span, Structuurdeel, Verwijzing, Relatie, Selectie, Signaal,
                                 DocumentCitaat, GedeeldDocument, Scenario, ScenarioBetrekking, SetAfwijking, Startactiviteiten, ScenarioGevolg, ScenarioStap, Stand, Telling, Toets, ToetsAspect, UitgeslotenBron, Verantwoording, Voorbeeld, Voorblad, Wettekst, Zoekdekking, Zoekregeling,
                                 Afleidingsregel, Oplevering, RegelDrager, RegelVoorbeeld, Interpretatiebron, Validatie,
                                 BESLUITEN, datum, datum_tijd, inhoud_hash, kort, meervoud, oplevering_regels, rapport_regels)

log = logging.getLogger(__name__)


GraafLezer = Callable[[list[str], list[str], list[str]], Awaitable[dict]]


async def _geen_graaf(_bwbs: list[str], _iris: list[str], _bronnen: list[str]) -> dict:
    return {"volledig": True, "regelingen": {}, "structuur": {}, "verwijzingen": [], "verwijzingen_volledig": True}


def bron_iris(wg: dict, bomen: dict) -> list[str]:
    """Elke bronnode in het dossier: daaruit vertrekken de verwijzingen die het rapport toont."""
    uit: set[str] = set()
    for sel in wg["bronnen"]:
        boom = bomen.get(bwb_van(sel))
        if boom:
            uit |= annotatie_v2_store.bereik_van(boom, sel["bron_iri"]) if sel["bereik"] == "onderliggend" else {sel["bron_iri"]}
    return sorted(uit)


def structuur_iris(wg: dict, bomen: dict) -> list[str]:
    """De voorouders van elke geselecteerde bronnode tot de regeling: daarvan wil het rapport titel en inwerkingtreding."""
    uit: set[str] = set()
    for sel in wg["bronnen"]:
        boom = bomen.get(bwb_van(sel))
        if not boom:
            continue
        nodes = annotatie_v2_store.nodes_van(boom)
        scope = annotatie_v2_store.bereik_van(boom, sel["bron_iri"]) if sel["bereik"] == "onderliggend" else {sel["bron_iri"]}
        for iri in scope:
            gezien: set[str] = set()
            while iri in nodes and iri not in gezien:
                gezien.add(iri)
                if nodes[iri].get("parent_iri") and nodes[iri]["type"] not in ("Lid", "Onderdeel"):     # de wortel is de regeling
                    uit.add(iri)
                iri = nodes[iri].get("parent_iri") or ""
    return sorted(uit)


async def verzamel(werkgebied_id: str, actor: str, resolve: Resolver,
                   toestanden: Callable[[dict], Awaitable[dict]], graaf: GraafLezer = _geen_graaf,
                   inhoud: str = "alles") -> dict:
    """De stand van nu, uit dezelfde leesfuncties als de schermen, en wat de graaf over regeling en opbouw weet.
    `inhoud`: `beoordeeld` laat in de analyse de voorstellen van Lex weg (de route kiest dat standaard)."""
    wg = await werkgebied_store.haal(werkgebied_id)
    inventaris, bomen = await inventaris_met_bronbomen(wg["bronnen"], resolve, volledige_elementen=True)
    if wg["bronnen"] and not bomen:
        raise HTTPException(503, "De brongraaf is tijdelijk niet beschikbaar; zonder wettekst is er geen dossier te maken.")
    tst = await toestanden(wg)
    element_ids = {e["id"] for e in [*inventaris["elementen"], *inventaris["afgewezen"]]}
    return {"werkgebied": wg, "inventaris": inventaris, "bomen": bomen,
            "markeringsrelaties": await annotatie_v2_relaties.bij_elementen(element_ids) if element_ids else [],
            "graaf": await graaf([r["bwb_id"] for r in tst["regelingen"]], structuur_iris(wg, bomen), bron_iris(wg, bomen)),
            "overzicht": await bronselectie.overzicht(werkgebied_id),
            "toestanden": tst,
            "begrippen": (await begrip_store.export(werkgebied_id, actor))["begrippen"],
            "relaties": await begrip_relatie_store.lijst(werkgebied_id),
            "groepen": await begrippen_run_store.groepen(werkgebied_id),
            "audit": await werkgebied_store.audit(werkgebied_id, None),
            "open_punten": await open_punt_store.lijst(werkgebied_id),
            "regels": await regel_store.lijst(werkgebied_id),
            "scenarios": await scenario_store.lijst(werkgebied_id),
            "controle": await scenario_controle.controle(werkgebied_id),
            # De paragraaf Toets in de verantwoording (G5); None als de toets niet lukte, dan zegt de bijlage dat.
            "toets": await _toets(werkgebied_id, resolve),
            # De bijlage Eigen documenten (ADR-019, 5e): alleen als de proefvlag aanstaat.
            "eigen_documenten": await documenten_store.rapport_documenten(werkgebied_id) if get_settings().documenten else None,
            "export": {"actor": actor, "op": db.utcnow().isoformat(), "inhoud": inhoud}}


async def _toets(werkgebied_id: str, resolve: Resolver) -> dict | None:
    from . import werkgebied_toets
    try:
        return await werkgebied_toets.toets(werkgebied_id, resolve)
    except Exception:  # noqa: BLE001 – het dossier gaat door; de verantwoording zegt dat de toets ontbreekt
        log.warning("werkgebiedrapport: de toets lukte niet", exc_info=True)
        return None


def bestandsnaam(data: dict, extensie: str = "pdf") -> str:
    """Met het moment van de stand in het dossier, dus elke download is een eigen bestand."""
    naam = unicodedata.normalize("NFKD", data["werkgebied"]["naam"]).encode("ascii", "ignore").decode()
    naam = re.sub(r"[^a-z0-9]+", "-", naam.lower()).strip("-")[:80].rstrip("-")
    return met_tijd(f"werkgebied-{naam or data['werkgebied']['id']}", extensie, data["export"]["op"])


def _nodes(data: dict) -> dict[str, dict]:
    uit: dict[str, dict] = {}
    for boom in data["bomen"].values():
        uit |= annotatie_v2_store.nodes_van(boom)
    return uit


def _verwijzing(iri: str, nodes: dict[str, dict]) -> str:
    """De bronreferentie: de jci, met de bron-IRI als terugval."""
    return (nodes.get(iri) or {}).get("jci") or iri


def _vindplaats(iri: str, nodes: dict[str, dict]) -> str:
    """Waar de bepaling staat. Een onderdeel zonder eigen nummer draagt in de graaf de vindplaats van zijn ouder ("Artikel
    25.3a.1", voor elk streepje dezelfde) en het label "Onderdeel –": dan de plek uit zijn knoop-id (`bepaling_label`)."""
    n = nodes.get(iri) or {}
    label = n.get("label") or ""
    if knoop_id_van(iri) and kaal_label(label) and (plek := plek_label(iri)):
        return plek
    return n.get("vindplaats") or label or iri


def _anker_afwijkingen(e: dict, nodes: dict[str, dict]) -> list[tuple[str, str, str]]:
    """Ankers die niet meer op hun plek staan: (vindplaats, toen, nu). Offsets zijn Unicode-codepoints."""
    uit = []
    for a in e.get("ankers") or []:
        n = nodes.get(a["bron_iri"])
        if n is None:
            uit.append((a["bron_iri"], a["tekst"], "de bepaling staat niet meer in de bron"))
        elif (nu := n.get("tekst", "")[a["start"]:a["eind"]]) != a["tekst"]:
            uit.append((_vindplaats(a["bron_iri"], nodes), a["tekst"], nu or "de tekst staat niet meer op deze plek"))
    return uit


def _signalen(data: dict, nodes: dict[str, dict]) -> list[Signaal]:
    """Wat een lezer moet weten voor hij dit dossier gebruikt; dezelfde punten staan ook op hun plek."""
    uit = []
    inv, toestanden = data["inventaris"], data["toestanden"]
    for s in inv["selecties"]:
        if s["onbereikbaar"]:
            uit.append(Signaal(soort="niet_in_dossier", label=s["label"], reden=s["onbereikbaar"]))
        elif s["bron_gewijzigd"]:
            uit.append(Signaal(soort="bron_veranderd", label=s["label"]))
    if not toestanden["volledig"]:
        uit.append(Signaal(soort="toestand_onvolledig"))
    uit += [Signaal(soort="na_peildatum", label=r["citeertitel"], datum=r["geldig_vanaf"]) for r in toestanden["regelingen"] if r["na_peildatum"]]
    elementen = [*inv["elementen"], *inv["afgewezen"]]
    if n := sum(bool(e.get("verouderd") or _anker_afwijkingen(e, nodes)) for e in elementen):
        uit.append(Signaal(soort="markeringen_veranderd", aantal=n))
    if n := sum(k["actualiteit"] != "actueel" for b in data["begrippen"] for k in b["koppelingen"]):
        uit.append(Signaal(soort="passages_veranderd", aantal=n))
    if opnieuw := [v["nr"] for v in data["overzicht"]["deelvragen"] if v["opnieuw_bekijken"]]:
        uit.append(Signaal(soort="opnieuw_bekijken", nrs=opnieuw))
    if not data.get("graaf", {}).get("volledig", True):
        uit.append(Signaal(soort="graaf_onvolledig"))
    dekking = data["overzicht"]["zoekdekking"]
    if dekking.get("gezocht") and (dekking.get("verouderd") or not dekking.get("volledig", True)):
        uit.append(Signaal(soort="zoeken_onvolledig"))
    return uit


def _voorblad(data: dict, nodes: dict[str, dict]) -> Voorblad:
    wg = data["werkgebied"]
    return Voorblad(naam=wg["naam"], analysevraag=wg.get("analysevraag") or "", status=wg["status"], revisie=wg["revisie"],
                    thema=wg.get("thema_label") or "", peildatum=wg.get("peildatum"), peildatum_standaard=bool(wg.get("peildatum_standaard")),
                    regelingen=[RegelingInfo(bwb_id=r["bwb_id"], citeertitel=r["citeertitel"], geldig_vanaf=r["geldig_vanaf"],
                                             geldig_tot=r["geldig_tot"], **_graaf(data)["regelingen"].get(r["bwb_id"], {}))
                                for r in data["toestanden"]["regelingen"]],
                    signalen=_signalen(data, nodes))


def _dossier(data: dict) -> Dossier:
    wg = data["werkgebied"]
    return Dossier(velden=[DossierVeld(veld=v, tekst=wg.get(v) or "") for v in DOSSIERVELDEN],
                   zoekbereik=[Zoekregeling(bwb_id=r["bwb_id"], label=r.get("label") or "") for r in wg.get("regelingen") or []],
                   praktijkvoorbeelden=[v["tekst"] for v in wg.get("praktijkvoorbeelden") or []])


def _stapnamen(data: dict) -> dict[str, str]:
    """Stap-id → "S01.2 gebeurtenis", uit de scenario's van het rapport."""
    return {st["id"]: f"{st['nr']} {st['gebeurtenis']}" for sc in data.get("scenarios") or []
            for st in sc["inhoud"].get("stappen") or [] if st.get("id")}


def _deelvraagnamen(data: dict) -> dict[str, str]:
    """Deelvraag-id → "Deelvraag 2: …", met het nummer van het hoofdstuk Deelvragen."""
    return {v["id"]: f"Deelvraag {v['nr']}: {v['vraag']}" for v in (data.get("overzicht") or {}).get("deelvragen") or [] if v.get("id")}


def _afbakening(data: dict) -> Afbakening:
    c = data.get("controle") or {}
    if not c:
        return Afbakening()
    namen = _deelvraagnamen(data)
    vragen = [d for d in data["werkgebied"].get("deelvragen") or [] if d.get("status") == "actief"]
    o = c.get("onderbouwing") or {}
    return Afbakening(
        in_orde=bool(c.get("in_orde", True)),
        deelvragen_zonder_stap=[namen.get(d["id"], d["vraag"]) + (" (de gekoppelde gebeurtenis is verdwenen)"
                                                                  if d.get("stap_verdwenen") else "")
                                for d in c.get("deelvragen_zonder_stap") or []],
        stappen_zonder_deelvraag=[f"{st['nr']} {st['gebeurtenis']}" for st in c.get("stappen_zonder_deelvraag") or []],
        scenarios_zonder_happy=[f"{x['sid']} {x['naam']}" for x in c.get("scenarios_zonder_happy") or []],
        deelvragen_buiten_scenario=[f"{namen.get(d['id'], d['vraag'])} — {d['buiten_scenario']}" for d in vragen
                                    if d.get("buiten_scenario") and not d.get("stappen")],
        stappen_buiten_werkgebied=[f"{st['nr']} {st['gebeurtenis']}"
                                   + (f" — {st['buiten_werkgebied']['reden']}" if st["buiten_werkgebied"].get("reden") else "")
                                   for sc in data.get("scenarios") or [] for st in sc["inhoud"].get("stappen") or []
                                   if st.get("buiten_werkgebied")],
        rechtsfeiten_zonder_bron=[f"{x['nr']} {x['gebeurtenis']}" for x in o.get("rechtsfeiten_zonder_bron") or []],
        rechtsbetrekkingen_zonder_bron=[f"{x['nr']} {x['gebeurtenis']} — toestand {'ervoor' if x['toestand'] == 'voor' else 'erna'}"
                                        + (f": {x['tekst']}" if x.get("tekst") else "")
                                        for x in o.get("rechtsbetrekkingen_zonder_bron") or []],
        rechtsfeiten_zonder_gevolg=[f"{x['nr']} {x['gebeurtenis']}" for x in o.get("rechtsfeiten_zonder_gevolg") or []])


def _deelvragen(data: dict, nodes: dict[str, dict]) -> Deelvragen:
    wg, overzicht = data["werkgebied"], data["overzicht"]
    selecties = {s["id"]: s for s in wg["bronnen"]}
    per_id = {d.get("id"): d for d in wg.get("deelvragen") or []}
    stapnamen = _stapnamen(data)
    vragen: list[Deelvraag] = []
    uitgesloten: dict[str, dict] = {}
    voorstellen: dict[str, dict] = {}
    for v in overzicht["deelvragen"]:
        d = per_id.get(v.get("id") or "") or {}
        vragen.append(Deelvraag(
            soort=d.get("soort") or "direct", onderwerp=d.get("onderwerp") or "",
            stappen=[stapnamen[x] for x in d.get("stappen") or [] if x in stapnamen],
            buiten_scenario=d.get("buiten_scenario") or "",
            nr=v["nr"], vraag=v["vraag"], status=v["status"], opnieuw_bekijken=bool(v["opnieuw_bekijken"]),
            open_punten=[p["tekst"] for p in v["open_punten"]], niet_gekozen=v["telling"].get("niet_gekozen") or 0,
            bronnen=[DeelvraagBron(vindplaats=_plek(b["bron_iri"], nodes, b["label"]), rol=b["rol"],
                                   reden=b.get("reden") or (selecties.get(b["selectie_id"]) or {}).get("reden") or "",
                                   besloten_door=b.get("besloten_door") or "",
                                   voorgesteld_door=b.get("voorgesteld_door") or "")
                     for b in v["bronnen"]]))
        for k in v["kandidaten"]:
            doel = uitgesloten if k["stand"] == "uitgesloten" else voorstellen if k["stand"] == "voorgesteld" else None
            if doel is not None:
                doel.setdefault(k["id"], {**k, "nrs": []})["nrs"].append(v["nr"])
    dekking = overzicht["zoekdekking"]
    return Deelvragen(
        modus=overzicht["modus"], deelvragen=vragen,
        uitgesloten=[UitgeslotenBron(vindplaats=_plek(k["bron_iri"], nodes, k["label"]), overal=bool(k["overal"]), nrs=k["nrs"], besloten_door=k["besloten_door"] or "",
                                     reden=k["reden"] or "") for k in uitgesloten.values()],
        open_vragen=[d["vraag"] for d in wg["deelvragen"] if d.get("status") == "voorgesteld"],
        open_bronnen=[Bronvoorstel(vindplaats=_plek(k["bron_iri"], nodes, k["label"]), rol=k["rol"], nrs=k.get("nrs") or [])
                      for k in [*voorstellen.values(), *overzicht["zonder_deelvraag"]]],
        zoekdekking=Zoekdekking(onvolledig=[str(x) for x in dekking.get("onvolledig") or []], verouderd=bool(dekking.get("verouderd")),
                                reden=str(dekking.get("reden") or "")) if dekking.get("gezocht") else None)


def _plek(iri: str, nodes: dict[str, dict], label: str = "") -> Vindplaats:
    """Een vindplaats altijd uit de bronboom; zonder jci blijft de bron-IRI de bronreferentie."""
    # Een kaal label ("Lid 2", "Onderdeel –") zegt niet waar: dan de boom, en buiten de boom de plek uit de IRI.
    if not label or kaal_label(label):
        label = _vindplaats(iri, nodes) if iri in nodes else bepaling_label(iri, label) or label
    return Vindplaats(iri=iri, label=label or iri, jci=(nodes.get(iri) or {}).get("jci") or "")


def _reden_afwijzing(e: dict) -> str:
    """De reden bij de laatste afwijzing; alleen als de markering nu ook afgewezen is."""
    if e["lifecycle"] != "rejected":
        return ""
    laatste: dict = next((b for b in reversed(e.get("beslissingen") or []) if b.get("type") == "reject"), {})
    return laatste.get("review_reason") or laatste.get("comment") or ""


def _markering(e: dict, nodes: dict[str, dict], verklaringen: dict) -> Markering:
    r = herkomst_regels(e, verklaringen)
    return Markering(
        id=e["id"], klasse=e.get("klasse") or "", alternatieven=[a.get("klasse", "") for a in e.get("alternatieven") or []],
        subtype=e.get("jas_subtype") or "", lifecycle=e["lifecycle"], tekst=e["tekst"], toelichting=e.get("toelichting") or "",
        vindplaatsen=[_plek(iri, nodes) for iri in dict.fromkeys(a["bron_iri"] for a in e.get("ankers") or [])],
        herkomst=Herkomst(herkomst=r["herkomst"], besloten_door=r["besloten_door"], terugval=bool(r["terugval"]), twijfel=r["twijfel"],
                          gedegradeerd=r["gedegradeerd"], jurist=r["jurist"]),
        afwijkingen=[Afwijking(plek=plek, toen=toen, nu=nu) for plek, toen, nu in _anker_afwijkingen(e, nodes)],
        reden_afwijzing=_reden_afwijzing(e),
        verouderd=bool(e.get("verouderd")), deels_buiten=bool(e.get("deels_buiten")), door="analist" if r["herkomst"] == "mens" else "lex")


def _spans(eigen: list[dict], iri: str, tekst: str) -> list[Span]:
    """De ankers die op deze bepaling liggen en nog letterlijk op hun offsets staan; de rest staat als afwijking bij de markering."""
    uit = []
    for n, e in enumerate(eigen, 1):
        for a in e.get("ankers") or []:
            if a["bron_iri"] == iri and 0 <= a["start"] < a["eind"] <= len(tekst) and tekst[a["start"]:a["eind"]] == a["tekst"]:
                uit.append(Span(start=a["start"], eind=a["eind"], nr=n, klasse=e.get("klasse") or ""))
    return sorted(uit, key=lambda x: (x.start, -x.eind, x.nr))


Plek = dict[str, tuple[str, int]]                    # element-id → (bepaling, nummer van de markering daarin)


def _plaatsnaam(iri: str, nodes: dict[str, dict]) -> str:
    if iri in nodes:
        return _vindplaats(iri, nodes)
    vp = bron_vindplaats(iri)
    return vp.label if vp else iri


def _relatie_eind(kant: dict, eigen_iri: str, plek: Plek, nodes: dict[str, dict]) -> RelatieEind:
    """Een kant van een relatie, gezien vanuit de bepaling `eigen_iri`: daar draagt ze haar nummer, elders haar vindplaats."""
    if kant["soort"] == "impliciet":
        return RelatieEind(soort="impliciet", klasse=kant.get("klasse") or "", tekst=kant.get("tekst") or "",
                           bestaat=bool(kant.get("bestaat", True)))
    if kant["soort"] == "bron":
        return RelatieEind(soort="bron", tekst=_plaatsnaam(kant["id"], nodes) or kant.get("tekst") or kant["id"])
    waar, nr = plek.get(kant["id"], (kant.get("eigenaar_iri") or "", 0))
    hier = waar == eigen_iri
    return RelatieEind(nr=nr if hier else 0, klasse=kant.get("klasse") or "", tekst=kant.get("tekst") or "",
                       elders="" if hier or not waar else _plaatsnaam(waar, nodes), bestaat=bool(kant.get("bestaat", True)),
                       lifecycle=kant.get("lifecycle") or "")


def alleen_beoordeeld(data: dict) -> bool:
    return (data.get("export") or {}).get("inhoud") == "beoordeeld"


def _geldend(data: dict) -> list[dict]:
    """De relaties die het rapport bij de bepalingen toont: niet afgewezen en niet vervangen (ADR-011). Met `inhoud:
    beoordeeld` ook niet de voorstellen van de keten: wat Lex voorstelde en niemand beoordeelde, hoort daar niet."""
    weg = {"rejected", "vervangen"} | ({"voorgesteld"} if alleen_beoordeeld(data) else set())
    return [r for r in data.get("markeringsrelaties") or [] if r.get("lifecycle") not in weg]


def _reden_relatie(r: dict) -> str:
    laatste: dict = next((b for b in reversed(r.get("beslissingen") or []) if b.get("type") == "reject"), {})
    return laatste.get("comment") or laatste.get("review_reason") or ""


def _per_bepaling(relaties: list[dict], plek: Plek, nodes: dict[str, dict]) -> dict[str, list[Markeringsrelatie]]:
    """Elke relatie één keer, bij de bepaling van de drager; staat die niet in het rapport, dan bij die van de andere kant."""
    uit: dict[str, list[tuple[tuple, Markeringsrelatie]]] = {}
    for r in relaties:
        kanten = (r["van"], r["naar"]) if jas_relaties.RELATIETYPEN.get(r["type"], {}).get("drager", "van") == "van" else (r["naar"], r["van"])
        iri = next((plek[k["id"]][0] for k in kanten if k["soort"] == "element" and k["id"] in plek), None)
        # Geen kant in de analyse (beide nog een voorstel bij `inhoud: beoordeeld`): de bepaling van de drager. Een
        # relatie die de jurist legde, verdwijnt niet omdat haar eindpunten nog niet beoordeeld zijn.
        iri = iri or next((k.get("eigenaar_iri") for k in kanten if k["soort"] == "element" and k.get("eigenaar_iri")), None)
        if iri is None:
            continue
        van, naar = _relatie_eind(r["van"], iri, plek, nodes), _relatie_eind(r["naar"], iri, plek, nodes)
        m = Markeringsrelatie(id=r["id"], code=r["type"], leesvorm=r.get("leesvorm") or r["type"], van=van, naar=naar,
                              volgorde=r.get("volgorde"), lifecycle=r["lifecycle"], veranderd=bool(r.get("veranderd")),
                              toelichting=r.get("toelichting") or "", door="analist" if r.get("herkomst") == "mens" else "lex",
                              reden_afwijzing=_reden_relatie(r) if r["lifecycle"] == "rejected" else "")
        eerste = min([e.nr for e in (van, naar) if e.nr] or [10 ** 6])
        uit.setdefault(iri, []).append(((eerste, r["type"], r.get("volgorde") or 0, r["id"]), m))
    return {iri: [m for _k, m in sorted(lijst, key=lambda x: x[0])] for iri, lijst in uit.items()}


def _regelskelet(regel_id: str, eigen_iri: str, relaties: list[dict], plek: Plek, nodes: dict[str, dict]) -> Regelskelet:
    """De opbouw van één afleidingsregel uit haar relaties (`regelskelet.opbouw`, gedeeld met de weergave), met elk
    eindpunt zoals het rapport het toont."""
    def deel(r: dict, kant: str, inkomend: bool = False) -> Skeletdeel:
        return Skeletdeel(eind=_relatie_eind(r[kant], eigen_iri, plek, nodes), volgorde=r.get("volgorde"), inkomend=inkomend,
                          lifecycle=r["lifecycle"], veranderd=bool(r.get("veranderd")))
    k = regelskelet.opbouw(regel_id, relaties, deel)
    return Regelskelet(
        **{veld: k[veld] for veld in ("uitvoer", "invoer", "voorwaarden", "tijd", "uitzonderingen", "toepassing")},
        operatoren=[SkeletOperator(**o) for o in k["operatoren"]],
        parameters=[SkeletParameter(**p) for p in k["parameters"]])


def _graaf(data: dict) -> dict:
    return {"volledig": True, "regelingen": {}, "structuur": {}, "verwijzingen": [], "verwijzingen_volledig": True, **(data.get("graaf") or {})}


def _doel_label(naar: str, regeling: str, label: str, anker: str = "") -> str:
    """Het doel van een verwijzing zoals het paneel het noemt (#1083): regeling en vindplaats, een naam nooit twee keer, en zonder
    naam in de graaf het label uit de IRI; een hele regeling buiten de graaf heet naar het anker (dat noemt haar), anders het
    BWB-id: nooit de kale IRI."""
    vp = bron_vindplaats(naar)
    m = re.match(r"urn:bwb:(BWB[RV]\d+)", naar)
    eigen = label or (vp.label if vp else "")
    if eigen in (regeling, m.group(1) if m else None):      # een verwijzing naar de regeling zelf: het importerlabel is haar BWB-id
        eigen = ""
    if not (regeling or eigen) and vp and vp.soort == "regeling" and anker:
        return anker
    return " – ".join(filter(None, [regeling, eigen])) or (m.group(1) if m else naar)


def _verwijzingen(data: dict, nodes: dict[str, dict], in_dossier: set[str]) -> dict[str, list[Verwijzing]]:
    """Per bronnode de verwijzingen eruit. Een doel staat in het dossier als het daar zelf staat of een van zijn delen er staat."""
    uit: dict[str, list[Verwijzing]] = {}
    for v in _graaf(data)["verwijzingen"]:
        naar = v["naar"]
        binnen = naar in in_dossier or any(werkgebied_store.onder_pad(i, naar) for i in in_dossier)
        label = _doel_label(naar, v.get("regeling") or "", v.get("label") or "", v.get("anker") or "")
        uit.setdefault(v["van"], []).append(Verwijzing(
            van=_plek(v["van"], nodes), naar=Vindplaats(iri=naar, label=label, jci=v.get("jci") or ""), anker=v.get("anker") or "",
            in_graaf=v.get("in_graaf", True), in_dossier=binnen))
    return uit


def _artikel(kop: str, nodes: dict[str, dict], data: dict) -> Artikel:
    """Een artikel met zijn plaats in de opbouw (de voorouders tot de regeling) en wat de graaf over het artikel weet."""
    structuur = _graaf(data)["structuur"]
    plaats: list[Structuurdeel] = []
    iri, gezien = (nodes.get(kop) or {}).get("parent_iri") or "", set()
    while iri in nodes and iri not in gezien and nodes[iri].get("parent_iri"):      # de wortel is de regeling zelf
        gezien.add(iri)
        n = nodes[iri]
        plaats.append(Structuurdeel(soort=n["type"], nummer=n.get("nummer") or "", titel=(structuur.get(iri) or {}).get("titel") or "",
                                    iri=iri))
        iri = n.get("parent_iri") or ""
    eigen = structuur.get(kop) or {}
    return Artikel(kop=_vindplaats(kop, nodes), bepalingen=[], plaats=plaats[::-1], inwerking=eigen.get("inwerking") or None,
                   gewijzigd_bij=eigen.get("gewijzigd_bij") or "")


def _kop_van(iri: str, nodes: dict[str, dict]) -> str:
    """De bepaling waarin een bronnode staat: het kopje waaronder haar tekst komt."""
    gezien: set[str] = set()
    while iri in nodes and iri not in gezien:
        gezien.add(iri)
        if nodes[iri]["type"] in ("Artikel", "Divisie"):
            return iri
        iri = nodes[iri].get("parent_iri") or ""
    return ""


def _begrip_per_element(data: dict) -> dict[str, str]:
    """Per markering de naam van het geaccordeerde begrip dat haar aanduidt (een dragende koppeling, niet afgewezen)."""
    uit: dict[str, str] = {}
    for b in data.get("begrippen") or []:
        if b.get("status") != "geaccordeerd":
            continue
        for k in b.get("koppelingen") or []:
            if k.get("rol") in ("duiding", "definitie") and k.get("beoordeling") != "afgewezen":
                uit.setdefault(k["element_id"], b["inhoud"]["naam"])
    return uit


def _met_diagrammen(regelingen: list[Regeling], relaties: list[dict], plek: Plek, nodes: dict[str, dict],
                    begrippen: dict[str, str] | None = None) -> None:
    """Per bepaling de 2c-diagrammen rond haar centrale markeringen (`diagram.diagrammen`). Over het hele rapport, zodat
    een voorwaarde in een onderdeel bij de rechtsbetrekking in haar lid hoort en niet nog een eigen diagram krijgt."""
    bepalingen = [b for r in regelingen for a in r.artikelen for b in a.bepalingen]
    markeringen = [{"id": m.id, "klasse": m.klasse, "subtype": m.subtype, "tekst": m.tekst, "nr": m.nr,
                    "lifecycle": m.lifecycle}
                   for b in bepalingen for m in b.markeringen]

    def info(kant: dict) -> dict:
        iri, nr = plek.get(kant["id"], (kant.get("eigenaar_iri") or "", 0))
        return {"nr": nr, "waar": iri, "waar_label": _plaatsnaam(iri, nodes) if iri else "",
                "begrip": (begrippen or {}).get(kant["id"], "")}

    per: dict[str, list[diagram.Diagram]] = {}
    for d in diagram.diagrammen(markeringen, relaties, info):
        per.setdefault(plek[d.centraal][0], []).append(d)
    for b in bepalingen:
        b.diagrammen = per.get(b.vindplaats.iri, [])


def _regeling_titel(bwb: str, data: dict) -> str:
    for r in data["toestanden"]["regelingen"]:
        if r["bwb_id"] == bwb and r["citeertitel"] != bwb:
            return r["citeertitel"]
    for r in data["werkgebied"].get("regelingen") or []:
        if r["bwb_id"] == bwb and r.get("label"):
            return r["label"]
    return bwb


def _wettekst(data: dict, nodes: dict[str, dict], verklaringen: dict) -> Wettekst:
    """Per regeling, in de volgorde van de bronboom, elke bronnode één keer met haar markeringen eronder."""
    inv = data["inventaris"]
    per_klasse = Counter(e.get("klasse") or "Nog geen klasse" for e in inv["elementen"])
    # Met `inhoud: beoordeeld` staat in de analyse alleen waarover een jurist besliste, ook wat hij zelf markeerde
    # (WA TRM H1: 235 onbeoordeelde voorstellen maakten de export 153 kB). De tellingen blijven alles tellen.
    getoonde = [e for e in inv["elementen"] if not alleen_beoordeeld(data) or e["lifecycle"] in BEOORDEELD]
    per_eigenaar: dict[str, list[dict]] = {}
    for e in getoonde:
        per_eigenaar.setdefault(e["eigenaar_iri"], []).append(e)
    rollen: dict[str, str] = {}                      # bronnode → rol; analyseren wint van context
    gewijzigd: set[str] = set()
    per_bwb: dict[str, None] = {}
    onbereikbaar: list[Onbereikbaar] = []
    selecties = {s["id"]: s for s in data["werkgebied"]["bronnen"]}
    for regel in inv["selecties"]:
        sel = selecties[regel["id"]]
        if regel["onbereikbaar"]:
            onbereikbaar.append(Onbereikbaar(label=regel["label"], reden=regel["onbereikbaar"]))
            continue
        boom = data["bomen"][bwb_van(sel)]
        scope = annotatie_v2_store.bereik_van(boom, sel["bron_iri"]) if sel["bereik"] == "onderliggend" else {sel["bron_iri"]}
        for iri in scope:
            if sel["rol"] == "analyseren" or iri not in rollen:
                rollen[iri] = sel["rol"]
        if regel["bron_gewijzigd"]:
            gewijzigd.add(sel["bron_iri"])
        per_bwb[bwb_van(sel)] = None

    plek: Plek = {e["id"]: (iri, n) for iri, eigen in per_eigenaar.items() for n, e in enumerate(eigen, 1)}
    relaties = _geldend(data)
    per_bepaling = _per_bepaling(relaties, plek, nodes)
    getoond: set[str] = set()
    regelingen: list[Regeling] = []
    verwijzingen = _verwijzingen(data, nodes, set(rollen))
    alle_verwijzingen: list[Verwijzing] = []
    for bwb in per_bwb:
        boom = annotatie_v2_store.nodes_van(data["bomen"][bwb])
        artikelen: list[Artikel] = []
        kop = None
        for node in sorted((n for iri, n in boom.items() if iri in rollen), key=lambda n: n.get("volgorde", 0)):
            iri, eigen = node["bron_iri"], per_eigenaar.get(node["bron_iri"], [])
            tekst = node.get("tekst") or ""
            if not tekst.strip() and not eigen:
                continue
            nieuw = _kop_van(iri, nodes) or iri
            if nieuw != kop:
                kop = nieuw
                artikelen.append(_artikel(kop, nodes, data))
            markeringen = [_markering(e, nodes, verklaringen).model_copy(update={
                "nr": n, "regelskelet": _regelskelet(e["id"], iri, relaties, plek, nodes) if e.get("klasse") == "Afleidingsregel" else None})
                for n, e in enumerate(eigen, 1)]
            artikelen[-1].bepalingen.append(Bepaling(
                vindplaats=_plek(iri, nodes), rol=rollen[iri], bron_gewijzigd=iri in gewijzigd, tekst=tekst if tekst.strip() else "",
                markeringen=markeringen, spans=_spans(eigen, iri, tekst), verwijzingen=verwijzingen.get(iri, []),
                relaties=per_bepaling.get(iri, [])))
            alle_verwijzingen += verwijzingen.get(iri, [])
            getoond |= {e["id"] for e in eigen}
        # Een contextbepaling zonder markering is naslag: die gaat naar de bijlage, de rest is de analyse.
        analyse, context = [], []
        for a in artikelen:
            hoofd = [b for b in a.bepalingen if b.rol != "context" or b.markeringen]
            rest = [b for b in a.bepalingen if b.rol == "context" and not b.markeringen]
            if hoofd:
                analyse.append(a.model_copy(update={"bepalingen": hoofd}))
            if rest:
                context.append(a.model_copy(update={"bepalingen": rest}))
        regelingen.append(Regeling(bwb_id=bwb, titel=_regeling_titel(bwb, data), artikelen=analyse, context=context))
    _met_diagrammen(regelingen, relaties, plek, nodes, _begrip_per_element(data))
    return Wettekst(
        markeringen=len(inv["elementen"]), beoordeeld=sum(e["lifecycle"] in BEOORDEELD for e in inv["elementen"]),
        per_klasse=[KlasseTelling(klasse="" if k == "Nog geen klasse" else k, aantal=per_klasse[k]) for k in sorted(per_klasse, key=jas_sorteersleutel)],
        regelingen=regelingen, onbereikbaar=onbereikbaar, verwijzingen=alle_verwijzingen,
        verwijzingen_volledig=bool(_graaf(data).get("verwijzingen_volledig", True)),
        buiten_tekst=[_markering(e, nodes, verklaringen) for e in getoonde if e["id"] not in getoond],
        afgewezen=[_markering(e, nodes, verklaringen) for e in inv["afgewezen"]],
        afgewezen_relaties=[m for lijst in _per_bepaling(
            [r for r in data.get("markeringsrelaties") or [] if r.get("lifecycle") == "rejected"], plek, nodes).values()
            for m in lijst],
        weggelaten_voorstellen=len(inv["elementen"]) - len(getoonde))


def _passage(k: dict, elementen: dict[str, dict], nodes: dict[str, dict]) -> Passage:
    bewijs = k["bewijs"]
    ankers = bewijs.get("ankers") or []
    iri = ankers[0]["bron_iri"] if ankers else bewijs.get("eigenaar_iri", "")
    nu = elementen.get(k["element_id"]) if k["actualiteit"] != "actueel" else None
    return Passage(tekst=bewijs.get("tekst", ""), vindplaats=_plek(iri, nodes, bewijs.get("vindplaats") or ""), klasse=bewijs.get("klasse") or "",
                   rol=k["rol"], beoordeling=k["beoordeling"], annotatie_beoordeeld=bool(k["annotatie_beoordeeld"]),
                   motivatie=k.get("motivatie") or "", beoordeeld_door=k.get("beoordeeld_door") or "",
                   beoordeeld_op=k.get("beoordeeld_op"), actualiteit=k["actualiteit"], nu=nu["tekst"] if nu else None)


def _begrip(b: dict, data: dict, elementen: dict[str, dict], nodes: dict[str, dict], redenen: dict[str, str]) -> Begrip:
    i = b["inhoud"]
    o = b.get("definitie_onderbouwing") or {}
    volgorde = ("duiding", "afgeleid", "definitie", "waarde", "context")
    koppelingen = sorted(b["koppelingen"], key=lambda k: volgorde.index(k["rol"]) if k["rol"] in volgorde else 9)
    return Begrip(
        id=b["id"], naam=i["naam"], status=b["status"], generiek=b.get("kader") == "generiek", alternatieve_termen=i.get("alternatieve_termen") or [],
        definitie=i.get("definitie") or "", definitie_herkomst=i.get("definitie_herkomst") or "", definitie_door=i.get("definitie_door") or "",
        definitie_vindplaats=_plek(o["definitie_bron_iri"], nodes, o.get("definitie_vindplaats") or "") if o.get("definitie_bron_iri") else None,
        uitleg=i.get("uitleg") or "", toelichting=i.get("context") or "",
        voorbeelden=[Voorbeeld(oordeel=v["oordeel"], tekst=v["tekst"], toelichting=v.get("toelichting") or "")
                     for v in i.get("voorbeelden") or []],
        onderbouwing_aangepast=bool(o.get("aangepast")),
        fragmenten=[Fragment(tekst=f["tekst"], vindplaats=_plek(f["bron_iri"], nodes)) for f in o.get("fragmenten") or []],
        passages=[_passage(k, elementen, nodes) for k in koppelingen],
        relaties=[Relatie(van=r["van_naam"], type=r["type"], naar=r["naar_naam"], toelichting=r.get("toelichting") or "")
                  for r in data["relaties"]["relaties"] if r["beoordeling"] == "akkoord" and b["id"] in (r["van_begrip"], r["naar_begrip"])],
        open_punten=b.get("aandachtspunten") or [],
        geaccordeerd_door=b.get("geaccordeerd_door") or "", geaccordeerd_op=b.get("geaccordeerd_op"), reden=redenen.get(b["id"]) or "",
        vervangen=bool(b.get("vervangen_door")),
        kenmerk_van=(b.get("kenmerk_van") or {}).get("naam", "") if isinstance(b.get("kenmerk_van"), dict) else "",
        interpretatiebronnen=[Interpretatiebron(soort=x["soort"], vindplaats=x["vindplaats"], duiding=x.get("duiding") or "",
                                                instantie=x.get("instantie") or "", onherroepelijk=x.get("onherroepelijk") or "")
                              for x in i.get("interpretatiebronnen") or []],
        validatie=Validatie(door=b["validatie"].get("door") or "", op=b["validatie"].get("wanneer"),
                            waarmee=validatie_tekst(b["validatie"]),
                            toelichting=b["validatie"].get("toelichting") or "") if b.get("validatie") else None,
        door="bron" if i.get("definitie_herkomst") == "letterlijk" else "lex" if i.get("definitie_door") == "lex" else "analist")


def _begrippen(data: dict, nodes: dict[str, dict]) -> Begrippen:
    inv = data["inventaris"]
    elementen = {e["id"]: e for e in [*inv["elementen"], *inv["afgewezen"]]}
    redenen: dict[str, str] = {}
    for a in reversed(data["audit"]):                # de audit komt nieuwste eerst: de laatste reden wint
        if a["actie"] == "begrip-geaccordeerd" and (a["detail"] or {}).get("begrip_id"):
            redenen[a["detail"]["begrip_id"]] = a["detail"].get("reden") or ""
    return Begrippen(
        begrippen=[_begrip(b, data, elementen, nodes, redenen) for b in sorted(data["begrippen"], key=lambda b: b["inhoud"]["naam"].casefold())],
        open_groepen=[OpenGroep(naam=g["voorstel"]["naam"], definitie=(g.get("kaart") or {}).get("definitie") or g["voorstel"].get("definitie") or "",
                                leden=[Fragment(tekst=p["tekst"], vindplaats=_plek(p["bron_iri"], nodes, p["vindplaats"] or "")) for p in g["leden"]])
                      for g in data["groepen"]["groepen"] if g["besluit"] in ("open", "geparkeerd") and g["leden"]],
        open_relaties=[OpenRelatie(van=r.get("van_naam", ""), type=r["type"], naar=r.get("naar_naam", "")) for r in data["relaties"]["voorstellen"]])


def _document(data: dict) -> Document:
    wg = data["werkgebied"]
    return Document(titel=wg["naam"], kenmerk=f"WG-{wg['id'][:8]}-r{wg['revisie']}", werkgebied_id=wg["id"],
                    concept=wg["status"] != "afgerond", inhoud="beoordeeld" if alleen_beoordeeld(data) else "alles")


def _telling(teller: Counter, volgorde: tuple[str, ...]) -> list[Telling]:
    """In een vaste volgorde, en een onbekende code achteraan op alfabet: dezelfde stand geeft dezelfde tekst."""
    return [Telling(code=c, aantal=teller[c]) for c in [*volgorde, *sorted(set(teller) - set(volgorde))] if teller[c]]


def _kerncijfers(data: dict) -> Kerncijfers:
    inv, overzicht = data["inventaris"], data["overzicht"]
    voortgang = Counter("opnieuw_bekijken" if v["opnieuw_bekijken"] else v["status"] for v in overzicht["deelvragen"])
    markeringen = Counter("beoordeeld" if e["lifecycle"] in BEOORDEELD else "voorstel" for e in inv["elementen"])
    markeringen["afgewezen"] = len(inv["afgewezen"])
    return Kerncijfers(
        deelvragen=_telling(voortgang, ("niet_gestart", "in_behandeling", "voorlopig_afgerond", "beoordeeld", "opnieuw_bekijken")),
        bronnen=_telling(Counter(s["rol"] for s in data["werkgebied"]["bronnen"]), ("analyseren", "context")),
        markeringen=_telling(markeringen, ("beoordeeld", "voorstel", "afgewezen")),
        begrippen=_telling(Counter(b["status"] for b in data["begrippen"]), ("geaccordeerd", "concept", "vervangen")))


def _onderwerp(detail: dict, data: dict, nodes: dict[str, dict]) -> str:
    """Waarover een besluit ging, leesbaar gemaakt uit de sleutels in de audit: een bron, een begrip, een deelvraag."""
    begrippen = {b["id"]: b["inhoud"]["naam"] for b in data["begrippen"]}
    deelvragen = {v.get("id"): v["nr"] for v in (data.get("overzicht") or {}).get("deelvragen") or [] if v.get("id")}
    delen = []
    if detail.get("bron_iri"):
        delen.append(_vindplaats(detail["bron_iri"], nodes))
    if detail.get("begrip_id"):
        delen.append(begrippen.get(detail["begrip_id"], "een begrip dat niet meer bestaat"))
    if detail.get("van") and detail.get("naar") and detail.get("type"):
        delen.append(f"{begrippen.get(detail['van'], '?')} – {begrippen.get(detail['naar'], '?')} ({detail['type']})")
    if detail.get("deelvraag") in deelvragen:
        delen.append(f"deelvraag {deelvragen[detail['deelvraag']]}")
    if detail.get("veld"):
        delen.append(f"veld {detail['veld']}")
    if detail.get("open_punt_id"):
        vraag = next((p["inhoud"]["vraag"] for p in data.get("open_punten") or [] if p["id"] == detail["open_punt_id"]),
                     "een open punt dat niet meer bestaat")
        delen.append(f"open punt “{vraag}”" + (f", lezing {detail['gekozen']}" if detail.get("gekozen") else ""))
    return " · ".join(delen)


def _besluiten(data: dict, nodes: dict[str, dict]) -> list[Besluit]:
    uit = []
    for a in sorted(data["audit"], key=lambda a: (a["tijdstip"], a["id"])):
        detail = a.get("detail") or {}
        actie = "status-gewijzigd" if a["actie"] == "gewijzigd" and "status" in (detail.get("velden") or []) else a["actie"]
        if actie in BESLUITEN:
            uit.append(Besluit(op=a["tijdstip"], door=a["actor"], actie=actie, onderwerp=_onderwerp(detail, data, nodes),
                               reden=str(detail.get("reden") or "")))
    return uit


def _verantwoording(data: dict, nodes: dict[str, dict]) -> Verantwoording:
    wg, inv = data["werkgebied"], data["inventaris"]
    return Verantwoording(
        aangemaakt_door=wg["aangemaakt_door"], aangemaakt=wg["aangemaakt"], gewijzigd=wg["gewijzigd"],
        juristen=sorted({b["actor"] for e in [*inv["elementen"], *inv["afgewezen"]] for b in e.get("beslissingen") or [] if b.get("actor")}),
        accordeurs=sorted({b["geaccordeerd_door"] for b in data["begrippen"] if b["status"] == "geaccordeerd" and b["geaccordeerd_door"]}),
        handelingen=[Handeling(actie=a, aantal=n) for a, n in Counter(a["actie"] for a in data["audit"]).most_common()],
        besluiten=_besluiten(data, nodes),
        bronnen=[Selectie(rol=s["rol"], vindplaats=_plek(s["bron_iri"], nodes, s["label"]), toegevoegd_door=s.get("toegevoegd_door") or "",
                          toegevoegd=s.get("toegevoegd")) for s in wg["bronnen"]],
        toets=_toets_deel(data.get("toets")), startactiviteiten=_startactiviteiten(wg))


def _startactiviteiten(wg: dict) -> Startactiviteiten:
    """G8 in het dossier: de labels bij de codes, het advies bij de aanleiding en de afwijkingen met hun reden."""
    def labels(lijst, codes):
        namen = {x["code"]: x["label"] for x in lijst}
        return [namen[c] for c in codes if c in namen]

    def act(codes):
        namen = {a["code"]: f"{a['code']} {a['label']}" for a in startactiviteiten.ACTIVITEITEN}
        return [namen[c] for c in codes if c in namen]

    advies = startactiviteiten.advies(wg.get("aanleiding_code"))
    keuze = wg.get("activiteiten")
    redenen = (keuze or {}).get("redenen") or {}
    afwijkingen = startactiviteiten.afwijkingen(keuze["gekozen"], wg.get("aanleiding_code")) if keuze else []
    return Startactiviteiten(
        aanleiding=next(iter(labels(startactiviteiten.AANLEIDINGEN, [wg.get("aanleiding_code") or ""])), ""),
        doelen=labels(startactiviteiten.DOELEN, wg.get("doel_codes") or []),
        typologie=next(iter(labels(startactiviteiten.TYPOLOGIEEN, [wg.get("typologie") or ""])), ""),
        advies=act(advies["activiteiten"]) if advies else None,
        gekozen=act(keuze["gekozen"]) if keuze else None,
        afwijkingen=[SetAfwijking(activiteit=n, reden=redenen.get(c, "")) for c, n in zip(afwijkingen, act(afwijkingen))],
        open_punt=(advies or {}).get("open_punt", ""),
        geldt="gekozen" if keuze else ("advies" if advies else "alles"))


def _toets_deel(t: dict | None) -> Toets | None:
    if t is None:
        return None
    return Toets(samenvatting=t["samenvatting"]["tekst"], toelichting=t["samenvatting"]["toelichting"],
                 zonder_bron=t["zonder_bron"],
                 aspecten=[ToetsAspect(aspect=a["aspect"], oordeel=a["oordeel"], zin=a["zin"], items=len(a["items"]))
                           for a in t["aspecten"]])


def _aanhaking(a: dict, data: dict, nodes: dict[str, dict]) -> str:
    """Waar een open punt aan hangt, leesbaar: de vraag, de naam, de markering met haar vindplaats."""
    soort, id_ = a["soort"], a["id"]
    if soort == "deelvraag":
        d = next((d for d in data["werkgebied"].get("deelvragen") or [] if d["id"] == id_), None)
        return f"deelvraag “{d['vraag']}”" if d else f"deelvraag {id_} (verwijderd)"
    if soort == "begrip":
        b = next((b for b in data["begrippen"] if b["id"] == id_), None)
        return f"begrip “{b['inhoud']['naam']}”" if b else f"begrip {id_}"
    if soort == "markering":
        e = next((e for e in [*data["inventaris"]["elementen"], *data["inventaris"]["afgewezen"]] if e["id"] == id_), None)
        if e:
            # Alleen wat er is: zonder vindplaats geen "(Tijdsaanduiding, )" (acceptatietest fase 3, 8 dec 2026).
            delen = [x for x in (e.get("klasse", ""), _vindplaats(e.get("bron_iri", ""), nodes)) if x.strip()]
            return f"markering “{e.get('tekst', '')}”" + (f" ({', '.join(delen)})" if delen else "")
        return f"markering {id_}" + ("" if a.get("bestaat", True) else " (bestaat niet meer)")
    if soort == "werkgebied":
        return "het werkgebied"
    if soort == "stap":
        st = next(({**st, "sid": sc["sid"]} for sc in data.get("scenarios") or []
                   for st in sc["inhoud"].get("stappen") or [] if st.get("id") == id_), None)
        return open_punt_store.stap_label(st) if st else f"stap {id_} (bestaat niet meer)"
    naam = next((r["naam"] for r in data.get("regels") or [] if r["id"] == id_), "")
    return (f"geval “{a['geval']}” van " if soort == "geval" else "") + (f"regel “{naam}”" if naam else f"regel {id_}") + (
        "" if a.get("bestaat", True) else " (bestaat niet meer)")


def _onderbouwing(drager: dict) -> list[OpenPuntOnderbouwing]:
    """De onderbouwing van een lezing of punt (G12) voor het rapport."""
    return [OpenPuntOnderbouwing(soort=x["soort"], vindplaats=x["vindplaats"], duiding=x.get("duiding") or "",
                                 instantie=x.get("instantie") or "", onherroepelijk=x.get("onherroepelijk") or "",
                                 passage=x.get("passage") or "", door=x.get("door") or "")
            for x in drager.get("onderbouwing") or []]


def _open_punt(p: dict, aanhaking: Callable[[dict], str], bron: Callable[[str], str]) -> OpenPunt:
    """Eén open punt voor het rapport en de oplevering; `aanhaking` en `bron` maken waar het aan hangt leesbaar."""
    i, k = p["inhoud"], p.get("keuze") or {}
    return OpenPunt(
        soort_naam=p["soort_naam"], status=p["status"], vraag=i["vraag"],
        hangt_aan=[aanhaking(a) for a in i["hangt_aan"]],
        lezingen=[OpenPuntLezing(label=x["label"], omschrijving=x["omschrijving"],
                                 grondslag=[g.get("label") or (bron(g["id"]) if g["soort"] == "bron" else g["id"])
                                            for g in x.get("grondslag") or []],
                                 onderbouwing=_onderbouwing(x)) for x in i.get("lezingen") or []],
        onderbouwing=_onderbouwing(i),
        gekozen=k.get("gekozen", ""), motivering=k.get("motivering", ""), methode=k.get("methode", ""),
        door=k.get("door", ""), toelichting=i.get("toelichting", ""), geadresseerde=k.get("geadresseerde", ""),
        vorm=k.get("vorm", ""),
        te_toetsen=[OpenPuntToets(**{f: t.get(f) for f in ("bronsoort", "omschrijving", "getoetst", "uitkomst")
                                     if t.get(f) is not None}) for t in i.get("te_toetsen") or []])


def _open_punten(data: dict, nodes: dict[str, dict]) -> list[OpenPunt]:
    return [_open_punt(p, lambda a: _aanhaking(a, data, nodes), lambda iri: _vindplaats(iri, nodes))
            for p in data.get("open_punten") or []]


def _afleidingsregels(data: dict) -> list[Afleidingsregel]:
    """Hoofdstuk 8 (G3): elke regel met zijn status, de afgeleide regeltekst, de dragers en de voorbeelden."""
    uit = []
    for r in data.get("regels") or []:
        uit.append(Afleidingsregel(
            naam=r["naam"] or r["id"], uitvoer=r.get("uitvoer") or "", status=r["status"],
            regeltekst=(r.get("regeltekst") or {}).get("tekst", ""),
            dragers=[RegelDrager(rol=d["rol"], geval=d.get("geval") or "", tekst=d.get("tekst") or "",
                                 klasse=d.get("klasse") or "", vindplaats=d.get("vindplaats") or "",
                                 beoordeling=d.get("beoordeling") or "open")
                     for d in map(regel_store.smalle_drager, r.get("dragers") or [])],
            voorbeelden=[RegelVoorbeeld(nr=v["nr"], geval=v.get("geval") or "", invoer=v.get("invoer") or "",
                                        uitkomst=v.get("uitvoer") or "", oordeel=v.get("oordeel") or "open",
                                        reden=v.get("toelichting") or "")
                         for v in regel_store.smalle_voorbeelden(r)],
            gaten=[g.get("tekst", "") for g in r.get("gaten") or []],
            open_punten=(r.get("open_punten") or {}).get("open", 0), open_punten_totaal=(r.get("open_punten") or {}).get("totaal", 0),
            geaccordeerd_door=(r.get("geaccordeerd_door") or "") if r["status"].startswith("geaccordeerd") else ""))
    return uit


def _scenario_verwijzing(soort: str, id_: str, data: dict, nodes: dict[str, dict]) -> str:
    """Een begrip, markering of bronselectie uit een scenario, leesbaar; wat er niet meer is, zegt dat."""
    if soort == "begrip":
        b = next((b for b in data["begrippen"] if b["id"] == id_), None)
        return f"begrip “{b['inhoud']['naam']}”" if b else f"begrip {id_} (bestaat niet meer)"
    if soort == "bronselectie":
        sel = next((x for x in data["werkgebied"]["bronnen"] if x["id"] == id_), None)
        return _vindplaats(sel["bron_iri"], nodes) if sel else f"bron {id_} (niet meer geselecteerd)"
    return _aanhaking({"soort": "markering", "id": id_}, data, nodes)


def _scenario_betrekking(rb: dict, data: dict, nodes: dict[str, dict]) -> ScenarioBetrekking:
    v = rb.get("verwijzing")
    tekst = rb.get("tekst") or ""
    if v:
        label = _scenario_verwijzing(v["soort"], v["id"], data, nodes)
        if v.get("voorstel"):  # fase 5c: de markering is nog een voorstel van de keten, niet beoordeeld
            label += ", nog een voorstel"
        tekst = f"{tekst} ({label})" if tekst else label
    return ScenarioBetrekking(tekst=tekst, stand=rb.get("stand") or ("geanalyseerd" if v else "nog_niet_geanalyseerd"),
                              bronnen=[_scenario_verwijzing(b["soort"], b["id"], data, nodes) for b in rb.get("bronnen") or []])


def _rechtsfeit(f: dict | None, data: dict, nodes: dict[str, dict]) -> str:
    if not f:
        return ""
    return "; ".join(_scenario_verwijzing(s, f[k], data, nodes)
                     for s, k in (("markering", "markering_id"), ("begrip", "begrip_id")) if f.get(k))


def _scenarios(data: dict, nodes: dict[str, dict]) -> list[Scenario]:
    deelvragen = _deelvraagnamen(data)
    voorbeelden = {v["id"]: (n, v["tekst"]) for n, v in enumerate(data["werkgebied"].get("praktijkvoorbeelden") or [], start=1)}
    uit = []
    for sc in data.get("scenarios") or []:
        i = sc["inhoud"]
        rs = i.get("rechtssubject") or {}
        pv = voorbeelden.get(i.get("praktijkvoorbeeld_id", ""))
        uit.append(Scenario(
            sid=sc["sid"], naam=sc["naam"], happy=sc["happy"], variant_van=sc.get("variant_van_sid") or "",
            afwijking=i.get("afwijking") or "", status=sc["status"], toelichting=i.get("toelichting") or "",
            rechtssubject=", ".join(filter(None, [rs.get("rol"), rs.get("naam") and f"bijvoorbeeld {rs['naam']}"])),
            praktijkvoorbeeld=f"{pv[0]}. {pv[1]}" if pv else "", door="lex" if sc.get("herkomst") == "lex" else "analist",
            stappen=[ScenarioStap(
                nr=st["nr"], gebeurtenis=st["gebeurtenis"], moment=st.get("moment") or "", soort=st.get("soort") or "",
                rechtsfeit=_rechtsfeit(st.get("rechtsfeit"), data, nodes),
                voor=[_scenario_betrekking(x, data, nodes) for x in st.get("toestand_voor") or []],
                na=[_scenario_betrekking(x, data, nodes) for x in st.get("toestand_na") or []],
                gevolgen=[ScenarioGevolg(effect=g["effect"], betrekking=_scenario_betrekking(g["rechtsbetrekking"], data, nodes),
                                         grondslag=f"relatie {g['grondslag']['relatie_id']}" if g.get("grondslag") else "")
                          for g in st.get("rechtsgevolgen") or []],
                bronnen=[_scenario_verwijzing(b["soort"], b["id"], data, nodes) for b in st.get("bronnen") or []],
                buiten=scenario_store.buiten_tekst(st), toelichting=st.get("toelichting") or "",
                deelvragen=[deelvragen[x] for x in st.get("deelvragen") or [] if x in deelvragen])
                for st in i.get("stappen") or []],
            naspeling=_naspeling_zin(sc.get("naspeling")),
            signalen=[x["melding"] for x in (sc.get("signalen") or {}).get("open") or []]))
    return uit


def _naspeling_zin(n: dict | None) -> str:
    """De laatste naspeling in één zin (G10e): "Nagespeeld op revisie 3 (7 december 2026, 14:03): 4 klopt, 1 klopt niet"."""
    if not n:
        return ""
    t = n["telling"]
    delen = [f"{t['klopt']} klopt", f"{t['klopt_niet']} klopt niet"] + ([f"{t['onduidelijk']} onduidelijk"] if t["onduidelijk"] else [])
    if n.get("afgerond"):
        zin = f"Nagespeeld op revisie {n['scenario_revisie']} ({datum_tijd(n['afgerond'])}): {', '.join(delen)}."
    else:
        zin = f"Naspelen begonnen op revisie {n['scenario_revisie']} ({datum_tijd(n['begonnen'])}); {meervoud(t['open'], 'stap', 'stappen')} nog open."
    return zin + (" Het scenario veranderde daarna: opnieuw naspelen." if n.get("opnieuw_naspelen") else "")


def _eigen_documenten(data: dict) -> list[GedeeldDocument] | None:
    docs = data.get("eigen_documenten")
    if docs is None:
        return None
    return [GedeeldDocument(id=d["id"], titel=d.get("titel") or "", bestandsnaam=d.get("bestandsnaam") or "",
                            sha256=d.get("sha256") or "", geupload_op=d.get("geupload_op") or "",
                            gedeeld_door=d.get("gedeeld_door") or "", verwijderd_op=d.get("verwijderd_op") or "",
                            citaten=[DocumentCitaat(vindplaats=c["vindplaats"], plek=c["plek"], tekst=c["tekst"])
                                     for c in d.get("citaten") or []]) for d in docs]


def bouw_rapport(data: dict, verklaringen: dict) -> Rapport:
    """Het gestructureerde rapport: alles wat een uitvoervorm mag tonen, en niets anders."""
    nodes = _nodes(data)
    r = Rapport(stand=Stand(op=data["export"]["op"], door=data["export"]["actor"]), document=_document(data),
                voorblad=_voorblad(data, nodes), samenvatting=_kerncijfers(data),
                dossier=_dossier(data), deelvragen=_deelvragen(data, nodes), scenarios=_scenarios(data, nodes), afbakening=_afbakening(data),
                wettekst=_wettekst(data, nodes, verklaringen),
                begrippen=_begrippen(data, nodes), afleidingsregels=_afleidingsregels(data), open_punten=_open_punten(data, nodes),
                verantwoording=_verantwoording(data, nodes), eigen_documenten=_eigen_documenten(data))
    return r.model_copy(update={"document": r.document.model_copy(update={"inhoud_hash": inhoud_hash(r)})})


def regels(data: dict, verklaringen: dict) -> list[Regel]:
    """De regels van het rapport, langs de JSON: elke uitvoer ziet alleen wat in het document staat."""
    return rapport_regels(Rapport.model_validate_json(bouw_rapport(data, verklaringen).model_dump_json()))


def json_export(data: dict, verklaringen: dict) -> bytes:
    """Het document zelf (ADR-009): wat PDF en Markdown tonen, machineleesbaar, met `schema_naam` en `versie`."""
    return bouw_rapport(data, verklaringen).model_dump_json(indent=2).encode()


def markdown_export(data: dict, verklaringen: dict) -> bytes:
    return markdown_opmaak.markdown(regels(data, verklaringen)).encode()


def pdf_export(data: dict, verklaringen: dict) -> bytes:
    naam = data["werkgebied"]["naam"]
    wg = data["werkgebied"]
    concept = " · concept" if wg["status"] != "afgerond" else ""
    rapport = Rapport.model_validate_json(bouw_rapport(data, verklaringen).model_dump_json())
    voet = (f"Werkgebiedrapport{concept} · revisie {wg['revisie']} · inhoud {kort(rapport.document.inhoud_hash)} · "
            f"stand van {datum(data['export']['op'])}")
    return pdf_opmaak.render(rapport_regels(rapport), titel=naam, voet=voet,
                             onderwerp="Wetsanalyse – rapport van het werkgebied", auteur=data["export"]["actor"],
                             trefwoorden=", ".join(sorted({bwb_van(s) for s in wg["bronnen"]})))


# --- De oplevering per geadresseerde (G2) ---------------------------------------------------------------------------

async def oplevering(werkgebied_id: str, geadresseerde: str, actor: str) -> Oplevering:
    """De besloten open punten voor het beleid of de wetgever, zonder graaf: waar een punt aan hangt komt uit Postgres
    (`open_punt_store.aanhaking_labels`), een bron krijgt haar plek uit de IRI. Wat nog open staat, wordt geteld."""
    wg = await werkgebied_store.haal(werkgebied_id)
    punten = await open_punt_store.lijst(werkgebied_id, geadresseerde=geadresseerde)
    besloten = [p for p in punten if p["status"] != "open"]
    labels = await open_punt_store.aanhaking_labels(werkgebied_id, besloten)

    def aanhaking(a: dict) -> str:
        return labels.get((a["soort"], a["id"], a.get("geval", ""))) or f"{a['soort']} {a['id']}"
    return Oplevering(werkgebied_id=werkgebied_id, werkgebied=wg["naam"], geadresseerde=geadresseerde,
                      stand=Stand(op=db.utcnow().isoformat(), door=actor),
                      punten=[_open_punt(p, aanhaking, lambda iri: plek_label(iri) or iri) for p in besloten],
                      nog_open=len(punten) - len(besloten))


def oplevering_bestandsnaam(o: Oplevering, extensie: str) -> str:
    naam = unicodedata.normalize("NFKD", o.werkgebied).encode("ascii", "ignore").decode()
    naam = re.sub(r"[^a-z0-9]+", "-", naam.lower()).strip("-")[:60].rstrip("-")
    return met_tijd(f"open-punten-{o.geadresseerde}-{naam or o.werkgebied_id}", extensie, o.stand.op)


def oplevering_export(o: Oplevering, formaat: str) -> bytes:
    if formaat == "json":
        return o.model_dump_json(indent=2).encode()
    regels_ = oplevering_regels(o)
    if formaat == "md":
        return markdown_opmaak.markdown(regels_).encode()
    return pdf_opmaak.render(regels_, titel=o.werkgebied, voet=f"Open punten · voor {o.geadresseerde} · stand van {datum(o.stand.op)}",
                             onderwerp="Wetsanalyse – open punten per geadresseerde", auteur=o.stand.door)
