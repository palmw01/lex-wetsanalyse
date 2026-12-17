"use client";

import { Uitklap } from "@/components/ui/Uitklap";
import { TekstEnLijst } from "@/components/ui/TekstEnLijst";
import { Leeg } from "@/components/ui/Leeg";
import { ARTEFACT_SOORT_LABEL } from "@/lib/artefact";
import { PaneelKop } from "@/components/ui/PaneelKop";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { annotatieKopTekst } from "@/lib/herkomst";
import { foutTekst } from "@/lib/api";

import { MenuKnop } from "@/components/ui/MeerMenu";
import { MenuOpnemen, OpnemenVenster } from "@/components/werkgebieden/OpnemenInWerkgebied";
import { Prullenbak } from "@/components/ui/Icoon";
import { VerwijderBevestiging } from "@/components/annotaties/Prullenbak";
import type { VerwijderImpact } from "@/lib/annotatiePrullenbak";
import { knopKlasse } from "@/components/ui/Button";
import { verwijderLabel } from "@/lib/verwijderen";
import { Melding } from "@/components/ui/Melding";
import { AnnotatieTekst } from "@/components/werkplek/AnnotatieTekst";
import type { SegmentPlek } from "@/lib/annotatieNodeAdapter";
import type { Onderwerp } from "@/lib/vraagLex";
import { ReviewQueue, type OpenRij } from "@/components/werkplek/ReviewQueue";
import { SelectiePopover, type SelectieDoel } from "@/components/werkplek/SelectiePopover";
import {
  LIFECYCLE_LABEL, bronVan, isDocumentVergrendeld,
  overlaptSelectie, pastInFilter, regelsVan, sorteerReview, splitsVerouderd,
  volgendeElement, type ReviewFilter,
} from "@/lib/annotatie";
import { jasStyle } from "@/lib/jas";
import { maakAnker, vindPositie } from "@/lib/selectie";
import type {
  AnnotatieDocument, AnnotatieElement, BeslissingInvoer, DocumentStatus, GraafArtikel,
} from "@/lib/types";
import { StandLabel } from "@/components/ui/Lijst";

