"use client";

import { LaadStand } from "@/components/ui/LaadStand";
import { useCallback, useEffect, useState } from "react";

import { Lijst, Sectie, StandLabel } from "@/components/ui/Lijst";
import { Melding, MeldingActie } from "@/components/ui/Melding";
import { BronnenBijDeelvraag } from "@/components/werkgebieden/BronnenBijDeelvraag";
import { DeelvraagVoorstel } from "@/components/werkgebieden/Deelvragen";
import type { Mutatie } from "@/components/werkgebieden/WerkgebiedProject";
import { foutTekst, haalDeelvraag, haalWerkgebied } from "@/lib/api";
import { deelvraagStand } from "@/lib/bronselectie";
import { herkomstZin, splits } from "@/lib/deelvragen";
import type { Deelvraag, DeelvraagDetail, Werkgebied } from "@/lib/types";
import type { BronselectieOverzicht } from "@/lib/bronselectie";
import { useBronselectieStand } from "@/lib/useBronselectieStand";
import { isRevisieConflict } from "@/lib/werkgebied";

/** Eén deelvraag naast het gesprek (F3d): wat Lex over haar opleverde, om te beoordelen.
 *
 *  - de vraag en haar stand (dezelfde dekking als op de pagina); is ze vervangen, dan door welke;
 *  - de voorstellen van Lex die haar vervangen (een scherpere formulering of een splitsing): overnemen zet
 *    het voorstel op haar plek, met haar bronnen;
 *  - de bronnen en de voorstellen van Lex bij haar, met opnemen en uitsluiten (`BronnenBijDeelvraag`, dezelfde inhoud
 *    als de tab Bronnen; spoor L). Begrippen horen bij het werkgebied (spoor K).
 *
 *  Geen Lex-knoppen: wat Lex moet doen vraag je in het gesprek. Elke wijziging draagt de revisie in beeld;
 *  wijzigde iemand anders het werkgebied intussen, dan komt de nieuwe stand in beeld en zegt het paneel dat. */
export function DeelvraagPaneel(props: React.ComponentProps<typeof DeelvraagLive> & {
  /** Een oude versie (de versiekiezer): de deelvraag, het werkgebied en de bronselectie zoals ze toen waren. */
  opname?: { werkgebied?: Werkgebied; deelvraag?: Deelvraag | null; bronselectie?: BronselectieOverzicht };
}) {
  const { opname, ...rest } = props;
  return opname ? <DeelvraagOpname opname={opname} deelvraagId={props.deelvraagId} opPagina={props.opPagina} />
    : <DeelvraagLive {...rest} />;
}

/** Een oude versie van een deelvraag: alleen lezen. De vraag, haar stand en haar bronnen zoals ze na die beurt van Lex
 *  waren; geen voorstellen en geen handelingen (die horen bij de stand van nu). */
function DeelvraagOpname({ opname, deelvraagId, opPagina = false }: {
  opname: NonNullable<React.ComponentProps<typeof DeelvraagPaneel>["opname"]>;
  deelvraagId: string;
  opPagina?: boolean;
}) {
  const actief = splits(opname.werkgebied?.deelvragen).actief;
  const d = opname.deelvraag ?? opname.werkgebied?.deelvragen?.find((x) => x.id === deelvraagId);
  const hier = opname.bronselectie?.deelvragen.find((x) => x.id === deelvraagId);
  const stand = deelvraagStand(hier);
  const nummer = actief.findIndex((x) => x.id === deelvraagId) + 1;
  if (!d) return <Melding type="uitleg" compact>Deze deelvraag bestond in deze versie nog niet.</Melding>;
  return (
    <div data-deelvraag-paneel={deelvraagId} data-alleen-lezen className="space-y-5 text-sm text-ink">
      <div className="space-y-1.5">
        <p className="text-xs text-muted">
          {nummer ? `Deelvraag ${nummer} van ${actief.length}` : "Deelvraag"}
          {" · "}{herkomstZin(d)}
        </p>
        {!opPagina && <p className="font-medium" data-deelvraag-vraag>{d.vraag}</p>}
        {stand && <span data-stand={hier?.status}><StandLabel stand={stand} /></span>}
      </div>
      {opname.bronselectie && opname.werkgebied && (
        <BronnenBijDeelvraag werkgebiedId={opname.werkgebied.id} deelvraagId={deelvraagId} inGesprek opname={opname.bronselectie} />
      )}
    </div>
  );
}

