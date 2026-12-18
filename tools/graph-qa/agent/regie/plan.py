"""Het plan van een regie (ADR-012), in code: wat er per deelvraag te doen is, uit de stand bij de api.

Zuiver: geen api, geen graaf, geen model. De regisseur leest de stand en geeft hem hier aan; dezelfde stand geeft
hetzelfde plan, met hetzelfde `plan_id`. Dat id is wat de jurist bevestigt: een plan dat intussen veranderde, start
niet.

De opdrachten:

- **`bronnen`**: één taak per deelvraag die nog niet klaar is, in de volgorde van de deelvragen. Zonder deelvragen
  is er één taak voor de analysevraag. Het zoeken in de graaf kost geen tokens; de modelstap die daarna per
  deelvraag kiest (`deelvraag_keuze`) wel. Een schatting heeft het plan daarvoor niet.
- **`annoteren`**: de werkvoorraad (status *nieuw*, rol *analyseren*), verdeeld zonder overlap. Elke bepaling hoort
  bij de eerste deelvraag waaronder ze valt; zo werken nooit twee kinderen aan dezelfde. Samen hoogstens `PLAFOND`.
  Past de bovenkant van de schatting niet in het budget dat resteert, dan krimpt het plan tot het past.

- **`begrippen`** en **`regels`** (G11): één taak die de begrippen- of de regels-agent start (`begrippen_voorstellen`,
  `regels_voorstellen`), in code en zonder model; de jurist accordeert.
- **`begrippen_uitwerken`**: één taak per begrip dat nog niet af is (geen definitie, uitleg, eigen toelichting of
  voorbeeld), elk een kind dat het begrip volledig uitwerkt (`begrip_uitwerken`). Samen hoogstens `PLAFOND_BEGRIPPEN`;
  past de bovenkant van de schatting niet in het budget, dan krimpt het plan tot het past. Wat het kind oplevert, is een
  voorstel per veld op de begripskaart; accorderen doet de jurist.

Langs het scenario (G11, `werkvolgorde.py`) krijgt een plan de fase en de eenheid (`stap`): bronnen en annoteren dan alleen
voor de deelvragen van die stap (`deelvragen=`). Zonder stap is het plan precies wat het was, met hetzelfde `plan_id`.

Wat niet in het plan komt, staat in `buiten`, met de reden. Er valt niets stil weg.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, replace
from typing import Any, Literal

from bronmodel.begrip import eigen_toelichting

Opdracht = Literal["bronnen", "annoteren", "begrippen", "regels", "begrippen_uitwerken"]
#: De kop van een taak per opdracht.
OPDRACHT_KOP = {"bronnen": "Bronnen", "annoteren": "Annoteren", "begrippen": "Begrippen", "regels": "Regels",
                "begrippen_uitwerken": "Uitwerken"}
#: De actie en vraag van het kind bij een taak van een taakagent (G11): dezelfde klik als de suggestie in de werkplek.
TAAKAGENT_ACTIE = {"begrippen": ("begrippen_voorstellen", "Stel begrippen voor uit de annotaties"),
                   "regels": ("regels_voorstellen", "Stel regels voor uit het regelskelet")}

#: Hoeveel bepalingen een regie samen hoogstens annoteert: gelijk aan het plafond van één werkgebiedrun.
PLAFOND = 40
#: De bovenkant van de schatting, als factor op de mediaan: daarop krimpt het plan.
MARGE = 1.5
#: Het aandeel van een kind, als factor op zijn schatting.
AANDEEL = 1.25
#: De eenheid van de bronselectie zonder deelvragen (api `bronselectie.ANALYSEVRAAG`).
ANALYSEVRAAG = "analysevraag"
#: Hoeveel begrippen een regie samen hoogstens uitwerkt; de rest komt bij een volgende regie.
PLAFOND_BEGRIPPEN = 30
#: Wat een begrip nog mist, in de volgorde van de methode, met de kaartactie die het voorstelt (voor de schatting).
ONTBREKEND = (("definitie", "scherper"), ("uitleg", "uitleg"), ("toelichting", "toelichting"),
              ("voorbeeld", "voorbeelden"))


def _bepalingen(n: int) -> str:
    return "bepaling" if n == 1 else "bepalingen"


def _getal(n: int) -> str:
    return f"{n:,}".replace(",", ".")


@dataclass(frozen=True)
class Taak:
    """Eén kind: wat het doet, onder welke deelvraag, en bij annoteren welke bepalingen."""
    soort: Opdracht
    deelvraag_id: str               # leeg of ANALYSEVRAAG: het werkgebied zonder deelvragen
    nr: int
    vraag: str
    eenheden: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    schatting: int | None = None    # tokens: de mediaan keer het aantal
    aandeel: int | None = None      # tokens die het kind hoogstens mag gebruiken
    stap: str = ""                  # langs het scenario (G11): de eenheid van de werkvolgorde, als label
    begrip_id: str = ""             # begrippen uitwerken: het begrip; `labels` is dan wat het nog mist

    @property
    def onder_deelvraag(self) -> bool:
        return bool(self.deelvraag_id) and self.deelvraag_id != ANALYSEVRAAG

    @property
    def titel(self) -> str:
        """De titel van het kindgesprek."""
        wat = OPDRACHT_KOP[self.soort]
        if self.soort in TAAKAGENT_ACTIE:
            return f"{wat} · {self.stap or 'het werkgebied'}"
        if self.soort == "begrippen_uitwerken":
            return f"{wat} · {self.vraag}"
        waar = f"deelvraag {self.nr}" if self.onder_deelvraag else "analysevraag"
        if self.soort == "annoteren":
            return f"{wat} · {waar} ({len(self.eenheden)} {_bepalingen(len(self.eenheden))})"
        return f"{wat} · {waar}"


@dataclass(frozen=True)
class Plan:
    opdracht: Opdracht
    werkgebied_id: str
    taken: tuple[Taak, ...]
    buiten: tuple[str, ...] = ()
    schatting: int | None = None
    hoog: int | None = None
    resterend: int | None = None
    plan_id: str = ""
    # Langs het scenario (G11): de fase (`werkvolgorde.FASEN`), de eenheid (id en label), wat aan de jurist is, en wat de
    # werkvolgorde meldt. Zonder `fase` is het een plan per deelvraag zoals vóór G11.
    fase: str = ""
    eenheid: str = ""
    stap: str = ""
    aan_jou: tuple[str, ...] = ()
    meldingen: tuple[str, ...] = ()
    # De revisie van de stand van deze fase bij de api (`werkvoortgang`), zoals `plan_volgorde` haar las: na heropenen of
    # een fase die in behandeling bleef, vraagt de api haar bij elke stap (anders 422). Geen deel van het plan-id.
    revisie: int | None = None

    @property
    def volgorde(self) -> bool:
        """Volgt het plan de werkvolgorde (de knop start dan `regie_uitwerken`)?"""
        return bool(self.fase)

    def als_dict(self) -> dict[str, Any]:
        """Het plan zoals de api het bewaart en de werkplek het toont."""
        d = asdict(self)
        d["taken"] = [{**asdict(t), "titel": t.titel} for t in self.taken]
        return d


def met_id(plan: Plan) -> Plan:
    """Het id is een hash van wat er gebeurt: opdracht, werkgebied en per taak soort, deelvraag en bepalingen. De
    schatting en het budget horen er niet in: die veranderen met elke beurt elders, het werk niet."""
    kern: dict[str, Any] = {"opdracht": plan.opdracht, "werkgebied_id": plan.werkgebied_id,
                            "taken": [[t.soort, t.deelvraag_id, list(t.eenheden)] + ([t.begrip_id] if t.begrip_id else [])
                                      for t in plan.taken]}
    if plan.fase:                   # langs het scenario: een andere fase of stap is een ander plan
        kern |= {"fase": plan.fase, "eenheid": plan.eenheid}
    digest = hashlib.sha256(json.dumps(kern, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return replace(plan, plan_id=digest)


def plan_bronnen(werkgebied_id: str, overzicht: dict[str, Any], *, deelvragen: set[str] | None = None) -> Plan:
    """Per deelvraag die nog niet klaar is een taak, uit het overzicht van `GET …/bronselectie`. Met `deelvragen`
    alleen die (de deelvragen van één stap van het scenario)."""
    taken, buiten = [], []
    for v in overzicht.get("deelvragen") or []:
        did = str(v.get("id") or "")
        nr = int(v.get("nr") or 0)
        if deelvragen is not None and did not in deelvragen:
            continue
        if v.get("klaar"):
            buiten.append(f"Deelvraag {nr} is al klaar." if did != ANALYSEVRAAG else "De analysevraag is al klaar.")
            continue
        taken.append(Taak(soort="bronnen", deelvraag_id=did, nr=nr, vraag=str(v.get("vraag") or "")))
    return met_id(Plan(opdracht="bronnen", werkgebied_id=werkgebied_id, taken=tuple(taken), buiten=tuple(buiten),
                        schatting=0, hoog=0))


def _actief(werkgebied: dict[str, Any]) -> list[dict[str, Any]]:
    dv = [d for d in werkgebied.get("deelvragen") or [] if d.get("status") == "actief"]
    return sorted(dv, key=lambda d: (d.get("volgorde", 0), str(d.get("id", ""))))


def _groepen(werkgebied: dict[str, Any], te: list[str], per_iri: dict[str, dict],
             alleen: set[str] | None = None) -> tuple[list, list[str]]:
    """De werkvoorraad per deelvraag, zonder overlap: een bepaling gaat naar de eerste deelvraag waaronder ze valt. Met
    `alleen` de deelvragen van één stap; wat daar niet onder valt, hoort bij een andere stap en staat niet in `buiten`."""
    deelvragen = _actief(werkgebied)
    if not deelvragen and alleen is None:
        return ([("", 0, str(werkgebied.get("analysevraag") or ""), te)] if te else []), []
    groepen, vrij = [], list(te)
    for nr, d in enumerate(deelvragen, start=1):
        bronnen = set(d.get("bronnen") or [])
        hier = [i for i in vrij if bronnen & set(per_iri.get(i, {}).get("selecties") or [])]
        vrij = [i for i in vrij if i not in hier]
        if hier and (alleen is None or str(d["id"]) in alleen):
            groepen.append((str(d["id"]), nr, str(d.get("vraag") or ""), hier))
    buiten = []
    if vrij and alleen is None:
        buiten.append(f"{len(vrij)} {_bepalingen(len(vrij))} {'hangt' if len(vrij) == 1 else 'hangen'} onder geen "
                      "deelvraag; koppel de bron aan een deelvraag, of annoteer het hele werkgebied.")
    return groepen, buiten


#: Hoe het plan de stand noemt van een bepaling die al een annotatie heeft (api `werkgebied_werkvoorraad._stand`).
STAND_ZIN = {"te_beoordelen": "wacht op beoordeling", "beoordeeld": "beoordeeld", "afgerond": "afgerond",
             "zonder_markeringen": "geannoteerd, zonder markeringen"}
#: Zoveel bepalingen noemt het plan bij naam; de rest telt het.
MAX_GENOEMD = 5
_NIVEAUS = {"Hoofdstuk", "Afdeling", "Titel", "Titeldeel", "Paragraaf", "Divisie"}


def _naam(eenheid: dict[str, Any]) -> str:
    """"Artikel 9, Lid 1": zonder een kaal niveau ("Hoofdstuk, …") dat de werkvoorraad soms zonder nummer draagt."""
    delen = [d for d in str(eenheid.get("label") or "").split(", ") if d and d not in _NIVEAUS]
    return ", ".join(delen) or str(eenheid.get("bron_iri") or "")


def _al_geannoteerd(werkvoorraad: dict[str, Any]) -> list[str]:
    """Bepalingen die al een annotatie hebben, gaan niet mee, en dat staat erbij: anders lijkt een opgenomen bron stil
    uit het plan te vallen (meting 8 nov 2026). De lagen zijn gedeeld, dus ook werk van een collega telt."""
    al = [e for e in werkvoorraad.get("eenheden") or [] if (e.get("stand") or {}).get("status", "nieuw") != "nieuw"]
    if not al:
        return []
    namen = [f"{_naam(e)} ({STAND_ZIN.get((e.get('stand') or {}).get('status', ''), 'al geannoteerd')})"
             for e in al[:MAX_GENOEMD]]
    rest = len(al) - len(namen)
    n = len(al)
    return [f"{n} {_bepalingen(n)} {'heeft' if n == 1 else 'hebben'} al een annotatie en {'is' if n == 1 else 'zijn'} "
            f"overgeslagen: {', '.join(namen)}{f' en {rest} meer' if rest else ''}. Opnieuw annoteren vraag je per "
            "bepaling in het gesprek."]


def _hoogstens(groepen: list, n: int) -> list:
    """De eerste `n` bepalingen, in de volgorde van de deelvragen."""
    uit = []
    for did, nr, vraag, iris in groepen:
        if n <= 0:
            break
        uit.append((did, nr, vraag, iris[:n]))
        n -= len(iris[:n])
    return uit


def plan_annoteren(werkgebied: dict[str, Any], werkvoorraad: dict[str, Any], *, plafond: int = PLAFOND,
                   deelvragen: set[str] | None = None) -> Plan:
    """De werkvoorraad van het hele werkgebied (`GET …/annotatie-werkvoorraad`) zonder overlap over de deelvragen.

    De bronnen van een deelvraag zijn haar gekoppelde selecties (`deelvragen[].bronnen` van het werkgebied); een
    eenheid noemt de selecties waaronder ze valt (`eenheden[].selecties`)."""
    te = list(werkvoorraad.get("te_annoteren") or [])
    per_iri = {e["bron_iri"]: e for e in werkvoorraad.get("eenheden") or []}
    groepen, buiten = _groepen(werkgebied, te, per_iri, deelvragen)
    buiten = (_al_geannoteerd(werkvoorraad) if deelvragen is None else []) + buiten

    totaal = sum(len(g[3]) for g in groepen)
    if totaal > plafond:
        weg = totaal - plafond
        buiten.append(f"{weg} {_bepalingen(weg)} vallen buiten het plafond van {plafond} per regie; die komen bij een "
                      "volgende regie.")
        groepen, totaal = _hoogstens(groepen, plafond), plafond

    per_bepaling = int((werkvoorraad.get("schatting") or {}).get("per_bepaling") or 0) or None
    budget = werkvoorraad.get("budget") or {}
    resterend = int(budget["resterend"]) if budget.get("actief") and budget.get("resterend") is not None else None
    if per_bepaling and resterend is not None:
        past = max(0, math.floor(resterend / (per_bepaling * MARGE)))
        if past < totaal:
            weg = totaal - past
            buiten.append(f"{weg} {_bepalingen(weg)} passen niet in je budget: er resteert ~{_getal(resterend)} tokens, "
                          f"en ik reken ~{_getal(round(per_bepaling * MARGE))} per bepaling (met marge).")
            groepen, totaal = _hoogstens(groepen, past), past

    taken = []
    for did, nr, vraag, iris in groepen:
        schatting = per_bepaling * len(iris) if per_bepaling else None
        if schatting:
            aandeel = math.ceil(schatting * AANDEEL)
        elif resterend is not None:
            aandeel = max(1, resterend // len(groepen))   # zonder schatting: het budget gelijk verdeeld
        else:
            aandeel = None
        labels = tuple(", ".join(x for x in (per_iri.get(i, {}).get("regeling"), per_iri.get(i, {}).get("label")) if x)
                       or i for i in iris)
        taken.append(Taak(soort="annoteren", deelvraag_id=did, nr=nr, vraag=vraag, eenheden=tuple(iris),
                          labels=labels, schatting=schatting, aandeel=aandeel))
    return met_id(Plan(
        opdracht="annoteren", werkgebied_id=str(werkgebied.get("id") or ""), taken=tuple(taken), buiten=tuple(buiten),
        schatting=per_bepaling * totaal if per_bepaling else None,
        hoog=math.ceil(per_bepaling * totaal * MARGE) if per_bepaling else None, resterend=resterend))


def plan_taakagent(werkgebied_id: str, opdracht: Opdracht, stap: str = "") -> Plan:
    """Eén taak die de begrippen- of regels-agent start (G11): over het hele werkgebied, want de agents werken op de
    annotaties die er zijn. Zonder model; wat de agent voorstelt, accordeert de jurist."""
    return met_id(Plan(opdracht=opdracht, werkgebied_id=werkgebied_id, schatting=0, hoog=0,
                        taken=(Taak(soort=opdracht, deelvraag_id="", nr=0, vraag=stap, stap=stap),)))


def ontbreekt(begrip: dict[str, Any]) -> list[str]:
    """Wat een begrip (een rij van `GET …/begrippen`) nog mist om af te zijn, in de volgorde van `ONTBREKEND`. De
    vindplaatsregel die een begrip bij het aanmaken als toelichting krijgt, telt niet (`bronmodel.begrip`)."""
    inhoud = begrip.get("inhoud") or {}
    heeft = {"definitie": bool((inhoud.get("definitie") or "").strip()),
             "uitleg": bool((inhoud.get("uitleg") or "").strip()),
             "toelichting": eigen_toelichting(inhoud.get("context")),
             "voorbeeld": bool(inhoud.get("voorbeelden"))}
    return [veld for veld, _ in ONTBREKEND if not heeft[veld]]


def _begrippen_mv(n: int) -> str:
    return "begrip" if n == 1 else "begrippen"


def plan_begrippen_uitwerken(werkgebied_id: str, lijst: dict[str, Any], schatting: dict[str, Any] | None = None,
                             budget: dict[str, Any] | None = None, *, plafond: int = PLAFOND_BEGRIPPEN) -> Plan:
    """Per begrip dat nog niet af is een taak, uit `GET …/begrippen`, in de volgorde van de lijst. Een vervangen begrip
    gaat niet mee. De schatting per begrip is de som van de mediaan per kaartactie (`schatting` uit de kaartvoorstellen:
    `{actie: {"tokens": n}}`) over wat het mist; zonder mediaan is er geen schatting."""
    kandidaten = []
    for b in lijst.get("begrippen") or []:
        if b.get("vervangen_door") or b.get("status") not in ("concept", "geaccordeerd"):
            continue
        if mist := ontbreekt(b):
            kandidaten.append((b, mist))
    buiten: list[str] = []
    if len(kandidaten) > plafond:
        weg = len(kandidaten) - plafond
        buiten.append(f"{weg} {_begrippen_mv(weg)} vallen buiten het plafond van {plafond} per regie; die komen bij een "
                      "volgende regie.")
        kandidaten = kandidaten[:plafond]
    tokens = {a: int((v or {}).get("tokens") or 0) for a, v in (schatting or {}).items() if isinstance(v, dict)}

    def kosten(mist: list[str]) -> int | None:
        delen = [tokens.get(actie, 0) for veld, actie in ONTBREKEND if veld in mist and veld != "definitie"]
        if "definitie" in mist:
            delen.append(tokens.get("scherper", 0))
        return sum(delen) or None

    resterend = (int(budget["resterend"]) if budget and budget.get("actief") and budget.get("resterend") is not None
                 else None)
    if resterend is not None:
        past, som = 0, 0.0
        for _, mist in kandidaten:
            som += (kosten(mist) or 0) * MARGE
            if som > resterend:
                break
            past += 1
        if past < len(kandidaten):
            weg = len(kandidaten) - past
            buiten.append(f"{weg} {_begrippen_mv(weg)} passen niet in je budget: er resteert ~{_getal(resterend)} tokens.")
            kandidaten = kandidaten[:past]
    taken = []
    for nr, (b, mist) in enumerate(kandidaten, start=1):
        schat = kosten(mist)
        naam = str((b.get("inhoud") or {}).get("naam") or "naamloos")
        taken.append(Taak(soort="begrippen_uitwerken", deelvraag_id="", nr=nr, vraag=naam, begrip_id=str(b["id"]),
                          labels=tuple(mist), schatting=schat, aandeel=math.ceil(schat * AANDEEL) if schat else None))
    som = sum(t.schatting or 0 for t in taken) or None
    return met_id(Plan(opdracht="begrippen_uitwerken", werkgebied_id=werkgebied_id, taken=tuple(taken),
                       buiten=tuple(buiten), schatting=som, hoog=math.ceil(som * MARGE) if som else None,
                       resterend=resterend))


def kind_verzoek(taak: Taak, *, werkgebied_id: str, gesprek_id: str) -> dict[str, Any]:
    """Het verzoek voor de kind-run (een `ChatRequest`): dezelfde actie als een klik in de werkplek."""
    if taak.soort in TAAKAGENT_ACTIE:
        actie, vraag = TAAKAGENT_ACTIE[taak.soort]
        return {"question": vraag, "actie": actie, "conversation_id": gesprek_id, "werkgebied_id": werkgebied_id}
    if taak.soort == "begrippen_uitwerken":
        # Dezelfde klik als *Werk het begrip volledig uit* bij Vraag Lex op de begripskaart.
        return {"question": f"Werk het begrip {taak.vraag} volledig uit", "actie": "begrip_uitwerken",
                "conversation_id": gesprek_id, "werkgebied_id": werkgebied_id,
                "onderwerp": {"soort": "begrip", "werkgebied_id": werkgebied_id, "id": taak.begrip_id,
                              "label": taak.vraag[:300]}}
    onderwerp = ({"onderwerp": {"soort": "deelvraag", "werkgebied_id": werkgebied_id, "id": taak.deelvraag_id,
                                "label": taak.vraag[:300]}} if taak.onder_deelvraag else {})
    waar = f"deelvraag {taak.nr}: {taak.vraag}" if taak.onder_deelvraag else "de analysevraag"
    basis = {"conversation_id": gesprek_id, "werkgebied_id": werkgebied_id, **onderwerp}
    if taak.soort == "bronnen":
        return {"question": f"Bepaal de bronnen bij {waar}", "actie": "bronselectie", **basis}
    n = len(taak.eenheden)
    return {"question": f"Annoteer de {n} {_bepalingen(n)} onder {waar}",
            "actie": "deelvragen_annoteren" if taak.onder_deelvraag else "werkgebied_annoteren", **basis,
            "bevestigd": n, "eenheden": list(taak.eenheden),
            **({"budget_aandeel": taak.aandeel} if taak.aandeel else {})}
