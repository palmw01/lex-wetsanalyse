"""De kern van de regels-agent (R5, ADR-018 bijlage A §2.2): vijf taken in code, zonder model en zonder I/O.

Alles werkt op één **dossier**: wat de api over een werkgebied geeft, in één vorm die ook als bevroren testset in de repo
kan staan (`eval/regels_meting.py`, schema `regelset/1`):

- `bepalingen`: per bron met de rol *analyseren* de weergave als lijst (`GET weergave?vorm=lijst`: de markeringen en hun
  relaties) en het skelet (`?vorm=skelet`: per Afleidingsregel de opbouw en de gaten uit `regelskelet.gaten`);
- `begrippen` (id, naam, status) en `primair` (per markering het begrip dat zij aanduidt);
- `regels` (de volledige regels, met `gaten` uit `regel_store.regel_gaten`) en `keten` (`GET …/regels/hierarchie`);
- `voortgang` (`GET …/werkvoortgang?soort=regels`).

De gaten en de keten rekent de api; deze module leest ze en rekent ze niet na (één toets, bijlage A §3.3). Wat de module
zelf afleidt, is wat er nog niet is: welke uitvoer een regel nodig heeft (`inventaris`), een conceptregel uit het skelet
(`concept`), of de gevallen van een uitvoer elkaar uitsluiten (`uitsluiting`), en een voorbeeldtabel (`voorbeelden`).
Lex stelt voor, de jurist beslist: niets hier is een besluit, en een gat is een signaal, geen afwijzing (M-3b-0).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from . import jas_operatoren

#: De drie soorten dragers van een regel volgens de methode (`references/afleidingsregels.md`, *Waarop een regel rust*).
DRAGERSOORTEN = ("afleidingsregel", "rechtsbetrekking", "tijdsaanduiding")
#: Een Tijdsaanduiding leidt een tijdstip af als er een Operator in haar tekst staat met operanden ("zes weken *na* de
#: dagtekening"). Zo legt de relatiecatalogus het vast (`relaties.json`): `operand` wijst naar een Operator, `invoer`
#: naar een Afleidingsregel of Voorwaarde, nooit naar een Tijdsaanduiding.
OPERATOR = "Operator"
_KLASSE = {"Afleidingsregel": "afleidingsregel", "Rechtsbetrekking": "rechtsbetrekking",
           "Tijdsaanduiding": "tijdsaanduiding"}
ONGELDIG = frozenset({"rejected", "vervangen"})
#: Een regel die meedoet (`regel_store.keten` laat dezelfde weg).
NIET_GELDEND = frozenset({"afgewezen", "vervangen"})
WAARDEN = frozenset({"Variabele en variabelewaarde", "Parameter en parameterwaarde", "Tijdsaanduiding"})
PARAMETER = "Parameter en parameterwaarde"
#: Hoogstens zoveel tekens vaste tekst in een uitkomst (`regel_contracts.MAX_TEKSTDEEL`).
MAX_TEKSTDEEL = 500


def normaal(tekst: str) -> str:
    """Hoofdletters, diakrieten en witruimte weg: zo vergelijkt de agent namen."""
    t = unicodedata.normalize("NFKD", tekst or "").encode("ascii", "ignore").decode()
    return " ".join(t.casefold().split())


#: De vorm van een regelbegrip (skill, `afleidingsregels.md`): "bepalen [van] [de|het] <uitvoer>".
_REGELBEGRIP = re.compile(r"^bepalen\s+(?:van\s+)?(?:de\s+|het\s+|een\s+)?(?P<kern>.+)$")


def regelbegrip_kern(naam: str) -> str:
    """Wat een regelbegrip bepaalt ("bepalen van het aantal termijnen" → "aantal termijnen"), of leeg als de naam geen
    regelbegrip is."""
    m = _REGELBEGRIP.match(normaal(naam))
    return m.group("kern") if m else ""


#: Een lidwoord vooraan ("het jaar", "de dagtekening"). Na `normaal` is "één" ook "een": voor het vergelijken van namen
#: maakt dat niet uit.
_LIDWOORD = re.compile(r"^(?:de|het|een|'t)\s+")


def zonder_lidwoord(tekst: str) -> str:
    """De naam zoals een begrip heet: genormaliseerd, zonder lidwoord vooraan ("Het jaar" → "jaar")."""
    return _LIDWOORD.sub("", normaal(tekst))


def _binnen(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Ligt markering a in de tekst van markering b (dezelfde bronnode, het anker van a binnen dat van b)?"""
    if not a or not b or a.get("eigenaar_iri") != b.get("eigenaar_iri"):
        return False
    aa, bb = (a.get("ankers") or [{}])[0], (b.get("ankers") or [{}])[0]
    try:
        return bb["start"] <= aa["start"] and aa["eind"] <= bb["eind"]
    except (KeyError, TypeError):
        return False


def _start(e: dict[str, Any]) -> int:
    return int(((e.get("ankers") or [{}])[0]).get("start") or 0)


# --- het dossier ----------------------------------------------------------------------------------------------------

@dataclass
class Dossier:
    werkgebied_id: str = ""
    bepalingen: list[dict[str, Any]] = field(default_factory=list)
    begrippen: list[dict[str, Any]] = field(default_factory=list)
    primair: dict[str, dict[str, Any]] = field(default_factory=dict)
    regels: list[dict[str, Any]] = field(default_factory=list)
    keten: dict[str, Any] = field(default_factory=dict)
    voortgang: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def uit(cls, data: dict[str, Any]) -> Dossier:
        return cls(**{k: data.get(k) or v for k, v in (("werkgebied_id", ""), ("bepalingen", []), ("begrippen", []),
                                                     ("primair", {}), ("regels", []), ("keten", {}),
                                                     ("voortgang", []))})

    def als_json(self) -> dict[str, Any]:
        return {"schema": "regelset/1", "werkgebied_id": self.werkgebied_id, "bepalingen": self.bepalingen,
                "begrippen": self.begrippen, "primair": self.primair, "regels": self.regels, "keten": self.keten,
                "voortgang": self.voortgang}

    # -- afgeleide indexen --

    def elementen(self) -> dict[str, dict[str, Any]]:
        """Elke geldige markering van het werkgebied, met haar bepaling; de volgorde is die van de bepalingen."""
        uit: dict[str, dict[str, Any]] = {}
        for b in self.bepalingen:
            for e in (b.get("lijst") or {}).get("elementen") or []:
                if e.get("lifecycle") != "rejected" and e["id"] not in uit:
                    uit[e["id"]] = {**e, "bron_iri": b.get("bron_iri", ""), "label": b.get("label", "")}
        return uit

    def relaties(self) -> list[dict[str, Any]]:
        gezien: dict[str, dict[str, Any]] = {}
        for b in self.bepalingen:
            for r in (b.get("lijst") or {}).get("relaties") or []:
                if r.get("lifecycle") not in ONGELDIG:
                    gezien.setdefault(r["id"], r)
        return list(gezien.values())

    def skeletten(self) -> dict[str, dict[str, Any]]:
        return {s["id"]: s for b in self.bepalingen for s in (b.get("skelet") or {}).get("regels") or []}

    def begrip(self, begrip_id: str) -> dict[str, Any] | None:
        return next((b for b in self.begrippen if b.get("id") == begrip_id), None)

    def begrip_van(self, element_id: str) -> dict[str, Any] | None:
        """Het begrip dat de markering primair aanduidt (`GET …/begrippen`, `primair`)."""
        p = self.primair.get(element_id)
        return {"id": p["begrip_id"], "naam": p.get("naam", "")} if p else None

    def uitvoer_van_regelbegrip(self, naam: str) -> dict[str, Any] | None:
        """Het uitvoerbegrip bij een regelbegrip: het begrip met precies wat het bepaalt als naam, anders het langste
        begrip waarmee dat begint ("de vervaldagen van de termijnen" → "vervaldag"). Nooit een ander regelbegrip."""
        kern = regelbegrip_kern(naam)
        if not kern:
            return None
        namen = [(normaal(b.get("naam", "")), b) for b in self.begrippen
                 if b.get("status") != "vervangen" and not regelbegrip_kern(b.get("naam", ""))]
        exact = next((b for n, b in namen if n == kern), None)
        if exact:
            return {"id": exact["id"], "naam": exact.get("naam", "")}
        langste = max(((n, b) for n, b in namen if n and kern.startswith(n)), key=lambda nb: len(nb[0]), default=None)
        return {"id": langste[1]["id"], "naam": langste[1].get("naam", "")} if langste else None

    def _gewone_begrippen(self) -> list[tuple[str, dict[str, Any]]]:
        """De begrippen die invoer of uitvoer kunnen zijn: geldend en geen regelbegrip, met hun genormaliseerde naam."""
        return [(normaal(b.get("naam", "")), b) for b in self.begrippen
                if b.get("status") != "vervangen" and b.get("naam") and not regelbegrip_kern(b.get("naam", ""))]

    def begrip_op_naam(self, tekst: str) -> dict[str, Any] | None:
        """Het begrip dat precies zo heet als de formulering, zonder lidwoord ("het jaar" → *jaar*)."""
        naam = zonder_lidwoord(tekst)
        b = next((b for n, b in self._gewone_begrippen() if n == naam), None)
        return {"id": b["id"], "naam": b.get("naam", "")} if b else None

    def begrippen_in(self, tekst: str) -> list[dict[str, Any]]:
        """De begrippen die een tekst bij naam noemt, op woordgrens, in de volgorde van de tekst. Een langere naam gaat
        voor een kortere die erin valt ("wettelijke betalingstermijn" telt niet ook als "betalingstermijn")."""
        t = normaal(tekst)
        treffers: list[tuple[int, int, dict[str, Any]]] = []
        for n, b in sorted(self._gewone_begrippen(), key=lambda nb: -len(nb[0])):
            for m in re.finditer(rf"(?<!\w){re.escape(n)}(?!\w)", t):
                if not any(s < m.end() and m.start() < e for s, e, _ in treffers):
                    treffers.append((m.start(), m.end(), b))
        uit: list[dict[str, Any]] = []
        for _, _, b in sorted(treffers, key=lambda x: x[0]):
            if b["id"] not in {u["id"] for u in uit}:
                uit.append({"id": b["id"], "naam": b.get("naam", "")})
        return uit

    def begrip_van_element(self, element_id: str, tekst: str = "") -> dict[str, Any] | None:
        """Het begrip van een formulering: wat zij primair aanduidt, anders het begrip dat zo heet."""
        return self.begrip_van(element_id) or (self.begrip_op_naam(tekst) if tekst else None)

    def waardebereik(self, begrip_id: str) -> dict[str, Any] | None:
        """Het waardebereik van een begrip (`Waardebereik` van de api), of None als het er niet is."""
        b = next((b for b in self.begrippen if b.get("id") == begrip_id), None)
        wb = (b or {}).get("waardebereik")
        return wb if isinstance(wb, dict) and wb.get("soort") else None

    def is_operator(self, begrip_id: str) -> bool:
        """Een operatorbegrip (klasse Operator, of een naam uit de operatorentabel), zoals de api het telt
        (`regeltekst.is_operator`): een bewerking, geen waarde; het krijgt geen waardebereik."""
        b = self.begrip(begrip_id) or {}
        return b.get("klasse") == OPERATOR or self.operator_code(begrip_id) is not None

    def operator_code(self, begrip_id: str) -> str | None:
        b = self.begrip(begrip_id) or {}
        return jas_operatoren.herken(str(b.get("naam") or ""), *(b.get("alternatieve_termen") or []))

    def naam(self, begrip_id: str) -> str:
        return next((b.get("naam") or "" for b in self.begrippen if b.get("id") == begrip_id), "") or begrip_id

    def keuzewaarden(self, begrip_id: str) -> list[dict[str, Any]]:
        """De waarden van een uitvoer die een keuze is: twee of meer formuleringen die het begrip aanduiden, elk met een
        eigen tekst, en geen getal, datum of termijn ("maandelijkse termijnen" of "één keer"). Anders leeg: dan is de
        uitvoer een hoogte, aantal of tijdstip, of is er maar één waarde."""
        if not begrip_id:
            return []
        el = self.elementen()
        aanduidingen = [el[i] for i, p in self.primair.items() if p.get("begrip_id") == begrip_id and i in el]
        if any(e.get("klasse") in ("Tijdsaanduiding", PARAMETER, "Rechtsbetrekking") or re.search(r"\d", e.get("tekst", ""))
               for e in aanduidingen):
            return []
        uit: list[dict[str, Any]] = []
        for e in sorted(aanduidingen, key=lambda e: (e.get("eigenaar_iri", ""), _start(e))):
            if zonder_lidwoord(e.get("tekst", "")) not in {zonder_lidwoord(u["tekst"]) for u in uit}:
                uit.append(e)
        return uit if len(uit) >= 2 else []

    def geldende_regels(self) -> list[dict[str, Any]]:
        return [r for r in self.regels if r.get("status") not in NIET_GELDEND]

    def stand(self, sleutel: str) -> str:
        return next((v["stand"] for v in self.voortgang if v.get("onderwerp") == sleutel), "niet_gestart")


