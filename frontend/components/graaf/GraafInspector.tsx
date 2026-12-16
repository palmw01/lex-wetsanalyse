"use client";

import { aantal } from "@/lib/aantal";
import { Uitklap } from "@/components/ui/Uitklap";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import type { Onderwerp } from "@/lib/vraagLex";
import { useState, type ReactNode } from "react";
import { ChevronOmlaag, Kruis, Richten } from "@/components/ui/Icoon";
import { LIFECYCLE_LABEL } from "@/lib/annotatie";
import { jasStyle } from "@/lib/jas";
import { SOORT_LABEL, tellingTekst, type Hoofdactie, type RelatieGroepNaam, type RelatieRegel, type Telling } from "@/lib/graaf/bediening";
import type { GraafModel, KnoopData } from "@/lib/graaf/model";
import { eigenKleur } from "@/lib/graaf/stijl";
import type { Lifecycle } from "@/lib/types";
import type { NodeElement } from "@/lib/annotatieNode";
import { WaaromUitklap } from "@/components/annotaties/WaaromUitklap";
import { verwijzingTekst, verwijzingVoor, type KnoopInfo } from "@/lib/graaf/knoopinfo";
import { KnoopFeiten } from "./KnoopFeiten";
import { WettekstBlok } from "@/components/wettekst/WettekstBlok";
import type { DetailStand } from "./useKnoopDetail";
import { knopKlasse } from "@/components/ui/Button";
import { StatusLabel } from "@/components/ui/Lijst";
import { geldtVoor, waardeUitFormule } from "@/lib/geldigheid";

const ICOON = "focus-ring flex h-8 w-8 items-center justify-center rounded-knop text-muted hover:bg-surface hover:text-ink coarse:h-11 coarse:w-11";
const TEKSTKNOP = "focus-ring rounded px-1 py-1 text-xs text-lint underline-offset-2 hover:underline coarse:min-h-11";
const HOOFD = knopKlasse("primary", "sm");
const ZICHTBAAR_PER_GROEP = 5;

/** Wat is dit? Eén kaart per gekozen knoop, meteen helemaal open: naam, de wettekst met de markeringen
 *  erin, bij een markering alles wat de reviewkaart ook weet (alleen lezen), en de relaties per soort.
 *  Je blijft in de graaf: een markering in de tekst of een relatie kiezen doet dat in de graaf, en naar
 *  de tekst gaan is een rustige link, geen hoofdknop. Zonder keuze: wat het antwoord noemt.
 *
 *  Smal (zijpaneel) staat de kaart onder de graaf, met een eigen scroll, en is hij in te klappen. De
 *  aanroeper geeft hem per keuze een `key`: een nieuwe keuze begint open en bovenaan. */

