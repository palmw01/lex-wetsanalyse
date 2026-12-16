"use client";

import { useCallback, useEffect, useState } from "react";

import { AnnotatieKaart } from "@/components/annotaties/AnnotatieKaart";
import { VerwijderBevestiging } from "@/components/annotaties/Prullenbak";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { Leeg } from "@/components/ui/Leeg";
import { StatusLabel } from "@/components/ui/Lijst";
import { Melding, MeldingActie } from "@/components/ui/Melding";
import { OverzichtBalk } from "@/components/ui/OverzichtBalk";
import { OverzichtKaart, OverzichtRaster, OverzichtSkelet } from "@/components/ui/Pagina";
import { foutTekst, isApiError, lijstLagen, lijstWerkgebiedLagen } from "@/lib/api";
import { apiOpslag, verwijderAnnotatie } from "@/lib/annotatieNode";
import {
  groepeerMetOpen, inWeergave, legeWeergave, naamVan, openEenheden, openInWeergave, sorteerTeDoen,
  uitlegWeergave, weergavenVoor, werkgebiedTelling, zoek, zoekOpen, type OpenEenheid, type Weergave,
} from "@/lib/annotatieOverzicht";
import { TE_DOEN } from "@/lib/teDoen";
import type { DocumentSamenvatting, WerkgebiedLagen } from "@/lib/types";
import { metSpoor } from "@/lib/uiSpoor";
import { bronPad } from "@/lib/werkgebiedPaden";

/** Het annotatieoverzicht: de gedeelde lagen als kaarten, met de weergaven langs de weg van een annotatie. Eén
 *  component voor `/annotaties` en voor het artefact JAS-annotaties van een werkgebied (plan annotaties-en-begrippen-
 *  scheiden, A2/A3): met `werkgebiedId` komen de lagen uit de werkvoorraad van dat werkgebied, en staan erbij wat nog
 *  niet geannoteerd is en wat zonder markeringen bleef. De weergave bezit de ouder (de URL, of lokale state). */