def _ep(r: dict[str, Any], kant: str) -> dict[str, Any]:
    return r.get(kant) or {}


def _is(ep: dict[str, Any], element_id: str) -> bool:
    return ep.get("soort", "element") == "element" and ep.get("id") == element_id


# --- inventariseren -------------------------------------------------------------------------------------------------

@dataclass
class Drager:
    """Een formulering waarop een regel rust, met de uitvoer die de regel afleidt."""
    soort: str                                  # DRAGERSOORTEN
    element_id: str
    tekst: str
    bron_iri: str
    label: str
    uitvoer_element: str                        # de formulering van de uitvoer ("" als het skelet er geen heeft)
    uitvoer_tekst: str
    begrip_id: str = ""                         # het uitvoerbegrip, als het er is
    begrip: str = ""
    regelbegrip_id: str = ""                    # het regelbegrip dat de drager zelf aanduidt, als het er is
    toepassing_van: str = ""                    # de drager wiens regel deze formulering van toepassing verklaart
    regelbegrip: str = ""                       # de naam van dat regelbegrip

    @property
    def sleutel(self) -> str:
        """Het onderwerp van de stand (`werkvoortgang`): het uitvoerbegrip, anders de formulering."""
        return self.begrip_id or f"el:{self.uitvoer_element or self.element_id}"

    @property
    def uitvoer_naam(self) -> str:
        """De naam van de uitvoer op het kaartje en in het gesprek: het uitvoerbegrip, anders wat het regelbegrip bepaalt,
        anders een korte formulering van de uitvoer, anders de plek ("Invorderingswet 1990, art. 9 lid 5"). Nooit een wetszin
        (beoordeling 18 dec 2026: "De eerste termijn vervalt één maand na …" als uitvoer, afgekapt op 200 tekens)."""
        if self.begrip:
            return self.begrip
        if kern := regelbegrip_kern(self.regelbegrip):
            return kern
        if naam := next((t for t in (self.uitvoer_tekst, self.tekst) if is_naam(t)), ""):
            return " ".join(naam.split())
        return bron_label(self.label, self.bron_iri) or "uitvoer zonder naam"

    @property
    def uitvoer_formulering(self) -> str:
        """De formulering waaruit de uitvoer volgt: die van de uitvoer, anders de drager zelf."""
        return self.uitvoer_tekst or self.tekst


def is_naam(tekst: str) -> bool:
    """Kan deze formulering een naam zijn: kort, en geen zin (die begint met een hoofdletter)?"""
    t = " ".join((tekst or "").split())
    return bool(t) and len(t) <= 60 and len(t.split()) <= 8 and not t[:1].isupper()


