"use client";

import { Leeg } from "@/components/ui/Leeg";
import { knopKlasse } from "@/components/ui/Button";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import type { Onderwerp } from "@/lib/vraagLex";
import { HerkomstRegel } from "@/components/ui/HerkomstRegel";
import { BronVenster } from "@/components/wettekst/BronVenster";
import { PaneelKop } from "@/components/ui/PaneelKop";
import { createContext, useContext, useEffect, useMemo, useState } from "react";

import { ANTWOORD, type GraafContext } from "@/components/graaf/Graaf";
import { BronGraaf, WeergaveBalk, useBronGraaf, type Samenhang, type Weergave } from "@/components/wettekst/BronGraaf";
import type { NodeDoel } from "@/lib/annotatieNode";
import { overzichtDefinities, overzichtDoelen, overzichtFocus } from "@/lib/overzicht";
import { bronDoel, samenhangBeschikbaar } from "@/lib/samenhang";
import { useBepaling } from "@/lib/useBron";

import { WaaromUitklap } from "@/components/annotaties/WaaromUitklap";
import { ContextopbouwInhoud } from "@/components/werkplek/Contextweergave";
import { LijstPaneel } from "@/components/werkplek/LijstPaneel";
import { OverzichtPaneel } from "@/components/werkplek/OverzichtPaneel";
import type { Lijst } from "@/lib/lijst";
import { Dialog, type DialogVariant } from "@/components/ui/Dialog";
import { StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Skeleton } from "@/components/ui/Skeleton";
import { LIFECYCLE_LABEL } from "@/lib/annotatie";
import { haalElementDetail, type ElementDetail } from "@/lib/annotatieNode";
import { WettekstBlok } from "@/components/wettekst/WettekstBlok";
import { foutTekst, haalWerkgebied } from "@/lib/api";
import { jasStyle, klasseLabel } from "@/lib/jas";
import { herkomstKop, herkomstVan, vindplaatsTekst, type Herkomst } from "@/lib/herkomst";
import type { AntwoordVindplaats } from "@/lib/antwoord";
import { stukHerkomst, type StukPassage } from "@/lib/bronStuk";
import { useStuk } from "@/lib/useStuk";
import { StukVenster } from "@/components/wettekst/StukVenster";
import { contextSleutelVan } from "@/lib/paneelTabs";
import { DocumentVenster, type DocumentDoel } from "@/components/werkplek/DocumentVenster";
import type { Lifecycle, Overzicht, Werkgebied } from "@/lib/types";
import type { TekstBij } from "@/lib/antwoord";
import type { ContenttoetsBlok, ToetsBericht } from "@/lib/contenttoets";
import { ContenttoetsPaneel } from "@/components/antwoord/ContenttoetsPaneel";
import { useBronHerkomst } from "@/lib/useBronHerkomst";
import { ROL_LABEL } from "@/lib/werkgebied";
import { bronPad, elementPad, projectPad } from "@/lib/werkgebiedPaden";
import { scrollVlak } from "@/lib/scrollVlak";

/** Wat het contextpaneel naast het gesprek kan tonen naast de artefacten van een beurt (spoor G4): een
 *  bepaling, één JAS-element, de bronnen van het werkgebied van het gesprek, of het overzicht van een
 *  onderwerp. Dat laatste komt uit het bericht zelf: het hoort bij een antwoord, niet bij een werkgebied. */
