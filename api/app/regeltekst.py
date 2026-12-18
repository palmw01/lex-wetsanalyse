"""De regeltekst van een afleidingsregel, afgeleid uit de termen (ADR-021 §2). Puur: dezelfde inhoud geeft dezelfde tekst.

De zinnen komen uit de handleiding (§3.5 b): een zin per soort, met onderwerp en tijd optioneel bij elke soort. Eén
voorwaarde staat in de zin; meer worden een lijst onder "indien aan alle volgende voorwaarden is voldaan:" of "indien aan
één van de volgende voorwaarden is voldaan:", met hooguit één groep erin. In de Markdown staan woorden vet en begrippen
cursief, naar de schrijfwijze van het boek; de Markdown geeft lijsten, nooit een tabel: het is kopieertekst. Meer gevallen
met dezelfde uitvoer staan als blokken onder elkaar, elk een eigen zin.

**Eén bron.** Elke zin wordt eerst gebouwd als lijst van **delen** (ADR-021 bijlage A, *De regelzin in delen*): tekst,
een begrip met zijn rol in de regel (uitvoer, onderwerp, tijd, invoer of operator), een woord of een waarde. De platte
tekst en de Markdown zijn een weergave van die delen; de webapp toont de delen zelf, met de begrippen aanklikbaar, en
typt de zin nooit na.
"""
from __future__ import annotations

from typing import Any

from .jas_operatoren import WOORDEN
from .jas_operatoren import herken as herken_operator
from .regel_contracts import begrippen_in_termen

ONBEKEND = "(onbekend begrip)"
#: Wat er staat waar de regel nog niets heeft (een lege uitkomst in een concept).
LEEG = "…"

Deel = dict[str, str]


def is_operator(b: dict) -> bool:
    """Een operatorbegrip: klasse Operator, of een naam of alternatieve term uit de operatorentabel."""
    return b.get("klasse") == "Operator" or herken_operator(b.get("naam", ""), *(b.get("alternatieve_termen") or [])) \
        is not None


class _Ctx:
    """Wat de zinnen nodig hebben: de namen, en (als de aanroeper ze heeft) de begrippen voor de operatorrol."""

    def __init__(self, namen: dict[str, str], begrippen: dict[str, dict] | None):
        self.namen = namen
        self.begrippen = begrippen or {}

    def begrip(self, begrip_id: str, rol: str) -> Deel:
        return {"soort": "begrip", "begrip_id": begrip_id, "naam": self.namen.get(begrip_id) or ONBEKEND, "rol": rol}

    def term_rol(self, begrip_id: str) -> str:
        b = self.begrippen.get(begrip_id) or {"naam": self.namen.get(begrip_id, "")}
        return "operator" if is_operator(b) else "invoer"


def _t(tekst: str) -> Deel:
    return {"soort": "tekst", "tekst": tekst}


def _toon(deel: Deel, md: bool) -> str:
    """Een deel als tekst: in de Markdown een begrip cursief en een woord vet."""
    soort = deel["soort"]
    if soort == "begrip":
        return f"_{deel['naam']}_" if md else deel["naam"]
    if soort == "woord":
        return f"**{deel['label']}**" if md else deel["label"]
    return deel["waarde"] if soort == "waarde" else deel["tekst"]


def tekst_van(delen: list[Deel], md: bool = False) -> str:
    """De delen van een zin achter elkaar: de regel van `tekst` (of `markdown`) zonder lijstteken en inspringing."""
    return "".join(_toon(d, md) for d in delen)


def _samen(delen: list[Deel]) -> list[Deel]:
    """Opeenvolgende tekstdelen worden één deel; lege tekstdelen vallen weg."""
    uit: list[Deel] = []
    for d in delen:
        if d["soort"] == "tekst":
            if not d["tekst"]:
                continue
            if uit and uit[-1]["soort"] == "tekst":
                uit[-1] = _t(uit[-1]["tekst"] + d["tekst"])
                continue
        uit.append(d)
    return uit