export interface ArtefactInhoudProps {
  /** De slots van de paneelkop (`PaneelKop.onder`/`balk`): de schil geeft de reeks of versie en de tabs mee. */
  kopOnder?: React.ReactNode;
  kopBalk?: React.ReactNode;
  /** *Vraag Lex* over de bepaling, in de kop. */
  kopVraag?: React.ReactNode;
  /** De bronnode voor *Opnemen in werkgebied…* in het menu ⋯ van de kop (alleen op de eigen pagina). */
  kopOpnemen?: string;
  /** Naast de status in de kop: de maat per bepaling (`SluitendLabel`). */
  kopStatus?: React.ReactNode;
  /** Onder de lijst (de annotatie: *Over deze bepaling*); niet in het tekstvenster, dat is alleen de tekst. */
  naTekst?: React.ReactNode;
  /** Een oude versie (de versiekiezer): vergrendeld zoals een afgeronde annotatie, zonder de uitleg over heropenen. */
  alleenLezen?: boolean;
  doc: AnnotatieDocument;
  info: GraafArtikel;
  /** Waar elk segment in de samengestelde bron begint (`nodeBronVan`): de tekst is die van het leesvenster, met de
   *  markeerlaag erop (`AnnotatieTekst`). */
  plekken: readonly SegmentPlek[];
  actiefId?: string;
  onKies: (id?: string) => void;
  onBeslissing: (elementId: string, req: BeslissingInvoer) => Promise<void>;
  /** De voorstellen zonder twijfel in één handeling bevestigen. Weglaten verbergt de knop. */
  onAkkoordGroen?: () => Promise<void>;
  /** De jurist markeert zelf een fragment. Weglaten maakt het paneel alleen-lezen. */
  onEigenMarkering?: (invoer: {
    klasse: string; tekst: string; lid: string; toelichting: string;
    anker: ReturnType<typeof maakAnker>;
  }) => Promise<void>;
  /** Eigen markering wissen. Een agent-voorstel verwérp je – dat gaat via `onBeslissing`. */
  onWisEigenMarkering?: (elementId: string) => Promise<void>;
  /** Zet een vraag over een element klaar in het centrale chatvenster. Bestaat alleen in de
   *  werkplek; op de eigen pagina van een annotatie is er geen chat om iets in klaar te zetten. */
  /** Een markering als onderwerp van *Vraag Lex* (de knop op de reviewkaart). */
  vraagOnderwerp?: (el: AnnotatieElement) => Onderwerp | undefined;
  /** Afronden of heropenen. Weglaten verbergt de knop (bv. in een alleen-lezen weergave). */
  onStatus?: (status: "geaccordeerd" | "in_review") => Promise<void>;
  /** De hele annotatie van deze bepaling verwijderen, uit de database én de graaf. Weglaten
   *  verbergt de knop (er is niets te verwijderen, of de weergave is alleen-lezen). */
  onVerwijder?: () => Promise<void>;
  /** Wat verwijderen kost, voor de bevestiging (`VerwijderBevestiging`). */
  verwijderImpact?: () => Promise<VerwijderImpact>;
  /** Meegeven in de dialoogschil (het kruisje, en de laatste laag van Escape); weglaten op de
   *  eigen pagina, die niets te sluiten heeft. */
  /** De laatste laag van Escape, als dat niet sluiten is: het paneel verbergen (het bronvenster, PR 3b). */
  onEscapeEinde?: () => void;
  onSluiten?: () => void;
  /** *Openen als pagina* in het menu ⋯ van de kop (alleen in de dialoogschil naast het gesprek). */
  pagina?: string;
  /** De export van de bronnode-annotatie; de knop, het keuzepaneel en de foutmelding blijven die
   *  van het paneel. */
  /** Aanvullende blokken onder de reviewlijst, in dezelfde scrollzone. */
  extra?: ReactNode;
  /** Een blok in de uitgeklapte reviewkaart van een element (de relaties van een bronnode-annotatie). */
  elementExtra?: (el: AnnotatieElement) => ReactNode;
  /** Zinsdelen zonder detectortreffer, in de offsets van de samengestelde bron (de dekkingsmeting). */
  ongedekt?: { start: number; eind: number }[];
}

/** De inhoud van het annotatie-artefact: brongetrouwe artikeltekst met letterlijke highlights, en
 *  daaronder de review-queue.
 *
 *  Bewust los van zijn schil, zoals `DisclaimerClient` en `InstellingenInhoud` dat al doen: in de
 *  werkplek zit hij in een `Dialog`, op `/annotaties/node` in een gewone pagina. Eén inhoud, twee
 *  schillen – anders gaan de twee weergaven uit elkaar lopen. */
