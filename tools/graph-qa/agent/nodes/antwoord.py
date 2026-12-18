"""De antwoord-keten: agent ⇄ tools → verify → (correct) → finalize.

De weg die een gewone vraag aflegt. `verify` toetst de grounding deterministisch — geen tweede
LLM-oordeel — en `correct` krijgt hoogstens één corrigerende poging. `finalize` verzamelt de
bronnen uit de tool-trace, nooit uit de prozatekst van het model.
"""
from __future__ import annotations

import re

from dataclasses import replace

import json
import logging
from collections import Counter
from typing import Any
from uuid import uuid4

from bronmodel.antwoord import NIET_GETOETST, Antwoord, antwoord_tekst
from bronmodel.connectors import CONNECTORS
from langgraph.config import get_stream_writer

from ..beurtmeting import tel_sjabloon
from ..berichten import (CORRECTIE, _parse_final, _schoon_messages, _trim_messages, beurt_start,
                         eerste_deel_ingekort, hervatting_van, met_beurtcontext, toolresultaten, venster_telling)
from ..bronregister import bij, controletrace
from ..focus import genoemd_in_antwoord, na_antwoord
from ..gelezen import STEUN_MELDING, getoonde_tekst
from ..grounding import alleen_gelezen_extern, alleen_gelezen_wettekst, check_grounding, curate_sources, herstel_citaten, live_niet_letterlijk
from ..narratie import _grounding_melding, _stap, _toolregel, ronde_in_denk, zonder_aanloop
from ..spoorbronnen import weigerregel
from ..overzicht import bronrijen as overzicht_bronrijen
from ..sjablonen import EXTERN, SJABLONEN, Onvulbaar, sjabloon_uit_tekst
from ..sjablonen import vul as sjabloon_vul
from ..sjablonen.extern import MAX_LIJST, MAX_STUKKEN as MAX_EXTERN, VELD as EXTERN_VELD
from .overzicht import TOOL as OVERZICHT_TOOL
from .sjabloon import vul_aanroep
from ..provenance import alleen_genoemde_regelingen, collect_sources, regel_bronnen
from ..beweringen import regelingen_genoemd
from ..buiten_graaf import _graafnamen
from ..regelingnamen import met_regelingnamen
from ..peildatum import met_leemte
from ..regelingstand import met_rang
from ..resultaat import is_fout
from ..agentvorm import CENTRAAL, CENTRAAL_BREED, STANDAARD as DEFAULT_SPECIALIST, agent_van
from ..overdracht import OVERDRACHT, VERWIJZING, geladen_tools
from ..state import State
from ..uitstel import UITGESTELD, opdracht as uitstel_opdracht
from ..subagent import RAPPORT_ONTBREEKT, open_aanbod, open_vraag, stukkengrens, vraagkaart, zonder_rapport
from ..bronstand import prompt_blok as bronstand_blok
from ..anker import blok as anker_blok
from ..contenttoets import contenttoets_zonder, kennisbank_toets
from ..documenten import beurtcontext_blok, kennisbank_blok, met_beeldverwijzing, met_paginabeelden, prompt_regel
from ..bronstand import eigen as bronstand_eigen, waar as bronstand_waar
from ..tool_execution import execute_tool
from ..tools.annotatie_tools import ANNOTATIE_TOOL_NAMEN, begrens_antwoord
from ..tools.begrip_tools import alleen_begrippen_gezocht, begrens_begrippen_antwoord
from .context import Bouw

logger = logging.getLogger("graph_qa.orchestrator")
# Dezelfde logger als `beurt_meting` (`agent/beurtmeting.py`): de metingen per beurt staan bij elkaar.
_beurtlog = logging.getLogger("graph_qa.beurt")

#: Tools waarmee de agent de weg zoekt: wat ze teruggeven draagt een sjabloonantwoord niet.
_OPZOEKTOOLS = frozenset({"list_regelingen"})

GEWEIGERD = "Op deze vraag kan ik geen antwoord geven: het model weigerde hem te beantwoorden. Stel de vraag eventueel anders."
AFGEKAPT_ZONDER_TEKST = "Ik kon deze vraag niet afronden: het antwoord paste niet in één beurt. Stel de vraag gerichter."


def _slot_uit_code(state: State, tekst: str, **extra: Any) -> dict[str, Any]:
    """Een beurt die de code afsluit met een vaste tekst, zonder modelronde."""
    return {"messages": [{"role": "assistant", "content": [{"type": "text", "text": tekst}]}],
            "pending_tools": [], "turns": state.get("turns", 0) + 1, "afgekapt": False, "sjabloon_nu": False,
            "corrected": True, "sjabloon_gevraagd": True, "answer": tekst, **extra}


def _vroeg_slot(b: Bouw, state: State) -> dict[str, Any] | None:
    """De gevallen waarin de code de beurt afsluit vóór een modelronde; None als het model aan de beurt is."""
    if voorbij_laatste(b, state):
        # Een subagent na zijn laatste ronde, of over zijn rondegrens of plafond (een geweigerd rapport in de laatste
        # ronde): geen modelronde meer, de code sluit af met wat hij las (meting bundel 115: elk kind 9 aanroepen).
        return _slot_uit_code(state, SUBAGENT_AFGESLOTEN, afgesloten=True)
    if not state.get("opdracht") and (tekst := zonder_rapport(state.get("subagenten") or [])):
        # Geen subagent gaf een rapport (de code sloot af, of hij rondde niet af): de beurt eindigt met tekst uit code,
        # wat er gelezen is en een vraag om het kleiner te maken. Geen modelronde: die schreef samenvattingen die nergens
        # op rustten (meting bundel 117, D01: zeven, geen enkele klopte, en toch *gegrond*).
        return _slot_uit_code(state, tekst)
    if not state.get("opdracht") and open_vraag(state.get("subagenten") or []):
        # Een subagent wacht op een antwoord van de jurist (ADR-016 §A4): de beurt eindigt met zijn vraag als kaart
        # (`finalize_node`), en daarvoor alleen een zin uit code. Een antwoord van de centrale agent had geen gelezen
        # stukken onder zich (meting bundel 116, D01: samenvattingen van uitspraken die niemand las, toch *gegrond*).
        return _slot_uit_code(state, VRAAG_VAN_SUBAGENT)
    return None


def _variabele_context(b: Bouw, state: State, extern_aan: bool) -> str:
    """De context van deze beurt: wat per beurt verschilt en dus na het cachepunt staat."""
    variabel = ""
    if state.get("plan"):
        variabel += f"AANPAK (door jou gepland):\n{state['plan']}"
    if state.get("rapporten"):
        # Na een klik op een vraagkaart van een subagent (ADR-016 §A4): het rapport dat de code ophaalde, met de kop die
        # zegt dat het een gegeven is. Alleen dan: zonder rapporten is het verzoek byte-gelijk.
        variabel += state["rapporten"]
    variabel += b.memory_context(state)
    variabel += b.advies_context(state)
    if state.get("specialist") in ("centraal", "centraal_breed"):
        # Een open vraagkaart van het werkgebied: de centrale agent leest hem hier, en beantwoordt hem met
        # `beantwoord_kaart` (de supervisor leest dezelfde kaart in zijn eigen prompt).
        from ..overdracht import open_kaartje

        variabel += open_kaartje(state)
        # De ankerstap (X2a, `agent/anker.py`): wat de vraag letterlijk noemt, met id, label en toestand; zonder leeg.
        variabel += anker_blok(state.get("ankers"))
        # De bijlagen van het gesprek (ADR-019): id, titel, omvang, nooit de inhoud; zonder bijlage leeg.
        variabel += beurtcontext_blok(state.get("bijlagen"))
        # De kennisbank (5f): één regel met de omvang; zonder stukken leeg.
        variabel += kennisbank_blok(state.get("kennisbank"))
    elif state.get("specialist") == "contenttoets":
        # De kennisbank als tweede bron van de toets (plan contenttoets-bronnen, P1); zonder stukken leeg.
        variabel += kennisbank_toets(state.get("kennisbank"))
    # Welke bronnen naast de wet aanstaan, en waarom niet (ADR-013): na het cachepunt, want het verschilt per beurt.
    variabel += bronstand_blok(state.get("bronstand") or {}, state.get("zelfstandige_vraag") or state.get("question", ""))
    if extern_aan:
        # Vóór deze regel zei de rol "antwoord gewoon in tekst" bij elke vraag die om meer gaat dan de wettekst, en vroeg
        # de code daarna alsnog om het sjabloon: elk antwoord na een vondst werd twee keer geschreven (iteratie
        # wetgeving_live ronde 4: ~20–25k tokens per vraag, bij alle connectors).
        variabel += AFRONDEN_EXTERN.format(extern=EXTERN)
        if state.get("bijlagen") and state.get("specialist") in ("centraal", "centraal_breed"):
            # Anders gaat de regel hierboven voor die over eigen documenten (ADR-019, nameting 2 dec 2026).
            from ..documenten import AFRONDEN_DOCUMENT

            variabel += AFRONDEN_DOCUMENT
    return variabel


def _modelverzoek(b: Bouw, state: State, historie: list[dict[str, Any]], stabiel: str, variabel: str):
    """Wat de modelronde krijgt: (systeem, venster, cachepunten op de berichten, meetkader, reden van een laatste ronde)."""
    # Historie begrenzen (tegen onbegrensde promptgroei in een lange sessie); state blijft heel.
    venster = _trim_messages(historie, b.settings.max_history_chars, state.get("question", ""))
    telling = venster_telling(historie, venster)
    if state.get("opdracht"):
        # Een hervatte subagent: van wat het eerste deel las, alleen de tekst die zijn eerste rapport noemt (bundel 120).
        from bronmodel.connectors import leestools

        venster = eerste_deel_ingekort(venster, state.get("question", "") or "", leestools())
    # Voor de contextweergave: waar deze beurt begint, wat het venster van de historie overliet en waar het begint op te
    # ruimen. Het gaat met de rol naar de meter (`llm_stap`, `kader`), niet naar het model.
    meetkader: dict[str, Any] = {"beurt_start": beurt_start(venster, state.get("question", "")), "venster_telling": telling,
                 "historiegrens_tekens": b.settings.max_history_chars}
    if state.get("opdracht"):
        # Een subagent (ADR-016 §A3): zijn eerste bericht is de opdracht van de centrale agent (categorie `opdracht`).
        meetkader["opdracht"] = True
    if not state.get("turns"):
        # E6-C1: hoe vaak valt er gesprek uit het venster? Eén regel per beurt, zonder inhoud.
        _beurtlog.info("venster", extra={
            "categorie": "functioneel",
            "run_id": state.get("run_id", "") or "",
            "chat_session_id": state.get("gesprek_id", "") or "",
            **telling,
            "register_items": len(state.get("bronregister") or []),
        })
    # De context van deze beurt staat ná de historie, als eerste blok van de vraag (`met_beurtcontext`): dan leest de
    # prompt-cache de historie van de vorige beurt in plaats van haar opnieuw te schrijven.
    berichtpunten: tuple[int, ...]
    if state.get("beurtcontext_plek") == "systeem":
        # De meetvlag van ADR-015: de vorm van vóór, het variabele deel in de systeemprompt en geen cachepunten op de
        # berichten. Alleen om beide vormen op dezelfde code te vergelijken.
        systeem, berichtpunten = [stabiel, variabel], ()
    else:
        venster, berichtpunten = met_beurtcontext(venster, state.get("question", ""), variabel)
        systeem = [stabiel]
    laatste = laatste_ronde(b, state)
    if laatste:
        # Een subagent in zijn laatste ronde (de rondegrens of het tokenplafond, ADR-016 §A2): de code zegt het, als tekst
        # achter de toolresultaten in het laatste bericht. Dat staat na de cachepunten, dus het voorvoegsel blijft gelijk;
        # de tools beperken of `tool_choice` zouden de cache breken of op de nieuwste modellen een 400 geven.
        venster = met_laatste_ronde(venster, laatste)
    elif laatste_beurtronde(b, state):
        # De laatste ronde van de beurt zelf (`max_turns`): de code zegt het, zoals bij een subagent. Zonder deze melding
        # vroeg het model nog een tool, die het vangnet hieronder liet vallen, en werd zijn tussenzin het antwoord
        # (acceptatie 24 nov 2026, 20 rondes: "Laat me de overige halen.").
        venster = met_laatste_ronde(venster, "rondegrens", tekst=AFRONDEN_OP_DE_GRENS)
    if state.get("bijlagen"):
        # Een paginabeeld dat deze beurt bekeek, gaat als beeld mee; een uit een eerdere beurt als tekstregel (ADR-019
        # fase 6). Zonder verwijzing blijft het verzoek byte-gelijk.
        from ..tool_execution import document_port
        from ..tools.document_tools import beeld_van

        poort = document_port(b, state)
        venster = met_paginabeelden(venster, meetkader["beurt_start"], lambda doc, p: beeld_van(poort, doc, p))
    return systeem, venster, berichtpunten, meetkader, laatste


def _aanroepen(state: State, final: Any, sjablonen: Any, agent: Any):
    """De tool-aanroepen en tekst van de modelronde, na de regels voor sjablonen, overdracht, weigering en afkappen:
    (tool_uses, text_parts, sjabloontelling, afgekapt)."""
    tool_uses, text_parts = _parse_final(final)
    telling: dict[str, Any] = {}
    if not tool_uses and sjablonen and (aanroep := sjabloon_uit_tekst(text_parts, sjablonen)):
        logger.warning("sjabloon als tekst", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""), "sjabloon": aanroep["name"]})
        tool_uses, text_parts = [aanroep], []
        telling = tel_sjabloon(state, "als_tekst")
    # Een sjabloon rondt af en komt als laatste. Staat hij naast graaftools, dan voert `tools_node` eerst die uit en vult
    # daarna het sjabloon met wat ze opleverden. Eerst viel het sjabloon hier weg en schreef het model het de volgende
    # ronde helemaal opnieuw (~2.000 uitvoertokens); alleen één sjabloon per ronde, het eerste.
    sjabloonaanroepen = [t for t in tool_uses if t["name"] in SJABLONEN]
    if sjabloonaanroepen and len(tool_uses) > 1:
        tool_uses = [t for t in tool_uses if t["name"] not in SJABLONEN] + sjabloonaanroepen[:1]
        telling = tel_sjabloon({**state, **telling}, "uitgesteld")

    # Een overdrachtstool van de agent (ADR-016 §A1) geeft de beurt aan een route in code: alleen die ene aanroep blijft.
    if eigen := [t for t in tool_uses if t["name"] in agent.eigen_tools]:
        tool_uses = eigen[:1]

    stopreden = getattr(final, "stop_reason", "") or ""
    afgekapt = stopreden == "max_tokens"
    if stopreden == "refusal":
        logger.warning("model weigerde te antwoorden", extra={"categorie": "functioneel", "run_id": state.get("run_id", "")})
        tool_uses, text_parts = [], [GEWEIGERD]
    elif afgekapt:
        # Het laatste blok is halverwege afgebroken: een tool-aanroep daarin heeft halve argumenten, en een aanroep
        # zonder resultaat breekt de volgende beurt. Wat er aan tekst staat blijft, met een zichtbare melding.
        logger.warning("antwoord afgekapt op max_tokens", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""),
                                                                 "tool_aanroepen": len(tool_uses)})
        tool_uses = []
        if not any(p and p.strip() for p in text_parts):
            text_parts = [AFGEKAPT_ZONDER_TEKST]
    return tool_uses, text_parts, telling, afgekapt


