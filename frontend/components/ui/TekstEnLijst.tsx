"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import { Scheiding } from "@/components/ui/Scheiding";
import { leesOpslag, schrijfOpslag } from "@/lib/opslag";
import {
  AANDEEL_MAX, AANDEEL_MIN, AANDEEL_STANDAARD, ONDER_MAX, ONDER_MIN, ONDER_STANDAARD, OPSLAG_AANDEEL, OPSLAG_ONDER,
  aandeelNaToets, aandeelUitPositie, leesAandeel, leesOnder, onderNaToets, onderUitPositie,
} from "@/lib/tekstEnLijst";

/** Een wettekst met de lijst die erover gaat, elk met een eigen scroll (de annotatie: de tekst met de markeringen, en de
 *  kaartjes). Smal onder elkaar, breed genoeg naast elkaar: links de tekst over de volle hoogte, rechts de lijst, met een
 *  versleepbare scheiding ertussen (`Scheiding`; de verdeling bewaart de browser). Wat "breed genoeg" is, beslist een
 *  containerquery op dit blok zelf (`lib/tekstEnLijst.ts`, de CSS in `app/globals.css`), niet de schermbreedte of de
 *  stand van het paneel. Zo krijgt een vergroot paneel, een breed gesleept paneel en een pagina twee kolommen, en een
 *  smal paneel niet.
 *
 *  De koppeling tussen tekst en lijst (een markering kiezen licht het kaartje uit, en andersom) blijft werken: elk
 *  scrollt in zijn eigen kolom naar wat gekozen is (`WettekstBlok`, `ReviewQueue`). */
export function TekstEnLijst({ tekst, onderTekst, lijst, standaard = AANDEEL_STANDAARD, opslag = OPSLAG_AANDEEL,
  label = "Verdeling tussen tekst en lijst", smal = "verdeeld" }: {
  /** Links (breed) of bovenin (smal). */
  tekst: ReactNode;
  /** Onder de tekst, in dezelfde kolom maar met een eigen scroll (de annotatie: *Over deze bepaling*; melding gebruiker
   *  17 dec 2026): de tekst en de informatie zijn twee vensters, niet één scroll. */
  onderTekst?: ReactNode;
  /** Rechts (breed) of eronder (smal). */
  lijst: ReactNode;
  /** Het deel voor links, standaard (procent, binnen `AANDEEL_MIN`–`AANDEEL_MAX`). Het diagram van 2c krijgt meer dan een
   *  wettekst: een tekening wordt bij een smalle kolom onleesbaar klein. */
  standaard?: number;
  /** Waar de browser de eigen verdeling bewaart: een plek met een andere standaard heeft haar eigen voorkeur. */
  opslag?: string;
  /** Hoe de scheiding heet voor een schermlezer. */
  label?: string;
  /** Smal: `verdeeld` (twee vensters, de tekst hoogstens 45%) of `doorlopend` (één scroll, elk deel zo hoog als zijn
   *  inhoud; voor een tekening met een korte lijst eronder). */
  smal?: "verdeeld" | "doorlopend";
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [aandeel, setAandeel] = useState(standaard);
  // Pas na het mounten: de server kent geen opslag.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setAandeel(leesOpslag(opslag, leesAandeel) ?? standaard);
  }, [opslag, standaard]);
  const zet = (a: number) => {
    setAandeel(a);
    schrijfOpslag(opslag, a === standaard ? undefined : a);
  };
  // Het venster onder de tekst: zijn deel van de hoogte van de kolom, net zo te verslepen en bewaard.
  const kolom = useRef<HTMLDivElement>(null);
  const [onder, setOnder] = useState(ONDER_STANDAARD);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOnder(leesOpslag(OPSLAG_ONDER, leesOnder) ?? ONDER_STANDAARD);
  }, []);
  const zetOnder = (a: number) => {
    setOnder(a);
    schrijfOpslag(OPSLAG_ONDER, a === ONDER_STANDAARD ? undefined : a);
  };
  const onderUit = (y: number) => {
    const r = kolom.current?.getBoundingClientRect();
    return r ? onderUitPositie(y, r.top, r.height) : onder;
  };
  const uitPositie = (x: number) => {
    const r = ref.current?.getBoundingClientRect();
    return r ? aandeelUitPositie(x, r.left, r.width) : aandeel;
  };

  return (
    <div className="tekst-en-lijst-schil">
      <div ref={ref} className="tekst-en-lijst" data-tekst-en-lijst data-smal={smal} style={{ "--tekst-aandeel": `${aandeel}%` } as React.CSSProperties}>
        {onderTekst ? (
          <div ref={kolom} data-tekst-kolom data-gedeeld style={{ "--onder-aandeel": `${onder}%` } as React.CSSProperties}>
            <div data-tekst-scroll>{tekst}</div>
            <Scheiding richting="horizontaal" label="Verdeling tussen tekst en informatie" waarde={onder} min={ONDER_MIN}
              max={ONDER_MAX} data-onder-scheiding onSleep={(y) => setOnder(onderUit(y))} onLos={(y) => zetOnder(onderUit(y))} onAfbreek={setOnder}
              onToets={(toets) => {
                const nieuw = onderNaToets(onder, toets);
                if (nieuw === null) return false;
                zetOnder(nieuw);
                return true;
              }}
              onStandaard={() => zetOnder(ONDER_STANDAARD)} />
            <div data-onder-tekst>{onderTekst}</div>
          </div>
        ) : <div data-tekst-kolom>{tekst}</div>}
        {/* Alleen naast elkaar te zien (de CSS); onder elkaar is er niets te verdelen. */}
        <Scheiding label={label} waarde={aandeel} min={AANDEEL_MIN} max={AANDEEL_MAX}
          data-tekst-scheiding onSleep={(x) => setAandeel(uitPositie(x))} onLos={(x) => zet(uitPositie(x))} onAfbreek={setAandeel}
          onToets={(toets) => {
            const nieuw = aandeelNaToets(aandeel, toets);
            if (nieuw === null) return false;
            zet(nieuw);
            return true;
          }}
          onStandaard={() => zet(standaard)} />
        <div data-lijst-kolom>{lijst}</div>
      </div>
    </div>
  );
}
