"""De complete graaf: alle regelingen samen, één keer opgehaald per toestand, gecomprimeerd geleverd."""
import asyncio
import hashlib

import pytest
from bronmodel import BronFout

from app import annotatie_v2_store as store
from app import db, graaf

IW, AWB = "urn:bwb:BWBR0004770", "urn:bwb:BWBR0005537"
H2, A9, L1, A10 = f"{IW}:hoofdstuk:II", f"{IW}:artikel:9", f"{IW}:artikel:9:lid:1", f"{IW}:artikel:10"
A4_94A = f"{AWB}:artikel:4%3A94a"
BUITEN = "urn:bwb:BWBR0002320:artikel:3"


def _knopen(bwb: str, rijen: list[tuple[str, str, str, str, str]]) -> dict:
    nodes = {}
    for i, (iri, ouder, soort, label, tekst) in enumerate(rijen):
        nodes[iri] = dict(bron_iri=iri, parent_iri=ouder, type=soort, label=label, nummer="", tekst=tekst,
                          bron_hash=hashlib.sha256(tekst.encode()).hexdigest(), volgorde=i, bwb_id=bwb)
    return nodes


BRONBOMEN = {
    "BWBR0004770": _knopen("BWBR0004770", [
        (IW, "", "Regeling", "Invorderingswet 1990", ""),
        (H2, IW, "Hoofdstuk", "Hoofdstuk", ""),
        (A9, H2, "Artikel", "Artikel 9", ""),
        (L1, A9, "Lid", "Lid 1", "De ontvanger vordert in."),
        (A10, H2, "Artikel", "Artikel 10", "Uitstel."),
    ]),
    "BWBR0005537": _knopen("BWBR0005537", [
        (AWB, "", "Regeling", "Algemene wet bestuursrecht", ""),
        (A4_94A, AWB, "Artikel", "Artikel 4:94a", "Kwijtschelding."),
    ]),
}
BRONBOMEN["BWBR0004770"][H2]["nummer"] = "II"


class Graafbron:
    """Fake GraphDB: toestanden, bronbomen en verwijzingen; telt wat er wordt opgehaald."""

    def __init__(self) -> None:
        self.toestand = {"BWBR0004770": "http://wetten.overheid.nl/id/BWBR0004770/2026-07-01/0",
                         "BWBR0005537": "http://wetten.overheid.nl/id/BWBR0005537/2026-08-15/0"}
        self.bronbomen: list[str] = []
        #: `bwb:inhoudHash` per regeling; leeg = een graaf van vóór de hash (dan telt de toestand, met verloop).
        self.inhoud: dict[str, str] = {}

    async def select(self, client, query: str) -> list[dict]:
        if "bwb:toestandUrl" in query:
            gekozen = [b for b in self.toestand if f'"{b}"' in query] or list(self.toestand)
            return [{"bwbId": b, "toestand": self.toestand[b], "citeertitel": BRONBOMEN[b][next(iter(BRONBOMEN[b]))]["label"],
                     **({"inhoud": self.inhoud[b]} if b in self.inhoud else {})}
                    for b in sorted(gekozen)]
        if "urn:bwb:graph:BWBR0004770" in query:
            return [{"van": L1, "naar": A4_94A, "anker": "artikel 4:94a van de Awb", "label": "Artikel 4:94a"},
                    {"van": L1, "naar": BUITEN, "anker": "artikel 3", "stub": "Awr, artikel 3"}]
        return []

    async def bronrijen(self, bwb: str) -> list[dict]:
        self.bronbomen.append(bwb)
        return [bwb]                      # snapshot_uit hieronder leest alleen het id

    @staticmethod
    def snapshot(rijen, bwb, doel):
        nodes = BRONBOMEN[bwb]
        return {"snapshot_id": "s", "doel": nodes[next(iter(nodes))], "nodes": nodes, "citeertitel": ""}


@pytest.fixture
def bron(monkeypatch):
    b = Graafbron()
    monkeypatch.setattr(graaf, "sparql_select", b.select)
    monkeypatch.setattr(graaf, "haal_bronrijen", b.bronrijen)
    monkeypatch.setattr(graaf, "snapshot_uit", b.snapshot)

    async def elementen(nodes):
        return [{"id": "e1", "klasse": "Rechtssubject", "tekst": "ontvanger", "lifecycle": "voorgesteld",
                 "eigenaar_iri": L1, "ankers": [{"bron_iri": L1}], "trace": {}}]
    monkeypatch.setattr(store, "graaf_elementen", elementen)
    graaf.leeg_cache()
    yield b
    graaf.leeg_cache()


