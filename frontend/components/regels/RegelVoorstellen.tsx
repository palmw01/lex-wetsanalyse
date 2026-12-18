"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Field";
import { PassageCitaat, Regel, Regels } from "@/components/ui/Lijst";
import { Uitklap } from "@/components/ui/Uitklap";
import { VoorstelKaart } from "@/components/ui/VoorstelKaart";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { RegelZin } from "@/components/werkgebieden/RegelZin";
import { foutTekst, haalRegelVoorstellen, legRegelVoorstelWeg, maakRegelUitVoorstel, maakUitvoerbegripVoorVoorstel } from "@/lib/api";
import {
  citaatIsLang, eersteRegelzin, kaartRegel, nogNodig, overnameMelding, voorstelReden, voorstelSub, voorstelTitel, type RegelVoorstel,
} from "@/lib/regelVoorstellen";
import { regelPad } from "@/lib/werkgebiedPaden";

/** De voorstellen van Lex voor een afleidingsregel (ADR-021 §7). Lex legt ze neer, de jurist beslist op het kaartje:
 *  *Regel maken* (de api maakt de regel met het concept van Lex als inhoud, en de regel opent) of *Niet nu*. Een fout
 *  bij het laden laat de regels staan: zonder voorstellen is de tab gewoon de lijst. */
export function useRegelVoorstellen(werkgebiedId: string, aan: boolean) {
  const [voorstellen, setVoorstellen] = useState<RegelVoorstel[]>([]);
  const [fout, setFout] = useState<string | null>(null);

  const laad = useCallback(async () => {
    if (!aan) return;
    try {
      setVoorstellen(await haalRegelVoorstellen(werkgebiedId));
    } catch (e) {
      setFout(foutTekst(e, "De voorstellen van Lex konden niet worden geladen."));
    }
  }, [werkgebiedId, aan]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
  }, [laad]);
  return { voorstellen, fout, setFout, laad };
}

/** Eén voorstel als kaartje in het raster van de regels, in het patroon van de begripskaart (vraag gebruiker 18 dec 2026):
 *  titel, één subregel (soort · bepaling), hoogstens één regel inhoud (de hoofdzin van de regel, anders de grondslag), de gele regel en de knoppen. Wat
 *  meer vraagt – de bepaling zelf, *Begrip maken*, de grondslag, de regelzin, de invoer, wat nog nodig is – staat in de uitklap, op rijen met het
 *  label links. Een ouder voorstel zonder de nieuwe velden toont alleen wat het heeft. */
