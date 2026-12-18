"""Samenhangsgraaf: structuur, annotaties en letterlijke verwijzingen, zonder afgeleide relaties."""
import pytest

from app import annotatie_v2_store as store
from app import db, samenhang
from gedeelde_bron import ART, LAW, ONE, TWO, element, request, snapshot

ANDER = "urn:bwb:BWBR0004770:artikel:10"
STUB = "urn:bwb:BWBR0002320:artikel:3"


@pytest.fixture(autouse=True)
async def database():
    db.init_engine("sqlite+aiosqlite://")
    await db.create_all()
    yield
    await db.dispose_engine()


def rijen(uit=None, inn=None):
    async def haal(iris):
        return uit or [], inn or []
    return haal


async def test_lid_toont_hele_artikel_met_structuur_annotaties_en_verwijzingen(monkeypatch):
    snap = snapshot()
    await store.batch(request(snap, [element(snap), element(snap, TWO, 0, 4)]), snap, "a")
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen(
        uit=[{"van": TWO, "naar": ONE, "anker": "het eerste lid"},
             {"van": ONE, "naar": ANDER, "anker": "artikel 10", "label": "Artikel 10"},
             {"van": ONE, "naar": STUB, "stub": "Awb, artikel 3"}],
        inn=[{"van": "urn:bwb:BWBR0004770:artikel:20:lid:1", "naar": ART, "label": "Artikel 20, lid 1"}]))
    g = await samenhang.samenhang(snapshot(ONE))
    ids = {k["id"]: k for k in g["knopen"]}
    assert g["artikel_iri"] == ART and g["verwijzingen_beschikbaar"]
    assert {LAW, ART, ONE, TWO} <= ids.keys()
    assert ("bevat", LAW, ART) in {(r["soort"], r["bron"], r["doel"]) for r in g["relaties"]}
    # binnen het artikel: gewone kant, geen randknoop
    assert any(r["bron"] == TWO and r["doel"] == ONE and r["groep"] == "verwijzingen" for r in g["relaties"])
    assert not ids[ONE]["rand"]
    assert ids[ANDER]["rand"] and ids[ANDER]["soort"] == "artikel" and ids[ANDER]["artikel"] == "10"
    assert ids[STUB]["soort"] == "extern" and ids[STUB]["label"] == "Awb, artikel 3"
    assert ids["urn:bwb:BWBR0004770:artikel:20:lid:1"]["lid"] == "1"
    markeringen = [k for k in g["knopen"] if k["soort"] == "markering"]
    assert len(markeringen) == 2 and "klasse:Rechtssubject" in ids
    assert all(k["element_id"] for k in markeringen)


async def test_afgewezen_en_verouderde_markeringen_blijven_weg(monkeypatch):
    snap = snapshot()
    await store.batch(request(snap, [element(snap), element(snap, TWO, 0, 4)]), snap, "a")
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen())
    # Andere tekst in lid 2 maakt het element daar verouderd.
    g = await samenhang.samenhang(snapshot(second="Gamma"))
    assert [k["tekst"] for k in g["knopen"] if k["soort"] == "markering"] == ["Alfa"]


async def test_verwijzingen_onbeschikbaar_geeft_toch_structuur(monkeypatch):
    async def faalt(iris):
        return None
    monkeypatch.setattr(samenhang, "_verwijzingen", faalt)
    g = await samenhang.samenhang(snapshot())
    assert not g["verwijzingen_beschikbaar"]
    assert not any(r["groep"] == "verwijzingen" for r in g["relaties"])
    assert {k["id"] for k in g["knopen"]} >= {LAW, ART, ONE, TWO}


async def test_afkapping_en_ontdubbeling(monkeypatch):
    veel = [{"van": ONE, "naar": f"urn:bwb:BWBR0004770:artikel:{i}"} for i in range(100, 100 + samenhang.MAX_VERWIJZINGEN + 1)]
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen(uit=veel + veel[:3]))
    g = await samenhang.samenhang(snapshot())
    assert g["afgekapt"]
    assert sum(r["groep"] == "verwijzingen" for r in g["relaties"]) == samenhang.MAX_VERWIJZINGEN


