"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { KennisEisen } from "@/components/account/KennisEisen";
import { KennisVoorstellen } from "@/components/admin/KennisVoorstellen";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { Lijst, LijstRij, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { FormKnoppen, FormRaster, SettingGroup } from "@/components/ui/SettingRow";
import {
  foutTekst, haalDocument, herbeoordeelKennisstuk, lijstBeheerKennisbank, trekKennisstukIn, uploadKennisstuk, wijzigKennisstuk,
  type KennisUpload, type KennisWijziging,
} from "@/lib/api";
import { datumKort } from "@/lib/datum";
import {
  BESTANDSTYPEN, FASE_LABEL, KENNIS_SOORTEN, kennisFout, KENNIS_SOORT_LABEL, UPLOAD_MELDING, faseToon, grootteTekst, omvangTekst, kennisMeta, loopt,
  nietMeerGeldig, teHerbeoordelen, verwijzingenRegel, type EigenDocument, type KennisSoort,
} from "@/lib/documenten";

/** Hoe vaak en hoe snel de tab de verwerking van een net geüpload stuk volgt. */
const PEIL_MS = 1500;
const PEIL_MAX = 40;

/** Beheer › Kennisbank (ADR-019 plan fase 5, 5f; spoor E D6, D8): een stuk uploaden met versie, datum en soort; een nieuwe
 *  versie die de vorige intrekt zodra ze klaar is; versie, datum, geldigheid en soort wijzigen; en intrekken met een reden
 *  (de inhoud blijft, voor een oud citaat). Achter het admin-token; elke handeling vraagt een beheerder met 2FA. */
export function KennisbankBeheerPanel() {
  const [stukken, setStukken] = useState<EigenDocument[] | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [melding, setMelding] = useState<string | null>(null);
  const [nieuw, setNieuw] = useState(false);
  // Actueel houden (plan contenttoets-bronnen, P7): alleen de stukken waarvan de herbeoordeling vandaag of eerder is.
  const [alleenHerbeoordelen, setAlleenHerbeoordelen] = useState(false);

  const laad = useCallback(async () => {
    setFout(null);
    try {
      setStukken(await lijstBeheerKennisbank());
    } catch (e) {
      setFout(foutTekst(e, "De kennisbank kon niet worden geladen."));
    }
  }, []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data-load bij mount, setState na de fetch
    void laad();
  }, [laad]);

  // Een net geüpload stuk wordt op de achtergrond verwerkt: volg het tot de status vaststaat, en laad dan de lijst (een
  // nieuwe versie trekt pas dan de vorige in).
  const levend = useRef(true);
  useEffect(() => () => { levend.current = false; }, []);
  const volg = useCallback(async (id: string) => {
    for (let i = 0; i < PEIL_MAX && levend.current; i++) {
      await new Promise((r) => setTimeout(r, PEIL_MS));
      const d = await haalDocument(id).catch(() => null);
      if (d && !loopt(d.status)) break;
    }
    if (levend.current) await laad();
  }, [laad]);

  async function upload(bestand: File, gegevens: KennisUpload) {
    const d = await uploadKennisstuk(bestand, gegevens);
    setMelding(d.bestond ? `${d.titel} staat al in de kennisbank.` : `${d.titel} wordt verwerkt.`);
    await laad();
    if (!d.bestond) void volg(d.id);
  }

  return (
    <div data-kennisbank-beheer>
      {melding && <Melding type="bevestiging" compact className="mb-4">{melding}</Melding>}
      <SettingGroup titel="Kennisbank" count={stukken?.filter((d) => d.status !== "ingetrokken").length}
        omschrijving={`Beleid en handleidingen voor iedereen. Lex zoekt erin naast de wet, en noemt titel en versie. Een nieuwe versie trekt de vorige in zodra ze verwerkt is; een ingetrokken versie blijft te lezen voor oude citaten. ${UPLOAD_MELDING}`}
        acties={!nieuw ? <Button size="sm" onClick={() => setNieuw(true)} data-kennisbank-nieuw>Stuk toevoegen</Button> : undefined}>
        <KennisEisen className="mb-4" />
        {nieuw && (
          <div className="mb-4">
            <KennisFormulier knop="Toevoegen" onAnnuleer={() => setNieuw(false)}
              onVerstuur={async (b, g) => { await upload(b, g); setNieuw(false); }} />
          </div>
        )}
        {stukken === null ? <LaadStand wat="De kennisbank" fout={fout} onOpnieuw={() => void laad()} skelet="rijen" />
          : !stukken.length ? <Leeg>De kennisbank is nog leeg.</Leeg> : (
            <>
              {fout && <Melding type="fout" compact className="mb-3">{fout}</Melding>}
              <KeuzeRij label="Toon">
                <FilterChip gekozen={!alleenHerbeoordelen} onKies={() => setAlleenHerbeoordelen(false)} data-kennisbank-filter="alle">
                  Alle {stukken.length}</FilterChip>
                <FilterChip gekozen={alleenHerbeoordelen} onKies={() => setAlleenHerbeoordelen(true)} data-kennisbank-filter="herbeoordelen">
                  Te herbeoordelen {stukken.filter((d) => teHerbeoordelen(d)).length}</FilterChip>
              </KeuzeRij>
              {alleenHerbeoordelen && !stukken.some((d) => teHerbeoordelen(d)) && <Leeg>Geen stuk hoeft nu opnieuw bekeken te worden.</Leeg>}
              <Lijst label="Stukken in de kennisbank">
                {stukken.filter((d) => !alleenHerbeoordelen || teHerbeoordelen(d)).map((d) => (
                  <KennisRij key={d.id} d={d} stukken={stukken}
                    onUpload={upload}
                    onHerbeoordeeld={async () => { const n = await herbeoordeelKennisstuk(d.id); setMelding(`${n.titel} is opnieuw bekeken.`); await laad(); }}
                    onWijzig={async (w) => { const n = await wijzigKennisstuk(d.id, w); setMelding(`${n.titel} is bijgewerkt.`); await laad(); }}
                    onTrekIn={async (reden) => { await trekKennisstukIn(d.id, reden); setMelding(`${d.titel} is ingetrokken.`); await laad(); }} />
                ))}
              </Lijst>
            </>
          )}
      </SettingGroup>
      <div className="mt-8"><KennisVoorstellen stukken={stukken ?? []} onOpgenomen={() => void laad()} /></div>
    </div>
  );
}

