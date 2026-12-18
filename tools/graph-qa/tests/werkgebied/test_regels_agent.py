"""De regels-agent (R5, ADR-018 bijlage A §2.2): vijf taken in code, op de kern (`agent/regels_kern.py`) en een
nep-api. Een conceptregel is een voorstel met herkomst `lex`; de stand per uitvoer zet hij met de stap-route, nooit met
de besluitroute; een ontbrekend begrip maakt hij niet."""
from __future__ import annotations

import asyncio
import copy
import json
from pathlib import Path

import pytest

from agent import regels_kern as kern
from agent.agents import Context, regels, register
from agent.overdracht import TAAKAGENTS
from agent.werkgebied_context import context_tekst
from agent.wetsanalyse_api import WetsanalyseApiFout

SET = json.loads((Path(__file__).resolve().parents[2] / "eval" / "regelsets" / "klein.json").read_text(encoding="utf-8"))


def _dossier(**vervang) -> kern.Dossier:
    d = copy.deepcopy(SET["dossier"])
    d.update(vervang)
    return kern.Dossier.uit(d)


# --- de kern --------------------------------------------------------------------------------------------------------

def test_de_inventaris_vindt_de_drie_soorten_dragers():
    d = _dossier()
    per = {}
    for x in kern.inventaris(d):
        per.setdefault(x.soort, []).append(x.element_id)
    assert per == {"afleidingsregel": ["e1", "e9"], "rechtsbetrekking": ["e6"], "tijdsaanduiding": ["e8"]}
    # Een Rechtsbetrekking zonder voorwaarde is geen drager; een Tijdsaanduiding aan een Afleidingsregel ook niet.
    zonder = copy.deepcopy(SET["dossier"])
    zonder["bepalingen"][1]["lijst"]["relaties"] = []
    assert "e6" not in {x.element_id for x in kern.inventaris(kern.Dossier.uit(zonder))}


def test_van_onder_naar_boven_volgt_de_keten():
    """De uitvoer van een regel die de keten eerder zet, komt eerder (bijlage A §5.2)."""
    d = _dossier()
    volgorde = [x.element_id for x in kern.inventaris(d)]
    assert volgorde.index("e6") < volgorde.index("e1"), "r1 (uitstel) staat in de keten, de rest niet"


def test_een_concept_uit_het_skelet():
    d = _dossier()
    groepen = kern.per_uitvoer(kern.inventaris(d))
    c = kern.concept(d, groepen["b1"])
    assert (c.soort, c.uitvoer, [i["naam"] for i in c.invoer]) == ("rekenregel", "termijnbedrag",
                                                                    ["belastingschuld", "percentage"])
    assert c.regelbegrip_id == "b4" and not c.ontbreekt
    a = c.aanmaak
    assert a["herkomst"] == "lex" and a["inhoud"]["uitvoer_begrip_id"] == "b1"
    assert [i["rol"] for i in a["inhoud"]["invoer"]] == ["invoer", "parameter"]
    assert {(x["element_id"], x["rol"]) for x in a["dragers"]} >= {("e1", "grondslag"), ("e2", "uitvoer")}
    assert [t["soort"] for t in a["inhoud"]["gevallen"][0]["uitkomst"]] == ["begrip", "tekst", "begrip"]


def test_een_ontbrekend_begrip_maakt_de_agent_niet():
    d = _dossier()
    c = kern.concept(d, kern.per_uitvoer(kern.inventaris(d))["el:e8"])
    assert c.aanmaak is None and any("uitvoer" in o for o in c.ontbreekt)


def test_de_gaten_komen_van_de_api_en_worden_niet_nagerekend():
    codes = {(g["code"], g["waar"]["soort"]) for g in kern.gaten(_dossier())}
    assert codes == {("geen_uitvoer", "skelet"), ("voorwaarde_zonder_begrip", "regel"), ("kring", "keten")}


@pytest.mark.parametrize(("a", "b", "uitkomst"), [
    ({"voorwaarden": {"verband": "alle", "delen": [{"element_ids": ["x"]}]}},
     {"voorwaarden": {"verband": "alle", "delen": [{"element_ids": ["x"], "niet": True}]}}, kern.SLUITEN_UIT),
    ({}, {"voorwaarden": {"verband": "alle", "delen": [{"element_ids": ["x"]}]}}, kern.SLUITEN_NIET_UIT),
    ({"voorrang": 1}, {}, kern.SLUITEN_UIT),
    ({"voorwaarden": {"verband": "een_van", "delen": [{"element_ids": ["x"]}]}},
     {"voorwaarden": {"verband": "alle", "delen": [{"element_ids": ["y"]}]}}, kern.NIET_VAST_TE_STELLEN),
])
def test_uitsluiting_per_paar(a, b, uitkomst):
    """Wat de code niet kan vaststellen, is een open punt voor de jurist, geen oordeel."""
    assert kern.paar(a, b) == uitkomst


def test_de_uitsluiting_en_een_kring():
    d = _dossier()
    [u] = kern.uitsluiting(d)
    assert u["uitvoer_begrip_id"] == "b5" and u["paren"][0]["uitkomst"] == kern.SLUITEN_UIT
    assert kern.kringen(d) == [["r2", "r3"]]


def test_voorbeelden_uit_de_voorwaarden():
    d = _dossier()
    rijen = kern.voorbeelden(d.regels[0], {b["id"]: b["naam"] for b in d.begrippen})
    soorten = [r["soort"] for r in rijen if r["geval"] == "A"]
    assert soorten[:2] == ["normaal", "niet_vervuld"] and soorten.count("grens") == 3
    assert any("net boven" in r["invoer"] and "501" in r["invoer"] for r in rijen)
    assert all(r["uitkomst"] == "open" for r in rijen), "de uitkomst geeft de jurist"


# --- de agent met een nep-api ---------------------------------------------------------------------------------------

