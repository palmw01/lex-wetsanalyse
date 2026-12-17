"use client";

import { aantal } from "@/lib/aantal";
import { Uitklap } from "@/components/ui/Uitklap";
import { useState } from "react";

import { BewerkVoet } from "@/components/ui/Bewerkbaar";
import { bewerkToets } from "@/lib/bewerken";
import { Button } from "@/components/ui/Button";
import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { Input } from "@/components/ui/Field";
import { OordeelKeuze, OordeelLabel } from "@/components/werkgebieden/Voorbeelden";
import { Melding } from "@/components/ui/Melding";
import {
  VERGELIJKING_LABEL, aandachtTekst, duidingTekst, herkomstLabel, isDefinitie, isInterpretatie, isWaardebereik, onderzoekTekst, rustOp,
  verouderdReden,
  voorbeeldTekst, voorstelTekst, type Verouderd,
} from "@/lib/kaartVoorstel";
import { interpretatiebronZin } from "@/lib/begrippen";
import type { KaartVoorstel, TekstWaarde, VoorbeeldOordeel } from "@/lib/types";

const TINT = {
  groen: "border-l-aandacht-groen-rand bg-aandacht-groen-bg/40",
  geel: "border-l-aandacht-geel-rand bg-aandacht-geel-bg/40",
} as const;

/** Eén voorstel van Lex, onder het veld waar het bij hoort. Niets gebeurt vanzelf: *Overnemen* zet het in
 *  het begrip (een nieuwe revisie), *Aanpassen* eerst in een eigen veld, *Afwijzen* vraagt een reden. Is
 *  de definitie veranderd sinds Lex het voorstelde, dan staan toen, nu en het voorstel naast elkaar en
 *  neemt de kaart niets over zonder dat de analist het opnieuw kiest. */
export function KaartVoorstelKaart({ v, verouderd, onbewaard, geaccordeerd, onOvernemen, onAfwijzen }: {
  v: KaartVoorstel;
  verouderd: Verouderd | null;
  onbewaard: boolean;
  geaccordeerd: boolean;
  onOvernemen: (extra: { aanpassing?: string; oordeel?: VoorbeeldOordeel; nu_gezien?: string }) => Promise<boolean>;
  onAfwijzen: (reden: string) => Promise<boolean>;
}) {
  const [stand, setStand] = useState<Stand>("rust");
  const [tekst, setTekst] = useState(voorstelTekst(v));
  const [oordeel, setOordeel] = useState<VoorbeeldOordeel | undefined>((v.waarde as TekstWaarde).oordeel);
  const [reden, setReden] = useState("");
  const [bezig, setBezig] = useState(false);
  const isVerouderd = !!verouderd || !!v.verouderd;
  // B-6: rust het op een voorgestelde definitie die nog open staat, dan gaat er niets het begrip in tot die er staat.
  const wacht = !!v.wacht_op_definitie && !isVerouderd;
  const uit = onbewaard || bezig || wacht;
  // Wat er nu staat, zoals de analist het naast het voorstel ziet; meegestuurd maakt het vervangen bewust.
  const nuTekst = verouderd?.nu ?? v.nu?.definitie ?? "";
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
      aria-label={`Voorstel van Lex: ${(isInterpretatie(v) ? interpretatiebronZin(v.waarde.bron) : voorstelTekst(v)).slice(0, 80)}`}
      className={`space-y-2 rounded-kaart border border-line border-l-4 p-3 text-sm ${TINT[v.aandacht]}`}
      data-voorstel={v.id}
    >
      <p className="text-xs font-medium text-ink">
        Voorstel van Lex · <span className="font-normal text-muted">{herkomstLabel(v)}</span>
      </p>

      <VoorstelTekst v={v} verouderd={verouderd} isVerouderd={isVerouderd} nuTekst={nuTekst} />
      <VoorstelUitleg v={v} />

      {stand === "aanpassen" && (
        <AanpasVeld v={v} tekst={tekst} setTekst={setTekst} oordeel={oordeel} setOordeel={setOordeel}
          onAnnuleer={() => setStand("rust")} onOvernemen={overnemenAangepast} />
      )}
      {stand === "afwijzen" && (
        <Input value={reden} onChange={(e) => setReden(e.target.value)} placeholder="Waarom niet? (optioneel)"
          aria-label="Reden van afwijzen" autoFocus
          onKeyDown={(e) => {
            // In het formulier van de kaart: Enter mag het begrip niet opslaan.
            if (e.key === "Enter") { e.preventDefault(); void doe(() => onAfwijzen(reden)); }
            if (e.key === "Escape") { e.preventDefault(); setStand("rust"); }
          }} />
      )}

      {onbewaard && <p className="text-xs text-muted">Sla eerst je wijzigingen op; overnemen werkt op het bewaarde begrip.</p>}
      {geaccordeerd && !onbewaard && stand !== "afwijzen" && (
        <p className="text-xs text-muted">Het begrip is geaccordeerd; overnemen maakt het weer een concept.</p>
      )}

      <VoorstelKnoppen stand={stand} setStand={setStand} uit={uit} bezig={bezig} isVerouderd={isVerouderd} tekst={tekst}
        aanpasbaar={!isWaardebereik(v)}
        onOvernemen={() => void doe(() => onOvernemen(bewust))} onAangepast={overnemenAangepast}
        onAfwijzen={() => void doe(() => onAfwijzen(reden))} />
      {isVerouderd && stand === "rust" && (
        <Melding type="uitleg" compact>“Toch overnemen” vervangt de definitie die er nu staat door het voorstel.</Melding>
      )}
    </section>
  );
}

