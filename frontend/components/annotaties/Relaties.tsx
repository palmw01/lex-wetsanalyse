"use client";

import { Leeg } from "@/components/ui/Leeg";
import { Fragment, useEffect, useRef, useState } from "react";

import { Diagram2c } from "@/components/annotaties/Diagram2c";

import { BewerkVoet } from "@/components/ui/Bewerkbaar";
import { Button } from "@/components/ui/Button";
import { Input, Select, Textarea } from "@/components/ui/Field";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { Waarschuwing } from "@/components/ui/Icoon";
import { KlasseLabel, Lijst, LijstRij, Sectie, StatusLabel } from "@/components/ui/Lijst";
import { Uitklap } from "@/components/ui/Uitklap";
import { foutTekst } from "@/lib/api";
import { haalDiagram, type DiagramData } from "@/lib/diagram2c";
import { CENTRALE_KLASSEN } from "@/lib/jasRelaties";
import { weergaveVersie, type NodeEindpunt, type NodeImpliciet, type NodeRelatie, type NodeWeergave, type RelatieInvoer } from "@/lib/annotatieNode";
import { KnopHelften } from "@/components/ui/Pagina";
import {
  eigenRelatie, relatieKnoppen, relatiesBijElement, type RelatieKnoppen, relatieStatus, typeKeuzes, verbindbaar, type RelatieRegel,
  type TypeKeuze, type Verbindbaar,
} from "@/lib/annotatieNodeAdapter";

/** Wat het blok kan doen. Zonder (de rondleiding, een oude versie, een afgeronde annotatie) is het alleen te lezen. */
export interface RelatieBediening {
  leg(invoer: RelatieInvoer): Promise<void>;
  beslis(relatie: NodeRelatie, type: "approve" | "reject" | "heropen", comment?: string): Promise<void>;
  wis(relatie: NodeRelatie): Promise<void>;
  /** *Klopt nog* bij een veranderde, vastgestelde relatie: de stand verversen zonder het oordeel of de laag te raken. */
  bevestig(relatie: NodeRelatie): Promise<void>;
}

/** Wat de andere kant is, in één regel: de tekst van de markering, het label van een impliciete partij, of de
 *  vindplaats van een hele bepaling (M-1-1). */
function AndereKant({ ep }: { ep: NodeEindpunt }) {
  if (!ep.bestaat) return <span className="text-muted">(niet meer aanwezig)</span>;
  if (ep.soort === "bron") {
    return <><span className="font-medium">{ep.tekst || ep.id}</span> <StatusLabel klein>hele bepaling</StatusLabel></>;
  }
  if (ep.soort === "impliciet") {
    return <><span className="font-medium">{ep.tekst}</span> <StatusLabel klein>impliciet</StatusLabel></>;
  }
  return <>“{ep.tekst}”{ep.klasse && <> <KlasseLabel klasse={ep.klasse} klein /></>}</>;
}

/** Het blok *Relaties* op de reviewkaart (ADR-011): wat dit element met andere markeringen verbindt, gelezen vanaf dit
 *  element, en *Verbind met…* om er een te leggen. Een lijst, geen tabel; een veranderde relatie staat bovenaan. */
