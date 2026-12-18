"use client";

import { Leeg } from "@/components/ui/Leeg";
import Link from "next/link";
import { Fragment, useEffect, useState } from "react";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { BewerkKnop, BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { Prullenbak } from "@/components/ui/Icoon";
import { Button, IcoonKnop } from "@/components/ui/Button";
import { Input, Select } from "@/components/ui/Field";
import { Lijst, LijstRij, Sectie, StandLabel, Voorstel as VoorstelRij } from "@/components/ui/Lijst";
import { BUITEN_SCENARIO_STANDAARD, RedenKnop, useScenarioControle } from "@/components/werkgebieden/ScenarioKoppeling";
import type { Mutatie } from "@/components/werkgebieden/WerkgebiedProject";
import { haalDeelvraagOnderwerpen, slaDeelvragenOp, wijzigDeelvraag } from "@/lib/api";
import { bronnenZin, deelvraagStand, voortgangZin, type DeelvraagSelectie } from "@/lib/bronselectie";
import {
  DEELVRAAG_SOORT_LABEL, conceptFout, conceptVan, deelvraagStappen, deelvragenSamen, herkomstZin, overgenomenZin, splits,
  vervangtZin, type DeelvraagConcept,
} from "@/lib/deelvragen";
import { stapKeuzes, stapLabel, type StapKeuze } from "@/lib/scenario";
import type { Deelvraag, DeelvraagSoort, Werkgebied } from "@/lib/types";
import { useBronselectieStand } from "@/lib/useBronselectieStand";
import { useScenarios } from "@/lib/useScenario";
import { groepeerOpOnderwerp } from "@/lib/werkgebied";
import { deelvraagPad, scenarioPad } from "@/lib/werkgebiedPaden";

/** Deelvragen bij een werkgebied, bovenaan de tab Bronnen (optioneel; open keuze 4).
 *
 *  Een deelvraag splitst de analysevraag. Per deelvraag leg je vast welke bronnen haar beantwoorden (methode
 *  1g); de stand is de voortgang van haar bronselectie. Begrippen horen bij het werkgebied, niet bij een
 *  deelvraag (spoor K). Lex stelt deelvragen voor
 *  als je hem dat in het gesprek vraagt (geel): overnemen of afwijzen, met een reden. Zonder deelvragen verandert er niets aan
 *  het werkgebied. Elke wijziging draagt de revisie in beeld (`muteer`), want deelvragen horen bij de
 *  scope; Lex zoekt bij een volgende ronde ook per deelvraag naar bepalingen. */
export function Deelvragen({ wg, muteer, onOnbewaard }: {
  wg: Werkgebied;
  muteer: Mutatie;
  /** Meldt aan de bewaker van het werkgebied of er onbewaard iets openstaat. */
  onOnbewaard?: (onbewaard: boolean) => void;
}) {
  const { actief, voorgesteld } = splits(wg.deelvragen);
  const stand = useBronselectieStand(wg.id, wg.revisie, actief.length);
  // Eén *Bewerken* voor het hele blok, zoals de analyseopdracht erboven (besluit gebruiker 5 nov 2026): in rust staan
  // de deelvragen met hun stand, in de bewerkstand is elke deelvraag een veld, met *+ Nog een deelvraag* en een
  // prullenbak per regel. Pas *Opslaan* legt alles vast, in één handeling met de revisie in beeld.
  const bw = useBewerken<DeelvraagConcept[]>({
    // Zonder deelvragen begint de bewerkstand met één leeg veld: je komt om er een toe te voegen.
    begin: actief.length ? conceptVan(actief) : [{ vraag: "" }],
    onOnbewaard,
    opslaan: async (concept) => {
      const fout = conceptFout(concept);
      if (fout) throw new Error(fout);
      const stappen = deelvraagStappen(actief, concept);
      if (!stappen.length) return;
      return (await muteer((r) => slaDeelvragenOp(wg.id, deelvragenSamen(stappen), r),
        { gelukt: "Deelvragen opgeslagen." })) || false;
    },
  });

  const perId = new Map((stand?.deelvragen ?? []).map((d) => [d.id, d]));
  // Stap ↔ deelvraag (G10d): de stappen waaraan een deelvraag hangt, en wat de controle van 1e over haar zegt. Beide
  // falen stil: dan staat er geen stap en geen signaal, nooit een verkeerd signaal.
  const { scenarios } = useScenarios(wg.id);
  const { controle } = useScenarioControle(actief.length ? wg.id : undefined, wg.revisie);
  const stappen = new Map(stapKeuzes(scenarios).map((st) => [st.id, st]));
  const zonderStap = new Set((controle?.deelvragen_zonder_stap ?? []).map((d) => d.id));
  const rij = (d: Deelvraag, nr: number) => (
    <DeelvraagRij key={d.id} nummer={nr} wg={wg} deelvraag={d} selectie={perId.get(d.id)} muteer={muteer}
      stappen={(d.stappen ?? []).map((id) => stappen.get(id)).filter((x): x is StapKeuze => !!x)}
      zonderGebeurtenis={zonderStap.has(d.id)} />
  );

  return (
    <Sectie data-deelvragen titel="Deelvragen" telling={actief.length}
      acties={!bw.open && <BewerkKnop wat="Deelvragen" onClick={bw.start} />}
      toelichting={<>Optioneel. {(stand?.modus === "deelvragen" && voortgangZin(stand)) || "Splits de analysevraag; per deelvraag zie je haar bronnen en hoe ver de bronselectie is."}</>}>
      {voorgesteld.length > 0 && (
        <Lijst label="Voorstellen van Lex">
          {voorgesteld.map((d) => <DeelvraagVoorstel key={d.id} wgId={wg.id} deelvraag={d} alle={wg.deelvragen}
            muteer={muteer} />)}
        </Lijst>
      )}
      {bw.open ? (
        <DeelvragenBewerken bw={bw} oud={actief} werkgebiedId={wg.id} />
      ) : actief.length > 0 ? (
        // G17: met onderwerpen per onderwerp gegroepeerd; elke deelvraag houdt haar nummer in de hele lijst.
        groepeerOpOnderwerp(actief).map((g) => (
          <Fragment key={g.onderwerp ?? ""}>
            {g.onderwerp && <h4 className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted first:mt-0" data-onderwerp-kop>{g.onderwerp}</h4>}
            <Lijst genummerd label={g.onderwerp ? `Deelvragen over ${g.onderwerp}` : "Deelvragen"}>
              {g.deelvragen.map(({ d, nr }) => rij(d, nr))}
            </Lijst>
          </Fragment>
        ))
      ) : (
        <Leeg data-geen-deelvragen>
          Nog geen deelvragen. Voeg ze toe met <em>Bewerken</em>, of vraag Lex in het gesprek om ze voor te stellen.
        </Leeg>
      )}
    </Sectie>
  );
}

/** De bewerkstand van het blok: per deelvraag een veld en een prullenbak; een verwijderde staat doorgestreept met
 *  *Terugzetten* tot *Opslaan*. Enter in een gevulde regel opent een nieuwe eronder (zoals `MeerRegels`), Ctrl/⌘+Enter
 *  slaat op, Escape annuleert. */
function DeelvragenBewerken({ bw, oud, werkgebiedId }: {
  bw: ReturnType<typeof useBewerken<DeelvraagConcept[]>>;
  /** De deelvragen zoals ze nu bewaard zijn. */
  oud: readonly Deelvraag[];
  werkgebiedId: string;
}) {
  const [focus, setFocus] = useState<number | null>(null);
  // G17: de onderwerpen die er al zijn, als keuze bij het veld (een `datalist`: kiezen of zelf typen). Faalt stil.
  const [onderwerpen, setOnderwerpen] = useState<string[]>([]);
  useEffect(() => {
    let levend = true;
    haalDeelvraagOnderwerpen(werkgebiedId).then((o) => levend && setOnderwerpen(o.onderwerpen.map((x) => x.onderwerp)))
      .catch(() => undefined);
    return () => { levend = false; };
  }, [werkgebiedId]);
  const lijstId = `onderwerpen-${werkgebiedId}`;
  const regels = bw.concept;
  const zet = (i: number, w: Partial<DeelvraagConcept>) => bw.zet(regels.map((c, j) => (j === i ? { ...c, ...w } : c)));
  const erbij = (na: number) => {
    bw.zet([...regels.slice(0, na + 1), { vraag: "" }, ...regels.slice(na + 1)]);
    setFocus(na + 1);
  };
  const fout = conceptFout(regels);
  const toetsen = (i: number) => (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); bw.annuleer(); return; }
    if (e.key !== "Enter" || e.shiftKey) return;
    e.preventDefault();
    if (e.ctrlKey || e.metaKey) void bw.slaOp();
    else if (regels[i].vraag.trim()) erbij(i);
  };
  return (
    <form data-deelvragen-bewerken onSubmit={(e) => { e.preventDefault(); void bw.slaOp(); }}>
      <ol className="space-y-2">
        {regels.map((c, i) => (
          <li key={c.id ?? `nieuw-${i}`} className="flex items-start gap-3" data-concept={c.id ?? "nieuw"} data-weg={c.weg ? "" : undefined}>
            <span className="shrink-0 pt-2 text-sm tabular-nums text-muted">{i + 1}.</span>
            {c.weg ? (
              <p className="min-w-0 flex-1 pt-2 text-sm">
                <span className="text-muted line-through">{c.vraag}</span>
                <span className="ml-2 text-xs text-fout">wordt verwijderd</span>
                <button type="button" onClick={() => zet(i, { weg: false })}
                  className="focus-ring ml-2 rounded text-xs font-medium text-lint hover:underline">Terugzetten</button>
              </p>
            ) : (
              <>
                <div className="min-w-0 flex-1">
                  <AutoTextarea aria-label={`Deelvraag ${i + 1}`} rows={1} value={c.vraag} maxLength={1000}
                    autoFocus={focus === i || (focus === null && i === 0)}
                    placeholder={c.id ? "" : "Bijvoorbeeld: Wanneer vervalt de betalingstermijn?"}
                    onChange={(e) => zet(i, { vraag: e.target.value })} onKeyDown={toetsen(i)} />
                  <div className="mt-1.5 flex flex-col gap-2 sm:flex-row" data-deelvraag-kenmerken>
                    <Select aria-label={`Soort van deelvraag ${i + 1}`} className="sm:w-72" value={c.soort ?? "direct"}
                      data-deelvraag-soort onChange={(e) => zet(i, { soort: e.target.value as DeelvraagSoort })}>
                      {(Object.keys(DEELVRAAG_SOORT_LABEL) as DeelvraagSoort[]).map((k) => (
                        <option key={k} value={k}>{DEELVRAAG_SOORT_LABEL[k]}</option>
                      ))}
                    </Select>
                    <Input aria-label={`Onderwerp van deelvraag ${i + 1}`} placeholder="Onderwerp (optioneel)" maxLength={100}
                      list={lijstId} value={c.onderwerp ?? ""} className="sm:w-56" data-deelvraag-onderwerp-veld
                      onChange={(e) => zet(i, { onderwerp: e.target.value })} />
                  </div>
                </div>
                <IcoonKnop aria-label={`Deelvraag ${i + 1} verwijderen`} className="mt-1.5"
                  onClick={() => c.id ? zet(i, { weg: true }) : bw.zet(regels.filter((_, j) => j !== i))}>
                  <Prullenbak />
                </IcoonKnop>
              </>
            )}
          </li>
        ))}
      </ol>
      <datalist id={lijstId}>{onderwerpen.map((o) => <option key={o} value={o} />)}</datalist>
      <button type="button" onClick={() => erbij(regels.length - 1)}
        className="focus-ring mt-2 rounded text-sm font-medium text-lint hover:underline">
        + Nog een deelvraag
      </button>
      <BewerkVoet submit conflict={bw.conflict} onAnnuleer={bw.annuleer} bezig={bw.bezig}
        gewijzigd={bw.gewijzigd && !fout && deelvraagStappen(oud, regels).length > 0} fout={bw.fout ?? (bw.gewijzigd ? fout : null)} />
    </form>
  );
}

