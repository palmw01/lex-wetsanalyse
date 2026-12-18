"""De peildatum over alle lagen (plan kennis-retrieval X4c, ADR-020 §6).

De beurt draagt een peildatum: een datum die de vraag zelf noemt ("op 1 januari 2020", "peildatum 2020-01-01"), anders
die van het werkgebied (`State.werkgebied_peildatum`), behalve als de vraag een ander moment noemt ("in 2015"). **De code geeft hem mee, niet het model:**

- **Een tool die tijd kent** (een argument `peildatum` in haar schema: de wetgeving buiten de kennisgraaf, de rechtspraak
  bij een artikel) krijgt hem in `met_peildatum`. Een peildatum die het model zelf meegeeft, wint alleen als hij uit de
  vraag komt (de uitwerkingskeuze van ADR-020 §6); heeft de code geen peildatum, dan blijft die van het model staan.
  Een peildatum buiten de toestand in de graaf blijft zo naar wetgeving live gaan (`get_wettekst` beslist dat zelf).
- **Een graaftool filtert niet, ze labelt** (KR8: de graaf heeft één toestand). `label` zet op het resultaat welke
  regelingen op de peildatum een andere tekst hadden dan de graaf toont, met de toestand en de weg naar de tekst van
  toen; een rij wordt nooit weggelaten. Gold alles toen, of is de peildatum er niet, dan is het resultaat byte-gelijk.
- **De kennisbank** krijgt hem via de documentpoort (ADR-020 §7, F6).
- **Het antwoord zegt het**: `leemte` geeft het blok dat `finalize_node` onder een antwoord met zo'n bepaling zet.

Een datum die een model uit een tekst leest, komt er nooit in: de vraag lezen gebeurt hier, met een vaste regel.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from datetime import date
from typing import Any
from urllib.parse import unquote

from bronmodel.antwoord import Leemte
from bronmodel.rang import Geldigheid, geldigheid

from .regelingstand import stand

MAANDEN = {m: i for i, m in enumerate(("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
                                       "september", "oktober", "november", "december"), start=1)}
_DATUM = (r"(?P<d>\d{1,2})\s+(?P<m>" + "|".join(MAANDEN) + r")\s+(?P<j>\d{4})"
          r"|(?P<d2>\d{1,2})-(?P<m2>\d{1,2})-(?P<j2>\d{4})"
          r"|(?P<j3>\d{4})-(?P<m3>\d{2})-(?P<d3>\d{2})")
#: Een datum met een woord ervoor dat haar een peildatum maakt ("op", "per", "peildatum", "geldend op", "gold op"). Een
#: kale datum in een vraag is vaak iets anders (de datum van een uitspraak, een besluit): die telt niet.
_PEILDATUM = re.compile(r"\b(?P<woord>peildatum[:]?|(?:geldend|geldig|gold|golden|geldt|gelden|luidde|luidden|luidt|luiden)"
                        r"\s+op|per|op)\s+(?:" + _DATUM + r")\b", re.IGNORECASE)
#: Een gebeurtenis in dezelfde zin (tot een komma of zinseinde) maakt van "op <datum>" of "per <datum>" de datum van die gebeurtenis, geen peildatum:
#: "oordeelde de Hoge Raad op 12 mei 2021", "het bezwaar dat op 3 maart 2021 is ingediend" (review dec 2026, GT4). Een
#: tijdswoord direct ervoor ("gold op", "peildatum") gaat voor.
_GEBEURTENIS = re.compile(
    r"\b(?:oordeelde|oordeelden|oordeelt|geoordeeld|besliste|beslisten|beslist|besloot|besloten|gewezen|"
    r"ingediend|ingesteld|aangevraagd|verzonden|gedagtekend|ontvangen|genomen|vastgesteld|gepubliceerd|bekendgemaakt|"
    r"ondertekend|gedaan|opgelegd|verleend|geboren|overleden|gehouden|uitgesproken)\b", re.IGNORECASE)
_ZIN_GRENS = re.compile(r"[.?!;,\n]")
#: Een jaar als moment: met een voorzetsel ("in 2015", "per 2015"). Dan vraagt de vraag naar de tekst op dat moment, ook als
#: `uit_vraag` er geen dag uit kan lezen (review dec 2026, GT3).
_JAAR = re.compile(r"\b(?:in|op|per|tot|sinds|vanaf|vóór|voor|na|rond|uit)\s+(?P<jaar>(?:19|20)\d{2})\b(?![-./]\d)",
                   re.IGNORECASE)

#: Een tool die het argument `peildatum` alleen met een ander argument aanneemt.
VEREIST: dict[str, str] = {"zoek_uitspraken": "artikel"}


def _iso(m: re.Match[str]) -> str:
    try:
        if m.group("j"):
            return date(int(m.group("j")), MAANDEN[m.group("m").lower()], int(m.group("d"))).isoformat()
        if m.group("j2"):
            return date(int(m.group("j2")), int(m.group("m2")), int(m.group("d2"))).isoformat()
        return date(int(m.group("j3")), int(m.group("m3")), int(m.group("d3"))).isoformat()
    except ValueError:  # 31 februari
        return ""


def _zin_om(tekst: str, m: re.Match[str]) -> str:
    """De zin (tot een komma) om een treffer heen, zonder de treffer zelf."""
    begin = max((g.end() for g in _ZIN_GRENS.finditer(tekst, 0, m.start())), default=0)
    eind = g.start() if (g := _ZIN_GRENS.search(tekst, m.end())) else len(tekst)
    return tekst[begin:m.start()] + " " + tekst[m.end():eind]


def _is_peildatum(tekst: str, m: re.Match[str]) -> bool:
    """Is deze "op/per <datum>" een peildatum? Een tijdswoord ervoor ("gold op", "peildatum") wel; een kaal "op" of "per"
    niet als dezelfde zin een gebeurtenis noemt (`_GEBEURTENIS`)."""
    if m.group("woord").casefold() not in ("op", "per"):
        return True
    return not _GEBEURTENIS.search(_zin_om(tekst, m))


def uit_vraag(tekst: str) -> str:
    """De peildatum die de vraag noemt (ISO), of leeg. Noemt ze er meer dan één, dan is niet te zeggen welke bedoeld is:
    leeg. Een datum van een gebeurtenis ("oordeelde de Hoge Raad op 12 mei 2021") is geen peildatum (`_is_peildatum`)."""
    tekst = tekst or ""
    data = {d for m in _PEILDATUM.finditer(tekst) if _is_peildatum(tekst, m) and (d := _iso(m))}
    return data.pop() if len(data) == 1 else ""


def _getypt(state: Mapping[str, Any]) -> list[str]:
    """Wat de gebruiker zelf typte: de vraag van deze beurt en zijn eerdere berichten in het gesprek."""
    teksten = [str(state.get("question") or "")]
    for b in state.get("messages") or []:
        if not isinstance(b, dict) or b.get("role") != "user":
            continue
        inhoud = b.get("content")
        if isinstance(inhoud, str):
            teksten.append(inhoud)
        elif isinstance(inhoud, list):
            teksten += [str(d.get("text") or "") for d in inhoud if isinstance(d, dict) and d.get("type") == "text"]
    return teksten


def _data_in(teksten: list[str]) -> set[str]:
    """Elke datum (ISO) die in de teksten staat, in welke vorm ook."""
    return {d for t in teksten for m in re.finditer(_DATUM, t, re.IGNORECASE) if (d := _iso(m))}


def noemt_ander_moment(vraag: str, peil: str) -> bool:
    """Noemt de vraag een moment (een datum, of een jaar als "in 2015") dat niet op de peildatum `peil` valt? Dan mag de
    peildatum van het werkgebied het niet overschrijven (review dec 2026, GT3)."""
    vraag = vraag or ""
    if any(_is_peildatum(vraag, m) and (d := _iso(m)) and d != peil for m in _PEILDATUM.finditer(vraag)):
        return True
    return any(m.group("jaar") != peil[:4] and not _GEBEURTENIS.search(_zin_om(vraag, m)) for m in _JAAR.finditer(vraag))


def van_beurt(state: Mapping[str, Any]) -> tuple[str, str]:
    """(peildatum, herkomst) van de beurt: `vraag` als de vraag er een noemt, anders `werkgebied`; ("", "") zonder.

    De vraag is wat de gebruiker typte (`question`). Een datum uit de door een model herschreven vraag
    (`zelfstandige_vraag`, `overdracht.py`) telt alleen als de gebruiker hem zelf typte, in deze vraag of eerder in het
    gesprek: een datum die een model uit een tekst leest, komt er nooit in (review dec 2026, GT5). De peildatum van het
    werkgebied vult aan, maar overschrijft geen moment dat de vraag noemt en dat `uit_vraag` niet tot een dag kan lezen
    ("Hoe luidde artikel 25 in 2015?"): dan heeft de beurt geen peildatum en blijft die van het model staan (GT3)."""
    vraag = str(state.get("question") or "")
    if d := uit_vraag(vraag):
        return d, "vraag"
    if (d := uit_vraag(str(state.get("zelfstandige_vraag") or ""))) and d in _data_in(_getypt(state)):
        return d, "vraag"
    if (d := str(state.get("werkgebied_peildatum") or "").strip()[:10]) and not noemt_ander_moment(vraag, d):
        return d, "werkgebied"
    return "", ""


def tools_met_peildatum() -> frozenset[str]:
    """De tools met een argument `peildatum` in hun schema: uit de toollaag, dus een nieuwe tool valt er vanzelf onder."""
    from .tools import TOOLS

    return frozenset(t["name"] for t in TOOLS if "peildatum" in (t.get("input_schema") or {}).get("properties", {}))


def graaftools() -> frozenset[str]:
    """De tools die de wettekst uit de kennisgraaf lezen: alles behalve annotaties, begrippen, regels, documenten en de
    tools van een connector."""
    from .tools import CONNECTOR_TOOLS, TOOLS
    from .tools.annotatie_tools import ANNOTATIE_TOOL_NAMEN
    from .tools.begrip_tools import AFGELEIDE_TOOL_NAMEN, BEGRIP_TOOL_NAMEN
    from .tools.document_tools import DOCUMENT_TOOL_NAMEN
    from .tools.regel_tools import REGEL_TOOL_NAMEN

    return (frozenset(t["name"] for t in TOOLS) - CONNECTOR_TOOLS - ANNOTATIE_TOOL_NAMEN - BEGRIP_TOOL_NAMEN
            - AFGELEIDE_TOOL_NAMEN - DOCUMENT_TOOL_NAMEN - REGEL_TOOL_NAMEN)


def met_peildatum(naam: str, args: dict[str, Any], state: Mapping[str, Any], *,
                  van_model: bool = True) -> dict[str, Any]:
    """De argumenten met de peildatum van de beurt, als de tool tijd kent. Ongewijzigd als er niets te zetten is.

    Bij een aanroep van het model wint de peildatum van de beurt (die uit de vraag, of die van het werkgebied) van een
    andere die het model meegaf; zonder peildatum van de beurt blijft die van het model staan. Noemt de vraag een ander
    moment dan de peildatum van het werkgebied ("in 2015"), dan heeft de beurt er geen (`van_beurt`), en blijft die van
    het model dus ook staan (review dec 2026, GT3). Code die een tool zelf
    aanroept met een peildatum (een route die hem uit de vraag haalde), houdt de hare: daar vult dit alleen aan."""
    if naam not in tools_met_peildatum() or (VEREIST.get(naam) and not args.get(VEREIST[naam])):
        return args
    peil, _ = van_beurt(state)
    eigen = str(args.get("peildatum") or "").strip()
    if not peil or eigen == peil or (eigen and not van_model):
        return args
    return {**args, "peildatum": peil}


_BWB = re.compile(r"urn:bwb:(BWB[RV]\d{7})\b")
#: Zoveel regelingen labelt één resultaat hoogstens (één query; de rest staat er toch al in).
MAX_REGELINGEN = 20


def _bwbs(raw: str) -> list[str]:
    return list(dict.fromkeys(_BWB.findall(raw or "")))[:MAX_REGELINGEN]


def niet_op_peildatum(graph: Any, bwbs: list[str], peil: str) -> list[dict[str, str]]:
    """De regelingen waarvan de toestand in de graaf op de peildatum (nog) niet gold, met die toestand."""
    if not peil or not bwbs or graph is None:
        return []
    uit = []
    for bwb, s in stand(graph, bwbs).items():
        g: Geldigheid = geldigheid("wettekst", s)
        if g.op(peil) == "nee":
            uit.append({"bwb_id": bwb, "van": g.van, **({"tot": g.tot} if g.tot else {})})
    return sorted(uit, key=lambda x: x["bwb_id"])


#: Zoveel aanroepen draagt het label hoogstens (`lees_toen`): de artikelen van het resultaat in volgorde, per regeling.
MAX_LEES_TOEN = 3
#: De connector en zijn leestool voor de tekst van een andere toestand dan die in de graaf (ADR-013, wetgeving live).
LIVE, LEES_LIVE, ZOEK_LIVE = "wetgeving_live", "get_wettekst", "zoek_artikelen"


def lees_toen(raw: str, regelingen: list[dict[str, str]], peil: str) -> list[dict[str, Any]]:
    """De concrete aanroepen voor de tekst die op de peildatum gold (eindmeting spoor X §4: in BK-17 zei het label dat er
    een andere tekst gold, maar las Lex die niet). Per regeling de artikelen die het resultaat noemt, als `get_wettekst`
    met bwb_id, artikel en peildatum; noemt het resultaat geen artikel van die regeling, dan `zoek_artikelen` op de
    peildatum. Hoogstens `MAX_LEES_TOEN`, in de volgorde van het resultaat.

    Bewust een aanroep in het label en niet de tekst zelf: ophalen in code is een aanroep bij overheid.nl in elke
    graaftool, ook als de vraag die tekst niet nodig heeft, en een heel artikel erbij past niet in de begroting van het
    graafresultaat. Een klaargezette aanroep kost niets tot hij gebruikt wordt, net als `vervolg` en `openen`."""
    uit: list[dict[str, Any]] = []
    for r in regelingen:
        bwb = r["bwb_id"]
        # Eén IRI-segment, zoals de importer het schrijft: een dubbele punt in het nummer staat er als %3A (Awb 3:40).
        artikelen = list(dict.fromkeys(unquote(a) for a in re.findall(rf"urn:bwb:{bwb}:artikel:([^:\s\"'\\]+)", raw)))
        uit += ([{"tool": LEES_LIVE, "args": {"bwb_id": bwb, "artikel": a, "peildatum": peil}} for a in artikelen]
                or [{"tool": ZOEK_LIVE, "args": {"bwb_id": bwb, "peildatum": peil}}])
    return uit[:MAX_LEES_TOEN]


def live_aan(state: Mapping[str, Any], settings: Any) -> bool:
    """Staat de wetgeving buiten de kennisgraaf in deze beurt aan (de straat, en de bronnen van de beurt)? Zonder settings
    (een test, een aanroep buiten een beurt) is dat niet te zeggen: dan wel, en de toollaag weigert het zelf."""
    if settings is None:
        return True
    from .tools import actieve_connectors

    return LIVE in actieve_connectors(settings, state.get("bronnen"))


def aanwijzing(peil: str, herkomst: str, regelingen: list[dict[str, str]],
               aanroepen: list[dict[str, Any]] | None = None) -> str:
    """De zin voor het model bij een resultaat met tekst die op de peildatum niet gold, met de volgende stap: de
    aanroepen in `peildatum.lees_toen`, of zeggen dat alleen de huidige tekst er is."""
    bron = "uit de vraag" if herkomst == "vraag" else "van het werkgebied"
    welke = ", ".join(f"{r['bwb_id']} (in de graaf vanaf {r['van']})" for r in regelingen)
    zin = (f"Peildatum {peil} ({bron}): de kennisgraaf toont van {welke} een tekst die op de peildatum nog niet gold, "
           f"of niet meer. Zeg dat in je antwoord. ")
    if not aanroepen:
        return zin + ("De wetgeving buiten de kennisgraaf staat in deze beurt niet aan: zeg dat je alleen de huidige "
                      "tekst hebt. ")
    eerste = aanroepen[0]
    return zin + (f"Gaat de vraag over de tekst van toen, lees die dan met de aanroep in 'peildatum.lees_toen' "
                  f"(eerst {eerste['tool']} {json.dumps(eerste['args'], ensure_ascii=False)}) voordat je antwoordt. ")


def label(naam: str, raw: str, state: Mapping[str, Any], graph: Any, settings: Any = None) -> str:
    """Het resultaat van een graaftool met het label `peildatum` als een regeling erin op de peildatum een andere tekst
    had dan de graaf toont (ADR-020 §6), met de aanroepen voor de tekst van toen (`lees_toen`) als de wetgeving buiten de
    kennisgraaf aanstaat. Anders, en bij een fout of een resultaat dat geen JSON-object is, ongewijzigd."""
    if naam not in graaftools():
        return raw
    peil, herkomst = van_beurt(state)
    if not peil:
        return raw
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return raw
    if not isinstance(data, dict) or data.get("status") not in ("ok", "partial"):
        return raw
    regelingen = niet_op_peildatum(graph, _bwbs(raw), peil)
    if not regelingen:
        return raw
    aanroepen = lees_toen(raw, regelingen, peil) if live_aan(state, settings) else []
    data["peildatum"] = {"datum": peil, "herkomst": herkomst, "op_peildatum": "nee", "regelingen": regelingen,
                         **({"lees_toen": aanroepen} if aanroepen else {})}
    data["toelichting"] = (str(data.get("toelichting") or "") + " "
                           + aanwijzing(peil, herkomst, regelingen, aanroepen)).strip()
    return json.dumps(data, ensure_ascii=False)


def _bepalingen(antwoord: Mapping[str, Any]) -> Iterator[str]:
    """Het BWB-id van elke bepaling die het antwoord als wettekst toont (blokken `wettekst` en `citaten`)."""
    for blok in antwoord.get("blokken") or []:
        if isinstance(blok, dict) and blok.get("soort") in ("wettekst", "citaten"):
            for x in blok.get("items") or []:
                iri = str(((x or {}).get("vindplaats") or {}).get("iri", "")) if isinstance(x, dict) else ""
                if m := _BWB.match(iri):
                    yield m.group(1)


def leemte(antwoord: Mapping[str, Any], state: Mapping[str, Any], graph: Any) -> dict[str, Any] | None:
    """Het blok `leemte` voor een antwoord dat wettekst toont die op de peildatum niet gold, of None. Uit code: het
    antwoord zegt het, ook als het model het vergat."""
    peil, herkomst = van_beurt(state)
    regelingen = niet_op_peildatum(graph, list(dict.fromkeys(_bepalingen(antwoord))), peil) if peil else []
    if not regelingen:
        return None
    bron = "die de vraag noemt" if herkomst == "vraag" else "van het werkgebied"
    welke = "; ".join(f"{r['bwb_id']}: de getoonde tekst geldt vanaf {r['van']}" for r in regelingen)
    return Leemte(tekst=f"Op de peildatum {peil} ({bron}) gold een andere tekst dan hierboven staat ({welke}). "
                        "De kennisgraaf heeft per regeling één toestand.").model_dump()


def met_leemte(antwoord: dict[str, Any], state: Mapping[str, Any], graph: Any) -> dict[str, Any]:
    """Het antwoord met de leemte over de peildatum vóór een twijfel- of leemteblok, of ongewijzigd."""
    if not antwoord or graph is None or (blok := leemte(antwoord, state, graph)) is None:
        return antwoord
    blokken = list(antwoord.get("blokken") or [])
    plek = next((i for i, b in enumerate(blokken) if isinstance(b, dict) and b.get("soort") in ("twijfel", "leemte")),
                len(blokken))
    return {**antwoord, "blokken": [*blokken[:plek], blok, *blokken[plek:]]}


__all__ = ["LEES_LIVE", "LIVE", "MAX_LEES_TOEN", "MAX_REGELINGEN", "ZOEK_LIVE", "lees_toen", "live_aan", "VEREIST", "aanwijzing", "graaftools", "label", "leemte", "met_leemte", "met_peildatum",
           "niet_op_peildatum", "tools_met_peildatum", "uit_vraag", "van_beurt"]