def _term(t: dict, ctx: _Ctx) -> Deel | None:
    if t["soort"] == "woord":
        code = t.get("woord") or ""
        label = str((WOORDEN.get(code) or {}).get("label") or code)
        return {"soort": "woord", "code": code, "label": label} if label else None
    if t["soort"] == "waarde":
        waarde = (t.get("waarde") or "").strip()
        return {"soort": "waarde", "waarde": waarde} if waarde else None
    bid = t.get("begrip_id", "")
    return ctx.begrip(bid, ctx.term_rol(bid))


def _uitdrukking(termen: list[dict], ctx: _Ctx) -> list[Deel]:
    """De termen als delen, met een spatie ertussen; een lege term valt weg."""
    uit: list[Deel] = []
    for d in (_term(t, ctx) for t in termen or []):
        if d is not None:
            uit += [_t(" "), d] if uit else [d]
    return uit


def uitdrukking(termen: list[dict], namen: dict[str, str], md: bool = False) -> str:
    return tekst_van(_uitdrukking(termen, _Ctx(namen, None)), md)


def _kop(verband: str) -> str:
    return "aan alle volgende voorwaarden is voldaan" if verband == "alle" \
        else "aan één van de volgende voorwaarden is voldaan"


def _voorwaarde(v: dict, ctx: _Ctx) -> list[Deel]:
    delen = _uitdrukking(v.get("termen") or [], ctx) or [_t(LEEG)]
    return [_t("niet: "), *delen] if v.get("niet") else delen


Zin = tuple[int, list[Deel]]


def _indien(groep: dict | None, ctx: _Ctx) -> tuple[list[Deel], list[Zin]]:
    """De delen "indien …" in de hoofdzin en de lijst eronder (niveau 1 en 2). Eén voorwaarde zonder groep blijft in de
    zin."""
    if not groep or not groep.get("delen"):
        return [], []
    delen = groep["delen"]
    if len(delen) == 1 and "termen" in delen[0]:
        return [_t(" indien "), *_voorwaarde(delen[0], ctx)], []
    lijst: list[Zin] = []
    for deel in delen:
        if "termen" in deel:
            lijst.append((1, _voorwaarde(deel, ctx)))
        else:
            lijst.append((1, [_t(_kop(deel.get("verband", "alle")) + ":")]))
            lijst += [(2, _voorwaarde(v, ctx)) for v in deel.get("voorwaarden") or []]
    return [_t(f" indien {_kop(groep.get('verband', 'alle'))}:")], lijst


def _hoofdletter(delen: list[Deel]) -> list[Deel]:
    """De eerste letter van de zin als hoofdletter, in het deel waar die letter staat."""
    veld = {"tekst": "tekst", "begrip": "naam", "woord": "label", "waarde": "waarde"}
    for n, d in enumerate(delen):
        tekst = d[veld[d["soort"]]]
        i = next((k for k, c in enumerate(tekst) if c.isalpha()), None)
        if i is not None:
            return [*delen[:n], {**d, veld[d["soort"]]: tekst[:i] + tekst[i].upper() + tekst[i + 1:]}, *delen[n + 1:]]
    return delen


def _met_lidwoord(inhoud: dict, uitvoer: Deel) -> list[Deel]:
    lidwoord = inhoud.get("lidwoord", "de")
    return [_t(f"{lidwoord} "), uitvoer] if lidwoord else [uitvoer]


def _hoofdzin(inhoud: dict, geval: dict, ctx: _Ctx) -> list[Deel]:
    """De zin van de soort zonder de voorwaarden (ADR-021 §2)."""
    uitvoer = ctx.begrip(inhoud["uitvoer_begrip_id"], "uitvoer")
    onderwerp_id = inhoud.get("onderwerp_begrip_id") or ""
    onderwerp = ctx.begrip(onderwerp_id, "onderwerp")
    tijd = [_t(" in een "), ctx.begrip(inhoud["tijd_begrip_id"], "tijd")] if inhoud.get("tijd_begrip_id") else []
    uitkomst = _uitdrukking(geval.get("uitkomst") or [], ctx)
    soort = inhoud["soort"]
    if soort == "rekenregel":
        van = [_t(" van een "), onderwerp] if onderwerp_id else []
        return [*_met_lidwoord(inhoud, uitvoer), *van, *tijd, _t(" moet berekend worden als "),
                *(uitkomst or [_t(LEEG)])]
    if soort == "specialisatie":
        return [_t("een "), onderwerp if onderwerp_id else _t("(onderwerp)"), _t(" is "), uitvoer, *tijd]
    # beslisregel
    if onderwerp_id:
        kaal = " ".join(t.get("waarde", "") for t in geval.get("uitkomst") or []).casefold()
        if not uitkomst or kaal == "waar":
            return [_t("een "), onderwerp, _t(" heeft "), uitvoer, *tijd]
        if kaal == "onwaar":
            return [_t("een "), onderwerp, _t(" heeft geen "), uitvoer, *tijd]
        return [*_met_lidwoord(inhoud, uitvoer), _t(" van een "), onderwerp, *tijd, _t(" is "), *uitkomst]
    # Een beslisregel zonder uitkomst zegt wanneer de uitvoer waar is (handleiding §3.5.5 c).
    return [*_met_lidwoord(inhoud, uitvoer), *tijd, _t(" is "), *(uitkomst or [_t("waar")])]