class NepApi:
    def __init__(self, *, conflict: bool = False) -> None:
        self.voorgesteld: list[dict] = []
        self.stappen: list[tuple[str, str]] = []
        self.conflict = conflict
        d = SET["dossier"]
        self._lijst = {b["bron_iri"]: b["lijst"] for b in d["bepalingen"]}
        self._skelet = {b["bron_iri"]: b["skelet"] for b in d["bepalingen"]}

    async def haal_werkgebied(self, wg):
        if wg == "weg":
            raise WetsanalyseApiFout("niet gevonden", status=404)
        return {"id": wg, "bronnen": [{"id": f"s{n}", "bron_iri": b["bron_iri"], "label": b["label"], "rol": "analyseren"}
                                      for n, b in enumerate(SET["dossier"]["bepalingen"])]}

    async def haal_weergave(self, bron_iri, vorm):
        return self._lijst[bron_iri] if vorm == "lijst" else self._skelet[bron_iri]

    async def lijst_begrippen(self, wg):
        return {"begrippen": [{"id": b["id"], "inhoud": {"naam": b["naam"]}, "status": b["status"]}
                              for b in SET["dossier"]["begrippen"]], "primair": SET["dossier"]["primair"]}

    async def lijst_regels(self, wg):
        return copy.deepcopy(SET["dossier"]["regels"])

    async def haal_hierarchie(self, wg):
        return copy.deepcopy(SET["dossier"]["keten"])

    async def haal_werkvoortgang(self, wg, soort):
        assert soort == "regels"
        return []

    async def zet_werkvoortgang(self, wg, soort, onderwerp, actie, *, verwachte_revisie=None, label=""):
        self.stappen.append((onderwerp, actie))
        return {"onderwerp": onderwerp, "stand": "in_behandeling", "revisie": 1}

    async def leg_regelvoorstel_vast(self, wg, voorstel):
        if self.conflict:
            raise WetsanalyseApiFout("al een regel", status=409, reden="uitvoer_heeft_regel")
        self.voorgesteld.append(voorstel)
        return {"id": f"v-{len(self.voorgesteld)}", "status": "open"}


def _voer(taak: str, api: NepApi, **extra):
    invoer = register.invoer("regels", taak, {"werkgebied_id": "wg-klein", **extra})
    return asyncio.run(regels.voer_uit(invoer, Context(api=api, settings=None)))


def test_de_agent_staat_in_het_register_en_bij_de_overdracht():
    assert register.AGENTS["regels"] is regels and "regels" in TAAKAGENTS
    # ADR-021 bijlage B: `uitwerken` vraagt een model (per blok een kaartrun, `regel_kaart`); `voorstellen` één stap per
    # run voor de naam van de uitvoer (`regel_uitvoernaam`, alleen met een model van de beurt); de rest is code.
    assert regels.MODEL_TAKEN == frozenset({regels.Taak.VOORSTELLEN, regels.Taak.UITWERKEN})


def test_voorstellen_legt_kaartjes_neer_en_schrijft_geen_regel():
    """ADR-021 §7: Lex stelt alleen voor. Per uitvoer zonder regel een kaartje, ook als er een begrip ontbreekt (dat
    staat op het kaartje); de jurist maakt de regel."""
    api = NepApi()
    u = _voer("voorstellen", api)
    assert u.status == "ok" and u.voorstellen == [f"v-{n}" for n in range(1, len(api.voorgesteld) + 1)]
    eerste = next(v for v in api.voorgesteld if v["uitvoer_begrip_id"] == "b1")
    assert eerste["sleutel"] == "b1" and eerste["concept"]["uitvoer_begrip_id"] == "b1"
    assert "herkomst" not in eerste and "inhoud" not in eerste, "geen regel, een voorstel"
    assert all(t["soort"] in ("begrip", "woord", "waarde") for v in api.voorgesteld
               for g in v["concept"]["gevallen"] for t in g["uitkomst"]), "contract v2: geen tekst"
    assert ("b1", "starten") in api.stappen and all(a == "starten" for _, a in api.stappen), "nooit een besluit"
    assert "Regel maken" in u.tekst and "nog nodig" in u.tekst
    assert not u.tekst.startswith("*Dit is een proef"), "een voorstel schrijft niets; geen proef"
    assert "uitstel van betaling" not in u.tekst.split("ontbreekt")[0], "een uitvoer met een regel slaat hij over"
    assert u.meting["model"] is False and u.meting["voorgesteld"] == len(api.voorgesteld)


def test_een_conflict_bij_de_api_is_geen_dubbele_regel():
    u = _voer("voorstellen", NepApi(conflict=True))
    assert u.status == "ok" and u.voorstellen == []


def test_inventariseren_toetsen_uitsluiting_en_voorbeelden():
    api = NepApi()
    inv = _voer("inventariseren", api)
    assert "termijnbedrag" in inv.tekst and inv.meting["dragers"] == {"afleidingsregel": 2, "rechtsbetrekking": 1,
                                                                       "tijdsaanduiding": 1}
    assert "3 gaten" in _voer("volledigheidstoets", api).tekst
    uit = _voer("uitsluiting_toetsen", api)
    assert "sluiten elkaar uit" in uit.tekst and "kring" in uit.tekst
    vb = _voer("voorbeelden", api, regel_id="r1")
    assert vb.status == "ok" and vb.artefact["ref"]["regel_id"] == "r1"
    assert api.voorgesteld == [] and api.stappen == [], "lezen en toetsen schrijven niets"


def test_zonder_werkgebied_of_regel_vraagt_de_agent_het():
    assert _voer("voorbeelden", NepApi()).status == "geweigerd"
    invoer = register.invoer("regels", "inventariseren", {"werkgebied_id": ""})
    assert asyncio.run(regels.voer_uit(invoer, Context(api=NepApi(), settings=None))).status == "geweigerd"
    invoer = register.invoer("regels", "inventariseren", {"werkgebied_id": "weg"})
    assert asyncio.run(regels.voer_uit(invoer, Context(api=NepApi(), settings=None))).status == "geweigerd"


def test_een_regel_als_object_gaat_mee():
    p = register.parameters("regels", "voorbeelden", onderwerp={"soort": "regel", "id": "r1", "werkgebied_id": "wg"})
    assert p == {"werkgebied_id": "wg", "regel_id": "r1"}


# --- het dossier van het gesprek ------------------------------------------------------------------------------------

