"use client";

// Behouden op beleid (plan contenttoets-bronnen, P2): bij een bevinding "niet in de bron" houdt de redacteur de bewering
// aan en wijst hij de bron aan. Dat maakt een kennisvoorstel, dat een beheerder beoordeelt. Het formulier en de stand van
// het voorstel; het paneel (`ContenttoetsPaneel`) zet ze bij de bevinding.

import { useEffect, useRef, useState } from "react";

import { KennisEisen } from "@/components/account/KennisEisen";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import { StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { FormKnoppen, FormRaster } from "@/components/ui/SettingRow";
import { foutTekst, haalDocument, lijstDocumenten, uploadDocument } from "@/lib/api";
import {
  BESTANDSTYPEN, KENNIS_SOORTEN, KENNIS_SOORT_LABEL, UPLOAD_MELDING, isGedeeld, toetsBestand, type EigenDocument, type KennisSoort,
} from "@/lib/documenten";
import {
  VOORSTELSTATUS_LABEL, VOORSTELSTATUS_TOON, documentFout, isOpen, regelingFout, statusZin, type DocumentBron, type Kennisvoorstel,
  type RegelingBron,
} from "@/lib/kennisvoorstel";

/** De bron en de toelichting die het formulier aan het paneel geeft. */
export interface BehoudenInvoer { bron: RegelingBron | DocumentBron; toelichting: string }

/** Waar de regel staat (plan §De stroom, stap 2): een gepubliceerde regeling, een stuk dat al in Lex staat, of een nieuw
 *  bestand (eerst een privédocument, langs de gewone controle). */
type Keuze = "regeling" | "bestaand" | "nieuw";
const KEUZES: readonly { k: Keuze; titel: string; uitleg: string }[] = [
  { k: "regeling", titel: "Een gepubliceerde regeling", uitleg: "Een BWB-id, citeertitel of link naar wetten.overheid.nl. Dan wordt het een verzoek om de regeling in de kennisgraaf te importeren." },
  { k: "bestaand", titel: "Een document dat al in Lex staat", uitleg: "Een van je eigen documenten, of een document dat in een werkgebied gedeeld is." },
  { k: "nieuw", titel: "Een nieuw bestand", uitleg: "PDF met tekstlaag, Word, TXT of Markdown. Het wordt eerst een privédocument van jou." },
];

/** Hoe vaak en hoe snel het formulier de verwerking van een nieuw bestand volgt. */
const PEIL_MS = 1500;
const PEIL_MAX = 40;

/** Annuleren of sluiten tijdens het uploaden of peilen: de lopende stap stopt stil, er wordt niets ingediend. */
const AFGEBROKEN = Symbol("afgebroken");

export function BehoudenFormulier({ nr, onIndienen, onAnnuleer }: {
  nr: number; onIndienen: (invoer: BehoudenInvoer) => Promise<void>; onAnnuleer: () => void;
}) {
  const [keuze, setKeuze] = useState<Keuze>("regeling");
  const [link, setLink] = useState("");
  const [citeertitel, setCiteertitel] = useState("");
  const [documenten, setDocumenten] = useState<EigenDocument[] | null>(null);
  const [documentId, setDocumentId] = useState("");
  const [bestand, setBestand] = useState<File | null>(null);
  const [d, setD] = useState({ titel: "", pagina: "", passage: "", soort: "beleid" as KennisSoort, versie: "", datum: "",
    geldigTot: "", vaststeller: "" });
  const [toelichting, setToelichting] = useState("");
  const [vrijgave, setVrijgave] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState<string | null>(null);
  const zet = (veld: keyof typeof d) => (e: { target: { value: string } }) => setD({ ...d, [veld]: e.target.value });
  // *Annuleren* (of het formulier dat verdwijnt) breekt een lopende upload af: elke peilronde en het indienen kijken
  // hiernaar (codereview dec 2026, FC1). Een geüpload bestand blijft staan bij Mijn documenten.
  const afgebroken = useRef(false);
  useEffect(() => () => { afgebroken.current = true; }, []);
  const doorgaan = () => { if (afgebroken.current) throw AFGEBROKEN; };
  const annuleer = () => { afgebroken.current = true; onAnnuleer(); };

  useEffect(() => {
    if (keuze !== "bestaand" || documenten) return;
    let levend = true;
    lijstDocumenten().then((x) => levend && setDocumenten(x.filter((doc) => doc.status === "klaar" && doc.scope !== "platform")))
      .catch((e) => levend && setFout(foutTekst(e, "Je documenten konden niet worden geladen.")));
    return () => { levend = false; };
  }, [keuze, documenten]);

  /** Een nieuw bestand: uploaden als privédocument en wachten tot het verwerkt is. */
  async function upload(b: File): Promise<string> {
    setBezig("Uploaden…");
    let doc = await uploadDocument(b);
    doorgaan();
    setBezig("Verwerken…");
    for (let i = 0; i < PEIL_MAX && doc.status !== "klaar" && doc.status !== "geweigerd"; i++) {
      await new Promise((r) => setTimeout(r, PEIL_MS));
      doorgaan();
      doc = await haalDocument(doc.id);
      doorgaan();
    }
    if (doc.status === "geweigerd") throw new Error(doc.weigerreden || "Het bestand is geweigerd.");
    if (doc.status !== "klaar") throw new Error("Het bestand wordt nog verwerkt. Probeer het zo opnieuw; het staat bij Mijn documenten.");
    return doc.id;
  }

  async function verstuur() {
    setFout(null);
    if (keuze === "regeling") {
      // Eén veld voor een BWB-id of een link: wat met BWBR begint is het id, de rest een link.
      const id = /^BWBR/i.test(link.trim()) ? link.trim() : "";
      const url = id ? "" : link.trim();
      const f = regelingFout({ bwb_id: id, url, citeertitel });
      if (f) return setFout(f);
      return doe(async () => ({ soort: "regeling", bwb_id: id, url, citeertitel: citeertitel.trim() }));
    }
    const f = (keuze === "bestaand" && !documentId ? "Kies het document." : null)
      ?? (keuze === "nieuw" && !bestand ? "Kies een bestand." : null)
      ?? (keuze === "nieuw" && bestand ? toetsBestand(bestand, null) : null)
      ?? documentFout(d);
    if (f) return setFout(f);
    return doe(async () => ({
      soort: "document", document_id: keuze === "nieuw" ? await upload(bestand!) : documentId,
      pagina: Number(d.pagina), passage: d.passage.trim(), titel: d.titel.trim(), kennissoort: d.soort, versie: d.versie.trim(),
      datum: d.datum, ...(d.geldigTot ? { geldig_tot: d.geldigTot } : {}), vaststeller: d.vaststeller.trim(),
    }));
  }

  async function doe(bron: () => Promise<RegelingBron | DocumentBron>) {
    afgebroken.current = false;
    setBezig("Bezig…");
    try {
      const b = await bron();
      doorgaan();
      setBezig("Bezig…");
      await onIndienen({ bron: b, toelichting: toelichting.trim() });
    } catch (e) {
      if (e !== AFGEBROKEN) setFout(foutTekst(e, "Het voorstel is niet ingediend."));
    } finally {
      if (!afgebroken.current) setBezig(null);
    }
  }

  return (
    <form className="space-y-3 pt-1" data-behouden-formulier={nr} onSubmit={(e) => { e.preventDefault(); void verstuur(); }}>
      <fieldset className="space-y-1.5">
        <legend className="mb-1 text-sm font-medium text-ink">Waar staat de regel?</legend>
        {KEUZES.map((x) => (
          <label key={x.k} className={`flex cursor-pointer gap-2 rounded-kaart border px-3 py-2 ${keuze === x.k ? "border-lint bg-surface" : "border-line"}`}>
            <input type="radio" name={`behouden-bron-${nr}`} className="mt-1" checked={keuze === x.k}
              onChange={() => setKeuze(x.k)} data-behouden-keuze={x.k} />
            <span><span className="block text-sm font-medium text-ink">{x.titel}</span><span className="block text-xs text-muted">{x.uitleg}</span></span>
          </label>
        ))}
      </fieldset>
      {keuze === "regeling" ? (
        <>
          <Field label="BWB-id of link naar wetten.overheid.nl" hint="bijvoorbeeld BWBR0024096">
            <Input value={link} onChange={(e) => setLink(e.target.value)} maxLength={500} data-behouden-link />
          </Field>
          <Field label="Citeertitel" hint="als je het id niet weet">
            <Input value={citeertitel} onChange={(e) => setCiteertitel(e.target.value)} maxLength={300} data-behouden-titel />
          </Field>
        </>
      ) : (
        <>
          {keuze === "bestaand" ? (
            <Field label="Document" required>
              <Select value={documentId} onChange={(e) => setDocumentId(e.target.value)} data-behouden-document>
                <option value="">{documenten === null ? "Laden…" : documenten.length ? "Kies een document" : "Je hebt geen document dat klaar is"}</option>
                {(documenten ?? []).map((doc) => <option key={doc.id} value={doc.id}>{doc.titel}{isGedeeld(doc) ? " (gedeeld)" : ""}</option>)}
              </Select>
            </Field>
          ) : (
            <Field label="Bestand" required hint={UPLOAD_MELDING}>
              <Input type="file" accept={BESTANDSTYPEN} onChange={(e) => setBestand(e.target.files?.[0] ?? null)} data-behouden-bestand />
            </Field>
          )}
          <FormRaster>
            <Field label="Pagina of blok" required>
              <Input value={d.pagina} onChange={zet("pagina")} inputMode="numeric" maxLength={5} data-behouden-pagina />
            </Field>
            <Field label="Vastgesteld door" required hint="bijvoorbeeld het MT">
              <Input value={d.vaststeller} onChange={zet("vaststeller")} maxLength={300} data-behouden-vaststeller />
            </Field>
            <Field label="Versie" required>
              <Input value={d.versie} onChange={zet("versie")} maxLength={40} data-behouden-versie />
            </Field>
            <Field label="Datum van vaststelling" required>
              <Input type="date" value={d.datum} onChange={zet("datum")} data-behouden-datum />
            </Field>
            <Field label="Geldig tot" hint="leeg = onbepaald">
              <Input type="date" value={d.geldigTot} onChange={zet("geldigTot")} data-behouden-geldig-tot />
            </Field>
            <Field label="Soort">
              <Select value={d.soort} onChange={(e) => setD({ ...d, soort: e.target.value as KennisSoort })} data-behouden-soort>
                {KENNIS_SOORTEN.map((x) => <option key={x} value={x}>{KENNIS_SOORT_LABEL[x]}</option>)}
              </Select>
            </Field>
          </FormRaster>
          <Field label="Titel" hint="leeg = de titel van het document">
            <Input value={d.titel} onChange={zet("titel")} maxLength={300} data-behouden-doctitel />
          </Field>
          <Field label="De passage" hint="optioneel, letterlijk of kort">
            <Textarea value={d.passage} onChange={zet("passage")} rows={2} maxLength={2000} data-behouden-passage />
          </Field>
        </>
      )}
      <Field label="Welke regel staat daar, en waarom geldt hij?">
        <Textarea value={toelichting} onChange={(e) => setToelichting(e.target.value)} rows={2} maxLength={2000}
          data-behouden-toelichting />
      </Field>
      <KennisEisen />
      <label className="flex items-start gap-2 text-sm text-ink">
        <input type="checkbox" className="mt-1" checked={vrijgave} onChange={(e) => setVrijgave(e.target.checked)} data-behouden-vrijgave />
        <span>De bron voldoet aan de eisen. Ik geef haar met het citaat van de bewering vrij voor beoordeling door een beheerder{keuze === "regeling" ? "" : "; die ziet dan de inhoud van het document"}.</span>
      </label>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      <FormKnoppen>
        <Button size="sm" type="submit" disabled={!vrijgave || !!bezig} data-behouden-indienen>{bezig ?? "Voorstel indienen"}</Button>
        <Button size="sm" variant="secondary" type="button" onClick={annuleer}>Annuleren</Button>
      </FormKnoppen>
    </form>
  );
}

/** De stand van het voorstel bij de bevinding: wat er gebeurde, en zolang het open is *Terugtrekken*. */
export function VoorstelStand({ voorstel, onTerugtrekken, onOpnieuw }: {
  voorstel: Kennisvoorstel; onTerugtrekken: () => Promise<void>;
  /** Na opname (P5): een nieuwe toets van dezelfde tekst klaarzetten in het invoerveld; zonder werkplek geen knop. */
  onOpnieuw?: () => void;
}) {
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  const type = voorstel.status === "opgenomen" ? "bevestiging" : voorstel.status === "afgewezen" ? "waarschuwing" : "uitleg";
  return (
    <div className="space-y-2" data-voorstel-stand={voorstel.status}>
      <Melding type={type} compact>
        <span className="mr-1.5">{statusZin(voorstel)}</span>
        <StatusLabel toon={VOORSTELSTATUS_TOON[voorstel.status]} klein>{VOORSTELSTATUS_LABEL[voorstel.status]}</StatusLabel>
        {voorstel.status === "opgenomen" && (
          <span className="mt-1 block text-xs text-muted">Het oordeel van Lex blijft staan: de bron stond toen niet in wat Lex kon lezen.</span>
        )}
      </Melding>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      {voorstel.status === "opgenomen" && onOpnieuw && (
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="secondary" onClick={onOpnieuw} data-voorstel-opnieuw>Opnieuw toetsen</Button>
          <span className="text-2xs text-muted">zet een nieuwe toets van dezelfde tekst klaar in het invoerveld; dit rapport blijft staan</span>
        </div>
      )}
      {isOpen(voorstel) && (
        <Button size="sm" variant="secondary" disabled={bezig} data-voorstel-terugtrekken
          onClick={async () => {
            setBezig(true);
            setFout(null);
            try { await onTerugtrekken(); } catch (e) { setFout(foutTekst(e, "Het voorstel is niet teruggetrokken.")); } finally { setBezig(false); }
          }}>
          {bezig ? "Bezig…" : "Voorstel terugtrekken"}
        </Button>
      )}
    </div>
  );
}