def _binnen_de_grens(b: Bouw, state: State, tool_uses: list[dict[str, Any]], text_parts: list[str], laatste: str):
    """Het max_turns-vangnet en de laatste ronde van een subagent: (tool_uses, text_parts, afgesloten).

    Op de laatste toegestane beurt geen openstaande tool_use persisteren. Anders belandt er een assistant(tool_use)
    zónder tool_result in de checkpointer (orphan → de volgende beurt in dezelfde conversatie crasht op Anthropic 400)
    én blijft het antwoord leeg. Laat de tools dan vallen en lever een net eind-antwoord (desnoods een korte melding).
    Een sjabloon mag de laatste beurt nog afronden, maar een sjabloon dat onvulbaar blijft mag er niet voorbij."""
    grens = max_rondes(b.settings, state)
    limiet = grens if tool_uses and tool_uses[0]["name"] in SJABLONEN else grens - 1
    afgesloten = False
    if laatste and not (tool_uses and tool_uses[0]["name"] in SJABLONEN):
        # De laatste ronde van een subagent, en hij rondde niet af met het rapport: de code sluit af. Het rapport naar de
        # ouder noemt dan wat hij las (`subagent.rapport_tekst`); een correctieronde komt er niet (`corrected`), want die
        # kostte een kind de hele beurt opnieuw (meting 14 nov 2026, D01).
        tool_uses, text_parts, afgesloten = [], [SUBAGENT_AFGESLOTEN], True
    if tool_uses and state.get("turns", 0) >= limiet:
        tool_uses = []
        if not any(p and p.strip() for p in text_parts):
            text_parts = [
                "Ik kon deze vraag niet binnen de beurtlimiet afronden; stel 'm eventueel gerichter."
            ]
    return tool_uses, text_parts, afgesloten


def _als_aanroep(upd: dict[str, Any], state: State, aanroep: dict[str, Any]) -> dict[str, Any]:
    """De ronde wordt één sjabloonaanroep die de code zelf opstelde (een omzetting): geen modelronde meer."""
    upd["messages"] = [{"role": "assistant", "content": [
        {"type": "tool_use", "id": aanroep["id"], "name": aanroep["name"], "input": aanroep["input"]}]}]
    upd["pending_tools"] = [aanroep]
    upd.update(tel_sjabloon({**state, **upd}, "omgezet"))
    return upd


def _lijst_in_tekst(state: State, upd: dict[str, Any], tekst: str, gevonden: dict[str, list[tuple[str, str]]],
                    sjablonen: Any, assistant_content: list[dict[str, Any]], spec_naam: str | None) -> dict[str, Any] | None:
    """Een lijst gevonden stukken in tekst: omzetten naar het sjabloon, of één keer om het sjabloon vragen. None als de
    tekst het antwoord blijft."""
    lijst = bool(gevonden) and heeft_lijst(tekst)
    if lijst and (omzetting := lijst_omzetten(tekst, gevonden, sjablonen, controletrace(state))) is not None:
        # Een lijst gevonden stukken in tekst zet de code zelf om naar het sjabloon: de stukken die de lijst noemt, met
        # de rest van de tekst als kort antwoord. Het herhaalverzoek kostte de hele context opnieuw en zette er soms
        # stukken bij die niet gevraagd waren (iteratie wetgeving_live ronde 5: I01 en I14 elk een ronde van ~25k, I12
        # 25 paragrafen en twee weigeringen, 213k).
        soort, aanroep = omzetting
        logger.info("lijst in tekst", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""),
                                             "specialist": spec_naam, "uitkomst": soort,
                                             "stukken": len((aanroep or {}).get("input", {}).get("stukken") or [])})
        if aanroep is not None:
            return _als_aanroep(upd, state, aanroep)
        lijst = False  # een opbouw of een lijst zonder stukken: de tekst is het antwoord
        upd.update(tel_sjabloon({**state, **upd}, "lijst_aangenomen"))
    if not lijst:
        return None
    # Eén keer per beurt: een lijst gevonden stukken in tekst mist de links, de zoekvraag en het totaal uit de code.
    # Alleen bij een lijst: tekst zonder lijst is een geldig antwoord, en een tweede ronde kostte de hele context
    # opnieuw. Het verzoek noemt de stukken die de lijst noemt, zodat er geen lijst bij komt die niet gevraagd is
    # (iteratie wetgeving_live ronde 4, I13 en I30: 25 en 17 artikelen onder een opbouw en een telling).
    genoemd = genoemde_stukken(tekst, gevonden)
    logger.info("sjabloon gevraagd", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""),
                                            "specialist": spec_naam, "zoektools": sorted(gevonden),
                                            "genoemd": len(genoemd)})
    upd["messages"] = [{"role": "assistant", "content": assistant_content},
                       {"role": "user", "content": sjabloon_gevraagd(sorted(gevonden), sorted(sjablonen), genoemd)}]
    upd.update(sjabloon_gevraagd=True, sjabloon_nu=True, **tel_sjabloon({**state, **upd}, "gevraagd"))
    return upd


def _ophalen_vragen(b: Bouw, state: State, upd: dict[str, Any], tekst: str,
                    assistant_content: list[dict[str, Any]]) -> dict[str, Any] | None:
    """De ophaalstap van een annotatie die niets ophaalde en geen doel gaf: één keer per beurt terug."""
    if state.get("specialist") != "annotatie" or state.get("ophalen_gevraagd") \
            or state.get("turns", 0) + 1 >= max_rondes(b.settings, state) or ophaal_uitkomst(state, tekst):
        return None
    # De ophaalstap van een annotatie haalde in deze beurt niets op en gaf geen doel: hij las in het gesprek dat de
    # bepaling al geannoteerd was (acceptatie 23 nov 2026, dezelfde opdracht twee keer: "Ongeldig BWB-id"). Het gesprek
    # is geen ophaling, en of er iets te hergebruiken is, toetst de keten zelf. Eén keer per beurt terug.
    logger.info("ophalen gevraagd", extra={"categorie": "functioneel", "run_id": state.get("run_id", "")})
    upd["messages"] = [{"role": "assistant", "content": assistant_content or [{"type": "text", "text": "…"}]},
                       {"role": "user", "content": OPHALEN_GEVRAAGD}]
    upd.update(ophalen_gevraagd=True, ophalen_nu=True)
    return upd


def _regels_omzetten(state: State, upd: dict[str, Any], tekst: str, sjablonen: Any) -> dict[str, Any] | None:
    """De leesroute voor afleidingsregels: de tekst wordt het korte antwoord van `antwoord_regels`."""
    if not state.get("regels_lezen") or "antwoord_regels" not in sjablonen or state.get("corrected"):
        return None
    # De leesroute voor afleidingsregels (laatste meting na #1797: `sjabloon.gemist` in beide runs): de tekst wordt
    # het korte antwoord van `antwoord_regels`, en de code zet de regels erbij uit de api. Geen modelronde.
    from ..sjablonen.regels import omzetting as regel_omzetting
    if (aanroep := regel_omzetting(zonder_aanloop(tekst)[0], controletrace(state))) is None:
        return None
    logger.info("regelantwoord omgezet", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""),
                                                "regels": len(aanroep["input"]["regels"])})
    return _als_aanroep(upd, state, aanroep)


def _begrensd(state: State, antwoord: str) -> str:
    """Het antwoord van een leesroute (annotaties of begrippen), begrensd tot wat de tools vonden."""
    if state.get("annotaties_lezen"):
        begrensd = begrens_antwoord(antwoord, state.get("source_trace", []))
        if begrensd != antwoord:
            # Wél melden, anders gebeurt dit volledig stil: in de logs staat dan alleen
            # "antwoord klaar". NIET in `messages` schrijven – die historie gaat via de
            # checkpointer mee naar de volgende beurt, en dan leest het model zijn eigen
            # "ik kon niet raadplegen" als vaststaand feit en probeert het niet opnieuw.
            logger.warning(
                "leesroute: antwoord begrensd",
                extra={"categorie": "functioneel", "run_id": state.get("run_id", ""),
                       "annotatietools": sum(1 for naam, _ in state.get("source_trace", [])
                                             if naam in ANNOTATIE_TOOL_NAMEN)},
            )
        return begrensd
    if state.get("begrippen_lezen") or alleen_begrippen_gezocht(state.get("source_trace", [])):
        begrensd = begrens_begrippen_antwoord(antwoord, state.get("source_trace", []))
        if begrensd != antwoord:
            logger.warning("leesroute begrippen: antwoord begrensd",
                           extra={"categorie": "functioneel", "run_id": state.get("run_id", "")})
        return begrensd
    return antwoord


def _eindantwoord(writer: Any, state: State, upd: dict[str, Any], text_parts: list[str],
                  assistant_content: list[dict[str, Any]], gevonden: dict[str, list[tuple[str, str]]],
                  sjablonen: Any, spec_naam: str | None) -> dict[str, Any]:
    """De tool-loze beurt is het eindantwoord. Het gaat de state in en pas in `finalize_node` naar de jurist: `verify`
    kan het nog afkeuren."""
    if gevonden and not (upd.get("sjabloon_telling") or {}).get("lijst_aangenomen"):
        logger.info("tekst zonder lijst aangenomen", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""),
                                                            "specialist": spec_naam, "zoektools": sorted(gevonden)})
        upd.update(tel_sjabloon({**state, **upd}, "tekst_zonder_lijst"))
    elif sjablonen and not state.get("corrected"):
        logger.info("sjabloon gemist", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""), "specialist": spec_naam})
        upd.update(tel_sjabloon({**state, **upd}, "gemist"))
    antwoord = _begrensd(state, "\n\n".join(p for p in text_parts if p))
    # Vóór de controle: een bijna-letterlijk citaat (hoofdletter, punt binnen de aanhalingstekens)
    # wordt de brontekst. Anders volgde er een volledige correctieronde voor een afwijking die
    # mechanisch te herstellen is.
    antwoord, hersteld = herstel_citaten(antwoord, controletrace(state))
    # Een eigen kanttekening als blokcitaat ("> Let op: …") lijkt een citaat uit de bron (ronde 6, I28): de vorm valt weg,
    # de tekst blijft. Ook in de historie, zodat een vervolgbeurt hem niet als citaat leest.
    antwoord, ontcitaat = kanttekening_als_tekst(antwoord, controletrace(state))
    # Procestaal boven een scheidingslijn ("Nu heb ik … Ik kan het antwoord nu opbouwen. ---") is geen antwoord
    # (nameting #1274, K07): ze gaat naar het denkproces, niet naar de jurist en niet de historie in.
    antwoord, aanloop = zonder_aanloop(antwoord)
    if aanloop:
        writer({"type": "reason", "content": aanloop + "\n\n"})
    if ontcitaat:
        logger.info("blokcitaat zonder bron als tekst", extra={"categorie": "functioneel",
                                                               "run_id": state.get("run_id", ""), "aantal": ontcitaat})
    if hersteld:
        _stap(writer, "Controle", f"{len(hersteld)} citaat letterlijk gemaakt naar de bron"
              if len(hersteld) == 1 else f"{len(hersteld)} citaten letterlijk gemaakt naar de bron")
    if hersteld or ontcitaat or aanloop:
        # Ook in de historie: de volgende beurt bouwt voort op het herstelde antwoord.
        assistant_content = [{**blok, "text": zonder_aanloop(kanttekening_als_tekst(
                                 herstel_citaten(blok["text"], controletrace(state))[0], controletrace(state))[0])[0]}
                             if blok.get("type") == "text" else blok for blok in assistant_content]
        upd["messages"] = [{"role": "assistant", "content": assistant_content}]
    upd["answer"] = antwoord
    return upd


def agent_node(b: Bouw, state: State) -> dict[str, Any]:
    writer = get_stream_writer()
    if (slot := _vroeg_slot(b, state)) is not None:
        return slot
    # Alleen bij de eerste beurt: daarna is elke ronde al herkenbaar aan de graafbevragingen, en
    # zou dit bij elke tool-lus opnieuw voorbijkomen.
    # Niet bij de centrale agent en niet bij een subagent: hun ingang zei al wat Lex doet ("bekijkt de vraag", "werkt als
    # subagent"), en welke bronnen hij gebruikt, zeggen de toolstappen (ADR-016 §A7: twee "zoekt"-regels vóór de eerste tool).
    # De agent van deze beurt (ADR-016): het profiel bepaalt de systeemtekst, de tools, de sjablonen, het model en de
    # rol, en de agent doet de modelaanroep. ADR-013: staat er een connector aan die het profiel noemt, dan krijgt elk
    # sjabloon het veld voor bronnen naast de wet (het subsjabloon) en is er het eigen sjabloon `antwoord_extern`.
    agent = agent_van(state)
    # De regel noemt alleen de bronnen die déze agent kan gebruiken: de connectors die aanstaan én in zijn profiel staan,
    # en zonder zo'n connector geen regel (de toolstappen zeggen dan waar hij kijkt). Eerst stonden alle aangezette
    # bronnen erin, ook bij de ophaal-agent van de annotatieroute die alleen de wetgeving leest (acceptatie 24 nov 2026).
    if (not state.get("turns") and state.get("specialist") not in (CENTRAAL, CENTRAAL_BREED) and not state.get("opdracht")
            and (eigen := bronstand_eigen(state.get("bronstand"), agent.profiel.connectors))):
        _stap(writer, "Lex", f"zoekt in {bronstand_waar(eigen)}", route=state.get("specialist") or DEFAULT_SPECIALIST)
    # De annotatie-route draait de agent⇄tools-lus als OPHAAL-agent (retrieval-specialist): hij
    # vindt de exacte bepaling. De JAS-annotatie gebeurt daarna in annoteer_node (pure LLM-call).
    spec_naam = "retrieval" if state.get("specialist") == "annotatie" else state.get("specialist")
    extern_aan = bool(agent.extern(state.get("bronstand")))
    sjablonen = agent.sjablonen(state.get("bronstand"))
    variabel = _variabele_context(b, state, extern_aan)

    # De annotatie-worker produceert JSON, geen leesbaar antwoord – díe narratie tonen we niet
    # (annoteer_node emit straks een korte samenvatting).
    narratie_tonen = state.get("specialist") != "annotatie"
    historie = _schoon_messages(state["messages"])
    # De normhiërarchie voor eigen documenten (ADR-019 D4): in het voorvoegsel van de centrale agent als de straat
    # documenten aanbiedt, los van de bijlagen, dus byte-gelijk met en zonder bijlage (ADR-015).
    stabiel = agent.systeemtekst + prompt_regel(b.settings, getattr(agent, "naam", ""))
    systeem, venster, berichtpunten, meetkader, laatste = _modelverzoek(b, state, historie, stabiel, variabel)
    final = agent.ronde(b.llm, b.settings, systeem=systeem, berichten=venster, berichtpunten=berichtpunten,
                        bronnen=state.get("bronnen"), bronstand=state.get("bronstand"), kader=meetkader,
                        werkgebied=bool(state.get("werkgebied_id")),
                        uitgesteld=state.get("tools_laden") == VERWIJZING, zonder=contenttoets_zonder(state))

    tool_uses, text_parts, telling, afgekapt = _aanroepen(state, final, sjablonen, agent)
    tool_uses, text_parts, afgesloten = _binnen_de_grens(b, state, tool_uses, text_parts, laatste)

    # Een ronde die afrondt met een sjabloon is het antwoord, geen narratie: wat het model ernaast schreef, zegt het
    # sjabloon opnieuw. Het gaat niet naar het denkproces en niet de historie in (die krijgt de tekst van het sjabloon,
    # `sjabloon_node`); de telling meet hoeveel het model er toch schreef (acceptatie K17: ~1.500 tekens).
    if any(t["name"] in SJABLONEN for t in tool_uses):
        if ernaast := sum(len(p) for p in text_parts if p and p.strip()):
            telling = tel_sjabloon({**state, **telling}, "tekst_ernaast", aantal=ernaast)
        text_parts = []

    if narratie_tonen:
        ronde_in_denk(writer, tool_uses, text_parts, state.get("turns", 0), afronden=SJABLONEN)

    assistant_content: list[dict[str, Any]] = [{"type": "text", "text": p} for p in text_parts if p and p.strip()]
    assistant_content += [
        {"type": "tool_use", "id": t["id"], "name": t["name"], "input": t["input"]}
        for t in tool_uses
    ]

    upd: dict[str, Any] = {
        "messages": [{"role": "assistant", "content": assistant_content}],  # delta (append-reducer)
        "pending_tools": tool_uses,
        "turns": state.get("turns", 0) + 1,
        "afgekapt": afgekapt,
    }
    if afgesloten:
        upd.update(corrected=True, sjabloon_gevraagd=True, afgesloten=True)
    if laatste:
        upd["laatste_gehad"] = True
    upd["sjabloon_nu"] = False
    upd["ophalen_nu"] = False
    upd.update(telling)
    if eerder := _eerder_gelezen(state, historie):
        upd["source_trace"] = [*eerder, *(state.get("source_trace") or [])]
    gevonden = _gevonden_zonder_sjabloon(b, state) if not tool_uses and sjablonen else {}
    tekst = "\n\n".join(p for p in text_parts if p)
    if (klaar := _lijst_in_tekst(state, upd, tekst, gevonden, sjablonen, assistant_content, spec_naam)) is not None:
        return klaar
    if tool_uses:
        return upd
    if (klaar := _ophalen_vragen(b, state, upd, tekst, assistant_content)) is not None:
        return klaar
    if (klaar := _regels_omzetten(state, upd, tekst, sjablonen)) is not None:
        return klaar
    return _eindantwoord(writer, state, upd, text_parts, assistant_content, gevonden, sjablonen, spec_naam)

