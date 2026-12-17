"use client";

// Beheer › Kennisbank › Voorstellen (plan contenttoets-bronnen, P4): wat redacteuren bij een contenttoets voorstelden.
// De beheerder neemt in behandeling, neemt op of wijst af; nooit over een voorstel dat hij zelf indiende (vier ogen, de
// api toetst het). Een gepubliceerde regeling neemt hij op in de graaf: het BWB-id op de importlijst (een PR) en de link.

import { useSession } from "next-auth/react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/Button";
import { PaginaKiezer } from "@/components/werkplek/DocumentVenster";
import { Field, Input, Select } from "@/components/ui/Field";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { Lijst, LijstRij, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { FormKnoppen, FormRaster, SettingGroup } from "@/components/ui/SettingRow";
import { Uitklap } from "@/components/ui/Uitklap";
import { aantal } from "@/lib/aantal";
import { beslisKennisvoorstel, foutTekst, haalVoorstelPaginas, lijstBeheerKennisvoorstellen } from "@/lib/api";
import { datumKort } from "@/lib/datum";
import { KENNIS_SOORTEN, KENNIS_SOORT_LABEL, kennisFout, type EigenDocument, type KennisSoort } from "@/lib/documenten";
import {
  VOORSTELSTATUS_LABEL, VOORSTELSTATUS_TOON, isOpen, kennisRegel, voorstelBestandUrl, type BeheerBesluit, type Kennisvoorstel,
} from "@/lib/kennisvoorstel";

type Filter = "open" | "besloten" | "alle";
const FILTER_LABEL: Record<Filter, string> = { open: "Open", besloten: "Besloten", alle: "Alle" };

const VOORSTELLEN_UITLEG = "Uit de contenttoets: een redacteur hield een bewering aan op grond van beleid en stelde "
  + "de bron voor. Wie een voorstel indiende, beslist er niet zelf over.";

/** Hoe een gepubliceerde regeling in de graaf komt: de importlijst van de BWB-importer. */
const IMPORTLIJST_UITLEG = "Zet het BWB-id in tools/bwb-import/app/regelingen.txt (een PR) en leg hier de link vast. "
  + "Na de volgende import staat de regeling in de kennisgraaf.";

/** `stukken`: de stukken van de kennisbank (om een nieuwe versie van te kiezen); `onOpgenomen` laadt die lijst opnieuw. */
export function KennisVoorstellen({ stukken = [], onOpgenomen }: { stukken?: readonly EigenDocument[]; onOpgenomen?: () => void }) {
  const { data: sessie } = useSession();
  const ik = sessie?.user?.userid ?? "";
  const [voorstellen, setVoorstellen] = useState<Kennisvoorstel[] | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("open");

  const laad = useCallback(async () => {
    setFout(null);
    try {
      setVoorstellen(await lijstBeheerKennisvoorstellen());
    } catch (e) {
      setFout(foutTekst(e, "De voorstellen konden niet worden geladen."));
    }
  }, []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data-load bij mount, setState na de fetch
    void laad();
  }, [laad]);

  const telling = (f: Filter) => (voorstellen ?? []).filter((v) => f === "alle" || (f === "open") === isOpen(v)).length;
  const zichtbaar = (voorstellen ?? []).filter((v) => filter === "alle" || (filter === "open") === isOpen(v));

  return (
    <div data-kennisvoorstellen-beheer>
      <SettingGroup titel="Voorstellen" count={voorstellen ? telling("open") : undefined} omschrijving={VOORSTELLEN_UITLEG}>
        {voorstellen === null ? <LaadStand wat="De lijst met voorstellen" fout={fout} onOpnieuw={() => void laad()} skelet="rijen" /> : (
          <>
            <KeuzeRij label="Toon">
              {(["open", "besloten", "alle"] as const).map((f) => (
                <FilterChip key={f} gekozen={filter === f} onKies={() => setFilter(f)} data-voorstel-filter={f}>
                  {FILTER_LABEL[f]} {telling(f)}
                </FilterChip>
              ))}
            </KeuzeRij>
            {fout && <Melding type="fout" compact className="mt-3">{fout}</Melding>}
            {!zichtbaar.length ? <Leeg>Geen voorstellen{filter === "open" ? " die op een besluit wachten" : ""}.</Leeg> : (
              <Lijst label="Voorstellen voor de kennis van Lex">
                {zichtbaar.map((v) => (
                  <VoorstelRij key={v.id} v={v} eigen={!!ik && v.indieners.includes(ik)} stukken={stukken}
                    onBesluit={async (b) => {
                      await beslisKennisvoorstel(v.id, b);
                      await laad();
                      if (b.besluit === "opgenomen") onOpgenomen?.();
                    }} />
                ))}
              </Lijst>
            )}
          </>
        )}
      </SettingGroup>
    </div>
  );
}

