"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { LaadRegel, LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { Melding } from "@/components/ui/Melding";
import {
  KeuzeStap, MarkeringTermen, SamenMaken, TekstStap, TermHandelingen, TermRegel,
} from "@/components/werkgebieden/MarkeringTermen";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";
import { foutTekst, haalDekking, haalRegel, maakBegrip, voegRegelDragersToe, zetBuitenBehandeling } from "@/lib/api";
import { perBlok, samenGekozen, termenZonderRegel, type TermRij } from "@/lib/begrippentabel";
import { begripNaam, isRegelbegripNaam, regelbegripVoorstel, type Regel } from "@/lib/regels";
import type { Dekking } from "@/lib/types";
import { useRegelKeten } from "@/lib/useRegel";
import { artefactOnderwerp } from "@/lib/vraagLex";
import { isRevisieConflict } from "@/lib/werkgebied";
import { elementPad } from "@/lib/werkgebiedPaden";

const NAAM_HINT = "Een regelbegrip heet “bepalen <uitvoer>”, zonder “van de”: bijvoorbeeld “bepalen termijnbedrag”.";

/** De tab *Markeringen* van de afleidingsregels (vraag gebruiker 17 en 18 dec 2026, in de vorm van de tab van het
 *  begrippenkader): de akkoord bevonden afleidingsregel-markeringen waarop nog geen regel rust (`termenZonderRegel`), per
 *  term, met dezelfde rijen en handelingen (`MarkeringTermen`, `TermHandelingen`). Handleiding 3b: een formulering die je
 *  als afleidingsregel classificeert, krijgt eerst een begrip dat aard en functie van de regel aangeeft ("bepalen
 *  <uitvoer>"), en daarna de regel met de begrippen als invoer en uitvoer. Dus per term:
 *  - *Regel maken*: het regelbegrip op de gekozen markeringen (duiding). Daarop stelt Lex de regel op (*Stel regels op*,
 *    de regels-agent herkent het regelbegrip dat de markering aanduidt); de jurist accordeert;
 *  - *Koppelen aan regel*: de markeringen als grondslag van een regel die er al is (*Eén regel per uitvoer*: een tweede
 *    formulering voor dezelfde uitvoer is een geval van die regel);
 *  - *Geen regel*: buiten behandeling, met een optionele reden (het terughalen staat bij Begrippen › Markeringen, onder
 *    *Geen begrip*).
 *  Vink je meer termen aan, dan maak je er met *Eén regel maken* één regelbegrip van. */
export function RegelMarkeringen({ werkgebiedId }: { werkgebiedId: string }) {
  const { regels, fout: regelFout, laad: laadRegels } = useRegelKeten(werkgebiedId);
  const [dekking, setDekking] = useState<Dekking | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [gekozen, setGekozen] = useState<ReadonlySet<string>>(() => new Set());
  const [gemeld, setGemeld] = useState<{ tekst: string; naarLex: boolean } | null>(null);
  const blok = useRef<HTMLElement>(null);
  const laad = useCallback(() => {
    setFout(null);
    haalDekking(werkgebiedId).then(setDekking, (e) => setFout(foutTekst(e, "De markeringen konden niet worden geladen.")));
  }, [werkgebiedId]);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { laad(); }, [laad]);
  const termen = useMemo(() => (dekking && regels ? termenZonderRegel(dekking, regels) : []), [dekking, regels]);
  const blokken = useMemo(() => perBlok(termen), [termen]);
  const doelen = useMemo(() => (regels ?? []).filter((r) => r.status !== "afgewezen" && r.status !== "vervangen")
    .map((r) => ({ id: r.id, naam: begripNaam(r, r.inhoud.regelbegrip_id) }))
    .sort((a, b) => a.naam.localeCompare(b.naam, "nl")), [regels]);

  if (fout || regelFout) {
    return <LaadStand wat="De lijst met markeringen" fout={fout ?? regelFout} onOpnieuw={() => { laad(); laadRegels(); }} />;
  }
  if (!dekking || !regels) return <LaadRegel>De afleidingsregels zonder regel worden geteld…</LaadRegel>;

  const klaar = (tekst: string, naarLex = false) => {
    setOpen(null);
    setGekozen(new Set());
    laad();
    laadRegels();
    setGemeld({ tekst, naarLex });
    blok.current?.focus();
  };
  const maakRegelbegrip = async (naam: string, ids: string[]) => {
    await maakBegrip(werkgebiedId, { inhoud: { naam }, element_ids: ids, rol: "duiding" });
    klaar(`Regelbegrip “${naam}” gemaakt. Laat Lex nu de regel opstellen; jij accordeert hem.`, true);
  };
  const naamStap = (begin: string, ids: string[], sluit: () => void) => (
    <TekstStap label="Naam van het regelbegrip" begin={begin} opslaanTekst="Regel maken" geldig={isRegelbegripNaam}
      hint={NAAM_HINT} onAnnuleer={sluit} onUitvoeren={(naam) => maakRegelbegrip(naam, ids)} />
  );
  const samen = samenGekozen(termen, gekozen);

  return (
    <section ref={blok} tabIndex={-1} className="space-y-4 outline-none" aria-label="Afleidingsregels zonder regel"
      data-regel-markeringen>
      <p className="text-sm text-ink-soft">
        Een formulering die als afleidingsregel is gemarkeerd, krijgt eerst een begrip dat zegt wat ze afleidt
        (“bepalen …”), en daarna de regel met de begrippen als invoer en uitvoer. Hier staan de akkoord bevonden
        markeringen waarop nog geen regel rust: maak er een regel van, koppel ze aan een regel die er al is, of vink meer
        termen aan voor één regel.
      </p>
      {gemeld && (
        <Melding type="bevestiging" compact data-regel-gemeld="">
          <span>{gemeld.tekst}</span>
          {gemeld.naarLex && (
            <span className="mt-2 block">
              <VraagLexKnop onderwerp={artefactOnderwerp(werkgebiedId, "regels")} tekst="Laat Lex de regel opstellen"
                naam="Laat Lex de regel opstellen" />
            </span>
          )}
        </Melding>
      )}
      {!dekking.volledig && (
        <Melding type="waarschuwing" compact>Niet elke bron kon worden gelezen; markeringen daaruit staan er niet bij.</Melding>
      )}
      {blokken.length === 0 && <Leeg kader>Op elke akkoord bevonden afleidingsregel rust een regel.</Leeg>}
      {gekozen.size > 1 && (
        <SamenMaken key={[...gekozen].sort((a, b) => a.localeCompare(b)).join("\u0000")} data-samen-een-regel
          aantalTermen={gekozen.size} aantalMarkeringen={samen.elementIds.length} knop="Eén regel maken"
          onWis={() => setGekozen(new Set())} stap={(sluit) => naamStap(regelbegripVoorstel(samen.naam), samen.elementIds, sluit)} />
      )}
      <MarkeringTermen blokken={blokken} rij={(r) => {
        const uit = open === r.sleutel;
        return (
          <TermRegel key={r.sleutel} rij={r}
            uitklap={{ open: uit, onWissel: () => setOpen(uit ? null : r.sleutel), label: `${r.naam}: markeringen en handelingen` }}
            vink={{ aan: gekozen.has(r.sleutel), label: `Kies de term “${r.naam}” voor één regel`, onZet: () => setGekozen((g) => {
              const n = new Set(g);
              if (n.has(r.sleutel)) n.delete(r.sleutel); else n.add(r.sleutel);
              return n;
            }) }}
            onder={uit ? <RegelHandelingen werkgebiedId={werkgebiedId} rij={r} doelen={doelen} naamStap={naamStap}
              onKlaar={klaar} /> : undefined} />
        );
      }} />
    </section>
  );
}

