"""De feitentoets op voorbeelden van Lex: termijnen en artikelverwijzingen naast de bron (Termijnen, 16 dec 2026)."""
from __future__ import annotations

import pytest

from agent.begrippen_pipeline import feitentoets as ft, kaartacties as ka
from agent.begrippen_pipeline.fragmenten import knip
from agent.begrippen_pipeline.model import Bron, Formulering, Manifest

IW = "BWBR0004770"
LID1 = Bron(bron_iri=f"urn:bwb:{IW}:artikel:9:lid:1", bron_hash="", label="art. 9 lid 1 IW 1990", regeling=IW,
            tekst="Een aanslag is invorderbaar zes weken na de dagtekening van het aanslagbiljet.")
LID3 = Bron(bron_iri=f"urn:bwb:{IW}:artikel:9:lid:3", bron_hash="", label="art. 9 lid 3 IW 1990", regeling=IW,
            tekst="Een navorderingsaanslag is invorderbaar één maand na de dagtekening van het aanslagbiljet.")
GELEZEN = [LID1, LID3]


@pytest.mark.parametrize(("tekst", "ankers", "codes"), [
    # De meetgevallen: een betalingstermijn van één maand bij een gewone aanslag, zonder anker.
    ("Een aanslag van Nora Bakker heeft dagtekening 28 februari 2028; de betalingstermijn van één maand vervalt "
     "op 28 maart 2028.", [], ["TERMIJN_ZONDER_BRON"]),
    ("Aanslag van Nora; invorderbaar na één maand (art. 9 lid 1 IW 1990).", [], ["TERMIJN_ANDERE_BEPALING"]),
    ("Een aanslag van Nora is invorderbaar na één maand.", [LID1], ["TERMIJN_ANDERE_BEPALING"]),
    ("Een navorderingsaanslag die ingevolge artikel 9, derde lid, Invorderingswet 1990 invorderbaar is één maand "
     "na dagtekening.", [], []),
    ("Het eerste lid van artikel 9 geldt: invorderbaar zes weken na dagtekening.", [], []),
    ("Ontvanger: de inspecteur die de AWR noemt (art. 2, lid 3, onderdeel b, AWR).", [], ["VERWIJZING_NIET_GELEZEN"]),
    ("Volgens artikel 12 IW 1990 is het anders.", [], ["VERWIJZING_NIET_GELEZEN"]),
    ("Een aanslag is invorderbaar zeven weken na dagtekening.", [LID1], ["TERMIJN_NIET_IN_BRON"]),
    ("Een aanslag is invorderbaar zeven weken na dagtekening.", [], ["TERMIJN_NIET_IN_BRON"]),
    # Geen vals alarm: bedragen, datums en jaartallen zijn geen termijn.
    ("Termijnbedrag: Sofie de Graaf ontvangt op 15 maart 2026 € 480 over 2025, in 12 delen van € 40.", [], []),
    ("Een aanslag van € 1.200 met dagtekening 1 april 2026.", [LID1], []),
])
def test_feitentoets(tekst, ankers, codes):
    assert ft.toets(tekst, ankers, GELEZEN).codes == codes


def test_de_uitleg_noemt_de_termijn_en_de_bepalingen():
    b = ft.toets("Invorderbaar na één maand.", [LID1], GELEZEN)
    assert b.uitleg == ['"één maand" staat niet in art. 9 lid 1 IW 1990, wel in art. 9 lid 3 IW 1990.']


def test_termijnen_en_verwijzingen_lezen():
    assert ft.termijnen("binnen een maand, 2 jaar of zes weken; 1,5 dag niet") == [
        ft.Termijn(1, "maand"), ft.Termijn(2, "jaar"), ft.Termijn(6, "week")]
    assert ft.verwijzingen("art. 9 lid 1 IW 1990 en het vijfde lid van artikel 9") == [
        ft.Verwijzing("9", "1", "IW 1990"), ft.Verwijzing("9", "5")]


def test_valideer_voorbeelden_draait_de_feitentoets_met_ankers():
    manifest = Manifest(bronnen=(LID1, LID3), formuleringen=(Formulering(
        element_id="e1", bron_iri=LID1.bron_iri, start=4, eind=11, tekst="aanslag", jas_klasse="Rechtsobject"),))
    k = ka.kant_uit({"id": "b1", "inhoud": {"naam": "aanslag", "definitie": "een vastgesteld bedrag"},
                     "leden": ["e1"]}, manifest)
    frs = knip(LID1) + knip(LID3)
    uit = ka.valideer_voorbeelden(k, {"voorbeelden": [
        {"tekst": "Aanslag: Jan krijgt op 1 maart 2026 een aanslag; hij betaalt binnen één maand.", "oordeel": "wel",
         "waarom": "Het is een aanslag.", "fragmenten": [frs[0].id, "Fbestaatniet"]},
        {"tekst": "Aanslag: Piet krijgt op 1 maart 2026 een aanslag, invorderbaar zes weken later.", "oordeel": "wel",
         "waarom": "Art. 9 lid 1.", "fragmenten": [frs[0].id]}]}, frs=frs, manifest=manifest)
    eerste, tweede = uit.voorstellen
    assert "TERMIJN_ANDERE_BEPALING" in eerste["aandachtspunten"]
    assert eerste["motivatie"].startswith("Het is een aanslag. Feitentoets: ")
    assert [f["id"] for f in eerste["fragmenten"]] == [frs[0].id]
    assert not {"TERMIJN_ANDERE_BEPALING", "TERMIJN_NIET_IN_BRON", "TERMIJN_ZONDER_BRON",
                "VERWIJZING_NIET_GELEZEN"} & set(tweede["aandachtspunten"])
    assert "Feitentoets" not in tweede["motivatie"]


def test_het_schema_vraagt_fragmenten_per_voorbeeld():
    frs = knip(LID1)
    item = ka.schema_voorbeelden(["k"], frs)["input_schema"]["properties"]["voorbeelden"]["items"]
    assert "fragmenten" in item["required"]
    assert item["properties"]["fragmenten"]["items"]["enum"] == [f.id for f in frs]


def test_artikel_en_lid_komen_uit_de_iri_ook_met_het_label_van_acceptatie():
    """Meting 16 dec 2026: het label heet "Artikel 9 · Lid 5 – Invorderingswet 1990"; alleen het label lezen
    maakte van 31 van 41 voorbeelden een ongelezen verwijzing."""
    lid5 = Bron(bron_iri=f"urn:bwb:{IW}:artikel:9:lid:5", bron_hash="", tekst="…",
                label="Artikel 9 · Lid 5 – Invorderingswet 1990")
    assert ft.plek(lid5) == (IW, "9", "5")
    zonder_iri = lid5.model_copy(update={"bron_iri": "urn:x", "regeling": IW})
    assert ft.plek(zonder_iri) == (IW, "9", "5")
    for tekst in ("art. 9 lid 5 Iw", "artikel 9, vijfde lid, Invorderingswet 1990", "art. 9 lid 5"):
        assert ft.toets(tekst, [], [lid5]).codes == []
    assert ft.toets("art. 9 lid 5 AWR", [], [lid5]).codes == ["VERWIJZING_NIET_GELEZEN"]
