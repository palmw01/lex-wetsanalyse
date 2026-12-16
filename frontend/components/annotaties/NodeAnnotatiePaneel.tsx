"use client";

import { useRouter } from "next/navigation";

import { aantal } from "@/lib/aantal";
import { LaadStand } from "@/components/ui/LaadStand";
import { ARTEFACT_SOORT_LABEL } from "@/lib/artefact";
import Link from "next/link";
import { useSession } from "next-auth/react";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { DekkingOverzicht } from "@/components/annotaties/DekkingOverzicht";
import { PrullenbakBlok } from "@/components/annotaties/Prullenbak";
import type { PrullenbakInhoud } from "@/lib/annotatiePrullenbak";
import { BegripRegel, useDekkingPerElement } from "@/components/annotaties/BegripRegel";
import { DiagramTab } from "@/components/annotaties/DiagramTab";
import { SluitendLabel } from "@/components/annotaties/SluitendLabel";
import { useSluitendheid } from "@/lib/useSluitendheid";
import { ImplicietePartijen, RelatieBlok, type RelatieBediening } from "@/components/annotaties/Relaties";
import { ongedektPerBron } from "@/lib/dekking";
import { RevisieHistorie } from "@/components/annotaties/RevisieHistorie";
import { Dialog, type DialogVariant } from "@/components/ui/Dialog";
import { Melding } from "@/components/ui/Melding";
import { PaneelKop } from "@/components/ui/PaneelKop";
import { VersieKiezer } from "@/components/ui/VersieKiezer";
import { StandMelding } from "@/components/ui/StandMelding";
import { AnnotatieKop, ArtefactInhoud } from "@/components/werkplek/ArtefactInhoud";
import { foutTekst } from "@/lib/api";
import {
  apiOpslag, bepalingRevisies, dragerRevisies, momentopnameOpslag, nodeLink, nogNietInWerking, segmentLabel, verwachteRevisies, weergaveVersie,
  type NodeDoel, type NodeImpliciet, type NodeOpslag, type NodeRelatie, type NodeWeergave, type RelatieInvoer,
} from "@/lib/annotatieNode";
import {
  beslissingNaarNode, documentVanNode, nodeAnkersUitSelectie, nodeBronVan, nogOngedekt, ongedektVanNode, tekstVanAnkers,
} from "@/lib/annotatieNodeAdapter";
import type { ReeksNavigatie } from "@/lib/reeks";
import { groeneVoorstellen } from "@/lib/annotatie";
import { metSpoor } from "@/lib/uiSpoor";
import { samenhangBeschikbaar } from "@/lib/samenhang";
import type { KnoopData } from "@/lib/graaf/model";
import type { Anker, ArtefactVersie, BeslissingInvoer } from "@/lib/types";
import { NOG_NIET_IN_WERKING, annotatieKopTekst, vindplaatsTekst } from "@/lib/herkomst";
import { bronPad } from "@/lib/werkgebiedPaden";
import { OverDezeBepaling } from "@/components/werkplek/BepalingFeiten";
import { useOpenBron } from "@/components/werkplek/ContextPaneel";
import type { GraafOpties } from "@/components/graaf/useGraafStand";
import { BronGraaf, WEERGAVE_TABS, WeergaveBalk, useBronGraaf, type Weergave } from "@/components/wettekst/BronGraaf";
import { CENTRALE_KLASSEN } from "@/lib/jasRelaties";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { MenuOpnemen, OpnemenVenster } from "@/components/werkgebieden/OpnemenInWerkgebied";
import { useBijWissel } from "@/lib/useBijWissel";
import type { Onderwerp } from "@/lib/vraagLex";
import { StandLabel } from "@/components/ui/Lijst";
import type { Stand } from "@/lib/status";

// sigma zit in `GraafTekenaar`, dat `Graaf` zelf lui laadt: pas als de tab opengaat.
/** Tekst | Graaf | Diagram: de graaf alleen met een kennisgraaf (of de eigen graafbron van een opslag, zoals in de
 *  rondleiding), het diagram (deelactiviteit 2c) alleen met een opslag die het kent (niet bij een oude versie). */
export type PaneelTab = Weergave | "diagram";

/** Een annotatie op een bronnode (contract 2), in het vertrouwde annotatiepaneel.
 *
 *  Dit component bezit alleen de v2-kant: de weergave ophalen, de handelingen naar
 *  `/api/annotatie/v2/**` sturen en daarna opnieuw laden. Wat je ziet – wettekst, reviewkaarten,
 *  selectiepopover, sneltoetsen, export en afronden – is `ArtefactInhoud`, dezelfde inhoud als bij
 *  een artikeldocument. De vertaling tussen beide staat in `lib/annotatieNodeAdapter.ts`.
 *
 *  Met `onSluit` staat hij in dezelfde `Dialog`-schil als `ArtefactPaneel` (werkplek); zonder is
 *  het de kale inhoud voor een eigen pagina. */
