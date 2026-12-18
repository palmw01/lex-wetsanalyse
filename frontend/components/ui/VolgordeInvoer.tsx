"use client";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { Button, IcoonKnop } from "@/components/ui/Button";
import { ChevronOmlaag, Plus, Prullenbak } from "@/components/ui/Icoon";
import { verschuif } from "@/lib/scenario";

/** Eén regel van een lijst die je in een formulier op volgorde zet. `sleutel` is stabiel per regel (ook voor een
 *  nieuwe), zodat React de velden niet verwisselt bij het verschuiven; de rest draagt de aanroeper mee. */
export interface VolgordeRegel { sleutel: string; tekst: string }

let teller = 0;
/** Een sleutel voor een nieuwe regel, uniek binnen het venster. */
export const nieuweSleutel = () => `nieuw-${++teller}`;

/** Een lijst teksten die je in een formulier bewerkt, op volgorde zet (eerder, later), verwijdert en aanvult: de
 *  praktijkvoorbeelden van een werkgebied (van gangbaar naar zeldzaam) en de rechtsbetrekkingen van een stap in een
 *  scenario. Eén component voor dat patroon. Wat een regel verder draagt (een id, een verwijzing), houdt de aanroeper
 *  bij op de `sleutel`; de invoer kent alleen de tekst. `MeerRegels` is iets anders: losse regels voor één beurt van
 *  Lex, zonder volgorde. */
export function VolgordeInvoer<T extends VolgordeRegel>({ regels, onWijzig, nieuw, wat, label, voor, maxLength = 4000, max }: {
  regels: T[];
  onWijzig: (regels: T[]) => void;
  /** Een lege nieuwe regel. */
  nieuw: () => T;
  /** Het ding in één woord, voor de knop en de namen ("voorbeeld"). */
  wat: string;
  /** De naam van regel i voor een schermlezer ("Praktijkvoorbeeld 1"). */
  label: (i: number) => string;
  /** Iets vóór het veld (een keuze die bij de regel hoort, een label). */
  voor?: (r: T, i: number) => React.ReactNode;
  maxLength?: number;
  /** Hoogstens zoveel regels: daarna staat *Nog een …* uit. Geef de hele lijst mee, nooit een gesneden: dan zou een
   *  wijziging de rest wissen (codereview dec 2026, FC11). */
  max?: number;
}) {
  const vol = max !== undefined && regels.length >= max;
  const zet = (i: number, r: T) => onWijzig(regels.map((x, j) => (j === i ? r : x)));
  return (
    <div className="space-y-2" data-volgorde-invoer>
      {regels.length > 0 && (
        <ol className="space-y-2">
          {regels.map((r, i) => (
            <li key={r.sleutel} className="flex items-start gap-2" data-volgorde-regel={i}>
              <span className="mt-2 w-5 shrink-0 text-right text-xs tabular-nums text-muted" aria-hidden>{i + 1}</span>
              <div className="min-w-0 flex-1 space-y-1">
                {voor?.(r, i)}
                <AutoTextarea value={r.tekst} rows={1} maxLength={maxLength} aria-label={label(i)} className="w-full"
                  onChange={(e) => zet(i, { ...r, tekst: e.target.value })} />
              </div>
              <div className="flex shrink-0 gap-1 pt-1">
                <IcoonKnop aria-label={`${label(i)} eerder`} title="Eerder" disabled={i === 0}
                  onClick={() => onWijzig(verschuif(regels, i, -1))}><ChevronOmlaag className="rotate-180" /></IcoonKnop>
                <IcoonKnop aria-label={`${label(i)} later`} title="Later" disabled={i === regels.length - 1}
                  onClick={() => onWijzig(verschuif(regels, i, 1))}><ChevronOmlaag /></IcoonKnop>
                <IcoonKnop aria-label={`${label(i)} verwijderen`} title="Verwijderen"
                  onClick={() => onWijzig(regels.filter((_, j) => j !== i))}><Prullenbak /></IcoonKnop>
              </div>
            </li>
          ))}
        </ol>
      )}
      <Button type="button" size="sm" variant="secondary" onClick={() => onWijzig([...regels, nieuw()])} data-volgorde-erbij
        disabled={vol} title={vol ? `Hoogstens ${max}` : undefined}>
        <Plus className="text-sm" />Nog een {wat}
      </Button>
    </div>
  );
}
