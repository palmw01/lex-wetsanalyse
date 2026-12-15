"""De beperkte evaluator (`app/regel_rekenen.py`, G16 stap 2, besluit V5): een tabel per operator, de voorwaardenboom met
`niet` en voorrang, en wat hij niet rekent. Puur: geen database."""
from __future__ import annotations

import pytest

from app import jas_operatoren
from app.regel_rekenen import reken, rekenbaarheid, rekenen, wijkt_af

WB = {"bedrag": {"soort": "bedrag", "decimalen": 2}, "aantal": {"soort": "aantal"}, "datum": {"soort": "datum"},
      "duur": {"soort": "duur", "eenheid": "weken"}, "pct": {"soort": "percentage"}, "ja_nee": {"soort": "ja_nee"}}


def _begrippen(**extra) -> dict:
    b = {"a": {"naam": "a", "waardebereik": WB["bedrag"]}, "b": {"naam": "b", "waardebereik": WB["bedrag"]},
         "n1": {"naam": "n1", "waardebereik": WB["aantal"]}, "n2": {"naam": "n2", "waardebereik": WB["aantal"]},
         "d1": {"naam": "dagtekening", "waardebereik": WB["datum"]},
         "d2": {"naam": "andere datum", "waardebereik": WB["datum"]},
         "t": {"naam": "termijn", "waardebereik": WB["duur"]},
         "kaal": {"naam": "kale duur", "waardebereik": {"soort": "duur"}},
         "j": {"naam": "derdenbeslag", "waardebereik": WB["ja_nee"]},
         "k": {"naam": "beslag", "waardebereik": WB["ja_nee"]},
         "uit": {"naam": "uitvoer"}}
    for code, o in jas_operatoren.OPERATOREN.items():
        b[f"op-{code}"] = {"naam": o["patronen"][0]}
    b.update(extra)
    return b


def _regel(a: str, op: str, b: str, *, invoer=None) -> dict:
    return {"invoer": [{"begrip_id": x} for x in (invoer or [a, b])],
            "gevallen": [{"label": "", "uitkomst": [{"soort": "begrip", "begrip_id": a},
                                                    {"soort": "operator", "begrip_id": f"op-{op}"},
                                                    {"soort": "begrip", "begrip_id": b}]}]}


def _vb(**waarden) -> dict:
    return {"geval": "", "uitkomst": "", "waarden": [{"begrip_id": k, "waarde": v} for k, v in waarden.items()]}


@pytest.mark.parametrize("op, a, b, va, vb, uit", [
    ("som", "a", "b", "€ 1.250,50", "100", "1.350,50"),
    ("verschil", "n1", "n2", "12", "5", "7"),
    ("meer_dan", "n1", "n2", "12", "5", "ja"),
    ("meer_dan", "n1", "n2", "5", "5", "nee"),
    ("ten_minste", "n1", "n2", "5", "5", "ja"),
    ("minder_dan", "d1", "d2", "01-05-2026", "02-05-2026", "ja"),
    ("ten_hoogste", "d1", "d2", "2026-05-03", "02-05-2026", "nee"),
    ("termijn_na", "t", "d1", "6", "10-05-2026", "21-06-2026"),
    ("termijn_na", "d1", "t", "31-12-2026", "1 week", "07-01-2027"),
])
def test_een_tabel_per_operator(op, a, b, va, vb, uit):
    r = reken(_regel(a, op, b), _vb(**{a: va, b: vb}), _begrippen(), {})
    assert r["stand"] == "berekend", r
    assert r["uitkomst"] == uit
    assert r["stappen"]


def test_elke_operator_uit_de_tabel_staat_in_de_tabeltest():
    gedekt = {"som", "verschil", "meer_dan", "ten_minste", "minder_dan", "ten_hoogste", "termijn_na"}
    assert set(jas_operatoren.OPERATOREN) == gedekt


