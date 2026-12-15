"""De taalstap van de begrippenketen (ADR-004): kern, term, beperking, kop en terugverwijzing."""
from __future__ import annotations

import pytest

from agent.begrippen_pipeline.taal import analyseer
from agent.jas_pipeline.taal.provider import NullProvider, SpacyProvider
from eval import begrippen_eval as be


@pytest.fixture(scope="module")
def manifest():
    bronnen, cases, _ = be.laad()
    return be.manifest_uit(bronnen, cases)


@pytest.fixture(scope="module")
def spacy_md():
    pytest.importorskip("spacy")
    p = SpacyProvider("nl_core_news_md")
    if p.analyseer("x").gedegradeerd:
        pytest.skip("nl_core_news_md niet geïnstalleerd (uv sync --extra nlp)")
    return p


@pytest.fixture(scope="module")
def taal(manifest, spacy_md):
    return analyseer(manifest, spacy_md)


@pytest.mark.parametrize("eid, term", [
    ("f01", "belastingaanslag"), ("f12", "belastingaanslag"),     # lidwoord valt weg
    ("f02", "voorlopige aanslag"), ("f17", "voorlopige aanslag"), # vast bijvoeglijk naamwoord blijft
    ("f03", "aanslag"),
    ("f18", "termijn"), ("f19", "termijn"),                       # lemma: zelfde term, andere betekenis
    ("f06", "belastingschuldige"),                                # bij spaCy een ADJ; telt als kern
    ("f09", "beschikking of uitspraak"), ("f25", "beschikking of uitspraak"),
    ("f11", "kennisgeving"),                                      # "van de beschikking …" hoort er niet bij
])
def test_term(taal, eid, term):
    assert taal[eid].term == term


@pytest.mark.parametrize("eid, beperkt", [
    ("f20", True),    # "… die een uit te betalen bedrag behelst"
    ("f11", False),   # van-complement: de kennisgeving ván iets is geen soort kennisgeving
    ("f21", True),    # "met een belastingaanslag gelijkgestelde …"
    ("f09", False),   # nevenschikking beperkt niet
    ("f25", False),   # "bedoeld in onderdeel c" is een verwijzing
    ("f12", False),
])
def test_beperking(taal, eid, beperkt):
    assert taal[eid].beperkt is beperkt


def test_kop_van_samenstelling_alleen_als_hij_in_het_werkgebied_voorkomt(taal):
    assert taal["f04"].kop == "aanslag"        # "aanslag" is zelf een kern (f03)
    assert taal["f01"].kop == "aanslag"
    assert taal["f10"].kop == ""               # "biljet" komt niet als kern voor


def test_aanwijzende_formulering_wijst_terug_naar_dezelfde_kern(taal, manifest):
    t = taal["f24"]
    assert t.aanwijzend
    bron = manifest.bron(manifest.formulering("f24").bron_iri)
    assert bron.tekst[t.antecedent_start:t.antecedent_eind] == "een belastingaanslag"
    assert t.antecedent_eind <= manifest.formulering("f24").start


def test_deterministisch(manifest, spacy_md):
    eerste, tweede = analyseer(manifest, spacy_md), analyseer(manifest, spacy_md)
    assert eerste == tweede


def test_zonder_parser_gedegradeerd_maar_bruikbaar(manifest):
    taal = analyseer(manifest, NullProvider())
    assert all(t.gedegradeerd for t in taal.values())
    assert taal["f12"].term == "belastingaanslag"
    assert taal["f24"].aanwijzend and taal["f24"].antecedent_start is None
    assert all(t.kop == "" and not t.beperkt for t in taal.values())


@pytest.mark.parametrize("tekst, term", [
    ("zoveel gelijke termijnen", "termijn"),   # Termijnen, 19 nov 2026: "zoveel gelijke termijn"
    ("De eerste termijn", "termijn"),
    ("de volgende termijnen", "termijn"),
    ("andere belastingen", "belasting"),
    ("een voorlopige aanslag", "voorlopige aanslag"),   # een vast bijvoeglijk naamwoord blijft (rand)
    ("drie termijnen", "termijn"),                    # een telwoord valt er altijd buiten
])
def test_een_telwoord_of_rangwoord_hoort_niet_bij_de_term(spacy_md, tekst, term):
    from agent.begrippen_pipeline.taal import _kern, _term
    a = spacy_md.analyseer(tekst)
    binnen = list(range(len(a.tokens)))
    assert _term(a, _kern(a, binnen), binnen) == term


# --- Termijnen, 15 dec 2026: namen met terugwijzende woorden, deel van een geheel, enkelvoud ------------------------

def _los(spacy_md, tekst: str, *delen: str) -> dict:
    from agent.begrippen_pipeline.model import Bron, Formulering, Manifest
    b = Bron(bron_iri="urn:bwb:BWBR0004770:artikel:24:lid:1", tekst=tekst, bron_hash="h")
    fs = tuple(Formulering(element_id=d, bron_iri=b.bron_iri, start=tekst.index(d), eind=tekst.index(d) + len(d),
                           tekst=d, jas_klasse="Rechtsobject") for d in delen)
    return analyseer(Manifest(bronnen=(b,), formuleringen=fs), spacy_md)


