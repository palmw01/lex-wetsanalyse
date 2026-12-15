"""Waar een markering landt zonder groep met een ander (plan begrippen-uit-markeringen, S3 stap 1, 4 en 5)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent.begrippen_pipeline import landing
from agent.begrippen_pipeline.landing import Landing, bepaal, is_waarde, operator_van, operatornaam
from agent.begrippen_pipeline.model import Bron, Formulering, Manifest, Taalanalyse

SKILL = Path(__file__).resolve().parents[4] / ".claude" / "skills" / "wetsanalyse" / "begripverwachting.json"

TEKST = ("De belastingaanslag is invorderbaar zes weken na de dagtekening, vermeerderd met de rente van "
         "4 procent over het tijdvak.")
IRI = "urn:bwb:BWBR0004770:artikel:9:lid:1"
LOS = "urn:bwb:BWBR0004770:artikel:10"
LOS_TEKST = "Het bedrag is € 50."


def _f(eid: str, tekst: str, klasse: str, *, iri: str = IRI, bron: str = TEKST) -> Formulering:
    s = bron.index(tekst)
    return Formulering(element_id=eid, bron_iri=iri, start=s, eind=s + len(tekst), tekst=tekst, jas_klasse=klasse)


def _taal(f: Formulering, *, zin: bool = False) -> Taalanalyse:
    term = f.tekst.lower()
    return Taalanalyse(element_id=f.element_id, kern=term.split()[-1], term=term, zin=zin)


def _manifest(*fs: Formulering) -> Manifest:
    bronnen = (Bron(bron_iri=IRI, tekst=TEKST, bron_hash="h1"), Bron(bron_iri=LOS, tekst=LOS_TEKST, bron_hash="h2"))
    return Manifest(bronnen=bronnen, formuleringen=fs)


def test_de_klassen_zijn_die_van_de_skill():
    skill = json.loads(SKILL.read_text(encoding="utf-8"))
    verwacht = {k for k, v in skill["klassen"].items() if v["verwacht"] == "begrip"}
    assert verwacht == landing.VERWACHT_BEGRIP
    assert set(skill["klassen"]) >= landing.OOK_WAARDE


@pytest.mark.parametrize(("tekst", "klasse", "waarde"), [
    ("zes weken", "Tijdsaanduiding", True),
    ("telkens twee maanden", "Tijdsaanduiding", True),
    ("4 procent", "Parameter en parameterwaarde", True),
    ("€ 50", "Parameter en parameterwaarde", True),
    ("nihil", "Variabele en variabelewaarde", True),
    ("het tijdvak", "Tijdsaanduiding", False),
    ("zes weken", "Rechtsobject", False),
])
def test_is_waarde(tekst, klasse, waarde):
    f = Formulering(element_id="x", bron_iri=IRI, start=0, eind=len(tekst), tekst=tekst, jas_klasse=klasse)
    assert is_waarde(f) is waarde


def test_operator_uit_de_uitdrukkingstabel():
    op = _f("o", "vermeerderd met", "Operator")
    assert operator_van(op) == "som"
    assert operator_van(_f("x", "vermeerderd met", "Rechtsobject")) == ""
    assert operatornaam("groter_dan") == "groter dan"


def test_bepaal_groep_van_een_operator_en_waarden():
    aanslag = _f("a", "belastingaanslag", "Rechtsobject")
    duur = _f("d", "zes weken", "Tijdsaanduiding")
    op = _f("o", "vermeerderd met", "Operator")
    rente = _f("r", "de rente", "Variabele en variabelewaarde")
    pct = _f("p", "4 procent", "Parameter en parameterwaarde")
    tijdvak = _f("t", "het tijdvak", "Tijdsaanduiding")
    zin = _f("z", "is invorderbaar", "Rechtsfeit")
    los = _f("l", "€ 50", "Parameter en parameterwaarde", iri=LOS, bron=LOS_TEKST)
    fs = (aanslag, duur, op, rente, pct, tijdvak, zin, los)
    taal = {f.element_id: _taal(f, zin=f is zin) for f in fs}
    uit = bepaal(_manifest(*fs), taal)
    assert isinstance(uit, Landing)
    assert uit.enkel == {"a", "r", "t"}
    assert uit.operator == {"o": "som"}
    # De duur vóór de eerste ankerklasse landt op het eerstvolgende anker; het percentage op het dichtstbijzijnde ervoor.
    assert uit.anker == {"d": "r", "p": "r"}
    assert uit.zonder_anker == ("l",)


def test_omvattend_anker_wint():
    tekst = "het tijdvak van zes weken"
    bron = Bron(bron_iri=IRI, tekst=tekst, bron_hash="h")
    tv = Formulering(element_id="t", bron_iri=IRI, start=0, eind=len(tekst), tekst=tekst, jas_klasse="Tijdsaanduiding")
    duur = Formulering(element_id="d", bron_iri=IRI, start=tekst.index("zes"), eind=len(tekst), tekst="zes weken",
                       jas_klasse="Tijdsaanduiding")
    uit = bepaal(Manifest(bronnen=(bron,), formuleringen=(tv, duur)), {"t": _taal(tv), "d": _taal(duur)})
    assert uit.anker == {"d": "t"}


def test_zonder_taalanalyse_geen_landing():
    a = _f("a", "belastingaanslag", "Rechtsobject")
    assert bepaal(_manifest(a), {}) == Landing()


def test_de_landingsmeting_telt_wat_echt_landt():
    """Review bundel 2: `enkel` telt geen operatorgroep, en een waarde telt pas als geland als haar anker in een groep
    staat (een anker in een twijfelvraag krijgt nog geen voorstel)."""
    from types import SimpleNamespace

    from agent.begrippen_pipeline.keten import _landingsmeting
    land = Landing(enkel=frozenset({"a"}), operator={"o": "som"}, anker={"w1": "a", "w2": "t"}, zonder_anker=("w3",))
    groepen = [SimpleNamespace(leden=("a",)), SimpleNamespace(leden=("o",))]
    assert _landingsmeting(land, groepen) == {"enkel": 1, "enkel_geel": 0, "operatoren": 1, "waarden": 1, "waarde_zonder_groep": 1,
                                              "waarde_zonder_anker": 1}


def test_een_groep_van_een_en_een_operator_hebben_een_uitleg_met_regel():
    """Review bundel 2: ook deze groepen hebben de vorm van de uitleg (een regel met de regel, een besluitregel)."""
    from agent.begrippen_pipeline.groeperen import ENKEL, _operator_uitleg
    from agent.begrippen_pipeline.groeperen import ENKEL_TWIJFEL
    for uitleg in (ENKEL, ENKEL_TWIJFEL, _operator_uitleg("groter_dan")):
        assert any("[begrip." in r for r in uitleg) and any(r.startswith("besluit ") for r in uitleg)
    assert "groter dan" in _operator_uitleg("groter_dan")[0]


def test_het_voorstel_noemt_het_anker_van_elke_waarde():
    """Review bundel 2: splitst de jurist een groep, dan landt een waarde bij het begrip van haar anker (`waarde_bij`)."""
    from types import SimpleNamespace

    from agent.begrippen_run import voorstel
    land = Landing(operator={"o": "som"}, anker={"w": "o", "x": "elders"})
    uit = voorstel(_manifest(), SimpleNamespace(taal=()), ("o",), land=land)
    assert uit == {"naam": "som", "operator": "som", "generiek": True, "waarden": ["w"], "waarde_bij": {"w": "o"}}


@pytest.mark.parametrize("code", sorted(__import__("agent.jas_operatoren", fromlist=["OPERATOREN"]).OPERATOREN))
def test_de_naam_van_een_operatorbegrip_rekent(code):
    """Een groep operatoren krijgt de naam van de operator ("som", "termijn na"); een geaccordeerd operatorbegrip
    rekent ook zonder alternatieve termen (review 11 dec 2026: "de operator ‘som’ kent de evaluator niet")."""
    from agent.jas_operatoren import herken

    assert herken(operatornaam(code)) == code


def test_twee_waarden_met_dezelfde_eenheid_zijn_geen_betekenisgroep():
    """"4 procent" en "8 procent" landen elk bij hun begrip (V1); dezelfde eenheid maakt ze geen term om te vergelijken."""
    from agent.begrippen_pipeline import signalen

    tekst = "De rente is 4 procent, en na een jaar 8 procent."
    fs = tuple(Formulering(element_id=e, bron_iri=IRI, start=tekst.index(t), eind=tekst.index(t) + len(t), tekst=t,
                           jas_klasse="Parameter en parameterwaarde") for e, t in (("p4", "4 procent"), ("p8", "8 procent")))
    m = Manifest(bronnen=(Bron(bron_iri=IRI, tekst=tekst, bron_hash="h"),), formuleringen=fs)
    taal = {f.element_id: Taalanalyse(element_id=f.element_id, kern="procent", term="procent") for f in fs}
    assert signalen.zelfde_term(m, taal) == []


@pytest.mark.parametrize(("tekst", "klasse", "term", "kern", "kernvorm", "twijfel"), [
    # Meting na bundel 2 (10 dec 2026): deze drie stonden groen.
    ("zes weken na de dagtekening", "Tijdsaanduiding", "weken dagtekening", "dagtekening", "dagtekening", True),
    ("zake van rijksbelastingen voor zover", "Rechtsobject", "zaak zover", "zover", "zover", True),
    ("verrekening ook mogelijk", "Rechtsbetrekking", "ook mogelijk", "mogelijk", "mogelijk", True),
    # Een naamwoordgroep uit de tekst blijft groen, ook met een lidwoord of een meervoud.
    ("de ontvanger", "Rechtssubject", "ontvanger", "ontvanger", "ontvanger", False),
    ("een voorlopige aanslag", "Rechtsobject", "voorlopige aanslag", "aanslag", "aanslag", False),
    ("bedragen", "Rechtsobject", "bedrag", "bedrag", "bedragen", False),
    ("de twee termijnen", "Tijdsaanduiding", "termijn", "termijn", "termijnen", False),
])
def test_een_groep_van_een_met_een_naam_uit_stukken_is_geel(tekst, klasse, term, kern, kernvorm, twijfel):
    from agent.begrippen_pipeline.landing import naam_twijfel

    f = Formulering(element_id="x", bron_iri=IRI, start=0, eind=len(tekst), tekst=tekst, jas_klasse=klasse)
    t = Taalanalyse(element_id="x", kern=kern, kernvorm=kernvorm, term=term)
    assert naam_twijfel(f, t) is twijfel


def test_een_gedegradeerde_analyse_geeft_een_gele_groep_van_een():
    from agent.begrippen_pipeline.groeperen import ENKEL, ENKEL_TWIJFEL, groepeer
    from agent.begrippen_pipeline.model import Aandacht

    a, b = _f("a", "belastingaanslag", "Rechtsobject"), _f("b", "tijdvak", "Tijdsaanduiding")
    taal = {"a": _taal(a).model_copy(update={"gedegradeerd": True}), "b": _taal(b)}
    land = bepaal(_manifest(a, b), taal)
    assert land.naam_twijfel == {"a"}
    groepen, _, _ = groepeer(["a", "b"], [], {}, land.enkel, land.operator, land.naam_twijfel)
    per_lid = {g.leden[0]: g for g in groepen}
    assert per_lid["a"].aandacht is Aandacht.GEEL and per_lid["a"].uitleg == ENKEL_TWIJFEL
    assert per_lid["b"].aandacht is Aandacht.GROEN and per_lid["b"].uitleg == ENKEL