export type ContextDoel =
  | { soort: "bron"; bron_iri: string; werkgebied_id?: string; titel: string; /** De jci die Lex las, met de toestand. */ jci?: string;
      /** Waarmee het venster opent: de tekst (standaard) of de graaf. */
      weergave?: Weergave;
      /** De samenhang van waar het geopend werd (wat het antwoord noemt); zonder: de bepaling zelf. Hoort niet bij de
       *  sleutel van de tab. */
      samenhang?: Samenhang }
  | { soort: "element"; element_id: string; titel: string }
  | { soort: "bibliotheek"; werkgebied_id: string; titel: string }
  /** De bepalingen van één antwoord, als lijst (melding gebruiker 10 nov 2026): de kaart "6 bepalingen" opent ze hier,
   *  zoals *Bronnen* in de chatkop de bronnen van het werkgebied; een rij opent de bepaling als eigen tab. */
  | { soort: "bepalingen"; bepalingen: AntwoordVindplaats[]; titel: string }
  | { soort: "overzicht"; overzicht: Overzicht; titel: string }
  /** De lijst van een lijstcommando (`/regelingen`, `lib/lijst.ts`): één weergave voor elke lijst (`LijstPaneel`). Komt uit
   *  het bericht, zoals een overzicht. */
  | { soort: "lijst"; lijst: Lijst; titel: string }
  /** Het rapport van een contenttoets (plan contenttoets, C6): de content met de bevindingen erin gemarkeerd. Komt uit het
   *  bericht, zoals een overzicht: het hoort bij een antwoord en bestaat nergens anders. */
  | { soort: "contenttoets"; toets: ContenttoetsBlok; titel: string;
      /** Het bericht van de toets: daar staan de besluiten (C7). Zonder (een demo, een bericht dat nog niet bewaard is)
       *  is het paneel alleen om te lezen. */
      bericht?: ToetsBericht }
  /** De contextweergave (`/context`, de contextmeter): hoe de context van een beurt is opgebouwd en wat de beurt kostte.
   *  De inhoud komt van de werkplek (`ContextopbouwContext`), niet uit het doel: de tab wordt bewaard, de meting niet. */
  | { soort: "contextopbouw"; titel: string }
  /** Een stuk uit een bronconnector (ADR-013, het bronvenster PR 6): het brontype (of de naam) van de connector en het
   *  id. `gelezen` en `voorbeeld` komen uit het antwoord: wat Lex las, en wat het venster toont als de bron weg is. */
  | { soort: "stuk"; brontype: string; id: string; titel: string;
      gelezen?: { bron_hash: string; passages: number[] }; voorbeeld?: StukPassage[];
      /** Bij welke tekst van de bepaling het stuk hoort, uit de lijst waar het geopend werd; hoort niet bij de sleutel. */
      tekst?: TekstBij }
  /** Een eigen document (ADR-019 D4): het origineel op de pagina van een `doc:<id>:p<n>`-bron, met de passage op de
   *  offsets. Nooit wettekst. Pagina en offsets horen niet bij de sleutel: één tab per document. */
  | ({ soort: "document" } & DocumentDoel);

/** Opent een context naast het gesprek. Alleen binnen de werkplek (`WerkplekClient`); daarbuiten is er
 *  geen gesprek om naast te staan en tonen de aanroepers deze handeling niet. */
export const ContextPaneelContext = createContext<((doel: ContextDoel) => void) | null>(null);

/** De samenhang van het bericht waar een ingang in staat (`ThreadRij`): alles wat het antwoord aanwijst, zodat elke
 *  ingang in dat antwoord – kaart, vindplaats, citatie – de bepaling opent met "Dit antwoord" op de tab Graaf. */
export interface BerichtSamenhang { doelen: NodeDoel[]; graaf: Samenhang["graaf"] }
export const BerichtSamenhangContext = createContext<BerichtSamenhang | null>(null);

/** Het bewaarde bericht waar een blok in staat: gesprek en run. Een blok dat iets bij zijn bericht bewaart (de besluiten
 *  over een contenttoets, C7) leest het hier; `null` zolang de beurt loopt of buiten de werkplek. */
export const BerichtRunContext = createContext<ToetsBericht | null>(null);
/** Tekst klaarzetten in het invoerveld van de werkplek, met de focus erin; verstuurt niets (een paneel start geen beurt,
 *  F3e). Buiten de werkplek `null`: dan staat de knop er niet. Gebruikt door *Opnieuw toetsen* (plan contenttoets-bronnen,
 *  T5). */
export const VulInContext = createContext<((tekst: string) => void) | null>(null);

