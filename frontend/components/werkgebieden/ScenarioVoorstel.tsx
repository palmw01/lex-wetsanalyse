"use client";

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { LeegWaarde } from "@/components/ui/Leeg";
import { StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Kaart } from "@/components/ui/Pagina";
import { Uitklap } from "@/components/ui/Uitklap";
import { foutTekst, haalScenarioVoorstel } from "@/lib/api";
import {
  EFFECT_LABEL, VOORSTEL_VELDEN, VOORSTEL_VELD_LABEL, metVoorstel, voorstelZin,
  type Scenario, type ScenarioInhoud, type ScenarioVoorstel, type StapDeel, type StapVoorstel, type VoorstelBetrekking,
  type VoorstelGevolg, type VoorstelVeld,
} from "@/lib/scenario";
import { aantal } from "@/lib/aantal";

// Het stapvoorstel uit de relaties (G10e, plan methode-gaten fase 5 §4, deel 5b). De api leidt het af zonder model
// (`api/app/scenario_voorstel.py`); hier staan per stap toen en nu naast elkaar, met *Overnemen* per stap of voor alles.
// Overnemen is de gewone PATCH met de revisie in beeld; wat de jurist invulde, blijft (de api vult alleen lege velden).

function betrekkingTekst(b: VoorstelBetrekking): string {
  return b.tekst || b.verwijzing?.label || b.verwijzing?.id || "";
}

function Voorstelstand({ stand }: { stand?: "vastgesteld" | "voorstel" }) {
  return stand === "voorstel" ? <StatusLabel klein toon="geel" className="ml-2">relatie nog een voorstel</StatusLabel> : null;
}

function Veldinhoud({ deel, veld }: { deel: StapDeel; veld: VoorstelVeld }) {
  if (veld === "rechtsgevolgen") {
    const lijst = deel.rechtsgevolgen as VoorstelGevolg[];
    if (!lijst.length) return <LeegWaarde>Niets.</LeegWaarde>;
    return <ul className="space-y-1">{lijst.map((g, i) => (
      <li key={i} data-voorstel-gevolg={g.effect}>
        <span className="font-medium">{EFFECT_LABEL[g.effect]}</span>: {betrekkingTekst(g.rechtsbetrekking)}
        {g.grondslag && <span className="text-xs text-muted"> · grondslag {g.grondslag.label || "relatie"} {g.grondslag.relatie_id}</span>}
        <Voorstelstand stand={g.relatie?.stand} />
      </li>
    ))}</ul>;
  }
  const lijst = deel[veld];
  if (!lijst.length) return <LeegWaarde>Niets.</LeegWaarde>;
  return <ul className="space-y-1">{lijst.map((b, i) => (
    <li key={i}>{betrekkingTekst(b)}<Voorstelstand stand={b.relatie_stand} /></li>
  ))}</ul>;
}

function stapToon(s: StapVoorstel): { toon: "groen" | "geel" | "rood" | "neutraal"; tekst: string } {
  if (s.over_te_nemen) return { toon: "geel", tekst: "over te nemen" };
  if (s.gaten.length) return { toon: "rood", tekst: aantal(s.gaten.length, "gat", "gaten") };
  if (s.verschillen.length) return { toon: "neutraal", tekst: "wijkt af" };
  return { toon: "groen", tekst: "gelijk" };
}

