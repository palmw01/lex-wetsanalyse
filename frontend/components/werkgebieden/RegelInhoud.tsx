"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { BevestigKnop } from "@/components/ui/BevestigKnop";
import { BewerkKnop, BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { Button, LinkButton, knopKlasse } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg, LeegWaarde } from "@/components/ui/Leeg";
import { KlasseLabel, Lijst, LijstRij, PassageCitaat, Regel as RegelVeld, Regels, StandLabel, StatusLabel } from "@/components/ui/Lijst";
import { MeerMenu, MenuKnop, MenuLink, MenuVerwijder } from "@/components/ui/MeerMenu";
import { Melding, MeldingActie } from "@/components/ui/Melding";
import { KnopHelften, RIJ_GEDIMD, SplitDetail } from "@/components/ui/Pagina";
import { ObjectBlok, type ObjectWeergaveVorm } from "@/components/werkgebieden/ObjectBlok";
import {
  GELDIGHEID_OMGEKEERD, GeldigheidLezen, GeldigheidVelden, InterpretatieBlok, ObjectHistorie, geldigheidOmgekeerd, geldigheidVan,
} from "@/components/werkgebieden/ObjectKenmerken";
import { OpenPunten } from "@/components/werkgebieden/OpenPunten";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { RegelVoorbeelden } from "@/components/werkgebieden/RegelVoorbeelden";
import { RegelZin } from "@/components/werkgebieden/RegelZin";
import { GevallenBewerken, TermenLezen, type KeuzesNa } from "@/components/werkgebieden/RegelGevallen";
import { RegelVanLex } from "@/components/werkgebieden/RegelVoorstellenPerBlok";
import {
  accordeerRegel, beoordeelRegelPassages, beoordeelVoorbeeld, haalRegelRevisies, heropenRegel, nieuweRegelVersie,
  ontkoppelRegelPassage, wijsRegelAf,
} from "@/lib/api";
import { datumTijd } from "@/lib/datum";
import {
  HERKOMST_LABEL, PASSAGE_BEOORDELING_LABEL, REGEL_SOORT_LABEL, REGEL_SOORT_UITLEG, VERBAND_LABEL,
  begripBereiken, begripNaam, begrippenVia, gevalLabels, keuzesNa, soortVoorUitvoer, gevalOmTeBewaren, isGeaccordeerd, isGroep, isOpen, leegGeval, regelBegrip, revisieZin,
  type BegripKort, type Geval, type Regel, type RegelInhoud as Inhoud, type RegelPassage, type RegelSoort,
  type TermKeuze,
} from "@/lib/regels";
import { KLASSEN_MET_WAARDEBEREIK, waardebereikZin } from "@/lib/begrippen";
import { voorbeeldenNaGevallen } from "@/lib/regelVoorbeelden";
import type { RegelKaartBlok, Waardebereik } from "@/lib/types";
import { useOnbewaardPerBlok } from "@/lib/useOnbewaardBewaker";
import { regelKeuzes, type RegelStand } from "@/lib/useRegel";
import { VERWIJDER_UITLEG, verwijderLabel } from "@/lib/verwijderen";
import { annotatieHref } from "@/lib/werkgebied";
import { artefactPad, elementPad, regelPad } from "@/lib/werkgebiedPaden";

const SOORTEN = Object.keys(REGEL_SOORT_LABEL) as RegelSoort[];
const BEOORDELING_TOON = { akkoord: "groen", afgewezen: "rood", open: "neutraal" } as const;

/** De stand van een regel in een kop: status, soort en revisie. */
export function RegelStatus({ regel }: { regel: Regel }) {
  return <>
    <StandLabel stand={regel.stand} />
    <span className="text-xs text-muted">{REGEL_SOORT_LABEL[regel.inhoud.soort]} · revisie {regel.revisie}</span>
  </>;
}

/** Eén afleidingsregel, overal dezelfde inhoud (ADR-021 §4): de regelpagina ís de begrippagina, met de regel waar de
 *  definitie staat. Links wat de regel zegt en waarop hij rust (Regel, Kenmerken, Interpretatiebronnen, Voorbeelden,
 *  Passages), rechts het oordeel en de samenhang (Beoordeling, Relaties, Open punten, Historie); op de pagina naast
 *  elkaar, naast het gesprek onder elkaar (`SplitDetail`). *Bewerken* bij een blok maakt van dat blok ter plekke een
 *  formulier; elke bewaring is een revisie, en de regeltekst komt altijd van de api. Met een opname is alles alleen te
 *  lezen. */