/** Dé opener van een bron naast het gesprek (ontdubbelen PR 2): elke ingang gaat hierlangs, en geen andere plek leest
 *  `ContextPaneelContext`. Binnen een bericht neemt een bepaling de samenhang van dat bericht mee. `null` buiten de
 *  werkplek: dan is er geen gesprek om naast te staan, en de aanroeper toont een link. */
export function useOpenBron(): ((doel: ContextDoel) => void) | null {
  const opener = useContext(ContextPaneelContext);
  const bericht = useContext(BerichtSamenhangContext);
  return useMemo(() => opener && ((d: ContextDoel) => opener(d.soort === "bron" && bericht && !d.samenhang
    ? { ...d, samenhang: metSamenhang(bericht, d.bron_iri) } : d)), [opener, bericht]);
}

/** De samenhang van een bericht, gezien vanuit één bepaling: die is het doel, de rest gaat mee. */
function metSamenhang(b: BerichtSamenhang, bronIri: string): Samenhang {
  return { extra: b.doelen.filter((d) => d.bron_iri !== bronIri), graaf: b.graaf, van: "antwoord" };
}

const KOP: Record<ContextDoel["soort"], string> = {
  bron: "Bepaling", element: "JAS-element", bibliotheek: "Bronnen van dit werkgebied", overzicht: "Overzicht uit de kennisgraaf",
  lijst: "Lijst",
  contenttoets: "Contenttoets",
  stuk: "Stuk", bepalingen: "Bepalingen in dit antwoord", contextopbouw: "Context van deze beurt",
  document: "Eigen document",
};

const KENNISBANK_KOP = "Kennisbank";

/** De sleutel van een context: één plek (`lib/paneelTabs.ts`), ook voor de tabs. */
export function contextSleutel(d: ContextDoel): string {
  return contextSleutelVan(d);
}

/** Het doel van de contextweergave: één tab per gesprek, voor de meter en voor `/context`. */
export const CONTEXTOPBOUW_DOEL: ContextDoel = { soort: "contextopbouw", titel: "Context van deze beurt" };

export function contenttoetsContext(toets: ContenttoetsBlok, bericht?: ToetsBericht | null): ContextDoel {
  // De kop noemt de getoetste tekst, zodat twee toetsen in één gesprek uit elkaar te houden zijn.
  const tekens = [...toets.content.replace(/\s+/g, " ").trim()];
  const titel = tekens.length > 60 ? `${tekens.slice(0, 60).join("").replace(/\s\S*$/, "")} …` : tekens.join("");
  return { soort: "contenttoets", toets, titel: titel || "Contenttoets", ...(bericht ? { bericht } : {}) };
}

export function overzichtContext(overzicht: Overzicht): ContextDoel {
  return { soort: "overzicht", overzicht, titel: overzicht.gevraagd };
}

export function lijstContext(lijst: Lijst): ContextDoel {
  return { soort: "lijst", lijst, titel: lijst.titel };
}

/** De volledige pagina van wat het paneel toont: daar werk je verder (beoordelen, opnemen). Een overzicht
 *  bestaat alleen in zijn bericht en heeft er geen. */
function paginaVanContext(d: ContextDoel): string | undefined {
  return d.soort === "bron" ? bronPad(d.bron_iri, d.werkgebied_id)
    : d.soort === "element" ? elementPad(d.element_id)
    : d.soort === "overzicht" || d.soort === "lijst" || d.soort === "contenttoets" || d.soort === "stuk" || d.soort === "bepalingen" || d.soort === "contextopbouw" || d.soort === "document" ? undefined
    : projectPad(d.werkgebied_id, "bronnen");
}

/** Het contextpaneel (spoor G4, mock-up v4 `sideRail`): dezelfde schil als de artefacten – een kolom vanaf
 *  1280px, anders een sheet –, met *Openen als pagina* in het menu ⋯ van de kop. Het paneel is om te raadplegen, niet
 *  om in te werken: beoordelen gebeurt op de pagina. Een paneel is geen vervanging van die pagina. */
