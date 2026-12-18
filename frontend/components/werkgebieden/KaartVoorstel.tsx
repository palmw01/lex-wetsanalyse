"use client";

import { aantal } from "@/lib/aantal";
import { Uitklap } from "@/components/ui/Uitklap";
import { useState, type ReactNode } from "react";

import { BewerkVoet } from "@/components/ui/Bewerkbaar";
import { bewerkToets } from "@/lib/bewerken";
import { Button } from "@/components/ui/Button";
import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { Input } from "@/components/ui/Field";
import { OordeelKeuze, OordeelLabel } from "@/components/werkgebieden/Voorbeelden";
import { Denkt } from "@/components/ui/Denkt";
import { Melding } from "@/components/ui/Melding";
import {
  VERGELIJKING_LABEL, begripBeeld, duidingTekst, isDefinitie, isInterpretatie, voorbeeldTekst, type Verouderd, type VoorstelBeeld,
} from "@/lib/kaartVoorstel";
import { interpretatiebronZin } from "@/lib/begrippen";
import type { Interpretatiebron, KaartVoorstel, TekstWaarde, VoorbeeldOordeel } from "@/lib/types";

const TINT = {
  groen: "border-l-aandacht-groen-rand bg-aandacht-groen-bg/40",
  geel: "border-l-aandacht-geel-rand bg-aandacht-geel-bg/40",
} as const;

/** Wat *Overnemen* meestuurt: de aangepaste tekst, bij een voorbeeld van een begrip het oordeel, en bij een verouderd
 *  voorstel wat de analist nu zag staan (bewust vervangen). */
export interface Overname { aanpassing?: string; oordeel?: VoorbeeldOordeel; nu_gezien?: string }

/** Een voorstel zoals de kaart het tekent: het beeld (`lib/kaartVoorstel.ts`) en, waar het object meer laat zien dan een
 *  tekst, de eigen weergave (`inhoud`: een bron, gevallen met hun zin en poort, een voorbeeld naast de voorspelling) en
 *  wat erbij hoort (`details`: het oordeel, de duiding). */
export interface KaartWeergave {
  beeld: VoorstelBeeld;
  inhoud?: ReactNode;
  details?: ReactNode;
}

/** Eén voorstel van Lex, onder het blok waar het bij hoort – bij een begrip en bij een regel dezelfde kaart. Niets
 *  gebeurt vanzelf: *Overnemen* zet het in het object (een nieuwe revisie), *Aanpassen* eerst in een eigen veld,
 *  *Afwijzen* vraagt een reden. Is het object veranderd sinds Lex het voorstelde, dan staan toen, nu en het voorstel
 *  naast elkaar en neemt de kaart niets over zonder dat de analist het opnieuw kiest. `v` is een voorstel bij een
 *  begrip, of een `KaartWeergave` van elk object. */