type Open = "versie" | "wijzig" | "intrekken" | null;

function KennisRij({ d, stukken, onUpload, onWijzig, onTrekIn, onHerbeoordeeld }: {
  d: EigenDocument; stukken: readonly EigenDocument[];
  onUpload: (b: File, g: KennisUpload) => Promise<void>;
  onHerbeoordeeld: () => Promise<void>;
  onWijzig: (w: KennisWijziging) => Promise<void>;
  onTrekIn: (reden: string) => Promise<void>;
}) {
  const [open, setOpen] = useState<Open>(null);
  const k = d.kennisbank;
  const opvolger = k?.vervangen_door ? stukken.find((x) => x.id === k.vervangen_door) : undefined;
  const ingetrokken = d.status === "ingetrokken";
  const verwijzingen = d.status === "klaar" ? verwijzingenRegel(k?.verwijzingen) : null;
  const herbeoordelen = teHerbeoordelen(d);
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  return (
    <LijstRij data-kennisbank-stuk={d.id}
      titel={<span className="font-medium">{d.titel}</span>}
      status={<StatusLabel toon={!ingetrokken && (nietMeerGeldig(k) || herbeoordelen) ? "geel" : faseToon(d.status)}>
        {!ingetrokken && nietMeerGeldig(k) ? "Niet meer geldig" : herbeoordelen ? "Herbeoordelen" : FASE_LABEL[d.status]}</StatusLabel>}
      meta={<>
        {[kennisMeta(k), omvangTekst(d), grootteTekst(d.grootte),
          k?.geupload_door ? `geüpload door ${k.geupload_door}` : null,
          k?.voorstel_id ? "uit een voorstel bij de contenttoets" : null].filter(Boolean).join(" · ")}
        {d.status === "geweigerd" && d.weigerreden && <span className="block text-fout">{d.weigerreden}</span>}
        {fout && <span className="block text-fout">{fout}</span>}
        {verwijzingen && (
          <span className="block" data-kennisbank-verwijzingen={verwijzingen.klopt ? "kloppen" : "kloppen-niet"}>
            {verwijzingen.klopt ? verwijzingen.tekst
              : <StatusLabel toon="geel" klein>{verwijzingen.tekst}</StatusLabel>}
          </span>
        )}
        {ingetrokken && (
          <span className="block" data-kennisbank-ingetrokken>
            Ingetrokken{k?.ingetrokken_op ? ` op ${datumKort(k.ingetrokken_op)}` : ""}{k?.ingetrokken_door ? ` door ${k.ingetrokken_door}` : ""}
            {k?.intrekreden ? `: ${k.intrekreden}` : ""}{opvolger ? `. Vervangen door ${opvolger.titel}${opvolger.kennisbank?.versie ? ` (versie ${opvolger.kennisbank.versie})` : ""}.` : ""}
          </span>
        )}
      </>}
      acties={d.status === "klaar" && !open ? (
        <>
          <Button size="sm" variant="secondary" onClick={() => setOpen("versie")} data-kennisbank-versie>Nieuwe versie…</Button>
          <Button size="sm" variant="secondary" onClick={() => setOpen("wijzig")} data-kennisbank-wijzig>Wijzigen…</Button>
          {herbeoordelen && (
            <Button size="sm" variant="secondary" disabled={bezig} data-kennisbank-herbeoordeeld
              onClick={async () => {
                setBezig(true);
                setFout(null);
                try { await onHerbeoordeeld(); } catch (e) { setFout(foutTekst(e, "Het stuk is niet bijgewerkt.")); } finally { setBezig(false); }
              }}>{bezig ? "Bezig…" : "Herbeoordeeld"}</Button>
          )}
          <Button size="sm" variant="afwijzen" onClick={() => setOpen("intrekken")} data-kennisbank-intrekken>Intrekken…</Button>
        </>
      ) : undefined}>
      {open === "versie" && (
        <KennisFormulier knop="Nieuwe versie toevoegen" vervangt={d} onAnnuleer={() => setOpen(null)}
          onVerstuur={async (b, g) => { await onUpload(b, g); setOpen(null); }} />
      )}
      {open === "wijzig" && <WijzigFormulier d={d} onAnnuleer={() => setOpen(null)} onBewaar={async (w) => { await onWijzig(w); setOpen(null); }} />}
      {open === "intrekken" && <IntrekFormulier onAnnuleer={() => setOpen(null)} onBevestig={async (r) => { await onTrekIn(r); setOpen(null); }} />}
    </LijstRij>
  );
}

