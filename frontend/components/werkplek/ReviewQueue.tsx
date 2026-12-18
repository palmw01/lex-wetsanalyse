"use client";

import { tijd } from "@/lib/datum";
import { Leeg } from "@/components/ui/Leeg";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import type { Onderwerp } from "@/lib/vraagLex";
import { BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import { LIFECYCLE_LABEL, groeneVoorstellen, isBeslist, slotVan, type ReviewFilter } from "@/lib/annotatie";
import { BevestigKnop } from "@/components/ui/BevestigKnop";
import { ChevronOmlaag, Vinkje, Waarschuwing } from "@/components/ui/Icoon";
import { Meter } from "@/components/ui/Meter";
import { JAS_KLASSEN, JAS_SUBTYPEN, jasStyle } from "@/lib/jas";
import { redenVoorAlternatief } from "@/lib/waarom";
import { useVerklaringen, WaaromUitklap } from "@/components/annotaties/WaaromUitklap";
import type { AnnotatieElement, BeslissingInvoer, ReviewReason, Wijziging } from "@/lib/types";
import { elementPad } from "@/lib/werkgebiedPaden";
import { KlasseLabel, PassageCitaat, StatusLabel } from "@/components/ui/Lijst";
import { GROEP_LIJST, GroepRij, KnopHelften, RIJ_GEDIMD } from "@/components/ui/Pagina";
import { kortCitaat } from "@/lib/begripVoorstellen";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { Button, SCHERP, knopKlasse } from "@/components/ui/Button";
import { focusBijOpenen } from "@/lib/focusBijOpenen";
import { AFLEIDINGSREGEL, omvattendMetZelfdeUitvoer } from "@/lib/afleiding";
import { LeegWaarde } from "@/components/ui/Leeg";
import { Melding } from "@/components/ui/Melding";

const REDENEN: { waarde: ReviewReason; label: string }[] = [
  { waarde: "verkeerde_klasse", label: "verkeerde klasse" },
  { waarde: "bron_gemist", label: "bron gemist" },
  { waarde: "tekst", label: "tekst onjuist" },
  { waarde: "interpretatie", label: "interpretatie" },
  { waarde: "onvoldoende_context", label: "onvoldoende context" },
  { waarde: "anders", label: "anders" },
];

// Het aandacht-niveau staat als label op de kaart (`StatusLabel`). Tot 17 dec 2026 kleurde het ook de linkerrand en
// tintte het de kaart; een markering is nu een rij zoals op het tabblad Markeringen (besluit gebruiker 17 dec 2026).
//
// Dit was een rondje van 8px zonder tekst, met de betekenis alleen in een `title`/`aria-label`. Wie
// de kleurcode niet kent zag dus een stip en verder niets. Nu is het een **badge met tekst**, in dezelfde vorm als de documentstatus
// ("In behandeling", `ArtefactInhoud`): één badgevorm in de hele app.
const AANDACHT: Record<string, { toon: "groen" | "geel" | "rood"; label: string }> = {
  groen: { toon: "groen", label: "Nagekeken door Lex" },
  geel: { toon: "geel", label: "Keuze voor jou" },
  rood: { toon: "rood", label: "Waarschijnlijk fout" },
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
// Klikdoelen halen minimaal 24x24 CSS-px (WCAG 2.2 AA, 2.5.8) en groeien op aanraakschermen naar
// 44px – het AAA-niveau (2.5.5) dat NL Design System voor overheidsdiensten aanhoudt.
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
      <BewerkVoet conflict={bw.conflict} onAnnuleer={bw.annuleer} onOpslaan={() => void bw.slaOp()} bezig={bw.bezig} gewijzigd={bw.gewijzigd} fout={bw.fout} />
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
  dubbel,
}: {
  el: AnnotatieElement;
  /** De afleidingsregel waar deze binnen ligt met dezelfde uitvoer (`omvattendMetZelfdeUitvoer`). */
  dubbel?: AnnotatieElement | null;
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
    if (!actief) return;
    // De kop van de rij: open is een rij soms hoger dan de kolom, en de kop is wat je moet zien.
    const rij = document.querySelector(`[data-review-kaart="${CSS.escape(el.id)}"] > div`);
    if (!rij) return;
    const rustig = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    rij.scrollIntoView({ block: "nearest", behavior: rustig ? "auto" : "smooth" });
  }, [actief, el.id]);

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
  const lang = el.tekst.length > CITAAT_KORT;

  // Een rij zoals op het tabblad Markeringen (vraag gebruiker 17 dec 2026): dicht het citaat, de herkomst en de labels;
  // open de details en de beslissing. `GroepRij` met `uitklap`, in het kader `GROEP_LIJST` van `ReviewQueue`.
  return (
    <GroepRij
      data-tour={tourAnker ? "review-kaart" : undefined}
      data-review-kaart={el.id}
      className={`transition ${beslist ? RIJ_GEDIMD : ""} ${actief ? "ring-1 ring-inset ring-lint" : ""}`}
      uitklap={{ open: actief, onWissel: onKies, label: `“${kortCitaat(el.tekst, 60)}”: ${el.klasse || "nog geen klasse"}` }}
      titel={<span data-kaart-citaat>“{kortCitaat(el.tekst, CITAAT_KORT)}”</span>}
      sub={[herkomstRegel(el), tijdstip(el), toonLid && el.lid ? `lid ${el.lid}` : ""].filter(Boolean).join(" · ")}
      status={<RijLabels el={el} k={k} zwevend={!!zwevend} />}
      onder={uitgeklapt ? (
        <div className="space-y-2 px-4 pb-3 pt-1">
          <KaartKlasse el={el} k={k} openRij={openRij} wijzig={wijzig} />
          {lang && <PassageCitaat tekst={el.tekst} />}
          {/* Een markering die niet in de tekst te vinden is, mag niet stilzwijgend uit de weergave verdwijnen. */}
          {zwevend && (
            <p className="flex items-center gap-1 text-xs text-aandacht-geel-tekst">
              <Waarschuwing /> Niet terug te vinden in de tekst – pas het fragment aan of verwerp de markering.
            </p>
          )}
          <KaartDetails el={el} slot={k.slot} bezig={k.bezig} wijzig={wijzig} verstuur={verstuur} extra={extra} vraag={vraag}
            verklaringen={verklaringen} dubbel={dubbel} />
          {k.verwerpOpen && !k.slot && <VerwerpRij k={k} onVerwijder={onVerwijder} onOpen={onOpen} verstuur={verstuur} />}
          <KaartBeslissing el={el} k={k} openRij={openRij} verstuur={verstuur} onAkkoord={onAkkoord} />
          <KaartMeta el={el} uitgeklapt={uitgeklapt} notitieDicht={notitieDicht} notitie={notitie} setNotitie={setNotitie} verstuur={verstuur} />
        </div>
      ) : undefined}
    />
  );
}

