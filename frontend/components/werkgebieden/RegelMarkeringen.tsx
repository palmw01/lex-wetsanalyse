"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Select } from "@/components/ui/Field";
import { LaadRegel, LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { Melding } from "@/components/ui/Melding";
import {
  KeuzeStap, MarkeringTermen, SamenMaken, TekstStap, TermHandelingen, TermRegel,
} from "@/components/werkgebieden/MarkeringTermen";
import { foutTekst, haalDekking, haalRegel, koppelRegelPassages, lijstBegrippen, maakRegel, zetBuitenBehandeling } from "@/lib/api";
import { perBlok, samenGekozen, termenZonderRegel, type TermRij } from "@/lib/begrippentabel";
import { REGEL_SOORT_LABEL, begripBereiken, soortVoorUitvoer, type Regel, type RegelSoort } from "@/lib/regels";
import type { BegripSamenvatting, Dekking } from "@/lib/types";
import { useRegelKeten } from "@/lib/useRegel";
import { isRevisieConflict } from "@/lib/werkgebied";
import { elementPad, regelPad } from "@/lib/werkgebiedPaden";

/** De tab *Markeringen* van de afleidingsregels (vraag gebruiker 17 en 18 dec 2026, in de vorm van de tab van het
 *  begrippenkader): de akkoord bevonden afleidingsregel-markeringen waarop nog geen regel rust (`termenZonderRegel`), per
 *  term, met dezelfde rijen en handelingen (`MarkeringTermen`, `TermHandelingen`). Per term:
 *  - *Regel maken* (ADR-021 bijlage A): de jurist kiest de uitvoer, en eventueel de soort (die volgt het waardebereik van
 *    de uitvoer, `soortVoorUitvoer`; leeg stelt de api hem voor). De regel rust op de gekozen markeringen en opent;
 *  - *Koppelen aan regel*: de markeringen als passages van een regel die er al is (*Eén regel per uitvoer*: een tweede
 *    formulering voor dezelfde uitvoer is een geval van die regel);
 *  - *Geen regel*: buiten behandeling, met een optionele reden (het terughalen staat bij Begrippen › Markeringen, onder
 *    *Geen begrip*).
 *  Vink je meer termen aan, dan maak je er met *Eén regel maken* één regel van. */
export function RegelMarkeringen({ werkgebiedId }: { werkgebiedId: string }) {
  const { regels, fout: regelFout, laad: laadRegels } = useRegelKeten(werkgebiedId);
  const [dekking, setDekking] = useState<Dekking | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [gekozen, setGekozen] = useState<ReadonlySet<string>>(() => new Set());
  const [gemeld, setGemeld] = useState<string | null>(null);
  const [begrippen, setBegrippen] = useState<BegripSamenvatting[]>([]);
  const blok = useRef<HTMLElement>(null);
  const router = useRouter();
  // De uitvoer kiest de jurist uit de begrippen van het werkgebied; laden mislukt stil (de keuze is dan leeg).
  useEffect(() => {
    let levend = true;
    lijstBegrippen(werkgebiedId).then((l) => levend && setBegrippen(l.begrippen)).catch(() => undefined);
    return () => { levend = false; };
  }, [werkgebiedId]);
  const laad = useCallback(() => {
    setFout(null);
    haalDekking(werkgebiedId).then(setDekking, (e) => setFout(foutTekst(e, "De markeringen konden niet worden geladen.")));
  }, [werkgebiedId]);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { laad(); }, [laad]);
  const termen = useMemo(() => (dekking && regels ? termenZonderRegel(dekking, regels) : []), [dekking, regels]);
  const blokken = useMemo(() => perBlok(termen), [termen]);
  const doelen = useMemo(() => (regels ?? []).filter((r) => r.status !== "afgewezen" && r.status !== "vervangen")
    .map((r) => ({ id: r.id, naam: r.naam }))
    .sort((a, b) => a.naam.localeCompare(b.naam, "nl")), [regels]);

  if (fout || regelFout) {
    return <LaadStand wat="De lijst met markeringen" fout={fout ?? regelFout} onOpnieuw={() => { laad(); laadRegels(); }} />;
  }
  if (!dekking || !regels) return <LaadRegel>De afleidingsregels zonder regel worden geteld…</LaadRegel>;

  const klaar = (tekst: string) => {
    setOpen(null);
    setGekozen(new Set());
    laad();
    laadRegels();
    setGemeld(tekst);
    blok.current?.focus();
  };
  const maakStap = (ids: string[], sluit: () => void) => (
    <RegelMakenStap begrippen={begrippen} onAnnuleer={sluit} onMaak={async (uitvoer, soort) => {
      const regel = await maakRegel(werkgebiedId, { uitvoer_begrip_id: uitvoer, ...(soort ? { soort } : {}), element_ids: ids });
      router.push(regelPad(werkgebiedId, regel.id));
    }} />
  );
  const samen = samenGekozen(termen, gekozen);

  return (
    <section ref={blok} tabIndex={-1} className="space-y-4 outline-none" aria-label="Afleidingsregels zonder regel"
      data-regel-markeringen>
      <p className="text-sm text-ink-soft">
        Hier staan de akkoord bevonden afleidingsregel-markeringen waarop nog geen regel rust. Maak er een regel van
        (je kiest wat hij bepaalt), koppel ze aan een regel die er al is, of vink meer termen aan voor één regel.
      </p>
      {gemeld && (
        <Melding type="bevestiging" compact data-regel-gemeld="">{gemeld}</Melding>
      )}
      {!dekking.volledig && (
        <Melding type="waarschuwing" compact>Niet elke bron kon worden gelezen; markeringen daaruit staan er niet bij.</Melding>
      )}
      {blokken.length === 0 && <Leeg kader>Op elke akkoord bevonden afleidingsregel rust een regel.</Leeg>}
      {gekozen.size > 1 && (
        <SamenMaken key={[...gekozen].sort((a, b) => a.localeCompare(b)).join("\u0000")} data-samen-een-regel
          aantalTermen={gekozen.size} aantalMarkeringen={samen.elementIds.length} knop="Eén regel maken"
          onWis={() => setGekozen(new Set())} stap={(sluit) => maakStap(samen.elementIds, sluit)} />
      )}
      <MarkeringTermen blokken={blokken} rij={(r) => {
        const uit = open === r.sleutel;
        return (
          <TermRegel key={r.sleutel} rij={r}
            uitklap={{ open: uit, onWissel: () => setOpen(uit ? null : r.sleutel), label: `${r.naam}: markeringen en handelingen` }}
            vink={{ aan: gekozen.has(r.sleutel), label: `Kies de term “${r.naam}” voor één regel`, onZet: () => setGekozen((g) => {
              const n = new Set(g);
              if (n.has(r.sleutel)) n.delete(r.sleutel); else n.add(r.sleutel);
              return n;
            }) }}
            onder={uit ? <RegelHandelingen werkgebiedId={werkgebiedId} rij={r} doelen={doelen} maakStap={maakStap}
              onKlaar={klaar} /> : undefined} />
        );
      }} />
    </section>
  );
}