export function AnnotatieOverzicht({ werkgebiedId, weergave, onWeergave, extra }: {
  werkgebiedId?: string;
  weergave: Weergave;
  onWeergave: (w: Weergave) => void;
  /** In de balk naast *Door mij bewerkt*: de keuze van het werkgebied op `/annotaties`. */
  extra?: React.ReactNode;
}) {
  const [docs, setDocs] = useState<DocumentSamenvatting[] | null>(null);
  const [wg, setWg] = useState<WerkgebiedLagen | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [term, setTerm] = useState("");
  const [alleenMijn, setAlleenMijn] = useState(false);
  // De bevestiging (welke kaart), en na verwijderen de weg terug.
  const [teVerwijderen, setTeVerwijderen] = useState<DocumentSamenvatting | null>(null);
  const [verwijderd, setVerwijderd] = useState<{ id: string; naam: string } | null>(null);
  const [teruggezet, setTeruggezet] = useState("");

  const laad = useCallback(async () => {
    setFout(null);
    try {
      if (werkgebiedId) {
        const uit = await lijstWerkgebiedLagen(werkgebiedId, { mijn: alleenMijn });
        setWg(uit);
        setDocs(uit.lagen);
      } else {
        setWg(null);
        setDocs(await lijstLagen({ mijn: alleenMijn }));
      }
    } catch (e) {
      setFout(isApiError(e) ? `${e.detail} (${e.status})` : (e as Error).message);
      setWg(null);
      setDocs([]);
    }
  }, [alleenMijn, werkgebiedId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    laad();
  }, [laad]);

  /** Verwijderen vanuit de lijst, na de bevestiging die noemt wat er verloren gaat. De kaart gaat daarna weg; een fout
   *  blijft in het venster staan. Daarna kun je het in een melding terugzetten. */
  async function verwijder(doc: DocumentSamenvatting) {
    const doel = { bron_iri: doc.bron_iri ?? "", snapshot_id: doc.snapshot_id };
    const uit = await metSpoor("annotatie_verwijderen", () => verwijderAnnotatie(doel));
    setDocs((d) => d?.filter((x) => x.slug !== doc.slug) ?? d);
    setTeruggezet("");
    setVerwijderd(uit?.prullenbak ? { id: uit.prullenbak.id, naam: naamVan(doc) } : null);
    // In een werkgebied hangt de stand van de eenheden aan de lagen: de bepaling hoort nu weer onder *Nog niet
    // geannoteerd*, en dat weet alleen de api (review van #2267).
    if (werkgebiedId) await laad();
  }

  async function zetTerug(item: { id: string; naam: string }) {
    setFout(null);
    try {
      await apiOpslag.terugzetten!(item.id);
      setVerwijderd(null);
      setTeruggezet(item.naam);
      await laad();
    } catch (e) {
      setFout(foutTekst(e, "De annotatie is niet teruggezet."));
    }
  }

  const metWg = !!werkgebiedId;
  const alles = docs ?? [];
  // Door mij bewerkt: een bepaling die nog niet geannoteerd is, heeft niemand bewerkt (de api filtert alleen de lagen).
  const open = wg && !alleenMijn ? openEenheden(wg.eenheden) : [];
  const gezocht = zoek(alles, term);
  const getoond = gezocht.filter((d) => inWeergave(d, weergave));
  const openGetoond = zoekOpen(open, term).filter((e) => openInWeergave(e, weergave));
  const telling = (w: Weergave) =>
    alles.filter((d) => inWeergave(d, w)).length + open.filter((e) => openInWeergave(e, w)).length;
  const leeg = alles.length === 0 && open.length === 0;
  const kaart = (d: DocumentSamenvatting) => (
    <AnnotatieKaart key={d.slug} doc={d} werkgebiedId={werkgebiedId} onVerwijder={() => setTeVerwijderen(d)} />
  );

  return (
    <div data-annotatie-overzicht={werkgebiedId ?? ""}>
      <OverzichtBalk
        filters={weergavenVoor(metWg).map((w) => ({ ...w, aantal: telling(w.waarde) }))}
        gekozen={weergave}
        onKies={onWeergave}
        filterLabel="Weergave"
        mijn={alleenMijn}
        onMijn={setAlleenMijn}
        extra={extra}
        zoekterm={term}
        onZoek={setTerm}
        zoekLabel="Zoeken in annotaties"
        placeholder="Zoek op wet, artikel of lid"
      />

      {!leeg && <p className="-mt-2 mb-4 text-xs text-muted">
        {wg && <span className="font-medium text-ink-soft" data-werkgebied-telling>{werkgebiedTelling(wg)}. </span>}
        {uitlegWeergave(weergave, metWg)}
      </p>}

      {fout && <Melding type="fout" className="mb-4">{fout}</Melding>}
      {wg && !wg.volledig && (
        <Melding type="waarschuwing" className="mb-4" data-onvolledig>
          Niet alles van dit werkgebied kon worden gelezen: {wg.open_punten.join(" ")}
        </Melding>
      )}
      {verwijderd && (
        <Melding type="bevestiging" className="mb-4" data-verwijderd-melding>
          De annotatie van {verwijderd.naam} staat in de prullenbak.{" "}
          <MeldingActie onClick={() => void zetTerug(verwijderd)} data-terugzetten>Terugzetten</MeldingActie>
        </Melding>
      )}
      {teruggezet && <Melding type="bevestiging" className="mb-4">De annotatie van {teruggezet} is teruggezet.</Melding>}
      {teVerwijderen && (
        <VerwijderBevestiging bepaling={naamVan(teVerwijderen)}
          haalImpact={() => apiOpslag.verwijderImpact!({ bron_iri: teVerwijderen.bron_iri ?? "", snapshot_id: teVerwijderen.snapshot_id ?? "" })}
          onVerwijder={() => verwijder(teVerwijderen)} onSluit={() => setTeVerwijderen(null)} />
      )}

      {docs === null ? (
        <OverzichtSkelet />
      ) : leeg ? (
        <Leeg kader>
          {metWg && alleenMijn
            ? "Je bewerkte in dit werkgebied nog geen annotatie."
            : metWg
            ? "Dit werkgebied heeft nog geen bronnen om te annoteren. Kies eerst de bronnen per deelvraag."
            : "Nog geen annotaties. Vraag Lex in de werkplek om een artikel te annoteren."}
        </Leeg>
      ) : getoond.length === 0 && openGetoond.length === 0 ? (
        <Leeg kader>{term.trim() ? "Geen annotatie die hierop past." : legeWeergave(weergave)}</Leeg>
      ) : weergave === TE_DOEN ? (
        <OverzichtRaster>{sorteerTeDoen(getoond).map(kaart)}</OverzichtRaster>
      ) : (
        <div className="space-y-6">
          {groepeerMetOpen(getoond, openGetoond).map((regeling) => (
            <section key={regeling.bwbId} data-regeling={regeling.bwbId}>
              <div className="mb-3 flex items-baseline gap-3 border-b border-line pb-2">
                <h2 className="font-display text-base font-semibold text-lint">{regeling.naam}</h2>
                <span className="font-mono text-xs text-faint">{regeling.documenten.length + regeling.open.length}</span>
              </div>
              <OverzichtRaster>
                {regeling.documenten.map(kaart)}
                {regeling.open.map((e) => <OpenKaart key={e.bron_iri} eenheid={e} werkgebiedId={werkgebiedId!} />)}
              </OverzichtRaster>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

/** Een bepaling van het werkgebied zonder laag. Nog niet geannoteerd: annoteren vraag je Lex (de werkgebiedpagina start
 *  Lex niet zelf, F3e). Zonder markeringen: Lex vond er niets; de kaart opent de bepaling. */
function OpenKaart({ eenheid: e, werkgebiedId }: { eenheid: OpenEenheid; werkgebiedId: string }) {
  const nieuw = e.soort === "nieuw";
  return (
    <OverzichtKaart titel={e.label} href={bronPad(e.bron_iri, werkgebiedId)} sub={`${e.regeling} · ${e.bwbId}`}
      data-open-eenheid={e.soort}
      status={<StatusLabel toon={nieuw ? "neutraal" : "groen"}>{nieuw ? "Nog niet geannoteerd" : "Geen markeringen"}</StatusLabel>}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
        {nieuw ? (
          <VraagLexKnop onderwerp={{ soort: "bepaling", bron_iri: e.bron_iri, label: e.label, werkgebied_id: werkgebiedId }} />
        ) : (
          <span>Geannoteerd; Lex vond hier niets om te markeren.</span>
        )}
      </div>
    </OverzichtKaart>
  );
}