def test_een_operator_herkent_hij_ook_aan_een_alternatieve_term():
    b = _begrippen(**{"op-som": {"naam": "optelling", "alternatieve_termen": ["Vermeerderd  met"]}})
    assert reken(_regel("a", "som", "b"), _vb(a="1", b="2"), b, {})["uitkomst"] == "3"


def test_een_maand_later_op_een_dag_die_niet_bestaat_rekent_hij_niet():
    b = _begrippen(maand={"naam": "maand", "waardebereik": {"soort": "duur", "eenheid": "maanden"}})
    r = reken(_regel("maand", "termijn_na", "d1"), _vb(maand="1", d1="31-01-2026"), b, {})
    assert r["stand"] == "niet_te_rekenen" and "niet bestaat" in r["reden"]
    assert reken(_regel("maand", "termijn_na", "d1"), _vb(maand="1", d1="28-02-2026"), b, {})["uitkomst"] == "28-03-2026"


@pytest.mark.parametrize("eenheid, duur", [("jaar", "99999"), ("maanden", "999999999"), ("dagen", "99999999999"),
                                             ("weken", "9" * 40)])
def test_een_termijn_voorbij_het_jaar_9999_rekent_hij_niet_en_valt_niet_om(eenheid, duur):
    """Review api (8 dec 2026): `99999 jaar` gaf een OverflowError of ValueError die niemand opving, en daarmee een 500
    op elke leesroute over de regels van het werkgebied. Nu is het één voorbeeld `niet_te_rekenen`, met een reden."""
    b = _begrippen(lang={"naam": "lange termijn", "waardebereik": {"soort": "duur", "eenheid": eenheid}})
    regel = _regel("lang", "termijn_na", "d1")
    r = reken(regel, _vb(lang=duur, d1="01-01-2026"), b, {})
    assert r["stand"] == "niet_te_rekenen" and "9999" in r["reden"], r
    regel["voorbeelden"] = [_vb(lang=duur, d1="01-01-2026"), _vb(lang="1", d1="01-01-2026")]
    uit = rekenen(regel, b, {})
    assert [v["berekend"]["stand"] for v in uit["voorbeelden"]] == ["niet_te_rekenen", "berekend"]


def test_een_rekenfout_die_niemand_voorzag_wordt_niet_te_rekenen(monkeypatch):
    from app import regel_rekenen

    def valt_om(*_):
        raise OverflowError("te groot")
    monkeypatch.setattr(regel_rekenen, "_bewerk", valt_om)
    r = reken(_regel("a", "som", "b"), _vb(a="1", b="2"), _begrippen(), {})
    assert r["stand"] == "niet_te_rekenen" and "buiten wat Lex kan rekenen" in r["reden"]


@pytest.mark.parametrize("regel, waarden, stand, in_reden", [
    (_regel("a", "som", "n1"), {"a": "1", "n1": "2"}, "niet_te_rekenen", "dezelfde soort"),
    (_regel("t", "som", "a"), {"t": "1", "a": "2"}, "niet_te_rekenen", "dezelfde soort"),
    (_regel("kaal", "termijn_na", "d1"), {"kaal": "6", "d1": "01-01-2026"}, "niet_te_rekenen", "geen eenheid"),
    (_regel("a", "som", "b"), {"a": "1"}, "geen_invoer", "geen waarde voor b"),
    (_regel("a", "som", "b"), {"a": "1", "b": "onbekend"}, "geen_invoer", "onbekend"),
    (_regel("n1", "som", "n2"), {"n1": "1,5", "n2": "2"}, "niet_te_rekenen", "past niet"),
])
def test_wat_hij_niet_rekent_zegt_hij_met_een_reden(regel, waarden, stand, in_reden):
    r = reken(regel, _vb(**waarden), _begrippen(), {})
    assert r["stand"] == stand and in_reden in r["reden"] and r["uitkomst"] is None


