"use client";

import { useState } from "react";

import { ComboLijst } from "@/components/ui/ComboLijst";
import { Kruis } from "@/components/ui/Icoon";
import { Leeg } from "@/components/ui/Leeg";
import { MENU_PANEEL } from "@/components/ui/Menu";
import { comboboxAria, useComboKeuze } from "@/components/ui/useComboKeuze";
import { aantal } from "@/lib/aantal";
import {
  TERM_GROEPEN, bevestigWaarde, kiesTerm, termOpties, termSleutel, termTekst, termenTekst, zoekVan, zonderLaatste, zonderTerm,
  type Term, type TermKeuze, type TermOptie, type TermSoort,
} from "@/lib/termen";

const GROEP_TITEL = Object.fromEntries(TERM_GROEPEN.map((g) => [g.soort, g.titel])) as Record<TermSoort, string>;

/** De vorm van een chip per soort: een begrip in lintblauw (het verwijst naar iets in het werkgebied), vaste taal grijs, een
 *  waarde in monospace. Een chip is een rechthoek, geen pil (een pil is een label). */
const CHIP: Record<TermSoort, string> = {
  begrip: "border-lint/40 bg-lint/10 text-ink",
  woord: "border-line bg-surface text-muted",
  waarde: "border-line bg-paper font-mono text-ink",
};

const HINT = "Typ / om een begrip, woord of waarde te kiezen; vrije tekst wordt geen term.";

/** Een reeks termen op één regel (afleidingsregels terug naar de basis, 18 dec 2026): de bouwsteen van de regeleditor.
 *  De termen staan als chips voor het veld. `/` (ook midden in de regel) opent een combobox met de keuzes van de aanroeper,
 *  in drie groepen: begrippen, woorden (vaste taal, zoals een operator) en waarden. Een waarde (getal, datum, duur,
 *  `onbekend`) mag de gebruiker ook zelf typen en met Enter bevestigen; vrije tekst wordt nooit een term. Backspace in een
 *  leeg veld verwijdert de laatste chip, het kruisje op een chip die chip. De logica staat in `lib/termen.ts`, de toetsen
 *  en de lijst in `useComboKeuze` en `ComboLijst`. */
