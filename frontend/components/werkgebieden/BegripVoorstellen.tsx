"use client";

import { teDoenStand } from "@/lib/status";
import { aantal } from "@/lib/aantal";
import { momentKort } from "@/lib/datum";
import { Uitklap } from "@/components/ui/Uitklap";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Melding } from "@/components/ui/Melding";
import { Groep, GroepRij, OverzichtKaart } from "@/components/ui/Pagina";
import { VoorstelKaart } from "@/components/ui/VoorstelKaart";
import { VraagRegel } from "@/components/werkgebieden/BegripTerm";
import { StatusLabel } from "@/components/ui/Lijst";
import { akkoordGroep, beantwoordVraag, foutTekst, haalGroepen, haalLaatsteBegrippenRun } from "@/lib/api";
import { hypotheseZin } from "@/lib/begripRelaties";
import { losseVragen, termenVan, termOmvang, termTitel } from "@/lib/begripTermen";
import { AANDACHT_LABEL, openVragen, passageTekst, samenAkkoord } from "@/lib/begripVoorstellen";
import type { BegrippenRun, GroepenAntwoord, TwijfelVraag } from "@/lib/types";
import { begripPad, termPad } from "@/lib/werkgebiedPaden";


const datum = momentKort;

/** De voorstellen van Lex (spoor D, levering 3a), op de pagina van het kader en in het artefactpaneel.
 *
 *  Lex draait de deterministische begrippenketen (ADR-004) op de passages van het werkgebied en stelt
 *  groepen voor: formuleringen die mogelijk één begrip aanduiden. Starten en meedenken vraag je Lex in
 *  het gesprek (*Stel begrippen voor*, *Denk mee over de begrippen*; F3e): dit toont de laatste
 *  ronde, de voorstellen **per term** (spoor H4: de keten maakt één groep per term per bepaling, dus
 *  "tijdvak" stond er zeven keer) en de relaties. Beoordelen gebeurt op de pagina van een term
 *  (`BegripTermPagina`). Een voorstel is geen begrip, en geen besluit wijzigt een annotatie. */
/** De voorstellen van de laatste ronde, met de ronde zelf. Het kader zet de open termen en de losse twijfelvragen als
 *  kaartjes in zijn raster (`TermVoorstelKaart`, `TwijfelKaart`) en meldt boven het raster als de ronde verouderd of mislukt
 *  is (`rondeMelding`); het verslag van de ronde staat alleen naast het gesprek (`BegripVoorstellen`). */
export function useBegripVoorstellen(id: string, opname?: GroepenAntwoord, onGeladen?: () => void) {
  const [data, setData] = useState<GroepenAntwoord | null>(opname ?? null);
  const [laatste, setLaatste] = useState<BegrippenRun | null>(null);
  const [fout, setFout] = useState<string | null>(null);

  const laad = useCallback(async () => {
    // De laatste ronde rekent of ze verouderd is en duurt daardoor seconden; de voorstellen wachten daar niet
    // op. Faalt stil: `groepen` draagt de run ook, en of ze verouderd is, is dan onbekend.
    void haalLaatsteBegrippenRun(id).then(setLaatste, () => setLaatste(null));
    try {
      setData(await haalGroepen(id));
    } catch (e) {
      setFout(foutTekst(e, "De voorstellen konden niet worden geladen."));
    } finally {
      onGeladen?.();
    }
  }, [id, onGeladen]);

  useEffect(() => {
    if (opname) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
  }, [laad, opname]);

  return { data, laatste, fout, setFout, laad };
}

export type VoorstellenStand = ReturnType<typeof useBegripVoorstellen>;

