"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { kortCitaat } from "@/lib/begripVoorstellen";
import { aantal } from "@/lib/aantal";
import { Button } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { BewerkVoet } from "@/components/ui/Bewerkbaar";
import { Input, Select } from "@/components/ui/Field";
import { LaadRegel, LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { KlasseLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Groep, GroepRij } from "@/components/ui/Pagina";
import {
  foutTekst, haalBegrip, haalDekking, haalGroepen, koppelElementen, maakBegrip, zetBuitenBehandeling, zetTerugInBehandeling,
} from "@/lib/api";
import {
  geenBegrip, koppelbaar, perBlok, samenGekozen, termenZonderBegrip, type TermRij,
} from "@/lib/begrippentabel";
import { bewerkToets } from "@/lib/bewerken";
import type { BegripSamenvatting, Dekking, GroepenAntwoord } from "@/lib/types";
import { isRevisieConflict } from "@/lib/werkgebied";
import { begripPad } from "@/lib/werkgebiedPaden";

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
export function NogZonderBegrip({ id, begrippen, onGewijzigd }: {
  id: string;
  begrippen: readonly BegripSamenvatting[];
  /** Na een handeling: de begrippen erboven opnieuw laden. */
  onGewijzigd: () => void;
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
  const blokken = useMemo(() => perBlok(termen), [termen]);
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
      {blokken.map(({ blok, rijen }) => {
        return (
          <Groep key={blok.id} kop={blok.kop} telling={rijen.length} sub={blok.uitleg} label={blok.kop} data-blok={blok.id}>
            {rijen.map((r) => (
              <TermRijItem key={r.sleutel} id={id} rij={r} doelen={doelen} open={open === r.sleutel}
                onWissel={() => setOpen((o) => (o === r.sleutel ? null : r.sleutel))} onKlaar={klaar}
                gekozen={gekozen.has(r.sleutel)} onKies={() => setGekozen((g) => {
                  const n = new Set(g);
                  if (n.has(r.sleutel)) n.delete(r.sleutel); else n.add(r.sleutel);
                  return n;
                })} />
            ))}
          </Groep>
        );
      })}
      {geen.length > 0 && <GeenBegrip id={id} elementen={geen} onKlaar={klaar} />}
    </section>
  );
}

type Stap = "maken" | "koppelen" | "geen";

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
  return (
    <GroepRij data-term-rij={r.sleutel} uitklap={{ open, onWissel, label: `${r.naam}: markeringen en handelingen` }}
      eind={<label className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center">
        <input type="checkbox" checked={gekozen} onChange={onKies} aria-label={`Kies de term “${r.naam}” voor één begrip`} />
      </label>}
      titel={kortCitaat(r.naam, 70)} sub={aantal(r.elementen.length, "markering", "markeringen")}
      status={r.klasse ? <KlasseLabel klasse={r.klasse} klein /> : undefined}
      onder={open ? <TermHandelingen id={id} rij={r} doelen={doelen} onKlaar={onKlaar} /> : undefined} />
  );
}