function RegelHandelingen({ werkgebiedId, rij: r, doelen, naamStap, onKlaar }: {
  werkgebiedId: string;
  rij: TermRij;
  doelen: readonly { id: string; naam: string }[];
  naamStap: (begin: string, ids: string[], sluit: () => void) => React.ReactNode;
  onKlaar: (tekst: string) => void;
}) {
  return (
    <TermHandelingen rij={r} href={(e) => elementPad(e, werkgebiedId)} handelingen={[
      { naam: "maken", knop: "Regel maken", primair: true, stap: ({ ids, sluit }) => naamStap(regelbegripVoorstel(r.naam), ids, sluit) },
      { naam: "koppelen", knop: "Koppelen aan regel", kan: doelen.length > 0, stap: ({ ids, sluit }) => (
        <KeuzeStap label="Regel" leeg="Kies een regel…" opties={doelen} opslaanTekst="Koppelen" onAnnuleer={sluit}
          onUitvoeren={async (regelId, naam) => {
            await koppelAanRegel(werkgebiedId, regelId, ids);
            onKlaar(`Gekoppeld aan de regel “${naam}”.`);
          }} />
      ) },
      { naam: "geen", knop: "Geen regel", stap: ({ ids, sluit }) => (
        <TekstStap label="Reden voor geen regel" placeholder="Waarom deze markering geen regel nodig heeft (optioneel)"
          max={2000} verplicht={false} opslaanTekst="Geen regel" onAnnuleer={sluit}
          onUitvoeren={async (reden) => {
            await zetBuitenBehandeling(werkgebiedId, { element_ids: ids, reden });
            onKlaar(`“${r.naam}” heeft geen regel. Terughalen kan bij Begrippen › Markeringen, onder Geen begrip.`);
          }} />
      ) },
    ]} />
  );
}

/** De markeringen als grondslag van een regel, met de revisie van nu; één keer opnieuw als iemand de regel intussen
 *  wijzigde (zoals `koppelAan` bij een begrip). */
async function koppelAanRegel(werkgebiedId: string, regelId: string, ids: string[]): Promise<Regel> {
  for (let poging = 0; ; poging++) {
    const huidig = await haalRegel(werkgebiedId, regelId);
    try {
      return await voegRegelDragersToe(werkgebiedId, regelId, huidig.revisie,
        ids.map((element_id) => ({ element_id, rol: "grondslag" as const })));
    } catch (e) {
      if (poging > 0 || !isRevisieConflict(e)) throw e;
    }
  }
}
