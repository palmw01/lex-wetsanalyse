"use client";

// De tab *Documenten* van een werkgebied (ADR-019, plan fase 5, 5e): de eigen documenten die in dit werkgebied gedeeld
// zijn. Iedere gebruiker van Lex leest ze (besluit F5: een werkgebied heeft geen ledenlijst), en Lex leest ze in elk
// gesprek in dit werkgebied. Delen kan hier (uploaden met de melding) of in een gesprek in het werkgebied; privé maken en
// verwijderen alleen wie het uploadde. Een eigen privé-document dat er al is, deel je hier ook (*Eigen document delen*). Zonder de proefvlag `documenten` staat de tab er niet.

import { useSession } from "next-auth/react";
import { useCallback, useEffect, useState } from "react";

import { BevestigKnop } from "@/components/ui/BevestigKnop";
import { knopKlasse } from "@/components/ui/Button";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { Lijst, LijstRij, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Button } from "@/components/ui/Button";
import { Kaart } from "@/components/ui/Pagina";
import { VerwijderKnop } from "@/components/ui/VerwijderKnop";
import { DelenKeuze, type DelenOptie } from "@/components/werkplek/DelenKeuze";
import { PaperclipKnop, UploadAkkoord, bewaarAkkoord, heeftAkkoord } from "@/components/werkplek/DocumentBijlagen";
import { ProjectKop } from "@/components/werkgebieden/ProjectKop";
import { useWerkgebied } from "@/components/werkgebieden/WerkgebiedProject";
import {
  deelDocument, foutTekst, lijstDocumenten, lijstWerkgebiedDocumenten, maakDocumentPrive, uploadDocument, verwijderDocument,
} from "@/lib/api";
import { datumKort } from "@/lib/datum";
import {
  DELEN_MELDING, FASE_LABEL, UPLOAD_MELDING, documentBestandUrl, faseToon, grootteTekst, omvangTekst, isGedeeld, loopt, toetsBestand,
  uploadFoutTekst, type DocumentBeleid, type EigenDocument,
} from "@/lib/documenten";
import { PEIL_MS, documentStand } from "@/lib/useBijlagen";

export function DocumentenPagina() {
  const { wg } = useWerkgebied();
  return (
    <div data-documenten-pagina>
      <ProjectKop tab="documenten" />
      <DocumentenTab werkgebiedId={wg.id} />
    </div>
  );
}