export function TermInvoer({ waarde, onWijzig, keuzes, keuzesNa, label, plaatshouder = "Typ / om te kiezen", uitgeschakeld = false }: {
  waarde: readonly Term[];
  onWijzig: (termen: Term[]) => void;
  /** Wat er te kiezen is: de begrippen van het werkgebied, de woorden uit het register (`lib/regelWoorden.ts`, met code en
   *  label) en de waarden van een bereik. De aanroeper maakt ze; deze component kent het register niet. */
  keuzes: readonly TermKeuze[];
  /** Optioneel: wat er past na de termen die er al staan (een gekozen term komt altijd achteraan), zoals het
   *  waardebereik van een afleidingsregel dat bepaalt (ADR-021 bijlage A). Het menu toont dan alleen die; `keuzes`
   *  blijft de hele lijst, want daaruit komen de namen van de chips. */
  keuzesNa?: (ervoor: readonly Term[]) => readonly TermKeuze[];
  /** De naam van het veld, voor een schermlezer ("Uitkomst", "Voorwaarde 2"). */
  label: string;
  plaatshouder?: string;
  uitgeschakeld?: boolean;
}) {
  const [tekst, setTekst] = useState("");
  const [hint, setHint] = useState(false);
  const combo = useComboKeuze();

  const zoek = uitgeschakeld || combo.dicht ? null : zoekVan(tekst);
  const { opties, beste } = zoek ? termOpties(zoek.zoek, keuzesNa ? keuzesNa(waarde) : keuzes) : { opties: null, beste: -1 };
  const actief = combo.actief(opties?.length ?? 0, beste);

  function kies(o: TermOptie) {
    const na = kiesTerm(waarde, o.keuze, tekst);
    onWijzig(na.termen);
    setTekst(na.tekst);
    setHint(false);
    combo.herstel();
  }

  function opToets(e: React.KeyboardEvent<HTMLInputElement>) {
    if (combo.opToets(e, opties, { onKies: kies, beste })) return;
    if (e.nativeEvent.isComposing) return;
    if (e.key === "Backspace" && !tekst && waarde.length) {
      e.preventDefault();
      onWijzig(zonderLaatste(waarde));
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      // Enter verstuurt nooit een formulier om het veld heen: een getypte waarde wordt een term, anders volgt de uitleg.
      e.preventDefault();
      const na = bevestigWaarde(waarde, tekst);
      if (na) { onWijzig(na.termen); setTekst(na.tekst); setHint(false); }
      else if (tekst.trim()) setHint(true);
    }
  }

  return (
    <div className="relative" data-terminvoer>
      <div className={`flex min-h-[40px] flex-wrap items-center gap-1 rounded-field border border-line bg-paper px-2 py-1 focus-within:border-lint focus-within:ring-2 focus-within:ring-lint/30 coarse:min-h-[48px] ${uitgeschakeld ? "opacity-60" : ""}`}>
        {waarde.map((t, i) => {
          const naam = termTekst(t, keuzes);
          return (
            <span key={`${termSleutel(t)}-${i}`} data-term={t.soort}
              className={`inline-flex max-w-full shrink-0 items-center gap-0.5 whitespace-nowrap rounded-knop-xs border py-0.5 pl-2 pr-0.5 text-sm ${CHIP[t.soort]}`}>
              <span className="truncate">{naam}</span>
              <button type="button" disabled={uitgeschakeld} onClick={() => onWijzig(zonderTerm(waarde, i))}
                aria-label={`${naam} verwijderen`} title="Verwijderen" data-term-verwijder
                className="focus-ring inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-knop-xs text-muted hover:text-ink coarse:h-11 coarse:w-11">
                <Kruis className="h-3 w-3" />
              </button>
            </span>
          );
        })}
        <input type="text" value={tekst} disabled={uitgeschakeld} aria-label={label}
          placeholder={waarde.length ? undefined : plaatshouder}
          aria-describedby={hint ? `${combo.lijstId}-hint` : undefined}
          onChange={(e) => { setTekst(e.target.value); setHint(false); combo.herstel(); }}
          onKeyDown={opToets}
          {...comboboxAria(!!opties, combo.lijstId, actief)}
          className="min-w-[6rem] flex-1 bg-transparent px-1 py-1 text-sm text-ink placeholder:text-faint focus:outline-none" />
      </div>
      {opties && (
        <div className={`absolute left-0 right-0 top-full z-20 mt-1 ${MENU_PANEEL}`} data-termmenu>
          {opties.length ? (
            <ComboLijst id={combo.lijstId} label={`Kiezen voor ${label}`} opties={opties} actief={actief}
              sleutel={(o) => `${o.getypt ? "getypt:" : ""}${termSleutel(o.keuze)}`} onKies={kies} onActief={combo.zetActief}
              groepVan={(o) => GROEP_TITEL[o.groep]}
              kenmerken={(o) => ({ "data-keuze": o.groep, title: o.keuze.hulp })}>
              {(o, _i, isActief) => (
                <>
                  <span className={`min-w-0 truncate text-meta text-ink ${o.groep === "waarde" ? "font-mono" : ""}`}>{termTekst(o.keuze)}</span>
                  {o.keuze.hulp && <span className="min-w-0 flex-1 truncate text-meta text-muted">{o.keuze.hulp}</span>}
                  {isActief && (
                    <kbd aria-hidden className="ml-auto shrink-0 rounded-knop-xs border border-line px-1.5 font-sans text-2xs text-muted coarse:hidden">Enter</kbd>
                  )}
                </>
              )}
            </ComboLijst>
          ) : (
            <Leeg id={combo.lijstId} klein className="px-2.5 py-1.5" data-geen-keuze>
              Geen begrip, woord of waarde past bij wat je typte.
            </Leeg>
          )}
          <p className="sr-only" aria-live="polite">{opties.length ? aantal(opties.length, "keuze", "keuzes") : "Geen keuze"}</p>
        </div>
      )}
      {hint && <p id={`${combo.lijstId}-hint`} className="mt-1 text-meta text-muted" role="status" data-term-hint>{HINT}</p>}
      <p className="sr-only" aria-live="polite">{waarde.length ? termenTekst(waarde, keuzes) : ""}</p>
    </div>
  );
}
