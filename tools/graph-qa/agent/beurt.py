"""
De beurt-driver: vangt de eventstroom op en legt de uitkomst vast.

De driver staat achter de run, niet in de browser: een gesloten tabblad mag het werk van een beurt
niet kosten.

Bewust **buiten** de LangGraph-code: de driver leest alleen de eventstroom van `answer_stream`, dus
`orchestrator.py` blijft ongemoeid. Dat scheelt risico op de plek waar het duurst is.

Twee volgorde-eisen die je niet mag omdraaien:

1. **`done` gaat er pas uit als er is weggeschreven.** Anders ziet een client die precies op dat
   moment herlaadt noch de lopende run, noch het bericht – en dan lijkt de beurt verdampt.
2. **Er wordt pas aan het eind geschreven.** `emit_node` is terminaal: vóór dat punt zijn er geen
   elementen. Een laag die al bij het `doel`-event ontstond, zou bij elke afgebroken run als leeg
   skelet in de werkvoorraad blijven staan.

Een annotatiebeurt schrijft één batch naar de gedeelde laag van de bronnode
(`POST /v1/annotatie/lagen/batch`), idempotent op het run-id. De bronstand (`snapshot_id`,
`verwachte_revisies`) reist mee op het `doel`-event.
"""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .annotatie import sleutel_van
from .config import Settings
from .contextopbouw import contextopbouw
from .models import Verbruiksmeter
from .narratie import denk_bij
from .nodes.annotatie_samenvatting import vervangen_zin
from .wetsanalyse_api import GesprekVerdwenen, WetsanalyseApi, WetsanalyseApiFout

logger = logging.getLogger("graph_qa.beurt")


def _titel(doel: dict[str, Any]) -> str:
    """Het leesbare label van de annotatie, zoals de werkplek het toont: het label van de bronnode,
    anders opgebouwd uit regeling, artikel en lid.

    Reist mee met het bericht zodat de chip in het gesprek zichzelf kan benoemen als de annotatie
    later verwijderd wordt – er is geen foreign key die dat afdwingt."""
    if doel.get("label"):
        return str(doel["label"])
    naam = doel.get("citeertitel") or doel.get("bwbId") or ""
    lid = doel.get("lid") or ""
    return f"{naam} – art. {doel.get('artikel', '')}" + (f" lid {lid}" if lid else "")


def annotatie_artefact(doel: dict[str, Any], titel: str) -> dict[str, Any]:
    """Het artefact van een annotatiebeurt: de bronnode in de vorm van `api/app/gesprek_contracts.Artefact`."""
    return {"soort": "annotatie", "titel": titel,
            "ref": {"bron_iri": doel["bron_iri"], "label": doel.get("label", ""),
                    "snapshot_id": doel.get("snapshot_id", "")}}


def werkgebied_artefact(werkgebied: dict[str, Any]) -> dict[str, Any]:
    """Het artefact van een werkgebied dat Lex in het gesprek samenstelde (activiteit 1)."""
    return {"soort": "werkgebied", "titel": str(werkgebied.get("naam", ""))[:300],
            "ref": {"werkgebied_id": werkgebied["id"]}}


def deelvraag_artefact(werkgebied_id: str, deelvraag: dict[str, Any]) -> dict[str, Any]:
    """Het artefact van één deelvraag (F3d): het paneel toont haar stand, bronnen, kandidaten en de
    voorstellen die haar vervangen."""
    return {"soort": "deelvraag", "titel": str(deelvraag.get("vraag", ""))[:300],
            "ref": {"werkgebied_id": werkgebied_id, "deelvraag_id": str(deelvraag["id"])}}


def werkgebied_tekst(werkgebied: dict[str, Any]) -> str:
    """Wat Lex zegt na het aanmaken; uit het werkgebied, geen model. Het werkgebied legt vast wat je onderzoekt; de
    bronnen per deelvraag komen daarna uit de bronselectie, en daar gaat Lex meteen mee verder (`vervolg`)."""
    naam = werkgebied.get("naam", "")
    zin = f"Werkgebied *{naam}* is aangemaakt; je vindt het bij Werkgebieden."
    n = len([d for d in werkgebied.get("deelvragen") or [] if d.get("status", "actief") == "actief"])
    if n:
        zin += f" Het heeft {n} {'deelvraag' if n == 1 else 'deelvragen'}. We gaan meteen verder met de bronnen per deelvraag."
    elif werkgebied.get("analysevraag"):
        zin += " We gaan meteen verder met de bronnen bij de analysevraag."
    return zin


def vervolg_na_aanmaken(werkgebied: dict[str, Any]) -> dict[str, Any] | None:
    """Lex gaat zelf door met de bronselectie (besluit 4 nov 2026): de werkplek stuurt dit als een klik op *Bepaal de
    bronnen per deelvraag*, één keer en alleen live. Zonder deelvragen en analysevraag is er geen vertrekpunt."""
    actief = any(d.get("status", "actief") == "actief" for d in werkgebied.get("deelvragen") or [])
    if not (actief or (werkgebied.get("analysevraag") or "").strip()):
        return None
    return {"actie": "bronselectie", "werkgebied_id": werkgebied["id"]}


async def _maak_werkgebied(api: WetsanalyseApi, verzoek: dict[str, Any], gesprek_id: str = "") -> dict[str, Any]:
    """Het werkgebied bij de api, idempotent op de intake-id: een herhaling na een storing maakt niets dubbel. Het
    draagt het dossier, de deelvragen, het zoekbereik en de gebeurtenis; bronnen kiest de bronselectie. Met het
    gesprek erbij zet de api dat gesprek onder het nieuwe werkgebied, los van de werkplek in de browser."""
    invoer = dict(verzoek["werkgebied"])
    if gesprek_id:
        invoer["gesprek_id"] = gesprek_id
    return await api.maak_werkgebied(invoer)