/** Hoe de graaf een bepaling noemt die zonder antwoord geopend is. */
const BEPALING: GraafContext = { naam: "Deze bepaling", kort: "Bepaling", terug: "de bepaling", focus: "de bepaling" };
/** De hele kennisgraaf zonder antwoord (`/graaf`): een klik op de achtergrond brengt de hele graaf terug in beeld. */
const HELE_KENNISGRAAF: GraafContext = { naam: "De hele kennisgraaf", kort: "Alles", terug: "de hele kennisgraaf",
  focus: "de hele kennisgraaf" };
const GEEN_DOEL: NodeDoel = { bron_iri: "" };
/** De hele kennisgraaf zonder antwoord (`/graaf`): `useGraafStand` laadt dan geen samenhang. */
const HELE_GRAAF: Samenhang = { extra: [], graaf: { bereik: "kennisgraaf" } };

export function ContextPaneel({ doel, variant, onSluit, onVerberg, onWissel, onMaakWerkgebied, onBeoordelen }: {
  doel: ContextDoel;
  variant: DialogVariant;
  onSluit: () => void;
  /** Escape: het paneel verbergen (inklappen, of de sheet weg) zonder de tab te sluiten. Zonder: Escape sluit. */
  onVerberg?: () => void;
  /** Iets anders in hetzelfde paneel openen (een element uit de bepaling, een bron uit de lijst). */
  onWissel: (doel: ContextDoel) => void;
  /** *Beoordelen* in de kop van een bepaling: de annotatie als laag op dezelfde tab (ontdubbelen PR 2), op de weergave
   *  die openstaat. Zonder (de rondleiding) geen knop. */
  onBeoordelen?: (doel: Extract<ContextDoel, { soort: "bron" }>, weergave: Weergave) => void;
  /** *Maak hier een werkgebied van* bij een overzicht. */
  onMaakWerkgebied?: (overzicht: Overzicht) => void;
}) {
  // Een bepaling krijgt de kop van haar herkomst: de bepaling als titel, regeling · plek · stand · bron eronder.
  const bron = useBronHerkomst(doel.soort === "bron" ? doel : undefined);
  // Een stuk uit een bronconnector: dezelfde kop, uit de beschrijving van de connector en de metadata van het stuk.
  const stuk = useStuk(doel.soort === "stuk" ? doel : null);
  const herkomst = bron.herkomst ?? (doel.soort === "stuk"
    ? stukHerkomst(stuk.stand?.antwoord.beschrijving, stuk.stand?.antwoord.deel.stuk, doel.titel) : undefined);
  const kop = kopVan(doel, herkomst, stuk);

  // Tekst | Graaf (ontdubbelen PR 1): de samenhang is een weergave van het venster, geen eigen paneel. Een bepaling
  // tekent haar eigen ketting (of die van het antwoord waaruit ze kwam); een overzicht zijn delen in de hele kennisgraaf,
  // met zijn eigen nadruk – wat de losse samenhangkaart onder het antwoord deed (ontdubbelen PR 2).
  const bronIri = doel.soort === "bron" ? doel.bron_iri : "";
  const jci = doel.soort === "bron" ? doel.jci : undefined;
  const ov = doel.soort === "overzicht" ? doel.overzicht : undefined;
  const overzichtGraaf = useMemo(() => {
    if (!ov) return undefined;
    const [eerste, ...rest] = overzichtDoelen(ov).doelen;
    const samenhang: Samenhang = { extra: [...rest, ...overzichtDefinities(ov)],
      graaf: { focus: overzichtFocus(ov), keten: true }, van: "antwoord" };
    return eerste && { doel: eerste, samenhang };
  }, [ov]);
  // De bepalingen van een antwoord: de graaf toont ze samen ("Dit antwoord"), zoals de tab Graaf van één ervan.
  const lijst = doel.soort === "bepalingen" ? doel.bepalingen : undefined;
  // Een lijst met de hele kennisgraaf als tweede weergave (`/graaf`): geen doel, het bereik is de kennisgraaf.
  const heleGraaf = doel.soort === "lijst" && doel.lijst.graaf === "kennisgraaf";
  const lijstGraaf = useMemo(() => {
    if (!lijst?.length) return undefined;
    const [eerste, ...rest] = lijst.map(antwoordDoel);
    const samenhang: Samenhang = { extra: rest, graaf: { keten: true }, van: "antwoord" };
    return { doel: eerste, samenhang };
  }, [lijst]);
  const graafDoel = useMemo<NodeDoel | undefined>(() => (bronIri
    ? { ...(bronDoel(bronIri) ?? { bron_iri: bronIri }), ...(jci ? { jci } : {}) }
    : heleGraaf ? GEEN_DOEL : (overzichtGraaf ?? lijstGraaf)?.doel),
  [bronIri, jci, overzichtGraaf, lijstGraaf, heleGraaf]);
  const werkgebiedId = doel.soort === "bron" ? doel.werkgebied_id : undefined;
  const meegegeven = doel.soort === "bron" ? doel.samenhang
    : heleGraaf ? HELE_GRAAF : (overzichtGraaf ?? lijstGraaf)?.samenhang;
  const samenhang = useMemo<Samenhang>(() => meegegeven
    ? { ...meegegeven, graaf: { ...meegegeven.graaf, werkgebiedId: meegegeven.graaf.werkgebiedId ?? werkgebiedId ?? null } }
    : { extra: [], graaf: { keten: true, werkgebiedId: werkgebiedId ?? null } }, [meegegeven, werkgebiedId]);
  const [graafAan, setGraafAan] = useState(false);
  useEffect(() => {
    if (graafDoel) void samenhangBeschikbaar().then(setGraafAan);
  }, [graafDoel]);
  const [weergave, setWeergave] = useState<Weergave>(doel.soort === "bron" ? doel.weergave ?? "tekst" : "tekst");
  const metGraaf = !!graafDoel && graafAan;
  const graaf = useBronGraaf({ doel: graafDoel ?? GEEN_DOEL, samenhang, aan: metGraaf, weergave: metGraaf ? weergave : "tekst", claim: true });
  const [gekozen, setGekozen] = useState<string>();
  // Dezelfde lezing als de tekst (`useBepaling`, gedeeld per sessie): de inspector haalt er tekst en markeringen uit.
  const lezing = useBepaling(metGraaf && bronIri ? bronIri : null);
  const opGraaf = metGraaf && weergave === "graaf";

  // *Vraag Lex* over wat het venster toont (ontdubbelen PR 5): de bepaling of het stuk, met het werkgebied van het gesprek.
  const vraagOver = vraagOverVan(doel, herkomst, werkgebiedId);

  /** *Bekijk in de tekst*: terug naar de tekst, de markering gekozen en het segment in beeld. */
  function naarTekst(knoop: { id: string; element_id?: string }, anker?: string) {
    setWeergave("tekst");
    if (knoop.element_id) setGekozen(knoop.element_id);
    const iri = anker ?? knoop.id;
    requestAnimationFrame(() => document.querySelector(`[data-bronvenster] [data-segment="${CSS.escape(iri)}"]`)
      ?.scrollIntoView({ block: "center" }));
  }

  return (
    <Dialog label={`${kop.soort}: ${kop.titel}`} variant={variant} onSluit={onSluit}
      onEscape={() => { if (!graaf.escape({ id: gekozen, wis: () => setGekozen(undefined) })) (onVerberg ?? onSluit)(); }}>
      <div data-context-paneel={doel.soort} className="flex min-h-0 flex-1 flex-col">
        <PaneelKop soort={kop.soort} titel={kop.titel} pagina={paginaVanContext(doel)}
          status={herkomst && <HerkomstRegel herkomst={herkomst} />}
          vraag={vraagOver && <VraagLexKnop onderwerp={vraagOver} />}
          hoofdactie={doel.soort === "bron" && onBeoordelen && (
            <button type="button" data-beoordelen onClick={() => onBeoordelen(doel, opGraaf ? "graaf" : "tekst")}
              className={knopKlasse("secondary", "sm")}>Beoordelen</button>
          )}
          balk={metGraaf && <WeergaveBalk weergave={weergave} onKies={setWeergave} />} />
        {graafDoel && (
          <BronGraaf graaf={graaf} zichtbaar={opGraaf} benaming={heleGraaf ? HELE_KENNISGRAAF : samenhang.van === "antwoord" ? ANTWOORD : BEPALING}
            weergave={lezing.view} actiefElementId={gekozen} onKiesElement={setGekozen} onOpenTekst={naarTekst}
            vraagOnderwerp={(k) => (k.id.startsWith("urn:bwb:") && !k.element_id
              ? { soort: "bepaling", bron_iri: k.id, label: k.naam, ...(werkgebiedId ? { werkgebied_id: werkgebiedId } : {}) } : undefined)}
            onWisselArtikel={(d, g) => onWissel({ soort: "bron", bron_iri: d.bron_iri, werkgebied_id: werkgebiedId,
              titel: vindplaatsTekst({ iri: d.bron_iri, label: "" }), weergave: "graaf",
              samenhang: { extra: [graafDoel, ...samenhang.extra].filter((x) => x.bron_iri && x.bron_iri !== d.bron_iri),
                graaf: { ...samenhang.graaf, ...g }, van: samenhang.van ?? "bepaling" } })} />
        )}
        <div {...scrollVlak(kop.titel)} className={opGraaf ? "hidden" : "focus-ring min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-4"}>
          <ContextInhoud doel={doel} bron={bron} stuk={stuk} gekozen={gekozen} beoordelenInKop={!!onBeoordelen} onWissel={onWissel}
            onMaakWerkgebied={onMaakWerkgebied} />
        </div>
      </div>
    </Dialog>
  );
}

