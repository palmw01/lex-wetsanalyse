// De regelzin in delen (aanklikbare regelzin, 18 dec 2026). De api (`regeltekst.py`) levert naast `tekst` en `markdown`
// per geval `zinnen`: één zin per regel van de platte tekst, met `niveau` 0 (de hoofdzin), 1 (een voorwaarde) of 2 (een
// voorwaarde in een groep), en per zin de delen: tekst, een begrip, een woord of een waarde. Het lijstteken hoort niet
// in de delen; dat tekent de frontend. Hier staat alleen de vorm en de ordening; `RegelZin` tekent hem.

import type { Waardebereik } from "@/lib/types";

/** Eén deel van een zin. Een begrip draagt zijn rol in de regel; een operatorbegrip heeft rol `operator`. */
export type ZinDeel =
  | { soort: "tekst"; tekst: string }
  | { soort: "begrip"; begrip_id: string; naam: string; rol: "uitvoer" | "onderwerp" | "tijd" | "invoer" | "operator" }
  | { soort: "woord"; code: string; label: string }
  | { soort: "waarde"; waarde: string };

export interface Zin {
  niveau: 0 | 1 | 2;
  delen: ZinDeel[];
}

/** De regeltekst van één geval: `zinnen` ontbreekt bij een oudere api of oude data. */
export interface RegelTekstGeval {
  label: string;
  tekst: string;
  zinnen?: Zin[];
}

export interface RegelTekst {
  tekst: string;
  markdown: string;
  gevallen?: RegelTekstGeval[];
}

/** Wat de api over een begrip in de regel weet (`Regel.begrippen`): de status, het waardebereik en de regels die het
 *  afleiden (zonder de regel zelf). Alles behalve id en naam is optioneel: een oudere api levert het niet. */
export interface RegelBegrip {
  id: string;
  naam: string;
  status?: string;
  klasse?: string;
  definitie?: string;
  waardebereik?: Waardebereik | null;
  afgeleid_door?: { id: string; naam: string }[];
}

/** Een hoofdzin met zijn voorwaarden, elk met de voorwaarden van zijn groep. */
export interface ZinKnoop {
  zin: Zin | null;
  kinderen: ZinKnoop[];
}

/** Kan de zin in delen getekend worden? Alleen als elk geval zinnen heeft; anders de markdown (de terugval). */
export function heeftZinnen(rt: Pick<RegelTekst, "gevallen"> | null | undefined): boolean {
  const g = rt?.gevallen;
  return !!g && g.length > 0 && g.every((x) => Array.isArray(x.zinnen) && x.zinnen.length > 0);
}

/** De zinnen als boom: niveau 0 is een hoofdzin, niveau 1 hangt onder de laatste hoofdzin, niveau 2 onder de laatste
 *  voorwaarde. Een voorwaarde zonder hoofdzin (of een groepsvoorwaarde zonder voorwaarde) krijgt een lege ouder, zodat
 *  er nooit een zin verdwijnt. */
export function zinBoom(zinnen: readonly Zin[]): ZinKnoop[] {
  const boom: ZinKnoop[] = [];
  const laatste = <T,>(l: T[]) => l[l.length - 1];
  for (const zin of zinnen) {
    if (zin.niveau === 0) {
      boom.push({ zin, kinderen: [] });
      continue;
    }
    if (!boom.length) boom.push({ zin: null, kinderen: [] });
    const hoofd = laatste(boom)!;
    if (zin.niveau === 1) {
      hoofd.kinderen.push({ zin, kinderen: [] });
      continue;
    }
    if (!hoofd.kinderen.length) hoofd.kinderen.push({ zin: null, kinderen: [] });
    laatste(hoofd.kinderen)!.kinderen.push({ zin, kinderen: [] });
  }
  return boom;
}

/** De delen weer als platte tekst: gelijk aan de regel van `tekst` zonder lijstteken en inspringing (de invariant van
 *  de api, ook hier getoetst). */
export function zinTekst(delen: readonly ZinDeel[]): string {
  return delen.map((d) => d.soort === "tekst" ? d.tekst : d.soort === "begrip" ? d.naam : d.soort === "woord" ? d.label : d.waarde).join("");
}

/** De kop van een geval als er meer zijn: het label, of "Geval n" zonder label. */
export function gevalKop(g: Pick<RegelTekstGeval, "label">, nr: number, aantal: number): string {
  if (aantal < 2) return "";
  return g.label.trim() || `Geval ${nr}`;
}
