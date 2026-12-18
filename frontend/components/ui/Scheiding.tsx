"use client";

import { useState } from "react";

/** De ene versleepbare scheiding tussen twee vlakken: een verticale lijn (het zijpaneel naast het gesprek, tekst en lijst
 *  naast elkaar in `TekstEnLijst`) of een horizontale (de tekst en *Over deze bepaling* eronder, `TekstEnLijst onderTekst`). Slepen met de muis of de vinger, de pijltjes als hij de focus heeft (WCAG
 *  2.1.1), en dubbelklik zet de standaard terug. Wat een stap of een positie betekent, beslist de eigenaar (`onSleep`,
 *  `onLos`, `onToets`); dit component kent alleen het gebaar. */
export function Scheiding({ label, waarde, min, max, onSleep, onLos, onAfbreek, onToets, onStandaard, richting = "verticaal", className = "", ...data }: {
  /** De voorleesnaam ("Breedte van het paneel"). */
  label: string;
  /** De huidige waarde, met de grenzen, voor een schermlezer (`aria-valuenow`). */
  waarde: number;
  min: number;
  max: number;
  /** Tijdens het slepen, met de positie van de wijzer: x bij een verticale lijn, y bij een horizontale. */
  onSleep: (positie: number) => void;
  /** Bij loslaten: dan bewaart de eigenaar. */
  onLos: (positie: number) => void;
  /** Het slepen is afgebroken (`pointercancel`: het systeem nam het gebaar over, een tweede vinger, een venster ervoor):
   *  zet de waarde van vóór het slepen terug, zonder te bewaren (codereview dec 2026, FC13). */
  onAfbreek: (waardeVoor: number) => void;
  /** Een toets met de focus erop; `true` als de eigenaar hem gebruikte (dan gaat hij niet door). */
  onToets: (toets: string) => boolean;
  onStandaard: () => void;
  /** Een verticale lijn (naast elkaar, slepen naar links en rechts) of een horizontale (onder elkaar, op en neer). */
  richting?: "verticaal" | "horizontaal";
  /** Plaatsing en maat; de kleur en de cursor zijn van dit component. */
  className?: string;
  [data: `data-${string}`]: string | boolean | undefined;
}) {
  const [sleept, setSleept] = useState(false);
  const verticaal = richting === "verticaal";
  const plek = (ev: PointerEvent) => (verticaal ? ev.clientX : ev.clientY);

  function begin(e: React.PointerEvent<HTMLDivElement>) {
    if (e.button !== 0) return;
    e.preventDefault();
    const doel = e.currentTarget;
    doel.setPointerCapture(e.pointerId);
    setSleept(true);
    // Pas slepen als de wijzer echt beweegt: een klik (of de eerste klik van een dubbelklik) verschuift de lijn niet, anders
    // valt de tweede klik ernaast en zet de dubbelklik de standaard niet terug.
    const start = verticaal ? e.clientX : e.clientY;
    const waardeVoor = waarde;
    let bewogen = false;
    const beweeg = (ev: PointerEvent) => {
      if (!bewogen && Math.abs(plek(ev) - start) < 3) return;
      bewogen = true;
      onSleep(plek(ev));
    };
    const ruimOp = () => {
      doel.removeEventListener("pointermove", beweeg);
      doel.removeEventListener("pointerup", los);
      doel.removeEventListener("pointercancel", afgebroken);
      setSleept(false);
    };
    const los = (ev: PointerEvent) => {
      ruimOp();
      if (bewogen) onLos(plek(ev));
    };
    // Afgebroken is niet loslaten: de positie van de wijzer betekent dan niets, dus niets bewaren.
    const afgebroken = () => {
      ruimOp();
      if (bewogen) onAfbreek(waardeVoor);
    };
    doel.addEventListener("pointermove", beweeg);
    doel.addEventListener("pointerup", los);
    doel.addEventListener("pointercancel", afgebroken);
  }

  return (
    // Een focusbare separator met aria-valuenow is een ARIA-splitter (WAI-ARIA window splitter): interactief, dus tabIndex.
    <div role="separator" aria-orientation={verticaal ? "vertical" : "horizontal"} aria-label={label} tabIndex={0} /* NOSONAR: ARIA-splitter */
      aria-valuemin={min} aria-valuemax={max} aria-valuenow={Math.round(waarde)} {...data}
      onPointerDown={begin} onDoubleClick={onStandaard}
      onKeyDown={(e) => { if (onToets(e.key)) e.preventDefault(); }}
      className={`focus-ring ${verticaal ? "cursor-col-resize" : "cursor-row-resize"} touch-none rounded-sm hover:bg-lint/20 ${sleept ? "bg-lint/30" : ""} ${className}`} />
  );
}