export function RegelInhoud({ stand, weergave, onOnbewaard }: {
  stand: RegelStand;
  weergave: ObjectWeergaveVorm;
  onOnbewaard?: (onbewaard: boolean) => void;
}) {
  const { onbewaard, melder } = useOnbewaardPerBlok();
  const meldRegel = melder("regel");
  const meldKenmerken = melder("kenmerken");
  const meldBronnen = melder("interpretatiebronnen");
  const meldVoorbeelden = melder("voorbeelden");
  // Een open punt uit de voorbeeldtabel (*Open punt maken* bij *nee*): de lijst open punten laadt dan opnieuw.
  const [puntenTeller, setPuntenTeller] = useState(0);

  useEffect(() => { onOnbewaard?.(onbewaard); }, [onbewaard, onOnbewaard]);
  useEffect(() => () => onOnbewaard?.(false), [onOnbewaard]);
  // Herladen of het venster sluiten: dat kan de pagina niet zelf tegenhouden, de browser wel.
  useEffect(() => {
    if (!onbewaard) return;
    const waarschuw = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", waarschuw);
    return () => window.removeEventListener("beforeunload", waarschuw);
  }, [onbewaard]);

  const { regel } = stand;
  if (!regel) return <LaadStand wat="De afleidingsregel" fout={stand.fout} onOpnieuw={stand.laad} />;
  const bewerkbaar = magBewerken(stand, regel);
  const blok = { stand, regel, weergave, bewerkbaar };
  // De voorstellen van Lex per blok (bijlage B): overnemen staat uit zolang er iets onbewaard openstaat.
  const keuzes = regelKeuzes(regel, stand.begrippen);
  const vanLex = (b: RegelKaartBlok) => <RegelVanLex stand={stand} regel={regel} blok={b} onbewaard={onbewaard} keuzes={keuzes} />;

  const melding = stand.melding && <Melding type={stand.melding.type} compact data-regel-melding>{stand.melding.tekst}</Melding>;
  const hoofd = <>
    <RegelBlok {...blok} onOnbewaard={meldRegel} vanLex={vanLex} />
    <KenmerkenBlok {...blok} onOnbewaard={meldKenmerken} />
    <InterpretatieBlok bronnen={regel.inhoud.interpretatiebronnen ?? []} weergave={weergave} bewerkbaar={bewerkbaar}
      onOnbewaard={meldBronnen} opslaan={(interpretatiebronnen) => stand.wijzig({ interpretatiebronnen })}
      vanLex={vanLex("interpretatie")} />
    <RegelVoorbeelden regel={regel} weergave={weergave} alleenLezen={!bewerkbaar}
      onOpslaan={(voorbeelden) => stand.wijzig({ voorbeelden })}
      onOordeel={(nr, oordeel, toelichting) =>
        stand.muteer((r) => beoordeelVoorbeeld(regel.werkgebied_id, regel.id, nr, r, oordeel, toelichting))}
      onOpenPunt={() => setPuntenTeller((n) => n + 1)} vanLex={vanLex("voorbeelden")} onOnbewaard={meldVoorbeelden} />
    <PassagesBlok {...blok} />
  </>;
  if (stand.alleenLezen) {
    return (
      <div data-regel-inhoud={regel.id} data-regel-status={regel.status} data-alleen-lezen className="space-y-5 text-sm text-ink">
        {hoofd}
        <RelatiesBlok regel={regel} weergave={weergave} />
      </div>
    );
  }
  const zij = <>
    <BeoordelingBlok stand={stand} regel={regel} weergave={weergave} onbewaard={onbewaard} />
    <RelatiesBlok regel={regel} weergave={weergave} />
    {regel.status !== "vervangen" && (
      <OpenPunten key={puntenTeller} werkgebiedId={regel.werkgebied_id} regelId={regel.id} revisie={regel.revisie} alleenLezen={false}
        onBesluit={stand.laad} gevallen={gevalLabels(regel)} regels={stand.keten?.regels ?? []} opvolger={regel.vervangen_door} />
    )}
    <ObjectHistorie revisie={regel.revisie} label="Historie van de regel"
      laad={async () => (await haalRegelRevisies(regel.werkgebied_id, regel.id))
        .map((r) => ({ revisie: r.revisie, tijdstip: r.tijdstip, actor: r.actor, zin: revisieZin(r) }))} />
  </>;
  return (
    <div data-regel-inhoud={regel.id} data-regel-status={regel.status} data-weergave={weergave}
      className={weergave === "pagina" ? "space-y-4" : "space-y-5 text-sm text-ink"}>
      {melding}
      <SplitDetail hoofd={hoofd} zij={zij} />
    </div>
  );
}

/** Iedere ingelogde gebruiker mag een regel wijzigen, zoals een begrip (ADR-021 §6); een vervangen regel niet meer. */
const magBewerken = (stand: RegelStand, regel: Regel) => !stand.alleenLezen && regel.status !== "vervangen";

interface BlokProps {
  stand: RegelStand;
  regel: Regel;
  weergave: ObjectWeergaveVorm;
  bewerkbaar: boolean;
}

/** De keuzes van de terminvoer (de begrippen van het werkgebied, en die de regel zelf noemt als de lijst er nog niet is:
 *  daaruit komen ook de namen van de termen), en per plek de keuzes die bij het waardebereik passen (`keuzesNa`). De
 *  uitkomst volgt het bereik van de uitvoer; de uitvoer en het regelbegrip zelf staan nergens in het menu. */
