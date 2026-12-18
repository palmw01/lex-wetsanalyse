"""De kennisbank in Lex (ADR-019 plan fase 5, 5f): dezelfde documenttools met een scope (besluit F4, 3 dec 2026).

Geen eigen tools en geen eigen poort: `lijst_documenten` en `zoek_in_document` met `scope: kennisbank`, en
`lees_document`/`bekijk_pagina` lezen een geldend stuk uit de kennisbank ook zonder koppeling. Een ingetrokken stuk staat
niet in de lijst van de api, dus geen tool leest het. Versie en geldigheid staan in elk resultaat en in de bronnenlijst.
De context van de beurt noemt alleen de omvang, nooit de titels; zonder stukken is hij byte-gelijk.
"""
from __future__ import annotations

import asyncio
import json
from datetime import date
from typing import Any

import httpx
import pytest
from bronmodel.extern import doc_id

from agent.documenten import (NORMHIERARCHIE, beurtcontext_blok, bijlagen_van, kennisbank_blok, kennisbank_van)
from agent.provenance import collect_sources
from agent.tools import document_tools as dt
from tests.documenten.test_documenten import BIJLAGE, DOC, P1, P2, VREEMD, FakeDocumenten, _api
from tests.fakes import make_settings

STUK = "0c1d2e3f-4a5b-4c6d-8e7f-a1b2c3d4e5f6"
OUD = "11111111-2222-4333-8444-555555555555"
KENNIS = {"versie": "2026-1", "datum": "2026-01-15", "geldig_tot": None, "soort": "handleiding"}
KENNISSTUK = {"id": STUK, "titel": "Werkinstructie uitstel", "bestandsnaam": "werkinstructie.pdf", "paginas": 2,
              "tokens_geschat": 80, "status": "klaar", "scope": "platform", "kennisbank": KENNIS}


class FakeKennisbank(FakeDocumenten):
    """De poort met een kennisbank: geldende stukken en zoeken met `kennisbank`."""

    def __init__(self, stukken=(KENNISSTUK,), kennis_treffers=None, kapot: bool = False, **kw):
        super().__init__(paginas={DOC: {1: P1, 2: P2}, STUK: {1: "Werkinstructie: uitstel ten hoogste zes maanden.",
                                                               2: "Bijlage over kwijtschelding."}}, **kw)
        self._stukken = list(stukken)
        self._kennis_treffers = kennis_treffers
        self._kapot = kapot

    def kennisbank(self) -> dict[str, Any]:
        self.verzoeken.append(("kennisbank", None))
        if self._kapot:
            return {"status": "unavailable", "reden": "documenten_api_onbereikbaar"}
        return {"status": "ok", "documenten": self._stukken}

    def zoek(self, vraag: str, documenten: list[str], limiet: int, *, kennisbank: bool = False) -> dict[str, Any]:
        if not kennisbank:
            return super().zoek(vraag, documenten, limiet)
        self.verzoeken.append(("zoek_kennisbank", (vraag, limiet)))
        treffers = self._kennis_treffers if self._kennis_treffers is not None else [
            {"document_id": STUK, "titel": "Werkinstructie uitstel", "pagina": 1, "start": 0, "eind": 30,
             "tekst": "Werkinstructie: uitstel ten hoo", "alle_termen": True,
             "kennisbank": {"versie": "2026-1", "datum": "2026-01-15", "geldig_tot": None}}]
        return {"status": "ok", "vraag": vraag, "treffers": treffers}


def _tool(naam: str, port: Any, **args) -> dict[str, Any]:
    return json.loads(dt.dispatch_document(naam, args, port))


# --- de tools -----------------------------------------------------------------------------------------------------

