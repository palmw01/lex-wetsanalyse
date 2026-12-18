"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { VoorstelKaart } from "@/components/ui/VoorstelKaart";
import { foutTekst, haalRegelVoorstellen, legRegelVoorstelWeg, maakRegelUitVoorstel } from "@/lib/api";
import { invoerTekst, overnameMelding, voorstelReden, voorstelSub, voorstelTitel, type RegelVoorstel } from "@/lib/regelVoorstellen";
import { regelPad } from "@/lib/werkgebiedPaden";

/** De voorstellen van Lex voor een afleidingsregel (ADR-021 §7). Lex legt ze neer, de jurist beslist op het kaartje:
 *  *Regel maken* (de api maakt de regel met het concept van Lex als inhoud, en de regel opent) of *Niet nu*. Een fout
 *  bij het laden laat de regels staan: zonder voorstellen is de tab gewoon de lijst. */
export function useRegelVoorstellen(werkgebiedId: string, aan: boolean) {
  const [voorstellen, setVoorstellen] = useState<RegelVoorstel[]>([]);
  const [fout, setFout] = useState<string | null>(null);

  const laad = useCallback(async () => {
    if (!aan) return;
    try {
      setVoorstellen(await haalRegelVoorstellen(werkgebiedId));
    } catch (e) {
      setFout(foutTekst(e, "De voorstellen van Lex konden niet worden geladen."));
    }
  }, [werkgebiedId, aan]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
  }, [laad]);
  return { voorstellen, fout, setFout, laad };
}

/** Eén voorstel als kaartje in het raster van de regels. */
export function RegelVoorstelKaart({ werkgebiedId, v, onBesloten, onFout }: {
  werkgebiedId: string;
  v: RegelVoorstel;
  onBesloten: () => Promise<void> | void;
  onFout: (tekst: string) => void;
}) {
  const router = useRouter();
  const [bezig, setBezig] = useState(false);

  async function maak() {
    setBezig(true);
    try {
      const o = await maakRegelUitVoorstel(werkgebiedId, v.id);
      const melding = overnameMelding(o);
      if (melding) onFout(melding);
      router.push(regelPad(werkgebiedId, o.regel.id));
    } catch (e) {
      onFout(foutTekst(e, "De regel is niet gemaakt."));
      setBezig(false);
      await onBesloten();
    }
  }

  async function nietNu() {
    setBezig(true);
    try {
      await legRegelVoorstelWeg(werkgebiedId, v.id);
    } catch (e) {
      onFout(foutTekst(e, "Het voorstel is niet weggelegd."));
    }
    setBezig(false);
    await onBesloten();
  }

  return (
    <VoorstelKaart data-regel-voorstel={v.id} titel={voorstelTitel(v)} reden={voorstelReden(v)} sub={voorstelSub(v)}
      acties={<>
        <Button variant="akkoord" size="sm" disabled={bezig || !v.kan_maken} onClick={maak}>Regel maken</Button>
        <Button variant="afwijzen" size="sm" disabled={bezig} onClick={nietNu}>Niet nu</Button>
      </>}>
      {v.waarom && <p className="text-sm text-ink">{v.waarom}</p>}
      {invoerTekst(v) && <p className="text-xs text-muted" data-invoer>Invoer: {invoerTekst(v)}</p>}
      {v.ontbreekt.length > 0 && (
        <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted" data-ontbreekt>
          {v.ontbreekt.map((o) => <li key={o}>{o}</li>)}
        </ul>
      )}
    </VoorstelKaart>
  );
}
