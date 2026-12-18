import Link from "next/link";

import { knopKlasse } from "@/components/ui/Button";
import { ChevronOmlaag } from "@/components/ui/Icoon";
import { Leeg } from "@/components/ui/Leeg";
import { BlokKop, StandLabel } from "@/components/ui/Lijst";
import type { Stand } from "@/lib/status";
import { Skeleton } from "@/components/ui/Skeleton";

/** De bouwstenen van een objectpagina (spoor G2, naar de mock-up v4). Eén idioom op elke pagina:
 *
 *  - `PaginaKop` – kruimelpad, titel, één zin ondertitel, een meta-regel (status · context) en hoogstens
 *    twee knoppen;
 *  - `TabLinks` – de tabs van een project als échte links: elke tab heeft een eigen URL, Terug werkt;
 *  - `Kaart` – een witte kaart met een kop en eventueel *Alles bekijken*;
 *  - `SplitDetail` – links de inhoud, rechts de relaties en de voortgang;
 *  - `ObjectRij` – een compacte rij (titel, subregel, status, chevron) die naar een detailpagina gaat.
 *    Geen knoppen per rij en geen IRI's in beeld: wat je met het object doet, staat op zijn pagina;
 *  - `Groep` + `GroepRij` – een groep rijen in één kader met een kop erboven (`groupbox` + `itemrow` van de
 *    mock-up): de bronnen per deelvraag, de bepalingen per regeling (spoor K);
 *  - `Teller` – een getal met een label, als link naar waar het over gaat. */

export interface Kruimel {
  label: string;
  href?: string;
}

