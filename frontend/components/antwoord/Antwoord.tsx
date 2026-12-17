"use client";

// Het antwoord als sjabloon (ADR-008): vaste blokken, gewoon in de tekst van het gesprek. Geen kaart, geen achtergrond:
// een sjabloon is een vorm van antwoorden, geen artefact. Elk blok hoort bij één component, en een soort zonder
// component compileert niet (`BLOKKEN`). Wat Lex schreef staat onder een eigen kop; de rest komt uit de bron.

import Link from "next/link";

import { StandMelding } from "@/components/ui/StandMelding";
import { NOG_NIET_IN_WERKING, TEKSTSTAND_LABEL, WETTEKST_LIVE, tekstBijMeldingen, tekstPeriode } from "@/lib/herkomst";
import { Citaat } from "@/components/ui/Citaat";
import { StandLabel, StatusLabel } from "@/components/ui/Lijst";
import { standUitAntwoord } from "@/lib/status";
import { StukVindplaats, Vindplaats } from "./Vindplaats";
import { ContenttoetsBlok } from "./ContenttoetsBlok";
import { ConnectorTekst } from "@/components/wettekst/ConnectorTekst";
import { Markdown } from "@/components/werkplek/Markdown";
import { gezamenlijkTekst, groepeerWettekst, tellingTekst, type Antwoord as AntwoordData, type AntwoordBlok, type AntwoordDefinitie, type BlokSoort } from "@/lib/antwoord";
import { geldtVoor } from "@/lib/geldigheid";
import { bronHref } from "@/lib/url";

/** "19.523", zoals de statusregel van Lex en de Markdown van het antwoord (`bronmodel.antwoord.getal`). */
const getal = (n: number) => new Intl.NumberFormat("nl-NL").format(n);
import { RANGNAAM, rangZin } from "@/lib/bronnen";
import type { Rang } from "@/lib/antwoord";
import { begripPad, generiekPad, regelPad } from "@/lib/werkgebiedPaden";
import { datumTekst } from "@/lib/datum";
import type { Bron } from "@/lib/types";
import { aantal } from "@/lib/aantal";

/** Waar de definitie geldt, in woorden met de regeling (`lib/geldigheid.ts`); de formule zelf als titel. Een ouder
 *  bericht draagt alleen de formule. */
function Bereik({ definitie: d }: { definitie: AntwoordDefinitie }) {
  const woorden = geldtVoor(d.bereik_soort, { waarde: d.bereik_waarde, regeling: d.vindplaats.regeling });
  if (woorden) return <span title={d.bereik ? `“${d.bereik}”` : undefined} data-bereik={d.bereik_soort}> · {woorden}</span>;
  return d.bereik ? <> · geldt voor “{d.bereik}”</> : null;
}

function Sectie({ kop, children }: { kop: string; children: React.ReactNode }) {
  return <section className="space-y-1.5"><h3 className="text-sm font-semibold text-lint">{kop}</h3>{children}</section>;
}

type Blok<S extends BlokSoort> = Extract<AntwoordBlok, { soort: S }>;
type Props<S extends BlokSoort> = { blok: Blok<S>; bronnen?: readonly Bron[]; nietLetterlijk?: readonly string[];
  /** Zinnen van de toelichting zonder steun in wat het antwoord toont (`grounding.interpretatie`). */
  interpretatie?: readonly string[] };

/** De rangnaam als label (ADR-020 R7), of niets als de code de rang niet kent (een ouder bericht). */
function RangLabel({ rang }: { rang?: Rang | null }) {
  return rang ? <span data-rang={rang}><StatusLabel toon="neutraal" klein>{RANGNAAM[rang]}</StatusLabel></span> : null;
}

/** De rang die het wettekstblok bij een artikel toont: alleen als een bepaling geen norm is (R2: een beleidsregel staat in
 *  het wettekstblok, zichtbaar als beleid). Een gewoon wetsartikel krijgt geen label: dat is wat het blok al zegt. */
function beleidsrang(rangen: (Rang | null | undefined)[]): Rang | null {
  return rangen.find((r): r is Rang => !!r && r !== 1) ?? null;
}