function DeelvraagLive({ werkgebiedId, deelvraagId, onKies, onGewijzigd, opPagina = false }: {
  werkgebiedId: string;
  deelvraagId: string;
  /** Op de deelvraagpagina staat de vraag al als titel in de kop; dan niet nog eens hier. */
  opPagina?: boolean;
  /** Een andere deelvraag openen (de opvolger van een vervangen deelvraag). */
  onKies?: (deelvraag: { id: string; vraag: string }) => void;
  /** Het werkgebied is gewijzigd (een voorstel overgenomen, een bron opgenomen): de pagina eromheen laadt
   *  dan ook opnieuw. */
  onGewijzigd?: () => void;
}) {
  const [wg, setWg] = useState<Werkgebied | null>(null);
  const [detail, setDetail] = useState<DeelvraagDetail | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [melding, setMelding] = useState<{ type: "bevestiging" | "waarschuwing"; tekst: string } | null>(null);

  const laad = useCallback(async () => {
    try {
      const [w, d] = await Promise.all([haalWerkgebied(werkgebiedId), haalDeelvraag(werkgebiedId, deelvraagId)]);
      setWg(w);
      setDetail(d);
      setFout(null);
    } catch (e) {
      setFout(foutTekst(e, "De deelvraag kon niet worden geladen."));
    }
  }, [werkgebiedId, deelvraagId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
  }, [laad]);

  const muteer: Mutatie = useCallback(async (actie, { gelukt, opFout } = {}) => {
    if (!wg) return false;
    setMelding(null);
    try {
      setWg(await actie(wg.revisie));
      setDetail(await haalDeelvraag(werkgebiedId, deelvraagId));
      onGewijzigd?.();
      if (gelukt) setMelding({ type: "bevestiging", tekst: typeof gelukt === "function" ? gelukt() : gelukt });
      return true;
    } catch (e) {
      if (isRevisieConflict(e)) {
        await laad();
        setMelding({ type: "waarschuwing", tekst: "Iemand anders wijzigde dit werkgebied net. De nieuwste stand staat nu in beeld." });
      } else if (!opFout?.(e)) {
        setMelding({ type: "waarschuwing", tekst: foutTekst(e) });
      }
      return false;
    }
  }, [wg, werkgebiedId, deelvraagId, laad, onGewijzigd]);

  const actief = splits(wg?.deelvragen).actief;
  const selectie = useBronselectieStand(werkgebiedId, wg?.revisie ?? 0, actief.length);

  if (fout || !wg || !detail) return <LaadStand wat="De deelvraag" fout={fout} onOpnieuw={() => void laad()} />;

  const nummer = actief.findIndex((d) => d.id === detail.id) + 1;
  const hier = selectie?.deelvragen.find((d) => d.id === detail.id);
  const stand = deelvraagStand(hier);

  return (
    <div data-deelvraag-paneel={detail.id} data-status={detail.status} className="space-y-5 text-sm text-ink">
      <div className="space-y-1.5">
        <p className="text-xs text-muted">
          {nummer ? `Deelvraag ${nummer} van ${actief.length}` : detail.status === "voorgesteld" ? "Voorstel van Lex" : "Deelvraag"}
          {" · "}{herkomstZin(detail)}
        </p>
        {!opPagina && <p className="font-medium" data-deelvraag-vraag>{detail.vraag}</p>}
        {stand && <span data-stand={hier?.status}><StandLabel stand={stand} /></span>}
      </div>

      {melding && <Melding type={melding.type} compact>{melding.tekst}</Melding>}

      {detail.status === "vervangen" && (
        <Melding type="uitleg" compact>
          Deze deelvraag is vervangen
          {detail.opvolgers.length > 0 && <> door{" "}
            {detail.opvolgers.map((o, i) => (
              <span key={o.id}>
                {i > 0 && (i === detail.opvolgers.length - 1 ? " en " : ", ")}
                {onKies ? (
                  <MeldingActie onClick={() => onKies(o)} data-opvolger={o.id}>“{o.vraag}”</MeldingActie>
                ) : <>“{o.vraag}”</>}
              </span>
            ))}
          </>}.
        </Melding>
      )}
      {detail.status === "afgewezen" && (
        <Melding type="uitleg" compact>Dit voorstel is afgewezen{detail.reden ? `: ${detail.reden}` : "."}</Melding>
      )}

      {detail.voorstellen.length > 0 && (
        <Sectie titel="Voorstellen van Lex" telling={detail.voorstellen.length} niveau={3}
          toelichting="Overnemen vervangt deze deelvraag: het voorstel neemt haar plek en haar bronnen over.">
          <Lijst label="Voorstellen van Lex">
            {detail.voorstellen.map((v) => (
              <DeelvraagVoorstel key={v.id} wgId={werkgebiedId} deelvraag={v} alle={[...(wg.deelvragen ?? []), detail]} muteer={muteer} />
            ))}
          </Lijst>
        </Sectie>
      )}

      {/* De bronnen en de voorstellen van Lex bij deze deelvraag, met hun besluiten: dezelfde inhoud als op de tab
          Bronnen (spoor L). Het bewijs per voorstel staat in de bronverkenner. */}
      {detail.status === "actief" && (
        <BronnenBijDeelvraag werkgebiedId={werkgebiedId} revisie={wg.revisie} deelvraagId={detail.id}
          beheer={{ wg, muteer, laad: async () => { await laad(); onGewijzigd?.(); } }} />
      )}
    </div>
  );
}
