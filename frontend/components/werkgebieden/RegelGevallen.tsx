"use client";

// De gevallen van een afleidingsregel bewerken (ADR-021 §3): per geval een uitkomst en voorwaarden in hooguit twee
// lagen (een lijst met daarin groepen), met *niet* per voorwaarde. Elke termenreeks gaat via de terminvoer; vrije tekst
// wordt nooit een term. De bewerkingen zelf zijn pure functies in `lib/regels.ts`.

import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";
import { LeegWaarde } from "@/components/ui/Leeg";
import { KnopHelften } from "@/components/ui/Pagina";
import { TermInvoer } from "@/components/ui/TermInvoer";
import { BegripVerwijzing, type BegripVerwijzingInfo } from "@/components/werkgebieden/BegripVerwijzing";
import {
  VERBAND_LABEL, isGroep, verwijderPlek, voegGroepToe, voegVoorwaardeInGroepToe, voegVoorwaardeToe,
  wisselNiet, zetTermen, zetVerband, type Geval, type Plek, type Term, type TermKeuze, type Verband, type Voorwaarde,
} from "@/lib/regels";
import { termTekst } from "@/lib/termen";

const VERBANDEN: Verband[] = ["alle", "een_van"];

/** Een reeks termen om te lezen: vaste taal vet, waarden in monospace, en een begrip als `BegripVerwijzing` als de plek
 *  het werkgebied kent (`begrip`), anders in lintblauw. De namen komen uit de keuzes van de terminvoer (`termTekst`),
 *  dezelfde als op de chips. */
export function TermenLezen({ termen, keuzes, begrip }: {
  termen: readonly Term[];
  keuzes: readonly TermKeuze[];
  begrip?: { werkgebiedId: string; info: (id: string) => BegripVerwijzingInfo; onKies?: (id: string) => void };
}) {
  if (!termen.length) return <LeegWaarde>Nog leeg.</LeegWaarde>;
  return (
    <span data-termen>
      {termen.map((t, i) => (
        <span key={i}>
          {i > 0 && " "}
          {t.soort === "begrip" && begrip ? (
            <span data-term="begrip"><BegripVerwijzing werkgebiedId={begrip.werkgebiedId} onKies={begrip.onKies}
              begrip={metNaam(begrip.info(t.begrip_id), t, keuzes)} /></span>
          ) : (
            <span className={t.soort === "begrip" ? "text-lint" : t.soort === "woord" ? "font-semibold" : "font-mono"}
              data-term={t.soort}>{termTekst(t, keuzes)}</span>
          )}
        </span>
      ))}
    </span>
  );
}

/** De naam die de regel van het begrip weet, of anders die van de terminvoer. */
function metNaam(info: BegripVerwijzingInfo, t: Term, keuzes: readonly TermKeuze[]): BegripVerwijzingInfo {
  return info.naam && info.naam !== info.id ? info : { ...info, naam: termTekst(t, keuzes) };
}

/** Welke keuzes passen na de termen die er al staan, in de uitkomst of in een voorwaarde (`keuzesNa` in `lib/regels.ts`). */
export type KeuzesNa = (ervoor: readonly Term[], rol: "uitkomst" | "voorwaarde") => TermKeuze[];

/** Alle gevallen van een regel in de bewerkstand: een blok per geval, en *Geval toevoegen*. */
export function GevallenBewerken({ gevallen, onWijzig, keuzes, keuzesNa, nieuwGeval }: {
  gevallen: readonly Geval[];
  onWijzig: (gevallen: Geval[]) => void;
  keuzes: readonly TermKeuze[];
  keuzesNa?: KeuzesNa;
  nieuwGeval: () => Geval;
}) {
  const zet = (i: number, g: Geval) => onWijzig(gevallen.map((x, j) => (j === i ? g : x)));
  const enkel = gevallen.length === 1;
  return (
    <div className="space-y-4" data-gevallen-bewerken>
      {gevallen.map((g, i) => (
        <fieldset key={i} className="space-y-3 rounded-kaart border border-line p-3" data-geval-bewerken={i}>
          <legend className="px-1 text-xs font-medium text-muted">{enkel ? "De regel" : `Geval ${i + 1}`}</legend>
          <GevalBewerken geval={g} onWijzig={(n) => zet(i, n)} keuzes={keuzes} keuzesNa={keuzesNa} naam={enkel ? "" : `geval ${i + 1}`} />
          {!enkel && (
            <BeslisKnop soort="verwijderen" label={`Geval ${i + 1} verwijderen`}
              onBevestig={() => onWijzig(gevallen.filter((_, j) => j !== i))} />
          )}
        </fieldset>
      ))}
      <Button type="button" size="sm" variant="secondary" className="w-full sm:w-auto" disabled={gevallen.length >= 20}
        onClick={() => onWijzig([...gevallen, nieuwGeval()])}>Geval toevoegen</Button>
    </div>
  );
}

