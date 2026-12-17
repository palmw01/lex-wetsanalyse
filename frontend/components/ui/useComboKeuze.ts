"use client";

import { useCallback, useId, useMemo, useState } from "react";

/** Een invoerveld met een keuzelijst eronder of erboven: het combobox-patroon (ARIA 1.2). De focus blijft in het veld, dat
 *  `aria-activedescendant` naar de actieve regel zet; ↑/↓ kiezen, Enter kiest, Tab vult aan (als de aanroeper dat kent) en
 *  Escape sluit de lijst tot de tekst verandert. De lijst zelf is `ComboLijst`.
 *
 *  Eén hook voor elke combobox: het `/`-menu van de werkplek (`CommandoMenu`) en de terminvoer van een regel
 *  (`TermInvoer`). De opties berekent de aanroeper zelf (ze hangen af van `dicht`); de hook houdt alleen bij welke regel
 *  actief is en of Escape de lijst dichtdeed. */
export interface ComboKeuze {
  /** Het id van de lijst; een optie heet `${lijstId}-${i}`. */
  lijstId: string;
  /** Escape deed de lijst dicht; tot `herstel` (nieuwe tekst) blijft hij dat. */
  dicht: boolean;
  /** Nieuwe invoer: de lijst weer open, en de beste regel actief. */
  herstel: () => void;
  /** De muis of een vinger wijst een regel aan. */
  zetActief: (index: number) => void;
  /** De actieve regel bij `aantal` opties, of `-1` als er geen is. Zonder eigen keuze is dat `beste`. */
  actief: (aantal: number, beste?: number) => number;
  /** Handel een toets in het veld af. `true`: de toets is van de lijst (en `preventDefault` is gedaan); `false`: het veld
   *  doet er zelf iets mee. `opties: null` is een dichte lijst. */
  opToets: <T>(e: ToetsGebeurtenis, opties: readonly T[] | null, h: ComboHandelingen<T>) => boolean;
}

export interface ComboHandelingen<T> {
  onKies: (optie: T) => void;
  /** Tab: aanvullen zonder te kiezen. Zonder deze handeling gaat Tab gewoon naar het volgende veld. */
  onAanvul?: (optie: T) => void;
  /** De regel die zonder eigen keuze actief is (de beste treffer); standaard de eerste. */
  beste?: number;
}

/** Het deel van een toetsgebeurtenis dat de hook leest (een `React.KeyboardEvent`). */
export interface ToetsGebeurtenis {
  key: string;
  shiftKey: boolean;
  nativeEvent: { isComposing?: boolean };
  preventDefault: () => void;
  stopPropagation: () => void;
}

export function useComboKeuze(): ComboKeuze {
  const lijstId = useId();
  // `null`: geen eigen keuze, dus de beste regel.
  const [cursor, setCursor] = useState<number | null>(null);
  const [dicht, setDicht] = useState(false);
  const herstel = useCallback(() => { setCursor(null); setDicht(false); }, []);

  return useMemo<ComboKeuze>(() => {
    const actief = (aantal: number, beste = 0) =>
      aantal ? Math.min(cursor ?? Math.max(0, Math.min(beste, aantal - 1)), aantal - 1) : -1;
    return {
      lijstId, dicht, herstel, zetActief: setCursor, actief,
      opToets(e, opties, h) {
        // Met een IME (of een Android-toetsenbord dat een woordsuggestie met Enter bevestigt) is de toets van de compositie.
        if (!opties || e.nativeEvent.isComposing) return false;
        const i = actief(opties.length, h.beste);
        const optie = i >= 0 ? opties[i] : undefined;
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setDicht(true); return true; }
        if (opties.length && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
          e.preventDefault();
          const n = opties.length;
          setCursor((i + (e.key === "ArrowDown" ? 1 : n - 1)) % n);
          return true;
        }
        if (optie !== undefined && h.onAanvul && e.key === "Tab" && !e.shiftKey) {
          e.preventDefault(); h.onAanvul(optie); return true;
        }
        if (optie !== undefined && e.key === "Enter" && !e.shiftKey) { e.preventDefault(); h.onKies(optie); return true; }
        return false;
      },
    };
  }, [lijstId, dicht, herstel, cursor]);
}

/** De ARIA van het veld: een combobox zolang de lijst openstaat, daarbuiten een gewoon tekstveld. */
export function comboboxAria(open: boolean, lijstId: string, actief: number) {
  return {
    role: open ? "combobox" : undefined,
    "aria-autocomplete": open ? ("list" as const) : undefined,
    "aria-expanded": open ? true : undefined,
    "aria-controls": open ? lijstId : undefined,
    "aria-activedescendant": actief >= 0 ? `${lijstId}-${actief}` : undefined,
  };
}