#: Het afronden als er een bron naast de wet aanstaat; in de context van de beurt (`met_beurtcontext`), na de historie.
AFRONDEN_EXTERN = (
    "\n\nAFRONDEN MET EEN BRON NAAST DE WET: vond of las je in deze beurt iets met een tool van zo'n bron, dan schrijf "
    "je geen antwoord in tekst maar rond je af met een sjabloontool, ook als de vraag om uitleg, een telling of een "
    "opbouw gaat. Dit gaat voor 'antwoord in tekst' hierboven. Gaat de vraag alleen over zo'n bron, gebruik dan "
    "{extern}, zet je uitleg in kort_antwoord en wat elk stuk zegt in 'kern' bij dat stuk. Vul 'stukken' alleen als de vraag om een lijst stukken vraagt (welke, "
    "de nieuwste, alle …); bij een telling, een opbouw of een uitleg blijft 'stukken' leeg en noem je het totaal in je "
    "eigen woorden. Heb je dan ook geen passage aan te wijzen, antwoord dan in tekst: een sjabloon zonder stuk en "
    "zonder passage is niet te vullen.")

#: Wat de agent hoort als hij na een vondst van een bronconnector een lijst in tekst schreef (`_gevonden_zonder_sjabloon`).
SJABLOON_GEVRAAGD = ("Je antwoordde met een lijst in tekst, terwijl deze beurt stukken vond of las met {tools}. Roep het "
                     "sjabloon aan ({sjablonen}) met je uitleg in het korte antwoord; herhaal de lijst niet in tekst. "
                     "{stukken} Een gelezen passage die je citeert, wijs je aan in 'extern'.")
_STUKKEN_GENOEMD = "Zet in 'stukken' de stukken die je lijst noemt, en geen andere: {ids}."
_STUKKEN_ONBEKEND = ("Zet in 'stukken' alleen de stukken die je lijst noemt; noemt je lijst geen gevonden stukken, laat "
                     "'stukken' dan leeg.")


#: De vraag aan de ophaalstap van een annotatie die niets ophaalde en geen doel gaf.
OPHALEN_GEVRAAGD = (
    "Je haalde in deze beurt niets op en gaf geen doel. Wat het gesprek zegt over een eerdere annotatie, is geen "
    "ophaling: of de bepaling al geannoteerd is en wat er te hergebruiken valt, toetst de annotatieketen zelf. Haal de "
    "bepaling die de vraag noemt nu op met een tool, en geef daarna alleen de JSON met het doel.")


def ophaal_uitkomst(state: State, tekst: str) -> bool:
    """Heeft de ophaalstap van een annotatie in deze beurt iets opgeleverd waarmee de keten verder kan: een opgehaalde
    bepaling, of in zijn JSON een doel, kandidaten of meer artikelen? Een meegegeven doel telt ook."""
    from ..doel import _deze_beurt, _doel_uit_json, _doel_uit_toolcalls, _heeft_opgegeven_doel, _kandidaten_uit_json

    if _heeft_opgegeven_doel(state) or _doel_uit_toolcalls(_deze_beurt(state)).get("bwbId"):
        return True
    doel = _doel_uit_json(tekst)
    if doel.get("bwbId") or doel.get("bron_iri") or _kandidaten_uit_json(tekst):
        return True
    s, e = tekst.find("{"), tekst.rfind("}")
    return s != -1 and e > s and '"meerdere"' in tekst[s:e + 1]


def sjabloon_gevraagd(tools: list[str], sjablonen: list[str], genoemd: list[str]) -> str:
    stukken = _STUKKEN_GENOEMD.format(ids=", ".join(genoemd)) if genoemd else _STUKKEN_ONBEKEND
    return SJABLOON_GEVRAAGD.format(tools=", ".join(tools), sjablonen=", ".join(sjablonen), stukken=stukken)


#: Een regel van een opsomming of een tabel in markdown.
_LIJSTREGEL = re.compile(r"^[^\S\n]*+(?:[-*•]\s+|\d++[.)]\s+|(?:\|.*\|\s*$))", re.M)


def heeft_lijst(tekst: str) -> bool:
    """Draagt de tekst een opsomming of tabel (twee regels of meer)? Dan mist hij wat de code bij een lijst toont: de
    link, de zoekvraag en het totaal."""
    return len(_LIJSTREGEL.findall(tekst or "")) >= 2


_BLOKCITAAT = re.compile(r"(?:^[ \t]*>.*(?:\n|$))+", re.MULTILINE)


def kanttekening_als_tekst(tekst: str, trace: Any) -> tuple[str, int]:
    """Een blokcitaat ("> …") dat niet letterlijk in het opgehaalde staat, wordt gewone tekst: de vorm zegt "uit de bron",
    en een eigen kanttekening als citaat kwam als `onbevestigd` door de controle (wetgeving_live ronde 6, I28: "> Let op:
    artikel 33 IW 1990 ziet op …"). Een echt blokcitaat blijft staan. Geeft de tekst en het aantal omgezette blokken."""
    from ..annotatie import _normaliseer, komt_letterlijk_voor
    from ..grounding import citaat_corpus

    if ">" not in (tekst or ""):
        return tekst, 0
    # Per waarde (`citaat_corpus`): een blok dat twee bepalingen aan elkaar plakt, is geen citaat uit de bron. Met de
    # afgeleide tools, zoals altijd hier: een fragment van een markering is tekst uit de bron.
    bron = _normaliseer(citaat_corpus(trace, afgeleid=True))
    omgezet = 0

    def vervang(m: re.Match[str]) -> str:
        nonlocal omgezet
        blok = m.group(0)
        regels = [re.sub(r"^[ \t]*>[ \t]?", "", r) for r in blok.splitlines()]
        passage = " ".join(regels).strip().strip('"„”“')
        if not passage or komt_letterlijk_voor(bron, passage):
            return blok
        omgezet += 1
        return "\n".join(regels) + ("\n" if blok.endswith("\n") else "")

    return _BLOKCITAAT.sub(vervang, tekst), omgezet


def _kern(label: str) -> str:
    """Het nummer van een stuk uit zijn label: het label vanaf het eerste cijfer ("Artikel 19a" → "19a", "Stb. 2010, 176"
    → "2010, 176", "Kamerstukken 34273, nr. 7" → "34273, nr. 7"). Uit het label, niet uit een vaste vorm, dus voor elke
    connector; leeg als het label geen cijfer draagt."""
    m = re.search(r"\d", label or "")
    return label[m.start():].strip().lower() if m else ""


_OPMAAK = re.compile(r"[*_`§]+")
#: Een kern die alleen een kort nummer is ("4", "19a"): aan het begin van een opsomming even goed een telling.
_KAAL = re.compile(r"\d{1,4}[a-z]{0,3}")


def _begin_van(regel: str) -> str:
    """Waar een lijstregel mee begint: de eerste cel van een tabelrij, of de tekst na het opsommingsteken, zonder opmaak
    ("| **19a** | …" → "19a", "- § 22a Aangifte…" → "22a aangifte…")."""
    r = regel.strip()
    if r.startswith("|"):
        r = r.strip("|").split("|", 1)[0]
    else:
        r = re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", r)
    r = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", r)  # een link: alleen de tekst
    return " ".join(_OPMAAK.sub("", r).split()).lower()


def _noemt(regel: str, paren: list[tuple[str, str]], kernen: dict[str, str]) -> list[str]:
    """De ids die één lijstregel noemt: bij id of label als heel woord, of met haar begin gelijk aan de kern van een label
    die bij één stuk uit de trace hoort (een tabel met kale nummers, wetgeving_live ronde 6, I14: "**19a**")."""
    laag, begin = regel.lower(), _begin_van(regel)
    uit = [ident for ident, label in paren
           if any(n and re.search(rf"(?<!\w){re.escape(n.lower())}(?!\w)", laag) for n in (ident, label))]
    labels = dict(paren)
    for kern, ident in kernen.items():
        if ident in uit or not (begin == kern or re.match(rf"{re.escape(kern)}(?![\w])", begin)):
            continue
        # Een kort kaal nummer aan het begin van een opsomming is vaak een telling ("- **4** nog niet in werking", ronde 7,
        # I30). Dat telt alleen als de regel precies dat nummer is (een tabelcel) of ook het voorvoegsel van het label draagt
        # ("§ 22a …", "Artikel 19a …"); een kern met meer dan een nummer ("2010, 176") is onderscheidend genoeg.
        label = labels.get(ident) or ""
        voor = label[: len(label) - len(kern)].strip().lower()
        if begin != kern and _KAAL.fullmatch(kern) and not (voor and voor in laag):
            continue
        uit.append(ident)
    return uit


def _lijstregels(tekst: str) -> list[str]:
    """De regels van opsommingen en tabellen, zonder de scheidingsregel van een tabel."""
    return [r for r in (tekst or "").splitlines() if _LIJSTREGEL.match(r) and not re.fullmatch(r"\s*\|[\s|:-]*\|\s*", r)]


def genoemde_stukken(tekst: str, gevonden: dict[str, list[tuple[str, str]]]) -> list[str]:
    """De ids van de gevonden of gelezen stukken die de lijst in de tekst noemt, in de volgorde van de trace. Alleen de
    lijstregels tellen, niet de lopende tekst: "van artikel 1 tot en met artikel 86" is geen lijst, en een opsomming van
    statussen noemt geen stuk (ronde 6, I30). Een label telt als heel woord ("Artikel 1" niet in "Artikel 19"), een kaal
    nummer alleen als het bij één stuk hoort."""
    paren = list(dict.fromkeys(p for ps in gevonden.values() for p in ps))
    per_kern: dict[str, set[str]] = {}
    for ident, label in paren:
        if k := _kern(label):
            per_kern.setdefault(k, set()).add(ident)
    kernen = {k: next(iter(ids)) for k, ids in per_kern.items() if len(ids) == 1}
    genoemd = {i for r in _lijstregels(tekst) for i in _noemt(r, paren, kernen)}
    return [ident for ident, _ in paren if ident in genoemd]


def zonder_lijstregels(tekst: str, genoemd: list[str], gevonden: dict[str, list[tuple[str, str]]]) -> str:
    """De tekst zonder de lijstregels die een genoemd stuk noemen; een tabel met zo'n rij gaat er helemaal uit. Wat
    overblijft is de uitleg eromheen."""
    def noemt(regel: str) -> bool:
        return any(i in genoemd for i in genoemde_stukken(regel, gevonden))
    regels = (tekst or "").splitlines()
    tabel = any(r.strip().startswith("|") and noemt(r) for r in regels)
    uit = [r for r in regels if not (_LIJSTREGEL.match(r) and (noemt(r) or (tabel and r.strip().startswith("|"))))]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(uit)).strip()


def lijst_omzetten(tekst: str, gevonden: dict[str, list[tuple[str, str]]], sjablonen: frozenset[str] | set[str],
                   trace: Any) -> tuple[str, dict[str, Any] | None] | None:
    """Een lijst in tekst na een vondst van een connector, zonder modelronde afgehandeld:
    - ("omgezet", aanroep): de stukken die de lijst noemt in het sjabloon `antwoord_extern`, met de rest als kort antwoord;
    - ("aangenomen", None): de lijst noemt geen gevonden stuk en er is niets gelezen (een opsomming van statussen na een
      zoekvraag, I30), of ze noemt meer stukken dan één blok draagt (`MAX_LIJST`; een opbouw, I12): de tekst is het antwoord;
    - None: de lijst noemt geen stuk terwijl er een stuk gelezen is (een tabel met nummers die het model uit de tekst
      afleidde, B22: de passages horen in 'extern'), er staat naast de lijst geen uitleg, of het sjabloon is niet te
      vullen; dan het herhaalverzoek."""
    if EXTERN not in sjablonen:
        return None
    genoemd = genoemde_stukken(tekst, gevonden)
    if not genoemd and set(gevonden) & {c.leestool for c in CONNECTORS.values()}:
        return None
    if not genoemd or len(genoemd) > MAX_LIJST:
        return ("aangenomen", None)
    kort = zonder_lijstregels(tekst, genoemd, gevonden)
    invoer = {"kort_antwoord": kort, "extern": [], "stukken": genoemd, "twijfel": []}
    try:
        sjabloon_vul(EXTERN, invoer, trace)
    except Onvulbaar:
        return None
    return ("omgezet", {"id": f"omgezet_{uuid4().hex[:12]}", "name": EXTERN, "input": invoer})


def _stukken_in(data: dict[str, Any]) -> list[tuple[str, str]]:
    """(id, label) van wat een connectortool teruggaf: het gelezen stuk en de zoekrijen."""
    rijen = [data["stuk"]] if isinstance(data.get("stuk"), dict) else []
    rijen += [r for r in data.get("resultaten") or [] if isinstance(r, dict) and not isinstance(data.get("stuk"), dict)]
    return [(str(r.get("id")), str(r.get("label") or "")) for r in rijen if r.get("id")]