def test_het_dossier_noemt_de_stand_van_de_regels():
    wg = {"naam": "Termijnen", "werkvoortgang": {"telling": {"regels": {"in_behandeling": 1, "voorlopig_afgerond": 2}},
                                                 "onderwerpen": [{"soort": "regels", "onderwerp": "b1",
                                                                  "label": "termijnbedrag", "stand": "in_behandeling"}]}}
    tekst = context_tekst(wg)
    assert "Stand van de afleidingsregels per uitvoer (1 in behandeling, 2 voorlopig afgerond):" in tekst
    assert "- termijnbedrag: in behandeling" in tekst
    assert context_tekst({"naam": "Termijnen", "werkvoortgang": {"telling": {}}}) == "Werkgebied: Termijnen", \
        "zonder stand byte-gelijk"


# --- de vormen uit Termijnen (fase 4c) ------------------------------------------------------------------------------

def test_een_tijdsaanduiding_die_alleen_kwalificeert_is_geen_drager():
    """Bijlage A §2.2: alleen een Tijdsaanduiding die een tijdstip afleidt (een Operator met operanden erin). In
    Termijnen gaf elke losse termijn ("zes weken") anders een eigen regel (40 dragers, geen enkele verwacht)."""
    ids = {x.element_id for x in kern.inventaris(_dossier())}
    assert "e8" in ids and "e11" not in ids


@pytest.mark.parametrize(("naam", "kern_"), [("bepalen van het aantal termijnen", "aantal termijnen"),
                                             ("Bepalen termijnbedrag", "termijnbedrag"),
                                             ("bepalen van de vervaldagen van de termijnen", "vervaldagen van de termijnen"),
                                             ("termijnbedrag", "")])
def test_wat_een_regelbegrip_bepaalt(naam, kern_):
    assert kern.regelbegrip_kern(naam) == kern_


def test_de_uitvoer_volgt_uit_het_regelbegrip_van_de_drager():
    """Termijnen: aan de Afleidingsregel zelf hangt "bepalen van …", zonder uitvoerrelatie. Dan is dat het regelbegrip,
    en het uitvoerbegrip het begrip met die naam, of het langste waarmee de naam begint."""
    d = copy.deepcopy(SET["dossier"])
    d["bepalingen"][0]["lijst"]["relaties"] = [r for r in d["bepalingen"][0]["lijst"]["relaties"] if r["type"] != "uitvoer"]
    d["bepalingen"][0]["skelet"]["regels"][0]["uitvoer"] = []
    d["begrippen"] += [{"id": "rb", "naam": "bepalen van de termijnbedragen", "status": "concept"}]
    d["primair"]["e1"] = {"begrip_id": "rb", "naam": "bepalen van de termijnbedragen"}
    dos = kern.Dossier.uit(d)
    [x] = [x for x in kern.inventaris(dos) if x.element_id == "e1"]
    assert (x.begrip_id, x.regelbegrip_id) == ("b1", "rb")
    c = kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["b1"])
    assert c.regelbegrip_id == "rb" and c.uitvoer == "termijnbedrag"
    assert dos.uitvoer_van_regelbegrip("bepalen van iets anders") is None


# --- invoer als begrip, keuze, bevoegdheid en toepassing (meting R5, 8 dec 2026) -------------------------------------

def test_een_begrip_op_naam_en_in_de_tekst():
    d = _dossier()
    assert d.begrip_op_naam("De belastingschuld")["id"] == "b2"
    assert d.begrip_op_naam("belastingschuld bedraagt") is None
    assert [b["id"] for b in d.begrippen_in("het percentage van de belastingschuld en de belastingschuld")] == ["b3", "b2"]
    assert d.begrippen_in("bepalen termijnbedrag") == [{"id": "b1", "naam": "termijnbedrag"}], "nooit een regelbegrip"


def _keuze_dossier() -> dict:
    """Een Afleidingsregel zonder skelet in een bepaling met twee waarden van één uitvoer en een losse invoer."""
    d = copy.deepcopy(SET["dossier"])
    iri = "urn:bwb:BWBR9999999:artikel:9"
    def e(i, klasse, tekst, start):
        return {"id": i, "klasse": klasse, "tekst": tekst, "eigenaar_iri": iri, "lifecycle": "human_approved",
                "ankers": [{"start": start, "eind": start + len(tekst)}]}
    d["bepalingen"].append({"bron_iri": iri, "label": "art. 9", "rol": "analyseren", "skelet": {"regels": []},
                            "lijst": {"relaties": [], "elementen": [
                                e("k1", "Variabele en variabelewaarde", "maandelijks", 0),
                                e("k2", "Variabele en variabelewaarde", "het bedrag", 20),
                                e("k3", "Afleidingsregel", "Dan wordt in één keer betaald", 40),
                                e("k4", "Variabele en variabelewaarde", "één keer", 51)]}})
    d["begrippen"] += [{"id": "w", "naam": "wijze van betalen", "status": "concept"},
                       {"id": "wb", "naam": "bepalen van de wijze van betalen", "status": "concept"},
                       {"id": "bd", "naam": "bedrag", "status": "concept"}]
    d["primair"].update({"k1": {"begrip_id": "w", "naam": "wijze van betalen"},
                         "k4": {"begrip_id": "w", "naam": "wijze van betalen"},
                         "k2": {"begrip_id": "bd", "naam": "bedrag"},
                         "k3": {"begrip_id": "wb", "naam": "bepalen van de wijze van betalen"}})
    return d


def test_een_keuze_is_een_beslisregel_met_een_geval_per_waarde():
    dos = kern.Dossier.uit(_keuze_dossier())
    c = kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["w"])
    assert (c.soort, [g["label"] for g in c.gevallen]) == ("beslisregel", ["één keer", "maandelijks"])
    assert "keuze" in c.waarom and [i["naam"] for i in c.invoer] == ["bedrag"]
    assert any("dezelfde bepaling" in s for s in c.signalen), "invoer zonder relatie zegt het concept"
    assert c.aanmaak is not None


