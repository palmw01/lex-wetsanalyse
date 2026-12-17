"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input, Select } from "@/components/ui/Field";
import { LeegWaarde } from "@/components/ui/Leeg";
import { Lijst, LijstRij, Regel as Veld, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Kaart } from "@/components/ui/Pagina";
import { useHandeling } from "@/lib/useHandeling";
import { haalScenarioControle, koppelStapDeelvragen, wijzigDeelvraag, wijzigScenario } from "@/lib/api";
import { splits } from "@/lib/deelvragen";
import {
  signalenVoor, stapDeelvragenNa, stapKeuzes, stapLabel,
  type Scenario, type ScenarioControle, type Stap,
} from "@/lib/scenario";
import type { Deelvraag, Werkgebied } from "@/lib/types";
import { deelvraagPad, scenarioPad } from "@/lib/werkgebiedPaden";

// Stap ↔ deelvraag en de controle van 1e (G10d, plan methode-gaten fase 2c). Koppelen gaat van twee kanten: hier bij de
// stap (en in het signaalblok), en bij de deelvragen. De api telt; de werkplek toont wat de controle zegt.

/** Wat de koppeling nodig heeft van het werkgebied: de deelvragen om uit te kiezen en de revisie voor een uitzondering. */
export type KoppelWerkgebied = Pick<Werkgebied, "id" | "naam" | "revisie" | "deelvragen">;

/** De controle van 1e, opnieuw bij elke `sleutel` of `laad`. Faalt stil: `null` is "niet te zeggen", nooit "in orde". */
export function useScenarioControle(werkgebiedId: string | undefined, sleutel: unknown = 0) {
  const [controle, setControle] = useState<ScenarioControle | null>(null);
  const [lading, setLading] = useState(0);
  useEffect(() => {
    if (!werkgebiedId) return;
    let levend = true;
    void haalScenarioControle(werkgebiedId).then((c) => { if (levend) setControle(c); });
    return () => { levend = false; };
  }, [werkgebiedId, sleutel, lading]);
  return { controle, laad: useCallback(() => setLading((n) => n + 1), []) };
}

/** Voor de stappen van één scenario: de deelvragen om uit te kiezen en wat er na een koppeling opnieuw moet. */
interface StapKoppeling { wg: KoppelWerkgebied; scenarioId: string; kan: boolean; naWijziging: () => void }
export const StapKoppelingContext = createContext<StapKoppeling | null>(null);

/** De regel *Deelvragen* bij een stap: de gekoppelde deelvragen met *Losmaken*, en een keuze uit de actieve deelvragen.
 *  Zonder werkgebied in beeld (een oude versie) alleen de lijst. */
export function StapDeelvragen({ stap }: { stap: Stap }) {
  const k = useContext(StapKoppelingContext);
  const { bezig, fout, doe } = useHandeling(k?.naWijziging ?? noop);
  if (!k || !stap.id) return null;
  const actief = splits(k.wg.deelvragen).actief;
  const nr = new Map(actief.map((d, i) => [d.id, i + 1]));
  const gekoppeld = (stap.deelvragen ?? []).map((id) => actief.find((d) => d.id === id)).filter(Boolean) as Deelvraag[];
  const vrij = actief.filter((d) => !(stap.deelvragen ?? []).includes(d.id));
  const stapId = stap.id;
  const zet = (deelvraagId: string, aan: boolean) => doe(() =>
    koppelStapDeelvragen(k.wg.id, k.scenarioId, stapId, stapDeelvragenNa(stap.deelvragen, deelvraagId, aan)));
  return (
    <Veld naam="Deelvragen" data-stap-deelvragen={stapId}>
      {gekoppeld.length ? (
        <Lijst label={`Deelvragen bij stap ${stap.nr ?? ""}`.trim()} className="-my-1.5">
          {gekoppeld.map((d) => (
            <LijstRij key={d.id} className="py-1.5" voor={`${nr.get(d.id)}.`} data-stap-deelvraag={d.id}
              titel={<Link href={deelvraagPad(k.wg.id, d.id)} className="focus-ring rounded text-ink hover:text-lint hover:underline">{d.vraag}</Link>}
              status={k.kan && (
                <Button size="sm" variant="secondary" disabled={bezig} onClick={() => void zet(d.id, false)}
                  aria-label={`Deelvraag ${nr.get(d.id)} losmaken van stap ${stap.nr ?? ""}`.trim()} data-stap-losmaken={d.id}>
                  Losmaken
                </Button>
              )} />
          ))}
        </Lijst>
      ) : <LeegWaarde>Nog aan geen deelvraag gekoppeld.</LeegWaarde>}
      {k.kan && vrij.length > 0 && (
        <Select className="mt-2 sm:w-80" value="" disabled={bezig} data-stap-koppel={stapId}
          aria-label={`Koppel een deelvraag aan stap ${stap.nr ?? ""}`.trim()}
          onChange={(e) => e.target.value && void zet(e.target.value, true)}>
          <option value="">Koppel een deelvraag…</option>
          {vrij.map((d) => <option key={d.id} value={d.id}>{`${nr.get(d.id)}. ${d.vraag}`}</option>)}
        </Select>
      )}
      {fout && <Melding type="fout" compact className="mt-2">{fout}</Melding>}
    </Veld>
  );
}