export function GraafInspector({ model, id, detail, info, element, ongedekt, hoofdactie, laadt, groepen, telling, doelen, smal,
  onCentreer, onSluit, onHoofdactie, vraag, onKies, doelenKop = "Dit antwoord", extra }: {
  model: GraafModel;
  id: string | null;
  /** De wettekst van de gekozen bepaling, of voor een markering die van haar anker. */
  detail: DetailStand;
  /** Wat de kennisgraaf over de knoop weet (`GET knoop`); `null` bij een markering of klasse. */
  info: KnoopInfo | "laden" | "fout" | null;
  /** Het element achter een markeringsknoop: toelichting, alternatieven, spoor. */
  element?: NodeElement | "laden" | "fout";
  /** Wat het antwoord noemt, voor de inspector zonder keuze. */
  doelen: string[];
  /** De zinsdelen zonder detectortreffer van deze bronknoop (de laag Dekking). */
  ongedekt?: string[];
  hoofdactie: Hoofdactie; laadt: boolean;
  groepen: { naam: RelatieGroepNaam; regels: RelatieRegel[] }[];
  telling: Telling;
  smal: boolean;
  onCentreer: () => void; onSluit: () => void; onHoofdactie: () => void;
  /** Waar *Vraag Lex* over gaat: de gekozen knoop als onderwerp (`VraagLexKnop`); zonder geen knop. */
  vraag?: Onderwerp;
  onKies: (id: string) => void;
  doelenKop?: string;
  /** Een extra handeling naast de hoofdactie, van de pagina die de graaf toont. */
  extra?: ReactNode;
}) {
  const [klapstand, setIngeklapt] = useState(false);
  // Inklappen bestaat alleen smal; vergroot je, dan staan de details altijd open.
  const ingeklapt = smal && klapstand;
  // "Alle n tonen" geldt per knoop en groep, niet voor de volgende knoop die je kiest.
  const [allesOpen, setAllesOpen] = useState<Record<string, boolean>>({});
  const knoop: (KnoopData & { id: string }) | undefined = id && model.hasNode(id) ? { ...model.getNodeAttributes(id), id } : undefined;
  if (!knoop) return <GeenKeuze model={model} doelen={doelen} doelenKop={doelenKop} telling={telling} onKies={onKies} />;
  const el = typeof element === "object" ? element : undefined;
  const toonAlles = (sleutel: string) => setAllesOpen((a) => ({ ...a, [sleutel]: true }));

  return <div className="flex min-h-0 flex-1 flex-col" data-testid="graaf-detail">
    <InspectorKop knoop={knoop} smal={smal} ingeklapt={ingeklapt} onCentreer={onCentreer} onSluit={onSluit}
      onKlap={() => setIngeklapt((v) => !v)} />
    <InspectorActies knoop={knoop} hoofdactie={hoofdactie} laadt={laadt} vraag={vraag} extra={extra} onHoofdactie={onHoofdactie} />

    {!ingeklapt && <div className="min-h-0 space-y-3 overflow-y-auto border-t border-line px-4 py-3">
      {knoop.soort === "markering" && <MarkeringKop knoop={knoop} />}
      {knoop.soort === "markering" && el && <MarkeringDetail el={el} />}
      {knoop.soort === "begrip" && <BegripBlok knoop={knoop} onKies={onKies} />}
      {knoop.soort === "impliciet" && <div className="space-y-1 text-xs" data-testid="graaf-impliciet">
        <p className="text-2xs text-muted">Impliciete partij · de tekst noemt haar niet; vastgelegd door een jurist.</p>
        {knoop.toelichting && <p className="border-l-2 border-line pl-2 text-ink">{knoop.toelichting}</p>}
      </div>}
      {knoop.begrip_bron !== "wet" && <KnoopWettekst detail={detail} knoop={knoop} gekozen={knoop.soort === "markering" ? knoop.element_id : undefined}
        kiesbaar={(e) => model.hasNode(`element:${e}`)} onKies={(e) => onKies(`element:${e}`)} />}
      {knoop.soort === "markering" && <MarkeringStand element={element} knoopId={knoop.id} />}
      {ongedekt && ongedekt.length > 0 && <DekkingBlok ongedekt={ongedekt} alles={!!allesOpen[`${knoop.id}|dekking`]}
        onAlles={() => toonAlles(`${knoop.id}|dekking`)} />}
      {knoop.soort === "extern" && <p className="text-xs text-muted">Deze bepaling staat niet in de kennisgraaf; alleen de verwijzing ernaar is bekend.</p>}
      {info && <KnoopFeiten info={info} opKaart={(iri) => model.hasNode(iri)} onKies={onKies} />}
      {groepen.map(({ naam, regels }) => (
        <RelatieGroep key={naam} model={model} naam={naam} regels={regels} info={info} alles={!!allesOpen[`${knoop.id}|${naam}`]}
          onAlles={() => toonAlles(`${knoop.id}|${naam}`)} onKies={onKies} />
      ))}
    </div>}
  </div>;
}

type Knoop = KnoopData & { id: string };

/** Zonder keuze: wat het antwoord noemt, de telling, en hoe je kiest. */
function GeenKeuze({ model, doelen, doelenKop, telling, onKies }: {
  model: GraafModel; doelen: string[]; doelenKop: string; telling: Telling; onKies: (id: string) => void;
}) {
  const genoemd = doelen.filter((d) => model.hasNode(d));
  return <div className="min-h-0 overflow-y-auto p-4 text-xs text-muted" data-testid="graaf-detail">
    {genoemd.length > 0 && <>
      <p className="text-3xs font-semibold uppercase tracking-wide text-faint">{doelenKop}</p>
      <ul className="mb-3 mt-1 space-y-0.5">
        {genoemd.map((d) => { const a = model.getNodeAttributes(d); const n = markeringenOp(model, d); return <li key={d}>
          <button type="button" onClick={() => onKies(d)} className="focus-ring flex min-h-[24px] w-full items-baseline gap-2 rounded px-1 py-0.5 text-left text-xs hover:bg-surface coarse:min-h-11">
            <span className="mt-1 h-2 w-2 shrink-0 self-start rounded-full border border-black/10" style={{ background: eigenKleur(a) }} />
            <span className="truncate text-lint">{a.naam}</span>
            {n > 0 && <span className="shrink-0 text-faint">{aantal(n, "markering", "markeringen")}</span>}
          </button>
        </li>; })}
      </ul>
    </>}
    <p className="text-ink">{tellingTekst(telling) || "Nog niets geladen."}</p>
    <p className="mt-1 text-faint">Klik een knoop of een markering aan: hier zie je meteen alles erover. Klik op de achtergrond om terug te gaan naar het antwoord.</p>
  </div>;
}

