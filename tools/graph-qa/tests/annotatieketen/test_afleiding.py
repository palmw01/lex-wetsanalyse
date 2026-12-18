"""Wat een afleidingsregel afleidt, en geen tweede afleidingsregel voor dezelfde uitvoer (besluit gebruiker 18 dec 2026;
skill afleidingsregels.md, *Eén regel per uitvoer*). Een geneste afleidingsregel met een andere uitvoer blijft staan:
"zoveel gelijke termijnen als …" levert het aantal, "gelijke termijnen" het bedrag per termijn."""
from __future__ import annotations

import json

from agent.jas_pipeline.afleiding import afleidt_uit, gelijke_uitvoer, ontdubbel_afleiding
from agent.jas_pipeline.besluit import Beslissing
from agent.jas_pipeline.kandidaten import CandidateStatus, Evidence


def _bewijs(code: str, **detail) -> Evidence:
    return Evidence(detector="functies", code=code, detail=json.dumps(detail))


def test_de_uitvoer_komt_uit_het_bewijs_en_wordt_nooit_geraden():
    zoveel = _bewijs("CALCULATION_QUANTITY", uitkomst={"start": 7, "eind": 24, "tekst": "gelijke termijnen"})
    assert afleidt_uit("Afleidingsregel", [zoveel]) == "aantal gelijke termijnen"
    assert afleidt_uit("Afleidingsregel", [_bewijs("CALCULATION_ASSIGNMENT", uitkomst="tarief")]) == "tarief"
    assert afleidt_uit("Afleidingsregel", [_bewijs("CALCULATION_CALENDAR_POSITION", uitkomst="vervaldag")]) == "vervaldag"
    # Een datumregel leidt het tijdstip van de toestand af (meting 18 dec 2026, IW 1990 art. 9 lid 7).
    datum = _bewijs("DATE_ASSIGNMENT", toestand="invorderbaar", uitkomst={"start": 3, "eind": 15, "tekst": "invorderbaar"})
    assert afleidt_uit("Afleidingsregel", [datum]) == "tijdstip invorderbaar"
    # Een andere klasse, geen uitkomst, onleesbaar of tegenstrijdig bewijs: leeg.
    assert afleidt_uit("Rechtsfeit", [zoveel]) == ""
    assert afleidt_uit("Afleidingsregel", [_bewijs("CALCULATION_APPLICABILITY", segment=[0, 4])]) == ""
    assert afleidt_uit("Afleidingsregel", [Evidence(detector="f", code="CALCULATION_ASSIGNMENT", detail="geen json")]) == ""
    assert afleidt_uit("Afleidingsregel", [zoveel, _bewijs("CALCULATION_ASSIGNMENT", uitkomst="tarief")]) == ""


def test_gelijke_uitvoer_negeert_hoofdletters_en_witruimte_maar_leeg_is_nooit_gelijk():
    assert gelijke_uitvoer("Aantal  termijnen", "aantal termijnen ")
    assert not gelijke_uitvoer("aantal termijnen", "bedrag per termijn")
    assert not gelijke_uitvoer("", "")


def _voorstel(kid: str, s: int, e: int, afleidt: str, klasse: str = "Afleidingsregel", iri: str = "urn:lid") -> dict:
    return {"klasse": klasse, "afleidt": afleidt, "ankers": [{"bron_iri": iri, "start": s, "eind": e}],
            "trace": {"kandidaat": {"id": kid}}}


def _besluit(kid: str) -> Beslissing:
    return Beslissing(kandidaat_id=kid, label=kid, status=CandidateStatus.ACCEPTED, klasse="Afleidingsregel", door="regel")


def test_een_geneste_afleidingsregel_met_dezelfde_uitvoer_valt_af():
    vs = [_voorstel("lang", 0, 60, "aantal termijnen"), _voorstel("midden", 5, 40, "Aantal termijnen"),
          _voorstel("kort", 7, 24, "aantal termijnen"),
          # Een andere uitvoer, een andere bron, een andere klasse of geen uitvoer: blijft staan.
          _voorstel("bedrag", 7, 24, "bedrag per termijn"), _voorstel("elders", 7, 24, "aantal termijnen", iri="urn:ander"),
          _voorstel("var", 7, 24, "aantal termijnen", klasse="Variabele en variabelewaarde"), _voorstel("leeg", 7, 24, "")]
    bs = [_besluit(v["trace"]["kandidaat"]["id"]) for v in vs]
    over, besluiten, verworpen = ontdubbel_afleiding(vs, bs)
    assert verworpen == {"midden": "lang", "kort": "lang"}
    assert [v["trace"]["kandidaat"]["id"] for v in over] == ["lang", "bedrag", "elders", "var", "leeg"]
    weg = {b.kandidaat_id: b for b in besluiten if b.status is CandidateStatus.REJECTED}
    assert set(weg) == {"midden", "kort"} and weg["kort"].reden == "DUBBELE_UITVOER:lang" and weg["kort"].klasse == ""


def test_dezelfde_span_of_meer_ankers_is_geen_nesting():
    gelijk = [_voorstel("a", 0, 10, "x"), _voorstel("b", 0, 10, "x")]
    assert ontdubbel_afleiding(gelijk, [_besluit("a"), _besluit("b")])[2] == {}
    twee = {**_voorstel("c", 2, 5, "x"), "ankers": [{"bron_iri": "urn:lid", "start": 2, "eind": 5}] * 2}
    assert ontdubbel_afleiding([_voorstel("a", 0, 10, "x"), twee], [_besluit("a"), _besluit("c")])[2] == {}