function useTermen(stand: RegelStand, regel: Regel, uitvoerId = regel.inhoud.uitvoer_begrip_id) {
  const keuzes = regelKeuzes(regel, stand.begrippen);
  const bereiken = begripBereiken(regel, stand.begrippen);
  const uitvoer = bereiken.get(uitvoerId)?.waardebereik ?? null;
  // De uitvoer en het regelbegrip zijn geen invoer van hun eigen regel (de api weigert ze; review F6).
  const uitsluiten = [uitvoerId, regel.inhoud.regelbegrip_id].filter(Boolean);
  const filter: KeuzesNa = (ervoor, rol) =>
    keuzesNa(ervoor, keuzes, bereiken, rol === "uitkomst" ? { rol, uitvoer, uitsluiten } : { rol, uitsluiten });
  return { keuzes, keuzesNa: filter };
}

// --- Regel --------------------------------------------------------------------------------------------------------------

/** De regel waar bij een begrip de definitie staat: de naam van het regelbegrip, de regel per geval, de uitleg in gewone
 *  taal en de toelichting (grenzen, keuzes). Boven de gevallen staat steeds de regeltekst zoals de api hem bewaarde.
 *  Onder de gevallen, de uitleg en de toelichting staat wat Lex voorstelt (`vanLex`). */
function RegelBlok({ stand, regel, weergave, bewerkbaar, onOnbewaard, vanLex }: BlokProps & {
  onOnbewaard: (o: boolean) => void; vanLex: (b: RegelKaartBlok) => React.ReactNode;
}) {
  const i = regel.inhoud;
  const begin = { naam: regel.naam, gevallen: i.gevallen, uitleg: i.uitleg ?? "", toelichting: i.toelichting ?? "" };
  const b = useBewerken({
    begin, onOnbewaard,
    opslaan: (c) => {
      const gevallen = c.gevallen.map(gevalOmTeBewaren);
      // Een voorbeeld noemt zijn geval bij het label: een hernoemd label gaat mee, een verdwenen label wordt leeg (F1).
      const voorbeelden = voorbeeldenNaGevallen(i.voorbeelden, i.gevallen, gevallen);
      return stand.wijzig({ gevallen, uitleg: c.uitleg, toelichting: c.toelichting, ...(voorbeelden ? { voorbeelden } : {}) },
        c.naam.trim() !== regel.naam ? c.naam.trim() : undefined);
    },
    kan: (c) => !!c.naam.trim() && c.gevallen.length > 0,
  });
  const { keuzes, keuzesNa: filter } = useTermen(stand, regel);
  const c = b.concept;
  const zet = (v: Partial<typeof begin>) => b.zet({ ...c, ...v });
  const tekst = (
    <div className="text-ink [&_ul]:mt-1" data-regeltekst>
      <RegelZin werkgebiedId={regel.werkgebied_id} regeltekst={regel.regeltekst} begrippen={regel.begrippen} regelId={regel.id} />
    </div>
  );

  return (
    <ObjectBlok weergave={weergave} titel="Regel" data-blok="regel"
      acties={bewerkbaar && !b.open && <BewerkKnop wat="Regel" onClick={b.start} />}>
      {b.open ? (
        <div className="space-y-5" role="group" aria-label="Regel bewerken" onKeyDown={b.toetsen(false)}>
          <Field label="Naam" hint="het regelbegrip: “bepalen ‹uitvoer›”" required>
            <Input value={c.naam} onChange={(e) => zet({ naam: e.target.value })} maxLength={200} required autoFocus
              onKeyDown={b.toetsen(true)} />
          </Field>
          <div className="space-y-1 rounded-md border-l-4 border-line bg-surface px-3 py-2">
            <p className="text-xs text-muted">Zoals bewaard; na opslaan maakt de api de zin opnieuw.</p>
            {tekst}
          </div>
          <GevallenBewerken gevallen={c.gevallen} keuzes={keuzes} keuzesNa={filter} onWijzig={(gevallen) => zet({ gevallen })}
            nieuwGeval={() => leegGeval()} />
          <Field label="Uitleg" hint="in gewone taal: wat de regel doet">
            <AutoTextarea value={c.uitleg} onChange={(e) => zet({ uitleg: e.target.value })} rows={2} maxLength={8000} />
          </Field>
          <Field label="Toelichting" hint="de grenzen en de keuzes van de regel">
            <AutoTextarea value={c.toelichting} onChange={(e) => zet({ toelichting: e.target.value })} rows={2} maxLength={8000} />
          </Field>
          <BewerkVoet conflict={b.conflict} onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig} gewijzigd={b.magOpslaan} fout={b.fout} />
        </div>
      ) : (
        // Elk veld is een rij met het label links, zoals op de begrippagina (Definitie, Uitleg, Toelichting); het voorstel
        // van Lex staat in de rij van zijn veld, onder de inhoud.
        <Regels data-regel-lees>
          <RegelVeld naam="Regeltekst" data-regel-veld="regeltekst">
            {tekst}
            {vanLex("gevallen")}
          </RegelVeld>
          {i.gevallen.length > 1 && (
            <RegelVeld naam="Gevallen" data-regel-veld="gevallen">
              <ol className="space-y-2" aria-label="Gevallen">
                {i.gevallen.map((g, n) => <GevalLezen key={n} geval={g} nr={n + 1} keuzes={keuzes} regel={regel} />)}
              </ol>
            </RegelVeld>
          )}
          <RegelVeld naam="Uitleg" data-regel-veld="uitleg">
            {i.uitleg ? <span className="whitespace-pre-line">{i.uitleg}</span> : <LeegWaarde>Nog geen uitleg.</LeegWaarde>}
            {vanLex("uitleg")}
          </RegelVeld>
          <RegelVeld naam="Toelichting" data-regel-veld="toelichting">
            {i.toelichting ? <span className="whitespace-pre-line">{i.toelichting}</span> : <LeegWaarde>Nog geen toelichting.</LeegWaarde>}
            {vanLex("toelichting")}
          </RegelVeld>
        </Regels>
      )}
    </ObjectBlok>
  );
}