def _gevonden_zonder_sjabloon(b: Bouw, state: State) -> dict[str, list[tuple[str, str]]]:
    """Per tool van een bronconnector die deze beurt iets vond of las, de stukken (id, label), als de agent het sjabloon
    nog niet gevraagd is en er nog een ronde over is; anders leeg. Zonder sjabloon kwam een lijst gevonden stukken als
    tekst, zonder links, zoekvraag of totaal, soms als markdown-tabel (iteratie 11 nov 2026: bekendmakingen B03, B05,
    B18, B20; rechtspraak R06, R17, R18, R22, R23). Hoogstens één keer per beurt (`sjabloon_gevraagd`), en niet na een
    correctieronde. Of het verzoek ook komt, beslist de lijst in de tekst (`heeft_lijst`)."""
    if state.get("sjabloon_gevraagd") or state.get("corrected") or state.get("turns", 0) + 1 >= max_rondes(b.settings, state):
        return {}
    # Ook een gelezen stuk: in tekst noemde het model nummers die het zelf afleidde, zonder citaat (iteratie ronde 2,
    # B22: "25.2.10 (nieuw)" voor "na artikel 25.2.9 een nieuw artikel"). Een fout (alleen PDF, buiten bereik, niet
    # gevonden) telt niet: daar is niets aan te wijzen.
    connectortools = {t for c in CONNECTORS.values() for t in c.tools}
    gevonden: dict[str, list[tuple[str, str]]] = {}
    for naam, resultaat in state.get("source_trace", []):
        if naam in connectortools and not is_fout(resultaat):
            try:
                data = json.loads(resultaat)
            except (TypeError, ValueError):
                continue
            if isinstance(data, dict) and data.get("resultaten"):
                gevonden.setdefault(naam, []).extend(_stukken_in(data))
    return gevonden


#: Hoeveel tokens een subagent hoogstens verbruikt (ruw: invoer, uitvoer, cache lezen en schrijven, zoals het budget telt).
#: Bij het plafond is de volgende ronde de laatste. Gemeten (14 nov 2026): het S03-kind deed het voor ~160k, het D01-kind
#: zat na 7 rondes op ~490k, het rechtspraak-kind van P01 kostte 452k. Het geldt per beurt van het kind: de meter is per
#: beurt (`api.main._stroom_voor`), dus een hervat deel heeft zijn eigen plafond (bundel 118: 254k en 249k waren twee
#: meters). Het hervatte deel begint met wat het eerste deel las (`berichten.HERVATTING`), dus het heeft geen kleiner nodig.
MAX_TOKENS_SUBAGENT = 300_000

LAATSTE_RONDE = {
    "rondegrens": "de rondegrens",
    "plafond": "het tokenplafond van een subagent",
}

VRAAG_VAN_SUBAGENT = "Voordat ik verder kan, heb ik een vraag voor je. Kies hieronder een antwoord of typ er zelf een."

SUBAGENT_AFGESLOTEN = ("De subagent rondde niet af met een rapport voor zijn laatste ronde; de code sloot hem af met "
                       "wat hij las.")


_TELLERS = ("invoer", "uitvoer", "cache_lees", "cache_schrijf")


def verbruikt(llm: Any) -> int:
    """Wat de beurt tot nu toe kostte, ruw, uit de meter van de adapter (0 zonder meter)."""
    m = getattr(llm, "meter", None)
    return sum(int(getattr(m, v, 0) or 0) for v in _TELLERS) if m else 0


def volgende_ronde(llm: Any) -> int:
    """Wat de volgende ronde naar schatting kost, ruw: de laatste plus de groei van de laatste ronde. Een ronde stuurt
    het hele venster opnieuw, dus ze groeit met wat de vorige ronde toevoegde (meting bundel 115: bij 300k volgde nog
    een ronde, en de kinderen eindigden op 408k en 369k)."""
    aanroepen = [a for a in getattr(getattr(llm, "meter", None), "aanroepen", None) or [] if not a.get("mislukt")]
    kosten = [sum(int(a.get(v, 0) or 0) for v in _TELLERS) for a in aanroepen[-2:]]
    if not kosten:
        return 0
    return kosten[-1] + max(0, kosten[-1] - kosten[0]) if len(kosten) == 2 else kosten[-1]


def laatste_ronde(b: Any, state: State) -> str:
    """Waarom dit de laatste ronde van een subagent is (`rondegrens` of `plafond`), of leeg. Alleen een subagent. Het
    plafond gaat vooraf af: als deze ronde er naar schatting overheen zou gaan, is de ronde daarna er niet meer, dus is
    deze de laatste."""
    if not state.get("opdracht"):
        return ""
    if state.get("turns", 0) >= max_rondes(b.settings, state) - 1:
        return "rondegrens"
    if verbruikt(b.llm) + 2 * volgende_ronde(b.llm) >= max_tokens(state):
        return "plafond"
    return ""


def voorbij_laatste(b: Any, state: State) -> bool:
    """Een subagent na zijn laatste ronde (of erover): er komt geen modelronde meer, ook niet na een geweigerd rapport."""
    return bool(state.get("opdracht")) and bool(
        state.get("laatste_gehad") or state.get("turns", 0) >= max_rondes(b.settings, state)
        or verbruikt(b.llm) >= max_tokens(state))


#: Wat het model hoort in de laatste ronde van een gewone beurt (`laatste_beurtronde`).
AFRONDEN_OP_DE_GRENS = ("LAATSTE RONDE (de rondegrens, van de code): je kunt niets meer lezen of opzoeken. Geef nu je "
                        "antwoord met wat je al las: met een sjabloon als dat past, anders in tekst. Is het onvolledig, "
                        "zeg dan wat je vond en wat je niet meer kon nalezen. Schrijf niet dat je nog iets gaat ophalen, "
                        "en roep geen andere tool aan dan een sjabloon.")


def laatste_beurtronde(b: Any, state: State) -> bool:
    """De laatste modelronde van een gewone beurt: niet een subagent (die heeft `laatste_ronde`) en niet de ophaalstap van
    een annotatie (die geeft JSON, geen antwoord)."""
    if state.get("opdracht") or state.get("specialist") == "annotatie":
        return False
    return state.get("turns", 0) >= max_rondes(b.settings, state) - 1


def met_laatste_ronde(venster: list[dict[str, Any]], reden: str, tekst: str = "") -> list[dict[str, Any]]:
    """Het venster met de melding van de laatste ronde achter het laatste bericht (een user-bericht met toolresultaten)."""
    tekst = tekst or (f"LAATSTE RONDE ({LAATSTE_RONDE.get(reden, reden)}, van de code): je kunt niets meer lezen. Rond nu af met "
             "het sjabloon rapport, met wat je al hebt: status klaar als het genoeg is, status vraag als je niet verder "
             "kunt zonder een antwoord van de gebruiker (met je vragen en wat je al vond), anders niet_gelukt met wat "
             "je vond en wat ontbreekt. Roep geen andere tool aan.")
    if not venster or venster[-1].get("role") != "user":
        return venster
    m = venster[-1]
    c = m.get("content")
    inhoud = [{"type": "text", "text": c}] if isinstance(c, str) else list(c or [])
    return [*venster[:-1], {**m, "content": [*inhoud, {"type": "text", "text": tekst}]}]


def max_rondes(settings: Any, state: State) -> int:
    """Hoeveel modelrondes deze beurt heeft: een subagent die van zijn profiel (`max_rondes`, ADR-016 §A2; zonder waarde
    `MAX_RONDES_SUBAGENT`), anders `max_turns`. Nooit meer dan `max_turns`."""
    from ..agentvorm import agent_van

    return min(agent_van(state).max_rondes, settings.max_turns) if state.get("opdracht") else settings.max_turns


def max_tokens(state: State) -> int:
    """Het tokenplafond van een subagent: het `budget` van zijn profiel (ADR-016 §A2), zonder waarde
    `MAX_TOKENS_SUBAGENT`; en lager als het plafond van zijn opdracht dat vraagt (`State.budget`, wat er van het plafond
    van de delegatie over was toen hij startte: meting 18 dec 2026, ~551k tegen een plafond van 150k)."""
    from ..agentvorm import agent_van

    eigen = agent_van(state).budget
    return min(eigen, int(b)) if (b := state.get("budget")) else eigen


def route_after_agent(b: Bouw, state: State) -> str:
    if state.get("sjabloon_nu"):
        return "agent"  # één keer terug: om het sjabloon gevraagd (`_gevonden_zonder_sjabloon`)
    if state.get("ophalen_nu"):
        return "agent"  # één keer terug: de ophaalstap van een annotatie haalde niets op (`ophaal_uitkomst`)
    pending = state.get("pending_tools") or []
    if pending and pending[0]["name"] in SJABLONEN:
        return "sjabloon"
    if pending and pending[0]["name"] in OVERDRACHT:
        return "overdracht"
    if pending and state.get("turns", 0) < max_rondes(b.settings, state):
        return "tools"
    if state.get("specialist") == "annotatie":
        return "annoteer"  # ophaal-agent klaar → de aparte annoteer-stap
    return "verify"


def _sleutel(tu: dict[str, Any]) -> str:
    return tu["name"] + json.dumps(tu.get("input") or {}, sort_keys=True, ensure_ascii=False)


#: Hoe vaak dezelfde aanroep in één beurt mag mislukken voor het resultaat vaststaat. Een tijdelijke fout
#: verdient een tweede kans, een blijvende (ongeldig argument) mag de beurtlimiet niet opeten.
MAX_POGINGEN = 2


