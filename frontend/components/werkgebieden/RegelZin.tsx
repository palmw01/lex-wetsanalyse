"use client";

import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { Markdown } from "@/components/werkplek/Markdown";
import { gevalKop, heeftZinnen, zinBoom, type RegelBegrip, type RegelTekst, type ZinDeel, type ZinKnoop } from "@/lib/regelZin";

/** De regeltekst van de api in delen (aanklikbare regelzin, 18 dec 2026): elk begrip is een `BegripVerwijzing` (verrijkt
 *  uit `begrippen`, de map van de regel), een woord staat vet, een waarde in monospace, de rest is gewone tekst. De
 *  voorwaarden (niveau 1 en 2) worden een geneste lijst; bij meer gevallen staat het label als kop. Zonder `zinnen` (een
 *  oudere api of oude data) valt hij terug op de markdown. De zin komt altijd van de api: de frontend typt hem nooit na. */
export function RegelZin({ werkgebiedId, regeltekst, begrippen, regelId, onKiesBegrip, className = "" }: {
  werkgebiedId: string;
  regeltekst: RegelTekst;
  /** `Regel.begrippen`: status, waardebereik en "afgeleid door" per begrip. */
  begrippen?: Readonly<Record<string, RegelBegrip>>;
  /** De regel zelf: telt niet mee bij "afgeleid door". */
  regelId?: string;
  /** Naast het gesprek: een begrip opent in hetzelfde paneel. */
  onKiesBegrip?: (begripId: string) => void;
  className?: string;
}) {
  if (!heeftZinnen(regeltekst)) {
    return <div className={className} data-regelzin="markdown"><Markdown tekst={regeltekst.markdown} links="vrij" /></div>;
  }
  const gevallen = regeltekst.gevallen ?? [];
  const deel = (d: ZinDeel, i: number) => {
    if (d.soort === "begrip") {
      const b = begrippen?.[d.begrip_id];
      return (
        <BegripVerwijzing key={i} werkgebiedId={werkgebiedId} regelId={regelId} onKies={onKiesBegrip}
          afleiding={d.rol === "invoer"} begrip={{ ...b, id: d.begrip_id, naam: d.naam || b?.naam || d.begrip_id }} />
      );
    }
    if (d.soort === "woord") return <strong key={i} className="font-semibold" data-zin-deel="woord">{d.label}</strong>;
    if (d.soort === "waarde") return <span key={i} className="font-mono" data-zin-deel="waarde">{d.waarde}</span>;
    return <span key={i}>{d.tekst}</span>;
  };
  const lijst = (knopen: ZinKnoop[], niveau: number) => (
    <ul className={`list-disc space-y-0.5 pl-5 ${niveau > 1 ? "mt-0.5" : "mt-1"}`} data-zin-lijst={niveau}>
      {knopen.map((k, i) => (
        <li key={i} data-zin-niveau={niveau}>
          {k.zin?.delen.map((d, i) => deel(d, i))}
          {k.kinderen.length > 0 && lijst(k.kinderen, niveau + 1)}
        </li>
      ))}
    </ul>
  );
  return (
    <div className={`space-y-3 ${className}`} data-regelzin="delen">
      {gevallen.map((g, n) => {
        const kop = gevalKop(g, n + 1, gevallen.length);
        return (
          <div key={n} data-regelzin-geval={n + 1}>
            {kop && <p className="font-semibold" data-regelzin-kop>{kop}</p>}
            {zinBoom(g.zinnen ?? []).map((k, i) => (
              <div key={i}>
                {k.zin && <p data-zin-niveau={0}>{k.zin.delen.map((d, i) => deel(d, i))}</p>}
                {k.kinderen.length > 0 && lijst(k.kinderen, 1)}
              </div>
            ))}
          </div>
        );
      })}
    </div>
  );
}
