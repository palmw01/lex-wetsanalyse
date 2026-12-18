"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { BewerkKnop, BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { Button } from "@/components/ui/Button";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { Field, Input, Select } from "@/components/ui/Field";
import { Plus } from "@/components/ui/Icoon";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg, LeegWaarde } from "@/components/ui/Leeg";
import { Lijst, LijstRij, Regel as Veld, Regels, StandLabel, StatusLabel } from "@/components/ui/Lijst";
import { MeerMenu, MenuKnop, MenuVerwijder } from "@/components/ui/MeerMenu";
import { Melding } from "@/components/ui/Melding";
import { Kaart, SplitDetail } from "@/components/ui/Pagina";
import { Uitklap } from "@/components/ui/Uitklap";
import { VolgordeInvoer, nieuweSleutel, type VolgordeRegel } from "@/components/ui/VolgordeInvoer";
import { accordeerScenario, foutTekst, haalScenarioRevisies, heropenScenario, lijstBegrippen, wijzigScenario } from "@/lib/api";
import { datumTijd } from "@/lib/datum";
import {
  EFFECT_LABEL, EFFECT_RELATIE, STAP_SOORT_LABEL, betrekkingTekst, isGeanalyseerd, rustOpVoorstel,
  nieuweStap, scenarioSoort, verschuif,
  type Effect, type Rechtsbetrekking, type Rechtsgevolg, type Scenario, type ScenarioInhoud as Inhoud, type ScenarioRevisie,
  type Stap, type StapSoort, type Verwijzing,
} from "@/lib/scenario";
import type { ScenarioStand } from "@/lib/useScenario";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { ScenarioSignalen, StapDeelvragen, StapKoppelingContext, useScenarioControle } from "@/components/werkgebieden/ScenarioKoppeling";
import { AanvulSignalen, NaspeelModus } from "@/components/werkgebieden/ScenarioNaspelen";
import { VoorstelUitAnalyse } from "@/components/werkgebieden/ScenarioVoorstel";
import type { Werkgebied } from "@/lib/types";
import { elementPad, scenarioPad } from "@/lib/werkgebiedPaden";
import { aantal } from "@/lib/aantal";

/** De stand van een scenario in een kop: status, soort en revisie. */
export function ScenarioStatus({ scenario }: { scenario: Scenario }) {
  return <>
    <StandLabel stand={scenario.stand} />
    <span className="text-xs text-muted">{scenarioSoort(scenario)} · revisie {scenario.revisie}</span>
  </>;
}

/** Eén juridisch scenario (G10b): het pad van één burger of bedrijf door de regels, als tijdlijn. Links het scenario en de
 *  stappen op volgorde (per stap de toestand ervoor, het rechtsfeit, de rechtsgevolgen en de toestand erna), rechts de
 *  beoordeling en de historie; smal onder elkaar (`SplitDetail`). Dezelfde inhoud op de pagina en naast het gesprek.
 *
 *  Lezen, bewerken en besluiten gebeurt hier; een scenario opstellen of aanvullen met Lex vraag je in het gesprek (het
 *  artefactmodel). Bewerken gaat per blok ter plekke (`useBewerken`), elke wijziging met de revisie in beeld. */
