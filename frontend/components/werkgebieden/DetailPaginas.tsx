"use client";

import { aantal } from "@/lib/aantal";
import { LeegWaarde } from "@/components/ui/Leeg";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { BewerkKnop } from "@/components/ui/Bewerkbaar";
import { Regel, Regels, StatusLabel } from "@/components/ui/Lijst";
import { Kaart, ObjectRij, ObjectRijen, PaginaKop, SplitDetail, Stip, TabLinks, type Kruimel } from "@/components/ui/Pagina";
import { BegrippenKader } from "@/components/werkgebieden/BegrippenKader";
import { BronKandidaten } from "@/components/werkgebieden/BronKandidaten";
import { DeelvraagPaneel } from "@/components/werkgebieden/DeelvraagPaneel";
import { Deelvragen } from "@/components/werkgebieden/Deelvragen";
import { AnnotatieOverzicht } from "@/components/annotaties/AnnotatieOverzicht";
import type { Weergave } from "@/lib/annotatieOverzicht";
import { Herleiding } from "@/components/werkgebieden/Herleiding";
import { Toets } from "@/components/werkgebieden/Toets";
import { HistorieTab } from "@/components/werkgebieden/HistorieTab";
import { GegevensFormulier, ProjectKop, datum } from "@/components/werkgebieden/ProjectKop";
import { SamenhangTab } from "@/components/werkgebieden/SamenhangTab";
import { OpenPuntenLijst } from "@/components/werkgebieden/OpenPuntenLijst";
import { RegelKeten } from "@/components/werkgebieden/RegelKeten";
import { RegelMarkeringen } from "@/components/werkgebieden/RegelMarkeringen";
import { ScenarioLijst } from "@/components/werkgebieden/ScenarioLijst";
import { useWerkgebied } from "@/components/werkgebieden/WerkgebiedProject";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { artefactOnderwerp } from "@/lib/vraagLex";
import { wijzigWerkgebied } from "@/lib/api";
import { splits } from "@/lib/deelvragen";
import type { Werkgebied } from "@/lib/types";
import { DossierRegelingen, DossierWaarde } from "@/components/werkgebieden/DossierWaarde";
import { StartActiviteiten } from "@/components/werkgebieden/StartActiviteiten";
import { ANALYSEOPDRACHT_VELDEN, dossierGevuld, ROL_LABEL, STATUS_LABEL, datumNl } from "@/lib/werkgebied";
import { themaLabel } from "@/lib/tooiThemas";
import {
  ARTEFACT_LABEL, ARTEFACT_SOORTEN, DOSSIER_TABS, artefactKaarten, artefactPad, begripPad, deelvraagPad, isDossierDeel,
  projectPad, type ArtefactDeel, type ArtefactSoort, type DossierDeel,
} from "@/lib/werkgebiedPaden";

function basisKruimels(wg: Werkgebied): Kruimel[] {
  return [{ label: "Werkgebieden", href: "/werkgebieden" }, { label: wg.naam, href: projectPad(wg.id) }];
}

/** *Bespreek met Lex* over een artefact: het artefact is het onderwerp, met zijn eigen suggesties (`artefactOnderwerp`). */
const bespreek = (wg: Werkgebied, soort: ArtefactSoort) => (
  <VraagLexKnop primair onderwerp={artefactOnderwerp(wg.id, soort)} naam={`Bespreek ${ARTEFACT_LABEL[soort]} met Lex`} />
);

/** Eén artefact op een eigen pagina (mock-up v4, `artifactPage`): het product, met rechts waar het op
 *  rust en hoe ver het is. De inhoud is het bestaande zelfstandige object – geen kopie. */
export function ArtefactPagina({ soort, deel }: {
  soort: ArtefactSoort;
  deel: ArtefactDeel;
}) {
  const { wg, stand, zetBreed, laad } = useWerkgebied();
  const kaart = artefactKaarten(wg, stand).find((k) => k.soort === soort)!;
  const breed = soort === "begrippen" || soort === "annotaties" || soort === "regels" || soort === "open-punten"
    || (soort === "dossier" && (deel === "herleiding" || deel === "toets"));
  useEffect(() => {
    zetBreed(breed);
    return () => zetBreed(false);
  }, [breed, zetBreed]);

  return (
    <div data-artefact-pagina={soort}>
      <PaginaKop
        kruimels={[...basisKruimels(wg), { label: "Artefacten", href: projectPad(wg.id, "artefacten") }, { label: ARTEFACT_LABEL[soort] }]}
        titel={kaart.titel}
        sub={kaart.omschrijving}
        meta={<>
          {kaart.status && <StatusLabel toon={kaart.status.toon}>{kaart.status.tekst}</StatusLabel>}
          {kaart.status && kaart.versie && <Stip />}
          {kaart.versie && <span>{kaart.versie}</span>}
          {(kaart.status || kaart.versie) && <Stip />}
          <span>Zelfstandig analyseproduct</span>
        </>}
        acties={bespreek(wg, soort)}
      />
      {soort === "dossier" && <DossierTabs deel={isDossierDeel(deel) ? deel : "overzicht"} />}
      {soort === "annotaties" && <Annotaties />}
      {soort === "begrippen" && <Begrippenkader deel={deel === "samenhang" || deel === "markeringen" ? deel : "lijst"} />}
      {soort === "regels" && <Regelkader deel={deel === "samenhang" || deel === "markeringen" ? deel : "lijst"} />}
      {soort === "open-punten" && <OpenPuntenLijst werkgebiedId={wg.id} naam={wg.naam} />}
      {soort === "scenarios" && <ScenarioLijst werkgebiedId={wg.id} wg={wg} onGewijzigd={() => void laad()} />}
    </div>
  );
}