export function RelatieBlok({ view, elementId, gebruiker, bediening, zonderDiagram = false, voorkeur, gemarkeerd }: {
  view: NodeWeergave;
  elementId: string;
  /** De userid van wie kijkt: alleen een eigen relatie kun je wissen. */
  gebruiker?: string;
  bediening?: RelatieBediening;
  /** Op de tab *Diagram* staat het diagram er al boven: dan niet nog eens ingeklapt eronder. */
  zonderDiagram?: boolean;
  /** Open *Verbind met…* meteen, met deze relatietypen voorgekozen (een ontbrekende rol in het diagram). Geef het blok
   *  bij een andere voorkeur een andere `key`. */
  voorkeur?: { codes: readonly string[]; sleutel: string };
  /** De relatie die in het diagram gekozen is: bovenaan, met nadruk. */
  gemarkeerd?: string;
}) {
  // Met een voorkeur staat het formulier meteen open; een andere voorkeur geeft de ouder een nieuwe `key`.
  const [verbinden, setVerbinden] = useState(!!voorkeur);
  const [fout, setFout] = useState("");
  const alleRegels = relatiesBijElement(view, elementId);
  const regels = gemarkeerd
    ? [...alleRegels.filter((r) => r.relatie.id === gemarkeerd), ...alleRegels.filter((r) => r.relatie.id !== gemarkeerd)]
    : alleRegels;
  const kandidaten = verbindbaar(view);
  const dit = kandidaten.find((k) => k.ref.soort === "element" && k.ref.id === elementId);
  const anderen = kandidaten.filter((k) => k !== dit && (!dit || typeKeuzes(dit, k).length > 0));

  async function doe(actie: () => Promise<void>): Promise<boolean> {
    setFout("");
    try {
      await actie();
      return true;
    } catch (e) {
      setFout(foutTekst(e, "Dat lukte niet."));
      return false;
    }
  }

  return (
    <Sectie niveau={3} titel="Relaties" telling={regels.length} className="mt-2 border-t border-line/60 pt-2"
      data-relaties={elementId}
      acties={bediening && dit && anderen.length > 0 && !verbinden && (
        <Button size="sm" variant="secondary" onClick={() => setVerbinden(true)}>Verbind met…</Button>
      )}>
      {fout && <p role="alert" className="text-xs text-fout">{fout}</p>}
      {regels.length > 0 ? (
        <Lijst label="Relaties van dit element">
          {regels.map((r) => (
            <RelatieRij key={r.relatie.id} regel={r} gebruiker={gebruiker} bediening={bediening} doe={doe}
              nadruk={r.relatie.id === gemarkeerd} />
          ))}
        </Lijst>
      ) : !verbinden && <Leeg klein>Nog geen relaties met andere markeringen.</Leeg>}
      {regels.length > 0 && !zonderDiagram && <DiagramBlok view={view} elementId={elementId} />}
      {verbinden && bediening && dit && (
        <Verbind key={voorkeur?.sleutel ?? "vrij"} dit={dit} anderen={anderen} voorkeur={voorkeur?.codes}
          onSluit={() => setVerbinden(false)}
          onLeg={async (invoer) => (await doe(() => bediening.leg(invoer))) && setVerbinden(false)} />
      )}
    </Sectie>
  );
}

/** Het diagram van deelactiviteit 2c rond deze markering, ingeklapt onder haar relaties: hetzelfde plaatje als in het
 *  werkgebiedrapport en op de tab *Diagram* (`Diagram2c`). Het laadt pas bij openklappen, en opnieuw na een besluit.
 *  De lijst erboven blijft leidend; het diagram vat haar samen. */
function DiagramBlok({ view, elementId }: { view: NodeWeergave; elementId: string }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<DiagramData | null>(null);
  const [fout, setFout] = useState(false);
  const klasse = view.elementen.find((e) => e.id === elementId)?.klasse ?? "";
  const versie = weergaveVersie(view);
  useEffect(() => {
    if (!open) return;
    let actueel = true;
    haalDiagram(elementId).then((d) => { if (actueel) { setData(d); setFout(false); } })
      .catch(() => { if (actueel) setFout(true); });
    return () => { actueel = false; };
  }, [open, elementId, versie]);
  if (!CENTRALE_KLASSEN.includes(klasse)) return null;
  return (
    <Uitklap samenvatting="Diagram" className="mt-1" data-diagram={elementId}
      onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      {open && (fout
        ? <p role="alert" className="mt-1 text-xs text-fout">Het diagram kon niet worden geladen.</p>
        : data && <div className="mt-1 rounded-knop border border-line bg-paper p-2">
          <Diagram2c data={data} label={`Diagram rond deze ${klasse.toLowerCase()} met haar relaties; de lijst hierboven noemt ze allemaal.`} />
        </div>)}
    </Uitklap>
  );
}

/** De knoppen van een relatie in één rij gelijke helften (`relatieKnoppen` kiest welke). Elke knop wordt vooraf gemaakt
 *  en uit een tabel gekozen, zodat de rij geen vertakking per knop heeft. */
