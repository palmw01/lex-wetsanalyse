"use client";

import { BevestigKnop } from "@/components/ui/BevestigKnop";
import { knopVorm } from "@/components/ui/Button";
import { VERWIJDER_UITLEG, verwijderLabel, type VerwijderSoort } from "@/lib/verwijderen";

/** De ene verwijderknop voor een annotatie, een werkgebied en een begrip – in het paneel naast het
 *  gesprek, op de pagina en per rij in de lijst (`lib/verwijderen.ts`). Altijd *Verwijderen*, de
 *  tweede klik bevestigt (*Verwijderen?*), de tooltip zegt wat er weggaat en wat blijft. In de vorm en maat van de
 *  knoppen ernaast (`knopVorm("sm")`). */
export function VerwijderKnop({ soort, onBevestig, onKies, disabled, bevestigTekst = "Verwijderen?", className = "" }: {
  soort: VerwijderSoort;
  /** Een eigen bevestiging (een venster dat noemt wat er verloren gaat, zoals bij een annotatie): de klik opent die,
   *  in plaats van de tweede klik op de knop zelf. `onBevestig` wordt dan niet aangeroepen. */
  onKies?: () => void;
  /** De tweede stand. Bij een groep zegt hij hoeveel er weggaat: *71 gesprekken verwijderen?*. */
  bevestigTekst?: string;
  onBevestig: () => void | Promise<void>;
  disabled?: boolean;
  className?: string;
}) {
  const klasse = `focus-ring ${knopVorm("sm")} border-line text-muted hover:border-fout/40 hover:text-fout ${className}`;
  if (onKies) {
    return (
      <button type="button" onClick={onKies} disabled={disabled} aria-label={verwijderLabel(soort)}
        title={VERWIJDER_UITLEG[soort]} className={klasse}>Verwijderen</button>
    );
  }
  return (
    <BevestigKnop
      onBevestig={onBevestig}
      bevestigTekst={bevestigTekst}
      ariaLabel={verwijderLabel(soort)}
      titel={VERWIJDER_UITLEG[soort]}
      disabled={disabled}
      className={klasse}
      bevestigClassName="border-fout bg-fout text-paper hover:text-paper"
    >
      Verwijderen
    </BevestigKnop>
  );
}