function Relaties({ soort }: { soort: ArtefactSoort }) {
  const { wg } = useWerkgebied();
  const andere = ARTEFACT_SOORTEN.filter((s) => s !== soort);
  return (
    <Kaart titel="Samenhang">
      <ul className="space-y-1">
        {andere.map((s) => (
          <li key={s}>
            <Link href={artefactPad(wg.id, s)} className="focus-ring block rounded-md px-2 py-1.5 text-sm text-lint hover:bg-surface">
              {ARTEFACT_LABEL[s]}
            </Link>
          </li>
        ))}
      </ul>
    </Kaart>
  );
}

/** Het analysedossier in tabs (G4, plan methode-gaten fase 3): het dossier zelf als *Overzicht*, de herleiding, en
 *  de toets (G5). Welke tabs er zijn, staat in `DOSSIER_TABS`; hetzelfde patroon als het begrippenkader. */
function DossierTabs({ deel }: { deel: DossierDeel }) {
  const { wg } = useWerkgebied();
  return (
    <>
      <TabLinks label="Analysedossier" actief={deel}
        tabs={DOSSIER_TABS.map((t) => ({ ...t, href: artefactPad(wg.id, "dossier", { deel: t.key }) }))} />
      {deel === "herleiding" ? <Herleiding werkgebiedId={wg.id} />
        : deel === "toets" ? <Toets werkgebiedId={wg.id} /> : <Dossier />}
    </>
  );
}

