"use client";

import { aantal } from "@/lib/aantal";
import { kort } from "@/lib/begrippenOverzicht";
import { StatusLabel } from "@/components/ui/Lijst";
import { OverzichtKaart } from "@/components/ui/Pagina";
import { VerwijderKnop } from "@/components/ui/VerwijderKnop";
import { REGEL_SOORT_LABEL, REGEL_STATUS_LABEL, REGEL_STATUS_TOON } from "@/lib/regels";
import type { RegelOverzichtRij } from "@/lib/regelsOverzicht";
import { regelPad } from "@/lib/werkgebiedPaden";

/** Eén afleidingsregel als kaartje (`OverzichtKaart`, zoals een begrip), in het overzicht én in het werkgebied: de naam is
 *  de link naar de regel in zijn werkgebied, eronder de regeltekst, onderaan *Openen* en *Verwijderen*.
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
      status={<StatusLabel toon={REGEL_STATUS_TOON[r.status]}>{REGEL_STATUS_LABEL[r.status]}</StatusLabel>}
      sub={[...plek, REGEL_SOORT_LABEL[r.soort], aantal(r.gevallen, "geval", "gevallen"),
        r.brontype === "beleid" ? "beleidsregel" : ""].filter(Boolean).join(" · ")}
      verwijder={<VerwijderKnop soort="regel" maat="sm" onBevestig={onVerwijder} />}>
      <p className="text-sm text-ink">{kort(r.regeltekst)}</p>
    </OverzichtKaart>
  );
}
