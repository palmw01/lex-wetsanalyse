"use client";

import { LaadStand } from "@/components/ui/LaadStand";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { artefactOnderwerp, type Onderwerp } from "@/lib/vraagLex";
import { haalWerkgebied } from "@/lib/api";
import { PaneelKop, PaneelKopVuller, usePaneelKopVulling } from "@/components/ui/PaneelKop";
import { VersieKiezer } from "@/components/ui/VersieKiezer";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Dialog, type DialogVariant } from "@/components/ui/Dialog";
import { BegripCompact } from "@/components/werkgebieden/BegripInhoud";
import { BegripVoorstellen } from "@/components/werkgebieden/BegripVoorstellen";
import { BronnenBijDeelvraag } from "@/components/werkgebieden/BronnenBijDeelvraag";
import { DeelvraagPaneel } from "@/components/werkgebieden/DeelvraagPaneel";
import { OnbewaardMelding } from "@/components/werkgebieden/OnbewaardMelding";
import { WerkgebiedSamenvatting } from "@/components/werkgebieden/WerkgebiedSamenvatting";
import { Melding } from "@/components/ui/Melding";
import { SkeletonCard } from "@/components/ui/Skeleton";
import { MenuVerwijder } from "@/components/ui/MeerMenu";
import { StatusLabel } from "@/components/ui/Lijst";
import { knopKlasse } from "@/components/ui/Button";
import { foutTekst, verwijderRegel, verwijderWerkgebied } from "@/lib/api";
import { metSpoor } from "@/lib/uiSpoor";
import { VERWIJDER_UITLEG, verwijderLabel, verwijderdUit, verwijderdZin, type Verwijderd } from "@/lib/verwijderen";
import { isRevisieConflict } from "@/lib/werkgebied";
import { artefactKop, type WerkgebiedArtefact } from "@/lib/artefact";
import type { ArtefactVersie, Begrip, Deelvraag, GroepenAntwoord, RelatiesAntwoord, Werkgebied } from "@/lib/types";
import type { BronselectieOverzicht } from "@/lib/bronselectie";
import { STATUS_LABEL } from "@/lib/werkgebied";
import { useOnbewaardBewaker } from "@/lib/useOnbewaardBewaker";
import { artefactPad, begripPad, deelvraagPad, projectPad, regelPad, scenarioPad, type ArtefactSoort as ArtefactSoortWg } from "@/lib/werkgebiedPaden";
import { RegelInhoud, RegelStatus, useRegelMenu } from "@/components/werkgebieden/RegelInhoud";
import { RegelKeten } from "@/components/werkgebieden/RegelKeten";
import { type Regel, type RegelKeten as RegelKetenVorm } from "@/lib/regels";
import { useRegel } from "@/lib/useRegel";
import { ScenarioInhoud, ScenarioStatus } from "@/components/werkgebieden/ScenarioInhoud";
import { ScenarioLijst } from "@/components/werkgebieden/ScenarioLijst";
import { type Scenario } from "@/lib/scenario";
import { useScenario, useScenarios } from "@/lib/useScenario";

/** Een versie van het artefact (api `artefact_versies`), met de inhoud die de panelen van deze soort kennen. */
type Opname = Omit<ArtefactVersie, "inhoud"> & {
  inhoud: { werkgebied?: Werkgebied; deelvraag?: Deelvraag | null; bronselectie?: BronselectieOverzicht;
    begrip?: Begrip; relaties?: RelatiesAntwoord | null; groepen?: GroepenAntwoord;
    regel?: Regel; regels?: Regel[]; hierarchie?: RegelKetenVorm; scenario?: Scenario; scenarios?: Scenario[] };
};