def test_een_onbekende_operator_en_tekst_om_de_begrippen_maken_de_regel_onrekenbaar():
    b = _begrippen(**{"op-x": {"naam": "gedeeld door"}})
    r = {"invoer": [{"begrip_id": "a"}, {"begrip_id": "b"}], "gevallen": [{"label": "", "uitkomst": [
        {"soort": "begrip", "begrip_id": "a"}, {"soort": "operator", "begrip_id": "op-x"},
        {"soort": "begrip", "begrip_id": "b"}]}]}
    assert rekenbaarheid(r, b, {}) == {"kan": False, "redenen": ["De operator ‘gedeeld door’ kent de evaluator niet."]}
    r["gevallen"][0]["uitkomst"] = [{"soort": "begrip", "begrip_id": "a"}, {"soort": "tekst", "tekst": "na de dag van"},
                                    {"soort": "begrip", "begrip_id": "b"}]
    assert "tekst om de begrippen heen" in rekenbaarheid(r, b, {})["redenen"][0]
    # een lidwoord of "en" telt niet mee
    r["gevallen"][0]["uitkomst"] = [{"soort": "operator", "begrip_id": "op-som"}, {"soort": "tekst", "tekst": "de"},
                                    {"soort": "begrip", "begrip_id": "a"}, {"soort": "tekst", "tekst": " en "},
                                    {"soort": "begrip", "begrip_id": "b"}]
    assert rekenbaarheid(r, b, {})["kan"] is True
    assert reken(r, _vb(a="1", b="2"), b, {})["uitkomst"] == "3"


# --- de voorwaardenboom ----------------------------------------------------------------------------------------------

def _beslisregel() -> dict:
    """Drie gevallen: 'beslag' (voorrang 1) als derdenbeslag en niet beslag; 'termijn' als een_van(beslag, derdenbeslag);
    'anders' zonder voorwaarden. De uitkomsten zijn vaste tekst."""
    return {"invoer": [{"begrip_id": "j"}, {"begrip_id": "k"}], "gevallen": [
        {"label": "termijn", "voorrang": 0, "uitkomst": [{"soort": "tekst", "tekst": "in termijnen"}],
         "voorwaarden": {"verband": "een_van", "delen": [{"tekst": "beslag", "element_ids": ["ek"]},
                                                        {"tekst": "derdenbeslag", "element_ids": ["ej"]}]}},
        {"label": "beslag", "voorrang": 1, "uitkomst": [{"soort": "tekst", "tekst": "ineens"}],
         "voorwaarden": {"verband": "alle", "delen": [{"tekst": "derdenbeslag", "element_ids": ["ej"]},
                                                     {"tekst": "geen beslag", "element_ids": ["ek"], "niet": True}]}},
        {"label": "anders", "voorrang": 0, "uitkomst": [{"soort": "tekst", "tekst": "niets"}],
         "voorwaarden": None}]}


BEGRIP_VAN = {"ej": {"j", "uit"}, "ek": {"k"}}


@pytest.mark.parametrize("j, k, geval, uitkomst", [
    ("ja", "nee", "beslag", "ineens"),        # voorrang: 'beslag' gaat voor 'termijn'
    ("ja", "ja", "termijn", "in termijnen"),  # niet: 'beslag' valt af
    ("nee", "ja", "termijn", "in termijnen"),
    ("nee", "nee", "anders", "niets"),
])
def test_de_boom_met_niet_en_voorrang(j, k, geval, uitkomst):
    r = reken(_beslisregel(), _vb(j=j, k=k), _begrippen(), BEGRIP_VAN)
    assert (r["stand"], r["geval"], r["uitkomst"]) == ("berekend", geval, uitkomst), r


def test_een_van_is_waar_ook_als_een_ander_deel_niet_te_beslissen_is():
    r = _beslisregel()
    r["gevallen"] = [r["gevallen"][0]]
    assert reken(r, _vb(j="ja"), _begrippen(), BEGRIP_VAN)["geval"] == "termijn"
    assert reken(r, _vb(j="nee"), _begrippen(), BEGRIP_VAN)["stand"] == "geen_invoer"


