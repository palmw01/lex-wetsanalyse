"""Voorstelkaartjes die iets zeggen (ADR-021, beoordeling Termijnen 18 dec 2026).

De acht open kaartjes van run 96d166d2 op acceptatie zeiden de jurist niets: een hele wetszin als titel ("De eerste
termijn vervalt één maand na de dagtekening …"), een interne reden als `waarom` ("het skelet heeft operatoren"), in
`ontbreekt` vier keer "één maand"/"een maand", het waardebereik van de operator "termijn na", een begrip voor een hele
zin, en geen bepaling of citaat. De dossiers hieronder bootsen die bepalingen na, met hun echte tekst.

Het contract (coördinatienotitie, *voorstelkaartjes die iets zeggen*): `bron {element_id, label, citaat}` en `grondslag`
uit code, `uitvoer_vraag` uit één modelstap per run die code toetst, `ontbreekt` alleen korte begripsnamen, en geen
kaartje zonder begrip of bewerking in de gevallen.
"""
from __future__ import annotations

import asyncio
from typing import Any

from agent import regel_uitvoernaam as un
from agent import regels_kern as kern
from agent.agents import Context, regels, register
from fakes import FakeLLM, make_settings, response, tool_block

IW = "Invorderingswet 1990"
LID5 = "urn:bwb:BWBR0004770:artikel:9:lid:5"
LID1_24 = "urn:bwb:BWBR0004770:artikel:24:lid:1"
LEIDRAAD_93 = "urn:bwb:BWBR0024096:id:BWBR0024096%2FCirculaire.divisie9%2FCirculaire.divisie9.3"
LEIDRAAD_95 = "urn:bwb:BWBR0024096:id:BWBR0024096%2FCirculaire.divisie9%2FCirculaire.divisie9.5"

T_LID5 = ("De eerste termijn vervalt één maand na de dagtekening van het aanslagbiljet en elk van de volgende termijnen "
          "telkens een maand later")
T_24 = ("In afwijking van artikel 4:93, derde lid, van de Algemene wet bestuursrecht geldt als tijdstip van verrekening "
        "de dagtekening van het aanslagbiljet waaruit van het te betalen bedrag blijkt.")
T_93 = "In dat geval worden de voorlopige teruggaven in één keer uitbetaald"
T_95 = ("Als de dagtekening van het aanslagbiljet valt op een andere dag dan de laatste dag van de kalendermaand, "
        "vervalt de termijn een maand later (bij een betalingstermijn van een maand) op de dag die hetzelfde nummer "
        "heeft als dat van de dagtekening.")
V_95 = "Als de dagtekening van het aanslagbiljet valt op een andere dag dan de laatste dag van de kalendermaand"


def _el(i: str, klasse: str, iri: str, tekst: str, om: str) -> dict[str, Any]:
    start = om.find(tekst)
    assert start >= 0, tekst
    return {"id": i, "klasse": klasse, "eigenaar_iri": iri, "tekst": tekst, "lifecycle": "human_approved",
            "ankers": [{"start": start, "eind": start + len(tekst)}]}


def _ep(e: dict[str, Any]) -> dict[str, Any]:
    return {"soort": "element", "id": e["id"], "tekst": e["tekst"], "klasse": e["klasse"]}


def _rel(i: str, soort: str, van: dict[str, Any], naar: dict[str, Any], volgorde: int | None = None) -> dict[str, Any]:
    return {"id": i, "type": soort, "van": _ep(van), "naar": _ep(naar), "volgorde": volgorde,
            "lifecycle": "human_approved"}


