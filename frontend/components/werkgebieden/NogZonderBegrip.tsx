"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { aantal } from "@/lib/aantal";
import Link from "next/link";

import { Button, LinkButton } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { Select } from "@/components/ui/Field";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { LaadRegel, LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { KlasseLabel } from "@/components/ui/Lijst";
import { MELDING_ACTIE, Melding } from "@/components/ui/Melding";
import { Groep, GroepRij, RIJ_KADER } from "@/components/ui/Pagina";
import {
  KeuzeStap, MarkeringKeuze, MarkeringTermen, SamenMaken, TekstStap, TermHandelingen, TermRegel,
} from "@/components/werkgebieden/MarkeringTermen";
import {
  foutTekst, haalBegrip, haalDekking, haalGroepen, koppelElementen, maakBegrip, zetBuitenBehandeling, zetTerugInBehandeling,
} from "@/lib/api";
import {
  geenBegrip, koppelbaar, perBlok, samenGekozen, termenVoorBegrip, termenZonderBegrip, type TermRij,
} from "@/lib/begrippentabel";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { KOPPELROL_LABEL } from "@/lib/begrippen";
import type { Begrip, BegripSamenvatting, Dekking, GroepenAntwoord, KoppelRol } from "@/lib/types";

const KOPPELROLLEN = Object.keys(KOPPELROL_LABEL) as KoppelRol[];
import { isRevisieConflict } from "@/lib/werkgebied";
import { artefactPad, begripPad } from "@/lib/werkgebiedPaden";

/** *Nog zonder begrip* (plan begrippen-uit-markeringen, S2): wat tussen *Te doen* (de voorstellen van Lex) en de
 *  begrippen in valt – de markeringen die nergens landen, per term en per blok in de volgorde van de methode. Per term drie handelingen, één tegelijk: een begrip maken, koppelen aan
 *  een begrip (ook als waarde), of geen begrip met een reden. Vink je meer termen aan, dan maak je er met *Eén begrip
 *  maken* één begrip van; wat geen begrip kreeg, staat onder *Geen begrip* met *Terughalen* (plan
 *  annotaties-en-begrippen-scheiden A4). Dit is de enige plek waar een begrip uit markeringen ontstaat. Wat Lex moet
 *  doen, vraag je in het gesprek.
 *
 *  Zolang de dekking laadt, staat er een laadregel, zodat de plek niet later verschijnt. Faalt de dekking of de lijst
 *  van voorstellen, dan staat er een `LaadStand` en geen termen: zonder de voorstellen zou een term
 *  die al in een voorstel van Lex zit hier nog eens staan (review 17 dec 2026). Na een handeling zegt een
 *  `aria-live`-regel wat er gebeurde, en de focus gaat naar het blok, want de rij met de knop is dan weg. */
export function NogZonderBegrip({ id, begrippen, onGewijzigd, voor }: {
  id: string;
  begrippen: readonly BegripSamenvatting[];
  /** Na een handeling: de begrippen erboven opnieuw laden. */
  onGewijzigd: () => void;
  /** *Passages toevoegen* aan dit begrip (`?voor=` op de pagina): de markeringen zijn dan de kiezer van het begrip. */
  voor?: string | null;
}) {
  const [dekking, setDekking] = useState<Dekking | null>(null);
  const [groepen, setGroepen] = useState<GroepenAntwoord | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [gekozen, setGekozen] = useState<ReadonlySet<string>>(() => new Set());
  const [geladen, setGeladen] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  const [gemeld, setGemeld] = useState("");
  const blok = useRef<HTMLElement>(null);

  const laad = useCallback(async () => {
    try {
      const [d, g] = await Promise.all([haalDekking(id), haalGroepen(id)]);
      setDekking(d);
      setGroepen(g);
      setFout(null);
    } catch (e) {
      setFout(foutTekst(e, "De lijst met markeringen kon niet worden geladen."));
    }
    setGeladen(true);
  }, [id]);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
  }, [laad]);

  const termen = useMemo(() => termenZonderBegrip(dekking, groepen), [dekking, groepen]);
  // Een afleidingsregel krijgt zijn begrip ("bepalen …") samen met de regel (handleiding 3b): die markeringen staan op de
  // tab Markeringen van de afleidingsregels, niet hier (vraag gebruiker 17 dec 2026).
  const alleBlokken = useMemo(() => perBlok(termen), [termen]);
  const blokken = alleBlokken.filter((b) => b.blok.id !== "regels");
  const regelTermen = alleBlokken.find((b) => b.blok.id === "regels")?.rijen.length ?? 0;
  const geen = useMemo(() => geenBegrip(dekking), [dekking]);
  const doelen = useMemo(() => koppelbaar(begrippen), [begrippen]);
  if (!geladen) return (
    <section className="space-y-4" aria-label="Nog zonder begrip" aria-busy data-nog-zonder-begrip="laadt">
      <LaadRegel>De markeringen zonder begrip worden geteld…</LaadRegel>
    </section>
  );
  if (fout || !dekking) return (
    <section className="space-y-4" aria-label="Nog zonder begrip" data-nog-zonder-begrip="fout">
      <LaadStand wat="De lijst met markeringen" fout={fout ?? "De lijst met markeringen kon niet worden geladen."}
        onOpnieuw={() => void laad()} />
    </section>
  );
  if (voor) return <PassagesToevoegen id={id} begripId={voor} dekking={dekking} groepen={groepen} />;
  const aantalTermen = blokken.reduce((n, b) => n + b.rijen.length, 0);

  const klaar = async (melding: string) => {
    setOpen(null);
    setGekozen(new Set());
    await laad();
    setGemeld(melding);
    blok.current?.focus();
    onGewijzigd();
  };

  return (
    <section ref={blok} tabIndex={-1} className="space-y-4 outline-none" aria-label="Nog zonder begrip" data-nog-zonder-begrip>
      <p className="sr-only" role="status" aria-live="polite">{gemeld}</p>
      {!dekking.volledig && (
        <Melding type="waarschuwing" compact data-dekking-onvolledig="">
          Niet elke bron kon worden gelezen; markeringen daaruit staan er niet bij.
        </Melding>
      )}
      {/* Geen kop met tellingen erboven: de blokken eronder zijn de termen zonder begrip (vraag gebruiker 17 dec 2026). */}
      {aantalTermen === 0 && (
        <Leeg>Elke akkoord bevonden markering heeft een plek: bij een begrip, in een voorstel van Lex, bij haar drager of
          onder <i>Geen begrip</i>.</Leeg>
      )}
      {/* De sleutel volgt de keuze: kies je andere termen, dan begint de voorgestelde naam opnieuw. */}
      {gekozen.size > 1 && <SamenEenBegrip key={[...gekozen].sort((a, b) => a.localeCompare(b)).join("\u0000")} id={id} {...samenGekozen(termen, gekozen)}
        aantalTermen={gekozen.size} onWis={() => setGekozen(new Set())} />}
      <MarkeringTermen blokken={blokken} rij={(r) => (
        <TermRijItem key={r.sleutel} id={id} rij={r} doelen={doelen} open={open === r.sleutel}
          onWissel={() => setOpen((o) => (o === r.sleutel ? null : r.sleutel))} onKlaar={klaar}
          gekozen={gekozen.has(r.sleutel)} onKies={() => setGekozen((g) => {
            const n = new Set(g);
            if (n.has(r.sleutel)) n.delete(r.sleutel); else n.add(r.sleutel);
            return n;
          })} />
      )} />
      {regelTermen > 0 && (
        <Melding type="uitleg" compact data-naar-regelmarkeringen="">
          {aantal(regelTermen, "afleidingsregel staat", "afleidingsregels staan")} nog zonder regel. Een afleidingsregel krijgt
          zijn begrip samen met de regel: <Link href={artefactPad(id, "regels", { deel: "markeringen" })} className={MELDING_ACTIE}>
            Afleidingsregels › Markeringen</Link>.
        </Melding>
      )}
      {geen.length > 0 && <GeenBegrip id={id} elementen={geen} onKlaar={klaar} />}
    </section>
  );
}

