"""De stand van het werk per werkgebied (ADR-018 bijlage A §5.4, R5): één generieke stand, met dezelfde standen voor
elke soort, de stap-route van de agent, de besluitroute van de jurist, *beoordeeld* afgeleid uit het accorderen van een
regel, en de begrenzing van het agent-token op een nieuwe regel."""
from __future__ import annotations

import pytest

from app import agent_toegang, auth
from app.werkvoortgang_contracts import BEOORDEELD_AFGELEID, Soort
from gedeelde_bron import ART, _bron, _nieuw, client, database, graaf  # noqa: F401
from test_regels import _inhoud, _klaar, _opzet, _url as _regel_url


def _url(wg, *rest) -> str:
    return "/".join([f"/v1/werkgebieden/{wg['id']}/werkvoortgang", *rest])


async def _stand(client, wg, onderwerp, soort="regels") -> dict:
    r = await client.get(_url(wg), params={"soort": soort})
    assert r.status_code == 200, r.text
    return next((x for x in r.json()["onderwerpen"] if x["onderwerp"] == onderwerp), {"stand": "niet_gestart"})


@pytest.mark.parametrize("soort", [s.value for s in Soort])
async def test_elke_soort_loopt_langs_dezelfde_standen(client, soort):
    """De test die elke soort langs dezelfde standen laat lopen (bouwplan fase 4, §4): een nieuwe soort, zoals de
    bronselectie (K3), doet vanzelf mee."""
    wg = await _nieuw(client)
    assert (await _stand(client, wg, "b-1", soort))["stand"] == "niet_gestart"

    # Afronden zonder begonnen te zijn kan niet.
    r = await client.post(_url(wg, soort, "b-1", "stap"), json={"actie": "afronden"})
    assert r.status_code == 409 and r.json()["detail"]["fout"] == "stand"

    r = await client.post(_url(wg, soort, "b-1", "stap"), json={"actie": "starten", "label": "termijnbedrag"})
    assert r.status_code == 200, r.text
    assert r.json() == {"onderwerp": "b-1", "stand": "in_behandeling", "revisie": 1}
    # Nog eens starten is geen conflict: er gebeurt niets, ook zonder revisie.
    r = await client.post(_url(wg, soort, "b-1", "stap"), json={"actie": "starten"})
    assert r.json()["revisie"] == 1

    # Een oude revisie is een 412; zonder revisie een 422.
    r = await client.post(_url(wg, soort, "b-1", "stap"), json={"actie": "afronden", "verwachte_revisie": 7})
    assert r.status_code == 412
    r = await client.post(_url(wg, soort, "b-1", "stap"), json={"actie": "afronden"})
    assert r.status_code == 422
    r = await client.post(_url(wg, soort, "b-1", "stap"), json={"actie": "afronden", "verwachte_revisie": 1})
    assert r.json()["stand"] == "voorlopig_afgerond"
    stand = await _stand(client, wg, "b-1", soort)
    assert (stand["stand"], stand["label"], stand["revisie"]) == ("voorlopig_afgerond", "termijnbedrag", 2)

    beoordelen = await client.post(_url(wg, soort, "b-1", "besluit"),
                                   json={"actie": "beoordelen", "verwachte_revisie": 2})
    if BEOORDEELD_AFGELEID.get(Soort(soort)):
        assert beoordelen.status_code == 409 and beoordelen.json()["detail"]["fout"] == "afgeleid"
        r = await client.post(_url(wg, soort, "b-1", "besluit"), json={"actie": "heropenen", "verwachte_revisie": 2,
                                                                       "reden": "De voorwaarden kloppen niet."})
    else:
        assert beoordelen.json()["stand"] == "beoordeeld"
        r = await client.post(_url(wg, soort, "b-1", "besluit"), json={"actie": "heropenen", "verwachte_revisie": 3})
    assert r.json()["stand"] == "opnieuw_bekijken"
    rev = r.json()["revisie"]
    r = await client.post(_url(wg, soort, "b-1", "stap"), json={"actie": "starten", "verwachte_revisie": rev})
    assert r.json()["stand"] == "in_behandeling"

    # De audit noemt elke overgang, en het werkgebied draagt de samenvatting.
    acties = [a["actie"] for a in (await client.get(f"/v1/werkgebieden/{wg['id']}/audit")).json()["audit"]]
    assert {"werkvoortgang-starten", "werkvoortgang-afronden", "werkvoortgang-heropenen"} <= set(acties)
    samen = (await client.get(f"/v1/werkgebieden/{wg['id']}")).json()["werkvoortgang"]
    assert samen["telling"] == {soort: {"in_behandeling": 1}}
    assert samen["onderwerpen"] == [{"soort": soort, "onderwerp": "b-1", "label": "termijnbedrag",
                                     "stand": "in_behandeling"}]


async def test_een_onbekende_soort_of_onderwerp_is_een_422(client):
    wg = await _nieuw(client)
    r = await client.post(_url(wg, "iets", "b-1", "stap"), json={"actie": "starten"})
    assert r.status_code == 422
    r = await client.post(_url(wg, "regels", "a b", "stap"), json={"actie": "starten"})
    assert r.status_code == 422
    r = await client.post(_url(wg, "regels", "b-1", "stap"), json={"actie": "beoordelen"})
    assert r.status_code == 422


