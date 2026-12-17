"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import { useCallback, useEffect, useState } from "react";

import { StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { MeerMenu, MenuVerwijder } from "@/components/ui/MeerMenu";
import { PaginaKop } from "@/components/ui/Pagina";
import { Skeleton } from "@/components/ui/Skeleton";
import { WerkgebiedSchil } from "@/components/werkgebieden/WerkgebiedSchil";
import { LinkButton } from "@/components/ui/Button";
import { LooptAchter } from "@/components/aanpassingen/ConceptAchter";
import { ConceptEditor } from "@/components/aanpassingen/ConceptEditor";
import { ConceptLabels } from "@/components/aanpassingen/Concepten";
import { VersieWeergave, VersiesKaart } from "@/components/aanpassingen/ConceptVersies";
import { aanpassingPad } from "@/lib/aanpassingen";
import { foutTekst, haalConcept, haalConceptVersie, haalImageOnderdeel, haalWerkplaatsStand, isApiError, trekConceptIn } from "@/lib/api";
import {
  WERKPLAATS_SOORT_LABEL, achterPad, basisVersie, conceptPad, versieKeuze, type Bestanden, type ImageOnderdeel, type WerkplaatsOnderdeel, type WerkplaatsStand,
  type WerkplaatsVersie,
} from "@/lib/werkplaats";

/** Eén concept uit de werkplaats (ADR-016 §B7): de bestanden van de laatste versie en wat de controle ervan vond.
 *  Een concept is een artefact: je leest het hier, de eigenaar bewerkt het hier (`ConceptEditor`) en trekt het hier in.
 *  Niets op deze pagina start Lex. Het gekozen bestand staat in de URL. */
export function ConceptPagina({ id }: { id: string }) {
  const { data: sessie } = useSession();
  const [stand, setStand] = useState<WerkplaatsStand | null>(null);
  const [o, setO] = useState<WerkplaatsOnderdeel | null>(null);
  const [versie, setVersie] = useState<WerkplaatsVersie | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [melding, setMelding] = useState<string | null>(null);
  // Na een nieuwe versie of intrekken: opnieuw lezen.
  const [lading, setLading] = useState(0);
  // De bestanden van een eerdere versie, teruggezet als wijziging op de laatste (*Zet terug als concept*).
  const [klaargezet, setKlaargezet] = useState<{ bestanden: Bestanden; van: number | "draait" } | null>(null);
  // Loopt het concept achter, dan hoort de versie die nu draait erbij: om te vergelijken, en als nieuwe basis bij opslaan.
  const [draait, setDraait] = useState<ImageOnderdeel | null>(null);
  const herlaad = useCallback(() => { setKlaargezet(null); setLading((n) => n + 1); }, []);
  // Een eerdere versie om te lezen, en de versie waarmee ze vergeleken wordt: uit de URL.
  const router = useRouter();
  const pad = usePathname();
  const zoekParams = useSearchParams();
  const { nummers, keuze, gelezen, bekeken, vergeleken, achter, basisNummer } = useVersieKeuze(id, o, zoekParams, setMelding);
  useDraait(o, setDraait, setMelding);

  function zetParam(naam: string, waarde: string) {
    const qs = new URLSearchParams(zoekParams.toString());
    qs.set(naam, waarde);
    // `replace`: een ander bestand of een andere vergelijking is geen stap in de geschiedenis.
    router.replace(`${pad}?${qs}`, { scroll: false });
  }

  useEffect(() => {
    let weg = false;
    void (async () => {
      const s = await haalWerkplaatsStand();
      if (weg) return;
      setStand(s);
      if (!s.aan) return;
      try {
        const onderdeel = await haalConcept(id);
        if (weg) return;
        setO(onderdeel);
        if (onderdeel.laatste) {
          const v = await haalConceptVersie(id, onderdeel.laatste.nummer);
          if (!weg) setVersie(v);
        }
      } catch (e) {
        if (!weg) setFout(isApiError(e) && e.status === 404
          ? "Dit concept bestaat niet, of het is niet met je gedeeld." : foutTekst(e, "Dit concept kon niet worden geladen."));
      }
    })();
    return () => { weg = true; };
  }, [id, lading]);

  async function trekIn() {
    setMelding(null);
    try {
      await trekConceptIn(id);
      herlaad();
    } catch (e) {
      setMelding(foutTekst(e, "Het concept kon niet worden ingetrokken."));
    }
  }

  const kruimels = kruimelsVan(o);
  const vanMij = !!o && o.eigenaar === sessie?.user?.userid;
  const bewerkbaar = vanMij && o?.stand !== "ingetrokken";

  return (
    <WerkgebiedSchil titel={o?.naam ?? "Concept"} onFout={setFout}>
      {stand && !stand.aan ? (
        <>
          <PaginaKop kruimels={kruimels} titel="Concept" />
          <div data-werkplaats="uit"><Melding type="uitleg">De werkplaats staat op deze omgeving niet aan. Concepten zijn hier niet te lezen of te maken.</Melding></div>
        </>
      ) : fout ? (
        <>
          <PaginaKop kruimels={kruimels} titel="Concept" />
          <Melding type="fout">{fout}</Melding>
        </>
      ) : !o ? (
        <div className="space-y-3"><Skeleton className="h-6 w-64" /><Skeleton className="h-40 w-full" /></div>
      ) : (
        <>
          <ConceptKop o={o} kruimels={kruimels} vanMij={vanMij} bewerkbaar={bewerkbaar} onTrekIn={trekIn} />
          {melding && <Melding type="fout" className="mb-4">{melding}</Melding>}
          {o.basis_verouderd && <AchterMelding id={o.id} achter={achter} />}
          {!versie || !stand ? <Skeleton className="h-40 w-full" />
            : achter ? (
              <AchterWeergave o={o} versie={versie} basis={basisNummer !== null ? gelezen[basisNummer] : null} draait={draait}
                wacht={!draait || (basisNummer !== null && !gelezen[basisNummer])} bestand={zoekParams.get("bestand") ?? ""}
                onKiesBestand={(p) => zetParam("bestand", p)}
                onOpnieuw={bewerkbaar && draait ? () => {
                  setKlaargezet({ bestanden: draait.bestanden, van: "draait" });
                  router.push(conceptPad(o.id));
                } : undefined} />
            )
            : keuze.versie !== null ? (
              <EerdereVersie o={o} nummer={keuze.versie} bekeken={bekeken} met={keuze.met} vergeleken={vergeleken} nummers={nummers}
                bestand={zoekParams.get("bestand") ?? ""} zetParam={zetParam} bewerkbaar={bewerkbaar}
                onTerugzetten={(v) => { setKlaargezet({ bestanden: v.bestanden!, van: v.nummer }); router.push(conceptPad(o.id)); }} />
            )
            // Een nieuwe versie is een nieuwe editor: de bewaarde stand is dan het vertrekpunt.
            : <ConceptEditor key={`${o.id}.${versie.nummer}`} o={o} versie={versie} grenzen={stand.grenzen} bewerkbaar={bewerkbaar}
                onOpgeslagen={herlaad} klaargezet={klaargezet} onVerworpen={() => setKlaargezet(null)}
                draait={o.basis_verouderd && draait ? { hash: draait.hash } : null}
                zij={<VersiesKaart o={o} gekozen={null} />} />}
        </>
      )}
    </WerkgebiedSchil>
  );
}

type Kruimels = { label: string; href?: string }[];

/** Terug naar de lijst in Instellingen › Aanpassingen waar het concept staat, op het segment Concepten. */
function kruimelsVan(o: WerkplaatsOnderdeel | null): Kruimels {
  const tab = o?.soort === "agentprofiel" ? "agents" : o?.soort === "mcp" ? "connectors" : "methodes";
  return [{ label: "Instellingen", href: aanpassingPad(tab) },
    { label: { methodes: "Methodes", agents: "Agents", connectors: "Connectors" }[tab], href: `${aanpassingPad(tab)}&segment=concepten` },
    { label: o?.naam ?? "Concept" }];
}

/** De kop van het concept: soort, labels en versie, en voor de eigenaar *Intrekken* in het menu. */
function ConceptKop({ o, kruimels, vanMij, bewerkbaar, onTrekIn }: {
  o: WerkplaatsOnderdeel; kruimels: Kruimels; vanMij: boolean; bewerkbaar: boolean; onTrekIn: () => Promise<void>;
}) {
  return (
    <PaginaKop kruimels={kruimels} titel={o.naam}
      meta={<><StatusLabel toon="lint">{WERKPLAATS_SOORT_LABEL[o.soort]}</StatusLabel><ConceptLabels o={o} />
        <span>versie {o.laatste?.nummer ?? 0}</span>{!vanMij && <span>van {o.eigenaar}</span>}</>}
      acties={bewerkbaar ? (
        <MeerMenu label="Meer over dit concept">
          {() => <MenuVerwijder vraag="Intrekken?" ariaLabel="Concept intrekken" onBevestig={onTrekIn}
            titel="Intrekken haalt het concept uit gebruik en uit het overzicht. Verwijderen kan niet: de versies blijven bewaard en te lezen, en de naam is weer vrij.">Intrekken</MenuVerwijder>}
        </MeerMenu>) : undefined} />
  );
}

/** Er draait intussen een andere versie dan waar het concept op voortbouwt. */
function AchterMelding({ id, achter }: { id: string; achter: boolean }) {
  return (
    <div className="mb-4" data-melding="loopt-achter">
      <Melding type="waarschuwing">
        Er draait intussen een andere versie dan waar dit concept op voortbouwt.
        {!achter && (
          <span className="mt-2 block">
            <LinkButton href={achterPad(id)} variant="secondary" size="sm" className="w-full sm:w-auto">Bekijk wat er veranderde</LinkButton>
          </span>
        )}
      </Melding>
    </div>
  );
}

/** Wat er veranderde in wat er draait, naast het concept; laadt nog zolang wat er draait of de basis er niet is. */
function AchterWeergave({ o, versie, basis, draait, wacht, bestand, onKiesBestand, onOpnieuw }: {
  o: WerkplaatsOnderdeel; versie: WerkplaatsVersie; basis: WerkplaatsVersie | null; draait: ImageOnderdeel | null; wacht: boolean;
  bestand: string; onKiesBestand: (p: string) => void; onOpnieuw?: () => void;
}) {
  if (wacht || !draait) return <Skeleton className="h-40 w-full" />;
  return (
    <LooptAchter o={o} laatste={versie} basis={basis} draait={draait} bestand={bestand} onKiesBestand={onKiesBestand}
      onOpnieuw={onOpnieuw} zij={<VersiesKaart o={o} gekozen={null} />} />
  );
}

/** Een eerdere versie om te lezen, eventueel vergeleken met een andere; laadt nog zolang een van beide er niet is. */
function EerdereVersie({ o, nummer, bekeken, met, vergeleken, nummers, bestand, zetParam, bewerkbaar, onTerugzetten }: {
  o: WerkplaatsOnderdeel; nummer: number; bekeken: WerkplaatsVersie | null; met: number | null; vergeleken: WerkplaatsVersie | null;
  nummers: number[]; bestand: string; zetParam: (naam: string, waarde: string) => void; bewerkbaar: boolean;
  onTerugzetten: (v: WerkplaatsVersie) => void;
}) {
  if (!bekeken || (met !== null && !vergeleken)) return <Skeleton className="h-40 w-full" />;
  const terug = bewerkbaar && bekeken.nummer !== o.laatste?.nummer && bekeken.bestanden;
  return (
    <VersieWeergave o={o} versie={bekeken} met={met !== null ? vergeleken : null}
      andere={nummers.filter((n) => n !== nummer).sort((a, b) => b - a)}
      bestand={bestand} onKiesBestand={(p) => zetParam("bestand", p)}
      onKiesMet={(n) => zetParam("met", String(n ?? 0))}
      onTerugzetten={terug ? () => onTerugzetten(bekeken) : undefined}
      zij={<VersiesKaart o={o} gekozen={nummer} />} />
  );
}

/** Welke versie je leest en waarmee je vergelijkt (uit de URL), en de versies die daarvoor gelezen worden. Een versie
 *  verandert nooit, dus wat gelezen is, blijft bruikbaar. */
function useVersieKeuze(id: string, o: WerkplaatsOnderdeel | null, zoekParams: URLSearchParams | ReturnType<typeof useSearchParams>,
  setMelding: (m: string) => void) {
  const nummers = (o?.versielijst ?? []).map((v) => v.nummer);
  const keuze = versieKeuze(zoekParams.get("versie"), zoekParams.get("met"), nummers);
  const [gelezen, setGelezen] = useState<Record<number, WerkplaatsVersie>>({});
  const bekeken = keuze.versie !== null ? gelezen[keuze.versie] ?? null : null;
  const vergeleken = keuze.met !== null ? gelezen[keuze.met] ?? null : null;
  const achter = zoekParams.get("achter") === "1" && !!o?.basis_verouderd;
  const basisNummer = o ? basisVersie(o) : null;
  const teLezen = [keuze.versie, keuze.versie !== null ? keuze.met : null, achter ? basisNummer : null]
    .filter((n): n is number => n !== null && !gelezen[n]).join(",");
  useEffect(() => {
    if (!teLezen) return;
    let weg = false;
    for (const n of teLezen.split(",").map(Number)) {
      haalConceptVersie(id, n).then((v) => { if (!weg) setGelezen((g) => ({ ...g, [n]: v })); })
        .catch((e) => { if (!weg) setMelding(foutTekst(e, `Versie ${n} kon niet worden geladen.`)); });
    }
    return () => { weg = true; };
  }, [id, teLezen, setMelding]);
  return { nummers, keuze, gelezen, bekeken, vergeleken, achter, basisNummer };
}

/** Loopt het concept achter, dan hoort de versie die nu draait erbij: om te vergelijken, en als nieuwe basis bij opslaan. */
function useDraait(o: WerkplaatsOnderdeel | null, setDraait: (d: ImageOnderdeel) => void, setMelding: (m: string) => void) {
  const loopt = !!o?.basis_verouderd, soort = o?.soort, naam = o?.naam, laatsteHash = o?.laatste?.hash;
  useEffect(() => {
    if (!loopt || !soort || !naam) return;
    let weg = false;
    haalImageOnderdeel(soort, naam).then((d) => { if (!weg) setDraait(d); })
      .catch((e) => { if (!weg) setMelding(foutTekst(e, "De versie die nu draait kon niet worden geladen.")); });
    return () => { weg = true; };
  }, [loopt, soort, naam, laatsteHash, setDraait, setMelding]);
}