function RelatieKnoppenRij({ r, naam, bezig, bediening, stuur, kanWissen, onAfwijzen }: {
  r: NodeRelatie;
  naam: string;
  bezig: boolean;
  bediening: RelatieBediening;
  stuur: (actie: () => Promise<void>) => Promise<unknown>;
  kanWissen: boolean;
  onAfwijzen: () => void;
}) {
  const knoppen = relatieKnoppen(r, kanWissen);
  const wis = (
    <BeslisKnop soort="verwijderen" tekst="Wissen" vraag="Wissen?" label={`Wis relatie: ${naam}`} disabled={bezig}
      onBevestig={async () => { await stuur(() => bediening.wis(r)); }} />
  );
  const afwijzen = (
    <Button size="sm" variant="afwijzen" disabled={bezig} aria-label={`Wijs af: ${naam}`} onClick={onAfwijzen}>
      Afwijzen
    </Button>
  );
  const rij: Record<RelatieKnoppen, React.ReactNode[]> = {
    beslissen: [
      <BeslisKnop key="a" soort="akkoord" label={`Akkoord: ${naam}`} disabled={bezig}
        onBevestig={async () => { await stuur(() => bediening.beslis(r, "approve")); }} />,
      afwijzen,
    ],
    klopt_nog: [
      <Button key="a" size="sm" variant="akkoord" disabled={bezig} aria-label={`Klopt nog: ${naam}`}
        onClick={() => void stuur(() => bediening.bevestig(r))}>Klopt nog</Button>,
      afwijzen,
    ],
    heropenen: [
      <Button key="a" size="sm" variant="secondary" disabled={bezig} aria-label={`Heropen: ${naam}`}
        title="Terugzetten, zodat je er opnieuw over kunt beslissen"
        onClick={() => void stuur(() => bediening.beslis(r, "heropen"))}>Heropenen</Button>,
    ],
    alleen_wissen: [],
    geen: [],
  };
  if (knoppen === "geen") return null;
  return (
    <KnopHelften className="w-full">
      {rij[knoppen].map((k, i) => <Fragment key={i}>{k}</Fragment>)}
      {kanWissen && wis}
    </KnopHelften>
  );
}

function RelatieRij({ regel, gebruiker, bediening, doe, nadruk = false }: {
  regel: RelatieRegel;
  nadruk?: boolean;
  gebruiker?: string;
  bediening?: RelatieBediening;
  doe: (actie: () => Promise<void>) => Promise<boolean>;
}) {
  const { relatie: r, zin, ander } = regel;
  const [afwijzen, setAfwijzen] = useState(false);
  const [reden, setReden] = useState("");
  const [bezig, setBezig] = useState(false);
  const naam = `${zin} ${ander.tekst ?? ""}`.trim();

  async function stuur(actie: () => Promise<void>) {
    setBezig(true);
    try { return await doe(actie); } finally { setBezig(false); }
  }

  // Een beslissing over de relatie is een paar als twee gelijke helften, zoals *Valideren* · *Heropenen* (besluit
  // gebruiker 17 dec 2026): *Akkoord* of *Klopt nog* links, *Afwijzen* rechts. *Wissen* (alleen je eigen relatie) staat in
  // dezelfde rij helften, niet rechtsboven (melding gebruiker 17 dec 2026: dan stond hij niet in lijn met de rest).
  const acties = bediening && !afwijzen && (
    <RelatieKnoppenRij r={r} naam={naam} bezig={bezig} bediening={bediening} stuur={stuur}
      kanWissen={eigenRelatie(r, gebruiker)} onAfwijzen={() => setAfwijzen(true)} />
  );

  return (
    <LijstRij data-relatie={r.id} data-nadruk={nadruk || undefined} actief={nadruk}
      titel={<span className="text-sm"><span className="text-muted">{zin}</span> <AndereKant ep={ander} /></span>}
      meta={<>
        {relatieStatus(r, gebruiker)}
        {r.volgorde != null && ` · plek ${r.volgorde}`}
        {r.toelichting ? ` – ${r.toelichting}` : ""}
        {r.veranderd && (
          <span className="mt-0.5 flex items-center gap-1 text-aandacht-geel-tekst">
            <Waarschuwing /> Een eindpunt is veranderd sinds deze relatie werd vastgelegd. Klopt ze nog?
          </span>
        )}
      </>}
      acties={acties || undefined}>
      {afwijzen && bediening && (
        <form className="mt-2" aria-label={`Afwijzen: ${naam}`} onSubmit={async (e) => {
          e.preventDefault();
          if (await stuur(() => bediening.beslis(r, "reject", reden.trim()))) { setAfwijzen(false); setReden(""); }
        }}>
          <Input autoFocus value={reden} onChange={(e) => setReden(e.target.value)} maxLength={2000}
            placeholder="Waarom niet? (optioneel)" aria-label={`Reden om “${naam}” af te wijzen`} />
          <BewerkVoet submit onAnnuleer={() => { setAfwijzen(false); setReden(""); }} bezig={bezig} gewijzigd
            opslaanTekst="Afwijzen" />
        </form>
      )}
    </LijstRij>
  );
}

const sleutel = (k: Verbindbaar) => `${k.ref.soort}:${k.ref.id}`;
const keuzeSleutel = (k: TypeKeuze) => `${k.richting}:${k.code}`;

