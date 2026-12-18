"""De werkvolgorde van een regie langs het scenario (G11, bouwplan methode-gaten fase 4 §6), in code.

Zuiver: geen api, geen graaf, geen model. De regisseur leest het werkgebied, de scenario's en de stand van de regie
(`werkvoortgang`, soort `regie`) en geeft ze hier aan; dezelfde stand geeft dezelfde volgorde.

**De volgorde** (M03, de werkvolgorde van de methode):

1. eerst de **basisformuleringen**: de rechtssubjecten en rechtsobjecten die in het hele werkgebied terugkomen. Dat is
   een begrippenfase (3a) over het hele werkgebied; ze kan pas als er iets geannoteerd is, en tot dan slaat de regie
   haar over (en zegt dat);
2. dan de stappen van het **happy scenario** op volgorde, elk met de deelvragen die eraan hangen (2c);
3. dan de **varianten**, van gangbaar naar zeldzaam, met hun stappen.

Elke deelvraag hoort bij de eerste stap waaraan ze hangt: zo wordt ze één keer behandeld. Een stap zonder eigen
deelvraag, of buiten het werkgebied, valt weg, met de reden. Deelvragen die aan geen stap hangen, komen aan het eind
in één eenheid. Is er geen happy scenario, of hangt geen enkele deelvraag aan een stap, dan blijft de volgorde per
deelvraag: één eenheid met alle deelvragen (de controle van 1e meldt het ontbreken van de koppeling).

**De fasen per eenheid** volgen de methode (`FASEN`): 1 bronnen, 2 annoteren, 3a begrippen, 3b regels, 4 naspelen,
5 open punten. Per stap haalt de regie de formuleringen door alle fasen voordat ze de volgende stap pakt (M03 p.
11–12). Alleen 1–3b zijn van de regie (`REGIE_FASEN`); naspelen en de open punten zijn van de jurist: de regie wijst ze
aan en start niets.

**De stand** staat bij de api, als `werkvoortgang` met soort `regie` en onderwerp `<fase>:<eenheid>` (`onderwerp`). Een
fase die voorlopig afgerond of beoordeeld is, is gedaan; de rest niet. Zo breekt een herladen, een tussenvraag of een
ander gesprek niets.

**De set van het werkgebied** (G8, bouwplan fase 4 §8): een fase die niet in de set activiteiten van het werkgebied
staat, slaat de regie over, met een melding. De set is de keuze van de jurist (`activiteiten.gekozen`); zonder keuze
het advies bij de aanleiding (`jas_startactiviteiten.advies`); zonder aanleiding (of zonder advies) doet de regie alles,
zoals vóór G8. Welke activiteiten een fase dragen, staat op één plek: `ACTIVITEITEN_VAN_FASE`.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from typing import Any, Literal

from .. import jas_startactiviteiten as startactiviteiten

Ordening = Literal["scenario", "deelvraag"]
Fase = Literal["1", "2", "3a", "3b", "4", "5"]

#: De fasen van de methode, in volgorde: code, opdracht van de regie, en wat er gebeurt.
FASEN: tuple[tuple[Fase, str, str], ...] = (
    ("1", "bronnen", "de bronnen per deelvraag zoeken"),
    ("2", "annoteren", "annoteren wat je per deelvraag opnam"),
    ("3a", "begrippen", "de begrippen voorstellen uit die annotaties"),
    ("3b", "regels", "de afleidingsregels voorstellen uit het regelskelet"),
    ("4", "naspelen", "het scenario naspelen (dat doe jij)"),
    ("5", "open_punten", "de open punten besluiten (dat doe jij)"),
)
OPDRACHT_VAN_FASE: dict[str, str] = {f: o for f, o, _ in FASEN}
#: De fasen die de regie zelf doet: bronnen en annoteren starten runs, begrippen en regels de taakagent.
REGIE_FASEN: tuple[Fase, ...] = ("1", "2", "3a", "3b")
#: De fasen van de jurist: de regie wijst ze aan en start niets.
JURIST_FASEN: tuple[Fase, ...] = ("4", "5")
#: Een fase is gedaan in deze standen (`api/app/werkvoortgang_contracts.Stand`).
GEDAAN = frozenset({"voorlopig_afgerond", "beoordeeld"})
#: De soort van de stand bij de api.
SOORT = "regie"
#: Het id van de eenheid met de basisformuleringen, en van de eenheid zonder scenario.
BASIS = "basis"
WERKGEBIED = "werkgebied"
LOS = "los"

#: De activiteiten van de methode (`startactiviteiten.json`) die een fase van de regie dragen (G8). Een fase staat in de
#: set als minstens één van haar activiteiten erin staat.
ACTIVITEITEN_VAN_FASE: dict[Fase, tuple[str, ...]] = {
    "1": ("1f", "1g"), "2": ("2a", "2b", "2c"), "3a": ("3a",), "3b": ("3b",), "4": ("4a",), "5": ("5",)}
#: Waar de jurist de set aanpast (de werkplek, `OverzichtTab`).
SET_AANPASSEN = "Pas de set aan op de werkgebiedpagina, tab *Overzicht*, blok *Startactiviteiten*."
Herkomst = Literal["gekozen", "advies", "alles"]

#: De tekst van de fasen, zoals Lex hem vóór de eerste fase zegt (`regisseur.FASEN_TEKST`) en de catalogus hem leest.
FASEN_TEKST = ("Dit doe ik in fasen, met jou ertussen:\n"
               + "".join(f"{f}. {tekst};\n" for f, _, tekst in FASEN[:-1])
               + f"{FASEN[-1][0]}. {FASEN[-1][2]}.\n"
               + "Ik werk stap voor stap langs het happy scenario: eerst de basisformuleringen, dan per stap alle fasen, "
                 "dan de varianten. Elke fase start pas als jij het voorstel bevestigt, en begrippen en regels pas als er "
                 "iets geannoteerd is; ik neem zelf niets op.\n\n")


@dataclass(frozen=True)
class Deelvraag:
    id: str
    nr: int
    vraag: str


@dataclass(frozen=True)
class Eenheid:
    """Eén plek in de volgorde: de basis, een stap van een scenario, of de deelvragen zonder scenario."""
    id: str                             # BASIS, WERKGEBIED, LOS of het id van de stap
    soort: Literal["basis", "stap", "deelvragen"]
    label: str                          # "stap S1.2 (de aanslag wordt opgelegd)"
    deelvragen: tuple[Deelvraag, ...] = ()
    variant: bool = False
    scenario_id: str = ""
    #: De fasen die niet in de set van het werkgebied staan (G8): die slaat de regie over.
    buiten_set: frozenset[str] = frozenset()

    @property
    def fasen(self) -> tuple[Fase, ...]:
        """De fasen van de regie bij deze eenheid: de basis is alleen begrippen, en een fase buiten de set valt weg."""
        return tuple(f for f in (("3a",) if self.soort == "basis" else REGIE_FASEN) if f not in self.buiten_set)


@dataclass(frozen=True)
class Werkvolgorde:
    ordening: Ordening
    eenheden: tuple[Eenheid, ...]
    meldingen: tuple[str, ...] = ()
    #: Waar de set vandaan komt: de keuze van de jurist, het advies bij de aanleiding, of alles (geen aanleiding).
    herkomst: Herkomst = "alles"
    #: De fasen (ook 4 en 5) die niet in de set staan, in de volgorde van de methode.
    buiten_set: tuple[Fase, ...] = ()


def geldende_set(werkgebied: dict[str, Any]) -> tuple[frozenset[str] | None, Herkomst]:
    """De set activiteiten die voor de regie geldt: de keuze van de jurist, anders het advies bij de aanleiding, anders
    None (alles)."""
    keuze = werkgebied.get("activiteiten")
    if isinstance(keuze, dict) and isinstance(keuze.get("gekozen"), list):
        return frozenset(str(c) for c in keuze["gekozen"]), "gekozen"
    advies = startactiviteiten.advies(werkgebied.get("aanleiding_code"))
    if advies is not None:
        return frozenset(advies["activiteiten"]), "advies"
    return None, "alles"


def fasen_buiten(codes: frozenset[str] | None) -> tuple[Fase, ...]:
    """De fasen waarvan geen enkele activiteit in de set staat (geen set: geen)."""
    if codes is None:
        return ()
    return tuple(f for f, _, _ in FASEN if not set(ACTIVITEITEN_VAN_FASE[f]) & codes)


def _activiteit_tekst(fase: Fase) -> str:
    codes = ACTIVITEITEN_VAN_FASE[fase]
    if len(codes) == 1:
        return f"activiteit {codes[0]}"
    if fase == "2":
        return f"activiteiten {codes[0]}–{codes[-1]}"
    return "activiteiten " + ", ".join(codes[:-1]) + f" en {codes[-1]}"


def set_melding(fasen: tuple[Fase, ...], herkomst: Herkomst) -> str:
    """De melding bij de fasen die de regie overslaat omdat ze niet in de set staan."""
    delen = [_activiteit_tekst(f) for f in fasen]
    opsomming = delen[0] if len(delen) == 1 else ", ".join(delen[:-1]) + f" en {delen[-1]}"
    meer = len(delen) > 1 or "activiteiten" in delen[0]
    welke = ("de set van dit werkgebied (het advies bij de aanleiding: je koos nog geen set)" if herkomst == "advies"
             else "de set van dit werkgebied")
    fase_tekst = ", ".join(f"fase {f}" for f in fasen)
    return (f"{opsomming[0].upper()}{opsomming[1:]} {'staan' if meer else 'staat'} niet in {welke}; "
            f"{fase_tekst} sla ik over. {SET_AANPASSEN}")


def onderwerp(fase: str, eenheid_id: str) -> str:
    """Het onderwerp in `werkvoortgang` (`api` `ONDERWERP`: hoogstens 64 tekens uit `[A-Za-z0-9._:-]`). Een id dat er
    niet in past, wordt een korte hash: hetzelfde id geeft hetzelfde onderwerp."""
    kandidaat = f"{fase}:{eenheid_id}"
    if len(kandidaat) <= 64 and all(c.isalnum() or c in "._:-" for c in kandidaat) and kandidaat.isascii():
        return kandidaat
    return f"{fase}:h-{hashlib.sha256(eenheid_id.encode()).hexdigest()[:16]}"


def _actief(werkgebied: dict[str, Any]) -> list[Deelvraag]:
    dv = [d for d in werkgebied.get("deelvragen") or [] if d.get("status") == "actief"]
    dv.sort(key=lambda d: (d.get("volgorde", 0), str(d.get("id", ""))))
    return [Deelvraag(id=str(d["id"]), nr=n, vraag=str(d.get("vraag") or "")) for n, d in enumerate(dv, start=1)]


def _stap_label(stap: dict[str, Any]) -> str:
    gebeurtenis = " ".join(str(stap.get("gebeurtenis") or "").split())
    if len(gebeurtenis) > 80:
        gebeurtenis = gebeurtenis[:79] + "…"
    nr = str(stap.get("nr") or "").strip()
    return f"stap {nr} ({gebeurtenis})" if gebeurtenis else f"stap {nr}"


def bepaal(werkgebied: dict[str, Any], scenarios: list[dict[str, Any]]) -> Werkvolgorde:
    """De volgorde van het werkgebied: langs het scenario als dat kan, anders per deelvraag; met alleen de fasen die
    in de set van het werkgebied staan (G8)."""
    codes, herkomst = geldende_set(werkgebied)
    buiten = fasen_buiten(codes)
    v = _bepaal(werkgebied, scenarios)
    if not buiten:
        return replace(v, herkomst=herkomst)
    eenheden = tuple(replace(e, buiten_set=frozenset(buiten)) for e in v.eenheden)
    # Een eenheid zonder fase van de regie (de basis zonder 3a) valt weg: er is daar niets te doen.
    eenheden = tuple(e for e in eenheden if e.fasen or e.soort != "basis")
    return Werkvolgorde(ordening=v.ordening, eenheden=eenheden, herkomst=herkomst, buiten_set=buiten,
                        meldingen=(set_melding(buiten, herkomst), *v.meldingen))


def _bepaal(werkgebied: dict[str, Any], scenarios: list[dict[str, Any]]) -> Werkvolgorde:
    deelvragen = _actief(werkgebied)
    per_id = {d.id: d for d in deelvragen}
    basis = Eenheid(id=BASIS, soort="basis", label="de basisformuleringen (rechtssubjecten en rechtsobjecten)")
    happy = next((s for s in scenarios if s.get("happy")), None)
    zonder = Werkvolgorde(ordening="deelvraag", eenheden=(basis, Eenheid(
        id=WERKGEBIED, soort="deelvragen", label="de deelvragen" if deelvragen else "de analysevraag",
        deelvragen=tuple(deelvragen))), meldingen=())
    if happy is None:
        return Werkvolgorde(ordening="deelvraag", eenheden=zonder.eenheden, meldingen=(
            "Er is geen happy scenario: ik werk per deelvraag. Stel het scenario op om stap voor stap te werken.",))

    eenheden, meldingen, gehad = [basis], [], set()
    volgorde = [happy] + [s for s in scenarios if s is not happy]
    for scenario in volgorde:
        variant = scenario is not happy
        for stap in (scenario.get("inhoud") or {}).get("stappen") or []:
            label = _stap_label(stap)
            if stap.get("buiten_werkgebied"):
                meldingen.append(f"{label[0].upper()}{label[1:]} valt buiten het werkgebied; die sla ik over.")
                continue
            eigen = [per_id[i] for i in stap.get("deelvragen") or [] if i in per_id and i not in gehad]
            if not stap.get("id") or not eigen:
                if not variant:
                    meldingen.append(f"{label[0].upper()}{label[1:]} heeft geen eigen deelvraag; die sla ik over.")
                continue
            gehad |= {d.id for d in eigen}
            eenheden.append(Eenheid(id=str(stap["id"]), soort="stap", label=label, variant=variant,
                                    deelvragen=tuple(sorted(eigen, key=lambda d: d.nr)),
                                    scenario_id=str(scenario.get("id") or "")))
    if len(eenheden) == 1:
        return Werkvolgorde(ordening="deelvraag", eenheden=zonder.eenheden, meldingen=(
            "Geen deelvraag hangt aan een stap van het scenario: ik werk per deelvraag. Koppel de deelvragen aan de "
            "stappen om stap voor stap te werken.",))
    los = [d for d in deelvragen if d.id not in gehad]
    if los:
        eenheden.append(Eenheid(id=LOS, soort="deelvragen", label="de deelvragen zonder stap", deelvragen=tuple(los)))
        meldingen.append(f"{len(los)} {'deelvraag hangt' if len(los) == 1 else 'deelvragen hangen'} aan geen stap; "
                         "die doe ik aan het eind.")
    return Werkvolgorde(ordening="scenario", eenheden=tuple(eenheden), meldingen=tuple(meldingen))


def standen(voortgang: list[dict[str, Any]]) -> dict[str, str]:
    """De stand per onderwerp, uit `GET …/werkvoortgang?soort=regie`."""
    return {str(x.get("onderwerp") or ""): str(x.get("stand") or "") for x in voortgang
            if (x.get("soort") or SOORT) == SOORT}


def revisies(voortgang: list[dict[str, Any]]) -> dict[str, int]:
    """De revisie per onderwerp, uit dezelfde lezing als `standen`: een stap op een bestaande rij vraagt haar."""
    return {str(x.get("onderwerp") or ""): int(x["revisie"]) for x in voortgang
            if (x.get("soort") or SOORT) == SOORT and isinstance(x.get("revisie"), int) and x["revisie"] > 0}


def gedaan(eenheid: Eenheid, fase: str, stand: dict[str, str]) -> bool:
    return stand.get(onderwerp(fase, eenheid.id), "") in GEDAAN


def kandidaten(volgorde: Werkvolgorde, stand: dict[str, str]) -> list[tuple[Eenheid, Fase]]:
    """De fasen die nog open zijn, in volgorde. De regisseur neemt de eerste die werk heeft; een fase zonder werk (alle
    deelvragen al klaar, niets te annoteren, de basis vóór er iets geannoteerd is) slaat hij over, zonder iets te
    schrijven: zo blijft een voorstel zonder bijwerking."""
    return [(e, f) for e in volgorde.eenheden for f in e.fasen if not gedaan(e, f, stand)]


def afgerond(volgorde: Werkvolgorde, stand: dict[str, str]) -> list[Eenheid]:
    """De stappen waarvan de regie alle fasen deed: daar wacht het naspelen en de open punten op de jurist."""
    return [e for e in volgorde.eenheden
            if e.soort != "basis" and e.fasen and all(gedaan(e, f, stand) for f in e.fasen)]


def aan_jou(volgorde: Werkvolgorde, stand: dict[str, str], scenarios: list[dict[str, Any]]) -> list[str]:
    """Wat de jurist zelf doet (fase 4 en 5) bij de stappen die de regie afrondde. De regie start het niet; een fase die
    niet in de set staat, noemt ze niet."""
    klaar = afgerond(volgorde, stand)
    if not klaar:
        return []
    uit = []
    naspeling = {str(s.get("id") or ""): s.get("naspeling") for s in scenarios}
    per_scenario: dict[str, list[Eenheid]] = {}
    for e in klaar:
        if e.scenario_id:
            per_scenario.setdefault(e.scenario_id, []).append(e)
    for sid, stappen in (per_scenario.items() if "4" not in volgorde.buiten_set else ()):
        n = naspeling.get(sid)
        if not n or n.get("opnieuw_naspelen") or not n.get("afgerond"):
            uit.append(f"Fase 4: speel het scenario na tot en met {stappen[-1].label} (tab *Scenario*).")
    if "5" not in volgorde.buiten_set:
        uit.append("Fase 5: besluit de open punten van de regels die er nu zijn (*Kies een lezing*).")
    return uit