/** Eén stap: de gaten, de verschillen, en per veld toen naast nu. */
function StapVoorstelBlok({ s, kan, bezig, onNeemOver }: {
  s: StapVoorstel; kan: boolean; bezig: boolean; onNeemOver: () => void;
}) {
  const t = stapToon(s);
  return (
    <Uitklap vorm="regel" open={s.over_te_nemen || undefined} data-voorstel-stap={s.nr}
      samenvatting={<span className="flex flex-wrap items-center gap-2">
        <span className="font-semibold text-ink">{s.nr} {s.gebeurtenis}</span>
        <StatusLabel klein toon={t.toon}>{t.tekst}</StatusLabel>
      </span>}>
      <div className="mt-2 space-y-3 pl-5 text-sm">
        {s.gaten.length > 0 && (
          <Melding type="uitleg" compact data-voorstel-gaten>
            <ul className="space-y-1">{s.gaten.map((g, i) => <li key={i} data-gat={g.code}>{g.reden}</li>)}</ul>
          </Melding>
        )}
        <div className="grid gap-x-4 gap-y-2 sm:grid-cols-[10rem_1fr_1fr]">
          <span aria-hidden className="hidden sm:block" />
          <span className="text-xs font-semibold uppercase tracking-wide text-muted">Nu in het scenario</span>
          <span className="text-xs font-semibold uppercase tracking-wide text-muted">Uit de analyse</span>
          {VOORSTEL_VELDEN.map((veld) => (
            <div key={veld} className="contents" data-voorstel-veld={veld}>
              <span className="text-muted">{VOORSTEL_VELD_LABEL[veld]}</span>
              <div data-voorstel-toen><Veldinhoud deel={s.toen} veld={veld} /></div>
              <div data-voorstel-nu><Veldinhoud deel={s.voorstel} veld={veld} /></div>
            </div>
          ))}
        </div>
        {s.verschillen.length > 0 && (
          <div data-voorstel-verschillen>
            <p className="text-xs text-muted">Wat je invulde, blijft staan. Het verschil:</p>
            <ul className="mt-1 space-y-1">{s.verschillen.map((v, i) => (
              <li key={i} data-verschil={v.soort}>
                {VOORSTEL_VELD_LABEL[v.veld]}: {v.soort === "alleen_voorstel" ? "de analyse noemt" : "alleen in het scenario"} “{v.label}”
              </li>
            ))}</ul>
          </div>
        )}
        {kan && s.over_te_nemen && (
          <ButtonRow>
            <Button size="sm" variant="akkoord" disabled={bezig} onClick={onNeemOver} data-voorstel-overnemen={s.stap_id}>
              Overnemen
            </Button>
          </ButtonRow>
        )}
      </div>
    </Uitklap>
  );
}

/** *Voorstel uit de analyse*: per stap de toestand en de rechtsgevolgen zoals de relaties ze geven, naast wat er staat.
 *  Laadt opnieuw bij elke revisie van het scenario; een voorstel op een oudere revisie neem je niet over. */
export function VoorstelUitAnalyse({ scenario, kan, bewaar }: {
  scenario: Scenario; kan: boolean; bewaar: (inhoud: ScenarioInhoud, gelukt?: string) => Promise<boolean>;
}) {
  const [voorstel, setVoorstel] = useState<ScenarioVoorstel | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  useEffect(() => {
    let levend = true;
    haalScenarioVoorstel(scenario.werkgebied_id, scenario.id)
      .then((v) => { if (levend) { setVoorstel(v); setFout(null); } })
      .catch((e) => levend && setFout(foutTekst(e, "Het voorstel uit de analyse kon niet worden geladen.")));
    return () => { levend = false; };
  }, [scenario.werkgebied_id, scenario.id, scenario.revisie]);

  const actueel = !!voorstel && voorstel.revisie === scenario.revisie;
  const neemOver = useCallback(async (stapIds?: string[]) => {
    if (!voorstel || voorstel.revisie !== scenario.revisie) return;
    setBezig(true);
    try {
      await bewaar(metVoorstel(scenario.inhoud, voorstel, stapIds),
        stapIds ? "Het voorstel voor de stap is overgenomen." : "Het voorstel is overgenomen.");
    } finally {
      setBezig(false);
    }
  }, [voorstel, scenario, bewaar]);

  if (!voorstel) {
    return fout ? <Melding type="waarschuwing" className="mb-4" data-voorstel-fout>{fout}</Melding> : null;
  }
  if (!voorstel.stappen.length) return null;
  const alles = kan && actueel && voorstel.telling.over_te_nemen > 1;
  // Een stap zonder rechtsgevolg: Lex vraagt per gat welke rechtsbetrekking ontstaat (fase 5c), in het gesprek. Dat start je met
  // *Bespreek met Lex* in de kop van het scenario (of *Vraag Lex* in het paneel): *Vul dit scenario aan uit de analyse*.
  return (
    <Kaart titel="Voorstel uit de analyse" data-scenario-voorstel={voorstel.telling.over_te_nemen}
      toelichting="De toestand en de rechtsgevolgen per stap zoals de relaties creëert, wijzigt en beëindigt vanaf het rechtsfeit ze geven, zonder model. Wat je zelf invulde, wordt nooit overschreven."
      acties={alles && (
        <Button size="sm" variant="secondary" disabled={bezig} onClick={() => void neemOver()} data-voorstel-alles>
          Alles overnemen
        </Button>
      )}>
      <p className="mb-3 text-sm text-muted" data-voorstel-zin>{voorstelZin(voorstel.telling)}</p>
      <div className="space-y-2">
        {voorstel.stappen.map((s) => (
          <StapVoorstelBlok key={s.stap_id || s.nr} s={s} kan={kan && actueel} bezig={bezig}
            onNeemOver={() => void neemOver([s.stap_id])} />
        ))}
      </div>
    </Kaart>
  );
}
