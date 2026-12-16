"""De lijstcommando's (`/regelingen`, `/klassen`, `/werkgebieden`, `/connectors`, `/graaf`, `/documenten`): een lijst in code.

Welke commando's er zijn, staat in `bronmodel.lijsten` (de enige bron); hier staat per commando hoe de lijst gebouwd
wordt. Elke bouwer levert hetzelfde contract (`bronmodel.lijsten.Lijst`): kenmerken en rijen, en de werkplek toont elke
lijst met dezelfde component. Geen model, geen weergave per commando: dezelfde vraag geeft dezelfde lijst en dezelfde
tekst (`samenvatting`).

De route staat in `nodes/lijst.py`; de bouwers krijgen de `Bouw` en de state, zodat ze de graaf, de api of de bronstand
van de beurt kunnen lezen.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from bronmodel.connectors import CONNECTORS
from bronmodel.lijsten import Kenmerk, Lijst, LijstRij, RijDoel, RijLabel, eenheid_bij, soort

from . import stand
from .graph import queries
from .graph.results import parse_select
from .resultaat import passend, resultaat

#: Een lijst draagt hoogstens zoveel rijen; daarboven zegt de toelichting het (nu ruim: 22 regelingen op acceptatie).
MAX_RIJEN = 200

Bouwer = Callable[[Any, dict[str, Any]], tuple[list[Kenmerk], list[LijstRij], str]]


def _bwb_id(iri: str) -> str:
    return iri.removeprefix(queries.NS).split(":")[0]


def _datum(waarde: str) -> str:
    return (waarde or "")[:10]


def _regelingen(b, state) -> tuple[list[Kenmerk], list[LijstRij], str]:
    rijen = parse_select(b.graph.sparql(queries.regelingen_overzicht()))
    artikelen = {r["regeling"]: int(r.get("artikelen") or 0)
                 for r in parse_select(b.graph.sparql(queries.artikelen_per_regeling()))}
    # Een beleidsregel als circulaire is ingedeeld in paragrafen: zonder die telling lijkt ze leeg (Box 3-besluit: 0
    # artikelen) of klein (Leidraad Invordering 2008: 11 artikelen naast 800 paragrafen).
    paragrafen = {r["regeling"]: int(r.get("paragrafen") or 0)
                  for r in parse_select(b.graph.sparql(queries.paragrafen_per_regeling()))}
    uit: list[LijstRij] = []
    for r in rijen:
        iri = r["regeling"]
        bwb = _bwb_id(iri)
        afk = [a for a in (r.get("afkortingen") or "").split(" | ") if a]
        vanaf, tot = _datum(r.get("vanaf", "")), _datum(r.get("tot", ""))
        geldig = f"{vanaf} t/m {tot}" if vanaf and tot and not tot.startswith("9999") else vanaf
        n_art = artikelen.get(iri, 0)
        n_par = paragrafen.get(iri, 0) if paragrafen.get(iri, 0) > n_art else 0
        uit.append(LijstRij(
            id=bwb, titel=r.get("citeertitel") or r.get("opschrift") or bwb, sub=", ".join(afk),
            waarden={k: v for k, v in {"bwb_id": bwb, "soort": r.get("soort", ""), "artikelen": n_art,
                                        "paragrafen": n_par or "", "geldig": geldig}.items() if v != ""},
            doel=RijDoel(soort="bron", id=iri)))
    kenmerken = [Kenmerk(sleutel="bwb_id", label="BWB-id"), Kenmerk(sleutel="soort", label="Soort"),
                 Kenmerk(sleutel="artikelen", label="Artikelen")]
    if any("paragrafen" in r.waarden for r in uit):
        kenmerken.append(Kenmerk(sleutel="paragrafen", label="Paragrafen"))
    kenmerken.append(Kenmerk(sleutel="geldig", label="Geldende versie vanaf"))
    toelichting = "De geldende versie is de toestand die de importer heeft opgehaald. Vervallen artikelen tellen niet mee."
    if len(kenmerken) == 5:
        toelichting += (" Een beleidsregel in de vorm van een circulaire is vooral ingedeeld in paragrafen; die staan in "
                        "de kolom Paragrafen als er meer paragrafen dan artikelen zijn.")
    return kenmerken, uit, toelichting


def _klassen(b, state) -> tuple[list[Kenmerk], list[LijstRij], str]:
    from .jas_klassen import JAS_KLASSEN

    rijen = [LijstRij(id=k.naam, titel=k.naam, sub=k.omschrijving, waarden={"vraag": k.vraag},
                      label=RijLabel(klasse=k.naam)) for k in JAS_KLASSEN]
    return [Kenmerk(sleutel="vraag", label="Herkenningsvraag")], rijen, ""


def _werkgebieden(b, state) -> tuple[list[Kenmerk], list[LijstRij], str]:
    from .agents.uitvoering import draai
    from .nodes.context import met_api

    async def lees(_stuur) -> list[dict[str, Any]]:
        async with met_api(b, state.get("user_id", "")) as api:
            return await api.lijst_werkgebieden()

    gebieden = draai(lees, loop=b.loop, schrijf=lambda _e: None)
    rijen = [LijstRij(
        id=w["id"], titel=w.get("naam") or w["id"], sub=w.get("analysevraag") or "",
        waarden={k: v for k, v in {"status": w.get("status") or "", "bronnen": int(w.get("aantal_bronnen") or 0),
                                    "peildatum": _datum(w.get("peildatum") or ""),
                                    "gewijzigd": _datum(w.get("gewijzigd") or "")}.items() if v != ""},
        doel=RijDoel(soort="werkgebied", id=w["id"])) for w in gebieden]
    kenmerken = [Kenmerk(sleutel="status", label="Status"), Kenmerk(sleutel="bronnen", label="Bronnen"),
                 Kenmerk(sleutel="peildatum", label="Peildatum"), Kenmerk(sleutel="gewijzigd", label="Gewijzigd")]
    return kenmerken, rijen, ""


def _regels(b, state) -> tuple[list[Kenmerk], list[LijstRij], str]:
    from .agents.uitvoering import draai
    from .nodes.context import met_api

    async def lees(_stuur) -> list[dict[str, Any]]:
        async with met_api(b, state.get("user_id", "")) as api:
            return await api.overzicht_regels(state.get("werkgebied_id") or "")

    regels = draai(lees, loop=b.loop, schrijf=lambda _e: None)
    rijen = [LijstRij(
        id=r["id"], titel=r.get("naam") or r.get("uitvoer") or r["id"], sub=r.get("uitvoer") or "",
        # De ene status van de api, in het woord en de toon van de werkplek (plan-statussen); niet de opgeslagen status.
        label=RijLabel(toon=stand.TOON[stand.van(r)["status"]], tekst=stand.LABEL[stand.van(r)["status"]].capitalize()),
        waarden={k: v for k, v in {"status": stand.LABEL[stand.van(r)["status"]], "werkgebied": r.get("werkgebied_naam") or "",
                                    "gevallen": int(r.get("gevallen") or 0),
                                    "gewijzigd": _datum(r.get("gewijzigd") or "")}.items() if v != ""},
        doel=RijDoel(soort="werkgebied", id=r["werkgebied_id"]) if r.get("werkgebied_id") else None) for r in regels]
    kenmerken = [Kenmerk(sleutel="status", label="Status"), Kenmerk(sleutel="werkgebied", label="Werkgebied"),
                 Kenmerk(sleutel="gevallen", label="Gevallen"), Kenmerk(sleutel="gewijzigd", label="Gewijzigd")]
    return kenmerken, rijen, ("" if rijen else "Er zijn nog geen afleidingsregels. ")


#: De stand van een connector in een paar woorden; de volle zin staat in `bronstand.WIE_ZET_AAN`.
STAND: dict[str, tuple[str, str]] = {
    "aan": ("staat aan", "groen"),
    "niet_nodig": ("staat aan", "groen"),
    "werkwijze": ("staat aan", "groen"),
    "gesprek": ("uit in dit gesprek", "neutraal"),
    "werkgebied": ("uit in dit werkgebied", "neutraal"),
    "beheerder": ("uitgezet door de beheerder", "neutraal"),
    "register_onleesbaar": ("onbekend", "geel"),
    "straat": ("niet op deze omgeving", "neutraal"),
}


def _connectors(b, state) -> tuple[list[Kenmerk], list[LijstRij], str]:
    """Uit de bronstand van de beurt (`agent/bronstand.py`): wat de straat, de beheerder en het gesprek aanzetten. Een
    connector zonder stand telt als niet aangeboden door de straat."""
    stand = state.get("bronstand") or {}
    rijen = []
    for naam, c in CONNECTORS.items():
        tekst, toon = STAND[(stand.get(naam) or {}).get("reden", "straat")]
        rijen.append(LijstRij(id=naam, titel=c.label, sub=c.dekt, waarden={"groep": c.groep},
                              label=RijLabel(toon=toon, tekst=tekst)))
    return ([Kenmerk(sleutel="groep", label="Soort bron")], rijen,
            "De kennisgraaf met de wetten staat altijd aan; een bron zet je aan of uit bij *Bronnen en tools*.")


#: Wat de GraphDB-MCP zegt als een query een IRI noemt die nergens in de data staat: er is dan niets te tellen.
_ONGEBRUIKT = "not used in the data"
ONBEKEND = "onbekend"


def _telling(b, naam: str) -> int | str:
    """Eén telling apart. Een register dat (nog) niet bestaat telt 0; een andere fout is `onbekend`, nooit een stille 0."""
    antwoord = b.graph.sparql(queries.graafstand_telling(naam))
    rijen = parse_select(antwoord)
    if rijen and naam in rijen[0]:
        return int(rijen[0][naam] or 0)
    return 0 if _ONGEBRUIKT in (antwoord or "") else ONBEKEND


def _graaf(b, state) -> tuple[list[Kenmerk], list[LijstRij], str]:
    rij = (parse_select(b.graph.sparql(queries.graafstand())) or [{}])[0]
    tellingen = (("regelingen", "Regelingen"), ("artikelen", "Artikelen"), ("vervallen", "Vervallen artikelen"),
                 ("lagen", "Annotatielagen"), ("kaders", "Begrippenkaders"))
    # De ene query faalt als één register ontbreekt (acceptatie, 30 nov 2026: zonder werkgebied geen begrippenregister,
    # en de lijst toonde overal 0). Dan elke telling apart.
    waarden = ({s: int(rij.get(s) or 0) for s, _ in tellingen} if all(s in rij for s, _ in tellingen)
               else {s: _telling(b, s) for s, _ in tellingen})
    rijen = [LijstRij(id=sleutel, titel=label, waarden={"aantal": waarden[sleutel]}) for sleutel, label in tellingen]
    return ([Kenmerk(sleutel="aantal", label="Aantal")], rijen,
            "Artikelen zijn de geldende en de nog niet in werking getreden artikelen; de vervallen staan apart. "
            "Een annotatielaag hoort bij één bepaling, een begrippenkader bij één werkgebied. Wanneer een wet is "
            "geïmporteerd, staat niet in de graaf: de importer draait elke week en na een lege graaf.")


#: De status van een document in een paar woorden (`documenten_store` in de api).
DOCUMENTSTATUS: dict[str, tuple[str, str]] = {
    "klaar": ("klaar", "groen"), "ontvangen": ("wordt verwerkt", "neutraal"), "controle": ("wordt verwerkt", "neutraal"),
    "verwerken": ("wordt verwerkt", "neutraal"), "geweigerd": ("geweigerd", "rood"), "verwijderd": ("verwijderd", "neutraal"),
}


def _documenten(b, state) -> tuple[list[Kenmerk], list[LijstRij], str]:
    """De bijlagen van dit gesprek (ADR-019): dezelfde die de beurtcontext noemt (`State.bijlagen`, uit de api per
    beurt), dus ook de documenten die in het werkgebied van het gesprek gedeeld zijn (5e). Alleen wat Lex in dit gesprek kan lezen; *Mijn documenten* toont alles van de gebruiker."""
    from .documenten import GEDEELD_TEKST, soort_bestand
    from .tools.document_tools import beeld_regel

    rijen = []
    for d in state.get("bijlagen") or []:
        omvang = int(d.get("paginas") or 0)
        enkel, meer = ("blok", "blokken") if d.get("eenheid") == "blok" else ("pagina", "pagina's")
        tekst, toon = DOCUMENTSTATUS.get(str(d.get("status") or ""), (str(d.get("status") or "onbekend"), "neutraal"))
        waarden = {"soort": soort_bestand(d.get("bestandsnaam")),
                   "omvang": f"{omvang} {enkel if omvang == 1 else meer}" if omvang else "",
                   "afbeeldingen": beeld_regel(d.get("beelden")),
                   "gedeeld": GEDEELD_TEKST if d.get("gedeeld") else ""}
        rijen.append(LijstRij(id=str(d["id"]), titel=str(d.get("titel") or d.get("bestandsnaam") or d["id"]),
                              sub=str(d.get("bestandsnaam") or ""),
                              waarden={k: v for k, v in waarden.items() if v},
                              label=RijLabel(toon=toon, tekst=tekst),
                              doel=RijDoel(soort="document", id=str(d["id"]))))
    kenmerken = [Kenmerk(sleutel="soort", label="Soort"), Kenmerk(sleutel="omvang", label="Omvang"),
                 Kenmerk(sleutel="afbeeldingen", label="Afbeeldingen"), Kenmerk(sleutel="gedeeld", label="Gedeeld")]
    toelichting = ("Een eigen document is geen wettekst: Lex leest het naast de wet, en de wet gaat voor. "
                   if rijen else "Er hangt geen document aan dit gesprek. Voeg er een toe met de paperclip. ")
    return kenmerken, rijen, toelichting + "Al je documenten staan in *Mijn documenten*."


LIJSTEN: dict[str, Bouwer] = {
    "regelingen": _regelingen,
    "klassen": _klassen,
    "werkgebieden": _werkgebieden,
    "regels": _regels,
    "connectors": _connectors,
    "graaf": _graaf,
    "documenten": _documenten,
}


def bouw(b, state: dict[str, Any], naam: str, *, vandaag: date | None = None) -> Lijst:
    """De lijst van commando `naam`, volgens het contract. Een fout van de graaf of de api gaat naar de aanroeper."""
    s = soort(naam)
    if s is None or naam not in LIJSTEN:
        raise ValueError(f"onbekende lijst: {naam}")
    kenmerken, rijen, toelichting = LIJSTEN[naam](b, state)
    if len(rijen) > MAX_RIJEN:
        toelichting = f"{toelichting} Alleen de eerste {MAX_RIJEN} staan erin.".strip()
        rijen = rijen[:MAX_RIJEN]
    return Lijst(soort=naam, titel=s.titel, eenheid=s.eenheid, bron=s.bron,
                 peildatum=(vandaag or date.today()).isoformat(), kenmerken=kenmerken, rijen=rijen,
                 toelichting=toelichting, graaf=s.graaf)


def samenvatting(lijst: Lijst) -> str:
    """De tekst in het gesprek, uit de lijst: één vaste zin, dus dezelfde vraag geeft dezelfde tekst."""
    n = len(lijst.rijen)
    if not n:
        return f"{lijst.titel}: er is niets te tonen."
    return f"{lijst.titel}: {n} {eenheid_bij(lijst, n)}. De lijst staat naast het gesprek."


def voor_model(lijst: Lijst) -> str:
    """Het resultaat in de historie (en het bronspoor): het resultaatcontract met de rijen, zodat een vervolgvraag
    ("welke daarvan hebben de meeste artikelen?") de lijst kent en de controle het aantal terugvindt.

    Zonder herhaling: een waarde gelijk aan het id (het BWB-id) en een graafadres dat alleen het id draagt, staan er niet
    nog eens in. Past het dan nog niet binnen de begroting, dan zonder ondertitel, en anders de eerste rijen met
    `volledig: false` en het totaal
    (acceptatie 30 nov 2026: 63 regelingen, 12.002 tekens, en de vervolgvraag kreeg een fout in plaats van de lijst)."""
    def rij(r: LijstRij) -> dict[str, Any]:
        node = r.doel.id if r.doel and r.doel.soort == "bron" else ""
        return {"id": r.id, "titel": r.titel, **({"sub": r.sub} if r.sub else {}),
                **{k: v for k, v in r.waarden.items() if v != r.id},
                **({"stand": r.label.tekst} if r.label and r.label.tekst else {}),
                **({"node": node} if node and node != f"{queries.NS}{r.id}" else {})}

    rijen = [rij(r) for r in lijst.rijen]

    def maak(deel) -> str:
        return resultaat(deel, volledig=len(deel) == len(rijen), totaal=len(rijen) if len(deel) < len(rijen) else None,
                         extra={"lijst": lijst.titel},
                         toelichting="" if len(deel) == len(rijen) else
                         f"De eerste {len(deel)} van {len(rijen)}; de hele lijst staat naast het gesprek.")

    k, tekst = passend(rijen, maak)
    if k < len(rijen):
        # Eerst de ondertitel eraf (de omschrijving van een klasse, de afkortingen): de werkplek toont hem, het model
        # heeft de rest nodig om de lijst te kennen.
        rijen = [{x: v for x, v in r.items() if x != "sub"} for r in rijen]
        tekst = passend(rijen, maak)[1]
    return tekst