export function ScenarioInhoud({ stand, wg, scenarios, onGewijzigd }: {
  stand: ScenarioStand;
  /** Het werkgebied: de praktijkvoorbeelden om uit te kiezen, en de deelvragen om aan een stap te koppelen (G10d). */
  wg?: Pick<Werkgebied, "id" | "naam" | "revisie" | "deelvragen" | "praktijkvoorbeeld" | "praktijkvoorbeelden"> | null;
  /** De andere scenario's van het werkgebied: waarvan dit een variant is. */
  scenarios?: Scenario[] | null;
  /** Na een koppeling of uitzondering: het werkgebied en de scenario's opnieuw laden (de koppelingen staan erin). */
  onGewijzigd?: () => void;
}) {
  const { scenario, laad: laadScenario } = stand;
  // De modus (G10e): het scenario lezen en bewerken, of het naspelen. Naspelen kan alleen op de stand van nu.
  const [modus, setModus] = useState<"scenario" | "naspelen">("scenario");
  // De controle van 1e (G10d): opnieuw bij elke revisie van het scenario en na elke koppeling.
  const { controle, laad: laadControle } = useScenarioControle(stand.alleenLezen ? undefined : wg?.id, scenario?.revisie);
  const naWijziging = useCallback(() => { laadScenario(); laadControle(); onGewijzigd?.(); }, [laadScenario, laadControle, onGewijzigd]);
  const koppeling = useMemo(() => (wg && scenario && !stand.alleenLezen
    ? { wg, scenarioId: scenario.id, kan: true, naWijziging } : null), [wg, scenario, stand.alleenLezen, naWijziging]);
  if (!scenario) {
    return <LaadStand wat="Het scenario" fout={stand.fout} onOpnieuw={stand.laad}
      verwijderd={stand.verwijderd ? "Dit scenario is verwijderd." : undefined} />;
  }
  const bewaar = (inhoud: Inhoud, gelukt?: string) =>
    stand.muteer((r) => wijzigScenario(scenario.werkgebied_id, scenario.id, r, inhoud), gelukt);
  const naspelen = modus === "naspelen" && !stand.alleenLezen;
  const hoofd = naspelen ? (
    <NaspeelModus scenario={scenario} kan={!stand.alleenLezen} naWijziging={naWijziging}
      toonStap={(st) => <StapJuridisch stap={st} werkgebiedId={scenario.werkgebied_id} />} />
  ) : <>
    <Kenmerken scenario={scenario} wg={wg} scenarios={scenarios} kan={!stand.alleenLezen} bewaar={bewaar} />
    {!stand.alleenLezen && <VoorstelUitAnalyse scenario={scenario} kan bewaar={bewaar} />}
    <Tijdlijn scenario={scenario} kan={!stand.alleenLezen} bewaar={bewaar} />
  </>;
  const zij = <>
    <Beoordeling stand={stand} scenario={scenario} />
    {!stand.alleenLezen && <Historie scenario={scenario} />}
  </>;
  return (
    <div data-scenario-inhoud={scenario.id} data-scenario-status={scenario.status}>
      {stand.melding && <Melding type={stand.melding.type} className="mb-4" data-scenario-melding>{stand.melding.tekst}</Melding>}
      {koppeling && (
        <ScenarioSignalen wg={koppeling.wg} controle={controle} scenarioId={scenario.id} naWijziging={naWijziging}
          scenarios={(scenarios ?? []).some((x) => x.id === scenario.id)
            ? (scenarios ?? []).map((x) => (x.id === scenario.id ? scenario : x)) : [...(scenarios ?? []), scenario]} />
      )}
      {!stand.alleenLezen && <AanvulSignalen scenario={scenario} kan naWijziging={naWijziging} />}
      {!stand.alleenLezen && (
        <KeuzeRij label="Weergave van het scenario" rol="tablist" className="mb-4">
          <FilterChip rol="tab" gekozen={!naspelen} onKies={() => setModus("scenario")} data-modus="scenario">Scenario</FilterChip>
          <FilterChip rol="tab" gekozen={naspelen} onKies={() => setModus("naspelen")} data-modus="naspelen">Naspelen</FilterChip>
        </KeuzeRij>
      )}
      <StapKoppelingContext.Provider value={koppeling}>
        <SplitDetail hoofd={hoofd} zij={zij} />
      </StapKoppelingContext.Provider>
    </div>
  );
}

type Bewaar = (inhoud: Inhoud, gelukt?: string) => Promise<boolean>;