/** Eén geval in termen, naast de zin van de api: het label, de uitkomst en de voorwaarden in hun twee lagen. */
function GevalLezen({ geval: g, nr, keuzes, regel }: { geval: Geval; nr: number; keuzes: readonly TermKeuze[]; regel: Regel }) {
  const delen = g.voorwaarden?.delen ?? [];
  const begrip = { werkgebiedId: regel.werkgebied_id, info: (id: string) => regelBegrip(regel, id) };
  return (
    <li className="text-sm" data-geval-lezen={nr}>
      <span className="font-medium">{g.label || `Geval ${nr}`}</span>: <TermenLezen termen={g.uitkomst} keuzes={keuzes} begrip={begrip} />
      {delen.length > 0 && (
        <span className="block text-xs text-muted">
          indien {VERBAND_LABEL[g.voorwaarden!.verband]} is voldaan:{" "}
          {delen.map((d, i) => (
            <span key={i}>{i > 0 && "; "}{isGroep(d)
              ? <>({VERBAND_LABEL[d.verband]}: {d.voorwaarden.map((v, j) => <span key={j}>{j > 0 && ", "}{v.niet && "niet "}<TermenLezen termen={v.termen} keuzes={keuzes} begrip={begrip} /></span>)})</>
              : <>{d.niet && "niet "}<TermenLezen termen={d.termen} keuzes={keuzes} begrip={begrip} /></>}</span>
          ))}
        </span>
      )}
    </li>
  );
}

// --- Kenmerken ----------------------------------------------------------------------------------------------------------

function BegripLink({ regel, id }: { regel: Regel; id: string }) {
  return (
    <span data-regel-begrip={id}>
      <BegripVerwijzing werkgebiedId={regel.werkgebied_id} begrip={regelBegrip(regel, id)} regelId={regel.id} />
    </span>
  );
}

