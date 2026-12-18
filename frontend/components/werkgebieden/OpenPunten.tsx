"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { Button } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { Field, Select } from "@/components/ui/Field";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { LaadRegel } from "@/components/ui/LaadStand";
import { Lijst, LijstRij, StandLabel, StatusLabel, Voorstel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Kaart } from "@/components/ui/Pagina";
import { Uitklap } from "@/components/ui/Uitklap";
import { besluitOpenPunt, foutTekst, haalRegel, lijstOpenPunten, maakOpenPunt, omhangOpenPunt, verwijderOpenPunt, wijzigOpenPunt } from "@/lib/api";
import { aantal } from "@/lib/aantal";
import {
  ADRES_LABEL, BRONSOORT_LABEL, METHODE_LABEL, SOORT_KEUZES, VORM_LABEL, aanhaking, aanhakingTekst,
  besluitFout, blokkeert, inhoudMetToets, kanOnderbouwen, keuzeZin, nieuwePuntInhoud, nieuwFout, onderbouwOnderwerp, ordenPunten,
  soortLabel, uitkomstUitVondsten, vondstenVoor,
  type BesluitInvoer, type Geadresseerde, type Grondslag, type Methode, type OpenPunt, type OpenPuntNieuw, type PuntDoel,
  type Vorm,
} from "@/lib/openPunten";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { DefinitieOnderbouwing } from "@/components/werkgebieden/DefinitieOnderbouwing";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { gevalLabels, type Regel } from "@/lib/regels";
import { isRevisieConflict } from "@/lib/werkgebied";
import { bronPad, elementPad } from "@/lib/werkgebiedPaden";

/** De open punten van één object (R3, ADR-018 besluit 7.13; sinds G1 ook een begrip of een markering): wat de tekst open
 *  laat, met de lezingen, hun grondslag, wat nog getoetst moet worden en de keuze. **Het besluit valt hier, op het
 *  artefact**, via de ene route van het open punt (`besluitOpenPunt`, met het userid; het agent-token mag die route
 *  niet). De keuzekaart die Lex later in het gesprek legt (R6), schrijft naar dezelfde route. Een punt dat Lex voorlegde
 *  en nog open is, staat als `Voorstel`. Alle punten van het werkgebied samen staan op het artefact *Open punten*
 *  (`OpenPuntenLijst`), met dezelfde rij. */
export function OpenPunten({ werkgebiedId, regelId, aan, revisie, alleenLezen, onBesluit, gevallen = [], regels = [], opvolger }: {
  werkgebiedId: string;
  /** De regel (de regelkaart); kort voor `aan={{soort: "regel", id}}`. */
  regelId?: string;
  /** Het object waar de punten aan hangen: een regel (met zijn gevallen), een begrip of een markering. */
  aan?: PuntDoel;
  /** De revisie van het object: verandert hij, dan laden de punten opnieuw. */
  revisie: number;
  alleenLezen: boolean;
  /** Na een besluit: de regel opnieuw laden, want de poort telt de genomen keuzes. */
  onBesluit: () => void;
  /** De labels van de gevallen van deze regel, om een nieuw punt aan een geval te hangen. */
  gevallen?: string[];
  /** De regels van het werkgebied (de keten), om een punt om te hangen. */
  regels?: { id: string; naam: string }[];
  /** De regel die deze verving: het voor de hand liggende doel van omhangen. */
  opvolger?: string | null;
}) {
  const [punten, setPunten] = useState<OpenPunt[] | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [lading, setLading] = useState(0);
  const laad = useCallback(() => setLading((n) => n + 1), []);
  const doelSoort = aan?.soort ?? "regel";
  const doelId = aan?.id ?? regelId ?? "";

  useEffect(() => {
    let levend = true;
    lijstOpenPunten(werkgebiedId, { soort: doelSoort, id: doelId })
      .then((p) => { if (levend) { setPunten(p); setFout(null); } })
      .catch((e) => levend && setFout(foutTekst(e, "De open punten konden niet worden geladen.")));
    return () => { levend = false; };
  }, [werkgebiedId, doelSoort, doelId, revisie, lading]);

  if (fout) return <Melding type="waarschuwing">{fout}</Melding>;
  if (!punten) return <Kaart titel="Open punten"><LaadRegel klein /></Kaart>;
  if (!punten.length && alleenLezen) return null;

  const open = punten.filter(blokkeert).length;
  const gewijzigd = () => { laad(); onBesluit(); };
  return (
    <Kaart titel="Open punten" telling={punten.length} data-open-punten
      toelichting={open && doelSoort === "regel"
        ? `${aantal(open, "open punt houdt", "open punten houden")} het accorderen tegen tot je besluit.`
        : open ? `${aantal(open, "punt wacht", "punten wachten")} op je besluit.`
        : "Wat de tekst open laat, met de lezingen en de keuze."}>
      {punten.length > 0 && (
        <Lijst label="Open punten">
          {ordenPunten(punten).map((p) => (
            <PuntRij key={p.id} punt={p} werkgebiedId={werkgebiedId} alleenLezen={alleenLezen} onGewijzigd={gewijzigd}
              regels={regels} opvolger={opvolger} />
          ))}
        </Lijst>
      )}
      {!alleenLezen && <NieuwPunt werkgebiedId={werkgebiedId} doel={{ soort: doelSoort, id: doelId }} gevallen={gevallen}
        onGemaakt={gewijzigd} />}
    </Kaart>
  );
}