def test_lijst_documenten_met_scope_kennisbank() -> None:
    verlopen = {**KENNISSTUK, "id": OUD, "titel": "Oude instructie",
                "kennisbank": {**KENNIS, "geldig_tot": "2020-01-01", "soort": "beleid"}}
    uit = _tool(dt.LIJST, FakeKennisbank(stukken=[KENNISSTUK, verlopen, {**KENNISSTUK, "id": "x", "status": "verwerken"}]),
                scope="kennisbank")
    assert uit["status"] == "ok" and uit["herkomst"] == dt.HERKOMST_KENNISBANK
    rijen = {r["id"]: r for r in uit["resultaten"]}
    assert set(rijen) == {STUK, OUD}  # alleen wat klaar is
    assert rijen[STUK]["kennisbank"] is True and rijen[STUK]["versie"] == "2026-1" and rijen[STUK]["soort"] == "handleiding"
    assert "niet_meer_geldig" not in rijen[STUK]
    assert rijen[OUD]["niet_meer_geldig"] is True
    assert dt.OMHULSEL_KENNISBANK in uit["toelichting"]
    # Standaard blijft het de bijlagen van het gesprek.
    assert [r["id"] for r in _tool(dt.LIJST, FakeKennisbank())["resultaten"]] == [DOC]


def test_een_lege_of_onbereikbare_kennisbank() -> None:
    leeg = _tool(dt.LIJST, FakeKennisbank(stukken=[]), scope="kennisbank")
    assert leeg["aantal"] == 0 and leeg["toelichting"].startswith("De kennisbank is leeg.")
    kapot = _tool(dt.LIJST, FakeKennisbank(kapot=True), scope="kennisbank")
    assert kapot["status"] == "error" and kapot["reden"] == "documenten_api_onbereikbaar"
    # Een poort zonder kennisbank (een straat zonder): een lege lijst, geen fout.
    assert _tool(dt.LIJST, FakeDocumenten(), scope="kennisbank")["aantal"] == 0


def test_zoeken_in_de_kennisbank() -> None:
    port = FakeKennisbank(kennis_treffers=[
        {"document_id": STUK, "titel": "Werkinstructie uitstel", "pagina": 1, "start": 0, "eind": 10, "tekst": "uitstel",
         "alle_termen": False, "kennisbank": {"versie": "2026-1", "datum": "2026-01-15", "geldig_tot": "2020-01-01"}},
        # Een treffer zonder kennisbank telt nooit: de api zoekt alleen daar.
        {"document_id": DOC, "titel": "Eigen", "pagina": 1, "start": 0, "eind": 5, "tekst": "x"}])
    uit = _tool(dt.ZOEKEN, port, vraag="uitstel", scope="kennisbank", limit=5)
    assert ("zoek_kennisbank", ("uitstel", 5)) in port.verzoeken
    assert uit["zoekvraag"] == {"vraag": "uitstel", "scope": "kennisbank"}
    [rij] = uit["resultaten"]
    assert rij["vindplaats"] == doc_id(STUK, 1) and rij["versie"] == "2026-1" and rij["niet_meer_geldig"] is True
    assert rij["kennisbank"] is True and dt.DEELS in uit["toelichting"]
    niets = _tool(dt.ZOEKEN, FakeKennisbank(kennis_treffers=[]), vraag="iets", scope="kennisbank")
    assert niets["toelichting"].startswith("Niets gevonden in de kennisbank")


def test_een_treffer_uit_de_kennisbank_noemt_zijn_kop() -> None:
    treffer = {"document_id": STUK, "titel": "Beleidsregel uitstel", "pagina": 4, "eenheid": "blok", "start": 0,
               "eind": 20, "tekst": "binnen vier weken", "kop": "Termijn voor het verzoek", "alle_termen": True,
               "kennisbank": {"versie": "3", "datum": "2026-01-01", "geldig_tot": None}}
    rij = _tool(dt.ZOEKEN, FakeKennisbank(kennis_treffers=[treffer]), vraag="termijn", scope="kennisbank")["resultaten"][0]
    assert rij["onder_kop"] == "Termijn voor het verzoek" and rij["tekst"] == "binnen vier weken"


def test_zoeken_in_de_kennisbank_zonder_document_en_met_woorden() -> None:
    met_document = _tool(dt.ZOEKEN, FakeKennisbank(), vraag="uitstel", scope="kennisbank", document=STUK)
    assert met_document["reden"] == "ongeldige_argumenten"
    leeg = _tool(dt.ZOEKEN, FakeKennisbank(), vraag="  ", scope="kennisbank")
    assert leeg["reden"] == "ongeldige_argumenten"

    class Kapot(FakeKennisbank):
        def zoek(self, vraag, documenten, limiet, *, kennisbank=False):
            return {"status": "unavailable", "reden": "documenten_api_onbereikbaar"}

    assert _tool(dt.ZOEKEN, Kapot(), vraag="uitstel", scope="kennisbank")["status"] == "error"
    with pytest.raises(ValueError):
        dt.dispatch_document(dt.ZOEKEN, {"vraag": "x", "scope": "alles"}, FakeKennisbank())