export function NodeAnnotatiePaneel({ doel, extraDoelen, graaf, onWisselDoel, onSluit, onVerberg, variant = "side", beginTab = "tekst", reeks, beginElement, opslag: basisOpslag = apiOpslag, onBeslist, gevraagdeTab, werkgebiedId }: {
  doel: NodeDoel; onSluit?: () => void; variant?: DialogVariant;
  /** Het werkgebied van het gesprek: daar legt *Niet in deze tekst* in de tab Diagram het open punt vast. */
  werkgebiedId?: string | null;
  /** De laatste laag van Escape: het paneel verbergen zonder de tab te sluiten (het bronvenster, PR 3b). */
  onVerberg?: () => void;
  /** Andere bepalingen of delen die de graaf meeopent (wat een antwoord noemt). Tekst en annotatie
   *  blijven over `doel`. */
  extraDoelen?: NodeDoel[];
  /** Met welk bereik de graaf opent en wat de nadruk krijgt (`GraafOpties`). */
  graaf?: GraafOpties;
  /** Het paneel op een ander artikel openen, vanuit een knoop in de graaf die niet bij `doel` hoort;
   *  `graaf` draagt het bereik van nu (en een actuele kennisgraaf) naar het nieuwe paneel. */
  onWisselDoel?: (doel: NodeDoel, graaf: GraafOpties) => void;
  beginTab?: PaneelTab;
  /** Dit lid hoort bij een reeks: bladeren naar het vorige of volgende lid. Beoordelen, afronden en
   *  verwijderen blijven per lid – het paneel toont nooit meer lagen dan het ene lid. */
  reeks?: ReeksNavigatie & { onGa: (doel: NodeDoel) => void };
  /** Het element dat bij openen gekozen is (een passage van een begrip terugvinden). */
  beginElement?: string;
  /** Waar de weergave vandaan komt; standaard de api. De rondleiding geeft haar voorbeeld mee. */
  opslag?: NodeOpslag;
  /** Na elke geslaagde beslissing op een kaart, met het soort beslissing. */
  onBeslist?: (type: BeslissingInvoer["type"]) => void;
  /** De tab die van buiten gevraagd wordt (de rondleiding wijst per stap Tekst, Diagram of Graaf aan). Een nieuwe waarde
   *  kiest die tab; daarna kiest de gebruiker weer zelf. */
  gevraagdeTab?: PaneelTab;
}) {
  // De versiekiezer: `undefined` zolang hij nog kiest, `null` voor *Nu*, anders de versie die het paneel alleen-lezend
  // toont. De opname komt binnen via dezelfde opslag-haak als de rondleiding (`momentopnameOpslag`).
  const { opname, setOpname, opslag } = useVersie(doel, basisOpslag);
  const { tab, kiesTab, diagramGezien } = usePaneelTab(gevraagdeTab, beginTab);
  const samenhang = useSamenhang(basisOpslag);
  const [view, setView] = useState<NodeWeergave>();
  // De graaf van het venster (`useBronGraaf`): één *Vergroten*, en Escape laag voor laag.
  const bronGraaf = useBronGraaf(bronGraafOpties({ doel, extraDoelen, graaf, aan: samenhang && !!view, tab, claim: !!onSluit,
    bron: basisOpslag.graaf }));
  const [afrondVraag, setAfrondVraag] = useState(false);
  const graafStand = bronGraaf.stand;
  const [laadFout, setLaadFout] = useState("");
  const [actiefId, setActiefId] = useState<string | undefined>(beginElement);
  const [melding, setMelding] = useState("");
  // Een fout van afronden of verwijderen op de tab Graaf (op de tab Tekst landt hij in de inhoud).
  const [kopFout, setKopFout] = useState<string | null>(null);
  const { data: sessie } = useSession();
  const openBron = useOpenBron();
  const router = useRouter();
  const gebruiker = useridVan(sessie);

  const laad = useCallback(async () => {
    if (opname === undefined) return;       // de kiezer kiest nog: geen knoppen op wat een oude versie blijkt
    setLaadFout("");
    try { setView(await opslag.weergave(doel)); }
    catch (e) { setLaadFout(foutTekst(e, "De annotatie is niet geladen.")); }
  }, [doel, opslag, opname]);
  useEffect(() => {
    // Een externe API-request initialiseren; dezelfde laadactie dient ook de retryknop.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
  }, [laad]);

  const nb = useMemo(() => (view ? nodeBronVan(view) : undefined), [view]);
  const doc = useMemo(() => (view && nb ? documentVanNode(view, nb) : undefined), [view, nb]);
  const ongedekt = useMemo(
    () => (view && nb && doc ? nogOngedekt(ongedektVanNode(view, nb), doc.elementen, nb.bron) : []),
    [view, nb, doc],
  );
  const dekkingPerKnoop = useMemo(() => ongedektPerBron(ongedekt), [ongedekt]);
  // A5: waar elke markering in het werkgebied landt; opnieuw bij elke nieuwe revisie (een besluit, een markering).
  const dekkingPer = useDekkingPerElement(opname ? null : werkgebiedId, view ? weergaveVersie(view) : "");

  /** Elke mutatie: versturen, daarna altijd opnieuw laden – ook na een fout, want een 412 betekent
   *  juist dat de stand in beeld niet meer klopt. De fout gaat dóór naar `ArtefactInhoud`, die hem
   *  bij de kaart toont. */
  async function muteer<T>(handeling: () => Promise<T>): Promise<T> {
    try {
      return await handeling();
    } finally {
      await laad();
      // De graaf toont dezelfde markeringen; hij haalt ze opnieuw op zodra hij weer in beeld is.
      graafStand.ververs();
    }
  }

  async function beslissing(elementId: string, req: BeslissingInvoer) {
    if (!view || !nb || !doc) return;
    const huidig = doc.elementen.find((e) => e.id === elementId);
    await metSpoor("review_beslissing", () => muteer(() => opslag.beslis(elementId, {
      ...beslissingNaarNode(req, nb, huidig),
      snapshot_id: view.snapshot_id, verwachte_revisies: verwachteRevisies(view),
    })));
    setMelding("Wijziging opgeslagen.");
    onBeslist?.(req.type);
  }

  /** *Akkoord met de groene*: per laag één bulk, dus één revisie per laag en alles of niets per laag. */
  async function akkoordGroen() {
    if (!view) return;
    const groen = groeneVoorstellen(view.elementen);
    await muteer(async () => {
      for (const laag of view.lagen.filter((l) => l.status === "in_review")) {
        const besluiten = groen.filter((e) => e.laag_id === laag.id)
          .map((e) => ({ element_id: e.id, type: "approve" as const }));
        if (besluiten.length) await opslag.beslisLaag(laag.id, { verwachte_revisie: laag.revisie, snapshot_id: view.snapshot_id, besluiten });
      }
    });
    setMelding(`${aantal(groen.length, "voorstel", "voorstellen")} akkoord.`);
  }

  async function eigenMarkering(invoer: { klasse: string; toelichting: string; anker: Anker }) {
    if (!view || !nb) return;
    const ankers = nodeAnkersUitSelectie(nb, invoer.anker.start, invoer.anker.eind);
    if (!ankers.length) throw new Error("Deze selectie bevat geen wettekst om te markeren.");
    const uit = await muteer(() => opslag.markeer({
      doel: { bron_iri: view.doel.bron_iri }, snapshot_id: view.snapshot_id,
      verwachte_revisies: verwachteRevisies(view),
      element: { klasse: invoer.klasse, toelichting: invoer.toelichting, tekst: tekstVanAnkers(ankers), ankers },
    }));
    const nieuw = uit?.element?.id;
    if (nieuw) setActiefId(nieuw);
    setMelding(`Gemarkeerd als ${invoer.klasse}.`);
  }

  async function wisEigenMarkering(elementId: string) {
    if (!view) return;
    const el = view.elementen.find((e) => e.id === elementId);
    const revisie = view.lagen.find((l) => l.bron_iri === el?.eigenaar_iri)?.revisie ?? 0;
    await muteer(() => opslag.wis(elementId, revisie));
    setActiefId((huidig) => (huidig === elementId ? undefined : huidig));
    setMelding("Markering gewist.");
  }

  /** Afronden geldt voor de bepaling in beeld, dus voor elke laag daarin. Eén voor één: de api
   *  toetst per laag of alles beoordeeld is, en een weigering noemt dan de laag waar het zit. */
  async function status(nieuw: "geaccordeerd" | "in_review") {
    if (!view) return;
    if (nieuw === "geaccordeerd" && diagramMogelijk && !diagramGezien
      && view.elementen.some((e) => CENTRALE_KLASSEN.includes(e.klasse ?? "") && e.lifecycle !== "rejected")) {
      // Nog niet afronden: eerst het diagram, waar je de samenhang nog kunt aanvullen. Na een afgeronde laag kan dat niet meer.
      kiesTab("diagram");
      setAfrondVraag(true);
      setMelding("Bekijk eerst de samenhang in het diagram; rond daarna af.");
      return;
    }
    try {
      for (const laag of view.lagen.filter((l) => l.status !== nieuw)) {
        await opslag.status(laag.id, { status: nieuw, verwachte_revisie: laag.revisie });
      }
    } finally {
      await laad();
      graafStand.ververs();
    }
    if (nieuw === "geaccordeerd") setAfrondVraag(false);
    setMelding(nieuw === "geaccordeerd" ? "Annotatie afgerond." : "Annotatie heropend.");
  }

  /** De bepaling in beeld, met alles eronder: één handeling, één transactie in de api. Daarna
   *  opnieuw laden – het paneel toont dan dat de annotatie verwijderd is, en een 412 (iemand wijzigde
   *  intussen iets) laat de actuele stand zien in plaats van blind te verwijderen. */
  async function verwijder() {
    if (!view) return;
    const uit = await metSpoor("annotatie_verwijderen", () => muteer(() => opslag.verwijder({
      bron_iri: view.doel.bron_iri, snapshot_id: view.snapshot_id, verwachte_revisies: verwachteRevisies(view),
    })));
    setActiefId(undefined);
    setMelding(uit?.graaf === "volgt"
      ? "Annotatie verwijderd en in de prullenbak gezet. De kennisgraaf volgt binnen een minuut."
      : "Annotatie verwijderd en in de prullenbak gezet.");
  }

  /** Wat verwijderen kost, voor de bevestiging; zonder opslag die het kent (de rondleiding) een bevestiging zonder telling. */
  const verwijderImpact = impactVan(view, opslag);

  /** Terugzetten uit de prullenbak; daarna opnieuw laden. Een 409 (intussen een nieuwe annotatie) blijft een melding. */
  async function terugzetten(id: string) {
    await metSpoor("annotatie_terugzetten", () => muteer(() => opslag.terugzetten!(id)));
    graafStand.ververs();
    setMelding("Annotatie teruggezet uit de prullenbak.");
  }

  // --- Relaties en impliciete partijen (ADR-011). De revisie is die van de dragerlaag; ligt die niet in beeld, dan
  // geeft de api een 412 en leest `muteer` de weergave opnieuw.
  const laagOpen = (laagId?: string) => view?.lagen.find((l) => l.id === laagId)?.status !== "geaccordeerd";
  const relatieBediening = relatieBedieningVan(opname ? undefined : view, opslag, muteer, setMelding);

  async function maakImpliciet(invoer: { label: string; toelichting: string }) {
    if (!view || !opslag.maakImpliciet) return;
    await muteer(() => opslag.maakImpliciet!({ doel: { bron_iri: view.doel.bron_iri }, snapshot_id: view.snapshot_id,
      ...invoer, verwachte_revisies: bepalingRevisies(view) }));
    setMelding(`Impliciete partij ${invoer.label} toegevoegd.`);
  }
  async function wisImpliciet(p: NodeImpliciet) {
    if (!view || !opslag.wisImpliciet) return;
    await muteer(() => opslag.wisImpliciet!(p.id, { verwachte_revisies: dragerRevisies(view, p) }));
    setMelding(`Impliciete partij ${p.label} gewist.`);
  }

  /** Van graaf naar tekst: dezelfde markering blijft gekozen; bij een bron scrollt de tekst naar het lid. */
  function openTekst(knoop: KnoopData) {
    kiesTab("tekst");
    if (knoop.element_id) { setActiefId(knoop.element_id); return; }
    if (knoop.lid) requestAnimationFrame(() => document.querySelector(`[data-artefact] [data-lid="${CSS.escape(knoop.lid)}"]`)
      ?.scrollIntoView({ block: "center" }));
  }
  /** *Vraag Lex* (ontdubbelen PR 5): een markering als onderwerp, anders de bepaling van de knoop. De knop is overal
   *  `VraagLexKnop`; in de werkplek zet hij het onderwerp boven het invoerveld, daarbuiten opent hij het gesprek (een
   *  markering heeft daar geen weg, en dan geen knop). */
  function vraagOverElement(id?: string): Onderwerp | undefined {
    const el = view?.elementen.find((e) => e.id === id);
    return el && view ? { soort: "markering", element: el, view } : undefined;
  }
  function vraagOverKnoop(knoop: KnoopData): Onderwerp | undefined {
    if (knoop.element_id) return vraagOverElement(knoop.element_id);
    return knoop.id.startsWith("urn:bwb:") ? { soort: "bepaling", bron_iri: knoop.id, label: knoop.naam } : undefined;
  }
  // *Over deze bepaling* onder de wettekst (melding gebruiker 23 nov 2026): dezelfde metadata als in het bronvenster. Een
  // verwijzing opent in de werkplek als tab (`useOpenBron`), daarbuiten op de bronpagina. Niet bij een oude versie (die
  // toont de stand van toen) en niet in de rondleiding.
  const openVerwijzing = (v: { iri: string; label: string }) => (openBron
    ? openBron({ soort: "bron", bron_iri: v.iri, titel: vindplaatsTekst(v) }) : router.push(bronPad(v.iri)));
  const graafFeiten = basisOpslag.levend && !opname && <OverDezeBepaling bronIri={doel.bron_iri} onOpen={openVerwijzing} />;
  // Op de eigen pagina is het de blauwe *Bespreek met Lex*, zoals op elke detailpagina (9 dec 2026); naast het gesprek
  // de kleine *Vraag Lex* van elk paneel.
  const kopVraag = view && !opname && <KopVraag view={view} doel={doel} primair={!onSluit} />;
  // *Opnemen in werkgebied…* in het menu ⋯, op de eigen pagina (9 dec 2026: geen losse knop boven de kop).
  const kopOpnemen = !onSluit && basisOpslag.levend && !opname ? doel.bron_iri : undefined;
  const { diagramMogelijk, toonGraaf, tabLijst, toonTabs, actief, opTekst, bewerkbaar, magImpliciet } =
    paneelStand({ view, opname, opslag, samenhang, tab, laagOpen });
  // De maat per bepaling naast de status (skill relaties.md §De maat per bepaling), alleen waar het diagram kan.
  const sluitendheid = useSluitendheid(view?.doel.bron_iri ?? "", view ? weergaveVersie(view) : "",
    !!view && diagramMogelijk && opslag.levend && !opname && view.lagen.length > 0);
  const kopStatus = sluitendheid && <SluitendLabel s={sluitendheid} />;
  // Tekst | Graaf | Diagram staat in de balk van de ene paneelkop (`PaneelKop.balk`), op elke tab.
  const tabs = toonTabs && <WeergaveBalk<PaneelTab> weergave={actief} onKies={kiesTab} tabs={tabLijst} />;

  // Bladeren door de reeks gaat met ‹ › in de balk; Lex heeft geen sneltoetsen (besluit 26 okt 2026).
  const label = labelVan(view, doel);
  const reeksBalk = (reeks || doel.versie) && <ReeksEnVersie reeks={reeks} label={label || ""} versie={doel.versie} opname={opname}
    onKies={(v) => { setActiefId(undefined); setOpname(v); }} />;

  const pagina = onSluit && basisOpslag.levend ? paginaVan(view, doel) : undefined;
  const inhoud = !view || !nb || !doc ? (
    <LaadPaneel titel={label || "Laden…"} onder={reeksBalk} fout={laadFout} onOpnieuw={() => void laad()}
      opnemen={!onSluit && basisOpslag.levend && !opname ? doel.bron_iri : undefined} />
  ) : (
    <div data-artefact-schil className="flex min-h-0 flex-1 flex-col">
      <p className="sr-only" aria-live="polite">{melding}</p>
      {/* Eén kop voor beide tabs: op de tab Tekst draagt de inhoud hem (met de acties), op de graaf het paneel. */}
      {!opTekst && (
        <GraafKopBlok fout={kopFout}>
          <AnnotatieKop doc={doc} opschrift={annotatieKopTekst(nb.info, doc)} pagina={pagina} opPagina={!onSluit} opnemen={kopOpnemen} onder={reeksBalk} balk={tabs} vraag={kopVraag}
            extraStatus={kopStatus}
            onStatus={bewerkbaar ? status : undefined}
            onVerwijder={bewerkbaar ? verwijder : undefined} verwijderImpact={verwijderImpact} onFout={setKopFout} />
        </GraafKopBlok>
      )}
      {toonGraaf && (
        <BronGraaf graaf={bronGraaf} zichtbaar={tab === "graaf"} pagina={!onSluit}
          herkomst={(doel as NodeDoel & { herkomst?: string }).herkomst} actiefElementId={actiefId}
          weergave={view} dekking={dekkingPerKnoop} onKiesElement={setActiefId} onOpenTekst={openTekst}
          onWisselArtikel={onWisselDoel}
          vraagOnderwerp={vraagOverKnoop} />
      )}
      {actief === "diagram" && (
        <DiagramWeergave view={view} opslag={opslag} gebruiker={gebruiker} afronden={afrondVraag} werkgebiedId={werkgebiedId}
          bediening={(laagId) => (relatieBediening && laagOpen(laagId) ? relatieBediening : undefined)}
          onMaakImpliciet={magImpliciet ? maakImpliciet : undefined} onWisImpliciet={wisImpliciet}
          onToonInTekst={(id) => { kiesTab("tekst"); setActiefId(id); }} />
      )}
      {opTekst && view.segmenten.some(nogNietInWerking) && <div className="px-4 pt-3"><StandMelding meldingen={[NOG_NIET_IN_WERKING]} /></div>}
      {opTekst && <ArtefactInhoud
        doc={doc}
        info={nb.info}
        plekken={nb.plekken}
        actiefId={actiefId}
        onKies={(id) => setActiefId((huidig) => (id && id === huidig ? undefined : id))}
        onBeslissing={beslissing}
        onAkkoordGroen={opslag.levend ? akkoordGroen : undefined}
        onEigenMarkering={eigenMarkering}
        onWisEigenMarkering={wisEigenMarkering}
        vraagOnderwerp={(el) => vraagOverElement(el.id)}
        kopVraag={kopVraag}
        kopOpnemen={kopOpnemen}
        kopStatus={kopStatus}
        naTekst={graafFeiten}
        onStatus={bewerkbaar ? status : undefined}
        onVerwijder={bewerkbaar ? verwijder : undefined}
        verwijderImpact={verwijderImpact}
        alleenLezen={!!opname}
        onSluiten={onSluit}
        onEscapeEinde={onVerberg}
        pagina={pagina}
        kopOnder={reeksBalk}
        kopBalk={tabs || undefined}
        extra={<NodeExtraBlokken view={view} doel={doel} onKies={setActiefId} historie={opslag.levend} opslag={opslag}
          bewerkbaar={!opname} terugzetten={terugzetten} gebruiker={gebruiker}
          onMaakImpliciet={magImpliciet ? maakImpliciet : undefined} onWisImpliciet={wisImpliciet} />}
        elementExtra={(el) => {
          const node = view.elementen.find((e) => e.id === el.id);
          if (!node) return null;
          // A5: in een werkgebied zegt de kaart waar de markering landt (begrip, of nog zonder begrip).
          const begrip = werkgebiedId && dekkingPer
            ? <BegripRegel werkgebiedId={werkgebiedId} element={dekkingPer.get(el.id)} /> : null;
          const relaties = <RelatieBlok view={view} elementId={el.id} gebruiker={gebruiker}
            bediening={relatieBediening && laagOpen(node.laag_id) ? relatieBediening : undefined} />;
          return begrip ? <div className="space-y-3">{begrip}{relaties}</div> : relaties;
        }}
        ongedekt={ongedekt}
      />}
    </div>
  );

  /** Escape: in de tekst pelt de inhoud hem zelf af; in de graaf doet het venster dat, van binnen naar buiten: lagen dicht
   *  → selectie op → verkleinen → sluiten. (De zoeklijst vangt haar eigen Escape.) Het diagram verbergt meteen. */
  function escape() {
    const weg = onVerberg ?? onSluit!;
    if (tab === "diagram") { weg(); return; }
    if (tab !== "graaf") return;
    if (!bronGraaf.escape({ id: actiefId, wis: () => setActiefId(undefined) })) weg();
  }

  if (!onSluit) return inhoud;
  // `onEscape` is een no-op om dezelfde reden als in `ArtefactPaneel`: de inhoud pelt Escape zelf
  // laag voor laag af.
  return (
    <Dialog label={`Annotatie: ${label || "bepaling"}`} variant={variant}
      onSluit={onSluit} onEscape={view ? escape : undefined}>
      {inhoud}
    </Dialog>
  );
}

