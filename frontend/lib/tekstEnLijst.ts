/** Twee kolommen op de breedte van het blok (melding gebruiker 23 nov 2026): tekst en lijst (`components/ui/TekstEnLijst.tsx`)
 *  en een object met een zijkolom (`SplitDetail` in `components/ui/Pagina.tsx`), de CSS in `app/globals.css`. Voor tekst en
 *  lijst: wanneer ze naast elkaar staan, en
 *  hoe de verdeling te verslepen is. Puur, getest in `tekstEnLijst.test.ts`; die toetst ook dat de CSS dezelfde waarden
 *  gebruikt, want de CSS kan geen constante lezen. */

/** Vanaf deze breedte van het blok zelf (niet van het scherm) staat een paneel in twee kolommen, op elke plek dezelfde
 *  (besluit gebruiker 17 dec 2026: "kies een passende px voor de panelen", voor alle panelen): 768 px. Een breed paneel
 *  naast het gesprek krijgt ze dus al, niet pas een vergroot paneel; de lijst houdt dan ±320 px, de inhoud naast een
 *  zijkolom van 20rem ±430 px. */
export const TWEE_KOLOMMEN = "48rem";

/** Tekst en lijst (`TekstEnLijst`): de annotatie en het diagram. */
export const TEKST_EN_LIJST_BREED = TWEE_KOLOMMEN;

/** Een object met een zijkolom (`SplitDetail`: inhoud plus een zijkolom van 20rem): het begrip, de regel, het element. */
export const SPLIT_DETAIL_BREED = TWEE_KOLOMMEN;

/** Smal staat de tekst bovenin, hoogstens zo hoog; de lijst krijgt de rest. */
export const TEKST_MAX_SMAL = "45%";

/** Het deel van de breedte voor de tekst (procent), standaard: de wettekst leest het meest, de kaartjes passen in de rest. */
export const AANDEEL_STANDAARD = 57;
/** Verslepen kan tussen deze grenzen: smaller wordt de tekst of de lijst onleesbaar. */
export const AANDEEL_MIN = 35;
export const AANDEEL_MAX = 75;
/** Eén pijltjesstap op de scheiding. */
export const AANDEEL_STAP = 2;

/** Het deel van de hoogte van de tekstkolom voor het venster onder de tekst (`TekstEnLijst onderTekst`, *Over deze
 *  bepaling*), standaard en de grenzen bij verslepen (vraag gebruiker 17 dec 2026: groter en kleiner te maken). */
export const ONDER_STANDAARD = 35;
export const ONDER_MIN = 15;
export const ONDER_MAX = 75;
export const OPSLAG_ONDER = "lex.tekstEnLijst.onder";

export function begrensOnder(aandeel: number): number {
  return Math.round(Math.min(ONDER_MAX, Math.max(ONDER_MIN, aandeel)));
}

/** Het deel voor het venster onder de tekst als de scheiding op `y` staat, in een kolom van `boven` tot `boven + hoogte`. */
export function onderUitPositie(y: number, boven: number, hoogte: number): number {
  if (hoogte <= 0) return ONDER_STANDAARD;
  return begrensOnder(((boven + hoogte - y) / hoogte) * 100);
}

/** Het deel na een toets op de scheiding; `null` = geen toets ervoor. Het venster staat onder: ↑ maakt het groter. */
export function onderNaToets(huidig: number, toets: string): number | null {
  if (toets === "ArrowUp") return begrensOnder(huidig + AANDEEL_STAP);
  if (toets === "ArrowDown") return begrensOnder(huidig - AANDEEL_STAP);
  if (toets === "Home") return ONDER_MAX;
  if (toets === "End") return ONDER_MIN;
  return null;
}

/** Een bewaard deel voor het venster onder de tekst, of `undefined` als het geen geldig getal binnen de grenzen is. */
export function leesOnder(ruw: unknown): number | undefined {
  return typeof ruw === "number" && Number.isFinite(ruw) && ruw >= ONDER_MIN && ruw <= ONDER_MAX ? ruw : undefined;
}

/** Per browser bewaard (`lib/opslag.ts`): één verdeling voor elke plek, want het is een leesvoorkeur. */
export const OPSLAG_AANDEEL = "lex.tekstEnLijst.aandeel";

export function begrensAandeel(aandeel: number): number {
  return Math.round(Math.min(AANDEEL_MAX, Math.max(AANDEEL_MIN, aandeel)));
}

/** Het aandeel van de tekst als de scheiding op `x` staat, in een blok van `links` tot `links + breedte`. */
export function aandeelUitPositie(x: number, links: number, breedte: number): number {
  if (breedte <= 0) return AANDEEL_STANDAARD;
  return begrensAandeel(((x - links) / breedte) * 100);
}

/** Het aandeel na een toets op de scheiding; `null` = geen toets voor de scheiding. De tekst staat links: → maakt hem breder. */
export function aandeelNaToets(huidig: number, toets: string): number | null {
  if (toets === "ArrowRight") return begrensAandeel(huidig + AANDEEL_STAP);
  if (toets === "ArrowLeft") return begrensAandeel(huidig - AANDEEL_STAP);
  if (toets === "Home") return AANDEEL_MIN;
  if (toets === "End") return AANDEEL_MAX;
  return null;
}

/** Een bewaard aandeel, of `undefined` als het geen geldig getal binnen de grenzen is. */
export function leesAandeel(ruw: unknown): number | undefined {
  return typeof ruw === "number" && Number.isFinite(ruw) && ruw >= AANDEEL_MIN && ruw <= AANDEEL_MAX ? ruw : undefined;
}
