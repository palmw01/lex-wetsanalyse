"""Van beslissingen naar voorstellen (ADR-004): groepen, relaties en vragen.

- **Groepen**: union-find over de zelfde-betekenis-kandidaten met uitkomst *link*. Daarna per groep
  een controle: ligt er tussen twee leden een *non-link* (sterk tegenbewijs), dan wordt de groep
  niet stil geknipt maar geel voorgelegd, met het conflict erbij. Een optimale verdeling zoeken
  onder must- en cannot-links is in het algemeen NP-volledig, en de keuze hoort bij de jurist.
- **Relaties**: per hypothese en per paar *groepen* één voorstel. Een relatie vanuit twee leden
  van dezelfde groep (de definitie en haar mede-definitie) is dezelfde relatie; de kleinste
  element-id's blijven als representant.
- **Vragen**: zelfde-betekenis-kandidaten met uitkomst *possible link*, één per paar groepen. Een
  vraag vervalt als beide al in één groep staan, of als er tussen hun groepen al sterk tegenbewijs
  ligt: dan is de vraag beantwoord.

Een groep die alleen op een aanname rust (`AANNAMES`: dezelfde term in dezelfde bepaling of dezelfde klasse), is geel:
sterke steun, maar niet doordat de wet het zegt.

Een formulering die geen groep met een ander vormt, krijgt toch een voorstel als ze een begrip verwacht (`enkel`,
een groep van één; plan begrippen-uit-markeringen S3 stap 1), behalve in een twijfelvraag: daar is de vraag het
voorstel; met een twijfelachtige naam (`naam_twijfel`) is ze geel. En de operatoren uit de uitdrukkingstabel vormen één
groep per operator (`operator`, stap 4). Wat dat bepaalt, staat in `landing.py`.

Een link of non-link van het model (fase C, `verdieping.py`) loopt door dezelfde functie. Een groep
die op een model-link rust, is altijd geel: het model stelt voor, de jurist beslist.
"""
from __future__ import annotations

from collections import defaultdict

from .model import (
    Aandacht, Besluit, Beslissing, Betekenisgroep, Hypothese, Kandidaat, Polariteit, Relatie, Sterkte, Vraag,
)
from .uitleg import uitleg

VERSIE = "5"


# Codes die een groep vormen zonder dat de wet het verband legt.
AANNAMES = frozenset({"ZELFDE_BEPALING", "ZELFDE_KLASSE"})


def _op_aanname(k: Kandidaat) -> bool:
    """De link rust alleen op een aanname: geen sterke steun buiten `AANNAMES`."""
    sterk = {b.code for b in k.bewijs if b.polariteit is Polariteit.STEUN and b.sterkte is Sterkte.STERK}
    return bool(sterk) and sterk <= AANNAMES


class _UnionFind:
    def __init__(self, items: list[str]):
        self.ouder = {x: x for x in items}

    def wortel(self, x: str) -> str:
        while self.ouder[x] != x:
            self.ouder[x] = self.ouder[self.ouder[x]]
            x = self.ouder[x]
        return x

    def verbind(self, a: str, b: str) -> None:
        ra, rb = self.wortel(a), self.wortel(b)
        if ra != rb:
            self.ouder[max(ra, rb)] = min(ra, rb)        # deterministisch: kleinste id is wortel


def _verbind(uf: _UnionFind, zelfde: list[Kandidaat], beslissingen: dict[str, Beslissing]) -> list[Kandidaat]:
    """Eerst wat de wet of het bewijs verbindt, dan wat op een aanname rust; een aanname verbindt nooit twee groepen
    waartussen tegenbewijs staat (een NON_LINK), want anders wint de aanname via een omweg (f22 kwam zo via
    "zelfde term, zelfde klasse" toch bij de brondefinitie f01). Geeft de links terug."""
    linkt = [k for k in zelfde if beslissingen[k.id].besluit is Besluit.LINK]
    gescheiden = [k for k in zelfde if beslissingen[k.id].besluit is Besluit.NON_LINK]
    for k in linkt:
        if not _op_aanname(k):
            uf.verbind(*k.leden)
    for k in linkt:
        if _op_aanname(k) and not _tegenbewijs(uf, gescheiden, *k.leden):
            uf.verbind(*k.leden)
    return linkt


def _tegenbewijs(uf: _UnionFind, gescheiden: list[Kandidaat], a: str, b: str) -> bool:
    """Staat er tegenbewijs tussen de groep van a en die van b?"""
    ra, rb = uf.wortel(a), uf.wortel(b)
    return ra != rb and any({uf.wortel(k.van), uf.wortel(k.naar)} == {ra, rb} for k in gescheiden)


# De uitleg van een voorstel zonder kandidaatpaar heeft dezelfde vorm als die uit de beslistabel (`uitleg.uitleg`): een
# regel met de richting en de regelcode, en een regel met het besluit.
ENKEL = ("voor (sterk): één formulering, die in het werkgebied geen tweede keer voorkomt met dezelfde betekenis "
         "[begrip.landing.enkel]",
         "besluit groep (begrip.landing.enkel): een groep van één, het voorstel is één begrip")


