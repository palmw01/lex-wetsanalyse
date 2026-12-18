"use client";

// De onderdelen die een begrip en een afleidingsregel delen (ADR-021 §4): de geldigheid en de eigenaar in de kenmerken,
// de interpretatiebronnen en de historie. Eén component per onderdeel; het object geeft alleen zijn gegevens en zijn
// manier van opslaan mee.

import { useEffect, useState, type ReactNode } from "react";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { BewerkKnop, BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";
import { LeegWaarde } from "@/components/ui/Leeg";
import { Lijst, LijstRij, Regel } from "@/components/ui/Lijst";
import { Uitklap } from "@/components/ui/Uitklap";
import { ObjectBlok, type ObjectWeergaveVorm } from "@/components/werkgebieden/ObjectBlok";
import { aantal } from "@/lib/aantal";
import { foutTekst } from "@/lib/api";
import {
  geldigheidZin, interpretatiebronUit, interpretatiebronZin, INTERPRETATIE_SOORT_LABEL, VINDPLAATS_HINT,
} from "@/lib/begrippen";
import { datumTijd } from "@/lib/datum";
import { INTERPRETATIE_SOORTEN, type Interpretatiebron } from "@/lib/types";

// --- Geldigheid en eigenaar ---------------------------------------------------------------------------------------------

/** De gedeelde kenmerken: wie het object beheert en wanneer het geldt. */
export interface Geldigheid { eigenaar: string; geldig_vanaf: string; geldig_tot: string }

export function geldigheidVan(i: { eigenaar?: string; geldig_vanaf?: string; geldig_tot?: string }): Geldigheid {
  return { eigenaar: i.eigenaar ?? "", geldig_vanaf: i.geldig_vanaf ?? "", geldig_tot: i.geldig_tot ?? "" };
}

/** Een geldigheid die omkeert, houdt opslaan tegen. */
export const geldigheidOmgekeerd = (g: Geldigheid) => !!g.geldig_vanaf && !!g.geldig_tot && g.geldig_tot < g.geldig_vanaf;

export const GELDIGHEID_OMGEKEERD = "Geldig tot ligt vóór geldig vanaf.";

/** De velden van de geldigheid en de eigenaar in een bewerkstand. `wat` noemt het object in de hints. */
export function GeldigheidVelden({ waarde, zet, wat }: {
  waarde: Geldigheid;
  zet: (g: Partial<Geldigheid>) => void;
  wat: string;
}) {
  return (
    <>
      <Field label="Geldig vanaf" hint="per wanneer dit geldt; leeg als dat niet vastligt">
        <Input type="date" value={waarde.geldig_vanaf} onChange={(e) => zet({ geldig_vanaf: e.target.value })} />
      </Field>
      <Field label="Geldig tot en met" hint="leeg zolang er geen einddatum is">
        <Input type="date" value={waarde.geldig_tot} onChange={(e) => zet({ geldig_tot: e.target.value })} />
      </Field>
      <Field label="Eigenaar" hint={`wie ${wat} beheert`}>
        <Input value={waarde.eigenaar} onChange={(e) => zet({ eigenaar: e.target.value })} maxLength={200} />
      </Field>
    </>
  );
}

/** De geldigheid en de eigenaar om te lezen, als regels in `Regels`; zonder waarde staan ze er niet. */
export function GeldigheidLezen({ waarde }: { waarde: Geldigheid }) {
  const geldig = geldigheidZin(waarde);
  return <>
    {geldig && <Regel naam="Geldig">{geldig}</Regel>}
    {waarde.eigenaar && <Regel naam="Eigenaar">{waarde.eigenaar}</Regel>}
  </>;
}

// --- Interpretatiebronnen -----------------------------------------------------------------------------------------------

interface BronRegel { soort: string; vindplaats: string; duiding: string; instantie: string; onherroepelijk: string }

const LEGE_BRON: BronRegel = { soort: "jurisprudentie", vindplaats: "", duiding: "", instantie: "", onherroepelijk: "" };

function bronRegel(ib: Interpretatiebron): BronRegel {
  return { soort: ib.soort, vindplaats: ib.vindplaats, duiding: ib.duiding ?? "", instantie: ib.instantie ?? "",
    onherroepelijk: ib.onherroepelijk ?? "" };
}

/** Bronnen naast de wettekst die de betekenis mee bepalen (wetsgeschiedenis, jurisprudentie, beleid, literatuur): bij
 *  een begrip en bij een regel hetzelfde blok. `opslaan` bewaart de nieuwe lijst als revisie van het object. */
export function InterpretatieBlok({ bronnen, weergave, bewerkbaar, onOnbewaard, opslaan, vanLex }: {
  bronnen: readonly Interpretatiebron[];
  weergave: ObjectWeergaveVorm;
  bewerkbaar: boolean;
  onOnbewaard: (onbewaard: boolean) => void;
  opslaan: (bronnen: Interpretatiebron[]) => Promise<boolean | void>;
  vanLex?: ReactNode;
}) {
  const b = useBewerken<BronRegel[]>({
    begin: bronnen.map(bronRegel), onOnbewaard,
    opslaan: (rijen) => opslaan(rijen.filter((x) => x.vindplaats.trim()).map(interpretatiebronUit)),
    kan: (rijen) => rijen.every((x) => x.vindplaats.trim()),
  });
  return (
    <ObjectBlok weergave={weergave} titel="Interpretatiebronnen" telling={bronnen.length || undefined} data-blok="interpretatiebronnen"
      toelichting="Bronnen naast de wettekst die de betekenis mee bepalen."
      acties={bewerkbaar && !b.open && <BewerkKnop wat="Interpretatiebronnen" onClick={b.start} />}>
      {b.open ? <InterpretatieFormulier b={b} /> : bronnen.length === 0 ? <LeegWaarde>Nog geen interpretatiebron.</LeegWaarde> : (
        <Lijst label="Interpretatiebronnen" data-interpretatiebronnen>
          {bronnen.map((ib, n) => (
            <LijstRij key={`${ib.vindplaats}-${n}`} titel={interpretatiebronZin(ib)} meta={ib.duiding} />
          ))}
        </Lijst>
      )}
      {!b.open && vanLex}
    </ObjectBlok>
  );
}

function InterpretatieFormulier({ b }: { b: ReturnType<typeof useBewerken<BronRegel[]>> }) {
  const rijen = b.concept;
  const zet = (n: number, v: Partial<BronRegel>) => b.zet(rijen.map((x, k) => (k === n ? { ...x, ...v } : x)));
  return (
    <div className="space-y-4" role="group" aria-label="Interpretatiebronnen bewerken" onKeyDown={b.toetsen(false)}>
      {rijen.length === 0 && <p><LeegWaarde>Nog geen interpretatiebron.</LeegWaarde></p>}
      {rijen.map((x, n) => (
        <fieldset key={n} className="space-y-3 border-b border-line pb-4" data-interpretatiebron-rij={n}>
          <legend className="sr-only">Interpretatiebron {n + 1}</legend>
          <Field label="Soort">
            <Select value={x.soort} onChange={(e) => zet(n, { soort: e.target.value })}>
              {INTERPRETATIE_SOORTEN.map((s) => <option key={s} value={s}>{INTERPRETATIE_SOORT_LABEL[s]}</option>)}
            </Select>
          </Field>
          <Field label="Vindplaats" hint={VINDPLAATS_HINT[x.soort as keyof typeof VINDPLAATS_HINT]} required>
            <Input value={x.vindplaats} onChange={(e) => zet(n, { vindplaats: e.target.value })} maxLength={300} />
          </Field>
          {x.soort === "jurisprudentie" && (
            <>
              <Field label="Instantie" hint="Hoge Raad, Raad van State, een rechtbank">
                <Input value={x.instantie} onChange={(e) => zet(n, { instantie: e.target.value })} maxLength={200} />
              </Field>
              <Field label="Onherroepelijk">
                <Select value={x.onherroepelijk} onChange={(e) => zet(n, { onherroepelijk: e.target.value })}>
                  <option value="">Niet ingevuld</option>
                  <option value="ja">Ja</option>
                  <option value="nee">Nee</option>
                  <option value="onbekend">Onbekend</option>
                </Select>
              </Field>
            </>
          )}
          <Field label="Duiding" hint="wat deze bron over de betekenis zegt, in eigen woorden">
            <AutoTextarea value={x.duiding} onChange={(e) => zet(n, { duiding: e.target.value })} rows={2} maxLength={1000} />
          </Field>
          <BeslisKnop soort="verwijderen" label={`Interpretatiebron ${n + 1} verwijderen`}
            onBevestig={() => b.zet(rijen.filter((_, k) => k !== n))} />
        </fieldset>
      ))}
      <Button size="sm" variant="secondary" className="w-full sm:w-auto" onClick={() => b.zet([...rijen, { ...LEGE_BRON }])}>
        Interpretatiebron toevoegen
      </Button>
      <BewerkVoet conflict={b.conflict} onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig}
        gewijzigd={b.magOpslaan} fout={b.fout ?? undefined} />
    </div>
  );
}