def _zinnen(inhoud: dict, geval: dict, ctx: _Ctx) -> list[Zin]:
    """De zinnen van één geval: de hoofdzin (niveau 0) en de voorwaarden eronder (niveau 1 en 2)."""
    indien, lijst = _indien(geval.get("voorwaarden"), ctx)
    hoofd = _hoofdletter(_samen([*_hoofdzin(inhoud, geval, ctx), *indien, *([] if lijst else [_t(".")])]))
    return [(0, hoofd), *((n, _samen(d)) for n, d in lijst)]


_TEKEN = {False: "• ", True: "- "}


def _regel(niveau: int, delen: list[Deel], md: bool) -> str:
    """Een zin als regel van `tekst` (of `markdown`): met lijstteken en inspringing onder de hoofdzin."""
    teken = "  " * (niveau - 1) + _TEKEN[md] if niveau else ""
    return teken + tekst_van(delen, md)


def regeltekst(inhoud: dict[str, Any], namen: dict[str, str],
               begrippen: dict[str, dict] | None = None) -> dict[str, Any]:
    """`{tekst, markdown, gevallen: [{label, tekst, zinnen: [{niveau, delen}]}]}`. `namen`: begrip-id → naam van alles
    wat de regel noemt. `begrippen` (optioneel, id → begrip met klasse en alternatieve termen) maakt een operatorbegrip
    herkenbaar aan zijn klasse en alternatieve termen; zonder herkent de zin een operator alleen aan zijn naam."""
    ctx = _Ctx(namen, begrippen)
    tekst: list[str] = []
    markdown: list[str] = []
    per_geval: list[dict[str, Any]] = []
    meer = len(inhoud["gevallen"]) > 1
    for n, g in enumerate(inhoud["gevallen"]):
        label = g.get("label", "")
        zinnen = _zinnen(inhoud, g, ctx)
        regels = [_regel(niveau, delen, False) for niveau, delen in zinnen]
        per_geval.append({"label": label, "tekst": "\n".join(regels),
                          "zinnen": [{"niveau": niveau, "delen": delen} for niveau, delen in zinnen]})
        if n:
            tekst.append("")
            markdown.append("")
        if meer and label:
            tekst.append(f"{label}:")
            markdown.append(f"**{label}**")
        tekst += regels
        markdown += [_regel(niveau, delen, True) for niveau, delen in zinnen]
    return {"tekst": "\n".join(tekst), "markdown": "\n".join(markdown), "gevallen": per_geval}


def genoemde_begrippen(inhoud: dict[str, Any]) -> list[str]:
    """Elk begrip dat de regel noemt, in de volgorde van de regel, één keer: regelbegrip, uitvoer, onderwerp, tijd, de
    termen en de waarden van de voorbeelden."""
    ids = [inhoud["regelbegrip_id"], inhoud["uitvoer_begrip_id"], inhoud.get("onderwerp_begrip_id") or "",
           inhoud.get("tijd_begrip_id") or "", *begrippen_in_termen(inhoud)]
    ids += [w["begrip_id"] for v in inhoud.get("voorbeelden") or [] for w in v.get("waarden") or []]
    return list(dict.fromkeys(i for i in ids if i))