/** *Verbind met…*: kies een andere markering in beeld of een impliciete partij, dan het type. De typen komen uit de
 *  catalogus (`typenTussen` op het klassenpaar), in beide richtingen; de zin eronder zegt welke kant van en welke naar is.
 *  Geen zoekvenster: wat niet in beeld staat, haal je via het gesprek. De velden staan onder elkaar, want de kaart is
 *  smal. */
function Verbind({ dit, anderen: alle, voorkeur, onLeg, onSluit }: {
  dit: Verbindbaar;
  anderen: readonly Verbindbaar[];
  /** Alleen de kanten die een van deze typen met dit element kunnen hebben, en dat type alvast gekozen. */
  voorkeur?: readonly string[];
  onLeg: (invoer: RelatieInvoer) => Promise<unknown>;
  onSluit: () => void;
}) {
  const anderen = voorkeur?.length ? alle.filter((k) => typeKeuzes(dit, k).some((t) => voorkeur.includes(t.code))) : alle;
  const [anderKey, setAnderKey] = useState("");
  const [typeKey, setTypeKey] = useState("");
  const [volgorde, setVolgorde] = useState("");
  const [toelichting, setToelichting] = useState("");
  const [bezig, setBezig] = useState(false);
  const vorm = useRef<HTMLFormElement>(null);
  // Geopend vanuit een ontbrekende rol in het diagram: breng het formulier in beeld, het staat onder de relaties.
  useEffect(() => { if (voorkeur?.length) vorm.current?.scrollIntoView?.({ block: "end" }); }, [voorkeur]);
  const ander = anderen.find((k) => sleutel(k) === anderKey);
  const keuzes = ander ? typeKeuzes(dit, ander) : [];
  const keuze = keuzes.find((k) => keuzeSleutel(k) === typeKey);
  const [van, naar] = keuze?.richting === "in" ? [ander!, dit] : [dit, ander];
  const plek = keuze?.volgorde && volgorde.trim() ? Number(volgorde) : null;
  const plekGeldig = plek === null || (Number.isInteger(plek) && plek >= 1 && plek <= 99);
  const kort = (k: Verbindbaar) => (k.impliciet ? k.naam : `“${k.naam.length > 50 ? `${k.naam.slice(0, 47)}…` : k.naam}”`);

  return (
    <form ref={vorm} aria-label="Verbind met een andere markering" className="space-y-2 border-t border-line pt-3" onSubmit={async (e) => {
      e.preventDefault();
      if (!ander || !keuze || !plekGeldig) return;
      setBezig(true);
      try {
        await onLeg({ van: van!.ref, naar: naar!.ref, type: keuze.code, volgorde: plek,
          toelichting: toelichting.trim() });
      } finally { setBezig(false); }
    }}>
      {voorkeur?.length && !anderen.length ? (
        <Leeg klein>
          Geen markering in deze bepaling kan die rol hebben. Markeer de formulering eerst, of voeg een impliciete partij toe.
        </Leeg>
      ) : null}
      <Select value={anderKey} aria-label="Andere kant" onChange={(e) => {
        const nieuw = anderen.find((k) => sleutel(k) === e.target.value);
        const voor = nieuw && voorkeur?.length ? typeKeuzes(dit, nieuw).find((t) => voorkeur.includes(t.code)) : undefined;
        setAnderKey(e.target.value);
        setTypeKey(voor ? keuzeSleutel(voor) : "");
      }}>
        <option value="">Kies een markering of partij…</option>
        {anderen.map((k) => (
          <option key={sleutel(k)} value={sleutel(k)}>
            {k.impliciet ? `${k.naam} (impliciet)` : `${k.klasse}: ${kort(k)}`}
          </option>
        ))}
      </Select>
      {ander && (
        <Select value={typeKey} aria-label="Soort relatie" onChange={(e) => setTypeKey(e.target.value)}>
          <option value="">Kies hoe ze samenhangen…</option>
          {(["uit", "in"] as const).map((richting) => {
            const groep = keuzes.filter((k) => k.richting === richting);
            return groep.length > 0 && (
              <optgroup key={richting} label={richting === "uit" ? "Dit element is de van-kant" : "De andere kant is de van-kant"}>
                {groep.map((k) => <option key={keuzeSleutel(k)} value={keuzeSleutel(k)}>{k.leesvorm}</option>)}
              </optgroup>
            );
          })}
        </Select>
      )}
      {keuze && (
        <p className="text-xs text-muted" data-verbind-zin>
          Zo leest het: <span className="text-ink">{kort(van!)} {keuze.leesvorm} {kort(naar!)}</span>. Van is {kort(van!)},
          naar is {kort(naar!)}.
        </p>
      )}
      {keuze?.volgorde && (
        <label className="block text-xs text-muted">
          Plek (optioneel). Bij een bewerking telt de volgorde: A min B is niet B min A.
          <Input type="number" min={1} max={99} inputMode="numeric" value={volgorde} className="mt-1"
            onChange={(e) => setVolgorde(e.target.value)} aria-label="Plek in de volgorde" />
        </label>
      )}
      {keuze && (
        <Input value={toelichting} onChange={(e) => setToelichting(e.target.value)} maxLength={2000}
          placeholder="Toelichting (optioneel)" aria-label="Toelichting bij de relatie" />
      )}
      <BewerkVoet submit onAnnuleer={onSluit} bezig={bezig} gewijzigd={!!keuze && plekGeldig} opslaanTekst="Verbinden" />
    </form>
  );
}

