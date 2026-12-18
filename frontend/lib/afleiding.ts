import type { AnnotatieElement } from "./types";

/** De klasse waarvan een markering zegt wat zij afleidt (`afleidt`, api `jas_klassen.afleidt_past`). */
export const AFLEIDINGSREGEL = "Afleidingsregel";

const uitvoer = (s?: string | null) => (s ?? "").replace(/\s+/g, " ").trim().toLowerCase();

/** De afleidingsregel waar `el` binnen ligt en die hetzelfde afleidt, of null (besluit gebruiker 18 dec 2026; skill
 *  afleidingsregels.md, *Eén regel per uitvoer*). Met een andere uitvoer, zonder uitvoer, op dezelfde plek of als een van
 *  beide is afgewezen is het geen dubbeling; de spiegel van api `regelskelet.omvattend_met_zelfde_uitvoer`. Bij meer
 *  kandidaten de langste. */
export function omvattendMetZelfdeUitvoer(el: AnnotatieElement, elementen: AnnotatieElement[]): AnnotatieElement | null {
  const a = el.anker;
  const u = uitvoer(el.afleidt);
  if (el.klasse !== AFLEIDINGSREGEL || el.lifecycle === "rejected" || !a || !u) return null;
  const ouders = elementen.filter((o) => {
    const b = o.anker;
    return o.id !== el.id && o.klasse === AFLEIDINGSREGEL && o.lifecycle !== "rejected" && !!b && b.lid === a.lid
      && b.start <= a.start && a.eind <= b.eind && (b.start !== a.start || b.eind !== a.eind) && uitvoer(o.afleidt) === u;
  });
  return ouders.reduce<AnnotatieElement | null>((max, o) =>
    !max || o.anker!.eind - o.anker!.start > max.anker!.eind - max.anker!.start ? o : max, null);
}