@pytest.mark.parametrize("tekst, deel, term", [
    ("Een termijn loopt. Het tijdstip waarop de desbetreffende termijn vervalt.", "de desbetreffende termijn", "termijn"),
    ("Een fiscale eenheid bestaat. De schuld van vorenbedoelde fiscale eenheid.", "vorenbedoelde fiscale eenheid",
     "fiscale eenheid"),
    ("Verrekend worden de in onderdeel a bedoelde rijksbelastingen.", "bedoelde rijksbelastingen", "rijksbelasting"),
])
def test_een_terugwijzend_woord_hoort_niet_in_de_naam_en_wijst_terug(spacy_md, tekst, deel, term):
    t = _los(spacy_md, tekst, deel)[deel]
    assert t.term == term and t.aanwijzend


def test_het_antecedent_van_een_terugwijzend_woord_is_de_eerdere_vermelding(spacy_md):
    tekst = "Een termijn loopt. Het tijdstip waarop de desbetreffende termijn vervalt."
    t = _los(spacy_md, tekst, "Een termijn", "de desbetreffende termijn")["de desbetreffende termijn"]
    assert t.antecedent_start == tekst.index("Een termijn")


def test_bij_een_deel_van_een_geheel_is_het_naamwoord_de_kern(spacy_md):
    t = _los(spacy_md, "De ontvanger kan ieder van de medehouders aanspreken.", "ieder van de medehouders")
    assert t["ieder van de medehouders"].kern == "medehouder" and t["ieder van de medehouders"].term == "medehouder"


def test_een_nmod_zonder_voorzetsel_beperkt_niet(spacy_md):
    # spaCy hangt "belastingschuldige" zonder voorzetsel aan "maatschappij": een nevenschikking, geen soort.
    deel = "de in die volzin bedoelde belastingschuldige of andere maatschappij"
    t = _los(spacy_md, f"Ongeacht het faillissement van {deel}.", deel)[deel]
    assert not t.beperkt


def test_het_meervoud_wordt_het_enkelvoud_uit_het_werkgebied(spacy_md):
    tekst = "Een voorlopige teruggaaf wordt verrekend. Dan worden de voorlopige teruggaven uitbetaald."
    t = _los(spacy_md, tekst, "Een voorlopige teruggaaf", "de voorlopige teruggaven")
    assert t["de voorlopige teruggaven"].term == t["Een voorlopige teruggaaf"].term == "voorlopige teruggaaf"


def test_zonder_enkelvoud_in_het_werkgebied_verzint_de_stap_geen_woord(spacy_md):
    t = _los(spacy_md, "Dan worden de voorlopige teruggaven uitbetaald.", "de voorlopige teruggaven")
    assert t["de voorlopige teruggaven"].kern == "teruggaven"


@pytest.mark.parametrize("enkel, meervoud", [
    ("teruggaaf", "teruggaven"), ("termijn", "termijnen"), ("wet", "wetten"), ("bus", "bussen"),
    ("premie", "premies"), ("ziekte", "ziekten"), ("auto", "auto's")])
def test_meervoudsvormen(enkel, meervoud):
    from agent.begrippen_pipeline.taal import _meervouden
    assert meervoud in _meervouden(enkel)


def test_de_aanvulling_is_het_van_complement_in_de_span(spacy_md):
    tekst = "Ze vervalt aan het eind van de maand. Ze vervalt aan het eind van de eerste maand."
    t = _los(spacy_md, tekst, "het eind van de maand", "het eind van de eerste maand")
    assert (t["het eind van de maand"].aanvulling, t["het eind van de eerste maand"].aanvulling) == \
        ("maand", "eerste maand")
    assert t["het eind van de maand"].term == "eind"


def test_een_deelwoord_buiten_de_span_beperkt_de_term_in_de_zin(spacy_md):
    tekst = "Dit is niet van toepassing op de in de voorgaande leden gestelde termijnen. Een termijn loopt."
    t = _los(spacy_md, tekst, "termijnen", "Een termijn")
    assert t["termijnen"].zinsbeperkt and not t["Een termijn"].zinsbeperkt


def test_een_voorwaarde_in_de_zin_beperkt_het_begrip_niet(spacy_md):
    # Awr 13 lid 2: "tot een negatief bedrag" en de bijzin noemen een voorwaarde, geen ander begrip (Termijnen, 15 dec
    # 2026: "Een voorlopige aanslag" in lid 1 en lid 2 bleef een losse twijfelvraag).
    tekst = ("Een voorlopige aanslag tot een negatief bedrag die voor of in de loop van het tijdvak wordt vastgesteld, "
             "wordt aangeduid als voorlopige teruggaaf.")
    t = _los(spacy_md, tekst, "Een voorlopige aanslag")
    assert not t["Een voorlopige aanslag"].zinsbeperkt