function Dossier() {
  const { wg, muteer, meldOnbewaard } = useWerkgebied();
  // Met `?bewerk=1` staat het formulier meteen open (een directe link; de kop verwijst gewoon naar het dossier).
  const zoek = useSearchParams();
  const router = useRouter();
  const [bewerken, setBewerken] = useState(() => zoek.get("bewerk") === "1");
  // Elk gegeven bewerk je op de plek waar het staat: het dossier op de kaart *Analyseopdracht*, peildatum en status
  // op de kaart *Versie*. Eén tegelijk.
  const [versieBewerken, setVersieBewerken] = useState(false);
  const bewaar = (sluit: () => void) => async (w: Parameters<React.ComponentProps<typeof GegevensFormulier>["onBewaar"]>[0]) => {
    if (await muteer((r) => wijzigWerkgebied(wg.id, { ...w, verwachte_revisie: r }), { gelukt: "Opgeslagen." })) sluit();
  };
  useEffect(() => {
    if (zoek.get("bewerk") === "1") router.replace(artefactPad(wg.id, "dossier"), { scroll: false });
  }, [zoek, router, wg.id]);
  return (
    <SplitDetail
      hoofd={<>
        {/* In de volgorde van de methode: eerst de startactiviteiten a–c (aanleiding, context, doel, projecttypologie,
            activiteiten), dan activiteit 1 (de analyseopdracht en de deelvragen). Elk gegeven staat op één plek. */}
        <StartActiviteiten />
        <Kaart titel="Analyseopdracht" acties={!bewerken && !versieBewerken
          && <BewerkKnop wat="Analyseopdracht" onClick={() => setBewerken(true)} />}>
          {bewerken ? (
            <GegevensFormulier wg={wg} onSluit={() => setBewerken(false)} onOnbewaard={meldOnbewaard("analyseopdracht")}
              onBewaar={bewaar(() => setBewerken(false))} />
          ) : (
          <Regels className="text-sm" data-dossier>
            <Regel naam="Naam" data-dossier-veld="naam">{wg.naam}</Regel>
            {ANALYSEOPDRACHT_VELDEN.map(({ veld, label }) => (
              <Regel key={veld} naam={label} data-dossier-veld={veld}>
                {dossierGevuld(wg, veld)
                  ? <DossierWaarde wg={wg} veld={veld} />
                  : <span className="text-muted">{`Nog geen ${label.toLowerCase()}. Lex vult het aan in het gesprek.`}</span>}
              </Regel>
            ))}
            <Regel naam="Thema" data-dossier-veld="thema">
              {wg.thema ? (wg.thema_label || themaLabel(wg.thema) || wg.thema) : <LeegWaarde>Nog geen thema.</LeegWaarde>}
            </Regel>
            {/* Het zoekbereik en de regelingen uit de bronselectie; het zoekbereik pas je aan via Lex (*Vul de regelingen
                aan*): zoeken in de graaf hoort bij het gesprek. */}
            <Regel naam="Regelingen" data-dossier-veld="regelingen">
              <DossierRegelingen wg={wg} leeg="Nog geen regelingen. Lex vult ze aan in het gesprek." />
            </Regel>
          </Regels>
          )}
        </Kaart>
        {/* `Deelvragen` draagt zijn eigen kop, telling en de voorstellen van Lex. */}
        <Kaart><Deelvragen wg={wg} muteer={muteer} onOnbewaard={meldOnbewaard("deelvragen")} /></Kaart>
      </>}
      zij={<>
        <Kaart titel="Versie" acties={!versieBewerken && !bewerken
          && <BewerkKnop wat="Peildatum en status" onClick={() => setVersieBewerken(true)} />}>
          {versieBewerken ? (
            <GegevensFormulier wg={wg} deel="versie" onSluit={() => setVersieBewerken(false)} onOnbewaard={meldOnbewaard("versie")}
              onBewaar={bewaar(() => setVersieBewerken(false))} />
          ) : (
          // De kop van deze pagina toont de revisie en hoe vol het dossier is, niet de status, de peildatum of wanneer het
          // werkgebied wijzigde: die staan hier, waar je ze ook wijzigt. De revisie niet twee keer (9 dec 2026).
          <Regels className="text-sm" data-versie>
            <Regel naam="Status">{STATUS_LABEL[wg.status]}</Regel>
            <Regel naam="Peildatum" data-versie-peildatum>
              {wg.peildatum && !wg.peildatum_standaard
                ? datumNl(wg.peildatum)
                : <span className="text-muted">{wg.peildatum ? `${datumNl(wg.peildatum)}, de aanmaakdatum` : "de aanmaakdatum"}</span>}
            </Regel>
            <Regel naam="Gewijzigd">{datum(wg.gewijzigd)}</Regel>
          </Regels>
          )}
        </Kaart>
        <Relaties soort="dossier" />
      </>}
    />
  );
}

/** Het artefact JAS-annotaties (plan annotaties-en-begrippen-scheiden A3): het annotatieoverzicht van `/annotaties`, met
 *  dit werkgebied vast. Een kaart opent de annotatiepagina; wat nog niet geannoteerd is, vraag je Lex. Begrippen maken
 *  gebeurt in het begrippenkader (*Nog zonder begrip*), niet hier. */
function Annotaties() {
  const { wg } = useWerkgebied();
  const [weergave, setWeergave] = useState<Weergave>("alle");
  // Opnieuw ophalen bij elke nieuwe revisie: een andere selectie is een ander overzicht.
  return <AnnotatieOverzicht key={wg.revisie} werkgebiedId={wg.id} weergave={weergave} onWeergave={setWeergave} />;
}

function Begrippenkader({ deel }: { deel: "lijst" | "markeringen" | "samenhang" }) {
  const { wg, muteer } = useWerkgebied();
  const router = useRouter();
  const voor = useSearchParams().get("voor");
  return (
    <>
      <TabLinks label="Begrippenkader" actief={deel} tabs={[
        { key: "lijst", label: "Begrippen", href: artefactPad(wg.id, "begrippen") },
        { key: "markeringen", label: "Markeringen", href: artefactPad(wg.id, "begrippen", { deel: "markeringen" }) },
        { key: "samenhang", label: "Samenhang", href: artefactPad(wg.id, "begrippen", { deel: "samenhang" }) },
      ]} />
      {deel === "samenhang"
        ? <SamenhangTab wg={wg} muteer={muteer} onKiesBegrip={(b) => router.push(begripPad(wg.id, b))} />
        : <BegrippenKader id={wg.id} deel={deel} voor={deel === "markeringen" ? voor : null} />}
    </>
  );
}

/** De afleidingsregels in drie tabs, zoals het begrippenkader (vraag gebruiker 17 dec 2026): de regels, de
 *  afleidingsregel-markeringen zonder regel, en de samenhang (de keten). */