export function KaartVoorstelKaart({ v, verouderd, onbewaard, geaccordeerd, onOvernemen, onAfwijzen }: {
  v: KaartVoorstel | KaartWeergave;
  verouderd: Verouderd | null;
  onbewaard: boolean;
  geaccordeerd: boolean;
  onOvernemen: (extra: Overname) => Promise<boolean>;
  onAfwijzen: (reden: string) => Promise<boolean>;
}) {
  const { beeld: b, inhoud, details } = "beeld" in v ? v : begripKaart(v);
  const [stand, setStand] = useState<Stand>("rust");
  const [tekst, setTekst] = useState(b.tekst);
  const [oordeel, setOordeel] = useState<VoorbeeldOordeel | undefined>(b.oordeel);
  const [reden, setReden] = useState("");
  const [bezig, setBezig] = useState(false);
  const isVerouderd = !!verouderd || b.verouderd;
  // Rust het op een voorstel dat nog open staat, dan gaat er niets het object in tot dat er staat.
  const wacht = b.wacht && !isVerouderd;
  const uit = onbewaard || bezig || wacht;
  // Wat er nu staat, zoals de analist het naast het voorstel ziet; meegestuurd maakt het vervangen bewust.
  const nuTekst = verouderd?.nu ?? b.nu;
  const bewust = isVerouderd ? { nu_gezien: nuTekst } : {};

  async function doe(actie: () => Promise<boolean>) {
    setBezig(true);
    const gelukt = await actie();
    setBezig(false);
    if (gelukt) setStand("rust");
  }
  /** *Aangepast overnemen*: de eigen tekst (en bij een voorbeeld het oordeel), alleen als er iets staat. */
  const overnemenAangepast = () => {
    if (!uit && tekst.trim()) void doe(() => onOvernemen({ ...bewust, aanpassing: tekst.trim(), ...(oordeel ? { oordeel } : {}) }));
  };

  return (
    <section
      aria-label={`Voorstel van Lex: ${b.label}`}
      className={`space-y-2 rounded-kaart border border-line border-l-4 p-3 text-sm ${TINT[b.aandacht]}`}
      data-voorstel={b.id}
    >
      <p className="text-xs font-medium text-ink">
        Voorstel van Lex · <span className="font-normal text-muted">{b.herkomst}</span>
      </p>

      {isVerouderd ? <Vergelijking b={b} verouderd={verouderd} nuTekst={nuTekst} />
        : inhoud ?? <blockquote className="whitespace-pre-line text-ink">{b.tekst}</blockquote>}
      <VoorstelUitleg b={b} details={details} />

      {stand === "aanpassen" && (
        <AanpasVeld b={b} tekst={tekst} setTekst={setTekst} oordeel={oordeel} setOordeel={setOordeel}
          onAnnuleer={() => setStand("rust")} onOvernemen={overnemenAangepast} />
      )}
      {stand === "afwijzen" && (
        <Input value={reden} onChange={(e) => setReden(e.target.value)} placeholder="Waarom niet? (optioneel)"
          aria-label="Reden van afwijzen" autoFocus
          onKeyDown={(e) => {
            // In het formulier van de kaart: Enter mag het object niet opslaan.
            if (e.key === "Enter") { e.preventDefault(); void doe(() => onAfwijzen(reden)); }
            if (e.key === "Escape") { e.preventDefault(); setStand("rust"); }
          }} />
      )}

      {onbewaard && <p className="text-xs text-muted">{b.onbewaardZin}</p>}
      {geaccordeerd && !onbewaard && stand !== "afwijzen" && <p className="text-xs text-muted">{b.geaccordeerdZin}</p>}

      <VoorstelKnoppen stand={stand} setStand={setStand} uit={uit} bezig={bezig} isVerouderd={isVerouderd} tekst={tekst}
        aanpasbaar={b.aanpasbaar}
        onOvernemen={() => void doe(() => onOvernemen(bewust))} onAangepast={overnemenAangepast}
        onAfwijzen={() => void doe(() => onAfwijzen(reden))} />
      {isVerouderd && stand === "rust" && <Melding type="uitleg" compact>{b.tochZin}</Melding>}
    </section>
  );
}

type Stand = "rust" | "aanpassen" | "afwijzen";

/** Is het object intussen veranderd: toen, nu en het voorstel naast elkaar. */
function Vergelijking({ b, verouderd, nuTekst }: { b: VoorstelBeeld; verouderd: Verouderd | null; nuTekst: string }) {
  const leeg = <em>{b.leeg}</em>;
  return (
    <div className="space-y-1.5" aria-label="Vergelijking">
      <p className="text-xs text-aandacht-geel-tekst">{b.verouderdReden}</p>
      <dl className="grid gap-1 text-xs sm:grid-cols-[6rem_minmax(0,1fr)]">
        <dt className="text-muted">Toen</dt>
        <dd className="whitespace-pre-line text-ink">{(verouderd?.toen ?? b.toen) || leeg}</dd>
        <dt className="text-muted">Nu</dt>
        <dd className="whitespace-pre-line text-ink">{nuTekst || leeg}</dd>
        <dt className="text-muted">Voorstel</dt>
        <dd className="whitespace-pre-line text-ink">{b.tekst}</dd>
      </dl>
    </div>
  );
}

/** Waarop het voorstel rust en wat Lex erbij zegt: wat het object zelf toevoegt (`details`), de motivatie, de
 *  fragmenten uit de bron, wat er nog te onderzoeken is en de aandachtspunten. */