/** De kop van het venster: van een bepaling of stuk de herkomst (de bepaling als titel), anders de soort. */
function kopVan(doel: ContextDoel, herkomst: Herkomst | undefined, stuk: ReturnType<typeof useStuk>) {
  if (!herkomst) {
    // Een stuk uit de kennisbank (5f) is geen eigen document; het venster zegt het zelf ook (`DocumentVenster`).
    const soort = doel.soort === "document" && doel.kennisbank ? KENNISBANK_KOP : KOP[doel.soort];
    return { soort, titel: doel.titel || soort };
  }
  return { soort: doel.soort === "stuk" ? stuk.stand?.antwoord.beschrijving.label ?? KOP.stuk : herkomstKop(herkomst).soort,
    titel: herkomst.bepaling };
}

/** *Vraag Lex* over wat het venster toont (ontdubbelen PR 5): de bepaling of het stuk, met het werkgebied van het gesprek. */
function vraagOverVan(doel: ContextDoel, herkomst: Herkomst | undefined, werkgebiedId: string | undefined): Onderwerp | undefined {
  if (doel.soort === "bron") {
    return { soort: "bepaling", bron_iri: doel.bron_iri, label: herkomst?.bepaling ?? doel.titel, ...(werkgebiedId ? { werkgebied_id: werkgebiedId } : {}) };
  }
  return doel.soort === "stuk" ? { soort: "stuk", connector: doel.brontype, stuk_id: doel.id, label: doel.titel } : undefined;
}

