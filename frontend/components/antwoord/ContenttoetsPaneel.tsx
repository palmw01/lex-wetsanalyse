"use client";

// Het rapport van een contenttoets naast het gesprek (plan contenttoets, C6 en C7; de mockup "Bekijk de contenttoets"):
// de content zelf met elke bewering gemarkeerd in de kleur van haar oordeel, de telling als filter, een legenda, en
// daaronder per bevinding de bron en het voorstel. Een klik op een markering kiest haar bevinding; een klik op het nummer
// van een bevinding zet haar markering in beeld.
//
// C7: per bevinding het oordeel van de mens (eens of oneens met Lex, en het voorstel overgenomen, aangepast of
// afgewezen), bewaard op het bericht (api `toetsbesluiten`). De tekst kan met de overgenomen voorstellen erin, en het
// geheel gaat als Markdown naar het klembord of in een bestand.

import { useContext, useEffect, useMemo, useRef, useState } from "react";

import { knopKlasse } from "@/components/ui/Button";
import { StatusLabel, TOON } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Bevinding, GetoetstTegen, Rest, VoorRedacteur } from "./ContenttoetsBlok";
import { BehoudenFormulier, VoorstelStand, type BehoudenInvoer } from "./BehoudenOpBeleid";
import {
  dienKennisvoorstelIn, downloadTekst, foutTekst, haalToetsbesluiten, lijstMijnKennisvoorstellen, trekKennisvoorstelTerug,
  zetToetsbesluit,
} from "@/lib/api";
import { bestandsnaam } from "@/lib/artefactMarkdown";
import {
  BEHOUDEN, OORDEEL_LABEL, OORDEEL_TOON, OORDELEN, TOETSOORDEEL_LABEL, TOETSOORDELEN, VOORSTELBESLUIT_LABEL, aantallen, beoordeeld,
  contentDelen, hertoetsCommando, nieuweTekst, parseToetsbesluiten, tellingTekst, toetsMarkdown,
  type ContenttoetsBlok, type Oordeel, type ToetsBericht, type Toetsbesluit, type ToetsbesluitInvoer, type Toetsbevinding,
} from "@/lib/contenttoets";
import { KOPIEER_MISLUKT_KORT, useKopieer } from "@/lib/kopieer";
import { VOORSTELSTATUS_LABEL, isOpen, type Kennisvoorstel } from "@/lib/kennisvoorstel";
import { documentStand } from "@/lib/useBijlagen";
import { VulInContext } from "@/components/werkplek/ContextPaneel";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { Vinkje } from "@/components/ui/Icoon";

/** De markering in de content: de kleur van het oordeel, zoals het label. */
const MARK: Record<Oordeel, string> = {
  mogelijk_onjuist: "bg-aandacht-rood-bg decoration-aandacht-rood-rand",
  onvolledig: "bg-aandacht-geel-bg decoration-aandacht-geel-rand",
  niet_in_de_bron: "bg-surface-2 decoration-line",
  juist: "bg-aandacht-groen-bg decoration-aandacht-groen-rand",
};

/** Wat elke kleur betekent, in de woorden van de skill (references/rapport.md). */
const UITLEG: Record<Oordeel, string> = {
  mogelijk_onjuist: "de tekst zegt iets anders dan de bron",
  onvolledig: "er ontbreekt een voorwaarde, gevolg of uitzondering",
  niet_in_de_bron: "Lex vond hiervoor geen bron",
  juist: "klopt met de bron",
};

const KEUZE = "focus-ring inline-flex items-center gap-1 rounded-knop-xs border px-2.5 py-0.5 text-xs coarse:min-h-[44px]";
const keuze = (aan: boolean) => `${KEUZE} ${aan ? "border-lint bg-lint text-white" : "border-line bg-surface text-ink hover:border-lint/40"}`;
const TERUGNEMEN = "Gekozen. Klik nog eens om je keuze terug te nemen.";

/** Eén keuzeknop van de beoordeling: gekozen is lintblauw mét een vinkje (kleur draagt niet alleen), en de tooltip zegt
 *  dat nog eens klikken de keuze terugneemt. */