const LEEG_NIEUW: OpenPuntNieuw = { soort: "interpretatiekeuze", vraag: "", toelichting: "", geval: "", lezingen: ["", ""] };

/** Een open punt vastleggen op het object (bij een regel ook op een geval): de vraag, en bij een interpretatiekeuze de
 *  lezingen. De keuze zelf valt daarna, met het besluit. */
function NieuwPunt({ werkgebiedId, doel, gevallen, onGemaakt }: {
  werkgebiedId: string; doel: PuntDoel; gevallen: string[]; onGemaakt: () => void;
}) {
  const [n, setN] = useState<OpenPuntNieuw>(LEEG_NIEUW);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  const [open, setOpen] = useState(false);
  const zet = (nieuw: Partial<OpenPuntNieuw>) => { setN({ ...n, ...nieuw }); setFout(null); };
  const leg = async () => {
    const probleem = nieuwFout(n);
    if (probleem) { setFout(probleem); return; }
    setBezig(true);
    try {
      await maakOpenPunt(werkgebiedId, nieuwePuntInhoud(doel, n));
      setN(LEEG_NIEUW);
      setOpen(false);
      onGemaakt();
    } catch (e) {
      setFout(foutTekst(e, "Het open punt is niet vastgelegd."));
    } finally {
      setBezig(false);
    }
  };
  if (!open) {
    return (
      <ButtonRow className="mt-3">
        <Button size="sm" variant="secondary" onClick={() => setOpen(true)} data-open-punt-nieuw>Open punt toevoegen</Button>
      </ButtonRow>
    );
  }
  const keuze = n.soort === "interpretatiekeuze";
  return (
    <fieldset className="mt-3 space-y-3 border-t border-line pt-3" data-open-punt-formulier>
      <legend className="text-sm font-medium text-ink">Nieuw open punt</legend>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Soort">
          <Select value={n.soort} onChange={(e) => zet({ soort: e.target.value as OpenPuntNieuw["soort"] })}>
            {SOORT_KEUZES.map((s) => <option key={s.waarde} value={s.waarde}>{s.label}</option>)}
          </Select>
        </Field>
        {doel.soort === "regel" && (
          <Field label="Waar het aan hangt">
            <Select value={n.geval} onChange={(e) => zet({ geval: e.target.value })}>
              <option value="">De hele regel</option>
              {gevallen.map((g) => <option key={g} value={g}>Geval {g}</option>)}
            </Select>
          </Field>
        )}
      </div>
      <Field label="Wat is er open?">
        <AutoTextarea rows={2} className="w-full" value={n.vraag} onChange={(e) => zet({ vraag: e.target.value })}
          data-open-punt-vraag />
      </Field>
      {keuze && n.lezingen.map((l, i) => (
        <Field key={i} label={`Lezing ${String.fromCharCode(65 + i)}`}>
          <AutoTextarea rows={2} className="w-full" value={l} data-open-punt-lezing={i}
            onChange={(e) => zet({ lezingen: n.lezingen.map((x, j) => (j === i ? e.target.value : x)) })} />
        </Field>
      ))}
      {keuze && n.lezingen.length < 10 && (
        <Button size="sm" variant="secondary" onClick={() => zet({ lezingen: [...n.lezingen, ""] })}>Lezing toevoegen</Button>
      )}
      <Field label="Toelichting" hint="optioneel">
        <AutoTextarea rows={2} className="w-full" value={n.toelichting} onChange={(e) => zet({ toelichting: e.target.value })} />
      </Field>
      {fout && <Melding type="waarschuwing" compact>{fout}</Melding>}
      <ButtonRow>
        <Button size="sm" disabled={bezig} onClick={() => void leg()} data-open-punt-vastleggen>Vastleggen</Button>
        <Button size="sm" variant="secondary" onClick={() => { setOpen(false); setN(LEEG_NIEUW); setFout(null); }}>Annuleren</Button>
      </ButtonRow>
    </fieldset>
  );
}