def _eerder_gelezen(state: State, historie: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """De eerste ronde van een hervatte subagent: wat het eerste deel van zijn opdracht ophaalde, voor de trace van deze
    beurt. Dan toetst `verify` ertegen, kan het rapport eruit citeren en noemt de ouder het gelezen (meting bundel 118,
    D01: het hervatte deel las drie uitspraken opnieuw). Anders leeg."""
    if not state.get("opdracht") or state.get("turns") or state.get("source_trace"):
        return []
    vraag = state.get("question", "") or ""
    h = hervatting_van(historie, vraag)
    if h is None:
        return []
    from ..tools import TOOLS

    return toolresultaten(historie[beurt_start(historie, vraag):h], {t["name"] for t in TOOLS})


def _al_gedaan(state: State) -> dict[str, str]:
    """Wat deze beurt al opvroeg: aanroep → resultaat, uit de berichten van de beurt. Een mislukte aanroep
    telt pas na `MAX_POGINGEN`: een fout zegt niets over de graaf."""
    messages = state.get("messages", [])
    aanroepen: dict[str, str] = {}
    uit: dict[str, str] = {}
    mislukt: Counter[str] = Counter()
    for m in messages[beurt_start(messages, state.get("question", "")):]:
        inhoud = m.get("content")
        for blok in inhoud if isinstance(inhoud, list) else []:
            if not isinstance(blok, dict):
                continue
            if blok.get("type") == "tool_use":
                aanroepen[blok.get("id", "")] = _sleutel(blok)
            elif blok.get("type") == "tool_result" and blok.get("tool_use_id") in aanroepen:
                sleutel = aanroepen[blok["tool_use_id"]]
                mislukt[sleutel] += 1 if blok.get("is_error") else 0
                if not blok.get("is_error") or mislukt[sleutel] >= MAX_POGINGEN:
                    inhoud_blok = blok.get("content", "")
                    # Een resultaat met een paginabeeld is een lijst: de tekst ervan telt (ADR-019 fase 6).
                    uit[sleutel] = "".join(b.get("text", "") for b in inhoud_blok if isinstance(b, dict)
                                           and b.get("type") == "text") if isinstance(inhoud_blok, list) else str(inhoud_blok)
    return uit


HERHAALD = ("\n\nDezelfde aanroep met dezelfde argumenten is in deze beurt al uitgevoerd; dit is dat resultaat. "
            "Herhaal hem niet, ook niet als er niets gevonden is.")


def _tool_result(tu: dict[str, Any], tekst: str) -> dict[str, Any]:
    """Het resultaat van één aanroep; een fout draagt `is_error`, ook voor `_al_gedaan` straks."""
    fout = is_fout(tekst.removesuffix(HERHAALD))
    return {"type": "tool_result", "tool_use_id": tu["id"], "content": tekst, **({"is_error": True} if fout else {})}


#: Wat de centrale agent ziet als hij na een subagent meer dan `MAX_NALEZEN` bepalingen wil nalezen.
NALEZEN_PLAFOND = json.dumps({"status": "unavailable", "volledig": False, "reden": "nalezen_plafond",
                              "aanwijzing": ("Na het rapport lees je hoogstens twee bepalingen na, en die heb je al. Schrijf "
                                             "over een andere bepaling niet wat ze regelt.")}, ensure_ascii=False)

#: De wettekst die de centrale agent na een subagent nog zelf mag lezen, en hoeveel bepalingen (E2E Rekeningafspraken,
#: 16 nov 2026, B-3). Een rapport over stukken naast de wet draagt de tekst van de bepaling niet, en zonder die tekst
#: vulde de centrale agent hem uit eigen kennis aan. Eén lid uit de graaf kost weinig; het herlezen dat `na_subagent`
#: tegenhoudt, waren de stukken van een connector (21 en 17 aanroepen, meting bundel 114 en 115).
NALEES_TOOLS = frozenset({"get_artikel", "get_lid", "get_bepaling"})
MAX_NALEZEN = 2

#: Wat de centrale agent ziet als hij na een subagent die niet afrondde zelf wil lezen (`na_subagent`).
NA_SUBAGENT = json.dumps({"status": "unavailable", "volledig": False, "reden": "na_subagent",
                          "aanwijzing": ("Een subagent deed dit werk al en rondde niet af. Lees niet zelf opnieuw: vat "
                                         "samen wat hij las (zijn toolresultaten staan in je trace) en zeg wat ontbreekt, "
                                         "of vraag de gebruiker hoe verder. Alleen de wettekst van een bepaling mag je "
                                         "nalezen, met get_lid of get_artikel, hoogstens twee.")}, ensure_ascii=False)


#: Wat de centrale agent ziet als hij na een rapport `klaar` (of een vraag) zelf wil lezen (meting bundel 115, S01: na
#: `klaar` nog 17 toolaanroepen voor 376k).
NA_RAPPORT = json.dumps({"status": "unavailable", "volledig": False, "reden": "na_subagent",
                         "aanwijzing": ("Een subagent deed dit werk al en rondde af met een rapport. Lees niet zelf opnieuw: "
                                        "beantwoord de vraag met het rapport. De stukken die hij las, staan in je trace: "
                                        "die kun je in het sjabloon aanwijzen. Alleen de wettekst van een bepaling mag je "
                                        "nalezen, met get_lid of get_artikel, hoogstens twee.")}, ensure_ascii=False)

#: De uitkomsten van een subagent die niet afrondde. Niet gestart (een 409, het budget) of gestopt valt erbuiten: dan
#: deed niemand het werk, en mag de centrale agent het zelf doen.
NIET_AF = frozenset({"niet_gelukt", "mislukt", "afgesloten"})
#: De uitkomsten van een subagent die afrondde.
AF = frozenset({"klaar", "vraag"})


def rapport_steun(state: State) -> dict[str, str] | None:
    """Na een rapport van een subagent in deze beurt: per stuk naast de wet de passages waarop een duiding mag rusten, uit
    het rapport (`State.rapport_steun`) en uit de blokken `extern` van het antwoord zelf (de code vulde ze uit de bron).
    Zonder rapport None: dan geldt de toets niet.

    Een subagent zelf: zijn rapport is zijn antwoord, en een duiding daarin rust op de passages die het rapport citeert
    (meting bundel 119, D01: het tweede rapport duidde zes nieuwe uitspraken zonder er één te citeren, en het veld
    `stukken` bleef dat van het eerste rapport)."""
    if state.get("opdracht"):
        steun: dict[str, str] = {}
    elif not any(a.get("uitkomst") in AF for a in state.get("subagenten") or []):
        return None
    else:
        steun = dict(state.get("rapport_steun") or {})
    for blok in (state.get("antwoord") or {}).get("blokken") or []:
        if blok.get("soort") == "extern" and blok.get("id"):
            from ..subagent import passagetekst

            tekst = passagetekst(blok.get("passages") or [])
            steun[blok["id"]] = f"{steun.get(blok['id'], '')} {tekst}".strip()
    return steun


def na_subagent(state: State, tool: str) -> str:
    """De weigering voor een lees- of zoektool van de centrale agent na een subagent die het werk deed, of leeg: na een
    rapport (`klaar`, `vraag`) vat hij het samen, na een kind dat niet afrondde zegt hij wat er gelezen is en wat
    ontbreekt. Een sjabloon of een overdracht valt er niet onder: afronden en de gebruiker vragen kan altijd. Een
    uitzondering voor een bepaling die het rapport noemt zonder citaat is niet nodig: die haalt het sjabloon zelf op
    (`duiding._genoemd_is_gelezen`, in code)."""
    from ..tools import TOOLS

    if state.get("opdracht") or tool not in {t["name"] for t in TOOLS} or tool in NALEES_TOOLS:
        # De wettekst van een bepaling mag hij nalezen; hoeveel, begrenst `nalezen_over`.
        return ""
    uitkomsten = {a.get("uitkomst") for a in state.get("subagenten") or [] if not a.get("rapport")}
    if uitkomsten & NIET_AF:
        return NA_SUBAGENT
    if any(a.get("rapport") for a in state.get("subagenten") or []):
        return NA_RAPPORT   # ook een rapport `niet_gelukt`: het zegt wat er gevonden is en wat ontbreekt
    if uitkomsten & AF:
        return NA_RAPPORT
    return ""


def nalezen_over(state: State, nieuw: list[dict[str, Any]]) -> set[int]:
    """De aanroepen (als `id()`) van de wettekst waarmee de centrale agent na een subagent boven `MAX_NALEZEN`
    bepalingen zou komen, in de volgorde van de ronde. Telt wat hij deze beurt na het rapport al las (`State.nagelezen`)."""
    if state.get("opdracht") or not (state.get("subagenten") or []):
        return set()
    if not na_subagent(state, "search_wetgeving"):
        return set()   # geen subagent die het werk deed (niet gestart, gestopt): dan geldt geen grens
    over, n = set(), int(state.get("nagelezen") or 0)
    for tu in nieuw:
        if tu["name"] in NALEES_TOOLS:
            if n >= MAX_NALEZEN:
                over.add(id(tu))
            else:
                n += 1
    return over


#: Hoeveel stukken naast de wet de centrale agent in één beurt zelf leest (A6 run 2, V03: 17 keer `get_kamerstuk` in 14
#: rondes, 690k, zonder subagent). Een volgende pagina van een gelezen stuk telt niet als nieuw stuk. Daarboven doet een
#: subagent het lezen, met zijn eigen rondegrens en plafond; een subagent zelf valt er niet onder.
MAX_STUKKEN_CENTRAAL = 6

STUKKEN_PLAFOND = json.dumps({"status": "unavailable", "volledig": False, "reden": "stukken_plafond",
                              "aanwijzing": (f"Je las in deze beurt al {MAX_STUKKEN_CENTRAAL} stukken naast de wet zelf. "
                                             "Lees er niet meer: geef het lezen van de rest aan een subagent (de "
                                             "overdracht subagent, met wat je al weet in de opdracht), of rond af met "
                                             "wat je gelezen hebt en zeg wat je niet las.")}, ensure_ascii=False)


def _stuk_id(tu: dict[str, Any]) -> str:
    from bronmodel.connectors import CONNECTORS
    from bronmodel.extern import externe_vindplaats

    for c in CONNECTORS.values():
        if c.leestool == tu["name"]:
            ident = str((tu.get("input") or {}).get(c.lees_argument) or "").strip()
            vp = externe_vindplaats(ident)
            return vp.id if vp else ident
    return ""


def stukken_plafond(state: State, nieuw: list[dict[str, Any]]) -> set[int]:
    """De aanroepen (als `id()`) waarmee de centrale agent boven `MAX_STUKKEN_CENTRAAL` gelezen stukken naast de wet zou
    komen, in de volgorde van de ronde. Alleen de centrale agent: een specialist van de supervisor en een subagent niet."""
    from ..gelezen import _stuk

    if state.get("opdracht") or state.get("specialist") not in ("centraal", "centraal_breed"):
        return set()
    from bronmodel.connectors import leestools

    lees = leestools()
    gelezen = {s[0] for naam, tekst in state.get("source_trace") or [] if naam in lees and (s := _stuk(str(tekst)))}
    weg: set[int] = set()
    for tu in nieuw:
        if tu["name"] not in lees or not (ident := _stuk_id(tu)) or ident in gelezen:
            continue
        if len(gelezen) >= MAX_STUKKEN_CENTRAAL:
            weg.add(id(tu))
        else:
            gelezen.add(ident)
    return weg


#: Wat het model ziet als het een tool aanroept die niet bij het profiel van de centrale agent hoort.
BUITEN_PROFIEL = json.dumps({"status": "unavailable", "volledig": False, "reden": "tool_buiten_profiel",
                             "aanwijzing": "Deze tool heb je nu niet. Roep eerst meer_tools aan."}, ensure_ascii=False)


def buiten_profiel(agent: Any, tool: str) -> str:
    """Het resultaat van een tool buiten het profiel. Een verwijzingstool die `omgeving` verving (toolreview V5) wijst
    naar die tool en haar soorten, met `meer_tools` ervoor als de omgeving ook buiten dit profiel valt."""
    from ..tools.omgeving import NAAM, VERVANGT

    if tool not in VERVANGT:
        return BUITEN_PROFIEL
    eerst = "" if agent.mag(NAAM) else "Roep eerst meer_tools aan, dan "
    return json.dumps({"status": "unavailable", "volledig": False, "reden": "tool_buiten_profiel",
                       "aanwijzing": f"{tool} heb je niet: {eerst or 'roep '}{NAAM} aan met soorten "
                                     f"{', '.join(VERVANGT[tool])} (dezelfde verwijzingen, de beleidsregels apart)."},
                      ensure_ascii=False)


def weiger_event(writer: Any, state: State, tu: dict[str, Any], reden: str) -> None:
    """De events van een aanroep die de code weigerde: start en eind met `status: geweigerd` en de reden als
    `foutcode`, in de vorm van `tool_execution.execute_tool` (één regel per `call_id`)."""
    event = {"type": "tool_execution", "run_id": state.get("run_id", ""), "call_id": tu.get("id") or "",
             "tool": tu["name"], "actie": "bron_lezen", "filters": {}, "doel": {},
             "ronde": int(state.get("turns", 0) or 0), "status": "geweigerd"}
    writer({**event, "phase": "start"})
    writer({**event, "phase": "end", "foutcode": reden, "duur_ms": 0, "aantal": None})


def tools_node(b: Bouw, state: State) -> dict[str, Any]:
    writer = get_stream_writer()
    # Een sjabloon naast graaftools (`agent_node` zet hem achteraan): eerst de graaftools, dan het sjabloon met wat ze
    # opleverden, en alle resultaten in één bericht.
    alle = state.get("pending_tools", [])
    sjabloon = next((t for t in alle if t["name"] in SJABLONEN), None)
    pending = [t for t in alle if t is not sjabloon]
    # Binnen één beurt verandert de graaf niet: dezelfde aanroep nog eens kost alleen tokens (de e2e-test van 5 nov
    # 2026: drie gelijke zoekopdrachten, 63.867 tokens voor één vraag). Elke aanroep krijgt een resultaat, want het
    # model eist er een; alleen de eerste voert hem uit.
    gedaan = _al_gedaan(state)
    agent = agent_van(state)

    def weigering(tu: dict[str, Any]) -> str:
        # Wat de code niet uitvoert (ADR-016 §A1/§A4): na een subagent leest de centrale agent niet zelf, en een tool
        # buiten zijn profiel draait niet. Het resultaat voor het model; leeg als de aanroep mag.
        if (reden := na_subagent(state, tu["name"])):
            return reden
        # De meetvorm `verwijzing` (X5d): een tool die `meer_tools` met een `tool_reference` laadde, mag ook.
        geladen = state.get("tools_laden") == VERWIJZING and tu["name"] in geladen_tools(state)
        return "" if agent.mag(tu["name"]) or geladen else buiten_profiel(agent, tu["name"])

    geweigerd = {id(t): w for t in pending if _sleutel(t) not in gedaan and (w := weigering(t))}
    geweigerd |= {i: STUKKEN_PLAFOND for i in stukken_plafond(
        state, [t for t in pending if _sleutel(t) not in gedaan and id(t) not in geweigerd])}
    nalees = [t for t in pending if _sleutel(t) not in gedaan and id(t) not in geweigerd]
    geweigerd |= {i: NALEZEN_PLAFOND for i in nalezen_over(state, nalees)}
    nagelezen = sum(1 for t in nalees if t["name"] in NALEES_TOOLS and id(t) not in geweigerd) \
        if state.get("subagenten") and not state.get("opdracht") else 0
    uit_te_voeren = list({_sleutel(t): t for t in reversed(pending)
                          if _sleutel(t) not in gedaan and id(t) not in geweigerd}.values())[::-1]
    # De statusregel noemt alleen wat werkelijk draait (bundel 120: "leest uitspraak …" bij vier geweigerde aanroepen).
    if uit_te_voeren or not geweigerd:
        _stap(writer, "Lex", "; ".join(_toolregel(t) for t in uit_te_voeren) or "gebruikt wat er al is opgehaald")
    trace = list(state.get("source_trace", []))
    results = []
    for tu in pending:
        sleutel = _sleutel(tu)
        if sleutel in gedaan:
            results.append(_tool_result(tu, gedaan[sleutel].removesuffix(HERHAALD) + HERHAALD))
            continue
        if id(tu) in geweigerd:
            reden = json.loads(geweigerd[id(tu)]).get("reden", "")
            # Een poging die de code weigerde, is zichtbaar: een `tool_execution` met `status: geweigerd` en de reden,
            # zodat de meting hem telt (`tool_buiten_profiel`, `tools_verboden_gezien`). Het resultaat is geen bron en
            # komt niet in het spoor.
            logger.info("tool na subagent geweigerd" if reden in ("na_subagent", "nalezen_plafond") else "tool buiten profiel",
                        extra={"categorie": "functioneel", "run_id": state.get("run_id", ""), "profiel": agent.naam,
                               "tool": tu["name"]})
            weiger_event(writer, state, tu, reden)
            _stap(writer, "Lex", weigerregel(tu, reden))
            results.append(_tool_result(tu, geweigerd[id(tu)]))
            continue
        result_text = execute_tool(b, state, writer, tu, van_model=True)
        gedaan[sleutel] = result_text
        trace.append((tu["name"], result_text))
        # Een bekeken paginabeeld (ADR-019 fase 6): de verwijzing gaat mee, het beeld zelf zet `_modelverzoek` erbij.
        results.append(met_beeldverwijzing(_tool_result(tu, result_text), tu["name"]))
    upd: dict[str, Any] = {"source_trace": trace, "pending_tools": [],
                           **({"nagelezen": int(state.get("nagelezen") or 0) + nagelezen} if nagelezen else {})}
    na: list[dict[str, Any]] = []
    if sjabloon is not None:
        blok, na, extra = vul_aanroep(b, {**state, "source_trace": trace}, sjabloon)
        results.append(blok)
        upd.update(extra)
    return {"messages": [{"role": "user", "content": results}, *na], **upd}  # messages: delta


def route_na_tools(b: Bouw, state: State) -> str:
    """Terug naar de agent, tenzij een sjabloon naast de graaftools het antwoord al vulde (`tools_node`)."""
    return "verify" if state.get("antwoord") else "agent"

def _lezer_ronde(b: Bouw, state: State, tekst: str, report: Any) -> Any:
    """De controle per stuk (`stukcontrole.py`) in `verify_node`: een tegenbewering van de lezer komt erbij, een melding
    "niet dragen" die de lezer weerlegt vervalt."""
    from ..stukcontrole import niet_dragen, vervalt_op_lezer

    andere = [x for x in report.beweringen if x not in niet_dragen(report.beweringen).values()]
    if not ((not andere or state.get("corrected")) and not state.get("opdracht") and not state.get("overzicht")):
        return report
    from ..stukcontrole import controleer

    oordelen: dict[str, set[str]] = {}
    tegen = controleer(b.llm, b.settings, tekst, rapport_steun(state), controletrace(state), oordelen=oordelen)
    vervalt = vervalt_op_lezer(report.beweringen, oordelen)
    if tegen or vervalt:
        report = replace(report, beweringen=[*(x for x in report.beweringen if x not in vervalt), *tegen])
    if vervalt:
        logger.info("grounding: niet dragen weerlegd door de lezer",
                    extra={"categorie": "functioneel", "run_id": state.get("run_id", ""), "aantal": len(vervalt)})
        # Zonder bewering, onbevestigd of een andere fout is het oordeel weer het oordeel op de citaten.
        if not report.beweringen and report.niveau == "onbepaald" and not report.onbevestigd \
                and (report.cited or report.citaten) and not report.niet_letterlijk and not report.unsupported:
            report = replace(report, niveau="gegrond")
    return report


def _rapporten_behandeld(b: Bouw, state: State, tekst: str, report: Any) -> Any:
    """In `verify_node`: een rapport `klaar` dat het eindantwoord niet behandelt, wordt een bewering voor de
    correctieronde (alleen vóór de correctie, en alleen als die aanstaat)."""
    if state.get("opdracht") or state.get("overzicht"):
        return report
    from ..subagent import ontbreekt_bewering, ontbrekende_rapporten

    if ontbrekend := ontbrekende_rapporten(state.get("subagenten") or [], state.get("antwoord"),
                                           state.get("answer", "") or tekst):
        logger.info("grounding: rapport niet behandeld", extra={
            "categorie": "functioneel", "run_id": state.get("run_id", ""), "aantal": len(ontbrekend),
            "na_correctie": bool(state.get("corrected"))})
        if not state.get("corrected") and b.settings.grounding_correct:
            report = replace(report, beweringen=[*report.beweringen, *map(ontbreekt_bewering, ontbrekend)])
    return report


def _uitgestelde_stappen(b: Bouw, state: State, tekst: str, report: Any) -> Any:
    """In `verify_node`: een zin als "kan apart worden opgezocht" terwijl de beurt de leesaanroep al had (`agent/uitstel.py`)
    wordt een bewering voor de correctieronde (alleen vóór de correctie, en alleen als die aanstaat)."""
    if state.get("opdracht") or state.get("overzicht") or rapport_steun(state) is not None:
        return report
    from ..uitstel import uitgesteld

    if gevonden := uitgesteld(state.get("answer", "") or tekst, state.get("ankers"), list(controletrace(state))):
        logger.info("grounding: uitgestelde stap", extra={"categorie": "functioneel", "run_id": state.get("run_id", ""),
                                                          "aantal": len(gevonden), "na_correctie": bool(state.get("corrected"))})
        if not state.get("corrected") and b.settings.grounding_correct:
            report = replace(report, beweringen=[*report.beweringen, *gevonden])
    return report


def verify_node(b: Bouw, state: State) -> dict[str, Any]:
    writer = get_stream_writer()
    # Getoetst tegen deze beurt én wat eerder in het gesprek letterlijk is opgehaald: een vervolgantwoord
    # dat een citaat uit het vorige antwoord herhaalt, is niet minder brongetrouw dan dat antwoord.
    # Bij een sjabloon niet de blokken die afgeleide duiding of tekst van de code dragen (`NIET_GETOETST`).
    tekst = antwoord_tekst(Antwoord.model_validate(state["antwoord"]), zonder=NIET_GETOETST) if state.get("antwoord") else state.get("answer", "")
    # De namen van de regelingen in de graaf (per proces bewaard): daarmee is een regeling die nergens vandaan komt een
    # bewering. Alleen opgevraagd als het antwoord iets noemt met de vorm van een regeling; zonder namen geldt de toets niet.
    namen = (_graafnamen(b.graph) or None) if regelingen_genoemd(tekst) else None
    report = check_grounding(tekst, controletrace(state), overzicht=state.get("overzicht") or None, bekend=_bekend(state),
                             regelingen=namen, steun=rapport_steun(state), vraag=_vraag(state),
                             periode=_periode(state), duiding_tekst=_zonder_gedaan(state),
                             toelichting=_toelichting_van_lex(state), toelichting_steun=getoonde_tekst(state.get("antwoord")))
    # Een omgedraaide bewering in de woorden van de passage zien de toetsen op woorden niet: de controle per stuk leest de
    # duidingen tegen de passages die het rapport citeerde (`stukcontrole.py`). Alleen in het antwoord van de centrale
    # agent, en alleen als de goedkopere toetsen niets vonden: vonden zij iets, dan volgt de correctie toch, en daarna
    # toetst deze ronde opnieuw. Na de correctieronde draait ze altijd, op wat er dan staat: in drie metingen vonden de
    # goedkopere toetsen telkens iets, en draaide ze nooit (meting bundel 123).
    # Een melding "niet dragen" van de woordtoets is een kandidaat, geen bewering (plan centrale agent na A6, PR B): de
    # lezer draait ook dan, en zegt hij bij elke zin van dat stuk `steunt`, dan vervalt de melding. Een juiste
    # samenvatting in eigen woorden (HR:2023:1371 in S01 en F01) kreeg anders steeds een correctieronde.
    report = _lezer_ronde(b, state, tekst, report)
    # Na meer rapporten behandelt het eindantwoord elk rapport `klaar`: minstens één van zijn stukken buiten de twijfel
    # (meting P01 na #1618: het rapport over de rechtspraak stond er alleen als aantal onder Twijfel). Ontbreekt er een,
    # dan is dat een bewering voor de correctieronde, met de opdracht het mee te nemen (`correct_node`). Na de correctie
    # geen tweede ronde en geen `onbevestigd`: het is geen feit zonder bron, de logregel telt het.
    report = _rapporten_behandeld(b, state, tekst, report)
    report = _uitgestelde_stappen(b, state, tekst, report)
    # Wettekst uit een sjabloon staat zonder aanhalingstekens, dus de toets ziet "niets te controleren". Maar de code
    # toonde hem uit de tool-rijen, met de vindplaats erbij: de melding dat er geen vindplaats is, zou onwaar zijn.
    if report.niveau == "onbepaald" and not report.onbevestigd and (state.get("antwoord") or {}).get("doelen"):
        report = replace(report, niveau="gegrond")
    # Wettekst van overheid.nl in het blok `extern` (ADR-013 fase 1e): elke passage moet letterlijk een gelezen rij van dat
    # stuk zijn. Zo ja, dan is dat dezelfde zekerheid als wettekst uit de graaf in een sjabloon; zo nee, dan is het niet
    # letterlijk, en dat keurt de controle af.
    heeft_live, niet_live = live_niet_letterlijk(state.get("antwoord"), controletrace(state))
    if niet_live:
        report = replace(report, grounded=False, niveau="ongegrond",
                         niet_letterlijk=[*report.niet_letterlijk, *niet_live])
    elif heeft_live and report.niveau == "onbepaald" and not report.onbevestigd:
        report = replace(report, niveau="gegrond")
    # Deze controle heeft geen eigen narratie (geen LLM), dus zonder deze regel gebeurt er iets
    # wezenlijks – de brongetrouwheidstoets – zonder dat de jurist het ziet. De tijdlijn wordt
    # bij de beurt bewaard, dus dit is tegelijk het spoor waarop je achteraf terugvalt.
    # Een feit in de toelichting dat niet in het opgehaalde staat (een datum, een nummer, een telling, een instantie;
    # `beweringen`): eerst één correctieronde, net als een vindplaats zonder bron; staat het er daarna nog, dan is het
    # onbevestigd (Rechtspraak ronde 4, 12 nov 2026: "dossier 20588" en een intrekking bij het verkeerde dossier stonden
    # als feit in de toelichting, en de controle zag ze niet).
    # Een subagent die geen ronde meer heeft, krijgt geen correctieronde: die kan er niet komen, en de code sloot hem dan af
    # en gooide zijn rapport weg (meting bundel 118, D01: een rapport `klaar`, een correctie, en een leeg rapport naar de
    # centrale agent). Wat de controle vond, gaat met het rapport mee (`onbevestigd`, `subagent.rapport_tekst`).
    # Toont de werkplek de wettekst al naast de toelichting (een wettelijke definitie, een bepaling), dan is een zin zonder
    # steun een signaal en geen reden voor een correctieronde: daar is de toelichting een parafrase van die tekst, en in
    # meting 2 na #1756 waren beide correcties daar vals alarm (inlener, verhaalsconstructie: +1 à 2 rondes, +5–8 s). Bij
    # een begrip zonder definitie blijft de correctieronde (derdenbeslag: uitleg uit eigen kennis).
    if report.beweringen and _steun_alleen_signaal(state):
        signaal = [x for x in report.beweringen if x.startswith(STEUN_MELDING)]
        if signaal:
            report = replace(report, beweringen=[x for x in report.beweringen if x not in signaal],
                             onbevestigd=[*report.onbevestigd, *(x for x in signaal if x not in report.onbevestigd)])
            logger.info("grounding: steuntoets als signaal", extra={"categorie": "functioneel",
                                                                     "run_id": state.get("run_id", ""), "aantal": len(signaal)})
    if (report.beweringen and not state.get("corrected") and b.settings.grounding_correct and not state.get("overzicht")
            and not voorbij_laatste(b, state)):
        report = replace(report, grounded=False, niveau="ongegrond")
        # Welke toetsen de correctieronde vragen, zonder de tekst: zo is vals alarm per toets te meten (meting na #1755,
        # 19 nov 2026: twee van drie begripsvragen kregen een correctieronde, en de logs zeiden niet waardoor).
        logger.info("grounding: correctieronde om beweringen", extra={"categorie": "functioneel",
                                                                       "run_id": state.get("run_id", ""),
                                                                       "soorten": bewering_soorten(report.beweringen)})
    elif report.beweringen:
        report = replace(report, onbevestigd=[*report.onbevestigd, *(x for x in report.beweringen
                                                                       if not x.startswith((RAPPORT_ONTBREEKT, UITGESTELD)))])
        logger.info("grounding: beweringen na de correctie", extra={"categorie": "functioneel",
                                                                    "run_id": state.get("run_id", ""),
                                                                    "aantal": len(report.beweringen)})
    _stap(writer, "Controle", na_correctie(_grounding_melding(report), report) if state.get("corrected")
          else _grounding_melding(report))
    if report.onbevestigd:
        # Alleen het aantal: hiermee is vals alarm te meten voordat dit signaal zwaarder mag wegen.
        logger.info("grounding: niet teruggevonden in het opgehaalde",
                    extra={"categorie": "functioneel", "run_id": state.get("run_id", ""), "aantal": len(report.onbevestigd)})
    return {
        "grounded": report.grounded,
        "cited": len(report.cited),
        "unsupported": report.unsupported,
        "niet_letterlijk": report.niet_letterlijk,
        "onbevestigd": report.onbevestigd,
        "interpretatie": report.interpretatie,
        "vermeld": report.vermeld,
        "beweringen": report.beweringen if not report.grounded else [],
        "grounding_niveau": report.niveau,
    }


def na_correctie(melding: str, report: Any) -> str:
    """De controleregel na de correctieronde: dat het de tweede controle is, en of de correctie iets hielp. Eerst stond er
    "Correctie · antwoord bijstellen" en daarna gewoon "8 vermeldingen niet teruggevonden", terwijl het antwoord de
    ongedekte bewering hield: het denkproces liet zien dat er gecontroleerd was, niet dat de controle niets hielp (E2E
    Rekeningafspraken 16 nov 2026, D-5)."""
    melding = melding.replace("brongetrouwheid:", "brongetrouwheid na de correctie:", 1)
    if not report.grounded or report.unsupported or report.niet_letterlijk or report.onbevestigd:
        melding += " – de correctie heeft dit niet hersteld"
    return melding


def _bekend(state: State) -> str:
    """Wat de jurist zelf schreef of vastlegde: de vraag, het dossier van het werkgebied, het aangewezen object. Een feit
    daaruit is geen bewering van Lex."""
    return "\n".join(str(state.get(k) or "") for k in ("question", "zelfstandige_vraag", "werkgebied_context",
                                                         "onderwerp_context"))


def _vraag(state: State) -> str:
    """Waar de beurt over gaat, voor `gelezen.vraag_niet_in_stuk`: de vraag, en bij een subagent ook zijn opdracht (in een
    hervatte beurt is de vraag de hervatting). Geen `_bekend`: de opdracht schreef de centrale agent, niet de jurist."""
    opdracht = state.get("opdracht") or {}
    return "\n".join([_bekend(state), *(str(v) for v in opdracht.values() if isinstance(v, str))])


#: De blokken van een rapport die geen duiding dragen: wat de subagent deed, en wat de code over de citaten zegt.
_GEEN_DUIDING = frozenset({"Gedaan", "Niet als citaat getoond"})


def _zonder_gedaan(state: State) -> str | None:
    """De tekst die Lex zelf schreef in een sjabloon (de blokken `door: lex`), zonder het blok 'Gedaan' van een rapport
    (wat de subagent deed, geen duiding), of None zonder sjabloon. Voor de toetsen op duidingen: een geciteerde passage
    is letterlijk uit de bron en wordt als citaat getoetst, niet als duiding (meting bundel 122, D01: in een rapport las
    `zonder_steun` de passages van het ene stuk als duiding van het andere)."""
    antwoord = state.get("antwoord") or {}
    if not antwoord.get("blokken"):
        return None
    blokken = [b for b in antwoord["blokken"] if b.get("door") == "lex"
               and not (b.get("soort") == "toelichting" and b.get("kop") in _GEEN_DUIDING)]
    return antwoord_tekst(Antwoord.model_validate({**antwoord, "blokken": blokken}), zonder=NIET_GETOETST)


def bewering_soorten(beweringen: list[str]) -> dict[str, int]:
    """Per soort bewering het aantal: de tekst tot de eerste dubbele punt of het eerste aanhalingsteken ("toelichting
    zonder steun in wat gelezen is", "samenvatting van …"), zonder de inhoud."""
    import re

    uit: dict[str, int] = {}
    for b in beweringen:
        soort = re.split(r"[:“\"(]", b, maxsplit=1)[0].strip()[:60] or "?"
        uit[soort] = uit.get(soort, 0) + 1
    return uit


def _steun_alleen_signaal(state: State) -> bool:
    """Toont het sjabloon de wettekst waarop de toelichting rust al zelf: een bepaling, of een begrip met een wettelijke
    definitie. Het bronblok `wettekst` bij een begrip zonder definitie telt niet: die bepaling gebruikt de term alleen."""
    antwoord = state.get("antwoord") or {}
    if antwoord.get("sjabloon") == "bepaling":
        return True
    return antwoord.get("sjabloon") == "begrip" and any(
        b.get("soort") == "definities" and b.get("items") for b in antwoord.get("blokken") or [])


def _toelichting_van_lex(state: State) -> str | None:
    """De toelichting die Lex schreef in een sjabloon van de graaf (`gelezen.STEUNTOETS_SJABLONEN`), voor de steuntoets;
    None bij een ander sjabloon of vrije tekst."""
    from ..gelezen import STEUNTOETS_SJABLONEN

    antwoord = state.get("antwoord") or {}
    if antwoord.get("sjabloon") not in STEUNTOETS_SJABLONEN:
        return None
    tekst = "\n\n".join(str(b.get("tekst") or "") for b in antwoord.get("blokken") or []
                         if b.get("soort") == "toelichting" and b.get("door") == "lex")
    return tekst or None


def _periode(state: State) -> tuple[int, int] | None:
    """De periode die de jurist koos, voor `gelezen.buiten_periode`: uit de vraag (bij een hervatte subagent staan zijn
    antwoorden erin) of de opdracht, en anders uit wat een subagent ervan doorgaf (`Afloop.periode`). Niet uit het dossier:
    daar staan jaartallen die over iets anders gaan."""
    from ..gelezen import gekozen_periode

    opdracht = state.get("opdracht") or {}
    # De laatste periode telt: de opdracht eerst, dan de vraag (bij een hervatting de antwoorden van de jurist).
    eigen = gekozen_periode("\n".join([*(str(v) for v in opdracht.values() if isinstance(v, str)),
                                       str(state.get("zelfstandige_vraag") or ""), str(state.get("question") or "")]))
    if eigen or opdracht:
        return eigen
    return next((tuple(a["periode"]) for a in state.get("subagenten") or [] if len(a.get("periode") or []) == 2), None)


def route_after_verify(b: Bouw, state: State) -> str:
    if state.get("overzicht"):
        # De tekst komt uit het overzicht zelf; een correctieronde zou het model alsnog laten
        # schrijven. Keurt de controle iets af, dan is dat een fout in `samenvatting` – zichtbaar in
        # het grounding-event, niet stil weggepoetst.
        return "finalize"
    if (not state.get("grounded", True) and b.settings.grounding_correct and not state.get("corrected")
            and not voorbij_laatste(b, state)):
        return "correct"
    return "finalize"

def _regelingen_buiten_graaf(b: Bouw, state: State, beweringen: list[str]) -> str:
    """Wat de correctie zegt over een regeling die het antwoord noemt en die niet in de kennisgraaf staat.

    Acceptatie 28 nov 2026 ("wat kun je vinden over box 3"): het antwoord noemde de Wet rechtsherstel box 3 en de
    Overbruggingswet box 3 uit eigen kennis, de correctie zei "haal het op met de tools", het model zocht alleen in de
    graaf en schreef "ik kan die regelingen hier niet opzoeken", met *Wetgeving buiten de kennisgraaf* aan. De herkenning
    vóór het model (`supervisie._buiten_graaf`) leest de vraag, en die noemde geen regeling. Hier zoekt de code dezelfde
    herkenning op het antwoord: met het BWB-id en de leestool erbij kan het model haar lezen, en een naam die het
    Basiswettenbestand niet kent, laat het weg. Alleen met de connector aan, en alleen voor een regeling die de controle
    al als bewering zag; anders leeg, en een storing ook.
    """
    if not any(x.startswith("de regeling ") for x in beweringen):
        return ""
    from ..buiten_graaf import plan_regel
    from .supervisie import _buiten_graaf

    genoemde = _buiten_graaf(b, state, state.get("answer") or "")
    onbekend = [g.naam for g in genoemde if g.onbekend]
    delen = [plan_regel(genoemde).strip()] if any(g.bwb_id for g in genoemde) else []
    if onbekend:
        delen.append(f"Het Basiswettenbestand kent geen geldende regeling met de naam {', '.join(onbekend)}: laat die weg.")
    return " ".join(delen)


def correct_node(b: Bouw, state: State) -> dict[str, Any]:
    """Eén herkansing op wat de groundingcontrole afkeurde.

    De controle keurt twee dingen af en die vragen een ándere correctie: `unsupported` (verzonnen
    vindplaatsen) en `niet_letterlijk` (tekst die als citaat is gepresenteerd maar niet letterlijk
    in de bron staat). Wie alleen naar `unsupported` kijkt, stuurt bij een antwoord dat alléén op
    het tweede struikelt een volledige extra LLM-call de deur uit met de instructie "je noemde
    verwijzing(en) `` die niet uit de graaf kwamen": een lege opsomming en een verwijt dat niet
    klopt.
    """
    writer = get_stream_writer()
    unsupported = state.get("unsupported") or []
    niet_letterlijk = state.get("niet_letterlijk") or []
    alle = state.get("beweringen") or []
    # Een letter uit een ander schrift (`gelezen.vreemd_schrift`) is geen feit zonder bron, maar een spelfout.
    spelling = [b.removeprefix("spelling: ") for b in alle if b.startswith("spelling: ")]
    ontbreekt = [b.removeprefix(RAPPORT_ONTBREEKT) for b in alle if b.startswith(RAPPORT_ONTBREEKT)]
    uitgesteld = [b for b in alle if b.startswith(UITGESTELD)]
    beweringen = [b for b in alle if not b.startswith(("spelling: ", RAPPORT_ONTBREEKT, UITGESTELD))]

    opdrachten: list[str] = []
    if spelling:
        opdrachten.append(f"Herstel de spelling: {', '.join(spelling)}. Verander daarvoor alleen dat woord.")
    if unsupported:
        opdrachten.append(
            f"Je noemde verwijzing(en) {', '.join(unsupported)} die niet uit de graaf-resultaten "
            "kwamen. Onderbouw ze met de tools of verwijder ze."
        )
    if niet_letterlijk:
        # Het fragment zelf mee, afgekapt: zonder de tekst weet het model niet wélk citaat het
        # moet herstellen, en met zeven lange passages loopt de prompt onnodig vol.
        passages = "; ".join(f'"{c[:120]}…"' if len(c) > 120 else f'"{c}"' for c in niet_letterlijk)
        opdrachten.append(
            f"Deze passages staan tussen aanhalingstekens maar niet letterlijk in de opgehaalde "
            f"tekst: {passages}. Herstel ze woord voor woord zoals ze in de bron staan, of "
            "verwijder de aanhalingstekens en geef het in je eigen woorden weer. Weglatingen met (...), "
            "eigen samenvattingen tussen [ ] en vet of cursief binnen een citaat maken het een "
            "parafrase – die presenteer je niet als citaat."
        )

    if ontbreekt:
        # Een rapport dat het antwoord niet behandelt, gaat er niet uit maar in (meting P01 na #1618). Een kop met het stuk
        # telt; alleen een aantal onder twijfel niet.
        opdrachten.append(
            f"Je antwoord behandelt {'; '.join(ontbreekt)} niet: het staat er hoogstens als aantal onder twijfel. Neem dat "
            "rapport mee zoals de andere: zijn gelezen stukken bij id of naam, met wat het rapport erover vond, in een "
            f"blok '{EXTERN_VELD}' (samen hoogstens {stukkengrens(state) or MAX_EXTERN} stukken; verdeel ze over de "
            "rapporten) of in het korte antwoord. Bracht het niets bruikbaars, zeg dan dat, en noem de stukken. Laat de rest van je antwoord staan.")
    if uitgesteld:
        opdrachten.append(uitstel_opdracht(uitgesteld))
    if beweringen and rapport_steun(state) is not None and not state.get("opdracht"):
        # Na een rapport kan de centrale agent een stuk niet zelf nalezen (`na_subagent`), dus "haal het op" kan hij niet
        # opvolgen, en herformuleerde hij de zin (E2E Rekeningafspraken, 16 nov 2026, B-3). Wat het rapport niet draagt,
        # gaat eruit; de wettekst van een bepaling mag hij nalezen (`NALEES_TOOLS`).
        opdrachten.append(
            f"Je schreef {', '.join(beweringen)}, maar het rapport van de subagent en wat je las dragen dat niet. Schrap "
            "die zinnen; herformuleer ze niet, want andere woorden maken het niet gelezen. Gaat een zin over wat een "
            "bepaling zelf regelt, lees haar dan met get_lid of get_artikel (hoogstens twee) of schrap de zin."
        )
    elif beweringen:
        opdrachten.append(
            f"Je schreef als feit {', '.join(beweringen)}, maar dat staat niet in wat je in deze beurt opgehaald of gelezen "
            "hebt. Haal het op met de tools en noem de bron, of laat het weg; schrijf geen datum, nummer, aantal of "
            "instantie uit eigen kennis."
        )
        if buiten := _regelingen_buiten_graaf(b, state, beweringen):
            opdrachten.append(buiten)
        if any(b.startswith("samenvatting van ") for b in beweringen):
            # Meting bundel 120, D01: HR:2023:1371 samengevat uit de conclusie die hem besprak, zonder dat te zeggen.
            opdrachten.append(
                "Ken je een stuk alleen uit een ander stuk dat je wel las, zeg dat dan in de kop of in de zin: "
                "\"volgens <het gelezen stuk> …\". Anders noem je het alleen.")
    wat = " en ".join(
        deel for deel in (
            "niet-onderbouwde verwijzingen" if unsupported else "",
            "citaten die niet letterlijk zijn" if niet_letterlijk else "",
            "feiten zonder bron" if beweringen else "",
            "een spelfout" if spelling else "",
            "een rapport dat ontbreekt" if ontbreekt else "",
            "een stap die al klaarstond" if uitgesteld else "",
        ) if deel
    )
    _stap(writer, "Correctie", f"antwoord bijstellen op {wat}")
    # Het bericht staat als user-bericht in de historie, maar komt van de controle. Zonder die
    # afbakening antwoordde het model de jurist met "U heeft gelijk …" over het afgekeurde citaat:
    # dat meta-antwoord werd het zichtbare antwoord én het laatste wat Lex in die beurt "zei", zodat
    # een vervolgvraag ("en lid 2?") op het citaat werd betrokken in plaats van op de vraag.
    return {
        "messages": [{"role": "user", "content": CORRECTIE + " ".join(opdrachten) + _HERSCHRIJF}],
        "corrected": True,
        "answer": "",
        "antwoord": {},
        # Het rapport van een subagent hoort bij het antwoord dat de correctie vervangt: zonder antwoord geen rapport.
        "rapport": {},
    }


_HERSCHRIJF = (
    "\n\nDit bericht komt van de brongetrouwheidscontrole, niet van de jurist; de jurist ziet het niet. "
    "Schrijf je VOLLEDIGE antwoord op de oorspronkelijke vraag opnieuw, met deze correctie verwerkt – "
    "je nieuwe antwoord vervangt het vorige; rondde je af met een sjabloontool, doe dat dan opnieuw. Reageer niet op deze melding: geen 'u heeft gelijk', geen "
    "excuus, geen verwijzing naar het vorige antwoord."
)

def met_documentpassages(bronnen: list[dict[str, Any]], antwoord: str, trace) -> list[dict[str, Any]]:
    """Een documentbron krijgt de plek van het citaat op haar pagina (`start`, `eind`), als het antwoord er een citeert,
    tussen aanhalingstekens of als blokcitaat (nameting acceptatie 2 dec 2026: een blokcitaat kreeg geen plek). Alleen bij documentbronnen, zodat de vorm van elke andere bron gelijk blijft."""
    if not any(b.get("brontype") == "document" for b in bronnen):
        return bronnen
    from ..documenten import passages
    from ..grounding import _blockquotes, _citaten

    plekken = passages(antwoord, _citaten(antwoord) + _blockquotes(antwoord), trace)
    return [{**b, "start": plekken[b["uri"]][0], "eind": plekken[b["uri"]][1]}
            if b.get("brontype") == "document" and b.get("uri") in plekken else b for b in bronnen]


def hergebruikte_bronnen(register, antwoord: str, al) -> list:
    """Bronnen uit het register die het antwoord noemt en die er nog niet staan: wettekst als het antwoord haar regeling
    (BWB-id) noemt, een pagina van een eigen document als het haar vindplaats (`doc:<id>:p<n>`) of het document noemt.

    Zonder de documentpagina's bleef de bronnenlijst leeg bij een vervolgvraag die een eerder gelezen pagina citeerde
    (bevinding B1, proef op acceptatie 1 dec 2026): de controle vond het citaat in het register, de lijst niet."""
    from ..grounding import _BWB_RE, _genoemd, genoemd_extern

    bwbs = set(_BWB_RE.findall(antwoord or ""))
    docs = {i for i in genoemd_extern(antwoord or "") if i.startswith("doc:")}
    if not bwbs and not docs:
        return []
    bekend = {s.uri for s in al}
    uit = []
    for s in collect_sources([(n, t) for n, t in register]):
        if s.uri in bekend:
            continue
        if s.brontype == "document":
            if _genoemd(s, docs):
                uit.append(s)
                bekend.add(s.uri)
        elif (m := _BWB_RE.search(s.uri)) and m.group(0) in bwbs:
            uit.append(s)
            bekend.add(s.uri)
    return uit


#: Woorden die alleen in de werking van Lex bestaan, nooit in een antwoord aan de jurist: het sjabloon en zijn tools.
_INTERN = re.compile(
    r"\b(?:sjablo(?:on|nen)\w*|antwoord_(?:bepaling|duiding|extern|begrip|annotaties)|brongetrouwheidscontrole"
    # Systeemtaal over de eigen werking (Bekendmakingen B15, 11 nov 2026: "de regels van deze werkplek").
    r"|(?:de\s+)?regels\s+van\s+(?:deze|de)\s+werkplek|systeemprompt|mijn\s+instructies|toolaanroep\w*"
    # Wat het model zegt als het vaste antwoord niet lukte, over de vorm in plaats van over de wet (wetgeving_live ronde
    # 2, I13: "Ik geef de uitleg daarom in tekst, met verwijzing naar de gelezen stukken."; I28: "Ik geef de vergelijking
    # daarom in tekst weer").
    r"|(?:ik\s+geef|geef\s+ik)\s+(?:de|het|mijn|deze)\s+\w+\s+(?:daarom\s+|dus\s+|hier\s+)?in\s+(?:gewone\s+|vrije\s+)?tekst"
    r"|(?:de\s+)?code\s+herkent\s+(?:ze|het|dit|deze)\b"
    # Een tool als vertelstem (ronde 4, I20: "De tool meldt uitdrukkelijk dat …"): de jurist kent geen tools, alleen bronnen.
    r"|(?:de|deze|die|een|mijn)\s+(?:zoek|lees)?tools?\b"
    # Een grens van de code als reden (ronde 5, I12: "kon vanwege de limiet van 25 stukken per bron niet volledig worden
    # opgenomen in de stukkenlijst"): de jurist ziet de lijst, niet de grens van het blok.
    r"|(?:de\s+)?limiet\s+van\s+\d+|stukkenlijst\w*)\b",
    re.IGNORECASE)
_ZIN = re.compile(r"[^.!?\n]*[.!?]?[ \t]*")


def _lex_zonder_interne_taal(antwoord: dict[str, Any]) -> dict[str, Any] | None:
    """Het sjabloon met de blokken van Lex (`door: "lex"`) zonder interne taal, of None als er niets te halen was. Een
    blok dat zo leeg wordt, valt weg."""
    gewijzigd, blokken = False, []
    for blok in antwoord.get("blokken") or []:
        if blok.get("door") == "lex":
            blok = dict(blok)
            if isinstance(blok.get("tekst"), str) and (t := zonder_interne_taal(blok["tekst"])) != blok["tekst"]:
                gewijzigd, blok["tekst"] = True, t
                if not t:
                    continue
            if isinstance(blok.get("punten"), list):
                punten = [p for p in (zonder_interne_taal(str(x)) for x in blok["punten"]) if p]
                if punten != blok["punten"]:
                    gewijzigd, blok["punten"] = True, punten
                    if not punten:
                        continue
        blokken.append(blok)
    return {**antwoord, "blokken": blokken} if gewijzigd else None


def zonder_interne_taal(tekst: str) -> str:
    """De tekst zonder de zinnen die over de interne werking gaan (het sjabloon, de tool, de controle). Per regel en per
    zin, zodat de rest van het antwoord blijft staan; een regel die zo leeg wordt, vervalt."""
    if not _INTERN.search(tekst or ""):
        return tekst
    regels = []
    for regel in tekst.split("\n"):
        if not _INTERN.search(regel):
            regels.append(regel)
            continue
        rest = "".join(z for z in _ZIN.findall(regel) if z and not _INTERN.search(z)).strip()
        if rest:
            regels.append(rest)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(regels)).strip()