def test_een_rechtsbetrekking_in_een_afleidingsregel_is_de_drager():
    """De skill: een beslisregel over een bevoegdheid rust op de Rechtsbetrekking, niet op de Afleidingsregel eromheen."""
    d = _keuze_dossier()
    d["bepalingen"][-1]["lijst"]["elementen"].append(
        {"id": "k5", "klasse": "Rechtsbetrekking", "tekst": "wordt", "eigenaar_iri": "urn:bwb:BWBR9999999:artikel:9",
         "lifecycle": "human_approved", "ankers": [{"start": 44, "eind": 49}]})
    d["begrippen"].append({"id": "bv", "naam": "bevoegdheid", "status": "concept"})
    d["begrippen"].append({"id": "bbv", "naam": "bepalen van de bevoegdheid", "status": "concept"})
    d["primair"].update({"k5": {"begrip_id": "bv", "naam": "bevoegdheid"},
                         "k3": {"begrip_id": "bbv", "naam": "bepalen van de bevoegdheid"}})
    dos = kern.Dossier.uit(d)
    [x] = [x for x in kern.inventaris(dos) if x.begrip_id == "bv"]
    assert (x.soort, x.element_id, x.regelbegrip_id) == ("rechtsbetrekking", "k5", "bbv")
    assert "k3" not in {y.element_id for y in kern.inventaris(dos)}
    assert kern.concept(dos, [x]).soort == "beslisregel"


def test_een_toepassing_van_een_andere_bepaling_is_grondslag_van_dat_geval():
    d = copy.deepcopy(SET["dossier"])
    bron = d["bepalingen"][0]["bron_iri"]
    d["bepalingen"][1]["lijst"]["elementen"].append(
        {"id": "t1", "klasse": "Afleidingsregel", "tekst": "is artikel 1 van toepassing", "lifecycle": "human_approved",
         "eigenaar_iri": d["bepalingen"][1]["bron_iri"], "ankers": [{"start": 0, "eind": 27}]})
    d["bepalingen"][1]["lijst"]["relaties"].append(
        {"id": "Rt", "type": "toepassing", "van": {"id": "t1", "soort": "element"},
         "naar": {"id": bron, "soort": "bron", "tekst": "art. 1"}})
    for e in d["bepalingen"][0]["lijst"]["elementen"]:
        e.setdefault("eigenaar_iri", bron)
    dos = kern.Dossier.uit(d)
    groep = kern.per_uitvoer(kern.inventaris(dos))["b1"]
    assert {x.element_id for x in groep} == {"e1", "t1"}
    c = kern.concept(dos, groep)
    assert len(c.gevallen) == 1 and set(c.grondslag) == {"e1", "t1"}
    assert any("van toepassing" in s for s in c.signalen)


def test_geen_taak_is_nog_een_proef():
    """Sinds ADR-021 §7 schrijft geen taak een regel; de proefmarkering blijft voor een latere taak."""
    assert regels.PROEF == {}
    u = regels._als_proef(regels.Taak.VOORSTELLEN, regels.Uitkomst(taak="voorstellen", tekst="x"))
    assert u.tekst == "x"


# --- review 8 dec 2026 (methode-gaten fase 1–5) ---------------------------------------------------------------------

CATALOGUS = json.loads((Path(__file__).resolve().parents[4] / ".claude" / "skills" / "wetsanalyse" / "relaties.json")
                       .read_text(encoding="utf-8"))["typen"]


def test_de_set_klein_heeft_alleen_relaties_die_de_api_aanneemt():
    """Bevinding 4: de set had `invoer` naar een Tijdsaanduiding, wat de catalogus (en dus de api) weigert."""
    for b in SET["dossier"]["bepalingen"]:
        klasse = {e["id"]: e["klasse"] for x in SET["dossier"]["bepalingen"] for e in x["lijst"]["elementen"]}
        for r in b["lijst"]["relaties"]:
            t = CATALOGUS[r["type"]]
            assert klasse[r["van"]["id"]] in t["van"], r["id"]
            if r["naar"].get("soort", "element") == "element":
                assert klasse[r["naar"]["id"]] in t["naar"], r["id"]


def test_een_tijdsaanduiding_met_een_operator_erin_is_drager_met_zijn_operanden_als_invoer():
    """Bevinding 4: "afgeleid" langs wat de catalogus toestaat (een Operator met operanden in haar tekst), en die
    operanden zijn de invoer en de uitkomst."""
    d = _dossier()
    [x] = [x for x in kern.inventaris(d) if x.element_id == "e8"]
    assert x.soort == "tijdsaanduiding"
    c = kern.concept(d, [x])
    assert [i["naam"] for i in c.invoer] == ["betalingstermijn", "dagtekening van het aanslagbiljet"]
    assert [i["rol"] for i in c.invoer] == ["parameter", "invoer"]
    # De operand zonder eigen markeringsbegrip is het begrip dat zo heet (b8, ook de invoer), geen tekst die om een
    # tweede begrip vraagt (beoordeling 18 dec 2026: dubbel in `ontbreekt`).
    assert c.gevallen[0]["uitkomst"] == [{"soort": "begrip", "begrip_id": "b9"}, {"soort": "tekst", "tekst": "na"},
                                         {"soort": "begrip", "begrip_id": "b8"}]
    # In een Afleidingsregel rust de regel op die Afleidingsregel, niet op de Tijdsaanduiding erin.
    dd = copy.deepcopy(SET["dossier"])
    art2 = dd["bepalingen"][1]
    e8 = next(e for e in art2["lijst"]["elementen"] if e["id"] == "e8")
    art2["lijst"]["elementen"].append({**e8, "id": "ar", "klasse": "Afleidingsregel", "tekst": "De betaling vindt "
                                       + e8["tekst"], "ankers": [{**e8["ankers"][0], "start": e8["ankers"][0]["start"] - 18}]})
    assert "e8" not in {y.element_id for y in kern.inventaris(kern.Dossier.uit(dd))}


def _met_ontvanger() -> kern.Dossier:
    d = copy.deepcopy(SET["dossier"])
    d["begrippen"].append({"id": "ont", "naam": "ontvanger", "status": "concept"})
    return kern.Dossier.uit(d)


def test_de_tekst_van_een_rechtsbetrekking_is_geen_invoer():
    """Bevinding 5: "de ontvanger verleent uitstel" maakt de ontvanger geen invoer van de beslisregel."""
    d = _met_ontvanger()
    c = kern.concept(d, kern.per_uitvoer(kern.inventaris(d))["b5"])
    assert [i["naam"] for i in c.invoer] == ["belastingschuld"]