async def test_zonder_graaf_geen_fout_bij_verwijzingen(monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("GRAPHDB_URL", "")
    get_settings.cache_clear()
    assert await samenhang._verwijzingen([ONE]) is None
    get_settings.cache_clear()


def test_queries_beperken_zich_tot_de_scope():
    q = samenhang._uitgaand([ONE, TWO])
    assert f"<{ONE}>" in q and f"<{TWO}>" in q and "VALUES ?van" in q
    assert f"LIMIT {samenhang.MAX_VERWIJZINGEN + 1}" in samenhang._inkomend([ONE])


async def test_endpoint_vereist_gebruiker_en_meldt_capability(monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app import annotatie_v2
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("v2-samenhang")
    from app.main import app

    async def resolve(goal):
        return snapshot(goal.get("bron_iri", ART))
    monkeypatch.setattr(annotatie_v2, "_resolve_bron", resolve)
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/v1/annotatie/samenhang", params={"bron_iri": ONE})).status_code == 401
        headers = {"X-User-Id": "v2-samenhang"}
        r = await client.get("/v1/annotatie/samenhang", params={"bron_iri": ONE}, headers=headers)
        assert r.status_code == 200 and r.json()["artikel_iri"] == ART
        assert (await client.get("/v1/annotatie/capabilities", headers=headers)).json()["samenhang"]
    get_settings.cache_clear()


async def test_markeringen_dragen_herkomst_aandacht_en_spoor(monkeypatch):
    snap = snapshot()
    spoor = {"beslissing": {"door": "model"}, "twijfel": [{"reden": "DETECTOR_CONFLICT"}]}
    await store.batch(request(snap, [element(snap, trace=spoor, aandacht="geel", jas_subtype="parameter")]), snap, "a")
    await store.batch(request(snap, [element(snap, TWO, 0, 4)], batch_id="mens", revisions={TWO: 0}), snap, "jan", mens=True)
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen())
    g = await samenhang.samenhang(snapshot())
    per_tekst = {k["tekst"]: k for k in g["knopen"] if k["soort"] == "markering"}
    agent, mens = per_tekst["Alfa"], per_tekst["Beta"]
    assert (agent["herkomst"], agent["aandacht"], agent["subtype"], agent["beslist_door"], agent["twijfel"]) == \
        ("agent", "geel", "parameter", "model", True)
    assert (mens["herkomst"], mens["aandacht"], mens["beslist_door"], mens["twijfel"]) == ("mens", "", "", False)
    # Structuurknopen houden de lege standaardwaarden.
    assert all(k["herkomst"] == "" for k in g["knopen"] if k["soort"] != "markering")


async def test_een_terugval_markeert_wel_maar_krijgt_geen_klasseknoop(monkeypatch):
    from gedeelde_bron import TERUGVAL
    snap = snapshot(ONE)
    await store.batch(request(snap, [{**element(snap), **TERUGVAL}]), snap, "lex")
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen())
    g = await samenhang.samenhang(snap)
    [m] = [k for k in g["knopen"] if k["soort"] == "markering"]
    assert m["klasse"] == "" and m["beslist_door"] == "terugval"
    assert not any(k["soort"] == "klasse" for k in g["knopen"])
    assert not any(r["soort"] == "heeft_klasse" for r in g["relaties"])


async def test_structuurdeel_toont_zijn_artikelen_zonder_leden(monkeypatch):
    """Een overzichtsantwoord noemt hoofdstukken; de samenhang daarvan is het deel met zijn artikelen.
    Leden, markeringen en verwijzingen horen bij een geopend artikel."""
    import hashlib

    hfd = LAW + ":hoofdstuk:II"
    # Zoals de bronboom hem levert: `bwb:label` is alleen het woord, het nummer staat apart.
    nodes = [dict(bron_iri=LAW, parent_iri="", type="Wet", label="Wet", tekst=""),
             dict(bron_iri=hfd, parent_iri=LAW, type="Hoofdstuk", label="Hoofdstuk", nummer="II", tekst=""),
             dict(bron_iri=ART, parent_iri=hfd, type="Artikel", label="Artikel 9", tekst=""),
             dict(bron_iri=ONE, parent_iri=ART, type="Lid", label="Lid 1", tekst="Alfa"),
             dict(bron_iri=ANDER, parent_iri=hfd, type="Artikel", label="Artikel 10", tekst="")]
    for i, n in enumerate(nodes):
        n.update(bron_hash=hashlib.sha256(n["tekst"].encode()).hexdigest(), volgorde=i, bwb_id="BWBR0004770")
    snap = dict(snapshot_id=store.digest(nodes), doel=nodes[1], nodes=nodes)

    async def niet_vragen(iris):
        raise AssertionError("geen verwijzingsquery voor een structuurdeel")
    monkeypatch.setattr(samenhang, "_verwijzingen", niet_vragen)
    g = await samenhang.samenhang(snap)
    ids = {k["id"]: k for k in g["knopen"]}
    assert g["artikel_iri"] == hfd and g["verwijzingen_beschikbaar"]
    assert set(ids) == {LAW, hfd, ART, ANDER}
    assert ids[hfd]["soort"] == "deel" and ids[ART]["soort"] == "artikel" and not ids[ART]["rand"]
    assert ids[hfd]["label"] == "Hoofdstuk II", "het nummer hoort bij het label"
    assert {(r["bron"], r["doel"]) for r in g["relaties"]} == {(LAW, hfd), (hfd, ART), (hfd, ANDER)}


