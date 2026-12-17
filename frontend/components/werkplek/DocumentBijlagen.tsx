"use client";

// Eigen documenten in het invoerveld (ADR-019, fase 3): de paperclip, slepen op het invoerveld of het gesprek met een
// duidelijke dropzone, en per bestand een chip met de status (uploaden, controleren, verwerken, klaar, of geweigerd met de
// reden van de api). Een chip gaat uit het gesprek met ✕; het document blijft in *Mijn documenten*. De stand en de
// handelingen komen uit `useBijlagen`.

import { useCallback, useRef, useState } from "react";

import { ICOON_KNOP } from "@/components/ui/Button";
import { Document, Kruis, Paperclip } from "@/components/ui/Icoon";
import { StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Button } from "@/components/ui/Button";
import { aantal } from "@/lib/aantal";
import {
  BESTANDSSOORTEN, BESTANDSTYPEN, DELEN_MELDING, FASE_LABEL, UPLOAD_MELDING, beeldMelding, faseToon, grootteTekst, isGedeeld, loopt,
} from "@/lib/documenten";
import { useBijlagen, type Bijlage } from "@/lib/useBijlagen";

/** Het vinkje bij het eerste gebruik (D8) blijft per browser bewaard. */
const AKKOORD_SLEUTEL = "wa_documenten_akkoord";

export function heeftAkkoord(): boolean {
  try {
    return localStorage.getItem(AKKOORD_SLEUTEL) === "1";
  } catch {
    return false;
  }
}

/** Het akkoord bij het eerste gebruik is gegeven: in het gesprek of op de tab *Documenten* van een werkgebied. */
export function bewaarAkkoord(): void {
  try { localStorage.setItem(AKKOORD_SLEUTEL, "1"); } catch { /* dan volgende keer opnieuw */ }
}

/** Bestanden uit een sleepbeweging: alleen als er echt bestanden meekomen (geen tekst of een link). */
function sleeptBestanden(e: React.DragEvent): boolean {
  return Array.from(e.dataTransfer?.types ?? []).includes("Files");
}

/** Het slepen op een gebied (het hele gesprek): `slepen` zolang er bestanden boven hangen. De teller vangt de
 *  `dragenter`/`dragleave` van de kinderen af. */
export function useSleepBestanden(onBestanden: (f: File[]) => void, aan: boolean) {
  const [slepen, setSlepen] = useState(false);
  const diepte = useRef(0);
  const handlers = {
    onDragEnter: (e: React.DragEvent) => {
      if (!aan || !sleeptBestanden(e)) return;
      e.preventDefault();
      diepte.current++;
      setSlepen(true);
    },
    onDragOver: (e: React.DragEvent) => {
      if (!aan || !sleeptBestanden(e)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
    },
    onDragLeave: (e: React.DragEvent) => {
      if (!aan || !sleeptBestanden(e)) return;
      diepte.current = Math.max(0, diepte.current - 1);
      if (diepte.current === 0) setSlepen(false);
    },
    onDrop: (e: React.DragEvent) => {
      if (!aan || !sleeptBestanden(e)) return;
      e.preventDefault();
      diepte.current = 0;
      setSlepen(false);
      const bestanden = Array.from(e.dataTransfer.files ?? []);
      if (bestanden.length) onBestanden(bestanden);
    },
  };
  return { slepen, handlers };
}

/** De dropzone over het gesprek terwijl er bestanden boven hangen. */
export function Dropzone({ maxMb }: { maxMb?: number }) {
  return (
    <div data-dropzone aria-hidden
      className="pointer-events-none absolute inset-2 z-30 flex flex-col items-center justify-center gap-2 rounded-kaart border-2 border-dashed border-lint bg-paper/90 text-center">
      <Document className="h-8 w-8 text-lint" />
      <p className="text-sm font-medium text-ink">Laat los om aan het gesprek toe te voegen</p>
      <p className="text-xs text-muted">{BESTANDSSOORTEN} (een PDF met een tekstlaag){maxMb ? `, tot ${maxMb} MB` : ""}. {UPLOAD_MELDING}</p>
    </div>
  );
}

/** De paperclip in het invoerveld, met het verborgen bestandsveld (meer bestanden tegelijk). */
export function PaperclipKnop({ onBestanden, uit }: { onBestanden: (f: File[]) => void; uit?: boolean }) {
  const veld = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" data-paperclip disabled={uit} onClick={() => veld.current?.click()}
        aria-label="Document toevoegen" title={`Document toevoegen (${BESTANDSSOORTEN})`}
        className={`${ICOON_KNOP} mb-0.5 border-transparent coarse:-my-1`}>
        <Paperclip className="h-4 w-4" />
      </button>
      <input ref={veld} type="file" accept={BESTANDSTYPEN} multiple hidden data-bestandsveld
        onChange={(e) => {
          const bestanden = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (bestanden.length) onBestanden(bestanden);
        }} />
    </>
  );
}

