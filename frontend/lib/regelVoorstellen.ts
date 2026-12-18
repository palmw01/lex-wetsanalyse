// De voorstelkaartjes van Lex op de tab Regels (ADR-021 §7, PR 6): de spiegel van `api/app/regel_voorstellen_contracts.py`
// en de rekenkern van `components/regels/RegelVoorstellen.tsx`. Lex stelt voor, de jurist maakt de regel (*Regel maken*)
// of zegt *Niet nu*; Lex schrijft geen regel.

import { aantal } from "@/lib/aantal";
import type { WaardeSoort } from "@/lib/types";
import { heeftZinnen, zinTekst, type RegelTekst } from "@/lib/regelZin";

export type RegelVoorstelSoort = "rekenregel" | "beslisregel" | "specialisatie";

/** De bepaling waar het kaartje op rust: het element, het label ("Invorderingswet 1990, art. 9 lid 5") en de letterlijke
 * dragertekst (hoogstens 600 tekens, afgekapt met "…"). */
export interface RegelVoorstelBron {
  element_id: string;
  label: string;
  citaat: string;
}

/** Er is nog geen begrip voor de uitvoer: de naam die Lex ervoor voorstelt, met de soort als die vaststaat. */
export interface UitvoerVraag {
  naam: string;
  soort: WaardeSoort | null;
  waarom: string;
}

export interface RegelVoorstel {
  id: string;
  werkgebied_id: string;
  sleutel: string;
  uitvoer: string;
  uitvoer_begrip_id: string;
  soort: RegelVoorstelSoort;
  waarom: string;
  element_ids: string[];
  /** Het concept in contract v2 (`RegelInhoud`): soort, uitvoer, lidwoord, gevallen. De api vult het bij *Regel maken*. */
  concept: { gevallen?: unknown[]; lidwoord?: string; [k: string]: unknown };
  /** De invoerbegrippen uit het regelskelet; ook wat de gevallen nog niet noemen (contract v2 kent geen invoerveld). */
  invoer: { begrip_id: string; naam: string }[];
  ontbreekt: string[];
  signalen: string[];
  /** Zonder uitvoerbegrip kan de regel nog niet gemaakt worden. */
  kan_maken: boolean;
  /** De bepaling met citaat; `null` bij een kaartje van vóór 18 dec 2026. */
  bron?: RegelVoorstelBron | null;
  /** Alleen zolang er geen uitvoerbegrip is; *Begrip maken* beantwoordt hem. */
  uitvoer_vraag?: UitvoerVraag | null;
  /** Waarom dit een regel is, in gewone taal (`waarom` is voor de audit). */
  grondslag?: string;
  /** De regelzin van het concept, gerekend door de api (dezelfde vorm als `Regel.regeltekst`). */
  regeltekst?: RegelTekst | null;
  status: "open" | "niet_nu" | "overgenomen" | "vervallen";
  reden: string;
  regel_id: string | null;
  gemaakt: string;
  gewijzigd: string;
}

export interface RegelVoorstelOvername {
  voorstel: RegelVoorstel;
  regel: { id: string; [k: string]: unknown };
  concept_overgenomen: boolean;
  melding: string;
}

/** Na *Begrip maken*: het kaartje rust op het begrip; `begrip_nieuw: false` als een begrip met die naam al bestond. */
export interface RegelVoorstelUitvoerbegrip {
  voorstel: RegelVoorstel;
  begrip: { id: string; status: string; revisie: number; [k: string]: unknown };
  begrip_nieuw: boolean;
}

const SOORT: Record<RegelVoorstelSoort, string> = {
  rekenregel: "rekenregel", beslisregel: "beslisregel", specialisatie: "specialisatie",
};

/** Een korte naam en geen zin: hoogstens acht woorden, zonder punt, puntkomma of dubbele punt. Dezelfde maat als de api
 *  aanlegt; een ouder voorstel had soms de hele wetszin als uitvoer. */
export function isKorteNaam(tekst: string): boolean {
  const t = tekst.trim();
  return !!t && t.split(/\s+/).length <= 8 && !/[.;:]/.test(t.replace(/\d[.,:]\d/g, ""));
}

/** De naam op het kaartje: de regel die het wordt ("bepalen termijnbedrag", ADR-021 §1). Vraagt Lex nog om de naam van
 *  het begrip, dan de vraag; is de uitvoer van een ouder voorstel een hele zin, dan de bepaling. */
export function voorstelTitel(v: Pick<RegelVoorstel, "uitvoer"> & Partial<Pick<RegelVoorstel, "uitvoer_vraag" | "bron">>): string {
  if (v.uitvoer_vraag) return "Wat bepaalt deze bepaling?";
  if (isKorteNaam(v.uitvoer)) return `bepalen ${v.uitvoer.trim()}`;
  return v.bron?.label?.trim() || "Voorstel bij een bepaling";
}