type Open = "opnemen" | "afwijzen" | "aanvulling" | null;

const BESLUIT_LABEL: Record<string, string> = { opgenomen: "Opgenomen", afgewezen: "Afgewezen", aanvulling: "Aanvulling gevraagd" };

function VoorstelRij({ v, eigen, stukken, onBesluit }: {
  v: Kennisvoorstel; eigen: boolean; stukken: readonly EigenDocument[]; onBesluit: (b: BeheerBesluit) => Promise<void>;
}) {
  const [open, setOpen] = useState<Open>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  async function doe(b: BeheerBesluit) {
    setBezig(true);
    setFout(null);
    try {
      await onBesluit(b);
      setOpen(null);
    } catch (e) {
      setFout(foutTekst(e, "Het besluit is niet vastgelegd."));
    } finally {
      setBezig(false);
    }
  }
  const soort = v.bronsoort === "regeling" ? "Gepubliceerde regeling · importverzoek voor de graaf" : "Document voor de kennisbank";
  const kanBeslissen = isOpen(v) && !eigen;

  return (
    <LijstRij data-kennisvoorstel={v.id}
      titel={<span className="font-medium">{v.titel}</span>}
      status={eigen && isOpen(v) ? <StatusLabel toon="neutraal">Eigen voorstel</StatusLabel>
        : <StatusLabel toon={VOORSTELSTATUS_TOON[v.status]}>{VOORSTELSTATUS_LABEL[v.status]}</StatusLabel>}
      meta={<>
        {[soort, `voorgesteld door ${v.indieners.join(", ")}`, datumKort(v.ingediend_op), aantal(v.aantal_toetsen, "toets", "toetsen")]
          .join(" · ")}
        {v.gegevens.url && <span className="block truncate">{v.gegevens.url}</span>}
        {v.gegevens.kennis && <span className="block" data-kennisvoorstel-kennis>{kennisRegel(v.gegevens.kennis)}</span>}
        {v.besluit && (
          <span className="block" data-kennisvoorstel-besluit>
            {BESLUIT_LABEL[v.besluit.besluit] ?? v.besluit.besluit} door {v.besluit.door} op {datumKort(v.besluit.op)}
            {v.besluit.reden ? `: ${v.besluit.reden}` : ""}{v.besluit.link ? ` · ${v.besluit.link}` : ""}
          </span>
        )}
        {eigen && isOpen(v) && <span className="block">Een andere beheerder beslist over dit voorstel.</span>}
      </>}
      acties={kanBeslissen && !open ? (
        <>
          {v.status === "ingediend" && (
            <Button size="sm" variant="secondary" disabled={bezig} onClick={() => void doe({ besluit: "in_behandeling" })}
              data-kennisvoorstel-behandelen>In behandeling nemen</Button>
          )}
          <Button size="sm" onClick={() => setOpen("opnemen")} data-kennisvoorstel-opnemen>
            {v.bronsoort === "regeling" ? "Opgenomen in de graaf…" : "Opnemen…"}</Button>
          <Button size="sm" variant="secondary" onClick={() => setOpen("aanvulling")} data-kennisvoorstel-aanvulling>Aanvulling vragen…</Button>
          <Button size="sm" variant="afwijzen" onClick={() => setOpen("afwijzen")} data-kennisvoorstel-afwijzen>Afwijzen…</Button>
        </>
      ) : undefined}>
      <div className="w-full space-y-2">
        <Uitklap samenvatting={`Waar het vandaan komt (${aantal(v.herkomst.length, "bewering", "beweringen")})`}>
          <ul className="mt-1 space-y-1.5 text-sm text-ink">
            {v.herkomst.map((h) => (
              <li key={`${h.gesprek_id}:${h.run_id}:${h.nr}`} data-kennisvoorstel-herkomst>
                “{h.citaat}”{h.toelichting && <span className="block text-xs text-muted">{h.toelichting}</span>}
                {h.passage && (
                  <span className="block text-xs text-muted">
                    {v.gegevens.eenheid === "blok" ? "Blok" : "Pagina"} {h.passage.pagina}{h.passage.tekst ? `: “${h.passage.tekst}”` : ""}
                  </span>
                )}
                <span className="block text-2xs text-muted">{h.door} · {datumKort(h.op)}{h.peildatum ? ` · peildatum ${h.peildatum}` : ""}</span>
              </li>
            ))}
          </ul>
        </Uitklap>
        {v.bronsoort === "document" && v.status !== "teruggetrokken" && <DocumentLezen v={v} />}
        {open === "opnemen" && v.bronsoort === "regeling" && <OpnemenGraaf bezig={bezig} onAnnuleer={() => setOpen(null)} onBevestig={(link, reden) => void doe({ besluit: "opgenomen", link, reden })} />}
        {open === "opnemen" && v.bronsoort === "document" && <OpnemenKennisbank v={v} stukken={stukken} bezig={bezig}
          onAnnuleer={() => setOpen(null)} onBevestig={(b) => void doe({ besluit: "opgenomen", ...b })} />}
        {open === "afwijzen" && <RedenFormulier bezig={bezig} knop="Afwijzen" afwijzen onAnnuleer={() => setOpen(null)}
          onBevestig={(reden) => void doe({ besluit: "afgewezen", reden })} />}
        {open === "aanvulling" && <RedenFormulier bezig={bezig} knop="Aanvulling vragen" verplicht label="Wat moet de indiener aanvullen? (de indiener ziet het)"
          onAnnuleer={() => setOpen(null)} onBevestig={(reden) => void doe({ besluit: "aanvulling", reden })} />}
        {fout && <Melding type="fout" compact>{fout}</Melding>}
      </div>
    </LijstRij>
  );
}

