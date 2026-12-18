"""De bevindingen van de meting na #2386 (`docs/architectuur/metingen/regels-poort-lex-2026-12-18/`), elk met een test
die eerst rood was:

1. *Zoek de interpretatie* vanuit een regel start de leesronde, langs dezelfde route als `regel_interpretatie`.
2. Het plafond van de leesronde is hard (ook op de Postgres-store, waar `run.events` leeg blijft), de kaart noemt één
   getal, een stuk dat de subagent zelf buiten de opdracht zet (een veld van het rapport) wordt geen voorstel, de duiding
   hoort bij haar eigen stuk, en `door.model` is ingevuld.
3. Bij het woord *na* staat de duur links en het tijdstip rechts.
4. Bij `alles` zegt Lex waarom de toelichting er niet bij is.
5. De zinsteller, een afgekapt aandachtspunt en de meting van de kaartruns.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from test_regel_kaart import TaakApi, _ctx, _inv, _regel

from agent import leesronde
from agent import regel_beurt as rb
from agent import regel_kaartacties as rka
from agent import subagent as sub
from agent.models import SubagentOpdracht, Verbruiksmeter

# --- 1. de leesronde vanuit een regel ---------------------------------------------------------------------------------

def test_zoek_de_interpretatie_bij_een_regel_gaat_langs_de_route_van_regel_interpretatie():
    from agent.nodes import supervisie

    events: list[dict] = []
    state = {"actie": "interpretatie_zoeken", "werkgebied_id": "w1", "question": "Zoek de interpretatie",
             "onderwerp": {"soort": "regel", "id": "r1", "werkgebied_id": "w1"}}
    upd = supervisie._leesronde(events.append, state)
    assert not upd["afwijzen"]
    assert upd["agent_taak"]["agent"] == "regels" and upd["agent_taak"]["taak"] == "uitwerken"
    assert upd["agent_taak"]["parameters"]["actie"] == "interpretatie"
    assert upd["agent_taak"]["parameters"]["regel_id"] == "r1"
    # Dezelfde parameters als de klik `regel_interpretatie`: één ingang.
    klik = supervisie._agent(events.append, {**state, "actie": "regel_interpretatie"}, "regels", "uitwerken", "",
                             actie="regel_interpretatie")
    assert klik["agent_taak"] == upd["agent_taak"]


def test_de_leesrondenode_kent_geen_eigen_pad_voor_een_regel():
    """Eén ingang: de node maakt geen plan bij een regel; dat doet `regel_beurt.interpretatie`."""
    import inspect

    from agent.nodes import delegatie_plan

    assert "plan_regel" not in inspect.getsource(delegatie_plan.leesronde_plan_node)


# --- 2. het plafond ---------------------------------------------------------------------------------------------------

def test_het_verbruik_van_een_kind_komt_uit_de_run_ook_zonder_events():
    """Op Azure (PostgresStore) blijven de events van een run in de database: `run.events` is leeg. Het plafond telde
    daar 0, en de tweede subagent startte altijd (meting 18 dec 2026: ~551k tegen een plafond van 150k)."""
    assert sub.verbruik_van(SimpleNamespace(events=[], verbruik=160_000)) == 160_000


def test_de_meting_zet_het_verbruik_op_de_run():
    from agent.beurtmeting import gemeten

    meter = Verbruiksmeter()
    meter.invoer, meter.uitvoer, meter.cache_lees = 1000, 200, 5000
    run = SimpleNamespace(run_id="k", stop_gevraagd=False, ouder_run_id="o")

    async def stroom():
        yield {"type": "done"}

    async def lees():
        return [e async for e in gemeten(stroom(), meter=meter, run=run, gesprek_id="g", model="m")]

    asyncio.run(lees())
    assert run.verbruik == 6200


def test_een_kind_krijgt_als_grens_wat_er_van_het_plafond_over_is():
    from agent.nodes.antwoord import max_tokens

    state = {"opdracht": {"doel": "x"}, "specialist": "rechtspraak_lezen", "budget": 150_000}
    assert max_tokens(state) == 150_000
    assert max_tokens({**state, "budget": None}) == 300_000


def _kinderen(verbruik: int):
    runs: list = []

    async def start(verzoek, wie, ouder):
        run = SimpleNamespace(run_id=f"k{len(runs)}", uitkomst="klaar", status="klaar", events=[], verbruik=0,
                              resultaat={"rapport": {"status": "klaar"}, "answer": "R."}, verzoek=verzoek)

        async def loop():
            run.verbruik = verbruik
        run.taak = asyncio.create_task(loop())
        runs.append(run)
        return run

    async def stop(run):
        pass

    return sub.Kinderen(start=start, stop=stop), runs


class _DelegatieApi:
    def __init__(self, plafond: int):
        o = SubagentOpdracht(doel="Lees.").model_dump()
        self.delegatie = {"id": "d1", "soort": "subagent", "status": "wacht", "werkgebied_id": "w1", "uitkomst": {},
                          "plan": {"taken": [{"titel": "a", "profiel": "wetsgeschiedenis_lezen", "opdracht": o},
                                             {"titel": "b", "profiel": "rechtspraak_lezen", "opdracht": o}],
                                   "plafond": plafond, "parallel": 1, "leesronde": {"soort": "regel"}}}

    async def haal_delegatie(self, did):
        return self.delegatie

    async def wijzig_delegatie(self, did, wijziging):
        self.delegatie = {**self.delegatie, **wijziging}
        return self.delegatie

    async def maak_gesprek(self, invoer):
        return {"id": "g"}

    async def aclose(self):
        pass


def _voer_uit(api, kinderen):
    return asyncio.run(sub.voer_plan_uit({"user_id": "u", "gesprek_id": "g", "run_id": "o"}, "d1", lambda _e: None,
                                         settings=None, kinderen=kinderen, gestopt=lambda: False, api=api,
                                         cache_wacht_s=0.1))


def test_bij_het_plafond_start_de_tweede_niet_en_de_eerste_krijgt_het_plafond_als_grens():
    kinderen, runs = _kinderen(verbruik=150_000)
    paren, _ = _voer_uit(_DelegatieApi(150_000), kinderen)
    assert len(runs) == 1 and paren[1][0].uitkomst == "niet_gestart"
    assert runs[0].verzoek.budget == 150_000


def test_onder_het_plafond_krijgt_de_tweede_alleen_de_rest():
    kinderen, runs = _kinderen(verbruik=100_000)
    _voer_uit(_DelegatieApi(150_000), kinderen)
    assert [r.verzoek.budget for r in runs] == [150_000, 50_000]


def test_de_kaart_noemt_een_getal():
    plan = leesronde.plan_regel(_regel(), "w1")
    regels = leesronde.toelichting(plan, {t.profiel: 300_000 for t in plan.taken})
    kaart = sub.startkaart("d1", [{"titel": "a", "profiel": "x"}, {"titel": "b", "profiel": "y"}], plan.plafond, 1,
                           regels, eigen_plafond=True)
    assert "150.000" in kaart["toelichting"] and "600.000" not in kaart["toelichting"]
    assert kaart["toelichting"].count("tokens") == 1


def _kind(blokken, bevindingen: str, niet_relevant: list[str] | None = None, model: str = "") -> dict:
    return {"rapport": {"status": "klaar", "bevindingen": bevindingen, "niet_relevant": niet_relevant or []},
            "antwoord": {"blokken": blokken}, "source_trace": [], "modellen": [model] if model else []}


def _extern(ident: str) -> dict:
    return {"soort": "extern", "id": ident, "label": ident,
            "passages": [{"nr": 1, "tekst": "De termijn vangt aan na de dagtekening van het aanslagbiljet."}]}


@pytest.fixture
def alles_gelezen(monkeypatch):
    monkeypatch.setattr("agent.gelezen.gelezen_en_gevonden",
                        lambda trace: ([(i, {}) for i in ("kst-31124-3", "kst-33003-3", "ECLI:NL:HR:2003:AN7840")], []))


def test_een_stuk_dat_de_subagent_buiten_de_opdracht_zet_wordt_geen_voorstel(alles_gelezen):
    kind = _kind([_extern("kst-31124-3"), _extern("ECLI:NL:HR:2003:AN7840")],
                 "kst-31124-3: legt uit waarom de termijn na de dagtekening aanvangt.\n"
                 "ECLI:NL:HR:2003:AN7840: civielrechtelijk; artikel 9 doet er niet toe.",
                 niet_relevant=["ECLI:NL:HR:2003:AN7840"])
    bronnen, niet = leesronde.vondsten(kind, [])
    assert [b["id"] for b in bronnen] == ["kst-31124-3"]
    assert any("ECLI:NL:HR:2003:AN7840" in n for n in niet)


def test_de_code_leest_het_veld_niet_de_tekst(alles_gelezen):
    """Zonder het veld beslist de tekst niets: "speelt geen rol" in de bevindingen houdt een voorstel niet tegen."""
    kind = _kind([_extern("kst-31124-3")], "kst-31124-3: speelt geen rol bij de termijn.")
    assert [b["id"] for b in leesronde.vondsten(kind, [])[0]] == ["kst-31124-3"]


def test_het_rapport_draagt_het_veld_niet_relevant():
    from agent.sjablonen import rapport

    props = rapport.SCHEMA["input_schema"]["properties"]
    assert props["niet_relevant"]["type"] == "array" and "niet_relevant" in rapport.SCHEMA["input_schema"]["required"]


def test_het_veld_reist_mee_naar_de_ouder():
    from agent.nodes.sjabloon import rapport_voor_ouder

    invoer = {"status": "klaar", "gedaan": "x", "bevindingen": "y", "onderbouwing": [], "open": [], "vragen": [],
              "niet_relevant": [" ECLI:NL:HR:2003:AN7840 ", ""]}
    assert rapport_voor_ouder(invoer)["niet_relevant"] == ["ECLI:NL:HR:2003:AN7840"]


#: De bevindingen van de leesronde uit de meting (kaartrun e548b067): één regel, en na een punt begint het volgende id
#: met een kleine letter. De duiding van kst-33003-3 begon met de laatste zin over kst-31124-3.
BEVINDINGEN = (
    "kst-31124-3 (MvT dossier 31124): legt uit waarom de termijn aanvangt \"na de dagtekening van het aanslagbiljet\". "
    "Hetzelfde stuk legt uit dat de overgang van twee maanden naar zes weken doorwerkt naar art. 9 lid 5. "
    "kst-33003-3 (MvT dossier 33003): beschrijft de regel van art. 9 lid 1 als achtergrond bij de belastingrente. "
    "kst-25051-3 (MvT dossier 25051): de oorspronkelijke termijn van twee maanden.")


@pytest.mark.parametrize("ident,begin,niet", [
    ("kst-33003-3", "(MvT dossier 33003): beschrijft", "Hetzelfde stuk"),
    ("kst-25051-3", "(MvT dossier 25051): de oorspronkelijke", "belastingrente"),
    ("kst-31124-3", "(MvT dossier 31124): legt uit", "kst-33003-3"),
])
def test_de_duiding_hoort_bij_haar_eigen_stuk(ident, begin, niet):
    ids = ["kst-31124-3", "kst-33003-3", "kst-25051-3"]
    _lezing, duiding = leesronde.toewijzing(BEVINDINGEN, ident, ids, [])
    assert duiding.startswith(begin) and niet not in duiding


def test_een_id_dat_eerst_in_de_regel_van_een_ander_stuk_staat_krijgt_zijn_eigen_regel():
    bev = ("kst-1-2: noemt ook kst-3-4 als achtergrond.\n"
           "kst-3-4: legt de termijn uit.")
    assert leesronde.toewijzing(bev, "kst-3-4", ["kst-1-2", "kst-3-4"], [])[1] == "legt de termijn uit."


def test_het_voorstel_noemt_het_model_van_de_subagent(alles_gelezen):
    api = TaakApi()
    kind = _kind([_extern("kst-31124-3")], "kst-31124-3: legt de aanvang uit.", model="claude-sonnet-4-6")
    asyncio.run(leesronde.leg_vast(api, {"soort": "regel", "werkgebied_id": "w1", "regel_id": "r1", "naam": "x"},
                                   [kind]))
    assert api.uitkomsten[0]["model"] == "claude-sonnet-4-6"


# --- 3. de volgorde bij *na* ------------------------------------------------------------------------------------------

def _na_inv() -> rka.RegelInvoer:
    inv = _inv()
    inv.woorden.append({"code": "na", "label": "na", "soorten_in": ["datum", "duur"], "soort_uit": "datum"})
    inv.begrippen.append({"begrip_id": "b4", "naam": "invorderingstermijn", "klasse": "Parameter",
                          "waardebereik": {"soort": "duur"}})
    return inv


@pytest.mark.parametrize("links,rechts", [
    ({"term": "b2", "waarde": ""}, {"term": "waarde", "waarde": "6 weken"}),
    ({"term": "b2", "waarde": ""}, {"term": "b4", "waarde": ""}),
])
def test_bij_na_staat_de_duur_links_en_het_tijdstip_rechts(links, rechts):
    g = rka.bouw_geval({"label": "", "uitkomst": [links, {"term": "na", "waarde": ""}, rechts], "delen": []},
                       _na_inv())
    assert g["uitkomst"][1] == {"soort": "woord", "woord": "na"}
    assert g["uitkomst"][2] == {"soort": "begrip", "begrip_id": "b2"}
    # De goede volgorde blijft staan.
    g2 = rka.bouw_geval({"label": "", "uitkomst": [rechts, {"term": "na", "waarde": ""}, links], "delen": []},
                        _na_inv())
    assert g2["uitkomst"] == g["uitkomst"]


def test_bij_na_met_een_onbekende_soort_blijft_de_volgorde():
    termen = [{"term": "b3", "waarde": ""}, {"term": "na", "waarde": ""}, {"term": "waarde", "waarde": "zes weken"}]
    g = rka.bouw_geval({"label": "", "uitkomst": termen, "delen": []}, _na_inv())
    assert g["uitkomst"][0] == {"soort": "begrip", "begrip_id": "b3"}


def test_de_prompt_noemt_eerst_de_duur():
    assert "de duur, het woord na, en het tijdstip" in rka.SYSTEEM_REGEL


# --- 4. de toelichting bij `alles` ------------------------------------------------------------------------------------

def test_bij_alles_zegt_lex_waarom_de_toelichting_er_niet_bij_is():
    stap = rb.Uitkomst(taak="regel", tekst="Gevallen.", meting={"voorstellen": 1})
    zinnen = rb._slotzinnen([stap, stap, stap], "v1", False)
    assert any("toelichting" in z.casefold() and "apart" in z for z in zinnen)


# --- 5. klein ---------------------------------------------------------------------------------------------------------

#: De uitleg van de meting (voorstel 0530ec93): vijf zinnen, en de toets meldde "meer dan vijf".
UITLEG = ("Deze regel bepaalt wanneer een belastingaanslag invorderbaar is. Invorderbaar betekent dat de Belastingdienst "
          "het geld mag innen. Een aanslag is invorderbaar zes weken na de dagtekening van het aanslagbiljet. De "
          "dagtekening is de datum die op het aanslagbiljet staat. Staat op het biljet bijvoorbeeld 1 januari, dan mag "
          "de Belastingdienst het geld innen vanaf 12 februari.")


class _KnipBijKomma:
    """Een parser die een zin bij ", dan" in tweeën knipt, zoals spaCy bij een zin die met het werkwoord begint
    ("Staat op het biljet …, dan mag …"): de analyse heeft dan zes zinnen voor vijf."""
    def analyseer(self, tekst):
        from dataclasses import replace

        from agent.jas_pipeline.taal.model import Zin
        from agent.jas_pipeline.taal.provider import NullProvider

        a = NullProvider().analyseer(tekst)
        zinnen, begin = [], 0
        for eind in [i + 1 for i, c in enumerate(tekst) if c in ".,"] + [len(tekst)]:
            if tekst[begin:eind].strip() and (tekst[eind - 1] == "." or tekst[eind:eind + 4] == " dan"):
                zinnen.append(Zin(i=len(zinnen), start=begin, eind=eind, tokens=(0, 0)))
                begin = eind
        return replace(a, zinnen=tuple(zinnen))


def test_vijf_zinnen_zijn_niet_meer_dan_vijf():
    from agent.begrippen_pipeline import begrip_b1

    assert len(_KnipBijKomma().analyseer(UITLEG).zinnen) == 6, "de parser knipt de laatste zin"
    assert begrip_b1.aantal_zinnen(UITLEG) == 5
    assert "B1_TE_LANG" not in begrip_b1.toets(UITLEG, provider=_KnipBijKomma())
    assert "B1_TE_LANG" in begrip_b1.toets(UITLEG + " Een zesde zin volgt hier.", provider=_KnipBijKomma())
    # Een afkorting of een nummer is geen zinseinde.
    assert begrip_b1.aantal_zinnen("Zie art. 9 lid 1. Daar staat het, bijv. een termijn van 6 wkn. na 1 jan.") == 2


def test_een_aandachtspunt_wordt_niet_midden_in_een_woord_afgekapt():
    twijfel = ("Artikel 9 lid 5 wordt genoemd ('vindt het eerste lid toepassing') maar het is onduidelijk of dit een "
               "afzonderlijk geval met andere voorwaarden in déze regel vereist, of dat het een verwijzingsregel is die "
               "buiten de scope van deze afleidingsregel valt; bij twijfel is gekozen voor één geval zonder voorwaarden.")
    assert len(twijfel) > 300
    assert rka._punten({"twijfel": [twijfel]}, []) == [twijfel]


def test_de_meting_van_een_regelbeurt_telt_de_kaartruns_mee(monkeypatch):
    """De kaartruns boeken zelf (`regelkaart-<run>`); de meting van de beurt telt ze wel, apart onder `elders`."""
    from agent.beurtmeting import gemeten

    meter = Verbruiksmeter()
    meter.tel_elders({"invoer": 1200, "uitvoer": 300, "cache_lees": 0, "cache_schrijf": 0, "calls": 1})
    run = SimpleNamespace(run_id="o", stop_gevraagd=False, ouder_run_id="")

    async def stroom():
        yield {"type": "done"}

    async def lees():
        return [e async for e in gemeten(stroom(), meter=meter, run=run, gesprek_id="g", model="m")]

    [meting] = [e for e in asyncio.run(lees()) if e["type"] == "meting"]
    assert (meting["invoer"], meting["uitvoer"]) == (1200, 300)
    assert meting["elders"]["invoer"] == 1200
    assert meter.als_dict()["invoer"] == 0, "de boeking van de beurt telt de kaartruns niet dubbel"


def test_een_regelbeurt_geeft_het_verbruik_van_de_kaartrun_aan_de_meter_van_de_beurt(monkeypatch):
    from test_regel_kaart import Antwoorden

    api = TaakApi()
    meter = Verbruiksmeter()
    ctx = _ctx(api, Antwoorden())
    ctx.llm = SimpleNamespace(meter=meter)
    asyncio.run(rb.actie_kern(ctx, "w1", api.regel, "regel"))
    assert meter.elders["calls"] >= 1