/** Een punt aan een andere regel of een ander geval hangen, en verder niets: na een vervanging naar de opvolger. */
function Omhangen({ punt: p, werkgebiedId, regels, opvolger, onGewijzigd }: {
  punt: OpenPunt; werkgebiedId: string; regels: { id: string; naam: string }[]; opvolger?: string | null;
  onGewijzigd: () => void;
}) {
  const huidig = p.inhoud.hangt_aan.find((a) => a.soort === "regel" || a.soort === "geval");
  const [doel, setDoel] = useState(opvolger || huidig?.id || "");
  const [geval, setGeval] = useState("");
  const [labels, setLabels] = useState<string[] | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  // De gevallen van het doel pas bij openklappen: elke rij heeft dit formulier, en dicht kost het niets.
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let levend = true;
    if (!open || !doel) return;
    haalRegel(werkgebiedId, doel).then((r: Regel) => levend && setLabels(gevalLabels(r)))
      .catch(() => levend && setLabels([]));
    return () => { levend = false; };
  }, [werkgebiedId, doel, open]);
  const hang = async () => {
    setBezig(true);
    setFout(null);
    try {
      // Alleen de aanhaking op een regel verandert; wat het punt verder aan markeringen of begrippen hangt, blijft.
      const rest = p.inhoud.hangt_aan.filter((a) => a.soort !== "regel" && a.soort !== "geval");
      await omhangOpenPunt(werkgebiedId, p.id, p.revisie, [...aanhaking(doel, geval), ...rest]);
      onGewijzigd();
    } catch (e) {
      setFout(foutTekst(e, "Omhangen is niet gelukt."));
      if (isRevisieConflict(e)) onGewijzigd();
    } finally {
      setBezig(false);
    }
  };
  return (
    <Uitklap samenvatting="Omhangen" className="mt-1" data-omhangen={p.id}
      onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        <Select aria-label="Naar regel" value={doel}
          onChange={(e) => { setDoel(e.target.value); setLabels(null); setGeval(""); }}>
          {regels.map((r) => <option key={r.id} value={r.id}>{r.naam || r.id}{r.id === opvolger ? " (opvolger)" : ""}</option>)}
        </Select>
        <Select aria-label="Naar geval" value={geval} disabled={!labels} onChange={(e) => setGeval(e.target.value)}>
          <option value="">De hele regel</option>
          {(labels ?? []).map((g) => <option key={g} value={g}>Geval {g}</option>)}
        </Select>
      </div>
      {fout && <Melding type="waarschuwing" compact className="mt-2">{fout}</Melding>}
      <ButtonRow className="mt-2">
        <Button size="sm" variant="secondary" disabled={bezig || !doel || !labels} onClick={() => void hang()}
          data-omhangen-vastleggen>Omhangen</Button>
      </ButtonRow>
    </Uitklap>
  );
}

/** Eén open punt als rij: op de regelkaart, bij een begrip of markering, en op het artefact *Open punten* (G1). Daar zegt
 *  de rij ook waar het punt aan hangt (`metAanhaking`) en aan wie het gaat, en staat *Vraag Lex* erbij (`vraag`). */
