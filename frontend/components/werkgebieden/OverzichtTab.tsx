"use client";

import { aantal } from "@/lib/aantal";
import { tijdOfDag } from "@/lib/datum";
import { LeegWaarde } from "@/components/ui/Leeg";
import Link from "next/link";

import { Regel, Regels, StandLabel, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Kaart, ObjectRij, ObjectRijen, Teller, Tellers } from "@/components/ui/Pagina";
import { ProjectKop } from "@/components/werkgebieden/ProjectKop";
import { DossierWaarde } from "@/components/werkgebieden/DossierWaarde";
import { StartActiviteiten } from "@/components/werkgebieden/StartActiviteiten";
import { useWerkgebied } from "@/components/werkgebieden/WerkgebiedProject";
import { bronnenZin, deelvraagStand, voortgangZin } from "@/lib/bronselectie";
import { splits } from "@/lib/deelvragen";
import { ANALYSEOPDRACHT_VELDEN, dossierGevuld } from "@/lib/werkgebied";
import type { GesprekSamenvatting } from "@/lib/types";
import { useBronselectieStand } from "@/lib/useBronselectieStand";
import { artefactKaarten, artefactPad, deelvraagPad, overzichtTellers, projectPad } from "@/lib/werkgebiedPaden";

/** Het overzicht van een werkgebied (mock-up v4, `overview`): tellers, en daaronder twee kolommen. Links de
 *  analyseopdracht – activiteit 1: de analysevraag centraal, dan praktijkvoorbeeld, afbakening en gebeurtenis –, de
 *  startactiviteiten a–c (aanleiding, context, doel, projecttypologie en activiteiten; die staan alleen daar, besluit
 *  gebruiker 9 dec 2026) en de deelvragen met hun stand; rechts de laatste gesprekken en de artefacten. Lange lijsten staan op hun eigen tab. */
