"use client";

import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { StandLabel } from "@/components/ui/Lijst";
import { Kaart, ObjectRij, ObjectRijen } from "@/components/ui/Pagina";
import { aantal } from "@/lib/aantal";
import { scenarioSoort, type Scenario } from "@/lib/scenario";
import { useScenarios } from "@/lib/useScenario";
import { ScenarioSignalen, useScenarioControle, type KoppelWerkgebied } from "@/components/werkgebieden/ScenarioKoppeling";
import { scenarioPad } from "@/lib/werkgebiedPaden";

/** De juridische scenario's van een werkgebied (G10b): het happy scenario eerst, dan de varianten van gangbaar naar
 *  zeldzaam. Een rij opent het scenario. Eén inhoud voor de artefactpagina en het paneel naast het gesprek. */
export function ScenarioLijst({ werkgebiedId, onOpen, opname, wg, onGewijzigd }: {
  werkgebiedId: string;
  /** Naast het gesprek: een scenario opent in hetzelfde paneel in plaats van op zijn pagina. */
  onOpen?: (s: Scenario) => void;
  opname?: Scenario[];
  /** Op de pagina: het werkgebied, voor het signaalblok van 1e (G10d) boven de lijst, met de handelingen erin. */
  wg?: KoppelWerkgebied;
  /** Na een handeling in het signaalblok: het werkgebied opnieuw laden. */
  onGewijzigd?: () => void;
}) {
  const { scenarios, fout, laad } = useScenarios(werkgebiedId, opname);
  const { controle, laad: laadControle } = useScenarioControle(wg && !opname ? werkgebiedId : undefined, wg?.revisie);
  const naWijziging = () => { laad(); laadControle(); onGewijzigd?.(); };
  if (!scenarios) return <LaadStand wat="De scenario's" fout={fout} onOpnieuw={laad} skelet="rijen" />;
  return (<>
    {wg && <ScenarioSignalen wg={wg} controle={controle} scenarios={scenarios} naWijziging={naWijziging} />}
    <Kaart titel="Scenario's" telling={scenarios.length} data-scenario-lijst
      toelichting="Het happy scenario eerst, dan de varianten van gangbaar naar zeldzaam.">
      {scenarios.length ? (
        <ObjectRijen label="Juridische scenario's">
          {scenarios.map((s) => {
            const persoon = s.inhoud.rechtssubject.rol;
            const buiten = s.inhoud.stappen.filter((x) => x.buiten_werkgebied).length;
            const sub = [scenarioSoort(s), persoon, aantal(s.inhoud.stappen.length, "stap", "stappen"),
              buiten ? `${buiten} buiten het werkgebied` : ""].filter(Boolean).join(" · ");
            return (
              <ObjectRij key={s.id} data-scenario-rij={s.sid} href={scenarioPad(werkgebiedId, s.id)} onKies={onOpen && (() => onOpen(s))}
                titel={`${s.sid} ${s.naam}`} sub={sub}
                status={<StandLabel stand={s.stand} />} />
            );
          })}
        </ObjectRijen>
      ) : <Leeg kader>Nog geen scenario&apos;s. Vraag Lex in het gesprek om er een op te stellen uit een praktijkvoorbeeld.</Leeg>}
    </Kaart>
  </>);
}