/** De uitleg bij *Geldig vanaf* (ADR-020 R3): de beoordelaar vult het in, leeg is onbekend, de datum is geen terugval. */
const GELDIG_VANAF_HINT = "leeg = onbekend; Lex rekent niet met de datum van het stuk";

/** Hetzelfde stuk per actie: een fout van de api komt in de melding van het formulier, niet als chatbericht. */
function useActie() {
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  async function doe(f: () => Promise<void>, anders: string) {
    setBezig(true);
    setFout(null);
    try {
      await f();
    } catch (e) {
      setFout(foutTekst(e, anders));
    } finally {
      setBezig(false);
    }
  }
  return { bezig, fout, setFout, doe };
}

function KennisFormulier({ knop, vervangt, onVerstuur, onAnnuleer }: {
  knop: string; vervangt?: EigenDocument;
  onVerstuur: (b: File, g: KennisUpload) => Promise<void>; onAnnuleer: () => void;
}) {
  const [bestand, setBestand] = useState<File | null>(null);
  const [titel, setTitel] = useState(vervangt?.titel ?? "");
  const [versie, setVersie] = useState("");
  const [datum, setDatum] = useState("");
  const [geldigVanaf, setGeldigVanaf] = useState("");
  const [geldigTot, setGeldigTot] = useState("");
  const [soort, setSoort] = useState<KennisSoort>(vervangt?.kennisbank?.soort ?? "beleid");
  const [eigenaar, setEigenaar] = useState(vervangt?.kennisbank?.eigenaar ?? "");
  const { bezig, fout, setFout, doe } = useActie();

  function verstuur() {
    const f = !bestand ? "Kies een bestand." : kennisFout({ versie, datum, geldigVanaf, geldigTot });
    if (f || !bestand) return setFout(f);
    void doe(() => onVerstuur(bestand, { versie: versie.trim(), datum, soort, titel: titel.trim() || undefined,
      geldigVanaf: geldigVanaf || undefined, geldigTot: geldigTot || undefined, vervangt: vervangt?.id,
      eigenaar: eigenaar.trim() || undefined }),
      "Het stuk is niet toegevoegd.");
  }

  return (
    <div className="flex w-full flex-col gap-3" data-kennisbank-formulier>
      {vervangt && <p className="text-sm text-muted">Vervangt versie {vervangt.kennisbank?.versie ?? "?"}; die wordt ingetrokken zodra de nieuwe verwerkt is.</p>}
      <FormRaster>
        <Field label="Bestand" required>
          <Input type="file" accept={BESTANDSTYPEN} data-kennisbank-bestand
            onChange={(e) => setBestand(e.target.files?.[0] ?? null)} />
        </Field>
        <Field label="Titel" hint="leeg = uit het bestand">
          <Input value={titel} onChange={(e) => setTitel(e.target.value)} maxLength={300} data-kennisbank-titel />
        </Field>
        <Field label="Versie" required>
          <Input value={versie} onChange={(e) => setVersie(e.target.value)} maxLength={40} data-kennisbank-versie-veld />
        </Field>
        <Field label="Datum van het stuk" required>
          <Input type="date" value={datum} onChange={(e) => setDatum(e.target.value)} data-kennisbank-datum />
        </Field>
        <Field label="Geldig vanaf" hint={GELDIG_VANAF_HINT}>
          <Input type="date" value={geldigVanaf} onChange={(e) => setGeldigVanaf(e.target.value)} data-kennisbank-geldig-vanaf />
        </Field>
        <Field label="Geldig tot" hint="leeg = onbepaald">
          <Input type="date" value={geldigTot} onChange={(e) => setGeldigTot(e.target.value)} data-kennisbank-geldig-tot />
        </Field>
        <Field label="Soort" required>
          <Select value={soort} onChange={(e) => setSoort(e.target.value as KennisSoort)} data-kennisbank-soort>
            {KENNIS_SOORTEN.map((s) => <option key={s} value={s}>{KENNIS_SOORT_LABEL[s]}</option>)}
          </Select>
        </Field>
        <Field label="Eigenaar in de organisatie" hint="wie het bijhoudt">
          <Input value={eigenaar} onChange={(e) => setEigenaar(e.target.value)} maxLength={300} data-kennisbank-eigenaar />
        </Field>
      </FormRaster>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      <FormKnoppen>
        <Button size="sm" disabled={bezig} onClick={verstuur} data-kennisbank-verstuur>{bezig ? "Bezig…" : knop}</Button>
        <Button size="sm" variant="secondary" onClick={onAnnuleer}>Annuleren</Button>
      </FormKnoppen>
    </div>
  );
}

