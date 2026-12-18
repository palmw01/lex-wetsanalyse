"""Eén status per object (plan-statussen, besluit gebruiker 16 dec 2026): de weergavestatus en de drift met de webapp."""
import re
from pathlib import Path

from app import weergavestatus as w


def test_een_begrip_heeft_een_status_met_de_volgorde_van_het_plan():
    assert w.van_begrip("vervangen", herbeoordelen=["x"]) == {"status": "vervangen", "reden": ""}
    assert w.van_begrip("concept") == {"status": "te_doen", "reden": "Beoordelen en accorderen."}
    assert w.van_begrip("concept", poortredenen=["Er is nog geen voorbeeld."])["reden"] == "Accorderen: Er is nog geen voorbeeld."
    # Herbeoordelen is Te doen met een reden, ook als het begrip gevalideerd was.
    assert w.van_begrip("geaccordeerd", gevalideerd=True, herbeoordelen=["Geen grondslag meer."]) == {
        "status": "te_doen", "reden": "Herbeoordelen: Geen grondslag meer."}
    assert w.van_begrip("geaccordeerd", gevalideerd=True)["status"] == "gevalideerd"
    assert w.van_begrip("geaccordeerd")["status"] == "geaccordeerd"


def test_een_open_contextkoppeling_maakt_een_begrip_niet_te_doen():
    from app.begrip_store import stand_van
    context = {"rol": "context", "beoordeling": "open", "actualiteit": "actueel", "annotatie_beoordeeld": True}
    duiding = {**context, "rol": "duiding", "beoordeling": "akkoord"}
    assert stand_van("geaccordeerd", gevalideerd=False, p={"mag": True, "redenen": []},
                     koppelingen=[duiding, context])["status"] == "geaccordeerd"


def test_een_regel_heeft_een_status():
    assert w.van_regel("afgewezen")["status"] == "afgewezen"
    assert w.van_regel("vervangen")["status"] == "vervangen"
    assert w.van_regel("concept", open_punten=2)["reden"] == "Accorderen: eerst 2 open punten besluiten."
    assert w.van_regel("concept", open_punten=1)["reden"] == "Accorderen: eerst 1 open punt besluiten."
    assert w.van_regel("concept", poortredenen=["Een drager is open."])["reden"] == "Accorderen: Een drager is open."
    assert w.van_regel("concept", herkomst="lex")["reden"] == "Voorstel van Lex: beoordelen en accorderen."
    # Gevalideerd (ADR-021 §5): geaccordeerd en elk geval heeft een voorbeeld op *ja*.
    een, twee = [{"label": ""}], [{"label": "jong"}, {"label": "oud"}]
    assert w.van_regel("geaccordeerd")["status"] == "geaccordeerd"
    assert w.van_regel("geaccordeerd", gevallen=een, voorbeelden=[{"oordeel": "ja"}, {"oordeel": "open"}])[
        "status"] == "gevalideerd"
    assert w.van_regel("geaccordeerd", gevallen=een, voorbeelden=[{"oordeel": "nee"}])["status"] == "geaccordeerd"
    assert w.van_regel("geaccordeerd", gevallen=twee, voorbeelden=[{"oordeel": "ja", "geval": "jong"}])[
        "status"] == "geaccordeerd"
    assert w.van_regel("geaccordeerd", gevallen=twee, voorbeelden=[
        {"oordeel": "ja", "geval": "jong"}, {"oordeel": "ja", "geval": "oud"}])["status"] == "gevalideerd"
    assert w.van_regel("concept", gevallen=een, voorbeelden=[{"oordeel": "ja"}])["status"] == "te_doen"
    assert w.regel_kaart({"status": "concept", "herkomst": "jurist", "inhoud": {}, "open_punten": {"open": 0},
                          "accorderen": {"mag": True, "redenen": []}})["reden"] == "Beoordelen en accorderen."


def test_de_tellers_sluiten_elkaar_uit():
    standen = [w.stand("te_doen", "x"), w.stand("geaccordeerd"), w.stand("te_doen", "y")]
    assert w.tellers(standen) == {"te_doen": 2, "geaccordeerd": 1}
    assert sum(w.tellers(standen).values()) == len(standen)