/** De impliciete partijen bij de bepaling (ADR-011): een rechtssubject dat de tekst niet noemt, maar wel meedoet. Alleen
 *  de jurist maakt er een, met een verplichte toelichting; daarna is ze te kiezen bij *Verbind met…*. Geen markering:
 *  ze telt niet in de review. */
export function ImplicietePartijen({ partijen, gebruiker, onMaak, onWis }: {
  partijen: readonly NodeImpliciet[];
  gebruiker?: string;
  /** Weglaten maakt het blok alleen-lezen. */
  onMaak?: (invoer: { label: string; toelichting: string }) => Promise<void>;
  onWis?: (partij: NodeImpliciet) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [toelichting, setToelichting] = useState("");
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState("");
  if (!partijen.length && !onMaak) return null;
  const sluit = () => { setOpen(false); setLabel(""); setToelichting(""); setFout(""); };

  return (
    <Sectie niveau={3} titel="Impliciete partijen" telling={partijen.length} data-impliciet
      className="rounded-kaart border border-line bg-surface/60 px-3 py-2"
      toelichting="Een rechtssubject dat de tekst niet noemt, maar wel meedoet. Je verbindt het daarna met een markering."
      acties={onMaak && !open && <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>Partij toevoegen</Button>}>
      {fout && !open && <p role="alert" className="text-xs text-fout">{fout}</p>}
      {partijen.length > 0 && (
        <Lijst label="Impliciete partijen">
          {partijen.map((p) => (
            <LijstRij key={p.id} data-impliciete-partij={p.id}
              titel={<><span className="font-medium">{p.label}</span> <StatusLabel klein>impliciet</StatusLabel></>}
              meta={<>{p.toelichting}{p.aangemaakt_door ? ` · door ${p.aangemaakt_door === gebruiker ? "jou" : p.aangemaakt_door}` : ""}</>}
              status={onWis && gebruiker && p.aangemaakt_door === gebruiker && (
                <BeslisKnop soort="verwijderen" tekst="Wissen" vraag="Wissen?" label={`Wis partij: ${p.label}`}
                  onBevestig={async () => {
                    setFout("");
                    try { await onWis(p); } catch (e) { setFout(foutTekst(e, "Wissen lukte niet.")); }
                  }} />
              )} />
          ))}
        </Lijst>
      )}
      {open && onMaak && (
        <form aria-label="Impliciete partij toevoegen" className="space-y-2" onSubmit={async (e) => {
          e.preventDefault();
          if (!label.trim() || !toelichting.trim()) return;
          setBezig(true);
          setFout("");
          try { await onMaak({ label: label.trim(), toelichting: toelichting.trim() }); sluit(); }
          catch (e) { setFout(foutTekst(e, "Toevoegen lukte niet.")); }
          finally { setBezig(false); }
        }}>
          <Input autoFocus value={label} onChange={(e) => setLabel(e.target.value)} maxLength={200}
            placeholder="Naam, bijvoorbeeld: de belastingschuldige" aria-label="Naam van de partij" />
          <Textarea value={toelichting} onChange={(e) => setToelichting(e.target.value)} maxLength={2000} rows={2}
            placeholder="Waaruit volgt dat deze partij meedoet? (verplicht)" aria-label="Waaruit volgt de partij" />
          <BewerkVoet submit onAnnuleer={sluit} bezig={bezig} gewijzigd={!!label.trim() && !!toelichting.trim()}
            opslaanTekst="Toevoegen" fout={fout} />
        </form>
      )}
    </Sectie>
  );
}
