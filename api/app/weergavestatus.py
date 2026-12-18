"""Eén status per object op het scherm (besluit gebruiker 16 dec 2026, `docs/architectuur/plan-statussen.md`).

De opgeslagen levensloop van een begrip, regel of annotatielaag blijft zoals hij is; hier staat welke **weergavestatus**
een object daarmee heeft, met de reden als er iets te doen is: `stand = {"status": …, "reden": …}`. Eén set voor elk
object dat de jurist beoordeelt:

- **Te doen** – er is een handeling van de jurist nodig; de reden zegt welke (een concept accorderen, herbeoordelen,
  markeringen beoordelen, een voorstel van Lex);
- **Geaccordeerd** – beoordeeld en goedgekeurd, en sindsdien niets veranderd;
- **Gevalideerd** – geaccordeerd én getoetst (activiteit 4): de hoogste trede, geen stempel ernaast;
- **Afgewezen** – niet overgenomen, blijft ter herleiding (neutraal: een besluit, geen fout);
- **Vervangen** – een nieuwere versie geldt.

Bij samenloop wint Vervangen > Afgewezen > Te doen > Gevalideerd > Geaccordeerd. Een concept bestaat op het scherm niet:
dat is Te doen (accorderen). Kenmerken (Generiek, Beleidsregel) zijn geen status.

De filters en tellers van de overzichten (`GET /v1/begrippen`, `GET /v1/regels`) gebruiken dezelfde functies; de chips
sluiten elkaar dus uit en tellen op tot het totaal. De woorden en tonen staan hier; `frontend/lib/status.ts` is de kopie
voor de webapp en `tests/test_weergavestatus.py` bewaakt dat die niet afdrijft.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

Status = Literal["te_doen", "geaccordeerd", "gevalideerd", "besloten", "afgewezen", "vervangen"]

#: De statussen in de volgorde van de chips (na *Alle*).
STATUSSEN: tuple[Status, ...] = ("te_doen", "geaccordeerd", "gevalideerd", "besloten", "afgewezen", "vervangen")

LABEL: dict[str, str] = {
    "te_doen": "Te doen",
    "geaccordeerd": "Geaccordeerd",
    "gevalideerd": "Gevalideerd",
    "besloten": "Besloten",
    "afgewezen": "Afgewezen",
    "vervangen": "Vervangen",
}

#: De toon van het label: geel is voor te doen, groen voor een goedgekeurd oordeel, groen gevuld voor de hoogste trede,
#: de rest neutraal (afgewezen is een besluit, geen fout).
TOON: dict[str, str] = {
    "te_doen": "geel",
    "geaccordeerd": "groen",
    "gevalideerd": "gevalideerd",
    "besloten": "groen",
    "afgewezen": "neutraal",
    "vervangen": "neutraal",
}

#: Welke statussen een soort kan hebben; de chips van zijn overzicht zijn precies deze (plus *Alle*).
PER_SOORT: dict[str, tuple[Status, ...]] = {
    "begrip": ("te_doen", "geaccordeerd", "gevalideerd", "vervangen"),
    "regel": ("te_doen", "geaccordeerd", "gevalideerd", "afgewezen", "vervangen"),
    "annotatie": ("te_doen", "geaccordeerd"),
    "scenario": ("te_doen", "geaccordeerd", "gevalideerd"),
    "open_punt": ("te_doen", "besloten"),
    "bronselectie": ("te_doen", "geaccordeerd"),
}

BEOORDELEN_EN_ACCORDEREN = "Beoordelen en accorderen."


def stand(status: Status, reden: str = "") -> dict:
    """De weergavestatus; een reden alleen bij te doen."""
    return {"status": status, "reden": reden if status == "te_doen" else ""}


def _accorderen(redenen: Iterable[str]) -> str:
    """De reden van een concept: wat accorderen nog tegenhoudt, of dat het beoordeeld en geaccordeerd moet worden."""
    eerste = next((r for r in redenen if r), "")
    return f"Accorderen: {eerste}" if eerste else BEOORDELEN_EN_ACCORDEREN


def van_begrip(status: str, *, gevalideerd: bool = False, herbeoordelen: Iterable[str] = (),
               poortredenen: Iterable[str] = ()) -> dict:
    """De weergavestatus van een begrip. `herbeoordelen`: wat sinds het accorderen veranderde (de aandachtspunten van een
    geaccordeerd begrip), elk al als zin; `poortredenen`: wat het accorderen van een concept tegenhoudt."""
    if status == "vervangen":
        return stand("vervangen")
    if status != "geaccordeerd":
        return stand("te_doen", _accorderen(poortredenen))
    reden = next((r for r in herbeoordelen if r), "")
    if reden:
        return stand("te_doen", reden if reden.startswith("Herbeoordelen") else f"Herbeoordelen: {reden}")
    return stand("gevalideerd" if gevalideerd else "geaccordeerd")


def begrip_kaart(begrip: dict) -> dict:
    """De weergavestatus van een begripkaart (`begrip_store._begrip`): de poort en de aandachtspunten staan erop. Een
    contextkoppeling die nog open staat, houdt niets tegen en maakt het begrip dus niet te doen."""
    aandacht = [a for a in begrip.get("aandachtspunten") or [] if "contextkoppeling" not in a]
    return van_begrip(begrip["status"], gevalideerd=bool(begrip.get("validatie")),
                      herbeoordelen=aandacht if begrip["status"] == "geaccordeerd" else (),
                      poortredenen=(begrip.get("accorderen") or {}).get("redenen") or ())


#: Een voorbeeld is getoetst als de jurist het juist vond of zei dat het zich niet kan voordoen.


def regel_gevalideerd(gevallen: Iterable[dict], voorbeelden: Iterable[dict]) -> bool:
    """Elk geval heeft een voorbeeld waarvan de uitvoer juridisch juist is (oordeel *ja*, ADR-021 §5). Bij één geval
    hoort elk voorbeeld erbij; bij meer telt het geval dat het voorbeeld noemt."""
    gevallen, ja = list(gevallen), [v for v in voorbeelden if v.get("oordeel") == "ja"]
    if not gevallen or not ja:
        return False
    if len(gevallen) == 1:
        return True
    labels = {v.get("geval") or "" for v in ja}
    return all((g.get("label") or "") in labels for g in gevallen)


def van_regel(status: str, *, herkomst: str = "", gevallen: Iterable[dict] = (), voorbeelden: Iterable[dict] = (),
              open_punten: int = 0, poortredenen: Iterable[str] = ()) -> dict:
    """De weergavestatus van een afleidingsregel. Gevalideerd: geaccordeerd en elk geval heeft een voorbeeld op *ja*
    (`regel_gevalideerd`). Een concept is te doen: eerst de open punten, dan wat de poort tegenhoudt."""
    if status == "vervangen":
        return stand("vervangen")
    if status == "afgewezen":
        return stand("afgewezen")
    if status == "geaccordeerd":
        return stand("gevalideerd" if regel_gevalideerd(gevallen, voorbeelden) else "geaccordeerd")
    if open_punten:
        n = "1 open punt" if open_punten == 1 else f"{open_punten} open punten"
        return stand("te_doen", f"Accorderen: eerst {n} besluiten.")
    reden = next((r for r in poortredenen if r), "")
    if reden:
        return stand("te_doen", f"Accorderen: {reden}")
    return stand("te_doen", "Voorstel van Lex: beoordelen en accorderen." if herkomst == "lex" else BEOORDELEN_EN_ACCORDEREN)


def regel_kaart(regel: dict) -> dict:
    """De weergavestatus van een regelkaart (`regel_store._regel`)."""
    inhoud = regel.get("inhoud") or {}
    return van_regel(regel["status"], herkomst=regel.get("herkomst", ""), gevallen=inhoud.get("gevallen") or (),
                     voorbeelden=inhoud.get("voorbeelden") or (),
                     open_punten=(regel.get("open_punten") or {}).get("open", 0),
                     poortredenen=[r["melding"] if isinstance(r, dict) else r
                                   for r in (regel.get("poort") or {}).get("redenen") or ()])


def van_annotatie(status: str, *, markeringen: int, te_beoordelen: int) -> dict:
    """De weergavestatus van een annotatielaag. Zolang de jurist hem niet geaccordeerd heeft (`in_review`), is hij te doen:
    eerst de open markeringen beoordelen, dan accorderen. Geaccordeerd en *in de graaf* (gepromoveerd, een kenmerk) zijn
    geaccordeerd."""
    if status != "in_review":
        return stand("geaccordeerd")
    if te_beoordelen:
        n = "1 markering staat" if te_beoordelen == 1 else f"{te_beoordelen} markeringen staan"
        return stand("te_doen", f"Beoordelen: {n} nog open.")
    if markeringen:
        return stand("te_doen", "Accorderen: alle markeringen zijn beoordeeld.")
    return stand("te_doen", "Accorderen: er staan geen actuele markeringen.")


#: De voorrang bij samenloop: wat het eerst staat, wint.
def van_scenario(status: str, *, naspeling: dict | None = None, open_signalen: int = 0) -> dict:
    """Een juridisch scenario: een concept is te doen; geaccordeerd is gevalideerd zodra de laatste naspeling op deze inhoud
    is afgerond en elke stap klopte (besluit gebruiker 16 dec 2026: Gevalideerd is de hoogste trede, ook hier)."""
    opnieuw = bool(naspeling and naspeling.get("opnieuw_naspelen"))
    if status != "geaccordeerd":
        if open_signalen:
            return stand("te_doen", f"Accorderen: eerst {open_signalen} {'signaal' if open_signalen == 1 else 'signalen'} besluiten.")
        return stand("te_doen", BEOORDELEN_EN_ACCORDEREN)
    if opnieuw:
        return stand("te_doen", "Opnieuw naspelen: het scenario veranderde na de laatste naspeling.")
    telling = (naspeling or {}).get("telling") or {}
    klopt = bool(naspeling and naspeling.get("afgerond")) and telling.get("klopt", 0) > 0 and not any(
        telling.get(k, 0) for k in ("klopt_niet", "onduidelijk", "open"))
    return stand("gevalideerd" if klopt else "geaccordeerd")


_BRONSELECTIE_TE_DOEN = {
    "niet_gestart": "Bronnen selecteren.",
    "in_behandeling": "Bronselectie afmaken.",
    "voorlopig_afgerond": "Beoordelen.",
}
_OPNIEUW = {
    "voorstel": "Opnieuw bekijken: er kwam een nieuw voorstel bij.",
    "tekst": "Opnieuw bekijken: de vraag of de afbakening veranderde.",
}


def van_bronselectie(status: str, *, opnieuw_bekijken: bool = False, opnieuw_reden: str | None = None) -> dict:
    """De bronselectie van één deelvraag: beoordeeld is geaccordeerd, al het andere te doen met wat er nog moet."""
    if opnieuw_bekijken:
        return stand("te_doen", _OPNIEUW.get(opnieuw_reden or "", "Opnieuw bekijken: er veranderde iets na het beoordelen."))
    if status == "beoordeeld":
        return stand("geaccordeerd")
    return stand("te_doen", _BRONSELECTIE_TE_DOEN.get(status, "Bronnen selecteren."))


def van_open_punt(status: str) -> dict:
    """Een open punt: open is te doen, elk besluit erover (gekozen, getoetst, gesignaleerd) is *Besloten*."""
    return stand("te_doen", "Besluiten.") if status == "open" else stand("besloten")


VOORRANG: tuple[Status, ...] = ("vervangen", "afgewezen", "te_doen", "gevalideerd", "besloten", "geaccordeerd")


def samen(standen: Iterable[dict]) -> dict | None:
    """Eén status voor meer delen (de lagen van een bepaling in het paneel): de eerste in de voorrang, met de reden van het
    eerste deel dat hem draagt. Geen delen: geen status."""
    lijst = list(standen)
    for status in VOORRANG:
        eerste = next((s for s in lijst if s["status"] == status), None)
        if eerste:
            return eerste
    return None


def tellers(standen: Iterable[dict]) -> dict[str, int]:
    """De tellers bij de chips: per status hoeveel. Elk object telt één keer, dus samen zijn ze het totaal."""
    uit: dict[str, int] = {}
    for s in standen:
        uit[s["status"]] = uit.get(s["status"], 0) + 1
    return uit
