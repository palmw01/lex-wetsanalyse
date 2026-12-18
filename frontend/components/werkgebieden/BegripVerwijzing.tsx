"use client";

import Link from "next/link";

import { PijlRechts } from "@/components/ui/Icoon";
import { begripStaatVast, begripStaatWoord, begripTooltip, type BegripVerwijzingInfo } from "@/lib/begripVerwijzing";
import { begripPad, regelPad } from "@/lib/werkgebiedPaden";

export type { BegripVerwijzingInfo };

/** De ene verwijzing naar een begrip in een werkgebied (aanklikbare regelzin, 18 dec 2026; `app/begripVerwijzing.test.ts`):
 *  de naam in lintblauw en onderstreept, naar de begrippagina, of – naast het gesprek – een knop die het begrip in
 *  hetzelfde paneel opent (`onKies`). Een begrip dat nog niet vaststaat, heeft een stippellijn en zegt "concept" tegen
 *  een schermlezer. De tooltip (`title`) noemt de definitie, het waardebereik en de regels die het afleiden; met
 *  `afleiding` staat daarachter een klein pijltje naar de eerste regel die het afleidt (niet de regel zelf, `regelId`).
 *  Geen eigen `Link` naar `begripPad` met de naam van een begrip elders in de werkgebiedcomponenten. */
export function BegripVerwijzing({ werkgebiedId, begrip, onKies, regelId, afleiding = false, nadruk = false, className = "" }: {
  werkgebiedId: string;
  begrip: BegripVerwijzingInfo;
  /** Naast het gesprek: het begrip opent in hetzelfde paneel in plaats van op zijn pagina. */
  onKies?: (begripId: string) => void;
  /** De regel waarop de verwijzing staat: die telt niet mee bij "afgeleid door". */
  regelId?: string;
  /** Een pijltje naar de regel die het begrip afleidt (in de regelzin). */
  afleiding?: boolean;
  /** Medium gewicht, zoals een naam in een kop of rij. */
  nadruk?: boolean;
  className?: string;
}) {
  const vast = begripStaatVast(begrip.status);
  const woord = begripStaatWoord(begrip.status);
  const titel = begripTooltip(begrip, regelId) || undefined;
  const klasse = `focus-ring rounded text-lint underline underline-offset-2 hover:decoration-2 ${
    vast ? "decoration-1" : "decoration-dotted decoration-2"} ${nadruk ? "font-medium" : ""} ${className}`.replace(/\s+/g, " ").trim();
  const inhoud = <>{begrip.naam || begrip.id}{woord && <span className="sr-only"> ({woord})</span>}</>;
  const data = { "data-begrip-verwijzing": begrip.id, "data-begrip-vast": vast ? "ja" : "nee" };
  const naar = afleiding ? (begrip.afgeleid_door ?? []).find((r) => r.id !== regelId) : undefined;

  const verwijzing = onKies ? (
    <button type="button" className={`${klasse} text-left`} title={titel} onClick={() => onKies(begrip.id)} {...data}>{inhoud}</button>
  ) : (
    <Link href={begripPad(werkgebiedId, begrip.id)} className={klasse} title={titel} {...data}>{inhoud}</Link>
  );
  if (!naar) return verwijzing;
  return (
    <>
      {verwijzing}
      <Link href={regelPad(werkgebiedId, naar.id)} className="focus-ring ml-0.5 inline-flex rounded align-middle text-xs text-muted hover:text-lint"
        aria-label={`Regel die ${begrip.naam} afleidt: ${naar.naam || naar.id}`} title={`Afgeleid door ${naar.naam || naar.id}`}
        data-begrip-afleiding={naar.id}>
        <PijlRechts />
      </Link>
    </>
  );
}