async def test_meer_doelen_in_een_regeling_halen_de_bronboom_een_keer_op(monkeypatch):
    """Een overzicht opent zijn delen in één verzoek. Per deel een verzoek haalde per deel de hele
    bronboom van de regeling op (de Leidraad: 1601 knopen, 8×); nu één keer per regeling."""
    import hashlib

    from httpx import ASGITransport, AsyncClient
    from app import annotatie_v2
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("v2-samenhang-meer")
    from app.main import app

    h2, h5 = LAW + ":hoofdstuk:II", LAW + ":hoofdstuk:V"
    nodes = [dict(bron_iri=LAW, parent_iri="", type="Wet", label="Wet", tekst=""),
             dict(bron_iri=h2, parent_iri=LAW, type="Hoofdstuk", label="Hoofdstuk", nummer="II", tekst=""),
             dict(bron_iri=ART, parent_iri=h2, type="Artikel", label="Artikel 9", tekst="Alfa"),
             dict(bron_iri=h5, parent_iri=LAW, type="Hoofdstuk", label="Hoofdstuk", nummer="V", tekst=""),
             dict(bron_iri=ANDER, parent_iri=h5, type="Artikel", label="Artikel 10", tekst="Beta")]
    for i, n in enumerate(nodes):
        n.update(bron_hash=hashlib.sha256(n["tekst"].encode()).hexdigest(), volgorde=i, bwb_id="BWBR0004770")
    opgehaald: list[str] = []

    async def haal(bwb):
        opgehaald.append(bwb)
        return nodes

    def snapshot_uit(rijen, bwb, doel):
        if doel["bron_iri"] not in {n["bron_iri"] for n in rijen}:
            from bronmodel import BronFout
            raise BronFout("Bronnode bestaat niet")
        return dict(snapshot_id=store.digest(rijen), doel=next(n for n in rijen if n["bron_iri"] == doel["bron_iri"]), nodes=rijen)

    monkeypatch.setattr(annotatie_v2.graaf_mod, "lees_rijen", haal)
    monkeypatch.setattr(annotatie_v2, "snapshot_uit", snapshot_uit)
    onbekend = LAW + ":hoofdstuk:XX"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/v1/annotatie/samenhang/meer", params=[("bron_iri", h5), ("bron_iri", h2), ("bron_iri", onbekend)],
                             headers={"X-User-Id": "v2-samenhang-meer"})
    assert r.status_code == 200
    data = r.json()
    assert opgehaald == ["BWBR0004770"], "één bronboom voor twee delen in dezelfde regeling"
    assert [s["artikel_iri"] for s in data["resultaten"]] == [h5, h2], "in de volgorde van het verzoek"
    assert [f["bron_iri"] for f in data["fouten"]] == [onbekend]
    assert {k["id"]: k["label"] for k in data["resultaten"][0]["knopen"]}[h5] == "Hoofdstuk V"
    get_settings.cache_clear()



async def test_meer_doelen_geeft_bij_een_httpexception_alleen_de_melding(monkeypatch):
    """Een fout per doel draagt een vaste zin, nooit de tekst van de exceptie (CodeQL py/stack-trace-exposure)."""
    from fastapi import HTTPException
    from httpx import ASGITransport, AsyncClient
    from app import annotatie_v2
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("v2-samenhang-fout")
    from app.main import app

    async def haal(bwb):
        return []

    async def samenhang_faalt(snapshots):
        return [HTTPException(422, "Dit doel kan niet.") for _ in snapshots]

    monkeypatch.setattr(annotatie_v2.graaf_mod, "lees_rijen", haal)
    monkeypatch.setattr(annotatie_v2, "snapshot_uit", lambda rijen, bwb, doel: doel)
    monkeypatch.setattr(annotatie_v2.samenhang_mod, "samenhangen", samenhang_faalt)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/v1/annotatie/samenhang/meer", params=[("bron_iri", ART)],
                             headers={"X-User-Id": "v2-samenhang-fout"})
    assert r.status_code == 200
    assert r.json()["fouten"] == [{"bron_iri": ART, "reden": annotatie_v2.NIET_OP_TE_BOUWEN}]
    get_settings.cache_clear()

