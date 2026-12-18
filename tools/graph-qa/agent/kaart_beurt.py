"""Lex naast de kaart, vanuit het gesprek (spoor D, fase F4; sinds F3c de kaarttaken van de
begrippen-agent, `agents/begrippen.py`).

Een kaartactie uit het gesprek komt uit bij dezelfde kaart-run als de knop op de begripskaart (fase E,
`begrip_kaart.kaart_stroom`). De voorstellen landen onder hun veld op de kaart; de uitkomst draagt een
begrippenartefact dat naar dát begrip wijst (`ref: {werkgebied_id, begrip_id, kaart_run_id, actie}`).

- **Welk begrip.** Het begrip dat de analist met *Vraag Lex* aanwees (`als_rij`), anders de term(en) uit de
  vraag (`termen_uit`) opgelost via de api (`los_op`: `GET /v1/begrippen`, het werkgebied van het gesprek
  eerst). Een exacte naam of alternatieve term wint; anders de begrippen die de woorden van de term dragen
  (`naaste`). Meer kandidaten → een keuzekaart (`keuzekaart`, stap `begrip_kiezen`), nooit stil de eerste; meer
  begrippen met dezelfde naam in verschillende werkgebieden → Lex noemt ze. Alleen een vervangen begrip → Lex
  noemt de opvolger en start niet.
- **Welke actie** kiest de supervisor (de taak), of een klik op een suggestie – geen tekstpatroon meer.
  `kaartactie_uit` blijft voor de metingen en de tests van de term.
- **Starten gaat direct**, net als een klik op de knop (besloten 19 okt 2026); de budgetpoort van de
  kaart-run blijft gelden. Loopt dezelfde actie al (de knop), dan wacht Lex op de uitkomst.
"""
from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from .agents import Context, Uitkomst, geweigerd
from .begrip_kaart import MODEL_ACTIES, NAAM, kaart_stroom
from .begrippen_pipeline import betekenis
from .wetsanalyse_api import WetsanalyseApiFout

logger = logging.getLogger("graph_qa.kaart_beurt")

WACHT_OP_ANDERE_RUN_S = 180.0
#: `intake_id` van de keuzekaart: de klik gaat naar de begrippen-agent, niet naar de intake.
KAARTPREFIX = "bk-"
MAX_OPTIES = 8
PEIL_S = 2.0

_ACTIES = (
    ("brondefinitie", re.compile(r"\bbrondefinitie\w*\b")),
    ("betekenisverschil", re.compile(r"\bbetekenisverschil\w*\b|\bverschil in betekenis\b|\bverschil\b.*\btussen\b")),
    ("scherper", re.compile(r"\b(aanscherp\w*|verscherp\w*|scherper\w*|scherp)\b.*\bdefinitie|\bdefinitie\b.*\b(aanscherp\w*|verscherp\w*|scherper\w*|scherp)\b")),
    ("uitleg", re.compile(r"\b(schrijf|maak|geef|stel)\b.*\buitleg\b|\buitleg\b.*\b(b1|eenvoudige taal)\b")),
    ("voorbeelden", re.compile(r"\bvoorbeeld(en)?\b")),
)
_AANHALING = re.compile(r"[\"“”'‘’]([^\"“”'‘’]{2,80})[\"“”'‘’]")
_TUSSEN = re.compile(r"\btussen\s++(.+?)\s++en\s++(.+?)\s*+[?.!]*+$")
_VAN = re.compile(r"\b(?:van|bij|voor|op)\s++(.+?)\s*+[?.!]*+$")
# "wat is het betekenisverschil met betalingstermijn?" – bij een aangewezen begrip één term: het andere.
_MET = re.compile(r"\bmet\s++(.+?)\s*+[?.!]*+$")
# "werk het begrip termijn volledig uit": één woord na "het begrip", als niets anders de term noemt.
_HET_BEGRIP = re.compile(r"\bhet\s+begrip\s+(?!volledig\b|uit\b)([\w-]+)")
_LIDWOORD = re.compile(r"^(?:het\s+begrip|de\s+term|het|de|een)\s+")
# "maak de definitie van termijn scherper": de handeling hoort niet bij de term.
_STAART = re.compile(r"(?<!\s)\s++(?:scherper|scherp|aanscherpen|verscherpen|aan te scherpen|maken|in b1|in eenvoudige taal)$")