function OpnemenGraaf({ bezig, onBevestig, onAnnuleer }: {
  bezig: boolean; onBevestig: (link: string, reden: string) => void; onAnnuleer: () => void;
}) {
  const [link, setLink] = useState("");
  const [reden, setReden] = useState("");
  return (
    <div className="space-y-2" data-kennisvoorstel-opnemen-formulier>
      <Melding type="uitleg" compact>{IMPORTLIJST_UITLEG}</Melding>
      <Field label="Link naar de PR op de importlijst" required>
        <Input value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://github.com/…/pull/…" maxLength={500} data-link />
      </Field>
      <Field label="Toelichting" hint="optioneel; de indiener ziet haar">
        <Input value={reden} onChange={(e) => setReden(e.target.value)} maxLength={500} />
      </Field>
      <FormKnoppen>
        <Button size="sm" disabled={!/^https:\/\/\S+$/.test(link.trim()) || bezig} onClick={() => onBevestig(link.trim(), reden.trim())}
          data-kennisvoorstel-bevestig>{bezig ? "Bezig…" : "Opgenomen in de graaf"}</Button>
        <Button size="sm" variant="secondary" onClick={onAnnuleer}>Annuleren</Button>
      </FormKnoppen>
    </div>
  );
}

/** Een besluit met een reden: afwijzen (optioneel), of een aanvulling vragen (`verplicht`: de knop staat uit zolang het
 *  veld leeg is). */