/** Een voorstel van Lex: overnemen of afwijzen met een reden. Een verbetering van een bestaande deelvraag
 *  (`vervangt`, F3d) zegt welke ze vervangt; overnemen zet haar op die plek, met haar bronnen en begrippen.
 *  Ook in het deelvraagpaneel naast het gesprek. */
export function DeelvraagVoorstel({ wgId, deelvraag: d, alle, muteer }: {
  wgId: string;
  deelvraag: Deelvraag;
  /** De deelvragen van het werkgebied, om te noemen welke dit voorstel vervangt. */
  alle?: readonly Deelvraag[];
  muteer: Mutatie;
}) {
  const [afwijzen, setAfwijzen] = useState(false);
  const [reden, setReden] = useState("");
  const vervangt = vervangtZin(d, alle);
  return (
    <VoorstelRij data-voorstel-deelvraag={d.id} titel={d.vraag} acties={!afwijzen && (
      <>
        <Button variant="akkoord" size="sm" className="w-full sm:w-auto" aria-label={`Overnemen: ${d.vraag}`}
          onClick={() => void muteer((r) => wijzigDeelvraag(wgId, d.id, { status: "actief" }, r), { gelukt: overgenomenZin(d, alle) })}>
          Overnemen
        </Button>
        <Button size="sm" variant="secondary" className="w-full sm:w-auto" aria-label={`Afwijzen: ${d.vraag}`}
          onClick={() => setAfwijzen(true)}>
          Afwijzen…
        </Button>
      </>
    )}>
      {vervangt && <p className="mt-1 text-xs text-muted" data-vervangt={d.vervangt}>{vervangt}</p>}
      {afwijzen && (
        <form className="mt-2 flex flex-col gap-2 sm:flex-row" onSubmit={(e) => {
          e.preventDefault();
          void muteer((r) => wijzigDeelvraag(wgId, d.id, { status: "afgewezen", reden: reden.trim() }, r),
            { gelukt: "Voorstel afgewezen; Lex stelt het niet opnieuw voor." });
        }}>
          <label className="sr-only" htmlFor={`reden-${d.id}`}>Reden van afwijzen</label>
          <Input id={`reden-${d.id}`} value={reden} onChange={(e) => setReden(e.target.value)} autoFocus
            placeholder="Waarom hoort dit er niet bij? (optioneel)" maxLength={2000} />
          <Button type="submit" size="sm" variant="afwijzen" className="w-full sm:w-auto">
            Afwijzen
          </Button>
          <Button type="button" size="sm" variant="secondary" className="w-full sm:w-auto" onClick={() => setAfwijzen(false)}>
            Annuleren
          </Button>
        </form>
      )}
    </VoorstelRij>
  );
}

