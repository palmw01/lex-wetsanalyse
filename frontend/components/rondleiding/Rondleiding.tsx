"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Dialog } from "@/components/ui/Dialog";
import type { BeslissingType } from "@/lib/types";
import { TourBubbel } from "@/components/rondleiding/TourBubbel";
import {
  artefactActie, domineert, paneelTab, heeftOmvang, hervatIndex, indexVan, leesStand, RONDLEIDING_VERSIE,
  schrijfStand, SMAL, toetsActie, vakVan, zichtbareStappen, type PaneelTabStap, type Stap,
} from "@/lib/rondleiding";
import { BREED } from "@/lib/useBreedScherm";
import { knopKlasse } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";

/** Waar de rondleiding thuishoort. Buiten dit pad wijst hij niets aan, dus dan pauzeert hij. */
const THUIS = "/workbench";

/** Waar de bubbel aan te herkennen is, voor de toetsregel (`toetsActie`). */
const BUBBEL_ATTRIBUUT = "data-rondleiding-bubbel";

/** Wat de bubbel bevestigt na een handeling in een interactieve stap – per soort beslissing.
 *
 *  Niet één regel, gekoppeld aan `stap.interactie`: de stap nodigt tot méér uit dan akkoord geven,
 *  en elke beslissing in de demo loopt langs dezelfde teller. Met één regel bevestigt de rondleiding
 *  bij een andere klasse "Beoordeeld … staat al klaar" terwijl er niets is goedgekeurd en er niets
 *  doorspringt. Losse export zodat de werkplek hem kan aanroepen zonder de
 *  motor te kennen. */
const INTERACTIE_BEVESTIGING: Record<BeslissingType, string> = {
  markering: "je markering is vastgelegd",
  approve: "Beoordeeld. De volgende die aandacht vraagt staat al klaar.",
  edit: "Aangepast. Wat jij wijzigt komt zo in het auditspoor terecht.",
  reject: "Afgewezen. Het voorstel blijft zichtbaar, met jouw reden erbij.",
  comment: "Opmerking vastgelegd bij deze markering.",
  heropen: "Heropend. De markering staat weer in de review.",
  grens: "Andere grens gekozen. De markering volgt nu het voorstel van de keten.",
};

export type TourFase = "welkom" | "stappen" | "slot";

interface Props {
  isBeheerder: boolean;
  /** Staat het annotatie-artefact open? De rondleiding wacht daarop bij de reviewstappen. */
  artefactOpen: boolean;
  /** Het voorbeeldartefact openen: bij *Volgende* in de stap "De annotatie openen", of bij
   *  hervatten op een stap die het paneel nodig heeft. */
  onOpenArtefact: () => void;
  /** Het voorbeeldartefact sluiten. Nodig bij teruglopen: de stappen vóór de review wijzen naar de
   *  thread, en met het paneel ervoor is daar niets van te zien. */
  onSluitArtefact: () => void;
  /** De tab die het voorbeeldpaneel bij deze stap toont (Tekst, Diagram of Graaf); `undefined` zonder paneel. */
  onTab?: (tab: PaneelTabStap | undefined) => void;
  /** De rondleiding is voorbij: demo opruimen en de gewone werkplek terugzetten. */
  onKlaar: () => void;
  /** De gebruiker heeft hem afgehandeld, door afronden of wegklikken: hij biedt zich niet meer vanzelf aan. */
  onAfgehandeld: () => void;
  /** Staat de knop op het startscherm? Het vinkje aan het eind toont en wijzigt dezelfde voorkeur als de instellingen. */
  knopZichtbaar: boolean;
  onKnop: (aan: boolean) => void;
  /** Meldt of de werkplek eronder op slot moet. Aan tijdens de gewone stappen, uit zodra de stap om
   *  een handeling vraagt — dan moet de knop eronder juist bereikbaar zijn, ook met het toetsenbord. */
  onAchtergrondSlot: (slot: boolean) => void;
  /** Loopt op bij elke beslissing in de voorbeeldannotatie. De interactieve stap wacht daarop en
   *  bevestigt de handeling in plaats van hem stil te laten gebeuren. */
  beslissingen: number;
  /** Wát er als laatste beslist is – de bevestiging hoort te passen bij de handeling. */
  laatsteBeslissing: BeslissingType | null;
}