/** Relaties leggen, beoordelen, wissen en bevestigen (ADR-011); `undefined` met een opslag die het niet kent. Elke
 *  handeling via `muteer`, dus daarna opnieuw geladen. */
function relatieBedieningVan(view: NodeWeergave | undefined, opslag: NodeOpslag, muteer: <T>(h: () => Promise<T>) => Promise<T>,
  setMelding: (m: string) => void): RelatieBediening | undefined {
  if (!view || !opslag.legRelatie || !opslag.beslisRelatie || !opslag.wisRelatie) return undefined;
  return {
      async leg(invoer: RelatieInvoer) {
        await muteer(() => opslag.legRelatie!({ ...invoer, verwachte_revisies: dragerRevisies(view, invoer) }));
        setMelding("Relatie gelegd.");
      },
      async beslis(r: NodeRelatie, type, comment = "") {
        await muteer(() => opslag.beslisRelatie!(r.id, { type, comment, verwachte_revisies: dragerRevisies(view, r) }));
        setMelding(type === "approve" ? "Relatie akkoord." : type === "reject" ? "Relatie afgewezen." : "Relatie heropend.");
      },
      async wis(r: NodeRelatie) {
        await muteer(() => opslag.wisRelatie!(r.id, { verwachte_revisies: dragerRevisies(view, r) }));
        setMelding("Relatie gewist.");
      },
      async bevestig(r: NodeRelatie) {
        const verwachte_revisies = dragerRevisies(view, r);
        await muteer(() => opslag.bevestigRelatie
          ? opslag.bevestigRelatie(r.id, { verwachte_revisies })
          : opslag.beslisRelatie!(r.id, { type: "approve", comment: "", verwachte_revisies }));
        setMelding("Relatie klopt nog.");
      },
  };
}