def test_een_invoer_zonder_eigen_begrip_blijft_ontbreken():
    """Bevinding 5: een invoer zonder begrip valt niet stil uiteen in de begrippen die haar tekst noemt."""
    d = copy.deepcopy(SET["dossier"])
    art1 = d["bepalingen"][0]
    art1["lijst"]["elementen"].append({"id": "x", "klasse": "Variabele en variabelewaarde",
                                       "tekst": "de belastingschuld na aftrek", "lifecycle": "saved"})
    art1["lijst"]["relaties"].append({"id": "Rx", "type": "invoer", "van": {"soort": "element", "id": "x",
                                      "tekst": "de belastingschuld na aftrek"}, "naar": {"soort": "element", "id": "e1"},
                                      "volgorde": 3, "lifecycle": "voorgesteld"})
    dos = kern.Dossier.uit(d)
    c = kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["b1"])
    assert c.ontbreekt == ["een begrip voor de invoer “de belastingschuld na aftrek”"] and c.aanmaak is None


def test_een_voorwaarde_zonder_begrip_is_een_signaal_geen_ontbrekend_onderdeel():
    """Bevinding 6: de api neemt zo'n regel aan met het gat `voorwaarde_zonder_begrip`."""
    d = copy.deepcopy(SET["dossier"])
    e7 = next(e for e in d["bepalingen"][1]["lijst"]["elementen"] if e["id"] == "e7")
    e7["tekst"] = "het verzoek is tijdig"
    d["regels"] = [r for r in d["regels"] if r["id"] != "r1"]
    d["begrippen"].append({"id": "rb5", "naam": "bepalen uitstel van betaling", "status": "concept"})
    dos = kern.Dossier.uit(d)
    c = kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["b5"])
    assert c.ontbreekt == [] and c.aanmaak is not None and c.invoer == []
    assert any("draagt geen eigen invoerbegrip" in s for s in c.signalen)
    # Met een eigen begrip is dat de invoer, zonder signaal.
    d["primair"]["e7"] = {"begrip_id": "b2", "naam": "belastingschuld"}
    dos = kern.Dossier.uit(d)
    c = kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["b5"])
    assert [i["naam"] for i in c.invoer] == ["belastingschuld"] and not c.signalen


def test_een_voorwaarde_neemt_de_invoer_die_de_catalogus_vastlegt():
    d = copy.deepcopy(SET["dossier"])
    art2 = d["bepalingen"][1]
    art2["lijst"]["elementen"].append({"id": "p", "klasse": "Parameter en parameterwaarde", "tekst": "500",
                                       "lifecycle": "saved"})
    art2["lijst"]["relaties"].append({"id": "Rp", "type": "invoer", "van": {"soort": "element", "id": "p"},
                                      "naar": {"soort": "element", "id": "e7"}, "lifecycle": "voorgesteld"})
    d["primair"]["p"] = {"begrip_id": "b3", "naam": "percentage"}
    dos = kern.Dossier.uit(d)
    c = kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["b5"])
    assert [i["naam"] for i in c.invoer] == ["percentage"], "de relatie gaat voor de namen in de tekst"


class NepApi422(NepApi):
    async def leg_regelvoorstel_vast(self, wg, voorstel):
        raise WetsanalyseApiFout("ongeldig", status=422, reden="geen_grondslag")


@pytest.mark.parametrize("api", [NepApi(conflict=True), NepApi422()])
def test_een_geweigerd_voorstel_laat_de_stand_staan(api):
    """Bevinding 11: de stand ging naar "in behandeling" vóór de POST, en bleef daar zonder regel."""
    u = _voer("voorstellen", api)
    assert api.stappen == [] and u.voorstellen == []


def test_het_kringsignaal_van_de_api_zonder_code_is_een_gat():
    """Bevinding 12: `regel_store._van_onder_naar_boven` zet alleen `soort: kring`."""
    keten = {"volgorde": ["r2", "r3", "r1"], "signalen": [{"soort": "kring", "regel_ids": ["r2", "r3"],
                                                           "melding": "Deze regels leiden elkaars invoer af: een kring."}]}
    [g] = [g for g in kern.gaten(_dossier(keten=keten)) if g["waar"]["soort"] == "keten"]
    assert g["code"] == "kring" and g["waar"]["id"] == "r2,r3" and g["tekst"].startswith("Deze regels")


def test_het_regelbegrip_blijft_bij_een_rechtsbetrekking_die_al_drager_is():
    """Bevinding 13: de Rechtsbetrekking heeft eigen voorwaarden en is al drager; de Afleidingsregel eromheen draagt het
    regelbegrip."""
    d = _keuze_dossier()
    iri = "urn:bwb:BWBR9999999:artikel:9"
    lijst = d["bepalingen"][-1]["lijst"]
    lijst["elementen"] += [
        {"id": "k5", "klasse": "Rechtsbetrekking", "tekst": "wordt", "eigenaar_iri": iri, "lifecycle": "human_approved",
         "ankers": [{"start": 44, "eind": 49}]},
        {"id": "k6", "klasse": "Voorwaarde", "tekst": "als het mag", "eigenaar_iri": iri, "lifecycle": "human_approved",
         "ankers": [{"start": 90, "eind": 101}]}]
    lijst["relaties"].append({"id": "Rv", "type": "voorwaarde", "van": {"soort": "element", "id": "k5"},
                              "naar": {"soort": "element", "id": "k6"}, "lifecycle": "voorgesteld"})
    d["begrippen"] += [{"id": "bv", "naam": "bevoegdheid", "status": "concept"},
                       {"id": "bbv", "naam": "bepalen van de bevoegdheid", "status": "concept"}]
    d["primair"].update({"k5": {"begrip_id": "bv", "naam": "bevoegdheid"},
                         "k3": {"begrip_id": "bbv", "naam": "bepalen van de bevoegdheid"}})
    dos = kern.Dossier.uit(d)
    [x] = [x for x in kern.inventaris(dos) if x.element_id == "k5"]
    assert x.regelbegrip_id == "bbv" and "k3" not in {y.element_id for y in kern.inventaris(dos)}
    assert kern.concept(dos, [x]).regelbegrip_id == "bbv"