const noop = () => undefined;

/** Het signaalblok van 1e: alleen als er iets te melden is. Per signaal de handeling die het oplost: koppelen, een
 *  gemotiveerde uitzondering (*buiten het werkgebied*, *buiten het scenario*), of een scenario toevoegen in het gesprek.
 *  Op een scenariopagina (`scenarioId`) alleen de stappen van dat scenario; de deelvragen zonder gebeurtenis gelden
 *  overal. */
export function ScenarioSignalen({ wg, controle, scenarios, scenarioId, kan = true, naWijziging }: {
  wg: KoppelWerkgebied;
  controle: ScenarioControle | null;
  scenarios: Scenario[] | null | undefined;
  scenarioId?: string;
  kan?: boolean;
  naWijziging: () => void;
}) {
  const { bezig, fout, doe } = useHandeling(naWijziging);
  const s = signalenVoor(controle, scenarioId);
  if (!s || s.aantal === 0) return null;
  const actief = splits(wg.deelvragen).actief;
  const nr = new Map(actief.map((d, i) => [d.id, i + 1]));
  const keuzes = stapKeuzes(scenarios);
  const kanKoppelen = kan && keuzes.length > 0;
  return (
    <Kaart titel="Nog niet verbonden" telling={s.aantal} className="mb-4" data-scenario-signalen
      aria-label="Signalen van de controle op deelvragen en gebeurtenissen"
      toelichting="Elke deelvraag hoort bij een gebeurtenis in een scenario, en elke gebeurtenis bij een deelvraag, tenzij je motiveert waarom niet.">
      <Lijst label="Signalen">
        {s.zonderHappy && (
          <LijstRij data-signaal="zonder-happy" titel="Er is nog geen happy scenario."
            meta="Het gangbare pad door de regels; de andere scenario's zijn varianten daarvan. Lex stelt het op met Bespreek met Lex."
            status={<StatusLabel toon="geel" klein>geen happy scenario</StatusLabel>} />
        )}
        {s.deelvragen.map((d) => (
          <LijstRij key={d.id} data-signaal="deelvraag" data-signaal-id={d.id}
            voor={nr.has(d.id) ? `${nr.get(d.id)}.` : undefined}
            titel={<Link href={deelvraagPad(wg.id, d.id)} className="focus-ring rounded text-ink hover:text-lint hover:underline">{d.vraag}</Link>}
            meta={d.stap_verdwenen ? "Haar stap staat niet meer in een scenario." : "Hangt aan geen gebeurtenis."}
            status={<StatusLabel toon="geel" klein>zonder gebeurtenis</StatusLabel>}
            acties={kan && (
              <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
                {kanKoppelen && (
                  <Select className="sm:w-72" value="" disabled={bezig} aria-label={`Koppel “${d.vraag}” aan een stap`}
                    data-signaal-koppel={d.id}
                    onChange={(e) => {
                      const st = keuzes.find((x) => x.id === e.target.value);
                      if (st) void doe(() => koppelStapDeelvragen(wg.id, st.scenario_id, st.id, stapDeelvragenNa(st.deelvragen, d.id, true)));
                    }}>
                    <option value="">Koppel aan een stap…</option>
                    {keuzes.map((st) => <option key={st.id} value={st.id}>{stapLabel(st)}</option>)}
                  </Select>
                )}
                <RedenKnop tekst="Buiten het scenario…" wat={`deelvraag ${nr.get(d.id) ?? ""}`.trim()} bezig={bezig}
                  data-signaal-buiten={d.id}
                  onReden={(reden) => doe(() => wijzigDeelvraag(wg.id, d.id, { buiten_scenario: reden || BUITEN_SCENARIO_STANDAARD }, wg.revisie))} />
              </div>
            )} />
        ))}
        {s.stappen.map((st) => {
          const sc = (scenarios ?? []).find((x) => x.id === st.scenario_id);
          return (
            <LijstRij key={st.id} data-signaal="stap" data-signaal-id={st.id}
              titel={<Link href={`${scenarioId ? "" : scenarioPad(wg.id, st.scenario_id)}#stap-${st.id}`}
                className="focus-ring rounded text-ink hover:text-lint hover:underline">{stapLabel(st)}</Link>}
              meta={sc && !scenarioId ? `${sc.sid} ${sc.naam}` : "Hangt aan geen deelvraag."}
              status={<StatusLabel toon="geel" klein>zonder deelvraag</StatusLabel>}
              acties={kan && (
                <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
                  {actief.length > 0 && (
                    <Select className="sm:w-72" value="" disabled={bezig} aria-label={`Koppel een deelvraag aan stap ${st.nr}`}
                      data-signaal-koppel={st.id}
                      onChange={(e) => e.target.value && void doe(() => koppelStapDeelvragen(wg.id, st.scenario_id, st.id, [e.target.value]))}>
                      <option value="">Koppel een deelvraag…</option>
                      {actief.map((d) => <option key={d.id} value={d.id}>{`${nr.get(d.id)}. ${d.vraag}`}</option>)}
                    </Select>
                  )}
                  {sc && (
                    <RedenKnop tekst="Buiten het werkgebied…" wat={`stap ${st.nr}`} bezig={bezig} data-signaal-buiten={st.id}
                      onReden={(reden) => doe(() => wijzigScenario(wg.id, sc.id, sc.revisie, {
                        ...sc.inhoud,
                        stappen: sc.inhoud.stappen.map((x) => (x.id === st.id ? { ...x, buiten_werkgebied: { reden } } : x)),
                      }))} />
                  )}
                </div>
              )} />
          );
        })}
      </Lijst>
      {fout && <Melding type="fout" compact className="mt-2" data-signaal-fout>{fout}</Melding>}
    </Kaart>
  );
}