/** De bijlagen boven het invoerveld, elk als chip met zijn status. Een klare opent het document naast het gesprek. */
export function BijlageChips({ bijlagen, onVerwijder, onOpen }: {
  bijlagen: readonly Bijlage[];
  onVerwijder: (sleutel: string) => void;
  onOpen?: (b: Bijlage) => void;
}) {
  if (!bijlagen.length) return null;
  return (
    <div data-bijlagen className="mb-2">
      <ul className="flex gap-2 overflow-x-auto pb-1" aria-label="Documenten bij dit gesprek">
        {bijlagen.map((b) => <BijlageChip key={b.sleutel} b={b} onVerwijder={onVerwijder} onOpen={onOpen} />)}
      </ul>
      <p className="mt-1 text-2xs text-faint">{UPLOAD_MELDING} Een document geldt vanaf je volgende vraag.</p>
    </div>
  );
}

function BijlageChip({ b, onVerwijder, onOpen }: { b: Bijlage; onVerwijder: (s: string) => void; onOpen?: (b: Bijlage) => void }) {
  const kanOpen = b.fase === "klaar" && b.document && onOpen;
  const fout = b.fase === "fout" || b.fase === "geweigerd";
  const naam = (
    <span className="min-w-0">
      <span className="block truncate text-xs font-medium text-ink">{b.naam}</span>
      <span className="block text-2xs text-muted">
        {grootteTekst(b.grootte)}{b.document?.paginas ? ` · ${b.document.paginas} p.` : ""}
      </span>
    </span>
  );
  return (
    <li data-bijlage={b.sleutel} data-fase={b.fase}
      className={`flex w-60 shrink-0 flex-col gap-1 rounded-knop border bg-paper px-2 py-1.5 ${fout ? "border-fout/40" : "border-line"}`}>
      <div className="flex items-center gap-2">
        <Document className="h-4 w-4 shrink-0 text-muted" />
        {kanOpen ? (
          <button type="button" onClick={() => onOpen(b)} className="focus-ring min-w-0 flex-1 rounded text-left hover:underline"
            title="Open het document naast het gesprek">{naam}</button>
        ) : <span className="min-w-0 flex-1">{naam}</span>}
        {isGedeeld(b.document) && <StatusLabel klein data-bijlage-gedeeld uitleg={DELEN_MELDING}>gedeeld</StatusLabel>}
        <StatusLabel klein toon={faseToon(b.fase)} aria-busy={loopt(b.fase) || undefined}>{FASE_LABEL[b.fase]}</StatusLabel>
        <button type="button" onClick={() => onVerwijder(b.sleutel)} aria-label={`${b.naam} uit het gesprek verwijderen`}
          title="Uit het gesprek verwijderen; het blijft in Mijn documenten" className={`${ICOON_KNOP} border-transparent`}>
          <Kruis className="h-3 w-3" />
        </button>
      </div>
      {b.reden && <p className="text-2xs text-fout" data-bijlage-reden>{b.reden}</p>}
      {b.fase === "klaar" && beeldMelding(b.document?.beelden ?? null) && (
        <p className="text-2xs text-muted" data-bijlage-beelden>{beeldMelding(b.document?.beelden ?? null)}</p>
      )}
    </li>
  );
}

/** De bijlagen van het invoerveld met het akkoord bij het eerste gebruik: zolang dat er niet is, wachten de bestanden.
 *  In een gesprek in een werkgebied wachten ze altijd: dan kies je eerst privé of het werkgebied (ADR-019, 5e). */
