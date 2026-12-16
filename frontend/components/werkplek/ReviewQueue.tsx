"use client";

import { tijd } from "@/lib/datum";
import { Leeg } from "@/components/ui/Leeg";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import type { Onderwerp } from "@/lib/vraagLex";
import { BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { IcoonBevestig } from "@/components/ui/IcoonBevestig";
import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { LIFECYCLE_LABEL, groeneVoorstellen, isBeslist, slotVan, type ReviewFilter } from "@/lib/annotatie";
import { BevestigKnop } from "@/components/ui/BevestigKnop";
import { ChevronOmlaag, Ruit, Vinkje, Waarschuwing } from "@/components/ui/Icoon";
import { Meter } from "@/components/ui/Meter";
import { JAS_KLASSEN, JAS_SUBTYPEN, jasStyle } from "@/lib/jas";
import { redenVoorAlternatief } from "@/lib/waarom";
import { useVerklaringen, WaaromUitklap } from "@/components/annotaties/WaaromUitklap";
import type { AnnotatieElement, BeslissingInvoer, ReviewReason, Wijziging } from "@/lib/types";
import { elementPad } from "@/lib/werkgebiedPaden";
import { KlasseLabel, PassageCitaat, StatusLabel } from "@/components/ui/Lijst";
import { RIJ_GEDIMD, RIJ_KADER } from "@/components/ui/Pagina";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { knopKlasse } from "@/components/ui/Button";
import { focusBijOpenen } from "@/lib/focusBijOpenen";

const REDENEN: { waarde: ReviewReason; label: string }[] = [
  { waarde: "verkeerde_klasse", label: "verkeerde klasse" },
  { waarde: "bron_gemist", label: "bron gemist" },
  { waarde: "tekst", label: "tekst onjuist" },
  { waarde: "interpretatie", label: "interpretatie" },
  { waarde: "onvoldoende_context", label: "onvoldoende context" },
  { waarde: "anders", label: "anders" },
];

// Het aandacht-niveau is de dragende visuele as: het kleurt de linker-accentrand, een zachte tint en
// een badge op de kaart. Alle kleuren via de aandacht-design-tokens, geen rauwe Tailwind-kleuren
// buiten de huisstijl.
//
// Dit was een rondje van 8px zonder tekst, met de betekenis alleen in een `title`/`aria-label`. Wie
// de kleurcode niet kent zag dus een stip en verder niets. Nu is het een **badge met tekst**, in dezelfde vorm als de documentstatus
// ("In behandeling", `ArtefactInhoud`): één badgevorm in de hele app.
//
// De achtergrond staat op volle sterkte terwijl de kaart eronder dezelfde tint op 40% draagt – dat
// verschil plus de rand maakt de badge zichtbaar binnen zijn eigen kleurfamilie.
const AANDACHT: Record<string, { toon: "groen" | "geel" | "rood"; label: string; rand: string; tint: string }> = {
  groen: { toon: "groen", label: "Nagekeken door Lex", rand: "border-l-aandacht-groen-rand", tint: "bg-aandacht-groen-bg/40" },
  geel: { toon: "geel", label: "Keuze voor jou", rand: "border-l-aandacht-geel-rand", tint: "bg-aandacht-geel-bg/40" },
  rood: { toon: "rood", label: "Waarschijnlijk fout", rand: "border-l-aandacht-rood-rand", tint: "bg-aandacht-rood-bg/40" },
};

// Geen badge betekent: een gewoon voorstel van Lex. De annotatieketen (ADR-001) zet alleen
// `aandacht` als er iets te zeggen valt – geel is een keuze die bij de jurist ligt (twijfel die de
// reviewer niet besliste), groen een twijfelgeval dat de gerichte review bevestigde. Een badge
// "Niet beoordeeld" voor elementen zonder oordeel zou op elk onbetwist voorstel staan.

// De aandacht is een label (`StatusLabel`), net als de documentstatus in `ArtefactInhoud`: één vormtaal.

// De hoofdactie is lintblauw, net als elke andere primaire knop in de app (`ui/Button.tsx`), en de
// tweede keuze een outline. Dit was volvlak groen en volvlak hemelblauw: statuskleuren, die naast de
// gedempte tinten van een reviewkaart schreeuwen. Zo draagt de kaart alleen nog kleur waar die
// betekenis heeft – het aandacht-rondje, de JAS-badges en de rand.
const KNOP_TWEEDE = "border border-lint bg-paper text-lint hover:bg-surface";
// Klikdoelen halen minimaal 24x24 CSS-px (WCAG 2.2 AA, 2.5.8) en groeien op aanraakschermen naar
// 44px – het AAA-niveau (2.5.5) dat NL Design System voor overheidsdiensten aanhoudt.
const KNOP_BASIS =
  "focus-ring inline-flex min-h-[24px] items-center rounded-knop-xs px-2.5 py-1.5 text-xs font-medium " +
  "transition coarse:min-h-[44px] disabled:opacity-50";
const CHIP =
  "focus-ring inline-flex min-h-[24px] items-center rounded-knop-xs border border-line px-2.5 py-0.5 " +
  "text-2xs text-ink transition hover:border-lint hover:bg-surface coarse:min-h-[44px] disabled:opacity-50";

/** Wie dit element maakte en wat ermee gebeurde, in mensentaal.
 *
 *  De lifecycle-namen (`voorgesteld`/`edited`) zijn machinetaal; de jurist wil weten
 *  van wie het element komt en of hij er al iets mee deed. Het volledige spoor staat in het auditlog. */
/** Waar de markering vandaan komt, voor de metaregel. Het oordeel (akkoord, verworpen) staat als `StatusLabel` in de kop,
 *  zoals bij een passage van een begrip; hier niet nog eens. */
function herkomstRegel(el: AnnotatieElement): string {
  if (el.herkomst === "mens") return "door jou gemarkeerd";
  if (el.gewijzigd_door === "mens") return "door jou aangepast";
  return "voorstel van Lex";
}

function tijdstip(el: AnnotatieElement): string {
  const laatste = el.beslissingen[el.beslissingen.length - 1];
  if (!laatste?.tijd) return "";
  return tijd(laatste.tijd);
}

/** Een toelichting of opmerking ter plekke bewerken (`components/ui/Bewerkbaar`): Enter of *Opslaan* bewaart,
 *  Escape of *Annuleren* annuleert.
 *
 *  Leegmaken van een gevulde waarde is óók een wijziging, maar wél een die je met één misklik maakt.
 *  Die vraagt daarom een bevestiging – de enige rem die er is, want er is geen undo. */
function InlineVeld({
  waarde,
  placeholder,
  onBewaar,
}: {
  waarde: string;
  placeholder: string;
  onBewaar: (nieuw: string) => Promise<void> | void;
}) {
  // Eén manier van bewerken (4 nov 2026): ter plekke, met Annuleren · Opslaan; Escape annuleert, Enter slaat op.
  // Niet meer opslaan bij wegklikken – dat deed niets wat je zag, en een misklik werd een revisie.
  const [wisBevestiging, setWisBevestiging] = useState(false);
  const bw = useBewerken({
    begin: waarde,
    opslaan: async (nieuw: string) => {
      const t = nieuw.trim();
      if (!t && waarde) { setWisBevestiging(true); return; }
      await onBewaar(t);
    },
  });

  if (wisBevestiging) {
    return (
      <button
        type="button"
        ref={focusBijOpenen}
        onClick={async () => {
          setWisBevestiging(false);
          await onBewaar("");
        }}
        onBlur={() => setWisBevestiging(false)}
        className={`${CHIP} border-fout text-fout`}
      >
        Toelichting wissen?
      </button>
    );
  }

  if (!bw.open) {
    return (
      <button
        type="button"
        onClick={bw.start}
        className={`focus-ring min-h-[24px] w-full rounded px-1 py-0.5 text-left transition hover:bg-surface coarse:min-h-[44px] ${waarde ? "" : "text-faint"}`}
      >
        {waarde || placeholder}
      </button>
    );
  }

  return (
    <div data-bewerken>
      <input
        ref={focusBijOpenen}
        value={bw.concept}
        onChange={(e) => bw.zet(e.target.value)}
        onKeyDown={bw.toetsen(true)}
        placeholder={placeholder}
        className="min-h-[24px] w-full rounded-field border border-lint bg-paper px-2 py-1 text-xs text-ink focus:outline-none coarse:min-h-[44px]"
      />
      <BewerkVoet onAnnuleer={bw.annuleer} onOpslaan={() => void bw.slaOp()} bezig={bw.bezig} gewijzigd={bw.gewijzigd} fout={bw.fout} />
    </div>
  );
}

function DecisionCard({
  el,
  actief,
  onKies,
  onBeslissing,
  onVerwijder,
  zwevend,
  open,
  onOpen,
  onAkkoord,
  vraag,
  extra,
  docVergrendeld,
  toonLid,
  tourAnker,
}: {
  el: AnnotatieElement;
  actief: boolean;
  onKies: () => void;
  onBeslissing: (req: BeslissingInvoer) => Promise<void>;
  /** Alleen bij een eigen markering: die kun je écht wissen. Weglaten verbergt de wisknop. */
  onVerwijder?: () => Promise<void>;
  /** Het fragment is niet (meer) letterlijk in de wettekst te vinden – dan valt de markering weg. */
  zwevend?: boolean;
  /** Welke bedieningsrij openstaat. Van buitenaf gestuurd zodat het toetsenbord (`c`/`x`) hem ook
   *  kan openen – en zodat er nooit twee kaarten tegelijk een rij open hebben staan. */
  open: OpenRij;
  onOpen: (rij: OpenRij) => void;
  /** Goedkeuren. Loopt langs de lijst-eigenaar zodat de knop en de `a`-toets hetzelfde doen —
   *  inclusief het doorspringen naar het volgende element dat nog aandacht vraagt. */
  onAkkoord: () => Promise<void>;
  /** Zet een vraag over dít element klaar in het centrale chatvenster. Weglaten verbergt de knop. */
  /** De markering als onderwerp van *Vraag Lex* (`VraagLexKnop`); zonder geen knop. */
  vraag?: Onderwerp;
  /** Een blok in de uitgeklapte kaart, onder de alternatieven: de relaties van het element (ADR-011). */
  extra?: ReactNode;
  /** De hele annotatie is afgerond: dan ligt ook het opmerkingveld stil, want de api weigert élke
   *  mutatie tot het document heropend wordt. */
  docVergrendeld?: boolean;
  /** Beslaat het document meer dan één lid? Zo niet, dan staat het lid al in de kop van het artefact
   *  en herhaalt elke kaart dezelfde mededeling. */
  toonLid?: boolean;
  /** Draagt deze kaart het anker van de rondleiding? Dat is de geselecteerde kaart, en zolang er
   *  niets geselecteerd is de bovenste – de rondleiding moet één element aanwijzen, niet elf. Het
   *  volgt de selectie omdat het gat in de dimlaag eraan hangt: bleef het op de bovenste staan, dan
   *  bracht `j`/`k` je naar een kaart die door de dimlaag werd afgedekt, en was daar niets meer te
   *  doen. */
  tourAnker?: boolean;
}) {
  const [notitie, setNotitie] = useState(false);
  const palet = open === "klasse";
  const verwerpOpen = open === "verwerp";
  const [bezig, setBezig] = useState(false);
  const kaartRef = useRef<HTMLDivElement>(null);

  const beslist = isBeslist(el);
  // Sloten met een verschillend bereik: een eindoordeel op dít element bevriest de inhoud maar laat
  // heropenen en een kanttekening toe; een afgeronde laag of document, of een verouderd element, bevriest
  // alles. `slot` is wat de bediening uitschakelt, `elVergrendeld` haalt de Heropenen-knop tevoorschijn.
  const elementSlot = el.slot ?? slotVan(el);
  const elVergrendeld = elementSlot === "element";
  const slot = elementSlot !== "geen" || !!docVergrendeld;
  const notitieDicht = !!docVergrendeld || elementSlot === "laag" || elementSlot === "alleen-lezen";
  const aandacht = el.aandacht ? AANDACHT[el.aandacht] : null;
  const eigen = el.herkomst === "mens";
  const verklaringen = useVerklaringen();
  const gedegradeerd = !!el.trace?.kandidaat?.gedegradeerd;
  // Alleen de kaart waaraan je werkt toont zijn details. Alles altijd tonen kostte drie kaarten per
  // scherm; zo passen er tien in en blijft de lijst te overzien.
  const uitgeklapt = actief;

  // Klik je een markering in de tekst aan, dan hoort de bijbehorende kaart in beeld te komen – de
  // tegenhanger van het in beeld scrollen van de markering in `DocumentPaneel`.
  useEffect(() => {
    if (!actief || !kaartRef.current) return;
    const rustig = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    kaartRef.current.scrollIntoView({ block: "nearest", behavior: rustig ? "auto" : "smooth" });
  }, [actief]);

  // Selectie kwijt? Dan ook het opmerkingveld dicht. Tijdens het renderen bijstellen (het
  // gedocumenteerde React-patroon voor "state afstemmen op een gewijzigde prop") in plaats van in een
  // effect: zo is er geen tussenframe met een open veld op een kaart waar je niet meer aan werkt.
  const [vorigActief, setVorigActief] = useState(actief);
  if (vorigActief !== actief) {
    setVorigActief(actief);
    if (!actief) setNotitie(false);
  }

  async function verstuur(req: BeslissingInvoer) {
    setBezig(true);
    try {
      await onBeslissing(req);
      onOpen("geen");
    } catch {
      // De melding staat al boven de lijst (het artefact vangt hem); hier alleen zorgen dat de kaart
      // uit zijn bezig-stand komt en de rij open blijft, zodat je het opnieuw kunt proberen.
    } finally {
      setBezig(false);
    }
  }

  /** Open een bedieningsrij op DEZE kaart.
   *
   *  De rij hangt aan de actieve kaart (`open={el.id === actiefId ? … : "geen"}`), en de knoppen
   *  stoppen hun klik zodat de kaart-onClick niet ook nog vuurt. Gevolg: op een niet-actieve kaart
   *  gebeurde er zichtbaar niets – en klapte het palet open op de kaart die wél actief was. Eerst
   *  selecteren dus. Alleen als de kaart het nog niet is: `onKies` is een toggle, en op de actieve
   *  kaart zou hij de selectie juist opheffen.
   */
  function openRij(rij: OpenRij) {
    if (!actief) onKies();
    onOpen(rij);
  }

  /** Eén wijziging wegschrijven – geen dropdown, geen opslaan-knop.
   *
   *  De `review_reason` gaat niet mee: die leidt de server af uit de diff die hij zelf berekent.
   *  Een reden die de server niet kan toetsen hoort niet in een auditspoor. Bij verwerpen blijft de reden wél een vraag aan de jurist – die informatie
   *  staat in geen enkele diff.
   */
  async function wijzig(w: Wijziging) {
    await verstuur({ type: "edit", wijziging: w });
  }

  const k: KaartStand = { slot, palet, verwerpOpen, bezig, setBezig, beslist, eigen, elVergrendeld, docVergrendeld: !!docVergrendeld,
    aandacht, gedegradeerd, toonLid: !!toonLid };

  return (
    <div
      ref={kaartRef}
      data-tour={tourAnker ? "review-kaart" : undefined}
      data-review-kaart={el.id}
      // Kiezen met de muis is gemak: alles op de kaart is ook met een echte knop te bereiken.
      role="presentation"
      onClick={onKies}
      // Hetzelfde kader als een rij bij een begrip of regel (`RIJ_KADER`); de linkerrand draagt de aandacht (🟢🟡🔴).
      className={`${RIJ_KADER} border-l-4 transition ${
        beslist ? `${RIJ_GEDIMD} border-l-line` : aandacht ? `${aandacht.rand} ${aandacht.tint}` : "border-l-line"
      } ${actief ? "border-lint ring-1 ring-lint" : ""}`}
    >
      <KaartKop el={el} k={k} openRij={openRij} verstuur={verstuur} onAkkoord={onAkkoord} />
      {/* Het subtype hoort bij de klasse (`JAS_SUBTYPEN`): bij een Tijdsaanduiding zegt het of zij een parameter of een
          variabele verbijzondert, en daarmee welke relaties zij mag aangaan (H2:107; de relatiecatalogus). In het palet
          te kiezen, met dezelfde chips als de filters; een tweede klik op het gekozen subtype maakt het weer onbepaald. */}
      {el.jas_subtype && !(k.palet && !k.slot) && (
        <p className="mt-1 text-3xs text-muted">Subtype: <span className="text-ink">{el.jas_subtype}</span></p>
      )}
      {k.palet && !k.slot && (JAS_SUBTYPEN[el.klasse] ?? []).length > 0 && (
        <div className="mt-2" role="presentation" onClick={(e) => e.stopPropagation()}>
          <KeuzeRij label="Subtype">
            <span className="self-center text-3xs text-muted">Subtype</span>
            {JAS_SUBTYPEN[el.klasse].map((st) => (
              <FilterChip key={st} gekozen={el.jas_subtype === st} disabled={k.bezig}
                onKies={() => void wijzig({ jas_subtype: el.jas_subtype === st ? "" : st })}>
                {st}
              </FilterChip>
            ))}
          </KeuzeRij>
        </div>
      )}
      {k.palet && !k.slot && (
        <div className="mt-2 flex flex-wrap gap-1" role="presentation" onClick={(e) => e.stopPropagation()}>
          {JAS_KLASSEN.filter((klasse) => klasse !== el.klasse).map((klasse) => (
            <button
              key={klasse}
              type="button"
              disabled={k.bezig}
              onClick={() => void wijzig({ klasse })}
              className={`focus-ring inline-flex min-h-[28px] items-center rounded-knop-xs border px-2 py-0.5 text-xs transition coarse:min-h-[44px] disabled:opacity-50 ${jasStyle(klasse)}`}
            >
              {klasse}
            </button>
          ))}
        </div>
      )}

      {k.verwerpOpen && !k.slot && <VerwerpRij k={k} onVerwijder={onVerwijder} onOpen={onOpen} verstuur={verstuur} />}

      <PassageCitaat data-kaart-citaat tekst={el.tekst} className="mt-2" />

      {/* Een markering die niet in de tekst te vinden is, mag niet stilzwijgend uit de weergave
          verdwijnen. Dan lijkt hij weg terwijl hij er nog is – zeg het gewoon. */}
      {zwevend && (
        <p className="mt-1.5 flex items-center gap-1 text-xs text-aandacht-geel-tekst">
          <Waarschuwing /> Niet terug te vinden in de tekst – pas het fragment aan of
          verwerp de markering.
        </p>
      )}

      {uitgeklapt && <KaartDetails el={el} slot={k.slot} bezig={k.bezig} wijzig={wijzig} verstuur={verstuur} extra={extra} vraag={vraag}
        verklaringen={verklaringen} />}

      <KaartMeta el={el} uitgeklapt={uitgeklapt} notitieDicht={notitieDicht} notitie={notitie} setNotitie={setNotitie} verstuur={verstuur} />
    </div>
  );
}

/** Wat de onderdelen van een reviewkaart delen: de sloten, welke rij openstaat en of er een handeling loopt. */
interface KaartStand {
  slot: boolean; palet: boolean; verwerpOpen: boolean; bezig: boolean; setBezig: (b: boolean) => void; beslist: boolean;
  eigen: boolean; elVergrendeld: boolean; docVergrendeld: boolean; aandacht: (typeof AANDACHT)[keyof typeof AANDACHT] | null;
  gedegradeerd: boolean; toonLid: boolean;
}

/** De kop van een reviewkaart: aandacht en lid, de klasse (een knop, op slot een label) en de acties. */
function KaartKop({ el, k, openRij, verstuur, onAkkoord }: {
  el: AnnotatieElement; k: KaartStand; openRij: (rij: OpenRij) => void; verstuur: (req: BeslissingInvoer) => Promise<void>;
  onAkkoord: () => Promise<void>;
}) {
  const { slot, palet, verwerpOpen, bezig, setBezig, beslist, eigen, elVergrendeld, docVergrendeld, aandacht, gedegradeerd, toonLid } = k;
  return (<>
      {/* De kop in twee lagen, en op `sm:` weer op één regel.
          Op één regel vecht alles om dezelfde ruimte: een lange klassenaam ("Parameter en
          parameterwaarde") duwt het lidnummer naar een eigen regel en perst Akkoord en het kruisje
          tegen de kaartrand. Daarom staan links de korte, voorspelbare dingen (aandacht, lid) mét de acties, en krijgt de
          klassebadge daaronder de volle breedte. Op een breed scherm past het weer naast elkaar —
          hetzelfde patroon als `ui/ButtonRow`: mobiel gestapeld, `sm:` naast elkaar. */}
      <div className="flex flex-wrap items-center gap-1.5 sm:flex-nowrap sm:items-start sm:gap-2">
        {/* `min-w-0`: zonder dit rekt een brede klassenaam deze kant alsnog op. */}
        {/* `sm:min-h-[24px]`: even hoog als het klasselabel en de knoppen, zodat "lid 1" op dezelfde lijn staat. */}
        <span className="order-1 flex min-w-0 flex-wrap items-center gap-1.5 sm:min-h-[24px]">
          {aandacht && (
            <StatusLabel toon={aandacht.toon} uitleg={el.review_uitleg || undefined}>{aandacht.label}</StatusLabel>
          )}
          {/* Zonder zinsontleding zag de keten minder; dat weegt mee in hoe je het voorstel leest. */}
          {gedegradeerd && (
            <StatusLabel uitleg="Beoordeeld zonder zinsontleding: alleen de woordpatronen spraken mee">gedegradeerd</StatusLabel>
          )}
          {/* Twijfel is geen bezwaar: de annoteerder zag twee plausibele klassen. Maak je zoiets
              automatisch geel, dan valt een écht aandachtspunt niet meer op tussen de
              disambiguaties. Neutraal merkje dus, geen kleur uit de aandacht-as. */}
          {!el.aandacht && el.alternatieven.length > 0 && (
            <span role="img" title="Twijfel tussen klassen – zie de alternatieven" aria-label="twijfel"
                  className="text-xs text-muted"><Ruit /></span>
          )}
          {/* Het lid alleen als het document méér dan één lid beslaat; anders staat het al in de kop
              van het artefact ("artikel 9 lid 1") en herhaalt elke kaart dezelfde mededeling. */}
          {toonLid && el.lid && <span className="text-3xs text-muted">lid {el.lid}</span>}
        </span>

        {/* De klasse ís de knop: klikken opent het palet, klikken op een klasse is de wijziging.
            Op slot is het geen knop meer maar een badge – géén `disabled` knop, want die leest als
            "tijdelijk kapot" terwijl er niets kapot is; er is alleen eerst iets anders nodig. */}
        {/* `w-full` op mobiel dwingt de wrap: de klasse krijgt zo een eigen regel ónder de meta en de
            acties. Op `sm:` valt dat weg en schuift hij ertussen. */}
        <span className="order-3 flex w-full min-w-0 sm:order-2 sm:w-auto sm:flex-1">
          {/* Op slot de klasse als `KlasseLabel`, het label van de passages bij een begrip en een regel. */}
          {slot ? (
            <KlasseLabel klasse={el.klasse}>{el.klasse}</KlasseLabel>
          ) : (
            <button
              type="button"
              disabled={bezig}
              onClick={(e) => {
                e.stopPropagation();
                openRij(palet ? "geen" : "klasse");
              }}
              title={el.klasse ? "Andere klasse kiezen" : "Nog geen klasse gekozen – kies er een"}
              // Klikbaar, dus de vorm van een knop (een rechthoek), niet van een label (een pil): de vormgevingsregel van
              // 5 nov 2026, `app/knoppen.test.ts`. Op slot is het geen knop meer en wel de pil (`KlasseLabel`).
              className={`focus-ring inline-flex min-h-[24px] max-w-full items-center whitespace-normal rounded px-2 py-0.5 text-left text-xs font-semibold leading-tight transition hover:ring-1 hover:ring-lint coarse:min-h-[44px] disabled:opacity-50 ${jasStyle(el.klasse)}`}
            >
              {el.klasse || "Kies een klasse"} <ChevronOmlaag className="ml-0.5 shrink-0 opacity-70" />
            </button>
          )}
        </span>

        {/* `ml-auto` duwt de acties op mobiel naar rechts op dezelfde regel als de aandacht-badge;
            op `sm:` doet de flex-verdeling dat al. */}
        <span
          className="order-2 ml-auto flex shrink-0 items-center gap-1 sm:order-3 sm:ml-0"
          role="presentation" onClick={(e) => e.stopPropagation()}
        >
          {/* Het oordeel als `StatusLabel`, zoals bij een passage van een begrip of een drager van een regel. */}
          {beslist && (
            <StatusLabel toon={el.lifecycle === "rejected" ? "rood" : "groen"}>{LIFECYCLE_LABEL[el.lifecycle] ?? el.lifecycle}</StatusLabel>
          )}
          {/* Het icoon-idioom (spoor I4): het vinkje wordt bij de eerste klik groen *Akkoord?*, de tweede beslist.
              Akkoord op een voorstel zonder klasse kan niet: er is nog niets om mee in te stemmen. */}
          {!slot && (
            <IcoonBevestig soort="akkoord" label="Akkoord"
              disabled={bezig || !el.klasse}
              titel={el.klasse ? "Akkoord" : "Kies eerst een klasse"}
              onBevestig={async () => {
                setBezig(true);
                try {
                  await onAkkoord();
                } catch {
                  /* de melding staat boven de lijst */
                } finally {
                  setBezig(false);
                }
              }} />
          )}
          {/* De weg terug. Zonder deze knop is een akkoord een doodlopende weg: de bediening ligt
              stil en er is niets dat hem weer aanzet. Tweede keuze qua vorm – heropenen is een
              correctie, geen hoofdactie. */}
          {elVergrendeld && !docVergrendeld && (
            <button
              type="button"
              disabled={bezig}
              onClick={() => void verstuur({ type: "heropen" })}
              title="Terugzetten in de review, zodat je hem weer kunt wijzigen"
              className={`${KNOP_BASIS} ${KNOP_TWEEDE}`}
            >
              Heropenen
            </button>
          )}
          {!slot && (!beslist || eigen) && (
            <button
              type="button"
              disabled={bezig}
              onClick={() => openRij(verwerpOpen ? "geen" : "verwerp")}
              aria-label={eigen ? "Markering wissen" : "Voorstel verwerpen"}
              title={eigen ? "Wissen" : "Verwerpen"}
              className="focus-ring inline-flex min-h-[24px] min-w-[24px] items-center justify-center rounded-knop-xs p-1.5 text-muted transition hover:bg-surface hover:text-fout coarse:min-h-[44px] coarse:min-w-[44px]"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          )}
        </span>
      </div>

  </>);
}

/** Wissen (eigen markering) of verwerpen (agent-voorstel): hetzelfde gebaar, twee uitkomsten. Wissen is onomkeerbaar –
 *  vandaar de tweede klik in plaats van een dialoog. Bij verwerpen is de reden echte informatie die alleen de mens heeft;
 *  die is niet af te leiden. */
function VerwerpRij({ k, onVerwijder, onOpen, verstuur }: {
  k: KaartStand; onVerwijder?: () => Promise<void>; onOpen: (rij: OpenRij) => void;
  verstuur: (req: BeslissingInvoer) => Promise<void>;
}) {
  const { bezig, setBezig, eigen } = k;
  return (
        <div className="mt-2 flex flex-wrap items-center gap-1.5" role="presentation" onClick={(e) => e.stopPropagation()}>
          {eigen ? (
            <button
              type="button"
              disabled={bezig || !onVerwijder}
              onClick={async () => {
                setBezig(true);
                try {
                  await onVerwijder?.();
                } catch {
                  /* de melding staat boven de lijst */
                } finally {
                  setBezig(false);
                  onOpen("geen");
                }
              }}
              className={`${CHIP} border-fout font-medium text-fout`}
            >
              Wissen?
            </button>
          ) : (
            <>
              <span className="text-2xs text-muted">Verwerpen – waarom?</span>
              {REDENEN.map((r) => (
                <button
                  key={r.waarde}
                  type="button"
                  disabled={bezig}
                  onClick={() => void verstuur({ type: "reject", review_reason: r.waarde })}
                  className={CHIP}
                >
                  {r.label}
                </button>
              ))}
            </>
          )}
        </div>
  );
}

/** De uitgeklapte kaart: toelichting, de uitleg van de review, waarom, de pagina, de alternatieven en grenzen, de relaties
 *  en *Vraag Lex*. */
function KaartDetails({ el, slot, bezig, wijzig, verstuur, extra, vraag, verklaringen }: {
  el: AnnotatieElement; slot: boolean; bezig: boolean; wijzig: (w: Wijziging) => Promise<void>;
  verstuur: (req: BeslissingInvoer) => Promise<void>; extra?: ReactNode; vraag?: Onderwerp;
  verklaringen: ReturnType<typeof useVerklaringen>;
}) {
  return (<>
      {(
        <div className="mt-1.5 text-xs text-muted" role="presentation" onClick={(e) => e.stopPropagation()}>
          {slot ? (
            el.toelichting && <p className="px-1 py-0.5">{el.toelichting}</p>
          ) : (
            <InlineVeld
              waarde={el.toelichting}
              placeholder="Toelichting toevoegen…"
              onBewaar={(nieuw) => wijzig({ toelichting: nieuw })}
            />
          )}
        </div>
      )}

      {/* De uitleg van de gerichte review bij een twijfelgeval (resolver, ADR-001). */}
      {el.review_uitleg && <p className="mt-1 text-xs italic text-muted">Review: {el.review_uitleg}</p>}

      {<WaaromUitklap el={el} />}
      {/* Het element heeft een eigen pagina (spoor G3): bronvoorkomen, classificatie en beoordeling. */}
      {(
        <Link href={elementPad(el.id)} data-element-pagina-link={el.id}
          className="focus-ring mt-1 inline-block rounded text-xs font-medium text-lint hover:underline">
          Open als pagina
        </Link>
      )}

      {!slot && el.alternatieven.length > 0 && (
        <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-muted" role="presentation" onClick={(e) => e.stopPropagation()}>
          <span>Twijfel – klik om te wisselen:</span>
          {el.alternatieven.map((a) => (
            <button
              key={a.klasse}
              disabled={bezig}
              title={redenVoorAlternatief(el, a.klasse, a.motivatie, verklaringen)}
              onClick={() => void wijzig({ klasse: a.klasse })}
              className={`focus-ring inline-flex min-h-[24px] items-center rounded px-1.5 py-0.5 text-xs font-medium coarse:min-h-[44px] ${jasStyle(a.klasse)} hover:ring-1 hover:ring-lint`}
            >
              {a.klasse}
            </button>
          ))}
        </div>
      )}

      {!slot && (el.grensopties?.length ?? 0) > 0 && (
        <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-muted" role="presentation" onClick={(e) => e.stopPropagation()}>
          <span>Andere grens:</span>
          {el.grensopties!.map((o) => (
            <button key={o.index} type="button" disabled={bezig} title={`Voorgesteld door de keten (${o.soort})`}
              onClick={() => void verstuur({ type: "grens", wijziging: { optie: o.index } as unknown as Wijziging })}
              className={CHIP}>
              “{o.tekst.length > 60 ? o.tekst.slice(0, 57) + "…" : o.tekst}”
            </button>
          ))}
        </div>
      )}

      {extra && <div role="presentation" onClick={(e) => e.stopPropagation()}>{extra}</div>}

      {/* Vragen doe je in het centrale gespreksvenster, niet in een tweede chatje hier: de ene knop (`VraagLexKnop`) zet de
          markering daar als onderwerp, met de suggesties erbij; het antwoord komt in de thread – inclusief bronnen en
          grounding. Buiten de werkplek heeft een markering geen weg, en dan geen knop. */}
      {vraag && <div className="mt-2" role="presentation" onClick={(e) => e.stopPropagation()}><VraagLexKnop onderwerp={vraag} /></div>}

  </>);
}

/** De metaregel zoals onder een rij bij een begrip of regel: een opmerking toevoegen, en herkomst en tijd. */
function KaartMeta({ el, uitgeklapt, notitieDicht, notitie, setNotitie, verstuur }: {
  el: AnnotatieElement; uitgeklapt: boolean; notitieDicht: boolean; notitie: boolean; setNotitie: (n: boolean) => void;
  verstuur: (req: BeslissingInvoer) => Promise<void>;
}) {
  return (<>
      {/* De metaregel zoals onder een rij bij een begrip of regel (`LijstRij`): klein, gedempt, zonder lijn erboven. */}
      <div data-kaart-meta className="mt-1.5 flex items-center justify-between gap-2 text-xs text-muted">
        <span className="min-w-0 flex-1" role="presentation" onClick={(e) => e.stopPropagation()}>
          {!uitgeklapt || notitieDicht ? null : notitie ? (
            <InlineVeld
              waarde=""
              placeholder="Opmerking bij de review…"
              onBewaar={async (tekst) => {
                if (tekst) await verstuur({ type: "comment", comment: tekst });
                setNotitie(false);
              }}
            />
          ) : (
            <button
              type="button"
              onClick={() => setNotitie(true)}
              className="focus-ring inline-flex min-h-[24px] items-center rounded underline-offset-2 hover:underline coarse:min-h-[44px]"
            >
              Opmerking…
            </button>
          )}
        </span>
        <span className="shrink-0">
          {herkomstRegel(el)}
          {tijdstip(el) && ` · ${tijdstip(el)}`}
        </span>
      </div>
  </>);
}

/** Welke bedieningsrij op de actieve kaart openstaat. */
export type OpenRij = "geen" | "klasse" | "verwerp";

const FILTERS: { waarde: ReviewFilter; label: string }[] = [
  { waarde: "alles", label: "Alles" },
  { waarde: "te_beoordelen", label: "Te beoordelen" },
  { waarde: "aandacht", label: "Met aandacht" },
];

export function ReviewQueue({
  elementen,
  getoond,
  filter,
  onFilter,
  actiefId,
  zwevendeIds,
  open,
  onOpen,
  onAkkoord,
  onKies,
  onBeslissing,
  onAkkoordGroen,
  onVerwijder,
  vraagOnderwerp,
  elementExtra,
  docVergrendeld,
  toonLid,
}: {
  /** Alle elementen – voor de tellingen in de kop. */
  elementen: AnnotatieElement[];
  /** De gesorteerde, gefilterde lijst zoals hij getoond wordt. Komt van buiten zodat het toetsenbord
   *  precies dezelfde volgorde doorloopt als je ziet. */
  getoond: AnnotatieElement[];
  filter: ReviewFilter;
  onFilter: (f: ReviewFilter) => void;
  actiefId?: string;
  /** Elementen waarvan het fragment niet in de wettekst te vinden is (berekend door het artefact). */
  zwevendeIds?: Set<string>;
  open: OpenRij;
  onOpen: (rij: OpenRij) => void;
  onAkkoord: (elementId: string) => Promise<void>;
  onKies: (id?: string) => void;
  onBeslissing: (elementId: string, req: BeslissingInvoer) => Promise<void>;
  /** Alle voorstellen zonder twijfel in één handeling. Geel en rood bekijk je één voor één. */
  onAkkoordGroen?: () => Promise<void>;
  /** Eigen markering wissen. Weglaten maakt de lijst alleen-beoordeelbaar. */
  onVerwijder?: (elementId: string) => Promise<void>;
  /** Zet een vraag over een element klaar in het centrale chatvenster. */
  vraagOnderwerp?: (el: AnnotatieElement) => Onderwerp | undefined;
  /** Een blok in de uitgeklapte kaart van een element (`DecisionCard.extra`). */
  elementExtra?: (el: AnnotatieElement) => ReactNode;
  /** De annotatie is afgerond: de hele lijst staat op slot tot hij heropend wordt. */
  docVergrendeld?: boolean;
  /** Zie `Kaart`: alleen tonen als het document meer dan één lid beslaat. */
  toonLid?: boolean;
}) {
  const totaal = elementen.length;
  const beslist = elementen.filter(isBeslist).length;
  const teReviewen = totaal - beslist;
  const metAandacht = elementen.filter((el) => el.aandacht === "rood" || el.aandacht === "geel").length;
  const groen = groeneVoorstellen(elementen).filter((el) => !zwevendeIds?.has(el.id)).length;
  const zwevend = zwevendeIds?.size ?? 0;
  const perc = totaal ? Math.round((beslist / totaal) * 100) : 0;
  const afgerond = totaal > 0 && beslist === totaal;
  // Welke kaart draagt het anker van de rondleiding: de geselecteerde, of de bovenste zolang er niets
  // geselecteerd is. Zie `tourAnker` op de kaart.
  const ankerId = getoond.some((el) => el.id === actiefId) ? actiefId : getoond[0]?.id;

  return (
    <div className="space-y-2.5">
      {/* Voortgang: hoeveel van de N elementen zijn beoordeeld, met een dunne balk. */}
      <div data-tour="review-kop" className="rounded-kaart border border-line bg-surface px-3 py-2.5 shadow-zacht">
        <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
          <span className="text-xs font-medium text-ink">
            Review – {beslist}/{totaal} beoordeeld
          </span>
          {afgerond ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-aandacht-groen-bg px-2 py-0.5 text-3xs font-semibold text-aandacht-groen-tekst">
              <Vinkje /> Alles beoordeeld
            </span>
          ) : (
            <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-3xs text-muted">
              {teReviewen > 0 && <span>{teReviewen} te gaan</span>}
              {zwevend > 0 && (
                <span className="inline-flex items-center gap-1 text-aandacht-geel-tekst">
                  <Waarschuwing /> {zwevend} niet in de tekst
                </span>
              )}
            </span>
          )}
        </div>
        <Meter percentage={perc} label="Voortgang review" afgerond={afgerond} className="mt-2" />

        {/* Drie filters in plaats van een dropdown: bij drie standen is kiezen sneller dan uitklappen. Dezelfde
            `FilterChip` in een `KeuzeRij` als bij de begrippen, de bronnen en de elementen. */}
        <KeuzeRij label="Filter de reviewlijst" className="mt-2.5">
          {FILTERS.map((f) => {
            const aantal =
              f.waarde === "alles" ? totaal : f.waarde === "te_beoordelen" ? teReviewen : metAandacht;
            return (
              <FilterChip key={f.waarde} gekozen={filter === f.waarde} onKies={() => onFilter(f.waarde)}>
                {f.label} ({aantal})
              </FilterChip>
            );
          })}
        </KeuzeRij>
        {onAkkoordGroen && groen > 0 && (
          <BevestigKnop bevestigTekst={`${groen} akkoord?`} onBevestig={onAkkoordGroen}
            titel="Bevestigt de voorstellen zonder twijfel; geel en rood bekijk je één voor één."
            className={`mt-2 ${knopKlasse("secondary", "xs")}`}
            bevestigClassName="border-aandacht-groen-rand text-aandacht-groen-tekst">
            Akkoord met de groene ({groen})
          </BevestigKnop>
        )}

      </div>

      {getoond.length === 0 && (
        <Leeg kader klein>
          Geen elementen in deze selectie.
        </Leeg>
      )}

      {getoond.map((el) => (
        <DecisionCard
          key={el.id}
          tourAnker={el.id === ankerId}
          el={el}
          actief={el.id === actiefId}
          zwevend={zwevendeIds?.has(el.id)}
          open={el.id === actiefId ? open : "geen"}
          onOpen={onOpen}
          onAkkoord={() => onAkkoord(el.id)}
          onKies={() => onKies(el.id)}
          onBeslissing={(req) => onBeslissing(el.id, req)}
          onVerwijder={onVerwijder && el.herkomst === "mens" ? () => onVerwijder(el.id) : undefined}
          vraag={vraagOnderwerp?.(el)}
          extra={el.id === actiefId ? elementExtra?.(el) : undefined}
          docVergrendeld={docVergrendeld}
          toonLid={toonLid}
        />
      ))}
    </div>
  );
}