/** De inhoud van het venster, per soort context. */
function ContextInhoud({ doel, bron, stuk, gekozen, beoordelenInKop, onWissel, onMaakWerkgebied }: {
  doel: ContextDoel; bron: ReturnType<typeof useBronHerkomst>; stuk: ReturnType<typeof useStuk>; gekozen?: string;
  beoordelenInKop: boolean; onWissel: (doel: ContextDoel) => void; onMaakWerkgebied?: (overzicht: Overzicht) => void;
}) {
  switch (doel.soort) {
    case "bron": return <BronVenster bronIri={doel.bron_iri} meldingen={bron.meldingen} gekozen={gekozen} beoordelenInKop={beoordelenInKop}
      onOpenElement={(id, titel) => onWissel({ soort: "element", element_id: id, titel })}
      onOpenBron={(v) => onWissel({ soort: "bron", bron_iri: v.iri, werkgebied_id: doel.werkgebied_id, titel: vindplaatsTekst(v) })} />;
    case "element": return <ElementInhoud id={doel.element_id} />;
    case "contenttoets": return <ContenttoetsPaneel toets={doel.toets} bericht={doel.bericht} />;
    case "overzicht": return <OverzichtPaneel overzicht={doel.overzicht} onMaakWerkgebied={onMaakWerkgebied} />;
    case "lijst": return <LijstPaneel lijst={doel.lijst}
      onOpenDocument={(id, titel) => onWissel({ soort: "document", id, titel })} />;
    case "stuk": return <StukVenster stuk={stuk} gelezen={doel.gelezen} voorbeeld={doel.voorbeeld} tekst={doel.tekst}
      onOpenStuk={(v) => onWissel({ soort: "stuk", brontype: doel.brontype, id: v.id, titel: v.label })} />;
    case "bepalingen": return <BepalingenInhoud bepalingen={doel.bepalingen} onWissel={onWissel} />;
    case "contextopbouw": return <ContextopbouwInhoud />;
    case "document": return <DocumentVenster doel={doel} />;
    default: return <BibliotheekInhoud werkgebiedId={doel.werkgebied_id} onWissel={onWissel} />;
  }
}