def afbakening_regel(state: State, antwoord: str) -> str:
    """De regel uit code over wat een subagent zelf afbakende zonder dat de jurist het vroeg (`Afloop.afbakening`), of
    leeg: bij een subagent zelf, zonder afbakening, of als het antwoord elke waarde al noemt."""
    if state.get("opdracht"):
        return ""
    punten = list(dict.fromkeys(p for a in state.get("subagenten") or [] for p in a.get("afbakening") or []))
    tekst = antwoord.casefold()
    if not punten or all(p.split(": ", 1)[-1].casefold() in tekst for p in punten):
        return ""
    return ("De subagent beperkte het zoeken zelf, zonder dat je daarom vroeg: " + "; ".join(punten)
            + ". Wil je dat breder, zeg het dan.")


def zelf_beantwoord_regel(state: State) -> str:
    """De regel uit code over de vragen van een subagent die Lex zelf beantwoordde uit wat er lag (`Afloop.zelf_beantwoord`):
    de jurist ziet wat er voor hem gekozen is, en kan het rechtzetten."""
    if state.get("opdracht"):
        return ""
    paren = [p for a in state.get("subagenten") or [] for p in a.get("zelf_beantwoord") or []]
    if not paren:
        return ""
    return ("De subagent vroeg iets wat al in het dossier of in dit gesprek stond; Lex antwoordde voor je: "
            + "; ".join(f"{p['vraag']} → {p['antwoord']}" for p in paren) + ". Klopt dat niet, zeg het dan.")