function RedenFormulier({ bezig, knop, label = "Reden (optioneel, de indiener ziet haar)", afwijzen = false, verplicht = false, onBevestig, onAnnuleer }: {
  bezig: boolean; knop: string; label?: string; afwijzen?: boolean; verplicht?: boolean; onBevestig: (reden: string) => void;
  onAnnuleer: () => void;
}) {
  const [reden, setReden] = useState("");
  return (
    <div className="space-y-2" data-kennisvoorstel-reden-formulier>
      <Field label={label} required={verplicht}>
        <Input value={reden} onChange={(e) => setReden(e.target.value)} maxLength={500} autoFocus required={verplicht} data-reden />
      </Field>
      <FormKnoppen>
        <Button size="sm" variant={afwijzen ? "afwijzen" : "primary"} disabled={bezig || (verplicht && !reden.trim())}
          onClick={() => onBevestig(reden.trim())}
          data-kennisvoorstel-wijs-af>{bezig ? "Bezig…" : knop}</Button>
        <Button size="sm" variant="secondary" onClick={onAnnuleer}>Annuleren</Button>
      </FormKnoppen>
    </div>
  );
}

/** Na de vrijgave leest de beheerder het document (K9: daarvoor niet): de pagina van de passage, of een andere, en het
 *  origineel. De eerste lezing staat in de audit van het voorstel. */
function DocumentLezen({ v }: { v: Kennisvoorstel }) {
  const eerste = v.herkomst.find((h) => h.passage)?.passage?.pagina ?? 1;
  const totaal = v.gegevens.paginas ?? eerste;
  const [pagina, setPagina] = useState(eerste);
  // De tekst en de fout dragen hun pagina (het sleutelpatroon van `PaginaTekst`): een antwoord van een pagina die je al
  // verliet, komt niet meer in beeld (codereview dec 2026, FC3).
  const [tekst, setTekst] = useState<{ pagina: number; tekst: string } | null>(null);
  const [fout, setFout] = useState<{ pagina: number; tekst: string } | null>(null);
  const gevraagd = useRef(pagina);
  async function lees(n: number) {
    gevraagd.current = n;
    setPagina(n);
    try {
      const [p] = await haalVoorstelPaginas(v.id, n);
      if (gevraagd.current === n) setTekst({ pagina: n, tekst: p?.tekst ?? "" });
    } catch (e) {
      if (gevraagd.current === n) setFout({ pagina: n, tekst: foutTekst(e, "Het document kon niet worden gelezen.") });
    }
  }
  const hier = tekst?.pagina === pagina ? tekst.tekst : null;
  const foutHier = fout?.pagina === pagina ? fout.tekst : null;
  return (
    <Uitklap samenvatting="Document lezen" data-kennisvoorstel-document
      onToggle={(e) => { if ((e.currentTarget as HTMLDetailsElement).open && hier === null && !foutHier) void lees(pagina); }}>
      <div className="mt-2 space-y-2">
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
          <PaginaKiezer nu={pagina} totaal={totaal} onKies={(n) => void lees(n)} />
          <a href={voorstelBestandUrl(v.id)} className="focus-ring ml-auto text-lint underline underline-offset-2">Origineel downloaden</a>
        </div>
        {foutHier ? <Melding type="fout" compact>{foutHier}</Melding>
          : <p className="max-h-64 overflow-y-auto whitespace-pre-wrap rounded-kaart border border-line bg-surface px-3 py-2 text-sm text-ink"
            data-kennisvoorstel-tekst>{hier ?? "Laden…"}</p>}
      </div>
    </Uitklap>
  );
}