/** De markeringen van een term (bij meer: aan te vinken, zo splits je een homoniem) en één handeling tegelijk. */
function TermHandelingen({ id, rij: r, doelen, onKlaar }: {
  id: string;
  rij: TermRij;
  doelen: readonly BegripSamenvatting[];
  onKlaar: (melding: string) => Promise<void>;
}) {
  const [stap, setStap] = useState<Stap | null>(null);
  const [gekozen, setGekozen] = useState<Set<string>>(() => new Set(r.elementen.map((e) => e.element_id)));
  const [naam, setNaam] = useState(r.naam);
  const [doel, setDoel] = useState("");
  const [alsWaarde, setAlsWaarde] = useState(r.kanWaarde && r.blok === "variabelen");
  const [reden, setReden] = useState("");
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  const ids = r.elementen.filter((e) => gekozen.has(e.element_id)).map((e) => e.element_id);
  const router = useRouter();

  async function doe(actie: () => Promise<unknown>, melding: string) {
    setBezig(true);
    setFout(null);
    try {
      await actie();
      await onKlaar(melding);
    } catch (e) {
      setFout(foutTekst(e, "Dat is niet gelukt."));
      setBezig(false);
    }
  }

  /** Een nieuw begrip opent meteen: de uitwerking (definitie, voorbeelden, *Bespreek met Lex*) gebeurt op het begrip
   *  zelf (vraag gebruiker 17 dec 2026). */
  async function maak() {
    setBezig(true);
    setFout(null);
    try {
      const b = await maakBegrip(id, { inhoud: { naam: naam.trim() }, element_ids: ids, rol: "duiding" });
      router.push(begripPad(id, b.id));
    } catch (e) {
      setFout(foutTekst(e, "Dat is niet gelukt."));
      setBezig(false);
    }
  }

  async function koppel() {
    const rol = alsWaarde ? "waarde" : "duiding";
    // Met de revisie van nu; één keer opnieuw als iemand het begrip intussen wijzigde.
    for (let poging = 0; ; poging++) {
      const huidig = await haalBegrip(id, doel);
      try {
        return await koppelElementen(id, doel, { verwachte_revisie: huidig.revisie, element_ids: ids, rol });
      } catch (e) {
        if (poging > 0 || !isRevisieConflict(e)) throw e;
      }
    }
  }

  const sluit = () => { setStap(null); setFout(null); };
  const zetGeen = () => void doe(() => zetBuitenBehandeling(id, { element_ids: ids, reden: reden.trim() }),
    `“${r.naam}” staat onder Geen begrip.`);
  /** Escape annuleert, Enter voert uit: dezelfde toetsen als elk bewerkveld (`lib/bewerken.ts`). */
  const toetsen = (uitvoeren: () => void, kan: boolean) => (e: React.KeyboardEvent) => {
    const wat = bewerkToets({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, shiftKey: e.shiftKey,
      isComposing: e.nativeEvent.isComposing }, true);
    if (!wat || bezig) return;
    e.preventDefault();
    e.stopPropagation();
    if (wat === "annuleren") sluit();
    else if (kan) uitvoeren();
  };
  const doelNaam = doelen.find((b) => b.id === doel)?.inhoud.naam ?? "";

  return (
    <div className="space-y-3 border-t border-line px-4 py-3" data-term-handelingen>
      {r.elementen.length > 1 ? (
        <fieldset className="space-y-1.5">
          <legend className="sr-only">Welke markeringen</legend>
          {r.elementen.map((e) => (
            <label key={e.element_id} className="flex items-start gap-2 text-sm text-ink">
              <input type="checkbox" className="mt-1" checked={gekozen.has(e.element_id)} onChange={() => setGekozen((g) => {
                const n = new Set(g);
                if (n.has(e.element_id)) n.delete(e.element_id); else n.add(e.element_id);
                return n;
              })} />
              <span>“{e.tekst}” <span className="text-muted">· {e.klasse}</span></span>
            </label>
          ))}
        </fieldset>
      ) : (
        <p className="text-sm text-ink">“{r.elementen[0].tekst}” <span className="text-muted">· {r.elementen[0].klasse}</span></p>
      )}

      {stap === null && (
        <ButtonRow align="start">
          <Button size="sm" disabled={!ids.length} onClick={() => setStap("maken")}>Begrip maken</Button>
          <Button size="sm" variant="secondary" disabled={!ids.length || !doelen.length} onClick={() => setStap("koppelen")}>
            Koppelen aan begrip
          </Button>
          <Button size="sm" variant="secondary" disabled={!ids.length} onClick={() => setStap("geen")}>Geen begrip</Button>
        </ButtonRow>
      )}

      {stap === "maken" && (
        <div>
          <Input value={naam} onChange={(e) => setNaam(e.target.value)} aria-label="Naam van het begrip" maxLength={200} autoFocus
            onKeyDown={toetsen(() => void maak(), !!naam.trim())} />
          <BewerkVoet onAnnuleer={sluit} bezig={bezig} gewijzigd={!!naam.trim()} opslaanTekst="Begrip maken" fout={fout}
            onOpslaan={() => void maak()} />
        </div>
      )}

      {stap === "koppelen" && (
        <div className="space-y-2">
          <Select value={doel} onChange={(e) => setDoel(e.target.value)} aria-label="Begrip" autoFocus
            onKeyDown={(e) => { if (e.key === "Escape") toetsen(() => undefined, false)(e); }}>
            <option value="">Kies een begrip…</option>
            {doelen.map((b) => <option key={b.id} value={b.id}>{b.inhoud.naam}</option>)}
          </Select>
          {r.kanWaarde && (
            <label className="flex items-center gap-2 text-sm text-ink">
              <input type="checkbox" checked={alsWaarde} onChange={(e) => setAlsWaarde(e.target.checked)} />
              Als waarde van dit begrip
            </label>
          )}
          <BewerkVoet onAnnuleer={sluit} bezig={bezig} gewijzigd={!!doel} opslaanTekst="Koppelen" fout={fout}
            onOpslaan={() => void doe(koppel, `Gekoppeld aan “${doelNaam}”.`)} />
        </div>
      )}

      {stap === "geen" && (
        <div>
          <Input value={reden} onChange={(e) => setReden(e.target.value)} placeholder="Waarom deze markering geen begrip nodig heeft (optioneel)"
            aria-label="Reden voor geen begrip" maxLength={2000} autoFocus onKeyDown={toetsen(zetGeen, true)} />
          <BewerkVoet onAnnuleer={sluit} bezig={bezig} gewijzigd opslaanTekst="Geen begrip" fout={fout}
            onOpslaan={zetGeen} />
        </div>
      )}
    </div>
  );
}