KOPPELING_MISLUKT = ("De stappen van het scenario koppelde ik niet aan de deelvragen: de wetsanalyse-api haperde. Koppel ze "
                     "in het scenario, of vraag het me opnieuw.")
SCENARIO_MISLUKT = ("Het juridisch scenario kon ik niet aanmaken; het werkgebied staat er wel. Vraag me het scenario op te "
                    "stellen (Vraag Lex), dan maak ik het opnieuw.")


async def _maak_scenario(api: WetsanalyseApi, verzoek: dict[str, Any], werkgebied: dict[str, Any]) -> str:
    """Het happy scenario na het werkgebied (G10c): `POST …/scenarios` met herkomst `lex` (een concept), daarna de
    koppelingen van zijn stappen met de deelvragen. Idempotent op de intake: het werkgebied is dat al (de `intake_id`),
    en heeft het al een happy scenario (een herhaling na een storing), dan komt er geen tweede; de koppelingen
    vervangen, dus herhalen is gelijk. Geeft de zin voor de jurist, leeg als alles lukte of er geen scenario was."""
    scenario = verzoek.get("scenario")
    if not scenario:
        return ""
    wid = str(werkgebied["id"])
    try:
        bestaand = next((x for x in await api.lijst_scenarios(wid) if x.get("happy")), None)
        if bestaand is None:
            inhoud = dict(scenario["inhoud"])
            voorbeelden = werkgebied.get("praktijkvoorbeelden") or []
            if not inhoud.get("praktijkvoorbeeld_id") and voorbeelden:
                inhoud["praktijkvoorbeeld_id"] = str(voorbeelden[0].get("id") or "")
            bestaand = await api.maak_scenario(wid, inhoud)
    except (WetsanalyseApiFout, httpx.HTTPError):
        # Ook een weggevallen verbinding (review dec 2026, GK8): het werkgebied staat er, dus geen kale storing.
        logger.warning("intake: scenario niet aangemaakt", extra={"categorie": "technisch"}, exc_info=True)
        return " " + SCENARIO_MISLUKT
    n = len((bestaand.get("inhoud") or {}).get("stappen") or [])
    zin = (f" Het happy scenario ({bestaand.get('sid') or 'S01'}, {n} {'stap' if n == 1 else 'stappen'}) staat als "
           "concept bij het werkgebied.")
    try:
        await _koppel(api, wid, bestaand, verzoek.get("koppelingen") or [], werkgebied)
    except (WetsanalyseApiFout, httpx.HTTPError):
        # Het scenario bestaat wel: zeg dat, en alleen wat er niet lukte.
        logger.warning("intake: koppelingen van het scenario niet gezet", extra={"categorie": "technisch"}, exc_info=True)
        return zin + " " + KOPPELING_MISLUKT
    return zin


async def _koppel(api: WetsanalyseApi, werkgebied_id: str, scenario: dict[str, Any], koppelingen: list[dict[str, Any]],
                  werkgebied: dict[str, Any]) -> None:
    """Per stap (index in het scenario) de deelvragen (tekst) als koppeling; een deelvraag die er niet (meer) is, telt
    niet."""
    from bronmodel.taal import normaliseer_vraag

    stappen = (scenario.get("inhoud") or {}).get("stappen") or []
    ids = {normaliseer_vraag(d.get("vraag", "")): str(d["id"]) for d in werkgebied.get("deelvragen") or []
           if d.get("id") and d.get("status", "actief") == "actief"}
    for k in koppelingen:
        i = int(k.get("stap", -1))
        dv = [ids[x] for v in k.get("deelvragen") or [] if (x := normaliseer_vraag(v)) in ids]
        if 0 <= i < len(stappen) and stappen[i].get("id") and dv:
            await api.koppel_stap(werkgebied_id, str(scenario["id"]), str(stappen[i]["id"]), list(dict.fromkeys(dv)))


async def _schrijf_scenario(api: WetsanalyseApi, werkgebied_id: str, verzoek: dict[str, Any] | None) -> str:
    """Het scenario bij het aanvullen (G10c): een nieuw scenario (happy of variant) of een nieuwe revisie van het happy
    scenario. Geeft de zin voor de jurist."""
    if not verzoek:
        return ""
    try:
        if verzoek["soort"] == "wijzig":
            uit = await api.wijzig_scenario(werkgebied_id, verzoek["scenario_id"], int(verzoek["verwachte_revisie"]),
                                            verzoek["inhoud"])
            return f" {uit.get('sid') or 'Het scenario'} heeft een nieuwe revisie ({uit.get('revisie', '')}), als concept."
        uit = await api.maak_scenario(werkgebied_id, verzoek["inhoud"])
        wat = "Het happy scenario" if verzoek["inhoud"].get("happy") else "De variant"
        return f" {wat} ({uit.get('sid') or ''}) staat als concept bij het werkgebied."
    except WetsanalyseApiFout as fout:
        logger.warning("aanvullen: scenario niet geschreven", extra={"categorie": "technisch", "http_status": fout.status})
        if fout.status == 412:
            return (" Het scenario is niet opgeslagen: iemand anders wijzigde het intussen. Vraag me het opnieuw op te "
                    "stellen.")
        return " Het scenario kon ik niet opslaan; vraag me het opnieuw op te stellen."


def wijzig_tekst(werkgebied: dict[str, Any], wijzigingen: list[dict[str, Any]]) -> str:
    """Wat Lex zegt na het aanvullen: welke velden, ingevuld of gewijzigd; uit de wijziging, geen model."""
    delen = [f"{w['label'].lower()} {'gewijzigd' if (w.get('toen') or '').strip() else 'ingevuld'}" for w in wijzigingen]
    lijst = delen[0] if len(delen) == 1 else ", ".join(delen[:-1]) + " en " + delen[-1]
    return (f"Het dossier van *{werkgebied.get('naam', '')}* is aangepast: {lijst}. "
            "De wijziging staat in de historie van het werkgebied.")