function Keuze({ aan, children, title, ...rest }: { aan: boolean; children: React.ReactNode }
  & Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "className" | "type" | "aria-pressed">) {
  return (
    <button type="button" aria-pressed={aan} className={keuze(aan)} title={title ?? (aan ? TERUGNEMEN : undefined)} {...rest}>
      {aan && <Vinkje className="h-3 w-3" />}
      {children}
    </button>
  );
}

export function ContenttoetsPaneel({ toets, bericht }: { toets: ContenttoetsBlok; bericht?: ToetsBericht }) {
  const n = aantallen(toets);
  const delen = useMemo(() => contentDelen(toets), [toets]);
  const [filter, setFilter] = useState<Oordeel | null>(null);
  const [gekozen, setGekozen] = useState<number>();
  const [metVoorstellen, setMetVoorstellen] = useState(false);
  const [besluiten, setBesluiten] = useState<Toetsbesluit[]>([]);
  const [fout, setFout] = useState<string>();
  // Behouden op beleid (plan contenttoets-bronnen): de voorstellen van deze toets, per bevinding; alleen met de proefvlag
  // `documenten` (de kennisbank waar ze heen gaan).
  const [voorstellen, setVoorstellen] = useState<Kennisvoorstel[]>([]);
  const [kanBehouden, setKanBehouden] = useState(false);
  const { stand: kopieerStand, kopieer } = useKopieer();
  const vulIn = useContext(VulInContext);
  const zichtbaar = (o: Oordeel) => !filter || filter === o;
  const bevindingen = toets.bevindingen.filter((b) => zichtbaar(b.oordeel));
  const per = useMemo(() => new Map(besluiten.map((d) => [d.nr, d])), [besluiten]);
  const bevindingVan = useMemo(() => new Map(toets.bevindingen.map((b) => [b.nr, b])), [toets]);

  // De besluiten staan bij het bericht, niet in het paneel: vers lezen bij elke opening, zodat een ander tabblad of
  // herladen hetzelfde toont.
  const gesprekId = bericht?.gesprek_id, runId = bericht?.run_id;
  useEffect(() => {
    if (!gesprekId || !runId) return;
    let levend = true;
    haalToetsbesluiten(gesprekId, runId).then((x) => levend && setBesluiten(parseToetsbesluiten(x)))
      .catch((e) => levend && setFout(foutTekst(e, "De besluiten bij deze toets konden niet worden geladen.")));
    return () => { levend = false; };
  }, [gesprekId, runId]);

  useEffect(() => {
    if (!gesprekId || !runId) return;
    let levend = true;
    documentStand().then((s) => {
      if (!levend || !s.aan) return;
      setKanBehouden(true);
      return lijstMijnKennisvoorstellen({ gesprekId, runId }).then((x) => levend && setVoorstellen(x));
    }).catch(() => undefined); // geen stand of geen voorstellen: dan staat de knop er niet, de toets blijft te lezen
    return () => { levend = false; };
  }, [gesprekId, runId]);

  const voorstelBij = useMemo(() => {
    const m = new Map<number, Kennisvoorstel>();
    for (const v of voorstellen) for (const h of v.herkomst) if (h.run_id === runId && h.gesprek_id === gesprekId) m.set(h.nr, v);
    return m;
  }, [voorstellen, gesprekId, runId]);

  async function herlaad() {
    if (!gesprekId || !runId) return;
    const [b, v] = await Promise.all([haalToetsbesluiten(gesprekId, runId), lijstMijnKennisvoorstellen({ gesprekId, runId })]);
    setBesluiten(parseToetsbesluiten(b));
    setVoorstellen(v);
  }

  async function behoud(nr: number, invoer: BehoudenInvoer) {
    if (!gesprekId || !runId) return;
    await dienKennisvoorstelIn({ herkomst: { gesprek_id: gesprekId, run_id: runId, nr }, bron: invoer.bron,
      toelichting: invoer.toelichting, vrijgave: true });
    await herlaad();
  }

  async function trekTerug(id: string) {
    await trekKennisvoorstelTerug(id);
    await herlaad();
  }

  async function besluit(nr: number, invoer: ToetsbesluitInvoer): Promise<boolean> {
    if (!gesprekId || !runId) return false;
    setFout(undefined);
    try {
      setBesluiten(parseToetsbesluiten(await zetToetsbesluit(gesprekId, runId, nr, invoer)));
      return true;
    } catch (e) {
      setFout(foutTekst(e, "Het besluit kon niet worden bewaard."));
      return false;
    }
  }

  function kies(nr: number, naar: "tekst" | "bevinding") {
    setGekozen(nr);
    const doel = naar === "tekst" ? `[data-toets-mark="${nr}"]` : `[data-toetsbevinding="${nr}"]`;
    requestAnimationFrame(() => document.querySelector(`[data-contenttoets-paneel] ${doel}`)?.scrollIntoView({ block: "center" }));
  }

  const markdown = () => toetsMarkdown(toets, besluiten, new Map([...voorstelBij].map(([nr, v]) =>
    [nr, { titel: v.titel, stand: VOORSTELSTATUS_LABEL[v.status].toLowerCase() }])));
  const aantalBeoordeeld = beoordeeld(toets, besluiten);
  const aantalOvergenomen = besluiten.filter((d) => {
    const b = bevindingVan.get(d.nr);
    return b && nieuweTekst(b, d);
  }).length;

  return (
    <div className="space-y-5" data-contenttoets-paneel>
      <div className="space-y-2">
        <GetoetstTegen blok={toets} />
        <p className="sr-only" aria-live="polite">{tellingTekst(toets)}</p>
        <KeuzeRij label="Toon alleen">
          <FilterChip gekozen={!filter} onKies={() => setFilter(null)} data-toets-filter="alle">
            Alle {toets.bevindingen.length}
          </FilterChip>
          {OORDELEN.filter((o) => n[o]).map((o) => (
            <FilterChip key={o} gekozen={filter === o} onKies={() => setFilter(filter === o ? null : o)} data-toets-filter={o}>
              {n[o]} {OORDEEL_LABEL[o].toLowerCase()}
            </FilterChip>
          ))}
        </KeuzeRij>
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {bericht && (
            <span className="mr-auto text-xs text-muted" data-toets-voortgang>
              Beoordeeld: {aantalBeoordeeld} van {toets.bevindingen.length}
            </span>
          )}
          <button type="button" className={knopKlasse("secondary", "sm")} data-toets-kopieer
            onClick={() => void kopieer(markdown())}>
            {kopieerStand === "gekopieerd" ? "Gekopieerd" : kopieerStand === "mislukt" ? KOPIEER_MISLUKT_KORT : "Kopieer als Markdown"}
          </button>
          <button type="button" className={knopKlasse("secondary", "sm")} data-toets-download
            onClick={() => downloadTekst(markdown(), bestandsnaam("contenttoets"), "text/markdown")}>
            Download (.md)
          </button>
        </div>
        {fout && <Melding type="fout" compact>{fout}</Melding>}
      </div>

      <VoorRedacteur blok={toets} />

      <section className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-sm font-semibold text-ink">De tekst</h4>
          {aantalOvergenomen > 0 && (
            <label className="flex items-center gap-1.5 text-xs text-muted">
              <input type="checkbox" checked={metVoorstellen} onChange={(e) => setMetVoorstellen(e.target.checked)} data-toets-met-voorstellen />
              Met de overgenomen voorstellen ({aantalOvergenomen})
            </label>
          )}
        </div>
        <div className="whitespace-pre-wrap break-words rounded-kaart border border-line bg-surface px-4 py-3 text-sm leading-7" data-toets-content>
          {delen.map((d, i) => {
            if (d.nr == null || !d.oordeel) return <span key={i}>{d.tekst}</span>;
            const nieuw = metVoorstellen ? nieuweTekst(bevindingVan.get(d.nr)!, per.get(d.nr)) : "";
            if (nieuw) {
              return (
                <span key={i} data-toets-vervangen={d.nr}>
                  <del className="text-muted">{d.tekst}</del>{" "}
                  <ins className="rounded-sm bg-aandacht-groen-bg px-0.5 text-ink no-underline">{nieuw}</ins>
                  <sup className="ml-0.5 font-semibold tabular-nums text-muted" aria-hidden>{d.nr}</sup>
                </span>
              );
            }
            return (
              // De markering is zelf de knop: een <button> is in Chrome altijd een blok in de regel en breekt de tekst.
              <mark key={i} data-toets-mark={d.nr} data-oordeel={d.oordeel} role="button" tabIndex={0}
                aria-label={`${d.tekst} – bevinding ${d.nr}, ${OORDEEL_LABEL[d.oordeel].toLowerCase()}`}
                onClick={() => kies(d.nr!, "bevinding")}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); kies(d.nr!, "bevinding"); } }}
                className={`focus-ring cursor-pointer rounded-sm px-0.5 text-ink [box-decoration-break:clone] underline decoration-2 underline-offset-4 ${MARK[d.oordeel]} ${zichtbaar(d.oordeel) ? "" : "opacity-30"} ${gekozen === d.nr ? "outline outline-2 outline-lint" : ""}`}>
                {d.tekst}<sup className="ml-0.5 font-semibold tabular-nums text-muted" aria-hidden>{d.nr}</sup>
              </mark>
            );
          })}
        </div>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label="Legenda" data-toets-legenda>
          {OORDELEN.map((o) => (
            <li key={o} className="flex items-center gap-1.5">
              <span className={`inline-block h-3 w-3 rounded-sm border ${TOON[OORDEEL_TOON[o]]}`} aria-hidden />
              <span><span className="font-medium text-ink">{OORDEEL_LABEL[o]}</span>: {UITLEG[o]}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-2">
        <h4 className="text-sm font-semibold text-ink">
          Per bewering{filter && <StatusLabel toon={OORDEEL_TOON[filter]} klein className="ml-2">{OORDEEL_LABEL[filter]}</StatusLabel>}
        </h4>
        <ol className="space-y-3">
          {bevindingen.map((b) => (
            <Bevinding key={b.nr} b={b} actief={gekozen === b.nr} onKies={() => kies(b.nr, "tekst")}
              beoordeling={bericht && <Beoordeling b={b} besluit={per.get(b.nr)} onBesluit={(i) => besluit(b.nr, i)}
                behouden={kanBehouden && b.oordeel === "niet_in_de_bron" ? {
                  voorstel: voorstelBij.get(b.nr), onIndienen: (i) => behoud(b.nr, i),
                  onTerugtrekken: (id) => trekTerug(id), onOpnieuw: vulIn ? () => vulIn(hertoetsCommando(toets)) : undefined,
                } : undefined} />} />
          ))}
        </ol>
      </section>

      <Rest blok={toets} />
    </div>
  );
}

/** Het oordeel van de mens over één bevinding: twee losse vragen, elk met een knop die je nog eens indrukt om het terug
 *  te nemen. Aanpassen opent een veld met het voorstel van Lex; een reden kan bij oneens en afwijzen. */
function Beoordeling({ b, besluit: d, onBesluit, behouden }: {
  b: Toetsbevinding; besluit?: Toetsbesluit; onBesluit: (invoer: ToetsbesluitInvoer) => Promise<boolean>;
  /** Alleen bij "niet in de bron" met de proefvlag: behouden op beleid met een voorstel van de bron. */
  behouden?: Behouden;
}) {
  const [bewerk, setBewerk] = useState<"tekst" | "reden" | "behouden" | null>(null);
  const isBehouden = d?.oordeel === BEHOUDEN;
  // Zolang het voorstel open is, ligt het besluit vast: eerst terugtrekken.
  const vast = isBehouden && (!behouden?.voorstel || isOpen(behouden.voorstel));
  const [tekst, setTekst] = useState("");
  const [reden, setReden] = useState("");
  // Na een klik op Aanpassen staat de cursor in het veld; alleen op die klik, nooit bij het laden.
  const tekstVeld = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { if (bewerk === "tekst") tekstVeld.current?.focus(); }, [bewerk]);
  const huidig: ToetsbesluitInvoer = { oordeel: d?.oordeel ?? null, voorstel: d?.voorstel ?? null, tekst: d?.tekst ?? "", reden: d?.reden ?? "" };
  const met = (w: ToetsbesluitInvoer) => {
    const nieuw = { ...huidig, ...w };
    if (nieuw.voorstel !== "aangepast") nieuw.tekst = "";
    return onBesluit(nieuw);
  };
  const vraagReden = d?.oordeel === "oneens" || d?.voorstel === "afgewezen";
  // Zolang je je eigen tekst schrijft, is Aanpassen de keuze in beeld; de bewaarde keuze komt terug bij Annuleer.
  const voorstel = bewerk === "tekst" ? "aangepast" : d?.voorstel;
  // Idem voor behouden op beleid: dat vervangt eens of oneens, dus er staat er nooit twee aan.
  const oordeel = bewerk === "behouden" ? BEHOUDEN : d?.oordeel;

  return (
    <div className="space-y-2 rounded-kaart border border-line bg-paper px-3 py-2.5" data-toets-beoordeling={b.nr}>
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={`Klopt het oordeel van Lex bij bevinding ${b.nr}?`}>
        <span className="mr-1 text-xs font-medium text-muted">Klopt het oordeel?</span>
        {TOETSOORDELEN.filter((o) => o !== BEHOUDEN).map((o) => (
          <Keuze key={o} aan={oordeel === o} data-toets-oordeel={o}
            disabled={vast} title={vast ? "Je behield deze bewering op beleid. Trek eerst je voorstel terug." : undefined}
            onClick={() => { setBewerk(null); void met({ oordeel: d?.oordeel === o ? null : o }); }}>
            {TOETSOORDEEL_LABEL[o]}
          </Keuze>
        ))}
        {(behouden || isBehouden) && (
          <Keuze aan={oordeel === BEHOUDEN} data-toets-oordeel={BEHOUDEN} disabled={isBehouden}
            title={isBehouden ? "Je behield deze bewering op beleid." : bewerk === "behouden" ? "Vul hieronder in waar de regel staat, of klik nog eens om te annuleren." : undefined}
            onClick={() => setBewerk(bewerk === "behouden" ? null : "behouden")}>
            {TOETSOORDEEL_LABEL[BEHOUDEN]}
          </Keuze>
        )}
      </div>
      {bewerk === "behouden" && behouden && !isBehouden && (
        <BehoudenFormulier nr={b.nr} onAnnuleer={() => setBewerk(null)}
          onIndienen={async (i) => { await behouden.onIndienen(i); setBewerk(null); }} />
      )}
      {isBehouden && behouden?.voorstel && (
        <VoorstelStand voorstel={behouden.voorstel} onTerugtrekken={() => behouden.onTerugtrekken(behouden.voorstel!.id)}
          onOpnieuw={behouden.onOpnieuw} />
      )}
      {b.voorstel && !isBehouden && (
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={`Het voorstel bij bevinding ${b.nr}`}>
          <span className="mr-1 text-xs font-medium text-muted">Het voorstel</span>
          <Keuze aan={voorstel === "overgenomen"} data-toets-voorstel="overgenomen"
            onClick={() => { setBewerk(null); void met({ voorstel: d?.voorstel === "overgenomen" ? null : "overgenomen" }); }}>Overnemen</Keuze>
          <Keuze aan={voorstel === "aangepast"} data-toets-voorstel="aangepast"
            title={bewerk === "tekst" ? "Pas de tekst hieronder aan en klik op Bewaar." : voorstel === "aangepast" ? "Jouw tekst wijzigen." : undefined}
            onClick={() => { setTekst(d?.voorstel === "aangepast" ? d.tekst : b.voorstel); setBewerk("tekst"); }}>Aanpassen</Keuze>
          <Keuze aan={voorstel === "afgewezen"} data-toets-voorstel="afgewezen"
            onClick={() => { setBewerk(null); void met({ voorstel: d?.voorstel === "afgewezen" ? null : "afgewezen" }); }}>Afwijzen</Keuze>
        </div>
      )}
      {bewerk === "tekst" && (
        <form className="space-y-1.5" data-toets-aanpassen
          onSubmit={async (e) => { e.preventDefault(); if (tekst.trim() && await met({ voorstel: "aangepast", tekst: tekst.trim() })) setBewerk(null); }}>
          <label className="block text-xs font-medium text-muted" htmlFor={`toets-tekst-${b.nr}`}>Jouw tekst</label>
          <textarea id={`toets-tekst-${b.nr}`} value={tekst} onChange={(e) => setTekst(e.target.value)} rows={3} maxLength={4000} ref={tekstVeld}
            className="w-full rounded-md border border-line bg-paper px-2 py-1.5 text-sm text-ink focus-ring" />
          <div className="flex gap-2">
            <button type="submit" className={knopKlasse("primary", "sm")} disabled={!tekst.trim()}>Bewaar</button>
            <button type="button" className={knopKlasse("secondary", "sm")} onClick={() => setBewerk(null)}>Annuleer</button>
          </div>
        </form>
      )}
      {bewerk === "reden" && (
        <form className="space-y-1.5" data-toets-reden
          onSubmit={async (e) => { e.preventDefault(); if (await met({ reden: reden.trim() })) setBewerk(null); }}>
          <label className="block text-xs font-medium text-muted" htmlFor={`toets-reden-${b.nr}`}>Waarom?</label>
          <textarea id={`toets-reden-${b.nr}`} value={reden} onChange={(e) => setReden(e.target.value)} rows={2} maxLength={2000}
            className="w-full rounded-md border border-line bg-paper px-2 py-1.5 text-sm text-ink focus-ring" />
          <div className="flex gap-2">
            <button type="submit" className={knopKlasse("primary", "sm")}>Bewaar</button>
            <button type="button" className={knopKlasse("secondary", "sm")} onClick={() => setBewerk(null)}>Annuleer</button>
          </div>
        </form>
      )}
      {d?.voorstel === "aangepast" && bewerk !== "tekst" && (
        <p className="text-sm text-ink" data-toets-nieuwe-tekst><span className="text-xs font-medium text-muted">Jouw tekst: </span>{d.tekst}</p>
      )}
      {d?.reden && bewerk !== "reden" && (
        <p className="text-sm text-ink"><span className="text-xs font-medium text-muted">Reden: </span>{d.reden}</p>
      )}
      {vraagReden && bewerk === null && (
        <button type="button" className="focus-ring rounded text-xs text-lint underline underline-offset-2" data-toets-reden-knop
          onClick={() => { setReden(d?.reden ?? ""); setBewerk("reden"); }}>
          {d?.reden ? "Reden wijzigen" : "Reden toevoegen"}
        </button>
      )}
      {d && (
        <p className="text-2xs text-muted" data-toets-besluit-door>
          {[d.oordeel && (isBehouden ? TOETSOORDEEL_LABEL[BEHOUDEN] : `${TOETSOORDEEL_LABEL[d.oordeel]} met Lex`), d.voorstel && `voorstel ${VOORSTELBESLUIT_LABEL[d.voorstel].toLowerCase()}`]
            .filter(Boolean).join(", ")} · {d.door}
          <span className="ml-2">Klik een gekozen knop nog eens om je keuze terug te nemen.</span>
        </p>
      )}
    </div>
  );
}

/** Wat het paneel aan een bevinding meegeeft om haar op beleid te behouden. */
interface Behouden {
  voorstel?: Kennisvoorstel;
  onIndienen: (invoer: BehoudenInvoer) => Promise<void>;
  onTerugtrekken: (id: string) => Promise<void>;
  onOpnieuw?: () => void;
}
