"""Wat het agent-token mag: de routes die graph-qa aanroept, en verder niets.

De mens beslist (kaders): Lex stelt voor, de jurist besluit. Dat stond alleen in de code van de agent, terwijl de api
elk client-token alles liet doen. Nu weigert de api het agent-token buiten deze lijst, dus ook op elke
beslissingsroute (een annotatie beoordelen, een begrip accorderen, een kandidaat opnemen). Een besluit dat de jurist
in het gesprek neemt, loopt via een route die alleen de stand van een stap zet en zijn userid draagt.

De lijst is gelijk aan de aanroepen van graph-qa (`agent/wetsanalyse_api.py` en de leesclients); `tests/poort/test_agent_toegang.py`
bewaakt dat in beide richtingen. Een nieuwe aanroep van graph-qa hoort dus hier, en een beslissingsroute hoort er
nooit in (`BESLISSINGEN` in die test).
"""
from __future__ import annotations

import re

#: De client-id van graph-qa in `WETSANALYSE_API_TOKENS` (`deploy/azure/README.md`).
AGENT_CLIENT = "graph-qa"

TOEGESTAAN: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/v1/annotatie/dekking"),
    ("GET", "/v1/connectors"),
    ("GET", "/v1/delegaties"),
    ("GET", "/v1/delegaties/{}"),
    # Eigen documenten (ADR-019 fase 2): de bijlagen van het gesprek, de tekst per pagina en zoeken. Per gebruiker gescopet
    # met de X-User-Id van de beurt; uploaden, koppelen en verwijderen doet alleen de gebruiker.
    ("GET", "/v1/documenten"),
    ("GET", "/v1/documenten/zoek"),
    # De passages die een bepaling noemen (plan kennis-retrieval X1b), in hetzelfde bereik als zoeken; hoogstens 20.
    ("GET", "/v1/documenten/noemt"),
    ("GET", "/v1/documenten/{}/paginas"),
    ("GET", "/v1/documenten/{}/paginas/{}/beeld"),
    # De kennisbank (plan fase 5, 5f): de geldende stukken; lezen en zoeken langs de routes hierboven.
    ("GET", "/v1/kennisbank"),
    # Opschonen na verwijderen (D8.2): de opdrachten ophalen en afmelden; de api kent graph-qa niet.
    ("GET", "/v1/opschoning/documenten"),
    ("POST", "/v1/opschoning/documenten/{}/klaar"),
    ("GET", "/v1/modelkeuzes"),
    ("GET", "/v1/regels"),
    ("GET", "/v1/werkgebieden/{}/regels/{}"),
    # De regels-agent (R5, ADR-018 bijlage A §3; ADR-021 §7): de regels van het werkgebied en hun keten lezen, en een
    # voorstelkaartje neerleggen. Lex schrijft geen regel (`POST …/regels` staat hier dus niet in), en *Regel maken*
    # (`…/voorstellen/{}/overnemen`), *Niet nu*, accorderen, heropenen, afwijzen en wissen ook niet.
    ("GET", "/v1/werkgebieden/{}/regels"),
    ("GET", "/v1/werkgebieden/{}/regels/hierarchie"),
    ("POST", "/v1/werkgebieden/{}/regels/voorstellen"),
    # Lex werkt een regel uit (ADR-021 bijlage B): een kaartrun starten en lezen, de levensloop en de uitkomst, en de open
    # voorstellen lezen (bij `alles` rusten uitleg en voorbeelden op het voorstel `gevallen`). Overnemen en afwijzen
    # (`…/kaart-voorstellen/{}/overnemen`, `/afwijzen`) zijn van de jurist en staan hier nooit in.
    ("POST", "/v1/werkgebieden/{}/regels/{}/kaart-runs"),
    ("GET", "/v1/werkgebieden/{}/regels/{}/kaart-runs/{}"),
    ("POST", "/v1/werkgebieden/{}/regels/{}/kaart-runs/{}/loopt"),
    ("POST", "/v1/werkgebieden/{}/regels/{}/kaart-runs/{}/mislukt"),
    ("PUT", "/v1/werkgebieden/{}/regels/{}/kaart-runs/{}/uitkomst"),
    ("GET", "/v1/werkgebieden/{}/regels/{}/kaart-voorstellen"),
    # De stand van het werk (bijlage A §5.4): lezen, en in behandeling of voorlopig afgerond zetten. De besluitroute
    # (`…/besluit`: beoordelen, heropenen) is van de jurist en staat hier nooit in.
    ("GET", "/v1/werkgebieden/{}/werkvoortgang"),
    ("POST", "/v1/werkgebieden/{}/werkvoortgang/{}/{}/stap"),
    # De herleiding (G4) lezen, voor de workflow *werk dit diagram uit* (G11): per formulering de stand van begrip, regel
    # en open punt. Alleen lezen.
    ("GET", "/v1/werkgebieden/{}/herleiding"),
    # De begrippen van het werkgebied met hun koppelingen: welk begrip een markering draagt (de regels-agent).
    ("GET", "/v1/werkgebieden/{}/begrippen"),
    # De juridische scenario's (G10b): lezen, voor de leestool get_scenario en de intake.
    ("GET", "/v1/werkgebieden/{}/scenarios"),
    ("GET", "/v1/werkgebieden/{}/scenarios/{}"),
    # Het stapvoorstel uit de relaties (G10e, fase 5b): alleen lezen, zonder model; Lex vult het scenario ermee aan (5c).
    ("GET", "/v1/werkgebieden/{}/scenarios/{}/voorstel"),
    # G10c: Lex stelt in de intake het happy scenario op (alleen met herkomst `lex`, dus als concept; `scenarios.py`
    # weigert een ander), een nieuwe revisie of variant bij het aanvullen, en hangt de deelvragen aan de stappen.
    # Accorderen en heropenen blijven van de jurist.
    ("POST", "/v1/werkgebieden/{}/scenarios"),
    ("PATCH", "/v1/werkgebieden/{}/scenarios/{}"),
    ("POST", "/v1/werkgebieden/{}/scenarios/{}/stappen/{}/deelvragen"),
    ("GET", "/v1/annotatie/elementen/{}"),
    ("GET", "/v1/annotatie/weergave"),
    ("GET", "/v1/begrippen"),
    ("GET", "/v1/begrippen/{}"),
    ("GET", "/v1/verbruik/controle"),
    ("GET", "/v1/werkgebieden"),
    ("GET", "/v1/werkgebieden/{}"),
    ("GET", "/v1/werkgebieden/{}/annotatie-werkvoorraad"),
    ("GET", "/v1/werkgebieden/{}/begrippen-runs/{}"),
    ("GET", "/v1/werkgebieden/{}/begrippen/{}"),
    ("GET", "/v1/werkgebieden/{}/begrippen/{}/kaart-runs/{}"),
    ("GET", "/v1/werkgebieden/{}/begrippen/{}/voorstellen"),
    ("GET", "/v1/werkgebieden/{}/bepalingen"),
    ("GET", "/v1/werkgebieden/{}/bronnen-runs/{}"),
    ("GET", "/v1/werkgebieden/{}/bronselectie"),
    ("GET", "/v1/werkgebieden/{}/deelvragen/dekking"),
    ("GET", "/v1/werkgebieden/{}/groepen"),
    ("GET", "/v1/werkgebieden/{}/kandidaten"),
    ("GET", "/v1/werkgebieden/{}/relaties"),
    ("GET", "/v1/werkgebieden/{}/thema-voorstel"),
    ("GET", "/v1/werkgebieden/{}/verdieping"),
    ("PATCH", "/v1/delegaties/{}"),
    ("PATCH", "/v1/werkgebieden/{}"),
    ("POST", "/v1/annotatie/lagen/batch"),
    ("POST", "/v1/annotatie/zoeken"),
    ("POST", "/v1/begrippen/verifieer"),
    ("POST", "/v1/delegaties"),
    ("POST", "/v1/gesprekken"),
    ("POST", "/v1/gesprekken/{}/berichten"),
    ("POST", "/v1/verbruik"),
    ("POST", "/v1/werkgebieden"),
    ("POST", "/v1/werkgebieden/{}/begrippen-runs"),
    ("POST", "/v1/werkgebieden/{}/begrippen-runs/{}/loopt"),
    ("POST", "/v1/werkgebieden/{}/begrippen-runs/{}/mislukt"),
    ("POST", "/v1/werkgebieden/{}/begrippen/{}/kaart-runs"),
    ("POST", "/v1/werkgebieden/{}/begrippen/{}/kaart-runs/{}/loopt"),
    ("POST", "/v1/werkgebieden/{}/begrippen/{}/kaart-runs/{}/mislukt"),
    ("POST", "/v1/werkgebieden/{}/bronnen-runs"),
    ("POST", "/v1/werkgebieden/{}/bronnen-runs/{}/loopt"),
    ("POST", "/v1/werkgebieden/{}/bronnen-runs/{}/mislukt"),
    ("POST", "/v1/werkgebieden/{}/bronselectie/{}/status"),
    ("POST", "/v1/werkgebieden/{}/bronselectie/{}/voorstellen"),
    ("POST", "/v1/werkgebieden/{}/deelvragen/voorstellen"),
    # Een onderzoekspunt dat de analist in het gesprek noemt (bronselectie, lessenbundel 4): Lex legt het vast als open
    # punt. De keuze bij een open punt (`…/besluit`) staat hier nooit in (ADR-018 bijlage A §3.2).
    ("POST", "/v1/werkgebieden/{}/open-punten"),
    # G12 (plan methode-gaten fase 5, 5d): Lex zet bij een lezing wat hij in de wetsgeschiedenis of de rechtspraak las,
    # met de letterlijke passage. Alleen toevoegen; de keuze, de status en het afvinken van `te_toetsen` blijven van de jurist.
    ("POST", "/v1/werkgebieden/{}/open-punten/{}/onderbouwing"),
    # De leesronde (5e): het open punt lezen (lezingen, grondslag, `te_toetsen`) om er een leesplan uit te maken.
    ("GET", "/v1/werkgebieden/{}/open-punten/{}"),
    ("PUT", "/v1/werkgebieden/{}/begrippen-runs/{}/batches/{}"),
    ("PUT", "/v1/werkgebieden/{}/begrippen-runs/{}/uitkomst"),
    ("PUT", "/v1/werkgebieden/{}/begrippen-runs/{}/verdieping"),
    ("PUT", "/v1/werkgebieden/{}/begrippen/{}/kaart-runs/{}/uitkomst"),
    ("PUT", "/v1/werkgebieden/{}/bronnen-runs/{}/uitkomst"),
    # Wat er in het image van graph-qa zit (ADR-016 §B1). De enige route van de werkplaats voor dit token.
    ("PUT", "/v1/werkplaats/image"),
})


#: `main.py` hangt elke router onder dit voorvoegsel. Een route kent alleen zijn eigen pad, zonder dat voorvoegsel.
VOORVOEGSEL = "/v1"


def _vorm(pad: str) -> str:
    pad = pad if pad.startswith(VOORVOEGSEL + "/") else VOORVOEGSEL + pad
    return re.sub(r"\{[^{}]+\}", "{}", pad).rstrip("/") or "/"


def mag(client_id: str, methode: str, route_pad: str) -> bool:
    """Mag deze client deze route aanroepen? Alleen het agent-token is begrensd."""
    return client_id != AGENT_CLIENT or (methode.upper(), _vorm(route_pad)) in TOEGESTAAN