def test_een_voorwaarde_zonder_ja_nee_invoer_maakt_de_regel_onrekenbaar():
    r = _beslisregel()
    assert rekenbaarheid(r, _begrippen(), {})["kan"] is False
    uit = reken(r, _vb(j="ja", k="nee"), _begrippen(), {})
    assert uit["stand"] == "niet_te_rekenen"
    assert "rust niet op een invoer met waarde ja/nee" in uit["reden"]


def test_geval_van_beslist_op_de_gevallen_eronder():
    r = {"invoer": [{"begrip_id": "a"}], "gevallen": [
        {"label": "x", "voorrang": 0, "uitkomst": [{"soort": "begrip", "begrip_id": "a"}],
         "voorwaarden": {"verband": "alle", "delen": [{"tekst": "lid 5", "geval_van": {"regel_id": "r2", "geval": "5"}}]}},
        {"label": "y", "voorrang": 0, "uitkomst": [{"soort": "tekst", "tekst": "nul"}],
         "voorwaarden": {"verband": "alle", "delen": [{"tekst": "niet lid 5", "niet": True,
                                                       "geval_van": {"regel_id": "r2", "geval": "5"}}]}}]}
    vb = {**_vb(a="10"), "van_geval": [{"regel_id": "r2", "geval": "5"}]}
    assert reken(r, vb, _begrippen(), {})["uitkomst"] == "10"
    vb["van_geval"] = [{"regel_id": "r2", "geval": "6"}]
    assert reken(r, vb, _begrippen(), {})["uitkomst"] == "nul"
    assert reken(r, _vb(a="10"), _begrippen(), {})["stand"] == "geen_invoer"


# --- het signaal -----------------------------------------------------------------------------------------------------

def test_wijkt_af_is_een_signaal_alleen_bij_een_berekening():
    r = _regel("t", "termijn_na", "d1")
    v = {**_vb(t="6", d1="10-05-2026"), "uitkomst": "de vervaldag is 21 juni 2026"}
    assert wijkt_af(reken(r, v, _begrippen(), {}), v) is None
    v["uitkomst"] = "vervaldag 22-06-2026"
    assert "andere datum" in wijkt_af(reken(r, v, _begrippen(), {}), v)
    v["oordeel"] = "kan_niet"
    assert wijkt_af(reken(r, v, _begrippen(), {}), v) is None
    v = {**_vb(t="6"), "uitkomst": "22-06-2026"}
    assert wijkt_af(reken(r, v, _begrippen(), {}), v) is None          # geen invoer: geen signaal
    v = {**_vb(t="6", d1="10-05-2026"), "uitkomst": "zes weken later"}
    assert wijkt_af(reken(r, v, _begrippen(), {}), v) is None          # niets te vergelijken


def test_wijkt_af_op_geval_getal_en_ja_nee():
    v = {**_vb(j="ja", k="nee"), "geval": "termijn"}
    assert "geval beslag" in wijkt_af(reken(_beslisregel(), v, _begrippen(), BEGRIP_VAN), v)
    r = _regel("a", "som", "b")
    v = {**_vb(a="1.000", b="250"), "uitkomst": "€ 1.250"}
    assert wijkt_af(reken(r, v, _begrippen(), {}), v) is None
    v["uitkomst"] = "€ 1.200 in 2026"
    assert "ander getal" in wijkt_af(reken(r, v, _begrippen(), {}), v)
    r = _regel("n1", "meer_dan", "n2")
    v = {**_vb(n1="3", n2="2"), "uitkomst": "nee"}
    assert "zegt nee" in wijkt_af(reken(r, v, _begrippen(), {}), v)