/** De versiekiezer: `undefined` zolang hij nog kiest, `null` voor *Nu*, anders de versie die het paneel alleen-lezend toont.
 *  De opname komt binnen via dezelfde opslag-haak als de rondleiding (`momentopnameOpslag`). */
function useVersie(doel: NodeDoel, basisOpslag: NodeOpslag) {
  const [opname, setOpname] = useState<ArtefactVersie | null | undefined>(doel.versie ? undefined : null);
  const opslag = useMemo(() => (opname ? momentopnameOpslag(opname.inhoud.weergave as NodeWeergave) : basisOpslag),
    [opname, basisOpslag]);
  return { opname, setOpname, opslag };
}

/** Is de samenhang (de graaf) er? Een eigen graafbron (de rondleiding) is er altijd; de api zegt zelf of ze hem kent. */
function useSamenhang(basisOpslag: NodeOpslag): boolean {
  const [apiSamenhang, setApiSamenhang] = useState(false);
  useEffect(() => {
    if (basisOpslag.levend && !basisOpslag.graaf) void samenhangBeschikbaar().then(setApiSamenhang);
  }, [basisOpslag]);
  return !!basisOpslag.graaf || apiSamenhang;
}

function labelVan(view: NodeWeergave | undefined, doel: NodeDoel): string | undefined {
  return view?.doel.label || doel.label;
}