export function PuntRij({ punt: p, werkgebiedId, alleenLezen, onGewijzigd, regels = [], opvolger, metAanhaking = false, vraag }: {
  punt: OpenPunt;
  werkgebiedId: string;
  alleenLezen: boolean;
  onGewijzigd: () => void;
  regels?: { id: string; naam: string }[];
  opvolger?: string | null;
  metAanhaking?: boolean;
  vraag?: ReactNode;
}) {
  const gevallen = p.inhoud.hangt_aan.filter((a) => a.soort === "geval").map((a) => a.geval);
  const naarBuiten = p.geadresseerde && p.geadresseerde !== "intern" ? ADRES_LABEL[p.geadresseerde] : "";
  const kop = (
    <span className="flex flex-wrap items-center gap-1.5">
      <StatusLabel klein toon={blokkeert(p) ? "geel" : "neutraal"}>{soortLabel(p)}</StatusLabel>
      {metAanhaking
        ? <span className="text-xs text-muted" data-open-punt-aan>{aanhakingTekst(p)}</span>
        : gevallen.length > 0 && <span className="text-xs text-muted">geval {gevallen.join(", ")}</span>}
      {naarBuiten && <StatusLabel klein data-open-punt-adres={p.geadresseerde}>{naarBuiten.toLowerCase()}</StatusLabel>}
    </span>
  );
  const inhoud = <>
    <PuntInhoud punt={p} werkgebiedId={werkgebiedId} alleenLezen={alleenLezen} onGewijzigd={onGewijzigd} />
    {(vraag || !alleenLezen) && (
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {vraag}
        {/* De leesronde (G12, fase 5e): Lex leest bij de open toetsen; vastleggen doet de code, kiezen de jurist. */}
        {!alleenLezen && kanOnderbouwen(p) && (
          <VraagLexKnop onderwerp={onderbouwOnderwerp(p)} tekst="Onderbouw de lezingen"
            naam="Vraag Lex de lezingen van dit punt te onderbouwen" />
        )}
        {!alleenLezen && <VerwijderPunt punt={p} werkgebiedId={werkgebiedId} onGewijzigd={onGewijzigd} />}
      </div>
    )}
    {!alleenLezen && regels.length > 0 && (
      <Omhangen punt={p} werkgebiedId={werkgebiedId} regels={regels} opvolger={opvolger} onGewijzigd={onGewijzigd} />
    )}
  </>;
  // Een voorstel van Lex (of van de api zelf, G13) dat nog open is, staat geel; wat de jurist vastlegde of besloot niet.
  if ((p.herkomst === "lex" || p.herkomst === "systeem") && p.status === "open") {
    return <Voorstel data-open-punt={p.id} data-status={p.status} titel={<>{kop}<p className="mt-1">{p.inhoud.vraag}</p></>}>{inhoud}</Voorstel>;
  }
  return (
    <LijstRij data-open-punt={p.id} data-status={p.status} titel={<>{kop}<p className="mt-1">{p.inhoud.vraag}</p></>}
      status={<StandLabel stand={p.stand} />}>
      {inhoud}
    </LijstRij>
  );
}

/** Een open punt verwijderen, ook als het nog open staat en zonder reden (besluit gebruiker 10 dec 2026): de audit legt
 *  vast wie het wiste en wat het was. Het idioom van een rij: prullenbak, tweede klik *Verwijderen?*. */
function VerwijderPunt({ punt: p, werkgebiedId, onGewijzigd }: { punt: OpenPunt; werkgebiedId: string; onGewijzigd: () => void }) {
  const [fout, setFout] = useState<string | null>(null);
  return (
    <span className="ml-auto inline-flex items-center gap-2" data-open-punt-verwijder={p.id}>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      <BeslisKnop soort="verwijderen" label="Verwijder dit open punt" onBevestig={async () => {
        setFout(null);
        try {
          await verwijderOpenPunt(werkgebiedId, p.id, p.revisie);
          onGewijzigd();
        } catch (e) {
          setFout(foutTekst(e, "Verwijderen is niet gelukt."));
          if (isRevisieConflict(e)) onGewijzigd();
        }
      }} />
    </span>
  );
}

function grondslagLink(g: Grondslag, werkgebiedId: string): React.ReactNode {
  const tekst = g.label || g.id;
  if (g.soort === "begrip") return <BegripVerwijzing werkgebiedId={werkgebiedId} begrip={{ id: g.id, naam: tekst }} />;
  const href = g.soort === "markering" ? elementPad(g.id, werkgebiedId) : g.soort === "bron" ? bronPad(g.id, werkgebiedId) : "";
  return href ? <Link href={href} className="focus-ring rounded text-lint hover:underline">{tekst}</Link> : tekst;
}