function TermRijItem({ id, rij: r, doelen, open, onWissel, onKlaar, gekozen, onKies }: {
  id: string;
  rij: TermRij;
  doelen: readonly BegripSamenvatting[];
  open: boolean;
  onWissel: () => void;
  onKlaar: (melding: string) => Promise<void>;
  gekozen: boolean;
  onKies: () => void;
}) {
  const router = useRouter();
  return (
    <TermRegel rij={r} uitklap={{ open, onWissel, label: `${r.naam}: markeringen en handelingen` }}
      vink={{ aan: gekozen, onZet: onKies, label: `Kies de term “${r.naam}” voor één begrip` }}
      onder={open ? <TermHandelingen rij={r} handelingen={[
        // Een nieuw begrip opent meteen: de uitwerking (definitie, voorbeelden, *Bespreek met Lex*) gebeurt op het
        // begrip zelf (vraag gebruiker 17 dec 2026).
        { naam: "maken", knop: "Begrip maken", primair: true, stap: ({ ids, sluit }) => (
          <TekstStap label="Naam van het begrip" begin={r.naam} opslaanTekst="Begrip maken" onAnnuleer={sluit}
            onUitvoeren={async (naam) => {
              const b = await maakBegrip(id, { inhoud: { naam }, element_ids: ids, rol: "duiding" });
              router.push(begripPad(id, b.id));
            }} />
        ) },
        { naam: "koppelen", knop: "Koppelen aan begrip", kan: doelen.length > 0, stap: ({ ids, sluit }) => (
          <KoppelBegrip id={id} rij={r} ids={ids} doelen={doelen} onKlaar={onKlaar} onAnnuleer={sluit} />
        ) },
        { naam: "geen", knop: "Geen begrip", stap: ({ ids, sluit }) => (
          <TekstStap label="Reden voor geen begrip" placeholder="Waarom deze markering geen begrip nodig heeft (optioneel)"
            max={2000} verplicht={false} opslaanTekst="Geen begrip" onAnnuleer={sluit}
            onUitvoeren={async (reden) => {
              await zetBuitenBehandeling(id, { element_ids: ids, reden });
              await onKlaar(`“${r.naam}” staat onder Geen begrip.`);
            }} />
        ) },
      ]} /> : undefined} />
  );
}