@pytest.fixture(autouse=True)
async def database():
    db.init_engine("sqlite+aiosqlite://")
    await db.create_all()
    yield
    await db.dispose_engine()


async def test_alle_regelingen_in_een_graaf(bron):
    g = await graaf.graaf()
    ids = {k["id"]: k for k in g["knopen"]}
    assert [r["bwb_id"] for r in g["regelingen"]] == ["BWBR0004770", "BWBR0005537"]
    assert ids[IW]["label"] == "Invorderingswet 1990" and ids[H2]["label"] == "Hoofdstuk II"
    assert all(k["tekst"] == "" for k in g["knopen"] if k["id"].startswith("urn:bwb:")), "geen tekst: de graaf blijft licht"
    paren = {(r["soort"], r["bron"], r["doel"]) for r in g["relaties"]}
    assert {("bevat", IW, H2), ("bevat", H2, A9), ("bevat", A9, L1)} <= paren
    # Een verwijzing naar een andere geladen regeling is een gewone lijn; naar buiten een randknoop.
    assert ("verwijst_naar", L1, A4_94A) in paren and not ids[A4_94A]["rand"]
    assert ids[BUITEN]["rand"] and ids[BUITEN]["soort"] == "extern" and ids[BUITEN]["label"] == "Awr, artikel 3"
    assert ("markeert", "element:e1", L1) in paren and "klasse:Rechtssubject" in ids


async def test_de_bronboom_wordt_per_toestand_een_keer_opgehaald(bron):
    eerste = await graaf.graaf()
    await graaf.graaf()
    assert sorted(bron.bronbomen) == ["BWBR0004770", "BWBR0005537"], "de tweede keer uit de cache"
    bron.toestand["BWBR0004770"] = "http://wetten.overheid.nl/id/BWBR0004770/2027-01-01/0"
    nieuw = await graaf.graaf()
    assert sorted(bron.bronbomen) == ["BWBR0004770", "BWBR0004770", "BWBR0005537"], "een nieuwe toestand: opnieuw"
    assert nieuw["versie"] != eerste["versie"], "de werkplek cachet zijn layout op de versie"


async def test_de_wettekst_wordt_bewaard_en_de_markeringen_komen_vers(bron, monkeypatch):
    """De omgezette wettekst (bronknopen, verwijzingen, randknopen) blijft staan zolang de delen dezelfde zijn; de
    markeringen zijn bij elk verzoek nieuw. Een nieuwe toestand zet de wettekst opnieuw om."""
    omgezet = []
    echt = graaf.bronknoop
    monkeypatch.setattr(graaf, "bronknoop", lambda *a, **k: omgezet.append(1) or echt(*a, **k))
    eerste = await graaf.graaf()
    aantal = len(omgezet)

    async def anders(nodes):
        return [{"id": "e2", "klasse": "Rechtsfeit", "tekst": "vordert", "lifecycle": "voorgesteld",
                 "eigenaar_iri": L1, "ankers": [{"bron_iri": L1}], "trace": {}}]
    monkeypatch.setattr(store, "graaf_elementen", anders)
    tweede = await graaf.graaf()
    assert len(omgezet) == aantal, "dezelfde stand: de wettekst wordt niet opnieuw omgezet"
    ids = {k["id"] for k in tweede["knopen"]}
    assert "element:e2" in ids and "element:e1" not in ids, "de markeringen komen vers"
    assert [k for k in tweede["knopen"] if k["id"].startswith("urn:")] == [k for k in eerste["knopen"] if k["id"].startswith("urn:")]
    assert ("verwijst_naar", L1, BUITEN) in {(r["soort"], r["bron"], r["doel"]) for r in tweede["relaties"]}
    bron.toestand["BWBR0004770"] = "http://wetten.overheid.nl/id/BWBR0004770/2027-01-01/0"
    await graaf.graaf()
    assert len(omgezet) > aantal, "een nieuwe toestand: opnieuw omgezet"


