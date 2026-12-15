"""Beslistabel, groeperen en de keten zelf (ADR-004)."""
from __future__ import annotations

import json

import pytest

from agent.begrippen_pipeline import besluit, groeperen, keten
from agent.begrippen_pipeline.model import (
    Aandacht, Besluit, Bewijs, Hypothese, Kandidaat, Polariteit, Sterkte,
)
from agent.jas_pipeline.taal.provider import NullProvider
from eval import begrippen_eval as be


def _bw(code="X", pol=Polariteit.STEUN, st=Sterkte.STERK) -> Bewijs:
    return Bewijs(code=code, polariteit=pol, sterkte=st, regel="r", versie="1")


def _k(hyp, a, b, *bewijs) -> Kandidaat:
    return Kandidaat.maak(hyp, a, b, list(bewijs))


Z = Hypothese.ZELFDE_BETEKENIS
S, T, O = Polariteit.STEUN, Polariteit.TEGEN, Polariteit.ONBESLIST
STERK, MIDDEL, ZWAK = Sterkte.STERK, Sterkte.MIDDEL, Sterkte.ZWAK


@pytest.mark.parametrize("hyp, bewijs, uitkomst, rij", [
    (Z, [_bw(st=STERK)], Besluit.LINK, "Z-STERK-SCHOON"),
    (Z, [_bw(st=STERK), _bw(pol=T, st=STERK)], Besluit.NON_LINK, "Z-TEGEN-STERK"),
    (Z, [_bw(st=STERK), _bw(pol=T, st=MIDDEL)], Besluit.POSSIBLE_LINK, "Z-STERK-MET-TWIJFEL"),
    (Z, [_bw(st=STERK), _bw(pol=O, st=ZWAK)], Besluit.POSSIBLE_LINK, "Z-STERK-MET-TWIJFEL"),
    (Z, [_bw(st=ZWAK)], Besluit.POSSIBLE_LINK, "Z-ANDERS"),
    (Z, [_bw(st=ZWAK), _bw(pol=O, st=ZWAK, code="ANDERE_KLASSE")], Besluit.NON_LINK, "Z-KLASSE-ANDERS"),
    (Z, [_bw(st=STERK), _bw(pol=O, st=ZWAK, code="ANDERE_KLASSE")], Besluit.POSSIBLE_LINK, "Z-STERK-MET-TWIJFEL"),
    (Hypothese.HIERARCHIE, [_bw(st=STERK)], Besluit.LINK, "R-STERK"),
    (Hypothese.HIERARCHIE, [_bw(st=MIDDEL)], Besluit.POSSIBLE_LINK, "R-MIDDEL"),
    (Hypothese.HIERARCHIE, [_bw(st=ZWAK)], Besluit.NON_LINK, "R-TE-ZWAK"),
    (Hypothese.KWALIFICATIE, [_bw(st=STERK), _bw(pol=T, st=MIDDEL)], Besluit.NON_LINK, "R-TEGEN"),
])
def test_beslistabel(hyp, bewijs, uitkomst, rij):
    b = besluit.beslis(_k(hyp, "a", "b", *bewijs))
    assert (b.besluit, b.regel) == (uitkomst, rij)


def test_elke_familie_heeft_een_vangnetrij():
    leeg = besluit.Profiel(frozenset(), frozenset())
    for familie in ("zelfde", "relatie"):
        assert [r for r in besluit.TABEL if r.voor == familie][-1].past(leeg)


def test_een_relatie_volgens_de_wet_gaat_voor_op_een_groep():
    z = _k(Z, "a", "b", _bw())
    h = _k(Hypothese.HIERARCHIE, "a", "b", _bw())
    b = besluit.beslis_alle([z, h])
    assert (b[z.id].besluit, b[z.id].regel) == (Besluit.POSSIBLE_LINK, "Z-RELATIE-GAAT-VOOR")
    assert b[h.id].besluit is Besluit.LINK


def test_conflict_binnen_een_groep_wordt_geel_voorgelegd_niet_geknipt():
    ab, bc = _k(Z, "a", "b", _bw()), _k(Z, "b", "c", _bw())
    ac = _k(Z, "a", "c", _bw(), _bw(pol=T))
    ks = [ab, bc, ac]
    groepen, _, vragen = groeperen.groepeer(["a", "b", "c"], ks, besluit.beslis_alle(ks))
    assert len(groepen) == 1
    g = groepen[0]
    assert g.leden == ("a", "b", "c") and g.aandacht is Aandacht.GEEL and g.conflicten == (ac.id,)
    assert vragen == []


def test_vraag_eenmaal_per_paar_groepen_en_niet_als_beantwoord():
    ab = _k(Z, "a", "b", _bw())                         # a~b een groep
    ac, bc = _k(Z, "a", "c", _bw(st=ZWAK)), _k(Z, "b", "c", _bw(st=ZWAK))   # twee keer dezelfde vraag
    ad = _k(Z, "a", "d", _bw(st=ZWAK))
    bd = _k(Z, "b", "d", _bw(pol=T))                    # maar groep–d is al beantwoord
    ks = [ab, ac, bc, ad, bd]
    _, _, vragen = groeperen.groepeer(list("abcd"), ks, besluit.beslis_alle(ks))
    assert [(v.van, v.naar) for v in vragen] == [("a", "c")]