/** Waar *Openen als pagina* (in ⋯) heen gaat: de pagina van wat het paneel toont (spoor G2). */
function paginaVan(doel: WerkgebiedArtefact): string {
  const id = doel.werkgebied_id;
  switch (doel.soort) {
    case "begrippen": return artefactPad(id, "begrippen");
    case "begrip": return doel.begrip_id ? begripPad(id, doel.begrip_id) : artefactPad(id, "begrippen");
    case "deelvraag": return doel.deelvraag_id ? deelvraagPad(id, doel.deelvraag_id) : projectPad(id);
    case "bronselectie": return artefactPad(id, "bronselectie");
    case "regels": return artefactPad(id, "regels");
    case "regel": return doel.regel_id ? regelPad(id, doel.regel_id) : artefactPad(id, "regels");
    case "scenarios": return artefactPad(id, "scenarios");
    case "scenario": return doel.scenario_id ? scenarioPad(id, doel.scenario_id) : artefactPad(id, "scenarios");
    default: return projectPad(id);
  }
}
/** Een artefact van een werkgebied in de werkplek, in dezelfde schil als een annotatie (een kolom naast
 *  de chat vanaf 1280px, anders een sheet):
 *
 *  - **begrippen** – de voorstellen van Lex (`BegripVoorstellen`), dezelfde inhoud als op de tab
 *    Begrippen. Een overgenomen begrip opent in het werkgebied: daar staan de kaart en de passages.
 *  - **begrip** (F3d, spoor N) – één begrip (`BegripCompact`): dezelfde inhoud als zijn pagina, onder elkaar. Je leest,
 *    bewerkt, beoordeelt en accordeert hier.
 *  - **deelvraag** (F3d) – één deelvraag (`DeelvraagPaneel`): stand, de voorstellen die haar vervangen,
 *    bronnen en de kandidaten die Lex erbij vond.
 *  - **bronselectie** (spoor J) – de bronselectie per deelvraag (`BronnenBijDeelvraag`, dezelfde als de tab Bronnen): de voortgang, de
 *    bronnen met hun rol per deelvraag, de voorstellen en de onderzoekspunten; de deelvraag waar het gesprek
 *    staat is open, en *Ga verder met deelvraag n* zet een andere klaar in hetzelfde gesprek.
 *  - **werkgebied** – het werkgebied dat Lex met de analist samenstelde (activiteit 1): de
 *    `WerkgebiedSamenvatting` (dezelfde als bovenaan de pagina) en de weg naar die pagina.
 *
 *  Eén schakelaar op de soort; geen Lex-knoppen, ook niet in de kop (spoor K): je zit al in het gesprek, en de
 *  suggesties boven het invoerveld doen het werk. Een deelvraag in de samenvatting is wel aan te klikken.
 *
 *  Eén inhoud, twee schillen. Net als op de tab vraagt het paneel eerst bevestiging als de kaart
 *  niet-bewaarde wijzigingen draagt: bij sluiten (kruisje, Escape, achtergrond), bij een link weg en bij elke
 *  wissel vanuit de werkplek (FB-05). De bewaker hoort daarom bij de werkplek (`WerkplekClient`,
 *  `wisselPaneel`): die wisselt het paneel, dit paneel toont alleen zijn vraag. */