async def test_lees_bron_haalt_per_toestand_een_keer_op_ook_tegelijk(bron):
    uit = await asyncio.gather(*(graaf.lees_bron({"bron_iri": A9}) for _ in range(5)))
    assert bron.bronbomen == ["BWBR0004770"], "een scherm vraagt drie routes tegelijk: één bronboom"
    assert all(s is uit[0] for s in uit) and A9 in store.nodes_van(uit[0])
    await graaf.lees_bron({"bron_iri": L1})
    assert bron.bronbomen == ["BWBR0004770"], "een andere bepaling in dezelfde regeling: dezelfde boom"
    bron.toestand["BWBR0004770"] = "http://wetten.overheid.nl/id/BWBR0004770/2027-01-01/0"
    await graaf.lees_bron({"bron_iri": A9})
    assert bron.bronbomen == ["BWBR0004770"], "de toestand zelf onthoudt een leesroute even (TOESTAND_TTL_S)"
    graaf._TOESTAND.clear()   # zoals na TOESTAND_TTL_S
    await graaf.lees_bron({"bron_iri": A9})
    assert bron.bronbomen == ["BWBR0004770"] * 2, "een nieuwe toestand: opnieuw"


async def test_lees_bron_bij_dezelfde_toestand_verloopt(bron, monkeypatch):
    await graaf.lees_bron({"bron_iri": A9})
    monkeypatch.setattr(graaf, "GELDIG_S", 0)
    await graaf.lees_bron({"bron_iri": A9})
    assert bron.bronbomen == ["BWBR0004770"] * 2, "een herimport houdt soms de toestand; de tekst mag niet blijven hangen"


async def test_met_een_inhoudshash_verloopt_niets_en_telt_alleen_de_inhoud(bron, monkeypatch):
    """F4: de sleutel is de inhoud. Dezelfde hash houdt de boom, ook na de grens; andere tekst bij dezelfde toestand
    (een herimport met een andere parser) haalt hem opnieuw op."""
    bron.inhoud["BWBR0004770"] = "a" * 64
    await graaf.lees_bron({"bron_iri": A9})
    monkeypatch.setattr(graaf, "GELDIG_S", 0)
    await graaf.lees_bron({"bron_iri": A9})
    assert bron.bronbomen == ["BWBR0004770"], "zelfde inhoud: geen nieuwe query"
    bron.inhoud["BWBR0004770"] = "b" * 64
    graaf._TOESTAND.clear()   # zoals na TOESTAND_TTL_S
    await graaf.lees_bron({"bron_iri": A9})
    assert bron.bronbomen == ["BWBR0004770"] * 2, "andere inhoud, zelfde toestand: opnieuw"


async def test_de_toestand_blijft_even_bewaard_en_verloopt(bron, monkeypatch):
    """Een scherm vraagt per regeling een paar keer de bronboom: de toestand komt dan één keer uit de graaf, tot
    `TOESTAND_TTL_S` voorbij is."""
    sparql = []
    echt = graaf.sparql_select
    monkeypatch.setattr(graaf, "sparql_select", lambda c, q: sparql.append(q) or echt(c, q))
    await graaf.lees_bron({"bron_iri": A9})
    await graaf.lees_rijen("BWBR0004770")
    assert len(sparql) == 1
    monkeypatch.setattr(graaf, "TOESTAND_TTL_S", 0)
    await graaf.lees_bron({"bron_iri": A9})
    assert len(sparql) == 2


async def test_lees_bron_weigert_wat_er_niet_is(bron):
    with pytest.raises(BronFout):
        await graaf.lees_bron({"bron_iri": f"{IW}:artikel:999"})
    with pytest.raises(BronFout):
        await graaf.lees_bron({"bron_iri": "urn:bwb:BWBR0000001:artikel:1"})
    with pytest.raises(BronFout):
        await graaf.lees_bron({"bwb_id": "x"})


async def test_een_keuze_van_regelingen_en_strikte_invoer(bron):
    g = await graaf.graaf(["BWBR0005537"])
    assert [r["bwb_id"] for r in g["regelingen"]] == ["BWBR0005537"]
    with pytest.raises(ValueError):
        await graaf.graaf(['BWBR1" } DROP'])


