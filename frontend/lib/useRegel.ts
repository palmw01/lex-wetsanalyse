"use client";

import { useCallback, useEffect, useState } from "react";

import {
  foutTekst, haalRegel, haalRegelKaartVoorstellen, haalRegelKeten, lijstBegrippen, lijstRegels, neemRegelKaartVoorstelOver,
  wijsRegelKaartVoorstelAf, wijzigRegel,
} from "@/lib/api";
import { verouderdUit, type Verouderd } from "@/lib/kaartVoorstel";
import { verouderdTekst } from "@/lib/regelKaartVoorstel";
import { begrippenVan, termKeuzes, type Regel, type RegelInhoudDeel, type RegelKeten, type TermKeuze } from "@/lib/regels";
import type { BegripSamenvatting, RegelKaartVoorstel, RegelKaartVoorstellenAntwoord } from "@/lib/types";
import { isRevisieConflict } from "@/lib/werkgebied";

export type RegelMelding = { type: "bevestiging" | "waarschuwing"; tekst: string } | null;

/** De keuzes van de terminvoer: de begrippen van het werkgebied, aangevuld met die de regel zelf noemt (de namen van de
 *  termen, ook als de lijst er nog niet is). */
export function regelKeuzes(regel: Regel, begrippen: BegripSamenvatting[]): TermKeuze[] {
  const keuzes = termKeuzes(begrippen);
  const bekend = new Set(keuzes.flatMap((k) => (k.soort === "begrip" ? [k.begrip_id] : [])));
  for (const [id, b] of begrippenVan(regel)) {
    if (!bekend.has(id)) keuzes.push({ soort: "begrip", begrip_id: id, naam: b.naam });
  }
  return keuzes;
}

/** Eén afleidingsregel, zoals de pagina en het paneel hem delen (de vorm van `useBegrip`). Alle mutaties lopen via
 *  `muteer`, met de revisie in beeld: een 412 laadt de nieuwste stand en zegt dat, de handeling wordt niet stil
 *  opnieuw uitgevoerd. Een opname (een oude versie) laadt niets en muteert niets. Daarnaast de begrippen van het
 *  werkgebied (de keuzes van de terminvoer en de kenmerken), de keten (opvolgers, open punten) en de voorstellen van Lex
 *  per blok (bijlage B); die drie falen stil. Na *Overnemen* staat de nieuwe regel meteen in beeld. */