const BLOKKEN: { [S in BlokSoort]: (p: Props<S>) => React.ReactNode } = {
  definities: ({ blok }) => (
    <Sectie kop={blok.items.length === 1 ? "Wettelijke definitie" : "Wettelijke definities"}>
      <div className="space-y-3">
        {blok.items.map((d) => (
          <div key={d.vindplaats.iri} className="space-y-1">
            <Citaat>{d.tekst}</Citaat>
            <p className="text-xs text-muted"><Vindplaats vindplaats={d.vindplaats} /><Bereik definitie={d} /></p>
            {/* De begrippen uit dezelfde bepaling die deze definitie zelf gebruikt: zonder die lees je haar niet goed. */}
            {!!d.gebruikt?.length && (
              <div className="space-y-2 border-l-2 border-line pl-3" data-gebruikt-begrip>
                <p className="text-xs font-medium text-muted">{d.gebruikt.length === 1 ? "Gebruikt begrip" : "Gebruikte begrippen"}</p>
                {d.gebruikt.map((g) => (
                  <div key={g.vindplaats.iri} className="space-y-1">
                    <Citaat>{g.tekst}</Citaat>
                    <p className="text-xs text-muted"><Vindplaats vindplaats={g.vindplaats} /></p>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </Sectie>
  ),
  begrippen: ({ blok }) => (
    <Sectie kop="Vastgelegd begrip">
      <p className="text-xs text-muted">Een analyse-uitkomst van juristen, geen wettelijke definitie.</p>
      <ul className="space-y-2">
        {blok.items.map((b) => (
          <li key={b.id} className="space-y-0.5">
            <p className="flex flex-wrap items-center gap-2">
              <Link href={b.werkgebied_id ? begripPad(b.werkgebied_id, b.id) : generiekPad(b.id)} className="focus-ring rounded font-medium text-lint underline underline-offset-2">{b.naam}</Link>
              <StandLabel klein stand={standUitAntwoord(b)} />
              {b.generiek && <span className="text-xs text-muted">Generiek</span>}
            </p>
            {b.definitie && <p>{b.definitie}</p>}
            {b.generiek
              ? <p className="text-xs text-muted">Generiek begrip, voor alle werkgebieden</p>
              : b.werkgebied && <p className="text-xs text-muted">Werkgebied {b.werkgebied}</p>}
          </li>
        ))}
      </ul>
    </Sectie>
  ),
  regels: ({ blok }) => (
    <Sectie kop={blok.items.length === 1 ? "Vastgelegde afleidingsregel" : "Vastgelegde afleidingsregels"}>
      <p className="text-xs text-muted">Analyse-uitkomsten van juristen, geen wettekst. Ze rusten op de genoemde bepalingen.</p>
      <ul className="space-y-3">
        {blok.items.map((r) => (
          <li key={r.id} className="space-y-1" data-antwoord-regel={r.id}>
            <p className="flex flex-wrap items-center gap-2">
              {r.werkgebied_id
                ? <Link href={regelPad(r.werkgebied_id, r.id)} className="focus-ring rounded font-medium text-lint underline underline-offset-2">{r.naam || r.uitvoer || r.id}</Link>
                : <span className="font-medium">{r.naam || r.uitvoer || r.id}</span>}
              <StandLabel klein stand={standUitAntwoord(r)} />
              {r.beleidsregel && <span className="text-xs text-muted">Beleidsregel</span>}
              {r.open_punten > 0 && <span className="text-xs text-muted">{aantal(r.open_punten, "open punt", "open punten")}</span>}
            </p>
            {r.vervangen_door && <p className="text-xs text-muted">Vervangen door {r.vervangen_door.naam || r.vervangen_door.id}</p>}
            {r.vervangt.length > 0 && <p className="text-xs text-muted">Vervangt {r.vervangt.map((v) => v.naam || v.id).join(", ")}</p>}
            {r.gevallen.length > 0 && (
              <ul className="list-disc space-y-1 pl-5">
                {r.gevallen.map((g, i) => {
                  // De dragers van dit geval (of van de hele regel bij één geval), één keer per vindplaats en rol.
                  const bij = r.dragers.filter((d) => d.vindplaats && d.beoordeling !== "afgewezen" &&
                    (d.geval === g.label || (!d.geval && r.gevallen.length === 1)));
                  const regels = [...new Map(bij.map((d) => [`${d.rol}|${d.vindplaats}`, d])).values()];
                  return (
                    <li key={i} data-regel-geval={g.label}>
                      {/* De tekst kan een lijst voorwaarden dragen, regel voor regel (`regeltekst.gevallen`). */}
                      <span className="whitespace-pre-line">{g.label && <span className="font-medium">{g.label}: </span>}{g.tekst}</span>
                      {regels.length > 0 && (
                        <p className="text-xs text-muted">Rust op: {regels.map((d) => `${d.vindplaats} (${d.rol})`).join("; ")}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
            {r.dragers.some((d) => d.vindplaats && !d.geval) && r.gevallen.length !== 1 && (
              <p className="text-xs text-muted">Rust op: {[...new Set(r.dragers.filter((d) => d.vindplaats && !d.geval && d.beoordeling !== "afgewezen")
                .map((d) => d.vindplaats))].join("; ")}</p>
            )}
          </li>
        ))}
      </ul>
    </Sectie>
  ),
  wettekst: ({ blok }) => (
    <Sectie kop="Wettekst">
      <div className="space-y-4">
        {groepeerWettekst(blok.items).map((g) => g.artikel ? (
          // Leden van één artikel onder één kop; elk lid houdt zijn eigen link (naast het gesprek, of naar de bron).
          <div key={g.artikel.iri} className="space-y-2" data-wettekst-artikel={g.artikel.iri}>
            <p className="flex flex-wrap items-center gap-2 text-xs font-medium text-muted"><Vindplaats vindplaats={g.artikel} /><RangLabel rang={beleidsrang(g.items.map(({ item }) => item.rang))} /></p>
            {g.items.map(({ item: b, lid }) => (
              <div key={b.vindplaats.iri} className="space-y-1">
                {b.nog_niet_in_werking && <StandMelding meldingen={[NOG_NIET_IN_WERKING]} />}
                <p className="text-xs text-muted"><Vindplaats vindplaats={{ ...b.vindplaats, label: `lid ${lid}` }} kort /></p>
                <Citaat>{b.tekst}</Citaat>
              </div>
            ))}
          </div>
        ) : g.items.map(({ item: b }) => (
          <div key={b.vindplaats.iri} className="space-y-1">{b.nog_niet_in_werking && <StandMelding meldingen={[NOG_NIET_IN_WERKING]} />}<Citaat>{b.tekst}</Citaat><p className="flex flex-wrap items-center gap-2 text-xs text-muted"><Vindplaats vindplaats={b.vindplaats} /><RangLabel rang={beleidsrang([b.rang])} /></p></div>
        )))}
      </div>
    </Sectie>
  ),
  citaten: ({ blok, bronnen, nietLetterlijk }) => (
    <Sectie kop="Onderbouwing">
      <div className="space-y-3">
        {blok.items.map((c, i) => (
          <div key={`${c.vindplaats.iri}-${i}`} className="space-y-1">
            <Citaat>{c.tekst}</Citaat>
            <p className="text-xs text-muted"><Vindplaats vindplaats={c.vindplaats} /></p>
            {c.waarom && (
              <div data-door="lex">
                <p className="text-xs text-muted">Toelichting van Lex</p>
                <Markdown tekst={c.waarom} bronnen={bronnen} nietLetterlijk={nietLetterlijk} />
              </div>
            )}
          </div>
        ))}
      </div>
    </Sectie>
  ),
  verwijzingen: ({ blok }) => (
    <Sectie kop="Verwijzingen">
      <ul className="ml-4 list-disc space-y-0.5">{blok.items.map((v) => <li key={v.iri}><Vindplaats vindplaats={v} /></li>)}</ul>
    </Sectie>
  ),
  annotaties: ({ blok }) => (
    <Sectie kop={`Markeringen (${blok.totaal})`}>
      <ul className="ml-4 list-disc space-y-0.5">
        {blok.items.map((m) => <li key={m.id}><span className="font-medium">{m.klasse}:</span> {m.tekst}{m.vindplaats && <span className="text-xs text-muted"> · {m.vindplaats}</span>}</li>)}
      </ul>
      {!blok.volledig && <p className="text-xs text-muted">Dit zijn niet alle markeringen.</p>}
    </Sectie>
  ),
  // Een zin die op niets rust dat het antwoord toont, staat gemarkeerd als interpretatie van Lex: de jurist ziet waar Lex
  // verder gaat dan de tekst erboven (acceptatie 19 nov 2026, "belastingschuldige").
  toelichting: ({ blok, bronnen, nietLetterlijk, interpretatie }) => (
    <Sectie kop={blok.kop}><Markdown tekst={blok.tekst} bronnen={bronnen} nietLetterlijk={nietLetterlijk} interpretatie={interpretatie} /></Sectie>
  ),
  twijfel: ({ blok, bronnen, nietLetterlijk }) => (
    <Sectie kop="Twijfel en aannames">
      <ul className="ml-4 list-disc space-y-0.5">{blok.punten.map((p) => <li key={p}><Markdown tekst={p} bronnen={bronnen} nietLetterlijk={nietLetterlijk} /></li>)}</ul>
    </Sectie>
  ),
  // Een bron naast de wet (ADR-013): letterlijk, met haar eigen vindplaats, en zichtbaar geen wettekst.
  extern: ({ blok }) => (
    <Sectie kop={blok.kop}>
      {/* De rang als label (ADR-020 R7): uit de code, nooit uit het model; een ouder bericht heeft hem niet. */}
      <RangLabel rang={blok.rang} />
      {blok.brontype === WETTEKST_LIVE
        ? <p className="text-xs text-muted">Wettekst van overheid.nl, letterlijk, maar niet uit de kennisgraaf.</p>
        // De regel van de connector zelf (een kennisgroepstandpunt: beleid, bindend voor de inspecteur), uit de code.
        : blok.status_regel
          ? <p className="text-xs font-medium text-muted" data-status-regel>{blok.status_regel}</p>
          : <p className="text-xs text-muted" data-rangzin>{rangZin(blok.brontype, blok.rang)}</p>}
      {/* Bij welke tekst van de bepaling het stuk hoort (een uitspraak bij een eerdere versie van het artikel); bij een
          wettekst buiten de graaf welke tekst het is. */}
      <StandMelding meldingen={tekstBijMeldingen(blok, blok.brontype)} />
      {/* Wat Lex over dit stuk zegt, boven de passages waarop het rust. */}
      {blok.kern && <p className="text-lees" data-extern-kern={blok.id}>{blok.kern}</p>}
      <div data-extern={blok.id}>
        <ConnectorTekst passages={blok.passages} />
      </div>
      <p className="text-xs text-muted">
        {/* Het stuk opent als tab naast het gesprek, met de passages die Lex citeerde gemarkeerd (het bronvenster, PR 6). */}
        <StukVindplaats brontype={blok.brontype} id={blok.id} label={blok.label} link={blok.link} voorbeeld={blok.passages}
          tekst={blok} gelezen={blok.bron_hash ? { bron_hash: blok.bron_hash, passages: blok.passages.map((p) => p.nr) } : undefined} />
        {/* De datum en het soort uit de metadata van het stuk, niet uit de tekst van Lex. */}
        {(blok.soort_stuk || blok.datum) && <span data-extern-meta> · {[blok.soort_stuk, datumTekst(blok.datum)].filter(Boolean).join(", ")}</span>}
      </p>
    </Sectie>
  ),
  // Een lijst gevonden stukken: elk feit uit de zoekrijen, met wat er gezocht is. Gevonden, niet gelezen.
  stukken: ({ blok }) => (
    <Sectie kop={blok.kop}>
      {/* Een telvraag: eerst het aantal dat de bron telt, en de verdeling als de bron die geeft. */}
      {blok.telling && (
        <div className="space-y-1" data-telling>
          <p className="font-medium">{tellingTekst(blok.telling)}{!blok.telling.per?.length && blok.telling.zonder_verdeling ? ` ${blok.telling.zonder_verdeling}` : ""}</p>
          {!!blok.telling.per?.length && (
            <ul className="text-sm" data-telling-per={blok.telling.per_wat}>
              {blok.telling.per.map((p) => <li key={p.waarde}>{p.waarde}: {getal(p.aantal)}</li>)}
            </ul>
          )}
        </div>
      )}
      <ul className="space-y-2" data-stukken={blok.brontype}>
        {blok.items.map((s) => (
          <li key={s.id} className="space-y-0.5" data-stuk={s.id}>
            <p className="flex flex-wrap items-center gap-2">
              {/* Een leesbaar stuk opent als tab (het venster haalt het op); zonder tekst: de bron zelf. */}
              {s.leesbaar === false
                ? (bronHref(s.link) ? <a href={bronHref(s.link)} target="_blank" rel="noopener noreferrer" className="focus-ring rounded font-medium text-lint underline underline-offset-2">{s.label}</a>
                  : <span className="font-medium">{s.label}</span>)
                : <StukVindplaats brontype={blok.brontype} id={s.id} label={s.label} link={s.link} tekst={s} className="font-medium text-lint" />}
              {s.leesbaar === false && <StatusLabel toon="geel" klein uitleg="De tekst van dit stuk is bij de bron niet te lezen; open het via de link.">{s.zonder_tekst || "geen tekst bij de bron"}</StatusLabel>}
              {/* Een eerdere tekst van de bepaling, of een andere dan op de peildatum: de zin van `tekstBijMeldingen`. */}
              {tekstBijMeldingen(s, blok.brontype).filter((m) => TEKSTSTAND_LABEL[m.soort]).map((m) => (
                <StatusLabel key={m.soort} toon={m.soort === "tekststand-onbekend" ? "neutraal" : "geel"} klein uitleg={m.tekst}>
                  <span data-tekststand={m.soort}>{TEKSTSTAND_LABEL[m.soort]}</span>
                </StatusLabel>
              ))}
            </p>
            <p className="text-xs text-muted">
              {[s.soort, datumTekst(s.datum), s.orgaan].filter(Boolean).join(" · ")}
              {s.gepubliceerd && <> · gepubliceerd {datumTekst(s.gepubliceerd)}</>}
              {tekstPeriode(s) && <span data-tekst-periode> · bij {tekstPeriode(s)}</span>}
              {gezamenlijkTekst(s.gezamenlijk) && <span data-stuk-gezamenlijk> · {gezamenlijkTekst(s.gezamenlijk)}</span>}
            </p>
            {s.titel && <p>{s.titel}</p>}
            {!!s.indieners?.length && <p className="text-xs text-muted">Ingediend door {s.indieners.join(", ")}</p>}
          </li>
        ))}
      </ul>
      {(blok.zoekvraag || (blok.totaal ?? 0) > blok.items.length) && (
        <p className="text-xs text-muted" data-stukken-zoekvraag>
          {[blok.zoekvraag, (blok.totaal ?? 0) > blok.items.length ? `${blok.items.length} van de ${getal(blok.totaal ?? 0)} stukken.` : ""].filter(Boolean).join(" ")}
        </p>
      )}
      <p className="text-xs text-muted">Gevonden, niet gelezen: de lijst zegt niets over wat er in de stukken staat.</p>
    </Sectie>
  ),
  contenttoets: ({ blok }) => <ContenttoetsBlok blok={blok} />,
  leemte: ({ blok }) => <p className="text-muted" data-leemte>{blok.tekst}</p>,
};


function BlokWeergave({ blok, ...rest }: { blok: AntwoordBlok; bronnen?: readonly Bron[]; nietLetterlijk?: readonly string[];
  interpretatie?: readonly string[] }) {
  const Teken = BLOKKEN[blok.soort] as (p: Props<BlokSoort>) => React.ReactNode;
  return <>{Teken({ blok, ...rest })}</>;
}

export function Antwoord({ antwoord, bronnen, nietLetterlijk, interpretatie }: { antwoord: AntwoordData; bronnen?: readonly Bron[];
  nietLetterlijk?: readonly string[]; interpretatie?: readonly string[] }) {
  return (
    <div data-testid="antwoord-sjabloon" data-sjabloon={antwoord.sjabloon} className="space-y-4 text-sm leading-relaxed text-ink">
      {antwoord.blokken.map((b, i) => <BlokWeergave key={`${b.soort}-${i}`} blok={b} bronnen={bronnen} nietLetterlijk={nietLetterlijk} interpretatie={interpretatie} />)}
    </div>
  );
}