export function BegripVoorstellen({ id, runId, kop = "Voorstellen van Lex", sub, boven, opname, onGeladen }: {
  id: string;
  /** De ronde waar een artefact in het gesprek naar wijst. De voorstellen zijn altijd die van de
   *  laatste ronde – daar wordt verder beoordeeld –, maar is dat een andere, dan zegt de strook dat. */
  runId?: string;
  /** De kop van de rijen; op de pagina van het kader staan ze onder *Te doen*. */
  kop?: string;
  sub?: React.ReactNode;
  /** Rijen boven de termen: wat er verder te doen is (de begrippen om te herbeoordelen). */
  boven?: React.ReactNode[];
  /** Een oude versie (de versiekiezer): de voorstellen zoals ze toen waren. Alleen lezen: niets ophalen en geen besluiten;
   *  de rijen naar de termpagina tonen de stand van nu, en dat staat erbij. De aanroeper remount per versie (`key`). */
  opname?: GroepenAntwoord;
  /** De voorstellen zijn er, of kwamen er niet: het kader wacht hierop met verschijnen. */
  onGeladen?: () => void;
}) {
  const { data, laatste, fout, setFout, laad } = useBegripVoorstellen(id, opname, onGeladen);
  const [bezig, setBezig] = useState(false);
  const router = useRouter();

  const termen = termenVan(data);
  const open = termen.filter((t) => t.open.length > 0);
  const los = losseVragen(data, termen);

  async function voer(actie: () => Promise<unknown>) {
    setBezig(true);
    setFout(null);
    try { await actie(); await laad(); } catch (e) { setFout(foutTekst(e)); } finally { setBezig(false); }
  }
  const run = laatste ?? data?.run ?? null;
  const vragen = openVragen(data);
  const relaties = data?.run?.uitkomst?.relaties ?? [];

  return (
    <section data-begripvoorstellen aria-label={kop} className="space-y-3">
          {fout && <Melding type="fout" compact>{fout}</Melding>}
          {opname && (
            <p className="text-xs text-muted" data-alleen-lezen>Een term openen toont de stand van nu; daar beoordeel je verder.</p>
          )}
          {runId && laatste && laatste.id !== runId && (
            <Melding type="uitleg" compact>
              Dit gesprek wijst naar een eerdere ronde van Lex. Hieronder staan de voorstellen van de laatste
              ronde ({datum(laatste.gewijzigd)}): daar beoordeel je verder.
            </Melding>
          )}

          {run && <RondeRegel run={run} data={data} laatste={laatste} vragen={vragen.length} />}

          {!run && data && (
            <p className="text-sm text-muted">
              Vraag Lex in het gesprek om begrippen voor te stellen. Hij zoekt in de passages van dit werkgebied naar formuleringen die
              één begrip aanduiden – op grond van wat de wet zelf vastlegt (definities, “bedoeld in”). Een voorstel is een vraag aan
              jou, geen begrip.
            </p>
          )}

          {(boven?.length || open.length > 0) ? (
            <Groep kop={kop} telling={(boven?.length ?? 0) + open.length} sub={sub} label="Voorstellen van Lex per term">
              {boven}
              {open.map((t) => <TermRij key={t.sleutel} id={id} t={t} />)}
            </Groep>
          ) : null}
          {data?.run && open.length === 0 && termen.length > 0 && (
            <p className="text-sm text-muted">Alle voorstellen van deze ronde zijn beoordeeld.</p>
          )}
          {data?.run && los.length > 0 && !opname && (
            <Uitklap vorm="sectie" samenvatting={<>Losse twijfelvragen ({los.length})</>}>
              <ul className="divide-y divide-line" aria-label="Losse twijfelvragen">
                {los.map((v) => (
                  <VraagRegel key={v.kandidaat_id} vraag={v} data={data} bezig={bezig}
                    onApart={() => void voer(() => beantwoordVraag(id, data.run!.id, v.kandidaat_id, "apart"))}
                    onSamen={(naam) => void voer(async () => {
                      const uit = await akkoordGroep(id, samenAkkoord(v, data.groepen, data.passages, naam));
                      router.push(begripPad(id, uit.begrip.id));
                    })} />
                ))}
              </ul>
            </Uitklap>
          )}

          {relaties.length > 0 && data && (
            <Uitklap vorm="sectie" samenvatting={<>Relaties ({relaties.length}) – ter informatie</>}>
              <ul className="mt-2 space-y-1 text-xs text-ink">
                {relaties.map((r) => (
                  <li key={r.kandidaat_id}>
                    {hypotheseZin(r.hypothese, passageTekst(r.van, data.passages, data.groepen),
                      passageTekst(r.naar, data.passages, data.groepen)).join(" ")}
                    {r.aandacht === "geel" && <span className="text-aandacht-geel-tekst"> · {AANDACHT_LABEL.geel}</span>}
                  </li>
                ))}
              </ul>
            </Uitklap>
          )}
    </section>
  );
}