def _termijnen() -> dict[str, Any]:
    """Vier bepalingen uit Termijnen, met de begrippen die er op acceptatie bij hoorden."""
    # Art. 9 lid 5: de eerste termijn vervalt één maand ná de dagtekening; "termijn na" is een operatorbegrip.
    e1 = _el("e1", "Afleidingsregel", LID5, T_LID5, T_LID5)
    op = _el("op1", "Operator", LID5, "na", T_LID5[T_LID5.find("na de"):])
    op["ankers"] = [{"start": T_LID5.find(" na ") + 1, "eind": T_LID5.find(" na ") + 3}]
    t1 = _el("t1", "Tijdsaanduiding", LID5, "één maand", T_LID5)
    dag = _el("d1", "Tijdsaanduiding", LID5, "de dagtekening van het aanslagbiljet", T_LID5)
    t2 = _el("t2", "Tijdsaanduiding", LID5, "telkens een maand later", T_LID5)
    lid5 = {"bron_iri": LID5, "label": f"{IW} – Artikel 9, Lid 5", "rol": "analyseren",
            "lijst": {"elementen": [e1, op, t1, dag, t2],
                      "relaties": [_rel("r1", "invoer", t1, e1, 1), _rel("r2", "invoer", dag, e1, 2),
                                   _rel("r3", "invoer", t2, e1, 3)]},
            "skelet": {"regels": [{"id": "e1", "uitvoer": [], "invoer": [_ep(t1), _ep(dag), _ep(t2)],
                                   "operatoren": [{"operator": _ep(op), "operanden": [_ep(t1), _ep(dag)]}],
                                   "voorwaarden": []}]}}
    # Art. 24 lid 1: een hele zin, zonder bewerking; de begrippen staan erin bij naam.
    e2 = _el("e2", "Afleidingsregel", LID1_24, T_24, T_24)
    art24 = {"bron_iri": LID1_24, "label": f"{IW} – Artikel 24, Lid 1", "rol": "analyseren",
             "lijst": {"elementen": [e2], "relaties": []},
             "skelet": {"regels": [{"id": "e2", "uitvoer": [], "invoer": [], "operatoren": [], "voorwaarden": []}]}}
    # Leidraad 9.3: geen begrip, geen bewerking, geen voorwaarde: geen kaartje.
    e3 = _el("e3", "Afleidingsregel", LEIDRAAD_93, T_93, T_93)
    l93 = {"bron_iri": LEIDRAAD_93, "label": "Leidraad Invordering 2008 – Artikel 9, 9.3", "rol": "analyseren",
           "lijst": {"elementen": [e3], "relaties": []},
           "skelet": {"regels": [{"id": "e3", "uitvoer": [], "invoer": [], "operatoren": [], "voorwaarden": []}]}}
    # Leidraad 9.5: een voorwaarde die een hele zin is, zonder eigen begrip; "een maand" is een waarde.
    e4 = _el("e4", "Afleidingsregel", LEIDRAAD_95, T_95, T_95)
    v4 = _el("v4", "Voorwaarde", LEIDRAAD_95, V_95, T_95)
    m4 = _el("m4", "Tijdsaanduiding", LEIDRAAD_95, "een maand", T_95)
    bt = _el("bt", "Variabele en variabelewaarde", LEIDRAAD_95, "een betalingstermijn van een maand", T_95)
    l95 = {"bron_iri": LEIDRAAD_95, "label": "Leidraad Invordering 2008 – Artikel 9, 9.5", "rol": "analyseren",
           "lijst": {"elementen": [e4, v4, m4, bt],
                     "relaties": [_rel("r4", "voorwaarde", e4, v4, 1), _rel("r5", "invoer", m4, e4, 1),
                                  _rel("r6", "invoer", bt, e4, 2)]},
           "skelet": {"regels": [{"id": "e4", "uitvoer": [], "invoer": [_ep(m4), _ep(bt)], "operatoren": [],
                                  "voorwaarden": [_ep(v4)]}]}}
    begrippen = [{"id": "b-dag", "naam": "dagtekening van het aanslagbiljet", "status": "concept"},
                 {"id": "b-tn", "naam": "termijn na", "status": "concept"},
                 {"id": "b-tijd", "naam": "tijdstip van verrekening", "status": "concept"},
                 {"id": "b-bedrag", "naam": "te betalen bedrag", "status": "concept",
                  "waardebereik": {"soort": "bedrag"}},
                 {"id": "b-bt", "naam": "betalingstermijn", "status": "concept"}]
    primair = {"d1": {"begrip_id": "b-dag", "naam": "dagtekening van het aanslagbiljet"},
               "op1": {"begrip_id": "b-tn", "naam": "termijn na"},
               # Zoals op acceptatie: het operatorbegrip ook op een operand, zodat het in de uitkomst staat.
               "t2": {"begrip_id": "b-tn", "naam": "termijn na"}}
    return {"werkgebied_id": "wg-t", "bepalingen": [lid5, art24, l93, l95], "begrippen": begrippen,
            "primair": primair, "regels": [], "keten": {}, "voortgang": []}


def _dossier() -> kern.Dossier:
    return kern.Dossier.uit(_termijnen())


def _voorstellen() -> dict[str, dict[str, Any]]:
    d = _dossier()
    return {v["bron"]["element_id"]: v for v in (kern.voorstel(d, ds) for ds in kern.per_uitvoer(kern.inventaris(d)).values())}


# --- bron: de bepaling en het citaat, uit code ------------------------------------------------------------------------

def test_het_kaartje_noemt_de_bepaling_en_citeert_letterlijk():
    v = _voorstellen()
    assert v["e1"]["bron"] == {"element_id": "e1", "label": f"{IW}, art. 9 lid 5", "citaat": T_LID5}
    assert v["e2"]["bron"]["label"] == f"{IW}, art. 24 lid 1"
    assert v["e4"]["bron"]["label"] == "Leidraad Invordering 2008, bepaling 9.5"