def test_rekenen_geeft_per_voorbeeld_een_berekening_en_bewaart_niets():
    r = _regel("a", "som", "b")
    r["voorbeelden"] = [_vb(a="1", b="2"), _vb(a="1")]
    uit = rekenen(r, _begrippen(), {})
    assert uit["kan"] is True and [v["nr"] for v in uit["voorbeelden"]] == [1, 2]
    assert [v["berekend"]["stand"] for v in uit["voorbeelden"]] == ["berekend", "geen_invoer"]
    assert "berekend" not in r["voorbeelden"][0]


# --- door de api: de voorbeeldroute, de kaart en de validatiegevallen ------------------------------------------------

from test_regels import _inhoud, _opzet, _url  # noqa: E402
from gedeelde_bron import client, database, graaf  # noqa: E402,F401


async def test_de_route_geeft_berekend_en_bewaart_niets(client):
    wg, ids, b = await _opzet(client)
    vb = {"invoer": "12 termijnen", "uitkomst": "13", "waarden": [{"begrip_id": b["in"]["id"], "waarde": "12"}]}
    r = await client.post(_url(wg), json={"inhoud": {**_inhoud(b), "voorbeelden": [vb]},
                                          "dragers": [{"element_id": ids["ar"], "rol": "grondslag"}]})
    assert r.status_code == 201, r.text
    regel = r.json()
    # De uitkomst heeft tekst om het begrip heen: Lex rekent niet mee, en zegt waarom.
    assert regel["rekenen"]["kan"] is False and "tekst om de begrippen heen" in regel["rekenen"]["redenen"][0]
    [v] = (await client.get(_url(wg, regel["id"], "voorbeelden"))).json()["voorbeelden"]
    assert v["berekend"]["stand"] == "niet_te_rekenen" and v["berekend_wijkt_af"] is None

    # Eén invoerbegrip met een waardebereik: Lex rekent, en de uitkomst van het voorbeeld wijkt af.
    url = f"/v1/werkgebieden/{wg['id']}/begrippen/{b['in']['id']}"
    rev = (await client.get(url)).json()["revisie"]
    r = await client.patch(url, json={"verwachte_revisie": rev, "inhoud": {"waardebereik": {"soort": "aantal"}}})
    assert r.status_code == 200, r.text
    inhoud = {**_inhoud(b), "gevallen": [{"uitkomst": [{"soort": "begrip", "begrip_id": b["in"]["id"]}]}],
              "voorbeelden": [vb]}
    regel = (await client.patch(_url(wg, regel["id"]), json={"verwachte_revisie": regel["revisie"],
                                                             "inhoud": inhoud})).json()
    assert regel["rekenen"]["kan"] is True
    [v] = (await client.get(_url(wg, regel["id"], "voorbeelden"))).json()["voorbeelden"]
    assert (v["berekend"]["stand"], v["berekend"]["uitkomst"]) == ("berekend", "12")
    assert "ander getal" in v["berekend_wijkt_af"]
    # Niets bewaard, en het oordeel blijft van de jurist: de poort en het voorbeeld veranderen er niet door.
    assert "berekend" not in regel["inhoud"]["voorbeelden"][0] and v["oordeel"] == "open"
    r = await client.post(_url(wg, regel["id"], "voorbeelden", "1", "oordeel"),
                          json={"verwachte_revisie": regel["revisie"], "oordeel": "juist", "reden": "Klopt toch"})
    assert r.status_code == 200, r.text

    doc = (await client.get(f"/v1/werkgebieden/{wg['id']}/validatiegevallen")).json()
    # De begrippen dragen ook een voorbeeld (zonder accordeert een begrip niet): alleen dat van de regel rekent.
    [g] = [x for x in doc["gevallen"] if x["soort"] == "regel"]
    assert g["berekend"]["uitkomst"] == "12" and g["berekend_wijkt_af"]
    csv = (await client.get(f"/v1/werkgebieden/{wg['id']}/validatiegevallen?formaat=csv")).text
    assert csv.splitlines()[0].endswith(",berekend") and any(r.endswith(",12") for r in csv.splitlines()[1:])
