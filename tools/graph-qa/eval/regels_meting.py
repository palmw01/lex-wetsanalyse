"""De meting van de regels-agent (R5) op een bevroren set, zonder model (ADR-018 bijlage A §7.1 en §7.4).

Een set (`eval/regelsets/<naam>.json`, schema `regelmeting/1`) is een dossier in de vorm van `regels_kern.Dossier`
(`regelset/1`: wat de api over een werkgebied geeft) met de verwachting van het team erbij:

- `dragers`: per soort drager (afleidingsregel, rechtsbetrekking, tijdsaanduiding) de markeringen;
- `regels`: per uitvoer de velden van de conceptregel (soort, uitvoer, invoer op volgorde, aantal gevallen, grondslag);
  meer verwachte regels met dezelfde uitvoer telt de meting als één (`samengevoegd`), en een concept hoort bij de
  verwachte regel met dezelfde uitvoer, of anders met de meeste gedeelde grondslag;
- `gaten`: de gaten die de regelspecialist zag (`code` en `waar`: de markering, de regel of de regels van de keten);
- `uitsluiting`: per uitvoer met meer gevallen de paren met hun uitkomst (een kant is een geval, of `{regel_id, geval}`
  als hetzelfde label in twee regels staat), en `kringen`.

Gemeten wordt wat de kern doet (`regels_kern`): dezelfde functies als de agent, op dezelfde vorm. Termijnen komt uit
sessie 4c; `klein.json` is een eigen set om dit script te toetsen. De grenzen zijn die van §7.4; een stap die ze niet
haalt, blijft uit.

    uv run python -m eval.regels_meting eval/regelsets/klein.json [--naar <map>]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from agent import regels_kern as kern

#: De grenzen van bijlage A §7.4 (ontwikkelset).
GRENS_VELD = 0.9
GRENS_DRAGER = 0.9
GRENS_GATEN_RECALL = 1.0
GRENS_GATEN_PRECISIE = 0.8
VELDEN = ("soort", "uitvoer", "invoer", "gevallen", "grondslag")


def laad(pad: Path) -> dict[str, Any]:
    data = json.loads(pad.read_text(encoding="utf-8"))
    if data.get("schema") != "regelmeting/1":
        raise ValueError(f"{pad}: geen set met schema regelmeting/1")
    return data


def _maat(goed: int, verwacht: int, gegeven: int) -> dict[str, Any]:
    return {"goed": goed, "verwacht": verwacht, "gegeven": gegeven,
            "recall": round(goed / verwacht, 3) if verwacht else None,
            "precisie": round(goed / gegeven, 3) if gegeven else None}


# --- inventaris -----------------------------------------------------------------------------------------------------

def meet_dragers(d: kern.Dossier, verwacht: dict[str, list[str]]) -> dict[str, Any]:
    """Recall en precisie per soort drager (§4.1)."""
    gevonden: dict[str, set[str]] = {s: set() for s in kern.DRAGERSOORTEN}
    for x in kern.inventaris(d):
        gevonden[x.soort].add(x.element_id)
    uit = {}
    for s in kern.DRAGERSOORTEN:
        v = set(verwacht.get(s) or [])
        uit[s] = {**_maat(len(v & gevonden[s]), len(v), len(gevonden[s])),
                  "gemist": sorted(v - gevonden[s]), "te_veel": sorted(gevonden[s] - v)}
    return uit


# --- opstellen ------------------------------------------------------------------------------------------------------

def _veld(c: kern.Concept, veld: str) -> Any:
    if veld == "soort":
        return c.soort
    if veld == "uitvoer":
        return kern.normaal(c.uitvoer)
    if veld == "invoer":
        return tuple(kern.normaal(i["naam"]) for i in c.invoer)
    if veld == "gevallen":
        return len(c.gevallen)
    return tuple(sorted(c.grondslag))


def _verwacht_veld(r: dict[str, Any], veld: str) -> Any:
    if veld == "uitvoer":
        return kern.normaal(r["uitvoer"])
    if veld == "invoer":
        return tuple(kern.normaal(i) for i in r.get("invoer") or [])
    if veld == "grondslag":
        return tuple(sorted(r.get("grondslag") or []))
    return r.get(veld)


def _gegeven(waarde: Any) -> bool:
    """Een veld zonder waarde is geen voorstel: het telt niet mee in de precisie (een lege invoer wel, als de regel er
    een heeft)."""
    return waarde not in (None, "")


def samengevoegd(verwacht: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[list[str]]]:
    """Eén verwachte regel per uitvoer (ADR-018: één regel per uitvoer, met gevallen). Draagt de set er meer met
    dezelfde uitvoer (zoals Lex ze na een import kan hebben; het gat `zelfde_uitvoer`), dan telt de meting ze als één:
    de invoer als vereniging op volgorde, de gevallen opgeteld, de grondslag samen, en de soort alleen als die gelijk is.
    Wat samengevoegd is, staat in de uitslag."""
    per: dict[str, list[dict[str, Any]]] = {}
    for r in verwacht:
        per.setdefault(kern.normaal(r["uitvoer"]), []).append(r)
    uit, samen = [], []
    for rs in per.values():
        if len(rs) == 1:
            uit.append(rs[0])
            continue
        samen.append([r.get("id") or r["uitvoer"] for r in rs])
        invoer: list[str] = []
        for r in rs:
            invoer += [i for i in r.get("invoer") or [] if kern.normaal(i) not in map(kern.normaal, invoer)]
        soorten = {r.get("soort") for r in rs}
        uit.append({"uitvoer": rs[0]["uitvoer"], "soort": soorten.pop() if len(soorten) == 1 else "(verschillend)",
                    "invoer": invoer, "gevallen": sum(r.get("gevallen") or 0 for r in rs),
                    "grondslag": sorted({g for r in rs for g in r.get("grondslag") or []})})
    return uit, samen


def _koppel(concepten: list[kern.Concept], verwacht: list[dict[str, Any]]) -> list[kern.Concept | None]:
    """Per verwachte regel het concept dat erbij hoort: eerst op de uitvoer, anders op de grondslag (de meeste gedeelde
    dragers). Zo meet een concept met een andere naam voor de uitvoer toch zijn andere velden, en is alleen `uitvoer`
    fout. Een concept hoort bij hoogstens één verwachte regel."""
    vrij = list(concepten)
    uit: list[kern.Concept | None] = []
    for r in verwacht:
        c = next((c for c in vrij if kern.normaal(c.uitvoer) == kern.normaal(r["uitvoer"])), None)
        if c is None:
            grond = set(r.get("grondslag") or [])
            c = max((c for c in vrij if grond & set(c.grondslag)), key=lambda c: len(grond & set(c.grondslag)),
                    default=None)
        if c is not None:
            vrij.remove(c)
        uit.append(c)
    return uit


def meet_concepten(d: kern.Dossier, verwacht: list[dict[str, Any]]) -> dict[str, Any]:
    """Per veld recall en precisie: een conceptregel hoort bij de verwachte regel met dezelfde uitvoer, of anders met de
    meeste gedeelde grondslag (`_koppel`); een concept zonder verwachte regel telt als fout in de precisie, een
    verwachte regel zonder concept als gemist."""
    verwacht, samen = samengevoegd(verwacht)
    concepten = [kern.concept(d, ds) for ds in kern.per_uitvoer(kern.inventaris(d)).values()]
    koppeling = _koppel(concepten, verwacht)
    velden: dict[str, Any] = {}
    afwijkingen: list[dict[str, Any]] = []
    for veld in VELDEN:
        goed = 0
        for r, c in zip(verwacht, koppeling, strict=True):
            if c is not None and _veld(c, veld) == _verwacht_veld(r, veld):
                goed += 1
            elif c is not None:
                afwijkingen.append({"uitvoer": r["uitvoer"], "veld": veld, "verwacht": _verwacht_veld(r, veld),
                                    "gegeven": _veld(c, veld)})
        gegeven = sum(_gegeven(_veld(c, veld)) for c in concepten)
        velden[veld] = _maat(goed, len(verwacht), gegeven)
    gekoppeld = {id(c) for c in koppeling if c is not None}
    return {"velden": velden, "afwijkingen": afwijkingen, "samengevoegd": samen,
            "gemist": sorted(r["uitvoer"] for r, c in zip(verwacht, koppeling, strict=True) if c is None),
            "te_veel": sorted(c.uitvoer for c in concepten if id(c) not in gekoppeld),
            "concepten": [c.als_json() for c in concepten]}


# --- volledigheidstoets ---------------------------------------------------------------------------------------------

def _gat_sleutel(g: dict[str, Any]) -> tuple[str, str]:
    waar = g["waar"]
    return g["code"], waar if isinstance(waar, str) else waar.get("id", "")


def meet_gaten(d: kern.Dossier, verwacht: list[dict[str, Any]]) -> dict[str, Any]:
    v = {_gat_sleutel(g) for g in verwacht}
    gegeven = {_gat_sleutel(g) for g in kern.gaten(d)}
    return {**_maat(len(v & gegeven), len(v), len(gegeven)),
            "gemist": sorted(map(list, v - gegeven)), "te_veel": sorted(map(list, gegeven - v))}


# --- uitsluiting ----------------------------------------------------------------------------------------------------

def _kant(k: Any) -> tuple[str, str]:
    """Eén kant van een paar als (regel_id, geval). In een set mag een kant alleen het geval zijn; dan is de regel leeg."""
    return ("", k) if isinstance(k, str) else (k.get("regel_id", ""), k.get("geval", ""))


Paar = tuple[str, frozenset[tuple[str, str]]]


def _paren(uitsluiting: list[dict[str, Any]]) -> dict[Paar, str]:
    return {(u["uitvoer_begrip_id"], frozenset((_kant(p["a"]), _kant(p["b"])))): p["uitkomst"]
            for u in uitsluiting for p in u["paren"]}


def _zonder_regel(k: Paar) -> Paar:
    return k[0], frozenset(("", g) for _, g in k[1])


def _zoek(k: Paar, gegeven: dict[Paar, str]) -> str | None:
    """Het gegeven paar bij een verwacht paar. Noemt de set geen regel (alleen gevallen), dan telt het als er precies één
    gegeven paar met die gevallen is; bij meer (dezelfde labels in twee regels) is het niet te koppelen: geef dan in de
    set de regel_id mee."""
    if k in gegeven or any(r for r, _ in k[1]):
        return gegeven.get(k)
    kandidaten = [u for g, u in gegeven.items() if _zonder_regel(g) == k]
    return kandidaten[0] if len(kandidaten) == 1 else None


def meet_uitsluiting(d: kern.Dossier, verwacht: list[dict[str, Any]], kringen: list[list[str]]) -> dict[str, Any]:
    v, gegeven = _paren(verwacht), _paren(kern.uitsluiting(d))
    uitkomst = {k: _zoek(k, gegeven) for k in v}
    vk = {frozenset(k) for k in kringen}
    gk = {frozenset(k) for k in kern.kringen(d)}
    return {"paren": {**_maat(sum(uitkomst[k] == u for k, u in v.items()), len(v), len(gegeven)),
                      "afwijkingen": [{"uitvoer": k[0], "gevallen": sorted(f"{r}:{g}" if r else g for r, g in k[1]),
                                       "verwacht": u, "gegeven": uitkomst[k]} for k, u in v.items() if uitkomst[k] != u]},
            "kringen": _maat(len(vk & gk), len(vk), len(gk))}


# --- samen ----------------------------------------------------------------------------------------------------------

def _begrippen_v2(v: dict[str, Any], namen: dict[str, str]) -> set[str]:
    """De begrippen die het concept van een voorstel (contract v2) als term gebruikt, zonder de uitvoer zelf."""
    ids: list[str] = []
    for g in v["concept"].get("gevallen") or []:
        delen = (g.get("voorwaarden") or {}).get("delen") or []
        for t in [*(g.get("uitkomst") or []), *(t for dl in delen for t in dl.get("termen") or [])]:
            if t.get("soort") == "begrip":
                ids.append(t["begrip_id"])
    return {namen.get(i, i) for i in ids if i != v["uitvoer_begrip_id"]}


def meet_voorstellen(d: kern.Dossier, namen: dict[str, str], verwacht: list[dict[str, Any]]) -> dict[str, Any]:
    """De voorstelkaartjes van `voorstellen` (ADR-021 §7) tegen de verwachte regels: uitvoer en soort, de invoerbegrippen
    als verzameling (in het concept, en op het kaartje: het concept plus het veld `invoer`), en per regel het aantal
    voorwaarden. Een voorstel koppelt op de uitvoer; meer verwachte regels met dezelfde uitvoer tellen als één."""
    verwacht, _ = samengevoegd(verwacht)
    voorstellen = [kern.voorstel(d, ds) for ds in kern.per_uitvoer(kern.inventaris(d)).values()]
    tel = {"concept": [0, 0, 0], "kaartje": [0, 0, 0]}
    soort, per_regel = 0, []
    for r in verwacht:
        v = next((x for x in voorstellen if kern.normaal(x["uitvoer"]) == kern.normaal(r["uitvoer"])), None)
        exp = {kern.normaal(i) for i in r.get("invoer") or []}
        concept = _begrippen_v2(v, namen) if v else set()
        kaartje = concept | ({namen.get(i["begrip_id"], kern.normaal(i["naam"])) for i in v["invoer"]} if v else set())
        for k, s in (("concept", concept), ("kaartje", kaartje)):
            tel[k] = [tel[k][0] + len(exp & s), tel[k][1] + len(exp), tel[k][2] + len(s)]
        soort += bool(v and v["soort"] == r.get("soort"))
        per_regel.append({
            "uitvoer": r["uitvoer"], "voorstel": v is not None, "soort": v and v["soort"],
            "invoer": {"verwacht": len(exp), "concept": len(exp & concept), "kaartje": len(exp & kaartje)},
            "voorwaarden": sum(len((g.get("voorwaarden") or {}).get("delen") or []) for g in v["concept"]["gevallen"])
            if v else None,
            "kan_maken": bool(v and v["uitvoer_begrip_id"]), "ontbreekt": len(v["ontbreekt"]) if v else None})
    gekoppeld = sum(1 for x in per_regel if x["voorstel"])
    return {"voorstellen": len(voorstellen), "uitvoer": _maat(gekoppeld, len(verwacht), len(voorstellen)),
            "soort": _maat(soort, len(verwacht), len(voorstellen)),
            "invoerbegrippen": {k: _maat(*t) for k, t in tel.items()}, "regels": per_regel}


def _haalt(maat: dict[str, Any], *, recall: float, precisie: float | None = None) -> bool:
    if maat["verwacht"] == 0:
        return True
    return (maat["recall"] or 0) >= recall and (precisie is None or (maat["precisie"] or 0) >= precisie)


def meet(set_: dict[str, Any]) -> dict[str, Any]:
    d = kern.Dossier.uit(set_["dossier"])
    v = set_["verwacht"]
    dragers = meet_dragers(d, v.get("dragers") or {})
    concepten = meet_concepten(d, v.get("regels") or [])
    namen = {b["id"]: kern.normaal(b.get("naam") or "") for b in set_["dossier"].get("begrippen") or []}
    voorstellen = meet_voorstellen(d, namen, v.get("regels") or [])
    gaten = meet_gaten(d, v.get("gaten") or [])
    uitsluiting = meet_uitsluiting(d, v.get("uitsluiting") or [], v.get("kringen") or [])
    goed_genoeg = {
        "inventaris": all(_haalt(m, recall=GRENS_DRAGER) for m in dragers.values()),
        "opstellen": all(_haalt(m, recall=GRENS_VELD) for m in concepten["velden"].values()),
        "volledigheidstoets": _haalt(gaten, recall=GRENS_GATEN_RECALL, precisie=GRENS_GATEN_PRECISIE),
    }
    return {"set": set_.get("naam", ""), "model": False, "dragers": dragers, "opstellen": concepten,
            "voorstellen": voorstellen, "gaten": gaten,
            "uitsluiting": uitsluiting, "goed_genoeg": goed_genoeg}


def _getal(x: float | None) -> str:
    return "–" if x is None else f"{x:.2f}"


def rapport(u: dict[str, Any]) -> str:
    """De meting als Markdown, in lijsten."""
    regels = [f"# Regels-agent op de set *{u['set']}* (zonder model)", "", "## Inventaris (recall per soort drager)", ""]
    for s, m in u["dragers"].items():
        regels.append(f"- {s}: recall {_getal(m['recall'])}, precisie {_getal(m['precisie'])}"
                      + (f"; gemist {', '.join(m['gemist'])}" if m["gemist"] else ""))
    regels += ["", "## Opstellen (per veld)", ""]
    for veld, m in u["opstellen"]["velden"].items():
        regels.append(f"- {veld}: recall {_getal(m['recall'])}, precisie {_getal(m['precisie'])}")
    for a in u["opstellen"]["afwijkingen"]:
        regels.append(f"  - {a['uitvoer']} · {a['veld']}: verwacht {a['verwacht']}, gegeven {a['gegeven']}")
    for s in u["opstellen"]["samengevoegd"]:
        regels.append(f"- als één regel gemeten (zelfde uitvoer): {', '.join(s)}")
    if u["opstellen"]["gemist"]:
        regels.append(f"- geen concept voor: {', '.join(u['opstellen']['gemist'])}")
    vs = u["voorstellen"]
    regels += ["", "## Voorstellen (ADR-021 §7)", "",
               f"- kaartjes: {vs['voorstellen']}; uitvoer recall {_getal(vs['uitvoer']['recall'])}, precisie "
               f"{_getal(vs['uitvoer']['precisie'])}; soort recall {_getal(vs['soort']['recall'])}"]
    for k, m in vs["invoerbegrippen"].items():
        regels.append(f"- invoerbegrippen in het {k}: recall {_getal(m['recall'])}, precisie {_getal(m['precisie'])}")
    for x in vs["regels"]:
        regels.append(f"  - {x['uitvoer']}: soort {x['soort']}, invoer {x['invoer']['concept']}/{x['invoer']['kaartje']} "
                      f"van {x['invoer']['verwacht']}, voorwaarden {x['voorwaarden']}, ontbreekt {x['ontbreekt']}")
    g = u["gaten"]
    regels += ["", "## Volledigheidstoets", "", f"- recall {_getal(g['recall'])}, precisie {_getal(g['precisie'])}"]
    p, k = u["uitsluiting"]["paren"], u["uitsluiting"]["kringen"]
    regels += ["", "## Uitsluiting", "", f"- paren: recall {_getal(p['recall'])}",
               f"- kringen: recall {_getal(k['recall'])}", "", "## Goed genoeg (§7.4)", ""]
    regels += [f"- {stap}: {'ja' if ja else 'nee'}" for stap, ja in u["goed_genoeg"].items()]
    return "\n".join(regels) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("set", type=Path)
    p.add_argument("--naar", type=Path, help="map voor meting.json en meting.md")
    args = p.parse_args(argv)
    uitslag = meet(laad(args.set))
    if args.naar:
        args.naar.mkdir(parents=True, exist_ok=True)
        (args.naar / "meting.json").write_text(json.dumps(uitslag, ensure_ascii=False, indent=1), encoding="utf-8")
        (args.naar / "meting.md").write_text(rapport(uitslag), encoding="utf-8")
    sys.stdout.write(rapport(uitslag))
    return 0 if all(uitslag["goed_genoeg"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