def test_een_uitvoer_buiten_het_werkgebied_is_een_signaal():
    """Bevinding 14: als drager gaf die een 422 en kwam de hele regel op wacht."""
    d = copy.deepcopy(SET["dossier"])
    sk = d["bepalingen"][0]["skelet"]["regels"][0]
    sk["uitvoer"] = [{"soort": "element", "id": "elders", "tekst": "het termijnbedrag"}]
    d["primair"]["elders"] = {"begrip_id": "b1", "naam": "termijnbedrag"}
    dos = kern.Dossier.uit(d)
    c = kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["b1"])
    assert "elders" not in {x["element_id"] for x in c.dragers} and c.aanmaak is not None
    assert any("het termijnbedrag" in s and "niet is geannoteerd" in s for s in c.signalen)


@pytest.mark.parametrize(("tekst", "grens"), [("meer dan € 1.000", "999"), ("ten hoogste 1.000.000", "999999"),
                                              ("minder dan 2,5", "2,49"), ("ten minste 1.000,50", "1000,49")])
def test_de_grens_in_nederlandse_notatie(tekst, grens):
    """Bevinding 15: "1.000" was 1.0, dus de grensvoorbeelden waren 0, 1 en 2."""
    regel = {"inhoud": {"gevallen": [{"label": "A", "uitkomst": [], "voorwaarden": {
        "verband": "alle", "delen": [{"tekst": tekst, "element_ids": ["x"]}]}}]}}
    rijen = [r["invoer"] for r in kern.voorbeelden(regel) if r["soort"] == "grens"]
    assert rijen[0].endswith(f": {grens}")


def test_het_lidwoord_komt_uit_de_tekst():
    """Bevinding 16: zonder lidwoord maakte de api er "De termijnbedrag …" van (default "de")."""
    d = _dossier()
    groepen = kern.per_uitvoer(kern.inventaris(d))
    assert kern.concept(d, groepen["b1"]).aanmaak["inhoud"]["lidwoord"] == ""
    dd = copy.deepcopy(SET["dossier"])
    next(e for e in dd["bepalingen"][0]["lijst"]["elementen"] if e["id"] == "e2")["tekst"] = "het termijnbedrag"
    dos = kern.Dossier.uit(dd)
    assert kern.concept(dos, kern.per_uitvoer(kern.inventaris(dos))["b1"]).aanmaak["inhoud"]["lidwoord"] == "het"
    dd["begrippen"].append({"id": "rb", "naam": "bepalen van de vervaldag", "status": "concept"})
    dos = kern.Dossier.uit(dd)
    x = kern.inventaris(dos)[0]
    x.uitvoer_element, x.begrip_id, x.regelbegrip_id = "", "", "rb"
    assert kern.lidwoord(dos, [x]) == "de"


def test_het_dossier_leest_de_weergaven_tegelijk_begrensd_en_in_volgorde():
    """Review dec 2026, GK7: niet tot 120 aanroepen achter elkaar, maar hoogstens `PARALLEL_LEZEN` tegelijk; de volgorde
    van de bepalingen blijft die van de bronnen."""
    class Traag(NepApi):
        def __init__(self, n: int) -> None:
            super().__init__()
            self.iris = [f"urn:bwb:BWBR0000001:artikel:{i}" for i in range(n)]
            self.tegelijk = self.hoogst = 0

        async def haal_werkgebied(self, wg):
            return {"id": wg, "bronnen": [{"id": f"s{i}", "bron_iri": iri, "label": f"Art. {i}", "rol": "analyseren"}
                                          for i, iri in enumerate(self.iris)]}

        async def haal_weergave(self, bron_iri, vorm):
            self.tegelijk += 1
            self.hoogst = max(self.hoogst, self.tegelijk)
            # De latere bepalingen zijn sneller klaar: de volgorde mag daar niet van afhangen.
            await asyncio.sleep(0.001 * (len(self.iris) - self.iris.index(bron_iri)))
            self.tegelijk -= 1
            return {"elementen": [{"id": bron_iri}], "relaties": []} if vorm == "lijst" else {"regels": []}

    api = Traag(20)
    d, afgekapt = asyncio.run(regels.lees_dossier(api, "wg"))
    assert afgekapt == 0 and [b["bron_iri"] for b in d.bepalingen] == api.iris
    assert [b["lijst"]["elementen"][0]["id"] for b in d.bepalingen] == api.iris
    assert 1 < api.hoogst <= regels.PARALLEL_LEZEN


# --- voorstellen in contract v2 (ADR-021 §7, bijlage A) ------------------------------------------------------------

def test_een_term_wordt_begrip_woord_of_waarde_en_anders_een_melding():
    ontbreekt: list[str] = []
    assert kern.term_v2({"soort": "operator", "begrip_id": "b9"}, ontbreekt) == {"soort": "begrip", "begrip_id": "b9"}
    assert kern.term_v2({"soort": "tekst", "tekst": "verminderd met"}, ontbreekt) == {"soort": "woord", "woord": "min"}
    assert kern.term_v2({"soort": "tekst", "tekst": "na"}, ontbreekt) == {"soort": "woord", "woord": "na"}
    assert kern.term_v2({"soort": "tekst", "tekst": "12 maanden"}, ontbreekt) == {"soort": "waarde",
                                                                                 "waarde": "12 maanden"}
    assert kern.term_v2({"soort": "tekst", "tekst": "onbekend"}, ontbreekt)["soort"] == "waarde"
    assert kern.term_v2({"soort": "tekst", "tekst": "maandelijks"}, ontbreekt, keuze=True) == {
        "soort": "waarde", "waarde": "maandelijks"}
    assert kern.term_v2({"soort": "tekst", "tekst": "van toepassing"}, ontbreekt) is None and ontbreekt == []
    assert kern.term_v2({"soort": "tekst", "tekst": "de verschuldigde rente"}, ontbreekt) is None
    assert kern.term_v2({"soort": "tekst", "tekst": "de verschuldigde rente"}, ontbreekt) is None
    assert ontbreekt == ["een begrip voor “de verschuldigde rente”"], "één melding, niet dubbel"