export function ArtefactInhoud({
  doc, info, plekken, actiefId, onKies, onBeslissing, onAkkoordGroen, onEigenMarkering,
  onWisEigenMarkering, vraagOnderwerp, onStatus, onVerwijder, verwijderImpact, onSluiten, onEscapeEinde, pagina, extra, elementExtra, ongedekt, kopOnder, kopBalk, kopVraag, kopStatus, kopOpnemen, naTekst, alleenLezen = false,
}: ArtefactInhoudProps) {
  // Eén bron voor de bewoording (`lib/herkomst.ts`): `bepalingKort` weet uit het graaf-`soort` of dit een artikel
  // met leden is of een bepaling van een beleidsregel. Hier raden op puntjes in het nummer zou bij
  // de Invorderingswet en de Leidraad verschillend moeten uitpakken voor hetzelfde nummer "25".
  const opschrift = annotatieKopTekst(info, doc);
  // Eén keer per artikel opbouwen, niet per render: de regels zijn de identiteit waarop het
  // documentpaneel zijn eigen `useMemo`'s hangt, dus een verse array per render zette die uit.
  const regels = useMemo(() => regelsVan(info), [info]);
  const bron = useMemo(() => bronVan(regels), [regels]);
  // Markeringen van een lid waarvan de wettekst sindsdien veranderde, horen niet in de tekst of de
  // werkvoorraad: ze gaan over tekst die er niet meer staat. Ze blijven wél zichtbaar als historie,
  // met het oordeel dat er destijds over werd geveld.
  const { actueel, historie } = useMemo(() => splitsVerouderd(doc.elementen), [doc.elementen]);
  // Eén lus, twee antwoorden – beide uit dezelfde `vindPositie` als de weergave, dus ze kloppen
  // altijd met wat je ziet:
  //  • welke markeringen niet (meer) in de wettekst te vinden zijn (die vielen stilzwijgend weg);
  //  • waar elke markering staat, als sorteersleutel binnen een JAS-klasse.
  const { zwevendeIds, posities } = useMemo(() => {
    const zwevend = new Set<string>();
    const pos = new Map<string, number>();
    for (const el of actueel) {
      if (el.lifecycle === "rejected") continue;
      const idx = vindPositie(bron, el.tekst.trim(), el.anker, []);
      if (idx < 0) zwevend.add(el.id);
      else pos.set(el.id, idx);
    }
    return { zwevendeIds: zwevend, posities: pos };
  }, [actueel, bron]);
  // Standaard aan: het is het vangnet voor wat Lex niet zag. Uitzetten geldt voor dit paneel.
  const [toonOngedekt, setToonOngedekt] = useState(true);
  const [selectie, setSelectie] = useState<(SelectieDoel & { start: number; eind: number; lid: string; bron: string }) | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [filter, setFilter] = useState<ReviewFilter>("alles");
  const [open, setOpen] = useState<OpenRij>("geen");

  // Raakt de selectie de markering die in beeld staat? Dan is dit vermoedelijk een correctie op dát
  // element (inkorten/uitbreiden) en niet een nieuwe markering. De positie komt uit dezelfde
  // `vindPositie` als de weergave, dus het antwoord klopt altijd met wat je ziet.
  const actief = actueel.find((e) => e.id === actiefId && e.lifecycle !== "rejected");
  const actiefBereik = (() => {
    if (!actief || !selectie) return null;
    const start = vindPositie(selectie.bron, actief.tekst.trim(), actief.anker, []);
    return start < 0 ? null : { start, eind: start + actief.tekst.trim().length };
  })();
  // Een selectie die exact het huidige fragment is, is geen correctie: dan zou "aanpassen" een lege
  // wijziging wegschrijven en het auditspoor vervuilen met een beslissing zonder inhoud.
  const teCorrigeren =
    actief && actiefBereik && selectie && selectie.fragment !== actief.tekst
    && overlaptSelectie(selectie, actiefBereik)
      ? actief
      : undefined;

  // De getoonde volgorde: sorteren op de VOLLEDIGE lijst, dan pas filteren – zo verandert een
  // filterwissel de onderlinge volgorde niet. Hier berekend en niet in de lijst, zodat het toetsenbord
  // gegarandeerd dezelfde volgorde doorloopt als je ziet en de positiekaart maar op één plek bestaat.
  const getoond = useMemo(
    () => sorteerReview(actueel, posities).filter((el) => pastInFilter(el, filter)),
    [actueel, filter, posities],
  );

  /** De selectie loslaten, inclusief die in de DOM.
   *
   *  Dat laatste is nodig sinds een selectie ook op `touchend`/`keyup` wordt opgepikt: laat je alleen
   *  de state los, dan staat de tekst in de browser nog steeds geselecteerd en klapt de popover bij de
   *  eerstvolgende tik of Shift-toets meteen weer open. */
  const sluitSelectie = useCallback(() => {
    setSelectie(null);
    window.getSelection()?.removeAllRanges();
  }, []);

  /** Escape pelt één laag af in plaats van meteen alles te sluiten: eerst de selectie in de tekst,
   *  dan de open bedieningsrij, dan het gekozen element – en pas als er niets meer openstaat gaat
   *  het paneel dicht (in de dialoogschil; op een eigen pagina is er niets te sluiten en stopt het
   *  afpellen daar).
   *
   *  Dit hangt niet aan `Dialog.onEscape`, want die schil bestaat niet altijd. De afhandeling
   *  hoort bij de inhoud die de lagen kent; de dialoogschil geeft `Dialog` daarom een no-op mee,
   *  anders zou Escape twee dingen tegelijk doen. */
  const opEscape = useCallback(() => {
    if (selectie) sluitSelectie();
    else if (open !== "geen") setOpen("geen");
    else if (actiefId) onKies(undefined);
    else (onEscapeEinde ?? onSluiten)?.();
  }, [selectie, open, actiefId, onKies, onSluiten, onEscapeEinde, sluitSelectie]);

  /** Een afgerond document is bevroren. De api weigert elke mutatie met een 409; hier leggen we de
   *  bediening stil zodat de jurist die fout nooit tegenkomt – een knop die alleen nog een
   *  foutmelding oplevert is erger dan geen knop. Heropenen staat in de kop en is één klik. */
  const vergrendeld = alleenLezen || isDocumentVergrendeld(doc);

  /** Escape is de uitweg: de bovenste laag eerst (selectie → bedieningsrij → gekozen element → sluiten).
   *  Andere toetsen doet het artefact niet: Lex heeft geen sneltoetsen (besluit gebruiker 26 okt 2026);
   *  beoordelen gaat met de knoppen op de kaart. */
  useEffect(() => {
    function opToets(e: KeyboardEvent) {
      const doel = e.target as HTMLElement | null;
      const inVeld =
        !!doel && (doel.tagName === "INPUT" || doel.tagName === "TEXTAREA" || doel.isContentEditable);
      // Escape eerst: dat is de uitweg, precies zoals `Dialog` hem afhandelde toen die schil er
      // altijd was. Wél in de eigen invoervelden van het artefact (een toelichting annuleren), maar
      // NIET vanuit de chat ernaast: in de kolom-variant staat die naast het artefact, en dan sloot
      // Escape tijdens het typen van een vraag ineens het paneel waar je in werkte.
      if (e.key === "Escape") {
        // Niet vanuit de chat ernaast of vanuit een venster dat eroverheen ligt (instellingen):
        // dan hoort Escape bij dát venster.
        if (inVeld ? !!doel?.closest("[data-artefact]") : focusBijArtefact(doel)) opEscape();
      }
    }
    window.addEventListener("keydown", opToets);
    return () => window.removeEventListener("keydown", opToets);
    // Bewust zónder dependency-array: de handler leest de actuele selectie, de getoonde lijst en de
    // open rij, en moet dus elke render vers zijn. Een dependency-lijst zou hier alle state opsommen
    // die de handler aanraakt, met als enige winst dat de listener minder vaak wisselt.
  });

  /** Elke beslissing loopt hierlangs, zodat een mislukking bij de kaart landt en niet in de
   *  chatthread. De aanroeper (`WerkplekClient`) gooit de fout bewust dóór. */
  async function beslis(elementId: string, req: BeslissingInvoer) {
    if (vergrendeld) return;
    setFout(null);
    try {
      await onBeslissing(elementId, req);
    } catch (e) {
      setFout(foutTekst(e, "De wijziging is niet opgeslagen."));
      throw e;
    }
  }

  async function akkoordGroen() {
    setFout(null);
    try {
      await onAkkoordGroen?.();
    } catch (e) {
      setFout(foutTekst(e, "De voorstellen zijn niet opgeslagen."));
    }
  }

  /** Wissen loopt om dezelfde reden hierlangs: de fout hoort bij de kaart, niet in de chat. */
  async function wis(elementId: string) {
    if (vergrendeld) return;
    setFout(null);
    try {
      await onWisEigenMarkering?.(elementId);
    } catch (e) {
      setFout(foutTekst(e, "De markering is niet gewist."));
      throw e;
    }
  }

  /** Goedkeuren en doorspringen naar het volgende dat nog aandacht vraagt. Dat doorspringen is de
   *  hele winst van een reviewlijst; blijven staan op iets dat af is kost per element een klik. */
  async function keurGoed(elementId: string) {
    if (vergrendeld) return;
    const volgend = volgendeElement(getoond, elementId, 1, true);
    await beslis(elementId, { type: "approve" });
    setOpen("geen");
    onKies(volgend?.id);
  }

  /** Het fragment van de actieve markering vervangen door de selectie. Het anker gaat mee: zonder
   *  dat wijzen de offsets naar het oude fragment en springt de markering na herladen. */
  async function pasFragmentAan() {
    if (vergrendeld || !selectie || !teCorrigeren) return;
    setFout(null);
    try {
      await beslis(teCorrigeren.id, {
        type: "edit",
        review_reason: "tekst",
        wijziging: {
          tekst: selectie.fragment,
          anker: maakAnker(selectie.bron, selectie.start, selectie.eind, selectie.lid),
        },
      });
      sluitSelectie();
    } catch (e) {
      setFout(foutTekst(e, "Aanpassen is niet gelukt."));
    }
  }

  /** Zelf markeren loopt hierlangs, zodat een mislukking in de melding van het paneel landt in plaats
   *  van stil te falen. */
  async function markeer(invoer: {
    klasse: string; tekst: string; lid: string; toelichting: string; anker: ReturnType<typeof maakAnker>;
  }): Promise<void> {
    if (vergrendeld || !onEigenMarkering) return;
    setFout(null);
    try {
      // Heeft de bepaling geen genummerde leden, dan valt het lid terug op de afbakening van het
      // document zelf – beter dat dan een leeg veld op een document dat wél over één lid gaat.
      await onEigenMarkering({ ...invoer, lid: invoer.lid || doc.lid || "" });
      sluitSelectie();
    } catch (e) {
      setFout(foutTekst(e, "Markeren is niet gelukt."));
    }
  }

  /** De selectie in de tekst als markering vastleggen. */
  async function markeerSelectie(klasse: string, toelichting: string) {
    if (vergrendeld || !selectie) return;
    await markeer({
      klasse,
      tekst: selectie.fragment,
      lid: selectie.lid,
      toelichting,
      anker: maakAnker(selectie.bron, selectie.start, selectie.eind, selectie.lid),
    });
  }

  return (
    // `data-artefact` bakent af wat "binnen het artefact" is. De keydown-handler hangt aan `window`
    // (het paneel is in de kolom-variant niet modaal), en moet Escape uit de chat ernaast kunnen
    // onderscheiden van Escape in een eigen invoerveld.
    <div data-artefact className="flex min-h-0 flex-1 flex-col">
        {/* De vaste kop (`PaneelKop`, 8 nov 2026): titel met ↗ ⋯ ✕ rechtsboven, daaronder de status links en
            afronden rechts. Verwijderen staat in het menu ⋯: in een paneel van 360 px braken ze anders
            af naar een derde rij. Elke gebruiker mag verwijderen, ook op een afgeronde annotatie; de audit legt vast
            wie het deed, en een venster noemt vooraf wat er verloren gaat. */}
        <AnnotatieKop doc={doc} opschrift={opschrift} pagina={pagina} opPagina={!onSluiten} opnemen={kopOpnemen} onder={kopOnder} balk={kopBalk} vraag={kopVraag} extraStatus={kopStatus}
          onStatus={onStatus} onVerwijder={onVerwijder} verwijderImpact={verwijderImpact} onFout={setFout} />

        {/* Tekst en kaartjes met elk een EIGEN scroll (`TekstEnLijst`). Eén gedeelde scroller liet de wettekst uit beeld
            lopen zodra je verderop in de lijst kwam – precies de context die je nodig hebt om te oordelen. Breed genoeg
            (vergroot, op de pagina, een breed gesleept paneel) staan ze naast elkaar, smal onder elkaar. */}
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden px-4 pt-4">
          <TekstEnLijst
            tekst={<>
              <AnnotatieTekst
                regels={regels}
                plekken={plekken}
                // Verworpen markeringen niet in de tekst oplichten (de reviewer keurde ze net af); ze
                // blijven wél in de ReviewQueue zichtbaar met hun "verworpen"-status.
                elementen={actueel
                  .filter((e) => e.lifecycle !== "rejected")
                  .map((e) => ({
                    id: e.id, klasse: e.klasse, tekst: e.tekst, herkomst: e.herkomst, anker: e.anker,
                  }))}
                actiefId={actiefId}
                onKies={onKies}
                onSelectie={onEigenMarkering && !vergrendeld ? setSelectie : undefined}
                ongedekt={ongedekt}
                toonOngedekt={toonOngedekt}
                onToonOngedekt={setToonOngedekt}
              />
              {onEigenMarkering && !vergrendeld && (
                <p data-tour="wettekst-tip" className="mt-2 text-xs text-faint">
                  Tip: selecteer een stuk tekst om het zelf te markeren – of klik eerst een markering aan
                  en selecteer opnieuw om die in te korten of uit te breiden.
                </p>
              )}
            </>}
            lijst={<div className="space-y-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
              {fout && (
                <div className="py-2">
                  <Melding type="fout" compact>{fout}</Melding>
                </div>
              )}

              {/* Zonder deze regel lijkt een afgeronde annotatie kapot: de knoppen zijn weg en er staat
                  niets over waarom. Neutraal van toon – afgerond zijn is de bedoeling, geen fout. */}
              {vergrendeld && !alleenLezen && (
                <div className="py-2">
                  <Melding type="uitleg" compact>
                    Deze annotatie is afgerond en staat daarom op slot. Kies <em>Heropenen</em> hierboven
                    om hem weer te kunnen wijzigen.
                  </Melding>
                </div>
              )}
              {actueel.length > 0 ? (
                <ReviewQueue
                  elementen={actueel}
                  getoond={getoond}
                  filter={filter}
                  onFilter={setFilter}
                  actiefId={actiefId}
                  zwevendeIds={zwevendeIds}
                  open={open}
                  onOpen={setOpen}
                  onAkkoord={keurGoed}
                  onKies={onKies}
                  onBeslissing={beslis}
                  onAkkoordGroen={onAkkoordGroen && !vergrendeld ? akkoordGroen : undefined}
                  onVerwijder={onWisEigenMarkering && !vergrendeld ? wis : undefined}
                  vraagOnderwerp={vraagOnderwerp}
                  elementExtra={elementExtra}
                  docVergrendeld={vergrendeld}
                  // Alleen als het document méér dan één lid beslaat. Is het tot één lid afgebakend, dan
                  // staat dat al in de kop hierboven en herhaalt elke kaart dezelfde mededeling.
                  toonLid={!doc.lid}
                />
              ) : (
                // De lege stand wijst de weg (ontdubbelen PR 5): *Vraag Lex* in de kop biedt *Annoteer dit …* aan.
                <Leeg data-leeg-annotatie>
                  Nog geen markeringen. {kopVraag ? "Vraag Lex (in de kop) om dit te annoteren, of selecteer zelf tekst." : "Selecteer tekst om zelf te markeren."}
                </Leeg>
              )}
              {historie.length > 0 && <Historie elementen={historie} />}
              {extra}
              {/* *Over deze bepaling* onder de lijst, niet onder de wettekst: zo is het tekstvenster alleen de tekst en scrolt
                  die op zichzelf (melding gebruiker 17 dec 2026: tekst en informatie scrolden samen in één klein venster). */}
              {naTekst && <div data-na-tekst>{naTekst}</div>}
            </div>} />
        </div>

        {selectie && (
          <SelectiePopover
            doel={selectie}
            aanpasbaar={teCorrigeren ? { klasse: teCorrigeren.klasse, tekst: teCorrigeren.tekst } : undefined}
            onPasAan={teCorrigeren ? pasFragmentAan : undefined}
            onKies={markeerSelectie}
            onSluit={sluitSelectie}
          />
        )}
    </div>
  );
}