def test_een_leidraadonderdeel_heet_naar_zijn_vindplaats_en_hoort_bij_zijn_divisie():
    """`artikel:9:o:d` hangt in de Leidraad onder divisie 9.2: de IRI liegt, de boom niet."""
    lr = "urn:bwb:BWBR0024096"
    nodes = {
        lr: {"bron_iri": lr, "type": "Regeling", "parent_iri": "", "nummer": "", "label": "Leidraad", "bwb_id": "BWBR0024096"},
        f"{lr}:artikel:9": {"bron_iri": f"{lr}:artikel:9", "type": "Divisie", "parent_iri": lr, "nummer": "9",
                            "label": "Artikel 9", "bwb_id": "BWBR0024096"},
        f"{lr}:artikel:9.2": {"bron_iri": f"{lr}:artikel:9.2", "type": "Divisie", "parent_iri": f"{lr}:artikel:9",
                              "nummer": "9.2", "label": "Artikel 9.2", "bwb_id": "BWBR0024096"},
        f"{lr}:artikel:9:o:d": {"bron_iri": f"{lr}:artikel:9:o:d", "type": "Onderdeel",
                                "parent_iri": f"{lr}:artikel:9.2", "nummer": "d.", "label": "Onderdeel d.",
                                "bwb_id": "BWBR0024096", "vindplaats": "Artikel 9.2, onderdeel d"},
    }
    k = samenhang.bronknoop(nodes[f"{lr}:artikel:9:o:d"], nodes=nodes)
    assert k.vindplaats == "Artikel 9.2, onderdeel d"
    assert (k.artikel, k.lid, k.bwb_id) == ("9.2", "", "BWBR0024096")
    # Zonder boom blijft de oude afleiding uit de IRI.
    assert samenhang.bronknoop(nodes[f"{lr}:artikel:9:o:d"]).artikel == "9"


def _label(*rijen_):
    knopen = {}
    samenhang.verwijzingen([("uit", r) for r in rijen_], knopen)
    return knopen[STUB].label


def test_label_van_een_verwijsdoel():
    van = {"van": ONE, "naar": STUB}
    # Een naam uit de graaf wint van alles.
    assert _label({**van, "label": "Artikel 3", "stub": "art. 3 (BWBR1)", "anker": "Awb"}) == "Artikel 3"
    # De brontekst noemt de wet: die wint van het id.
    assert _label({**van, "stub": "BWBR0002448", "anker": "Algemene termijnenwet"}) == "Algemene termijnenwet"
    assert _label({**van, "stub": "hoofdstuk 9 (BWBR1)", "anker": "hoofdstuk 9 van de Algemene douanewet"}) \
        == "hoofdstuk 9 van de Algemene douanewet"
    # Alleen een plek: het label van de importer zegt welke wet.
    assert _label({**van, "stub": "art. 8 (BWBR1)", "anker": "artikel 8, eerste lid"}) == "art. 8 (BWBR1)"
    assert _label({**van, "stub": "art. 8 (BWBR1)"}) == "art. 8 (BWBR1)"


def test_onzeker_doel_zegt_dat_het_onzeker_is():
    r = {"van": ONE, "naar": STUB, "stub": "art. 167 (BWBR1)", "anker": "artikel 167", "betrouwbaarheid": "laag"}
    assert _label(r) == "artikel 167 (doel onzeker)"


def test_label_hangt_niet_af_van_de_volgorde_van_de_rijen():
    plek = {"van": ONE, "naar": STUB, "stub": "BWBR1", "anker": "artikel 8"}
    naam = {"van": TWO, "naar": STUB, "stub": "BWBR1", "anker": "Algemene termijnenwet"}
    assert _label(plek, naam) == _label(naam, plek) == "Algemene termijnenwet"


def test_citeertitel_staat_onder_doel():
    assert samenhang.citeertitel_van({"doel": {"citeertitel": "Awb"}}) == "Awb"
    assert samenhang.citeertitel_van({"doel": {}}) == ""