function Laden() {
  return <div className="space-y-2"><Skeleton className="h-4 w-48" /><Skeleton className="h-16 w-full" /></div>;
}

function Kop({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-faint">{children}</h3>;
}

function ElementInhoud({ id }: { id: string }) {
  const [d, setD] = useState<ElementDetail | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  useEffect(() => {
    let levend = true;
    haalElementDetail(id).then((x) => levend && setD(x))
      .catch((e) => levend && setFout(foutTekst(e, "Dit element kon niet worden geladen.")));
    return () => { levend = false; };
  }, [id]);
  if (fout) return <Melding type="fout" compact>{fout}</Melding>;
  if (!d) return <Laden />;
  const el = d.element;
  return <>
    <div className="flex flex-wrap items-center gap-1.5">
      <span className={`rounded border px-2 py-0.5 text-xs font-medium ${jasStyle(el.klasse)}`}>{klasseLabel(el.klasse)}</span>
      <StatusLabel toon={el.lifecycle === "human_approved" ? "groen" : "neutraal"}>
        {LIFECYCLE_LABEL[el.lifecycle as Lifecycle] ?? el.lifecycle}
      </StatusLabel>
      {el.aandacht === "geel" && <StatusLabel toon="geel">Keuze voor jou</StatusLabel>}
    </div>
    <section>
      <Kop>Bronvoorkomen</Kop>
      <WettekstBlok segmenten={d.bronnen} elementen={[el]} />
    </section>
    {el.toelichting?.trim() && <section><Kop>Toelichting</Kop><p className="text-sm text-ink">{el.toelichting}</p></section>}
    {el.review_uitleg && <section><Kop>Review</Kop><p className="text-sm text-ink">{el.review_uitleg}</p></section>}
    <WaaromUitklap el={el} />
    <p className="text-xs text-muted">Accorderen of afwijzen doe je op de volledige pagina.</p>
  </>;
}

function BibliotheekInhoud({ werkgebiedId, onWissel }: { werkgebiedId: string; onWissel: (d: ContextDoel) => void }) {
  const [wg, setWg] = useState<Werkgebied | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  useEffect(() => {
    let levend = true;
    haalWerkgebied(werkgebiedId).then((w) => levend && setWg(w))
      .catch((e) => levend && setFout(foutTekst(e, "Het werkgebied kon niet worden geladen.")));
    return () => { levend = false; };
  }, [werkgebiedId]);
  if (fout) return <Melding type="fout" compact>{fout}</Melding>;
  if (!wg) return <Laden />;
  if (!wg.bronnen.length) return <Leeg>Nog geen bronnen in dit werkgebied.</Leeg>;
  return <BronRijen intro="Open een bron naast het gesprek; je blijft in hetzelfde gesprek." onWissel={onWissel}
    groepen={(["analyseren", "context"] as const).map((rol) => ({
      kop: rol === "analyseren" ? "Om te analyseren" : ROL_LABEL.context,
      rijen: wg.bronnen.filter((b) => b.rol === rol).map((b) => ({
        sleutel: b.id, titel: vindplaatsTekst({ iri: b.bron_iri, label: b.label }), sub: b.reden || undefined, data: { "data-context-bron": b.id },
        doel: { soort: "bron", bron_iri: b.bron_iri, werkgebied_id: werkgebiedId, titel: vindplaatsTekst({ iri: b.bron_iri, label: b.label }) } as ContextDoel,
      })),
    }))} />;
}

/** De bepalingen van een antwoord, per regeling. Een rij opent de bepaling als eigen tab, met de samenhang van het hele
 *  antwoord op de tab Graaf – dezelfde als bij een kaart onder het antwoord. */
function BepalingenInhoud({ bepalingen, onWissel }: { bepalingen: AntwoordVindplaats[]; onWissel: (d: ContextDoel) => void }) {
  const doelen = useMemo(() => bepalingen.map(antwoordDoel), [bepalingen]);
  const groepen = useMemo(() => {
    const per = new Map<string, AntwoordVindplaats[]>();
    for (const v of bepalingen) {
      const kop = herkomstVan(v).regeling || v.regeling || "Bepalingen";
      per.set(kop, [...(per.get(kop) ?? []), v]);
    }
    return [...per].map(([kop, lijst]) => ({
      kop,
      rijen: lijst.map((v) => ({
        sleutel: v.iri, titel: herkomstVan(v).bepaling, data: { "data-bepalingen-rij": v.iri },
        doel: { soort: "bron", bron_iri: v.iri, titel: vindplaatsTekst(v), jci: v.jci || undefined,
          samenhang: { extra: doelen.filter((d) => d.bron_iri !== v.iri), graaf: { keten: true }, van: "antwoord" } } as ContextDoel,
      })),
    }));
  }, [bepalingen, doelen]);
  return <BronRijen intro="Open een bepaling naast het gesprek; je blijft in hetzelfde gesprek." groepen={groepen} onWissel={onWissel} />;
}

/** Een lijst bronnen in het paneel, in groepen met een kop: één vorm voor de bronnen van het werkgebied en de bepalingen
 *  van een antwoord. Een rij opent zijn doel in hetzelfde paneel, als eigen tab. */
function BronRijen({ intro, groepen, onWissel }: {
  intro: string;
  groepen: { kop: string; rijen: { sleutel: string; titel: string; sub?: string; doel: ContextDoel; data?: Record<`data-${string}`, string> }[] }[];
  onWissel: (d: ContextDoel) => void;
}) {
  return <>
    <p className="text-xs text-muted">{intro}</p>
    {groepen.filter((g) => g.rijen.length).map((g) => (
      <section key={g.kop}>
        <Kop>{g.kop}</Kop>
        <ul className="divide-y divide-line">
          {g.rijen.map((r) => (
            <li key={r.sleutel}>
              <button type="button" {...r.data} onClick={() => onWissel(r.doel)}
                className="focus-ring block w-full rounded-md px-1 py-2 text-left hover:bg-surface">
                <span className="block text-sm font-medium text-ink">{r.titel}</span>
                {r.sub && <span className="block text-xs text-muted">{r.sub}</span>}
              </button>
            </li>
          ))}
        </ul>
      </section>
    ))}
  </>;
}

/** Een vindplaats uit een antwoord als doel van de graaf. */
function antwoordDoel(v: AntwoordVindplaats): NodeDoel {
  return { ...(bronDoel(v.iri) ?? { bron_iri: v.iri }), label: v.label, ...(v.jci ? { jci: v.jci } : {}) };
}