def test_een_geval_in_v2_houdt_alleen_bestaande_begrippen():
    d = _dossier()
    d.primair["v1"] = {"begrip_id": "b2", "naam": "termijnbedrag"}
    ontbreekt: list[str] = []
    g = kern.geval_v2(d, {"label": "lid 2", "uitkomst": [{"soort": "tekst", "tekst": "zomaar tekst"}],
                          "voorwaarden": {"verband": "alle", "delen": [
                              {"tekst": "het termijnbedrag", "element_ids": ["v1"]},
                              {"tekst": "een voorwaarde zonder begrip", "element_ids": ["v2"]}]}},
                      "rekenregel", ontbreekt)
    assert g == {"label": "lid 2", "uitkomst": [], "voorwaarden": {"verband": "alle", "delen": [
        {"termen": [{"soort": "begrip", "begrip_id": "b2"}], "niet": False}]}}
    assert ontbreekt == ["een begrip voor “zomaar tekst”", "de berekening: geen operator of begrip in de tekst",
                         "een begrip voor de voorwaarde “een voorwaarde zonder begrip”"]
    assert kern.geval_v2(d, {"uitkomst": [{"soort": "tekst", "tekst": "van toepassing"}]}, "beslisregel", []) == {
        "label": "", "uitkomst": [], "voorwaarden": None}


def test_het_voorstel_van_de_set_klein():
    d = kern.Dossier.uit(SET["dossier"])
    for dragers in kern.per_uitvoer(kern.inventaris(d)).values():
        v = kern.voorstel(d, dragers)
        assert v["concept"]["soort"] == v["soort"] and v["concept"]["uitvoer_begrip_id"] == v["uitvoer_begrip_id"]
        assert v["element_ids"] and len(v["element_ids"]) == len(set(v["element_ids"]))
        assert not any(o.startswith("het regelbegrip") for o in v["ontbreekt"]), "het regelbegrip maakt de api"
        assert 1 <= len(v["concept"]["gevallen"]) <= 20
    assert all(i["begrip_id"] for i in v["invoer"]) and len({i["begrip_id"] for i in v["invoer"]}) == len(v["invoer"])


def test_een_berekening_in_vrije_tekst_krijgt_de_invoer_die_de_tekst_noemt():
    d = _dossier()
    invoer = [{"begrip_id": "b-dag", "naam": "Dagtekening van het aanslagbiljet"}, {"begrip_id": "b-jaar", "naam": "jaar"},
              {"begrip_id": "b-elders", "naam": "drempel"}, {"begrip_id": "", "naam": "maand"}]
    ontbreekt: list[str] = []
    g = kern.geval_v2(d, {"uitkomst": [{"soort": "tekst", "tekst": "zoveel termijnen als er na de dagtekening van het "
                                        "aanslagbiljet nog maanden van het jaar overblijven"}]}, "rekenregel", ontbreekt,
                      invoer)
    # In de volgorde van de tekst, alleen wat de tekst letterlijk noemt en wat een begrip heeft.
    assert g["uitkomst"] == [{"soort": "begrip", "begrip_id": "b-dag"}, {"soort": "begrip", "begrip_id": "b-jaar"}]
    assert "de berekening: geen operator of begrip in de tekst" not in ontbreekt
    # Een beslisregel krijgt zo geen begrippen in zijn uitkomst: daar is de uitkomst een keuze.
    b = kern.geval_v2(d, {"uitkomst": [{"soort": "tekst", "tekst": "het jaar"}]}, "beslisregel", [], invoer)
    assert b["uitkomst"] == [{"soort": "waarde", "waarde": "het jaar"}]


def _met_bereik(d, begrip_id, soort, **extra):
    d.begrippen = [*[b for b in d.begrippen if b.get("id") != begrip_id],
                   {"id": begrip_id, "naam": begrip_id, "waardebereik": {"soort": soort, **extra}}]
    return d


@pytest.mark.parametrize("bereik,soort", [("waar_onwaar", "beslisregel"), ("ja_nee", "beslisregel"),
                                          ("opsomming", "beslisregel"), ("bedrag", "rekenregel"),
                                          ("getal", "rekenregel"), ("tijdstip", "rekenregel"), ("duur", "rekenregel")])
def test_de_soort_volgt_uit_het_waardebereik_van_de_uitvoer(bereik, soort):
    d = _met_bereik(kern.Dossier(), "b-uit", bereik)
    x = kern.Drager(soort="rechtsbetrekking", element_id="e", tekst="", bron_iri="", label="", uitvoer_element="",
                    uitvoer_tekst="", begrip_id="b-uit")
    assert kern.regelsoort(d, x)[0] == soort
    # Zonder waardebereik beslissen de dragers, zoals voorheen.
    assert kern.regelsoort(kern.Dossier(), x)[0] == "beslisregel"


def test_een_waarde_buiten_het_bereik_valt_weg():
    ontbreekt: list[str] = []
    opsomming = {"soort": "opsomming", "waarden": ["Maandelijks", "In één keer"]}
    assert kern._binnen_bereik({"soort": "waarde", "waarde": "maandelijks"}, opsomming, ontbreekt) == {
        "soort": "waarde", "waarde": "Maandelijks"}
    assert kern._binnen_bereik({"soort": "waarde", "waarde": "per kwartaal"}, opsomming, ontbreekt) is None
    assert ontbreekt == ["een waarde binnen het bereik van de uitvoer in plaats van “per kwartaal”"]
    wo = {"soort": "waar_onwaar"}
    assert kern._binnen_bereik({"soort": "waarde", "waarde": "WAAR"}, wo, []) == {"soort": "waarde", "waarde": "waar"}
    assert kern._binnen_bereik({"soort": "waarde", "waarde": "van toepassing"}, wo, []) is None
    assert kern._binnen_bereik({"soort": "waarde", "waarde": "3"}, None, []) == {"soort": "waarde", "waarde": "3"}
    assert kern._binnen_bereik({"soort": "begrip", "begrip_id": "b"}, wo, []) == {"soort": "begrip", "begrip_id": "b"}