def code_regels(state: State, antwoord: str) -> str:
    """Wat de code onder het antwoord zet over het werk van een subagent: een zelf gekozen afbakening en zelf beantwoorde
    vragen."""
    return " ".join(r for r in (afbakening_regel(state, antwoord), zelf_beantwoord_regel(state)) if r)


#: Een blokcitaat in een tekstantwoord: dan citeerde Lex zelf, en voegt de code niets toe.
_EIGEN_CITAAT = re.compile(r"^\s*>", re.M)


def met_rapportcitaten(state: State, tekst: str) -> Antwoord | None:
    """Een tekstantwoord van de centrale agent na een rapport `klaar`, zonder eigen citaat, met de citaten die het rapport
    uit de wettekst toonde (`State.rapport_citaten`, door de code uit de bron gevuld), of None. Niet bij een sjabloon,
    een subagent zelf, een open vraag of een rapport dat niet afrondde: dan is de tekst uit code."""
    from bronmodel.antwoord import Citaat, Citaten, Toelichting

    if (state.get("antwoord") or state.get("opdracht") or not tekst.strip() or _EIGEN_CITAAT.search(tekst)
            or {a.get("uitkomst") for a in state.get("subagenten") or [] if not a.get("rapport")} & NIET_AF
            or tekst.strip() in (VRAAG_VAN_SUBAGENT, SUBAGENT_AFGESLOTEN)):
        return None
    if citaten := state.get("rapport_citaten"):
        try:
            items = [Citaat.model_validate(c) for c in citaten]
        except ValueError:
            return None
    elif state.get("specialist") in ("centraal", "centraal_breed"):
        # Zonder rapport: per kop die een gelezen bepaling noemt, de zin uit die bepaling die de alinea draagt (A6 eind,
        # F05: de Leidraad 24.1–24.6 goed samengevat, zonder één citaat; `agent/tekstcitaten.py`).
        from ..tekstcitaten import uit_tekst

        if not (items := uit_tekst(tekst, controletrace(state))):
            return None
    else:
        return None
    return Antwoord(sjabloon="duiding", blokken=[Toelichting(tekst=tekst.strip()), Citaten(items=items)])