/** Tot zoveel tekens staat het citaat als titel van de rij; een langer citaat staat open voluit. */
const CITAAT_KORT = 90;

/** Wat de onderdelen van een reviewrij delen: de sloten, welke rij openstaat en of er een handeling loopt. */
interface KaartStand {
  slot: boolean; palet: boolean; verwerpOpen: boolean; bezig: boolean; setBezig: (b: boolean) => void; beslist: boolean;
  eigen: boolean; elVergrendeld: boolean; docVergrendeld: boolean; aandacht: (typeof AANDACHT)[keyof typeof AANDACHT] | null;
  gedegradeerd: boolean; toonLid: boolean;
}

/** De labels van een dichte rij: de klasse, de aandacht en het oordeel. */
function RijLabels({ el, k, zwevend }: { el: AnnotatieElement; k: KaartStand; zwevend: boolean }) {
  return (<>
    {el.klasse ? <KlasseLabel klasse={el.klasse} klein /> : <StatusLabel toon="geel">Geen klasse</StatusLabel>}
    {k.aandacht && <StatusLabel toon={k.aandacht.toon} uitleg={el.review_uitleg || undefined}>{k.aandacht.label}</StatusLabel>}
    {/* Twijfel tussen klassen staat open bij de alternatieven, niet als merkje in de rij (vraag gebruiker 17 dec 2026). */}
    {/* Zonder zinsontleding zag de keten minder; dat weegt mee in hoe je het voorstel leest. */}
    {k.gedegradeerd && <StatusLabel uitleg="Beoordeeld zonder zinsontleding: alleen de woordpatronen spraken mee">gedegradeerd</StatusLabel>}
    {zwevend && <StatusLabel toon="geel">niet in de tekst</StatusLabel>}
    {k.beslist && (
      <StatusLabel toon={el.lifecycle === "rejected" ? "rood" : "groen"}>{LIFECYCLE_LABEL[el.lifecycle] ?? el.lifecycle}</StatusLabel>
    )}
  </>);
}