function PuntInhoud({ punt: p, werkgebiedId, alleenLezen, onGewijzigd }: {
  punt: OpenPunt;
  werkgebiedId: string;
  alleenLezen: boolean;
  onGewijzigd: () => void;
}) {
  const nogTeToetsen = p.inhoud.te_toetsen.filter((t) => !t.getoetst);
  return (
    <div className="mt-2 space-y-2 text-sm">
      {p.inhoud.toelichting.trim() && <p className="text-muted">{p.inhoud.toelichting}</p>}
      {p.inhoud.lezingen.length > 0 && (
        <ul className="space-y-1.5" aria-label="Lezingen">
          {p.inhoud.lezingen.map((l) => (
            <li key={l.label} data-lezing={l.label}>
              <span className="font-medium text-ink">Lezing {l.label}</span>
              {p.keuze?.gekozen === l.label && <> <StatusLabel klein toon="groen">gekozen</StatusLabel></>}
              <span className="text-ink">: {l.omschrijving}</span>
              {/* De grondslag van een lezing, opklapbaar met de vindplaatsen: de vorm van `DefinitieOnderbouwing`. */}
              {l.grondslag.length > 0 && (
                <Uitklap className="mt-0.5" samenvatting={`Waarop lezing ${l.label} rust (${l.grondslag.length})`}>
                  <ul className="mt-1 space-y-1 pl-1">
                    {l.grondslag.map((g) => <li key={`${g.soort}:${g.id}`}>{grondslagLink(g, werkgebiedId)}</li>)}
                  </ul>
                </Uitklap>
              )}
              {/* G12: de bronnen naast de wettekst die de lezing onderbouwen, met de passage; geen beslissing. */}
              {(l.onderbouwing?.length ?? 0) > 0 && (
                <DefinitieOnderbouwing werkgebiedId={werkgebiedId} bronnen={l.onderbouwing!}
                  kop={`Onderbouwing van lezing ${l.label} (${l.onderbouwing!.length})`} />
              )}
            </li>
          ))}
        </ul>
      )}
      {(p.inhoud.onderbouwing?.length ?? 0) > 0 && (
        <DefinitieOnderbouwing werkgebiedId={werkgebiedId} bronnen={p.inhoud.onderbouwing!}
          kop={`Onderbouwing bij het punt (${p.inhoud.onderbouwing!.length})`} />
      )}
      {p.inhoud.te_toetsen.length > 0 && (
        <ul className="space-y-1" aria-label="Te toetsen">
          {p.inhoud.te_toetsen.map((t, i) => (
            <li key={i} className="text-xs text-muted" data-toets={i}>
              {t.getoetst ? "Getoetst" : "Nog te toetsen"}: {BRONSOORT_LABEL[t.bronsoort].toLowerCase()}
              {t.omschrijving && ` (${t.omschrijving})`}{t.getoetst && t.uitkomst && `: ${t.uitkomst}`}
              {!alleenLezen && vondstenVoor(p, t).length > 0 && (
                <VondstOvernemen punt={p} index={i} werkgebiedId={werkgebiedId} onGewijzigd={onGewijzigd} />
              )}
            </li>
          ))}
        </ul>
      )}
      {p.keuze && (
        <p className="text-sm text-ink" data-keuze>
          <span className="font-medium">Besluit:</span> {keuzeZin(p)}
          {p.keuze.door && <span className="text-xs text-muted"> · {p.keuze.door}</span>}
        </p>
      )}
      {!alleenLezen && (p.status === "open"
        ? <Besluit punt={p} werkgebiedId={werkgebiedId} onGewijzigd={onGewijzigd} />
        : <Heropenen punt={p} werkgebiedId={werkgebiedId} onGewijzigd={onGewijzigd} nogTeToetsen={nogTeToetsen.length} />)}
    </div>
  );
}

/** *Neem de vondst over als uitkomst* (G12): de jurist vinkt een toets af met de vondsten van dezelfde bronsoort als
 *  voorstel, dat ze eerst aanpast. Lex vinkt nooit af; dit is de PATCH van de jurist, met de revisie in beeld. */