export function WerkgebiedArtefactPaneel({ doel, variant = "side", bewaker, onOnbewaard, onSluit, onVerberg, onWissel, onVerwijderd, onKlaar, klaarVoor }: {
  doel: WerkgebiedArtefact;
  /** De bewaker van de werkplek; `onOnbewaard` meldt hem wat er onbewaard openstaat. */
  bewaker: ReturnType<typeof useOnbewaardBewaker>;
  onOnbewaard: (onbewaard: boolean) => void;
  /** De bronselectie: *Klaar met deze deelvraag* stuurt de actie van het open kaartje in het gesprek. */
  onKlaar?: (deelvraagId: string) => void;
  klaarVoor?: string;
  variant?: DialogVariant;
  onSluit: () => void;
  /** Escape: het paneel verbergen zonder de tab te sluiten (het bronvenster, PR 3b). Zonder: Escape sluit. */
  onVerberg?: () => void;
  /** Het werkgebied is vanuit dit paneel verwijderd: de werkplek verlaat het dan, als ze erin stond. */
  onVerwijderd?: (werkgebiedId: string) => void;
  /** Een ander artefact in hetzelfde paneel (de opvolger van een vervangen deelvraag of begrip). */
  onWissel?: (doel: WerkgebiedArtefact) => void;
}) {
  // De vraag staat bovenaan de inhoud: wie ver naar beneden gescrold zat, moet hem toch zien.
  const vraagRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (bewaker.wachtend) vraagRef.current?.scrollIntoView({ block: "nearest" });
  }, [bewaker.wachtend]);
  // `onSluit` loopt zelf door de bewaker (`wisselPaneel` met *sluiten*).
  const sluit = onSluit;
  const naarWerkgebied = paginaVan(doel);
  const { soort, titel } = artefactKop(doel);
  // De versiekiezer (deel 2 van de artefacten): `undefined` zolang hij nog kiest, `null` voor *Nu*, anders de versie die
  // het paneel alleen-lezend toont. Zonder versie op de chip is het gewoon *Nu*.
  const metVersie = doel.versie;
  const [opname, setOpname] = useState<Opname | null | undefined>(metVersie ? undefined : null);
  const vraagOver = vraagOverVan(doel, titel);
  return (
    <Dialog label={soort ? `${soort}: ${titel}` : titel} variant={variant} onSluit={sluit} onEscape={onVerberg}>
      <PaneelKopVuller>
      <div data-artefact data-artefact-soort={doel.soort} className="flex min-h-0 flex-1 flex-col">
        <PaneelKop soort={soort} titel={titel} pagina={naarWerkgebied}
          // *Vraag Lex* over wat het paneel toont (besluit gebruiker 10 nov 2026, vervangt spoor K): het onderwerp met de
          // suggesties van zijn soort boven het invoerveld. Alleen op de versie van nu.
          vraag={opname === null && <VraagLexKnop onderwerp={vraagOver} />}
          // De stand en de handelingen van de inhoud (verwijderen, de begripsregels) komen via `usePaneelKopVulling` erbij;
          // exporteren staat niet in een paneel (besluit gebruiker 9 dec 2026: alleen het rapport van het werkgebied).
          onder={metVersie && <VersieKiezer versie={metVersie} onKies={(v) => setOpname(v as Opname | null)} />} />
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {bewaker.wachtend && (
            <div ref={vraagRef} data-onbewaard-vraag className="mb-4">
              <OnbewaardMelding
                handeling={bewaker.wachtend.handeling}
                onBlijf={bewaker.blijf}
                onToch={() => {
                  onOnbewaard(false);
                  bewaker.toch();
                }}
              />
            </div>
          )}
          {opname === undefined ? <SkeletonCard regels={4} />
            : <ArtefactSoortInhoud doel={doel} opname={opname} naarWerkgebied={naarWerkgebied} onOnbewaard={onOnbewaard}
              onVerwijderd={onVerwijderd} onWissel={onWissel} onKlaar={onKlaar} klaarVoor={klaarVoor} />}
        </div>
      </div>
      </PaneelKopVuller>
    </Dialog>
  );
}

/** *Vraag Lex* over wat het paneel toont: het werkgebied, een begrip of een deelvraag. */
/** Het onderwerp van *Vraag Lex* in de kop: elk soort artefact heeft er een (`app/vraagLex.test.ts` bewaakt het). Een
 *  verzameling is een artefact van het werkgebied, een object zichzelf; zonder id valt het terug op de verzameling. */
function vraagOverVan(doel: WerkgebiedArtefact, titel: string): Onderwerp {
  const wg = doel.werkgebied_id;
  const obj = (soort: "begrip" | "deelvraag" | "regel" | "scenario", id: string | undefined, anders: ArtefactSoortWg) =>
    id ? { soort, werkgebied_id: wg, id, label: titel } as Onderwerp : artefactOnderwerp(wg, anders);
  switch (doel.soort) {
    case "werkgebied": return { soort: "werkgebied", werkgebied_id: wg, id: "", label: titel };
    case "begrip": return obj("begrip", doel.begrip_id, "begrippen");
    case "deelvraag": return obj("deelvraag", doel.deelvraag_id, "dossier");
    case "regel": return obj("regel", doel.regel_id, "regels");
    case "scenario": return obj("scenario", doel.scenario_id, "scenarios");
    case "begrippen": return artefactOnderwerp(wg, "begrippen");
    case "bronselectie": return artefactOnderwerp(wg, "bronselectie");
    case "regels": return artefactOnderwerp(wg, "regels");
    case "scenarios": return artefactOnderwerp(wg, "scenarios");
  }
}