/** Naam, soort, praktijkvoorbeeld, persoon, afwijking en toelichting. */
function Kenmerken({ scenario, wg, scenarios, kan, bewaar }: {
  scenario: Scenario; wg?: Pick<Werkgebied, "id" | "praktijkvoorbeeld" | "praktijkvoorbeelden"> | null;
  scenarios?: Scenario[] | null; kan: boolean; bewaar: Bewaar;
}) {
  const i = scenario.inhoud;
  const voorbeelden = wg?.praktijkvoorbeelden ?? [];
  const voorbeeld = voorbeelden.find((v) => v.id === i.praktijkvoorbeeld_id);
  const anderen = (scenarios ?? []).filter((s) => s.id !== scenario.id);
  const b = useBewerken({
    begin: { naam: i.naam, happy: i.happy, praktijkvoorbeeld_id: i.praktijkvoorbeeld_id, variant_van: i.variant_van,
      afwijking: i.afwijking, rol: i.rechtssubject.rol, persoon: i.rechtssubject.naam, toelichting: i.toelichting },
    opslaan: (c) => bewaar({ ...i, naam: c.naam.trim(), happy: c.happy, praktijkvoorbeeld_id: c.praktijkvoorbeeld_id,
      variant_van: c.happy ? "" : c.variant_van, afwijking: c.happy ? "" : c.afwijking,
      rechtssubject: { rol: c.rol.trim(), naam: c.persoon.trim() }, toelichting: c.toelichting }, "Opgeslagen."),
    kan: (c) => !!c.naam.trim(),
  });
  const c = b.concept;
  return (
    <Kaart titel="Scenario" data-scenario-kenmerken
      acties={kan && !b.open && <BewerkKnop wat="Scenario" onClick={b.start} />}>
      {b.open ? (
        <div className="space-y-3" onKeyDown={b.toetsen(false)}>
          <Field label="Naam" required>
            <Input value={c.naam} maxLength={200} autoFocus onChange={(e) => b.zet({ ...c, naam: e.target.value })} />
          </Field>
          <label className="flex items-center gap-2 text-sm text-ink">
            <input type="checkbox" checked={c.happy} onChange={(e) => b.zet({ ...c, happy: e.target.checked })} data-scenario-happy />
            Happy scenario: de meest gangbare situatie, zonder bijzonderheden
          </label>
          {!c.happy && anderen.length > 0 && (
            <Field label="Variant van">
              <Select value={c.variant_van} onChange={(e) => b.zet({ ...c, variant_van: e.target.value })}>
                <option value="">Geen</option>
                {anderen.map((s) => <option key={s.id} value={s.id}>{s.sid} {s.naam}</option>)}
              </Select>
            </Field>
          )}
          {!c.happy && (
            <Field label="Wat er anders is">
              <AutoTextarea value={c.afwijking} rows={2} maxLength={4000} onChange={(e) => b.zet({ ...c, afwijking: e.target.value })} />
            </Field>
          )}
          {voorbeelden.length > 0 && (
            <Field label="Praktijkvoorbeeld">
              <Select value={c.praktijkvoorbeeld_id} onChange={(e) => b.zet({ ...c, praktijkvoorbeeld_id: e.target.value })}>
                <option value="">Nog niet gekozen</option>
                {voorbeelden.map((v, n) => <option key={v.id} value={v.id}>{n + 1}. {v.tekst.slice(0, 120)}</option>)}
              </Select>
            </Field>
          )}
          <Field label="Rol" hint="vanuit wie het scenario geschreven is, zoals de aanvrager">
            <Input value={c.rol} maxLength={200} onChange={(e) => b.zet({ ...c, rol: e.target.value })} />
          </Field>
          <Field label="Naam van de persoon" hint="verzonnen, herkenbaar als voorbeeld">
            <Input value={c.persoon} maxLength={200} onChange={(e) => b.zet({ ...c, persoon: e.target.value })} />
          </Field>
          <Field label="Toelichting">
            <AutoTextarea value={c.toelichting} rows={2} maxLength={4000} onChange={(e) => b.zet({ ...c, toelichting: e.target.value })} />
          </Field>
          <BewerkVoet conflict={b.conflict} onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig} gewijzigd={b.magOpslaan} fout={b.fout} />
        </div>
      ) : (
        <Regels className="text-sm">
          <Veld naam="Soort">
            {scenario.happy || !scenario.variant_van_sid ? scenarioSoort(scenario) : (
              <>Variant van <Link className="focus-ring rounded text-lint hover:underline"
                href={scenarioPad(scenario.werkgebied_id, i.variant_van)}>{scenario.variant_van_sid}</Link></>
            )}
          </Veld>
          {!scenario.happy && i.afwijking.trim() && <Veld naam="Wat er anders is"><span className="whitespace-pre-line">{i.afwijking}</span></Veld>}
          <Veld naam="Praktijkvoorbeeld" data-scenario-praktijkvoorbeeld>
            {voorbeeld ? <span className="whitespace-pre-line">{voorbeeld.tekst}</span>
              : i.praktijkvoorbeeld_id ? <LeegWaarde>Het praktijkvoorbeeld bestaat niet meer.</LeegWaarde>
              : <LeegWaarde>Nog niet gekozen.</LeegWaarde>}
          </Veld>
          <Veld naam="Persoon">
            {[i.rechtssubject.rol, i.rechtssubject.naam].filter(Boolean).join(", ") || <LeegWaarde>Nog niet benoemd.</LeegWaarde>}
          </Veld>
          {i.toelichting.trim() && <Veld naam="Toelichting"><span className="whitespace-pre-line">{i.toelichting}</span></Veld>}
        </Regels>
      )}
    </Kaart>
  );
}

/** De stappen op volgorde in de tijd, elk als blok met wat er juridisch verandert. */
function Tijdlijn({ scenario, kan, bewaar }: { scenario: Scenario; kan: boolean; bewaar: Bewaar }) {
  const [nieuw, setNieuw] = useState(false);
  const stappen = scenario.inhoud.stappen;
  const zet = (s: Stap[], gelukt?: string) => bewaar({ ...scenario.inhoud, stappen: s }, gelukt);
  return (
    <Kaart titel="Tijdlijn" telling={stappen.length} data-scenario-tijdlijn
      toelichting="De gebeurtenissen op volgorde, met per stap de toestand ervoor, het rechtsfeit, wat er ontstaat, wijzigt of eindigt, en de toestand erna.">
      {stappen.length === 0 && !nieuw && (
        <Leeg kader>Nog geen stappen. Voeg ze hier toe, of vraag Lex in het gesprek om het scenario uit te werken.</Leeg>
      )}
      {stappen.length > 0 && (
        <ol className="relative space-y-4 border-l-2 border-line pl-5" data-scenario-stappen>
          {stappen.map((st, i) => (
            <StapBlok key={st.id ?? i} stap={st} werkgebiedId={scenario.werkgebied_id} kan={kan}
              eerder={i > 0 ? () => zet(verschuif(stappen, i, -1)) : undefined}
              later={i < stappen.length - 1 ? () => zet(verschuif(stappen, i, 1)) : undefined}
              verwijder={() => zet(stappen.filter((_, j) => j !== i), "De stap is verwijderd.")}
              bewaar={(s) => zet(stappen.map((x, j) => (j === i ? s : x)), "Opgeslagen.")} />
          ))}
        </ol>
      )}
      {kan && (nieuw ? (
        <div className="mt-4 rounded-kaart border border-line p-3" data-scenario-nieuwe-stap>
          <StapFormulier stap={nieuweStap()} werkgebiedId={scenario.werkgebied_id} nieuw
            onSluit={() => setNieuw(false)}
            bewaar={async (s) => { const ok = await zet([...stappen, s], "De stap is toegevoegd."); if (ok) setNieuw(false); return ok; }} />
        </div>
      ) : (
        <ButtonRow className="mt-4">
          <Button size="sm" variant="secondary" onClick={() => setNieuw(true)} data-scenario-stap-erbij>
            <Plus className="text-sm" />Stap toevoegen
          </Button>
        </ButtonRow>
      ))}
    </Kaart>
  );
}