/** De klasse in een open rij: een knop die het palet opent (op slot een `KlasseLabel`), met het subtype en het palet. */
function KaartKlasse({ el, k, openRij, wijzig }: {
  el: AnnotatieElement; k: KaartStand; openRij: (rij: OpenRij) => void; wijzig: (w: Wijziging) => Promise<void>;
}) {
  return (<>
    <div className="flex flex-wrap items-center gap-2">
      {/* De klasse ís de knop: klikken opent het palet, klikken op een klasse is de wijziging. Op slot is het geen knop
          maar een label – géén `disabled` knop, want die leest als "tijdelijk kapot". */}
      {k.slot ? (
        <KlasseLabel klasse={el.klasse}>{el.klasse}</KlasseLabel>
      ) : (
        <button
          type="button"
          disabled={k.bezig}
          onClick={() => openRij(k.palet ? "geen" : "klasse")}
          title={el.klasse ? "Andere klasse kiezen" : "Nog geen klasse gekozen – kies er een"}
          // Klikbaar, dus de vorm van een knop (een rechthoek), niet van een label (een pil): `app/knoppen.test.ts`.
          className={`focus-ring inline-flex min-h-[32px] max-w-full items-center whitespace-normal rounded-knop px-2.5 py-1 text-left text-xs font-semibold leading-tight transition hover:ring-1 hover:ring-lint coarse:min-h-[44px] disabled:opacity-50 ${jasStyle(el.klasse)}`}
        >
          {el.klasse || "Kies een klasse"} <ChevronOmlaag className="ml-0.5 shrink-0 opacity-70" />
        </button>
      )}
      {/* Het subtype hoort bij de klasse (`JAS_SUBTYPEN`): bij een Tijdsaanduiding zegt het of zij een parameter of een
          variabele verbijzondert, en daarmee welke relaties zij mag aangaan (H2:107; de relatiecatalogus). */}
      {el.jas_subtype && !(k.palet && !k.slot) && (
        <span className="text-3xs text-muted">Subtype: <span className="text-ink">{el.jas_subtype}</span></span>
      )}
    </div>
    {k.palet && !k.slot && (JAS_SUBTYPEN[el.klasse] ?? []).length > 0 && (
      <KeuzeRij label="Subtype">
        <span className="self-center text-3xs text-muted">Subtype</span>
        {JAS_SUBTYPEN[el.klasse].map((st) => (
          <FilterChip key={st} gekozen={el.jas_subtype === st} disabled={k.bezig}
            onKies={() => void wijzig({ jas_subtype: el.jas_subtype === st ? "" : st })}>
            {st}
          </FilterChip>
        ))}
      </KeuzeRij>
    )}
    {k.palet && !k.slot && (
      <div className="flex flex-wrap gap-1">
        {JAS_KLASSEN.filter((klasse) => klasse !== el.klasse).map((klasse) => (
          <button
            key={klasse}
            type="button"
            disabled={k.bezig}
            onClick={() => void wijzig({ klasse })}
            className={`focus-ring inline-flex min-h-[32px] items-center rounded-knop border px-2.5 py-1 text-xs transition coarse:min-h-[44px] disabled:opacity-50 ${jasStyle(klasse)}`}
          >
            {klasse}
          </button>
        ))}
      </div>
    )}
  </>);
}

/** De beslissing van een open rij, zoals op elke kaart (besluit gebruiker 17 dec 2026): *Akkoord* (blauw, een tweede
 *  klik beslist) en een witte *Verwerpen* of *Wissen* die rood kleurt, als twee gelijke helften; beslist: *Heropenen*. */
