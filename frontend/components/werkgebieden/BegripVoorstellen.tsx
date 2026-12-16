"use client";

import { teDoenStand } from "@/lib/status";
import { aantal } from "@/lib/aantal";
import { momentKort } from "@/lib/datum";
import { Uitklap } from "@/components/ui/Uitklap";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Melding } from "@/components/ui/Melding";
import { Groep, GroepRij, ObjectRij, ObjectRijen, OverzichtKaart } from "@/components/ui/Pagina";
import { VraagRegel } from "@/components/werkgebieden/BegripTerm";
import { StatusLabel } from "@/components/ui/Lijst";
import { akkoordGroep, beantwoordVraag, foutTekst, haalGroepen, haalLaatsteBegrippenRun } from "@/lib/api";
import { hypotheseZin } from "@/lib/begripRelaties";
import { losseVragen, termenVan, termOmvang, termTitel } from "@/lib/begripTermen";
import { AANDACHT_LABEL, BESLUIT_LABEL, openVragen, passageTekst, samenAkkoord } from "@/lib/begripVoorstellen";
import type { BegrippenRun, GroepenAntwoord } from "@/lib/types";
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
/** De voorstellen van de laatste ronde, met de ronde zelf. Eén keer geladen en gedeeld: het kader zet de open termen als
 *  kaartjes in zijn raster en toont de rest van de ronde eronder (`BegripVoorstellen` met `stand` en `metTermen={false}`). */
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

export function BegripVoorstellen({ id, runId, kop = "Voorstellen van Lex", sub, boven, opname, onGeladen, stand,
  metTermen = true }: {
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
  /** Al geladen door de aanroeper (`useBegripVoorstellen`); dan laadt dit blok niets zelf. */
  stand?: VoorstellenStand;
  /** Zonder de open termen: die staan elders als kaartjes (het kader). */
  metTermen?: boolean;
}) {
  const eigen = useBegripVoorstellen(id, stand ? (opname ?? EEN_LEGE_STAND) : opname, onGeladen);
  const { data, laatste, fout, setFout, laad } = stand ?? eigen;
  const [bezig, setBezig] = useState(false);
  const router = useRouter();

  const termen = termenVan(data);
  const open = termen.filter((t) => t.open.length > 0);
  const besloten = termen.filter((t) => t.open.length === 0);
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

          {metTermen && (boven?.length || open.length > 0) ? (
            <Groep kop={kop} telling={(boven?.length ?? 0) + open.length} sub={sub} label="Voorstellen van Lex per term">
              {boven}
              {open.map((t) => <TermRij key={t.sleutel} id={id} t={t} />)}
            </Groep>
          ) : null}
          {metTermen && data?.run && open.length === 0 && termen.length > 0 && (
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
          {besloten.length > 0 && (
            <Uitklap vorm="sectie" samenvatting={<>Beoordeelde termen ({besloten.length})</>}>
              <ObjectRijen label="Beoordeelde termen">
                {besloten.map((t) => (
                  <ObjectRij key={t.sleutel} href={termPad(id, t.sleutel)} titel={t.naam}
                    sub={[...new Set(t.besloten.map((g) => BESLUIT_LABEL[g.besluit]))].join(", ")} />
                ))}
              </ObjectRijen>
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

/** Met een `stand` van buiten laadt het eigen exemplaar niets: het krijgt een opname, en die laadt nooit. */
const EEN_LEGE_STAND: GroepenAntwoord = { run: null, groepen: [], passages: {} };

/** De open termen van de laatste ronde, voor het raster van het kader. */
export function openTermen(data: GroepenAntwoord | null): Term[] {
  return termenVan(data).filter((t) => t.open.length > 0);
}

/** Eén term met open voorstellen als kaartje in het raster van het kader (`OverzichtKaart`): het is te doen, dus de
 *  status is *Te doen* en de gele regel zegt dat het een voorstel van Lex is (`teDoenStand`). De naam opent de
 *  termpagina, waar je beoordeelt. Geen *Verwijderen*: een voorstel wijs je af op die pagina. */
export function VoorstelKaart({ id, t }: { id: string; t: Term }) {
  return (
    <OverzichtKaart data-term={t.sleutel} titel={termTitel(t)} href={termPad(id, t.sleutel)}
      stand={teDoenStand(`Voorstel van Lex: ${aantal(t.open.length, "voorstel staat", "voorstellen staan")} open om te beoordelen.`)}
      sub={<>
        {termOmvang(t)} · {aantal(t.passages, "passage", "passages")}
        {t.vragenBuiten.length > 0 && ` · ${aantal(t.vragenBuiten.length, "vraag", "vragen")} naar een andere term`}
      </>}>
      <TermLabels t={t} />
    </OverzichtKaart>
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
