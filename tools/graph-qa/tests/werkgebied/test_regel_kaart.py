"""Lex werkt een regel uit (ADR-021 bijlage B): de acties per blok, de stroom van één kaartrun, de taak `uitwerken` en
de leesronde bij een regel, met een nep-api en een nepmodel.

Code beslist, het model formuleert: bij `regel` kiest het model termen uit de enum, en code bouwt de gevallen; alles
buiten de lijst is ongeldig. Elk faalpad is zichtbaar (`…/mislukt`, een `error`-event)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from agent import leesronde
from agent import regel_beurt as rb
from agent import regel_kaart as rk
from agent import regel_kaartacties as rka
from agent.agents import Context, regels, register
from agent.models import Verbruiksmeter
from agent.wetsanalyse_api import WetsanalyseApiFout
from fakes import make_settings, response, tool_block

# --- de invoer ------------------------------------------------------------------------------------------------------

PASSAGE = {"koppeling_id": "k1", "element_id": "e1", "klasse": "Afleidingsregel", "beoordeling": "akkoord",
           "tekst": "De termijn bedraagt veertien dagen na de dagtekening van de aanmaning.",
           "vindplaats": "Artikel 9, lid 3 – IW", "bron": {"bron_iri": "urn:bwb:BWBR0004770:artikel:9:lid:3"}}
GEVAL = {"label": "", "uitkomst": [{"soort": "begrip", "begrip_id": "b2"}, {"soort": "woord", "woord": "plus"},
                                   {"soort": "waarde", "waarde": "14 dagen"}]}


def _regel(**inhoud) -> dict:
    i = {"soort": "rekenregel", "regelbegrip_id": "b9", "uitvoer_begrip_id": "b1", "gevallen": [GEVAL],
         "voorbeelden": [], "uitleg": "", "toelichting": "", **inhoud}
    return {"id": "r1", "naam": "bepalen betalingstermijn", "uitvoer": "betalingstermijn", "status": "te_doen",
            "inhoud": i, "regeltekst": {"tekst": "De betalingstermijn moet berekend worden als …"},
            "begrippen": {"b1": {"naam": "betalingstermijn"}, "b2": {"naam": "dagtekening"}},
            "passages": [PASSAGE, {**PASSAGE, "koppeling_id": "k2", "beoordeling": "afgewezen", "tekst": "weg"}]}


TERMEN = {"begrippen": [{"begrip_id": "b1", "naam": "betalingstermijn", "klasse": "Variabele",
                         "waardebereik": {"soort": "datum"}},
                        {"begrip_id": "b2", "naam": "dagtekening", "klasse": "Variabele",
                         "waardebereik": {"soort": "datum"}},
                        {"begrip_id": "b3", "naam": "aanmaning verzonden", "klasse": "Rechtsfeit",
                         "waardebereik": {"soort": "waar_onwaar"}},
                        {"begrip_id": "b9", "naam": "bepalen betalingstermijn", "klasse": "Afleidingsregel"}],
          "woorden": [{"code": "plus", "label": "plus", "soorten_in": ["datum", "duur"], "soort_uit": "zelfde"},
                      {"code": "gelijk_aan", "label": "gelijk aan", "soorten_in": ["*"], "soort_uit": "waar_onwaar"}]}


def _data(actie="regel", regel=None, op_voorstel=None) -> dict:
    inv = {"regel": regel or _regel(), "termen": TERMEN, **({"op_voorstel": op_voorstel} if op_voorstel else {})}
    return {"id": "k1", "actie": actie, "invoer_id": "I1", "invoer": inv}


def _inv(**kw) -> rka.RegelInvoer:
    return rka.uit_data(_data(**kw))


# --- regel: de gevallen ---------------------------------------------------------------------------------------------

def test_de_enum_noemt_de_begrippen_en_woorden_maar_niet_de_uitvoer_of_het_regelbegrip():
    enum = rka.schema_regel(_inv())["input_schema"]["properties"]["gevallen"]["items"]["properties"]["uitkomst"][
        "items"]["properties"]["term"]["enum"]
    assert enum == ["b2", "b3", "plus", "gelijk_aan", "waarde"]


def test_code_bouwt_de_gevallen_uit_de_gekozen_termen():
    item = {"gevallen": [
        {"label": "na aanmaning", "verband": "alle",
         "uitkomst": [{"term": "b2", "waarde": ""}, {"term": "plus", "waarde": ""}, {"term": "waarde", "waarde": " 14  dagen"}],
         "delen": [{"verband": "alle", "voorwaarden": [{"niet": False, "termen": [
             {"term": "b3", "waarde": ""}, {"term": "gelijk_aan", "waarde": ""}, {"term": "waarde", "waarde": "ja"}]}]},
                   {"verband": "een_van", "voorwaarden": [
                       {"niet": True, "termen": [{"term": "b3", "waarde": ""}]},
                       {"niet": False, "termen": [{"term": "b2", "waarde": ""}]}]}]}],
        "motivatie": "Uit lid 3.", "twijfel": ["Werkdagen of kalenderdagen?"]}
    [v] = rka.valideer_regel(_inv(), item).voorstellen
    [g] = v["gevallen"]
    assert g["uitkomst"] == [{"soort": "begrip", "begrip_id": "b2"}, {"soort": "woord", "woord": "plus"},
                             {"soort": "waarde", "waarde": "14 dagen"}]
    losse, groep = g["voorwaarden"]["delen"]
    assert losse == {"niet": False, "termen": [{"soort": "begrip", "begrip_id": "b3"},
                                               {"soort": "woord", "woord": "gelijk_aan"},
                                               {"soort": "waarde", "waarde": "ja"}]}
    assert groep["verband"] == "een_van" and len(groep["voorwaarden"]) == 2
    assert (v["blok"], v["aandacht"]) == ("gevallen", "geel")
    assert v["aandachtspunten"] == [rka.TEKST["DOOR_LEX_GEVALLEN"], "Werkdagen of kalenderdagen?"]


@pytest.mark.parametrize("term", [{"term": "b1", "waarde": ""}, {"term": "zz", "waarde": ""},
                                  {"term": "waarde", "waarde": "  "}])
def test_een_term_buiten_de_lijst_of_een_lege_waarde_geeft_geen_voorstel(term):
    item = {"gevallen": [{"label": "", "verband": "alle", "uitkomst": [term], "delen": []}], "motivatie": "",
            "twijfel": []}
    u = rka.valideer_regel(_inv(), item)
    assert not u.voorstellen and u.melding.startswith("Het voorstel van Lex was ongeldig")


def test_een_ongeldig_geval_valt_weg_en_de_rest_blijft_een_voorstel():
    """Meting 18 dec 2026: één term `waarde` zonder tekst kostte de hele regel; nu valt alleen dat geval weg."""
    goed = {"label": "a", "verband": "alle", "delen": [], "uitkomst": [{"term": "b3", "waarde": ""}]}
    fout = {"label": "b", "verband": "alle", "delen": [], "uitkomst": [{"term": "waarde", "waarde": " "}]}
    [v] = rka.valideer_regel(_inv(), {"gevallen": [goed, fout], "motivatie": "", "twijfel": []}).voorstellen
    assert [g["label"] for g in v["gevallen"]] == ["a"]
    assert v["aandachtspunten"][1].startswith("Geval 2 van Lex viel weg:")


def test_een_voorwaarde_zonder_begrip_valt_weg():
    geval = {"label": "", "verband": "alle", "uitkomst": [{"term": "b2", "waarde": ""}],
             "delen": [{"verband": "alle", "voorwaarden": [{"niet": False, "termen": [{"term": "waarde", "waarde": "waar"}]}]}]}
    [v] = rka.valideer_regel(_inv(), {"gevallen": [geval], "motivatie": "", "twijfel": []}).voorstellen
    assert "voorwaarden" not in v["gevallen"][0]


def test_een_operator_krijgt_geen_waarde_in_een_voorbeeld():
    """Meting 18 dec 2026: de api weigerde drie voorbeelden met een waarde voor het operatorbegrip "termijn na"."""
    regel = _regel(gevallen=[{"label": "", "uitkomst": [{"soort": "begrip", "begrip_id": "op"},
                                                        {"soort": "begrip", "begrip_id": "b2"}]}])
    regel["begrippen"]["op"] = {"naam": "termijn na", "klasse": "Operator"}
    assert rka.invoerbegrippen(_inv(regel=regel)) == ["b2"]


def test_de_prompt_zegt_waarom_de_uitvoer_geen_term_is():
    prompt = rka.prompt_regel(_inv())
    assert "liggen vast en staan bewust niet in de lijst" in prompt and "uitvoer “betalingstermijn”" in prompt


def test_dezelfde_gevallen_een_lege_lijst_en_geen_antwoord_zijn_een_melding():
    zelfde = {"gevallen": [{"label": "", "verband": "alle", "delen": [], "uitkomst": [
        {"term": "b2", "waarde": ""}, {"term": "plus", "waarde": ""}, {"term": "waarde", "waarde": "14 dagen"}]}],
        "motivatie": "", "twijfel": []}
    assert rka.valideer_regel(_inv(), zelfde).melding == "Lex stelde dezelfde gevallen voor als er al staan."
    assert "geen geval" in rka.valideer_regel(_inv(), {"gevallen": [], "twijfel": []}).melding
    assert rka.valideer_regel(_inv(), None).melding == rka.TEKST["MODEL_ONBRUIKBAAR"]


def test_dubbele_labels_krijgen_een_nummer():
    geval = {"label": "a", "verband": "alle", "delen": [], "uitkomst": [{"term": "b3", "waarde": ""}]}
    [v] = rka.valideer_regel(_inv(), {"gevallen": [geval, geval], "motivatie": "", "twijfel": []}).voorstellen
    assert [g["label"] for g in v["gevallen"]] == ["a", "a (2)"]


def test_de_prompt_draagt_de_passages_zonder_de_afgewezen_en_de_gevallen_in_termen():
    p = rka.prompt_regel(_inv())
    assert "veertien dagen" in p and "weg" not in p.split("PASSAGES")[1]
    assert "‹dagtekening› plus “14 dagen”" in p
    assert "b2 – dagtekening (Variabele; datum)" in p and "b1 –" not in p


# --- uitleg, toelichting, voorbeelden -------------------------------------------------------------------------------

class GeenTaal:
    """Een taalprovider zonder spaCy: de B1-toets ziet geen lijdende vorm."""
    def analyseer(self, tekst):
        from agent.jas_pipeline.taal.provider import NullProvider
        return NullProvider().analyseer(tekst)


def test_een_uitleg_is_een_voorstel_met_de_b1_toets():
    u = rka.valideer_tekst(_inv(), "uitleg", {"tekst": " De termijn  loopt.", "motivatie": "kort"}, GeenTaal())
    [v] = u.voorstellen
    assert (v["blok"], v["tekst"]) == ("uitleg", "De termijn loopt.")
    assert v["aandachtspunten"][0] == rka.TEKST["DOOR_LEX_UITLEG"]


def test_een_toelichting_die_er_al_staat_is_een_melding():
    u = rka.valideer_tekst(_inv(regel=_regel(toelichting="Zo is het.")), "toelichting", {"tekst": "zo is  het.",
                                                                                         "motivatie": ""})
    assert not u.voorstellen and "dezelfde toelichting" in u.melding


def test_zonder_gevallen_met_een_term_geen_uitleg_en_geen_model():
    inv = _inv(regel=_regel(gevallen=[{"label": "", "uitkomst": []}]))
    for actie in ("uitleg", "toelichting", "voorbeelden"):
        assert rka.reken(actie, None, "m", inv).melding == rka.GEEN_GEVALLEN


def test_op_een_voorstel_rust_de_actie_op_de_voorgestelde_gevallen():
    voorgesteld = {"label": "", "uitkomst": [{"soort": "begrip", "begrip_id": "b3"}]}
    inv = _inv(regel=_regel(gevallen=[{"label": "", "uitkomst": []}]), op_voorstel={"id": "v1", "gevallen": [voorgesteld]})
    assert rka.invoerbegrippen(inv) == ["b3"]
    assert "voorgesteld, nog niet overgenomen" in rka.prompt_tekst(inv, "uitleg")


def test_voorbeelden_alleen_met_invoerbegrippen_zonder_dubbelen():
    inv = _inv(regel=_regel(voorbeelden=[{"waarden": [{"begrip_id": "b2", "waarde": "2026-01-01"}],
                                          "uitvoer": "2026-01-15"}]))
    item = {"motivatie": "m", "voorbeelden": [
        {"waarden": [{"begrip_id": "b2", "waarde": "2026-03-01"}], "uitvoer": "2026-03-15", "toelichting": "gewoon"},
        {"waarden": [{"begrip_id": "b2", "waarde": "2026-03-01"}], "uitvoer": "2026-03-15", "toelichting": "dubbel"},
        {"waarden": [{"begrip_id": "b2", "waarde": "2026-01-01"}], "uitvoer": "2026-01-15", "toelichting": "staat al"},
        {"waarden": [{"begrip_id": "b1", "waarde": "x"}], "uitvoer": "y", "toelichting": "uitvoer als invoer"},
        {"waarden": [{"begrip_id": "b2", "waarde": "onbekend"}], "uitvoer": "", "toelichting": "geen uitvoer"}]}
    u = rka.valideer_voorbeelden(inv, rka.invoerbegrippen(inv), item)
    [v] = u.voorstellen
    assert v["voorbeeld"] == {"waarden": [{"begrip_id": "b2", "waarde": "2026-03-01"}], "uitvoer": "2026-03-15",
                              "toelichting": "gewoon"}
    assert u.melding.startswith("4 voorbeelden van Lex viel weg")


def test_de_promptversie_hangt_aan_de_actie():
    versies = {a: rka.promptversie(a) for a in rka.MODEL_ACTIES}
    assert len(set(versies.values())) == 4


# --- de stroom van één kaartrun -------------------------------------------------------------------------------------

class NepApi:
    def __init__(self, data=None, *, weiger_uitkomst=None, haal_fout=None):
        self.data = data or _data()
        self.uitkomst: dict | None = None
        self.mislukt: list[str] = []
        self.geboekt: list[str] = []
        self.loopt = 0
        self.weiger_uitkomst, self.haal_fout = weiger_uitkomst, haal_fout

    async def haal_regelkaart_run(self, wg, r, run):
        if self.haal_fout:
            raise WetsanalyseApiFout("weg", self.haal_fout, "")
        return self.data

    async def meld_regelkaart_loopt(self, wg, r, run):
        self.loopt += 1
        return {}

    async def zet_regelkaart_uitkomst(self, wg, r, run, u):
        if self.weiger_uitkomst:
            raise WetsanalyseApiFout("nee", self.weiger_uitkomst, "ongeldig")
        self.uitkomst = u
        # Zoals de api: alle voorstellen van de regel (ook van een andere run) en per actie de laatste run.
        eigen = [{"id": f"v{i}", "run_id": run} for i, _ in enumerate(u["voorstellen"])]
        return {"voorstellen": [*eigen, {"id": "ander", "run_id": "k0"}],
                "runs": {"regel": {"id": run, "melding": u["melding"]}}}

    async def meld_regelkaart_mislukt(self, wg, r, run, reden):
        self.mislukt.append(reden)
        return {}

    async def boek_verbruik(self, verbruik, *, model, gesprek_id, run_id):
        self.geboekt.append(run_id)
        return {}

    async def aclose(self):
        pass


class NepModel:
    """Antwoordt met de eerste keuze uit de enum: een geldig voorstel van één geval."""
    def __init__(self, invoer=None):
        self.meter = Verbruiksmeter()
        self.aanroepen = 0
        self.invoer = invoer
        self.verzoeken: list[dict] = []

    def create(self, **kw):
        self.aanroepen += 1
        self.verzoeken.append(kw)
        tool = kw["tools"][0]
        invoer = self.invoer or {"gevallen": [{"label": "", "verband": "alle", "delen": [],
                                               "uitkomst": [{"term": "b3", "waarde": ""}]}],
                                 "motivatie": "Uit lid 3.", "twijfel": []}
        resp = response([tool_block("t", tool["name"], invoer)], "tool_use")
        resp.usage = SimpleNamespace(input_tokens=500, output_tokens=60)
        self.meter.tel_response(resp)
        return resp


async def _ja():
    return True


async def _nee():
    return False


async def _verloop(api, **kw):
    return [ev async for ev in rk.regel_stroom("w1", "r1", "k1", None, settings=make_settings(), user_id="jurist",
                                               api=api, **kw)]


def test_regel_rekent_boekt_en_zet_de_voorstellen_terug():
    api, model = NepApi(), NepModel()
    events = asyncio.run(_verloop(api, maak_llm=lambda s: model, budget_toegestaan=_ja))
    assert model.aanroepen == 1 and api.loopt == 1 and api.geboekt == ["regelkaart-k1"]
    [v] = api.uitkomst["voorstellen"]
    assert v["gevallen"] == [{"label": "", "uitkomst": [{"soort": "begrip", "begrip_id": "b3"}]}]
    assert (api.uitkomst["invoer_id"], api.uitkomst["tokens"]) == ("I1", 560)
    assert api.uitkomst["promptversie"] == rka.promptversie("regel")
    assert model.verzoeken[0]["tools"][0]["strict"] is True
    assert [e["type"] for e in events] == ["status", "status", "opgeslagen", "done"]
    assert events[2]["voorstellen"] == 1, "alleen de voorstellen van deze run tellen"


@pytest.mark.risico("R05")
def test_budget_op_start_geen_model():
    api, model = NepApi(), NepModel()
    events = asyncio.run(_verloop(api, maak_llm=lambda s: model, budget_toegestaan=_nee))
    assert model.aanroepen == 0 and api.uitkomst is None
    assert api.mislukt == ["Het tokenbudget is op."] and events[-1]["soort"] == "budget"


def test_een_falend_model_is_een_mislukte_run_met_boeking():
    class Faalt(NepModel):
        def create(self, **kw):
            raise RuntimeError("provider weg")
    api = NepApi()
    events = asyncio.run(_verloop(api, maak_llm=lambda s: Faalt(), budget_toegestaan=_ja))
    assert api.uitkomst is None and api.mislukt[0].startswith("Gevallen voorstellen faalde")
    assert events[-1]["soort"] == "model"


def test_wat_de_api_liet_vallen_staat_in_de_melding_van_de_run():
    class Valt(NepApi):
        async def zet_regelkaart_uitkomst(self, wg, r, run, u):
            self.uitkomst = u
            return {"voorstellen": [], "runs": {"regel": {"id": run, "melding": "Voorstel 1 viel weg: contract"}}}
    events = asyncio.run(_verloop(Valt(), maak_llm=lambda s: NepModel(), budget_toegestaan=_ja))
    assert events[-2]["voorstellen"] == 0 and events[-2]["aangeboden"] == 1
    assert events[-2]["melding"] == "Voorstel 1 viel weg: contract"


def test_een_weigering_van_de_api_is_zichtbaar():
    api = NepApi(weiger_uitkomst=422)
    events = asyncio.run(_verloop(api, maak_llm=lambda s: NepModel(), budget_toegestaan=_ja))
    assert api.mislukt == ["Opslaan geweigerd (422): ongeldig"] and events[-1]["status"] == 422


def test_een_run_die_niet_op_te_halen_is_wordt_gemeld():
    api = NepApi(haal_fout=404)
    events = asyncio.run(_verloop(api, maak_llm=lambda s: NepModel(), budget_toegestaan=_ja))
    assert api.mislukt and events[-1]["soort"] == "api"


def test_interpretatie_draait_niet_als_kaartrun():
    api = NepApi(_data("interpretatie"))
    events = asyncio.run(_verloop(api, maak_llm=lambda s: NepModel(), budget_toegestaan=_ja))
    assert api.mislukt and events[-1]["soort"] == "actie" and api.uitkomst is None


# --- de taak uitwerken ----------------------------------------------------------------------------------------------

class TaakApi(NepApi):
    """De api achter de taak: start runs per actie, en kent de voorstellen."""
    def __init__(self, regel=None, *, start_fout=None):
        super().__init__()
        self.regel = regel or _regel()
        self.gestart: list[tuple[str, str | None]] = []
        self.start_fout = start_fout
        self.uitkomsten: list[dict] = []

    async def haal_regel(self, wg, r):
        return self.regel

    async def start_regelkaart_run(self, wg, r, actie, op=None):
        if self.start_fout:
            raise WetsanalyseApiFout("nee", self.start_fout, "geen_regel")
        self.gestart.append((actie, op))
        return {"id": f"run-{actie}", "nieuw": True, "status": "wacht"}

    async def haal_regelkaart_run(self, wg, r, run):
        actie = run.removeprefix("run-")
        return _data(actie, self.regel)

    async def zet_regelkaart_uitkomst(self, wg, r, run, u):
        self.uitkomsten.append(u)
        return {}

    async def haal_regelkaart_voorstellen(self, wg, r):
        return {"voorstellen": [{"id": "v1", "blok": "gevallen", "status": "open", "verouderd": False,
                                 "run_id": "run-regel"}]}


class Antwoorden(NepModel):
    """Per tool een geldig antwoord."""
    def create(self, **kw):
        naam = kw["tools"][0]["name"]
        self.invoer = {rka.TOOL_REGEL: None, rka.TOOL_UITLEG: {"tekst": "De termijn loopt twee weken.", "motivatie": ""},
                       rka.TOOL_VOORBEELDEN: {"motivatie": "", "voorbeelden": [
                           {"waarden": [{"begrip_id": "b2", "waarde": "2026-03-01"}], "uitvoer": "2026-03-15",
                            "toelichting": "gewoon"}]}}.get(naam)
        return super().create(**kw)


def _ctx(api, model=None) -> Context:
    meldingen: list[str] = []
    return Context(api=api, settings=make_settings(), user_id="jurist", melding=meldingen.append,
                   maak_llm=lambda s: model or Antwoorden(), budget_toegestaan=_ja, provider=None)


def _uitwerken(api, actie="alles", model=None, monkeypatch=None):
    invoer = register.invoer("regels", "uitwerken", {"werkgebied_id": "w1", "regel_id": "r1", "actie": actie})
    return asyncio.run(regels.voer_uit(invoer, _ctx(api, model)))


def test_alles_stelt_eerst_de_gevallen_voor_en_dan_uitleg_en_voorbeelden_op_dat_voorstel(monkeypatch):
    monkeypatch.setattr("agent.begrippen_pipeline.begrip_b1.standaard_provider", lambda: GeenTaal())
    api = TaakApi()
    u = _uitwerken(api)
    assert api.gestart == [("regel", None), ("uitleg", "v1"), ("voorbeelden", "v1")]
    assert u.status == "ok" and u.voorstellen == ["run-regel", "run-uitleg", "run-voorbeelden"]
    assert [s["taak"] for s in u.meting["stappen"]] == ["regel", "uitleg", "voorbeelden"]
    assert u.meting["op_voorstel"] and "rusten op de voorgestelde gevallen" in u.tekst
    assert u.artefact["soort"] == "regel" and u.artefact["ref"]["regel_id"] == "r1"


def test_een_blok_is_een_run_en_een_weigering_van_de_api_een_zin():
    api = TaakApi()
    u = _uitwerken(api, "regel")
    assert api.gestart == [("regel", None)] and u.taak == "uitwerken" and u.meting["stappen"][0]["taak"] == "regel"
    u = _uitwerken(TaakApi(start_fout=409), "uitleg")
    assert u.status == "geweigerd" and u.reden == rb.WEIGERING["geen_regel"]


def test_zonder_regel_weigert_de_taak():
    invoer = register.invoer("regels", "uitwerken", {"werkgebied_id": "w1"})
    u = asyncio.run(regels.voer_uit(invoer, _ctx(TaakApi())))
    assert u.status == "geweigerd"


def test_interpretatie_legt_het_leesplan_voor(monkeypatch):
    gevraagd = {}

    async def plan_klaar(state, opdrachten, **kw):
        gevraagd.update(state=state, opdrachten=opdrachten, leesronde=kw["leesronde"])
        return "Ik leg je het plan voor.", {"stap": "sa_start"}

    monkeypatch.setattr("agent.subagent.plan_klaar", plan_klaar)
    u = _uitwerken(TaakApi(), "interpretatie")
    assert u.status == "bevestiging" and u.vraagkaart == {"stap": "sa_start"}
    assert gevraagd["leesronde"] == {"soort": "regel", "werkgebied_id": "w1", "regel_id": "r1",
                                     "naam": "bepalen betalingstermijn"}
    assert [p for p, _ in gevraagd["opdrachten"]] == ["wetsgeschiedenis_lezen", "rechtspraak_lezen"]


@pytest.mark.parametrize("vraag, actie", [("werk deze regel uit", "alles"), ("schrijf de uitleg in B1", "uitleg"),
                                          ("geef voorbeelden", "voorbeelden"), ("stel de gevallen voor", "regel"),
                                          ("zoek de wetsgeschiedenis", "interpretatie"),
                                          ("de uitleg en de toelichting", "alles")])
def test_het_blok_uit_de_vraag(vraag, actie):
    assert rb.actie_uit(vraag) == actie


def test_een_klik_kiest_het_blok():
    p = register.parameters("regels", "uitwerken", vraag="", onderwerp={"soort": "regel", "id": "r1",
                                                                           "werkgebied_id": "w1"},
                            actie="regel_voorbeelden")
    assert p == {"werkgebied_id": "w1", "regel_id": "r1", "actie": "voorbeelden"}
    p = register.parameters("regels", "uitwerken", vraag="", onderwerp={"soort": "regel", "id": "r1",
                                                                       "werkgebied_id": "w1"},
                            actie="regel_interpretatie")
    assert p["actie"] == "interpretatie"


# --- de leesronde bij een regel -------------------------------------------------------------------------------------

def test_het_leesplan_begint_bij_de_passages_en_zonder_passage_is_er_geen():
    plan = leesronde.plan_regel(_regel(), "w1")
    assert len(plan.taken) == 2 and "bwb_id BWBR0004770, artikel 9, lid 3" in plan.taken[0].opdracht.bronnen
    leeg = leesronde.plan_regel({**_regel(), "passages": []}, "w1")
    assert not leeg.taken and "nog geen passage" in leeg.reden
    assert leesronde.is_leesrondevraag("zoek de interpretatie", "regel")


def test_vastleggen_bij_een_regel_is_een_kaartrun_interpretatie():
    api = TaakApi()
    bron = {"soort": "wetsgeschiedenis", "vindplaats": "kst-1-2", "passage": "p", "duiding": "Zegt iets."}
    tekst = asyncio.run(leesronde._als_regelvoorstel(api, {"werkgebied_id": "w1", "regel_id": "r1", "naam": "x"},
                                                     [bron], []))
    assert api.gestart == [("interpretatie", None)]
    [v] = api.uitkomsten[0]["voorstellen"]
    assert v["blok"] == "interpretatie" and v["interpretatiebron"] == bron and "kst-1-2" in tekst


# --- review dec 2026 ------------------------------------------------------------------------------------------------

# L1: een getypte vraag over een andere regel werkt die regel uit, niet de regel uit de focus.

@pytest.mark.parametrize("vraag, term", [
    ("werk de regel betalingstermijn uit", "betalingstermijn"),
    ("Werk de regel betalingstermijn verder uit.", "betalingstermijn"),
    ("geef voorbeelden bij de regel voor de invorderingsrente", "invorderingsrente"),
    ("werk bepalen betalingstermijn uit", "bepalen betalingstermijn"),
    ("schrijf de uitleg van de regel “bepalen invorderingsrente”", "bepalen invorderingsrente"),
    ("werk deze regel uit", ""), ("werk de regel uit", ""), ("schrijf de uitleg in B1", ""),
])
def test_de_regel_uit_de_vraag(vraag, term):
    assert rb.regelterm_uit(vraag) == term


def test_de_parameters_dragen_de_regel_uit_de_vraag_naast_de_focus():
    focus = {"soort": "regel", "id": "r1", "werkgebied_id": "w1"}
    p = register.parameters("regels", "uitwerken", vraag="werk de regel invorderingsrente uit", onderwerp=focus)
    assert p == {"werkgebied_id": "w1", "regel_id": "r1", "actie": "alles", "regelterm": "invorderingsrente"}
    p = register.parameters("regels", "voorbeelden", vraag="toets de regel invorderingsrente", onderwerp=focus)
    assert p["regelterm"] == "invorderingsrente"
    # Een klik draagt geen getypte vraag: daar telt alleen de regel waarop geklikt is.
    p = register.parameters("regels", "uitwerken", vraag="werk de regel invorderingsrente uit", onderwerp=focus,
                            actie="regel_uitleg")
    assert "regelterm" not in p


def _rij(i, naam, uitvoer, status="te_doen"):
    return {"id": i, "naam": naam, "uitvoer": uitvoer, "status": status}


class RegelsApi(TaakApi):
    """Kent meer regels in het werkgebied; `haal_regel` geeft de gevraagde."""
    def __init__(self, *rijen):
        super().__init__()
        self.rijen = {r["id"]: r for r in rijen}
        self.gehaald: list[str] = []

    async def lijst_regels(self, wg):
        return list(self.rijen.values())

    async def haal_regel(self, wg, r):
        self.gehaald.append(r)
        return {**_regel(), "id": r, "naam": self.rijen[r]["naam"]}


R1 = _rij("r1", "bepalen betalingstermijn", "betalingstermijn")
R2 = _rij("r2", "bepalen invorderingsrente", "invorderingsrente")
R3 = _rij("r3", "bepalen invorderingsrente bij uitstel", "invorderingsrente bij uitstel")
R6 = _rij("r6", "bepalen rente bij uitstel", "rente bij uitstel")
R4 = _rij("r4", "bepalen invorderingsrente", "invorderingsrente", status="vervangen")


def _met_term(api, term, actie="regel", regel_id="r1"):
    invoer = register.invoer("regels", "uitwerken", {"werkgebied_id": "w1", "regel_id": regel_id, "actie": actie,
                                                     "regelterm": term})
    return asyncio.run(regels.voer_uit(invoer, _ctx(api)))


def test_een_genoemde_regel_wint_van_de_focus():
    api = RegelsApi(R1, R2, R4)
    u = _met_term(api, "invorderingsrente")
    assert api.gehaald == ["r2"] and u.artefact["ref"]["regel_id"] == "r2"
    # Ook zonder focus: de genoemde regel.
    api = RegelsApi(R1, R2)
    u = _met_term(api, "bepalen invorderingsrente", regel_id="")
    assert api.gehaald == ["r2"] and u.status == "ok"


def test_meer_regels_bij_de_term_is_een_keuzekaart():
    api = RegelsApi(R1, R2, R3, R6)
    u = _met_term(api, "uitstel", actie="voorbeelden")
    assert api.gehaald == [] and api.gestart == [] and u.vraagkaart is not None
    assert u.vraagkaart["intake_id"] == "bk-w1" and "regel" in u.vraagkaart["vraag"]
    waarden = sorted(o["waarde"] for o in u.vraagkaart["opties"])
    assert waarden == ["regels/uitwerken:r3:voorbeelden", "regels/uitwerken:r6:voorbeelden"]
    # Is de regel in de focus een van de kandidaten, dan die (zoals het werkgebied van het gesprek bij een begrip).
    api = RegelsApi(R1, R3, R6)
    u = _met_term(api, "uitstel", regel_id="r6")
    assert api.gehaald == ["r6"] and u.vraagkaart is None


def test_een_onbekende_regel_houdt_de_focus_en_lex_zegt_welke():
    api = RegelsApi(R1, R2)
    u = _met_term(api, "kwijtschelding")
    assert api.gehaald == ["r1"] and u.status == "ok"
    assert u.tekst.startswith("Ik vond geen regel “kwijtschelding”") and "*bepalen betalingstermijn*" in u.tekst
    # Zonder focus: Lex vraagt welke regel.
    u = _met_term(RegelsApi(R1, R2), "kwijtschelding", regel_id="")
    assert u.status == "geweigerd" and "kwijtschelding" in u.reden


def test_een_klik_op_de_regelkeuze_gaat_naar_de_regels_agent():
    from agent.nodes import supervisie
    state = {"intake_actie": {"intake_id": "bk-w1", "stap": "begrip_kiezen", "actie": "antwoord",
                              "keuzes": ["regels/uitwerken:r2:voorbeelden"]}}
    uit = supervisie._begrip_keuze(lambda *_: None, state)
    assert uit["agent_taak"] == {"agent": "regels", "taak": "uitwerken",
                                 "parameters": {"werkgebied_id": "w1", "regel_id": "r2", "actie": "voorbeelden"}}
    register.invoer("regels", "uitwerken", uit["agent_taak"]["parameters"])
    state["intake_actie"]["keuzes"] = ["voorbeelden:b1:"]
    assert supervisie._begrip_keuze(lambda *_: None, state)["agent_taak"]["agent"] == "begrippen"


# L2: een groep van meer dan 20 voorwaarden laat alleen dat geval wegvallen, niet de hele uitkomst.

def _voorwaarde():
    return {"niet": False, "termen": [{"term": "b2", "waarde": ""}]}


@pytest.mark.parametrize("geval", [
    {"label": "groot", "verband": "alle", "uitkomst": [{"term": "b3", "waarde": ""}],
     "delen": [{"verband": "een_van", "voorwaarden": [_voorwaarde() for _ in range(21)]}]},
    {"label": "breed", "verband": "alle", "uitkomst": [{"term": "b3", "waarde": ""}],
     "delen": [{"verband": "alle", "voorwaarden": [_voorwaarde()]} for _ in range(41)]},
])
def test_een_geval_buiten_de_grenzen_van_het_contract_valt_alleen_zelf_weg(geval):
    goed = {"label": "gewoon", "verband": "alle", "uitkomst": [{"term": "b3", "waarde": ""}], "delen": []}
    u = rka.valideer_regel(_inv(), {"gevallen": [geval, goed], "motivatie": "", "twijfel": []})
    [v] = u.voorstellen
    assert [g["label"] for g in v["gevallen"]] == ["gewoon"]
    assert any(p.startswith("Geval 1 van Lex viel weg") for p in v["aandachtspunten"])


def test_een_voorbeeld_met_te_veel_waarden_valt_weg():
    ids = [f"x{i}" for i in range(41)]
    item = {"motivatie": "", "voorbeelden": [{"waarden": [{"begrip_id": i, "waarde": "1"} for i in ids],
                                              "uitvoer": "2", "toelichting": ""}]}
    u = rka.valideer_voorbeelden(_inv(), ids, item)
    assert u.voorstellen == [] and "viel weg" in u.melding


# L4: na het wachten op een lopende run telt Lex de voorstellen die die run opleverde.

class LoptAl(TaakApi):
    def __init__(self, voorstellen, melding=""):
        super().__init__()
        self.lijst, self.melding = voorstellen, melding

    async def start_regelkaart_run(self, wg, r, actie, op=None):
        return {"id": "run-x", "nieuw": False, "status": "loopt"}

    async def haal_regelkaart_stand(self, wg, r, run):
        return {"id": run, "status": "klaar", "melding": self.melding}

    async def haal_regelkaart_voorstellen(self, wg, r):
        return {"voorstellen": self.lijst}


def test_na_wachten_telt_lex_de_voorstellen_van_de_run(monkeypatch):
    monkeypatch.setattr(rb, "PEIL_S", 0)
    leeg = LoptAl([{"id": "v9", "run_id": "andere-run", "status": "open"}], melding="Lex stelde geen geval voor.")
    u = asyncio.run(rb.actie_kern(_ctx(leeg), "w1", _regel(), "regel"))
    assert u.meting["voorstellen"] == 0 and u.voorstellen == []
    assert "staan nog open" not in u.tekst and "Lex stelde geen geval voor." in u.tekst
    twee = LoptAl([{"id": "v1", "run_id": "run-x", "status": "open"}, {"id": "v2", "run_id": "run-x", "status": "open"}])
    u = asyncio.run(rb.actie_kern(_ctx(twee), "w1", _regel(), "regel"))
    assert u.meting["voorstellen"] == 2 and u.voorstellen == ["run-x"] and "2 voorstellen staan" in u.tekst


# L5: stoppen tijdens `alles` zegt dat de beurt gestopt is.

def test_stoppen_tijdens_alles_zegt_dat_de_beurt_gestopt_is(monkeypatch):
    monkeypatch.setattr("agent.begrippen_pipeline.begrip_b1.standaard_provider", lambda: GeenTaal())
    api = TaakApi()
    ctx = _ctx(api)
    ctx.gestopt = lambda: True
    u = asyncio.run(regels.voer_uit(register.invoer("regels", "uitwerken", {"werkgebied_id": "w1", "regel_id": "r1"}),
                                    ctx))
    assert "gestopt" in u.tekst and "Zonder gevallen" not in u.tekst
    assert api.gestart == [("regel", None)]


# L3: de herkomst en de boeking noemen het model dat de beheerder koos, niet de env-waarde.

def test_de_herkomst_noemt_het_gekozen_model(monkeypatch):
    from agent import modelkeuze
    monkeypatch.setattr(modelkeuze, "model_voor",
                        lambda sleutels, gevraagd: "gekozen-model" if "stap:regel_kaart" in sleutels else gevraagd)
    api, model = NepApi(), NepModel()
    asyncio.run(_verloop(api, maak_llm=lambda s: model, budget_toegestaan=_ja))
    assert api.uitkomst["model"] == "gekozen-model"


# --- beoordeling Termijnen 18 dec 2026: het gedrag van Lex ----------------------------------------------------------
# Alle drie de regels "onvoldoende". Lex schreef "de uitvoer ontbreekt als begrip in de lijst", koos een operatorbegrip
# "termijn na" naast het woord *na*, een voorwaarde "waar", en gevallen zonder voorwaarden die de evaluator niet kan
# onderscheiden. De poortregels van de api (`regel_rekenen.termfouten`) volgt Lex al bij het voorstel.

OPERATOREN = [{"begrip_id": "b6", "naam": "min", "klasse": "Operator"},
              {"begrip_id": "b7", "naam": "termijn na", "klasse": "Operator"},
              {"begrip_id": "b4", "naam": "belastingschuldige", "klasse": "Rechtssubject"},
              {"begrip_id": "b5", "naam": "jaar", "klasse": "Tijdsaanduiding"}]
WOORD_NA = {"code": "na", "label": "na", "soorten_in": ["datum", "duur"], "soort_uit": "datum"}


def _gedrag_inv(**inhoud) -> rka.RegelInvoer:
    termen = {"begrippen": [*TERMEN["begrippen"], *OPERATOREN], "woorden": [*TERMEN["woorden"], WOORD_NA]}
    regel = _regel(onderwerp_begrip_id="b4", tijd_begrip_id="b5", **inhoud)
    return rka.uit_data({"id": "k1", "actie": "regel", "invoer_id": "I1", "invoer": {"regel": regel, "termen": termen}})


def _enum(inv: rka.RegelInvoer) -> list[str]:
    return rka.schema_regel(inv)["input_schema"]["properties"]["gevallen"]["items"]["properties"]["uitkomst"][
        "items"]["properties"]["term"]["enum"]


def test_uitvoer_onderwerp_en_tijd_liggen_vast_en_staan_niet_in_de_keuzelijst():
    inv = _gedrag_inv()
    assert not {"b1", "b9", "b4", "b5"} & set(_enum(inv))
    prompt = rka.prompt_regel(inv)
    assert "liggen vast" in prompt and "belastingschuldige" in prompt and "jaar" in prompt
    assert "liggen vast" in rka.SYSTEEM_REGEL and "niet in de lijst" in rka.SYSTEEM_REGEL


def test_een_operatorbegrip_staat_in_de_rol_van_bewerking():
    inv = _gedrag_inv()
    blok = "\n".join(rka.termenblok(inv))
    begrippen, bewerkingen = blok.split("BEWERKINGEN", 1)
    assert "b6 – min" in bewerkingen and "b6" not in begrippen
    # Een duur na een tijdstip is het woord *na* met een duur (skill, Tijdsaanduiding), geen operatorbegrip.
    assert "b7" not in _enum(inv) and "termijn na" not in blok
    assert "het woord na" in rka.SYSTEEM_REGEL
    assert rka.invoerbegrippen(_gedrag_inv(gevallen=[{"label": "", "uitkomst": [
        {"soort": "begrip", "begrip_id": "b2"}, {"soort": "begrip", "begrip_id": "b6"},
        {"soort": "waarde", "waarde": "3"}]}])) == ["b2"]


def _t(*keuzes: str) -> list[dict]:
    return [{"term": k, "waarde": ""} if not k.startswith("=") else {"term": "waarde", "waarde": k[1:]} for k in keuzes]


@pytest.mark.parametrize("uitkomst, reden", [
    (("b2", "na", "na", "=6 weken"), "«na» en «na» naast elkaar"),
    (("b2", "b6", "plus", "=6 weken"), "«min» en «plus» naast elkaar"),
    (("b2", "=6 weken"), "«dagtekening» en «6 weken» naast elkaar"),
    (("plus", "b2"), "begint met «plus»"),
    (("b2", "b6"), "eindigt met «min»"),
])
def test_code_controleert_de_vorm_van_de_termen(uitkomst, reden):
    item = {"gevallen": [{"label": "fout", "uitkomst": _t(*uitkomst), "verband": "alle", "delen": []},
                         {"label": "goed", "uitkomst": _t("b2", "na", "=6 weken"), "verband": "alle", "delen": []}],
            "motivatie": "", "twijfel": []}
    [v] = rka.valideer_regel(_gedrag_inv(), item).voorstellen
    assert [g["label"] for g in v["gevallen"]] == ["goed"]
    assert any(reden in p for p in v["aandachtspunten"]), v["aandachtspunten"]


def test_een_lege_of_loze_voorwaarde_is_geen_voorwaarde():
    delen = [{"verband": "alle", "voorwaarden": [{"niet": False, "termen": _t("=waar")}]},
             {"verband": "alle", "voorwaarden": [{"niet": False, "termen": []}]}]
    item = {"gevallen": [{"label": "", "uitkomst": _t("b2", "na", "=6 weken"), "verband": "alle", "delen": delen}],
            "motivatie": "", "twijfel": []}
    [v] = rka.valideer_regel(_gedrag_inv(), item).voorstellen
    assert "voorwaarden" not in v["gevallen"][0]


def test_gevallen_die_lex_niet_kan_onderscheiden_worden_een_aandachtspunt():
    """Bevinding 2: hoogstens één geval zonder voorwaarden, en dat als laatste (de poort van de api). Lex kiest nooit
    stil: kan hij de gevallen niet onderscheiden, dan staat dat bij het voorstel."""
    vw = [{"verband": "alle", "voorwaarden": [{"niet": False, "termen": _t("b3")}]}]
    zonder = {"verband": "alle", "delen": []}
    item = {"gevallen": [{"label": "lid 5, eerste zin", "uitkomst": _t("=12"), **zonder},
                         {"label": "lid 6", "uitkomst": _t("=6"), **zonder}], "motivatie": "", "twijfel": []}
    [v] = rka.valideer_regel(_gedrag_inv(), item).voorstellen
    assert any("“lid 5, eerste zin” en “lid 6”" in p and "voorwaarden" in p for p in v["aandachtspunten"])
    # Eén geval zonder voorwaarden is het geval "anders": code zet het als laatste en zegt dat.
    item["gevallen"] = [{"label": "anders", "uitkomst": _t("=12"), **zonder},
                        {"label": "aanmaning", "uitkomst": _t("=6"), "verband": "alle", "delen": vw}]
    [v] = rka.valideer_regel(_gedrag_inv(), item).voorstellen
    assert [g["label"] for g in v["gevallen"]] == ["aanmaning", "anders"]
    assert any("als laatste" in p for p in v["aandachtspunten"])
    # Dezelfde voorwaarden in twee gevallen onderscheiden ook niets.
    item["gevallen"] = [{"label": "a", "uitkomst": _t("=12"), "verband": "alle", "delen": vw},
                        {"label": "b", "uitkomst": _t("=6"), "verband": "alle", "delen": vw}]
    [v] = rka.valideer_regel(_gedrag_inv(), item).voorstellen
    assert any("“a” en “b”" in p for p in v["aandachtspunten"])
    assert "onderscheiden" in rka.SYSTEEM_REGEL


def test_een_melding_van_lex_noemt_de_naam_nooit_een_uuid():
    uuid = "ed58f6e2-aeaf-4678-8530-9c9372126b4e"
    namen = {uuid: "termijn na"}
    assert rka.met_namen(f"het voorbeeld geeft een waarde voor een begrip dat geen invoer is: {uuid}", namen) == \
        "het voorbeeld geeft een waarde voor een begrip dat geen invoer is: “termijn na”"
    assert rka.met_namen("weg: 11111111-2222-3333-4444-555555555555.", {}) == "weg: een begrip dat ik niet ken."

    class Valt(NepApi):
        async def zet_regelkaart_uitkomst(self, wg, r, run, u):
            self.uitkomst = u
            return {"voorstellen": [], "runs": {"regel": {"id": run, "melding": "Voorstel 1 viel weg: b2-uuid"}}}
    inv = _inv()
    uitkomst = rka.Uitkomst(voorstellen=[{}])
    events = rk._slot(uitkomst, "k1", {"voorstellen": [], "runs": {"regel": {"id": "k1", "melding": f"weg: {uuid}"}}},
                      {**inv.namen, uuid: "termijn na"})
    assert "termijn na" in events[1]["melding"] and uuid not in events[0]["message"]
    assert rb.samenvatting("voorbeelden", "x", 0, f"weg: {uuid}", False, {uuid: "termijn na"}).count(uuid) == 0


# --- de leesronde bij een regel -------------------------------------------------------------------------------------

def test_de_leesronde_bij_een_regel_is_afgeremd():
    """466k tokens voor niets (beoordeling 18 dec 2026): de subagents lopen na elkaar, onder een plafond; de tweede
    start niet meer als de eerste het plafond al opmaakte."""
    plan = leesronde.plan_regel(_regel(), "w1")
    assert plan.parallel == 1 and plan.plafond and plan.plafond < 2 * 300_000
    assert any("hoogstens" in r for r in leesronde.toelichting(plan, {t.profiel: 300_000 for t in plan.taken}))
    assert "niets" in plan.taken[0].opdracht.oplevering and "citeer" in plan.taken[0].opdracht.oplevering


def _kind(bevindingen: str) -> dict:
    blok = {"soort": "extern", "id": "kst-1-2", "label": "MvT", "passages": [{"nr": 1, "tekst": "De termijnen vervallen telkens een maand na de dagtekening van het aanslagbiljet, zo licht de regering toe."}]}
    return {"rapport": {"bevindingen": bevindingen}, "antwoord": {"blokken": [blok]},
            "source_trace": [{"tool": "lees_kamerstuk", "result": {"bron": {"id": "kst-1-2"}}}]}


@pytest.mark.parametrize("bevindingen", [
    "kst-1-2: zegt niets over de vervaldag van de termijnen.",
    "kst-1-2: niet relevant voor deze regel.",
    "Ik vond niets relevants over deze regel. kst-1-2 gaat over iets anders.",
])
def test_vond_de_leesronde_niets_relevants_dan_geen_voorstel(bevindingen, monkeypatch):
    monkeypatch.setattr("agent.gelezen.gelezen_en_gevonden", lambda trace: ([("kst-1-2", {})], []))
    api = TaakApi()
    tekst = asyncio.run(leesronde.leg_vast(api, {"soort": "regel", "werkgebied_id": "w1", "regel_id": "r1",
                                                 "naam": "x"}, [_kind(bevindingen)]))
    assert api.gestart == [] and "niets" in tekst


def test_een_relevante_vondst_blijft_een_voorstel(monkeypatch):
    monkeypatch.setattr("agent.gelezen.gelezen_en_gevonden", lambda trace: ([("kst-1-2", {})], []))
    api = TaakApi()
    asyncio.run(leesronde.leg_vast(api, {"soort": "regel", "werkgebied_id": "w1", "regel_id": "r1", "naam": "x"},
                                   [_kind("kst-1-2: de termijn begint op de dag na de dagtekening.")]))
    assert api.gestart == [("interpretatie", None)]