function VoorstelUitleg({ b, details }: { b: VoorstelBeeld; details?: ReactNode }) {
  return (<>
      {b.rustOp && (
        <p className="text-xs text-muted" data-rust-op={b.rustOp.id}>
          {b.rustOp.zin}
          {b.rustOp.tekst && <> <span className="text-ink">“{b.rustOp.tekst}”</span></>}
        </p>
      )}
      {details}
      {b.motivatie && <p className="text-xs text-muted">{b.motivatie}</p>}
      {b.fragmenten.length > 0 && (
        <Uitklap samenvatting={<>Rust op {aantal(b.fragmenten.length, "fragment", "fragmenten")} uit de bron</>}>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-ink">
            {b.fragmenten.map((f) => <li key={f.id}>“{f.tekst}”</li>)}
          </ul>
        </Uitklap>
      )}
      {b.onderzoek && <p className="text-xs text-muted">{b.onderzoek}</p>}
      {b.aandachtspunten.length > 0 && (
        <ul className="space-y-0.5 text-xs text-aandacht-geel-tekst" aria-label="Aandachtspunten">
          {b.aandachtspunten.map((a) => <li key={a}>{a}</li>)}
        </ul>
      )}
  </>);
}

// --- Een voorstel bij een begrip ------------------------------------------------------------------------------------

/** De kaart van een voorstel bij een begrip: een interpretatiebron met de passage die Lex las, en bij de andere velden
 *  het oordeel en de uitkomst van een voorbeeld en de duiding. */
export function begripKaart(v: KaartVoorstel): KaartWeergave {
  const w = v.waarde as TekstWaarde;
  return {
    beeld: begripBeeld(v),
    // G12: een interpretatiebron is de bron, wat ze zegt en de letterlijke passage die Lex las; overnemen voegt hem toe.
    inhoud: isInterpretatie(v) ? <BronVoorstel bron={v.waarde.bron} passage={v.waarde.passage} /> : undefined,
    details: <>
      {!isDefinitie(v) && w.oordeel && (
        <p className="flex items-center gap-1.5 text-xs text-muted">
          Verwacht oordeel: <OordeelLabel oordeel={w.oordeel} />
        </p>
      )}
      {!isDefinitie(v) && w.vergelijking && (
        <p className="text-xs text-muted">Uitkomst: {VERGELIJKING_LABEL[w.vergelijking]}</p>
      )}
      {voorbeeldTekst(v) && <p className="text-xs text-muted">{voorbeeldTekst(v)}</p>}
      {duidingTekst(v) && <p className="text-xs text-muted">{duidingTekst(v)}</p>}
    </>,
  };
}

/** Een voorgestelde interpretatiebron: de bron, wat ze zegt en de letterlijke passage die Lex las. Bij een begrip en een
 *  regel dezelfde. */
export function BronVoorstel({ bron, passage }: { bron: Interpretatiebron; passage: string }) {
  return (
    <div className="space-y-1" data-interpretatie-voorstel>
      <p className="text-ink">{interpretatiebronZin(bron)}</p>
      {bron.duiding && <p className="text-xs text-muted">{bron.duiding}</p>}
      {passage && <blockquote className="whitespace-pre-line border-l-2 border-line pl-3 text-ink">“{passage}”</blockquote>}
    </div>
  );
}

// --- De voorstellen bij één blok --------------------------------------------------------------------------------------

/** Wat een object zijn voorstellen laat doen: welke 409 er speelt, en overnemen en afwijzen. */
export interface VoorstelStand<V> {
  verouderd: Verouderd | null;
  overnemen: (v: V, extra: Overname) => Promise<boolean>;
  afwijzen: (v: V, reden: string) => Promise<boolean>;
}

/** De voorstellen van Lex bij één blok, met *Overnemen · Aanpassen · Afwijzen* – bij een begrip en bij een regel. Overnemen
 *  staat uit zolang er iets onbewaard openstaat: er wordt niets stil overschreven. `wat` noemt het blok voor een
 *  schermlezer; `run` zegt of Lex er nog aan werkt of dat het mislukte. Zonder voorstel en zonder run staat er niets. */
export function VanLex<V extends { id: string }>({ voorstellen, wat, stand, onbewaard, geaccordeerd, kaart, run }: {
  voorstellen: readonly V[];
  wat: string;
  stand: VoorstelStand<V>;
  onbewaard: boolean;
  geaccordeerd: boolean;
  kaart: (v: V) => KaartVoorstel | KaartWeergave;
  run?: { soort: "bezig" | "mislukt"; tekst: string } | null;
}) {
  if (!voorstellen.length && !run) return null;
  return (
    <div className="mt-2 space-y-2" aria-label={`Voorstellen van Lex bij ${wat}`}>
      {run && (run.soort === "bezig"
        ? <p className="flex items-center gap-2 text-xs text-muted" data-lex-run="bezig"><Denkt />{run.tekst}</p>
        : <Melding type="waarschuwing" compact data-lex-run="mislukt">{run.tekst}</Melding>)}
      {voorstellen.map((v) => (
        <KaartVoorstelKaart key={v.id} v={kaart(v)} onbewaard={onbewaard} geaccordeerd={geaccordeerd}
          verouderd={stand.verouderd?.voorstelId === v.id ? stand.verouderd : null}
          onOvernemen={(extra) => stand.overnemen(v, extra)} onAfwijzen={(reden) => stand.afwijzen(v, reden)} />
      ))}
    </div>
  );
}

