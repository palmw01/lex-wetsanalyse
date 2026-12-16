// Het begrippenkader van een werkgebied als kaartjes (16 dec 2026, vraag gebruiker: "identiek aan het begrippenoverzicht").
// Elk begrip is een `BegripOverzichtKaart` in het raster, en *Te doen* is geen blok erboven maar een status: een voorstel
// van Lex en een begrip om te herbeoordelen zijn kaartjes met een geel label, en de chip *Te doen* toont alleen die.
// Zuiver, zodat vitest het zonder DOM toetst.
import { filterBegrippen, isGevalideerd } from "./begrippen";
import { BEGRIP_STATUS_LABEL, BEGRIP_STATUSSEN, type BegripOverzichtRij } from "./begrippenOverzicht";
import { herbeoordelingZin } from "./herbeoordeling";
import { ALLE, TE_DOEN, pastBijFilter, teDoenFilters, teDoenTellers, type TeDoenFilter } from "./teDoen";
import type { BegripSamenvatting, BegripStatus, Herbeoordelingen } from "./types";

export type KaderFilter = TeDoenFilter<BegripStatus | "gevalideerd">;

/** De chips van elk overzicht met een werkvoorraad (`lib/teDoen.ts`): *Alle · Te doen*, dan de statussen. */
export const KADER_KEUZES = teDoenFilters<BegripStatus | "gevalideerd">([
  ...BEGRIP_STATUSSEN.map((s) => ({ waarde: s, label: BEGRIP_STATUS_LABEL[s] })),
  { waarde: "gevalideerd", label: "Gevalideerd" },
]);

/** Eén begrip van het kader met wat het kaartje zegt. */
export interface KaderBegrip {
  begrip: BegripSamenvatting;
  rij: BegripOverzichtRij;
  /** De gele regel op het kaartje: wat er te herbeoordelen is, anders het eerste aandachtspunt. */
  aandacht?: string;
  /** Herbeoordelen: het hoort bij *Te doen*. */
  teDoen: boolean;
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
    const aandacht = r
      ? `Herbeoordelen: ${herbeoordelingZin(r.koppelingen.length, r.relaties?.length ?? 0)}`
      : g
        ? `Herbeoordelen: ${g.opvolger ? `vervangen door ${g.opvolger.naam}` : "het generieke begrip veranderde"}`
        : b.aandachtspunten[0];
    return { begrip: b, rij: kaderRij(b, werkgebiedId, werkgebiedNaam), aandacht, teDoen: !!(r || g) };
  });
}

/** Wat de chip en de zoekterm overlaten. Een voorstel van Lex (een term) telt alleen bij *Alle* en *Te doen*. */
export function filterKader(kaarten: readonly KaderBegrip[], filter: KaderFilter, term: string): KaderBegrip[] {
  const gezocht = new Set(filterBegrippen(kaarten.map((k) => k.begrip), { term, status: "alle" }).map((b) => b.id));
  return kaarten.filter((k) => gezocht.has(k.begrip.id) && pastBijFilter(filter, {
    teDoen: k.teDoen, status: isGevalideerd(k.begrip) ? [k.begrip.status, "gevalideerd"] : k.begrip.status,
  }));
}

export function voorstelZichtbaar(filter: KaderFilter, naam: string, term: string): boolean {
  const t = term.trim().toLowerCase();
  return (filter === ALLE || filter === TE_DOEN) && (!t || naam.toLowerCase().includes(t));
}

/** De tellers bij de chips, zonder zoekterm: zoals in het overzicht telt een chip wat hij toont. */
export function kaderTellers(kaarten: readonly KaderBegrip[], voorstellen: number): Record<KaderFilter, number> {
  const tellers = teDoenTellers(KADER_KEUZES, kaarten, (f, k) => filterKader([k], f, "").length > 0);
  return { ...tellers, alle: tellers.alle + voorstellen, te_doen: tellers.te_doen + voorstellen };
}