export function OverzichtTab() {
  const { wg, stand } = useWerkgebied();
  const { actief, voorgesteld } = splits(wg.deelvragen);
  const selectie = useBronselectieStand(wg.id, wg.revisie, actief.length);
  const standVan = new Map((selectie?.deelvragen ?? []).map((d) => [d.id, d]));
  const kaarten = artefactKaarten(wg, stand);
  const annotaties = kaarten.find((k) => k.soort === "annotaties")!;
  const tellers = overzichtTellers(wg, stand, selectie);

  return (
    <div data-werkgebied-overzicht>
      <ProjectKop tab="overzicht" />
      <Tellers>
        <Teller {...tellers.gesprekken} label="Gesprekken" href={projectPad(wg.id, "gesprekken")} />
        <Teller {...tellers.bronnen} label="Bronnen" href={projectPad(wg.id, "bronnen")} />
        <Teller {...tellers.bepalingen} label="Bepalingen" href={artefactPad(wg.id, "annotaties")} />
        <Teller {...tellers.begrippen} label="Begrippen" href={artefactPad(wg.id, "begrippen")} />
      </Tellers>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="min-w-0 space-y-4">
          <Kaart titel="Analyseopdracht" meer={{ href: artefactPad(wg.id, "dossier"), label: "Dossier" }} data-kaart="analyseopdracht">
            <p className="mb-3 rounded-md border-l-4 border-lint bg-lint/5 px-3 py-2.5 text-lees font-medium leading-relaxed text-ink"
              data-analysevraag>
              {wg.analysevraag.trim() || <LeegWaarde>Nog geen analysevraag.</LeegWaarde>}
            </p>
            <Regels className="text-sm">
              {ANALYSEOPDRACHT_VELDEN.filter((v) => v.veld !== "analysevraag").map(({ veld, label }) => (
                <Regel key={veld} naam={label} data-dossier-veld={veld}>
                  {dossierGevuld(wg, veld) ? <DossierWaarde wg={wg} veld={veld} /> : <span className="text-muted">Nog niet ingevuld.</span>}
                </Regel>
              ))}
            </Regels>
          </Kaart>

          <StartActiviteiten alleenLezen />

          <Kaart titel="Deelvragen" telling={actief.length} toelichting={(selectie?.modus === "deelvragen" && voortgangZin(selectie)) || undefined}
            meer={{ href: artefactPad(wg.id, "dossier"), label: "Dossier" }} data-kaart="deelvragen">
            <ObjectRijen label="Deelvragen" leeg="Nog geen deelvragen. Lex stelt ze voor in het gesprek, of voeg ze toe in het dossier.">
              {actief.map((d, i) => {
                const s = deelvraagStand(standVan.get(d.id));
                return (
                  <ObjectRij key={d.id} href={deelvraagPad(wg.id, d.id)} voor={`${i + 1}.`} titel={d.vraag}
                    data-deelvraag-rij={d.id}
                    sub={bronnenZin(d.bronnen.length)}
                    status={<StandLabel stand={s} />} />
                );
              })}
            </ObjectRijen>
            {voorgesteld.length > 0 && (
              <Link href={artefactPad(wg.id, "dossier")} className="focus-ring mt-2 inline-block rounded text-xs font-medium text-aandacht-geel-tekst hover:underline">
                {aantal(voorgesteld.length, "voorstel", "voorstellen")} van Lex om te beoordelen
              </Link>
            )}
          </Kaart>
        </div>

        <div className="min-w-0 space-y-4">
          <Kaart titel="Gesprekken" telling={stand.gesprekken?.length} meer={{ href: projectPad(wg.id, "gesprekken") }}
            toelichting="Deze gesprekken staan ook onder dit werkgebied in de linkernavigatie." data-kaart="gesprekken">
            <GesprekRijen gesprekken={stand.gesprekken?.slice(0, 3) ?? null} />
            <Link href={`/workbench?werkgebied=${encodeURIComponent(wg.id)}`}
              className="focus-ring mt-2 inline-block rounded text-xs font-medium text-lint hover:underline">
              Nieuw gesprek in dit werkgebied
            </Link>
          </Kaart>

          <Kaart titel="Artefacten" meer={{ href: projectPad(wg.id, "artefacten") }} data-kaart="artefacten">
            <ObjectRijen label="Artefacten">
              {kaarten.map((k) => (
                <ObjectRij key={k.soort} href={artefactPad(wg.id, k.soort)} titel={k.titel} sub={k.versie || undefined}
                  status={k.status && <StatusLabel toon={k.status.toon}>{k.status.tekst}</StatusLabel>} />
              ))}
            </ObjectRijen>
          </Kaart>

          <Melding type="uitleg" compact>
            Annotaties en begrippen zijn zelfstandige, gedeelde objecten. Wie een gesprek verwijdert, houdt ze.
            {!annotaties.status && wg.bronnen.length > 0 && !stand.werkvoorraad && " De stand van de annotaties wordt nog geladen."}
          </Melding>
        </div>
      </div>
    </div>
  );
}

function gesprekSub(g: GesprekSamenvatting): string {
  const wanneer = tijdOfDag(g.updated);
  return [wanneer, `${g.aantal_berichten} berichten`].filter(Boolean).join(" · ");
}

export function GesprekRijen({ gesprekken }: { gesprekken: GesprekSamenvatting[] | null }) {
  if (gesprekken === null) return <p className="text-sm text-muted">Laden…</p>;
  return (
    <ObjectRijen label="Gesprekken" leeg="Nog geen gesprekken in dit werkgebied.">
      {gesprekken.map((g) => (
        <ObjectRij key={g.id} href={`/workbench?gesprek=${encodeURIComponent(g.id)}`} titel={g.titel || "Nieuw gesprek"}
          sub={gesprekSub(g)} data-gesprek={g.id} />
      ))}
    </ObjectRijen>
  );
}