def test_een_stuk_uit_de_kennisbank_lees_je_zonder_koppeling() -> None:
    port = FakeKennisbank()
    uit = _tool(dt.LEZEN, port, document=STUK)
    assert uit["status"] == "ok" and uit["herkomst"] == dt.HERKOMST_KENNISBANK
    assert uit["document"]["kennisbank"] == {"soort": "handleiding", "versie": "2026-1", "datum": "2026-01-15"}
    assert dt.OMHULSEL_KENNISBANK in uit["toelichting"]
    assert [r["vindplaats"] for r in uit["resultaten"]] == [doc_id(STUK, 1), doc_id(STUK, 2)]
    # Een eigen bijlage leest zonder de kennisbank te vragen.
    eigen = FakeKennisbank()
    assert _tool(dt.LEZEN, eigen, document=DOC)["herkomst"] == dt.HERKOMST
    assert ("kennisbank", None) not in eigen.verzoeken
    # Een ingetrokken stuk staat niet in de lijst: niet te lezen, net als een vreemd document.
    weg = _tool(dt.LEZEN, FakeKennisbank(stukken=[]), document=STUK)
    assert weg["reden"] == "document_niet_in_gesprek" and "kennisbank" in weg["melding"]
    assert _tool(dt.LEZEN, FakeKennisbank(kapot=True), document=VREEMD)["reden"] == "documenten_api_onbereikbaar"


def test_een_pagina_uit_de_kennisbank_bekijken() -> None:
    stuk = {**KENNISSTUK, "beelden": {"met_beeld": [2], "alleen_beeld": []}}
    uit = _tool(dt.BEKIJKEN, FakeKennisbank(stukken=[stuk]), document=STUK, pagina=2)
    assert uit["status"] == "ok" and uit["document"]["kennisbank"]["versie"] == "2026-1"
    assert uit["herkomst"] == dt.HERKOMST_KENNISBANK
    assert _tool(dt.BEKIJKEN, FakeKennisbank(stukken=[]), document=STUK, pagina=2)["reden"] == "document_niet_in_gesprek"


def test_een_gekoppeld_stuk_uit_de_kennisbank_heet_zo() -> None:
    port = FakeKennisbank(bijlagen=[BIJLAGE, KENNISSTUK])
    rijen = {r["id"]: r for r in _tool(dt.LIJST, port)["resultaten"]}
    assert rijen[STUK]["kennisbank"] is True and "kennisbank" not in rijen[DOC]
    assert _tool(dt.LEZEN, port, document=STUK)["herkomst"] == dt.HERKOMST_KENNISBANK


def test_niet_meer_geldig() -> None:
    assert dt.niet_meer_geldig("2026-01-01", date(2026, 1, 2)) is True
    assert dt.niet_meer_geldig("2026-01-01", date(2026, 1, 1)) is False
    assert dt.niet_meer_geldig(None) is False and dt.niet_meer_geldig("onzin") is False
    assert dt.kennis(BIJLAGE) == {}


def test_vandaag_is_de_nederlandse_datum() -> None:
    """GT13: om 23:30 UTC op 31 december is het in Nederland al 1 januari; een stuk geldig tot 31 december geldt dan
    niet meer."""
    from datetime import datetime, timezone

    nu = datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc)
    assert dt.vandaag_nl(nu) == date(2027, 1, 1)
    assert dt.vandaag_nl(datetime(2026, 7, 1, 21, 59, tzinfo=timezone.utc)) == date(2026, 7, 1)
    assert dt.vandaag_nl(datetime(2026, 7, 1, 22, 0, tzinfo=timezone.utc)) == date(2026, 7, 2)


# --- de adapter ---------------------------------------------------------------------------------------------------

