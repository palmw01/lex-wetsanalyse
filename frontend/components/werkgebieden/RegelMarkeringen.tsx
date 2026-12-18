"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { LaadRegel, LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { Melding } from "@/components/ui/Melding";
import { MarkeringKeuze, MarkeringTermen, TermRegel } from "@/components/werkgebieden/MarkeringTermen";
import { foutTekst, haalDekking } from "@/lib/api";
import { perBlok, termenZonderRegel } from "@/lib/begrippentabel";
import type { Dekking } from "@/lib/types";
import { useRegelKeten } from "@/lib/useRegel";
import { elementPad } from "@/lib/werkgebiedPaden";

/** De tab *Markeringen* van de afleidingsregels (vraag gebruiker 17 dec 2026, naar de tab van het begrippenkader): de
 *  akkoord bevonden afleidingsregel-markeringen waarop nog geen regel rust (`termenZonderRegel`), per term, met dezelfde
 *  rijen als de begrippen (`MarkeringTermen`). Handleiding 3b: een formulering die je als afleidingsregel classificeert,
 *  krijgt eerst een begrip "bepalen <uitvoer>" en dan de regel met de begrippen als invoer en uitvoer; dat begrip ontstaat
 *  dus met de regel, niet als los begrip uit de markering. Lex stelt de regels op (*Bespreek met Lex* in de kop), de
 *  jurist accordeert ze; uitgeklapt staat elke markering met een link naar haar annotatie. */
export function RegelMarkeringen({ werkgebiedId }: { werkgebiedId: string }) {
  const { regels, fout: regelFout, laad: laadRegels } = useRegelKeten(werkgebiedId);
  const [dekking, setDekking] = useState<Dekking | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const laad = useCallback(() => {
    setFout(null);
    haalDekking(werkgebiedId).then(setDekking, (e) => setFout(foutTekst(e, "De markeringen konden niet worden geladen.")));
  }, [werkgebiedId]);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { laad(); }, [laad]);
  const blokken = useMemo(() => (dekking && regels ? perBlok(termenZonderRegel(dekking, regels)) : []), [dekking, regels]);

  if (fout || regelFout) {
    return <LaadStand wat="De lijst met markeringen" fout={fout ?? regelFout} onOpnieuw={() => { laad(); laadRegels(); }} />;
  }
  if (!dekking || !regels) return <LaadRegel>De afleidingsregels zonder regel worden geteld…</LaadRegel>;
  return (
    <section className="space-y-4" aria-label="Afleidingsregels zonder regel" data-regel-markeringen>
      <p className="text-sm text-ink-soft">
        Een formulering die als afleidingsregel is gemarkeerd, krijgt eerst een begrip dat zegt wat ze afleidt
        (“bepalen …”), en daarna de regel met de begrippen als invoer en uitvoer. Hier staan de akkoord bevonden
        markeringen waarop nog geen regel rust. Vraag Lex de regels op te stellen; jij accordeert ze.
      </p>
      {!dekking.volledig && (
        <Melding type="waarschuwing" compact>Niet elke bron kon worden gelezen; markeringen daaruit staan er niet bij.</Melding>
      )}
      {blokken.length === 0 && <Leeg kader>Op elke akkoord bevonden afleidingsregel rust een regel.</Leeg>}
      <MarkeringTermen blokken={blokken} rij={(r) => {
        const uit = open === r.sleutel;
        return (
          <TermRegel key={r.sleutel} rij={r}
            uitklap={{ open: uit, onWissel: () => setOpen(uit ? null : r.sleutel), label: `${r.naam}: de markeringen` }}
            onder={uit ? (
              <div className="border-t border-line px-4 py-3">
                <MarkeringKeuze rij={r} href={(e) => elementPad(e, werkgebiedId)} />
              </div>
            ) : undefined} />
        );
      }} />
    </section>
  );
}