/** De kop: soort en naam, met centreren, (smal) inklappen en de keuze opheffen. */
function InspectorKop({ knoop, smal, ingeklapt, onCentreer, onSluit, onKlap }: {
  knoop: Knoop; smal: boolean; ingeklapt: boolean; onCentreer: () => void; onSluit: () => void; onKlap: () => void;
}) {
  return (
    <div className="flex items-start gap-2 px-4 pb-2 pt-3">
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-1.5 text-3xs font-semibold uppercase tracking-wide text-faint">
          <span className="h-2 w-2 shrink-0 rounded-full border border-black/10" style={{ background: eigenKleur(knoop) }} />
          {SOORT_LABEL[knoop.soort]}{knoop.rand && knoop.soort !== "extern" ? " · buiten wat geladen is" : ""}
        </p>
        <h3 className="mt-0.5 text-sm font-semibold leading-snug text-ink">{knoop.naam}</h3>
      </div>
      <button type="button" className={ICOON} onClick={onCentreer} aria-label="Centreren" title="Centreren"><Richten /></button>
      {smal && <button type="button" className={ICOON} onClick={onKlap} aria-expanded={!ingeklapt}
        aria-label={ingeklapt ? "Details tonen" : "Details inklappen"} title={ingeklapt ? "Details tonen" : "Details inklappen"}>
        <ChevronOmlaag className={ingeklapt ? "rotate-180" : ""} /></button>}
      <button type="button" className={ICOON} onClick={onSluit} aria-label="Selectie opheffen" title="Selectie opheffen"><Kruis /></button>
    </div>
  );
}

/** De gevulde knop alleen voor wat in de graaf blijft; naar de tekst of een ander artikel is een link. */
function tekstLabelVan(hoofdactie: Hoofdactie, knoop: Knoop): string {
  if (hoofdactie === "tekst") return knoop.soort === "markering" ? "Beoordeel in de tekst" : "Bekijk in de tekst";
  return hoofdactie === "wissel" ? "Open in het paneel" : "";
}

function InspectorActies({ knoop, hoofdactie, laadt, vraag, extra, onHoofdactie }: {
  knoop: Knoop; hoofdactie: Hoofdactie; laadt: boolean; vraag?: Onderwerp; extra?: ReactNode; onHoofdactie: () => void;
}) {
  if (!hoofdactie && !vraag && !extra) return null;
  const tekstLabel = tekstLabelVan(hoofdactie, knoop);
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 pb-3">
      {hoofdactie === "laden" && <button type="button" className={HOOFD} onClick={onHoofdactie} disabled={laadt}>{laadt ? "Laden…" : "In de graaf laden"}</button>}
      {tekstLabel && <button type="button" className={TEKSTKNOP} onClick={onHoofdactie}>{tekstLabel}</button>}
      {vraag && <VraagLexKnop onderwerp={vraag} />}
      {extra}
    </div>
  );
}

/** De klasse van een markering, haar stand en herkomst. */
function MarkeringKop({ knoop }: { knoop: Knoop }) {
  // Een onbeoordeeld voorstel zegt zijn herkomst al ("voorstel van Lex").
  const toonHerkomst = knoop.herkomst && !(knoop.herkomst !== "mens" && knoop.lifecycle === "voorgesteld");
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className={`inline-block rounded border px-2 py-0.5 text-2xs ${jasStyle(knoop.klasse)}`}>{knoop.klasse}</span>
      {knoop.lifecycle && <span className="text-2xs text-muted">{LIFECYCLE_LABEL[knoop.lifecycle as Lifecycle] || knoop.lifecycle}</span>}
      {toonHerkomst && <StatusLabel>
        {knoop.herkomst === "mens" ? "door een jurist" : "voorstel van Lex"}</StatusLabel>}
      {knoop.aandacht === "geel" && <StatusLabel toon="geel">Keuze voor jou</StatusLabel>}
      {knoop.aandacht === "groen" && <StatusLabel toon="groen">Nagekeken door Lex</StatusLabel>}
    </div>
  );
}

