"""Telt de feitentoets op de nieuwe voorbeeldvoorstellen: aanwijzingen, codes, termijnen en hun anker."""
import json, re, sys
from collections import Counter
d = json.load(open(sys.argv[1]))
TELW = "een|één|twee|drie|vier|vijf|zes|zeven|acht|negen|tien|elf|twaalf"
TERMIJN = re.compile(rf"(?<![\w.,])(\d+|{TELW})\s+(werkdagen|werkdag|dagen|dag|weken|week|maanden|maand|jaren|jaar)(?!\w)", re.I)
CODES = ("TERMIJN_NIET_IN_BRON", "TERMIJN_ANDERE_BEPALING", "TERMIJN_ZONDER_BRON", "VERWIJZING_NIET_GELEZEN")
c = Counter()
for b in d["begrippen"].values():
    for v in b["voorstellen"]:
        w = v["waarde"]; t = w["tekst"]; frs = w.get("fragmenten") or []
        c["voorbeelden"] += 1
        c["met_fragment"] += bool(frs)
        p = set(v.get("aandachtspunten") or [])
        c["met_feitencode"] += bool(p & set(CODES))
        for k in CODES:
            c[k] += k in p
        ts = [m.group(0).lower() for m in TERMIJN.finditer(t)]
        if ts:
            c["met_termijn_in_tekst"] += 1
            anker = " ".join(f["tekst"] for f in frs).lower()
            c["termijn_letterlijk_in_anker"] += all(x.replace("één", "een") in anker.replace("één", "een") for x in ts)
for k, n in c.items():
    print(f"{k}: {n}")
