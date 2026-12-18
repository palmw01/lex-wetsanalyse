"use client";

import { aantal } from "@/lib/aantal";
import { kort } from "@/lib/begrippenOverzicht";
import { LeegWaarde } from "@/components/ui/Leeg";
import { OverzichtKaart } from "@/components/ui/Pagina";
import { VerwijderKnop } from "@/components/ui/VerwijderKnop";
import { REGEL_SOORT_LABEL } from "@/lib/regels";
import { type RegelOverzichtRij } from "@/lib/regelsOverzicht";
import { regelPad } from "@/lib/werkgebiedPaden";

/** Eén afleidingsregel als kaartje (`OverzichtKaart`, zoals een begrip), in het overzicht én in het werkgebied: de naam is
 *  de link naar de regel in zijn werkgebied, eronder de regeltekst, onderaan *Openen* en *Verwijderen*. Een concept is te
 *  doen: het gele label en de regel met wat accorderen nog vraagt (`stand` van de api).
 *
 *  In het werkgebied (`keten`) zegt de regel onder de naam waar de regel in de keten staat in plaats van het werkgebied. */
export function RegelOverzichtKaart({ r, onVerwijder, keten }: {
  r: RegelOverzichtRij;
  onVerwijder: () => Promise<void>;
  keten?: { nummer?: number; volgtOp: number; vervangenDoor?: string };
}) {
  const plek = keten
    ? [keten.nummer ? `nr. ${keten.nummer} in de keten` : "", keten.volgtOp ? `volgt op ${aantal(keten.volgtOp, "regel", "regels")}` : "",
      keten.vervangenDoor ? `vervangen door ${keten.vervangenDoor}` : ""].filter(Boolean)
    : [r.werkgebied_naam];
  return (
    <OverzichtKaart data-regel-kaart={r.id} titel={r.naam || r.uitvoer} href={regelPad(r.werkgebied_id, r.id)}
      stand={r.stand}
      sub={[...plek, REGEL_SOORT_LABEL[r.soort], aantal(r.gevallen, "geval", "gevallen")].filter(Boolean).join(" · ")}
      verwijder={<VerwijderKnop soort="regel" onBevestig={onVerwijder} />}>
      {(r.regeltekst ?? "").trim() ? <p className="text-sm text-ink">{kort(r.regeltekst)}</p>
        : <p className="text-sm"><LeegWaarde>Nog geen regeltekst.</LeegWaarde></p>}
    </OverzichtKaart>
  );
}