def test_een_lang_citaat_kapt_af_op_een_woordgrens():
    lang = " ".join(["woord"] * 200)
    c = kern.citaat_kaart(lang)
    assert len(c) <= kern.MAX_CITAAT and c.endswith("…") and lang.startswith(c.rstrip(" …"))
    assert kern.citaat_kaart(T_24) == T_24


# --- uitvoer: nooit de wetszin ----------------------------------------------------------------------------------------

def test_de_uitvoer_is_nooit_de_wetszin():
    for v in _voorstellen().values():
        assert v["uitvoer"] != v["bron"]["citaat"] and len(v["uitvoer"].split()) <= 8, v["uitvoer"]
    # Zonder uitvoerbegrip en zonder model: het label van de bepaling.
    v = _voorstellen()["e1"]
    assert v["uitvoer"] == f"{IW}, art. 9 lid 5" and v["uitvoer_vraag"] is None


# --- grondslag in gewone taal -----------------------------------------------------------------------------------------

def test_de_grondslag_in_gewone_taal_en_waarom_blijft_voor_de_audit():
    for v in _voorstellen().values():
        g = v["grondslag"]
        assert g and "skelet" not in g and "uitvoerklasse" not in g and "operator" not in g.lower(), g
        assert v["bron"]["label"].split(", ", 1)[1] in g, g
        assert v["waarom"], "waarom blijft (de audit)"
    assert "“na”" in _voorstellen()["e1"]["grondslag"]


# --- ontbreekt: alleen korte begripsnamen -----------------------------------------------------------------------------

def test_ontbreekt_noemt_alleen_korte_begripsnamen_een_keer():
    for v in _voorstellen().values():
        for o in v["ontbreekt"]:
            assert len(o.split()) <= kern.MAX_WOORDEN_TERM and "“" not in o and not o[:1].isupper(), o
            assert kern.naamsleutel(o) not in ("een maand", "maand"), "een duur is een waarde"
            assert "termijn na" not in o, "een operator krijgt geen begrip of waardebereik"
        sleutels = [kern.naamsleutel(o) for o in v["ontbreekt"]]
        assert len(sleutels) == len(set(sleutels)), v["ontbreekt"]
    assert "dagtekening van het aanslagbiljet" in _voorstellen()["e1"]["ontbreekt"], "geen waardebereik"
    assert "betalingstermijn van een maand" in _voorstellen()["e4"]["ontbreekt"]


def test_een_zin_zonder_begrip_is_een_signaal_niet_iets_dat_ontbreekt():
    v = _voorstellen()["e4"]
    assert not any("dagtekening van het aanslagbiljet valt" in o for o in v["ontbreekt"])
    assert any(s.startswith("Geen begrip voor “Als de dagtekening") for s in v["signalen"]), v["signalen"]


def test_de_namen_worden_ontdubbeld_op_lidwoord_een_en_rol():
    d = _dossier()
    ruw = ["een begrip voor de invoer “één betalingstermijn”", "een begrip voor “een betalingstermijn”",
           "een begrip voor de voorwaarde “de betalingstermijn”", "het waardebereik van “termijn na”",
           "het waardebereik van “betalingstermijn”", "de berekening: geen operator of begrip in de tekst",
           f"een begrip voor de invoer “{T_24}”", "Eerst een begrip voor de uitvoer, wat “x” afleidt: …"]
    namen, overig = kern.kaart_ontbreekt(d, ruw)
    assert namen == ["betalingstermijn"]
    assert overig[0] == "de berekening: geen operator of begrip in de tekst"
    assert len(overig) == 2 and overig[1].startswith("Geen begrip voor “In afwijking van artikel 4:93"), overig


# --- geen kaartje zonder begrip of bewerking --------------------------------------------------------------------------

def test_zonder_begrip_of_bewerking_geen_kaartje():
    d = _dossier()
    groepen = kern.per_uitvoer(kern.inventaris(d))
    zonder = [ds for ds in groepen.values() if not kern.heeft_inhoud(kern.voorstel(d, ds))]
    assert [ds[0].element_id for ds in zonder] == ["e3"]


