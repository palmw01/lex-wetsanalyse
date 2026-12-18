"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { BegripOverzichtKaart } from "@/components/begrippen/BegripOverzichtKaart";
import { Button } from "@/components/ui/Button";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { Melding } from "@/components/ui/Melding";
import { OverzichtBalk } from "@/components/ui/OverzichtBalk";
import { OverzichtRaster, OverzichtSkelet } from "@/components/ui/Pagina";
import { Uitklap } from "@/components/ui/Uitklap";
import {
  TwijfelKaart, TermVoorstelKaart, losseTwijfels, openTermen, rondeMelding, useBegripVoorstellen,
} from "@/components/werkgebieden/BegripVoorstellen";
import { GeneriekGebruiken } from "@/components/werkgebieden/GeneriekGebruiken";
import { NogZonderBegrip } from "@/components/werkgebieden/NogZonderBegrip";
import { foutTekst, haalHerbeoordelingen, lijstBegrippen, verwijderBegrip } from "@/lib/api";
import {
  KADER_KEUZES, filterKader, kaderBegrippen, kaderTellers, voorstelZichtbaar, type KaderBegrip,
  type KaderFilter,
} from "@/lib/begripKader";
import { teDoenVooraan } from "@/lib/status";
import type { BegrippenLijst, Herbeoordelingen } from "@/lib/types";
import { metSpoor } from "@/lib/uiSpoor";
import { isRevisieConflict } from "@/lib/werkgebied";

/** Hoe lang het kader wacht op de voorstellen en de herbeoordeling voordat de begrippen er toch staan: een haperende bron
 *  mag de lijst niet verbergen. Alleen wat daarna nog binnenkomt, komt erbij. */
const GEDULD_MS = 2500;

/** Het begrippenkader van een werkgebied, in twee delen (16 dec 2026, vraag gebruiker):
 *
 *  - **Begrippen**: de kaartjes van het begrippenoverzicht (`BegripOverzichtKaart` in `OverzichtRaster`), met dezelfde
 *    balk (`OverzichtBalk`). *Te doen* is een status: een voorstel van Lex (een term) en een begrip om te herbeoordelen
 *    zijn kaartjes met een geel label, vooraan, en de chip *Te doen* toont alleen die; een losse twijfelvraag van Lex
 *    ook, en die beantwoord je op het kaartje. Over de ronde van Lex zegt het kader alleen iets als ze de voorstellen
 *    onvolledig maakt (verouderd of mislukt), boven het raster; het verslag van de ronde staat naast het gesprek.
 *  - **Markeringen**: wat nog geen begrip heeft, per JAS-klasse (`NogZonderBegrip`); daar maak je een nieuw begrip.
 *
 *  Een kaartje opent de pagina van het begrip of de term; daar lees en besluit je. */