/** Soort, uitvoer, onderwerp, tijd, lidwoord, en de eigenaar en geldigheid die een begrip ook heeft. */
function KenmerkenBlok({ stand, regel, weergave, bewerkbaar, onOnbewaard }: BlokProps & { onOnbewaard: (o: boolean) => void }) {
  const i = regel.inhoud;
  const begin = {
    soort: i.soort, uitvoer_begrip_id: i.uitvoer_begrip_id, onderwerp_begrip_id: i.onderwerp_begrip_id ?? "",
    tijd_begrip_id: i.tijd_begrip_id ?? "", lidwoord: i.lidwoord ?? "de", ...geldigheidVan(i),
  };
  const b = useBewerken({
    begin, onOnbewaard,
    opslaan: (c) => stand.wijzig({ ...c, eigenaar: c.eigenaar.trim() }),
    kan: (c) => !!c.uitvoer_begrip_id && !geldigheidOmgekeerd(c),
  });
  const c = b.concept;
  const zet = (v: Partial<typeof begin>) => b.zet({ ...c, ...v });
  const begrippen = stand.begrippen.filter((x) => x.status !== "vervangen");
  // Code stelt de soort voor uit het waardebereik van de uitvoer (bijlage A); de jurist mag haar wijzigen.
  const bereiken = begripBereiken(regel, stand.begrippen);
  const voorstel = soortVoorUitvoer(bereiken.get(c.uitvoer_begrip_id));
  const kiesUitvoer = (id: string) => zet({ uitvoer_begrip_id: id, soort: soortVoorUitvoer(bereiken.get(id)) ?? c.soort });
  const begripKeuze = (label: string, waarde: string, kies: (id: string) => void, leeg?: string) => (
    <Field label={label} required={!leeg}>
      <Select value={waarde} onChange={(e) => kies(e.target.value)}>
        <option value="">{leeg ?? "Kies een begrip…"}</option>
        {!begrippen.some((x) => x.id === waarde) && waarde && <option value={waarde}>{begripNaam(regel, waarde)}</option>}
        {begrippen.map((x) => <option key={x.id} value={x.id}>{x.inhoud.naam}</option>)}
      </Select>
    </Field>
  );

  return (
    <ObjectBlok weergave={weergave} titel="Kenmerken" data-blok="kenmerken" toelichting="Wat voor regel het is en wat hij afleidt."
      acties={bewerkbaar && !b.open && <BewerkKnop wat="Kenmerken" onClick={b.start} />}>
      {b.open ? (
        <div className="space-y-4" role="group" aria-label="Kenmerken bewerken" onKeyDown={b.toetsen(false)}>
          {begripKeuze("Uitvoer", c.uitvoer_begrip_id, kiesUitvoer)}
          <Field label="Soort" hint={REGEL_SOORT_UITLEG[c.soort]}>
            <Select value={c.soort} onChange={(e) => zet({ soort: e.target.value as RegelSoort })}>
              {SOORTEN.map((s) => <option key={s} value={s}>{REGEL_SOORT_LABEL[s]}</option>)}
            </Select>
          </Field>
          {voorstel && voorstel !== c.soort && (
            <Melding type="waarschuwing" compact data-soort-voorstel={voorstel}>
              Bij het waardebereik van de uitvoer past een {REGEL_SOORT_LABEL[voorstel].toLowerCase()}.{" "}
              <MeldingActie onClick={() => zet({ soort: voorstel })}>Neem over</MeldingActie>
            </Melding>
          )}
          {begripKeuze("Onderwerp", c.onderwerp_begrip_id, (id) => zet({ onderwerp_begrip_id: id }), "Geen onderwerp")}
          {begripKeuze("Tijd", c.tijd_begrip_id, (id) => zet({ tijd_begrip_id: id }), "Geen tijdsaanduiding")}
          <Field label="Lidwoord" hint="van de uitvoer in de zin">
            <Select value={c.lidwoord} onChange={(e) => zet({ lidwoord: e.target.value as Inhoud["lidwoord"] })}>
              <option value="de">de</option>
              <option value="het">het</option>
              <option value="">geen</option>
            </Select>
          </Field>
          <GeldigheidVelden waarde={c} zet={zet} wat="de regel" />
          <BewerkVoet conflict={b.conflict} onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig} gewijzigd={b.magOpslaan}
            fout={b.fout ?? (geldigheidOmgekeerd(c) ? GELDIGHEID_OMGEKEERD : undefined)} />
        </div>
      ) : (
        <Regels data-regel-kenmerken>
          <RegelVeld naam="Soort">{REGEL_SOORT_LABEL[i.soort]}</RegelVeld>
          <RegelVeld naam="Uitvoer">
            {i.uitvoer_begrip_id ? <BegripLink regel={regel} id={i.uitvoer_begrip_id} /> : <LeegWaarde>Nog geen uitvoer.</LeegWaarde>}
          </RegelVeld>
          {i.onderwerp_begrip_id && <RegelVeld naam="Onderwerp"><BegripLink regel={regel} id={i.onderwerp_begrip_id} /></RegelVeld>}
          {i.tijd_begrip_id && <RegelVeld naam="Tijd"><BegripLink regel={regel} id={i.tijd_begrip_id} /></RegelVeld>}
          {i.lidwoord && <RegelVeld naam="Lidwoord">{i.lidwoord}</RegelVeld>}
          <GeldigheidLezen waarde={geldigheidVan(i)} />
        </Regels>
      )}
    </ObjectBlok>
  );
}

// --- Passages -----------------------------------------------------------------------------------------------------------

/** De grondslag: de gekoppelde passages, net als bij een begrip. De klasse van de markering zegt wat zij draagt. Akkoord
 *  is een tweede klik in de rij; afwijzen, terugzetten, de weg naar het element en ontkoppelen staan achter ⋯. */
