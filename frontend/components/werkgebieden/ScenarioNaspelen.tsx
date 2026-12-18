"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { Button } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { FilterChip, KeuzeRij } from "@/components/ui/FilterChip";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg, LeegWaarde } from "@/components/ui/Leeg";
import { Lijst, LijstRij, Regel as Veld, Regels, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { Kaart } from "@/components/ui/Pagina";
import { Uitklap } from "@/components/ui/Uitklap";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { RedenKnop } from "@/components/werkgebieden/ScenarioKoppeling";
import {
  beginNaspeling, besluitScenarioSignaal, foutTekst, haalNaspeelContext, haalNaspeling, neemSignaalbesluitTerug,
  oordeelOverStap,
} from "@/lib/api";
import { datumTijd } from "@/lib/datum";
import {
  OORDEEL_LABEL, OORDEEL_TOON, OORDELEN, naspelingZin, signalenVan,
  type NaspeelContext, type NaspeelElement, type Naspeling, type Oordeel, type Scenario, type ScenarioSignaal, type Stap,
} from "@/lib/scenario";
import { regelPad } from "@/lib/werkgebiedPaden";
import { useHandeling } from "@/lib/useHandeling";

// Aanvullen (3c) en naspelen (4a), G10e (plan methode-gaten fase 2e). De api bepaalt de signalen en houdt de naspeling
// bij; de werkplek toont ze en draagt de besluiten. Geen modelstap: Lex vraag je in het gesprek.

const SIGNAAL_LABEL: Record<ScenarioSignaal["soort"], string> = {
  begrip_zonder_stap: "begrip zonder stap",
  vervangen_begrip: "vervangen begrip",
  rechtsfeit_zonder_bron: "rechtsfeit zonder bron",
  opnieuw_naspelen: "opnieuw naspelen",
};

/** Het signaalblok van 3c: wat het scenario nog mist. Alleen als er iets te melden is (open of besloten). Een signaal
 *  dat niet hoort, besluit je met *Hoort er niet in* en een reden; terugnemen kan altijd. *Opnieuw naspelen* los je op
 *  door na te spelen. */
export function AanvulSignalen({ scenario, kan, naWijziging }: { scenario: Scenario; kan: boolean; naWijziging: () => void }) {
  const { bezig, fout, doe } = useHandeling(naWijziging);
  const { open, besloten } = signalenVan(scenario);
  if (!open.length && !besloten.length) return null;
  const wg = scenario.werkgebied_id;
  return (
    <Kaart titel="Aanvullen" telling={open.length} className="mb-4" data-scenario-aanvullen
      aria-label="Signalen om het scenario aan te vullen"
      toelichting="Wat de analyse kent maar het scenario nog niet noemt, of wat erin naar iets ouds wijst.">
      {open.length ? (
        <Lijst label="Open signalen">
          {open.map((s) => (
            <LijstRij key={s.sleutel} data-aanvul-signaal={s.soort} data-signaal-sleutel={s.sleutel}
              titel={s.melding}
              meta={<SignaalVerwijzingen werkgebiedId={wg} s={s} />}
              status={<StatusLabel toon="geel" klein>{SIGNAAL_LABEL[s.soort]}</StatusLabel>}
              acties={kan && s.beslisbaar && (
                <RedenKnop tekst="Hoort er niet in…" wat={SIGNAAL_LABEL[s.soort]} bezig={bezig} data-signaal-niet={s.sleutel}
                  onReden={(reden) => doe(() => besluitScenarioSignaal(wg, scenario.id, s.sleutel, reden))} />
              )} />
          ))}
        </Lijst>
      ) : <Leeg>Niets meer open.</Leeg>}
      {besloten.length > 0 && (
        <Uitklap vorm="sectie" samenvatting={`Hoort er niet in (${besloten.length})`} className="mt-3" data-signalen-besloten>
          <Lijst label="Besloten signalen">
            {besloten.map((s) => (
              <LijstRij key={s.sleutel} data-besloten-signaal={s.sleutel} titel={s.melding}
                meta={s.besluit && `${s.besluit.reden} · ${s.besluit.door}, ${datumTijd(s.besluit.op)}`}
                status={<StatusLabel klein>{SIGNAAL_LABEL[s.soort]}</StatusLabel>}
                acties={kan && (
                  <Button size="sm" variant="secondary" disabled={bezig} data-signaal-terug={s.sleutel}
                    onClick={() => void doe(() => neemSignaalbesluitTerug(wg, scenario.id, s.sleutel))}>
                    Terugnemen
                  </Button>
                )} />
            ))}
          </Lijst>
        </Uitklap>
      )}
      {fout && <Melding type="fout" compact className="mt-2" data-aanvul-fout>{fout}</Melding>}
    </Kaart>
  );
}

function SignaalVerwijzingen({ werkgebiedId, s }: { werkgebiedId: string; s: ScenarioSignaal }) {
  const delen: React.ReactNode[] = [];
  if (s.begrip) delen.push(<BegripVerwijzing key="b" werkgebiedId={werkgebiedId} begrip={s.begrip} />);
  if (s.opvolger) delen.push(<span key="o">opvolger: <BegripVerwijzing werkgebiedId={werkgebiedId} begrip={s.opvolger} /></span>);
  for (const st of s.stappen) delen.push(<a key={st.id} href={`#stap-${st.id}`} className="focus-ring rounded text-lint hover:underline">{st.nr}</a>);
  if (!delen.length) return null;
  return <span className="flex flex-wrap gap-x-3">{delen}</span>;
}

/** De modus *naspelen*: het scenario stap voor stap doorlopen. Per stap de toestand ervoor, het rechtsfeit, de
 *  rechtsgevolgen en de toestand erna (`toonStap`, dezelfde weergave als de tijdlijn), daarnaast de begrippen en regels
 *  die erbij horen met hun status, en een oordeel. `klopt_niet` maakt een open punt aan de stap (api). */
export function NaspeelModus({ scenario, kan, toonStap, naWijziging }: {
  scenario: Scenario; kan: boolean; toonStap: (stap: Stap) => React.ReactNode; naWijziging: () => void;
}) {
  const wg = scenario.werkgebied_id;
  const kort = scenario.naspeling ?? null;
  const kortId = kort?.id;
  const [naspeling, setNaspeling] = useState<Naspeling | null>(null);
  const [context, setContext] = useState<NaspeelContext | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [lading, setLading] = useState(0);
  const [bezig, setBezig] = useState(false);
  const [actieFout, setActieFout] = useState<string | null>(null);

  useEffect(() => {
    let levend = true;
    Promise.all([haalNaspeelContext(wg, scenario.id), kortId ? haalNaspeling(wg, scenario.id, kortId) : Promise.resolve(null)])
      .then(([c, n]) => { if (levend) { setFout(null); setContext(c); setNaspeling(n); } })
      .catch((e) => { if (levend) setFout(foutTekst(e, "Het naspelen kon niet worden geladen.")); });
    return () => { levend = false; };
  }, [wg, scenario.id, scenario.revisie, kortId, lading]);

  const doe = async (actie: () => Promise<Naspeling>): Promise<boolean> => {
    setBezig(true);
    setActieFout(null);
    try {
      setNaspeling(await actie());
      return true;
    } catch (e) {
      setActieFout(foutTekst(e, "Dat lukte niet. Probeer het opnieuw."));
      setLading((n) => n + 1);
      return false;
    } finally {
      setBezig(false);
      naWijziging();
    }
  };

  if (fout) return <LaadStand wat="Het naspelen" fout={fout} onOpnieuw={() => setLading((n) => n + 1)} />;
  if (!context) return <LaadStand wat="Het naspelen" />;

  const stappen = scenario.inhoud.stappen;
  const lopend = naspeling && naspeling.actueel && !naspeling.afgerond ? naspeling : null;
  const oordelen = new Map((naspeling?.actueel ? naspeling.stappen : []).map((s) => [s.id, s]));
  const opnieuw = !!kort?.opnieuw_naspelen;
  const kanBeginnen = kan && stappen.length > 0 && !lopend;
  return (
    <div className="space-y-4" data-naspelen={scenario.id}>
      <Kaart titel="Naspelen" data-naspeel-kop
        toelichting="Loop het scenario na zoals het in de uitvoering zou gaan: klopt elke stap met de begrippen en regels die je vastlegde?">
        <p className="text-sm text-ink" data-naspeling-stand>{naspelingZin(naspeling ?? kort, opnieuw)}</p>
        {naspeling?.afgerond && naspeling.actueel && naspeling.begrippen && (
          <p className="mt-2 text-xs text-muted" data-naspeling-begrippen>
            Alles klopte: {naspeling.begrippen.length ? naspeling.begrippen.map((b) => `${b.naam} (revisie ${b.revisie})`).join(", ")
              : "geen geaccordeerde begrippen"} vastgelegd bij deze naspeling.
          </p>
        )}
        {kanBeginnen && (
          <ButtonRow className="mt-3">
            <Button size="sm" disabled={bezig} data-naspelen-begin
              onClick={() => void doe(() => beginNaspeling(wg, scenario.id))}>
              {naspeling || kort ? "Opnieuw naspelen" : "Naspelen beginnen"}
            </Button>
          </ButtonRow>
        )}
        {actieFout && <Melding type="fout" compact className="mt-2" data-naspeel-fout>{actieFout}</Melding>}
      </Kaart>
      {stappen.length === 0 ? <Leeg kader>Nog geen stappen om na te spelen.</Leeg> : (
        <ol className="space-y-4" data-naspeel-stappen>
          {stappen.map((st, i) => {
            // Alleen op id: een terugval op de positie zette na een wijziging de context van een andere stap hier (FC12).
            const ctx = st.id ? context.stappen.find((c) => c.stap_id === st.id) : undefined;
            const o = st.id ? oordelen.get(st.id) : undefined;
            return (
              <li key={st.id ?? i} data-naspeel-stap={st.nr ?? ""} className="rounded-kaart border border-line p-3">
                <div className="flex items-start justify-between gap-2">
                  <h4 className="text-sm font-semibold text-ink">{[st.nr, st.gebeurtenis].filter(Boolean).join(" ")}</h4>
                  {o?.oordeel && <StatusLabel klein toon={OORDEEL_TOON[o.oordeel]} data-stap-oordeel={o.oordeel}>{OORDEEL_LABEL[o.oordeel]}</StatusLabel>}
                </div>
                <div className="grid gap-4 md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
                  <div>{toonStap(st)}</div>
                  {ctx ? (
                    <Regels className="mt-2 text-sm" data-naspeel-context>
                      <Veld naam="Begrippen"><Elementen lijst={ctx.begrippen} naam={(e) => <BegripVerwijzing werkgebiedId={wg} begrip={{ id: e.id, naam: e.naam || e.id, status: e.status }} />} leeg="Geen begrip bij deze stap." /></Veld>
                      <Veld naam="Regels"><Elementen lijst={ctx.regels} naam={(e) => <Link href={regelPad(wg, e.id)} className="focus-ring rounded text-lint hover:underline">{e.naam || e.id}</Link>} leeg="Geen afleidingsregel bij deze stap." /></Veld>
                    </Regels>
                  ) : <p className="mt-2 text-sm" data-naspeel-context="geen"><LeegWaarde>Geen context bij deze stap.</LeegWaarde></p>}
                </div>
                {o?.oordeel && o.reden && <p className="mt-2 text-xs text-muted" data-stap-reden>{o.reden}</p>}
                {o?.oordeel === "klopt_niet" && (
                  <p className="mt-1 text-xs text-muted">Er staat een open punt aan deze stap.</p>
                )}
                {kan && lopend && st.id && (
                  <OordeelInvoer stapNr={st.nr ?? String(i + 1)} huidig={o?.oordeel} bezig={bezig}
                    onOordeel={(oordeel, reden) => doe(() => oordeelOverStap(wg, scenario.id, lopend.id, st.id!, oordeel, reden))} />
                )}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}

const ELEMENT_TOON: Record<string, "groen" | "geel" | "neutraal"> = { geaccordeerd: "groen", concept: "geel" };

function Elementen({ lijst, naam, leeg }: { lijst: NaspeelElement[]; naam: (e: NaspeelElement) => React.ReactNode; leeg: string }) {
  if (!lijst.length) return <LeegWaarde>{leeg}</LeegWaarde>;
  return (
    <ul className="space-y-1">
      {lijst.map((e) => (
        <li key={e.id} className="flex flex-wrap items-center gap-2" data-naspeel-element={e.id}>
          {naam(e)}
          <StatusLabel klein toon={ELEMENT_TOON[e.status] ?? "neutraal"}>{e.status}</StatusLabel>
        </li>
      ))}
    </ul>
  );
}

/** Het oordeel over één stap: klopt, klopt niet of onduidelijk, met een optionele reden. */
function OordeelInvoer({ stapNr, huidig, bezig, onOordeel }: {
  stapNr: string; huidig?: Oordeel; bezig: boolean; onOordeel: (o: Oordeel, reden: string) => Promise<boolean>;
}) {
  const [keuze, setKeuze] = useState<Oordeel | null>(null);
  const [reden, setReden] = useState("");
  const gekozen = keuze ?? huidig ?? null;
  const redenNodig = gekozen === "onduidelijk";
  return (
    <div className="mt-3 space-y-2 border-t border-line pt-3" data-oordeel-invoer={stapNr}>
      <KeuzeRij label={`Oordeel over stap ${stapNr}`}>
        {OORDELEN.map((o) => (
          <FilterChip key={o} gekozen={gekozen === o} onKies={() => setKeuze(o)} data-oordeel-kies={o}>{OORDEEL_LABEL[o]}</FilterChip>
        ))}
      </KeuzeRij>
      {keuze && <>
        <label className="block text-xs text-muted" htmlFor={`reden-${stapNr}`}>
          {redenNodig ? "Wat is er onduidelijk? (optioneel)" : keuze === "klopt_niet" ? "Wat klopt er niet? (wordt de vraag van het open punt)" : "Toelichting (optioneel)"}
        </label>
        <AutoTextarea id={`reden-${stapNr}`} value={reden} rows={2} maxLength={4000} className="w-full"
          onChange={(e) => setReden(e.target.value)} data-oordeel-reden />
        <ButtonRow>
          <Button size="sm" disabled={bezig} data-oordeel-bewaar
            onClick={() => void onOordeel(keuze, reden.trim()).then((ok) => { if (ok) { setKeuze(null); setReden(""); } })}>
            Oordeel vastleggen
          </Button>
          <Button size="sm" variant="secondary" onClick={() => { setKeuze(null); setReden(""); }}>Annuleren</Button>
        </ButtonRow>
      </>}
    </div>
  );
}