# Een groep van één waarvan de naam geen naamwoordgroep uit de tekst is (`landing.naam_twijfel`): geel, want groen zou
# zeggen dat de naam klopt (meting na bundel 2: "zaak zover", "ook mogelijk", "weken dagtekening" stonden groen).
ENKEL_TWIJFEL = (ENKEL[0],
                 "tegen (zwak): de naam is geen aaneengesloten naamwoordgroep uit de tekst, of de formulering is een "
                 "zinsvorm waarvan de naam nog geformuleerd moet worden [begrip.landing.naam]",
                 "besluit groep (begrip.landing.naam): een groep van één, de naam ter beoordeling")


def _operator_uitleg(code: str) -> tuple[str, ...]:
    return (f"voor (sterk): operator {code.replace('_', ' ')}, een taalpatroon uit de uitdrukkingstabel "
            "[begrip.landing.operator]",
            "besluit groep (begrip.landing.operator): elke formulering van deze operator is hetzelfde operatorbegrip")


def _enkel(ids: list[str], twijfel: bool) -> Betekenisgroep:
    return Betekenisgroep.maak(ids, [], aandacht=Aandacht.GEEL if twijfel else Aandacht.GROEN,
                               uitleg=ENKEL_TWIJFEL if twijfel else ENKEL)


def groepeer(element_ids: list[str], kandidaten: list[Kandidaat], beslissingen: dict[str, Beslissing],
             enkel: frozenset[str] = frozenset(), operator: dict[str, str] | None = None,
             naam_twijfel: frozenset[str] = frozenset()) -> tuple[list[Betekenisgroep], list[Relatie], list[Vraag]]:
    operator = operator or {}
    uf = _UnionFind(sorted(element_ids))
    for code in sorted(set(operator.values())):
        ids = sorted(x for x, c in operator.items() if c == code and x in uf.ouder)
        for x in ids[1:]:
            uf.verbind(ids[0], x)
    zelfde = [k for k in kandidaten if k.hypothese is Hypothese.ZELFDE_BETEKENIS]
    linkt = _verbind(uf, zelfde, beslissingen)

    leden: dict[str, list[str]] = defaultdict(list)
    for x in sorted(element_ids):
        leden[uf.wortel(x)].append(x)

    tegen = [k for k in zelfde if beslissingen[k.id].besluit is Besluit.NON_LINK]
    # Een formulering in een twijfelvraag krijgt geen groep van één: de vraag (samen of apart) is haar voorstel.
    in_vraag = {x for k in zelfde if beslissingen[k.id].besluit is Besluit.POSSIBLE_LINK for x in (k.van, k.naar)}
    groepen = []
    for wortel, ids in sorted(leden.items()):
        code = operator.get(ids[0], "")
        if code and all(operator.get(x) == code for x in ids):
            groepen.append(Betekenisgroep.maak(ids, [], aandacht=Aandacht.GROEN, uitleg=_operator_uitleg(code)))
            continue
        if len(ids) < 2:
            if ids[0] in enkel and ids[0] not in in_vraag:
                groepen.append(_enkel(ids, ids[0] in naam_twijfel))
            continue
        links = [k for k in linkt if uf.wortel(k.van) == wortel and uf.wortel(k.naar) == wortel]
        conflicten = [k for k in tegen if uf.wortel(k.van) == wortel and uf.wortel(k.naar) == wortel]
        groepen.append(Betekenisgroep.maak(
            ids, [k.id for k in links], [k.id for k in conflicten],
            Aandacht.GEEL if conflicten or any(beslissingen[k.id].door == "model" or _op_aanname(k) for k in links)
            else Aandacht.GROEN,
            uitleg([*links, *conflicten], beslissingen)))

    # Relaties: één per (hypothese, groep van, groep naar).
    per_sleutel: dict[tuple, list[Kandidaat]] = defaultdict(list)
    for k in kandidaten:
        if k.hypothese is Hypothese.ZELFDE_BETEKENIS:
            continue
        if beslissingen[k.id].besluit is Besluit.NON_LINK:
            continue
        per_sleutel[(k.hypothese, uf.wortel(k.van), uf.wortel(k.naar))].append(k)
    relaties = []
    for (hyp, _, _), ks in sorted(per_sleutel.items(), key=lambda kv: (kv[0][0].value, kv[0][1], kv[0][2])):
        ks = sorted(ks, key=lambda k: (k.van, k.naar))
        groen = any(beslissingen[k.id].besluit is Besluit.LINK for k in ks)
        rep = next((k for k in ks if beslissingen[k.id].besluit is Besluit.LINK), ks[0])
        relaties.append(Relatie(kandidaat_id=rep.id, hypothese=hyp, van=rep.van, naar=rep.naar,
                                aandacht=Aandacht.GROEN if groen else Aandacht.GEEL,
                                uitleg=uitleg(ks, beslissingen)))

    # Vragen: één per paar groepen, niet als het al beantwoord is.
    beantwoord = {frozenset((uf.wortel(k.van), uf.wortel(k.naar))) for k in tegen}
    vragen: dict[frozenset, Vraag] = {}
    for k in sorted(zelfde, key=lambda k: (k.van, k.naar)):
        if beslissingen[k.id].besluit is not Besluit.POSSIBLE_LINK:
            continue
        paar = frozenset((uf.wortel(k.van), uf.wortel(k.naar)))
        if len(paar) == 1 or paar in beantwoord or paar in vragen:
            continue
        vragen[paar] = Vraag(kandidaat_id=k.id, van=k.van, naar=k.naar,
                             regel=beslissingen[k.id].regel, uitleg=uitleg([k], beslissingen))
    return groepen, relaties, sorted(vragen.values(), key=lambda v: (v.van, v.naar))