function VondstOvernemen({ punt: p, index, werkgebiedId, onGewijzigd }: {
  punt: OpenPunt; index: number; werkgebiedId: string; onGewijzigd: () => void;
}) {
  const [tekst, setTekst] = useState<string | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  if (tekst === null) {
    return (
      <div className="mt-1">
        <Button variant="secondary" size="sm" data-vondst-overnemen={index}
          onClick={() => setTekst(uitkomstUitVondsten(vondstenVoor(p, p.inhoud.te_toetsen[index])))}>
          Neem de vondst over als uitkomst
        </Button>
      </div>
    );
  }
  const leg = async () => {
    if (!tekst.trim()) { setFout("Zeg wat de toets opleverde."); return; }
    setBezig(true);
    setFout(null);
    try {
      await wijzigOpenPunt(werkgebiedId, p.id, p.revisie, inhoudMetToets(p, index, tekst));
      onGewijzigd();
    } catch (e) {
      setFout(isRevisieConflict(e) ? "Iemand anders wijzigde dit punt; het is opnieuw geladen." : foutTekst(e));
      if (isRevisieConflict(e)) onGewijzigd();
    } finally {
      setBezig(false);
    }
  };
  return (
    <div className="mt-1 space-y-2" role="group" aria-label="De vondst overnemen">
      <Field label="Uitkomst van de toets" hint="het voorstel komt uit de vondsten; pas het aan waar nodig">
        <AutoTextarea value={tekst} onChange={(e) => setTekst(e.target.value)} rows={2} maxLength={4000} autoFocus />
      </Field>
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      <ButtonRow>
        <Button variant="secondary" size="sm" onClick={() => setTekst(null)} disabled={bezig}>Annuleren</Button>
        <Button size="sm" onClick={() => void leg()} disabled={bezig}>{bezig ? "Bezig…" : "Toets afvinken"}</Button>
      </ButtonRow>
    </div>
  );
}