// --- Historie -----------------------------------------------------------------------------------------------------------

/** Eén regel van de historie, zoals het object hem in woorden zet. */
export interface HistorieRegel { revisie: number; tijdstip: string | null; actor: string; zin: string }

/** Per revisie wie wat deed. Pas geladen bij openklappen, en opnieuw bij een nieuwe revisie. Bij een begrip en een
 *  regel hetzelfde blok; `laad` haalt de revisies en zet ze in woorden. */
export function ObjectHistorie({ revisie, laad, label }: {
  revisie: number;
  laad: () => Promise<HistorieRegel[]>;
  /** De naam van de lijst voor een schermlezer ("Historie van het begrip"). */
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const [revisies, setRevisies] = useState<HistorieRegel[] | null>(null);
  const [fout, setFout] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let levend = true;
    laad()
      .then((r) => levend && setRevisies(r))
      .catch((e) => levend && setFout(foutTekst(e, "De historie kon niet worden geladen.")));
    return () => { levend = false; };
    // `laad` is per render nieuw; de revisie bepaalt wanneer opnieuw.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, revisie]);

  return (
    <Uitklap vorm="kader" data-blok="historie"
      onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}
      samenvatting={<>Historie <span className="font-normal text-faint">({aantal(revisie, "revisie", "revisies")})</span></>}>
      {fout ? (
        <p className="mt-2 text-xs text-aandacht-rood-tekst">{fout}</p>
      ) : !revisies ? (
        <p className="mt-2 text-xs text-muted">Laden…</p>
      ) : (
        <ol className="mt-2 space-y-1.5" aria-label={label}>
          {revisies.map((r) => (
            <li key={r.revisie} className="flex flex-col gap-0.5 border-b border-line pb-1.5 last:border-b-0">
              <span className="text-xs text-muted">{datumTijd(r.tijdstip)}</span>
              <span className="text-ink">
                {r.zin} <span className="text-xs text-muted">· {r.actor} · revisie {r.revisie}</span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </Uitklap>
  );
}