def antwoord_uit_code(state: State) -> bool:
    """Komt de hele tekst van het antwoord uit de code, zonder een zin van het model?

    Dan beweert het antwoord niets dat de controle kan toetsen, en is "geen vindplaats of citaat" geen melding waard (het
    `grounding`-event krijgt `door: "code"`). Dat geldt voor de lijstroute (een lijstcommando: een vaste zin bij een lijst
    uit code) en voor een sjabloon met alleen blokken die de controle niet leest (`NIET_GETOETST`: gevonden stukken, een
    leemte, afgeleide duiding), zoals de lijstroute van een bron (`nodes/bron_lijst.py`). Eén regel, niet per commando.
    """
    if state.get("lijst_route") or state.get("keuze_route") or state.get("diagram_route"):
        return True
    blokken = (state.get("antwoord") or {}).get("blokken") or []
    return bool(blokken) and all(blok.get("soort") in NIET_GETOETST for blok in blokken)


def afgelegd_pad(state: State, bronnen: list[dict[str, Any]]) -> dict[str, Any]:
    """Het pad van deze beurt uit de aanroepen en hun resultaten (plan kennis-retrieval X3a, `agent/pad.py`), met de
    bronnen van het antwoord en de doelen van het sjabloon als 'gebruikt'. Een storing kost alleen het pad."""
    from .. import pad as padmodule

    try:
        messages = state.get("messages") or []
        aanroepen = padmodule.aanroepen_uit(messages[beurt_start(messages, state.get("question", "")):])
        doelen = [str(d.get("iri") or "") for blok in (state.get("antwoord") or {}).get("blokken") or []
                  for d in blok.get("doelen") or [] if isinstance(d, dict)]
        ids = [str(b.get("uri") or b.get("iri") or "") for b in bronnen] + doelen
        labels = {str(b.get("uri") or ""): ", ".join(x for x in (b.get("regeling"), b.get("label")) if x)
                  for b in bronnen if b.get("uri")}
        return padmodule.bouw(aanroepen, ids, labels, state.get("answer", "") or "")
    except Exception:  # noqa: BLE001 – het pad is een weergave; het antwoord gaat altijd door
        logger.warning("pad niet gebouwd", exc_info=True)
        return {}


def finalize_node(b: Bouw, state: State) -> dict[str, Any]:
    writer = get_stream_writer()

    # Vangnet tegen een stil leeg antwoord. Dat kan gebeuren als de agent een lege tekstbeurt
    # levert, of nadat correct_node het antwoord heeft gewist voor een grounding-correctie die
    # daarna niets oplevert. De gebruiker zag dan alleen de bronnen en de frontend-fallback
    # "(geen antwoord)" – zonder spoor in de logs. Liever een eerlijke melding, en altijd een
    # logregel zodat het volgende geval terug te vinden is.
    antwoord = state.get("answer", "") or ""
    if state.get("antwoord") and (blokken := _lex_zonder_interne_taal(state["antwoord"])) is not None:
        # Een sjabloon: alleen wat Lex schreef (toelichting, kort antwoord, twijfel) kan interne taal dragen; de rest komt
        # uit de bron. Daarna de vaste tekst opnieuw, zodat tekst en blokken gelijk blijven.
        logger.warning("interne taal uit het antwoord gehaald", extra={"categorie": "functioneel",
                                                                         "run_id": state.get("run_id", "")})
        schoon_antwoord = Antwoord.model_validate(blokken)
        antwoord = antwoord_tekst(schoon_antwoord)
        state = {**state, "antwoord": schoon_antwoord.model_dump(), "answer": antwoord}
    if not state.get("antwoord") and (schoon := zonder_interne_taal(antwoord)) != antwoord:
        # Na een geweigerd sjabloon schreef het model de weigering naar de jurist ("Het sjabloon detecteert elke
        # verwijzing …", iteratie ronde 1, I28). Interne taal hoort nooit in het antwoord; de zin gaat eruit, met een spoor.
        logger.warning("interne taal uit het antwoord gehaald", extra={"categorie": "functioneel",
                                                                         "run_id": state.get("run_id", "")})
        antwoord = schoon
        state = {**state, "answer": antwoord}
    if (met := met_rapportcitaten(state, antwoord)) is not None:
        # Een tekstantwoord na een rapport: de citaten die het rapport uit de wettekst toonde, eronder (A6 run 2, S03 en
        # S04: het sjabloon weigerde, en de jurist zag geen wettekst).
        antwoord = antwoord_tekst(met)
        state = {**state, "antwoord": met.model_dump(), "answer": antwoord}
    if antwoord.strip() and (regel := code_regels(state, antwoord)):
        # Een afbakening die de jurist niet koos, staat uit code onder het antwoord (meting bundel 120, D01: ze stond in
        # het rapport, en het antwoord noemde haar niet).
        if state.get("antwoord"):
            blok = {"soort": "toelichting", "kop": "Over het werk van de subagent", "tekst": regel}
            blokken = {**state["antwoord"], "blokken": [*(state["antwoord"].get("blokken") or []), blok]}
            schoon_antwoord = Antwoord.model_validate(blokken)
            antwoord = antwoord_tekst(schoon_antwoord)
            state = {**state, "antwoord": schoon_antwoord.model_dump(), "answer": antwoord}
        else:
            antwoord = f"{antwoord.rstrip()}\n\n{regel}"
            state = {**state, "answer": antwoord}
    if not antwoord.strip():
        reden = "grounding-correctie leverde geen antwoord" if state.get("corrected") else "lege antwoordbeurt"
        logger.warning(
            "leeg antwoord in finalize",
            extra={
                "reden": reden,
                "turns": state.get("turns", 0),
                "specialist": state.get("specialist"),
                "grounded": state.get("grounded", True),
                "unsupported": state.get("unsupported", []),
                "bronnen": len(state.get("source_trace", []) or []),
            },
        )
        antwoord = (
            "Ik kon op basis van de geraadpleegde bronnen geen antwoord formuleren. "
            "De gevonden bronnen staan hieronder; stel de vraag eventueel gerichter "
            "(bijvoorbeeld met een specifiek artikel of lid)."
        )
        state = {**state, "answer": antwoord}

    # De enige plek in de antwoordketen die `token` uitstuurt: dit is de tekst die de controle zag. Een
    # controle die volgt op publicatie houdt niets tegen, en een tekst blijft dan naast zijn correctie
    # staan. Keurde de laatste ronde hem af, dan gaat hij mee met het oordeel in het grounding-event.
    if state.get("antwoord"):
        # De rang en de geldigheid van de regelingen die het antwoord toont (ADR-020, F2): uit de graaf, door de code.
        state = {**state, "antwoord": met_rang(state["antwoord"], b.graph)}
        # Wettekst die op de peildatum niet gold: het antwoord zegt het, uit code (X4c, ADR-020 §6). Was de tekst de vaste
        # Markdown van de blokken, dan komt de leemte er ook in: de tekst is wat de werkplek kopieert en bewaart (meting
        # ADR-020 op acceptatie, 4 dec 2026: BK-17 had de leemte in de blokken, niet in de tekst).
        voor = state["antwoord"]
        state = {**state, "antwoord": met_leemte(voor, state, b.graph)}
        if state["antwoord"] is not voor and antwoord == antwoord_tekst(Antwoord.model_validate(voor)):
            antwoord = antwoord_tekst(Antwoord.model_validate(state["antwoord"]))
            state = {**state, "answer": antwoord}
        writer({"type": "antwoord", "antwoord": state["antwoord"]})
    writer({"type": "token", "content": antwoord})
    if open_ := open_vraag(state.get("subagenten") or []):
        # Een subagent wacht op een antwoord dat de centrale agent niet had (ADR-016 §A4): de beurt eindigt met zijn
        # eerste vraag als kaart, uit code. Een klik gaat zonder model naar `subagent_vervolg`.
        writer({"type": "vraagkaart", "vraagkaart": vraagkaart(open_["delegatie_id"], open_["vragen"], 1)})
    elif aanbod := open_aanbod(state.get("subagenten") or []):
        # Een aanbod uit code ("Zal ik verder lezen?"): het antwoord staat al, de kaart is een keuze eronder.
        writer({"type": "vraagkaart", "vraagkaart": vraagkaart(aanbod["delegatie_id"], aanbod["vragen"], 1,
                                                                aanbod=True)})

    if state.get("overzicht"):
        # De overzichtsroute: de bronnen zijn de vindplaatsen van het overzicht, en hangen dus niet af
        # van de tekst – geen cureren op de proza, geen bronnen van eerder.
        sources = collect_sources([(OVERZICHT_TOOL, overzicht_bronrijen(state["overzicht"]))])
    elif state.get("antwoord"):
        # Een sjabloon draagt zijn vindplaatsen zelf; cureren op de proza heeft dan geen zin. Zonder doelen (een
        # leemte) rust de toelichting op wat er verder is opgehaald, en dat moet herleidbaar blijven.
        # Een vervolgvraag kan op een eerdere beurt rusten, dus de doelen zoek je in de hele controletrace.
        # Een regeling opzoeken is geen bron: daarmee vond Lex alleen het BWB-id.
        # Een stuk waaruit het blok `extern` citeert, is ook een vindplaats van het antwoord: met doelen viel het anders
        # weg (meting bekendmakingen B04: alleen art. 36 lid 2, niet het gelezen Stb. 2010, 176).
        doelen = ({d["iri"] for d in state["antwoord"].get("doelen") or []}
                  | ({b["id"] for b in state["antwoord"].get("blokken") or []
                      if b.get("soort") == "extern" and b.get("id")} if state["antwoord"].get("doelen") else set()))
        sources = ([s for s in collect_sources(controletrace(state)) if s.uri in doelen] if doelen
                   else collect_sources([(n, t) for n, t in state.get("source_trace", []) if n not in _OPZOEKTOOLS]))
    else:
        sources = collect_sources(state.get("source_trace", []))
        # Bronnen uit eerdere beurten alleen als het antwoord hun regeling noemt: anders vult elke
        # vervolgvraag de lijst met alles wat het gesprek ooit ophaalde.
        sources += hergebruikte_bronnen(state.get("bronregister") or [], state.get("answer", ""), sources)
        if b.settings.curate_sources:
            # De namen eerst: een regeling die het antwoord bij naam noemt, is aangehaald (K13, ronde 4). De namen staan
            # in een cache per proces, dus de aanroep hieronder vraagt niets opnieuw.
            sources = curate_sources(met_regelingnamen(b.graph, sources), state.get("answer", ""))
    if not state.get("overzicht"):
        # Een bron naast de wet alleen als ze gelezen en genoemd is; een zoekresultaat is geen bron (ADR-013).
        geciteerd = frozenset(b["id"] for b in (state.get("antwoord") or {}).get("blokken") or []
                              if b.get("soort") == "extern" and b.get("id"))
        sources = alleen_gelezen_extern(sources, controletrace(state), state.get("answer", ""),
                                        state.get("question", ""), geciteerd)
        # Wettekst die alleen gevonden is, naast wat er wél gelezen is, ook (acceptatie 19 nov 2026, "derdenbeslag").
        doelen_iri = frozenset(d["iri"] for d in (state.get("antwoord") or {}).get("doelen") or [] if d.get("iri"))
        sources = alleen_gelezen_wettekst(sources, state.get("answer", ""), doelen_iri)
    # De namen van de regelingen in de lijst (één query per beurt; na het cureren al uit de cache).
    sources = met_regelingnamen(b.graph, sources)
    if not state.get("overzicht"):
        # In de overzichtsroute zijn de vindplaatsen van het overzicht het antwoord zelf.
        sources = alleen_genoemde_regelingen(sources, state.get("answer", ""))
        # De afleidingsregels waarop het antwoord rust (laatste meting na #1797: V2 had geen bronnen): de regelkaart.
        getoond = [x["id"] for blok in (state.get("antwoord") or {}).get("blokken") or [] if blok.get("soort") == "regels"
                   for x in blok.get("items") or []]
        gezien = {s.uri for s in sources}
        sources += [s for s in regel_bronnen(state.get("source_trace", []), state.get("answer", ""), getoond)
                    if s.uri not in gezien]
    src_dicts = met_documentpassages([s.model_dump() for s in sources], state.get("answer", ""), controletrace(state))
    pad = afgelegd_pad(state, src_dicts)
    if pad:
        # Het pad uit de trace (X3a): in het denkproces als korte route, en als event voor de graaf-tab.
        _stap(writer, "Lex", f"pad: {pad['route']}")
        writer({"type": "pad", "pad": pad})
    _stap(writer, "Klaar", f"{len(src_dicts)} bron" + ("nen" if len(src_dicts) != 1 else ""))
    writer({"type": "sources", "sources": src_dicts})
    uit_code = antwoord_uit_code(state)
    writer({
        "type": "grounding",
        "grounded": state.get("grounded", True),
        "cited": state.get("cited", 0),
        "unsupported": state.get("unsupported", []),
        "niet_letterlijk": state.get("niet_letterlijk", []),
        # Zonder controle (de lijstroute) is er niets getoetst: onbepaald, en `door` zegt waarom dat geen melding vraagt.
        "niveau": state.get("grounding_niveau") or ("onbepaald" if uit_code else "gegrond"),
        **({"door": "code"} if uit_code else {}),
        **({"afgekapt": True} if state.get("afgekapt") else {}),
        **({"onbevestigd": state["onbevestigd"]} if state.get("onbevestigd") else {}),
        # De zinnen van de toelichting die op niets rusten dat het antwoord toont: de werkplek markeert ze als interpretatie.
        **({"interpretatie": state["interpretatie"]} if state.get("interpretatie") else {}),
        **({"vermeld": state["vermeld"]} if state.get("vermeld") else {}),
    })
    # entiteit-tier: alleen nieuwe IRI's toevoegen (append-reducer + dedup).
    existing = set(state.get("entities_seen") or [])
    new = [s["uri"] for s in src_dicts if s["uri"] not in existing]
    upd: dict[str, Any] = {"sources": src_dicts, "entities_seen": new,
                           "bronregister": bij(state.get("bronregister"), state.get("source_trace")),
                           "focus": na_antwoord(state.get("focus"), state.get("specialist", ""),
                                                [s["uri"] for s in src_dicts],
                                                genoemd_in_antwoord(state.get("antwoord"), state.get("answer", ""), src_dicts))}
    return upd