/** Het besluit van de jurist: een lezing (of, zonder lezingen, hoe het verder gaat), de methode en de motivering. */
function Besluit({ punt: p, werkgebiedId, onGewijzigd }: { punt: OpenPunt; werkgebiedId: string; onGewijzigd: () => void }) {
  const [b, setB] = useState<BesluitInvoer>({ gekozen: "", motivering: "", methode: null, uitkomst: null });
  const beleid = p.soort === "ontbrekend_uitvoeringsbeleid";
  const interpretatie = p.soort === "interpretatiekeuze";
  // Bij ontbrekend beleid is signaleren "het beleid ontbreekt": geen lezing. Een interpretatiekeuze kies je ook als je
  // haar signaleert (B9).
  const signaleren = b.uitkomst === "gesignaleerd" && !interpretatie;
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  const probleem = besluitFout(p, b);
  // Een melding over de invoer gaat weg zodra je iets aanpast: anders blijft "Kies een lezing." staan na het kiezen.
  const zet = (nieuw: BesluitInvoer) => { setB(nieuw); setFout(null); };
  const leg = async () => {
    if (probleem) { setFout(probleem); return; }
    setBezig(true);
    setFout(null);
    try {
      await besluitOpenPunt(werkgebiedId, p.id, p.revisie, b);
      onGewijzigd();
    } catch (e) {
      if (isRevisieConflict(e)) {
        setFout("Iemand anders wijzigde dit punt net. De nieuwste stand staat nu in beeld; kijk of je besluit nog nodig is.");
        onGewijzigd();
      } else setFout(foutTekst(e, "Het besluit is niet vastgelegd."));
    } finally {
      setBezig(false);
    }
  };
  return (
    <fieldset className="space-y-2 border-t border-line pt-2" data-besluit={p.id}>
      <legend className="sr-only">Besluit over: {p.inhoud.vraag}</legend>
      {beleid && (
        <div role="radiogroup" aria-label="Is er beleid?" className="grid gap-2 sm:grid-cols-2">
          {([["gekozen", "Het beleid is er"], ["gesignaleerd", "Het beleid ontbreekt (signaleren)"]] as const).map(([w, label]) => (
            <label key={w} className={`cursor-pointer rounded-knop border p-2 text-xs ${b.uitkomst === w ? "border-lint" : "border-line"}`}>
              <input type="radio" name={`uitkomst-${p.id}`} className="focus-ring mr-1.5 accent-lint" checked={b.uitkomst === w}
                onChange={() => zet({ ...b, uitkomst: w, gekozen: w === "gesignaleerd" ? "" : b.gekozen, vorm: "" })} data-uitkomst={w} />
              <span className="font-medium text-ink">{label}</span>
            </label>
          ))}
        </div>
      )}
      {beleid && signaleren && (
        // G2: in welke vorm het beleid er moet komen; het punt staat dan op de lijst voor het beleid.
        <Select aria-label="Vorm van het beleid" value={b.vorm ?? ""} className="w-full sm:w-auto" data-besluit-vorm
          onChange={(e) => zet({ ...b, vorm: e.target.value as Vorm | "" })}>
          <option value="">Vorm van het beleid (optioneel)</option>
          {(Object.keys(VORM_LABEL) as Vorm[]).map((v) => <option key={v} value={v}>{VORM_LABEL[v]}</option>)}
        </Select>
      )}
      {p.inhoud.lezingen.length > 0 && !signaleren && (
        <div role="radiogroup" aria-label="Kies een lezing" className="grid gap-2 sm:grid-cols-2">
          {p.inhoud.lezingen.map((l) => (
            <label key={l.label} className={`cursor-pointer rounded-knop border p-2 text-xs ${b.gekozen === l.label ? "border-lint" : "border-line"}`}>
              <input type="radio" name={`lezing-${p.id}`} className="focus-ring mr-1.5 accent-lint" checked={b.gekozen === l.label}
                onChange={() => zet({ ...b, gekozen: l.label })} />
              <span className="font-medium text-ink">Lezing {l.label}</span>
            </label>
          ))}
        </div>
      )}
      {interpretatie && (
        <Select aria-label="Signaleren" value={b.uitkomst === "gesignaleerd" ? b.geadresseerde ?? "" : "niet"} className="w-full sm:w-auto"
          onChange={(e) => {
            const v = e.target.value;
            zet(v === "niet" ? { ...b, uitkomst: null, geadresseerde: "" }
              : { ...b, uitkomst: "gesignaleerd", geadresseerde: v as Geadresseerde | "" });
          }}>
          <option value="niet">Niet signaleren</option>
          <option value="beleid">Signaleren aan het beleid (vastleggen in een beleidsregel)</option>
          <option value="wetgever">Signaleren aan de wetgever (de wet aanpassen)</option>
        </Select>
      )}
      <Select aria-label="Methode van de interpretatie" value={b.methode ?? ""} className="w-full sm:w-auto"
        onChange={(e) => zet({ ...b, methode: (e.target.value || null) as Methode | null })}>
        <option value="">{p.soort === "interpretatiekeuze" ? "Kies de methode" : "Methode (optioneel)"}</option>
        {(Object.keys(METHODE_LABEL) as Methode[]).map((m) => <option key={m} value={m}>{METHODE_LABEL[m]}</option>)}
      </Select>
      <AutoTextarea aria-label={signaleren ? "Welk beleid ontbreekt" : p.inhoud.lezingen.length ? "Waarom deze lezing" : "Hoe het verder gaat"} rows={2}
        className="w-full" value={b.motivering} onChange={(e) => zet({ ...b, motivering: e.target.value })}
        placeholder={signaleren ? "Welk beleid ontbreekt?" : p.inhoud.lezingen.length ? "Waarom deze lezing?" : "Hoe gaat het verder?"} />
      {fout && <Melding type="waarschuwing" compact>{fout}</Melding>}
      <ButtonRow>
        <Button size="sm" disabled={bezig} onClick={() => void leg()} data-besluit-vastleggen>Besluit vastleggen</Button>
      </ButtonRow>
    </fieldset>
  );
}

/** Een genomen besluit weer openzetten: de api heropent bij een leeg besluit. */
function Heropenen({ punt: p, werkgebiedId, onGewijzigd, nogTeToetsen }: {
  punt: OpenPunt; werkgebiedId: string; onGewijzigd: () => void; nogTeToetsen: number;
}) {
  const [fout, setFout] = useState<string | null>(null);
  const heropen = async () => {
    try {
      await besluitOpenPunt(werkgebiedId, p.id, p.revisie, { gekozen: "", motivering: "", methode: null });
      onGewijzigd();
    } catch (e) {
      setFout(foutTekst(e, "Heropenen is niet gelukt."));
      if (isRevisieConflict(e)) onGewijzigd();
    }
  };
  return (
    <div className="space-y-1">
      {nogTeToetsen > 0 && <p className="text-xs text-muted">{aantal(nogTeToetsen, "punt moet", "punten moeten")} nog getoetst worden.</p>}
      {fout && <Melding type="waarschuwing" compact>{fout}</Melding>}
      <Button size="sm" variant="secondary" onClick={() => void heropen()}>Besluit heropenen</Button>
    </div>
  );
}