def test_de_adapter_leest_de_kennisbank_en_zoekt_erin() -> None:
    gezien: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        gezien.append(request)
        if request.url.path == "/v1/kennisbank":
            return httpx.Response(200, json=[KENNISSTUK])
        return httpx.Response(200, json={"vraag": "x", "treffers": []})

    api = _api(handler)
    assert api.kennisbank() == {"status": "ok", "documenten": [KENNISSTUK]}
    api.kennisbank()  # één keer per poort
    assert [r.url.path for r in gezien] == ["/v1/kennisbank"]
    api.zoek("uitstel", ["genegeerd"], 5, kennisbank=True)
    assert dict(gezien[-1].url.params) == {"q": "uitstel", "limiet": "5", "kennisbank": "true"}
    api.zoek("uitstel", [DOC], 5)
    assert gezien[-1].url.params.get_list("document") == [DOC] and "kennisbank" not in gezien[-1].url.params


# --- de beurt -----------------------------------------------------------------------------------------------------

def test_de_context_noemt_de_omvang_van_de_kennisbank() -> None:
    antwoord = {"status": "ok", "documenten": [
        KENNISSTUK, {**KENNISSTUK, "id": OUD, "kennisbank": {**KENNIS, "soort": "beleid"}},
        {**KENNISSTUK, "id": "x", "kennisbank": {}}, {**KENNISSTUK, "id": "y", "status": "verwerken"}]}
    k = kennisbank_van(antwoord)
    assert k == {"aantal": 3, "per_soort": {"beleid": 1, "handleiding": 1, "overig": 1}}
    blok = kennisbank_blok(k)
    assert "3 geldende stukken (1 beleidsstukken, 1 handleidingen, 1 overige stukken)" in blok
    assert "scope 'kennisbank'" in blok and "Werkinstructie" not in blok  # nooit de titels
    assert kennisbank_van({"status": "unavailable"}) == {} and kennisbank_van({"status": "ok", "documenten": []}) == {}
    assert kennisbank_blok({}) == "" and kennisbank_blok(None) == ""


def test_een_gekoppeld_stuk_uit_de_kennisbank_in_de_context() -> None:
    oud = {**KENNISSTUK, "kennisbank": {**KENNIS, "geldig_tot": "2020-01-01"}}
    bijlagen = bijlagen_van({"status": "ok", "documenten": [oud]})
    assert bijlagen[0]["kennisbank"]["niet_meer_geldig"] is True
    assert "uit de kennisbank (versie 2026-1, niet meer geldig)" in beurtcontext_blok(bijlagen)
    zonder_versie = bijlagen_van({"status": "ok", "documenten": [{**KENNISSTUK, "kennisbank": {}}]})
    assert "uit de kennisbank, " in beurtcontext_blok(zonder_versie)


def test_de_kennisbank_van_de_beurt_is_context_geen_voorwaarde() -> None:
    from agent.agent import _kennisbank_van_beurt

    class Kapot(FakeKennisbank):
        def kennisbank(self):
            raise RuntimeError("stuk")

    aan, uit = make_settings(documenten=True), make_settings(documenten=False)
    assert asyncio.run(_kennisbank_van_beurt(aan, "u1", Kapot())) == {}
    assert asyncio.run(_kennisbank_van_beurt(uit, "u1", FakeKennisbank())) == {}
    assert asyncio.run(_kennisbank_van_beurt(aan, "u1", None)) == {}  # zonder api: niets
    assert asyncio.run(_kennisbank_van_beurt(aan, "u1", FakeDocumenten())) == {}  # een poort zonder kennisbank
    assert asyncio.run(_kennisbank_van_beurt(aan, "u1", FakeKennisbank()))["aantal"] == 1


def test_de_normhierarchie_noemt_de_kennisbank() -> None:
    assert "kennisbank" in NORMHIERARCHIE and "nooit de norm" in NORMHIERARCHIE


# --- de bronnen ---------------------------------------------------------------------------------------------------

def test_een_bron_uit_de_kennisbank_noemt_versie_en_groep() -> None:
    lezen = dt.dispatch_document(dt.LEZEN, {"document": STUK, "van_pagina": 1, "tot_pagina": 1}, FakeKennisbank())
    zoeken = dt.dispatch_document(dt.ZOEKEN, {"vraag": "uitstel", "scope": "kennisbank"}, FakeKennisbank())
    eigen = dt.dispatch_document(dt.LEZEN, {"document": DOC, "van_pagina": 1, "tot_pagina": 1}, FakeKennisbank())
    bronnen = {s.uri: s for s in collect_sources([(dt.LEZEN, lezen), (dt.ZOEKEN, zoeken), (dt.LEZEN, eigen)])}
    stuk = bronnen[doc_id(STUK, 1)]
    assert stuk.label == "Werkinstructie uitstel (versie 2026-1), p. 1" and stuk.kennisbank is True
    assert stuk.brontype == "document"
    assert bronnen[doc_id(DOC, 1)].kennisbank is None and bronnen[doc_id(DOC, 1)].label == "Beleidsnotitie uitstel, p. 1"