/** De inhoud per soort artefact, op de gekozen versie (`null` is *Nu*). */
function ArtefactSoortInhoud({ doel, opname, naarWerkgebied, onOnbewaard, onVerwijderd, onWissel, onKlaar, klaarVoor }: {
  doel: WerkgebiedArtefact; opname: Opname | null; naarWerkgebied: string; onOnbewaard: (onbewaard: boolean) => void;
  onVerwijderd?: (werkgebiedId: string) => void; onWissel?: (doel: WerkgebiedArtefact) => void;
  onKlaar?: (deelvraagId: string) => void; klaarVoor?: string;
}) {
  const router = useRouter();
  return (
          doel.soort === "werkgebied" ? (
            <WerkgebiedInhoud id={doel.werkgebied_id} naarWerkgebied={naarWerkgebied} opname={opname?.inhoud}
              onVerwijderd={() => onVerwijderd?.(doel.werkgebied_id)} />
          ) : doel.soort === "begrip" && doel.begrip_id ? (
            <BegripCompact key={opname?.id ?? "nu"} context={{ soort: "werkgebied", werkgebiedId: doel.werkgebied_id }}
              begripId={doel.begrip_id} onOnbewaard={onOnbewaard}
              opname={opname?.inhoud.begrip ? { begrip: opname.inhoud.begrip, relaties: opname.inhoud.relaties } : undefined}
              onNaarBegrip={(b) => onWissel
                ? onWissel({ soort: "begrip", werkgebied_id: doel.werkgebied_id, run_id: "", begrip_id: b, titel: "" })
                : router.push(begripPad(doel.werkgebied_id, b))} />
          ) : doel.soort === "deelvraag" && doel.deelvraag_id ? (
            <DeelvraagPaneel werkgebiedId={doel.werkgebied_id} deelvraagId={doel.deelvraag_id} opname={opname?.inhoud}
              onKies={onWissel ? (d) => onWissel({ soort: "deelvraag", werkgebied_id: doel.werkgebied_id, run_id: "",
                deelvraag_id: d.id, titel: d.vraag }) : undefined} />
          ) : doel.soort === "regel" && doel.regel_id ? (
            <RegelPaneel key={opname?.id ?? "nu"} werkgebiedId={doel.werkgebied_id} regelId={doel.regel_id}
              opname={opname?.inhoud.regel} onOnbewaard={onOnbewaard}
              onNaar={(regelId) => onWissel
                ? onWissel(regelId
                  ? { soort: "regel", werkgebied_id: doel.werkgebied_id, run_id: "", regel_id: regelId, titel: "" }
                  : { soort: "regels", werkgebied_id: doel.werkgebied_id, run_id: "", titel: "" })
                : router.push(regelId ? regelPad(doel.werkgebied_id, regelId) : artefactPad(doel.werkgebied_id, "regels"))} />
          ) : doel.soort === "regels" ? (
            <RegelKeten werkgebiedId={doel.werkgebied_id}
              opname={opname ? { regels: opname.inhoud.regels ?? [], keten: opname.inhoud.hierarchie ?? null } : undefined}
              onOpen={onWissel ? (r) => onWissel({ soort: "regel", werkgebied_id: doel.werkgebied_id, run_id: "",
                regel_id: r.id, titel: r.naam }) : undefined} />
          ) : doel.soort === "scenario" && doel.scenario_id ? (
            <ScenarioPaneel key={opname?.id ?? "nu"} werkgebiedId={doel.werkgebied_id} scenarioId={doel.scenario_id}
              opname={opname?.inhoud.scenario} />
          ) : doel.soort === "scenarios" ? (
            <ScenarioLijst werkgebiedId={doel.werkgebied_id} opname={opname?.inhoud.scenarios}
              onOpen={onWissel ? (s) => onWissel({ soort: "scenario", werkgebied_id: doel.werkgebied_id, run_id: "",
                scenario_id: s.id, titel: `${s.sid} ${s.naam}` }) : undefined} />
          ) : doel.soort === "bronselectie" ? (
            <BronnenBijDeelvraag werkgebiedId={doel.werkgebied_id} huidig={doel.deelvraag_id} inGesprek
              opname={opname?.inhoud.bronselectie} onKlaar={onKlaar} klaarVoor={klaarVoor} />
          ) : (
            <BegripVoorstellen key={opname?.id ?? "nu"} id={doel.werkgebied_id} runId={doel.run_id}
              opname={opname?.inhoud.groepen} />
          )
  );
}