type Stand = "rust" | "aanpassen" | "afwijzen";

/** De voorgestelde tekst; is de definitie intussen veranderd, dan toen, nu en het voorstel naast elkaar. */
function VoorstelTekst({ v, verouderd, isVerouderd, nuTekst }: { v: KaartVoorstel; verouderd: Verouderd | null; isVerouderd: boolean; nuTekst: string }) {
  // G12: een interpretatiebron is de bron, wat ze zegt en de letterlijke passage die Lex las; overnemen voegt hem toe.
  if (isInterpretatie(v)) return (
    <div className="space-y-1" data-interpretatie-voorstel>
      <p className="text-ink">{interpretatiebronZin(v.waarde.bron)}</p>
      {v.waarde.bron.duiding && <p className="text-xs text-muted">{v.waarde.bron.duiding}</p>}
      <blockquote className="whitespace-pre-line border-l-2 border-line pl-3 text-ink">“{v.waarde.passage}”</blockquote>
    </div>
  );
  return (
      isVerouderd ? (
        <div className="space-y-1.5" aria-label="Vergelijking">
          <p className="text-xs text-aandacht-geel-tekst">{verouderdReden(v)}</p>
          <dl className="grid gap-1 text-xs sm:grid-cols-[6rem_minmax(0,1fr)]">
            <dt className="text-muted">Toen</dt>
            <dd className="text-ink">{(verouderd?.toen ?? v.basis.definitie) || <em>geen definitie</em>}</dd>
            <dt className="text-muted">Nu</dt>
            <dd className="text-ink">{nuTekst || <em>geen definitie</em>}</dd>
            <dt className="text-muted">Voorstel</dt>
            <dd className="text-ink">{voorstelTekst(v)}</dd>
          </dl>
        </div>
      ) : (
        <blockquote className="whitespace-pre-line text-ink">{voorstelTekst(v)}</blockquote>
      )
  );
}

/** Waarop het voorstel rust en wat Lex erbij zegt: het oordeel en de uitkomst van een voorbeeld, de duiding, de
 *  fragmenten uit de bron, wat er nog te onderzoeken is en de aandachtspunten. */