/** Hoort een toets bij het artefact? Ja als de focus erin staat, of nergens in het bijzonder
 *  (`body`, of het document zelf). Gedeeld met de reeksnavigatie in `NodeAnnotatiePaneel`. */
function focusBijArtefact(doel: EventTarget | null): boolean {
  if (!(doel instanceof HTMLElement)) return true;
  if (doel === document.body || doel === document.documentElement) return true;
  // `data-artefact-schil`: wat een schil rond de inhoud zet (reeksbalk, tabbladen, de graaf) hoort er
  // ook bij – anders deden `[`/`]` niets zodra de focus op de ‹ ›-knoppen zelf stond.
  if (doel.closest("[data-artefact], [data-artefact-schil]")) return true;
  // De focus op de schil eromheen – het paneel van `Dialog`, dat bij openen de focus krijgt – telt
  // ook: anders deden Escape en de sneltoetsen niets tot je eerst ergens in het artefact klikte.
  return !!doel.querySelector("[data-artefact]");
}

/** Afronden is een expliciete handeling van de jurist: "alle elementen beslist" is niet hetzelfde
 *  als tevreden zijn. Afronden zet de hele annotatie op slot, dus dit is óók de enige weg terug —
 *  heropenen kan altijd, want een knop die niet terug kan durft niemand te gebruiken. Bij een
 *  gepromoveerd document (in de graaf) is er niets meer te wisselen. */
