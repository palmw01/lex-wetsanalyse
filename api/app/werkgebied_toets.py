"""De werkgebiedtoets (G5, `docs/architectuur/plan-methode-gaten-fase3.md` §5): de methodecontroles als één toets per
werkgebied, langs de tien aspecten van de kwaliteitsrubriek (`.claude/skills/wetsanalyse/references/kwaliteit.md`).

- **Per aspect een oordeel** (`OORDELEN`): `voldoende`, `tekort`, `niet_beoordeelbaar` of `niet_van_toepassing`, met de
  items eronder (elk met het object waar het over gaat, zodat de werkplek ernaar linkt) en wat ter informatie telt.
- **Alleen bestaande functies** (risico *Twee keer dezelfde regel*): de toets roept de controles van de stores aan en telt
  hun uitkomst. Ontbrak er een, dan staat ze bij haar object (`begrip_store.waardebereik_onbekend`,
  `open_punt_store.lezing_zonder_grondslag`), niet hier.
- **Wat een model zou vragen, oordeelt de code niet**: *Grammatica* en *Interpretatie* zijn altijd `niet_beoordeelbaar`,
  "beoordeelt de jurist"; wat de code wel ziet, staat als items eronder.
- **Een voorbeeld hoort bij een begrip**: zonder voorbeeld is een begrip een tekort op *Begrippen*. Sinds 15 dec 2026
  (besluit gebruiker) houdt de poort het accorderen dan ook tegen; een begrip dat eerder zonder voorbeeld geaccordeerd
  werd, noemt de toets apart. Een gevalideerd begrip (3a) is informatie, geen tekort.
- **`niet_van_toepassing`**: een aspect zonder objecten (geen regels, geen scenario's en geen praktijkvoorbeelden, …).
- **Nooit stil voldoende**: een bron die niet te lezen was, maakt van een voldoende een `niet_beoordeelbaar`.
- **Afgeleid, niet opgeslagen** (K4). De graaf wordt gelezen via de cache van de leesroutes (`werkgebieden.lees_bron`); het
  rekenwerk van de diagrammen per bepaling draait in een thread (`annotatie_v2.sluitendheid_per_bepaling`), in één ronde
  over de bepalingen van de bronselectie.

Lex start hier niets en leest het niet (geen regel in `agent_toegang.TOEGESTAAN`). `tests/poort/test_toets_rubriek.py`
houdt `ASPECTEN` gelijk met de rubriek.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends

from . import (begrip_store, bronselectie, db, open_punt_store, regel_store, scenario_controle, scenario_store,
               werkgebied_herleiding, werkgebied_store)
from .auth import require_client
from .begrip_onderhoud_store import herbeoordelingen
from .routers.auth import actieve_userid
from .werkgebied_inventaris import Resolver
from .werkgebied_werkvoorraad import eenheden, met_deelvraagrol
from .werkgebied_rapport import meervoud

log = logging.getLogger(__name__)

router = APIRouter(prefix="/werkgebieden/{werkgebied_id}", tags=["toets"], dependencies=[Depends(require_client)])

SCHEMA = "toets-v1"
OORDELEN = ("voldoende", "tekort", "niet_beoordeelbaar", "niet_van_toepassing")
#: De tien aspecten van de rubriek, in haar volgorde: (sleutel, naam, wat de code toetst). De vormtest leest de namen.
ASPECTEN: tuple[tuple[str, str, str], ...] = (
    ("bronintegriteit", "Bronintegriteit",
     "Elk resultaat rust op een bepaling, en geen dragende passage veranderde zonder herbeoordeling."),
    ("grammatica", "Grammatica",
     "Materiële scope, negatie, antecedenten en opsommingen: dat leest de code niet."),
    ("jas", "JAS", "Elke bepaling om te analyseren is geannoteerd en beoordeeld."),
    ("samenhang", "Samenhang", "Het diagram van elke geannoteerde bepaling sluit, of de gaten zijn besloten."),
    ("interpretatie", "Interpretatie", "Elk open punt heeft een besluit, en een gekozen lezing rust op een grondslag."),
    ("dekking", "Dekking", "Elke deelvraag heeft een bron en een stap, en elke stap een deelvraag."),
    ("begrippen", "Begrippen", "Elk begrip geaccordeerd, zonder aandachtspunt, met een waardebereik waar dat hoort, en niet alleen op "
     "een contextbron."),
    ("afleidingsregels", "Afleidingsregels", "Elke regel kan door de poort, zonder gaten en met voorbeelden binnen het "
     "waardebereik."),
    ("praktijkvoorbeelden", "Praktijkvoorbeelden", "Een happy scenario; elk rechtsfeit met een bron en een gevolg; elk "
     "scenario nagespeeld op zijn laatste versie, zonder open signalen."),
    ("reviewbaarheid", "Reviewbaarheid", "Elk open punt heeft een vervolgstap, ontbrekend uitvoeringsbeleid is "
     "gesignaleerd, en elk besluit zegt wie en wanneer."),
)
DOOR_DE_JURIST = ("grammatica", "interpretatie")
_WEG_REGEL = ("afgewezen", "vervangen")


def _item(label: str, punten: list[str], soort: str, id_: str, **extra: str) -> dict:
    return {"label": label, "punten": punten, "object": {"soort": soort, "id": id_, **extra}}


def _aspect(sleutel: str, items: list[dict], *, van_toepassing: bool = True, informatie: list[str] | None = None,
            volledig: bool = True, onvolledig: str = "") -> dict:
    """Het oordeel uit de items: geen objecten = niet van toepassing, items = tekort, anders voldoende. Een aspect van de
    jurist is altijd niet beoordeelbaar; een onvolledige lezing maakt een voldoende niet beoordeelbaar."""
    naam, toetst = next((n, t) for s, n, t in ASPECTEN if s == sleutel)
    if sleutel in DOOR_DE_JURIST:
        oordeel, zin = "niet_beoordeelbaar", "Beoordeelt de jurist." + (
            f" De code ziet {len(items)} {'punt' if len(items) == 1 else 'punten'}." if items else "")
    elif not van_toepassing:
        oordeel, zin = "niet_van_toepassing", "Er is hier niets om te toetsen."
    elif items:
        oordeel, zin = "tekort", f"{len(items)} {'item vraagt' if len(items) == 1 else 'items vragen'} aandacht."
    elif not volledig:
        oordeel, zin = "niet_beoordeelbaar", onvolledig or "Niet alles was te lezen."
    else:
        oordeel, zin = "voldoende", "In orde."
    info = list(informatie or [])
    if not volledig and onvolledig and oordeel != "niet_beoordeelbaar":
        info.append(onvolledig)
    return {"sleutel": sleutel, "aspect": naam, "toetst": toetst, "oordeel": oordeel, "zin": zin,
            "door_jurist": sleutel in DOOR_DE_JURIST, "items": items, "informatie": info}


# --- de aspecten --------------------------------------------------------------------------------------------------------

def _bronintegriteit(herleiding: dict, herb: dict | None) -> dict:
    items = [_item(r["label"], ["Rust op geen bepaling."], r["soort"], r["id"],
                   **({"scenario_id": r["scenario_id"]} if r.get("scenario_id") else {}))
             for gr in herleiding["groepen"] for r in gr["rijen"] if r["zonder_bron"]]
    for b in (herb or {}).get("begrippen", []):
        punten = [reden for k in b["koppelingen"] for reden in k["redenen"]]
        punten += [x["reden"] for x in b.get("relaties", []) if x.get("reden")]
        if punten:
            items.append(_item(b["naam"], punten, "begrip", b["begrip_id"]))
    volledig = herb is not None and herb.get("volledig", True)
    return _aspect("bronintegriteit", items, van_toepassing=bool(herleiding["telling"]["rijen"]),
                   informatie=[f"{herleiding['telling']['rijen']} resultaten herleid, "
                               f"{herleiding['telling']['zonder_bron']} zonder bron."],
                   volledig=volledig, onvolledig="De wettekst van een bron was niet te lezen: de herbeoordeling is niet "
                                                 "compleet.")


def _jas(voorraad: dict | None, analyse: int) -> dict:
    if voorraad is None:
        return _aspect("jas", [], volledig=False, onvolledig="De bronnen waren niet te lezen.")
    items = []
    per_stand: dict[str, int] = {}
    for e in voorraad["eenheden"]:
        st = e["stand"]
        per_stand[st["status"]] = per_stand.get(st["status"], 0) + 1
        if st["status"] == "nieuw":
            items.append(_item(e["label"], ["Nog niet geannoteerd."], "bepaling", e["bron_iri"]))
        elif st["status"] == "te_beoordelen":
            n = st["te_beoordelen"]
            items.append(_item(e["label"], [f"{n} {'markering is' if n == 1 else 'markeringen zijn'} nog niet beoordeeld."],
                               "bepaling", e["bron_iri"]))
    info = [", ".join(f"{n} {st.replace('_', ' ')}" for st, n in sorted(per_stand.items()))] if per_stand else []
    return _aspect("jas", items, van_toepassing=analyse > 0, informatie=info, volledig=not voorraad["open_punten"],
                   onvolledig="Niet elke bron om te analyseren was te lezen: " + "; ".join(voorraad["open_punten"])
                   if voorraad["open_punten"] else "")


def _samenhang(voorraad: dict | None, maat: dict[str, dict]) -> dict:
    if voorraad is None:
        return _aspect("samenhang", [], volledig=False, onvolledig="De bronnen waren niet te lezen.")
    labels = {e["bron_iri"]: e["label"] for e in voorraad["eenheden"]}
    items = []
    besloten = 0
    for iri, s in maat.items():
        besloten += len(s["besloten"])
        if s["sluitend"]:
            continue
        punten = []
        if s["gaten"]:
            punten.append(f"{len(s['gaten'])} {'gat' if len(s['gaten']) == 1 else 'gaten'} in het diagram: "
                          + ", ".join(sorted({g.get('label') or g.get('rol', '') for g in s["gaten"]})) + ".")
        if s["los"]:
            punten.append(f"{len(s['los'])} {'markering staat' if len(s['los']) == 1 else 'markeringen staan'} los.")
        items.append(_item(labels.get(iri, iri), punten, "bepaling", iri))
    info = [f"{len(maat)} bepalingen met markeringen, {len(maat) - len(items)} sluitend."] if maat else []
    if besloten:
        info.append(f"{besloten} {'gat is' if besloten == 1 else 'gaten zijn'} door de jurist besloten.")
    return _aspect("samenhang", items, van_toepassing=bool(maat), informatie=info)


def _interpretatie(punten: list[dict]) -> dict:
    items = []
    for p in punten:
        vraag = p["inhoud"].get("vraag", "")
        if p["status"] == "open":
            items.append(_item(vraag, [f"{p['soort_naam']}: nog niet besloten."], "open_punt", p["id"]))
        elif (gekozen := open_punt_store.lezing_zonder_grondslag(p["inhoud"], p["keuze"])):
            items.append(_item(vraag, [f"Lezing {gekozen} is gekozen, maar rust op geen grondslag."], "open_punt", p["id"]))
    besloten = sum(p["status"] != "open" for p in punten)
    return _aspect("interpretatie", items, informatie=[f"{besloten} van {len(punten)} open punten besloten."] if punten else [])


def _dekking(overzicht: dict | None, controle: dict) -> dict:
    items = []
    if overzicht is not None:
        for v in overzicht["deelvragen"]:
            if v["beoordelen"]["redenen"]:
                soort, id_ = ("werkgebied", overzicht["werkgebied_id"]) if overzicht["modus"] == "analysevraag" \
                    else ("deelvraag", v["id"])
                items.append(_item(v["vraag"], v["beoordelen"]["redenen"], soort, id_))
    items += [_item(d["vraag"], ["Hoort bij geen stap van een scenario" + (": de stap verdween." if d["stap_verdwenen"]
                                                                          else ".")], "deelvraag", d["id"])
              for d in controle["deelvragen_zonder_stap"]]
    items += [_item(f"{s['nr']} {s['gebeurtenis']}".strip(), ["Deze stap hoort bij geen deelvraag."], "stap", s["id"],
                    scenario_id=s["scenario_id"]) for s in controle["stappen_zonder_deelvraag"]]
    return _aspect("dekking", items, volledig=overzicht is not None, onvolledig="De bronselectie was niet te lezen.")


def _begrippen(begrippen: list[dict], herleiding: dict) -> dict:
    context = {r["id"]: r["rust_op_contextbron"] for gr in herleiding["groepen"] if gr["soort"] == "begrip"
               for r in gr["rijen"] if r["rust_op_contextbron"]}
    items = []
    actief = [b for b in begrippen if b["status"] != "vervangen"]
    for b in actief:
        punten = list(b["aandachtspunten"])
        if b["status"] != "geaccordeerd":
            # Een concept is niet af, ook als niets anders ontbreekt; de poort zegt wat accorderen nog tegenhoudt.
            punten.insert(0, "Nog een concept: " + ("; ".join(b["accorderen"]["redenen"]).rstrip(".") + "."
                                                    if b["accorderen"]["redenen"] else "accordeer het begrip."))
        elif not b["inhoud"].get("voorbeelden"):
            punten.append("Er is nog geen voorbeeld.")
        if begrip_store.waardebereik_onbekend(b["inhoud"], (b.get("klasse") or {}).get("klasse", "")):
            punten.append("Het waardebereik is nog niet vastgelegd.")
        if b["id"] in context:
            punten.append("Rust alleen op een contextbron: " + ", ".join(context[b["id"]]) + ".")
        if punten:
            items.append(_item(b["inhoud"].get("naam") or b["id"], punten, "begrip", b["id"]))
    geacc = [b for b in actief if b["status"] == "geaccordeerd"]
    info = [f"{len(geacc)} van {len(actief)} begrippen geaccordeerd, waarvan "
            f"{sum(bool(b.get('validatie')) for b in geacc)} gevalideerd."] if actief else []
    return _aspect("begrippen", items, van_toepassing=bool(actief), informatie=info)


def _afleidingsregels(regels: list[dict]) -> dict:
    actief = [r for r in regels if r["status"] not in _WEG_REGEL]
    items = []
    for r in actief:
        punten = [*(x["melding"] for x in r["poort"]["redenen"]), *(g["tekst"] for g in r["gaten"]),
                  *regel_store._waarden_buiten_bereik(r["inhoud"].get("voorbeelden", []), r["begrippen"])]
        if punten:
            items.append(_item(r["naam"] or r["id"], punten, "regel", r["id"]))
    geacc = sum(r["status"].startswith("geaccordeerd") for r in actief)
    return _aspect("afleidingsregels", items, van_toepassing=bool(actief),
                   informatie=[f"{geacc} van {len(actief)} regels geaccordeerd."] if actief else [])


def _praktijkvoorbeelden(wg: dict, scenarios: list[dict], controle: dict) -> dict:
    items = []
    if not scenarios and wg.get("praktijkvoorbeelden"):
        items.append(_item(wg["naam"], ["Er is nog geen juridisch scenario bij de praktijkvoorbeelden."], "werkgebied",
                           wg["id"]))
    if controle["scenarios_zonder_happy"]:
        items.append(_item(wg["naam"], ["Geen scenario is het happy scenario."], "werkgebied", wg["id"]))
    o = controle["onderbouwing"]
    for sleutel, tekst in (("rechtsfeiten_zonder_bron", "Het rechtsfeit heeft geen bron."),
                           ("rechtsbetrekkingen_zonder_bron", "Een rechtsbetrekking in een toestand heeft geen bron."),
                           ("rechtsfeiten_zonder_gevolg", "Het rechtsfeit heeft geen rechtsgevolg.")):
        for s in o[sleutel]:
            items.append(_item(f"{s['nr']} {s['gebeurtenis']}".strip(), [tekst], "stap", s["id"],
                               scenario_id=s["scenario_id"]))
    for sc in scenarios:
        punten = []
        n = sc.get("naspeling")
        if n is None:
            punten.append("Nog niet nagespeeld.")
        else:
            if not n["afgerond"]:
                punten.append(f"De naspeling is niet af: {meervoud(n['telling']['open'], 'stap', 'stappen')} zonder oordeel.")
            if n["telling"].get("klopt_niet"):
                k = n["telling"]["klopt_niet"]
                punten.append(f"Bij het naspelen {'klopte 1 stap' if k == 1 else f'klopten {k} stappen'} niet.")
            if n["opnieuw_naspelen"]:
                punten.append("Het scenario veranderde na de naspeling: speel het opnieuw na.")
        # *Opnieuw naspelen* staat al hierboven, uit de naspeling zelf.
        punten += [s["melding"] for s in sc["signalen"]["open"]
                   if getattr(s.get("soort"), "value", s.get("soort")) != "opnieuw_naspelen"]
        if punten:
            items.append(_item(f"{sc['sid']} {sc['naam']}".strip(), punten, "scenario", sc["id"]))
    return _aspect("praktijkvoorbeelden", items,
                   van_toepassing=bool(scenarios or wg.get("praktijkvoorbeelden")),
                   informatie=[f"{len(scenarios)} {'scenario' if len(scenarios) == 1 else 'scenario’s'}."] if scenarios
                   else [])


def _reviewbaarheid(punten: list[dict]) -> dict:
    items = []
    for p in punten:
        vraag, keuze = p["inhoud"].get("vraag", ""), p["keuze"] or {}
        if p["soort"] == "ontbrekend_uitvoeringsbeleid" and p["status"] == "open":
            items.append(_item(vraag, ["Ontbrekend uitvoeringsbeleid, nog niet gesignaleerd aan "
                                       f"{p['geadresseerde']}."], "open_punt", p["id"]))
        elif open_punt_store.zonder_vervolgstap(p["soort"], p["status"], p["inhoud"]):
            items.append(_item(vraag, ["Nog open, zonder vervolgstap: zeg wat er getoetst moet worden."], "open_punt",
                               p["id"]))
        elif p["status"] != "open" and not (keuze.get("door") and keuze.get("op")):
            items.append(_item(vraag, ["Het besluit zegt niet wie het nam of wanneer."], "open_punt", p["id"]))
    return _aspect("reviewbaarheid", items, van_toepassing=bool(punten))


# --- het geheel ---------------------------------------------------------------------------------------------------------

async def _of_niets(naam: str, aanroep) -> Any:
    """Een lezing die van de graaf of een bron afhangt: mislukt ze, dan staat dat bij het aspect, niet een 500 voor alles."""
    try:
        return await aanroep
    except Exception:  # noqa: BLE001 – de toets moet blijven staan; het aspect zegt dat het niet te lezen was
        log.warning("werkgebiedtoets: %s niet te lezen", naam, exc_info=True)
        return None


def samenvatting(aspecten: list[dict]) -> dict:
    tel = {o: sum(a["oordeel"] == o for a in aspecten) for o in OORDELEN}
    delen = [f"{tel['voldoende']} voldoende", f"{tel['tekort']} tekort",
             f"{tel['niet_beoordeelbaar']} door de jurist"]
    if tel["niet_van_toepassing"]:
        delen.append(f"{tel['niet_van_toepassing']} niet van toepassing")
    return {**tel, "tekst": ", ".join(delen),
            "toelichting": "De toets telt alleen wat de code kan zien. Een voldoende zegt niet dat het dossier goed is: "
                           "Grammatica en Interpretatie beoordeelt de jurist."}


async def toets(werkgebied_id: str, resolve: Resolver) -> dict:
    """De werkgebiedtoets: per aspect van de rubriek een oordeel met de items. `resolve` is de bronlezer van de
    leesroutes (`werkgebieden.lees_bron`)."""
    from .annotatie_v2 import sluitendheid_per_bepaling
    wg = await werkgebied_store.haal(werkgebied_id)
    herleiding = await werkgebied_herleiding.herleiding(werkgebied_id, "soort")
    selecties = met_deelvraagrol(wg["bronnen"], wg["deelvragen"])
    voorraad = await _of_niets("eenheden", eenheden(selecties, resolve))
    maat = await _of_niets("sluitendheid", sluitendheid_per_bepaling(
        {e["bron_iri"]: e["_markeringen"] for e in voorraad["eenheden"]})) if voorraad else None
    herb = await _of_niets("herbeoordelingen", herbeoordelingen(wg, resolve))
    punten = await open_punt_store.lijst(werkgebied_id)
    overzicht = await _of_niets("bronselectie", bronselectie.overzicht(werkgebied_id))
    controle = await scenario_controle.controle(werkgebied_id)
    scenarios = await scenario_store.lijst(werkgebied_id)
    begrippen = await begrip_store.lijst(werkgebied_id)
    regels = await regel_store.lijst(werkgebied_id)
    aspecten = [
        _bronintegriteit(herleiding, herb),
        _aspect("grammatica", []),
        _jas(voorraad, sum(s["rol"] == "analyseren" for s in selecties)),
        _samenhang(voorraad, maat or {}) if maat is not None or voorraad is None else
        _aspect("samenhang", [], volledig=False, onvolledig="De diagrammen waren niet te berekenen."),
        _interpretatie(punten),
        _dekking(overzicht, controle),
        _begrippen(begrippen, herleiding),
        _afleidingsregels(regels),
        _praktijkvoorbeelden(wg, scenarios, controle),
        _reviewbaarheid(punten),
    ]
    return {"schema": SCHEMA, "werkgebied_id": werkgebied_id, "werkgebied": wg["naam"], "revisie": wg["revisie"],
            "op": db.utcnow().isoformat(), "samenvatting": samenvatting(aspecten),
            "zonder_bron": herleiding["telling"]["zonder_bron"], "aspecten": aspecten}


@router.get("/toets")
async def get_toets(werkgebied_id: str, actor: str = Depends(actieve_userid)):
    """De werkgebiedtoets (G5): per aspect van de kwaliteitsrubriek wat af is. Alleen lezen; Lex start hier niets."""
    from .werkgebieden import lees_bron
    return await toets(werkgebied_id, lees_bron)