# --- in de bronnenlijst bij titel genoemd (meting kennisbank 3 dec 2026, K2) ------------------------------------------

def test_een_gelezen_document_dat_het_antwoord_bij_titel_noemt_blijft_een_bron() -> None:
    """Een gemengd antwoord met het duidingssjabloon noemt het document bij titel en versie, zonder `doc:`-vindplaats. De
    gelezen pagina blijft dan in de bronnenlijst; een pagina die alleen gevonden is niet. Voor de kennisbank en voor een
    eigen document hetzelfde."""
    from agent.grounding import alleen_gelezen_extern, curate_sources

    port = FakeKennisbank(bijlagen=[BIJLAGE])
    lezen = dt.dispatch_document(dt.LEZEN, {"document": STUK, "van_pagina": 1, "tot_pagina": 1}, port)
    eigen = dt.dispatch_document(dt.LEZEN, {"document": DOC, "van_pagina": 2, "tot_pagina": 2}, port)
    zoeken = dt.dispatch_document(dt.ZOEKEN, {"vraag": "uitstel", "scope": "kennisbank"}, FakeKennisbank(kennis_treffers=[
        {"document_id": STUK, "titel": "Werkinstructie uitstel", "pagina": 2, "start": 0, "eind": 5, "tekst": "x",
         "kennisbank": {"versie": "2026-1"}}]))
    wet = ("get_artikel", json.dumps({"iri": "urn:bwb:BWBR0004770:artikel:25"}))
    trace = [wet, (dt.ZOEKEN, zoeken), (dt.LEZEN, lezen), (dt.LEZEN, eigen)]
    bronnen = collect_sources(trace)
    antwoord = ("De werkinstructie uitstel (versie 2026-1) gaat verder dan BWBR0004770, artikel 25. Ook de "
                "beleidsnotitie uitstel zegt dat.")
    uit = alleen_gelezen_extern(curate_sources(bronnen, antwoord), trace, antwoord)
    documenten = sorted(s.uri for s in uit if s.brontype == "document")
    assert documenten == sorted([doc_id(STUK, 1), doc_id(DOC, 2)])  # p. 2 van het stuk is alleen gevonden
    assert any(s.uri.startswith("urn:bwb:BWBR0004770") for s in uit)
    # Zonder de titel in het antwoord geen documentbron.
    zonder = "Artikel 25 van BWBR0004770 regelt het uitstel."
    assert not [s for s in alleen_gelezen_extern(curate_sources(bronnen, zonder), trace, zonder) if s.brontype == "document"]


def test_de_titel_van_een_documentbron() -> None:
    from agent.grounding import documenttitel, titel_genoemd
    from agent.models import Source

    assert documenttitel(Source(label="Werkinstructie uitstel (versie 2026-2), blok 4", uri="x")) == "Werkinstructie uitstel"
    assert documenttitel(Source(label="Beleidsnotitie uitstel, p. 3", uri="x")) == "Beleidsnotitie uitstel"
    assert titel_genoemd("Werkinstructie  uitstel", "Volgens de WERKINSTRUCTIE uitstel geldt…")
    assert not titel_genoemd("Memo", "Het memo zegt…")  # te kort en één woord
    assert not titel_genoemd("Werkinstructie uitstel", "Een andere instructie.")


def test_een_blok_telt_als_genoemd_bij_het_document_als_geheel() -> None:
    """`doc:<id>` in het antwoord noemt ook een blok (`:b<n>`) van dat document, niet alleen een pagina."""
    from agent.grounding import _genoemd
    from agent.models import Source

    blok = Source(label="memo, blok 4", uri=f"doc:{STUK}:b4", brontype="document")
    assert _genoemd(blok, {f"doc:{STUK}"}) and not _genoemd(blok, {f"doc:{OUD}"})
    assert not _genoemd(Source(label="x", uri="kst-1-2", brontype="kamerstuk"), set(), "x")