type Term = ReturnType<typeof termenVan>[number];

/** De open termen van de laatste ronde, voor het raster van het kader. */
export function openTermen(data: GroepenAntwoord | null): Term[] {
  return termenVan(data).filter((t) => t.open.length > 0);
}

/** De losse twijfelvragen van de laatste ronde (`losseVragen`), voor het raster van het kader. */
export function losseTwijfels(data: GroepenAntwoord | null): TwijfelVraag[] {
  return losseVragen(data, termenVan(data));
}

/** Wat het kader boven zijn raster meldt over de laatste ronde: alleen wat de voorstellen onvolledig maakt. */
export function rondeMelding(stand: Pick<VoorstellenStand, "data" | "laatste">): string | null {
  const run = stand.laatste ?? stand.data?.run ?? null;
  if (!run) return null;
  if (run.status === "mislukt") {
    return `De laatste ronde van Lex mislukte${run.reden ? ` (${run.reden})` : ""}. Vraag Lex in het gesprek opnieuw om begrippen voor te stellen.`;
  }
  if (stand.laatste?.verouderd) {
    return "De voorstellen van Lex zijn van een oudere stand van het werkgebied: er kwamen passages of bronnen bij. "
      + "Vraag Lex in het gesprek opnieuw om begrippen voor te stellen om ze mee te nemen.";
  }
  return null;
}

/** Een losse twijfelvraag als kaartje in het raster van het kader: ze vraagt een beslissing van jou, dus de status is
 *  *Te doen*. Ze hoort bij geen term en heeft dus geen pagina: je beslist op het kaartje (*Samen* of *Apart*). */
export function TwijfelKaart({ id, vraag, stand }: { id: string; vraag: TwijfelVraag; stand: VoorstellenStand }) {
  const [bezig, setBezig] = useState(false);
  const router = useRouter();
  const { data, laad, setFout } = stand;
  if (!data?.run) return null;
  const run = data.run;
  async function voer(actie: () => Promise<unknown>) {
    setBezig(true);
    setFout(null);
    try { await actie(); await laad(); } catch (e) { setFout(foutTekst(e)); } finally { setBezig(false); }
  }
  return (
    <OverzichtKaart data-twijfel={vraag.kandidaat_id} titel="Eén begrip of twee?"
      stand={teDoenStand("Twijfelvraag van Lex: beslis of deze passages bij hetzelfde begrip horen.")}
      sub="Hoort bij geen voorstel">
      <ul aria-label="Twijfelvraag">
        <VraagRegel vraag={vraag} data={data} bezig={bezig}
          onApart={() => void voer(() => beantwoordVraag(id, run.id, vraag.kandidaat_id, "apart"))}
          onSamen={(naam) => void voer(async () => {
            const uit = await akkoordGroep(id, samenAkkoord(vraag, data.groepen, data.passages, naam));
            router.push(begripPad(id, uit.begrip.id));
          })} />
      </ul>
    </OverzichtKaart>
  );
}

/** Eén term met open voorstellen als kaartje in het raster van het kader (`OverzichtKaart`): het is te doen, dus de
 *  status is *Te doen* en de gele regel zegt dat het een voorstel van Lex is (`teDoenStand`). De naam opent de
 *  termpagina, waar je beoordeelt. Geen *Verwijderen*: een voorstel wijs je af op die pagina. */