function VerwijzingLink({ werkgebiedId, v }: { werkgebiedId: string; v: Verwijzing | { soort: "begrip" | "markering"; id: string; label?: string; bestaat?: boolean } }) {
  const tekst = v.label || v.id;
  if (v.bestaat === false) return <span className="text-muted">{tekst} (bestaat niet meer)</span>;
  if (v.soort === "begrip") {
    return <span data-scenario-verwijzing="begrip"><BegripVerwijzing werkgebiedId={werkgebiedId} begrip={{ id: v.id, naam: tekst }} /></span>;
  }
  return <Link href={elementPad(v.id)} className="focus-ring rounded text-lint hover:underline" data-scenario-verwijzing={v.soort}>
    {v.soort === "markering" ? `“${tekst}”` : tekst}</Link>;
}

/** Een rechtsbetrekking: naar het begrip of de markering als die er is, anders de vrije tekst met *nog niet geanalyseerd*. */
function Betrekking({ b, werkgebiedId }: { b: Rechtsbetrekking; werkgebiedId: string }) {
  return (
    <span data-rechtsbetrekking={isGeanalyseerd(b) ? "geanalyseerd" : "open"}>
      {b.verwijzing ? <VerwijzingLink werkgebiedId={werkgebiedId} v={b.verwijzing} /> : betrekkingTekst(b)}
      {!isGeanalyseerd(b) && <StatusLabel klein toon="geel" className="ml-2">nog niet geanalyseerd</StatusLabel>}
      {rustOpVoorstel(b) && <StatusLabel klein toon="geel" className="ml-2">markering nog een voorstel</StatusLabel>}
    </span>
  );
}

function Betrekkingen({ lijst, werkgebiedId }: { lijst: Rechtsbetrekking[]; werkgebiedId: string }) {
  if (!lijst.length) return <LeegWaarde>Niets vastgelegd.</LeegWaarde>;
  return <ul className="space-y-1">{lijst.map((b, i) => <li key={i}><Betrekking b={b} werkgebiedId={werkgebiedId} /></li>)}</ul>;
}

function StapBlok({ stap, werkgebiedId, kan, eerder, later, verwijder, bewaar }: {
  stap: Stap; werkgebiedId: string; kan: boolean;
  eerder?: () => void; later?: () => void; verwijder: () => Promise<boolean>; bewaar: (s: Stap) => Promise<boolean>;
}) {
  const [bewerken, setBewerken] = useState(false);
  const titel = `${stap.nr ? `${stap.nr} ` : ""}${stap.gebeurtenis}`;
  return (
    <li className="relative scroll-mt-20" id={stap.id ? `stap-${stap.id}` : undefined} data-scenario-stap={stap.nr ?? ""}>
      <span aria-hidden className="absolute -left-[1.6rem] top-1.5 h-3 w-3 rounded-full border-2 border-lint bg-paper" />
      {bewerken ? (
        <StapFormulier stap={stap} werkgebiedId={werkgebiedId} onSluit={() => setBewerken(false)}
          bewaar={async (s) => { const ok = await bewaar(s); if (ok) setBewerken(false); return ok; }} />
      ) : <>
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h4 className="text-sm font-semibold text-ink">{titel}</h4>
            <p className="text-xs text-muted">{STAP_SOORT_LABEL[stap.soort]}{stap.moment ? ` · ${stap.moment}` : ""}</p>
          </div>
          {kan && (
            <div className="flex shrink-0 items-center gap-1">
              <BewerkKnop wat={`Stap ${stap.nr ?? ""}`.trim()} onClick={() => setBewerken(true)} />
              <MeerMenu label={`Meer bij stap ${stap.nr ?? ""}`.trim()}>
                {(sluit) => <>
                  {eerder && <MenuKnop onClick={() => { sluit(); eerder(); }}>Eerder in de tijd</MenuKnop>}
                  {later && <MenuKnop onClick={() => { sluit(); later(); }}>Later in de tijd</MenuKnop>}
                  <MenuVerwijder ariaLabel="Stap verwijderen" onBevestig={async () => { await verwijder(); sluit(); }} />
                </>}
              </MeerMenu>
            </div>
          )}
        </div>
        {stap.buiten_werkgebied && (
          <Melding type="uitleg" compact className="mt-2" data-scenario-buiten>
            {stap.buiten_werkgebied.reden?.trim() ? `Buiten het werkgebied: ${stap.buiten_werkgebied.reden}` : "Valt buiten het werkgebied."}
          </Melding>
        )}
        <Regels className="mt-2 text-sm">
          <StapJuridisch stap={stap} werkgebiedId={werkgebiedId} binnen />
          {stap.bronnen.length > 0 && (
            <Veld naam="Bronnen">
              <ul className="space-y-1">{stap.bronnen.map((b, i) => (
                <li key={i}>{b.soort === "markering"
                  ? <VerwijzingLink werkgebiedId={werkgebiedId} v={{ soort: "markering", id: b.id, label: b.label, bestaat: b.bestaat }} />
                  : <span className={b.bestaat === false ? "text-muted" : ""}>{b.label || b.id}{b.bestaat === false ? " (niet meer in de bronselectie)" : ""}</span>}
                </li>
              ))}</ul>
            </Veld>
          )}
          {stap.toelichting.trim() && <Veld naam="Toelichting"><span className="whitespace-pre-line">{stap.toelichting}</span></Veld>}
          <StapDeelvragen stap={stap} />
        </Regels>
      </>}
    </li>
  );
}