/** Zolang de details van een markering laden of als ze niet laden, en daarna *Waarom?*. */
function MarkeringStand({ element, knoopId }: { element?: NodeElement | "laden" | "fout"; knoopId: string }) {
  if (element === "laden") return <p className="text-xs text-faint">Details ophalen…</p>;
  if (element === "fout") return <p className="text-xs text-faint">De details van deze markering konden niet worden opgehaald.</p>;
  return element ? <WaaromUitklap key={knoopId} el={element} beginOpen /> : null;
}

/** Een begrip: een wettelijk begrip met zijn definities, of een analyse-uitkomst van het werkgebied. */
function BegripBlok({ knoop, onKies }: { knoop: Knoop; onKies: (id: string) => void }) {
  if (knoop.begrip_bron !== "wet") {
    return <p className="text-2xs text-muted" data-testid="graaf-begrip">
      {BEGRIP_STATUS[knoop.status ?? ""] ?? "Begrip"} · een analyse-uitkomst van dit werkgebied, geen wettelijke definitie.
      {!knoop.tekst && " Er is nog geen definitie."}</p>;
  }
  return (
    <div className="space-y-2" data-testid="graaf-wetbegrip">
      <p className="text-2xs text-muted">Wettelijk begrip · de wet zelf legt de betekenis vast.</p>
      {knoop.definities?.map((d) => <div key={d.bron_iri} className="text-xs">
        {d.aanhef && <p className="text-muted">{d.aanhef}</p>}
        <blockquote className="mt-0.5 border-l-2 border-line pl-2 text-ink">{d.tekst}</blockquote>
        <p className="mt-0.5 text-2xs text-faint">
          <button type="button" onClick={() => onKies(d.bron_iri)} className="focus-ring rounded text-lint underline">{d.vindplaats || d.bron_iri}</button>
          {/* Dezelfde woorden als in het antwoord van Lex (`lib/geldigheid.ts`); de formule zelf als titel. */}
          {" · "}<span title={d.formule ? `“${d.formule}”` : undefined}>{geldtVoor(d.bereik, { waarde: waardeUitFormule(d.bereik, d.formule) }) || geldtVoor("regeling")}</span>
        </p>
      </div>)}
    </div>
  );
}

/** De zinsdelen zonder detectortreffer: een meting van de detectoren, geen oordeel. */
function DekkingBlok({ ongedekt, alles, onAlles }: { ongedekt: string[]; alles: boolean; onAlles: () => void }) {
  const toon = alles ? ongedekt : ongedekt.slice(0, ZICHTBAAR_PER_GROEP);
  return <div data-testid="graaf-dekking">
    <p className="text-2xs font-semibold text-muted">Zonder detectortreffer <span className="font-normal text-faint">({ongedekt.length})</span></p>
    <ul className="mt-1 space-y-0.5 pl-4">
      {toon.map((t, i) => <li key={i} className="text-xs text-muted">“{t}”</li>)}
    </ul>
    {ongedekt.length > ZICHTBAAR_PER_GROEP && !alles && <button type="button" className={`${TEKSTKNOP} ml-4`}
      onClick={onAlles}>Alle {ongedekt.length} tonen</button>}
    <p className="mt-1 pl-4 text-3xs text-faint">Een meting van de detectoren, geen oordeel. Markeren doe je in de tekst.</p>
  </div>;
}

/** Eén soort relatie van de gekozen knoop. Een lijn draagt alleen de ankertekst; soort, doel en betrouwbaarheid staan op
 *  de verwijzing. */
function RelatieGroep({ model, naam, regels, info, alles, onAlles, onKies }: {
  model: GraafModel; naam: RelatieGroepNaam; regels: RelatieRegel[]; info: KnoopInfo | "laden" | "fout" | null;
  alles: boolean; onAlles: () => void; onKies: (id: string) => void;
}) {
  const richting = naam === "Verwijst naar" ? "uit" : naam === "Wordt verwezen door" ? "in" : undefined;
  const verwijzingen = richting && info && typeof info === "object" ? info.verwijzingen : [];
  const toon = alles ? regels : regels.slice(0, ZICHTBAAR_PER_GROEP);
  return <Uitklap open={regels.length <= ZICHTBAAR_PER_GROEP} samenvatting={<>{naam} <span className="font-normal text-faint">({regels.length})</span></>}>
    <ul className="mt-1 space-y-0.5 pl-4">
      {toon.map(({ id: ander, anker_tekst }) => { const a = model.getNodeAttributes(ander); return <li key={ander}>
        <button type="button" onClick={() => onKies(ander)} className="focus-ring flex min-h-[24px] w-full items-baseline gap-2 rounded px-1 py-0.5 text-left text-xs hover:bg-surface coarse:min-h-11">
          <span className="mt-1 h-2 w-2 shrink-0 self-start rounded-full border border-black/10" style={{ background: eigenKleur(a) }} />
          <span className="min-w-0">
            <span className="flex items-baseline gap-2">
              <span className="truncate text-lint">{a.naam}</span>
              {anker_tekst && <span className="truncate text-faint">“{anker_tekst}”</span>}
            </span>
            {richting && <VerwijzingRegel v={verwijzingVoor(verwijzingen, richting, ander, anker_tekst)} />}
          </span>
        </button>
      </li>; })}
    </ul>
    {regels.length > ZICHTBAAR_PER_GROEP && !alles && <button type="button" className={`${TEKSTKNOP} ml-4`}
      onClick={onAlles}>Alle {regels.length} tonen</button>}
  </Uitklap>;
}