/** De kop van een annotatie (`PaneelKop`): de status links, afronden rechts, verwijderen in het menu ⋯.
 *  Eén component voor de tab Tekst (hier) en de tab Graaf (`NodeAnnotatiePaneel`), zodat de kop bij een tabwissel
 *  niet springt. Een fout landt via `onFout` in de melding van de tab die openstaat. */
export function AnnotatieKop({ doc, opschrift, pagina, opPagina = false, opnemen, onder, balk, vraag, extraStatus, onStatus, onVerwijder, verwijderImpact, onFout }: {
  doc: AnnotatieDocument;
  opschrift: string;
  pagina?: string;
  /** Op de eigen pagina (`/annotaties/node`): *Annotatie accorderen* in de maat van *Bespreek met Lex* ernaast. */
  opPagina?: boolean;
  /** De bronnode voor *Opnemen in werkgebied…* in het menu ⋯ (op de eigen pagina). */
  opnemen?: string;
  onder?: ReactNode;
  balk?: ReactNode;
  vraag?: ReactNode;
  /** Een tweede label naast de status (de maat per bepaling). */
  extraStatus?: ReactNode;
  onStatus?: (status: "geaccordeerd" | "in_review") => Promise<void>;
  onVerwijder?: () => Promise<void>;
  verwijderImpact?: () => Promise<VerwijderImpact>;
  onFout: (fout: string | null) => void;
}) {
  const [statusBezig, setStatusBezig] = useState(false);
  // De bevestiging staat buiten het menu: dat gaat dicht bij de klik, het venster moet blijven.
  const [bevestig, setBevestig] = useState(false);
  const [opnemenOpen, setOpnemenOpen] = useState(false);

  /** Afronden of heropenen. De fout landt in dezelfde melding als de beslissingen – de jurist hoeft
   *  niet op twee plekken te kijken. */
  async function zetStatus(status: "geaccordeerd" | "in_review") {
    if (!onStatus) return;
    onFout(null);
    setStatusBezig(true);
    try {
      await onStatus(status);
    } catch (e) {
      onFout(foutTekst(e, "De status is niet gewijzigd."));
    } finally {
      setStatusBezig(false);
    }
  }

  return (
    // De vaste kop (8 nov 2026): titel met ↗ ⋯ ✕ rechtsboven, daaronder de status links en afronden rechts. Verwijderen
    // staat in het menu ⋯: in een paneel van 360 px braken ze anders af naar een derde rij. Elke
    // gebruiker mag verwijderen, ook op een afgeronde annotatie; de audit legt vast wie het deed. Het venster
    // `VerwijderBevestiging` noemt vooraf wat er naar de prullenbak gaat.
    <>
    <PaneelKop soort={ARTEFACT_SOORT_LABEL.annotatie} titel={opschrift} pagina={pagina} onder={onder} balk={balk} vraag={vraag} opPagina={opPagina}
      status={<span className="flex min-w-0 items-center gap-1.5">
        <StandLabel stand={doc.stand} />{extraStatus}</span>}
      hoofdactie={onStatus && <StatusKnop status={doc.status} bezig={statusBezig} onZet={zetStatus} opPagina={opPagina} />}
      // Zonder handeling geen menu: een leeg ⋯ is een knop die niets doet.
      menu={(opnemen || onVerwijder) ? (sluit) => <>
        {opnemen && <MenuOpnemen onKies={() => { sluit(); setOpnemenOpen(true); }} />}
        {onVerwijder && <MenuKnop gevaar icoon={<Prullenbak />} ariaLabel={verwijderLabel("annotatie")}
          onClick={() => { onFout(null); sluit(); setBevestig(true); }}>Verwijderen…</MenuKnop>}
      </> : undefined} />
    {opnemenOpen && opnemen && <OpnemenVenster bronIri={opnemen} titel={opschrift} onSluit={() => setOpnemenOpen(false)} />}
    {bevestig && onVerwijder && (
      // Het venster noemt wat er verloren gaat; een fout blijft in het venster staan.
      <VerwijderBevestiging bepaling={opschrift} haalImpact={verwijderImpact} onVerwijder={onVerwijder}
        onSluit={() => setBevestig(false)} />
    )}
    </>
  );
}