/** De juridische kern van een stap: de toestand ervoor, het rechtsfeit, de rechtsgevolgen en de toestand erna. Dezelfde
 *  weergave op de tijdlijn en in de modus *naspelen*. `binnen`: als regels in een bestaand `Regels`-blok. */
function StapJuridisch({ stap, werkgebiedId, binnen = false }: { stap: Stap; werkgebiedId: string; binnen?: boolean }) {
  const regels = <>
    <Veld naam="Toestand ervoor"><Betrekkingen lijst={stap.toestand_voor} werkgebiedId={werkgebiedId} /></Veld>
    <Veld naam="Rechtsfeit">
      {stap.rechtsfeit && (stap.rechtsfeit.begrip_id || stap.rechtsfeit.markering_id) ? (
        <span className="flex flex-wrap gap-x-3">
          {stap.rechtsfeit.begrip_id && <VerwijzingLink werkgebiedId={werkgebiedId} v={{ soort: "begrip",
            id: stap.rechtsfeit.begrip_id, label: stap.rechtsfeit.begrip_label, bestaat: stap.rechtsfeit.begrip_bestaat }} />}
          {stap.rechtsfeit.markering_id && <VerwijzingLink werkgebiedId={werkgebiedId} v={{ soort: "markering",
            id: stap.rechtsfeit.markering_id, label: stap.rechtsfeit.markering_label, bestaat: stap.rechtsfeit.markering_bestaat }} />}
        </span>
      ) : <StatusLabel klein toon="geel">nog niet geanalyseerd</StatusLabel>}
    </Veld>
    <Veld naam="Rechtsgevolgen">
      {stap.rechtsgevolgen.length ? (
        <ul className="space-y-1" data-rechtsgevolgen>
          {stap.rechtsgevolgen.map((g, i) => (
            <li key={i}>
              <Betrekking b={g.rechtsbetrekking} werkgebiedId={werkgebiedId} /> <span className="text-muted">{EFFECT_LABEL[g.effect]}</span>
              {g.grondslag && (
                <span className="block text-xs text-muted" data-grondslag>
                  grondslag: relatie {g.grondslag.label || EFFECT_RELATIE[g.effect]}{g.grondslag.bestaat === false ? " (bestaat niet meer)" : ""}
                </span>
              )}
            </li>
          ))}
        </ul>
      ) : <LeegWaarde>Geen.</LeegWaarde>}
    </Veld>
    <Veld naam="Toestand erna"><Betrekkingen lijst={stap.toestand_na} werkgebiedId={werkgebiedId} /></Veld>
  </>;
  return binnen ? regels : <Regels className="mt-2 text-sm">{regels}</Regels>;
}

/** Een rechtsbetrekking in het formulier: de tekst bewerk je, de verwijzing en de bronnen gaan mee. */
type BetrekkingRegel = VolgordeRegel & { verwijzing: Verwijzing | null; bronnen: Rechtsbetrekking["bronnen"] };
type GevolgRegel = BetrekkingRegel & { effect: Effect; grondslag: Rechtsgevolg["grondslag"] };

const alsRegel = (b: Rechtsbetrekking): BetrekkingRegel =>
  ({ sleutel: nieuweSleutel(), tekst: b.tekst, verwijzing: b.verwijzing, bronnen: b.bronnen });
const alsBetrekking = (r: BetrekkingRegel): Rechtsbetrekking =>
  ({ tekst: r.tekst.trim(), verwijzing: r.verwijzing, bronnen: r.bronnen });
const telt = (r: BetrekkingRegel) => !!(r.tekst.trim() || r.verwijzing);

const SOORTEN: StapSoort[] = ["gebeurtenis", "handeling", "tijdsverloop"];
const EFFECTEN: Effect[] = ["ontstaat", "wijzigt", "eindigt"];

