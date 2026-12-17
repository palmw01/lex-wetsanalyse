"""Het kaartvoorstel *waardebereik* (vraag gebruiker 17 dec 2026): Lex stelt het waardebereik van een variabele of
parameter voor. Alleen bij die klassen en zolang er geen staat; overnemen vult in en vervangt nooit."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.begrip_voorstel_contracts import VoorstelInvoer
from gedeelde_bron import client, database, graaf, snapshot2  # noqa: F401
from test_begrip_voorstellen import _begrip, _neem_over, _pad, _run, _uitkomst
from test_begrippen_runs import _werkgebied

VAR = {"klasse": "Variabele en variabelewaarde", "reden": ""}
DUUR = {"soort": "duur", "eenheid": "weken"}


def test_een_waardebereikvoorstel_draagt_een_waardebereik_en_alleen_dat():
    assert VoorstelInvoer(veld="waardebereik", waardebereik=DUUR).waardebereik.soort == "duur"
    with pytest.raises(ValidationError):
        VoorstelInvoer(veld="waardebereik", tekst="x")
    with pytest.raises(ValidationError):
        VoorstelInvoer(veld="uitleg", tekst="x", waardebereik=DUUR)
    with pytest.raises(ValidationError):                       # de vorm van Waardebereik geldt ook hier
        VoorstelInvoer(veld="waardebereik", waardebereik={"soort": "opsomming"})


async def test_alleen_bij_een_variabele_of_parameter_zonder_waardebereik(client):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg)
    r = await client.post(f"{_pad(wg, b)}/kaart-runs", json={"actie": "waardebereik"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "geen_waardebereik_klasse"
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, klasse_keuze=VAR, waardebereik=DUUR)
    r = await client.post(f"{_pad(wg, b)}/kaart-runs", json={"actie": "waardebereik"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "waardebereik_bekend"


async def test_overnemen_vult_in_en_vervangt_nooit(client):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, klasse_keuze=VAR)
    run = await _run(client, wg, b, "waardebereik", 201)
    r = await _uitkomst(client, wg, b, run, [{"veld": "waardebereik", "waardebereik": DUUR, "aandacht": "geel",
                                             "aandachtspunten": ["DOOR_LEX_WAARDEBEREIK"]},
                                            {"veld": "waardebereik", "waardebereik": {"soort": "aantal"}}])
    assert r.status_code == 200, r.text
    v1, v2 = r.json()["voorstellen"]
    assert v1["waarde"]["waardebereik"]["eenheid"] == "weken" and v1["door"]["bron"] == "model"
    # Geen aanpassing met een tekst: het waardebereik pas je na overnemen aan op de kaart.
    r = await _neem_over(client, wg, b, v1, aanpassing="weken")
    assert r.status_code == 422
    r = await _neem_over(client, wg, b, v1)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["inhoud"]["waardebereik"]["soort"] == "duur" and b["revisie"] == 2
    # Het tweede voorstel vervangt het eerste niet stil.
    r = await _neem_over(client, wg, b, v2)
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "waardebereik_bekend"


async def test_een_voorstel_met_een_ander_veld_bij_waardebereik_telt_niet(client):
    wg = await _werkgebied(client)
    b = await _begrip(client, wg, klasse_keuze=VAR)
    run = await _run(client, wg, b, "waardebereik", 201)
    r = await _uitkomst(client, wg, b, run, [{"veld": "uitleg", "tekst": "x"}])
    assert r.status_code == 422