async def test_een_onbekend_werkgebied_is_een_404(client):
    r = await client.get("/v1/werkgebieden/bestaat-niet/werkvoortgang")
    assert r.status_code == 404


async def test_bij_regels_volgt_beoordeeld_uit_het_accorderen(client):
    wg, ids, b = await _opzet(client)
    uitvoer = b["uit"]["id"]
    await client.post(_url(wg, "regels", uitvoer, "stap"), json={"actie": "starten"})
    await client.post(_url(wg, "regels", uitvoer, "stap"), json={"actie": "afronden", "verwachte_revisie": 1})
    regel = await _klaar(client, wg, ids, b)
    r = await client.post(_regel_url(wg, regel["id"], "accorderen"),
                          json={"verwachte_revisie": regel["revisie"], "reden": "Getoetst"})
    assert r.status_code == 200, r.text
    stand = await _stand(client, wg, uitvoer)
    assert (stand["stand"], stand["afgeleid"]) == ("beoordeeld", True)

    # De jurist heropent: dat wint tot de volgende accordering. Starten mag dan weer.
    r = await client.post(_url(wg, "regels", uitvoer, "besluit"), json={"actie": "heropenen", "verwachte_revisie": 2})
    assert r.status_code == 200 and r.json()["stand"] == "opnieuw_bekijken", r.text
    assert (await _stand(client, wg, uitvoer))["stand"] == "opnieuw_bekijken"

    # Review api (8 dec 2026): de stappen die de agent na de heropening zet, laten de heropening staan. Vroeger las de
    # rij daarna weer als beoordeeld (afgeleid), en was de heropening verloren.
    r = await client.post(_url(wg, "regels", uitvoer, "stap"), json={"actie": "starten", "verwachte_revisie": 3})
    assert r.status_code == 200 and r.json()["stand"] == "in_behandeling", r.text
    stand = await _stand(client, wg, uitvoer)
    assert (stand["stand"], stand["afgeleid"]) == ("in_behandeling", False)
    r = await client.post(_url(wg, "regels", uitvoer, "stap"), json={"actie": "afronden", "verwachte_revisie": 4})
    assert r.status_code == 200, r.text
    stand = await _stand(client, wg, uitvoer)
    assert (stand["stand"], stand["afgeleid"]) == ("voorlopig_afgerond", False)


async def test_een_stap_op_een_geaccordeerde_uitvoer_vraagt_eerst_een_heropening(client):
    wg, ids, b = await _opzet(client)
    uitvoer = b["uit"]["id"]
    regel = await _klaar(client, wg, ids, b)
    r = await client.post(_regel_url(wg, regel["id"], "accorderen"),
                          json={"verwachte_revisie": regel["revisie"], "reden": "Getoetst"})
    assert r.status_code == 200, r.text
    # Zonder rij: de agent kan niet zomaar beginnen aan wat de jurist al accordeerde.
    r = await client.post(_url(wg, "regels", uitvoer, "stap"), json={"actie": "starten"})
    assert r.status_code == 409 and r.json()["detail"]["stand"] == "beoordeeld", r.text
    assert (await _stand(client, wg, uitvoer))["stand"] == "beoordeeld"


async def test_een_geaccordeerde_uitvoer_zonder_rij_staat_er_ook(client):
    wg, ids, b = await _opzet(client)
    regel = await _klaar(client, wg, ids, b)
    await client.post(_regel_url(wg, regel["id"], "accorderen"),
                      json={"verwachte_revisie": regel["revisie"], "reden": "Getoetst"})
    stand = await _stand(client, wg, b["uit"]["id"])
    assert (stand["stand"], stand["afgeleid"], stand["revisie"]) == ("beoordeeld", True, 0)


async def test_het_agent_token_zet_de_stap_maar_besluit_niet(client, monkeypatch):
    wg = await _nieuw(client)
    monkeypatch.setattr(auth, "authenticate", lambda *_a, **_k: agent_toegang.AGENT_CLIENT)
    r = await client.post(_url(wg, "regels", "b-1", "stap"), json={"actie": "starten"})
    assert r.status_code == 200, r.text
    assert (await client.get(_url(wg))).status_code == 200
    r = await client.post(_url(wg, "regels", "b-1", "besluit"), json={"actie": "heropenen", "verwachte_revisie": 1})
    assert r.status_code == 403


async def test_het_agent_token_maakt_geen_regel(client, monkeypatch):
    """ADR-021 §7: Lex stelt een regel voor (PR 6, `…/regels/voorstellen`); hij maakt er geen, ook niet met herkomst lex.
    Accorderen blijft dicht, lezen mag."""
    wg, ids, b = await _opzet(client)
    monkeypatch.setattr(auth, "authenticate", lambda *_a, **_k: agent_toegang.AGENT_CLIENT)
    for herkomst in ("lex", "jurist"):
        r = await client.post(_regel_url(wg), json={"inhoud": _inhoud(b), "element_ids": [ids["ar"]],
                                                    "herkomst": herkomst})
        # De toegangslaag weigert: `POST …/regels` staat in BESLISSINGEN en dus nooit in `agent_toegang.TOEGESTAAN`.
        assert r.status_code == 403 and r.json()["detail"] == "Deze route is niet voor deze client."
    r = await client.get(_regel_url(wg, "hierarchie"))
    assert r.status_code == 200