/** Eén stap bewerken of toevoegen: de gebeurtenis, het moment, de soort, het rechtsfeit (een begrip), de toestanden en
 *  de rechtsgevolgen, of dat hij buiten het werkgebied valt. Een rechtsbetrekking kun je aan een begrip koppelen; de
 *  koppeling met een markering of relatie legt de analyse (of Lex in het gesprek). */
function StapFormulier({ stap, werkgebiedId, nieuw = false, onSluit, bewaar }: {
  stap: Stap; werkgebiedId: string; nieuw?: boolean; onSluit: () => void; bewaar: (s: Stap) => Promise<boolean>;
}) {
  const begrippen = useBegripKeuzes(werkgebiedId);
  // Eén keer per stap: de regels krijgen een eigen sleutel, en een nieuw begin per render zou altijd "gewijzigd" zijn.
  const begin = useMemo(() => ({
      gebeurtenis: stap.gebeurtenis, moment: stap.moment, soort: stap.soort, toelichting: stap.toelichting,
      buiten: !!stap.buiten_werkgebied, reden: stap.buiten_werkgebied?.reden ?? "",
      begrip_id: stap.rechtsfeit?.begrip_id ?? "",
      voor: stap.toestand_voor.map(alsRegel), na: stap.toestand_na.map(alsRegel),
      gevolgen: stap.rechtsgevolgen.map((g): GevolgRegel => ({ ...alsRegel(g.rechtsbetrekking), effect: g.effect, grondslag: g.grondslag })),
  }), [stap]);
  const b = useBewerken({
    begin,
    opslaan: (c) => bewaar({
      ...stap, gebeurtenis: c.gebeurtenis.trim(), moment: c.moment.trim(), soort: c.soort, toelichting: c.toelichting,
      buiten_werkgebied: c.buiten ? { reden: c.reden.trim() } : null,
      rechtsfeit: c.begrip_id || stap.rechtsfeit?.markering_id
        ? { markering_id: stap.rechtsfeit?.markering_id ?? "", begrip_id: c.begrip_id } : null,
      toestand_voor: c.voor.filter(telt).map(alsBetrekking), toestand_na: c.na.filter(telt).map(alsBetrekking),
      rechtsgevolgen: c.gevolgen.filter(telt).map((g) => ({ effect: g.effect, rechtsbetrekking: alsBetrekking(g), grondslag: g.grondslag })),
    }),
    // Annuleren (de knop, Escape of opslaan zonder wijziging) sluit het formulier: open zonder bewerkstand bleef
    // *Opslaan* uit.
    onAnnuleer: onSluit,
    kan: (c) => !!c.gebeurtenis.trim(),
    nieuw,
  });
  // Het formulier staat open zodra het er is: *Bewerken* of *Stap toevoegen* opende het al.
  const gestart = useRef(false);
  useEffect(() => {
    if (gestart.current) return;
    gestart.current = true;
    b.start();
  });
  const c = b.concept;
  const koppel = <T extends BetrekkingRegel>(r: T, zet: (r: T) => void) => (
    <span className="flex flex-wrap items-center gap-2 text-xs text-muted">
      {r.verwijzing ? <>
        <span>Gekoppeld aan {r.verwijzing.soort === "begrip" ? "het begrip" : "de markering"}{" "}
          <span className="text-ink">{betrekkingTekst({ tekst: "", verwijzing: r.verwijzing, bronnen: [] })}</span></span>
        <Button type="button" size="sm" variant="secondary" onClick={() => zet({ ...r, verwijzing: null })}>Losmaken</Button>
      </> : begrippen && begrippen.length > 0 && (
        <Select aria-label="Koppel aan een begrip" value="" className="h-8 text-xs"
          onChange={(e) => {
            const g = begrippen.find((x) => x.id === e.target.value);
            if (g) zet({ ...r, tekst: r.tekst || g.naam, verwijzing: { soort: "begrip", id: g.id, label: g.naam } });
          }}>
          <option value="">Koppel aan een begrip…</option>
          {begrippen.map((g) => <option key={g.id} value={g.id}>{g.naam}</option>)}
        </Select>
      )}
    </span>
  );
  const nieuweBetrekking = (): BetrekkingRegel => ({ sleutel: nieuweSleutel(), tekst: "", verwijzing: null, bronnen: [] });
  return (
    <div className="space-y-3" onKeyDown={b.toetsen(false)} data-stap-formulier>
      <Field label="Gebeurtenis" required>
        <Input value={c.gebeurtenis} maxLength={1000} autoFocus onChange={(e) => b.zet({ ...c, gebeurtenis: e.target.value })} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Moment" hint="wanneer, zoals een datum of termijn">
          <Input value={c.moment} maxLength={1000} onChange={(e) => b.zet({ ...c, moment: e.target.value })} />
        </Field>
        <Field label="Soort">
          <Select value={c.soort} onChange={(e) => b.zet({ ...c, soort: e.target.value as StapSoort })}>
            {SOORTEN.map((s) => <option key={s} value={s}>{STAP_SOORT_LABEL[s]}</option>)}
          </Select>
        </Field>
      </div>
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-ink">Toestand ervoor</legend>
        <VolgordeInvoer regels={c.voor} onWijzig={(voor) => b.zet({ ...c, voor })} wat="rechtsbetrekking"
          label={(i) => `Toestand ervoor ${i + 1}`} nieuw={nieuweBetrekking}
          voor={(r, i) => koppel(r, (x) => b.zet({ ...c, voor: c.voor.map((y, j) => (j === i ? x : y)) }))} />
      </fieldset>
      <Field label="Rechtsfeit" hint="het begrip dat deze gebeurtenis juridisch benoemt">
        <Select value={c.begrip_id} onChange={(e) => b.zet({ ...c, begrip_id: e.target.value })} disabled={!begrippen}>
          <option value="">{begrippen ? "Nog niet geanalyseerd" : "Begrippen laden…"}</option>
          {(begrippen ?? []).map((g) => <option key={g.id} value={g.id}>{g.naam}</option>)}
          {c.begrip_id && begrippen && !begrippen.some((g) => g.id === c.begrip_id) && (
            <option value={c.begrip_id}>{stap.rechtsfeit?.begrip_label || c.begrip_id}</option>
          )}
        </Select>
      </Field>
      {stap.rechtsfeit?.markering_id && (
        <p className="-mt-2 text-xs text-muted">De markering “{stap.rechtsfeit.markering_label || stap.rechtsfeit.markering_id}” blijft het rechtsfeit dragen.</p>
      )}
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-ink">Rechtsgevolgen</legend>
        <VolgordeInvoer regels={c.gevolgen} onWijzig={(gevolgen) => b.zet({ ...c, gevolgen })} wat="rechtsgevolg"
          label={(i) => `Rechtsgevolg ${i + 1}`}
          nieuw={(): GevolgRegel => ({ ...nieuweBetrekking(), effect: "ontstaat", grondslag: null })}
          voor={(r, i) => {
            const zet = (x: GevolgRegel) => b.zet({ ...c, gevolgen: c.gevolgen.map((y, j) => (j === i ? x : y)) });
            return (
              <span className="flex flex-wrap items-center gap-2">
                <Select aria-label={`Effect van rechtsgevolg ${i + 1}`} value={r.effect} className="h-8 text-xs"
                  onChange={(e) => zet({ ...r, effect: e.target.value as Effect })}>
                  {EFFECTEN.map((x) => <option key={x} value={x}>{EFFECT_LABEL[x]}</option>)}
                </Select>
                {koppel(r, zet)}
              </span>
            );
          }} />
      </fieldset>
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-ink">Toestand erna</legend>
        <VolgordeInvoer regels={c.na} onWijzig={(na) => b.zet({ ...c, na })} wat="rechtsbetrekking"
          label={(i) => `Toestand erna ${i + 1}`} nieuw={nieuweBetrekking}
          voor={(r, i) => koppel(r, (x) => b.zet({ ...c, na: c.na.map((y, j) => (j === i ? x : y)) }))} />
      </fieldset>
      <label className="flex items-center gap-2 text-sm text-ink">
        <input type="checkbox" checked={c.buiten} onChange={(e) => b.zet({ ...c, buiten: e.target.checked })} data-stap-buiten />
        Valt buiten het werkgebied
      </label>
      {c.buiten && (
        <Field label="Waarom buiten het werkgebied (optioneel)">
          <AutoTextarea value={c.reden} rows={2} maxLength={4000} onChange={(e) => b.zet({ ...c, reden: e.target.value })} />
        </Field>
      )}
      <Field label="Toelichting">
        <AutoTextarea value={c.toelichting} rows={2} maxLength={4000} onChange={(e) => b.zet({ ...c, toelichting: e.target.value })} />
      </Field>
      <BewerkVoet conflict={b.conflict} onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig}
        gewijzigd={b.magOpslaan}
        opslaanTekst={nieuw ? "Toevoegen" : "Opslaan"} fout={b.fout} />
    </div>
  );
}

