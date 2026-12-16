// Het begrippenkader van een werkgebied als kaartjes (16 dec 2026, vraag gebruiker: "identiek aan het begrippenoverzicht").
// Elk begrip is een `BegripOverzichtKaart` in het raster, en *Te doen* is geen blok erboven maar een status: een voorstel
// van Lex en een begrip om te herbeoordelen zijn kaartjes met een geel label, en de chip *Te doen* toont alleen die.
// Zuiver, zodat vitest het zonder DOM toetst.
import { filterBegrippen } from "./begrippen";
import { type BegripOverzichtRij } from "./begrippenOverzicht";
import { herbeoordelingZin } from "./herbeoordeling";
import { ALLE, parseStand, pastBijStatus, statusFilters, statusTellers, teDoenStand, type Stand, type StatusFilter } from "./status";
import type { BegripSamenvatting, Herbeoordelingen } from "./types";

/** De chips van een begrip (`lib/status.ts`): *Alle · Te doen · Geaccordeerd · Gevalideerd · Vervangen*, zoals het overzicht. */
export const KADER_KEUZES = statusFilters("begrip");
export type KaderFilter = StatusFilter<(typeof KADER_KEUZES)[number]["waarde"]>;

/** Eén begrip van het kader met wat het kaartje zegt. */
export interface KaderBegrip {
  begrip: BegripSamenvatting;
  rij: BegripOverzichtRij;
  /** De ene status van het kaartje: die van de api, of *Te doen* als de bron sindsdien veranderde (de herbeoordelingen,
   *  die de api apart geeft omdat ze de bronboom vragen). */
  stand?: Stand;
  /** Wat aandacht vraagt zonder dat het te doen is (het eerste aandachtspunt), als gele regel zonder label. */
  aandacht?: string;
}

/** Een begrip van het kader in de vorm van het overzicht (`BegripOverzichtRij`). Ook een generiek begrip opent hier in
 *  het werkgebied. */
export function kaderRij(b: BegripSamenvatting, werkgebiedId: string, werkgebiedNaam: string): BegripOverzichtRij {
  return {
    id: b.id, iri: b.iri, werkgebied_id: werkgebiedId, werkgebied_naam: werkgebiedNaam, kader: b.kader,
    naam: b.inhoud.naam, alternatieve_termen: b.inhoud.alternatieve_termen ?? [], status: b.status, revisie: b.revisie,
    definitie: b.inhoud.definitie ?? "", definitie_herkomst: b.inhoud.definitie_herkomst || null,
    vervangen_door: b.vervangen_door ? { begrip_id: b.vervangen_door.begrip_id, naam: b.vervangen_door.naam } : null,
    aantal_dragend: b.aantal_koppelingen, geaccordeerd_op: b.geaccordeerd_op, gewijzigd: b.gewijzigd,
    stand: parseStand(b.stand),
  };
}

/** De begrippen van het kader, met wat er bij elk te doen is. Een begrip dat een regel benoemt (V11) staat apart. */
export function kaderBegrippen(begrippen: readonly BegripSamenvatting[], h: Herbeoordelingen | null,
  werkgebiedId: string, werkgebiedNaam: string): KaderBegrip[] {
  const geraakt = new Map((h?.begrippen ?? []).map((b) => [b.begrip_id, b]));
  const generiek = new Map((h?.generiek ?? []).map((g) => [g.begrip_id, g]));
  return begrippen.map((b) => {
    const r = geraakt.get(b.id);
    const g = generiek.get(b.id);
    const herbeoordelen = r
      ? `Herbeoordelen: ${herbeoordelingZin(r.koppelingen.length, r.relaties?.length ?? 0)}`
      : g
        ? `Herbeoordelen: ${g.opvolger ? `vervangen door ${g.opvolger.naam}` : "het generieke begrip veranderde"}`
        : "";
    // Een vervangen begrip blijft vervangen: dat wint bij samenloop (`api/app/weergavestatus.py`).
    const stand = herbeoordelen && b.status !== "vervangen" ? teDoenStand(herbeoordelen) : parseStand(b.stand);
    const aandacht = stand?.status === "te_doen" ? undefined : b.aandachtspunten[0];
    return { begrip: b, rij: { ...kaderRij(b, werkgebiedId, werkgebiedNaam), stand }, stand, aandacht };
  });
}

/** Wat de chip en de zoekterm overlaten. Een voorstel van Lex (een term) telt alleen bij *Alle* en *Te doen*. */
export function filterKader(kaarten: readonly KaderBegrip[], filter: KaderFilter, term: string): KaderBegrip[] {
  const gezocht = new Set(filterBegrippen(kaarten.map((k) => k.begrip), { term, status: "alle" }).map((b) => b.id));
  return kaarten.filter((k) => gezocht.has(k.begrip.id) && pastBijStatus(filter, k.stand));
}

export function voorstelZichtbaar(filter: KaderFilter, naam: string, term: string): boolean {
  const t = term.trim().toLowerCase();
  return (filter === ALLE || filter === "te_doen") && (!t || naam.toLowerCase().includes(t));
}

/** De tellers bij de chips, zonder zoekterm: zoals in het overzicht telt een chip wat hij toont. */
export function kaderTellers(kaarten: readonly KaderBegrip[], voorstellen: number): Record<KaderFilter, number> {
  const tellers = statusTellers(KADER_KEUZES, kaarten, (k) => k.stand);
  return { ...tellers, alle: tellers.alle + voorstellen, te_doen: tellers.te_doen + voorstellen };
}
