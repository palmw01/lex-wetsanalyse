"""Telt per promptversie (voor/na) de kenmerken van voorbeeld- en uitlegvoorstellen."""
import json, re, sys
from collections import Counter
OUD = {"voorbeelden": "cd1e15734afa", "uitleg": "04782c24a9d0"}
d = json.load(open(sys.argv[1]))
NAAM = re.compile(r"\b[A-Z][a-zë]+\s+(?:(?:van|de|der|den|ter|el)\s+)*[A-Z][a-zë]+\b|\b[A-Z][a-z]+ B\.V\.|\b[A-Z][a-z]+ N\.V\.")
GETAL = re.compile(r"€\s*\d|\b(?:19|20)\d{2}\b|\b\d{1,2}\s+(?:januari|februari|maart|april|mei|juni|juli|augustus|september|oktober|november|december)\b")
FID = re.compile(r"\bF-?[0-9a-f]{10}\b")
STELLIG = re.compile(r"\b(?:altijd|nooit|vóór)\b", re.I)
BEVOEGD = re.compile(r"\b(?:bevoegd\w*|mag|kan .{0,30}(?:verrekenen|invorderen|opleggen))\b", re.I)
st = {k: Counter() for k in ("voor", "na")}
for b in d["begrippen"].values():
    naam = b["naam"].lower()
    for v in b["voorstellen"]:
        veld = v.get("actie")
        if veld not in OUD: continue
        f = "voor" if v.get("door.promptversie", v.get("promptversie")) == OUD[veld] else "na"
        t = v.get("waarde.tekst") or (v.get("waarde") or {}).get("tekst") or ""
        mot = v.get("motivatie") or ""
        c = st[f]
        if veld == "voorbeelden":
            c["vb"] += 1
            c["vb_naam"] += bool(NAAM.search(t))
            c["vb_getal"] += bool(GETAL.search(t))
            c["vb_concreet"] += bool(NAAM.search(t) and GETAL.search(t))
            c["vb_begrip_vooraan"] += t.lower().lstrip("“\"").startswith(naam)
            o = v.get("waarde.oordeel") or (v.get("waarde") or {}).get("oordeel")
            c[f"oordeel_{o}"] += 1
            c[f"soort_{v.get('waarde.soort_voorbeeld') or (v.get('waarde') or {}).get('soort_voorbeeld')}"] += 1
            c["vb_fragment_id"] += bool(FID.search(t + mot))
        else:
            c["ul"] += 1
            c["ul_fragment_id"] += bool(FID.search(t + mot))
            c["ul_stellig"] += bool(STELLIG.search(t))
            c["ul_bevoegdheid"] += bool(BEVOEGD.search(t))
            for p in v.get("aandachtspunten") or []:
                if p.startswith("B1_"): c["ul_" + p] += 1
for f, c in st.items():
    print(f, dict(sorted(c.items())))
