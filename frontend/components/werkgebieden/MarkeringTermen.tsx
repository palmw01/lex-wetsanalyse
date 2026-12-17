"use client";

import { aantal } from "@/lib/aantal";
import { kortCitaat } from "@/lib/begripVoorstellen";
import type { Blok, TermRij } from "@/lib/begrippentabel";
import { KlasseLabel } from "@/components/ui/Lijst";
import { Groep, GroepRij } from "@/components/ui/Pagina";

/** De akkoord bevonden markeringen per term en per blok, in de volgorde van de methode (generieke componenten, vraag
 *  gebruiker 17 dec 2026: één weergave voor elke plek waar je markeringen kiest). Drie delen:
 *  - `MarkeringTermen`: de blokken als `Groep`, elke term tekent de plek zelf met
 *  - `TermRegel`: de rij van één term, met een vinkje rechts (ook half: een deel van de markeringen gekozen), het aantal
 *    markeringen, de begrippen die de term al aanduidt en de klasse;
 *  - `MarkeringKeuze`: de markeringen van een term, elk met een vinkje (zo splits je een homoniem), of de ene markering.
 *  Op de pagina Markeringen van het begrippenkader (*Nog zonder begrip*) en bij *Passages toevoegen* aan een begrip.
 *  Geen eigen `GroepRij` met `data-term-rij` ernaast (`app/markeringTermen.test.ts`). */
export function MarkeringTermen({ blokken, rij }: {
  blokken: readonly { blok: Blok; rijen: TermRij[] }[];
  rij: (r: TermRij) => React.ReactNode;
}) {
  return (
    <>
      {blokken.map(({ blok, rijen }) => (
        <Groep key={blok.id} kop={blok.kop} telling={rijen.length} sub={blok.uitleg} label={blok.kop} data-blok={blok.id}>
          {rijen.map(rij)}
        </Groep>
      ))}
    </>
  );
}

export function TermRegel({ rij: r, vink, uitklap, onder }: {
  rij: TermRij;
  vink: { aan: boolean; half?: boolean; onZet: () => void; label: string };
  uitklap?: { open: boolean; onWissel: () => void; label: string };
  onder?: React.ReactNode;
}) {
  return (
    <GroepRij data-term-rij={r.sleutel} uitklap={uitklap}
      eind={<label className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center">
        <input type="checkbox" checked={vink.aan} onChange={vink.onZet} aria-label={vink.label}
          ref={(i) => { if (i) i.indeterminate = !!vink.half; }} />
      </label>}
      titel={kortCitaat(r.naam, 70)}
      sub={<>{aantal(r.elementen.length, "markering", "markeringen")}
        {r.begrippen && <> · duidt al {r.begrippen.map((b) => `“${b}”`).join(", ")} aan</>}</>}
      status={r.klasse ? <KlasseLabel klasse={r.klasse} klein /> : undefined}
      onder={onder} />
  );
}

export function MarkeringKeuze({ rij: r, gekozen, onZet }: {
  rij: TermRij;
  gekozen: ReadonlySet<string>;
  onZet: (elementId: string) => void;
}) {
  if (r.elementen.length === 1) {
    const e = r.elementen[0];
    return <p className="text-sm text-ink">“{e.tekst}” <span className="text-muted">· {e.klasse}</span></p>;
  }
  return (
    <fieldset className="space-y-1.5">
      <legend className="sr-only">Welke markeringen van “{r.naam}”</legend>
      {r.elementen.map((e) => (
        <label key={e.element_id} className="flex items-start gap-2 text-sm text-ink">
          <input type="checkbox" className="mt-1" checked={gekozen.has(e.element_id)} onChange={() => onZet(e.element_id)} />
          <span>“{e.tekst}” <span className="text-muted">· {e.klasse}</span></span>
        </label>
      ))}
    </fieldset>
  );
}
