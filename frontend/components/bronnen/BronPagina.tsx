"use client";

import { Uitklap } from "@/components/ui/Uitklap";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { KnoopFeiten } from "@/components/graaf/KnoopFeiten";
import { BronVenster } from "@/components/wettekst/BronVenster";
import { Regel, Regels, StatusLabel } from "@/components/ui/Lijst";
import { HerkomstRegel } from "@/components/ui/HerkomstRegel";
import { Melding } from "@/components/ui/Melding";
import { MeerMenu } from "@/components/ui/MeerMenu";
import { Kaart, KleineActies, ObjectRij, ObjectRijen, PaginaKop, SplitDetail, Stip, type Kruimel } from "@/components/ui/Pagina";
import { Skeleton } from "@/components/ui/Skeleton";
import { MenuOpnemen, OpnemenVenster } from "@/components/werkgebieden/OpnemenInWerkgebied";
import { WerkgebiedSchil } from "@/components/werkgebieden/WerkgebiedSchil";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { BEOORDEELD_LIFECYCLES } from "@/lib/annotatie";
import { nodeLink, type NodeWeergave } from "@/lib/annotatieNode";
import { actueleElementen } from "@/lib/bronWeergave";
import { haalBepalingWeergave } from "@/lib/useBron";
import { foutTekst, haalWerkgebied, lijstWerkgebieden } from "@/lib/api";
import { haalKnoopInfo, type KnoopInfo } from "@/lib/graaf/knoopinfo";
import { herkomstVan } from "@/lib/herkomst";
import { useBronHerkomst } from "@/lib/useBronHerkomst";
import type { Werkgebied, WerkgebiedSamenvatting } from "@/lib/types";
import { ROL_LABEL } from "@/lib/werkgebied";
import { bronPad, elementPad, projectPad } from "@/lib/werkgebiedPaden";

/** Eén bepaling op een eigen pagina (spoor G3, mock-up v4 `sourcePage`): de letterlijke wettekst met alle
 *  JAS-markeringen erin (een klik opent het element), de elementen als rijen, wat de kennisgraaf over de
 *  bepaling weet, en in welke werkgebieden ze staat. Met `?werkgebied=` is dat werkgebied de context: het
 *  kruimelpad en *Bespreek met Lex* gaan erover. */
