// Verwijderen werkt voor een annotatie, een werkgebied, een begrip en een groep gesprekken op dezelfde manier: echt wissen
// (een annotatie gaat eerst naar de prullenbak, `lib/annotatiePrullenbak.ts`),
// met de audit als bewijs (api), één knop (`components/ui/VerwijderKnop`) op dezelfde plekken – het
// paneel naast het gesprek, de pagina en de lijst – en daarna een toestand in plaats van een fout.
//
// Een verwijderd werkgebied of begrip geeft een 404 met `{fout: "verwijderd", soort, op, door}`; een
// paneel of een oud gesprek toont dan wanneer en door wie, zoals een verwijderde annotatie dat al deed.

import { datumKort } from "./datum";
import type { ApiError } from "./types";

export type VerwijderSoort = "annotatie" | "werkgebied" | "begrip" | "regel" | "scenario" | "gesprekken" | "document";

/** Wat de knop als tooltip draagt: wat er weggaat en wat blijft. */
export const VERWIJDER_UITLEG: Record<VerwijderSoort, string> = {
  annotatie: "Zet alle markeringen en beoordelingen van deze bepaling in de prullenbak en verwijdert ze uit de kennisgraaf. Terugzetten kan zolang er geen nieuwe annotatie staat.",
  werkgebied: "Verwijdert het werkgebied met zijn bronselecties, deelvragen en begrippen, ook uit de kennisgraaf. De annotaties blijven staan.",
  begrip: "Verwijdert het begrip met zijn koppelingen en relaties, ook uit de kennisgraaf. De annotaties blijven staan.",
  regel: "Verwijdert de afleidingsregel met zijn revisies en de koppelingen met zijn passages. De begrippen en annotaties blijven staan.",
  scenario: "Verwijdert het juridisch scenario met zijn revisies. Het praktijkvoorbeeld, de begrippen en de annotaties blijven staan.",
  // Een groep gesprekken in één keer (instellingen → Gesprekken).
  gesprekken: "Verwijdert de gesprekken en het geheugen van Lex erover. Annotaties, begrippen en werkgebieden blijven bestaan.",
  // Een eigen document (ADR-019 D8): echt verwijderen, ook uit de gesprekken waaraan het hangt.
  document: "Verwijdert het document met zijn tekst, ook uit de gesprekken waaraan het hangt. Dit is niet terug te halen; de gesprekken zelf blijven bestaan.",
};

const NAAM: Record<VerwijderSoort, string> = {
  annotatie: "Annotatie", werkgebied: "Werkgebied", begrip: "Begrip", regel: "Afleidingsregel", scenario: "Scenario", gesprekken: "Gesprekken",
  document: "Document",
};

/** De toegankelijke naam van de knop: "Werkgebied verwijderen". */
export const verwijderLabel = (soort: VerwijderSoort) => `${NAAM[soort]} verwijderen`;

export interface Verwijderd {
  soort: "werkgebied" | "begrip";
  op: string;
  door: string;
}

/** De verwijderd-stand uit een api-fout, of `null` als het een andere fout is (ook een 404 van iets dat
 *  nooit bestond). */
export function verwijderdUit(e: unknown): Verwijderd | null {
  const fout = e as Partial<ApiError> | null;
  if (!fout || fout.status !== 404 || !fout.data || fout.data.fout !== "verwijderd") return null;
  const { soort, op, door } = fout.data;
  if ((soort !== "werkgebied" && soort !== "begrip") || typeof op !== "string") return null;
  return { soort, op, door: typeof door === "string" ? door : "" };
}

/** "Dit werkgebied is verwijderd op 21 okt 2026 door jurist-a." */
export function verwijderdZin(v: Verwijderd): string {
  const datum = datumKort(v.op);
  const wanneer = datum ? ` op ${datum}` : "";
  return `${v.soort === "werkgebied" ? "Dit werkgebied" : "Dit begrip"} is verwijderd${wanneer}${v.door ? ` door ${v.door}` : ""}.`;
}