function WijzigFormulier({ d, onBewaar, onAnnuleer }: {
  d: EigenDocument; onBewaar: (w: KennisWijziging) => Promise<void>; onAnnuleer: () => void;
}) {
  const k = d.kennisbank;
  const [titel, setTitel] = useState(d.titel);
  const [versie, setVersie] = useState(k?.versie ?? "");
  const [datum, setDatum] = useState(k?.datum ?? "");
  const [geldigVanaf, setGeldigVanaf] = useState(k?.geldig_vanaf ?? "");
  const [geldigTot, setGeldigTot] = useState(k?.geldig_tot ?? "");
  const [soort, setSoort] = useState<KennisSoort>(k?.soort ?? "beleid");
  const [eigenaar, setEigenaar] = useState(k?.eigenaar ?? "");
  const [herbeoordelen, setHerbeoordelen] = useState(k?.herbeoordelen_op ?? "");
  const { bezig, fout, setFout, doe } = useActie();

  function bewaar() {
    const f = kennisFout({ versie, datum, geldigVanaf, geldigTot }) ?? (!titel.trim() ? "Vul de titel in." : null);
    if (f) return setFout(f);
    // De herbeoordeling alleen als je haar zelf veranderde: anders volgt ze de einddatum (de api rekent).
    const w: KennisWijziging = { titel: titel.trim(), versie: versie.trim(), datum, soort, eigenaar: eigenaar.trim(),
      ...(geldigVanaf ? { geldig_vanaf: geldigVanaf } : { wis_geldig_vanaf: true }),
      ...(geldigTot ? { geldig_tot: geldigTot } : { wis_geldig_tot: true }),
      ...(herbeoordelen && herbeoordelen !== (k?.herbeoordelen_op ?? "") ? { herbeoordelen_op: herbeoordelen } : {}) };
    void doe(() => onBewaar(w), "Het stuk is niet bijgewerkt.");
  }

  return (
    <div className="flex w-full flex-col gap-3" data-kennisbank-wijzigformulier>
      <FormRaster>
        <Field label="Titel" required><Input value={titel} onChange={(e) => setTitel(e.target.value)} maxLength={300} /></Field>
        <Field label="Versie" required><Input value={versie} onChange={(e) => setVersie(e.target.value)} maxLength={40} /></Field>
        <Field label="Datum van het stuk" required><Input type="date" value={datum} onChange={(e) => setDatum(e.target.value)} /></Field>
        <Field label="Geldig vanaf" hint={GELDIG_VANAF_HINT}>
          <Input type="date" value={geldigVanaf} onChange={(e) => setGeldigVanaf(e.target.value)} data-kennisbank-wijzig-geldig-vanaf />
        </Field>
        <Field label="Geldig tot" hint="leeg = onbepaald">
          <Input type="date" value={geldigTot} onChange={(e) => setGeldigTot(e.target.value)} />
        </Field>
        <Field label="Soort" required>
          <Select value={soort} onChange={(e) => setSoort(e.target.value as KennisSoort)}>
            {KENNIS_SOORTEN.map((s) => <option key={s} value={s}>{KENNIS_SOORT_LABEL[s]}</option>)}
          </Select>
        </Field>
        <Field label="Eigenaar in de organisatie" hint="wie het bijhoudt">
          <Input value={eigenaar} onChange={(e) => setEigenaar(e.target.value)} maxLength={300} data-wijzig-eigenaar />
        </Field>
        <Field label="Herbeoordelen op" hint="leeg = volgt de einddatum">
          <Input type="date" value={herbeoordelen} onChange={(e) => setHerbeoordelen(e.target.value)} data-wijzig-herbeoordelen />
        </Field>
      </FormRaster>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      <FormKnoppen>
        <Button size="sm" disabled={bezig} onClick={bewaar} data-kennisbank-bewaar>{bezig ? "Bezig…" : "Opslaan"}</Button>
        <Button size="sm" variant="secondary" onClick={onAnnuleer}>Annuleren</Button>
      </FormKnoppen>
    </div>
  );
}

function IntrekFormulier({ onBevestig, onAnnuleer }: { onBevestig: (reden: string) => Promise<void>; onAnnuleer: () => void }) {
  const [reden, setReden] = useState("");
  const { bezig, fout, doe } = useActie();
  return (
    <div className="flex w-full flex-col gap-2" data-kennisbank-intrekformulier>
      <Field label="Reden (optioneel, staat in de audit)">
        <Input value={reden} onChange={(e) => setReden(e.target.value)} maxLength={500} autoFocus data-reden />
      </Field>
      <p className="text-xs text-muted">Lex zoekt er daarna niet meer in. De inhoud blijft bewaard, zodat een oud citaat te openen blijft.</p>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      <FormKnoppen>
        <Button size="sm" variant="afwijzen" disabled={bezig}
          onClick={() => void doe(() => onBevestig(reden.trim()), "Het stuk is niet ingetrokken.")} data-kennisbank-trek-in>
          {bezig ? "Bezig…" : "Intrekken"}</Button>
        <Button size="sm" variant="secondary" onClick={onAnnuleer}>Annuleren</Button>
      </FormKnoppen>
    </div>
  );
}
