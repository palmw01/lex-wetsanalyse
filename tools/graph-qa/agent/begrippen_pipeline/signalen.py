"""Signalen uit termen, definities en verwijzingen (ADR-004).

Elk signaal is een hypothese over een paar formuleringen met één stuk bewijs: een code, een
richting (steun / tegen / onbeslist) en een ordinale sterkte. Wat er uiteindelijk met een paar
gebeurt, beslist de beslistabel; hier wordt alleen waargenomen.

| code | hypothese | richting, sterkte | wanneer |
|---|---|---|---|
| `ZELFDE_TERM` | zelfde betekenis | steun, zwak | dezelfde genormaliseerde term, geen van beide beperkt of een zin |
| `ZELFDE_BEPALING` | zelfde betekenis | steun, sterk | idem, en in dezelfde bronnode: één betekenis per bepaling (een aanname – de groep wordt geel) |
| `WETTELIJKE_TERM` | zelfde betekenis | steun, sterk | een term die de wet vastlegt, gebruikt binnen het bereik van die definitie |
| `UITBREIDING_MEDE` | zelfde betekenis | steun, sterk | "verstaat mede onder X" naast de definitie van X |
| `ANDERE_DEFINITIE` | zelfde betekenis | tegen, sterk | twee definities van dezelfde term met elk een eigen bron |
| `BUITEN_BEREIK` | zelfde betekenis | tegen, middel | de term wordt gebruikt buiten het bereik van zijn definitie |
| `BEREIK_ONBEKEND` | zelfde betekenis | onbeslist, zwak | de definitie heeft geen herkenbaar bereik |
| `AFWIJKENDE_KWALIFICATIE` | zelfde betekenis | tegen, sterk | "in afwijking van … geldt … als X": hier betekent X iets anders |
| `OPSOMMING_IN_DEFINITIE` | hiërarchie | steun, sterk | "X: A, B en C" – A, B en C zijn soorten X |
| `BEPERKTE_TERM` | hiërarchie | steun, middel | "een X die …": een soort van de wettelijke term X |
| `MEDE_VERSTAAN` | inclusie | steun, sterk | "onder X wordt mede verstaan Y" |
| `BEDOELD_IN` | zelfde betekenis | steun, sterk | "Y, bedoeld in onderdeel c" wijst de formulering met dezelfde kern daar aan |
| `AANWIJZEND` | zelfde betekenis | steun, sterk | "die X" wijst terug naar X (direct, of via "als bedoeld in") |
| `NIET_AANGEMERKT` | uitsluiting (+ tegen zelfde) | steun, sterk | aanhef "… als X niet wordt aangemerkt:" boven een opsomming |
| `SPECIALISATIE_IN_TERM` | hiërarchie | steun, middel | "andere X" naast "X": een bepalend woord maakt een soort |
| `GENUS_IN_DEFINITIE` | hiërarchie | steun, middel | "X: de Y die …": de definitie noemt een andere term als soortbegrip |
| `BEREKENING_IN_BEPALING` | zelfde betekenis | onbeslist, zwak | naast `ZELFDE_BEPALING`: de bepaling bewerkt de term zelf (een homoniem door berekening, Wetsanalyse 3a) |

Met een **onderzoek** (spoor M) tellen ook de definities in de contextbronnen (`uit_contextdefinities`):
dezelfde term binnen het bereik van één contextdefinitie is `WETTELIJKE_TERM` (de wet legt het verband,
ook zonder anker in het manifest), en een paar waarvan één passage buiten dat bereik valt
`BUITEN_BEREIK`. Zonder onderzoek komt er niets bij.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from .definities import (
    VERSIE as DEF_VERSIE, WettelijkeTerm, bronnen_onder, definiens, definitie_van, genus_van_mede, regeling_van,
    verwijst_door, verwijzing_na, wettelijke_termen,
)
from .model import Bewijs, Hypothese, Manifest, Onderzoek, Polariteit, Sterkte, Taalanalyse
from .landing import is_waarde
from .taal import geen_begrip

VERSIE = "12"

_AFWIJKING = re.compile(r"\bin afwijking\b.*?\b(?:lid|leden|artikel|artikelen)\b", re.IGNORECASE | re.DOTALL)
_GELDT_ALS = re.compile(r"\bgeldt\b.*?\bals\s+(?P<term>[\w-]+)", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class Signaal:
    hypothese: Hypothese
    van: str
    naar: str
    bewijs: Bewijs


def _b(code: str, pol: Polariteit, sterkte: Sterkte, regel: str, fragment: str = "",
       bron_iri: str = "", detail: str = "") -> Bewijs:
    return Bewijs(code=code, polariteit=pol, sterkte=sterkte, regel=regel,
                  versie=f"{VERSIE}/{DEF_VERSIE}", fragment=fragment, bron_iri=bron_iri, detail=detail)


def _zelfde(van: str, naar: str, bewijs: Bewijs) -> Signaal:
    a, b = sorted((van, naar))
    return Signaal(Hypothese.ZELFDE_BETEKENIS, a, b, bewijs)


def _klasse_twijfel(manifest: Manifest, a: str, b: str, regel_van: str) -> list[Signaal]:
    """Twee formuleringen van een andere JAS-klasse zijn niet vanzelf één begrip: een begrip hoort bij één klasse, en
    hetzelfde woord in twee klassen is vaak een homoniem (M01 h.6; M02 §3.5.2a: een gelijke formulering met een andere
    betekenis krijgt een eigen begrip). Een vraag aan de jurist, nooit stil samen. Termijnen, 15 dec 2026: "termijn"
    werd één groep van achttien passages uit vijf klassen (afleidingsregels, het aantal termijnen, de
    betalingstermijn). `regel_van` noemt het bewijs dat ze samenbracht."""
    ka, kb = manifest.formulering(a).jas_klasse, manifest.formulering(b).jas_klasse
    # Een brondefinitie legt de term vast die elders in een andere klasse gebruikt wordt: dat is dezelfde betekenis.
    if ka == kb or "Brondefinitie" in (ka, kb):
        return []
    return [_zelfde(a, b, _b("ANDERE_KLASSE", Polariteit.ONBESLIST, Sterkte.ZWAK, "begrip.klasse.anders",
                             " / ".join(sorted((ka, kb))), detail=regel_van))]


#: Klassen waarvan dezelfde term in een ander artikel een andere grootheid kan zijn (M01 h.6).
HOMONIEM_KLASSEN = frozenset({"Variabele en variabelewaarde", "Parameter en parameterwaarde"})


def zelfde_term(manifest: Manifest, taal: dict[str, Taalanalyse]) -> list[Signaal]:
    """Dezelfde term is een aanleiding om te vergelijken (zwak). Binnen één bronnode is het meer: in
    één lid of onderdeel draagt hetzelfde woord dezelfde betekenis, tenzij iets dat doorbreekt
    ("one sense per discourse", ADR-004). Dat is sterke steun, maar geen wet: de groep wordt geel
    (`groeperen.AANNAMES`), en tegenbewijs wint zoals altijd.

    Over bepalingen heen geldt hetzelfde als de klasse gelijk is (`ZELFDE_KLASSE`; handleiding §3.5.2a en boek h.6: een
    gelijke formulering is één begrip, tenzij een berekening, een andere afbakening of een andere klasse een homoniem
    aanwijst). Termijnen, 15 dec 2026: van 66 twijfelvragen waren er 45 "voorlopige aanslag" tegen "voorlopige
    aanslag". Een andere aanvulling ("het eind van de maand", "het eind van de eerste maand") is een vraag
    (`ANDERE_AANVULLING`), en een term die de zin buiten de markering beperkt (`Taalanalyse.zinsbeperkt`: "de in de
    voorgaande leden gestelde termijnen") telt niet mee: dat is de homoniem uit de referentieset (R19)."""
    per: dict[str, list[str]] = {}
    for f in manifest.formuleringen:
        t = taal[f.element_id]
        # Een waarde of duur ("4 procent") landt bij haar begrip (V1) en is geen term om te vergelijken.
        if not t.beperkt and not t.zin and not geen_begrip(f, t) and not is_waarde(f):
            per.setdefault(t.term, []).append(f.element_id)
    uit = []
    for term, ids in sorted(per.items()):
        ids = sorted(ids)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                uit.append(_zelfde(a, b, _b("ZELFDE_TERM", Polariteit.STEUN, Sterkte.ZWAK,
                                            "begrip.term.gelijk", term)))
                fa, fb = manifest.formulering(a), manifest.formulering(b)
                bron = fa.bron_iri
                if bron != fb.bron_iri and fa.jas_klasse in HOMONIEM_KLASSEN and fb.jas_klasse in HOMONIEM_KLASSEN:
                    # Dezelfde naam voor een variabele of parameter in twee artikelen, en één ervan beperkt of
                    # berekent haar: vaak een homoniem (M01 h.6). Een vraag aan de jurist, nooit stil samen.
                    for iri in (bron, fb.bron_iri):
                        if hit := _berekening(manifest.bron(iri).tekst, term):
                            uit.append(_zelfde(a, b, _b("HOMONIEM_VARIABELE", Polariteit.ONBESLIST, Sterkte.ZWAK,
                                                        hit[0], hit[1], iri)))
                            break
                va, vb = taal[a].aanvulling, taal[b].aanvulling
                if va and vb and va != vb:
                    uit.append(_zelfde(a, b, _b("ANDERE_AANVULLING", Polariteit.ONBESLIST, Sterkte.ZWAK,
                                                "begrip.term.andere_aanvulling", f"{va} / {vb}")))
                if bron == fb.bron_iri:
                    uit.append(_zelfde(a, b, _b("ZELFDE_BEPALING", Polariteit.STEUN, Sterkte.STERK,
                                                "begrip.term.zelfde_bepaling", term, bron)))
                    # Bewerkt de bepaling de term zelf, dan is "één betekenis per bepaling" niet vanzelf
                    # waar: het resultaat van de berekening kan een eigen begrip zijn. Een vraag, geen nee.
                    if hit := _berekening(manifest.bron(bron).tekst, term):
                        uit.append(_zelfde(a, b, _b("BEREKENING_IN_BEPALING", Polariteit.ONBESLIST, Sterkte.ZWAK,
                                                    hit[0], hit[1], bron)))
                elif _zelfde_klasse(manifest, taal, a, b, term):
                    uit.append(_zelfde(a, b, _b("ZELFDE_KLASSE", Polariteit.STEUN, Sterkte.STERK,
                                                "begrip.term.zelfde_klasse", term, detail=fa.jas_klasse)))
                # Een andere klasse: met sterk bewijs een vraag, met alleen het gelijke woord geen begrip samen
                # (`besluit` rij Z-KLASSE-ANDERS).
                uit.extend(_klasse_twijfel(manifest, a, b, "begrip.term.zelfde_bepaling" if bron == fb.bron_iri
                                           else "begrip.term.gelijk"))
    return uit


def _zelfde_klasse(manifest: Manifest, taal: dict[str, Taalanalyse], a: str, b: str, term: str) -> bool:
    """Mag een gelijke term in twee bepalingen op de aanname "zelfde klasse, zelfde begrip" samen? Alleen met een
    volledige parse, in dezelfde klasse, zonder andere aanvulling, zonder beperking in de zin, en zonder berekening op
    de term in een van beide bepalingen (een homoniem volgens het boek, h.6). Een bovengrens (`BOVENGRENS`: "een
    voorlopige aanslag opleggen tot ten hoogste het bedrag …", Awr 13 lid 1) begrenst het bedrag maar maakt geen nieuwe
    grootheid: die houdt de aanname niet tegen (besluit jurist, Termijnen 15 dec 2026)."""
    fa, fb, ta, tb = manifest.formulering(a), manifest.formulering(b), taal[a], taal[b]
    return (fa.jas_klasse == fb.jas_klasse and not ta.gedegradeerd and not tb.gedegradeerd
            and not (ta.aanvulling and tb.aanvulling and ta.aanvulling != tb.aanvulling)
            and not ta.zinsbeperkt and not tb.zinsbeperkt
            and not any(_homoniem_berekening(manifest.bron(f.bron_iri).tekst, term) for f in (fa, fb)))


#: Een berekeningsregel die alleen een bovengrens stelt: geen homoniem voor `_zelfde_klasse`.
BOVENGRENS = "betekenis.berekening.niet_hoger"


def _homoniem_berekening(tekst: str, term: str) -> bool:
    hit = _berekening(tekst, term)
    return hit is not None and hit[0] != BOVENGRENS


def _berekening(tekst: str, term: str) -> tuple[str, str] | None:
    from .betekenis import berekening          # betekenis importeert de keten niet, maar wel het model
    return berekening(tekst, term)


def uit_contextdefinities(manifest: Manifest, taal: dict[str, Taalanalyse],
                          onderzoek: Onderzoek | None) -> list[Signaal]:
    """Definities in de contextbronnen (spoor M): zonder anker in het manifest, maar met een bereik."""
    if onderzoek is None:
        return []
    uit: list[Signaal] = []
    for bron in onderzoek.bronnen:
        d = definitie_van(bron)
        if d is None or d[1] not in ("definitie", "mede"):
            continue
        termen, _soort, bereik = d
        for term in termen:
            ids = [f.element_id for f in manifest.formuleringen
                   if (taal[f.element_id].term == term or " ".join(f.tekst.lower().split()) == term)
                   and not taal[f.element_id].beperkt and not taal[f.element_id].zin]
            fragment = f"{term} ({bereik.formule or 'bereik onbekend'})"
            for i, a in enumerate(sorted(ids)):
                for b in sorted(ids)[i + 1:]:
                    binnen = (bereik.omvat(manifest.formulering(a).bron_iri), bereik.omvat(manifest.formulering(b).bron_iri))
                    if None in binnen:
                        bw = _b("BEREIK_ONBEKEND", Polariteit.ONBESLIST, Sterkte.ZWAK, "begrip.definitie.context",
                                fragment, bron.bron_iri)
                    elif all(binnen):
                        bw = _b("WETTELIJKE_TERM", Polariteit.STEUN, Sterkte.STERK, "begrip.definitie.context",
                                fragment, bron.bron_iri)
                    elif any(binnen):
                        bw = _b("BUITEN_BEREIK", Polariteit.TEGEN, Sterkte.MIDDEL, "begrip.definitie.context",
                                fragment, bron.bron_iri)
                    else:
                        continue
                    uit.append(_zelfde(a, b, bw))
    return uit


def _gebruik(manifest: Manifest, taal: dict[str, Taalanalyse], term: str) -> list[str]:
    return sorted(f.element_id for f in manifest.formuleringen if taal[f.element_id].term == term)


def _gebruik_signalen(manifest: Manifest, taal: dict[str, Taalanalyse], w: WettelijkeTerm) -> list[Signaal]:
    """Elk gebruik van de term: binnen het bereik van de definitie hetzelfde begrip, erbuiten niet, en zonder bekend
    bereik onbeslist."""
    uit: list[Signaal] = []
    ankers = [w.anker] if w.anker else []
    for eid in _gebruik(manifest, taal, w.term):
        if eid == w.anker or taal[eid].beperkt:     # een beperkte formulering is een soort
            continue
        f = manifest.formulering(eid)
        binnen = w.bereik.omvat(f.bron_iri)
        fragment = f"{w.term} ({w.bereik.formule or 'bereik onbekend'})"
        for anker in ankers:
            if binnen is None:
                uit.append(_zelfde(anker, eid, _b("BEREIK_ONBEKEND", Polariteit.ONBESLIST,
                                                  Sterkte.ZWAK, "begrip.definitie.bereik",
                                                  fragment, w.bron_iri)))
            elif binnen:
                uit.append(_zelfde(anker, eid, _b("WETTELIJKE_TERM", Polariteit.STEUN,
                                                  Sterkte.STERK, "begrip.definitie.gebruik",
                                                  fragment, w.bron_iri)))
            else:
                uit.append(_zelfde(anker, eid, _b("BUITEN_BEREIK", Polariteit.TEGEN,
                                                  Sterkte.MIDDEL, "begrip.definitie.bereik",
                                                  fragment, w.bron_iri)))
    return uit


def _beperkte_signalen(manifest: Manifest, taal: dict[str, Taalanalyse], w: WettelijkeTerm) -> list[Signaal]:
    """Een beperkte formulering met de kern van de term is een soort van die term."""
    uit: list[Signaal] = []
    if w.anker:
        for f in manifest.formuleringen:
            t = taal[f.element_id]
            if t.beperkt and t.kern == w.term and f.element_id != w.anker \
                    and w.bereik.omvat(f.bron_iri):
                uit.append(Signaal(Hypothese.HIERARCHIE, w.anker, f.element_id,
                                   _b("BEPERKTE_TERM", Polariteit.STEUN, Sterkte.MIDDEL,
                                      "begrip.definitie.beperking", f.tekst, f.bron_iri)))
    return uit


def _mede_signalen(manifest: Manifest, w: WettelijkeTerm, gewone: list[WettelijkeTerm]) -> list[Signaal]:
    """"Onder X wordt mede verstaan": X omvat het genus, en het is een uitbreiding van de gewone definitie van X in
    dezelfde regeling."""
    uit: list[Signaal] = []
    genus = genus_van_mede(manifest, w)
    if genus:
        uit.append(Signaal(Hypothese.INCLUSIE, w.anker, genus,
                           _b("MEDE_VERSTAAN", Polariteit.STEUN, Sterkte.STERK,
                              "begrip.definitie.mede", manifest.formulering(genus).tekst,
                              w.bron_iri)))
    for g in gewone:
        if g.term == w.term and g.anker and regeling_van(g.bron_iri) == regeling_van(w.bron_iri):
            uit.append(_zelfde(g.anker, w.anker, _b(
                "UITBREIDING_MEDE", Polariteit.STEUN, Sterkte.STERK,
                "begrip.definitie.mede", w.term, w.bron_iri)))
    return uit


def _homoniemen(gewone: list[WettelijkeTerm]) -> list[Signaal]:
    """Dezelfde term, elders anders gedefinieerd: geen hetzelfde begrip."""
    uit: list[Signaal] = []
    for i, a in enumerate(gewone):
        for b in gewone[i + 1:]:
            if a.term == b.term and a.bron_iri != b.bron_iri and a.anker and b.anker:
                uit.append(_zelfde(a.anker, b.anker, _b(
                    "ANDERE_DEFINITIE", Polariteit.TEGEN, Sterkte.STERK, "begrip.definitie.homoniem",
                    a.term, b.bron_iri)))
    return uit


def uit_definities(manifest: Manifest, taal: dict[str, Taalanalyse],
                   wts: list[WettelijkeTerm] | None = None) -> list[Signaal]:
    wts = wettelijke_termen(manifest, taal) if wts is None else wts
    uit: list[Signaal] = []
    gewone = [w for w in wts if w.soort == "definitie"]

    for w in wts:
        if w.soort == "niet":
            continue
        uit += _gebruik_signalen(manifest, taal, w)
        uit += _beperkte_signalen(manifest, taal, w)
        if w.soort == "opsomming" and w.definitie_anker:
            uit.append(Signaal(Hypothese.HIERARCHIE, w.definitie_anker, w.anker,
                               _b("OPSOMMING_IN_DEFINITIE", Polariteit.STEUN, Sterkte.STERK,
                                  "begrip.definitie.opsomming", w.term, w.bron_iri)))
        if w.soort == "mede" and w.anker:
            uit += _mede_signalen(manifest, w, gewone)

    uit += _homoniemen(gewone)
    return uit


def afwijkende_kwalificatie(manifest: Manifest, taal: dict[str, Taalanalyse],
                            wts: list[WettelijkeTerm]) -> list[Signaal]:
    """"Voor de toepassing van deze wet geldt, in afwijking van het eerste lid, als X: …"."""
    uit = []
    for bron in manifest.bronnen:
        if not _AFWIJKING.search(bron.tekst) or not (m := _GELDT_ALS.search(bron.tekst)):
            continue
        for f in manifest.formuleringen:
            if f.bron_iri != bron.bron_iri:
                continue
            term = taal[f.element_id].term
            if term != m.group("term").lower():
                continue
            for w in wts:
                if w.term == term and w.anker and w.anker != f.element_id and w.soort != "opsomming":
                    uit.append(_zelfde(w.anker, f.element_id, _b(
                        "AFWIJKENDE_KWALIFICATIE", Polariteit.TEGEN, Sterkte.STERK,
                        "begrip.definitie.afwijking", bron.tekst[:120], bron.bron_iri)))
    return uit


_NIET_AANGEMERKT = re.compile(r"\bals\s+(?P<term>[\w-]+)\s+(?:niet\s+wordt|wordt\s+niet)\s+aangemerkt\s*:\s*$",
                              re.IGNORECASE)


def uitsluiting_in_aanhef(manifest: Manifest, taal: dict[str, Taalanalyse],
                          wts: list[WettelijkeTerm]) -> list[Signaal]:
    """"… met dien verstande dat als medebewoner niet wordt aangemerkt: 1° de partner …"."""
    uit = []
    for bron in manifest.bronnen:
        if not (m := _NIET_AANGEMERKT.search(bron.aanhef)):
            continue
        term = m.group("term").lower()
        boven = next((w.anker for w in sorted(wts, key=lambda w: w.soort != "definitie")
                      if w.term == term and w.anker and w.bereik.omvat(bron.bron_iri)), "")
        items = sorted((f for f in manifest.formuleringen if f.bron_iri == bron.bron_iri and f.start <= 4),
                       key=lambda f: (f.start, -f.eind))
        if not boven or not items:
            continue
        item = items[0].element_id
        uit.append(Signaal(Hypothese.UITSLUITING, boven, item, _b(
            "NIET_AANGEMERKT", Polariteit.STEUN, Sterkte.STERK, "begrip.uitsluiting.aanhef",
            m.group(0), bron.bron_iri)))
        uit.append(_zelfde(boven, item, _b(
            "NIET_AANGEMERKT", Polariteit.TEGEN, Sterkte.STERK, "begrip.uitsluiting.aanhef",
            m.group(0), bron.bron_iri)))
    return uit


def _aangewezen(manifest: Manifest, taal: dict[str, Taalanalyse], doel: str, kern: str,
                term: str) -> list[str]:
    """Formuleringen in de doelbron(nen) met dezelfde term, of met dezelfde kern als de verwijzende term kaal is ("de
    aanslag, bedoeld in …"). Een term met een eigen bepaling ("een voorlopige aanslag als bedoeld in artikel 9") wijst
    geen andere samenstelling aan: Termijnen, 15 dec 2026, kwam "een voorlopige conserverende aanslag" zo in de groep
    "voorlopige aanslag"."""
    uit = []
    for bron in bronnen_onder(manifest, doel):
        for f in manifest.formuleringen:
            t = taal[f.element_id]
            # Een zinsvorm (een hele afleidingsregel, een rechtsfeit) is geen term: haar begrip begint met een
            # werkwoord ("bepalen …"), zoals bij `zelfde_term`.
            if f.bron_iri == bron.bron_iri and not t.zin and (t.term == term or (term == kern and t.kern == kern)):
                uit.append(f.element_id)
    return sorted(uit)


def uit_verwijzingen(manifest: Manifest, taal: dict[str, Taalanalyse]) -> list[Signaal]:
    uit: list[Signaal] = []
    for f in manifest.formuleringen:
        t = taal[f.element_id]
        if t.zin:
            # Een "bedoeld in" midden in een hele zin hoort bij een woord in die zin, niet bij de zin: anders werden
            # drie zinnen samen het begrip "afwijking" (Termijnen, 15 dec 2026).
            continue
        bron = manifest.bron(f.bron_iri)
        # "Y, bedoeld in onderdeel c": de verwijzing staat in of direct achter de formulering.
        for begin in sorted({m.start() for m in re.finditer(r",?\s*(?:als\s+)?bedoeld\s+in\b",
                                                             bron.tekst[f.start:f.eind + 40])}):
            positie = f.start + begin
            if positie > f.eind + 3:
                continue
            doel = verwijzing_na(manifest, f.bron_iri, bron.tekst[positie:])
            for g in _aangewezen(manifest, taal, doel, t.kern, t.term) if doel else []:
                if g != f.element_id:
                    uit.append(_zelfde(f.element_id, g, _b(
                        "BEDOELD_IN", Polariteit.STEUN, Sterkte.STERK, "begrip.verwijzing.bedoeld_in",
                        bron.tekst[positie:positie + 60].strip(" ,"), f.bron_iri, doel)))
                    uit.extend(_klasse_twijfel(manifest, f.element_id, g, "begrip.verwijzing.bedoeld_in"))
            break
        # "die X" wijst terug; is het antecedent zelf een formulering, of verwijst het verder?
        if t.aanwijzend and t.antecedent_start is not None and t.antecedent_eind is not None:
            for form in manifest.formuleringen:
                if form.bron_iri == f.bron_iri and form.element_id != f.element_id and \
                        form.start <= t.antecedent_start and form.eind >= t.antecedent_eind:
                    uit.append(_zelfde(f.element_id, form.element_id, _b(
                        "AANWIJZEND", Polariteit.STEUN, Sterkte.STERK, "begrip.verwijzing.aanwijzend",
                        f.tekst, f.bron_iri)))
                    uit.extend(_klasse_twijfel(manifest, f.element_id, form.element_id,
                                               "begrip.verwijzing.aanwijzend"))
            doel = verwijzing_na(manifest, f.bron_iri, bron.tekst[t.antecedent_eind:])
            for g in _aangewezen(manifest, taal, doel, t.kern, t.term) if doel else []:
                if g != f.element_id:
                    uit.append(_zelfde(f.element_id, g, _b(
                        "AANWIJZEND", Polariteit.STEUN, Sterkte.STERK, "begrip.verwijzing.aanwijzend",
                        bron.tekst[t.antecedent_start:t.antecedent_eind + 60].strip(), f.bron_iri,
                        doel)))
                    uit.extend(_klasse_twijfel(manifest, f.element_id, g, "begrip.verwijzing.aanwijzend"))
    return uit


_MAX_PER_TERM = 3
_LIDWOORD = re.compile(r"^(?:de|het|een)\s+", re.IGNORECASE)
_EERSTE_WOORDEN = re.compile(r"[\w-]+")
#: Na het soortbegrip volgt de afbakening; een komma of "en" is een opsomming, en dan zijn het juist de soorten.
_AFBAKENING = {"die", "dat", "welke", "waarvan", "waarop", "waarbij", "waarin"}


def _termen_met_passages(manifest: Manifest, taal: dict[str, Taalanalyse]) -> dict[str, list[str]]:
    per: dict[str, list[str]] = {}
    for f in manifest.formuleringen:
        t = taal[f.element_id]
        if not t.beperkt and not t.zin and not geen_begrip(f, t) and not is_waarde(f):
            per.setdefault(t.term, []).append(f.element_id)
    return {term: sorted(ids)[:_MAX_PER_TERM] for term, ids in sorted(per.items())}


def specialisatie_in_term(manifest: Manifest, taal: dict[str, Taalanalyse],
                          wts: Sequence[WettelijkeTerm] = ()) -> list[Signaal]:
    """"andere bankrekening" naast "bankrekening": een term met een bepalend woord erbij is een soort van zijn kern, als
    die kern ook zelf een term is. Middel: een voorstel, geen wet (geel). Per term een paar passages: de relatie gaat
    over groepen, en `groeperen` houdt er per paar groepen één over. Twee termen uit dezelfde opsomming zijn
    nevenschikt: daar zegt de wet zelf dat ze soorten naast elkaar zijn, ook als de een de kern van de ander is."""
    per = _termen_met_passages(manifest, taal)
    naast = {(a.term, b.term) for a in wts for b in wts
             if a.soort == b.soort == "opsomming" and a.bron_iri == b.bron_iri}
    uit = []
    for term, ids in per.items():
        kern = taal[ids[0]].kern
        if term == kern or kern not in per or (term, kern) in naast:
            continue
        for boven in per[kern]:
            for onder in ids:
                uit.append(Signaal(Hypothese.HIERARCHIE, boven, onder, _b(
                    "SPECIALISATIE_IN_TERM", Polariteit.STEUN, Sterkte.MIDDEL, "begrip.hierarchie.specialisatie",
                    f"{term} → {kern}", manifest.formulering(onder).bron_iri)))
    return uit


def genus_in_definitie(manifest: Manifest, taal: dict[str, Taalanalyse], onderzoek: Onderzoek | None) -> list[Signaal]:
    """Een definitie die begint met een andere term ("aanslag: de belastingaanslag die …") maakt de gedefinieerde term een
    soort van die term. Uit de begripsbepalingen in het manifest en het onderzoek."""
    per = _termen_met_passages(manifest, taal)
    uit = []
    for bron in (*manifest.bronnen, *(onderzoek.bronnen if onderzoek else ())):
        d = definitie_van(bron)
        tekst = definiens(bron)
        if d is None or d[1] != "definitie" or not tekst or verwijst_door(tekst, d[0]):
            continue
        woorden = [w.lower() for w in _EERSTE_WOORDEN.findall(_LIDWOORD.sub("", tekst))[:4]]
        genus = next((" ".join(woorden[:n]) for n in (3, 2, 1) if " ".join(woorden[:n]) in per
                      and woorden[n:n + 1] and woorden[n] in _AFBAKENING), "")
        for term in d[0]:
            if not genus or term == genus or term not in per:
                continue
            for boven in per[genus]:
                for onder in per[term]:
                    uit.append(Signaal(Hypothese.HIERARCHIE, boven, onder, _b(
                        "GENUS_IN_DEFINITIE", Polariteit.STEUN, Sterkte.MIDDEL, "begrip.hierarchie.genus",
                        f"{term}: {genus} …", bron.bron_iri)))
    return uit


def alle(manifest: Manifest, taal: dict[str, Taalanalyse]) -> list[Signaal]:
    """Alle signalen van deze stap, in vaste volgorde."""
    wts = wettelijke_termen(manifest, taal)
    return [*zelfde_term(manifest, taal), *uit_definities(manifest, taal, wts),
            *afwijkende_kwalificatie(manifest, taal, wts), *uitsluiting_in_aanhef(manifest, taal, wts),
            *uit_verwijzingen(manifest, taal)]