/** De regel onder de titel: soort en bepaling; zonder bepaling (een ouder voorstel) het aantal gevallen en passages. */
export function voorstelSub(v: Pick<RegelVoorstel, "soort" | "concept" | "element_ids" | "uitvoer">
  & Partial<Pick<RegelVoorstel, "bron" | "uitvoer_vraag">>): string {
  const soort = SOORT[v.soort] ?? v.soort;
  const label = v.bron?.label?.trim();
  // Staat het label al als titel, dan niet nog eens eronder.
  if (label && label !== voorstelTitel(v)) return `${soort} · ${label}`;
  const gevallen = Array.isArray(v.concept?.gevallen) ? v.concept.gevallen.length : 0;
  return [soort, gevallen > 1 ? aantal(gevallen, "geval", "gevallen") : "",
    aantal(v.element_ids.length, "passage", "passages")].filter(Boolean).join(" · ");
}

const LIDWOORD = /^(de|het|een|één)\s+/;

/** Eén vorm per begrip om dubbele te herkennen: kleine letters, één → een, zonder lidwoord vooraan en dubbele spaties. */
function normaal(naam: string): string {
  return naam.trim().toLowerCase().replace(/\s+/g, " ").replace(/één/g, "een").replace(LIDWOORD, "");
}

/** "Nog nodig": de begrippen die ontbreken, elk één keer en alleen korte namen. De api filtert al; dit houdt een ouder
 *  voorstel (hele zinnen, "één maand" naast "een maand") ook leesbaar. */
export function nogNodig(v: Pick<RegelVoorstel, "ontbreekt">): string[] {
  const gezien = new Set<string>();
  const uit: string[] = [];
  for (const naam of v.ontbreekt ?? []) {
    const n = normaal(naam);
    if (!n || !isKorteNaam(naam) || gezien.has(n)) continue;
    gezien.add(n);
    uit.push(naam.trim());
  }
  return uit;
}

/** Namen als "“a”", "“a” en “b”" of "“a”, “b” en nog 2". */
function namen(l: string[]): string {
  const q = l.map((n) => `“${n}”`);
  if (q.length <= 2) return q.join(" en ");
  return `${q.slice(0, 2).join(", ")} en nog ${q.length - 2}`;
}

/** De gele regel van *Te doen*: concreet wat er eerst moet, of wat de jurist met het kaartje doet. */
export function voorstelReden(v: Pick<RegelVoorstel, "kan_maken" | "ontbreekt">
  & Partial<Pick<RegelVoorstel, "uitvoer" | "uitvoer_vraag">>): string {
  if (v.uitvoer_vraag?.naam.trim()) return `Voorstel van Lex: maak eerst het begrip “${v.uitvoer_vraag.naam.trim()}”.`;
  if (!v.kan_maken) {
    return v.uitvoer && isKorteNaam(v.uitvoer) ? `Voorstel van Lex: maak eerst het begrip “${v.uitvoer.trim()}”.`
      : "Voorstel van Lex: maak eerst het begrip dat deze regel bepaalt.";
  }
  const nodig = nogNodig(v);
  if (nodig.length === 1) return `Voorstel van Lex: het begrip ${namen(nodig)} ontbreekt nog.`;
  if (nodig.length) return `Voorstel van Lex: de begrippen ${namen(nodig)} ontbreken nog.`;
  return "Voorstel van Lex: maak de regel of leg het weg.";
}

/** De eerste regelzin van het concept, als de api hem in delen levert; anders niets (de frontend typt hem niet na). */
export function eersteRegelzin(v: Pick<RegelVoorstel, "regeltekst">): RegelTekst | null {
  const rt = v.regeltekst;
  if (!rt || !heeftZinnen(rt)) return null;
  return { ...rt, gevallen: rt.gevallen!.slice(0, 1) };
}

/** De ene regel inhoud op het kaartje (zoals de definitie op de begripskaart): de hoofdzin van de regel als de api hem
 *  levert, anders de grondslag; platte tekst, zonder voorwaarden of opsommingstekens. */
export function kaartRegel(v: Pick<RegelVoorstel, "regeltekst" | "grondslag">): string {
  const geval = v.regeltekst?.gevallen?.[0];
  const hoofd = geval?.zinnen?.find((z) => z.niveau === 0);
  const zin = hoofd ? zinTekst(hoofd.delen) : (geval?.tekst ?? "").split("\n")[0];
  return (zin.trim() || v.grondslag || "").replace(/\s+/g, " ").trim();
}

/** Een citaat dat waarschijnlijk meer dan drie regels van het kaartje beslaat: dan staat er *Hele bepaling* onder. */
export function citaatIsLang(citaat: string | undefined): boolean {
  return (citaat ?? "").trim().length > 180;
}

/** Na *Regel maken*: wat de jurist moet weten, of niets als het concept er helemaal in kwam. */
export function overnameMelding(o: Pick<RegelVoorstelOvername, "concept_overgenomen" | "melding">): string | null {
  return o.concept_overgenomen ? null : o.melding || "De regel is gemaakt zonder het concept van Lex.";
}