/** *Koppelen aan begrip*: een bestaand begrip kiezen, en bij een klasse die een waarde kan zijn, als waarde. */
function KoppelBegrip({ id, rij: r, ids, doelen, onKlaar, onAnnuleer }: {
  id: string;
  rij: TermRij;
  ids: string[];
  doelen: readonly BegripSamenvatting[];
  onKlaar: (melding: string) => Promise<void>;
  onAnnuleer: () => void;
}) {
  const [alsWaarde, setAlsWaarde] = useState(r.kanWaarde && r.blok === "variabelen");
  return (
    <KeuzeStap label="Begrip" leeg="Kies een begrip…" opties={doelen.map((b) => ({ id: b.id, naam: b.inhoud.naam }))}
      opslaanTekst="Koppelen" onAnnuleer={onAnnuleer}
      extra={r.kanWaarde && (
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" checked={alsWaarde} onChange={(e) => setAlsWaarde(e.target.checked)} />
          Als waarde van dit begrip
        </label>
      )}
      onUitvoeren={async (doel, naam) => {
        await koppelAan(id, doel, ids, alsWaarde ? "waarde" : "duiding");
        await onKlaar(`Gekoppeld aan “${naam}”.`);
      }} />
  );
}

/** Meer termen gekozen: één begrip op al hun markeringen, als duiding (een begrip rust op een aanduidende passage). Het
 *  nieuwe begrip opent meteen. */
function SamenEenBegrip({ id, naam, elementIds, aantalTermen, onWis }: {
  id: string;
  naam: string;
  elementIds: string[];
  aantalTermen: number;
  onWis: () => void;
}) {
  const router = useRouter();
  return (
    <SamenMaken data-samen-een-begrip aantalTermen={aantalTermen} aantalMarkeringen={elementIds.length} knop="Eén begrip maken"
      onWis={onWis} stap={(sluit) => (
        <TekstStap label="Naam van het begrip" begin={naam} opslaanTekst="Begrip maken" onAnnuleer={sluit}
          onUitvoeren={async (n) => {
            const b = await maakBegrip(id, { inhoud: { naam: n }, element_ids: elementIds, rol: "duiding" });
            router.push(begripPad(id, b.id));
          }} />
      )} />
  );
}