function Kruimelpad({ items }: { items: Kruimel[] }) {
  return (
    <nav aria-label="Kruimelpad" className="mb-2 flex min-w-0 flex-wrap items-center gap-1 text-xs text-muted">
      {items.map((k, i) => (
        <span key={`${k.label}-${i}`} className="flex min-w-0 items-center gap-1">
          {i > 0 && <ChevronOmlaag className="-rotate-90 text-faint" />}
          {k.href && i < items.length - 1 ? (
            <Link href={k.href} className="focus-ring truncate rounded hover:text-ink hover:underline">{k.label}</Link>
          ) : (
            <span aria-current={i === items.length - 1 ? "page" : undefined} className="truncate">{k.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}

export function PaginaKop({ kruimels, titel, sub, meta, acties }: {
  kruimels: Kruimel[];
  titel: React.ReactNode;
  sub?: React.ReactNode;
  meta?: React.ReactNode;
  acties?: React.ReactNode;
}) {
  return (
    <header className="mb-5" data-paginakop>
      <Kruimelpad items={kruimels} />
      {/* De knoppen staan op elke pagina op dezelfde plek: vanaf `sm` rechtsboven, naast de titel (verzoek gebruiker 10 dec
          2026: *Bespreek met Lex* stond tussen `sm` en `lg` onder de tekst, en op de tab Bronnen wel rechts). Alleen de titel
          deelt de rij; de zin en de meta-regel lopen eronder over de volle breedte, zodat ze niet in een smalle kolom naast de
          knoppen belanden (melding gebruiker 18 nov 2026). Op een telefoon staan de knoppen onder de meta-regel. */}
      <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_auto] sm:gap-x-4">
        <h1 className="min-w-0 font-display text-xl font-semibold text-lint [overflow-wrap:anywhere] sm:col-start-1 sm:row-start-1">{titel}</h1>
        {acties && (
          <div data-paginakop-acties
            className="order-last mt-3 flex shrink-0 flex-col gap-2 empty:hidden sm:order-none sm:col-start-2 sm:row-start-1 sm:mt-0 sm:flex-row sm:items-center sm:self-start">
            {acties}
          </div>
        )}
        {sub && <p className="mt-1 max-w-3xl text-sm text-muted sm:col-span-2">{sub}</p>}
        {meta && <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted sm:col-span-2">{meta}</div>}
      </div>
    </header>
  );
}

/** Het menu ⋯ in de kop van een pagina (verwijderen, en bij het werkgebied de PDF). Op een telefoon staat het rechts boven de hoofdknoppen, vanaf `sm:` als
 *  laatste in de rij van de kop. Ontwerpkeuze van 6 nov 2026: een klein gereedschap krijgt op een telefoon geen eigen
 *  regel van volle breedte, zie `frontend/CLAUDE.md`. */
export function KleineActies({ rechts }: { rechts: React.ReactNode }) {
  return (
    <div data-kleine-acties className="flex items-center justify-end gap-2 sm:contents">
      <span className="flex sm:order-last">{rechts}</span>
    </div>
  );
}

/** Een punt tussen twee meta-gegevens. */
export function Stip() {
  return <span aria-hidden className="text-faint">·</span>;
}

/** Een tabrij die alleen horizontaal schuift. `overflow-x: auto` maakt `overflow-y` ook `auto`, en een tab die
 *  met `-mb-px` over de rand stak, liet de rij op een telefoon een pixel op en neer schuiven. Nu snijdt de rij
 *  verticaal af, de lijn eronder is een inset-schaduw (de onderrand van de gekozen tab dekt hem), en een veeg
 *  aan het einde van de rij gaat niet door naar de pagina. */
export const TABRIJ =
  "flex gap-1 overflow-x-auto overflow-y-hidden overscroll-x-contain shadow-[inset_0_-1px_0_rgb(var(--line))]";

export function TabLinks({ label, tabs, actief }: {
  label: string;
  tabs: { key: string; label: string; href: string; telling?: number }[];
  actief: string;
}) {
  return (
    // Een rij die op een smal scherm niet past scrolt, in plaats van tabs af te kappen.
    <nav aria-label={label} className={`mb-5 ${TABRIJ}`} data-tabrij>
      {tabs.map((t) => {
        const gekozen = t.key === actief;
        return (
          <Link key={t.key} href={t.href} aria-current={gekozen ? "page" : undefined} data-tab={t.key}
            // De teller hoort bij de naam, met haakjes: anders leest een schermlezer "Bronnen2".
            aria-label={t.telling !== undefined ? `${t.label} (${t.telling})` : undefined}
            className={`focus-ring inline-flex min-h-[44px] shrink-0 items-center gap-1.5 whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium transition-colors ${
              gekozen ? "border-lint text-lint" : "border-transparent text-muted hover:text-lint"
            }`}>
            {t.label}
            {t.telling !== undefined && (
              <span className="rounded-full bg-surface px-1.5 text-xs tabular-nums text-muted">{t.telling}</span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

export function Kaart({ titel, telling, toelichting, meer, acties, children, className = "", ...rest }: {
  titel?: React.ReactNode;
  telling?: React.ReactNode;
  toelichting?: React.ReactNode;
  /** *Alles bekijken* rechts in de kop. */
  meer?: { href: string; label?: string };
  acties?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
} & Omit<React.HTMLAttributes<HTMLElement>, "title">) {
  return (
    // `min-w-0` en `overflow-wrap: anywhere`: een lang woord zonder spaties (een pad, een id) breekt af in plaats van de
    // kaart – en op een telefoon de pagina – breder te maken. Het breekt alleen waar het anders niet past.
    <section className={`min-w-0 rounded-kaart border border-line bg-paper p-4 shadow-zacht [overflow-wrap:anywhere] sm:p-5 ${className}`} {...rest}>
      {(titel || meer || acties) && (
        <BlokKop className="mb-3" titel={titel} telling={telling} toelichting={toelichting} acties={(acties || meer) && <>
          {acties}
          {meer && (
            <Link href={meer.href} className="focus-ring rounded text-xs font-medium text-lint hover:underline">
              {meer.label ?? "Alles bekijken"}
            </Link>
          )}
        </>} />
      )}
      {children}
    </section>
  );
}

/** Een object in twee kolommen: links de inhoud (`hoofd`), rechts een zijkolom van 20rem (beoordeling, relaties,
 *  historie). Breed genoeg naast elkaar, anders onder elkaar. Net als `TekstEnLijst` beslist een containerquery op het blok
 *  zelf (`SPLIT_DETAIL_BREED` in `lib/tekstEnLijst.ts`, de CSS in `app/globals.css`), niet de schermbreedte of de plek:
 *  op een pagina, in een vergroot paneel en in een breed gesleept paneel naast elkaar, in een smal paneel onder elkaar. */
export function SplitDetail({ hoofd, zij }: { hoofd: React.ReactNode; zij: React.ReactNode }) {
  return (
    <div className="split-detail-schil">
      <div className="split-detail" data-split-detail>
        <div className="min-w-0 space-y-4">{hoofd}</div>
        <aside className="min-w-0 space-y-4">{zij}</aside>
      </div>
    </div>
  );
}

export function ObjectRijen({ label, children, leeg }: { label: string; children: React.ReactNode; leeg?: React.ReactNode }) {
  const kinderen = Array.isArray(children) ? children.filter(Boolean) : children;
  if (leeg && Array.isArray(kinderen) && kinderen.length === 0) return <Leeg>{leeg}</Leeg>;
  // Elke rij een eigen rustig kader (de `itemrow` van de mock-up, spoor K), met wat lucht ertussen.
  return <ul aria-label={label} className="space-y-2">{kinderen}</ul>;
}

/** Het kader van één rij die een eigen vak is (de `itemrow` van de mock-up, spoor K): een rij naar een object
 *  (`ObjectRij`) en een markering in de review (`ReviewQueue`). Eén vorm, zodat begrip, regel en annotatie gelijk ogen,
 *  en die vorm is die van elke andere kaart (besluit gebruiker 17 dec 2026): `rounded-kaart`, een lichte rand en
 *  `shadow-zacht`. Een kleur aan de rand (de aandacht van een markering) staat er niet meer: dat zegt het label. */
export const RIJ_KADER = "rounded-kaart border border-line bg-paper px-4 py-3 shadow-zacht";

/** Een rij die afgehandeld is (een beslist kaartje, een afgewezen passage): rustiger door een grijs vlak, niet door
 *  `opacity`. Doorzichtigheid trekt elke tekst en elk label in de rij naar de achtergrond en haalt hun contrast onder de
 *  4,5:1 (WCAG 1.4.3; axe in de poort, 3 dec 2026); de tokens halen hun contrast op `surface` wél. */
export const RIJ_GEDIMD = "bg-surface";

/** Een rij naar een object: een link naar zijn pagina, of naast het gesprek (`onKies`) een knop die het in hetzelfde
 *  paneel opent. Eén vorm voor beide (generieke componenten). */
export function ObjectRij({ href, onKies, titel, sub, status, voor, ...rest }: {
  href: string;
  onKies?: () => void;
  titel: React.ReactNode;
  sub?: React.ReactNode;
  status?: React.ReactNode;
  voor?: React.ReactNode;
} & Omit<React.LiHTMLAttributes<HTMLLIElement>, "title">) {
  const klasse = `focus-ring group flex min-h-[48px] w-full items-center gap-3 ${RIJ_KADER} text-left transition hover:border-lint/40 hover:shadow-zacht`;
  const inhoud = <>
    {voor !== undefined && <span className="shrink-0 text-sm tabular-nums text-muted">{voor}</span>}
    <span className="min-w-0 flex-1">
      <span className="block text-sm font-medium text-ink [overflow-wrap:anywhere] group-hover:text-lint">{titel}</span>
      {sub && <span className="mt-0.5 block text-xs text-muted [overflow-wrap:anywhere]">{sub}</span>}
    </span>
    {status && <span className="flex shrink-0 flex-wrap justify-end gap-1.5">{status}</span>}
    <ChevronOmlaag className="shrink-0 -rotate-90 text-faint group-hover:text-lint" />
  </>;
  return (
    <li {...rest}>
      {onKies
        ? <button type="button" onClick={onKies} className={klasse}>{inhoud}</button>
        : <Link href={href} className={klasse}>{inhoud}</Link>}
    </li>
  );
}

/** Het kader van een lijst rijen (`Groep`, de reviewlijst): één kaart met een scheidingslijn tussen de rijen. */
export const GROEP_LIJST = "divide-y divide-line rounded-kaart border border-line bg-paper shadow-zacht [&>li:first-child]:rounded-t-kaart [&>li:last-child]:rounded-b-kaart [&>li>*:first-child]:rounded-[inherit]";

/** Een groep rijen in één kader (spoor K, de `groupbox` van de mock-up): een kop met telling en status, en
 *  daaronder de rijen met een scheidingslijn – rustiger dan losse kaartjes, en geen boom. */
export function Groep({ kop, sub, telling, status, label, children, leeg, ...rest }: {
  kop: React.ReactNode;
  sub?: React.ReactNode;
  telling?: React.ReactNode;
  status?: React.ReactNode;
  /** De toegankelijke naam van de lijst. */
  label: string;
  children?: React.ReactNode;
  /** Wat er staat als de groep geen rijen heeft. */
  leeg?: React.ReactNode;
} & Omit<React.HTMLAttributes<HTMLElement>, "title">) {
  const kinderen = Array.isArray(children) ? children.flat().filter(Boolean) : children ? [children] : [];
  return (
    <section {...rest}>
      <div className="mb-2 flex flex-wrap items-baseline gap-x-2.5 gap-y-1 border-b border-line pb-2">
        <h3 className="min-w-0 font-display text-sm font-semibold text-lint [overflow-wrap:anywhere]">{kop}</h3>
        {telling !== undefined && <span className="text-xs tabular-nums text-muted">{telling}</span>}
        {status && <span className="ml-auto flex shrink-0 items-center gap-1.5">{status}</span>}
        {sub && <p className="w-full text-xs text-muted">{sub}</p>}
      </div>
      {kinderen.length ? (
        <ul aria-label={label} className={GROEP_LIJST}>
          {kinderen}
        </ul>
      ) : leeg ? <Leeg>{leeg}</Leeg> : null}
    </section>
  );
}

/** Eén rij in een `Groep` (de `itemrow` van de mock-up): titel, subregel, status en een chevron naar de pagina
 *  van het object. `eind` staat buiten de link (een menu ⋯, `MeerMenu`), `onder` eronder (de wettekst, uitgeklapt). Geen
 *  `overflow-hidden` op de lijst: dat knipt het menu van de onderste rij af; de hoeken rondt de rij zelf af. */
export function GroepRij({ href, onOpen, uitklap, titel, sub, status, eind, onder, ...rest }: {
  /** De rij opent een pagina … */
  href?: string;
  /** … of iets naast het gesprek (een bepaling als tab, het bronvenster PR 4), met deze voorleesnaam … */
  onOpen?: { doe: () => void; label: string };
  /** … of klapt uit op haar plek (naast het gesprek: lezen zonder weg te gaan, 3 nov 2026). */
  uitklap?: { open: boolean; onWissel: () => void; label: string };
  titel: React.ReactNode;
  sub?: React.ReactNode;
  status?: React.ReactNode;
  eind?: React.ReactNode;
  onder?: React.ReactNode;
} & Omit<React.LiHTMLAttributes<HTMLLIElement>, "title">) {
  // Zonder `href`, `onOpen` of `uitklap` is de rij alleen tekst (met eventueel een bediening in `eind`): geen link, geen
  // chevron, geen hover.
  const klikbaar = !!(href || onOpen || uitklap);
  const binnen = (
    <>
      {/* De titel houdt een leesbare breedte: passen de labels er niet naast, dan gaan zij een regel omlaag. */}
      <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="min-w-[min(12rem,100%)] flex-[1_1_12rem]">
          <span className="block text-sm font-semibold text-lint [overflow-wrap:anywhere] group-hover:underline">{titel}</span>
          {sub && <span className="mt-0.5 block text-xs leading-relaxed text-muted [overflow-wrap:anywhere]">{sub}</span>}
        </span>
        {status && <span className="flex min-w-0 max-w-full flex-wrap gap-1.5">{status}</span>}
      </span>
      {klikbaar && <ChevronOmlaag className={`shrink-0 text-faint transition-transform group-hover:text-lint ${
        uitklap ? (uitklap.open ? "rotate-180" : "") : "-rotate-90"}`} />}
    </>
  );
  const klasse = "focus-ring group flex min-h-[48px] min-w-0 flex-1 items-center gap-3 rounded-md py-3 pl-4 text-left";
  return (
    <li {...rest}>
      <div className={`flex items-center gap-2 pr-2 transition-colors ${klikbaar ? "hover:bg-surface" : ""}`}>
        {uitklap ? (
          <button type="button" onClick={uitklap.onWissel} aria-expanded={uitklap.open} aria-label={uitklap.label} className={klasse}>
            {binnen}
          </button>
        ) : onOpen ? (
          <button type="button" onClick={onOpen.doe} aria-label={onOpen.label} className={klasse}>{binnen}</button>
        ) : href ? <Link href={href} className={klasse}>{binnen}</Link>
          : <div className="flex min-h-[48px] min-w-0 flex-1 items-center gap-3 py-3 pl-4">{binnen}</div>}
        {eind}
      </div>
      {onder}
    </li>
  );
}

/** Een klikbare kaart (spoor K): dezelfde hoek, schaduw en hover als het artefactkaartje in het gesprek – een lichte
 *  lift, een lintblauwe rand en een diepere schaduw. Voor tellers, artefactkaarten en de overzichtskaarten. */
export const KLIK_KAART = "focus-ring rounded-kaart border border-line bg-paper shadow-zacht transition "
  + "hover:-translate-y-0.5 hover:border-lint/40 hover:shadow-kaart motion-reduce:hover:translate-y-0";

/** De actierij onderaan een overzichtskaart (7 nov 2026, melding van de gebruiker: *Openen* en *Verwijderen* stonden
 *  als ongelijke knoppen ver uit elkaar). Twee gelijke helften op elke breedte – *Openen* links, *Verwijderen* rechts –,
 *  even hoog (`knopKlasse`/`VerwijderKnop` in maat `sm`); `mt-auto` zet de rij onderaan, ook als kaarten naast elkaar
 *  verschillend hoog zijn. Ontbreekt *Verwijderen*, dan blijft *Openen* op zijn plek. */
function KaartActies({ children }: { children: React.ReactNode }) {
  return <KnopHelften data-kaart-acties className="mt-auto pt-1">{children}</KnopHelften>;
}

/** De knoppen van een blok als gelijke delen naast elkaar: de rij van `KaartActies`, ook in een blok van een paneel
 *  (*Valideren* · *Heropenen* in de beoordeling, *Afwijzen* · *Verwijderen* bij een relatie; vraag gebruiker 17 dec 2026).
 *  Passen ze niet naast elkaar (een telefoon, een smalle kolom), dan vallen ze onder elkaar, elk over de volle breedte
 *  (melding gebruiker 17 dec 2026). Zo werkt het: elke knop groeit vanaf nul (`basis-0 grow`) maar wordt nooit smaller dan
 *  zijn tekst (`min-w-fit`), en de rij breekt pas als de teksten samen niet passen. Eén knop vult de linkerhelft. */
export const KNOP_HELFTEN = "flex flex-wrap gap-2 [&>*]:min-w-fit [&>*]:grow [&>*]:basis-0 "
  + "[&>*:only-child]:max-w-[calc(50%-0.25rem)]";

export function KnopHelften({ children, className = "", ...rest }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={`${KNOP_HELFTEN} ${className}`} {...rest}>{children}</div>;
}

/** Eén kaart in een overzicht (`/annotaties`, `/begrippen`, `/werkgebieden`; generieke componenten, 15 nov 2026,
 *  `docs/architectuur/plan-generieke-componenten.md` §5). De titel is de link (de hele kaart aanklikbaar maken zou de
 *  knoppen onbereikbaar maken voor het toetsenbord) en kapt af, met de volle naam in de tooltip; rechtsboven de status,
 *  eronder `sub`, dan de inhoud, en onderaan de reden van *Te doen* met `KaartActies` met *Openen* en (als die er is) *Verwijderen*.
 *  `app/uitlijning.test.ts` bewaakt dat een overzichtskaart geen eigen vorm heeft. */
export function OverzichtKaart({ titel, href, stand, fase, sub, verwijder, acties, children, ...data }: {
  titel: string;
  /** Wat *Openen* en de titel openen. Zonder `href` beslis je op het kaartje zelf (een twijfelvraag van Lex): dan is de
   *  titel geen link en staat er geen *Openen*. */
  href?: string;
  /** De ene status van het object (besluit gebruiker 16 dec 2026, `lib/status.ts`): het label rechtsboven, en bij *Te doen*
   *  de reden als gele regel onderaan, vlak boven de knoppen. Kenmerken (Generiek, Beleidsregel) horen in `sub`, niet hier. */
  stand?: Stand;
  /** Voor wat buiten het statusmodel valt (de fase van een werkgebied): één label rechtsboven. */
  fase?: React.ReactNode;
  sub?: React.ReactNode;
  /** De `VerwijderKnop maat="sm"`, of niets. */
  verwijder?: React.ReactNode;
  /** Beslissen op het kaartje zelf (een voorstel van Lex, `VoorstelKaart`): de knoppen van de actierij, in plaats van
   *  *Openen* en *Verwijderen*. */
  acties?: React.ReactNode;
  children?: React.ReactNode;
} & Record<`data-${string}`, string | number | undefined>) {
  return (
    <article {...data} className={`${KLIK_KAART} flex min-w-0 flex-col gap-3 p-4`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate font-display text-sm font-semibold text-lint">
            {href ? <Link href={href} title={titel} className="focus-ring rounded hover:underline">{titel}</Link>
              : <span title={titel}>{titel}</span>}
          </h3>
          {sub && <p className="text-xs text-muted">{sub}</p>}
        </div>
        {/* Eén status per kaartje (`lib/status.ts`). */}
        {stand ? <StandLabel stand={stand} /> : fase}
      </div>
      {children}
      {/* De reden van *Te doen* staat onderaan, vlak boven de knoppen, op elk kaartje van de rij even hoog (vraag
          gebruiker 17 dec 2026). */}
      {(stand?.reden || href || verwijder || acties) && (
        <div className="mt-auto flex flex-col gap-3" data-kaart-voet>
          {stand?.reden && <p className="text-xs text-aandacht-geel-tekst" data-te-doen>{stand.reden}</p>}
          {acties ? <KaartActies>{acties}</KaartActies> : (href || verwijder) && (
            <KaartActies>
              {href && <Link href={href} className={`focus-ring ${knopKlasse("secondary", "sm")}`}>Openen</Link>}
              {verwijder}
            </KaartActies>
          )}
        </div>
      )}
    </article>
  );
}

/** Het raster van een overzicht: één kolom, vanaf `sm:` twee. */
export function OverzichtRaster({ children, ...data }: { children: React.ReactNode } & Record<`data-${string}`, string | number | undefined>) {
  return <div {...data} className="grid grid-cols-1 gap-3 sm:grid-cols-2">{children}</div>;
}

/** Het overzicht zolang het laadt: kaarten in het raster, in de vorm van `OverzichtKaart`, zodat de pagina niet springt. */
export function OverzichtSkelet({ aantal = 2 }: { aantal?: number }) {
  return (
    <OverzichtRaster data-overzicht-skelet>
      {Array.from({ length: aantal }).map((_, i) => (
        <div key={i} className="space-y-3 rounded-kaart border border-line bg-paper p-4 shadow-zacht" aria-hidden>
          <Skeleton className="h-4 w-48 max-w-full" />
          <Skeleton className="h-3 w-64 max-w-full" />
          <Skeleton className="h-8 w-full" />
        </div>
      ))}
    </OverzichtRaster>
  );
}

export function Tellers({ children }: { children: React.ReactNode }) {
  return <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">{children}</div>;
}

/** Een teller: altijd een aantal, nooit een breuk of status. De voortgang staat, waar die bestaat, als `sub` eronder. */
export function Teller({ getal, label, href, sub }: { getal: number | undefined; label: string; href: string; sub?: string }) {
  return (
    <Link href={href} data-teller={label} className={`${KLIK_KAART} flex flex-col px-4 py-3.5`}>
      <span className="font-display text-teller font-semibold leading-tight tabular-nums text-lint">{getal ?? "–"}</span>
      <span className="mt-1 text-xs text-muted">{label}</span>
      {sub && <span className="text-xs text-muted" data-teller-voortgang>{sub}</span>}
    </Link>
  );
}