async def _wijzig_werkgebied(api: WetsanalyseApi, verzoek: dict[str, Any]) -> dict[str, Any]:
    """Het dossier aanpassen tegen de revisie waarop de analist begon (412 als die intussen veranderde). Verandert alleen
    het scenario (geen veld van het werkgebied), dan blijft het werkgebied zoals het is."""
    if not verzoek.get("wijziging"):
        return await api.haal_werkgebied(verzoek["werkgebied_id"])
    return await api.wijzig_werkgebied(verzoek["werkgebied_id"], {"verwachte_revisie": verzoek["verwachte_revisie"],
                                                                  **verzoek["wijziging"]})


# Events die precies één veld van de schrijver vervangen: type → (veld, sleutel in het event, leeg).
_VERVANG: dict[Any, tuple[str, str, type]] = {
    "sources": ("bronnen", "sources", list),
    "doel": ("doel", "doel", dict),
    "run": ("run", "run", dict),
    "kandidaten": ("kandidaten", "kandidaten", list),
    "hergebruik": ("hergebruik", "hergebruik", dict),
    "dekking": ("dekking", "dekking", dict),
    "overzicht": ("overzicht", "overzicht", dict),
    "lijst": ("lijst", "lijst", dict),
    "keuzekaart": ("keuzekaart", "keuzekaart", dict),
    "antwoord": ("antwoord", "antwoord", dict),
    "vraagkaart": ("vraagkaart", "vraagkaart", dict),
    "artefact": ("artefact", "artefact", dict),
    "bevestiging": ("bevestiging", "bevestiging", dict),
    # Het afgelegde pad (plan kennis-retrieval X3a, `agent/pad.py`): ook na herladen in de graaf-tab.
    "pad": ("pad", "pad", dict),
}
# Events die als geheel (zonder `type`) het verzoek aan de api zijn: type → veld.
_ZONDER_TYPE: dict[Any, str] = {"werkgebied_aanmaken": "aanmaken", "werkgebied_wijzigen": "wijzigen"}


class BeurtSchrijver:
    """Verzamelt wat er in één beurt binnenkomt en legt het aan het eind vast."""

    def __init__(self) -> None:
        self.doel: dict[str, Any] | None = None
        self.elementen: list[dict[str, Any]] = []
        # Relatievoorstellen van de keten (ADR-011, proefvlag `RELATIE_VOORSTELLEN`): eindpunten als ankers.
        self.relaties: list[dict[str, Any]] = []
        self.run: dict[str, Any] | None = None
        self.kandidaten: list[dict[str, Any]] = []
        self.hergebruik: dict[str, Any] = {}
        self.dekking: dict[str, Any] = {}
        self.overzicht: dict[str, Any] = {}
        self.pad: dict[str, Any] = {}
        # Een lijstcommando (`agent/lijsten.py`): de lijst, ook na herladen in het paneel.
        self.lijst: dict[str, Any] = {}
        # De keuzekaart voor open punten (fase 4a): ook na herladen te beantwoorden.
        self.keuzekaart: dict[str, Any] = {}
        self.antwoord: dict[str, Any] = {}
        self.tekst = ""
        self.denk = ""
        self.bronnen: list[dict[str, Any]] = []
        self.tool_executions: list[dict[str, Any]] = []
        self.vraagkaart: dict[str, Any] = {}
        self.aanmaken: dict[str, Any] = {}
        # Het aanvullen van het dossier (`werkgebied_wijzigen`): de PATCH na *Opslaan*.
        self.wijzigen: dict[str, Any] = {}
        # Wat een agent-taak opleverde (F3c, `nodes/agent_taak.py`): het paneel en de knop.
        self.artefact: dict[str, Any] = {}
        self.bevestiging: dict[str, Any] = {}
        # Het oordeel van de brongetrouwheidstoets: zonder dit veld bestond het alleen live.
        self.grounding: dict[str, Any] = {}
        # De fout waarop de beurt strandde: de melding komt letterlijk op het bericht (live = na herladen).
        self.fout = ""
        # De delegaties die deze beurt startte of hervatte (de `regie_id` van elk `regie`-event met fase start, in
        # volgorde): de werkplek haalt hun stand na herladen bij `/v1/delegaties`.
        self.delegaties: list[str] = []

    def heeft_inhoud(self) -> bool:
        """Draagt het bericht iets anders dan tekst dat de jurist leest of beantwoordt (een kaart, een artefact, een
        overzicht, een sjabloon, kandidaten)?"""
        return bool(self.vraagkaart or self.artefact or self.bevestiging or self.overzicht or self.lijst or self.antwoord
                    or self.keuzekaart or self.kandidaten or self.elementen)

    def verwerk(self, event: dict[str, Any]) -> None:
        """Eén event bijhouden. Dezelfde toewijzing als de handlers in de werkplek."""
        soort = event.get("type")
        if vervang := _VERVANG.get(soort):
            veld, sleutel, leeg = vervang
            setattr(self, veld, event.get(sleutel) or leeg())
        elif doelveld := _ZONDER_TYPE.get(soort):
            setattr(self, doelveld, {k: v for k, v in event.items() if k != "type"})
        else:
            self._verwerk_overig(soort, event)

    def _verwerk_overig(self, soort: Any, event: dict[str, Any]) -> None:
        """De events die meer doen dan één veld vervangen: aanvullen, ontdubbelen of afleiden."""
        if soort == "token":
            self.tekst += event.get("content", "")
        elif soort in ("status", "reason"):
            self.denk = denk_bij(self.denk, event)
        elif soort == "element":
            self._voeg_element_toe(event.get("element") or {})
        elif soort == "relaties":
            self.relaties = list(event.get("relaties") or [])
        elif soort == "regie" and event.get("fase") == "start" and event.get("regie_id"):
            if (rid := str(event["regie_id"])) not in self.delegaties:
                self.delegaties.append(rid)
        elif soort == "tool_execution":
            self._voeg_tool_toe({k: v for k, v in event.items() if k != "type"})
        elif soort == "grounding":
            self.grounding = {k: v for k, v in event.items() if k not in ("type", "seq")}
        elif soort == "error":
            self.fout = str(event.get("message") or "") or self.fout or "Er ging iets mis."

    def _voeg_tool_toe(self, event: dict[str, Any]) -> None:
        """Eén regel per aanroep: het eind-event werkt het start-event bij.

        Elke aanroep geeft een start- én een eind-event met hetzelfde `call_id`
        (`tool_execution.execute_tool`). Die werden hier los bewaard; de werkplek liet ze na
        herladen dan allebei zien en telde het dubbele ("10 aanroepen" voor vijf). Dezelfde regel
        als `mergeToolExecution` in de werkplek: een laat binnengekomen start draait een afgeronde
        aanroep niet terug.
        """
        sleutel = (event.get("run_id", ""), event.get("call_id", ""))
        if sleutel[1]:
            for i, bestaand in enumerate(self.tool_executions):
                if (bestaand.get("run_id", ""), bestaand.get("call_id", "")) != sleutel:
                    continue
                if event.get("phase") == "start" and bestaand.get("phase") != "start":
                    return
                self.tool_executions[i] = {**bestaand, **event}
                return
        self.tool_executions.append(event)

    def _voeg_element_toe(self, element: dict[str, Any]) -> None:
        """Ontdubbeld verzamelen: komt hetzelfde element opnieuw binnen, dan wint de laatste versie.

        Dezelfde regel als de merge in de api: eerst op
        `id`, anders op de canonieke inhoudssleutel (`sleutel_van` – genormaliseerde tekst + lid).
        Niet op rúwe tekst in één tuple mét het id: dan levert een witruimteverschil een tweede
        kaart op en matcht een herziening zonder id nooit.
        """
        if not element:
            return

        def zelfde(bestaand: dict[str, Any]) -> bool:
            eigen_id, ander_id = element.get("id") or "", bestaand.get("id") or ""
            if eigen_id and ander_id:
                return eigen_id == ander_id
            if element.get("ankers") or bestaand.get("ankers"):
                def anker_sleutel(value):
                    return tuple((a.get("bron_iri"), a.get("start"), a.get("eind")) for a in value.get("ankers", []))
                return (element.get("klasse") == bestaand.get("klasse") and
                        anker_sleutel(element) == anker_sleutel(bestaand))
            return sleutel_van(element.get("tekst") or "", element.get("lid") or "") == sleutel_van(
                bestaand.get("tekst") or "", bestaand.get("lid") or ""
            )

        for i, bestaand in enumerate(self.elementen):
            if zelfde(bestaand):
                self.elementen[i] = element
                return
        self.elementen.append(element)

    @property
    def is_annotatie(self) -> bool:
        return bool(self.doel and (self.doel.get("bron_iri") or self.doel.get("bwbId"))
                    and (self.elementen or self.volledig_hergebruikt or self.run))

    @property
    def volledig_hergebruikt(self) -> bool:
        """Alles kwam uit de gedeelde laag: geen nieuwe voorstellen, wel een annotatie."""
        return bool(self.hergebruik.get("volledig")) and not self.elementen


