"use client";

import { Leeg } from "@/components/ui/Leeg";
import { LaadStand } from "@/components/ui/LaadStand";
import { StandLabel } from "@/components/ui/Lijst";
import { Uitklap } from "@/components/ui/Uitklap";
import { Melding } from "@/components/ui/Melding";
import { Kaart, ObjectRij, ObjectRijen, OverzichtRaster } from "@/components/ui/Pagina";
import { RegelOverzichtKaart } from "@/components/regels/RegelOverzichtKaart";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { RegelVoorstelKaart, useRegelVoorstellen } from "@/components/regels/RegelVoorstellen";
import { foutTekst, verwijderRegel } from "@/lib/api";
import { KETEN_KEUZES, legeKetenTekst, overzichtRijVan, regelPast, type KetenFilter } from "@/lib/regelsOverzicht";
import { OverzichtBalk } from "@/components/ui/OverzichtBalk";
import { ALLE, parseStand, statusTellers } from "@/lib/status";
import { metSpoor } from "@/lib/uiSpoor";
import { useState } from "react";
import { aantal } from "@/lib/aantal";
import {
  REGEL_SOORT_LABEL, buren, inKetenVolgorde, uitvoerNaam,
  type Regel, type RegelKeten as Keten,
} from "@/lib/regels";
import { voorstelTitel } from "@/lib/regelVoorstellen";
import { useRegelKeten } from "@/lib/useRegel";
import { regelPad } from "@/lib/werkgebiedPaden";

/** De afleidingsregels van een werkgebied als keten (ADR-018 §6): de regels van onder naar boven, zodat elke regel staat
 *  na de regels waarvan hij een uitkomst gebruikt; de basisgegevens (invoer die geen regel afleidt) en de signalen
 *  (dezelfde uitvoer, een kring). Eén inhoud voor de pagina en het paneel naast het gesprek: op de pagina is elke regel
 *  het kaartje van het overzicht (`RegelOverzichtKaart` in `OverzichtRaster`, 16 dec 2026, vraag gebruiker), in het smalle
 *  paneel een rij die de regel daar opent. */