def citaat(tekst: str, n: int = 120) -> str:
    """Een formulering tussen aanhalingstekens, ingekort op een woordgrens."""
    t = " ".join((tekst or "").split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"


#: Zo lang mag het citaat op een voorstelkaartje zijn (contract `bron.citaat`).
MAX_CITAAT = 600


def citaat_kaart(tekst: str) -> str:
    """De letterlijke dragertekst voor het kaartje: hoogstens `MAX_CITAAT` tekens, afgekapt op een woordgrens met …"""
    t = " ".join((tekst or "").split())
    if len(t) <= MAX_CITAAT:
        return t
    return t[:MAX_CITAAT - 2].rsplit(" ", 1)[0] + " …"


_ART_IRI = re.compile(r":artikel:(?P<art>[^:]+)(?::lid:(?P<lid>[^:]+))?$")


def bron_label(label: str, bron_iri: str) -> str:
    """De bepaling zoals de jurist haar noemt: "Invorderingswet 1990, art. 9 lid 5" of "Leidraad Invordering 2008,
    bepaling 9.3". De regeling uit het label van de bron, het artikel en lid uit haar plek in de bronboom (de iri); een
    divisie van een beleidsregel heeft geen artikel-iri en heet bij het laatste nummer van haar label."""
    from urllib.parse import unquote

    regeling, scheiding, rest = (label or "").partition(" – ")
    if not scheiding:                       # een label zonder regeling ("art. 1"): de plek zelf
        regeling, rest = "", regeling
    if m := _ART_IRI.search(bron_iri or ""):
        plek = f"art. {unquote(m.group('art'))}" + (f" lid {unquote(m.group('lid'))}" if m.group("lid") else "")
    elif rest and regeling:
        plek = f"bepaling {rest.rsplit(', ', 1)[-1].strip()}"
    else:
        return (regeling or rest).strip()
    return f"{regeling.strip()}, {plek}" if regeling.strip() else plek


def inventaris(d: Dossier) -> list[Drager]:
    """De dragers van een regel in het werkgebied, per soort (bijlage A §4.1):

    - elke Afleidingsregel;
    - een Rechtsbetrekking met voorwaarden, die niet zelf de uitvoer van een Afleidingsregel is (een beslisregel over een
      recht, plicht of bevoegdheid);
    - een Tijdsaanduiding die een tijdstip afleidt (een Operator met operanden in haar tekst) en met geen
      Afleidingsregel verbonden is en in geen Afleidingsregel ligt (anders rust de regel op die Afleidingsregel).

    Twee vormen zonder uitvoerrelatie (Termijnen, fase 4c):

    - een Afleidingsregel waarvan de uitvoer een recht of bevoegdheid is, en die de Rechtsbetrekking zelf omvat ("De
      verrekening is ook mogelijk ingeval …"): de beslisregel rust dan op die Rechtsbetrekking (de skill, *Waarop een
      regel rust*), niet op de Afleidingsregel eromheen;
    - een Afleidingsregel zonder eigen uitvoer die een andere geannoteerde bepaling van toepassing verklaart ("vindt het
      eerste lid toepassing", relatie `toepassing`): die rust mee onder de regel van die bepaling (`toepassing_van`).
    """
    el, rel, sk = d.elementen(), d.relaties(), d.skeletten()
    uit = _dragers(d, el, rel, sk)
    gezien = {x.element_id for x in uit}
    for x in list(uit):
        if x.soort == "afleidingsregel" and not x.uitvoer_element and x.begrip_id:
            rb = next((e for i, e in el.items() if e.get("klasse") == "Rechtsbetrekking" and _binnen(e, el[x.element_id])
                       and (d.begrip_van(i) or {}).get("id") == x.begrip_id), None)
            if rb is not None:
                uit.remove(x)
                if rb["id"] not in gezien:
                    uit.append(Drager("rechtsbetrekking", rb["id"], rb.get("tekst", ""), rb["bron_iri"], rb["label"],
                                      rb["id"], rb.get("tekst", ""), x.begrip_id, x.begrip, x.regelbegrip_id))
                    gezien.add(rb["id"])
                else:
                    # De Rechtsbetrekking is al drager (zij heeft eigen voorwaarden): het regelbegrip van de
                    # Afleidingsregel eromheen gaat niet verloren.
                    al = next(y for y in uit if y.element_id == rb["id"])
                    al.regelbegrip_id = al.regelbegrip_id or x.regelbegrip_id
    for x in uit:
        if x.soort == "afleidingsregel" and not x.begrip_id and not x.uitvoer_element:
            _via_toepassing(x, uit, el, rel)
    return _op_keten(d, uit)


def _via_toepassing(x: Drager, dragers: list[Drager], el: dict[str, dict[str, Any]], rel: list[dict[str, Any]]) -> None:
    """Verklaart de drager een andere bepaling van toepassing, en leidt de regel daar precies één uitvoer af, dan hoort
    hij bij die uitvoer: als grondslag van haar geval, niet als eigen regel."""
    doelen = {_ep(r, "naar").get("id") for r in rel if r.get("type") == "toepassing" and _is(_ep(r, "van"), x.element_id)
              and _ep(r, "naar").get("soort") == "bron"}
    if not doelen:
        return
    daar = [y for y in dragers if y is not x and y.begrip_id and (el.get(y.element_id) or {}).get("eigenaar_iri") in doelen]
    if len({y.begrip_id for y in daar}) == 1:
        y = daar[0]
        x.begrip_id, x.begrip, x.toepassing_van = y.begrip_id, y.begrip, y.element_id


def _dragers(d: Dossier, el: dict[str, dict[str, Any]], rel: list[dict[str, Any]],
             sk: dict[str, dict[str, Any]]) -> list[Drager]:
    """De dragers per markering, volgens de drie soorten (zie `inventaris`)."""
    ar = {i for i, e in el.items() if e.get("klasse") == "Afleidingsregel"}
    uitvoer_van_ar = {_ep(r, "naar").get("id") for r in rel if r.get("type") == "uitvoer" and _ep(r, "van").get("id") in ar}
    met_ar = {k.get("id") for r in rel for k in (_ep(r, "van"), _ep(r, "naar"))
              if _ep(r, "van").get("id") in ar or _ep(r, "naar").get("id") in ar}
    # Een Tijdsaanduiding is alleen een drager als ze een tijdstip afleidt (bijlage A §2.2): in haar tekst staat een
    # Operator met operanden. Een termijn die alleen iets kwalificeert ("zes weken", relatie `tijd`) is invoer van een
    # regel; ligt ze in een Afleidingsregel, dan rust de regel op die Afleidingsregel (de skill, *Waarop een regel rust*).
    afgeleid = {i for i, e in el.items() if e.get("klasse") == "Tijdsaanduiding" and _operatoren_binnen(el, rel, e)
                and not any(_binnen(e, el[a]) for a in ar)}
    uit: list[Drager] = []
    for i, e in el.items():
        soort = _KLASSE.get(e.get("klasse", ""))
        if soort is None:
            continue
        if soort == "afleidingsregel":
            uitvoer = [u for u in (sk.get(i) or {}).get("uitvoer") or [] if u.get("soort") == "element"]
            if not uitvoer:
                uitvoer = [{"id": _ep(r, "naar").get("id"), "tekst": _ep(r, "naar").get("tekst", "")}
                           for r in rel if r.get("type") == "uitvoer" and _is(_ep(r, "van"), i)]
            u = uitvoer[0] if uitvoer else {"id": "", "tekst": ""}
        elif soort == "rechtsbetrekking":
            if i in uitvoer_van_ar or not any(r.get("type") == "voorwaarde" and _is(_ep(r, "van"), i) for r in rel):
                continue
            u = {"id": i, "tekst": e.get("tekst", "")}
        else:
            if i in met_ar or i not in afgeleid:
                continue
            u = {"id": i, "tekst": e.get("tekst", "")}
        # Het begrip van de uitvoer: wat de formulering aanduidt, anders het begrip dat zo heet ("het jaar" → *jaar*).
        b = d.begrip_van_element(u["id"], u.get("tekst", "")) if u["id"] else None
        # Duidt de drager zelf een regelbegrip aan ("bepalen van het aantal termijnen"), dan is dat het regelbegrip, en
        # zonder uitvoerformulering met begrip volgt de uitvoer eruit (Termijnen, fase 4c: 12 van de 16 Afleidingsregels).
        eigen = d.begrip_van(i)
        rb = eigen if eigen and regelbegrip_kern(eigen.get("naam", "")) else None
        if rb and not b:
            b = d.uitvoer_van_regelbegrip(rb["naam"])
        uit.append(Drager(soort, i, e.get("tekst", ""), e["bron_iri"], e["label"], u["id"] or "", u.get("tekst", ""),
                          (b or {}).get("id", ""), (b or {}).get("naam", ""), (rb or {}).get("id", ""),
                          regelbegrip=(rb or {}).get("naam", "")))
    return uit


def _operatoren_binnen(el: dict[str, dict[str, Any]], rel: list[dict[str, Any]],
                       om: dict[str, Any]) -> list[dict[str, Any]]:
    """De Operatoren in de tekst van een markering met hun operanden op volgorde, in de vorm van het skelet
    (`{operator, operanden}`); alleen een Operator met ten minste één operand."""
    uit = []
    for i, e in sorted(el.items(), key=lambda ie: _start(ie[1])):
        if e.get("klasse") != OPERATOR or i == om.get("id") or not _binnen(e, om):
            continue
        operanden = sorted((r for r in rel if r.get("type") == "operand" and _is(_ep(r, "naar"), i)),
                           key=lambda r: (r.get("volgorde") is None, r.get("volgorde") or 0, r["id"]))
        if operanden:
            uit.append({"operator": {"soort": "element", "id": i, "tekst": e.get("tekst", "")},
                        "operanden": [_ep(r, "van") for r in operanden]})
    return uit


def _op_keten(d: Dossier, dragers: list[Drager]) -> list[Drager]:
    """Van onder naar boven (bijlage A §5.2): eerst wat de keten van de api als volgorde geeft, dan de rest in de volgorde
    van de tekst. Een regel komt zo pas aan de beurt als zijn invoer er is."""
    volgorde = {}
    namen = {r["id"]: (r.get("inhoud") or {}).get("uitvoer_begrip_id") for r in d.regels}
    for n, rid in enumerate(d.keten.get("volgorde") or []):
        if namen.get(rid):
            volgorde.setdefault(namen[rid], n)
    return sorted(dragers, key=lambda x: volgorde.get(x.begrip_id, len(volgorde)))


def per_uitvoer(dragers: list[Drager]) -> dict[str, list[Drager]]:
    """Eén regel per uitvoer (*Eén regel per uitvoer*): dragers met dezelfde uitvoer worden gevallen van één regel."""
    uit: dict[str, list[Drager]] = {}
    for x in dragers:
        uit.setdefault(x.sleutel, []).append(x)
    return uit


def regel_bij(d: Dossier, dragers: list[Drager]) -> dict[str, Any] | None:
    """De geldende regel die er al is voor deze uitvoer, of die op een van deze dragers rust."""
    begrip = dragers[0].begrip_id
    ids = {x.element_id for x in dragers}
    for r in d.geldende_regels():
        if begrip and (r.get("inhoud") or {}).get("uitvoer_begrip_id") == begrip:
            return r
        if any(dr.get("element_id") in ids and dr.get("rol") == "grondslag" for dr in r.get("dragers") or []):
            return r
        # Contract v2 (ADR-021 §6): de grondslag is de lijst passages.
        if any(p.get("element_id") in ids for p in r.get("passages") or []):
            return r
    return None


# --- opstellen ------------------------------------------------------------------------------------------------------

@dataclass
class Concept:
    """Een conceptregel: wat de agent als voorstel bij de api legt, of in het gesprek noemt als dat nog niet kan."""
    sleutel: str
    uitvoer: str
    soort: str
    waarom: str
    invoer: list[dict[str, Any]]                # {begrip_id, naam, rol, element_id}, op volgorde
    gevallen: list[dict[str, Any]]              # in de vorm van `regel_contracts.Geval`
    dragers: list[dict[str, Any]]               # in de vorm van `regel_contracts.DragerInvoer`
    grondslag: list[str]
    uitvoer_begrip_id: str = ""
    regelbegrip_id: str = ""
    lidwoord: str = ""                          # "de", "het" of "" (`regel_contracts.RegelInhoud.lidwoord`)
    ontbreekt: list[str] = field(default_factory=list)
    signalen: list[str] = field(default_factory=list)

    @property
    def aanmaak(self) -> dict[str, Any] | None:
        """De `RegelAanmaak` met herkomst `lex`, of None als er een begrip ontbreekt (dan kan de api hem niet aannemen)."""
        if self.ontbreekt:
            return None
        return {"herkomst": "lex", "dragers": self.dragers, "inhoud": {
            "soort": self.soort, "regelbegrip_id": self.regelbegrip_id, "uitvoer_begrip_id": self.uitvoer_begrip_id,
            "lidwoord": self.lidwoord,
            "invoer": [{"begrip_id": i["begrip_id"], "rol": i["rol"]} for i in self.invoer if i["begrip_id"]],
            "gevallen": self.gevallen,
            "toelichting": f"Voorstel van Lex uit het regelskelet, zonder model. Soort: {self.soort} ({self.waarom})."}}

    def als_json(self) -> dict[str, Any]:
        return {"sleutel": self.sleutel, "uitvoer": self.uitvoer, "soort": self.soort, "waarom": self.waarom,
                "invoer": [i["naam"] for i in self.invoer], "gevallen": len(self.gevallen),
                "grondslag": self.grondslag, "ontbreekt": self.ontbreekt, "signalen": self.signalen}


#: Het lidwoord vooraan een formulering, zoals de api het in het taalpatroon zet ("de" of "het"; "een" telt niet).
_BEPAALD = re.compile(r"^(de|het)\s")


def lidwoord(d: Dossier, dragers: list[Drager]) -> str:
    """Het lidwoord van de uitvoer, uit de tekst: de formulering van de uitvoer, anders een formulering die het
    uitvoerbegrip aanduidt, anders het regelbegrip ("bepalen van het aantal termijnen"). Weet de tekst het niet, dan
    leeg: de api laat het lidwoord dan weg in plaats van "de" te raden (`regeltekst`: "De termijnbedrag …")."""
    el = d.elementen()
    teksten = [x.uitvoer_tekst for x in dragers if x.uitvoer_element and x.uitvoer_element != x.element_id]
    begrip = dragers[0].begrip_id
    if begrip:
        teksten += [el[i].get("tekst", "") for i, p in d.primair.items() if p.get("begrip_id") == begrip and i in el]
    # Het regelbegrip noemt het lidwoord na "bepalen van": "bepalen van het aantal termijnen" → "het aantal termijnen".
    teksten += [re.sub(r"^bepalen\s+van\s+", "", normaal(b.get("naam", ""))) for b in d.begrippen
                if b.get("id") in {x.regelbegrip_id for x in dragers}]
    for t in teksten:
        if m := _BEPAALD.match(normaal(t)):
            return m.group(1)
    return ""


#: De soort van een regel uit het waardebereik van zijn uitvoer (ADR-021 bijlage A, besluit gebruiker 18 dec 2026).
#: `ja_nee` is de oude naam van `waar_onwaar`; de api zet hem bij de start om, tot dan lezen we beide.
SOORT_VAN_BEREIK = {"waar_onwaar": "beslisregel", "ja_nee": "beslisregel", "opsomming": "beslisregel",
                    **{s: "rekenregel" for s in ("getal", "bedrag", "aantal", "percentage", "datum", "tijdstip", "duur")}}
WAAR_ONWAAR = frozenset({"waar_onwaar", "ja_nee"})


def regelsoort(d: Dossier, x: Drager) -> tuple[str, str]:
    """De waarschijnlijkste soort, met waarom (bijlage A §2.2: is de soort onzeker, dan zegt de taak waarom). Heeft de
    uitvoer een waardebereik, dan beslist dat (bijlage A); anders de dragers en het skelet."""
    wb = d.waardebereik(x.begrip_id) if x.begrip_id else None
    if wb and (soort := SOORT_VAN_BEREIK.get(wb["soort"])):
        return soort, f"het waardebereik van de uitvoer is {wb['soort'].replace('_', '/')}"
    if x.soort == "rechtsbetrekking":
        return "beslisregel", "de regel rust op een recht, plicht of bevoegdheid met voorwaarden"
    if x.soort == "tijdsaanduiding":
        return "rekenregel", "de regel leidt een tijdstip af"
    skelet = d.skeletten().get(x.element_id) or {}
    klasse = (d.elementen().get(x.uitvoer_element) or {}).get("klasse", "")
    if skelet.get("operatoren"):
        return "rekenregel", "de bepaling rekent: er staat een bewerking in, zoals plus, min of na"
    if klasse in ("Rechtssubject", "Rechtsobject"):
        return "specialisatie", f"de uitvoer is een {klasse.lower()}"
    if klasse == "Rechtsbetrekking":
        return "beslisregel", "de uitvoer is een rechtsbetrekking"
    el = d.elementen()
    if x.begrip_id and any(p.get("begrip_id") == x.begrip_id and (el.get(i) or {}).get("klasse") == "Rechtsbetrekking"
                           for i, p in d.primair.items()):
        return "beslisregel", "de uitvoer is een recht, plicht of bevoegdheid"
    if waarden := d.keuzewaarden(x.begrip_id):
        return "beslisregel", "de uitvoer is een keuze, geen getal of datum: " + " of ".join(
            f"“{w.get('tekst', '')}”" for w in waarden)
    if skelet.get("voorwaarden") and not skelet.get("invoer"):
        return "beslisregel", "de bepaling noemt voorwaarden en geen waarde om mee te rekenen"
    if klasse in WAARDEN:
        return "rekenregel", f"de uitvoer is een {klasse.lower()}"
    return "rekenregel", ("de markeringen noemen geen bewerking, voorwaarde of soort uitvoer; ik ging uit van een "
                          "rekenregel, toets dat")


#: Een waardebereik in woorden, voor de grondslag op het kaartje.
WAARDE_IN_WOORDEN = {"waar_onwaar": "ja of nee", "ja_nee": "ja of nee", "opsomming": "een keuze uit vaste waarden",
                     "datum": "een datum", "tijdstip": "een tijdstip", "duur": "een duur", "bedrag": "een bedrag",
                     "aantal": "een aantal", "percentage": "een percentage", "getal": "een getal", "tekst": "een tekst"}


def _plek(x: Drager) -> str:
    """De bepaling zonder regeling ("art. 9 lid 5"): zo begint de grondslag."""
    label = bron_label(x.label, x.bron_iri)
    return label.split(", ", 1)[1] if ", " in label else (label or "deze bepaling")


def grondslag(d: Dossier, x: Drager, soort: str) -> str:
    """Waarom dit een regel is, in gewone taal en uit code ("art. 9 lid 5 rekent met “na”: een berekening van een
    datum"). Het kaartje toont dit in plaats van `waarom`, dat de redenering van de code noemt en voor de audit blijft
    (beoordeling 18 dec 2026: "het skelet heeft operatoren" zegt de jurist niets)."""
    plek = _plek(x)
    wb = d.waardebereik(x.begrip_id) if x.begrip_id else None
    if wb and wb.get("soort") in WAARDE_IN_WOORDEN:
        return f"{plek} bepaalt {x.begrip}, {WAARDE_IN_WOORDEN[wb['soort']]}: een {soort}."
    if x.soort == "rechtsbetrekking":
        return f"{plek} verbindt een recht, plicht of bevoegdheid aan voorwaarden: een beslisregel."
    el = d.elementen()
    operatoren = _operatoren(d, el, d.relaties(), x)
    woorden = list(dict.fromkeys(" ".join(((op.get("operator") or {}).get("tekst") or "").split())
                                 for op in operatoren))
    woorden = [w for w in woorden if w]
    if woorden:
        genoemd = " en ".join(f"“{w}”" for w in woorden[:3])
        datum = x.soort == "tijdsaanduiding" or any(jas_operatoren.herken(w) == "termijn_na" for w in woorden)
        return f"{plek} rekent met {genoemd}: een berekening" + (" van een datum." if datum else ".")
    klasse = (el.get(x.uitvoer_element) or {}).get("klasse", "")
    if soort == "specialisatie":
        return f"{plek} zegt wanneer iets onder de uitvoer valt: een specialisatie."
    if waarden := d.keuzewaarden(x.begrip_id) if soort == "beslisregel" else []:
        return f"{plek} noemt de mogelijke uitkomsten: " + " of ".join(f"“{w.get('tekst', '')}”" for w in waarden) + "."
    if soort == "beslisregel":
        return f"{plek} noemt voorwaarden waaronder iets geldt: een beslisregel."
    if klasse in WAARDEN:
        return f"{plek} leidt een waarde af: een rekenregel."
    return (f"{plek} is gemarkeerd als afleidingsregel, maar de tekst noemt geen bewerking of voorwaarde: toets of het "
            f"een rekenregel is.")


def _voorwaarden_van(rel: list[dict[str, Any]], drager: str, el: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    uit = [r for r in rel if r.get("type") == "voorwaarde" and _is(_ep(r, "van"), drager)]
    return sorted(uit, key=lambda r: (r.get("volgorde") is None, r.get("volgorde") or 0, r["id"]))


def _invoer_van(rel: list[dict[str, Any]], drager: str) -> list[dict[str, Any]]:
    uit = [r for r in rel if r.get("type") == "invoer" and _is(_ep(r, "naar"), drager)]
    return sorted(uit, key=lambda r: (r.get("volgorde") is None, r.get("volgorde") or 0, r["id"]))


#: Wat een kaartje zonder uitvoerbegrip als eerste zegt: dan kan de api de regel niet maken (`kan_maken` is waar zodra
#: er een uitvoerbegrip is), en de jurist moet weten wat eerst (beoordeling 18 dec 2026: 8 van 8 kaartjes konden niet).
EERST_UITVOER = ("Eerst een begrip voor de uitvoer, wat “{citaat}” afleidt: maak het op Begrippen (of laat Lex het "
                 "voorstellen); daarna kan *Regel maken*.")


def concept(d: Dossier, dragers: list[Drager]) -> Concept:
    """Eén conceptregel voor één uitvoer (bijlage A §2.2, `opstellen`), met een geval per drager.

    Uit het skelet komen de soort, de invoer op volgorde, de voorwaarden van elk geval en de grondslag. De relaties worden
    over bepalingen heen gevolgd: een eindpunt in een andere geannoteerde bepaling telt mee met zijn begrip; een eindpunt
    buiten de geannoteerde bronnen wordt een signaal, geen invoer (§4.4). Ontbreekt een begrip, dan noemt `ontbreekt`
    het: de regels-agent maakt geen begrip, de begrippen-agent stelt het voor."""
    el, rel = d.elementen(), d.relaties()
    eerste = dragers[0]
    soort, waarom = regelsoort(d, eerste)
    c = Concept(sleutel=eerste.sleutel, uitvoer=eerste.uitvoer_naam, soort=soort, waarom=waarom, invoer=[],
                gevallen=[], dragers=[], grondslag=[x.element_id for x in dragers], uitvoer_begrip_id=eerste.begrip_id)
    if not eerste.begrip_id:
        c.ontbreekt.append(EERST_UITVOER.format(citaat=citaat(eerste.uitvoer_formulering)))
    c.lidwoord = lidwoord(d, dragers)
    regelbegrip = next((b for b in d.begrippen if regelbegrip_kern(b.get("naam", "")) == normaal(eerste.begrip)
                        and b.get("status") != "vervangen"), None) if eerste.begrip else None
    eigen = next((x.regelbegrip_id for x in dragers if x.regelbegrip_id), "")
    if eigen or regelbegrip:
        c.regelbegrip_id = eigen or regelbegrip["id"]
    elif eerste.begrip:
        c.ontbreekt.append(f"het regelbegrip “bepalen {eerste.begrip}”")
    elementen = {y.element_id for y in dragers}
    eigen_dragers = [x for x in dragers if x.toepassing_van not in elementen]
    waarden = d.keuzewaarden(eerste.begrip_id) if soort == "beslisregel" else []
    meer = len(eigen_dragers) > 1 or bool(waarden)
    labels: dict[str, str] = {}
    gebruikt: set[str] = set()
    gezien_invoer: set[str] = set()
    for n, x in enumerate(eigen_dragers, start=1):
        waarde = next((w for w in waarden if w["id"] not in gebruikt and _binnen(w, el.get(x.element_id) or {})), None)
        label = ((waarde or {}).get("tekst") or x.label or str(n))[:80] if meer else ""
        if meer and label in {g["label"] for g in c.gevallen}:
            label = f"{label} ({n})"[-80:]
        labels[x.element_id] = label
        if waarde is not None:
            gebruikt.add(waarde["id"])
        c.gevallen.append(_geval(c, d, el, rel, x, soort, label, waarde, gezien_invoer))
    _andere_waarden(c, [w for w in waarden if w["id"] not in gebruikt])
    _toepassingen(c, el, rel, [x for x in dragers if x.toepassing_van in elementen], labels)
    c.dragers = list({(dr["element_id"], dr["rol"], dr["geval"]): dr for dr in c.dragers}.values())
    return c


def _geval(c: Concept, d: Dossier, el: dict[str, dict[str, Any]], rel: list[dict[str, Any]], x: Drager, soort: str,
           label: str, waarde: dict[str, Any] | None, gezien_invoer: set[str]) -> dict[str, Any]:
    """Het geval van één drager: zijn voorwaarden, zijn invoer (in het concept) en zijn uitkomst."""
    c.dragers.append({"element_id": x.element_id, "rol": "grondslag", "geval": label})
    if x.uitvoer_element and x.uitvoer_element != x.element_id:
        if x.uitvoer_element in el:
            c.dragers.append({"element_id": x.uitvoer_element, "rol": "uitvoer", "geval": label})
        else:
            # Een drager buiten het werkgebied neemt de api niet aan (422): alleen die uitvoer valt weg.
            c.signalen.append(f"De uitvoer “{x.uitvoer_tekst}” staat in een bepaling die niet is geannoteerd in dit "
                              f"werkgebied; ik nam haar niet op als drager.")
    operatoren = _operatoren(d, el, rel, x)
    invoer = _invoer_van(rel, x.element_id)
    if x.soort == "tijdsaanduiding":
        # Een Tijdsaanduiding heeft geen invoerrelatie (de catalogus): haar invoer zijn de operanden van haar operatoren.
        invoer += [{"van": o} for op in operatoren for o in op["operanden"]
                   if (el.get(o.get("id", "")) or {}).get("klasse") != OPERATOR]
    bladen: list[dict[str, Any]] = []
    for r in _voorwaarden_van(rel, x.element_id, el):
        ep = _ep(r, "naar")
        if ep.get("id") not in el:
            c.signalen.append(f"De voorwaarde “{ep.get('tekst', '')}” staat in een bepaling die niet is "
                              f"geannoteerd in dit werkgebied.")
            continue
        bladen.append({"tekst": (ep.get("tekst") or "")[:1000] or "voorwaarde", "element_ids": [ep["id"]]})
        c.dragers.append({"element_id": ep["id"], "rol": "voorwaarde", "geval": label})
        if x.soort == "rechtsbetrekking":
            _voorwaarde_als_invoer(c, d, el, ep, label, gezien_invoer)
    for r in invoer:
        _voeg_invoer_toe(c, d, el, x, _ep(r, "van"), label, gezien_invoer)
    # Wat de formulering van een Afleidingsregel of Tijdsaanduiding bij naam noemt, is ook invoer: die tekst is de
    # afleiding zelf ("vervalt aan het eind van de eerste maand van het jaar"). De tekst van een Rechtsbetrekking noemt de
    # partijen en het voorwerp ("de ontvanger verleent uitstel"): die zijn geen invoer van de beslisregel.
    genoemd = d.begrippen_in(x.tekst) if x.soort != "rechtsbetrekking" else []
    for b in genoemd:
        _voeg_begrip_toe(c, b, "invoer", "", label, gezien_invoer, met_drager=False)
    if not invoer and not bladen and not genoemd:
        _invoer_uit_bronnode(c, d, el, x, label, gezien_invoer)
    if waarde is not None:
        if waarde["id"] != x.uitvoer_element:
            c.dragers.append({"element_id": waarde["id"], "rol": "uitvoer", "geval": label})
        uitkomst = [{"soort": "tekst", "tekst": waarde.get("tekst", "")[:MAX_TEKSTDEEL] or "van toepassing"}]
    else:
        uitkomst = _uitkomst(d, x, soort, operatoren)
    geval: dict[str, Any] = {"label": label, "uitkomst": uitkomst}
    if bladen:
        geval["voorwaarden"] = {"verband": "alle", "delen": bladen}
    return geval


def _operatoren(d: Dossier, el: dict[str, dict[str, Any]], rel: list[dict[str, Any]], x: Drager) -> list[dict[str, Any]]:
    """De operatoren van een drager met hun operanden: bij een Afleidingsregel uit het skelet van de api, bij een
    Tijdsaanduiding de Operatoren in haar tekst."""
    if x.soort == "tijdsaanduiding":
        return _operatoren_binnen(el, rel, el.get(x.element_id) or {})
    return list((d.skeletten().get(x.element_id) or {}).get("operatoren") or [])


def _voorwaarde_als_invoer(c: Concept, d: Dossier, el: dict[str, dict[str, Any]], ep: dict[str, Any], label: str,
                           gezien: set[str]) -> None:
    """De invoer die een voorwaarde van een beslisregel toetst: haar eigen begrip, anders de begrippen die haar tekst
    noemt. Zonder eigen begrip is dat een signaal, geen ontbrekend onderdeel: de regel kan er wel op worden voorgesteld,
    en de jurist geeft de voorwaarde in de gevallen haar termen (ADR-021)."""
    tekst = el[ep["id"]].get("tekst") or ep.get("tekst", "")
    b = d.begrip_van_element(ep["id"], tekst)
    if b:
        _voeg_begrip_toe(c, b, "invoer", ep["id"], label, gezien, met_drager=False)
        return
    # Wat de catalogus als invoer van de voorwaarde vastlegt (relatie `invoer` naar een Voorwaarde), anders de namen in
    # haar tekst.
    via = [b for r in _invoer_van(d.relaties(), ep["id"]) if (b := d.begrip_van_element(
        _ep(r, "van").get("id", ""), (el.get(_ep(r, "van").get("id", "")) or {}).get("tekst", "")))]
    for g in via or d.begrippen_in(tekst):
        _voeg_begrip_toe(c, g, "invoer", ep["id"], label, gezien, met_drager=False)
    c.signalen.append(f"De voorwaarde “{tekst[:80]}” draagt geen eigen invoerbegrip; de begrippen-agent kan het "
                      f"voorstellen.")


def _andere_waarden(c: Concept, waarden: list[dict[str, Any]]) -> None:
    """Een keuze heeft een geval per waarde: een waarde zonder drager is het andere geval (zonder eigen voorwaarden)."""
    for w in waarden:
        label = (w.get("tekst") or "anders")[:80]
        if label in {g["label"] for g in c.gevallen}:
            label = f"{label} ({len(c.gevallen) + 1})"[-80:]
        c.dragers.append({"element_id": w["id"], "rol": "uitvoer", "geval": label})
        c.gevallen.append({"label": label, "uitkomst": [{"soort": "tekst", "tekst": w.get("tekst", "")[:MAX_TEKSTDEEL]}]})
        c.signalen.append(f"Het geval “{label}” heeft geen eigen voorwaarden: het geldt als de andere niet gelden. "
                          f"Toets of dat klopt.")


def _toepassingen(c: Concept, el: dict[str, dict[str, Any]], rel: list[dict[str, Any]], dragers: list[Drager],
                  labels: dict[str, str]) -> None:
    """Een drager die de regel van een andere bepaling van toepassing verklaart, is grondslag van haar geval; in welk
    geval dat geldt, legt de jurist vast (een signaal, geen voorwaarde uit code)."""
    for x in dragers:
        label = labels.get(x.toepassing_van, "")
        c.dragers.append({"element_id": x.element_id, "rol": "grondslag", "geval": label})
        voorwaarden = [v for v in (_ep(r, "naar").get("tekst", "") for r in _voorwaarden_van(rel, x.element_id, el)) if v]
        c.signalen.append(f"“{x.tekst}” verklaart de regel van {label or 'dit geval'} ook van toepassing"
                          + (f", als: {'; '.join(voorwaarden)}" if voorwaarden else "") + ". Leg vast in welk geval dat geldt.")


def _voeg_invoer_toe(c: Concept, d: Dossier, el: dict[str, Any], x: Drager, ep: dict[str, Any], label: str,
                     gezien: set[str]) -> None:
    """Eén invoer van een drager in het concept, als begrip: wat de formulering primair aanduidt, anders het begrip dat
    zo heet ("het jaar" → *jaar*). Een element buiten de geannoteerde bronnen is een signaal; een formulering zonder
    begrip staat in `ontbreekt` (de begrippen-agent stelt het voor), ook als haar tekst begrippen noemt die wel als
    invoer meetellen. De letterlijke tekst is nooit de invoer."""
    if ep.get("soort", "element") != "element":
        return
    if ep.get("id") not in el:
        c.signalen.append(f"De invoer “{ep.get('tekst', '')}” staat in een bepaling die niet is geannoteerd "
                          f"in dit werkgebied.")
        return
    tekst = el[ep["id"]].get("tekst") or ep.get("tekst", "")
    b = d.begrip_van_element(ep["id"], tekst)
    rol = "parameter" if el[ep["id"]].get("klasse") == PARAMETER else "invoer"
    if b:
        _voeg_begrip_toe(c, b, rol, ep["id"], label, gezien, met_drager=True)
        return
    # Een vaste duur of een getal ("een maand", "zes weken") is een waarde in de uitkomst, geen ontbrekend begrip (de skill,
    # *Tijdsaanduiding*: de duur als waarde of als parameterbegrip).
    if is_waarde(tekst):
        return
    # Zonder eigen begrip ontbreekt er iets, ook als de tekst begrippen noemt: die tellen als invoer, maar de formulering
    # zelf heeft nog geen begrip ("een betalingstermijn van een maand").
    melding = f"een begrip voor de invoer “{ep.get('tekst', '') or tekst}”"
    if melding not in c.ontbreekt:
        c.ontbreekt.append(melding)
    for g in d.begrippen_in(tekst):
        _voeg_begrip_toe(c, g, rol, ep["id"], label, gezien, met_drager=True)


def _voeg_begrip_toe(c: Concept, b: dict[str, Any], rol: str, element_id: str, label: str, gezien: set[str], *,
                     met_drager: bool) -> None:
    """Een begrip staat één keer in de invoer, en nooit de uitvoer zelf."""
    if b["id"] in gezien or b["id"] == c.uitvoer_begrip_id:
        return
    gezien.add(b["id"])
    c.invoer.append({"begrip_id": b["id"], "naam": b.get("naam", ""), "rol": rol, "element_id": element_id})
    if met_drager and element_id:
        c.dragers.append({"element_id": element_id, "rol": "invoer", "geval": label})


def _invoer_uit_bronnode(c: Concept, d: Dossier, el: dict[str, dict[str, Any]], x: Drager, label: str,
                         gezien: set[str]) -> None:
    """Geen relatie, voorwaarde of naam in de tekst: dan de waarden die dezelfde bronnode aanduidt (een variabele, een
    parameter of een tijdsaanduiding met een begrip) en die nog aan geen andere regel hangen, in de volgorde van de
    tekst. Dat is zwakker bewijs, en het concept zegt het."""
    eigen = el.get(x.element_id) or {}
    dragend = {i for i, e in el.items() if e.get("klasse") in ("Afleidingsregel", "Rechtsbetrekking")}
    bezet = {k.get("id") for r in d.relaties() for k in (_ep(r, "van"), _ep(r, "naar"))
             if {_ep(r, "van").get("id"), _ep(r, "naar").get("id")} & dragend}
    kandidaten = sorted((e for e in el.values() if e.get("eigenaar_iri") == eigen.get("eigenaar_iri")
                         and e.get("klasse") in WAARDEN and e["id"] not in bezet and d.begrip_van(e["id"])), key=_start)
    voor = len(c.invoer)
    for e in kandidaten:
        rol = "parameter" if e.get("klasse") == PARAMETER else "invoer"
        _voeg_begrip_toe(c, d.begrip_van(e["id"]) or {}, rol, e["id"], label, gezien, met_drager=True)
    if len(c.invoer) > voor:
        namen = ", ".join(i["naam"] for i in c.invoer[voor:])
        c.signalen.append(f"Bij “{x.tekst[:80]}” legt geen relatie de invoer vast; ik nam de begrippen uit dezelfde "
                          f"bepaling ({namen}). Toets of de regel ze gebruikt.")


def _uitkomst(d: Dossier, x: Drager, soort: str, operatoren: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """De uitkomst van een geval: bij een rekenregel de operanden en operatoren (`_operatoren`: een begrip waar het er
    is, anders de tekst), anders het taalpatroon van de soort."""
    if soort == "beslisregel":
        return [{"soort": "tekst", "tekst": "van toepassing"}]
    if soort == "specialisatie":
        return [{"soort": "tekst", "tekst": "ja"}]
    termen: list[dict[str, Any]] = []
    for op in operatoren:
        delen = op.get("operanden") or []
        for n, operand in enumerate(delen):
            if n:
                termen.append(_term(d, op.get("operator") or {}, operator=True))
            termen.append(_term(d, operand))
        if len(delen) < 2:
            termen.append(_term(d, op.get("operator") or {}, operator=True))
    if not termen:
        termen = [{"soort": "tekst", "tekst": (x.tekst or x.uitvoer_naam)[:MAX_TEKSTDEEL] or "te bepalen"}]
    return termen


def _term(d: Dossier, deel: dict[str, Any], *, operator: bool = False) -> dict[str, Any]:
    """Een operand of operator als term: het begrip dat de formulering aanduidt of dat zo heet, anders de tekst. Een duur
    na een tijdstip is het woord *na*, ook als de operator een begrip heeft ("termijn na"; de skill, *Tijdsaanduiding*)."""
    b = d.begrip_van_element(deel.get("id", ""), deel.get("tekst") or "") \
        if deel.get("soort", "element") == "element" else None
    if operator and (b and d.operator_code(b["id"]) == "termijn_na"):
        return {"soort": "woord", "woord": "na"}
    if b:
        return {"soort": "operator" if operator else "begrip", "begrip_id": b["id"]}
    return {"soort": "tekst", "tekst": (deel.get("tekst") or "…")[:MAX_TEKSTDEEL]}


# --- voorstellen (ADR-021 §7) --------------------------------------------------------------------------------------
# Lex schrijft geen regel meer: hij legt per uitvoer zonder regel een voorstelkaartje neer met het concept hierboven,
# omgezet naar contract v2 (bijlage A): een geval is een uitkomst en voorwaarden van termen (begrip, woord, waarde). Een
# term mag alleen een bestaand begrip noemen; wat geen begrip, woord of waarde is, valt weg en staat in `ontbreekt`.

#: De operatoren van de evaluator (`jas_operatoren.OPERATOREN`) als woord van contract v2 (`WoordCode`). Een operator
#: zonder eigen begrip wordt zo vaste taal in de regel; met een begrip blijft hij een begrip (boek 3b).
WOORD_VAN_OPERATOR = {"som": "plus", "verschil": "min", "meer_dan": "groter_dan", "ten_minste": "ten_minste",
                      "minder_dan": "kleiner_dan", "ten_hoogste": "ten_hoogste", "termijn_na": "na"}
#: De tijdelijke tekst van het concept bij een beslisregel of specialisatie: geen uitkomst, maar de zin van de soort.
_PLAATSHOUDER = frozenset({"van toepassing", "ja", "te bepalen", "…", "voorwaarde"})
_WAARDE = re.compile(r"^(?:onbekend|nihil|nul|\d{4}-\d{2}-\d{2}|[-+]?\d+(?:[.,]\d+)?\s*(?:%|procent|euro|dagen|dag|"
                     r"weken|week|maanden|maand|jaren|jaar)?|(?:een|twee|drie|vier|vijf|zes|zeven|acht|negen|tien|elf|"
                     r"twaalf|dertien|veertien|vijftien|twintig|dertig)\s+(?:dagen|dag|werkdagen|werkdag|weken|week|"
                     r"maanden|maand|jaren|jaar|kalendermaanden|kalendermaand))$")


#: De woorden van contract v2 die de evaluator (nog) niet rekent, met hun vormen in de wet. Komt het register van de
#: woorden (`operatoren.json`, sectie `woorden`) in graph-qa, dan vervangt het deze lijst.
EXTRA_WOORDEN = {"maal": ("maal", "vermenigvuldigd met", "te vermenigvuldigen met", "te vermenigvuldigen"),
                 "gedeeld_door": ("gedeeld door", "te delen door", "gedeeld"),
                 "eerder_dan": ("eerder dan", "voor", "vóór"), "later_dan": ("later dan",)}


def woord(tekst: str) -> str:
    """De woordcode van een operator in gewone taal ("verminderd met" → `min`), of leeg."""
    from .jas_operatoren import OPERATOREN
    t = normaal(tekst)
    for code, op in OPERATOREN.items():
        if t in {normaal(p) for p in op.get("patronen") or []}:
            return WOORD_VAN_OPERATOR.get(code, "")
    return next((w for w, vormen in EXTRA_WOORDEN.items() if t in {normaal(v) for v in vormen}), "")


def is_waarde(tekst: str) -> bool:
    """Een vaste waarde (een getal, datum, duur, *onbekend*, *nihil*): een term `waarde`, geen begrip."""
    return bool(_WAARDE.match(normaal(tekst)))


#: Een tekst met meer woorden is geen term maar een zin.
MAX_WOORDEN_TERM = 8


def term_v2(term: dict[str, Any], ontbreekt: list[str], *, keuze: bool = False) -> dict[str, Any] | None:
    """Eén term van het concept (v1) in contract v2, of None als hij wegvalt (dan staat in `ontbreekt` waarom). Een
    keuzewaarde (de uitkomst van een beslisregel met een waardebereik) is een `waarde`."""
    if term.get("soort") in ("begrip", "operator") and term.get("begrip_id"):
        return {"soort": "begrip", "begrip_id": term["begrip_id"]}
    if term.get("soort") == "woord" and term.get("woord"):
        return {"soort": "woord", "woord": term["woord"]}
    tekst = (term.get("tekst") or "").strip()
    if not tekst or normaal(tekst) in _PLAATSHOUDER:
        return None
    # Een hele zin is geen term (de tekst van de drager als terugval): daar vraagt de kaart geen begrip voor; de
    # berekening meldt `geval_v2` als er niets overblijft.
    if len(tekst.split()) > MAX_WOORDEN_TERM:
        return None
    if w := woord(tekst):
        return {"soort": "woord", "woord": w}
    if keuze or is_waarde(tekst):
        return {"soort": "waarde", "waarde": tekst[:200]}
    melding = f"een begrip voor “{tekst[:80]}”"
    if melding not in ontbreekt:
        ontbreekt.append(melding)
    return None


def _voorwaarde_v2(d: Dossier, blad: dict[str, Any], ontbreekt: list[str]) -> dict[str, Any] | None:
    """Een voorwaarde van het concept (een markering) als voorwaarde van termen: het begrip dat de markering aanduidt.
    Zonder begrip valt ze weg en staat ze in `ontbreekt`: Lex verzint geen begrip."""
    tekst = blad.get("tekst") or ""
    for eid in blad.get("element_ids") or []:
        if b := d.begrip_van_element(eid, tekst):
            return {"termen": [{"soort": "begrip", "begrip_id": b["id"]}], "niet": False}
    melding = f"een begrip voor de voorwaarde “{tekst[:80]}”"
    if melding not in ontbreekt:
        ontbreekt.append(melding)
    return None


def _invoer_in_tekst(uitkomst: list[dict[str, Any]], invoer: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """De invoerbegrippen van het skelet die letterlijk in de tekst van een uitkomst staan, in de volgorde van de tekst.
    Zo wordt een berekening in vrije tekst ("… na de maand die in de dagtekening van het aanslagbiljet is vermeld …")
    geen lege uitkomst: de termen staan er, de jurist zet de woorden ertussen. Alleen wat de tekst noemt, niets erbij."""
    tekst = normaal(" ".join(x.get("tekst") or "" for x in uitkomst if x.get("soort") == "tekst"))
    plekken = []
    for i in invoer:
        naam = normaal(i.get("naam") or "")
        if i.get("begrip_id") and naam and (plek := tekst.find(naam)) >= 0:
            plekken.append((plek, i["begrip_id"]))
    return [{"soort": "begrip", "begrip_id": b} for _, b in sorted(plekken)]


def _binnen_bereik(term: dict[str, Any], bereik: dict[str, Any] | None, ontbreekt: list[str]) -> dict[str, Any] | None:
    """Een vaste waarde als uitkomst van een beslisregel, alleen binnen het bereik van de uitvoer: bij waar/onwaar
    `waar`/`onwaar` (anders leeg: de uitkomst is dan standaard WAAR), bij een opsomming een van haar waarden. Lex stelt
    geen waarde buiten het bereik voor; wat wegvalt, staat in `ontbreekt`."""
    if term.get("soort") != "waarde" or not bereik:
        return term
    w = normaal(term["waarde"])
    if bereik["soort"] in WAAR_ONWAAR:
        return {"soort": "waarde", "waarde": w} if w in ("waar", "onwaar") else None
    waarden = {normaal(x): x for x in bereik.get("waarden") or []}
    if bereik["soort"] == "opsomming" and waarden:
        if w in waarden:
            return {"soort": "waarde", "waarde": waarden[w]}
        melding = f"een waarde binnen het bereik van de uitvoer in plaats van “{term['waarde'][:60]}”"
        if melding not in ontbreekt:
            ontbreekt.append(melding)
        return None
    return term


def _woord_past(d: Dossier, termen: list[dict[str, Any]], ontbreekt: list[str]) -> list[dict[str, Any]]:
    """Alleen woorden waarvan `soorten_in` past bij de waardebereiken van de begrippen ernaast (bijlage A, de woorden
    in `operatoren.json`)."""
    tabel: dict[str, Any] = jas_operatoren.WOORDEN
    soorten = {wb["soort"] for t in termen if t["soort"] == "begrip" and (wb := d.waardebereik(t["begrip_id"]))}
    uit = []
    for t in termen:
        sin = set((tabel.get(t.get("woord", "")) or {}).get("soorten_in") or [])
        if t["soort"] == "woord" and sin and soorten and not soorten <= sin:
            melding = f"een woord dat past bij {', '.join(sorted(soorten))} in plaats van “{t['woord']}”"
            if melding not in ontbreekt:
                ontbreekt.append(melding)
            continue
        uit.append(t)
    return uit


def geval_v2(d: Dossier, geval: dict[str, Any], soort: str, ontbreekt: list[str],
             invoer: list[dict[str, Any]] | None = None, bereik: dict[str, Any] | None = None) -> dict[str, Any]:
    """Een geval van het concept in contract v2: label, uitkomst en voorwaarden (één laag, `alle`). Levert de uitkomst
    van een berekening geen begrip op, dan nemen we de invoerbegrippen die de tekst letterlijk noemt (`_invoer_in_tekst`)."""
    uitkomst = geval.get("uitkomst") or []
    keuze = soort == "beslisregel" and len(uitkomst) == 1 and uitkomst[0].get("soort") == "tekst"
    termen = [t for t in (term_v2(x, ontbreekt, keuze=keuze) for x in uitkomst) if t]
    if soort == "rekenregel" and not any(t["soort"] == "begrip" for t in termen):
        termen = [*termen, *_invoer_in_tekst(uitkomst, invoer or [])]
    if soort == "beslisregel":
        termen = [t for t in (_binnen_bereik(t, bereik, ontbreekt) for t in termen) if t]
    termen = _woord_past(d, termen, ontbreekt)
    if soort == "rekenregel" and not termen:
        melding = "de berekening: geen operator of begrip in de tekst"
        if melding not in ontbreekt:
            ontbreekt.append(melding)
    delen = [v for v in (_voorwaarde_v2(d, b, ontbreekt) for b in (geval.get("voorwaarden") or {}).get("delen") or [])
             if v]
    return {"label": (geval.get("label") or "")[:80], "uitkomst": termen[:40],
            "voorwaarden": {"verband": "alle", "delen": delen[:40]} if delen else None}


def _begrippen_in(gevallen: list[dict[str, Any]], uitvoer: str) -> list[str]:
    """De begrippen van een concept: de uitvoer (als die er is) en elk begrip in een uitkomst of voorwaarde."""
    ids = [uitvoer] if uitvoer else []
    for g in gevallen:
        delen = (g.get("voorwaarden") or {}).get("delen") or []
        ids += [t["begrip_id"] for t in [*g["uitkomst"], *(t for dl in delen for t in dl["termen"])]
                if t["soort"] == "begrip"]
    return list(dict.fromkeys(ids))




def _gevraagd(o: str) -> str:
    """Waarnaar een vraag om een begrip vraagt, genormaliseerd: de tekst tussen de aanhalingstekens, zonder lidwoord en
    zonder het weglatingsteken van een afgekapte tekst; leeg als het geen vraag om een begrip is."""
    if not (o.startswith("Eerst ") or o.startswith("een begrip voor ")) or "“" not in o:
        return ""
    return zonder_lidwoord(o.split("“", 1)[1].split("”", 1)[0].rstrip(" …").rstrip("…"))


def ontdubbel(ontbreekt: list[str]) -> list[str]:
    """Eén vraag per begrip (beoordeling 18 dec 2026: "een begrip voor de invoer “een maand”" én "een begrip voor “een
    maand”"). Twee vragen om een begrip voor dezelfde tekst, of voor een tekst en haar afgekapte begin, zijn er één: de
    eerste blijft (die noemt de rol)."""
    uit: list[str] = []
    gezien: list[str] = []
    for o in ontbreekt:
        g = _gevraagd(o)
        if g and any(g == x or (min(len(g), len(x)) >= 15 and (g.startswith(x) or x.startswith(g))) for x in gezien):
            continue
        if g:
            gezien.append(g)
        uit.append(o)
    return uit


#: Een lidwoord of telwoord vooraan dat niet bij de naam van een begrip hoort ("de betalingstermijn", "één maand").
_VOORAF = re.compile(r"^(?:de|het|een|één|'t)\s+", re.IGNORECASE)
#: Een vraag om een begrip, met de rol ("de invoer", "de voorwaarde", "de uitvoer") en de tekst tussen aanhalingstekens.
_VRAAG_BEGRIP = re.compile(r"^(?:een begrip voor|het waardebereik van)\s+(?:de (?:invoer|voorwaarde|uitvoer)\s+)?“(?P<t>.*)”$",
                           re.DOTALL)


def naamsleutel(naam: str) -> str:
    """Zo vergelijkt het kaartje twee namen: genormaliseerd (één = een), zonder lidwoord vooraan."""
    return zonder_lidwoord(naam)


def als_naam(tekst: str) -> str:
    """De tekst als begripsnaam ("de betalingstermijn" → "betalingstermijn"), of leeg als het geen naam is: een zin, een
    afgekapte tekst of meer dan `MAX_WOORDEN_TERM` woorden."""
    t = " ".join((tekst or "").split())
    if not t or "…" in t or t.endswith((".", ";", ":", ",")):
        return ""
    t = _VOORAF.sub("", t)
    return t if is_naam(t) and len(t.split()) <= MAX_WOORDEN_TERM else ""


def kaart_ontbreekt(d: Dossier, ruw: list[str]) -> tuple[list[str], list[str]]:
    """Wat er op het kaartje nog nodig is (contract: alleen korte begripsnamen), en de rest als signaal.

    Een vraag om een begrip of een waardebereik wordt de naam zelf, één keer per genormaliseerde tekst (één/een,
    lidwoord en rol weggelaten). Nooit een operator ("termijn na": een bewerking, geen waarde), nooit een vaste waarde
    ("een maand"), en nooit een zin: een formulering die geen naam is, wordt een signaal. De vraag om de uitvoer ("Eerst
    …") valt weg: die stelt `uitvoer_vraag`. Wat geen vraag om een begrip is, gaat naar de signalen."""
    namen: list[str] = []
    gezien: set[str] = set()
    overig: list[str] = []
    for o in ruw:
        if o.startswith("Eerst "):
            continue
        m = _VRAAG_BEGRIP.match(o)
        if not m:
            if o not in overig:
                overig.append(o)
            continue
        tekst = m.group("t")
        naam = als_naam(tekst)
        if not naam:
            signaal = (f"Geen begrip voor “{citaat(tekst, 120)}”: dat is een zin, geen naam. Markeer de begrippen erin, "
                       f"of laat Lex ze voorstellen.")
            if signaal not in overig:
                overig.append(signaal)
            continue
        b = d.begrip_op_naam(naam)
        if is_waarde(naam) or jas_operatoren.herken(naam) or (b and d.is_operator(b["id"])):
            continue
        if (s := naamsleutel(naam)) not in gezien:
            gezien.add(s)
            namen.append(naam)
    return namen, overig


def heeft_inhoud(v: dict[str, Any]) -> bool:
    """Zegt het voorstel iets: een uitvoerbegrip, of een begrip of bewerking in een uitkomst of voorwaarde? Zonder dat is
    er geen kaartje (beoordeling 18 dec 2026: "In dat geval worden de voorlopige teruggaven in één keer uitbetaald")."""
    if v.get("uitvoer_begrip_id"):
        return True
    for g in (v.get("concept") or {}).get("gevallen") or []:
        delen = (g.get("voorwaarden") or {}).get("delen") or []
        if any(t.get("soort") in ("begrip", "woord")
               for t in [*(g.get("uitkomst") or []), *(t for dl in delen for t in dl.get("termen") or [])]):
            return True
    return False


def voorstel(d: Dossier, dragers: list[Drager], uitvoer_vraag: dict[str, Any] | None = None) -> dict[str, Any]:
    """Het voorstelkaartje voor één uitvoer (`POST …/regels/voorstellen`, `VoorstelInvoer`): de uitvoer, de soort, de
    markeringen waarop de regel rust en het concept in contract v2. Code beslist, zonder model. Het regelbegrip ontbreekt
    nooit: dat maakt de api bij *Regel maken* (ADR-021 §1).

    Wat de jurist op het kaartje leest (beoordeling 18 dec 2026), ook uit code: `bron` (de bepaling en het letterlijke
    citaat van de drager), `grondslag` (waarom dit een regel is, in gewone taal) en `ontbreekt` (alleen korte
    begripsnamen; de rest staat in `signalen`). `uitvoer_vraag` is de naam die de modelstap van de run voorstelde en code
    toetste (`regel_uitvoernaam`), alleen zonder uitvoerbegrip; dan is die naam ook de `uitvoer`."""
    c = concept(d, dragers)
    eerste = dragers[0]
    if c.uitvoer_begrip_id or not uitvoer_vraag:
        uitvoer_vraag = None
    else:
        c.uitvoer = uitvoer_vraag["naam"]
    # Het regelbegrip maakt de api, en de vraag om de uitvoer stelt `uitvoer_vraag`: geen van beide is iets dat het
    # kaartje nog nodig heeft. Eruit vóór het ontdubbelen, anders slikt de vraag om de uitvoer een voorwaarde die met
    # dezelfde woorden begint (Leidraad 9.5).
    ontbreekt = [o for o in c.ontbreekt if not o.startswith(("het regelbegrip", "Eerst "))]
    bereik = d.waardebereik(c.uitvoer_begrip_id) if c.uitvoer_begrip_id else None
    gevallen = [geval_v2(d, g, c.soort, ontbreekt, c.invoer, bereik) for g in c.gevallen[:20]] or [
        {"label": "", "uitkomst": [], "voorwaarden": None}]
    # Een begrip in de regel zonder waardebereik staat op het kaartje (bij de jurist de poortreden
    # `waardebereik_ontbreekt`); niet de uitvoer van een specialisatie, die is een rechtssubject of -object.
    for b in _begrippen_in(gevallen, c.uitvoer_begrip_id if c.soort != "specialisatie" else ""):
        melding = f"het waardebereik van “{d.naam(b)[:80]}”"
        # Een operator is een bewerking, geen waarde: geen waardebereik (beoordeling 18 dec 2026).
        if not d.waardebereik(b) and not d.is_operator(b) and melding not in ontbreekt:
            ontbreekt.append(melding)
    namen, overig = kaart_ontbreekt(d, ontdubbel(ontbreekt))
    signalen = list(dict.fromkeys([*c.signalen, *overig]))
    elementen = list(dict.fromkeys([*c.grondslag, *(dr["element_id"] for dr in c.dragers)]))
    return {"sleutel": c.sleutel[:200], "uitvoer": c.uitvoer[:200], "uitvoer_begrip_id": c.uitvoer_begrip_id,
            "soort": c.soort, "waarom": c.waarom[:500], "element_ids": elementen[:100],
            "concept": {"soort": c.soort, "uitvoer_begrip_id": c.uitvoer_begrip_id, "lidwoord": c.lidwoord,
                        "gevallen": gevallen},
            # De invoer van het skelet staat op het kaartje, ook wat de gevallen nog niet noemen: de jurist zet het
            # in een uitkomst of voorwaarde (contract v2 kent geen apart invoerveld).
            "invoer": list({i["begrip_id"]: {"begrip_id": i["begrip_id"], "naam": (i.get("naam") or "")[:200]}
                            for i in c.invoer if i.get("begrip_id")}.values())[:40],
            "ontbreekt": namen[:40], "signalen": signalen[:40],
            "bron": {"element_id": eerste.element_id, "label": bron_label(eerste.label, eerste.bron_iri)[:200],
                     "citaat": citaat_kaart(eerste.tekst)},
            "grondslag": grondslag(d, eerste, c.soort)[:500], "uitvoer_vraag": uitvoer_vraag}


# --- volledigheidstoets ---------------------------------------------------------------------------------------------

def gaten(d: Dossier) -> list[dict[str, Any]]:
    """De gaten zoals de api ze rekent (bijlage A §3.3, één toets): van het skelet (per Afleidingsregel), van de regel en
    van de keten. Elk gat met `waar`: de formulering, de regel of de keten."""
    uit: list[dict[str, Any]] = []
    el = d.elementen()
    for sid, s in d.skeletten().items():
        for g in s.get("gaten") or []:
            uit.append({**g, "waar": {"soort": "skelet", "id": sid, "tekst": (el.get(sid) or {}).get("tekst", "")}})
    for r in d.geldende_regels():
        for g in r.get("gaten") or []:
            uit.append({**g, "waar": {"soort": "regel", "id": r["id"], "tekst": r.get("naam") or r.get("uitvoer", "")}})
    for s in d.keten.get("signalen") or []:
        # Het kringsignaal van de api draagt alleen `soort` (`regel_store._van_onder_naar_boven`), de andere ook `code`.
        if code := s.get("code") or s.get("soort"):
            uit.append({"code": code, "plek": "keten", "tekst": s.get("tekst") or s.get("melding", ""),
                        "waar": {"soort": "keten", "id": ",".join(s.get("regel_ids") or []), "tekst": ""}})
    return uit


# --- uitsluiting ----------------------------------------------------------------------------------------------------

SLUITEN_UIT, SLUITEN_NIET_UIT, NIET_VAST_TE_STELLEN = "sluiten_uit", "sluiten_niet_uit", "niet_vast_te_stellen"


def _literalen(groep: dict[str, Any] | None) -> tuple[set[tuple[Any, bool]], bool]:
    """De voorwaarden van een geval als conjunctie van literalen (sleutel, niet), en of dat de hele boom is. Een groep
    `een_van` of nesting daaronder kan de code niet als conjunctie lezen."""
    if not groep:
        return set(), True
    if groep.get("verband", "alle") != "alle":
        return set(), False
    lits: set[tuple[Any, bool]] = set()
    volledig = True
    for deel in groep.get("delen") or []:
        if "delen" in deel:
            sub, vol = _literalen(deel)
            lits |= sub
            volledig = volledig and vol
            continue
        if deel.get("geval_van"):
            sleutel: Any = ("geval", deel["geval_van"].get("regel_id"), deel["geval_van"].get("geval", ""))
        elif deel.get("element_ids"):
            sleutel = ("el", tuple(sorted(deel["element_ids"])))
        else:
            sleutel = ("tekst", normaal(deel.get("tekst", "")))
        lits.add((sleutel, bool(deel.get("niet"))))
    return lits, volledig


def paar(a: dict[str, Any], b: dict[str, Any]) -> str:
    """Sluiten twee gevallen elkaar uit (M-3b-1)? Op de voorwaardenboom: dezelfde markering of dezelfde voorwaarde, de
    ene keer met `niet`. Een verschil in voorrang beslist een overlap ook. Een geval zonder voorwaarden, of waarvan de
    voorwaarden een deel zijn van die van het andere, overlapt. Anders kan de code het niet vaststellen: dat is een
    open punt voor de jurist, geen oordeel."""
    la, va = _literalen(a.get("voorwaarden"))
    lb, vb = _literalen(b.get("voorwaarden"))
    if any((k, not n) in lb for k, n in la):
        return SLUITEN_UIT
    if int(a.get("voorrang") or 0) != int(b.get("voorrang") or 0):
        return SLUITEN_UIT
    if va and vb and (la <= lb or lb <= la):
        return SLUITEN_NIET_UIT
    return NIET_VAST_TE_STELLEN


def uitsluiting(d: Dossier) -> list[dict[str, Any]]:
    """Per uitvoer met meer gevallen (in één regel, of over twee of meer regels): de paren met hun uitkomst, en de
    kringen uit de keten van de api."""
    per: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for r in d.geldende_regels():
        for g in (r.get("inhoud") or {}).get("gevallen") or []:
            per.setdefault((r.get("inhoud") or {}).get("uitvoer_begrip_id", ""), []).append((r, g))
    uit: list[dict[str, Any]] = []
    for uitvoer, gevallen in per.items():
        if len(gevallen) < 2:
            continue
        paren = []
        for i, (ra, ga) in enumerate(gevallen):
            for rb, gb in gevallen[i + 1:]:
                paren.append({"a": {"regel_id": ra["id"], "geval": ga.get("label", "")},
                              "b": {"regel_id": rb["id"], "geval": gb.get("label", "")}, "uitkomst": paar(ga, gb)})
        naam = next((r.get("uitvoer") for r, _ in gevallen if r.get("uitvoer")), uitvoer)
        uit.append({"uitvoer": naam, "uitvoer_begrip_id": uitvoer,
                    "regels": sorted({r["id"] for r, _ in gevallen}), "paren": paren})
    return uit


def kringen(d: Dossier) -> list[list[str]]:
    """De kringen die de keten van de api meldt (`regel_store.keten`, signaal `kring`)."""
    return [list(s.get("regel_ids") or []) for s in d.keten.get("signalen") or [] if s.get("soort") == "kring"
            or s.get("code") == "kring"]


# --- voorbeelden ----------------------------------------------------------------------------------------------------

#: Een vergelijking in een voorwaarde, met het getal waarop de grens ligt.
_VERGELIJKING = re.compile(
    r"(?P<op>ten hoogste|ten minste|niet meer dan|niet minder dan|meer dan|minder dan|hoger dan|lager dan|"
    r"groter dan|kleiner dan|tenminste|maximaal|minimaal|<=|>=|<|>)\s*(?:€\s*)?(?P<getal>\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)",
    re.IGNORECASE)
#: Of de grens zelf nog binnen de voorwaarde valt.
_INCLUSIEF = {"ten hoogste": True, "ten minste": True, "niet meer dan": True, "niet minder dan": True,
              "tenminste": True, "maximaal": True, "minimaal": True, "<=": True, ">=": True}


def _bladen(groep: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not groep:
        return []
    uit = []
    for deel in groep.get("delen") or []:
        uit += _bladen(deel) if "delen" in deel else [deel]
    return uit


def _getal(tekst: str) -> float:
    """Een getal in Nederlandse notatie: een punt scheidt duizendtallen ("1.000", "1.000.000"), een komma de decimalen
    ("1.000,50", "2,5")."""
    return float(tekst.replace(".", "").replace(",", "."))


def _fmt(x: float) -> str:
    return str(int(x)) if x == int(x) else f"{x:.2f}".replace(".", ",")


def voorbeelden(regel: dict[str, Any], namen: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Een voorbeeldtabel per geval (bijlage A §2.2, `voorbeelden`): normaal, elke voorwaarde niet vervuld, de grens van
    elke vergelijking (net eronder, erop, net erboven), en nul, negatief en onbekend voor de invoer. De waarden komen uit
    de voorwaarden van de regel zelf, niet uit een model; de uitkomst blijft open (het oordeel geeft de jurist)."""
    namen = namen or {}
    inhoud = regel.get("inhoud") or {}
    invoer = [namen.get(i["begrip_id"], i["begrip_id"]) for i in inhoud.get("invoer") or []]
    uit: list[dict[str, Any]] = []
    for g in inhoud.get("gevallen") or []:
        label = g.get("label", "")
        bladen = _bladen(g.get("voorwaarden"))

        def rij(soort: str, invoertekst: str, label: str = label) -> None:
            uit.append({"geval": label, "soort": soort, "invoer": invoertekst, "uitkomst": "open"})
        rij("normaal", "alle voorwaarden vervuld" if bladen else "een gewone invoer")
        for b in bladen:
            tekst = (b.get("tekst") or "").strip()
            rij("niet_vervuld", f"niet vervuld: {tekst}" if not b.get("niet") else f"wel: {tekst}")
            for m in _VERGELIJKING.finditer(tekst):
                grens = _getal(m.group("getal"))
                stap = 1.0 if grens == int(grens) else 0.01
                binnen = _INCLUSIEF.get(m.group("op").lower(), False)
                for waarde, wat in ((grens - stap, "net onder"), (grens, "op"), (grens + stap, "net boven")):
                    rij("grens", f"{wat} de grens van “{m.group(0)}”: {_fmt(waarde)}"
                                 + (" (de grens telt mee)" if waarde == grens and binnen else ""))
        for naam in invoer:
            for soort, waarde in (("nul", "0"), ("negatief", "-1"), ("onbekend", "onbekend")):
                rij(soort, f"{naam}: {waarde}")
    return uit