function KaartBeslissing({ el, k, openRij, verstuur, onAkkoord }: {
  el: AnnotatieElement; k: KaartStand; openRij: (rij: OpenRij) => void; verstuur: (req: BeslissingInvoer) => Promise<void>;
  onAkkoord: () => Promise<void>;
}) {
  const { slot, verwerpOpen, bezig, setBezig, beslist, eigen, elVergrendeld, docVergrendeld } = k;
  // De weg terug: zonder deze knop is een akkoord een doodlopende weg.
  if (elVergrendeld && !docVergrendeld) {
    return (
      <Button size="sm" variant="secondary" disabled={bezig} className="w-full sm:w-auto"
        onClick={() => void verstuur({ type: "heropen" })} title="Terugzetten in de review, zodat je hem weer kunt wijzigen">
        Heropenen
      </Button>
    );
  }
  if (slot) return null;
  return (
    <KnopHelften>
      {/* Akkoord op een voorstel zonder klasse kan niet: er is nog niets om mee in te stemmen. */}
      <BeslisKnop soort="akkoord" label="Akkoord"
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
      {(!beslist || eigen) && (
        <button
          type="button"
          disabled={bezig}
          onClick={() => openRij(verwerpOpen ? "geen" : "verwerp")}
          aria-label={eigen ? "Markering wissen" : "Voorstel verwerpen"}
          aria-expanded={verwerpOpen}
          className={`focus-ring ${knopKlasse("afwijzen", "sm")} ${verwerpOpen ? SCHERP.afwijzen : ""}`}
        >
          {eigen ? "Wissen" : "Verwerpen"}
        </button>
      )}
    </KnopHelften>
  );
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
        <div className="flex flex-wrap items-center gap-1.5">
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
function KaartDetails({ el, slot, bezig, wijzig, verstuur, extra, vraag, verklaringen, dubbel }: {
  el: AnnotatieElement; slot: boolean; bezig: boolean; wijzig: (w: Wijziging) => Promise<void>;
  /** De afleidingsregel waar deze binnen ligt met dezelfde uitvoer (`omvattendMetZelfdeUitvoer`). */
  dubbel?: AnnotatieElement | null;
  verstuur: (req: BeslissingInvoer) => Promise<void>; extra?: ReactNode; vraag?: Onderwerp;
  verklaringen: ReturnType<typeof useVerklaringen>;
}) {
  return (<>
      {(
        <div className="mt-1.5 text-xs text-muted">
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

      {/* Wat een afleidingsregel afleidt (besluit gebruiker 18 dec 2026): zo is een afleidingsregel binnen een andere met
          dezelfde uitvoer als dubbeling te zien; met een andere uitvoer mag zij (skill afleidingsregels.md). */}
      {el.klasse === AFLEIDINGSREGEL && (
        <div className="mt-1.5 flex items-start gap-2 text-xs text-muted" data-leidt-af>
          <span className="shrink-0 px-1 py-0.5">Leidt af</span>
          <div className="min-w-0 flex-1">
            {slot
              ? <p className="px-1 py-0.5 text-ink">{el.afleidt || <LeegWaarde>Nog niet benoemd.</LeegWaarde>}</p>
              : <InlineVeld waarde={el.afleidt ?? ""} placeholder="Wat leidt deze regel af? Bijvoorbeeld: aantal termijnen"
                  onBewaar={(nieuw) => wijzig({ afleidt: nieuw })} />}
          </div>
        </div>
      )}
      {dubbel && (
        <Melding type="waarschuwing" compact data-dubbele-uitvoer="">
          Ligt binnen “{kortCitaat(dubbel.tekst, 60)}”, die ook {el.afleidt} afleidt. Eén regel per uitvoer: wijs er een af,
          of noem bij deze een andere uitvoer.
        </Melding>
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
        <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-muted">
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
        <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-muted">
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

      {extra && <div>{extra}</div>}

      {/* Vragen doe je in het centrale gespreksvenster, niet in een tweede chatje hier: de ene knop (`VraagLexKnop`) zet de
          markering daar als onderwerp, met de suggesties erbij; het antwoord komt in de thread – inclusief bronnen en
          grounding. Buiten de werkplek heeft een markering geen weg, en dan geen knop. */}
      {vraag && <div className="mt-2"><VraagLexKnop onderwerp={vraag} /></div>}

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
        <span className="min-w-0 flex-1">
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
            className={`mt-2 ${knopKlasse("secondary", "sm")}`}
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

      {getoond.length > 0 && <ul aria-label="Markeringen om te beoordelen" className={GROEP_LIJST}>{getoond.map((el) => (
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
          dubbel={omvattendMetZelfdeUitvoer(el, elementen)}
        />
      ))}</ul>}
    </div>
  );
}