def test_de_webapp_draagt_dezelfde_woorden_en_tonen():
    """`frontend/lib/status.ts` is de kopie voor de webapp, zoals `lib/jas.ts` bij de JAS-klassen."""
    ts = (Path(__file__).resolve().parents[2] / "frontend" / "lib" / "status.ts").read_text(encoding="utf-8")
    assert tuple(re.findall(r'^\s*"?(\w+)"?: \{ label: "', ts, re.M)) == w.STATUSSEN
    for status in w.STATUSSEN:
        rij = re.search(rf'^\s*"?{status}"?: \{{ label: "([^"]+)", toon: "(\w+)" \}}', ts, re.M)
        assert rij, status
        assert (rij.group(1), rij.group(2)) == (w.LABEL[status], w.TOON[status])
    for soort, statussen in w.PER_SOORT.items():
        rij = re.search(rf'^\s*{soort}: \[([^\]]*)\]', ts, re.M)
        assert rij, soort
        assert tuple(re.findall(r'"(\w+)"', rij.group(1))) == statussen


def test_een_annotatielaag_heeft_een_status():
    assert w.van_annotatie("in_review", markeringen=3, te_beoordelen=2)["reden"] == "Beoordelen: 2 markeringen staan nog open."
    assert w.van_annotatie("in_review", markeringen=3, te_beoordelen=1)["reden"] == "Beoordelen: 1 markering staat nog open."
    assert w.van_annotatie("in_review", markeringen=3, te_beoordelen=0)["reden"].startswith("Accorderen: alle")
    assert w.van_annotatie("in_review", markeringen=0, te_beoordelen=0)["status"] == "te_doen"
    assert w.van_annotatie("geaccordeerd", markeringen=1, te_beoordelen=1) == {"status": "geaccordeerd", "reden": ""}
    assert w.van_annotatie("gepromoveerd", markeringen=1, te_beoordelen=0)["status"] == "geaccordeerd"


def test_samenloop_volgt_de_voorrang():
    assert w.samen([]) is None
    assert w.samen([w.stand("geaccordeerd"), w.stand("te_doen", "a"), w.stand("te_doen", "b")]) == w.stand("te_doen", "a")
    assert w.samen([w.stand("te_doen", "a"), w.stand("vervangen")])["status"] == "vervangen"
    assert w.samen([w.stand("geaccordeerd"), w.stand("gevalideerd")])["status"] == "gevalideerd"


def test_een_scenario_is_gevalideerd_na_een_naspeling_waarin_elke_stap_klopte():
    klopt = {"afgerond": "2026-12-16", "opnieuw_naspelen": False,
             "telling": {"klopt": 3, "klopt_niet": 0, "onduidelijk": 0, "open": 0}}
    assert w.van_scenario("concept") == {"status": "te_doen", "reden": w.BEOORDELEN_EN_ACCORDEREN}
    assert w.van_scenario("concept", open_signalen=2)["reden"] == "Accorderen: eerst 2 signalen besluiten."
    assert w.van_scenario("geaccordeerd")["status"] == "geaccordeerd"
    assert w.van_scenario("geaccordeerd", naspeling=klopt)["status"] == "gevalideerd"
    assert w.van_scenario("geaccordeerd", naspeling={**klopt, "telling": {**klopt["telling"], "klopt_niet": 1}})["status"] == "geaccordeerd"
    assert w.van_scenario("geaccordeerd", naspeling={**klopt, "afgerond": None})["status"] == "geaccordeerd"
    assert w.van_scenario("geaccordeerd", naspeling={**klopt, "opnieuw_naspelen": True})["reden"].startswith("Opnieuw naspelen")


def test_een_open_punt_is_te_doen_of_besloten():
    assert w.van_open_punt("open")["status"] == "te_doen"
    for s in ("gekozen", "getoetst", "gesignaleerd"):
        assert w.van_open_punt(s) == {"status": "besloten", "reden": ""}


def test_de_bronselectie_van_een_deelvraag_is_te_doen_tot_ze_beoordeeld_is():
    assert w.van_bronselectie("niet_gestart") == {"status": "te_doen", "reden": "Bronnen selecteren."}
    assert w.van_bronselectie("voorlopig_afgerond")["reden"] == "Beoordelen."
    assert w.van_bronselectie("beoordeeld") == {"status": "geaccordeerd", "reden": ""}
    assert w.van_bronselectie("beoordeeld", opnieuw_bekijken=True, opnieuw_reden="voorstel")["reden"].startswith("Opnieuw bekijken")
