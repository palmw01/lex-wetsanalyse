// Eén manier van bewerken (4 nov 2026, naar het voorbeeld van Claude: een bericht ter plekke aanpassen). De tekst
// wordt op dezelfde plek een invoerveld, met daaronder rechts *Annuleren* · *Opslaan*. Escape annuleert,
// Ctrl/⌘+Enter slaat op, en Enter in een veld van één regel ook. Pure regels, zodat ze zonder DOM te testen zijn
// (lib/bewerken.test.ts); `components/ui/Bewerkbaar.tsx` draagt de vorm.

export type BewerkToets = "annuleren" | "opslaan" | null;

/** Wat een toets in een bewerkveld doet. `regel`: een veld van één regel (Enter slaat op); in een tekstvak is Enter
 *  een nieuwe regel en slaat alleen Ctrl/⌘+Enter op. Tijdens het samenstellen van een teken (IME) doet een toets
 *  niets. */
export function bewerkToets(e: { key: string; ctrlKey?: boolean; metaKey?: boolean; shiftKey?: boolean; isComposing?: boolean },
  regel: boolean): BewerkToets {
  if (e.isComposing) return null;
  if (e.key === "Escape") return "annuleren";
  if (e.key !== "Enter") return null;
  if (e.ctrlKey || e.metaKey) return "opslaan";
  return regel && !e.shiftKey ? "opslaan" : null;
}

/** Is er iets veranderd? Witruimte aan de randen telt niet; sleutelvolgorde ook niet. */
export function isGewijzigd<T>(begin: T, nu: T): boolean {
  const norm = (v: unknown): unknown => typeof v === "string" ? v.trim()
    : Array.isArray(v) ? v.map(norm)
    : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a.localeCompare(b)).map(([k, x]) => [k, norm(x)]))
    : v;
  return JSON.stringify(norm(begin)) !== JSON.stringify(norm(nu));
}

/** Eén veld waarop een ander je voor was: hun stand (nu bewaard) en de jouwe (het concept), elk als één regel. */
export interface StandVerschil { veld: string; hun: string; jouw: string }

const MAX_STAND = 240;
function standTekst(v: unknown): string {
  const t = typeof v === "string" ? v.trim() : v === undefined || v === null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
  return t.length > MAX_STAND ? `${t.slice(0, MAX_STAND)}…` : t;
}

/** Wat een ander veranderde sinds je een blok opende (review F4, 18 dec 2026): bij een object de velden die tussen
 *  `geopend` en `nu` verschillen, met hun stand en die van jou; bij elke andere waarde (een lijst, een tekst) één regel
 *  zonder veldnaam. Generiek voor elk blok van `useBewerken`, zodat een melding beide standen kan noemen zonder dat het
 *  blok iets hoeft te weten. */
export function standVerschil<T>(geopend: T, nu: T, concept: T): StandVerschil[] {
  const isObject = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
  if (isObject(geopend) && isObject(nu) && isObject(concept)) {
    const velden = [...new Set([...Object.keys(geopend), ...Object.keys(nu)])];
    return velden.filter((k) => isGewijzigd(geopend[k], nu[k]))
      .map((veld) => ({ veld, hun: standTekst(nu[veld]), jouw: standTekst(concept[veld]) }));
  }
  return isGewijzigd(geopend, nu) ? [{ veld: "", hun: standTekst(nu), jouw: standTekst(concept) }] : [];
}