function PassagesBlok({ stand, regel, weergave, bewerkbaar }: BlokProps) {
  const id = regel.werkgebied_id;
  const passages = regel.passages ?? [];
  const open = passages.filter((p) => p.beoordeling === "open" && p.actueel);
  const beoordeel = (ids: string[], beoordeling: RegelPassage["beoordeling"]) =>
    stand.muteer((r) => beoordeelRegelPassages(id, regel.id, r, ids, beoordeling));
  return (
    <ObjectBlok weergave={weergave} titel="Passages" telling={passages.length} data-blok="passages"
      toelichting="De markeringen waarop de regel rust."
      acties={bewerkbaar && <>
        {open.length > 1 && (
          <BevestigKnop bevestigTekst={`${open.length} akkoord?`} className={`focus-ring ${knopKlasse("secondary", "sm")}`}
            titel="Zet alle open, actuele passages op akkoord."
            onBevestig={async () => { await beoordeel(open.map((p) => p.koppeling_id), "akkoord"); }}>
            Alle open akkoord ({open.length})
          </BevestigKnop>
        )}
        <LinkButton size="sm" variant="secondary" href={artefactPad(id, "regels", { deel: "markeringen" })}>Passages toevoegen</LinkButton>
      </>}>
      {passages.length === 0 ? <Leeg>Nog geen passages. Een regel rust op de markeringen die hem dragen.</Leeg> : (
        <Lijst label="Passages van deze regel">
          {passages.map((p) => {
            const bij = `“${p.tekst}”`;
            return (
              <LijstRij key={p.koppeling_id} data-passage={p.element_id} className={p.beoordeling === "afgewezen" ? `${RIJ_GEDIMD} px-2` : ""}
                titel={<PassageCitaat tekst={p.tekst} />}
                meta={<span className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
                  <KlasseLabel klasse={p.klasse} klein /><span>{p.vindplaats}</span>
                  {!p.actueel && <span className="text-aandacht-geel-tekst">· de markering veranderde</span>}
                </span>}
                status={<>
                  {p.beoordeling !== "open" && (
                    <StatusLabel toon={BEOORDELING_TOON[p.beoordeling]}>{PASSAGE_BEOORDELING_LABEL[p.beoordeling]}</StatusLabel>
                  )}
                  {p.beoordeling === "open" && bewerkbaar && (
                    <BeslisKnop soort="akkoord" label={`Akkoord met ${bij}`} onBevestig={async () => { await beoordeel([p.koppeling_id], "akkoord"); }} />
                  )}
                  <MeerMenu label={`Acties: ${bij}`}>
                    {(sluit) => <>
                      {bewerkbaar && (p.beoordeling === "open" ? (
                        <MenuKnop ariaLabel={`Wijs ${bij} af`} onClick={() => { sluit(); void beoordeel([p.koppeling_id], "afgewezen"); }}>Afwijzen</MenuKnop>
                      ) : (
                        <MenuKnop ariaLabel={`Beoordeling van ${bij} terugzetten`} onClick={() => { sluit(); void beoordeel([p.koppeling_id], "open"); }}>Beoordeling terugzetten</MenuKnop>
                      ))}
                      <MenuLink href={elementPad(p.element_id, id)} ariaLabel={`Open het element ${bij}`}>Element</MenuLink>
                      {p.bronreferentie && (
                        <MenuLink href={annotatieHref(p.bronreferentie, p.element_id)} ariaLabel={`Bekijk ${bij} in de annotatie`}>Bekijk in de annotatie</MenuLink>
                      )}
                      {bewerkbaar && passages.length > 1 && (
                        <MenuVerwijder vraag="Ontkoppelen?" ariaLabel={`Ontkoppel ${bij} van deze regel`}
                          titel="Maakt de passage los van deze regel; de annotatie blijft staan."
                          onBevestig={async () => { await stand.muteer((r) => ontkoppelRegelPassage(id, regel.id, p.koppeling_id, r)); }}>
                          Ontkoppelen
                        </MenuVerwijder>
                      )}
                    </>}
                  </MeerMenu>
                </>} />
            );
          })}
        </Lijst>
      )}
    </ObjectBlok>
  );
}

// --- Beoordeling --------------------------------------------------------------------------------------------------------

/** Accorderen, heropenen of afwijzen. De poort rekent de server (ADR-021 §6); hier staan zijn redenen letterlijk, en de
 *  signalen eronder blokkeren niet. Afwijzen kan met een opvolger: dan is de regel vervangen. */