async def voer_beurt_uit(
    stroom: AsyncIterator[dict[str, Any]],
    *,
    settings: Settings,
    run,
    gesprek_id: str,
    user_id: str,
    meter: Verbruiksmeter | None = None,
    reeks: dict[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Draai één beurt: stuur de events door, en leg aan het eind de uitkomst vast.

    `reeks` markeert een beurt als onderdeel van een reeks (`agent/reeks.py`): het bericht draagt
    dan `{run_id, index, totaal}`, zodat de werkplek de berichten van één reeks samen toont.

    `run` is het run-object uit het register; we lezen er het stopverzoek en het `run_id` uit.

    Kan graph-qa niet zelf wegschrijven (geen api geconfigureerd, of geen gesprek/gebruiker bekend),
    dan is dit puur een doorgeefluik. Leverde de beurt wél markeringen op, dan **zeggen we dat**:
    de werkplek heeft geen eigen schrijfpad, dus zwijgen zou betekenen dat een annotatie van
    anderhalve minuut spoorloos verdwijnt.
    """
    schrijver = BeurtSchrijver()
    try:
        async for event in stroom:
            if event.get("type") == "done":
                # Vasthouden: `done` is voor de client het teken dat de beurt vastligt.
                break
            schrijver.verwerk(event)
            yield event
    finally:
        # Het verbruik boeken gebeurt óók als de beurt op een fout eindigde of werd gestopt: die
        # tokens zijn wel degelijk verbruikt. Vandaar een `finally` en geen plek verderop in het
        # geslaagde pad.
        await _boek_verbruik(
            meter, settings=settings, run=run, gesprek_id=gesprek_id, user_id=user_id,
        )

    # Is er om stoppen gevraagd, dan is de graaf er zelf op een nodegrens uitgestapt (`stop_check` →
    # `BeurtGestopt`). We breken hier dus NIET af: dan zouden we de generator halverwege dichtgooien
    # en het lopende werk alsnog weggooien – precies wat we wilden afschaffen. De prijs is dat
    # stoppen tijd kost; dat hoort de UI te tonen.
    gestopt = bool(run.stop_gevraagd)

    mag_vastleggen = settings.legt_zelf_vast and bool(gesprek_id) and bool(user_id)
    if mag_vastleggen:
        # De contextopbouw van de beurt (plan contextweergave): uit dezelfde meter als het `meting`-event, op hetzelfde
        # moment (na de laatste modelaanroep). Een beurt zonder model heeft er geen.
        opbouw = contextopbouw(meter, run_id=getattr(run, "run_id", "") or "",
                               ouder_run_id=getattr(run, "ouder_run_id", "") or "")
        async for na in _leg_vast(schrijver, settings=settings, run=run, reeks=reeks,
                                  gesprek_id=gesprek_id, gestopt=gestopt, user_id=user_id, contextopbouw=opbouw):
            yield na
    elif schrijver.aanmaken:
        yield {"type": "error",
               "message": "Het werkgebied is niet aangemaakt: deze agent heeft geen verbinding met de wetsanalyse-API."}
    elif schrijver.wijzigen:
        yield {"type": "error", "foutcode": "werkgebied_niet_gewijzigd",
               "message": "Het dossier is niet aangepast: deze agent heeft geen verbinding met de wetsanalyse-API."}
    elif schrijver.is_annotatie:
        logger.warning(
            "beurt: markeringen niet vastgelegd (geen schrijfpad)",
            extra={"categorie": "functioneel", "run_id": run.run_id,
                   "elementen": len(schrijver.elementen)},
        )
        yield {
            "type": "error",
            "message": ("Deze markeringen zijn niet vastgelegd: deze agent heeft geen verbinding "
                        "met de wetsanalyse-API."),
        }
    yield {"type": "done"}


async def _boek_verbruik(
    meter: Verbruiksmeter | None,
    *,
    settings: Settings,
    run,
    gesprek_id: str,
    user_id: str,
) -> None:
    """Meld het tokenverbruik van deze beurt aan de api (best-effort).

    Stil falen is hier de juiste keuze: de beurt is klaar en het werk staat er. Een hapering in de
    boekhouding mag geen foutmelding opleveren die de jurist niets zegt – het log draagt het.
    """
    if meter is None or meter.totaal <= 0:
        return
    if not (settings.legt_zelf_vast and user_id):
        return
    try:
        api = WetsanalyseApi(settings, user_id)
        try:
            await api.boek_verbruik(
                meter.als_dict(),
                model=settings.llm_model,
                gesprek_id=gesprek_id,
                run_id=getattr(run, "run_id", "") or "",
            )
        finally:
            await api.aclose()
    except Exception:  # noqa: BLE001 – boekhouding mag de beurt niet laten mislukken
        logger.warning(
            "verbruik niet geboekt",
            extra={"categorie": "functioneel", "run_id": getattr(run, "run_id", "")},
            exc_info=True,
        )


async def leg_afbraak_vast(settings: Settings, run, melding: str) -> None:
    """Een run die `voer_beurt_uit` niet afrondde: de replica verdween, het proces sloot af, of de route ging er niet
    langs. Zonder dit bericht zou de vraag na herladen onbeantwoord blijven. Idempotent op `run_id`."""
    if not (settings.legt_zelf_vast and run.conversation_id and run.user_id):
        return
    api = WetsanalyseApi(settings, run.user_id)
    try:
        await api.voeg_bericht_toe(run.conversation_id, {
            "rol": "assistant", "run_id": run.run_id, "tekst": "",
            "uitkomst": {"status": "mislukt", "melding": melding[:2000]}})
    except GesprekVerdwenen:
        pass  # Het gesprek is weg: dan valt er niets vast te leggen, en dat is geen fout.
    finally:
        await api.aclose()


async def _leg_fout_vast(
    api: WetsanalyseApi,
    gesprek_id: str,
    bericht: dict[str, Any],
    schrijver: BeurtSchrijver,
    melding: str,
    *,
    kaart: dict[str, Any] | None = None,
) -> None:
    """De fout die de jurist net zag, ook op het bericht. Best-effort: de `error` is al weg, en een storing hier mag de
    afloop niet veranderen. Een kaart gaat mee, anders is opnieuw klikken na herladen niet meer mogelijk."""
    try:
        await api.voeg_bericht_toe(gesprek_id, {
            **bericht, "tekst": "", "denk": schrijver.denk,
            "uitkomst": {"status": "mislukt", "melding": melding[:2000]},
            **({"vraagkaart": kaart} if kaart else {})})
    except GesprekVerdwenen:
        pass
    except Exception:  # noqa: BLE001 – zie de docstring
        logger.warning("foutbericht niet vastgelegd", exc_info=True, extra={"categorie": "technisch"})


class _Vastleggen:
    """De stand van één `_leg_vast`: wat al bewaard is bepaalt de foutmelding als het daarna misgaat."""

    def __init__(self) -> None:
        self.vervolg: dict[str, Any] | None = None
        self.annotatie_bewaard = False
        self.opgeslagen_doel: dict[str, Any] | None = None
        self.bericht_poging = False
        # Een tak legde zelf een fout vast en de beurt stopt daar (geen bericht, geen `opgeslagen`).
        self.afgebroken = False


def _basisbericht(schrijver: BeurtSchrijver, run, reeks: dict[str, Any] | None,
                  contextopbouw: dict[str, Any] | None) -> dict[str, Any]:
    """Wat elk assistant-bericht draagt, welke uitkomst de beurt ook had."""
    return {"rol": "assistant", "run_id": run.run_id,
            "tool_executions": schrijver.tool_executions,
            **({"reeks": reeks} if reeks else {}),
            **({"contextopbouw": contextopbouw} if contextopbouw else {}),
            **({"delegaties": schrijver.delegaties} if schrijver.delegaties else {})}


def _annotatie_batch(schrijver: BeurtSchrijver, run, gestopt: bool) -> dict[str, Any]:
    """De batch voor de laag van de bronnode (`POST /v1/annotatie/lagen/batch`)."""
    doel = schrijver.doel or {}
    return {
        "batch_id": run.run_id,
        "doel": {"bron_iri": doel["bron_iri"]}, "snapshot_id": doel["snapshot_id"],
        "verwachte_revisies": doel.get("verwachte_revisies") or {},
        "elementen": schrijver.elementen,
        "dekking": {"voltooid": not gestopt and not schrijver.fout, "bereik": doel.get("bereik") or [],
                    "parent_context": not gestopt,
                    # Wat de keten wel en niet kon bekijken (dimensies, ongedekte
                    # zinsdelen met offsets, procesdekking) – de api toont het in de
                    # weergave en projecteert het naar de graaf.
                    "structureel": schrijver.dekking.get("per_bron", {}),
                    "proces": schrijver.dekking.get("proces", {})},
        "run": schrijver.run or {},
        # Per kandidaat de uitkomst, ook de afgewezen (validatieplan V4). De api bewaart het
        # bij de batch; het staat niet op de elementen, want dan draagt elk element de hele
        # lijst.
        "beslissingen": schrijver.dekking.get("beslissingen") or [],
        # Alleen als de keten ze voorstelde: zonder proefvlag blijft de batch bitgelijk.
        **({"relaties": schrijver.relaties} if schrijver.relaties else {}),
    }


async def _leg_annotatie_vast(schrijver: BeurtSchrijver, api: WetsanalyseApi, bericht: dict[str, Any],
                              stand: _Vastleggen, *, run, gestopt: bool) -> AsyncIterator[dict[str, Any]]:
    """Eén batch naar de laag van de bronnode, en het bericht met het annotatie-artefact.

    Vanaf hier kan een deel geslaagd zijn – de laag staat er, het chatbericht nog niet – en dat hoort in de
    foutmelding. Anders draait de jurist de beurt van 60-90 seconden opnieuw voor iets wat al bewaard is."""
    doel = schrijver.doel or {}
    laag = await api.zet_bronnode_batch(_annotatie_batch(schrijver, run, gestopt))
    stand.annotatie_bewaard = True
    # Een ronde `opnieuw` ruimt de oude voorstellen op die ze niet meer maakte; dat hoort de jurist te lezen,
    # anders lijkt het alsof ze zijn verdwenen. Het getal komt uit de api, niet uit de keten.
    if zin := vervangen_zin(len((laag or {}).get("vervangen") or [])):
        zin = (" " if schrijver.tekst.strip() else "") + zin
        schrijver.tekst = schrijver.tekst.rstrip() + zin
        yield {"type": "token", "content": zin}
    opgeslagen_doel = {"bron_iri": doel["bron_iri"], "label": doel.get("label", ""),
                       "snapshot_id": doel["snapshot_id"]}
    stand.opgeslagen_doel = opgeslagen_doel
    bericht |= {
        # Wat Lex over de annotatie zei (hoogstens vier zinnen, `annotatie_samenvatting`).
        # Zonder dit veld zag je hem alleen live: na herladen of op een ander apparaat
        # stond er alleen de kaart.
        "tekst": schrijver.tekst.strip(),
        "denk": schrijver.denk,
        **({"hergebruik": schrijver.hergebruik} if schrijver.hergebruik else {}),
        # Zonder het beslisregister: dat hoort bij de batch, niet in de gespreksgeschiedenis.
        **({"dekking": {k: v for k, v in schrijver.dekking.items() if k != "beslissingen"}}
           if schrijver.dekking else {}),
        # Het doel blijft naast het artefact staan: de reeks en "opnieuw annoteren" lezen het.
        "annotatie_doel": opgeslagen_doel,
        "artefact": annotatie_artefact(opgeslagen_doel, _titel(doel)),
    }


async def _leg_aanmaken_vast(schrijver: BeurtSchrijver, api: WetsanalyseApi, bericht: dict[str, Any],
                             stand: _Vastleggen, *, run, gesprek_id: str) -> AsyncIterator[dict[str, Any]]:
    """Activiteit 1: het werkgebied dat Lex met de analist samenstelde. Mislukt het aanmaken, dan
    blijft het samenvattingskaartje werken: opnieuw klikken maakt niets dubbel."""
    try:
        werkgebied = await _maak_werkgebied(api, schrijver.aanmaken, gesprek_id)
    except WetsanalyseApiFout:
        logger.exception("intake: werkgebied niet aangemaakt",
                         extra={"categorie": "technisch", "run_id": run.run_id})
        melding = ("Het werkgebied kon niet worden aangemaakt. Klik opnieuw op Aanmaken; "
                   "er ontstaat dan geen dubbel werkgebied.")
        yield {"type": "error", "foutcode": "werkgebied_niet_aangemaakt", "message": melding}
        await _leg_fout_vast(api, gesprek_id, bericht, schrijver, melding, kaart=schrijver.aanmaken.get("kaart"))
        stand.afgebroken = True
        return
    tekst = werkgebied_tekst(werkgebied)
    if (zin := await _maak_scenario(api, schrijver.aanmaken, werkgebied)):
        # Vóór de zin over de bronselectie: het scenario hoort bij het werkgebied.
        tekst = tekst.replace(" We gaan meteen", zin + " We gaan meteen", 1) if " We gaan meteen" in tekst else tekst + zin
    yield {"type": "token", "content": tekst}
    bericht |= {"tekst": tekst, "denk": schrijver.denk, "artefact": werkgebied_artefact(werkgebied)}
    stand.vervolg = vervolg_na_aanmaken(werkgebied)


async def _leg_wijzigen_vast(schrijver: BeurtSchrijver, api: WetsanalyseApi, bericht: dict[str, Any],
                             stand: _Vastleggen, *, run, gesprek_id: str) -> AsyncIterator[dict[str, Any]]:
    """Het dossier aanvullen: pas na *Opslaan*, tegen de revisie waarop de analist begon. Een 412 of
    404 is een antwoord (niets opgeslagen, en waarom); een andere fout een zichtbare `error`."""
    verzoek = schrijver.wijzigen
    try:
        werkgebied = await _wijzig_werkgebied(api, verzoek)
    except WetsanalyseApiFout as fout:
        if fout.status not in (404, 412):
            logger.exception("aanvullen: werkgebied niet gewijzigd",
                             extra={"categorie": "technisch", "run_id": run.run_id, "http_status": fout.status})
            melding = "Het dossier kon niet worden aangepast; er is niets opgeslagen. Klik opnieuw op Opslaan."
            yield {"type": "error", "foutcode": "werkgebied_niet_gewijzigd", "message": melding}
            await _leg_fout_vast(api, gesprek_id, bericht, schrijver, melding, kaart=verzoek.get("kaart"))
            stand.afgebroken = True
            return
        tekst = ("Dat werkgebied bestaat niet meer; er is niets opgeslagen." if fout.status == 404 else
                 "Iemand anders wijzigde het werkgebied net; er is niets opgeslagen. Klik nog eens op Opslaan: "
                 "dan leg ik je antwoorden naast de nieuwe stand.")
        yield {"type": "token", "content": tekst}
        bericht |= {"tekst": tekst, "denk": schrijver.denk}
        if fout.status == 412 and verzoek.get("kaart"):
            # Het samenvattingskaartje terug, live en na herladen, zodat opnieuw opslaan kan.
            yield {"type": "vraagkaart", "vraagkaart": verzoek["kaart"]}
            bericht["vraagkaart"] = verzoek["kaart"]
    else:
        dossier = [w for w in verzoek.get("wijzigingen") or [] if w.get("veld") != "scenario"]
        tekst = (wijzig_tekst(werkgebied, dossier) if dossier else "").strip()
        tekst = (tekst + await _schrijf_scenario(api, str(werkgebied["id"]), verzoek.get("scenario"))).strip()
        yield {"type": "token", "content": tekst}
        bericht |= {"tekst": tekst, "denk": schrijver.denk, "artefact": werkgebied_artefact(werkgebied)}


async def _leg_antwoord_vast(schrijver: BeurtSchrijver, bericht: dict[str, Any], *,
                             gestopt: bool) -> AsyncIterator[dict[str, Any]]:
    """Een gewoon antwoord: de tekst met wat de beurt verder opleverde."""
    tekst = schrijver.tekst.strip()
    if gestopt and not schrijver.fout:
        # Weggooien wat de agent al schreef is niet wat "stoppen" betekent. Maar beloof ook
        # geen half resultaat dat er niet is: `emit_node` is terminaal, dus stoppen vóór dat
        # punt levert écht nul voorstellen op – dan is dat wat er staat. Ook live, anders zegt
        # stoppen pas iets na herladen.
        slot = "\n\n_(gestopt)_" if tekst else "_Gestopt – er waren nog geen voorstellen._"
        tekst += slot
        yield {"type": "token", "content": slot}
    bericht |= {
        # Bij een fout zegt `uitkomst` wat er is, en bij een kaart, artefact of bevestiging is dat het antwoord: een
        # "(geen antwoord)" erboven is dan geen informatie (E2E 16 nov 2026, D-14).
        "tekst": tekst or ("" if schrijver.fout or schrijver.heeft_inhoud() else "(geen antwoord)"),
        "denk": schrijver.denk,
        "bronnen": schrijver.bronnen,
        **({"grounding": schrijver.grounding} if schrijver.grounding else {}),
        # Het overzicht uit de graaf (`agent/overzicht.py`): zonder dit veld toonde de werkplek
        # na herladen alleen de duiding, en het blok en de 3D-doelen waren weg.
        **({"overzicht": schrijver.overzicht} if schrijver.overzicht else {}),
        **({"lijst": schrijver.lijst} if schrijver.lijst else {}),
        **({"keuzekaart": schrijver.keuzekaart} if schrijver.keuzekaart else {}),
        **({"antwoord": schrijver.antwoord} if schrijver.antwoord else {}),
        # Het kaartje van het samenstellen (activiteit 1): ook na herladen te beantwoorden.
        **({"vraagkaart": schrijver.vraagkaart} if schrijver.vraagkaart else {}),
        # Wat een agent opleverde (F3c): het paneel en, bij duur werk, de knop – ook na herladen.
        **({"artefact": schrijver.artefact} if schrijver.artefact else {}),
        **({"bevestiging": schrijver.bevestiging} if schrijver.bevestiging else {}),
        **({"pad": schrijver.pad} if schrijver.pad else {}),
    }


def _inhoud_vastleggen(schrijver: BeurtSchrijver, api: WetsanalyseApi, bericht: dict[str, Any],
                       stand: _Vastleggen, *, run, gesprek_id: str, gestopt: bool) -> AsyncIterator[dict[str, Any]]:
    """De tak die bij de uitkomst van de beurt hoort: annotatie, aanmaken, aanvullen of een antwoord."""
    if schrijver.is_annotatie:
        return _leg_annotatie_vast(schrijver, api, bericht, stand, run=run, gestopt=gestopt)
    if schrijver.aanmaken:
        return _leg_aanmaken_vast(schrijver, api, bericht, stand, run=run, gesprek_id=gesprek_id)
    if schrijver.wijzigen:
        return _leg_wijzigen_vast(schrijver, api, bericht, stand, run=run, gesprek_id=gesprek_id)
    return _leg_antwoord_vast(schrijver, bericht, gestopt=gestopt)


def _opgeslagen_event(run, bericht: dict[str, Any], vervolg: dict[str, Any] | None) -> dict[str, Any]:
    """Het `opgeslagen`-event. De client hoeft de inhoud niet mee te krijgen: hij haalt hem bij de api op. Zo blijft
    er één bron van waarheid en groeit het SSE-contract niet mee met het datamodel. `vervolg` reist alleen live mee,
    niet in het bericht: na herladen start er niets vanzelf."""
    return {"type": "opgeslagen", "run_id": run.run_id,
            **({"vervolg": vervolg} if vervolg else {}),
            **({"annotatie_doel": bericht["annotatie_doel"]} if bericht.get("annotatie_doel") else {}),
            **({"artefact": bericht["artefact"]} if bericht.get("artefact") else {}),
            **({"bevestiging": bericht["bevestiging"]} if bericht.get("bevestiging") else {})}


def _fout_bij_vastleggen(exc: BaseException, stand: _Vastleggen) -> dict[str, Any]:
    """De `error` als het vastleggen strandde: eerlijk over wat er al staat. "Probeer opnieuw" is een slecht advies
    als de annotatie er al is.

    Het geval "document bestaat, markeringen niet" is er niet meer: de laag en haar
    markeringen gaan in één PUT. Mislukt die, dan valt dit in de laatste tak."""
    if stand.annotatie_bewaard:
        opgeslagen_doel = stand.opgeslagen_doel
        return {
            "type": "error",
            "message": ("De annotatie is bewaard, alleen het bericht in dit gesprek niet. "
                        "Je vindt hem terug bij Annotaties."),
            **({"annotatie_doel": opgeslagen_doel,
                "artefact": annotatie_artefact(opgeslagen_doel, _titel(opgeslagen_doel))} if opgeslagen_doel else {}),
        }
    if isinstance(exc, WetsanalyseApiFout) and exc.status == 409 and exc.reden == "heropen_nodig":
        # De laag werd afgerond terwijl de beurt liep (vooraf controleert de annotatie-route
        # dat al). Opnieuw proberen helpt dan niet; heropenen wel.
        return {"type": "error", "foutcode": "annotatie_afgerond",
                "message": "Deze annotatie is afgerond. De nieuwe voorstellen zijn niet opgeslagen; "
                           "heropen de annotatie in het paneel als je Lex hem opnieuw wilt laten annoteren."}
    if isinstance(exc, WetsanalyseApiFout) and exc.status in (409, 412):
        return {"type": "error", "foutcode": "annotatie_conflict",
                "message": "De bron of annotatielaag is intussen gewijzigd. De nieuwe voorstellen "
                           "zijn niet opgeslagen; laad de annotatie opnieuw."}
    return {"type": "error", "message": "Het antwoord is gemaakt, maar niet opgeslagen. Probeer de vraag opnieuw."}


async def _leg_vast(
    schrijver: BeurtSchrijver,
    *,
    settings: Settings,
    run,
    gesprek_id: str,
    gestopt: bool,
    user_id: str,
    reeks: dict[str, Any] | None = None,
    contextopbouw: dict[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Schrijf de markeringen naar de gedeelde laag en het chatbericht weg; meld de uitkomst."""
    api = WetsanalyseApi(settings, user_id)
    stand = _Vastleggen()
    try:
        bericht = _basisbericht(schrijver, run, reeks, contextopbouw)
        async for ev in _inhoud_vastleggen(schrijver, api, bericht, stand, run=run, gesprek_id=gesprek_id,
                                           gestopt=gestopt):
            yield ev
        if stand.afgebroken:
            return
        if schrijver.fout:
            bericht["uitkomst"] = {"status": "mislukt", "melding": schrijver.fout[:2000]}
        elif gestopt:
            bericht["uitkomst"] = {"status": "gestopt"}
        stand.bericht_poging = True
        bewaard = await api.voeg_bericht_toe(gesprek_id, bericht)
        # De api legt bij een artefact de stand van dat moment vast en zet het id in `artefact.ref.versie`
        # (`artefact_versies`). Stuur dat artefact live mee, anders kent de chip zijn versie pas na herladen.
        if isinstance(bewaard, dict) and isinstance(bewaard.get("artefact"), dict) and bericht.get("artefact"):
            bericht["artefact"] = bewaard["artefact"]
        logger.info(
            "beurt vastgelegd",
            extra={"categorie": "functioneel", "run_id": run.run_id,
                   "chat_session_id": gesprek_id},
        )
        yield _opgeslagen_event(run, bericht, stand.vervolg)
    except GesprekVerdwenen:
        # De jurist verwijderde het gesprek terwijl de beurt liep. Dat is geen fout om over te
        # klagen – alarm slaan over iemands eigen handeling leert mensen meldingen negeren.
        #
        # Het annotatiedocument blijft wél staan: annotaties zijn eersteklas objecten die los van
        # hun gesprek bestaan (zie /annotaties), dus dat is bewaard werk, geen wees.
        logger.info(
            "gesprek verdwenen tijdens de beurt",
            extra={"categorie": "functioneel", "run_id": run.run_id, "chat_session_id": gesprek_id},
        )
        # Wat deze beurt na het wissen nog schreef, gaat alsnog weg: de checkpoint die de graaf intussen bijwerkte, en
        # de run zelf zodra hij afrondt. De wisroute kon die nog niet raken, want de beurt liep nog.
        run.gewist = True
        from .agent import delete_conversation
        await delete_conversation(gesprek_id, settings=settings)
    except (WetsanalyseApiFout, Exception) as exc:
        logger.exception(
            "beurt niet vastgelegd",
            extra={"categorie": "technisch", "run_id": run.run_id, "chat_session_id": gesprek_id},
        )
        # Zichtbaar falen: de jurist moet weten dat dit werk niet bewaard is, niet later ontdekken
        # dat het gesprek een gat heeft.
        fout = _fout_bij_vastleggen(exc, stand)
        yield fout
        # Strandde het bericht zelf, dan heeft een tweede poging geen zin. Anders staat de fout zo ook na herladen.
        if not stand.bericht_poging:
            await _leg_fout_vast(api, gesprek_id, bericht, schrijver, fout["message"])
    finally:
        await api.aclose()
