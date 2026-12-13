/// <reference lib="webworker" />
/** Rekent de layout van één deel buiten de hoofdthread, zodat de werkplek bedienbaar blijft terwijl de hele
 *  kennisgraaf wordt gelegd. Een worker krijgt de delen één voor één (`rekenaar.ts` houdt er een paar naast elkaar aan
 *  en ruimt ze op). */
import { berekenDeel } from "./layout";
import { naarReeksen, uitReeksen } from "./cache";
import type { LayoutBericht, LayoutVerzoek } from "./rekenaar";

const zend = (bericht: LayoutBericht, overdracht: Transferable[] = []) => self.postMessage(bericht, overdracht);

self.onmessage = (e: MessageEvent<LayoutVerzoek>) => {
  // Een gewone worker krijgt alleen berichten van de pagina die hem startte, met een lege `origin`. Een bericht met een
  // andere herkomst is dus niet van ons (CodeQL js/missing-origin-check).
  if (e.origin && e.origin !== self.location.origin) return;
  try {
    const { structuur, vast } = e.data;
    let laatst = -1;
    const pos = berekenDeel(structuur, {
      vast: vast ? uitReeksen(vast.ids, vast.xy) : undefined,
      // Hooguit honderd berichten: elke procent.
      opVoortgang: (f) => {
        const procent = Math.floor(f * 100);
        if (procent !== laatst) zend({ soort: "voortgang", fractie: f });
        laatst = procent;
      },
    });
    const { ids, xy } = naarReeksen(pos);
    zend({ soort: "klaar", ids, xy }, [xy.buffer]);
  } catch (fout) {
    zend({ soort: "fout", reden: fout instanceof Error ? fout.message : String(fout) });
  }
};