async def test_samenhangen_rekent_per_artikel_een_keer_en_leest_de_markeringen_een_keer(monkeypatch):
    """Zes leden van één artikel waren zes keer de hele weergave (alle elementen en alle bronstanden) en zes keer de
    verwijzingen: op acceptatie ruim twee seconden per doel, en Termijnen (22 doelen) kwam niet binnen 30 s."""
    snap = snapshot()
    await store.batch(request(snap, [element(snap), element(snap, TWO, 0, 4)]), snap, "a")
    vragen: list[list[str]] = []

    async def verwijzingen(iris):
        vragen.append(iris)
        return [{"van": TWO, "naar": ONE, "anker": "het eerste lid"}], []
    monkeypatch.setattr(samenhang, "_verwijzingen", verwijzingen)
    lezingen = []
    echt = store.markeringen_bij

    async def markeringen_bij(bereiken):
        lezingen.append(len(bereiken))
        return await echt(bereiken)
    monkeypatch.setattr(store, "markeringen_bij", markeringen_bij)

    een, twee = await samenhang.samenhangen([snapshot(ONE), snapshot(TWO)])
    assert vragen == [sorted({ART, ONE, TWO})] and lezingen == [1]
    assert (een["doel"]["bron_iri"], twee["doel"]["bron_iri"]) == (ONE, TWO), "elk doel houdt zijn eigen doel"
    assert {k: v for k, v in een.items() if k != "doel"} == {k: v for k, v in twee.items() if k != "doel"}
    assert sum(k["soort"] == "markering" for k in een["knopen"]) == 2
    # Eén doel geeft hetzelfde als vóór deze route: `samenhang` is `samenhangen` van één.
    assert await samenhang.samenhang(snapshot(ONE)) == een


async def test_samenhangen_zet_een_fout_op_de_plek_van_zijn_doel(monkeypatch):
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen())
    kapot = {**snapshot(ONE), "doel": {"bron_iri": ART + ":lid:9"}}
    goed, fout = await samenhang.samenhangen([snapshot(ONE), kapot])
    assert goed["artikel_iri"] == ART and isinstance(fout, Exception)


async def test_meer_doelen_een_regeling_die_niet_komt_is_een_melding_voor_haar_doelen(monkeypatch):
    """Eén regeling die de graaf niet geeft, laat het overzicht niet vallen; geen enkele is wel een 503."""
    import httpx
    from httpx import ASGITransport, AsyncClient
    from app import annotatie_v2
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("v2-samenhang-regeling")
    from app.main import app

    elders = "urn:bwb:BWBR0002320:artikel:13"
    weg = {"BWBR0002320"}

    async def lees_rijen(bwb):
        if bwb in weg:
            raise httpx.ReadTimeout("te traag")
        return [bwb]
    monkeypatch.setattr(annotatie_v2.graaf_mod, "lees_rijen", lees_rijen)
    monkeypatch.setattr(annotatie_v2, "snapshot_uit", lambda rijen, bwb, doel: snapshot(doel["bron_iri"]))
    monkeypatch.setattr(samenhang, "_verwijzingen", rijen())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        vraag = dict(params=[("bron_iri", ONE), ("bron_iri", elders)], headers={"X-User-Id": "v2-samenhang-regeling"})
        r = await client.get("/v1/annotatie/samenhang/meer", **vraag)
        assert r.status_code == 200, r.text
        assert [s["doel"]["bron_iri"] for s in r.json()["resultaten"]] == [ONE]
        assert r.json()["fouten"] == [{"bron_iri": elders, "reden": annotatie_v2.GEEN_BRONBOOM}]
        weg.add("BWBR0004770")
        r = await client.get("/v1/annotatie/samenhang/meer", **vraag)
        assert r.status_code == 503
    get_settings.cache_clear()


async def test_samenhangen_zet_een_fout_van_de_verwijzingen_op_de_plek_van_zijn_doelen(monkeypatch):
    """Review dec 2026, AW7: een fout bij het ophalen van de verwijzingen van een artikel komt als exceptie op de plek
    van zijn doelen, zoals de docstring belooft, en breekt niet het hele verzoek."""
    async def faalt(iris):
        raise RuntimeError("graaf weg")
    monkeypatch.setattr(samenhang, "_verwijzingen", faalt)
    een, twee = await samenhang.samenhangen([snapshot(ONE), snapshot(TWO)])
    assert isinstance(een, RuntimeError) and isinstance(twee, RuntimeError)


async def test_markeringen_bij_leest_het_spoor_niet(monkeypatch):
    """Review dec 2026, AW7: de samenhang leest van het spoor alleen beslissing en twijfel (`graaf_element`)."""
    snap = snapshot()
    await store.batch(request(snap, [element(snap)]), snap, "a")
    [uit] = await store.markeringen_bij([(store.nodes_van(snap), store.bereik_van(snap))])
    [el] = uit["elementen"]
    assert "geproduceerd_door" not in el and set(el["trace"]) == {"beslissing", "twijfel"}
