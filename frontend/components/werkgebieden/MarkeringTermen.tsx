"use client";

import Link from "next/link";
import { useState } from "react";

import { aantal } from "@/lib/aantal";
import { kortCitaat } from "@/lib/begripVoorstellen";
import type { Blok, TermRij } from "@/lib/begrippentabel";
import { bewerkToets } from "@/lib/bewerken";
import { foutTekst } from "@/lib/api";
import { Button } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { BewerkVoet } from "@/components/ui/Bewerkbaar";
import { Input, Select } from "@/components/ui/Field";
import { KlasseLabel } from "@/components/ui/Lijst";
import { Groep, GroepRij } from "@/components/ui/Pagina";

/** De akkoord bevonden markeringen per term en per blok, in de volgorde van de methode (generieke componenten, vraag
 *  gebruiker 17 dec 2026: één weergave voor elke plek waar je markeringen kiest). Drie delen:
 *  - `MarkeringTermen`: de blokken als `Groep`, elke term tekent de plek zelf met
 *  - `TermRegel`: de rij van één term, met een vinkje rechts (ook half: een deel van de markeringen gekozen), het aantal
 *    markeringen, de begrippen die de term al aanduidt en de klasse;
 *  - `MarkeringKeuze`: de markeringen van een term, elk met een vinkje (zo splits je een homoniem), of de ene markering.
 *  Met de handelingen erbij (vraag gebruiker 18 dec 2026: de tab Markeringen van de afleidingsregels in dezelfde vorm als
 *  die van de begrippen):
 *  - `TermHandelingen`: uitgeklapt de markeringen om aan te vinken en daaronder de knoppen, één handeling tegelijk, met
 *    haar stap op de plek van de knoppen (*Begrip maken* · *Koppelen aan begrip* · *Geen begrip*, of *Regel maken* ·
 *    *Koppelen aan regel* · *Geen regel*);
 *  - `TekstStap` en `KeuzeStap`: de stap van een handeling, een naam of reden, of een keuze uit een lijst, met
 *    `BewerkVoet` (Escape annuleert, Enter voert uit, een fout blijft in de stap);
 *  - `SamenMaken`: meer termen aangevinkt, en er één geheel van maken (één begrip, één regel).
 *  Op de pagina Markeringen van het begrippenkader (*Nog zonder begrip*), bij *Passages toevoegen* aan een begrip en op
 *  de tab Markeringen van de afleidingsregels.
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
  /** Zonder vinkje is de rij alleen te lezen en uit te klappen (de afleidingsregels). */
  vink?: { aan: boolean; half?: boolean; onZet: () => void; label: string };
  uitklap?: { open: boolean; onWissel: () => void; label: string };
  onder?: React.ReactNode;
}) {
  return (
    <GroepRij data-term-rij={r.sleutel} uitklap={uitklap}
      eind={vink && <label className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center">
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

export function MarkeringKeuze({ rij: r, gekozen, onZet, href }: {
  rij: TermRij;
  /** Zonder keuze is het een lijst om te lezen, met per markering een link (`href`). */
  gekozen?: ReadonlySet<string>;
  onZet?: (elementId: string) => void;
  href?: (elementId: string) => string;
}) {
  const tekst = (e: TermRij["elementen"][number]) => (
    <span>“{e.tekst}” <span className="text-muted">· {e.klasse}</span>
      {href && <> · <Link href={href(e.element_id)} className="text-lint hover:underline">Open de markering</Link></>}</span>
  );
  if (!onZet || !gekozen) {
    return (
      <ul className="space-y-1.5 text-sm text-ink" aria-label={`Markeringen van “${r.naam}”`}>
        {r.elementen.map((e) => <li key={e.element_id}>{tekst(e)}</li>)}
      </ul>
    );
  }
  if (r.elementen.length === 1) return <p className="text-sm text-ink">{tekst(r.elementen[0])}</p>;
  return (
    <fieldset className="space-y-1.5">
      <legend className="sr-only">Welke markeringen van “{r.naam}”</legend>
      {r.elementen.map((e) => (
        <label key={e.element_id} className="flex items-start gap-2 text-sm text-ink">
          <input type="checkbox" className="mt-1" checked={gekozen.has(e.element_id)} onChange={() => onZet(e.element_id)} />
          {tekst(e)}
        </label>
      ))}
    </fieldset>
  );
}

/** Eén handeling op de markeringen van een term: de knop, en de stap die op zijn plek komt. `ids` zijn de aangevinkte
 *  markeringen; `sluit` brengt de knoppen terug. */
export interface TermHandeling {
  naam: string;
  knop: string;
  /** De eerste handeling, met een gevuld vlak. */
  primair?: boolean;
  /** Onwaar: de knop staat uit (er is bijvoorbeeld geen begrip of regel om aan te koppelen). */
  kan?: boolean;
  stap: (p: { ids: string[]; sluit: () => void }) => React.ReactNode;
}

export function TermHandelingen({ rij: r, handelingen, href }: {
  rij: TermRij;
  handelingen: readonly TermHandeling[];
  /** Per markering een link naar haar annotatie (*Open de markering*). */
  href?: (elementId: string) => string;
}) {
  const [stap, setStap] = useState<string | null>(null);
  const [gekozen, setGekozen] = useState<ReadonlySet<string>>(() => new Set(r.elementen.map((e) => e.element_id)));
  const ids = r.elementen.filter((e) => gekozen.has(e.element_id)).map((e) => e.element_id);
  const actief = handelingen.find((h) => h.naam === stap);
  return (
    <div className="space-y-3 border-t border-line px-4 py-3" data-term-handelingen>
      <MarkeringKeuze rij={r} gekozen={gekozen} href={href} onZet={(e) => setGekozen((g) => {
        const n = new Set(g);
        if (n.has(e)) n.delete(e); else n.add(e);
        return n;
      })} />
      {actief ? actief.stap({ ids, sluit: () => setStap(null) }) : (
        <ButtonRow align="start">
          {handelingen.map((h) => (
            <Button key={h.naam} size="sm" variant={h.primair ? "primary" : "secondary"} disabled={!ids.length || h.kan === false}
              onClick={() => setStap(h.naam)}>{h.knop}</Button>
          ))}
        </ButtonRow>
      )}
    </div>
  );
}

/** Escape annuleert, Enter voert uit: dezelfde toetsen als elk bewerkveld (`lib/bewerken.ts`). */
function stapToetsen(bezig: boolean, kan: boolean, annuleer: () => void, uitvoeren: () => void) {
  return (e: React.KeyboardEvent) => {
    const wat = bewerkToets({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, shiftKey: e.shiftKey,
      isComposing: e.nativeEvent.isComposing }, true);
    if (!wat || bezig) return;
    e.preventDefault();
    e.stopPropagation();
    if (wat === "annuleren") annuleer();
    else if (kan) uitvoeren();
  };
}

/** Wat een stap uitvoert: lukt het, dan doet de aanroeper de rest (opnieuw laden, naar het nieuwe object); mislukt
 *  het, dan staat de fout in de stap en blijft de invoer staan. */
function useUitvoeren() {
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  async function voerUit(actie: () => Promise<unknown>) {
    setBezig(true);
    setFout(null);
    try {
      await actie();
    } catch (e) {
      setFout(foutTekst(e, "Dat is niet gelukt."));
      setBezig(false);
    }
  }
  return { bezig, fout, voerUit, wisFout: () => setFout(null) };
}

/** Een stap met één tekstveld: een naam (verplicht) of een reden (`verplicht={false}`). `geldig` toetst de vorm. */
export function TekstStap({ label, begin = "", placeholder, max = 200, opslaanTekst, verplicht = true, geldig, hint,
  onUitvoeren, onAnnuleer }: {
  label: string;
  begin?: string;
  placeholder?: string;
  max?: number;
  opslaanTekst: string;
  verplicht?: boolean;
  geldig?: (tekst: string) => boolean;
  /** Een regel onder het veld, zolang de tekst niet `geldig` is. */
  hint?: string;
  onUitvoeren: (tekst: string) => Promise<unknown>;
  onAnnuleer: () => void;
}) {
  const [tekst, setTekst] = useState(begin);
  const { bezig, fout, voerUit, wisFout } = useUitvoeren();
  const schoon = tekst.trim();
  const kan = (!verplicht || !!schoon) && (!geldig || geldig(schoon));
  const annuleer = () => { wisFout(); onAnnuleer(); };
  const uitvoeren = () => void voerUit(() => onUitvoeren(schoon));
  return (
    <div>
      <Input value={tekst} onChange={(e) => setTekst(e.target.value)} aria-label={label} placeholder={placeholder} maxLength={max}
        autoFocus onKeyDown={stapToetsen(bezig, kan, annuleer, uitvoeren)} />
      {hint && geldig && !!schoon && !geldig(schoon) && <p className="mt-1 text-xs text-muted">{hint}</p>}
      <BewerkVoet onAnnuleer={annuleer} bezig={bezig} gewijzigd={kan} opslaanTekst={opslaanTekst} fout={fout}
        onOpslaan={uitvoeren} />
    </div>
  );
}

/** Een stap met een keuze uit een lijst (een begrip, een regel), met eventueel iets eronder (`extra`); een functie als
 *  `extra` krijgt de keuze van nu (de soort bij de gekozen uitvoer). */
export function KeuzeStap({ label, leeg, opties, extra, opslaanTekst, onUitvoeren, onAnnuleer }: {
  label: string;
  leeg: string;
  opties: readonly { id: string; naam: string }[];
  extra?: React.ReactNode | ((keuze: string) => React.ReactNode);
  opslaanTekst: string;
  onUitvoeren: (id: string, naam: string) => Promise<unknown>;
  onAnnuleer: () => void;
}) {
  const [keuze, setKeuze] = useState("");
  const { bezig, fout, voerUit, wisFout } = useUitvoeren();
  const annuleer = () => { wisFout(); onAnnuleer(); };
  const naam = opties.find((o) => o.id === keuze)?.naam ?? "";
  return (
    <div className="space-y-2">
      <Select value={keuze} onChange={(e) => setKeuze(e.target.value)} aria-label={label} autoFocus
        onKeyDown={(e) => { if (e.key === "Escape") stapToetsen(bezig, false, annuleer, () => undefined)(e); }}>
        <option value="">{leeg}</option>
        {opties.map((o) => <option key={o.id} value={o.id}>{o.naam}</option>)}
      </Select>
      {typeof extra === "function" ? extra(keuze) : extra}
      <BewerkVoet onAnnuleer={annuleer} bezig={bezig} gewijzigd={!!keuze} opslaanTekst={opslaanTekst} fout={fout}
        onOpslaan={() => void voerUit(() => onUitvoeren(keuze, naam))} />
    </div>
  );
}

/** Meer termen aangevinkt: hoeveel, en er één geheel van maken (*Eén begrip maken*, *Eén regel maken*) of de keuze wissen.
 *  Geef het een `key` die de keuze volgt: kies je andere termen, dan begint de voorgestelde naam opnieuw. */
export function SamenMaken({ aantalTermen, aantalMarkeringen, knop, stap, onWis, ...rest }: {
  aantalTermen: number;
  aantalMarkeringen: number;
  knop: string;
  stap: (sluit: () => void) => React.ReactNode;
  onWis: () => void;
} & Record<`data-${string}`, string | boolean>) {
  const [maken, setMaken] = useState(false);
  return (
    <div className="space-y-2 rounded-kaart border border-line bg-paper px-4 py-3 shadow-zacht" {...rest}>
      <p className="text-sm text-ink">
        {aantal(aantalTermen, "term", "termen")} gekozen, {aantal(aantalMarkeringen, "markering", "markeringen")}.
      </p>
      {maken ? stap(() => setMaken(false)) : (
        <ButtonRow align="start">
          <Button size="sm" onClick={() => setMaken(true)}>{knop}</Button>
          <Button size="sm" variant="secondary" onClick={onWis}>Keuze wissen</Button>
        </ButtonRow>
      )}
    </div>
  );
}