/** De motor van de rondleiding: welke stap staat er, waar hangt hij aan, en wat onderbreekt hem. */
export function Rondleiding({
  isBeheerder, artefactOpen, onOpenArtefact, onSluitArtefact, onTab, onKlaar, onAfgehandeld, knopZichtbaar, onKnop,
  beslissingen, laatsteBeslissing, onAchtergrondSlot,
}: Props) {
  const stappen = zichtbareStappen(isBeheerder);
  const [fase, setFase] = useState<TourFase>("welkom");
  const [index, setIndex] = useState(0);
  const [doel, setDoel] = useState<Element | null>(null);
  // De bevestiging per stap. Eén string, die bij elke stapwissel werd gewist, liet de bevestiging
  // verdwijnen zodra je terugbladerde naar de stap waarin je het deed.
  const [gedaan, setGedaan] = useState<Record<string, string>>({});
  // Waar een eerder onderbroken rondleiding stopte. Eén keer gelezen: dit component laadt pas in de
  // browser (`ssr: false`), dus `localStorage` bestaat hier al.
  const [hervatBij] = useState(() => {
    const i = indexVan(stappen, leesStand().gestoptBij);
    return i > 0 ? i : null;
  });
  const pad = usePathname();
  const beginPad = useRef(pad);

  const stap: Stap | undefined = stappen[index];

  // Bevestig een handeling die déze stap uitnodigde. De teller bij het betreden van de stap is het
  // ijkpunt: een beslissing die de gebruiker eerder al nam, hoort hier niet als "gedaan" te gelden.
  const beslissingenBijStart = useRef(beslissingen);
  useEffect(() => {
    beslissingenBijStart.current = beslissingen;
    // Alleen bij een stapwissel opnieuw ijken; `beslissingen` bewust buiten de dependencies.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stap?.id]);
  useEffect(() => {
    if (!stap?.interactie) return;
    if (stap.interactie !== "akkoord") return;
    if (beslissingen > beslissingenBijStart.current) {
      const tekst = INTERACTIE_BEVESTIGING[laatsteBeslissing ?? "approve"];
      setGedaan((g) => ({ ...g, [stap.id]: tekst }));
    }
  }, [beslissingen, laatsteBeslissing, stap?.interactie, stap?.id]);

  // Het slot volgt de stap. Bij afsluiten of unmounten gaat het er hoe dan ook af: een werkplek die
  // inert blijft staan is erger dan een rondleiding die te vroeg loslaat.
  //
  // In de interactieve stap staat het slot uit, want daar moet de Akkoord-knop bereikbaar zijn —
  // ook met het toetsenbord. De dimlaag houdt de muis daar tegen (op het gat na), maar tabben naar
  // de achtergrond kan er wél. Dat is een bewuste rest: `inert` geldt voor een hele boom, en de
  // ene knop die door moet zit er middenin. De stap nodigt uit tot klikken en noemt de sneltoets,
  // dus in de praktijk komt niemand daar tabbend langs.
  useEffect(() => {
    onAchtergrondSlot(fase === "stappen" && !stap?.interactie);
    return () => onAchtergrondSlot(false);
  }, [fase, stap?.interactie, onAchtergrondSlot]);

  /** Afsluiten: onthouden dát hij gezien is, en de werkplek teruggeven. */
  const sluit = useCallback(
    (afgerond: boolean) => {
      schrijfStand({ versie: RONDLEIDING_VERSIE, gezien: true, gestoptBij: undefined });
      onAfgehandeld();
      setFase(afgerond ? "slot" : "welkom");
      if (!afgerond) onKlaar();
    },
    [onKlaar, onAfgehandeld],
  );

  /** Onderbreken: de rondleiding verdwijnt, maar onthoudt waar hij was.
   *
   *  Dit is nadrukkelijk iets anders dan overslaan. Wie naar zijn instellingen loopt, heeft de
   *  rondleiding niet afgewezen – die zou hem alleen niet meer terugkrijgen als we hier `gezien`
   *  zouden zetten. */
  const onderbreek = useCallback(() => {
    schrijfStand({ versie: RONDLEIDING_VERSIE, gezien: false, gestoptBij: stap?.id });
    onKlaar();
  }, [onKlaar, stap?.id]);

  // Wegnavigeren of een dialoog over de werkplek heen (instellingen, voorwaarden) onderbreekt.
  // De rondleiding wijst elementen aan die daar niet staan; doorgaan zou een bubbel in het niets
  // opleveren.
  useEffect(() => {
    if (pad !== beginPad.current || !pad.startsWith(THUIS)) onderbreek();
  }, [pad, onderbreek]);

  // Het aan te wijzen element opzoeken. Dat gebeurt na elke stapwissel én zodra het artefact
  // opengaat: de reviewstappen bestaan pas als dat paneel er is.
  useEffect(() => {
    if (fase !== "stappen" || !stap) return;
    let pogingen = 0;
    let timer: ReturnType<typeof setTimeout>;
    /** Het element dat dit anker nú draagt.
     *
     *  De keuze gaat op zichtbaarheid en niet op de mediaquery alleen. Beide varianten staan altijd
     *  in de DOM – de zijbalk is onder `lg` `display: none`, de mobiele hamburger erboven – en een
     *  breekpuntwissel tijdens een stap liet de bubbel anders aan de verborgen variant hangen. De
     *  mediaquery bepaalt alleen nog wie er eerst aan de beurt is. */
    const vind = () => {
      const smal = window.matchMedia(SMAL).matches;
      const sleutels = smal && stap.ankerSmal ? [stap.ankerSmal, stap.anker] : [stap.anker];
      const gevonden = sleutels
        .map((s) => document.querySelector(`[data-tour="${s}"]`))
        .filter((el): el is Element => el !== null);
      return gevonden.find((el) => heeftOmvang(vakVan(el))) ?? gevonden[0] ?? null;
    };
    const zoek = () => {
      const el = vind();
      if (el) {
        setDoel(el);
        // Een element dat het scherm domineert wordt niet aangewezen maar gecentreerd getoond
        // (zie `plaatsBubbel`), en dan is scrollen zinloos: `block: "center"` kan iets dat groter
        // is dan de viewport nergens centreren, en op een scroll-container als de thread verschuift
        // het de pagina eromheen in plaats van de inhoud.
        const vak = vakVan(el);
        if (!domineert(vak, { breedte: window.innerWidth, hoogte: window.innerHeight })) {
          el.scrollIntoView({
            block: "center",
            behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
          });
        }
        return;
      }
      // Nog even geduld: het artefact schuift in, de lijst rendert. Lukt het daarna niet, dan valt
      // de stap terug op een gecentreerde kaart – een rondleiding hoort niet te breken omdat één
      // element ontbreekt.
      if (pogingen++ < 20) timer = setTimeout(zoek, 100);
      else setDoel(null);
    };
    zoek();

    /** Opnieuw opzoeken zonder te scrollen: de layout is niet veranderd, alleen wélk element het
     *  anker draagt. Alleen een gevonden element telt – tijdens een re-render kan het anker heel even
     *  nergens staan, en dan is "geen doel" een verkeerde conclusie. */
    let hervindFrame = 0;
    const hervind = () => {
      cancelAnimationFrame(hervindFrame);
      hervindFrame = requestAnimationFrame(() => {
        const el = vind();
        if (el) setDoel(el);
      });
    };

    // Twee soorten wijzigingen, twee reacties.
    //
    // Een anker kan van element wisselen zonder dat er een stap verandert: in de reviewlijst verhuist
    // `data-tour="review-kaart"` mee met de selectie (een attribuutwissel), en op 800px bouwt het
    // artefact zichzelf opnieuw op in een andere tak van de boom (`childList`) – dan zijn wettekst,
    // reviewlijst en kaart allemaal nieuwe knopen. Zonder dit bleef de bubbel aan een losgekoppelde
    // node hangen tot de volgende stap.
    const kijker = new MutationObserver(hervind);
    kijker.observe(document.body, {
      childList: true,
      attributes: true,
      subtree: true,
      attributeFilter: ["data-tour"],
    });

    // Een breekpuntwissel is wél een nieuwe layout: dan hoort het element ook weer in beeld gebracht
    // te worden, want `wettekst-tip` en `review-kop` zitten in geneste scrollers. Slepen aan de
    // vensterrand doet dat bewust niet – dat zou de hele tijd scrollen terwijl je nog bezig bent.
    const grenzen = [window.matchMedia(SMAL), window.matchMedia(BREED)];
    const opGrens = () => {
      pogingen = 0;
      zoek();
    };
    for (const mq of grenzen) mq.addEventListener("change", opGrens);
    window.addEventListener("resize", hervind);

    return () => {
      clearTimeout(timer);
      cancelAnimationFrame(hervindFrame);
      kijker.disconnect();
      for (const mq of grenzen) mq.removeEventListener("change", opGrens);
      window.removeEventListener("resize", hervind);
    };
  }, [fase, stap, artefactOpen]);

  const naar = useCallback(
    (nieuw: number) => {
      if (nieuw >= stappen.length) {
        sluit(true);
        return;
      }
      const doelStap = stappen[Math.max(0, nieuw)];
      const actie = artefactActie(artefactOpen, doelStap);
      if (actie === "openen") onOpenArtefact();
      else if (actie === "sluiten") onSluitArtefact();
      onTab?.(paneelTab(doelStap));
      setIndex(Math.max(0, nieuw));
      schrijfStand({ versie: RONDLEIDING_VERSIE, gezien: false, gestoptBij: doelStap?.id });
    },
    [stappen, artefactOpen, onOpenArtefact, onSluitArtefact, onTab, sluit],
  );

  // De stap "De annotatie openen" vraagt de gebruiker de kaart zelf aan te klikken. Gaat het paneel
  // in die stap open, dan is dat zijn klik, en dan gaat de rondleiding mee naar de wettekst.
  //
  // Hier stond eerst een timer die het paneel na zes seconden zelf opende. Over de kaart lag toen
  // nog een klikvanger (de stap was niet interactief), dus klikken kón niet – en dan schoof het
  // paneel er na een tijdje vanzelf in. Dat voelde als een rondleiding die zonder je doorloopt.
  const wasOpen = useRef(artefactOpen);
  useEffect(() => {
    const zojuistGeopend = artefactOpen && !wasOpen.current;
    wasOpen.current = artefactOpen;
    if (fase === "stappen" && stap?.interactie === "openen" && zojuistGeopend) naar(index + 1);
  }, [artefactOpen, fase, stap?.interactie, index, naar]);

  // Toetsenbordbediening: pijltjes en Enter sturen de rondleiding, Escape sluit hem. Wanneer dat
  // mag, staat in `toetsActie`: een knop of veld handelt zijn eigen toetsen af.
  useEffect(() => {
    if (fase !== "stappen") return;
    const opToets = (e: KeyboardEvent) => {
      const doelEl = e.target instanceof Element ? e.target : null;
      const actie = toetsActie({
        key: e.key,
        inBubbel: Boolean(doelEl?.closest(`[${BUBBEL_ATTRIBUUT}]`)),
        nergens: !doelEl || doelEl === document.body || doelEl === document.documentElement,
        opBediening: Boolean(
          doelEl?.closest("button, a[href], input, textarea, select, [contenteditable='true'], [role='button']"),
        ),
        interactief: Boolean(stap?.interactie),
        alAfgevangen: e.defaultPrevented,
      });
      if (!actie) return;
      e.preventDefault();
      if (actie === "sluiten") sluit(false);
      else naar(actie === "volgende" ? index + 1 : index - 1);
    };
    window.addEventListener("keydown", opToets);
    return () => window.removeEventListener("keydown", opToets);
  }, [fase, index, naar, sluit, stap?.interactie]);

  /** Van het welkomstvenster naar de stappen, bij `bij` (0 = vooraan). Via `naar`, zodat een stap
   *  die het paneel nodig heeft het ook krijgt. */
  const begin = (bij: number) => {
    setFase("stappen");
    naar(bij);
  };

  if (fase === "welkom") {
    return (
      <Dialog label="Rondleiding door de werkplek" variant="compact" onSluit={() => sluit(false)}
        kop={{ soort: "Rondleiding", titel: "Welkom in de werkplek", sluitLabel: "Rondleiding afsluiten" }}>
        <div className="space-y-3 px-5 py-4 text-sm leading-6 text-ink">
          <p>
            In {stappen.length} korte stappen zie je hoe je een bepaling laat annoteren en de voorstellen van Lex
            beoordeelt. Je werkt met een voorbeeld; er gaat niets naar Lex.
          </p>
          {hervatBij !== null && (
            <p>Je was gebleven bij stap {hervatBij + 1}: {stappen[hervatBij].titel}.</p>
          )}
        </div>
        <div className="border-t border-line px-5 py-3">
          <ButtonRow>
            <button type="button" onClick={() => sluit(false)} className={knopKlasse("secondary", "md")}>
              Nu even niet
            </button>
            {hervatBij !== null && (
              <button type="button" onClick={() => begin(0)} className={knopKlasse("secondary", "md")}>
                Opnieuw beginnen
              </button>
            )}
            <button
              type="button"
              onClick={() => begin(hervatIndex(stappen, hervatBij === null ? undefined : stappen[hervatBij].id))}
              className={knopKlasse("primary", "md")}
            >
              {hervatBij !== null ? `Verder bij stap ${hervatBij + 1}` : "Start de rondleiding"}
            </button>
          </ButtonRow>
        </div>
      </Dialog>
    );
  }

  if (fase === "slot") {
    return (
      <Dialog label="Rondleiding afgerond" variant="compact" onSluit={onKlaar}
        kop={{ soort: "Rondleiding", titel: "Klaar om te beginnen" }}>
        <div className="space-y-3 px-5 py-4 text-sm leading-6 text-ink">
          <p>
            Vraag om een annotatie, beoordeel de voorstellen, bekijk de samenhang en rond af. Je annotaties staan in de
            zijbalk onder <span className="font-medium">Annotaties</span>.
          </p>
          <p className="text-meta text-muted">
            De rondleiding start je opnieuw via je naam linksonder, onder Instellingen.
          </p>
          {/* Jouw keuze en niet iets dat vanzelf gebeurt; terugdraaien kan in de instellingen, tab Rondleiding. */}
          <label className="flex items-start gap-2 text-meta leading-5 text-ink">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 shrink-0 accent-lint"
              checked={!knopZichtbaar}
              onChange={(e) => onKnop(!e.target.checked)}
            />
            Toon de knop op het startscherm niet meer
          </label>
        </div>
        <div className="border-t border-line px-5 py-3">
          <ButtonRow>
            <button type="button" onClick={onKlaar} className={knopKlasse("primary", "md")}>
              Aan de slag
            </button>
          </ButtonRow>
        </div>
      </Dialog>
    );
  }

  if (!stap) return null;

  return (
    <>
      <TourBubbel
        stap={stap}
        nummer={index + 1}
        totaal={stappen.length}
        doel={doel}
        gedaan={gedaan[stap.id]}
        onVorige={index > 0 ? () => naar(index - 1) : undefined}
        onVolgende={() => naar(index + 1)}
        onSluit={() => sluit(false)}
      />
      {/* De stapwissel hoort hoorbaar te zijn; de bubbel zelf krijgt focus, maar een schermlezer
          die net iets anders voorleest mist die anders. */}
      <p aria-live="polite" className="sr-only">
        Stap {index + 1} van {stappen.length}: {stap.titel}
      </p>
    </>
  );
}

