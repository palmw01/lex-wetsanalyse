"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { useBijTerugkomst } from "@/lib/useBijTerugkomst";
import { haalGroepenTelling, haalKandidaten, haalWerkvoorraad, lijstBegrippen, lijstGesprekken, lijstOpenPunten, lijstRegels } from "@/lib/api";
import type { OpenPunt } from "@/lib/openPunten";
import type { Regel } from "@/lib/regels";
import type { BegripSamenvatting, BronKandidaat, GesprekSamenvatting, Werkgebied } from "@/lib/types";
import { isWerkvoorraad, type Werkvoorraad } from "@/lib/werkgebiedPaden";

export interface WerkgebiedStand {
  /** De eigen gesprekken in dit werkgebied (gesprekken zijn per gebruiker). */
  gesprekken: GesprekSamenvatting[] | null;
  begrippen: BegripSamenvatting[] | null;
  /** Hoeveel termen nog in *Te doen* staan (open groepen van Lex): zonder telt het overzicht alleen de begrippen en
   *  zegt het "alle geaccordeerd" terwijl er nog werk ligt (review Termijnen, 15 dec 2026). */
  teDoen: number | null;
  kandidaten: BronKandidaat[] | null;
  /** De afleidingsregels (ADR-018): voor de artefactkaart en *Afgeleid door* op de begripskaart. */
  regels: Regel[] | null;
  /** De open punten van het werkgebied (G1): voor de artefactkaart *Open punten*. */
  openPunten: OpenPunt[] | null;
  /** Vraagt de graaf; komt later binnen, en kan ontbreken. */
  werkvoorraad: Werkvoorraad | null;
}

/** Wat de overzichtsteksten van een werkgebied nodig hebben, naast het werkgebied zelf (spoor G2). Elk
 *  onderdeel laadt los en faalt stil: een teller of kaart zonder data toont geen getal in plaats van een
 *  verzonnen nul. Opnieuw bij elke revisie en bij elke navigatie binnen het werkgebied (een begrip accorderen
 *  verandert de revisie van het werkgebied niet, en deze laag blijft bij een tabwissel staan); de werkvoorraad,
 *  die de graaf vraagt, alleen als de bronnen veranderen. Alles opnieuw als de gebruiker terugkomt
 *  (`useBijTerugkomst`): een app op het beginscherm wordt niet herladen. */
export function useWerkgebiedStand(wg: Werkgebied, delen: { werkvoorraad?: boolean } = {}): WerkgebiedStand {
  const [gesprekken, setGesprekken] = useState<GesprekSamenvatting[] | null>(null);
  const [begrippen, setBegrippen] = useState<BegripSamenvatting[] | null>(null);
  const [teDoen, setTeDoen] = useState<number | null>(null);
  const [kandidaten, setKandidaten] = useState<BronKandidaat[] | null>(null);
  const [regels, setRegels] = useState<Regel[] | null>(null);
  const [openPunten, setOpenPunten] = useState<OpenPunt[] | null>(null);
  const [werkvoorraad, setWerkvoorraad] = useState<Werkvoorraad | null>(null);
  const bronnen = wg.bronnen.map((b) => `${b.id}:${b.rol}`).join("|");
  const pad = usePathname();
  const [terugkomst, setTerugkomst] = useState(0);
  useBijTerugkomst(() => setTerugkomst((n) => n + 1));

  useEffect(() => {
    let levend = true;
    lijstGesprekken({ werkgebiedId: wg.id, gearchiveerd: false })
      .then((g) => levend && setGesprekken(g)).catch(() => levend && setGesprekken(null));
    lijstBegrippen(wg.id).then((b) => levend && setBegrippen(b.begrippen)).catch(() => levend && setBegrippen(null));
    haalGroepenTelling(wg.id).then((t) => levend && setTeDoen(t.open)).catch(() => levend && setTeDoen(null));
    haalKandidaten(wg.id).then((k) => levend && setKandidaten(k.kandidaten)).catch(() => levend && setKandidaten(null));
    lijstRegels(wg.id).then((r) => levend && setRegels(r)).catch(() => levend && setRegels(null));
    lijstOpenPunten(wg.id).then((p) => levend && setOpenPunten(p)).catch(() => levend && setOpenPunten(null));
    return () => { levend = false; };
  }, [wg.id, wg.revisie, pad, terugkomst]);

  const metWerkvoorraad = delen.werkvoorraad ?? true;
  useEffect(() => {
    if (!metWerkvoorraad || !bronnen) return;
    let levend = true;
    haalWerkvoorraad(wg.id)
      .then((w) => levend && setWerkvoorraad(isWerkvoorraad(w) ? w : null))
      .catch(() => levend && setWerkvoorraad(null));
    return () => { levend = false; };
  }, [wg.id, bronnen, metWerkvoorraad, terugkomst]);

  return { gesprekken, begrippen, teDoen, kandidaten, regels, openPunten, werkvoorraad: bronnen ? werkvoorraad : null };
}
