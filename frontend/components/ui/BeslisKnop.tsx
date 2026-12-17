"use client";

import { BevestigKnop } from "@/components/ui/BevestigKnop";
import { SCHERP, knopKlasse } from "@/components/ui/Button";

const SOORT = {
  verwijderen: { tekst: "Verwijderen", vraag: "Verwijderen?", toon: "afwijzen" },
  akkoord: { tekst: "Akkoord", vraag: "Akkoord?", toon: "akkoord" },
} as const;

/** Een beslissing met een tweede klik, in rijen en lijsten (besluit gebruiker 17 dec 2026, één lijn door de app): een
 *  knop met tekst in de vorm van elke andere knop (*Akkoord*, *Verwijderen*), die bij hover kleurt naar wat hij doet
 *  (groen, rood). De eerste klik zet hem scherp (*Akkoord?*, *Verwijderen?*, gevuld in die kleur), de tweede voert uit.
 *  Hij ontwapent zoals elke `BevestigKnop`: na een paar seconden, bij blur of met Escape. Het `aria-label` noemt het
 *  object ("Verwijder voorbeeld 2"), want dezelfde knop staat in elke rij. Tot 17 dec 2026 was dit een los icoon
 *  (prullenbak, vinkje). */
export function BeslisKnop({ soort, label, tekst, vraag, onBevestig, disabled, titel, className = "" }: {
  soort: keyof typeof SOORT;
  /** De tekst op de knop, als het niet *Verwijderen* of *Akkoord* is (bv. *Losmaken*). */
  tekst?: string;
  /** De vraag bij de eerste klik, als het niet *Verwijderen?* of *Akkoord?* is (bv. *Losmaken?*). */
  vraag?: string;
  /** De toegankelijke naam in rust: wat er gebeurt, met welk object. */
  label: string;
  onBevestig: () => void | Promise<void>;
  disabled?: boolean;
  titel?: string;
  className?: string;
}) {
  const s = SOORT[soort];
  return (
    <BevestigKnop
      onBevestig={onBevestig}
      bevestigTekst={vraag ?? s.vraag}
      ariaLabel={label}
      titel={titel ?? label}
      disabled={disabled}
      className={`focus-ring ${knopKlasse(s.toon, "sm")} ${className}`}
      bevestigClassName={SCHERP[s.toon]}
    >
      {tekst ?? s.tekst}
    </BevestigKnop>
  );
}