/** De lijst met de upload. `werkgebiedId` los, zodat de tab ook zonder het project te testen is. */
export function DocumentenTab({ werkgebiedId }: { werkgebiedId: string }) {
  const { data: sessie } = useSession();
  const ik = sessie?.user?.userid ?? undefined;
  const [docs, setDocs] = useState<EigenDocument[] | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [melding, setMelding] = useState<string | null>(null);
  const [wacht, setWacht] = useState<File[] | null>(null);
  const [beleid, setBeleid] = useState<DocumentBeleid | null>(null);
  // Een eigen privé-document dat er al is, delen: null = dicht, [] of meer = open (de keuze laadt dan).
  const [eigen, setEigen] = useState<DelenOptie[] | null | "dicht">("dicht");
  // Het delen loopt (uploaden, één bestand na het andere): de paperclip staat uit en de regel zegt hoe ver het is (FC7).
  const [bezig, setBezig] = useState<string | null>(null);

  const laad = useCallback(async () => {
    try {
      setDocs(await lijstWerkgebiedDocumenten(werkgebiedId, true));
      setFout(null);
    } catch (e) {
      setFout(foutTekst(e, "De documenten van dit werkgebied konden niet worden geladen."));
    }
  }, [werkgebiedId]);

  useEffect(() => {
    // Data-load bij mount: setState gebeurt async ná de fetch.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
    void documentStand().then((s) => setBeleid(s.beleid));
  }, [laad]);

  // Peil zolang een document nog verwerkt wordt.
  const lopend = docs?.some((d) => loopt(d.status)) ?? false;
  useEffect(() => {
    if (!lopend) return;
    const id = window.setTimeout(() => void laad(), PEIL_MS);
    return () => window.clearTimeout(id);
  }, [lopend, docs, laad]);

  async function deel(bestanden: File[]) {
    setWacht(null);
    setMelding(null);
    const fouten: string[] = [];
    try {
      for (const [i, f] of bestanden.entries()) {
        const reden = toetsBestand(f, beleid);
        if (reden) { fouten.push(`${f.name}: ${reden}`); continue; }
        setBezig(bestanden.length > 1 ? `${f.name} uploaden (${i + 1} van ${bestanden.length})…` : `${f.name} uploaden…`);
        try {
          await uploadDocument(f, werkgebiedId);
        } catch (e) {
          fouten.push(`${f.name}: ${uploadFoutTekst(e as { status?: number; detail?: string })}`);
        }
      }
      await laad();
    } finally {
      setBezig(null);
    }
    // Na het laden: dat wist een oude fout, en een weigering van nu moet blijven staan.
    setFout(fouten.length ? fouten.join(" ") : null);
    if (fouten.length < bestanden.length) setMelding(`Gedeeld in dit werkgebied. ${DELEN_MELDING}`);
  }

  /** Open de keuze met de eigen documenten die klaar en nog privé zijn. */
  async function kiesEigen() {
    setMelding(null);
    setEigen(null);
    try {
      const mijn = await lijstDocumenten();
      setEigen(mijn.filter((d) => d.status === "klaar" && !isGedeeld(d)).map((d) => ({ id: d.id, naam: d.titel })));
    } catch (e) {
      setEigen("dicht");
      setFout(foutTekst(e, "Je documenten konden niet worden geladen."));
    }
  }

  async function deelEigen(id: string) {
    const d = await deelDocument(id, werkgebiedId);
    setEigen("dicht");
    await laad();
    setMelding(`${d.titel} is gedeeld in dit werkgebied. ${DELEN_MELDING}`);
  }

  async function prive(d: EigenDocument) {
    setMelding(null);
    try {
      await maakDocumentPrive(d.id);
      setMelding(`${d.titel} is weer privé. Het staat nog in Mijn documenten.`);
      await laad();
    } catch (e) {
      setFout(foutTekst(e, "Het document is niet privé gemaakt."));
    }
  }

  async function verwijder(d: EigenDocument) {
    setMelding(null);
    try {
      await verwijderDocument(d.id);
      setMelding(`${d.titel} is verwijderd.`);
      await laad();
    } catch (e) {
      setFout(foutTekst(e, "Het document is niet verwijderd."));
    }
  }

  const actief = docs?.filter((d) => d.status !== "verwijderd") ?? [];
  const weg = docs?.filter((d) => d.status === "verwijderd") ?? [];
  return (
    <Kaart titel="Gedeelde documenten" telling={docs ? actief.length : undefined}
      toelichting={`Eigen documenten die in dit werkgebied gedeeld zijn. Lex leest ze in elk gesprek in dit werkgebied, naast de wet; ze zijn nooit wettekst. ${DELEN_MELDING}`}
      acties={<span className="inline-flex flex-wrap items-center gap-2 text-sm text-muted">
        <span className="inline-flex items-center gap-1"><PaperclipKnop onBestanden={setWacht} uit={!!bezig || !!wacht} /> Document delen</span>
        {eigen === "dicht" && (
          <Button variant="secondary" size="sm" onClick={() => void kiesEigen()} data-eigen-delen>Eigen document delen</Button>
        )}
      </span>}>
      {eigen !== "dicht" && (
        <DelenKeuze label="Eigen document" opties={eigen} onDeel={deelEigen} onAnnuleer={() => setEigen("dicht")}
          leeg="Je hebt geen privé-document om te delen. Voeg er een toe met de paperclip, of in een gesprek." />
      )}
      {wacht && (
        <UploadAkkoord aantal={wacht.length} vraagAkkoord={!heeftAkkoord()} werkgebied="altijd"
          onAkkoord={() => { bewaarAkkoord(); void deel(wacht); }} onAnnuleer={() => setWacht(null)} />
      )}
      <p className="sr-only" aria-live="polite">{bezig ?? ""}</p>
      {bezig && <p className="mb-3 text-sm text-muted" aria-hidden data-documenten-bezig>{bezig}</p>}
      {melding && <Melding type="bevestiging" compact className="mb-3">{melding}</Melding>}
      {docs === null ? (
        <LaadStand wat="De documenten" fout={fout} onOpnieuw={() => void laad()} skelet="rijen" />
      ) : (
        <>
          {fout && <Melding type="fout" compact className="mb-3">{fout}</Melding>}
          {!actief.length ? (
            <Leeg>Nog geen gedeelde documenten. Deel er een met de paperclip, of in een gesprek in dit werkgebied. {UPLOAD_MELDING}</Leeg>
          ) : (
            <Lijst label="Gedeelde documenten">
              {actief.map((d) => (
                <DocumentRij key={d.id} d={d} eigen={d.eigenaar === ik}
                  onPrive={() => prive(d)} onVerwijder={() => verwijder(d)} />
              ))}
            </Lijst>
          )}
          {weg.length > 0 && (
            <p className="mt-3 text-xs text-muted" data-documenten-verwijderd>
              Verwijderd: {weg.map((d) => `${d.titel}${d.verwijderd_op ? ` (${datumKort(d.verwijderd_op)})` : ""}`).join(", ")}.
            </p>
          )}
        </>
      )}
    </Kaart>
  );
}

function DocumentRij({ d, eigen, onPrive, onVerwijder }: {
  d: EigenDocument; eigen: boolean; onPrive: () => Promise<void>; onVerwijder: () => Promise<void>;
}) {
  const meta = [
    d.bestandsnaam,
    grootteTekst(d.grootte),
    omvangTekst(d),
    `gedeeld door ${eigen ? "jou" : d.eigenaar}`,
    d.geupload_op ? `geüpload ${datumKort(d.geupload_op)}` : null,
    d.verloopt_op ? `verloopt ${datumKort(d.verloopt_op)} als niemand het gebruikt` : null,
  ].filter(Boolean).join(" · ");
  return (
    <LijstRij data-gedeeld-document={d.id}
      titel={<span className="font-medium">{d.titel}</span>}
      status={<StatusLabel toon={faseToon(d.status)}>{FASE_LABEL[d.status]}</StatusLabel>}
      meta={<>
        {meta}
        {d.status === "geweigerd" && d.weigerreden && <span className="block text-fout">{d.weigerreden}</span>}
      </>}
      acties={<>
        {d.status === "klaar" && (
          <a href={documentBestandUrl(d.id)} download={d.bestandsnaam || undefined}
            className="focus-ring text-sm text-lint underline underline-offset-2">Origineel downloaden</a>
        )}
        {eigen && (
          <>
            <BevestigKnop bevestigTekst="Weer privé?" onBevestig={onPrive} className={knopClass}
              titel="Alleen jij leest het dan; de gesprekken van anderen verliezen het">Maak privé</BevestigKnop>
            <VerwijderKnop soort="document" bevestigTekst="Definitief verwijderen?" onBevestig={onVerwijder} />
          </>
        )}
      </>} />
  );
}

const knopClass = knopKlasse("secondary", "sm");