/** Een uitzondering: de knop opent een veld voor een optionele reden. */
/** De markering *buiten het scenario* is de tekst zelf; zonder reden staat deze zin er. */
export const BUITEN_SCENARIO_STANDAARD = "valt buiten het scenario";

export function RedenKnop({ tekst, wat, bezig, onReden, ...data }: {
  tekst: string; wat: string; bezig: boolean; onReden: (reden: string) => Promise<boolean>;
} & Record<`data-${string}`, string>) {
  const [open, setOpen] = useState(false);
  const [reden, setReden] = useState("");
  if (!open) return <Button size="sm" variant="secondary" disabled={bezig} onClick={() => setOpen(true)} {...data}>{tekst}</Button>;
  const bewaar = async () => { if (await onReden(reden.trim())) { setOpen(false); setReden(""); } };
  return (
    <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); void bewaar(); }}>
      <Input autoFocus value={reden} onChange={(e) => setReden(e.target.value)} placeholder="Waarom? (optioneel)"
        aria-label={`Reden voor ${wat}`} className="sm:w-64" data-reden-veld
        onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setOpen(false); } }} />
      <Button size="sm" type="submit" disabled={bezig} data-reden-bewaar>Opslaan</Button>
      <Button size="sm" variant="secondary" type="button" onClick={() => setOpen(false)}>Annuleren</Button>
    </form>
  );
}