/** Zolang de annotatie laadt (of niet laadt): de kop staat er al, met het kruisje op dezelfde plek; anders zit je op een
 *  smal scherm vast achter een paneel dat niet opent. */
/** Zolang de annotatie laadt (of niet laadt), kan de bepaling al in een werkgebied: dat hangt niet van de annotatie af. */
function LaadPaneel({ titel, onder, fout, onOpnieuw, opnemen }: {
  titel: string; onder: ReactNode; fout: string; onOpnieuw: () => void; opnemen?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div data-artefact-schil className="flex min-h-0 flex-1 flex-col">
      <PaneelKop soort={ARTEFACT_SOORT_LABEL.annotatie} titel={titel} onder={onder}
        menu={opnemen ? (sluit) => <MenuOpnemen onKies={() => { sluit(); setOpen(true); }} /> : undefined} />
      {open && opnemen && <OpnemenVenster bronIri={opnemen} titel={titel} onSluit={() => setOpen(false)} />}
      <div className="min-h-0 flex-1 p-5"><LaadStand wat="De annotatie" skelet="tekst" fout={fout} onOpnieuw={onOpnieuw} /></div>
    </div>
  );
}

/** De tab Diagram (deelactiviteit 2c), alleen met een opslag die het diagram kent. */
function DiagramWeergave({ view, opslag, gebruiker, afronden, bediening, onMaakImpliciet, onWisImpliciet, onToonInTekst, werkgebiedId }: {
  view: NodeWeergave; opslag: NodeOpslag; gebruiker?: string; afronden: boolean; werkgebiedId?: string | null;
  bediening: (laagId?: string) => RelatieBediening | undefined;
  onMaakImpliciet?: (invoer: { label: string; toelichting: string }) => Promise<void>; onWisImpliciet: (p: NodeImpliciet) => Promise<void>;
  onToonInTekst: (id: string) => void;
}) {
  if (!opslag.diagrammen) return null;
  return (
    <DiagramTab view={view} haal={opslag.diagrammen} gebruiker={gebruiker} afronden={afronden} bediening={bediening}
      impliciet={{ onMaak: onMaakImpliciet, onWis: opslag.wisImpliciet ? onWisImpliciet : undefined }}
      onToonInTekst={onToonInTekst} werkgebiedId={werkgebiedId} />
  );
}