function RegelHandelingen({ werkgebiedId, rij: r, doelen, maakStap, onKlaar }: {
  werkgebiedId: string;
  rij: TermRij;
  doelen: readonly { id: string; naam: string }[];
  maakStap: (ids: string[], sluit: () => void) => React.ReactNode;
  onKlaar: (tekst: string) => void;
}) {
  return (
    <TermHandelingen rij={r} href={(e) => elementPad(e, werkgebiedId)} handelingen={[
      { naam: "maken", knop: "Regel maken", primair: true, stap: ({ ids, sluit }) => maakStap(ids, sluit) },
      { naam: "koppelen", knop: "Koppelen aan regel", kan: doelen.length > 0, stap: ({ ids, sluit }) => (
        <KeuzeStap label="Regel" leeg="Kies een regel…" opties={doelen} opslaanTekst="Koppelen" onAnnuleer={sluit}
          onUitvoeren={async (regelId, naam) => {
            await koppelAanRegel(werkgebiedId, regelId, ids);
            onKlaar(`Gekoppeld aan de regel “${naam}”.`);
          }} />
      ) },
      { naam: "geen", knop: "Geen regel", stap: ({ ids, sluit }) => (
        <TekstStap label="Reden voor geen regel" placeholder="Waarom deze markering geen regel nodig heeft (optioneel)"
          max={2000} verplicht={false} opslaanTekst="Geen regel" onAnnuleer={sluit}
          onUitvoeren={async (reden) => {
            await zetBuitenBehandeling(werkgebiedId, { element_ids: ids, reden });
            onKlaar(`“${r.naam}” heeft geen regel. Terughalen kan bij Begrippen › Markeringen, onder Geen begrip.`);
          }} />
      ) },
    ]} />
  );
}

/** *Regel maken*: de uitvoer (een begrip van het werkgebied) en de soort. Kies je een uitvoer, dan staat de soort die bij
 *  zijn waardebereik past er al (`soortVoorUitvoer`); de jurist mag hem wijzigen, en leeg laat de api hem voorstellen. */
function RegelMakenStap({ begrippen, onMaak, onAnnuleer }: {
  begrippen: readonly BegripSamenvatting[];
  onMaak: (uitvoer: string, soort: RegelSoort | null) => Promise<unknown>;
  onAnnuleer: () => void;
}) {
  const bereiken = useMemo(() => begripBereiken(null, begrippen), [begrippen]);
  // De soort hoort bij de uitvoer waarvoor hij gekozen is; een andere uitvoer begint weer bij het voorstel.
  const [soort, setSoort] = useState<{ voor: string; soort: RegelSoort | "" } | null>(null);
  const soortBij = (uitvoer: string): RegelSoort | "" =>
    soort?.voor === uitvoer ? soort.soort : soortVoorUitvoer(bereiken.get(uitvoer)) ?? "";
  const opties = begrippen.filter((b) => b.status !== "vervangen")
    .map((b) => ({ id: b.id, naam: b.inhoud.naam })).sort((a, b) => a.naam.localeCompare(b.naam, "nl"));
  return (
    <KeuzeStap label="Uitvoer van de regel" leeg="Kies wat de regel bepaalt…" opties={opties} opslaanTekst="Regel maken"
      onAnnuleer={onAnnuleer} onUitvoeren={(uitvoer) => onMaak(uitvoer, soortBij(uitvoer) || null)}
      extra={(uitvoer) => (
        <Select aria-label="Soort regel" value={soortBij(uitvoer)} disabled={!uitvoer}
          onChange={(e) => setSoort({ voor: uitvoer, soort: e.target.value as RegelSoort | "" })}>
          <option value="">Soort: laat de api voorstellen</option>
          {Object.entries(REGEL_SOORT_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </Select>
      )} />
  );
}

/** De markeringen als passages van een regel, met de revisie van nu; één keer opnieuw als iemand de regel intussen
 *  wijzigde (zoals `koppelAan` bij een begrip). */
async function koppelAanRegel(werkgebiedId: string, regelId: string, ids: string[]): Promise<Regel> {
  for (let poging = 0; ; poging++) {
    const huidig = await haalRegel(werkgebiedId, regelId);
    try {
      return await koppelRegelPassages(werkgebiedId, regelId, huidig.revisie, ids);
    } catch (e) {
      if (poging > 0 || !isRevisieConflict(e)) throw e;
    }
  }
}