def test_een_woord_moet_passen_bij_de_soorten():
    """`soorten_in` uit de gegenereerde tabel (`operatoren.json`, ADR-021 bijlage A): maal past niet bij datums."""
    d = _met_bereik(_met_bereik(kern.Dossier(), "a", "datum"), "b", "datum")
    termen = [{"soort": "begrip", "begrip_id": "a"}, {"soort": "woord", "woord": "maal"},
              {"soort": "begrip", "begrip_id": "b"}]
    # Zonder waardebereik weet de code niet welke soorten ernaast staan: dan blijft het woord.
    assert kern._woord_past(kern.Dossier(), termen, []) == termen
    ontbreekt: list[str] = []
    assert kern._woord_past(d, termen, ontbreekt) == [termen[0], termen[2]]
    assert ontbreekt == ["een woord dat past bij datum in plaats van “maal”"]
    goed = [termen[0], {"soort": "woord", "woord": "eerder_dan"}, termen[2]]
    assert kern._woord_past(d, goed, []) == goed


def test_een_begrip_zonder_waardebereik_staat_op_het_kaartje():
    d = kern.Dossier.uit(SET["dossier"])
    for dragers in kern.per_uitvoer(kern.inventaris(d)).values():
        v = kern.voorstel(d, dragers)
        if v["uitvoer_begrip_id"] and v["soort"] != "specialisatie":
            assert v["concept"] and v["ontbreekt"], "een begrip zonder waardebereik staat bij naam op het kaartje"
            namen = {kern.naamsleutel(d.naam(b)) for b in kern._begrippen_in(v["concept"]["gevallen"], v["uitvoer_begrip_id"])
                     if not d.waardebereik(b)}
            assert namen <= {kern.naamsleutel(o) for o in v["ontbreekt"]}, (namen, v["ontbreekt"])
    # Met een waardebereik is de melding weg.
    d2 = kern.Dossier.uit(copy.deepcopy(SET["dossier"]))
    for b in d2.begrippen:
        b["waardebereik"] = {"soort": "bedrag"}
    for dragers in kern.per_uitvoer(kern.inventaris(d2)).values():
        v = kern.voorstel(d2, dragers)
        assert not {kern.naamsleutel(b["naam"]) for b in d2.begrippen} & {kern.naamsleutel(o) for o in v["ontbreekt"]}


# --- beoordeling Termijnen 18 dec 2026: de voorstelkaartjes ---------------------------------------------------------
# Alle 8 kaartjes op `kan_maken: false`, een afgekapte wetszin als uitvoer, dubbele vragen in `ontbreekt`, een
# waardebereik gevraagd voor een operator, en `waarom` in jargon ("het skelet heeft operatoren").

TERMIJNEN = Path(__file__).resolve().parents[2] / "eval" / "regelsets" / "termijnen.json"


def _termijnen() -> list[dict]:
    d = kern.Dossier.uit(json.loads(TERMIJNEN.read_text(encoding="utf-8"))["dossier"])
    return [kern.voorstel(d, ds) for ds in kern.per_uitvoer(kern.inventaris(d)).values()]


def test_de_uitvoer_is_een_begripsnaam_nooit_een_wetszin():
    for v in _termijnen():
        assert len(v["uitvoer"]) <= 80 and len(v["uitvoer"].split()) <= 12, v["uitvoer"]
        assert v["uitvoer"] != v["bron"]["citaat"], v["uitvoer"]
    # Zonder uitvoerbegrip en zonder naam van het model: het label van de bepaling, geen zin.
    [w] = [v for v in _termijnen() if not v["uitvoer_begrip_id"]]
    assert w["uitvoer"] == "Mijnbouwwet, art. 65" and "Winstaandeel" not in w["uitvoer"]


def test_een_kaartje_dat_niet_te_maken_is_zegt_wat_de_jurist_eerst_doet():
    """Wat eerst moet, is de vraag om het uitvoerbegrip (`uitvoer_vraag`, met de naam van Lex); `ontbreekt` noemt alleen
    namen (beoordeling 18 dec 2026, de voorstelkaartjes die iets zeggen)."""
    [w] = [v for v in _termijnen() if not v["uitvoer_begrip_id"]]
    assert not any(o.startswith("Eerst ") or "“" in o for o in w["ontbreekt"]), w["ontbreekt"]
    assert w["bron"]["citaat"].startswith("Winstaandeel wordt geheven") and w["uitvoer_vraag"] is None


def _sleutel(o: str) -> str:
    return kern.normaal(o.split("“", 1)[-1].rstrip("”…").removeprefix("de ").removeprefix("het "))


def test_ontbreekt_vraagt_elk_begrip_een_keer():
    for v in _termijnen():
        sleutels = [_sleutel(o) for o in v["ontbreekt"] if "“" in o]
        for i, a in enumerate(sleutels):
            for b in sleutels[i + 1:]:
                assert not (a.startswith(b) or b.startswith(a)), v["ontbreekt"]
    # Een duur als "een maand" is een waarde, geen ontbrekend begrip; een begrip dat zo heet ("de dagtekening van het
    # aanslagbiljet") is er al.
    alle = [o for v in _termijnen() for o in v["ontbreekt"]]
    assert not any("“een maand”" in o or "“één maand”" in o or "“de dagtekening van het aanslagbiljet”" in o
                   for o in alle), alle


def test_geen_waardebereik_voor_een_operator_en_een_duur_na_een_tijdstip_is_het_woord_na():
    d = copy.deepcopy(SET["dossier"])
    d["begrippen"].append({"id": "op", "naam": "termijn na", "status": "concept"})
    d["primair"]["e12"] = {"begrip_id": "op", "naam": "termijn na"}
    dos = kern.Dossier.uit(d)
    v = kern.voorstel(dos, kern.per_uitvoer(kern.inventaris(dos))["el:e8"])
    assert not any("termijn na" in o for o in v["ontbreekt"]), v["ontbreekt"]
    assert {"soort": "woord", "woord": "na"} in v["concept"]["gevallen"][0]["uitkomst"]
    assert {"soort": "begrip", "begrip_id": "op"} not in v["concept"]["gevallen"][0]["uitkomst"]


def test_waarom_in_gewone_taal():
    for v in [*_termijnen(), *(kern.voorstel(_dossier(), ds) for ds in kern.per_uitvoer(kern.inventaris(_dossier())).values())]:
        assert "skelet" not in v["waarom"] and "uitvoerklasse" not in v["waarom"], v["waarom"]
