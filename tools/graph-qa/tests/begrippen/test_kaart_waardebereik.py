"""De kaartactie *waardebereik* (vraag gebruiker 17 dec 2026): Lex stelt het waardebereik van een variabele of parameter
voor; de code toetst de vorm en zegt het als een grens of waarde niet in de bron staat."""
from __future__ import annotations

import re
from pathlib import Path

from agent.begrippen_pipeline import kaartacties as ka
from agent.begrippen_pipeline.model import Fragment, fragment_id

API = Path(__file__).resolve().parents[4] / "api" / "app" / "waardebereik.py"
TEKST = "De termijn bedraagt ten minste zes en ten hoogste twaalf weken."
IRI = "urn:bwb:BWBR0004770:artikel:9:lid:1"
FR = Fragment(id=fragment_id(IRI, 0, len(TEKST)), bron_iri=IRI, start=0, eind=len(TEKST), tekst=TEKST)
K = ka.Kant(id="b1", inhoud={"naam": "termijn"}, leden=())


def _item(**w):
    return {"soort": "duur", "eenheid": "weken", "decimalen": "", "minimum": "", "maximum": "", "waarden": [],
            "toelichting": "", "fragmenten": [FR.id], "motivatie": "Uit artikel 9.", **w}


def test_de_soorten_en_hun_velden_zijn_die_van_de_api():
    bron = API.read_text(encoding="utf-8")
    m = re.search(r"WaardeSoort = Literal\[([^\]]*)\]", bron)
    assert m and tuple(re.findall(r'"([a-z_]+)"', m.group(1))) == ka.WAARDE_SOORTEN

    def verzameling(naam: str) -> set[str]:
        regel = re.search(rf"^{naam}: frozenset\[str\] = (.*)$", bron, re.M)
        assert regel, naam
        uit = set(re.findall(r'"([a-z_]+)"', regel.group(1)))
        return uit | (verzameling("NUMERIEK") if "NUMERIEK |" in regel.group(1) else set())
    assert verzameling("MET_EENHEID") == ka.MET_EENHEID
    assert verzameling("MET_DECIMALEN") == ka.MET_DECIMALEN
    assert verzameling("GEORDEND") == ka.GEORDEND


def test_een_waardebereik_uit_de_bron_is_geel_met_alleen_de_herkomst():
    [v] = ka.valideer_waardebereik(K, [FR], _item(minimum="6", maximum="12 weken", decimalen="0")).voorstellen
    assert v["veld"] == "waardebereik" and v["aandacht"] == "geel"
    # Een duur heeft geen decimalen; "6" telt als bron omdat de wet "zes" schrijft.
    assert v["waardebereik"] == {"soort": "duur", "eenheid": "weken", "minimum": "6", "maximum": "12 weken",
                                 "waarden": [], "toelichting": ""}
    assert v["aandachtspunten"] == ["DOOR_LEX_WAARDEBEREIK"]
    assert v["fragmenten"][0]["id"] == FR.id


def test_een_grens_die_niet_in_de_bron_staat_wordt_gezegd():
    [v] = ka.valideer_waardebereik(K, [FR], _item(maximum="52")).voorstellen
    assert "WAARDE_NIET_IN_BRON" in v["aandachtspunten"]


def test_wat_niet_bij_de_soort_past_valt_weg():
    """De api weigert een waardebereik met een veld dat niet bij de soort past (besluit gebruiker 18 dec 2026); Lex laat
    het dus weg in plaats van het hele voorstel te verliezen."""
    w = ka._waardebereik_uit(_item(soort="waar_onwaar", minimum="0", decimalen="2"))
    assert w == {"soort": "waar_onwaar", "eenheid": "", "minimum": "", "maximum": "", "waarden": [], "toelichting": ""}
    assert ka._waardebereik_uit(_item(soort="duur", minimum="zes"))["minimum"] == ""         # geen getal
    assert ka._waardebereik_uit(_item(soort="aantal", decimalen="2"))["eenheid"] == "weken"
    assert "decimalen" not in ka._waardebereik_uit(_item(soort="aantal", decimalen="2"))
    assert ka._waardebereik_uit(_item(soort="datum", eenheid="", minimum="1-1-2026"))["minimum"] == "1-1-2026"
    assert ka._waardebereik_uit(_item(soort="datum", eenheid="", minimum="januari"))["minimum"] == ""
    assert ka._waardebereik_uit(_item(soort="tijdstip", eenheid="", minimum="1-1-2026 09:00"))["minimum"]
    assert ka._waardebereik_uit(_item(soort="bedrag", eenheid="euro", minimum="nihil"))["minimum"] == "nihil"
    assert ka._waardebereik_uit(_item(soort="opsomming", eenheid="", waarden=["Ja", "nee"]))["soort"] == "waar_onwaar"


def test_een_onbruikbaar_antwoord_levert_niets():
    onbruikbaar = ka.TEKST["MODEL_ONBRUIKBAAR"]
    assert ka.valideer_waardebereik(K, [FR], None).melding == onbruikbaar
    assert ka.valideer_waardebereik(K, [FR], _item(soort="kleur")).melding == onbruikbaar
    assert ka.valideer_waardebereik(K, [FR], _item(soort="opsomming")).melding == onbruikbaar      # zonder waarden
    assert ka.valideer_waardebereik(K, [FR], _item(waarden=["a"])).melding == onbruikbaar           # waarden bij duur
    assert ka.valideer_waardebereik(K, [FR], _item(fragmenten=["F9999999999"])).melding == onbruikbaar


def test_een_opsomming_ontdubbelt_en_decimalen_buiten_bereik_vallen_weg():
    [v] = ka.valideer_waardebereik(K, [FR], _item(soort="opsomming", eenheid="", waarden=["zes", "Zes ", "twaalf"],
                                                  decimalen="11")).voorstellen
    assert v["waardebereik"]["waarden"] == ["zes", "twaalf"] and "decimalen" not in v["waardebereik"]


def test_geen_voorstel_als_er_al_een_waardebereik_staat():
    k = ka.Kant(id="b1", inhoud={"naam": "termijn", "waardebereik": {"soort": "duur"}}, leden=())
    uit = ka.waardebereik(None, "m", None, k)
    assert uit.voorstellen == [] and "al een waardebereik" in uit.melding
