"""Validatiegevallen (G16, stap 1): de beoordeelde voorbeeldreeksen van de afleidingsregels van een werkgebied, als lijst
om een uitvoeringssysteem of een eigen toets mee te voeden.

`GET /v1/werkgebieden/{id}/validatiegevallen?formaat=json|csv`. Alleen lezen, uit Postgres, zonder graaf. Een geval is
een voorbeeld waarover de jurist oordeelde: bij een regel `juist`, `onjuist` of `kan_niet` (een invoer die zich niet
voordoet). Elk geval draagt de status van zijn regel; `goedgekeurd` betekent dat die geaccordeerd is.

Alleen regels (besluit gebruiker 17 dec 2026, na de Handleiding §3.6.2 en §3.9c en de Leidraad): validatiegevallen zijn de
voorbeeldreeksen van activiteit 4. De concrete voorbeelden bij een begrip toetsen de definitie (activiteit 3) en horen bij
het begrip, in de begrippenlijst; ze zijn hier geen geval.

Een voorbeeld op `open` staat er niet in: daar is nog geen oordeel over. Bij een regel staat erbij wat Lex uitrekent (`berekend`, G16 stap 2): een voorspelling naast het
oordeel, niet bewaard. Lex leest dit niet (geen regel in `agent_toegang.TOEGESTAAN`).
"""
from __future__ import annotations

import csv
import io
import json
from typing import Literal

from fastapi import APIRouter, Depends

from . import bestandsnaam, db, regel_store, werkgebied_store
from .annotatie_export import cel
from .auth import require_client
from .routers.auth import actieve_userid

router = APIRouter(prefix="/werkgebieden/{werkgebied_id}", tags=["validatiegevallen"],
                   dependencies=[Depends(require_client)])

SCHEMA = "validatiegevallen-v2"
REGEL_OORDELEN = ("juist", "onjuist", "kan_niet")
KOLOMMEN = ("soort", "id", "naam", "status", "goedgekeurd", "nr", "geval", "invoer", "waarden", "uitkomst", "oordeel",
            "beoordeeld_door", "reden", "berekend")


def _goedgekeurd(status: str) -> bool:
    return status.startswith("geaccordeerd")


def regelgevallen(regels: list[dict]) -> list[dict]:
    uit = []
    for r in regels:
        if r["status"] in ("afgewezen", "vervangen"):
            continue
        namen = {i: (b or {}).get("naam", "") for i, b in (r.get("begrippen") or {}).items()}
        for v in regel_store.smalle_voorbeelden(r):
            if v["oordeel"] not in REGEL_OORDELEN:
                continue
            uit.append({"soort": "regel", "id": r["id"], "naam": r["naam"], "status": r["status"],
                        "goedgekeurd": _goedgekeurd(r["status"]), "nr": v["nr"], "geval": v["geval"],
                        "invoer": v["invoer"],
                        "waarden": [{"begrip": namen.get(w.get("begrip_id", ""), w.get("begrip_id", "")),
                                     "waarde": w.get("waarde", "")} for w in v["waarden"]],
                        "uitkomst": v["uitkomst"], "oordeel": v["oordeel"],
                        "beoordeeld_door": v["beoordeeld_door"] or "", "reden": v["reden"] or "",
                        # Wat Lex uitrekent (G16 stap 2): een voorspelling naast het oordeel, niet bewaard.
                        "berekend": v["berekend"], "berekend_wijkt_af": v["berekend_wijkt_af"]})
    return uit


async def verzamel(werkgebied_id: str) -> dict:
    wg = await werkgebied_store.haal(werkgebied_id)
    gevallen = regelgevallen(await regel_store.lijst(werkgebied_id))
    return {"schema": SCHEMA, "werkgebied_id": werkgebied_id, "werkgebied": wg["naam"], "op": db.utcnow().isoformat(),
            "telling": {"totaal": len(gevallen), "goedgekeurd": sum(g["goedgekeurd"] for g in gevallen)},
            "gevallen": gevallen}


def berekend_tekst(b: dict | None) -> str:
    """Wat Lex uitrekent, als één cel: de uitkomst met het geval, of waarom niet."""
    if not b:
        return ""
    if b["stand"] == "berekend":
        if b.get("geval") is None:
            return "geen geval geldt"
        return (b.get("uitkomst") or "") + (f" (geval {b['geval']})" if b.get("geval") else "")
    return ("niet te rekenen: " if b["stand"] == "niet_te_rekenen" else "geen invoer: ") + (b.get("reden") or "")


def csv_export(data: dict) -> bytes:
    """Eén rij per geval; de waarden als `begrip=waarde; …`. Elke cel met de formuleverdediging van de exports."""
    tekst = io.StringIO()
    w = csv.writer(tekst)
    w.writerow(KOLOMMEN)
    for g in data["gevallen"]:
        rij = {**g, "goedgekeurd": "ja" if g["goedgekeurd"] else "nee",
               "waarden": "; ".join(f"{x['begrip']}={x['waarde']}" for x in g["waarden"]),
               "berekend": berekend_tekst(g.get("berekend"))}
        w.writerow([cel(rij[k]) for k in KOLOMMEN])
    return tekst.getvalue().encode("utf-8-sig")


@router.get("/validatiegevallen")
async def get_validatiegevallen(werkgebied_id: str, formaat: Literal["json", "csv"] = "json",
                                download: bool = False, actor: str = Depends(actieve_userid)):
    """De beoordeelde voorbeeldreeksen van de afleidingsregels. Met `download=true` (of `formaat=csv`) als bestand."""
    data = await verzamel(werkgebied_id)
    if formaat == "json" and not download:
        return data
    naam = bestandsnaam.met_tijd(f"validatiegevallen-{werkgebied_id}", formaat, data["op"])
    if formaat == "csv":
        return bestandsnaam.download(csv_export(data), "text/csv; charset=utf-8", naam)
    return bestandsnaam.download(json.dumps(data, ensure_ascii=False, indent=2).encode(), "application/json", naam)