export function BronPagina({ bronIri, werkgebiedId }: { bronIri: string; werkgebiedId?: string }) {
  const router = useRouter();
  const [view, setView] = useState<NodeWeergave | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [info, setInfo] = useState<KnoopInfo | "laden" | "fout">("laden");
  const [werkgebieden, setWerkgebieden] = useState<WerkgebiedSamenvatting[] | null>(null);
  const [wg, setWg] = useState<Werkgebied | null>(null);
  const [opnemen, setOpnemen] = useState(false);

  useEffect(() => {
    let levend = true;
    haalBepalingWeergave(bronIri)
      .then((v) => levend && setView(v))
      .catch((e) => levend && setFout(foutTekst(e, "De bepaling kon niet worden geladen.")));
    haalKnoopInfo(bronIri).then((i) => levend && setInfo(i)).catch(() => levend && setInfo("fout"));
    lijstWerkgebieden({ bronIri }).then((w) => levend && setWerkgebieden(w)).catch(() => levend && setWerkgebieden(null));
    if (werkgebiedId) haalWerkgebied(werkgebiedId).then((w) => levend && setWg(w)).catch(() => {});
    return () => { levend = false; };
  }, [bronIri, werkgebiedId]);

  const doel = view?.segmenten.find((s) => s.bron_iri === bronIri);
  // De herkomst uit de IRI en de citeertitel: nooit een kaal "Lid 2" of een BWB-id zonder naam.
  // Met het detail uit de graaf ook de plek en de stand, en in een werkgebied de peildatum (dezelfde kop als het paneel).
  const bronH = useBronHerkomst({ bron_iri: bronIri, werkgebied_id: werkgebiedId });
  const herkomst = bronH.detail && bronH.herkomst ? bronH.herkomst : herkomstVan({ iri: bronIri, label: doel?.label,
    regeling: view?.doel.citeertitel, jci: view?.doel.jci, url: view?.doel.url });
  const naam = herkomst.bepaling;
  const actueel = actueleElementen(view);
  const beoordeeld = actueel.filter((e) => BEOORDEELD_LIFECYCLES.includes(e.lifecycle)).length;
  const afgerond = !!view?.lagen.length && view.lagen.every((l) => l.status === "geaccordeerd");
  const selectie = wg?.bronnen.find((b) => b.bron_iri === bronIri);
  const kruimels: Kruimel[] = wg
    ? [{ label: "Werkgebieden", href: "/werkgebieden" }, { label: wg.naam, href: projectPad(wg.id) },
        { label: "Bronnen", href: projectPad(wg.id, "bronnen") }, { label: naam }]
    : [{ label: "Annotaties", href: "/annotaties" }, { label: naam }];

  return (
    <WerkgebiedSchil titel={naam} onFout={setFout}>
      {!view ? (
        fout ? <Melding type="fout">{fout}</Melding> : (
          <div className="space-y-3"><Skeleton className="h-6 w-64" /><Skeleton className="h-3 w-96 max-w-full" /></div>
        )
      ) : (
        <div data-bron-pagina={bronIri}>
          <PaginaKop
            kruimels={kruimels}
            titel={naam}
            sub="De bepaling zoals ze in de kennisgraaf staat, met haar annotaties en waar ze gebruikt wordt."
            meta={<>
              <HerkomstRegel herkomst={herkomst} className="inline" />
              {selectie && <><Stip /><StatusLabel>{ROL_LABEL[selectie.rol]}</StatusLabel></>}
              <Stip />
              <StatusLabel toon={afgerond ? "groen" : beoordeeld < actueel.length ? "geel" : "neutraal"}>
                {actueel.length ? `${beoordeeld} van ${actueel.length} elementen beoordeeld` : "Nog niet geannoteerd"}
              </StatusLabel>
            </>}
            acties={<>
              {/* *Opnemen in werkgebied…* staat in het menu ⋯, zoals elke kleine handeling op een pagina (9 dec 2026). */}
              <KleineActies rechts={<MeerMenu label="Meer bij de bepaling">
                {(sluit) => <MenuOpnemen onKies={() => { sluit(); setOpnemen(true); }} />}
              </MeerMenu>} />
              {/* Eén *Bespreek met Lex*, ook buiten een werkgebied (ontdubbelen PR 5): in een werkgebied de bronselectie
                  (met haar rol en reden), anders de bepaling zelf. */}
              <VraagLexKnop primair naam={`Bespreek ${naam} met Lex`}
                onderwerp={wg && selectie ? { soort: "bron", werkgebied_id: wg.id, id: selectie.id, label: naam }
                  : { soort: "bepaling", bron_iri: bronIri, label: naam, ...(wg ? { werkgebied_id: wg.id } : {}),
                    annotatie: actueel.length > 0 }} />
              {opnemen && <OpnemenVenster bronIri={bronIri} titel={naam} onSluit={() => setOpnemen(false)} />}
            </>}
          />
          <SplitDetail
            // Hetzelfde bronvenster als naast het gesprek (het bronvenster, PR 5), als volledige pagina.
            hoofd={<BronVenster variant="pagina" bronIri={bronIri} meldingen={bronH.meldingen}
              onOpenElement={(id) => router.push(elementPad(id))}
              onOpenBron={(v) => router.push(bronPad(v.iri, werkgebiedId))}
              naGraaf={<Uitklap className="mt-3" data-alle-gegevens samenvatting={<>Alle gegevens uit de kennisgraaf</>}>
                <div className="mt-2"><KnoopFeiten info={info} opKaart={() => false} onKies={() => {}} /></div>
              </Uitklap>} />}
            zij={<>
              <Kaart titel="Werkgebieden" telling={werkgebieden?.length}
                toelichting="Waar deze bepaling, of het artikel erboven, is opgenomen.">
                {werkgebieden === null ? <p className="text-sm text-muted">Niet geladen.</p> : (
                  <ObjectRijen label="Werkgebieden" leeg="Nog in geen werkgebied opgenomen.">
                    {werkgebieden.map((w) => (
                      <ObjectRij key={w.id} href={projectPad(w.id)} titel={w.naam} sub={w.analysevraag || undefined} />
                    ))}
                  </ObjectRijen>
                )}
              </Kaart>
              <Kaart titel="Herleidbaarheid">
                <Regels className="text-xs">
                  <Regel naam="Bron-IRI"><span className="break-all font-mono">{bronIri}</span></Regel>
                  <Regel naam="Bronstand"><span className="break-all font-mono">{view.snapshot_id.slice(0, 16)}</span></Regel>
                </Regels>
                <Link href={nodeLink({ bron_iri: bronIri })} className="focus-ring mt-2 inline-block rounded text-sm font-medium text-lint hover:underline">
                  Naar de annotatie
                </Link>
              </Kaart>
            </>}
          />
        </div>
      )}
    </WerkgebiedSchil>
  );
}