class NepApi:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.voorgesteld: list[dict[str, Any]] = []

    async def haal_werkgebied(self, wg):
        return {"id": wg, "bronnen": [{"id": f"s{n}", "bron_iri": b["bron_iri"], "label": b["label"],
                                       "rol": "analyseren"} for n, b in enumerate(self.data["bepalingen"])]}

    async def haal_weergave(self, bron_iri, vorm):
        b = next(b for b in self.data["bepalingen"] if b["bron_iri"] == bron_iri)
        return b["lijst"] if vorm == "lijst" else b["skelet"]

    async def lijst_begrippen(self, wg):
        return {"begrippen": [{"id": b["id"], "inhoud": {"naam": b["naam"], "waardebereik": b.get("waardebereik")},
                               "status": b["status"]} for b in self.data["begrippen"]],
                "primair": self.data["primair"]}

    async def lijst_regels(self, wg):
        return []

    async def haal_hierarchie(self, wg):
        return {}

    async def haal_werkvoortgang(self, wg, soort):
        return []

    async def zet_werkvoortgang(self, wg, soort, onderwerp, actie, *, verwachte_revisie=None, label=""):
        return {"onderwerp": onderwerp, "stand": "in_behandeling", "revisie": 1}

    async def leg_regelvoorstel_vast(self, wg, voorstel):
        self.voorgesteld.append(voorstel)
        return {"id": f"v-{len(self.voorgesteld)}", "status": "open"}


def _voer(api: NepApi, llm: Any = None):
    invoer = register.invoer("regels", "voorstellen", {"werkgebied_id": "wg-t"})
    settings = make_settings() if llm is not None else None
    return asyncio.run(regels.voer_uit(invoer, Context(api=api, settings=settings, llm=llm)))


def test_de_inventaris_noemt_wat_geen_kaartje_kreeg():
    api = NepApi(_termijnen())
    u = _voer(api)
    assert u.status == "ok"
    assert "e3" not in {v["bron"]["element_id"] for v in api.voorgesteld}
    assert "Leidraad Invordering 2008, bepaling 9.3" in u.tekst.split("\n")[-1] or \
        "Leidraad Invordering 2008, bepaling 9.3" in u.tekst, u.tekst
    assert u.meting["zonder_kaartje"] == 1


# --- uitvoer_vraag: één modelstap per run, code toetst ----------------------------------------------------------------

def _antwoord(namen: list[dict[str, Any]]):
    return response([tool_block("u1", un.TOOL, {"namen": namen})], "tool_use")


def test_een_modelstap_voor_alle_kaartjes_samen_en_code_toetst():
    llm = FakeLLM([_antwoord([
        {"nummer": 1, "naam": "vervaldag van de eerste termijn", "soort": "datum", "waarom": "lid 5 noemt wanneer"},
        # Een hele zin: weg.
        {"nummer": 2, "naam": "In afwijking van artikel 4:93 geldt als tijdstip van verrekening de dagtekening.",
         "soort": "datum", "waarom": ""},
        # Een bestaand begrip: weg.
        {"nummer": 3, "naam": "Betalingstermijn", "soort": "duur", "waarom": ""}])])
    api = NepApi(_termijnen())
    u = _voer(api, llm)
    assert len(llm.calls) == 1, "één aanroep per run"
    per = {v["bron"]["element_id"]: v for v in api.voorgesteld}
    assert per["e1"]["uitvoer_vraag"] == {"naam": "vervaldag van de eerste termijn", "soort": "datum",
                                          "waarom": "lid 5 noemt wanneer"}
    assert per["e1"]["uitvoer"] == "vervaldag van de eerste termijn"
    assert per["e2"]["uitvoer_vraag"] is None and per["e2"]["uitvoer"] == f"{IW}, art. 24 lid 1"
    assert per["e4"]["uitvoer_vraag"] is None
    assert u.meting["model"] is True and u.meting["uitvoernamen"] == 1


def test_een_storing_van_het_model_kost_alleen_de_naam():
    api = NepApi(_termijnen())
    u = _voer(api, FakeLLM([]))
    assert u.status == "ok" and all(v["uitvoer_vraag"] is None for v in api.voorgesteld)
    assert {v["uitvoer"] for v in api.voorgesteld} >= {f"{IW}, art. 9 lid 5"}


def test_de_toets_van_een_naam():
    bestaand = {"betalingstermijn"}
    assert un.toets("vervaldag van de eerste termijn", bestaand) == "vervaldag van de eerste termijn"
    assert un.toets("Vervaldag van de eerste termijn", bestaand) == "vervaldag van de eerste termijn"
    for slecht in ("de betalingstermijn", "een naam van negen woorden die echt veel te lang is",
                   "Als de dagtekening valt.", "bepalen van de vervaldag", "", "termijn na"):
        assert un.toets(slecht, bestaand) is None, slecht


def test_de_soort_komt_uit_de_waardebereiken_van_de_api():
    assert set(un.SOORTEN) == {"waar_onwaar", "datum", "tijdstip", "bedrag", "getal", "aantal", "percentage", "duur",
                               "tekst", "opsomming"}