export function RegelVoorstelKaart({ werkgebiedId, v, onBesloten, onFout }: {
  werkgebiedId: string;
  v: RegelVoorstel;
  onBesloten: () => Promise<void> | void;
  onFout: (tekst: string) => void;
}) {
  const router = useRouter();
  const [bezig, setBezig] = useState(false);

  async function maak() {
    setBezig(true);
    try {
      const o = await maakRegelUitVoorstel(werkgebiedId, v.id);
      const melding = overnameMelding(o);
      if (melding) onFout(melding);
      router.push(regelPad(werkgebiedId, o.regel.id));
    } catch (e) {
      onFout(foutTekst(e, "De regel is niet gemaakt."));
      setBezig(false);
      await onBesloten();
    }
  }

  async function nietNu() {
    setBezig(true);
    try {
      await legRegelVoorstelWeg(werkgebiedId, v.id);
    } catch (e) {
      onFout(foutTekst(e, "Het voorstel is niet weggelegd."));
    }
    setBezig(false);
    await onBesloten();
  }

  const inhoud = kaartRegel(v);
  const zin = eersteRegelzin(v);
  const nodig = nogNodig(v);
  const invoer = (v.invoer ?? []).filter((i, n, l) => i.naam.trim() && l.findIndex((x) => x.begrip_id === i.begrip_id) === n);
  const meer = (!!v.grondslag && v.grondslag !== inhoud) || !!v.bron?.citaat || !!v.uitvoer_vraag || !!zin || nodig.length > 0 || invoer.length > 0;

  return (
    <VoorstelKaart data-regel-voorstel={v.id} titel={voorstelTitel(v)} reden={voorstelReden(v)} sub={voorstelSub(v)}
      acties={<>
        <Button variant="akkoord" size="sm" disabled={bezig || !v.kan_maken} onClick={maak}>Regel maken</Button>
        <Button variant="afwijzen" size="sm" disabled={bezig} onClick={nietNu}>Niet nu</Button>
      </>}>
      {inhoud && <p className="truncate text-sm text-ink" title={inhoud} data-kaart-regel>{inhoud}</p>}
      {meer && (
        <Uitklap samenvatting={v.uitvoer_vraag ? "Bepaling en begrip maken" : "Bepaling en regel"} data-voorstel-meer>
          <Regels className="mt-1">
            {v.bron?.citaat && (
              <Regel naam="Bepaling" data-voorstel-citaat>
                <BepalingCitaat tekst={v.bron.citaat} />
              </Regel>
            )}
            {v.uitvoer_vraag && (
              <Regel naam="Bepaalt" data-uitvoer-vraag>
                <UitvoerbegripMaken werkgebiedId={werkgebiedId} v={v} onBesloten={onBesloten} onFout={onFout} />
              </Regel>
            )}
            {v.grondslag && v.grondslag !== inhoud && (
              <Regel naam="Grondslag" data-grondslag><span className="text-sm">{v.grondslag}</span></Regel>
            )}
            {zin && (
              <Regel naam="Regel" data-voorstel-regelzin>
                <RegelZin werkgebiedId={werkgebiedId} regeltekst={zin} className="text-sm" />
              </Regel>
            )}
            {invoer.length > 0 && (
              <Regel naam="Invoer" data-invoer>
                <span className="flex flex-wrap gap-x-3 gap-y-1 text-sm">
                  {invoer.map((i) => <BegripVerwijzing key={i.begrip_id} werkgebiedId={werkgebiedId} begrip={{ id: i.begrip_id, naam: i.naam }} />)}
                </span>
              </Regel>
            )}
            {nodig.length > 0 && (
              <Regel naam="Nog nodig" data-ontbreekt>
                <span className="text-sm">{nodig.join(" · ")}</span>
              </Regel>
            )}
          </Regels>
        </Uitklap>
      )}
    </VoorstelKaart>
  );
}

/** De letterlijke bepaling, na drie regels ingeklapt met *Hele bepaling*. */
function BepalingCitaat({ tekst }: { tekst: string }) {
  const [heel, setHeel] = useState(false);
  const lang = citaatIsLang(tekst);
  return (
    <>
      <PassageCitaat tekst={tekst} className={lang && !heel ? "line-clamp-3" : ""} />
      {lang && (
        <button type="button" className="focus-ring mt-1 rounded text-xs text-lint hover:underline" aria-expanded={heel}
          onClick={() => setHeel(!heel)}>
          {heel ? "Minder" : "Hele bepaling"}
        </button>
      )}
    </>
  );
}

/** *Begrip maken*: de naam van Lex staat klaar; de jurist neemt hem over of past hem aan, en de api maakt het begrip op
 *  de passage van de bepaling. Daarna kan *Regel maken*. */
function UitvoerbegripMaken({ werkgebiedId, v, onBesloten, onFout }: {
  werkgebiedId: string;
  v: RegelVoorstel;
  onBesloten: () => Promise<void> | void;
  onFout: (tekst: string) => void;
}) {
  const [naam, setNaam] = useState(v.uitvoer_vraag?.naam ?? "");
  const [bezig, setBezig] = useState(false);

  async function maak(e: React.FormEvent) {
    e.preventDefault();
    if (!naam.trim()) return;
    setBezig(true);
    try {
      await maakUitvoerbegripVoorVoorstel(werkgebiedId, v.id, naam.trim(), v.uitvoer_vraag?.soort);
    } catch (fout) {
      onFout(foutTekst(fout, "Het begrip is niet gemaakt."));
    }
    setBezig(false);
    await onBesloten();
  }

  return (
    <form className="space-y-2" onSubmit={maak}>
      {v.uitvoer_vraag?.waarom && <p className="text-xs text-muted">{v.uitvoer_vraag.waarom}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <Input className="min-w-0 flex-1" value={naam} onChange={(e) => setNaam(e.target.value)} maxLength={200}
          aria-label="Naam van het begrip dat deze regel bepaalt" disabled={bezig} />
        <Button type="submit" variant="secondary" size="sm" disabled={bezig || !naam.trim()}>Begrip maken</Button>
      </div>
    </form>
  );
}