/** Eén geval: een label (optioneel, zoals "lid 2"), de uitkomst en de voorwaarden. */
function GevalBewerken({ geval: g, onWijzig, keuzes, keuzesNa, naam }: {
  geval: Geval;
  onWijzig: (g: Geval) => void;
  keuzes: readonly TermKeuze[];
  keuzesNa?: KeuzesNa;
  /** Voor een schermlezer: bij welk geval een veld hoort ("geval 2"); leeg bij één geval. */
  naam: string;
}) {
  const bij = (s: string) => (naam ? `${s} (${naam})` : s);
  const delen = g.voorwaarden?.delen ?? [];
  const inUitkomst = keuzesNa && ((ervoor: readonly Term[]) => keuzesNa(ervoor, "uitkomst"));
  const inVoorwaarde = keuzesNa && ((ervoor: readonly Term[]) => keuzesNa(ervoor, "voorwaarde"));
  return (
    <>
      <Field label={bij("Label")} hint="optioneel, zoals “lid 2”">
        <Input value={g.label} maxLength={80} onChange={(e) => onWijzig({ ...g, label: e.target.value })} />
      </Field>
      <div className="space-y-1">
        <p className="text-sm font-medium text-ink">{bij("Uitkomst")}</p>
        <TermInvoer label={bij("Uitkomst")} waarde={g.uitkomst} keuzes={keuzes} keuzesNa={inUitkomst} onWijzig={(uitkomst) => onWijzig({ ...g, uitkomst })} />
      </div>
      <div className="space-y-2" data-voorwaarden-bewerken>
        <p className="text-sm font-medium text-ink">{bij("Voorwaarden")}</p>
        {delen.length > 1 && (
          <VerbandKeuze waarde={g.voorwaarden!.verband} label={bij("Verband van de voorwaarden")}
            onKies={(v) => onWijzig(zetVerband(g, v))} />
        )}
        {delen.length === 0 && <p className="text-xs text-muted">Zonder voorwaarden geldt de uitkomst altijd.</p>}
        <ol className="space-y-2">
          {delen.map((d, i) => (
            <li key={i} className="space-y-2">
              {isGroep(d) ? (
                <div className="space-y-2 border-l-2 border-lint/30 pl-3" role="group" aria-label={bij(`Groep ${i + 1}`)} data-groep={i}>
                  <VerbandKeuze waarde={d.verband} label={bij(`Verband van groep ${i + 1}`)}
                    onKies={(v) => onWijzig(zetVerband(g, v, i))} />
                  {d.voorwaarden.map((v, j) => (
                    <VoorwaardeBewerken key={j} voorwaarde={v} label={bij(`Voorwaarde ${i + 1}.${j + 1}`)} keuzes={keuzes} keuzesNa={inVoorwaarde}
                      onTermen={(t) => onWijzig(zetTermen(g, [i, j], t))} onNiet={() => onWijzig(wisselNiet(g, [i, j]))}
                      onWeg={() => onWijzig(verwijderPlek(g, [i, j]))} />
                  ))}
                  <KnopHelften>
                    <Button type="button" size="sm" variant="secondary" disabled={d.voorwaarden.length >= 20}
                      onClick={() => onWijzig(voegVoorwaardeInGroepToe(g, i))}>Voorwaarde in groep</Button>
                    <BeslisKnop soort="verwijderen" label={bij(`Groep ${i + 1} verwijderen`)}
                      onBevestig={() => onWijzig(verwijderPlek(g, [i]))} />
                  </KnopHelften>
                </div>
              ) : (
                <VoorwaardeBewerken voorwaarde={d} label={bij(`Voorwaarde ${i + 1}`)} keuzes={keuzes} keuzesNa={inVoorwaarde}
                  onTermen={(t) => onWijzig(zetTermen(g, [i] as Plek, t))} onNiet={() => onWijzig(wisselNiet(g, [i]))}
                  onWeg={() => onWijzig(verwijderPlek(g, [i]))} />
              )}
            </li>
          ))}
        </ol>
        <KnopHelften>
          <Button type="button" size="sm" variant="secondary" disabled={delen.length >= 40}
            onClick={() => onWijzig(voegVoorwaardeToe(g))}>Voorwaarde toevoegen</Button>
          <Button type="button" size="sm" variant="secondary" disabled={delen.length >= 40}
            onClick={() => onWijzig(voegGroepToe(g))}>Groep toevoegen</Button>
        </KnopHelften>
      </div>
    </>
  );
}

function VerbandKeuze({ waarde, onKies, label }: { waarde: Verband; onKies: (v: Verband) => void; label: string }) {
  return (
    <Select aria-label={label} value={waarde} onChange={(e) => onKies(e.target.value as Verband)} data-verband={waarde}>
      {VERBANDEN.map((v) => <option key={v} value={v}>indien {VERBAND_LABEL[v]} is voldaan</option>)}
    </Select>
  );
}

function VoorwaardeBewerken({ voorwaarde: v, label, keuzes, keuzesNa, onTermen, onNiet, onWeg }: {
  voorwaarde: Voorwaarde;
  label: string;
  keuzes: readonly TermKeuze[];
  keuzesNa?: (ervoor: readonly Term[]) => readonly TermKeuze[];
  onTermen: (t: Term[]) => void;
  onNiet: () => void;
  onWeg: () => void;
}) {
  return (
    <div className="space-y-2" data-voorwaarde-bewerken={label}>
      <TermInvoer label={label} waarde={v.termen} keuzes={keuzes} keuzesNa={keuzesNa} onWijzig={onTermen} />
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <label className="inline-flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" checked={!!v.niet} onChange={onNiet} className="focus-ring h-4 w-4" />
          niet
        </label>
        <BeslisKnop soort="verwijderen" label={`${label} verwijderen`} onBevestig={onWeg} />
      </div>
    </div>
  );
}
