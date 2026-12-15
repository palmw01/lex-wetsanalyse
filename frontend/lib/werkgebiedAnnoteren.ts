// Lex annoteert het werkgebied (spoor D, fase B).
//
// De werkvoorraad komt van de api (`GET /v1/werkgebieden/{id}/annotatie-werkvoorraad`); de run
// draait in graph-qa (`agent/werkgebied_annotatie.py`). Lex begint nooit zonder akkoord: hij zegt in
// het gesprek wat er gebeurt en wat het kost (een `bevestiging`), en de werkplek start pas met
// `bevestigd: <aantal>`. Is de werkvoorraad intussen veranderd, dan weigert graph-qa en komt er een
// nieuwe bevestiging.
//
// Pure functies, zodat de teksten en de tellingen zonder DOM te testen zijn
// (lib/werkgebiedAnnoteren.test.ts).

import { aantal } from "./aantal";
import type { ThreadItem } from "./threadItem";
import type { Bevestiging, RegieOpdracht } from "./types";

/** De vraag die in het gesprek komt te staan; graph-qa herkent hem ook zonder `modus`. */
export const ANNOTEER_PROMPT = "Annoteer het werkgebied";

/** Zoveel bepalingen per run (`PLAFOND` in graph-qa); de rest blijft nieuw voor een volgende run. */
export const PLAFOND = 40;

const BEVESTIG_SOORTEN = new Set<unknown>(["werkgebied_annoteren", "begrippen_verdiepen", "regie"]);
/** De opdrachten van een regie (api `Bevestiging.opdracht`); begrippen en regels sinds de werkvolgorde (fase 4d, G11),
 *  en de begrippen uitwerken: per begrip dat niet af is een deelgesprek. */
const REGIE_OPDRACHTEN = new Set<unknown>(["bronnen", "annoteren", "begrippen", "regels", "begrippen_uitwerken"] satisfies RegieOpdracht[]);

/** Soort, werkgebied, aantal en schatting: wat elke bevestiging draagt. */
function bevestigingBasis(r: Record<string, unknown>): Bevestiging | undefined {
  // Een soort die deze werkplek niet kent, krijgt geen knop: liever niets dan een knop die iets anders start.
  if (!BEVESTIG_SOORTEN.has(r.soort)) return undefined;
  if (typeof r.werkgebied_id !== "string" || !r.werkgebied_id) return undefined;
  if (typeof r.aantal !== "number" || !Number.isInteger(r.aantal) || r.aantal < 0) return undefined;
  const schatting = typeof r.schatting === "number" && Number.isFinite(r.schatting) ? r.schatting : null;
  return { soort: r.soort as Bevestiging["soort"], werkgebied_id: r.werkgebied_id, aantal: r.aantal, schatting };
}

/** Een regie (ADR-012) start alleen met het plan dat Lex voorstelde; zonder geldig plan geen knop. */
function metPlan(uit: Bevestiging, r: Record<string, unknown>): Bevestiging | undefined {
  if (typeof r.plan_id !== "string" || !/^[0-9a-f]{16}$/.test(r.plan_id)) return undefined;
  if (!REGIE_OPDRACHTEN.has(r.opdracht)) return undefined;
  return { ...uit, plan_id: r.plan_id, opdracht: r.opdracht as RegieOpdracht, ...(r.volgorde === true ? { volgorde: true } : {}) };
}

/** Alleen een bereik dat deze werkplek kent; anders het hele werkgebied, zoals een oud bericht. */
function metBereik(uit: Bevestiging, r: Record<string, unknown>): Bevestiging {
  if (r.soort !== "werkgebied_annoteren" || r.bereik !== "deelvragen") return uit;
  const deelvraag = typeof r.deelvraag_id === "string" && /^[A-Za-z0-9-]{1,64}$/.test(r.deelvraag_id) ? r.deelvraag_id : undefined;
  return { ...uit, bereik: "deelvragen", ...(deelvraag ? { deelvraag_id: deelvraag } : {}) };
}

export function parseBevestiging(ruw: unknown): Bevestiging | undefined {
  if (!ruw || typeof ruw !== "object") return undefined;
  const r = ruw as Record<string, unknown>;
  const uit = bevestigingBasis(r);
  if (!uit) return undefined;
  return r.soort === "regie" ? metPlan(uit, r) : metBereik(uit, r);
}

/** Het antwoord op een bevestiging: de knop (gestart) of *Annuleren*. */
export type BevestigingKeuze = "gestart" | "geannuleerd";

/** De tekst van het user-bericht bij *Annuleren*. */
export const ANNULEER_TEKST = "Annuleren";

export function parseBevestigingKeuze(ruw: unknown): BevestigingKeuze | undefined {
  const keuze = ruw && typeof ruw === "object" ? (ruw as Record<string, unknown>).keuze : undefined;
  return keuze === "gestart" || keuze === "geannuleerd" ? keuze : undefined;
}

/** Welke voorstellen zijn afgehandeld, en hoe: per item met een bevestiging het eerste antwoord dat erna
 *  komt, vóór het volgende voorstel. Een antwoord hoort dus nooit bij een ouder voorstel dan het laatste.
 *  Een voorstel zonder antwoord (ook van vóór deze regel) houdt zijn knoppen. */
export function afgehandeld(items: ThreadItem[]): Map<string, BevestigingKeuze> {
  const uit = new Map<string, BevestigingKeuze>();
  let open: string | undefined;
  for (const it of items) {
    if ((it.type === "antwoord" || it.type === "artefact") && it.bevestiging) open = it.id;
    else if (open && it.type === "user" && it.bevestigingKeuze) {
      uit.set(open, it.bevestigingKeuze);
      open = undefined;
    }
  }
  return uit;
}

/** De vraag bij de knop van een regie; graph-qa herkent de opdracht aan de actie, niet aan deze tekst. */
export function regiePrompt(opdracht: RegieOpdracht, volgorde = false): string {
  if (volgorde) return "Werk dit werkgebied uit";
  if (opdracht === "begrippen_uitwerken") return "Werk alle begrippen uit";
  return opdracht === "bronnen" ? "Zoek per deelvraag de bronnen" : "Annoteer per deelvraag de kern";
}

export function deelgesprekken(n: number): string {
  return aantal(n, "deelgesprek", "deelgesprekken");
}

export function bepalingen(n: number): string {
  return aantal(n, "bepaling", "bepalingen");
}