/** De opties van de graaf van het venster (`useBronGraaf`): één *Vergroten*, en Escape laag voor laag. */
function bronGraafOpties({ doel, extraDoelen, graaf, aan, tab, claim, bron }: {
  doel: NodeDoel; extraDoelen?: NodeDoel[]; graaf?: GraafOpties; aan: boolean; tab: PaneelTab; claim: boolean;
  bron: NodeOpslag["graaf"];
}): Parameters<typeof useBronGraaf>[0] {
  return { doel, samenhang: { extra: extraDoelen ?? [], graaf: graaf ?? {} }, aan, weergave: tab === "graaf" ? "graaf" : "tekst", claim, bron };
}

function useridVan(sessie: ReturnType<typeof useSession>["data"]): string | undefined {
  return sessie?.user?.userid ?? undefined;
}

/** Welke tabs er zijn en wat er mag, uit wat er geladen is. Een oude versie heeft geen graaf en geen diagram (de kaart toont
 *  de stand van nu) en niets om af te ronden of te verwijderen. Een tabrij alleen bij twee of meer tabs (zie `PaneelKop`);
 *  een tab die er (nog) niet is – Graaf zonder kennisgraaf – toont de tekst, niet een leeg paneel. */
function paneelStand({ view, opname, opslag, samenhang, tab, laagOpen }: {
  view?: NodeWeergave; opname: ArtefactVersie | null | undefined; opslag: NodeOpslag; samenhang: boolean; tab: PaneelTab;
  laagOpen: (laagId?: string) => boolean;
}) {
  const nu = !!view && !opname;
  const diagramMogelijk = nu && !!opslag.diagrammen;
  const toonGraaf = samenhang && nu;
  const tabLijst = tabLijstVan(toonGraaf, diagramMogelijk);
  const toonTabs = tabLijst.length > 1;
  const actief: PaneelTab = tabLijst.some((t) => t.key === tab) ? tab : "tekst";
  const eigen = view?.lagen.find((l) => l.bron_iri === view.doel.bron_iri);
  return {
    diagramMogelijk, toonGraaf, tabLijst, toonTabs, actief,
    opTekst: !toonTabs || actief === "tekst",
    // Afronden en verwijderen alleen met een laag in beeld, en niet op een oude versie.
    bewerkbaar: !!view?.lagen.length && !opname,
    magImpliciet: !!opslag.maakImpliciet && !!view && laagOpen(eigen?.id),
  };
}