/** Het werkgebied zelf: wat er met Lex is samengesteld, zoals het nu bij de api staat – dezelfde
 *  samenvatting als bovenaan de werkgebiedpagina. */
function WerkgebiedInhoud({ id, naarWerkgebied, onVerwijderd, opname }: {
  id: string;
  naarWerkgebied: string;
  onVerwijderd: () => void;
  /** Een oude versie: alleen lezen, uit de opname, zonder verwijderen. */
  opname?: Opname["inhoud"];
}) {
  if (opname?.werkgebied) return <WerkgebiedOpname opname={opname} naarWerkgebied={naarWerkgebied} />;
  return <WerkgebiedLive id={id} naarWerkgebied={naarWerkgebied} onVerwijderd={onVerwijderd} />;
}

/** De stand van een werkgebied in de paneelkop: status en revisie, links op de tweede rij. */
function WerkgebiedStand({ wg }: { wg: Werkgebied }) {
  return <>
    <StatusLabel>{STATUS_LABEL[wg.status]}</StatusLabel>
    <span className="text-xs text-muted">revisie {wg.revisie}</span>
  </>;
}

/** Een oude versie: alleen lezen, dus wel de stand in de kop, maar geen verwijderen. */
function WerkgebiedOpname({ opname, naarWerkgebied }: { opname: Opname["inhoud"]; naarWerkgebied: string }) {
  const w = opname.werkgebied!;
  usePaneelKopVulling({ status: <WerkgebiedStand wg={w} /> }, `${w.status}|${w.revisie}`);
  return (
      <div data-werkgebied-inhoud data-alleen-lezen className="space-y-4 text-sm text-ink">
        <WerkgebiedSamenvatting wg={w} bronselectie={opname.bronselectie ?? null} />
        <Link href={naarWerkgebied} className={`${knopKlasse("secondary", "md")} w-full sm:w-auto`}>Open het werkgebied</Link>
      </div>
  );
}