/** Aanpassen: eerst in een eigen veld. Eén manier van bewerken (4 nov 2026): Escape annuleert, Ctrl/⌘+Enter neemt
 *  aangepast over. */
function AanpasVeld({ b, tekst, setTekst, oordeel, setOordeel, onAnnuleer, onOvernemen }: {
  b: VoorstelBeeld; tekst: string; setTekst: (t: string) => void; oordeel?: VoorbeeldOordeel; setOordeel: (o: VoorbeeldOordeel) => void;
  onAnnuleer: () => void; onOvernemen: () => void;
}) {
  return (
        <div className="space-y-2">
          {/* Eén manier van bewerken (4 nov 2026): Escape annuleert, Ctrl/⌘+Enter neemt aangepast over. */}
          <AutoTextarea value={tekst} onChange={(e) => setTekst(e.target.value)} rows={b.aanpasRijen} autoFocus
            aria-label={b.aanpasLabel}
            onKeyDown={(e) => {
              const wat = bewerkToets({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, isComposing: e.nativeEvent.isComposing }, false);
              if (!wat) return;
              e.preventDefault(); e.stopPropagation();
              if (wat === "annuleren") onAnnuleer();
              else onOvernemen();
            }} />
          {b.oordeel !== undefined && (
            <OordeelKeuze waarde={oordeel ?? "wel"} onKies={setOordeel} label="Verwacht oordeel" naam={`oordeel-voorstel-${b.id}`} />
          )}
          {b.aanpasNotitie && tekst.trim() !== b.aanpasNotitie.behalve && (
            <p className="text-xs text-muted">{b.aanpasNotitie.tekst}</p>
          )}
        </div>
  );
}

/** Overnemen, aanpassen of afwijzen; in elke stand de knoppen die erbij horen. */
function VoorstelKnoppen({ stand, setStand, uit, bezig, isVerouderd, tekst, aanpasbaar, onOvernemen, onAangepast, onAfwijzen }: {
  stand: Stand; setStand: (s: Stand) => void; uit: boolean; bezig: boolean; isVerouderd: boolean; tekst: string;
  /** Een waardebereik, gevallen, een bron of een voorbeeld pas je na overnemen aan op het blok, niet als tekst. */
  aanpasbaar: boolean;
  onOvernemen: () => void; onAangepast: () => void; onAfwijzen: () => void;
}) {
  return (
      <div className="flex flex-col gap-1.5 sm:flex-row sm:flex-wrap">
        {stand === "rust" && (
          <>
            <Button type="button" size="sm" className="w-full sm:w-auto" disabled={uit} onClick={onOvernemen}>
              {isVerouderd ? "Toch overnemen" : "Overnemen"}
            </Button>
            {aanpasbaar && (
              <Button type="button" size="sm" variant="secondary" className="w-full sm:w-auto" disabled={uit} onClick={() => setStand("aanpassen")}>
                Aanpassen
              </Button>
            )}
            <Button type="button" size="sm" variant="afwijzen" className="w-full sm:w-auto" disabled={bezig} onClick={() => setStand("afwijzen")}>
              Afwijzen
            </Button>
          </>
        )}
        {stand === "aanpassen" && (
          <div className="w-full">
            <BewerkVoet onAnnuleer={() => setStand("rust")} bezig={bezig} gewijzigd={!uit && !!tekst.trim()} opslaanTekst="Aangepast overnemen"
              onOpslaan={onAangepast} />
          </div>
        )}
        {stand === "afwijzen" && (
          <>
            <Button type="button" size="sm" variant="afwijzen" className="w-full sm:w-auto" disabled={bezig} onClick={onAfwijzen}>
              Afwijzen
            </Button>
            <Button type="button" size="sm" variant="secondary" className="w-full sm:w-auto" onClick={() => setStand("rust")}>Annuleren</Button>
          </>
        )}
      </div>
  );
}