export function BegrippenKader({ id, deel = "lijst", voor }: {
  id: string;
  deel?: "lijst" | "markeringen" | "samenhang";
  /** Op de pagina Markeringen: passages toevoegen aan dit begrip. */
  voor?: string | null;
}) {
  const [lijst, setLijst] = useState<BegrippenLijst | null>(null);
  // Herbeoordelen (fase F1) vraagt de bronboom en is dus trager dan de lijst; faalt stil, de lijst staat er gewoon.
  const [herbeoordeling, setHerbeoordeling] = useState<Herbeoordelingen | null>(null);
  const [herbeoordelingKlaar, setHerbeoordelingKlaar] = useState(false);
  const [voorstellenKlaar, setVoorstellenKlaar] = useState(false);
  const [geduldOp, setGeduldOp] = useState(false);
  /** Het laden van de lijst faalde: een `LaadStand`, die opnieuw laden aanbiedt. */
  const [fout, setFout] = useState<string | null>(null);
  /** Een verwijdering faalde: een melding boven de lijst, die verder gewoon staat. */
  const [verwijderFout, setVerwijderFout] = useState<string | null>(null);
  const [zoek, setZoek] = useState("");
  const [filter, setFilter] = useState<KaderFilter>("alle");
  const [gebruiken, setGebruiken] = useState(false);
  const opMarkeringen = deel === "markeringen";

  const laad = useCallback(async () => {
    if (!opMarkeringen) {
      void haalHerbeoordelingen(id).then(setHerbeoordeling, () => setHerbeoordeling(null))
        .finally(() => setHerbeoordelingKlaar(true));
    }
    try {
      setLijst(await lijstBegrippen(id));
      setFout(null);
    } catch (e) {
      setFout(foutTekst(e, "De begrippen konden niet worden geladen."));
    }
  }, [id, opMarkeringen]);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laad();
    const klok = setTimeout(() => setGeduldOp(true), GEDULD_MS);
    return () => clearTimeout(klok);
  }, [laad]);
  const voorstellenGeladen = useCallback(() => setVoorstellenKlaar(true), []);
  const voorstellen = useBegripVoorstellen(id, opMarkeringen ? GEEN_VOORSTELLEN : undefined, voorstellenGeladen);

  const begrippen = useMemo(() => lijst?.begrippen ?? [], [lijst]);
  const kaarten = useMemo(() => kaderBegrippen(begrippen, herbeoordeling, id, ""), [begrippen, herbeoordeling, id]);
  const termen = useMemo(() => openTermen(voorstellen.data), [voorstellen.data]);
  const twijfels = useMemo(() => losseTwijfels(voorstellen.data), [voorstellen.data]);

  if (opMarkeringen) {
    return (
      <div className="space-y-5" data-begrippen-kader data-kader-deel="markeringen">
        {fout && <LaadStand wat="Het begrippenkader" fout={fout} onOpnieuw={() => void laad()} />}
        {/* Geen begrip zonder annotatie (19 nov 2026): een nieuw begrip ontstaat alleen uit markeringen. */}
        {!voor && (
          <p className="text-sm text-ink-soft" data-nieuw-begrip-uitleg>
            Een begrip rust altijd op gemarkeerde passages. Hier staan de akkoord bevonden markeringen die nog geen begrip
            hebben, per soort: kies een term, of vink meer termen aan en maak er één begrip van.
          </p>
        )}
        <NogZonderBegrip id={id} begrippen={begrippen} onGewijzigd={() => void laad()} voor={voor} />
      </div>
    );
  }

  const gereed = geduldOp || ((lijst !== null || fout !== null) && herbeoordelingKlaar && voorstellenKlaar);
  // Tellers pas als de lijst er is: na het geduld zonder lijst zei de chip anders "Alle 0" naast een skelet.
  const tellersGereed = gereed && lijst !== null;
  const tellers = kaderTellers(kaarten.filter((k) => !k.begrip.regelbegrip), termen.length + twijfels.length);
  const getoond = filterKader(kaarten, filter, zoek);
  const gewoon = getoond.filter((k) => !k.begrip.regelbegrip);
  const regelbegrippen = getoond.filter((k) => k.begrip.regelbegrip);
  const termKaarten = termen.filter((t) => voorstelZichtbaar(filter, t.naam, zoek));
  const twijfelKaarten = twijfels.filter((v) => voorstelZichtbaar(filter, [v.van, v.naar].map((p) =>
    voorstellen.data?.passages[p]?.tekst ?? "").join(" "), zoek));
  const melding = rondeMelding(voorstellen);
  // Te doen vooraan: de voorstellen van Lex, dan de begrippen om te herbeoordelen, dan de rest.
  const volgorde = teDoenVooraan(gewoon, (k) => k.stand);

  /** Echt wissen, zoals in het overzicht: het kaartje gaat meteen weg en komt bij een fout terug – alleen dát kaartje,
   *  zodat een tweede verwijdering die wel lukte niet terugkomt. Na een 412 laadt de lijst opnieuw: anders botst elke
   *  volgende poging met dezelfde oude revisie. */
  async function verwijder(k: KaderBegrip) {
    const weg = k.begrip;
    setLijst((l) => l && { ...l, begrippen: l.begrippen.filter((b) => b.id !== weg.id) });
    setVerwijderFout(null);
    try {
      await metSpoor("begrip_verwijderen", () => verwijderBegrip(id, weg.id, weg.revisie));
    } catch (e) {
      if (isRevisieConflict(e)) {
        setVerwijderFout("Iemand anders wijzigde dit begrip net. De nieuwste stand staat nu in beeld; verwijder het opnieuw als dat nog nodig is.");
        await laad();
        return;
      }
      setLijst((l) => l && (l.begrippen.some((b) => b.id === weg.id) ? l : {
        ...l, begrippen: [...l.begrippen, weg].sort((a, b) => begrippen.indexOf(a) - begrippen.indexOf(b)) }));
      setVerwijderFout(foutTekst(e, "Het begrip is niet verwijderd."));
    }
  }

  const kaart = (k: KaderBegrip) => (
    <BegripOverzichtKaart key={k.begrip.id} b={k.rij} aandacht={k.aandacht}
      inKader={{ passages: k.begrip.aantal_koppelingen }}
      // Een generiek begrip hoort niet bij dit werkgebied alleen: verwijderen doe je in het overzicht van de begrippen.
      onVerwijder={k.begrip.kader === "generiek" ? undefined : () => verwijder(k)} />
  );

  return (
    <div className="space-y-5" data-begrippen-kader aria-busy={!gereed}>
      {fout && <LaadStand wat="Het begrippenkader" fout={fout} onOpnieuw={() => void laad()} />}
      {verwijderFout && <Melding type="fout" compact>{verwijderFout}</Melding>}
      <OverzichtBalk<KaderFilter>
        filters={KADER_KEUZES.map((f) => ({ ...f, aantal: tellersGereed ? tellers[f.waarde] : undefined }))}
        gekozen={filter}
        onKies={setFilter}
        filterLabel="Status"
        extra={(lijst?.generiek_te_gebruiken ?? 0) > 0 ? (
          // Alleen als er een generiek begrip is om te gebruiken (vraag gebruiker 17 dec 2026).
          <Button size="sm" variant="secondary" className="w-full sm:w-auto" onClick={() => setGebruiken(true)}>
            Generiek begrip gebruiken
          </Button>
        ) : undefined}
        zoekterm={zoek}
        onZoek={setZoek}
        zoekLabel="Begrippen doorzoeken"
        placeholder="Zoek op naam, term of definitie"
      />
      {herbeoordeling && !herbeoordeling.volledig && herbeoordeling.begrippen.length > 0 && (
        <p className="text-xs text-muted">Niet elke bron kon worden opgehaald; wat daar veranderde staat er niet bij.</p>
      )}
      {voorstellen.fout && <Melding type="fout" compact>{voorstellen.fout}</Melding>}
      {gereed && melding && <Melding type="waarschuwing" compact data-ronde-melding="">{melding}</Melding>}

      {!gereed || lijst === null ? (
        !fout && <OverzichtSkelet aantal={4} />
      ) : termKaarten.length + twijfelKaarten.length + volgorde.length === 0 ? (
        <Leeg kader>
          {begrippen.length || termen.length
            ? filter === "te_doen" ? "Niets te doen: alle voorstellen zijn beoordeeld." : "Geen begrippen bij deze keuze."
            : "Nog geen begrippen. Maak er een op de tab Markeringen, of vraag Lex in het gesprek om begrippen voor te stellen."}
        </Leeg>
      ) : (
        <OverzichtRaster data-testid="begrippenkader">
          {termKaarten.map((t) => <TermVoorstelKaart key={t.sleutel} id={id} t={t} />)}
          {twijfelKaarten.map((v) => <TwijfelKaart key={v.kandidaat_id} id={id} vraag={v} stand={voorstellen} />)}
          {volgorde.map(kaart)}
        </OverzichtRaster>
      )}

      {/* V11: een begrip dat een afleidingsregel benoemt ("bepalen …"), staat bij de regels, niet tussen de begrippen. */}
      {gereed && regelbegrippen.length > 0 && (
        <Uitklap vorm="sectie" samenvatting={`Regelbegrippen (${regelbegrippen.length})`} data-regelbegrippen="">
          <p className="mb-2 mt-1 text-xs text-muted">Het begrip van een regel staat bij de regel; je opent het hier of op de regelkaart.</p>
          <OverzichtRaster>{regelbegrippen.map(kaart)}</OverzichtRaster>
        </Uitklap>
      )}

      {gebruiken && <GeneriekGebruiken id={id} gebruikt={begrippen} onSluit={() => setGebruiken(false)} />}
    </div>
  );
}

/** Op de tab Markeringen zijn de voorstellen niet nodig: een opname laadt niets. */
const GEEN_VOORSTELLEN = { run: null, groepen: [], passages: {} };