WEIGERING = {
    "geen_definitie": "Voorbeelden, een uitleg en een toelichting rusten op een definitie; geef het begrip eerst een definitie.",
    "basis_ongeldig": "Het definitievoorstel waarop dit zou rusten, is er niet meer open.",
    "voorstel_verouderd": "De definitie veranderde intussen; het definitievoorstel waarop dit zou rusten, is verouderd.",
    "geen_passages": "Dit begrip heeft nog geen actuele dragende passage; daar kan ik niets op baseren.",
    "inventaris_onvolledig": "Niet elke bron van het werkgebied kon worden opgehaald; probeer het zo opnieuw.",
}


def _normaal(tekst: str) -> str:
    t = unicodedata.normalize("NFKD", tekst or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).casefold().split())


def _term(t: str) -> str:
    t = _STAART.sub("", _LIDWOORD.sub("", t.strip().strip("\"“”'‘’").strip()))
    return " ".join(t.split()[:6])


def termen_uit(vraag: str, actie: str) -> list[str]:
    """De term(en) waar een kaartactie over gaat, uit de getypte vraag: tussen aanhalingstekens, na
    "tussen … en …" (betekenisverschil, twee termen) of na "van/bij/voor/op". Leeg als er geen staat."""
    q = (vraag or "").casefold()
    citaten = [c.strip() for c in _AANHALING.findall(vraag or "")]
    if actie == "betekenisverschil":
        if len(citaten) >= 2:
            termen = citaten[:2]
        elif m := _TUSSEN.search(q):
            termen = [m.group(1), m.group(2)]
        elif len(citaten) == 1:
            termen = citaten
        elif m := _MET.search(q):
            termen = [m.group(1)]
        else:
            return []
    elif citaten:
        termen = citaten[:1]
    elif m := _VAN.search(q):
        termen = [m.group(1)]
    elif m := _HET_BEGRIP.search(q):
        termen = [m.group(1)]
    else:
        return []
    termen = [_term(t) for t in termen]
    return termen if all(termen) else []


def kaartactie_uit(vraag: str) -> tuple[str, list[str]] | None:
    """De actie en de term(en), of None. Bij betekenisverschil twee termen."""
    q = (vraag or "").casefold()
    actie = next((a for a, patroon in _ACTIES if patroon.search(q)), None)
    if actie is None:
        return None
    termen = termen_uit(vraag, actie)
    if actie == "betekenisverschil" and len(termen) < 2:
        return None
    return (actie, termen) if termen else None


def begrip_artefact(werkgebied_id: str, begrip_id: str, naam: str, kaart_run_id: str = "", actie: str = "") -> dict[str, Any]:
    """In de vorm van `api/app/gesprek_contracts.Artefact` (soort begrip, F3d)."""
    ref = {"werkgebied_id": werkgebied_id, "begrip_id": begrip_id,
           **({"kaart_run_id": kaart_run_id} if kaart_run_id else {}), **({"actie": actie} if actie else {})}
    return {"soort": "begrip", "titel": naam[:300], "ref": ref}


