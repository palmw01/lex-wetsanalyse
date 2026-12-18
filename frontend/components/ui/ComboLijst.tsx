"use client";

import type { HTMLAttributes, ReactNode } from "react";

import { MENU_RIJ } from "@/components/ui/Menu";

/** De keuzelijst van een combobox (`useComboKeuze`): een `listbox` waarvan de focus in het veld blijft. De muis wijst een
 *  regel aan en een klik kiest; `mousedown` krijgt `preventDefault`, zodat de focus in het veld blijft, zoals bij elke
 *  combobox. Toetsen kent de lijst niet: die handelt het veld af. Met `groepVan` staan de opties in groepen met een kop
 *  (`role="group"`); de nummering van de opties loopt over de groepen door, zodat `aria-activedescendant` klopt. */
export function ComboLijst<T>({ id, label, opties, actief, sleutel, onKies, onActief, groepVan, kenmerken, uit, className = "", children }: {
  id: string;
  label: string;
  opties: readonly T[];
  actief: number;
  sleutel: (optie: T) => string;
  onKies: (optie: T) => void;
  onActief: (index: number) => void;
  /** De kop van de groep van een optie; opeenvolgende opties met dezelfde kop vormen één groep. */
  groepVan?: (optie: T) => string;
  /** Extra kenmerken van een regel (`title`, `data-*`). */
  kenmerken?: (optie: T, index: number) => HTMLAttributes<HTMLLIElement> & Record<`data-${string}`, string | boolean | undefined>;
  /** Een regel die nu niet kan: `aria-disabled` en gedimd; kiezen beslist de aanroeper. */
  uit?: (optie: T) => boolean;
  className?: string;
  children: (optie: T, index: number, actief: boolean) => ReactNode;
}) {
  const optie = (o: T, i: number) => {
    const isUit = uit?.(o) ?? false;
    return (
      <li key={sleutel(o)} id={`${id}-${i}`} role="option" aria-selected={i === actief} aria-disabled={isUit ? true : undefined}
        {...kenmerken?.(o, i)}
        onMouseDown={(e) => e.preventDefault()}
        onMouseEnter={() => onActief(i)}
        onClick={() => onKies(o)}
        className={`${MENU_RIJ} cursor-pointer gap-3 ${i === actief ? "bg-surface" : ""} ${isUit ? "opacity-60" : ""}`}>
        {children(o, i, i === actief)}
      </li>
    );
  };

  const groepen = groepVan ? groeperen(opties, groepVan) : null;
  return (
    <ul id={id} role="listbox" aria-label={label} className={`max-h-[min(18rem,40dvh)] overflow-y-auto overscroll-contain ${className}`}>
      {groepen
        ? groepen.map((g) => (
          <li key={`${g.kop}-${g.begin}`} role="presentation">
            <span id={`${id}-g${g.begin}`} className="block px-2.5 pb-0.5 pt-1.5 text-2xs font-medium uppercase tracking-wide text-muted">{g.kop}</span>
            <ul role="group" aria-labelledby={`${id}-g${g.begin}`}>
              {g.opties.map((o, j) => optie(o, g.begin + j))}
            </ul>
          </li>
        ))
        : opties.map((o, i) => optie(o, i))}
    </ul>
  );
}

function groeperen<T>(opties: readonly T[], groepVan: (o: T) => string): { kop: string; begin: number; opties: T[] }[] {
  const uit: { kop: string; begin: number; opties: T[] }[] = [];
  opties.forEach((o, i) => {
    const kop = groepVan(o);
    const laatste = uit.at(-1);
    if (laatste?.kop === kop) laatste.opties.push(o);
    else uit.push({ kop, begin: i, opties: [o] });
  });
  return uit;
}