export function useRegel({ werkgebiedId, regelId, opname }: { werkgebiedId: string; regelId: string; opname?: Regel }) {
  const [regel, setRegel] = useState<Regel | null>(opname ?? null);
  const [fout, setFout] = useState<string | null>(null);
  const [melding, setMelding] = useState<RegelMelding>(null);
  const [bezig, setBezig] = useState(false);
  const [lading, setLading] = useState(0);
  const [begrippen, setBegrippen] = useState<BegripSamenvatting[]>([]);
  const [keten, setKeten] = useState<RegelKeten | null>(null);
  const [lex, setLex] = useState<RegelKaartVoorstellenAntwoord | null>(null);
  const [verouderd, setVerouderd] = useState<Verouderd | null>(null);

  useEffect(() => {
    if (opname) return;
    let levend = true;
    lijstBegrippen(werkgebiedId).then((l) => levend && setBegrippen(l.begrippen)).catch(() => undefined);
    haalRegelKeten(werkgebiedId).then((k) => levend && setKeten(k)).catch(() => undefined);
    return () => { levend = false; };
  }, [werkgebiedId, opname, lading]);

  useEffect(() => {
    if (opname) return;
    let levend = true;
    haalRegel(werkgebiedId, regelId)
      .then((r) => { if (levend) { setRegel(r); setFout(null); } })
      .catch((e) => levend && setFout(foutTekst(e, "De afleidingsregel kon niet worden geladen.")));
    return () => { levend = false; };
  }, [werkgebiedId, regelId, opname, lading]);

  const laad = useCallback(() => setLading((n) => n + 1), []);

  // Per revisie: een eigen wijziging kan een open voorstel verouderd maken, en een overgenomen voorstel is niet meer open.
  const revisie = regel?.revisie;
  const laadLex = useCallback(async () => {
    try { setLex(await haalRegelKaartVoorstellen(werkgebiedId, regelId)); } catch { /* zonder voorstellen werkt de rest gewoon */ }
  }, [werkgebiedId, regelId]);
  useEffect(() => {
    if (opname || revisie === undefined) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void laadLex();
  }, [opname, revisie, laadLex, lading]);

  const muteer = useCallback(async (actie: (revisie: number) => Promise<Regel | void>, gelukt?: string,
    opFout?: (e: unknown) => boolean): Promise<boolean> => {
    if (!regel || opname) return false;
    setMelding(null);
    setBezig(true);
    try {
      // Zonder nieuwe stand (verwijderen) blijft de regel in beeld tot de pagina wegnavigeert.
      const nu = await actie(regel.revisie);
      if (nu) setRegel(nu);
      if (gelukt) setMelding({ type: "bevestiging", tekst: gelukt });
      return true;
    } catch (e) {
      if (isRevisieConflict(e)) {
        laad();
        setMelding({ type: "waarschuwing", tekst: "Iemand anders wijzigde deze regel net. De nieuwste stand staat nu in beeld; kijk of je besluit nog nodig is." });
      } else if (!opFout?.(e)) setMelding({ type: "waarschuwing", tekst: foutTekst(e) });
      return false;
    } finally {
      setBezig(false);
    }
  }, [regel, opname, laad]);

  /** Eén blok bewaren: alleen de meegestuurde delen van de inhoud, en desgewenst de naam van het regelbegrip. */
  const wijzig = useCallback((inhoud: RegelInhoudDeel, naam?: string) =>
    muteer((r) => wijzigRegel(werkgebiedId, regelId, r, { inhoud, ...(naam !== undefined ? { naam } : {}) }), "Opgeslagen."),
  [muteer, werkgebiedId, regelId]);

  /** Een voorstel van Lex overnemen. Een 409 `voorstel_verouderd` zet toen, nu en voorstel naast elkaar op de kaart; een
   *  antwoord zonder regel laadt hem opnieuw. */
  const overnemen = useCallback(async (v: RegelKaartVoorstel, extra: { aanpassing?: string; nu_gezien?: string }) => {
    const keuzes = regel ? regelKeuzes(regel, begrippen) : [];
    const gelukt = await muteer(async (r) => {
      const nu = await neemRegelKaartVoorstelOver(werkgebiedId, regelId, v.id, r, extra);
      if (!nu) laad();
      return nu ?? undefined;
    }, "Overgenomen van Lex; dat is een nieuwe revisie.", (e) => {
      const oud = verouderdUit(e, v.id, (x) => verouderdTekst(v.blok, x, keuzes));
      if (oud) setVerouderd(oud);
      return !!oud;
    });
    if (gelukt) setVerouderd(null);
    await laadLex();
    return gelukt;
  }, [regel, begrippen, muteer, werkgebiedId, regelId, laad, laadLex]);

  const afwijzen = useCallback(async (v: RegelKaartVoorstel, reden: string) => {
    try {
      await wijsRegelKaartVoorstelAf(werkgebiedId, regelId, v.id, reden);
      await laadLex();
      return true;
    } catch (e) {
      setMelding({ type: "waarschuwing", tekst: foutTekst(e, "Afwijzen is niet gelukt.") });
      return false;
    }
  }, [werkgebiedId, regelId, laadLex]);

  return { regel, fout, melding, bezig, laad, muteer, wijzig, begrippen, keten, alleenLezen: !!opname,
    lex, voorstellen: lex?.voorstellen ?? [], verouderd, overnemen, afwijzen };
}

export type RegelStand = ReturnType<typeof useRegel>;

/** De regels van een werkgebied met hun keten (`regels/hierarchie`). Beide laden los: zonder keten staat de lijst er in
 *  de volgorde van aanmaken. */
export function useRegelKeten(werkgebiedId: string, opname?: { regels: Regel[]; keten: RegelKeten | null }) {
  const [regels, setRegels] = useState<Regel[] | null>(opname?.regels ?? null);
  const [keten, setKeten] = useState<RegelKeten | null>(opname?.keten ?? null);
  const [fout, setFout] = useState<string | null>(null);
  const [lading, setLading] = useState(0);

  useEffect(() => {
    if (opname) return;
    let levend = true;
    lijstRegels(werkgebiedId).then((r) => { if (levend) { setRegels(r); setFout(null); } })
      .catch((e) => levend && setFout(foutTekst(e, "De afleidingsregels konden niet worden geladen.")));
    haalRegelKeten(werkgebiedId).then((k) => levend && setKeten(k)).catch(() => levend && setKeten(null));
    return () => { levend = false; };
  }, [werkgebiedId, opname, lading]);

  return { regels, keten, fout, laad: useCallback(() => setLading((n) => n + 1), []) };
}