/** De kop op de tabs Graaf en Diagram (op de tab Tekst draagt de inhoud hem), met de fout van een kopactie eronder. */
function GraafKopBlok({ fout, children }: { fout: string | null; children: ReactNode }) {
  return <>
    {children}
    {fout && <div className="px-4 pt-3"><Melding type="fout" compact>{fout}</Melding></div>}
  </>;
}

/** De tab van het paneel. Afronden vraagt eerst de samenhang (deelactiviteit 2c), één keer per paneel: wie de tab *Diagram*
 *  al bekeek, rondt meteen af. Een gevraagde tab volgt de vraag, tijdens het renderen (geen effect): zo staat de tab er
 *  meteen bij de stap van de rondleiding. */
function usePaneelTab(gevraagdeTab: PaneelTab | undefined, beginTab: PaneelTab) {
  const [tab, setTab] = useState<PaneelTab>(gevraagdeTab ?? beginTab);
  const [diagramGezien, setDiagramGezien] = useState((gevraagdeTab ?? beginTab) === "diagram");
  const kiesTab = useCallback((t: PaneelTab) => {
    setTab(t);
    if (t === "diagram") setDiagramGezien(true);
  }, []);
  useBijWissel([gevraagdeTab] as const, () => {
    if (!gevraagdeTab) return;
    setTab(gevraagdeTab);
    if (gevraagdeTab === "diagram") setDiagramGezien(true);
  });
  return { tab, kiesTab, diagramGezien };
}

function impactVan(view: NodeWeergave | undefined, opslag: NodeOpslag) {
  if (!view || !opslag.verwijderImpact) return undefined;
  return () => opslag.verwijderImpact!({ bron_iri: view.doel.bron_iri, snapshot_id: view.snapshot_id });
}

/** *Vraag Lex* in de kop: over de bepaling, met of zonder annotatie. */
function KopVraag({ view, doel, primair }: { view: NodeWeergave; doel: NodeDoel; primair: boolean }) {
  const label = view.doel.label || doel.label || "";
  return <VraagLexKnop primair={primair} naam={primair ? `Bespreek ${label || "de bepaling"} met Lex` : undefined}
    onderwerp={{ soort: "bepaling", bron_iri: view.doel.bron_iri, label, annotatie: view.lagen.length > 0 }} />;
}

/** Tekst, en Graaf met een kennisgraaf, en Diagram met een opslag die het kent. */
function tabLijstVan(graaf: boolean, diagram: boolean) {
  return [...(graaf ? WEERGAVE_TABS : WEERGAVE_TABS.slice(0, 1)), ...(diagram ? [{ key: "diagram", label: "Diagram" }] : [])];
}

/** *Openen als pagina*: de annotatiepagina van deze bepaling. */
function paginaVan(view: NodeWeergave | undefined, doel: NodeDoel) {
  return view ? nodeLink({ bron_iri: view.doel.bron_iri ?? doel.bron_iri, snapshot_id: doel.snapshot_id }) : undefined;
}

/** De reeksbalk (‹ › naar het buurlid) en de versiekiezer, onder de kop. */
function ReeksEnVersie({ reeks, label, versie, opname, onKies }: {
  reeks?: ReeksNavigatie & { onGa: (doel: NodeDoel) => void }; label: string; versie?: NodeDoel["versie"];
  opname: ArtefactVersie | null | undefined; onKies: (v: ArtefactVersie | null) => void;
}) {
  return <>
    {reeks && <ReeksBalk reeks={reeks} label={label} />}
    {versie && <VersieKiezer versie={versie} gekozen={opname === undefined ? undefined : opname?.id ?? null} onKies={onKies} />}
  </>;
}

/** Onder de reviewlijst: wat alleen een bronnode-annotatie kent, en de impliciete partijen. Op een oude versie alleen
 *  lezen. */
