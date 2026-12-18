"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import { Regel, Regels } from "@/components/ui/Lijst";
import { LeegWaarde } from "@/components/ui/Leeg";
import { VolgordeInvoer, nieuweSleutel, type VolgordeRegel } from "@/components/ui/VolgordeInvoer";
import { STAP_SOORT_LABEL } from "@/lib/scenario";
import {
  MAX_SCENARIOSTAPPEN, scenarioActie, scenarioRegel, type IntakeActie, type ScenarioKaartStap, type ScenarioSoort,
  type Vraagkaart,
} from "@/lib/vraagkaart";

/** Een stap in het formulier: de gebeurtenis is de tekst van de regel, moment en soort staan ervoor. */
interface StapRegel extends VolgordeRegel { moment: string; soort: ScenarioSoort }

const SOORTEN: ScenarioSoort[] = ["handeling", "gebeurtenis", "tijdsverloop"];

const naarRegel = (s: ScenarioKaartStap): StapRegel =>
  ({ sleutel: nieuweSleutel(), tekst: s.gebeurtenis, moment: s.moment, soort: s.soort });
const nieuweRegel = (): StapRegel => ({ sleutel: nieuweSleutel(), tekst: "", moment: "", soort: "gebeurtenis" });
const naarStap = (r: StapRegel): ScenarioKaartStap => ({ gebeurtenis: r.tekst, moment: r.moment, soort: r.soort });

/** De stand van het kaartje `scenario` (G10c): de stappen, het rechtssubject, of je aanpast, en bij een variant wat er
 *  anders is. Zonder opzet (geen praktijkvoorbeeld, of Lex weigerde) begin je met aanpassen, met één lege stap. */
export function useScenarioInvoer(kaart: Vraagkaart) {
  const sc = kaart.scenario;
  const [stappen, setStappen] = useState<StapRegel[]>(() =>
    sc?.stappen.length ? sc.stappen.map(naarRegel) : [nieuweRegel()]);
  const [rechtssubject, setRechtssubject] = useState(sc?.rechtssubject ?? { rol: "", naam: "" });
  const [aanpassen, setAanpassen] = useState(!sc?.stappen.length);
  const [afwijking, setAfwijking] = useState(kaart.vooringevuld[0] ?? "");
  const actie: IntakeActie | undefined = sc
    ? scenarioActie(kaart, stappen.map(naarStap), rechtssubject, sc.variant ? afwijking : "")
    : undefined;
  return { stappen, setStappen, rechtssubject, setRechtssubject, aanpassen, setAanpassen, afwijking, setAfwijking, actie };
}

export type ScenarioInvoer = ReturnType<typeof useScenarioInvoer>;

/** Het kaartje `scenario` in de dock: de vragen van Lex (wat het praktijkvoorbeeld niet zegt), de opzet als lijst om
 *  over te nemen, of met *Aanpassen* dezelfde stappen in `VolgordeInvoer` (gebeurtenis, moment en soort, op volgorde).
 *  Bij een variant staan de stappen van het happy scenario ernaast en zeg je wat er anders is. */
export function ScenarioKaartInvoer({ kaart, invoer, uitgeschakeld }: {
  kaart: Vraagkaart; invoer: ScenarioInvoer; uitgeschakeld: boolean;
}) {
  const sc = kaart.scenario;
  if (!sc) return null;
  const { stappen, setStappen, rechtssubject, setRechtssubject, aanpassen, setAanpassen, afwijking, setAfwijking } = invoer;
  return (
    <div className="mt-3 space-y-3" data-scenario-kaart>
      {sc.vragen.length > 0 && (
        <div className="rounded-kaart border border-line px-3 py-2" data-scenario-vragen>
          <p className="text-sm font-medium text-ink">Dit zegt het praktijkvoorbeeld niet</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-muted">
            {sc.vragen.map((v) => <li key={v}>{v}</li>)}
          </ul>
        </div>
      )}
      {sc.variant && sc.happy.length > 0 && (
        <Regels className="text-lees">
          <Regel naam="Happy scenario">
            <ol className="list-decimal space-y-0.5 pl-5 text-muted">{sc.happy.map((h, i) => <li key={`${i}-${h}`}>{h}</li>)}</ol>
          </Regel>
        </Regels>
      )}
      {aanpassen ? (
        <fieldset className="space-y-3" disabled={uitgeschakeld} data-scenario-aanpassen>
          <legend className="sr-only">Stappen van het scenario</legend>
          <VolgordeInvoer regels={stappen} onWijzig={setStappen} nieuw={nieuweRegel} max={MAX_SCENARIOSTAPPEN}
            wat="stap" label={(i) => `Gebeurtenis van stap ${i + 1}`} maxLength={300}
            voor={(r, i) => (
              <span className="flex flex-wrap items-center gap-2">
                <Select aria-label={`Soort van stap ${i + 1}`} value={r.soort} className="h-8 w-auto text-xs"
                  onChange={(e) => setStappen(stappen.map((x, j) => (j === i ? { ...x, soort: e.target.value as ScenarioSoort } : x)))}>
                  {SOORTEN.map((s) => <option key={s} value={s}>{STAP_SOORT_LABEL[s]}</option>)}
                </Select>
                <Input aria-label={`Moment van stap ${i + 1}`} placeholder="Moment (als het voorbeeld het noemt)" value={r.moment}
                  maxLength={300} className="h-8 min-w-0 flex-1 text-xs"
                  onChange={(e) => setStappen(stappen.map((x, j) => (j === i ? { ...x, moment: e.target.value } : x)))} />
              </span>
            )} />
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label="Rol van de persoon">
              <Input value={rechtssubject.rol} maxLength={200} placeholder="bijv. belastingschuldige"
                onChange={(e) => setRechtssubject({ ...rechtssubject, rol: e.target.value })} />
            </Field>
            <Field label="Naam (hypothetisch)">
              <Input value={rechtssubject.naam} maxLength={200}
                onChange={(e) => setRechtssubject({ ...rechtssubject, naam: e.target.value })} />
            </Field>
          </div>
        </fieldset>
      ) : (
        <>
          <Regels className="text-lees">
            <Regel naam="Persoon">
              {[rechtssubject.naam, rechtssubject.rol].filter(Boolean).join(", ") || <LeegWaarde>niet genoemd</LeegWaarde>}
            </Regel>
            <Regel naam="Stappen">
              <ol className="list-decimal space-y-1 pl-5">
                {stappen.map((r) => (
                  <li key={r.sleutel} data-scenario-stap>
                    {scenarioRegel(naarStap(r))}
                    <span className="ml-1.5 text-sm text-muted">· {STAP_SOORT_LABEL[r.soort]}</span>
                  </li>
                ))}
              </ol>
            </Regel>
          </Regels>
          <Button variant="secondary" size="sm" disabled={uitgeschakeld} onClick={() => setAanpassen(true)} data-scenario-aanpas>
            Aanpassen
          </Button>
        </>
      )}
      {sc.variant && (
        <Field label="Wat gaat er anders dan in het happy scenario?">
          <Textarea rows={3} maxLength={2000} value={afwijking} disabled={uitgeschakeld} data-scenario-afwijking
            onChange={(e) => setAfwijking(e.target.value)} />
        </Field>
      )}
    </div>
  );
}
