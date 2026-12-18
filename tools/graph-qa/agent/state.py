"""De gedeelde toestand van de agentgraaf.

Staat apart zodat de node-modules hem kunnen importeren zonder de orchestrator (en daarmee een
circulaire import) binnen te halen.
"""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

# De reducer van `messages` staat in een Annotated en wordt door LangGraph pas op bouwtijd
# geëvalueerd, in de globals van déze module — hij moet hier dus echt geïmporteerd zijn.
from .berichten import _voeg_toe_en_snoei

class State(TypedDict, total=False):
    question: str
    run_id: str
    user_id: str
    annotaties_lezen: bool
    # De leesroute voor begrippen (fase F4): de supervisor herkende een vraag naar vastgelegde begrippen.
    begrippen_lezen: bool
    regels_lezen: bool
    # De contenttoets (plan contenttoets, C2): de route zet de content in het bronspoor, het profiel toetst.
    contenttoets: bool
    # De plugins die in dit gesprek aanstaan (plan contenttoets, C4); None = niet meegegeven. Per beurt.
    plugins: list[str] | None
    # Het werkgebied van waaruit de werkplek het gesprek opende (of leeg). Zijn begrippen staan vooraan
    # bij `search_begrippen`; het is context, geen filter. Komt elke beurt opnieuw van het verzoek.
    werkgebied_id: str
    # ADR-013: de bronconnectors die in deze beurt aanstaan (None = wat de straat aanbiedt). Per beurt.
    bronnen: list[str] | None
    # Meetvlag ADR-015: `vraag` (standaard) of `systeem` (de vorm van vóór ADR-015). Per beurt, uit het verzoek.
    beurtcontext_plek: str
    # Meetvlag X5d: `profiel` (standaard) of `verwijzing` (de tools achter `meer_tools` uitgesteld). Per beurt.
    tools_laden: str
    # Meetvlag X2a: `straat` (de proefvlag `ANKERSTAP`), `aan` of `uit`. Per beurt, uit het verzoek.
    ankerstap: str
    # De ankers van deze beurt (`agent/anker.py`: id, label, soort, toestand), door de ingang herkend vóór de centrale
    # agent; `nodes/antwoord._variabele_context` zet ze in de beurtcontext. Per beurt.
    ankers: list[dict[str, Any]]
    # De node waar een overdrachtstool van de centrale agent de beurt heen stuurt (`agent/overdracht.py`); leeg = terug
    # naar de agent. Per ronde gezet.
    overdracht_naar: str
    # Per connector `{naam, label, aan, reden}` (`agent/bronstand.py`): waarom een bron uit staat. Per beurt.
    bronstand: dict[str, dict[str, Any]]
    # De connectors waar het gesprek over gaat (`agent/bronkeuze.py`): wat de laatste vraag die een bron noemde, noemde.
    # None of leeg = geen keuze, dus alles wat aanstaat. Bewust NIET in de per-beurt-reset: een vervolgvraag houdt ze.
    bronkeuze: list[str] | None
    # De leestool-aanroepen voor stukken die de vraag bij id noemt (`nodes/bron_lezen.py`); per beurt, één keer.
    bron_lezen: list[dict[str, Any]]
    # Een lijstvraag over een bron naast de wet (`agent/bron_lijst.py`): {connector, tool, args}; per beurt.
    bron_lijst: dict[str, Any]
    # Het dossier van dat werkgebied als contextblok (`werkgebied_context.als_blok`), per beurt opgehaald;
    # `memory_context` zet het naast de focus. Context, geen filter.
    werkgebied_context: str
    # De peildatum van dat werkgebied (JJJJ-MM-DD of leeg), per beurt opgehaald. `nodes/bron_lijst.py` geeft hem mee
    # aan een zoektool met een argument `peildatum`; het model leest hem uit het contextblok.
    werkgebied_peildatum: str
    # De eigen documenten die aan het gesprek hangen (ADR-019, `documenten.bijlagen_van`): id, titel, pagina's, omvang en
    # status, nooit de inhoud. Per beurt vers uit de api, alleen met de vlag `documenten`; leeg = geen blok.
    bijlagen: list[dict[str, Any]]
    # De kennisbank (plan fase 5, 5f, `documenten.kennisbank_van`): hoeveel geldende stukken, per soort; nooit titels of
    # inhoud. Per beurt vers, alleen met de vlag; leeg = geen regel in de context.
    kennisbank: dict[str, Any]
    # Waar de analist *Vraag Lex* op koos (F3b, `models.Onderwerp` als dict) en het blok dat
    # `agent/onderwerp.py` daarvan maakt; beide per beurt gereset. Het object zelf blijft in de focus
    # (`focus.bij_onderwerp`) voor vervolgvragen.
    onderwerp: dict[str, Any]
    onderwerp_context: str
    # Een klik op een suggestie (F3b/F3c): de handeling, en bij een bevestiging het aantal. Per beurt gereset.
    actie: str
    bevestigd: int | None
    werkvoorraad_id: str
    # Wat de supervisor een agent liet doen (F3c, `nodes/agent_taak.py`): {agent, taak, parameters}, en de
    # uitkomst (`agents.Uitkomst` als dict). Per beurt gereset.
    agent_taak: dict[str, Any]
    agent_uitkomst: dict[str, Any]
    # Het gesprek van deze beurt (= de thread); de agents boeken er hun eigen verbruik onder.
    gesprek_id: str
    # De overzichtsroute (`agent/overzicht.py`): de supervisor herkende "welke artikelen gaan over X";
    # `overzicht` is het deterministisch gebouwde overzicht. Beide per beurt gereset.
    overzicht_route: bool
    overzicht: dict[str, Any]
    # Een lijstcommando (`agent/lijsten.py`): de naam van de lijst, en de gebouwde lijst (`bronmodel.lijsten.Lijst`).
    # Beide per beurt gereset.
    lijst_route: str
    lijst: dict[str, Any]
    # De keuzekaart voor open punten (`agent/keuzekaart.py`, fase 4a): de route en de gebouwde kaart. Per beurt gereset.
    keuze_route: bool
    keuzekaart: dict[str, Any]
    # *Werk dit diagram uit* (`agent/diagram_uitwerken.py`, fase 4d, G11): de route. Per beurt gereset.
    diagram_route: bool
    # De tekst van een bepaling als workflow (ADR-010, D1): wat `bepaling_workflow.lees` las ({bwb_id, artikel, lid}).
    # Per beurt gereset; leeg betekent de gewone weg.
    bepalingsvraag: dict[str, Any]
    # Het antwoord als sjabloon (`agent/sjablonen`, ADR-008): leeg bij vrije tekst.
    antwoord: dict[str, Any]
    bron_snapshot: dict[str, Any]
    annotatie_weergave: dict[str, Any]
    corpus_segmenten: list[dict[str, Any]]
    hergebruikte_nodes: list[str]
    annotatie_fout: str
    # Episodisch geheugen, gepersisteerd door de checkpointer. De reducer voegt toe én snoeit: zonder
    # dat groeide de bewaarde historie onbeperkt door (inclusief elk tool-resultaat van 8000 tekens),
    # en werd elke checkpoint-write in een lang gesprek trager en dikker. Snoeien gebeurt alleen op
    # een platte user-beurt – een losgeknipt tool_result zou de volgende beurt laten crashen.
    messages: Annotated[list[dict[str, Any]], _voeg_toe_en_snoei]
    entities_seen: Annotated[list[str], operator.add]            # semantisch/entiteit-tier
    # Waar het gesprek over gaat (`agent/focus.py`): de laatst geannoteerde bepaling met haar
    # markeringen, een aangewezen element, de bronnen van het vorige antwoord. Bewust NIET in de
    # per-beurt-reset van `answer_stream`: dit is het geheugen dat een vervolgvraag nodig heeft.
    focus: dict[str, Any]
    # De vraag van deze beurt, door de supervisor zo herschreven dat hij zonder het gesprek te begrijpen
    # is ("en lid 2?" → "Wat regelt artikel 9 lid 2 van de Invorderingswet 1990?"). Voedt de
    # deterministische regels en filters; het user-bericht in de historie blijft de echte vraag.
    # Per beurt gereset; leeg = de vraag zelf.
    zelfstandige_vraag: str
    # Wat er eerder in dit gesprek letterlijk uit de graaf is opgehaald (`agent/bronregister.py`), als
    # [toolnaam, resultaat]. De brongetrouwheidscontrole toetst ertegen, zodat een vervolgantwoord
    # een eerder opgehaald citaat mag herhalen. Niet in de per-beurt-reset; begrensd.
    bronregister: list[list[str]]
    specialist: str
    plan: str
    # Een subagent (ADR-016 §A3): de opdracht van de centrale agent (`SubagentOpdracht`). Leeg = een gewone beurt. Per
    # beurt gezet, net als de vraag.
    opdracht: dict[str, Any]
    # Het tokenplafond van een subagent uit het plafond van zijn opdracht (`ChatRequest.budget`); None = dat van zijn
    # profiel (`nodes/antwoord.max_tokens`). Per beurt gezet.
    budget: int | None
    # Wat een subagent rapporteerde (`sjablonen/rapport.py`): status, gedaan en open. Per beurt gereset.
    rapport: dict[str, Any]
    # De subagents die de centrale agent deze beurt aan het werk zette (`agent/subagent.py`): per subagent het profiel,
    # het kindgesprek, de run en de status. Per beurt gereset.
    subagenten: list[dict[str, Any]]
    # De rapporten die de code na een klik op een vraagkaart ophaalde (`nodes/subagent_vervolg.py`): de centrale agent
    # krijgt ze in de context van de beurt en schrijft de bundel. Per beurt gereset.
    rapporten: str
    # De rapporten van subagents die klaar waren terwijl een ander kind van dezelfde delegatie nog een vraag had
    # (`nodes/subagent_vervolg.py`): ze wachten in het checkpoint van het gesprek tot de vraag beantwoord is, en gaan dan
    # mee in de bundel (bugonderzoek ADR-016, B1). Niet per beurt gereset: ze overbruggen de beurt van de kaart.
    wachtende_rapporten: list[dict[str, Any]]
    # Meer subagents die de centrale agent opstelde (`overdracht._subagent`, twee of meer): `[{profiel, opdracht}]`, voor de node
    # `subagent_plan`. En de opdracht van een regie die hij voorlegt (`regie_plan`). Per beurt gereset.
    subagent_plan: list[dict[str, Any]]
    regie_plan: str
    # Een deelgesprek van een subagent: `{delegatie_id, profiel}`. Niet per beurt gereset: doorvragen van de jurist houdt
    # het profiel en zet de delegatie op `later_gewijzigd`.
    deelgesprek: dict[str, Any]
    worker_plan: list[str]   # geordende worker-keten (specialist-namen) die de supervisor koos
    afwijzen: bool           # supervisor plaatste de vraag buiten de scope → geen worker draait
    afwijs_melding: str      # eigen afwijstekst (b.v. meer dan één artikel); leeg = buiten de scope
    afwijs_stap: str         # de statusregel bij die eigen tekst; leeg = die van meer dan één artikel
    worker_idx: int          # index van de huidige worker in worker_plan
    source_trace: list[tuple[str, str]]
    answer: str
    grounded: bool
    cited: int
    unsupported: list[str]
    niet_letterlijk: list[str]   # als citaat gepresenteerd, maar niet letterlijk in de trace
    grounding_niveau: str        # gegrond | onbepaald | ongegrond
    interpretatie: list[str]     # zinnen van de toelichting zonder steun in wat het antwoord toont (`gelezen.zinnen_zonder_steun`)
    onbevestigd: list[str]       # genoemd maar niet teruggevonden in het opgehaalde; een signaal, geen afkeuring
    vermeld: list[str]           # artikelen in gewone taal die wél in het opgehaalde staan (`GroundingReport.vermeld`)
    beweringen: list[str]        # feiten zonder bron die de correctieronde moet herstellen (`agent/beweringen.py`)
    afgekapt: bool               # het antwoord stuitte op de limiet van het model en is niet af
    sources: list[dict[str, Any]]
    pending_tools: list[dict[str, Any]]
    turns: int
    corrected: bool
    # Om het sjabloon gevraagd na een zoekresultaat van een bronconnector (`nodes/antwoord._gevonden_zonder_sjabloon`):
    # één keer per beurt, en `sjabloon_nu` stuurt de agent dan één keer naar zichzelf terug. Per beurt gereset.
    sjabloon_gevraagd: bool
    sjabloon_nu: bool
    # De ophaalstap van een annotatie haalde niets op en gaf geen doel (`nodes.antwoord.ophaal_uitkomst`): één keer per
    # beurt terug naar de agent met de vraag om zelf op te halen. Per beurt gereset.
    ophalen_gevraagd: bool
    ophalen_nu: bool
    # Een subagent kreeg zijn laatste ronde (`nodes.antwoord.laatste_ronde`): daarna komt er geen modelronde meer, ook niet
    # na een geweigerd rapport. Per beurt gereset.
    laatste_gehad: bool
    # Hoeveel bepalingen de centrale agent na een subagent zelf naleest (`nodes.antwoord.nalezen_over`, `MAX_NALEZEN`).
    # Per beurt gereset.
    nagelezen: int
    # De code sloot een subagent af zonder rapport (`SUBAGENT_AFGESLOTEN`): zijn uitkomst is dan `afgesloten`, niet
    # `niet_gelukt` en zeker niet `klaar` (meting bundel 117, D01). Per beurt gereset.
    afgesloten: bool
    # Na een rapport van een subagent: per stuk naast de wet de passages die het rapport eruit citeert
    # (`subagent.steun_van`). Wat de centrale agent over een stuk zegt, rust daarop (`gelezen.zonder_steun`, meting
    # bundel 117, D01). Leeg zonder subagent. Per beurt gereset.
    rapport_steun: dict[str, str]
    # Na een rapport van een subagent: de citaten uit de wettekst die het rapport toonde (blokken `citaten`, door de code
    # uit de bron gevuld; `subagent.citaten_van`). Antwoordt de centrale agent zonder citaat, dan staan ze onder zijn
    # tekst (`antwoord.met_rapportcitaten`; A6 run 2, S03 en S04). Per beurt gereset.
    rapport_citaten: list[dict[str, Any]]
    # Wat er deze beurt met de sjablonen gebeurde (`beurtmeting.tel_sjabloon`), voor het `meting`-event. Per beurt gereset.
    sjabloon_telling: dict[str, Any]
    # Het doel dat de AANROEPER meegaf ({bwbId, artikel, lid?, citeertitel?}). Weet de werkplek de
    # bepaling al – een open document, een item uit de werkvoorraad, een gekozen kandidaat – dan
    # hoeft niemand hem meer te zoeken: de supervisor doet geen LLM-call en de ophaal-agent draait
    # helemaal niet. Dat scheelt niet alleen calls; het verwijdert de gevaarlijkste faalmodus uit
    # die route, want een ophaal-agent die de verkeerde bepaling kiest levert werk op dat
    # brongetrouw én verkeerd is.
    opgegeven_doel: dict[str, str]
    # Het samenstellen van een werkgebied (activiteit 1, `agent/werkgebied_intake.py`): stap,
    # antwoorden en voorstellen. Bewust NIET in de per-beurt-reset: een tussenvraag laat de intake
    # staan, zodat het open kaartje daarna nog werkt.
    intake: dict[str, Any]
    # De klik op een kaartje van deze beurt; per beurt gereset.
    intake_actie: dict[str, Any]
    # "aanvullen" als de supervisor het dossier van het werkgebied liet aanvullen (taak `aanvullen` of de
    # actie `dossier_aanvullen`): de werkgebied-worker begint dan een aanvul-intake. Per beurt gereset.
    intake_modus: str
    # De tekst waarop deze annotatiebeurt draait: de niet-lege bronsegmenten van de snapshot,
    # samengevoegd (`bronmodel.CorpusMap`). Eén ophaalactie, en alles daarna leest deze tekst.
    corpus: str
    # "opnieuw" = de jurist vroeg expliciet om een nieuwe ronde op een al geannoteerde bepaling.
    hergebruik_modus: str
    # Wat er uit de gedeelde laag is hergebruikt (`bron_annotatie.controleer_hergebruik`): leden,
    # telling en of het volledig was. Leeg = niets hergebruikt.
    hergebruik: dict[str, Any]
    # De voorstellen (als dicts, `AnnotatieVoorstel`-vorm) die `annoteer` maakt en `emit` uitstuurt.
    voorstellen: list[dict[str, Any]]
    # Wat de analyse mat en besloot (ADR-001): meting, beslissingen, detectoren, overgeslagen
    # detectoren. Gaat als provenance mee in de `run`.
    analyse: dict[str, Any]
    # Wat de werkplek meestuurt over de bepaling/markering die in beeld staat. `modus == "advies"`
    # betekent: een vraag bij een bestaande annotatie, die niets mag wijzigen.
    modus: str
    context: dict[str, Any]