function VerwijzingRegel({ v }: { v: ReturnType<typeof verwijzingVoor> }) {
  if (!v) return null;
  return <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-3xs text-faint" data-testid="graaf-verwijzing">
    {verwijzingTekst(v)}
    {v.betrouwbaarheid === "laag" && <StatusLabel toon="geel" klein className="ml-1">lage betrouwbaarheid</StatusLabel>}
  </span>;
}

/** Hoeveel markeringen er op een bronknoop of iets daaronder liggen. */
function markeringenOp(g: GraafModel, id: string): number {
  let n = 0;
  const stapel = [id];
  while (stapel.length) {
    const x = stapel.pop()!;
    g.forEachInEdge(x, (_, a) => { if (a.soort === "markeert") n++; });
    g.forEachOutEdge(x, (_, a, __, doel) => { if (a.soort === "bevat") stapel.push(doel); });
  }
  return n;
}

const BEGRIP_STATUS: Record<string, string> = { geaccordeerd: "Geaccordeerd", concept: "Concept", vervangen: "Vervangen" };

/** De wettekst bij de keuze: met de markeringen erin als die er is, anders wat het model weet. */
function KnoopWettekst({ detail, knoop, gekozen, kiesbaar, onKies }: {
  detail: DetailStand; knoop: KnoopData; gekozen?: string; kiesbaar: (elementId: string) => boolean; onKies: (elementId: string) => void;
}) {
  if (detail === "laden") return <p className="border-l-2 border-lint/20 pl-3 text-xs text-faint">Tekst ophalen…</p>;
  if (detail && detail !== "fout" && detail.segmenten.some((s) => s.tekst.trim())) {
    return <WettekstBlok segmenten={detail.segmenten} elementen={detail.elementen} gekozen={gekozen} kiesbaar={kiesbaar} onKies={onKies} />;
  }
  // Een markering zonder tekst eromheen: het fragment zelf, letterlijk.
  if (knoop.soort === "markering") return knoop.tekst ? <blockquote className="border-l-2 border-lint/20 pl-3 text-xs leading-relaxed text-ink">“{knoop.tekst}”</blockquote> : null;
  if (knoop.tekst) return <p className="border-l-2 border-lint/20 pl-3 text-xs leading-relaxed text-muted">{knoop.tekst}</p>;
  if (detail === "fout") return <p className="text-xs text-faint">De tekst kon niet worden opgehaald.</p>;
  return null;
}

/** Wat de reviewkaart over een markering weet, alleen lezen: toelichting, de uitleg van de review en
 *  de alternatieven. Beoordelen gebeurt in de tekst. */
function MarkeringDetail({ el }: { el: NodeElement }) {
  return <div className="space-y-2 text-xs" data-testid="graaf-markering">
    {el.toelichting && <p className="text-ink"><span className="font-semibold text-muted">Toelichting: </span>{el.toelichting}</p>}
    {el.review_uitleg && <p className="text-ink"><span className="font-semibold text-muted">Review: </span>{el.review_uitleg}</p>}
    {!!el.alternatieven?.length && <div>
      <p className="text-2xs font-semibold text-muted">Alternatieven</p>
      <div className="mt-1 flex flex-wrap gap-1">
        {el.alternatieven.map((a) => <span key={a.klasse} title={a.motivatie || undefined}
          className={`inline-block rounded border px-1.5 py-0.5 text-2xs ${jasStyle(a.klasse)}`}>{a.klasse}</span>)}
      </div>
    </div>}
  </div>;
}
