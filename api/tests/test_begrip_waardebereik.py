"""Klasse, waardebereik en eigenaar op het begrip en de regel (plan lessen Termijnen-bibliotheek, V2–V4; besluit gebruiker
24 nov 2026: P15 bijgesteld). De klasse rekent de api uit de passages, de analist kan afwijken met een reden; het
waardebereik is optioneel en gestructureerd; een waarde in een voorbeeld die er niet in past, is een signaal."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.begrip_contracts import BegripInhoud, KlasseKeuze, Waardebereik
from app.waardebereik import grens_fout, omgezet, past_in
from gedeelde_bron import ART, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _annoteer, _begrip, _inhoud, _url


def test_een_waardebereik_heeft_een_vorm():
    assert Waardebereik(soort="bedrag", eenheid="euro", decimalen=0, minimum="0").decimalen == 0
    with pytest.raises(ValidationError):
        Waardebereik(soort="opsomming")                       # een opsomming noemt haar waarden
    with pytest.raises(ValidationError):
        Waardebereik(soort="datum", waarden=["1-1-2026"])     # waarden alleen bij een opsomming
    with pytest.raises(ValidationError):
        Waardebereik(soort="opsomming", waarden=["a", "A"])
    with pytest.raises(ValidationError):
        Waardebereik(soort="kleur")
    with pytest.raises(ValidationError):
        Waardebereik(soort="ja_nee")                          # heet waar_onwaar (besluit gebruiker 18 dec 2026)
    assert Waardebereik(soort="getal", decimalen=2, minimum="0").soort == "getal"
    assert Waardebereik(soort="duur", eenheid="weken", minimum="6", maximum="12 weken").maximum == "12 weken"
    assert Waardebereik(soort="tijdstip", minimum="1-1-2026 08:00").minimum == "1-1-2026 08:00"


@pytest.mark.parametrize("bereik, fout", [
    ({"soort": "waar_onwaar", "eenheid": "euro"}, "een eenheid hoort alleen"),
    ({"soort": "aantal", "decimalen": 2}, "decimalen horen alleen"),
    ({"soort": "tekst", "minimum": "a"}, "een minimum hoort alleen"),
    ({"soort": "bedrag", "minimum": "veel"}, "is geen bedrag"),
    ({"soort": "datum", "minimum": "1-1-2027", "maximum": "2026-01-01"}, "boven het maximum"),
    ({"soort": "opsomming", "waarden": ["Ja", "nee"]}, "de soort ‘waar of onwaar’"),
])
def test_wat_niet_bij_de_soort_past_is_een_fout(bereik, fout):
    assert fout in grens_fout(bereik)
    with pytest.raises(ValidationError):
        Waardebereik(**bereik)


@pytest.mark.parametrize("oud, nieuw", [
    ({"soort": "ja_nee", "toelichting": "waar als"}, {"soort": "waar_onwaar", "toelichting": "waar als"}),
    ({"soort": "ja_nee", "eenheid": "x", "minimum": "0"}, {"soort": "waar_onwaar", "eenheid": "", "minimum": ""}),
    ({"soort": "opsomming", "waarden": ["ja", "nee"]}, {"soort": "waar_onwaar", "waarden": []}),
    ({"soort": "aantal", "decimalen": 2, "minimum": "1,5"}, {"soort": "aantal", "decimalen": None, "minimum": ""}),
    ({"soort": "bedrag", "minimum": "10", "maximum": "5"}, {"soort": "bedrag", "minimum": "", "maximum": ""}),
    ({"soort": "kleur"}, None),
    ({"soort": "opsomming", "waarden": []}, None),
])
def test_de_migratie_zet_om_en_schoont_op(oud, nieuw):
    assert omgezet(oud) == nieuw
    if nieuw is not None:
        assert grens_fout(nieuw) is None and omgezet(nieuw) is nieuw   # idempotent


def test_de_migratie_laat_een_goed_bereik_ongemoeid():
    goed = {"soort": "bedrag", "eenheid": "euro", "decimalen": 0, "minimum": "0"}
    assert omgezet(goed) is goed and omgezet(None) is None


def test_een_klassekeuze_is_een_jas_klasse_met_een_optionele_reden():
    assert KlasseKeuze(klasse="Variabele en variabelewaarde", reden="ja/nee-kenmerk").reden == "ja/nee-kenmerk"
    with pytest.raises(ValidationError):
        KlasseKeuze(klasse="Kenmerk", reden="x")
    assert KlasseKeuze(klasse="Rechtsobject", reden="  ").reden == ""  # optioneel (besluit gebruiker 10 dec 2026)
    assert BegripInhoud(naam="x").waardebereik is None


@pytest.mark.parametrize("waarde, bereik, past", [
    ("WAAR", {"soort": "waar_onwaar"}, True),
    ("onwaar", {"soort": "waar_onwaar"}, True),
    ("ja", {"soort": "waar_onwaar"}, True),               # als invoer nog geldig, bewaard wordt waar/onwaar
    ("misschien", {"soort": "waar_onwaar"}, False),
    ("15-03-2026", {"soort": "datum"}, True),
    ("2026-03-15", {"soort": "datum"}, True),
    ("31-02-2026", {"soort": "datum"}, False),
    ("1200", {"soort": "bedrag", "decimalen": 0}, True),
    ("€ 1.200,50", {"soort": "bedrag", "decimalen": 0}, False),
    ("3,5", {"soort": "aantal"}, False),
    ("April", {"soort": "opsomming", "waarden": ["april", "mei"]}, True),
    ("6 weken", {"soort": "duur"}, True),
    ("14 weken", {"soort": "duur", "eenheid": "weken", "minimum": "6", "maximum": "12"}, False),
    ("1 week", {"soort": "duur", "eenheid": "weken", "maximum": "12"}, True),
    ("2 maanden", {"soort": "duur", "eenheid": "weken", "maximum": "1"}, None),   # andere eenheid: dat rekent de regel
    ("zes weken", {"soort": "duur"}, False),
    # Grenzen en decimalen (besluit gebruiker 18 dec 2026: een regel moet kloppen).
    ("-1", {"soort": "bedrag", "minimum": "0"}, False),
    ("nihil", {"soort": "bedrag", "minimum": "0"}, True),
    ("0,75", {"soort": "getal", "decimalen": 2}, True),
    ("0,755", {"soort": "getal", "decimalen": 2}, False),
    ("1/261", {"soort": "getal"}, False),
    ("12", {"soort": "aantal", "maximum": "10"}, False),
    ("100,5", {"soort": "percentage"}, False),
    ("31-12-2025", {"soort": "datum", "minimum": "2026-01-01"}, False),
    ("2026-03-15T09:30", {"soort": "tijdstip"}, True),
    ("15-03-2026 09:30", {"soort": "tijdstip", "maximum": "2026-03-15T09:00"}, False),
    ("2026-03-15", {"soort": "tijdstip"}, False),          # een tijdstip draagt een tijd
    ("25:00", {"soort": "tijdstip"}, False),
    # Een ontbrekende invoer hoort in een voorbeeldreeks (B3): geen signaal, bij welk bereik ook.
    ("onbekend", {"soort": "datum"}, None),
    ("Leeg", {"soort": "bedrag", "decimalen": 0}, None),
    ("n.v.t.", {"soort": "opsomming", "waarden": ["april"]}, None),
])
def test_past_een_waarde_in_het_bereik(waarde, bereik, past):
    assert past_in(waarde, bereik) is past


async def test_de_klasse_komt_uit_de_passages_en_de_keuze_wint(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    b = await _begrip(client, wg, "dagtekening", ids["var"])
    assert b["klasse"] == {"klasse": "Variabele en variabelewaarde", "afgeleid": "Variabele en variabelewaarde",
                           "uit_passages": {"Variabele en variabelewaarde": 1}, "subtype": "", "gekozen": "",
                           "reden": ""}
    url = f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}"
    r = await client.patch(url, json={"verwachte_revisie": b["revisie"], "inhoud": {
        "klasse_keuze": {"klasse": "Parameter en parameterwaarde", "reden": "De waarde verandert per tijdvak."},
        "waardebereik": {"soort": "duur", "eenheid": "weken"}, "eigenaar": "Inning"}})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["klasse"]["klasse"] == "Parameter en parameterwaarde"
    assert b["klasse"]["afgeleid"] == "Variabele en variabelewaarde"
    assert b["inhoud"]["waardebereik"]["soort"] == "duur" and b["inhoud"]["eigenaar"] == "Inning"
    r = await client.patch(url, json={"verwachte_revisie": b["revisie"], "inhoud": {"waardebereik": {"soort": "x"}}})
    assert r.status_code == 422


async def test_een_lege_patch_op_een_oud_begrip_geeft_geen_revisie(client):
    """Leeg en afwezig zijn hetzelfde: de nieuwe velden leeg meesturen maakt geen revisie."""
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    b = await _begrip(client, wg, "dagtekening", ids["var"])
    r = await client.patch(f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}", json={
        "verwachte_revisie": b["revisie"], "inhoud": {"eigenaar": "", "waardebereik": None, "klasse_keuze": None}})
    assert r.status_code == 200, r.text
    assert r.json()["revisie"] == b["revisie"]


async def test_een_waarde_buiten_het_bereik_is_een_signaal_en_een_regel_heeft_een_eigenaar(client):
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    begrippen = {"regel": await _begrip(client, wg, "bepalen termijnbedrag", ids["ar"]),
                 "uit": await _begrip(client, wg, "termijnbedrag", ids["var"]),
                 "in": await _begrip(client, wg, "aantal termijnen", ids["rs"])}
    url = f"/v1/werkgebieden/{wg['id']}/begrippen/{begrippen['in']['id']}"
    r = await client.patch(url, json={"verwachte_revisie": begrippen["in"]["revisie"],
                                      "inhoud": {"waardebereik": {"soort": "aantal", "minimum": "1"}}})
    assert r.status_code == 200, r.text
    invoer = begrippen["in"]["id"]
    regel = (await client.post(_url(wg), json={"inhoud": _inhoud(begrippen, eigenaar="Inning", voorbeelden=[
        {"invoer": "drie termijnen", "uitkomst": "x", "waarden": [{"begrip_id": invoer, "waarde": "drie"}]},
        {"invoer": "12", "uitkomst": "100", "waarden": [{"begrip_id": invoer, "waarde": "12"}]},
    ]), "dragers": [{"element_id": ids["ar"], "rol": "grondslag"}]})).json()
    assert regel["inhoud"]["eigenaar"] == "Inning"
    melding = [s for s in regel["signalen"] if "buiten" in s or "noemt voor" in s]
    assert melding == ['Voorbeeld 1 noemt voor aantal termijnen de waarde "drie", maar dat begrip is een aantal.']
    # Een regel zonder eigenaar bewaart het veld niet (geen nieuwe revisie bij een gelijke PATCH van een oude regel).
    regel2 = (await client.post(_url(wg), json={"inhoud": _inhoud(begrippen),
                                                 "dragers": [{"element_id": ids["ar"], "rol": "grondslag"}]})).json()
    assert "eigenaar" not in regel2["inhoud"]


async def test_de_lijst_zegt_welk_begrip_een_regel_benoemt(client):
    """V11: de begrippenlijst toont een regelbegrip bij de regels; de api zegt welke dat zijn."""
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    begrippen = {"regel": await _begrip(client, wg, "bepalen termijnbedrag", ids["ar"]),
                 "uit": await _begrip(client, wg, "termijnbedrag", ids["var"]),
                 "in": await _begrip(client, wg, "aantal termijnen", ids["rs"])}
    r = await client.post(_url(wg), json={"inhoud": _inhoud(begrippen),
                                          "dragers": [{"element_id": ids["ar"], "rol": "grondslag"}]})
    assert r.status_code == 201, r.text
    lijst = (await client.get(f"/v1/werkgebieden/{wg['id']}/begrippen")).json()["begrippen"]
    assert {b["inhoud"]["naam"]: b["regelbegrip"] for b in lijst} == {
        "bepalen termijnbedrag": True, "termijnbedrag": False, "aantal termijnen": False}


async def test_de_start_zet_ja_nee_om_in_begrippen_revisies_en_voorstellen(client):
    """Besluit gebruiker 18 dec 2026: de code leest alleen `waar_onwaar`, dus de start zet alles om wat een waardebereik
    draagt. Geen nieuwe revisie; de projectie volgt via de hash over de inhoud."""
    from datetime import datetime, timezone

    from sqlalchemy import insert, select, update

    from app import db
    ids = await _annoteer()
    wg = (await _bron(client, await _nieuw(client), bron_iri=ART))["werkgebied"]
    b = await _begrip(client, wg, "dagtekening", ids["var"])
    oud = {"soort": "ja_nee", "eenheid": "stuks"}
    nu = datetime.now(timezone.utc)
    async with db.get_engine().begin() as conn:
        await conn.execute(update(db.begrippen).where(db.begrippen.c.id == b["id"]).values(
            inhoud={**b["inhoud"], "waardebereik": oud}))
        await conn.execute(update(db.begrip_revisies).where(db.begrip_revisies.c.begrip_id == b["id"]).values(
            inhoud={**b["inhoud"], "waardebereik": oud}))
        await conn.execute(insert(db.begrip_voorstellen).values(
            id="v-oud", werkgebied_id=wg["id"], begrip_id=b["id"], run_id="r", actie="waardebereik", veld="waardebereik",
            basis={}, waarde={"waardebereik": {"soort": "opsomming", "waarden": ["ja", "nee"]}, "fragmenten": []},
            aandachtspunten=[], door={}, gemaakt=nu))
        await db._waardebereik_omzetten(conn)
        await db._waardebereik_omzetten(conn)   # idempotent
        begrip = (await conn.execute(select(db.begrippen.c.inhoud, db.begrippen.c.revisie).where(
            db.begrippen.c.id == b["id"]))).one()
        revisies = (await conn.execute(select(db.begrip_revisies.c.inhoud).where(
            db.begrip_revisies.c.begrip_id == b["id"]))).scalars().all()
        voorstel = (await conn.execute(select(db.begrip_voorstellen.c.waarde).where(
            db.begrip_voorstellen.c.id == "v-oud"))).scalar_one()
    assert begrip.inhoud["waardebereik"] == {"soort": "waar_onwaar", "eenheid": ""}
    assert begrip.revisie == b["revisie"]
    assert all(r["waardebereik"]["soort"] == "waar_onwaar" for r in revisies)
    assert voorstel == {"waardebereik": {"soort": "waar_onwaar", "waarden": []}, "fragmenten": []}
    # Het begrip leest en schrijft weer volgens het contract.
    url = f"/v1/werkgebieden/{wg['id']}/begrippen/{b['id']}"
    r = await client.patch(url, json={"verwachte_revisie": b["revisie"], "inhoud": {"eigenaar": "Inning"}})
    assert r.status_code == 200, r.text
    assert r.json()["inhoud"]["waardebereik"]["soort"] == "waar_onwaar"
