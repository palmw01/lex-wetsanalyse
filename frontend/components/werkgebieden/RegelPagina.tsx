"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { MeerMenu } from "@/components/ui/MeerMenu";
import { KleineActies, PaginaKop, Stip } from "@/components/ui/Pagina";
import { RegelInhoud, RegelStatus, useRegelMenu } from "@/components/werkgebieden/RegelInhoud";
import { useWerkgebied } from "@/components/werkgebieden/WerkgebiedProject";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { verwijderRegel } from "@/lib/api";
import { REGEL_SOORT_LABEL, uitvoerNaam } from "@/lib/regels";
import { metSpoor } from "@/lib/uiSpoor";
import { useRegel } from "@/lib/useRegel";
import { artefactPad, projectPad, regelPad } from "@/lib/werkgebiedPaden";

/** Eén afleidingsregel op een eigen pagina binnen zijn werkgebied, in de vorm van `BegripPagina` (ADR-021 §4): de naam
 *  van het regelbegrip is de titel, *Nieuwe versie* en *Verwijderen* staan in het menu ⋯, en de project-laag draagt de
 *  bewaker van niet-bewaarde wijzigingen. */
export function RegelPagina({ regelId }: { regelId: string }) {
  const { wg, zetBreed, meldOnbewaard } = useWerkgebied();
  const zetOnbewaard = meldOnbewaard("regel");
  const router = useRouter();
  const lijst = artefactPad(wg.id, "regels");
  const stand = useRegel({ werkgebiedId: wg.id, regelId });
  useEffect(() => {
    zetBreed(true);
    return () => zetBreed(false);
  }, [zetBreed]);

  const regel = stand.regel;
  const naam = regel?.naam || "Afleidingsregel";
  const menu = useRegelMenu({
    stand,
    onVerwijder: async () => {
      if (!regel) return;
      const gelukt = await stand.muteer((r) => metSpoor("regel_verwijderen", () => verwijderRegel(wg.id, regel.id, r)));
      if (gelukt) { zetOnbewaard(false); router.push(lijst); }
    },
    onNaarRegel: (id) => { zetOnbewaard(false); router.push(regelPad(wg.id, id)); },
  });
  return (
    <div data-regel-pagina={regelId}>
      <PaginaKop
        kruimels={[
          { label: "Werkgebieden", href: "/werkgebieden" }, { label: wg.naam, href: projectPad(wg.id) },
          { label: "Artefacten", href: projectPad(wg.id, "artefacten") },
          { label: "Afleidingsregels", href: lijst }, { label: naam },
        ]}
        titel={naam}
        sub="Regel, kenmerken, voorbeelden, passages, relaties en beoordeling."
        meta={regel && <>
          <RegelStatus regel={regel} />
          <Stip /><span>{REGEL_SOORT_LABEL[regel.inhoud.soort]}{uitvoerNaam(regel) ? ` van ${uitvoerNaam(regel)}` : ""}</span>
          <Stip /><span>Afleidingsregels {wg.naam}</span>
        </>}
        acties={regel && <>
          {menu && <KleineActies rechts={<MeerMenu label="Meer voor deze regel">{(sluit) => menu(sluit)}</MeerMenu>} />}
          <VraagLexKnop primair onderwerp={{ soort: "regel", werkgebied_id: wg.id, id: regel.id, label: naam }}
            naam={`Bespreek ${naam} met Lex`} />
        </>}
      />
      <RegelInhoud stand={stand} weergave="pagina" onOnbewaard={zetOnbewaard} />
    </div>
  );
}