export function RegelKeten({ werkgebiedId, onOpen, opname, deel }: {
  werkgebiedId: string;
  /** Op de pagina: de tab *Regels* (de kaartjes met de balk) of *Samenhang* (de keten als rijen: de volgorde van onder
   *  naar boven, de signalen en de basisgegevens; handleiding §c, hoe een afgeleid begrip in de volgende regel terugkomt).
   *  Zonder `deel` staat alles bij elkaar, zoals in het paneel naast het gesprek. */
  deel?: "lijst" | "samenhang";
  /** Naast het gesprek: een regel opent in hetzelfde paneel in plaats van op zijn pagina. */
  onOpen?: (r: Regel) => void;
  opname?: { regels: Regel[]; keten: Keten | null };
}) {
  const { regels, keten, fout, laad } = useRegelKeten(werkgebiedId, opname);
  const [verwijderFout, setVerwijderFout] = useState<string | null>(null);
  const [filter, setFilter] = useState<KetenFilter>(ALLE);
  const [term, setTerm] = useState("");
  const alsKaarten = !onOpen && !opname && deel !== "samenhang";
  const metKeten = deel !== "lijst";
  // De voorstellen van Lex staan als kaartjes vóór de regels, zoals de termen op Begrippen (ADR-021 §7).
  const lex = useRegelVoorstellen(werkgebiedId, alsKaarten);
  if (!regels) return <LaadStand wat="De afleidingsregels" fout={fout} onOpnieuw={laad} skelet={alsKaarten ? "kaart" : "rijen"} />;

  // Op de pagina dezelfde balk als elk overzicht (`lib/status.ts`): *Alle · Te doen · …* en zoeken. In het smalle paneel
  // naast het gesprek staat de hele keten, zonder balk.
  const getoond = alsKaarten ? regels.filter((r) => regelPast(r, filter, term)) : regels;
  const tellers = statusTellers(KETEN_KEUZES, regels, (r) => parseStand(r.stand));
  const actief = getoond.filter((r) => r.status !== "afgewezen" && r.status !== "vervangen");
  const weg = getoond.filter((r) => !actief.includes(r));
  // Een voorstel is *Te doen*: het staat bij *Alle* en *Te doen*, en de zoekterm geldt ook voor zijn uitvoer.
  const woorden = term.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const voorstellen = alsKaarten && (filter === ALLE || filter === "te_doen")
    ? lex.voorstellen.filter((v) => {
      const tekst = [voorstelTitel(v), v.uitvoer, v.bron?.label ?? ""].join(" ").toLowerCase();
      return woorden.every((w) => tekst.includes(w));
    }) : [];
  const naBesluit = async () => { await lex.laad(); await laad(); };

  async function verwijder(r: Regel) {
    setVerwijderFout(null);
    try {
      await metSpoor("regel_verwijderen", () => verwijderRegel(werkgebiedId, r.id, r.revisie));
    } catch (e) {
      setVerwijderFout(foutTekst(e, "De afleidingsregel is niet verwijderd."));
    }
    await laad();
  }

  const kaart = (r: Regel, i?: number) => (
    <RegelOverzichtKaart key={r.id} r={overzichtRijVan(r)} onVerwijder={() => verwijder(r)}
      keten={{ nummer: i !== undefined ? i + 1 : undefined, volgtOp: keten ? buren(keten, r.id).volgtOp.length : 0,
        vervangenDoor: r.vervangen_door ? regels.find((x) => x.id === r.vervangen_door)?.naam || r.vervangen_door : undefined }} />
  );

  const rij = (r: Regel, i?: number) => {
    const b = keten ? buren(keten, r.id) : null;
    const sub = [REGEL_SOORT_LABEL[r.inhoud.soort], aantal(r.inhoud.gevallen.length, "geval", "gevallen"),
      b?.volgtOp.length ? `volgt op ${aantal(b.volgtOp.length, "regel", "regels")}` : "",
      r.vervangen_door ? `vervangen door ${regels.find((x) => x.id === r.vervangen_door)?.naam || r.vervangen_door}` : "",
    ].filter(Boolean).join(" · ");
    const stand = parseStand(r.stand);
    const status = stand && <StandLabel stand={stand} />;
    return (
      <ObjectRij key={r.id} data-regel-rij={r.id} href={regelPad(werkgebiedId, r.id)} onKies={onOpen && (() => onOpen(r))}
        voor={i !== undefined ? i + 1 : undefined} titel={r.naam || uitvoerNaam(r)} sub={sub} status={status} />
    );
  };

  // Op de tab Regels dezelfde opbouw als de tab Begrippen (vraag gebruiker 17 dec 2026): de balk, dan meteen de kaartjes,
  // zonder kop of toelichting erboven; afgewezen en vervangen regels in een uitklap eronder. In het paneel en op de tab
  // Samenhang staat de keten als rijen in een kaart, met de uitleg van de volgorde.
  const leeg = <Leeg kader>{legeKetenTekst(alsKaarten ? filter : ALLE, alsKaarten ? term : "")}</Leeg>;

  return (
    <div className={alsKaarten ? "space-y-5" : "space-y-4"} data-regel-keten-lijst>
      {alsKaarten && (
        <OverzichtBalk<KetenFilter>
          filters={KETEN_KEUZES.map((f) => ({ ...f, aantal: tellers[f.waarde]
            + (f.waarde === ALLE || f.waarde === "te_doen" ? lex.voorstellen.length : 0) }))}
          gekozen={filter}
          onKies={setFilter}
          filterLabel="Status"
          zoekterm={term}
          onZoek={setTerm}
          zoekLabel="Afleidingsregels doorzoeken"
          placeholder="Zoek op naam, uitvoer of regeltekst"
        />
      )}
      {verwijderFout && <Melding type="fout">{verwijderFout}</Melding>}
      {lex.fout && <Melding type="fout">{lex.fout}</Melding>}
      {metKeten && keten?.signalen.map((s, i) => <Melding key={i} type="waarschuwing" data-keten-signaal={s.soort}>{s.melding}</Melding>)}
      {alsKaarten ? (
        actief.length || voorstellen.length
          ? <OverzichtRaster data-regel-kaarten>
            {voorstellen.map((v) => <RegelVoorstelKaart key={v.id} werkgebiedId={werkgebiedId} v={v} onBesloten={naBesluit}
              onFout={lex.setFout} />)}
            {inKetenVolgorde(actief, keten).map((r, i) => kaart(r, i))}
          </OverzichtRaster>
          : leeg
      ) : (
        <Kaart titel="Regels in de volgorde van de keten" telling={actief.length}
          toelichting="Van onder naar boven: een regel staat na de regels waarvan hij een uitkomst gebruikt.">
          {actief.length
            ? <ObjectRijen label="Afleidingsregels">{inKetenVolgorde(actief, keten).map((r, i) => rij(r, i))}</ObjectRijen>
            : leeg}
        </Kaart>
      )}
      {metKeten && keten && keten.basisgegevens.length > 0 && (
        <Kaart titel="Basisgegevens" telling={keten.basisgegevens.length}
          toelichting="Invoer die geen regel afleidt: die komt uit de aanvraag, een registratie of de beschikking.">
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm" data-basisgegevens>
            {keten.basisgegevens.map((b) => (
              <li key={b.begrip_id}><BegripVerwijzing werkgebiedId={werkgebiedId} begrip={{ id: b.begrip_id, naam: b.naam || b.begrip_id }} /></li>
            ))}
          </ul>
        </Kaart>
      )}
      {weg.length > 0 && (alsKaarten ? (
        <Uitklap vorm="sectie" samenvatting={`Afgewezen en vervangen (${weg.length})`} data-regels-weg="">
          <OverzichtRaster>{weg.map((r) => kaart(r))}</OverzichtRaster>
        </Uitklap>
      ) : (
        <Kaart titel="Afgewezen en vervangen" telling={weg.length}>
          <ObjectRijen label="Afgewezen en vervangen regels">{weg.map((r) => rij(r))}</ObjectRijen>
        </Kaart>
      ))}
    </div>
  );
}