export function useMetAkkoord(voegToe: (f: File[], werkgebiedId?: string) => void, werkgebiedId?: string) {
  const [wacht, setWacht] = useState<File[] | null>(null);
  const kies = useCallback((bestanden: File[]) => {
    if (heeftAkkoord() && !werkgebiedId) voegToe(bestanden);
    else setWacht(bestanden);
  }, [voegToe, werkgebiedId]);
  const akkoord = useCallback((delen = false) => {
    bewaarAkkoord();
    if (wacht) voegToe(wacht, delen ? werkgebiedId : undefined);
    setWacht(null);
  }, [wacht, voegToe, werkgebiedId]);
  return { kies, wacht, akkoord, annuleer: () => setWacht(null), vraagAkkoord: !heeftAkkoord() };
}

/** De melding bij het eerste gebruik (D8), met een vinkje. In een werkgebied ook de keuze: alleen in dit gesprek (privé)
 *  of gedeeld in het werkgebied, met de melding dat iedere gebruiker het dan leest (F5). */
export function UploadAkkoord({ aantal: n, onAkkoord, onAnnuleer, vraagAkkoord = true, werkgebied = false }: {
  aantal: number;
  onAkkoord: (delen: boolean) => void;
  onAnnuleer: () => void;
  /** Het vinkje bij het eerste gebruik; daarna alleen de keuze. */
  vraagAkkoord?: boolean;
  /** Het gesprek hoort bij een werkgebied: dan staat de keuze privé of het werkgebied erbij. `"altijd"`: er valt niets
   *  te kiezen, het wordt gedeeld (de tab *Documenten* van een werkgebied); de melding staat er dan vast. */
  werkgebied?: boolean | "altijd";
}) {
  const [gezien, setGezien] = useState(!vraagAkkoord);
  const [keuze, setDelen] = useState(false);
  const delen = werkgebied === "altijd" || keuze;
  return (
    <div data-upload-akkoord className="mb-2">
      <Melding type="waarschuwing" compact titel="Eigen documenten">
        <p>{UPLOAD_MELDING} Het is nooit wettekst. {delen
          ? "Je verwijdert het zelf, ook als het gedeeld is."
          : "Lex leest het document alleen in dit gesprek; je verwijdert het zelf in Mijn documenten."}</p>
        {werkgebied === "altijd" && <p className="mt-2 font-medium text-ink" data-delen-melding>{DELEN_MELDING}</p>}
        {werkgebied === true && (
          <fieldset className="mt-2 space-y-1 text-sm" data-upload-keuze>
            <legend className="sr-only">Wie het document leest</legend>
            <label className="flex items-center gap-2">
              <input type="radio" name="upload-keuze" checked={!delen} onChange={() => setDelen(false)} data-keuze-prive />
              Alleen in dit gesprek (privé)
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="upload-keuze" checked={delen} onChange={() => setDelen(true)} data-keuze-werkgebied />
              Delen in het werkgebied, zodat Lex het in elk gesprek daar leest
            </label>
            {delen && <p className="font-medium text-ink" data-delen-melding>{DELEN_MELDING}</p>}
          </fieldset>
        )}
        {vraagAkkoord && (
          <label className="mt-2 flex items-center gap-2 text-sm">
            <input type="checkbox" checked={gezien} onChange={(e) => setGezien(e.target.checked)} data-akkoord-vinkje />
            Begrepen
          </label>
        )}
        <div className="mt-2 flex flex-col gap-2 sm:flex-row">
          <Button size="sm" disabled={!gezien} onClick={() => onAkkoord(delen)} className="w-full sm:w-auto">
            {aantal(n, "document", "documenten")} {delen ? "delen" : "toevoegen"}</Button>
          <Button size="sm" variant="secondary" onClick={onAnnuleer} className="w-full sm:w-auto">Annuleren</Button>
        </div>
      </Melding>
    </div>
  );
}

/** Alles wat het invoerveld van de werkplek met eigen documenten doet, in één haak: de bijlagen van het gesprek, het
 *  akkoord bij het eerste gebruik en het slepen. `aan` is uit in een demo en zolang er niets getypt kan worden. */
export function useDocumentInvoer(gesprekId: string | undefined, aan: boolean, werkgebiedId?: string) {
  const bijlagen = useBijlagen(gesprekId);
  const akkoord = useMetAkkoord(bijlagen.voegToe, werkgebiedId);
  const actief = bijlagen.aan && aan;
  const sleep = useSleepBestanden(akkoord.kies, actief);
  return { ...bijlagen, ...akkoord, actief, sleep };
}