/** Meer termen gekozen: één begrip op al hun markeringen, als duiding (een begrip rust op een aanduidende passage). Het
 *  nieuwe begrip opent meteen. */
function SamenEenBegrip({ id, naam: voorstel, elementIds, aantalTermen, onWis }: {
  id: string;
  naam: string;
  elementIds: string[];
  aantalTermen: number;
  onWis: () => void;
}) {
  const router = useRouter();
  const [maken, setMaken] = useState(false);
  const [naam, setNaam] = useState(voorstel);
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);

  async function maak() {
    setBezig(true);
    setFout(null);
    try {
      const b = await maakBegrip(id, { inhoud: { naam: naam.trim() }, element_ids: elementIds, rol: "duiding" });
      router.push(begripPad(id, b.id));
    } catch (e) {
      setFout(foutTekst(e, "Dat is niet gelukt."));
      setBezig(false);
    }
  }

  return (
    <div className="space-y-2 rounded-kaart border border-line bg-paper px-4 py-3 shadow-zacht" data-samen-een-begrip>
      <p className="text-sm text-ink">
        {aantal(aantalTermen, "term", "termen")} gekozen, {aantal(elementIds.length, "markering", "markeringen")}.
      </p>
      {maken ? (
        <div>
          <Input value={naam} onChange={(e) => setNaam(e.target.value)} aria-label="Naam van het begrip" maxLength={200} autoFocus
            onKeyDown={(e) => {
              const wat = bewerkToets({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, shiftKey: e.shiftKey,
                isComposing: e.nativeEvent.isComposing }, true);
              if (!wat || bezig) return;
              e.preventDefault();
              e.stopPropagation();
              if (wat === "annuleren") { setMaken(false); setFout(null); } else if (naam.trim()) void maak();
            }} />
          <BewerkVoet onAnnuleer={() => { setMaken(false); setFout(null); }} bezig={bezig} gewijzigd={!!naam.trim()}
            opslaanTekst="Begrip maken" fout={fout} onOpslaan={() => void maak()} />
        </div>
      ) : (
        <ButtonRow align="start">
          <Button size="sm" onClick={() => setMaken(true)}>Eén begrip maken</Button>
          <Button size="sm" variant="secondary" onClick={onWis}>Keuze wissen</Button>
        </ButtonRow>
      )}
    </div>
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