/** Eén deelvraag als rij (spoor H3): de vraag als link naar haar pagina, waar de bronnen als boom staan;
 *  hier alleen wie haar stelde en hoeveel er bij hoort. Bewerken en verwijderen gaan via *Bewerken* van het blok
 *  (5 nov 2026). Bronnen komen bij een deelvraag via de bronselectie, niet hier.
 *
 *  G10d: de stappen waaraan ze hangt, elk als link naar de stap; hangt ze aan geen gebeurtenis, dan zegt het label dat,
 *  met *Buiten het scenario…* (een gemotiveerde uitzondering). Koppelen aan een stap gaat op de scenariopagina. */
function DeelvraagRij({ nummer, wg, deelvraag: d, selectie, muteer, stappen, zonderGebeurtenis }: {
  nummer: number;
  wg: Werkgebied;
  deelvraag: Deelvraag;
  selectie?: DeelvraagSelectie;
  muteer: Mutatie;
  stappen: StapKeuze[];
  zonderGebeurtenis: boolean;
}) {
  const bronnen = wg.bronnen.filter((b) => d.bronnen.includes(b.id));
  const regelingen = new Set(bronnen.map((b) => b.bwb_id || b.bron_iri.split(":")[2])).size;
  const omvang = `${bronnenZin(bronnen.length)}${regelingen > 1 ? ` in ${regelingen} regelingen` : ""}`;
  const st = deelvraagStand(selectie);
  return (
    <LijstRij data-deelvraag={d.id} voor={`${nummer}.`}
      titel={<Link href={deelvraagPad(wg.id, d.id)} className="focus-ring rounded font-medium text-ink hover:text-lint hover:underline">{d.vraag}</Link>}
      meta={<>
        {herkomstZin(d, true)} · {omvang}{d.soort === "begrippenkader" ? ` · ${DEELVRAAG_SOORT_LABEL.begrippenkader.toLowerCase()}` : ""}
        {stappen.length > 0 && (
          <span className="mt-0.5 block" data-deelvraag-stappen>
            Bij {stappen.map((x, i) => (
              <Fragment key={x.id}>{i > 0 && ", "}
                <Link href={`${scenarioPad(wg.id, x.scenario_id)}#stap-${x.id}`} data-deelvraag-stap={x.id}
                  className="focus-ring rounded text-lint underline-offset-2 hover:underline">{stapLabel(x)}</Link>
              </Fragment>
            ))}
          </span>
        )}
        {zonderGebeurtenis && <span className="mt-0.5 block text-aandacht-geel-tekst" data-zonder-gebeurtenis>Nog zonder gebeurtenis.</span>}
        {d.buiten_scenario && <span className="mt-0.5 block" data-buiten-scenario>{d.buiten_scenario === BUITEN_SCENARIO_STANDAARD ? "Valt buiten het scenario." : `Buiten het scenario: ${d.buiten_scenario}`}</span>}
      </>}
      status={st && <span data-stand={selectie?.status}><StandLabel stand={st} /></span>}
      acties={zonderGebeurtenis && (
        <RedenKnop tekst="Buiten het scenario…" wat={`deelvraag ${nummer}`} bezig={false} data-deelvraag-buiten={d.id}
          onReden={(reden) => muteer((r) => wijzigDeelvraag(wg.id, d.id, { buiten_scenario: reden || BUITEN_SCENARIO_STANDAARD }, r),
            { gelukt: "De deelvraag staat nu buiten het scenario." })} />
      )} />
  );
}

