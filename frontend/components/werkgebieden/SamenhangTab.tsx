"use client";

import { Leeg } from "@/components/ui/Leeg";
import { knopKlasse } from "@/components/ui/Button";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Graaf, type GraafContext } from "@/components/graaf/Graaf";
import { useGraafStand } from "@/components/graaf/useGraafStand";
import type { Mutatie } from "@/components/werkgebieden/WerkgebiedProject";
import { haalBegripSamenhang, voegBronToe } from "@/lib/api";
import { begripBron, begripIdVan } from "@/lib/begripGraaf";
import type { GraafBron } from "@/lib/graaf/model";
import { isBron, type KnoopData } from "@/lib/graaf/model";
import type { BronRol, Werkgebied } from "@/lib/types";
import { ROL_LABEL, annotatieHref, scopeInModel } from "@/lib/werkgebied";
import { opCodepunt } from "@/lib/rand";

const WERKGEBIED: GraafContext = {
  naam: "Dit werkgebied", kort: "Werkgebied", terug: "het werkgebied", focus: "de bronnen van dit werkgebied",
};

const KNOP = knopKlasse("secondary", "sm");

/** De samenhang van het werkgebied: de bestaande samenhangsgraaf met de bronselecties als doelen, en
 *  de begrippen erbij (fase F3: laag *Begrippen*, lijnen naar hun passages en relaties met type).
 *  Opnemen kan vanuit de inspector, altijd met een rol; een niet-geïmporteerde bepaling is niet op te
 *  nemen. Wat er verder bij kan horen, zoekt Lex op de tab Bronnen (fase A). */
export function SamenhangTab({ wg, muteer, onKiesBegrip }: {
  wg: Werkgebied; muteer: Mutatie;
  /** Naar de pagina van dit begrip. */
  onKiesBegrip?: (begripId: string) => void;
}) {
  if (wg.bronnen.length === 0)
    return <Leeg kader>Nog geen bronnen, dus nog geen samenhang. Neem eerst een bepaling op.</Leeg>;
  // Opnieuw laden als de verzameling bronnen verandert; een andere rol of reden verandert de kaart niet.
  const sleutel = wg.bronnen.map((b) => `${b.bron_iri}:${b.bereik}`).sort(opCodepunt).join("|");
  return <SamenhangGraaf key={sleutel} wg={wg} muteer={muteer} onKiesBegrip={onKiesBegrip} />;
}

function SamenhangGraaf({ wg, muteer, onKiesBegrip }: {
  wg: Werkgebied; muteer: Mutatie; onKiesBegrip?: (begripId: string) => void;
}) {
  const router = useRouter();
  // Stabiele doelen: `useGraafStand` laadt opnieuw zodra het doel een ander object is. De bronnen zelf
  // veranderen hier niet (de ouder geeft een nieuwe `key` als ze dat wel doen).
  const { doel, extra, opties, doelen } = useMemo(() => {
    const [eerste, ...rest] = wg.bronnen;
    const doelen = wg.bronnen.map((b) => b.bron_iri);
    return {
      doel: { bron_iri: eerste.bron_iri, label: eerste.label },
      extra: rest.map((b) => ({ bron_iri: b.bron_iri, label: b.label })),
      opties: { focus: doelen },
      doelen,
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // De begrippen uit Postgres (niet uit de projectie): faalt stil, de graaf staat er dan zonder.
  const [begrippen, setBegrippen] = useState<GraafBron>();
  useEffect(() => {
    let levend = true;
    haalBegripSamenhang(wg.id).then((s) => { if (levend && s?.begrippen.length) setBegrippen(begripBron(s)); })
      .catch(() => {});
    return () => { levend = false; };
  }, [wg.id]);
  const stand = useGraafStand(doel, true, true, extra, opties, begrippen);
  const model = stand.getekend?.model;
  const scope = useMemo(() => (model ? scopeInModel(model, wg.bronnen) : new Set<string>()), [model, wg.bronnen]);

  function neemOp(bronIri: string, naam: string, rol: BronRol) {
    return muteer(async (r) => (await voegBronToe(wg.id, { bron_iri: bronIri, rol, verwachte_revisie: r })).werkgebied, {
      gelukt: `${naam} opgenomen als ${ROL_LABEL[rol].toLowerCase()}.`,
    });
  }

  function opneemActie(k: KnoopData & { id: string }) {
    const begripId = begripIdVan(k.id);
    if (begripId) return onKiesBegrip
      ? <button type="button" className={KNOP} onClick={() => onKiesBegrip(begripId)}>Open het begrip</button> : null;
    if (!isBron(k) || k.soort === "regeling") return null;
    if (doelen.includes(k.id)) return <span className="text-2xs text-muted">Staat in dit werkgebied</span>;
    if (scope.has(k.id)) return <span className="text-2xs text-muted">Valt binnen dit werkgebied</span>;
    if (k.soort === "extern" || !k.bwb_id) return <span className="text-2xs text-muted">Niet beschikbaar in Lex, niet op te nemen</span>;
    return (
      <>
        <button type="button" className={KNOP} onClick={() => void neemOp(k.id, k.naam, "analyseren")}>
          Opnemen in werkgebied
        </button>
        <button type="button" className={KNOP} onClick={() => void neemOp(k.id, k.naam, "context")}>
          Als contextbron
        </button>
      </>
    );
  }

  return (
    <div>
      {/* De graaf vult zijn doos; zonder vaste hoogte heeft het canvas er geen. */}
      <div className="flex h-[70vh] min-h-[28rem] flex-col overflow-hidden rounded-kaart border border-line bg-paper shadow-zacht">
        <Graaf
          stand={stand}
          zichtbaar
          groot
          onKiesElement={() => {}}
          onOpenTekst={(k, anker) => router.push(annotatieHref(anker ?? k.id))}
          benaming={WERKGEBIED}
          bijKnoop={opneemActie}
        />
      </div>
    </div>
  );
}
