"use client";

import { useCallback, useEffect } from "react";
import { useRouter } from "next/navigation";

import { MeerMenu, MenuVerwijder } from "@/components/ui/MeerMenu";
import { KleineActies, PaginaKop, Stip } from "@/components/ui/Pagina";
import { ScenarioInhoud, ScenarioStatus } from "@/components/werkgebieden/ScenarioInhoud";
import { useWerkgebied } from "@/components/werkgebieden/WerkgebiedProject";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { aantal } from "@/lib/aantal";
import { verwijderScenario } from "@/lib/api";
import { useScenario, useScenarios } from "@/lib/useScenario";
import { VERWIJDER_UITLEG, verwijderLabel } from "@/lib/verwijderen";
import { artefactPad, projectPad } from "@/lib/werkgebiedPaden";

/** Eén juridisch scenario op een eigen pagina binnen zijn werkgebied (G10b), in de vorm van `RegelPagina`. */
export function ScenarioPagina({ scenarioId }: { scenarioId: string }) {
  const { wg, zetBreed, laad } = useWerkgebied();
  const router = useRouter();
  const stand = useScenario({ werkgebiedId: wg.id, scenarioId });
  const { scenarios, laad: laadScenarios } = useScenarios(wg.id);
  const naKoppeling = useCallback(() => { void laad(); laadScenarios(); }, [laad, laadScenarios]);
  useEffect(() => {
    zetBreed(true);
    return () => zetBreed(false);
  }, [zetBreed]);

  const s = stand.scenario;
  const naam = s ? `${s.sid} ${s.naam}` : "Juridisch scenario";
  const verwijder = async () => {
    if (!s) return;
    if (await stand.muteer((r) => verwijderScenario(wg.id, s.id, r))) router.push(artefactPad(wg.id, "scenarios"));
  };
  return (
    <div data-scenario-pagina={scenarioId}>
      <PaginaKop
        kruimels={[
          { label: "Werkgebieden", href: "/werkgebieden" }, { label: wg.naam, href: projectPad(wg.id) },
          { label: "Artefacten", href: projectPad(wg.id, "artefacten") },
          { label: "Juridische scenario's", href: artefactPad(wg.id, "scenarios") }, { label: naam },
        ]}
        titel={naam}
        sub="Het pad van één burger of bedrijf door de regels: de gebeurtenissen op volgorde, met wat er juridisch verandert."
        meta={s && <><ScenarioStatus scenario={s} /><Stip /><span>{aantal(s.inhoud.stappen.length, "stap", "stappen")}</span></>}
        acties={s && <>
          <KleineActies
            rechts={<MeerMenu label="Meer bij het scenario">
              {(sluit) => <>
                <MenuVerwijder ariaLabel={verwijderLabel("scenario")} titel={VERWIJDER_UITLEG.scenario}
                  onBevestig={async () => { await verwijder(); sluit(); }} />
              </>}
            </MeerMenu>} />
          <VraagLexKnop primair onderwerp={{ soort: "scenario", werkgebied_id: wg.id, id: s.id, label: naam }}
            naam={`Bespreek ${naam} met Lex`} />
        </>}
      />
      <ScenarioInhoud stand={stand} wg={wg} scenarios={scenarios} onGewijzigd={naKoppeling} />
    </div>
  );
}
