"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { MeerMenu, MenuVerwijder } from "@/components/ui/MeerMenu";
import { KleineActies, PaginaKop, Stip } from "@/components/ui/Pagina";
import { RegelInhoud, RegelStatus } from "@/components/werkgebieden/RegelInhoud";
import { useWerkgebied } from "@/components/werkgebieden/WerkgebiedProject";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { verwijderRegel } from "@/lib/api";
import { metSpoor } from "@/lib/uiSpoor";
import { useRegel, useRegelKeten } from "@/lib/useRegel";
import { VERWIJDER_UITLEG, verwijderLabel } from "@/lib/verwijderen";
import { artefactPad, projectPad } from "@/lib/werkgebiedPaden";

/** Eén afleidingsregel op een eigen pagina binnen zijn werkgebied (ADR-018), in de vorm van `BegripPagina`. De
 *  project-laag draagt het werkgebied; de keten geeft *Volgt op* en *Leidt tot*. Verwijderen staat in het menu ⋯, net als
 *  bij een scenario en een begrip (9 dec 2026). */
export function RegelPagina({ regelId }: { regelId: string }) {
  const { wg, zetBreed } = useWerkgebied();
  const router = useRouter();
  const stand = useRegel({ werkgebiedId: wg.id, regelId });
  const { keten } = useRegelKeten(wg.id);
  useEffect(() => {
    zetBreed(true);
    return () => zetBreed(false);
  }, [zetBreed]);

  const regel = stand.regel;
  const naam = regel?.naam || "Afleidingsregel";
  const verwijder = async () => {
    if (!regel) return;
    const gelukt = await stand.muteer((r) => metSpoor("regel_verwijderen", () => verwijderRegel(wg.id, regel.id, r)));
    if (gelukt) router.push(artefactPad(wg.id, "regels"));
  };
  return (
    <div data-regel-pagina={regelId}>
      <PaginaKop
        kruimels={[
          { label: "Werkgebieden", href: "/werkgebieden" }, { label: wg.naam, href: projectPad(wg.id) },
          { label: "Artefacten", href: projectPad(wg.id, "artefacten") },
          { label: "Afleidingsregels", href: artefactPad(wg.id, "regels") }, { label: naam },
        ]}
        titel={naam}
        sub={regel ? `Leidt ${regel.uitvoer || "de uitvoer"} af, met grondslag, gevallen en voorbeelden.` : undefined}
        meta={regel && <><RegelStatus regel={regel} /><Stip /><span>Afleidingsregels {wg.naam}</span></>}
        acties={regel && <>
          <KleineActies
            rechts={<MeerMenu label="Meer bij de afleidingsregel">
              {(sluit) => <>
                <MenuVerwijder ariaLabel={verwijderLabel("regel")} titel={VERWIJDER_UITLEG.regel}
                  onBevestig={async () => { await verwijder(); sluit(); }} />
              </>}
            </MeerMenu>} />
          <VraagLexKnop primair onderwerp={{ soort: "regel", werkgebied_id: wg.id, id: regel.id, label: naam }}
            naam={`Bespreek ${naam} met Lex`} />
        </>}
      />
      <RegelInhoud stand={stand} keten={keten} />
    </div>
  );
}
