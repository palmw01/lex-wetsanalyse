"use client";

import { Melding } from "@/components/ui/Melding";
import { hergebruikTekst } from "@/lib/annotatie";
import type { AgentHergebruik } from "@/lib/types";
import { knopKlasse } from "@/components/ui/Button";

/** Bij een annotatie in het gesprek: kwam (een deel) uit de gedeelde laag, en de weg naar een nieuwe
 *  ronde.
 *
 *  Zonder deze melding leest een hergebruikte annotatie als een snelle nieuwe – en dan denkt de
 *  jurist dat Lex dezelfde bepaling twee keer precies gelijk annoteert, terwijl er in werkelijkheid
 *  niets opnieuw is bekeken. De knop maakt "opnieuw" een bewuste keuze: hij vult de laag aan, wat al
 *  beoordeeld is blijft staan.
 */
export function HergebruikMelding({
  hergebruik,
  onOpnieuw,
  uitgeschakeld,
}: {
  hergebruik?: AgentHergebruik;
  /** Ontbreekt dit, dan is er geen knop (bv. een laag die niet meer te openen is). */
  onOpnieuw?: () => void;
  uitgeschakeld?: boolean;
}) {
  return (
    <div className="mt-2 space-y-1.5">
      {hergebruik && (
        <Melding type="uitleg" compact>
          {hergebruikTekst(hergebruik)}
        </Melding>
      )}
      {onOpnieuw && (
        <button
          type="button"
          onClick={onOpnieuw}
          disabled={uitgeschakeld}
          title="Lex bekijkt de bepaling opnieuw en vult de annotatie aan. Wat al beoordeeld is blijft staan."
          className={`focus-ring ${knopKlasse("secondary", "sm")}`}
        >
          Lex opnieuw laten annoteren
        </button>
      )}
    </div>
  );
}
