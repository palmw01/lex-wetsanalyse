"""De kaartactie *waardebereik* (vraag gebruiker 17 dec 2026): Lex stelt het waardebereik van een variabele of parameter
voor; de code toetst de vorm en zegt het als een grens of waarde niet in de bron staat."""
from __future__ import annotations

import re
from pathlib import Path

from agent.begrippen_pipeline import kaartacties as ka
from agent.begrippen_pipeline.model import Fragment, fragment_id

API = Path(__file__).resolve().parents[4] / "api" / "app" / "begrip_contracts.py"
TEKST = "De termijn bedraagt ten minste zes en ten hoogste twaalf weken."
IRI = "urn:bwb:BWBR0004770:artikel:9:lid:1"
FR = Fragment(id=fragment_id(IRI, 0, len(TEKST)), bron_iri=IRI, start=0, eind=len(TEKST), tekst=TEKST)
K = ka.Kant(id="b1", inhoud={"naam": "termijn"}, leden=())


def _item(**w):
    return {"soort": "duur", "eenheid": "weken", "decimalen": "", "minimum": "", "maximum": "", "waarden": [],
            "toelichting": "", "fragmenten": [FR.id], "motivatie": "Uit artikel 9.", **w}


def test_de_soorten_zijn_die_van_de_api():
    m = re.search(r"WaardeSoort = Literal\[([^\]]*)\]", API.read_text(encoding="utf-8"))
    assert m and tuple(re.findall(r'"([a-z_]+)"', m.group(1))) == ka.WAARDE_SOORTEN


def test_een_waardebereik_uit_de_bron_is_geel_met_alleen_de_herkomst():
    [v] = ka.valideer_waardebereik(K, [FR], _item(minimum="zes", maximum="twaalf", decimalen="0")).voorstellen
    assert v["veld"] == "waardebereik" and v["aandacht"] == "geel"
    assert v["waardebereik"] == {"soort": "duur", "eenheid": "weken", "minimum": "zes", "maximum": "twaalf",
                                 "waarden": [], "toelichting": "", "decimalen": 0}
    assert v["aandachtspunten"] == ["DOOR_LEX_WAARDEBEREIK"]
    assert v["fragmenten"][0]["id"] == FR.id


def test_een_grens_die_niet_in_de_bron_staat_wordt_gezegd():
    [v] = ka.valideer_waardebereik(K, [FR], _item(maximum="52")).voorstellen
    assert "WAARDE_NIET_IN_BRON" in v["aandachtspunten"]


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