function WerkgebiedLive({ id, naarWerkgebied, onVerwijderd }: {
  id: string;
  naarWerkgebied: string;
  onVerwijderd: () => void;
}) {
  const [wg, setWg] = useState<Werkgebied | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [melding, setMelding] = useState<string | null>(null);
  const [verwijderd, setVerwijderd] = useState<Verwijderd | null>(null);
  const [poging, setPoging] = useState(0);
  useEffect(() => {
    let levend = true;
    haalWerkgebied(id).then((w) => { if (levend) setWg(w); }).catch((e) => {
      if (!levend) return;
      // Een verwijderd werkgebied is een toestand, geen fout – zoals een verwijderde annotatie.
      const v = verwijderdUit(e);
      if (v) setVerwijderd(v);
      else setFout(foutTekst(e));
    });
    return () => { levend = false; };
  }, [id, poging]);

  async function verwijder() {
    if (!wg) return;
    setMelding(null);
    try {
      await metSpoor("werkgebied_verwijderen", () => verwijderWerkgebied(id, wg.revisie));
      setWg(null);
      setPoging((p) => p + 1);              // de api zegt nu wanneer en door wie
      onVerwijderd();
    } catch (e) {
      if (isRevisieConflict(e)) {
        setPoging((p) => p + 1);
        setMelding("Iemand anders wijzigde dit werkgebied net. Bekijk de nieuwe stand voordat je het verwijdert.");
      } else setMelding(foutTekst(e, "Het werkgebied is niet verwijderd."));
    }
  }

  // De stand en *Verwijderen* staan in de kop van het paneel (`PaneelKop`, 8 nov 2026), niet in de inhoud.
  usePaneelKopVulling(wg && !verwijderd ? {
    status: <WerkgebiedStand wg={wg} />,
    menu: (sluit) => <MenuVerwijder onBevestig={async () => { await verwijder(); sluit(); }} ariaLabel={verwijderLabel("werkgebied")} titel={VERWIJDER_UITLEG.werkgebied} />,
  } : null, wg ? `${wg.status}|${wg.revisie}` : "");

  if (verwijderd || fout || !wg) {
    return <LaadStand wat="Het werkgebied" verwijderd={verwijderd && verwijderdZin(verwijderd)} fout={fout}
      onOpnieuw={() => { setFout(null); setPoging((p) => p + 1); }} />;
  }
  return (
    <div data-werkgebied-inhoud className="space-y-4 text-sm text-ink">
      {melding && <Melding type="waarschuwing" compact>{melding}</Melding>}
      <WerkgebiedSamenvatting wg={wg} />
      <Link href={naarWerkgebied}
        className={`${knopKlasse("primary", "md")} w-full sm:w-auto`}>
        Open het werkgebied
      </Link>
    </div>
  );
}

/** Eén afleidingsregel naast het gesprek: dezelfde inhoud als op zijn pagina, met de stand en het menu ⋯ (*Nieuwe
 *  versie*, *Verwijderen*) in de kop, zoals `BegripCompact`. `onNaar` opent een andere regel, of zonder id de lijst. */
function RegelPaneel({ werkgebiedId, regelId, opname, onOnbewaard, onNaar }: {
  werkgebiedId: string; regelId: string; opname?: Regel;
  onOnbewaard: (onbewaard: boolean) => void;
  onNaar: (regelId?: string) => void;
}) {
  const stand = useRegel({ werkgebiedId, regelId, opname });
  const r = stand.regel;
  const menu = useRegelMenu({
    stand,
    onVerwijder: async () => {
      if (r && await stand.muteer((rev) => verwijderRegel(werkgebiedId, r.id, rev))) { onOnbewaard(false); onNaar(); }
    },
    onNaarRegel: (id) => { onOnbewaard(false); onNaar(id); },
  });
  usePaneelKopVulling(r ? { status: <RegelStatus regel={r} />, menu: menu ?? undefined } : null,
    r ? `${r.status}|${r.revisie}|${menu ? 1 : 0}` : "");
  return <RegelInhoud stand={stand} weergave="paneel" onOnbewaard={onOnbewaard} />;
}

/** Eén juridisch scenario naast het gesprek (G10b): dezelfde tijdlijn als op zijn pagina, met de stand in de kop. */
function ScenarioPaneel({ werkgebiedId, scenarioId, opname }: { werkgebiedId: string; scenarioId: string; opname?: Scenario }) {
  const stand = useScenario({ werkgebiedId, scenarioId, opname });
  const { scenarios, laad: laadScenarios } = useScenarios(werkgebiedId, opname ? [] : undefined);
  const [wg, setWg] = useState<Werkgebied | null>(null);
  const [wgLading, setWgLading] = useState(0);
  useEffect(() => {
    let levend = true;
    haalWerkgebied(werkgebiedId).then((w) => levend && setWg(w)).catch(() => undefined);
    return () => { levend = false; };
  }, [werkgebiedId, wgLading]);
  const naKoppeling = useCallback(() => { setWgLading((n) => n + 1); laadScenarios(); }, [laadScenarios]);
  const s = stand.scenario;
  usePaneelKopVulling({ status: s && <ScenarioStatus scenario={s} /> }, s ? `${s.status}|${s.revisie}` : "");
  return <ScenarioInhoud stand={stand} wg={wg} scenarios={scenarios} onGewijzigd={naKoppeling} />;
}
