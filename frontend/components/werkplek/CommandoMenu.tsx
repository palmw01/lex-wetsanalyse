"use client";

import { aantal } from "@/lib/aantal";
import { Leeg } from "@/components/ui/Leeg";
import type { Regel } from "@/lib/commandos";
import { ComboLijst } from "@/components/ui/ComboLijst";
import { MENU_PANEEL } from "@/components/ui/Menu";

/** Het menu bij `/` in het invoerveld (`lib/commandos.ts`). Een listbox volgens het combobox-patroon: de focus blijft in
 *  het veld, dat `aria-activedescendant` naar de actieve regel zet. ↑/↓, Enter, Tab en Escape handelt het veld af
 *  (`WerkplekClient`, met `useComboKeuze`); hier alleen de regels, op de generieke `ComboLijst`. Geen eigen toetsen: `/`
 *  is tekst, geen sneltoets. */
export function CommandoMenu({ id, regels, actief, onKies, onActief }: {
  id: string;
  /** `[]`: geen commando – dat zegt het menu, en Enter verstuurt de tekst als vraag. */
  regels: Regel[];
  actief: number;
  onKies: (regel: Regel) => void;
  onActief: (index: number) => void;
}) {
  return (
    <div className={`mb-1 ${MENU_PANEEL}`} data-commandomenu>
      {regels.length ? (
        <ComboLijst id={id} label="Commando's" opties={regels} actief={actief} sleutel={(r) => r.sleutel} onKies={onKies}
          onActief={onActief} uit={(r) => !!r.uit}
          // Eén regel per commando, zoals het slash-menu van Claude: de naam, dan de hulp die afkapt als hij niet past
          // (voluit in de tooltip en voor een schermlezer). Waarom het nu niet kan, staat apart en kapt nooit af.
          kenmerken={(r) => ({ "data-commando": r.label, title: r.uit ? `${r.hulp} · ${r.uit}` : r.hulp })}>
          {(r, _i, isActief) => (
            <>
              <span className="shrink-0 font-mono text-meta text-ink">{r.label}</span>
              <span className="min-w-0 flex-1 truncate text-meta text-muted" data-commando-hulp>{r.hulp}</span>
              {r.uit ? <span className="shrink-0 text-meta text-ink">{r.uit}</span>
                // Wat Enter doet, op de gemarkeerde regel (de beste treffer, `menuRegels`): uitvoeren, of bij een commando
                // met een argument eerst aanvullen. Op een aanraakscherm is er geen Enter: daar tik je de regel.
                : isActief && (
                  <kbd aria-hidden data-commando-enter className="shrink-0 rounded-knop-xs border border-line px-1.5 font-sans text-2xs text-muted coarse:hidden">
                    {r.uitvoer ? "Enter" : "Enter vult aan"}
                  </kbd>
                )}
            </>
          )}
        </ComboLijst>
      ) : (
        <Leeg id={id} klein className="px-2.5 py-1.5" data-geen-commando>
          Geen commando – Enter verstuurt je tekst als vraag. Typ <span className="font-mono">/help</span> voor de lijst.
        </Leeg>
      )}
      <p className="sr-only" aria-live="polite">
        {regels.length ? `${aantal(regels.length, "commando", "commando's")}` : "Geen commando"}
      </p>
    </div>
  );
}
