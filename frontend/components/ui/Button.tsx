import Link from "next/link";

type Variant = "primary" | "secondary" | "akkoord" | "afwijzen" | "danger";
type Size = "sm" | "md";

// Rijkshuisstijl: primaire knop in lintblauw. De tweede keuze heeft de vorm van *Nieuw gesprek* (spoor K): wit, een
// lichte rand en een zachte schaduw die bij hover dieper wordt. Een rustige knop zonder rand (ghost) bestaat niet meer
// (besluit gebruiker 17 dec 2026): *Annuleren* en elke andere tweede handeling is een tweede keuze.
//
// Een beslissing is een knop met tekst in die vorm, en de kleur zegt wat hij doet (besluit gebruiker 17 dec 2026, één
// lijn door de app): `akkoord` (akkoord, klopt nog, valideren, overnemen) is groen (vraag gebruiker 17 dec 2026: een groene en een witte knop), `afwijzen` (afwijzen,
// verwerpen, uitsluiten) rood, net als *Verwijderen* (`VerwijderKnop`). Bij een tweede klik (`BeslisKnop`) is de knop
// gevuld in die kleur (`SCHERP`). Een icoon zonder tekst is alleen gereedschap: ⋯, bewerken, ‹ ›.
const variants: Record<Variant, string> = {
  primary: "bg-accent text-paper hover:bg-accent-soft border-transparent",
  secondary: "bg-paper text-lint hover:border-lint/40 border-line",
  akkoord: "border-aandacht-groen-rand bg-aandacht-groen-bg text-aandacht-groen-tekst hover:border-aandacht-groen-tekst",
  afwijzen: "bg-paper text-lint border-line hover:border-aandacht-rood-rand hover:bg-aandacht-rood-bg hover:text-aandacht-rood-tekst",
  danger: "bg-transparent text-fout hover:bg-fout/10 border-fout/40",
};

// Min. hoogte 48px voor primaire/secundaire knoppen (md); sm is compact voor inline-acties.
// Compact met een muis, ruim op touch: de 48px-eis uit de Rijkshuisstijl gaat over
// aanraakbediening. Met een fijne pointer oogt dat log, terwijl 40px daar ruim volstaat.
// Een kleinere rijactie (xs, 24px) bestaat niet meer (besluit gebruiker 17 dec 2026): elke knop in een rij, een blok of
// een paneel heeft de maat en vorm van *Valideren* (sm).
const sizes: Record<Size, string> = {
  sm: "min-h-[32px] coarse:min-h-[44px] px-3 py-1.5 text-sm",
  md: "min-h-[40px] coarse:min-h-[48px] px-4 py-2 text-sm",
};

// De vorm (besluit gebruiker 5 nov 2026, het stijlblad): **een pil is een label, een afgeronde rechthoek is een knop.**
// Elke maat is de rechthoek van *Nieuw gesprek*: `rounded-kaart` (md, 40px) en `rounded-knop` (sm, 32px). Met een vlak
// (primair, tweede keuze) een zachte schaduw die bij hover dieper wordt. `app/knoppen.test.ts` legt het vast.
const vorm: Record<Size, string> = { sm: "rounded-knop", md: "rounded-kaart" };
const SCHADUW = "shadow-zacht hover:shadow-kaart";
const metSchaduw = (variant: Variant) => variant === "danger" ? "" : ` ${SCHADUW}`;

/** De tweede stand van een beslissing (`BeslisKnop`): gevuld in de kleur van wat er gaat gebeuren. */
export const SCHERP = {
  akkoord: "border-aandacht-groen-tekst bg-aandacht-groen-bg text-aandacht-groen-tekst ring-1 ring-aandacht-groen-tekst hover:bg-aandacht-groen-bg hover:text-aandacht-groen-tekst",
  afwijzen: "border-aandacht-rood-rand bg-aandacht-rood-bg text-aandacht-rood-tekst hover:bg-aandacht-rood-bg hover:text-aandacht-rood-tekst",
} as const;

const base =
  "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap border font-medium transition disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-lint";

/** Verwijderen en intrekken in een rij: een `BevestigKnop` in de vorm van elke andere knop ernaast, volrood als hij
 *  scherp staat. */
export const KNOP_GEVAAR_SCHERP = "border-fout bg-fout text-paper hover:bg-fout hover:text-paper";

/** De klassen van een knop, voor een element dat geen `Button` kan zijn (een `BevestigKnop`, een link). */
export function knopKlasse(variant: Variant = "primary", size: Size = "md"): string {
  return `${base} ${vorm[size]} ${sizes[size]} ${variants[variant]}${metSchaduw(variant)}`;
}

/** Vorm en maat van een knop zonder kleur, voor een knop met een eigen kleurgedrag (`VerwijderKnop`: rustig, rood bij
 *  hover en scherp). Zo is hij in elke maat even hoog en even rond als de knop ernaast; vanaf `sm` met de schaduw van een
 *  tweede keuze. */
export function knopVorm(size: Size = "sm"): string {
  return `${base} ${vorm[size]} ${sizes[size]}${metSchaduw("secondary")}`;
}

export const KNOP_GEVAAR = knopKlasse("danger", "sm");

/** Een knop met alleen een icoon (⋯, ✕, ‹ ›): een vierkant met de vorm, rand en hover van een knop, even hoog als de
 *  knoppen ernaast (32px; besluit gebruiker 17 dec 2026: geen kleinere maat meer). Een `aria-label` is verplicht: er
 *  staat geen tekst op. */
export const ICOON_VORM = "focus-ring inline-flex h-8 min-w-[2rem] shrink-0 items-center justify-center rounded-knop border border-line bg-paper text-muted transition hover:border-lint/40 hover:shadow-zacht disabled:cursor-not-allowed disabled:opacity-50 coarse:h-11 coarse:min-w-[2.75rem]";
/** `ICOON_VORM` met de lintblauwe hover; een icoon met een eigen betekenis (akkoord groen, verwijderen rood) zet zijn
 *  eigen hoverkleur op `ICOON_VORM` (`ReviewQueue`: verwerpen). */
export const ICOON_KNOP = `${ICOON_VORM} hover:text-lint aria-expanded:border-lint aria-expanded:text-lint`;

export function IcoonKnop({ className = "", ...props }: { "aria-label": string } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" className={`${ICOON_KNOP} ${className}`} {...props} />;
}

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

export function Button({ variant = "primary", size = "md", className = "", ...props }: ButtonProps) {
  return <button className={`${knopKlasse(variant, size)} ${className}`} {...props} />;
}

interface LinkButtonProps {
  href: string;
  variant?: Variant;
  size?: Size;
  className?: string;
  onClick?: () => void;
  children: React.ReactNode;
}

export function LinkButton({
  href,
  variant = "primary",
  size = "md",
  className = "",
  onClick,
  children,
}: LinkButtonProps) {
  return (
    <Link href={href} onClick={onClick} className={`${knopKlasse(variant, size)} ${className}`}>
      {children}
    </Link>
  );
}
