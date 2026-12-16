"use client";

import { aantal } from "@/lib/aantal";
import { Leeg } from "@/components/ui/Leeg";
import { OverzichtKaart } from "@/components/ui/Pagina";
import { VerwijderKnop } from "@/components/ui/VerwijderKnop";
import { BEGRIP_STATUS_LABEL, kaartUrl, kort, type BegripOverzichtRij } from "@/lib/begrippenOverzicht";
import type { BegripStatus } from "@/lib/types";
import { StatusLabel } from "@/components/ui/Lijst";
import { GevalideerdLabel } from "@/components/werkgebieden/BegripKenmerken";

// Geaccordeerd is het enige oordeel; zoals elders groen (de status van een begrip in `BegripInhoud`).
const TOON: Record<BegripStatus, "groen" | "neutraal"> = { geaccordeerd: "groen", concept: "neutraal", vervangen: "neutraal" };

/** Eén begrip als kaartje (`OverzichtKaart`), in het begrippenoverzicht én in het begrippenkader van een werkgebied: de
 *  naam is de link naar het begrip in zijn werkgebied, onderaan *Openen* en *Verwijderen* (niet bij een vervangen begrip:
 *  verwijder dan de opvolger; en niet zonder `onVerwijder`).
 *
 *  In het kader (`inKader`) zegt de regel onder de naam hoeveel passages het begrip dragen in plaats van het werkgebied,
 *  en `aandacht` zegt wat er te doen is (herbeoordelen: het gele label *Te doen*, `OverzichtKaart teDoen`) of wat aandacht
 *  vraagt (een aandachtspunt, zonder label). */
export function BegripOverzichtKaart({ b, onVerwijder, inKader, aandacht, teDoen }: {
  b: BegripOverzichtRij;
  onVerwijder?: () => Promise<void>;
  inKader?: { passages: number; gevalideerd: boolean };
  aandacht?: string;
  /** Is `aandacht` iets om te doen (herbeoordelen), of alleen een aandachtspunt? Buiten het kader is herbeoordelen te doen. */
  teDoen?: boolean;
}) {
  const herbeoordelen = b.herbeoordelen
    ? `Herbeoordelen: ${aantal(b.herbeoordelen, "dragende passage veranderde", "dragende passages veranderden")} na het accorderen.`
    : undefined;
  const opdracht = inKader ? (teDoen ? aandacht : undefined) : aandacht ?? herbeoordelen;
  const aandachtspunt = inKader && !teDoen ? aandacht : undefined;
  return (
    <OverzichtKaart data-begrip-kaart={b.id} titel={b.naam} href={kaartUrl(b.werkgebied_id, b.id)} teDoen={opdracht}
      status={<span className="flex shrink-0 flex-wrap justify-end gap-1.5">
        <StatusLabel toon={TOON[b.status]} className={b.status === "vervangen" ? "line-through" : ""}>
          {BEGRIP_STATUS_LABEL[b.status]}
        </StatusLabel>
        {inKader?.gevalideerd && <GevalideerdLabel />}
      </span>}
      sub={<>
        {inKader
          ? `${b.kader === "generiek" ? "Generiek · " : ""}${aantal(inKader.passages, "passage", "passages")}`
          : b.kader === "generiek"
            ? `Generiek · gebruikt in ${aantal(b.gebruikt_in ?? 0, "werkgebied", "werkgebieden")}`
            : b.werkgebied_naam}
        {b.alternatieve_termen.length > 0 && ` · ook: ${b.alternatieve_termen.join(", ")}`}
      </>}
      verwijder={onVerwijder && b.status !== "vervangen" && <VerwijderKnop soort="begrip" maat="sm" onBevestig={onVerwijder} />}>
      {b.definitie ? <p className="text-sm text-ink">{kort(b.definitie)}</p> : <Leeg>Nog geen definitie.</Leeg>}
      {b.vervangen_door && <p className="text-xs text-muted">Vervangen door {b.vervangen_door.naam}</p>}
      {aandachtspunt && <p className="text-xs text-aandacht-geel-tekst" data-aandachtspunt>{aandachtspunt}</p>}
    </OverzichtKaart>
  );
}