/** De begrippen van het werkgebied om een stap aan te koppelen; faalt stil (dan alleen vrije tekst). */
function useBegripKeuzes(werkgebiedId: string): { id: string; naam: string }[] | null {
  const [lijst, setLijst] = useState<{ id: string; naam: string }[] | null>(null);
  useEffect(() => {
    let levend = true;
    lijstBegrippen(werkgebiedId)
      .then((l) => levend && setLijst(l.begrippen.filter((g) => g.status !== "vervangen").map((g) => ({ id: g.id, naam: g.inhoud.naam }))))
      .catch(() => levend && setLijst([]));
    return () => { levend = false; };
  }, [werkgebiedId]);
  return lijst;
}

/** Status, besluit, accorderen en heropenen. Een inhoudswijziging zet een geaccordeerd scenario terug op concept (api). */
function Beoordeling({ stand, scenario }: { stand: ScenarioStand; scenario: Scenario }) {
  const [reden, setReden] = useState("");
  const kan = !stand.alleenLezen;
  const open = scenario.inhoud.stappen.filter((s) => !s.buiten_werkgebied && !(s.rechtsfeit && (s.rechtsfeit.begrip_id || s.rechtsfeit.markering_id))).length;
  return (
    <Kaart titel="Beoordeling" data-scenario-beoordeling>
      <Regels className="text-sm">
        <Veld naam="Status"><StandLabel stand={scenario.stand} /></Veld>
        <Veld naam="Herkomst">{scenario.herkomst === "lex" ? "Opgesteld met Lex" : "Door de jurist"}</Veld>
        <Veld naam="Gewijzigd">{datumTijd(scenario.gewijzigd)}</Veld>
        {scenario.besluit && (
          <Veld naam={scenario.status === "geaccordeerd" ? "Geaccordeerd" : "Laatste besluit"}>
            {scenario.besluit.door}, {datumTijd(scenario.besluit.op)}{scenario.besluit.reden ? ` – ${scenario.besluit.reden}` : ""}
          </Veld>
        )}
      </Regels>
      {scenario.status === "concept" && open > 0 && (
        <Melding type="uitleg" compact className="mt-3">
          {aantal(open, "stap heeft", "stappen hebben")} nog geen rechtsfeit. Accorderen kan wel: het scenario is dan
          het pad, de analyse volgt.
        </Melding>
      )}
      {kan && scenario.status === "concept" && (
        <div className="mt-4 space-y-2">
          <label className="block text-sm text-muted" htmlFor={`reden-${scenario.id}`}>Waarom accordeer je het scenario? (optioneel)</label>
          <AutoTextarea id={`reden-${scenario.id}`} value={reden} onChange={(e) => setReden(e.target.value)} rows={2} className="w-full" />
          <ButtonRow>
            <Button size="sm" disabled={stand.bezig || scenario.inhoud.stappen.length === 0} data-scenario-accorderen
              onClick={() => void stand.muteer((r) => accordeerScenario(scenario.werkgebied_id, scenario.id, r, reden.trim()),
                "Het scenario is geaccordeerd.").then((ok) => ok && setReden(""))}>
              Accorderen
            </Button>
          </ButtonRow>
        </div>
      )}
      {kan && scenario.status === "geaccordeerd" && (
        <ButtonRow className="mt-4">
          <Button size="sm" variant="secondary" disabled={stand.bezig} data-scenario-heropenen
            onClick={() => void stand.muteer((r) => heropenScenario(scenario.werkgebied_id, scenario.id, r), "Het scenario staat weer open.")}>
            Heropenen
          </Button>
        </ButtonRow>
      )}
    </Kaart>
  );
}

