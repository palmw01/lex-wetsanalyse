"use client";

import { BronVoorstel, VanLex, type KaartWeergave } from "@/components/werkgebieden/KaartVoorstel";
import { RegelZin } from "@/components/werkgebieden/RegelZin";
import {
  alsBron, alsVoorbeeld, openPerRegelBlok, regelBeeld, runZin, runsPerActie, voorbeeldVergelijking, ACTIE_VAN_BLOK,
} from "@/lib/regelKaartVoorstel";
import type { Regel, TermKeuze } from "@/lib/regels";
import type { RegelKaartBlok, RegelKaartVoorstel } from "@/lib/types";
import type { RegelStand } from "@/lib/useRegel";

const WAT: Record<RegelKaartBlok, string> = {
  gevallen: "de gevallen", uitleg: "de uitleg", toelichting: "de toelichting", interpretatie: "de interpretatiebronnen",
  voorbeelden: "de voorbeelden",
};

/** De voorstellen van Lex onder één blok van de regelpagina (ADR-021 bijlage B), op de generieke `VanLex` en
 *  `KaartVoorstelKaart` van het begrip. Een opname, een vervangen regel of een paneel zonder voorstellen toont niets. */
export function RegelVanLex({ stand, regel, blok, onbewaard, keuzes }: {
  stand: RegelStand; regel: Regel; blok: RegelKaartBlok; onbewaard: boolean; keuzes: readonly TermKeuze[];
}) {
  if (stand.alleenLezen || regel.status === "vervangen") return null;
  const run = runZin(runsPerActie(stand.lex)[ACTIE_VAN_BLOK[blok]]);
  return (
    <VanLex voorstellen={openPerRegelBlok(stand.voorstellen)[blok]} wat={WAT[blok]} stand={stand} onbewaard={onbewaard}
      geaccordeerd={regel.status === "geaccordeerd"} run={run} kaart={(v) => regelKaart(v, regel, keuzes)} />
  );
}

/** De kaart van een voorstel bij een regel: bij gevallen de zin van de api en de poort, bij een bron de passage, bij een
 *  voorbeeld de voorspelling van code naast de uitvoer van Lex. */
export function regelKaart(v: RegelKaartVoorstel, regel: Regel, keuzes: readonly TermKeuze[]): KaartWeergave {
  const beeld = regelBeeld(v, regel, keuzes);
  if (v.blok === "gevallen") return { beeld, inhoud: <GevallenVoorstel v={v} tekst={beeld.tekst} regel={regel} /> };
  if (v.blok === "interpretatie") {
    const b = alsBron(v.waarde);
    return { beeld, inhoud: b ? <BronVoorstel bron={b.bron} passage={b.passage} /> : undefined };
  }
  if (v.blok === "voorbeelden") return { beeld, inhoud: <VoorbeeldVoorstel v={v} keuzes={keuzes} /> };
  return { beeld };
}

/** De gevallen zoals de api de zin maakt (`RegelZin`, met de begrippen aanklikbaar; anders de termen als tekst), met wat
 *  de poort na overnemen zou zeggen. */
function GevallenVoorstel({ v, tekst, regel }: { v: RegelKaartVoorstel; tekst: string; regel: Regel }) {
  return (
    <div className="space-y-1.5" data-gevallen-voorstel>
      {v.regeltekst?.markdown
        ? <div className="text-ink" data-voorstel-regeltekst>
          <RegelZin werkgebiedId={regel.werkgebied_id} regeltekst={v.regeltekst} begrippen={regel.begrippen} regelId={regel.id} />
        </div>
        : <blockquote className="whitespace-pre-line text-ink">{v.regeltekst?.tekst || tekst}</blockquote>}
      {v.poort && (v.poort.mag ? (
        <p className="text-xs text-muted" data-voorstel-poort="mag">Na overnemen kan de regel geaccordeerd worden.</p>
      ) : v.poort.redenen.length > 0 && (
        <div data-voorstel-poort="redenen">
          <p className="text-xs font-medium text-ink">Na overnemen nog nodig om te accorderen:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-ink" aria-label="Na overnemen nog nodig om te accorderen">
            {v.poort.redenen.map((r) => <li key={r.code + r.melding}>{r.melding}</li>)}
          </ul>
        </div>
      ))}
    </div>
  );
}

/** Eén voorbeeldrij: de invoer, de uitvoer die Lex verwacht en wat code rekent; wijken die af, dan zegt de kaart het. */
function VoorbeeldVoorstel({ v, keuzes }: { v: RegelKaartVoorstel; keuzes: readonly TermKeuze[] }) {
  const rij = alsVoorbeeld(v.waarde);
  const verg = voorbeeldVergelijking(v);
  if (!rij || !verg) return null;
  const naam = (id: string) => {
    const k = keuzes.find((x) => x.soort === "begrip" && x.begrip_id === id);
    return k && k.soort === "begrip" ? k.naam : "onbekend begrip";
  };
  return (
    <div className="space-y-1.5" data-voorbeeld-voorstel>
      <dl className="grid gap-1 text-xs sm:grid-cols-[minmax(6rem,auto)_minmax(0,1fr)]">
        {rij.waarden.map((w) => (
          <div key={w.begrip_id} className="contents">
            <dt className="text-muted">{naam(w.begrip_id)}</dt>
            <dd className="text-ink">{w.waarde}</dd>
          </div>
        ))}
        <dt className="text-muted">Uitvoer volgens Lex</dt>
        <dd className="font-medium text-ink" data-uitvoer-lex>{verg.lex || "—"}</dd>
        <dt className="text-muted">Voorspelling van code</dt>
        <dd className="text-ink" data-voorspelling-code>{verg.code ?? (verg.reden ? `niet te rekenen: ${verg.reden}` : "niet te rekenen")}</dd>
      </dl>
      {verg.wijktAf && (
        <p className="text-xs text-aandacht-geel-tekst" data-voorspelling-wijkt-af>
          Code rekent iets anders uit dan Lex verwacht; toets de regel of het voorbeeld.
        </p>
      )}
      {rij.toelichting && <p className="text-xs text-muted">{rij.toelichting}</p>}
    </div>
  );
}