function NodeExtraBlokken({ view, doel, onKies, historie, opslag, bewerkbaar, terugzetten, gebruiker, onMaakImpliciet, onWisImpliciet }: {
  view: NodeWeergave; doel: NodeDoel; onKies: (elementId: string) => void; historie: boolean; opslag: NodeOpslag;
  /** Geen oude versie: terugzetten en impliciete partijen wissen kan. */
  bewerkbaar: boolean; terugzetten: (id: string) => Promise<void>; gebruiker?: string;
  onMaakImpliciet?: (invoer: { label: string; toelichting: string }) => Promise<void>; onWisImpliciet: (p: NodeImpliciet) => Promise<void>;
}) {
  return <>
    <NodeExtra view={view} doel={doel} onKies={onKies} historie={historie}
      prullenbak={bewerkbaar && opslag.terugzetten ? { haalItem: opslag.prullenbakItem, terugzetten } : undefined} />
    <ImplicietePartijen partijen={view.impliciet ?? []} gebruiker={gebruiker}
      onMaak={bewerkbaar ? onMaakImpliciet : undefined}
      onWis={bewerkbaar && opslag.wisImpliciet ? onWisImpliciet : undefined} />
  </>;
}

/** Bovenin het paneel als het lid bij een reeks hoort: waar je bent, en ‹ › naar het buurlid. */
function ReeksBalk({ reeks, label }: { reeks: ReeksNavigatie & { onGa: (doel: NodeDoel) => void }; label: string }) {
  const knop = "focus-ring rounded-knop-xs px-2 py-1 text-xs font-medium text-lint hover:bg-lint/5 disabled:cursor-default disabled:text-faint disabled:hover:bg-transparent";
  return (
    <nav aria-label="Reeks" className="flex shrink-0 items-center gap-2 border-b border-line bg-surface/60 px-4 py-1.5">
      <button type="button" className={knop} disabled={!reeks.vorige} onClick={() => reeks.vorige && reeks.onGa(reeks.vorige)}
        aria-label={reeks.vorige ? `Vorige: ${reeks.vorige.label || "vorig lid"}` : "Vorige"} title="Vorige">‹</button>
      <span className="min-w-0 flex-1 truncate text-center text-xs text-muted">
        {reeks.ouder && <span>{reeks.ouder} · </span>}
        <span className="text-ink">{label.replace(`${reeks.ouder}, `, "")}</span>
        <span> · {reeks.index + 1} van {reeks.totaal}</span>
      </span>
      <button type="button" className={knop} disabled={!reeks.volgende} onClick={() => reeks.volgende && reeks.onGa(reeks.volgende)}
        aria-label={reeks.volgende ? `Volgende: ${reeks.volgende.label || "volgend lid"}` : "Volgende"} title="Volgende">›</button>
    </nav>
  );
}

/** Wat alleen een bronnode-annotatie kent: een gewijzigde bronstand, markeringen die over deze
 *  bepaling heen lopen, en de voortgang per laag als de bepaling er meer dan één draagt. */
function NodeExtra({ view, doel, onKies, historie, prullenbak }: {
  view: NodeWeergave; doel: NodeDoel; onKies: (elementId: string) => void;
  /** De revisiehistorie komt van de api; zonder (de rondleiding) valt er niets op te halen. */
  historie: boolean;
  /** Terugzetten en vergelijken; zonder (de rondleiding, een oude versie) alleen lezen. */
  prullenbak?: { haalItem?: (id: string) => Promise<PrullenbakInhoud>; terugzetten: (id: string) => Promise<void> };
}) {
  const labelVan = (iri: string) => {
    const s = view.segmenten.find((seg) => seg.bron_iri === iri);
    return (s && segmentLabel(s)) || view.doel.label || iri;
  };
  return (
    <>
      {historie && view.lagen.length > 0 && <RevisieHistorie lagen={view.lagen} labelVan={labelVan} elementen={view.elementen} onKies={onKies} />}
      <DekkingOverzicht dekking={view.dekking} labelVan={labelVan}
        volgorde={[...view.segmenten].sort((a, b) => a.volgorde - b.volgorde).map((x) => x.bron_iri)} />
      <PrullenbakBlok prullenbak={view.prullenbak} verwijderd={view.verwijderd} elementenNu={view.elementen}
        haalItem={prullenbak?.haalItem} onTerugzetten={prullenbak?.terugzetten} />
      {doel.snapshot_id && doel.snapshot_id !== view.snapshot_id && (
        <Melding type="uitleg" compact>
          De wettekst is gewijzigd sinds deze annotatie werd gemaakt. Je ziet de huidige versie;
          markeringen bij de oude tekst staan onder Historie.
        </Melding>
      )}
      {view.verwijzingen.length > 0 && (
        <section className="rounded-kaart border border-line bg-surface/60 px-3 py-2 text-sm">
          <h3 className="text-xs font-medium text-muted">Overspant meerdere bepalingen ({view.verwijzingen.length})</h3>
          <p className="mt-1 text-xs text-faint">
            Deze markeringen raken deze bepaling, maar horen bij een ruimere selectie. Je beoordeelt ze daar.
          </p>
          <ul className="mt-2 space-y-1">
            {view.verwijzingen.map((r) => (
              <li key={r.id} className="text-xs">
                <Link href={nodeLink({ bron_iri: r.eigenaar_iri })} className="focus-ring rounded font-medium text-lint underline underline-offset-2 hover:no-underline">
                  {r.klasse}
                </Link>
                <span className="text-muted"> · {labelVan(r.eigenaar_iri)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {view.lagen.length > 1 && (
        <section className="rounded-kaart border border-line bg-surface/60 px-3 py-2 text-sm">
          <h3 className="text-xs font-medium text-muted">Voortgang per bepaling</h3>
          <ul className="mt-2 space-y-1">
            {view.lagen.map((l) => (
              <li key={l.id} className="flex items-baseline justify-between gap-3 text-xs">
                <span className="min-w-0 truncate text-ink">{labelVan(l.bron_iri)}</span>
                <span className="shrink-0"><StandLabel klein stand={l.stand as Stand | undefined} /></span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