async def test_de_route_comprimeert(bron, monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("graaf-route")
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/v1/annotatie/graaf", headers={"X-User-Id": "graaf-route", "Accept-Encoding": "gzip"})
        fout = await client.get("/v1/annotatie/graaf", params={"bwb_id": "nee"}, headers={"X-User-Id": "graaf-route"})
    assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip"
    assert len(r.json()["knopen"]) >= 8
    assert fout.status_code == 422
    get_settings.cache_clear()


async def test_de_route_geeft_de_wettekst_zoals_hij_bewaard_is(bron, monkeypatch):
    """De wettekst gaat gecomprimeerd de deur uit zoals hij in het geheugen staat; een client zonder gzip krijgt hem
    uitgepakt, en de annotaties zijn een eigen, klein deel."""
    from httpx import ASGITransport, AsyncClient
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("graaf-delen")
    from app.main import app
    kop = {"X-User-Id": "graaf-delen"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        gz = await client.get("/v1/annotatie/graaf", params={"deel": "wettekst"}, headers={**kop, "Accept-Encoding": "gzip"})
        kaal = await client.get("/v1/annotatie/graaf", params={"deel": "wettekst"}, headers={**kop, "Accept-Encoding": "identity"})
        ann = await client.get("/v1/annotatie/graaf", params={"deel": "annotaties"}, headers=kop)
        fout = await client.get("/v1/annotatie/graaf", params={"deel": "alles-en-meer"}, headers=kop)
    assert gz.status_code == 200 and gz.headers["content-encoding"] == "gzip" and gz.json() == kaal.json()
    assert "content-encoding" not in kaal.headers
    assert ann.status_code == 200 and ann.json()["versie"] == gz.json()["versie"]
    assert fout.status_code == 422
    get_settings.cache_clear()


async def test_de_graaf_in_twee_delen_is_dezelfde_graaf(bron):
    """De werkplek haalt de wettekst één keer per versie en daarna alleen de annotaties: samen zijn ze precies `alles`."""
    alles, wettekst, annotaties = await graaf.graaf(), await graaf.graaf(deel="wettekst"), await graaf.graaf(deel="annotaties")
    assert wettekst["versie"] == annotaties["versie"] == alles["versie"]
    assert not any(k["id"].startswith(("element:", "klasse:")) for k in wettekst["knopen"]), "geen annotaties in de wettekst"
    assert all(not k["id"].startswith("urn:bwb:") for k in annotaties["knopen"]), "geen wettekst in de annotaties"

    def sleutel(r):
        return r["soort"], r["bron"], r["doel"]
    assert sorted(k["id"] for k in wettekst["knopen"] + annotaties["knopen"]) == sorted(k["id"] for k in alles["knopen"])
    assert sorted(map(sleutel, wettekst["relaties"] + annotaties["relaties"])) == sorted(map(sleutel, alles["relaties"]))
    assert annotaties["relaties_weggelaten"] == alles["relaties_weggelaten"]
    assert len(graaf._json(annotaties)) < len(graaf._json(wettekst))
    with pytest.raises(ValueError):
        await graaf.graaf(deel="iets")


async def test_de_wettekst_wordt_een_keer_gecomprimeerd_en_alleen_zo_bewaard(bron, monkeypatch):
    """Geen ~50.000 knopen als dicts per stand in het geheugen, en geen serialiseren of comprimeren per verzoek."""
    gecomprimeerd = []
    echt = graaf.gzip.compress
    monkeypatch.setattr(graaf.gzip, "compress", lambda *a, **k: gecomprimeerd.append(1) or echt(*a, **k))
    eerste, tweede = await graaf.wettekst_gz(), await graaf.wettekst_gz()
    assert eerste is tweede and len(gecomprimeerd) == 1
    [bewaard] = graaf._WETTEKST.values()
    assert set(bewaard) == {"ids", "nodes", "versie", "gz"}, "alleen de gecomprimeerde JSON en wat de annotaties nodig hebben"
    assert graaf.json.loads(graaf.gzip.decompress(eerste)) == await graaf.graaf(deel="wettekst")


async def test_gelijktijdig_op_een_koude_cache_wordt_de_wettekst_een_keer_omgezet(bron, monkeypatch):
    omgezet = []
    echt = graaf.bronknoop
    monkeypatch.setattr(graaf, "bronknoop", lambda *a, **k: omgezet.append(1) or echt(*a, **k))
    await asyncio.gather(graaf.wettekst_gz(), graaf.graaf_json(deel="annotaties"), graaf.verwarm())
    eén_keer = len(omgezet)
    graaf._WETTEKST.clear()
    await graaf.wettekst_gz()
    assert len(omgezet) - eén_keer == eén_keer > 0, "drie vragen tegelijk kostten zoveel als één omzetting"


async def test_gelijktijdige_verzoeken_bouwen_de_graaf_een_keer(bron, monkeypatch):
    """Na een import is de cache leeg; vijf verzoeken tegelijk mogen de graaf niet vijf keer bouwen (dat gaf een 504)."""
    gebouwd = []
    echt = graaf.graaf

    async def tel(bwbs=None, deel="alles"):
        gebouwd.append(1)
        await asyncio.sleep(0.01)          # laat de andere verzoeken binnenkomen terwijl er gebouwd wordt
        return await echt(bwbs, deel)
    monkeypatch.setattr(graaf, "graaf", tel)
    uit = await asyncio.gather(*(graaf.graaf_json() for _ in range(5)))
    assert len(gebouwd) == 1 and all(b is uit[0] for b in uit), "één bouw, dezelfde bytes voor iedereen"
    assert sorted(bron.bronbomen) == ["BWBR0004770", "BWBR0005537"]
    await graaf.graaf_json()
    assert len(gebouwd) == 2, "daarna weer vers: de markeringen veranderen per beoordeling"
    await asyncio.gather(graaf.graaf_json(["BWBR0005537"]), graaf.graaf_json())
    assert len(gebouwd) == 4, "een andere keuze is een eigen bouw"
    assert not graaf._LOPEND


async def test_een_fout_gaat_naar_iedereen_en_blijft_niet_hangen(bron, monkeypatch):
    async def stuk(bwbs=None, deel="alles"):
        await asyncio.sleep(0.01)
        raise ConnectionError("graaf weg")
    monkeypatch.setattr(graaf, "graaf", stuk)
    uit = await asyncio.gather(*(graaf.graaf_json() for _ in range(3)), return_exceptions=True)
    assert all(isinstance(u, ConnectionError) for u in uit) and not graaf._LOPEND
    with pytest.raises(ValueError):
        await graaf.graaf_json(["nee"])


async def test_de_bouw_gaat_door_als_het_eerste_verzoek_afhaakt(bron):
    eerste = asyncio.create_task(graaf.graaf_json())
    await asyncio.sleep(0)
    tweede = asyncio.create_task(graaf.graaf_json())
    await asyncio.sleep(0)
    eerste.cancel()
    assert b'"regelingen"' in await tweede


async def test_na_een_commit_haakt_een_verzoek_niet_aan_bij_een_oudere_bouw(bron, monkeypatch):
    """Wie net een markering opsloeg en de graaf herlaadt, krijgt een eigen bouw: geen momentopname van vóór zijn besluit."""
    gebouwd = []
    echt = graaf.graaf

    async def tel(bwbs=None, deel="alles"):
        gebouwd.append(1)
        await asyncio.sleep(0.01)
        return await echt(bwbs, deel)
    monkeypatch.setattr(graaf, "graaf", tel)
    eerste = asyncio.create_task(graaf.graaf_json())
    await asyncio.sleep(0)
    monkeypatch.setattr(db, "_COMMITS", db.commits() + 1)
    await asyncio.gather(eerste, graaf.graaf_json())
    assert len(gebouwd) == 2


async def test_een_keuze_verdringt_de_wettekst_van_de_hele_graaf_niet(bron, monkeypatch):
    omgezet = []
    echt = graaf.bronknoop
    monkeypatch.setattr(graaf, "bronknoop", lambda *a, **k: omgezet.append(1) or echt(*a, **k))
    await graaf.graaf()
    na_alles = len(omgezet)
    await graaf.graaf(["BWBR0005537"])
    tussen = len(omgezet)
    await graaf.graaf()
    assert len(omgezet) == tussen > na_alles, "de hele graaf staat er nog: niet opnieuw omgezet"


async def test_een_mislukte_bouw_zonder_wachtenden_wordt_gelogd(bron, monkeypatch, caplog):
    async def stuk(bwbs=None, deel="alles"):
        await asyncio.sleep(0.01)
        raise ConnectionError("graaf weg")
    monkeypatch.setattr(graaf, "graaf", stuk)
    vrager = asyncio.create_task(graaf.graaf_json())
    await asyncio.sleep(0)
    vrager.cancel()
    with caplog.at_level("WARNING", logger="app.graaf"):
        await asyncio.sleep(0.05)
    assert "graaf_bouw_mislukt" in caplog.text and not graaf._LOPEND


# --- de plek van een bepaling (spoor H) ------------------------------------------------------------

async def test_plaatsen_geeft_het_pad_onder_de_regeling(bron):
    uit = await graaf.plaatsen([L1, A10, A4_94A])
    lid = uit[0]
    assert lid["regeling"] == {"bwb_id": "BWBR0004770", "citeertitel": "Invorderingswet 1990"}
    # Het hoofdstuk krijgt zijn nummer erbij, zoals in de graaf; de regeling zelf staat er niet in.
    assert [(p["type"], p["label"]) for p in lid["pad"]] == [("Hoofdstuk", "Hoofdstuk II"), ("Artikel", "Artikel 9"), ("Lid", "Lid 1")]
    assert lid["volgorde"] < uit[1]["volgorde"]
    assert uit[2]["regeling"]["bwb_id"] == "BWBR0005537" and uit[2]["pad"][-1]["label"] == "Artikel 4:94a"


async def test_plaatsen_onbekende_bepaling_en_cache(bron):
    onbekend = "urn:bwb:BWBR0004770:artikel:999"
    uit = await graaf.plaatsen([onbekend, L1, L1])
    assert uit[0]["pad"] == [] and uit[0]["volgorde"] is None
    assert len(uit) == 2, "een dubbele IRI komt één keer terug"
    await graaf.plaatsen([A9])
    assert bron.bronbomen.count("BWBR0004770") == 1, "de structuur komt per toestand één keer uit de graaf"
    # De graaf deelt die structuur: geen tweede bronboom voor dezelfde toestand.
    await graaf.graaf(["BWBR0004770"])
    assert bron.bronbomen.count("BWBR0004770") == 1


async def test_plaatsen_weigert_wat_geen_bron_iri_is(bron):
    with pytest.raises(ValueError):
        await graaf.plaatsen(["https://example.org/x"])
    with pytest.raises(ValueError):
        await graaf.plaatsen([L1] * (graaf.MAX_PLAATSEN + 1))


async def test_de_route_plaatsen(bron, monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app.config import get_settings
    from conftest import maak_testgebruikers
    monkeypatch.setenv("WETSANALYSE_AUTH_REQUIRED", "0")
    get_settings.cache_clear()
    await maak_testgebruikers("plaats-route")
    from app.main import app
    h = {"X-User-Id": "plaats-route"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/v1/annotatie/plaatsen", json={"bron_iris": [L1]}, headers=h)
        fout = await client.post("/v1/annotatie/plaatsen", json={"bron_iris": ["nee"]}, headers=h)
    assert r.status_code == 200 and r.json()["plaatsen"][0]["pad"][-1]["label"] == "Lid 1"
    assert fout.status_code == 422
    get_settings.cache_clear()


async def test_relaties_tussen_markeringen_in_de_complete_graaf(bron, monkeypatch):
    """ADR-011: één lezing van alle relaties; een eindpunt dat niet in de graaf staat valt weg en telt, een partij
    van een laag buiten de regelingen in beeld komt er niet in, een afgewezen relatie ook niet."""
    from app import annotatie_v2_relaties

    async def elementen(nodes):
        return [{"id": e, "klasse": k, "tekst": e, "lifecycle": "voorgesteld", "eigenaar_iri": L1,
                 "ankers": [{"bron_iri": L1}], "trace": {}} for e, k in (("e1", "Rechtssubject"), ("e2", "Rechtsbetrekking"))]

    def eindpunt(x):
        return {"soort": "impliciet" if x.startswith("I") else "element", "id": x}

    def relatie(van, naar, type_="plichthebbende", lifecycle="voorgesteld"):
        return {"id": f"R{van}{naar}", "type": type_, "leesvorm": f"is {type_} van", "lifecycle": lifecycle,
                "veranderd": False, "volgorde": None, "van": eindpunt(van), "naar": eindpunt(naar)}

    async def alle():
        return ([relatie("e1", "e2"), relatie("I1", "e2", "rechthebbende", "human_approved"),
                 relatie("e1", "elders"), relatie("I2", "e2"), relatie("e2", "e1", "voorwerp", "rejected")],
                [{"id": "I1", "klasse": "Rechtssubject", "label": "de schuldenaar", "toelichting": "t", "bron_iri": L1},
                 {"id": "I2", "klasse": "Rechtssubject", "label": "elders", "toelichting": "t",
                  "bron_iri": "urn:bwb:BWBR0000001:artikel:1"}])

    monkeypatch.setattr(store, "graaf_elementen", elementen)
    monkeypatch.setattr(annotatie_v2_relaties, "alle_relaties", alle)
    g = await graaf.graaf()
    ids = {k["id"]: k for k in g["knopen"]}
    assert ids["impliciet:I1"]["soort"] == "impliciet" and "impliciet:I2" not in ids
    lijnen = {(r["bron"], r["doel"]): r for r in g["relaties"] if r["soort"] == "jas_relatie"}
    assert set(lijnen) == {("element:e1", "element:e2"), ("impliciet:I1", "element:e2")}
    assert lijnen[("impliciet:I1", "element:e2")]["lifecycle"] == "human_approved"
    assert lijnen[("element:e1", "element:e2")]["groep"] == "relaties"
    assert g["relaties_weggelaten"] == 2          # naar "elders", en van een partij buiten beeld


async def test_lees_rijen_haalt_de_bronrijen_per_stand_een_keer_op(bron):
    """`/samenhang/meer` leest de bronrijen na elke annotatiewijziging opnieuw: uit de cache van de stand."""
    assert await graaf.lees_rijen("BWBR0004770") == ["BWBR0004770"]
    assert await graaf.lees_rijen("BWBR0004770") == ["BWBR0004770"]
    assert bron.bronbomen == ["BWBR0004770"]
    bron.toestand["BWBR0004770"] = "http://wetten.overheid.nl/id/BWBR0004770/2026-12-01/0"
    graaf._TOESTAND.clear()   # zoals na TOESTAND_TTL_S
    await graaf.lees_rijen("BWBR0004770")
    assert bron.bronbomen == ["BWBR0004770", "BWBR0004770"], "een nieuwe stand haalt opnieuw op"
    with pytest.raises(BronFout):
        await graaf.lees_rijen("geen-bwb")


async def test_verwarmen_zet_de_wettekst_klaar_zodat_een_verzoek_niets_meer_ophaalt(bron, monkeypatch):
    """Een koude cache kost op acceptatie tientallen seconden, en de werkplek wacht hoogstens 30 s: `verwarm` doet dat
    werk vóór het eerste verzoek. Daarna haalt `/graaf` niets op en zet hij de wettekst niet opnieuw om."""
    assert await graaf.verwarm() == 2
    assert sorted(bron.bronbomen) == ["BWBR0004770", "BWBR0005537"]
    omgezet = []
    echt = graaf.bronknoop
    monkeypatch.setattr(graaf, "bronknoop", lambda *a, **k: omgezet.append(1) or echt(*a, **k))
    g = await graaf.graaf()
    assert sorted(bron.bronbomen) == ["BWBR0004770", "BWBR0005537"] and not omgezet, "alles kwam uit de cache"
    assert "element:e1" in {k["id"] for k in g["knopen"]}, "de markeringen komen nog steeds vers"
    assert await graaf.verwarm() == 0, "warm: niets opnieuw"
    bron.toestand["BWBR0005537"] = "http://wetten.overheid.nl/id/BWBR0005537/2027-01-01/0"
    assert await graaf.verwarm() == 1, "na een import alleen wat veranderde"


async def test_de_verwarmlus_overleeft_een_haperende_graaf(bron, monkeypatch, caplog):
    rondes = []

    async def kapot():
        rondes.append(1)
        if len(rondes) == 1:
            raise ConnectionError("graaf weg")
        return 2
    monkeypatch.setattr(graaf, "verwarm", kapot)
    taak = asyncio.create_task(graaf.lus(0.01))
    while len(rondes) < 3:
        await asyncio.sleep(0.01)
    taak.cancel()
    await asyncio.gather(taak, return_exceptions=True)
    berichten = [r.getMessage() for r in caplog.records]
    assert "graaf_verwarmen_mislukt" in berichten and "graaf_verwarmd" in berichten


async def test_de_verwarmlus_spreidt_haar_rondes(bron, monkeypatch):
    """Drie replica's met hetzelfde interval mogen niet in de pas lopen: elke ronde wijkt hoogstens `SPREIDING` af."""
    gewacht = []
    echt = asyncio.sleep

    async def slaap(s):
        gewacht.append(s)
        if len(gewacht) >= 20:
            raise asyncio.CancelledError
        await echt(0)

    async def stil():
        return 0
    monkeypatch.setattr(graaf, "verwarm", stil)
    monkeypatch.setattr(graaf.asyncio, "sleep", slaap)
    with pytest.raises(asyncio.CancelledError):
        await graaf.lus(100)
    assert all(90 <= s <= 110 for s in gewacht) and len(set(gewacht)) > 1


async def test_de_snapshot_wordt_buiten_de_event_loop_gebouwd(bron, monkeypatch):
    """Een koude graaf bouwt 63 snapshots; op de event loop wachtte elk ander scherm van de api mee."""
    import threading
    draden = []
    echt = bron.snapshot

    def snapshot(rijen, bwb, doel):
        draden.append(threading.current_thread() is threading.main_thread())
        return echt(rijen, bwb, doel)
    monkeypatch.setattr(graaf, "snapshot_uit", snapshot)
    await graaf.graaf()
    assert draden and not any(draden)


async def test_de_bouw_logt_duur_en_of_hij_koud_was(bron, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="app.graaf")
    await graaf.graaf_json()
    await graaf.graaf_json()
    [koud, warm] = [r for r in caplog.records if r.getMessage() == "graaf_gebouwd"]
    assert koud.opgehaald == 2 and warm.opgehaald == 0 and warm.bytes > 0 and warm.duur_ms >= 0


def test_het_graafelement_draagt_van_het_spoor_alleen_beslissing_en_twijfel():
    vol = {"id": "e1", "klasse": "Rechtsfeit", "geproduceerd_door": {"model": "x", "instellingen": {"meting": {}}},
           "trace": {"beslissing": {"door": "model", "status": "AUTO"}, "twijfel": [{"reden": "DETECTOR_CONFLICT"}],
                     "kandidaat": {"spanopties": list(range(100))}}}
    assert store.graaf_element(vol) == {"id": "e1", "klasse": "Rechtsfeit", "trace": {
        "beslissing": {"door": "model"}, "twijfel": [{"reden": "DETECTOR_CONFLICT"}]}}
    assert store.graaf_element({"id": "e2", "trace": None})["trace"] == {"beslissing": {"door": None}, "twijfel": None}


async def test_graaf_elementen_leest_de_markeringen_met_wie_besliste(monkeypatch):
    """Over de echte tabel (SQLite): de markeringsknoop houdt `beslist_door` en `twijfel`, het spoor zelf gaat niet mee."""
    from gedeelde_bron import ONE, element, request, snapshot
    from app.samenhang import markeringen
    snap = snapshot(ONE)
    await store.batch(request(snap, [element(snap, trace={"beslissing": {"door": "model"}, "twijfel": [{"reden": "R"}],
                                                          "kandidaat": {"x": 1}})]), snap, "a")
    nodes = store.nodes_van(snap)
    [el] = await store.graaf_elementen(nodes)
    assert set(el["trace"]) == {"beslissing", "twijfel"} and "geproduceerd_door" not in el
    [knoop] = [k for k in markeringen([el], set(nodes))[0] if k.soort == "markering"]
    assert knoop.beslist_door == "model" and knoop.twijfel


async def test_de_wettekst_wordt_buiten_de_event_loop_gelezen(bron, monkeypatch):
    """Review dec 2026, AW6: bij `deel=alles` en `deel=wettekst` parst de api ±35 MB JSON; niet op de event loop."""
    import json
    import threading
    draden = []
    echt = json.loads

    def loads(tekst, *a, **k):
        draden.append(threading.current_thread() is threading.main_thread())
        return echt(tekst, *a, **k)
    await graaf.graaf()          # warm: de wettekst is omgezet en bewaard
    monkeypatch.setattr(graaf.json, "loads", loads)
    for deel in ("alles", "wettekst"):
        await graaf.graaf(deel=deel)
    assert draden and not any(draden)