export function TermVoorstelKaart({ id, t }: { id: string; t: Term }) {
  return (
    <VoorstelKaart data-term={t.sleutel} titel={termTitel(t)} href={termPad(id, t.sleutel)}
      reden={`Voorstel van Lex: ${aantal(t.open.length, "voorstel staat", "voorstellen staan")} open om te beoordelen.`}
      sub={<>
        {termOmvang(t)} · {aantal(t.passages, "passage", "passages")}
        {t.vragenBuiten.length > 0 && ` · ${aantal(t.vragenBuiten.length, "vraag", "vragen")} naar een andere term`}
      </>}>
      <TermLabels t={t} />
    </VoorstelKaart>
  );
}

function TermLabels({ t, metVoorstel = false }: { t: Term; metVoorstel?: boolean }) {
  return (
    <div className="flex min-w-0 flex-wrap gap-1.5">
      {metVoorstel && <StatusLabel toon="lint">Voorstel van Lex</StatusLabel>}
      {t.naamTwijfel && <StatusLabel toon="geel">naam nog kiezen</StatusLabel>}
      {t.hergebruik && <StatusLabel toon={t.hergebruik.aandacht === "geel" ? "geel" : "groen"} rekbaar><span className="truncate">koppelen aan {t.hergebruik.naam}</span></StatusLabel>}
      {t.operator && <StatusLabel>operator</StatusLabel>}
      {!t.hergebruik && t.lijktOp.length > 0 && <StatusLabel rekbaar><span className="truncate">lijkt op {t.lijktOp[0].naam}{t.lijktOp[0].generiek ? " (generiek)" : ""}</span></StatusLabel>}
      {t.open.some((g) => g.aandacht === "geel") && <StatusLabel toon="geel">{AANDACHT_LABEL.geel}</StatusLabel>}
    </div>
  );
}

/** Wat de laatste ronde van Lex opleverde: wanneer, hoeveel, of ze mislukte of verouderd is, en wat niet meeging. */
function RondeRegel({ run, data, laatste, vragen }: {
  run: BegrippenRun; data: GroepenAntwoord | null; laatste: BegrippenRun | null; vragen: number;
}) {
  return (
            <div className="space-y-1 text-xs text-muted">
              <p>
                Laatste voorstel {datum(run.gewijzigd)} · {run.aantal_formuleringen} passages ·{" "}
                {aantal(data?.groepen.length ?? 0, "voorstel", "voorstellen")} · {aantal(vragen, "twijfelvraag", "twijfelvragen")}
                {run.status === "mislukt" && <span className="text-aandacht-geel-tekst"> · mislukt: {run.reden || "onbekend"}</span>}
                {laatste?.verouderd && (
                  <span className="text-aandacht-geel-tekst" data-verouderd>
                    {" "}· gebaseerd op een oudere stand van het werkgebied (er kwamen passages of bronnen bij). Vraag Lex opnieuw om voorstellen om ze mee te nemen.
                  </span>
                )}
              </p>
              {data?.verdieping && (
                <p>Lex dacht mee{data.verdieping.op ? ` op ${datum(data.verdieping.op)}` : ""}: advies bij de twijfelvragen en
                  een kaart per groep. Een definitie die Lex formuleerde, staat geel.</p>
              )}
              {run.overgeslagen.length > 0 && (
                <Uitklap samenvatting={<>{aantal(run.overgeslagen.length, "passage", "passages")} niet meegenomen</>}>
                  <ul className="mt-1 space-y-0.5 pl-4">
                    {run.overgeslagen.map((o) => <li key={o.element_id}>“{o.tekst}” – {o.reden}</li>)}
                  </ul>
                </Uitklap>
              )}
            </div>
  );
}

/** Eén term met open voorstellen, naar zijn pagina. */
function TermRij({ id, t }: { id: string; t: Term }) {
  return (
                <GroepRij href={termPad(id, t.sleutel)} data-term={t.sleutel} titel={termTitel(t)}
                  sub={<>
                    {termOmvang(t)} · {aantal(t.passages, "passage", "passages")}
                    {t.vragenBuiten.length > 0 && ` · ${aantal(t.vragenBuiten.length, "vraag", "vragen")} naar een andere term`}
                  </>}
                  status={<TermLabels t={t} metVoorstel />} />
  );
}
