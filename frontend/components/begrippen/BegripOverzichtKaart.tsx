"use client";

import { aantal } from "@/lib/aantal";
import { LeegWaarde } from "@/components/ui/Leeg";
import { OverzichtKaart } from "@/components/ui/Pagina";
import { VerwijderKnop } from "@/components/ui/VerwijderKnop";
import { kaartUrl, kort, type BegripOverzichtRij } from "@/lib/begrippenOverzicht";

/** Eén begrip als kaartje (`OverzichtKaart`), in het begrippenoverzicht én in het begrippenkader van een werkgebied: de
 *  naam is de link naar het begrip in zijn werkgebied, onderaan *Openen* en *Verwijderen* (niet bij een vervangen begrip:
 *  verwijder dan de opvolger; en niet zonder `onVerwijder`).
 *
 *  De ene status komt van de api (`b.stand`, `lib/status.ts`): bij *Te doen* het gele label met de reden eronder.
 *  In het kader (`inKader`) zegt de regel onder de naam hoeveel passages het begrip dragen in plaats van het werkgebied,
 *  en `aandacht` is een aandachtspunt zonder label. Generiek is een kenmerk in de ondertitel, geen status. */
export function BegripOverzichtKaart({ b, onVerwijder, inKader, aandacht }: {
  b: BegripOverzichtRij;
  onVerwijder?: () => Promise<void>;
  inKader?: { passages: number };
  aandacht?: string;
}) {
  return (
    <OverzichtKaart data-begrip-kaart={b.id} titel={b.naam} href={kaartUrl(b.werkgebied_id, b.id)} stand={b.stand}
      sub={<>
        {inKader
          ? `${b.kader === "generiek" ? "Generiek · " : ""}${aantal(inKader.passages, "passage", "passages")}`
          : b.kader === "generiek"
            ? `Generiek · gebruikt in ${aantal(b.gebruikt_in ?? 0, "werkgebied", "werkgebieden")}`
            : b.werkgebied_naam}
        {b.alternatieve_termen.length > 0 && ` · ook: ${b.alternatieve_termen.join(", ")}`}
      </>}
      verwijder={onVerwijder && b.status !== "vervangen" && <VerwijderKnop soort="begrip" maat="sm" onBevestig={onVerwijder} />}>
      {b.definitie ? <p className="text-sm text-ink">{kort(b.definitie)}</p> : <p className="text-sm"><LeegWaarde>Nog geen definitie.</LeegWaarde></p>}
      {b.vervangen_door && <p className="text-xs text-muted">Vervangen door {b.vervangen_door.naam}</p>}
      {aandacht && <p className="text-xs text-aandacht-geel-tekst" data-aandachtspunt>{aandacht}</p>}
    </OverzichtKaart>
  );
}