export function BeoordelingBlok({ stand, regel, weergave, onbewaard }: {
  stand: RegelStand; regel: Regel; weergave: ObjectWeergaveVorm; onbewaard: boolean;
}) {
  const [reden, setReden] = useState("");
  const [afwijzen, setAfwijzen] = useState(false);
  const [opvolger, setOpvolger] = useState("");
  const kandidaten = (stand.keten?.regels ?? []).filter((r) => r.id !== regel.id);
  const naam = (id: string) => stand.keten?.regels.find((r) => r.id === id)?.naam || id;
  const { mag, redenen } = regel.poort ?? { mag: false, redenen: [] };
  const accordeer = async () => {
    if (await stand.muteer((r) => accordeerRegel(regel.werkgebied_id, regel.id, r, reden.trim()), "De regel is geaccordeerd.")) setReden("");
  };
  const wijsAf = async () => {
    if (await stand.muteer((r) => wijsRegelAf(regel.werkgebied_id, regel.id, r, reden.trim(), opvolger),
      opvolger ? "De regel is vervangen." : "De regel is afgewezen.")) {
      setReden(""); setAfwijzen(false); setOpvolger("");
    }
  };
  return (
    <ObjectBlok weergave={weergave} titel="Beoordeling" data-blok="beoordeling" acties={<StandLabel stand={regel.stand} />}>
      <div className="space-y-2 text-sm" data-regel-beoordeling>
        <Regels>
          <RegelVeld naam="Herkomst">{HERKOMST_LABEL[regel.herkomst] ?? regel.herkomst}</RegelVeld>
          {regel.opvolger_van && (
            <RegelVeld naam="Vervangt">
              <Link href={regelPad(regel.werkgebied_id, regel.opvolger_van)} className="focus-ring rounded text-lint hover:underline">{naam(regel.opvolger_van)}</Link>
            </RegelVeld>
          )}
        </Regels>
        {regel.status === "vervangen" ? (
          <p className="text-xs text-muted">
            {regel.vervangen_door && <>Vervangen door{" "}
              <Link href={regelPad(regel.werkgebied_id, regel.vervangen_door)} className="focus-ring rounded font-medium text-lint underline"
                data-regel-vervangen-door>{naam(regel.vervangen_door)}</Link>. </>}
            Deze regel is alleen nog te lezen.
          </p>
        ) : isGeaccordeerd(regel) ? (
          <>
            <p className="text-ink">Geaccordeerd door {regel.geaccordeerd_door}{regel.geaccordeerd_op && ` op ${datumTijd(regel.geaccordeerd_op)}`}.</p>
            <KnopHelften>
              <Button size="sm" variant="secondary" disabled={stand.bezig}
                onClick={() => void stand.muteer((r) => heropenRegel(regel.werkgebied_id, regel.id, r), "De regel staat weer open.")}>
                Heropenen
              </Button>
            </KnopHelften>
          </>
        ) : (
          <>
            {isOpen(regel) && (onbewaard ? (
              <p className="text-xs text-muted">Sla eerst je wijzigingen op; de poort kijkt naar wat bewaard is.</p>
            ) : !mag ? (
              <div data-regel-poort>
                <p className="text-xs font-medium text-ink">Nog nodig om te accorderen:</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-ink" aria-label="Nog nodig om te accorderen">
                  {redenen.map((r) => <li key={r.code + r.melding}>{r.melding}</li>)}
                </ul>
              </div>
            ) : (
              <p className="text-xs text-ink">Alles is er: naam, uitvoer en begrippen, een passage, en geen blokkerend punt of fout voorbeeld.</p>
            ))}
            {(regel.signalen ?? []).length > 0 && (
              <div data-regel-signalen>
                <p className="text-xs font-medium text-ink">Signalen (blokkeren niet):</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-ink">{regel.signalen.map((s) => <li key={s.code + s.melding}>{s.melding}</li>)}</ul>
              </div>
            )}
            {!onbewaard && (
              <Field label={afwijzen || !isOpen(regel) ? "Reden van afwijzen of vervangen (optioneel)" : "Reden van accorderen (optioneel)"}>
                <AutoTextarea value={reden} onChange={(e) => setReden(e.target.value)} rows={2} maxLength={2000} data-regel-reden />
              </Field>
            )}
            {(afwijzen || !isOpen(regel)) && kandidaten.length > 0 && (
              <Select aria-label="Vervangen door" value={opvolger} onChange={(e) => setOpvolger(e.target.value)} data-regel-opvolger>
                <option value="">Niet vervangen door een andere regel</option>
                {kandidaten.map((r) => <option key={r.id} value={r.id}>Vervangen door: {r.naam || r.id}</option>)}
              </Select>
            )}
            <KnopHelften>
              {afwijzen || !isOpen(regel) ? <>
                <Button size="sm" variant="afwijzen" disabled={stand.bezig || (!isOpen(regel) && !opvolger)}
                  onClick={() => void wijsAf()}>{opvolger ? "Vervangen" : "Afwijzen"}</Button>
                {isOpen(regel) && <Button size="sm" variant="secondary" onClick={() => setAfwijzen(false)}>Annuleren</Button>}
              </> : <>
                <Button size="sm" disabled={!mag || onbewaard || stand.bezig} onClick={() => void accordeer()} data-regel-accorderen>
                  Accorderen
                </Button>
                <Button size="sm" variant="afwijzen" onClick={() => setAfwijzen(true)}>Afwijzen…</Button>
              </>}
            </KnopHelften>
          </>
        )}
      </div>
    </ObjectBlok>
  );
}

// --- Relaties -----------------------------------------------------------------------------------------------------------

/** De relaties die de api uit de regel afleidt: naar het uitvoer-, onderwerp-, tijd- en invoerbegrip, en naar de regels
 *  die zijn invoer afleiden of zijn uitvoer gebruiken. Alleen te lezen; ze veranderen met de regel. */