/** *Geen begrip*: per markering de reden, en *Terughalen* zet haar weer bij *Nog zonder begrip*. */
function GeenBegrip({ id, elementen, onKlaar }: {
  id: string;
  elementen: ReturnType<typeof geenBegrip>;
  onKlaar: (melding: string) => Promise<void>;
}) {
  const [bezig, setBezig] = useState<string | null>(null);
  const [fout, setFout] = useState<string | null>(null);

  async function haalTerug(elementId: string, tekst: string) {
    setBezig(elementId);
    setFout(null);
    try {
      await zetTerugInBehandeling(id, elementId);
      await onKlaar(`“${tekst}” staat weer bij de termen.`);
    } catch (e) {
      setFout(foutTekst(e, "Terughalen is niet gelukt."));
    }
    setBezig(null);
  }

  return (
    <div className="space-y-2">
    {fout && <Melding type="fout" compact>{fout}</Melding>}
    <Groep kop="Geen begrip" data-geen-begrip="" telling={elementen.length} label="Markeringen zonder begrip"
        sub="Bewust buiten behandeling gezet, met een reden. Terughalen zet een markering weer bij de termen hierboven.">
        {elementen.map((e) => (
          <GroepRij key={e.element_id} data-geen-begrip-rij={e.element_id} titel={`“${e.tekst}”`}
            sub={e.buiten_behandeling.reden ? `Geen begrip: ${e.buiten_behandeling.reden}` : "Geen begrip"}
            status={e.klasse ? <KlasseLabel klasse={e.klasse} klein /> : undefined}
            eind={<Button size="sm" variant="secondary" disabled={bezig !== null} onClick={() => void haalTerug(e.element_id, e.tekst)}
              aria-label={`Haal “${e.tekst}” terug in behandeling`}>Terughalen</Button>} />
        ))}
    </Groep>
    </div>
  );
}

/** Markeringen aan een bestaand begrip koppelen, met de revisie van nu; één keer opnieuw als iemand het begrip
 *  intussen wijzigde. */
async function koppelAan(id: string, begripId: string, ids: string[], rol: KoppelRol) {
  for (let poging = 0; ; poging++) {
    const huidig = await haalBegrip(id, begripId);
    try {
      return await koppelElementen(id, begripId, { verwachte_revisie: huidig.revisie, element_ids: ids, rol });
    } catch (e) {
      if (poging > 0 || !isRevisieConflict(e)) throw e;
    }
  }
}

/** *Passages toevoegen* aan een begrip (vraag gebruiker 17 dec 2026: aansluiten op de pagina Markeringen in plaats van
 *  een eigen venster met een bronboom). Dezelfde termen per blok, met een vinkje per term en, uitgeklapt, per markering;
 *  bovenaan het begrip, de rol en *Toevoegen*. *Alle markeringen* toont ook wat al een ander begrip aanduidt: zo'n
 *  passage kan de definitie van dit begrip dragen. Na het toevoegen ga je terug naar het begrip. */
