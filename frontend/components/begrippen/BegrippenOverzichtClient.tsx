"use client";

import { aantal } from "@/lib/aantal";
import { OverzichtRaster, OverzichtSkelet } from "@/components/ui/Pagina";
import { Leeg } from "@/components/ui/Leeg";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Select } from "@/components/ui/Field";
import { Melding } from "@/components/ui/Melding";
import { BegripOverzichtKaart } from "@/components/begrippen/BegripOverzichtKaart";
import { OverzichtBalk } from "@/components/ui/OverzichtBalk";
import { WerkgebiedSchil } from "@/components/werkgebieden/WerkgebiedSchil";
import { foutTekst, lijstWerkgebieden, verwijderBegrip, verwijderGeneriek, zoekBegrippen } from "@/lib/api";
import {
  BEGRIP_KEUZES, filtersUitParams, paramsVan,
  type BegripFilter, type BegripOverzichtRij, type BegrippenOverzicht, type OverzichtFilters,
} from "@/lib/begrippenOverzicht";
import { ALLE, TE_DOEN, apiTellers } from "@/lib/teDoen";
import { metSpoor } from "@/lib/uiSpoor";
import type { WerkgebiedSamenvatting } from "@/lib/types";


const GENERIEK = "__generiek";

/** Het overzicht van de begrippen over alle werkgebieden heen (spoor D, fase F4). Een leesingang:
 *  zoeken op naam, alternatieve term of definitie, filteren op status en werkgebied, en doorklikken
 *  naar het begrip in zijn werkgebied – daar gebeurt het werk. De filters staan in de URL, zodat
 *  terugbladeren en delen werken. */
export function BegrippenOverzichtClient() {
  const router = useRouter();
  const pad = usePathname();
  const zoekParams = useSearchParams();
  const filters = useMemo(() => filtersUitParams(new URLSearchParams(zoekParams.toString())), [zoekParams]);
  const [term, setTerm] = useState(filters.q);
  const [data, setData] = useState<BegrippenOverzicht | null>(null);
  const [werkgebieden, setWerkgebieden] = useState<WerkgebiedSamenvatting[]>([]);
  const [fout, setFout] = useState<string | null>(null);

  function zet(nieuw: OverzichtFilters) {
    const qs = paramsVan(nieuw, "pagina").toString();
    // `replace`: een filter is geen stap in de geschiedenis.
    router.replace(qs ? `${pad}?${qs}` : pad, { scroll: false });
  }

  // Typen zoekt na een korte pauze; elke toetsaanslag een verzoek is onnodig.
  useEffect(() => {
    if (term === filters.q) return;
    const t = setTimeout(() => zet({ ...filters, q: term }), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [term]);

  useEffect(() => {
    let weg = false;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setFout(null);
    zoekBegrippen(paramsVan(filters, "api"))
      .then((d) => { if (!weg) setData(d); })
      .catch((e) => {
        if (weg) return;
        setFout(foutTekst(e, "De begrippen konden niet worden geladen."));
        setData({ resultaten: [], totaal: 0, volgende_offset: null });
      });
    return () => { weg = true; };
  }, [filters]);

  useEffect(() => {
    lijstWerkgebieden().then(setWerkgebieden).catch(() => setWerkgebieden([]));
  }, []);

  /** Echt wissen, zoals een annotatie (`lib/verwijderen.ts`): de rij gaat meteen weg en komt bij een fout
   *  terug. */
  async function verwijder(b: BegripOverzichtRij) {
    const voor = data;
    setData((d) => d && { ...d, resultaten: d.resultaten.filter((x) => x.id !== b.id), totaal: d.totaal - 1 });
    setFout(null);
    try {
      await metSpoor("begrip_verwijderen", () => b.werkgebied_id ? verwijderBegrip(b.werkgebied_id, b.id, b.revisie)
        : verwijderGeneriek(b.id, b.revisie));
    } catch (e) {
      setData(voor);
      setFout(foutTekst(e, "Het begrip is niet verwijderd."));
    }
  }

  const tellers = apiTellers(BEGRIP_KEUZES, data);
  const filters_ = BEGRIP_KEUZES.map((f) => ({ ...f, aantal: tellers[f.waarde] }));

  return (
    <WerkgebiedSchil titel="Begrippen" onFout={setFout}>
      <header className="mb-5">
        <h1 className="font-display text-lg font-semibold text-lint">Begrippen</h1>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          De generieke begrippen en die uit alle werkgebieden. Een begrip is een analyse-uitkomst, geen wettelijke
          definitie; je werkt eraan op zijn pagina.
        </p>
      </header>

      <OverzichtBalk<BegripFilter>
        filters={filters_}
        gekozen={filters.status}
        onKies={(status) => zet({ ...filters, status })}
        filterLabel="Status"
        mijn={filters.mijn}
        onMijn={(mijn) => zet({ ...filters, mijn })}
        extra={
          // Compact, zonder zichtbaar label: met label paste de balk niet meer op één regel naast het zoekveld.
          <Select aria-label="Kader" value={filters.generiek ? GENERIEK : filters.werkgebied} className="w-full sm:w-auto sm:max-w-[12rem]"
            onChange={(e) => zet({ ...filters, generiek: e.target.value === GENERIEK,
              werkgebied: e.target.value === GENERIEK ? "" : e.target.value })}>
            <option value="">Alle kaders</option>
            <option value={GENERIEK}>Generiek</option>
            {werkgebieden.map((w) => <option key={w.id} value={w.id}>{w.naam}</option>)}
          </Select>
        }
        zoekterm={term}
        onZoek={setTerm}
        zoekLabel="Zoeken in begrippen"
        placeholder="Zoek op naam, term of definitie"
      />

      {fout && (
        <Melding type="fout" className="mb-4">
          {fout}
        </Melding>
      )}

      {data === null ? (
        <OverzichtSkelet />
      ) : data.resultaten.length === 0 ? (
        <Leeg kader>
          {filters.status === TE_DOEN && !filters.q
            ? "Niets te doen: geen begrip vraagt herbeoordeling."
            : filters.q || filters.status !== ALLE || filters.werkgebied || filters.generiek || filters.mijn
            ? "Geen begrippen bij deze filters."
            : "Nog geen begrippen. Begrippen ontstaan in een werkgebied."}
        </Leeg>
      ) : (
        <>
          <p className="mb-2 text-xs text-muted" aria-live="polite">
            {aantal(data.totaal, "begrip", "begrippen")}
            {data.resultaten.length < data.totaal ? ` (de eerste ${data.resultaten.length})` : ""}
          </p>
          <OverzichtRaster data-testid="begrippen-overzicht">
            {data.resultaten.map((b) => <BegripOverzichtKaart key={b.id} b={b} onVerwijder={() => verwijder(b)} />)}
          </OverzichtRaster>
        </>
      )}
    </WerkgebiedSchil>
  );
}