def test_relaties_tussen_leden_van_dezelfde_groep_tellen_een_keer():
    ab = _k(Z, "a", "b", _bw())
    ac = _k(Hypothese.HIERARCHIE, "a", "c", _bw(st=MIDDEL))
    bc = _k(Hypothese.HIERARCHIE, "b", "c", _bw(st=MIDDEL))
    ks = [ab, ac, bc]
    _, relaties, _ = groeperen.groepeer(list("abc"), ks, besluit.beslis_alle(ks))
    assert [(r.van, r.naar, r.aandacht) for r in relaties] == [("a", "c", Aandacht.GEEL)]


# --- de keten op de referentieset -----------------------------------------------------------

@pytest.fixture(scope="module")
def manifest():
    bronnen, cases, _ = be.laad()
    return be.manifest_uit(bronnen, cases)


@pytest.fixture(scope="module")
def uitkomst(manifest):
    pytest.importorskip("spacy")
    from agent.jas_pipeline.taal.provider import SpacyProvider
    p = SpacyProvider("nl_core_news_md")
    if p.analyseer("x").gedegradeerd:
        pytest.skip("nl_core_news_md niet geïnstalleerd (uv sync --extra nlp)")
    return keten.analyseer(manifest, p)


def _samen(u, a, b) -> bool:
    return any(a in g.leden and b in g.leden for g in u.groepen)


@pytest.mark.parametrize("a, b", [("f18", "f19"),     # homoniem 'termijnen'
                                  ("f01", "f22"),     # afwijkende kwalificatie (lid 3)
                                  ("f01", "f21"),     # gelijkgesteld is geen synoniem
                                  ("f01", "f03"),     # 'de aanslag' is een soort, geen synoniem
                                  ("f01", "f20")])    # beperkte term is een soort
def test_acceptatie_nooit_samengevoegd(uitkomst, a, b):
    assert not _samen(uitkomst, a, b)


def test_acceptatie_elke_groep_en_relatie_heeft_uitleg_met_regel(uitkomst):
    for x in (*uitkomst.groepen, *uitkomst.relaties, *uitkomst.vragen):
        assert x.uitleg and any("[begrip." in r for r in x.uitleg) and \
            any(r.startswith("besluit ") for r in x.uitleg)


def test_acceptatie_groepen_alleen_uit_link(uitkomst):
    besl = {b.kandidaat_id: b.besluit for b in uitkomst.beslissingen}
    assert all(besl[k] is Besluit.LINK for g in uitkomst.groepen for k in g.kandidaten)


def test_acceptatie_bitgelijk_bij_herhaling(manifest, uitkomst):
    from agent.jas_pipeline.taal.provider import SpacyProvider
    opnieuw = keten.analyseer(manifest, SpacyProvider("nl_core_news_md"))

    def dump(u):
        return json.dumps([[g.model_dump() for g in u.groepen], [r.model_dump() for r in u.relaties],
                           [v.model_dump() for v in u.vragen], [b.model_dump() for b in u.beslissingen]],
                          sort_keys=True, default=str)
    assert dump(opnieuw) == dump(uitkomst)


def test_meldingen_per_fase(manifest):
    gemeld = []
    keten.analyseer(manifest, NullProvider(), melding=lambda f, s, ms: gemeld.append(f))
    assert gemeld == ["Taalanalyse", "Signalen", "Groeperen"]


def test_zonder_parser_draait_de_keten_gedegradeerd_en_zegt_dat(manifest):
    u = keten.analyseer(manifest, NullProvider())
    assert u.meting["gedegradeerd"] == len(manifest.formuleringen)
    assert not _samen(u, "f18", "f19") and not _samen(u, "f01", "f22")


# --- acceptatie 15 okt 2026: dezelfde term in dezelfde bepaling, en zinnen ---------------------