function VoorstelUitleg({ v }: { v: KaartVoorstel }) {
  const w = v.waarde;
  return (<>
      {rustOp(v) && (
        <p className="text-xs text-muted" data-rust-op={v.basis.voorstel_id}>
          {rustOp(v)}
          {v.basis.definitie && <> <span className="text-ink">“{v.basis.definitie}”</span></>}
        </p>
      )}

      {!isDefinitie(v) && (w as TekstWaarde).oordeel && (
        <p className="flex items-center gap-1.5 text-xs text-muted">
          Verwacht oordeel: <OordeelLabel oordeel={(w as TekstWaarde).oordeel!} />
        </p>
      )}
      {!isDefinitie(v) && (w as TekstWaarde).vergelijking && (
        <p className="text-xs text-muted">Uitkomst: {VERGELIJKING_LABEL[(w as TekstWaarde).vergelijking!]}</p>
      )}
      {voorbeeldTekst(v) && <p className="text-xs text-muted">{voorbeeldTekst(v)}</p>}
      {duidingTekst(v) && <p className="text-xs text-muted">{duidingTekst(v)}</p>}
      {v.motivatie && <p className="text-xs text-muted">{v.motivatie}</p>}
      {w.fragmenten && w.fragmenten.length > 0 && (
        <Uitklap samenvatting={<>Rust op {aantal(w.fragmenten.length, "fragment", "fragmenten")} uit de bron</>}>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-ink">
            {w.fragmenten.map((f) => <li key={f.id}>“{f.tekst}”</li>)}
          </ul>
        </Uitklap>
      )}
      {onderzoekTekst(v) && <p className="text-xs text-muted">{onderzoekTekst(v)}</p>}
      {v.aandachtspunten.length > 0 && (
        <ul className="space-y-0.5 text-xs text-aandacht-geel-tekst" aria-label="Aandachtspunten">
          {v.aandachtspunten.map((a) => <li key={a}>{aandachtTekst(a)}</li>)}
        </ul>
      )}
  </>);
}

/** Aanpassen: eerst in een eigen veld. Eén manier van bewerken (4 nov 2026): Escape annuleert, Ctrl/⌘+Enter neemt
 *  aangepast over. */
function AanpasVeld({ v, tekst, setTekst, oordeel, setOordeel, onAnnuleer, onOvernemen }: {
  v: KaartVoorstel; tekst: string; setTekst: (t: string) => void; oordeel?: VoorbeeldOordeel; setOordeel: (o: VoorbeeldOordeel) => void;
  onAnnuleer: () => void; onOvernemen: () => void;
}) {
  return (
        <div className="space-y-2">
          {/* Eén manier van bewerken (4 nov 2026): Escape annuleert, Ctrl/⌘+Enter neemt aangepast over. */}
          <AutoTextarea value={tekst} onChange={(e) => setTekst(e.target.value)} rows={isDefinitie(v) ? 3 : 2} autoFocus
            aria-label={isDefinitie(v) ? "Aangepaste definitie" : "Aangepaste tekst"}
            onKeyDown={(e) => {
              const wat = bewerkToets({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, isComposing: e.nativeEvent.isComposing }, false);
              if (!wat) return;
              e.preventDefault(); e.stopPropagation();
              if (wat === "annuleren") onAnnuleer();
              else onOvernemen();
            }} />
          {v.veld === "voorbeelden" && (
            <OordeelKeuze waarde={oordeel ?? "wel"} onKies={setOordeel} label="Verwacht oordeel" naam={`oordeel-voorstel-${v.id}`} />
          )}
          {isDefinitie(v) && tekst.trim() !== v.waarde.definitie && (
            <p className="text-xs text-muted">Een aangepaste definitie wordt “geformuleerd”, door de analist.</p>
          )}
        </div>
  );
}

/** Overnemen, aanpassen of afwijzen; in elke stand de knoppen die erbij horen. */
function VoorstelKnoppen({ stand, setStand, uit, bezig, isVerouderd, tekst, aanpasbaar, onOvernemen, onAangepast, onAfwijzen }: {
  stand: Stand; setStand: (s: Stand) => void; uit: boolean; bezig: boolean; isVerouderd: boolean; tekst: string;
  /** Een waardebereik pas je na overnemen aan op de kaart (*Kenmerken*), niet als tekst. */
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