def exacte(term: str, rijen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    t = _normaal(term)
    return [r for r in rijen if _normaal(r.get("naam", "")) == t
            or t in {_normaal(x) for x in r.get("alternatieve_termen") or []}]


_HAAKJE = re.compile(r"(?<!\s)\s*+\([^)]*+\)\s*+$")
_LEEG = {"de", "het", "een", "uit", "van", "in", "op", "bij", "voor", "met", "en", "of"}


def _woorden(tekst: str) -> set[str]:
    return {w for w in re.findall(r"\w+", _normaal(tekst)) if w not in _LEEG}


def naaste(term: str, rijen: list[dict[str, Any]], eerst: str = "") -> list[dict[str, Any]]:
    """Geen exacte naam: de begrippen waarvan de kern van de naam (zonder het haakje) in de term staat, of
    andersom; de meeste gedeelde woorden eerst, en wat even goed past blijft samen staan. "schuldregelings-
    overeenkomst uit de uitvoeringsregeling x" past beter bij "… (Uitvoeringsregeling x)" dan bij "… (… y)", en
    "overeenkomst" past bij beide. Een vervangen begrip telt niet. Meer dan één: de analist kiest."""
    doel = _woorden(term)
    if not doel:
        return []
    passend: list[tuple[int, dict[str, Any]]] = []
    for r in rijen:
        if r.get("status") == "vervangen":
            continue
        kernen = [_woorden(_HAAKJE.sub("", n)) for n in [r.get("naam", ""), *(r.get("alternatieve_termen") or [])]]
        if any(k and (k <= doel or doel <= k) for k in kernen):
            passend.append((len(doel & _woorden(r.get("naam", ""))), r))
    if eerst and any(r.get("werkgebied_id") == eerst for _, r in passend):
        passend = [(n, r) for n, r in passend if r.get("werkgebied_id") == eerst]
    beste = max((n for n, _ in passend), default=0)
    return [r for n, r in passend if n == beste]


def kies(term: str, rijen: list[dict[str, Any]], eerst: str) -> tuple[dict[str, Any] | None, str]:
    """Het begrip voor deze term, of None met de zin die Lex dan zegt ("" = niets gevonden)."""
    gevonden = exacte(term, rijen)
    actief = [r for r in gevonden if r.get("status") != "vervangen"]
    if eerst and len(actief) > 1 and sum(r.get("werkgebied_id") == eerst for r in actief) == 1:
        actief = [r for r in actief if r.get("werkgebied_id") == eerst]
    if len(actief) == 1:
        return actief[0], ""
    if len(actief) > 1:
        opties = "; ".join(f"*{r['naam']}* in werkgebied {r.get('werkgebied_naam', '')} ({r.get('status', '')})"
                           for r in actief[:5])
        return None, f"Er zijn meer begrippen “{term}”: {opties}. Over welk werkgebied gaat het? Open het gesprek vanuit dat werkgebied, of noem het."
    if gevonden:
        r = gevonden[0]
        opvolger = (r.get("vervangen_door") or {}).get("naam", "")
        return None, (f"Het begrip *{r['naam']}* is vervangen" + (f" door *{opvolger}*" if opvolger else "")
                      + "; ik doe niets op een vervangen begrip. Vraag het voor de opvolger.")
    return None, ""


#: Het volgende logische stuk na een voorstel (spoor I7): definitie → uitleg in B1 → voorbeelden → relaties.
VOLGENDE = {
    "brondefinitie": "Neem je een definitie over, dan kan ik daarna de uitleg in B1 schrijven.",
    "scherper": "Neem je een definitie over, dan kan ik daarna de uitleg in B1 schrijven.",
    "uitleg": "Daarna kan ik voorbeelden maken die de definitie toetsen.",
    "voorbeelden": "Daarna kan ik relaties met andere begrippen voorstellen.",
}


def samenvatting(actie: str, naam: str, werkgebied: str, aantal: int, melding: str, al_gedaan: bool,
                 ander: str = "") -> str:
    plek = {"brondefinitie": "onder de definitie", "scherper": "onder de definitie", "uitleg": "bij de uitleg",
            "toelichting": "bij de toelichting", "betekenisverschil": "bij de uitleg",
            "voorbeelden": "bij de voorbeelden", "waardebereik": "bij de kenmerken"}.get(actie, "op de kaart")
    # Bij een vergelijking staan altijd beide begrippen in de zin: de analist moet zien wat Lex vergeleek.
    kop = (f"{NAAM.get(actie, actie)} tussen *{naam}* en *{ander}* (werkgebied {werkgebied})" if ander
           else f"{NAAM.get(actie, actie)} voor *{naam}* (werkgebied {werkgebied})")
    if al_gedaan:
        return f"{kop}: dit had ik voor deze stand van het begrip al gedaan; de voorstellen staan nog open {plek} op de begripskaart."
    if aantal:
        woord = "voorstel staat" if aantal == 1 else "voorstellen staan"
        return f"{kop}: {aantal} {woord} {plek} op de begripskaart. Neem over, pas aan of wijs af."
    return f"{kop}: geen voorstel. {melding}".strip()


async def als_rij(ctx: Context, werkgebied_id: str, begrip_id: str) -> dict[str, Any] | None:
    """Een begrip dat de analist aanwees (het onderwerp), in de vorm van een rij uit `GET /v1/begrippen`.
    None als de api het niet (meer) kent."""
    try:
        b = await ctx.api.haal_begrip(werkgebied_id, begrip_id)
    except WetsanalyseApiFout as fout:
        if fout.status == 404:
            return None
        raise
    try:
        wg_naam = str((await ctx.api.haal_werkgebied(werkgebied_id)).get("naam") or "")
    except WetsanalyseApiFout:
        wg_naam = ""
    inhoud = b.get("inhoud") or {}
    return {"id": begrip_id, "naam": inhoud.get("naam") or "naamloos", "werkgebied_id": werkgebied_id,
            "werkgebied_naam": wg_naam, "status": b.get("status", ""), "definitie": inhoud.get("definitie") or "",
            "definitie_herkomst": inhoud.get("definitie_herkomst") or "",
            "uitleg": inhoud.get("uitleg") or "", "context": inhoud.get("context") or "",
            "alternatieve_termen": inhoud.get("alternatieve_termen") or [],
            "voorbeelden": inhoud.get("voorbeelden") or [],
            # Voor het waardebereik bij het uitwerken: de klasse die geldt (api `klasse_van`) en wat er al staat.
            "klasse": (b.get("klasse") or {}).get("klasse") or "", "waardebereik": inhoud.get("waardebereik") or {},
            "vervangen_door": b.get("vervangen_door") or {}}


@dataclass
class Oplossing:
    """Wat een term opleverde: één begrip, meer kandidaten (de analist kiest), of de zin die Lex zegt."""
    begrip: dict[str, Any] | None = None
    opties: list[dict[str, Any]] = field(default_factory=list)
    zin: str = ""


def _als_woorden(tekst: str) -> str:
    return " ".join(re.findall(r"\w+", _normaal(tekst)))


def in_de_vraag(rijen: list[dict[str, Any]], vraag: str) -> dict[str, Any] | None:
    """Het ene begrip waarvan de volle naam of een alternatieve term letterlijk (op woordgrenzen) in de getypte vraag
    staat; bij meer de langste naam, en alleen als die ene winnaar is. Zo wint "aantal termijnen" uit "werk het
    begrip aantal termijnen uit", ook als de term die het model doorgaf alleen "aantal" was (acceptatie 17 dec 2026).
    Anders None: dan kiest de analist."""
    q = f" {_als_woorden(vraag)} "
    treffers: list[tuple[int, dict[str, Any]]] = []
    for r in rijen:
        namen = [_als_woorden(n) for n in [r.get("naam", ""), *(r.get("alternatieve_termen") or [])]]
        lengtes = [len(n) for n in namen if n and f" {n} " in q]
        if lengtes:
            treffers.append((max(lengtes), r))
    beste = max((n for n, _ in treffers), default=0)
    winnaars = [r for n, r in treffers if n == beste]
    return winnaars[0] if len(winnaars) == 1 else None


async def los_op(ctx: Context, term: str, eerst: str, zonder: frozenset[str] = frozenset()) -> Oplossing:
    """Het begrip bij deze term, het werkgebied `eerst` voorop. `zonder`: begrippen die het niet kunnen zijn (het
    begrip waarmee vergeleken wordt). De zoekvraag van de api eist alle woorden; een term met woorden eromheen
    ("… uit de regeling") vindt dan niets, en dan zoekt het langste woord. Meer kandidaten en de getypte vraag
    (`ctx.extra["vraag"]`) noemt er precies één bij naam: dat begrip (`in_de_vraag`), geen keuzekaart."""
    rijen = (await ctx.api.zoek_begrippen(term, eerst)).get("resultaten") or []
    if not rijen and len(_woorden(term)) > 1:
        rijen = (await ctx.api.zoek_begrippen(max(_woorden(term), key=len), eerst)).get("resultaten") or []
    rijen = [r for r in rijen if r["id"] not in zonder]
    begrip, zin = kies(term, rijen, eerst)
    if begrip is not None or zin:
        return Oplossing(begrip=begrip, zin=zin)
    gevonden = naaste(term, rijen, eerst)
    if len(gevonden) == 1:
        return Oplossing(begrip=gevonden[0])
    if gevonden:
        if (genoemd := in_de_vraag(gevonden, str(ctx.extra.get("vraag") or ""))) is not None:
            return Oplossing(begrip=genoemd)
        return Oplossing(opties=gevonden[:MAX_OPTIES])
    return Oplossing(zin=f"Ik vond geen vastgelegd begrip “{term}”. Begrippen staan per werkgebied op de tab "
                         "Begrippen; open het gesprek vanuit het begrip of noem het precies.")


def intake_id(werkgebied_id: str) -> str:
    return f"{KAARTPREFIX}{werkgebied_id}"[:64]


def keuze_waarde(taak: str, begrip_id: str, ander_id: str) -> str:
    return f"{taak}:{begrip_id}:{ander_id}"


def uit_keuze(waarde: str) -> dict[str, str]:
    """De parameters van een klik op de keuzekaart. De `Invoer` van de agent toetst ze; de api het begrip."""
    taak, _, rest = (waarde or "").partition(":")
    begrip_id, _, ander_id = rest.partition(":")
    return {"taak": taak, "begrip_id": begrip_id, "ander_id": ander_id}


#: Hoe de keuzekaart het object noemt: (vraagwoord, enkelvoud, meervoud).
_SOORT = {"begrip": ("Welk", "begrip", "begrippen"), "regel": ("Welke", "regel", "regels")}


def keuzekaart(taak: str, werkgebied_id: str, term: str, opties: list[dict[str, Any]],
               begrip: dict[str, Any] | None = None, *, soort: str = "begrip", ander: str = "") -> dict[str, Any]:
    """Twijfel over welk begrip de analist bedoelt: een kaartje, geen gok (`Vraagkaart`, stap `begrip_kiezen`).
    `begrip`: het begrip dat al vaststaat; dan gaat de keuze over het begrip om mee te vergelijken.

    Dezelfde kaart dient de regels-agent (`soort="regel"`, review dec 2026): `taak` is dan `regels/<taak>` en `ander`
    het blok, zodat de klik (`supervisie._begrip_keuze`) bij die agent uitkomt. De stap blijft `begrip_kiezen`: een
    eigen stap vraagt het contract van api en werkplek."""
    woord, enkel, meer = _SOORT[soort]
    vraag = (f"Met welk begrip wil je *{begrip['naam']}* vergelijken?" if begrip
             else f"{woord} {enkel} bedoel je met “{term}”?")
    return {"intake_id": intake_id(werkgebied_id), "modus": "begrip", "soort": "vraag", "stap": "begrip_kiezen",
            "nr": 1, "totaal": 1, "vraag": vraag[:500], "vrije_tekst": False,
            "toelichting": f"Er zijn {len(opties)} {meer} die bij “{term}” passen; ik kies er niet zelf een."[:1000],
            "opties": [{"label": r["naam"][:300], "bron": {}, "omschrijving": _kort(r.get("definitie") or r.get("status", "")),
                        "waarde": (keuze_waarde(taak, begrip["id"], r["id"]) if begrip
                                   else keuze_waarde(taak, r["id"], ander))} for r in opties]}


def _kort(tekst: str, n: int = 300) -> str:
    tekst = " ".join(tekst.split())
    return tekst if len(tekst) <= n else tekst[:n - 1] + "…"


def _weigering_vooraf(actie: str, b: dict[str, Any], ander: dict[str, Any] | None) -> Uitkomst | None:
    """Wat Lex weigert vóór er iets gestart wordt: een vervangen begrip, of een vergelijking zonder (passend) ander
    begrip."""
    if b.get("status") == "vervangen":
        opvolger = (b.get("vervangen_door") or {}).get("naam", "")
        return geweigerd(actie, f"Het begrip *{b['naam']}* is vervangen" + (f" door *{opvolger}*" if opvolger else "")
                         + "; ik doe niets op een vervangen begrip. Vraag het voor de opvolger.")
    if actie == "betekenisverschil":
        if ander is None:
            return geweigerd(actie, f"Met welk begrip wil je *{b['naam']}* vergelijken? Noem het, of vraag het "
                                    "vanuit het andere begrip.")
        if ander["werkgebied_id"] != b["werkgebied_id"]:
            return geweigerd(actie, f"*{b['naam']}* en *{ander['naam']}* staan in verschillende werkgebieden; ik "
                                    "vergelijk alleen begrippen binnen één werkgebied.")
    return None


async def _wacht_op_andere_run(ctx: Context, wid: str, begrip_id: str, kr: dict[str, Any]) -> dict[str, Any]:
    """Dezelfde actie loopt al (de knop op de kaart): peil de api tot die klaar of mislukt is, of tot de wachttijd op
    is; de laatste stand terug."""
    wacht, stand = 0.0, kr
    while stand.get("status") not in ("klaar", "mislukt") and wacht < WACHT_OP_ANDERE_RUN_S:  # NOSONAR: peilt de api (ander proces); een Event werkt niet over procesgrenzen
        if ctx.gestopt():
            break
        await asyncio.sleep(PEIL_S)
        wacht += PEIL_S
        stand = await ctx.api.haal_kaartrun_stand(wid, begrip_id, kr["id"])
    return stand


async def _volg_kaart_run(ctx: Context, wid: str, begrip_id: str, kaart_run_id: str,
                          aangekondigd: str) -> tuple[str | None, tuple[int, str, dict[str, Any]]]:
    """Draai de kaart-run en volg zijn events: de statusregels als melding, en terug de foutreden (of `None`) met
    het aantal voorstellen, de melding en het onderzoek."""
    aantal, melding = 0, ""
    onderzoek: dict[str, Any] = {}
    async for ev in kaart_stroom(wid, begrip_id, kaart_run_id, ctx.run, settings=ctx.settings, user_id=ctx.user_id,
                                 api=ctx.api):
        if ev.get("type") == "status":
            # De eerste regel van de kaart-run zegt wat hierboven al staat, zonder het werkgebied: dan niet nog eens
            # (E2E 16 nov 2026, D-9: elke stap stond twee keer, met en zonder werkgebied).
            if not aangekondigd.startswith(regel := str(ev.get("message", "")).removeprefix("Lex · ")):
                ctx.melding(regel)
        elif ev.get("type") == "opgeslagen":
            aantal, melding = int(ev.get("voorstellen") or 0), str(ev.get("melding") or "")
            onderzoek = ev.get("onderzoek") or {}
        elif ev.get("type") == "error":
            return (str(ev.get("message") or "De actie op het begrip mislukte; probeer het opnieuw."),
                    (aantal, melding, onderzoek))
    return None, (aantal, melding, onderzoek)


async def kaart_kern(ctx: Context, actie: str, b: dict[str, Any], ander: dict[str, Any] | None = None,
                     *, volgende: bool = True, op_voorstel: str = "") -> Uitkomst:
    """Eén kaartactie op één begrip, als de knop op de begripskaart: `POST …/kaart-runs` en
    `begrip_kaart.kaart_stroom` (met zijn budgetpoort), of wachten als dezelfde actie al loopt. `b` en
    `ander` zijn rijen in de vorm van `GET /v1/begrippen`. Met `volgende` noemt Lex na een voorstel het
    volgende logische stuk (spoor I7); `uitwerken` zegt dat zelf aan het eind. Met `op_voorstel` (B-6) rust de actie
    op dat open definitievoorstel in plaats van op de bewaarde definitie."""
    if (weigering := _weigering_vooraf(actie, b, ander)) is not None:
        return weigering
    wid, naam, wg_naam = b["werkgebied_id"], b["naam"], b.get("werkgebied_naam", "")
    aangekondigd = (f"{NAAM.get(actie, actie)} " + (f"tussen “{naam}” en “{ander['naam']}”" if ander else f"voor “{naam}”")
                    + (f" (werkgebied {wg_naam})" if wg_naam else ""))
    ctx.melding(aangekondigd)
    try:
        kr = await ctx.api.start_kaart_run(wid, b["id"], actie, ander["id"] if ander else None,
                                           **({"op_voorstel_id": op_voorstel} if op_voorstel else {}))
    except WetsanalyseApiFout as fout:
        if fout.status not in (404, 409, 422):
            raise
        return geweigerd(actie, WEIGERING.get(fout.reden) or (fout.reden if fout.status == 404 else
                                                             "De api weigerde deze actie op dit begrip."))
    artefact = begrip_artefact(wid, b["id"], naam, kr["id"], actie)
    aantal, melding, al_gedaan, open_ = 0, "", False, False
    onderzoek: dict[str, Any] = {}
    if kr.get("status") == "klaar":
        # De api geeft een klare run alleen terug als er nog open voorstellen op staan: die tellen. Anders
        # leek een brondefinitie die al klaarstond "niets", en startte *uitwerken* het model voor scherper.
        al_gedaan = open_ = True
    elif not kr.get("nieuw"):
        # Dezelfde actie loopt al (de knop op de kaart): wacht op die uitkomst.
        ctx.melding("Deze actie loopt al; ik wacht op de uitkomst")
        stand = await _wacht_op_andere_run(ctx, wid, b["id"], kr)
        if stand.get("status") != "klaar":
            return Uitkomst(taak=actie, status="fout", artefact=artefact,
                            reden="De actie die al liep, is niet afgerond. Vraag het straks nog eens.")
        melding, al_gedaan = stand.get("melding") or "", True
    else:
        kaartfout, (aantal, melding, onderzoek) = await _volg_kaart_run(ctx, wid, b["id"], kr["id"], aangekondigd)
        if kaartfout is not None:
            return Uitkomst(taak=actie, status="fout", artefact=artefact, reden=kaartfout)
    tekst = samenvatting(actie, naam, wg_naam, aantal, melding, al_gedaan, ander["naam"] if ander else "")
    if onderzoek:                                  # spoor M: wat er naast de passages onderzocht is
        tekst += " " + betekenis.zin(onderzoek)
    if volgende and aantal and actie in VOLGENDE:
        tekst += f" {VOLGENDE[actie]}"
    return Uitkomst(taak=actie, tekst=tekst,
                    artefact=artefact, voorstellen=[kr["id"]] if aantal or open_ else [],
                    meting={"voorstellen": aantal, "model": actie in MODEL_ACTIES and not al_gedaan})