function PassagesToevoegen({ id, begripId, dekking, groepen }: {
  id: string;
  begripId: string;
  dekking: Dekking;
  groepen: GroepenAntwoord | null;
}) {
  const router = useRouter();
  const [begrip, setBegrip] = useState<Begrip | null>(null);
  const [begripFout, setBegripFout] = useState<string | null>(null);
  const [alle, setAlle] = useState(false);
  const [gekozen, setGekozen] = useState<ReadonlySet<string>>(() => new Set());
  const [open, setOpen] = useState<string | null>(null);
  const [rol, setRol] = useState<KoppelRol>("duiding");
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  const laadBegrip = useCallback(() => {
    setBegripFout(null);
    haalBegrip(id, begripId).then(setBegrip, (e) => setBegripFout(foutTekst(e, "Het begrip kon niet worden geladen.")));
  }, [id, begripId]);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { laadBegrip(); }, [laadBegrip]);
  const termen = useMemo(() => termenVoorBegrip(dekking, groepen, begripId, alle), [dekking, groepen, begripId, alle]);
  const blokken = useMemo(() => perBlok(termen), [termen]);
  const terug = begripPad(id, begripId);

  if (begripFout) return <LaadStand wat="Het begrip" fout={begripFout} onOpnieuw={laadBegrip} />;
  if (!begrip) return <LaadRegel>Het begrip wordt opgehaald…</LaadRegel>;
  const naam = begrip.inhoud.naam;
  const zet = (ids: string[], aan: boolean) => setGekozen((g) => {
    const n = new Set(g);
    for (const e of ids) { if (aan) n.add(e); else n.delete(e); }
    return n;
  });

  async function voegToe() {
    setBezig(true);
    setFout(null);
    try {
      await koppelAan(id, begripId, [...gekozen], rol);
      router.push(terug);
    } catch (e) {
      setFout(foutTekst(e, "De passages zijn niet toegevoegd."));
      setBezig(false);
    }
  }

  return (
    <section className="space-y-4" aria-label={`Passages toevoegen aan ${naam}`} data-passages-toevoegen={begripId}>
      <div className={`space-y-3 ${RIJ_KADER}`} data-toevoegen-balk>
        <p className="text-sm text-ink">
          Kies de markeringen die je als passage toevoegt aan <BegripVerwijzing werkgebiedId={id} begrip={{ id: begripId, naam, status: begrip.status }} className="font-semibold" />.
        </p>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <Select value={rol} onChange={(e) => setRol(e.target.value as KoppelRol)} aria-label="Rol van de nieuwe passages"
            className="sm:w-56">
            {KOPPELROLLEN.map((r) => <option key={r} value={r}>{KOPPELROL_LABEL[r]}</option>)}
          </Select>
          <KeuzeRij label="Welke markeringen">
            <FilterChip gekozen={!alle} onKies={() => setAlle(false)}>Zonder begrip</FilterChip>
            <FilterChip gekozen={alle} onKies={() => setAlle(true)}>Alle markeringen</FilterChip>
          </KeuzeRij>
        </div>
        {fout && <Melding type="fout" compact>{fout}</Melding>}
        <ButtonRow align="start">
          <Button size="sm" disabled={!gekozen.size || bezig} onClick={() => void voegToe()}>
            {bezig ? "Bezig…" : gekozen.size ? `${aantal(gekozen.size, "passage", "passages")} toevoegen` : "Toevoegen"}
          </Button>
          <LinkButton href={terug} size="sm" variant="secondary">Annuleren</LinkButton>
        </ButtonRow>
      </div>
      {blokken.length === 0 && (
        <Leeg>{alle ? "Elke akkoord bevonden markering hoort al bij dit begrip of staat onder Geen begrip."
          : "Geen markering zonder begrip. Kies Alle markeringen voor wat al een ander begrip aanduidt."}</Leeg>
      )}
      <MarkeringTermen blokken={blokken} rij={(r) => {
        const ids = r.elementen.map((e) => e.element_id);
        const aan = ids.filter((e) => gekozen.has(e)).length;
        const uit = open === r.sleutel;
        return (
          <TermRegel key={r.sleutel} rij={r}
            vink={{ aan: aan === ids.length, half: aan > 0 && aan < ids.length, onZet: () => zet(ids, aan < ids.length),
              label: `Kies de term “${r.naam}”` }}
            uitklap={ids.length > 1 ? { open: uit, onWissel: () => setOpen(uit ? null : r.sleutel), label: `${r.naam}: de markeringen` }
              : undefined}
            onder={uit ? (
              <div className="border-t border-line px-4 py-3">
                <MarkeringKeuze rij={r} gekozen={gekozen} onZet={(e) => zet([e], !gekozen.has(e))} />
              </div>
            ) : undefined} />
        );
      }} />
    </section>
  );
}