def test_iw_art_9_zelfde_term_in_een_lid_wordt_een_gele_groep_en_zinnen_doen_niet_mee():
    """Op acceptatie gaf werkgebied *Termijnen* (IW art. 9 lid 1 en 5) 0 groepen en 17 twijfelvragen:
    elk paar met dezelfde term was een vraag, ook binnen één lid, en hele zinnen deden mee als term.
    Nu: één gele groep per term per lid, en alleen tussen de leden nog een vraag."""
    import hashlib
    import re as _re
    from agent.begrippen_pipeline.model import Bron, Formulering, Manifest
    from agent.jas_pipeline.taal.provider import SpacyProvider
    pytest.importorskip("spacy")
    p = SpacyProvider("nl_core_news_md")
    if p.analyseer("x").gedegradeerd:
        pytest.skip("nl_core_news_md niet geïnstalleerd (uv sync --extra nlp)")
    bronnen, _, _ = be.laad("v1")
    L1, L5 = "urn:bwb:BWBR0004770:artikel:9:lid:1", "urn:bwb:BWBR0004770:artikel:9:lid:5"
    tekst = {b["bron_iri"]: b["tekst"] for b in bronnen["bronnen"] if b["bron_iri"] in (L1, L5)}
    spec = [(L1, "het aanslagbiljet", 0), (L5, "het aanslagbiljet", 0), (L5, "het aanslagbiljet", 1),
            (L5, "het aanslagbiljet", 2), (L5, "de inkomstenbelasting", 0), (L5, "de inkomstenbelasting", 1),
            (L5, "de toepassing van de eerste volzin", 0),
            (L5, "Indien de toepassing van de eerste volzin niet leidt tot meer dan één termijn", 0),
            (L5, "De eerste termijn vervalt één maand na de dagtekening van het aanslagbiljet", 0),
            (L5, "De eerste termijn", 0), (L5, "de dagtekening van het aanslagbiljet", 0), (L1, "de dagtekening", 0)]
    fs = []
    for i, (iri, deel, n) in enumerate(spec):
        s = [m.start() for m in _re.finditer(_re.escape(deel), tekst[iri])][n]
        fs.append(Formulering(element_id=f"e{i:02d}", bron_iri=iri, start=s, eind=s + len(deel), tekst=deel,
                              jas_klasse="Rechtsobject"))
    m = Manifest(bronnen=tuple(Bron(bron_iri=i, tekst=t, bron_hash=hashlib.sha256(t.encode()).hexdigest())
                               for i, t in tekst.items()), formuleringen=tuple(fs))
    uit = keten.analyseer(m, p)
    groepen = {g.leden: g for g in uit.groepen}
    # Bundel 2: een formulering die nergens anders in deze betekenis voorkomt, is een groep van één (groen).
    # "De toepassing van de eerste volzin" (e06) verwijst naar een volzin en is geen begrip (`geen_begrip.yaml`,
    # Termijnen 15 dec 2026).
    # Sinds 15 dec 2026 komt "het aanslagbiljet" uit lid 1 (e00) erbij: dezelfde term en klasse in een andere bepaling
    # is in beginsel één begrip (ZELFDE_KLASSE), ook een aanname, dus geel.
    assert set(groepen) == {("e00", "e01", "e02", "e03"), ("e04", "e05"), ("e09",), ("e10", "e11")}
    assert all(g.aandacht is Aandacht.GEEL for g in uit.groepen if len(g.leden) > 1)  # een aanname, geen wet
    assert all(g.aandacht is Aandacht.GROEN for g in uit.groepen if len(g.leden) == 1)
    assert any("Zelfde term in dezelfde bepaling" in r for r in groepen[("e00", "e01", "e02", "e03")].uitleg)
    assert any("begrip.term.zelfde_klasse" in r for r in groepen[("e00", "e01", "e02", "e03")].uitleg)
    # "de dagtekening" in lid 1 staat in de zin voor "de dagtekening van het aanslagbiljet": die beperking wijst nergens
    # naar terug, dus is het hetzelfde begrip als "de dagtekening van het aanslagbiljet" in lid 5 (Termijnen, 15 dec
    # 2026); de zinnen (e07, e08) komen nergens in voor.
    assert not uit.vragen
    genoemd = {e for v in uit.vragen for e in (v.van, v.naar)} | {e for g in uit.groepen for e in g.leden}
    assert not genoemd & {"e07", "e08"}


def test_een_aanname_verbindt_geen_groepen_met_tegenbewijs_ertussen():
    """In de referentieset kwam f22 (andere kwalificatie dan de brondefinitie f01) via "zelfde term, zelfde klasse"
    met een andere vermelding toch bij f01. Een aanname mag tegenbewijs niet via een omweg opzijzetten."""
    from agent.begrippen_pipeline.model import Beslissing

    def k(van, naar, code, pol, sterkte):
        return Kandidaat.maak(Hypothese.ZELFDE_BETEKENIS, van, naar,
                              [Bewijs(code=code, polariteit=pol, sterkte=sterkte, regel="r", versie="1")])
    wet = k("a", "b", "WETTELIJKE_TERM", Polariteit.STEUN, Sterkte.STERK)
    aanname = k("b", "c", "ZELFDE_KLASSE", Polariteit.STEUN, Sterkte.STERK)
    tegen = k("a", "c", "AFWIJKENDE_KWALIFICATIE", Polariteit.TEGEN, Sterkte.STERK)
    besl = {wet.id: Beslissing(kandidaat_id=wet.id, besluit=Besluit.LINK, regel="Z-STERK-SCHOON"),
            aanname.id: Beslissing(kandidaat_id=aanname.id, besluit=Besluit.LINK, regel="Z-STERK-SCHOON"),
            tegen.id: Beslissing(kandidaat_id=tegen.id, besluit=Besluit.NON_LINK, regel="Z-TEGEN-STERK")}
    groepen, _, _ = groeperen.groepeer(["a", "b", "c"], [wet, aanname, tegen], besl)
    assert [g.leden for g in groepen] == [("a", "b")]