function StatusKnop({
  status, bezig, onZet, opPagina,
}: {
  status: DocumentStatus;
  opPagina: boolean;
  bezig: boolean;
  onZet: (status: "geaccordeerd" | "in_review") => void;
}) {
  if (status === "gepromoveerd") return null;
  const afgerond = status === "geaccordeerd";
  return (
    <button
      type="button"
      disabled={bezig}
      onClick={() => onZet(afgerond ? "in_review" : "geaccordeerd")}
      data-status-knop
      className={`${knopKlasse("secondary", "sm")} ${opPagina ? "w-full sm:w-auto" : ""}`}
    >
      {bezig ? "Bezig…" : afgerond ? "Heropenen" : "Annotatie accorderen"}
    </button>
  );
}


/** Markeringen bij een oudere versie van de wettekst: alleen-lezen, ingeklapt.
 *
 *  Weggooien zou het oordeel van een jurist wissen; tussen de actuele markeringen laten staan zou ze
 *  laten lijken op werk dat nog gedaan moet worden, en in de tekst laten oplichten zou een fragment
 *  aanwijzen dat er zo niet meer staat. */
function Historie({ elementen }: { elementen: AnnotatieElement[] }) {
  return (
    <Uitklap vorm="kader" samenvatting={<>Historie – tekst gewijzigd ({elementen.length})</>}>
      <p className="mt-2 text-xs text-faint">
        Deze markeringen horen bij een eerdere versie van de wettekst. Het oordeel dat er destijds
        over werd geveld staat erbij; wijzigen kan niet meer.
      </p>
      <ul className="mt-2 space-y-1.5">
        {elementen.map((el) => (
          <li key={el.id} className="flex flex-wrap items-baseline gap-1.5 text-xs text-muted">
            <span className={`shrink-0 rounded px-1 text-2xs ${jasStyle(el.klasse)}`}>{el.klasse}</span>
            <span className="line-through decoration-faint">“{el.tekst}”</span>
            <span className="text-faint">· {LIFECYCLE_LABEL[el.lifecycle] ?? el.lifecycle}</span>
          </li>
        ))}
      </ul>
    </Uitklap>
  );
}