const ACTIE_ZIN: Record<string, string> = {
  "scenario-aangemaakt": "Aangemaakt", "scenario-gewijzigd": "Gewijzigd", "scenario-geaccordeerd": "Geaccordeerd",
  "scenario-heropend": "Heropend", "scenario-volgorde": "Volgorde gewijzigd",
};

/** De revisies, pas geladen bij openklappen en opnieuw bij een nieuwe revisie zolang ze openstaan. Een uitkomst hoort
 *  bij één revisie en één poging: na een fout laadt een nieuwe poging echt opnieuw, en een oude uitkomst blijft niet
 *  staan als de revisie verandert. */
function Historie({ scenario }: { scenario: Scenario }) {
  const [open, setOpen] = useState(false);
  const [poging, setPoging] = useState(0);
  const [uitkomst, setUitkomst] = useState<{ sleutel: string; revisies?: ScenarioRevisie[]; fout?: string } | null>(null);
  const { werkgebied_id: werkgebiedId, id } = scenario;
  const sleutel = `${id}:${scenario.revisie}:${poging}`;
  useEffect(() => {
    if (!open) return;
    let levend = true;
    haalScenarioRevisies(werkgebiedId, id)
      .then((revisies) => { if (levend) setUitkomst({ sleutel, revisies }); })
      .catch((e) => { if (levend) setUitkomst({ sleutel, fout: foutTekst(e, "De historie kon niet worden geladen.") }); });
    return () => { levend = false; };
  }, [open, sleutel, werkgebiedId, id]);
  const nu = uitkomst?.sleutel === sleutel ? uitkomst : null;
  return (
    <Uitklap vorm="kader" samenvatting="Historie" onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)} data-scenario-historie>
      <div className="mt-2">
        {open && (nu?.revisies ? (
          <Lijst label="Revisies">
            {nu.revisies.map((r) => (
              <LijstRij key={r.revisie} voor={r.revisie} titel={ACTIE_ZIN[r.actie] ?? r.actie} meta={`${r.actor} · ${datumTijd(r.tijdstip)}`} />
            ))}
          </Lijst>
        ) : <LaadStand wat="De historie" skelet="rijen" compact fout={nu?.fout} onOpnieuw={() => setPoging((n) => n + 1)} />)}
      </div>
    </Uitklap>
  );
}