/** Een document opnemen in de kennisbank (T3): een kopie met de gegevens uit het voorstel, die de beheerder kan
 *  aanpassen, eventueel als nieuwe versie van een geldend stuk. */
function OpnemenKennisbank({ v, stukken, bezig, onBevestig, onAnnuleer }: {
  v: Kennisvoorstel; stukken: readonly EigenDocument[]; bezig: boolean;
  onBevestig: (b: Omit<BeheerBesluit, "besluit">) => void; onAnnuleer: () => void;
}) {
  const k = v.gegevens.kennis;
  const [titel, setTitel] = useState(v.titel);
  const [soort, setSoort] = useState<KennisSoort>(k?.soort ?? "beleid");
  const [versie, setVersie] = useState(k?.versie ?? "");
  const [datum, setDatum] = useState(k?.datum ?? "");
  const [geldigTot, setGeldigTot] = useState(k?.geldig_tot ?? "");
  const [vervangt, setVervangt] = useState("");
  const [reden, setReden] = useState("");
  const [fout, setFout] = useState<string | null>(null);
  const geldend = stukken.filter((d) => d.status === "klaar");

  function bevestig() {
    const f = kennisFout({ versie, datum, geldigTot });
    if (f) return setFout(f);
    onBevestig({ titel: titel.trim(), kennissoort: soort, versie: versie.trim(), datum, ...(geldigTot ? { geldig_tot: geldigTot } : {}),
      ...(vervangt ? { vervangt } : {}), reden: reden.trim() });
  }

  return (
    <div className="space-y-2" data-kennisvoorstel-opnemen-formulier>
      <Melding type="uitleg" compact>
        Er komt een kopie in de kennisbank, voor iedereen te lezen. Het document van de indiener blijft van hem. Kijk of het
        aan de eisen voldoet: vastgesteld, geen persoonsgegevens, versie en datum.
      </Melding>
      <FormRaster>
        <Field label="Titel" required><Input value={titel} onChange={(e) => setTitel(e.target.value)} maxLength={300} /></Field>
        <Field label="Soort" required>
          <Select value={soort} onChange={(e) => setSoort(e.target.value as KennisSoort)}>
            {KENNIS_SOORTEN.map((x) => <option key={x} value={x}>{KENNIS_SOORT_LABEL[x]}</option>)}
          </Select>
        </Field>
        <Field label="Versie" required><Input value={versie} onChange={(e) => setVersie(e.target.value)} maxLength={40} data-opnemen-versie /></Field>
        <Field label="Datum van het stuk" required><Input type="date" value={datum} onChange={(e) => setDatum(e.target.value)} data-opnemen-datum /></Field>
        <Field label="Geldig tot" hint="leeg = onbepaald"><Input type="date" value={geldigTot} onChange={(e) => setGeldigTot(e.target.value)} /></Field>
        <Field label="Nieuwe versie van" hint="leeg = een nieuw stuk">
          <Select value={vervangt} onChange={(e) => setVervangt(e.target.value)} data-opnemen-vervangt>
            <option value="">Geen: een nieuw stuk</option>
            {geldend.map((d) => <option key={d.id} value={d.id}>{d.titel}{d.kennisbank?.versie ? ` (versie ${d.kennisbank.versie})` : ""}</option>)}
          </Select>
        </Field>
      </FormRaster>
      <Field label="Toelichting" hint="optioneel; de indiener ziet haar">
        <Input value={reden} onChange={(e) => setReden(e.target.value)} maxLength={500} />
      </Field>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      <FormKnoppen>
        <Button size="sm" disabled={bezig} onClick={bevestig} data-kennisvoorstel-neem-op>{bezig ? "Bezig…" : "Opnemen in de kennisbank"}</Button>
        <Button size="sm" variant="secondary" onClick={onAnnuleer}>Annuleren</Button>
      </FormKnoppen>
    </div>
  );
}