function RelatiesBlok({ regel, weergave }: { regel: Regel; weergave: ObjectWeergaveVorm }) {
  const rel = regel.relaties;
  const wg = regel.werkgebied_id;
  // Het waardebereik staat bij elk begrip (bijlage A); bij een variabele of parameter zonder bereik zegt de rij het,
  // want zonder bereik is de regel niet te bouwen (de poort houdt hem tegen).
  const begrip = (b: BegripKort) => {
    const bereik = b.waardebereik ? waardebereikZin(b.waardebereik as Waardebereik)
      : (KLASSEN_MET_WAARDEBEREIK as readonly string[]).includes(b.klasse ?? "") ? "nog geen waardebereik" : "";
    return (
      <span key={b.id} data-relatie-begrip={b.id}>
        <BegripVerwijzing werkgebiedId={wg} begrip={regelBegrip(regel, b.id)} regelId={regel.id} />
        {bereik && <span className="text-muted" data-waardebereik={b.waardebereik?.soort ?? ""}> ({bereik})</span>}
      </span>
    );
  };
  const rijen: { naam: string; waarde: React.ReactNode[] }[] = [
    { naam: "leidt af", waarde: rel?.uitvoer ? [begrip(rel.uitvoer)] : [] },
    { naam: "over", waarde: rel?.onderwerp ? [begrip(rel.onderwerp)] : [] },
    { naam: "in de tijd", waarde: rel?.tijd ? [begrip(rel.tijd)] : [] },
    { naam: "gebruikt", waarde: (rel?.invoer ?? []).map(begrip) },
    { naam: "met de parameters", waarde: (rel?.parameters ?? []).map(begrip) },
    // Bij "volgt op" ook het begrip waardoor de regels samenhangen: wat deze regel gebruikt en de andere afleidt.
    { naam: "volgt op", waarde: (rel?.afgeleid_door ?? []).map((r) => {
      const via = begrippenVia(regel, r.id);
      return (
        <span key={r.id} data-relatie-regel={r.id}>
          <Link href={regelPad(wg, r.id)} className="focus-ring rounded text-lint hover:underline">{r.naam}</Link>
          {via.length > 0 && <span className="text-muted" data-relatie-via> (via {via.map((b, i) => (
            <span key={b.id}>{i > 0 && ", "}<BegripVerwijzing werkgebiedId={wg} begrip={b} regelId={regel.id} /></span>
          ))})</span>}
        </span>
      );
    }) },
    { naam: "leidt tot", waarde: (rel?.invoer_van ?? []).map((r) => <Link key={r.id} href={regelPad(wg, r.id)} className="focus-ring rounded text-lint hover:underline">{r.naam}</Link>) },
  ].filter((r) => r.waarde.length);
  return (
    <ObjectBlok weergave={weergave} titel="Relaties" telling={rijen.reduce((n, r) => n + r.waarde.length, 0)} data-blok="relaties"
      toelichting="Afgeleid uit de regel.">
      {rijen.length ? (
        <Lijst label="Relaties">
          {rijen.map((r) => (
            <LijstRij key={r.naam} data-regel-relatie={r.naam}
              titel={<span className="text-sm text-ink"><span className="font-medium">{regel.naam}</span> {r.naam}{" "}
                {r.waarde.map((w, i) => <span key={i}>{i > 0 && ", "}{w}</span>)}</span>} />
          ))}
        </Lijst>
      ) : <Leeg>Nog geen relaties: de regel noemt nog geen begrippen.</Leeg>}
    </ObjectBlok>
  );
}

// --- Het menu ⋯ ---------------------------------------------------------------------------------------------------------

/** De regels van het menu ⋯ van een regel: *Nieuwe versie* en *Verwijderen*. Een nieuwe versie maakt de api in één
 *  transactie (`…/nieuwe-versie`, zoals *Nieuwe betekenis* bij een begrip): een opvolger met dezelfde inhoud en passages,
 *  en deze regel wordt vervangen. De opvolger opent daarna. Een vervangen regel heeft het menu
 *  niet. Op de pagina staat het in `RegelMenu`, naast het gesprek in het menu ⋯ van de paneelkop. */
export function useRegelMenu({ stand, onVerwijder, onNaarRegel }: {
  stand: RegelStand;
  /** Verwijdert de regel en gaat weg van zijn pagina of paneel. */
  onVerwijder: () => Promise<void>;
  onNaarRegel: (regelId: string) => void;
}): ((sluit: () => void) => React.ReactNode) | null {
  const r = stand.regel;
  if (!r || stand.alleenLezen || r.status === "vervangen") return null;
  const wg = r.werkgebied_id;
  // Geen nieuwe stand voor deze pagina: hij gaat meteen naar de opvolger.
  const nieuweVersie = () => stand.muteer(async (revisie) => {
    const opvolger = await nieuweRegelVersie(wg, r.id, revisie);
    onNaarRegel(opvolger.id);
  });
  return function RegelMenu(sluit: () => void) {
    return <>
      <MenuKnop onClick={() => { sluit(); void nieuweVersie(); }}>Nieuwe versie</MenuKnop>
      <MenuVerwijder ariaLabel={verwijderLabel("regel")} titel={VERWIJDER_UITLEG.regel}
        onBevestig={async () => { await onVerwijder(); sluit(); }} />
    </>;
  };
}