function Regelkader({ deel }: { deel: "lijst" | "markeringen" | "samenhang" }) {
  const { wg } = useWerkgebied();
  return (
    <>
      <TabLinks label="Afleidingsregels" actief={deel} tabs={[
        { key: "lijst", label: "Regels", href: artefactPad(wg.id, "regels") },
        { key: "markeringen", label: "Markeringen", href: artefactPad(wg.id, "regels", { deel: "markeringen" }) },
        { key: "samenhang", label: "Samenhang", href: artefactPad(wg.id, "regels", { deel: "samenhang" }) },
      ]} />
      {deel === "markeringen" ? <RegelMarkeringen werkgebiedId={wg.id} /> : <RegelKeten werkgebiedId={wg.id} deel={deel} />}
    </>
  );
}

/** Eén deelvraag op een eigen pagina (mock-up v4, `questionPage`): de vraag, haar stand, de voorstellen van
 *  Lex die haar vervangen, haar bronnen en begrippen, en wat Lex erbij vond – dezelfde inhoud als het paneel
 *  naast het gesprek. */
export function DeelvraagPagina({ deelvraagId }: { deelvraagId: string }) {
  const { wg, laad } = useWerkgebied();
  const router = useRouter();
  const { actief } = splits(wg.deelvragen);
  const nr = actief.findIndex((d) => d.id === deelvraagId);
  const d = wg.deelvragen?.find((x) => x.id === deelvraagId);
  return (
    <div data-deelvraag-pagina={deelvraagId}>
      <PaginaKop
        kruimels={[...basisKruimels(wg), { label: nr >= 0 ? `Deelvraag ${nr + 1}` : "Deelvraag" }]}
        titel={d?.vraag ?? "Deelvraag"}
        sub="De deelvraag, haar bronnen en wat Lex erbij voorstelt."
        acties={d && (
          <VraagLexKnop primair onderwerp={{ soort: "deelvraag", werkgebied_id: wg.id, id: d.id, label: d.vraag }}
            naam={`Bespreek deze deelvraag met Lex`} />
        )}
      />
      {/* Het idioom van de mock-up (spoor L): links de deelvraag met haar bronnen en de voorstellen van Lex, rechts
          waar ze bij hoort – het werkgebied en de andere deelvragen. */}
      <SplitDetail
        hoofd={(
          <DeelvraagPaneel key={deelvraagId} werkgebiedId={wg.id} deelvraagId={deelvraagId} opPagina
            onGewijzigd={() => void laad()}
            onKies={(o) => router.push(`${projectPad(wg.id)}/deelvragen/${encodeURIComponent(o.id)}`)} />
        )}
        zij={<>
          <Kaart titel="Analysevraag" meer={{ href: projectPad(wg.id), label: "Werkgebied" }}>
            <p className="text-sm text-ink">{wg.analysevraag.trim() || <LeegWaarde>Nog geen analysevraag.</LeegWaarde>}</p>
          </Kaart>
          {actief.length > 1 && (
            <Kaart titel="Andere deelvragen" telling={actief.length - 1}>
              <ObjectRijen label="Andere deelvragen">
                {actief.map((x, i) => x.id === deelvraagId ? null : (
                  <ObjectRij key={x.id} href={deelvraagPad(wg.id, x.id)} voor={`${i + 1}.`} titel={x.vraag}
                    sub={aantal(x.bronnen.length, "bron", "bronnen")} />
                ))}
              </ObjectRijen>
            </Kaart>
          )}
        </>}
      />
    </div>
  );
}

export function HistoriePagina() {
  const { wg } = useWerkgebied();
  return (
    <div data-historie-pagina>
      <ProjectKop tab="historie" />
      <Kaart titel="Historie"
        toelichting="Wie wat deed in dit werkgebied: bronnen, deelvragen, begrippen en besluiten, nieuwste eerst.">
        <HistorieTab key={wg.revisie} id={wg.id} bronnen={wg.bronnen} />
      </Kaart>
    </div>
  );
}

/** De bepalingen die Lex vond (fase A), om rond te kijken; kiezen gaat per deelvraag, in de bronselectie. */
export function BronVoorstellenPagina() {
  const { wg } = useWerkgebied();
  const labels = useMemo(() => new Map(wg.bronnen.map((b) => [b.bron_iri, b.label || b.bron_iri])), [wg.bronnen]);
  return (
    <div data-bronvoorstellen-pagina>
      <PaginaKop
        kruimels={[...basisKruimels(wg), { label: "Bronnen", href: projectPad(wg.id, "bronnen") }, { label: "Voorstellen van Lex" }]}
        titel="Bepalingen voorgesteld door Lex"
        sub="Wat Lex vond bij de laatste zoekopdracht, met het bewijs. Kiezen doe je per deelvraag, in de bronselectie."
        acties={bespreek(wg, "bronselectie")} />
      <Kaart><BronKandidaten id={wg.id} labels={labels} /></Kaart>
      <p className="mt-3 text-xs text-muted">
        {ROL_LABEL.analyseren}: telt mee in de werkvoorraad · {ROL_LABEL.context}: ondersteunt de analyse.
      </p>
    </div>
  );
}
