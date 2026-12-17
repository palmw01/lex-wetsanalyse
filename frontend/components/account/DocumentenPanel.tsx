"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { BevestigKnop } from "@/components/ui/BevestigKnop";
import { Button, knopKlasse } from "@/components/ui/Button";
import { Leeg } from "@/components/ui/Leeg";
import { LaadStand } from "@/components/ui/LaadStand";
import { Lijst, LijstRij, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { SettingGroup } from "@/components/ui/SettingRow";
import { VerwijderKnop } from "@/components/ui/VerwijderKnop";
import { DelenKeuze, type DelenOptie } from "@/components/werkplek/DelenKeuze";
import { aantal } from "@/lib/aantal";
import { deelDocument, foutTekst, lijstDocumenten, lijstGesprekken, lijstWerkgebieden, maakDocumentPrive, verwijderDocument } from "@/lib/api";
import { datumKort } from "@/lib/datum";
import {
  DELEN_MELDING, FASE_LABEL, UPLOAD_MELDING, beeldMelding, documentBestandUrl, faseToon, grootteTekst, omvangTekst, isGedeeld, type EigenDocument,
} from "@/lib/documenten";
import { gesprekHref } from "@/lib/terugNaarGesprek";

/** *Mijn documenten* (ADR-019 D9): de eigen documenten met hun status, grootte, pagina's, in welke gesprekken ze hangen,
 *  wanneer ze laatst gebruikt zijn en wanneer ze verlopen; zelf verwijderen met een bevestiging die zegt wat er weggaat.
 *  Toevoegen doe je in het gesprek (de paperclip of slepen); daar hangt het document meteen aan het gesprek. Een klaar
 *  document deel je hier achteraf in een werkgebied (5e), en een gedeeld document maak je hier weer privé. */
export function DocumentenPanel() {
  const [docs, setDocs] = useState<EigenDocument[] | null>(null);
  const [titels, setTitels] = useState<Map<string, string>>(new Map());
  const [fout, setFout] = useState<string | null>(null);
  const [melding, setMelding] = useState<string | null>(null);
  // De werkgebieden: de keuze bij het delen en de naam bij een gedeeld document. Een hint, dus stil falend.
  const [werkgebieden, setWerkgebieden] = useState<DelenOptie[] | null>(null);

  const laad = useCallback(async () => {
    setFout(null);
    try {
      setDocs(await lijstDocumenten());
    } catch (e) {
      setFout(foutTekst(e, "Je documenten konden niet worden geladen."));
    }
    // De namen van de gesprekken: een hint, dus stil falend.
    lijstGesprekken({ limit: 200 }).then((g) => setTitels(new Map(g.map((x) => [x.id, x.titel])))).catch(() => {});
    lijstWerkgebieden().then((w) => setWerkgebieden(w.map((x) => ({ id: x.id, naam: x.naam })))).catch(() => setWerkgebieden([]));
  }, []);

  useEffect(() => {
    // Data-load bij mount: setState gebeurt async ná de fetch.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
  }, [laad]);

  async function verwijder(d: EigenDocument) {
    setMelding(null);
    try {
      await verwijderDocument(d.id);
      setDocs((nu) => nu?.filter((x) => x.id !== d.id) ?? null);
      setMelding(`${d.titel} is verwijderd.`);
    } catch (e) {
      setFout(foutTekst(e, "Het document is niet verwijderd."));
    }
  }

  const vervang = (d: EigenDocument) => setDocs((nu) => nu?.map((x) => (x.id === d.id ? d : x)) ?? null);

  async function deel(d: EigenDocument, werkgebiedId: string) {
    setMelding(null);
    vervang(await deelDocument(d.id, werkgebiedId));
    setMelding(`${d.titel} is gedeeld in ${naamVan(werkgebieden, werkgebiedId)}. ${DELEN_MELDING}`);
  }

  async function prive(d: EigenDocument) {
    setMelding(null);
    try {
      vervang(await maakDocumentPrive(d.id));
      setMelding(`${d.titel} is weer privé.`);
    } catch (e) {
      setFout(foutTekst(e, "Het document is niet privé gemaakt."));
    }
  }

  return (
    <SettingGroup titel="Mijn documenten" count={docs?.length}
      omschrijving={`Documenten die je aan een gesprek toevoegde, met de paperclip of door ze in het gesprek te slepen. Alleen jij ziet ze, tenzij je er een in een werkgebied deelt. ${UPLOAD_MELDING}`}>
      {melding && <Melding type="bevestiging" compact className="mb-3">{melding}</Melding>}
      {docs === null || (fout && !docs.length) ? (
        <LaadStand wat="Je documenten" fout={fout} onOpnieuw={() => void laad()} skelet="rijen" />
      ) : (
        <>
          {fout && <Melding type="fout" compact className="mb-3">{fout}</Melding>}
          {!docs.length ? <Leeg>Nog geen documenten. Voeg er een toe in het gesprek, met de paperclip of door het te slepen.</Leeg> : (
            <Lijst label="Mijn documenten">
              {docs.map((d) => (
                <DocumentRij key={d.id} d={d} titels={titels} werkgebieden={werkgebieden}
                  onVerwijder={() => verwijder(d)} onDeel={(w) => deel(d, w)} onPrive={() => prive(d)} />
              ))}
            </Lijst>
          )}
        </>
      )}
    </SettingGroup>
  );
}

function naamVan(werkgebieden: DelenOptie[] | null, id: string): string {
  return werkgebieden?.find((w) => w.id === id)?.naam ?? "het werkgebied";
}

function DocumentRij({ d, titels, werkgebieden, onVerwijder, onDeel, onPrive }: {
  d: EigenDocument; titels: Map<string, string>; werkgebieden: DelenOptie[] | null;
  onVerwijder: () => Promise<void>; onDeel: (werkgebiedId: string) => Promise<void>; onPrive: () => Promise<void>;
}) {
  const [delen, setDelen] = useState(false);
  const gedeeld = isGedeeld(d);
  const meta = [
    grootteTekst(d.grootte),
    omvangTekst(d),
    d.laatst_gebruikt_op ? `laatst gebruikt ${datumKort(d.laatst_gebruikt_op)}` : null,
    d.verloopt_op ? `verloopt ${datumKort(d.verloopt_op)}` : null,
  ].filter(Boolean).join(" · ");
  return (
    <LijstRij data-document-rij={d.id}
      titel={<span className="font-medium">{d.titel}</span>}
      status={<StatusLabel toon={faseToon(d.status)}>{FASE_LABEL[d.status]}</StatusLabel>}
      meta={<>
        {meta}
        {d.status === "geweigerd" && d.weigerreden && <span className="block text-fout">{d.weigerreden}</span>}
        {d.status === "klaar" && beeldMelding(d.beelden) && <span className="block" data-document-beelden>{beeldMelding(d.beelden)}</span>}
        {gedeeld && d.werkgebied_id && (
          <span className="block" data-document-gedeeld>
            Gedeeld in {naamVan(werkgebieden, d.werkgebied_id)}: iedere gebruiker van Lex kan het lezen.
          </span>
        )}
        <span className="block">
          {d.gesprekken.length ? <>In {aantal(d.gesprekken.length, "gesprek", "gesprekken")}: {d.gesprekken.map((g, i) => (
            <span key={g}>{i > 0 && ", "}<Link href={gesprekHref(g)} className="text-lint underline underline-offset-2">{titels.get(g) || "gesprek"}</Link></span>
          ))}</> : "In geen enkel gesprek."}
        </span>
      </>}
      acties={<>
        {d.status === "klaar" && (
          <a href={documentBestandUrl(d.id)} download={d.bestandsnaam || undefined}
            className="focus-ring text-sm text-lint underline underline-offset-2">Origineel downloaden</a>
        )}
        {d.status === "klaar" && !gedeeld && !delen && (
          <Button variant="secondary" size="sm" onClick={() => setDelen(true)} data-delen-start>Delen in werkgebied</Button>
        )}
        {gedeeld && (
          <BevestigKnop bevestigTekst="Weer privé?" onBevestig={onPrive} className={knopKlasse("secondary", "sm")}
            titel="Alleen jij leest het dan; de gesprekken van anderen verliezen het">Maak privé</BevestigKnop>
        )}
        <VerwijderKnop soort="document" bevestigTekst="Definitief verwijderen?" onBevestig={onVerwijder} />
      </>}>
      {delen && (
        <DelenKeuze label="Werkgebied" opties={werkgebieden} leeg="Er is nog geen werkgebied om in te delen."
          onAnnuleer={() => setDelen(false)} onDeel={async (w) => { await onDeel(w); setDelen(false); }} />
      )}
    </LijstRij>
  );
}
