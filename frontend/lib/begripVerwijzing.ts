// Wat een verwijzing naar een begrip toont (`BegripVerwijzing`, aanklikbare regelzin 18 dec 2026): of het begrip vast
// staat, het woord voor een schermlezer als het dat niet doet, en de tooltip met het waardebereik en de regels die het
// afleiden. Puur, zodat de node-tests het zien.

import { waardebereikZin } from "@/lib/begrippen";
import type { Waardebereik } from "@/lib/types";

/** Een begrip zoals een verwijzing het kent: id en naam altijd, de rest als de plek het weet. */
export interface BegripVerwijzingInfo {
  id: string;
  naam: string;
  /** De opgeslagen status (`concept`, `geaccordeerd`, `vervangen`) of de weergavestatus (`te_doen`, `gevalideerd`). */
  status?: string;
  waardebereik?: Waardebereik | null;
  definitie?: string;
  afgeleid_door?: readonly { id: string; naam: string }[];
}

const VAST = new Set(["geaccordeerd", "geaccordeerd_als_beleidsregel", "gevalideerd"]);

/** Staat het begrip vast? Zonder status weet de plek het niet, en dan zegt de verwijzing er niets over. */
export function begripStaatVast(status: string | undefined): boolean {
  return !status || VAST.has(status);
}

/** Het woord voor een schermlezer bij een begrip dat niet vaststaat ("concept", "vervangen"); leeg als het vaststaat. */
export function begripStaatWoord(status: string | undefined): string {
  if (begripStaatVast(status)) return "";
  return status === "vervangen" ? "vervangen" : status === "afgewezen" ? "afgewezen" : "concept";
}

/** De tooltip: de definitie (kort), het waardebereik, "nog niet geaccordeerd" en "afgeleid door ‹regel›". De regel
 *  waarop de verwijzing staat, telt niet mee (`zonderRegel`). Leeg als er niets te zeggen is. */
export function begripTooltip(b: BegripVerwijzingInfo, zonderRegel?: string): string {
  const regels: string[] = [];
  const definitie = (b.definitie ?? "").trim();
  if (definitie) regels.push(definitie.length > 160 ? `${definitie.slice(0, 159).trimEnd()}…` : definitie);
  const bereik = waardebereikZin(b.waardebereik ?? null);
  if (bereik) regels.push(`Waardebereik: ${bereik}`);
  const woord = begripStaatWoord(b.status);
  if (woord) regels.push(woord === "concept" ? "Nog niet geaccordeerd" : woord === "vervangen" ? "Vervangen" : "Afgewezen");
  const door = (b.afgeleid_door ?? []).filter((r) => r.id !== zonderRegel).map((r) => r.naam || r.id);
  if (door.length) regels.push(`Afgeleid door ${door.join(", ")}`);
  return regels.join("\n");
}
